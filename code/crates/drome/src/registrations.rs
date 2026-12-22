// SPDX-License-Identifier: Apache-2.0

//! Objects a job produces (ARCHITECTURE.md, "drome's API, from area 7.2"; FUNCTIONAL-SPECS.md, 7.2,
//! FS-325 to FS-334): a job proposes a new version of a Model or a Skill, and only the owner adopts
//! one.
//!
//! - **A registration** is a call of drome's own `drome_register` by an effect node that declares
//!   `registers`: the object is the node's, never the call's, and the call names the artifact.
//! - **It must beat the current version first** (FS-327): drome runs both on the owner's adoption
//!   cases, as attempts of the registering job, and offers it only if it passes the margin more.
//!   A first version has nothing to beat.
//! - **The owner alone answers it** (FS-326): its question is for a person, and only the owner's
//!   answer counts. On `allow` drome publishes the next version, written as the owner's, whose
//!   record names the job, the artifact and the artifact's receipt (FS-330, FS-331).
//! - **A version carries its artifact's labels** (FS-332), and a Model's those of the weights it
//!   names, whoever declared it (FS-334); a request to it, or a Skill version loaded, is a read of
//!   them (FS-333).
use std::sync::atomic::AtomicBool;
use std::sync::{Arc, Mutex};

use serde_json::{Value, json};

use crate::Drome;
use crate::approval::Given;
use crate::canon;
use crate::db::{Db, QuestionRow, RegistrationRow};
use crate::gateway::ended;
use crate::labels::Labels;
use crate::records::*;
use crate::runner::{self, Attempt, Ending, Resolved};
use crate::unit_api::Fault;

/// drome's own registration, as a unit sees it.
pub const REGISTER: &str = "drome_register";
/// What raises the owner's question of a registration.
pub const RAISED_BY: &str = "registration";
/// The role of a comparison's attempts.
pub const COMPARISON: &str = "comparison";
/// How many of a comparison's attempts run at once.
const AT_ONCE: usize = 8;
/// How many model requests a comparison attempt makes before it has failed its case.
const MAX_REQUESTS: usize = 8;

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

// --- labels

/// The labels a Model version carries: those of the weights it names, whoever declared it (FS-332,
/// FS-334), with their digest. None for a version that names no weights, or weights with none.
pub fn model_labels(db: &Db, spec: &Value) -> Result<Option<(String, Labels)>, String> {
    let Some(weights) = spec["weights"].as_str() else { return Ok(None) };
    Ok(crate::labels::of(db, weights)?.map(|l| (weights.to_string(), l)))
}

/// The registration of a version of `kind` `name`, looked for in `project`, then in `shared`.
fn registration_in(db: &Db, project: &str, kind: &str, name: &str, version: u64) -> Result<Option<RegistrationRow>, String> {
    if let Some(r) = db.registration_of(project, kind, name, version).map_err(err)? {
        return Ok(Some(r));
    }
    db.registration_of(crate::db::SHARED, kind, name, version).map_err(err)
}

/// The labels a version of an object carries, with the digest they are read from: a Model's
/// weights', a registered Skill's artifact's (FS-332). Objects with none add nothing.
pub fn object_labels(db: &Db, project: &str, kind: &str, name: &str, version: u64, spec: &Value) -> Result<Option<(String, Labels)>, String> {
    match kind {
        "Model" => model_labels(db, spec),
        "Skill" => match registration_in(db, project, kind, name, version)? {
            Some(r) => Ok(crate::labels::of(db, &r.digest)?.map(|l| (r.digest, l))),
            None => Ok(None),
        },
        _ => Ok(None),
    }
}

/// The digests of the labelled Skill versions the node loads, as admitted: what an attempt of it
/// reads, as `skill`, when its first request is sent.
pub fn loaded(d: &Drome, job: &str, node: &str) -> Result<Vec<String>, String> {
    let project = runner::project_of(d, job);
    let mut out = Vec::new();
    for s in runner::admitted_list(d, job, node, "skills")? {
        let r = runner::resolve_for(d, job, "Skill", &s)?;
        if let Some((digest, _)) = object_labels(&d.db, &project, "Skill", &r.name, r.version, &r.spec)? {
            out.push(digest);
        }
    }
    Ok(out)
}

// --- admission

/// What admission refuses of a node's `registers` (FS-325, FS-329): a node not recorded as an
/// effect, `registers-not-effect`; an object of `shared`, which is read-only, `shared-read-only`,
/// or of another project, `other-project`; and an object that has a version, under a policy with no
/// adoption entry for it, `no-adoption-cases`. An entry's Checks and a Skill entry's model must be
/// registered. Each reason names the node.
pub fn admission_reasons(db: &Db, project: &str, i: usize, node: &Value, effect: bool, policy: &Value) -> Vec<String> {
    let reg = &node["registers"];
    let (Some(kind), Some(name)) = (reg["kind"].as_str(), reg["name"].as_str()) else { return vec![] };
    let node_name = node["name"].as_str().unwrap_or_default();
    let at = format!("/spec/nodes/{i}/registers");
    let mut out = Vec::new();
    if !effect {
        out.push(format!("{at}: registers-not-effect: the node {node_name} declares registers {kind} {name}, and only an effect node registers"));
    }
    let held = match db.resolve_in(project, kind, name, None) {
        Ok(found) => found.is_some(),
        Err(e) => {
            out.push(format!("{at}: {e}"));
            return out;
        }
    };
    if !held {
        if project != crate::db::SHARED && db.resolve_in(crate::db::SHARED, kind, name, None).ok().flatten().is_some() {
            out.push(format!("{at}: shared-read-only: the node {node_name} registers {kind} {name}, an object of shared, which is read-only"));
            return out;
        }
        if let Ok(Some(other)) = db.project_holding(kind, name, None) {
            if other != project {
                out.push(format!(
                    "{at}: other-project: the node {node_name} registers {kind} {name}, an object of the project {other}, and registers only its own project's"
                ));
            }
        }
        // An object with no version yet has nothing to beat, and needs no cases (FS-327).
        return out;
    }
    let Some(entry) = adoption_entry(policy, kind, name) else {
        out.push(format!(
            "{at}: no-adoption-cases: the node {node_name} registers a new version of the {kind} {name}, and its policy declares no adoption cases for it"
        ));
        return out;
    };
    if let Some(m) = entry["model"].as_str() {
        if let Err(e) = crate::admission::resolve(db, project, "Model", m) {
            out.push(format!("{at}: the adoption cases of {kind} {name} run on {m}: {e}"));
        }
    }
    for (k, case) in entry["cases"].as_array().into_iter().flatten().enumerate() {
        match crate::admission::resolve(db, project, "Check", case["check"].as_str().unwrap_or_default()) {
            Err(e) => out.push(format!("{at}: case {} of the adoption cases of {kind} {name}: {e}", k + 1)),
            // A Check judged by the Model being judged would judge itself (7.9, FS-714).
            Ok((resolved, manifest)) => {
                if let crate::cases::Judge::Model(m) = crate::cases::judge_of(&manifest["spec"]) {
                    if kind == "Model" && crate::recovery::name_of(&m) == name {
                        out.push(format!(
                            "{at}: judge-is-judged: the adoption Check {resolved} of {kind} {name} is judged by {m}, the Model this registration makes a version of"
                        ));
                    }
                }
            }
        }
    }
    out
}

