// SPDX-License-Identifier: Apache-2.0

//! A node's several outputs (ARCHITECTURE.md, "drome's API, from area 2.6"; FUNCTIONAL-SPECS.md,
//! 2.6, FS-665 to FS-676), and a node that amends its last output (ARCHITECTURE.md, "drome's API,
//! from area 2.7"; 2.7, FS-677 to FS-681).
//!
//! - **Declared beside the final answer.** A node's `outputs` name each one item, with its own
//!   Checks and labels, and, on an agent granted a sandbox Tool, the `file` it is published from.
//!   Admission refuses a repeated name, `answer`, a `file` where no sandbox holds files and none
//!   where one does (`output-declaration`), a label lower than the node's known reads give, and an
//!   input naming an output its producer does not declare.
//! - **Held by the attempt.** An agent publishes one with drome's `drome_publish`, from its file in
//!   the sandbox unit's working directory or, with no sandbox, as content; a program with
//!   `drome-output`, through its socket. Each is stored and recorded `held`, the latest of a name
//!   replacing the earlier, referenced by nothing a reader may read.
//! - **Judged after the attempt, published together.** Once the final answer is handed over,
//!   every declared output must be held (`output-missing`); each is judged by its own Checks and
//!   the final answer by the node's contract; then all are published in one append, or none
//!   (checker.rs).
//! - **Amending.** An agent node declaring `recovery.amend` reads, in each new attempt's first
//!   request, the outputs of its most recent attempt that handed any over; after an input
//!   changed, which one; and in a sandbox, finds its named outputs back at their files.
use std::collections::{BTreeMap, BTreeSet};
use std::sync::Arc;

use serde_json::{Value, json};

use crate::Drome;
use crate::canon;
use crate::db::Db;
use crate::labels::Labels;
use crate::records::*;
use crate::runner::{self, Attempt};
use crate::unit_api::Fault;

/// drome's own tool an agent publishes a named output with (FS-666).
pub const PUBLISH: &str = "drome_publish";
/// The name that means a node's final answer, which no named output may take (FS-665).
pub const ANSWER: &str = "answer";
/// Admission's refusal of an output's declaration (FS-665).
pub const DECLARATION: &str = "output-declaration";
/// A publish of a name the node does not declare, or from a node that declares none (FS-666).
pub const NOT_DECLARED: &str = "output-not-declared";
/// A publish whose file is not in the sandbox (FS-667).
pub const FILE_MISSING: &str = "output-file-missing";
/// An attempt that ended without every declared output (FS-670).
pub const MISSING: &str = "output-missing";
/// Admission's refusal of `amend` on a program node (FS-677).
pub const AMEND_ON_PROGRAM: &str = "amend-on-program";
/// How a new attempt of an amending node reads its last outputs (2.7, FS-678).
pub const LAST_OUTPUT: &str = "last-output";

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// One named output, as its node declares it (FS-665).
#[derive(Clone, Debug, PartialEq)]
pub struct Declared {
    pub name: String,
    /// For an agent granted a sandbox Tool: the path it is published from, relative to the
    /// sandbox unit's working directory.
    pub file: Option<String>,
    pub checks: Vec<String>,
    /// The restrictions it adds to its attempt's labels (FS-673).
    pub labels: Value,
    /// Whether the attempt may end without handing it over: then it is absent (2.8, FS-698).
    pub optional: bool,
}

/// The named outputs `decl` declares, in its order.
pub fn declared(decl: &Value) -> Vec<Declared> {
    decl["outputs"]
        .as_array()
        .into_iter()
        .flatten()
        .map(|o| Declared {
            name: o["name"].as_str().unwrap_or_default().to_string(),
            file: o["file"].as_str().map(str::to_string),
            checks: o["checks"].as_array().into_iter().flatten().filter_map(|c| c.as_str().map(str::to_string)).collect(),
            labels: o["labels"].clone(),
            optional: o["optional"] == true,
        })
        .collect()
}

