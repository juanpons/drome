// SPDX-License-Identifier: Apache-2.0

//! The fuse as a cascade (ARCHITECTURE.md, "drome's API, from area 3.2"; FUNCTIONAL-SPECS.md,
//! 3.2): deterministic checks first, a judge only on what survives them, and the judge may explain
//! but never overrule the evidence.
//!
//! A fuse's attempt is run by drome itself, with no unit of its own. It reads every candidate when
//! it starts, so its output carries the labels of all of them (FS-191), runs every check the fuse
//! declares on every candidate, each a Check program in a unit of its own, and records each result
//! before any model request (FS-181, FS-198). Then:
//!
//! - no survivor: the attempt fails `upstream`, and the fanned-out node runs a new round, its first
//!   requests told what failed (FS-370); a round whose every candidate the fuse had rejected
//!   already asks a person instead (FS-371);
//! - one survivor: it is emitted, with no model request (FS-182);
//! - more: the judge ranks them, in an order drawn at random for each request and recorded
//!   (FS-179, FS-184, FS-185). `select` emits the one ranked first; `synthesise` emits the judge's
//!   final answer, a new artifact (FS-186). A candidate no check passed is never emitted, whatever
//!   the judge says (FS-183).
//!
//! A `firstPass` fuse starts with the first candidate, checks each as it is published, emits the
//! first to pass every check, and cancels the attempts of the fanned-out node still running
//! (FS-187, FS-188).
//!
//! What the fuse decided is a `fused` record, appended before its output is emitted; the output is
//! then checked against the fuse's own contract and published as any output is. A fuse that fails
//! emits nothing (FS-192) and recovers as a node of width 1 does, each new attempt running the
//! whole cascade again.
use std::collections::{HashMap, HashSet};
use std::sync::Arc;
use std::sync::atomic::Ordering;

use rand::seq::SliceRandom;
use serde_json::{Value, json};

use crate::Drome;
use crate::canon;
use crate::context;
use crate::gateway::{self, Sent};
use crate::proxy;
use crate::records::*;
use crate::runner::{self, Attempt, Ending, Ev, Resolved, Start};

/// drome's own tool a judge ranks with (ARCHITECTURE.md, "The judge").
pub const RANK: &str = "drome_rank";
/// How a round of a fanned-out node follows its fuse's rejection, in its attempts' `recovery`.
pub const REJECTED: &str = "rejected";
/// How a fuse's next attempt follows the one whose rejection started a round.
pub const ROUND: &str = "round";
/// What raises the question of candidates rejected twice alike (FS-371).
pub const RAISED_BY: &str = "rejected";
/// The most requests a judge is given to rank before its attempt fails.
const MAX_REQUESTS: usize = 8;
/// How often a `firstPass` fuse looks for a new candidate.
const POLL: std::time::Duration = std::time::Duration::from_millis(200);

/// A fuse, as its node declares it and admission resolved it.
struct Fuse {
    /// The node it fuses.
    of: String,
    mode: String,
    judge: Option<Resolved>,
    checks: Vec<Resolved>,
}

fn fuse(d: &Drome, a: &Attempt) -> Result<Fuse, String> {
    let of = crate::fanout::fuse_of(&a.decl).ok_or("not a fuse")?;
    let admitted = runner::admitted_node(d, &a.job, &a.node)?.ok_or("the fuse is not in its job's admitted record")?;
    let judge = admitted.judge.as_deref().map(|j| runner::resolve_for(d, &a.job, "Model", j)).transpose()?;
    let checks = admitted.fuse_checks.iter().map(|c| runner::resolve_for(d, &a.job, "Check", c)).collect::<Result<Vec<_>, _>>()?;
    Ok(Fuse { of, mode: a.decl["fuse"]["mode"].as_str().unwrap_or("select").to_string(), judge, checks })
}

/// One candidate as the fuse has it: its digest, the branch and the attempt that published it,
/// and the round that attempt ran in.
#[derive(Clone, Debug)]
struct Candidate {
    artifact: String,
    branch: Option<u64>,
    attempt: Option<String>,
    round: u64,
}

/// The round each attempt of `node` runs in.
fn rounds_of(d: &Drome, job: &str, node: &str) -> Result<HashMap<String, u64>, String> {
    let recs = d.db.records_where(job, AttemptStarted::KIND, "node", node).map_err(|e| e.to_string())?;
    Ok(recs
        .into_iter()
        .filter_map(|(_, _, b)| serde_json::from_value::<AttemptStarted>(b).ok())
        .map(|s| (s.attempt.clone(), s.round()))
        .collect())
}

/// The round `node` is in: that of its latest attempts.
fn current_round(d: &Drome, job: &str, node: &str) -> Result<u64, String> {
    Ok(rounds_of(d, job, node)?.values().copied().max().unwrap_or(1))
}

/// The candidates `node` has published in its current round, in the order they were published:
/// what a `firstPass` fuse checks, as they come (FS-187).
fn published(d: &Drome, job: &str, node: &str) -> Result<Vec<Candidate>, String> {
    let rounds = rounds_of(d, job, node)?;
    let round = rounds.values().copied().max().unwrap_or(1);
    let pubs = d.db.records_where(job, Publication::KIND, "node", node).map_err(|e| e.to_string())?;
    Ok(pubs
        .into_iter()
        .filter_map(|(_, _, b)| serde_json::from_value::<Publication>(b).ok())
        .filter(|p| p.branch.is_some())
        .map(|p| Candidate { round: rounds.get(&p.attempt).copied().unwrap_or(1), branch: p.branch, attempt: Some(p.attempt), artifact: p.artifact })
        .filter(|c| c.round == round)
        .collect())
}

/// For a `firstPass` fuse: its candidates so far, as its `ready` record names them, once there is
/// at least one (FS-187). None before.
pub fn first_candidates(d: &Drome, job: &str, of: &str) -> Result<Option<Vec<ReadyInput>>, String> {
    let got = published(d, job, of)?;
    if got.is_empty() {
        return Ok(None);
    }
    Ok(Some(
        got.into_iter()
            .map(|c| ReadyInput {
                from: of.into(),
                artifact: c.artifact,
                produced_by: c.attempt.clone(),
                reused: Some(true),
                dataset: None,
                branch: c.branch,
                attempt: c.attempt,
                earlier_round: None,
                round: None,
                import: None, version: None, model: None,
                item: None, path: None, supersedes: None, generation: None, output: None,
            })
            .collect(),
    ))
}

/// Whether the fuse `node` declares `firstPass`.
pub fn is_first_pass(d: &Drome, job: &str, node: &str) -> Result<bool, String> {
    Ok(runner::admitted_node(d, job, node)?.and_then(|n| n.fuse).is_some_and(|f| f["mode"] == "firstPass"))
}

/// The fuse of `node`, if a node of its job fuses it.
pub fn fuse_node_of(d: &Drome, job: &str, node: &str) -> Result<Option<String>, String> {
    let nodes = runner::admitted_nodes(d, job)?;
    Ok(nodes.into_iter().find(|n| n.fuse.as_ref().is_some_and(|f| f["of"] == node)).map(|n| n.name))
}

