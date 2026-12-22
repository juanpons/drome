// SPDX-License-Identifier: Apache-2.0

//! Between projects (ARCHITECTURE.md, "drome's API, from area 6.2"; FUNCTIONAL-SPECS.md, 6.2,
//! FS-304 to FS-308, FS-360, FS-361): nothing crosses between projects undeclared.
//!
//! - **An export** is a call of drome's own `drome_export` by an effect node that declares
//!   `exportsTo`: the destination and the name are the node's, never the call's. It is an act —
//!   intent before, settlement after — under the approval rules of any act, and it crosses only
//!   content whose confidentiality is `internal` or `public`, into a project that accepts exports
//!   from the exporting one, read again at the act. A node exports at most once.
//! - **An import** is what a crossing makes in the receiving project: a version of the name the
//!   export declared, its digest and labels, and where it came from — the project, the job, the
//!   node and an opaque reference to the act's settlement, `<job>/<call>`, which the receiving
//!   project cannot read.
//! - **A read across projects** by an attempt is refused `not-readable`, reason `other-project`,
//!   and recorded as a `refused` record of the attempt, fence `project`.
use std::sync::Arc;

use serde_json::{Value, json};

use crate::Drome;
use crate::canon;
use crate::db::{Db, ImportRow};
use crate::gateway::ended;
use crate::projects;
use crate::records::*;
use crate::runner::{self, Attempt, Ending, Ev};
use crate::unit_api::Fault;

/// drome's own export, as a unit sees it.
pub const EXPORT: &str = "drome_export";
/// The risk class of an export, as its question and the policy's reserved classes name it.
pub const RISK_CLASS: &str = "export";
/// The use restriction the base policy names for what an outside model or tool touched (FS-307).
pub const OUTSIDE: &str = "outside-provenance";

// --- admission

/// What admission refuses of a node's `exportsTo` (FS-361): a project that does not exist,
/// `other-project`; the node's own project; and a project whose version in force does not list the
/// job's project in `acceptsExportsFrom`, `export-not-accepted`. Each reason names the node.
pub fn admission_reasons(db: &Db, project: &str, i: usize, node: &Value) -> Vec<String> {
    let to = &node["exportsTo"];
    let Some(dest) = to["project"].as_str() else { return vec![] };
    let name = node["name"].as_str().unwrap_or_default();
    let at = format!("/spec/nodes/{i}/exportsTo/project");
    match projects::exists(db, dest) {
        Err(e) => vec![format!("{at}: {e}")],
        Ok(false) => vec![format!("{at}: other-project: the node {name} exports to {dest}, and there is no project {dest}")],
        Ok(true) if dest == project => vec![format!("{at}: the node {name} exports to {dest}, its own project: an export crosses into another")],
        Ok(true) => match accepts(db, dest, project) {
            Ok(true) => vec![],
            Ok(false) => vec![format!(
                "{at}: export-not-accepted: the node {name} exports to {dest}, which does not accept exports from {project}: its acceptsExportsFrom does not list it"
            )],
            Err(e) => vec![format!("{at}: {e}")],
        },
    }
}

/// Whether the project `dest`, at its version in force, accepts exports from `from` (FS-361).
pub fn accepts(db: &Db, dest: &str, from: &str) -> Result<bool, String> {
    Ok(projects::spec(db, dest)?["acceptsExportsFrom"].as_array().into_iter().flatten().any(|p| p == from))
}

/// An import input, pinned: the latest version of the import `name` of `project`, `name@version`
/// (FS-248). None is a reason naming the import.
pub fn pin_import(db: &Db, project: &str, name: &str) -> Result<String, String> {
    let versions = db.imports(project, Some(name)).map_err(|e| e.to_string())?;
    match versions.last() {
        Some(i) => Ok(format!("{}@{}", i.name, i.version)),
        None => Err(format!("the project {project} holds no import {name}: an import is made by an export into it")),
    }
}

/// The digest of an import pinned as `name@version`.
pub fn import_digest(d: &Drome, project: &str, pinned: &str) -> Result<String, String> {
    let (name, version) = crate::admission::parse_ref(pinned)?;
    let versions = d.db.imports(project, Some(&name)).map_err(|e| e.to_string())?;
    versions
        .into_iter()
        .find(|i| Some(i.version) == version)
        .map(|i| i.digest)
        .ok_or_else(|| format!("the project {project} holds no import {pinned}"))
}

// --- reads across projects