/// Whether the node declares `amend` (2.7): an agent's alone, admission sees to that (FS-677).
pub fn amends(decl: &Value) -> bool {
    decl["recovery"]["amend"] == true && decl["executes"] != "program"
}

/// Whether a Tool's spec is a sandbox Tool's: one that holds files (1.13, 1.15).
pub fn is_sandbox(spec: &Value) -> bool {
    spec["sandbox"].is_object()
}

/// The attempt's sandbox Tool, if it is granted one.
fn sandbox_tool(a: &Attempt) -> Option<&runner::Resolved> {
    a.tools.iter().find(|t| is_sandbox(&t.spec))
}

// --- admission

/// A refusal admission gives as an object, so that it names its node and output as values
/// (ARCHITECTURE.md, "drome's API, from area 2.6"): `{"code", "node", "output", "reason"}`.
fn refusal(code: &str, node: &str, output: Option<&str>, reason: String) -> String {
    let mut r = json!({"code": code, "node": node, "reason": reason});
    if let Some(o) = output {
        r["output"] = json!(o);
    }
    canon::to_string(&r)
}

/// The labels a declaration adds, as `Labels`: each dimension it leaves out the least restrictive,
/// so that a join adds only what it names (FS-673).
fn added(v: &Value) -> Labels {
    let mut l = Labels::public();
    if let Some(level) = v["confidentiality"]["level"].as_str().filter(|l| crate::labels::LEVELS.contains(l)) {
        l.level = level.into();
    }
    if let Some(p) = v["confidentiality"]["principal"].as_str() {
        l.principals.insert(p.into());
    }
    for u in v["use"].as_array().into_iter().flatten().filter_map(|u| u.as_str()) {
        l.uses.insert(u.into());
    }
    if let Some(u) = v["use"].as_str() {
        l.uses.insert(u.into());
    }
    l.untrusted = v["integrity"] == "untrusted";
    l
}

/// The labels a named output is published with: its attempt's, made more restrictive by those it
/// declares (FS-673).
pub fn labels_of(attempt: &Labels, declared: &Value) -> Labels {
    attempt.join(&added(declared))
}

/// What admission refuses of the outputs node `i` declares (FS-665, FS-673) and of its `amend`
/// (FS-677): `sandbox` is whether it is granted a sandbox Tool. A label it declares is checked
/// against what admission knows the node reads, its Datasets; an attempt's other reads only add
/// to it.
pub fn admission_reasons(db: &Db, project: &str, i: usize, node: &Value, sandbox: bool) -> Vec<String> {
    let name = node["name"].as_str().unwrap_or_default();
    let mut out = Vec::new();
    if node["executes"] == "program" && node["recovery"]["amend"] == true {
        out.push(refusal(
            AMEND_ON_PROGRAM,
            name,
            None,
            format!("/spec/nodes/{i}/recovery/amend: {AMEND_ON_PROGRAM}: {name} is a program node, and only an agent node may amend its last output; a program carries what it needs in its checkpoint"),
        ));
    }
    let agent = node["executes"] != "program";
    let mut seen = BTreeSet::new();
    let mut floor = Labels::public();
    for ds in node["inputs"].as_array().into_iter().flatten().filter_map(|i| i["dataset"].as_str()) {
        if let Ok(l) = crate::labels::dataset_input(db, project, ds) {
            floor = floor.join(&l);
        }
    }
    for (j, o) in declared(node).iter().enumerate() {
        let at = format!("/spec/nodes/{i}/outputs/{j}");
        let refuse = |why: String| refusal(DECLARATION, name, Some(&o.name), format!("{at}: {DECLARATION}: {why}"));
        if !seen.insert(o.name.clone()) {
            out.push(refuse(format!("{name} declares the output {} twice", o.name)));
        }
        if o.name == ANSWER {
            out.push(refuse(format!("{ANSWER} names {name}'s final answer, and no output may take it")));
        }
        match (&o.file, agent && sandbox) {
            (Some(_), false) => out.push(refuse(format!(
                "{name} declares a file for the output {}, and is no agent granted a sandbox Tool, where files are",
                o.name
            ))),
            (None, true) => out.push(refuse(format!(
                "{name} is granted a sandbox Tool, so the output {} is published from a file, and it declares none",
                o.name
            ))),
            _ => {}
        }
        for (k, c) in o.checks.iter().enumerate() {
            if let Err(e) = crate::admission::resolve(db, project, "Check", c) {
                out.push(format!("{at}/checks/{k}: {e}"));
            }
        }
        if !o.labels.is_null() {
            let declared = added(&o.labels);
            let lower = o.labels["confidentiality"]["level"].is_string() && rank(&declared.level) < rank(&floor.level)
                || o.labels["integrity"] == "trusted" && floor.untrusted;
            if lower {
                out.push(refusal(
                    "labels-lowered",
                    name,
                    Some(&o.name),
                    format!(
                        "{at}/labels: {name} declares the output {} less restrictive than what it reads gives it ({}): an output's labels only add restrictions",
                        o.name,
                        canon::to_string(&floor.to_json())
                    ),
                ));
            }
        }
    }
    out
}

