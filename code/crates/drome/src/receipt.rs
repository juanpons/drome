// SPDX-License-Identifier: Apache-2.0

//! A delivered result's receipt, derived from the log when it is read and never stored (ARCHITECTURE.md,
//! "drome's API, from area 5.6"; FS-280 to FS-284): what established the artifact, what was not
//! checked, and what stood behind it.
use std::collections::{BTreeSet, HashSet};

use serde_json::{Value, json};

use crate::Drome;
use crate::records::{Acceptance, AttemptEnded, AttemptStarted, Check, Fused, Kind, NodeState, Publication, Read, Settlement};

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// The job that delivered `digest` and its outcome, `discharged` or `abandoned`: none for an
/// artifact that no job delivers as its result.
pub fn delivered_by(d: &Drome, digest: &str) -> Result<Option<(String, String)>, String> {
    let mut jobs: Vec<String> = d.db.publications_of(digest).map_err(err)?.into_iter().map(|(job, _, _)| job).collect();
    jobs.dedup();
    for job in jobs {
        if let Some(delivery) = crate::stopper::delivery(d, &job)? {
            let state = delivery["state"].as_str().unwrap_or_default();
            if delivery["artifact"] == digest && (state == "discharged" || state == "abandoned") {
                return Ok(Some((job, state.to_string())));
            }
        }
    }
    Ok(None)
}

