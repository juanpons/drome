// SPDX-License-Identifier: Apache-2.0

//! A call of a Tool others wrote (ARCHITECTURE.md, "Tools others write, from areas 10.1 to
//! 10.7"): what the proxy makes between a call's intent and its settlement, for an endpoint
//! Tool and for a Tool drome starts alike.
//!
//! - **A kept run** (10.2): a `tools/call` answered with `resultType` `task` is asked about
//!   with `tasks/get`, one at a time, no sooner than the task's `pollIntervalMs`, until it has
//!   ended. Its id is recorded with the call, as a `task` record, before drome first asks, so
//!   that a drome that starts again asks about it and sends no second call (FS-771, FS-772).
//!   Each status message that differs from the one before is a `task-status` record (FS-777).
//!   The Tool's `timeoutSeconds` bounds each request, its `maxRunSeconds` an endpoint's task
//!   (FS-773); a task is cancelled when its attempt ends (FS-774), and when it asks for input,
//!   which drome never answers (FS-778).
//! - **Artifacts beside a call** (10.4): an argument `{"drome/artifact": <input or digest>}` is
//!   rewritten into `{"artifact": "sha256:<hex>", "bytes": n}` and the artifact delivered before
//!   the call, by `PUT <endpoint>/artifacts/<hex>` unless `HEAD` answers 200, or as the file
//!   `/artifacts/<hex>` of a started Tool's unit (FS-786, FS-787); an artifact a result's
//!   `structuredContent` names is fetched, by `GET` or from `/out/<hex>`, hashed as it is
//!   written and stored only when its digest and size match (FS-788, FS-789).
//!
//! The whole of it runs in a task of its own: the unit's request that asked for the call is
//! dropped when its unit goes, and a kept run must still be cancelled then.
use std::sync::Arc;
use std::time::Duration;

use serde_json::{Value, json};

use crate::Drome;
use crate::mcp::{Exchange, Failure};
use crate::records::*;
use crate::runner::{Attempt, Resolved};
use crate::tool_units::{self, Server};

/// What a caller writes to name an artifact in a call's arguments.
pub const NAMES_ARTIFACT: &str = "drome/artifact";
pub const NOT_READABLE: &str = "artifact-not-readable";
pub const NOT_DELIVERED: &str = "artifact-not-delivered";
pub const NOT_FETCHED: &str = "artifact-not-fetched";
pub const TASK_FAILED: &str = "task-failed";
pub const TASK_LOST: &str = "task-lost";
pub const TASK_CANCELLED: &str = "task-cancelled";
pub const ASKED_INPUT: &str = "tool-asked-input";
/// How often a task is asked about when it gives no interval, and the least drome waits.
const DEFAULT_POLL_MS: u64 = 5000;
const LEAST_POLL_MS: u64 = 250;
/// The JSON-RPC error of a task its server no longer knows.
const UNKNOWN_TASK: i64 = -32602;

/// Whether area 10.4 binds a Tool: an endpoint Tool, of either revision, or a started Tool;
/// never a `sandbox` Tool, nor drome's ssh Tool (FS-786).
pub fn carries_artifacts(spec: &Value) -> bool {
    tool_units::is_started(spec) || (spec["endpoint"].as_str().is_some_and(|e| e.starts_with("mcp://")) && !crate::definitions::is_ssh(spec))
}

/// The digest an input's name stands for, as `drome-input` names inputs: its producer, a named
/// output as `<node>/<output>`, a Dataset's item by its path, `<dataset>/<n>` or
/// `<dataset>/<path>`.
pub fn input_named(a: &Attempt, name: &str) -> Option<String> {
    a.inputs
        .iter()
        .find(|i| {
            let from = match &i.output {
                Some(o) => format!("{}/{o}", i.from),
                None => i.from.clone(),
            };
            let item = i.dataset.as_ref().map(|ds| {
                let path = i.path.clone().unwrap_or_default();
                vec![path.clone(), format!("{ds}/{}", i.item.map(|n| n.to_string()).unwrap_or_default()), format!("{ds}/{path}")]
            });
            match item {
                Some(names) => names.iter().any(|n| !n.is_empty() && n == name),
                // A Model's weights are named as the node names the Model, or with the
                // version its admission resolved: `tiny`, or `tiny@1` (FS-791, FS-806).
                None => from == name || i.model.as_deref().and_then(|m| m.rsplit_once('@')).is_some_and(|(model, _)| model == name),
            }
        })
        .map(|i| i.artifact.clone())
}

