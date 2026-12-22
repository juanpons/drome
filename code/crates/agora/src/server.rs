// SPDX-License-Identifier: Apache-2.0

//! The agora as an MCP server (FS-814 to FS-822; specs/TOOLS.md): MCP's revision 2026-07-28 over
//! Streamable HTTP at `/mcp`, stateless, with no `initialize`; every request carries a
//! participant's token as its bearer, and one that carries none this agora made is answered 401
//! (FS-815).
//!
//! - **Its tools** are `create`, `join`, `leave`, `post`, `messages`, `members` and `erase`. Each
//!   answers `structuredContent` to its `outputSchema`, the same object as its text; a refusal is
//!   an error result whose text begins with its word.
//! - **A read that waits** (FS-819): `messages` with `wait` and nothing above `after` is, to a
//!   call that declares the tasks extension, a task that completes at the next post; to any
//!   other call the read is held for `wait` seconds, 300 at most. A task lives in this process:
//!   each `tasks/get` reads the conversation again. A call sent again with the idempotency key
//!   of a task that is kept is answered that task (T-8).
use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use axum::body::Bytes;
use axum::extract::State;
use axum::http::{HeaderMap, StatusCode, header};
use axum::response::{IntoResponse, Response};
use serde_json::{Map, Value, json};

use crate::store::{Error, Message, Participant, Refusal, Store};

pub const MODERN: &str = "2026-07-28";
/// The revision before, opened with `initialize`, which the agora answers too (TOOLS.md, T-14;
/// FS-858).
pub const OLDER: &str = "2025-06-18";
const META_VERSION: &str = "io.modelcontextprotocol/protocolVersion";
const META_CAPABILITIES: &str = "io.modelcontextprotocol/clientCapabilities";
const META_SERVER: &str = "io.modelcontextprotocol/serverInfo";
const TASKS: &str = "io.modelcontextprotocol/tasks";
const KEY: &str = "drome/idempotencyKey";
const UNSUPPORTED_VERSION: i64 = -32022;
const INSTRUCTIONS: &str = "An agora holds conversations: create one (an admin), join it, post to it, and read its messages, each numbered from 1 in the order it was posted.";
const UNKNOWN_TASK: i64 = -32602;
/// The longest a read that is no task is held (FS-819).
const MAX_HOLD: u64 = 300;
/// How often a client is asked to ask about a waiting read.
const POLL_MS: u64 = 250;
/// A task nobody has asked about for this long is forgotten.
const FORGET: Duration = Duration::from_secs(24 * 3600);
/// The largest request taken: a post's text, in JSON, with room to spare.
const BODY_LIMIT: usize = 64 << 20;

enum Ended {
    Completed(Value),
    Cancelled,
}

/// A read that waits, kept as a task.
struct Task {
    participant: String,
    conversation: String,
    after: u64,
    created: String,
    key: Option<String>,
    ended: Option<Ended>,
    asked: Instant,
}

pub struct Agora {
    store: Store,
    tasks: Mutex<HashMap<String, Task>>,
    /// Wakes every held read to look again, after each post.
    posted: tokio::sync::Notify,
}

impl Agora {
    pub fn new(store: Store) -> Agora {
        Agora { store, tasks: Mutex::new(HashMap::new()), posted: tokio::sync::Notify::new() }
    }
}

fn now() -> String {
    humantime::format_rfc3339_millis(std::time::SystemTime::now()).to_string()
}

// --- the tools, as `tools/list` gives them

fn tool(name: &str, description: &str, properties: Value, required: &[&str], output: Value, output_required: &[&str]) -> Value {
    json!({
        "name": name,
        "description": description,
        "inputSchema": {"type": "object", "properties": properties, "required": required, "additionalProperties": false},
        "outputSchema": {"type": "object", "properties": output, "required": output_required},
    })
}

