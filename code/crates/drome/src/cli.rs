// SPDX-License-Identifier: Apache-2.0

//! The CLI and the MCP server (ARCHITECTURE.md, "The CLI and the MCP server"): two more
//! subcommands of the one `drome` binary, each a client of the API socket that holds no rule of
//! its own (FS-244). They speak to the socket as the Unix user that runs them, so a caller's
//! identity is its peer credentials on every surface, and nothing new listens on a network
//! (FS-379).
//!
//! `drome [--socket <path>] <command>`: the commands of `USAGE` print the API's answer on standard
//! output, a refusal included; `skill get <name>` writes a tar of the skill's files, and a refusal
//! on standard error. Exit status: 0 for a success (for `apply`, every object admitted or
//! registered; for `requests`, whether or not an entry came, so that a background check can loop on
//! it), 1 when drome refused, 2 for a usage error, 3 when the socket is not reached. `drome
//! [--socket <path>] mcp` serves MCP over standard input and output, one tool per operation, each
//! named as the client's methods are.
//!
//! Areas 5.11 and 5.12: a job or a schedule is read through one `view`, a job or a schedule is
//! cancelled through one `cancel`, and a schedule is fired, suspended, resumed and approved on
//! both surfaces. What `view`, `cancel` and `approve` may take is checked before drome is called
//! (`plan`): a refusal of the surface's own is `{"error", "reasons"}`, as the API's are, on
//! standard output with exit status 2 from the CLI, and in an `isError` result from the MCP
//! server.
//!
//! Each marks its requests with the surface it is, `Drome-Surface: cli` or `mcp` (9.3): drome
//! still knows the caller by its peer credentials, and the mark tells the owner's session, which
//! never joins a conversation by itself, from the owner.
//!
//! Area 5.19: a Dataset's items are added from a session with the MCP tool `dataset_import`, a
//! text of at most 1 MiB, and from drome's host with `drome dataset import <name> <file>...`,
//! which streams each file as one request; both send the API's import (ARCHITECTURE.md, "drome's
//! API, from area 5.19").
use std::io::{BufRead, Read, Write};
use std::os::unix::net::UnixStream;
use std::path::Path;
use std::process::ExitCode;

use serde_json::{Map, Value, json};

use crate::mcp::PROTOCOL;

mod modern;

/// One command a line, each as `drome <command>`, so that a command is found in it by its words
/// (5.10: a client skill names only commands this usage names).
pub const USAGE: &str = "usage: drome [--socket <path>] <command>, the command one of:
  drome apply <file>...
  drome view <job> [--show <part>] [--after <seq>] [--node <a,b>] [--attempt <a,b>] [--kind <k,l>] [--follow]
  drome view <name> --schedule [--after <firing>] [--wait <seconds>]
  drome cancel <job>
  drome cancel <name> --schedule
  drome artifact <digest> [--receipt | --labels]
  drome detail <job> <call>
  drome build
  drome hosts
  drome fire <name>
  drome suspend <job> [--deadline <seconds>]
  drome suspend <name> --schedule
  drome resume <job> [--deadline <seconds>]
  drome resume <name> --schedule
  drome requests [--after <seq>] [--wait <seconds>] [--as session|owner]
  drome response <job> <question> <response> [--note <text>] [--as owner|session]
  drome join <conversation> [--session]
  drome leave <conversation> [--session]
  drome post <conversation> <text>
  drome messages <conversation> [--after <seq>] [--wait <seconds>]
  drome approve <kind> <name> [<version>] [--project <p>]
  drome withdraw <kind> <name> [<version>] [--project <p>]
  drome approvals [--all]
  drome objects [--kind <k>] [--project <p>] [--all]
  drome object <kind> <name> [<version>] [--project <p>]
  drome views [--kind <k>] [--name <n>] [--schedule <s>] [--since <time>] [--limit <n>] [--all] [--project <p>]
  drome delete <kind> <name> [--project <p>]
  drome move <kind> <name> [--project <p>]
  drome skill get <name>
  drome install <endpoint> [--name <n>] [--project <p>] [--credential <secret>] [--outside] [--spec <file>]
  drome install --image <image> [--name <n>] [--project <p>] [--credential <secret>] [--outside] [--keep] [--state-mib <n>] [--spec <file>] -- <command>...
  drome calls [--project <p>] [--made]
  drome call <tool>.<call> [<file>] [--project <p>]
  drome call --id <id> [--cancel]
  drome endpoint-models <url> [--credential <secret>] [--project <p>]
  drome secret set <name> --stdin [--project <p>]
  drome dataset import <name> <folder>
  drome dataset import <name> <file>...
  drome tool spec
  drome tool check <endpoint> [--call <tool> <file>] [--artifact <argument>]
  drome tool check --image <image> [--namespace <namespace>] [--call <tool> <file>] [--artifact <argument>] -- <command>...
  drome mcp
or drome serve --state <dir> [options]";

/// What an API request is: its method, its path and its body.
struct Request {
    method: &'static str,
    path: String,
    body: Vec<u8>,
}

/// A reply: HTTP status and body.
struct Reply {
    status: u16,
    body: Vec<u8>,
}

/// An operation as a name and named arguments, which is how both surfaces say it.
fn operation(name: &str, args: &Map<String, Value>) -> Result<Request, String> {
    let text = |k: &str| -> Result<String, String> {
        match args.get(k) {
            Some(Value::String(s)) if !s.is_empty() => Ok(s.clone()),
            _ => Err(format!("{name} needs {k}")),
        }
    };
    let get = |path: String| Request { method: "GET", path, body: vec![] };
    Ok(match name {
        "apply" => Request { method: "POST", path: "/v0/apply".into(), body: text("manifests")?.into_bytes() },
        // An artifact's bytes, or with `receipt` the receipt of a delivered result (5.11, FS-479).
        // With `labels`, its labels by digest alone, the strictest of every record that stored the
        // bytes (fixes-13, FS-688).
        "artifact" => match (args.get("receipt"), args.get("labels")) {
            (_, Some(Value::Bool(true))) if matches!(args.get("receipt"), Some(Value::Bool(true))) => {
                return Err(format!("{name} takes receipt or labels, not both"));
            }
            (_, Some(Value::Bool(true))) => get(format!("/v0/artifacts/{}/labels", escape(&text("digest")?))),
            (_, Some(l)) if !matches!(l, Value::Null | Value::Bool(false)) => return Err(format!("{name}'s labels is true or false")),
            (None | Some(Value::Null) | Some(Value::Bool(false)), _) => get(format!("/v0/artifacts/{}", escape(&text("digest")?))),
            (Some(Value::Bool(true)), _) => get(format!("/v0/artifacts/{}/receipt", escape(&text("digest")?))),
            (Some(_), _) => return Err(format!("{name}'s receipt is true or false")),
        },
        "detail" => get(format!("/v0/jobs/{}/calls/{}/detail", escape(&text("job")?), escape(&text("call")?))),
        "build" => get("/v0/build".into()),
        // The owner's delete of an object of any registered kind, a Dataset among them (5.29,
        // FS-845): as the API's.
        "delete" => {
            let query = if given(args, "project").is_some() { format!("?project={}", escape(&text("project")?)) } else { String::new() };
            Request { method: "DELETE", path: format!("/v0/objects/{}/{}{query}", escape(&text("kind")?), escape(&text("name")?)), body: vec![] }
        }
        // The owner's move of an object to the project `default` (FS-985): the project it is in
        // goes in the query, as the other routes of `/v0/objects` take it.
        "move" => {
            let query = if given(args, "project").is_some() { format!("?project={}", escape(&text("project")?)) } else { String::new() };
            Request { method: "POST", path: format!("/v0/objects/{}/{}/move{query}", escape(&text("kind")?), escape(&text("name")?)), body: vec![] }
        }
        // What runs in a project, its Schedules and its jobs (5.28, FS-842, FS-843): only what
        // was given is sent.
        "views" => {
            let mut query = Vec::new();
            for k in ["kind", "name", "schedule", "since", "project"] {
                if given(args, k).is_some() {
                    query.push(format!("{k}={}", escape(&text(k)?)));
                }
            }
            if let Some(v) = given(args, "limit") {
                query.push(format!("limit={}", v.as_u64().ok_or_else(|| format!("{name}'s limit is a whole number"))?));
            }
            if all_of(name, args)? {
                query.push("all=true".into());
            }
            get(if query.is_empty() { "/v0/views".into() } else { format!("/v0/views?{}", query.join("&")) })
        }
        // What each host offers, its GPUs with their facts, and what is free (5.20, FS-596).
        "hosts" => get("/v0/hosts".into()),
        // A schedule's firing (5.12, FS-482): as the API's of the same name. Its suspension and
        // resumption take a job or a schedule (5.14), and are `suspend_plan`'s.
        "fire" => Request { method: "POST", path: format!("/v0/schedules/{}/{name}", escape(&text("schedule")?)), body: b"{}".to_vec() },
        // The inbox, drome's own channel, read with `requests`, and the response to one of its
        // entries, `inbox` and `answer` until area 4.8 (4.6, FS-522, FS-523). Each `as` is sent as
        // given: drome refuses one that is neither, `bad-as`, and takes its absence by the surface.
        "requests" => {
            let mut query = Vec::new();
            for k in ["after", "wait"] {
                match args.get(k) {
                    None | Some(Value::Null) => {}
                    Some(v) => query.push(format!("{k}={}", v.as_u64().ok_or_else(|| format!("{name}'s {k} is a whole number"))?)),
                }
            }
            if let Some(a) = given(args, "as") {
                query.push(format!("as={}", escape(&a.as_str().map(str::to_string).unwrap_or_else(|| a.to_string()))));
            }
            get(if query.is_empty() { "/v0/requests".into() } else { format!("/v0/requests?{}", query.join("&")) })
        }
        "response" => {
            let mut body = json!({"response": text("response")?});
            if let Some(note) = given(args, "note") {
                body["note"] = note.clone();
            }
            if let Some(a) = given(args, "as") {
                body["as"] = a.clone();
            }
            Request {
                method: "POST",
                path: format!("/v0/jobs/{}/questions/{}/response", escape(&text("job")?), escape(&text("question")?)),
                body: serde_json::to_vec(&body).unwrap(),
            }
        }
        // The owner's approval of an outside Tool or Model (5.9), or a person's of a schedule's
        // version (5.12), and the approvals of both. Only what was given is sent: the API supplies
        // the latest version and the caller's only project. `plan` refuses a Schedule's project.
        // `withdraw` is its opposite, with the same arguments (5.30, FS-853).
        "approve" | "withdraw" => {
            let kind = text("kind")?;
            let mut body = if kind == "Schedule" { json!({}) } else { json!({"kind": kind, "name": text("name")?}) };
            match args.get("version") {
                None | Some(Value::Null) => {}
                Some(v) => body["version"] = json!(v.as_u64().ok_or_else(|| format!("{name}'s version is a whole number"))?),
            }
            if kind == "Schedule" {
                return Ok(Request { method: "POST", path: format!("/v0/schedules/{}/{name}", escape(&text("name")?)), body: serde_json::to_vec(&body).unwrap() });
            }
            match args.get("project") {
                None | Some(Value::Null) => {}
                Some(_) => body["project"] = json!(text("project")?),
            }
            let path = if name == "withdraw" { "/v0/outside-approvals/withdraw" } else { "/v0/outside-approvals" };
            Request { method: "POST", path: path.into(), body: serde_json::to_vec(&body).unwrap() }
        }
        // The approvals that stand, and with `all` those ended too (FS-854).
        "approvals" => get(if all_of(name, args)? { "/v0/approvals?all=true".into() } else { "/v0/approvals".into() }),
        // What a project holds, and one object as registered (5.17, FS-515 to FS-517): only what
        // was given is sent, the API supplying the caller's only project and the newest version.
        "objects" => {
            let mut query = Vec::new();
            for k in ["kind", "project"] {
                if given(args, k).is_some() {
                    query.push(format!("{k}={}", escape(&text(k)?)));
                }
            }
            // With `all`, what was deleted too (5.28, FS-840).
            if all_of(name, args)? {
                query.push("all=true".into());
            }
            get(if query.is_empty() { "/v0/objects".into() } else { format!("/v0/objects?{}", query.join("&")) })
        }
        "object" => {
            let mut query = Vec::new();
            if let Some(v) = given(args, "version") {
                query.push(format!("version={}", v.as_u64().ok_or_else(|| format!("{name}'s version is a whole number"))?));
            }
            if given(args, "project").is_some() {
                query.push(format!("project={}", escape(&text("project")?)));
            }
            let query = if query.is_empty() { String::new() } else { format!("?{}", query.join("&")) };
            get(format!("/v0/objects/{}/{}{query}", escape(&text("kind")?), escape(&text("name")?)))
        }
        // A conversation, for the owner and their session (9.3): joining and leaving, posting, and
        // reading it, held with wait. `session` says whose join or leave it is; a post's `as`, when
        // given, whose post (9.4): the MCP server turns its tools' `as` into these (`by_as`).
        "join" | "leave" => {
            let session = args.get("session").and_then(Value::as_bool).unwrap_or(false);
            Request {
                method: "POST",
                path: format!("/v0/conversations/{}/{name}", escape(&text("conversation")?)),
                body: serde_json::to_vec(&json!({"session": session})).unwrap(),
            }
        }
        "post" => {
            let mut body = json!({"text": text("text")?});
            if let Some(a) = args.get("as").filter(|a| !a.is_null()) {
                body["as"] = a.clone();
            }
            Request {
                method: "POST",
                path: format!("/v0/conversations/{}/messages", escape(&text("conversation")?)),
                body: serde_json::to_vec(&body).unwrap(),
            }
        }
        "messages" => {
            let mut query = vec![format!("after={}", match args.get("after") {
                None | Some(Value::Null) => 0,
                Some(v) => v.as_u64().ok_or_else(|| format!("{name}'s after is a whole number"))?,
            })];
            match args.get("wait") {
                None | Some(Value::Null) => {}
                Some(v) => query.push(format!("wait={}", v.as_u64().ok_or_else(|| format!("{name}'s wait is a whole number"))?)),
            }
            get(format!("/v0/conversations/{}/messages?{}", escape(&text("conversation")?), query.join("&")))
        }
        // The client skills, and what an endpoint serves, asked from drome's host (5.10). Setting a
        // Secret is the CLI's alone, so that its value never passes through a session: it is no
        // operation here.
        "skills" => get("/v0/skills".into()),
        // An installation (11.3, FS-894): as the API takes it, every argument given passed on.
        "install" => Request { method: "POST", path: "/v0/install".into(), body: serde_json::to_vec(&Value::Object(args.clone())).unwrap() },
        // The calls the caller may make, or with made those made (11.5, FS-919, FS-924).
        "calls" => {
            let mut query = Vec::new();
            if given(args, "project").is_some() {
                query.push(format!("project={}", escape(&text("project")?)));
            }
            match args.get("made") {
                None | Some(Value::Null) | Some(Value::Bool(false)) => {}
                Some(Value::Bool(true)) => query.push("made=true".into()),
                Some(_) => return Err(format!("{name}'s made is true or false")),
            }
            get(if query.is_empty() { "/v0/calls".into() } else { format!("/v0/calls?{}", query.join("&")) })
        }
        // One direct call, or with id the read of one, cancelled with cancel (11.5, FS-921, FS-931).
        "call" => match given(args, "id") {
            Some(_) => {
                let path = format!("/v0/calls/{}", escape(&text("id")?));
                match args.get("cancel") {
                    Some(Value::Bool(true)) => Request { method: "DELETE", path, body: vec![] },
                    None | Some(Value::Null) | Some(Value::Bool(false)) => get(path),
                    Some(_) => return Err(format!("{name}'s cancel is true or false")),
                }
            }
            None => {
                let mut body = json!({"call": text("call")?});
                match args.get("arguments") {
                    None | Some(Value::Null) => body["arguments"] = json!({}),
                    Some(a @ Value::Object(_)) => body["arguments"] = a.clone(),
                    Some(_) => return Err(format!("{name}'s arguments are a JSON object")),
                }
                if given(args, "project").is_some() {
                    body["project"] = json!(text("project")?);
                }
                Request { method: "POST", path: "/v0/call".into(), body: serde_json::to_vec(&body).unwrap() }
            }
        },
        "endpoint_models" => {
            let mut body = json!({"url": text("url")?});
            for k in ["credential", "project"] {
                match args.get(k) {
                    None | Some(Value::Null) => {}
                    Some(_) => body[k] = json!(text(k)?),
                }
            }
            Request { method: "POST", path: "/v0/endpoint-models".into(), body: serde_json::to_vec(&body).unwrap() }
        }
        _ => return Err(format!("no operation {name}")),
    })
}

/// An operation's `all`: true or false, false when left out.
fn all_of(name: &str, args: &Map<String, Value>) -> Result<bool, String> {
    match args.get("all") {
        None | Some(Value::Null) | Some(Value::Bool(false)) => Ok(false),
        Some(Value::Bool(true)) => Ok(true),
        Some(_) => Err(format!("{name}'s all is true or false")),
    }
}

/// A job's parts, in the order `all` reads them, each with its request's path after the job's
/// (5.11, FS-476).
const PARTS: [(&str, &str); 5] = [("state", ""), ("status", "/status"), ("result", "/result"), ("report", "/report"), ("log", "/log")];