/// The artifacts of the items the input `name` gives, in the items' order, when `name` is a
/// Dataset the node reads: an input that reads a Dataset's items is a list (FS-786, FS-791).
pub fn items_named(a: &Attempt, name: &str) -> Option<Vec<String>> {
    let items: Vec<String> = a.inputs.iter().filter(|i| i.dataset.as_deref() == Some(name)).map(|i| i.artifact.clone()).collect();
    (!items.is_empty()).then_some(items)
}

fn bare(digest: &str) -> Option<&str> {
    let hex = digest.strip_prefix("sha256:").unwrap_or(digest);
    (hex.len() == 64 && hex.bytes().all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase())).then_some(hex)
}

/// `arguments` with every `{"drome/artifact": <name or digest>}`, at any depth, replaced by
/// `{"artifact": "sha256:<hex>", "bytes": n}`, the name of an input that reads a Dataset's
/// items by the list of those objects in the items' order, and the digests named, in order; or
/// the name the attempt may not read (FS-786).
pub fn name_artifacts(d: &Drome, a: &Attempt, arguments: &Value) -> Result<(Value, Vec<String>), String> {
    fn one(d: &Drome, a: &Attempt, name: &str, digest: String, found: &mut Vec<String>) -> Result<Value, String> {
        let readable = crate::unit_api::readable(d, a, &digest).map_err(|_| name.to_string())?;
        let size = d.store.size(&digest).ok().flatten();
        match (readable, size) {
            (true, Some(bytes)) => {
                if !found.contains(&digest) {
                    found.push(digest.clone());
                }
                Ok(json!({"artifact": format!("sha256:{digest}"), "bytes": bytes}))
            }
            _ => Err(name.to_string()),
        }
    }
    fn walk(d: &Drome, a: &Attempt, v: &Value, found: &mut Vec<String>) -> Result<Value, String> {
        match v {
            Value::Object(m) if m.len() == 1 && m.contains_key(NAMES_ARTIFACT) => {
                let name = m[NAMES_ARTIFACT].as_str().ok_or_else(|| m[NAMES_ARTIFACT].to_string())?;
                if let Some(digest) = input_named(a, name) {
                    return one(d, a, name, digest, found);
                }
                if let Some(items) = items_named(a, name) {
                    return Ok(Value::Array(items.into_iter().map(|digest| one(d, a, name, digest, found)).collect::<Result<_, String>>()?));
                }
                let digest = bare(name).map(str::to_string).ok_or_else(|| name.to_string())?;
                one(d, a, name, digest, found)
            }
            Value::Object(m) => Ok(Value::Object(m.iter().map(|(k, v)| Ok((k.clone(), walk(d, a, v, found)?))).collect::<Result<_, String>>()?)),
            Value::Array(items) => Ok(Value::Array(items.iter().map(|v| walk(d, a, v, found)).collect::<Result<_, String>>()?)),
            other => Ok(other.clone()),
        }
    }
    let mut found = Vec::new();
    let rewritten = walk(d, a, arguments, &mut found)?;
    Ok((rewritten, found))
}

/// Whether `v` is an object naming an artifact as a tool receives and answers one:
/// `{"artifact": "sha256:<hex>", "bytes": n}`. Its digest and size.
pub(crate) fn named(v: &Value) -> Option<(String, u64)> {
    let m = v.as_object()?;
    let hex = m.get("artifact")?.as_str()?.strip_prefix("sha256:").and_then(bare)?;
    Some((hex.to_string(), m.get("bytes")?.as_u64()?))
}

