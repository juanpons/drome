// SPDX-License-Identifier: Apache-2.0

//! Staleness (ARCHITECTURE.md, "Staleness", "Compensation"; FUNCTIONAL-SPECS.md, 2.3, FS-137 to
//! FS-145): when a node's output is superseded, every node that read it, and every node reading
//! from one, transitively, is stale; each is then handled as its declaration says.
//!
//! - A re-derived node that publishes a different digest supersedes its earlier output: the
//!   `publication` names it as `supersedes`, and a `supersession` record and one `stale` record per
//!   reader are appended with it. An identical digest supersedes nothing (FS-142).
//! - A stale node is handled once nothing it waits for is left: `continue` keeps its output,
//!   `discard` withdraws it, `re-derive` starts a new attempt once every input is settled, reading
//!   the current output of each — or records the node current again if none differs (FS-140,
//!   FS-141). Each is recorded in a `staleness` record.
//! - A stale effect that has settled an `acts` call is never re-derived: it blocks with one
//!   question per such call, naming its compensation (FS-143, FS-144). A compensation accepted is
//!   an act of drome's own, made once; once every one accepted has settled, the node is handled as
//!   its policy says, and a decline or a failure leaves it stale (FS-145).
//!
//! Everything here is decided from the log and the state tables, so `settle` can run after any
//! change, and after a restart, and do only what is left to do.
use std::collections::{HashSet, VecDeque};
use std::sync::Arc;

use serde_json::{Value, json};

use crate::Drome;
use crate::canon;
use crate::records::*;
use crate::runner::{self, Resolved, Start};

/// What raises a stale effect's question.
pub const STALE_EFFECT: &str = "stale-effect";

/// A node's staleness policy: `re-derive` when it declares none (FS-141).
pub fn policy(decl: &Value) -> String {
    decl["staleness"].as_str().unwrap_or("re-derive").to_string()
}

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// The artifact of the node's latest publication, whatever followed it.
pub fn last_published(d: &Drome, job: &str, node: &str) -> Result<Option<String>, String> {
    let pubs = answers(d, job, node)?;
    Ok(pubs.last().and_then(|(_, _, b)| b["artifact"].as_str().map(str::to_string)))
}

/// The publications of the node's final answer, in order: those of its named outputs left out
/// (2.6).
fn answers(d: &Drome, job: &str, node: &str) -> Result<Vec<(i64, String, Value)>, String> {
    let mut pubs = d.db.records_where(job, Publication::KIND, "node", node).map_err(err)?;
    pubs.retain(|(_, _, b)| crate::records::is_answer(b));
    Ok(pubs)
}

/// The artifact of the latest publication of the node's named output `output`, whatever followed
/// it (2.6, FS-674).
pub fn last_published_output(d: &Drome, job: &str, node: &str, output: &str) -> Result<Option<String>, String> {
    let pubs = d.db.records_where(job, Publication::KIND, "node", node).map_err(err)?;
    Ok(pubs.iter().rev().find(|(_, _, b)| b["output"] == output).and_then(|(_, _, b)| b["artifact"].as_str().map(str::to_string)))
}

/// The node's current output, and the attempt that published it: its latest publication, unless
/// it has been withdrawn since (FS-140).
pub fn current_output(d: &Drome, job: &str, node: &str) -> Result<Option<(String, String)>, String> {
    let pubs = answers(d, job, node)?;
    let Some((seq, _, body)) = pubs.last() else { return Ok(None) };
    let withdrawn = d.db.seq_of(job, Withdrawn::KIND, "node", node).map_err(err)?;
    if withdrawn.is_some_and(|w| w > *seq) {
        return Ok(None);
    }
    let text = |k: &str| body[k].as_str().unwrap_or_default().to_string();
    Ok(Some((text("artifact"), text("attempt"))))
}

/// A node made stale, and its attempt still running then, if one was: stopped once the
/// supersession is recorded.
pub struct Reader {
    pub node: String,
    pub running: Option<String>,
}