/// Runs a fuse's attempt, in a task of its own.
pub fn spawn(d: &Arc<Drome>, a: Arc<Attempt>) {
    let d = d.clone();
    tokio::spawn(async move {
        if let Err(e) = run(&d, &a).await {
            d.log(format!("{}: the fuse could not run: {e}", a.id));
            let ending = Ending::fail(runner::CLASSIFIER_CLASS, "classifier", &format!("the fuse could not run: {e}"), vec![]);
            runner::end(&d, &a, ending).await;
        }
    });
}

async fn run(d: &Arc<Drome>, a: &Arc<Attempt>) -> Result<(), String> {
    if gateway::is_cancelled(d, a).map_err(|f| f.reason)? {
        runner::end(d, a, Ending::cancelled()).await;
        return Ok(());
    }
    let f = fuse(d, a)?;
    // Started by a complaint about the fuse's output: the runner-up, or a new round (3.4).
    if let Some(r) = a.recovery.as_ref().filter(|r| r.kind == crate::complaint::KIND) {
        return complained(d, a, &f, &r.after).await;
    }
    if f.mode == "firstPass" {
        return first_pass(d, a, &f).await;
    }
    let rounds = rounds_of(d, &a.job, &f.of)?;
    let candidates: Vec<Candidate> = a
        .inputs
        .iter()
        .filter(|i| i.from == f.of && i.branch.is_some())
        .map(|i| Candidate {
            artifact: i.artifact.clone(),
            branch: i.branch,
            attempt: i.attempt.clone(),
            round: i.attempt.as_ref().and_then(|x| rounds.get(x)).copied().unwrap_or(1),
        })
        .collect();
    if candidates.is_empty() {
        return Err("it was given no candidate".into());
    }
    if !read(d, a, &candidates).await? {
        return Ok(());
    }
    let round = candidates.iter().map(|c| c.round).max().unwrap_or(1);
    let before = rejected_before(d, a)?;
    let fresh: Vec<String> = unique(candidates.iter().filter(|c| !before.contains_key(&c.artifact)).map(|c| c.artifact.clone()));
    let checked = check(d, a, &f.checks, &fresh).await?;
    let entries = decide(&candidates, &checked, &before);
    let survivors: Vec<&FusedCandidate> = entries.iter().filter(|e| e.survived).collect();
    match survivors.len() {
        0 => reject(d, a, &f, round, entries).await,
        1 => {
            let chosen = survivors[0].artifact.clone();
            emit(d, a, &f, round, entries, "one survivor", None, chosen, None).await
        }
        _ => judge(d, a, &f, round, entries).await,
    }
}

/// Distinct values, in their first order.
fn unique(items: impl Iterator<Item = String>) -> Vec<String> {
    let mut seen = HashSet::new();
    items.filter(|i| seen.insert(i.clone())).collect()
}

/// Reads each candidate not yet read, as `input` (FS-191). False if a label fence refused a read,
/// which has ended the attempt (FS-164).
async fn read(d: &Arc<Drome>, a: &Arc<Attempt>, candidates: &[Candidate]) -> Result<bool, String> {
    let mut read: HashSet<String> = d.db.reads_as(&a.job, &a.id, "input").map_err(|e| e.to_string())?.into_iter().collect();
    let mut recs = Vec::new();
    for c in candidates {
        if crate::unit_api::read_fence(d, a, &c.artifact).await.map_err(|f| format!("{}: {}", f.error, f.reason))?.is_some() {
            return Ok(false);
        }
        if read.insert(c.artifact.clone()) {
            recs.push(Read { produced_by: c.attempt.clone(), reused: Some(true), ..Read::of(&a.id, &c.artifact, "input") }.record());
        }
    }
    if !recs.is_empty() {
        d.db.append(&a.job, "", &recs).map_err(|e| e.to_string())?;
    }
    Ok(true)
}

/// The digests the fuse's earlier attempts rejected in a round with no survivor, each with the
/// round that rejected it and its checks' results then (FS-371).
fn rejected_before(d: &Drome, a: &Attempt) -> Result<HashMap<String, (u64, Vec<FusedCheck>)>, String> {
    let mine: HashSet<String> = d.db.attempts(&a.job, &a.node).map_err(|e| e.to_string())?.into_iter().map(|x| x.attempt).collect();
    let mut out = HashMap::new();
    for body in d.db.bodies(&a.job, Fused::KIND).map_err(|e| e.to_string())? {
        let Ok(f) = serde_json::from_value::<Fused>(body) else { continue };
        if f.attempt == a.id || !mine.contains(&f.attempt) || f.rule != "rejected" {
            continue;
        }
        for c in f.candidates {
            out.entry(c.artifact).or_insert((c.rejected_in.unwrap_or(f.round), c.checks));
        }
    }
    Ok(out)
}

/// Runs every check on every one of `digests`, each a Check in a unit of its own, all at once, and
/// records every result, in the order of the candidates and of the checks, before anything else
/// (FS-181, FS-198). A result this attempt recorded already — before drome stopped — is not run
/// again.
async fn check(d: &Arc<Drome>, a: &Arc<Attempt>, checks: &[Resolved], digests: &[String]) -> Result<HashMap<String, Vec<FusedCheck>>, String> {
    let mut out: HashMap<String, Vec<FusedCheck>> = HashMap::new();
    let recorded = d.db.records_where(&a.job, Check::KIND, "fuse", &a.id).map_err(|e| e.to_string())?;
    let earlier = |digest: &str, check: &Resolved| {
        recorded.iter().find_map(|(_, _, b)| {
            let c: Check = serde_json::from_value(b.clone()).ok()?;
            (c.candidate.as_deref() == Some(digest) && c.check == check.name && c.version == json!(check.version))
                .then(|| FusedCheck { check: c.check, version: c.version, result: c.result, detail: c.detail })
        })
    };
    let mut runs = Vec::new();
    for digest in digests {
        for check in checks {
            if let Some(c) = earlier(digest, check) {
                out.entry(digest.clone()).or_default().push(c);
                continue;
            }
            if !d.store.has(digest) {
                return Err("a candidate is not in the store".into());
            }
            let (d, a, check, digest) = (d.clone(), a.clone(), check.clone(), digest.clone());
            runs.push(async move {
                let (found, unit) = crate::checker::run_check(&d, &a, &check, &digest).await;
                (digest, check, found, unit)
            });
        }
    }
    let mut recs = Vec::new();
    let mut made = Vec::new();
    for (digest, check, found, unit) in futures_util::future::join_all(runs).await {
        let detail = d.store.put(&found.report).map_err(|e| e.to_string())?;
        crate::labels::stored(d, a, &[&detail])?;
        let streams = match crate::streams::of_check(d, a, &check.name, &unit)? {
            Some((r, s)) => {
                recs.extend(r);
                Some(s)
            }
            None => None,
        };
        let rec = Check {
            streams,
            fence_removed: None,
            emitted: None,
            attempt: a.id.clone(),
            artifact: digest.clone(),
            check: check.name.clone(),
            version: json!(check.version),
            result: found.result.into(),
            detail: detail.clone(),
            ran_in: unit,
            candidate: Some(digest.clone()),
            fuse: Some(a.id.clone()),
        };
        recs.push(rec.record());
        made.push((digest, FusedCheck { check: check.name.clone(), version: json!(check.version), result: found.result.into(), detail }));
    }
    if !recs.is_empty() {
        d.db.append(&a.job, "", &recs).map_err(|e| e.to_string())?;
        for (digest, result) in made {
            out.entry(digest).or_default().push(result);
        }
    }
    // In the order the fuse declares its checks, whatever order they finished in.
    for list in out.values_mut() {
        list.sort_by_key(|c| checks.iter().position(|k| k.name == c.check).unwrap_or(usize::MAX));
    }
    Ok(out)
}

