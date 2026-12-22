// SPDX-License-Identifier: Apache-2.0

//! Templates (ARCHITECTURE.md, "drome's API, from area 8.2"; FUNCTIONAL-SPECS.md, 8.2, FS-395 to
//! FS-399): a job with typed parameters, for one class of task, which a job or a schedule's job
//! names under `template`.
//!
//! - **Making the job**, at admission, in this order: the Template is resolved to an exact version
//!   (FS-248); the parameters are checked, each reason at `/spec/params/<name>`; they are put in
//!   place, `${name}` as a whole value taking the parameter's value and type, inside text a string
//!   parameter's text, and `$${` a literal `${`; then each top-level field the job declares
//!   replaces the Template's, `nodes` whole (FS-395, FS-396). What is made is then admitted as any
//!   job is, its reasons naming the Template they come from (`api::apply_one_with`).
//! - **Recorded**: the `admitted` record names the Template as resolved, the parameters as used,
//!   defaults included, and the digest of the job as made, which the job runs on for its whole run
//!   (FS-397); a schedule's firing makes its job again at its own admission (FS-398).
use serde_json::{Map, Value};

use crate::admission::{self, resolve};
use crate::canon;
use crate::db::Db;
use crate::records::{Admitted, Kind};

/// A job made from its Template: the Template as resolved, `name@version`, every parameter's value
/// as used, the manifest as submitted, and the manifest as made, which is admitted.
#[derive(Clone, Debug, PartialEq)]
pub struct Made {
    pub template: String,
    pub params: Value,
    pub declared: Value,
    pub manifest: Value,
}

impl Made {
    /// The digest the job as made is stored under, as the store names it.
    pub fn digest(&self) -> String {
        canon::sha256(&self.bytes())
    }

    pub fn bytes(&self) -> Vec<u8> {
        admission::declaration_bytes(&self.manifest)
    }
}

/// Whether `m` is a Job naming a Template, which is made before it is admitted.
pub fn names_template(m: &Value) -> bool {
    m["kind"] == "Job" && m["spec"].get("template").is_some_and(|t| !t.is_null())
}

/// A name of SCHEMA.yaml's `name`: `^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$`.
fn is_name(s: &str) -> bool {
    let b = s.as_bytes();
    let ok = |c: &u8| c.is_ascii_lowercase() || c.is_ascii_digit();
    !b.is_empty() && b.len() <= 63 && ok(&b[0]) && ok(&b[b.len() - 1]) && b.iter().all(|c| ok(c) || *c == b'-')
}

/// A reference of SCHEMA.yaml's `ref`: `[project/]name[@version]`, a version from 1 without a
/// leading zero.
pub fn is_ref(s: &str) -> bool {
    let (rest, version) = match s.split_once('@') {
        Some((r, v)) => (r, Some(v)),
        None => (s, None),
    };
    let version_ok = version.is_none_or(|v| !v.is_empty() && v.bytes().all(|c| c.is_ascii_digit()) && !v.starts_with('0'));
    let names_ok = match rest.split_once('/') {
        Some((p, n)) => is_name(p) && is_name(n),
        None => is_name(rest),
    };
    version_ok && names_ok
}

/// A parameter's name, as a placeholder writes it: `^[a-z][a-zA-Z0-9]*$`.
fn is_param(s: &str) -> bool {
    let mut c = s.chars();
    c.next().is_some_and(|f| f.is_ascii_lowercase()) && c.all(|x| x.is_ascii_alphanumeric())
}

/// Whether `v` is of the declared type `t`.
fn of_type(t: &str, v: &Value) -> bool {
    match t {
        "string" => v.is_string(),
        "integer" => v.is_i64() || v.is_u64(),
        "number" => v.is_number(),
        "boolean" => v.is_boolean(),
        "ref" => v.as_str().is_some_and(is_ref),
        _ => false,
    }
}

/// A part of a string value of a Template's job.
#[derive(Debug, PartialEq)]
enum Part {
    Text(String),
    Placeholder(String),
}

