// SPDX-License-Identifier: Apache-2.0

//! A server drome keeps (ARCHITECTURE.md, "A server drome keeps (area 11.4)"; FS-906 to FS-918): a
//! started Tool whose `server` declares `keep: true` has one unit for each version in use, started
//! when the version is applied and when drome starts, sent every call over its one standard input
//! and output, started again when it ends, and stopped when it is no longer in use or the Tool is
//! deleted.
//!
//! - **The supervisor** holds the servers, keyed by the Tool's project, name and version. A
//!   server's requests go one at a time on its stream, each matched to its answer by its JSON-RPC
//!   id; a call kept as a task holds the stream only for each of its requests, so the calls of
//!   several attempts are in flight at once.
//! - **Its resources** are its unit's from its start to its stop, in the ledger that counts a
//!   unit's (area 7.3), so `hosts` shows them and a node that needs them waits (FS-913).
//! - **`kept`** is durable: `{state, since, starts}` and the times of the last five ends, so that
//!   five ends within 10 minutes on drome's durable clock leave it `down` across a restart
//!   (FS-910, FS-911); applying the Tool again, as a new version, starts that version's server.
//! - **`/state`** is one filesystem for the Tool, under drome's state directory at
//!   `tools/<project>/<name>/state`, a directory mounted in each of its units and removed with the Tool
//!   (FS-916).
//! - **`server-not-started`** is decided by `server/discover` within the Tool's `timeoutSeconds`
//!   (FS-908); a kept server is compared at each start where its Tool is installed (FS-918).
use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::{Arc, LazyLock, Mutex};
use std::time::Duration;

use serde_json::{Value, json};

use crate::Drome;
use crate::mcp::Failure;
use crate::plugins_db::KeptRow;
use crate::tool_units::Server;

pub const NOT_STARTED: &str = "server-not-started";
pub const DOWN: &str = "tool-server-down";
/// How many ends within the window leave a kept server stopped (FS-910).
const ENDS: usize = 5;
const WINDOW: Duration = Duration::from_secs(600);
/// How soon a server that ended is started again (FS-909).
const AGAIN: Duration = Duration::from_millis(500);
/// How long a call waits for a server being started again.
const RESTART_WAIT: Duration = Duration::from_secs(15);
const TICK: Duration = Duration::from_millis(500);

/// Whether a Tool's spec is a kept Tool's: a started Tool whose `server` declares `keep: true`.
pub fn is_kept(spec: &Value) -> bool {
    spec["server"]["keep"] == true
}

type Key = (String, String, u64);

/// One kept server.
struct Kept {
    key: Key,
    spec: Value,
    /// Its running unit; none while it is started again, or once it is down.
    running: tokio::sync::Mutex<Option<Server>>,
    /// Set once it is stopped for good: no longer in use, deleted, or drome stopping.
    stopped: std::sync::atomic::AtomicBool,
    /// Its version is not recorded yet: started at an apply that has not ended.
    pending: std::sync::atomic::AtomicBool,
}

static SERVERS: LazyLock<Mutex<HashMap<Key, Arc<Kept>>>> = LazyLock::new(|| Mutex::new(HashMap::new()));

fn key(project: &str, name: &str, version: u64) -> Key {
    (project.to_string(), name.to_string(), version)
}

fn found(k: &Key) -> Option<Arc<Kept>> {
    SERVERS.lock().unwrap().get(k).cloned()
}

/// Where the Tool's one `/state` is (FS-916): `tools/<project>/<name>/state`.
fn state_dir(d: &Drome, project: &str, name: &str) -> PathBuf {
    d.state.join("tools").join(if project.is_empty() { "_" } else { project }).join(name).join("state")
}

fn row(d: &Drome, k: &Key) -> KeptRow {
    d.db.kept(&k.0, &k.1, k.2).ok().flatten().unwrap_or_default()
}

/// `kept` as the object reads it (FS-911): `{state, since, starts}`; null for a Tool not kept.
pub fn object_state(d: &Drome, project: &str, name: &str, version: u64, spec: &Value) -> Value {
    if !is_kept(spec) {
        return Value::Null;
    }
    match d.db.kept(project, name, version).ok().flatten() {
        Some(k) => json!({"state": k.state, "since": k.since, "starts": k.starts}),
        None => json!({"state": "down", "since": null, "starts": 0}),
    }
}