pub fn tools() -> Value {
    let conversation = json!({"type": "string", "description": "The conversation's name."});
    let message = json!({
        "type": "object",
        "properties": {
            "seq": {"type": "integer", "description": "The message's number in its conversation, from 1."},
            "from": {"type": "object", "properties": {"participant": {"type": "string"}, "as": {"type": "string"}}, "required": ["participant"]},
            "at": {"type": "string", "description": "When it was posted, RFC 3339 in UTC."},
            "text": {"type": "string"},
            "erased": {"type": "boolean", "description": "True, with no text, for a message an admin erased."},
        },
        "required": ["seq", "from", "at"],
    });
    json!([
        tool(
            "create",
            "Create a conversation of this name. Only a participant added with --admin may. A name already created is answered as it is, unchanged, with exists true.",
            json!({"name": {"type": "string", "description": "The new conversation's name."},
                   "maxBytes": {"type": "integer", "minimum": 1, "description": "The most UTF-8 bytes one of its messages may have; 65536 when left out."}}),
            &["name"],
            json!({"name": {"type": "string"}, "maxBytes": {"type": "integer"}, "exists": {"type": "boolean"}}),
            &["name", "maxBytes", "exists"],
        ),
        tool(
            "join",
            "Join a conversation, as the participant your token names: you may then post to it and read it. Joining one you have joined changes nothing.",
            json!({"conversation": conversation}),
            &["conversation"],
            json!({"conversation": {"type": "string"}, "participant": {"type": "string"}, "changed": {"type": "boolean"}}),
            &["conversation", "participant", "changed"],
        ),
        tool(
            "leave",
            "Leave a conversation you joined. Leaving one you have not joined changes nothing.",
            json!({"conversation": conversation}),
            &["conversation"],
            json!({"conversation": {"type": "string"}, "participant": {"type": "string"}, "changed": {"type": "boolean"}}),
            &["conversation", "participant", "changed"],
        ),
        tool(
            "post",
            "Post a message to a conversation you joined; the answer is its number, seq. Give `as` only if you were added with --vouches: the message is then shown as yours and that name's. A text longer than the conversation takes is refused message-too-long.",
            json!({"conversation": conversation, "text": {"type": "string", "description": "The message."},
                   "as": {"type": "string", "description": "In whose name it is posted, by a participant that vouches."}}),
            &["conversation", "text"],
            json!({"seq": {"type": "integer"}}),
            &["seq"],
        ),
        tool(
            "messages",
            "Read the messages of a conversation you joined numbered above `after` (0, or left out, for all), oldest first. With `wait`, when there are none yet: a client that declares tasks is given a task that completes at the next post; any other is answered after at most that many seconds, 300 at most.",
            json!({"conversation": conversation,
                   "after": {"type": "integer", "minimum": 0, "description": "The number above which messages are given."},
                   "wait": {"type": "integer", "minimum": 0, "description": "Seconds to wait for a message when there is none."}}),
            &["conversation"],
            json!({"messages": {"type": "array", "items": message}}),
            &["messages"],
        ),
        tool(
            "members",
            "List the participants that have joined a conversation, by name.",
            json!({"conversation": conversation}),
            &["conversation"],
            json!({"members": {"type": "array", "items": {"type": "string"}}}),
            &["members"],
        ),
        tool(
            "erase",
            "Erase one message of a conversation by its number: its text is removed for good, its number stays, and reads give it as erased. Only a participant added with --admin may.",
            json!({"conversation": conversation, "seq": {"type": "integer", "minimum": 1, "description": "The message's number."}}),
            &["conversation", "seq"],
            json!({"conversation": {"type": "string"}, "seq": {"type": "integer"}, "erased": {"type": "boolean"}}),
            &["conversation", "seq", "erased"],
        ),
    ])
}

// --- results

fn done(structured: Value) -> Value {
    json!({"resultType": "complete", "content": [{"type": "text", "text": structured.to_string()}], "structuredContent": structured, "isError": false})
}

/// A tool's own refusal: a result, never a JSON-RPC error, its text beginning with its word (T-5).
fn refusal(r: &Refusal) -> Value {
    let mut structured = json!({"error": r.word()});
    if let Refusal::TooLong { bytes, max, .. } = r {
        structured["bytes"] = json!(bytes);
        structured["maxBytes"] = json!(max);
    }
    json!({"resultType": "complete", "content": [{"type": "text", "text": r.text()}], "structuredContent": structured, "isError": true,
           "_meta": {"drome/class": if matches!(r, Refusal::TooLong { .. }) { "underspecified" } else { "capability" }}})
}

fn bad_arguments(why: &str) -> Value {
    json!({"resultType": "complete", "content": [{"type": "text", "text": format!("bad-arguments: {why}")}], "isError": true, "_meta": {"drome/class": "underspecified"}})
}

