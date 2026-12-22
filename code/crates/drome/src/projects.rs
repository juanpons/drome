// SPDX-License-Identifier: Apache-2.0

//! Projects (ARCHITECTURE.md, "drome's API, from area 6.1"): every object belongs to one project,
//! `shared` is read by every project and written by the owner alone, a project's members declare
//! only what it lets them, its policy may only tighten the owner's, its budget caps its jobs
//! together period by period, and its detail logs live on the host it names (FS-297 to FS-303).
//!
//! A `Project` is an object like any other, of the empty project: its version in force is the
//! latest. `default` is implicit until the owner declares it, with every caller in the group
//! `drome` as a member of every kind and every tool.
use std::time::{Duration, SystemTime};

use serde_json::{Value, json};

use crate::Drome;
use crate::admission::parse_ref;
use crate::db::{self, Db, PROJECTLESS};

pub use crate::db::{DEFAULT, SHARED};

/// What a member may do in a project: the kinds it may declare and the tools its jobs may use.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Entry {
    pub kinds: Vec<String>,
    pub tools: Vec<String>,
    /// Every kind and every tool: the implicit `default`'s entry for every caller.
    pub every: bool,
}

impl Entry {
    fn of(member: &Value) -> Entry {
        let list = |field: &str| member[field].as_array().into_iter().flatten().filter_map(Value::as_str).map(str::to_string).collect();
        Entry { kinds: list("kinds"), tools: list("tools"), every: false }
    }

    pub fn lists(&self, kind: &str) -> bool {
        self.every || self.kinds.iter().any(|k| k == kind)
    }

    /// Whether the entry lists the tool a reference names, whatever version or project it names:
    /// for a call reference, its Tool or that call (11.1, FS-884).
    pub fn may_use(&self, reference: &str) -> bool {
        let (tool, call) = crate::server_tools::split_ref(reference);
        match call {
            Some(c) => self.may_call(&tool_name(tool), c),
            None => self.every || self.tools.iter().any(|t| tool_name(crate::server_tools::split_ref(t).0) == tool_name(tool) && !t.contains('.')),
        }
    }

    /// Whether the entry lists the call `call` of the Tool `tool`: the Tool's name, for all its
    /// calls, or the call's reference (FS-884).
    pub fn may_call(&self, tool: &str, call: &str) -> bool {
        self.every
            || self.tools.iter().any(|t| {
                let (t, c) = crate::server_tools::split_ref(t);
                tool_name(t) == tool && c.is_none_or(|c| c == call)
            })
    }
}

/// A Tool reference's name, whatever version or project it names.
fn tool_name(r: &str) -> String {
    parse_ref(r).map(|(n, _)| n).unwrap_or_else(|_| r.to_string())
}

impl Entry {
}

/// The version of the Project `name` in force, and its manifest; none for a project not declared,
/// and none for one deleted, which has no members, no policy and no budget (FS-982, FS-984).
pub fn declared(db: &Db, name: &str) -> Result<Option<(u64, Value)>, String> {
    if deleted_at(db, name)?.is_some() {
        return Ok(None);
    }
    db.resolve_in(PROJECTLESS, "Project", name, None).map_err(|e| e.to_string())
}

/// When the Project `name` was deleted, if it was (FS-981). Its name stays taken (FS-983), so a
/// deleted Project is deleted for good.
pub fn deleted_at(db: &Db, name: &str) -> Result<Option<String>, String> {
    db.object_deleted(PROJECTLESS, "Project", name).map_err(|e| e.to_string())
}

/// Whether `user` reads what the deleted Project `project` left (FS-982): the owner alone, a
/// deleted Project having no members. False for a project that was not deleted.
pub fn reads_what_it_left(d: &Drome, project: &str, user: &str) -> Result<bool, String> {
    Ok(is_owner(d, user) && deleted_at(&d.db, project)?.is_some())
}

/// Why nothing is declared under the name of a deleted Project, or into it (FS-983), if `name`
/// is one.
pub fn deleted_reason(db: &Db, name: &str) -> Result<Option<String>, String> {
    Ok(deleted_at(db, name)?.map(|at| format!("project-deleted: the Project {name} was deleted at {at}, and its name stays taken: nothing is declared under it or into it")))
}

/// The spec of the Project `name` in force, `null` for one not declared.
pub fn spec(db: &Db, name: &str) -> Result<Value, String> {
    Ok(declared(db, name)?.map(|(_, m)| m["spec"].clone()).unwrap_or(Value::Null))
}

