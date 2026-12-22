// SPDX-License-Identifier: Apache-2.0

//! Growth (ARCHITECTURE.md, "drome's API, from area 4.4"; FUNCTIONAL-SPECS.md, 4.4, FS-229 to
//! FS-241, FS-355): a node grows the graph only as its declaration allows, and every node it
//! creates is admitted as a declared one is.
//!
//! - **Who may create.** A node that declares `grows`, and every node created under its allowance
//!   (FS-355). Any other attempt's creation is refused `no-allowance`, and changes nothing (FS-229).
//! - **A creation is admitted** against the job as it stands — the declared nodes and those created
//!   so far — by admission itself (FS-230, FS-231), within the caps of the allowance it is charged
//!   to (FS-232), and with no more authority than its owner (FS-234). A refusal gives every reason.
//! - **An attempt that has read anything untrusted** asks before it creates, as before an act
//!   (FS-236); on an allow drome checks the creation again and makes it.
//! - **A `created` record** adds the node: its owner, the attempt, the allowance, its depth — its
//!   owner's plus one, a declared node being at 1 — and its declaration (FS-233, FS-237). What the
//!   creating attempt had read labels every attempt of the new node (FS-235).
//! - **Owned nodes follow their owner**: cancelled with it, made stale with it (FS-238), and an
//!   owner's outcome waits for every node below it (FS-239).
//! - **Consulting again** (`again`) creates a new round of a finished node, reading its output
//!   marked as from an earlier round (FS-240); such inputs are pruned first (FS-241).
use std::collections::BTreeSet;
use std::sync::Arc;

use serde_json::{Value, json};

use crate::Drome;
use crate::canon;
use crate::records::*;
use crate::runner::{self, Attempt, Ending, Ev};
use crate::unit_api::Fault;

/// drome's own growth tool, as a model sees it.
pub const CREATE: &str = "drome_create";

/// Held while a creation is checked against its allowance's caps and recorded, so that two
/// creations at once never both take the last place (FS-232); and while owners are finished.
static GROWING: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// Every node created in the job, in the order created.
pub fn created(d: &Drome, job: &str) -> Result<Vec<Created>, String> {
    let recs = d.db.records_of(job, Created::KIND).map_err(err)?;
    Ok(recs.into_iter().filter_map(|(_, _, b)| serde_json::from_value(b).ok()).collect())
}

/// The `created` record of `node`, if it was created at run time.
pub fn created_record(d: &Drome, job: &str, node: &str) -> Result<Option<Created>, String> {
    let recs = d.db.records_where(job, Created::KIND, "node", node).map_err(err)?;
    Ok(recs.into_iter().next().and_then(|(_, _, b)| serde_json::from_value(b).ok()))
}

/// A node's depth, as recorded: a declared node is at 1 (FS-233).
pub fn depth(d: &Drome, job: &str, node: &str) -> Result<u64, String> {
    Ok(created_record(d, job, node)?.map(|c| c.depth).unwrap_or(1))
}

/// The allowance `node` grows under, and the node that declares it: its own `grows`, or, for a
/// node created at run time, the one its creation was charged to (FS-355). None, and it may not
/// create.
pub fn allowance(d: &Drome, job: &str, node: &str) -> Result<Option<(String, Value)>, String> {
    let declaration = runner::declaration(d, job)?;
    let own = runner::node_decl(&declaration, node);
    if own["grows"].is_object() {
        return Ok(Some((node.to_string(), own["grows"].clone())));
    }
    let Some(c) = created_record(d, job, node)? else { return Ok(None) };
    let grows = runner::node_decl(&declaration, &c.allowance)["grows"].clone();
    Ok(grows.is_object().then_some((c.allowance, grows)))
}

/// Whether drome offers `drome_create` to the attempt: one of a node growing under an allowance,
/// and not a resolver, which answers a question and creates nothing.
pub fn may_create(d: &Drome, a: &Attempt) -> bool {
    a.resolves.is_none() && allowance(d, &a.job, &a.node).ok().flatten().is_some()
}