/// Each candidate as the fuse decided on it: a survivor is one every check passed; one whose
/// digest a round rejected before is rejected again, naming that round (FS-371).
fn decide(candidates: &[Candidate], checked: &HashMap<String, Vec<FusedCheck>>, before: &HashMap<String, (u64, Vec<FusedCheck>)>) -> Vec<FusedCandidate> {
    candidates
        .iter()
        .map(|c| match before.get(&c.artifact) {
            Some((round, checks)) => FusedCandidate {
                artifact: c.artifact.clone(),
                branch: c.branch,
                attempt: c.attempt.clone(),
                checks: checks.clone(),
                survived: false,
                rejected_in: Some(*round),
            },
            None => {
                let checks: Vec<FusedCheck> = checked.get(&c.artifact).cloned().unwrap_or_default();
                FusedCandidate {
                    artifact: c.artifact.clone(),
                    branch: c.branch,
                    attempt: c.attempt.clone(),
                    survived: checks.iter().all(|k| k.result == "pass"),
                    checks,
                    rejected_in: None,
                }
            }
        })
        .collect()
}

/// Records the fuse's decision and hands over what it emits, which is then checked against the
/// fuse's own contract and published as any output is: a candidate unchanged, or, for a
/// synthesis, `synthesis`, a new artifact.
#[allow(clippy::too_many_arguments)]
async fn emit(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    f: &Fuse,
    round: u64,
    candidates: Vec<FusedCandidate>,
    rule: &str,
    ranking: Option<Vec<Vec<String>>>,
    chosen: String,
    synthesis: Option<Vec<u8>>,
) -> Result<(), String> {
    let output = match &synthesis {
        Some(bytes) => {
            let digest = d.store.put(bytes).map_err(|e| e.to_string())?;
            crate::labels::stored(d, a, &[&digest])?;
            digest
        }
        None => chosen.clone(),
    };
    let fused = Fused {
        attempt: a.id.clone(),
        of: f.of.clone(),
        round,
        mode: f.mode.clone(),
        candidates,
        rule: rule.into(),
        ranking,
        chosen: synthesis.is_none().then_some(chosen),
        from: None,
        after: None,
    };
    d.db.append(&a.job, "", &[fused.record(), Emitted { attempt: a.id.clone(), output: output.clone() }.record()]).map_err(|e| e.to_string())?;
    a.emitted.store(true, Ordering::SeqCst);
    d.log(format!("{}: the fuse of {} emitted {output}, by the rule {rule}", a.id, f.of));
    d.seams.published(&a.job, &a.job_name, &a.node, 1);
    if f.mode == "firstPass" {
        cancel_rest(d, &a.job, &f.of, &a.node).await?;
    }
    crate::checker::publish(d.clone(), a.clone(), output).await;
    Ok(())
}

/// What the publication of a fuse's output carries of its decision: the `seq` of its `fused`
/// record (ARCHITECTURE.md, "The judge").
pub fn fused_seq(d: &Drome, a: &Attempt) -> Option<Value> {
    crate::fanout::fuse_of(&a.decl)?;
    d.db.seq_of(&a.job, Fused::KIND, "attempt", &a.id).ok().flatten().map(|s| json!(s))
}

/// Once a `firstPass` fuse has emitted: every attempt of the node it fuses still running is
/// cancelled, its unit stopped, and the node has succeeded, so no branch starts another (FS-188).
/// An attempt that has handed over its output already is left to be published, and not checked.
async fn cancel_rest(d: &Arc<Drome>, job: &str, of: &str, fuse: &str) -> Result<(), String> {
    let live: Vec<Arc<Attempt>> =
        d.attempts.lock().unwrap().values().filter(|x| x.job == job && x.node == of && !x.is_done_in_unit()).cloned().collect();
    let running = d.db.node(job, of).map_err(|e| e.to_string())?.is_some_and(|n| n.state == "running");
    if running {
        d.db.append(job, "", &[NodeState::new(of, "success", Some("success")).record()]).map_err(|e| e.to_string())?;
    }
    for x in live {
        d.log(format!("{}: cancelled, since the firstPass fuse {fuse} has emitted", x.id));
        runner::end(d, &x, Ending::cancelled_only(format!("the firstPass fuse {fuse} emitted another candidate"))).await;
    }
    Ok(())
}

/// No candidate survived: the fuse's attempt fails `upstream`, from the structural fact of its
/// checks, with no question, and emits nothing (FS-370). The fanned-out node then runs a new
/// round, each branch with its retry allowance whole; or, if every candidate was one the fuse had
/// rejected before, it is blocked with a question for a person (FS-371).
async fn reject(d: &Arc<Drome>, a: &Arc<Attempt>, f: &Fuse, round: u64, candidates: Vec<FusedCandidate>) -> Result<(), String> {
    let again = candidates.iter().all(|c| c.rejected_in.is_some());
    let mine = d.db.records_where(&a.job, Check::KIND, "fuse", &a.id).map_err(|e| e.to_string())?;
    let failed: Vec<(i64, String)> = mine
        .into_iter()
        .filter(|(_, _, b)| b["result"] != "pass")
        .map(|(seq, _, b)| (seq, b["detail"].as_str().unwrap_or_default().to_string()))
        .collect();
    let mut evidence: Vec<String> = failed.iter().map(|(_, detail)| detail.clone()).collect();
    if evidence.is_empty() {
        evidence = unique(candidates.iter().flat_map(|c| c.checks.iter().filter(|k| k.result != "pass").map(|k| k.detail.clone())));
    }
    let checks: Vec<String> = unique(
        candidates.iter().flat_map(|c| c.checks.iter().filter(|k| k.result != "pass").map(|k| format!("{}@{}", k.check, version_text(&k.version)))),
    );
    let reason = if again {
        format!("the fuse's checks had rejected every candidate of round {round} of {} already", f.of)
    } else {
        format!("the fuse's checks rejected every candidate of round {round} of {}", f.of)
    };
    let fused = Fused {
        attempt: a.id.clone(),
        of: f.of.clone(),
        round,
        mode: f.mode.clone(),
        candidates,
        rule: "rejected".into(),
        ranking: None,
        chosen: None,
        from: None,
        after: None,
    };
    let question = if again { Some(question_id(d, &a.job, &f.of, round)?) } else { None };
    // FS-371's question, as the router finishes it (4.2).
    let asked = question.as_ref().map(|q| {
        let mut asked = Question {
            question: q.clone(),
            node: f.of.clone(),
            addressed_to: "person".into(),
            raised_by: RAISED_BY.into(),
            needed: format!("whether {} runs another round, or fails", f.of),
            why: format!(
                "every candidate of round {round} of {} has the digest of one the fuse {} rejected already, by {}; another round would only repeat them",
                f.of,
                a.node,
                checks.join(", ")
            ),
            options: vec!["retry".into(), "fail".into()],
            waiting: vec![f.of.clone(), a.node.clone()],
            route: vec!["person".into()],
            deadline: None,
            on_expiry: None,
            default: None,
            names: Some(Names { checks: Some(checks.clone()), fuse: Some(a.node.clone()), ..Names::of("", None, None) }),
            attempt: Some(a.id.clone()),
            from: None,
            labels: None,
            text: None,
        };
        crate::questions::finish(d, &a.job, &mut asked);
        asked
    });
    let job = a.job.clone();
    let recorded = runner::end_with(d, a, |first| {
        let mut records: Vec<i64> = failed.iter().map(|(seq, _)| *seq).collect();
        // Rejected before, the candidates' evidence is the round that rejected them: this
        // attempt's decision, which names it.
        if records.is_empty() {
            records.push(first);
        }
        let ended = AttemptEnded {
            attempt: a.id.clone(),
            outcome: "failed".into(),
            class: Some("upstream".into()),
            class_source: Some("structural".into()),
            evidence: evidence.clone(),
            evidence_records: records,
            reason: Some(reason.clone()),
            overruled: vec![],
            text: None,
            streams: None,
        };
        let mut recs = vec![fused.record(), ended.record()];
        if let Some(q) = &asked {
            recs.push(NodeState::new(&f.of, "blocked", None).record());
            recs.push(q.record());
        }
        recs
    })
    .await?;
    if !recorded {
        return Ok(());
    }
    d.log(format!("{}: {reason}", a.id));
    if question.is_none() {
        new_round(d, &job, &f.of, &a.id, round + 1).await;
    }
    Ok(())
}

