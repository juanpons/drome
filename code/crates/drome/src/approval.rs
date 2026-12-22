// SPDX-License-Identifier: Apache-2.0

//! Answering a question (ARCHITECTURE.md, "Answering an approval", "An approval releases the
//! unit", "Questions, until area 4.2", and from area 4.2 "Who answers"): an answer comes from a
//! person the job's policy names as an approver, from the scheduling agent while the question is
//! offered to it, or from a resolver, as its output; every answer records who gave it (FS-218).
//!
//! - **Only `allow` allows.** A deny, a malformed answer, or an answer cut off before drome has
//!   its whole body denies the call: it is closed `denied`, and the attempt that asked, recorded
//!   `blocked` while it waited, is recorded `failed`, class `policy` (FS-36 to FS-38, FS-92).
//! - **On an allow, drome makes the call itself**, from the arguments whose digest the approval
//!   is bound to (FS-220), under the call's own id: intent, invocation, settlement. No model is
//!   asked again, so the act made is the act approved (FS-34, FS-374). Immediately before it does,
//!   it reads the arguments from the store and compares their digest with the approval's: a
//!   mismatch makes no call, and raises a new approval question for the arguments as they now are.
//!   Then a new attempt of the node starts, whose first request carries the call's result (FS-212).
use std::sync::Arc;

use serde_json::Value;

use crate::Drome;
use crate::canon;
use crate::db::QuestionRow;
use crate::records::*;
use crate::runner;

/// What came as an answer: a whole body, or one cut off before drome had all of it.
pub enum Came {
    Whole(Vec<u8>),
    CutOff(String),
}

/// An answer as drome records it: what was answered, who gave it, and a person's note.
pub struct Given {
    pub answer: Value,
    pub by: AnsweredBy,
    pub note: Option<String>,
    /// For an answer through the API: fired once the answer's response has been handed to the
    /// connection, so that the call an allow makes follows the answer, and a stop in it never
    /// cuts the answer's response off.
    pub after: Option<tokio::sync::oneshot::Receiver<()>>,
    /// Records appended before the answer, in its transaction: an expiry's `expired` record, which
    /// is what makes it run once (4.3).
    pub with: Vec<Record>,
    /// The surface a response came by (4.8, FS-523), recorded with the answer.
    pub surface: Option<String>,
    /// For the session's response under a policy trusting it, `{"policy", "version"}`, recorded
    /// with the answer as `trustedBy` (4.10, FS-705).
    pub trusted_by: Option<Value>,
}

impl Given {
    /// An answer that came by no surface: a resolver's, or an expiry's.
    pub fn of(answer: Value, by: AnsweredBy, with: Vec<Record>) -> Given {
        Given { answer, by, note: None, after: None, with, surface: None, trusted_by: None }
    }

    /// A response through the API, from `by`, by `surface`: `{"response", "note", "as"}` from area
    /// 4.8, or anything else as it came. One cut off before it arrived whole has no answer, and is
    /// of kind `error`.
    pub fn from_api(came: &Came, by: AnsweredBy, surface: &str) -> Given {
        let surface = Some(surface.to_string());
        match came {
            Came::CutOff(_) => Given { answer: Value::Null, by: AnsweredBy { kind: "error".into(), ..by }, note: None, after: None, with: vec![], surface, trusted_by: None },
            Came::Whole(bytes) => match serde_json::from_slice::<Value>(bytes) {
                Ok(Value::Object(o)) => Given {
                    answer: o.get("response").cloned().unwrap_or(Value::Null),
                    by,
                    note: o.get("note").and_then(Value::as_str).map(str::to_string),
                    after: None,
                    with: vec![],
                    surface,
                    trusted_by: None,
                },
                Ok(other) => Given { answer: other, by, note: None, after: None, with: vec![], surface, trusted_by: None },
                Err(_) => Given { answer: Value::String(String::from_utf8_lossy(bytes).into_owned()), by, note: None, after: None, with: vec![], surface, trusted_by: None },
            },
        }
    }