/// `drome install`'s operands as the API's arguments: an endpoint, or `--image <image>` and the
/// command after `--`; `--name`, `--project`, `--credential`, `--outside`, `--keep`, `--state-mib
/// <n>` and `--spec <file>`, the file's JSON or YAML object.
fn install_args(operands: &[String]) -> Option<Map<String, Value>> {
    let mut args = Map::new();
    let mut it = operands.iter();
    let set = |args: &mut Map<String, Value>, k: &str, v: Value| args.insert(k.into(), v).is_none();
    while let Some(a) = it.next() {
        let ok = match a.as_str() {
            "--image" => set(&mut args, "image", json!(it.next()?)),
            "--name" => set(&mut args, "name", json!(it.next()?)),
            "--project" => set(&mut args, "project", json!(it.next()?)),
            "--credential" => set(&mut args, "credential", json!(it.next()?)),
            "--outside" => set(&mut args, "outside", json!(true)),
            "--keep" => set(&mut args, "keep", json!(true)),
            "--state-mib" => set(&mut args, "stateMiB", json!(it.next()?.parse::<u64>().ok()?)),
            "--spec" => {
                let path = it.next()?;
                let text = match std::fs::read_to_string(path) {
                    Ok(t) => t,
                    Err(e) => {
                        eprintln!("drome: {path}: {e}");
                        return None;
                    }
                };
                let doc: serde_yaml::Value = serde_yaml::from_str(&text).ok()?;
                let doc: Value = serde_json::to_value(doc).ok()?;
                doc.is_object() && set(&mut args, "spec", doc)
            }
            "--" => {
                let command: Vec<Value> = it.by_ref().map(|c| json!(c)).collect();
                set(&mut args, "command", Value::Array(command))
            }
            flag if flag.starts_with("--") => false,
            _ => set(&mut args, "endpoint", json!(a)),
        };
        if !ok {
            return None;
        }
    }
    // An endpoint, or an image and its command.
    let image = args.contains_key("image");
    if image == args.contains_key("endpoint") || image != args.contains_key("command") {
        return None;
    }
    Some(args)
}

/// What an operation asks of drome, once the surface has checked it.
enum Plan {
    /// One request, its answer the operation's.
    One(Request),
    /// Every part of a job, one request each, in order: `all` (FS-476, FS-477).
    All { job: String, after: u64 },
    /// A job's status, pushed (FS-480): the CLI's alone.
    Follow(Request),
}

/// A refusal the surface makes itself, before drome is called, shaped as the API's.
fn own(error: &str, reason: impl Into<String>) -> Value {
    json!({"error": error, "reasons": [reason.into()]})
}

fn given<'a>(args: &'a Map<String, Value>, k: &str) -> Option<&'a Value> {
    args.get(k).filter(|v| !v.is_null())
}

/// A request of the job's `part`.
fn part_request(job: &str, part: &str, after: u64) -> Request {
    part_request_filtered(job, part, after, "")
}

/// `part_request`, the log's read with its filters as `&node=…` and so on (5.24, FS-707).
fn part_request_filtered(job: &str, part: &str, after: u64, filters: &str) -> Request {
    let tail = PARTS.iter().find(|(p, _)| *p == part).map(|(_, t)| *t).unwrap_or_default();
    let query = if part == "log" { format!("?after={after}{filters}") } else { String::new() };
    Request { method: "GET", path: format!("/v0/jobs/{}{tail}{query}", escape(job)), body: vec![] }
}

/// A `view`'s checks, in order (FS-478): `job-or-schedule`, `bad-show`, `bad-follow`, `bad-wait`;
/// then what it reads. An argument of the wrong type is `malformed`.
fn view_plan(args: &Map<String, Value>) -> Result<Plan, Value> {
    let (job, schedule, show) = (given(args, "job"), given(args, "schedule"), given(args, "show"));
    let follow = match given(args, "follow") {
        None | Some(Value::Bool(false)) => false,
        Some(Value::Bool(true)) => true,
        Some(other) => return Err(own("malformed", format!("view's follow is true or false, not {other}"))),
    };
    let wait = given(args, "wait");
    if job.is_some() == schedule.is_some() {
        return Err(own("job-or-schedule", "view names a job or a schedule, exactly one"));
    }
    if let (Some(_), Some(show)) = (schedule, show) {
        return Err(own("bad-show", format!("view of a schedule takes no show, and it was given {show}")));
    }
    let show = match show {
        None => "all",
        Some(Value::String(s)) if s == "all" || PARTS.iter().any(|(p, _)| p == s) => s.as_str(),
        Some(other) => return Err(own("bad-show", format!("show is all or one of state, status, result, report and log, not {other}"))),
    };
    if follow && schedule.is_some() {
        return Err(own("bad-follow", "follow is for a job's status, not a schedule"));
    }
    if follow && show != "status" {
        return Err(own("bad-follow", format!("follow is for show status, not {show}")));
    }
    if wait.is_some() && job.is_some() {
        return Err(own("bad-wait", "wait is for a schedule's next firing, not a job"));
    }
    let number = |k: &str| -> Result<Option<u64>, Value> {
        match given(args, k) {
            None => Ok(None),
            Some(v) => v.as_u64().map(Some).ok_or_else(|| own("malformed", format!("view's {k} is a whole number, not {v}"))),
        }
    };
    let (after, wait) = (number("after")?, number("wait")?);
    // The log's filters, each a comma-separated list (5.24, FS-707).
    let mut filters = String::new();
    for k in ["node", "attempt", "kind"] {
        match given(args, k) {
            None => {}
            Some(Value::String(s)) if !s.is_empty() => filters.push_str(&format!("&{k}={}", escape(s))),
            Some(other) => return Err(own("malformed", format!("view's {k} is a comma-separated list of names, not {other}"))),
        }
    }
    let name = |v: &Value, k: &str| -> Result<String, Value> {
        v.as_str().filter(|s| !s.is_empty()).map(String::from).ok_or_else(|| own("malformed", format!("view's {k} is a name, not {v}")))
    };
    if let Some(s) = schedule {
        let mut query = Vec::new();
        if let Some(a) = after {
            query.push(format!("after={a}"));
        }
        if let Some(w) = wait {
            query.push(format!("wait={w}"));
        }
        let query = if query.is_empty() { String::new() } else { format!("?{}", query.join("&")) };
        return Ok(Plan::One(Request { method: "GET", path: format!("/v0/schedules/{}{query}", escape(&name(s, "schedule")?)), body: vec![] }));
    }
    let job = name(job.expect("a job, there being no schedule"), "job")?;
    Ok(if follow {
        Plan::Follow(Request { method: "GET", path: format!("/v0/jobs/{}/status?follow=1", escape(&job)), body: vec![] })
    } else if show == "all" {
        Plan::All { job, after: after.unwrap_or(0) }
    } else {
        Plan::One(part_request_filtered(&job, show, after.unwrap_or(0), &filters))
    })
}

/// A `cancel` of a job or of a schedule, exactly one (FS-486).
fn cancel_plan(args: &Map<String, Value>) -> Result<Request, Value> {
    let (job, schedule) = (given(args, "job"), given(args, "schedule"));
    let (what, name) = match (job, schedule) {
        (Some(j), None) => ("jobs", j),
        (None, Some(s)) => ("schedules", s),
        _ => return Err(own("job-or-schedule", "cancel names a job or a schedule, exactly one")),
    };
    let name = name.as_str().filter(|s| !s.is_empty()).ok_or_else(|| own("malformed", format!("cancel's {} is a name, not {name}", if what == "jobs" { "job" } else { "schedule" })))?;
    Ok(Request { method: "POST", path: format!("/v0/{what}/{}/cancel", escape(name)), body: b"{}".to_vec() })
}

/// A `suspend` or a `resume` of a job or of a schedule, exactly one, with a new deadline for a
/// job (5.14, FS-498): `job-or-schedule`, then `bad-deadline` for a deadline with a schedule or one
/// that is not an integer of at least 1.
fn suspend_plan(op: &str, args: &Map<String, Value>) -> Result<Request, Value> {
    let (job, schedule, deadline) = (given(args, "job"), given(args, "schedule"), given(args, "deadlineSeconds"));
    let (what, name) = match (job, schedule) {
        (Some(j), None) => ("jobs", j),
        (None, Some(s)) => ("schedules", s),
        _ => return Err(own("job-or-schedule", format!("{op} names a job or a schedule, exactly one"))),
    };
    if deadline.is_some() && what == "schedules" {
        return Err(own("bad-deadline", format!("{op} of a schedule takes no deadline: a deadline is a job's")));
    }
    let deadline = match deadline {
        None => None,
        Some(v) => match v.as_u64() {
            Some(n) if n >= 1 => Some(n),
            _ => return Err(own("bad-deadline", format!("deadlineSeconds is an integer of at least 1, not {v}"))),
        },
    };
    let name = name.as_str().filter(|s| !s.is_empty()).ok_or_else(|| own("malformed", format!("{op}'s {} is a name, not {name}", if what == "jobs" { "job" } else { "schedule" })))?;
    let body = deadline.map_or_else(|| json!({}), |n| json!({"deadlineSeconds": n}));
    Ok(Request { method: "POST", path: format!("/v0/{what}/{}/{op}", escape(name)), body: serde_json::to_vec(&body).unwrap() })
}

/// An operation as both surfaces say it, checked: a refusal of the surface's own is a JSON object;
/// a plain string is an argument the operation lacks.
fn plan(name: &str, args: &Map<String, Value>) -> Result<Plan, Value> {
    match name {
        "view" => view_plan(args),
        "cancel" => cancel_plan(args).map(Plan::One),
        "suspend" | "resume" => suspend_plan(name, args).map(Plan::One),
        // A schedule's project is its own (5.12).
        "approve" | "withdraw" if given(args, "kind").and_then(Value::as_str) == Some("Schedule") && given(args, "project").is_some() => {
            Err(own("bad-project", format!("{name} of a Schedule takes no project: a schedule's project is its own")))
        }
        _ => operation(name, args).map(Plan::One).map_err(Value::String),
    }
}

/// The answer of a plan that is not followed: its body, and whether drome refused. `all` is
/// answered whatever its parts are: a part refused holds the refusal's body (FS-477).
fn answer(socket: &Path, plan: &Plan, surface: &str) -> std::io::Result<(Vec<u8>, bool)> {
    match plan {
        Plan::One(r) | Plan::Follow(r) => send(socket, r, surface).map(|reply| (refused(&reply), reply)).map(|(no, reply)| (reply.body, no)),
        Plan::All { job, after } => {
            let mut out = Map::new();
            for (part, _) in PARTS {
                let reply = send(socket, &part_request(job, part, *after), surface)?;
                let body = serde_json::from_slice(&reply.body).unwrap_or_else(|_| Value::String(String::from_utf8_lossy(&reply.body).into_owned()));
                out.insert(part.into(), body);
            }
            Ok((serde_json::to_vec(&Value::Object(out)).unwrap(), false))
        }
    }
}

fn escape(s: &str) -> String {
    s.bytes()
        .map(|b| if b.is_ascii_alphanumeric() || b"-._~".contains(&b) { (b as char).to_string() } else { format!("%{b:02X}") })
        .collect()
}

/// The surfaces that mark their requests (9.3).
const CLI: &str = "cli";
const MCP: &str = "mcp";

/// One HTTP/1.1 request over the socket, the connection closed after it, marked as coming from
/// `surface`.
fn send(socket: &Path, r: &Request, surface: &str) -> std::io::Result<Reply> {
    let mut s = UnixStream::connect(socket)?;
    let head = format!(
        "{} {} HTTP/1.1\r\nHost: drome\r\nConnection: close\r\nContent-Type: application/json\r\nDrome-Surface: {surface}\r\nContent-Length: {}\r\n\r\n",
        r.method,
        r.path,
        r.body.len()
    );
    s.write_all(head.as_bytes())?;
    s.write_all(&r.body)?;
    read_reply(s)
}

/// The size of each chunk a file is streamed in (5.19): what the CLI holds of it at a time.
const IMPORT_CHUNK: usize = 1 << 20;
/// How much of a file in a folder is read for a zero byte, which makes it binary (5.21, FS-622).
const BINARY_PREFIX: usize = 8192;

/// One file of an import: its item's path, where it lies, how it was named, and whether it is
/// skipped when binary (a file in a folder is; a file named on the command line never is).
struct Entry {
    path: String,
    file: std::path::PathBuf,
    shown: String,
    binary_skipped: bool,
}

/// What an import is given: its files, in the order they are sent, and what it skips.
struct Listing {
    entries: Vec<Entry>,
    skipped: Vec<Value>,
}

/// The files of `<folder>`, at any depth, links not followed, each path relative to it, in natural
/// order; a hidden path or a link skipped and listed (5.21, FS-621, FS-622).
fn folder_listing(folder: &Path, shown: &str) -> std::io::Result<Listing> {
    let mut found: Vec<(String, std::path::PathBuf)> = Vec::new();
    let mut skipped = Vec::new();
    let mut todo = vec![(folder.to_path_buf(), String::new())];
    while let Some((dir, rel)) = todo.pop() {
        for e in std::fs::read_dir(&dir)? {
            let e = e?;
            let name = e.file_name().to_string_lossy().into_owned();
            let path = if rel.is_empty() { name.clone() } else { format!("{rel}/{name}") };
            let kind = e.file_type()?;
            let hidden = path.split('/').any(|p| p.starts_with('.'));
            if kind.is_symlink() {
                skipped.push(json!({"path": path, "reason": if hidden { "hidden" } else { "link" }}));
            } else if kind.is_dir() {
                todo.push((e.path(), path));
            } else if !kind.is_file() {
                skipped.push(json!({"path": path, "reason": "not a file"}));
            } else if hidden {
                skipped.push(json!({"path": path, "reason": "hidden"}));
            } else {
                found.push((path, e.path()));
            }
        }
    }
    found.sort_by(|a, b| crate::datasets::natural(&a.0, &b.0));
    let shown = shown.trim_end_matches('/');
    let entries = found.into_iter().map(|(path, file)| Entry { shown: format!("{shown}/{path}"), path, file, binary_skipped: true }).collect();
    Ok(Listing { entries, skipped })
}

/// A named file's path, relative to the directory the command runs in (5.21, FS-626): None when it
/// lies outside it. Read from the words, never by following links.
fn named_path(cwd: &Path, given: &str) -> Option<String> {
    use std::path::Component;
    let mut parts: Vec<String> = Vec::new();
    let joined = if Path::new(given).is_absolute() { Path::new(given).to_path_buf() } else { cwd.join(given) };
    for c in joined.components() {
        match c {
            Component::RootDir | Component::Prefix(_) => parts.clear(),
            Component::CurDir => {}
            Component::ParentDir => {
                parts.pop()?;
            }
            Component::Normal(p) => parts.push(p.to_string_lossy().into_owned()),
        }
    }
    let base: Vec<String> = cwd
        .components()
        .filter_map(|c| match c {
            Component::Normal(p) => Some(p.to_string_lossy().into_owned()),
            _ => None,
        })
        .collect();
    if parts.len() <= base.len() || parts[..base.len()] != base[..] {
        return None;
    }
    Some(parts[base.len()..].join("/"))
}

/// An entry's head, `{"path", "size"}` and a newline (ARCHITECTURE.md, "drome's API, from area
/// 5.21").
fn entry_head(path: &str, size: u64) -> Vec<u8> {
    let mut h = serde_json::to_vec(&json!({"path": path, "size": size})).unwrap();
    h.push(b'\n');
    h
}

/// Why an import stopped before its body was whole.
enum Stopped {
    /// A file could not be read: its name as given, and why. Exit 2.
    File(String, std::io::Error),
    /// The socket: exit 3.
    Socket(std::io::Error),
}

/// One chunk of a chunked body; nothing for no bytes, which would end it.
fn write_chunk(s: &mut UnixStream, data: &[u8]) -> std::io::Result<()> {
    if data.is_empty() {
        return Ok(());
    }
    s.write_all(format!("{:x}\r\n", data.len()).as_bytes())?;
    s.write_all(data)?;
    s.write_all(b"\r\n")
}

/// The import of `listing` into `dataset` as one request (FS-623, FS-625): each file opened when
/// it is sent and closed before the next, its first 8 KiB read for a zero byte when a binary one is
/// skipped, then streamed as its entry in chunks of 1 MiB with chunked transfer encoding. A file
/// that cannot be read stops the body short, so that drome adds nothing (FS-624). A drome that
/// answers before the body is whole, a refusal, is still read.
fn send_import(socket: &Path, dataset: &str, listing: &mut Listing) -> Result<Reply, Stopped> {
    let mut s = UnixStream::connect(socket).map_err(Stopped::Socket)?;
    let head = format!(
        "POST /v0/datasets/{}/import HTTP/1.1\r\nHost: drome\r\nConnection: close\r\nContent-Type: application/octet-stream\r\nDrome-Surface: {CLI}\r\nTransfer-Encoding: chunked\r\n\r\n",
        escape(dataset)
    );
    let mut buf = vec![0u8; IMPORT_CHUNK];
    let mut binary = Vec::new();
    // Ok(()) once the body is whole, or once drome stopped reading it.
    let mut sent = || -> Result<(), Stopped> {
        if s.write_all(head.as_bytes()).is_err() {
            return Ok(());
        }
        for e in &listing.entries {
            let failed = |err: std::io::Error| Stopped::File(e.shown.clone(), err);
            let mut f = std::fs::File::open(&e.file).map_err(failed)?;
            let size = f.metadata().map_err(failed)?.len();
            let first = read_full(&mut f, &mut buf[..BINARY_PREFIX]).map_err(failed)?;
            if e.binary_skipped && buf[..first].contains(&0) {
                binary.push(json!({"path": e.path, "reason": "binary"}));
                continue;
            }
            let first = first.min(size as usize);
            let mut part = entry_head(&e.path, size);
            part.extend_from_slice(&buf[..first]);
            if write_chunk(&mut s, &part).is_err() {
                return Ok(());
            }
            let mut written = first as u64;
            while written < size {
                let want = ((size - written) as usize).min(IMPORT_CHUNK);
                let n = read_full(&mut f, &mut buf[..want]).map_err(failed)?;
                if n == 0 {
                    let short = std::io::Error::new(std::io::ErrorKind::UnexpectedEof, format!("it ended at {written} of the {size} bytes it held when opened"));
                    return Err(Stopped::File(e.shown.clone(), short));
                }
                if write_chunk(&mut s, &buf[..n]).is_err() {
                    return Ok(());
                }
                written += n as u64;
            }
        }
        let _ = s.write_all(b"0\r\n\r\n");
        Ok(())
    };
    let result = sent();
    drop(buf);
    listing.skipped.extend(binary);
    match result {
        // Cut short: drome reads an unfinished body as nothing.
        Err(e) => {
            let _ = s.shutdown(std::net::Shutdown::Both);
            Err(e)
        }
        Ok(()) => read_reply(s).map_err(Stopped::Socket),
    }
}

