// SPDX-License-Identifier: Apache-2.0

//! `drome serve --state <dir> --socket <path>` (ARCHITECTURE.md, "Starting and restarting
//! drome"): opens the state directory, recovers, and only then answers on its socket (FS-378).
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use crate::{Drome, LOOP_BIN, api, canon, containerd, db, detail, image, runner, store};

pub const DEFAULT_SOCKET: &str = "/run/drome/api.sock";
pub(crate) const CONTAINERD: &str = "/run/containerd/containerd.sock";
const API_GROUP: &str = "drome";

fn hostname() -> String {
    let mut buf = [0u8; 256];
    if unsafe { libc::gethostname(buf.as_mut_ptr() as *mut libc::c_char, buf.len()) } == 0 {
        let end = buf.iter().position(|b| *b == 0).unwrap_or(buf.len());
        return String::from_utf8_lossy(&buf[..end]).into_owned();
    }
    "localhost".into()
}

fn group_id(name: &str) -> Option<u32> {
    let c = std::ffi::CString::new(name).ok()?;
    let g = unsafe { libc::getgrnam(c.as_ptr()) };
    (!g.is_null()).then(|| unsafe { (*g).gr_gid })
}

/// Binds drome's API socket: mode 0660, group `drome`. It is created under a umask that already
/// shuts out others, so there is no moment when anyone outside the group could connect.
fn bind_api(path: &Path) -> std::io::Result<std::os::unix::net::UnixListener> {
    if path.exists() {
        std::fs::remove_file(path)?;
    }
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir)?;
    }
    let old = unsafe { libc::umask(0o117) };
    let listener = std::os::unix::net::UnixListener::bind(path);
    unsafe { libc::umask(old) };
    let listener = listener?;
    match group_id(API_GROUP) {
        Some(gid) => {
            let c = std::ffi::CString::new(path.as_os_str().as_bytes()).unwrap();
            if unsafe { libc::chown(c.as_ptr(), u32::MAX, gid) } != 0 {
                return Err(std::io::Error::last_os_error());
            }
        }
        None => eprintln!("drome: there is no group {API_GROUP}: the API socket keeps its owner's group"),
    }
    std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o660))?;
    Ok(listener)
}

/// Writes the loop where a sandbox unit's init runs it from, unless it is there already.
fn install_loop(state: &Path) -> std::io::Result<PathBuf> {
    let dir = state.join("bin");
    std::fs::create_dir_all(&dir)?;
    let path = dir.join("drome-loop");
    if std::fs::read(&path).ok().as_deref() != Some(LOOP_BIN) {
        let tmp = dir.join(".drome-loop.tmp");
        std::fs::write(&tmp, LOOP_BIN)?;
        std::fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o755))?;
        std::fs::rename(&tmp, &path)?;
    }
    // drome-input, in a folder of its own that every sandbox unit mounts (1.13, FS-645).
    let input = crate::units::input_dir(&path);
    std::fs::create_dir_all(&input)?;
    let bin = input.join(crate::units::INPUT_NAME);
    if std::fs::read(&bin).ok().as_deref() != Some(crate::INPUT_BIN) {
        let tmp = input.join(".drome-input.tmp");
        std::fs::write(&tmp, crate::INPUT_BIN)?;
        std::fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o755))?;
        std::fs::rename(&tmp, &bin)?;
    }
    // drome-output is drome-input under its own name, which it reads (2.6, FS-669).
    // And drome-call is one more name of it, which calls a granted Tool (10.5, FS-790).
    for name in [crate::units::OUTPUT_NAME, crate::units::CALL_NAME] {
        let link = input.join(name);
        if std::fs::read_link(&link).ok().as_deref() != Some(std::path::Path::new(crate::units::INPUT_NAME)) {
            let _ = std::fs::remove_file(&link);
            std::os::unix::fs::symlink(crate::units::INPUT_NAME, &link)?;
        }
    }
    Ok(path)
}