/// Every artifact `v` names, at any depth, once each.
pub fn artifacts_in(v: &Value, out: &mut Vec<(String, u64)>) {
    if let Some(n) = named(v) {
        if !out.contains(&n) {
            out.push(n);
        }
        return;
    }
    match v {
        Value::Object(m) => m.values().for_each(|v| artifacts_in(v, out)),
        Value::Array(items) => items.iter().for_each(|v| artifacts_in(v, out)),
        _ => {}
    }
}

/// `v` with each object naming an artifact given its `reference`: the digest the caller reads
/// the stored artifact by, as a spilled result's is (FS-72, FS-788).
fn with_references(v: &mut Value) {
    if let Some((hex, _)) = named(v) {
        v["reference"] = json!(hex);
        return;
    }
    match v {
        Value::Object(m) => m.values_mut().for_each(with_references),
        Value::Array(items) => items.iter_mut().for_each(with_references),
        _ => {}
    }
}

/// Where a call goes: the Tool's endpoint, or the unit drome started for it.
pub(crate) enum Conn {
    Http(Box<crate::mcp::Http>),
    Unit(Box<Server>),
    /// A kept Tool's server, which lives across calls (11.4, FS-907).
    Kept(Box<crate::kept::Handle>, Vec<Value>),
}

impl Conn {
    pub(crate) async fn request(&mut self, method: &str, params: Value) -> Result<Value, Failure> {
        match self {
            Conn::Http(h) => h.request(method, params).await,
            Conn::Unit(s) => s.request(method, params).await,
            Conn::Kept(k, _) => k.request(method, params).await,
        }
    }

    fn started(&self) -> bool {
        matches!(self, Conn::Unit(_))
    }

    fn note(&mut self, line: Value) {
        match self {
            Conn::Http(h) => h.lines.push(line),
            Conn::Unit(s) => s.lines.push(line),
            Conn::Kept(_, lines) => lines.push(line),
        }
    }

    /// Makes the artifact `digest` available to the tool before its call (FS-787): to an
    /// endpoint by `PUT <endpoint>/artifacts/<hex>` with the Tool's credential, streamed from
    /// the store, unless `HEAD` of the same address answers 200. A started Tool's unit has it
    /// as a file from its start.
    pub(crate) async fn deliver(&mut self, d: &Drome, digest: &str) -> Result<(), Failure> {
        if let Conn::Kept(k, _) = self {
            return k.deliver(d, digest).await;
        }
        let Conn::Http(h) = self else { return Ok(()) };
        let refused = |why: String| Failure::ends("transient", format!("{NOT_DELIVERED}: the artifact sha256:{digest} was not delivered to {}: {why}", h.endpoint)).unsent();
        let url = format!("{}/artifacts/{digest}", h.url().trim_end_matches('/'));
        let (client, credential, wait) = h.carrier();
        let with = |req: reqwest::RequestBuilder| match credential {
            Some(c) => req.bearer_auth(c),
            None => req,
        };
        let held = match tokio::time::timeout(wait, with(client.head(&url)).send()).await {
            Ok(Ok(r)) => r.status().as_u16() == 200,
            Ok(Err(e)) => return Err(refused(format!("HEAD {url}: {e}"))),
            Err(_) => return Err(refused(format!("HEAD {url}: no answer for {} s", wait.as_secs_f64()))),
        };
        if held {
            h.lines.push(json!({"artifact": digest, "delivery": "held already: HEAD answered 200"}));
            return Ok(());
        }
        let Some((body, size)) = d.store.body(digest).await.map_err(|e| refused(e.to_string()))? else {
            return Err(refused("the store does not hold it".into()));
        };
        // Streamed, never held whole (FS-727); the wait is the Tool's, and a second for each MiB.
        let put = with(client.put(&url))
            .header(reqwest::header::CONTENT_TYPE, "application/octet-stream")
            .header(reqwest::header::CONTENT_LENGTH, size)
            .body(reqwest::Body::wrap_stream(body.into_data_stream()));
        let status = match tokio::time::timeout(wait + Duration::from_secs(size >> 20), put.send()).await {
            Ok(Ok(r)) => r.status(),
            Ok(Err(e)) => return Err(refused(format!("PUT {url}: {e}"))),
            Err(_) => return Err(refused(format!("PUT {url}: no answer"))),
        };
        h.lines.push(json!({"artifact": digest, "delivery": format!("PUT answered {status}"), "bytes": size}));
        if !status.is_success() {
            return Err(refused(format!("PUT {url} answered {status}")));
        }
        Ok(())
    }

