// SPDX-License-Identifier: Apache-2.0

//! The sealed acceptance contract (ARCHITECTURE.md, "drome's API, from area 5.3"; FUNCTIONAL-SPECS.md,
//! 5.3): what decides whether a job's result is accepted, which the work may not edit, only ask a
//! person to.
//!
//! - **When the result node publishes an output**, drome decides it by the job's `accepts`, as FS-259
//!   orders: every check, then the judge for what they leave undecided, then a person. A check
//!   that passes every result accepts it; one that fails or errs rejects it; an `undecided` one, or
//!   none declared, leaves it to the judge, which accepts, rejects or abstains with drome's tool
//!   `drome_decide`; an abstention, or no judge, leaves it to a person, and with no person it is
//!   rejected. A decision is an `acceptance` record, appended when it is made.
//! - **Accepted**, the job's other running attempts are cancelled (FS-262), but not those of the
//!   nodes after the result, which start after the decision; the job is `discharged` once they
//!   have ended, or at once if it has none, and its deadline and cost cap cancel them and still
//!   discharge it (5.16, FS-507).
//!   **Rejected**, the result node is re-derived with what failed (FS-362); a result whose digest
//!   was rejected before is not checked again, and an effect node that has acted starts no new
//!   attempt: its node is blocked, with a question for a person (FS-363, FS-364).
//! - **A person's step is a question** addressed to a person alone. Unanswered at its deadline, the
//!   job is `abandoned`, naming it (FS-357).
//! - **The contract is sealed by absence**: the attempt's socket has one operation on it,
//!   `POST /v1/amendment`, which only ever raises a question for a person; the digest changes with
//!   a `contract-amended` record, which a person's answer makes (FS-260, FS-261).
//!
//! The judge's requests, and the checks' units, belong to the attempt that published the result:
//! they are drome's own calls on that attempt's behalf, recorded as any call is.
use std::sync::Arc;

use rusqlite::OptionalExtension;
use serde_json::{Value, json};

use crate::Drome;
use crate::admission;
use crate::canon;
use crate::context;
use crate::db::QuestionRow;
use crate::gateway::{self, Sent};
use crate::proxy;
use crate::questions;
use crate::records::*;
use crate::runner::{self, Attempt, Ending, Start};
use crate::unit_api::Fault;

/// How a result node's new attempt follows the rejection of its result, in its `recovery` (FS-362).
pub const KIND: &str = "acceptance";
/// What raises the question a result left to a person asks (FS-259).
pub const RAISED_BY: &str = "acceptance";
/// What raises the question an attempt's proposed amendment asks (FS-261).
pub const AMENDMENT: &str = "amendment";
/// What raises the question of a result rejected again, or by a node that acted (FS-363, FS-364).
pub const REJECTED_BY: &str = "acceptance-rejected";
/// drome's own tool the contract's judge decides with (ARCHITECTURE.md, "How the judge decides").
pub const DECIDE: &str = "drome_decide";
/// The most requests the judge is given to decide before it counts as having abstained.
const MAX_REQUESTS: usize = 8;

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

// --- the contract as it stands

/// The job's contract as it stands: as declared, or as a person last amended it.
#[derive(Clone, Debug)]
pub struct Current {
    pub digest: String,
    pub accepts: Value,
    /// Its checks, each at the exact version admission resolved.
    pub checks: Vec<String>,
    pub judge: Option<String>,
    pub person: bool,
}

pub fn current(d: &Drome, job: &str) -> Result<Current, String> {
    let amended = d.db.bodies(job, ContractAmended::KIND).map_err(err)?;
    let (accepts, resolved) = match amended.last() {
        Some(a) => {
            let to = a["to"].as_str().ok_or("a contract-amended record names no contract")?;
            let bytes = d.store.get(to).map_err(err)?.ok_or("an amended contract is not in the store")?;
            (serde_json::from_slice::<Value>(&bytes).map_err(err)?, a["resolved"].clone())
        }
        None => {
            let admitted = d.db.bodies(job, Admitted::KIND).map_err(err)?;
            (runner::declaration(d, job)?["spec"]["accepts"].clone(), admitted.first().map(|a| a["acceptance"].clone()).unwrap_or(Value::Null))
        }
    };
    let strings = |v: &Value| -> Vec<String> { v.as_array().into_iter().flatten().filter_map(Value::as_str).map(str::to_string).collect() };
    let (checks, judge) = if resolved.is_object() {
        (strings(&resolved["checks"]), resolved["judge"].as_str().map(str::to_string))
    } else {
        let r = admission::contract_reasons(&d.db, &runner::project_of(d, job), &accepts, "/accepts").map_err(|e| e.join("; "))?;
        (r.checks, r.judge)
    };
    Ok(Current { digest: admission::contract_digest(&accepts), person: accepts["person"] == true, accepts, checks, judge })
}

/// What `job(job)` says of the contract: its digest as it stands, its state, the question it left
/// to a person, and each amendment proposed (ARCHITECTURE.md, "An amendment, and a contract that
/// cannot otherwise be reached").
pub fn view(d: &Drome, job: &str) -> Result<Value, String> {
    let cur = current(d, job)?;
    let decisions = d.db.bodies(job, Acceptance::KIND).map_err(err)?;
    let discharged = !d.db.bodies(job, Discharged::KIND).map_err(err)?.is_empty();
    let abandoned = d.db.bodies(job, Abandoned::KIND).map_err(err)?.pop();
    let state = state_of(&decisions, discharged, abandoned.is_some());
    let question = abandoned
        .and_then(|a| a["question"].as_str().map(str::to_string))
        .or_else(|| decisions.iter().rev().find_map(|d| d["question"].as_str().map(str::to_string)));
    let mut amendments = Vec::new();
    for (_, _, q) in d.db.records_of(job, Question::KIND).map_err(err)? {
        if q["raisedBy"] != AMENDMENT {
            continue;
        }
        let id = q["question"].as_str().unwrap_or_default();
        let open = d.db.question(job, id).map_err(err)?.is_some_and(|r| r.open);
        let answered = d.db.records_where(job, Answer::KIND, "question", id).map_err(err)?.pop().map(|(_, _, a)| a["answer"].clone());
        amendments.push(json!({"question": id, "to": q["names"]["to"], "state": amendment_state(open, answered.as_ref())}));
    }
    Ok(json!({"digest": cur.digest, "state": state, "question": question, "amendments": amendments}))
}

