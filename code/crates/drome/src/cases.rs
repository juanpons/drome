// SPDX-License-Identifier: Apache-2.0

//! Checks that judge many cases (ARCHITECTURE.md, "drome's API, from area 7.9"; FUNCTIONAL-SPECS.md,
//! 7.9, FS-710 to FS-716).
//!
//! - **A Check's cases** are the current items of the `evaluation-only` Dataset its `cases` names,
//!   read in its unit with `drome-input` through a socket of the unit's own, which serves those
//!   items alone (`serve`). The unit's `/run/drome/` is writable, the output read-only in it.
//! - **Its program reports a result per case** in `/run/drome/results.jsonl`; with a `judge`, it
//!   writes each case's answer to `/run/drome/answers.jsonl` instead, and drome has the judge judge
//!   each: a Model, one request per case through the gateway on the Check's behalf, placed by the
//!   labels of the case and the answer (`by_model`); or a person, every case in one question
//!   (`ask`), the comparison's two versions side by side.
//! - **Each case's result** is a `check` record of its own, naming the case and who judged it; the
//!   Check's own result is `pass` when every case passes, `fail` when any fails, else `undecided`.
use std::collections::{BTreeMap, HashMap};
use std::path::Path;
use std::sync::{Arc, Mutex};

use axum::Router;
use axum::extract::{Path as UrlPath, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::routing::get;
use serde_json::{Value, json};

use crate::Drome;
use crate::db::QuestionRow;
use crate::records::*;
use crate::runner::{Attempt, Resolved};

/// The question a Check judged by a person raises, its `raisedBy` (FS-715).
pub const RAISED_BY: &str = "check";
/// The files of a Check's unit, under /run/drome.
pub const RESULTS: &str = "results.jsonl";
pub const ANSWERS: &str = "answers.jsonl";
/// What a judge Model's request begins with (FS-714).
pub const JUDGE_LINE: &str = "drome: judge";
/// The results a case may have.
pub const RESULTS_ALLOWED: [&str; 3] = ["pass", "fail", "undecided"];

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// Whether a Check declares `cases`.
pub fn declares(spec: &Value) -> bool {
    spec["cases"].as_str().is_some_and(|s| !s.is_empty())
}

/// Who judges a Check's cases (FS-713).
#[derive(Clone, Debug, PartialEq)]
pub enum Judge {
    Program,
    Model(String),
    Person(String),
}

pub fn judge_of(spec: &Value) -> Judge {
    match (spec["judge"]["model"].as_str(), spec["judge"]["person"].as_str()) {
        (Some(m), _) => Judge::Model(m.to_string()),
        (None, Some(p)) => Judge::Person(p.to_string()),
        _ => Judge::Program,
    }
}

/// What refuses a Check's registration for its cases: a Dataset not labelled `evaluation-only`
/// (FS-711).
pub fn registration_reason(db: &crate::db::Db, m: &Value) -> Option<String> {
    let ds = m["spec"]["cases"].as_str()?;
    match crate::labels::dataset(db, ds) {
        Ok((_, l)) if l.uses.contains(crate::labels::EVALUATION_ONLY) => None,
        Ok(_) => Some(format!(
            "/spec/cases: cases-not-evaluation-only: the Dataset {ds} is not labelled {}, so its items could be trained on",
            crate::labels::EVALUATION_ONLY
        )),
        Err(e) => Some(format!("/spec/cases: {e}")),
    }
}

/// The cases a Check judges now: its Dataset's current items, at its version now (FS-691, FS-710).
pub fn items(d: &Drome, spec: &Value) -> Result<Vec<ReadyInput>, String> {
    let ds = spec["cases"].as_str().ok_or("the Check declares no cases")?;
    // The Check names its cases by name alone: the Dataset a reader that names no project finds.
    let project = d.db.project_holding("Dataset", ds, None).map_err(|e| e.to_string())?.unwrap_or_else(|| crate::db::DEFAULT.into());
    Ok(crate::runner::current_items(crate::runner::dataset_inputs(d, &project, ds, None)?))
}

// --- the unit's socket

#[derive(Clone)]
struct Served {
    d: Arc<Drome>,
    token: String,
    cases: Arc<Vec<ReadyInput>>,
}

/// Serves the cases to `drome-input` in a Check's unit, through `dir`'s socket and token, until the
/// returned task is aborted.
pub fn serve(d: &Arc<Drome>, dir: &Path, cases: Vec<ReadyInput>) -> Result<tokio::task::JoinHandle<()>, String> {
    use std::os::unix::fs::PermissionsExt;
    let token = hex::encode(rand::random::<[u8; 32]>());
    let token_path = dir.join(crate::units::TOKEN);
    std::fs::write(&token_path, &token).map_err(err)?;
    std::fs::set_permissions(&token_path, std::fs::Permissions::from_mode(0o644)).map_err(err)?;
    let listener = crate::unit_api::bind(&dir.join(crate::units::SOCKET)).map_err(err)?;
    let app = Router::new()
        .route("/v1/attempt", get(listed))
        .route("/v1/artifacts/{digest}", get(read))
        .with_state(Served { d: d.clone(), token, cases: Arc::new(cases) });
    Ok(tokio::spawn(async move {
        let _ = axum::serve(listener, app).await;
    }))
}

fn allowed(s: &Served, headers: &HeaderMap) -> bool {
    headers.get("Authorization").and_then(|v| v.to_str().ok()).and_then(|v| v.strip_prefix("Bearer ")) == Some(s.token.as_str())
}

async fn listed(State(s): State<Served>, headers: HeaderMap) -> Response {
    if !allowed(&s, &headers) {
        return (StatusCode::UNAUTHORIZED, "no Check's unit has this token").into_response();
    }
    let inputs: Vec<Value> = s
        .cases
        .iter()
        .map(|i| {
            json!({"from": i.from, "reference": i.artifact, "digest": i.artifact, "dataset": i.dataset, "artifact": i.artifact,
                   "item": i.item, "path": i.path, "supersedes": i.supersedes})
        })
        .collect();
    axum::Json(json!({"inputs": inputs})).into_response()
}

async fn read(State(s): State<Served>, headers: HeaderMap, UrlPath(digest): UrlPath<String>) -> Response {
    if !allowed(&s, &headers) {
        return (StatusCode::UNAUTHORIZED, "no Check's unit has this token").into_response();
    }
    if !s.cases.iter().any(|i| i.artifact == digest) {
        return (StatusCode::NOT_FOUND, format!("{digest} is not a case of this Check")).into_response();
    }
    match s.d.store.body(&digest).await {
        Ok(Some((body, size))) => crate::api::streamed(body, size),
        _ => (StatusCode::NOT_FOUND, format!("{digest} is not in the store")).into_response(),
    }
}

// --- what the unit wrote

/// One case's result, as recorded.
#[derive(Clone, Debug, PartialEq)]
pub struct CaseResult {
    pub case: u64,
    pub result: String,
    pub why: String,
    pub judged_by: Value,
    /// In a comparison, the version it is of (FS-715).
    pub version: Option<u64>,
}

/// What a Check with cases came to: a result per case, or an error naming why.
#[derive(Clone, Debug, PartialEq)]
pub enum Outcome {
    Cases(Vec<CaseResult>),
    Error(String),
    /// The answers its program wrote, for a person to judge (FS-715): by case.
    Answers(BTreeMap<u64, String>),
}

impl Outcome {
    /// The Check's own result (FS-83, as amended by 7.9).
    pub fn result(&self) -> &'static str {
        match self {
            Outcome::Error(_) => "error",
            Outcome::Answers(_) => "undecided",
            Outcome::Cases(c) if c.iter().any(|r| r.result == "error") => "error",
            Outcome::Cases(c) if c.iter().all(|r| r.result == "pass") => "pass",
            Outcome::Cases(c) if c.iter().any(|r| r.result == "fail") => "fail",
            Outcome::Cases(_) => "undecided",
        }
    }

    /// What it reports, as the result's detail.
    pub fn report(&self) -> Vec<u8> {
        let v = match self {
            Outcome::Error(why) => json!({"result": "error", "why": why}),
            Outcome::Answers(a) => json!({"result": "undecided", "answers": a}),
            Outcome::Cases(c) => json!({"result": self.result(), "cases": c.iter().map(|r| json!({"case": r.case, "result": r.result, "why": r.why})).collect::<Vec<_>>()}),
        };
        crate::canon::to_vec(&v)
    }
}

