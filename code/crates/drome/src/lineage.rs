// SPDX-License-Identifier: Apache-2.0

//! Lineage, a view read from the log, never a second store (ARCHITECTURE.md, "Lineage is a view,
//! not a second store", and "Lineage", from area 3.4): what published an artifact, what that
//! attempt read, the candidates a fuse chose it from and why each other one lost (FS-201), and
//! what it superseded and why (FS-202).
use serde_json::{Value, json};

use crate::Drome;
use crate::records::{AttemptStarted, Fused, FusedCandidate, Kind, Publication, Read, Ready};

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// The lineage of `digest`, from its latest publication; None if nothing published it.
pub fn of(d: &Drome, digest: &str) -> Result<Option<Value>, String> {
    let Some((job, _, body)) = d.db.publications_of(digest).map_err(err)?.pop() else { return Ok(None) };
    let p: Publication = serde_json::from_value(body).map_err(err)?;
    let reads: Vec<Value> = d
        .db
        .records_where(&job, Read::KIND, "attempt", &p.attempt)
        .map_err(err)?
        .into_iter()
        .filter_map(|(_, _, b)| serde_json::from_value::<Read>(b).ok())
        .map(|r| json!({"artifact": r.artifact, "as": r.read_as}))
        .collect();
    let candidates = match p.fused.as_ref().and_then(Value::as_i64) {
        Some(at) => fused_at(d, &job, at)?.map(|f| Value::Array(candidates(&f, digest))).unwrap_or(Value::Null),
        None => Value::Null,
    };
    let supersedes = match &p.supersedes {
        Some(earlier) => json!({"artifact": earlier, "reason": reason(d, &job, &p.attempt)?}),
        None => Value::Null,
    };
    // A node created at run time: its owner, the attempt that created it, and its depth (FS-237).
    let created = crate::growth::created_record(d, &job, &p.node)?.map(|c| {
        json!({"owner": c.owner, "attempt": c.attempt, "depth": c.depth, "allowance": c.allowance, "again": c.again, "round": c.round})
    });
    // Its labels, and whether an erasure removed its payload, which leaves its lineage whole
    // (FS-316).
    let labels = crate::labels::of(&d.db, digest)?.map(|l| l.to_json());
    let erased = d.db.erased_artifact(digest).map_err(err)?.is_some();
    let inputs = dataset_inputs(d, &job, &p.node)?;
    Ok(Some(json!({
        "inputs": inputs,
        "labels": labels,
        "erased": erased,
        "created": created,
        "artifact": digest,
        "job": job,
        "node": p.node,
        // The named output it is, or null for the node's final answer (2.6).
        "output": p.output,
        "attempt": p.attempt,
        "reads": reads,
        "candidates": candidates,
        "supersedes": supersedes,
    })))
}

/// The Dataset items the node was given, from its last `ready` record: each with its Dataset, its
/// number, path and what it supersedes (5.21, FS-629), its labels, and `deleted` once its
/// Dataset's generation is (5.22, FS-637). Read from the records the job wrote and the items'
/// rows, which a delete leaves.
fn dataset_inputs(d: &Drome, job: &str, node: &str) -> Result<Vec<Value>, String> {
    let ready = d.db.records_where(job, Ready::KIND, "node", node).map_err(err)?.into_iter().last();
    let Some(ready) = ready.and_then(|(_, _, b)| serde_json::from_value::<Ready>(b).ok()) else { return Ok(vec![]) };
    let mut out = Vec::new();
    for i in ready.inputs.iter().filter(|i| i.dataset.is_some()) {
        let ds = i.dataset.clone().unwrap_or_default();
        let generation = i.generation.unwrap_or(1);
        let labels = crate::labels::of(&d.db, &i.artifact)?.map(|l| l.to_json());
        // The Dataset of the job's project, else of `shared`, as the job read it (FS-965).
        let key = crate::labels::job_dataset(&d.db, &crate::runner::project_of(d, job), &ds).map(|(k, _)| k).unwrap_or_else(|_| ds.clone());
        let deleted = d.db.generation_deleted(&key, generation).map_err(err)?;
        out.push(json!({
            "artifact": i.artifact, "dataset": ds, "generation": generation, "item": i.item, "path": i.path,
            "supersedes": i.supersedes, "labels": labels, "deleted": deleted,
        }));
    }
    Ok(out)
}