/// `accepted` once the job is discharged, or its result accepted while the nodes after it run
/// (5.16), `abandoned` once it is, `rejected` while the last result was and nothing has replaced it,
/// and `pending` otherwise.
fn state_of(decisions: &[Value], discharged: bool, abandoned: bool) -> &'static str {
    if discharged || (!abandoned && decisions.iter().any(|d| d["decision"] == "accepted")) {
        "accepted"
    } else if abandoned {
        "abandoned"
    } else if decisions.last().is_some_and(|d| d["decision"] == "rejected") {
        "rejected"
    } else {
        "pending"
    }
}

fn amendment_state(open: bool, answer: Option<&Value>) -> &'static str {
    match (open, answer) {
        (true, _) => "open",
        (false, Some(a)) if a == "accept" => "accepted",
        _ => "rejected",
    }
}

// --- deciding a result

/// What the checks alone found.
#[derive(Debug, PartialEq)]
enum Verdict {
    Accepted,
    Rejected,
    /// Neither: the judge, or a person, or nothing, decides.
    Undecided,
}

/// A result every check passed is accepted; one any check failed or erred on is rejected; any other
/// — an undecided check, or no check at all — is the judge's (FS-259, FS-366).
fn verdict(checks: &[AcceptedCheck]) -> Verdict {
    if checks.iter().any(|c| c.outcome == "fail" || c.outcome == "error") {
        Verdict::Rejected
    } else if !checks.is_empty() && checks.iter().all(|c| c.outcome == "pass") {
        Verdict::Accepted
    } else {
        Verdict::Undecided
    }
}

/// What the judge said.
struct Judged {
    /// `accept`, `reject` or `abstain`.
    outcome: &'static str,
    reason: String,
}

impl Judged {
    fn record(&self) -> Value {
        json!({"outcome": self.outcome, "reason": self.reason})
    }
}

/// Runs the contract on a result an attempt of the result node published, once the publication is
/// recorded, and does what it decides. A failure to decide is logged: the result stays undecided
/// until drome next starts (`resume`).
pub async fn after_publication(d: &Arc<Drome>, a: &Arc<Attempt>, output: &str) {
    if let Err(e) = decide(d, a, output).await {
        d.log(format!("{}: the acceptance contract could not decide its result {output}: {e}", a.id));
    }
}

/// The node a job names as its result.
pub fn result_node(d: &Drome, job: &str) -> Result<String, String> {
    Ok(runner::declaration(d, job)?["spec"]["result"].as_str().unwrap_or_default().to_string())
}

/// The check refs a decision lists as not passed, each `name@version`.
fn failed_checks(checks: &[AcceptedCheck]) -> Vec<String> {
    checks.iter().filter(|c| c.outcome != "pass").map(|c| format!("{}@{}", c.check, c.version)).collect()
}

/// Whether a test holds the acceptance decision of `job`, by its manifest name (the hold-acceptance
/// seam). A release build has no such seam: nothing is ever held.
#[cfg(feature = "test-seams")]
fn held(d: &Drome, job: &str) -> Result<bool, String> {
    let Some(j) = d.db.job(job).map_err(err)? else { return Ok(false) };
    d.db.acceptance_held(&j.name).map_err(err)
}

#[cfg(not(feature = "test-seams"))]
fn held(_d: &Drome, _job: &str) -> Result<bool, String> {
    Ok(false)
}

async fn decide(d: &Arc<Drome>, a: &Arc<Attempt>, output: &str) -> Result<(), String> {
    let job = a.job.as_str();
    if a.resolves.is_some() || result_node(d, job)? != a.node {
        return Ok(());
    }
    // Held by a test: the result is published, and nothing is checked until it is released.
    if held(d, job)? {
        return Ok(());
    }
    let j = d.db.job(job).map_err(err)?.ok_or("no such job")?;
    if j.cancelled || j.outcome.is_some() {
        return Ok(());
    }
    // One decision for each publication; a result asked about already is not decided again.
    let decided = !d.db.records_where(job, Acceptance::KIND, "attempt", &a.id).map_err(err)?.is_empty();
    if decided || d.db.question(job, &format!("{}-rejected", a.id)).map_err(err)?.is_some() {
        return Ok(());
    }
    // The same rejected result again: the contract does not run on it, and a person is asked
    // (FS-363).
    let before = rejections_of(d, job, output)?;
    if let Some(last) = before.last() {
        let failed = failed_checks(&serde_json::from_value::<Vec<AcceptedCheck>>(last["checks"].clone()).unwrap_or_default());
        let why = format!("its result {output} has the digest of one the acceptance contract rejected already; another attempt would only repeat it");
        return block(d, job, &a.node, &a.id, output, failed, why, &a.kind, vec![]).await;
    }
    let cur = current(d, job)?;
    if !d.store.has(output) {
        return Err("the result is not in the store".into());
    }
    let mut checks = Vec::new();
    for c in &cur.checks {
        let check = runner::resolve_for(d, job, "Check", c)?;
        let (found, unit) = crate::checker::run_check(d, a, &check, output).await;
        crate::streams::forget_check(&unit);
        let detail = d.store.put(&found.report).map_err(err)?;
        crate::labels::stored(d, a, &[&detail])?;
        checks.push(AcceptedCheck { check: check.name.clone(), version: check.version, outcome: found.result.into(), detail });
    }
    let mut judge = None;
    let decision = match verdict(&checks) {
        Verdict::Accepted => "accepted",
        Verdict::Rejected => "rejected",
        Verdict::Undecided => match &cur.judge {
            Some(j) => {
                let said = ask_judge(d, a, j, output, &checks).await?;
                let outcome = said.outcome;
                judge = Some(said.record());
                match outcome {
                    "accept" => "accepted",
                    "reject" => "rejected",
                    _ if cur.person => "left-to-person",
                    _ => "rejected",
                }
            }
            None if cur.person => "left-to-person",
            None => "rejected",
        },
    };
    let mut acceptance =
        Acceptance { attempt: a.id.clone(), result: output.into(), decision: decision.into(), checks, judge, question: None, by: None, answer: None, text: None };
    match decision {
        "accepted" => discharge(d, job, &a.node, vec![acceptance.record()], output).await,
        "rejected" => {
            let failed = failed_checks(&acceptance.checks);
            let why = rejection_why(&acceptance);
            reject(d, job, &a.node, &a.id, output, acceptance, failed, why, &a.kind).await
        }
        _ => {
            let question = format!("{}-accept", a.id);
            acceptance.question = Some(question.clone());
            let mut q = Question {
                question,
                node: a.node.clone(),
                addressed_to: "person".into(),
                raised_by: RAISED_BY.into(),
                needed: format!("whether the result {output} of {} is accepted", a.node),
                why: format!(
                    "the acceptance contract of the job left the result to a person: {}",
                    if acceptance.judge.is_some() { "its judge abstained" } else { "its checks left it undecided and it declares no judge" }
                ),
                options: vec!["accept".into(), "reject".into()],
                waiting: vec![a.node.clone()],
                route: vec!["person".into()],
                deadline: None,
                on_expiry: None,
                default: None,
                names: Some(Names { checks: Some(failed_checks(&acceptance.checks)), result: Some(output.into()), ..Names::of("", None, None) }),
                attempt: Some(a.id.clone()),
                from: None,
                labels: None,
                text: None,
            };
            questions::finish(d, job, &mut q);
            d.db.append(job, "", &[acceptance.record(), q.record()]).map_err(err)?;
            d.log(format!("{}: the acceptance contract left {output} to a person, in {}", a.id, q.question));
            Ok(())
        }
    }
}

