// SPDX-License-Identifier: Apache-2.0

//! A Tool drome starts (ARCHITECTURE.md, "A Tool drome starts (area 10.3)"; FS-779 to FS-785,
//! FS-836 to FS-838): a Tool of class `reads` or `acts` that names a `server`, an image and a
//! command, has that command started in a unit of its own for each call. drome speaks MCP's
//! stdio transport to it, in the modern revision, one JSON message a line, and removes the unit
//! when the call has ended.
//!
//! - **The unit** is made as a program node's is, with the label `drome.role` `tool`: loopback
//!   only, no `/run/drome`, and so no socket of drome's. It holds `/run/tool/resources.json`,
//!   the call's named artifacts read-only at `/artifacts/<hex>`, a directory `/out` of the
//!   call's own, and `/state` where the Tool declares `stateMiB`.
//! - **Resources** are the Tool's, a node's `toolResources` in their place for each figure it
//!   gives (FS-836), taken from the ledger all at once as a Check's are, waited for within the
//!   Tool's `maxWaitSeconds` or the policy's resource wait (FS-780).
//! - **Limits**: the unit is stopped at the Tool's `maxRunSeconds`, on the durable clock from
//!   its start, and at its memory limit; either fails the attempt `budget` (FS-782). A server
//!   that ends before its call has an answer fails it `transient`, `tool-server-ended` (FS-783).
//! - **`/state`** is a filesystem of `stateMiB`, kept in drome's state folder under the SHA-256
//!   of the Tool's name, the call's arguments in canonical JSON and its artifacts' digests,
//!   mounted into one unit at a time; removed when such a call's result is no error, and when no
//!   call has opened it for 30 days on the durable clock (FS-784, FS-838).
//! - **No fallback**: a server that answers its first request with a JSON-RPC error fails the
//!   attempt `policy`, `tool-revision-unsupported` (FS-779).
//! - **Standard error** is kept as a `stream` record of the attempt that made the call (1.16).
use std::collections::HashMap;
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::sync::{Arc, LazyLock, Mutex};
use std::time::{Duration, Instant};

use serde_json::{Value, json};

use crate::Drome;
use crate::mcp::Failure;
use crate::resources::Given;
use crate::runner::{self, Attempt, Resolved};
use crate::streams::Kept;
use crate::units::Profile;

/// The reason of an attempt whose started Tool's server ended before its call had an answer.
pub const SERVER_ENDED: &str = "tool-server-ended";
/// The reason of an attempt whose started Tool's resources were not free within its wait.
pub const RESOURCES_BUSY: &str = "tool-resources-busy";
/// How long the state of a content no call has opened is kept (FS-838).
pub const STATE_KEPT: Duration = Duration::from_secs(30 * 86400);
/// How much of a server's standard error a `tool-server-ended` reason holds (FS-783).
const STDERR_TAIL: usize = 2000;
/// How long a server is given to end once its standard input is closed (TOOLS.md, T-13).
const END_WAIT: Duration = Duration::from_secs(2);
const POLL: Duration = Duration::from_millis(100);
const RESOURCE_POLL: Duration = Duration::from_millis(250);
const STATE_AT: &str = "/state";

/// The containerd labels of a unit that belongs to no job (11.4).
pub const UNIT_LABEL: &str = "org.drome.unit";
pub const TOOL_LABEL: &str = "org.drome.tool";
pub const VERSION_LABEL: &str = "org.drome.tool.version";
pub const CALL_LABEL: &str = "org.drome.call";

/// Whether a Tool's spec names a server drome starts.
pub fn is_started(spec: &Value) -> bool {
    spec["server"].is_object()
}

/// What the unit of a call of `tool` by an attempt of `node` gets (FS-836): the node's
/// `toolResources` for each figure it gives, the Tool's own for the rest, and the run-time
/// limit, the node's or the Tool's `maxRunSeconds`. The wait stays the Tool's.
pub fn resources_for(node: &Value, tool: &Resolved) -> (Value, Option<u64>) {
    let mut resources = match &tool.spec["resources"] {
        Value::Object(m) => Value::Object(m.clone()),
        _ => json!({}),
    };
    let mut limit = tool.spec["maxRunSeconds"].as_u64();
    if let Some(own) = node["toolResources"][&tool.name].as_object() {
        for (k, v) in own {
            match k.as_str() {
                "maxRunSeconds" => limit = v.as_u64().or(limit),
                "maxWaitSeconds" => {}
                _ => resources[k] = v.clone(),
            }
        }
    }
    if let Some(m) = resources.as_object_mut() {
        m.remove("maxRunSeconds");
    }
    (resources, limit)
}

/// Why a node's `toolResources` are refused at admission (FS-837), each naming the node, the
/// Tool and the figure: a Tool the node is not granted, or one that is no started Tool, a figure
/// above the Tool's own or where the Tool declares none, a `gpuKind` other than the Tool's.
/// `tools` are the Tools the job resolved for the node, by name.
pub fn admission_reasons(path: &str, node: &str, own: &Value, tools: &HashMap<String, Value>) -> Vec<String> {
    let mut out = Vec::new();
    let Some(own) = own.as_object() else { return out };
    for (name, figures) in own {
        let at = format!("{path}/toolResources/{name}");
        let Some(spec) = tools.get(name) else {
            out.push(format!("{at}: tool-resources-not-granted: {node} gives resources to {name}, a Tool it is not granted"));
            continue;
        };
        if !is_started(spec) {
            out.push(format!("{at}: tool-resources-not-started: {node} gives resources to {name}, which drome does not start: only a Tool naming a server has a unit to size"));
            continue;
        }
        // A kept Tool's one unit is the Tool's: no call of it is sized (11.4, FS-914).
        if crate::kept::is_kept(spec) {
            out.push(format!("{at}: tool-resources-kept: {node} gives resources to {name}, a kept Tool, whose one unit is the Tool's and sized by it alone"));
            continue;
        }
        for (k, v) in figures.as_object().into_iter().flatten() {
            let theirs = if k == "maxRunSeconds" { &spec["maxRunSeconds"] } else { &spec["resources"][k] };
            match k.as_str() {
                "cpus" | "memoryMiB" | "diskMiB" | "gpus" | "maxRunSeconds" => match (v.as_f64(), theirs.as_f64()) {
                    (Some(_), None) => out.push(format!("{at}/{k}: tool-resources-above: {node} gives {name} {k} {v}, and {name} declares none: the Tool's figures are the most a node may ask")),
                    (Some(mine), Some(most)) if mine > most => {
                        out.push(format!("{at}/{k}: tool-resources-above: {node} gives {name} {k} {v}, above the Tool's own {theirs}"))
                    }
                    _ => {}
                },
                "gpuKind" if v != theirs => out.push(format!("{at}/{k}: tool-resources-above: {node} gives {name} gpuKind {v}, and the Tool's is {theirs}")),
                _ => {}
            }
        }
    }
    out
}