/// The lines of a JSONL file the unit wrote, None when it wrote none; Err for a line that is not
/// a JSON object.
fn lines(dir: &Path, file: &str) -> Result<Option<Vec<Value>>, String> {
    let Ok(text) = std::fs::read_to_string(dir.join(file)) else { return Ok(None) };
    let mut out = Vec::new();
    for (i, l) in text.lines().enumerate().filter(|(_, l)| !l.trim().is_empty()) {
        let v: Value = serde_json::from_str(l).map_err(|e| format!("line {} of {file} is not JSON: {e}", i + 1))?;
        if !v.is_object() {
            return Err(format!("line {} of {file} is not a JSON object", i + 1));
        }
        out.push(v);
    }
    Ok(Some(out))
}

/// One line per case, each naming a case there is, once: Err naming the first case missing, the
/// first unknown, or the first given twice (FS-710).
pub(crate) fn per_case(found: &[Value], numbers: &[u64], file: &str) -> Result<BTreeMap<u64, Value>, String> {
    let mut out = BTreeMap::new();
    for v in found {
        let Some(k) = v["case"].as_u64() else { return Err(format!("a line of {file} names no case: {v}")) };
        if !numbers.contains(&k) {
            return Err(format!("{file} names case {k}, which is unknown: the cases are {numbers:?}"));
        }
        if out.insert(k, v.clone()).is_some() {
            return Err(format!("{file} gives case {k} twice"));
        }
    }
    if let Some(k) = numbers.iter().find(|k| !out.contains_key(k)) {
        return Err(format!("{file} gives no line for case {k}, which is missing"));
    }
    Ok(out)
}