fn rank(level: &str) -> usize {
    crate::labels::LEVELS.iter().position(|l| *l == level).unwrap_or(0)
}

/// What admission refuses of an input naming an output (FS-672): one its producer does not
/// declare, as an edge to nothing (FS-131).
pub fn input_reasons(nodes: &[Value]) -> Vec<String> {
    let mut out = Vec::new();
    for (i, node) in nodes.iter().enumerate() {
        let name = node["name"].as_str().unwrap_or_default();
        for (j, input) in node["inputs"].as_array().into_iter().flatten().enumerate() {
            let (Some(from), Some(output)) = (input["from"].as_str(), input["output"].as_str()) else { continue };
            let Some(producer) = nodes.iter().find(|n| n["name"] == from) else { continue };
            if !declared(producer).iter().any(|o| o.name == output) {
                out.push(format!(
                    "/spec/nodes/{i}/inputs/{j}/output: {name} reads the output {output} of {from}, which {from} does not declare"
                ));
            }
        }
    }
    out
}

// --- what an attempt holds

/// The named outputs `attempt` holds: each name's latest `held` record, its digest and size.
pub fn held(d: &Drome, job: &str, attempt: &str) -> Result<BTreeMap<String, (String, u64)>, String> {
    let mut out = BTreeMap::new();
    for (_, _, b) in d.db.records_where(job, Held::KIND, "attempt", attempt).map_err(err)? {
        if let Ok(h) = serde_json::from_value::<Held>(b) {
            out.insert(h.name, (h.artifact, h.bytes));
        }
    }
    Ok(out)
}

/// Stores `bytes` as the attempt's output `name`, labelled from what it read, and records it held.
async fn hold(d: &Arc<Drome>, a: &Arc<Attempt>, name: &str, digest: String, bytes: u64) -> Result<Value, Fault> {
    crate::labels::stored(d, a, &[&digest]).map_err(|e| Fault::internal(&e))?;
    let rec = Held { attempt: a.id.clone(), name: name.into(), artifact: digest.clone(), bytes };
    if let Err(e) = d.db.append(&a.job, "", &[rec.record()]) {
        return Err(Fault::log_refused(d, a, e).await);
    }
    Ok(json!({"name": name, "digest": digest, "bytes": bytes}))
}

/// Why `name` is not an output the attempt may publish, if it is not.
fn not_declared(a: &Attempt, name: &str) -> Option<String> {
    let names: Vec<String> = declared(&a.decl).into_iter().map(|o| o.name).collect();
    if a.resolves.is_some() || a.role.is_some() || names.is_empty() {
        return Some(format!("{NOT_DECLARED}: {} declares no outputs, so it publishes none", a.node));
    }
    if !names.iter().any(|n| n == name) {
        return Some(format!("{NOT_DECLARED}: {} declares no output {name}; it declares {}", a.node, names.join(", ")));
    }
    None
}

