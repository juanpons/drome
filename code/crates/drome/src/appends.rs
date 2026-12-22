// SPDX-License-Identifier: Apache-2.0

//! Datasets that grow (ARCHITECTURE.md, "drome's API, from area 7.1"; FUNCTIONAL-SPECS.md, 7.1,
//! FS-319 to FS-324): a Dataset is a series, and every addition is its next version.
//!
//! - **An append** is a call of drome's own `drome_append` by an effect node that declares
//!   `appendsTo`: the Dataset is the node's, never the call's. It is an act — intent before,
//!   settlement after — with no risk class, asking first as any act does, under the node's approval
//!   mode or once the attempt has read untrusted content (FS-165).
//! - **Its items** are content drome stores or references to artifacts the attempt may read, each
//!   labelled as the attempt is at the call, never as the Dataset declares (FS-322); a correction
//!   names the item it supersedes, and both stay (FS-321).
//! - **Keyed by its call**: the series holds at most one version per call, so a call handed to
//!   drome again adds nothing and is answered with the version it made (FS-324).
use std::sync::Arc;

use serde_json::{Value, json};

use crate::Drome;
use crate::canon;
use crate::db::Db;
use crate::gateway::ended;
use crate::records::*;
use crate::runner::{self, Attempt, Ending, Ev};
use crate::unit_api::Fault;

/// drome's own append, as a unit sees it.
pub const APPEND: &str = "drome_append";

// --- admission

/// What admission refuses of a node's `appendsTo`: a node not recorded as an effect,
/// `appends-not-effect`; a Dataset not registered; one of `shared`, which is read-only,
/// `shared-read-only`; and one of another project, `other-project`. Each reason names the node.
pub fn admission_reasons(db: &Db, project: &str, i: usize, node: &Value, effect: bool) -> Vec<String> {
    let Some(to) = node["appendsTo"].as_str() else { return vec![] };
    let name = node["name"].as_str().unwrap_or_default();
    let at = format!("/spec/nodes/{i}/appendsTo");
    let mut out = Vec::new();
    if !effect {
        out.push(format!("{at}: appends-not-effect: the node {name} declares appendsTo {to}, and only an effect node appends"));
    }
    let (qualified, dataset) = match to.split_once('/') {
        Some((p, n)) => (Some(p), n),
        None => (None, to),
    };
    if let Some(p) = qualified.filter(|p| *p != project && *p != crate::db::SHARED) {
        out.push(format!("{at}: other-project: the node {name} appends to {to}, a Dataset of the project {p}, and appends only to its own project's"));
        return out;
    }
    let found = match qualified {
        Some(p) => db.resolve_in(p, "Dataset", dataset, None).map(|f| f.map(|_| p.to_string())),
        None => db.resolve_from(project, "Dataset", dataset, None).map(|f| f.map(|(p, _, _)| p)),
    };
    match found {
        Err(e) => out.push(format!("{at}: {e}")),
        // A name neither the project nor `shared` holds is refused as one no project holds, whether
        // another project holds it or not: a project's names are its own (FS-965, FS-297).
        Ok(None) => out.push(format!("{at}: the node {name} appends to {dataset}: no such Dataset is registered in {project} or shared")),
        Ok(Some(p)) if p == crate::db::SHARED && project != crate::db::SHARED => {
            out.push(format!("{at}: shared-read-only: the node {name} appends to {dataset}, a Dataset of shared, which is read-only"))
        }
        Ok(Some(_)) => {}
    }
    out
}

// --- the append

/// What the unit is told of an append refused before it was made: closed `refused`, with the
/// error's code.
fn refusal(a: &Attempt, call: &str, code: &str, message: String) -> Value {
    let error = json!({"code": code, "message": message});
    let mut answer = json!({"outcome": "refused", "call": call, "reason": format!("{code}: {message}"), "error": error});
    if a.is_program() {
        answer["result"] = json!({"error": error});
    }
    answer
}