/// What a rejection says of why, for a question's `why` and the log.
fn rejection_why(a: &Acceptance) -> String {
    let mut parts = Vec::new();
    let failed = failed_checks(&a.checks);
    if !failed.is_empty() {
        parts.push(format!("the checks {} did not pass it", failed.join(", ")));
    }
    if let Some(j) = &a.judge {
        parts.push(format!("the judge's {}: {}", j["outcome"].as_str().unwrap_or_default(), j["reason"].as_str().unwrap_or_default()));
    }
    if let Some(answer) = &a.answer {
        parts.push(format!("a person answered {answer}"));
    }
    if parts.is_empty() {
        parts.push("its checks left it undecided, and no one decides after them".into());
    }
    format!("the acceptance contract rejected the result {}: {}", a.result, parts.join("; "))
}

/// The `acceptance` records that rejected `output`, in order.
fn rejections_of(d: &Drome, job: &str, output: &str) -> Result<Vec<Value>, String> {
    let recs = d.db.records_where(job, Acceptance::KIND, "result", output).map_err(err)?;
    Ok(recs.into_iter().map(|(_, _, b)| b).filter(|b| b["decision"] == "rejected").collect())
}

// --- what follows a decision

/// The result passed: every other node still running that is neither after the result nor read by
/// a node after it is cancelled with its attempts (FS-262, FS-507), in one append with the
/// decision. A job with no node after its result is discharged in that append; one with any is
/// discharged in the append that ends the last of them, which the log itself adds (`db.rs`).
async fn discharge(d: &Arc<Drome>, job: &str, node: &str, mut recs: Vec<Record>, result: &str) -> Result<(), String> {
    let after = after_nodes(d, job)?;
    let waits = !after.is_empty();
    if !waits {
        recs.push(Discharged { result: result.into() }.record());
    }
    let mut keep = bounded_nodes(d, job)?;
    keep.push(node.to_string());
    let why = if waits {
        "its result passed its acceptance contract, and this node is not after it"
    } else {
        "the job was discharged: its result passed its acceptance contract"
    };
    let (rest, ended) = rest_records_except(d, job, &keep, why)?;
    recs.extend(rest);
    d.db.append(job, "", &recs).map_err(err)?;
    if waits {
        d.log(format!("{job}: its result {result} passed its acceptance contract; discharged once {} have ended", after.join(", ")));
    } else {
        d.log(format!("{job}: discharged, its result {result} passed its acceptance contract"));
    }
    stop_nodes(d, job, &ended, "the job's result was accepted, and this node is not after it").await;
    Ok(())
}

// --- the nodes after the result (5.16)

/// The nodes after the result `result` in the declaration `decl`, in the order of its nodes: those
/// that read its output, or the output of a node after it, through `inputs`, a fuse's `of` or
/// `carriesOut` (FS-507) — the edges upstream of the result, followed the other way.
pub fn after_of(decl: &Value, result: &str) -> Vec<String> {
    let nodes: Vec<(String, Vec<String>)> = decl["spec"]["nodes"]
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(|n| n["name"].as_str().map(|name| (name.to_string(), admission::sources_of(n))))
        .collect();
    let mut after: Vec<String> = Vec::new();
    loop {
        let grew = nodes.iter().filter(|(name, sources)| {
            name != result && !after.contains(name) && sources.iter().any(|s| s == result || after.contains(s))
        });
        let found: Vec<String> = grew.map(|(name, _)| name.clone()).collect();
        if found.is_empty() {
            break;
        }
        after.extend(found);
    }
    nodes.into_iter().map(|(name, _)| name).filter(|n| after.contains(n)).collect()
}

/// The nodes of `decl` that a node of `after` reads, directly or through other nodes, through the
/// same edges, other than the result and the nodes of `after`, in the order of its nodes: what an
/// accepting decision spares, or those nodes could never start (FS-507 as amended, OQ-47). The walk
/// stops at the result, whose output is published once it is accepted.
pub fn spared_of(decl: &Value, result: &str, after: &[String]) -> Vec<String> {
    let nodes: Vec<(String, Vec<String>)> = decl["spec"]["nodes"]
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(|n| n["name"].as_str().map(|name| (name.to_string(), admission::sources_of(n))))
        .collect();
    let mut readers: Vec<String> = after.to_vec();
    let mut spared: Vec<String> = Vec::new();
    while let Some(r) = readers.pop() {
        let Some((_, sources)) = nodes.iter().find(|(name, _)| *name == r) else { continue };
        for s in sources {
            if s != result && !after.contains(s) && !spared.contains(s) && nodes.iter().any(|(name, _)| name == s) {
                spared.push(s.clone());
                readers.push(s.clone());
            }
        }
    }
    nodes.into_iter().map(|(name, _)| name).filter(|n| spared.contains(n)).collect()
}

/// The nodes after the result `result` in `decl`, then those they read (`spared_of`): what the job's
/// deadline and cost cap still bound once its result is accepted.
pub fn bounded_of(decl: &Value, result: &str) -> Vec<String> {
    let mut after = after_of(decl, result);
    let spared = spared_of(decl, result, &after);
    after.extend(spared);
    after
}

/// The job's nodes after its result, created ones among them, in the order of its nodes.
pub fn after_nodes(d: &Drome, job: &str) -> Result<Vec<String>, String> {
    let decl = runner::declaration(d, job)?;
    Ok(after_of(&decl, decl["spec"]["result"].as_str().unwrap_or_default()))
}

/// The job's nodes after its result, then those they read (`bounded_of`).
pub fn bounded_nodes(d: &Drome, job: &str) -> Result<Vec<String>, String> {
    let decl = runner::declaration(d, job)?;
    Ok(bounded_of(&decl, decl["spec"]["result"].as_str().unwrap_or_default()))
}

