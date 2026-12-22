// SPDX-License-Identifier: Apache-2.0

//! Placement is derived (ARCHITECTURE.md, "drome's API, from area 6.4"; FUNCTIONAL-SPECS.md, 6.4,
//! FS-311 and FS-312): drome never offers a placement the labels forbid, so it never has to refuse
//! one it chose.
//!
//! - **What an attempt could reach** is judged before it starts: the labels of the node's inputs
//!   as they are then — a Dataset's, an upstream output's computed ones, an import's — and the
//!   declared result labels of every tool it is granted, the strictest for one that declares none
//!   (FS-155 to FS-157). It can read nothing outside them.
//! - **A model is allowed** for them when the policy's placement lets content at their
//!   confidentiality, and at every confidentiality below it, reach the model: whatever the attempt
//!   has read by the time of a request, the gateway's check (FS-160) then passes for it.
//! - **A declared model that is not allowed starts no attempt** (FS-312): the node blocks on a
//!   question for a person, `no-placement`, answered `retry` or `fail`. Escalation passes over a
//!   pool model that is not allowed (FS-311), which `recovery` decides.
use std::sync::Arc;

use serde_json::Value;

use crate::Drome;
use crate::labels::{self, LEVELS, Labels};
use crate::records::*;
use crate::runner::{self, Resolved};

/// What raises the question of a node no allowed model may run.
pub const NO_PLACEMENT: &str = "no-placement";

/// The labels an attempt of `node` could reach, were it to start now with `inputs` and the
/// granted `tools`, under `policy`: everything it could read, combined (FS-156).
pub fn reachable(d: &Drome, job: &str, node: &str, inputs: &[ReadyInput], tools: &[Resolved], policy: &Value) -> Result<Labels, String> {
    // A node created at run time starts with what its owner's creating attempt had read (FS-235).
    let mut out = crate::growth::inherited(d, job, node)?.unwrap_or_else(Labels::public);
    for i in inputs {
        if let Some(l) = labels::of_read(&d.db, job, &i.artifact, i.produced_by.as_deref())? {
            out = out.join(&l);
        }
    }
    // A declared Dataset's labels, the items of the version the job reads or what an item imported
    // now would carry.
    for ds in runner::admitted_list(d, job, node, "datasets")? {
        out = out.join(&labels::dataset_input_at(&d.db, &runner::project_of(d, job), &ds, runner::pinned_version(d, job, &ds)?)?);
    }
    for t in tools {
        out = out.join(&labels::tool_result(job, policy, &t.spec));
    }
    // The Skill versions it loads, which it reads with its first request (7.2).
    for digest in crate::registrations::loaded(d, job, node)? {
        if let Some(l) = labels::of(&d.db, &digest)? {
            out = out.join(&l);
        }
    }
    // The conversations it joined, whose labels a message it receives carries (9.1).
    if let Some(l) = crate::conversations::reachable(d, job, node)? {
        out = out.join(&l);
    }
    Ok(out)
}

/// `reached`, with what a request to the Model `spec` reads: the labels of its weights (FS-333).
pub fn with_model(d: &Drome, reached: &Labels, spec: &Value) -> Result<Labels, String> {
    Ok(match crate::registrations::model_labels(&d.db, spec)? {
        Some((_, l)) => reached.join(&l),
        None => reached.clone(),
    })
}

/// Whether `policy` places content carrying `labels` on `model`: at their confidentiality and at
/// each one below it, so that a request is never refused for what the attempt has read so far.
pub fn allowed(policy: &Value, labels: &Labels, model: &str) -> bool {
    let top = LEVELS.iter().position(|l| *l == labels.level).unwrap_or(LEVELS.len() - 1);
    LEVELS[..=top].iter().all(|level| labels::placed(policy, level, "models", model))
}

