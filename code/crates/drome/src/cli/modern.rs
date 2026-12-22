// SPDX-License-Identifier: Apache-2.0

//! `drome mcp` in MCP's revision 2026-07-28 (ARCHITECTURE.md, "MCP's revision, on both sides
//! (area 10.1)", "Reads that wait as tasks (area 10.6)"): a request whose `_meta` carries a
//! protocol version is modern, and is answered statelessly, with no `initialize` before it;
//! its results carry `resultType`. A legacy client, which opens with `initialize`, is served by
//! the code that served it before (FS-766 to FS-769).
//!
//! To a client that declares the extension `io.modelcontextprotocol/tasks` on its call, a read
//! that waits is answered with a task (FS-795 to FS-798): `messages` with `wait`, when the
//! conversation holds nothing newer, and `view` of a job's status with `wait: true`, when the
//! job has no outcome. The task lives in this process: its id is 32 random bytes in hex, it is
//! held in memory, and it ends with the process. Each `tasks/get` reads what the held read
//! would have answered: a task of `messages` completes once a message is there, with the
//! messages; one of `view` at the next change of a node's state, or when the job has an
//! outcome, with the view as it then is. No `notifications/tasks` are sent: a client asks.
use std::collections::HashMap;
use std::path::Path;

use serde_json::{Map, Value, json};

use crate::mcp::{META_CAPABILITIES, META_SERVER, META_VERSION, MODERN, PROTOCOL, TASKS, UNSUPPORTED_VERSION};

/// How often a client is asked to ask about a waiting task.
const POLL_MS: u64 = 2000;
/// The JSON-RPC error of a task this server did not make.
const UNKNOWN_TASK: i64 = -32602;

/// What a waiting task reads again at each `tasks/get`.
enum Waits {
    /// `messages`, its arguments without the wait.
    Messages(Map<String, Value>),
    /// A long direct call (11.5, FS-930), by its id, which is the task's.
    Call(String),
    /// `view` of a job's status, its arguments without the wait, and what the status was when
    /// the task was made: its nodes by state.
    View(Map<String, Value>, Value),
}

struct Task {
    waits: Waits,
    created: String,
    cancelled: bool,
    /// Its result, once it has completed.
    done: Option<Value>,
}

/// The tasks this `drome mcp` made, by id.
#[derive(Default)]
pub(super) struct Tasks(HashMap<String, Task>);

fn complete(mut result: Value) -> Value {
    if let Some(m) = result.as_object_mut() {
        m.insert("resultType".into(), json!("complete"));
    }
    result
}

/// A result a client may keep, completed, saying for how long and for whom (FS-967): for no time,
/// and for this caller alone, since what drome lists changes as tools are installed and deleted
/// and depends on the caller's projects.
fn cacheable(result: Value) -> Value {
    let mut result = complete(result);
    if let Some(m) = result.as_object_mut() {
        m.insert("ttlMs".into(), json!(0));
        m.insert("cacheScope".into(), json!("private"));
    }
    result
}

/// How long a `view` that waits, for a client that declares no tasks, is held at most (FS-970):
/// under the 60 seconds a client commonly gives a tool call.
pub(super) const HELD_SECONDS: u64 = 30;

/// How often a held `view` reads the job again.
const HELD_POLL: std::time::Duration = std::time::Duration::from_millis(200);

/// A job's `view` with `show` `status` and `wait: true`, called without a task (FS-970): the view
/// at once when the job has an outcome, else held until a node's state changes, the job has its
/// outcome or HELD_SECONDS pass, then the view as it is. The change is the one a task of FS-796
/// waits on. None for any other call.
pub(super) fn held_view(socket: &Path, params: &Value) -> Option<Value> {
    let name = params["name"].as_str()?;
    let args = params["arguments"].as_object()?;
    if job_view_waits(name, args) != Some(true) || args.get("show").and_then(Value::as_str) != Some("status") {
        return None;
    }
    let mut plain = args.clone();
    plain.remove("wait");
    let read = || super::call_tool(socket, &json!({"name": name, "arguments": plain}));
    let first = read();
    let Some(counts) = object_of(&first).filter(|doc| doc["outcome"].is_null()).map(|doc| doc["counts"].clone()) else {
        return Some(first);
    };
    let until = std::time::Instant::now() + std::time::Duration::from_secs(HELD_SECONDS);
    loop {
        std::thread::sleep(HELD_POLL.min(until.saturating_duration_since(std::time::Instant::now())));
        let now = read();
        let still = object_of(&now).is_some_and(|doc| doc["outcome"].is_null() && doc["counts"] == counts);
        if !still || std::time::Instant::now() >= until {
            return Some(now);
        }
    }
}

