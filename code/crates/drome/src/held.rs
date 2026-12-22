// SPDX-License-Identifier: Apache-2.0

//! What drome holds, and ending it (areas 5.28 to 5.30; ARCHITECTURE.md, "What drome holds, from
//! areas 5.28 to 5.30").
//!
//! - **`views`** lists what `view` reads: the Schedules of a project, by name, then its jobs, the
//!   last admitted first; what is live, and with `all` a cancelled Schedule and a job that has its
//!   outcome (FS-842, FS-843).
//! - **`delete`** ends an object of any registered kind, the owner's alone, by a Dataset's rules
//!   (FS-845 to FS-852): refused while something live names it; its versions stay, marked; what it
//!   held outside its record goes with it. A Project is deleted once it holds nothing live, and
//!   its name then stays taken (FS-981 to FS-984).
//! - **`move`** takes an object out of its project and into `default` (FS-985, FS-986): its
//!   versions are recorded there as they were, and what it holds is read through the move.
//! - **`withdraw`** takes an approval back (FS-853): the approval is moved to the ended ones, and
//!   what is outside is then used no more (`standing`, which the gateway, the proxy and the
//!   conversations ask before each use, FS-855).
use std::sync::Arc;

use axum::body::Bytes;
use axum::extract::connect_info::ConnectInfo;
use axum::extract::{Json, Path, Query, State};
use axum::http::StatusCode;
use serde_json::{Value, json};

use crate::Drome;
use crate::admission::{self, parse_qref};
use crate::api::{ApiError, Peer, asks_all, callers_project, user_name};
use crate::db;
use crate::records::Kind;

type Result<T> = std::result::Result<T, ApiError>;

/// The kinds `delete` ends (FS-845).
pub const DELETABLE: &[&str] = &["Model", "Tool", "Check", "Policy", "Secret", "Conversation", "Role", "Template", "Dataset", "Schedule"];
/// The kinds `move` takes to the project `default` (FS-985).
pub const MOVABLE: &[&str] = &["Model", "Tool", "Check", "Policy", "Role", "Template", "Dataset", "Conversation"];
/// The kinds an approval is of, and `withdraw` takes back (FS-853).
pub const APPROVED: &[&str] = &["Model", "Tool", "Conversation", "Schedule"];
/// The reason of an attempt a withdrawal ended, and of its node's question (FS-855).
pub const WITHDRAWN: &str = "approval-withdrawn";

const DEFAULT_LIMIT: usize = 100;
const MOST_LIMIT: usize = 1000;

fn caller(peer: &Peer) -> String {
    peer.uid.map(user_name).unwrap_or_else(|| "unknown".into())
}

fn refuse(status: StatusCode, code: &'static str, why: impl std::fmt::Display) -> ApiError {
    ApiError::new(status, code, format!("{code}: {why}"))
}

// --- views

#[derive(serde::Deserialize)]
pub struct ViewsQuery {
    kind: Option<String>,
    name: Option<String>,
    schedule: Option<String>,
    since: Option<String>,
    limit: Option<String>,
    all: Option<String>,
    project: Option<String>,
}

fn filled(v: Option<String>) -> Option<String> {
    v.filter(|s| !s.is_empty())
}

/// `GET /v0/views?kind=&name=&schedule=&since=&limit=&all=&project=` (5.28, FS-842, FS-843):
/// `{"views": [...], "truncated": <bool>}` of the caller's project, as `objects` takes it. The
/// project's Schedules, by name, then its jobs, the last admitted first. Without `all`, what is
/// live: no cancelled Schedule, no job that has its outcome. `kind` is `Job` or `Schedule`,
/// anything else `bad-kind`; `name` keeps the entries of that name; `schedule` the jobs that
/// Schedule's firings admitted, and no Schedule; `since` the jobs admitted at or after it;
/// `limit` the most jobs answered, 100 where left out and 1,000 at most, `truncated` saying
/// that jobs were left out by it.
pub async fn views(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Query(q): Query<ViewsQuery>) -> Result<Json<Value>> {
    let user = caller(&peer);
    let kind = filled(q.kind);
    if let Some(k) = kind.as_deref().filter(|k| !["Job", "Schedule"].contains(k)) {
        return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, "bad-kind", format!("{k} is not listed by views, which lists the kinds Job and Schedule; what is declared is listed by objects")));
    }
    let malformed = |why: String| ApiError::new(StatusCode::BAD_REQUEST, "malformed", why);
    let limit = match filled(q.limit) {
        None => DEFAULT_LIMIT,
        Some(l) => l.parse::<usize>().ok().filter(|n| *n >= 1).ok_or_else(|| malformed(format!("limit is a whole number of at least 1, not {l}")))?.min(MOST_LIMIT),
    };
    let since = match filled(q.since) {
        None => None,
        Some(s) => Some(db::at(humantime::parse_rfc3339_weak(&s).map_err(|e| malformed(format!("since is a time, as 2026-11-24T08:00:00Z, not {s}: {e}")))?)),
    };
    let all = asks_all(q.all.as_deref());
    let named = filled(q.project).map_or(Value::Null, Value::String);
    let project = callers_project(&d, &user, &named, "the list")?;
    // The owner lists the jobs a deleted Project left, which has no members (FS-982).
    if crate::projects::entry(&d.db, &project, &user).map_err(ApiError::internal)?.is_none() && !crate::projects::reads_what_it_left(&d, &project, &user).map_err(ApiError::internal)? {
        return Err(ApiError::new(
            StatusCode::FORBIDDEN,
            "refused",
            format!("other-project: {user} is no member of the project {project}, and lists only what a project of theirs holds"),
        ));
    }
    let name = filled(q.name);
    let of_schedule = filled(q.schedule);
    let mut out: Vec<Value> = Vec::new();
    if kind.as_deref() != Some("Job") && of_schedule.is_none() {
        for s in d.db.names_in(&project, "Schedule").map_err(ApiError::internal)? {
            if name.as_deref().is_some_and(|n| n != s) {
                continue;
            }
            if let Some(e) = crate::schedule::listed(&d, &project, &s).map_err(ApiError::internal)? {
                if all || e["state"] != "cancelled" {
                    out.push(e);
                }
            }
        }
    }
    let mut truncated = false;
    if kind.as_deref() != Some("Schedule") {
        let mut jobs = 0usize;
        for j in d.db.jobs_listed(&project).map_err(ApiError::internal)? {
            if !all && j.outcome.is_some() {
                continue;
            }
            if name.as_deref().is_some_and(|n| n != j.name) {
                continue;
            }
            let fired = j.schedule.as_ref().and_then(|s| s["name"].as_str().map(|n| json!({"name": n, "firing": s["firing"]})));
            if let Some(s) = of_schedule.as_deref() {
                if fired.as_ref().is_none_or(|f| f["name"] != s) {
                    continue;
                }
            }
            if since.as_deref().is_some_and(|s| j.admitted.as_str() < s) {
                continue;
            }
            if jobs == limit {
                truncated = true;
                break;
            }
            jobs += 1;
            // Its state as `view` answers it: suspended while its suspension lasts (5.14).
            let state = if j.suspended && j.outcome.is_none() { "suspended".to_string() } else { j.state.clone() };
            let mut e = json!({"kind": "Job", "id": j.id, "name": j.name, "project": project, "version": j.version, "state": state, "admitted": j.admitted});
            if let Some(o) = &j.outcome {
                e["outcome"] = json!(o);
            }
            if let Some(f) = fired {
                e["schedule"] = f;
            }
            out.push(e);
        }
    }
    Ok(Json(json!({"views": out, "truncated": truncated})))
}