/// A string read for placeholders: `${name}` is one, `$${` a literal `${`, and any other `$` is
/// itself.
fn parts(s: &str) -> Vec<Part> {
    let mut out = Vec::new();
    let mut text = String::new();
    let mut i = 0;
    while i < s.len() {
        let rest = &s[i..];
        if rest.starts_with("$${") {
            text.push_str("${");
            i += 3;
            continue;
        }
        if let Some(body) = rest.strip_prefix("${") {
            if let Some(end) = body.find('}').filter(|e| is_param(&body[..*e])) {
                if !text.is_empty() {
                    out.push(Part::Text(std::mem::take(&mut text)));
                }
                out.push(Part::Placeholder(body[..end].to_string()));
                i += 3 + end;
                continue;
            }
        }
        let c = rest.chars().next().unwrap_or_default();
        text.push(c);
        i += c.len_utf8();
    }
    if !text.is_empty() {
        out.push(Part::Text(text));
    }
    out
}

/// A key as a JSON pointer writes it.
fn escape(key: &str) -> String {
    key.replace('~', "~0").replace('/', "~1")
}

/// What puts the parameters in place: the Template as resolved, what each parameter is declared,
/// the values in hand, and the reasons found.
struct Placing<'a> {
    template: &'a str,
    declared: &'a Map<String, Value>,
    values: &'a Map<String, Value>,
    reasons: Vec<String>,
}

impl Placing<'_> {
    /// `v`, at `path` in the job as made, with every parameter in place. A placeholder whose
    /// parameter has no value — a reason already says why — is left as written.
    fn place(&mut self, v: &Value, path: &str) -> Value {
        match v {
            Value::Object(o) => Value::Object(o.iter().map(|(k, x)| (k.clone(), self.place(x, &format!("{path}/{}", escape(k))))).collect()),
            Value::Array(a) => Value::Array(a.iter().enumerate().map(|(i, x)| self.place(x, &format!("{path}/{i}"))).collect()),
            Value::String(s) => self.place_text(s, path),
            other => other.clone(),
        }
    }

    fn place_text(&mut self, s: &str, path: &str) -> Value {
        let parts = parts(s);
        // A string that is exactly one placeholder takes the parameter's value, with its type.
        if let [Part::Placeholder(p)] = parts.as_slice() {
            if !self.declared.contains_key(p) {
                self.unknown(p, path);
                return Value::String(s.to_string());
            }
            return self.values.get(p).cloned().unwrap_or_else(|| Value::String(s.to_string()));
        }
        let mut out = String::new();
        for part in &parts {
            match part {
                Part::Text(t) => out.push_str(t),
                Part::Placeholder(p) => {
                    let Some(decl) = self.declared.get(p) else {
                        self.unknown(p, path);
                        out.push_str(&format!("${{{p}}}"));
                        continue;
                    };
                    let t = decl["type"].as_str().unwrap_or_default();
                    if t != "string" {
                        self.reasons.push(format!(
                            "/spec/params/{p}: not-a-string: the parameter {p}, declared {t} by {}, is placed inside the text of {path} in the job it makes, where only a string parameter may stand",
                            self.template
                        ));
                        out.push_str(&format!("${{{p}}}"));
                        continue;
                    }
                    match self.values.get(p).and_then(Value::as_str) {
                        Some(v) => out.push_str(v),
                        None => out.push_str(&format!("${{{p}}}")),
                    }
                }
            }
        }
        Value::String(out)
    }

    fn unknown(&mut self, p: &str, path: &str) {
        self.reasons.push(format!(
            "{path} (from {t}): unknown-placeholder: ${{{p}}} names no parameter {t} declares",
            t = self.template
        ));
    }
}