/// What `drome serve` is started with beyond its state and its socket (4.1).
#[derive(Clone, Debug)]
pub struct Options {
    /// How many ordinary runners to start.
    pub runners: u64,
    /// The host's GPUs, `--gpus`: counted, with no devices (4.1).
    pub gpus: u64,
    /// The file declaring what the host offers, `--host-resources` (7.3).
    pub host_resources: Option<PathBuf>,
    /// The base policy's notification channel (FS-354).
    pub notify: Option<String>,
    /// The user that is the scheduling agent (4.2).
    pub scheduling_agent: Option<String>,
    /// The owner, `--owner`: the one caller who declares Projects and writes `shared`; without
    /// it, every caller in the group `drome` (6.1).
    pub owner: Option<String>,
    /// This host's name, `--host-name`, where execution detail lives; the machine's name without
    /// it (6.1).
    pub host_name: Option<String>,
    /// Registries spoken to over plain HTTP, `--insecure-registry`, repeatable (5.2).
    pub insecure_registries: Vec<String>,
    /// The base policy's question deadline, in seconds, and expiry action, `fail` or
    /// `cancelSubgraph`: both or neither (4.3).
    pub questions: Option<(u64, String)>,
    /// One advance of the durable clock, in seconds, made before recovery runs: a test build's
    /// `--advance-clock` (ARCHITECTURE.md, "The clock across a restart").
    pub advance_clock: Option<f64>,
    /// A file giving GPUs' facts by kind in place of the host's: a test build's
    /// `--test-gpu-facts` (7.6).
    pub test_gpu_facts: Option<PathBuf>,
    /// A file giving the host's memory, `{"memTotalMiB", "memAvailableMiB"}`, read in place of
    /// /proc/meminfo each time: a test build's `--test-host-memory` (7.11).
    pub test_host_memory: Option<PathBuf>,
    /// How long a GPU probe's unit may run, `--gpu-probe-seconds` (7.6).
    pub gpu_probe_seconds: u64,
}

impl Default for Options {
    fn default() -> Self {
        Options { runners: 1, gpus: 0, host_resources: None, notify: None, scheduling_agent: None, owner: None, host_name: None, insecure_registries: vec![], questions: None, advance_clock: None, test_gpu_facts: None, test_host_memory: None, gpu_probe_seconds: crate::gpu_probes::DEFAULT_SECONDS }
    }
}

pub async fn serve(state: PathBuf, socket: PathBuf) -> Result<(), String> {
    serve_with(state, socket, Options::default()).await
}