// --- delete

#[derive(serde::Deserialize)]
pub struct InProject {
    project: Option<String>,
}

/// Every reference a job's admission resolved, as `(kind, reference)`: what its nodes run on,
/// are granted, are checked by, take their Role from and join, with its policy layers, its
/// channel, its contract's checks and judge, and its Template.
fn names_of_job(d: &Drome, job: &str) -> std::result::Result<Vec<(&'static str, String)>, String> {
    let mut out: Vec<(&'static str, String)> = Vec::new();
    let mut push = |kind: &'static str, v: &Value| {
        if let Some(s) = v.as_str().filter(|s| !s.is_empty()) {
            out.push((kind, s.to_string()));
        }
    };
    let list = |v: &Value| v.as_array().cloned().unwrap_or_default();
    for n in crate::runner::admitted_nodes(d, job)? {
        let n = serde_json::to_value(&n).map_err(|e| e.to_string())?;
        push("Model", &n["model"]);
        push("Model", &n["judge"]);
        push("Model", &n["resolver"]["model"]);
        push("Role", &n["role"]);
        for (kind, field) in [("Model", "pool"), ("Model", "attemptModels"), ("Tool", "tools"), ("Check", "invariants"), ("Check", "checks"), ("Check", "fuseChecks"), ("Conversation", "agora")] {
            for v in list(&n[field]) {
                push(kind, &v);
            }
        }
        for v in list(&n["resolver"]["tools"]) {
            push("Tool", &v);
        }
        for m in list(&n["models"]) {
            push("Model", &m["name"]);
        }
    }
    if let Some(a) = d.db.bodies(job, crate::records::Admitted::KIND).map_err(|e| e.to_string())?.first() {
        push("Policy", &a["policy"]);
        push("Policy", &a["policies"]["owner"]);
        push("Policy", &a["policies"]["project"]);
        push("Policy", &a["policies"]["job"]);
        push("Tool", &a["notify"]);
        push("Model", &a["acceptance"]["judge"]);
        push("Template", &a["template"]);
        for v in list(&a["acceptance"]["checks"]) {
            push("Check", &v);
        }
    }
    Ok(out)
}

/// Every reference a job's declaration makes, as `names_of_job` gives a job's: what a Schedule's
/// job would name at its next firing.
fn names_of_spec(job: &Value) -> Vec<(&'static str, String)> {
    let mut out: Vec<(&'static str, String)> = Vec::new();
    let mut push = |kind: &'static str, v: &Value| {
        if let Some(s) = v.as_str().filter(|s| !s.is_empty()) {
            out.push((kind, s.to_string()));
        }
    };
    let list = |v: &Value| v.as_array().cloned().unwrap_or_default();
    push("Policy", &job["policy"]);
    push("Template", &job["template"]);
    push("Model", &job["accepts"]["judge"]);
    for v in list(&job["accepts"]["checks"]) {
        push("Check", &v);
    }
    for n in list(&job["nodes"]) {
        push("Model", &n["model"]);
        push("Role", &n["role"]);
        push("Model", &n["fuse"]["judge"]);
        push("Model", &n["resolver"]["model"]);
        for (kind, v) in [
            ("Model", &n["pool"]),
            ("Model", &n["attemptModels"]),
            ("Model", &n["escalation"]["pool"]),
            ("Tool", &n["tools"]),
            ("Tool", &n["resolver"]["tools"]),
            ("Check", &n["output"]["invariants"]),
            ("Check", &n["output"]["checks"]),
            ("Check", &n["fuse"]["checks"]),
            ("Conversation", &n["agora"]),
        ] {
            for r in list(v) {
                push(kind, &r);
            }
        }
        for i in list(&n["inputs"]) {
            push("Model", &i["model"]);
        }
    }
    out
}

/// Why a Schedule's job, declared in `project`, cannot be registered for what it names (FS-847):
/// each object it names that was deleted, by its name alone or with a version, as admission
/// refuses a job that names one. What it names that is not registered is its firing's to refuse,
/// as before.
pub fn deleted_reasons(d: &Drome, project: &str, job: &Value) -> Vec<String> {
    let mut out = Vec::new();
    for (kind, reference) in names_of_spec(job) {
        if let Err(e) = admission::resolve(&d.db, project, kind, &reference) {
            if e.contains(": deleted: ") && !out.contains(&e) {
                out.push(format!("/spec/job: {e}"));
            }
        }
    }
    out
}

/// Whether `reference`, made from `from`, names the object `name` of `project`: by its name,
/// whatever version, read in `from` and then `shared` as every reference is.
fn names_it(reference: &str, from: &str, project: &str, name: &str) -> bool {
    let Ok((qualified, n, _)) = parse_qref(reference) else { return false };
    if n != name {
        return false;
    }
    match qualified {
        Some(q) => q == project,
        None => from == project || project == db::SHARED,
    }
}