/// The result the job's contract accepted, if it has.
pub fn accepted_result(d: &Drome, job: &str) -> Result<Option<String>, String> {
    let decisions = d.db.bodies(job, Acceptance::KIND).map_err(err)?;
    Ok(decisions.into_iter().find(|a| a["decision"] == "accepted").and_then(|a| a["result"].as_str().map(str::to_string)))
}

/// The job's result was accepted and its deadline or cost cap is reached (`by`): every node after
/// the result that has not ended is cancelled, a blocked one included, and the job is discharged,
/// never abandoned (FS-507), in one append. Their attempts end, and the stopper closes their
/// questions as a discharged job's (FS-436). A node a node after the result reads, spared by the
/// decision, is cancelled with them. Whether it was recorded.
pub async fn discharge_after(d: &Arc<Drome>, job: &str, result: &str, by: &str) -> Result<bool, String> {
    let after = bounded_nodes(d, job)?;
    let why = match by {
        "budget" => "the job's cost cap was reached after its result was accepted",
        _ => "the job's deadline passed after its result was accepted",
    };
    let mut cancelled = Vec::new();
    let mut done = false;
    d.db.append_with(job, "", |tx, _| {
        cancelled.clear();
        let outcome: Option<Option<String>> = tx.query_row("SELECT outcome FROM job WHERE job_id = ?1", [job], |r| r.get(0)).optional()?;
        done = matches!(outcome, Some(None));
        if !done {
            return Ok(vec![]);
        }
        let (recs, names) = crate::db::after_cancellations(tx, job, &after, by, why)?;
        cancelled = names;
        // Nothing after the result left to end: the job is discharged as it stands.
        Ok(if recs.is_empty() { vec![Discharged { result: result.into() }.record()] } else { recs })
    })
    .map_err(err)?;
    if done {
        d.log(format!("{job}: discharged, {why}; {} cancelled", if cancelled.is_empty() { "nothing".to_string() } else { cancelled.join(", ") }));
        stop_nodes(d, job, &cancelled, why).await;
    }
    Ok(done)
}

/// The cancellation of every node but `except` that is running, as records, and their names: its
/// attempts are what a discharged or abandoned job stops (FS-262). A node blocked on a question has
/// none running, and waits for its answer as it did.
pub fn rest_records(d: &Drome, job: &str, except: &str, why: &str) -> Result<(Vec<Record>, Vec<String>), String> {
    rest_records_except(d, job, &[except.to_string()], why)
}

/// As `rest_records`, sparing every node of `except`.
fn rest_records_except(d: &Drome, job: &str, except: &[String], why: &str) -> Result<(Vec<Record>, Vec<String>), String> {
    let mut recs = Vec::new();
    let mut nodes = Vec::new();
    for n in d.db.nodes(job).map_err(err)? {
        if !except.contains(&n.name) && n.state == "running" {
            let mut rec = NodeState::new(&n.name, "cancelled", Some("cancelled"));
            rec.reason = Some(why.into());
            recs.push(rec.record());
            nodes.push(n.name);
        }
    }
    Ok((recs, nodes))
}

/// Ends the attempts still running of `nodes`, cancelled, and stops their units: those with a unit,
/// and those that handed their output over, whose contract is not decided yet (FS-725).
pub async fn stop_nodes(d: &Arc<Drome>, job: &str, nodes: &[String], why: &str) {
    let mut running: Vec<Arc<Attempt>> = d.attempts.lock().unwrap().values().filter(|a| a.job == job && nodes.contains(&a.node) && !a.is_ended()).cloned().collect();
    for a in crate::checker::undecided(job) {
        if nodes.contains(&a.node) && !running.iter().any(|r| r.id == a.id) {
            running.push(a);
        }
    }
    for a in running {
        runner::end(d, &a, Ending::cancelled_only(why.into())).await;
    }
}

/// The result was rejected, and `acceptance` records it: a node that has acted is blocked with a
/// question for a person (FS-364); any other has its result node re-derived, each failed check
/// carried to its first request (FS-362).
#[allow(clippy::too_many_arguments)]
async fn reject(d: &Arc<Drome>, job: &str, node: &str, attempt: &str, output: &str, acceptance: Acceptance, failed: Vec<String>, why: String, kind: &str) -> Result<(), String> {
    if kind == "effect" {
        return block(d, job, node, attempt, output, failed, why, kind, vec![acceptance.record()]).await;
    }
    d.db.append(job, "", &[acceptance.record()]).map_err(err)?;
    d.log(format!("{job}: {why}"));
    // A result held while a later one was published is decided in its turn, and the later one is
    // what the node's next attempt would follow.
    if latest_publication(d, job, node)?.is_some_and(|(later, _)| later != attempt) {
        return Ok(());
    }
    rederive(d, job, node, attempt).await;
    Ok(())
}

/// The attempt that published the node's latest output, and that output.
fn latest_publication(d: &Drome, job: &str, node: &str) -> Result<Option<(String, String)>, String> {
    let mut published = d.db.records_where(job, Publication::KIND, "node", node).map_err(err)?;
    published.retain(|(_, _, p)| crate::records::is_answer(p));
    Ok(published.last().map(|(_, _, p)| (p["attempt"].as_str().unwrap_or_default().to_string(), p["artifact"].as_str().unwrap_or_default().to_string())))
}

/// A new attempt of the result node, after the one whose result was rejected.
async fn rederive(d: &Arc<Drome>, job: &str, node: &str, after: &str) {
    runner::start_node(d, job, node, Start { replaces: Some(after.into()), kind: Some(KIND), after: Some(after.into()), ..Start::default() }).await;
}

/// The result node blocked, with one question for a person naming the rejection: the checks that
/// failed and the result's digest (FS-363, FS-364). `before` is appended with it.
#[allow(clippy::too_many_arguments)]
async fn block(d: &Arc<Drome>, job: &str, node: &str, attempt: &str, output: &str, failed: Vec<String>, why: String, kind: &str, mut before: Vec<Record>) -> Result<(), String> {
    let effect = kind == "effect";
    let mut q = Question {
        question: format!("{attempt}-rejected"),
        node: node.into(),
        addressed_to: "person".into(),
        raised_by: REJECTED_BY.into(),
        needed: if effect { format!("how {node} goes on: it has acted, and a new attempt could act again") } else { format!("whether {node} runs another attempt, or fails") },
        why: why.clone(),
        options: if effect { vec!["fail".into()] } else { vec!["retry".into(), "fail".into()] },
        waiting: vec![node.into()],
        route: vec!["person".into()],
        deadline: None,
        on_expiry: None,
        default: None,
        names: Some(Names { checks: Some(failed), result: Some(output.into()), ..Names::of("", None, None) }),
        attempt: Some(attempt.into()),
        from: None,
        labels: None,
        text: None,
    };
    questions::finish(d, job, &mut q);
    before.push(NodeState::new(node, "blocked", None).record());
    before.push(q.record());
    d.db.append(job, "", &before).map_err(err)?;
    d.log(format!("{job}: {node} is blocked: {why}"));
    Ok(())
}