// --- /state

fn state_dir(d: &Drome) -> PathBuf {
    d.state.join("tool-state")
}

/// The key of a call's state: the Tool's name, not its version, the arguments the tool
/// receives in canonical JSON, and its artifacts' digests; where the Tool's `server.stateKey`
/// names arguments, those arguments alone, one the call does not give as `null`, an artifact
/// among them by its digest, as the tool receives it (FS-784).
pub fn state_key(tool: &str, arguments: &Value, artifacts: &[String], keyed: &Value) -> String {
    let content = match keyed.as_array() {
        Some(names) => {
            let of: serde_json::Map<String, Value> =
                names.iter().filter_map(|n| n.as_str()).map(|n| (n.to_string(), arguments.get(n).cloned().unwrap_or(Value::Null))).collect();
            json!({"tool": tool, "stateKey": of})
        }
        None => json!({"tool": tool, "arguments": arguments, "artifacts": artifacts}),
    };
    crate::canon::sha256(&crate::canon::to_vec(&content))
}

/// What calls left in `/state`, by job and call, from the call's end to its settlement (FS-839).
static LEFT: LazyLock<Mutex<HashMap<(String, String), u64>>> = LazyLock::new(|| Mutex::new(HashMap::new()));

/// The `stateBytes` of a call whose unit has ended: None for a call that had no `/state`.
pub fn take_state_bytes(job: &str, call: &str) -> Option<u64> {
    LEFT.lock().unwrap().remove(&(job.to_string(), call.to_string()))
}

/// The sum of the sizes of the files the filesystem in `image` holds, read with `debugfs` as
/// drome made it: no one but root mounts it, and drome is not root.
fn state_bytes(image: &Path) -> Result<u64, String> {
    let mut total = 0u64;
    let mut dirs = vec!["/".to_string()];
    while let Some(dir) = dirs.pop() {
        let out = std::process::Command::new("debugfs")
            .args(["-R", &format!("ls -p \"{dir}\"")])
            .arg(image)
            .output()
            .map_err(|e| format!("debugfs: {e}"))?;
        if !out.status.success() {
            return Err(format!("debugfs: {}", String::from_utf8_lossy(&out.stderr).trim()));
        }
        // `/<inode>/<mode>/<uid>/<gid>/<name>/<size>/`, a directory's size empty.
        for line in String::from_utf8_lossy(&out.stdout).lines() {
            let f: Vec<&str> = line.split('/').collect();
            let [_, inode, mode, _, _, name, size, ..] = f.as_slice() else { continue };
            if *inode == "0" || *name == "." || *name == ".." {
                continue;
            }
            match u32::from_str_radix(mode, 8).unwrap_or(0) & 0o170000 {
                0o040000 => dirs.push(format!("{}/{name}", dir.trim_end_matches('/'))),
                0o100000 => total += size.parse::<u64>().unwrap_or(0),
                _ => {}
            }
        }
    }
    Ok(total)
}

static STATES: LazyLock<Mutex<HashMap<String, Arc<tokio::sync::Mutex<()>>>>> = LazyLock::new(|| Mutex::new(HashMap::new()));

/// A content's state, held by one call: its filesystem's file, and the lock that makes a
/// second call of the same content wait for the first.
pub struct State {
    key: String,
    image: PathBuf,
    mib: u64,
    _held: tokio::sync::OwnedMutexGuard<()>,
}

fn opened_file(d: &Drome, key: &str) -> PathBuf {
    state_dir(d).join(format!("{key}.opened"))
}

fn image_file(d: &Drome, key: &str) -> PathBuf {
    state_dir(d).join(format!("{key}.img"))
}

/// Whose state `key` is: its Tool's name, written at its opening, so that the Tool's deletion
/// finds it (FS-850).
fn tool_file(d: &Drome, key: &str) -> PathBuf {
    state_dir(d).join(format!("{key}.tool"))
}

fn remove_state(d: &Drome, key: &str) {
    let _ = std::fs::remove_file(image_file(d, key));
    let _ = std::fs::remove_file(opened_file(d, key));
    let _ = std::fs::remove_file(tool_file(d, key));
}

/// Removes the state every call of the Tool `tool` left (FS-850): each key whose opening names
/// it. A state a call holds now is removed all the same: its Tool is deleted. How many it removed.
pub fn remove_states_of(d: &Drome, tool: &str) -> usize {
    let Ok(entries) = std::fs::read_dir(state_dir(d)) else { return 0 };
    let mut removed = 0;
    for e in entries.flatten() {
        let path = e.path();
        if path.extension().and_then(|x| x.to_str()) != Some("tool") {
            continue;
        }
        let Some(key) = path.file_stem().and_then(|k| k.to_str()).map(str::to_string) else { continue };
        // Its Tool's name, whatever project it was read in.
        if std::fs::read_to_string(&path).is_ok_and(|named| named.trim().rsplit('/').next() == Some(tool)) {
            remove_state(d, &key);
            removed += 1;
        }
    }
    removed
}

/// Whether the state `key` was last opened more than 30 days ago on the durable clock.
fn lapsed(d: &Drome, key: &str) -> bool {
    let Ok(text) = std::fs::read_to_string(opened_file(d, key)) else { return false };
    let Ok(at) = humantime::parse_rfc3339(text.trim()) else { return false };
    crate::db::clock().duration_since(at).is_ok_and(|age| age > STATE_KEPT)
}

