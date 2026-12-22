// SPDX-License-Identifier: Apache-2.0

//! What follows a failed attempt (ARCHITECTURE.md, "drome's API, from area 1.5"; FUNCTIONAL-SPECS.md,
//! 1.5): the class decides, and the node's declaration within its policy bounds it.
//!
//! - `transient`: the same model again, after a backoff, as many times as the node's allowance;
//!   then a person (FS-96 to FS-99, FS-346). A stall's replacement spends the same allowance
//!   (FS-383).
//! - `capability`: the first model of the node's escalation pool, in its order, that the policy
//!   allows and that has not failed the node with `capability`, within the node's cap on
//!   escalations, and that placement allows for what the attempt could reach; with no pool, no
//!   model left or the cap reached, a person (FS-100 to FS-102, FS-311, FS-347).
//! - `policy`: the node fails, and nothing retries it (FS-103, FS-104).
//! - `underspecified` and `upstream`: the node blocks on a question to a resolver (FS-105,
//!   FS-107); `budget` and `loop`: on a question to a person (FS-109, FS-111).
//!
//! Retries and escalations are counted afresh from the last attempt an answer started, the models
//! that failed the node with `capability` excepted, which stay failed (FS-504); and a
//! node that has blocked `blockLimit` times asks a person whatever it would have asked (FS-117).
use std::time::Duration;

use serde_json::Value;

/// The seven classes, strictest first (FS-95).
pub const STRICTNESS: &[&str] = &["policy", "budget", "loop", "upstream", "underspecified", "capability", "transient"];

/// The classes a task may give itself through `drome_end` (FS-382), beside `request` (FS-518).
pub const TASK_CLASSES: &[&str] = &["transient", "capability", "underspecified"];

/// The base policy's limits ("What a node may declare, and the base policy's limits").
pub const BASE_RETRIES: u64 = 2;
/// The most `capability.retries` the base policy lets a node declare (FS-697).
pub const BASE_CAPABILITY_RETRIES: u64 = 2;
/// The recovery kind of an attempt started again on the same model after a `capability` failure
/// (1.17, FS-695): no backoff, and no escalation.
pub const CAPABILITY_RETRY: &str = "capability-retry";
pub const BASE_ESCALATIONS: u64 = 2;
pub const BASE_LOOP_THRESHOLD: u64 = 5;
pub const BASE_BLOCK_LIMIT: u64 = 3;
pub const BASE_BACKOFF_SECONDS: f64 = 1.0;

/// The stricter of two classes.
pub fn stricter<'a>(a: &'a str, b: &'a str) -> &'a str {
    let rank = |c: &str| STRICTNESS.iter().position(|s| *s == c).unwrap_or(STRICTNESS.len());
    if rank(b) < rank(a) { b } else { a }
}

/// A reference's name, without its version.
pub fn name_of(reference: &str) -> &str {
    reference.split('@').next().unwrap_or(reference)
}

/// What bounds a node's recovery: its declaration, within its policy, within the base policy.
#[derive(Clone, Debug, PartialEq)]
pub struct Limits {
    pub retries: u64,
    pub backoff_seconds: f64,
    /// The escalation pool, each model at the exact version admission resolved, in order.
    pub pool: Vec<String>,
    pub max_escalations: u64,
    /// How many times a `capability` failure is retried on the same model, per model (FS-695).
    pub capability_retries: u64,
    /// The models the policy lets escalation use; None for any registered model.
    pub allowed: Option<Vec<String>>,
    pub see_failure: bool,
    pub block_limit: u64,
    pub loop_threshold: u64,
    /// The node's spend cap, in US dollars (FS-108).
    pub cost_cap: Option<f64>,
    /// The models of the pool that placement forbids for what the attempt could reach, and those
    /// labels: escalation passes them over (FS-311).
    pub unplaced: Vec<String>,
    pub reachable: Option<Value>,
}

impl Limits {
    pub fn of(decl: &Value, policy: &Value, pool: Vec<String>) -> Limits {
        let r = &decl["recovery"];
        let p = &policy["recovery"];
        Limits {
            retries: r["transient"]["retries"].as_u64().or_else(|| p["maxTransientRetries"].as_u64()).unwrap_or(BASE_RETRIES),
            backoff_seconds: r["transient"]["backoffSeconds"].as_f64().unwrap_or(BASE_BACKOFF_SECONDS),
            pool,
            max_escalations: r["capability"]["maxEscalations"]
                .as_u64()
                .or_else(|| p["maxEscalations"].as_u64())
                .unwrap_or(BASE_ESCALATIONS),
            capability_retries: r["capability"]["retries"].as_u64().unwrap_or(0),
            allowed: p["escalationModels"].as_array().map(|a| a.iter().filter_map(|m| m.as_str().map(str::to_string)).collect()),
            see_failure: r["seeFailure"].as_bool().unwrap_or(false),
            block_limit: policy["blockLimit"].as_u64().unwrap_or(BASE_BLOCK_LIMIT),
            loop_threshold: policy["loopThreshold"].as_u64().unwrap_or(BASE_LOOP_THRESHOLD),
            cost_cap: decl["budget"]["costCapUsd"].as_f64(),
            unplaced: vec![],
            reachable: None,
        }
    }