    /// Fetches the artifact `hex` a result names into a writer of the store, hashed as it is
    /// written: from an endpoint by `GET <endpoint>/artifacts/<hex>`, from a started Tool as
    /// the file `/out/<hex>` its unit wrote. The writer is not finished: it is placed only once
    /// every artifact of the result is what was named (FS-788, FS-789).
    pub(crate) async fn fetch(&mut self, d: &Drome, hex: &str, bytes: u64) -> Result<crate::store::Writer, Failure> {
        let refused = |why: String| Failure::ends("transient", format!("{NOT_FETCHED}: the artifact sha256:{hex} its result names was not fetched: {why}"));
        let mut w = d.store.writer().await.map_err(|e| refused(e.to_string()))?;
        let mut got = 0u64;
        match self {
            Conn::Http(h) => {
                let url = format!("{}/artifacts/{hex}", h.url().trim_end_matches('/'));
                let (client, credential, wait) = h.carrier();
                let req = match credential {
                    Some(c) => client.get(&url).bearer_auth(c),
                    None => client.get(&url),
                };
                let mut response = match tokio::time::timeout(wait, req.send()).await {
                    Ok(Ok(r)) => r,
                    Ok(Err(e)) => return Err(refused(format!("GET {url}: {e}"))),
                    Err(_) => return Err(refused(format!("GET {url}: no answer for {} s", wait.as_secs_f64()))),
                };
                if !response.status().is_success() {
                    return Err(refused(format!("GET {url} answered {}", response.status())));
                }
                loop {
                    match tokio::time::timeout(wait, response.chunk()).await {
                        Ok(Ok(Some(chunk))) => {
                            got += chunk.len() as u64;
                            if got > bytes {
                                return Err(refused(format!("GET {url} gave more than the {bytes} bytes named")));
                            }
                            w.write(&chunk).await.map_err(|e| refused(e.to_string()))?;
                        }
                        Ok(Ok(None)) => break,
                        Ok(Err(e)) => return Err(refused(format!("GET {url}: {e}"))),
                        Err(_) => return Err(refused(format!("GET {url}: no byte for {} s", wait.as_secs_f64()))),
                    }
                }
            }
            Conn::Unit(_) | Conn::Kept(..) => {
                use tokio::io::AsyncReadExt;
                let path = match self {
                    Conn::Unit(s) => tool_units::out_file(d, &s.unit, hex),
                    Conn::Kept(k, _) => k.out_file(d, hex).await.ok_or_else(|| refused("its kept server is not running".into()))?,
                    Conn::Http(_) => unreachable!("matched"),
                };
                let mut f = tokio::fs::File::open(&path).await.map_err(|e| refused(format!("/out/{hex}: {e}")))?;
                let mut buf = vec![0u8; 1 << 16];
                loop {
                    let n = f.read(&mut buf).await.map_err(|e| refused(format!("/out/{hex}: {e}")))?;
                    if n == 0 {
                        break;
                    }
                    got += n as u64;
                    w.write(&buf[..n]).await.map_err(|e| refused(e.to_string()))?;
                }
            }
        }
        if got != bytes || w.digest() != hex {
            let why = format!("what was fetched is {got} bytes whose digest is sha256:{}, not the {bytes} bytes named", w.digest());
            w.abort();
            return Err(refused(why));
        }
        Ok(w)
    }

