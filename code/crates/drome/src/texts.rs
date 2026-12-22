// SPDX-License-Identifier: Apache-2.0

//! Written text, held by digest (ARCHITECTURE.md, "drome's API, from area 6.5, for OQ-22";
//! FS-387). What a task, a model or a person writes into a record leaves its body for the store:
//! the record keeps `text`, the digest of a canonical JSON object holding those fields under
//! their former names, and the object is stored with the labels of what its writer had read, so
//! that an erasure reaches it as it reaches any payload (FS-313).
//!
//! - **Where.** In the append itself (`Db::append` and its kin): every record of a kind below
//!   that carries any of its fields, whoever wrote their values, is rewritten before its row is
//!   made. Nothing that builds a record need know.
//! - **One artifact per record.** The object names the job and the record's `seq` beside the
//!   text, so that two records holding the same words — every approval's `allow` — are two
//!   artifacts, each with its own labels: an erasure of one never takes the other's.
//! - **Reading.** `log(job)` answers each body as stored. drome's own readers, through the Db's
//!   readers of bodies, see the fields back in place, or `erased` in their stead once an erasure
//!   took the text.
use rusqlite::{Connection, OptionalExtension, params};
use serde_json::{Map, Value, json};

use crate::labels::Labels;

/// The field of a body that names its text.
pub const TEXT: &str = "text";
/// The field drome's readers find in place of an erased text's fields.
pub const ERASED: &str = "erased";
/// An acceptance's `judge.reason`, as its text holds it.
pub const JUDGE_REASON: &str = "judgeReason";

/// The fields of each kind that are written text. An acceptance's are its judge's reason and a
/// person's answer; the rest are fields of the body itself.
pub fn fields(kind: &str) -> &'static [&'static str] {
    match kind {
        "question" => &["needed", "why", "options"],
        "answer" => &["answer", "note"],
        "attempt-ended" | "closing" | "node" | "failed" => &["reason"],
        // A person's answer to a result left to them is written text too, which the build's
        // audit found inline (OQ-22, "As built").
        "acceptance" => &[JUDGE_REASON, "answer"],
        _ => &[],
    }
}

/// Takes the written text out of `body`, as the object its `text` will name, or None if it
/// holds none.
pub fn take(kind: &str, body: &mut Value) -> Option<Map<String, Value>> {
    let names = fields(kind);
    if names.is_empty() || !body.is_object() || body.get(TEXT).is_some() {
        return None;
    }
    let mut out = Map::new();
    for name in names {
        let taken = if *name == JUDGE_REASON {
            body.get_mut("judge").and_then(Value::as_object_mut).and_then(|j| j.remove("reason"))
        } else {
            body.as_object_mut().and_then(|b| b.remove(*name))
        };
        if let Some(v) = taken.filter(|v| !v.is_null()) {
            out.insert(name.to_string(), v);
        }
    }
    (!out.is_empty()).then_some(out)
}

/// Puts `text`'s fields back into `body`, where they were before `take`.
pub fn restore(kind: &str, body: &mut Value, text: &Value) {
    for name in fields(kind) {
        let Some(v) = text.get(*name).filter(|v| !v.is_null()) else { continue };
        if *name == JUDGE_REASON {
            if let Some(j) = body.get_mut("judge").and_then(Value::as_object_mut) {
                j.insert("reason".into(), v.clone());
            }
        } else if let Some(b) = body.as_object_mut() {
            b.insert(name.to_string(), v.clone());
        }
    }
}

/// The object a record's text is stored as: its fields, and the job and `seq` that make it the
/// record's own.
pub fn object(job: &str, seq: i64, mut taken: Map<String, Value>) -> Value {
    taken.insert("job".into(), json!(job));
    taken.insert("seq".into(), json!(seq));
    Value::Object(taken)
}