/// A version as `name@version` gives it: a number as it is, anything else as its JSON.
fn version_text(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        other => other.to_string(),
    }
}

/// The id of the question FS-371 raises: `<node>-rejected`, or, if that one was asked in an
/// earlier round, `<node>-rejected-<round>`.
fn question_id(d: &Drome, job: &str, node: &str, round: u64) -> Result<String, String> {
    let plain = format!("{node}-rejected");
    Ok(if d.db.question(job, &plain).map_err(|e| e.to_string())?.is_some() { format!("{plain}-{round}") } else { plain })
}

/// Starts round `round` of the fanned-out node: every branch again, in one append, each after the
/// fuse's attempt that rejected the round before (FS-370).
async fn new_round(d: &Arc<Drome>, job: &str, of: &str, after: &str, round: u64) {
    let start = Start { replaces: Some(after.into()), kind: Some(REJECTED), after: Some(after.into()), round: Some(round), ..Start::default() };
    runner::start_node(d, job, of, start).await;
}

// --- the judge

/// The function definition of drome's `drome_rank`, as the judge sees it.
fn rank_tool() -> Value {
    json!({"type": "function", "function": {
        "name": RANK,
        "description": "Rank the candidates, best first: a list of tiers, each a list of candidates ranked equal, named by their labels (c1, c2, ...) or their digests.",
        "parameters": {
            "type": "object",
            "properties": {"ranking": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}}},
            "required": ["ranking"],
        },
    }})
}

fn read_tool() -> Value {
    json!({"type": "function", "function": {
        "name": proxy::READ,
        "description": "Read a candidate by its digest, when it is too long to be given whole.",
        "parameters": {"type": "object", "properties": {"reference": {"type": "string"}}, "required": ["reference"]},
    }})
}

/// The label of the candidate presented `k`-th, from 0.
fn label(k: usize) -> String {
    format!("c{}", k + 1)
}

/// A ranking as drome applies it (FS-183, FS-184): each entry, a label of the order presented or
/// a digest, taken if it is a survivor and not yet ranked, and dropped otherwise, whatever the
/// judge meant by it; a survivor left out goes last, in the order presented. Each tier keeps the
/// order presented, so the one ranked first is the first tier's earliest. Returns the tiers, as
/// digests; none when the ranking names no survivor, which is no ranking (ARCHITECTURE.md, "A
/// ranking must name a survivor").
pub fn apply_ranking(ranking: &Value, order: &[String], survivors: &HashSet<String>) -> Option<Vec<Vec<String>>> {
    let position = |digest: &String| order.iter().position(|o| o == digest).unwrap_or(usize::MAX);
    let mut seen = HashSet::new();
    let mut tiers = Vec::new();
    for tier in ranking.as_array().into_iter().flatten() {
        let entries: Vec<&Value> = match tier {
            Value::Array(items) => items.iter().collect(),
            single => vec![single],
        };
        let mut t: Vec<String> = entries
            .into_iter()
            .filter_map(Value::as_str)
            .filter_map(|e| match e.strip_prefix('c').and_then(|n| n.parse::<usize>().ok()) {
                Some(k) if k >= 1 && !canon::is_digest(e) => order.get(k - 1).cloned(),
                _ => Some(e.to_string()),
            })
            .filter(|digest| survivors.contains(digest) && seen.insert(digest.clone()))
            .collect();
        t.sort_by_key(|x| position(x));
        if !t.is_empty() {
            tiers.push(t);
        }
    }
    if tiers.is_empty() {
        return None;
    }
    let left: Vec<String> = order.iter().filter(|o| survivors.contains(*o) && !seen.contains(*o)).cloned().collect();
    if !left.is_empty() {
        tiers.push(left);
    }
    Some(tiers)
}

/// The conversation's opening: an agent fuse's instructions and task; a program fuse's drome's
/// own line (ARCHITECTURE.md, "The judge").
fn opening(a: &Attempt, of: &str) -> Vec<Value> {
    if a.is_program() {
        return vec![json!({"role": "system", "content": format!("drome: rank the candidates for the output of {of}")})];
    }
    context::fixed_messages(a.decl["instructions"].as_str().unwrap_or_default(), &a.skills, a.decl["task"].as_str().unwrap_or_default())
}

