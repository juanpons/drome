// SPDX-License-Identifier: Apache-2.0

//! A unit that stands at its memory limit (area 7.13, FS-738 to FS-741; ARCHITECTURE.md, "drome's
//! API, from area 7.13").
//!
//! A unit whose GPU's buffers count against its memory limit is not killed at the limit: its
//! driver's work times out and its program hangs (issue #302). So, for each running attempt that
//! declares `memoryMiB`, drome reads the unit's cgroup every 10 seconds on the durable clock and
//! after each move of that clock: `memory.max`; `anon` + `shmem` from `memory.stat`, what the
//! kernel cannot take back with no swap; `max` from `memory.events`; `memory.peak`. A reading is
//! **at the limit** when `anon` + `shmem` is at least 95% of `memory.max` and `max` is higher than
//! at the reading before; the unit has **stood at its limit for 60 seconds** when every reading
//! over 60 seconds was at it. Then drome raises one question about the attempt, `<attempt>-memory`,
//! routed as a request to the session is: `wait` leaves the attempt running and asks no more,
//! `end` ends it `budget` as one past its limit. The attempt is never ended unasked.
//!
//! An attempt stopped at its run-time limit records `memory` (FS-741) from what was last read here.

use std::collections::BTreeMap;
use std::sync::atomic::Ordering;
use std::sync::{Arc, Mutex};
use std::time::{Duration, SystemTime};

use serde_json::{Value, json};

use crate::Drome;
use crate::db::QuestionRow;
use crate::records::{Answer, Closed, Kind, Names, UnitEvent};
use crate::runner::{Attempt, Ending, Ev};

/// The question's `raisedBy`.
pub const RAISED_BY: &str = "memory";
/// The options it offers.
pub const WAIT: &str = "wait";
pub const END: &str = "end";
/// How long a unit stands at its limit before drome asks.
pub const STANDING: Duration = Duration::from_secs(60);
/// How often the unit is read, on the durable clock.
const EVERY: Duration = Duration::from_secs(10);
/// The share of the limit that the kernel cannot take back, at and above which a unit is at it.
const SHARE: f64 = 0.95;
/// A move of the durable clock larger than this between two looks is an advance: read then.
const JUMP: Duration = Duration::from_secs(1);
const MIB: u64 = 1 << 20;

/// One reading of a unit's cgroup, in bytes, and its count of times at the limit.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Reading {
    /// `memory.max`.
    pub max: u64,
    /// `memory.current`.
    pub current: u64,
    /// `anon` + `shmem`: what the kernel cannot take back with no swap.
    pub held: u64,
    /// `max` of `memory.events`.
    pub events: u64,
    /// `memory.peak`, when it can be read.
    pub peak: Option<u64>,
}

/// Whether `r` is at the limit, `before` being the reading before it.
pub fn at_limit(r: &Reading, before: &Reading) -> bool {
    r.max > 0 && r.held as f64 >= SHARE * r.max as f64 && r.events > before.events
}

/// What the seam `unit-memory` has drome read of a unit (test builds only).
#[derive(Clone, Copy, Debug, PartialEq)]
enum Seam {
    AtLimit,
    FileCache,
}

static SEAM: Mutex<BTreeMap<String, Seam>> = Mutex::new(BTreeMap::new());

/// A test build's seam `unit-memory`: `unit`'s cgroup read as `reading` from now on, `at-limit`,
/// `file-cache`, or null for the cgroup as it is.
#[cfg(feature = "test-seams")]
pub fn seam(unit: &str, reading: Option<&str>) -> Result<(), String> {
    let mut seams = SEAM.lock().unwrap();
    match reading {
        None => {
            seams.remove(unit);
        }
        Some("at-limit") => {
            seams.insert(unit.to_string(), Seam::AtLimit);
        }
        Some("file-cache") => {
            seams.insert(unit.to_string(), Seam::FileCache);
        }
        Some(other) => return Err(format!("a reading is at-limit, file-cache or null, not {other:?}")),
    }
    Ok(())
}

fn cgroup(unit: &str, file: &str) -> Option<String> {
    std::fs::read_to_string(format!("/sys/fs/cgroup/drome/{unit}/{file}")).ok()
}

fn number(text: Option<String>) -> Option<u64> {
    text.and_then(|t| t.trim().parse().ok())
}

fn field(text: &str, name: &str) -> Option<u64> {
    text.lines().find_map(|l| l.strip_prefix(name)?.strip_prefix(' ')).and_then(|v| v.trim().parse().ok())
}