fn fused_at(d: &Drome, job: &str, seq: i64) -> Result<Option<Fused>, String> {
    let recs = d.db.records_of(job, Fused::KIND).map_err(err)?;
    Ok(recs.into_iter().find(|(s, _, _)| *s == seq).and_then(|(_, _, b)| serde_json::from_value(b).ok()))
}

/// Every candidate the fuse's decision names, once each, with whether it is `output`, and why
/// each other one lost (FS-201).
pub fn candidates(f: &Fused, output: &str) -> Vec<Value> {
    let flat: Vec<&String> = f.ranking.iter().flatten().flatten().collect();
    let mut seen = std::collections::HashSet::new();
    f.candidates
        .iter()
        .filter(|c| seen.insert(c.artifact.clone()))
        .map(|c| {
            let emitted = c.artifact == output;
            let lost = if emitted { Value::Null } else { lost(f, c, &flat) };
            json!({"artifact": c.artifact, "branch": c.branch, "attempt": c.attempt, "emitted": emitted, "lost": lost})
        })
        .collect()
}

/// Why a candidate the fuse did not emit lost: the first check that did not pass it; else its
/// place in the ranking as applied; else, for a `firstPass` fuse, that another passed first.
fn lost(f: &Fused, c: &FusedCandidate, flat: &[&String]) -> Value {
    if let Some(k) = c.checks.iter().find(|k| k.result != "pass") {
        return json!({"by": "check", "check": k.check, "version": k.version, "result": k.result});
    }
    if let Some(i) = flat.iter().position(|x| **x == c.artifact) {
        return json!({"by": "rank", "position": i + 1});
    }
    if f.mode == "firstPass" {
        return json!({"by": "first pass"});
    }
    json!({"by": f.rule})
}

/// Why the attempt's publication superseded the node's earlier output: the complaint that started
/// it, `{complaint, by, text}`; otherwise the record that started it, and how.
fn reason(d: &Drome, job: &str, attempt: &str) -> Result<Value, String> {
    let recs = d.db.records_where(job, AttemptStarted::KIND, "attempt", attempt).map_err(err)?;
    let Some((seq, _, body)) = recs.into_iter().last() else { return Ok(Value::Null) };
    let started: Option<AttemptStarted> = serde_json::from_value(body).ok();
    let recovery = started.and_then(|s| s.recovery);
    if let Some(r) = recovery.as_ref().filter(|r| r.kind == crate::complaint::KIND) {
        if let Some((node, _, text)) = crate::complaint::stated(d, job, &r.after)? {
            return Ok(json!({"complaint": r.after, "by": node, "text": text}));
        }
    }
    Ok(json!({"record": seq, "kind": recovery.map(|r| r.kind)}))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::records::FusedCheck;

    fn d(n: u8) -> String {
        format!("{n:x}").repeat(64)
    }

    fn cand(n: u8, result: &str) -> FusedCandidate {
        FusedCandidate {
            artifact: d(n),
            branch: Some(n as u64),
            attempt: Some(format!("a{n}")),
            checks: vec![FusedCheck { check: "chk-schema".into(), version: json!(1), result: result.into(), detail: d(9) }],
            survived: result == "pass",
            rejected_in: None,
        }
    }

    #[test]
    fn each_loser_says_why_it_lost() {
        let f = Fused {
            attempt: "f".into(),
            of: "w1".into(),
            round: 1,
            mode: "select".into(),
            candidates: vec![cand(1, "pass"), cand(2, "pass"), cand(3, "fail")],
            rule: "judge".into(),
            ranking: Some(vec![vec![d(1)], vec![d(2)]]),
            chosen: Some(d(1)),
            from: None,
            after: None,
        };
        let got = candidates(&f, &d(1));
        assert_eq!(got[0]["lost"], Value::Null);
        assert_eq!(got[0]["emitted"], true);
        assert_eq!(got[1]["lost"], json!({"by": "rank", "position": 2}));
        assert_eq!(got[2]["lost"], json!({"by": "check", "check": "chk-schema", "version": 1, "result": "fail"}));
        assert_eq!(got[2]["emitted"], false);
    }
}
