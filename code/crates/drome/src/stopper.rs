// SPDX-License-Identifier: Apache-2.0

//! A job stopped before its result was decided (ARCHITECTURE.md, "drome's API, from area 5.4",
//! "The job's budget and deadline"; FUNCTIONAL-SPECS.md, FS-264 to FS-268).
//!
//! - **A budget** is judged where the settlement that reaches it is appended, in the same
//!   transaction (`db.rs`): the job's `abandoned` record, reason `budget`, follows it at once, and
//!   from then on the log takes no intent and no attempt for the job.
//! - **A deadline** passes on the durable clock; the stopper looks for jobs past theirs, and
//!   appends `abandoned`, reason `deadline`.
//! - **A job that can no longer produce its result** — a node on every path to it recorded
//!   `failed` — is recorded `failed`, naming that node and its class.
//! - **What is still running stops with the job**: each node not yet ended — running, blocked, or
//!   admitted and waiting — is recorded `cancelled`, as a cancellation records them, and its
//!   attempts end `cancelled` (FS-262, FS-435).
use std::collections::HashSet;
use std::sync::Arc;
use std::time::Duration;

use serde_json::{Value, json};

use crate::Drome;
use crate::acceptance;
use crate::admission;
use crate::records::*;
use crate::runner;

/// How often the durable clock is looked at for a deadline, when nothing wakes the stopper.
const TICK: Duration = Duration::from_millis(250);

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// Starts the stopper: it looks whenever an append stops a job or fails a node, and at every tick.
pub fn spawn(d: &Arc<Drome>) {
    let d = d.clone();
    tokio::spawn(async move {
        loop {
            tokio::select! {
                _ = d.db.stops.notified() => {}
                _ = crate::db::sleep_on_clock(TICK) => {}
            }
            sweep(&d).await;
        }
    });
}

/// One look: deadlines that passed, jobs that can no longer finish, and what a stopped job still
/// has running.
pub async fn sweep(d: &Arc<Drome>) {
    match d.db.jobs_past_deadline(&crate::db::now()) {
        Ok(jobs) => {
            for job in jobs {
                // A job whose result was accepted is discharged, what runs after its result
                // cancelled (5.16, FS-507).
                match acceptance::accepted_result(d, &job) {
                    Ok(Some(result)) => {
                        if let Err(e) = acceptance::discharge_after(d, &job, &result, "deadline").await {
                            d.log(format!("{job}: its deadline could not be recorded: {e}"));
                        }
                        continue;
                    }
                    Ok(None) => {}
                    Err(e) => {
                        d.log(format!("{job}: whether its result was accepted could not be read: {e}"));
                        continue;
                    }
                }
                let rec = Abandoned { reason: "deadline".into(), question: None, spent: None }.record();
                match d.db.stop_if_open(&job, rec) {
                    Ok(true) => d.log(format!("{job}: abandoned, its deadline passed")),
                    Ok(false) => {}
                    Err(e) => d.log(format!("{job}: its deadline could not be recorded: {e}")),
                }
            }
        }
        Err(e) => d.log(format!("the jobs past their deadline could not be read: {e}")),
    }
    for job in d.db.jobs_with_failed_nodes().unwrap_or_default() {
        match failure_of(d, &job) {
            Ok(Some(failed)) => match d.db.stop_if_open(&job, failed.record()) {
                Ok(true) => d.log(format!("{job}: failed, {} can no longer produce its result", failed.node)),
                Ok(false) => {}
                Err(e) => d.log(format!("{job}: its failure could not be recorded: {e}")),
            },
            Ok(None) => {}
            Err(e) => d.log(format!("{job}: whether it can still produce its result could not be told: {e}")),
        }
    }
    for job in d.db.jobs_to_stop().unwrap_or_default() {
        if let Err(e) = stop_running(d, &job).await {
            d.log(format!("{job}: what it still ran could not be stopped: {e}"));
        }
    }
}

/// The node, class and reason that keep the job from its result, if every path to it passes
/// through a node recorded `failed` (FS-268). A node waits for all its inputs, so a failed node
/// anywhere upstream of the result, or the result itself, ends the job; a `blocked` node is not
/// failed, for it may still be answered.
fn failure_of(d: &Drome, job: &str) -> Result<Option<Failed>, String> {
    let decl = runner::declaration(d, job)?;
    let result = decl["spec"]["result"].as_str().unwrap_or_default().to_string();
    let rows = d.db.nodes(job).map_err(err)?;
    let failed = |n: &str| rows.iter().any(|r| r.name == n && r.state == "failed");
    // A skipped result node is a result that can no longer be produced (2.8, FS-700); a node
    // skipped elsewhere changes nothing, for a node reading it reads whichever inputs exist.
    if rows.iter().any(|r| r.name == result && r.state == "skipped") {
        return Ok(Some(Failed { node: result, class: None, reason: "skipped".into(), text: None }));
    }
    let mut seen = HashSet::new();
    let mut stack = vec![result];
    while let Some(n) = stack.pop() {
        if !seen.insert(n.clone()) {
            continue;
        }
        if failed(&n) {
            return Ok(Some(describe(d, job, &n)?));
        }
        // Depth first, in the order the node declares its sources: the first failure found.
        let mut sources = admission::sources_of(&runner::node_decl(&decl, &n));
        sources.reverse();
        stack.extend(sources);
    }
    Ok(None)
}