/// Every node created below `node`, transitively, in the order created.
pub fn below(d: &Drome, job: &str, node: &str) -> Result<Vec<String>, String> {
    let all = created(d, job)?;
    let mut out: Vec<String> = Vec::new();
    let mut owners: BTreeSet<String> = BTreeSet::from([node.to_string()]);
    for c in &all {
        if owners.contains(&c.owner) {
            owners.insert(c.node.clone());
            out.push(c.node.clone());
        }
    }
    Ok(out)
}

/// The labels what created `node`'s creating attempt had read, which its attempts start with
/// (FS-235); none for a declared node.
pub fn inherited(d: &Drome, job: &str, node: &str) -> Result<Option<crate::labels::Labels>, String> {
    Ok(created_record(d, job, node)?.and_then(|c| crate::labels::Labels::parse(&c.labels)))
}

// --- a creation

/// What a creation would add, once admitted.
struct Prepared {
    name: String,
    /// The declaration as created, a consultation's earlier-round input marked.
    decl: Value,
    resolved: AdmittedNode,
    /// The node as resolved from the Role it names, stored before its record names it (8.1).
    role: Option<crate::roles::Resolution>,
    allowance: String,
    max_nodes: u64,
    depth: u64,
    again: Option<String>,
    round: Option<u64>,
}

/// An input as the schema knows it: without the earlier-round mark, which drome adds (FS-240).
fn unmarked(node: &Value) -> Value {
    let mut n = node.clone();
    if let Some(inputs) = n.get_mut("inputs").and_then(Value::as_array_mut) {
        for i in inputs.iter_mut().filter_map(Value::as_object_mut) {
            i.remove("earlierRound");
            i.remove("round");
        }
    }
    n
}

fn bare(r: &str) -> &str {
    r.split('@').next().unwrap_or(r)
}

fn names(v: &Value) -> BTreeSet<String> {
    v.as_array().into_iter().flatten().filter_map(Value::as_str).map(|s| bare(s).to_string()).collect()
}