    pub(crate) async fn close(self, d: &Arc<Drome>, call: &str, done: bool) -> Vec<Value> {
        match self {
            Conn::Http(h) => h.lines,
            Conn::Unit(s) => s.close(d, call, done).await,
            Conn::Kept(_, lines) => lines,
        }
    }
}

/// What the proxy asks for one call.
pub struct Ask {
    pub tool: Resolved,
    pub call: String,
    /// The arguments the tool receives: with each artifact named as a tool reads it.
    pub arguments: Value,
    /// The digests of the artifacts the arguments name.
    pub artifacts: Vec<String>,
    pub key: Option<String>,
    pub secret: Option<String>,
    /// The task of a call made before drome last stopped, to ask about again (FS-772).
    pub resume: Option<Task>,
}

/// Makes one call of an endpoint Tool or of a Tool drome starts, to its end: its result, as
/// the call's exchange, or why there is none.
pub async fn call(d: &Arc<Drome>, a: &Arc<Attempt>, ask: Ask) -> Result<Exchange, Failure> {
    let (d, a) = (d.clone(), a.clone());
    let made = tokio::spawn(async move { run(&d, &a, ask).await });
    made.await.unwrap_or_else(|e| Err(Failure::plain(format!("the call was cut off: {e}"))))
}

async fn run(d: &Arc<Drome>, a: &Arc<Attempt>, ask: Ask) -> Result<Exchange, Failure> {
    // An installed Tool that reads changed is called no more, and is sent nothing (FS-903).
    let installed = crate::install::is_installed(&ask.tool.spec) && ask.resume.is_none();
    let project = if installed { tool_project(d, &crate::runner::project_of(d, &a.job), &ask.tool) } else { String::new() };
    let call_name = ask.tool.served_name().to_string();
    if installed {
        if let Some(calls) = crate::install::changed_of(d, &project, &ask.tool.name, ask.tool.version) {
            return Err(crate::install::changed_failure(&ask.tool.name, &call_name, &calls));
        }
    }
    let mut conn = if crate::kept::is_kept(&ask.tool.spec) {
        // Sent to its kept server, and no unit started for the call (FS-907).
        let held = tool_project(d, &crate::runner::project_of(d, &a.job), &ask.tool);
        Conn::Kept(Box::new(crate::kept::handle(d, &held, &ask.tool.name, ask.tool.version, &ask.tool.spec)?), Vec::new())
    } else if tool_units::is_started(&ask.tool.spec) {
        let c = tool_units::call_of(a, &ask.tool, &ask.arguments, &ask.artifacts);
        Conn::Unit(Box::new(tool_units::start(d, tool_units::Owner::of(d, a, &ask.call), c).await?))
    } else {
        let endpoint = ask.tool.spec["endpoint"].as_str().unwrap_or_default();
        Conn::Http(Box::new(crate::mcp::Http::new(&d.http, endpoint, ask.secret.as_deref(), crate::gateway::timeout_of(&ask.tool.spec))?))
    };
    // Compared before the call: an endpoint at most once in 60 s, a started Tool in its unit
    // (FS-903, FS-904); a kept server at its start instead (FS-918).
    if installed && !crate::kept::is_kept(&ask.tool.spec) {
        let compared = match &mut conn {
            Conn::Http(h) => crate::install::compare_endpoint(d, &project, &ask.tool.name, ask.tool.version, &ask.tool.spec, h).await,
            Conn::Unit(s) => crate::install::compare_unit(d, &project, &ask.tool.name, ask.tool.version, &ask.tool.spec, s).await,
            Conn::Kept(..) => Ok(()),
        };
        if let Err(calls) = compared {
            let _ = conn.close(d, &ask.call, false).await;
            return Err(crate::install::changed_failure(&ask.tool.name, &call_name, &calls));
        }
    }
    let made = drive(d, a, &ask, &mut conn).await;
    // A started Tool's state is removed when its call's result is no error (FS-784).
    let done = matches!(&made, Ok((_, false)));
    let lines = conn.close(d, &ask.call, done).await;
    made.map(|(result, is_error)| Exchange { output: crate::canon::to_vec(&result), lines, is_error })
}