/// Starts the unit of `k`, its server answering `server/discover` within the Tool's
/// `timeoutSeconds`, its resources free within that time too (FS-908). Each start is counted.
async fn start_unit(d: &Arc<Drome>, k: &Key, spec: &Value) -> Result<Server, String> {
    let (project, name, version) = k;
    let image = spec["server"]["image"].as_str().unwrap_or_default().to_string();
    let timeout = crate::gateway::timeout_of(spec);
    let resources = match &spec["resources"] {
        Value::Object(m) => {
            let mut m = m.clone();
            m.remove("maxWaitSeconds");
            m.remove("maxRunSeconds");
            Value::Object(m)
        }
        _ => json!({}),
    };
    let arguments = json!({});
    let call = crate::tool_units::Call {
        tool: name,
        call: None,
        server: &spec["server"],
        resources,
        max_run_seconds: None,
        wait_seconds: timeout.as_secs().max(1),
        timeout,
        arguments: &arguments,
        artifacts: &[],
        with_state: false,
        with_gpus: false,
        kept_state: spec["server"]["stateMiB"].as_u64().map(|_| state_dir(d, project, name)),
    };
    let owner = crate::tool_units::Owner::unit_of(d, "kept", project, name, Some(*version), &format!("the kept server of {name} version {version}"));
    let mut r = row(d, k);
    r.starts += 1;
    r.state = "running".into();
    r.since = crate::db::now();
    let _ = d.db.set_kept(project, name, *version, &r);
    let refuse = |why: String| format!("{NOT_STARTED}: the kept server of {name} version {version}, the image {image}, did not start: {why}");
    let mut s = crate::tool_units::start(d, owner, call).await.map_err(|f| refuse(f.message))?;
    match s.request("server/discover", json!({})).await {
        Ok(a) if a.get("result").is_some() => {}
        Ok(a) => {
            s.close(d, "", false).await;
            return Err(refuse(format!("server/discover answered {}", crate::canon::to_string(&a["error"]))));
        }
        Err(f) => {
            s.close(d, "", false).await;
            return Err(refuse(f.message));
        }
    }
    // An installed kept Tool is compared at each start of its server (FS-918).
    if crate::install::is_installed(spec) {
        if let Ok(listed) = s.request("tools/list", json!({})).await {
            let differ = crate::install::differing(spec, &listed["result"]["tools"]);
            if !differ.is_empty() {
                let _ = d.db.set_tool_changed(project, name, *version, &differ);
                d.log(format!("the kept server of the installed Tool {name} version {version} serves another definition of {}: it reads changed", differ.join(", ")));
            }
        }
    }
    d.log(format!("the kept server of {name} version {version} started, its unit {}", s.unit));
    Ok(s)
}

/// Records an end of `k`'s server: left `down` after five within 10 minutes (FS-910). Whether it
/// is to be started again.
fn ended(d: &Drome, k: &Key, why: &str) -> bool {
    let mut r = row(d, k);
    let now = crate::db::clock();
    r.ends.push(crate::db::now());
    if r.ends.len() > ENDS {
        let over = r.ends.len() - ENDS;
        r.ends.drain(..over);
    }
    let recent = r.ends.iter().filter_map(|t| humantime::parse_rfc3339(t).ok()).filter(|t| now.duration_since(*t).is_ok_and(|age| age <= WINDOW)).count();
    let down = recent >= ENDS;
    if down {
        r.state = "down".into();
        r.since = crate::db::now();
        d.log(format!("the kept server of {} version {} ended {ENDS} times within 10 minutes: it is left stopped ({why})", k.1, k.2));
    } else {
        d.log(format!("the kept server of {} version {} ended: {why}", k.1, k.2));
    }
    let _ = d.db.set_kept(&k.0, &k.1, k.2, &r);
    !down
}

/// Starts `k`'s server at the apply of its version, before the version is recorded (FS-907,
/// FS-908): the refusal's reason when it does not start. It is held pending until `adopt` or
/// `forget`.
pub async fn prestart(d: &Arc<Drome>, project: &str, name: &str, version: u64, spec: &Value) -> Result<(), String> {
    let k = key(project, name, version);
    if found(&k).is_some() {
        return Ok(());
    }
    // A version applied again after a refusal starts afresh.
    let _ = d.db.set_kept(project, name, version, &KeptRow::default());
    let s = start_unit(d, &k, spec).await?;
    let kept = Arc::new(Kept { key: k.clone(), spec: spec.clone(), running: tokio::sync::Mutex::new(Some(s)), stopped: Default::default(), pending: true.into() });
    SERVERS.lock().unwrap().insert(k, kept);
    Ok(())
}