/// The unit's cgroup as it is, `limit` standing for a `memory.max` that cannot be read (`max`
/// when it sets none). Figures that cannot be read are 0.
fn read_cgroup(unit: &str, limit: u64) -> Reading {
    let stat = cgroup(unit, "memory.stat").unwrap_or_default();
    let events = cgroup(unit, "memory.events").unwrap_or_default();
    Reading {
        max: number(cgroup(unit, "memory.max")).unwrap_or(limit),
        current: number(cgroup(unit, "memory.current")).unwrap_or(0),
        held: field(&stat, "anon").unwrap_or(0) + field(&stat, "shmem").unwrap_or(0),
        events: field(&events, "max").unwrap_or(0),
        peak: number(cgroup(unit, "memory.peak")),
    }
}

/// A reading of `unit`, whose limit is `limit` bytes, after `before`: the seam's, while it is set
/// for the unit, else the cgroup's.
pub fn read(unit: &str, limit: u64, before: &Reading) -> Reading {
    let seam = SEAM.lock().unwrap().get(unit).copied();
    match seam {
        None => read_cgroup(unit, limit),
        Some(s) => {
            let held = if s == Seam::AtLimit { limit } else { limit / 2 };
            Reading { max: limit, current: limit, held, events: before.events + 1, peak: Some(limit) }
        }
    }
}

/// What was last read of an attempt's unit.
#[derive(Clone, Copy, Debug, Default)]
struct Watched {
    /// Whether the last reading found it standing at its limit for STANDING.
    standing: bool,
    /// The most it was read to hold, beside `memory.peak`.
    most: u64,
    peak: Option<u64>,
}

static WATCHED: Mutex<BTreeMap<String, Watched>> = Mutex::new(BTreeMap::new());

/// Reads the unit `unit` of the attempt `a`, which declares `mib` MiB, while the attempt runs, and
/// raises the question once its unit has stood at its limit for STANDING (FS-738). When the
/// attempt ends with the question open, the question is closed, `attempt-ended`.
pub fn watch(d: &Arc<Drome>, a: &Arc<Attempt>, unit: &str, mib: u64) {
    let (d, a, unit) = (d.clone(), a.clone(), unit.to_string());
    let limit = mib * MIB;
    tokio::spawn(async move {
        let mut before = read(&unit, limit, &Reading::default());
        let mut since: Option<SystemTime> = None;
        let mut asked: Option<String> = None;
        let mut last = crate::db::clock();
        let mut looked = last;
        note(&a.id, &before, false);
        loop {
            tokio::time::sleep(Duration::from_millis(100)).await;
            if a.is_done_in_unit() || a.renewals_stopped.load(Ordering::SeqCst) {
                break;
            }
            let now = crate::db::clock();
            let jumped = now.duration_since(looked).unwrap_or_default() > JUMP;
            looked = now;
            if !jumped && now.duration_since(last).unwrap_or_default() < EVERY {
                continue;
            }
            last = now;
            let r = read(&unit, limit, &before);
            if at_limit(&r, &before) {
                since.get_or_insert(now);
            } else {
                since = None;
            }
            before = r;
            let standing = since.is_some_and(|s| now.duration_since(s).unwrap_or_default() >= STANDING);
            note(&a.id, &r, standing);
            if standing && asked.is_none() {
                match raise(&d, &a, mib) {
                    Ok(id) => {
                        d.log(format!("{}: unit {unit} has stood at its memory limit of {mib} MiB for {} s: {id} raised", a.id, STANDING.as_secs()));
                        asked = Some(id);
                    }
                    Err(e) => d.log(format!("{}: the question about the memory of unit {unit} could not be raised: {e}", a.id)),
                }
            }
        }
        if let Some(id) = asked {
            close_if_open(&d, &a.job, &id).await;
        }
        // What the record ending it at its run-time limit reads is taken by then (FS-741).
        tokio::time::sleep(Duration::from_secs(5)).await;
        WATCHED.lock().unwrap().remove(&a.id);
    });
}

fn note(attempt: &str, r: &Reading, standing: bool) {
    let mut all = WATCHED.lock().unwrap();
    let w = all.entry(attempt.to_string()).or_default();
    w.standing = standing;
    w.most = w.most.max(r.current).max(r.held);
    if r.peak.is_some() {
        w.peak = r.peak;
    }
}

/// The question's id for the attempt `attempt`.
pub fn question_id(attempt: &str) -> String {
    format!("{attempt}-memory")
}