/// The JSON object a tool's result holds as its text, unless it is an error.
fn object_of(result: &Value) -> Option<Value> {
    if result["isError"] == true {
        return None;
    }
    serde_json::from_str::<Value>(result["content"][0]["text"].as_str()?).ok().filter(Value::is_object)
}

/// What every tool of drome's answers that answers a JSON object (FS-770): its shape, as a JSON
/// Schema of an object. `artifact` answers an artifact's bytes, and `detail` a call's lines:
/// they declare none.
pub(super) fn output_schema(tool: &str) -> Option<Value> {
    let object = |description: &str, properties: Value, required: &[&str]| Some(json!({"type": "object", "description": description, "properties": properties, "required": required}));
    let string = json!({"type": "string"});
    let list = |of: &str| json!({"type": "array", "description": of});
    match tool {
        "artifact" | "detail" => None,
        "build" => object(
            "drome's build.",
            json!({"version": string, "testSeams": {"type": "boolean"}, "areas": {"type": "array", "items": {"type": "string"}},
                   "agora": {"type": ["string", "null"], "description": "the version of the agora binary drome starts"}}),
            &["version", "testSeams", "areas"],
        ),
        "hosts" => object("drome's hosts.", json!({"hosts": {"type": "array", "items": {"type": "object"}}}), &["hosts"]),
        "view" => object(
            "A job, by its parts or one of them, or a schedule. With show all: state, status, result, report and log, each that part or drome's refusal of it. One part alone is that part: state holds job, name, state, outcome and nodes; status holds job, seq, at, outcome, counts, spend, open and refs; result holds state, artifact, failure, receipt and cancelled; report holds coverage, outcome, cost, time, waiting, questions and models; log holds records. A schedule holds its versions, its state and its firings. state is the part, an object, under all, and a string in a part and in a schedule; outcome is a string or null, and the report's an object.",
            json!({
                "state": {"type": ["object", "string"], "description": "under all, the part state; in a part or a schedule, the job's, the result's or the schedule's state"},
                "status": {"type": "object"}, "result": {"type": "object"}, "report": {"type": "object"}, "log": {"type": "object"},
                "job": string, "outcome": {"type": ["string", "null", "object"], "description": "a job's outcome, null before it has one; in a report, its checks"},
                "counts": {"type": "object"}, "spend": {"type": "object"},
                "open": list("the open questions"), "refs": list("the digests it references"), "records": list("the log's records"),
                "firings": list("a schedule's firings"),
            }),
            &[],
        ),
        "apply" => object("What each manifest came to.", json!({"objects": list("one entry for each manifest: its outcome and, refused, every reason")}), &[]),
        "objects" => object("The objects listed.", json!({"objects": list("one entry for each object: kind, name, project, version")}), &[]),
        "object" => object("One object as registered.", json!({"kind": string, "name": string, "project": string, "version": {"type": "integer"}, "spec": {"type": "object"}}), &[]),
        "approvals" => object("The approvals that stand, and with all those ended.", json!({"approvals": list("each approval")}), &[]),
        "views" => object(
            "What runs in a project.",
            json!({"views": list("the Schedules, by name, then the jobs, the last admitted first"), "truncated": {"type": "boolean"}}),
            &[],
        ),
        "delete" => object(
            "The object deleted.",
            json!({"kind": string, "name": string, "project": string, "version": {"type": ["integer", "null"]}, "at": string,
                   "agora": {"type": "object", "description": "for a Conversation: erased with the count of messages, or not-reached with its endpoint"}}),
            &[],
        ),
        "withdraw" => object(
            "The approval withdrawn.",
            json!({"kind": string, "name": string, "project": string, "version": {"type": "integer"}, "digest": string, "by": string, "at": string}),
            &[],
        ),
        "requests" => object("The requests offered.", json!({"requests": list("each request")}), &[]),
        "messages" => object(
            "A conversation's messages after the one named.",
            json!({"conversation": string, "labels": {"type": "object"}, "messages": list("each message, oldest first")}),
            &[],
        ),
        "join" | "leave" => object("Who has joined the conversation.", json!({"conversation": string, "joined": list("who has joined"), "changed": {"type": "boolean"}}), &[]),
        "skills" => object(
            "The client skills drome serves, each as its entry; or, given uri, that file: its uri, sha256, size and bytes, as text where they are UTF-8 and as base64 otherwise.",
            json!({"skills": list("each skill's entry"), "uri": string, "sha256": string, "size": {"type": "integer"}, "text": string, "base64": string}),
            &[],
        ),
        "calls" => object("The calls the caller may make, or those made.", json!({"calls": list("each call, or each direct call made")}), &[]),
        "call" => object(
            "A direct call: its answer, or as it reads by its id.",
            json!({"id": string, "tool": string, "version": {"type": "integer"}, "outcome": string, "result": {"type": "object"}, "labels": {"type": "object"}, "statusMessage": string}),
            &[],
        ),
        "install" => object(
            "What was installed.",
            json!({"tool": string, "project": string, "version": {"type": "integer"}, "calls": list("each call: name, class and, for one that acts, riskClass"), "skills": list("each skill read with it, by name")}),
            &[],
        ),
        "endpoint_models" => object("What the model server serves.", json!({"models": list("the model ids"), "body": {}}), &[]),
        "dataset_import" => object("The item imported.", json!({"digest": string, "dataset": string, "version": {"type": "integer"}, "item": {"type": "integer"}}), &[]),
        _ => Some(json!({"type": "object", "description": "drome's answer to the operation, or its refusal: error and reasons."})),
    }
}

