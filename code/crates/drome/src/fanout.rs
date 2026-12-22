// SPDX-License-Identifier: Apache-2.0

//! Fan-out (ARCHITECTURE.md, "drome's API, from area 3.1"; FUNCTIONAL-SPECS.md, 3.1): a node of
//! width *w* runs *w* branches, each one attempt at a time, and ends once every branch has.
//!
//! A branch's state is derived from the log, as every state is: its attempts in order, how each
//! ended, and whether the last one published. A branch whose last attempt failed or stalled has
//! ended if its own `transient` allowance gives it no retry (FS-97, FS-384); any other class ends
//! it at once, with no escalation and no question. Once every branch has ended the node has its
//! outcome: `success` with at least one candidate, and otherwise `failed`, with the strictest of
//! its branches' last classes (FS-175, FS-178).
//!
//! The same reading runs inside the transaction that appends an attempt's end, so that of two
//! branches ending at once exactly one sees the other ended and records the node's outcome.
use std::collections::HashMap;

use rusqlite::{Connection, params};
use serde_json::{Value, json};

use crate::records::{self, AttemptEnded, AttemptStarted, Kind, NodeState, Publication};
use crate::recovery::{self, Limits, Next, Past};

/// The width a node runs at: the number it declares, 1 for none (FS-168). A range is chosen by
/// drome (5.4), and until the chooser of area 6.4 the cheapest value of any range is 1, as no
/// number is declared.
pub fn width(decl: &Value) -> u64 {
    decl["width"].as_u64().unwrap_or(1).max(1)
}

/// The node a fuse fuses, if `decl` is a fuse's.
pub fn fuse_of(decl: &Value) -> Option<String> {
    if decl["graphRole"] != "fuse" {
        return None;
    }
    decl["fuse"]["of"].as_str().map(str::to_string)
}

/// A branch's model when it starts: with no attempt models, the node's; with them, branch *k*
/// takes the ((*k* − 1) mod *n*)-th (FS-169, FS-170).
pub fn branch_model(node_model: Option<&str>, attempt_models: &[String], branch: u64) -> Option<String> {
    if attempt_models.is_empty() {
        return node_model.map(str::to_string);
    }
    Some(attempt_models[((branch - 1) % attempt_models.len() as u64) as usize].clone())
}

/// What the log holds of a node's attempts: each start, each end, each publication.
#[derive(Clone, Debug, Default)]
pub struct Seen {
    pub started: Vec<AttemptStarted>,
    /// By attempt: its outcome and its class.
    pub ended: HashMap<String, (String, Option<String>)>,
    /// By attempt: the artifact it published.
    pub published: HashMap<String, String>,
}

impl Seen {
    /// Reads `node`'s attempts from `job`'s log, through a transaction or the reader.
    pub fn read(conn: &Connection, job: &str, node: &str) -> rusqlite::Result<Seen> {
        let mut stmt = conn.prepare_cached(
            "SELECT kind, body FROM log WHERE job_id = ?1 AND kind IN ('attempt-started', 'attempt-ended', 'publication') ORDER BY seq",
        )?;
        let rows = stmt.query_map(params![job], |r| Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?)))?;
        let mut seen = Seen::default();
        for row in rows {
            let (kind, body) = row?;
            match kind.as_str() {
                AttemptStarted::KIND => {
                    // A resolver's attempt is not one of the node's (4.2), nor a comparison's (7.2).
                    if let Some(s) = records::read::<AttemptStarted>(&body).filter(|s| s.node == node && s.is_of_node()) {
                        seen.started.push(s);
                    }
                }
                AttemptEnded::KIND => {
                    if let Some(e) = records::read::<AttemptEnded>(&body) {
                        seen.ended.insert(e.attempt, (e.outcome, e.class));
                    }
                }
                Publication::KIND => {
                    if let Some(p) = records::read::<Publication>(&body).filter(|p| p.node == node && p.output.is_none()) {
                        seen.published.insert(p.attempt, p.artifact);
                    }
                }
                _ => {}
            }
        }
        Ok(seen)
    }

    /// Adds an end about to be appended, with the artifact it publishes, if it does.
    pub fn end(&mut self, attempt: &str, outcome: &str, class: Option<&str>, artifact: Option<&str>) {
        self.ended.insert(attempt.into(), (outcome.into(), class.map(Into::into)));
        if let Some(a) = artifact {
            self.published.insert(attempt.into(), a.into());
        }
    }

    /// The attempts of `branch`, in order, as recovery decides from them.
    pub fn history(&self, branch: u64) -> Vec<Past> {
        self.started
            .iter()
            .filter(|s| s.branch() == branch)
            .map(|s| {
                let end = self.ended.get(&s.attempt);
                Past {
                    attempt: s.attempt.clone(),
                    model: s.model.clone(),
                    kind: s.recovery.as_ref().map(|r| r.kind.clone()),
                    outcome: end.map(|e| e.0.clone()),
                    class: end.and_then(|e| e.1.clone()),
                }
            })
            .collect()
    }

    /// The branch `attempt` runs in.
    pub fn branch_of(&self, attempt: &str) -> Option<u64> {
        self.started.iter().find(|s| s.attempt == attempt).map(AttemptStarted::branch)
    }

    /// What the node's latest round cost: every attempt started in it, retries included, and how
    /// many of them published a candidate (FS-204).
    pub fn cost(&self) -> (u64, u64) {
        let round = self.started.iter().map(AttemptStarted::round).max().unwrap_or(1);
        let mine: Vec<&AttemptStarted> = self.started.iter().filter(|s| s.round() == round).collect();
        let candidates = mine.iter().filter(|s| self.published.contains_key(&s.attempt)).count();
        (mine.len() as u64, candidates as u64)
    }
}

