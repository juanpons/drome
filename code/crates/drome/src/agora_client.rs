// SPDX-License-Identifier: Apache-2.0

//! drome as a client of the agora (ARCHITECTURE.md, "drome as its client (area 10.10)";
//! FUNCTIONAL-SPECS.md, 10.10, FS-823 to FS-831).
//!
//! - **drome's own agora** (FS-823) is the binary `agora` found beside `drome`, started when
//!   drome serves, on `127.0.0.1` at a port drome picks, its state `<drome's state>/agora`, and
//!   stopped with drome. drome is its one participant, `drome`, an admin that vouches, made at
//!   the first start; its token is kept in `<drome's state>/agora-token`, readable by drome
//!   alone. It is not a unit and not a Tool. A thread of its own starts it, waits on it, and
//!   starts it again if it ends while drome serves; the process is told to end when that thread
//!   does, so a drome that is killed leaves none behind. The agora takes a port of its own
//!   choosing and says on its standard output that it listens there: drome reads that line, and
//!   makes no connection of its own to find out.
//! - **Every call** is made with drome's tool client (mcp.rs): the modern revision, a
//!   participant's token as the bearer, a post's key as `drome/idempotencyKey`. What an agora
//!   answers is a result, one of area 10.9's refusals, or a failure: an agora that cannot be
//!   reached, or that answers an error that is no refusal, is `agora-not-reached`, and one whose
//!   task asks for input has its task cancelled and is `agora-asked-input` (FS-827).
use std::io::Write;
use std::os::unix::fs::OpenOptionsExt;
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicI32, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use serde_json::{Value, json};

use crate::Drome;
use crate::mcp::{Failure, Http};

pub const NOT_REACHED: &str = "agora-not-reached";
pub const ASKED_INPUT: &str = "agora-asked-input";
/// drome's participant at its own agora.
pub const OWN_PARTICIPANT: &str = "drome";
/// The refusals of area 10.9, the words an error result's text begins with.
pub const REFUSALS: [&str; 5] = ["not-joined", "not-found", "not-admin", "not-vouching", "message-too-long"];
/// How long one request to an agora may go unanswered.
const REQUEST_WAIT: Duration = Duration::from_secs(30);
/// The longest a read is asked to be held by an agora that keeps no task: within a request's wait.
const HELD_SECONDS: u64 = 20;
const LEAST_POLL_MS: u64 = 100;
const MOST_POLL_MS: u64 = 1000;
const START_WAIT: Duration = Duration::from_secs(30);
const STOP_WAIT: Duration = Duration::from_secs(10);

// --- drome's own agora

/// The agora drome started.
pub struct Own {
    /// `mcp://127.0.0.1:<port>/mcp`.
    pub endpoint: String,
    /// drome's token there.
    pub token: String,
    /// The version of the binary drome starts, as `GET /v0/build` gives it.
    pub version: String,
    pid: Arc<AtomicI32>,
    stopping: Arc<AtomicBool>,
    keeper: Mutex<Option<std::thread::JoinHandle<()>>>,
}

fn binary() -> Result<PathBuf, String> {
    let exe = std::env::current_exe().map_err(|e| format!("drome's own path: {e}"))?;
    let beside = exe.parent().map(|p| p.join("agora")).ok_or("drome's own path has no directory")?;
    if !beside.is_file() {
        return Err(format!("no agora binary beside drome, at {}: drome starts its agora from there", beside.display()));
    }
    Ok(beside)
}

fn version_of(bin: &Path) -> Result<String, String> {
    let out = std::process::Command::new(bin).arg("--version").stdin(std::process::Stdio::null()).output().map_err(|e| format!("{} --version: {e}", bin.display()))?;
    let text = String::from_utf8_lossy(&out.stdout);
    match text.split_whitespace().last() {
        Some(v) if out.status.success() => Ok(v.to_string()),
        _ => Err(format!("{} --version wrote {:?}", bin.display(), text.trim())),
    }
}