/// The nodes a supersession of `node`'s output `earlier` makes stale: every node whose inputs, as
/// its latest `ready` record names them, hold `earlier`, and every node reading from one of them,
/// transitively (FS-139). A node already stale, or asking about a stale effect, is not marked
/// again; nor is one waiting on its complaint about `node`'s output, which the replacement starts
/// again whatever its policy says (FS-152). The chain goes on through each.
pub fn readers(d: &Drome, job: &str, node: &str, earlier: &str) -> Result<Vec<Reader>, String> {
    readers_of(d, job, node, None, earlier)
}

/// `readers`, of the node's final answer (`output` none) or of its named output `output` (2.6,
/// FS-674): a node reads a named output only through the input that names it. Past the first
/// readers, the chain goes on through a node's final answer, never through its named outputs: each
/// of those is superseded on its own when that node publishes again, and only its own readers are
/// stale then.
pub fn readers_of(d: &Drome, job: &str, node: &str, output: Option<&str>, earlier: &str) -> Result<Vec<Reader>, String> {
    let nodes = d.db.nodes(job).map_err(err)?;
    let mut ready = Vec::new();
    for n in &nodes {
        ready.push((n.name.clone(), runner::ready_inputs(d, job, &n.name)?));
    }
    let mut queue: VecDeque<String> = ready
        .iter()
        .filter(|(_, inputs)| {
            inputs.iter().any(|i| i.dataset.is_none() && i.from == node && i.artifact == earlier && i.output.as_deref() == output)
        })
        .map(|(n, _)| n.clone())
        .collect();
    let mut seen: HashSet<String> = HashSet::from([node.to_string()]);
    let mut out = Vec::new();
    while let Some(r) = queue.pop_front() {
        if !seen.insert(r.clone()) {
            continue;
        }
        let state = nodes.iter().find(|n| n.name == r).map(|n| n.state.clone()).unwrap_or_default();
        let complained = crate::complaint::waiting(d, job, &r)?.is_some_and(|c| c.producer == node);
        if state != "stale" && !asking(d, job, &r)? && !complained {
            let last = d.db.attempts(job, &r).map_err(err)?.pop();
            let running = last.filter(|a| a.outcome.is_none()).map(|a| a.attempt);
            out.push(Reader { node: r.clone(), running });
        }
        queue.extend(
            ready.iter().filter(|(_, inputs)| inputs.iter().any(|i| i.dataset.is_none() && i.from == r && i.output.is_none())).map(|(n, _)| n.clone()),
        );
        // Every node created below a stale node is stale with it (FS-238).
        queue.extend(crate::growth::below(d, job, &r)?);
    }
    Ok(out)
}

/// Whether the node has an open question about a stale effect.
fn asking(d: &Drome, job: &str, node: &str) -> Result<bool, String> {
    Ok(d.db.questions(job, node).map_err(err)?.iter().any(|q| q.raised_by == STALE_EFFECT && q.open))
}

/// The records appended with a publication that supersedes `earlier`: the `supersession`, then
/// each reader's `stale` record and state. A `stale` record names the supersession by its seq,
/// which `link` fills in once the append knows it.
pub fn superseded(d: &Drome, job: &str, node: &str, earlier: &str, by: &str, stale: &[Reader]) -> Result<Vec<Record>, String> {
    superseded_output(d, job, node, None, earlier, by, stale)
}

/// `superseded`, of the node's final answer or of its named output `output` (2.6, FS-674).
pub fn superseded_output(
    d: &Drome,
    job: &str,
    node: &str,
    output: Option<&str>,
    earlier: &str,
    by: &str,
    stale: &[Reader],
) -> Result<Vec<Record>, String> {
    let mut recs = vec![Supersession { node: node.into(), artifact: earlier.into(), by: by.into(), output: output.map(str::to_string) }.record()];
    for r in stale {
        let outcome = d.db.node(job, &r.node).map_err(err)?.and_then(|n| n.outcome);
        recs.push(Stale { node: r.node.clone(), supersession: 0 }.record());
        recs.push(NodeState::new(&r.node, "stale", outcome.as_deref()).record());
    }
    Ok(recs)
}