/// What keeps the object from being deleted (FS-846): each job with no outcome yet that names
/// it as admission resolved it, each Schedule not cancelled whose job names it, and, for a
/// Policy, each declared Project that names it as its policy.
fn users_of(d: &Drome, project: &str, kind: &str, name: &str) -> std::result::Result<(Vec<String>, Vec<String>, Vec<String>), String> {
    let mut jobs = Vec::new();
    for id in d.db.unfinished_jobs().map_err(|e| e.to_string())? {
        if d.db.job(&id).map_err(|e| e.to_string())?.is_none_or(|j| j.outcome.is_some()) {
            continue;
        }
        let from = d.db.job_project(&id).map_err(|e| e.to_string())?.unwrap_or_else(|| db::DEFAULT.into());
        if names_of_job(d, &id)?.iter().any(|(k, r)| *k == kind && names_it(r, &from, project, name)) {
            jobs.push(id);
        }
    }
    let mut schedules = Vec::new();
    for (sname, manifest) in crate::schedule::live(d)? {
        let from = d.db.project_holding("Schedule", &sname, None).map_err(|e| e.to_string())?.unwrap_or_else(|| db::DEFAULT.into());
        if names_of_spec(&manifest["spec"]["job"]).iter().any(|(k, r)| *k == kind && names_it(r, &from, project, name)) {
            schedules.push(sname);
        }
    }
    let mut projects = Vec::new();
    if kind == "Policy" {
        for p in crate::projects::names(&d.db)? {
            if crate::projects::policy_of(&d.db, &p)?.is_some_and(|r| names_it(&r, &p, project, name)) {
                projects.push(p);
            }
        }
    }
    Ok((jobs, schedules, projects))
}

/// A deleted Conversation's messages (FS-849): each erased at the agora that holds it, and what
/// drome kept of them removed. What the answer gives as `agora`.
async fn erase_conversation(d: &Drome, project: &str, name: &str) -> Value {
    let place = crate::conversations::place(d, project, name);
    let erased: std::result::Result<u64, String> = match &place {
        Ok(p) => async {
            let held = crate::agora_client::messages(d, p, 0, crate::conversations::max_bytes(p)).await.map_err(|f| f.text(p))?;
            let mut n = 0;
            for m in &held {
                let Some(seq) = m["seq"].as_u64() else { continue };
                if m["erased"] == true {
                    continue;
                }
                crate::agora_client::erase(d, p, seq).await.map_err(|f| f.text(p))?;
                let _ = d.db.set_agora_erased(project, name, seq);
                n += 1;
            }
            Ok(n)
        }
        .await,
        Err(e) => Err(e.clone()),
    };
    // What drome kept of them: each copy's bytes, whatever its agora answered.
    match d.db.messages(project, name, 0) {
        Ok(copies) => {
            for c in copies {
                if let Err(e) = d.store.remove(&c.message) {
                    d.log(format!("the copy of message {} of the Conversation {name} of {project} could not be removed: {e}", c.seq));
                }
            }
        }
        Err(e) => d.log(format!("the copies of the Conversation {name} of {project} could not be read: {e}")),
    }
    d.db.forget_texts();
    match erased {
        Ok(n) => json!({"state": "erased", "messages": n}),
        Err(why) => {
            let endpoint = place.map(|p| p.endpoint).unwrap_or_else(|_| "drome's own agora".into());
            d.log(format!("the Conversation {name} of {project} is deleted, and its agora at {endpoint} was not reached: {why}"));
            json!({"state": "not-reached", "endpoint": endpoint, "reason": why})
        }
    }
}

/// The delete of the Project `name` by the owner `user` (FS-981): it names no project. `default`,
/// `shared` and `drome` are refused `built-in`; one not declared, or deleted already, `not-found`;
/// one that holds an object not deleted, of a kind `delete` ends, or a job with no outcome yet, or
/// that another Project not deleted names in `acceptsExportsFrom`, `in-use`, the reason naming each
/// with its kind, so that the owner reads from it what is left to do. Otherwise the deletion is
/// recorded, and nothing goes with it: its finished jobs, its Imports, its deleted objects'
/// versions and its recorded spend stay, the owner's alone to read (FS-982).
fn delete_project(d: &Drome, user: &str, name: &str) -> Result<Json<Value>> {
    use crate::projects::{DEFAULT, SHARED};
    if [DEFAULT, SHARED, crate::defaults::RESERVED].contains(&name) {
        return Err(refuse(StatusCode::CONFLICT, "built-in", format!("the Project {name} is drome's own, and is not deleted")));
    }
    if let Some(at) = crate::projects::deleted_at(&d.db, name).map_err(ApiError::internal)? {
        return Err(ApiError::not_found(format!("not-found: the Project {name} was deleted at {at}")));
    }
    if crate::projects::declared(&d.db, name).map_err(ApiError::internal)?.is_none() {
        return Err(ApiError::not_found(format!("not-found: no Project {name} is declared")));
    }
    let mut objects: Vec<Value> = Vec::new();
    for (kind, held, version) in d.db.newest_in(name, None).map_err(ApiError::internal)? {
        if DELETABLE.contains(&kind.as_str()) && d.db.version_deleted(name, &kind, &held, version).map_err(ApiError::internal)?.is_none() {
            objects.push(json!({"kind": kind, "name": held}));
        }
    }
    let mut jobs: Vec<String> = Vec::new();
    for id in d.db.unfinished_jobs().map_err(ApiError::internal)? {
        if d.db.job(&id).map_err(ApiError::internal)?.is_none_or(|j| j.outcome.is_some()) {
            continue;
        }
        if d.db.job_project(&id).map_err(ApiError::internal)?.as_deref() == Some(name) {
            jobs.push(id);
        }
    }
    let mut projects: Vec<String> = Vec::new();
    for p in crate::projects::names(&d.db).map_err(ApiError::internal)? {
        let accepts = crate::projects::spec(&d.db, &p).map_err(ApiError::internal)?["acceptsExportsFrom"].as_array().is_some_and(|l| l.iter().any(|f| f == name));
        if p != name && accepts {
            projects.push(p);
        }
    }
    if !objects.is_empty() || !jobs.is_empty() || !projects.is_empty() {
        let mut by: Vec<String> = objects.iter().map(|o| format!("the {} {}", o["kind"].as_str().unwrap_or_default(), o["name"].as_str().unwrap_or_default())).collect();
        by.extend(jobs.iter().map(|j| format!("the job {j}, not finished")));
        by.extend(projects.iter().map(|p| format!("the Project {p}, which accepts exports from it")));
        return Err(refuse(
            StatusCode::CONFLICT,
            "in-use",
            format!("the Project {name} holds what is live: {}: it is deleted once each object is deleted or moved, each job has finished and no Project accepts exports from it (FS-981)", by.join(", ")),
        )
        .with("objects", json!(objects))
        .with("jobs", json!(jobs))
        .with("projects", json!(projects)));
    }
    let (version, at) = d.db.delete_object(db::PROJECTLESS, "Project", name, user).map_err(ApiError::internal)?;
    d.log(format!("the Project {name} deleted by {user} at version {version}: its name stays taken, and what it left is the owner's to read"));
    Ok(Json(json!({"kind": "Project", "name": name, "project": name, "version": version, "at": at})))
}

