// SPDX-License-Identifier: Apache-2.0

//! The unit protocol's server (ARCHITECTURE.md, "The unit protocol"): one socket per unit of an
//! attempt, HTTP/1.1 with JSON bodies under `/v1/`, answering only the attempt's own operations.
//!
//! The token is looked up before anything else: one whose attempt has ended is refused as ended,
//! on every socket (FS-55), and a live one presented on a socket that is not its own is refused
//! too (FS-377). The two refusals carry different codes, `identity-ended` and
//! `identity-elsewhere`. A sandbox unit's socket serves reads alone — what its attempt may read,
//! its inputs among them: code a model wrote calls no tool and hands over nothing (FS-375).
use std::os::unix::fs::PermissionsExt;
use std::path::Path;
use std::sync::Arc;

use axum::Router;
use axum::body::Bytes;
use axum::extract::{Json, Path as UrlPath, RawQuery, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::routing::{get, post};
use serde_json::{Value, json};

use crate::Drome;
use crate::db::AppendError;
use crate::proxy::Ask;
use crate::records::{Checkpoint, Emitted, Kind};
use crate::runner::{self, Attempt};

/// The versions of the unit protocol this drome serves (FS-376).
pub const VERSIONS: &[&str] = &["v1"];

/// An error that is not an outcome: an HTTP status and a JSON body naming it. It changes
/// nothing (ARCHITECTURE.md, "Outcomes").
#[derive(Debug)]
pub struct Fault {
    pub status: StatusCode,
    pub error: &'static str,
    pub reason: String,
}

impl Fault {
    pub fn bad(error: &'static str, reason: &str) -> Fault {
        Fault { status: StatusCode::BAD_REQUEST, error, reason: reason.into() }
    }
    pub fn refused(error: &'static str, reason: &str) -> Fault {
        Fault { status: StatusCode::FORBIDDEN, error, reason: reason.into() }
    }
    pub fn internal(reason: &str) -> Fault {
        Fault { status: StatusCode::INTERNAL_SERVER_ERROR, error: "internal", reason: reason.into() }
    }
    pub fn io(e: std::io::Error) -> Fault {
        Fault::internal(&e.to_string())
    }
    /// A body the store did not take: cut short by its sender, or not written.
    pub fn incoming(e: crate::store::Incoming) -> Fault {
        match e {
            crate::store::Incoming::Cut(_) => Fault::bad("cut-short", &e.to_string()),
            crate::store::Incoming::Io(e) => Fault::io(e),
        }
    }
    pub fn db(e: rusqlite::Error) -> Fault {
        Fault::internal(&e.to_string())
    }
    /// The job's log would not take an append: nothing more of the attempt can be recorded,
    /// so nothing more of it happens. It is ended, and its unit stopped.
    pub async fn log_refused(d: &Arc<Drome>, a: &Arc<Attempt>, e: AppendError) -> Fault {
        // A job abandoned or failed stops its attempts, which end cancelled: this one has met the
        // stop before the stopper reached it (FS-264).
        if let AppendError::Stopped(_) = e {
            d.log(format!("{}: {e}", a.id));
            runner::end(d, a, runner::Ending::cancelled_only("the job was stopped, and this attempt with it".into())).await;
            return Fault { status: StatusCode::CONFLICT, error: "cancelled", reason: e.to_string() };
        }
        d.log(format!("{}: {e}; the attempt cannot go on", a.id));
        runner::end(d, a, runner::Ending::fail(runner::CLASSIFIER_CLASS, "classifier", "the job log refused an append", vec![])).await;
        Fault { status: StatusCode::SERVICE_UNAVAILABLE, error: "log-refused", reason: e.to_string() }
    }
}

impl IntoResponse for Fault {
    fn into_response(self) -> Response {
        (self.status, Json(json!({"error": self.error, "reason": self.reason}))).into_response()
    }
}

#[derive(Clone)]
struct Unit {
    d: Arc<Drome>,
    a: Arc<Attempt>,
    /// Which of the attempt's sockets this is: `unit` or `sandbox`.
    socket: &'static str,
}

/// Binds an attempt's socket. Anyone in the unit may connect; the token decides the rest, and
/// the socket is reachable from the host only through drome's own state directory.
pub fn bind(path: &Path) -> std::io::Result<tokio::net::UnixListener> {
    let _ = std::fs::remove_file(path);
    let l = std::os::unix::net::UnixListener::bind(path)?;
    std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o666))?;
    l.set_nonblocking(true)?;
    tokio::net::UnixListener::from_std(l)
}

