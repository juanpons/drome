// SPDX-License-Identifier: Apache-2.0

//! A job's report, derived from the log as every report is (ARCHITECTURE.md, "drome's API, from
//! area 4.5", "The job's report"). From area 4.5 it holds `coverage`: for every edge of the job,
//! declared or created at run time, the strength of the contract that checks it (FS-242).
//!
//! From area 5.7 it holds, beside `coverage`, the figures FS-285 and FS-286 ask for: `outcome`,
//! `cost` with its split by kind and its compute time, `time`, `waiting` and `questions`
//! (ARCHITECTURE.md, "drome's API, from area 5.7"). Each is recomputed from the log and none is
//! folded into another.
use std::collections::{BTreeSet, HashMap};
use std::time::SystemTime;

use serde_json::{Value, json};

use crate::Drome;
use crate::records::{Acceptance, Answer, AttemptEnded, AttemptStarted, Check, Kind, Offered, Publication, Question, Settlement};

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

pub fn of(d: &Drome, job: &str) -> Result<Value, String> {
    let declaration = crate::runner::declaration(d, job)?;
    let log = Log::read(d, job)?;
    let now = crate::db::now();
    let until = log.outcome_at().unwrap_or(&now);
    Ok(json!({
        "coverage": coverage(&declaration),
        "outcome": {"checks": checks(&log)},
        "cost": cost(d, job, &declaration, &log)?,
        "time": {"seconds": seconds_between(log.first_at(), Some(until))},
        "waiting": waiting(&log, until),
        "questions": questions(&log),
        "models": models(d, &log)?,
    }))
}

/// Each Model version a node's attempt ran on, with its window and where it came from (1.12,
/// FS-620): `{"model", "version", "window"}`, in the order first used.
fn models(d: &Drome, log: &Log) -> Result<Vec<Value>, String> {
    let mut seen = BTreeSet::new();
    let mut out = Vec::new();
    for (_, b) in log.kind(AttemptStarted::KIND) {
        let Some(m) = b["model"].as_str() else { continue };
        if !seen.insert(m.to_string()) {
            continue;
        }
        let (name, version) = m.split_once('@').map(|(n, v)| (n, v.parse::<u64>().ok())).unwrap_or((m, None));
        let found = d.db.resolve("Model", name, version).map_err(err)?;
        let (version, window) = match found {
            Some((v, manifest)) => (Some(v), crate::windows::of(&manifest["spec"])),
            None => (version, Value::Null),
        };
        out.push(json!({"model": name, "version": version, "window": window}));
    }
    Ok(out)
}

/// A job's records, read once for one report: `(seq, kind, at, body)`.
struct Log {
    rows: Vec<(i64, String, String, Value)>,
}

impl Log {
    fn read(d: &Drome, job: &str) -> Result<Log, String> {
        let rows = d.db.records(job, 0).map_err(err)?;
        Ok(Log { rows: rows.into_iter().map(|r| (r.seq, r.kind, r.at, serde_json::from_str(&r.body).unwrap_or(Value::Null))).collect() })
    }

    /// The `(at, body)` of the records of `kind`, in order.
    fn kind<'a>(&'a self, kind: &'a str) -> impl DoubleEndedIterator<Item = (&'a str, &'a Value)> {
        self.rows.iter().filter(move |r| r.1 == kind).map(|r| (r.2.as_str(), &r.3))
    }

    fn first_at(&self) -> Option<&str> {
        self.rows.first().map(|r| r.2.as_str())
    }

    /// When the job's outcome was recorded: its first `discharged`, `abandoned` or `failed`.
    fn outcome_at(&self) -> Option<&str> {
        self.rows.iter().find(|r| matches!(r.1.as_str(), "discharged" | "abandoned" | "failed")).map(|r| r.2.as_str())
    }

    /// The node each attempt names, a resolver's included.
    fn attempt_nodes(&self) -> HashMap<&str, &str> {
        self.kind(AttemptStarted::KIND).filter_map(|(_, b)| Some((b["attempt"].as_str()?, b["node"].as_str()?))).collect()
    }
}