/// The spec of the Project `name` at its latest version, a deleted Project's too: what its
/// recorded spend is read by, which stays the owner's to read (FS-982).
fn spec_held(db: &Db, name: &str) -> Result<Value, String> {
    Ok(db.resolve_in(PROJECTLESS, "Project", name, None).map_err(|e| e.to_string())?.map(|(_, m)| m["spec"].clone()).unwrap_or(Value::Null))
}

/// The projects declared, by name: none that was deleted.
pub fn names(db: &Db) -> Result<Vec<String>, String> {
    let mut out = Vec::new();
    for name in names_ever(db)? {
        if deleted_at(db, &name)?.is_none() {
            out.push(name);
        }
    }
    Ok(out)
}

/// Every project ever declared, by name, the deleted ones among them.
pub fn names_ever(db: &Db) -> Result<Vec<String>, String> {
    db.names_in(PROJECTLESS, "Project").map_err(|e| e.to_string())
}

/// Whether a project exists: declared, or one of the two drome has from the start.
pub fn exists(db: &Db, name: &str) -> Result<bool, String> {
    Ok(name == DEFAULT || name == SHARED || declared(db, name)?.is_some())
}

/// Whether `user` is the owner: the user `drome serve --owner` names, or, without the flag,
/// every caller in the group `drome`, as before this area.
pub fn is_owner(d: &Drome, user: &str) -> bool {
    d.owner.as_deref().is_none_or(|o| o == user)
}

/// `user`'s entry in `project`, if it is a member. `shared` has no members: only the owner writes
/// it.
pub fn entry(db: &Db, project: &str, user: &str) -> Result<Option<Entry>, String> {
    if project == SHARED {
        return Ok(None);
    }
    match declared(db, project)? {
        Some((_, m)) => {
            let members = m["spec"]["members"].as_array().cloned().unwrap_or_default();
            Ok(members.iter().find(|e| e["principal"] == user).map(Entry::of))
        }
        None if project == DEFAULT => Ok(Some(Entry { every: true, ..Entry::default() })),
        None => Ok(None),
    }
}

/// The projects `user` is a member of, by name: the implicit `default` included until it is
/// declared.
pub fn projects_of(db: &Db, user: &str) -> Result<Vec<String>, String> {
    let mut out = Vec::new();
    if declared(db, DEFAULT)?.is_none() {
        out.push(DEFAULT.to_string());
    }
    for name in names(db)? {
        if entry(db, &name, user)?.is_some() && !out.contains(&name) {
            out.push(name);
        }
    }
    Ok(out)
}

/// The project `user` belongs to for a rule that names one: `default` if it is a member of it,
/// else the first of its projects, else `default`.
pub fn project_of(db: &Db, user: &str) -> String {
    let projects = projects_of(db, user).unwrap_or_default();
    if projects.iter().any(|p| p == DEFAULT) {
        return DEFAULT.into();
    }
    projects.into_iter().next().unwrap_or_else(|| DEFAULT.into())
}