// --- the judge

fn decide_tool() -> Value {
    json!({"type": "function", "function": {
        "name": DECIDE,
        "description": "Decide whether the result is accepted: accept, reject, or abstain to leave it to a person, with the reason.",
        "parameters": {
            "type": "object",
            "properties": {"decision": {"type": "string", "enum": ["accept", "reject", "abstain"]}, "reason": {"type": "string"}},
            "required": ["decision", "reason"],
        },
    }})
}

fn read_tool() -> Value {
    json!({"type": "function", "function": {
        "name": proxy::READ,
        "description": "Read the result by its digest, when it is too long to be given whole.",
        "parameters": {"type": "object", "properties": {"reference": {"type": "string"}}, "required": ["reference"]},
    }})
}

/// The call's decision: `accept`, `reject` or `abstain` and its reason, if its arguments parse.
fn decision_of(raw: &str) -> Option<(&'static str, String)> {
    let v: Value = serde_json::from_str(raw).ok()?;
    let outcome = match v["decision"].as_str()? {
        "accept" => "accept",
        "reject" => "reject",
        "abstain" => "abstain",
        _ => return None,
    };
    Some((outcome, v["reason"].as_str().unwrap_or_default().to_string()))
}

/// Asks the contract's judge about the result, as a fuse's judge is asked (ARCHITECTURE.md, "How
/// the judge decides"): the result's line with each check's outcome, then its content if it fits,
/// or its name to read with `drome_read`. The first call to `drome_decide` that parses is its
/// decision; one that does not is answered `bad-decision` and decides nothing; a judge that has not
/// decided in 8 requests, or whose request breaks, has abstained.
async fn ask_judge(d: &Arc<Drome>, a: &Arc<Attempt>, judge: &str, output: &str, checks: &[AcceptedCheck]) -> Result<Judged, String> {
    let judge = runner::resolve_for(d, &a.job, "Model", judge)?;
    let abstained = |why: String| Ok(Judged { outcome: "abstain", reason: why });
    let budget = context::budget(&a.decl, &a.policy.spec, &judge.spec);
    let head = vec![json!({"role": "system", "content": format!("drome: decide whether the result of {} is accepted, with {DECIDE}", a.node)})];
    // The judge is told which Model it is, and the budget counts the line (FS-450).
    let head = context::named(head, &context::model_line(&judge.name));
    let listed = if checks.is_empty() {
        "none".to_string()
    } else {
        checks.iter().map(|c| format!("{}@{} {}", c.check, c.version, c.outcome)).collect::<Vec<_>>().join(", ")
    };
    let line = format!("drome: the result of {}, {output}; checks: {listed}", a.node);
    // A result far larger than any budget could hold is never read whole to find that out: it is
    // not held in memory, as no artifact is (FS-549), and the judge reads it with `drome_read`.
    let size = d.store.file(output).map_err(err)?.map(|(_, n)| n).unwrap_or(0);
    let bytes = if size <= (budget as u64).saturating_mul(16) { d.store.get(output).map_err(err)?.unwrap_or_default() } else { vec![0xff] };
    let whole = String::from_utf8(bytes).ok().map(|text| json!({"role": "user", "content": format!("{line}\n{text}")}));
    let fits = whole.as_ref().is_some_and(|m| {
        let mut messages = head.clone();
        messages.push(m.clone());
        context::sent_tokens(crate::cache::step(&judge.spec), &canon::to_vec(&context::request(judge.asked(), messages))) <= budget
    });
    let presented = match whole {
        Some(m) if fits => m,
        _ => json!({"role": "user", "content": format!("{line}; read it with {}", proxy::READ)}),
    };
    let fault = |f: Fault| format!("{}: {}", f.error, f.reason);
    let mut history: Vec<Value> = Vec::new();
    for _ in 0..MAX_REQUESTS {
        let mut messages = head.clone();
        messages.push(presented.clone());
        messages.extend(history.iter().cloned());
        let mut body = context::request(judge.asked(), messages);
        body["user"] = json!(a.id);
        body["tools"] = json!([decide_tool(), read_tool()]);
        let body = canon::to_vec(&body);
        let (call, message) = match gateway::request(d, a, &judge, body, "step", None, vec![], None).await.map_err(fault)? {
            Sent::Settled { call, message } => (call, message),
            Sent::Broken { why, .. } => return abstained(format!("the judge's request failed: {why}")),
            Sent::TooLong { .. } => return abstained("the judge refused its request as too long".into()),
            Sent::Gone | Sent::Refused(_) => return abstained("the judge could not be asked".into()),
        };
        let calls = gateway::tool_calls(&message);
        history.push(message.clone());
        let mut decided = None;
        for (i, tc) in calls.iter().enumerate() {
            let name = tc["function"]["name"].as_str().unwrap_or_default().to_string();
            let raw = tc["function"]["arguments"].as_str().unwrap_or("{}");
            let parsed: Option<Value> = serde_json::from_str(raw).ok();
            let arguments = parsed.clone().unwrap_or_else(|| Value::String(raw.to_string()));
            let from = FromResponse { response: call.clone(), index: i as u64 };
            let id = format!("{}-c{}", a.id, d.db.calls(&a.job, &a.id).map_err(err)?.len() + 1);
            let mut is_error = false;
            let text = match name.as_str() {
                DECIDE => match decision_of(raw) {
                    Some(found) if decided.is_none() => {
                        decided = Some(found);
                        canon::to_string(&json!({"decided": true}))
                    }
                    Some(_) => canon::to_string(&json!({"decided": true})),
                    None => {
                        is_error = true;
                        canon::to_string(&json!({"error": {"code": "bad-decision"}}))
                    }
                },
                proxy::READ => {
                    if arguments["reference"].as_str() == Some(output) {
                        // As an attempt's read: past the spill limit, its head and tail (FS-728).
                        crate::proxy::read_result(d, &a.policy.spec, output).map_err(err)?.map(|(text, _)| text).unwrap_or_default()
                    } else {
                        is_error = true;
                        canon::to_string(&json!({"error": {"code": "not-readable"}}))
                    }
                }
                other => {
                    // Offered nothing else: a call to anything else is refused (FS-29, FS-30).
                    let digest = d.store.put(&canon::to_vec(&arguments)).map_err(err)?;
                    let closing = Closing {
                        target: Some(Target { kind: "tool".into(), name: other.into(), version: None, call: None }),
                        from: Some(from.clone()),
                        attempt: Some(a.id.clone()),
                        arguments: Some(digest),
                        ..Closing::of(&id, "refused", format!("{other} is not offered to the judge of the acceptance contract"))
                    };
                    d.db.append(&a.job, "", &[closing.record()]).map_err(err)?;
                    history.push(json!({"role": "tool", "tool_call_id": tc["id"], "content": canon::to_string(&json!({"error": {"code": "refused"}}))}));
                    continue;
                }
            };
            proxy::own_record(d, a, &id, &name, &arguments, Some(from), &text, is_error).await.map_err(fault)?;
            history.push(json!({"role": "tool", "tool_call_id": tc["id"], "content": text}));
        }
        if let Some((outcome, reason)) = decided {
            return Ok(Judged { outcome, reason });
        }
    }
    abstained(format!("the judge did not decide in {MAX_REQUESTS} requests"))
}