/// Opens the state of `key` for one call, waiting for a call of the same content that holds
/// it: made empty when there is none, or when no call opened it for 30 days (FS-838), its root
/// owned by `owner`; its opening is written beside it.
async fn open_state(d: &Drome, tool: &str, key: &str, mib: u64, owner: u32) -> Result<State, String> {
    let lock = STATES.lock().unwrap().entry(key.to_string()).or_default().clone();
    let held = lock.lock_owned().await;
    std::fs::create_dir_all(state_dir(d)).map_err(|e| format!("{}: {e}", state_dir(d).display()))?;
    let image = image_file(d, key);
    if lapsed(d, key) {
        d.log(format!("the state {key} was opened by no call for 30 days: removed"));
        remove_state(d, key);
    }
    if !image.exists() {
        let (img, key2) = (image.clone(), key.to_string());
        tokio::task::spawn_blocking(move || crate::scratch::make_at(&img, mib, owner))
            .await
            .map_err(|e| e.to_string())?
            .map_err(|e| format!("the state {key2}: {e}"))?;
    }
    std::fs::write(opened_file(d, key), crate::db::now()).map_err(|e| e.to_string())?;
    std::fs::write(tool_file(d, key), tool.split('@').next().unwrap_or(tool)).map_err(|e| e.to_string())?;
    Ok(State { key: key.to_string(), image, mib, _held: held })
}

/// Removes every state no call has opened for 30 days, and that no call holds now: drome's
/// start and its daily pass (FS-838). A state with no record of its opening is given one now.
pub fn sweep_state(d: &Drome) {
    let Ok(entries) = std::fs::read_dir(state_dir(d)) else { return };
    for e in entries.filter_map(|e| e.ok()) {
        let name = e.file_name().to_string_lossy().into_owned();
        let Some(key) = name.strip_suffix(".img") else { continue };
        let held = STATES.lock().unwrap().get(key).is_some_and(|l| l.try_lock().is_err());
        if held {
            continue;
        }
        if !opened_file(d, key).exists() {
            let _ = std::fs::write(opened_file(d, key), crate::db::now());
        } else if lapsed(d, key) {
            d.log(format!("the state {key} was opened by no call for 30 days: removed"));
            remove_state(d, key);
        }
    }
}

/// Sweeps the states once a day, on the durable clock, for as long as drome runs.
pub fn spawn_sweeper(d: &Arc<Drome>) {
    let d = d.clone();
    tokio::spawn(async move {
        loop {
            crate::db::sleep_on_clock(Duration::from_secs(86400)).await;
            sweep_state(&d);
        }
    });
}

// --- resources

/// Takes what a call's unit declares from the ledger for `unit`, all at once, before the unit
/// is created, as a Check's are (7.3): it waits while they are busy, for `wait` seconds, and
/// stops waiting once `stop` has ended. `state_mib` is counted against the host's scratch space
/// beside the unit's own, under `<unit>-state`, while the call holds its state (FS-784). None
/// for a unit that declares nothing to hold.
async fn take_resources(d: &Arc<Drome>, what: &str, resources: &Value, state_mib: Option<u64>, wait: u64, unit: &str, stop: Option<&Attempt>) -> Result<Option<Given>, String> {
    if !crate::resources::declares(resources) && state_mib.is_none() {
        return Ok(None);
    }
    let until = crate::db::clock() + Duration::from_secs(wait);
    let mut logged = false;
    loop {
        {
            let mut ledger = d.ledger.lock().unwrap();
            let mut held = d.db.held_resources().map_err(|e| e.to_string())?;
            held.extend(ledger.values().cloned());
            let given = crate::resources::plan(&d.inventory, &held, resources);
            let state = state_mib.map(|mib| Given { disk_mib: Some(mib), ..Given::default() });
            let fits = crate::resources::fits(&d.inventory, &held, &given) && {
                let mut with = held.clone();
                with.push(given.clone());
                state.as_ref().is_none_or(|s| crate::resources::fits(&d.inventory, &with, s))
            };
            if fits {
                if let Some(s) = state {
                    ledger.insert(format!("{unit}-state"), s);
                }
                if !crate::resources::declares(resources) {
                    return Ok(None);
                }
                ledger.insert(unit.to_string(), given.clone());
                return Ok(Some(given));
            }
        }
        if stop.is_some_and(|a| a.is_ended()) {
            return Err("its attempt ended while it waited for its resources".into());
        }
        if crate::db::clock() >= until {
            return Err(format!("its resources, {}, were not free within its wait of {wait} s", crate::resources::wanted(resources)));
        }
        if !logged {
            d.log(format!("{what} waits for {}", crate::resources::wanted(resources)));
            logged = true;
        }
        tokio::time::sleep(RESOURCE_POLL).await;
    }
}

fn give_back(d: &Arc<Drome>, unit: &str) {
    let mut ledger = d.ledger.lock().unwrap();
    let had = ledger.remove(unit).is_some() | ledger.remove(&format!("{unit}-state")).is_some();
    drop(ledger);
    if had {
        crate::claims::wake(d);
    }
}

// --- the unit

/// Whose unit it is: an attempt's call, or the read of a Tool's definition at its apply, which
/// no attempt makes.
pub struct Owner {
    pub attempt: Option<Arc<Attempt>>,
    pub labels: HashMap<String, String>,
    pub profile: Profile,
    /// What the logs call it.
    pub what: String,
}

impl Owner {
    pub fn of(d: &Drome, a: &Arc<Attempt>, call: &str) -> Owner {
        Owner { attempt: Some(a.clone()), labels: runner::labels(d, a, "tool"), profile: a.profile.clone(), what: call.to_string() }
    }

    /// The owner of the unit an apply reads a definition in (FS-781).
    pub fn apply(d: &Drome, tool: &str) -> Owner {
        let labels = HashMap::from([
            ("drome.role".to_string(), "tool".to_string()),
            (crate::containerd::INSTANCE.to_string(), d.instance.clone()),
            (crate::containerd::RUN.to_string(), crate::containerd::run().to_string()),
        ]);
        Owner { attempt: None, labels, profile: d.seams.profile(), what: format!("the apply of the Tool {tool}") }
    }