/// The records that block `node` before any attempt of it starts, since no model it would use is
/// allowed for `reached` (FS-312): its state, and one question for a person naming the labels, the
/// models refused and the escalation pool, with the options `retry` and `fail`.
pub fn block(d: &Drome, job: &str, node: &str, reached: &Labels, refused: Vec<String>, pool: Vec<String>) -> Result<Vec<Record>, String> {
    let asked = d.db.records_where(job, Question::KIND, "node", node).map_err(|e| e.to_string())?;
    let n = asked.iter().filter(|(_, _, b)| b["raisedBy"] == NO_PLACEMENT).count() + 1;
    let mut q = Question {
        question: format!("{job}-{node}-placement-{n}"),
        node: node.into(),
        addressed_to: "person".into(),
        raised_by: NO_PLACEMENT.into(),
        needed: format!("whether {node} is tried again under the policy then current, or fails"),
        why: format!(
            "{node} could read {} content, and the policy places it on none of the models it would use: {}",
            reached.level,
            refused.join(", ")
        ),
        options: vec!["retry".into(), "fail".into()],
        waiting: vec![node.into()],
        route: vec!["person".into()],
        deadline: None,
        on_expiry: None,
        default: None,
        names: Some(Names { labels: Some(reached.to_json()), refused: Some(refused), pool: Some(pool), ..Names::of("", None, None) }),
        attempt: None,
        from: None,
        labels: None,
        text: None,
    };
    crate::questions::finish(d, job, &mut q);
    // Where content may go is a person's, or a policy's: never a resolver's or the scheduling
    // agent's, whatever the node declares.
    q.addressed_to = "person".into();
    q.route = vec!["person".into()];
    // Its labels are those the node could reach: no attempt raised it.
    q.labels = Some(reached.to_json());
    let mut state = NodeState::new(node, "blocked", None);
    state.reason = Some(q.why.clone());
    Ok(vec![state.record(), q.record()])
}

/// Acts on the answer to a `no-placement` question, recorded in `recs`: `retry` checks the node
/// again under the policy, pool and declaration then current, which starts an attempt on an allowed
/// model or blocks the node again; anything else fails the node, `policy` from `structural`, as a
/// fence's refusal would have (FS-161, FS-104).
pub async fn answered(d: &Arc<Drome>, job: &str, q: &crate::db::QuestionRow, mut recs: Vec<Record>) -> Result<(), String> {
    let text = recs.last().and_then(|a| a.body["answer"].as_str()).unwrap_or_default().to_string();
    let node = d.db.node(job, &q.node).map_err(|e| e.to_string())?;
    if !node.as_ref().is_some_and(|n| n.state == "blocked") {
        d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
        return Ok(());
    }
    if text == "retry" {
        // Started as a first attempt is, or after the node's last attempt.
        let last = d.db.attempts(job, &q.node).map_err(|e| e.to_string())?.pop().map(|a| a.attempt);
        let start = match &last {
            Some(a) => runner::Start::after(a, "answer"),
            None => runner::Start::default(),
        };
        let state = if last.is_some() { "running" } else { "admitted" };
        recs.push(NodeState::new(&q.node, state, None).record());
        d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
        runner::start_node(d, job, &q.node, start).await;
        return Ok(());
    }
    let mut failed = NodeState::new(&q.node, "failed", Some("failed"));
    failed.class = Some("policy".into());
    failed.class_source = Some("structural".into());
    failed.reason = Some(format!("{} was answered, not retry: no model the node would use is allowed for what it could read", q.question));
    recs.push(failed.record());
    d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
    crate::growth::finish_owners(d, job).await;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn private() -> Labels {
        Labels::strictest("p-4711", Default::default())
    }

    #[test]
    fn a_model_is_allowed_only_where_every_level_up_to_the_labels_places_it() {
        let policy = json!({"placement": [{"confidentiality": "private", "models": ["ml"]}]});
        assert!(allowed(&policy, &private(), "ml@1"));
        assert!(!allowed(&policy, &private(), "mr@1"));
        assert!(allowed(&policy, &Labels::public(), "mr@1"));
        // A level below the labels' that does not place the model forbids it too: the attempt may
        // have read only that much when it sends a request.
        let odd = json!({"placement": [{"confidentiality": "internal", "models": ["ml"]}, {"confidentiality": "private", "models": ["ml", "mr"]}]});
        assert!(!allowed(&odd, &private(), "mr@1"));
        assert!(allowed(&json!({}), &private(), "mr@1"));
    }
}
