// SPDX-License-Identifier: Apache-2.0

//! Defaults and built-in Checks (ARCHITECTURE.md, "drome's API, from area 8.3"; FUNCTIONAL-SPECS.md,
//! 8.3, FS-426 to FS-432): what a job or a node leaves out is taken from a declared `default`, or
//! from drome's own where a value is safe, and recorded; two Checks are drome's own.
//!
//! - **Completed first, then checked.** A job is completed before admission reads it: for each
//!   field it leaves out, the first that gives it — the job or node itself; the Policy, Template or
//!   Role named `default` of the job's project, then of `shared`; drome's own. Admission then checks
//!   the job as completed, the schema first, so what no default supplies (`budget`, a node's
//!   `model`) is refused naming the field (`api::apply_one_with`).
//! - **Recorded** in `admitted` as `defaults`: `policy`, `template` and `role`, each
//!   `<project>/default@<version>` or null, and `drome`, each field drome supplied to its value, a
//!   node's under `nodes`.
//! - **The built-in Checks** `drome/nonempty@1` and `drome/json@1` are held by the reserved
//!   project `drome`, versioned with drome's binary, and run in drome itself, never in a unit.
use serde_json::{Map, Value, json};

use crate::admission::resolve;
use crate::db::Db;

/// The name a declared default has, in every kind.
pub const DEFAULT: &str = "default";
/// The project of the built-in Checks, into which nothing is declared (FS-431).
pub const RESERVED: &str = "drome";
/// drome's own instructions for an agent node that has none (FS-429).
pub const INSTRUCTIONS: &str = "Do the task you are given.";
/// The built-in Checks, by name in the project `drome` (FS-430).
pub const NONEMPTY: &str = "nonempty";
pub const JSON: &str = "json";
/// The built-in Checks, by name, as `GET /v0/objects` lists them (5.17).
pub const BUILT_IN_CHECKS: &[&str] = &[NONEMPTY, JSON];

/// The base policy's question deadline and expiry action when drome is started with none (FS-429).
pub fn questions() -> Value {
    json!({"deadlineSeconds": 3600, "onExpiry": "fail"})
}

/// drome's own output contract for a node that declares none.
fn output() -> Value {
    json!({"strength": "executable", "checks": [format!("{RESERVED}/{NONEMPTY}")]})
}

/// drome's own acceptance contract for a job that declares none.
fn accepts() -> Value {
    json!({"checks": [format!("{RESERVED}/{NONEMPTY}")]})
}

// --- the built-in Checks

/// The built-in Check `name` of the project `drome` at `version`, the newest if none: its version
/// and its manifest, which `GET /v0/objects/Check/drome/<name>` answers as any Check's. Each
/// declares a false-positive rate of 1, validated for one candidate (FS-430).
pub fn built_in(name: &str, version: Option<u64>) -> Option<(u64, Value)> {
    if !matches!(name, NONEMPTY | JSON) || version.is_some_and(|v| v != 1) {
        return None;
    }
    let manifest = json!({
        "apiVersion": "drome/v0", "kind": "Check",
        "metadata": {"name": name, "version": 1, "project": RESERVED},
        "spec": {"falsePositiveRate": 1, "validatedCandidates": 1},
    });
    Some((1, manifest))
}

/// The name of the built-in Check a reference names, `drome/nonempty[@1]` being `nonempty`; none
/// for any other reference.
pub fn built_in_name(reference: &str) -> Option<&str> {
    let name = reference.strip_prefix(RESERVED)?.strip_prefix('/')?;
    let name = name.split('@').next().unwrap_or(name);
    built_in(name, None).map(|_| name)
}

/// What the built-in Check `name` finds of `output`: passed, or the reason it failed (FS-430).
/// `nonempty` passes a byte that is not ASCII whitespace; `json`, an output that parses whole as
/// one JSON value.
pub fn check(name: &str, output: &[u8]) -> Result<(), String> {
    check_reader(name, output)
}