/// The receipt of `digest`, delivered by `job` with `state`.
pub fn of(d: &Drome, job: &str, state: &str, digest: &str) -> Result<Value, String> {
    let (nodes, attempts, published) = lineage(d, job, digest)?;
    let declaration = crate::runner::declaration(d, job)?;
    let accepted: Vec<Acceptance> = d
        .db
        .records_where(job, Acceptance::KIND, "result", digest)
        .map_err(err)?
        .into_iter()
        .filter_map(|(_, _, b)| serde_json::from_value(b).ok())
        .collect();

    // The checks: the acceptance contract's, those of fuses and those of output contracts.
    let mut checks = Vec::new();
    for a in &accepted {
        for c in &a.checks {
            checks.push(json!({"check": c.check, "version": c.version, "result": c.outcome, "role": "acceptance", "judged": digest}));
        }
    }
    for (_, _, body) in d.db.records_of(job, Check::KIND).map_err(err)? {
        let Ok(c) = serde_json::from_value::<Check>(body) else { continue };
        if !attempts.contains(&c.attempt) {
            continue;
        }
        let role = if c.fuse.is_some() { "fuse" } else { "output" };
        checks.push(json!({"check": c.check, "version": c.version, "result": c.result, "role": role, "judged": c.artifact}));
    }

    // What was not checked: inputs no contract of drome's covers, and checks no measurement stands behind.
    let mut inputs = Vec::new();
    for e in crate::report::coverage(&declaration) {
        if e["strength"] == "none" && e["to"].as_str().is_some_and(|n| nodes.iter().any(|x| x == n)) {
            inputs.push(json!({"source": e["from"], "readBy": e["to"]}));
        }
    }
    let mut unmeasured = Vec::new();
    let mut seen = BTreeSet::new();
    for c in &checks {
        let (Some(name), Some(version)) = (c["check"].as_str(), c["version"].as_u64()) else { continue };
        if !seen.insert((name.to_string(), version)) {
            continue;
        }
        let Some((_, manifest)) = d.db.resolve("Check", name, Some(version)).map_err(err)? else { continue };
        if !crate::admission::validated(&manifest["spec"]) {
            unmeasured.push(json!({"check": name, "version": version}));
        }
    }
    let complete = inputs.is_empty() && unmeasured.is_empty();

    // What stood behind it.
    let all = started(d, job)?;
    let mut steps = Vec::new();
    for node in &nodes {
        let n = all.iter().filter(|a| &a.node == node && a.is_of_node()).count();
        // The model of the attempt whose output is the step's on the lineage: after an
        // escalation, the model escalated to (F16); the node's as admitted when none is found.
        let ran = published.iter().find(|(n, _)| n == node).and_then(|(_, at)| all.iter().find(|a| &a.attempt == at)).and_then(|a| a.model.clone());
        let admitted = match ran {
            Some(m) => Some(m),
            None => crate::runner::admitted_node(d, job, node)?.and_then(|a| a.model),
        };
        let model = match admitted {
            Some(m) => {
                let (name, version) = m.split_once('@').map(|(n, v)| (n.to_string(), v.parse::<u64>().ok())).unwrap_or((m.clone(), None));
                let spec = d.db.resolve("Model", &name, version).map_err(err)?.map(|(_, m)| m["spec"].clone()).unwrap_or(Value::Null);
                json!({"name": name, "version": version, "endpoint": spec["endpoint"], "contextWindow": crate::windows::tokens(&spec), "window": crate::windows::of(&spec)})
            }
            None => Value::Null,
        };
        steps.push(json!({"node": node, "attempts": n, "model": model}));
    }
    // A receipt's figures are summed one way, in whole units (nano-dollars, milliseconds), and
    // written as the nearest number to that decimal, so that the receipt stored at a registration
    // and the same receipt computed again agree (BS-244).
    let (mut nano_usd, mut tokens_in, mut tokens_out) = (0i64, 0u64, 0u64);
    for (_, _, body) in d.db.records_of(job, Settlement::KIND).map_err(err)? {
        let Ok(s) = serde_json::from_value::<Settlement>(body) else { continue };
        let inside = match d.db.call(job, &s.call).map_err(err)? {
            Some(c) => attempts.contains(&c.attempt),
            None => true,
        };
        if inside {
            nano_usd += (s.cost_usd.unwrap_or(0.0) * 1e9).round() as i64;
            tokens_in += s.tokens_in.unwrap_or(0);
            tokens_out += s.tokens_out.unwrap_or(0);
        }
    }
    let usd = figure(nano_usd, 1e9);
    let seconds = {
        let from = d.db.records_of(job, "admitted").map_err(err)?.into_iter().next().map(|(_, at, _)| at);
        let to = d.db.records_where(job, Publication::KIND, "artifact", digest).map_err(err)?.into_iter().next_back().map(|(_, at, _)| at);
        match (from.and_then(|t| humantime::parse_rfc3339(&t).ok()), to.and_then(|t| humantime::parse_rfc3339(&t).ok())) {
            (Some(a), Some(b)) => figure(b.duration_since(a).unwrap_or_default().as_millis() as i64, 1e3),
            _ => 0.0,
        }
    };

    let mut failed: Vec<Value> = Vec::new();
    if state == "abandoned" {
        for a in &accepted {
            for c in a.checks.iter().filter(|c| c.outcome != "pass") {
                let item = json!({"check": c.check, "version": c.version, "result": c.outcome});
                if !failed.contains(&item) {
                    failed.push(item);
                }
            }
        }
    }
    let labels = crate::labels::of(&d.db, digest)?.map(|l| l.to_json()).unwrap_or(Value::Null);
    // An acceptance contract of built-in Checks alone, with no judge and no person, checked only
    // that the output is present, or parses: the receipt says so (8.3, FS-432).
    let checked_only = crate::acceptance::current(d, job)
        .ok()
        .and_then(|c| crate::defaults::checked_only(&c.checks, c.judge.is_some(), c.person));
    let mut receipt = json!({
        "subject": digest,
        "job": job,
        "outcome": match state {
            "discharged" => "accepted",
            "registered" => "registered",
            _ => "not accepted",
        },
        "labels": labels,
        "checks": checks,
        "notChecked": {"inputs": inputs, "checks": unmeasured},
        "complete": complete,
        "behind": {"steps": steps, "spend": {"tokensIn": tokens_in, "tokensOut": tokens_out, "usd": usd, "seconds": seconds}},
        "failed": failed,
        "after": after(d, job, state)?,
        // From area 4.8, each request whose response an attempt on the lineage read (FS-527).
        "requests": crate::requests::on_lineage(d, job, &attempts)?,
    });
    if let Some(only) = checked_only {
        receipt["checkedOnly"] = json!(only);
    }
    Ok(receipt)
}