/// The policy's adoption entry for an object, if it declares one.
fn adoption_entry<'a>(policy: &'a Value, kind: &str, name: &str) -> Option<&'a Value> {
    policy["adoption"].as_array().into_iter().flatten().find(|e| e["kind"] == kind && e["name"] == name)
}

/// What admission refuses of a Model version a node would use as `path`: one with no endpoint,
/// `no-endpoint`, naming the node, the Model and the version (FS-334).
pub fn endpoint_reason(path: &str, node: &str, resolved: &str, manifest: &Value) -> Option<String> {
    // Only a version naming weights can lack one: every other Model declares its endpoint.
    if manifest["spec"]["endpoint"].is_string() || !manifest["spec"]["weights"].is_string() {
        return None;
    }
    let (name, version) = resolved.split_once('@').unwrap_or((resolved, "?"));
    Some(format!(
        "{path}: no-endpoint: the node {node} uses version {version} of the Model {name}, which has no endpoint: a registered Model is served once the owner declares a version naming its weights and an endpoint"
    ))
}

// --- the call

/// The object a node registers, `(kind, name)`, if it is an effect node declaring one.
pub(crate) fn declared(d: &Drome, a: &Attempt) -> Result<Option<(String, String)>, Fault> {
    let reg = &a.decl["registers"];
    let (Some(kind), Some(name)) = (reg["kind"].as_str(), reg["name"].as_str()) else { return Ok(None) };
    let effect = runner::admitted_node(d, &a.job, &a.node).map_err(|e| Fault::internal(&e))?.is_some_and(|n| n.kind == "effect");
    Ok(effect.then(|| (kind.to_string(), name.to_string())))
}

/// What the unit is told of a registration refused: closed `refused`, with the error's code.
fn refusal(a: &Attempt, call: &str, code: &str, message: String) -> Value {
    let error = json!({"code": code, "message": message});
    let mut answer = json!({"outcome": "refused", "call": call, "reason": format!("{code}: {message}"), "error": error});
    if a.is_program() {
        answer["result"] = json!({"error": error});
    }
    answer
}

/// A registration not made, and never an act: closed `refused` with no intent, its reason starting
/// with its code, and the object unchanged.
async fn refuse(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, args: &Value, from: Option<FromResponse>, code: &str, message: String) -> Result<Value, Fault> {
    let digest = d.store.put(&canon::to_vec(args)).map_err(Fault::io)?;
    let rec = Closing {
        target: Some(Target { kind: "tool".into(), name: REGISTER.into(), version: None, call: None }),
        from,
        attempt: Some(a.id.clone()),
        arguments: Some(digest),
        ..Closing::of(call, "refused", format!("{code}: {message}"))
    };
    if let Err(e) = d.db.append(&a.job, "", &[rec.record()]) {
        return Err(Fault::log_refused(d, a, e).await);
    }
    d.log(format!("{}: {call}, a registration, refused: {code}: {message}", a.id));
    Ok(refusal(a, call, code, message))
}

/// A call to `drome_register` by `a`: refused before anything runs, refused by its comparison, or
/// waiting for the owner.
pub async fn call(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, arguments: Result<Value, String>, from: Option<FromResponse>) -> Result<Value, Fault> {
    let args = arguments.clone().unwrap_or_else(|_| json!({}));
    let Some((kind, name)) = declared(d, a)? else {
        let message = format!("{} is not an effect node that declares registers: only such a node registers, the object it declares", a.node);
        return refuse(d, a, call, &args, from, "register-not-declared", message).await;
    };
    if let Err(e) = arguments {
        return refuse(d, a, call, &args, from, "malformed", e).await;
    }
    let Some(reference) = args["reference"].as_str().map(str::to_string) else {
        return refuse(d, a, call, &args, from, "malformed", "a registration names its artifact as reference".into()).await;
    };
    if !crate::unit_api::readable(d, a, &reference)? {
        let message = match crate::exports::other_project(d, a, &reference).map_err(|e| Fault::internal(&e))? {
            Some(other) => format!("other-project: {reference} is of the project {other}"),
            None => format!("{reference} is not readable by {}", a.id),
        };
        return refuse(d, a, call, &args, from, "not-readable", message).await;
    }
    let project = runner::project_of(d, &a.job);
    let current = d.db.resolve_in(&project, &kind, &name, None).map_err(Fault::db)?;
    // Only a Skill's artifact is read, for its text; a Model's weights are never read (FS-727).
    let bytes = if kind == "Skill" { d.store.get(&reference).map_err(Fault::io)?.unwrap_or_default() } else { Vec::new() };
    let message = malformed(&kind, &bytes, &args, current.is_some());
    drop(bytes);
    if let Some(message) = message {
        return refuse(d, a, call, &args, from, "malformed", message).await;
    }
    let open = d.db.questions(&a.job, &a.node).map_err(Fault::db)?.into_iter().find(|q| q.open && q.raised_by == RAISED_BY);
    if let Some(q) = open {
        let message = format!("{} has a registration whose question {} is still open: one registration at a time", a.node, q.question);
        return refuse(d, a, call, &args, from, "already-registering", message).await;
    }
    // A first version has nothing to beat, and goes to the owner (FS-327).
    let comparison = match &current {
        None => None,
        Some((version, manifest)) => match compare(d, a, call, &kind, &name, *version, &manifest["spec"], &reference, &project).await? {
            Compared::Offered(seq) => Some(seq),
            Compared::Refused(code, message) => return refuse(d, a, call, &args, from, code, message).await,
        },
    };
    wait_for_owner(d, a, call, &args, from, &kind, &name, &reference, comparison).await
}