/// `POST /v0/objects/<kind>/<name>/move?project=` (FS-985, FS-986): the owner's alone, refused
/// `not-the-owner` before anything is read. A Secret, a Schedule, a Project, a Job and an Import
/// are `not-movable`, a Project naming no project; a kind that is none of the eight, `bad-kind`;
/// an object of the project `drome`, `built-in`; one of `default`, `already-there`; one not
/// registered in the project named, or deleted or moved already, `not-found`; one in use, as a
/// delete says, `in-use`; one whose kind and name `default` holds or has held, `name-taken`.
/// Otherwise the object's versions are recorded in `default` as they were, with its approvals, and
/// what it holds outside its record follows: a Dataset's items by its key, a Conversation's copies
/// and its place at drome's agora, a kept Tool's `/state`. The answer: `{"kind", "name",
/// "version", "from", "to", "at"}`.
pub async fn move_object(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path((kind, name)): Path<(String, String)>, Query(q): Query<InProject>) -> Result<Json<Value>> {
    let user = caller(&peer);
    let to = crate::projects::DEFAULT;
    if !crate::projects::is_owner(&d, &user) {
        return Err(refuse(StatusCode::FORBIDDEN, "not-the-owner", format!("{user} is not the owner, who alone moves an object to {to} (FS-986)")));
    }
    let unmovable = |why: &str| refuse(StatusCode::UNPROCESSABLE_ENTITY, "not-movable", format!("the {kind} {name} is not moved: {why}"));
    match kind.as_str() {
        "Secret" => return Err(unmovable("a project's secrets never leave it, and its value is set again where it is wanted")),
        "Schedule" => return Err(unmovable("a Schedule is cancelled and deleted, and its versions and firings stay readable")),
        "Project" => return Err(unmovable("a Project belongs to no project")),
        "Job" => return Err(unmovable("a job belongs to the project it was admitted in, for good")),
        crate::api::IMPORT => return Err(unmovable("what a project received from another is kept there, every version of it")),
        k if !MOVABLE.contains(&k) => {
            return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, "bad-kind", format!("{k} is not a kind move takes to {to}: the kinds are {}", MOVABLE.join(", "))));
        }
        _ => {}
    }
    let named = filled(q.project).map_or(Value::Null, Value::String);
    let from = callers_project(&d, &user, &named, "the move")?;
    if from == crate::defaults::RESERVED {
        return Err(match crate::defaults::built_in(&name, None).filter(|_| kind == "Check") {
            Some(_) => refuse(StatusCode::CONFLICT, "built-in", format!("the Check {name} of the project drome is drome's own, and is not moved")),
            None => ApiError::not_found(format!("not-found: the project drome holds no {kind} {name}")),
        });
    }
    let found = d.db.resolve_in(&from, &kind, &name, None).map_err(ApiError::internal)?;
    let (version, manifest) = found.ok_or_else(|| ApiError::not_found(format!("not-found: no {kind} {name} is registered in {from}")))?;
    match d.db.version_gone(&from, &kind, &name, version).map_err(ApiError::internal)? {
        Some(db::Gone::Deleted { at }) => {
            return Err(ApiError::not_found(format!("not-found: the {kind} {name} of {from} was deleted at {at}, and nothing was applied under its name since")));
        }
        Some(db::Gone::Moved { to, at }) => {
            return Err(ApiError::not_found(format!("not-found: the {kind} {name} of {from} was moved to {to} at {at}, and nothing was applied under its name since")));
        }
        None => {}
    }
    if from == to {
        return Err(refuse(StatusCode::CONFLICT, "already-there", format!("the {kind} {name} is an object of {to} already")));
    }
    let (jobs, schedules, projects) = if kind == "Dataset" {
        let (jobs, schedules) = crate::datasets::users_of(&d, &name).map_err(ApiError::internal)?;
        (jobs, schedules, vec![])
    } else {
        users_of(&d, &from, &kind, &name).map_err(ApiError::internal)?
    };
    if !jobs.is_empty() || !schedules.is_empty() || !projects.is_empty() {
        let mut by: Vec<String> = jobs.iter().map(|j| format!("the job {j}")).collect();
        by.extend(schedules.iter().map(|s| format!("the Schedule {s}")));
        by.extend(projects.iter().map(|p| format!("the Project {p}, as its policy")));
        return Err(refuse(StatusCode::CONFLICT, "in-use", format!("the {kind} {name} is named by {}: it is moved once nothing live names it (FS-986)", by.join(", ")))
            .with("jobs", json!(jobs))
            .with("schedules", json!(schedules))
            .with("projects", json!(projects)));
    }
    if !d.db.versions_in(to, &kind, &name).map_err(ApiError::internal)?.is_empty() {
        return Err(refuse(
            StatusCode::CONFLICT,
            "name-taken",
            format!("{to} holds, or has held, a {kind} {name}: its versions would collide with those of the {kind} {name} of {from}, which keeps its numbers"),
        ));
    }
    // A kept Tool's servers stop where it was before its record moves, so that none of them
    // writes its `/state` while that goes with it.
    let kept = kind == "Tool" && manifest["spec"]["server"].is_object();
    if kept {
        crate::kept::stop_all(&d, &from, &name).await;
    }
    let (version, at) = d.db.move_object(&from, &kind, &name, to, &user).map_err(ApiError::internal)?;
    if kept {
        crate::kept::moved(&d, &from, &name, to);
    }
    d.log(format!("the {kind} {name} of {from} moved to {to} by {user} at version {version}"));
    Ok(Json(json!({"kind": kind, "name": name, "version": version, "from": from, "to": to, "project": to, "at": at})))
}