fn seconds_between(from: Option<&str>, to: Option<&str>) -> f64 {
    let instant = |at: &str| humantime::parse_rfc3339(at).ok();
    match (from.and_then(instant), to.and_then(instant)) {
        (Some(a), Some(b)) => b.duration_since(a).unwrap_or_default().as_secs_f64(),
        _ => 0.0,
    }
}

/// One entry per check that judged an output: how many of its results passed and failed, among
/// the `check` records and the checks of the `acceptance` records, and the attempts of the nodes
/// whose outputs it judged (resolvers' attempts are not a node's own, 4.2).
fn checks(log: &Log) -> Vec<Value> {
    struct Entry {
        check: String,
        version: Value,
        passed: u64,
        failed: u64,
        judged: BTreeSet<String>,
    }
    let node_of = log.attempt_nodes();
    let mut attempts: HashMap<&str, u64> = HashMap::new();
    for (_, b) in log.kind(AttemptStarted::KIND).filter(|(_, b)| b["resolves"].is_null() && b["role"].is_null()) {
        *attempts.entry(b["node"].as_str().unwrap_or_default()).or_default() += 1;
    }
    let mut entries: Vec<Entry> = Vec::new();
    let mut count = |check: &str, version: &Value, result: &str, judged: Option<&str>| {
        let at = match entries.iter().position(|e| e.check == check && &e.version == version) {
            Some(i) => i,
            None => {
                entries.push(Entry { check: check.into(), version: version.clone(), passed: 0, failed: 0, judged: BTreeSet::new() });
                entries.len() - 1
            }
        };
        match result {
            "pass" => entries[at].passed += 1,
            "fail" => entries[at].failed += 1,
            _ => {}
        }
        entries[at].judged.extend(judged.map(str::to_string));
    };
    for (_, b) in log.kind(Check::KIND) {
        let judged = b["attempt"].as_str().and_then(|a| node_of.get(a)).copied();
        count(b["check"].as_str().unwrap_or_default(), &b["version"], b["result"].as_str().unwrap_or_default(), judged);
    }
    for (_, b) in log.kind(Acceptance::KIND) {
        let produced = log.kind(Publication::KIND).filter(|(_, p)| p["artifact"] == b["result"]).filter_map(|(_, p)| p["node"].as_str()).next_back();
        for c in b["checks"].as_array().into_iter().flatten() {
            count(c["check"].as_str().unwrap_or_default(), &c["version"], c["outcome"].as_str().unwrap_or_default(), produced);
        }
    }
    entries
        .into_iter()
        .map(|e| {
            let attempts: u64 = e.judged.iter().map(|n| attempts.get(n.as_str()).copied().unwrap_or(0)).sum();
            json!({"check": e.check, "version": e.version, "passed": e.passed, "failed": e.failed, "attempts": attempts})
        })
        .collect()
}

