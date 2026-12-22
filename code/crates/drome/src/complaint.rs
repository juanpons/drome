// SPDX-License-Identifier: Apache-2.0

//! A complaint re-derives its producer (ARCHITECTURE.md, "A complaint re-derives its producer";
//! FS-106, FS-107, FS-150 to FS-152).
//!
//! - A consumer's attempt that ends `upstream` on an input from a derivation node starts one new
//!   attempt of that producer, `recovery` `kind` `complaint`, `after` the complaint's call. The
//!   consumer's node stays `running`, with no attempt of its own, while it waits.
//! - The producer's new attempt reads the complaint: an agent in its first request, a program in
//!   `GET /v1/attempt` (FS-151).
//! - Once the producer's node settles, a replacement with a different digest starts one new
//!   attempt of the consumer that reads it, `recovery` `kind` `replacement` (FS-152). Anything
//!   else — the same digest, no output, a failure — blocks the consumer with FS-107's question.
//! - A complaint about an effect node, or one that would be the node's `blockLimit`-th block,
//!   asks at once (FS-117, FS-143).
//!
//! Where a node stands is read from the log and the state tables, so what is left to do is found
//! again after a restart.
use std::sync::Arc;

use serde_json::Value;

use crate::Drome;
use crate::proxy::COMPLAIN;
use crate::records::*;
use crate::recovery;
use crate::runner::{self, Attempt, Start};

/// The recovery of a producer's attempt started by a complaint.
pub const KIND: &str = "complaint";
/// The recovery of the consumer's attempt that reads the replacement.
pub const REPLACEMENT: &str = "replacement";

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// A complaint, as its call recorded it.
#[derive(Clone, Debug, PartialEq)]
pub struct Complaint {
    /// The call to drome's `complain`.
    pub call: String,
    /// The consumer's attempt that made it, and its node.
    pub attempt: String,
    pub node: String,
    /// The digest of the input complained about, and the node that published it.
    pub input: String,
    pub producer: String,
    /// The producer's named output complained about, or none for its final answer (2.6).
    pub output: Option<String>,
    pub reason: String,
}

/// The complaint made in `call`, if it is one about an input from another node.
pub fn of_call(d: &Drome, job: &str, call: &str) -> Result<Option<Complaint>, String> {
    let Some(row) = d.db.call(job, call).map_err(err)? else { return Ok(None) };
    if row.target_name != COMPLAIN {
        return Ok(None);
    }
    let intent = d.db.intent(job, call).map_err(err)?.unwrap_or_default();
    let Some(node) = intent["identity"]["node"].as_str().map(str::to_string) else { return Ok(None) };
    let args: Value = d.store.get(&row.arguments).map_err(err)?.and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
    let input = args["input"].as_str().unwrap_or_default();
    // The node's latest `ready` record is the one the complaining attempt read, until it starts
    // again.
    let inputs = runner::ready_inputs(d, job, &node)?;
    Ok(inputs.into_iter().find(|i| i.artifact == input).map(|i| Complaint {
        call: call.into(),
        attempt: row.attempt.clone(),
        node: node.clone(),
        input: i.artifact,
        producer: i.from,
        output: i.output,
        reason: args["reason"].as_str().unwrap_or_default().to_string(),
    }))
}

/// The complaint that ended `attempt`: its last call to `complain` about an input from another
/// node.
fn of_attempt(d: &Drome, job: &str, attempt: &str) -> Result<Option<Complaint>, String> {
    for c in d.db.calls(job, attempt).map_err(err)?.into_iter().rev().filter(|c| c.target_name == COMPLAIN) {
        if let Some(found) = of_call(d, job, &c.call)? {
            return Ok(Some(found));
        }
    }
    Ok(None)
}

/// The complaint `node` waits on, if it waits: it is `running`, and its last attempt ended
/// failed, `upstream`, on a complaint about an input from another node.
pub fn waiting(d: &Drome, job: &str, node: &str) -> Result<Option<Complaint>, String> {
    if d.db.node(job, node).map_err(err)?.is_none_or(|n| n.state != "running") {
        return Ok(None);
    }
    let Some(last) = d.db.attempts(job, node).map_err(err)?.pop() else { return Ok(None) };
    if last.outcome.as_deref() != Some("failed") {
        return Ok(None);
    }
    let ended = crate::gateway::failed_end(d, job, &last.attempt).map_err(|f| f.reason)?;
    if ended.is_none_or(|e| e["class"] != "upstream") {
        return Ok(None);
    }
    of_attempt(d, job, &last.attempt)
}

/// How often the node has blocked, for FS-117: its questions, and the complaints its producers
/// repaired, each of which started one attempt reading a replacement.
pub fn blocks(d: &Drome, job: &str, node: &str) -> Result<u64, String> {
    let asked = d.db.questions_raised(job, node).map_err(err)?;
    let repaired = runner::history(d, job, node)?.iter().filter(|p| p.kind.as_deref() == Some(REPLACEMENT)).count() as u64;
    Ok(asked + repaired)
}