/// The creation `args` asks of `owner`, admitted as a declaration is, or every reason it is
/// refused. The node count is checked as it is recorded (`record`).
fn prepare(d: &Drome, job: &str, owner: &str, args: &Value) -> Result<Prepared, Vec<String>> {
    let fail = |e: String| vec![e];
    let (allowance, grows) = allowance(d, job, owner).map_err(fail)?.ok_or_else(|| vec![format!("{owner} grows under no allowance")])?;
    let declaration = runner::declaration(d, job).map_err(fail)?;
    let given = &args["node"];
    if !given.is_object() {
        return Err(vec!["/node: the creation names no node declaration".into()]);
    }
    let mut reasons = Vec::new();
    // Consulting again: the earlier node's declaration, the name the call gives, and its output
    // as one input more, marked as from its round (FS-240).
    let (decl, again, round) = match args.get("again").filter(|v| !v.is_null()) {
        None => (given.clone(), None, None),
        Some(again) => {
            let again = again.as_str().unwrap_or_default().to_string();
            let earlier = runner::node_decl(&declaration, &again);
            if earlier.is_null() {
                return Err(vec![format!("/again: {again} is not a node of this job")]);
            }
            let row = d.db.node(job, &again).map_err(|e| vec![err(e)])?;
            let finished = row.as_ref().is_some_and(|n| n.outcome.is_some() && !matches!(n.state.as_str(), "running" | "blocked" | "admitted"));
            let output = crate::staleness::current_output(d, job, &again).map_err(fail)?;
            if !finished || output.is_none() {
                return Err(vec![format!("/again: {again} has not finished with a published output, so it cannot be consulted again")]);
            }
            let k = created_record(d, job, &again).map_err(fail)?.and_then(|c| c.round).unwrap_or(1);
            let mut decl = earlier;
            decl["name"] = given["name"].clone();
            let mut inputs = decl["inputs"].as_array().cloned().unwrap_or_default();
            inputs.push(json!({"from": again, "earlierRound": true, "round": k}));
            decl["inputs"] = json!(inputs);
            (decl, Some(again), Some(k + 1))
        }
    };
    let name = decl["name"].as_str().unwrap_or_default().to_string();
    // Joining a conversation is declared at admission, never at run time (9.1).
    if decl.get("agora").is_some_and(|a| !a.is_null()) {
        reasons.push(crate::conversations::not_allowed("/node/agora", &name, "created", "a created node joins no conversation: joining is declared at admission"));
    }

    // Admitted as the job would be with it among its nodes (FS-230, FS-231): the schema, the
    // edges and their types, every reference, the fences and the areas built. Only what is about
    // the new node counts: the rest was admitted already.
    let mut manifest = declaration.clone();
    let mut nodes: Vec<Value> = manifest["spec"]["nodes"].as_array().into_iter().flatten().map(unmarked).collect();
    nodes.push(unmarked(&decl));
    let at = nodes.len() - 1;
    manifest["spec"]["nodes"] = json!(nodes);
    let here = format!("/spec/nodes/{at}");
    let ours = |r: &String| {
        r == &here || r.starts_with(&format!("{here}/")) || r.starts_with(&format!("{here}:")) || (!name.is_empty() && mentions(r, &name))
    };
    let mut schema: Vec<String> = d.admission.schema_reasons(&manifest);
    schema.extend(crate::admission::early_reasons(&manifest));
    reasons.extend(schema.into_iter().filter(|r| ours(r)));
    let mut resolved = None;
    let mut role = None;
    if reasons.is_empty() {
        let host = d.host();
        match crate::admission::admit_job_on(&d.db, &runner::project_of(d, job), "", &manifest, &host) {
            Err(rs) => reasons.extend(rs.into_iter().filter(|r| ours(r))),
            Ok(j) => {
                let nodes = j.records.first().map(|r| r.body["nodes"].clone()).unwrap_or_default();
                resolved = nodes.get(at).and_then(|n| serde_json::from_value::<AdmittedNode>(n.clone()).ok());
                role = j.resolved.into_iter().find(|r| r.decl["name"] == name.as_str());
            }
        }
    }

    // No more authority than its owner (FS-234), and no allowance of its own (FS-355): the node as
    // resolved from its Role, if it names one (FS-393).
    let checked = role.as_ref().map(|r| &r.decl).unwrap_or(&decl);
    let who = match &role {
        Some(r) => format!("{name}, completed by the Role {},", r.role),
        None => name.clone(),
    };
    let owner_decl = runner::node_decl(&declaration, owner);
    let granted = names(&owner_decl["tools"]);
    for field in ["tools", "proposes"] {
        for t in checked[field].as_array().into_iter().flatten().filter_map(Value::as_str) {
            if !granted.contains(bare(t)) && !granted.contains(bare(crate::server_tools::split_ref(t).0)) {
                reasons.push(format!("/node/{field}: {who} declares the tool {t}, which its owner {owner} is not granted: a created node has no more authority than its owner"));
            }
        }
    }
    if let Some(m) = checked["model"].as_str() {
        let mut models = names(&owner_decl["attemptModels"]);
        models.extend(owner_decl["model"].as_str().map(|m| bare(m).to_string()));
        if !models.contains(bare(m)) {
            reasons.push(format!("/node/model: {who} declares the model {m}, which its owner {owner} does not have: a created node has no more authority than its owner"));
        }
    }
    let graph_role = crate::labels::role(&decl);
    if graph_role == crate::labels::DECLASSIFY && crate::labels::role(&owner_decl) != crate::labels::DECLASSIFY {
        reasons.push(format!("/node/graphRole: {name} declares the graph role declassify, which its owner {owner} does not have: only a declassify node creates one"));
    }
    if decl.get("grows").is_some_and(|g| !g.is_null()) {
        reasons.push(format!("/node/grows: {name} declares a growth allowance of its own: a created node grows under its owner's, {allowance}'s"));
    }

    // Depth and width, within the allowance (FS-232, FS-233).
    let depth = depth(d, job, owner).map_err(fail)? + 1;
    let max_depth = grows["maxDepth"].as_u64().unwrap_or(2);
    if depth > max_depth {
        reasons.push(format!("/node: {name} would be at depth {depth}, deeper than the allowance of {allowance} lets it, {max_depth}"));
    }
    let max_width = grows["maxWidth"].as_u64().unwrap_or(1);
    let width = decl["width"].as_u64().unwrap_or(1);
    if width > max_width {
        reasons.push(format!("/node/width: {name} declares a width of {width}, more than the allowance of {allowance} lets it, {max_width}"));
    }
    if !reasons.is_empty() {
        return Err(reasons);
    }
    let resolved = resolved.ok_or_else(|| vec![format!("{name} could not be admitted")])?;
    Ok(Prepared { name, decl, resolved, role, allowance, max_nodes: grows["maxNodes"].as_u64().unwrap_or(1), depth, again, round })
}