/// The project a manifest of `kind` from `user` declares into, or every reason it may not: the
/// rule each names is `shared-read-only`, `not-a-member`, `project-required`,
/// `kind-not-permitted` or `tool-not-permitted` (FS-298, FS-299, FS-251). A `Project` declares into
/// none, and only the owner declares one.
pub fn declare_into(d: &Drome, user: &str, kind: &str, m: &Value) -> Result<Result<String, Vec<String>>, String> {
    let named = m["metadata"]["project"].as_str();
    // The project `drome` holds drome's built-in Checks, and nothing is declared into it, so that
    // no built-in is ever shadowed (8.3, FS-431).
    let reserved = crate::defaults::RESERVED;
    if named == Some(reserved) || (kind == "Project" && m["metadata"]["name"] == reserved) {
        return Ok(Err(vec![format!(
            "reserved-name: the project {reserved} is reserved: it holds drome's built-in Checks, and nothing is declared into it"
        )]));
    }
    if kind == "Project" {
        if !is_owner(d, user) {
            return Ok(Err(vec![format!("kind-not-permitted: only the owner declares a Project, and {user} is not the owner")]));
        }
        // A deleted Project's name stays taken (FS-983).
        if let Some(reason) = deleted_reason(&d.db, m["metadata"]["name"].as_str().unwrap_or_default())? {
            return Ok(Err(vec![reason]));
        }
        return Ok(Ok(PROJECTLESS.into()));
    }
    // Nothing is declared into a deleted Project (FS-983).
    if let Some(reason) = named.map(|p| deleted_reason(&d.db, p)).transpose()?.flatten() {
        return Ok(Err(vec![reason]));
    }
    let project = match named {
        Some(SHARED) if is_owner(d, user) => return Ok(Ok(SHARED.into())),
        Some(SHARED) => {
            return Ok(Err(vec![format!("shared-read-only: {user} may not declare into shared, which only the owner writes and every project reads")]));
        }
        Some(p) => p.to_string(),
        None => {
            let mine = projects_of(&d.db, user)?;
            match mine.as_slice() {
                [] => return Ok(Err(vec![format!("not-a-member: {user} is no member of any project")])),
                [one] => one.clone(),
                many => {
                    return Ok(Err(vec![format!(
                        "project-required: {user} is a member of the projects {}, and the manifest names none in metadata.project",
                        many.join(", ")
                    )]));
                }
            }
        }
    };
    let Some(entry) = entry(&d.db, &project, user)? else {
        let why = if exists(&d.db, &project)? { "is no member of" } else { "names no project there is," };
        return Ok(Err(vec![format!("not-a-member: {user} {why} the project {project}")]));
    };
    if !entry.lists(kind) {
        return Ok(Err(vec![format!("kind-not-permitted: {user} may not write a {kind} in the project {project}")]));
    }
    let mut out = Vec::new();
    if kind == "Job" {
        for (i, n) in m["spec"]["nodes"].as_array().into_iter().flatten().enumerate() {
            // A node naming a Role is granted what it is as resolved (8.1, FS-392).
            let resolved = crate::roles::resolve_node(&d.db, &project, i, n).ok().flatten();
            let n = resolved.as_ref().map(|r| &r.decl).unwrap_or(n);
            let node = n["name"].as_str().unwrap_or_default();
            let granted = n["tools"].as_array().into_iter().chain(n["resolver"]["tools"].as_array()).flatten();
            for t in granted.filter_map(Value::as_str) {
                // A server Tool granted by its name is each of its calls, each listed or not
                // (11.1, FS-884).
                let (tool, call) = crate::server_tools::split_ref(t);
                let calls = match call {
                    None => crate::admission::resolve(&d.db, &project, "Tool", tool)
                        .ok()
                        .map(|(_, m)| crate::server_tools::call_names(&tool_name(tool), &m["spec"]))
                        .unwrap_or_default(),
                    Some(_) => vec![],
                };
                if calls.is_empty() {
                    if !entry.may_use(t) {
                        out.push(format!("tool-not-permitted: the node {node} is granted the tool {t}, which {user} may not use in the project {project}"));
                    }
                    continue;
                }
                for c in calls.iter().filter(|c| !entry.may_call(&tool_name(tool), c)) {
                    out.push(format!(
                        "tool-not-permitted: the node {node} is granted the tool {t}, whose call {}.{c} {user} may not use in the project {project}",
                        tool_name(tool)
                    ));
                }
            }

        }
        // A Check judged by a call is gated as a grant of that call is (12.1, FS-951).
        out.extend(crate::judging::grant_reasons(&d.db, &project, user, m, &|tool, call| entry.may_call(tool, call)));
    }
    Ok(if out.is_empty() { Ok(project) } else { Err(out) })
}

/// What refuses a Project's declaration beside the schema: a reserved name, a member that lists
/// `Project`, and a policy that is not registered or that relaxes the owner's (FS-300).
pub fn project_reasons(d: &Drome, m: &Value) -> Result<Vec<String>, String> {
    let name = m["metadata"]["name"].as_str().unwrap_or_default();
    let spec = &m["spec"];
    let mut out = Vec::new();
    if name == SHARED {
        out.push(format!("/metadata/name: {SHARED} is reserved: it is drome's own project, which only the owner writes"));
    }
    if m["metadata"]["project"].is_string() {
        out.push("/metadata/project: a Project belongs to no project".to_string());
    }
    for (i, member) in spec["members"].as_array().into_iter().flatten().enumerate() {
        if member["kinds"].as_array().into_iter().flatten().any(|k| k == "Project") {
            out.push(format!(
                "/spec/members/{i}/kinds: project-not-declarable: {} may not declare a Project: only the owner does",
                member["principal"].as_str().unwrap_or_default()
            ));
        }
    }
    if let Some(r) = spec["policy"].as_str() {
        match crate::admission::resolve(&d.db, name, "Policy", r) {
            Ok((resolved, policy)) => {
                for reason in tighten_reasons(&owner_policy(d)?, &policy["spec"]) {
                    out.push(format!("/spec/policy: {resolved}: {reason}"));
                }
            }
            Err(e) => out.push(format!("/spec/policy: {e}")),
        }
    }
    Ok(out)
}