/// drome's token at its own agora: read from where it is kept, or made with the participant,
/// at the first start.
fn own_token(bin: &Path, state: &Path, agora_state: &Path) -> Result<String, String> {
    let kept = state.join("agora-token");
    if let Ok(token) = std::fs::read_to_string(&kept) {
        if !token.trim().is_empty() {
            return Ok(token.trim().to_string());
        }
    }
    let out = std::process::Command::new(bin)
        .args(["participant", "add", OWN_PARTICIPANT, "--admin", "--vouches", "--state"])
        .arg(agora_state)
        .stdin(std::process::Stdio::null())
        .output()
        .map_err(|e| format!("{} participant add: {e}", bin.display()))?;
    let token = String::from_utf8_lossy(&out.stdout).trim().to_string();
    if !out.status.success() || token.is_empty() {
        return Err(format!("drome's participant could not be made at its agora: {}", String::from_utf8_lossy(&out.stderr).trim()));
    }
    let mut f = std::fs::OpenOptions::new().write(true).create(true).truncate(true).mode(0o600).open(&kept).map_err(|e| format!("{}: {e}", kept.display()))?;
    f.write_all(token.as_bytes()).and_then(|_| f.sync_all()).map_err(|e| format!("{}: {e}", kept.display()))?;
    Ok(token)
}

fn spawn(bin: &Path, port: u16, agora_state: &Path) -> std::io::Result<std::process::Child> {
    let mut cmd = std::process::Command::new(bin);
    cmd.args(["serve", "--http", &format!("127.0.0.1:{port}"), "--state"]).arg(agora_state).stdin(std::process::Stdio::null()).stdout(std::process::Stdio::piped());
    // Told to end when the thread that started it does: with drome, however drome ends.
    unsafe {
        cmd.pre_exec(|| {
            if libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGTERM) != 0 {
                return Err(std::io::Error::last_os_error());
            }
            Ok(())
        });
    }
    cmd.spawn()
}

/// The port the agora says it listens at, on its standard output, once it does: `listening
/// 127.0.0.1:<port>`. None if it says nothing within the wait, or ends. What it writes there
/// afterwards is read and dropped, so that it never waits on a full pipe.
fn listening(child: &mut std::process::Child) -> Option<u16> {
    use std::io::BufRead;
    let out = child.stdout.take()?;
    let (tx, rx) = std::sync::mpsc::channel::<String>();
    std::thread::spawn(move || {
        for line in std::io::BufReader::new(out).lines() {
            let Ok(line) = line else { break };
            let _ = tx.send(line);
        }
    });
    let until = std::time::Instant::now() + START_WAIT;
    loop {
        let line = rx.recv_timeout(until.saturating_duration_since(std::time::Instant::now())).ok()?;
        if let Some(port) = line.strip_prefix("listening ").and_then(|a| a.trim().rsplit(':').next()).and_then(|p| p.parse().ok()) {
            return Some(port);
        }
    }
}

impl Own {
    /// Starts drome's own agora over `state`, and gives it once it answers.
    pub fn start(state: &Path) -> Result<Own, String> {
        let bin = binary()?;
        let version = version_of(&bin)?;
        let agora_state = state.join("agora");
        let token = own_token(&bin, state, &agora_state)?;
        let pid = Arc::new(AtomicI32::new(0));
        let stopping = Arc::new(AtomicBool::new(false));
        let (tx, rx) = std::sync::mpsc::channel::<Result<u16, String>>();
        let keeper = std::thread::Builder::new()
            .name("agora".into())
            .spawn({
                let (pid, stopping) = (pid.clone(), stopping.clone());
                move || {
                    let mut tx = Some(tx);
                    let mut port = 0u16;
                    let mut tries = 0;
                    while !stopping.load(Ordering::SeqCst) {
                        // A port of its own choosing at first, and the same port again once it
                        // has listened there: a Conversation's calls go on finding it.
                        let mut child = match spawn(&bin, port, &agora_state) {
                            Ok(c) => c,
                            Err(e) => {
                                if let Some(t) = tx.take() {
                                    let _ = t.send(Err(format!("{} serve: {e}", bin.display())));
                                    return;
                                }
                                eprintln!("{} drome: its agora could not be started again: {e}", crate::db::now());
                                std::thread::sleep(Duration::from_secs(1));
                                continue;
                            }
                        };
                        pid.store(child.id() as i32, Ordering::SeqCst);
                        let heard = listening(&mut child);
                        if tx.is_some() {
                            if let Some(p) = heard {
                                port = p;
                                let _ = tx.take().map(|t| t.send(Ok(port)));
                            } else {
                                let _ = child.kill();
                                let _ = child.wait();
                                tries += 1;
                                if tries >= 3 {
                                    let _ = tx.take().map(|t| t.send(Err(format!("{} serve did not say it listens on 127.0.0.1 within {} s", bin.display(), START_WAIT.as_secs()))));
                                    return;
                                }
                                continue;
                            }
                        }
                        let ended = child.wait();
                        pid.store(0, Ordering::SeqCst);
                        // Whoever stops drome may tell its whole group to end at once: a moment,
                        // for drome to say it is stopping, before the agora is started again.
                        std::thread::sleep(Duration::from_millis(500));
                        if stopping.load(Ordering::SeqCst) {
                            return;
                        }
                        eprintln!("{} drome: its agora ended ({ended:?}) while drome serves: starting it again", crate::db::now());
                        std::thread::sleep(Duration::from_millis(500));
                    }
                }
            })
            .map_err(|e| format!("the agora's thread: {e}"))?;
        let port = rx.recv().map_err(|_| "the agora's thread ended before the agora answered".to_string())??;
        Ok(Own { endpoint: format!("mcp://127.0.0.1:{port}/mcp"), token, version, pid, stopping, keeper: Mutex::new(Some(keeper)) })
    }