/// What the unit of a Check with cases wrote, read once it exited with `status`: with no judge,
/// its results; with one, its answers, and no results (FS-710, FS-713).
pub fn read_unit(spec: &Value, dir: &Path, cases: &[ReadyInput], status: u32) -> Outcome {
    if status > 2 {
        return Outcome::Error(format!("the Check's unit exited with status {status}"));
    }
    let numbers: Vec<u64> = cases.iter().filter_map(|c| c.item).collect();
    let results = match lines(dir, RESULTS) {
        Ok(r) => r,
        Err(e) => return Outcome::Error(e),
    };
    match judge_of(spec) {
        Judge::Program => {
            let found = results.unwrap_or_default();
            match per_case(&found, &numbers, RESULTS) {
                Err(e) => Outcome::Error(e),
                Ok(by) => Outcome::Cases(
                    by.into_iter()
                        .map(|(k, v)| {
                            let r = v["result"].as_str().filter(|r| RESULTS_ALLOWED.contains(r)).unwrap_or("undecided");
                            CaseResult { case: k, result: r.into(), why: v["why"].as_str().unwrap_or_default().into(), judged_by: json!("program"), version: None }
                        })
                        .collect(),
                ),
            }
        }
        _ => {
            if results.is_some() {
                return Outcome::Error(format!("the Check has a judge, so its program may not write the results, {RESULTS}: it writes {ANSWERS}"));
            }
            let found = match lines(dir, ANSWERS) {
                Ok(a) => a.unwrap_or_default(),
                Err(e) => return Outcome::Error(e),
            };
            match per_case(&found, &numbers, ANSWERS) {
                Err(e) => Outcome::Error(e),
                Ok(by) => Outcome::Answers(
                    by.into_iter().map(|(k, v)| (k, v["answer"].as_str().map(str::to_string).unwrap_or_else(|| crate::canon::to_string(&v["answer"])))).collect(),
                ),
            }
        }
    }
}

// --- what a run came to, until its result is recorded

static OUTCOMES: Mutex<Option<HashMap<String, Outcome>>> = Mutex::new(None);