/// The nodes after the result of a discharged job and how each ended, in the order of the job's
/// nodes (5.16, FS-508): `{"node", "outcome", "class", "reason", "cancelledBy"}`, `class` and
/// `reason` a failed node's last attempt's, `cancelledBy` what cancelled a cancelled one —
/// `deadline`, `budget`, or `cancel` for anything else. None for any other job.
fn after(d: &Drome, job: &str, state: &str) -> Result<Vec<Value>, String> {
    if state != "discharged" {
        return Ok(vec![]);
    }
    let rows = d.db.nodes(job).map_err(err)?;
    let mut out = Vec::new();
    for node in crate::acceptance::after_nodes(d, job)? {
        let outcome = rows.iter().find(|r| r.name == node).map(|r| r.state.clone()).unwrap_or_default();
        let last = d.db.records_where(job, NodeState::KIND, "node", &node).map_err(err)?.into_iter().rev().find(|(_, _, b)| b["state"] == outcome).map(|(_, _, b)| b);
        let (mut class, mut reason, mut by) = (Value::Null, Value::Null, Value::Null);
        match outcome.as_str() {
            "failed" => {
                let ended = match d.db.attempts(job, &node).map_err(err)?.pop() {
                    Some(a) => d.db.records_where(job, AttemptEnded::KIND, "attempt", &a.attempt).map_err(err)?.pop().map(|(_, _, b)| b),
                    None => None,
                };
                let from = |field: &str| {
                    ended.as_ref().map(|b| b[field].clone()).filter(|v| !v.is_null()).or_else(|| last.as_ref().map(|b| b[field].clone())).unwrap_or(Value::Null)
                };
                class = from("class");
                reason = from("reason");
            }
            "cancelled" => {
                by = last.as_ref().map(|b| b["cancelledBy"].clone()).filter(|v| !v.is_null()).unwrap_or_else(|| json!("cancel"));
            }
            _ => {}
        }
        out.push(json!({"node": node, "outcome": outcome, "class": class, "reason": reason, "cancelledBy": by}));
    }
    Ok(out)
}

fn started(d: &Drome, job: &str) -> Result<Vec<AttemptStarted>, String> {
    Ok(d.db.records_of(job, AttemptStarted::KIND).map_err(err)?.into_iter().filter_map(|(_, _, b)| serde_json::from_value(b).ok()).collect())
}

/// The nodes on the lineage of `digest`, in the order found, and every attempt of each: what
/// published it, what that attempt read, and the candidates a fuse chose it from; and, by node, the
/// attempt that published its output on the lineage, the first found.
fn lineage(d: &Drome, job: &str, digest: &str) -> Result<Lineage, String> {
    let mut nodes: Vec<String> = Vec::new();
    let mut published: Vec<(String, String)> = Vec::new();
    let mut seen: HashSet<String> = HashSet::new();
    let mut queue = vec![digest.to_string()];
    while let Some(artifact) = queue.pop() {
        if !seen.insert(artifact.clone()) {
            continue;
        }
        for (_, _, body) in d.db.records_where(job, Publication::KIND, "artifact", &artifact).map_err(err)? {
            let Ok(p) = serde_json::from_value::<Publication>(body) else { continue };
            if !nodes.contains(&p.node) {
                nodes.push(p.node.clone());
            }
            if !published.iter().any(|(n, _)| n == &p.node) {
                published.push((p.node.clone(), p.attempt.clone()));
            }
            for (_, _, r) in d.db.records_where(job, Read::KIND, "attempt", &p.attempt).map_err(err)? {
                if let Ok(r) = serde_json::from_value::<Read>(r) {
                    queue.push(r.artifact);
                }
            }
            if let Some(at) = p.fused.as_ref().and_then(Value::as_i64) {
                let fused = d.db.records_of(job, Fused::KIND).map_err(err)?.into_iter().find(|(s, _, _)| *s == at);
                if let Some(f) = fused.and_then(|(_, _, b)| serde_json::from_value::<Fused>(b).ok()) {
                    queue.extend(f.candidates.into_iter().map(|c| c.artifact));
                }
            }
        }
    }
    let attempts = started(d, job)?.into_iter().filter(|a| nodes.contains(&a.node)).map(|a| a.attempt).collect();
    Ok((nodes, attempts, published))
}

/// A lineage: its nodes, their attempts, and by node the attempt that published on it.
type Lineage = (Vec<String>, HashSet<String>, Vec<(String, String)>);

/// A whole count of `per`ths as the number a receipt writes: the nearest to that decimal, the
/// same however it was summed (BS-244).
pub fn figure(count: i64, per: f64) -> f64 {
    count as f64 / per
}

#[cfg(test)]
mod figure_tests {
    use super::figure;

    #[test]
    fn a_figure_is_written_as_its_decimal() {
        // 1 s and 582 ms as a Duration's f64 is 1.5819999999999999.
        let d = std::time::Duration::from_millis(1582);
        assert_eq!(serde_json::to_string(&figure(d.as_millis() as i64, 1e3)).unwrap(), "1.582");
        assert_eq!(serde_json::to_string(&figure(30_000, 1e9)).unwrap(), "0.00003");
        let summed: i64 = [0.1f64, 0.2].iter().map(|x| (x * 1e9).round() as i64).sum();
        assert_eq!(figure(summed, 1e9), 0.3);
    }
}
