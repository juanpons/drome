// SPDX-License-Identifier: Apache-2.0

//! `drome tool spec` and `drome tool check` (ARCHITECTURE.md, "The tool specification and its
//! check (area 10.7)"; FS-799 to FS-802): the tool specification, specs/TOOLS.md, as the build
//! carries it, and a check an author runs against a server, with no drome serving, which says
//! of each rule T-1 to T-16 whether the server keeps it: from area 11.2, T-15 and T-16 of what a
//! server brings, its template and its skills, read as an installation reads them (brings.rs).
//!
//! ```text
//! drome tool spec
//! drome tool check <endpoint> [--call <tool> <file>] [--artifact <argument>]
//! drome tool check --image <image> [--namespace <namespace>] [--call <tool> <file>] [--artifact <argument>] -- <command>...
//! ```
//!
//! One line is written for each rule: `T-<n> pass`, `T-<n> fail <what was observed>` or
//! `T-<n> skipped <why>`. The exit status is 0 when no rule failed, 1 when one did, 2 for a
//! usage error.
//!
//! The check is drome's own tool client pointed at one server, with no store and no log.
//! `--image` runs the command in a unit of containerd's namespace `drome`, or of the one
//! `--namespace` names, made through containerd as drome makes one, without limits, and speaks
//! MCP's stdio transport to it: `ctr run` mounts the image itself, which only root may, and
//! drome does not run as root. In a namespace it was given, the check leaves nothing it made,
//! the layers it unpacked among them (FS-954). Rules T-5 to T-12 need a call, and are `skipped`
//! without `--call`: the check makes no call of a server it was not given one for (FS-801).
//! With it, the check makes the call with a key and declaring tasks, sends it again with the
//! same key (T-8), asks about its task (T-10), cancels it (T-9), and makes the call once more
//! with a new key and no tasks declared, for 30 s at most, then closes that request, which the
//! revision makes a cancellation (T-5, T-7, T-11). `--artifact` sends 64 KiB of the check's own
//! as that argument, as a list of one where the tool's `inputSchema` types the argument an
//! array: delivered by `PUT`, or as a file of the started server's unit; and, to an endpoint,
//! one byte to the address of another digest, which a tool that keeps T-12 answers 400 and does
//! not store. A tool that refuses those bytes keeps T-11 by an error result whose
//! `drome/complaint` names the artifact's digest, which shows it read them (FS-801, FS-811).
use std::io::{BufRead, Write};
use std::path::PathBuf;
use std::process::ExitCode;
use std::time::{Duration, Instant};

use serde_json::{Value, json};

use crate::mcp::{Http, MODERN, TASKS, UNSUPPORTED_VERSION};

/// The tool specification this build was made with.
pub const SPEC: &[u8] = include_bytes!("../../../../specs/TOOLS.md");

const RULES: usize = 16;
/// How long a rule gives a server: to answer a long call with a task (T-6), to stop a
/// cancelled run (T-9), to answer the call that declared no tasks (T-7).
const RULE_WAIT: Duration = Duration::from_secs(30);
/// How long any other request waits for its answer.
const REQUEST_WAIT: Duration = Duration::from_secs(30);
/// The revision before, which a tool made for drome also answers (T-14).
const OLDER: &str = crate::mcp::PROTOCOL;
/// A version no server speaks, for T-3.
const NO_VERSION: &str = "1900-01-01";
/// Where a tool's error result carries its complaint of an artifact it was given (FS-811).
const COMPLAINT: &str = "drome/complaint";
/// Where the check is given a server's credential (FS-800).
const CREDENTIAL: &str = "DROME_TOOL_CREDENTIAL";
/// The extension required of a client, as `-32021` names it.
const MISSING_CAPABILITY: i64 = -32021;
/// The size of the check's own artifact.
const ARTIFACT_BYTES: usize = 64 << 10;

/// `drome tool spec`: the bytes of specs/TOOLS.md, on standard output (FS-799).
pub fn spec() -> ExitCode {
    let mut out = std::io::stdout();
    match out.write_all(SPEC).and_then(|_| out.flush()) {
        Ok(()) => ExitCode::SUCCESS,
        Err(_) => ExitCode::from(1),
    }
}

#[derive(Clone, Debug, PartialEq)]
enum Verdict {
    Pass,
    Fail(String),
    Skipped(String),
}

/// What the check is given.
#[derive(Debug, Default, PartialEq)]
struct Options {
    endpoint: Option<String>,
    image: Option<String>,
    /// The namespace of containerd that holds the image, where one was given.
    namespace: Option<String>,
    command: Vec<String>,
    /// The call to try: a tool, and the file of its arguments.
    call: Option<(String, String)>,
    artifact: Option<String>,
}

fn options(args: &[String]) -> Option<Options> {
    let mut o = Options::default();
    let mut it = args.iter();
    while let Some(a) = it.next() {
        match a.as_str() {
            "--image" => o.image = Some(it.next()?.clone()),
            "--namespace" => o.namespace = Some(it.next()?.clone()),
            "--call" => o.call = Some((it.next()?.clone(), it.next()?.clone())),
            "--artifact" => o.artifact = Some(it.next()?.clone()),
            "--" => {
                o.command = it.by_ref().cloned().collect();
                break;
            }
            flag if flag.starts_with("--") => return None,
            _ if o.endpoint.is_none() => o.endpoint = Some(a.clone()),
            _ => return None,
        }
    }
    // An endpoint, or an image and its command: exactly one; a namespace only beside an image,
    // and an artifact only beside a call.
    let started = o.image.is_some();
    if started == o.endpoint.is_some()
        || started == o.command.is_empty()
        || (o.namespace.is_some() && !started)
        || (o.artifact.is_some() && o.call.is_none())
    {
        return None;
    }
    Some(o)
}