pub async fn serve(d: Arc<Drome>, a: Arc<Attempt>, listener: tokio::net::UnixListener, socket: &'static str) {
    let app = Router::new()
        .route("/v1/attempt", get(attempt))
        .route("/v1/artifacts/{digest}", get(artifact))
        .route("/v1/model/next", post(model_next))
        .route("/v1/tool/call", post(tool_call))
        .route("/v1/output", post(output))
        .route("/v1/nodes", post(nodes))
        .route("/v1/apply", post(apply))
        .route("/v1/amendment", post(amendment))
        .route("/v1/checkpoint", get(checkpoint_get).put(checkpoint_put))
        .fallback(unknown)
        .with_state(Unit { d, a, socket })
        // A body a handler streams, or leaves unread when it refuses, is read to its end before
        // the answer: a program still sending it would otherwise see a broken pipe, not the answer.
        .layer(axum::middleware::from_fn(crate::api::read_whole_body));
    let _ = axum::serve(listener, app).await;
}

fn check(u: &Unit, headers: &HeaderMap) -> Result<(), Fault> {
    let token = headers
        .get("Authorization")
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.strip_prefix("Bearer "))
        .unwrap_or_default();
    let known = u.d.tokens.lock().unwrap().get(token).cloned();
    match known {
        None => Err(Fault { status: StatusCode::UNAUTHORIZED, error: "identity-unknown", reason: "no attempt has this token".into() }),
        Some(t) if t.ended => Err(Fault::refused("identity-ended", &format!("{} has ended", t.attempt))),
        Some(t) if t.attempt != u.a.id || t.socket != u.socket => {
            Err(Fault::refused("identity-elsewhere", "this token names another attempt's unit, not this socket's"))
        }
        Some(_) => Ok(()),
    }
}

/// Holds the attempt's one request at a time, and refuses a request once it has ended.
async fn hold(u: &Unit) -> Result<tokio::sync::MutexGuard<'_, ()>, Fault> {
    let guard = u.a.busy.try_lock().map_err(|_| Fault {
        status: StatusCode::CONFLICT,
        error: "busy",
        reason: "one request at a time per attempt".into(),
    })?;
    if u.a.is_ended() {
        return Err(Fault::refused("identity-ended", &format!("{} has ended", u.a.id)));
    }
    Ok(guard)
}

/// A sandbox unit's socket serves reads and nothing else (FS-375).
fn not_from_sandbox(u: &Unit, what: &str) -> Result<(), Fault> {
    if u.socket == "sandbox" {
        return Err(Fault::refused("sandbox-refused", &format!("code in a sandbox unit reads, and {what}")));
    }
    Ok(())
}

// Every handler takes the request's body, even one it has no use for, so the server has read
// the whole request before it answers. A connection closed with bytes of it unread is reset on
// Linux, and the loop could see the reset before the answer.