/// Why a registration's artifact or arguments do not make a version, if they do not: a Skill's text
/// is UTF-8, and a first Model version gives its context window and its price.
fn malformed(kind: &str, bytes: &[u8], args: &Value, has_version: bool) -> Option<String> {
    match kind {
        "Skill" if std::str::from_utf8(bytes).is_err() => Some("a Skill is registered from UTF-8 text, and the artifact is not".into()),
        "Model" if !has_version && (args["contextWindow"].as_u64().is_none_or(|w| w == 0) || !args["price"].is_object()) => {
            Some("a first version of a Model is registered with its contextWindow and its price".into())
        }
        _ => None,
    }
}

/// The owner's question for a registration (FS-326, FS-328): addressed to a person, routed to a
/// person alone, naming the call, the object, the artifact and the comparison; the attempt ended
/// `blocked` while it is open.
#[allow(clippy::too_many_arguments)]
async fn wait_for_owner(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    call: &str,
    args: &Value,
    from: Option<FromResponse>,
    kind: &str,
    name: &str,
    reference: &str,
    comparison: Option<i64>,
) -> Result<Value, Fault> {
    // The question lists every case with each version's result (FS-328, FS-712).
    let compared = match comparison {
        Some(seq) => d.db.records_of(&a.job, Comparison::KIND).map_err(Fault::db)?.into_iter().find(|(s, _, _)| *s == seq).map(|(_, _, b)| b["cases"].clone()),
        None => None,
    };
    let digest = d.store.put(&canon::to_vec(args)).map_err(Fault::io)?;
    crate::labels::stored(d, a, &[&digest]).map_err(|e| Fault::internal(&e))?;
    let names = Names {
        object: Some(json!({"kind": kind, "name": name})),
        reference: Some(reference.into()),
        comparison: Some(comparison.map(Value::from).unwrap_or(Value::Null)),
        ..Names::of(call, Some(REGISTER.into()), Some(digest))
    };
    let mut q = Question {
        question: format!("{call}-q"),
        node: a.node.clone(),
        addressed_to: "person".into(),
        raised_by: RAISED_BY.into(),
        needed: format!("whether {reference} is adopted as the next version of the {kind} {name}"),
        why: match comparison {
            Some(seq) => format!("{} registers it, and it beat the current version on the adoption cases (record {seq}); only the owner adopts a version", a.node),
            None => format!("{} registers it as the first version of {name}; only the owner adopts a version", a.node),
        },
        options: vec!["allow".into(), "deny".into()],
        waiting: vec![a.node.clone()],
        route: vec!["person".into()],
        deadline: None,
        on_expiry: None,
        default: None,
        names: Some(names),
        attempt: Some(a.id.clone()),
        from,
        labels: None,
        text: None,
    };
    crate::questions::finish(d, &a.job, &mut q);
    let reason = format!("call {call}, a registration, waits for the owner");
    let mut rec = q.record();
    if let Some(cases) = compared {
        rec.body["cases"] = cases;
    }
    Ok(ended(&runner::end(d, a, Ending::blocked(reason, vec![rec])).await))
}

// --- the owner's answer

/// Whether `q` is a registration's question, which only the owner answers (FS-326).
pub fn is_registration(q: &QuestionRow) -> bool {
    q.raised_by == RAISED_BY
}

/// Records the owner's answer to a registration's question, and acts on it: `allow` makes the
/// act; anything else closes the call `refused`, `denied`, and the node goes on with a new attempt.
pub async fn answered(d: &Arc<Drome>, job: &str, q: &QuestionRow, mut g: Given) -> Result<(), String> {
    let names = q.names.clone().ok_or("the registration names no call")?;
    let attempt = q.attempt.clone().ok_or("the registration names no attempt")?;
    let after = g.after.take();
    let allowed = g.by.kind != "error" && g.answer == "allow";
    let mut recs = std::mem::take(&mut g.with);
    recs.push(Answer { question: q.question.clone(), answer: g.answer, by: g.by, digest: names.arguments.clone(), note: g.note, text: None, surface: g.surface }.record());
    if !allowed {
        let closing = Closing {
            target: Some(Target { kind: "tool".into(), name: REGISTER.into(), version: None, call: None }),
            from: None,
            attempt: Some(attempt.clone()),
            arguments: names.arguments.clone(),
            ..Closing::of(&names.call, "refused", "denied: the owner did not adopt the registration".to_string())
        };
        recs.push(closing.record());
        recs.push(NodeState::new(&q.node, "running", None).record());
        d.db.append(job, "", &recs).map_err(err)?;
        runner::start_later(d, job, &q.node, runner::Start::after(&attempt, "answer"), Default::default());
        return Ok(());
    }
    d.db.append(job, "", &recs).map_err(err)?;
    let (d, job, q) = (d.clone(), job.to_string(), q.clone());
    tokio::spawn(async move {
        if let Some(after) = after {
            let _ = tokio::time::timeout(std::time::Duration::from_secs(5), after).await;
        }
        if let Err(e) = act(&d, &job, &q, &names, &attempt).await {
            d.log(format!("{job}: the allowed registration {} could not be made: {e}", names.call));
        }
    });
    Ok(())
}

/// The answer recorded to `question`, as `{"answer", "by"}`.
fn answer_of(d: &Drome, job: &str, question: &str) -> Result<Value, String> {
    let recs = d.db.records_where(job, Answer::KIND, "question", question).map_err(err)?;
    let Some((_, _, mut body)) = recs.into_iter().next_back() else { return Ok(Value::Null) };
    d.db.resolve_text(Answer::KIND, &mut body);
    Ok(json!({"answer": body["answer"], "by": body["by"]}))
}