/// The project that holds what `reference` names, if it is another than the attempt's: an artifact
/// only jobs of other projects reference, or a reference to another project's record,
/// `<job>/<call>` (FS-304, FS-306).
pub fn other_project(d: &Drome, a: &Attempt, reference: &str) -> Result<Option<String>, String> {
    let own = runner::project_of(d, &a.job);
    if let Some((job, _)) = reference.split_once('/') {
        return Ok(d.db.job_project(job).map_err(|e| e.to_string())?.filter(|p| *p != own));
    }
    let holding = d.db.projects_holding(reference).map_err(|e| e.to_string())?;
    if holding.iter().any(|p| *p == own) {
        return Ok(None);
    }
    Ok(holding.into_iter().next())
}

/// What a read of another project's artifact or record is answered (FS-304).
pub fn other_project_error(a: &Attempt, reference: &str, other: &str) -> Value {
    json!({"error": {
        "code": "not-readable",
        "reason": "other-project",
        "message": format!("{reference} is of the project {other}, and {} reads only what its own project holds", a.id),
    }})
}

/// Records a read refused because it is of another project: a `refused` record of the attempt,
/// fence `project`, naming what it would have read. The attempt goes on.
pub async fn read_refused(d: &Arc<Drome>, a: &Arc<Attempt>, reference: &str, other: &str) -> Result<(), Fault> {
    d.log(format!("{}: refused a read of {reference}, of the project {other}", a.id));
    let labels = crate::labels::of_attempt(d, a, &[]).map_err(|e| Fault::internal(&e))?;
    let rec = Refused { attempt: a.id.clone(), fence: "project".into(), what: reference.into(), labels: labels.to_json(), reason: None };
    if let Err(e) = d.db.append(&a.job, "", &[rec.record()]) {
        return Err(Fault::log_refused(d, a, e).await);
    }
    Ok(())
}

// --- the export

/// What the unit is told of an export refused before it was made: closed `refused`, with the
/// error's code.
fn refusal(a: &Attempt, call: &str, code: &str, message: String) -> Value {
    let error = json!({"code": code, "message": message});
    let mut answer = json!({"outcome": "refused", "call": call, "reason": format!("{code}: {message}"), "error": error});
    if a.is_program() {
        answer["result"] = json!({"error": error});
    }
    answer
}