pub fn keep(unit: &str, o: Outcome) {
    OUTCOMES.lock().unwrap().get_or_insert_with(HashMap::new).insert(unit.to_string(), o);
}

pub fn take(unit: &str) -> Option<Outcome> {
    OUTCOMES.lock().unwrap().as_mut().and_then(|m| m.remove(unit))
}

/// The `check` records of a Check with cases, one per case, beside its own: each naming the case,
/// its result, why and who judged it (FS-710).
pub fn records(base: &Check, outcome: &Outcome, cases: &[ReadyInput]) -> Vec<Record> {
    match outcome {
        Outcome::Cases(c) => c
            .iter()
            .map(|r| {
                let mut rec = Check { result: r.result.clone(), ..base.clone() }.record();
                rec.body["case"] = json!(r.case);
                rec.body["why"] = json!(r.why);
                rec.body["judgedBy"] = r.judged_by.clone();
                if let Some(item) = cases.iter().find(|i| i.item == Some(r.case)) {
                    rec.body["caseDigest"] = json!(item.artifact);
                }
                if let Some(v) = r.version {
                    rec.body["caseVersion"] = json!(v);
                }
                rec
            })
            .collect(),
        Outcome::Error(why) => {
            let mut rec = Check { result: "error".into(), ..base.clone() }.record();
            rec.body["why"] = json!(why);
            vec![rec]
        }
        Outcome::Answers(_) => vec![Check { result: "undecided".into(), ..base.clone() }.record()],
    }
}

// --- a judge Model (FS-714)

/// How a judge request's purpose starts: `judge <check>@<version>`.
pub const JUDGE_PURPOSE: &str = "judge ";

/// How the case a judge request carries is recorded as read: not one of what counts as the
/// attempt's reads (`labels::READ_AS`).
pub const CASE_READ: &str = "case";

/// Whether a request of `purpose` is a Check's judge request, made on the Check's behalf.
pub fn judging(purpose: &str) -> bool {
    purpose.starts_with(JUDGE_PURPOSE)
}

/// How the answer a judge request carries is recorded as read, when a Tool gave it (12.1,
/// FS-949): as the case is, not one of what counts as the attempt's reads.
pub const ANSWER_READ: &str = "judged-answer";