/// A server the check started in a unit of its own, speaking MCP on its standard input and
/// output: made through containerd as drome makes a unit, in the namespace of the check's
/// client, without limits, with no drome serving.
struct Started {
    ctrd: crate::containerd::Containerd,
    unit: String,
    stdin: Option<std::fs::File>,
    lines: std::sync::mpsc::Receiver<String>,
    /// Lines of its standard output that are no JSON message: what T-13 forbids.
    stray: Vec<String>,
    dir: PathBuf,
    next: u64,
    /// The versions its `-32022` listed (T-3), which T-14 reads.
    supported: Option<Value>,
}

/// The check's client of containerd: in the namespace `drome`, or in the one it was given, where
/// it leaves nothing of its own once released (FS-954).
async fn client(instance: &str, image: &str, namespace: Option<&str>) -> Result<crate::containerd::Containerd, String> {
    let address = std::env::var_os("DROME_CONTAINERD").map(PathBuf::from).unwrap_or_else(|| crate::serve::CONTAINERD.into());
    let ctrd = crate::containerd::Containerd::connect(&address).await?.owned_by(instance);
    match namespace {
        None => Ok(ctrd),
        Some(n) => ctrd.in_namespace(n)?.leaving_nothing(image).await.map_err(|e| format!("the image {image} of the namespace {n}: {e}")),
    }
}

impl Started {
    async fn start(ctrd: &crate::containerd::Containerd, instance: &str, image: &str, command: &[String]) -> Result<Started, String> {
        use std::os::unix::fs::PermissionsExt;
        let ctrd = ctrd.clone();
        let image = ctrd.unpacked(image).await.map_err(|e| format!("the image {image}: {e}"))?;
        let dir = std::env::temp_dir().join(format!("drome-tool-check-{:016x}", rand::random::<u64>()));
        for (d, mode) in [("run", 0o755), ("artifacts", 0o755), ("out", 0o777), ("fifo", 0o755)] {
            let p = dir.join(d);
            std::fs::create_dir_all(&p).and_then(|_| std::fs::set_permissions(&p, std::fs::Permissions::from_mode(mode))).map_err(|e| format!("{}: {e}", p.display()))?;
        }
        let unit = format!("drome-tool-check-{:08x}", rand::random::<u32>());
        // Fenced as a unit is, without a unit's limits.
        let profile = crate::units::Profile { without: Some("limits".into()) };
        let mut spec = crate::units::program_spec(&unit, command, &image.config, &dir.join("run"), &profile);
        let mounts = spec["mounts"].as_array_mut().ok_or("a unit's spec has no mounts")?;
        for m in mounts.iter_mut().filter(|m| m["destination"] == crate::units::ATTEMPT_MOUNT) {
            m["destination"] = json!("/run/tool");
        }
        for (name, mode) in [("artifacts", "ro"), ("out", "rw")] {
            mounts.push(json!({"destination": format!("/{name}"), "type": "bind", "source": dir.join(name).display().to_string(),
                               "options": ["rbind", mode, "nosuid", "nodev", "noexec"]}));
        }
        let labels = std::collections::HashMap::from([
            ("drome.role".to_string(), "tool-check".to_string()),
            (crate::containerd::INSTANCE.to_string(), instance.to_string()),
            (crate::containerd::RUN.to_string(), crate::containerd::run().to_string()),
        ]);
        let rootfs = ctrd.create_container(&unit, &image, &spec, labels).await?;
        let made = async {
            let (stdin, stdout, stderr) = (dir.join("fifo/stdin"), dir.join("fifo/stdout"), dir.join("fifo/stderr"));
            let out_reader = crate::sandbox::fifo_reader(&stdout).map_err(|e| format!("{}: {e}", stdout.display()))?;
            let err_reader = crate::sandbox::fifo_reader(&stderr).map_err(|e| format!("{}: {e}", stderr.display()))?;
            let _ = crate::sandbox::fifo_reader(&stdin).map_err(|e| format!("{}: {e}", stdin.display()))?;
            let writer = std::fs::OpenOptions::new().read(true).write(true).open(&stdin).map_err(|e| format!("{}: {e}", stdin.display()))?;
            ctrd.create_task_stdio(&unit, rootfs, &stdin, &stdout, &stderr).await?;
            ctrd.start_created(&unit).await?;
            Ok::<_, String>((writer, out_reader, err_reader))
        };
        let (writer, out_reader, err_reader) = match made.await {
            Ok(m) => m,
            Err(e) => {
                let _ = ctrd.remove(&unit).await;
                let _ = std::fs::remove_dir_all(&dir);
                return Err(e);
            }
        };
        let (tx, lines) = std::sync::mpsc::channel();
        std::thread::spawn(move || {
            let Ok(f) = crate::sandbox::blocking(out_reader) else { return };
            for line in std::io::BufReader::new(f).lines() {
                let Ok(l) = line else { break };
                if tx.send(l).is_err() {
                    break;
                }
            }
        });
        // What it writes to its standard error is the check's own standard error.
        std::thread::spawn(move || {
            if let Ok(mut f) = crate::sandbox::blocking(err_reader) {
                let _ = std::io::copy(&mut f, &mut std::io::stderr());
            }
        });
        Ok(Started { ctrd, unit, stdin: Some(writer), lines, stray: Vec::new(), dir, next: 0, supported: None })
    }

    /// One request on its standard input, and its answer, waited for `wait`: None when none
    /// came. Every other line it wrote meanwhile is kept, as stray when it is no JSON message.
    fn request(&mut self, method: &str, params: Value, capabilities: &Value, version: &str, wait: Duration) -> Option<Value> {
        self.exchange(method, crate::mcp::modern_params_at(params, capabilities, version), wait)
    }

    /// The older revision on its standard input (T-14): `initialize` at 2025-06-18, its
    /// notification, then `tools/list`, each answer where one came.
    fn older(&mut self, wait: Duration) -> (Option<Value>, Option<Value>) {
        let opened = self.exchange(
            "initialize",
            json!({"protocolVersion": OLDER, "capabilities": {}, "clientInfo": {"name": "drome", "version": env!("CARGO_PKG_VERSION")}}),
            wait,
        );
        let mut listed = None;
        if opened.as_ref().is_some_and(|a| a.get("result").is_some()) {
            if let Some(stdin) = self.stdin.as_mut() {
                let _ = writeln!(stdin, "{}", json!({"jsonrpc": "2.0", "method": "notifications/initialized"})).and_then(|_| stdin.flush());
            }
            listed = self.exchange("tools/list", json!({}), wait);
        }
        (opened, listed)
    }