/// The kept server started for a version the apply recorded: kept from now on, and every version
/// no longer in use stopped (FS-915).
pub fn adopt(d: &Arc<Drome>, project: &str, name: &str, version: u64) {
    if let Some(k) = found(&key(project, name, version)) {
        k.pending.store(false, std::sync::atomic::Ordering::SeqCst);
    }
    let d = d.clone();
    tokio::spawn(async move { reconcile(&d).await });
}

/// After an apply of a kept Tool: its server kept when the version was recorded, stopped when
/// it was not.
pub async fn settle_apply(d: &Arc<Drome>, user: &str, m: &Value, answer: Option<&crate::admission::Answer>) {
    let Ok(Ok(project)) = crate::projects::declare_into(d, user, "Tool", m) else { return };
    let name = m["metadata"]["name"].as_str().unwrap_or_default();
    let Some(version) = m["metadata"]["version"].as_u64().or(answer.and_then(|a| a.version)) else { return };
    match answer {
        Some(a) if a.outcome == "registered" => adopt(d, &project, name, a.version.unwrap_or(version)),
        _ => forget(d, &project, name, version).await,
    }
}

/// The kept server started for a version the apply did not record: stopped.
pub async fn forget(d: &Arc<Drome>, project: &str, name: &str, version: u64) {
    let k = key(project, name, version);
    let got = SERVERS.lock().unwrap().remove(&k);
    if let Some(kept) = got {
        stop(d, &kept).await;
    }
}

async fn stop(d: &Arc<Drome>, kept: &Kept) {
    kept.stopped.store(true, std::sync::atomic::Ordering::SeqCst);
    if let Some(s) = kept.running.lock().await.take() {
        let unit = s.unit.clone();
        s.close(d, "", false).await;
        d.log(format!("the kept server of {} version {} stopped, its unit {unit} removed", kept.key.1, kept.key.2));
    }
}

/// Stops every kept server of the Tool `name` of `project`, and holds none of them any more.
pub async fn stop_all(d: &Arc<Drome>, project: &str, name: &str) {
    let mine: Vec<Arc<Kept>> = {
        let mut all = SERVERS.lock().unwrap();
        let keys: Vec<Key> = all.keys().filter(|k| k.0 == project && k.1 == name).cloned().collect();
        keys.iter().filter_map(|k| all.remove(k)).collect()
    };
    for k in mine {
        stop(d, &k).await;
    }
}

/// A moved Tool's one `/state` goes with it, from `project` to `to` (FS-985): its servers were
/// stopped, and those of the project it is now in start as any kept server's do.
pub fn moved(d: &Drome, project: &str, name: &str, to: &str) {
    let (from, dest) = (state_dir(d, project, name), state_dir(d, to, name));
    let (Some(from), Some(dest)) = (from.parent(), dest.parent()) else { return };
    if !from.exists() {
        return;
    }
    let made = dest.parent().map_or(Ok(()), std::fs::create_dir_all).and_then(|_| std::fs::rename(from, dest));
    if let Err(e) = made {
        d.log(format!("the state of the Tool {name} of {project} could not be moved to {to}: {e}"));
    }
}

/// Stops every kept server of the Tool `name` of `project`, and removes its `/state`: its
/// deletion, before it is answered (FS-916, FS-917).
pub async fn delete(d: &Arc<Drome>, project: &str, name: &str) {
    stop_all(d, project, name).await;
    let dir = state_dir(d, project, name);
    if let Some(tool) = dir.parent() {
        let _ = std::fs::remove_dir_all(tool);
    }
}