/// The survivors as a request presents them, in `order`: each its own `user` message, naming its
/// label, its attempt, its digest and its checks, then its content if it fits as an input does, or
/// its name, to read with `drome_read` (FS-179). Never a candidate's working history (FS-180).
fn presented(d: &Drome, judge: &Resolved, budget: u64, head: &[Value], order: &[String], entries: &[FusedCandidate]) -> Result<Vec<Value>, String> {
    let mut out: Vec<Value> = Vec::new();
    for (k, digest) in order.iter().enumerate() {
        let e = entries.iter().find(|e| e.artifact == *digest).ok_or("a survivor that is no candidate")?;
        let checks = if e.checks.is_empty() {
            "none".to_string()
        } else {
            e.checks.iter().map(|c| format!("{}@{} {}", c.check, version_text(&c.version), c.result)).collect::<Vec<_>>().join(", ")
        };
        let line = format!(
            "drome: candidate {}, from attempt {}, {digest}; checks: {checks}",
            label(k),
            e.attempt.as_deref().unwrap_or("unknown")
        );
        // One far larger than the budget could hold is named without being read (FS-727).
        let bytes = d.store.get_fitting(digest, budget).map_err(|e| e.to_string())?;
        let whole = bytes.and_then(|b| String::from_utf8(b).ok()).map(|text| json!({"role": "user", "content": format!("{line}\n{text}")}));
        let fits = whole.as_ref().is_some_and(|m| {
            let mut messages = head.to_vec();
            messages.extend(out.iter().cloned());
            messages.push(m.clone());
            context::sent_tokens(crate::cache::step(&judge.spec), &canon::to_vec(&context::request(judge.asked(), messages))) <= budget
        });
        match whole {
            Some(m) if fits => out.push(m),
            _ => out.push(json!({"role": "user", "content": format!("{line}; read it with {}", proxy::READ)})),
        }
    }
    Ok(out)
}

/// More than one candidate survived: the judge ranks them (FS-184). `select` emits the one ranked
/// first at its first `drome_rank`; `synthesise` answers the call and takes the judge's final
/// answer as the output (FS-186).
async fn judge(d: &Arc<Drome>, a: &Arc<Attempt>, f: &Fuse, round: u64, entries: Vec<FusedCandidate>) -> Result<(), String> {
    let judge = f.judge.clone().ok_or("more than one candidate survived, and the fuse has no judge")?;
    let survivors: Vec<String> = unique(entries.iter().filter(|e| e.survived).map(|e| e.artifact.clone()));
    let surviving: HashSet<String> = survivors.iter().cloned().collect();
    let budget = context::budget(&a.decl, &a.policy.spec, &judge.spec);
    // The judge is told which Model it is, and the budget counts the line (FS-450).
    let head = context::named(opening(a, &f.of), &context::model_line(&judge.name));
    let mut history: Vec<Value> = Vec::new();
    let mut ranking: Option<Vec<Vec<String>>> = None;
    let fault = |f: crate::unit_api::Fault| format!("{}: {}", f.error, f.reason);
    for _ in 0..MAX_REQUESTS {
        if let Some(ending) = gateway::over_budget(d, a).map_err(fault)? {
            runner::end(d, a, ending).await;
            return Ok(());
        }
        // Drawn at random for every request, and recorded with it (FS-185).
        let mut order = survivors.clone();
        order.shuffle(&mut rand::rng());
        let mut messages = head.clone();
        messages.extend(presented(d, &judge, budget, &head, &order, &entries)?);
        messages.extend(history.iter().cloned());
        let mut body = context::request(judge.asked(), messages);
        body["user"] = json!(a.id);
        body["tools"] = json!([rank_tool(), read_tool()]);
        let body = canon::to_vec(&body);
        let reads = survivors.iter().map(|s| (s.clone(), "input")).collect();
        let (call, message) = match gateway::request(d, a, &judge, body, "step", None, reads, Some(order.clone())).await.map_err(fault)? {
            Sent::Settled { call, message } => (call, message),
            Sent::Broken { fact, why, settlement } => {
                runner::end(d, a, gateway::broken(fact, &format!("the judge's request: {why}"), settlement)).await;
                return Ok(());
            }
            Sent::TooLong { settlement } => {
                let ending = Ending::fail(runner::CLASSIFIER_CLASS, "classifier", "the judge refused its request as too long", vec![Ev::Seq(settlement)]);
                runner::end(d, a, ending).await;
                return Ok(());
            }
            Sent::Gone | Sent::Refused(_) => return Ok(()),
        };
        let calls = gateway::tool_calls(&message);
        if calls.is_empty() {
            let content = message["content"].as_str().unwrap_or_default().to_string();
            return match (&ranking, f.mode.as_str()) {
                (Some(tiers), "synthesise") => {
                    let first = tiers[0][0].clone();
                    emit(d, a, f, round, entries, "judge", Some(tiers.clone()), first, Some(content.into_bytes())).await
                }
                _ => {
                    // An output that could not be checked: the judge answered before it ranked
                    // (ARCHITECTURE.md, "The judge").
                    let seq = d.db.seq_of(&a.job, Settlement::KIND, "call", &call).map_err(|e| e.to_string())?;
                    let ending = Ending::fail(
                        runner::CLASSIFIER_CLASS,
                        "classifier",
                        "the judge gave its final answer without ranking the candidates with drome_rank",
                        seq.into_iter().map(Ev::Seq).collect(),
                    );
                    runner::end(d, a, ending).await;
                    Ok(())
                }
            };
        }
        history.push(message.clone());
        for (i, tc) in calls.iter().enumerate() {
            let name = tc["function"]["name"].as_str().unwrap_or_default().to_string();
            let raw = tc["function"]["arguments"].as_str().unwrap_or("{}");
            let parsed: Option<Value> = serde_json::from_str(raw).ok();
            let arguments = parsed.clone().unwrap_or_else(|| Value::String(raw.to_string()));
            let from = FromResponse { response: call.clone(), index: i as u64 };
            let id = format!("{}-c{}", a.id, d.db.calls(&a.job, &a.id).map_err(|e| e.to_string())?.len() + 1);
            let mut is_error = false;
            let text = match name.as_str() {
                RANK => {
                    // Arguments that cannot be read, or a ranking that names no survivor, are no
                    // ranking: answered bad-ranking, and nothing changes (ARCHITECTURE.md, "A
                    // ranking must name a survivor").
                    let applied = parsed.as_ref().and_then(|p| apply_ranking(&p["ranking"], &order, &surviving));
                    match (applied, &ranking) {
                        (None, None) => {
                            is_error = true;
                            canon::to_string(&json!({"error": {"code": "bad-ranking"}}))
                        }
                        (Some(tiers), None) => {
                            ranking = Some(tiers);
                            canon::to_string(&json!({"ranked": true}))
                        }
                        (_, Some(_)) => canon::to_string(&json!({"ranked": true})),
                    }
                }
                proxy::READ => {
                    let reference = arguments["reference"].as_str().unwrap_or_default();
                    // As an attempt's read: past the spill limit, its head and tail (FS-728).
                    let read = entries.iter().any(|e| e.artifact == reference).then(|| proxy::read_result(d, &a.policy.spec, reference));
                    match read.transpose().map_err(|e| e.to_string())?.flatten() {
                        Some((text, _)) => text,
                        None => canon::to_string(&json!({"error": {"code": "not-readable"}})),
                    }
                }
                other => {
                    // Offered nothing else: a call to anything else is refused (FS-29, FS-30).
                    let digest = d.store.put(&canon::to_vec(&arguments)).map_err(|e| e.to_string())?;
                    let closing = Closing {
                        target: Some(Target { kind: "tool".into(), name: other.into(), version: None, call: None }),
                        from: Some(from.clone()),
                        attempt: Some(a.id.clone()),
                        arguments: Some(digest),
                        ..Closing::of(&id, "refused", format!("{other} is not offered to the judge of {}", a.node))
                    };
                    d.db.append(&a.job, "", &[closing.record()]).map_err(|e| e.to_string())?;
                    history.push(json!({"role": "tool", "tool_call_id": tc["id"], "content": canon::to_string(&json!({"error": {"code": "refused"}}))}));
                    continue;
                }
            };
            proxy::own_record(d, a, &id, &name, &arguments, Some(from), &text, is_error).await.map_err(fault)?;
            history.push(json!({"role": "tool", "tool_call_id": tc["id"], "content": text}));
        }
        // `select` ends the conversation at the first drome_rank.
        if let (Some(tiers), "select") = (&ranking, f.mode.as_str()) {
            let first = tiers[0][0].clone();
            return emit(d, a, f, round, entries, "judge", Some(tiers.clone()), first, None).await;
        }
    }
    let ending = Ending::fail(runner::CLASSIFIER_CLASS, "classifier", &format!("the judge did not rank the candidates in {MAX_REQUESTS} requests"), vec![]);
    runner::end(d, a, ending).await;
    Ok(())
}