/// Whether the reason `r` names `name` as a word of its own.
fn mentions(r: &str, name: &str) -> bool {
    r.match_indices(name).any(|(i, _)| {
        let before = r[..i].chars().next_back();
        let after = r[i + name.len()..].chars().next();
        let word = |c: Option<char>| c.is_some_and(|c| c.is_alphanumeric() || c == '-' || c == '_');
        !word(before) && !word(after)
    })
}

/// What a refusal answers: every reason, in the shape of drome's other tool errors.
fn refused(reasons: &[String]) -> Value {
    json!({"error": {"code": "refused", "reasons": reasons}})
}

/// What the unit is told of a call to `drome_create` that settled: an agent reads the result in
/// its next request; a program has it here.
fn told(a: &Attempt, call: &str, result: &Value, is_error: bool) -> Value {
    let mut answer = json!({"outcome": "settled", "call": call, "error": is_error});
    if a.is_program() {
        answer["result"] = result.clone();
    }
    answer
}

/// A call to `drome_create` by `a`: refused, waiting for an approval, or a node created.
pub async fn call(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, arguments: Result<Value, String>, from: Option<FromResponse>) -> Result<Value, Fault> {
    let args = match &arguments {
        Ok(v) => v.clone(),
        Err(_) => json!({}),
    };
    let settle = |result: Value| {
        let (d, a, from, args) = (d.clone(), a.clone(), from.clone(), args.clone());
        async move {
            let text = canon::to_string(&result);
            crate::proxy::own_record(&d, &a, call, CREATE, &args, from, &text, true).await?;
            Ok::<Value, Fault>(told(&a, call, &result, true))
        }
    };
    // No growth that is not declared (FS-229).
    if !may_create(d, a) {
        return settle(json!({"error": {"code": "no-allowance"}})).await;
    }
    if let Err(e) = &arguments {
        return settle(refused(&[format!("the call's arguments are not JSON: {e}")])).await;
    }
    let prepared = match prepare(d, &a.job, &a.node, &args) {
        Ok(p) => p,
        Err(reasons) => return settle(refused(&reasons)).await,
    };
    // Untrusted content cannot grow the graph unasked (FS-236).
    let read = crate::labels::of_attempt(d, a, &[]).map_err(|e| Fault::internal(&e))?;
    if read.untrusted {
        return wait_for_approval(d, a, call, &args, from, &prepared.name).await;
    }
    let (_, nth) = crate::proxy::own_intent(d, a, call, CREATE, &args, from).await?;
    let (result, is_error) = record(d, a, call, &args, nth, prepared).await?;
    Ok(told(a, call, &result, is_error))
}