/// What refuses a new version of a policy that a project names as its own: that it relaxes the
/// owner's (FS-300). A project whose policy goes loose is refused at that registration.
pub fn policy_reasons(d: &Drome, project: &str, m: &Value) -> Result<Vec<String>, String> {
    if project == SHARED || project == PROJECTLESS {
        return Ok(vec![]);
    }
    let name = m["metadata"]["name"].as_str().unwrap_or_default();
    let names_it = spec(&d.db, project)?["policy"].as_str().is_some_and(|r| {
        let (n, v) = parse_ref(r).unwrap_or_default();
        n == name && v.is_none() && !r.starts_with(&format!("{SHARED}/"))
    });
    if !names_it {
        return Ok(vec![]);
    }
    Ok(tighten_reasons(&owner_policy(d)?, &m["spec"])
        .into_iter()
        .map(|r| format!("/spec: the project {project} has {name} as its policy: {r}"))
        .collect())
}

/// The name of the Policy of `shared` that is the owner's policy (FS-961).
pub const OWNER_POLICY: &str = "owner";

/// The owner's policy now: the newest version of the Policy `owner` of `shared`, as
/// `owner@<version>` with its spec, read each time so that a version the owner applies is in force
/// with no restart; none where `shared` holds none (FS-961).
pub fn owner_layer(db: &Db) -> Result<Option<(String, Value)>, String> {
    Ok(db
        .resolve_in(SHARED, "Policy", OWNER_POLICY, None)
        .map_err(|e| e.to_string())?
        .map(|(v, m)| (format!("{OWNER_POLICY}@{v}"), m["spec"].clone())))
}

/// The owner's policy's spec now, the base policy alone, `{}`, where `shared` holds no Policy
/// `owner` (FS-961).
pub fn owner_policy(d: &Drome) -> Result<Value, String> {
    Ok(owner_layer(&d.db)?.map(|(_, spec)| spec).unwrap_or(json!({})))
}

/// Each field of `project` that is looser than `owner`'s, as `policy.<field>: <value> relaxes the
/// owner's <value> (FS-300)`. A field either omits is not compared: one the project omits follows
/// the owner's, and one the owner omits sets no limit to tighten.
pub fn tighten_reasons(owner: &Value, project: &Value) -> Vec<String> {
    let mut out = Vec::new();
    let mut relaxes = |field: &str, theirs: &Value, ours: &Value| {
        out.push(format!("policy.{field}: {theirs} relaxes the owner's {ours} (FS-300)"));
    };
    for field in ["maxWidth", "blockLimit"] {
        if let (Some(p), Some(o)) = (project[field].as_f64(), owner[field].as_f64()) {
            if p > o {
                relaxes(field, &project[field], &owner[field]);
            }
        }
    }
    if let (Some(p), Some(o)) = (project["maxResources"].as_object(), owner["maxResources"].as_object()) {
        for (dimension, value) in p {
            if let (Some(pv), Some(ov)) = (value.as_f64(), o.get(dimension).and_then(Value::as_f64)) {
                if pv > ov {
                    relaxes(&format!("maxResources.{dimension}"), value, &o[dimension]);
                }
            }
        }
    }
    // A wait's limit is the owner's, or the base policy's 60 seconds where the owner declares
    // none: a project may lower it, never raise it (9.2, FS-460).
    if let Some(p) = project["agora"]["waitSeconds"].as_u64() {
        let o = owner["agora"]["waitSeconds"].as_u64().unwrap_or(crate::conversations::WAIT_SECONDS);
        if p > o {
            relaxes("agora.waitSeconds", &project["agora"]["waitSeconds"], &json!(o));
        }
    }
    // The session's responses trusted where the owner's policy says untrusted (4.10, FS-706).
    if project["sessionResponses"] == "trusted" && owner["sessionResponses"] == "untrusted" {
        relaxes("sessionResponses", &project["sessionResponses"], &owner["sessionResponses"]);
    }
    if project["isolation"] == "partial" && owner["isolation"] == "full" {
        relaxes("isolation", &project["isolation"], &owner["isolation"]);
    }
    if let (Some(p), Some(o)) = (project["reservedForPerson"].as_array(), owner["reservedForPerson"].as_array()) {
        if o.iter().any(|c| !p.contains(c)) {
            relaxes("reservedForPerson", &project["reservedForPerson"], &owner["reservedForPerson"]);
        }
    }
    // Placement (FS-962): for each confidentiality both have an entry for, and each list both
    // have, a model or a tool the project lists and the owner does not.
    for (level, kind, name, listed) in crate::labels::placement_relaxed(owner, project) {
        out.push(format!("policy.placement: {name} relaxes the owner's {kind} for {level} content, {listed} (FS-300)"));
    }
    out
}