/// The versions of kept Tools in use (FS-915): each kept Tool's latest version, not deleted, and
/// each version a job not yet finished names.
fn in_use(d: &Drome) -> HashMap<Key, Value> {
    let mut out = HashMap::new();
    let mut projects = vec![crate::projects::DEFAULT.to_string(), crate::projects::SHARED.to_string()];
    projects.extend(crate::projects::names(&d.db).unwrap_or_default());
    projects.dedup();
    for project in &projects {
        for name in d.db.names_in(project, "Tool").unwrap_or_default() {
            let Ok(Some((version, manifest))) = d.db.resolve_in(project, "Tool", &name, None) else { continue };
            if !is_kept(&manifest["spec"]) || d.db.version_deleted(project, "Tool", &name, version).ok().flatten().is_some() {
                continue;
            }
            out.insert(key(project, &name, version), manifest["spec"].clone());
        }
    }
    // A version a running job was admitted with (FS-248).
    for job in d.db.unfinished_jobs().unwrap_or_default() {
        let job_project = crate::runner::project_of(d, &job);
        for n in crate::runner::admitted_nodes(d, &job).unwrap_or_default() {
            for t in &n.tools {
                let (tool, _) = crate::server_tools::split_ref(t);
                let Ok((name, Some(version))) = crate::admission::parse_ref(tool) else { continue };
                let Ok(Some((held, _, manifest))) = d.db.resolve_from(&job_project, "Tool", &name, Some(version)) else { continue };
                if is_kept(&manifest["spec"]) {
                    out.insert(key(&held, &name, version), manifest["spec"].clone());
                }
            }
        }
    }
    out
}

/// Stops each kept server no longer in use, and starts each in use that runs no server and is not
/// left down.
async fn reconcile(d: &Arc<Drome>) {
    let wanted = in_use(d);
    let gone: Vec<Arc<Kept>> = {
        let mut all = SERVERS.lock().unwrap();
        let keys: Vec<Key> = all.iter().filter(|(k, v)| !wanted.contains_key(*k) && !v.pending.load(std::sync::atomic::Ordering::SeqCst)).map(|(k, _)| k.clone()).collect();
        keys.iter().filter_map(|k| all.remove(k)).collect()
    };
    for k in gone {
        stop(d, &k).await;
    }
    for (k, spec) in wanted {
        if found(&k).is_some() || row(d, &k).state == "down" {
            continue;
        }
        let kept = Arc::new(Kept { key: k.clone(), spec: spec.clone(), running: tokio::sync::Mutex::new(None), stopped: Default::default(), pending: false.into() });
        SERVERS.lock().unwrap().insert(k.clone(), kept.clone());
        launch(d, kept);
    }
}

/// Starts a kept server in a task of its own; one that does not start is counted as an end.
fn launch(d: &Arc<Drome>, kept: Arc<Kept>) {
    let d = d.clone();
    tokio::spawn(async move {
        let mut slot = kept.running.lock().await;
        if slot.is_some() || kept.stopped.load(std::sync::atomic::Ordering::SeqCst) {
            return;
        }
        match start_unit(&d, &kept.key, &kept.spec).await {
            Ok(s) => *slot = Some(s),
            Err(why) => {
                if !ended(&d, &kept.key, &why) {
                    return;
                }
            }
        }
    });
}

/// The kept servers of every version in use, started before drome admits a job (FS-912); drome's
/// start waits for none beyond its Tool's `timeoutSeconds`, and is never refused for it. Then the
/// supervisor, for as long as drome runs.
pub async fn start_all(d: &Arc<Drome>) {
    let wanted = in_use(d);
    let mut starts = Vec::new();
    for (k, spec) in wanted {
        if row(d, &k).state == "down" {
            continue;
        }
        let kept = Arc::new(Kept { key: k.clone(), spec: spec.clone(), running: tokio::sync::Mutex::new(None), stopped: Default::default(), pending: false.into() });
        SERVERS.lock().unwrap().insert(k.clone(), kept.clone());
        let d = d.clone();
        let wait = crate::gateway::timeout_of(&spec) + Duration::from_secs(5);
        starts.push(async move {
            let mut slot = kept.running.lock().await;
            match tokio::time::timeout(wait, start_unit(&d, &kept.key, &kept.spec)).await {
                Ok(Ok(s)) => *slot = Some(s),
                Ok(Err(why)) => {
                    ended(&d, &kept.key, &why);
                }
                Err(_) => {
                    ended(&d, &kept.key, "it did not start within its timeoutSeconds");
                }
            }
        });
    }
    futures_util::future::join_all(starts).await;
    let d = d.clone();
    tokio::spawn(async move {
        let mut n = 0u64;
        loop {
            tokio::time::sleep(TICK).await;
            watch(&d).await;
            n += 1;
            if n % 4 == 0 {
                reconcile(&d).await;
            }
        }
    });
}

