// SPDX-License-Identifier: Apache-2.0

//! A job's status, and its pushing (ARCHITECTURE.md, "drome's API, from area 5.7", "Status,
//! pushed"; FS-287, FS-288): a message after each change of a node's state, derived from the log
//! and holding no artifact content, no transcript and no question text, and under 8 KiB.
use std::collections::{BTreeMap, HashMap, VecDeque};
use std::sync::Arc;
use std::time::Duration;

use bytes::Bytes;
use serde_json::{Value, json};

use crate::Drome;
use crate::records::{Kind, NodeState, Publication, Settlement};

/// Every message is cut to fit under this many bytes, a margin below the 8 KiB the specs allow.
const LIMIT: usize = 8000;

/// How often a subscription looks at the log for what has been appended since.
const TICK: Duration = Duration::from_millis(50);

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// The status of `job`: for a change of a node's state, the record that made it, `(seq, at,
/// body)`; none for a snapshot, which reflects the job as it stands. The counts, the spend, the
/// open questions and the references are the job's as they stand when the message is made.
pub fn message(d: &Drome, job: &str, change: Option<(i64, &str, &Value)>) -> Result<Value, String> {
    let nodes = d.db.nodes(job).map_err(err)?;
    let mut counts: BTreeMap<&str, u64> = BTreeMap::new();
    for n in &nodes {
        *counts.entry(n.state.as_str()).or_default() += 1;
    }
    let (mut usd, mut tokens) = (0.0, 0u64);
    for (_, _, body) in d.db.records_of(job, Settlement::KIND).map_err(err)? {
        usd += body["costUsd"].as_f64().unwrap_or(0.0);
        tokens += body["tokensIn"].as_u64().unwrap_or(0) + body["tokensOut"].as_u64().unwrap_or(0);
    }
    // The place and state of a question, never what it asks (FS-287): `needed`, `why` and
    // `options` are in no status, whoever subscribes. Newest first.
    let mut open = Vec::new();
    for n in &nodes {
        for q in d.db.questions(job, &n.name).map_err(err)?.into_iter().filter(|q| q.open) {
            let at = q.at();
            open.push(json!({
                "question": q.question,
                "node": q.node,
                "addressedTo": q.addressed_to,
                "state": if at.is_some() { "offered" } else { "raised" },
                "waitsAt": at.unwrap_or(&q.addressed_to),
            }));
        }
    }
    open.reverse();
    let mut refs: Vec<Value> = Vec::new();
    for (_, _, body) in d.db.records_of(job, Publication::KIND).map_err(err)?.into_iter().rev() {
        if !refs.contains(&body["artifact"]) {
            refs.push(body["artifact"].clone());
        }
    }
    let outcome = match change {
        Some((_, _, body)) => body["outcome"].clone(),
        None => json!(d.db.job(job).map_err(err)?.and_then(|j| j.outcome)),
    };
    let mut m = json!({
        "job": job,
        "seq": match change {
            Some((seq, _, _)) => seq,
            None => head(d, job)?,
        },
        "at": change.map_or_else(crate::db::now, |c| c.1.to_string()),
        "outcome": outcome,
        "counts": counts,
        "spend": {"usd": usd, "tokens": tokens},
        "open": open,
        "refs": refs,
        "truncated": false,
    });
    if let Some((_, _, body)) = change {
        m["node"] = body["node"].clone();
        m["state"] = body["state"].clone();
    }
    // Its suspension, and its deadline as it now stands (5.14, FS-497).
    m["suspended"] = suspended(d, job)?;
    m["deadline"] = json!(d.db.job_deadline(job).map_err(err)?);
    Ok(fit(m))
}

/// The job's suspension while it lasts, `{"by", "at"}`; null for a job running, or one that has
/// an outcome (5.14).
pub fn suspended(d: &Drome, job: &str) -> Result<Value, String> {
    if d.db.job(job).map_err(err)?.is_none_or(|j| j.outcome.is_some()) {
        return Ok(Value::Null);
    }
    Ok(match d.db.suspension(job).map_err(err)? {
        Some((by, at)) => json!({"by": by, "at": at}),
        None => Value::Null,
    })
}

/// The one message a follow of a job that already has its outcome gives (5.13, FS-492): `ended`,
/// what ended it, and a sentence a person reads. None for a job with no outcome.
pub fn closing(d: &Drome, job: &str) -> Result<Option<Value>, String> {
    let Some(outcome) = d.db.job(job).map_err(err)?.and_then(|j| j.outcome) else { return Ok(None) };
    // The record as the log holds it.
    let record = |kind: &str| -> Result<Value, String> {
        let rows = d.db.records(job, 0).map_err(err)?;
        Ok(rows.into_iter().find(|r| r.kind == kind).map(|r| serde_json::from_str(&r.body).unwrap_or(Value::Null)).unwrap_or(Value::Null))
    };
    let (ended, error, reason, text) = match outcome.as_str() {
        "discharged" => ("completed", None, None, "completed".to_string()),
        "failed" => {
            // The failure's reason in words, as the job's result gives it, never the record's
            // `text` digest (F15); `erased` once an erasure took it (OQ-22).
            let f = d.db.bodies(job, crate::records::Failed::KIND).map_err(err)?.first().cloned().unwrap_or(Value::Null);
            let field = |k: &str| f[k].as_str().unwrap_or_default().to_string();
            let reason = if crate::texts::is_erased(&f) { crate::gateway::ERASED.to_string() } else { field("reason") };
            let error = format!("{}: {}: {}", field("node"), field("class"), reason);
            let text = format!("finished with error {error}");
            ("failed", Some(error), None, text)
        }
        "abandoned" => {
            let reason = record(crate::records::Abandoned::KIND)?["reason"].as_str().unwrap_or_default().to_string();
            let text = format!("abandoned: {reason}");
            ("abandoned", None, Some(reason), text)
        }
        _ => ("cancelled", None, None, "cancelled".to_string()),
    };
    Ok(Some(json!({"job": job, "at": crate::db::now(), "ended": ended, "error": error, "reason": reason, "text": text})))
}