/// Gives each `stale` record whose supersession is `0` — one in the same append — the seq of the
/// append's `supersession` record before it, `first` being the seq of the first record. An
/// attempt's outputs published together may supersede several (2.6).
pub fn link(mut recs: Vec<Record>, first: i64) -> Vec<Record> {
    let mut at = None;
    for (k, r) in recs.iter_mut().enumerate() {
        if r.kind == Supersession::KIND {
            at = Some(k);
        } else if let (Some(at), true) = (at, r.kind == Stale::KIND && r.body["supersession"] == 0) {
            r.body["supersession"] = json!(first + at as i64);
        }
    }
    recs
}

/// Stops the attempts of stale readers that were still running: each is `cancelled`, and its node
/// handled as its policy says (ARCHITECTURE.md, "Staleness").
pub async fn stop_running(d: &Arc<Drome>, stale: &[Reader]) {
    for id in stale.iter().filter_map(|r| r.running.as_ref()) {
        let a = d.attempts.lock().unwrap().get(id).cloned();
        if let Some(a) = a {
            runner::end(d, &a, runner::Ending::stale()).await;
        }
    }
}

/// Handles the job's stale nodes in a task of its own.
pub fn spawn_settle(d: &Arc<Drome>, job: &str) {
    let (d, job) = (d.clone(), job.to_string());
    tokio::spawn(async move { settle(&d, &job).await });
}

/// What handling the stale nodes left to do once recorded: attempts to launch, compensations to
/// make.
#[derive(Default)]
struct Actions {
    starts: Vec<(String, String)>,
    compensations: Vec<Compensation>,
}

/// A compensation whose intent is recorded, to be made.
struct Compensation {
    call: String,
    tool: Resolved,
    arguments: Value,
}

/// Handles every stale node of the job that can be handled now, and does what follows.
pub async fn settle(d: &Arc<Drome>, job: &str) {
    let actions = {
        let _one = d.staleness.lock().unwrap();
        decide(d, job)
    };
    let actions = match actions {
        Ok(a) => a,
        Err(e) => return d.log(format!("{job}: its stale nodes could not be handled: {e}")),
    };
    for (node, id) in actions.starts {
        match runner::attempt_of(d, job, &node, &id) {
            Ok(a) => runner::launch(d, a).await,
            Err(e) => d.log(format!("{id}: cannot start: {e}")),
        }
    }
    for c in actions.compensations {
        let (d, job) = (d.clone(), job.to_string());
        tokio::spawn(async move { compensate(&d, &job, c).await });
    }
}

fn decide(d: &Arc<Drome>, job: &str) -> Result<Actions, String> {
    let mut actions = Actions::default();
    if d.db.count("SELECT COUNT(*) FROM log WHERE job_id = ?1 AND kind = 'stale'", job).map_err(err)? == 0 {
        return Ok(actions);
    }
    if d.db.job(job).map_err(err)?.is_none_or(|j| j.cancelled || j.outcome.is_some()) {
        return Ok(actions);
    }
    let decl = runner::declaration(d, job)?;
    // Handling one node can settle another's input, so it goes round until nothing changes.
    loop {
        let mut changed = false;
        for n in d.db.nodes(job).map_err(err)? {
            changed |= handle(d, job, &runner::node_decl(&decl, &n.name), &n, &mut actions)?;
        }
        if !changed {
            return Ok(actions);
        }
    }
}

/// The seqs that say where a node stands: its latest `stale` record, the latest answer to a
/// question about its stale effects, and its latest `staleness` record.
struct Marks {
    stale: Option<i64>,
    answered: Option<i64>,
    handled: Option<i64>,
}

fn marks(d: &Drome, job: &str, node: &str) -> Result<Marks, String> {
    let last = |kind: &str| d.db.seq_of(job, kind, "node", node).map_err(err);
    let mut answered = None;
    for q in stale_questions(d, job, node, 0)? {
        answered = answered.max(d.db.seq_of(job, crate::records::Answer::KIND, "question", &q.question).map_err(err)?);
    }
    Ok(Marks { stale: last(Stale::KIND)?, answered, handled: last(Staleness::KIND)? })
}