/// Reads into `buf` until it is full or the file ends: the bytes read.
fn read_full(file: &mut std::fs::File, buf: &mut [u8]) -> std::io::Result<usize> {
    let mut n = 0;
    while n < buf.len() {
        match file.read(&mut buf[n..]) {
            Ok(0) => break,
            Ok(k) => n += k,
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => {}
            Err(e) => return Err(e),
        }
    }
    Ok(n)
}

/// `drome dataset import <name> <folder>` or `<name> <file>...` (FS-593, FS-594, FS-621 to
/// FS-628): what it is given listed first, every file checked readable, one at a time, before any
/// is sent, exit 2 naming the first that is not, or a named file outside the current directory;
/// then one request, and the API's one answer printed with what was skipped, exit 0; a refusal
/// printed, exit 1; the socket not reached, exit 3.
fn dataset_import(socket: &Path, dataset: &str, args: &[String]) -> ExitCode {
    let stop = |what: &str, why: &str| {
        eprintln!("drome: {what}: {why}; nothing was imported into {dataset}");
        ExitCode::from(2)
    };
    let mut listing = match args {
        [one] if Path::new(one).is_dir() => match folder_listing(Path::new(one), one) {
            Ok(l) => l,
            Err(e) => return stop(one, &format!("the folder cannot be read: {e}")),
        },
        _ => {
            let cwd = match std::env::current_dir() {
                Ok(c) => c,
                Err(e) => return stop(".", &format!("the current directory cannot be read: {e}")),
            };
            let mut entries = Vec::new();
            for a in args {
                let Some(path) = named_path(&cwd, a) else {
                    return stop(a, "it lies outside the directory the command runs in, and an item's path is relative to it");
                };
                entries.push(Entry { path, file: Path::new(a).to_path_buf(), shown: a.clone(), binary_skipped: false });
            }
            Listing { entries, skipped: vec![] }
        }
    };
    // Every file readable before any is sent (FS-594), each opened and closed in turn (FS-625).
    for e in &listing.entries {
        let opened = std::fs::File::open(&e.file).and_then(|f| {
            if f.metadata()?.is_dir() { Err(std::io::Error::new(std::io::ErrorKind::InvalidInput, "it is a directory")) } else { Ok(()) }
        });
        if let Err(err) = opened {
            return stop(&e.shown, &format!("it cannot be read: {err}"));
        }
    }
    let reply = match send_import(socket, dataset, &mut listing) {
        Ok(r) => r,
        Err(Stopped::File(shown, err)) => return stop(&shown, &format!("it cannot be read: {err}")),
        Err(Stopped::Socket(e)) => {
            eprintln!("drome: the socket {} is not reached: {e}", socket.display());
            return ExitCode::from(3);
        }
    };
    if refused(&reply) {
        println!("{}", String::from_utf8_lossy(&reply.body).trim_end());
        return ExitCode::from(1);
    }
    let mut answer: Value = serde_json::from_slice(&reply.body).unwrap_or_else(|_| json!({"answer": String::from_utf8_lossy(&reply.body)}));
    answer["skipped"] = json!(listing.skipped);
    println!("{answer}");
    ExitCode::SUCCESS
}

/// The most text `dataset_import` adds as one item through the MCP server (FS-592): a larger item
/// is a file on drome's host, which the CLI streams.
const MCP_IMPORT_LIMIT: usize = 1 << 20;

/// The MCP tool `dataset_import` (FS-591, FS-592): `text`, as UTF-8, sent as the body of the API's
/// import into `dataset`, and the API's answer or refusal returned as the result's text. Above
/// 1 MiB, an error `too-large` naming the limit and the size, and nothing sent.
fn dataset_import_tool(socket: &Path, args: &Map<String, Value>) -> Value {
    let result = |text: String, error: bool| json!({"content": [{"type": "text", "text": text}], "isError": error});
    let (Some(dataset), Some(text)) = (args.get("dataset").and_then(Value::as_str).filter(|d| !d.is_empty()), args.get("text").and_then(Value::as_str)) else {
        return result(own("malformed", "dataset_import needs dataset, a Dataset's name, and text, a string").to_string(), true);
    };
    let bytes = text.as_bytes();
    if bytes.len() > MCP_IMPORT_LIMIT {
        return result(json!({"error": "too-large", "limit": MCP_IMPORT_LIMIT, "size": bytes.len()}).to_string(), true);
    }
    let r = Request { method: "POST", path: format!("/v0/datasets/{}/items", escape(dataset)), body: bytes.to_vec() };
    match send(socket, &r, MCP) {
        Ok(reply) => result(String::from_utf8_lossy(&reply.body).into_owned(), refused(&reply)),
        Err(e) => result(format!("the socket {} is not reached: {e}", socket.display()), true),
    }
}

/// The reply read from `s` to its end.
fn read_reply(mut s: UnixStream) -> std::io::Result<Reply> {
    let mut raw = Vec::new();
    s.read_to_end(&mut raw)?;
    let bad = || std::io::Error::new(std::io::ErrorKind::InvalidData, "drome's answer is not HTTP");
    let split = raw.windows(4).position(|w| w == b"\r\n\r\n").ok_or_else(bad)?;
    let head = String::from_utf8_lossy(&raw[..split]).to_string();
    let status = head.split_whitespace().nth(1).and_then(|c| c.parse().ok()).ok_or_else(bad)?;
    let body = raw[split + 4..].to_vec();
    let chunked = head.lines().any(|l| {
        let l = l.to_ascii_lowercase();
        l.starts_with("transfer-encoding:") && l.contains("chunked")
    });
    Ok(Reply { status, body: if chunked { unchunk(&body) } else { body } })
}

fn unchunk(mut data: &[u8]) -> Vec<u8> {
    let mut out = Vec::new();
    while let Some(i) = data.windows(2).position(|w| w == b"\r\n") {
        let size = std::str::from_utf8(&data[..i])
            .ok()
            .and_then(|h| usize::from_str_radix(h.split(';').next().unwrap_or("").trim(), 16).ok())
            .unwrap_or(0);
        if size == 0 || data.len() < i + 2 + size {
            break;
        }
        out.extend_from_slice(&data[i + 2..i + 2 + size]);
        data = data.get(i + 2 + size + 2..).unwrap_or_default();
    }
    out
}

/// Whether drome refused: a status outside 2xx, or an `apply` that refused an object.
fn refused(r: &Reply) -> bool {
    if !(200..300).contains(&r.status) {
        return true;
    }
    serde_json::from_slice::<Value>(&r.body)
        .ok()
        .and_then(|v| v["objects"].as_array().map(|os| os.iter().any(|o| o["outcome"] == "refused")))
        .unwrap_or(false)
}

/// `--all`, as the operations take it.
fn named_all() -> Map<String, Value> {
    Map::from_iter([("all".to_string(), json!(true))])
}

fn usage() -> ExitCode {
    eprintln!("{USAGE}");
    ExitCode::from(2)
}

/// The requests of a CLI command, or the usage error.
fn requests(command: &str, operands: &[String]) -> Option<Vec<Request>> {
    let named = |pairs: &[(&str, &String)]| -> Map<String, Value> { pairs.iter().map(|(k, v)| (k.to_string(), json!(v))).collect() };
    match (command, operands) {
        ("apply", files) if !files.is_empty() => {
            let mut out = Vec::new();
            for f in files {
                match std::fs::read(f) {
                    Ok(body) => out.push(Request { method: "POST", path: "/v0/apply".into(), body }),
                    Err(e) => {
                        eprintln!("drome: {f}: {e}");
                        return None;
                    }
                }
            }
            Some(out)
        }
        ("build" | "hosts", []) => operation(command, &Map::new()).ok().map(|r| vec![r]),
        ("approvals", []) => operation(command, &Map::new()).ok().map(|r| vec![r]),
        ("approvals", [all]) if all == "--all" => operation(command, &named_all()).ok().map(|r| vec![r]),
        ("objects" | "object" | "views" | "delete" | "move", operands) => {
            let mut args = Map::new();
            let mut positional = Vec::new();
            let mut it = operands.iter();
            while let Some(a) = it.next() {
                let key = match a.as_str() {
                    "--kind" if command == "objects" || command == "views" => "kind",
                    "--project" => "project",
                    "--name" if command == "views" => "name",
                    "--schedule" if command == "views" => "schedule",
                    "--since" if command == "views" => "since",
                    "--limit" if command == "views" => {
                        if args.insert("limit".into(), json!(it.next()?.parse::<u64>().ok()?)).is_some() {
                            return None;
                        }
                        continue;
                    }
                    "--all" if command == "objects" || command == "views" => {
                        if args.insert("all".into(), json!(true)).is_some() {
                            return None;
                        }
                        continue;
                    }
                    _ if !a.starts_with("--") => {
                        positional.push(a);
                        continue;
                    }
                    _ => return None,
                };
                if args.insert(key.into(), json!(it.next()?)).is_some() {
                    return None;
                }
            }
            match (command, positional.as_slice()) {
                ("objects" | "views", []) => {}
                ("delete" | "move", [kind, name]) => {
                    args.insert("kind".into(), json!(kind));
                    args.insert("name".into(), json!(name));
                }
                ("object", [kind, name, rest @ ..]) if rest.len() <= 1 => {
                    args.insert("kind".into(), json!(kind));
                    args.insert("name".into(), json!(name));
                    if let [version] = rest {
                        args.insert("version".into(), json!(version.parse::<u64>().ok()?));
                    }
                }
                _ => return None,
            }
            operation(command, &args).ok().map(|r| vec![r])
        }
        ("fire", [name]) => operation(command, &named(&[("schedule", name)])).ok().map(|r| vec![r]),
        ("detail", [job, call]) => operation(command, &named(&[("job", job), ("call", call)])).ok().map(|r| vec![r]),
        // `drome install <endpoint> | --image <image> [flags] -- <command>...` (11.3, FS-894, FS-906).
        ("install", operands) => install_args(operands).and_then(|args| operation("install", &args).ok()).map(|r| vec![r]),
        // `drome calls [--project <p>] [--made]` (11.5, FS-919, FS-924).
        ("calls", operands) => {
            let mut args = Map::new();
            let mut it = operands.iter();
            while let Some(a) = it.next() {
                let fresh = match a.as_str() {
                    "--project" => args.insert("project".into(), json!(it.next()?)).is_none(),
                    "--made" => args.insert("made".into(), json!(true)).is_none(),
                    _ => false,
                };
                if !fresh {
                    return None;
                }
            }
            operation("calls", &args).ok().map(|r| vec![r])
        }
        // `drome call <tool>.<call> [<file>] [--project <p>]`, `drome call --id <id> [--cancel]`.
        ("call", operands) => {
            let mut args = Map::new();
            let mut positional = Vec::new();
            let mut it = operands.iter();
            while let Some(a) = it.next() {
                let fresh = match a.as_str() {
                    "--project" => args.insert("project".into(), json!(it.next()?)).is_none(),
                    "--id" => args.insert("id".into(), json!(it.next()?)).is_none(),
                    "--cancel" => args.insert("cancel".into(), json!(true)).is_none(),
                    flag if flag.starts_with("--") => false,
                    _ => {
                        positional.push(a.clone());
                        true
                    }
                };
                if !fresh {
                    return None;
                }
            }
            match (args.contains_key("id"), positional.as_slice()) {
                (true, []) => {}
                (false, [reference]) if !args.contains_key("cancel") => {
                    args.insert("call".into(), json!(reference));
                }
                (false, [reference, file]) if !args.contains_key("cancel") => {
                    args.insert("call".into(), json!(reference));
                    let text = match std::fs::read_to_string(file) {
                        Ok(t) => t,
                        Err(e) => {
                            eprintln!("drome: {file}: {e}");
                            return None;
                        }
                    };
                    let doc: Value = serde_json::from_str(&text).ok().filter(Value::is_object)?;
                    args.insert("arguments".into(), doc);
                }
                _ => return None,
            }
            operation("call", &args).ok().map(|r| vec![r])
        }
        ("endpoint-models", operands) => {
            let mut args = Map::new();
            let mut it = operands.iter();
            while let Some(a) = it.next() {
                let key = match a.as_str() {
                    "--credential" => "credential",
                    "--project" => "project",
                    _ if !a.starts_with("--") && !args.contains_key("url") => "url",
                    _ => return None,
                };
                let value = if key == "url" { a } else { it.next()? };
                if args.insert(key.into(), json!(value)).is_some() {
                    return None;
                }
            }
            operation("endpoint_models", &args).ok().map(|r| vec![r])
        }
        ("secret", [set, rest @ ..]) if set == "set" => {
            let (name, project) = secret_operands(rest)?;
            let value = match read_value(&mut std::io::stdin()) {
                Ok(v) => v,
                Err(e) => {
                    eprintln!("drome: standard input: {e}");
                    return None;
                }
            };
            Some(vec![secret_request(name, &value, project)])
        }
        ("response", operands) => {
            let mut args = Map::new();
            let mut positional = Vec::new();
            let mut it = operands.iter();
            while let Some(a) = it.next() {
                let key = match a.as_str() {
                    "--note" => "note",
                    "--as" => "as",
                    _ => {
                        positional.push(a);
                        continue;
                    }
                };
                if args.insert(key.into(), json!(it.next()?)).is_some() {
                    return None;
                }
            }
            let [job, question, response] = positional.as_slice() else { return None };
            args.insert("job".into(), json!(job));
            args.insert("question".into(), json!(question));
            args.insert("response".into(), json!(response));
            operation(command, &args).ok().map(|r| vec![r])
        }
        ("join" | "leave", operands) => {
            let (mut conversation, mut session) = (None, false);
            for a in operands {
                match a.as_str() {
                    "--session" if !session => session = true,
                    _ if !a.starts_with("--") && conversation.is_none() => conversation = Some(a),
                    _ => return None,
                }
            }
            let args = Map::from_iter([("conversation".to_string(), json!(conversation?)), ("session".to_string(), json!(session))]);
            operation(command, &args).ok().map(|r| vec![r])
        }
        ("post", [conversation, text]) => operation(command, &named(&[("conversation", conversation), ("text", text)])).ok().map(|r| vec![r]),
        ("messages", operands) => {
            let mut args = Map::new();
            let mut it = operands.iter();
            while let Some(a) = it.next() {
                let key = match a.as_str() {
                    "--after" => "after",
                    "--wait" => "wait",
                    _ if !a.starts_with("--") && !args.contains_key("conversation") => {
                        args.insert("conversation".into(), json!(a));
                        continue;
                    }
                    _ => return None,
                };
                if args.insert(key.into(), json!(it.next()?.parse::<u64>().ok()?)).is_some() {
                    return None;
                }
            }
            if !args.contains_key("conversation") {
                return None;
            }
            operation(command, &args).ok().map(|r| vec![r])
        }
        ("requests", operands) => {
            let mut args = Map::new();
            let mut it = operands.iter();
            while let Some(a) = it.next() {
                let (key, value) = match a.as_str() {
                    "--after" => ("after", json!(it.next()?.parse::<u64>().ok()?)),
                    "--wait" => ("wait", json!(it.next()?.parse::<u64>().ok()?)),
                    "--as" => ("as", json!(it.next()?)),
                    _ => return None,
                };
                if args.insert(key.into(), value).is_some() {
                    return None;
                }
            }
            operation(command, &args).ok().map(|r| vec![r])
        }
        _ => None,
    }
}