/// A result with the object its text holds as `structuredContent`, for a tool that says its
/// shape (FS-770): the same to a legacy client, whose revision has both fields.
pub(super) fn structured(tool: &str, mut result: Value) -> Value {
    if output_schema(tool).is_some() {
        if let Some(doc) = object_of(&result) {
            result["structuredContent"] = doc;
        }
    }
    result
}

/// A job's `view` given `wait` as true or false, never as a number of seconds: the wait of
/// FS-796, which a call that makes no task is answered without (FS-798).
fn job_view_waits(name: &str, args: &Map<String, Value>) -> Option<bool> {
    (name == "view" && args.get("job").is_some_and(|j| !j.is_null())).then(|| args.get("wait").and_then(Value::as_bool)).flatten()
}

/// The arguments of a call as the tools take them: a job's `view` without its boolean `wait`.
pub(super) fn plain_arguments(params: &Value) -> Value {
    let mut params = params.clone();
    let name = params["name"].as_str().unwrap_or_default().to_string();
    if let Some(args) = params["arguments"].as_object_mut() {
        if job_view_waits(&name, args).is_some() {
            args.remove("wait");
        }
    }
    params
}

fn now() -> String {
    crate::db::now()
}

impl Tasks {
    fn wire(id: &str, t: &Task, status: &str, message: &str) -> Value {
        json!({
            "taskId": id,
            "status": status,
            "statusMessage": message,
            "createdAt": t.created,
            "lastUpdatedAt": now(),
            "ttlMs": null,
            "pollIntervalMs": POLL_MS,
        })
    }

    fn make(&mut self, waits: Waits, message: &str) -> Value {
        let id: String = (0..32).map(|_| format!("{:02x}", rand::random::<u8>())).collect();
        let t = Task { waits, created: now(), cancelled: false, done: None };
        let mut wire = Tasks::wire(&id, &t, "working", message);
        wire["resultType"] = json!("task");
        self.0.insert(id, t);
        wire
    }