async fn attempt(State(u): State<Unit>, headers: HeaderMap, _body: Bytes) -> Result<Json<Value>, Fault> {
    check(&u, &headers)?;
    let (d, a) = (&u.d, &u.a);
    // For a program with a checkpoint, whether one exists; after an answer, the question and
    // the answer (ARCHITECTURE.md, "Questions, until area 4.2").
    let checkpoint = match declared_checkpoint(a) {
        Some(_) => json!(last_checkpoint(d, a)?.is_some()),
        None => Value::Null,
    };
    let answered = match &a.recovery {
        Some(r) if r.kind == "answer" => crate::gateway::answer_to(d, &a.job, &r.after)?
            .map(|(question, answer)| json!({"question": question, "answer": answer}))
            .unwrap_or(Value::Null),
        _ => Value::Null,
    };
    // For an attempt a complaint started, the complaint it is to answer (FS-151).
    let complaint = crate::complaint::read_by(d, a)
        .map_err(|e| Fault::internal(&e))?
        .map(|c| json!({"node": c.node, "input": c.input, "reason": c.reason}))
        .unwrap_or(Value::Null);
    // For an attempt of a new round, what its fuse rejected of the round before (FS-370).
    let rejected = crate::cascade::rejection(d, &a.job, a.recovery.as_ref())
        .map_err(|e| Fault::internal(&e))?
        .map(|r| r.to_json())
        .unwrap_or(Value::Null);
    // For an attempt of the result node after its result failed the acceptance contract (FS-362).
    let acceptance = crate::acceptance::rejection_json(d, a).map_err(|e| Fault::internal(&e))?;
    Ok(Json(json!({
        "attempt": a.id,
        "branch": a.branch,
        "rejected": rejected,
        "acceptance": acceptance,
        "identity": a.identity(),
        "kind": a.kind,
        // An item of a Dataset says which, and a Model's weights which version (7.4).
        "inputs": a.inputs.iter().map(|i| {
            let mut v = json!({"from": i.from, "reference": i.artifact, "digest": i.artifact});
            if let Some(ds) = &i.dataset {
                v["dataset"] = json!(ds);
                // Which item, its path and what it supersedes (5.21, FS-629).
                v["artifact"] = json!(i.artifact);
                v["item"] = json!(i.item);
                v["path"] = json!(i.path);
                v["supersedes"] = json!(i.supersedes);
            }
            if let Some(m) = &i.model {
                v["model"] = json!(m);
            }
            // A named output of its producer says which (2.6, FS-672).
            if let Some(o) = &i.output {
                v["output"] = json!(o);
            }
            v
        }).collect::<Vec<_>>(),
        "proposals": a.proposals.iter().map(|p| json!({"proposal": p.proposal, "tool": p.tool, "arguments": p.arguments})).collect::<Vec<_>>(),
        "checkpoint": checkpoint,
        "answered": answered,
        "complaint": complaint,
    })))
}

/// The checkpoint a program node declares, if it declares one (FS-113).
pub(crate) fn declared_checkpoint(a: &Attempt) -> Option<&str> {
    a.decl["checkpoint"].as_str().filter(|_| a.is_program())
}

/// The checkpoint the node's attempts last wrote on the attempt's branch, the attempt's own
/// included: its digest (FS-113, FS-724). An attempt that goes on in a new unit after drome's
/// restart keeps its id, and what it wrote in its old unit is where its program goes on from. A
/// branch reads nothing another stored for itself (FS-172).
pub(crate) fn last_checkpoint(d: &Drome, a: &Attempt) -> Result<Option<String>, Fault> {
    let recs = d.db.records_where(&a.job, Checkpoint::KIND, "node", &a.node).map_err(Fault::db)?;
    let branch: std::collections::HashMap<String, u64> =
        d.db.attempts(&a.job, &a.node).map_err(Fault::db)?.into_iter().map(|r| (r.attempt, r.branch)).collect();
    Ok(recs
        .into_iter()
        .rev()
        .map(|(_, _, b)| b)
        .find(|b| b["attempt"].as_str().and_then(|x| branch.get(x)) == Some(&a.branch))
        .and_then(|b| b["artifact"].as_str().map(str::to_string)))
}

/// `PUT /v1/checkpoint`: the program's checkpoint, written to the store, for the node's next
/// attempt. It travels through the store, never through the unit (FS-114).
async fn checkpoint_put(State(u): State<Unit>, headers: HeaderMap, body: axum::body::Body) -> Result<Json<Value>, Fault> {
    check(&u, &headers)?;
    not_from_sandbox(&u, "writes no checkpoint")?;
    let _g = hold(&u).await?;
    let (d, a) = (&u.d, &u.a);
    if declared_checkpoint(a).is_none() {
        return Err(Fault::bad("no-checkpoint", &format!("{} declares no checkpoint: only a program may (FS-115)", a.node)));
    }
    // Stored as it arrives, whatever its size (FS-549).
    let digest = d.store.put_stream(body).await.map_err(Fault::incoming)?;
    // Labelled from what the attempt read, never by the program (FS-156, FS-158).
    crate::labels::stored(d, a, &[&digest]).map_err(|e| Fault::internal(&e))?;
    let rec = Checkpoint { attempt: a.id.clone(), node: a.node.clone(), artifact: digest.clone() };
    if let Err(e) = d.db.append(&a.job, "", &[rec.record()]) {
        return Err(Fault::log_refused(d, a, e).await);
    }
    Ok(Json(json!({"checkpoint": digest})))
}

