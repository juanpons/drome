// SPDX-License-Identifier: Apache-2.0

//! A unit's streams (ARCHITECTURE.md, "drome's API, from area 1.16"; FUNCTIONAL-SPECS.md, 1.16,
//! FS-692 and FS-693).
//!
//! - **Kept as they arrive**: a program unit's and a Check unit's standard output and standard
//!   error come back through FIFOs of their own, each read into memory to its first 1 MiB, the
//!   rest counted (`Kept`). A cut stream ends with drome's line `drome: <n> bytes left out`.
//! - **Stored with the attempt's labels** as artifacts, each recorded by a `stream` record before
//!   the record ending the attempt, which names both under `streams`; a Check's are named by its
//!   result's `check` record.
//! - **A failure quotes standard error**: the last 20 lines, at most its last 4,096 bytes, after
//!   `drome: standard error ends:` (`quote`).
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};

use serde_json::{Value, json};

use crate::Drome;
use crate::records::Record;
use crate::runner::Attempt;

/// The most of each stream drome keeps (FS-692), as an ssh call's (FS-650).
pub const CUT: usize = 1 << 20;
/// The record kind of a kept stream.
pub const KIND: &str = "stream";
/// What a failure's reason says before the end of standard error it quotes (FS-693).
pub const QUOTED: &str = "drome: standard error ends:";
const QUOTE_LINES: usize = 20;
const QUOTE_BYTES: usize = 4096;
/// How long the end of an attempt waits for its streams' last bytes once its unit is gone.
const DRAIN: std::time::Duration = std::time::Duration::from_secs(10);

/// What a stream gathered: its first CUT bytes, and how many it saw.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Kept {
    pub kept: Vec<u8>,
    pub total: u64,
}

impl Kept {
    pub fn push(&mut self, data: &[u8]) {
        self.total += data.len() as u64;
        let room = CUT.saturating_sub(self.kept.len());
        self.kept.extend_from_slice(&data[..data.len().min(room)]);
    }

    /// Whether some of it was left out.
    pub fn cut(&self) -> bool {
        self.total > self.kept.len() as u64
    }

    /// The bytes drome stores: what it kept, and, when it was cut, its line saying how much it
    /// left out.
    pub fn stored(&self) -> Vec<u8> {
        let mut out = self.kept.clone();
        if self.cut() {
            out.extend_from_slice(format!("\ndrome: {} bytes left out\n", self.total - self.kept.len() as u64).as_bytes());
        }
        out
    }
}

/// The end of standard error a failure's reason quotes: its last 20 lines, at most its last 4,096
/// bytes, without a final line ending; None when it is empty (FS-693).
pub fn quote(stderr: &[u8]) -> Option<String> {
    let mut text = stderr;
    while let Some((b'\n' | b'\r', rest)) = text.split_last() {
        text = rest;
    }
    if text.is_empty() {
        return None;
    }
    let mut from = 0;
    let mut lines = 0;
    for (i, b) in text.iter().enumerate().rev() {
        if *b == b'\n' {
            lines += 1;
            if lines == QUOTE_LINES {
                from = i + 1;
                break;
            }
        }
    }
    let from = from.max(text.len().saturating_sub(QUOTE_BYTES));
    Some(String::from_utf8_lossy(&text[from..]).into_owned())
}

/// A reason with the end of standard error quoted after it, if there is any.
pub fn with_quote(reason: &str, stderr: &[u8]) -> String {
    match quote(stderr) {
        Some(q) => format!("{reason}\n{QUOTED}\n{q}"),
        None => reason.to_string(),
    }
}

/// The two FIFOs of a unit, made under drome's state before its task exists.
pub struct Fifos {
    pub stdout: PathBuf,
    pub stderr: PathBuf,
    readers: (std::fs::File, std::fs::File),
}