    /// One request with `params` as they are, and its answer, waited for `wait`.
    fn exchange(&mut self, method: &str, params: Value, wait: Duration) -> Option<Value> {
        self.next += 1;
        let id = self.next;
        let message = json!({"jsonrpc": "2.0", "id": id, "method": method, "params": params});
        let stdin = self.stdin.as_mut()?;
        writeln!(stdin, "{message}").and_then(|_| stdin.flush()).ok()?;
        let until = Instant::now() + wait;
        loop {
            let left = until.saturating_duration_since(Instant::now());
            match self.lines.recv_timeout(left) {
                Ok(line) => match serde_json::from_str::<Value>(&line) {
                    Ok(v) if v["id"] == id => return Some(v),
                    Ok(v) if v.is_object() => {}
                    _ => self.stray.push(line),
                },
                Err(_) => return None,
            }
        }
    }

    /// Closes its standard input, says whether it ended within `wait` (T-13), and removes its
    /// unit.
    async fn end(&mut self, wait: Duration) -> bool {
        self.stdin.take();
        let _ = self.ctrd.close_stdin(&self.unit, "").await;
        let ended = tokio::time::timeout(wait, self.ctrd.wait(&self.unit, "")).await.is_ok();
        let _ = self.ctrd.remove(&self.unit).await;
        // What it wrote last is read to its end.
        while let Ok(line) = self.lines.recv_timeout(Duration::from_millis(300)) {
            if serde_json::from_str::<Value>(&line).map(|v| !v.is_object()).unwrap_or(true) {
                self.stray.push(line);
            }
        }
        let _ = std::fs::remove_dir_all(&self.dir);
        ended
    }
}

/// The server under check: at an endpoint, or started by the check.
enum Server {
    Endpoint(Box<Http>),
    Started(Box<Started>),
}

impl Server {
    fn started(&self) -> bool {
        matches!(self, Server::Started(_))
    }

    /// One modern request in `version`, declaring `capabilities`, waited for `wait`: the
    /// JSON-RPC answer, or what was observed in its place.
    async fn ask(&mut self, method: &str, params: Value, capabilities: &Value, version: &str, wait: Duration) -> Result<Value, String> {
        match self {
            Server::Endpoint(h) => {
                let mut one = Http::new(h.carrier().0, &h.endpoint, h.carrier().1, wait).map_err(|f| f.message)?.declaring(capabilities.clone());
                match one.modern_raw(method, &params, version).await {
                    Ok((_, Some(answer))) => Ok(answer),
                    Ok((status, None)) => Err(format!("it answered the HTTP status {status} with no JSON-RPC message")),
                    Err(f) => Err(f.message),
                }
            }
            Server::Started(s) => {
                let (params, capabilities, version) = (params, capabilities.clone(), version.to_string());
                let method = method.to_string();
                // The read blocks its thread, which is the check's own.
                tokio::task::block_in_place(|| s.request(&method, params, &capabilities, &version, wait)).ok_or_else(|| format!("it gave no answer in {} s", wait.as_secs()))
            }
        }
    }
}

impl Server {
    /// The older revision's handshake and its `tools/list`, each JSON-RPC answer where there was
    /// one (T-14).
    async fn older(&mut self, wait: Duration) -> Result<(Option<Value>, Option<Value>), String> {
        match self {
            Server::Endpoint(h) => {
                let mut one = Http::new(h.carrier().0, &h.endpoint, h.carrier().1, wait).map_err(|f| f.message)?;
                one.older_raw().await.map_err(|f| f.message)
            }
            Server::Started(s) => Ok(tokio::task::block_in_place(|| s.older(wait))),
        }
    }
}

/// T-14, from what the older revision's handshake and `tools/list` were answered, and from the
/// versions the server's `-32022` listed (T-3): it answers `initialize` at 2025-06-18 with that
/// version, lists its tools under it, and names both revisions among those it speaks.
fn older_verdict(asked: Result<(Option<Value>, Option<Value>), String>, supported: Option<&Value>) -> Verdict {
    let (opened, listed) = match asked {
        Ok(got) => got,
        Err(e) => return Verdict::Fail(format!("initialize at {OLDER}: {e}")),
    };
    let Some(opened) = opened else { return Verdict::Fail(format!("initialize at {OLDER} was given no JSON-RPC answer")) };
    if opened["result"]["protocolVersion"] != OLDER {
        return Verdict::Fail(format!("initialize at {OLDER} was answered {}, not a result whose protocolVersion is {OLDER}", said(&opened)));
    }
    match &listed {
        Some(a) if a["result"]["tools"].is_array() => {}
        Some(a) => return Verdict::Fail(format!("after the handshake at {OLDER}, tools/list was answered {}, which lists no tools", said(a))),
        None => return Verdict::Fail(format!("after the handshake at {OLDER}, tools/list was given no JSON-RPC answer")),
    }
    match supported.and_then(Value::as_array) {
        Some(s) if !(s.iter().any(|x| x == MODERN) && s.iter().any(|x| x == OLDER)) => {
            Verdict::Fail(format!("its error {UNSUPPORTED_VERSION} lists the versions {}, not both {MODERN} and {OLDER}", crate::canon::to_string(&json!(s))))
        }
        _ => Verdict::Pass,
    }
}

fn declares_tasks() -> Value {
    crate::mcp::client_capabilities()
}

fn sha256(data: &[u8]) -> String {
    crate::canon::sha256(data)
}

fn said(answer: &Value) -> String {
    let text = crate::canon::to_string(answer.get("error").or(answer.get("result")).unwrap_or(answer));
    text.chars().take(300).collect()
}