/// `GET /v1/checkpoint`: the checkpoint the node's attempts last wrote, the asking attempt's own
/// included, read as an input of this one; not found if none was written (FS-113, FS-724).
async fn checkpoint_get(State(u): State<Unit>, headers: HeaderMap, _body: Bytes) -> Result<Response, Fault> {
    check(&u, &headers)?;
    not_from_sandbox(&u, "reads no checkpoint")?;
    let (d, a) = (&u.d, &u.a);
    let none = || Fault { status: StatusCode::NOT_FOUND, error: "no-checkpoint", reason: format!("no attempt of {} wrote a checkpoint", a.node) };
    if declared_checkpoint(a).is_none() {
        return Err(none());
    }
    let digest = last_checkpoint(d, a)?.ok_or_else(none)?;
    let (data, size) = d.store.body(&digest).await.map_err(Fault::io)?.ok_or_else(none)?;
    if !d.db.reads_as(&a.job, &a.id, "input").map_err(Fault::db)?.contains(&digest) {
        let read = a.read(&digest, "input");
        if let Err(e) = d.db.append(&a.job, "", &[read.record()]) {
            return Err(Fault::log_refused(d, a, e).await);
        }
    }
    Ok(crate::api::streamed(data, size))
}

/// `GET /v1/artifacts/<digest>`: an artifact the attempt may read (FS-63), on its unit's socket
/// or its sandbox's (FS-375): one of its node's inputs, or the arguments of a proposal it may
/// carry out, as the `ready` record names them; or what drome stored for the attempt and
/// recorded it as reading — a spilled result (FS-72). Anything else is `not-readable`. drome
/// serves what the store holds; a proposal's digest is checked when it is carried out (FS-149).
async fn artifact(State(u): State<Unit>, headers: HeaderMap, UrlPath(digest): UrlPath<String>, _body: Bytes) -> Result<Response, Fault> {
    check(&u, &headers)?;
    let (d, a) = (&u.d, &u.a);
    let refused = || Fault { status: StatusCode::NOT_FOUND, error: "not-readable", reason: format!("{digest} is not readable by {}", a.id) };
    if !readable(d, a, &digest)? {
        // What another project holds is refused as such, and the refusal recorded (FS-304).
        if let Some(other) = crate::exports::other_project(d, a, &digest).map_err(|e| Fault::internal(&e))? {
            crate::exports::read_refused(d, a, &digest, &other).await?;
            return Ok((StatusCode::NOT_FOUND, Json(crate::exports::other_project_error(a, &digest, &other))).into_response());
        }
        return Err(refused());
    }
    // A losing candidate retention dropped answers its record (FS-200).
    if let Some(r) = crate::retention::dropped(d, &digest).map_err(|e| Fault::internal(&e))? {
        return Ok((StatusCode::GONE, Json(crate::retention::answer(&r))).into_response());
    }
    // An artifact erased while the attempt ran answers its erasure, and ends the attempt (6.5).
    if let Some(e) = crate::erasure::of_artifact(d, &digest).map_err(|e| Fault::internal(&e))? {
        let reason = erased_read(d, a, &digest, &e).await;
        return Ok((StatusCode::GONE, Json(json!({"error": "erased", "reasons": [reason], "erased": crate::erasure::resolved(&e)}))).into_response());
    }
    if !d.store.has(&digest) {
        return Err(refused());
    }
    if let Some(reason) = read_fence(d, a, &digest).await? {
        return Err(Fault::refused("read-refused", &reason));
    }
    read_input(d, a, &digest).await?;
    // Streamed from its file, never held whole (FS-549).
    let (data, size) = d.store.body(&digest).await.map_err(Fault::io)?.ok_or_else(refused)?;
    Ok(crate::api::streamed(data, size))
}

/// A read of an artifact an erasure removed while the attempt ran (ARCHITECTURE.md, "A running
/// job"): recorded as a read refused with reason `erased`, and the attempt fails `upstream`, its
/// node then handled as any whose input failed. Returns the reason.
pub async fn erased_read(d: &Arc<Drome>, a: &Arc<Attempt>, digest: &str, e: &crate::db::ErasureRow) -> String {
    let reason = format!("{digest} was erased by erasure {} of {} while {} ran", e.id, e.principal, a.id);
    d.log(format!("{}: {reason}", a.id));
    let labels = crate::labels::of_attempt(d, a, &[]).map(|l| l.to_json()).unwrap_or(Value::Null);
    let rec = crate::records::Refused { attempt: a.id.clone(), fence: "read".into(), what: digest.into(), labels, reason: Some("erased".into()) };
    let ending = runner::Ending { before: vec![rec.record()], ..runner::Ending::fail("upstream", "structural", &reason, vec![runner::Ev::Before(0)]) };
    runner::end(d, a, ending).await
}