fn message_json(m: &Message) -> Value {
    let mut from = json!({"participant": m.participant});
    if let Some(as_) = &m.as_ {
        from["as"] = json!(as_);
    }
    let mut out = json!({"seq": m.seq, "from": from, "at": m.at});
    match &m.text {
        Some(text) if !m.erased => out["text"] = json!(text),
        _ => out["erased"] = json!(true),
    }
    out
}

fn messages_result(found: &[Message]) -> Value {
    done(json!({"messages": found.iter().map(message_json).collect::<Vec<_>>()}))
}

/// What a tool's call came to: a result, or the store's own fault, a JSON-RPC error.
type Called = Result<Value, Value>;

fn fault(e: Error) -> Called {
    match e {
        Error::Refused(r) => Ok(refusal(&r)),
        Error::Store(e) => Err(json!({"code": -32603, "message": format!("the agora's state could not be read or written: {e}")})),
    }
}

fn task_wire(id: &str, t: &Task) -> Value {
    let (status, message) = match &t.ended {
        None => ("working", format!("waiting for a message of {} above {}", t.conversation, t.after)),
        Some(Ended::Completed(_)) => ("completed", "done".to_string()),
        Some(Ended::Cancelled) => ("cancelled", "cancelled".to_string()),
    };
    let mut wire = json!({"taskId": id, "status": status, "statusMessage": message, "createdAt": t.created, "lastUpdatedAt": now(), "ttlMs": null, "pollIntervalMs": POLL_MS});
    if let Some(Ended::Completed(result)) = &t.ended {
        wire["result"] = result.clone();
    }
    wire
}

impl Agora {
    fn call_plain(&self, who: &Participant, name: &str, args: &Map<String, Value>, key: Option<&str>) -> Called {
        let text = |field: &str| args.get(field).and_then(Value::as_str).filter(|s| !s.is_empty());
        let whole = |field: &str| match args.get(field) {
            None | Some(Value::Null) => Ok(None),
            Some(v) => v.as_u64().map(Some).ok_or(()),
        };
        let conversation = || text("conversation").ok_or_else(|| bad_arguments("conversation is the conversation's name, a string"));
        let got = match name {
            "create" => {
                let Some(name) = text("name") else { return Ok(bad_arguments("name is the new conversation's name, a string")) };
                let Ok(max) = whole("maxBytes") else { return Ok(bad_arguments("maxBytes is a whole number of bytes")) };
                if max == Some(0) {
                    return Ok(bad_arguments("maxBytes is at least 1"));
                }
                self.store.create(who, name, max).map(|(max, exists)| done(json!({"name": name, "maxBytes": max, "exists": exists})))
            }
            "join" | "leave" => {
                let c = match conversation() {
                    Ok(c) => c,
                    Err(bad) => return Ok(bad),
                };
                self.store.join(who, c, name == "join").map(|changed| done(json!({"conversation": c, "participant": who.name, "changed": changed})))
            }
            "members" => {
                let c = match conversation() {
                    Ok(c) => c,
                    Err(bad) => return Ok(bad),
                };
                self.store.members(c).map(|members| done(json!({"members": members})))
            }
            "post" => {
                let c = match conversation() {
                    Ok(c) => c,
                    Err(bad) => return Ok(bad),
                };
                let Some(body) = args.get("text").and_then(Value::as_str) else { return Ok(bad_arguments("text is the message, a string")) };
                let as_ = match args.get("as") {
                    None | Some(Value::Null) => None,
                    Some(Value::String(a)) if !a.is_empty() => Some(a.as_str()),
                    Some(_) => return Ok(bad_arguments("as is a name, a string that is not empty")),
                };
                let posted = self.store.post(who, c, body, as_, key);
                if matches!(posted, Ok((_, true))) {
                    self.posted.notify_waiters();
                }
                posted.map(|(seq, _)| done(json!({"seq": seq})))
            }
            "messages" => {
                let c = match conversation() {
                    Ok(c) => c,
                    Err(bad) => return Ok(bad),
                };
                let Ok(after) = whole("after") else { return Ok(bad_arguments("after is a message's number, a whole number")) };
                self.store.messages(who, c, after.unwrap_or(0)).map(|found| messages_result(&found))
            }
            "erase" => {
                let c = match conversation() {
                    Ok(c) => c,
                    Err(bad) => return Ok(bad),
                };
                let Ok(Some(seq)) = whole("seq") else { return Ok(bad_arguments("seq is the message's number, a whole number")) };
                self.store.erase(who, c, seq).map(|()| done(json!({"conversation": c, "seq": seq, "erased": true})))
            }
            other => return Err(json!({"code": -32602, "message": format!("no tool {other}: this server's tools are create, join, leave, post, messages, members and erase")})),
        };
        got.or_else(fault)
    }

