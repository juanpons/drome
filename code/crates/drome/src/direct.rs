// SPDX-License-Identifier: Apache-2.0

//! `calls` and `call` (ARCHITECTURE.md, "`calls` and `call` (area 11.5)"; FS-919 to FS-935): the
//! front door lists the calls of the server Tools its caller may make, and makes one, a **direct
//! call**, in no job.
//!
//! - **The checks** are admission's for one pair and one caller: the reference names a call its
//!   Tool lists (`unknown-call`), of a server Tool (`not-a-server-tool`); the caller's entry lists
//!   the Tool or the call (`not-granted`); an outside Tool is approved for the project
//!   (`not-approved`); an installed one does not read `changed` (`tool-changed`). Each refusal
//!   sends the server nothing and records nothing.
//! - **The call** is made as the proxy makes a node's: the Tool's credential attached, the
//!   direct call's id as its idempotency key where the call supports one, artifacts carried both
//!   ways, a task asked about to its end; a started Tool's in a unit of its own, a kept Tool's on
//!   its kept server. No label check is made of what is sent (FS-926), and an act is not held
//!   (FS-933).
//! - **The record**, `direct_call`, holds the fact of the call and no argument or result. A long
//!   call's result is held in memory until it is read, or for 10 minutes after it ended, and not
//!   across a restart: a read after that answers the outcome alone (FS-931).
use std::collections::HashMap;
use std::sync::{Arc, LazyLock, Mutex};
use std::time::{Duration, Instant};

use axum::Json;
use axum::extract::{ConnectInfo, Path, Query, State};
use axum::http::StatusCode;
use serde::Deserialize;
use serde_json::{Value, json};

use crate::Drome;
use crate::api::{ApiError, Peer, user_name};
use crate::plugins_db::DirectCall;
use crate::runner::Resolved;
use crate::tools::Conn;

pub const NOT_A_SERVER_TOOL: &str = "not-a-server-tool";
pub const NOT_GRANTED: &str = "not-granted";
pub const NOT_APPROVED: &str = "not-approved";
/// How long a long call's result is held after it ended (FS-931).
const HELD_FOR: Duration = Duration::from_secs(600);
const DEFAULT_POLL_MS: u64 = 5000;
const LEAST_POLL_MS: u64 = 250;

fn refuse(status: StatusCode, code: &'static str, why: impl std::fmt::Display) -> ApiError {
    ApiError::new(status, code, format!("{code}: {why}"))
}

/// A direct call as this run of drome holds it while it runs, and for 10 minutes after.
#[derive(Default)]
struct Live {
    status_message: Option<String>,
    /// FS-921's answer, once it has ended.
    answer: Option<Value>,
    ended: Option<Instant>,
    cancel: Option<Arc<tokio::sync::Notify>>,
    cancelled: bool,
}

static LIVE: LazyLock<Mutex<HashMap<String, Live>>> = LazyLock::new(|| Mutex::new(HashMap::new()));

fn caller(peer: &Peer) -> String {
    peer.uid.map(user_name).unwrap_or_else(|| "unknown".into())
}

#[derive(Deserialize)]
pub struct Listing {
    project: Option<String>,
    made: Option<String>,
}

/// The project a caller names, or its only one (FS-516); refused for one it is no member of.
fn project_of(d: &Drome, user: &str, named: Option<String>, what: &str) -> Result<String, ApiError> {
    let named = named.filter(|p| !p.is_empty()).map_or(Value::Null, Value::String);
    let project = crate::api::callers_project(d, user, &named, what)?;
    if !crate::projects::is_owner(d, user) && crate::projects::entry(&d.db, &project, user).map_err(ApiError::internal)?.is_none() {
        return Err(refuse(StatusCode::FORBIDDEN, "other-project", format!("{user} is no member of the project {project}")));
    }
    Ok(project)
}