    /// drome is stopping: an agora that ends from now on, told to by whoever stops drome and
    /// its group, is not started again.
    pub fn closing(&self) {
        self.stopping.store(true, Ordering::SeqCst);
    }

    /// `stop`, from an async task: the wait sleeps on the runtime's timer rather than its thread,
    /// so that the clean-ups and removals still going on run meanwhile (fixes-21).
    pub async fn stop_async(&self) {
        self.stopping.store(true, Ordering::SeqCst);
        let signal = |sig: i32| {
            let pid = self.pid.load(Ordering::SeqCst);
            if pid > 0 {
                unsafe { libc::kill(pid, sig) };
            }
        };
        signal(libc::SIGTERM);
        let Some(keeper) = self.keeper.lock().unwrap().take() else { return };
        let until = std::time::Instant::now() + STOP_WAIT;
        while !keeper.is_finished() && std::time::Instant::now() < until {
            tokio::time::sleep(Duration::from_millis(20)).await;
        }
        if !keeper.is_finished() {
            signal(libc::SIGKILL);
        }
        // Ended, or killed: its thread returns once it has seen the agora go.
        let _ = tokio::task::spawn_blocking(move || keeper.join()).await;
    }

    /// Stops it, with drome (FS-823): told to end, waited for, and killed if it does not.
    pub fn stop(&self) {
        self.stopping.store(true, Ordering::SeqCst);
        let signal = |sig: i32| {
            let pid = self.pid.load(Ordering::SeqCst);
            if pid > 0 {
                unsafe { libc::kill(pid, sig) };
            }
        };
        signal(libc::SIGTERM);
        let Some(keeper) = self.keeper.lock().unwrap().take() else { return };
        let until = std::time::Instant::now() + STOP_WAIT;
        while !keeper.is_finished() && std::time::Instant::now() < until {
            std::thread::sleep(Duration::from_millis(20));
        }
        if !keeper.is_finished() {
            signal(libc::SIGKILL);
        }
        let _ = keeper.join();
    }
}

impl Drop for Own {
    fn drop(&mut self) {
        self.stop();
    }
}

// --- a call

/// Where a Conversation is held, and as whom drome calls there.
#[derive(Clone, Debug)]
pub struct Place {
    pub endpoint: String,
    pub token: Option<String>,
    /// The conversation's name at that agora.
    pub name: String,
    /// The Conversation, as drome names it.
    pub conversation: String,
}

/// Why a call to an agora came to nothing.
#[derive(Clone, Debug)]
pub enum Fail {
    NotReached(String),
    AskedInput(String),
}

impl Fail {
    /// How the attempt whose post, push or wait it was ends (FS-827): its class and its reason,
    /// naming the Conversation.
    pub fn ends(&self, place: &Place) -> (&'static str, String) {
        match self {
            Fail::NotReached(why) => ("transient", format!("{NOT_REACHED}: the agora of the Conversation {}, {}, was not reached: {why}", place.conversation, place.endpoint)),
            Fail::AskedInput(why) => ("policy", format!("{ASKED_INPUT}: the agora of the Conversation {}, {}, asked for input, which drome answers for no agora: {why}", place.conversation, place.endpoint)),
        }
    }