    /// The owner of a unit that belongs to no job (11.4): a kept server's, `kept`, and the one
    /// start of an installation, `install`; a direct call's of a started Tool, `call`, names the
    /// call. Each carries the labels `org.drome.unit` and `org.drome.tool`, and a kept server's
    /// `org.drome.tool.version` (ARCHITECTURE.md, "A server drome keeps (area 11.4)").
    pub fn unit_of(d: &Drome, role: &str, project: &str, tool: &str, version: Option<u64>, what: &str) -> Owner {
        let mut o = Owner::apply(d, tool);
        o.labels.insert(UNIT_LABEL.into(), role.into());
        o.labels.insert(TOOL_LABEL.into(), format!("{project}/{tool}"));
        if let Some(v) = version {
            o.labels.insert(VERSION_LABEL.into(), v.to_string());
        }
        o.what = what.to_string();
        o
    }

    fn ended(&self) -> bool {
        self.attempt.as_ref().is_some_and(|a| a.is_ended())
    }
}

/// A started Tool's server, running in its unit for one call.
pub struct Server {
    pub unit: String,
    tool: String,
    dir: PathBuf,
    stdin: Option<std::fs::File>,
    answers: tokio::sync::mpsc::UnboundedReceiver<String>,
    exited: tokio::sync::watch::Receiver<Option<Result<u32, String>>>,
    stderr: tokio::task::JoinHandle<Kept>,
    said: Arc<Mutex<Vec<u8>>>,
    /// Every message sent and received, for the call's execution detail.
    pub lines: Vec<Value>,
    next: u64,
    first: bool,
    wait: Duration,
    due: Option<(std::time::SystemTime, u64)>,
    memory_mib: Option<u64>,
    state: Option<State>,
    owner: Owner,
}

/// What `start` needs of a call.
pub struct Call<'a> {
    pub tool: &'a str,
    /// The call of the Tool it makes, for a server Tool's pair: its state is the call's (FS-889).
    pub call: Option<&'a str>,
    /// The Tool's `server`: its image, its command, its `stateMiB`.
    pub server: &'a Value,
    pub resources: Value,
    pub max_run_seconds: Option<u64>,
    /// How long its resources are waited for.
    pub wait_seconds: u64,
    /// The Tool's `timeoutSeconds`: what each request waits for its answer.
    pub timeout: Duration,
    /// The arguments its tool receives, and the artifacts they name.
    pub arguments: &'a Value,
    pub artifacts: &'a [String],
    /// Whether the unit has `/state`: never at the apply's read (FS-781).
    pub with_state: bool,
    /// Whether its GPUs' pairing with the image is proven first (7.6).
    pub with_gpus: bool,
    /// A kept server's `/state`: the one directory of its Tool, at this path, in place of a
    /// call's content's (11.4, FS-916).
    pub kept_state: Option<PathBuf>,
}

/// The attempt's call of `tool`: what its unit gets, and what it waits.
pub fn call_of<'a>(a: &Attempt, tool: &'a Resolved, arguments: &'a Value, artifacts: &'a [String]) -> Call<'a> {
    let (resources, max_run_seconds) = resources_for(&a.decl, tool);
    let wait_seconds = crate::resources::wait_of(&tool.spec["resources"], &a.policy.spec).unwrap_or(0);
    Call {
        tool: &tool.name,
        call: tool.call.as_deref(),
        server: &tool.spec["server"],
        resources,
        max_run_seconds,
        wait_seconds,
        timeout: crate::gateway::timeout_of(&tool.spec),
        arguments,
        artifacts,
        with_state: true,
        with_gpus: true,
        kept_state: None,
    }
}

/// Gives a running unit the artifact `digest` as its file `/artifacts/<digest>`: a kept server's,
/// whose unit lives across calls (11.4).
pub(crate) fn deliver_file(d: &Drome, unit: &str, digest: &str) -> std::io::Result<()> {
    let file = unit_dir(d, unit).join("artifacts").join(digest);
    if file.exists() {
        return Ok(());
    }
    link(d, digest, &file)
}

fn unit_dir(d: &Drome, unit: &str) -> PathBuf {
    d.state.join("tool-units").join(unit)
}

/// Where the unit of a call wrote `/out/<hex>`, on the host.
pub fn out_file(d: &Drome, unit: &str, hex: &str) -> PathBuf {
    unit_dir(d, unit).join("out").join(hex)
}

fn link(d: &Drome, digest: &str, file: &Path) -> std::io::Result<()> {
    let (stored, _) = d
        .store
        .file(digest)?
        .ok_or_else(|| std::io::Error::new(std::io::ErrorKind::NotFound, format!("{digest} is not in the store")))?;
    if std::fs::hard_link(&stored, file).is_err() {
        std::fs::copy(&stored, file)?;
    }
    Ok(())
}

/// Starts the server of one call in a unit of its own: its state opened, its resources taken,
/// its image proven on its GPUs, its unit created and its task started with its three streams.
pub async fn start(d: &Arc<Drome>, owner: Owner, c: Call<'_>) -> Result<Server, Failure> {
    let unit = format!("{}-t{:04x}", owner.attempt.as_ref().map(|a| a.id.clone()).unwrap_or_else(|| format!("apply-{:08x}", rand::random::<u32>())), rand::random::<u16>());
    let what = format!("{}: the server of the Tool {}", owner.what, c.tool);
    let state_mib = c.server["stateMiB"].as_u64().filter(|_| c.with_state && c.kept_state.is_none());
    let state = match state_mib {
        Some(mib) => {
            let key = state_key(&crate::server_tools::offered(c.tool, c.call), c.arguments, c.artifacts, &c.server["stateKey"]);
            let uid = if owner.profile.has("user-namespace") { crate::units::host_id(&json!({"linux": {"uidMappings": []}}), crate::image::UID as u64) } else { crate::image::UID };
            Some(open_state(d, c.tool, &key, mib, uid).await.map_err(|e| Failure::plain(format!("{what} could not be started: {e}")).unsent())?)
        }
        None => None,
    };
    let given = match take_resources(d, &what, &c.resources, state_mib, c.wait_seconds, &unit, owner.attempt.as_deref()).await {
        Ok(g) => g,
        Err(e) => return Err(Failure::ends("transient", format!("{RESOURCES_BUSY}: {what} was not started: {e}")).unsent()),
    };
    match try_start(d, owner, &c, &unit, given, state).await {
        Ok(s) => Ok(s),
        Err(e) => {
            let _ = runner::remove_unit(d, &unit).await;
            give_back(d, &unit);
            let _ = std::fs::remove_dir_all(unit_dir(d, &unit));
            let _ = std::fs::remove_dir_all(d.state.join("units").join(&unit));
            Err(match e {
                Refused::Capability(reason) => Failure::ends("capability", reason).unsent(),
                Refused::Other(e) => Failure::plain(format!("{what} could not be started: {e}")).unsent(),
            })
        }
    }
}