/// The label check at a read (FS-164): `evaluation-only` content is refused to a node that is
/// neither a check nor a declassify node, at the read, which ends its attempt `policy` (FS-161).
/// Returns the reason, if it was refused.
pub async fn read_fence(d: &Arc<Drome>, a: &Arc<Attempt>, digest: &str) -> Result<Option<String>, Fault> {
    let Some(labels) = crate::labels::of(&d.db, digest).map_err(|e| Fault::internal(&e))? else { return Ok(None) };
    if crate::labels::may_read(crate::labels::role(&a.decl), &labels) {
        return Ok(None);
    }
    let seen = crate::labels::of_attempt(d, a, &[digest.to_string()]).map_err(|e| Fault::internal(&e))?;
    Ok(Some(crate::labels::refuse(d, a, "read", digest, &seen).await))
}

/// Whether the attempt may read `digest` (FS-63): what its node was given — its inputs, a
/// proposal's arguments — or what it has already been recorded as reading.
pub fn readable(d: &Drome, a: &Attempt, digest: &str) -> Result<bool, Fault> {
    Ok(a.given(digest) || d.db.reads(&a.job, &a.id).map_err(Fault::db)?.iter().any(|r| r == digest))
}

/// Records a read of what the attempt was given, as `input`, the first time it is read (FS-64).
pub async fn read_input(d: &Arc<Drome>, a: &Arc<Attempt>, digest: &str) -> Result<(), Fault> {
    if !a.given(digest) || d.db.reads_as(&a.job, &a.id, "input").map_err(Fault::db)?.iter().any(|r| r == digest) {
        return Ok(());
    }
    let read = a.read(digest, "input");
    if let Err(e) = d.db.append(&a.job, "", &[read.record()]) {
        return Err(Fault::log_refused(d, a, e).await);
    }
    Ok(())
}

async fn model_next(State(u): State<Unit>, headers: HeaderMap, _body: Bytes) -> Result<Json<Value>, Fault> {
    check(&u, &headers)?;
    not_from_sandbox(&u, "asks for no model response")?;
    let _g = hold(&u).await?;
    crate::gateway::next(&u.d, &u.a).await.map(Json)
}

/// `POST /v1/tool/call`: an agent names a tool call of a settled response, `{"response",
/// "index"}`; a program names a tool and its arguments, `{"tool", "arguments"}`, adding
/// `"proposal"` for a call that carries out a proposal (2.4).
async fn tool_call(State(u): State<Unit>, headers: HeaderMap, body: Bytes) -> Result<Json<Value>, Fault> {
    check(&u, &headers)?;
    not_from_sandbox(&u, "calls no tool")?;
    let body: Value = serde_json::from_slice(&body).unwrap_or(Value::Null);
    // Nothing sets a label from inside a unit (FS-158): neither beside a call nor among its
    // arguments.
    if body.get("labels").is_some() || body["arguments"].get("labels").is_some() {
        return Err(Fault::refused("labels-not-settable", "labels are computed by drome from what the attempt read, never set by it"));
    }
    let ask = if u.a.is_program() {
        let (Some(tool), arguments) = (body["tool"].as_str(), &body["arguments"]) else {
            return Err(Fault::bad("malformed", "a program names a tool call as {\"tool\": <name>, \"arguments\": {...}}"));
        };
        let proposal = body["proposal"].as_str().map(str::to_string);
        let mut arguments = if arguments.is_null() { json!({}) } else { arguments.clone() };
        // From area 10.5, `drome-call --input <argument>=<name>`: `inputs` names inputs of the
        // node, each set as that argument's artifact in place of any value given it (FS-791). A
        // call's arguments are then a JSON object, as `drome-call` takes them (FS-794).
        if let Some(inputs) = body["inputs"].as_object() {
            if !arguments.is_object() {
                return Err(Fault::bad("malformed", "a call's arguments are a JSON object"));
            }
            for (argument, name) in inputs {
                arguments[argument] = match name.as_array() {
                    // Given more than once: the list of them all in the order given, a Dataset's
                    // items joining it in their order.
                    Some(names) => {
                        let mut all = Vec::new();
                        for name in names {
                            let items = name.as_str().filter(|n| crate::tools::input_named(&u.a, n).is_none()).and_then(|n| crate::tools::items_named(&u.a, n));
                            match items {
                                Some(items) => all.extend(items.into_iter().map(|digest| json!({crate::tools::NAMES_ARTIFACT: digest}))),
                                None => all.push(json!({crate::tools::NAMES_ARTIFACT: name})),
                            }
                        }
                        Value::Array(all)
                    }
                    None => json!({crate::tools::NAMES_ARTIFACT: name}),
                };
            }
        }
        Ask::Program { tool: tool.into(), arguments, proposal }
    } else {
        let (Some(response), Some(index)) = (body["response"].as_str(), body["index"].as_u64()) else {
            return Err(Fault::bad("malformed", "an agent names a tool call as {\"response\": <call id>, \"index\": n}"));
        };
        Ask::Agent { response: response.into(), index }
    };
    let _g = hold(&u).await?;
    crate::proxy::call(&u.d, &u.a, ask).await.map(Json)
}