/// Has the judge Model `model` judge each answer of `a`'s Check: one request per case through the
/// gateway, a call of `a`, unless placement keeps the case and the answer from it, which gives
/// the case `error`, `no-placement`, with no request sent. `source` is the labels of the Tool
/// that gave the answers, for a Check that calls one: each answer carries them, and the judge's
/// placement counts them (12.1, FS-949).
pub async fn by_model(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    check: &Resolved,
    model: &str,
    answers: &BTreeMap<u64, String>,
    cases: &[ReadyInput],
    source: Option<&crate::labels::Labels>,
) -> Outcome {
    let model = match crate::runner::resolve_for(d, &a.job, "Model", model) {
        Ok(m) => m,
        Err(e) => return Outcome::Error(format!("the judge {model}: {e}")),
    };
    let instructions = check.spec["judge"]["instructions"].as_str().unwrap_or_default();
    let attempt_labels = crate::labels::of_attempt(d, a, &[]).unwrap_or_else(|_| crate::labels::Labels::public());
    let mut out = Vec::new();
    for (k, answer) in answers {
        let Some(case) = cases.iter().find(|c| c.item == Some(*k)) else { continue };
        let case_labels = crate::labels::of(&d.db, &case.artifact).ok().flatten().unwrap_or_else(crate::labels::Labels::public);
        let mut labels = attempt_labels.join(&case_labels);
        if let Some(source) = source {
            labels = labels.join(source);
        }
        let judged_by = json!({"model": format!("{}@{}", model.name, model.version)});
        if !crate::placement::allowed(&a.policy.spec, &labels, &model.name) {
            out.push(CaseResult {
                case: *k,
                result: "error".into(),
                why: format!("no-placement: the policy does not place content labelled {} on {}", crate::canon::to_string(&labels.to_json()), model.name),
                judged_by,
                version: None,
            });
            continue;
        }
        let text = String::from_utf8(d.store.get(&case.artifact).ok().flatten().unwrap_or_default()).unwrap_or_default();
        let messages = vec![
            json!({"role": "system", "content": format!("{}\n\n{JUDGE_LINE} for the Check {}: {instructions}\nAnswer with a JSON object {{\"result\": \"pass\" | \"fail\" | \"undecided\", \"why\": <text>}}.", crate::context::model_line(&model.name), check.name)}),
            json!({"role": "user", "content": format!("The case:\n{text}\n\nThe answer:\n{answer}")}),
        ];
        let mut body = crate::context::request(model.asked(), messages);
        body["user"] = json!(a.id);
        body["response_format"] = json!({"type": "json_schema", "json_schema": {"name": "judgement", "schema": {
            "type": "object", "required": ["result", "why"],
            "properties": {"result": {"enum": RESULTS_ALLOWED}, "why": {"type": "string"}}}}});
        // The case is the Check's to read, not the judged attempt's: recorded `as` `case`, it
        // labels the request, never what the attempt publishes (FS-164).
        let mut reads = vec![(case.artifact.clone(), CASE_READ)];
        // A Tool's answer is stored with the Tool's labels, and read with the request (FS-949).
        if let Some(source) = source {
            match d.store.put(answer.as_bytes()).map_err(err).and_then(|digest| crate::labels::record(&d.db, &digest, source).map(|_| digest)) {
                Ok(digest) => reads.push((digest, ANSWER_READ)),
                Err(e) => {
                    out.push(CaseResult { case: *k, result: "error".into(), why: format!("the answer could not be stored with its Tool's labels: {e}"), judged_by, version: None });
                    continue;
                }
            }
        }
        let purpose = format!("{JUDGE_PURPOSE}{}@{}", check.name, check.version);
        let sent = crate::gateway::request(d, a, &model, crate::canon::to_vec(&body), &purpose, None, reads, None).await;
        let (result, why) = match sent {
            Ok(crate::gateway::Sent::Settled { message, .. }) => {
                let content = message["content"].as_str().unwrap_or_default();
                match serde_json::from_str::<Value>(content.trim()) {
                    Ok(v) if v["result"].as_str().is_some_and(|r| RESULTS_ALLOWED.contains(&r)) => {
                        (v["result"].as_str().unwrap_or("undecided").to_string(), v["why"].as_str().unwrap_or_default().to_string())
                    }
                    _ => ("undecided".to_string(), format!("the judge's answer is not a judgement: {}", content.chars().take(200).collect::<String>())),
                }
            }
            Ok(_) => ("error".to_string(), "the judge's request did not settle".to_string()),
            Err(f) => ("error".to_string(), format!("the judge's request: {} {}", f.error, f.reason)),
        };
        out.push(CaseResult { case: *k, result, why, judged_by, version: None });
    }
    Outcome::Cases(out)
}

/// What the answers a Check's program or call gave come to under its judge (FS-713 to FS-715):
/// a Model's results; a person's, asked in one question, which a comparison asks once for both
/// its versions, so that its attempts keep their answers; anything else as it is.
pub async fn judged(d: &Arc<Drome>, a: &Arc<Attempt>, check: &Resolved, outcome: Outcome, cases: &[ReadyInput], source: Option<&crate::labels::Labels>) -> Outcome {
    match (outcome, judge_of(&check.spec)) {
        (Outcome::Answers(answers), Judge::Model(m)) => by_model(d, a, check, &m, &answers, cases, source).await,
        // A comparison asks once, for both its versions (FS-715).
        (o @ Outcome::Answers(_), Judge::Person(_)) if a.role.is_some() => o,
        (Outcome::Answers(answers), Judge::Person(who)) => {
            let by_version = BTreeMap::from([(1u64, answers)]);
            match ask(d, a, check, &who, &by_version) {
                Ok(q) => match wait(d, &a.job, &q).await {
                    Ok(results) => Outcome::Cases(results),
                    Err(e) => Outcome::Error(e),
                },
                Err(e) => Outcome::Error(e),
            }
        }
        (o, _) => o,
    }
}