/// The definition of `drome_publish` the attempt's model requests carry, if it is offered one: to
/// an agent node that declares outputs alone (FS-666), as drome's act tools are offered (FS-388).
pub fn definition(a: &Attempt) -> Option<(String, Value)> {
    if a.resolves.is_some() || a.role.is_some() {
        return None;
    }
    let names: Vec<String> = declared(&a.decl).into_iter().map(|o| o.name).collect();
    if names.is_empty() {
        return None;
    }
    let name = json!({"type": "string", "enum": names, "description": "the output's name"});
    Some(if sandbox_tool(a).is_some() {
        (
            "Publish one of this node's outputs by its name: drome takes the file that output declares from your sandbox's working directory, as it is now. Write and check the file first. Every output is required, and a later publish of a name replaces the earlier.".into(),
            json!({"type": "object", "properties": {"name": name}, "required": ["name"]}),
        )
    } else {
        (
            "Publish one of this node's outputs by its name, with its content. Every output is required, and a later publish of a name replaces the earlier.".into(),
            json!({
                "type": "object",
                "properties": {"name": name, "content": {"type": "string", "description": "the output's whole content"}},
                "required": ["name", "content"],
            }),
        )
    })
}

/// A model's call of `drome_publish` (FS-666 to FS-668): a read, never an act, recorded as drome's
/// own tools' calls are. With a sandbox, drome reads the output's file from the attempt's sandbox
/// unit; with none, it takes the content. A refusal is the call's result, an error, and the
/// attempt goes on.
pub async fn call(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, arguments: Result<Value, String>, from: Option<FromResponse>) -> Result<Value, Fault> {
    let args = arguments.clone().unwrap_or(Value::Null);
    let refuse = |code: &str, message: String, extra: Value| {
        let mut e = json!({"error": {"code": code, "message": message}});
        if let Value::Object(m) = extra {
            for (k, v) in m {
                e["error"][k] = v;
            }
        }
        e
    };
    let name = args["name"].as_str().unwrap_or_default().to_string();
    let answer = match (&arguments, not_declared(a, &name)) {
        (Err(e), _) => Err(refuse("bad-arguments", e.clone(), Value::Null)),
        (_, Some(why)) => Err(refuse(NOT_DECLARED, why, json!({"name": name}))),
        _ => match declared(&a.decl).into_iter().find(|o| o.name == name).and_then(|o| o.file).filter(|_| sandbox_tool(a).is_some()) {
            Some(file) => match from_sandbox(d, a, &file).await {
                Ok(Some(stored)) => Ok(stored),
                Ok(None) => Err(refuse(FILE_MISSING, format!("{FILE_MISSING}: there is no file {file} in your sandbox's working directory to publish as {name}"), json!({"path": file}))),
                Err(e) => Err(refuse("output-file-unreadable", format!("{file} could not be read from your sandbox: {e}"), json!({"path": file}))),
            },
            None => match args["content"].as_str() {
                Some(text) => Ok((d.store.put(text.as_bytes()).map_err(Fault::io)?, text.len() as u64)),
                None => Err(refuse("bad-arguments", format!("{} has no sandbox, so {PUBLISH} takes the output's content", a.node), Value::Null)),
            },
        },
    };
    let (text, is_error) = match answer {
        Ok((digest, bytes)) => {
            let told = hold(d, a, &name, digest, bytes).await?;
            (canon::to_string(&told), false)
        }
        Err(e) => (canon::to_string(&e), true),
    };
    let arguments = arguments.unwrap_or(Value::Null);
    crate::proxy::own_record(d, a, call, PUBLISH, &arguments, from, &text, is_error).await?;
    let result = serde_json::from_str::<Value>(&text).unwrap_or(Value::String(text));
    Ok(crate::proxy::own_told(a, call, is_error, result))
}