/// Makes the FIFOs a unit's task writes its streams to, opened for reading before the task
/// exists, as a Check's are.
pub fn fifos(d: &Drome, unit: &str) -> Result<Fifos, String> {
    let dir = d.state.join("units").join(unit);
    std::fs::create_dir_all(&dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    let (stdout, stderr) = (dir.join("stdout"), dir.join("stderr"));
    let out = crate::sandbox::fifo_reader(&stdout).map_err(|e| format!("{}: {e}", stdout.display()))?;
    let err = crate::sandbox::fifo_reader(&stderr).map_err(|e| format!("{}: {e}", stderr.display()))?;
    Ok(Fifos { stdout, stderr, readers: (out, err) })
}

/// The reads of a running unit's two streams.
pub struct Capture {
    out: tokio::task::JoinHandle<Kept>,
    err: tokio::task::JoinHandle<Kept>,
}

/// Starts reading both streams, once the unit's task exists and the shim holds their writing
/// ends: each to its end, kept as `Kept` keeps it.
pub fn read(f: Fifos) -> Capture {
    let (out, err) = f.readers;
    Capture { out: tokio::task::spawn_blocking(move || read_capped(out)), err: tokio::task::spawn_blocking(move || read_capped(err)) }
}

fn read_capped(f: std::fs::File) -> Kept {
    use std::os::fd::AsRawFd;
    let mut k = Kept::default();
    let fd = f.as_raw_fd();
    unsafe {
        let flags = libc::fcntl(fd, libc::F_GETFL);
        if flags >= 0 {
            libc::fcntl(fd, libc::F_SETFL, flags & !libc::O_NONBLOCK);
        }
    }
    let mut f = f;
    let mut buf = vec![0u8; 64 << 10];
    loop {
        match std::io::Read::read(&mut f, &mut buf) {
            Ok(0) => break,
            Ok(n) => k.push(&buf[..n]),
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(_) => break,
        }
    }
    k
}

impl Capture {
    /// Whether both streams end within `wait`: as they do at once once the unit's process has
    /// exited.
    pub async fn ended_within(&mut self, wait: std::time::Duration) -> bool {
        let both = async {
            while !(self.out.is_finished() && self.err.is_finished()) {
                tokio::time::sleep(std::time::Duration::from_millis(10)).await;
            }
        };
        tokio::time::timeout(wait, both).await.is_ok()
    }

    /// Both streams, once their unit is gone and they have ended, or `DRAIN` after, with what
    /// was read by then.
    pub async fn finish(self) -> (Kept, Kept) {
        let get = |h: tokio::task::JoinHandle<Kept>| async move {
            tokio::time::timeout(DRAIN, h).await.ok().and_then(|r| r.ok()).unwrap_or_default()
        };
        (get(self.out).await, get(self.err).await)
    }
}

/// How long the end of an attempt waits for its streams to end of themselves, its unit's process
/// having exited, before it removes the unit to end them.
const SETTLE: std::time::Duration = std::time::Duration::from_millis(250);

/// The captures of program units running now, by attempt.
static RUNNING: Mutex<Option<HashMap<String, Capture>>> = Mutex::new(None);

/// Holds a program attempt's capture until its end takes it.
pub fn hold(attempt: &str, c: Capture) {
    RUNNING.lock().unwrap().get_or_insert_with(HashMap::new).insert(attempt.to_string(), c);
}

/// Takes a program attempt's capture, if it has one.
pub fn take(attempt: &str) -> Option<Capture> {
    RUNNING.lock().unwrap().as_mut().and_then(|m| m.remove(attempt))
}

/// Whether the attempt's streams are being kept.
pub fn held(attempt: &str) -> bool {
    RUNNING.lock().unwrap().as_ref().is_some_and(|m| m.contains_key(attempt))
}

/// Stores both streams as artifacts carrying `labels`, and returns their `stream` records, each
/// naming `owner` (`{"attempt": ...}` or `{"check": ...}`), and `{"stdout", "stderr"}`, their
/// digests.
pub fn store(d: &Drome, labels: &crate::labels::Labels, owner: Value, out: &Kept, err: &Kept) -> Result<(Vec<Record>, Value), String> {
    let mut recs = Vec::new();
    let mut named = serde_json::Map::new();
    for (name, k) in [("stdout", out), ("stderr", err)] {
        let digest = d.store.put(&k.stored()).map_err(|e| e.to_string())?;
        crate::labels::record(&d.db, &digest, labels)?;
        let mut body = owner.clone();
        body["name"] = json!(name);
        body["digest"] = json!(digest);
        body["bytes"] = json!(k.total);
        body["cut"] = json!(k.cut());
        recs.push(Record { kind: KIND, body });
        named.insert(name.into(), json!(digest));
    }
    Ok((recs, Value::Object(named)))
}

/// At a program attempt's end: its unit is removed, so its streams end, and both are stored under
/// the attempt's labels. Their records, to append before the ending, the `streams` the ending
/// names, and standard error as kept. None for an attempt whose streams are not kept.
pub async fn settle(d: &Arc<Drome>, a: &Arc<Attempt>) -> Option<(Vec<Record>, Value, Vec<u8>)> {
    let mut capture = take(&a.id)?;
    let began = std::time::Instant::now();
    if !capture.ended_within(SETTLE).await {
        let units: Vec<String> = a.units.lock().unwrap().clone();
        for u in &units {
            if let Err(e) = crate::runner::remove_unit(d, u).await {
                d.log(format!("{}: unit {u} could not be removed: {e}", a.id));
            }
        }
    }
    let (out, err) = capture.finish().await;
    d.log(format!("{}: its streams kept, {} and {} bytes, in {} ms", a.id, out.total, err.total, began.elapsed().as_millis()));
    // What it was given it could read at any moment: its streams carry those labels as the
    // attempt's output would (FS-692).
    let given: Vec<String> = a.inputs.iter().map(|i| i.artifact.clone()).collect();
    let labels = match crate::labels::of_attempt(d, a, &given) {
        Ok(l) => l,
        Err(e) => {
            d.log(format!("{}: its streams' labels could not be read: {e}", a.id));
            return None;
        }
    };
    match store(d, &labels, json!({"attempt": a.id}), &out, &err) {
        Ok((recs, named)) => Some((recs, named, err.kept)),
        Err(e) => {
            d.log(format!("{}: its streams could not be stored: {e}", a.id));
            None
        }
    }
}

/// A Check unit's streams, by unit, from its run until its result is recorded.
static CHECKS: Mutex<Option<HashMap<String, (Kept, Kept)>>> = Mutex::new(None);

/// Keeps what a Check's unit wrote, until its result is recorded (FS-692).
pub fn keep_check(unit: &str, out: &[u8], err: &[u8]) {
    let (mut o, mut e) = (Kept::default(), Kept::default());
    o.push(out);
    e.push(err);
    CHECKS.lock().unwrap().get_or_insert_with(HashMap::new).insert(unit.to_string(), (o, e));
}

/// Drops what a Check's unit wrote, for a Check whose result names no streams.
pub fn forget_check(unit: &str) {
    if let Some(m) = CHECKS.lock().unwrap().as_mut() {
        m.remove(unit);
    }
}

/// The `stream` records of the Check `check` that ran in `unit`, its streams stored under the
/// labels of what it judged, the attempt's, and the `streams` its result names; None for a Check
/// that ran in no unit of its own.
pub fn of_check(d: &Drome, a: &Attempt, check: &str, unit: &str) -> Result<Option<(Vec<Record>, Value)>, String> {
    let Some((out, err)) = CHECKS.lock().unwrap().as_mut().and_then(|m| m.remove(unit)) else { return Ok(None) };
    let given: Vec<String> = a.inputs.iter().map(|i| i.artifact.clone()).collect();
    let labels = crate::labels::of_attempt(d, a, &given)?;
    store(d, &labels, json!({"check": check, "unit": unit}), &out, &err).map(Some)
}

/// Where a unit's FIFOs are, removed with it.
pub fn dir(d: &Drome, unit: &str) -> PathBuf {
    d.state.join("units").join(unit)
}

/// Removes a unit's FIFOs, once it is gone.
pub fn remove(path: &Path) {
    let _ = std::fs::remove_dir_all(path);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_stream_keeps_its_first_mib_and_says_how_much_it_left_out() {
        let mut k = Kept::default();
        k.push(b"M-OUT");
        k.push(&vec![b'a'; 3 << 20]);
        assert_eq!(k.kept.len(), CUT);
        assert!(k.cut());
        let s = k.stored();
        assert!(s.starts_with(b"M-OUTa"));
        assert!(String::from_utf8_lossy(&s[CUT..]).contains(&format!("drome: {} bytes left out", 5 + (3 << 20) - CUT)));
        let mut small = Kept::default();
        small.push(b"M-ERR");
        assert_eq!(small.stored(), b"M-ERR");
    }

    #[test]
    fn a_quote_is_the_last_20_lines_at_most_4096_bytes() {
        let lines: String = (1..=30).map(|i| format!("line {i}\n")).collect();
        let want: Vec<String> = (11..=30).map(|i| format!("line {i}")).collect();
        assert_eq!(quote(lines.as_bytes()).unwrap(), want.join("\n"));
        let long = format!("{}\n", "x".repeat(10240));
        assert_eq!(quote(long.as_bytes()).unwrap(), "x".repeat(4096));
        assert_eq!(quote(b""), None);
        assert_eq!(with_quote("r", b""), "r");
        assert_eq!(with_quote("r", b"e\n"), format!("r\n{QUOTED}\ne"));
    }
}