/// One branch of a node, as the log shows it.
#[derive(Clone, Debug, PartialEq)]
pub struct Branch {
    pub branch: u64,
    /// The model its last attempt ran on, `name@version`.
    pub model: Option<String>,
    /// `running`, `candidate` or `failed`.
    pub state: &'static str,
    /// Its candidate's digest, and the attempt that published it.
    pub candidate: Option<String>,
    pub attempt: Option<String>,
    /// For a branch that ended without a candidate, its last attempt's class.
    pub class: Option<String>,
    /// The `transient` retries its allowance still gives it (FS-97).
    pub retries_left: u64,
}

/// How many `transient` retries the branch has spent, counted as area 1.5 counts a node's.
fn retries_used(history: &[Past]) -> u64 {
    recovery::window(history).iter().filter(|p| matches!(p.kind.as_deref(), Some("retry" | "stall"))).count() as u64
}

/// What follows the failure, with `class`, of the last attempt of a branch's `history`: a retry
/// if the class is `transient` and the branch has one left; else nothing, and the branch has ended
/// (FS-384). A stall is decided as `transient` (FS-383).
pub fn next_in_branch(limits: &Limits, history: &[Past], class: &str) -> Option<Next> {
    match recovery::decide(limits, history, class) {
        retry @ Next::Retry { .. } if class == "transient" || class == "capability" => Some(retry),
        _ => None,
    }
}

/// Every branch of a node of `width`, from what the log shows.
pub fn branches(seen: &Seen, width: u64, limits: &Limits) -> Vec<Branch> {
    (1..=width)
        .map(|b| {
            let history = seen.history(b);
            let retries_left = limits.retries.saturating_sub(retries_used(&history));
            let mut out = Branch { branch: b, model: None, state: "running", candidate: None, attempt: None, class: None, retries_left };
            let Some(last) = history.last() else { return out };
            out.model = last.model.clone();
            match last.outcome.as_deref() {
                Some("success") => match seen.published.get(&last.attempt) {
                    Some(artifact) => {
                        out.state = "candidate";
                        out.candidate = Some(artifact.clone());
                        out.attempt = Some(last.attempt.clone());
                    }
                    None => out.state = "failed",
                },
                Some("failed") => {
                    let class = last.class.clone().unwrap_or_else(|| crate::runner::CLASSIFIER_CLASS.into());
                    if next_in_branch(limits, &history, &class).is_none() {
                        out.state = "failed";
                        out.class = Some(class);
                    }
                }
                Some("stalled") => {
                    if next_in_branch(limits, &history, "transient").is_none() {
                        out.state = "failed";
                        out.class = Some("transient".into());
                    }
                }
                Some("cancelled" | "unknown") => out.state = "failed",
                // Not yet ended, interrupted and re-derived in its branch, or blocked on a question.
                _ => {}
            }
            out
        })
        .collect()
}

/// The node's outcome once every branch has ended: `success` with at least one candidate; else
/// `failed`, with the strictest of the branches' last classes in FS-95's order, and each
/// branch's (FS-178). None while a branch runs.
pub fn outcome(node: &str, branches: &[Branch]) -> Option<NodeState> {
    if branches.iter().any(|b| b.state == "running") {
        return None;
    }
    if branches.iter().any(|b| b.state == "candidate") {
        return Some(NodeState::new(node, "success", Some("success")));
    }
    let mut rec = NodeState::new(node, "failed", Some("failed"));
    let classes: Vec<&str> = branches.iter().filter_map(|b| b.class.as_deref()).collect();
    rec.class = classes.iter().copied().reduce(recovery::stricter).map(str::to_string);
    rec.classes = branches.iter().map(|b| json!({"branch": b.branch, "class": b.class})).collect();
    rec.reason = Some(format!("no branch of {node} produced a candidate"));
    Some(rec)
}