/// The job `m` names made from its Template, in the job's `project`, or every reason it cannot be
/// (ARCHITECTURE.md, "Making the job", steps 1 to 4). `pin` is the version to read an unpinned
/// reference at: a re-application's, made again from the version its job was admitted with.
pub fn make(db: &Db, project: &str, m: &Value, pin: Option<u64>) -> Result<Made, Vec<String>> {
    let spec = &m["spec"];
    let r = spec["template"].as_str().unwrap_or_default();
    // 1. The reference, to an exact version (FS-248).
    let reference = match pin {
        Some(v) if !r.contains('@') => format!("{r}@{v}"),
        _ => r.to_string(),
    };
    let (template, manifest) = resolve(db, project, "Template", &reference).map_err(|e| {
        vec![match e.strip_prefix("other-project: ") {
            Some(rest) => format!("/spec/template: other-project: the job names the Template {r}: {rest}"),
            None => format!("/spec/template: template-not-found: the job names the Template {reference}, and no Template of that name and version is registered in {project} or shared"),
        }]
    })?;
    let t = &manifest["spec"];
    let declared = t["params"].as_object().cloned().unwrap_or_default();
    let supplied = spec["params"].as_object().cloned().unwrap_or_default();
    // 2. The parameters, each reason naming its own (FS-396).
    let mut reasons = Vec::new();
    let mut values = Map::new();
    for (p, decl) in &declared {
        let ty = decl["type"].as_str().unwrap_or_default();
        match (supplied.get(p), decl.get("default")) {
            (Some(v), _) if of_type(ty, v) => {
                values.insert(p.clone(), v.clone());
            }
            (Some(v), _) => reasons.push(format!("/spec/params/{p}: parameter-type: {template} declares the parameter {p} a {ty}, and the job gives it {v}")),
            (None, Some(v)) if of_type(ty, v) => {
                values.insert(p.clone(), v.clone());
            }
            (None, Some(v)) => {
                reasons.push(format!("/spec/params/{p}: parameter-type: {template} declares the parameter {p} a {ty}, and its default is {v}"))
            }
            (None, None) => reasons.push(format!(
                "/spec/params/{p}: missing-parameter: {template} declares the parameter {p}, a {ty} without a default, and the job supplies none"
            )),
        }
    }
    for p in supplied.keys().filter(|p| !declared.contains_key(*p)) {
        let known: Vec<&str> = declared.keys().map(String::as_str).collect();
        let known = if known.is_empty() { "none".to_string() } else { known.join(", ") };
        reasons.push(format!("/spec/params/{p}: unknown-parameter: the job supplies the parameter {p}, and {template} declares {known}"));
    }
    // 3. Put in place: every string value, never a key.
    let mut placing = Placing { template: &template, declared: &declared, values: &values, reasons: Vec::new() };
    let mut job = placing.place(&t["job"], "/spec");
    reasons.extend(placing.reasons);
    // 4. The job's own top-level fields, each in place of the Template's, whole.
    let Some(made) = job.as_object_mut() else {
        reasons.push(format!("/spec/template: {template}'s job is not an object"));
        return Err(reasons);
    };
    if made.contains_key("template") {
        reasons.push(format!("/spec/template (from {template}): a Template's job names no Template of its own: Templates do not nest"));
    }
    for (k, v) in spec.as_object().into_iter().flatten().filter(|(k, _)| *k != "template" && *k != "params") {
        made.insert(k.clone(), v.clone());
    }
    if !reasons.is_empty() {
        return Err(reasons);
    }
    let mut manifest = m.clone();
    manifest["spec"] = job;
    Ok(Made { template, params: Value::Object(values), declared: m.clone(), manifest })
}

/// A reason admission gave for the job as made, naming the Template it is made from: its path,
/// `/spec/budget/costCapUsd (from price-survey@1)`. A reason of the declarer's own, with no path
/// in the spec, is left as it is.
pub fn from(reason: &str, template: &str) -> String {
    match reason.split_once(": ") {
        Some((path, rest)) if path.starts_with("/spec") && !path.contains(" (from ") => format!("{path} (from {template}): {rest}"),
        _ => reason.to_string(),
    }
}

/// The version of its Template a job was admitted with: what a re-application of it is made from
/// unless it pins another (5.5).
pub fn admitted_version(db: &Db, job: &str, reference: &str) -> Result<Option<u64>, String> {
    let bodies = db.bodies(job, Admitted::KIND).map_err(|e| e.to_string())?;
    let Some(t) = bodies.first().and_then(|b| b["template"].as_str().map(str::to_string)) else { return Ok(None) };
    let (name, version) = admission::parse_ref(&t)?;
    let (wanted, _) = admission::parse_ref(reference)?;
    Ok(version.filter(|_| name == wanted))
}