    fn forget_old(tasks: &mut HashMap<String, Task>) {
        tasks.retain(|_, t| t.asked.elapsed() < FORGET);
    }

    /// `tools/call`: a read that waits with nothing to give is a task for a client that declares
    /// tasks, and is held otherwise; every other call is answered in the call.
    async fn call(&self, who: &Participant, params: &Value) -> Called {
        let name = params["name"].as_str().unwrap_or_default();
        let empty = Map::new();
        let args = match &params["arguments"] {
            Value::Object(m) => m,
            Value::Null => &empty,
            _ => return Ok(bad_arguments("a call's arguments are an object")),
        };
        let key = params["_meta"][KEY].as_str();
        let wait = match args.get("wait") {
            None | Some(Value::Null) => None,
            Some(v) => match v.as_u64() {
                Some(w) => Some(w),
                None => return Ok(bad_arguments("wait is a whole number of seconds")),
            },
        };
        let Some(wait) = wait.filter(|_| name == "messages") else { return self.call_plain(who, name, args, key) };
        let declares = params["_meta"][META_CAPABILITIES]["extensions"].get(TASKS).is_some();
        if declares {
            // The call sent again with the key of a task that is kept: that task, and no other.
            if let Some(key) = key {
                let mut tasks = self.tasks.lock().unwrap();
                if let Some((id, t)) = tasks.iter_mut().find(|(_, t)| t.participant == who.name && t.key.as_deref() == Some(key)) {
                    t.asked = Instant::now();
                    let mut wire = task_wire(id, t);
                    wire["resultType"] = json!("task");
                    return Ok(wire);
                }
            }
            let first = self.call_plain(who, name, args, key)?;
            let none_yet = first["isError"] != true && first["structuredContent"]["messages"].as_array().is_some_and(Vec::is_empty);
            if !none_yet {
                return Ok(first);
            }
            let id = hex::encode(rand::random::<[u8; 32]>());
            let t = Task {
                participant: who.name.clone(),
                conversation: args.get("conversation").and_then(Value::as_str).unwrap_or_default().to_string(),
                after: args.get("after").and_then(Value::as_u64).unwrap_or(0),
                created: now(),
                key: key.map(str::to_string),
                ended: None,
                asked: Instant::now(),
            };
            let mut wire = task_wire(&id, &t);
            wire["resultType"] = json!("task");
            let mut tasks = self.tasks.lock().unwrap();
            Agora::forget_old(&mut tasks);
            tasks.insert(id, t);
            return Ok(wire);
        }
        // Held, for a client that declares no tasks (T-7): answered with what was posted, or with
        // none once the seconds have passed. A client that closes its request drops this.
        let until = Instant::now() + Duration::from_secs(wait.min(MAX_HOLD));
        loop {
            // Armed before looking, so that a post made between the look and the wait wakes it.
            let notified = self.posted.notified();
            tokio::pin!(notified);
            notified.as_mut().enable();
            let got = self.call_plain(who, name, args, key)?;
            let left = until.saturating_duration_since(Instant::now());
            let none_yet = got["isError"] != true && got["structuredContent"]["messages"].as_array().is_some_and(Vec::is_empty);
            if !none_yet || left.is_zero() {
                return Ok(got);
            }
            tokio::select! {
                _ = &mut notified => {}
                _ = tokio::time::sleep(left) => {}
            }
        }
    }

    fn unknown_task(id: &str) -> Value {
        json!({"code": UNKNOWN_TASK, "message": format!("no task {id}: a task lives in the agora process that made it, and is its participant's alone")})
    }

    /// `tasks/get`: the task as it is now; a waiting read completes once a message is there,
    /// with what was posted above its `after`.
    fn task_get(&self, who: &Participant, id: &str) -> Called {
        let mut tasks = self.tasks.lock().unwrap();
        let Some(t) = tasks.get_mut(id).filter(|t| t.participant == who.name) else { return Err(Agora::unknown_task(id)) };
        t.asked = Instant::now();
        if t.ended.is_none() {
            match self.store.messages(who, &t.conversation, t.after) {
                Ok(found) if found.is_empty() => {}
                Ok(found) => t.ended = Some(Ended::Completed(messages_result(&found))),
                // A read the agora now refuses, of one who left meanwhile, is what there is to tell.
                Err(Error::Refused(r)) => t.ended = Some(Ended::Completed(refusal(&r))),
                Err(e) => return fault(e),
            }
        }
        let mut wire = task_wire(id, t);
        wire["resultType"] = json!("complete");
        Ok(wire)
    }