/// `file` in the attempt's sandbox unit, stored as it is read and never held whole (FS-727): its
/// digest and size, or None when there is no such file, or no sandbox unit yet, since nothing has
/// run there.
async fn from_sandbox(d: &Arc<Drome>, a: &Arc<Attempt>, file: &str) -> Result<Option<(String, u64)>, String> {
    let Some(unit) = a.sandbox.lock().await.clone() else { return Ok(None) };
    let exec = format!("{}-o{:04x}", a.id, rand::random::<u16>());
    let command = vec![crate::units::PAUSE_PATH.to_string(), "read".into(), file.to_string()];
    let to = d.clone();
    let store = move |f: std::fs::File| to.store.put_reader(crate::sandbox::blocking(f)?);
    let (status, out, errs) = crate::sandbox::run_with(d, &unit, &exec, &command, Box::new(std::io::empty()), store).await?;
    match status {
        0 => Ok(Some(out)),
        1 => Ok(None),
        _ => Err(String::from_utf8_lossy(&errs).trim().to_string()),
    }
}

/// A program's `drome-output <name> <file>` (FS-669): `POST /v1/output?name=<name>` with the
/// file's bytes, stored as they arrive. A name the node does not declare is refused 404
/// `output-not-declared`, naming it, and nothing is held.
pub async fn from_program(d: &Arc<Drome>, a: &Arc<Attempt>, name: &str, body: axum::body::Body) -> Result<Value, Fault> {
    if let Some(why) = not_declared(a, name) {
        // What the program sent is read to its end and dropped.
        let _ = axum::body::to_bytes(body, usize::MAX).await;
        return Err(Fault { status: axum::http::StatusCode::NOT_FOUND, error: NOT_DECLARED, reason: why });
    }
    let digest = d.store.put_stream(body).await.map_err(Fault::incoming)?;
    let bytes = d.store.file(&digest).ok().flatten().map(|(_, n)| n).unwrap_or(0);
    hold(d, a, name, digest, bytes).await
}

/// A program's `drome-output answer <file>` (5.23, FS-687): `POST /v1/output?name=answer` with
/// the file's bytes, stored as they arrive and held under `answer`, a later one replacing it. It is
/// handed over as the final answer when the program exits 0 having handed over none of its own
/// (`held_answer`); it is never a named output, since no node may declare `answer`.
pub async fn answer_from_program(d: &Arc<Drome>, a: &Arc<Attempt>, body: axum::body::Body) -> Result<Value, Fault> {
    let digest = d.store.put_stream(body).await.map_err(Fault::incoming)?;
    let bytes = d.store.file(&digest).ok().flatten().map(|(_, n)| n).unwrap_or(0);
    hold(d, a, ANSWER, digest, bytes).await
}

/// The digest of the final answer the attempt holds from `drome-output answer`, the latest, if any.
pub fn held_answer(d: &Drome, job: &str, attempt: &str) -> Result<Option<String>, String> {
    Ok(held(d, job, attempt)?.remove(ANSWER).map(|(digest, _)| digest))
}

/// The outputs the attempt declares and does not hold, in its order (FS-670).
pub fn missing(decl: &Value, held: &BTreeMap<String, (String, u64)>) -> Vec<String> {
    declared(decl).into_iter().filter(|o| !o.optional).map(|o| o.name).filter(|n| !held.contains_key(n)).collect()
}

/// The optional named outputs `decl` declares that `held` lacks: each absent (2.8, FS-698).
pub fn absent(decl: &Value, held: &BTreeMap<String, (String, u64)>) -> Vec<String> {
    declared(decl).into_iter().filter(|o| o.optional && !held.contains_key(&o.name)).map(|o| o.name).collect()
}

/// Whether the node `producer` is recorded `skipped` (2.8, FS-699).
pub fn is_skipped(d: &Drome, job: &str, producer: &str) -> Result<bool, String> {
    Ok(d.db.node(job, producer).map_err(err)?.is_some_and(|n| n.state == "skipped"))
}

/// The outputs the publication of `attempt`'s final answer lists absent (FS-698).
pub fn absent_of(d: &Drome, job: &str, attempt: &str) -> Result<Vec<String>, String> {
    Ok(d.db
        .records_where(job, Publication::KIND, "attempt", attempt)
        .map_err(err)?
        .into_iter()
        .filter(|(_, _, b)| b["output"].is_null())
        .flat_map(|(_, _, b)| b["absent"].as_array().cloned().unwrap_or_default())
        .filter_map(|v| v.as_str().map(str::to_string))
        .collect())
}

