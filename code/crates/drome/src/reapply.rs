// SPDX-License-Identifier: Apache-2.0

//! Re-applying a declaration (ARCHITECTURE.md, "drome's API, from area 5.5"; FUNCTIONAL-SPECS.md,
//! 5.5, FS-274 to FS-279, FS-358, FS-359, FS-365): an `apply` of a Job whose name is that of a job
//! of the project that has not finished.
//!
//! - **What it compares** is the declaration in force, from the store, with the new one: only a
//!   job's `nodes` may differ (FS-358). A node it adds joins the graph; one it no longer has is
//!   cancelled, its act in progress settling first (FS-276); one it changes is left alone if it has
//!   not started, takes the change at its next attempt if it is running, and, if it has finished,
//!   is re-derived as a replacement, its readers made stale by the machinery of area 2.3 (FS-275).
//! - **What it refuses** is a change to a finished node that made an `acts` call (FS-365), and
//!   any change that would make finished work run again other than as a replacement (FS-277);
//!   with every other reason the declaration has.
//! - **A finished node is re-derived once none of its readers is running**, so that an attempt
//!   that was running finishes as it was (FS-275) and is not stopped as a stale reader would be.
//!   The `reapplied` record says which nodes are to be re-derived; whether each has been is what
//!   the log shows, so that `resume` goes on after a restart.
use std::collections::{BTreeSet, VecDeque};
use std::sync::Arc;
use std::time::Duration;

use serde_json::{Value, json};

use crate::Drome;
use crate::admission::{self, Answer};
use crate::canon;
use crate::db::{JobRow, NodeRow};
use crate::projects::DEFAULT as DEFAULT_PROJECT;
use crate::records::*;
use crate::runner::{self, Attempt, Ending, Start};

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// The job of the manifest name `name` that has not finished, if there is one: the one a Job of
/// that name re-applies (FS-243).
pub fn target(d: &Drome, name: &str) -> Result<Option<JobRow>, String> {
    let mut found = None;
    for id in d.db.jobs_named(name).map_err(err)? {
        if let Some(j) = d.db.job(&id).map_err(err)?.filter(|j| j.outcome.is_none() && !j.cancelled) {
            found = Some(j);
        }
    }
    Ok(found)
}

/// The project of the job's declarer, as its `admitted` record holds it.
fn project_of(d: &Drome, job: &str) -> Result<String, String> {
    let admitted = d.db.bodies(job, Admitted::KIND).map_err(err)?;
    Ok(admitted.first().and_then(|a| a["project"].as_str()).unwrap_or(DEFAULT_PROJECT).to_string())
}

/// Who may re-apply: a person, not the scheduling agent, of the job's project (FS-359). Each reason
/// names its rule.
fn who_reasons(d: &Drome, user: &str, job: &JobRow) -> Result<Vec<String>, String> {
    if d.scheduling_agent.as_deref() == Some(user) {
        return Ok(vec![format!("not-a-person: {user} is the scheduling agent, and only a person re-applies a declaration")]);
    }
    let ours = project_of(d, &job.job_id)?;
    if crate::projects::entry(&d.db, &ours, user)?.is_none() {
        let theirs = crate::projects::project_of(&d.db, user);
        return Ok(vec![format!("other-project: {user} is of the project {theirs}, and {} is a job of the project {ours}", job.name)]);
    }
    Ok(vec![])
}

fn nodes_of(decl: &Value) -> Vec<Value> {
    decl["spec"]["nodes"].as_array().cloned().unwrap_or_default()
}

fn name_of(node: &Value) -> String {
    node["name"].as_str().unwrap_or_default().to_string()
}

fn empty_changes() -> Value {
    json!({"added": [], "cancelled": [], "rederived": [], "stale": [], "next": [], "checks": []})
}

/// The version of a resolved reference, `name@version`.
fn version_of(r: &str) -> Option<u64> {
    r.rsplit_once('@').and_then(|(_, v)| v.parse().ok())
}