/// The check itself: every rule's verdict, in order.
async fn check(server: &mut Server, o: &Options) -> Vec<Verdict> {
    let mut v: Vec<Verdict> = vec![Verdict::Skipped("not reached".into()); RULES];
    let tasks = declares_tasks();
    let none = json!({});

    // T-1: a request of the modern revision is answered with no initialize before it.
    let listed = server.ask("tools/list", json!({}), &tasks, MODERN, REQUEST_WAIT).await;
    v[0] = match &listed {
        Ok(a) if a.get("result").is_some() => Verdict::Pass,
        Ok(a) => Verdict::Fail(format!("its first request, tools/list in {MODERN} with no initialize, was answered the error {}", said(a))),
        Err(e) => Verdict::Fail(format!("its first request, tools/list in {MODERN} with no initialize: {e}")),
    };

    // T-2: server/discover lists 2026-07-28.
    v[1] = match server.ask("server/discover", json!({}), &tasks, MODERN, REQUEST_WAIT).await {
        Ok(a) if a["result"]["supportedVersions"].as_array().is_some_and(|s| s.iter().any(|x| x == MODERN)) => Verdict::Pass,
        Ok(a) => Verdict::Fail(format!("server/discover answered {}, which lists no {MODERN} among supportedVersions", said(&a))),
        Err(e) => Verdict::Fail(format!("server/discover: {e}")),
    };

    // T-3: a request in another version is answered -32022, listing the versions it speaks.
    let other = server.ask("tools/list", json!({}), &tasks, NO_VERSION, REQUEST_WAIT).await;
    v[2] = match &other {
        Ok(a) if a["error"]["code"].as_i64() == Some(UNSUPPORTED_VERSION) && a["error"]["data"]["supported"].is_array() => Verdict::Pass,
        Ok(a) => Verdict::Fail(format!("a request in the version {NO_VERSION} was answered {}, not the error {UNSUPPORTED_VERSION} with data.supported", said(a))),
        Err(e) => Verdict::Fail(format!("a request in the version {NO_VERSION}: {e}")),
    };

    // T-14: the revision before, opened with initialize, and both revisions in its -32022. A
    // started server speaks one revision on a connection, the one its first request opened, as
    // a client's does: its handshake is made with a second start of it, once this one has ended.
    let supported = other.as_ref().ok().map(|a| a["error"]["data"]["supported"].clone());
    match server {
        Server::Started(s) => s.supported = supported,
        Server::Endpoint(_) => v[13] = older_verdict(server.older(REQUEST_WAIT).await, supported.as_ref()),
    }

    // T-4: every tool has a description and an input schema of an object.
    v[3] = match &listed {
        Ok(a) if a["result"]["tools"].is_array() => {
            let mut wrong = Vec::new();
            for t in a["result"]["tools"].as_array().into_iter().flatten() {
                let name = t["name"].as_str().unwrap_or("a tool with no name");
                if t["description"].as_str().is_none_or(|d| d.trim().is_empty()) {
                    wrong.push(format!("{name} has no description"));
                }
                if !crate::definitions::is_object_schema(&t["inputSchema"]) {
                    wrong.push(format!("{name} has the inputSchema {}, no JSON Schema whose type is object", crate::canon::to_string(&t["inputSchema"])));
                }
            }
            if wrong.is_empty() { Verdict::Pass } else { Verdict::Fail(wrong.join("; ")) }
        }
        Ok(a) => Verdict::Fail(format!("tools/list answered {}, which lists no tools", said(a))),
        Err(e) => Verdict::Fail(format!("tools/list: {e}")),
    };

    // T-13 binds a server the check started: judged once its standard input is closed.
    if !server.started() {
        v[12] = Verdict::Skipped("the server is at an endpoint, and was not started by the check".into());
    }

    // T-15 and T-16: what it brings, read as an installation reads it, with no call (11.2).
    let tools = listed.as_ref().ok().map(|a| a["result"]["tools"].clone());
    let (fifteen, sixteen) = brings(server, tools.as_ref()).await;
    v[14] = fifteen;
    v[15] = sixteen;

    let Some((tool, file)) = &o.call else {
        for r in v.iter_mut().take(12).skip(4) {
            *r = Verdict::Skipped("no --call was given, and the check makes no call it was not given".into());
        }
        return v;
    };
    let mut arguments = match std::fs::read(file).ok().and_then(|b| serde_json::from_slice::<Value>(&b).ok()).filter(Value::is_object) {
        Some(a) => a,
        None => {
            for r in v.iter_mut().take(12).skip(4) {
                *r = Verdict::Fail(format!("{file} does not hold a JSON object, the call's arguments"));
            }
            return v;
        }
    };

    // The check's own artifact, sent as the argument --artifact names (T-11, T-12).
    let mut sent: Option<String> = None;
    match &o.artifact {
        None => {
            v[10] = Verdict::Skipped("no --artifact was given".into());
            v[11] = Verdict::Skipped("no --artifact was given".into());
        }
        Some(argument) => {
            let data: Vec<u8> = (0..ARTIFACT_BYTES).map(|_| rand::random::<u8>()).collect();
            let hex = sha256(&data);
            // As a list of one where the tool's schema types the argument an array (FS-801).
            let named = json!({"artifact": format!("sha256:{hex}"), "bytes": data.len()});
            arguments[argument] = if takes_list(listed.as_ref().ok(), tool, argument) { json!([named]) } else { named };
            match server {
                Server::Endpoint(h) => v[11] = routes(h, &hex, &data).await,
                Server::Started(s) => {
                    v[11] = Verdict::Skipped("the server was started by the check: its artifacts are files, not routes".into());
                    if let Err(e) = std::fs::write(s.dir.join("artifacts").join(&hex), &data) {
                        v[10] = Verdict::Fail(format!("the check's artifact could not be written for the unit: {e}"));
                    }
                }
            }
            sent = Some(hex);
        }
    }

    // T-6: the call, declaring tasks, is answered within 30 seconds with a task.
    let key = format!("drome-tool-check-{:016x}", rand::random::<u64>());
    let params = |key: &str| crate::mcp::call_params(tool, &arguments, Some(key), None);
    let first = server.ask("tools/call", params(&key), &tasks, MODERN, RULE_WAIT).await;
    let task = match &first {
        Ok(a) if a["result"]["resultType"] == "task" => a["result"]["taskId"].as_str().map(str::to_string),
        _ => None,
    };
    let Some(task) = task else {
        // T-6 alone is observed; the rules about its task have nothing to judge.
        let (sixth, rest) = match &first {
            Ok(a) if a.get("result").is_some() => {
                let why = format!("{tool} answered the call itself, within the call: it keeps no run as a task");
                (Verdict::Skipped(why.clone()), why)
            }
            Ok(a) => (Verdict::Fail(format!("the call of {tool}, declaring tasks, was answered {}", said(a))), "the call was answered with no task".to_string()),
            Err(e) => (
                Verdict::Fail(format!("the call of {tool}, declaring tasks, was answered with no task within {} s: {e}", RULE_WAIT.as_secs())),
                "the call was answered with no task".to_string(),
            ),
        };
        v[5] = sixth;
        for r in v.iter_mut().take(10).skip(7) {
            *r = Verdict::Skipped(rest.clone());
        }
        undeclared(server, tool, &arguments, &sent, &mut v).await;
        return v;
    };
    v[5] = Verdict::Pass;

    // T-10: a working task has no lifetime.
    let working = &first.as_ref().expect("a task was answered")["result"];
    v[9] = match (working["status"].as_str(), working.get("ttlMs")) {
        (Some("working"), Some(Value::Null)) => Verdict::Pass,
        (Some("working"), ttl) => Verdict::Fail(format!("its working task has ttlMs {}, not null", ttl.map(|t| t.to_string()).unwrap_or_else(|| "absent".into()))),
        (status, _) => Verdict::Skipped(format!("its task was answered {}, not working", status.unwrap_or("with no status"))),
    };

    // T-8: the call sent again with the same key is answered with the same task.
    let again = server.ask("tools/call", params(&key), &tasks, MODERN, RULE_WAIT).await;
    let second = again.as_ref().ok().and_then(|a| a["result"]["taskId"].as_str()).map(str::to_string);
    v[7] = match (&again, &second) {
        (_, Some(id)) if *id == task => Verdict::Pass,
        (_, Some(id)) => Verdict::Fail(format!("the call sent again with the same key was answered the task {id}, not {task}: a second run")),
        (Ok(a), None) => Verdict::Fail(format!("the call sent again with the same key was answered {}, not its task {task}", said(a))),
        (Err(e), None) => Verdict::Fail(format!("the call sent again with the same key: {e}")),
    };

    // T-9: after tasks/cancel, the task is cancelled within 30 seconds.
    let cancel = |id: String| json!({"taskId": id});
    let cancelled = server.ask("tasks/cancel", cancel(task.clone()), &none, MODERN, REQUEST_WAIT).await;
    v[8] = match cancelled {
        Err(e) => Verdict::Fail(format!("tasks/cancel: {e}")),
        Ok(a) if a.get("error").is_some() => Verdict::Fail(format!("tasks/cancel was answered {}", said(&a))),
        Ok(_) => {
            let until = Instant::now() + RULE_WAIT;
            loop {
                let got = server.ask("tasks/get", cancel(task.clone()), &none, MODERN, REQUEST_WAIT).await;
                let status = got.as_ref().ok().and_then(|a| a["result"]["status"].as_str()).unwrap_or_default().to_string();
                if status == "cancelled" {
                    break Verdict::Pass;
                }
                if Instant::now() >= until {
                    break Verdict::Fail(format!("{} s after tasks/cancel its task is {}, not cancelled", RULE_WAIT.as_secs(), if status.is_empty() { "unknown".into() } else { status }));
                }
                tokio::time::sleep(Duration::from_secs(1)).await;
            }
        }
    };
    // A second run a broken T-8 started is cancelled too: the check leaves nothing running.
    if let Some(other) = second.filter(|id| *id != task) {
        let _ = server.ask("tasks/cancel", cancel(other.clone()), &none, MODERN, REQUEST_WAIT).await;
    }

    undeclared(server, tool, &arguments, &sent, &mut v).await;
    v
}