enum Refused {
    /// Its image is not proven on a GPU it was given (7.6).
    Capability(String),
    Other(String),
}

impl From<String> for Refused {
    fn from(e: String) -> Refused {
        Refused::Other(e)
    }
}

impl From<&str> for Refused {
    fn from(e: &str) -> Refused {
        Refused::Other(e.to_string())
    }
}

async fn try_start(d: &Arc<Drome>, owner: Owner, c: &Call<'_>, unit: &str, given: Option<Given>, state: Option<State>) -> Result<Server, Refused> {
    let image_name = c.server["image"].as_str().ok_or("the Tool's server names no image")?;
    let image = d.ctrd.unpacked(image_name).await.map_err(|e| format!("the image {image_name}: {e}"))?;
    if let (Some(given), Some(a), true) = (&given, &owner.attempt, c.with_gpus) {
        if let Some(reason) = crate::gpu_probes::prove(d, a, image_name, &image, given).await? {
            return Err(Refused::Capability(reason));
        }
    }
    let command: Vec<String> = c.server["command"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(str::to_string)).collect();

    // Its folders: /run/tool, read-only, with resources.json; /artifacts, read-only, the named
    // artifacts by their digests; /out, the call's own, writable by the unit's user.
    let dir = unit_dir(d, unit);
    let io = |e: std::io::Error| format!("{}: {e}", dir.display());
    let (run, artifacts, out) = (dir.join("run"), dir.join("artifacts"), dir.join("out"));
    for (p, mode) in [(&run, 0o755), (&artifacts, 0o755), (&out, 0o777)] {
        std::fs::create_dir_all(p).map_err(io)?;
        std::fs::set_permissions(p, std::fs::Permissions::from_mode(mode)).map_err(io)?;
    }
    for digest in c.artifacts {
        link(d, digest, &artifacts.join(digest)).map_err(|e| format!("the artifact {digest}: {e}"))?;
    }
    let mut spec = crate::units::program_spec(unit, &command, &image.config, &run, &owner.profile);
    let mounts = spec["mounts"].as_array_mut().ok_or("a unit's spec has no mounts")?;
    // No /run/drome, and so no socket of drome's: its folder stands at /run/tool.
    for m in mounts.iter_mut().filter(|m| m["destination"] == crate::units::ATTEMPT_MOUNT) {
        m["destination"] = json!("/run/tool");
    }
    mounts.push(json!({"destination": "/artifacts", "type": "bind", "source": artifacts.display().to_string(),
                       "options": ["rbind", "ro", "nosuid", "nodev", "noexec"]}));
    mounts.push(json!({"destination": "/out", "type": "bind", "source": out.display().to_string(),
                       "options": ["rbind", "rw", "nosuid", "nodev", "noexec"]}));
    // A kept server's /state is its Tool's one directory, under drome's state directory, mounted
    // in each of its units and writable by the unit's user (11.4, FS-916).
    if let Some(state_dir) = &c.kept_state {
        std::fs::create_dir_all(state_dir).map_err(|e| format!("{}: {e}", state_dir.display()))?;
        std::fs::set_permissions(state_dir, std::fs::Permissions::from_mode(0o777)).map_err(|e| format!("{}: {e}", state_dir.display()))?;
        mounts.push(json!({"destination": STATE_AT, "type": "bind", "source": state_dir.display().to_string(),
                           "options": ["rbind", "rw", "nosuid", "nodev", "noexec"]}));
    }
    let mut scratch = None;
    if let Some(given) = &given {
        crate::resources::write_given(&run, given)?;
        crate::resources::apply(&mut spec, &d.inventory, given);
        scratch = crate::scratch::give(&d.state, unit, &mut spec, given)?;
    }
    let mut image = match &scratch {
        Some(_) => crate::containerd::Image { chain_id: d.ctrd.with_work(&image).await?, ..image },
        None => image,
    };
    if state.is_some() {
        image = crate::containerd::Image { chain_id: d.ctrd.with_dir(&image, STATE_AT.trim_start_matches('/')).await?, ..image };
        spec["mounts"].as_array_mut().ok_or("a unit's spec has no mounts")?.push(crate::scratch::spec_mount_at(unit, STATE_AT));
    }
    let (creating, mut rootfs) = runner::create_unit(d, unit, &image, &spec, owner.labels.clone()).await?;
    if let Some(a) = &owner.attempt {
        a.units.lock().unwrap().push(unit.to_string());
        runner::register_unit(d, a, unit, "tool", &image.digest);
    }
    if let Some((s, unkept)) = scratch {
        unkept.keep();
        crate::scratch::mount_into(&mut rootfs, &s);
    }
    if let Some(s) = &state {
        crate::scratch::mount_at(&mut rootfs, &crate::scratch::Scratch { image: s.image.clone() }, STATE_AT);
    }

    // Its three streams are FIFOs of its own, opened before the task exists.
    let fifos = d.state.join("units").join(unit);
    std::fs::create_dir_all(&fifos).map_err(|e| e.to_string())?;
    let (stdin, stdout, stderr) = (fifos.join("stdin"), fifos.join("stdout"), fifos.join("stderr"));
    let out_reader = crate::sandbox::fifo_reader(&stdout).map_err(|e| format!("{}: {e}", stdout.display()))?;
    let err_reader = crate::sandbox::fifo_reader(&stderr).map_err(|e| format!("{}: {e}", stderr.display()))?;
    // Held open for reading and writing, the FIFO keeps what is written until the server reads it.
    let _ = crate::sandbox::fifo_reader(&stdin).map_err(|e| format!("{}: {e}", stdin.display()))?;
    let writer = std::fs::OpenOptions::new().read(true).write(true).open(&stdin).map_err(|e| format!("{}: {e}", stdin.display()))?;
    d.ctrd.create_task_stdio(unit, rootfs, &stdin, &stdout, &stderr).await?;
    if d.made.is_stopping() {
        return Err("drome is stopping: the unit is not started".to_string().into());
    }
    d.ctrd.start_created(unit).await?;
    drop(creating);
    d.log(format!("{}: tool unit {unit} started for {}, isolation {}", owner.what, c.tool, owner.profile.isolation()));

    // Answers are read a line at a time while the server runs; its standard error is kept.
    let (tx, answers) = tokio::sync::mpsc::unbounded_channel();
    tokio::task::spawn_blocking(move || {
        use std::io::BufRead;
        let Ok(f) = crate::sandbox::blocking(out_reader) else { return };
        for line in std::io::BufReader::new(f).lines() {
            let Ok(l) = line else { break };
            if tx.send(l).is_err() {
                break;
            }
        }
    });
    let said = Arc::new(Mutex::new(Vec::new()));
    let said2 = said.clone();
    let stderr = tokio::task::spawn_blocking(move || {
        use std::io::Read;
        let mut kept = Kept::default();
        let Ok(mut f) = crate::sandbox::blocking(err_reader) else { return kept };
        let mut buf = [0u8; 8192];
        loop {
            match f.read(&mut buf) {
                Ok(0) | Err(_) => break,
                Ok(n) => {
                    kept.push(&buf[..n]);
                    let mut tail = said2.lock().unwrap();
                    tail.extend_from_slice(&buf[..n]);
                    let over = tail.len().saturating_sub(STDERR_TAIL);
                    tail.drain(..over);
                }
            }
        }
        kept
    });
    let (gone, exited) = tokio::sync::watch::channel(None);
    let (d2, unit2) = (d.clone(), unit.to_string());
    tokio::spawn(async move {
        let status = d2.ctrd.wait(&unit2, "").await;
        let _ = gone.send(Some(status));
    });
    Ok(Server {
        unit: unit.to_string(),
        tool: c.tool.to_string(),
        dir,
        stdin: Some(writer),
        answers,
        exited,
        stderr,
        said,
        lines: Vec::new(),
        next: 0,
        first: true,
        wait: c.timeout,
        due: c.max_run_seconds.map(|s| (crate::db::clock() + Duration::from_secs(s), s)),
        memory_mib: given.as_ref().and_then(|g| g.memory_mib),
        state,
        owner,
    })
}