/// Whether the outside Tool version is approved for `project` (FS-888).
pub(crate) fn approved(d: &Drome, project: &str, name: &str, version: u64, manifest: &Value) -> bool {
    d.db.outside_approval("Tool", name, version, project).ok().flatten().is_some_and(|digest| digest == crate::admission::spec_digest(manifest))
}

/// `GET /v0/calls?project=&made=` (FS-919, FS-920, FS-924): the calls the caller may make, or
/// with `made` the project's direct calls, the newest first.
pub async fn list(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Query(q): Query<Listing>) -> Result<Json<Value>, ApiError> {
    let user = caller(&peer);
    let project = project_of(&d, &user, q.project, "the listing")?;
    if q.made.as_deref().is_some_and(|m| m == "true" || m == "1") {
        let rows = d.db.direct_calls(&project).map_err(ApiError::internal)?;
        return Ok(Json(json!({"calls": rows.iter().map(DirectCall::to_json).collect::<Vec<_>>()})));
    }
    let entry = crate::projects::entry(&d.db, &project, &user).map_err(ApiError::internal)?;
    let mut out = Vec::new();
    for name in d.db.names_in(&project, "Tool").map_err(ApiError::internal)? {
        let Ok((_, manifest)) = crate::admission::resolve(&d.db, &project, "Tool", &name) else { continue };
        let Some((version, _)) = d.db.resolve_in(&project, "Tool", &name, None).map_err(ApiError::internal)? else { continue };
        let spec = &manifest["spec"];
        // drome's own Tools are no direct call; an outside Tool not approved, and an installed
        // one that reads changed, would be refused (FS-920).
        if !crate::server_tools::is_server(spec) || (spec["outside"] == true && !approved(&d, &project, &name, version, &manifest)) {
            continue;
        }
        if crate::install::changed_of(&d, &project, &name, version).is_some() {
            continue;
        }
        for call in crate::server_tools::call_names(&name, spec) {
            if !entry.as_ref().is_some_and(|e| e.may_call(&name, &call)) {
                continue;
            }
            let Some(pair) = crate::server_tools::pair_spec(&name, spec, &call) else { continue };
            let class = crate::admission::tool_class(&pair);
            let (description, parameters) = crate::definitions::offered(&crate::server_tools::offered(&name, Some(&call)), &pair);
            let mut e = json!({"call": format!("{name}.{call}"), "tool": name, "version": version, "class": class, "outside": spec["outside"] == true,
                               "description": description, "parameters": parameters});
            if class == "acts" {
                e["riskClass"] = pair["riskClass"].clone();
            }
            out.push(e);
        }
    }
    Ok(Json(json!({"calls": out})))
}

#[derive(Deserialize)]
pub struct Making {
    call: Option<String>,
    arguments: Option<Value>,
    project: Option<String>,
}

/// The pair a direct call's reference names in `project`, or its refusal, in FS-922's order.
fn pair_of(d: &Drome, project: &str, user: &str, reference: &str) -> Result<(Resolved, Value), ApiError> {
    let unknown = |why: String| refuse(StatusCode::UNPROCESSABLE_ENTITY, crate::server_tools::UNKNOWN_CALL, why);
    let (tool, call) = crate::server_tools::split_ref(reference);
    let (resolved, manifest) = crate::admission::resolve(&d.db, project, "Tool", tool).map_err(|e| unknown(format!("{reference} names no call a Tool of {project} lists: {e}")))?;
    let (name, version) = crate::admission::parse_ref(&resolved).map_err(|e| unknown(e))?;
    let version = version.unwrap_or_default();
    let spec = &manifest["spec"];
    if !crate::server_tools::is_server(spec) {
        return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, NOT_A_SERVER_TOOL, format!("{reference} names {name}, one of drome's own Tools, which lists no calls and is no direct call")));
    }
    let names = crate::server_tools::call_names(&name, spec);
    let call = match call {
        Some(c) if names.iter().any(|n| n == c) => c.to_string(),
        Some(c) => return Err(unknown(format!("{reference}: the Tool {name} version {version} lists no call {c}"))),
        None if names.len() == 1 => names[0].clone(),
        None => return Err(unknown(format!("{reference} names the Tool {name}, which lists the calls {}: a call is named as {name}.<call>", names.join(", ")))),
    };
    let entry = crate::projects::entry(&d.db, project, user).map_err(ApiError::internal)?;
    if !entry.is_some_and(|e| e.may_call(&name, &call)) {
        return Err(refuse(StatusCode::FORBIDDEN, NOT_GRANTED, format!("{user}'s entry in {project} lists neither {name} nor {name}.{call}, so {reference} is not granted")));
    }
    if spec["outside"] == true && !approved(d, project, &name, version, &manifest) {
        return Err(refuse(StatusCode::FORBIDDEN, NOT_APPROVED, format!("{reference}: the Tool {name} version {version} is from outside the trust boundary, and the owner has not approved it for {project}")));
    }
    if let Some(calls) = crate::install::changed_of(d, project, &name, version) {
        return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, crate::install::CHANGED, format!("{reference}: the Tool {name} version {version} serves another definition of {} than its installation recorded", calls.join(", "))));
    }
    let pair = crate::server_tools::pair_spec(&name, spec, &call).unwrap_or_default();
    Ok((Resolved { name, version, spec: pair, call: Some(call) }, manifest))
}

