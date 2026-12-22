// SPDX-License-Identifier: Apache-2.0

//! Requests to the session or the owner (ARCHITECTURE.md, "drome's API, from area 4.8";
//! FUNCTIONAL-SPECS.md, 4.8, FS-518 to FS-530).
//!
//! - **A request is raised by the node's own call** of `drome_end` with the class `request`, `to`
//!   the session or the owner, and an optional `expects`, a JSON Schema the response must meet
//!   (`check`). It ends the attempt `blocked` with no failure class and raises one question,
//!   `<attempt>-q`, `raisedBy` `request` (`question`): a request is not a failure, so no retry,
//!   escalation or failure count sees it, and the attempt its response starts runs on the
//!   requesting attempt's model (FS-519).
//! - **Its route is its `to`'s** (FS-520, FS-521): `session`, then `owner` once the policy's
//!   `questions.agentSeconds` have run on the durable clock; or `owner` alone. No resolver and no
//!   scheduling agent is offered it. A request at its node's block limit is offered to the owner
//!   alone, whatever its `to` (FS-117).
//! - **A response meets its request's form** (FS-525): `validate` checks it against `expects`.
//! - **Who responded** is read back for the report and the receipt (FS-527): `responded_by`, and
//!   `on_lineage` for the requests a result's lineage read.
use std::collections::HashSet;

use serde_json::{Value, json};

use crate::Drome;
use crate::records::*;
use crate::runner::Attempt;

/// The class of `drome_end` that raises a request, and the question's `raisedBy`.
pub const REQUEST: &str = "request";
/// How the attempt a session's response starts reads it: a `read` that counts as what the attempt
/// has read, so its output takes the response's `untrusted` (FS-526). A person's answer is read as
/// `answer`, which does not count.
pub const READ_AS: &str = "response";
/// Whom a request is to, and the steps of its route: the session, the owner calling through drome's
/// MCP server, and the owner.
pub const SESSION: &str = "session";
pub const OWNER: &str = "owner";

/// The policy that trusts the session's responses to `job`'s requests now, as `{"policy",
/// "version"}`: the job's policy, its project's or the owner's declaring `sessionResponses:
/// trusted`, none of them declaring `untrusted`, the stricter (4.10, FS-705, FS-706). None when the
/// response is read `untrusted`, as FS-526 says.
pub fn trusted_by(d: &Drome, job: &str) -> Result<Option<Value>, String> {
    let j = d.db.job(job).map_err(|e| e.to_string())?.ok_or_else(|| format!("no job {job}"))?;
    let policy = crate::runner::policy_now(d, job, &j.policy)?;
    let mut layers: Vec<(Option<String>, Value)> = vec![(Some(policy.version.clone()), policy.spec.clone())];
    if let Some(p) = &policy.project {
        layers.push((Some(p.clone()), crate::runner::policy(d, p)?.spec));
    }
    if let Some((name, spec)) = crate::projects::owner_layer(&d.db)? {
        layers.push((Some(name), spec));
    }
    if layers.iter().any(|(_, s)| s["sessionResponses"] == "untrusted") {
        return Ok(None);
    }
    Ok(layers.into_iter().find(|(_, s)| s["sessionResponses"] == "trusted").and_then(|(r, _)| r).map(|r| {
        let (name, version) = r.rsplit_once('@').map(|(n, v)| (n.to_string(), v.parse::<u64>().ok())).unwrap_or((r.clone(), None));
        json!({"policy": name, "version": version})
    }))
}

/// Whether a node may ask with the class `request`: unless it declares `requests: none` (FS-704).
pub fn may_ask(decl: &Value) -> bool {
    decl["requests"] != "none"
}

/// What a call of `drome_end` with the class `request` asks.
#[derive(Clone, Debug, PartialEq)]
pub struct Asked {
    pub to: &'static str,
    /// The JSON Schema the response must meet, when the call gives one.
    pub expects: Option<Value>,
}

/// Checks what a call of `drome_end` with the class `class`, one a task may give, carries beside
/// it: with `request`, a `to` that is `session` or `owner` and an `expects` that compiles as a
/// JSON Schema; with any other class, neither. Err names the field the call is answered
/// `bad-arguments` for (FS-518). `null` is taken as left out.
pub fn check(class: &str, arguments: &Value) -> Result<Option<Asked>, &'static str> {
    let to = arguments.get("to").filter(|v| !v.is_null());
    let expects = arguments.get("expects").filter(|v| !v.is_null());
    if class != REQUEST {
        return match (to, expects) {
            (Some(_), _) => Err("to"),
            (_, Some(_)) => Err("expects"),
            _ => Ok(None),
        };
    }
    let to = match to.and_then(Value::as_str) {
        Some(SESSION) => SESSION,
        Some(OWNER) => OWNER,
        _ => return Err("to"),
    };
    if expects.is_some_and(|e| !compiles(e)) {
        return Err("expects");
    }
    Ok(Some(Asked { to, expects: expects.cloned() }))
}