/// `DELETE /v0/objects/<kind>/<name>?project=` (5.29, FS-845 to FS-852): the owner's alone,
/// refused `not-the-owner` before anything is read. A Job and an Import are `not-deletable`; a
/// Project is deleted as `delete_project` says, naming no project (FS-981); a
/// kind that is none of the ten, `bad-kind`; an object of the project `drome`, `built-in`; one
/// not registered, or deleted already, `not-found`; one in use, `in-use`, naming what uses it; a
/// Schedule not cancelled, `in-use`, naming `cancel`. Otherwise the deletion is recorded, then
/// what the object held outside its record goes: a Secret's values, a Conversation's messages,
/// the approvals that stand of it, a started Tool's state, a Dataset's content as area 5.22
/// says. The answer: `{"kind", "name", "project", "version", "at"}`, a Dataset's also what area
/// 5.22 gives, a Conversation's also `agora`.
pub async fn delete(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path((kind, name)): Path<(String, String)>, Query(q): Query<InProject>) -> Result<Json<Value>> {
    let user = caller(&peer);
    if !crate::projects::is_owner(&d, &user) {
        return Err(refuse(StatusCode::FORBIDDEN, "not-the-owner", format!("{user} is not the owner, who alone deletes an object: a delete cannot be undone (FS-852)")));
    }
    match kind.as_str() {
        "Project" => return delete_project(&d, &user, &name),
        "Job" => {
            return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, "not-deletable", format!("the Job {name} is not deleted: a job that runs is stopped with cancel, and its log is kept")));
        }
        // What a project received is not ended (FS-869; OQ-78, 2b).
        crate::api::IMPORT => {
            return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, "not-deletable", format!("the Import {name} is not deleted: what a project received from another is kept, every version of it")));
        }
        k if !DELETABLE.contains(&k) => {
            return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, "bad-kind", format!("{k} is not a kind delete ends: the kinds are {}", DELETABLE.join(", "))));
        }
        _ => {}
    }
    let named = filled(q.project).map_or(Value::Null, Value::String);
    let asked = callers_project(&d, &user, &named, "the delete")?;
    if asked == crate::defaults::RESERVED {
        return Err(match crate::defaults::built_in(&name, None).filter(|_| kind == "Check") {
            Some(_) => refuse(StatusCode::CONFLICT, "built-in", format!("the Check {name} of the project drome is drome's own, and is not deleted")),
            None => ApiError::not_found(format!("not-found: the project drome holds no {kind} {name}")),
        });
    }
    if kind == "Dataset" {
        // A Dataset is found by its name, as area 5.22 reads it, and is refused as it says.
        let project = crate::datasets::project_of(&d, &name)?;
        let record = crate::datasets::delete_now(&d, &name, &user).await?;
        let version = d.db.resolve_in(&project, "Dataset", &name, None).map_err(ApiError::internal)?.map(|(v, _)| v);
        let mut out = record;
        out["kind"] = json!("Dataset");
        out["name"] = json!(name);
        out["project"] = json!(project);
        out["version"] = json!(version);
        return Ok(Json(out));
    }
    let found = d.db.resolve_from(&asked, &kind, &name, None).map_err(ApiError::internal)?;
    let (project, version, manifest) = found.ok_or_else(|| ApiError::not_found(format!("not-found: no {kind} {name} is registered in {asked} or shared")))?;
    if let Some(at) = d.db.object_deleted(&project, &kind, &name).map_err(ApiError::internal)? {
        return Err(ApiError::not_found(format!("not-found: the {kind} {name} of {project} was deleted at {at}, and nothing was applied under its name since")));
    }
    // Held, for a Schedule, so that no look that began before the delete makes a firing after it.
    let _held = if kind == "Schedule" { Some(crate::schedule::LOCK.lock().await) } else { None };
    if kind == "Schedule" && d.db.schedule_cancelled(&name).map_err(ApiError::internal)?.is_none() {
        return Err(refuse(
            StatusCode::CONFLICT,
            "in-use",
            format!("the Schedule {name} is not cancelled: cancel stops what runs, and delete then removes what is declared (FS-851)"),
        ));
    }
    let (jobs, schedules, projects) = users_of(&d, &project, &kind, &name).map_err(ApiError::internal)?;
    if !jobs.is_empty() || !schedules.is_empty() || !projects.is_empty() {
        let mut by: Vec<String> = jobs.iter().map(|j| format!("the job {j}")).collect();
        by.extend(schedules.iter().map(|s| format!("the Schedule {s}")));
        by.extend(projects.iter().map(|p| format!("the Project {p}, as its policy")));
        return Err(refuse(StatusCode::CONFLICT, "in-use", format!("the {kind} {name} is named by {}: it is deleted once nothing live names it (FS-846)", by.join(", ")))
            .with("jobs", json!(jobs))
            .with("schedules", json!(schedules))
            .with("projects", json!(projects)));
    }
    let (declared, at) = d.db.delete_object(&project, &kind, &name, &user).map_err(ApiError::internal)?;
    let mut out = json!({"kind": kind, "name": name, "project": project, "version": declared.max(version), "at": at});
    // The approvals that stand of it end with it (FS-850): for every project, of an object of
    // `shared`; for its own project otherwise.
    let ended = match kind.as_str() {
        "Model" | "Tool" | "Conversation" => {
            let only = (project != db::SHARED).then_some(project.as_str());
            d.db.end_outside_approvals(&kind, &name, None, only, &user, "deleted").map_err(ApiError::internal)?
        }
        "Schedule" => d.db.end_schedule_approvals(&name, None, &project, &user, "deleted").map_err(ApiError::internal)?,
        _ => vec![],
    };
    match kind.as_str() {
        "Secret" => d.db.erase_secret(&project, &name).map_err(ApiError::internal)?,
        "Conversation" => out["agora"] = erase_conversation(&d, &project, &name).await,
        "Tool" if manifest["spec"]["server"].is_object() => {
            // Its kept servers stop, and its one /state goes, before the delete is answered
            // (11.4, FS-916, FS-917).
            crate::kept::delete(&d, &project, &name).await;
            let removed = crate::tool_units::remove_states_of(&d, &name);
            if removed > 0 {
                d.log(format!("the Tool {name} of {project} is deleted: the state of {removed} of its calls' contents is removed"));
            }
        }
        _ => {}
    }
    d.log(format!("the {kind} {name} of {project} deleted by {user} at version {declared}; {} approvals ended with it", ended.len()));
    Ok(Json(out))
}

// --- approvals, and their withdrawal

/// An approval as the listings give it: `{"kind", "name", "version", "project", "digest", "by",
/// "at"}`.
pub fn approval_json(a: &db::OutsideApproval) -> Value {
    json!({"kind": a.kind, "name": a.name, "version": a.version, "project": a.project, "digest": a.digest, "by": a.by, "at": a.at})
}

/// One that ended, with `ended`, `{"at", "by", "why"}` (FS-854).
pub fn ended_json(e: &db::EndedApproval) -> Value {
    let mut out = approval_json(&e.approval);
    out["ended"] = json!({"at": e.ended_at, "by": e.ended_by, "why": e.why});
    out
}

/// What a withdrawal answers (FS-853): the version, its digest, who withdrew it and when.
fn withdrawn_json(e: &db::EndedApproval) -> Value {
    let a = &e.approval;
    json!({
        "kind": a.kind, "name": a.name, "version": a.version, "project": a.project, "digest": a.digest,
        "by": e.ended_by, "at": e.ended_at, "approved": {"by": a.by, "at": a.at},
    })
}

fn only_owner(d: &Drome, user: &str) -> Result<()> {
    if crate::projects::is_owner(d, user) {
        return Ok(());
    }
    Err(refuse(StatusCode::FORBIDDEN, "not-the-owner", format!("only the owner withdraws an approval, and {user} is not the owner")))
}