/// The act of an allowed registration: its intent, the next version of the object published with
/// its record and receipt, and its settlement; then a new attempt of the node, which reads its
/// result. A call made already is not made again.
pub async fn act(d: &Arc<Drome>, job: &str, q: &QuestionRow, names: &Names, attempt: &str) -> Result<(), String> {
    // Waiting since its question was raised; anything past that, it was made or closed already.
    if d.db.call(job, &names.call).map_err(err)?.is_some_and(|c| c.state != "waiting") {
        return Ok(());
    }
    let a = runner::attempt_of(d, job, &q.node, attempt)?;
    let digest = names.arguments.as_deref().ok_or("the registration names no arguments")?;
    let bytes = d.store.get(digest).map_err(err)?.ok_or("the registration's arguments are not in the store")?;
    let args: Value = serde_json::from_slice(&bytes).map_err(|e| format!("the registration's arguments are not JSON: {e}"))?;
    let (kind, name) = declared(d, &a).map_err(|f| f.reason)?.ok_or("the node declares no registers")?;
    let from = crate::questions::record_of(d, job, &q.question)?.and_then(|r| serde_json::from_value::<FromResponse>(r["from"].clone()).ok());
    let comparison = names.comparison.as_ref().and_then(Value::as_i64);
    let answer = answer_of(d, job, &q.question)?;
    let call = names.call.as_str();
    let (_, nth) = crate::proxy::own_intent_as(d, &a, call, REGISTER, Some("acts"), &args, from).await.map_err(|f| f.reason)?;
    let (result, error) = match publish(d, &a, call, &args, &kind, &name, comparison, answer) {
        Ok(result) => (result, None),
        Err(e) => (json!({"error": {"code": "not-registered", "message": e}}), Some(format!("not-registered: {e}"))),
    };
    crate::proxy::own_settle_as(d, &a, call, REGISTER, &args, nth, &canon::to_string(&result), error.is_some(), vec![], error)
        .await
        .map_err(|f| f.reason)?;
    runner::start_node(d, job, &q.node, runner::Start::after(attempt, "answer")).await;
    Ok(())
}

/// Publishes the next version of the object from the registered artifact, as the owner's (FS-249,
/// FS-330): a Skill's text, or a Model's weights with the context window and price of its first
/// version and no endpoint (FS-334). Its receipt, the artifact's lineage read backwards with the
/// checks behind it, is made now and stored (FS-331). Answers `{"kind", "name", "version"}`.
#[allow(clippy::too_many_arguments)]
fn publish(d: &Drome, a: &Attempt, call: &str, args: &Value, kind: &str, name: &str, comparison: Option<i64>, answer: Value) -> Result<Value, String> {
    let reference = args["reference"].as_str().ok_or("the registration names no reference")?;
    let project = runner::project_of(d, &a.job);
    let current = d.db.resolve_in(&project, kind, name, None).map_err(err)?;
    // A Model's weights are checked for presence, never read; a Skill's artifact is its text
    // (FS-727).
    if !d.store.has(reference) {
        return Err("the registered artifact is not in the store".into());
    }
    let spec = match kind {
        "Skill" => {
            let bytes = d.store.get(reference).map_err(err)?.ok_or("the registered artifact is not in the store")?;
            json!({"text": String::from_utf8(bytes).map_err(|_| "the registered artifact is not UTF-8 text")?})
        }
        _ => {
            let from = current.as_ref().map(|(_, m)| m["spec"].clone()).unwrap_or_else(|| args.clone());
            json!({"weights": reference, "contextWindow": crate::windows::tokens(&from), "price": from["price"]})
        }
    };
    let manifest = json!({"apiVersion": "drome/v0", "kind": kind, "metadata": {"name": name, "project": project}, "spec": spec});
    // The receipt is of the job that published the artifact, as a delivered result's is.
    let source = d.db.publications_of(reference).map_err(err)?.into_iter().map(|(job, _, _)| job).next().unwrap_or_else(|| a.job.clone());
    let receipt = crate::receipt::of(d, &source, "registered", reference)?;
    let receipt_digest = d.store.put(&canon::to_vec(&receipt)).map_err(err)?;
    if let Some(l) = crate::labels::of(&d.db, reference)? {
        crate::labels::record(&d.db, &receipt_digest, &l)?;
    }
    let owner = d.owner.clone().or_else(|| answer["by"]["identity"].as_str().map(str::to_string)).unwrap_or_else(|| "owner".into());
    let row = RegistrationRow {
        project: project.clone(),
        kind: kind.into(),
        name: name.into(),
        version: 0,
        job: a.job.clone(),
        node: a.node.clone(),
        call: call.into(),
        digest: reference.into(),
        receipt: receipt_digest,
        comparison,
        answer,
        at: String::new(),
    };
    let version = d.db.register_made(&project, manifest, &owner, &row).map_err(err)?;
    d.log(format!("{}: {call} registered {reference} as version {version} of the {kind} {name}", a.id));
    Ok(json!({"kind": kind, "name": name, "version": version}))
}

// --- the comparison