/// The spend, split by kind from the settlements' tokens, and the seconds each program node
/// computed (FS-285). Within an attempt a request re-reads `min(tokensIn, the previous request's
/// tokensIn + tokensOut)` and the rest of its `tokensIn` is fresh; the first of an attempt is all
/// fresh. Tokens are priced at the Model of the attempt, as `costUsd` is.
fn cost(d: &Drome, job: &str, declaration: &Value, log: &Log) -> Result<Value, String> {
    let model_of: HashMap<&str, &str> = log.kind(AttemptStarted::KIND).filter_map(|(_, b)| Some((b["attempt"].as_str()?, b["model"].as_str()?))).collect();
    let mut prices: HashMap<&str, (f64, f64)> = HashMap::new();
    let mut previous: HashMap<String, (u64, u64)> = HashMap::new();
    let (mut usd, mut tokens_in, mut tokens_out) = (0.0, 0u64, 0u64);
    let (mut reread, mut fresh, mut output) = (0.0, 0.0, 0.0);
    for (_, s) in log.kind(Settlement::KIND) {
        usd += s["costUsd"].as_f64().unwrap_or(0.0);
        let (t_in, t_out) = (s["tokensIn"].as_u64().unwrap_or(0), s["tokensOut"].as_u64().unwrap_or(0));
        tokens_in += t_in;
        tokens_out += t_out;
        let Some(call) = s["call"].as_str() else { continue };
        let Some(call) = d.db.call(job, call).map_err(err)?.filter(|c| c.target_kind == "model") else { continue };
        let Some(&model) = model_of.get(call.attempt.as_str()) else { continue };
        if !prices.contains_key(model) {
            let (name, version) = model.split_once('@').map(|(n, v)| (n, v.parse::<u64>().ok())).unwrap_or((model, None));
            let spec = d.db.resolve("Model", name, version).map_err(err)?.map(|(_, m)| m["spec"].clone()).unwrap_or(Value::Null);
            let per = |k: &str| spec["price"][k].as_f64().unwrap_or(0.0) / 1e6;
            prices.insert(model, (per("inputPerMTok"), per("outputPerMTok")));
        }
        let (p_in, p_out) = prices[model];
        let re = previous.insert(call.attempt, (t_in, t_out)).map_or(0, |(i, o)| t_in.min(i + o));
        reread += re as f64 * p_in;
        fresh += (t_in - re) as f64 * p_in;
        output += t_out as f64 * p_out;
    }
    let node_of = log.attempt_nodes();
    let started: HashMap<&str, &str> = log.kind(AttemptStarted::KIND).filter_map(|(at, b)| Some((b["attempt"].as_str()?, at))).collect();
    let mut compute = Vec::new();
    for n in declaration["spec"]["nodes"].as_array().into_iter().flatten().filter(|n| n["executes"] == "program") {
        let name = n["name"].as_str().unwrap_or_default();
        let seconds: f64 = log
            .kind(AttemptEnded::KIND)
            .filter(|(_, e)| e["attempt"].as_str().and_then(|a| node_of.get(a)).is_some_and(|x| *x == name))
            .filter_map(|(at, e)| Some(seconds_between(started.get(e["attempt"].as_str()?).copied(), Some(at))))
            .sum();
        compute.push(json!({"node": name, "seconds": seconds}));
    }
    Ok(json!({
        "usd": usd,
        "tokensIn": tokens_in,
        "tokensOut": tokens_out,
        "split": {"rereadUsd": reread, "freshUsd": fresh, "outputUsd": output},
        "compute": compute,
    }))
}

/// Every question of the job: its record's body, when it was asked and when first answered.
fn asked(log: &Log) -> Vec<(&Value, &str, Option<&str>)> {
    log.kind(Question::KIND).map(|(at, q)| (q, at, log.kind(Answer::KIND).find(|(_, a)| a["question"] == q["question"]).map(|(a, _)| a))).collect()
}

fn questions(log: &Log) -> Vec<Value> {
    asked(log)
        .into_iter()
        .map(|(q, at, answered)| {
            // From area 4.8, whom a request is to, null for any other question, and who responded
            // through which surface, null while it is open (FS-519, FS-527).
            let answer = log.kind(Answer::KIND).find(|(_, a)| a["question"] == q["question"]).map(|(_, a)| a);
            json!({"question": q["question"], "node": q["node"], "addressedTo": q["addressedTo"], "askedAt": at,
                   "answeredAt": answered, "seconds": answered.map(|a| seconds_between(Some(at), Some(a))),
                   "to": q.get("to").cloned().unwrap_or(Value::Null), "respondedBy": crate::requests::responded_by(q, answer)})
        })
        .collect()
}