/// Whether drome has something left to do for a stale node: it has been marked stale, or answered
/// about its stale effects, since it was last handled.
fn pending(m: &Marks) -> bool {
    m.stale.is_some() && m.stale.max(m.answered) > m.handled
}

/// A stale effect's question, as recorded.
struct Asked {
    question: String,
    call: String,
    compensation: String,
}

/// The node's questions about stale effects raised after the seq `after`.
fn stale_questions(d: &Drome, job: &str, node: &str, after: i64) -> Result<Vec<Asked>, String> {
    let recs = d.db.records_where(job, Question::KIND, "node", node).map_err(err)?;
    Ok(recs
        .into_iter()
        .filter(|(seq, _, b)| *seq > after && b["raisedBy"] == STALE_EFFECT)
        .map(|(_, _, b)| Asked {
            question: b["question"].as_str().unwrap_or_default().into(),
            call: b["names"]["call"].as_str().unwrap_or_default().into(),
            compensation: b["names"]["compensation"].as_str().unwrap_or("none").into(),
        })
        .collect())
}

/// Handles one node, if it is stale and can be handled now. Returns whether anything was
/// recorded.
fn handle(d: &Arc<Drome>, job: &str, decl: &Value, n: &crate::db::NodeRow, actions: &mut Actions) -> Result<bool, String> {
    let m = marks(d, job, &n.name)?;
    if !pending(&m) {
        return Ok(false);
    }
    // An attempt still running, or being checked, ends first.
    if d.db.attempts(job, &n.name).map_err(err)?.last().is_some_and(|a| a.outcome.is_none()) {
        return Ok(false);
    }
    // So does an act being made: one a person allowed after its attempt ended blocked is made by
    // drome itself, and a stale effect is never re-derived past an act that may yet settle (FS-143).
    if n.kind == "effect" && acts_in_flight(d, job, &n.name)? {
        return Ok(false);
    }
    let policy = policy(decl);
    let asked = stale_questions(d, job, &n.name, m.stale.unwrap_or(0))?;
    if !asked.is_empty() {
        return compensations(d, job, &n.name, &policy, decl, &asked, actions);
    }
    if n.kind == "effect" {
        let acts = uncompensated_acts(d, job, &n.name)?;
        if !acts.is_empty() {
            ask(d, job, &n.name, &policy, m.stale.unwrap_or(0), &acts)?;
            return Ok(true);
        }
    }
    apply(d, job, &n.name, &n.state, &policy, actions)
}

/// Whether an `acts` call of the node has its intent and no end yet.
fn acts_in_flight(d: &Drome, job: &str, node: &str) -> Result<bool, String> {
    for a in d.db.attempts(job, node).map_err(err)? {
        if d.db.calls(job, &a.attempt).map_err(err)?.iter().any(|c| c.class.as_deref() == Some("acts") && c.state == "pending") {
            return Ok(true);
        }
    }
    Ok(false)
}

/// The node's settled `acts` calls that no compensation has undone.
fn uncompensated_acts(d: &Drome, job: &str, node: &str) -> Result<Vec<crate::db::CallRow>, String> {
    let mut out = Vec::new();
    for a in d.db.attempts(job, node).map_err(err)? {
        for c in d.db.calls(job, &a.attempt).map_err(err)? {
            if c.class.as_deref() != Some("acts") || c.state != "settled" || compensation_of(d, job, &c.call)?.is_some() {
                continue;
            }
            out.push(c);
        }
    }
    Ok(out)
}

/// The compensation of the act `call` that settled successfully, if one did.
fn compensation_of(d: &Drome, job: &str, call: &str) -> Result<Option<String>, String> {
    for (_, _, b) in d.db.records_where(job, Intent::KIND, "compensates", call).map_err(err)? {
        let id = b["call"].as_str().unwrap_or_default();
        if made(d, job, id)? == Made::Settled {
            return Ok(Some(id.to_string()));
        }
    }
    Ok(None)
}