/// The labels a direct call's result carries (FS-927): the Tool's `source`, the strictest where
/// it declares none, for the project's policy; `outside-provenance` for an outside Tool.
fn labels_of(d: &Drome, project: &str, tool: &Resolved) -> crate::labels::Labels {
    let policy = crate::projects::policy_of(&d.db, project)
        .ok()
        .flatten()
        .and_then(|p| crate::admission::resolve(&d.db, project, "Policy", &p).ok())
        .map(|(_, m)| m["spec"].clone())
        .unwrap_or(Value::Null);
    let mut l = crate::labels::Labels::declared(&tool.spec["source"], &crate::labels::Labels::strictest(project, crate::labels::policy_uses(&policy)));
    if tool.spec["outside"] == true {
        l.uses.insert(crate::exports::OUTSIDE.into());
    }
    l
}

/// `POST /v0/call` with `{call, arguments, project}` (FS-921 to FS-935): the answer, `{id, tool,
/// version, outcome, result: {text, structuredContent, isError}, labels}`; a call its tool keeps
/// as a task is answered at once with its `id` and the outcome `working`.
pub async fn make(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Json(m): Json<Making>) -> Result<Json<Value>, ApiError> {
    let user = caller(&peer);
    let reference = m.call.filter(|c| !c.is_empty()).ok_or_else(|| refuse(StatusCode::BAD_REQUEST, "malformed", "a call names its reference, <tool>.<call>"))?;
    let project = project_of(&d, &user, m.project, "the call")?;
    let arguments = match m.arguments {
        None | Some(Value::Null) => json!({}),
        Some(v @ Value::Object(_)) => v,
        Some(_) => return Err(refuse(StatusCode::BAD_REQUEST, "malformed", "a call's arguments are a JSON object")),
    };
    let (tool, _) = pair_of(&d, &project, &user, &reference)?;
    // Each artifact the arguments name is one the caller may read (FS-928).
    let mut named = Vec::new();
    crate::tools::artifacts_in(&arguments, &mut named);
    for (hex, _) in &named {
        let cut = crate::api::cut_for(&d, hex, &user).map_err(ApiError::internal)?;
        let held = d.db.servable(hex).map_err(ApiError::internal)? && d.store.size(hex).map_err(ApiError::internal)?.is_some();
        if !cut.is_empty() || !held {
            return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, crate::tools::NOT_READABLE, format!("sha256:{hex} names no artifact of the store {user} may read: the call is not made")));
        }
    }
    let artifacts: Vec<String> = named.into_iter().map(|(h, _)| h).collect();
    let id = format!("dc-{}", hex::encode(rand::random::<[u8; 12]>()));
    let row = DirectCall {
        id: id.clone(),
        project: project.clone(),
        caller: user.clone(),
        tool: tool.name.clone(),
        version: tool.version,
        call: tool.served_name().to_string(),
        at: crate::db::now(),
        ended: None,
        outcome: "working".into(),
        check: None,
        job: None,
    };
    d.db.insert_direct_call(&row).map_err(ApiError::internal)?;
    let cancel = Arc::new(tokio::sync::Notify::new());
    LIVE.lock().unwrap().insert(id.clone(), Live { cancel: Some(cancel.clone()), ..Live::default() });
    d.log(format!("{user} calls {reference} of {project} directly, as {id}"));
    let (tx, rx) = tokio::sync::oneshot::channel();
    let labels = labels_of(&d, &project, &tool);
    let (d2, id2) = (d.clone(), id.clone());
    tokio::spawn(async move {
        let answer = run(&d2, &id2, &project, &tool, arguments, artifacts, labels, cancel, Some(tx), &mut Raw::default()).await;
        finish(&d2, &id2, answer);
    });
    match rx.await {
        Ok(answer) => Ok(Json(answer)),
        Err(_) => Err(ApiError::internal("the direct call ended with no answer")),
    }
}