/// A message cut to what fits under the limit, `refs` first and then `open`, oldest first, with
/// `truncated` saying so.
fn fit(mut m: Value) -> Value {
    for field in ["refs", "open"] {
        while m.to_string().len() > LIMIT {
            let Some(list) = m[field].as_array_mut().filter(|l| !l.is_empty()) else { break };
            list.pop();
            m["truncated"] = json!(true);
        }
    }
    m
}

/// The newest record of the job's log.
fn head(d: &Drome, job: &str) -> Result<i64, String> {
    d.db.read(|c| c.query_row("SELECT COALESCE(MAX(seq), 0) FROM log WHERE job_id = ?1", [job], |r| r.get::<_, i64>(0))).map_err(err)
}

struct Follow {
    d: Arc<Drome>,
    job: String,
    seen: i64,
    queue: VecDeque<Value>,
    started: bool,
    /// The state each node was last reported in, so that a record that repeats it, as the second
    /// `running` after an answer does, is not a change and gives no message.
    states: HashMap<String, String>,
}

/// The lines of a subscription to `job`: one JSON message for each change of a node's state after
/// the subscription was made, in the log's order, none merged, each once the record is in the log;
/// it ends when the job has an outcome and everything before it was sent. The client closing the
/// connection drops the stream.
pub fn follow(d: Arc<Drome>, job: String) -> Result<impl futures_util::Stream<Item = Result<Bytes, std::convert::Infallible>>, String> {
    let seen = head(&d, &job)?;
    let mut states = HashMap::new();
    for (seq, _, body) in d.db.records_of(&job, NodeState::KIND).map_err(err)? {
        if seq <= seen {
            states.insert(body["node"].as_str().unwrap_or_default().to_string(), body["state"].as_str().unwrap_or_default().to_string());
        }
    }
    // A job that already has its outcome gives one message saying how it ended, and the follow
    // ends (5.13, FS-492); one that gets it later ends with no such message (FS-480).
    let mut queue = VecDeque::new();
    let mut seen = seen;
    if let Some(m) = closing(&d, &job)? {
        queue.push_back(m);
        seen = i64::MAX;
    }
    let state = Follow { d, job, seen, queue, started: false, states };
    Ok(futures_util::stream::unfold(state, |mut s| async move {
        // A first empty line sends the response's head at once, so that a client knows it is
        // attached; a client reads past blank lines.
        if !s.started {
            s.started = true;
            return Some((Ok(Bytes::from_static(b"\n")), s));
        }
        loop {
            if let Some(m) = s.queue.pop_front() {
                let mut line = m.to_string().into_bytes();
                line.push(b'\n');
                return Some((Ok(Bytes::from(line)), s));
            }
            // The outcome is read before the log, so that nothing appended with it is lost.
            let decided = s.d.db.job(&s.job).ok().flatten().is_none_or(|j| j.outcome.is_some());
            let rows = s.d.db.records(&s.job, s.seen).unwrap_or_default();
            for r in &rows {
                s.seen = r.seq;
                if r.kind == NodeState::KIND {
                    let body: Value = serde_json::from_str(&r.body).unwrap_or(Value::Null);
                    let (node, now) = (body["node"].as_str().unwrap_or_default().to_string(), body["state"].as_str().unwrap_or_default().to_string());
                    if s.states.insert(node, now.clone()).is_some_and(|before| before == now) {
                        continue;
                    }
                    match message(&s.d, &s.job, Some((r.seq, &r.at, &body))) {
                        Ok(m) => s.queue.push_back(m),
                        Err(e) => s.d.log(format!("{}: a status message could not be made: {e}", s.job)),
                    }
                }
            }
            if s.queue.is_empty() {
                if decided && rows.is_empty() {
                    return None;
                }
                tokio::time::sleep(TICK).await;
            }
        }
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_message_is_cut_to_fit_and_says_so() {
        let digest = "sha256:".to_string() + &"a".repeat(64);
        let open: Vec<Value> = (0..200).map(|i| json!({"question": format!("a{i}-q"), "node": "n1", "addressedTo": "person", "state": "offered", "waitsAt": "person"})).collect();
        let m = fit(json!({"job": "j1", "open": open, "refs": vec![digest; 300], "truncated": false}));
        assert!(m.to_string().len() <= LIMIT);
        assert_eq!(m["truncated"], true);
        assert!(m["refs"].as_array().unwrap().is_empty() && !m["open"].as_array().unwrap().is_empty());
    }

    #[test]
    fn a_message_that_fits_is_left_whole() {
        let m = fit(json!({"job": "j1", "open": [{"question": "q"}], "refs": ["d"], "truncated": false}));
        assert_eq!((m["truncated"].clone(), m["refs"].as_array().unwrap().len()), (json!(false), 1));
    }
}