/// An export not made, and never an act: closed `refused` with no intent, its reason naming the
/// code, the receiving project gaining nothing (FS-360).
async fn refuse(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, args: &Value, from: Option<FromResponse>, code: &str, message: String) -> Result<Value, Fault> {
    let digest = d.store.put(&canon::to_vec(args)).map_err(Fault::io)?;
    let rec = Closing {
        target: Some(Target { kind: "tool".into(), name: EXPORT.into(), version: None, call: None }),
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

/// The destination a node declares, `(project, as)`, if it is an effect node declaring one.
pub(crate) fn declared(d: &Drome, a: &Attempt) -> Result<Option<(String, String)>, Fault> {
    let to = &a.decl["exportsTo"];
    let (Some(project), Some(name)) = (to["project"].as_str(), to["as"].as_str()) else { return Ok(None) };
    let effect = runner::admitted_node(d, &a.job, &a.node).map_err(|e| Fault::internal(&e))?.is_some_and(|n| n.kind == "effect");
    Ok(effect.then(|| (project.to_string(), name.to_string())))
}

/// A call to `drome_export` by `a`: refused, waiting for an approval, or made.
pub async fn call(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, arguments: Result<Value, String>, from: Option<FromResponse>) -> Result<Value, Fault> {
    let args = arguments.clone().unwrap_or_else(|_| json!({}));
    let Some((dest, name)) = declared(d, a)? else {
        let message = format!("{} is not an effect node that declares exportsTo: only such a node exports, to the project it declares", a.node);
        return refuse(d, a, call, &args, from, "export-not-declared", message).await;
    };
    if let Err(e) = arguments {
        return refuse(d, a, call, &args, from, "malformed", e).await;
    }
    let reference = args["reference"].as_str().unwrap_or_default().to_string();
    if !crate::unit_api::readable(d, a, &reference)? {
        let message = match other_project(d, a, &reference).map_err(|e| Fault::internal(&e))? {
            Some(other) => format!("other-project: {reference} is of the project {other}"),
            None => format!("{reference} is not readable by {}", a.id),
        };
        return refuse(d, a, call, &args, from, "not-readable", message).await;
    }
    // A node exports at most once; the same export asked again is the same act (FS-305).
    if let Some((p, n, v, digest, record)) = d.db.import_of_node(&a.job, &a.node).map_err(Fault::db)? {
        if digest != reference {
            let message = format!("{} has exported already, as {n} version {v} of {p}: a node exports at most once", a.node);
            return refuse(d, a, call, &args, from, "already-exported", message).await;
        }
        let result = json!({"exported": {"project": p, "name": n, "version": v, "digest": digest, "record": record}});
        return Ok(crate::proxy::own_told(a, call, false, result));
    }
    // An export is an act: it asks first under the node's approval mode, a policy that reserves
    // its risk class for a person, or once the attempt has read anything untrusted (FS-34, FS-165).
    let read = crate::labels::of_attempt(d, a, &[]).map_err(|e| Fault::internal(&e))?;
    let reserved = a.policy.spec["reservedForPerson"].as_array().into_iter().flatten().any(|c| c == RISK_CLASS);
    if read.untrusted || reserved || a.decl["approval"]["mode"].is_string() {
        return wait_for_approval(d, a, call, &args, from, &dest, read.untrusted).await;
    }
    make(d, a, call, &args, from, &dest, &name).await
}

/// The act: its intent, then, the pairing and the labels read again, the import in the receiving
/// project, and the settlement; or the settlement of its refusal, naming the rule (FS-305).
async fn make(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, args: &Value, from: Option<FromResponse>, dest: &str, name: &str) -> Result<Value, Fault> {
    let reference = args["reference"].as_str().unwrap_or_default().to_string();
    let own = runner::project_of(d, &a.job);
    let (_, nth) = crate::proxy::own_intent_as(d, a, call, EXPORT, Some("acts"), args, from).await?;
    let labels = crate::labels::of(&d.db, &reference).map_err(|e| Fault::internal(&e))?;
    let refused = if !accepts(&d.db, dest, &own).map_err(|e| Fault::internal(&e))? {
        Some(("export-not-accepted", format!("{dest} does not accept exports from {own}")))
    } else {
        match &labels {
            Some(l) if l.level == "internal" || l.level == "public" => None,
            Some(l) => Some(("label", format!("{reference} is {} content, which the base policy keeps within its own project: only internal or public content crosses", l.level))),
            None => Some(("label", format!("{reference} has no labels, and so the strictest: only internal or public content crosses"))),
        }
    };
    if let Some((code, message)) = refused {
        let error = json!({"error": {"code": code, "message": message}});
        let reason = format!("{code}: {message}");
        crate::proxy::own_settle_as(d, a, call, EXPORT, args, nth, &canon::to_string(&error), true, vec![], Some(reason)).await?;
        return Ok(crate::proxy::own_told(a, call, true, error));
    }
    let labels = labels.expect("checked");
    let record = format!("{}/{}", a.job, call);
    let row = ImportRow {
        project: dest.into(),
        name: name.into(),
        version: 0,
        digest: reference.clone(),
        labels: canon::to_string(&labels.to_json()),
        from_project: own,
        from_job: a.job.clone(),
        from_node: a.node.clone(),
        record: record.clone(),
        at: String::new(),
    };
    let version = d.db.record_import(&row).map_err(Fault::db)?;
    let result = json!({"exported": {"project": dest, "name": name, "version": version, "digest": reference, "record": record}});
    crate::proxy::own_settle_as(d, a, call, EXPORT, args, nth, &canon::to_string(&result), false, vec![], None).await?;
    Ok(crate::proxy::own_told(a, call, false, result))
}

/// An export that asks first, as an act does: a question naming the call and the digest of its
/// arguments, and the attempt ended `blocked`. With no one to answer, it is denied.
async fn wait_for_approval(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, args: &Value, from: Option<FromResponse>, dest: &str, untrusted: bool) -> Result<Value, Fault> {
    let digest = d.store.put(&canon::to_vec(args)).map_err(Fault::io)?;
    crate::labels::stored(d, a, &[&digest]).map_err(|e| Fault::internal(&e))?;
    if a.policy.approvers().is_empty() {
        let reason = "no answerer configured".to_string();
        let rec = Closing {
            target: Some(Target { kind: "tool".into(), name: EXPORT.into(), version: None, call: None }),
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
        needed: format!("an approval of call {call}, which exports to the project {dest}"),
        why: if untrusted {
            format!("an export acts on another project, and {} has read untrusted content, which cannot authorise an act", a.node)
        } else {
            format!("an export acts on another project, and {} makes its acts only once approved", a.node)
        },
        options: vec!["allow".into(), "deny".into()],
        waiting: vec![a.node.clone()],
        route: vec!["person".into()],
        deadline: None,
        on_expiry: None,
        default: None,
        names: Some(Names::of(call, Some(EXPORT.into()), Some(digest))),
        attempt: Some(a.id.clone()),
        from,
        labels: None,
        text: None,
    };
    crate::questions::finish(d, &a.job, &mut q);
    let reason = format!("call {call}, an export, waits for an approval");
    Ok(ended(&runner::end(d, a, Ending::blocked(reason, vec![q.record()])).await))
}

/// On an allow, the export the attempt `a` asked for, made from the approved arguments (FS-220).
pub async fn allowed(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, digest: &str, from: Option<FromResponse>) -> Result<(), String> {
    let bytes = d.store.get(digest).map_err(|e| e.to_string())?.ok_or("the approved export is not in the store")?;
    let args: Value = serde_json::from_slice(&bytes).map_err(|e| format!("the approved export is not JSON: {e}"))?;
    let (dest, name) = declared(d, a).map_err(|f| f.reason)?.ok_or("the node declares no export")?;
    make(d, a, call, &args, from, &dest, &name).await.map_err(|f| f.reason)?;
    Ok(())
}

// --- reading imports

/// An import's version as the API answers it.
pub fn import_json(i: &ImportRow) -> Value {
    json!({
        "name": i.name, "version": i.version, "digest": i.digest,
        "labels": serde_json::from_str::<Value>(&i.labels).unwrap_or(Value::Null),
        "from": {"project": i.from_project, "job": i.from_job, "node": i.from_node, "record": i.record},
        "at": i.at,
    })
}

// --- outside the trust boundary

/// Whether the attempt's node uses a model, or is granted a tool, marked as from outside the trust
/// boundary: everything it stores then carries `outside-provenance` (FS-307).
pub fn outside(a: &Attempt) -> bool {
    a.model.iter().chain(a.tools.iter()).any(|r| r.spec["outside"] == true)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_project_accepts_only_the_projects_it_lists() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        let p = json!({"kind": "Project", "metadata": {"name": "pb", "version": 1}, "spec": {"members": [], "acceptsExportsFrom": ["pa"]}});
        db.register_in(crate::db::PROJECTLESS, "Project", "pb", Some(1), &p, "owner").unwrap();
        assert!(accepts(&db, "pb", "pa").unwrap());
        assert!(!accepts(&db, "pb", "pc").unwrap());
        assert!(!accepts(&db, "pa", "pb").unwrap());
    }

    #[test]
    fn an_export_to_a_project_that_does_not_accept_it_is_refused_naming_the_node() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        let p = json!({"kind": "Project", "metadata": {"name": "pb", "version": 1}, "spec": {"members": []}});
        db.register_in(crate::db::PROJECTLESS, "Project", "pb", Some(1), &p, "owner").unwrap();
        let node = json!({"name": "n1", "touches": "effect", "exportsTo": {"project": "pb", "as": "rep-1"}});
        let r = admission_reasons(&db, "pa", 0, &node);
        assert!(r.len() == 1 && r[0].contains("export-not-accepted") && r[0].contains("n1"), "{r:?}");
        let r = admission_reasons(&db, "pa", 0, &json!({"name": "n1", "exportsTo": {"project": "nowhere", "as": "x"}}));
        assert!(r[0].contains("other-project"), "{r:?}");
        assert!(admission_reasons(&db, "pa", 0, &json!({"name": "n1"})).is_empty());
    }

    #[test]
    fn imports_are_versioned_by_name_and_an_act_makes_one_once() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        let row = |record: &str, digest: &str| ImportRow {
            project: "pb".into(),
            name: "rep-1".into(),
            version: 0,
            digest: digest.into(),
            labels: "{}".into(),
            from_project: "pa".into(),
            from_job: "j1".into(),
            from_node: "e1".into(),
            record: record.into(),
            at: String::new(),
        };
        assert_eq!(db.record_import(&row("j1/c1", "d1")).unwrap(), 1);
        assert_eq!(db.record_import(&row("j1/c1", "d1")).unwrap(), 1, "the same act again is the same import");
        assert_eq!(db.record_import(&row("j2/c1", "d2")).unwrap(), 2);
        assert_eq!(pin_import(&db, "pb", "rep-1").unwrap(), "rep-1@2");
        assert!(pin_import(&db, "pa", "rep-1").is_err());
        let got = db.imports("pb", None).unwrap();
        assert_eq!(got.iter().map(|i| i.version).collect::<Vec<_>>(), vec![1, 2]);
        let v = import_json(&got[0]);
        let from: Vec<&String> = v["from"].as_object().unwrap().keys().collect();
        assert_eq!(from, vec!["job", "node", "project", "record"]);
    }
}