    /// `tools/call` of a modern client: a task for a read that waits, where the client declared
    /// tasks on this call and there is nothing to tell yet; otherwise the tool's result.
    fn call(&mut self, socket: &Path, params: &Value) -> Value {
        let name = params["name"].as_str().unwrap_or_default();
        let args = params["arguments"].as_object().cloned().unwrap_or_default();
        let declares = params["_meta"][META_CAPABILITIES]["extensions"].get(TASKS).is_some();
        let asked = |args: &Map<String, Value>| super::call_tool(socket, &json!({"name": name, "arguments": args}));
        if declares && name == "messages" && args.get("wait").is_some_and(|w| !w.is_null()) {
            let mut plain = args.clone();
            plain.remove("wait");
            let read = asked(&plain);
            return match object_of(&read).filter(|doc| doc["messages"].as_array().is_some_and(Vec::is_empty)) {
                Some(_) => self.make(Waits::Messages(plain), "waiting for a message"),
                None => complete(read),
            };
        }
        if declares && job_view_waits(name, &args) == Some(true) && args.get("show").and_then(Value::as_str) == Some("status") {
            let mut plain = args.clone();
            plain.remove("wait");
            let read = asked(&plain);
            return match object_of(&read).filter(|doc| doc["outcome"].is_null()) {
                Some(doc) => self.make(Waits::View(plain, doc["counts"].clone()), "waiting for a node's state to change"),
                None => complete(read),
            };
        }
        // A long direct call, for a client that declares tasks: a task of drome's, its id the
        // direct call's (11.5, FS-930).
        if name == "call" && args.get("id").is_none_or(Value::is_null) {
            let made = super::call_tool(socket, params);
            return match object_of(&made).filter(|doc| doc["outcome"] == "working" && declares) {
                Some(doc) => {
                    let id = doc["id"].as_str().unwrap_or_default().to_string();
                    let message = doc["statusMessage"].as_str().unwrap_or("working").to_string();
                    let t = Task { waits: Waits::Call(id.clone()), created: now(), cancelled: false, done: None };
                    let mut wire = Tasks::wire(&id, &t, "working", &message);
                    wire["resultType"] = json!("task");
                    self.0.insert(id, t);
                    wire
                }
                None => complete(made),
            };
        }
        complete(super::call_tool(socket, params))
    }

    /// `tasks/get`: the task as it is now, with its result once it has completed.
    fn get(&mut self, socket: &Path, id: &str) -> Result<Value, Value> {
        let Some(t) = self.0.get_mut(id) else {
            return Err(json!({"code": UNKNOWN_TASK, "message": format!("no task {id}: a task lives in the drome mcp that made it")}));
        };
        if t.cancelled {
            return Ok(complete(Tasks::wire(id, t, "cancelled", "cancelled")));
        }
        // A direct call's task is the call as drome reads it by its id (FS-930).
        if let Waits::Call(call) = &t.waits {
            if t.done.is_none() {
                let read = super::call_tool(socket, &json!({"name": "call", "arguments": {"id": call}}));
                let doc = object_of(&read).unwrap_or(Value::Null);
                match doc["outcome"].as_str().unwrap_or("working") {
                    "working" => {
                        let message = doc["statusMessage"].as_str().unwrap_or("working").to_string();
                        return Ok(complete(Tasks::wire(id, t, "working", &message)));
                    }
                    "cancelled" => {
                        t.cancelled = true;
                        return Ok(complete(Tasks::wire(id, t, "cancelled", "cancelled")));
                    }
                    _ => t.done = Some(complete(read)),
                }
            }
            let mut wire = Tasks::wire(id, t, "completed", "done");
            wire["result"] = t.done.clone().unwrap_or(Value::Null);
            return Ok(complete(wire));
        }
        if t.done.is_none() {
            let (name, args) = match &t.waits {
                Waits::Messages(args) => ("messages", args),
                Waits::View(args, _) => ("view", args),
                Waits::Call(_) => unreachable!("answered above"),
            };
            let read = super::call_tool(socket, &json!({"name": name, "arguments": args}));
            let still = match (&t.waits, object_of(&read)) {
                (Waits::Call(_), _) => false,
                (Waits::Messages(_), Some(doc)) => doc["messages"].as_array().is_some_and(Vec::is_empty),
                (Waits::View(_, counts), Some(doc)) => doc["outcome"].is_null() && doc["counts"] == *counts,
                // A read drome refuses is what there is to tell.
                (_, None) => false,
            };
            if !still {
                t.done = Some(complete(read));
            }
        }
        Ok(complete(match &t.done {
            Some(result) => {
                let mut wire = Tasks::wire(id, t, "completed", "done");
                wire["result"] = result.clone();
                wire
            }
            None => Tasks::wire(id, t, "working", "waiting"),
        }))
    }

