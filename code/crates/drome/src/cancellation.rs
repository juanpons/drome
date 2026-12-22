// SPDX-License-Identifier: Apache-2.0

//! What a job's cancellation ends (ARCHITECTURE.md, "drome's API, for issues #128 and #129",
//! "Cancellation (#129)"). Once the `cancelled` record is in the log, drome ends what the job
//! still runs, as a fuse's cancellation does (FS-188): each running attempt ends `cancelled`, its
//! model request closed by the gateway, which watches for its attempt's end, and its unit stopped
//! (FS-435). Then each node not yet ended is recorded `cancelled`, and each open question gets a
//! `closed` record, after which an answer to it is refused `cancelled` (FS-436).
//!
//! A call to an `acts` tool already invoked is settled as it ends, as FS-12 leaves it: ending the
//! attempt invokes no new one, and the call's own request runs on to its settlement.
use std::collections::BTreeMap;
use std::sync::Arc;

use crate::Drome;
use crate::records::{AttemptEnded, Closed, Kind, NodeState, Record};
use crate::runner::{self, Attempt, Ending};

/// The reason a question closed with its job's cancellation records.
pub const CANCELLED: &str = "cancelled";

/// The node states that are ends: a node in any other is still to run, or running.
pub const ENDED: [&str; 5] = ["success", "failed", "cancelled", "unknown", "skipped"];

/// Whether the job's cancellation is recorded.
pub fn job_cancelled(d: &Drome, job: &str) -> bool {
    d.db.job(job).ok().flatten().is_some_and(|j| j.cancelled)
}

/// How the job ended, if it has: `cancelled` once its cancellation is recorded, else its outcome,
/// `abandoned`, `failed` or `discharged`. A job that has ended takes no answer, and its questions
/// go no further along their routes, from that moment on, before their `closed` records are in
/// (FS-436, issue #146).
pub fn ended_as(d: &Drome, job: &str) -> Option<&'static str> {
    let j = d.db.job(job).ok().flatten()?;
    if j.cancelled {
        return Some(CANCELLED);
    }
    match j.outcome.as_deref() {
        Some("abandoned") => Some("abandoned"),
        Some("failed") => Some("failed"),
        Some("discharged") => Some("discharged"),
        _ => None,
    }
}

/// Whether the job has ended, any way (`ended_as`).
pub fn job_ended(d: &Drome, job: &str) -> bool {
    ended_as(d, job).is_some()
}

/// Ends the resolvers still running for the job's questions: they are among the attempts stopped
/// with a job that has ended, and move no question on (issue #146).
pub async fn stop_resolvers(d: &Arc<Drome>, job: &str, why: &str) {
    let running: Vec<Arc<Attempt>> = d.attempts.lock().unwrap().values().filter(|a| a.job == job && a.resolves.is_some() && !a.is_ended()).cloned().collect();
    for a in running {
        runner::end(d, &a, Ending::cancelled_only(why.into())).await;
    }
}

/// Closes each open question of the job, `reason` how it ended, under the routing lock, so that
/// no answer and no step of its route is recorded beside it (FS-436).
pub async fn close_questions(d: &Arc<Drome>, job: &str, reason: &str) -> Result<(), String> {
    let err = |e: rusqlite::Error| e.to_string();
    let _routing = d.routing.lock().await;
    let mut closed: Vec<Record> = Vec::new();
    for n in d.db.nodes(job).map_err(err)? {
        for q in d.db.questions(job, &n.name).map_err(err)?.into_iter().filter(|q| q.open) {
            closed.push(Closed { question: q.question, reason: reason.into(), reapplied: None, by: None }.record());
        }
    }
    if !closed.is_empty() {
        d.db.append(job, "", &closed).map_err(|e| e.to_string())?;
    }
    Ok(())
}

/// The attempts of `job` drome still runs: those with a unit or waiting for one to start, those
/// waiting for resources (FS-337), resolvers (4.2) and comparisons (7.2) among them, and those a
/// runner has claimed whose unit is yet to start. By id. An attempt between these places when the
/// cancellation looks is ended in the log, and finds the job cancelled at its next step: its
/// claim is refused, and its launch records nothing (issue #139).
fn live(d: &Drome, job: &str) -> BTreeMap<String, Arc<Attempt>> {
    let mut out: BTreeMap<String, Arc<Attempt>> = BTreeMap::new();
    for a in d.attempts.lock().unwrap().values().filter(|a| a.job == job && !a.is_ended()) {
        out.insert(a.id.clone(), a.clone());
    }
    // Those held before a claim, and those a runner has claimed whose unit is yet to start
    // (issue #139).
    let queued = d.runners.lock().unwrap().queued(job);
    for a in queued.into_iter().filter(|a| !a.is_ended()) {
        out.entry(a.id.clone()).or_insert(a);
    }
    // Those that handed their output over, whose contract is not decided yet: their Check's unit
    // stops with them (FS-725).
    for a in crate::checker::undecided(job) {
        out.entry(a.id.clone()).or_insert(a);
    }
    out
}

/// Ends what the cancelled `job` still runs, and closes its open questions, in that order: the
/// attempts' `attempt-ended` records first, then a `node` record for each node not yet ended,
/// then a `closed` record for each open question. Called once the `cancelled` record is appended.
pub async fn end_what_runs(d: &Arc<Drome>, job: &str) -> Result<(), String> {
    let err = |e: rusqlite::Error| e.to_string();
    // An attempt that ended just before, its end still being recorded, is not running and not yet
    // ended in the log: its end goes in first, so that the log read below has it and nothing of it
    // follows the questions' closing.
    runner::ends_recorded(job).await;
    // Each running attempt: its end is recorded first, so that the gateway, seeing it, closes its
    // request; its unit stops as any ended attempt's does.
    let running = live(d, job);
    for a in running.values() {
        d.log(format!("{}: cancelled with its job", a.id));
        runner::end(d, a, Ending::cancelled()).await;
    }
    // An attempt the log has started and not ended that no runner holds: ended in the log, so
    // that no runner takes it up.
    let nodes = d.db.nodes(job).map_err(err)?;
    let mut recs: Vec<Record> = Vec::new();
    for n in &nodes {
        for x in d.db.attempts(job, &n.name).map_err(err)? {
            if x.outcome.is_none() && !running.contains_key(&x.attempt) {
                let reason = Some("the job was cancelled".to_string());
                recs.push(AttemptEnded { attempt: x.attempt, outcome: CANCELLED.into(), reason, ..Default::default() }.record());
            }
        }
    }
    // Every node not yet ended, as the log has it now: admitted, waiting, running or blocked.
    let nodes = d.db.nodes(job).map_err(err)?;
    for n in nodes.iter().filter(|n| !ENDED.contains(&n.state.as_str())) {
        recs.push(NodeState::new(&n.name, CANCELLED, Some(CANCELLED)).record());
    }
    if !recs.is_empty() {
        d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
    }
    // Each open question, closed under the routing lock.
    close_questions(d, job, CANCELLED).await
}