    fn allows(&self) -> bool {
        self.by.kind != "error" && self.answer == "allow"
    }
}

/// Records the answer `g` to the question `q`, and acts on it as what raised the question asks.
pub async fn given(d: &Arc<Drome>, job: &str, q: &QuestionRow, g: Given) -> Result<(), String> {
    if q.raised_by == crate::labels::DECLASSIFY {
        return crate::labels::answered(d, job, q, g).await;
    }
    if q.raised_by == "approval" {
        return answered(d, job, q, g).await;
    }
    // A Check's question, which its judging waits for (7.9, FS-715).
    if q.raised_by == crate::cases::RAISED_BY {
        return crate::cases::answered(d, job, q, g).await;
    }
    // A unit that stands at its memory limit: `wait`, or `end` its attempt (7.13, FS-739).
    if q.raised_by == crate::unit_memory::RAISED_BY {
        return crate::unit_memory::answered(d, job, q, g).await;
    }
    // A registration, which only the owner answers (7.2).
    if crate::registrations::is_registration(q) {
        return crate::registrations::answered(d, job, q, g).await;
    }
    // An amendment of the job's contract, a result left to a person, and a result rejected again
    // (5.3).
    if [crate::acceptance::AMENDMENT, crate::acceptance::RAISED_BY, crate::acceptance::REJECTED_BY].contains(&q.raised_by.as_str()) {
        return answered_acceptance(d, job, q, g).await;
    }
    answered_question(d, job, q, g).await
}

/// Records the answer `g` to the approval question `q`, and acts on it.
pub async fn answered(d: &Arc<Drome>, job: &str, q: &QuestionRow, mut g: Given) -> Result<(), String> {
    let names = q.names.clone().ok_or("the approval names no call")?;
    let after = g.after.take();
    if g.by.kind == "error" {
        d.log(format!("{job}: the answer to {} was cut off", q.question));
    }
    let allowed = g.allows();
    let kind = g.by.kind.clone();
    let mut recs = std::mem::take(&mut g.with);
    recs.push(Answer { question: q.question.clone(), answer: g.answer, by: g.by, digest: names.arguments.clone(), note: g.note, text: None, surface: g.surface }.record_trusted(g.trusted_by));
    let attempt = q.attempt.clone().ok_or("the approval names no attempt")?;
    if !allowed {
        let call = d.db.call(job, &names.call).map_err(|e| e.to_string())?;
        let reason = match kind.as_str() {
            "error" => "the answer was cut off before it arrived whole".to_string(),
            "expiry" => "the approval's deadline passed unanswered, and an unanswered approval is denied".to_string(),
            _ => "the approval was not answered allow".to_string(),
        };
        let closing = Closing {
            target: Some({
                // The question names the call as a model is offered it, `<tool>_<call>` (11.1).
                let named = names.tool.clone().unwrap_or_default();
                let (name, of) = crate::server_tools::split_offered(&named);
                Target {
                    kind: "tool".into(),
                    name: name.to_string(),
                    version: call.as_ref().map(|c| c.target_version).filter(|v| *v > 0),
                    call: of.map(str::to_string),
                }
            }),

            from: call.as_ref().and_then(|c| Some(FromResponse { response: c.from_response.clone()?, index: c.from_index? })),
            attempt: Some(attempt.clone()),
            arguments: names.arguments.clone(),
            ..Closing::of(&names.call, "denied", reason.clone())
        };
        // Its class is `policy`, shown by the answer (FS-91, FS-92): never retried, and the
        // node fails (FS-103, FS-104).
        let answer_at = recs.len() as i64 - 1;
        d.db.append_with(job, "", |_, first| {
            let ended = AttemptEnded {
                attempt,
                outcome: "failed".into(),
                class: Some("policy".into()),
                class_source: Some("structural".into()),
                evidence_records: vec![first + answer_at],
                reason: Some(reason.clone()),
                ..Default::default()
            };
            let node = NodeState::new(&q.node, "failed", Some("failed"));
            recs.extend([closing.record(), ended.record(), node.record()]);
            Ok(recs)
        })
        .map_err(|e| e.to_string())?;
        // An owner may have waited for this node (FS-239).
        crate::growth::spawn_finish(d, job);
        return Ok(());
    }
    d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
    let (d, job, q) = (d.clone(), job.to_string(), q.clone());
    tokio::spawn(async move {
        if let Some(after) = after {
            let _ = tokio::time::timeout(std::time::Duration::from_secs(5), after).await;
        }
        if let Err(e) = act(&d, &job, &q, &names, &attempt).await {
            d.log(format!("{job}: the allowed call {} could not be made: {e}", names.call));
        }
    });
    Ok(())
}