/// Records a direct call's end and holds its answer for 10 minutes (FS-931).
fn finish(d: &Drome, id: &str, answer: Value) {
    let outcome = answer["outcome"].as_str().unwrap_or("error").to_string();
    let _ = d.db.end_direct_call(id, &outcome);
    let mut live = LIVE.lock().unwrap();
    let e = live.entry(id.to_string()).or_default();
    e.answer = Some(answer);
    e.ended = Some(Instant::now());
    e.cancel = None;
    live.retain(|_, l| l.ended.is_none_or(|at| at.elapsed() < HELD_FOR));
}

/// The answer of a direct call: its result's text, its structured content, whether it is an
/// error, and its labels.
fn answer_of(id: &str, tool: &Resolved, outcome: &str, result: &Value, labels: &crate::labels::Labels) -> Value {
    let text: Vec<&str> = result["content"].as_array().into_iter().flatten().filter(|c| c["type"] == "text").filter_map(|c| c["text"].as_str()).collect();
    json!({"id": id, "call": format!("{}.{}", tool.name, tool.served_name()), "tool": tool.name, "version": tool.version, "outcome": outcome,
           "result": {"text": text.join("\n"), "structuredContent": result.get("structuredContent").cloned().unwrap_or(Value::Null), "isError": result["isError"] == true},
           "labels": labels.to_json()})
}

fn failed(id: &str, tool: &Resolved, outcome: &str, why: &str, labels: &crate::labels::Labels) -> Value {
    answer_of(id, tool, outcome, &json!({"content": [{"type": "text", "text": why}], "isError": true}), labels)
}

/// Where a direct call goes: an endpoint, a unit of its own, or a kept server.
type Line = Conn;

/// What a call came to beside its answer, for a caller inside drome (12.1): its result as its
/// tool gave it, and the class a failure of the call itself names.
#[derive(Default)]
pub(crate) struct Raw {
    pub result: Option<Value>,
    pub class: Option<&'static str>,
}

impl Raw {
    /// The failure's class kept, and the failure given back.
    fn of(&mut self, f: crate::mcp::Failure) -> crate::mcp::Failure {
        self.class = f.ends.as_ref().map(|(c, _)| *c);
        f
    }
}