impl Server {
    /// Whether its server has ended.
    pub fn has_exited(&self) -> bool {
        self.exited.borrow().is_some()
    }

    /// How its server ended, as a `tool-server-ended` reason gives it.
    pub async fn ending(&mut self) -> String {
        self.ended().await.message
    }

    /// How the attempt ends whose server ended before its call had an answer: at its memory
    /// limit, `budget`; when the host ran out of memory, `transient`; otherwise `transient`,
    /// `tool-server-ended`, with its exit status and the end of its standard error (FS-782,
    /// FS-783).
    async fn ended(&mut self) -> Failure {
        let status = self.exited.borrow().clone();
        // Its last words reach drome a moment after its exit does.
        tokio::time::sleep(Duration::from_millis(200)).await;
        let events = crate::resources::memory_events(&self.unit);
        if let (Some(mib), Some((at_limit, kills))) = (self.memory_mib, events) {
            if kills > 0 && at_limit > 0 {
                return Failure::ends("budget", format!("memory: the server of the Tool {} went past its memory limit of {mib} MiB, and the kernel killed {kills} of its processes", self.tool));
            }
            if kills > 0 {
                return Failure::ends("transient", format!("{}; it was the server of the Tool {}", runner::HOST_MEMORY, self.tool));
            }
        }
        let status = match status {
            Some(Ok(s)) => format!("the exit status {s}"),
            Some(Err(e)) => format!("no exit status ({e})"),
            None => "its standard output closed".to_string(),
        };
        let tail = String::from_utf8_lossy(&self.said.lock().unwrap()).trim().to_string();
        Failure::ends("transient", format!("{SERVER_ENDED}: the server of the Tool {} ended with {status} before its call had an answer; its standard error ends: {tail}", self.tool))
    }

    fn answer_to(&mut self, line: &str, id: u64) -> Option<Value> {
        let v: Value = serde_json::from_str(line).ok()?;
        (v["id"] == id).then_some(v)
    }

    /// One request of the modern revision on the server's standard input, and its answer from
    /// its standard output, waited for within the Tool's `timeoutSeconds`. It ends early when
    /// the server ends, at the unit's run-time limit, and when its attempt has ended.
    pub async fn request(&mut self, method: &str, params: Value) -> Result<Value, Failure> {
        self.next += 1;
        let id = self.next;
        let message = json!({"jsonrpc": "2.0", "id": id, "method": method, "params": crate::mcp::modern_params(params, &crate::mcp::client_capabilities())});
        self.lines.push(json!({"sent": message}));
        let mut line = message.to_string().into_bytes();
        line.push(b'\n');
        let writer = self.stdin.as_ref().and_then(|f| f.try_clone().ok()).ok_or_else(|| Failure::plain("the server's standard input is closed".into()))?;
        tokio::task::spawn_blocking(move || {
            use std::io::Write;
            let mut w = writer;
            w.write_all(&line)
        })
        .await
        .map_err(|e| Failure::plain(e.to_string()))?
        .map_err(|e| Failure::plain(format!("writing to the server's standard input: {e}")))?;
        let began = Instant::now();
        let mut gone = self.exited.borrow().is_some();
        loop {
            // What it wrote before it ended is read first.
            while let Ok(l) = self.answers.try_recv() {
                if let Some(v) = self.answer_to(&l, id) {
                    return self.answered(v);
                }
            }
            if gone {
                return Err(self.ended().await);
            }
            tokio::select! {
                biased;
                l = self.answers.recv() => match l {
                    Some(l) => {
                        if let Some(v) = self.answer_to(&l, id) {
                            return self.answered(v);
                        }
                    }
                    None => gone = true,
                },
                _ = self.exited.changed() => {
                    // Its last line may still be on its way.
                    tokio::time::sleep(Duration::from_millis(100)).await;
                    gone = true;
                }
                _ = tokio::time::sleep(POLL) => {
                    if let Some((due, limit)) = self.due {
                        if crate::db::clock() >= due {
                            return Err(Failure::ends("budget", format!("run-time: the server of the Tool {} was still running at its run-time limit, maxRunSeconds {limit}", self.tool)));
                        }
                    }
                    if began.elapsed() >= self.wait {
                        return Err(Failure::fact("timed out", format!("the server of the Tool {} gave no answer to {method} for {} s", self.tool, self.wait.as_secs_f64())));
                    }
                    if self.owner.ended() {
                        return Err(Failure::plain("its attempt has ended".into()));
                    }
                }
            }
        }
    }