/// Where a compensation's call stands.
#[derive(Debug, PartialEq)]
enum Made {
    NotYet,
    InFlight,
    Settled,
    Failed,
}

fn made(d: &Drome, job: &str, call: &str) -> Result<Made, String> {
    let Some(row) = d.db.call(job, call).map_err(err)? else { return Ok(Made::NotYet) };
    Ok(match row.state.as_str() {
        "pending" => Made::InFlight,
        "settled" => {
            let output = row.output.as_deref().map(|o| d.store.get(o)).transpose().map_err(err)?.flatten();
            let failed = output.and_then(|o| serde_json::from_slice::<Value>(&o).ok()).is_none_or(|v| v["isError"] == true);
            if failed { Made::Failed } else { Made::Settled }
        }
        _ => Made::Failed,
    })
}

/// A stale effect asks before anything else (FS-143, FS-144): the node blocks with one question
/// for each settled act, naming the call, its tool, and its compensation as recorded in its intent.
fn ask(d: &Drome, job: &str, node: &str, policy: &str, stale: i64, acts: &[crate::db::CallRow]) -> Result<(), String> {
    let mut recs = vec![NodeState::new(node, "blocked", None).record()];
    for c in acts {
        let intent = d.db.intent(job, &c.call).map_err(err)?.unwrap_or_default();
        let compensation = match &intent["compensation"] {
            Value::Object(o) => match (o.get("tool").and_then(Value::as_str), o.get("version").and_then(Value::as_u64)) {
                // One call of a server Tool (11.1, FS-887).
                (Some(t), Some(v)) => crate::server_tools::pair_ref(t, v, o.get("call").and_then(Value::as_str)),
                (Some(t), None) => t.to_string(),
                _ => "none".into(),
            },
            _ => "none".into(),
        };
        let options = if compensation == "none" { vec!["decline".into()] } else { vec!["accept".into(), "decline".into()] };
        let mut q = Question {
            question: format!("{}-stale-{stale}", c.call),
            node: node.into(),
            addressed_to: "person".into(),
            raised_by: STALE_EFFECT.into(),
            needed: format!("whether to run the compensation {compensation} of call {} to {}", c.call, c.target_name),
            why: format!("an input of {node} was superseded after its call {} acted; an effect is never re-run on its own", c.call),
            options,
            waiting: vec![node.into()],
            route: vec!["person".into()],
            deadline: None,
            on_expiry: None,
            default: None,
            names: Some(Names { compensation: Some(compensation), ..Names::of(&c.call, Some(c.target_name.clone()), None) }),
            attempt: None,
            from: None,
            labels: None,
            text: None,
        };
        crate::questions::finish(d, job, &mut q);
        recs.push(q.record());
    }
    recs.push(Staleness { node: node.into(), policy: policy.into(), outcome: "asked".into() }.record());
    d.db.append(job, "", &recs).map_err(err)?;
    d.log(format!("{job}/{node}: stale after {} act(s): asks", acts.len()));
    Ok(())
}

/// Once every question about a stale effect is answered: each accepted compensation is made, and
/// once all have settled the node is handled as its policy says; a decline or a failure leaves it
/// stale with its output as it was (FS-145).
fn compensations(
    d: &Arc<Drome>,
    job: &str,
    node: &str,
    policy: &str,
    _decl: &Value,
    asked: &[Asked],
    actions: &mut Actions,
) -> Result<bool, String> {
    let mut declined = false;
    let mut failed = false;
    let mut waiting = false;
    let mut recorded = false;
    for q in asked {
        let answers = d.db.records_where(job, crate::records::Answer::KIND, "question", &q.question).map_err(err)?;
        let Some((_, _, answer)) = answers.last() else { return Ok(false) };
        if answer["answer"] != "accept" || q.compensation == "none" {
            declined = true;
            continue;
        }
        let call = format!("{}-comp", q.question);
        match made(d, job, &call)? {
            Made::NotYet => {
                actions.compensations.push(intend(d, job, node, &q.call, &call, &q.compensation)?);
                waiting = true;
                recorded = true;
            }
            Made::InFlight => waiting = true,
            Made::Settled => {}
            Made::Failed => failed = true,
        }
    }
    if waiting {
        return Ok(recorded);
    }
    if declined || failed {
        let recs = [
            NodeState::new(node, "stale", Some("success")).record(),
            Staleness { node: node.into(), policy: policy.into(), outcome: "kept".into() }.record(),
        ];
        d.db.append(job, "", &recs).map_err(err)?;
        return Ok(true);
    }
    let state = d.db.node(job, node).map_err(err)?.map(|n| n.state).unwrap_or_default();
    apply(d, job, node, &state, policy, actions)
}