    pub fn text(&self, place: &Place) -> String {
        self.ends(place).1
    }
}

/// What a tool of the agora answered.
#[derive(Clone, Debug)]
pub enum Answer {
    /// Its `structuredContent`.
    Done(Value),
    /// One of area 10.9's refusals: its word, its text, and what it gave beside.
    Refused { word: String, text: String, structured: Value },
    /// A task it keeps: its id and how often it asks to be asked.
    Task { id: String, poll_ms: u64 },
}

fn client(d: &Drome, p: &Place) -> Result<Http, Fail> {
    Http::new(&d.http, &p.endpoint, p.token.as_deref(), REQUEST_WAIT).map_err(|f| Fail::NotReached(f.message))
}

fn text_of(result: &Value) -> String {
    result["content"].as_array().into_iter().flatten().filter_map(|c| c["text"].as_str()).collect::<Vec<_>>().join("\n")
}

fn structured(result: &Value) -> Value {
    match result.get("structuredContent") {
        Some(s) if s.is_object() => s.clone(),
        _ => serde_json::from_str::<Value>(&text_of(result)).ok().filter(Value::is_object).unwrap_or(json!({})),
    }
}

/// A `tools/call` result as an answer: a result, a refusal of area 10.9, or a task; an error
/// result that is no refusal is a failure (FS-827).
fn answer_of(tool: &str, result: &Value) -> Result<Answer, Fail> {
    if result["resultType"] == "task" {
        let Some(id) = result["taskId"].as_str() else { return Err(Fail::NotReached(format!("{tool} was answered a task with no taskId"))) };
        return Ok(Answer::Task { id: id.to_string(), poll_ms: result["pollIntervalMs"].as_u64().unwrap_or(MOST_POLL_MS) });
    }
    if result["isError"] == true {
        let text = text_of(result);
        let word = text.split_whitespace().next().unwrap_or_default().trim_end_matches([':', ',', '.']).to_string();
        if REFUSALS.contains(&word.as_str()) {
            return Ok(Answer::Refused { word, text, structured: structured(result) });
        }
        return Err(Fail::NotReached(format!("{tool} was answered an error that is no refusal of an agora: {}", text.chars().take(300).collect::<String>())));
    }
    Ok(Answer::Done(structured(result)))
}

async fn tool_on(h: &mut Http, tool: &str, arguments: Value, key: Option<&str>) -> Result<Answer, Fail> {
    let got = h.request("tools/call", crate::mcp::call_params(tool, &arguments, key, None)).await;
    let answer = got.map_err(|f: Failure| Fail::NotReached(f.message))?;
    match answer.get("result") {
        Some(result) => answer_of(tool, result),
        None => Err(Fail::NotReached(format!("{tool} was answered the error {}", crate::canon::to_string(&answer["error"]).chars().take(300).collect::<String>()))),
    }
}

/// One call of the agora's `tool` at `p`.
pub async fn tool(d: &Drome, p: &Place, tool: &str, arguments: Value, key: Option<&str>) -> Result<Answer, Fail> {
    tool_on(&mut client(d, p)?, tool, arguments, key).await
}

fn refused(tool: &str, word: &str, text: &str) -> Fail {
    Fail::NotReached(format!("{tool} was refused {word}: {text}"))
}

/// The Conversation created at its agora, or joined where it exists (FS-824): drome's participant
/// name there, as the join answers it, where it does.
pub async fn ensure(d: &Drome, p: &Place, max_bytes: Option<u64>) -> Result<Option<String>, Fail> {
    let mut h = client(d, p)?;
    let mut create = json!({"name": p.name});
    if let Some(max) = max_bytes {
        create["maxBytes"] = json!(max);
    }
    // Created by an admin, there already, or not this participant's to create: joined all the same.
    tool_on(&mut h, "create", create, None).await?;
    match tool_on(&mut h, "join", json!({"conversation": p.name}), None).await? {
        Answer::Done(s) => Ok(s["participant"].as_str().map(str::to_string)),
        Answer::Refused { word, text, .. } => Err(refused("join", &word, &text)),
        Answer::Task { .. } => Err(Fail::NotReached("join was answered a task".into())),
    }
}

/// What a post came to: the number the agora gave it, or the agora's refusal of it.
pub enum Posted {
    Seq(u64),
    Refused { word: String, text: String, structured: Value },
}