/// Makes the allowed call, then starts the attempt that reads its result. The arguments are read
/// from the store and their digest compared with the one the approval is bound to first: an
/// approval applies to nothing else (FS-220).
async fn act(d: &Arc<Drome>, job: &str, q: &QuestionRow, names: &Names, attempt: &str) -> Result<(), String> {
    let a = runner::attempt_of(d, job, &q.node, attempt)?;
    let row = d.db.call(job, &names.call).map_err(|e| e.to_string())?.ok_or("the allowed call has no row")?;
    // Closed already: its arguments were found altered, and a new question asks about them.
    if row.state == "closed" {
        return Ok(());
    }
    // A creation asked by an attempt that read untrusted content: checked again and made (FS-236).
    if row.target_name == crate::growth::CREATE {
        let from = row.from_response.clone().zip(row.from_index).map(|(response, index)| FromResponse { response, index });
        let digest = names.arguments.as_deref().ok_or("the approval names no arguments")?;
        crate::growth::allowed(d, &a, &names.call, digest, from).await?;
        runner::start_node(d, job, &q.node, runner::Start::after(attempt, "answer")).await;
        return Ok(());
    }
    // An export that asked first: made from the approved arguments (6.2).
    if row.target_name == crate::exports::EXPORT {
        let from = row.from_response.clone().zip(row.from_index).map(|(response, index)| FromResponse { response, index });
        let digest = names.arguments.as_deref().ok_or("the approval names no arguments")?;
        crate::exports::allowed(d, &a, &names.call, digest, from).await?;
        runner::start_node(d, job, &q.node, runner::Start::after(attempt, "answer")).await;
        return Ok(());
    }
    // An append that asked first: made from the approved arguments (7.1).
    if row.target_name == crate::appends::APPEND {
        let from = row.from_response.clone().zip(row.from_index).map(|(response, index)| FromResponse { response, index });
        let digest = names.arguments.as_deref().ok_or("the approval names no arguments")?;
        crate::appends::allowed(d, &a, &names.call, digest, from).await?;
        runner::start_node(d, job, &q.node, runner::Start::after(attempt, "answer")).await;
        return Ok(());
    }
    let tool = a.tool(&row.target_name).cloned().ok_or_else(|| format!("{} is not granted to {}", row.target_name, q.node))?;
    let digest = names.arguments.as_deref().ok_or("the approval names no arguments")?;
    let bytes = d.store.get(digest).map_err(|e| e.to_string())?.ok_or("the approved arguments are not in the store")?;
    if canon::sha256(&bytes) != digest {
        return altered(d, job, q, names, &a, &tool, &row, bytes).await;
    }
    let arguments: Value = serde_json::from_slice(&bytes).map_err(|e| format!("the approved arguments are not JSON: {e}"))?;
    let from = row.from_response.clone().zip(row.from_index).map(|(response, index)| FromResponse { response, index });
    let nth = d.db.call_ordinal(job, &q.node, &tool.offered(), &names.call).map_err(|e| e.to_string())?;
    let told = crate::proxy::make(d, &a, &names.call, &tool, &arguments, from, nth, names.proposal.clone()).await.map_err(|f| f.reason)?;
    if told["outcome"] != "settled" {
        return Err(format!("the call ended {}", told["outcome"]));
    }
    runner::start_node(d, job, &q.node, runner::Start::after(attempt, "answer")).await;
    Ok(())
}