/// What a complaint its producer may repair leads to.
#[derive(Clone, Debug, PartialEq)]
pub enum Follow {
    /// A new attempt of the producer, after its last one, for the complaint's call.
    Rederive { producer: String, call: String },
    /// The producer is running already, or has published a replacement: what it has, or will
    /// have, published decides.
    Resolve { producer: String },
}

/// What follows a failure of class `class` whose question would name `names`, if the producer
/// may repair it; None when the node asks at once: the failure is no complaint about another
/// node's output, the producer is an effect node or cannot be re-derived now, or this would be
/// the node's `blockLimit`-th block.
pub fn follow(d: &Drome, a: &Attempt, class: &str, names: Option<&Names>) -> Result<Option<Follow>, String> {
    let (Some(producer), Some(input)) = (names.and_then(|n| n.producer.clone()), names.and_then(|n| n.input.clone())) else { return Ok(None) };
    if class != "upstream" || recovery::addressee("resolver", blocks(d, &a.job, &a.node)?, &a.limits) == "person" {
        return Ok(None);
    }
    let call = names.map(|n| n.call.clone()).unwrap_or_default();
    let output = a.input(&input).and_then(|i| i.output.clone());
    decide(d, &a.job, &producer, &input, output.as_deref(), &call)
}

fn decide(d: &Drome, job: &str, producer: &str, input: &str, output: Option<&str>, call: &str) -> Result<Option<Follow>, String> {
    let Some(p) = d.db.node(job, producer).map_err(err)? else { return Ok(None) };
    // An effect is never re-derived by a complaint, as it is never by staleness (FS-143).
    if p.kind == "effect" {
        return Ok(None);
    }
    if p.state == "running" {
        return Ok(Some(Follow::Resolve { producer: producer.into() }));
    }
    match crate::outputs::current_of(d, job, producer, output)? {
        Some(current) if current != input => Ok(Some(Follow::Resolve { producer: producer.into() })),
        Some(_) if matches!(p.state.as_str(), "success" | "stale") => Ok(Some(Follow::Rederive { producer: producer.into(), call: call.into() })),
        _ => Ok(None),
    }
}

/// Does what a complaint's `follow` says, in a task of its own.
pub fn spawn_follow(d: &Arc<Drome>, job: &str, follow: Follow) {
    let (d, job) = (d.clone(), job.to_string());
    tokio::spawn(async move {
        match follow {
            Follow::Rederive { producer, call } => rederive(&d, &job, &producer, &call).await,
            Follow::Resolve { producer } => resolve(&d, &job, &producer).await,
        }
    });
}

/// One new attempt of the producer for the complaint `call` (FS-150). None starts if the producer
/// is running already; the complaint then waits for that attempt.
async fn rederive(d: &Arc<Drome>, job: &str, producer: &str, call: &str) {
    let last = match d.db.attempts(job, producer) {
        Ok(attempts) => attempts.last().map(|a| a.attempt.clone()),
        Err(e) => return d.log(format!("{job}/{producer}: cannot be re-derived for {call}: {e}")),
    };
    d.log(format!("{job}/{producer}: re-derived for the complaint {call}"));
    let start = Start { replaces: last, kind: Some(KIND), after: Some(call.into()), ..Start::default() };
    runner::start_node(d, job, producer, start).await;
    // Had it been running already, what it publishes settles the complaint.
    spawn_resolve(d, job, producer);
}

/// Settles, in a task of its own, the complaints waiting on `producer`'s output.
pub fn spawn_resolve(d: &Arc<Drome>, job: &str, producer: &str) {
    let (d, job, producer) = (d.clone(), job.to_string(), producer.to_string());
    tokio::spawn(async move { resolve(&d, &job, &producer).await });
}

/// Once `producer`'s node has settled — it is no longer running — every node waiting on a
/// complaint about its output goes on: a new attempt reading a different output (FS-152), or a
/// question naming the input and the producer (FS-107).
pub async fn resolve(d: &Arc<Drome>, job: &str, producer: &str) {
    let starts = {
        let _one = d.complaints.lock().unwrap();
        settle(d, job, producer)
    };
    let starts = match starts {
        Ok(s) => s,
        Err(e) => return d.log(format!("{job}: the complaints about {producer} could not be settled: {e}")),
    };
    for (node, id) in starts {
        match runner::attempt_of(d, job, &node, &id) {
            Ok(a) => runner::launch(d, a).await,
            Err(e) => d.log(format!("{id}: cannot start: {e}")),
        }
    }
}