/// An append not made, and never an act: closed `refused` with no intent, its reason starting with
/// its code, the Dataset unchanged.
async fn refuse(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, args: &Value, from: Option<FromResponse>, code: &str, message: String) -> Result<Value, Fault> {
    let digest = d.store.put(&canon::to_vec(args)).map_err(Fault::io)?;
    let rec = Closing {
        target: Some(Target { kind: "tool".into(), name: APPEND.into(), version: None, call: None }),
        from,
        attempt: Some(a.id.clone()),
        arguments: Some(digest),
        ..Closing::of(call, "refused", format!("{code}: {message}"))
    };
    if let Err(e) = d.db.append(&a.job, "", &[rec.record()]) {
        return Err(Fault::log_refused(d, a, e).await);
    }
    Ok(refusal(a, call, code, message))
}

/// The Dataset the attempt's node appends to, if it is an effect node declaring one.
pub(crate) fn declared(d: &Drome, a: &Attempt) -> Result<Option<String>, Fault> {
    let Some(to) = a.decl["appendsTo"].as_str() else { return Ok(None) };
    let effect = runner::admitted_node(d, &a.job, &a.node).map_err(|e| Fault::internal(&e))?.is_some_and(|n| n.kind == "effect");
    Ok(effect.then(|| to.rsplit('/').next().unwrap_or(to).to_string()))
}

/// The key the Dataset `dataset` of `a`'s job's project is stored under (FS-965): a node appends
/// only to its own project's.
pub(crate) fn stored_as(d: &Drome, a: &Attempt, dataset: &str) -> Result<String, String> {
    d.db.dataset_key(&runner::project_of(d, &a.job), dataset).map_err(|e| e.to_string())
}

/// One item of an append, as its arguments give it.
enum Item {
    Content(String),
    Reference(String),
}

/// The items of an append's arguments, each with the item it supersedes; or why they are malformed.
fn items_of(args: &Value) -> Result<Vec<(Item, Option<u64>)>, String> {
    let items = args["items"].as_array().filter(|i| !i.is_empty()).ok_or("an append holds a non-empty list of items")?;
    let mut out = Vec::new();
    for (k, i) in items.iter().enumerate() {
        let item = match (i["content"].as_str(), i["reference"].as_str()) {
            (Some(c), None) => Item::Content(c.to_string()),
            (None, Some(r)) => Item::Reference(r.to_string()),
            _ => return Err(format!("item {k} of the append is neither {{\"content\": <text>}} nor {{\"reference\": <digest>}}")),
        };
        let supersedes = match &i["supersedes"] {
            Value::Null => None,
            s => Some(s.as_u64().ok_or_else(|| format!("item {k} of the append supersedes {s}, which is no item number"))?),
        };
        out.push((item, supersedes));
    }
    Ok(out)
}

/// A call to `drome_append` by `a`: refused, waiting for an approval, or made.
pub async fn call(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, arguments: Result<Value, String>, from: Option<FromResponse>) -> Result<Value, Fault> {
    let args = arguments.clone().unwrap_or_else(|_| json!({}));
    let Some(dataset) = declared(d, a)? else {
        let message = format!("{} is not an effect node that declares appendsTo: only such a node appends, to the Dataset it declares", a.node);
        return refuse(d, a, call, &args, from, "append-not-declared", message).await;
    };
    if let Err(e) = arguments {
        return refuse(d, a, call, &args, from, "malformed", e).await;
    }
    let items = match items_of(&args) {
        Ok(items) => items,
        Err(e) => return refuse(d, a, call, &args, from, "malformed", e).await,
    };
    let held = d.db.dataset_version(&stored_as(d, a, &dataset).map_err(|e| Fault::internal(&e))?).map_err(Fault::db)?;
    let count = d.db.dataset_items_at(&stored_as(d, a, &dataset).map_err(|e| Fault::internal(&e))?, Some(held)).map_err(Fault::db)?.len() as u64;
    if let Some(s) = items.iter().filter_map(|(_, s)| *s).find(|s| *s == 0 || *s > count) {
        return refuse(d, a, call, &args, from, "unknown-item", format!("{dataset} holds no item {s}")).await;
    }
    for (item, _) in &items {
        if let Item::Reference(r) = item {
            if !crate::unit_api::readable(d, a, r)? {
                let message = match crate::exports::other_project(d, a, r).map_err(|e| Fault::internal(&e))? {
                    Some(other) => format!("other-project: {r} is of the project {other}"),
                    None => format!("{r} is not readable by {}", a.id),
                };
                return refuse(d, a, call, &args, from, "not-readable", message).await;
            }
        }
    }
    // An append is an act with no risk class: it asks first under the node's approval mode, or once
    // the attempt has read anything untrusted (FS-34, FS-165).
    let read = crate::labels::of_attempt(d, a, &[]).map_err(|e| Fault::internal(&e))?;
    if read.untrusted || a.decl["approval"]["mode"].is_string() {
        return wait_for_approval(d, a, call, &args, from, &dataset, read.untrusted).await;
    }
    make(d, a, call, &args, from, &dataset).await
}