/// The policy a project names as its layer between the owner's and a job's, as a reference: its
/// `policy`, if it declares one.
pub fn policy_of(db: &Db, project: &str) -> Result<Option<String>, String> {
    Ok(spec(db, project)?["policy"].as_str().map(str::to_string))
}

/// The period of the project's budget `t` falls in, `(index, start, end)`: periods run in fixed
/// lengths from the project's creation, in UTC (FS-301). None for a project with no budget.
pub fn period_at(db: &Db, project: &str, t: SystemTime) -> Result<Option<(i64, SystemTime, SystemTime)>, String> {
    let Some(secs) = spec_held(db, project)?["budget"]["periodSeconds"].as_u64().filter(|s| *s > 0) else { return Ok(None) };
    let Some(created) = db.created_in(PROJECTLESS, "Project", project).map_err(|e| e.to_string())? else { return Ok(None) };
    let created = humantime::parse_rfc3339(&created).map_err(|e| format!("the creation of the project {project}: {e}"))?;
    let index = t.duration_since(created).unwrap_or_default().as_secs() / secs;
    let start = created + Duration::from_secs(index * secs);
    Ok(Some((index as i64, start, start + Duration::from_secs(secs))))
}

/// The period a job admitted now is charged to, as its `admitted` record names it:
/// `{"index", "start", "end"}`.
pub fn period_now(db: &Db, project: &str) -> Result<Option<Value>, String> {
    Ok(period_at(db, project, db::clock())?.map(|(index, start, end)| json!({"index": index, "start": db::at(start), "end": db::at(end)})))
}

/// What refuses a new job of the project: its spend in the period now has reached its cap
/// (FS-301), a reason naming the rule, the project and the period.
pub fn budget_reasons(db: &Db, project: &str) -> Result<Vec<String>, String> {
    let Some(period) = period_now(db, project)? else { return Ok(vec![]) };
    let index = period["index"].as_i64().unwrap_or_default();
    let (spent, cap) = db.project_period(project, index).map_err(|e| e.to_string())?;
    match cap {
        Some(cap) if spent + 1e-9 >= cap => Ok(vec![format!(
            "project-budget: the project {project} has spent {spent:.6} US dollars of its cap of {cap} in its period {index}: no job of it is admitted until the period turns"
        )]),
        _ => Ok(vec![]),
    }
}

/// The host that holds the execution detail of the project's calls: its `storage.detailLogsHost`,
/// or this host's name (FS-303).
pub fn detail_host(d: &Drome, project: &str) -> String {
    spec(&d.db, project).ok().and_then(|s| s["storage"]["detailLogsHost"].as_str().map(str::to_string)).unwrap_or_else(|| d.host.clone())
}

/// The host that holds the detail of a job's calls: its project's.
pub fn detail_host_of_job(d: &Drome, job: &str) -> String {
    let project = d.db.job_project(job).ok().flatten().unwrap_or_else(|| DEFAULT.into());
    detail_host(d, &project)
}