// --- what the result node's rejection tells its next attempt

/// The decision that rejected the result the attempt `a` replaces published, if `a` follows a
/// rejection: the latest one that rejected that digest.
fn rejection(d: &Drome, a: &Attempt) -> Result<Option<Acceptance>, String> {
    let Some(r) = a.recovery.as_ref().filter(|r| r.kind == KIND) else { return Ok(None) };
    let mut published = d.db.records_where(&a.job, Publication::KIND, "attempt", &r.after).map_err(err)?;
    published.retain(|(_, _, p)| crate::records::is_answer(p));
    let Some(result) = published.last().and_then(|(_, _, p)| p["artifact"].as_str().map(str::to_string)) else { return Ok(None) };
    rejections_of(d, &a.job, &result)?.pop().map(|found| serde_json::from_value(found).map_err(err)).transpose()
}

/// As a program finds it in `GET /v1/attempt`: the result rejected and what failed it, or null.
pub fn rejection_json(d: &Drome, a: &Attempt) -> Result<Value, String> {
    Ok(match rejection(d, a)? {
        Some(found) => json!({"result": found.result, "checks": found.checks, "judge": found.judge, "answer": found.answer}),
        None => Value::Null,
    })
}

/// What a result node's new attempt is told first, once its result was rejected (FS-362): each
/// check that did not pass with the outcome it gave and what it reported, the judge's reason, or
/// the person's answer as written, and the digest of the result rejected. None for an attempt no
/// rejection started.
pub fn message(d: &Drome, a: &Attempt) -> Result<Option<String>, String> {
    let Some(found) = rejection(d, a)? else { return Ok(None) };
    let result = found.result.clone();
    let mut out = format!("drome: the acceptance contract rejected your result {result}:");
    for c in found.checks.iter().filter(|c| c.outcome != "pass") {
        let reported = d.store.get(&c.detail).map_err(err)?.map(|b| String::from_utf8_lossy(&b).trim().to_string()).unwrap_or_default();
        let reported: String = reported.chars().take(2000).collect();
        out.push_str(&format!("\n{}@{} {}, output: {reported}", c.check, c.version, c.outcome));
    }
    if let Some(j) = &found.judge {
        out.push_str(&format!("\nthe judge's {}: {}", j["outcome"].as_str().unwrap_or_default(), j["reason"].as_str().unwrap_or_default()));
    }
    if let Some(answer) = &found.answer {
        let text = answer.as_str().map(str::to_string).unwrap_or_else(|| canon::to_string(answer));
        out.push_str(&format!("\na person answered: {text}"));
    }
    Ok(Some(out))
}

// --- answers

/// The answer a question took, as text, and who gave it.
fn answer_of(recs: &[Record]) -> (Value, String) {
    let a = recs.iter().rev().find(|r| r.kind == Answer::KIND);
    let answer = a.map(|r| r.body["answer"].clone()).unwrap_or(Value::Null);
    let by = a.map(|r| r.body["by"]["identity"].as_str().unwrap_or_default().to_string()).unwrap_or_default();
    (answer, by)
}

/// A person's answer to the question a result was left to: `accept` accepts it, and anything else
/// rejects it, carried as written to the next attempt (FS-259, FS-362).
pub async fn answered(d: &Arc<Drome>, job: &str, q: &QuestionRow, mut recs: Vec<Record>) -> Result<(), String> {
    let (answer, by) = answer_of(&recs);
    let earlier = d.db.records_where(job, Acceptance::KIND, "question", &q.question).map_err(err)?.pop().ok_or("the question was raised by no decision")?.2;
    let earlier: Acceptance = serde_json::from_value(earlier).map_err(err)?;
    let accepted = answer == "accept";
    let acceptance = Acceptance {
        decision: if accepted { "accepted" } else { "rejected" }.into(),
        by: Some(by),
        answer: Some(answer),
        ..earlier.clone()
    };
    recs.push(acceptance.record());
    let node = q.node.clone();
    if accepted {
        return discharge(d, job, &node, recs, &earlier.result).await;
    }
    let kind = d.db.node(job, &node).map_err(err)?.map(|n| n.kind).unwrap_or_default();
    let (failed, why) = (failed_checks(&acceptance.checks), rejection_why(&acceptance));
    if kind == "effect" {
        return block(d, job, &node, &earlier.attempt, &earlier.result, failed, why, &kind, recs).await;
    }
    d.db.append(job, "", &recs).map_err(err)?;
    d.log(format!("{job}: {why}"));
    rederive(d, job, &node, &earlier.attempt).await;
    Ok(())
}

/// A person's answer to the question of a result rejected twice alike, or by a node that acted:
/// `retry` runs another attempt of a derivation, and anything else fails the node (FS-363).
pub async fn rejected_answered(d: &Arc<Drome>, job: &str, q: &QuestionRow, mut recs: Vec<Record>) -> Result<(), String> {
    let (answer, _) = answer_of(&recs);
    let kind = d.db.node(job, &q.node).map_err(err)?.map(|n| n.kind).unwrap_or_default();
    let after = q.attempt.clone().unwrap_or_default();
    if answer == "retry" && kind != "effect" {
        d.db.append(job, "", &recs).map_err(err)?;
        rederive(d, job, &q.node, &after).await;
        return Ok(());
    }
    let mut failed = NodeState::new(&q.node, "failed", Some("failed"));
    failed.class = Some("capability".into());
    failed.reason = Some(format!("a person answered {}, not accept: its result was rejected by the acceptance contract", q.question));
    recs.push(failed.record());
    d.db.append(job, "", &recs).map_err(err)?;
    Ok(())
}

// --- an amendment

/// Why a proposed amendment came to nothing.
pub enum Proposal {
    /// Admission's rules for a contract refuse it, with every reason.
    Refused(Vec<String>),
    Failed(String),
}