/// Each Check a node's output contract names without a version, resolved again to its newest
/// (5.27, FS-758): `{"node", "check", "from", "to"}` for each that moved from what the node is
/// admitted with now, the nodes' admitted records with them moved, and FS-197's refusal for one
/// whose newest version is flagged. A Check named `name@version`, `accepts` and a fuse's Checks
/// are left as admitted.
fn unpinned_checks(d: &Drome, project: &str, nodes: &[Value], current: &[AdmittedNode]) -> Result<(Vec<Value>, Vec<AdmittedNode>, Vec<String>), String> {
    let (mut changes, mut moved, mut reasons) = (Vec::new(), Vec::new(), Vec::new());
    for (i, node) in nodes.iter().enumerate() {
        let name = name_of(node);
        let Some(cur) = current.iter().find(|c| c.name == name) else { continue };
        let mut next = cur.clone();
        let mut any = false;
        for field in ["invariants", "checks"] {
            for (j, r) in node["output"][field].as_array().into_iter().flatten().enumerate() {
                let Some(r) = r.as_str().filter(|r| !r.contains('@')) else { continue };
                if let Some(v) = admission::flagged(&d.db, project, r) {
                    reasons.push(format!(
                        "/spec/nodes/{i}/output/{field}/{j}: {name} declares the check {r}, whose newest version, {r}@{v}, is flagged as \
                         having passed wrong work: no version of it is used until a later one is registered without the flag"
                    ));
                    continue;
                }
                let Ok((now, _)) = admission::resolve(&d.db, project, "Check", r) else { continue };
                let list = if field == "invariants" { &mut next.invariants } else { &mut next.checks };
                let Some(old) = list.get(j).cloned().filter(|old| *old != now) else { continue };
                changes.push(json!({"node": name, "check": r, "from": version_of(&old), "to": version_of(&now)}));
                list[j] = now;
                any = true;
            }
        }
        if any {
            moved.push(next);
        }
    }
    Ok((changes, moved, reasons))
}

/// The calls of `acts` class the node has made, in any attempt.
fn acts_calls(d: &Drome, job: &str, node: &str) -> Result<Vec<String>, String> {
    let mut out = Vec::new();
    for a in d.db.attempts(job, node).map_err(err)? {
        for c in d.db.calls(job, &a.attempt).map_err(err)? {
            if c.class.as_deref() == Some("acts") {
                out.push(c.call);
            }
        }
    }
    Ok(out)
}

/// Whether a node has come to its end: an outcome recorded, and nothing running, blocked or
/// waiting to start.
fn ended(n: &NodeRow) -> bool {
    n.outcome.is_some() && !matches!(n.state.as_str(), "running" | "blocked" | "admitted")
}

fn answer(job: &JobRow, declared: Option<u64>, outcome: &'static str, changes: Value) -> Answer {
    Answer { kind: "Job".into(), name: job.name.clone(), version: declared, outcome, job: Some(job.job_id.clone()), reasons: vec![], changes: Some(changes), extra: None }
}