/// The arguments of the commands `plan` checks, `view`, `cancel`, `suspend`, `resume`, `approve`
/// and `artifact`, as the MCP tools name them: None for another command; Some(None) for a usage
/// error.
fn checked_args(command: &str, operands: &[String]) -> Option<Option<Map<String, Value>>> {
    if !["view", "cancel", "suspend", "resume", "approve", "withdraw", "artifact"].contains(&command) {
        return None;
    }
    let mut args = Map::new();
    let mut positional = Vec::new();
    let mut it = operands.iter();
    // Each flag the command takes: its name among the arguments, and whether a value follows.
    let flags: &[(&str, &str, bool)] = match command {
        "view" => &[
            ("--show", "show", true),
            ("--after", "after", true),
            ("--wait", "wait", true),
            ("--follow", "follow", false),
            ("--schedule", "schedule", false),
            ("--node", "node", true),
            ("--attempt", "attempt", true),
            ("--kind", "kind", true),
        ],
        "cancel" => &[("--schedule", "schedule", false)],
        "suspend" | "resume" => &[("--schedule", "schedule", false), ("--deadline", "deadlineSeconds", true)],
        "approve" | "withdraw" => &[("--project", "project", true)],
        _ => &[("--receipt", "receipt", false), ("--labels", "labels", false)],
    };
    while let Some(a) = it.next() {
        if let Some((_, key, takes)) = flags.iter().find(|(f, _, _)| f == a) {
            let value = if *takes {
                let v = it.next()?;
                if ["after", "wait"].contains(key) {
                    json!(v.parse::<u64>().ok()?)
                } else if *key == "deadlineSeconds" {
                    // A deadline that is no whole number is `plan`'s to refuse, `bad-deadline`.
                    v.parse::<i64>().map_or_else(|_| json!(v), |n| json!(n))
                } else {
                    json!(v)
                }
            } else {
                json!(true)
            };
            if args.insert(key.to_string(), value).is_some() {
                return Some(None);
            }
        } else if a.starts_with("--") {
            return Some(None);
        } else {
            positional.push(a);
        }
    }
    let usage = Some(None);
    match command {
        // A name, a job's unless `--schedule` says it is a schedule's; none is `job-or-schedule`.
        "view" | "cancel" | "suspend" | "resume" => {
            let as_schedule = args.remove("schedule").is_some();
            match positional.as_slice() {
                [] => {}
                [name] => {
                    args.insert(if as_schedule { "schedule" } else { "job" }.into(), json!(name));
                }
                _ => return usage,
            }
        }
        "approve" | "withdraw" => match positional.as_slice() {
            [kind, name, rest @ ..] if rest.len() <= 1 => {
                args.insert("kind".into(), json!(kind));
                args.insert("name".into(), json!(name));
                if let [version] = rest {
                    args.insert("version".into(), json!(version.parse::<u64>().ok()?));
                }
            }
            _ => return usage,
        },
        _ => match positional.as_slice() {
            [digest] => {
                args.insert("digest".into(), json!(digest));
            }
            _ => return usage,
        },
    }
    Some(Some(args))
}

/// `secret set`'s operands after `set`: `<name> --stdin [--project <p>]`, in any order; `--stdin`
/// is required, as the value is taken from nowhere else.
fn secret_operands(operands: &[String]) -> Option<(&String, Option<&String>)> {
    let (mut name, mut project, mut stdin) = (None, None, false);
    let mut it = operands.iter();
    while let Some(a) = it.next() {
        match a.as_str() {
            "--stdin" if !stdin => stdin = true,
            "--project" if project.is_none() => project = Some(it.next()?),
            _ if !a.starts_with("--") && name.is_none() => name = Some(a),
            _ => return None,
        }
    }
    Some((name?, project)).filter(|_| stdin)
}

/// A Secret's value from `input`, read to its end, with one trailing `\n` or `\r\n` removed (FS-448).
fn read_value(input: &mut impl Read) -> std::io::Result<String> {
    let mut data = Vec::new();
    input.read_to_end(&mut data)?;
    if data.ends_with(b"\r\n") {
        data.truncate(data.len() - 2);
    } else if data.ends_with(b"\n") {
        data.truncate(data.len() - 1);
    }
    String::from_utf8(data).map_err(|_| std::io::Error::new(std::io::ErrorKind::InvalidData, "the value is not UTF-8"))
}

fn secret_request(name: &str, value: &str, project: Option<&String>) -> Request {
    let mut body = json!({"name": name, "value": value});
    if let Some(p) = project {
        body["project"] = json!(p);
    }
    Request { method: "POST", path: "/v0/secrets".into(), body: serde_json::to_vec(&body).unwrap() }
}

/// A client skill's file through the API: its path's segments escaped one by one.
fn skill_file_request(name: &str, path: &str) -> Request {
    let path = path.split('/').map(escape).collect::<Vec<_>>().join("/");
    Request { method: "GET", path: format!("/v0/skills/{}/{path}", escape(name)), body: vec![] }
}

/// The entry of the client skill `name` in `GET /v0/skills`'s answer.
fn entry_of<'a>(entries: &'a Value, name: &str) -> Option<&'a Value> {
    let uri = crate::skills::uri(name, "SKILL.md");
    entries["skills"].as_array()?.iter().find(|e| e["uri"] == uri.as_str())
}

/// A ustar archive of `files`, each `<name>/<path>`, mode 0644, owner 0 and time 0, so that the same
/// skill gives the same bytes.
fn skill_tar(name: &str, files: &[(String, Vec<u8>)]) -> std::io::Result<Vec<u8>> {
    let mut b = tar::Builder::new(Vec::new());
    for (path, data) in files {
        let mut h = tar::Header::new_ustar();
        h.set_path(format!("{name}/{path}"))?;
        h.set_entry_type(tar::EntryType::Regular);
        h.set_size(data.len() as u64);
        h.set_mode(0o644);
        h.set_mtime(0);
        h.set_uid(0);
        h.set_gid(0);
        h.set_cksum();
        b.append(&h, data.as_slice())?;
    }
    b.into_inner()
}

/// `drome skill get <name>` (5.10, FS-444): the skill's folder as a tar on standard output, every
/// file read through the API and checked against the entry's digest and size before anything is
/// written. A refusal, or a file that does not match, is written on standard error alone.
fn skill_get(socket: &Path, name: &str) -> ExitCode {
    let unreached = |e: std::io::Error| {
        eprintln!("drome: the socket {} is not reached: {e}", socket.display());
        ExitCode::from(3)
    };
    let refusal = |r: &Reply| {
        let _ = std::io::stderr().write_all(&r.body);
        eprintln!();
        ExitCode::from(1)
    };
    let get = |r: &Request| send(socket, r, CLI);
    let listed = match get(&operation("skills", &Map::new()).expect("skills is an operation")) {
        Ok(r) if refused(&r) => return refusal(&r),
        Ok(r) => r,
        Err(e) => return unreached(e),
    };
    let entries: Value = serde_json::from_slice(&listed.body).unwrap_or(Value::Null);
    let Some(entry) = entry_of(&entries, name) else {
        // The API's own refusal says why: the skill's SKILL.md, asked for, is `unknown-skill`.
        return match get(&skill_file_request(name, "SKILL.md")) {
            Ok(r) if refused(&r) => refusal(&r),
            Ok(_) => {
                eprintln!("drome: drome lists no client skill {name}");
                ExitCode::from(1)
            }
            Err(e) => unreached(e),
        };
    };
    let prefix = format!("skill://{name}/");
    let mut files = Vec::new();
    for r in entry["resources"].as_array().into_iter().flatten() {
        let Some(path) = r["uri"].as_str().and_then(|u| u.strip_prefix(&prefix)) else {
            eprintln!("drome: the entry of {name} lists {}, which is not under {prefix}", r["uri"]);
            return ExitCode::from(1);
        };
        let data = match get(&skill_file_request(name, path)) {
            Ok(reply) if refused(&reply) => return refusal(&reply),
            Ok(reply) => reply.body,
            Err(e) => return unreached(e),
        };
        let digest = format!("sha256:{}", crate::canon::sha256(&data));
        if r["digest"] != digest.as_str() || r["size"] != data.len() {
            eprintln!(
                "drome: {path} of {name} is {} bytes, {digest}, and its entry says {} bytes, {}: nothing is written",
                data.len(),
                r["size"],
                r["digest"]
            );
            return ExitCode::from(1);
        }
        files.push((path.to_string(), data));
    }
    match skill_tar(name, &files) {
        Ok(archive) => {
            let mut stdout = std::io::stdout();
            if stdout.write_all(&archive).and_then(|_| stdout.flush()).is_err() {
                return ExitCode::from(1);
            }
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("drome: the archive of {name}: {e}");
            ExitCode::from(1)
        }
    }
}

/// The CLI: `args` are what follows the program name, the first of them not `serve`.
pub fn run(args: &[String]) -> ExitCode {
    let mut socket = Path::new(crate::serve::DEFAULT_SOCKET).to_path_buf();
    let mut rest = args;
    while let [flag, path, tail @ ..] = rest {
        if flag != "--socket" {
            break;
        }
        socket = path.into();
        rest = tail;
    }
    let Some((command, operands)) = rest.split_first() else { return usage() };
    if command == "mcp" {
        return if operands.is_empty() { mcp(&socket) } else { usage() };
    }
    // The tool specification, and its check, which need no drome serving (10.7).
    if command == "tool" {
        return match operands {
            [spec] if spec == "spec" => crate::tool_check::spec(),
            [check, rest @ ..] if check == "check" => crate::tool_check::run(rest),
            _ => usage(),
        };
    }
    if command == "skill" {
        return match operands {
            [get, name] if get == "get" => skill_get(&socket, name),
            _ => usage(),
        };
    }
    if command == "dataset" {
        return match operands {
            [import, name, files @ ..] if import == "import" && !files.is_empty() => dataset_import(&socket, name, files),
            _ => usage(),
        };
    }
    if let Some(args) = checked_args(command, operands) {
        let Some(args) = args else { return usage() };
        let plan = match plan(command, &args) {
            Ok(p) => p,
            // The CLI's own refusal: the JSON on standard output, a usage error (FS-478).
            Err(refusal @ Value::Object(_)) => {
                println!("{refusal}");
                return ExitCode::from(2);
            }
            Err(_) => return usage(),
        };
        if let Plan::Follow(r) = &plan {
            return follow(&socket, r);
        }
        return match answer(&socket, &plan, CLI) {
            Ok((body, failed)) => print_answer(&body, failed),
            Err(e) => {
                eprintln!("drome: the socket {} is not reached: {e}", socket.display());
                ExitCode::from(3)
            }
        };
    }
    let Some(requests) = requests(command, operands) else { return usage() };
    let mut replies = Vec::new();
    for r in &requests {
        match send(&socket, r, CLI) {
            Ok(reply) => replies.push(reply),
            Err(e) => {
                eprintln!("drome: the socket {} is not reached: {e}", socket.display());
                return ExitCode::from(3);
            }
        }
    }
    let failed = replies.iter().any(refused);
    let out = if replies.len() == 1 {
        replies.remove(0).body
    } else {
        // Several files of an apply: one answer, the objects of each in order.
        let objects: Vec<Value> = replies
            .iter()
            .flat_map(|r| serde_json::from_slice::<Value>(&r.body).ok().and_then(|v| v["objects"].as_array().cloned()).unwrap_or_default())
            .collect();
        serde_json::to_vec(&json!({"objects": objects})).unwrap()
    };
    print_answer(&out, failed)
}

/// The answer on standard output, ended by a newline: exit status 1 when drome refused.
fn print_answer(out: &[u8], failed: bool) -> ExitCode {
    let mut stdout = std::io::stdout();
    let _ = stdout.write_all(out);
    if !out.ends_with(b"\n") {
        let _ = stdout.write_all(b"\n");
    }
    let _ = stdout.flush();
    ExitCode::from(u8::from(failed))
}

/// A subscription: the request sent, and each line of the answer printed as it arrives, until the
/// job has an outcome or the connection ends.
fn follow(socket: &Path, r: &Request) -> ExitCode {
    let unreached = |e: std::io::Error| {
        eprintln!("drome: the socket {} is not reached: {e}", socket.display());
        ExitCode::from(3)
    };
    let mut s = match UnixStream::connect(socket) {
        Ok(s) => s,
        Err(e) => return unreached(e),
    };
    let head = format!("{} {} HTTP/1.1\r\nHost: drome\r\nConnection: close\r\nDrome-Surface: {CLI}\r\nContent-Length: 0\r\n\r\n", r.method, r.path);
    let mut input = match s.try_clone() {
        Ok(c) => std::io::BufReader::new(c),
        Err(e) => return unreached(e),
    };
    if let Err(e) = s.write_all(head.as_bytes()) {
        return unreached(e);
    }
    let (mut line, mut status, mut chunked) = (String::new(), 0u16, false);
    loop {
        line.clear();
        if input.read_line(&mut line).unwrap_or(0) == 0 {
            eprintln!("drome: the answer is not HTTP");
            return ExitCode::from(3);
        }
        let l = line.trim_end().to_ascii_lowercase();
        if l.is_empty() {
            break;
        }
        if l.starts_with("http/") {
            status = l.split_whitespace().nth(1).and_then(|c| c.parse().ok()).unwrap_or(0);
        }
        chunked |= l.starts_with("transfer-encoding:") && l.contains("chunked");
    }
    let mut stdout = std::io::stdout();
    let mut pending = Vec::new();
    // A chunk is a piece of a line; a line is printed whole, empty ones not at all.
    let mut emit = |data: &[u8]| {
        pending.extend_from_slice(data);
        while let Some(i) = pending.iter().position(|b| *b == b'\n') {
            let text: Vec<u8> = pending.drain(..=i).collect();
            if text.len() > 1 {
                let _ = stdout.write_all(&text);
            }
        }
        let _ = stdout.flush();
    };
    if chunked {
        loop {
            line.clear();
            if input.read_line(&mut line).unwrap_or(0) == 0 {
                break;
            }
            let Ok(size) = usize::from_str_radix(line.trim().split(';').next().unwrap_or(""), 16) else { break };
            if size == 0 {
                break;
            }
            let mut data = vec![0u8; size + 2];
            if input.read_exact(&mut data).is_err() {
                break;
            }
            emit(&data[..size]);
        }
    } else {
        let mut rest = Vec::new();
        let _ = input.read_to_end(&mut rest);
        emit(&rest);
    }
    ExitCode::from(u8::from(!(200..300).contains(&status)))
}

// --- the MCP server

/// What the tools acting as the owner tell the session (9.4, FS-475): `as` `owner` carries the
/// owner's own word, given in chat, and a post as the owner only their own words.
const OWNER_WORD: &str = "Use as owner only when the owner has said so in chat.";
const OWNER_WORDS: &str = "With as owner, post only the owner's own words, unchanged.";
/// What `response` tells the session of a response as the owner (4.8, FS-528).
const OWNER_RESPONSE: &str = "With as owner, respond only with the owner's own words, unchanged.";

fn schema(props: &[(&str, &str)]) -> Value {
    let required: Vec<&str> = props.iter().filter(|(k, _)| !["after", "wait", "note", "version", "project", "credential", "as"].contains(k)).map(|(k, _)| *k).collect();
    schema_of(props, &required)
}

/// A tool's input schema, with what it requires named.
fn schema_of(props: &[(&str, &str)], required: &[&str]) -> Value {
    let properties: Map<String, Value> = props.iter().map(|(k, t)| (k.to_string(), json!({"type": t}))).collect();
    json!({"type": "object", "properties": properties, "required": required})
}

/// The tools `drome mcp` lists: each that answers a JSON object with its `outputSchema` (10.1,
/// FS-770); `view`'s `wait` also true or false, for a job's status, and what `view` and
/// `messages` answer a client that declares MCP's tasks (10.6, FS-795, FS-796).
fn tools() -> Value {
    let mut tools = listed_tools();
    for t in tools.as_array_mut().into_iter().flatten() {
        let name = t["name"].as_str().unwrap_or_default().to_string();
        if let Some(schema) = modern::output_schema(&name) {
            t["outputSchema"] = schema;
        }
        let more = match name.as_str() {
            "view" => {
                t["inputSchema"]["properties"]["wait"] = json!({"type": ["integer", "boolean"]});
                " A job's status with wait true is followed: to a client that declares MCP's tasks extension on the call, a job with no outcome yet is answered with a task that completes, with the status as it then is, at the next change of a node's state or when the job has an outcome; to any other client, at once."
            }
            "messages" => " To a client that declares MCP's tasks extension on the call, a read with wait that finds nothing new is answered with a task that completes, with the messages, when one is posted, however long that takes.",
            _ => "",
        };
        if !more.is_empty() {
            t["description"] = json!(format!("{}{more}", t["description"].as_str().unwrap_or_default()));
        }
    }
    tools
}