impl crate::brings::Asks for Server {
    async fn ask(&mut self, method: &str, params: Value) -> Result<Value, String> {
        Server::ask(self, method, params, &json!({}), MODERN, REQUEST_WAIT).await
    }
}

/// T-15 and T-16 (FS-891 to FS-893): the template, read and checked against the schema's
/// `toolTemplate` and the server's `tools/list`; each skill's `SKILL.md`, read and checked as
/// FS-442 has it. Each is `skipped` for a server that serves none.
async fn brings(server: &mut Server, tools: Option<&Value>) -> (Verdict, Verdict) {
    let got = crate::brings::read(server).await;
    let none = |what: &str| match &got.unlisted {
        Some(why) => Verdict::Skipped(format!("no {what} is served: {why}")),
        None => Verdict::Skipped(format!("no {what} is served: resources/list lists none")),
    };
    let admission = crate::admission::Admission::new();
    let fifteen = match &got.template {
        None => none(&format!("template, {}", crate::brings::TEMPLATE_URI)),
        Some(Err(e)) => Verdict::Fail(format!("the template {}: {e}", crate::brings::TEMPLATE_URI)),
        Some(Ok(text)) => match crate::brings::template(&admission, text, tools) {
            Ok(_) => Verdict::Pass,
            Err(e) => Verdict::Fail(e),
        },
    };
    let sixteen = if got.skills.is_empty() {
        none("skill, under skill://")
    } else {
        let wrong: Vec<String> = got.skills.iter().filter_map(|(name, files)| crate::brings::skill(name, files).err()).collect();
        if wrong.is_empty() { Verdict::Pass } else { Verdict::Fail(wrong.join("; ")) }
    };
    (fifteen, sixteen)
}