/// Makes the call to its end, sending `first` the answer the caller is given: the result, or
/// `working` once its tool answered a task.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn run(
    d: &Arc<Drome>,
    id: &str,
    project: &str,
    tool: &Resolved,
    arguments: Value,
    artifacts: Vec<String>,
    labels: crate::labels::Labels,
    cancel: Arc<tokio::sync::Notify>,
    first: Option<tokio::sync::oneshot::Sender<Value>>,
    raw: &mut Raw,
) -> Value {
    let mut first = first;
    let mut tell = |v: &Value| {
        if let Some(tx) = first.take() {
            let _ = tx.send(v.clone());
        }
    };
    let credential = crate::definitions::credential_of(d, project, &tool.spec);
    let installed = crate::install::is_installed(&tool.spec);
    // Its line: the endpoint, a unit of its own for a started Tool, or its kept server.
    let mut line = if crate::kept::is_kept(&tool.spec) {
        match crate::kept::handle(d, project, &tool.name, tool.version, &tool.spec) {
            Ok(h) => Conn::Kept(Box::new(h), Vec::new()),
            Err(f) => {
                let a = failed(id, tool, "error", &raw.of(f).message, &labels);
                tell(&a);
                return a;
            }
        }
    } else if crate::tool_units::is_started(&tool.spec) {
        let (resources, limit) = crate::tool_units::resources_for(&json!({}), tool);
        let call = crate::tool_units::Call {
            tool: &tool.name,
            call: tool.call.as_deref(),
            server: &tool.spec["server"],
            resources,
            max_run_seconds: limit,
            // Waited for as a node's call waits, within the Tool's own wait (FS-935, FS-780).
            wait_seconds: crate::resources::wait_of(&tool.spec["resources"], &json!({})).unwrap_or(0),
            timeout: crate::gateway::timeout_of(&tool.spec),
            arguments: &arguments,
            artifacts: &artifacts,
            with_state: true,
            with_gpus: false,
            kept_state: None,
        };
        let mut owner = crate::tool_units::Owner::unit_of(d, "call", project, &tool.name, None, &format!("the direct call {id}"));
        owner.labels.insert(crate::tool_units::CALL_LABEL.into(), id.to_string());
        match crate::tool_units::start(d, owner, call).await {
            Ok(s) => Conn::Unit(Box::new(s)),
            Err(f) => {
                let a = failed(id, tool, "error", &raw.of(f).message, &labels);
                tell(&a);
                return a;
            }
        }
    } else {
        let endpoint = tool.spec["endpoint"].as_str().unwrap_or_default();
        match crate::mcp::Http::new(&d.http, endpoint, credential.as_deref(), crate::gateway::timeout_of(&tool.spec)) {
            Ok(h) => Conn::Http(Box::new(h)),
            Err(f) => {
                let a = failed(id, tool, "error", &raw.of(f).message, &labels);
                tell(&a);
                return a;
            }
        }
    };
    let call_name = tool.served_name().to_string();
    let answer = drive(d, id, project, tool, &arguments, &artifacts, &labels, &cancel, &mut line, installed, &mut tell, raw).await;
    let done = answer["result"]["isError"] == false;
    let _ = line.close(d, id, done).await;
    d.log(format!("the direct call {id} of {}.{call_name} ended {}", tool.name, answer["outcome"]));
    tell(&answer);
    answer
}