// --- a person (FS-715)

/// The JSON Schema a person's answer meets: a result for every case and version.
pub fn expects(cases: &[u64], versions: &[u64]) -> Value {
    let mut all = Vec::new();
    for k in cases {
        for v in versions {
            all.push(json!({"contains": {"type": "object", "required": ["case", "version", "result"],
                "properties": {"case": {"const": k}, "version": {"const": v}, "result": {"enum": RESULTS_ALLOWED}}}}));
        }
    }
    json!({"type": "object", "required": ["results"], "properties": {"results": {"type": "array", "allOf": all}}})
}

/// Raises the one question a person judges every case in, to `to`, `owner` or `session`, routed as
/// a request is: `answers` by version, each case's answers side by side, stored and named by
/// digest. Returns its id once it is recorded.
pub fn ask(d: &Arc<Drome>, a: &Attempt, check: &Resolved, to: &str, answers: &BTreeMap<u64, BTreeMap<u64, String>>) -> Result<String, String> {
    let versions: Vec<u64> = answers.keys().copied().collect();
    let mut cases: Vec<u64> = answers.values().flat_map(|m| m.keys().copied()).collect();
    cases.sort();
    cases.dedup();
    let mut side = Vec::new();
    for k in &cases {
        let mut each = serde_json::Map::new();
        for (v, by_case) in answers {
            if let Some(text) = by_case.get(k) {
                let digest = d.store.put(text.as_bytes()).map_err(err)?;
                each.insert(v.to_string(), json!({"version": v, "answer": text, "digest": digest}));
            }
        }
        side.push(json!({"case": k, "answers": each}));
    }
    let to: &'static str = if to == crate::requests::SESSION { crate::requests::SESSION } else { crate::requests::OWNER };
    let asked = crate::requests::Asked { to, expects: Some(expects(&cases, &versions)) };
    let instructions = check.spec["judge"]["instructions"].as_str().unwrap_or_default();
    let reason = format!(
        "judge every case of the Check {}@{}: give each case, for each version, pass, fail or undecided. {instructions}",
        check.name, check.version
    );
    let mut raised = crate::requests::question(d, a, &asked, &reason, vec![])?;
    let id = format!("{}-{}-q", a.id, check.name);
    for r in raised.records.iter_mut() {
        if r.body["question"] == raised.question.as_str() {
            r.body["question"] = json!(id);
        }
        if r.kind == Question::KIND {
            r.body["raisedBy"] = json!(RAISED_BY);
            r.body["names"] = json!({"check": format!("{}@{}", check.name, check.version), "cases": side});
            r.body["why"] = json!(format!("the Check {} is judged by the {to}", check.name));
        }
    }
    d.db.append(&a.job, "", &raised.records).map_err(err)?;
    if let Some(n) = raised.notify {
        crate::questions::spawn_notify(d, &a.job, n);
    }
    Ok(id)
}

/// The answer to a Check's question: recorded, and read by the judging that waits for it.
pub async fn answered(d: &Arc<Drome>, job: &str, q: &QuestionRow, g: crate::approval::Given) -> Result<(), String> {
    let rec = Answer { question: q.question.clone(), answer: g.answer, by: g.by, digest: None, note: g.note, text: None, surface: g.surface }.record_trusted(g.trusted_by);
    let mut recs = g.with;
    recs.push(rec);
    d.db.append(job, "", &recs).map_err(err)?;
    Ok(())
}