/// The time at least one question to a person was open, until `until` for one still open: the
/// union of their intervals, so that overlapping questions count once. A question counts from
/// when its requirement addresses it to a person, or its route first offers it to one, until it
/// is answered: an `underspecified` one is addressed to a resolver, and waits on no person while
/// the resolver or the scheduling agent has it (ARCHITECTURE.md, "The route").
///
/// From area 5.14, `{"seconds", "suspended"}`: `suspended` the sum of the job's suspensions, each
/// from its `suspended` record to the `resumed` after it, or to the job's end; `seconds` the length
/// of the union of the time a question waited and the time suspended, so that a question open
/// during a suspension counts once.
fn waiting(log: &Log, until: &str) -> Value {
    let instant = |at: &str| humantime::parse_rfc3339(at).ok();
    let mut suspensions: Vec<(SystemTime, SystemTime)> = Vec::new();
    let mut since: Option<SystemTime> = None;
    for r in &log.rows {
        match r.1.as_str() {
            "suspended" if since.is_none() => since = instant(&r.2),
            "resumed" => {
                if let (Some(a), Some(b)) = (since.take(), instant(&r.2)) {
                    suspensions.push((a, b));
                }
            }
            _ => {}
        }
    }
    if let (Some(a), Some(b)) = (since, instant(until)) {
        suspensions.push((a, b));
    }
    // A sum that starts at a positive zero: f64's `sum` of no terms is -0.0, which a report
    // would write `-0.0` (F12).
    let suspended: f64 = suspensions.iter().map(|(a, b)| b.duration_since(*a).unwrap_or_default().as_secs_f64()).fold(0.0, |s, x| s + x);
    let mut spans: Vec<(SystemTime, SystemTime)> = asked(log)
        .into_iter()
        .filter_map(|(q, at, answered)| {
            // From when it is addressed to a person, or its route first offers it to one.
            // The owner is a person: a request waits on one once offered to the owner (4.8).
            let person = |to: &Value| to == "person" || to == crate::requests::OWNER;
            let from = if person(&q["addressedTo"]) {
                at
            } else {
                log.kind(Offered::KIND).find(|(_, o)| o["question"] == q["question"] && person(&o["to"]))?.0
            };
            Some((instant(from)?, instant(answered.unwrap_or(until))?))
        })
        .collect();
    spans.extend(suspensions);
    spans.sort();
    let (mut total, mut end) = (0.0, None::<SystemTime>);
    for (a, b) in spans {
        let from = end.map_or(a, |e| a.max(e));
        total += b.duration_since(from).unwrap_or_default().as_secs_f64();
        end = Some(end.map_or(b, |e| e.max(b)));
    }
    json!({"seconds": total, "suspended": suspended})
}

/// One entry per input of every node, in the order the nodes were admitted or created. An edge
/// from a node has the strength of that node's output contract; one from a Dataset or an import
/// has `none`, since drome produced nothing on it.
pub fn coverage(declaration: &Value) -> Vec<Value> {
    let nodes: &[Value] = declaration["spec"]["nodes"].as_array().map(Vec::as_slice).unwrap_or_default();
    let mut out = Vec::new();
    for n in nodes {
        for i in n["inputs"].as_array().into_iter().flatten() {
            let (from, strength) = if let Some(p) = i["from"].as_str() {
                let strength = nodes.iter().find(|x| x["name"] == p).and_then(|x| x["output"]["strength"].as_str()).unwrap_or("none");
                (json!({"node": p}), strength)
            } else if let Some(ds) = i["dataset"].as_str() {
                (json!({"dataset": ds}), "none")
            } else if let Some(im) = i["import"].as_str() {
                (json!({"import": im}), "none")
            } else if let Some(m) = i["model"].as_str() {
                (json!({"model": m}), "none")
            } else {
                continue;
            };
            out.push(json!({"to": n["name"], "from": from, "strength": strength}));
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn each_edge_has_the_strength_of_its_producers_contract() {
        let m = json!({"spec": {"nodes": [
            {"name": "p1", "output": {"schema": {}, "strength": "schema"}},
            {"name": "p2", "output": {"checks": ["c"], "strength": "executable"}},
            {"name": "n1", "inputs": [{"from": "p2"}, {"from": "p1"}, {"dataset": "ds-public"}, {"import": "d1"}]}]}});
        let got: Vec<(String, String)> = coverage(&m).iter().map(|e| (e["from"].to_string(), e["strength"].as_str().unwrap().to_string())).collect();
        assert_eq!(
            got,
            vec![
                ("{\"node\":\"p2\"}".into(), "executable".into()),
                ("{\"node\":\"p1\"}".into(), "schema".into()),
                ("{\"dataset\":\"ds-public\"}".into(), "none".into()),
                ("{\"import\":\"d1\"}".into(), "none".into()),
            ]
        );
    }
}