/// `POST /v1/nodes`: a program creates a node, the body `drome_create`'s arguments, `{"node",
/// "again"}` (ARCHITECTURE.md, "Creating a node"). A creation refused is the body of a 409.
async fn nodes(State(u): State<Unit>, headers: HeaderMap, body: Bytes) -> Result<Response, Fault> {
    check(&u, &headers)?;
    not_from_sandbox(&u, "creates no node")?;
    let _g = hold(&u).await?;
    let (d, a) = (&u.d, &u.a);
    let arguments = serde_json::from_slice::<Value>(&body).map_err(|e| format!("the body is not JSON: {e}"));
    let calls = d.db.calls(&a.job, &a.id).map_err(Fault::db)?;
    let call = crate::proxy::next_call(a, &calls);
    let told = crate::growth::call(d, a, &call, arguments, None).await?;
    if told["error"] == true {
        return Ok((StatusCode::CONFLICT, Json(told["result"].clone())).into_response());
    }
    Ok(Json(told).into_response())
}

/// `POST /v1/apply`: always refused (FS-372, ARCHITECTURE.md, "An attempt is never a declarer").
/// An attempt is no member of its project, whatever it has read and whatever it sends; the body
/// is read whole and not looked at, and nothing is appended or admitted.
async fn apply(State(u): State<Unit>, headers: HeaderMap, _body: Bytes) -> Result<Response, Fault> {
    check(&u, &headers)?;
    let body = json!({"error": "not-a-member", "reasons": [format!("{} is no member of the project", u.a.id)]});
    Ok((StatusCode::FORBIDDEN, Json(body)).into_response())
}

/// `POST /v1/amendment`: the attempt's job proposes a whole replacement of its acceptance contract,
/// `{"accepts": {...}}` (ARCHITECTURE.md, "An amendment, and a contract that cannot otherwise be
/// reached"). One that breaks admission's rules is refused 422 `refused`, with every reason; any
/// other raises a question addressed to a person, whoever declared the job and whatever the attempt
/// has read, and changes nothing until a person accepts it (FS-260, FS-261).
async fn amendment(State(u): State<Unit>, headers: HeaderMap, body: Bytes) -> Result<Response, Fault> {
    check(&u, &headers)?;
    not_from_sandbox(&u, "proposes no amendment")?;
    let _g = hold(&u).await?;
    let body: Value = serde_json::from_slice(&body).unwrap_or(Value::Null);
    if !body["accepts"].is_object() {
        return Err(Fault::bad("malformed", "an amendment is {\"accepts\": {...}}, a whole replacement of the contract"));
    }
    match crate::acceptance::propose(&u.d, &u.a, &body["accepts"]).await {
        Ok(question) => Ok(Json(json!({"question": question})).into_response()),
        Err(crate::acceptance::Proposal::Refused(reasons)) => {
            Ok((StatusCode::UNPROCESSABLE_ENTITY, Json(json!({"error": "refused", "reasons": reasons}))).into_response())
        }
        Err(crate::acceptance::Proposal::Failed(e)) => Err(Fault::internal(&e)),
    }
}