/// The labels of the text of `kind`'s record `body` (ARCHITECTURE.md, "Labels", for OQ-22), read
/// within the append that holds it, so that what the append itself records counts: those of the
/// attempt that wrote it, everything it had read, as its output would carry, and a question's own
/// `labels` besides (FS-221). A judge's reason takes the attempt whose result it judged, with the
/// result's own; text drome writes about a node takes its last attempt's; a person's answer and
/// note take the labels of the question they answer. Text about nothing that read anything is
/// public.
pub fn labels_in(c: &Connection, job: &str, kind: &str, body: &Value) -> rusqlite::Result<Labels> {
    let s = |f: &str| body[f].as_str().filter(|x| !x.is_empty()).map(str::to_string);
    let mut out = Labels::public();
    match kind {
        "question" => {
            if let Some(a) = s("attempt") {
                out = out.join(&attempt_labels(c, job, &a)?);
            }
            if let Some(l) = Labels::parse(&body["labels"]) {
                out = out.join(&l);
            }
        }
        "answer" => {
            let Some(q) = s("question") else { return Ok(out) };
            let mut stmt = c.prepare_cached("SELECT body FROM log WHERE job_id = ?1 AND kind = 'question' AND json_extract(body, '$.question') = ?2")?;
            let asked: Vec<String> = stmt.query_map(params![job, q], |r| r.get(0))?.collect::<rusqlite::Result<_>>()?;
            for asked in asked {
                let asked: Value = serde_json::from_str(&asked).unwrap_or(Value::Null);
                if let Some(l) = Labels::parse(&asked["labels"]) {
                    out = out.join(&l);
                }
                if let Some(l) = asked[TEXT].as_str().map(|t| labels_of(c, t)).transpose()?.flatten() {
                    out = out.join(&l);
                }
            }
            // The session works outside drome's fence: what it responds is untrusted, so what the
            // attempt that reads it outputs is too (4.8, FS-526). The owner's adds no label.
            // Unless a policy trusted it when it was recorded, as its `trustedBy` says (4.10, FS-705).
            if body["by"]["kind"] == crate::requests::SESSION && body["trustedBy"].is_null() {
                out.untrusted = true;
            }
        }
        "attempt-ended" => {
            if let Some(a) = s("attempt") {
                out = attempt_labels(c, job, &a)?;
            }
        }
        "closing" => {
            let attempt = match s("attempt") {
                Some(a) => Some(a),
                None => match s("call") {
                    Some(call) => c
                        .query_row("SELECT attempt FROM call WHERE job_id = ?1 AND call = ?2", params![job, call], |r| r.get::<_, String>(0))
                        .optional()?,
                    None => None,
                },
            };
            if let Some(a) = attempt.filter(|a| !a.is_empty()) {
                out = attempt_labels(c, job, &a)?;
            }
        }
        "node" | "failed" => {
            if let Some(n) = s("node") {
                let last: Option<String> = c
                    .query_row(
                        "SELECT attempt FROM attempt WHERE job_id = ?1 AND node = ?2 AND resolves IS NULL AND role IS NULL ORDER BY seq DESC LIMIT 1",
                        params![job, n],
                        |r| r.get(0),
                    )
                    .optional()?;
                if let Some(a) = last {
                    out = attempt_labels(c, job, &a)?;
                }
            }
        }
        "acceptance" => {
            if let Some(a) = s("attempt") {
                out = attempt_labels(c, job, &a)?;
            }
            if let Some(l) = s("result").map(|r| labels_of(c, &r)).transpose()?.flatten() {
                out = out.join(&l);
            }
        }
        _ => {}
    }
    Ok(out)
}

/// The labels of `call`'s catalogue entry, read within the append that holds it (FS-509): for a
/// notification, its question's (FS-223); for a call drome makes for a node at no attempt's
/// request, such as a compensation, the node's latest attempt's; otherwise those of the attempt
/// that made it, as they stand at the call's settlement. Public, trusted, with no restriction for a
/// call with none of these. A model request's or a tool call's own result counts as read: `results`
/// are the digests of what it answered, given in the same append, joined with any its log already
/// holds (FS-509, corrected in fixes-8), so that a request to an outside model carries
/// `outside-provenance` (FS-307).
pub fn catalogue_labels(c: &Connection, job: &str, call: &str, results: &[String]) -> rusqlite::Result<Labels> {
    let (mut out, question) = call_labels(c, job, call)?;
    if question {
        return Ok(out);
    }
    let mut digests: Vec<String> = results.to_vec();
    let mut stmt = c.prepare_cached(
        "SELECT json_extract(body, '$.output') FROM log WHERE job_id = ?1 AND kind = 'settlement' AND json_extract(body, '$.call') = ?2
         UNION ALL SELECT json_extract(body, '$.content') FROM log WHERE job_id = ?1 AND kind = 'response' AND json_extract(body, '$.call') = ?2",
    )?;
    digests.extend(stmt.query_map(params![job, call], |r| r.get::<_, Option<String>>(0))?.filter_map(|r| r.transpose()).collect::<rusqlite::Result<Vec<_>>>()?);
    for d in digests.iter().filter(|d| !d.is_empty()) {
        if let Some(l) = labels_of(c, d)? {
            out = out.join(&l);
        }
    }
    Ok(out)
}