/// `check`, of the stored file `file`, read as a stream and never held whole (7.10, FS-727).
pub fn check_stored(name: &str, file: &std::path::Path) -> Result<(), String> {
    let f = std::fs::File::open(file).map_err(|e| format!("the output could not be read: {e}"))?;
    check_reader(name, std::io::BufReader::with_capacity(1 << 16, f))
}

/// `check`, of what `output` gives: `nonempty` reads until the first byte that is not whitespace;
/// `json` parses as it reads, keeping no value (FS-727).
fn check_reader(name: &str, mut output: impl std::io::BufRead) -> Result<(), String> {
    match name {
        NONEMPTY => {
            let mut seen = 0u64;
            loop {
                let buf = output.fill_buf().map_err(|e| format!("the output could not be read: {e}"))?;
                if buf.is_empty() {
                    break;
                }
                if buf.iter().any(|b| !b.is_ascii_whitespace()) {
                    return Ok(());
                }
                let n = buf.len();
                seen += n as u64;
                output.consume(n);
            }
            Err(if seen == 0 { "the output is empty".into() } else { format!("the output is {seen} bytes of whitespace and nothing else") })
        }
        JSON => serde_json::from_reader::<_, serde::de::IgnoredAny>(output)
            .map(|_| ())
            .map_err(|e| format!("the output does not parse as one JSON value: {e}")),
        other => Err(format!("drome has no built-in Check {other}")),
    }
}

/// The content of an answer that is exactly one fenced block (1.18, FS-762): trimmed of
/// whitespace, it begins with a line of three or more backticks and an optional word, ends with a
/// line of as many backticks, and has no other such line between. None for any other answer. A
/// fence of tildes is not one.
pub fn unfenced(answer: &[u8]) -> Option<Vec<u8>> {
    let text = std::str::from_utf8(answer).ok()?.trim();
    let lines: Vec<&str> = text.split('\n').map(|l| l.strip_suffix('\r').unwrap_or(l)).collect();
    if lines.len() < 2 {
        return None;
    }
    let fence = |line: &str| -> Option<(usize, bool)> {
        let line = line.trim_end();
        let n = line.len() - line.trim_start_matches('`').len();
        let word = &line[n..];
        (n >= 3 && word.chars().all(|c| c.is_ascii_alphanumeric() || "_+.-".contains(c))).then_some((n, word.is_empty()))
    };
    let (open, _) = fence(lines[0])?;
    let (close, bare) = fence(lines[lines.len() - 1])?;
    if close != open || !bare || lines[1..lines.len() - 1].iter().any(|l| fence(l).is_some()) {
        return None;
    }
    Some(lines[1..lines.len() - 1].join("\n").into_bytes())
}

/// What a receipt says acceptance checked when every check of the contract is a built-in and it has
/// no judge and no person (FS-432): `presence` for `drome/nonempty` alone, `parse` for any
/// `drome/json`. None otherwise.
pub fn checked_only(checks: &[String], judge: bool, person: bool) -> Option<&'static str> {
    if judge || person || checks.is_empty() {
        return None;
    }
    let names: Vec<&str> = checks.iter().map(|c| built_in_name(c)).collect::<Option<_>>()?;
    Some(if names.contains(&JSON) { "parse" } else { "presence" })
}

// --- the declared defaults

/// The `default` of `kind` a job of `project` takes: its project's, else `shared`'s, as
/// `<project>/default@<version>`, with its manifest.
pub fn declared(db: &Db, project: &str, kind: &str) -> Result<Option<(String, Value)>, String> {
    let found = db.resolve_from(project, kind, DEFAULT, None).map_err(|e| e.to_string())?;
    Ok(found.map(|(held, v, m)| (format!("{held}/{DEFAULT}@{v}"), m)))
}