/// What a comparison decided: offered to the owner, with its record's seq; or refused, with a code.
enum Compared {
    Offered(i64),
    Refused(&'static str, String),
}

/// One side of a comparison: a Skill's text, with the digest whose labels it carries; or a Model's
/// weights.
#[derive(Clone)]
enum Side {
    Skill { text: String, labelled: Option<String> },
    Weights(String),
}

/// What one comparison attempt found: its case's result, and whether the job's budget stopped it.
struct Ran {
    result: String,
    stopped: bool,
    /// For a Check with cases: what it came to, case by case, or its answers for a person (7.9).
    cases: Option<crate::cases::Outcome>,
}

/// Runs the registration and the object's current version on the adoption cases (FS-327), as
/// attempts of the registering node, and records the comparison before anything else follows.
#[allow(clippy::too_many_arguments)]
async fn compare(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    call: &str,
    kind: &str,
    name: &str,
    version: u64,
    spec: &Value,
    reference: &str,
    project: &str,
) -> Result<Compared, Fault> {
    let internal = |e: String| Fault::internal(&e);
    let Some(entry) = adoption_entry(&a.policy.spec, kind, name).cloned() else {
        return Ok(Compared::Refused("no-adoption-cases", format!("the policy declares no adoption cases for the {kind} {name}")));
    };
    let margin = entry["margin"].as_u64().unwrap_or(0);
    let (current, candidate) = match kind {
        "Skill" => {
            let labelled = object_labels(&d.db, project, kind, name, version, spec).map_err(internal)?.map(|(digest, _)| digest);
            let text = String::from_utf8(d.store.get(reference).map_err(Fault::io)?.unwrap_or_default()).unwrap_or_default();
            (
                Side::Skill { text: spec["text"].as_str().unwrap_or_default().to_string(), labelled },
                Side::Skill { text, labelled: Some(reference.to_string()) },
            )
        }
        _ => match spec["weights"].as_str() {
            Some(w) => (Side::Weights(w.to_string()), Side::Weights(reference.to_string())),
            None => {
                let message = format!("version {version} of the Model {name} names no weights: it was declared with an endpoint alone, and cannot be compared");
                return Ok(Compared::Refused("incumbent-not-comparable", message));
            }
        },
    };
    let model = match entry["model"].as_str() {
        Some(m) => Some(runner::resolve_for(d, &a.job, "Model", m).map_err(internal)?),
        None => None,
    };
    let cases: Vec<Value> = entry["cases"].as_array().cloned().unwrap_or_default();
    let mut checks = Vec::new();
    for case in &cases {
        checks.push(runner::resolve_for(d, &a.job, "Check", case["check"].as_str().unwrap_or_default()).map_err(internal)?);
    }
    let gate = Arc::new(tokio::sync::Semaphore::new(AT_ONCE));
    let mut runs = Vec::new();
    for (k, case) in cases.iter().enumerate() {
        for (side_name, side) in [("current", &current), ("candidate", &candidate)] {
            let id = format!("{call}-cmp-{side_name}-{}", k + 1);
            let (d, a, gate, model, side, case, check) = (d.clone(), a.clone(), gate.clone(), model.clone(), side.clone(), case.clone(), checks[k].clone());
            runs.push(tokio::spawn(async move {
                let _held = gate.acquire_owned().await;
                let ran = run(&d, &a, &id, model, &side, &case, &check).await;
                (id, ran)
            }));
        }
    }
    let mut results: Vec<(String, Ran)> = Vec::new();
    for r in runs {
        results.push(r.await.unwrap_or_else(|e| (String::new(), Ran { result: format!("error: {e}"), stopped: false, cases: None })));
    }
    if results.iter().any(|(_, r)| r.stopped) {
        return Ok(Compared::Refused("budget", "the job's budget stopped its comparison before it finished".into()));
    }
    // A Check judged by a person: one question for both versions' answers, side by side, whose
    // answer gives each case's result for each (7.9, FS-715).
    let candidate_version = version + 1;
    for k in 0..cases.len() {
        let (Some(crate::cases::Outcome::Answers(cur)), Some(crate::cases::Outcome::Answers(cand))) = (&results[2 * k].1.cases, &results[2 * k + 1].1.cases) else {
            continue;
        };
        let crate::cases::Judge::Person(who) = crate::cases::judge_of(&checks[k].spec) else { continue };
        let by_version = std::collections::BTreeMap::from([(version, cur.clone()), (candidate_version, cand.clone())]);
        let judged = match crate::cases::ask(d, a, &checks[k], &who, &by_version) {
            Ok(q) => crate::cases::wait(d, &a.job, &q).await,
            Err(e) => Err(e),
        };
        let judged = judged.unwrap_or_default();
        for (side, v) in [(0, version), (1, candidate_version)] {
            let (attempt, ran) = &mut results[2 * k + side];
            let mine: Vec<crate::cases::CaseResult> = judged.iter().filter(|r| r.version == Some(v)).cloned().collect();
            let outcome = crate::cases::Outcome::Cases(mine);
            let detail = d.store.put(&outcome.report()).map_err(Fault::io)?;
            let base = Check {
                fence_removed: None,
                emitted: None,
                attempt: attempt.clone(),
                artifact: match side {
                    0 => current_digest(&current),
                    _ => current_digest(&candidate),
                },
                check: checks[k].name.clone(),
                version: json!(checks[k].version),
                result: outcome.result().into(),
                detail,
                ran_in: format!("{}:{who}", crate::cases::RAISED_BY),
                candidate: None,
                fuse: None,
                streams: None,
            };
            let mut recs = crate::cases::records(&base, &outcome, &[]);
            for r in recs.iter_mut() {
                r.body["comparisonVersion"] = json!(v);
            }
            d.db.append(&a.job, "", &recs).map_err(|e| Fault::internal(&e.to_string()))?;
            ran.result = outcome.result().into();
            ran.cases = Some(outcome);
        }
    }
    // Passes are counted case by case over the adoption's Checks, a Check without cases one case
    // (7.9, FS-712).
    let mut passes = (0u64, 0u64);
    let mut out = Vec::new();
    for (k, case) in cases.iter().enumerate() {
        let (cur, cand) = (&results[2 * k], &results[2 * k + 1]);
        let check_ref = format!("{}@{}", checks[k].name, checks[k].version);
        if let (Some(crate::cases::Outcome::Cases(cc)), Some(crate::cases::Outcome::Cases(dc))) = (&cur.1.cases, &cand.1.cases) {
            let mut numbers: Vec<u64> = cc.iter().chain(dc.iter()).map(|r| r.case).collect();
            numbers.sort();
            numbers.dedup();
            for n in numbers {
                let of = |c: &[crate::cases::CaseResult]| c.iter().find(|r| r.case == n).map(|r| r.result.clone()).unwrap_or_else(|| "error".into());
                let (r0, r1) = (of(cc), of(dc));
                passes.0 += u64::from(r0 == "pass");
                passes.1 += u64::from(r1 == "pass");
                out.push(json!({"case": n, "check": check_ref, "current": r0, "candidate": r1, "attempts": {"current": cur.0, "candidate": cand.0}}));
            }
            continue;
        }
        passes.0 += u64::from(cur.1.result == "pass");
        passes.1 += u64::from(cand.1.result == "pass");
        let mut c = json!({
            "case": k + 1,
            "check": check_ref,
            "current": cur.1.result,
            "candidate": cand.1.result,
            "attempts": {"current": cur.0, "candidate": cand.0},
        });
        if let Some(task) = case["task"].as_str() {
            c["task"] = json!(task);
        }
        out.push(c);
    }
    let beats = passes.1 >= passes.0 + margin;
    let record_cases = out.len();
    let record = Comparison {
        call: call.into(),
        object: json!({"kind": kind, "name": name}),
        current: version,
        cases: out,
        passes: json!({"current": passes.0, "candidate": passes.1}),
        margin,
        outcome: if beats { "offered" } else { "did-not-beat" }.into(),
    };
    let seq = match d.db.append(&a.job, "", &[record.record()]) {
        Ok(seqs) => seqs[0],
        Err(e) => return Err(Fault::log_refused(d, a, e).await),
    };
    d.log(format!("{}: {call} compared with version {version} of {name}: {} to {} passes, margin {margin}", a.id, passes.1, passes.0));
    if beats {
        return Ok(Compared::Offered(seq));
    }
    let message = format!(
        "it passes {} of the {} adoption cases and version {version} passes {}: it must pass {margin} more (comparison record {seq})",
        passes.1,
        record_cases,
        passes.0
    );
    Ok(Compared::Refused("did-not-beat", message))
}

/// One comparison attempt: started, its output made — an agent attempt's answer on the entry's
/// model with the side's Skill loaded, or a Model side's weights — and judged by the case's Check
/// as any Check judges an output (area 1.4). An attempt that fails before an output fails its case.
async fn run(d: &Arc<Drome>, parent: &Arc<Attempt>, id: &str, model: Option<Resolved>, side: &Side, case: &Value, check: &Resolved) -> Ran {
    let c = match start(d, parent, id, model, side, case) {
        Ok(c) => c,
        Err(e) => {
            d.log(format!("{id}: the comparison attempt could not start: {e}"));
            let stopped = runner::job_stopped(d, &parent.job);
            return Ran { result: "error".into(), stopped, cases: None };
        }
    };
    let output = match side {
        Side::Skill { .. } => drive(d, &c).await,
        // Weights are judged as stored, never read whole (FS-549): there only to be there.
        Side::Weights(w) => d.store.has(w).then(Vec::new),
    };
    let stopped = || runner::job_stopped(d, &c.job);
    let Some(bytes) = output else {
        if !c.is_ended() {
            runner::end(d, &c, Ending::fail("capability", "structural", "it made no output", vec![])).await;
        }
        return Ran { result: "fail".into(), stopped: stopped(), cases: None };
    };
    match judge(d, &c, side, &bytes, check).await {
        Ok((result, cases)) => {
            runner::end(d, &c, Ending::success(vec![])).await;
            Ran { result, stopped: false, cases }
        }
        Err(e) => {
            d.log(format!("{id}: its case could not be judged: {e}"));
            runner::end(d, &c, Ending::fail(runner::CLASSIFIER_CLASS, "classifier", "its output could not be checked", vec![])).await;
            Ran { result: "error".into(), stopped: stopped(), cases: None }
        }
    }
}

/// The digest a side of a comparison is judged by: a Model's weights, a Skill's labelled text.
fn current_digest(side: &Side) -> String {
    match side {
        Side::Weights(w) => w.clone(),
        Side::Skill { labelled, .. } => labelled.clone().unwrap_or_default(),
    }
}

/// The output of a comparison attempt recorded — stored, labelled, `emitted` — and the case's Check
/// run on it in a unit of its own, its `check` record appended: its result.
async fn judge(d: &Arc<Drome>, c: &Arc<Attempt>, side: &Side, bytes: &[u8], check: &Resolved) -> Result<(String, Option<crate::cases::Outcome>), String> {
    let mut recs = Vec::new();
    let output = match side {
        // The weights are read as they are judged: their labels are the attempt's.
        Side::Weights(w) => {
            recs.push(c.read(w, "input").record());
            w.clone()
        }
        Side::Skill { .. } => d.store.put(bytes).map_err(err)?,
    };
    recs.push(Emitted { attempt: c.id.clone(), output: output.clone() }.record());
    d.db.append(&c.job, "", &recs).map_err(err)?;
    if matches!(side, Side::Skill { .. }) {
        crate::labels::stored(d, c, &[&output])?;
    }
    let (found, unit) = crate::checker::run_check(d, c, check, &output).await;
    crate::streams::forget_check(&unit);
    let detail = d.store.put(&found.report).map_err(err)?;
    crate::labels::stored(d, c, &[&detail])?;
    let rec = Check {
        fence_removed: None,
        emitted: None,
        attempt: c.id.clone(),
        artifact: output,
        check: check.name.clone(),
        version: json!(check.version),
        result: found.result.into(),
        detail,
        ran_in: unit.clone(),
        candidate: None,
        fuse: None,
        streams: None,
    };
    // A Check with cases records each case's result, or, judged by a person, waits for the one
    // question the comparison asks (7.9).
    let outcome = crate::cases::take(&unit);
    let recs = match &outcome {
        Some(o @ crate::cases::Outcome::Answers(_)) => {
            let _ = o;
            vec![]
        }
        Some(o) => crate::cases::records(&rec, o, &[]),
        None => vec![rec.record()],
    };
    if !recs.is_empty() {
        d.db.append(&c.job, "", &recs).map_err(err)?;
    }
    Ok((found.result.to_string(), outcome))
}

/// Starts a comparison attempt of the registering node: its `attempt-started`, role
/// `comparison`, and the attempt drome drives, with the case's task, the side's Skill as its one
/// skill, no tools and no inputs.
fn start(d: &Arc<Drome>, parent: &Attempt, id: &str, model: Option<Resolved>, side: &Side, case: &Value) -> Result<Arc<Attempt>, String> {
    let model_ref = model.as_ref().map(|m| format!("{}@{}", m.name, m.version));
    let decl = json!({"name": parent.node, "executes": "agent", "model": model_ref, "task": case["task"], "tools": []});
    let (skills, loaded) = match side {
        Side::Skill { text, labelled } => (vec![text.clone()], labelled.iter().cloned().collect()),
        Side::Weights(_) => (vec![], vec![]),
    };
    let budget = model.as_ref().map(|m| crate::context::budget(&decl, &parent.policy.spec, &m.spec));
    let profile = d.seams.profile();
    let started = AttemptStarted {
        attempt: id.into(),
        node: parent.node.clone(),
        replaces: None,
        identity: Identity { attempt: id.into(), ..parent.identity() },
        model: model_ref,
        isolation: profile.isolation().into(),
        budget,
        recovery: None,
        branch: None,
        round: None,
        resolves: None,
        role: Some(COMPARISON.into()),
        resources: None,
    };
    d.db.append(&parent.job, "", &[started.record()]).map_err(err)?;
    Ok(Arc::new(Attempt {
        job: parent.job.clone(),
        job_name: parent.job_name.clone(),
        job_version: parent.job_version,
        node: parent.node.clone(),
        id: id.into(),
        branch: 1,
        kind: parent.kind.clone(),
        limits: crate::recovery::Limits::of(&decl, &parent.policy.spec, vec![]),
        decl,
        policy: parent.policy.clone(),
        replaces: None,
        recovery: None,
        model,
        tools: vec![],
        skills,
        loaded,
        budget,
        proposes: vec![],
        invariants: vec![],
        checks: vec![],
        inputs: vec![],
        proposals: vec![],
        token: hex::encode(rand::random::<[u8; 32]>()),
        sandbox_token: hex::encode(rand::random::<[u8; 32]>()),
        dir: d.state.join("attempts").join(id),
        sandbox_dir: d.state.join("sandboxes").join(id),
        profile,
        busy: tokio::sync::Mutex::new(()),
        ended: AtomicBool::new(false),
        emitted: AtomicBool::new(false),
        end: tokio::sync::Notify::new(),
        units: Mutex::new(Vec::new()),
        sandbox: tokio::sync::Mutex::new(None),
        servers: Mutex::new(Vec::new()),
        claim: Mutex::new(None),
        renewals_stopped: AtomicBool::new(false),
        resolves: None,
        role: Some(COMPARISON),
        given: None,
    }))
}

/// The agent loop of a comparison attempt, as an agent's unit runs it ("The unit protocol"), in
/// drome: the next response until one with no tool call, whose content is the output. It is
/// granted no tools, so it needs no unit: a tool call it makes is closed `refused`, as the
/// acceptance judge's are, and its next request carries the refusal.
async fn drive(d: &Arc<Drome>, c: &Arc<Attempt>) -> Option<Vec<u8>> {
    for _ in 0..MAX_REQUESTS {
        let next = match crate::gateway::next(d, c).await {
            Ok(n) => n,
            Err(f) => {
                d.log(format!("{}: its next response failed: {} {}", c.id, f.error, f.reason));
                return None;
            }
        };
        if next["outcome"] != "settled" {
            return None;
        }
        let response = next["call"].as_str()?.to_string();
        let calls = next["toolCalls"].as_array().cloned().unwrap_or_default();
        if calls.is_empty() {
            let row = d.db.call(&c.job, &response).ok()??;
            let message = crate::gateway::settled_message(d, &row).ok()?;
            return Some(message["content"].as_str().unwrap_or_default().as_bytes().to_vec());
        }
        let row = d.db.call(&c.job, &response).ok()??;
        let message = crate::gateway::settled_message(d, &row).ok()?;
        for (i, tc) in crate::gateway::tool_calls(&message).iter().enumerate() {
            let name = tc["function"]["name"].as_str().unwrap_or_default();
            let raw = tc["function"]["arguments"].as_str().unwrap_or("{}");
            let arguments = serde_json::from_str::<Value>(raw).unwrap_or_else(|_| Value::String(raw.into()));
            let digest = d.store.put(&canon::to_vec(&arguments)).ok()?;
            let id = format!("{}-c{}", c.id, d.db.calls(&c.job, &c.id).ok()?.len() + 1);
            let closing = Closing {
                target: Some(Target { kind: "tool".into(), name: name.into(), version: None, call: None }),
                from: Some(FromResponse { response: response.clone(), index: i as u64 }),
                attempt: Some(c.id.clone()),
                arguments: Some(digest),
                ..Closing::of(&id, "refused", format!("{name} is not offered to a comparison attempt, which is granted no tools"))
            };
            d.db.append(&c.job, "", &[closing.record()]).ok()?;
        }
    }
    None
}

/// Ends a comparison attempt once: its `attempt-ended` alone. It is not an attempt of its node, so
/// nothing of the node follows from it (7.2).
pub async fn ended_comparison(d: &Arc<Drome>, a: &Arc<Attempt>, ending: Ending) -> String {
    let rec = AttemptEnded {
        attempt: a.id.clone(),
        outcome: ending.outcome.into(),
        class: ending.class.map(|(c, _)| c.to_string()),
        class_source: ending.class.map(|(_, s)| s.to_string()),
        evidence: ending.evidence.clone(),
        reason: Some(ending.reason.clone()),
        ..Default::default()
    };
    let mut before: Vec<Record> = ending.before.iter().filter(|r| r.kind != NodeState::KIND).cloned().collect();
    before.push(rec.record());
    if let Err(e) = runner::end_with(d, a, |_| before).await {
        d.log(format!("{}: its end could not be recorded: {e}", a.id));
    }
    ending.reason
}

#[cfg(test)]
mod tests {
    use super::*;