/// The act: its intent, the items stored and labelled as the attempt is, the next version of the
/// Dataset, and the settlement naming it; or the settlement of its refusal.
async fn make(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, args: &Value, from: Option<FromResponse>, dataset: &str) -> Result<Value, Fault> {
    let (_, nth) = crate::proxy::own_intent_as(d, a, call, APPEND, Some("acts"), args, from).await?;
    let made = handle(d, a, call, args, dataset).map_err(|e| Fault::internal(&e))?;
    let (result, error) = match made {
        Ok(result) => (result, None),
        Err((code, message)) => (json!({"error": {"code": code, "message": message}}), Some(format!("{code}: {message}"))),
    };
    crate::proxy::own_settle_as(d, a, call, APPEND, args, nth, &canon::to_string(&result), error.is_some(), vec![], error.clone()).await?;
    Ok(crate::proxy::own_told(a, call, error.is_some(), result))
}

/// drome's handling of an append: the version the call made, if it made one; else its items
/// stored, each labelled as the attempt is at the call (FS-322), naming an artifact being a read
/// of it, and the next version of the Dataset, keyed by the call. Answers the settlement's result,
/// `{"dataset", "version", "items"}`, or a refusal's code and message.
fn handle(d: &Arc<Drome>, a: &Attempt, call: &str, args: &Value, dataset: &str) -> Result<Result<Value, (&'static str, String)>, String> {
    let key = format!("{}/{call}", a.job);
    let answer = |(version, items): (u64, Vec<u64>)| json!({"dataset": dataset, "version": version, "items": items});
    if let Some(made) = d.db.appended(&stored_as(d, a, dataset)?, &key).map_err(|e| e.to_string())? {
        return Ok(Ok(answer(made)));
    }
    let items = items_of(args).map_err(|e| format!("the append's arguments: {e}"))?;
    let references: Vec<String> = items.iter().filter_map(|(i, _)| if let Item::Reference(r) = i { Some(r.clone()) } else { None }).collect();
    let labels = crate::labels::of_attempt(d, a, &references)?;
    let mut rows = Vec::new();
    for (item, supersedes) in items {
        let digest = match item {
            Item::Content(text) => d.store.put(text.as_bytes()).map_err(|e| e.to_string())?,
            Item::Reference(r) => r,
        };
        crate::labels::record(&d.db, &digest, &labels)?;
        rows.push((digest, supersedes));
    }
    let by = json!({"append": {"job": a.job, "node": a.node, "attempt": a.id, "call": call}});
    match d.db.append_items(&stored_as(d, a, dataset)?, &rows, &by, &key).map_err(|e| e.to_string())? {
        Ok(made) => {
            d.log(format!("{}: {call} appended {} items to {dataset}, version {}", a.id, made.1.len(), made.0));
            Ok(Ok(answer(made)))
        }
        Err(e) => Ok(Err(("unknown-item", e.trim_start_matches("unknown-item: ").to_string()))),
    }
}