    fn answered(&mut self, v: Value) -> Result<Value, Failure> {
        self.lines.push(json!({"received": v}));
        let first = std::mem::replace(&mut self.first, false);
        // No fallback to `initialize` on this stream (FS-779).
        if let (true, Some(e)) = (first, v.get("error")) {
            return Err(Failure::policy(format!(
                "{}: the server of the Tool {} answered its first request with the error {}: it does not take MCP's revision {}, and a server drome starts is opened in no other",
                crate::mcp::REVISION_UNSUPPORTED,
                self.tool,
                crate::canon::to_string(e),
                crate::mcp::MODERN
            )));
        }
        Ok(v)
    }

    /// Ends the call's unit: its standard input closed, the server given a moment to end, its
    /// unit removed, what it held given back, its standard error kept as a `stream` record of
    /// the attempt, and its state removed when `done` — the call's result was no error — and
    /// kept otherwise (FS-784). Gives the messages exchanged.
    pub async fn close(mut self, d: &Arc<Drome>, call: &str, done: bool) -> Vec<Value> {
        self.stdin.take();
        if self.exited.borrow().is_none() {
            let _ = d.ctrd.close_stdin(&self.unit, "").await;
            let _ = tokio::time::timeout(END_WAIT, self.exited.changed()).await;
        }
        if let Err(e) = runner::remove_unit(d, &self.unit).await {
            d.log(format!("{}: the tool unit {} could not be removed: {e}", self.owner.what, self.unit));
        }
        give_back(d, &self.unit);
        // Removing the unit closes its end of the FIFOs, so the read of its standard error ends.
        let kept = tokio::time::timeout(Duration::from_secs(10), &mut self.stderr).await.ok().and_then(|r| r.ok()).unwrap_or_default();
        if let Some(a) = &self.owner.attempt {
            a.units.lock().unwrap().retain(|u| u != &self.unit);
            if kept.total > 0 {
                if let Err(e) = keep_stderr(d, a, call, &self.tool, &self.unit, &kept) {
                    d.log(format!("{call}: the standard error of {} could not be kept: {e}", self.unit));
                }
            }
        }
        if let Some(s) = self.state.take() {
            // What it left, once its unit has ended and after the removal a good result brings
            // (FS-839).
            let left = if done {
                remove_state(d, &s.key);
                0
            } else {
                let image = s.image.clone();
                match tokio::task::spawn_blocking(move || state_bytes(&image)).await.map_err(|e| e.to_string()).and_then(|r| r) {
                    Ok(n) => n,
                    Err(e) => {
                        d.log(format!("{call}: what the state {} holds could not be read: {e}", s.key));
                        0
                    }
                }
            };
            if let Some(a) = &self.owner.attempt {
                LEFT.lock().unwrap().insert((a.job.clone(), call.to_string()), left);
            }
            d.log(format!("{}: the state {} of {} MiB is {}", self.owner.what, s.key, s.mib, if done { "removed: its call's result is no error" } else { "kept" }));
        }
        let _ = std::fs::remove_dir_all(&self.dir);
        let _ = std::fs::remove_dir_all(d.state.join("units").join(&self.unit));
        std::mem::take(&mut self.lines)
    }
}

/// A started server's standard error, stored under the labels of what its attempt read and
/// recorded as a `stream` of the attempt, naming the call, the Tool and the unit (1.16).
fn keep_stderr(d: &Drome, a: &Attempt, call: &str, tool: &str, unit: &str, kept: &Kept) -> Result<(), String> {
    let labels = crate::labels::of_attempt(d, a, &[])?;
    let digest = d.store.put(&kept.stored()).map_err(|e| e.to_string())?;
    crate::labels::record(&d.db, &digest, &labels)?;
    let body = json!({"attempt": a.id, "call": call, "tool": tool, "unit": unit, "name": "stderr", "digest": digest, "bytes": kept.total, "cut": kept.cut()});
    d.db.append(&a.job, "", &[crate::records::Record { kind: crate::streams::KIND, body }]).map_err(|e| e.to_string())?;
    Ok(())
}

/// Reads a started Tool's definition by starting its server once (FS-781): a unit with the
/// Tool's processors and memory, no GPU and no `/state`, waited for within the Tool's
/// `timeoutSeconds`, sent one `tools/list`; the entry named as the Tool, or why the version is
/// refused, `definition-not-read`.
pub async fn read_definition(d: &Arc<Drome>, name: &str, spec: &Value) -> Result<crate::definitions::Served, String> {
    let image = spec["server"]["image"].as_str().unwrap_or_default();
    let refuse = |why: String| format!("{}: the definition of {name} could not be read by starting its server, the image {image}: {why}", crate::definitions::NOT_READ);
    let tools = read_list(d, name, spec).await?;
    crate::definitions::served_entry(name, &tools).map_err(refuse)
}