fn settle(d: &Arc<Drome>, job: &str, producer: &str) -> Result<Vec<(String, String)>, String> {
    if d.db.job(job).map_err(err)?.is_none_or(|j| j.cancelled || j.outcome.is_some()) {
        return Ok(vec![]);
    }
    if d.db.node(job, producer).map_err(err)?.is_none_or(|p| p.state == "running") {
        return Ok(vec![]);
    }
    let mut starts = Vec::new();
    for n in d.db.nodes(job).map_err(err)? {
        let Some(c) = waiting(d, job, &n.name)?.filter(|c| c.producer == producer) else { continue };
        // What replaces the output complained about: the final answer, or the named output (2.6).
        let current = crate::outputs::current_of(d, job, producer, c.output.as_deref())?;
        let ready = match &current {
            Some(o) if *o != c.input => runner::readiness(d, job, &n.name)?,
            _ => None,
        };
        let Some(ready) = ready else {
            ask(d, job, &c)?;
            continue;
        };
        let start = Start { records: vec![ready.record()], ..Start::after(&c.attempt, REPLACEMENT) };
        for id in runner::record_start(d, job, &n.name, &start)? {
            d.log(format!("{job}/{}: its complaint {} repaired; reads the replacement as {id}", n.name, c.call));
            starts.push((n.name.clone(), id));
        }
    }
    Ok(starts)
}

/// Blocks the complaining node with FS-107's question: to a resolver, or to a person once the
/// node has blocked `blockLimit` times (FS-117).
fn ask(d: &Drome, job: &str, c: &Complaint) -> Result<(), String> {
    let a = runner::attempt_of(d, job, &c.node, &c.attempt)?;
    let to = recovery::addressee("resolver", blocks(d, job, &c.node)?, &a.limits);
    let why = format!("re-deriving {} did not give a different output for the complaint: {}", c.producer, c.reason);
    let mut q = runner::block_question(&a, to, "upstream", &why);
    q.names = Some(Names { input: Some(c.input.clone()), producer: Some(c.producer.clone()), ..Names::of(&c.call, Some(COMPLAIN.into()), None) });
    crate::questions::finish(d, job, &mut q);
    d.db.append(job, "", &[NodeState::new(&c.node, "blocked", None).record(), q.record()]).map_err(err)?;
    d.log(format!("{job}/{}: its complaint {} was not repaired by {}: asks", c.node, c.call, c.producer));
    Ok(())
}

/// After a restart, for a node whose last attempt complained: its producer's re-derivation is
/// started if it had not been, or what it published settles the complaint. False if the node
/// does not wait on a complaint.
pub fn go_on(d: &Arc<Drome>, job: &str, node: &str) -> Result<bool, String> {
    let Some(c) = waiting(d, job, node)? else { return Ok(false) };
    let started = d
        .db
        .records_where(job, AttemptStarted::KIND, "node", &c.producer)
        .map_err(err)?
        .iter()
        .any(|(_, _, b)| b["recovery"]["kind"] == KIND && b["recovery"]["after"] == c.call.as_str());
    let follow = match decide(d, job, &c.producer, &c.input, c.output.as_deref(), &c.call)? {
        Some(Follow::Rederive { .. }) if started => Some(Follow::Resolve { producer: c.producer.clone() }),
        other => other,
    };
    match follow {
        Some(f) => spawn_follow(d, job, f),
        None => {
            let _one = d.complaints.lock().unwrap();
            ask(d, job, &c)?;
        }
    }
    Ok(true)
}

/// What an attempt a complaint started is told of it (FS-151): the producer's, `<node> complained
/// about your output <digest>: <reason>`; an attempt of the node a fuse fuses, re-derived because
/// the fuse's output was complained about, that its candidates fed it (FS-203).
pub fn message(c: &Complaint, node: &str) -> String {
    if node != c.producer {
        return format!("drome: {} complained about the output {} of {}, which your candidates fed: {}", c.node, c.input, c.producer, c.reason);
    }
    format!("drome: {} complained about your output {}: {}", c.node, c.input, c.reason)
}

/// A complaint as its call states it, whatever the complaining node has read since: the node that
/// made it, the digest complained about, and the reason. For lineage, and for a fuse deciding what
/// a complaint about its output calls for (3.4).
pub fn stated(d: &Drome, job: &str, call: &str) -> Result<Option<(String, String, String)>, String> {
    let Some(row) = d.db.call(job, call).map_err(err)? else { return Ok(None) };
    if row.target_name != COMPLAIN {
        return Ok(None);
    }
    let intent = d.db.intent(job, call).map_err(err)?.unwrap_or_default();
    let Some(node) = intent["identity"]["node"].as_str().map(str::to_string) else { return Ok(None) };
    let args: Value = d.store.get(&row.arguments).map_err(err)?.and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
    Ok(Some((node, args["input"].as_str().unwrap_or_default().into(), args["reason"].as_str().unwrap_or_default().into())))
}

/// The complaint an attempt was started for, if it was (FS-151).
pub fn read_by(d: &Drome, a: &Attempt) -> Result<Option<Complaint>, String> {
    match &a.recovery {
        Some(r) if r.kind == KIND => of_call(d, &a.job, &r.after),
        _ => Ok(None),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_producer_is_told_who_complained_about_what_and_why() {
        let c = Complaint {
            call: "a2-c1".into(),
            attempt: "a2".into(),
            node: "n1".into(),
            input: "d".repeat(64),
            producer: "p1".into(),
            output: None,
            reason: "the table is empty: M-WHY".into(),
        };
        let m = message(&c, "p1");
        assert!(m.starts_with("drome: n1 complained about your output dddd"), "{m}");
        assert!(m.ends_with(": the table is empty: M-WHY"), "{m}");
    }
}