/// Records a creation whose intent is recorded: its `created` record with the call's settlement,
/// if its allowance has room; otherwise its refusal. The new node is then started, once ready.
async fn record(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, args: &Value, nth: u64, p: Prepared) -> Result<(Value, bool), Fault> {
    let _one = GROWING.lock().await;
    let charged = created(d, &a.job).map_err(|e| Fault::internal(&e))?.iter().filter(|c| c.allowance == p.allowance).count() as u64;
    if charged >= p.max_nodes {
        let reason = format!(
            "/node: {} would be node {} created under the allowance of {}, which allows {}",
            p.name,
            charged + 1,
            p.allowance,
            p.max_nodes
        );
        let result = refused(&[reason]);
        crate::proxy::own_settle(d, a, call, CREATE, args, nth, &canon::to_string(&result), true, vec![]).await?;
        return Ok((result, true));
    }
    let digest = d.store.put(&canon::to_vec(&p.decl)).map_err(Fault::io)?;
    let labels = crate::labels::stored(d, a, &[&digest]).map_err(|e| Fault::internal(&e))?;
    let rec = Created {
        node: p.name.clone(),
        owner: a.node.clone(),
        attempt: a.id.clone(),
        allowance: p.allowance.clone(),
        depth: p.depth,
        declaration: digest,
        again: p.again.clone(),
        round: p.round,
        labels: labels.to_json(),
        resolved: AdmittedNode { name: p.name.clone(), ..p.resolved },
    };
    if let Some(r) = &p.role {
        d.store.put(&r.bytes()).map_err(Fault::io)?;
    }
    let mut result = json!({"created": {"node": p.name, "owner": a.node, "depth": p.depth}});
    if let Some(r) = p.round {
        result["created"]["round"] = json!(r);
    }
    crate::proxy::own_settle(d, a, call, CREATE, args, nth, &canon::to_string(&result), false, vec![rec.record()]).await?;
    d.log(format!("{}: created {} at depth {} under the allowance of {}", a.id, p.name, p.depth, p.allowance));
    let (d2, job, node) = (d.clone(), a.job.clone(), p.name.clone());
    tokio::spawn(async move { runner::start_node(&d2, &job, &node, runner::Start::default()).await });
    Ok((result, false))
}

/// A creation by an attempt that has read untrusted content waits for an approval, as an act does
/// (FS-236; ARCHITECTURE.md, "An approval releases the unit"): a question naming the call and the
/// digest of its arguments, and the attempt ended `blocked`. With no one to answer, it is denied.
async fn wait_for_approval(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, args: &Value, from: Option<FromResponse>, name: &str) -> Result<Value, Fault> {
    let digest = d.store.put(&canon::to_vec(args)).map_err(Fault::io)?;
    crate::labels::stored(d, a, &[&digest]).map_err(|e| Fault::internal(&e))?;
    if a.policy.approvers().is_empty() {
        let reason = "no answerer configured".to_string();
        let rec = Closing {
            target: Some(Target { kind: "tool".into(), name: CREATE.into(), version: None, call: None }),
            from,
            attempt: Some(a.id.clone()),
            arguments: Some(digest),
            ..Closing::of(call, "denied", reason.clone())
        };
        return Ok(crate::gateway::ended(&runner::end(d, a, Ending::denied(reason, vec![rec.record()], vec![Ev::Before(0)])).await));
    }
    let mut q = Question {
        question: format!("{call}-q"),
        node: a.node.clone(),
        addressed_to: "person".into(),
        raised_by: "approval".into(),
        needed: format!("an approval of call {call}, which creates the node {name}"),
        why: format!("{} has read untrusted content, which cannot grow the graph unasked", a.node),
        options: vec!["allow".into(), "deny".into()],
        waiting: vec![a.node.clone()],
        route: vec!["person".into()],
        deadline: None,
        on_expiry: None,
        default: None,
        names: Some(Names::of(call, Some(CREATE.into()), Some(digest))),
        attempt: Some(a.id.clone()),
        from,
        labels: None,
        text: None,
    };
    crate::questions::finish(d, &a.job, &mut q);
    let reason = format!("call {call}, a creation, waits for an approval");
    Ok(crate::gateway::ended(&runner::end(d, a, Ending::blocked(reason, vec![q.record()])).await))
}