pub async fn serve_with(state: PathBuf, socket: PathBuf, options: Options) -> Result<(), String> {
    let io = |what: &str| {
        let what = what.to_string();
        move |e: std::io::Error| format!("{what}: {e}")
    };
    std::fs::create_dir_all(&state).map_err(io("the state directory"))?;
    let state = std::fs::canonicalize(&state).map_err(io("the state directory"))?;
    // Units reach their own socket through its mount; nobody on the host reaches into this.
    std::fs::set_permissions(&state, std::fs::Permissions::from_mode(0o700)).map_err(io("the state directory"))?;
    // What the host offers, declared or detected, scratch space from the state directory's disk
    // (FS-563): a declaration drome cannot use refuses the start (7.3). Scratch space a stop left
    // behind is removed first, so that it is free again.
    crate::scratch::sweep(&state);
    #[cfg(not(feature = "test-seams"))]
    if options.test_gpu_facts.is_some() {
        return Err("--test-gpu-facts is a seam, and this build has none".into());
    }
    #[cfg(not(feature = "test-seams"))]
    if options.test_host_memory.is_some() {
        return Err("--test-host-memory is a seam, and this build has none".into());
    }
    // The host's memory is the seam's file's from before the host is read (7.11).
    #[cfg(feature = "test-seams")]
    if let Some(file) = &options.test_host_memory {
        crate::resources::seam_host_memory(file);
    }
    let inventory = crate::resources::Inventory::load_with(options.host_resources.as_deref(), options.gpus, &state, options.test_gpu_facts.as_deref())?;
    let db = db::Db::open(&state.join("drome.db"))?;
    // The clock moved while drome was stopped, before anything reads it (BS-160).
    #[cfg(feature = "test-seams")]
    if let Some(secs) = options.advance_clock {
        db.advance_clock((secs * 1000.0).round() as i64).map_err(|e| format!("the clock's advance could not be stored: {e}"))?;
    }
    #[cfg(not(feature = "test-seams"))]
    if options.advance_clock.is_some() {
        return Err("--advance-clock is a seam, and this build has none".into());
    }
    let store = store::Store::open(&state.join("store")).map_err(io("the store"))?;
    let details = detail::Details::open(&state).map_err(io("the detail logs"))?;
    let loop_path = install_loop(&state).map_err(io("the agent loop"))?;

    let address = std::env::var_os("DROME_CONTAINERD").map(PathBuf::from).unwrap_or_else(|| CONTAINERD.into());
    let instance = canon::sha256(state.as_os_str().as_bytes())[..16].to_string();
    let ctrd = containerd::Containerd::connect(&address).await?.owned_by(&instance);
    let blobs = image::agent_image(LOOP_BIN);
    let image_name = format!("drome.local/agent:{}", &blobs.manifest_digest()[7..19]);
    let agent_image = ctrd.import_image(&image_name, &blobs).await?;

    // drome's own agora, which holds every Conversation that names no endpoint (10.10, FS-823).
    let agora = crate::agora_client::Own::start(&state)?;

    let http = reqwest::Client::builder()
        .no_proxy()
        .connect_timeout(Duration::from_secs(10))
        .build()
        .map_err(|e| e.to_string())?;
    let d = Arc::new(Drome {
        instance,
        state,
        db,
        store,
        details,
        host: options.host_name.clone().unwrap_or_else(hostname),
        ctrd,
        agent_image,
        loop_path,
        http,
        admission: crate::admission::Admission::new(),
        seams: Default::default(),
        attempts: Mutex::new(Default::default()),
        units: Mutex::new(Default::default()),
        tokens: Mutex::new(Default::default()),
        killed: Mutex::new(Default::default()),
        made: Default::default(),
        stopping: Default::default(),
        starting: Mutex::new(()),
        deferred: Mutex::new(Default::default()),
        staleness: Mutex::new(()),
        complaints: Mutex::new(()),
        retention: Default::default(),
        agora: Some(agora),
        runners: Mutex::new(crate::claims::Runners::new(options.runners)),
        inventory,
        ledger: Mutex::new(Default::default()),
        waking: Default::default(),
        leases: Default::default(),
        scheduling_agent: options.scheduling_agent.clone(),
        owner: options.owner.clone(),
        notify: options.notify.clone(),
        insecure_registries: options.insecure_registries.clone(),
        questions: options.questions.as_ref().map(|(secs, on)| serde_json::json!({"deadlineSeconds": secs, "onExpiry": on})),
        routing: Default::default(),
        claude_code: Default::default(),
        gpu_probe_seconds: options.gpu_probe_seconds,
        probing: Default::default(),
        admission_images: Default::default(),
        started: crate::db::now(),
    });
    // Written text goes to the store from the first append (OQ-22).
    d.db.hold_texts(store::Store::open(&d.state.join("store")).map_err(io("the store"))?);
    d.log(format!(
        "state {}, agent image {image_name}, agora {} at {}, {} runners, host {}: {} processors, {} MiB, GPUs [{}], scheduling agent {}, channel {}, questions {}, clock {}",
        d.state.display(),
        d.agora.as_ref().map(|a| a.version.as_str()).unwrap_or("none"),
        d.agora.as_ref().map(|a| a.endpoint.as_str()).unwrap_or("none"),
        options.runners.max(1),
        d.host,
        d.inventory.cpus,
        d.inventory.memory_mib,
        d.inventory.gpus.iter().map(|g| format!("{} {} {:?}", g.index, g.kind, g.devices.iter().map(|x| &x.path).collect::<Vec<_>>())).collect::<Vec<_>>().join(", "),
        options.scheduling_agent.as_deref().unwrap_or("none"),
        options.notify.as_deref().unwrap_or("none"),
        options.questions.as_ref().map(|(s, on)| format!("expire after {s} s, {on}")).unwrap_or_else(|| "expire after 3600 s, fail (drome's own)".into()),
        db::now(),
    ));

    let plan = runner::recover(&d)?;
    // Every retention window that closed while drome was down, before it answers (3.4).
    crate::retention::sweep(&d)?;
    crate::retention::apply_closed(&d)?;
    // What a stop left of an erasure goes, and each host it could not reach is swept (6.5).
    crate::erasure::recover(&d)?;
    // Every deadline that passed while drome was down acts once, before it answers (FS-228).
    crate::questions::expire_due(&d).await;
    // The messages a drome of an earlier build held itself go to its agora, once, before any
    // conversation is read (10.10); and what an erasure took that its agora still holds goes.
    crate::conversations::import_own(&d).await.map_err(|e| format!("the messages drome held could not be given to its agora: {e}"))?;
    crate::conversations::erase_pending(&d).await;
    // What earlier runs left is listed before anything of this run starts, the kept servers
    // among them; then every kept server in use, before drome admits a job (11.4, FS-912).
    runner::clear_earlier_runs(&d).await;
    crate::kept::start_all(&d).await;
    let listener = bind_api(&socket).map_err(io(&format!("the API socket {}", socket.display())))?;
    listener.set_nonblocking(true).map_err(io("the API socket"))?;
    let listener = tokio::net::UnixListener::from_std(listener).map_err(io("the API socket"))?;
    d.log(format!("serving on {}", socket.display()));

    tokio::spawn({
        let d = d.clone();
        async move { runner::run_plan_with(&d, plan, false).await }
    });
    crate::retention::spawn(&d);
    // The state of a started Tool no call has opened for 30 days goes, now and once a day (10.3,
    // FS-838); what a stop left of a tool's unit goes with it.
    crate::tool_units::sweep_state(&d);
    let _ = std::fs::remove_dir_all(d.state.join("tool-units"));
    crate::tool_units::spawn_sweeper(&d);
    // Lapses are looked for once recovery has released the previous run's claims (4.1).
    crate::claims::spawn(&d);
    crate::stopper::spawn(&d);
    // Schedules fire on the durable clock, and what fell due while drome was stopped is decided
    // at once (5.8).
    crate::schedule::spawn(&d);
    // Open questions are offered along their routes, those recovery left included (4.2).
    crate::questions::spawn(&d);
    tokio::spawn({
        let d = d.clone();
        async move {
            let mut term = tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate()).unwrap();
            let mut int = tokio::signal::unix::signal(tokio::signal::unix::SignalKind::interrupt()).unwrap();
            tokio::select! { _ = term.recv() => {}, _ = int.recv() => {} }
            stop(&d).await;
            std::process::exit(0);
        }
    });
    let app = api::router(d).into_make_service_with_connect_info::<api::Peer>();
    axum::serve(listener, app).await.map_err(|e| e.to_string())
}