/// `job()`'s account of a job's Template: `template` and `params`, null for a job naming none.
pub fn of_job(db: &Db, job: &str) -> Result<(Value, Value), String> {
    let bodies = db.bodies(job, Admitted::KIND).map_err(|e| e.to_string())?;
    let body = bodies.first().cloned().unwrap_or_default();
    Ok((body.get("template").cloned().unwrap_or(Value::Null), body.get("params").cloned().unwrap_or(Value::Null)))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn manifest(name: &str, version: u64, spec: Value) -> Value {
        json!({"apiVersion": "drome/v0", "kind": "Template", "metadata": {"name": name, "version": version}, "spec": spec})
    }

    fn survey(task: &str) -> Value {
        json!({"params": {"spec": {"type": "string"}, "cap": {"type": "number"}},
               "job": {"nodes": [{"name": "n1", "executes": "agent", "model": "tm", "task": task}],
                       "budget": {"costCapUsd": "${cap}"}, "result": "n1", "accepts": {}}})
    }

    fn job(params: Value) -> Value {
        json!({"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": "j1", "version": 1}, "spec": {"template": "price-survey", "params": params}})
    }

    fn db() -> (tempfile::TempDir, Db) {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Template", "price-survey", 1, &manifest("price-survey", 1, survey("price the servers in ${spec}"))).unwrap();
        (dir, db)
    }

    #[test]
    fn placeholders_are_read_from_strings_and_an_escaped_one_is_text() {
        assert_eq!(parts("${cap}"), vec![Part::Placeholder("cap".into())]);
        assert_eq!(parts("a ${spec}!"), vec![Part::Text("a ".into()), Part::Placeholder("spec".into()), Part::Text("!".into())]);
        assert_eq!(parts("$${cap} costs $5"), vec![Part::Text("${cap} costs $5".into())]);
        assert_eq!(parts("${Bad} ${"), vec![Part::Text("${Bad} ${".into())]);
    }

    #[test]
    fn a_reference_parameter_is_a_ref_of_the_schema() {
        for r in ["probe-reads", "shared/probe-reads", "a@1", "p/n@12"] {
            assert!(is_ref(r), "{r}");
        }
        for r in ["", "A", "-a", "a@0", "a@01", "a/b/c", "a@"] {
            assert!(!is_ref(r), "{r}");
        }
    }

    #[test]
    fn a_job_is_made_with_each_parameter_in_place_and_its_own_fields_win() {
        let (_dir, db) = db();
        let mut m = job(json!({"spec": "srv-1", "cap": 2}));
        m["spec"]["policy"] = json!("policy-j1");
        let made = make(&db, crate::db::DEFAULT, &m, None).unwrap();
        assert_eq!(made.template, "price-survey@1");
        assert_eq!(made.params, json!({"spec": "srv-1", "cap": 2}));
        let s = &made.manifest["spec"];
        assert_eq!(s["nodes"][0]["task"], "price the servers in srv-1");
        assert_eq!(s["budget"]["costCapUsd"], json!(2));
        assert_eq!(s["policy"], "policy-j1");
        assert!(s.get("template").is_none() && s.get("params").is_none(), "{s}");
        assert_eq!(made.manifest["metadata"], m["metadata"]);
        // `nodes` is replaced whole.
        m["spec"]["nodes"] = json!([{"name": "own"}]);
        assert_eq!(make(&db, crate::db::DEFAULT, &m, None).unwrap().manifest["spec"]["nodes"], json!([{"name": "own"}]));
    }

    #[test]
    fn each_wrong_parameter_is_a_reason_naming_it() {
        let (_dir, db) = db();
        let reasons = |p: Value| make(&db, crate::db::DEFAULT, &job(p), None).unwrap_err();
        let r = reasons(json!({"cap": 2}));
        assert!(r.len() == 1 && r[0].starts_with("/spec/params/spec: missing-parameter:"), "{r:?}");
        let r = reasons(json!({"spec": "srv-1", "cap": 2, "cores": 8}));
        assert!(r.len() == 1 && r[0].starts_with("/spec/params/cores: unknown-parameter:"), "{r:?}");
        let r = reasons(json!({"spec": "srv-1", "cap": "two"}));
        assert!(r.len() == 1 && r[0].starts_with("/spec/params/cap: parameter-type:") && r[0].contains("number"), "{r:?}");
        // Every reason together.
        assert_eq!(reasons(json!({"cap": "two", "cores": 8})).len(), 3);
        db.register("Template", "cap-in-task", 1, &manifest("cap-in-task", 1, survey("survey for ${cap}"))).unwrap();
        let mut m = job(json!({"spec": "srv-1", "cap": 2}));
        m["spec"]["template"] = json!("cap-in-task");
        let r = make(&db, crate::db::DEFAULT, &m, None).unwrap_err();
        assert!(r.len() == 1 && r[0].starts_with("/spec/params/cap: not-a-string:") && r[0].contains("/spec/nodes/0/task"), "{r:?}");
        db.register("Template", "stray", 1, &manifest("stray", 1, survey("for ${spec} and ${nobody}"))).unwrap();
        m["spec"]["template"] = json!("stray");
        let r = make(&db, crate::db::DEFAULT, &m, None).unwrap_err();
        assert!(r.len() == 1 && r[0].starts_with("/spec/nodes/0/task (from stray@1): unknown-placeholder: ${nobody}"), "{r:?}");
    }

    #[test]
    fn a_default_is_used_and_is_checked_for_its_type() {
        let (_dir, db) = db();
        let mut s = survey("t ${spec}");
        s["params"]["cap"]["default"] = json!(3);
        s["params"]["spec"]["default"] = json!(4);
        db.register("Template", "price-survey", 2, &manifest("price-survey", 2, s)).unwrap();
        let made = make(&db, crate::db::DEFAULT, &job(json!({"spec": "x"})), None).unwrap();
        assert_eq!(made.params, json!({"spec": "x", "cap": 3}));
        let r = make(&db, crate::db::DEFAULT, &job(json!({})), None).unwrap_err();
        assert!(r.len() == 1 && r[0].starts_with("/spec/params/spec: parameter-type:") && r[0].contains("default"), "{r:?}");
    }

    #[test]
    fn a_template_resolves_to_the_newest_version_unless_pinned() {
        let (_dir, db) = db();
        db.register("Template", "price-survey", 2, &manifest("price-survey", 2, survey("survey ${spec} again"))).unwrap();
        let m = job(json!({"spec": "srv-1", "cap": 2}));
        assert_eq!(make(&db, crate::db::DEFAULT, &m, None).unwrap().manifest["spec"]["nodes"][0]["task"], "survey srv-1 again");
        let pinned = make(&db, crate::db::DEFAULT, &m, Some(1)).unwrap();
        assert_eq!((pinned.template.as_str(), &pinned.manifest["spec"]["nodes"][0]["task"]), ("price-survey@1", &json!("price the servers in srv-1")));
        let mut other = m.clone();
        other["spec"]["template"] = json!("nobody");
        assert!(make(&db, crate::db::DEFAULT, &other, None).unwrap_err()[0].starts_with("/spec/template: template-not-found:"));
        other["spec"]["template"] = json!("elsewhere/price-survey");
        assert!(make(&db, crate::db::DEFAULT, &other, None).unwrap_err()[0].contains("other-project"));
    }

    /// Through `POST /v0/apply`'s path: a Template registered on its schema alone; a job naming it
    /// admitted on what it made, which the job's row reads, with the Template, the parameters and
    /// the job as made recorded; and a job made wrong refused with the Template named.
    #[test]
    fn a_job_naming_a_template_is_admitted_as_made_and_runs_on_it() {
        let dir = tempfile::tempdir().unwrap();
        let rt = tokio::runtime::Runtime::new().unwrap();
        let _rt = rt.enter();
        let d = crate::testing::drome(dir.path());
        let m = |kind: &str, name: &str, spec: Value| json!({"apiVersion": "drome/v0", "kind": kind, "metadata": {"name": name, "version": 1}, "spec": spec});
        let model = m("Model", "tm", json!({"model": "tm", "endpoint": "http://127.0.0.1:9/v1", "contextWindow": 32768, "price": {"inputPerMTok": 0, "outputPerMTok": 0}}));
        assert_eq!(crate::testing::apply(&d, model).outcome, "registered");
        let ch = m("Tool", "ch", json!({"endpoint": "mcp://127.0.0.1:9/mcp", "source": {"confidentiality": {"level": "public"}, "integrity": "trusted"}, "calls": {"ch": {"class": "reads"}}}));
        assert_eq!(crate::testing::apply(&d, ch).outcome, "registered");
        let job = json!({"nodes": [{"name": "n1", "executes": "agent", "model": "tm", "tools": [], "instructions": "i", "task": "price ${spec}",
                                    "output": {"schema": {}, "strength": "schema"}}],
                         "result": "n1", "accepts": {"person": true}, "budget": {"costCapUsd": "${cap}", "deadlineSeconds": 86400}});
        let params = json!({"spec": {"type": "string"}, "cap": {"type": "number"}});
        let a = crate::testing::apply(&d, m("Template", "price-survey", json!({"params": params, "job": job})));
        assert_eq!(a.outcome, "registered", "{:?}", a.reasons);
        // A bad placeholder is registered, and refused in each job naming it.
        let stray = json!({"params": params, "job": {"nodes": "${nobody}"}});
        assert_eq!(crate::testing::apply(&d, m("Template", "stray", stray)).outcome, "registered");

        let a = crate::testing::apply(&d, m("Job", "j1", json!({"template": "price-survey", "params": {"spec": "srv-1", "cap": 2}})));
        assert_eq!(a.outcome, "admitted", "{:?}", a.reasons);
        let id = a.job.unwrap();
        let body = &d.db.bodies(&id, Admitted::KIND).unwrap()[0];
        assert_eq!((&body["template"], &body["params"], &body["costCapUsd"]), (&json!("price-survey@1"), &json!({"spec": "srv-1", "cap": 2}), &json!(2.0)));
        let made = body["made"].as_str().unwrap();
        assert_ne!(body["declaration"], body["made"]);
        let submitted: Value = serde_json::from_slice(&d.store.get(body["declaration"].as_str().unwrap()).unwrap().unwrap()).unwrap();
        assert_eq!(submitted["spec"]["template"], "price-survey");
        assert_eq!(d.db.job(&id).unwrap().unwrap().declaration, made);
        let runs = crate::runner::declaration(&d, &id).unwrap();
        assert_eq!(runs["spec"]["nodes"][0]["task"], "price srv-1");
        assert_eq!(of_job(&d.db, &id).unwrap(), (json!("price-survey@1"), json!({"spec": "srv-1", "cap": 2})));

        // A reason from the job as made names the Template it is made from.
        let a = crate::testing::apply(&d, m("Job", "j2", json!({"template": "price-survey", "params": {"spec": "srv-1", "cap": -1}})));
        assert_eq!(a.outcome, "refused");
        assert!(a.reasons.iter().any(|r| r.starts_with("/spec/budget/costCapUsd (from price-survey@1): ")), "{:?}", a.reasons);
        let a = crate::testing::apply(&d, m("Job", "j3", json!({"template": "stray", "params": {"spec": "s", "cap": 1}})));
        assert!(a.outcome == "refused" && a.reasons[0].contains("unknown-placeholder"), "{:?}", a.reasons);
        assert!(d.db.bodies(&id, Admitted::KIND).unwrap().len() == 1);
    }

    #[test]
    fn a_reason_of_the_job_as_made_names_its_template() {
        assert_eq!(from("/spec/budget/costCapUsd: bad", "price-survey@1"), "/spec/budget/costCapUsd (from price-survey@1): bad");
        assert_eq!(from("kind-not-permitted: no", "t@1"), "kind-not-permitted: no");
        assert_eq!(from("/spec/params/cap: x", "t@1"), "/spec/params/cap (from t@1): x");
    }
}