/// Each kept server that ended is started again, within 10 seconds of its end (FS-909).
async fn watch(d: &Arc<Drome>) {
    let all: Vec<Arc<Kept>> = SERVERS.lock().unwrap().values().cloned().collect();
    for kept in all {
        if kept.stopped.load(std::sync::atomic::Ordering::SeqCst) || d.stopping.load(std::sync::atomic::Ordering::SeqCst) {
            continue;
        }
        let Ok(mut slot) = kept.running.try_lock() else { continue };
        let Some(s) = slot.as_mut() else { continue };
        if !s.has_exited() {
            continue;
        }
        let why = s.ending().await;
        let s = slot.take().expect("checked");
        s.close(d, "", false).await;
        drop(slot);
        if ended(d, &kept.key, &why) {
            tokio::time::sleep(AGAIN).await;
            launch(d, kept.clone());
        }
    }
}

/// A call's way to a kept server.
pub struct Handle {
    kept: Arc<Kept>,
}

/// The way to the kept server of a version, for a call of it: `tool-server-down` for one left
/// stopped (FS-910), with no unit started.
pub fn handle(d: &Arc<Drome>, project: &str, name: &str, version: u64, spec: &Value) -> Result<Handle, Failure> {
    let k = key(project, name, version);
    if row(d, &k).state == "down" {
        return Err(Failure::ends("transient", format!("{DOWN}: the kept server of the Tool {name} version {version} ended {ENDS} times within 10 minutes and is left stopped: the Tool is applied again, as a new version, to start it")).unsent());
    }
    if let Some(kept) = found(&k) {
        return Ok(Handle { kept });
    }
    // A version in use whose server is not held yet: started now, as the supervisor would.
    let kept = Arc::new(Kept { key: k.clone(), spec: spec.clone(), running: tokio::sync::Mutex::new(None), stopped: Default::default(), pending: false.into() });
    SERVERS.lock().unwrap().insert(k, kept.clone());
    launch(d, kept.clone());
    Ok(Handle { kept })
}

impl Handle {
    /// One request on the kept server's stream, and its answer: `tool-server-ended` when it ends
    /// first (FS-909), `tool-server-down` once it is left stopped.
    pub async fn request(&self, method: &str, params: Value) -> Result<Value, Failure> {
        let until = tokio::time::Instant::now() + RESTART_WAIT;
        loop {
            {
                let mut slot = self.kept.running.lock().await;
                if let Some(s) = slot.as_mut() {
                    if !s.has_exited() {
                        return s.request(method, params).await;
                    }
                }
            }
            if self.kept.stopped.load(std::sync::atomic::Ordering::SeqCst) {
                return Err(Failure::ends("transient", format!("{DOWN}: the kept server of the Tool {} version {} is stopped", self.kept.key.1, self.kept.key.2)).unsent());
            }
            if tokio::time::Instant::now() >= until {
                return Err(Failure::ends("transient", format!("{DOWN}: the kept server of the Tool {} version {} is not running", self.kept.key.1, self.kept.key.2)).unsent());
            }
            tokio::time::sleep(Duration::from_millis(200)).await;
        }
    }

    /// The unit its server runs in now.
    async fn unit(&self) -> Option<String> {
        self.kept.running.lock().await.as_ref().map(|s| s.unit.clone())
    }

    /// Gives the server the artifact `digest` as its file `/artifacts/<digest>` (FS-787).
    pub async fn deliver(&self, d: &Drome, digest: &str) -> Result<(), Failure> {
        let unit = self.unit().await.ok_or_else(|| Failure::ends("transient", format!("{DOWN}: the kept server of the Tool {} is not running", self.kept.key.1)).unsent())?;
        crate::tool_units::deliver_file(d, &unit, digest).map_err(|e| Failure::ends("transient", format!("{}: the artifact sha256:{digest} was not delivered: {e}", crate::tools::NOT_DELIVERED)).unsent())
    }

    /// Where the server wrote `/out/<hex>`, on the host.
    pub async fn out_file(&self, d: &Drome, hex: &str) -> Option<PathBuf> {
        self.unit().await.map(|u| crate::tool_units::out_file(d, &u, hex))
    }
}