/// What the question says is needed.
pub fn needed(node: &str, mib: u64) -> String {
    format!("the unit of {node} has stood at its memory limit of {mib} MiB for {} s and may be stuck there", STANDING.as_secs())
}

/// Raises the question about `a`'s unit: offered to the session, then the owner, as a request is
/// (FS-520), with no waiting node, no deadline, and nothing that blocks the node (ARCHITECTURE.md,
/// "drome's API, from area 7.13").
fn raise(d: &Arc<Drome>, a: &Attempt, mib: u64) -> Result<String, String> {
    let id = question_id(&a.id);
    if d.db.question(&a.job, &id).map_err(|e| e.to_string())?.is_some() {
        return Ok(id);
    }
    let asked = crate::requests::Asked { to: crate::requests::SESSION, expects: None };
    let mut raised = crate::requests::question(d, a, &asked, &needed(&a.node, mib), vec![WAIT.into(), END.into()])?;
    let names = Names { memory_mib: Some(mib), seconds: Some(STANDING.as_secs()), ..Names::of("", None, None) };
    for r in raised.records.iter_mut() {
        if r.body["question"] == raised.question.as_str() {
            r.body["question"] = json!(id);
        }
        if r.kind == crate::records::Question::KIND {
            r.body["raisedBy"] = json!(RAISED_BY);
            r.body["names"] = serde_json::to_value(&names).map_err(|e| e.to_string())?;
            r.body["waiting"] = json!([]);
            r.body["deadline"] = Value::Null;
            r.body["onExpiry"] = Value::Null;
            r.body["default"] = Value::Null;
            r.body["why"] = json!(format!("the unit of {} stands at its memory limit", a.node));
        }
    }
    d.db.append(&a.job, "", &raised.records).map_err(|e| e.to_string())?;
    if let Some(n) = raised.notify {
        crate::questions::spawn_notify(d, &a.job, n);
    }
    Ok(id)
}

/// Closes the question `id` if it is still open, its attempt having ended first.
async fn close_if_open(d: &Arc<Drome>, job: &str, id: &str) {
    let _routing = d.routing.lock().await;
    match d.db.question(job, id) {
        Ok(Some(q)) if q.open => {
            let rec = Closed { question: id.to_string(), reason: "attempt-ended".into(), reapplied: None, by: None }.record();
            if let Err(e) = d.db.append(job, "", &[rec]) {
                d.log(format!("{job}: {id} could not be closed: {e}"));
            }
        }
        Ok(_) => {}
        Err(e) => d.log(format!("{job}: {id} could not be read: {e}")),
    }
}

/// The option a response chose, `wait` or `end`; None for anything else. A response is the text,
/// or that text as a JSON string.
pub fn option_of(response: &Value) -> Option<&'static str> {
    let text = match response {
        Value::String(t) => t.trim().to_string(),
        _ => return None,
    };
    let text = match serde_json::from_str::<Value>(&text) {
        Ok(Value::String(inner)) => inner.trim().to_string(),
        _ => text,
    };
    [WAIT, END].into_iter().find(|o| *o == text)
}

/// Records the response to the question `q`, and acts on it (FS-739): `end` stops the attempt as
/// one past its limit; `wait` records it and nothing else.
pub async fn answered(d: &Arc<Drome>, job: &str, q: &QuestionRow, g: crate::approval::Given) -> Result<(), String> {
    let chosen = option_of(&g.answer);
    let rec = Answer { question: q.question.clone(), answer: g.answer, by: g.by, digest: None, note: g.note, text: None, surface: g.surface }.record_trusted(g.trusted_by);
    let mut recs = g.with;
    recs.push(rec);
    d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
    if chosen != Some(END) {
        return Ok(());
    }
    let Some(attempt) = q.attempt.clone() else { return Ok(()) };
    let a = d.attempts.lock().unwrap().get(&attempt).cloned();
    let Some(a) = a.filter(|a| !a.is_done_in_unit()) else {
        d.log(format!("{job}: {} answered end, and {attempt} no longer runs", q.question));
        return Ok(());
    };
    let unit = a.units.lock().unwrap().first().cloned().unwrap_or_default();
    let mib = a.given.as_ref().and_then(|g| g.memory_mib).unwrap_or_default();
    d.log(format!("{attempt}: {} answered end: its unit {unit} is stopped at its memory limit of {mib} MiB", q.question));
    let d2 = d.clone();
    tokio::spawn(async move {
        crate::runner::end(&d2, &a, ended_on_response(&a, &unit, mib)).await;
    });
    Ok(())
}