async fn drive(d: &Arc<Drome>, a: &Arc<Attempt>, ask: &Ask, conn: &mut Conn) -> Result<(Value, bool), Failure> {
    let task = match &ask.resume {
        Some(t) => t.clone(),
        None => {
            for digest in &ask.artifacts {
                conn.deliver(d, digest).await?;
            }
            let params = crate::mcp::call_params(ask.tool.served_name(), &ask.arguments, ask.key.as_deref(), None);
            let answer = conn.request("tools/call", params).await?;
            let Some(result) = answer.get("result") else { return Ok(crate::mcp::call_result(&answer)) };
            if result["resultType"] != "task" {
                return finish(d, a, ask, conn, result.clone()).await;
            }
            let Some(id) = result["taskId"].as_str() else {
                return Err(Failure::ends("transient", format!("{TASK_LOST}: {} answered a task with no taskId", ask.tool.name)));
            };
            let task = Task {
                call: ask.call.clone(),
                task_id: id.to_string(),
                poll_interval_ms: result["pollIntervalMs"].as_u64().unwrap_or(DEFAULT_POLL_MS),
                started: conn.started(),
            };
            // Recorded before drome first asks (FS-772).
            d.db.append(&a.job, "", &[task.record()]).map_err(|e| Failure::plain(format!("the job log refused the call's task: {e}")))?;
            let _ = status_message(d, a, &ask.call, result, &mut None);
            task
        }
    };
    let result = poll(d, a, ask, conn, &task).await?;
    finish(d, a, ask, conn, result).await
}

/// Records a task's status message, if it differs from the one before it (FS-777).
fn status_message(d: &Drome, a: &Attempt, call: &str, task: &Value, last: &mut Option<String>) -> Result<(), Failure> {
    let Some(message) = task["statusMessage"].as_str() else { return Ok(()) };
    if last.as_deref() == Some(message) {
        return Ok(());
    }
    *last = Some(message.to_string());
    let rec = TaskStatus { call: call.into(), message: message.into() };
    d.db.append(&a.job, "", &[rec.record()]).map(|_| ()).map_err(|e| Failure::plain(format!("the job log refused a task's status: {e}")))
}

/// When the call's intent was recorded, on the durable clock: what a run-time limit counts from.
fn intended_at(d: &Drome, a: &Attempt, call: &str) -> std::time::SystemTime {
    d.db.records_where(&a.job, Intent::KIND, "call", call)
        .ok()
        .and_then(|r| r.first().and_then(|(_, at, _)| humantime::parse_rfc3339(at).ok()))
        .unwrap_or_else(crate::db::clock)
}

/// The last status message the log holds for `call`, so that a drome that started again records
/// no message twice.
fn last_status(d: &Drome, a: &Attempt, call: &str) -> Option<String> {
    let recs = d.db.records_where(&a.job, TaskStatus::KIND, "call", call).ok()?;
    recs.last().and_then(|(_, _, body)| body["message"].as_str().map(str::to_string))
}

async fn cancel(conn: &mut Conn, task: &Task) {
    let _ = conn.request("tasks/cancel", json!({"taskId": task.task_id})).await;
}