/// What completing a job supplied: the declared defaults it used, and drome's own values.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Supplied {
    pub policy: Option<String>,
    pub template: Option<String>,
    pub role: Option<String>,
    pub drome: Map<String, Value>,
}

impl Supplied {
    /// As the `admitted` record holds it, `defaults`.
    pub fn to_json(&self) -> Value {
        json!({"policy": self.policy, "template": self.template, "role": self.role, "drome": self.drome})
    }

    fn node(&mut self, node: &str, field: &str, value: Value) {
        let nodes = self.drome.entry("nodes").or_insert_with(|| json!({}));
        if !nodes[node].is_object() {
            nodes[node] = json!({});
        }
        nodes[node][field] = value;
    }
}

/// What the base policy is, as completion needs it: its questions, `own` when they are drome's
/// rather than the ones drome was started with, and the owner, its approvers where every layer
/// leaves them absent.
pub struct Base<'a> {
    pub own_questions: bool,
    pub owner: &'a str,
    /// The project's policy layer, if its Project names one (6.1).
    pub project_layer: Option<Value>,
}

/// The job `m` with each node that declares no `executes` given the kind it implies: a program
/// node when it declares `program`, an agent node otherwise (8.4, FS-440). It comes first in
/// admission, before the Template and the Role `default`, since a Role applies only to an agent
/// node; each kind inferred is recorded under `defaults.drome.nodes`, and a declared one is kept.
pub fn infer_kinds(m: &Value, supplied: &mut Supplied) -> Value {
    let mut done = m.clone();
    // `get_mut`, not indexing, which would add `nodes` to a job declaring none.
    let nodes = done.get_mut("spec").and_then(|s| s.get_mut("nodes")).and_then(Value::as_array_mut);
    for node in nodes.into_iter().flatten() {
        if !node.is_object() || !node.get("executes").is_none_or(Value::is_null) {
            continue;
        }
        let kind = if node.get("program").is_none_or(Value::is_null) { "agent" } else { "program" };
        node["executes"] = json!(kind);
        let name = node["name"].as_str().unwrap_or_default().to_string();
        supplied.node(&name, "executes", json!(kind));
    }
    done
}

/// The job `m` of `project`, its Template already put in place, completed by its declared Policy
/// and Role `default`, then by drome's own values (ARCHITECTURE.md, "Where a default comes from, in
/// order"), and what was supplied. Nothing is checked here: a field no default gives is left out,
/// for the schema to refuse on the job as completed.
pub fn complete(db: &Db, project: &str, m: &Value, base: &Base, supplied: &mut Supplied) -> Result<Value, String> {
    let mut done = m.clone();
    let Some(spec) = done.get_mut("spec").and_then(Value::as_object_mut) else { return Ok(m.clone()) };
    // 2. The Policy `default` of the project, then of `shared` (FS-426).
    if spec.get("policy").is_none_or(Value::is_null) {
        if let Some((reference, _)) = declared(db, project, "Policy")? {
            spec.insert("policy".into(), json!(reference));
            supplied.policy = Some(reference);
        }
    }
    let role = declared(db, project, "Role")?;
    let nodes = spec.get_mut("nodes").and_then(Value::as_array_mut).map(std::mem::take).unwrap_or_default();
    let count = nodes.len();
    let mut completed = Vec::with_capacity(count);
    for node in nodes {
        completed.push(complete_node(db, project, node, role.as_ref(), supplied));
    }
    if !completed.is_empty() || spec.contains_key("nodes") {
        spec.insert("nodes".into(), Value::Array(completed));
    }
    // 3. drome's own, for the job: its acceptance contract, and its result when it has one node.
    if spec.get("accepts").is_none_or(Value::is_null) {
        spec.insert("accepts".into(), accepts());
        supplied.drome.insert("accepts".into(), accepts());
    }
    if spec.get("result").is_none_or(Value::is_null) && count == 1 {
        if let Some(name) = spec["nodes"][0]["name"].as_str().map(str::to_string) {
            spec.insert("result".into(), json!(name));
            supplied.drome.insert("result".into(), json!(name));
        }
    }
    // And the base policy's: its questions and approvers, where the job's policy layers leave
    // them absent and the base policy's are drome's.
    let owner_layer = match spec.get("policy").and_then(Value::as_str) {
        Some(r) => resolve(db, project, "Policy", r).map(|(_, p)| p["spec"].clone()).unwrap_or(Value::Null),
        None => json!({}),
    };
    let layers = [&owner_layer, base.project_layer.as_ref().unwrap_or(&Value::Null)];
    let absent = |field: &str| layers.iter().all(|l| l.get(field).is_none_or(Value::is_null));
    if base.own_questions && absent("questions") {
        let all_declare = spec["nodes"].as_array().is_some_and(|ns| ns.iter().all(|n| n["questions"]["deadlineSeconds"].is_u64()));
        if !all_declare {
            supplied.drome.insert("questions".into(), questions());
        }
    }
    if !owner_layer.is_null() && absent("approvers") {
        supplied.drome.insert("approvers".into(), json!([base.owner]));
    }
    Ok(done)
}