/// Every tool a started Tool's server lists, read by starting it once (FS-781, FS-873): a unit
/// with the Tool's processors and memory, no GPU and no `/state`, waited for within the Tool's
/// `timeoutSeconds`, sent one `tools/list`; or why the version is refused, `definition-not-read`.
pub async fn read_list(d: &Arc<Drome>, name: &str, spec: &Value) -> Result<Value, String> {
    let image = spec["server"]["image"].as_str().unwrap_or_default();
    let refuse = |why: String| format!("{}: the definition of {name} could not be read by starting its server, the image {image}: {why}", crate::definitions::NOT_READ);
    let timeout = crate::gateway::timeout_of(spec);
    let mut resources = json!({});
    for k in ["cpus", "memoryMiB"] {
        if !spec["resources"][k].is_null() {
            resources[k] = spec["resources"][k].clone();
        }
    }
    let arguments = json!({});
    let call = Call {
        tool: name,
        call: None,
        server: &spec["server"],
        resources,
        max_run_seconds: None,
        wait_seconds: timeout.as_secs(),
        timeout,
        arguments: &arguments,
        artifacts: &[],
        with_state: false,
        with_gpus: false,
        kept_state: None,
    };
    let mut server = start(d, Owner::apply(d, name), call).await.map_err(|f| refuse(f.message))?;
    let answer = server.request("tools/list", json!({})).await;
    server.close(d, "", false).await;
    let answer = answer.map_err(|f| refuse(f.message))?;
    if let Some(e) = answer.get("error") {
        return Err(refuse(format!("tools/list answered the error {}", crate::canon::to_string(e))));
    }
    Ok(answer["result"]["tools"].clone())
}


#[cfg(test)]
mod tests {
    use super::*;

    fn tool(spec: Value) -> Resolved {
        Resolved::new("t", 1, spec)
    }

    #[test]
    fn a_nodes_figures_stand_in_place_of_the_tools() {
        let t = tool(json!({"server": {"image": "i", "command": ["c"]}, "resources": {"cpus": 2, "memoryMiB": 1024, "maxWaitSeconds": 60}, "maxRunSeconds": 30}));
        assert_eq!(resources_for(&json!({}), &t), (json!({"cpus": 2, "memoryMiB": 1024, "maxWaitSeconds": 60}), Some(30)));
        let node = json!({"toolResources": {"t": {"memoryMiB": 256, "maxRunSeconds": 5}, "other": {"cpus": 1}}});
        assert_eq!(resources_for(&node, &t), (json!({"cpus": 2, "memoryMiB": 256, "maxWaitSeconds": 60}), Some(5)));
        // A Tool declaring nothing gives its unit nothing to hold.
        let bare = tool(json!({"server": {"image": "i", "command": ["c"]}}));
        let (r, limit) = resources_for(&json!({}), &bare);
        assert!(!crate::resources::declares(&r) && limit.is_none());
    }

    #[test]
    fn a_node_asks_a_started_tool_for_no_more_than_it_allows() {
        let tools = HashMap::from([
            ("t".to_string(), json!({"server": {"image": "i", "command": ["c"]}, "resources": {"memoryMiB": 1024, "gpus": 1, "gpuKind": "g1"}, "maxRunSeconds": 60})),
            ("e".to_string(), json!({"endpoint": "mcp://h/mcp"})),
        ]);
        let why = |own: Value| admission_reasons("/spec/nodes/0", "n1", &own, &tools);
        assert!(why(json!({"t": {"memoryMiB": 512, "gpus": 1, "gpuKind": "g1", "maxRunSeconds": 60}})).is_empty());
        let above = why(json!({"t": {"memoryMiB": 2048}}));
        assert!(above.len() == 1 && above[0].contains("n1") && above[0].contains(" t ") && above[0].contains("memoryMiB"), "{above:?}");
        let none = why(json!({"t": {"cpus": 1}}));
        assert!(none.len() == 1 && none[0].contains("cpus") && none[0].contains("declares none"), "{none:?}");
        assert!(why(json!({"t": {"maxRunSeconds": 61}}))[0].contains("maxRunSeconds"));
        assert!(why(json!({"t": {"gpuKind": "g2"}}))[0].contains("gpuKind"));
        let endpoint = why(json!({"e": {"memoryMiB": 64}}));
        assert!(endpoint.len() == 1 && endpoint[0].contains(" e,") && endpoint[0].contains("does not start"), "{endpoint:?}");
        let ungranted = why(json!({"x": {"memoryMiB": 64}}));
        assert!(ungranted.len() == 1 && ungranted[0].contains("not granted"), "{ungranted:?}");
    }

    #[test]
    fn a_state_is_keyed_by_the_tool_its_arguments_and_its_artifacts() {
        let k = |tool: &str, args: Value, arts: &[&str]| state_key(tool, &args, &arts.iter().map(|a| a.to_string()).collect::<Vec<_>>(), &Value::Null);
        assert_eq!(k("t", json!({"x": 1, "y": 2}), &[]), k("t", json!({"y": 2, "x": 1}), &[]));
        assert_ne!(k("t", json!({"x": 1}), &[]), k("t", json!({"x": 2}), &[]));
        assert_ne!(k("t", json!({"x": 1}), &[]), k("u", json!({"x": 1}), &[]));
        assert_ne!(k("t", json!({"x": 1}), &["a"]), k("t", json!({"x": 1}), &["b"]));
    }

    #[test]
    fn a_state_key_names_the_arguments_that_key_it() {
        let by = |args: Value, arts: &[&str], names: Value| state_key("t", &args, &arts.iter().map(|a| a.to_string()).collect::<Vec<_>>(), &names);
        // Those arguments alone: another argument, and an artifact outside them, change nothing.
        assert_eq!(by(json!({"x": 1, "y": 1}), &[], json!(["x"])), by(json!({"x": 1, "y": 2}), &["a"], json!(["x"])));
        assert_ne!(by(json!({"x": 1, "y": 2}), &[], json!(["x"])), by(json!({"x": 2, "y": 2}), &[], json!(["x"])));
        // One the call does not give equals one another call does not give, and is no value given.
        assert_eq!(by(json!({"y": 1}), &[], json!(["x"])), by(json!({}), &[], json!(["x"])));
        assert_ne!(by(json!({}), &[], json!(["x"])), by(json!({"x": 0}), &[], json!(["x"])));
        // It is no key of all the arguments.
        assert_ne!(by(json!({"x": 1}), &[], json!(["x"])), by(json!({"x": 1}), &[], Value::Null));
    }
}