/// Records the intent of an accepted compensation, drome's own act (FS-145): the compensating
/// tool, called with the act's arguments and its settled result.
fn intend(d: &Drome, job: &str, node: &str, act: &str, call: &str, reference: &str) -> Result<Compensation, String> {
    let row = d.db.call(job, act).map_err(err)?.ok_or_else(|| format!("no call {act}"))?;
    let intent: Intent = serde_json::from_value(d.db.intent(job, act).map_err(err)?.ok_or_else(|| format!("{act} has no intent"))?).map_err(err)?;
    let json_of = |digest: Option<&str>| -> Result<Value, String> {
        let bytes = digest.map(|g| d.store.get(g)).transpose().map_err(err)?.flatten().unwrap_or_default();
        Ok(serde_json::from_slice(&bytes).unwrap_or_else(|_| Value::String(String::from_utf8_lossy(&bytes).into_owned())))
    };
    let tool = runner::resolve_pairs_for(d, job, reference)?.into_iter().next().ok_or_else(|| format!("the compensation {reference} names no call"))?;
    // drome's ssh Tool runs its compensation command once, on the host the act named (1.14, FS-653);
    // any other compensating tool is called with the act's arguments and its result.
    let act_arguments = json_of(Some(&row.arguments))?;
    let arguments = match (crate::definitions::is_ssh(&tool.spec), tool.spec["compensation"]["command"].as_str()) {
        (true, Some(command)) => json!({"host": act_arguments["host"], "command": command}),
        _ => json!({"arguments": act_arguments, "result": json_of(row.output.as_deref())?}),
    };
    let class = crate::admission::tool_class(&tool.spec);
    let secret = crate::proxy::credential(d, job, &tool).map_err(|f| f.reason)?;
    let rec = DromeIntent {
        intent: Intent {
            call: call.into(),
            attempt: intent.attempt,
            identity: intent.identity,
            target: Target { kind: "tool".into(), name: tool.name.clone(), version: Some(tool.version), call: tool.call.clone() },
            compensation: (class == "acts").then(|| crate::proxy::compensation(d, job, &tool)),
            class: Some(class),
            secret: secret.map(|(s, _)| s),
            arguments: d.store.put(&canon::to_vec(&arguments)).map_err(err)?,
            from: None,
            tokens: None,
            purpose: None,
            summarises: None,
            proposal: None,
            candidates: None,
            cache: None,
            people: None,
        },
        by: "drome".into(),
        node: node.into(),
        compensates: act.into(),
    };
    d.db.append(job, "", &[rec.record()]).map_err(err)?;
    d.log(format!("{job}/{node}: compensates {act} with {}@{} as {call}", tool.name, tool.version));
    Ok(Compensation { call: call.into(), tool, arguments })
}