/// The record of `node`'s outcome that the end of `attempt` — `outcome`, with its class and the
/// artifact it publishes — completes, if it is the last of its branches to end. Read inside the
/// transaction that appends that end.
pub fn completed(
    conn: &Connection,
    job: &str,
    node: &str,
    width: u64,
    limits: &Limits,
    ended: (&str, &str, Option<&str>, Option<&str>),
) -> rusqlite::Result<Option<records::Record>> {
    let mut seen = Seen::read(conn, job, node)?;
    let (attempt, outcome_, class, artifact) = ended;
    seen.end(attempt, outcome_, class, artifact);
    Ok(outcome(node, &branches(&seen, width, limits)).map(|mut r| {
        let (attempts, candidates) = seen.cost();
        r.attempts = Some(attempts);
        r.candidates = Some(candidates);
        r.record()
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::records::{Identity, Recovery};

    fn started(attempt: &str, branch: u64, after: Option<(&str, &str)>) -> AttemptStarted {
        AttemptStarted {
            attempt: attempt.into(),
            node: "w1".into(),
            replaces: after.map(|a| a.0.into()),
            identity: Identity { job: "j".into(), job_version: 1, node: "w1".into(), attempt: attempt.into(), policy_version: "base@1".into(), ..Default::default() },
            model: Some("tm@1".into()),
            isolation: "full".into(),
            budget: None,
            recovery: after.map(|(a, k)| Recovery { after: a.into(), kind: k.into(), k: Some(1), allowance: 1, model: None, by: None, round: None, skipped: vec![] }),
            branch: Some(branch),
            round: None,
            resolves: None,
            role: None,
            resources: None,
        }
    }

    fn limits(retries: u64) -> Limits {
        Limits::of(&json!({"recovery": {"transient": {"retries": retries}}}), &json!({}), vec![])
    }

    #[test]
    fn a_branch_model_cycles_through_the_attempt_models() {
        let models = vec!["m1@1".to_string(), "m2@1".to_string()];
        let got: Vec<_> = (1..=4).map(|b| branch_model(Some("tm@1"), &models, b).unwrap()).collect();
        assert_eq!(got, ["m1@1", "m2@1", "m1@1", "m2@1"]);
        assert_eq!(branch_model(Some("tm@1"), &[], 3).as_deref(), Some("tm@1"));
    }

    #[test]
    fn a_retry_stays_in_its_branch_and_spends_its_own_allowance() {
        let mut seen = Seen { started: vec![started("a1", 1, None), started("a2", 2, None), started("a3", 3, None)], ..Seen::default() };
        seen.end("a1", "failed", Some("transient"), None);
        let b = branches(&seen, 3, &limits(1));
        assert_eq!(b[0].state, "running", "a retry is due");
        seen.started.push(started("a4", 1, Some(("a1", "retry"))));
        seen.end("a4", "success", None, Some("d4"));
        seen.end("a2", "success", None, Some("d2"));
        let b = branches(&seen, 3, &limits(1));
        assert_eq!(b.iter().map(|b| b.retries_left).collect::<Vec<_>>(), [0, 1, 1]);
        assert_eq!(b[0].candidate.as_deref(), Some("d4"));
        assert!(outcome("w1", &b).is_none(), "branch 3 still runs");
        seen.end("a3", "success", None, Some("d3"));
        assert_eq!(outcome("w1", &branches(&seen, 3, &limits(1))).unwrap().state, "success");
    }

    #[test]
    fn a_branch_that_fails_otherwise_ends_and_the_strictest_class_is_the_nodes() {
        let mut seen = Seen { started: vec![started("a1", 1, None), started("a2", 2, None), started("a3", 3, None)], ..Seen::default() };
        seen.end("a1", "failed", Some("capability"), None);
        seen.end("a2", "failed", Some("capability"), None);
        assert!(outcome("w1", &branches(&seen, 3, &limits(2))).is_none());
        seen.end("a3", "failed", Some("budget"), None);
        let rec = outcome("w1", &branches(&seen, 3, &limits(2))).unwrap();
        assert_eq!((rec.state.as_str(), rec.class.as_deref()), ("failed", Some("budget")));
        assert_eq!(rec.classes[2], json!({"branch": 3, "class": "budget"}));
    }

    #[test]
    fn a_round_costs_every_attempt_in_it_retries_included() {
        let mut seen = Seen {
            started: vec![started("a1", 1, None), started("a2", 2, None), started("a3", 3, None), started("a4", 4, None)],
            ..Seen::default()
        };
        seen.end("a1", "failed", Some("transient"), None);
        seen.started.push(started("a5", 1, Some(("a1", "retry"))));
        for (a, d) in [("a5", "d5"), ("a2", "d2"), ("a3", "d3")] {
            seen.end(a, "success", None, Some(d));
        }
        seen.end("a4", "failed", Some("capability"), None);
        assert_eq!(seen.cost(), (5, 3));
        // A later round counts alone.
        let mut next = started("a6", 1, Some(("f", "rejected")));
        next.round = Some(2);
        seen.started.push(next);
        seen.end("a6", "success", None, Some("d6"));
        assert_eq!(seen.cost(), (1, 1));
    }

    #[test]
    fn a_stall_with_no_retry_left_ends_its_branch() {
        let mut seen = Seen { started: vec![started("a1", 1, None)], ..Seen::default() };
        seen.end("a1", "stalled", None, None);
        assert_eq!(branches(&seen, 1, &limits(1))[0].state, "running");
        assert_eq!(branches(&seen, 1, &limits(0))[0].state, "failed");
    }
}