/// One `post` (FS-825): the text, in whose name, and the key under which it is posted once. A
/// conversation the agora no longer holds, or that drome's participant is no longer joined to,
/// is made and joined again, once.
pub async fn post(d: &Drome, p: &Place, text: &str, as_: &str, key: &str, max_bytes: Option<u64>) -> Result<Posted, Fail> {
    let arguments = json!({"conversation": p.name, "text": text, "as": as_});
    let mut again = false;
    loop {
        match tool(d, p, "post", arguments.clone(), Some(key)).await? {
            Answer::Done(s) => return s["seq"].as_u64().map(Posted::Seq).ok_or_else(|| Fail::NotReached(format!("post was answered {}, with no seq", crate::canon::to_string(&s)))),
            Answer::Refused { word, .. } if !again && (word == "not-joined" || word == "not-found") => {
                again = true;
                ensure(d, p, max_bytes).await?;
            }
            Answer::Refused { word, text, structured } => return Ok(Posted::Refused { word, text, structured }),
            Answer::Task { .. } => return Err(Fail::NotReached("post was answered a task".into())),
        }
    }
}

/// The agora's messages of the conversation above `after`, as it gives them (FS-826).
pub async fn messages(d: &Drome, p: &Place, after: u64, max_bytes: Option<u64>) -> Result<Vec<Value>, Fail> {
    let arguments = json!({"conversation": p.name, "after": after});
    let mut again = false;
    loop {
        match tool(d, p, "messages", arguments.clone(), None).await? {
            Answer::Done(s) => return s["messages"].as_array().cloned().ok_or_else(|| Fail::NotReached(format!("messages was answered {}, with no messages", crate::canon::to_string(&s).chars().take(200).collect::<String>()))),
            Answer::Refused { word, .. } if !again && (word == "not-joined" || word == "not-found") => {
                again = true;
                ensure(d, p, max_bytes).await?;
            }
            Answer::Refused { word, text, .. } => return Err(refused("messages", &word, &text)),
            Answer::Task { .. } => return Err(Fail::NotReached("messages with no wait was answered a task".into())),
        }
    }
}

/// One `erase` (FS-830). A message the agora does not hold is erased there already.
pub async fn erase(d: &Drome, p: &Place, seq: u64) -> Result<(), Fail> {
    match tool(d, p, "erase", json!({"conversation": p.name, "seq": seq}), None).await? {
        Answer::Done(_) => Ok(()),
        Answer::Refused { word, .. } if word == "not-found" => Ok(()),
        Answer::Refused { word, text, .. } => Err(refused("erase", &word, &text)),
        Answer::Task { .. } => Err(Fail::NotReached("erase was answered a task".into())),
    }
}

/// A read that waits, as it stands at one agora.
struct Waiting {
    place: Place,
    http: Http,
    task: Option<(String, u64)>,
}

async fn cancel(w: &mut Waiting) {
    if let Some((id, _)) = w.task.take() {
        let _ = w.http.request("tasks/cancel", json!({"taskId": id})).await;
    }
}