/// The approved action is not what was approved: its arguments' digest is not the approval's. No
/// call is made: it is closed `refused`, `digest-mismatch`, and a new approval question is raised
/// for the arguments as they now are, with their digest, as a call of its own. The old approval
/// stays recorded, bound to the old digest, and applies to nothing (FS-220).
#[allow(clippy::too_many_arguments)]
async fn altered(
    d: &Arc<Drome>,
    job: &str,
    q: &QuestionRow,
    names: &Names,
    a: &Arc<runner::Attempt>,
    tool: &runner::Resolved,
    row: &crate::db::CallRow,
    bytes: Vec<u8>,
) -> Result<(), String> {
    let now = d.store.put(&bytes).map_err(|e| e.to_string())?;
    let approved = names.arguments.clone().unwrap_or_default();
    let reason = format!("digest-mismatch: the arguments are now {now}, and the approval is bound to {approved}");
    d.log(format!("{job}: the allowed call {} was altered: {reason}", names.call));
    let from = row.from_response.clone().zip(row.from_index).map(|(response, index)| FromResponse { response, index });
    let closing = Closing {
        target: Some(Target { kind: "tool".into(), name: tool.name.clone(), version: Some(tool.version), call: tool.call.clone() }),
        from: from.clone(),
        attempt: Some(a.id.clone()),
        arguments: Some(approved),
        ..Closing::of(&names.call, "refused", reason)
    };
    let calls = d.db.calls(job, &a.id).map_err(|e| e.to_string())?;
    let call = crate::proxy::next_call(a, &calls);
    let mode = a.decl["approval"]["mode"].as_str().unwrap_or_default();
    let mut ask = Question {
        question: format!("{call}-q"),
        node: q.node.clone(),
        addressed_to: "person".into(),
        raised_by: "approval".into(),
        needed: format!("an approval of call {call} to {}", tool.name),
        why: format!(
            "{} acts on the world, and {} makes its acts under the approval mode {mode}; the arguments of call {} changed after they were approved",
            tool.name, a.node, names.call
        ),
        options: vec!["allow".into(), "deny".into()],
        waiting: vec![q.node.clone()],
        route: vec!["person".into()],
        deadline: None,
        on_expiry: None,
        default: None,
        names: Some(Names { proposal: names.proposal.clone(), ..Names::of(&call, Some(tool.name.clone()), Some(now)) }),
        attempt: Some(a.id.clone()),
        from,
        labels: None,
        text: None,
    };
    crate::questions::finish(d, job, &mut ask);
    d.db.append(job, "", &[closing.record(), ask.record()]).map_err(|e| e.to_string())?;
    Ok(())
}