/// How an attempt ends whose question was answered `end` (FS-739): `budget`, reason `memory`, as
/// one the kernel killed at its limit (FS-340), with its unit's stop as the fact.
fn ended_on_response(a: &Attempt, unit: &str, mib: u64) -> Ending {
    let reason = format!("memory: the unit stood at its limit of {mib} MiB and was ended on a response");
    let event = UnitEvent { attempt: a.id.clone(), unit: unit.into(), event: "stopped".into(), status: None, reason: reason.clone() };
    Ending { before: vec![event.record()], ..Ending::fail("budget", "structural", &reason, vec![Ev::Before(0)]) }
}

/// What the record ending an attempt at its run-time limit gives as `memory` (FS-741): its limit,
/// the most its unit held, and whether it stood at its limit when it was stopped.
pub fn at_stop(attempt: &str, unit: &str, mib: u64) -> Value {
    let limit = mib * MIB;
    let watched = WATCHED.lock().unwrap().get(attempt).copied().unwrap_or_default();
    let now = read(unit, limit, &Reading::default());
    let peak = now.peak.or(watched.peak).unwrap_or(0).max(watched.most).max(now.current);
    json!({"limitMiB": mib, "peakMiB": peak.div_ceil(MIB), "atLimit": watched.standing})
}

/// What the question raised at a run-time ending says of the unit's memory (FS-741).
pub fn said(memory: &Value) -> String {
    let mib = memory["limitMiB"].as_u64().unwrap_or_default();
    if memory["atLimit"] == true {
        format!("the unit stood at its memory limit of {mib} MiB")
    } else {
        format!("the unit's memory peaked at {} of {mib} MiB", memory["peakMiB"].as_u64().unwrap_or_default())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn r(max: u64, held: u64, events: u64) -> Reading {
        Reading { max, current: held, held, events, peak: None }
    }

    #[test]
    fn a_reading_is_at_the_limit_when_nearly_all_is_held_and_max_rises() {
        let before = r(1000, 990, 4);
        assert!(at_limit(&r(1000, 950, 5), &before));
        assert!(!at_limit(&r(1000, 949, 5), &before), "under 95% held");
        assert!(!at_limit(&r(1000, 1000, 4), &before), "max did not rise");
        assert!(!at_limit(&r(0, 0, 5), &before), "no limit");
    }

    #[test]
    fn the_seam_reads_at_the_limit_or_half_of_it_file_cache() {
        let limit = 1024 * MIB;
        SEAM.lock().unwrap().insert("u-at".into(), Seam::AtLimit);
        SEAM.lock().unwrap().insert("u-fc".into(), Seam::FileCache);
        let before = Reading { events: 7, ..Reading::default() };
        let at = read("u-at", limit, &before);
        assert_eq!((at.held, at.events, at.peak), (limit, 8, Some(limit)));
        assert!(at_limit(&at, &before));
        let fc = read("u-fc", limit, &before);
        assert_eq!((fc.current, fc.held, fc.events), (limit, limit / 2, 8));
        assert!(!at_limit(&fc, &before));
        SEAM.lock().unwrap().clear();
        assert_eq!(read("no-such-unit", limit, &before).max, limit);
    }

    #[test]
    fn the_cgroup_s_files_are_read_by_field() {
        let stat = "anon 100\nfile 5000\nkernel 3\nshmem 20\nshmem_thp 0\n";
        assert_eq!(field(stat, "anon"), Some(100));
        assert_eq!(field(stat, "shmem"), Some(20));
        assert_eq!(field("low 0\nhigh 0\nmax 3648\noom 0\n", "max"), Some(3648));
    }

    #[test]
    fn a_response_is_wait_or_end() {
        assert_eq!(option_of(&json!("end")), Some(END));
        assert_eq!(option_of(&json!(" wait\n")), Some(WAIT));
        assert_eq!(option_of(&json!("\"end\"")), Some(END));
        assert_eq!(option_of(&json!("stop")), None);
        assert_eq!(option_of(&json!({"end": true})), None);
    }

    #[test]
    fn a_run_time_ending_says_whether_the_unit_stood_at_its_limit() {
        assert_eq!(said(&json!({"limitMiB": 1024, "peakMiB": 1024, "atLimit": true})), "the unit stood at its memory limit of 1024 MiB");
        assert_eq!(said(&json!({"limitMiB": 1024, "peakMiB": 3, "atLimit": false})), "the unit's memory peaked at 3 of 1024 MiB");
    }
}