/// The call once more, with a new key and no tasks declared, for 30 s at most (T-7), on which
/// T-5 and T-11 are judged where it is answered with a result. The request is then closed.
async fn undeclared(server: &mut Server, tool: &str, arguments: &Value, sent: &Option<String>, v: &mut [Verdict]) {
    let key = format!("drome-tool-check-{:016x}", rand::random::<u64>());
    let params = crate::mcp::call_params(tool, arguments, Some(&key), None);
    let got = server.ask("tools/call", params, &json!({}), MODERN, RULE_WAIT).await;
    let no_result = |why: String, v: &mut [Verdict]| {
        v[4] = Verdict::Skipped(why.clone());
        if sent.is_some() && !matches!(v[10], Verdict::Fail(_)) {
            v[10] = Verdict::Skipped(why);
        }
    };
    match got {
        // No answer in time: no task was answered, and the closed request is cancelled.
        Err(e) => {
            v[6] = Verdict::Pass;
            no_result(format!("the call that declared no tasks had no result within {} s ({e}), and was closed", RULE_WAIT.as_secs()), v);
        }
        Ok(a) if a["result"]["resultType"] == "task" || a["result"]["taskId"].is_string() => {
            v[6] = Verdict::Fail(format!("the call that declared no tasks was answered with the task {}", a["result"]["taskId"]));
            if let Some(id) = a["result"]["taskId"].as_str() {
                let _ = server.ask("tasks/cancel", json!({"taskId": id}), &json!({}), MODERN, REQUEST_WAIT).await;
            }
            no_result("the call that declared no tasks was answered with a task, no result".into(), v);
        }
        Ok(a) if a["error"]["code"].as_i64() == Some(MISSING_CAPABILITY) => {
            let names = a["error"]["data"]["requiredCapabilities"].to_string().contains(TASKS);
            v[6] = if names { Verdict::Pass } else { Verdict::Fail(format!("the error {MISSING_CAPABILITY} does not hold the extension {TASKS} in data.requiredCapabilities: {}", said(&a))) };
            no_result(format!("the call that declared no tasks was answered the error {MISSING_CAPABILITY}, no result"), v);
        }
        Ok(a) if a.get("result").is_none() => {
            v[6] = Verdict::Pass;
            v[4] = Verdict::Fail(format!("the call that declared no tasks was answered {}: a tool's own failure is a result with isError, never a JSON-RPC error", said(&a)));
            if sent.is_some() && !matches!(v[10], Verdict::Fail(_)) {
                v[10] = Verdict::Skipped("the call that declared no tasks had no result".into());
            }
        }
        Ok(a) => {
            let result = &a["result"];
            v[6] = Verdict::Pass;
            // T-5: a call that ends in the call says it is complete.
            v[4] = match result.get("resultType") {
                Some(t) if t == "complete" => Verdict::Pass,
                other => Verdict::Fail(format!("the call was answered a result whose resultType is {}, not complete", other.map(|t| t.to_string()).unwrap_or_else(|| "absent".into()))),
            };
            // T-11: the tool read the artifact it was sent, and serves each it made.
            if let (Some(hex), false) = (sent, matches!(v[10], Verdict::Fail(_))) {
                v[10] = if result["isError"] == true {
                    // The tool refused the check's bytes: its complaint of that artifact shows
                    // that it read them; any other error fails the rule (FS-801).
                    if complains_of(result, hex) {
                        Verdict::Pass
                    } else {
                        Verdict::Fail(format!("sent the artifact sha256:{hex} as an argument, the call was answered the error {}", said(&a)))
                    }
                } else {
                    made(server, &result["structuredContent"]).await
                };
            }
        }
    }
}

/// Whether `tools/list`'s answer gives `argument` of `tool` an `inputSchema` whose type is
/// `array`: the check's artifact is then sent as a list of one.
fn takes_list(listed: Option<&Value>, tool: &str, argument: &str) -> bool {
    listed
        .and_then(|a| a["result"]["tools"].as_array())
        .and_then(|tools| tools.iter().find(|t| t["name"] == tool))
        .is_some_and(|t| t["inputSchema"]["properties"][argument]["type"] == "array")
}

/// Whether an error result carries a complaint of the artifact `hex`, in its `_meta` as
/// `drome/complaint` (FS-811).
fn complains_of(result: &Value, hex: &str) -> bool {
    result["_meta"][COMPLAINT]["artifact"].as_str() == Some(&format!("sha256:{hex}"))
}

/// T-11's second half: each artifact the result names is served, or was written, as named.
async fn made(server: &mut Server, structured: &Value) -> Verdict {
    let mut found = Vec::new();
    crate::tools::artifacts_in(structured, &mut found);
    for (hex, bytes) in found {
        let got = match server {
            Server::Endpoint(h) => {
                let (client, credential, wait) = h.carrier();
                let url = format!("{}/artifacts/{hex}", h.url().trim_end_matches('/'));
                let req = match credential {
                    Some(c) => client.get(&url).bearer_auth(c),
                    None => client.get(&url),
                };
                match tokio::time::timeout(wait, async { req.send().await?.error_for_status()?.bytes().await }).await {
                    Ok(Ok(b)) => Ok(b.to_vec()),
                    Ok(Err(e)) => Err(format!("GET {url}: {e}")),
                    Err(_) => Err(format!("GET {url}: no answer")),
                }
            }
            Server::Started(s) => std::fs::read(s.dir.join("out").join(&hex)).map_err(|e| format!("/out/{hex}: {e}")),
        };
        match got {
            Ok(data) if sha256(&data) == hex && data.len() as u64 == bytes => {}
            Ok(data) => return Verdict::Fail(format!("the artifact sha256:{hex} its result names is {} bytes whose digest is sha256:{}, not the {bytes} bytes named", data.len(), sha256(&data))),
            Err(e) => return Verdict::Fail(format!("the artifact sha256:{hex} its result names is not there: {e}")),
        }
    }
    Verdict::Pass
}