/// Asks about `task` until it has ended, and gives its result (FS-771 to FS-778).
async fn poll(d: &Arc<Drome>, a: &Arc<Attempt>, ask: &Ask, conn: &mut Conn, task: &Task) -> Result<Value, Failure> {
    let tool = &ask.tool.name;
    // An endpoint's task is bounded by the Tool's maxRunSeconds, from the call's intent; a
    // started Tool's unit by its own limit, whatever the call is answered with (FS-773, FS-782).
    let due = match (conn.started(), ask.tool.spec["maxRunSeconds"].as_u64()) {
        (false, Some(limit)) => Some((intended_at(d, a, &ask.call) + Duration::from_secs(limit), limit)),
        _ => None,
    };
    let mut interval = task.poll_interval_ms;
    let mut last = last_status(d, a, &ask.call);
    loop {
        let until = tokio::time::Instant::now() + Duration::from_millis(interval.max(LEAST_POLL_MS));
        loop {
            // Its attempt ended, by a cancel, a stop or a failure: the task is cancelled, and
            // asked about no more (FS-774).
            if a.is_ended() {
                cancel(conn, task).await;
                return Err(Failure::plain(format!("the attempt ended while {tool} kept its task {}: the task was cancelled", task.task_id)));
            }
            if let Some((due, limit)) = due {
                if crate::db::clock() >= due {
                    cancel(conn, task).await;
                    return Err(Failure::ends("budget", format!("run-time: the task {} of {tool} had not ended at the Tool's run-time limit, maxRunSeconds {limit}: it was cancelled", task.task_id)));
                }
            }
            let now = tokio::time::Instant::now();
            if now >= until {
                break;
            }
            tokio::time::sleep((until - now).min(Duration::from_millis(100))).await;
        }
        let answer = conn.request("tasks/get", json!({"taskId": task.task_id})).await?;
        if let Some(e) = answer.get("error") {
            return Err(match e["code"].as_i64() {
                Some(UNKNOWN_TASK) => Failure::ends("transient", format!("{TASK_LOST}: the server of {tool} no longer knows its task {}", task.task_id)),
                _ => Failure::ends("transient", format!("{TASK_FAILED}: asking about the task {} of {tool} answered the error {}", task.task_id, crate::canon::to_string(e))),
            });
        }
        let got = &answer["result"];
        status_message(d, a, &ask.call, got, &mut last)?;
        if let Some(ms) = got["pollIntervalMs"].as_u64() {
            interval = ms;
        }
        match got["status"].as_str().unwrap_or_default() {
            "completed" => return Ok(got["result"].clone()),
            // A fault of the protocol, never a tool's own error, which a completed task carries.
            "failed" => {
                return Err(Failure::ends("transient", format!("{TASK_FAILED}: the task {} of {tool} failed with the error {}", task.task_id, crate::canon::to_string(&got["error"]))));
            }
            "cancelled" => {
                return Err(Failure::ends("transient", format!("{TASK_CANCELLED}: the server of {tool} cancelled its task {}, which drome did not cancel", task.task_id)));
            }
            // A node asks a person through drome's questions; a tool's own would reach one past
            // their labels and their record (FS-778).
            "input_required" => {
                cancel(conn, task).await;
                return Err(Failure::ends("policy", format!("{ASKED_INPUT}: the tool {tool} asked for input in its task {}, which drome answers for no tool: the task was cancelled", task.task_id)));
            }
            _ => {}
        }
    }
}