/// An append that asks first, as an act does: a question naming the call and the digest of its
/// arguments, and the attempt ended `blocked`. With no one to answer, it is denied.
async fn wait_for_approval(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, args: &Value, from: Option<FromResponse>, dataset: &str, untrusted: bool) -> Result<Value, Fault> {
    let digest = d.store.put(&canon::to_vec(args)).map_err(Fault::io)?;
    crate::labels::stored(d, a, &[&digest]).map_err(|e| Fault::internal(&e))?;
    if a.policy.approvers().is_empty() {
        let reason = "no answerer configured".to_string();
        let rec = Closing {
            target: Some(Target { kind: "tool".into(), name: APPEND.into(), version: None, call: None }),
            from,
            attempt: Some(a.id.clone()),
            arguments: Some(digest),
            ..Closing::of(call, "denied", reason.clone())
        };
        return Ok(ended(&runner::end(d, a, Ending::denied(reason, vec![rec.record()], vec![Ev::Before(0)])).await));
    }
    let mut q = Question {
        question: format!("{call}-q"),
        node: a.node.clone(),
        addressed_to: "person".into(),
        raised_by: "approval".into(),
        needed: format!("an approval of call {call}, which appends to the Dataset {dataset}"),
        why: if untrusted {
            format!("an append acts on a Dataset, and {} has read untrusted content, which cannot authorise an act", a.node)
        } else {
            format!("an append acts on a Dataset, and {} makes its acts only once approved", a.node)
        },
        options: vec!["allow".into(), "deny".into()],
        waiting: vec![a.node.clone()],
        route: vec!["person".into()],
        deadline: None,
        on_expiry: None,
        default: None,
        names: Some(Names::of(call, Some(APPEND.into()), Some(digest))),
        attempt: Some(a.id.clone()),
        from,
        labels: None,
        text: None,
    };
    crate::questions::finish(d, &a.job, &mut q);
    let reason = format!("call {call}, an append, waits for an approval");
    Ok(ended(&runner::end(d, a, Ending::blocked(reason, vec![q.record()])).await))
}

/// On an allow, the append the attempt `a` asked for, made from the approved arguments (FS-220).
pub async fn allowed(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, digest: &str, from: Option<FromResponse>) -> Result<(), String> {
    let bytes = d.store.get(digest).map_err(|e| e.to_string())?.ok_or("the approved append is not in the store")?;
    let args: Value = serde_json::from_slice(&bytes).map_err(|e| format!("the approved append is not JSON: {e}"))?;
    let dataset = declared(d, a).map_err(|f| f.reason)?.ok_or("the node declares no appendsTo")?;
    make(d, a, call, &args, from, &dataset).await.map_err(|f| f.reason)?;
    Ok(())
}

// --- a node that appends its inputs (12.2, FS-953)

/// What a node declares to append its inputs itself, with no unit.
pub const EXECUTES: &str = "append";
pub const NODE_SHAPE: &str = "append-node-shape";
/// Why an append node with nothing to append fails, `capability`.
pub const NO_INPUT: &str = "no input to append";

/// Whether a node, as declared, appends its inputs itself.
pub fn is_node(decl: &Value) -> bool {
    decl["executes"] == EXECUTES
}

/// What admission refuses of a node that `executes: append` (FS-953): one that declares a
/// `program`, a `model`, `tools` or no `appendsTo`, `append-node-shape`, naming the node.
pub fn shape_reasons(nodes: &[Value]) -> Vec<String> {
    let mut out = Vec::new();
    for (i, node) in nodes.iter().enumerate().filter(|(_, n)| is_node(n)) {
        let name = node["name"].as_str().unwrap_or_default();
        let mut wrong: Vec<&str> = [("program", "a program"), ("model", "a model"), ("tools", "tools")]
            .into_iter()
            .filter(|(field, _)| node.get(*field).is_some_and(|v| !v.is_null()))
            .map(|(_, what)| what)
            .collect();
        if node["appendsTo"].as_str().is_none_or(str::is_empty) {
            wrong.push("no appendsTo");
        }
        if !wrong.is_empty() {
            out.push(format!(
                "/spec/nodes/{i}: {NODE_SHAPE}: the node {name} executes append and declares {}: an append node declares the Dataset it appends to, and nothing that runs",
                wrong.join(", ")
            ));
        }
    }
    out
}