// --- firstPass

/// A `firstPass` fuse: each candidate of the round checked as it is published, in the order
/// published, and the first to pass every check emitted (FS-187). Once the fanned-out node's
/// branches have all ended with every candidate rejected, the round is rejected as any is.
async fn first_pass(d: &Arc<Drome>, a: &Arc<Attempt>, f: &Fuse) -> Result<(), String> {
    let before = rejected_before(d, a)?;
    let mut done: HashSet<String> = HashSet::new();
    let mut entries: Vec<FusedCandidate> = Vec::new();
    let mut round = 1;
    loop {
        if a.is_ended() {
            return Ok(());
        }
        // Whether the node's branches had all ended before the candidates are read, so none
        // published in between is missed.
        let ended = d.db.node(&a.job, &f.of).map_err(|e| e.to_string())?.is_some_and(|n| n.state != "running");
        for c in published(d, &a.job, &f.of)? {
            if !done.insert(c.artifact.clone()) {
                continue;
            }
            round = c.round;
            if !read(d, a, std::slice::from_ref(&c)).await? {
                return Ok(());
            }
            let checked = if before.contains_key(&c.artifact) { HashMap::new() } else { check(d, a, &f.checks, std::slice::from_ref(&c.artifact)).await? };
            let entry = decide(std::slice::from_ref(&c), &checked, &before).remove(0);
            let passed = entry.survived;
            entries.push(entry);
            if passed {
                return emit(d, a, f, round, entries, "first pass", None, c.artifact.clone(), None).await;
            }
        }
        if ended {
            if entries.is_empty() {
                return Err(format!("{} ended with no candidate of its round", f.of));
            }
            return reject(d, a, f, round, entries).await;
        }
        tokio::time::sleep(POLL).await;
    }
}

// --- what follows a round, and an answer

/// Whether the fuse `fuse` waits for a round of the node it fuses: it is running, and its last
/// attempt was rejected. Returns that attempt.
fn waiting(d: &Drome, job: &str, fuse: &str) -> Result<Option<String>, String> {
    let running = d.db.node(job, fuse).map_err(|e| e.to_string())?.is_some_and(|n| n.state == "running");
    let last = d.db.attempts(job, fuse).map_err(|e| e.to_string())?.pop();
    Ok(last.filter(|l| running && l.outcome.as_deref() == Some("failed") && l.class.as_deref() == Some("upstream")).map(|l| l.attempt))
}

/// Whether a round started after the fuse's attempt `after`: for its rejection, or for the
/// complaint that attempt was started for (3.4).
fn round_started(d: &Drome, job: &str, of: &str, after: &str) -> Result<bool, String> {
    let complaint = runner::started_record(d, job, after)?.and_then(|s| s.recovery).filter(|r| r.kind == crate::complaint::KIND).map(|r| r.after);
    let recs = d.db.records_where(job, AttemptStarted::KIND, "node", of).map_err(|e| e.to_string())?;
    Ok(recs.into_iter().filter_map(|(_, _, b)| serde_json::from_value::<AttemptStarted>(b).ok()).any(|s| {
        s.recovery.is_some_and(|r| (r.kind == REJECTED && r.after == after) || (r.kind == crate::complaint::KIND && Some(&r.after) == complaint.as_ref()))
    }))
}

// --- a complaint about the fuse's output (ARCHITECTURE.md, "A complaint about a fuse's output")

/// The `fused` record at `seq`, of the fuse's job.
fn fused_at(d: &Drome, job: &str, seq: i64) -> Result<Option<Fused>, String> {
    let recs = d.db.records_of(job, Fused::KIND).map_err(|e| e.to_string())?;
    Ok(recs.into_iter().find(|(s, _, _)| *s == seq).and_then(|(_, _, b)| serde_json::from_value(b).ok()))
}

/// The `fused` record that decided the fuse's latest publication of `output`, with its seq.
fn decided(d: &Drome, job: &str, fuse: &str, output: &str) -> Result<Option<(i64, Fused)>, String> {
    let pubs = d.db.records_where(job, Publication::KIND, "node", fuse).map_err(|e| e.to_string())?;
    let Some(seq) = pubs.iter().rev().find(|(_, _, b)| b["artifact"] == output).and_then(|(_, _, b)| b["fused"].as_i64()) else { return Ok(None) };
    Ok(fused_at(d, job, seq)?.map(|f| (seq, f)))
}

/// A complaint about the fuse's output. Chosen by a `select` ranking, the next candidate in that
/// ranking is promoted, with no check of the fuse's and no model request (FS-202); anything else —
/// no candidate left, a `synthesise` or `firstPass` fuse, the one survivor — re-derives the node
/// the fuse fuses, in a new round (FS-203).
async fn complained(d: &Arc<Drome>, a: &Arc<Attempt>, f: &Fuse, call: &str) -> Result<(), String> {
    let (_, input, _) = crate::complaint::stated(d, &a.job, call)?.ok_or("the complaint that started it is not recorded")?;
    // The ranking the output came from: its own, or the one a promotion followed.
    let ranked = match decided(d, &a.job, &a.node, &input)? {
        Some((seq, r)) if r.rule == "judge" && f.mode == "select" => Some((seq, r)),
        Some((_, p)) if p.rule == "promoted" => match p.from {
            Some(from) => fused_at(d, &a.job, from)?.map(|r| (from, r)),
            None => None,
        },
        _ => None,
    };
    if let Some((from, r)) = ranked {
        if promote(d, a, f, call, &input, from, r).await? {
            return Ok(());
        }
    }
    if a.is_ended() {
        return Ok(());
    }
    rederive(d, a, f, call).await
}