/// Makes a compensation whose intent is recorded, once, with its own idempotency key, and records
/// its settlement; one whose request fails may have acted, and is closed `unknown`. Never retried.
async fn compensate(d: &Arc<Drome>, job: &str, c: Compensation) {
    let secret = crate::proxy::credential(d, job, &c.tool).ok().flatten();
    let made = crate::proxy::call_mcp(d, &c.tool, &c.arguments, Some(&c.call), secret.as_ref().map(|(_, v)| v.as_str())).await;
    let recorded = match made {
        Ok(x) => (|| -> Result<(), String> {
            let output = d.store.put(&x.output).map_err(err)?;
            // Its result carries its tool's declared source's labels, as any tool's (FS-157).
            let j = d.db.job(job).map_err(err)?.ok_or("no such job")?;
            let policy = runner::policy(d, &j.policy)?;
            crate::labels::record(&d.db, &output, &crate::labels::tool_result(job, &policy.spec, &c.tool.spec))?;
            let host = crate::projects::detail_host_of_job(d, job);
            let (reference, detail) = d.details.write(&host, job, &c.call, &x.lines).map_err(err)?;
            let recs = [
                Catalogue { call: c.call.clone(), reference, digest: detail, host, labels: json!({}) }.record(),
                Settlement::of(&c.call, output).record(),
            ];
            d.db.append(job, "", &recs).map(|_| ()).map_err(err)
        })(),
        Err(e) => {
            let why = format!("the compensation's request failed: {}", e.message);
            d.db.append(job, "", &[Closing::of(&c.call, "unknown", why).record()]).map(|_| ()).map_err(err)
        }
    };
    if let Err(e) = recorded {
        d.log(format!("{job}: the compensation {} could not be recorded: {e}", c.call));
    }
    spawn_settle(d, job);
}

/// Handles a stale node as its policy says (FS-140, FS-141), and records it.
fn apply(d: &Arc<Drome>, job: &str, node: &str, state: &str, policy: &str, actions: &mut Actions) -> Result<bool, String> {
    let handled = |outcome: &str| Staleness { node: node.into(), policy: policy.into(), outcome: outcome.into() }.record();
    let mut recs = Vec::new();
    if state != "stale" && policy != "re-derive" {
        recs.push(NodeState::new(node, "stale", Some("success")).record());
    }
    match policy {
        "continue" => recs.push(handled("kept")),
        "discard" => {
            if let Some((artifact, _)) = current_output(d, job, node)? {
                recs.push(Withdrawn { node: node.into(), artifact }.record());
            }
            recs.push(handled("withdrawn"));
        }
        _ => return rederive(d, job, node, state, &handled, actions),
    }
    d.db.append(job, "", &recs).map_err(err)?;
    d.log(format!("{job}/{node}: stale, {policy}"));
    Ok(true)
}