/// What `project(name)` answers: the project's versions, its spec in force, and its spend in the
/// current period and the last ten, `{"index", "spentUsd", "capUsd"}`.
pub fn answer(d: &Drome, name: &str) -> Result<Option<Value>, String> {
    let versions: Vec<Value> = d
        .db
        .versions_in(PROJECTLESS, "Project", name)
        .map_err(|e| e.to_string())?
        .into_iter()
        .map(|(v, by, at, digest)| json!({"version": v, "by": by, "at": at, "digest": digest}))
        .collect();
    if versions.is_empty() && name != DEFAULT && name != SHARED {
        return Ok(None);
    }
    let spec = spec_held(&d.db, name)?;
    let mut periods = Vec::new();
    if let Some((current, _, _)) = period_at(&d.db, name, db::clock())? {
        for index in (0.max(current - 10)..=current).rev() {
            let (spent, cap) = d.db.project_period(name, index).map_err(|e| e.to_string())?;
            periods.push(json!({"index": index, "spentUsd": spent, "capUsd": cap}));
        }
    }
    let implicit = versions.is_empty();
    let deleted = deleted_at(&d.db, name)?.map(|at| json!({"at": at}));
    Ok(Some(json!({
        "deleted": deleted,
        "name": name, "implicit": implicit, "versions": versions, "spec": spec,
        "version": d.db.versions_in(PROJECTLESS, "Project", name).map_err(|e| e.to_string())?.last().map(|v| v.0),
        "periods": periods,
        "cacheScope": crate::cache::scope(&d.instance, name),
    })))
}

/// The hosts that hold a detail log of the project, with how many each holds.
pub fn detail_hosts(d: &Drome, name: &str) -> Result<Vec<Value>, String> {
    let jobs = d.db.jobs_of_project(name).map_err(|e| e.to_string())?;
    let counts = d.details.count_by_host(&jobs, &d.host).map_err(|e| e.to_string())?;
    Ok(counts.into_iter().map(|(host, count)| json!({"host": host, "count": count})).collect())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_project_policy_that_relaxes_a_limit_of_the_owners_names_the_field() {
        let owner = json!({"maxWidth": 4, "isolation": "full", "reservedForPerson": ["acts"], "maxResources": {"gpus": 1}});
        let r = tighten_reasons(&owner, &json!({"maxWidth": 6}));
        assert_eq!(r.len(), 1);
        assert!(r[0].starts_with("policy.maxWidth: 6 relaxes the owner's 4"));
        assert!(tighten_reasons(&owner, &json!({"maxWidth": 2, "isolation": "full"})).is_empty());
        let r = tighten_reasons(&owner, &json!({"isolation": "partial", "reservedForPerson": [], "maxResources": {"gpus": 2}}));
        assert_eq!(r.len(), 3, "{r:?}");
    }

    /// FS-981 to FS-984: a deleted Project is no project of its members, its name stays taken, and
    /// its versions and its spend's periods are still there to read.
    #[test]
    fn a_deleted_project_is_no_project_and_its_name_stays_taken() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("drome.db")).unwrap();
        let pa = json!({"kind": "Project", "metadata": {"name": "pa", "version": 1},
                        "spec": {"members": [{"principal": "u", "kinds": ["Model"], "tools": []}], "budget": {"usd": 1, "periodSeconds": 3600}}});
        db.register_in(PROJECTLESS, "Project", "pa", Some(1), &pa, "owner").unwrap();
        assert_eq!(projects_of(&db, "u").unwrap(), vec!["default".to_string(), "pa".to_string()]);
        assert!(deleted_reason(&db, "pa").unwrap().is_none());
        db.delete_object(PROJECTLESS, "Project", "pa", "owner").unwrap();
        assert!(declared(&db, "pa").unwrap().is_none() && !exists(&db, "pa").unwrap());
        assert!(entry(&db, "pa", "u").unwrap().is_none(), "it has no members");
        assert_eq!(projects_of(&db, "u").unwrap(), vec!["default".to_string()]);
        assert!(names(&db).unwrap().is_empty());
        assert_eq!(names_ever(&db).unwrap(), vec!["pa".to_string()]);
        let reason = deleted_reason(&db, "pa").unwrap().unwrap();
        assert!(reason.contains("pa") && reason.contains("deleted"), "{reason}");
        assert!(period_at(&db, "pa", db::clock()).unwrap().is_some(), "its periods still read");
    }

    #[test]
    fn a_field_the_owner_leaves_unset_sets_no_limit() {
        assert!(tighten_reasons(&json!({}), &json!({"maxWidth": 60, "isolation": "partial"})).is_empty());
    }

    #[test]
    fn an_entry_lists_tools_by_name_whatever_version_or_project() {
        let e = Entry::of(&json!({"principal": "sa", "kinds": ["Job"], "tools": ["probe-reads"]}));
        assert!(e.lists("Job") && !e.lists("Tool"));
        assert!(e.may_use("probe-reads@2") && e.may_use("shared/probe-reads") && !e.may_use("probe-acts"));
        let every = Entry { every: true, ..Entry::default() };
        assert!(every.lists("Policy") && every.may_use("anything"));
    }
}