fn listed_tools() -> Value {
    json!([
        {"name": "apply", "description": "Submit one or several manifests, as YAML or JSON text; each is admitted or refused with every reason.",
         "inputSchema": schema(&[("manifests", "string")])},
        {"name": "view", "description": "Read a job, or a schedule: name exactly one. A job by show: all, the default, or one part: state, status (its nodes by state, its spend, its open questions and the digests it references; no content), result (what a finished job delivers), report, or log (its records after the sequence number after, 0 when left out, and with node, attempt and kind, each a comma-separated list, only those of those nodes, attempts and record kinds); all holds every part under its name, a part drome refuses holding that refusal. A schedule: its versions, its state, active, suspended or cancelled, and its firings, each with the job it admitted, only those numbered above after when it is given; with wait, seconds (at most 300), held until such a firing comes.",
         "inputSchema": schema_of(&[("job", "string"), ("schedule", "string"), ("show", "string"), ("after", "integer"), ("wait", "integer"), ("node", "string"), ("attempt", "string"), ("kind", "string")], &[])},
        {"name": "cancel", "description": "Cancel a job, or end a schedule for good: name exactly one. A cancelled schedule fires no more and refuses every operation after; a job it already admitted goes on, and is cancelled by naming it.",
         "inputSchema": schema_of(&[("job", "string"), ("schedule", "string")], &[])},
        {"name": "artifact", "description": "An artifact's bytes, by digest, its 64 hexadecimal characters alone or after sha256: as an answer names it: text as text, a JPEG, PNG, GIF or WebP picture as an image, and other bytes that are not text as a JSON object with sha256, size and base64; a picture or other bytes that are not text above 8 MiB are refused too-large, and are read with the command drome artifact. With receipt true, the receipt of a delivered result instead: what established it, and what was not checked; with labels true, the labels of the bytes by digest alone, the strictest of every record that stored them.",
         "inputSchema": schema_of(&[("digest", "string"), ("receipt", "boolean"), ("labels", "boolean")], &["digest"])},
        {"name": "detail", "description": "The execution detail of a call.", "inputSchema": schema(&[("job", "string"), ("call", "string")])},
        {"name": "build", "description": "drome's version, whether it holds the test seams, and the areas it has built.", "inputSchema": schema(&[])},
        {"name": "hosts", "description": "drome's hosts: each host's name, CPUs, memory (memoryMiB) and scratch space (diskMiB), and its GPUs, each with its kind, its facts (driver, kernel, vendor, device), its library folders and its backend, and what of them is free. It names what a host offers, not what runs there.",
         "inputSchema": schema(&[])},
        {"name": "fire", "description": "Fire a schedule's manual trigger now, as a person of its project: the firing it made, which passes every check a timed one does.",
         "inputSchema": schema(&[("schedule", "string")])},
        {"name": "suspend", "description": "Suspend a job, or a schedule: name exactly one. A suspended job starts no attempt until it is resumed; what runs finishes, its questions stay open, and its deadline runs on unless deadlineSeconds sets a new one, that many seconds from now. A suspended schedule fires no job: a firing due while it is suspended is skipped; it takes no deadline.",
         "inputSchema": schema_of(&[("job", "string"), ("schedule", "string"), ("deadlineSeconds", "integer")], &[])},
        {"name": "resume", "description": "Resume a suspended job, or a schedule: name exactly one. A resumed job starts what its suspension kept waiting, and deadlineSeconds sets a new deadline, that many seconds from now; a resumed schedule fires at its next due time, and takes no deadline.",
         "inputSchema": schema_of(&[("job", "string"), ("schedule", "string"), ("deadlineSeconds", "integer")], &[])},
        {"name": "requests", "description": "The requests: the entries of the open questions you may respond to, after a sequence number, oldest first, and whether any is pending; each names whom it is offered to, to (session, owner or person), what it needs, and expects, a JSON Schema its response must meet, or null. as session gives the requests offered to you, the owner's session; as owner, those offered to the owner or a person; left out, both. With wait, seconds (at most 300), held until one comes.",
         "inputSchema": schema(&[("after", "integer"), ("wait", "integer"), ("as", "string")])},
        {"name": "response", "description": format!("Respond to a question: an approval with allow (anything else denies), any other with text, meeting the request's expects when it has one; note is optional. As session, or as left out, you, the owner's session, respond, only to a request offered to the session, and your response is read as untrusted; as owner, the owner responds, to any question. {OWNER_WORD} {OWNER_RESPONSE}"),
         "inputSchema": schema(&[("job", "string"), ("question", "string"), ("response", "string"), ("note", "string"), ("as", "string")])},
        {"name": "join", "description": format!("Join a conversation: as session, or as left out, you, the owner's session, join it; as owner, the owner joins it. While joined, its members are told you are in it, and you may post to it. {OWNER_WORD}"),
         "inputSchema": schema(&[("conversation", "string"), ("as", "string")])},
        {"name": "leave", "description": format!("Leave a conversation: as session, or as left out, you, the owner's session, leave it; as owner, the owner leaves it. Whoever left stops being named to its members and may no longer post to it. {OWNER_WORD}"),
         "inputSchema": schema(&[("conversation", "string"), ("as", "string")])},
        {"name": "post", "description": format!("Post a message to a conversation: as session, or as left out, yours, signed [session]; as owner, the owner's, signed [owner]. Every member running receives it in its next request. Refused not-joined when whom it is posted as has not joined. {OWNER_WORD} {OWNER_WORDS}"),
         "inputSchema": schema(&[("conversation", "string"), ("text", "string"), ("as", "string")])},
        {"name": "messages", "description": "A conversation's messages after a sequence number, oldest first, each with its time and who posted it; with wait, seconds (at most 300), held until one comes.",
         "inputSchema": schema(&[("conversation", "string"), ("after", "integer"), ("wait", "integer")])},
        {"name": "approve", "description": "Record the owner's approval of a Tool or Model from outside the trust boundary, or of a Conversation whose agora is outside the owner's custody, for one project, bound to the version's digest, or of a schedule's version, which a schedule the scheduling agent declared needs before it fires: kind is Tool, Model, Conversation or Schedule; version, when left out, is the latest (for a Tool, Model or Conversation, the latest the project reads), and project, when left out, the caller's only one; a Schedule takes no project, its own being its project. Call it only on the owner's answer: ask the owner first, and the owner's consent to this call, at the client's permission prompt, is the approval. A Tool's, Model's or Conversation's is refused for anyone but the owner.",
         "inputSchema": schema(&[("kind", "string"), ("name", "string"), ("version", "integer"), ("project", "string")])},
        {"name": "withdraw", "description": "Take back the owner's approval of a Tool, Model or Conversation from outside the trust boundary for one project, or of a schedule's version: the opposite of approve, with the same arguments. It holds at once: a job that runs sends that Model no further request, calls that Tool no more and posts to and reads that Conversation no more, its node blocked with a question for the owner until it is approved again and answered retry; a new job that needs it is refused; a schedule whose version lost its approval fires no more until a version is approved. Only the owner may make it: anyone else is refused not-the-owner. Refused not-approved where no approval of that version stands. Answers the version, its digest, who withdrew it and when.",
         "inputSchema": schema(&[("kind", "string"), ("name", "string"), ("version", "integer"), ("project", "string")])},
        {"name": "approvals", "description": "The approvals that stand: of a Tool, Model or Conversation from outside the trust boundary, and of a schedule's version, each with its kind, name, version, digest, project, by whom and when, oldest first. With all true, those ended too, each with ended: when, by whom, and why, withdrawn or deleted.",
         "inputSchema": schema_of(&[("all", "boolean")], &[])},
        {"name": "objects", "description": "List the objects the caller's project can use: every object registered in the project, in shared and among drome's built-in Checks (project drome), one entry each, {kind, name, project, version}, at its newest version, ordered by kind, then name, then project. No entry holds a spec, so no Secret's value. kind, when given, keeps that kind alone; project, when left out, is the caller's only one. What the project received from another is listed too, as the kind Import, under the name its export declared.",
         "inputSchema": schema_of(&[("kind", "string"), ("project", "string"), ("all", "boolean")], &[])},
        {"name": "views", "description": "List what runs in the caller's project, which view reads: its Schedules, ordered by name, each {kind, name, project, version, state} with lastFiring where it has fired, then its jobs, the last admitted first, each {kind, id, name, project, version, state, admitted} with outcome where it has one and schedule, {name, firing}, where a schedule's firing admitted it. A job's id is what view takes. It lists what is live: with all true, a cancelled Schedule and a job that has its outcome too. kind keeps Job or Schedule alone; name the entries of that exact name; schedule the jobs that Schedule's firings admitted; since the jobs admitted at or after that time; limit is the most jobs answered, 100 when left out and 1000 at most, truncated saying that jobs were left out by it. project, when left out, is the caller's only one.",
         "inputSchema": schema_of(&[("kind", "string"), ("name", "string"), ("schedule", "string"), ("since", "string"), ("limit", "integer"), ("all", "boolean"), ("project", "string")], &[])},
        {"name": "delete", "description": "Delete an object of a registered kind: a Model, Tool, Check, Policy, Secret, Conversation, Role, Template, Dataset or Schedule. Its versions stay readable, marked deleted, its name is free, and no new job names it. What it held outside its record goes with it: a Secret's values, a Conversation's messages, erased at its agora where that is reached, the approvals that stand of it, a started Tool's kept state, and a Dataset's items' content unless another Dataset or a job's published output holds the same bytes. It cannot be undone, and only the owner may make it: anyone else is refused not-the-owner. Refused in-use while a job not finished, a Schedule not cancelled or, for a Policy, a Project names it; a Schedule is deleted once it is cancelled. A Job and an Import are refused not-deletable: a job that runs is stopped with cancel, and what a project received is kept. A Project is deleted, naming no project, once it holds nothing live: refused in-use, naming each, while it holds an object not deleted, a job not finished, or another Project accepts exports from it; default, shared and drome are refused built-in. A deleted Project's name stays taken, and what it left, its finished jobs and their results, is the owner's alone to read. Answers the object, its kind, its latest version and the time.",
         "inputSchema": schema_of(&[("kind", "string"), ("name", "string"), ("project", "string")], &["kind", "name"])},
        {"name": "move", "description": "Move an object out of the project named, or the caller's only one, and into the project default: a Model, Tool, Check, Policy, Role, Template, Dataset or Conversation. It then reads in default at each of its versions, numbered as before, with what it held: a Dataset's items, a Conversation's messages, a started Tool's state, and each approval of it that stood, now for default. Where it was, its versions stay readable, marked moved with where it went and when, and its name is free. Its spec is not rewritten: a Secret it names is then one of default. Only the owner may make it: anyone else is refused not-the-owner. Refused in-use while a job not finished, a Schedule not cancelled or, for a Policy, a Project names it; built-in for an object of the project drome; already-there for one of default; not-movable for a Secret, a Schedule, a Project, a Job and an Import; name-taken where default holds or has held an object of that kind and name. Answers the object, its kind, its latest version, from, to and the time.",
         "inputSchema": schema_of(&[("kind", "string"), ("name", "string"), ("project", "string")], &["kind", "name"])},
        {"name": "object", "description": "Read one object as registered: its kind, name, version, project and spec, the newest version unless version names one, read in project, then shared, when project is given. A Secret is read without its value. The kind Import reads what the project received under that name, in project or the caller's only one and never in shared: its digest, its reference, and under from the reference to the exporting project's record. Refused not-found for an object not registered.",
         "inputSchema": schema(&[("kind", "string"), ("name", "string"), ("version", "integer"), ("project", "string")])},
        {"name": "skills", "description": "The client skills drome serves for the sessions that drive it, each as its entry: the URI of its SKILL.md, its frontmatter, and each file's URI, SHA-256 digest and size. Each file is also a resource of this server. A skill an installed tool brought is listed to the members of its Tool's project, its entry naming the Tool and its version under tool. Given uri, a file's URI as an entry lists it, answers that file instead: its uri, sha256, size and its bytes, as text, or as base64 where they are not UTF-8; for a session that cannot read resources.",
         "inputSchema": schema_of(&[("uri", "string")], &[])},
        {"name": "calls", "description": "The calls of the installed tools the caller may make in project, the caller's only one when left out: each its reference, call, <tool>.<call>, the Tool's latest version, its class, for one that acts its riskClass, whether the Tool is outside the trust boundary, and the description and parameters a model is offered. A call the caller would be refused is not listed. With made true, the direct calls made in the project instead, the newest first, each with its id, caller, call, version, when it was made and ended, and its outcome: complete, error, cancelled, budget, or working.",
         "inputSchema": schema_of(&[("project", "string"), ("made", "boolean")], &[])},
        {"name": "call", "description": "Make one call of an installed tool, call naming it as <tool>.<call>, with arguments, a JSON object, empty when left out, in project, the caller's only one when left out. drome attaches the Tool's credential, records the call in the project, and carries artifacts both ways: an argument {\"artifact\": \"sha256:<hex>\", \"bytes\": n} names one of the store the caller may read, and one the result names is fetched into the store, read with artifact. Answers id, the Tool's version, outcome and the result, its text, structuredContent and isError, with labels, the labels a result of the Tool carries. A call that runs long is answered at once with its id and the outcome working, and is a task for a client that declares tasks; with id alone, it is read, and with cancel true cancelled. A call that acts is made at once: who may call is its hold. Refused unknown-call, not-a-server-tool, not-granted, not-approved, tool-changed or artifact-not-readable, the tool sent nothing.",
         "inputSchema": {"type": "object", "properties": {"call": {"type": "string"}, "arguments": {"type": "object"}, "project": {"type": "string"}, "id": {"type": "string"}, "cancel": {"type": "boolean"}}, "required": []}},
        {"name": "install", "description": "Install a tool, the owner's alone: name where its server is, endpoint (mcp://host:port/path), or image and command for a server drome starts; drome reads the tool's own manifest, drome://tool.yaml, and its skills from it and applies a Tool of its calls at once, as the next version of name, the template's own name when none is given. credential names a Secret of the project sent as Authorization: Bearer; outside marks a server anyone else runs, which the owner approves for each project; keep and stateMiB are a started server's; spec holds the server's part alone, such as timeoutSeconds, maxRunSeconds, source or resources, never a call's field. It grants nothing: a member's entry and, for an outside tool, the owner's approval gate who may call. Answers the Tool, its project and version, each call with its class and, for one that acts, its risk class, and each skill read with it.",
         "inputSchema": {"type": "object", "properties": {
             "endpoint": {"type": "string"}, "image": {"type": "string"}, "command": {"type": "array", "items": {"type": "string"}},
             "name": {"type": "string"}, "project": {"type": "string"}, "credential": {"type": "string"}, "outside": {"type": "boolean"},
             "keep": {"type": "boolean"}, "stateMiB": {"type": "integer"}, "spec": {"type": "object"}}, "required": []}},
        {"name": "dataset_import", "description": "Add one item to a Dataset: text, as UTF-8, of at most 1 MiB, imported as the API's import does, as you. Answers the item's digest (the SHA-256 of its bytes), the Dataset, the version the import made and the item's number. An item is never changed: a Dataset only gains items. A file larger than 1 MiB is added with drome dataset import <name> <file> on drome's host.",
         "inputSchema": schema(&[("dataset", "string"), ("text", "string")])},

        {"name": "endpoint_models", "description": "Ask a model server what it serves: drome sends GET <url>/models from its own host, with the named secret of the project as a bearer token when credential is given, and answers the model ids listed with the server's whole answer. url is the server's base URL, such as http://127.0.0.1:8093/v1; credential names a Secret, never its value; project, when left out, is the caller's only one. Refused for anyone but the owner.",
         "inputSchema": schema(&[("url", "string"), ("credential", "string"), ("project", "string")])},
    ])
}

/// What the server tells a session when it initializes (5.10, FS-445): that drome serves skills,
/// where to find them, and when to install or replace a copy: the project's folder for Claude
/// Code and for Codex (5.32, FS-995), the person's own for Claude Code alone (FS-972). `uris` are
/// the skills' SKILL.md, as the API lists them.
fn instructions(uris: &[String]) -> String {
    let listed = if uris.is_empty() { String::new() } else { format!(" It serves {}.", uris.join(", ")) };
    format!(
        "drome serves skills for the sessions that drive it: instructions a session's model follows to use drome well, such as drome-add-model, for adding a model, drome-create-job, for making, running and following a job, drome-schedule-job, for scheduling a job and following, pausing and ending its Schedule, and drome-join-conversation, for taking part in a Conversation with another assistant or with models.{listed} \
         The tool `skills` lists them, each with the SHA-256 digest and size of every file, and every file is a resource of this server under skill://<name>/. \
         A session that cannot read resources reads each file with the tool `skills` and its `uri`, the file's URI as the entry lists it. \
         To install a skill, read each file of its entry and write it under the project's skills folder, .claude/skills/<name>/ for Claude Code or .agents/skills/<name>/ for Codex, \
         or under ~/.claude/skills/<name>/ for it to reach every project of the person's, as a server connected for all of them is. \
         When an installed copy's SHA-256 differs from the entry's digest, replace it with drome's."
    )
}

/// The tool `skills` given `uri` (FS-971): the file a listed entry names, `{"uri", "sha256",
/// "size", "text"}`, or `"base64"` in place of `"text"` for bytes that are not UTF-8, the same
/// bytes `resources/read` gives. A URI no entry lists, for this caller, is a tool error naming it.
fn skill_file_tool(socket: &Path, uri: &Value) -> Value {
    use base64::Engine as _;
    let error = |why: String| json!({"content": [{"type": "text", "text": why}], "isError": true});
    let Some(uri) = uri.as_str() else {
        return error(own("malformed", format!("skills' uri is a string, not {uri}")).to_string());
    };
    let entries = skill_entries(socket);
    let listed = entries["skills"]
        .as_array()
        .into_iter()
        .flatten()
        .flat_map(|e| e["resources"].as_array().into_iter().flatten())
        .find(|r| r["uri"] == uri);
    let (Some(_), Some((name, path))) = (listed, uri.strip_prefix("skill://").and_then(|rest| rest.split_once('/'))) else {
        return error(own("unknown-skill-file", format!("no skill's entry lists {uri}: call skills with no uri for the entries and their files")).to_string());
    };
    let reply = match send(socket, &skill_file_request(name, path), MCP) {
        Ok(r) if !refused(&r) => r,
        Ok(r) => return error(format!("{uri}: {}", String::from_utf8_lossy(&r.body))),
        Err(e) => return error(format!("the socket {} is not reached: {e}", socket.display())),
    };
    let mut doc = json!({"uri": uri, "sha256": crate::canon::sha256(&reply.body), "size": reply.body.len()});
    match String::from_utf8(reply.body) {
        Ok(text) => doc["text"] = json!(text),
        Err(e) => doc["base64"] = json!(base64::engine::general_purpose::STANDARD.encode(e.as_bytes())),
    }
    json!({"content": [{"type": "text", "text": doc.to_string()}], "isError": false})
}

/// `GET /v0/skills`, or nothing when drome does not answer it.
fn skill_entries(socket: &Path) -> Value {
    match send(socket, &operation("skills", &Map::new()).expect("skills is an operation"), MCP) {
        Ok(r) if !refused(&r) => serde_json::from_slice(&r.body).unwrap_or(Value::Null),
        _ => Value::Null,
    }
}

/// `resources/list`: one resource per file of each client skill.
fn resources(entries: &Value) -> Value {
    let mut out = Vec::new();
    for e in entries["skills"].as_array().into_iter().flatten() {
        for r in e["resources"].as_array().into_iter().flatten() {
            let uri = r["uri"].as_str().unwrap_or_default();
            let file = uri.rsplit('/').next().unwrap_or_default();
            out.push(json!({"uri": uri, "name": file, "mimeType": crate::skills::media_type(file), "size": r["size"]}));
        }
    }
    json!({"resources": out})
}