    /// `tasks/cancel`: a task that has not completed is cancelled, and stays so (T-9).
    fn task_cancel(&self, who: &Participant, id: &str) -> Called {
        let mut tasks = self.tasks.lock().unwrap();
        let Some(t) = tasks.get_mut(id).filter(|t| t.participant == who.name) else { return Err(Agora::unknown_task(id)) };
        t.asked = Instant::now();
        if t.ended.is_none() {
            t.ended = Some(Ended::Cancelled);
        }
        Ok(json!({"resultType": "complete"}))
    }

    /// The answer to a request of the revision before (T-14, FS-858): one that names no version
    /// of its own, as that revision's requests do. `initialize` is answered 2025-06-18, whatever
    /// version it asks for, as that revision has a server answer a version it does not speak;
    /// no session is opened, so the client has no id to send back. Every call is answered as
    /// the same call of the modern revision that declares no tasks is: a read that waits is held.
    async fn answer_older(&self, who: &Participant, method: &str, params: &Value) -> Called {
        match method {
            "initialize" => Ok(json!({
                "protocolVersion": OLDER,
                "capabilities": {"tools": {"listChanged": false}},
                "serverInfo": {"name": "agora", "version": env!("CARGO_PKG_VERSION")},
                "instructions": INSTRUCTIONS,
            })),
            "ping" => Ok(json!({})),
            "tools/list" => Ok(json!({"tools": tools()})),
            "tools/call" => {
                // Whatever it carries, it declares no tasks: that revision has none.
                let mut plain = params.clone();
                if let Some(meta) = plain.get_mut("_meta").and_then(Value::as_object_mut) {
                    meta.remove(META_CAPABILITIES);
                }
                self.call(who, &plain).await
            }
            other => Err(json!({"code": -32601, "message": format!("no method {other}")})),
        }
    }

    /// The answer to one request of the participant `who`: its result, or its JSON-RPC error.
    /// `header` is the request's `MCP-Protocol-Version`, which the revision before sends once
    /// its handshake is made.
    pub async fn answer_at(&self, who: &Participant, method: &str, params: &Value, header: Option<&str>) -> Called {
        match params["_meta"][META_VERSION].as_str() {
            Some(_) => self.answer(who, method, params).await,
            None if header.is_none_or(|h| h == OLDER) || method == "initialize" => self.answer_older(who, method, params).await,
            None => Err(json!({"code": UNSUPPORTED_VERSION, "message": "Unsupported protocol version", "data": {"supported": [MODERN, OLDER], "requested": header}})),
        }
    }

    /// The answer to one request of the modern revision.
    pub async fn answer(&self, who: &Participant, method: &str, params: &Value) -> Called {
        let version = params["_meta"][META_VERSION].as_str().unwrap_or_default();
        if version != MODERN {
            return Err(json!({"code": UNSUPPORTED_VERSION, "message": "Unsupported protocol version", "data": {"supported": [MODERN, OLDER], "requested": version}}));
        }
        match method {
            "server/discover" => Ok(json!({
                "resultType": "complete",
                "supportedVersions": [MODERN, OLDER],
                "capabilities": {"tools": {}, "extensions": {TASKS: {}}},
                "_meta": {META_SERVER: {"name": "agora", "version": env!("CARGO_PKG_VERSION")}},
                "instructions": INSTRUCTIONS,
                // A result a client may keep says for how long and for whom (FS-969): for no
                // time, and for this caller alone.
                "ttlMs": 0,
                "cacheScope": "private",
            })),
            "ping" => Ok(json!({"resultType": "complete"})),
            "tools/list" => Ok(json!({"resultType": "complete", "tools": tools(), "ttlMs": 0, "cacheScope": "private"})),
            "tools/call" => self.call(who, params).await,
            "tasks/get" => self.task_get(who, params["taskId"].as_str().unwrap_or_default()),
            "tasks/cancel" => self.task_cancel(who, params["taskId"].as_str().unwrap_or_default()),
            other => Err(json!({"code": -32601, "message": format!("no method {other}")})),
        }
    }
}