    /// `tasks/cancel`: acknowledged; a task that has not completed is cancelled, a direct call's
    /// by its id, which cancels the tool's (FS-930).
    fn cancel(&mut self, socket: &Path, id: &str) -> Result<Value, Value> {
        let Some(t) = self.0.get_mut(id) else {
            return Err(json!({"code": UNKNOWN_TASK, "message": format!("no task {id}: a task lives in the drome mcp that made it")}));
        };
        if t.done.is_none() {
            if let Waits::Call(call) = &t.waits {
                let _ = super::call_tool(socket, &json!({"name": "call", "arguments": {"id": call, "cancel": true}}));
            }
            t.cancelled = true;
        }
        Ok(json!({"resultType": "complete"}))
    }

    /// The answer to one modern request: its result, or its JSON-RPC error.
    pub(super) fn answer(&mut self, socket: &Path, method: &str, params: &Value) -> Result<Value, Value> {
        let version = params["_meta"][META_VERSION].as_str().unwrap_or_default();
        if version != MODERN {
            return Err(json!({
                "code": UNSUPPORTED_VERSION,
                "message": "Unsupported protocol version",
                "data": {"supported": [MODERN, PROTOCOL], "requested": version},
            }));
        }
        match method {
            "server/discover" => {
                let entries = super::skill_entries(socket);
                let uris: Vec<String> = entries["skills"].as_array().into_iter().flatten().filter_map(|e| e["uri"].as_str().map(String::from)).collect();
                Ok(cacheable(json!({
                    "supportedVersions": [MODERN, PROTOCOL],
                    "capabilities": {"tools": {}, "resources": {}, "extensions": {TASKS: {}}},
                    "_meta": {META_SERVER: {"name": "drome", "version": env!("CARGO_PKG_VERSION")}},
                    "instructions": super::instructions(&uris),
                })))
            }
            "ping" => Ok(json!({"resultType": "complete"})),
            "tools/list" => Ok(cacheable(json!({"tools": super::tools()}))),
            "tools/call" => Ok(self.call(socket, params)),
            "tasks/get" => self.get(socket, params["taskId"].as_str().unwrap_or_default()),
            "tasks/cancel" => self.cancel(socket, params["taskId"].as_str().unwrap_or_default()),
            "resources/list" => Ok(cacheable(super::resources(&super::skill_entries(socket)))),
            "resources/read" => super::read_resource(socket, params).map(cacheable),
            other => Err(json!({"code": -32601, "message": format!("no method {other}")})),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn none() -> &'static Path {
        Path::new("/nonexistent/drome.sock")
    }

    fn modern(params: Value) -> Value {
        let mut p = params;
        p["_meta"] = json!({META_VERSION: MODERN, META_CAPABILITIES: {}});
        p
    }

    #[test]
    fn a_modern_request_is_answered_with_no_handshake_and_says_its_result_is_complete() {
        let mut tasks = Tasks::default();
        let list = tasks.answer(none(), "tools/list", &modern(json!({}))).unwrap();
        assert_eq!(list["resultType"], "complete");
        assert_eq!(list["tools"], super::super::tools());
        let found = tasks.answer(none(), "server/discover", &modern(json!({}))).unwrap();
        assert_eq!(found["supportedVersions"], json!([MODERN, PROTOCOL]));
        assert!(found["capabilities"].get("tools").is_some() && found["capabilities"].get("resources").is_some());
        assert!(found["capabilities"]["extensions"].get(TASKS).is_some());
        assert_eq!(found["_meta"][META_SERVER]["name"], "drome");
        assert!(found["instructions"].as_str().unwrap().contains("skills"));
        // A tool's own refusal is a complete result, an error.
        let call = tasks.answer(none(), "tools/call", &modern(json!({"name": "view", "arguments": {}}))).unwrap();
        assert_eq!((call["resultType"].as_str(), call["isError"].as_bool()), (Some("complete"), Some(true)));
        assert_eq!(tasks.answer(none(), "nothing", &modern(json!({}))).unwrap_err()["code"], -32601);
    }

    #[test]
    fn a_version_drome_does_not_speak_is_refused_naming_those_it_does() {
        let mut tasks = Tasks::default();
        let e = tasks.answer(none(), "tools/list", &json!({"_meta": {META_VERSION: "2027-01-01"}})).unwrap_err();
        assert_eq!(e["code"], -32022);
        assert_eq!(e["data"], json!({"supported": [MODERN, PROTOCOL], "requested": "2027-01-01"}));
    }

    #[test]
    fn every_tool_that_answers_an_object_says_its_shape() {
        for t in super::super::tools().as_array().unwrap() {
            let name = t["name"].as_str().unwrap();
            match name {
                "artifact" | "detail" => assert!(t.get("outputSchema").is_none(), "{name}"),
                _ => {
                    assert_eq!(t["outputSchema"]["type"], "object", "{name}");
                    assert!(jsonschema::meta::is_valid(&t["outputSchema"]), "{name}");
                }
            }
        }
        let text = json!({"version": "0.1.0", "testSeams": false, "areas": ["1.1"]});
        let result = json!({"content": [{"type": "text", "text": text.to_string()}], "isError": false});
        let got = structured("build", result.clone());
        assert_eq!(got["structuredContent"], text);
        assert!(jsonschema::validator_for(&output_schema("build").unwrap()).unwrap().is_valid(&got["structuredContent"]));
        // An error, text that is no object, and a tool that says no shape carry none.
        assert!(structured("artifact", result).get("structuredContent").is_none());
        let error = json!({"content": [{"type": "text", "text": "{}"}], "isError": true});
        assert!(structured("build", error).get("structuredContent").is_none());
        let plain = json!({"content": [{"type": "text", "text": "no tool x"}], "isError": false});
        assert!(structured("build", plain).get("structuredContent").is_none());
    }

    #[test]
    fn a_task_this_server_did_not_make_is_unknown_and_one_cancelled_stays_so() {
        let mut tasks = Tasks::default();
        assert_eq!(tasks.get(none(), "nope").unwrap_err()["code"], -32602);
        assert_eq!(tasks.cancel(none(), "nope").unwrap_err()["code"], -32602);
        let made = tasks.make(Waits::Messages(Map::new()), "waiting for a message");
        assert_eq!((made["resultType"].as_str(), made["status"].as_str()), (Some("task"), Some("working")));
        assert!(made["ttlMs"].is_null() && made.get("ttlMs").is_some());
        assert_eq!(made["pollIntervalMs"], 2000);
        let id = made["taskId"].as_str().unwrap().to_string();
        assert_eq!(id.len(), 64);
        assert_eq!(tasks.cancel(none(), &id).unwrap(), json!({"resultType": "complete"}));
        let got = tasks.get(none(), &id).unwrap();
        assert_eq!((got["status"].as_str(), got["resultType"].as_str()), (Some("cancelled"), Some("complete")));
    }

    #[test]
    fn a_jobs_view_takes_wait_as_true_or_false_and_is_answered_without_it() {
        let p = plain_arguments(&json!({"name": "view", "arguments": {"job": "j1", "show": "status", "wait": true}}));
        assert_eq!(p["arguments"], json!({"job": "j1", "show": "status"}));
        // A schedule's wait is its seconds, and a job's wait in seconds is refused as before.
        let s = json!({"name": "view", "arguments": {"schedule": "s1", "wait": 60}});
        assert_eq!(plain_arguments(&s), s);
        let j = json!({"name": "view", "arguments": {"job": "j1", "wait": 5}});
        assert_eq!(plain_arguments(&j), j);
    }
}