/// `resources/read` of `skill://<name>/<path>`: the file's text, read through the API.
fn read_resource(socket: &Path, params: &Value) -> Result<Value, Value> {
    let uri = params["uri"].as_str().unwrap_or_default();
    let not_found = |why: String| json!({"code": -32002, "message": why, "data": {"uri": uri}});
    let Some((name, path)) = uri.strip_prefix("skill://").and_then(|rest| rest.split_once('/')) else {
        return Err(not_found(format!("no resource {uri}: this server's resources are skill://<name>/<path>")));
    };
    let reply = send(socket, &skill_file_request(name, path), MCP).map_err(|e| json!({"code": -32603, "message": format!("the socket {} is not reached: {e}", socket.display())}))?;
    if refused(&reply) {
        return Err(not_found(format!("no resource {uri}: {}", String::from_utf8_lossy(&reply.body))));
    }
    let text = String::from_utf8(reply.body).map_err(|_| json!({"code": -32603, "message": format!("{uri} is not text")}))?;
    Ok(json!({"contents": [{"uri": uri, "mimeType": crate::skills::media_type(path), "text": text}]}))
}

/// The arguments of the MCP tools `join`, `leave` and `post` as the API takes them (9.4, FS-473,
/// FS-474): their `as`, `owner` or `session`, `session` when left out, becomes a join's or a
/// leave's `session` and a post's `as`. Any other `as` is refused `bad-as` here, and nothing is
/// sent to drome. Every other tool's arguments pass as given.
fn by_as(tool: &str, mut args: Map<String, Value>) -> Result<Map<String, Value>, Value> {
    if !["join", "leave", "post"].contains(&tool) {
        return Ok(args);
    }
    let as_ = match args.remove("as") {
        None | Some(Value::Null) => crate::conversations::SESSION,
        Some(Value::String(a)) if a == crate::conversations::OWNER => crate::conversations::OWNER,
        Some(Value::String(a)) if a == crate::conversations::SESSION => crate::conversations::SESSION,
        Some(other) => {
            return Err(json!({"error": "bad-as", "reasons": [format!("{tool}'s as is owner or session, not {other}")]}));
        }
    };
    if tool == "post" {
        args.insert("as".into(), json!(as_));
    } else {
        args.insert("session".into(), json!(as_ == crate::conversations::SESSION));
    }
    Ok(args)
}

/// One call of a tool: its result, with the object it answers as `structuredContent` where the
/// tool says its shape (FS-770). A job's `view` with `show` `status` and `wait: true` is held
/// until a node's state changes, the job's outcome or 30 seconds (FS-970); any other job's `view`
/// given `wait` as true or false is answered at once, without it (FS-798).
fn call_tool(socket: &Path, params: &Value) -> Value {
    if let Some(held) = modern::held_view(socket, params) {
        return held;
    }
    let params = modern::plain_arguments(params);
    modern::structured(params["name"].as_str().unwrap_or_default(), called(socket, &params))
}

fn called(socket: &Path, params: &Value) -> Value {
    let name = params["name"].as_str().unwrap_or_default();
    let args = params["arguments"].as_object().cloned().unwrap_or_default();
    let result = |text: String, error: bool| json!({"content": [{"type": "text", "text": text}], "isError": error});
    // Only the tools listed are called: an operation of the CLI alone stays the CLI's.
    if !tools().as_array().unwrap().iter().any(|t| t["name"] == name) {
        return result(format!("no tool {name}"), true);
    }
    // A Dataset's item from a session, sent as the API's import (5.19).
    if name == "dataset_import" {
        return dataset_import_tool(socket, &args);
    }
    // A skill's file, for a session that is passed a server's tools and not its resources (FS-971).
    if name == "skills" {
        if let Some(uri) = args.get("uri").filter(|u| !u.is_null()) {
            return skill_file_tool(socket, uri);
        }
    }
    let args = match by_as(name, args) {
        Ok(a) => a,
        Err(e) => return result(e.to_string(), true),
    };
    let plan = match plan(name, &args) {
        Ok(Plan::Follow(_)) => return result(own("bad-follow", "the MCP server has no push: follow is the CLI's and the Python client's").to_string(), true),
        Ok(p) => p,
        Err(Value::String(e)) => return result(e, true),
        Err(refusal) => return result(refusal.to_string(), true),
    };
    // An artifact's bytes, and not its receipt or its labels, which are JSON (FS-997 to FS-999).
    let bytes_read = name == "artifact" && !["receipt", "labels"].iter().any(|k| args.get(*k) == Some(&Value::Bool(true)));
    match answer(socket, &plan, MCP) {
        Ok((body, false)) if bytes_read => artifact_result(body),
        Ok((body, failed)) => result(String::from_utf8_lossy(&body).into_owned(), failed),
        Err(e) => result(format!("the socket {} is not reached: {e}", socket.display()), true),
    }
}

/// The most bytes that are not text the MCP tool `artifact` gives (FS-999): the tool holds what it
/// answers whole, and a model's weights are an artifact too.
const MCP_ARTIFACT_LIMIT: usize = 8 << 20;

/// The media type of a picture an MCP image block carries, told by its first bytes (FS-997): a
/// JPEG, a PNG, a GIF or a WebP, and nothing else.
fn picture_type(bytes: &[u8]) -> Option<&'static str> {
    if bytes.starts_with(b"\xff\xd8\xff") {
        Some("image/jpeg")
    } else if bytes.starts_with(b"\x89PNG\r\n\x1a\n") {
        Some("image/png")
    } else if bytes.starts_with(b"GIF87a") || bytes.starts_with(b"GIF89a") {
        Some("image/gif")
    } else if bytes.len() >= 12 && bytes.starts_with(b"RIFF") && &bytes[8..12] == b"WEBP" {
        Some("image/webp")
    } else {
        None
    }
}

/// What the MCP tool `artifact` answers of an artifact's bytes: a picture as one `image` block
/// (FS-997); other bytes that are not UTF-8 as the text of a JSON object, `{"sha256", "size",
/// "base64"}`, as `skills` gives a file that is not UTF-8 (FS-998); UTF-8 as that text, whatever
/// its size; and a picture or other bytes that are not text above 8 MiB as the error `too-large`,
/// with none of the bytes (FS-999). A picture is told before text is, by its first bytes alone.
fn artifact_result(body: Vec<u8>) -> Value {
    use base64::Engine as _;
    let text = |text: String, error: bool| json!({"content": [{"type": "text", "text": text}], "isError": error});
    let picture = picture_type(&body);
    let body = match (picture, String::from_utf8(body)) {
        (None, Ok(words)) => return text(words, false),
        (_, Ok(words)) => words.into_bytes(),
        (_, Err(e)) => e.into_bytes(),
    };
    if body.len() > MCP_ARTIFACT_LIMIT {
        return text(json!({"error": "too-large", "limit": MCP_ARTIFACT_LIMIT, "size": body.len()}).to_string(), true);
    }
    let data = base64::engine::general_purpose::STANDARD.encode(&body);
    match picture {
        Some(mime) => json!({"content": [{"type": "image", "data": data, "mimeType": mime}], "isError": false}),
        None => text(json!({"sha256": crate::canon::sha256(&body), "size": body.len(), "base64": data}).to_string(), false),
    }
}

fn mcp(socket: &Path) -> ExitCode {
    let stdin = std::io::stdin();
    let mut stdout = std::io::stdout();
    // The tasks of this process: reads that wait, for a client that declares them (10.6).
    let mut tasks = modern::Tasks::default();
    for line in stdin.lock().lines() {
        let Ok(line) = line else { break };
        let Ok(message) = serde_json::from_str::<Value>(&line) else { continue };
        // A notification has no id and is not answered.
        let Some(id) = message.get("id").cloned() else { continue };
        let params = &message["params"];
        let method = message["method"].as_str().unwrap_or_default();
        // A request whose `_meta` carries a protocol version is of the modern revision, answered
        // with no handshake; any other is the legacy one's, served as before (10.1).
        let answer = match method {
            _ if !params["_meta"][crate::mcp::META_VERSION].is_null() => tasks.answer(socket, method, params),
            "initialize" => {
                let entries = skill_entries(socket);
                let uris: Vec<String> = entries["skills"].as_array().into_iter().flatten().filter_map(|e| e["uri"].as_str().map(String::from)).collect();
                Ok(json!({
                    "protocolVersion": PROTOCOL,
                    "capabilities": {"tools": {}, "resources": {}},
                    "serverInfo": {"name": "drome", "version": env!("CARGO_PKG_VERSION")},
                    "instructions": instructions(&uris),
                }))
            }
            "ping" => Ok(json!({})),
            "tools/list" => Ok(json!({"tools": tools()})),
            "tools/call" => Ok(call_tool(socket, params)),
            "resources/list" => Ok(resources(&skill_entries(socket))),
            "resources/read" => read_resource(socket, params),
            other => Err(json!({"code": -32601, "message": format!("no method {other}")})),
        };
        let reply = match answer {
            Ok(result) => json!({"jsonrpc": "2.0", "id": id, "result": result}),
            Err(error) => json!({"jsonrpc": "2.0", "id": id, "error": error}),
        };
        if writeln!(stdout, "{reply}").and_then(|_| stdout.flush()).is_err() {
            break;
        }
    }
    ExitCode::SUCCESS
}

#[cfg(test)]
mod tests {
    use super::*;

    fn args(v: &[&str]) -> Vec<String> {
        v.iter().map(|s| s.to_string()).collect()
    }

    #[test]
    fn operations_name_their_arguments_as_the_cli_does() {
        assert!(operation("apply", &Map::new()).is_err());
        assert_eq!(operation("detail", &Map::from_iter([("job".to_string(), json!("j1")), ("call".to_string(), json!("c1"))])).unwrap().path, "/v0/jobs/j1/calls/c1/detail");
        let r = &requests("fire", &args(&["s1"])).unwrap()[0];
        assert_eq!((r.method, r.path.clone()), ("POST", "/v0/schedules/s1/fire".to_string()));
        assert!(requests("fire", &args(&[])).is_none());
    }

    #[test]
    fn suspend_and_resume_name_a_job_or_a_schedule() {
        for op in ["suspend", "resume"] {
            assert_eq!(path_of(cli_plan(op, &["j1"])), format!("/v0/jobs/j1/{op}"));
            assert_eq!(path_of(cli_plan(op, &["s1", "--schedule"])), format!("/v0/schedules/s1/{op}"));
            assert_eq!(path_of(cli_plan(op, &[])), "refused job-or-schedule");
            assert_eq!(path_of(cli_plan(op, &["s1", "--schedule", "--deadline", "60"])), "refused bad-deadline");
            assert_eq!(path_of(cli_plan(op, &["j1", "--deadline", "0"])), "refused bad-deadline");
            assert_eq!(path_of(cli_plan(op, &["j1", "--deadline", "soon"])), "refused bad-deadline");
            let Ok(Plan::One(r)) = cli_plan(op, &["j1", "--deadline", "30"]) else { panic!("no request") };
            assert_eq!(serde_json::from_slice::<Value>(&r.body).unwrap(), json!({"deadlineSeconds": 30}));
            let Ok(Plan::One(r)) = cli_plan(op, &["j1"]) else { panic!("no request") };
            assert_eq!(serde_json::from_slice::<Value>(&r.body).unwrap(), json!({}));
            let both = Map::from_iter([("job".to_string(), json!("j1")), ("schedule".to_string(), json!("s1"))]);
            assert_eq!(path_of(plan(op, &both)), "refused job-or-schedule");
        }
    }

    /// What `plan` makes of a CLI command, or the JSON refusal it makes itself.
    fn cli_plan(command: &str, operands: &[&str]) -> Result<Plan, Value> {
        plan(command, &checked_args(command, &args(operands)).expect("a checked command").expect("no usage error"))
    }

    fn path_of(p: Result<Plan, Value>) -> String {
        match p {
            Ok(Plan::One(r)) | Ok(Plan::Follow(r)) => r.path,
            Ok(Plan::All { job, after }) => format!("all {job} {after}"),
            Err(e) => format!("refused {}", e["error"].as_str().unwrap_or("?")),
        }
    }

    #[test]
    fn a_view_reads_a_part_all_or_a_schedule() {
        assert_eq!(path_of(cli_plan("view", &["j1"])), "all j1 0");
        assert_eq!(path_of(cli_plan("view", &["j1", "--show", "all", "--after", "3"])), "all j1 3");
        for (part, path) in [("state", "/v0/jobs/j1"), ("status", "/v0/jobs/j1/status"), ("result", "/v0/jobs/j1/result"), ("report", "/v0/jobs/j1/report"), ("log", "/v0/jobs/j1/log?after=0")] {
            assert_eq!(path_of(cli_plan("view", &["j1", "--show", part])), path);
        }
        assert_eq!(path_of(cli_plan("view", &["--after", "3", "j1", "--show", "log"])), "/v0/jobs/j1/log?after=3");
        assert_eq!(
            path_of(cli_plan("view", &["j1", "--show", "log", "--node", "n1", "--kind", "question,attempt-ended"])),
            "/v0/jobs/j1/log?after=0&node=n1&kind=question%2Cattempt-ended"
        );
        assert_eq!(path_of(cli_plan("view", &["j1", "--show", "status", "--follow"])), "/v0/jobs/j1/status?follow=1");
        assert!(matches!(cli_plan("view", &["j1", "--show", "status", "--follow"]), Ok(Plan::Follow(_))));
        assert_eq!(path_of(cli_plan("view", &["s1", "--schedule"])), "/v0/schedules/s1");
        assert_eq!(path_of(cli_plan("view", &["--schedule", "s1", "--after", "2", "--wait", "60"])), "/v0/schedules/s1?after=2&wait=60");
        // The checks before drome is called, in order (FS-478).
        assert_eq!(path_of(cli_plan("view", &[])), "refused job-or-schedule");
        assert_eq!(path_of(cli_plan("view", &["--schedule"])), "refused job-or-schedule");
        assert_eq!(path_of(cli_plan("view", &["j1", "--show", "nothing"])), "refused bad-show");
        assert_eq!(path_of(cli_plan("view", &["s1", "--schedule", "--show", "status"])), "refused bad-show");
        assert_eq!(path_of(cli_plan("view", &["s1", "--schedule", "--show", "all"])), "refused bad-show");
        assert_eq!(path_of(cli_plan("view", &["j1", "--show", "log", "--follow"])), "refused bad-follow");
        assert_eq!(path_of(cli_plan("view", &["j1", "--follow"])), "refused bad-follow");
        assert_eq!(path_of(cli_plan("view", &["s1", "--schedule", "--follow"])), "refused bad-follow");
        assert_eq!(path_of(cli_plan("view", &["j1", "--wait", "5"])), "refused bad-wait");
        // The MCP tool names both, which the CLI cannot.
        let both = Map::from_iter([("job".to_string(), json!("j1")), ("schedule".to_string(), json!("s1"))]);
        assert_eq!(path_of(plan("view", &both)), "refused job-or-schedule");
        assert_eq!(path_of(plan("view", &Map::from_iter([("job".to_string(), json!("j1")), ("show".to_string(), json!(3))]))), "refused bad-show");
        // A usage error is not a refusal: an unknown flag, a value missing or not a number.
        assert_eq!(checked_args("view", &args(&["j1", "--other"])), Some(None));
        assert_eq!(checked_args("view", &args(&["j1", "j2"])), Some(None));
        assert_eq!(checked_args("view", &args(&["j1", "--after", "x"])), None);
        assert_eq!(checked_args("job", &args(&["j1"])), None);
    }

    #[test]
    fn a_cancel_takes_a_job_or_a_schedule() {
        assert_eq!(path_of(cli_plan("cancel", &["j1"])), "/v0/jobs/j1/cancel");
        assert_eq!(path_of(cli_plan("cancel", &["s1", "--schedule"])), "/v0/schedules/s1/cancel");
        assert_eq!(path_of(cli_plan("cancel", &[])), "refused job-or-schedule");
        let both = Map::from_iter([("job".to_string(), json!("j1")), ("schedule".to_string(), json!("s1"))]);
        assert_eq!(path_of(plan("cancel", &both)), "refused job-or-schedule");
        assert_eq!(path_of(cli_plan("artifact", &["sha256:ab"])), "/v0/artifacts/sha256%3Aab");
        assert_eq!(path_of(cli_plan("artifact", &["sha256:ab", "--receipt"])), "/v0/artifacts/sha256%3Aab/receipt");
        assert_eq!(path_of(cli_plan("artifact", &["sha256:ab", "--labels"])), "/v0/artifacts/sha256%3Aab/labels");
        assert_eq!(checked_args("artifact", &args(&[])), Some(None));
    }

    #[test]
    fn a_command_with_the_wrong_operands_is_a_usage_error() {
        assert!(requests("nothing", &args(&[])).is_none());
        for old in ["job", "log", "status", "result", "report", "receipt"] {
            assert!(requests(old, &args(&["j1"])).is_none() && checked_args(old, &args(&["j1"])).is_none(), "{old}");
            assert!(operation(old, &Map::from_iter([("job".to_string(), json!("j1"))])).is_err(), "{old}");
        }
    }