/// Re-applies `m` to `job`, or says what it would do if `dry_run`, or refuses it with every
/// reason.
pub fn apply(d: &Arc<Drome>, m: &Value, user: &str, dry_run: bool, job: &JobRow) -> Result<Answer, String> {
    let declared = m["metadata"]["version"].as_u64();
    let refuse = |reasons: Vec<String>| Answer {
        kind: "Job".into(),
        name: job.name.clone(),
        version: declared,
        outcome: "refused",
        job: None,
        reasons,
        changes: None,
        extra: None,
    };
    let who = who_reasons(d, user, job)?;
    if !who.is_empty() {
        return Ok(refuse(who));
    }
    let bytes = admission::declaration_bytes(m);
    let to = canon::sha256(&bytes);
    let from = job.declaration.clone();
    let id = job.job_id.as_str();
    let project = project_of(d, id)?;
    let current = runner::admitted_nodes(d, id)?;
    // The same declaration: the record of the re-application, and nothing else (FS-274) but the
    // newest version of each Check a node names without one (5.27, FS-758).
    if to == from {
        let (checks, moved, reasons) = unpinned_checks(d, &project, &nodes_of(m), &current)?;
        if !reasons.is_empty() {
            return Ok(refuse(reasons));
        }
        let mut changes = empty_changes();
        changes["checks"] = json!(checks);
        if !dry_run {
            let resolved: serde_json::Map<String, Value> = moved.iter().map(|n| (n.name.clone(), json!(n))).collect();
            let rec = Reapplied { from, to, by: user.into(), changes: changes.clone(), resolved: Value::Object(resolved) };
            d.db.append(id, "", &[rec.record()]).map_err(err)?;
        }
        return Ok(answer(job, declared, if dry_run { "dry-run" } else { "reapplied" }, changes));
    }
    let old: Value = serde_json::from_slice(&d.store.get(&from).map_err(err)?.ok_or("the job's declaration is not in the store")?).map_err(err)?;
    let mut reasons = Vec::new();
    // Nothing but a job's nodes may be changed by re-applying (FS-358).
    let (os, ns) = (&old["spec"], &m["spec"]);
    let mut fields: BTreeSet<&String> = BTreeSet::new();
    fields.extend(os.as_object().into_iter().flat_map(|o| o.keys()));
    fields.extend(ns.as_object().into_iter().flat_map(|o| o.keys()));
    for k in fields.into_iter().filter(|k| *k != "nodes") {
        let (a, b) = (os.get(k.as_str()).filter(|v| !v.is_null()), ns.get(k.as_str()).filter(|v| !v.is_null()));
        if a != b {
            reasons.push(format!("/spec/{k}: a re-application changes the nodes of a job and nothing else, and {k} is not one of them"));
        }
    }
    // Admitted again, its references resolved to the current versions (FS-248).
    let host = d.host();
    let admitted = match admission::admit_job_on(&d.db, &project, &to, m, &host) {
        Ok(a) => Some(a),
        Err(r) => {
            reasons.extend(r);
            None
        }
    };
    let (old_nodes, new_nodes) = (nodes_of(&old), nodes_of(m));
    let find = |list: &[Value], n: &str| list.iter().find(|x| x["name"] == n).cloned();
    let added: Vec<String> = new_nodes.iter().map(name_of).filter(|n| find(&old_nodes, n).is_none()).collect();
    let removed: Vec<String> = old_nodes.iter().map(name_of).filter(|n| find(&new_nodes, n).is_none()).collect();
    for n in &added {
        if d.db.node(id, n).map_err(err)?.is_some() {
            reasons.push(format!("/spec/nodes: {n} names a node of {} that was created at run time", job.name));
        }
    }
    // A node removed is cancelled, and every node created below it (FS-276).
    let mut cancelled = Vec::new();
    for n in &removed {
        for x in std::iter::once(n.clone()).chain(crate::growth::below(d, id, n)?) {
            if !cancelled.contains(&x) {
                cancelled.push(x);
            }
        }
    }
    let (mut rederived, mut next) = (Vec::new(), Vec::new());
    let mut changed = Vec::new();
    for node in &new_nodes {
        let name = name_of(node);
        let Some(before) = find(&old_nodes, &name) else { continue };
        if before == *node {
            continue;
        }
        changed.push(name.clone());
        let Some(row) = d.db.node(id, &name).map_err(err)? else { continue };
        match row.state.as_str() {
            "success" => {
                let acts = acts_calls(d, id, &name)?;
                if !acts.is_empty() {
                    reasons.push(format!(
                        "/spec/nodes: {name} has made the acts calls {}, and changing it would run it again: an act wanted again is a new node",
                        acts.join(", ")
                    ));
                    continue;
                }
                // Finished work is history: it is not moved after what has not finished (FS-277).
                for src in admission::sources_of(node) {
                    let done = d.db.node(id, &src).map_err(err)?.is_some_and(|s| s.state == "success")
                        && crate::staleness::current_output(d, id, &src)?.is_some();
                    if !done {
                        reasons.push(format!(
                            "/spec/nodes: {name} has finished, and would now read {src}, which has not: completed work is not rescheduled"
                        ));
                    }
                }
                rederived.push(name);
            }
            "running" | "blocked" | "stale" => next.push(name),
            _ => {}
        }
    }
    // The readers of a node re-derived: stale once it publishes another output (FS-139).
    let mut stale: Vec<String> = Vec::new();
    for r in &rederived {
        if let Some((artifact, _)) = crate::staleness::current_output(d, id, r)? {
            for x in crate::staleness::readers(d, id, r, &artifact)? {
                if !cancelled.contains(&x.node) && !stale.contains(&x.node) {
                    stale.push(x.node);
                }
            }
        }
    }
    // Each Check a node names without a version, at its newest (5.27, FS-758): a changed node's
    // comes with its admission; an unchanged node's record is replaced with it moved.
    let (checks, moved, check_reasons) = unpinned_checks(d, &project, &new_nodes, &current)?;
    let extra: Vec<String> = check_reasons.into_iter().filter(|r| !reasons.contains(r)).collect();
    reasons.extend(extra);
    if !reasons.is_empty() {
        return Ok(refuse(reasons));
    }
    let changes = json!({"added": added, "cancelled": cancelled, "rederived": rederived, "stale": stale, "next": next, "checks": checks});
    if dry_run {
        return Ok(answer(job, declared, "dry-run", changes));
    }
    // What a changed or added node resolves to, now (FS-248); a node left as it was keeps what it
    // was pinned to.
    let mut resolved = serde_json::Map::new();
    // A node naming a Role is resolved again only if it changed, and runs on what it resolves to
    // now (8.1); the others keep the declaration they were resolved to.
    for r in admitted.iter().flat_map(|a| &a.resolved) {
        d.store.put(&r.bytes()).map_err(err)?;
    }
    let admitted_nodes = admitted.map(|a| a.records[0].body["nodes"].clone()).unwrap_or_default();
    for n in admitted_nodes.as_array().into_iter().flatten() {
        let name = n["name"].as_str().unwrap_or_default();
        if added.iter().chain(&changed).any(|c| c == name) {
            resolved.insert(name.to_string(), n.clone());
        }
    }
    for n in &moved {
        resolved.entry(n.name.clone()).or_insert_with(|| json!(n));
    }
    d.store.put(&bytes).map_err(err)?;
    let record = Reapplied { from, to, by: user.into(), changes: changes.clone(), resolved: Value::Object(resolved) };
    let mut recs = vec![record.record()];
    for n in &added {
        recs.push(NodeState::new(n, "admitted", None).record());
    }
    let mut stopping = Vec::new();
    for n in &cancelled {
        if d.db.node(id, n).map_err(err)?.is_none_or(|r| ended(&r)) {
            continue;
        }
        let mut rec = NodeState::new(n, "cancelled", Some("cancelled"));
        rec.by = Some(user.to_string());
        recs.push(rec.record());
        stopping.push(n.clone());
    }
    // The open questions of a node it cancels are closed with it, in the same transaction, each
    // naming the `reapplied` record, the first of the append (FS-436, issue #279).
    let mut open = Vec::new();
    for n in &stopping {
        for q in d.db.questions(id, n).map_err(err)?.into_iter().filter(|q| q.open) {
            open.push(q.question);
        }
    }
    let seq = d
        .db
        .append_with(id, "", |tx, next| {
            let mut recs = recs.clone();
            for q in &open {
                if crate::db::Db::question_is_open(tx, id, q)? {
                    recs.push(Closed { question: q.clone(), reason: crate::cancellation::CANCELLED.into(), reapplied: Some(next), by: None }.record());
                }
            }
            Ok(recs)
        })
        .map_err(err)?[0];
    d.log(format!("{id}: re-applied by {user}: {changes}"));
    for n in added {
        let (d, job) = (d.clone(), id.to_string());
        tokio::spawn(async move { runner::start_node(&d, &job, &n, Start::default()).await });
    }
    for n in stopping {
        stop_once_settled(d, id, &n);
    }
    if !record.changes["rederived"].as_array().is_some_and(Vec::is_empty) {
        rederive_when_idle(d, id, seq, record);
    }
    Ok(answer(job, declared, "reapplied", changes))
}