// --- what a node has published

/// The named outputs the attempt `attempt` published, by name: `{"digest", "labels"}`.
pub fn published_by(d: &Drome, job: &str, attempt: &str) -> Result<BTreeMap<String, Value>, String> {
    let mut out = BTreeMap::new();
    for (_, _, b) in d.db.records_where(job, Publication::KIND, "attempt", attempt).map_err(err)? {
        if let Some(name) = b["output"].as_str() {
            out.insert(name.to_string(), json!({"digest": b["artifact"], "labels": b["labels"]}));
        }
    }
    Ok(out)
}

/// The node's current named outputs, those its current final answer was published with (FS-671),
/// as `GET /v0/jobs/<job>` gives them: `{<name>: {"digest", "labels"}}`.
pub fn current(d: &Drome, job: &str, node: &str) -> Result<BTreeMap<String, Value>, String> {
    match crate::staleness::current_output(d, job, node)? {
        Some((_, attempt)) => published_by(d, job, &attempt),
        None => Ok(BTreeMap::new()),
    }
}

/// The digest of the node's current `output`, or of its final answer when `output` is none.
pub fn current_of(d: &Drome, job: &str, node: &str, output: Option<&str>) -> Result<Option<String>, String> {
    let Some((answer, attempt)) = crate::staleness::current_output(d, job, node)? else { return Ok(None) };
    match output {
        None => Ok(Some(answer)),
        Some(o) => Ok(published_by(d, job, &attempt)?.get(o).and_then(|v| v["digest"].as_str().map(str::to_string))),
    }
}

/// The ready inputs of a node reading named outputs (FS-672): one per input `{from, output}` it
/// declares, the producer's current output of that name, published with its current final answer.
/// None while a producer has published none.
pub fn ready_inputs(d: &Drome, job: &str, decl: &Value, absent: &mut Vec<String>) -> Result<Option<Vec<ReadyInput>>, String> {
    let mut out = Vec::new();
    for input in decl["inputs"].as_array().into_iter().flatten() {
        let (Some(from), Some(output)) = (input["from"].as_str(), input["output"].as_str()) else { continue };
        // A skipped producer's outputs will never exist: settled, absent (2.8, FS-699).
        if is_skipped(d, job, from)? {
            absent.push(format!("{from}/{output}"));
            continue;
        }
        let Some((_, attempt)) = crate::staleness::current_output(d, job, from)? else { return Ok(None) };
        let named = published_by(d, job, &attempt)?;
        let Some(digest) = named.get(output).and_then(|v| v["digest"].as_str()) else {
            // One its producer's publication lists absent is settled too (FS-699).
            if absent_of(d, job, &attempt)?.iter().any(|a| a == output) {
                absent.push(format!("{from}/{output}"));
                continue;
            }
            return Ok(None);
        };
        out.push(ReadyInput {
            from: from.into(),
            artifact: digest.into(),
            produced_by: Some(attempt),
            reused: Some(true),
            dataset: None,
            branch: None,
            attempt: None,
            earlier_round: None,
            round: None,
            import: None,
            version: None,
            model: None,
            item: None,
            path: None,
            supersedes: None,
            generation: None,
            output: Some(output.into()),
        });
    }
    Ok(Some(out))
}

/// Whether the node reads `from`'s final answer: an input `{from}` with no output, or `from` as a
/// fuse, a carrier's source, or an earlier round's consultation, none of which names an output.
pub fn reads_answer(decl: &Value, from: &str) -> bool {
    let inputs: Vec<&Value> = decl["inputs"].as_array().into_iter().flatten().filter(|i| i["from"] == from).collect();
    inputs.is_empty() || inputs.iter().any(|i| i.get("output").is_none_or(Value::is_null))
}

// --- amending (2.7)