/// An attempt proposes a whole replacement of its job's contract: it is held to admission's rules,
/// and then becomes a question addressed to a person alone, naming the digest of the contract it
/// proposes. Nothing changes until a person accepts it (FS-261). Returns the question's id.
pub async fn propose(d: &Arc<Drome>, a: &Arc<Attempt>, accepts: &Value) -> Result<String, Proposal> {
    let failed = |e: String| Proposal::Failed(e);
    admission::contract_reasons(&d.db, &runner::project_of(d, &a.job), accepts, "/accepts").map_err(Proposal::Refused)?;
    let to = d.store.put(&canon::to_vec(accepts)).map_err(|e| failed(err(e)))?;
    let from = current(d, &a.job).map_err(failed)?.digest;
    let asked = d.db.records_where(&a.job, Question::KIND, "attempt", &a.id).map_err(|e| failed(err(e)))?;
    let n = asked.iter().filter(|(_, _, q)| q["raisedBy"] == AMENDMENT).count() + 1;
    let mut q = Question {
        question: format!("{}-amend{n}", a.id),
        node: a.node.clone(),
        addressed_to: "person".into(),
        raised_by: AMENDMENT.into(),
        needed: format!("whether the acceptance contract of the job is amended: {from} replaced by {to}"),
        why: format!("{} of {} proposes the contract {}", a.id, a.node, canon::to_string(accepts)),
        options: vec!["accept".into(), "reject".into()],
        waiting: vec![],
        route: vec!["person".into()],
        deadline: None,
        on_expiry: None,
        default: None,
        names: Some(Names { from: Some(json!(from)), to: Some(json!(to)), ..Names::of("", None, None) }),
        attempt: Some(a.id.clone()),
        from: None,
        labels: None,
        text: None,
    };
    questions::finish(d, &a.job, &mut q);
    d.db.append(&a.job, "", &[q.record()]).map_err(|e| failed(err(e)))?;
    d.log(format!("{}: proposes an amendment of the acceptance contract, {} asks a person", a.id, q.question));
    Ok(q.question)
}

/// A person's answer to an amendment: `accept` makes the proposed contract the job's, as the
/// `contract-amended` record that changes its digest; anything else leaves the contract as it is.
pub async fn amendment_answered(d: &Arc<Drome>, job: &str, q: &QuestionRow, mut recs: Vec<Record>) -> Result<(), String> {
    let (answer, by) = answer_of(&recs);
    if answer == "accept" {
        let to = q.names.as_ref().and_then(|n| n.to.as_ref()).and_then(Value::as_str).ok_or("the amendment names no contract")?.to_string();
        let bytes = d.store.get(&to).map_err(err)?.ok_or("the proposed contract is not in the store")?;
        let accepts: Value = serde_json::from_slice(&bytes).map_err(err)?;
        // Held to admission's rules as they stand when a person accepts it, too.
        match admission::contract_reasons(&d.db, &runner::project_of(d, job), &accepts, "/accepts") {
            Ok(resolved) => {
                let from = current(d, job)?.digest;
                recs.push(ContractAmended { from, to, question: q.question.clone(), by, resolved: resolved.to_json() }.record());
            }
            Err(reasons) => d.log(format!("{job}: {} was accepted, and the contract it proposes no longer passes admission: {}", q.question, reasons.join("; "))),
        }
    }
    d.db.append(job, "", &recs).map_err(err)?;
    Ok(())
}

// --- the job abandoned

/// What an acceptance question unanswered at its deadline records: the job is `abandoned`, naming
/// the question, and every other node still running or blocked is cancelled (FS-357). Returns the
/// records, and the nodes whose attempts are to be ended.
pub fn abandon_records(d: &Drome, job: &str, q: &QuestionRow) -> Result<(Vec<Record>, Vec<String>), String> {
    let (rest, ended) = rest_records(d, job, &q.node, "the job was abandoned: an acceptance question went unanswered")?;
    let mut recs = vec![Abandoned { reason: "acceptance-unanswered".into(), question: Some(q.question.clone()), spent: None }.record()];
    recs.extend(rest);
    Ok((recs, ended))
}

// --- after drome stops

/// Releases the hold a test put on the jobs of the manifest name `name`: what was held is decided,
/// job by job, result by result in the order published (the hold-acceptance seam).
#[cfg(feature = "test-seams")]
pub async fn release(d: &Arc<Drome>, name: &str) {
    for job in d.db.jobs_named(name).unwrap_or_default() {
        if let Err(e) = resume_job(d, &job).await {
            d.log(format!("{job}: its held acceptance could not be released: {e}"));
        }
    }
}

/// Once drome serves again: a result published whose decision was never recorded is decided; one
/// rejected whose next attempt never started has it start. What was decided is on the log, and
/// nothing is decided twice.
pub async fn resume(d: &Arc<Drome>) {
    for job in d.db.unfinished_jobs().unwrap_or_default() {
        if let Err(e) = resume_job(d, &job).await {
            d.log(format!("{job}: its acceptance could not go on: {e}"));
        }
    }
}