/// T-12: the artifact routes under the endpoint, with the check's artifact `data`, whose digest
/// is `hex`: `HEAD` answers 404 before it is sent and 200 after, `PUT` stores it, `GET` gives
/// its bytes, and a `PUT` whose body's digest is not its address is answered 400 and stored
/// nowhere.
async fn routes(h: &Http, hex: &str, data: &[u8]) -> Verdict {
    let (client, credential, wait) = h.carrier();
    let base = format!("{}/artifacts", h.url().trim_end_matches('/'));
    let with = |req: reqwest::RequestBuilder| match credential {
        Some(c) => req.bearer_auth(c),
        None => req,
    };
    let status = |req: reqwest::RequestBuilder| async move {
        match tokio::time::timeout(wait, with(req).send()).await {
            Ok(Ok(r)) => Ok(r.status().as_u16()),
            Ok(Err(e)) => Err(e.to_string()),
            Err(_) => Err("no answer".to_string()),
        }
    };
    let url = format!("{base}/{hex}");
    match status(client.head(&url)).await {
        Ok(404) => {}
        Ok(s) => return Verdict::Fail(format!("HEAD /artifacts/{hex} answered {s} before the artifact was sent, not 404")),
        Err(e) => return Verdict::Fail(format!("HEAD /artifacts/{hex}: {e}")),
    }
    match status(client.put(&url).header(reqwest::header::CONTENT_TYPE, "application/octet-stream").body(data.to_vec())).await {
        Ok(s) if (200..300).contains(&s) => {}
        Ok(s) => return Verdict::Fail(format!("PUT /artifacts/{hex} with its own bytes answered {s}")),
        Err(e) => return Verdict::Fail(format!("PUT /artifacts/{hex}: {e}")),
    }
    match status(client.head(&url)).await {
        Ok(200) => {}
        Ok(s) => return Verdict::Fail(format!("HEAD /artifacts/{hex} answered {s} after the artifact was stored, not 200")),
        Err(e) => return Verdict::Fail(format!("HEAD /artifacts/{hex}: {e}")),
    }
    let got = match tokio::time::timeout(wait, async { with(client.get(&url)).send().await?.error_for_status()?.bytes().await }).await {
        Ok(Ok(b)) => b,
        Ok(Err(e)) => return Verdict::Fail(format!("GET /artifacts/{hex}: {e}")),
        Err(_) => return Verdict::Fail(format!("GET /artifacts/{hex}: no answer")),
    };
    if got.as_ref() != data {
        return Verdict::Fail(format!("GET /artifacts/{hex} gave {} bytes, not the {} stored there", got.len(), data.len()));
    }
    // A body that is not what its address names: 400, and nothing stored.
    let other = sha256(b"drome tool check: no artifact has this digest");
    let wrong = format!("{base}/{other}");
    match status(client.put(&wrong).header(reqwest::header::CONTENT_TYPE, "application/octet-stream").body(vec![0u8])).await {
        Ok(400) => {}
        Ok(s) => return Verdict::Fail(format!("PUT /artifacts/{other} with a body of another digest answered {s}, not 400")),
        Err(e) => return Verdict::Fail(format!("PUT /artifacts/{other}: {e}")),
    }
    match status(client.head(&wrong)).await {
        Ok(404) => Verdict::Pass,
        Ok(s) => Verdict::Fail(format!("HEAD /artifacts/{other} answered {s} after a PUT of another digest's body: it was stored")),
        Err(e) => Verdict::Fail(format!("HEAD /artifacts/{other}: {e}")),
    }
}

fn line(n: usize, v: &Verdict) -> String {
    match v {
        Verdict::Pass => format!("T-{n} pass"),
        Verdict::Fail(what) => format!("T-{n} fail {}", what.replace('\n', " ")),
        Verdict::Skipped(why) => format!("T-{n} skipped {}", why.replace('\n', " ")),
    }
}

/// The check of a server it starts: every rule, T-13 and T-14 among them. Every unit it started
/// is gone when this returns.
async fn check_started(ctrd: &crate::containerd::Containerd, instance: &str, image: &str, o: &Options) -> Result<Vec<Verdict>, String> {
    let mut server = Server::Started(Box::new(Started::start(ctrd, instance, image, &o.command).await?));
    let mut v = check(&mut server, o).await;
    let Server::Started(s) = &mut server else { return Ok(v) };
    // T-13: nothing but messages on standard output, and an end when its input closes.
    let ended = s.end(RULE_WAIT).await;
    v[12] = match (s.stray.first(), ended) {
        (Some(l), _) => Verdict::Fail(format!("it wrote to its standard output a line that is no message: {}", l.chars().take(200).collect::<String>())),
        (None, false) => Verdict::Fail(format!("{} s after its standard input closed it had not ended", RULE_WAIT.as_secs())),
        (None, true) => Verdict::Pass,
    };
    // T-14, with a second start of the server: the handshake opens its connection.
    v[13] = match Started::start(ctrd, instance, image, &o.command).await {
        Ok(mut second) => {
            let got = tokio::task::block_in_place(|| second.older(REQUEST_WAIT));
            second.end(RULE_WAIT).await;
            older_verdict(Ok(got), s.supported.as_ref())
        }
        Err(e) => Verdict::Fail(format!("the server could not be started a second time, for the handshake at {OLDER}: {e}")),
    };
    Ok(v)
}

