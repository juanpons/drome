// SPDX-License-Identifier: Apache-2.0

//! Roles (ARCHITECTURE.md, "drome's API, from area 8.1"; FUNCTIONAL-SPECS.md, 8.1, FS-390 to
//! FS-394): the reusable part of an agent node, which a declared or a created node names.
//!
//! - **A node as resolved** is its Role's spec with each field the node declares in its place,
//!   whole: a list is replaced, never merged (FS-390). What a Role cannot carry — the node's name,
//!   task, inputs and the rest — is the node's alone, and its `description` is never a node's.
//! - **Resolved at admission**, to an exact version (FS-248, FS-391), and admitted as a declared
//!   node is (FS-392): every rule of admission reads the node as resolved. A node whose Role is not
//!   found, or which still lacks a field an agent requires once its Role is applied, is refused,
//!   naming the node, at `/spec/nodes/<i>/role`.
//! - **Recorded**: the `admitted` (or `created`) record's node names its Role and the digest of
//!   the node as resolved, which is stored as an artifact; the job runs on that declaration for
//!   its whole run (`runner::declaration`), whatever version of the Role is registered later.
use serde_json::{Value, json};

use crate::admission::resolve;
use crate::canon;
use crate::db::Db;

/// What a node takes from its Role, each field it does not declare itself (FS-390).
pub const FIELDS: &[&str] = &["instructions", "skills", "model", "tools", "proposes", "approval", "output", "context", "recovery", "budget"];

/// What an agent node must have once its Role is applied (SCHEMA.yaml's node, without `role`).
const REQUIRED: &[&str] = &["instructions", "model", "output"];

/// A node's Role, resolved: the version it names, `name@version`, and the node as resolved.
#[derive(Clone, Debug, PartialEq)]
pub struct Resolution {
    pub role: String,
    pub decl: Value,
}

impl Resolution {
    /// The digest the node as resolved is stored under: of its canonical JSON, as the store names it.
    pub fn digest(&self) -> String {
        canon::sha256(&self.bytes())
    }

    pub fn bytes(&self) -> Vec<u8> {
        canon::to_vec(&self.decl)
    }
}

/// `node` with what `role` declares put in for each field the node leaves out, and no `role`.
pub fn apply(role: &Value, node: &Value) -> Value {
    let mut out = node.as_object().cloned().unwrap_or_default();
    out.remove("role");
    for f in FIELDS {
        if !out.contains_key(*f) {
            if let Some(v) = role.get(*f).filter(|v| !v.is_null()) {
                out.insert(f.to_string(), v.clone());
            }
        }
    }
    Value::Object(out)
}

/// The Role the `i`th node of a job of `project` names, resolved: none for a node naming no Role,
/// or one that is not an agent, which the schema refuses (FS-392); otherwise the node as resolved,
/// or every reason it cannot be, each naming the node.
pub fn resolve_node(db: &Db, project: &str, i: usize, node: &Value) -> Result<Option<Resolution>, Vec<String>> {
    let Some(r) = node.get("role").and_then(Value::as_str) else { return Ok(None) };
    if node["executes"] != "agent" {
        return Ok(None);
    }
    let name = node["name"].as_str().unwrap_or_default();
    let at = format!("/spec/nodes/{i}/role");
    let (role, manifest) = resolve(db, project, "Role", r).map_err(|e| {
        let reason = match e.strip_prefix("other-project: ") {
            Some(rest) => format!("{at}: other-project: the node {name} names the Role {r}: {rest}"),
            None => format!("{at}: role-not-found: the node {name} names the Role {r}, and no Role of that name and version is registered in {project} or shared"),
        };
        vec![reason]
    })?;
    let decl = apply(&manifest["spec"], node);
    let missing: Vec<&str> = REQUIRED.iter().copied().filter(|f| decl.get(*f).is_none_or(Value::is_null)).collect();
    if !missing.is_empty() {
        return Err(vec![format!(
            "{at}: role-incomplete: the node {name}, completed by the Role {role}, lacks {}, which an agent node requires: neither the node nor its Role declares {}",
            missing.join(", "),
            if missing.len() == 1 { "it" } else { "them" }
        )]);
    }
    Ok(Some(Resolution { role, decl }))
}

/// A job's manifest with every node naming a Role replaced by the node as resolved, the resolution
/// of each node by its place, and every reason a node's Role could not be resolved. A node whose
/// Role could not be resolved is left as declared, still naming it, so that what admission says of
/// it is only that.
pub fn resolve_job(db: &Db, project: &str, m: &Value) -> (Value, Vec<Option<Resolution>>, Vec<String>) {
    let mut out = m.clone();
    let mut resolutions = Vec::new();
    let mut reasons = Vec::new();
    if let Some(nodes) = out["spec"]["nodes"].as_array_mut() {
        for (i, node) in nodes.iter_mut().enumerate() {
            match resolve_node(db, project, i, node) {
                Ok(Some(r)) => {
                    *node = r.decl.clone();
                    resolutions.push(Some(r));
                }
                Ok(None) => resolutions.push(None),
                Err(e) => {
                    reasons.extend(e);
                    resolutions.push(None);
                }
            }
        }
    }
    (out, resolutions, reasons)
}