/// The node's last outputs (FS-678, FS-679): those of its most recent attempt before `a` that
/// handed any over — its final answer, as `answer`, and its named outputs — whether they were then
/// published or failed a Check. The attempt, and each output's name and digest, the final answer
/// first.
pub fn last_outputs(d: &Drome, a: &Attempt) -> Result<Option<(String, Vec<(String, String)>)>, String> {
    let mut attempts = d.db.attempts(&a.job, &a.node).map_err(err)?;
    attempts.retain(|x| x.attempt != a.id && x.branch == a.branch);
    for past in attempts.iter().rev() {
        let mut items = Vec::new();
        let emitted = d.db.records_where(&a.job, Emitted::KIND, "attempt", &past.attempt).map_err(err)?;
        if let Some(digest) = emitted.last().and_then(|(_, _, b)| b["output"].as_str()) {
            items.push((ANSWER.to_string(), digest.to_string()));
        }
        let held = held(d, &a.job, &past.attempt)?;
        let order = declared(&a.decl);
        for o in &order {
            if let Some((digest, _)) = held.get(&o.name) {
                items.push((o.name.clone(), digest.clone()));
            }
        }
        if !items.is_empty() {
            return Ok(Some((past.attempt.clone(), items)));
        }
    }
    Ok(None)
}

/// The inputs `past` read, as the node's `ready` record stood when it started.
fn inputs_at(d: &Drome, job: &str, node: &str, past: &str) -> Result<Vec<ReadyInput>, String> {
    let started = d.db.seq_of(job, AttemptStarted::KIND, "attempt", past).map_err(err)?.unwrap_or(i64::MAX);
    let readies = d.db.records_where(job, Ready::KIND, "node", node).map_err(err)?;
    Ok(readies
        .into_iter()
        .filter(|(seq, _, _)| *seq < started)
        .next_back()
        .and_then(|(_, _, b)| serde_json::from_value::<Ready>(b).ok())
        .map(|r| r.inputs)
        .unwrap_or_default())
}

/// Each input of `a` whose artifact is not the one `past` read under the same name (FS-680): its
/// name as its own line names it, the old digest and the new.
pub fn changed_inputs(d: &Drome, a: &Attempt, past: &str) -> Result<Vec<(String, String, String)>, String> {
    let before = inputs_at(d, &a.job, &a.node, past)?;
    let key = |i: &ReadyInput| (i.from.clone(), i.output.clone(), i.dataset.clone(), i.item, i.import.clone(), i.model.clone(), i.branch);
    let mut out = Vec::new();
    for now in &a.inputs {
        if let Some(old) = before.iter().find(|b| key(b) == key(now)) {
            if old.artifact != now.artifact {
                out.push((now.source(), old.artifact.clone(), now.artifact.clone()));
            }
        }
    }
    Ok(out)
}