/// `drome tool check`: one line for each rule, and the exit status (FS-800).
pub fn run(args: &[String]) -> ExitCode {
    let Some(o) = options(args) else {
        eprintln!("usage: drome tool check <endpoint> [--call <tool> <file>] [--artifact <argument>]\n       drome tool check --image <image> [--namespace <namespace>] [--call <tool> <file>] [--artifact <argument>] -- <command>...");
        return ExitCode::from(2);
    };
    let runtime = match tokio::runtime::Builder::new_multi_thread().worker_threads(2).enable_all().build() {
        Ok(r) => r,
        Err(e) => {
            eprintln!("drome: {e}");
            return ExitCode::from(3);
        }
    };
    // A server that asks for a credential is checked with it from the environment, sent as a
    // Tool's is, to the endpoint and its artifact routes; it is never an argument, and nothing
    // here writes it (FS-800).
    let credential = std::env::var(CREDENTIAL).ok().filter(|c| !c.is_empty());
    let verdicts = runtime.block_on(async {
        match (&o.endpoint, &o.image) {
            (Some(endpoint), _) => {
                let http = Http::new(&reqwest::Client::new(), endpoint, credential.as_deref(), REQUEST_WAIT).map_err(|f| f.message)?;
                Ok(check(&mut Server::Endpoint(Box::new(http)), &o).await)
            }
            (None, Some(image)) => {
                let instance = format!("tool-check-{:08x}", rand::random::<u32>());
                let ctrd = client(&instance, image, o.namespace.as_deref()).await?;
                let verdicts = check_started(&ctrd, &instance, image, &o).await;
                // Whatever came of the check, once its servers are gone.
                if let Err(e) = ctrd.release().await {
                    eprintln!("drome: the lease of the layers the check unpacked could not be deleted, and expires within an hour: {e}");
                }
                verdicts
            }
            (None, None) => Err("no server was named".into()),
        }
    });
    let verdicts = match verdicts {
        Ok(v) => v,
        Err(e) => {
            eprintln!("drome: the server could not be checked: {e}");
            return ExitCode::from(3);
        }
    };
    let mut out = std::io::stdout().lock();
    for (i, v) in verdicts.iter().enumerate() {
        let _ = writeln!(out, "{}", line(i + 1, v));
    }
    let _ = out.flush();
    ExitCode::from(u8::from(verdicts.iter().any(|v| matches!(v, Verdict::Fail(_)))))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn args(v: &[&str]) -> Vec<String> {
        v.iter().map(|s| s.to_string()).collect()
    }

    #[test]
    fn the_check_takes_an_endpoint_or_an_image_and_its_command() {
        let o = options(&args(&["mcp://h:1/mcp"])).unwrap();
        assert_eq!((o.endpoint.as_deref(), o.call.is_none()), (Some("mcp://h:1/mcp"), true));
        let o = options(&args(&["mcp://h:1/mcp", "--call", "train", "args.json", "--artifact", "model"])).unwrap();
        assert_eq!(o.call, Some(("train".into(), "args.json".into())));
        assert_eq!(o.artifact.as_deref(), Some("model"));
        let o = options(&args(&["--image", "academia:0.8.0", "--call", "slow", "a.json", "--", "academia", "serve"])).unwrap();
        assert_eq!((o.image.as_deref(), o.command.as_slice()), (Some("academia:0.8.0"), &["academia".to_string(), "serve".to_string()][..]));
        assert_eq!(o.namespace, None);
        let o = options(&args(&["--image", "academia:0.8.0", "--namespace", "academia-ci", "--", "academia", "serve"])).unwrap();
        assert_eq!(o.namespace.as_deref(), Some("academia-ci"));
        // A namespace is an image's, and needs its name; after `--` it is the command's own.
        assert!(options(&args(&["mcp://h:1/mcp", "--namespace", "academia-ci"])).is_none());
        assert!(options(&args(&["--image", "i", "--namespace"])).is_none());
        assert_eq!(options(&args(&["--image", "i", "--", "c", "--namespace", "n"])).unwrap().namespace, None);
        for bad in [&[][..], &["a", "b"], &["--image", "i"], &["--image", "i", "x", "--", "c"], &["x", "--", "c"], &["x", "--artifact", "doc"], &["x", "--call", "t"], &["x", "--other"]] {
            assert!(options(&args(bad)).is_none(), "{bad:?}");
        }
    }

    #[test]
    fn a_rule_is_one_line() {
        assert_eq!(line(4, &Verdict::Pass), "T-4 pass");
        assert_eq!(line(4, &Verdict::Fail("probe has no\ndescription".into())), "T-4 fail probe has no description");
        assert_eq!(line(13, &Verdict::Skipped("why".into())), "T-13 skipped why");
    }

    #[test]
    fn the_artifact_is_a_list_of_one_where_the_schema_types_the_argument_an_array() {
        let listed = json!({"result": {"tools": [
            {"name": "corpus", "inputSchema": {"type": "object", "properties": {"seeds": {"type": "array"}, "kind": {"type": "string"}}}},
            {"name": "train", "inputSchema": {"type": "object", "properties": {"model": {"type": "object"}, "seeds": {"type": "object"}}}},
        ]}});
        assert!(takes_list(Some(&listed), "corpus", "seeds"));
        // Another argument, another tool's argument of that name, a tool not listed, no list.
        assert!(!takes_list(Some(&listed), "corpus", "kind"));
        assert!(!takes_list(Some(&listed), "train", "seeds"));
        assert!(!takes_list(Some(&listed), "pretrain", "seeds"));
        assert!(!takes_list(Some(&listed), "corpus", "other"));
        assert!(!takes_list(None, "corpus", "seeds"));
    }

    #[test]
    fn an_error_keeps_t_11_only_by_a_complaint_of_the_artifact_sent() {
        let hex = "ab".repeat(32);
        let complaint = |artifact: String| json!({"isError": true, "_meta": {"drome/complaint": {"artifact": artifact, "reason": "no manifest"}}});
        assert!(complains_of(&complaint(format!("sha256:{hex}")), &hex));
        // A complaint of another artifact, the digest with no prefix, a class alone, no _meta.
        assert!(!complains_of(&complaint(format!("sha256:{}", "cd".repeat(32))), &hex));
        assert!(!complains_of(&complaint(hex.clone()), &hex));
        assert!(!complains_of(&json!({"isError": true, "_meta": {"drome/class": "transient"}}), &hex));
        assert!(!complains_of(&json!({"isError": true}), &hex));
    }

    #[test]
    fn the_spec_is_the_tool_specification() {
        let text = std::str::from_utf8(SPEC).unwrap();
        assert!(text.starts_with("# drome — the tool specification"));
        for n in 1..=RULES {
            assert!(text.contains(&format!("**T-{n}.")), "T-{n}");
        }
    }
}