/// The failed record of `node`: the class its last attempt ended with, and the reason.
fn describe(d: &Drome, job: &str, node: &str) -> Result<Failed, String> {
    let mut class = None;
    let mut reason = None;
    for (_, _, b) in d.db.records_where(job, NodeState::KIND, "node", node).map_err(err)?.into_iter().rev() {
        if b["state"] == "failed" {
            class = b["class"].as_str().map(str::to_string);
            reason = b["reason"].as_str().map(str::to_string);
            break;
        }
    }
    for a in d.db.attempts(job, node).map_err(err)?.into_iter().rev() {
        for (_, _, b) in d.db.records_where(job, AttemptEnded::KIND, "attempt", &a.attempt).map_err(err)?.into_iter().rev() {
            if b["outcome"] == "failed" {
                class = class.or_else(|| b["class"].as_str().map(str::to_string));
                reason = reason.or_else(|| b["reason"].as_str().map(str::to_string));
                return Ok(finish(node, class, reason));
            }
        }
    }
    Ok(finish(node, class, reason))
}

fn finish(node: &str, class: Option<String>, reason: Option<String>) -> Failed {
    let reason = reason.unwrap_or_else(|| format!("{node} failed"));
    Failed { node: node.into(), class, reason, text: None }
}

/// Cancels what a stopped job still runs: every node not yet ended is recorded `cancelled`, and the
/// attempts still running end `cancelled`, their units stopped. Then, as for a discharged job, the
/// resolvers still running for its questions are ended, and each open question is closed, its
/// reason the job's outcome (FS-436, issue #146).
async fn stop_running(d: &Arc<Drome>, job: &str) -> Result<(), String> {
    let Some(outcome) = crate::cancellation::ended_as(d, job) else { return Ok(()) };
    if outcome != "discharged" {
        let (recs, nodes) = not_ended(d, job)?;
        if !nodes.is_empty() {
            d.db.append(job, "", &recs).map_err(err)?;
            acceptance::stop_nodes(d, job, &nodes, "the job was stopped, and this node with it").await;
        }
    } else {
        // Nodes after the result cancelled by the job's cost cap, in the append that reached it:
        // their attempts end here (5.16, FS-507).
        let cancelled: Vec<String> = d.db.nodes(job).map_err(err)?.into_iter().filter(|n| n.state == "cancelled").map(|n| n.name).collect();
        acceptance::stop_nodes(d, job, &cancelled, "the job's cost cap was reached after its result was accepted").await;
    }
    crate::cancellation::stop_resolvers(d, job, &format!("the job was {outcome}, and this resolver with it")).await;
    crate::cancellation::close_questions(d, job, outcome).await
}

/// A `cancelled` record for every node of a job abandoned or failed that has not ended — running,
/// blocked, or admitted and waiting on its inputs — as a cancellation records them (FS-435,
/// corrected in fixes-8), and those nodes, whose attempts still running are then ended.
fn not_ended(d: &Drome, job: &str) -> Result<(Vec<Record>, Vec<String>), String> {
    let mut recs = Vec::new();
    let mut nodes = Vec::new();
    for n in d.db.nodes(job).map_err(err)? {
        if !crate::cancellation::ENDED.contains(&n.state.as_str()) {
            let mut rec = NodeState::new(&n.name, "cancelled", Some("cancelled"));
            rec.reason = Some("the job was stopped before its result was decided".into());
            recs.push(rec.record());
            nodes.push(n.name);
        }
    }
    Ok((recs, nodes))
}

/// What a finished job delivers (FS-267, FS-269): `{"state", "artifact", "failure"}`, or none while
/// the job has no outcome. A discharged job's artifact is its result; an abandoned job's is its best
/// sample — of the result node's published outputs, the one that passed the most checks of the
/// contract, and among equals the latest — or none if the result node published nothing; a failed
/// job's is none, with its failure. Its receipt is area 5.6's.
pub fn delivery(d: &Drome, job: &str) -> Result<Option<Value>, String> {
    let Some(j) = d.db.job(job).map_err(err)? else { return Err(format!("no job {job}")) };
    match j.outcome.as_deref() {
        Some("discharged") => {
            let artifact = d.db.bodies(job, Discharged::KIND).map_err(err)?.first().map(|b| b["result"].clone()).unwrap_or(Value::Null);
            Ok(Some(json!({"state": "discharged", "artifact": artifact, "failure": null})))
        }
        Some("abandoned") => Ok(Some(json!({"state": "abandoned", "artifact": best_sample(d, job)?, "failure": null}))),
        Some("failed") => {
            let failure = d.db.bodies(job, Failed::KIND).map_err(err)?.first().cloned().unwrap_or(Value::Null);
            Ok(Some(json!({"state": "failed", "artifact": null, "failure": failure})))
        }
        _ => Ok(None),
    }
}

/// The result node's published output that passed the most checks of the contract, the latest of
/// them among equals (FS-267).
fn best_sample(d: &Drome, job: &str) -> Result<Value, String> {
    let node = acceptance::result_node(d, job)?;
    let mut best: Option<(usize, String)> = None;
    for (_, _, p) in d.db.records_where(job, Publication::KIND, "node", &node).map_err(err)?.into_iter().filter(|(_, _, p)| crate::records::is_answer(p)) {
        let digest = p["artifact"].as_str().unwrap_or_default().to_string();
        let passed = d
            .db
            .records_where(job, Acceptance::KIND, "result", &digest)
            .map_err(err)?
            .iter()
            .map(|(_, _, a)| a["checks"].as_array().into_iter().flatten().filter(|c| c["outcome"] == "pass").count())
            .max()
            .unwrap_or(0);
        if best.as_ref().is_none_or(|(n, _)| passed >= *n) {
            best = Some((passed, digest));
        }
    }
    Ok(best.map(|(_, digest)| json!(digest)).unwrap_or(Value::Null))
}

/// A moment `seconds` after now on the durable clock, as the log writes it; none if that is beyond
/// what a time can hold, which no deadline reaches.
pub fn deadline_at(seconds: u64) -> Option<String> {
    crate::db::clock().checked_add(Duration::from_secs(seconds)).map(crate::db::at)
}