    #[test]
    fn the_surfaces_name_the_operations_alike() {
        let names: Vec<String> = tools().as_array().unwrap().iter().map(|t| t["name"].as_str().unwrap().to_string()).collect();
        // 5.28 to 5.30 add views, delete and withdraw; a Dataset's own delete is gone (FS-845).
        // Batch project-delete adds move (FS-985).
        assert_eq!(names.len(), 30, "{names:?}");
        assert!(!names.iter().any(|t| t == "dataset_delete"));
        let usage = USAGE.split_whitespace().collect::<Vec<_>>().join(" ");
        assert!(!usage.contains("drome dataset delete"));
        for n in ["view", "artifact", "cancel", "fire", "suspend", "resume", "approve", "approvals", "objects", "object", "hosts", "views", "delete", "withdraw", "move"] {
            assert!(names.iter().any(|t| t == n), "no tool {n}");
            assert!(usage.contains(&format!("drome {n}")), "the usage lacks {n}");
        }
        for old in ["job", "log", "status", "result", "report", "receipt", "subscribe"] {
            assert!(!names.iter().any(|t| t == old), "the tool {old} is still listed");
            assert!(!usage.contains(&format!("drome {old} ")), "the usage still names {old}");
        }
        let view = tools().as_array().unwrap().iter().find(|t| t["name"] == "view").unwrap().clone();
        assert_eq!(view["inputSchema"]["required"], json!([]));
        // Refused by the MCP server itself: nothing reaches the socket, which does not exist.
        for (tool, arguments, code) in [
            ("view", json!({}), "job-or-schedule"),
            ("view", json!({"job": "j1", "show": "status", "follow": true}), "bad-follow"),
            ("cancel", json!({"job": "j1", "schedule": "s1"}), "job-or-schedule"),
            ("approve", json!({"kind": "Schedule", "name": "s1", "project": "pa"}), "bad-project"),
        ] {
            let got = call_tool(Path::new("/nonexistent/drome.sock"), &json!({"name": tool, "arguments": arguments}));
            assert_eq!(got["isError"], true);
            let text: Value = serde_json::from_str(got["content"][0]["text"].as_str().unwrap()).unwrap();
            assert_eq!(text["error"], code, "{tool}");
        }
    }