#[allow(clippy::too_many_arguments)]
async fn drive(
    d: &Arc<Drome>,
    id: &str,
    project: &str,
    tool: &Resolved,
    arguments: &Value,
    artifacts: &[String],
    labels: &crate::labels::Labels,
    cancel: &tokio::sync::Notify,
    line: &mut Line,
    installed: bool,
    tell: &mut impl FnMut(&Value),
    raw: &mut Raw,
) -> Value {
    let call_name = tool.served_name().to_string();
    // Compared before the call, as a node's call is (FS-903, FS-904).
    if installed && !crate::kept::is_kept(&tool.spec) {
        let compared = match line {
            Conn::Http(h) => crate::install::compare_endpoint(d, project, &tool.name, tool.version, &tool.spec, h).await,
            Conn::Unit(s) => crate::install::compare_unit(d, project, &tool.name, tool.version, &tool.spec, s).await,
            Conn::Kept(..) => Ok(()),
        };
        if let Err(calls) = compared {
            return failed(id, tool, "error", &crate::install::changed_failure(&tool.name, &call_name, &calls).message, labels);
        }
    }
    // Each artifact the arguments name, delivered before the call (FS-928, FS-787).
    for digest in artifacts {
        let delivered = line.deliver(d, digest).await;
        if let Err(f) = delivered {
            return failed(id, tool, "error", &raw.of(f).message, labels);
        }
    }
    let key = (tool.spec["idempotencyKey"] == "supported").then_some(id);
    let params = crate::mcp::call_params(&call_name, arguments, key, None);
    let answer = match line.request("tools/call", params).await {
        Ok(a) => a,
        Err(f) => return failed(id, tool, "error", &raw.of(f).message, labels),
    };
    if let Some(e) = answer.get("error") {
        return failed(id, tool, "error", &format!("{}.{call_name} answered the error {}", tool.name, crate::canon::to_string(e)), labels);
    }
    let result = answer["result"].clone();
    let result = if result["resultType"] == "task" {
        let Some(task) = result["taskId"].as_str().map(str::to_string) else {
            return failed(id, tool, "error", &format!("{}: {}.{call_name} answered a task with no taskId", crate::tools::TASK_LOST, tool.name), labels);
        };
        set_message(id, result["statusMessage"].as_str());
        // The caller is told at once; the task is followed here to its end (FS-930, FS-931).
        tell(&json!({"id": id, "tool": tool.name, "version": tool.version, "outcome": "working", "taskId": id,
                     "statusMessage": result["statusMessage"].clone(), "labels": labels.to_json()}));
        match follow(d, id, tool, line, &task, result["pollIntervalMs"].as_u64().unwrap_or(DEFAULT_POLL_MS), cancel).await {
            Ok(r) => r,
            Err((outcome, why)) => return failed(id, tool, outcome, &why, labels),
        }
    } else {
        result
    };
    // Each artifact the result names, fetched into the store with the Tool's labels (FS-929).
    let mut found = Vec::new();
    crate::tools::artifacts_in(&result["structuredContent"], &mut found);
    found.retain(|(hex, _)| !artifacts.contains(hex));
    for (hex, bytes) in found {
        let got = line.fetch(d, &hex, bytes).await;
        match got {
            Ok(w) => match w.finish().await {
                Ok(digest) => {
                    let _ = crate::labels::record(&d.db, &digest, labels);
                    // Kept until the project's erasure, as an artifact of the project's (FS-929).
                    let _ = d.db.keep_project_artifact(project, &digest, id);
                }
                Err(e) => return failed(id, tool, "error", &format!("storing an artifact of the result: {e}"), labels),
            },
            Err(f) => return failed(id, tool, "error", &raw.of(f).message, labels),
        }
    }
    raw.result = Some(result.clone());
    let outcome = if result["isError"] == true { "error" } else { "complete" };
    answer_of(id, tool, outcome, &result, labels)
}

fn set_message(id: &str, message: Option<&str>) {
    if let (Some(m), Some(l)) = (message, LIVE.lock().unwrap().get_mut(id)) {
        l.status_message = Some(m.to_string());
    }
}