    fn db() -> (tempfile::TempDir, Db) {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        (dir, db)
    }

    fn row(call: &str, digest: &str) -> RegistrationRow {
        RegistrationRow {
            project: crate::db::DEFAULT.into(),
            kind: "Skill".into(),
            name: "sk".into(),
            version: 0,
            job: "j1".into(),
            node: "g1".into(),
            call: call.into(),
            digest: digest.into(),
            receipt: "r".repeat(64),
            comparison: Some(7),
            answer: json!({"answer": "allow", "by": {"kind": "person", "identity": "owner"}}),
            at: String::new(),
        }
    }

    fn manifest(text: &str) -> Value {
        json!({"kind": "Skill", "metadata": {"name": "sk"}, "spec": {"text": text}})
    }

    #[test]
    fn a_registration_is_the_next_version_and_the_old_ones_stay() {
        let (_dir, db) = db();
        db.register_in(crate::db::DEFAULT, "Skill", "sk", Some(1), &manifest("one"), "owner").unwrap();
        let v = db.register_made(crate::db::DEFAULT, manifest("two"), "owner", &row("c1", &"a".repeat(64))).unwrap();
        assert_eq!(v, 2);
        let v = db.register_made(crate::db::DEFAULT, manifest("three"), "owner", &row("c2", &"b".repeat(64))).unwrap();
        assert_eq!(v, 3);
        assert_eq!(db.resolve_in(crate::db::DEFAULT, "Skill", "sk", Some(1)).unwrap().unwrap().1["spec"]["text"], "one");
        assert_eq!(db.resolve_in(crate::db::DEFAULT, "Skill", "sk", Some(2)).unwrap().unwrap().1["spec"]["text"], "two");
        assert!(db.registration_of(crate::db::DEFAULT, "Skill", "sk", 1).unwrap().is_none());
        let r = db.registration_of(crate::db::DEFAULT, "Skill", "sk", 2).unwrap().unwrap();
        assert_eq!((r.job.as_str(), r.digest.as_str(), r.comparison), ("j1", "a".repeat(64).as_str(), Some(7)));
        assert_eq!(db.registrations(Some("Skill"), Some("sk")).unwrap().len(), 2);
        assert_eq!(db.registrations(Some("Model"), None).unwrap().len(), 0);
        assert!(db.servable(&"r".repeat(64)).unwrap(), "a registration's receipt is served");
    }