// --- HTTP

fn bearer(headers: &HeaderMap) -> Option<&str> {
    let value = headers.get(header::AUTHORIZATION)?.to_str().ok()?;
    let (scheme, token) = value.split_once(' ')?;
    scheme.eq_ignore_ascii_case("bearer").then(|| token.trim()).filter(|t| !t.is_empty())
}

fn json_response(status: StatusCode, body: Value) -> Response {
    (status, [(header::CONTENT_TYPE, "application/json")], body.to_string()).into_response()
}

async fn mcp(State(agora): State<Arc<Agora>>, headers: HeaderMap, body: Bytes) -> Response {
    // Who asks, before anything is read of what is asked (FS-815).
    let who = match bearer(&headers).map(|t| agora.store.participant_of(t)) {
        Some(Ok(Some(who))) => who,
        Some(Err(_)) => return json_response(StatusCode::INTERNAL_SERVER_ERROR, json!({"error": "the agora's state could not be read"})),
        _ => {
            let mut r = json_response(StatusCode::UNAUTHORIZED, json!({"error": "unauthorized: the request carries no token of a participant of this agora"}));
            r.headers_mut().insert(header::WWW_AUTHENTICATE, header::HeaderValue::from_static("Bearer"));
            return r;
        }
    };
    let message: Value = match serde_json::from_slice(&body) {
        Ok(m) => m,
        Err(e) => return json_response(StatusCode::BAD_REQUEST, json!({"jsonrpc": "2.0", "id": null, "error": {"code": -32700, "message": format!("the body is not JSON: {e}")}})),
    };
    let id = message.get("id").cloned().unwrap_or(Value::Null);
    let Some(method) = message["method"].as_str() else {
        return json_response(StatusCode::BAD_REQUEST, json!({"jsonrpc": "2.0", "id": id, "error": {"code": -32600, "message": "a request names its method"}}));
    };
    // A notification asks for no answer.
    if message.get("id").is_none() {
        return StatusCode::ACCEPTED.into_response();
    }
    let header = headers.get("MCP-Protocol-Version").and_then(|v| v.to_str().ok());
    match agora.answer_at(&who, method, &message["params"], header).await {
        Ok(result) => json_response(StatusCode::OK, json!({"jsonrpc": "2.0", "id": id, "result": result})),
        Err(error) => {
            let status = if error["code"] == -32603 { StatusCode::INTERNAL_SERVER_ERROR } else { StatusCode::BAD_REQUEST };
            json_response(status, json!({"jsonrpc": "2.0", "id": id, "error": error}))
        }
    }
}

async fn not_mcp() -> Response {
    json_response(StatusCode::METHOD_NOT_ALLOWED, json!({"error": "the agora answers POST at /mcp"}))
}