/// Waits for the answer to the question `id`, and reads each case's result for each version from
/// it; an error if the question closes unanswered.
pub async fn wait(d: &Drome, job: &str, id: &str) -> Result<Vec<CaseResult>, String> {
    loop {
        let q = d.db.question(job, id).map_err(err)?.ok_or_else(|| format!("no question {id}"))?;
        if !q.open {
            let answers = d.db.records_where(job, Answer::KIND, "question", id).map_err(err)?;
            let Some((_, _, a)) = answers.last() else { return Err(format!("{id} closed unanswered")) };
            let by = match a["by"]["kind"].as_str() {
                Some(crate::requests::SESSION) => crate::requests::SESSION,
                _ => crate::requests::OWNER,
            };
            let doc = match &a["answer"] {
                Value::String(t) => serde_json::from_str::<Value>(t).unwrap_or(Value::Null),
                other => other.clone(),
            };
            let mut out = Vec::new();
            for r in doc["results"].as_array().into_iter().flatten() {
                let (Some(case), Some(result)) = (r["case"].as_u64(), r["result"].as_str()) else { continue };
                out.push(CaseResult {
                    case,
                    result: if RESULTS_ALLOWED.contains(&result) { result.into() } else { "undecided".into() },
                    why: r["why"].as_str().unwrap_or_default().into(),
                    judged_by: json!({"as": by, "identity": a["by"]["identity"], "surface": a["surface"]}),
                    version: r["version"].as_u64(),
                });
            }
            return Ok(out);
        }
        tokio::time::sleep(std::time::Duration::from_millis(250)).await;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_judge_request_is_known_by_its_purpose_and_its_case_is_not_the_attempts_read() {
        assert!(judging("judge c3-model@1"));
        assert!(!judging("step") && !judging("summary"));
        assert!(!crate::labels::READ_AS.contains(&CASE_READ) && !crate::labels::READ_AS.contains(&ANSWER_READ));
    }

    fn case(k: u64) -> ReadyInput {
        ReadyInput {
            from: "cases-3".into(),
            artifact: format!("d{k}"),
            produced_by: None,
            reused: None,
            dataset: Some("cases-3".into()),
            branch: None,
            attempt: None,
            earlier_round: None,
            round: None,
            import: None,
            version: Some(1),
            model: None,
            item: Some(k),
            path: None,
            supersedes: None,
            generation: Some(1),
            output: None,
        }
    }

    fn written(results: &str) -> (tempfile::TempDir, Vec<ReadyInput>) {
        let dir = tempfile::tempdir().unwrap();
        std::fs::write(dir.path().join(RESULTS), results).unwrap();
        (dir, vec![case(1), case(2), case(3)])
    }

    #[test]
    fn a_result_for_each_case_and_an_error_for_one_missing_or_unknown() {
        let (dir, cases) = written("{\"case\": 1, \"result\": \"pass\"}\n{\"case\": 2, \"result\": \"fail\"}\n{\"case\": 3, \"result\": \"undecided\"}\n");
        let o = read_unit(&json!({"cases": "cases-3"}), dir.path(), &cases, 1);
        assert_eq!(o.result(), "fail");
        let Outcome::Cases(c) = o else { panic!() };
        assert_eq!(c.iter().map(|r| r.result.as_str()).collect::<Vec<_>>(), ["pass", "fail", "undecided"]);
        let (dir, cases) = written("{\"case\": 1, \"result\": \"pass\"}\n{\"case\": 2, \"result\": \"pass\"}\n");
        let Outcome::Error(e) = read_unit(&json!({"cases": "cases-3"}), dir.path(), &cases, 0) else { panic!() };
        assert!(e.contains("case 3") && e.contains("missing"), "{e}");
        let (dir, cases) = written("{\"case\": 1, \"result\": \"pass\"}\n{\"case\": 2, \"result\": \"pass\"}\n{\"case\": 3, \"result\": \"pass\"}\n{\"case\": 4, \"result\": \"pass\"}\n");
        let Outcome::Error(e) = read_unit(&json!({"cases": "cases-3"}), dir.path(), &cases, 0) else { panic!() };
        assert!(e.contains("case 4") && e.contains("unknown"), "{e}");
    }

    #[test]
    fn a_judged_check_may_not_write_results() {
        let (dir, cases) = written("{\"case\": 1, \"result\": \"pass\"}\n");
        std::fs::write(dir.path().join(ANSWERS), "{\"case\": 1, \"answer\": \"a\"}\n").unwrap();
        let Outcome::Error(e) = read_unit(&json!({"cases": "c", "judge": {"model": "tm"}}), dir.path(), &cases, 0) else { panic!() };
        assert!(e.contains("results"), "{e}");
    }
}