/// Ends the running attempts of a node removed from the declaration, once no `acts` call of theirs
/// is in flight: an act in progress is not interrupted, and no further attempt starts (FS-276).
fn stop_once_settled(d: &Arc<Drome>, job: &str, node: &str) {
    let (d, job, node) = (d.clone(), job.to_string(), node.to_string());
    tokio::spawn(async move {
        loop {
            let running: Vec<Arc<Attempt>> =
                d.attempts.lock().unwrap().values().filter(|a| a.job == job && a.node == node && !a.is_ended()).cloned().collect();
            if running.is_empty() {
                return;
            }
            for a in running {
                let acting = d.db.calls(&job, &a.id).unwrap_or_default().iter().any(|c| c.class.as_deref() == Some("acts") && c.state == "pending");
                if !acting {
                    runner::end(&d, &a, Ending::cancelled_only(format!("{node} was removed from the declaration"))).await;
                }
            }
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
    });
}

/// Whether a node that reads `node`, or reads one that does, has an attempt running.
fn readers_running(d: &Drome, job: &str, node: &str) -> Result<bool, String> {
    let nodes = d.db.nodes(job).map_err(err)?;
    let mut queue: VecDeque<String> = VecDeque::from([node.to_string()]);
    let mut seen = BTreeSet::from([node.to_string()]);
    while let Some(x) = queue.pop_front() {
        for n in &nodes {
            let reads = runner::ready_inputs(d, job, &n.name)?.iter().any(|i| i.dataset.is_none() && i.from == x);
            if reads && seen.insert(n.name.clone()) {
                if n.state == "running" {
                    return Ok(true);
                }
                queue.push_back(n.name.clone());
            }
        }
    }
    Ok(false)
}

/// The nodes a `reapplied` record, at `seq`, calls for re-deriving that no attempt has been
/// started for since.
fn pending(d: &Drome, job: &str, seq: i64, record: &Reapplied) -> Result<Vec<String>, String> {
    let mut out = Vec::new();
    for n in record.changes["rederived"].as_array().into_iter().flatten().filter_map(Value::as_str) {
        let since = d.db.records_where(job, AttemptStarted::KIND, "node", n).map_err(err)?.iter().any(|(s, _, _)| *s > seq);
        if !since {
            out.push(n.to_string());
        }
    }
    Ok(out)
}

/// Re-derives each node the record at `seq` calls for, once none of its readers is running: a new
/// attempt that replaces the last, reading what the node now declares.
fn rederive_when_idle(d: &Arc<Drome>, job: &str, seq: i64, record: Reapplied) {
    let (d, job) = (d.clone(), job.to_string());
    tokio::spawn(async move {
        loop {
            let Ok(Some(j)) = d.db.job(&job) else { return };
            if j.outcome.is_some() || j.cancelled {
                return;
            }
            let todo = pending(&d, &job, seq, &record).unwrap_or_default();
            if todo.is_empty() {
                return;
            }
            for n in todo {
                if let Err(e) = rederive(&d, &job, &n, &record.by).await {
                    d.log(format!("{job}/{n}: not re-derived yet: {e}"));
                }
            }
            tokio::time::sleep(Duration::from_millis(200)).await;
        }
    });
}

/// Starts the re-derivation of `node` if it can start now.
async fn rederive(d: &Arc<Drome>, job: &str, node: &str, by: &str) -> Result<bool, String> {
    let row = d.db.node(job, node).map_err(err)?.ok_or_else(|| format!("no node {node}"))?;
    if row.state != "success" || readers_running(d, job, node)? {
        return Ok(false);
    }
    let mut records = Vec::new();
    if runner::declares_inputs(d, job, node)? {
        match runner::readiness(d, job, node)? {
            Some(ready) => records.push(ready.record()),
            None => return Ok(false),
        }
    }
    let last = d.db.attempts(job, node).map_err(err)?.last().map(|a| a.attempt.clone());
    let start = Start { replaces: last, kind: Some("rederive"), by: Some(by.to_string()), records, ..Default::default() };
    runner::start_node(d, job, node, start).await;
    Ok(true)
}

/// After a restart: goes on with the re-derivations a `reapplied` record called for and no attempt
/// has been started for.
pub fn resume(d: &Arc<Drome>, job: &str) -> Result<(), String> {
    for row in d.db.records(job, 0).map_err(err)?.into_iter().filter(|r| r.kind == Reapplied::KIND) {
        let Some(record) = read::<Reapplied>(&row.body) else { continue };
        if !pending(d, job, row.seq, &record)?.is_empty() {
            rederive_when_idle(d, job, row.seq, record);
        }
    }
    Ok(())
}