/// A node completed: an agent naming no Role by the Role `default` (FS-428), then by drome's own
/// instructions; any node by drome's own output contract. A node naming a Role takes drome's own
/// only for what neither it nor its Role declares.
fn complete_node(db: &Db, project: &str, node: Value, role: Option<&(String, Value)>, supplied: &mut Supplied) -> Value {
    let Value::Object(_) = &node else { return node };
    let agent = node["executes"] == "agent";
    let named = node.get("role").and_then(Value::as_str).map(str::to_string);
    let mut node = node;
    let mut from_role = Value::Null;
    match (&named, role) {
        (None, Some((reference, manifest))) if agent => {
            node = crate::roles::apply(&manifest["spec"], &node);
            supplied.role = Some(reference.clone());
        }
        (Some(r), _) if agent => {
            from_role = resolve(db, project, "Role", r).map(|(_, m)| m["spec"].clone()).unwrap_or(Value::Null);
        }
        _ => {}
    }
    let name = node["name"].as_str().unwrap_or_default().to_string();
    let lacks = |node: &Value, field: &str| node.get(field).is_none_or(Value::is_null) && from_role.get(field).is_none_or(Value::is_null);
    if agent && lacks(&node, "instructions") {
        node["instructions"] = json!(INSTRUCTIONS);
        supplied.node(&name, "instructions", json!(INSTRUCTIONS));
    }
    if matches!(node["executes"].as_str(), Some("agent" | "program")) && lacks(&node, "output") {
        node["output"] = output();
        supplied.node(&name, "output", output());
    }
    node
}

#[cfg(test)]
mod tests {
    use super::*;

    fn db() -> (tempfile::TempDir, Db) {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        (dir, db)
    }

    fn declare(db: &Db, project: &str, kind: &str, version: u64, spec: Value) {
        let m = json!({"kind": kind, "metadata": {"name": DEFAULT, "version": version, "project": project}, "spec": spec});
        db.register_in(project, kind, DEFAULT, Some(version), &m, "owner").unwrap();
    }