/// `POST /v0/outside-approvals/withdraw` with the body of `POST /v0/outside-approvals` (5.30,
/// FS-853): ends the standing approval of that version of an outside Model, Tool or Conversation
/// for the project, the latest version the project reads where none is named. Refused
/// `not-the-owner`, and `not-approved` where no approval of that version stands.
pub async fn withdraw_outside(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, body: Bytes) -> Result<Json<Value>> {
    let user = caller(&peer);
    only_owner(&d, &user)?;
    let b: Value = serde_json::from_slice(&body).map_err(|e| ApiError::new(StatusCode::BAD_REQUEST, "malformed", format!("the body is not JSON: {e}")))?;
    let malformed = || ApiError::new(StatusCode::BAD_REQUEST, "malformed", "a withdrawal is {\"kind\", \"name\"}, with \"version\" and \"project\" optional");
    let (Some(kind), Some(name)) = (b["kind"].as_str(), b["name"].as_str()) else { return Err(malformed()) };
    if !["Tool", "Model", "Conversation"].contains(&kind) {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", format!("{kind}: only a Tool, a Model or a Conversation is approved as from outside; a Schedule's approval is withdrawn at its own route")));
    }
    let named_version = match &b["version"] {
        Value::Null => None,
        v => Some(v.as_u64().ok_or_else(malformed)?),
    };
    let project = callers_project(&d, &user, &b["project"], "the withdrawal")?;
    // No version named: the latest the project reads, as an approval takes it (FS-438).
    let version = match named_version {
        Some(v) => v,
        None => {
            let found = d.db.resolve_from(&project, kind, name, None).map_err(ApiError::internal)?;
            found.map(|(_, v, _)| v).ok_or_else(|| ApiError::not_found(format!("not-found: the project {project} reads no {kind} {name}")))?
        }
    };
    let mut ended = d.db.end_outside_approvals(kind, name, Some(version), Some(&project), &user, "withdrawn").map_err(ApiError::internal)?;
    let Some(e) = ended.pop() else {
        return Err(refuse(StatusCode::CONFLICT, "not-approved", format!("no approval of the {kind} {name} version {version} stands for the project {project}")));
    };
    d.log(format!("the approval of the {kind} {name} version {version} for {project} withdrawn by {user}"));
    Ok(Json(withdrawn_json(&e)))
}

/// `POST /v0/schedules/<name>/withdraw` with `{}` or `{"version": n}` (FS-853, FS-857): ends the
/// standing approval of that version of the Schedule, its latest where none is named. From then
/// on it fires as one whose version was never approved does.
pub async fn withdraw_schedule(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(name): Path<String>, body: Bytes) -> Result<Json<Value>> {
    let user = caller(&peer);
    only_owner(&d, &user)?;
    let malformed = || ApiError::new(StatusCode::BAD_REQUEST, "malformed", "the body names the version whose approval is withdrawn, or none for the latest: {\"version\": n}");
    let body: Value = if body.is_empty() { json!({}) } else { serde_json::from_slice(&body).map_err(|_| malformed())? };
    let versions = d.db.versions_of("Schedule", &name).map_err(ApiError::internal)?;
    let Some(latest) = versions.last() else { return Err(ApiError::not_found(format!("not-found: no Schedule {name} is registered"))) };
    let version = match &body["version"] {
        Value::Null => latest.0,
        v => v.as_u64().ok_or_else(malformed)?,
    };
    let project = d.db.project_holding("Schedule", &name, None).map_err(ApiError::internal)?.unwrap_or_else(|| db::DEFAULT.into());
    // Held, so that a firing decided before the withdrawal is not recorded after it.
    let _held = crate::schedule::LOCK.lock().await;
    let mut ended = d.db.end_schedule_approvals(&name, Some(version), &project, &user, "withdrawn").map_err(ApiError::internal)?;
    let Some(e) = ended.pop() else {
        return Err(refuse(StatusCode::CONFLICT, "not-approved", format!("no approval of the Schedule {name} version {version} stands")));
    };
    d.log(format!("the approval of the Schedule {name} version {version} withdrawn by {user}"));
    Ok(Json(withdrawn_json(&e)))
}

/// Why an attempt of `project` may not use version `version` of the object `name` of `kind` now
/// (FS-855): it is marked as from outside, and no approval of that version stands for the
/// project. None for an object not marked so, or approved. The reason names the object and its
/// version. Admission checked the approval's digest (FS-308); a version never changes, so what
/// is asked here is only whether the approval still stands.
pub fn withdrawn(d: &Drome, project: &str, kind: &str, name: &str, version: u64, spec: &Value) -> std::result::Result<Option<String>, String> {
    if spec["outside"] != true {
        return Ok(None);
    }
    match d.db.outside_approval(kind, name, version, project).map_err(|e| e.to_string())? {
        Some(_) => Ok(None),
        None => Ok(Some(format!(
            "{WITHDRAWN}: the {kind} {name} version {version} is from outside the trust boundary, and no approval of the owner stands of {name}@{version} for the project {project}: it is used no more until the owner approves it again"
        ))),
    }
}

/// Whether a failure's reason is a withdrawal's: its node is then blocked with a question for a
/// person, whatever its class would decide (FS-855).
pub fn is_withdrawal(reason: &str) -> bool {
    reason.starts_with(WITHDRAWN)
}

/// Before an attempt uses what is outside (FS-855): where its approval was withdrawn, the request,
/// the call, the post or the read is not sent, and the attempt ends `failed`, `policy` from
/// `structural`, its reason `approval-withdrawn` naming the object and its version. What the
/// attempt's loop is then told, or None where the approval stands.
pub async fn stop_if_withdrawn(d: &Arc<Drome>, a: &Arc<crate::runner::Attempt>, kind: &str, name: &str, version: u64, spec: &Value) -> std::result::Result<Option<Value>, crate::unit_api::Fault> {
    let project = crate::runner::project_of(d, &a.job);
    let Some(why) = withdrawn(d, &project, kind, name, version, spec).map_err(|e| crate::unit_api::Fault::internal(&e))? else { return Ok(None) };
    let ending = crate::runner::Ending::fail("policy", "structural", &why, vec![]);
    Ok(Some(crate::gateway::ended(&crate::runner::end(d, a, ending).await)))
}