    /// The pool models passed over for placement before `chosen`, in the pool's order, or all of
    /// them with none chosen: `{"model", "reason": "placement", "labels"}` (6.4).
    pub fn skipped(&self, chosen: Option<&str>) -> Vec<Value> {
        self.pool
            .iter()
            .take_while(|m| Some(m.as_str()) != chosen)
            .filter(|m| self.unplaced.contains(m))
            .map(|m| serde_json::json!({"model": m, "reason": "placement", "labels": self.reachable.clone().unwrap_or(Value::Null)}))
            .collect()
    }

    /// Whether the policy lets escalation use `model` (`name@version`): any model if it names
    /// none; else one it names, by name, or at the version it pins.
    pub fn allows(&self, model: &str) -> bool {
        match &self.allowed {
            None => true,
            Some(list) => list.iter().any(|m| if m.contains('@') { m == model } else { m == name_of(model) }),
        }
    }
}

/// One attempt of a node, as its log records it.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Past {
    pub attempt: String,
    /// The model it ran on, `name@version`.
    pub model: Option<String>,
    /// Why it followed the attempt before it, if it did: its recovery's kind.
    pub kind: Option<String>,
    pub outcome: Option<String>,
    pub class: Option<String>,
}

/// What follows a failed attempt.
#[derive(Clone, Debug, PartialEq)]
pub enum Next {
    /// The same model again, the `k`-th retry, no sooner than `delay` after the failure.
    Retry { model: Option<String>, k: u64, delay: Duration },
    /// Another model of the pool, the `k`-th escalation.
    Escalate { model: String, k: u64 },
    /// The node blocks on a question to `to`: `resolver` or `person`.
    Block { to: &'static str },
    /// The node fails, and nothing follows (FS-103, FS-104).
    Fail,
}

/// The attempts since the last one an answer started: what retries and escalations are counted
/// over.
pub fn window(history: &[Past]) -> &[Past] {
    // A new round of a fanned-out node counts afresh too: each branch's allowance whole (FS-370).
    let from = history.iter().rposition(|p| matches!(p.kind.as_deref(), Some("answer" | "rejected"))).unwrap_or(0);
    &history[from..]
}

/// Whom a block's question is addressed to: as its class says, unless the node has now blocked
/// `blockLimit` times, counting this block (FS-117).
pub fn addressee(class_to: &'static str, blocks_before: u64, limits: &Limits) -> &'static str {
    if blocks_before + 1 >= limits.block_limit { "person" } else { class_to }
}

/// The recovery kind of a `Next::Retry` after a failure of `class`: a `capability` failure's is
/// `capability-retry`, any other's `retry`.
pub fn retry_kind(class: &str) -> &'static str {
    if class == "capability" { CAPABILITY_RETRY } else { "retry" }
}

/// What follows the failure of the last attempt of `history`, with class `class`.
pub fn decide(limits: &Limits, history: &[Past], class: &str) -> Next {
    let w = window(history);
    let last = w.last().cloned().unwrap_or_default();
    match class {
        "transient" => {
            // A stalled derivation's replacement spends a retry as well (FS-383).
            let used = w.iter().filter(|p| matches!(p.kind.as_deref(), Some("retry" | "stall"))).count() as u64;
            if used < limits.retries {
                let k = used + 1;
                let delay = Duration::from_secs_f64(limits.backoff_seconds.max(0.0) * 2f64.powi((k - 1) as i32));
                Next::Retry { model: last.model, k, delay }
            } else {
                Next::Block { to: "person" }
            }
        }
        "capability" => {
            // On the same model first, as many times as the node declares, counted since the node
            // last moved to it (FS-695).
            let again = w.iter().rev().take_while(|p| p.model == last.model).filter(|p| p.kind.as_deref() == Some(CAPABILITY_RETRY)).count() as u64;
            if again < limits.capability_retries {
                return Next::Retry { model: last.model, k: again + 1, delay: Duration::ZERO };
            }
            let used = w.iter().filter(|p| p.kind.as_deref() == Some("escalation")).count() as u64;
            if limits.pool.is_empty() || used >= limits.max_escalations {
                return Next::Block { to: "person" };
            }
            // A model that failed the node with `capability` stays failed over all its attempts, an
            // answer notwithstanding (FS-504); the cap still counts since the last answer.
            let failed: Vec<&str> = history
                .iter()
                .filter(|p| p.outcome.as_deref() == Some("failed") && p.class.as_deref() == Some("capability"))
                .filter_map(|p| p.model.as_deref().map(name_of))
                .collect();
            // A model placement forbids is passed over, as one the policy keeps from escalation is
            // (FS-311): with nothing else left the pool is exhausted, and a person decides.
            match limits.pool.iter().find(|m| limits.allows(m) && !failed.contains(&name_of(m)) && !limits.unplaced.contains(m)) {
                Some(m) => Next::Escalate { model: m.clone(), k: used + 1 },
                None => Next::Block { to: "person" },
            }
        }
        "policy" => Next::Fail,
        "underspecified" | "upstream" => Next::Block { to: "resolver" },
        _ => Next::Block { to: "person" },
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn past(model: &str, kind: Option<&str>, class: &str) -> Past {
        Past {
            attempt: String::new(),
            model: Some(model.into()),
            kind: kind.map(Into::into),
            outcome: Some("failed".into()),
            class: Some(class.into()),
        }
    }

    fn limits(decl: Value, policy: Value, pool: &[&str]) -> Limits {
        Limits::of(&decl, &policy, pool.iter().map(|s| s.to_string()).collect())
    }

    #[test]
    fn the_strictest_class_wins() {
        assert_eq!(stricter("transient", "loop"), "loop");
        assert_eq!(stricter("policy", "budget"), "policy");
        assert_eq!(stricter("capability", "underspecified"), "underspecified");
    }

    #[test]
    fn transient_retries_back_off_then_ask_a_person() {
        let l = limits(json!({"recovery": {"transient": {"retries": 2, "backoffSeconds": 2}}}), json!({}), &[]);
        let mut h = vec![past("tm@1", None, "transient")];
        assert_eq!(decide(&l, &h, "transient"), Next::Retry { model: Some("tm@1".into()), k: 1, delay: Duration::from_secs(2) });
        h.push(past("tm@1", Some("retry"), "transient"));
        assert_eq!(decide(&l, &h, "transient"), Next::Retry { model: Some("tm@1".into()), k: 2, delay: Duration::from_secs(4) });
        h.push(past("tm@1", Some("retry"), "transient"));
        assert_eq!(decide(&l, &h, "transient"), Next::Block { to: "person" });
    }

    #[test]
    fn a_stall_spends_a_transient_retry() {
        let l = limits(json!({"recovery": {"transient": {"retries": 1, "backoffSeconds": 1}}}), json!({}), &[]);
        let h = vec![past("tm@1", None, "transient")];
        assert_eq!(decide(&l, &h, "transient"), Next::Retry { model: Some("tm@1".into()), k: 1, delay: Duration::from_secs(1) });
        let h = vec![past("tm@1", None, "transient"), past("tm@1", Some("stall"), "transient")];
        assert_eq!(decide(&l, &h, "transient"), Next::Block { to: "person" });
    }

    #[test]
    fn an_undeclared_allowance_is_the_policys_then_the_bases() {
        assert_eq!(limits(json!({}), json!({"recovery": {"maxTransientRetries": 4}}), &[]).retries, 4);
        assert_eq!(limits(json!({}), json!({}), &[]).retries, BASE_RETRIES);
        assert_eq!(limits(json!({"recovery": {"transient": {"retries": 1}}}), json!({"recovery": {"maxTransientRetries": 4}}), &[]).retries, 1);
    }

    #[test]
    fn escalation_takes_the_first_allowed_model_that_has_not_failed() {
        let l = limits(json!({}), json!({"recovery": {"escalationModels": ["m1", "m2", "m3"]}}), &["m2@1", "m1@1", "m3@1"]);
        let mut h = vec![past("m1@1", None, "capability")];
        assert_eq!(decide(&l, &h, "capability"), Next::Escalate { model: "m2@1".into(), k: 1 });
        h.push(past("m2@1", Some("escalation"), "capability"));
        assert_eq!(decide(&l, &h, "capability"), Next::Escalate { model: "m3@1".into(), k: 2 });
        h.push(past("m3@1", Some("escalation"), "capability"));
        assert_eq!(decide(&l, &h, "capability"), Next::Block { to: "person" });
    }

    #[test]
    fn escalation_passes_over_what_placement_forbids() {
        let mut l = limits(json!({}), json!({}), &["ml@1", "mr@1", "mx@1"]);
        l.unplaced = vec!["mr@1".into()];
        l.reachable = Some(json!({"confidentiality": {"level": "private"}}));
        let mut h = vec![past("ml@1", None, "capability")];
        assert_eq!(decide(&l, &h, "capability"), Next::Escalate { model: "mx@1".into(), k: 1 });
        assert_eq!(l.skipped(Some("mx@1")), vec![json!({"model": "mr@1", "reason": "placement", "labels": {"confidentiality": {"level": "private"}}})]);
        h.push(past("mx@1", Some("escalation"), "capability"));
        // Only a forbidden model is left: the pool is exhausted, and a person decides (FS-102).
        assert_eq!(decide(&l, &h, "capability"), Next::Block { to: "person" });
        assert_eq!(l.skipped(None).len(), 1);
    }

    /// FS-695: retried on the same model first, per model, before escalating or asking.
    #[test]
    fn a_capability_failure_is_retried_on_the_same_model_per_model() {
        let l = limits(json!({"recovery": {"capability": {"retries": 1}}}), json!({}), &["m1@1", "m2@1"]);
        let mut h = vec![past("m1@1", None, "capability")];
        assert_eq!(decide(&l, &h, "capability"), Next::Retry { model: Some("m1@1".into()), k: 1, delay: Duration::ZERO });
        h.push(past("m1@1", Some(CAPABILITY_RETRY), "capability"));
        assert_eq!(decide(&l, &h, "capability"), Next::Escalate { model: "m2@1".into(), k: 1 });
        h.push(past("m2@1", Some("escalation"), "capability"));
        assert_eq!(decide(&l, &h, "capability"), Next::Retry { model: Some("m2@1".into()), k: 1, delay: Duration::ZERO });
        h.push(past("m2@1", Some(CAPABILITY_RETRY), "capability"));
        assert_eq!(decide(&l, &h, "capability"), Next::Block { to: "person" });
        // A capability retry spends no transient retry.
        let l = limits(json!({"recovery": {"capability": {"retries": 1}, "transient": {"retries": 1}}}), json!({}), &[]);
        let h = vec![past("m1@1", None, "capability"), past("m1@1", Some(CAPABILITY_RETRY), "transient")];
        assert!(matches!(decide(&l, &h, "transient"), Next::Retry { k: 1, .. }));
    }

    #[test]
    fn escalation_stops_at_its_cap_and_without_a_pool() {
        let capped = limits(json!({"recovery": {"capability": {"maxEscalations": 1}}}), json!({}), &["m1@1", "m2@1", "m3@1"]);
        let h = vec![past("m1@1", None, "capability"), past("m2@1", Some("escalation"), "capability")];
        assert_eq!(decide(&capped, &h, "capability"), Next::Block { to: "person" });
        let none = limits(json!({}), json!({}), &[]);
        assert_eq!(decide(&none, &h[..1], "capability"), Next::Block { to: "person" });
        let forbidden = limits(json!({}), json!({"recovery": {"escalationModels": ["m1"]}}), &["m1@1", "m2@1"]);
        assert_eq!(decide(&forbidden, &h[..1], "capability"), Next::Block { to: "person" });
    }

    #[test]
    fn an_answer_counts_afresh() {
        let l = limits(json!({"recovery": {"transient": {"retries": 1}}}), json!({}), &[]);
        let h = vec![
            past("tm@1", None, "transient"),
            past("tm@1", Some("retry"), "transient"),
            past("tm@1", Some("answer"), "transient"),
        ];
        assert!(matches!(decide(&l, &h, "transient"), Next::Retry { k: 1, .. }));
    }

    #[test]
    fn a_model_that_failed_stays_failed_across_an_answer() {
        // FS-504, BS-457: m1 failed, m2 blocked and was answered, then failed on the answer's
        // attempt; m3, not m1, is next, the escalation counted afresh.
        let l = limits(json!({}), json!({}), &["m1@1", "m2@1", "m3@1"]);
        let mut blocked = past("m2@1", Some("escalation"), "underspecified");
        blocked.outcome = Some("blocked".into());
        let h = vec![past("m1@1", None, "capability"), blocked, past("m2@1", Some("answer"), "capability")];
        assert_eq!(decide(&l, &h, "capability"), Next::Escalate { model: "m3@1".into(), k: 1 });
    }

    #[test]
    fn classes_block_where_their_requirements_say() {
        let l = limits(json!({}), json!({}), &[]);
        let h = vec![past("tm@1", None, "x")];
        assert_eq!(decide(&l, &h, "policy"), Next::Fail);
        assert_eq!(decide(&l, &h, "underspecified"), Next::Block { to: "resolver" });
        assert_eq!(decide(&l, &h, "upstream"), Next::Block { to: "resolver" });
        assert_eq!(decide(&l, &h, "budget"), Next::Block { to: "person" });
        assert_eq!(decide(&l, &h, "loop"), Next::Block { to: "person" });
    }

    #[test]
    fn the_block_limit_turns_a_question_to_a_person() {
        let l = limits(json!({}), json!({"blockLimit": 3}), &[]);
        assert_eq!(addressee("resolver", 0, &l), "resolver");
        assert_eq!(addressee("resolver", 1, &l), "resolver");
        assert_eq!(addressee("resolver", 2, &l), "person");
    }
}