    #[test]
    fn a_refused_object_makes_a_refusal() {
        let ok = Reply { status: 200, body: br#"{"objects":[{"outcome":"admitted"}]}"#.to_vec() };
        let no = Reply { status: 200, body: br#"{"objects":[{"outcome":"refused"}]}"#.to_vec() };
        let forbidden = Reply { status: 403, body: b"{}".to_vec() };
        assert!(!refused(&ok) && refused(&no) && refused(&forbidden));
    }

    #[test]
    fn requests_and_a_response_are_operations_of_both_surfaces() {
        assert_eq!(operation("requests", &Map::new()).unwrap().path, "/v0/requests");
        let r = &requests("requests", &args(&["--wait", "60", "--after", "3", "--as", "session"])).unwrap()[0];
        assert_eq!((r.method, r.path.as_str()), ("GET", "/v0/requests?after=3&wait=60&as=session"));
        assert!(requests("requests", &args(&["--wait"])).is_none());
        assert!(requests("requests", &args(&["j1"])).is_none());
        assert!(requests("requests", &args(&["--as"])).is_none());
        let a = operation("response", &Map::from_iter([("job".to_string(), json!("j1")), ("question".to_string(), json!("q1")), ("response".to_string(), json!("allow"))])).unwrap();
        assert_eq!((a.method, a.path.as_str()), ("POST", "/v0/jobs/j1/questions/q1/response"));
        assert_eq!(serde_json::from_slice::<Value>(&a.body).unwrap(), json!({"response": "allow"}));
        let names: Vec<Value> = tools().as_array().unwrap().iter().map(|t| t["name"].clone()).collect();
        assert!(names.contains(&json!("requests")) && names.contains(&json!("response")));
        // inbox and answer are no more, on either surface (FS-522, FS-523).
        assert!(!names.contains(&json!("inbox")) && !names.contains(&json!("answer")));
        assert!(operation("inbox", &Map::new()).is_err() && requests("answer", &args(&["j1", "q1", "a"])).is_none());
        let usage = USAGE.split_whitespace().collect::<Vec<_>>();
        assert!(!usage.contains(&"inbox") && !usage.contains(&"answer"));
        // response says whose word as owner needs (FS-528).
        let response = tools().as_array().unwrap().iter().find(|t| t["name"] == "response").unwrap().clone();
        let text = response["description"].as_str().unwrap();
        assert!(text.contains(OWNER_WORD) && text.contains(OWNER_RESPONSE));
        assert_eq!(response["inputSchema"]["required"], json!(["job", "question", "response"]));
    }

    #[test]
    fn an_approval_sends_only_what_it_was_given() {
        let body = |r: &Request| serde_json::from_slice::<Value>(&r.body).unwrap();
        let one = |operands: &[&str]| match cli_plan("approve", operands) {
            Ok(Plan::One(r)) => r,
            _ => panic!("approve {operands:?} is no request"),
        };
        let r = &one(&["Tool", "to"]);
        assert_eq!((r.method, r.path.as_str()), ("POST", "/v0/outside-approvals"));
        assert_eq!(body(r), json!({"kind": "Tool", "name": "to"}));
        let r = &one(&["Model", "tm", "2", "--project", "pa"]);
        assert_eq!(body(r), json!({"kind": "Model", "name": "tm", "version": 2, "project": "pa"}));
        let r = &one(&["--project", "pa", "Tool", "to"]);
        assert_eq!(body(r), json!({"kind": "Tool", "name": "to", "project": "pa"}));
        // A schedule's version, the latest when none is named (5.12, FS-487).
        let r = &one(&["Schedule", "s2"]);
        assert_eq!((r.path.as_str(), body(r)), ("/v0/schedules/s2/approve", json!({})));
        assert_eq!(body(&one(&["Schedule", "s2", "1"])), json!({"version": 1}));
        assert_eq!(path_of(cli_plan("approve", &["Schedule", "s2", "--project", "pa"])), "refused bad-project");
        assert_eq!(checked_args("approve", &args(&["Tool"])), Some(None));
        assert_eq!(checked_args("approve", &args(&["Tool", "to", "x"])), None);
        assert_eq!(checked_args("approve", &args(&["Tool", "to", "--project"])), None);
        assert_eq!(checked_args("approve", &args(&["Tool", "to", "1", "2"])), Some(None));
        assert_eq!(requests("approvals", &args(&[])).unwrap()[0].path, "/v0/approvals");
        assert!(requests("approvals", &args(&["x"])).is_none());
        // The MCP tools: version and project optional, approve's description asking for the owner.
        let tools = tools();
        let approve = tools.as_array().unwrap().iter().find(|t| t["name"] == "approve").unwrap();
        assert_eq!(approve["inputSchema"]["required"], json!(["kind", "name"]));
        assert!(approve["description"].as_str().unwrap().contains("only on the owner's answer"));
        assert!(tools.as_array().unwrap().iter().any(|t| t["name"] == "approvals"));
        let m = operation("approve", &Map::from_iter([("kind".to_string(), json!("Tool")), ("name".to_string(), json!("to")), ("version".to_string(), Value::Null)])).unwrap();
        assert_eq!(body(&m), json!({"kind": "Tool", "name": "to"}));
    }

    #[test]
    fn endpoint_models_sends_only_what_it_was_given() {
        let body = |r: &Request| serde_json::from_slice::<Value>(&r.body).unwrap();
        let r = &requests("endpoint-models", &args(&["http://h/v1"])).unwrap()[0];
        assert_eq!((r.method, r.path.as_str()), ("POST", "/v0/endpoint-models"));
        assert_eq!(body(r), json!({"url": "http://h/v1"}));
        let r = &requests("endpoint-models", &args(&["--credential", "k", "http://h/v1", "--project", "pa"])).unwrap()[0];
        assert_eq!(body(r), json!({"url": "http://h/v1", "credential": "k", "project": "pa"}));
        assert!(requests("endpoint-models", &args(&[])).is_none());
        assert!(requests("endpoint-models", &args(&["http://a", "http://b"])).is_none());
        assert!(requests("endpoint-models", &args(&["http://a", "--credential"])).is_none());
        assert!(requests("endpoint-models", &args(&["http://a", "--other", "x"])).is_none());
        let tools = tools();
        let t = tools.as_array().unwrap().iter().find(|t| t["name"] == "endpoint_models").unwrap();
        assert_eq!(t["inputSchema"]["required"], json!(["url"]));
    }

    #[test]
    fn a_secret_is_set_from_standard_input_alone() {
        let a = args(&["k", "--stdin", "--project", "pa"]);
        assert_eq!(secret_operands(&a), Some((&a[0], Some(&a[3]))));
        assert!(secret_operands(&args(&["k"])).is_none());
        assert!(secret_operands(&args(&["--stdin"])).is_none());
        assert!(secret_operands(&args(&["k", "v", "--stdin"])).is_none());
        assert!(secret_operands(&args(&["k", "--stdin", "--project"])).is_none());
        assert_eq!(read_value(&mut &b"abc\r\n"[..]).unwrap(), "abc");
        assert_eq!(read_value(&mut &b"abc\n"[..]).unwrap(), "abc");
        assert_eq!(read_value(&mut &b"abc\n\n"[..]).unwrap(), "abc\n");
        assert_eq!(read_value(&mut &b"abc"[..]).unwrap(), "abc");
        assert!(read_value(&mut &b"\xff"[..]).is_err());
        let r = secret_request("k", "v", None);
        assert_eq!((r.method, r.path.as_str()), ("POST", "/v0/secrets"));
        // No MCP tool sets a Secret, and one not listed is not called (FS-448).
        assert!(operation("set_secret", &Map::new()).is_err());
        let names: Vec<String> = tools().as_array().unwrap().iter().map(|t| t["name"].as_str().unwrap().to_string()).collect();
        assert!(names.iter().all(|n| !n.contains("secret")));
        let got = call_tool(Path::new("/nonexistent/drome.sock"), &json!({"name": "set_secret", "arguments": {"name": "k", "value": "v"}}));
        assert_eq!(got["isError"], true);
        assert_eq!(got["content"][0]["text"], "no tool set_secret");
    }

    #[test]
    fn a_skill_is_archived_the_same_every_time() {
        let files = vec![("SKILL.md".to_string(), b"---\nname: s\n---\n".to_vec())];
        let a = skill_tar("s", &files).unwrap();
        assert_eq!(a, skill_tar("s", &files).unwrap());
        let mut archive = tar::Archive::new(a.as_slice());
        let entries: Vec<(String, u32, u64, Vec<u8>)> = archive
            .entries()
            .unwrap()
            .map(|e| {
                let mut e = e.unwrap();
                let mut data = Vec::new();
                e.read_to_end(&mut data).unwrap();
                (e.path().unwrap().display().to_string(), e.header().mode().unwrap(), e.header().mtime().unwrap(), data)
            })
            .collect();
        assert_eq!(entries, vec![("s/SKILL.md".to_string(), 0o644, 0, files[0].1.clone())]);
        assert_eq!(skill_file_request("s", "a b/SKILL.md").path, "/v0/skills/s/a%20b/SKILL.md");
    }

    #[test]
    fn the_mcp_server_lists_each_file_and_tells_a_session_where_skills_go() {
        let entries = crate::skills::entries();
        let listed = resources(entries);
        assert_eq!(listed["resources"][0]["uri"], "skill://drome-add-model/SKILL.md");
        assert_eq!(listed["resources"][0]["mimeType"], "text/markdown");
        assert_eq!(listed["resources"][0]["name"], "SKILL.md");
        let text = instructions(&["skill://drome-add-model/SKILL.md".into()]);
        for t in ["skill://drome-add-model/SKILL.md", "`skills`", ".claude/skills/"] {
            assert!(text.contains(t), "the instructions lack {t}");
        }
        assert!(entry_of(entries, "drome-add-model").is_some() && entry_of(entries, "no-such").is_none());
    }

    #[test]
    fn the_usage_names_every_command_by_its_words() {
        let usage = USAGE.split_whitespace().collect::<Vec<_>>().join(" ");
        for c in ["drome skill get", "drome endpoint-models", "drome secret set", "drome approve", "drome dataset import", "drome mcp"] {
            assert!(usage.contains(c), "the usage lacks {c}");
        }
    }

    /// 5.19: text above 1 MiB is refused by the MCP server itself, naming the limit and the size,
    /// and nothing reaches the socket, which does not exist; at the limit it is sent.
    #[test]
    fn dataset_import_takes_at_most_a_mib_of_text() {
        let call = |text: String| call_tool(Path::new("/nonexistent/drome.sock"), &json!({"name": "dataset_import", "arguments": {"dataset": "ds", "text": text}}));
        let got = call("x".repeat(MCP_IMPORT_LIMIT + 1));
        assert_eq!(got["isError"], true);
        let text: Value = serde_json::from_str(got["content"][0]["text"].as_str().unwrap()).unwrap();
        assert_eq!(text, json!({"error": "too-large", "limit": 1048576, "size": 1048577}));
        // Two bytes a character: the limit is of the UTF-8, not of the characters.
        let got = call("é".repeat(MCP_IMPORT_LIMIT / 2 + 1));
        let text: Value = serde_json::from_str(got["content"][0]["text"].as_str().unwrap()).unwrap();
        assert_eq!(text["size"], 1048578);
        let got = call("x".repeat(MCP_IMPORT_LIMIT));
        assert!(got["content"][0]["text"].as_str().unwrap().contains("is not reached"), "{got}");
        let got = call_tool(Path::new("/nonexistent/drome.sock"), &json!({"name": "dataset_import", "arguments": {"text": "t"}}));
        assert_eq!(got["isError"], true);
    }

    /// 5.19: the CLI opens every file before it sends any, and names the first it cannot.
    #[test]
    fn dataset_import_checks_every_file_first() {
        // Under the directory the test runs in, where a named file's path is taken from (5.21).
        let dir = tempfile::tempdir_in(".").unwrap();
        let a = dir.path().join("a.txt");
        std::fs::write(&a, "a").unwrap();
        let missing = dir.path().join("missing.txt");
        // The socket does not exist: a file sent would exit 3, so 2 says nothing was.
        let got = dataset_import(Path::new("/nonexistent/drome.sock"), "ds", &[a.display().to_string(), missing.display().to_string()]);
        assert_eq!(got, ExitCode::from(2));
        let got = dataset_import(Path::new("/nonexistent/drome.sock"), "ds", &[a.display().to_string(), dir.path().display().to_string()]);
        assert_eq!(got, ExitCode::from(2));
        let got = dataset_import(Path::new("/nonexistent/drome.sock"), "ds", &[a.display().to_string()]);
        assert_eq!(got, ExitCode::from(3));
    }

    /// 5.19: a file streams in chunks the API reads back whole, and a large one reads in full.
    #[test]
    fn a_file_is_read_in_full_chunks() {
        let dir = tempfile::tempdir().unwrap();
        let p = dir.path().join("big");
        let data: Vec<u8> = (0..(IMPORT_CHUNK * 2 + 5)).map(|i| (i % 251) as u8).collect();
        std::fs::write(&p, &data).unwrap();
        let mut f = std::fs::File::open(&p).unwrap();
        let mut buf = vec![0u8; IMPORT_CHUNK];
        let mut got = Vec::new();
        loop {
            let n = read_full(&mut f, &mut buf).unwrap();
            if n == 0 {
                break;
            }
            assert!(n == IMPORT_CHUNK || got.len() + n == data.len());
            got.extend_from_slice(&buf[..n]);
        }
        assert_eq!(got, data);
    }

    #[test]
    fn the_mcp_tools_as_becomes_the_apis_session_or_as() {
        let args = |v: Value| v.as_object().unwrap().clone();
        let to_api = |tool: &str, v: Value| Value::Object(by_as(tool, args(v)).unwrap());
        assert_eq!(to_api("join", json!({"conversation": "c1"})), json!({"conversation": "c1", "session": true}));
        assert_eq!(to_api("join", json!({"conversation": "c1", "as": "owner"})), json!({"conversation": "c1", "session": false}));
        assert_eq!(to_api("leave", json!({"conversation": "c1", "as": "session"})), json!({"conversation": "c1", "session": true}));
        assert_eq!(to_api("leave", json!({"conversation": "c1", "as": null})), json!({"conversation": "c1", "session": true}));
        assert_eq!(to_api("post", json!({"conversation": "c1", "text": "t"})), json!({"conversation": "c1", "text": "t", "as": "session"}));
        assert_eq!(to_api("post", json!({"conversation": "c1", "text": "t", "as": "owner"})), json!({"conversation": "c1", "text": "t", "as": "owner"}));
        assert_eq!(to_api("messages", json!({"conversation": "c1", "as": "x"})), json!({"conversation": "c1", "as": "x"}));
        for (tool, bad) in [("join", json!("nobody")), ("leave", json!("Owner")), ("post", json!(1))] {
            let e = by_as(tool, args(json!({"conversation": "c1", "text": "t", "as": bad}))).unwrap_err();
            assert_eq!(e["error"], "bad-as", "{tool}");
        }
        // Refused by the MCP server itself: nothing reaches the socket, which does not exist.
        let got = call_tool(Path::new("/nonexistent/drome.sock"), &json!({"name": "join", "arguments": {"conversation": "c1", "as": "nobody"}}));
        assert_eq!(got["isError"], true);
        let text: Value = serde_json::from_str(got["content"][0]["text"].as_str().unwrap()).unwrap();
        assert_eq!(text["error"], "bad-as");
        // A post's as reaches the API's body; the CLI's has none.
        let r = operation("post", &args(json!({"conversation": "c1", "text": "t", "as": "owner"}))).unwrap();
        assert_eq!(serde_json::from_slice::<Value>(&r.body).unwrap(), json!({"text": "t", "as": "owner"}));
    }

    #[test]
    fn a_conversation_is_joined_on_the_cli_and_read_and_posted_on_both() {
        let body = |r: &Request| serde_json::from_slice::<Value>(&r.body).unwrap();
        let r = &requests("join", &args(&["c1"])).unwrap()[0];
        assert_eq!((r.method, r.path.as_str()), ("POST", "/v0/conversations/c1/join"));
        assert_eq!(body(r), json!({"session": false}));
        let r = &requests("leave", &args(&["--session", "c1"])).unwrap()[0];
        assert_eq!((r.path.as_str(), body(r)), ("/v0/conversations/c1/leave", json!({"session": true})));
        assert!(requests("join", &args(&[])).is_none());
        assert!(requests("join", &args(&["c1", "c2"])).is_none());
        assert!(requests("join", &args(&["c1", "--session", "--session"])).is_none());
        let r = &requests("post", &args(&["c1", "two words"])).unwrap()[0];
        assert_eq!((r.method, r.path.as_str(), body(r)), ("POST", "/v0/conversations/c1/messages", json!({"text": "two words"})));
        assert!(requests("post", &args(&["c1"])).is_none());
        assert_eq!(requests("messages", &args(&["c1"])).unwrap()[0].path, "/v0/conversations/c1/messages?after=0");
        let r = &requests("messages", &args(&["--wait", "60", "c1", "--after", "3"])).unwrap()[0];
        assert_eq!((r.method, r.path.as_str()), ("GET", "/v0/conversations/c1/messages?after=3&wait=60"));
        assert!(requests("messages", &args(&["--after", "3"])).is_none());
        assert!(requests("messages", &args(&["c1", "--wait", "x"])).is_none());
        let r = &requests("response", &args(&["j1", "q1", "allow", "--note", "from the CLI"])).unwrap()[0];
        assert_eq!((r.method, r.path.as_str()), ("POST", "/v0/jobs/j1/questions/q1/response"));
        assert_eq!(body(r), json!({"response": "allow", "note": "from the CLI"}));
        assert_eq!(body(&requests("response", &args(&["j1", "q1", "text"])).unwrap()[0]), json!({"response": "text"}));
        assert_eq!(body(&requests("response", &args(&["--as", "session", "j1", "q1", "t"])).unwrap()[0]), json!({"response": "t", "as": "session"}));
        assert!(requests("response", &args(&["j1", "q1"])).is_none());
        assert!(requests("response", &args(&["j1", "q1", "a", "--note"])).is_none());
        // The MCP server: join, leave and post, each taking as, and messages (9.4, FS-473).
        let tools = tools();
        for t in ["join", "leave", "post", "messages"] {
            let tool = tools.as_array().unwrap().iter().find(|d| d["name"] == t).unwrap_or_else(|| panic!("no tool {t}"));
            let takes_as = tool["inputSchema"]["properties"].get("as").is_some();
            assert_eq!(takes_as, t != "messages", "{t}'s as");
            if takes_as {
                assert!(tool["description"].as_str().unwrap().contains(OWNER_WORD), "{t}'s description");
                assert!(!tool["inputSchema"]["required"].as_array().unwrap().contains(&json!("as")));
            }
        }
        let post = tools.as_array().unwrap().iter().find(|t| t["name"] == "post").unwrap();
        assert!(post["description"].as_str().unwrap().contains(OWNER_WORDS));
        let messages = tools.as_array().unwrap().iter().find(|t| t["name"] == "messages").unwrap();
        assert_eq!(messages["inputSchema"]["required"], json!(["conversation"]));
        let usage = USAGE.split_whitespace().collect::<Vec<_>>().join(" ");
        for c in ["drome join", "drome leave", "drome post", "drome messages", "drome response"] {
            assert!(usage.contains(c), "the usage lacks {c}");
        }
    }

    #[test]
    fn paths_escape_what_is_not_plain() {
        assert_eq!(escape("a/b c"), "a%2Fb%20c");
    }

    #[test]
    fn objects_and_object_ask_only_what_is_given() {
        let path = |c: &str, a: &[&str]| requests(c, &args(a)).map(|r| r[0].path.clone());
        assert_eq!(path("objects", &[]).unwrap(), "/v0/objects");
        assert_eq!(path("objects", &["--kind", "Model"]).unwrap(), "/v0/objects?kind=Model");
        assert_eq!(path("objects", &["--project", "pa", "--kind", "Model"]).unwrap(), "/v0/objects?kind=Model&project=pa");
        assert!(path("objects", &["x"]).is_none());
        assert!(path("objects", &["--kind"]).is_none());
        assert!(path("objects", &["--kind", "a", "--kind", "b"]).is_none());
        assert_eq!(path("object", &["Model", "tm"]).unwrap(), "/v0/objects/Model/tm");
        assert_eq!(path("object", &["Model", "tm", "1", "--project", "p a"]).unwrap(), "/v0/objects/Model/tm?version=1&project=p%20a");
        assert!(path("object", &["Model"]).is_none());
        assert!(path("object", &["Model", "tm", "x"]).is_none());
        assert!(path("object", &["Model", "tm", "--kind", "Check"]).is_none());
        let m = |v: Value| operation("object", v.as_object().unwrap()).map(|r| r.path);
        assert_eq!(m(json!({"kind": "Secret", "name": "k", "version": 2, "project": "pa"})).unwrap(), "/v0/objects/Secret/k?version=2&project=pa");
        assert!(m(json!({"kind": "Secret", "name": "k", "version": "2"})).is_err());
        assert_eq!(operation("objects", json!({"kind": null}).as_object().unwrap()).unwrap().path, "/v0/objects");
        let usage = USAGE.split_whitespace().collect::<Vec<_>>().join(" ");
        assert!(usage.contains("drome objects [--kind <k>] [--project <p>]") && usage.contains("drome object <kind> <name> [<version>] [--project <p>]"));
        let tools = tools();
        let t = |n: &str| tools.as_array().unwrap().iter().find(|t| t["name"] == n).unwrap().clone();
        assert_eq!(t("objects")["inputSchema"]["required"], json!([]));
        assert_eq!(t("object")["inputSchema"]["required"], json!(["kind", "name"]));
        assert_eq!(t("object")["inputSchema"]["properties"]["version"]["type"], "integer");
    }

    /// drome-create-job names only the tools and commands this drome has, and says what FS-514
    /// says under its headings (5.17, FS-513, FS-514).
    #[test]
    fn the_create_job_skill_names_what_drome_has() {
        let skill = crate::skills::find("drome-create-job").unwrap();
        let text = std::str::from_utf8(crate::skills::file(skill, "SKILL.md").unwrap()).unwrap();
        let under = |heading: &str| -> String {
            let start = text.find(&format!("
## {heading}
")).unwrap_or_else(|| panic!("no heading {heading}"));
            let rest = &text[start + heading.len() + 5..];
            rest[..rest.find("
## ").unwrap_or(rest.len())].to_string()
        };
        let names: Vec<String> = tools().as_array().unwrap().iter().map(|t| t["name"].as_str().unwrap().to_string()).collect();
        let usage = USAGE.split_whitespace().collect::<Vec<_>>().join(" ");
        let uses = under("What this skill uses");
        let mut listed = Vec::new();
        for item in uses.lines().filter_map(|l| l.strip_prefix("- `")) {
            let name = &item[..item.find('`').unwrap()];
            if name.starts_with("drome ") {
                let words = name.split(['<', '[']).next().unwrap().split_whitespace().collect::<Vec<_>>().join(" ");
                assert!(usage.contains(&words), "the usage lacks {name}");
            } else {
                assert!(names.iter().any(|n| n == name), "no tool {name}");
                listed.push(name.to_string());
            }
        }
        for t in ["objects", "object", "hosts", "apply", "dataset_import", "view", "artifact", "requests", "response", "messages", "join", "post"] {
            assert!(listed.iter().any(|l| l == t), "the list lacks {t}");
        }
        // Every `drome` command the text of any of its files names (5.23, FS-513 amended).
        for (path, data) in skill.files {
            let text = std::str::from_utf8(data).unwrap();
            for (i, _) in text.match_indices("`drome ") {
                let cmd = &text[i + 1..i + 1 + text[i + 1..].find('`').unwrap()];
                let words = cmd.split(['<', '[']).next().unwrap().split_whitespace().collect::<Vec<_>>().join(" ");
                assert!(usage.contains(&words), "the usage lacks {cmd}, in {path}");
            }
        }
        let before = under("Before it runs");
        for t in ["drome/jobs/", "costCapUsd", "deadlineSeconds"] {
            assert!(before.contains(t), "Before it runs lacks {t}");
        }
        assert!(before.lines().any(|l| l.contains("apply") && l.contains("yes")));
        let during = under("While it runs");
        for t in ["view", "requests", "messages", "tag", "response", "post", OWNER_WORD, OWNER_WORDS] {
            assert!(during.contains(t), "While it runs lacks {t}");
        }
        let outcome = under("At the outcome");
        for t in ["view", "artifact"] {
            assert!(outcome.contains(t), "At the outcome lacks {t}");
        }
        let asked = under("Requests to the session");
        for t in ["requests", "response", "Respond as the session only to a request offered to the session, and relay every other one to the person."] {
            assert!(asked.contains(t), "Requests to the session lacks {t}");
        }
    }

    /// What the MCP tool `artifact` answers of bytes (FS-997 to FS-999): a picture as an image
    /// block, other bytes that are not UTF-8 in base64, text as text, and neither of the first
    /// two above 8 MiB.
    #[test]
    fn the_artifact_tool_answers_pictures_base64_and_text() {
        use base64::Engine as _;
        let decode = |v: &Value| base64::engine::general_purpose::STANDARD.decode(v.as_str().unwrap()).unwrap();
        let pictures: [(&[u8], &str); 5] = [
            (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\xff", "image/jpeg"),
            (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", "image/png"),
            (b"GIF89a\x01\x00\x01\x00\x80\xff", "image/gif"),
            (b"GIF87a\x01\x00\x01\x00", "image/gif"),
            (b"RIFF\x1e\x00\x00\x00WEBPVP8X\xff", "image/webp"),
        ];
        for (bytes, mime) in pictures {
            let r = artifact_result(bytes.to_vec());
            assert_eq!(r["isError"], false);
            let blocks = r["content"].as_array().unwrap();
            assert_eq!(blocks.len(), 1);
            assert_eq!((blocks[0]["type"].as_str(), blocks[0]["mimeType"].as_str()), (Some("image"), Some(mime)));
            assert_eq!(decode(&blocks[0]["data"]), bytes);
        }
        // Bytes that are neither UTF-8 nor a picture, and a RIFF file that is no WebP.
        for bytes in [&b"\x00\xff\xfe binary"[..], &b"RIFF\x1e\x00\x00\x00WAVEfmt \xff"[..]] {
            let r = artifact_result(bytes.to_vec());
            assert_eq!(r["isError"], false);
            assert_eq!(r["content"].as_array().unwrap().len(), 1);
            let doc: Value = serde_json::from_str(r["content"][0]["text"].as_str().unwrap()).unwrap();
            assert_eq!(doc["sha256"], crate::canon::sha256(bytes));
            assert_eq!(doc["size"], bytes.len());
            assert_eq!(decode(&doc["base64"]), bytes);
        }
        let r = artifact_result(b"plain words".to_vec());
        assert_eq!(r, json!({"content": [{"type": "text", "text": "plain words"}], "isError": false}));
        // Text is answered whatever its size; bytes that are not text only to 8 MiB.
        let r = artifact_result(vec![b'a'; MCP_ARTIFACT_LIMIT + 1]);
        assert_eq!((r["isError"].as_bool(), r["content"][0]["text"].as_str().map(str::len)), (Some(false), Some(MCP_ARTIFACT_LIMIT + 1)));
        let mut png = b"\x89PNG\r\n\x1a\n".to_vec();
        png.resize(MCP_ARTIFACT_LIMIT, 0);
        assert_eq!(artifact_result(png.clone())["content"][0]["type"], "image");
        png.push(0);
        let mut other = vec![0xff; MCP_ARTIFACT_LIMIT + 1];
        other[0] = 0;
        for big in [png, other] {
            let r = artifact_result(big);
            assert_eq!(r["isError"], true);
            assert_eq!(r["content"].as_array().unwrap().len(), 1);
            let doc: Value = serde_json::from_str(r["content"][0]["text"].as_str().unwrap()).unwrap();
            assert_eq!(doc, json!({"error": "too-large", "limit": 8388608, "size": 8388609}));
        }
    }

    /// drome-schedule-job names only the tools and commands this drome has, and says what FS-544
    /// and FS-545 say under its headings (5.18, FS-543 to FS-545).
    #[test]
    fn the_schedule_job_skill_names_what_drome_has() {
        let skill = crate::skills::find("drome-schedule-job").unwrap();
        let text = std::str::from_utf8(crate::skills::file(skill, "SKILL.md").unwrap()).unwrap();
        let fm = crate::skills::frontmatter(text).unwrap();
        assert_eq!(fm["name"], "drome-schedule-job");
        let description = fm["description"].as_str().unwrap().chars().count();
        assert!((1..=1024).contains(&description), "description of {description} characters");
        let text = text.replace("\r\n", "\n");
        let under = |heading: &str| -> String {
            let start = text.find(&format!("\n## {heading}\n")).unwrap_or_else(|| panic!("no heading {heading}"));
            let rest = &text[start + heading.len() + 5..];
            rest[..rest.find("\n## ").unwrap_or(rest.len())].to_string()
        };
        let names: Vec<String> = tools().as_array().unwrap().iter().map(|t| t["name"].as_str().unwrap().to_string()).collect();
        let usage = USAGE.split_whitespace().collect::<Vec<_>>().join(" ");
        let command_words = |cmd: &str| cmd.split(['<', '[']).next().unwrap().split_whitespace().collect::<Vec<_>>().join(" ");
        let mut listed = Vec::new();
        for item in under("What this skill uses").lines().filter_map(|l| l.strip_prefix("- `")) {
            let name = &item[..item.find('`').unwrap()];
            if name.starts_with("drome ") {
                assert!(usage.contains(&command_words(name)), "the usage lacks {name}");
            } else {
                assert!(names.iter().any(|n| n == name), "no tool {name}");
                listed.push(name.to_string());
            }
        }
        for t in ["objects", "object", "apply", "view", "fire", "suspend", "resume", "cancel", "requests", "response", "messages"] {
            assert!(listed.iter().any(|l| l == t), "the list lacks {t}");
        }
        for (i, _) in text.match_indices("`drome ") {
            let cmd = &text[i + 1..i + 1 + text[i + 1..].find('`').unwrap()];
            assert!(usage.contains(&command_words(cmd)), "the usage lacks {cmd}");
        }
        let before = under("Before it is applied");
        for t in ["drome-create-job", "drome/jobs/", "drome/schedules/", "cron", "timeZone", "next three due times", "costCapUsd", "perPeriodUsd", "periodSeconds"] {
            assert!(before.contains(t), "Before it is applied lacks {t}");
        }
        assert!(before.lines().any(|l| l.contains("apply") && l.contains("yes")));
        let after = under("After it is applied");
        for t in ["view", "after", "wait", "fire", "requests", "messages", "response", OWNER_WORD, OWNER_WORDS] {
            assert!(after.contains(t), "After it is applied lacks {t}");
        }
        let ending = under("Pausing and ending it");
        for t in ["suspend", "resume", "cancel"] {
            assert!(ending.contains(t), "Pausing and ending it lacks {t}");
        }
        assert!(ending.lines().any(|l| l.contains("cancel") && l.contains("yes")));
        assert!(ending.lines().any(|l| l.contains("name") && l.contains("again")));
    }

    /// `hosts` is a tool of no arguments and a command of the usage, each `GET /v0/hosts` (5.20,
    /// FS-596).
    #[test]
    fn hosts_is_a_tool_and_a_command() {
        let tool = tools().as_array().unwrap().iter().find(|t| t["name"] == "hosts").cloned().unwrap();
        assert_eq!(tool["inputSchema"]["required"], json!([]));
        let usage = USAGE.split_whitespace().collect::<Vec<_>>().join(" ");
        assert!(usage.contains("drome build drome hosts drome fire"), "{usage}");
        let r = operation("hosts", &Map::new()).unwrap();
        assert_eq!((r.method, r.path.as_str()), ("GET", "/v0/hosts"));
    }

    #[test]
    fn the_instructions_name_the_four_skills() {
        let entries = crate::skills::entries();
        let uris: Vec<String> = entries["skills"].as_array().unwrap().iter().map(|e| e["uri"].as_str().unwrap().to_string()).collect();
        let want = [
            "skill://drome-add-model/SKILL.md",
            "skill://drome-create-job/SKILL.md",
            "skill://drome-schedule-job/SKILL.md",
            "skill://drome-join-conversation/SKILL.md",
        ];
        assert_eq!(uris, want);
        let text = instructions(&uris);
        assert!(uris.iter().all(|u| text.contains(u.as_str())));
        // The fourth skill by what it is for, and Codex's project folder beside Claude Code's; the
        // person's own folder is Claude Code's alone (5.32, FS-995; FS-972).
        for t in [
            "drome-join-conversation, for taking part in a Conversation with another assistant or with models",
            ".claude/skills/<name>/ for Claude Code",
            ".agents/skills/<name>/ for Codex",
            "~/.claude/skills/<name>/",
        ] {
            assert!(text.contains(t), "the instructions lack {t}");
        }
        assert!(!text.contains("~/.agents"), "{text}");
        // drome-train-model is academia's since area 12.3 (FS-595): drome names it nowhere of its own.
        assert!(!text.contains("drome-train-model"), "{text}");
        let listed = resources(entries);
        let got: Vec<(&str, &str)> = listed["resources"].as_array().unwrap().iter().map(|r| (r["uri"].as_str().unwrap(), r["mimeType"].as_str().unwrap())).collect();
        // Every file of every skill, drome-create-job's reference files after its SKILL.md (5.23).
        let mut all: Vec<&str> = want.to_vec();
        let refs = ["planning.md", "programs.md", "recovery.md", "tools-and-datasets.md"].map(|f| format!("skill://drome-create-job/{f}"));
        all.splice(2..2, refs.iter().map(String::as_str));
        assert_eq!(got, all.iter().map(|u| (*u, "text/markdown")).collect::<Vec<_>>());
    }
}