/// `re-derive`: once every input the node reads is settled, a new attempt reading the current
/// output of each; none if no input differs from what it read, when it is current again; and none
/// while an input has no current output, when it stays stale (ARCHITECTURE.md, "Staleness").
fn rederive(d: &Arc<Drome>, job: &str, node: &str, state: &str, handled: &dyn Fn(&str) -> Record, actions: &mut Actions) -> Result<bool, String> {
    for from in &runner::sources(d, job, node)? {
        let f = d.db.node(job, from).map_err(err)?.ok_or_else(|| format!("no node {from}"))?;
        if matches!(f.state.as_str(), "admitted" | "running" | "blocked") || pending(&marks(d, job, from)?) {
            return Ok(false);
        }
    }
    let stale_state = || NodeState::new(node, "stale", Some("success")).record();
    let Some(ready) = runner::readiness(d, job, node)? else {
        let mut recs = vec![handled("no-input")];
        if state != "stale" {
            recs.insert(0, stale_state());
        }
        d.db.append(job, "", &recs).map_err(err)?;
        return Ok(true);
    };
    let read: Vec<String> = runner::ready_inputs(d, job, node)?.into_iter().map(|i| i.artifact).collect();
    if ready.inputs.iter().map(|i| &i.artifact).eq(read.iter()) {
        let recs = [NodeState::new(node, "success", Some("success")).record(), handled("unchanged")];
        d.db.append(job, "", &recs).map_err(err)?;
        d.log(format!("{job}/{node}: stale, and no input differs: current again"));
        return Ok(true);
    }
    let last = d.db.attempts(job, node).map_err(err)?.last().map(|a| a.attempt.clone());
    let start = Start { records: vec![ready.record(), handled("rederived")], ..Start::after(last.as_deref().unwrap_or_default(), "stale") };
    let ids = runner::record_start(d, job, node, &start)?;
    for id in &ids {
        d.log(format!("{job}/{node}: stale, re-derived as {id}"));
        actions.starts.push((node.to_string(), id.clone()));
    }
    Ok(!ids.is_empty())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn each_stale_record_names_the_supersession_before_it() {
        let recs = vec![
            Publication { attempt: "a2".into(), node: "p1".into(), artifact: "b".into(), checks: vec![], supersedes: None, labels: None, declassified: None, branch: None, fused: None, output: Some("x".into()), absent: None }
                .record(),
            Supersession { node: "p1".into(), artifact: "a".into(), by: "b".into(), output: Some("x".into()) }.record(),
            Stale { node: "n1".into(), supersession: 0 }.record(),
            Supersession { node: "p1".into(), artifact: "c".into(), by: "d".into(), output: Some("y".into()) }.record(),
            Stale { node: "n2".into(), supersession: 0 }.record(),
            Stale { node: "n3".into(), supersession: 7 }.record(),
        ];
        let linked = link(recs, 10);
        assert_eq!(linked[2].body["supersession"], 11);
        assert_eq!(linked[4].body["supersession"], 13);
        assert_eq!(linked[5].body["supersession"], 7);
        assert_eq!(linked[1].body["output"], "x");
    }

    #[test]
    fn a_stale_record_names_the_supersession_of_its_append() {
        let recs = vec![
            Publication { attempt: "a2".into(), node: "p1".into(), artifact: "b".into(), checks: vec![], supersedes: Some("a".into()), labels: None, declassified: None, branch: None, fused: None, output: None, absent: None }
                .record(),
            Supersession { node: "p1".into(), artifact: "a".into(), by: "b".into(), output: None }.record(),
            Stale { node: "n1".into(), supersession: 0 }.record(),
            Stale { node: "q1".into(), supersession: 0 }.record(),
        ];
        let linked = link(recs, 40);
        assert_eq!(linked[2].body["supersession"], 41);
        assert_eq!(linked[3].body["supersession"], 41);
        assert_eq!(linked[0].body["supersedes"], "a");
    }

    #[test]
    fn a_node_is_pending_until_handled_after_its_last_mark() {
        let m = |stale, answered, handled| Marks { stale, answered, handled };
        assert!(!pending(&m(None, None, None)));
        assert!(pending(&m(Some(5), None, None)));
        assert!(!pending(&m(Some(5), None, Some(6))));
        assert!(pending(&m(Some(5), Some(9), Some(6))));
        assert!(!pending(&m(Some(5), Some(9), Some(10))));
        assert!(pending(&m(Some(12), Some(9), Some(10))));
    }

    #[test]
    fn a_node_that_declares_no_policy_is_re_derived() {
        assert_eq!(policy(&json!({"name": "n1"})), "re-derive");
        assert_eq!(policy(&json!({"staleness": "discard"})), "discard");
    }

    #[test]
    fn a_drome_intent_is_an_intent_with_by_node_and_what_it_compensates() {
        let rec = DromeIntent {
            intent: Intent {
                call: "c-comp".into(),
                attempt: "a1".into(),
                identity: Identity { job: "j".into(), job_version: 1, node: "n1".into(), attempt: "a1".into(), policy_version: base_policy(), ..Default::default() },
                target: Target { kind: "tool".into(), name: "restore".into(), version: Some(1), call: None },
                class: Some("acts".into()),
                compensation: Some(json!("none")),
                secret: None,
                arguments: "d".into(),
                from: None,
                tokens: None,
                purpose: None,
                summarises: None,
                proposal: None,
                candidates: None,
                cache: None,
                people: None,
            },
            by: "drome".into(),
            node: "n1".into(),
            compensates: "c1".into(),
        }
        .record();
        assert_eq!(rec.kind, "intent");
        assert_eq!(rec.body["by"], "drome");
        assert_eq!(rec.body["call"], "c-comp");
        assert_eq!(rec.body["compensates"], "c1");
        let back: Intent = read(&canon::to_string(&rec.body)).unwrap();
        assert_eq!(back.target.name, "restore");
    }
}