/// Waits for a message above `after` in one of the conversations `at`, each a `messages` call
/// with `wait`, kept by its agora as a task (FS-828): returns once one of them has something,
/// when `left` gives no time more, or when `stop` says its waiter is gone; the tasks still kept
/// are cancelled. A task that asks for input is cancelled, and fails the wait (FS-827). What
/// came is read by the caller, as any read is.
pub async fn wait_any(d: &Drome, at: &[(Place, u64)], left: &(dyn Fn() -> Duration + Sync), stop: &(dyn Fn() -> bool + Sync)) -> Result<(), (Fail, Place)> {
    // Nowhere to wait: its time passes, and its caller looks again.
    if at.is_empty() {
        tokio::time::sleep(Duration::from_millis(MOST_POLL_MS).min(left())).await;
        return Ok(());
    }
    let mut waiting: Vec<Waiting> = Vec::new();
    let mut outcome = Ok(());
    let mut came = false;
    for (place, after) in at {
        let seconds = left().as_secs().clamp(1, HELD_SECONDS);
        let mut w = Waiting { place: place.clone(), http: client(d, place).map_err(|f| (f, place.clone()))?, task: None };
        let asked = tool_on(&mut w.http, "messages", json!({"conversation": place.name, "after": after, "wait": seconds}), None).await;
        match asked {
            Ok(Answer::Task { id, poll_ms }) => {
                w.task = Some((id, poll_ms));
                waiting.push(w);
            }
            // Answered in the call: with what came, or, held to its end, with nothing.
            Ok(Answer::Done(_)) => {
                came = true;
                break;
            }
            Ok(Answer::Refused { word, text, .. }) => {
                outcome = Err((refused("messages", &word, &text), place.clone()));
                break;
            }
            Err(f) => {
                outcome = Err((f, place.clone()));
                break;
            }
        }
    }
    while outcome.is_ok() && !came && !waiting.is_empty() {
        if stop() || left().is_zero() {
            break;
        }
        let poll = waiting.iter().filter_map(|w| w.task.as_ref().map(|t| t.1)).min().unwrap_or(MOST_POLL_MS).clamp(LEAST_POLL_MS, MOST_POLL_MS);
        tokio::time::sleep(Duration::from_millis(poll).min(left())).await;
        for w in waiting.iter_mut() {
            let Some((id, _)) = w.task.clone() else { continue };
            let got = match w.http.request("tasks/get", json!({"taskId": id})).await {
                Ok(a) => a,
                Err(f) => {
                    w.task = None;
                    outcome = Err((Fail::NotReached(f.message), w.place.clone()));
                    break;
                }
            };
            match got["result"]["status"].as_str() {
                Some("working") => {}
                Some("completed") => {
                    w.task = None;
                    came = true;
                    break;
                }
                Some("input_required") => {
                    cancel(w).await;
                    outcome = Err((Fail::AskedInput(format!("its task {id} stands at input_required: the task was cancelled")), w.place.clone()));
                    break;
                }
                other => {
                    w.task = None;
                    let what = match (other, got.get("error")) {
                        (Some(status), _) => format!("its task {id} is {status}, which drome did not ask for"),
                        (None, Some(e)) => format!("asking about its task {id} answered the error {}", crate::canon::to_string(e)),
                        (None, None) => format!("asking about its task {id} answered no status"),
                    };
                    outcome = Err((Fail::NotReached(what), w.place.clone()));
                    break;
                }
            }
        }
    }
    for w in waiting.iter_mut() {
        cancel(w).await;
    }
    outcome
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_answer_is_a_result_a_refusal_or_a_task_and_any_other_error_a_failure() {
        let done = json!({"resultType": "complete", "content": [{"type": "text", "text": "{\"seq\":3}"}], "structuredContent": {"seq": 3}, "isError": false});
        assert!(matches!(answer_of("post", &done), Ok(Answer::Done(s)) if s["seq"] == 3));
        // A result whose object is its text alone is read from there.
        let text_only = json!({"content": [{"type": "text", "text": "{\"seq\":4}"}]});
        assert!(matches!(answer_of("post", &text_only), Ok(Answer::Done(s)) if s["seq"] == 4));
        let refusal = json!({"content": [{"type": "text", "text": "message-too-long: the text is 11 bytes"}], "structuredContent": {"bytes": 11, "maxBytes": 10}, "isError": true});
        assert!(matches!(answer_of("post", &refusal), Ok(Answer::Refused { word, structured, .. }) if word == "message-too-long" && structured["maxBytes"] == 10));
        let other = json!({"content": [{"type": "text", "text": "the disk is full"}], "isError": true});
        assert!(matches!(answer_of("post", &other), Err(Fail::NotReached(why)) if why.contains("the disk is full")));
        let task = json!({"resultType": "task", "taskId": "t1", "status": "working", "pollIntervalMs": 250});
        assert!(matches!(answer_of("messages", &task), Ok(Answer::Task { id, poll_ms: 250 }) if id == "t1"));
    }

    #[test]
    fn a_failure_ends_its_attempt_naming_the_conversation() {
        let p = Place { endpoint: "mcp://127.0.0.1:9/mcp".into(), token: None, name: "c1".into(), conversation: "c1".into() };
        let (class, reason) = Fail::NotReached("connection refused".into()).ends(&p);
        assert_eq!(class, "transient");
        assert!(reason.starts_with("agora-not-reached") && reason.contains("c1") && reason.contains("127.0.0.1:9"));
        let (class, reason) = Fail::AskedInput("its task t1 stands at input_required".into()).ends(&p);
        assert_eq!(class, "policy");
        assert!(reason.starts_with("agora-asked-input") && reason.contains("c1"));
    }
}