    #[test]
    fn an_allow_handled_twice_publishes_once() {
        let (_dir, db) = db();
        let first = db.register_made(crate::db::DEFAULT, manifest("two"), "owner", &row("c1", &"a".repeat(64))).unwrap();
        let again = db.register_made(crate::db::DEFAULT, manifest("two"), "owner", &row("c1", &"a".repeat(64))).unwrap();
        assert_eq!(first, again);
        assert_eq!(db.registrations(None, None).unwrap().len(), 1);
    }

    #[test]
    fn the_versions_survive_a_reopen() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("d.db");
        {
            let db = Db::open(&path).unwrap();
            db.register_made(crate::db::DEFAULT, manifest("one"), "owner", &row("c1", &"a".repeat(64))).unwrap();
        }
        let db = Db::open(&path).unwrap();
        assert_eq!(db.register_made(crate::db::DEFAULT, manifest("one"), "owner", &row("c1", &"a".repeat(64))).unwrap(), 1);
        assert_eq!(db.register_made(crate::db::DEFAULT, manifest("two"), "owner", &row("c2", &"b".repeat(64))).unwrap(), 2);
    }

    proptest::proptest! {
        #![proptest_config(proptest::prelude::ProptestConfig::with_cases(32))]
        /// Any run of registrations, each allow handled once or twice, and the database reopened
        /// at any point: one version per call, numbered in order, and every earlier one as it was.
        #[test]
        fn one_version_per_call(twice in proptest::collection::vec(proptest::bool::ANY, 1..10), reopen in 0usize..10) {
            let dir = tempfile::tempdir().unwrap();
            let path = dir.path().join("d.db");
            let mut db = Db::open(&path).unwrap();
            for (k, again) in twice.iter().enumerate() {
                if k == reopen {
                    drop(db);
                    db = Db::open(&path).unwrap();
                }
                let r = row(&format!("c{k}"), &format!("{k:064}"));
                let v = db.register_made(crate::db::DEFAULT, manifest(&format!("t{k}")), "owner", &r).unwrap();
                proptest::prop_assert_eq!(v, k as u64 + 1);
                if *again {
                    proptest::prop_assert_eq!(db.register_made(crate::db::DEFAULT, manifest("other"), "owner", &r).unwrap(), v);
                }
            }
            for k in 0..twice.len() {
                let m = db.resolve_in(crate::db::DEFAULT, "Skill", "sk", Some(k as u64 + 1)).unwrap().unwrap().1;
                proptest::prop_assert_eq!(m["spec"]["text"].as_str().map(str::to_string), Some(format!("t{k}")));
            }
        }
    }