/// On an allow, the creation the attempt `a` asked for, checked again and made: its intent,
/// then its `created` record or its refusal (FS-236, FS-220).
pub async fn allowed(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, digest: &str, from: Option<FromResponse>) -> Result<(), String> {
    let bytes = d.store.get(digest).map_err(err)?.ok_or("the approved creation is not in the store")?;
    let args: Value = serde_json::from_slice(&bytes).map_err(|e| format!("the approved creation is not JSON: {e}"))?;
    let (_, nth) = crate::proxy::own_intent(d, a, call, CREATE, &args, from).await.map_err(|f| f.reason)?;
    match prepare(d, &a.job, &a.node, &args) {
        Ok(p) => {
            record(d, a, call, &args, nth, p).await.map_err(|f| f.reason)?;
        }
        Err(reasons) => {
            let text = canon::to_string(&refused(&reasons));
            crate::proxy::own_settle(d, a, call, CREATE, &args, nth, &text, true, vec![]).await.map_err(|f| f.reason)?;
        }
    }
    Ok(())
}

// --- owners and their nodes

/// Whether a node's end is a terminal one, as FS-239 waits for: an outcome recorded, and nothing
/// running, blocked or waiting to start.
fn ended(n: &crate::db::NodeRow) -> bool {
    n.outcome.is_some() && !matches!(n.state.as_str(), "running" | "blocked" | "admitted")
}

/// Whether `node` has a node created below it that has not ended: its own outcome waits (FS-239).
pub fn waits_for_below(d: &Drome, job: &str, node: &str) -> Result<bool, String> {
    for n in below(d, job, node)? {
        if !d.db.node(job, &n).map_err(err)?.is_some_and(|r| ended(&r)) {
            return Ok(true);
        }
    }
    Ok(false)
}

/// Records the outcome of every owner that waited for the nodes below it once they have all ended
/// (FS-239): `success` after a published output, `failed` when its last failure left nothing to
/// try. Goes round, since an owner's end may be what its own owner waits for.
pub async fn finish_owners(d: &Arc<Drome>, job: &str) {
    if let Err(e) = try_finish_owners(d, job).await {
        d.log(format!("{job}: owners waiting for their nodes could not be finished: {e}"));
    }
}

pub fn spawn_finish(d: &Arc<Drome>, job: &str) {
    let (d, job) = (d.clone(), job.to_string());
    tokio::spawn(async move { finish_owners(&d, &job).await });
}

async fn try_finish_owners(d: &Arc<Drome>, job: &str) -> Result<(), String> {
    let all = created(d, job)?;
    if all.is_empty() {
        return Ok(());
    }
    let _one = GROWING.lock().await;
    let owners: BTreeSet<String> = all.iter().map(|c| c.owner.clone()).collect();
    loop {
        let mut changed = false;
        for owner in &owners {
            let Some(row) = d.db.node(job, owner).map_err(err)? else { continue };
            if row.state != "running" || waits_for_below(d, job, owner)? {
                continue;
            }
            let Some(outcome) = deferred(d, job, owner)? else { continue };
            let rec = NodeState::new(owner, outcome, Some(outcome));
            d.db.append(job, "", &[rec.record()]).map_err(err)?;
            d.log(format!("{job}/{owner}: every node below it has ended; {outcome}"));
            changed = true;
        }
        if !changed {
            return Ok(());
        }
    }
}

/// The outcome an owner's node record waits to record, if its own work has ended: `success` if its
/// last attempt published, `failed` if it failed with nothing left to try.
fn deferred(d: &Arc<Drome>, job: &str, node: &str) -> Result<Option<&'static str>, String> {
    let past = runner::history(d, job, node)?;
    let Some(last) = past.last() else { return Ok(None) };
    match last.outcome.as_deref() {
        Some("success") => Ok(Some("success")),
        Some("failed") => {
            // Not while a question or a complaint holds it, nor while a retry or an escalation is
            // due: only a failure recovery leaves nothing after.
            let a = runner::attempt_of(d, job, node, &last.attempt)?;
            let class = last.class.as_deref().unwrap_or(runner::CLASSIFIER_CLASS);
            Ok(matches!(crate::recovery::decide(&a.limits, &past, class), crate::recovery::Next::Fail).then_some("failed"))
        }
        _ => Ok(None),
    }
}