/// Emits the next candidate of the ranking `r`, the `fused` record at `from`, after every one the
/// fuse has emitted from it, skipping any retention dropped and any with the digest complained
/// about; one that fails the fuse's contract is recorded and skipped for the next. False when no
/// candidate is left.
async fn promote(d: &Arc<Drome>, a: &Arc<Attempt>, f: &Fuse, call: &str, input: &str, from: i64, r: Fused) -> Result<bool, String> {
    let flat: Vec<String> = r.ranking.clone().unwrap_or_default().into_iter().flatten().collect();
    let mut emitted: HashSet<String> = r.chosen.iter().cloned().collect();
    for body in d.db.bodies(&a.job, Fused::KIND).map_err(|e| e.to_string())? {
        if let Ok(p) = serde_json::from_value::<Fused>(body) {
            if p.rule == "promoted" && p.from == Some(from) {
                emitted.extend(p.chosen);
            }
        }
    }
    let after = flat.iter().rposition(|c| emitted.contains(c)).map(|i| i + 1).unwrap_or(0);
    let candidates: Vec<Candidate> = r
        .candidates
        .iter()
        .map(|c| Candidate { artifact: c.artifact.clone(), branch: c.branch, attempt: c.attempt.clone(), round: r.round })
        .collect();
    for next in &flat[after.min(flat.len())..] {
        if next == input || crate::retention::dropped(d, next)?.is_some() || !d.store.has(next) {
            continue;
        }
        // Its output carries the labels of every candidate, as the ranking's did (FS-191).
        if !read(d, a, &candidates).await? {
            return Ok(true);
        }
        match crate::checker::contract(d, a, next).await? {
            crate::checker::Contract::Failed { name, .. } => {
                d.log(format!("{}: the runner-up {next} did not pass {name}; the next is tried", a.id));
                continue;
            }
            crate::checker::Contract::Passed(passed) => {
                let fused = Fused {
                    attempt: a.id.clone(),
                    of: f.of.clone(),
                    round: r.round,
                    mode: f.mode.clone(),
                    candidates: r.candidates.clone(),
                    rule: "promoted".into(),
                    ranking: r.ranking.clone(),
                    chosen: Some(next.clone()),
                    from: Some(from),
                    after: Some(call.into()),
                };
                d.db.append(&a.job, "", &[fused.record(), Emitted { attempt: a.id.clone(), output: next.clone() }.record()]).map_err(|e| e.to_string())?;
                a.emitted.store(true, Ordering::SeqCst);
                d.log(format!("{}: the fuse promotes {next}, the runner-up of its ranking, for the complaint {call}", a.id));
                crate::checker::publish_passed(d, a, next, passed).await?;
                return Ok(true);
            }
        }
    }
    Ok(false)
}

/// The fuse's attempt ends at once, and the node it fuses runs a new round, each first request
/// told of the complaint (FS-203). What the fuse then emits, from that round's candidates alone,
/// supersedes the output complained about.
async fn rederive(d: &Arc<Drome>, a: &Arc<Attempt>, f: &Fuse, call: &str) -> Result<(), String> {
    let reason = format!("the complaint {call} re-derives {}: no runner-up is left to promote", f.of);
    let recorded = runner::end_with(d, a, |_| {
        vec![
            AttemptEnded {
                attempt: a.id.clone(),
                outcome: "failed".into(),
                class: Some("upstream".into()),
                class_source: Some("structural".into()),
                reason: Some(reason.clone()),
                ..Default::default()
            }
            .record(),
        ]
    })
    .await?;
    if !recorded {
        return Ok(());
    }
    d.log(format!("{}: {reason}", a.id));
    let round = current_round(d, &a.job, &f.of)? + 1;
    let last = d.db.attempts(&a.job, &f.of).map_err(|e| e.to_string())?.pop().map(|x| x.attempt);
    let start = Start { replaces: last, kind: Some(crate::complaint::KIND), after: Some(call.into()), round: Some(round), ..Start::default() };
    runner::start_node(d, &a.job, &f.of, start).await;
    Ok(())
}

/// After a candidate of `node` is published, or its last branch ends: a `firstPass` fuse starts
/// with its first candidate (FS-187); a fuse waiting for a round starts its next attempt on the
/// round's candidates, at the first for `firstPass` and once every branch has ended otherwise; and
/// a round with no candidate at all ends the fuse too (FS-178).
pub fn spawn_follow(d: &Arc<Drome>, job: &str, node: &str) {
    let (d, job, node) = (d.clone(), job.to_string(), node.to_string());
    tokio::spawn(async move {
        if let Err(e) = follow(&d, &job, &node).await {
            d.log(format!("{job}/{node}: what follows for its fuse could not be started: {e}"));
        }
    });
}

async fn follow(d: &Arc<Drome>, job: &str, node: &str) -> Result<(), String> {
    let Some(fuse) = fuse_node_of(d, job, node)? else { return Ok(()) };
    let first_pass = is_first_pass(d, job, &fuse)?;
    let state = d.db.node(job, &fuse).map_err(|e| e.to_string())?.map(|n| n.state).unwrap_or_default();
    if state == "admitted" {
        if first_pass {
            runner::start_node(d, job, &fuse, Start::default()).await;
        }
        return Ok(());
    }
    let Some(last) = waiting(d, job, &fuse)? else { return Ok(()) };
    if !round_started(d, job, node, &last)? {
        return Ok(());
    }
    let of_state = d.db.node(job, node).map_err(|e| e.to_string())?.map(|n| n.state).unwrap_or_default();
    if of_state == "failed" {
        let mut rec = NodeState::new(&fuse, "failed", Some("failed"));
        rec.reason = Some(format!("no branch of {node} produced a candidate in its new round"));
        d.db.append(job, "", &[rec.record()]).map_err(|e| e.to_string())?;
        return Ok(());
    }
    let ready = match first_pass {
        true => runner::readiness(d, job, &fuse)?,
        false if of_state == "success" => runner::readiness(d, job, &fuse)?,
        false => None,
    };
    if let Some(ready) = ready {
        let start = Start { replaces: Some(last), kind: Some(ROUND), records: vec![ready.record()], ..Start::default() };
        runner::start_node(d, job, &fuse, start).await;
    }
    Ok(())
}

/// The answer to the question of candidates rejected twice alike (FS-371): `retry` runs another
/// round; anything else fails the fanned-out node, `capability`, and its fuse with it.
pub async fn answered(d: &Arc<Drome>, job: &str, q: &crate::db::QuestionRow, mut answer: Vec<Record>) -> Result<(), String> {
    let text = answer.last().and_then(|a| a.body["answer"].as_str()).unwrap_or_default().to_string();
    let fuse = q.names.as_ref().and_then(|n| n.fuse.clone()).unwrap_or_default();
    let after = q.attempt.clone().unwrap_or_default();
    if text == "retry" {
        d.db.append(job, "", &answer).map_err(|e| e.to_string())?;
        let round = current_round(d, job, &q.node)? + 1;
        new_round(d, job, &q.node, &after, round).await;
        return Ok(());
    }
    let mut failed = NodeState::new(&q.node, "failed", Some("failed"));
    failed.class = Some("capability".into());
    failed.reason = Some(format!("a person answered {}, not retry: its fuse {fuse} rejected its candidates twice alike", q.question));
    let mut fuse_failed = NodeState::new(&fuse, "failed", Some("failed"));
    fuse_failed.reason = Some(format!("{} failed: its candidates were rejected twice alike", q.node));
    answer.extend([failed.record(), fuse_failed.record()]);
    d.db.append(job, "", &answer).map_err(|e| e.to_string())?;
    Ok(())
}