/// How long a clean stop waits for the creations and removals in progress, and then for its own
/// removals: a containerd that answers none of them does not keep drome from exiting.
const STOP_WAIT: Duration = Duration::from_secs(30);

/// A clean stop (ARCHITECTURE.md, "drome's API, for issue #134"): drome is marked stopping, so
/// nothing new is created; each creation or removal in progress is waited for; then every unit in
/// the register is removed, an attempt's, a sandbox's or a Check's, its task killed first even in
/// a `runc init` that never finished. Their attempts stay as the log has them, not ended, and a
/// restart recovers them like any other stop. A unit containerd would not remove is logged, and
/// the next start's reclaim finds it by its instance's label (OQ-20). Last, every folder of an
/// attempt goes, `attempts/<attempt>` and `sandboxes/<attempt>` (fixes-21, FS-977); a restart
/// that goes on with an attempt makes its folders again.
async fn stop(d: &Arc<Drome>) {
    d.log("stopping");
    if let Some(agora) = &d.agora {
        agora.closing();
    }
    d.stopping.store(true, std::sync::atomic::Ordering::SeqCst);
    let units = match tokio::time::timeout(STOP_WAIT, d.made.stop()).await {
        Ok(units) => units,
        Err(_) => {
            d.log(format!("stopping: creations or removals still in progress after {} s; removing what drome made all the same", STOP_WAIT.as_secs()));
            d.made.units()
        }
    };
    let removals = units.iter().map(|u| async move {
        if let Err(e) = runner::remove_unit_again(d, u).await {
            d.log(format!("stopping: the unit {u} could not be removed: {e}"));
        }
    });
    if tokio::time::timeout(STOP_WAIT, futures_util::future::join_all(removals)).await.is_err() {
        d.log(format!("stopping: units still being removed after {} s: {:?}", STOP_WAIT.as_secs(), d.made.units()));
    }
    // Its agora stops with it (FS-823), waited for on the runtime's timer, so that a clean-up
    // still going on is not held up meanwhile.
    if let Some(agora) = &d.agora {
        agora.stop_async().await;
    }
    // Every attempt's folders go too, once its units are gone (fixes-21, FS-977): those of an
    // attempt whose clean-up is still running, which would otherwise be cut off by the exit.
    let folders = runner::remove_attempt_folders(d).await;
    d.log(format!("stopped: {} units removed, {folders} folders of attempts", units.len() - d.made.units().len().min(units.len())));
}