/// Cancels `node` and every node created below it (FS-238): one `node` record `cancelled`, `by`
/// the caller, for each that has not ended, in one append; then their running attempts are ended
/// `cancelled` and their units stopped.
pub async fn cancel(d: &Arc<Drome>, job: &str, node: &str, by: &str) -> Result<Vec<String>, String> {
    let mut nodes = vec![node.to_string()];
    nodes.extend(below(d, job, node)?);
    let mut recs = Vec::new();
    let mut cancelled = Vec::new();
    for n in &nodes {
        let row = d.db.node(job, n).map_err(err)?;
        if row.is_none_or(|r| ended(&r)) {
            continue;
        }
        let mut rec = NodeState::new(n, "cancelled", Some("cancelled"));
        rec.by = Some(by.to_string());
        recs.push(rec.record());
        cancelled.push(n.clone());
    }
    if !recs.is_empty() {
        d.db.append(job, "", &recs).map_err(err)?;
    }
    let running: Vec<Arc<Attempt>> = d
        .attempts
        .lock()
        .unwrap()
        .values()
        .filter(|a| a.job == job && cancelled.contains(&a.node) && !a.is_ended())
        .cloned()
        .collect();
    for a in running {
        runner::end(d, &a, Ending::cancelled_only(format!("{node} was cancelled, and {} with it", a.node))).await;
    }
    Ok(cancelled)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_reason_names_a_node_only_as_a_word() {
        assert!(mentions("/spec/nodes/2/inputs/0/from: k1 declares an input from k2", "k1"));
        assert!(mentions("/spec/nodes/2/inputs/0/from: k1 declares an input from k2", "k2"));
        assert!(!mentions("k10 reads k1-a", "k1"));
    }

    #[test]
    fn the_earlier_round_mark_is_not_the_schemas() {
        let n = json!({"name": "r2", "inputs": [{"from": "p1", "earlierRound": true, "round": 1}, {"dataset": "ds"}]});
        assert_eq!(unmarked(&n)["inputs"], json!([{"from": "p1"}, {"dataset": "ds"}]));
        // A node that declares no inputs is left without them, not given a null.
        assert_eq!(unmarked(&json!({"name": "k1"})), json!({"name": "k1"}));
    }

    #[test]
    fn a_created_record_carries_what_admitted_resolves() {
        let rec = Created {
            node: "k1".into(),
            owner: "p1".into(),
            attempt: "j-a1".into(),
            allowance: "p1".into(),
            depth: 2,
            declaration: "d".into(),
            again: None,
            round: None,
            labels: json!({}),
            resolved: AdmittedNode {
                name: "k1".into(),
                kind: "derivation".into(),
                model: Some("tm@1".into()),
                tools: vec!["probe-reads@1".into()],
                skills: vec![],
                invariants: vec![],
                checks: vec![],
                pool: vec![],
                inputs: vec![],
                carries_out: None,
                datasets: vec![],
                dataset_versions: Default::default(),
                imports: vec![],
                width: None,
                attempt_models: vec![],
                fuse: None,
                judge: None,
                fuse_checks: vec![],
                resolver: None,
                role: None,
                resolved: None,
                agora: vec![],
                models: vec![],
            },
        }
        .record();
        assert_eq!(rec.kind, "created");
        assert_eq!((rec.body["node"].clone(), rec.body["depth"].clone(), rec.body["model"].clone()), (json!("k1"), json!(2), json!("tm@1")));
        let back: Created = read(&canon::to_string(&rec.body)).unwrap();
        assert_eq!(back.resolved.tools, vec!["probe-reads@1".to_string()]);
        assert!(rec.body.get("again").is_none());
    }
}