    #[test]
    fn registers_is_refused_for_a_derivation_shared_another_project_and_without_cases() {
        let (_dir, db) = db();
        db.register_in(crate::db::DEFAULT, "Skill", "sk", Some(1), &manifest("one"), "owner").unwrap();
        db.register_in(crate::db::SHARED, "Skill", "sh", Some(1), &manifest("one"), "owner").unwrap();
        db.register_in("pb", "Skill", "other", Some(1), &manifest("one"), "owner").unwrap();
        let node = |name: &str| json!({"name": "g1", "touches": "effect", "registers": {"kind": "Skill", "name": name}});
        let none = json!({});
        let r = admission_reasons(&db, crate::db::DEFAULT, 0, &node("sk"), true, &none);
        assert!(r.len() == 1 && r[0].contains("no-adoption-cases") && r[0].contains("g1") && r[0].contains("sk"), "{r:?}");
        let check = json!({"kind": "Check", "metadata": {"name": "c1", "version": 1}, "spec": {"runs": {"image": "i", "command": ["true"]}}});
        db.register_in(crate::db::DEFAULT, "Check", "c1", Some(1), &check, "owner").unwrap();
        let model = json!({"kind": "Model", "metadata": {"name": "tm", "version": 1}, "spec": {"endpoint": "http://x", "contextWindow": 10, "price": {}}});
        db.register_in(crate::db::DEFAULT, "Model", "tm", Some(1), &model, "owner").unwrap();
        let policy = json!({"adoption": [{"kind": "Skill", "name": "sk", "model": "tm", "cases": [{"task": "t", "check": "c1"}], "margin": 1}]});
        assert!(admission_reasons(&db, crate::db::DEFAULT, 0, &node("sk"), true, &policy).is_empty());
        let r = admission_reasons(&db, crate::db::DEFAULT, 0, &node("sk"), false, &policy);
        assert!(r.len() == 1 && r[0].contains("registers-not-effect"), "{r:?}");
        // A first version needs no cases.
        assert!(admission_reasons(&db, crate::db::DEFAULT, 0, &node("new"), true, &none).is_empty());
        let r = admission_reasons(&db, crate::db::DEFAULT, 0, &node("sh"), true, &none);
        assert!(r.len() == 1 && r[0].contains("shared-read-only"), "{r:?}");
        let r = admission_reasons(&db, crate::db::DEFAULT, 0, &node("other"), true, &none);
        assert!(r.len() == 1 && r[0].contains("other-project"), "{r:?}");
        let missing = json!({"adoption": [{"kind": "Skill", "name": "sk", "model": "nothing", "cases": [{"task": "t", "check": "c9"}], "margin": 1}]});
        assert_eq!(admission_reasons(&db, crate::db::DEFAULT, 0, &node("sk"), true, &missing).len(), 2);
    }

    #[test]
    fn a_model_with_no_endpoint_is_refused_naming_it() {
        let served = json!({"spec": {"endpoint": "http://x", "weights": "a".repeat(64)}});
        assert!(endpoint_reason("/spec/nodes/0/model", "n1", "m-ft@2", &served).is_none());
        let r = endpoint_reason("/spec/nodes/0/model", "n1", "m-ft@1", &json!({"spec": {"weights": "a".repeat(64)}})).unwrap();
        assert!(r.contains("no-endpoint") && r.contains("n1") && r.contains("m-ft") && r.contains("version 1"), "{r}");
    }

    #[test]
    fn a_registration_is_malformed_without_text_or_a_first_models_figures() {
        assert!(malformed("Skill", &[0xff, 0xfe], &json!({}), true).is_some());
        assert!(malformed("Skill", b"text", &json!({}), true).is_none());
        assert!(malformed("Model", b"w", &json!({}), false).is_some());
        assert!(malformed("Model", b"w", &json!({"contextWindow": 10}), false).is_some());
        assert!(malformed("Model", b"w", &json!({"contextWindow": 10, "price": {}}), false).is_none());
        assert!(malformed("Model", b"w", &json!({}), true).is_none());
    }

    #[test]
    fn a_models_labels_are_its_weights() {
        let (_dir, db) = db();
        let w = "c".repeat(64);
        assert!(model_labels(&db, &json!({"endpoint": "http://x"})).unwrap().is_none());
        assert!(model_labels(&db, &json!({"weights": w})).unwrap().is_none());
        let private = Labels { level: "private".into(), principals: ["p-4711".to_string()].into_iter().collect(), uses: Default::default(), untrusted: false };
        crate::labels::record(&db, &w, &private).unwrap();
        let (digest, l) = model_labels(&db, &json!({"weights": w, "endpoint": "http://x"})).unwrap().unwrap();
        assert_eq!((digest, l.level.as_str()), (w, "private"));
    }
}