async fn resume_job(d: &Arc<Drome>, job: &str) -> Result<(), String> {
    let Some(j) = d.db.job(job).map_err(err)? else { return Ok(()) };
    if j.cancelled {
        return Ok(());
    }
    // Decided before the stop, and every node after the result ended since: discharged now (5.16).
    if j.outcome.is_none() && d.db.discharge_if_due(job).map_err(err)? {
        d.log(format!("{job}: discharged, its result accepted and every node after it ended"));
        return Ok(());
    }
    if held(d, job)? {
        return Ok(());
    }
    let node = result_node(d, job)?;
    let mut published = d.db.records_where(job, Publication::KIND, "node", &node).map_err(err)?;
    published.retain(|(_, _, p)| crate::records::is_answer(p));
    // Every result published whose decision was not recorded, in the order published.
    for (_, _, p) in &published {
        let (attempt, output) = (p["attempt"].as_str().unwrap_or_default().to_string(), p["artifact"].as_str().unwrap_or_default().to_string());
        let decided = !d.db.records_where(job, Acceptance::KIND, "attempt", &attempt).map_err(err)?.is_empty()
            || d.db.question(job, &format!("{attempt}-rejected")).map_err(err)?.is_some();
        if decided {
            continue;
        }
        let a = runner::attempt_of(d, job, &node, &attempt)?;
        a.emitted.store(true, std::sync::atomic::Ordering::SeqCst);
        a.ended.store(true, std::sync::atomic::Ordering::SeqCst);
        d.log(format!("{attempt}: its published result {output} is decided by the acceptance contract"));
        decide(d, &a, &output).await?;
    }
    let Some((attempt, _)) = latest_publication(d, job, &node)? else { return Ok(()) };
    let decisions = d.db.records_where(job, Acceptance::KIND, "attempt", &attempt).map_err(err)?;
    match decisions.last() {
        Some((_, _, last)) if last["decision"] == "rejected" => {
            let row = d.db.node(job, &node).map_err(err)?;
            let latest = d.db.attempts(job, &node).map_err(err)?.pop().map(|a| a.attempt);
            let waiting = row.as_ref().is_some_and(|n| n.state == "success") && latest.as_deref() == Some(attempt.as_str());
            if waiting && row.is_some_and(|n| n.kind != "effect") {
                rederive(d, job, &node, &attempt).await;
            }
            Ok(())
        }
        _ => Ok(()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check(name: &str, outcome: &str) -> AcceptedCheck {
        AcceptedCheck { check: name.into(), version: 1, outcome: outcome.into(), detail: "d".repeat(64) }
    }

    #[test]
    fn checks_decide_in_the_order_the_contract_gives() {
        assert_eq!(verdict(&[check("a", "pass"), check("b", "pass")]), Verdict::Accepted);
        assert_eq!(verdict(&[check("a", "fail")]), Verdict::Rejected);
        // An error counts as a failure, so that a broken check never sends every result to a person.
        assert_eq!(verdict(&[check("a", "error")]), Verdict::Rejected);
        assert_eq!(verdict(&[check("a", "pass"), check("b", "fail")]), Verdict::Rejected);
        // Undecided, or no check at all, is the judge's.
        assert_eq!(verdict(&[check("a", "undecided")]), Verdict::Undecided);
        assert_eq!(verdict(&[check("a", "pass"), check("b", "undecided")]), Verdict::Undecided);
        assert_eq!(verdict(&[]), Verdict::Undecided);
        // A failure outweighs an undecided check: nothing left to ask a judge.
        assert_eq!(verdict(&[check("a", "undecided"), check("b", "fail")]), Verdict::Rejected);
    }

    #[test]
    fn the_judge_decides_with_the_first_call_that_parses() {
        assert_eq!(decision_of(r#"{"decision": "accept", "reason": "fine"}"#), Some(("accept", "fine".into())));
        assert_eq!(decision_of(r#"{"decision": "abstain", "reason": ""}"#), Some(("abstain", String::new())));
        assert_eq!(decision_of(r#"{"decision": "maybe", "reason": "x"}"#), None);
        assert_eq!(decision_of(r#"{"reason": "x"}"#), None);
        assert_eq!(decision_of("not json"), None);
    }

    #[test]
    fn a_failed_check_is_named_with_its_version() {
        assert_eq!(failed_checks(&[check("a", "pass"), check("b", "fail"), check("c", "undecided")]), vec!["b@1", "c@1"]);
    }

    #[test]
    fn the_contract_is_in_the_state_the_log_shows() {
        let rejected = json!({"decision": "rejected"});
        let left = json!({"decision": "left-to-person"});
        assert_eq!(state_of(&[], false, false), "pending");
        assert_eq!(state_of(std::slice::from_ref(&rejected), false, false), "rejected");
        assert_eq!(state_of(&[rejected.clone(), left], false, false), "pending");
        assert_eq!(state_of(&[rejected.clone()], true, false), "accepted");
        assert_eq!(state_of(&[rejected.clone()], false, true), "abandoned");
        // Accepted, while what reads the result runs: the job has no outcome yet (5.16).
        assert_eq!(state_of(&[rejected, json!({"decision": "accepted"})], false, false), "accepted");
    }

    #[test]
    fn the_nodes_after_the_result_follow_its_edges_the_other_way() {
        let decl = json!({"spec": {"result": "p1", "nodes": [
            {"name": "u1"},
            {"name": "p1", "inputs": [{"from": "u1"}]},
            {"name": "n2"},
            {"name": "f1", "graphRole": "fuse", "fuse": {"of": "e1"}},
            {"name": "e1", "inputs": [{"from": "p1"}, {"from": "n2"}]},
            {"name": "c1", "carriesOut": "f1"},
            {"name": "x1", "inputs": [{"from": "n2"}]},
        ]}});
        // In the order of the job's nodes, through inputs, a fuse's `of` and carriesOut, however
        // they are declared in order.
        assert_eq!(after_of(&decl, "p1"), vec!["f1", "e1", "c1"]);
        assert!(after_of(&json!({"spec": {"result": "p1", "nodes": [{"name": "p1"}, {"name": "n2"}]}}), "p1").is_empty());
    }

    #[test]
    fn what_a_node_after_the_result_reads_is_spared_and_nothing_else() {
        let decl = json!({"spec": {"result": "p1", "nodes": [
            {"name": "u1"},
            {"name": "p1", "inputs": [{"from": "u1"}]},
            {"name": "n3"},
            {"name": "n2", "inputs": [{"from": "n3"}]},
            {"name": "e1", "inputs": [{"from": "p1"}, {"from": "n2"}]},
            {"name": "x1"},
            {"name": "y1", "inputs": [{"from": "x1"}]},
        ]}});
        let after = after_of(&decl, "p1");
        assert_eq!(after, vec!["e1"]);
        // n2 and n3 through n2, in the job's order; not u1, read only through the result, nor x1
        // and y1, which nothing after the result reads.
        assert_eq!(spared_of(&decl, "p1", &after), vec!["n3", "n2"]);
        assert_eq!(bounded_of(&decl, "p1"), vec!["e1", "n3", "n2"]);
        assert!(spared_of(&decl, "p1", &[]).is_empty());
    }

    #[test]
    fn an_amendment_is_open_until_answered_and_accepted_only_by_an_accept() {
        assert_eq!(amendment_state(true, None), "open");
        assert_eq!(amendment_state(false, Some(&json!("accept"))), "accepted");
        assert_eq!(amendment_state(false, Some(&json!("reject"))), "rejected");
        // Expired unanswered: nothing was accepted.
        assert_eq!(amendment_state(false, None), "rejected");
    }

    #[test]
    fn a_rejection_says_why() {
        let a = Acceptance {
            attempt: "a1".into(),
            result: "r".repeat(64),
            decision: "rejected".into(),
            checks: vec![check("chk", "fail")],
            judge: Some(json!({"outcome": "reject", "reason": "too short"})),
            question: None,
            by: None,
            answer: Some(json!("no")),
            text: None,
        };
        let why = rejection_why(&a);
        assert!(why.contains("chk@1") && why.contains("too short") && why.contains("\"no\""), "{why}");
    }
}