/// The call's result as its caller is given it: each artifact its `structuredContent` names
/// fetched, checked and stored with the labels of a result of the Tool, read by the attempt,
/// and named with its reference (FS-788). Nothing is stored unless every one is what was named
/// (FS-789).
async fn finish(d: &Arc<Drome>, a: &Arc<Attempt>, ask: &Ask, conn: &mut Conn, mut result: Value) -> Result<(Value, bool), Failure> {
    let is_error = result["isError"] == true;
    let mut found = Vec::new();
    if carries_artifacts(&ask.tool.spec) {
        artifacts_in(&result["structuredContent"], &mut found);
    }
    // One the call itself named, which a tool may answer back, is in the store already.
    found.retain(|(hex, _)| !ask.artifacts.contains(hex));
    if found.is_empty() {
        return Ok((result, is_error));
    }
    let mut fetched = Vec::new();
    for (hex, bytes) in &found {
        match conn.fetch(d, hex, *bytes).await {
            Ok(w) => fetched.push(w),
            Err(f) => {
                fetched.into_iter().for_each(crate::store::Writer::abort);
                return Err(f);
            }
        }
    }
    let labels = crate::labels::tool_result(&a.job, &a.policy.spec, &ask.tool.spec);
    let mut reads = Vec::new();
    for w in fetched {
        let digest = w.finish().await.map_err(|e| Failure::plain(format!("storing an artifact of the result: {e}")))?;
        crate::labels::record(&d.db, &digest, &labels).map_err(|e| Failure::plain(e))?;
        conn.note(json!({"artifact": digest, "fetched": true}));
        reads.push(Read::of(&a.id, &digest, "call-output").record());
    }
    d.db.append(&a.job, "", &reads).map_err(|e| Failure::plain(format!("the job log refused the result's artifacts: {e}")))?;
    // The text block that serializes the same object names the references too.
    let before = result["structuredContent"].clone();
    with_references(&mut result["structuredContent"]);
    let now = crate::canon::to_string(&result["structuredContent"]);
    if let Some(parts) = result["content"].as_array_mut() {
        for p in parts.iter_mut().filter(|p| p["type"] == "text") {
            if p["text"].as_str().and_then(|t| serde_json::from_str::<Value>(t).ok()).is_some_and(|v| v == before) {
                p["text"] = json!(now);
            }
        }
    }
    Ok((result, is_error))
}

/// The project that holds the version of `tool` a job of `project` resolved: its own, or `shared`.
pub fn tool_project(d: &Drome, project: &str, tool: &Resolved) -> String {
    d.db.resolve_from(project, "Tool", &tool.name, Some(tool.version)).ok().flatten().map(|(p, _, _)| p).unwrap_or_else(|| project.to_string())
}

/// The task the log holds for `call`, if its tool kept the call's run as one.
pub fn task_of(d: &Drome, job: &str, call: &str) -> Option<Task> {
    let recs = d.db.records_where(job, Task::KIND, "call", call).ok()?;
    recs.last().and_then(|(_, _, body)| serde_json::from_value(body.clone()).ok())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_result_names_artifacts_at_any_depth_and_is_given_their_references() {
        let hex = "a".repeat(64);
        let mut v = json!({"weights": {"artifact": format!("sha256:{hex}"), "bytes": 3}, "more": [{"x": {"artifact": format!("sha256:{hex}"), "bytes": 3}}],
                           "not": {"artifact": "sha256:short", "bytes": 1}, "nor": {"artifact": format!("sha256:{hex}")}});
        let mut found = Vec::new();
        artifacts_in(&v, &mut found);
        assert_eq!(found, vec![(hex.clone(), 3)]);
        with_references(&mut v);
        assert_eq!(v["weights"], json!({"artifact": format!("sha256:{hex}"), "bytes": 3, "reference": hex}));
        assert_eq!(v["more"][0]["x"]["reference"], json!(hex));
        assert!(v["not"].get("reference").is_none() && v["nor"].get("reference").is_none());
    }

    #[test]
    fn area_10_4_binds_endpoint_and_started_tools_alone() {
        assert!(carries_artifacts(&json!({"class": "reads", "endpoint": "mcp://h/mcp"})));
        assert!(carries_artifacts(&json!({"class": "acts", "server": {"image": "i", "command": ["c"]}})));
        assert!(!carries_artifacts(&json!({"class": "sandbox", "sandbox": {"image": "i"}})));
        assert!(!carries_artifacts(&json!({"endpoint": "drome:ssh", "ssh": {"hosts": []}})));
    }

    #[test]
    fn a_digest_is_sixty_four_lower_case_hex_digits() {
        let hex = "0123456789abcdef".repeat(4);
        assert_eq!(bare(&hex), Some(hex.as_str()));
        assert_eq!(bare(&format!("sha256:{hex}")), Some(hex.as_str()));
        assert!(bare("notes").is_none() && bare(&hex.to_uppercase()).is_none() && bare(&hex[1..]).is_none());
    }
}