/// Runs an append node's attempt: drome's own, with no unit and no claim, as a fuse's is.
pub fn spawn_node(d: &Arc<Drome>, a: Arc<Attempt>) {
    let d = d.clone();
    tokio::spawn(async move {
        if let Err(e) = run_node(&d, &a).await {
            d.log(format!("{}: its inputs could not be appended: {e}", a.id));
            let ending = Ending::fail(runner::CLASSIFIER_CLASS, "classifier", &format!("its inputs could not be appended: {e}"), vec![]);
            runner::end(&d, &a, ending).await;
        }
    });
}

/// The arguments of an append node's one append: each input as one item, by reference to its
/// digest, in the order the node was given them.
pub fn node_arguments(inputs: &[String]) -> Value {
    json!({"items": inputs.iter().map(|digest| json!({"reference": digest})).collect::<Vec<_>>()})
}

/// What an earlier attempt of the node came to with the same arguments: the append it made, by
/// its own call or once its approval was allowed; or, for an attempt started on the answer to
/// that approval, that it was denied.
fn made_before(d: &Drome, a: &Attempt, dataset: &str, arguments: &str) -> Result<Option<Result<(u64, Vec<u64>), String>>, String> {
    let e = |e: rusqlite::Error| e.to_string();
    let answered = a.recovery.as_ref().filter(|r| r.kind == "answer").map(|r| r.after.clone());
    for earlier in d.db.attempts(&a.job, &a.node).map_err(e)?.into_iter().filter(|x| x.attempt != a.id) {
        for row in d.db.calls(&a.job, &earlier.attempt).map_err(e)?.into_iter().filter(|c| c.target_name == APPEND && c.arguments == arguments) {
            if let Some(made) = d.db.appended(&stored_as(d, a, dataset)?, &format!("{}/{}", a.job, row.call)).map_err(e)? {
                return Ok(Some(Ok(made)));
            }
            if row.state == "closed" && answered.as_deref() == Some(earlier.attempt.as_str()) {
                return Ok(Some(Err(format!("the append {} was not allowed: {}", row.call, row.outcome.unwrap_or_default()))));
            }
        }
    }
    Ok(None)
}

async fn run_node(d: &Arc<Drome>, a: &Arc<Attempt>) -> Result<(), String> {
    let fault = |f: Fault| f.reason;
    if crate::gateway::is_cancelled(d, a).map_err(fault)? {
        runner::end(d, a, Ending::cancelled()).await;
        return Ok(());
    }
    let dataset = declared(d, a).map_err(fault)?.ok_or("its node is not an effect node that declares appendsTo")?;
    let inputs: Vec<String> = a.inputs.iter().map(|i| i.artifact.clone()).collect();
    if inputs.is_empty() {
        let reason = format!("{NO_INPUT}: {} appends its inputs to the Dataset {dataset}, and it has none", a.node);
        d.log(format!("{}: {reason}", a.id));
        runner::end(d, a, Ending::fail("capability", "structural", &reason, vec![])).await;
        return Ok(());
    }
    // Each input is read by the attempt, as any read is: fenced by its labels, and recorded.
    for digest in &inputs {
        if crate::unit_api::read_fence(d, a, digest).await.map_err(fault)?.is_some() {
            return Ok(());
        }
        crate::unit_api::read_input(d, a, digest).await.map_err(fault)?;
    }
    let args = node_arguments(&inputs);
    let digest = canon::sha256(&canon::to_vec(&args));
    let made = match made_before(d, a, &dataset, &digest)? {
        Some(Ok(made)) => made,
        Some(Err(denied)) => {
            runner::end(d, a, Ending::denied(denied, vec![], vec![])).await;
            return Ok(());
        }
        None => {
            let call = format!("{}-c1", a.id);
            // An effect, held as its approval says: it asks first under an approval mode, or once
            // the attempt has read anything untrusted (FS-320, FS-165).
            let read = crate::labels::of_attempt(d, a, &[])?;
            if read.untrusted || a.decl["approval"]["mode"].is_string() {
                wait_for_approval(d, a, &call, &args, None, &dataset, read.untrusted).await.map_err(fault)?;
                return Ok(());
            }
            let told = make(d, a, &call, &args, None, &dataset).await.map_err(fault)?;
            match d.db.appended(&stored_as(d, a, &dataset)?, &format!("{}/{call}", a.job)).map_err(|e| e.to_string())? {
                Some(made) => made,
                None => {
                    let reason = format!("its inputs were not appended to the Dataset {dataset}: {}", canon::to_string(&told));
                    runner::end(d, a, Ending::fail("capability", "structural", &reason, vec![])).await;
                    return Ok(());
                }
            }
        }
    };
    // Its output says what it appended (FS-953), and is published as any output is.
    let output = d.store.put(&canon::to_vec(&json!({"dataset": dataset, "version": made.0, "items": made.1}))).map_err(|e| e.to_string())?;
    crate::labels::stored(d, a, &[&output])?;
    d.db.append(&a.job, "", &[Emitted { attempt: a.id.clone(), output: output.clone() }.record()]).map_err(|e| e.to_string())?;
    a.emitted.store(true, std::sync::atomic::Ordering::SeqCst);
    d.log(format!("{}: appended {} inputs to {dataset}, version {}, with no unit; it hands over {output}", a.id, made.1.len(), made.0));
    d.seams.published(&a.job, &a.job_name, &a.node, 1);
    crate::checker::publish(d.clone(), a.clone(), output).await;
    Ok(())
}