/// Records the answer to a question that is not an approval (ARCHITECTURE.md, "Questions, until
/// area 4.2"): text. A question an attempt raised as it ended, with its node blocked on it,
/// starts one new attempt, which replaces that one, reads the question and its answer, and counts
/// retries and escalations afresh (FS-212).
pub async fn answered_question(d: &Arc<Drome>, job: &str, q: &QuestionRow, g: Given) -> Result<(), String> {
    let mut recs = g.with;
    recs.push(Answer { question: q.question.clone(), answer: g.answer, by: g.by, digest: None, note: g.note, text: None, surface: g.surface }.record_trusted(g.trusted_by));
    // A stale effect's question: `accept` runs its compensation, anything else declines it; what
    // follows is the staleness component's (ARCHITECTURE.md, "Compensation").
    if q.raised_by == crate::staleness::STALE_EFFECT {
        d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
        crate::staleness::spawn_settle(d, job);
        return Ok(());
    }
    // Candidates a fuse rejected twice alike: another round, or the node fails (FS-371).
    if q.raised_by == crate::cascade::RAISED_BY && q.open {
        return crate::cascade::answered(d, job, q, recs).await;
    }
    // A node no allowed model may run: tried again, or failed (6.4).
    if q.raised_by == crate::placement::NO_PLACEMENT {
        return crate::placement::answered(d, job, q, recs).await;
    }
    // A node past its resource wait: it waits again, or its attempt fails (7.3).
    if q.raised_by == crate::resources::RAISED_BY {
        return crate::claims::wait_answered(d, job, q, recs).await;
    }
    let node = d.db.node(job, &q.node).map_err(|e| e.to_string())?;
    // The question its last attempt ended on: `<attempt>-q`, or a concern's, either name (F17).
    let unproduced = |a: &String| q.question == runner::unproduced_question(a);
    let ended_on = |a: &String| q.question == format!("{a}-q") || q.raised_by == "concern" || unproduced(a);
    let blocked_on_it = node.is_some_and(|n| n.state == "blocked") && q.attempt.as_ref().is_some_and(ended_on);
    if !blocked_on_it {
        d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
        return Ok(());
    }
    // A complaint about a Dataset's item, or a Model's weights: `retry` starts the node again, at
    // the version it was admitted with; anything else fails it, `upstream` (FS-559).
    if q.attempt.as_ref().is_some_and(unproduced) && recs.last().and_then(|r| r.body["answer"].as_str()) != Some("retry") {
        let mut failed = NodeState::new(&q.node, "failed", Some("failed"));
        failed.class = Some("upstream".into());
        failed.class_source = Some("structural".into());
        failed.reason = Some(format!("{} was answered, not retry: what the node was given is at fault", q.question));
        recs.push(failed.record());
        d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
        crate::growth::finish_owners(d, job).await;
        return Ok(());
    }
    // drome's own question after a failed or stalled attempt: `fail`, exactly, fails the node
    // with that attempt's class, and no attempt starts (4.11, FS-753).
    let attempt = q.attempt.clone().unwrap_or_default();
    if recs.last().and_then(|r| r.body["answer"].as_str()) == Some("fail")
        && let Some(ended) = runner::own_question(d, job, &attempt, &q.question)?
    {
        let mut failed = NodeState::new(&q.node, "failed", Some("failed"));
        failed.class = Some(ended["class"].as_str().unwrap_or("transient").to_string());
        failed.class_source = Some("structural".into());
        failed.reason = Some(format!("{} was answered fail: {}", q.question, ended["reason"].as_str().unwrap_or("its attempt ended")));
        recs.push(failed.record());
        d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
        d.log(format!("{job}/{}: {} was answered fail: the node fails", q.node, q.question));
        crate::growth::finish_owners(d, job).await;
        return Ok(());
    }
    recs.push(NodeState::new(&q.node, "running", None).record());
    d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
    runner::start_later(d, job, &q.node, runner::Start::after(&attempt, "answer"), Default::default());
    Ok(())
}

/// Records the answer to a question of the acceptance contract, and acts on it (ARCHITECTURE.md, "An
/// amendment, and a contract that cannot otherwise be reached"). A question that expired took no answer.
async fn answered_acceptance(d: &Arc<Drome>, job: &str, q: &QuestionRow, g: Given) -> Result<(), String> {
    let mut recs = g.with;
    recs.push(Answer { question: q.question.clone(), answer: g.answer, by: g.by, digest: None, note: g.note, text: None, surface: g.surface }.record_trusted(g.trusted_by));
    match q.raised_by.as_str() {
        crate::acceptance::AMENDMENT => crate::acceptance::amendment_answered(d, job, q, recs).await,
        crate::acceptance::RAISED_BY => crate::acceptance::answered(d, job, q, recs).await,
        _ => crate::acceptance::rejected_answered(d, job, q, recs).await,
    }
}

/// Makes the call of an approval allowed before drome stopped, whose intent was never recorded.
pub async fn act_on(d: &Arc<Drome>, job: &str, question: &str) -> Result<(), String> {
    let q = d.db.question(job, question).map_err(|e| e.to_string())?.ok_or("no such question")?;
    let names = q.names.clone().ok_or("the approval names no call")?;
    let attempt = q.attempt.clone().ok_or("the approval names no attempt")?;
    if crate::registrations::is_registration(&q) {
        return crate::registrations::act(d, job, &q, &names, &attempt).await;
    }
    act(d, job, &q, &names, &attempt).await
}