/// Whether `schema` is a JSON Schema drome can check a response against: an object or a boolean
/// that compiles (draft 2020-12, as SCHEMA.yaml's).
pub fn compiles(schema: &Value) -> bool {
    (schema.is_object() || schema.is_boolean()) && jsonschema::validator_for(schema).is_ok()
}

/// Whom a request is offered to first: its `to`, or the owner once its node has blocked
/// `blockLimit` times, counting this request (FS-117, FS-519).
pub fn first_to(to: &'static str, blocks_before: u64, limits: &crate::recovery::Limits) -> &'static str {
    if crate::recovery::addressee(to, blocks_before, limits) == crate::questions::PERSON { OWNER } else { to }
}

/// The route of a request offered first to `first`.
pub fn route(first: &str) -> Vec<String> {
    if first == SESSION { vec![SESSION.into(), OWNER.into()] } else { vec![OWNER.into()] }
}

/// What raising a request appends, and the notification to make once it is appended.
pub struct Raised {
    pub question: String,
    /// The question's record, then the records that offer it to the first step of its route.
    pub records: Vec<Record>,
    pub notify: Option<crate::questions::Notify>,
}

/// The question a request raises, as its record: `<attempt>-q`, `raisedBy` `request`, its `to` and
/// its `expects` (null when the call gave none), `needed` the call's reason and `options` its
/// options; its route fixed here, its deadline and labels as any question's (`questions::finish`).
/// It is offered to its route's first step in the same append, when it is raised (FS-519, FS-521).
pub fn question(d: &Drome, a: &Attempt, asked: &Asked, reason: &str, options: Vec<String>) -> Result<Raised, String> {
    let blocks = crate::complaint::blocks(d, &a.job, &a.node)?;
    let first = first_to(asked.to, blocks, &a.limits);
    let id = format!("{}-q", a.id);
    let mut q = Question {
        question: id.clone(),
        node: a.node.clone(),
        addressed_to: first.into(),
        raised_by: REQUEST.into(),
        needed: reason.into(),
        why: format!("{} asks the {}", a.node, asked.to),
        options,
        waiting: vec![a.node.clone()],
        route: route(first),
        deadline: None,
        on_expiry: None,
        default: None,
        names: None,
        attempt: Some(a.id.clone()),
        from: None,
        labels: None,
        text: None,
    };
    crate::questions::finish(d, &a.job, &mut q);
    let mut rec = q.record();
    rec.body["to"] = json!(asked.to);
    rec.body["expects"] = asked.expects.clone().unwrap_or(Value::Null);
    let (offer, notify) = crate::questions::first_offer(d, &a.job, &q, &rec.body)?;
    let mut records = vec![rec];
    records.extend(offer);
    Ok(Raised { question: id, records, notify })
}

/// Whether a question's record is a request's.
pub fn is_request(record: &Value) -> bool {
    record["raisedBy"] == REQUEST
}

/// Why `response` does not meet `expects`, if it does not: it must parse as JSON, a string being
/// read as JSON text, and validate (FS-525).
pub fn validate(expects: &Value, response: &Value) -> Result<(), String> {
    let doc = match response {
        Value::String(text) => serde_json::from_str::<Value>(text).map_err(|e| format!("the response is not JSON: {e}"))?,
        other => other.clone(),
    };
    let validator = jsonschema::validator_for(expects).map_err(|e| format!("the request's expects does not compile: {e}"))?;
    let errors: Vec<String> = validator
        .iter_errors(&doc)
        .map(|e| {
            let at = e.instance_path.to_string();
            format!("{}: {e}", if at.is_empty() { "/" } else { &at })
        })
        .collect();
    if errors.is_empty() { Ok(()) } else { Err(errors.join("; ")) }
}

/// Who answered a question, as the report and the receipt give it (FS-527): `{"as", "surface"}`,
/// `as` `session`, `owner` for a person's response to a request, and otherwise the answer's kind,
/// `person`, `resolver` or `scheduler`; null when no answer is recorded.
pub fn responded_by(question: &Value, answer: Option<&Value>) -> Value {
    let Some(a) = answer else { return Value::Null };
    let kind = a["by"]["kind"].as_str().unwrap_or_default();
    let as_ = if kind == crate::questions::PERSON && is_request(question) { OWNER } else { kind };
    json!({"as": as_, "surface": a["surface"]})
}

/// The requests whose response an attempt of `attempts` read, in the order raised: `{"node",
/// "question", "to", "respondedBy"}` (FS-527). An attempt reads the response to the question the
/// attempt it follows ended on, when an answer started it.
pub fn on_lineage(d: &Drome, job: &str, attempts: &HashSet<String>) -> Result<Vec<Value>, String> {
    let err = |e: rusqlite::Error| e.to_string();
    let mut read_after: HashSet<String> = HashSet::new();
    for (_, _, b) in d.db.records_of(job, AttemptStarted::KIND).map_err(err)? {
        let Ok(s) = serde_json::from_value::<AttemptStarted>(b) else { continue };
        if !attempts.contains(&s.attempt) {
            continue;
        }
        if let Some(r) = s.recovery.filter(|r| r.kind == "answer") {
            read_after.insert(r.after);
        }
    }
    let answers = d.db.records_of(job, Answer::KIND).map_err(err)?;
    let mut out = Vec::new();
    for (_, _, q) in d.db.records_of(job, Question::KIND).map_err(err)? {
        if !is_request(&q) || !q["attempt"].as_str().is_some_and(|a| read_after.contains(a)) {
            continue;
        }
        let answer = answers.iter().map(|(_, _, a)| a).find(|a| a["question"] == q["question"]);
        let Some(answer) = answer else { continue };
        out.push(json!({"node": q["node"], "question": q["question"], "to": q["to"], "respondedBy": responded_by(&q, Some(answer))}));
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::recovery::Limits;

    #[test]
    fn end_carries_to_and_expects_only_with_request() {
        let schema = json!({"type": "object", "required": ["path"]});
        let asked = check(REQUEST, &json!({"to": "session", "expects": schema})).unwrap().unwrap();
        assert_eq!(asked, Asked { to: SESSION, expects: Some(schema.clone()) });
        assert_eq!(check(REQUEST, &json!({"to": "owner"})).unwrap().unwrap().expects, None);
        assert_eq!(check(REQUEST, &json!({})), Err("to"));
        assert_eq!(check(REQUEST, &json!({"to": "nobody"})), Err("to"));
        assert_eq!(check(REQUEST, &json!({"to": "owner", "expects": "not a schema"})), Err("expects"));
        assert_eq!(check(REQUEST, &json!({"to": "owner", "expects": {"type": 12}})), Err("expects"));
        assert_eq!(check("capability", &json!({"to": "owner"})), Err("to"));
        assert_eq!(check("transient", &json!({"expects": schema})), Err("expects"));
        assert_eq!(check("underspecified", &json!({"to": null})), Ok(None));
    }

    #[test]
    fn a_request_at_the_block_limit_goes_to_the_owner() {
        let limits = Limits::of(&json!({}), &json!({"blockLimit": 3}), vec![]);
        assert_eq!(first_to(SESSION, 0, &limits), SESSION);
        assert_eq!(first_to(SESSION, 1, &limits), SESSION);
        assert_eq!(first_to(SESSION, 2, &limits), OWNER);
        assert_eq!(first_to(OWNER, 0, &limits), OWNER);
        assert_eq!(route(SESSION), vec!["session", "owner"]);
        assert_eq!(route(OWNER), vec!["owner"]);
    }

    #[test]
    fn a_response_meets_its_form() {
        let schema = json!({"type": "object", "required": ["path"]});
        assert!(validate(&schema, &json!("not json")).unwrap_err().contains("not JSON"));
        assert!(validate(&schema, &json!(r#"{"file": "a"}"#)).is_err());
        assert!(validate(&schema, &json!(r#"{"path": "src/main.rs"}"#)).is_ok());
        assert!(validate(&schema, &json!({"path": "x"})).is_ok());
    }

    #[test]
    fn who_responded_names_the_owner_for_a_request() {
        let request = json!({"raisedBy": "request"});
        let other = json!({"raisedBy": "underspecified"});
        let person = json!({"by": {"kind": "person", "identity": "u"}, "surface": "cli"});
        let session = json!({"by": {"kind": "session", "identity": "u"}, "surface": "mcp"});
        assert_eq!(responded_by(&request, Some(&person)), json!({"as": "owner", "surface": "cli"}));
        assert_eq!(responded_by(&other, Some(&person)), json!({"as": "person", "surface": "cli"}));
        assert_eq!(responded_by(&request, Some(&session)), json!({"as": "session", "surface": "mcp"}));
        assert_eq!(responded_by(&request, None), Value::Null);
    }
}