/// The labels `catalogue_labels` starts from, before the call's result, and whether they are a
/// notification's question's.
fn call_labels(c: &Connection, job: &str, call: &str) -> rusqlite::Result<(Labels, bool)> {
    let intent: Option<String> = c
        .query_row(
            "SELECT body FROM log WHERE job_id = ?1 AND kind = 'intent' AND json_extract(body, '$.call') = ?2 ORDER BY seq LIMIT 1",
            params![job, call],
            |r| r.get(0),
        )
        .optional()?;
    let Some(intent) = intent.and_then(|b| serde_json::from_str::<Value>(&b).ok()) else { return Ok((Labels::public(), false)) };
    let s = |f: &str| intent[f].as_str().filter(|x| !x.is_empty()).map(str::to_string);
    if let Some(q) = s("question") {
        let asked: Option<String> = c
            .query_row(
                "SELECT body FROM log WHERE job_id = ?1 AND kind = 'question' AND json_extract(body, '$.question') = ?2 ORDER BY seq LIMIT 1",
                params![job, q],
                |r| r.get(0),
            )
            .optional()?;
        let asked = asked.and_then(|b| serde_json::from_str::<Value>(&b).ok()).unwrap_or(Value::Null);
        return Ok((labels_in(c, job, "question", &asked)?, true));
    }
    if s("by").as_deref() == Some("drome") {
        if let Some(n) = s("node") {
            return Ok((labels_in(c, job, "node", &json!({"node": n}))?, false));
        }
    }
    let labels = match s("attempt") {
        Some(a) => attempt_labels(c, job, &a)?,
        None => Labels::public(),
    };
    Ok((labels, false))
}

/// The labels `digest` carries, if any.
fn labels_of(c: &Connection, digest: &str) -> rusqlite::Result<Option<Labels>> {
    let t: Option<String> = c.query_row("SELECT labels FROM artifact_label WHERE digest = ?1", params![digest], |r| r.get(0)).optional()?;
    Ok(t.and_then(|t| serde_json::from_str::<Value>(&t).ok()).and_then(|v| Labels::parse(&v)))
}

/// What `attempt` has read, as `labels::read_by` combines it: its inputs, the outputs of the tool
/// calls it made and the questions it read, and what its node inherited when it was created.
fn attempt_labels(c: &Connection, job: &str, attempt: &str) -> rusqlite::Result<Labels> {
    let mut digests: Vec<String> = Vec::new();
    let mut stmt = c.prepare_cached(
        "SELECT json_extract(body, '$.artifact') FROM log WHERE job_id = ?1 AND kind = 'read' AND json_extract(body, '$.attempt') = ?2          AND json_extract(body, '$.as') IN ('input', 'call-output', 'question')",
    )?;
    digests.extend(stmt.query_map(params![job, attempt], |r| r.get::<_, Option<String>>(0))?.filter_map(|r| r.transpose()).collect::<rusqlite::Result<Vec<_>>>()?);
    let mut stmt = c.prepare_cached("SELECT output FROM call WHERE job_id = ?1 AND attempt = ?2 AND target_kind = 'tool' AND state = 'settled' AND output IS NOT NULL")?;
    digests.extend(stmt.query_map(params![job, attempt], |r| r.get::<_, String>(0))?.collect::<rusqlite::Result<Vec<_>>>()?);
    let node: Option<String> = c.query_row("SELECT node FROM attempt WHERE job_id = ?1 AND attempt = ?2", params![job, attempt], |r| r.get(0)).optional()?;
    let mut out = Labels::public();
    if let Some(n) = node {
        let created: Option<String> = c
            .query_row(
                "SELECT body FROM log WHERE job_id = ?1 AND kind = 'created' AND json_extract(body, '$.node') = ?2 ORDER BY seq LIMIT 1",
                params![job, n],
                |r| r.get(0),
            )
            .optional()?;
        if let Some(l) = created.and_then(|b| serde_json::from_str::<Value>(&b).ok()).and_then(|b| Labels::parse(&b["labels"])) {
            out = out.join(&l);
        }
    }
    for d in digests {
        if let Some(l) = labels_of(c, &d)? {
            out = out.join(&l);
        }
    }
    Ok(out)
}