/// Puts each of the node's last named outputs back at its file in the attempt's new sandbox unit,
/// before its first call (FS-681). Only for an amending agent.
pub async fn place_last(d: &Arc<Drome>, a: &Arc<Attempt>, unit: &str) -> Result<(), String> {
    if !amends(&a.decl) {
        return Ok(());
    }
    let Some((_, items)) = last_outputs(d, a)? else { return Ok(()) };
    let files: BTreeMap<String, String> = declared(&a.decl).into_iter().filter_map(|o| o.file.map(|f| (o.name, f))).collect();
    for (name, digest) in items {
        let Some(file) = files.get(&name) else { continue };
        // Streamed from the stored file, never held whole (FS-727).
        let stored: Box<dyn std::io::Read + Send> = match d.store.file(&digest).map_err(err)? {
            Some((path, _)) => Box::new(std::fs::File::open(&path).map_err(err)?),
            None => Box::new(std::io::empty()),
        };
        let exec = format!("{}-w{:04x}", a.id, rand::random::<u16>());
        let command = vec![crate::units::PAUSE_PATH.to_string(), "write".into(), file.clone()];
        let (status, _, errs) = crate::sandbox::run_with(d, unit, &exec, &command, stored, crate::sandbox::read_to_end).await?;
        if status != 0 {
            return Err(format!("{file}: {}", String::from_utf8_lossy(&errs).trim()));
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_declaration_reads_every_field_and_amend_is_an_agents() {
        let node = json!({"name": "p1", "outputs": [{"name": "train", "file": "out/t.jsonl", "checks": ["chk@1"], "labels": {"use": ["evaluation-only"]}}, {"name": "held"}],
                          "recovery": {"amend": true}});
        let got = declared(&node);
        assert_eq!(got.len(), 2);
        assert_eq!(got[0].file.as_deref(), Some("out/t.jsonl"));
        assert_eq!(got[0].checks, vec!["chk@1"]);
        assert!(got[1].file.is_none() && got[1].labels.is_null());
        assert!(amends(&node));
        assert!(!amends(&json!({"executes": "program", "recovery": {"amend": true}})));
    }

    #[test]
    fn admission_refuses_each_bad_declaration_by_node_and_output() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("drome.db")).unwrap();
        let reasons = |node: Value, sandbox: bool| admission_reasons(&db, "default", 0, &node, sandbox);
        let names = |got: &[String], code: &str, output: Option<&str>| {
            got.iter().filter_map(|r| serde_json::from_str::<Value>(r).ok()).any(|r| {
                r["code"] == code && r["node"] == "n1" && output.is_none_or(|o| r["output"] == o)
            })
        };
        assert!(names(&reasons(json!({"name": "n1", "outputs": [{"name": "a"}, {"name": "a"}]}), false), DECLARATION, Some("a")));
        assert!(names(&reasons(json!({"name": "n1", "outputs": [{"name": "answer"}]}), false), DECLARATION, Some("answer")));
        assert!(names(&reasons(json!({"name": "n1", "outputs": [{"name": "a", "file": "out/a"}]}), false), DECLARATION, Some("a")));
        assert!(names(&reasons(json!({"name": "n1", "outputs": [{"name": "a"}]}), true), DECLARATION, Some("a")));
        assert!(reasons(json!({"name": "n1", "outputs": [{"name": "a", "file": "out/a"}]}), true).is_empty());
        // A program has no sandbox: its outputs take no file, and it may not amend.
        assert!(names(&reasons(json!({"name": "n1", "executes": "program", "outputs": [{"name": "a", "file": "f"}]}), true), DECLARATION, Some("a")));
        assert!(names(&reasons(json!({"name": "n1", "executes": "program", "recovery": {"amend": true}}), false), AMEND_ON_PROGRAM, None));
        assert!(reasons(json!({"name": "n1", "executes": "agent", "recovery": {"amend": true}}), false).is_empty());
    }

    #[test]
    fn declared_labels_only_add() {
        let internal = Labels { level: "internal".into(), ..Labels::public() };
        let got = labels_of(&internal, &json!({"use": ["evaluation-only"]}));
        assert_eq!(got.level, "internal");
        assert!(got.uses.contains("evaluation-only"));
        assert_eq!(labels_of(&internal, &json!({"confidentiality": {"level": "public"}})).level, "internal");
        assert_eq!(labels_of(&internal, &Value::Null), internal);
    }

    #[test]
    fn an_input_naming_an_undeclared_output_is_refused() {
        let nodes = vec![json!({"name": "p1", "outputs": [{"name": "train"}]}), json!({"name": "n1", "inputs": [{"from": "p1", "output": "test"}]})];
        let got = input_reasons(&nodes);
        assert_eq!(got.len(), 1);
        assert!(got[0].contains("test") && got[0].contains("p1"));
        let ok = vec![json!({"name": "p1", "outputs": [{"name": "train"}]}), json!({"name": "n1", "inputs": [{"from": "p1", "output": "train"}, {"from": "p1"}]})];
        assert!(input_reasons(&ok).is_empty());
    }

    #[test]
    fn reading_the_final_answer_is_an_input_with_no_output() {
        let n = json!({"inputs": [{"from": "p1", "output": "train"}]});
        assert!(!reads_answer(&n, "p1"));
        assert!(reads_answer(&json!({"inputs": [{"from": "p1", "output": "train"}, {"from": "p1"}]}), "p1"));
        assert!(reads_answer(&json!({"fuse": {"of": "w1"}}), "w1"));
    }
}