/// `POST /v1/output`: the attempt's output. An agent names its final answer, a settled response
/// with no tool calls, and drome takes its content; a program sends the bytes. drome stores it,
/// referenced by nothing that makes it readable, and the attempt has emitted; publishing is the
/// checker's, outside the unit (FS-83, FS-85, FS-86).
///
/// From area 2.6, `POST /v1/output?name=<name>` is a program's named output, as `drome-output`
/// sends it: held by the attempt, which goes on, and answered `{"name", "digest", "bytes"}`
/// (FS-669).
///
/// From area 5.23, `POST /v1/output?name=answer`, as `drome-output answer` sends it, is a
/// program's final answer, held as a named output is, a later one replacing it, and handed over
/// when the program exits 0 (FS-687). Code in a sandbox unit, or an agent, has no such answer:
/// refused 404 `output-not-declared`, as an output it does not declare.
async fn output(State(u): State<Unit>, headers: HeaderMap, RawQuery(query): RawQuery, body: axum::body::Body) -> Result<Json<Value>, Fault> {
    check(&u, &headers)?;
    let name = query.as_deref().and_then(output_name);
    // From area 10.5, `drome-call --output` hands over an artifact a call of the attempt was
    // given, named by `artifact=<digest>` in place of a body: one the attempt may read (FS-792).
    let body = match query.as_deref().and_then(|q| query_value(q, "artifact")) {
        Some(digest) => {
            let _ = axum::body::to_bytes(body, usize::MAX).await;
            let refused = || Fault { status: StatusCode::NOT_FOUND, error: "not-readable", reason: format!("{digest} is not readable by {}", u.a.id) };
            if !readable(&u.d, &u.a, &digest)? {
                return Err(refused());
            }
            u.d.store.body(&digest).await.map_err(Fault::io)?.ok_or_else(refused)?.0
        }
        None => body,
    };
    if name.as_deref() == Some(crate::outputs::ANSWER) && (u.socket == "sandbox" || !u.a.is_program() || u.a.resolves.is_some()) {
        let _ = axum::body::to_bytes(body, usize::MAX).await;
        let reason = format!(
            "{}: answer is a program's final answer; {}",
            crate::outputs::NOT_DECLARED,
            if u.socket == "sandbox" { "in a sandbox unit an agent's final answer is its last response" } else { "an agent's final answer is its last response" }
        );
        return Err(Fault { status: StatusCode::NOT_FOUND, error: crate::outputs::NOT_DECLARED, reason });
    }
    not_from_sandbox(&u, "hands over nothing")?;
    let _g = hold(&u).await?;
    let (d, a) = (&u.d, &u.a);
    if let Some(name) = name {
        if a.is_ended() || a.is_done_in_unit() {
            return Err(Fault::refused("identity-ended", &format!("{} has handed over its output", a.id)));
        }
        if !a.is_program() {
            return Err(Fault::bad("malformed", "an agent publishes a named output with drome_publish"));
        }
        if name == crate::outputs::ANSWER {
            return crate::outputs::answer_from_program(d, a, body).await.map(Json);
        }
        return crate::outputs::from_program(d, a, &name, body).await.map(Json);
    }
    // Held by the test, the attempt stays running and hands over nothing until released (FS-135).
    d.seams.handing_over(&a.job, &a.node, a.branch, || a.is_ended()).await;
    if a.is_ended() {
        return Err(Fault::refused("identity-ended", &format!("{} has ended", a.id)));
    }
    // A program's output is stored as it arrives, whatever its size (FS-549); a resolver's is its
    // answer, read whole.
    if a.is_program() && a.resolves.is_none() {
        let digest = d.store.put_stream(body).await.map_err(Fault::incoming)?;
        return emitted(d, a, digest).await;
    }
    let body = axum::body::to_bytes(body, usize::MAX).await.map_err(|e| Fault::bad("cut-short", &format!("the body was cut short: {e}")))?;
    let bytes = if a.is_program() {
        body.to_vec()
    } else {
        let body: Value = serde_json::from_slice(&body).unwrap_or(Value::Null);
        let response = body["response"].as_str().ok_or_else(|| Fault::bad("malformed", "an agent names its final response"))?;
        let m = d
            .db
            .call(&a.job, response)
            .map_err(Fault::db)?
            .filter(|c| c.attempt == a.id && c.target_kind == "model" && c.state == "settled")
            .ok_or_else(|| Fault::bad("unknown-response", &format!("{response} is no settled response of this attempt")))?;
        let message = crate::gateway::settled_message(d, &m)?;
        if !crate::gateway::tool_calls(&message).is_empty() {
            return Err(Fault::bad("not-final", "a response with tool calls is not an output"));
        }
        message["content"].as_str().unwrap_or_default().as_bytes().to_vec()
    };
    // A resolver's output is its answer, never published (ARCHITECTURE.md, "Resolvers").
    if let Some(q) = &a.resolves {
        let text = String::from_utf8_lossy(&bytes).into_owned();
        crate::questions::resolver_output(d, a, q, text).await.map_err(|e| Fault::internal(&e))?;
        return Ok(Json(json!({"outcome": "emitted"})));
    }
    // Step 1 of publishing: the output stored, referenced by nothing a reader may read (FS-87).
    let digest = d.store.put(&bytes).map_err(Fault::io)?;
    emitted(d, a, digest).await
}