/// A record's written text, `{name: value}`, as drome's readers see it in place: what its `text`
/// resolves to, or the fields still inline in a body that holds no `text`. An erased text gives
/// nothing.
pub fn written(kind: &str, body: &Value) -> Map<String, Value> {
    let mut out = Map::new();
    for name in fields(kind) {
        let v = if *name == JUDGE_REASON { &body["judge"]["reason"] } else { &body[*name] };
        if !v.is_null() {
            out.insert(name.to_string(), v.clone());
        }
    }
    out
}

/// Whether drome's reader found `body`'s text erased.
pub fn is_erased(body: &Value) -> bool {
    body.get(ERASED).is_some_and(|e| e.is_object())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn take_and_restore_are_inverse_for_every_kind() {
        let cases = [
            ("question", json!({"question": "q", "needed": "n", "why": "w", "options": ["a"], "labels": {}})),
            ("answer", json!({"question": "q", "answer": "allow", "note": "x", "digest": "d"})),
            ("attempt-ended", json!({"attempt": "a", "outcome": "failed", "reason": "r"})),
            ("closing", json!({"call": "c", "outcome": "denied", "reason": "r"})),
            ("node", json!({"node": "n", "state": "failed", "reason": "r"})),
            ("failed", json!({"node": "n", "class": null, "reason": "r"})),
            ("acceptance", json!({"result": "r", "judge": {"outcome": "accept", "reason": "fine"}, "answer": "accept"})),
        ];
        for (kind, before) in cases {
            let mut body = before.clone();
            let taken = take(kind, &mut body).unwrap_or_else(|| panic!("{kind} holds text"));
            assert!(written(kind, &body).is_empty(), "{kind} still holds {body}");
            restore(kind, &mut body, &Value::Object(taken));
            assert_eq!(body, before, "{kind}");
        }
    }

    #[test]
    fn an_acceptance_keeps_its_judges_outcome_and_a_body_with_none_has_no_text() {
        let mut a = json!({"judge": {"outcome": "reject", "reason": "too short"}});
        let taken = take("acceptance", &mut a).unwrap();
        assert_eq!(a, json!({"judge": {"outcome": "reject"}}));
        assert_eq!(Value::Object(taken), json!({"judgeReason": "too short"}));
        let mut n = json!({"node": "n", "state": "running", "outcome": null});
        assert!(take("node", &mut n).is_none());
        let mut s = json!({"node": "n", "artifact": "a", "by": "b"});
        assert!(take("supersession", &mut s).is_none());
    }

    /// A job `j1` whose attempt of `n1` has read data private to p-4711, and has asked a question
    /// whose text holds `why`. Returns the question's id.
    fn asked(d: &crate::Drome, why: &str) -> String {
        use crate::records::{Admitted, AttemptStarted, Kind, NodeState, Question, Read};
        let admitted: Admitted = serde_json::from_value(json!({
            "declaration": "a".repeat(64), "name": "j", "version": 1,
            "nodes": [{"name": "n1", "kind": "derivation", "model": null, "tools": []}],
        }))
        .unwrap();
        let started: AttemptStarted = serde_json::from_value(json!({
            "attempt": "j1-n1-1", "node": "n1", "replaces": null, "model": null, "isolation": "full",
            "identity": {"job": "j1", "jobVersion": 1, "node": "n1", "attempt": "j1-n1-1", "policyVersion": "base@1"},
        }))
        .unwrap();
        let private = d.store.put(b"what p-4711 told us").unwrap();
        crate::labels::record(&d.db, &private, &Labels::parse(&json!({"confidentiality": {"level": "private", "principal": ["p-4711"]}, "use": [], "integrity": "trusted"})).unwrap()).unwrap();
        let q: Question = serde_json::from_value(json!({
            "question": "j1-n1-1-q", "node": "n1", "addressedTo": "person", "raisedBy": "underspecified",
            "needed": "a choice", "why": why, "options": ["left", "right"], "waiting": ["n1"], "route": ["person"],
            "deadline": null, "onExpiry": null, "names": null, "attempt": "j1-n1-1",
        }))
        .unwrap();
        let recs = [
            admitted.record(),
            NodeState::new("n1", "running", None).record(),
            started.record(),
            Read::of("j1-n1-1", &private, "input").record(),
            NodeState::new("n1", "blocked", None).record(),
            q.record(),
        ];
        d.db.append("j1", "", &recs).unwrap();
        q.question
    }

    #[test]
    fn written_text_leaves_the_body_and_carries_its_writers_labels() {
        let dir = tempfile::tempdir().unwrap();
        let rt = tokio::runtime::Runtime::new().unwrap();
        let _rt = rt.enter();
        let d = crate::testing::drome(dir.path());
        let q = asked(&d, "MARKER-why");
        let raw = d.db.records("j1", 0).unwrap();
        assert!(raw.iter().all(|r| !r.body.contains("MARKER")), "a body holds the text: {raw:?}");
        let (_, _, body) = d.db.records_where("j1", "question", "question", &q).unwrap().remove(0);
        assert_eq!((body["why"].as_str(), body["options"].clone()), (Some("MARKER-why"), json!(["left", "right"])));
        let digest = body[TEXT].as_str().unwrap();
        let stored: Value = serde_json::from_slice(&d.store.get(digest).unwrap().unwrap()).unwrap();
        assert_eq!(stored["why"], "MARKER-why");
        let labels = crate::labels::of(&d.db, digest).unwrap().unwrap();
        assert!(crate::erasure::private_to(&labels, "p-4711"), "the text is labelled {labels:?}");
    }

    /// OQ-22: an open question whose text an erasure takes expires at once, naming the erasure,
    /// with the action its deadline would take — here `fail`, which fails its node; and reads as
    /// the erasure from then on.
    #[test]
    fn an_open_question_whose_text_is_erased_expires_at_once() {
        let dir = tempfile::tempdir().unwrap();
        let rt = tokio::runtime::Runtime::new().unwrap();
        let _rt = rt.enter();
        let d = crate::testing::drome(dir.path());
        let q = asked(&d, "MARKER-why");
        let e = crate::erasure::erase(&d, "p-4711", crate::testing::OWNER).unwrap();
        rt.block_on(crate::questions::expire_erased(&d));
        let expired = d.db.records_of("j1", "expired").unwrap();
        assert_eq!(expired.len(), 1, "{expired:?}");
        assert_eq!(expired[0].2, json!({"question": q, "action": "fail", "erasure": e.id}));
        let failed: Vec<Value> = d.db.bodies("j1", "node").unwrap().into_iter().filter(|b| b["state"] == "failed").collect();
        assert_eq!(failed.len(), 1, "{failed:?}");
        let row = d.db.question("j1", &q).unwrap().unwrap();
        assert!(!row.open);
        let view = crate::questions::view(&d, "j1", &row).unwrap();
        assert!(view["why"].is_null() && view["options"].is_null() && view["needed"].is_null(), "{view}");
        assert_eq!(view[ERASED]["erasure"], json!(e.id));
        // A second pass finds nothing open, and expires nothing again.
        rt.block_on(crate::questions::expire_erased(&d));
        assert_eq!(d.db.records_of("j1", "expired").unwrap().len(), 1);
    }

    /// FS-509: a catalogue entry given as `{}` carries its call's labels: an attempt's call, what the
    /// attempt had read; a notification's, its question's; one given labels keeps them.
    #[test]
    fn a_catalogue_entry_carries_its_calls_labels() {
        use crate::records::{Catalogue, Kind, Settlement};
        let dir = tempfile::tempdir().unwrap();
        let rt = tokio::runtime::Runtime::new().unwrap();
        let _rt = rt.enter();
        let d = crate::testing::drome(dir.path());
        let q = asked(&d, "why");
        let out = d.store.put(b"out").unwrap();
        let entry = |call: &str, intent: Value, labels: Value| {
            let recs = [
                crate::records::Record { kind: "intent", body: intent },
                Catalogue { call: call.into(), reference: "r".into(), digest: "a".repeat(64), host: "h".into(), labels }.record(),
                Settlement::of(call, out.clone()).record(),
            ];
            d.db.append("j1", "", &recs).unwrap();
            let c = d.db.records_where("j1", "catalogue", "call", call).unwrap().remove(0).2;
            Labels::parse(&c["labels"])
        };
        let target = json!({"kind": "model", "name": "tm", "version": 1});
        let made = entry("j1-n1-1-c1", json!({"call": "j1-n1-1-c1", "attempt": "j1-n1-1", "target": target, "secret": null, "arguments": "a".repeat(64)}), json!({}));
        assert!(made.as_ref().is_some_and(|l| crate::erasure::private_to(l, "p-4711")), "{made:?}");
        let tool = json!({"kind": "tool", "name": "notify", "version": 1});
        let notified = entry(
            "n-1",
            json!({"call": "n-1", "by": "drome", "node": "n1", "question": q, "target": tool, "class": "acts", "secret": null, "arguments": "a".repeat(64)}),
            json!({}),
        );
        assert!(notified.as_ref().is_some_and(|l| crate::erasure::private_to(l, "p-4711")), "{notified:?}");
        let given = entry("j1-n1-1-c3", json!({"call": "j1-n1-1-c3", "attempt": "j1-n1-1", "target": target, "secret": null, "arguments": "a".repeat(64)}), Labels::public().to_json());
        assert_eq!(given, Some(Labels::public()));
    }

    /// FS-509, corrected in fixes-8: the call's own result, settled in the append that holds its
    /// entry, counts as read, so that a request answered by an outside model carries
    /// `outside-provenance` though the attempt had read nothing that does.
    #[test]
    fn a_catalogue_entry_counts_its_calls_own_result() {
        use crate::records::{Catalogue, Kind, Settlement};
        let dir = tempfile::tempdir().unwrap();
        let rt = tokio::runtime::Runtime::new().unwrap();
        let _rt = rt.enter();
        let d = crate::testing::drome(dir.path());
        asked(&d, "why");
        let out = d.store.put(b"the outside model's answer").unwrap();
        let mut outside = Labels::public();
        outside.uses.insert(crate::exports::OUTSIDE.to_string());
        crate::labels::record(&d.db, &out, &outside).unwrap();
        let call = "j1-n1-1-c1";
        let target = json!({"kind": "model", "name": "mo", "version": 1});
        let recs = [
            crate::records::Record { kind: "intent", body: json!({"call": call, "attempt": "j1-n1-1", "target": target, "secret": null, "arguments": "a".repeat(64)}) },
            Catalogue { call: call.into(), reference: "r".into(), digest: "a".repeat(64), host: "h".into(), labels: json!({}) }.record(),
            Settlement::of(call, out.clone()).record(),
        ];
        d.db.append("j1", "", &recs).unwrap();
        let c = d.db.records_where("j1", "catalogue", "call", call).unwrap().remove(0).2;
        let l = Labels::parse(&c["labels"]).unwrap();
        assert!(l.uses.contains(crate::exports::OUTSIDE), "{l:?}");
        // What the attempt had read still counts beside it.
        assert!(crate::erasure::private_to(&l, "p-4711"), "{l:?}");
    }

    #[test]
    fn the_object_is_the_records_own() {
        let mut f = Map::new();
        f.insert("answer".into(), json!("allow"));
        assert_ne!(crate::canon::to_string(&object("j1", 7, f.clone())), crate::canon::to_string(&object("j2", 7, f)));
    }
}