/// The spec of the Role or Template version whose digest is `digest`, as `GET /v0/roles/<name>`
/// and `GET /v0/templates/<name>` list it, in its canonical bytes: what `GET
/// /v0/artifacts/<digest>` answers for it (8.1, 8.2).
pub fn spec_of(db: &Db, digest: &str) -> Result<Option<Vec<u8>>, String> {
    let (roles, templates) = (db.manifests("Role").map_err(|e| e.to_string())?, db.manifests("Template").map_err(|e| e.to_string())?);
    for m in roles.into_iter().chain(templates) {
        let bytes = canon::to_vec(&m["spec"]);
        if canon::sha256(&bytes) == digest {
            return Ok(Some(bytes));
        }
    }
    Ok(None)
}

/// `GET /v0/roles/<name>`'s answer, or `GET /v0/templates/<name>`'s for the `kind` Template: the
/// object as the caller's project reads it, in that project or `shared`, with every version,
/// oldest first. None for one neither holds.
pub fn record(db: &Db, project: &str, kind: &str, name: &str) -> Result<Option<Value>, String> {
    let Some((held, _, _)) = db.resolve_from(project, kind, name, None).map_err(|e| e.to_string())? else { return Ok(None) };
    // The digest is the store's, a bare SHA-256, so that `GET /v0/artifacts/<digest>` reads it.
    let versions: Vec<Value> = db
        .versions_in(&held, kind, name)
        .map_err(|e| e.to_string())?
        .into_iter()
        .map(|(v, by, at, digest)| json!({"version": v, "by": by, "at": at, "digest": digest.trim_start_matches("sha256:")}))
        .collect();
    Ok(Some(json!({"name": name, "project": held, "versions": versions})))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn role() -> Value {
        json!({"description": "d", "instructions": "R1", "model": "tm", "tools": ["probe-reads"], "output": {"schema": {}, "strength": "schema"},
               "recovery": {"transient": {"retries": 1}}})
    }

    #[test]
    fn a_node_takes_what_it_does_not_declare_and_its_own_fields_win_whole() {
        let n1 = json!({"name": "n1", "executes": "agent", "role": "reviewer", "task": "t"});
        let r = apply(&role(), &n1);
        assert_eq!(r["instructions"], "R1");
        assert_eq!(r["tools"], json!(["probe-reads"]));
        assert_eq!(r["recovery"]["transient"]["retries"], 1);
        assert!(r.get("role").is_none() && r.get("description").is_none(), "{r}");
        let n2 = json!({"name": "n2", "executes": "agent", "role": "reviewer", "task": "t", "tools": []});
        assert_eq!(apply(&role(), &n2)["tools"], json!([]));
        let n3 = json!({"name": "n3", "executes": "agent", "role": "reviewer", "task": "t", "recovery": {"capability": {"maxEscalations": 0}}});
        assert_eq!(apply(&role(), &n3)["recovery"], json!({"capability": {"maxEscalations": 0}}));
    }

    #[test]
    fn a_role_is_resolved_to_an_exact_version_or_refused_naming_the_node() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        let m = |spec: Value| json!({"kind": "Role", "metadata": {"name": "reviewer", "version": 1}, "spec": spec});
        db.register("Role", "reviewer", 1, &m(role())).unwrap();
        let mut bare = role();
        bare.as_object_mut().unwrap().remove("model");
        db.register("Role", "modelless", 1, &json!({"kind": "Role", "metadata": {"name": "modelless", "version": 1}, "spec": bare})).unwrap();
        let node = |r: &str| json!({"name": "n1", "executes": "agent", "role": r, "task": "t"});
        let got = resolve_node(&db, crate::db::DEFAULT, 0, &node("reviewer")).unwrap().unwrap();
        assert_eq!(got.role, "reviewer@1");
        assert_eq!(got.decl["model"], "tm");
        let e = resolve_node(&db, crate::db::DEFAULT, 0, &node("no-such-role")).unwrap_err();
        assert!(e[0].starts_with("/spec/nodes/0/role: role-not-found:") && e[0].contains("n1"), "{e:?}");
        let e = resolve_node(&db, crate::db::DEFAULT, 0, &node("modelless")).unwrap_err();
        assert!(e[0].contains("role-incomplete") && e[0].contains("model") && e[0].contains("n1"), "{e:?}");
        let e = resolve_node(&db, crate::db::DEFAULT, 0, &node("other/reviewer")).unwrap_err();
        assert!(e[0].contains("other-project"), "{e:?}");
        // A program naming a Role is the schema's to refuse.
        let p = json!({"name": "n1", "executes": "program", "role": "reviewer"});
        assert_eq!(resolve_node(&db, crate::db::DEFAULT, 0, &p), Ok(None));
    }

    #[test]
    fn a_job_is_resolved_node_by_node() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Role", "reviewer", 1, &json!({"kind": "Role", "metadata": {"name": "reviewer", "version": 1}, "spec": role()})).unwrap();
        let m = json!({"spec": {"nodes": [
            {"name": "n1", "executes": "agent", "role": "reviewer", "task": "t"},
            {"name": "n2", "executes": "agent", "role": "nobody", "task": "t"},
            {"name": "n3", "executes": "agent", "model": "tm", "instructions": "i", "task": "t", "output": {}}]}});
        let (out, res, reasons) = resolve_job(&db, crate::db::DEFAULT, &m);
        assert_eq!(out["spec"]["nodes"][0]["model"], "tm");
        assert_eq!(out["spec"]["nodes"][1]["role"], "nobody");
        assert_eq!(out["spec"]["nodes"][2], m["spec"]["nodes"][2]);
        assert_eq!(res.iter().map(Option::is_some).collect::<Vec<_>>(), vec![true, false, false]);
        assert_eq!(reasons.len(), 1);
        assert_eq!(res[0].as_ref().unwrap().digest(), canon::sha256(&canon::to_vec(&out["spec"]["nodes"][0])));
    }
}