/// The `name` of a query, percent-decoded.
fn output_name(query: &str) -> Option<String> {
    query_value(query, "name")
}

/// The value of `key` in a query, percent-decoded.
fn query_value(query: &str, key: &str) -> Option<String> {
    let value = query.split('&').find_map(|kv| kv.strip_prefix(key).and_then(|rest| rest.strip_prefix('=')))?;
    let bytes = value.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut k = 0;
    while k < bytes.len() {
        match bytes[k] {
            b'%' if k + 2 < bytes.len() => {
                let hex = std::str::from_utf8(&bytes[k + 1..k + 3]).ok().and_then(|h| u8::from_str_radix(h, 16).ok());
                match hex {
                    Some(b) => {
                        out.push(b);
                        k += 3;
                        continue;
                    }
                    None => out.push(b'%'),
                }
            }
            b'+' => out.push(b' '),
            b => out.push(b),
        }
        k += 1;
    }
    String::from_utf8(out).ok().filter(|n| !n.is_empty())
}

/// A program's final answer held from `drome-output answer`, handed over as it exits 0 (5.23,
/// FS-687), as if it had sent it last, then the attempt's units cleaned up. Spawned from a plain
/// function: the runner calls it where it starts attempts, and the hand-over spawns the checker,
/// which starts attempts too, so the runner's future must not hold this one's.
pub fn hand_over_held(d: Arc<Drome>, a: Arc<Attempt>, digest: String) {
    tokio::spawn(async move {
        if let Err(f) = emitted(&d, &a, digest).await {
            d.log(format!("{}: its held final answer was not handed over: {} {}", a.id, f.error, f.reason));
        }
        runner::cleanup(&d, &a).await;
    });
}

/// The attempt's output, stored as `digest`, labelled and recorded `emitted`; its checks and its
/// publication follow outside the unit (FS-83, FS-87).

async fn emitted(d: &Arc<Drome>, a: &Arc<Attempt>, digest: String) -> Result<Json<Value>, Fault> {
    // Labelled from what the attempt read (FS-156); a declassify node's output, once a person
    // has decided what it is released as (FS-166).
    if crate::labels::role(&a.decl) != crate::labels::DECLASSIFY {
        crate::labels::stored(d, a, &[&digest]).map_err(|e| Fault::internal(&e))?;
    }
    let emitted = Emitted { attempt: a.id.clone(), output: digest.clone() }.record();
    if let Err(e) = d.db.append(&a.job, "", &[emitted]) {
        return Err(Fault::log_refused(d, a, e).await);
    }
    runner::hand_over(d, a);
    d.seams.published(&a.job, &a.job_name, &a.node, 1);
    tokio::spawn(crate::checker::publish(d.clone(), a.clone(), digest));
    Ok(Json(json!({"outcome": "emitted"})))
}

/// A path under a version drome does not serve is refused, listing those it does (FS-376).
async fn unknown(uri: axum::http::Uri, _body: Bytes) -> Response {
    let version = uri.path().trim_start_matches('/').split('/').next().unwrap_or_default();
    if !VERSIONS.contains(&version) {
        let body = json!({
            "error": "unknown-version",
            "reason": format!("this drome serves the unit protocol versions {}", VERSIONS.join(", ")),
            "versions": VERSIONS,
        });
        return (StatusCode::NOT_FOUND, Json(body)).into_response();
    }
    Fault { status: StatusCode::NOT_FOUND, error: "unknown-operation", reason: format!("no operation {}", uri.path()) }.into_response()
}