/// The redelivery seam: the settled call `call` of `drome_append` handed to drome's handling of an
/// append again, under the same call id, as a second delivery would be. Appends no record; answers
/// the call's settlement result. None if `call` is not a settled append.
#[cfg(feature = "test-seams")]
pub fn redeliver(d: &Arc<Drome>, job: &str, call: &str) -> Result<Option<Value>, String> {
    let Some(row) = d.db.call(job, call).map_err(|e| e.to_string())? else { return Ok(None) };
    if row.target_name != APPEND || row.state != "settled" {
        return Ok(None);
    }
    let started = d.db.records_where(job, AttemptStarted::KIND, "attempt", &row.attempt).map_err(|e| e.to_string())?;
    let node = started.first().and_then(|(_, _, b)| b["node"].as_str().map(str::to_string)).ok_or("the append's attempt has no start")?;
    let a = runner::attempt_of(d, job, &node, &row.attempt)?;
    let Some(dataset) = declared(d, &a).map_err(|f| f.reason)? else { return Ok(None) };
    let bytes = d.store.get(&row.arguments).map_err(|e| e.to_string())?.ok_or("the append's arguments are not in the store")?;
    let args: Value = serde_json::from_slice(&bytes).map_err(|e| format!("the append's arguments are not JSON: {e}"))?;
    match handle(d, &a, call, &args, &dataset)? {
        Ok(result) => Ok(Some(result)),
        Err(_) => Ok(None),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn db() -> (tempfile::TempDir, Db) {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        (dir, db)
    }

    fn by(call: &str) -> Value {
        json!({"append": {"job": "j1", "node": "ap1", "attempt": "a1", "call": call}})
    }

    #[test]
    fn every_addition_is_the_next_version_and_the_old_ones_stay() {
        let (_dir, db) = db();
        assert_eq!(db.dataset_version("ds").unwrap(), 0);
        assert_eq!(db.import("ds", 1, "d1", "owner").unwrap(), (1, 1));
        let made = db.append_items("ds", &[("d2".into(), None)], &by("c1"), "j1/c1").unwrap().unwrap();
        assert_eq!(made, (2, vec![2]));
        let made = db.append_items("ds", &[("d3".into(), None), ("d4".into(), None)], &by("c2"), "j1/c2").unwrap().unwrap();
        assert_eq!(made, (3, vec![3, 4]));
        assert_eq!(db.dataset_items_at("ds", Some(1)).unwrap(), vec!["d1"]);
        assert_eq!(db.dataset_items_at("ds", Some(2)).unwrap(), vec!["d1", "d2"]);
        assert_eq!(db.dataset_items("ds").unwrap(), vec!["d1", "d2", "d3", "d4"]);
        let series = db.dataset_series("ds").unwrap();
        assert_eq!(series.iter().map(|s| (s.version, s.added.clone())).collect::<Vec<_>>(), vec![(1, vec![1]), (2, vec![2]), (3, vec![3, 4])]);
        assert_eq!(series[0].by, json!({"import": "owner"}));
        assert_eq!(series[2].by, by("c2"));
    }

    #[test]
    fn a_call_applied_already_adds_nothing() {
        let (_dir, db) = db();
        db.import("ds", 1, "d1", "owner").unwrap();
        let first = db.append_items("ds", &[("d2".into(), None), ("d3".into(), None)], &by("c1"), "j1/c1").unwrap().unwrap();
        let again = db.append_items("ds", &[("d2".into(), None), ("d3".into(), None)], &by("c1"), "j1/c1").unwrap().unwrap();
        assert_eq!(first, again);
        assert_eq!(db.dataset_version("ds").unwrap(), 2);
        assert_eq!(db.dataset_items("ds").unwrap().len(), 3);
        assert_eq!(db.appended("ds", "j1/c1").unwrap(), Some((2, vec![2, 3])));
        assert_eq!(db.appended("ds", "j1/c2").unwrap(), None);
    }

    #[test]
    fn a_correction_names_what_it_supersedes_and_the_old_item_stays() {
        let (_dir, db) = db();
        db.import("ds", 1, "d1", "owner").unwrap();
        let before = db.dataset_item("ds", 1).unwrap().unwrap();
        db.append_items("ds", &[("d2".into(), Some(1))], &by("c1"), "j1/c1").unwrap().unwrap();
        assert_eq!(db.dataset_item("ds", 1).unwrap().unwrap(), before);
        let fix = db.dataset_item("ds", 2).unwrap().unwrap();
        assert_eq!((fix.supersedes, fix.version), (Some(1), 2));
        let refused = db.append_items("ds", &[("d3".into(), Some(9))], &by("c2"), "j1/c2").unwrap();
        assert!(refused.unwrap_err().starts_with("unknown-item"));
        assert_eq!(db.dataset_version("ds").unwrap(), 2, "a refused append adds no version");
    }

    #[test]
    fn the_series_survives_a_reopen() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("d.db");
        {
            let db = Db::open(&path).unwrap();
            db.import("ds", 1, "d1", "owner").unwrap();
            db.append_items("ds", &[("d2".into(), None)], &by("c1"), "j1/c1").unwrap().unwrap();
        }
        let db = Db::open(&path).unwrap();
        assert_eq!(db.dataset_version("ds").unwrap(), 2);
        assert_eq!(db.appended("ds", "j1/c1").unwrap(), Some((2, vec![2])));
        assert_eq!(db.append_items("ds", &[("d2".into(), None)], &by("c1"), "j1/c1").unwrap().unwrap(), (2, vec![2]));
    }

    proptest::proptest! {
        #![proptest_config(proptest::prelude::ProptestConfig::with_cases(32))]
        /// Any run of imports and appends, each append delivered once or twice, and the database
        /// reopened at any point: one version per addition, each holding every item of the one
        /// before, and every earlier version as it was.
        #[test]
        fn a_series_only_grows_once_per_call(
            steps in proptest::collection::vec((0u8..2, 1usize..4, proptest::bool::ANY), 1..12),
            reopen in 0usize..12,
        ) {
            let dir = tempfile::tempdir().unwrap();
            let path = dir.path().join("d.db");
            let mut db = Db::open(&path).unwrap();
            let mut expected: Vec<Vec<String>> = vec![vec![]];
            for (k, (kind, count, twice)) in steps.iter().enumerate() {
                if k == reopen {
                    drop(db);
                    db = Db::open(&path).unwrap();
                }
                let mut now = expected.last().unwrap().clone();
                if *kind == 0 {
                    let digest = format!("i{k}");
                    db.import("ds", 1, &digest, "owner").unwrap();
                    now.push(digest);
                } else {
                    let items: Vec<(String, Option<u64>)> = (0..*count).map(|j| (format!("a{k}-{j}"), None)).collect();
                    let key = format!("j1/c{k}");
                    let first = db.append_items("ds", &items, &by(&key), &key).unwrap().unwrap();
                    if *twice {
                        proptest::prop_assert_eq!(db.append_items("ds", &items, &by(&key), &key).unwrap().unwrap(), first.clone());
                    }
                    proptest::prop_assert_eq!(first.0, expected.len() as u64);
                    now.extend(items.into_iter().map(|(d, _)| d));
                }
                expected.push(now);
            }
            proptest::prop_assert_eq!(db.dataset_version("ds").unwrap(), (expected.len() - 1) as u64);
            for (v, items) in expected.iter().enumerate() {
                proptest::prop_assert_eq!(&db.dataset_items_at("ds", Some(v as u64)).unwrap(), items);
            }
        }
    }

    #[test]
    fn an_append_node_declares_its_dataset_and_nothing_that_runs() {
        let node = |more: Value| {
            let mut n = json!({"name": "ap1", "executes": "append", "touches": "effect", "appendsTo": "ds", "inputs": [{"from": "text"}]});
            for (k, v) in more.as_object().unwrap() {
                n[k] = v.clone();
            }
            n
        };
        assert!(shape_reasons(&[node(json!({}))]).is_empty());
        for (more, what) in [
            (json!({"program": {"image": "i", "command": ["c"]}}), "a program"),
            (json!({"model": "tm"}), "a model"),
            (json!({"tools": []}), "tools"),
            (json!({"appendsTo": null}), "no appendsTo"),
        ] {
            let r = shape_reasons(&[json!({"name": "n0", "executes": "program"}), node(more)]);
            assert!(r.len() == 1 && r[0].starts_with("/spec/nodes/1: append-node-shape") && r[0].contains("ap1") && r[0].contains(what), "{r:?}");
        }
        // Any other node is another rule's.
        assert!(shape_reasons(&[json!({"name": "n1", "executes": "program", "appendsTo": "ds", "program": {"image": "i"}})]).is_empty());
        assert_eq!(node_arguments(&["d1".into(), "d2".into()]), json!({"items": [{"reference": "d1"}, {"reference": "d2"}]}));
        assert_eq!(items_of(&node_arguments(&["d1".into()])).unwrap().len(), 1);
    }

    #[test]
    fn items_are_content_or_references() {
        assert!(items_of(&json!({"items": []})).is_err());
        assert!(items_of(&json!({})).is_err());
        assert!(items_of(&json!({"items": [{"content": "a", "reference": "b"}]})).is_err());
        assert!(items_of(&json!({"items": [{"content": "a", "supersedes": "x"}]})).is_err());
        let got = items_of(&json!({"items": [{"content": "a"}, {"reference": "b", "supersedes": 1}]})).unwrap();
        assert_eq!(got.len(), 2);
        assert_eq!(got[1].1, Some(1));
    }

    #[test]
    fn appends_to_is_refused_for_a_derivation_shared_or_an_unknown_dataset() {
        let (_dir, db) = db();
        let ds = |n: &str| json!({"kind": "Dataset", "metadata": {"name": n, "version": 1}, "spec": {}});
        db.register_in(crate::db::DEFAULT, "Dataset", "ds", Some(1), &ds("ds"), "owner").unwrap();
        db.register_in(crate::db::SHARED, "Dataset", "sh", Some(1), &ds("sh"), "owner").unwrap();
        let node = |to: &str| json!({"name": "ap1", "touches": "effect", "appendsTo": to});
        assert!(admission_reasons(&db, crate::db::DEFAULT, 0, &node("ds"), true).is_empty());
        let r = admission_reasons(&db, crate::db::DEFAULT, 0, &node("ds"), false);
        assert!(r.len() == 1 && r[0].contains("appends-not-effect") && r[0].contains("ap1"), "{r:?}");
        let r = admission_reasons(&db, crate::db::DEFAULT, 0, &node("sh"), true);
        assert!(r.len() == 1 && r[0].contains("shared-read-only"), "{r:?}");
        let r = admission_reasons(&db, crate::db::DEFAULT, 0, &node("nothing"), true);
        assert!(r.len() == 1 && r[0].contains("nothing"), "{r:?}");
        let r = admission_reasons(&db, crate::db::DEFAULT, 0, &node("pb/ds"), true);
        assert!(r.len() == 1 && r[0].contains("other-project"), "{r:?}");
        assert!(admission_reasons(&db, crate::db::DEFAULT, 0, &json!({"name": "n"}), false).is_empty());
    }
}