/// Serves `store` at `address` under `/mcp` until the process is told to stop.
pub async fn serve(address: &str, store: Store) -> Result<(), String> {
    let agora = Arc::new(Agora::new(store));
    let app = axum::Router::new()
        .route("/mcp", axum::routing::post(mcp).get(not_mcp).delete(not_mcp))
        .layer(axum::extract::DefaultBodyLimit::max(BODY_LIMIT))
        .with_state(agora);
    let listener = tokio::net::TcpListener::bind(address).await.map_err(|e| format!("{address}: {e}"))?;
    let bound = listener.local_addr().map(|a| a.to_string()).unwrap_or_else(|_| address.to_string());
    eprintln!("{} agora: serving at http://{bound}/mcp", now());
    // One line on standard output once it listens, with the address it took: whoever started it
    // reads there that it is up, and at which port when it asked for any (`:0`).
    {
        use std::io::Write;
        let mut out = std::io::stdout().lock();
        let _ = writeln!(out, "listening {bound}").and_then(|_| out.flush());
    }
    let stop = async {
        let mut term = tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate()).expect("a handler for SIGTERM");
        let mut int = tokio::signal::unix::signal(tokio::signal::unix::SignalKind::interrupt()).expect("a handler for SIGINT");
        tokio::select! { _ = term.recv() => {}, _ = int.recv() => {} }
    };
    tokio::select! {
        served = axum::serve(listener, app) => served.map_err(|e| e.to_string()),
        _ = stop => Ok(()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn modern(mut params: Value, tasks: bool) -> Value {
        params["_meta"][META_VERSION] = json!(MODERN);
        params["_meta"][META_CAPABILITIES] = if tasks { json!({"extensions": {TASKS: {}}}) } else { json!({}) };
        params
    }

    fn call(name: &str, arguments: Value, tasks: bool) -> Value {
        modern(json!({"name": name, "arguments": arguments}), tasks)
    }

    fn agora() -> (tempfile::TempDir, Agora, Participant, Participant) {
        let dir = tempfile::tempdir().unwrap();
        let store = Store::open(dir.path()).unwrap();
        let root = store.add_participant("root", true, true).unwrap();
        let ana = store.add_participant("ana", false, false).unwrap();
        let (root, ana) = (store.participant_of(&root).unwrap().unwrap(), store.participant_of(&ana).unwrap().unwrap());
        (dir, Agora::new(store), root, ana)
    }

    #[tokio::test]
    async fn it_keeps_the_rules_of_every_tool() {
        let (_dir, a, root, _) = agora();
        // T-1, T-2: a modern request with no handshake, and server/discover.
        let found = a.answer(&root, "server/discover", &modern(json!({}), true)).await.unwrap();
        assert_eq!(found["supportedVersions"], json!([MODERN, OLDER]));
        assert_eq!((found["ttlMs"].clone(), found["cacheScope"].clone()), (json!(0), json!("private")));
        // T-3: a version it does not speak.
        let e = a.answer(&root, "tools/list", &json!({"_meta": {META_VERSION: "1900-01-01"}})).await.unwrap_err();
        assert_eq!((e["code"].as_i64(), &e["data"]["supported"]), (Some(-32022), &json!([MODERN, OLDER])));
        // T-14: the revision before, opened with initialize, its tools listed and called so.
        let opened = a.answer_at(&root, "initialize", &json!({"protocolVersion": OLDER, "capabilities": {}}), None).await.unwrap();
        assert_eq!(opened["protocolVersion"], OLDER);
        let newer = a.answer_at(&root, "initialize", &json!({"protocolVersion": "2025-11-25"}), None).await.unwrap();
        assert_eq!(newer["protocolVersion"], OLDER, "a version it does not speak is answered one it does");
        let older = a.answer_at(&root, "tools/list", &json!({}), Some(OLDER)).await.unwrap();
        assert_eq!(older["tools"].as_array().unwrap().len(), 7);
        let made = a.answer_at(&root, "tools/call", &json!({"name": "create", "arguments": {"name": "older"}}), Some(OLDER)).await.unwrap();
        assert_eq!(made["isError"], false, "{made}");
        let e = a.answer_at(&root, "tools/list", &json!({}), Some("1900-01-01")).await.unwrap_err();
        assert_eq!(e["code"].as_i64(), Some(-32022));
        // T-4: every tool describes itself.
        let listed = a.answer(&root, "tools/list", &modern(json!({}), false)).await.unwrap();
        let names: Vec<&str> = listed["tools"].as_array().unwrap().iter().map(|t| t["name"].as_str().unwrap()).collect();
        assert_eq!(names, ["create", "join", "leave", "post", "messages", "members", "erase"]);
        for t in listed["tools"].as_array().unwrap() {
            assert!(!t["description"].as_str().unwrap().trim().is_empty());
            assert_eq!((&t["inputSchema"]["type"], &t["outputSchema"]["type"]), (&json!("object"), &json!("object")));
        }
        // T-5: a result says it is complete, and a refusal is a result.
        let made = a.answer(&root, "tools/call", &call("create", json!({"name": "c1"}), false)).await.unwrap();
        assert_eq!((made["resultType"].as_str(), made["structuredContent"]["exists"].as_bool()), (Some("complete"), Some(false)));
        let refused = a.answer(&root, "tools/call", &call("post", json!({"conversation": "c1", "text": "x"}), false)).await.unwrap();
        assert_eq!((refused["resultType"].as_str(), refused["isError"].as_bool()), (Some("complete"), Some(true)));
        assert!(refused["content"][0]["text"].as_str().unwrap().starts_with("not-joined"));
        assert_eq!(a.answer(&root, "nothing", &modern(json!({}), false)).await.unwrap_err()["code"], -32601);
    }

    #[tokio::test]
    async fn a_read_that_waits_is_a_task_for_a_client_that_declares_tasks() {
        let (_dir, a, root, ana) = agora();
        a.answer(&root, "tools/call", &call("create", json!({"name": "c1"}), false)).await.unwrap();
        for who in [&root, &ana] {
            a.answer(who, "tools/call", &call("join", json!({"conversation": "c1"}), false)).await.unwrap();
        }
        let mut read = call("messages", json!({"conversation": "c1", "after": 0, "wait": 2}), true);
        read["_meta"][KEY] = json!("k1");
        let task = a.answer(&ana, "tools/call", &read).await.unwrap();
        assert_eq!((task["resultType"].as_str(), task["status"].as_str()), (Some("task"), Some("working")));
        assert!(task.get("ttlMs").is_some_and(Value::is_null));
        let id = task["taskId"].as_str().unwrap().to_string();
        // T-8: the same key, the same task.
        assert_eq!(a.answer(&ana, "tools/call", &read).await.unwrap()["taskId"], json!(id));
        let get = modern(json!({"taskId": id}), true);
        assert_eq!(a.answer(&ana, "tasks/get", &get).await.unwrap()["status"], "working");
        // Another participant's task is none of this one's.
        assert_eq!(a.answer(&root, "tasks/get", &get).await.unwrap_err()["code"], -32602);
        let posted = a.answer(&root, "tools/call", &call("post", json!({"conversation": "c1", "text": "late", "as": "p1 n1"}), false)).await.unwrap();
        assert_eq!(posted["structuredContent"], json!({"seq": 1}));
        let got = a.answer(&ana, "tasks/get", &get).await.unwrap();
        assert_eq!(got["status"], "completed");
        let m = &got["result"]["structuredContent"]["messages"][0];
        assert_eq!((m["seq"].as_u64(), m["text"].as_str(), &m["from"]), (Some(1), Some("late"), &json!({"participant": "root", "as": "p1 n1"})));
        // T-9: a cancelled task stays cancelled; one that completed stays completed.
        let other = a.answer(&ana, "tools/call", &call("messages", json!({"conversation": "c1", "after": 1, "wait": 2}), true)).await.unwrap();
        let other = modern(json!({"taskId": other["taskId"]}), true);
        a.answer(&ana, "tasks/cancel", &other).await.unwrap();
        assert_eq!(a.answer(&ana, "tasks/get", &other).await.unwrap()["status"], "cancelled");
        a.answer(&ana, "tasks/cancel", &get).await.unwrap();
        assert_eq!(a.answer(&ana, "tasks/get", &get).await.unwrap()["status"], "completed");
    }

    #[tokio::test]
    async fn a_read_that_waits_is_held_for_a_client_that_declares_none() {
        let (_dir, a, root, ana) = agora();
        a.answer(&root, "tools/call", &call("create", json!({"name": "c1"}), false)).await.unwrap();
        for who in [&root, &ana] {
            a.answer(who, "tools/call", &call("join", json!({"conversation": "c1"}), false)).await.unwrap();
        }
        let a = Arc::new(a);
        // With nothing posted: answered with none once its second has passed, never a task (T-7).
        let began = Instant::now();
        let got = a.answer(&ana, "tools/call", &call("messages", json!({"conversation": "c1", "wait": 1}), false)).await.unwrap();
        assert_eq!((got["resultType"].as_str(), &got["structuredContent"]["messages"]), (Some("complete"), &json!([])));
        assert!(began.elapsed() >= Duration::from_millis(900));
        // With a post meanwhile: answered at the post.
        let (b, ana2) = (a.clone(), ana.clone());
        let held = tokio::spawn(async move { b.answer(&ana2, "tools/call", &call("messages", json!({"conversation": "c1", "wait": 30}), false)).await.unwrap() });
        tokio::time::sleep(Duration::from_millis(200)).await;
        a.answer(&root, "tools/call", &call("post", json!({"conversation": "c1", "text": "now"}), false)).await.unwrap();
        let got = tokio::time::timeout(Duration::from_secs(5), held).await.unwrap().unwrap();
        assert_eq!(got["structuredContent"]["messages"][0]["text"], "now");
        // An erased message is given with its number and no text.
        a.answer(&root, "tools/call", &call("erase", json!({"conversation": "c1", "seq": 1}), false)).await.unwrap();
        let got = a.answer(&ana, "tools/call", &call("messages", json!({"conversation": "c1"}), false)).await.unwrap();
        assert_eq!(got["structuredContent"]["messages"][0].get("text"), None);
        assert_eq!(got["structuredContent"]["messages"][0]["erased"], true);
    }
}