    fn base(owner: &str) -> Base<'_> {
        Base { own_questions: true, owner, project_layer: None }
    }

    #[test]
    fn the_built_ins_check_presence_and_parsing() {
        for (name, output, ok) in [
            (NONEMPTY, "", false),
            (NONEMPTY, "  \n\t", false),
            (NONEMPTY, "hi", true),
            (NONEMPTY, "{a", true),
            (JSON, "{\"a\": 1}", true),
            (JSON, " [1, 2] ", true),
            (JSON, "{a", false),
            (JSON, "hi", false),
            (JSON, "", false),
        ] {
            assert_eq!(check(name, output.as_bytes()).is_ok(), ok, "{name} on {output:?}");
        }
        // The stored file is read as a stream (7.10, FS-727): whitespace past one buffer, then a
        // byte; a JSON string longer than one.
        let dir = tempfile::tempdir().unwrap();
        let file = dir.path().join("output");
        for (name, output, ok) in [
            (NONEMPTY, format!("{}x", " ".repeat(1 << 17)), true),
            (NONEMPTY, " ".repeat(1 << 17), false),
            (NONEMPTY, String::new(), false),
            (JSON, format!("\"{}\"", "a".repeat(1 << 17)), true),
            (JSON, format!("\"{}", "a".repeat(1 << 17)), false),
            (JSON, "[1] [2]".to_string(), false),
        ] {
            std::fs::write(&file, &output).unwrap();
            assert_eq!(check_stored(name, &file).is_ok(), ok, "{name} on {} bytes", output.len());
        }
        assert_eq!(check_stored(NONEMPTY, &file.with_extension("none")).unwrap_err().split(':').next(), Some("the output could not be read"));
        assert_eq!(check(NONEMPTY, b"  ").unwrap_err(), "the output is 2 bytes of whitespace and nothing else");
        assert_eq!(built_in_name("drome/nonempty@1"), Some(NONEMPTY));
        assert_eq!(built_in_name("drome/json"), Some(JSON));
    }

    #[test]
    fn an_answer_that_is_one_fenced_block_is_its_content() {
        let un = |s: &str| unfenced(s.as_bytes()).map(|b| String::from_utf8(b).unwrap());
        assert_eq!(un("```json\n{\"a\": 1}\n```").as_deref(), Some("{\"a\": 1}"));
        assert_eq!(un("  \n```\n{\"a\": 1}\n```\n\n").as_deref(), Some("{\"a\": 1}"));
        assert_eq!(un("````json\r\n[1,\r\n2]\r\n````").as_deref(), Some("[1,\n2]"));
        assert_eq!(un("Here it is:\n```json\n{\"a\": 1}\n```"), None);
        assert_eq!(un("```json\n{\"a\": 1}\n```\nThat is all."), None);
        assert_eq!(un("```json\n{\"a\": 1}\n````"), None);
        assert_eq!(un("```json\n{}\n```\n```json\n{}\n```"), None);
        assert_eq!(un("~~~json\n{\"a\": 1}\n~~~"), None);
        assert_eq!(un("{\"a\": 1}"), None);
        assert_eq!(un("```json {\"a\": 1} ```"), None);
        assert_eq!(built_in_name("drome/other"), None);
        assert_eq!(built_in_name("nonempty"), None);
        let (v, m) = built_in(NONEMPTY, None).unwrap();
        assert_eq!((v, &m["spec"]["falsePositiveRate"], &m["spec"]["validatedCandidates"]), (1, &json!(1), &json!(1)));
        assert!(built_in(NONEMPTY, Some(2)).is_none());
    }

    #[test]
    fn a_receipt_says_what_built_ins_alone_checked() {
        let s = |v: &[&str]| v.iter().map(|c| c.to_string()).collect::<Vec<_>>();
        assert_eq!(checked_only(&s(&["drome/nonempty@1"]), false, false), Some("presence"));
        assert_eq!(checked_only(&s(&["drome/nonempty@1", "drome/json@1"]), false, false), Some("parse"));
        assert_eq!(checked_only(&s(&["drome/nonempty@1", "c1@1"]), false, false), None);
        assert_eq!(checked_only(&s(&["drome/nonempty@1"]), true, false), None);
        assert_eq!(checked_only(&s(&["drome/nonempty@1"]), false, true), None);
        assert_eq!(checked_only(&[], false, true), None);
    }

    #[test]
    fn a_job_takes_its_projects_default_then_shareds_then_droms_own() {
        let (_dir, db) = db();
        let m = json!({"kind": "Job", "metadata": {"name": "j1", "version": 1}, "spec": {
            "budget": {"costCapUsd": 1, "deadlineSeconds": 60},
            "nodes": [{"name": "n1", "executes": "agent", "task": "t"}]}});
        // Nothing declared: drome's own, and no model.
        let mut s = Supplied::default();
        let done = complete(&db, "pa", &m, &base("me"), &mut s).unwrap();
        let n1 = &done["spec"]["nodes"][0];
        assert_eq!((n1["instructions"].as_str(), n1.get("model")), (Some(INSTRUCTIONS), None));
        assert_eq!(n1["output"], output());
        assert_eq!((done["spec"]["accepts"].clone(), done["spec"]["result"].clone()), (accepts(), json!("n1")));
        assert_eq!(done["spec"].get("policy"), None);
        assert_eq!(s.drome["questions"], questions());
        assert_eq!(s.drome["approvers"], json!(["me"]));
        assert_eq!(s.drome["nodes"]["n1"]["instructions"], INSTRUCTIONS);
        assert_eq!((s.policy.as_deref(), s.role.as_deref()), (None, None));
        // A Policy and a Role `default` in shared, then a Policy of pa's own.
        declare(&db, "shared", "Policy", 1, json!({"maxWidth": 2}));
        declare(&db, "shared", "Role", 1, json!({"model": "tm", "output": {"checks": ["c1"], "strength": "executable"}}));
        let mut s = Supplied::default();
        let done = complete(&db, "pa", &m, &base("me"), &mut s).unwrap();
        assert_eq!(done["spec"]["policy"], "shared/default@1");
        assert_eq!(done["spec"]["nodes"][0]["model"], "tm");
        assert_eq!(done["spec"]["nodes"][0]["output"]["checks"], json!(["c1"]));
        assert_eq!((s.policy.as_deref(), s.role.as_deref()), (Some("shared/default@1"), Some("shared/default@1")));
        assert!(s.drome["nodes"]["n1"].get("output").is_none(), "{:?}", s.drome);
        declare(&db, "pa", "Policy", 1, json!({"maxWidth": 1, "approvers": []}));
        let mut s = Supplied::default();
        let done = complete(&db, "pa", &m, &base("me"), &mut s).unwrap();
        assert_eq!(done["spec"]["policy"], "pa/default@1");
        // `approvers: []` is declared: no answerer, and not the owner (FS-429).
        assert!(s.drome.get("approvers").is_none());
        // What the job declares is its own.
        let mut own = m.clone();
        own["spec"]["policy"] = json!("p");
        own["spec"]["result"] = json!("n1");
        own["spec"]["accepts"] = json!({"checks": ["c1"]});
        own["spec"]["nodes"][0]["instructions"] = json!("i");
        let mut s = Supplied::default();
        let done = complete(&db, "pa", &own, &base("me"), &mut s).unwrap();
        assert_eq!((done["spec"]["policy"].clone(), done["spec"]["accepts"].clone()), (json!("p"), json!({"checks": ["c1"]})));
        assert_eq!(done["spec"]["nodes"][0]["instructions"], "i");
        assert!(s.drome.get("accepts").is_none() && s.drome.get("result").is_none());
    }

    #[test]
    fn a_job_completed_is_checked_by_the_schema_unchanged() {
        let (_dir, db) = db();
        let schema = crate::admission::Admission::new();
        let job = |budget: bool, model: bool| {
            let mut n1 = json!({"name": "n1", "executes": "agent", "task": "t"});
            if model {
                n1["model"] = json!("tm");
            }
            let mut spec = json!({"nodes": [n1]});
            if budget {
                spec["budget"] = json!({"costCapUsd": 1, "deadlineSeconds": 60});
            }
            json!({"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": "j1", "version": 1}, "spec": spec})
        };
        let completed = |m: &Value| complete(&db, "default", m, &base("me"), &mut Supplied::default()).unwrap();
        assert!(!schema.schema_reasons(&job(true, true)).is_empty(), "as submitted, the job is not complete");
        assert_eq!(schema.schema_reasons(&completed(&job(true, true))), Vec::<String>::new());
        let no_budget = schema.schema_reasons(&completed(&job(false, true)));
        assert!(!no_budget.is_empty() && no_budget.iter().all(|r| r.contains("budget")), "{no_budget:?}");
        let no_model = schema.schema_reasons(&completed(&job(true, false)));
        assert!(no_model.iter().any(|r| r.contains("model")), "{no_model:?}");
    }

    #[test]
    fn a_nodes_kind_is_inferred_from_what_it_declares_and_a_declared_one_kept() {
        let m = json!({"spec": {"nodes": [
            {"name": "a1", "task": "t"},
            {"name": "p1", "program": {"image": "i", "command": ["c"]}},
            {"name": "p2", "executes": "program", "program": {"image": "i", "command": ["c"]}},
            {"name": "a2", "executes": "agent", "task": "t"}]}});
        let mut s = Supplied::default();
        let done = infer_kinds(&m, &mut s);
        let kinds: Vec<&Value> = done["spec"]["nodes"].as_array().unwrap().iter().map(|n| &n["executes"]).collect();
        assert_eq!(kinds, [&json!("agent"), &json!("program"), &json!("program"), &json!("agent")]);
        assert_eq!(s.drome["nodes"], json!({"a1": {"executes": "agent"}, "p1": {"executes": "program"}}));
        // Then the Role `default` applies to the inferred agent node, and to it alone.
        let (_dir, db) = db();
        declare(&db, "shared", "Role", 1, json!({"model": "tm"}));
        let done = complete(&db, "default", &done, &Base { own_questions: false, owner: "me", project_layer: None }, &mut s).unwrap();
        assert_eq!(done["spec"]["nodes"][0]["model"], "tm");
        assert!(done["spec"]["nodes"][1].get("model").is_none());
        assert_eq!(s.drome["nodes"]["a1"]["executes"], "agent");
        assert!(s.drome["nodes"]["p2"].get("executes").is_none());
        // A job declaring no nodes, as one naming a Template may, is left as it is.
        let bare = json!({"spec": {"template": "t"}});
        assert_eq!(infer_kinds(&bare, &mut Supplied::default()), bare);
    }

    #[test]
    fn a_program_takes_no_role_and_a_named_role_keeps_its_own() {
        let (_dir, db) = db();
        declare(&db, "shared", "Role", 1, json!({"model": "tm", "instructions": "R"}));
        let named = json!({"kind": "Role", "metadata": {"name": "r", "version": 1}, "spec": {"instructions": "mine", "model": "tm"}});
        db.register_in("shared", "Role", "r", Some(1), &named, "owner").unwrap();
        let m = json!({"spec": {"nodes": [
            {"name": "p1", "executes": "program", "program": {"image": "i", "command": ["c"]}},
            {"name": "a1", "executes": "agent", "role": "r", "task": "t"}]}});
        let mut s = Supplied::default();
        let done = complete(&db, "default", &m, &Base { own_questions: false, owner: "me", project_layer: None }, &mut s).unwrap();
        let (p1, a1) = (&done["spec"]["nodes"][0], &done["spec"]["nodes"][1]);
        assert!(p1.get("model").is_none() && p1.get("instructions").is_none(), "{p1}");
        assert_eq!(p1["output"], output());
        // a1 names its Role, whose instructions stand: drome supplies only its output.
        assert!(a1.get("instructions").is_none() && a1["role"] == "r", "{a1}");
        assert_eq!(a1["output"], output());
        assert_eq!(s.role, None);
        // Two nodes: no result is supplied, and no questions when drome was given the base's.
        assert!(done["spec"].get("result").is_none() && s.drome.get("questions").is_none());
    }
}