/// What a round's attempt is told of the rejection that started it (FS-370): the fuse, the round
/// it rejected, and each check's result on each candidate of it, with its detail. None for an
/// attempt no rejection started.
pub struct Rejection {
    pub fuse: String,
    pub round: u64,
    /// `(check, version, result, candidate, detail)`, candidate by candidate, check by check.
    pub checks: Vec<(String, String, String, String, String)>,
}

pub fn rejection(d: &Drome, job: &str, recovery: Option<&Recovery>) -> Result<Option<Rejection>, String> {
    let Some(r) = recovery.filter(|r| r.kind == REJECTED) else { return Ok(None) };
    let fused = d.db.records_where(job, Fused::KIND, "attempt", &r.after).map_err(|e| e.to_string())?;
    let Some(f) = fused.last().and_then(|(_, _, b)| serde_json::from_value::<Fused>(b.clone()).ok()) else { return Ok(None) };
    let started = d.db.records_where(job, AttemptStarted::KIND, "attempt", &r.after).map_err(|e| e.to_string())?;
    let fuse = started.last().and_then(|(_, _, b)| b["node"].as_str().map(str::to_string)).unwrap_or_default();
    let mut checks = Vec::new();
    let mut seen = HashSet::new();
    for c in &f.candidates {
        if !seen.insert(c.artifact.clone()) {
            continue;
        }
        for k in &c.checks {
            checks.push((k.check.clone(), version_text(&k.version), k.result.clone(), c.artifact.clone(), k.detail.clone()));
        }
    }
    Ok(Some(Rejection { fuse, round: f.round, checks }))
}

impl Rejection {
    /// As the first request of a round's attempt carries it, after its fixed parts and inputs.
    pub fn message(&self) -> String {
        let mut out = format!("drome: the fuse {} rejected every candidate of round {}:", self.fuse, self.round);
        for (check, version, result, candidate, detail) in &self.checks {
            out.push_str(&format!("\n{check}@{version} {result} on {candidate}, detail {detail}"));
        }
        out
    }

    /// As a program finds it in `GET /v1/attempt`.
    pub fn to_json(&self) -> Value {
        let checks: Vec<Value> = self
            .checks
            .iter()
            .map(|(check, version, result, candidate, detail)| {
                json!({"check": check, "version": version, "result": result, "candidate": candidate, "detail": detail})
            })
            .collect();
        json!({"fuse": self.fuse, "round": self.round, "checks": checks})
    }
}

/// After a restart, a fuse whose last attempt was rejected: the round it called for, or its
/// question, if drome stopped before either was recorded; then its next attempt, as `follow`
/// decides. Returns false for a fuse whose last attempt failed otherwise, which recovers as any
/// node does.
pub async fn go_on(d: &Arc<Drome>, job: &str, fuse: &str) -> Result<bool, String> {
    let Some(last) = waiting(d, job, fuse)? else { return Ok(false) };
    let Some(of) = runner::fuses(d, job, fuse)? else { return Ok(false) };
    let fused = d.db.records_where(job, Fused::KIND, "attempt", &last).map_err(|e| e.to_string())?;
    let Some(f) = fused.last().and_then(|(_, _, b)| serde_json::from_value::<Fused>(b.clone()).ok()) else { return Ok(false) };
    let asked = d.db.bodies(job, Question::KIND).map_err(|e| e.to_string())?.iter().any(|q| q["attempt"] == last.as_str());
    if !asked && !round_started(d, job, &of, &last)? && f.candidates.iter().any(|c| c.rejected_in.is_none()) {
        new_round(d, job, &of, &last, f.round + 1).await;
    }
    follow(d, job, &of).await?;
    Ok(true)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d(n: u8) -> String {
        format!("{n:x}").repeat(64)
    }

    #[test]
    fn a_ranking_is_applied_to_the_survivors_alone() {
        let order = vec![d(1), d(2), d(3)];
        let survivors: HashSet<String> = order.iter().cloned().collect();
        assert_eq!(apply_ranking(&json!([["c3"], ["c1"], ["c2"]]), &order, &survivors), Some(vec![vec![d(3)], vec![d(1)], vec![d(2)]]));
        // A rejected candidate named by its digest is dropped; what is left out goes last.
        let two: HashSet<String> = [d(1), d(2)].into_iter().collect();
        let got = apply_ranking(&json!([[d(3)], ["c2"]]), &order[..2], &two);
        assert_eq!(got, Some(vec![vec![d(2)], vec![d(1)]]));
        // Ranked equal, the earlier in the order presented is first.
        assert_eq!(apply_ranking(&json!([["c2", "c1"]]), &order, &survivors).unwrap()[0], vec![d(1), d(2)]);
        // A candidate named twice counts once.
        assert_eq!(apply_ranking(&json!([["c1"], ["c1", "c2"]]), &order[..2], &two), Some(vec![vec![d(1)], vec![d(2)]]));
    }

    #[test]
    fn a_ranking_that_names_no_survivor_is_no_ranking() {
        let order = vec![d(1), d(2), d(3)];
        let survivors: HashSet<String> = order.iter().cloned().collect();
        // Nothing usable, nothing at all, or only labels past those presented: never a fallback
        // to the order presented, which would emit a candidate the judge did not rank.
        assert_eq!(apply_ranking(&json!("best"), &order, &survivors), None);
        assert_eq!(apply_ranking(&Value::Null, &order, &survivors), None);
        assert_eq!(apply_ranking(&json!([]), &order, &survivors), None);
        assert_eq!(apply_ranking(&json!([["c4"], ["c5"]]), &order, &survivors), None);
        assert_eq!(apply_ranking(&json!([["c0"], [d(9)]]), &order, &survivors), None);
        // Naming only a rejected candidate names no survivor either.
        let two: HashSet<String> = [d(1), d(2)].into_iter().collect();
        assert_eq!(apply_ranking(&json!([[d(3)]]), &order, &two), None);
    }

    #[test]
    fn a_candidate_rejected_before_is_rejected_again_without_its_checks() {
        let c = |n: u8, b: u64| Candidate { artifact: d(n), branch: Some(b), attempt: Some(format!("a{b}")), round: 2 };
        let fail = FusedCheck { check: "chk".into(), version: json!(1), result: "fail".into(), detail: d(9) };
        let pass = FusedCheck { result: "pass".into(), ..fail.clone() };
        let before = HashMap::from([(d(1), (1, vec![fail.clone()]))]);
        let checked = HashMap::from([(d(2), vec![pass])]);
        let got = decide(&[c(1, 1), c(2, 2)], &checked, &before);
        assert_eq!((got[0].survived, got[0].rejected_in, got[0].checks.clone()), (false, Some(1), vec![fail]));
        assert_eq!((got[1].survived, got[1].rejected_in), (true, None));
    }

    #[test]
    fn a_rejection_names_each_check_and_candidate() {
        let r = Rejection { fuse: "f1".into(), round: 1, checks: vec![("chk".into(), "1".into(), "fail".into(), d(1), d(9))] };
        assert_eq!(r.message(), format!("drome: the fuse f1 rejected every candidate of round 1:\nchk@1 fail on {}, detail {}", d(1), d(9)));
    }
}