/// `stop_if_withdrawn`, for the Conversations the attempt joined: `only` that one, before a post
/// to it, or each of them, before a read of them all.
pub async fn stop_if_conversation_withdrawn(d: &Arc<Drome>, a: &Arc<crate::runner::Attempt>, only: Option<&str>) -> std::result::Result<Option<Value>, crate::unit_api::Fault> {
    let internal = |e: String| crate::unit_api::Fault::internal(&e);
    let project = crate::runner::project_of(d, &a.job);
    let joined = match only {
        Some(c) => vec![c.to_string()],
        None => crate::conversations::joined(d, a).map_err(internal)?,
    };
    for c in joined {
        let Some((version, manifest)) = d.db.resolve_in(&project, "Conversation", &c, None).map_err(|e| internal(e.to_string()))? else { continue };
        if let Some(stop) = stop_if_withdrawn(d, a, "Conversation", &c, version, &manifest["spec"]).await? {
            return Ok(Some(stop));
        }
    }
    Ok(None)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_reference_names_an_object_of_its_own_project_or_of_shared() {
        assert!(names_it("tm@2", "pa", "pa", "tm"));
        assert!(names_it("tm", "pa", "shared", "tm"));
        assert!(!names_it("tm@1", "pb", "pa", "tm"), "a job of pb reads nothing of pa");
        assert!(!names_it("tmx@1", "pa", "pa", "tm"));
        assert!(names_it("shared/tm@1", "pa", "shared", "tm"));
        assert!(!names_it("shared/tm@1", "pa", "pa", "tm"));
    }

    fn opened(dir: &tempfile::TempDir) -> db::Db {
        db::Db::open(&dir.path().join("drome.db")).unwrap()
    }

    /// FS-985: a moved object reads in `default` at each version, numbered as before, with the
    /// deletion that took an earlier one and the approval that stood; where it was, each version
    /// it had then is marked moved, and a later one is not. All of it survives a restart.
    #[test]
    fn a_moved_object_reads_where_it_is_as_it_was_and_marked_where_it_left() {
        let dir = tempfile::tempdir().unwrap();
        let m = |v: u64| json!({"kind": "Model", "metadata": {"name": "tm", "version": v, "project": "pa"}, "spec": {"endpoint": format!("http://m/{v}"), "outside": true}});
        {
            let db = opened(&dir);
            assert_eq!(db.register_in("pa", "Model", "tm", Some(1), &m(1), "owner").unwrap(), 1);
            db.delete_object("pa", "Model", "tm", "owner").unwrap();
            assert_eq!(db.register_in("pa", "Model", "tm", None, &m(2), "owner").unwrap(), 2);
            let approval = db::OutsideApproval { kind: "Model".into(), name: "tm".into(), version: 2, project: "pa".into(), digest: "d".into(), by: "owner".into(), at: String::new() };
            db.approve_outside(&approval).unwrap();
            let (version, _) = db.move_object("pa", "Model", "tm", db::DEFAULT, "owner").unwrap();
            assert_eq!(version, 2);
        }
        let db = opened(&dir);
        for v in [1, 2] {
            let (_, there) = db.resolve_in(db::DEFAULT, "Model", "tm", Some(v)).unwrap().unwrap();
            assert_eq!(there["spec"], m(v)["spec"], "its spec is not rewritten");
            assert_eq!(there["metadata"]["project"], "default");
        }
        assert!(matches!(db.version_gone(db::DEFAULT, "Model", "tm", 1).unwrap(), Some(db::Gone::Deleted { .. })), "the delete that took version 1 came with it");
        assert_eq!(db.version_gone(db::DEFAULT, "Model", "tm", 2).unwrap(), None);
        assert!(matches!(db.version_gone("pa", "Model", "tm", 1).unwrap(), Some(db::Gone::Deleted { .. })), "deleted before it was moved");
        assert_eq!(db.version_moved("pa", "Model", "tm", 2).unwrap().map(|(to, _)| to).as_deref(), Some("default"));
        assert!(db.object_deleted("pa", "Model", "tm").unwrap().is_some(), "gone from pa, as a deleted one is");
        assert!(db.outside_approval("Model", "tm", 2, db::DEFAULT).unwrap().is_some(), "the approval stands for default");
        assert!(db.outside_approval("Model", "tm", 2, "pa").unwrap().is_none());
        assert_eq!(db.moves_from("pa", "Model", "tm").unwrap(), (2, 1));
        assert_eq!(db.moved_from(db::DEFAULT, "Model", "tm").unwrap().as_deref(), Some("pa"));
        // The name is free where it was, the next version following on.
        assert_eq!(db.register_in("pa", "Model", "tm", None, &m(3), "owner").unwrap(), 3);
        assert_eq!(db.version_gone("pa", "Model", "tm", 3).unwrap(), None);
        assert!(db.version_moved("pa", "Model", "tm", 2).unwrap().is_some());
        assert_eq!(db.resolve_in(db::DEFAULT, "Model", "tm", None).unwrap().unwrap().0, 2, "default's is not pa's new one");
    }

    /// FS-987: a version a job registered reads in `default` with the record it had where it was
    /// registered, which is not rewritten; a version the owner applied reads with none; and a
    /// version registered afterwards under the name it left is not the moved Model's.
    #[test]
    fn a_moved_models_registration_is_read_through_the_move() {
        let dir = tempfile::tempdir().unwrap();
        let db = opened(&dir);
        let m = |w: &str| json!({"kind": "Model", "metadata": {"name": "rm"}, "spec": {"weights": w}});
        let row = |call: &str, digest: &str| db::RegistrationRow {
            project: "pa".into(),
            kind: "Model".into(),
            name: "rm".into(),
            version: 0,
            job: "j2".into(),
            node: "g1".into(),
            call: call.into(),
            digest: digest.into(),
            receipt: "r".repeat(64),
            comparison: Some(3),
            answer: json!({"answer": "allow"}),
            at: String::new(),
        };
        db.register_in("pa", "Model", "rm", Some(1), &m("w1"), "owner").unwrap();
        assert_eq!(db.register_made("pa", m("w2"), "owner", &row("c1", "d2")).unwrap(), 2);
        let before = db.registration_of("pa", "Model", "rm", 2).unwrap().unwrap();
        assert!(db.registration_of(db::DEFAULT, "Model", "rm", 2).unwrap().is_none(), "not default's before the move");
        db.move_object("pa", "Model", "rm", db::DEFAULT, "owner").unwrap();
        let there = db.registration_of(db::DEFAULT, "Model", "rm", 2).unwrap().unwrap();
        assert_eq!(
            (there.project.as_str(), there.job.as_str(), there.node.as_str(), there.call.as_str(), there.digest.as_str(), there.receipt.as_str(), there.comparison, &there.answer, there.at.as_str()),
            ("pa", "j2", "g1", "c1", "d2", before.receipt.as_str(), Some(3), &before.answer, before.at.as_str()),
            "the record it had, naming the project it was registered in"
        );
        assert!(db.registration_of(db::DEFAULT, "Model", "rm", 1).unwrap().is_none(), "the owner's version has none");
        // The name, free where it was, is registered again there: version 3 of pa is another Model's.
        assert_eq!(db.register_made("pa", m("w3"), "owner", &row("c2", "d3")).unwrap(), 3);
        assert_eq!(db.register_in(db::DEFAULT, "Model", "rm", None, &m("w4"), "owner").unwrap(), 3);
        assert!(db.registration_of(db::DEFAULT, "Model", "rm", 3).unwrap().is_none(), "default's version 3 was applied, not registered");
        assert_eq!(db.registration_of("pa", "Model", "rm", 3).unwrap().unwrap().digest, "d3");
        // One registered in default after the move is default's own.
        assert_eq!(db.register_made(db::DEFAULT, m("w5"), "owner", &db::RegistrationRow { project: db::DEFAULT.into(), ..row("c3", "d5") }).unwrap(), 4);
        assert_eq!(db.registration_of(db::DEFAULT, "Model", "rm", 4).unwrap().unwrap().project, "default");
    }

    /// FS-988: a move out of `shared` ends every approval that stands of the object, for whichever
    /// project, as `moved`, by the mover at the move's time, and none goes to `default`; another
    /// object's approvals are left alone.
    #[test]
    fn a_move_out_of_shared_ends_every_approval_of_the_object() {
        let dir = tempfile::tempdir().unwrap();
        let db = opened(&dir);
        let m = |name: &str| json!({"kind": "Model", "metadata": {"name": name, "version": 1}, "spec": {"endpoint": "http://m", "outside": true}});
        let approve = |name: &str, project: &str| {
            let a = db::OutsideApproval { kind: "Model".into(), name: name.into(), version: 1, project: project.into(), digest: "d".into(), by: "owner".into(), at: String::new() };
            db.approve_outside(&a).unwrap();
        };
        for name in ["om", "other"] {
            db.register_in(db::SHARED, "Model", name, Some(1), &m(name), "owner").unwrap();
        }
        for project in ["pa", "pb", db::DEFAULT] {
            approve("om", project);
        }
        approve("other", "pa");
        let (_, at) = db.move_object(db::SHARED, "Model", "om", db::DEFAULT, "owner").unwrap();
        for project in ["pa", "pb", db::DEFAULT, db::SHARED] {
            assert!(db.outside_approval("Model", "om", 1, project).unwrap().is_none(), "none stands for {project}");
        }
        let ended = db.ended_approvals().unwrap();
        let mut for_projects: Vec<&str> = ended.iter().map(|e| e.approval.project.as_str()).collect();
        for_projects.sort();
        assert_eq!(for_projects, ["default", "pa", "pb"]);
        for e in &ended {
            assert_eq!((e.approval.name.as_str(), e.ended_by.as_str(), e.why.as_str(), e.ended_at.as_str()), ("om", "owner", "moved", at.as_str()));
        }
        assert!(db.outside_approval("Model", "other", 1, "pa").unwrap().is_some(), "another object's stands");
        // Approved in default afterwards, it is a new record.
        approve("om", db::DEFAULT);
        assert!(db.outside_approval("Model", "om", 1, db::DEFAULT).unwrap().is_some());
        assert_eq!(db.ended_approvals().unwrap().len(), 3);
    }

    /// FS-985: a moved Dataset's items stay under the key they had, which `default` reads; the
    /// name, applied again where it was, is another Dataset with no item; and a delete in
    /// `default` afterwards is not one of the project it left.
    #[test]
    fn a_moved_datasets_items_are_read_through_the_move() {
        let dir = tempfile::tempdir().unwrap();
        let db = opened(&dir);
        let manifest = json!({"kind": "Dataset", "metadata": {"name": "ds", "version": 1}, "spec": {}});
        db.register_in("pa", "Dataset", "ds", Some(1), &manifest, "owner").unwrap();
        let key = db.dataset_key("pa", "ds").unwrap();
        db.import_entries(&key, 1, &[("a".to_string(), "d1".to_string()), ("b".to_string(), "d2".to_string())], "owner").unwrap();
        db.move_object("pa", "Dataset", "ds", db::DEFAULT, "owner").unwrap();
        assert_eq!(db.dataset_key(db::DEFAULT, "ds").unwrap(), key, "no item is copied");
        assert!(db.dataset_deleted(&key).unwrap().is_none());
        assert_eq!(db.dataset_rows_at(&key, db.dataset_version(&key).unwrap()).unwrap().len(), 2);
        let left = db.dataset_key("pa", "ds").unwrap();
        assert_eq!(left, "pa~1/ds");
        assert_eq!(db.dataset_deleted(&left).unwrap().unwrap()["moved"]["to"], "default", "pa reads no Dataset under the name");
        assert_eq!(db.register_in("pa", "Dataset", "ds", None, &manifest, "owner").unwrap(), 2);
        assert!(db.dataset_deleted(&left).unwrap().is_none(), "applied again");
        assert_eq!(db.dataset_version(&left).unwrap(), 0, "another Dataset, with no item");
        assert_eq!(db::dataset_key_name(&left), "ds");
        db.delete_dataset(&key, "owner", 2, 2, 0, &[]).unwrap();
        assert!(db.dataset_deleted(&key).unwrap().is_some());
        assert!(matches!(db.version_gone(db::DEFAULT, "Dataset", "ds", 1).unwrap(), Some(db::Gone::Deleted { .. })));
        assert!(matches!(db.version_gone("pa", "Dataset", "ds", 1).unwrap(), Some(db::Gone::Moved { .. })), "moved, not deleted, where it was");
        assert_eq!(db.version_gone("pa", "Dataset", "ds", 2).unwrap(), None);
        assert!(db.dataset_deleted(&left).unwrap().is_none(), "pa's new one is untouched by default's delete");
    }

    #[test]
    fn a_schedules_job_names_what_its_nodes_and_its_contract_name() {
        let job = json!({
            "policy": "pol", "accepts": {"checks": ["c2"], "judge": "tj"},
            "nodes": [{"name": "n1", "model": "tm", "tools": ["t1@1"], "role": "r1", "agora": ["cv"],
                       "output": {"checks": ["c1@2"], "invariants": ["inv"]}, "inputs": [{"model": "mw"}]}],
        });
        let got = names_of_spec(&job);
        for want in [("Policy", "pol"), ("Check", "c2"), ("Model", "tj"), ("Model", "tm"), ("Tool", "t1@1"), ("Role", "r1"), ("Conversation", "cv"), ("Check", "c1@2"), ("Check", "inv"), ("Model", "mw")] {
            assert!(got.contains(&(want.0, want.1.to_string())), "{want:?} in {got:?}");
        }
    }
}