/// Asks about the tool's task until it has ended: its result, or the outcome and why. Cancelled
/// when the caller cancels it (FS-931), and at the Tool's `maxRunSeconds`, `budget` (FS-932).
async fn follow(d: &Drome, id: &str, tool: &Resolved, line: &mut Line, task: &str, poll_ms: u64, cancel: &tokio::sync::Notify) -> Result<Value, (&'static str, String)> {
    let _ = d;
    let began = crate::db::clock();
    let limit = tool.spec["maxRunSeconds"].as_u64();
    let mut interval = poll_ms;
    loop {
        let wait = Duration::from_millis(interval.max(LEAST_POLL_MS));
        let until = tokio::time::Instant::now() + wait;
        loop {
            if let Some(limit) = limit {
                if crate::db::clock().duration_since(began).is_ok_and(|e| e >= Duration::from_secs(limit)) {
                    let _ = line.request("tasks/cancel", json!({"taskId": task})).await;
                    return Err(("budget", format!("run-time: the task {task} of {} had not ended at the Tool's run-time limit, maxRunSeconds {limit}: it was cancelled", tool.name)));
                }
            }
            let now = tokio::time::Instant::now();
            if now >= until {
                break;
            }
            tokio::select! {
                _ = cancel.notified() => {
                    let _ = line.request("tasks/cancel", json!({"taskId": task})).await;
                    return Err(("cancelled", format!("the direct call {id} was cancelled, and the task {task} of {} with it", tool.name)));
                }
                _ = tokio::time::sleep((until - now).min(Duration::from_millis(100))) => {}
            }
        }
        let answer = line.request("tasks/get", json!({"taskId": task})).await.map_err(|f| ("error", f.message))?;
        if let Some(e) = answer.get("error") {
            return Err(("error", format!("asking about the task {task} answered the error {}", crate::canon::to_string(e))));
        }
        let got = &answer["result"];
        set_message(id, got["statusMessage"].as_str());
        if let Some(ms) = got["pollIntervalMs"].as_u64() {
            interval = ms;
        }
        match got["status"].as_str().unwrap_or_default() {
            "completed" => return Ok(got["result"].clone()),
            "failed" => return Err(("error", format!("the task {task} failed with the error {}", crate::canon::to_string(&got["error"])))),
            "cancelled" => return Err(("cancelled", format!("the server cancelled its task {task}"))),
            "input_required" => {
                let _ = line.request("tasks/cancel", json!({"taskId": task})).await;
                return Err(("error", format!("{}: the task {task} asked for input, which drome answers for no tool: it was cancelled", crate::tools::ASKED_INPUT)));
            }
            _ => {}
        }
    }
}

/// A direct call as `GET /v0/calls/<id>` reads it: its record, with the tool's status message
/// while it works and FS-921's answer once it has ended, while drome holds them.
fn read_of(d: &Drome, user: &str, id: &str) -> Result<Value, ApiError> {
    let row = d.db.direct_call(id).map_err(ApiError::internal)?.ok_or_else(|| ApiError::not_found(format!("not-found: no direct call {id}")))?;
    if !crate::projects::is_owner(d, user) && crate::projects::entry(&d.db, &row.project, user).map_err(ApiError::internal)?.is_none() {
        return Err(refuse(StatusCode::FORBIDDEN, "other-project", format!("{user} is no member of the project {} of the direct call {id}", row.project)));
    }
    let mut out = row.to_json();
    let mut live = LIVE.lock().unwrap();
    live.retain(|_, l| l.ended.is_none_or(|at| at.elapsed() < HELD_FOR));
    if let Some(l) = live.get(id) {
        if row.ended.is_none() {
            if let Some(m) = &l.status_message {
                out["statusMessage"] = json!(m);
            }
        }
        if let Some(a) = &l.answer {
            for k in ["result", "labels"] {
                out[k] = a[k].clone();
            }
        }
    }
    Ok(out)
}

/// `GET /v0/calls/<id>` (FS-931).
pub async fn read(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(id): Path<String>) -> Result<Json<Value>, ApiError> {
    read_of(&d, &caller(&peer), &id).map(Json)
}

/// `DELETE /v0/calls/<id>` (FS-931): the tool's task cancelled; answers the call once it has
/// ended, or as it is after 30 seconds.
pub async fn cancel(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(id): Path<String>) -> Result<Json<Value>, ApiError> {
    let user = caller(&peer);
    read_of(&d, &user, &id)?;
    let notify = LIVE.lock().unwrap().get_mut(&id).and_then(|l| {
        l.cancelled = true;
        l.cancel.clone()
    });
    if let Some(n) = notify {
        n.notify_one();
        let until = Instant::now() + Duration::from_secs(30);
        while Instant::now() < until {
            if d.db.direct_call(&id).ok().flatten().is_some_and(|r| r.ended.is_some()) {
                break;
            }
            tokio::time::sleep(Duration::from_millis(100)).await;
        }
    }
    read_of(&d, &user, &id).map(Json)
}
