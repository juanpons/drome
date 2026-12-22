// SPDX-License-Identifier: Apache-2.0

//! The runner: starts each node's attempts, gives each its socket, token and units, ends them,
//! and recovers after a restart (ARCHITECTURE.md, "Runner"; FUNCTIONAL-SPECS.md, 1.1).
//!
//! Recovery reads the log itself, never the state tables, and appends before drome answers any
//! request (FS-378). For each attempt that was running when drome stopped:
//!
//! - a call with an intent and no settlement was stopped at P2 or P3. An `acts` call is closed
//!   `unknown`: its node is `unknown`, asks a person, and publishes nothing (FS-6, FS-7, FS-8,
//!   FS-342). Any other call is closed `interrupted` (FS-14), and a model response drome had begun
//!   to read is kept, marked as an error (FS-18). A derivation's attempt is then `interrupted`
//!   and a new attempt replaces it (FS-16, FS-17); an effect node's waits for a person, with no
//!   new attempt (FS-21, FS-22).
//! - with no such call, drome stopped at P1, at P4 or between calls, and nothing is in doubt:
//!   the attempt goes on in a new unit, from what the log holds (FS-4, FS-9, FS-10).
//!
//! An attempt that handed over its output but whose output was neither published nor failed
//! when drome stopped — a stop at step 1 or 2 of publishing — is `interrupted`, and a derivation
//! is re-derived; an effect node's output is checked again, as it stands, since a new attempt
//! could repeat its acts (ARCHITECTURE.md, "Publishing, and stopping in the middle of it").
//!
//! While drome runs, a unit that stops before its attempt has ended — killed from outside — ends
//! its attempt `stalled` (FS-119). A stalled derivation is replaced as a `transient` retry is,
//! until its retries are spent (FS-120, FS-383); an effect is not (FS-121 to FS-123).
//!
//! A node that declares inputs starts once every one of them is published: its `ready` record,
//! appended with its first attempt, names each input by its producer and its digest, and every
//! attempt of the node reads those artifacts (FS-127, FS-134; ARCHITECTURE.md, "Inputs, and when
//! a consumer starts"). A node that carries out another's proposals waits for that node's output
//! as for an input, and its `ready` record lists the proposals too (2.4).
use std::collections::{BTreeMap, HashMap};
use std::os::unix::fs::PermissionsExt;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};

use serde_json::{Value, json};
use tokio::sync::Notify;

use crate::Drome;
use crate::admission::{parse_qref, parse_ref};
use crate::records::{self, *};
use crate::recovery::{self, Limits, Next, Past};
use crate::seams::At;
use crate::units::Profile;

/// What a token names: an attempt, and which of its sockets it is for — its unit's (`unit`) or
/// its sandbox unit's (`sandbox`).
#[derive(Clone, Debug)]
pub struct TokenState {
    pub attempt: String,
    pub socket: &'static str,
    pub ended: bool,
}

/// A unit drome started, as `units()` reports it (ARCHITECTURE.md, "Units").
#[derive(Clone, Debug)]
pub struct UnitInfo {
    pub job: String,
    pub unit: String,
    /// The attempt it runs; none for a Check's unit, which runs no attempt but checks one.
    pub attempt: Option<String>,
    /// `agent`, `program`, `sandbox` or `check`.
    pub role: &'static str,
    /// The digest of the image's manifest.
    pub image: String,
}

/// A Tool or a Model as a node was admitted with it: an exact version and its spec.
#[derive(Clone, Debug)]
pub struct Resolved {
    pub name: String,
    pub version: u64,
    pub spec: Value,
    /// For a server Tool's pair, its call: the spec is then the server's with the call's fields
    /// laid over it (area 11.1; server_tools.rs).
    pub call: Option<String>,
}

impl Resolved {
    pub fn new(name: impl Into<String>, version: u64, spec: Value) -> Resolved {
        Resolved { name: name.into(), version, spec, call: None }
    }

    /// The name a model is offered for it: `<tool>_<call>` for a pair, the name for anything else
    /// (FS-879).
    pub fn offered(&self) -> String {
        crate::server_tools::offered(&self.name, self.call.as_deref())
    }

    /// Its reference at its exact version, `<tool>@<version>[.<call>]`.
    pub fn reference(&self) -> String {
        crate::server_tools::pair_ref(&self.name, self.version, self.call.as_deref())
    }

    /// The name of the call its server is sent: the call's, or the Tool's own.
    pub fn served_name(&self) -> &str {
        self.call.as_deref().unwrap_or(&self.name)
    }
    /// What a Model's endpoint is asked for, every request's `model` (FS-414): the version's
    /// declared `model`, verbatim. A version stored before area 1.6, which could declare none, is
    /// asked for by its name, as it was then.
    pub fn asked(&self) -> &str {
        self.spec["model"].as_str().unwrap_or(&self.name)
    }
}

/// The policy a job runs under (ARCHITECTURE.md, "Answering an approval"; FS-52, FS-53).
#[derive(Clone, Debug)]
pub struct Policy {
    /// The job's own policy's version, `<name>@<version>`, or `base@1`.
    pub version: String,
    /// The job's own policy, its `placement` that of every layer together (FS-963).
    pub spec: Value,
    /// The project layer's version, `<name>@<version>`; none when there is no project layer (5.2).
    pub project: Option<String>,
    /// The owner's policy's version, `owner@<version>`; none when `shared` holds no Policy `owner`
    /// (FS-961, FS-964).
    pub owner: Option<String>,
    /// Each layer's version and spec, in the order owner, project, job: what a refusal names
    /// the layer from (FS-963).
    pub layers: Vec<(String, Value)>,
}

impl Policy {
    /// The weakest isolation an attempt may run under; the base policy requires `full`.
    pub fn isolation(&self) -> &str {
        self.spec["isolation"].as_str().unwrap_or("full")
    }

    /// Who may answer its approval questions. None configured, an act that would wait is denied.
    pub fn approvers(&self) -> Vec<String> {
        self.spec["approvers"].as_array().into_iter().flatten().filter_map(|a| a.as_str().map(str::to_string)).collect()
    }

    /// The policy, of the layers it runs under, that does not place content at `level` on the
    /// model or the tool `name` (`field` is `models` or `tools`), the first in the order owner,
    /// project, job (FS-963): its `<name>@<version>`, or the job's own where no layer is known.
    pub fn unplaced_by(&self, level: &str, field: &str, name: &str) -> &str {
        crate::labels::unplaced_by(&self.layers, level, field, name).unwrap_or(&self.version)
    }
}

/// One running attempt, as this run of drome drives it.
pub struct Attempt {
    pub job: String,
    pub job_name: String,
    pub job_version: u64,
    pub node: String,
    pub id: String,
    /// The node's branch it runs in, from 1 (FS-168).
    pub branch: u64,
    /// `derivation` or `effect`, as recorded (FS-27).
    pub kind: String,
    /// The node as its job declares it.
    pub decl: Value,
    pub policy: Policy,
    /// The attempt this one replaces, if any, and why it follows it (1.5).
    pub replaces: Option<String>,
    pub recovery: Option<Recovery>,
    /// What bounds the node's recovery, its loop detector and its spend (1.5).
    pub limits: Limits,
    /// The model it runs on: the node's, or the one a retry or an escalation chose.
    pub model: Option<Resolved>,
    /// The pairs it is granted, each a Tool's version and, for a server Tool, one call (11.1).
    pub tools: Vec<Resolved>,
    /// The text of each skill the node loads, at the version admission resolved, in order.
    pub skills: Vec<String>,
    /// The digests whose labels the Skill versions it loads carry: what its first request reads,
    /// as `skill` (7.2, FS-332).
    pub loaded: Vec<String>,
    /// An agent's context budget, in tokens, `auto` resolved (FS-66 to FS-68).
    pub budget: Option<u64>,
    /// The pairs the node declares under `proposes`: never granted (FS-32).
    pub proposes: Vec<Resolved>,
    /// The Checks its output contract names, as admitted at exact versions: its invariants,
    /// then its executable checks (1.4).
    pub invariants: Vec<Resolved>,
    pub checks: Vec<Resolved>,
    /// Its node's inputs, as the `ready` record names them: what it reads, whatever its
    /// producers publish later (2.1).
    pub inputs: Vec<ReadyInput>,
    /// The proposals it may carry out, as the `ready` record names them (2.4).
    pub proposals: Vec<ReadyProposal>,
    pub token: String,
    pub sandbox_token: String,
    pub dir: PathBuf,
    pub sandbox_dir: PathBuf,
    /// What its units are started with, and so the isolation it records (FS-52).
    pub profile: Profile,
    /// One request at a time per attempt (ARCHITECTURE.md, "Messages").
    pub busy: tokio::sync::Mutex<()>,
    pub ended: AtomicBool,
    /// Set once the attempt has handed over its output: its units have nothing left to do, and
    /// their stopping is no stall. Its end is the checker's to record.
    pub emitted: AtomicBool,
    pub end: Notify,
    /// Every unit started for this attempt, to be removed when it ends.
    pub units: Mutex<Vec<String>>,
    /// The attempt's sandbox unit, once a sandbox tool is first called.
    pub sandbox: tokio::sync::Mutex<Option<String>>,
    pub servers: Mutex<Vec<tokio::task::JoinHandle<()>>>,
    /// The runner holding its claim, and the claim's generation, once one is won (4.1).
    pub claim: Mutex<Option<(String, u64)>>,
    /// Set by runner control: its runner neither renews its claim nor drives it, as if lost.
    pub renewals_stopped: AtomicBool,
    /// For a resolver's attempt, the question it answers: it is not an attempt of its node, and
    /// its output is its answer (4.2).
    pub resolves: Option<String>,
    /// For a comparison's attempt, `comparison`: it is not an attempt of its node, and drome
    /// drives it (7.2).
    pub role: Option<&'static str>,
    /// For a program node that declares resources, what its `attempt-started` record gives it:
    /// claimed once all of it is free, and what its unit gets (7.3).
    pub given: Option<crate::resources::Given>,
}

impl Attempt {
    pub fn identity(&self) -> Identity {
        Identity {
            job: self.job.clone(),
            job_version: self.job_version,
            node: self.node.clone(),
            attempt: self.id.clone(),
            policy_version: self.policy.version.clone(),
            project_policy_version: self.policy.project.clone(),
            owner_policy_version: self.policy.owner.clone(),
        }
    }

    pub fn at<'a>(&'a self, target: &'a str, nth: u64) -> At<'a> {
        At { job_id: &self.job, job_name: &self.job_name, node: &self.node, target, nth }
    }

    /// The pair granted to the node that `name` names: the name a model is offered for it,
    /// `<tool>_<call>`; a call reference, `<tool>[@<version>].<call>`; or a Tool's name, for one
    /// of drome's own and for a server Tool granted one call alone (FS-886).
    pub fn tool(&self, name: &str) -> Option<&Resolved> {
        find_pair(&self.tools, name)
    }

    pub fn is_program(&self) -> bool {
        self.decl["executes"] == "program"
    }

    pub fn is_ended(&self) -> bool {
        self.ended.load(Ordering::SeqCst)
    }

    /// Whether nothing more of the attempt runs in a unit: it has ended, or handed over its
    /// output.
    pub fn is_done_in_unit(&self) -> bool {
        self.is_ended() || self.emitted.load(Ordering::SeqCst)
    }

    /// The input whose digest is `digest`, if it is one of the node's.
    pub fn input(&self, digest: &str) -> Option<&ReadyInput> {
        self.inputs.iter().find(|i| i.artifact == digest)
    }

    /// Whether `digest` is what the node was given to read: one of its inputs, or the arguments
    /// of a proposal it may carry out.
    pub fn given(&self, digest: &str) -> bool {
        self.input(digest).is_some() || self.proposals.iter().any(|p| p.arguments == digest)
    }

    /// The proposal `id`, if the node was given it to carry out.
    pub fn proposal(&self, id: &str) -> Option<&ReadyProposal> {
        self.proposals.iter().find(|p| p.proposal == id)
    }

    /// The attempt's `read` of `artifact`, as `how`. A read of one of its node's inputs names the
    /// attempt that produced it, and that it is reused (FS-147).
    pub fn read(&self, artifact: &str, how: &str) -> Read {
        let input = self.input(artifact).filter(|_| how == "input");
        Read {
            produced_by: input.and_then(|i| i.produced_by.clone()),
            reused: input.and_then(|i| i.reused),
            ..Read::of(&self.id, artifact, how)
        }
    }
}

/// The node's `ready` record, once there is one: its inputs, as it became ready with them.
pub fn ready_inputs(d: &Drome, job: &str, node: &str) -> Result<Vec<ReadyInput>, String> {
    Ok(ready_record(d, job, node)?.map(|r| r.inputs).unwrap_or_default())
}

/// The node's latest `ready` record, if it has one.
pub fn ready_record(d: &Drome, job: &str, node: &str) -> Result<Option<Ready>, String> {
    let recs = d.db.records_where(job, Ready::KIND, "node", node).map_err(|e| e.to_string())?;
    Ok(recs.last().and_then(|(_, _, b)| serde_json::from_value::<Ready>(b.clone()).ok()))
}

/// The project a job is charged to (6.1); `default` for one admitted before.
pub fn project_of(d: &Drome, job: &str) -> String {
    d.db.job_project(job).ok().flatten().unwrap_or_else(|| crate::projects::DEFAULT.into())
}

/// A reference as an object of `project` reads it: in `project`, then in `shared`, or in the
/// project it is qualified by (6.1).
pub fn resolve_in(d: &Drome, project: &str, kind: &str, reference: &str) -> Result<Resolved, String> {
    let (qualified, name, version) = parse_qref(reference)?;
    let found = match qualified {
        Some(p) => d.db.resolve_in(&p, kind, &name, version).map_err(|e| e.to_string())?,
        None => d.db.resolve_from(project, kind, &name, version).map_err(|e| e.to_string())?.map(|(_, v, m)| (v, m)),
    };
    let (version, manifest) = found.ok_or_else(|| format!("{kind} {reference} is not registered in {project} or shared"))?;
    // A built-in Check keeps its project in its name, as its records name it (8.3).
    let name = match crate::defaults::built_in_name(reference).filter(|_| kind == "Check") {
        Some(b) => format!("{}/{b}", crate::defaults::RESERVED),
        None => name,
    };
    Ok(Resolved::new(name, version, manifest["spec"].clone()))
}

/// The pairs a Tool reference names, in `project` (area 11.1): the one pair `<tool>.<call>`
/// names; every call a server Tool lists, for its reference with no call (FS-877); the Tool
/// itself for one of drome's own. A call the Tool does not list is `unknown-call`.
pub fn resolve_pairs_in(d: &Drome, project: &str, reference: &str) -> Result<Vec<Resolved>, String> {
    let (tool, call) = crate::server_tools::split_ref(reference);
    let t = resolve_in(d, project, "Tool", tool)?;
    pairs_of(t, call, reference)
}

/// The pairs of the resolved Tool `t` that `call` names, as `resolve_pairs_in` gives them.
pub fn pairs_of(t: Resolved, call: Option<&str>, reference: &str) -> Result<Vec<Resolved>, String> {
    if !crate::server_tools::is_server(&t.spec) {
        return match call {
            None => Ok(vec![t]),
            Some(_) => Err(format!("{}: {reference}: {} is one of drome's own Tools, which lists no calls", crate::server_tools::UNKNOWN_CALL, t.name)),
        };
    }
    let names = crate::server_tools::call_names(&t.name, &t.spec);
    let wanted: Vec<String> = match call {
        Some(c) if names.iter().any(|n| n == c) => vec![c.to_string()],
        Some(c) => {
            return Err(format!("{}: {reference}: the Tool {} version {} lists no call {c}, only {}", crate::server_tools::UNKNOWN_CALL, t.name, t.version, names.join(", ")));
        }
        None => names,
    };
    Ok(wanted
        .into_iter()
        .filter_map(|c| {
            let spec = crate::server_tools::pair_spec(&t.name, &t.spec, &c)?;
            Some(Resolved { name: t.name.clone(), version: t.version, spec, call: Some(c) })
        })
        .collect())
}

/// `resolve_pairs_in`, in the project of `job`.
pub fn resolve_pairs_for(d: &Drome, job: &str, reference: &str) -> Result<Vec<Resolved>, String> {
    resolve_pairs_in(d, &project_of(d, job), reference)
}

/// The pair among `pairs` that `name` names, as `Attempt::tool` reads it.
pub fn find_pair<'a>(pairs: &'a [Resolved], name: &str) -> Option<&'a Resolved> {
    let (base, call) = crate::server_tools::split_ref(name);
    let base = base.rsplit('/').next().unwrap_or(base);
    let base = base.split('@').next().unwrap_or(base);
    if let Some(c) = call {
        return pairs.iter().find(|t| t.name == base && t.call.as_deref() == Some(c));
    }
    if let Some(t) = pairs.iter().find(|t| t.offered() == base) {
        return Some(t);
    }
    let mut of = pairs.iter().filter(|t| t.name == base);
    match (of.next(), of.next()) {
        (Some(t), None) => Some(t),
        _ => None,
    }
}

/// `resolve_in`, in the project of `job`.
pub fn resolve_for(d: &Drome, job: &str, kind: &str, reference: &str) -> Result<Resolved, String> {
    resolve_in(d, &project_of(d, job), kind, reference)
}

/// A reference wherever it is held, for a reader that has no project at hand.
pub fn resolve(d: &Drome, kind: &str, reference: &str) -> Result<Resolved, String> {
    if kind == "Check" && crate::defaults::built_in_name(reference).is_some() {
        return resolve_in(d, crate::defaults::RESERVED, kind, reference);
    }
    let (name, version) = parse_ref(reference)?;
    let (version, manifest) = d
        .db
        .resolve(kind, &name, version)
        .map_err(|e| e.to_string())?
        .ok_or_else(|| format!("{kind} {reference} is not registered"))?;
    Ok(Resolved::new(name, version, manifest["spec"].clone()))
}

/// The job's manifest as admitted, from the store, with every node created at run time since
/// among its nodes, in the order created (4.4); each node naming a Role as it was resolved when
/// admitted or created, which it runs on for the whole job (8.1, FS-391).
pub fn declaration(d: &Drome, job: &str) -> Result<Value, String> {
    let j = d.db.job(job).map_err(|e| e.to_string())?.ok_or_else(|| format!("no job {job}"))?;
    let bytes = d.store.get(&j.declaration).map_err(|e| e.to_string())?.ok_or("the job's declaration is not in the store")?;
    let mut m: Value = serde_json::from_slice(&bytes).map_err(|e| format!("the job's declaration is not JSON: {e}"))?;
    for c in crate::growth::created(d, job)? {
        let bytes = d.store.get(&c.declaration).map_err(|e| e.to_string())?.ok_or("a created node's declaration is not in the store")?;
        let decl: Value = serde_json::from_slice(&bytes).map_err(|e| format!("a created node's declaration is not JSON: {e}"))?;
        if let Some(nodes) = m["spec"]["nodes"].as_array_mut() {
            nodes.push(decl);
        }
    }
    let named = |m: &Value| m["spec"]["nodes"].as_array().is_some_and(|ns| ns.iter().any(|n| n.get("role").is_some()));
    if named(&m) {
        let resolved: std::collections::BTreeMap<String, String> =
            admitted_nodes(d, job)?.into_iter().filter_map(|n| n.resolved.map(|r| (n.name, r))).collect();
        for node in m["spec"]["nodes"].as_array_mut().into_iter().flatten().filter(|n| n.get("role").is_some()) {
            let Some(digest) = node["name"].as_str().and_then(|n| resolved.get(n)) else { continue };
            let bytes = d.store.get(digest).map_err(|e| e.to_string())?.ok_or("a node's declaration as resolved is not in the store")?;
            *node = serde_json::from_slice(&bytes).map_err(|e| format!("a node's declaration as resolved is not JSON: {e}"))?;
        }
    }
    Ok(m)
}

/// Every node of the job as recorded: those its `admitted` record holds, then each `created`
/// record's, in the order created (4.4).
pub fn admitted_nodes(d: &Drome, job: &str) -> Result<Vec<AdmittedNode>, String> {
    let admitted = d.db.bodies(job, Admitted::KIND).map_err(|e| e.to_string())?;
    let mut out: Vec<AdmittedNode> = admitted
        .first()
        .and_then(|a| serde_json::from_value::<Vec<AdmittedNode>>(a["nodes"].clone()).ok())
        .unwrap_or_default();
    // What each re-application changed or added replaces what the job was admitted with (5.5).
    for r in d.db.bodies(job, Reapplied::KIND).map_err(|e| e.to_string())? {
        for n in r["resolved"].as_object().into_iter().flat_map(|o| o.values()) {
            let Ok(n) = serde_json::from_value::<AdmittedNode>(n.clone()) else { continue };
            match out.iter_mut().find(|o| o.name == n.name) {
                Some(o) => *o = n,
                None => out.push(n),
            }
        }
    }
    out.extend(crate::growth::created(d, job)?.into_iter().map(|c| c.resolved));
    Ok(out)
}

/// A node's entry in its job's declaration.
pub fn node_decl(decl: &Value, node: &str) -> Value {
    decl["spec"]["nodes"].as_array().into_iter().flatten().find(|n| n["name"] == node).cloned().unwrap_or(Value::Null)
}

/// The policy a job was admitted under.
pub fn policy(d: &Drome, version: &str) -> Result<Policy, String> {
    let mut spec = if version == base_policy() { json!({}) } else { resolve(d, "Policy", version)?.spec };
    // The base policy's approvers are the owner, where the layer leaves them absent; a declared
    // `approvers: []` still configures no answerer (FS-429, FS-36).
    if spec.get("approvers").is_none_or(Value::is_null) {
        spec["approvers"] = json!([d.owner_name()]);
    }
    Ok(Policy { version: version.into(), spec, project: None, owner: None, layers: vec![] })
}

/// The policy an attempt of a job of `project` runs under, from the versions of its three layers
/// (FS-963): the job's own, `job`, with the placement of every layer together, each layer kept to
/// name in a refusal. The owner's is the Policy `owner` of `shared`, the project's is found in the
/// project, then in `shared`.
pub fn layered(d: &Drome, project: &str, owner: Option<String>, project_layer: Option<String>, job: &str) -> Result<Policy, String> {
    let mut p = policy(d, job)?;
    let mut layers = Vec::new();
    if let Some(o) = &owner {
        let (_, v) = parse_ref(o)?;
        let spec = d
            .db
            .resolve_in(crate::db::SHARED, "Policy", crate::projects::OWNER_POLICY, v)
            .map_err(|e| e.to_string())?
            .map(|(_, m)| m["spec"].clone())
            .unwrap_or(json!({}));
        layers.push((o.clone(), spec));
    }
    if let Some(l) = &project_layer {
        let (_, n, v) = parse_qref(l)?;
        let spec = d.db.resolve_from(project, "Policy", &n, v).map_err(|e| e.to_string())?.map(|(_, _, m)| m["spec"].clone()).unwrap_or(json!({}));
        layers.push((l.clone(), spec));
    }
    layers.push((job.to_string(), p.spec.clone()));
    if layers.iter().any(|(_, s)| s["placement"].is_array()) {
        p.spec["placement"] = crate::labels::placement_of_layers(&layers);
    }
    Ok(Policy { project: project_layer, owner, layers, ..p })
}

/// How a layer's changes reach running jobs: its newest version's `mode`, `follow` when it
/// declares none (FS-256, FS-257).
fn pinned(spec: &Value) -> bool {
    spec["mode"] == "pinned"
}

/// The version a layer's attempt takes: the newest of a layer that follows, the version the job
/// was admitted under for a layer that is pinned. Each layer's mode is its own, so a layer that
/// pins does not pin another (FS-256).
fn layer_version(d: &Drome, project: &str, name: &str, admitted: Option<&str>) -> Result<String, String> {
    let (_, name, _) = parse_qref(name)?;
    let (_, version, manifest) = d
        .db
        .resolve_from(project, "Policy", &name, None)
        .map_err(|e| e.to_string())?
        .ok_or_else(|| format!("the policy {name} is not registered in {project} or shared"))?;
    match admitted {
        Some(a) if pinned(&manifest["spec"]) => Ok(a.to_string()),
        _ => Ok(format!("{name}@{version}")),
    }
}

/// The policy an attempt of `job` starting now runs under, layer by layer (ARCHITECTURE.md, "What
/// an attempt records"; FS-963).
pub fn policy_now(d: &Drome, job: &str, admitted_job: &str) -> Result<Policy, String> {
    let admitted: Policies = d
        .db
        .bodies(job, Admitted::KIND)
        .map_err(|e| e.to_string())?
        .first()
        .and_then(|a| serde_json::from_value(a["policies"].clone()).ok())
        .unwrap_or(Policies { owner: None, project: None, job: admitted_job.into() });
    let in_project = project_of(d, job);
    let own = match admitted.job.rsplit_once('@') {
        Some((name, _)) if admitted.job != base_policy() => layer_version(d, &in_project, name, Some(&admitted.job))?,
        _ => admitted.job.clone(),
    };
    // The project's layer is its Project's `policy` (6.1).
    let layer = crate::projects::policy_of(&d.db, &in_project)?;
    let project = layer.as_deref().map(|name| layer_version(d, &in_project, name, admitted.project.as_deref())).transpose()?;
    // The owner's layer is read each time: the Policy `owner` of `shared` as it is now, or as the
    // job was admitted under where it pins (FS-961, FS-256). A job admitted before it existed, or
    // before batch fixes-20, is held to it from its next attempt.
    let owner = match crate::projects::owner_layer(&d.db)? {
        Some(_) => Some(layer_version(d, crate::db::SHARED, crate::projects::OWNER_POLICY, admitted.owner.as_deref())?),
        None => None,
    };
    layered(d, &in_project, owner, project, &own)
}

/// The attempt's `attempt-started` record, once there is one.
pub fn started_record(d: &Drome, job: &str, id: &str) -> Result<Option<AttemptStarted>, String> {
    let recs = d.db.records_where(job, AttemptStarted::KIND, "attempt", id).map_err(|e| e.to_string())?;
    Ok(recs.last().and_then(|(_, _, b)| serde_json::from_value(b.clone()).ok()))
}

/// Builds an attempt of `node` from what the database holds: once it has started, with the
/// model and the recovery its `attempt-started` record names.
pub fn attempt_of(d: &Drome, job: &str, node: &str, id: &str) -> Result<Arc<Attempt>, String> {
    let j = d.db.job(job).map_err(|e| e.to_string())?.ok_or_else(|| format!("no job {job}"))?;
    let n = d.db.node(job, node).map_err(|e| e.to_string())?.ok_or_else(|| format!("no node {node} in {job}"))?;
    let full = declaration(d, job)?;
    let node_full = node_decl(&full, node);
    let started = started_record(d, job, id)?;
    // The declaration it runs: an attempt started is what its record says; one starting now runs
    // the job's current declaration, a re-application's once there is one (5.27, FS-759).
    let job_version = match &started {
        Some(s) => s.identity.job_version,
        None => full["metadata"]["version"].as_u64().unwrap_or(j.version),
    };
    // A resolver's attempt runs the node's declaration with the resolver's own parts put in (4.2).
    let resolves = started.as_ref().and_then(|s| s.resolves.clone());
    let decl = if resolves.is_some() { crate::questions::resolver_decl(&node_full) } else { node_full.clone() };
    let branch = started.as_ref().map(AttemptStarted::branch).unwrap_or(1);
    let model_ref = match &started {
        Some(s) => s.model.clone(),
        None => n.model.clone(),
    };
    let model = model_ref.as_deref().map(|m| resolve_for(d, job, "Model", m)).transpose()?;
    let granted: Vec<String> = match &resolves {
        Some(_) => admitted_node(d, job, node)?
            .and_then(|a| a.resolver)
            .and_then(|r| r["tools"].as_array().map(|t| t.iter().filter_map(|x| x.as_str().map(str::to_string)).collect()))
            .unwrap_or_else(|| n.tools.clone()),
        None => n.tools.clone(),
    };
    // Each grant its pairs: a node admitted before area 11.1 named a server Tool by its version
    // alone, which is each call that version lists.
    let mut tools = Vec::new();
    for t in &granted {
        tools.extend(resolve_pairs_for(d, job, t)?);
    }
    let mut proposes = Vec::new();
    for p in decl["proposes"].as_array().into_iter().flatten().filter_map(Value::as_str) {
        match resolve_pairs_for(d, job, p) {
            Ok(pairs) => proposes.extend(pairs),
            Err(_) => {
                let (name, call) = crate::server_tools::split_ref(p);
                let name = parse_ref(name).map(|(n, _)| n).unwrap_or_else(|_| name.to_string());
                proposes.push(Resolved { name, version: 0, spec: json!({}), call: call.map(str::to_string) });
            }
        }
    }
    let replaces = d.db.attempts(job, node).map_err(|e| e.to_string())?.into_iter().find(|a| a.attempt == id).and_then(|a| a.replaces);
    let skills = admitted_list(d, job, node, "skills")?
        .iter()
        .map(|s| resolve_for(d, job, "Skill", s).map(|r| r.spec["text"].as_str().unwrap_or_default().to_string()))
        .collect::<Result<Vec<_>, _>>()?;
    let resolve_all = |field: &str| -> Result<Vec<Resolved>, String> {
        admitted_list(d, job, node, field)?.iter().map(|c| resolve_for(d, job, "Check", c)).collect()
    };
    let invariants = resolve_all("invariants")?;
    let checks = resolve_all("checks")?;
    let loaded = crate::registrations::loaded(d, job, node)?;
    let (inputs, proposals) = match &resolves {
        Some(_) => (crate::questions::resolver_inputs(d, job, &node_full)?, vec![]),
        None => ready_record(d, job, node)?.map(|r| (r.inputs, r.proposals)).unwrap_or_default(),
    };
    // An attempt that has started keeps the layers' versions it started with, whatever has been
    // registered since (FS-255).
    let policy = match &started {
        Some(s) => layered(d, &project_of(d, job), s.identity.owner_policy_version.clone(), s.identity.project_policy_version.clone(), &s.identity.policy_version)?,
        None => policy_now(d, job, &j.policy)?,
    };
    let budget = model.as_ref().map(|m| crate::context::budget(&decl, &policy.spec, &m.spec));
    let given = started.as_ref().and_then(|s| s.resources.clone()).and_then(|r| serde_json::from_value(r).ok());
    let mut limits = Limits::of(&decl, &policy.spec, admitted_list(d, job, node, "pool")?);
    // Nor does it choose a Model without tool calls for a node that needs one (FS-510), which
    // admission refuses for what it admits; a node created later is held to the same.
    if crate::admission::needs_tool_call(&decl).is_some() {
        let mut serving = Vec::new();
        for m in std::mem::take(&mut limits.pool) {
            if crate::gateway::serves_tool_calls(&resolve_for(d, job, "Model", &m)?.spec) {
                serving.push(m);
            }
        }
        limits.pool = serving;
    }
    // Escalation passes over a pool model placement forbids for what the node could reach (FS-311).
    if resolves.is_none() && !limits.pool.is_empty() {
        let reached = crate::placement::reachable(d, job, node, &inputs, &tools, &policy.spec)?;
        let mut unplaced = Vec::new();
        for m in &limits.pool {
            let spec = resolve_for(d, job, "Model", m)?.spec;
            if !crate::placement::allowed(&policy.spec, &crate::placement::with_model(d, &reached, &spec)?, m) {
                unplaced.push(m.clone());
            }
        }
        limits.unplaced = unplaced;
        limits.reachable = Some(reached.to_json());
    }
    Ok(Arc::new(Attempt {
        job: job.into(),
        job_name: j.name,
        job_version,
        node: node.into(),
        id: id.into(),
        branch,
        kind: n.kind,
        decl,
        policy,
        replaces,
        recovery: started.and_then(|s| s.recovery),
        limits,
        model,
        tools,
        skills,
        loaded,
        budget,
        proposes,
        invariants,
        checks,
        inputs,
        proposals,
        token: hex::encode(rand::random::<[u8; 32]>()),
        sandbox_token: hex::encode(rand::random::<[u8; 32]>()),
        dir: d.state.join("attempts").join(id),
        sandbox_dir: d.state.join("sandboxes").join(id),
        profile: d.seams.profile(),
        busy: tokio::sync::Mutex::new(()),
        ended: AtomicBool::new(false),
        emitted: AtomicBool::new(false),
        end: Notify::new(),
        units: Mutex::new(Vec::new()),
        sandbox: tokio::sync::Mutex::new(None),
        servers: Mutex::new(Vec::new()),
        claim: Mutex::new(None),
        renewals_stopped: AtomicBool::new(false),
        resolves,
        role: None,
        given,
    }))
}

/// What the node was admitted with under `field` — its skills, its contract's Checks, its
/// inputs — each at an exact version (FS-248).
pub fn admitted_list(d: &Drome, job: &str, node: &str, field: &str) -> Result<Vec<String>, String> {
    let Some(n) = admitted_node(d, job, node)? else { return Ok(vec![]) };
    let n = serde_json::to_value(n).map_err(|e| e.to_string())?;
    Ok(n[field].as_array().into_iter().flatten().filter_map(|s| s.as_str().map(str::to_string)).collect())
}

/// The node whose proposals `node` carries out, if it declares one (2.4).
pub fn carries_out(d: &Drome, job: &str, node: &str) -> Result<Option<String>, String> {
    Ok(admitted_node(d, job, node)?.and_then(|n| n.carries_out))
}

/// The node as its job's `admitted` record holds it, or its `created` record (4.4).
pub fn admitted_node(d: &Drome, job: &str, node: &str) -> Result<Option<AdmittedNode>, String> {
    Ok(admitted_nodes(d, job)?.into_iter().find(|n| n.name == node))
}

/// The node `node` fuses, if it is a fuse (3.1).
pub fn fuses(d: &Drome, job: &str, node: &str) -> Result<Option<String>, String> {
    Ok(admitted_node(d, job, node)?.and_then(|n| n.fuse).and_then(|f| f["of"].as_str().map(str::to_string)))
}

/// The nodes whose outputs `node` waits for: for a fuse, the node it fuses; its inputs, in its
/// order; then the node whose proposals it carries out.
pub fn sources(d: &Drome, job: &str, node: &str) -> Result<Vec<String>, String> {
    let mut out: Vec<String> = fuses(d, job, node)?.into_iter().collect();
    for i in admitted_list(d, job, node, "inputs")? {
        if !out.contains(&i) {
            out.push(i);
        }
    }
    if let Some(p) = carries_out(d, job, node)?.filter(|p| !out.contains(p)) {
        out.push(p);
    }
    Ok(out)
}

/// A fuse's candidates, once the node it fuses has ended with at least one: each branch's, in
/// branch order, `{from, artifact, branch, attempt}` (FS-177, FS-178). None before then, and for
/// ever if no branch produced one.
fn candidates(d: &Drome, job: &str, of: &str) -> Result<Option<Vec<ReadyInput>>, String> {
    let fused = d.db.node(job, of).map_err(|e| e.to_string())?.ok_or_else(|| format!("no node {of}"))?;
    if fused.state != "success" {
        return Ok(None);
    }
    let width = admitted_node(d, job, of)?.and_then(|n| n.width).unwrap_or(1);
    let seen = d.db.read(|c| crate::fanout::Seen::read(c, job, of)).map_err(|e| e.to_string())?;
    // Every branch has ended, so what bounds its recovery decides nothing here.
    let limits = Limits::of(&Value::Null, &Value::Null, vec![]);
    Ok(Some(
        crate::fanout::branches(&seen, width, &limits)
            .into_iter()
            .filter_map(|b| {
                Some(ReadyInput {
                    from: of.into(),
                    artifact: b.candidate?,
                    produced_by: b.attempt.clone(),
                    reused: Some(true),
                    dataset: None,
                    branch: Some(b.branch),
                    attempt: b.attempt,
                    earlier_round: None,
                    round: None,
                    import: None, version: None, model: None,
                    item: None, path: None, supersedes: None, generation: None, output: None,
                })
            })
            .collect(),
    ))
}

/// How a new attempt of a node starts: the attempt it replaces, if any (FS-17), why, and the
/// model it runs on, if not the node's own.
#[derive(Clone, Debug, Default)]
pub struct Start {
    pub replaces: Option<String>,
    /// The recovery's kind and number: `retry`, `escalation`, `stall`, `answer`,
    /// `interrupted`, `rederive`, `stale`, `complaint` or `replacement`; `rejected` for a new round
    /// of a fanned-out node, and `round` for its fuse's next attempt (3.2).
    pub kind: Option<&'static str>,
    /// What the recovery follows, when it is not the attempt replaced: a complaint's call (2.4).
    pub after: Option<String>,
    pub k: Option<u64>,
    /// `name@version`; None for the replaced attempt's model, or the node's.
    pub model: Option<String>,
    /// Who asked for it, for a re-derivation through the API.
    pub by: Option<String>,
    /// The round it starts, for a fanned-out node whose fuse rejected every candidate (FS-370).
    pub round: Option<u64>,
    /// Records appended with the attempt's start, before it: a stale node's new `ready` record
    /// and how its staleness was handled (2.3).
    pub records: Vec<Record>,
    /// For an escalation, the pool models it passed over for placement (6.4).
    pub skipped: Vec<Value>,
}

impl Start {
    /// A new attempt after `replaces`, for `kind`.
    pub fn after(replaces: &str, kind: &'static str) -> Start {
        Start { replaces: Some(replaces.into()), kind: Some(kind), ..Start::default() }
    }
}

/// Starts a new attempt of `node` as `start` says.
pub async fn start_node(d: &Arc<Drome>, job: &str, node: &str, start: Start) {
    if let Err(e) = try_start_node(d, job, node, start).await {
        d.log(format!("{job}/{node}: no attempt could be started: {e}"));
    }
}

async fn try_start_node(d: &Arc<Drome>, job: &str, node: &str, start: Start) -> Result<(), String> {
    // A fanned-out node's branches start together, each in its own unit, none waiting on
    // another (FS-171).
    let mut launches = Vec::new();
    for id in record_start(d, job, node, &start)? {
        launches.push(launch(d, attempt_of(d, job, node, &id)?));
    }
    futures_util::future::join_all(launches).await;
    Ok(())
}

/// Makes the starts a suspension kept, at the job's resumption (5.14): each recorded in the order
/// it was called for, as `record_start` decides it now, and its attempts launched.
pub fn start_deferred(d: &Arc<Drome>, job: &str, waiting: Vec<(String, Start)>) {
    for (node, start) in waiting {
        let ids = match record_start(d, job, &node, &start) {
            Ok(ids) => ids,
            Err(e) => {
                d.log(format!("{job}/{node}: no attempt could be started at the resumption: {e}"));
                continue;
            }
        };
        for id in ids {
            match attempt_of(d, job, &node, &id) {
                Ok(a) => {
                    let d = d.clone();
                    tokio::spawn(async move { launch(&d, a).await });
                }
                Err(e) => d.log(format!("{job}/{node}: {id} could not be launched: {e}")),
            }
        }
    }
}

/// Whether every input `node` declares has a current output, and if so the `ready` record that
/// makes it ready: each input's producer, the digest of its current output, and the attempt that
/// published it, reused rather than recomputed (FS-146, FS-147). None while one has none. A node
/// that carries out another's proposals waits for its output as for an input, and is given the
/// proposals of the attempt that published it (2.4).
pub fn readiness(d: &Drome, job: &str, node: &str) -> Result<Option<Ready>, String> {
    let carried = carries_out(d, job, node)?;
    let fused = fuses(d, job, node)?;
    let mut inputs = Vec::new();
    let mut proposals = Vec::new();
    // A fuse reads its candidates first, before any input of its own (3.1); a firstPass fuse
    // starts with the first of them (FS-187).
    if let Some(of) = &fused {
        let c = if crate::cascade::is_first_pass(d, job, node)? { crate::cascade::first_candidates(d, job, of)? } else { candidates(d, job, of)? };
        let Some(c) = c else { return Ok(None) };
        inputs.extend(c);
    }
    // A consultation's input from the round before is marked as from an earlier round (FS-240).
    let declared = node_decl(&declaration(d, job)?, node);
    let mut absent = Vec::new();
    for from in sources(d, job, node)?.into_iter().filter(|f| Some(f) != fused.as_ref()) {
        // A skipped node's final answer will never exist: settled, absent (2.8, FS-699); one read
        // only by its named outputs is settled below.
        if carried.as_deref() != Some(from.as_str()) && crate::outputs::is_skipped(d, job, &from)? {
            if crate::outputs::reads_answer(&declared, &from) {
                absent.push(from);
            }
            continue;
        }
        let Some((artifact, attempt)) = crate::staleness::current_output(d, job, &from)? else { return Ok(None) };
        // A producer read only by its named outputs gives no final answer here: each output is an
        // input of its own, below (2.6, FS-672).
        if carried.as_deref() != Some(from.as_str()) && !crate::outputs::reads_answer(&declared, &from) {
            continue;
        }
        if carried.as_deref() == Some(from.as_str()) {
            proposals = proposals_of(d, job, &attempt)?;
        }
        let mark = declared["inputs"].as_array().into_iter().flatten().find(|i| i["from"] == from.as_str() && i["earlierRound"] == true);
        inputs.push(ReadyInput {
            from,
            artifact,
            produced_by: Some(attempt),
            reused: Some(true),
            dataset: None,
            branch: None,
            attempt: None,
            earlier_round: mark.map(|_| true),
            round: mark.and_then(|m| m["round"].as_u64()),
        import: None, version: None, model: None,
        item: None, path: None, supersedes: None, generation: None, output: None,
        });
    }
    // Each named output it reads, published with its producer's current final answer (2.6).
    match crate::outputs::ready_inputs(d, job, &declared, &mut absent)? {
        Some(named) => inputs.extend(named),
        None => return Ok(None),
    }
    // A Dataset input is ready at once: the items of the version the job's admission pinned (2.5,
    // 7.1).
    for ds in admitted_list(d, job, node, "datasets")? {
        let items = dataset_inputs(d, &project_of(d, job), &ds, pinned_version(d, job, &ds)?)?;
        // Its current items, those no other item of the version supersedes, unless the input
        // declares `items: all` (FS-691, OQ-70).
        let all = declared["inputs"].as_array().into_iter().flatten().any(|i| i["dataset"] == ds.as_str() && i["items"] == "all");
        inputs.extend(if all { items } else { current_items(items) });
    }
    // An import is ready at once: the version admission pinned (6.2).
    for import in admitted_list(d, job, node, "imports")? {
        let artifact = crate::exports::import_digest(d, &project_of(d, job), &import)?;
        inputs.push(ReadyInput { from: import.clone(), artifact, produced_by: None, reused: None, dataset: None, branch: None, attempt: None, earlier_round: None, round: None, import: Some(import), version: None, model: None, item: None, path: None, supersedes: None, generation: None, output: None });
    }
    // A Model's weights are ready at once: the version admission resolved, whatever is applied
    // since (7.4, FS-546).
    inputs.extend(model_inputs(d, job, node)?);
    Ok(Some(Ready { node: node.into(), inputs, proposals, absent }))
}

/// The version of the Dataset `ds` the job reads: the one its admission pinned, for whichever of its
/// nodes reads it, or the one a node added later pinned when it was created; None if no node
/// pins it, as for a job admitted before area 7.1 (FS-323).
pub fn pinned_version(d: &Drome, job: &str, ds: &str) -> Result<Option<u64>, String> {
    let admitted = d.db.bodies(job, Admitted::KIND).map_err(|e| e.to_string())?;
    let at_admission = admitted
        .first()
        .and_then(|a| a["nodes"].as_array().cloned())
        .into_iter()
        .flatten()
        .find_map(|n| n["datasetVersions"][ds].as_u64());
    if at_admission.is_some() {
        return Ok(at_admission);
    }
    Ok(admitted_nodes(d, job)?.iter().find_map(|n| n.dataset_versions.get(ds).copied()))
}

/// The items of version `version` of the Dataset `ds` a job of `project` names, or of the version
/// now, as ready inputs, in item order: `{from, artifact, dataset, version}`. The Dataset is the
/// project's, else `shared`'s (FS-965).
pub fn dataset_inputs(d: &Drome, project: &str, ds: &str, version: Option<u64>) -> Result<Vec<ReadyInput>, String> {
    let (key, _) = crate::labels::job_dataset(&d.db, project, ds)?;
    let version = match version {
        Some(v) => v,
        None => d.db.dataset_version(&key).map_err(|e| e.to_string())?,
    };
    // Each with its number, its path and what it supersedes (5.21, FS-629), and its Dataset's
    // generation, so that lineage finds it after a delete (5.22, FS-637).
    let items = d.db.dataset_rows_at(&key, version).map_err(|e| e.to_string())?;
    Ok(items
        .into_iter()
        .map(|i| ReadyInput {
            from: ds.into(),
            artifact: i.digest,
            item: Some(i.item),
            path: i.path,
            supersedes: i.supersedes,
            generation: Some(i.generation),
            output: None,
            produced_by: None,
            reused: None,
            dataset: Some(ds.into()),
            branch: None,
            attempt: None,
            earlier_round: None,
            round: None,
            import: None,
            version: Some(version),
            model: None,
        })
        .collect())
}

/// The items no other item among `items` supersedes: a Dataset's current items (FS-691).
pub fn current_items(items: Vec<ReadyInput>) -> Vec<ReadyInput> {
    let superseded: std::collections::HashSet<u64> = items.iter().filter_map(|i| i.supersedes).collect();
    items.into_iter().filter(|i| i.item.is_none_or(|n| !superseded.contains(&n))).collect()
}

/// The weights of each Model `node` reads, at the version its admission resolved, as ready
/// inputs: `{from, artifact, model}`, `from` and `model` both `name@version` (7.4).
pub fn model_inputs(d: &Drome, job: &str, node: &str) -> Result<Vec<ReadyInput>, String> {
    Ok(admitted_node(d, job, node)?
        .map(|n| n.models)
        .unwrap_or_default()
        .into_iter()
        .map(|m| ReadyInput {
            from: m.reference(),
            artifact: m.weights.clone(),
            produced_by: None,
            reused: None,
            dataset: None,
            branch: None,
            attempt: None,
            earlier_round: None,
            round: None,
            import: None,
            version: None,
            model: Some(m.reference()),
            item: None,
            path: None,
            supersedes: None,
            generation: None,
            output: None,
        })
        .collect())
}

/// Whether the node declares anything it reads: inputs from other nodes, a node whose proposals
/// it carries out, a Dataset, an import or a Model's weights.
pub(crate) fn declares_inputs(d: &Drome, job: &str, node: &str) -> Result<bool, String> {
    Ok(!sources(d, job, node)?.is_empty()
        || !admitted_list(d, job, node, "datasets")?.is_empty()
        || !admitted_list(d, job, node, "imports")?.is_empty()
        || !model_inputs(d, job, node)?.is_empty())
}

/// The proposals `attempt` recorded, in order (FS-32, FS-148).
fn proposals_of(d: &Drome, job: &str, attempt: &str) -> Result<Vec<ReadyProposal>, String> {
    let recs = d.db.records_where(job, Proposed::KIND, "attempt", attempt).map_err(|e| e.to_string())?;
    Ok(recs
        .into_iter()
        .filter_map(|(_, _, b)| serde_json::from_value::<Proposed>(b).ok())
        .map(|p| ReadyProposal { proposal: p.call, tool: p.tool, arguments: p.arguments })
        .collect())
}

/// The width drome gives a node whose declaration leaves it open: the cheapest, 1, until the
/// chooser of area 6.4. A task class is the node's name in its project; it has history once an
/// attempt of a node of that name has ended (FS-272).
fn choose_width(d: &Drome, job: &str, node: &str) -> Result<Choice, String> {
    let history = d.db.history(node).map_err(|e| e.to_string())?;
    let objective = declaration(d, job)?["spec"]["objective"].clone();
    let rule = if history == 0 { "no history: cheapest" } else { "cheapest" };
    Ok(Choice {
        node: node.into(),
        field: "width".into(),
        value: 1,
        rule: rule.into(),
        inputs: json!({"taskClass": node, "history": history, "objective": objective}),
    })
}

/// The kinds of recovery that start one branch again, the replaced attempt's; any other start
/// of a node that has attempts — a re-derivation, by any route — starts every branch afresh
/// (ARCHITECTURE.md, "Candidates, and the node's outcome").
const IN_BRANCH: &[&str] = &["retry", "escalation", "stall", "answer", "interrupted", crate::recovery::CAPABILITY_RETRY];

/// Numbers and records the new attempts of `node` that `start` calls for, under the lock that
/// makes two starts at once take different ids, and returns their ids: one for a node of width 1
/// or a recovery within a branch, one per branch otherwise, all in one append (FS-168, FS-171).
/// Records nothing and returns none for a first start of a node that is no longer `admitted` —
/// another start took it — or whose inputs are not all published yet, when it waits (FS-134).
pub fn record_start(d: &Arc<Drome>, job: &str, node: &str, start: &Start) -> Result<Vec<String>, String> {
    let _starting = d.starting.lock().unwrap();
    let j = d.db.job(job).map_err(|e| e.to_string())?.ok_or("no such job")?;
    let state = d.db.node(job, node).map_err(|e| e.to_string())?.map(|n| n.state).unwrap_or_default();
    if start.replaces.is_none() && state != "admitted" {
        return Ok(vec![]);
    }
    // A producer re-derived for a complaint is re-derived once, however many complain (2.4).
    if start.kind == Some(crate::complaint::KIND) && state == "running" {
        return Ok(vec![]);
    }
    // A fuse's next attempt, after a round, starts once, however many candidates call for it.
    if start.kind == Some(crate::cascade::ROUND) {
        let last = d.db.attempts(job, node).map_err(|e| e.to_string())?.pop().map(|x| x.attempt);
        if last != start.replaces {
            return Ok(vec![]);
        }
    }
    if j.cancelled {
        let rec = NodeState::new(node, "cancelled", Some("cancelled"));
        d.db.append(job, "", &[rec.record()]).map_err(|e| e.to_string())?;
        return Ok(vec![]);
    }
    // A job abandoned or failed starts no attempt (FS-264, FS-265).
    if matches!(j.outcome.as_deref(), Some("abandoned" | "failed")) {
        if state == "admitted" {
            let mut rec = NodeState::new(node, "cancelled", Some("cancelled"));
            rec.reason = Some("the job was stopped before this node started".into());
            d.db.append(job, "", &[rec.record()]).map_err(|e| e.to_string())?;
        }
        return Ok(vec![]);
    }
    // A suspended job starts no attempt: the start is kept as it was called for, and made at the
    // resumption, in order (5.14, FS-493, FS-494).
    if d.db.suspension(job).map_err(|e| e.to_string())?.is_some() {
        d.deferred.lock().unwrap().entry(job.to_string()).or_default().push((node.to_string(), start.clone()));
        d.log(format!("{job}/{node}: the job is suspended; its next attempt waits for the resumption"));
        return Ok(vec![]);
    }
    let mut first = Vec::new();
    let mut fresh = None;
    if start.replaces.is_none() && d.db.seq_of(job, Ready::KIND, "node", node).map_err(|e| e.to_string())?.is_none() {
        let declares = declares_inputs(d, job, node)?;
        match readiness(d, job, node)? {
            // Every input it declares will never exist: skipped, with no attempt, and its readers
            // settle in turn (2.8, FS-699).
            Some(ready) if declares && ready.inputs.is_empty() && !ready.absent.is_empty() => {
                let mut rec = NodeState::new(node, "skipped", Some("skipped"));
                rec.absent = Some(ready.absent.clone());
                first.push(ready.record());
                first.push(rec.record());
                d.db.append(job, "", &first).map_err(|e| e.to_string())?;
                d.log(format!("{job}/{node}: skipped: none of its inputs exists ({})", ready.absent.join(", ")));
                spawn_consumers(d, job, node);
                return Ok(vec![]);
            }
            Some(ready) if declares => {
                first.push(ready.record());
                fresh = Some(ready.inputs);
            }
            Some(_) => {}
            None => return Ok(vec![]),
        }
    }
    let n = d.db.count("SELECT COUNT(*) FROM attempt WHERE job_id = ?1", job).map_err(|e| e.to_string())?;
    let a = attempt_of(d, job, node, &format!("{job}-a{}", n + 1))?;
    // Where the declaration leaves the width open, drome fixes it before the node's first attempt,
    // and records with what and by which rule (FS-270, FS-271).
    if start.replaces.is_none() && a.decl["width"].is_object() && d.db.seq_of(job, Choice::KIND, "node", node).map_err(|e| e.to_string())?.is_none() {
        first.push(choose_width(d, job, node)?.record());
    }
    // A partial fence is never used where the policy requires a full one (FS-53).
    let isolation = a.profile.isolation();
    if a.policy.isolation() == "full" && isolation != "full" {
        let mut rec = NodeState::new(node, "failed", Some("failed"));
        rec.reason = Some(format!(
            "the policy {} requires full isolation, and units start with {isolation} isolation (without {})",
            a.policy.version,
            a.profile.without.as_deref().unwrap_or_default()
        ));
        first.push(rec.record());
        d.db.append(job, "", &first).map_err(|e| e.to_string())?;
        d.log(format!("{job}/{node}: no attempt started: the policy requires full isolation"));
        return Ok(vec![]);
    }
    // Which branches start, each with the attempt it replaces.
    let width = crate::fanout::width(&a.decl);
    let rows = d.db.attempts(job, node).map_err(|e| e.to_string())?;
    let branches: Vec<(u64, Option<String>)> = match &start.replaces {
        Some(r) if width == 1 || start.kind.is_some_and(|k| IN_BRANCH.contains(&k)) => {
            vec![(rows.iter().find(|x| x.attempt == *r).map(|x| x.branch).unwrap_or(1), Some(r.clone()))]
        }
        Some(r) => (1..=width)
            .map(|b| (b, rows.iter().filter(|x| x.branch == b).next_back().map(|x| x.attempt.clone()).or_else(|| Some(r.clone()))))
            .collect(),
        None => (1..=width).map(|b| (b, None)).collect(),
    };
    let admitted = admitted_node(d, job, node)?;
    let attempt_models = admitted.as_ref().map(|n| n.attempt_models.clone()).unwrap_or_default();
    let node_model = a.model.as_ref().map(|m| format!("{}@{}", m.name, m.version));
    first.extend(start.records.iter().cloned());
    // The labels the attempts could reach, against which every model they would use is checked
    // before any starts (FS-311, FS-312).
    let inputs = fresh.unwrap_or_else(|| a.inputs.clone());
    let reached = crate::placement::reachable(d, job, node, &inputs, &a.tools, &a.policy.spec)?;
    let mut refused: Vec<String> = Vec::new();
    let mut starts = Vec::new();
    let mut ids = Vec::new();
    let mut replacing: Vec<Option<String>> = Vec::new();
    // What each attempt of a program node that declares resources is given, fixed now: the GPUs
    // and processors free, else those it then waits for (7.3).
    let declared = &a.decl["resources"];
    let mut taken = if a.is_program() && crate::resources::declares(declared) { Some(crate::claims::planned_against(d)) } else { None };
    for (k, (branch, replaces)) in branches.into_iter().enumerate() {
        let id = format!("{job}-a{}", n + 1 + k as u64);
        // The model: the one recovery chose, else the replaced attempt's, which a branch keeps,
        // else the branch's own (FS-169, FS-170).
        let replaced_model = match &replaces {
            Some(r) => started_record(d, job, r)?.and_then(|s| s.model),
            None => None,
        };
        let model_ref = start
            .model
            .clone()
            .or(replaced_model)
            .or_else(|| crate::fanout::branch_model(node_model.as_deref(), &attempt_models, branch));
        let model = model_ref.as_deref().map(|m| resolve_for(d, job, "Model", m)).transpose()?;
        if let (Some(m), Some(r)) = (&model, &model_ref)
            && !crate::placement::allowed(&a.policy.spec, &crate::placement::with_model(d, &reached, &m.spec)?, &m.name)
            && !refused.contains(r)
        {
            refused.push(r.clone());
        }
        let budget = model.as_ref().map(|m| crate::context::budget(&a.decl, &a.policy.spec, &m.spec));
        // A round's attempts carry it, their retries within the round too (FS-370); a round a
        // complaint about the fuse's output started, too (FS-203).
        let round = match (&replaces, start.kind) {
            (_, Some(crate::cascade::REJECTED | crate::complaint::KIND)) if start.round.is_some() => start.round,
            (Some(r), Some(k)) if IN_BRANCH.contains(&k) => started_record(d, job, r)?.and_then(|s| s.round),
            _ => None,
        };
        let started = AttemptStarted {
            attempt: id.clone(),
            node: node.into(),
            replaces: replaces.clone(),
            identity: Identity { attempt: id.clone(), ..a.identity() },
            model: model_ref.clone(),
            isolation: isolation.into(),
            budget: if a.is_program() { None } else { budget },
            recovery: match (&replaces, start.kind) {
                (Some(replaced), Some(kind)) => Some(Recovery {
                    after: start.after.clone().unwrap_or_else(|| replaced.clone()),
                    kind: kind.into(),
                    k: start.k,
                    allowance: a.limits.retries,
                    model: model_ref,
                    by: start.by.clone(),
                    round: start.round.filter(|_| kind == crate::cascade::REJECTED || kind == crate::complaint::KIND),
                    skipped: start.skipped.clone(),
                }),
                _ => None,
            },
            branch: Some(branch),
            round,
            resolves: None,
            role: None,
            resources: taken.as_mut().map(|held| {
                let given = crate::resources::plan(&d.inventory, held, declared);
                held.push(given.clone());
                given.to_json()
            }),
        };
        starts.push(started.record());
        ids.push(id);
        replacing.push(replaces.clone());
    }
    // A model placement forbids starts no attempt: the node blocks on a person's question instead
    // (FS-312). Escalation never chooses one (FS-311), so this is a declared model, a branch's or
    // one the policy has since forbidden.
    if !refused.is_empty() {
        let pool = admitted_list(d, job, node, "pool")?;
        d.log(format!("{job}/{node}: no attempt started: {} not placed for {} content", refused.join(", "), reached.level));
        first.extend(crate::placement::block(d, job, node, &reached, refused, pool)?);
        d.db.append(job, "", &first).map_err(|e| e.to_string())?;
        return Ok(vec![]);
    }
    first.push(NodeState::new(node, "running", None).record());
    first.extend(starts);
    let started: Vec<(String, Option<String>)> = ids.iter().cloned().zip(replacing).collect();
    first.extend(closings(d, job, node, &started)?);
    d.db.append(job, "", &first).map_err(|e| e.to_string())?;
    Ok(ids)
}

/// Starts, in a task of its own, every node of the job that waits for `producer`, if it is now
/// ready: after the last branch of a fanned-out node ends, its fuse (FS-177).
pub fn spawn_consumers(d: &Arc<Drome>, job: &str, producer: &str) {
    let (d, job, producer) = (d.clone(), job.to_string(), producer.to_string());
    tokio::spawn(async move { start_consumers(&d, &job, &producer).await });
}

/// Starts every node of the job that waits for the output `producer` has just published, if it
/// is now ready (FS-134).
pub async fn start_consumers(d: &Arc<Drome>, job: &str, producer: &str) {
    let waiting = match d.db.nodes(job) {
        Ok(nodes) => nodes.into_iter().filter(|n| n.state == "admitted").map(|n| n.name).collect::<Vec<_>>(),
        Err(e) => return d.log(format!("{job}: the nodes waiting for {producer} could not be read: {e}")),
    };
    for node in waiting {
        if sources(d, job, &node).is_ok_and(|i| i.iter().any(|f| f == producer)) {
            start_node(d, job, &node, Start::default()).await;
        }
    }
}

/// Starts `start` once `delay` has passed, if the node still waits for it: running, with no
/// attempt started since the one it replaces, in a job not cancelled.
pub fn start_later(d: &Arc<Drome>, job: &str, node: &str, start: Start, delay: std::time::Duration) {
    let (d, job, node) = (d.clone(), job.to_string(), node.to_string());
    tokio::spawn(async move {
        // A little past the backoff, so that the records' times, in milliseconds, show it whole.
        // On the durable clock, which the clock seam may move on (ARCHITECTURE.md, "The clock").
        if !delay.is_zero() {
            crate::db::sleep_on_clock(delay + std::time::Duration::from_millis(50)).await;
        }
        let waiting = (|| -> Result<bool, String> {
            let n = d.db.node(&job, &node).map_err(|e| e.to_string())?.ok_or("no node")?;
            // The last attempt of the replaced one's branch: a branch waits on its own (3.1).
            let rows = d.db.attempts(&job, &node).map_err(|e| e.to_string())?;
            let branch = start.replaces.as_ref().and_then(|r| rows.iter().find(|x| x.attempt == *r)).map(|x| x.branch);
            let last = rows.iter().filter(|x| branch.is_none_or(|b| x.branch == b)).next_back().map(|a| a.attempt.clone());
            Ok(n.state == "running" && last == start.replaces)
        })();
        match waiting {
            Ok(true) => start_node(&d, &job, &node, start).await,
            Ok(false) => d.log(format!("{job}/{node}: no longer waits for its next attempt")),
            Err(e) => d.log(format!("{job}/{node}: its next attempt could not be started: {e}")),
        }
    });
}

/// Starts an attempt: a runner claims it, and the runner that holds the claim starts its unit
/// (ARCHITECTURE.md, "Runners, claims and leases"). A fuse's attempt is run by drome itself, with
/// no unit (3.2), and so no claim.
pub async fn launch(d: &Arc<Drome>, a: Arc<Attempt>) {
    if crate::fanout::fuse_of(&a.decl).is_some() {
        return crate::cascade::spawn(d, a);
    }
    // A node that executes append is run by drome itself too: it appends its inputs (12.2).
    if crate::appends::is_node(&a.decl) {
        return crate::appends::spawn_node(d, a);
    }
    crate::claims::offer(d, a).await;
}

/// Gives a claimed attempt its directory, token and socket, and starts its unit. A unit that
/// cannot be started ends the attempt `failed`, `transient` (FS-92).
pub async fn launch_claimed(d: &Arc<Drome>, a: Arc<Attempt>) {
    if let Err(e) = try_launch(d, &a).await {
        // A clean stop cut it off: the attempt stays as the log has it, and the stop removes
        // its unit (issue #134).
        if d.made.is_stopping() {
            d.log(format!("{}: its unit is not started, drome is stopping: {e}", a.id));
            return;
        }
        // Its job's cancellation ends it, in memory or, if it missed it, in the log; it records
        // nothing of its own (issue #139).
        if crate::cancellation::job_cancelled(d, &a.job) {
            d.log(format!("{}: its unit is not started, its job is cancelled", a.id));
            cleanup(d, &a).await;
            return;
        }
        d.log(format!("{}: its unit could not be started: {e}", a.id));
        let unit = UnitEvent { attempt: a.id.clone(), unit: String::new(), event: "failed-to-start".into(), status: None, reason: e };
        let ending = Ending {
            before: vec![unit.record()],
            ..Ending::fail("transient", "structural", "the attempt's unit could not be started", vec![Ev::Before(0)])
        };
        end(d, &a, ending).await;
        cleanup(d, &a).await;
    }
}

/// Makes a directory holding a socket drome serves and a token naming the attempt, for one of
/// its units: what the unit mounts at /run/drome (ARCHITECTURE.md, "The socket").
fn socket_dir(dir: &std::path::Path, token: &str) -> Result<tokio::net::UnixListener, String> {
    let io = |e: std::io::Error| format!("{}: {e}", dir.display());
    let _ = std::fs::remove_dir_all(dir);
    std::fs::create_dir_all(dir).map_err(io)?;
    std::fs::set_permissions(dir, std::fs::Permissions::from_mode(0o755)).map_err(io)?;
    let token_path = dir.join(crate::units::TOKEN);
    std::fs::write(&token_path, token).map_err(io)?;
    std::fs::set_permissions(&token_path, std::fs::Permissions::from_mode(0o644)).map_err(io)?;
    crate::unit_api::bind(&dir.join(crate::units::SOCKET)).map_err(io)
}

/// Serves one of an attempt's sockets until the attempt is cleaned up.
fn serve_socket(d: &Arc<Drome>, a: &Arc<Attempt>, listener: tokio::net::UnixListener, socket: &'static str, token: &str) {
    d.tokens.lock().unwrap().insert(token.to_string(), TokenState { attempt: a.id.clone(), socket, ended: false });
    let server = tokio::spawn(crate::unit_api::serve(d.clone(), a.clone(), listener, socket));
    a.servers.lock().unwrap().push(server);
}

/// Creates a unit's container, entering the unit in the register first (issue #134). The guard
/// counts the creation as in progress until the caller drops it, once its task has started. A
/// container that could not be created is removed whole, and leaves the register.
pub async fn create_unit(
    d: &Drome,
    id: &str,
    image: &crate::containerd::Image,
    spec: &serde_json::Value,
    labels: HashMap<String, String>,
) -> Result<(crate::register::Busy, Vec<crate::containerd::Mount>), String> {
    let creating = d.made.creating(id)?;
    match d.ctrd.create_container(id, image, spec, labels).await {
        Ok(rootfs) => Ok((creating, rootfs)),
        Err(e) => {
            let _ = remove_unit(d, id).await;
            Err(e)
        }
    }
}

/// Removes a unit whole, its task killed first, counted as a removal in progress; it leaves the
/// register once its task, container and snapshot are gone (issue #134).
///
/// The one place a unit is removed, for an attempt's clean-up, the clean stop, a started Tool's
/// unit and the start's reclaim alike (fixes-21, FS-979): while one removal of a unit is in
/// progress, a second waits for it and is given its result; and a unit this run has removed asks
/// containerd for nothing again, as when a program's unit, removed once its task ended, is
/// removed again by its attempt's clean-up.
pub async fn remove_unit(d: &Drome, id: &str) -> Result<(), String> {
    removal(d, id, false).await
}

/// `remove_unit` for the clean stop: a unit this run gave up is tried once more (FS-980).
pub async fn remove_unit_again(d: &Drome, id: &str) -> Result<(), String> {
    removal(d, id, true).await
}

async fn removal(d: &Drome, id: &str, again: bool) -> Result<(), String> {
    use crate::register::Removal;
    let _removing = d.made.removing();
    loop {
        match d.made.begin_removal(id, again) {
            Removal::Gone => return Ok(()),
            Removal::GivenUp(why) => return Err(why),
            Removal::Wait(mut first) => match first.wait_for(Option::is_some).await {
                Ok(result) => return result.clone().unwrap_or(Ok(())),
                // The first was dropped unfinished: this one goes on in its place.
                Err(_) => continue,
            },
            Removal::First(first) => {
                // The seam "Removals": a removal, once begun, may be delayed (a test build only).
                d.seams.removing().await;
                let removed = d.ctrd.remove_with(id, &Deletions(d)).await;
                // Its scratch space goes with it, whatever its removal came to (FS-563).
                crate::scratch::remove(&d.state, id);
                first.done(removed.clone());
                return removed;
            }
        }
    }
}

/// How a removal's deletions of a unit's task are seen: a test build logs each one asked, and
/// the seam "Removals" may make it fail (fixes-21).
struct Deletions<'a>(&'a Drome);

impl crate::containerd::TaskDeletions for Deletions<'_> {
    fn asked(&self, unit: &str) {
        if crate::seams::BUILT {
            self.0.log(format!("deletion of the task of the unit {unit} asked"));
        }
    }

    fn fault(&self, unit: &str) -> Option<crate::containerd::DeleteFault> {
        self.0.seams.task_delete_fault(unit)
    }
}

/// Records a unit drome has created, for `units()`: one of the attempt's, or, with `role`
/// `check`, a Check's unit checking its output, which runs no attempt.
pub fn register_unit(d: &Drome, a: &Attempt, unit: &str, role: &'static str, image: &str) {
    d.units.lock().unwrap().push(UnitInfo {
        job: a.job.clone(),
        unit: unit.into(),
        attempt: (role != "check").then(|| a.id.clone()),
        role,
        image: image.into(),
    });
}

/// A program node's image: the one containerd holds, or, when it holds none and the name is a
/// registry's, the one drome fetches from it and records as fetched before the unit starts
/// (ARCHITECTURE.md, "An image drome fetches"; FS-252).
async fn program_image(d: &Arc<Drome>, a: &Arc<Attempt>, name: &str) -> Result<crate::containerd::Image, String> {
    let reference = match crate::registry::parse(name) {
        Some(r) if !d.ctrd.has_image(name).await => r,
        _ => {
            // The crash point during an unpack (FS-560), armed for this node: a test build only.
            let stop = || d.seams.unpacking(&a.job, &a.job_name, &a.node);
            let armed = d.seams.unpack_armed(&a.job, &a.job_name, &a.node);
            return d.ctrd.unpacked_with(name, armed.then_some(&stop as &(dyn Fn() + Send + Sync))).await;
        }
    };
    let fetched = crate::registry::fetch(&d.http, &d.insecure_registries, &reference).await?;
    let image = d.ctrd.import_fetched(name, &fetched).await?;
    let rec = ImageFetch { attempt: a.id.clone(), image: name.into(), host: reference.host, digest: image.digest.clone() };
    d.db.append(&a.job, "", &[rec.record()]).map_err(|e| e.to_string())?;
    Ok(image)
}

async fn try_launch(d: &Arc<Drome>, a: &Arc<Attempt>) -> Result<(), String> {
    if d.seams.unit_start_fail() {
        return Err("the runtime refused to start the unit".into());
    }
    let listener = socket_dir(&a.dir, &a.token)?;
    d.attempts.lock().unwrap().insert(a.id.clone(), a.clone());
    // Held now where a cancellation looks: one recorded before is seen here, and one recorded
    // after finds it there (issue #139).
    if crate::cancellation::job_cancelled(d, &a.job) {
        return Err("its job is cancelled".into());
    }
    serve_socket(d, a, listener, "unit", &a.token);

    let unit = format!("{}-u{:04x}", a.id, rand::random::<u16>());
    let mut scratch = None;
    // Removes the scratch space again if the launch fails before the unit is registered (#224).
    let mut unkept = None;
    let (role, image, spec) = if a.is_program() {
        let program = &a.decl["program"];
        let name = program["image"].as_str().ok_or("the program names no image")?;
        let image = program_image(d, a, name).await?;
        // Its image proven on each GPU it holds, before its unit exists: a pair that failed ends
        // it `capability`, and its unit is never created (7.6, FS-586, FS-587).
        if let Some(given) = &a.given
            && let Some(reason) = crate::gpu_probes::prove(d, a, name, &image, given).await?
        {
            d.log(format!("{}: no unit is created: {reason}", a.id));
            end(d, a, Ending::fail("capability", "structural", &reason, vec![])).await;
            cleanup(d, a).await;
            return Ok(());
        }
        let command: Vec<String> =
            program["command"].as_array().into_iter().flatten().filter_map(|c| c.as_str().map(str::to_string)).collect();
        let mut spec = crate::units::program_spec(&unit, &command, &image.config, &a.dir, &a.profile);
        // drome-input and drome-output at /run/drome/bin, as in a sandbox unit (2.6, FS-669): the
        // attempt's folder has a `bin` folder for the mount to stand on.
        std::fs::create_dir_all(a.dir.join("bin")).map_err(|e| format!("{}: {e}", a.dir.display()))?;
        crate::units::give_bin(&mut spec, &d.loop_path);
        // What it declares, it gets exactly, and reads at /run/drome/resources.json (FS-335).
        if let Some(given) = &a.given {
            crate::resources::write_given(&a.dir, given)?;
            crate::resources::apply(&mut spec, &d.inventory, given);
            // Its scratch space, at /work, made empty now and removed with the unit (FS-563).
            if let Some((s, u)) = crate::scratch::give(&d.state, &unit, &mut spec, given)? {
                scratch = Some(s);
                unkept = Some(u);
            }
        }
        ("program", image, spec)
    } else {
        ("agent", d.agent_image.clone(), crate::units::agent_spec(&unit, &a.dir, &a.profile))
    };
    // A unit with scratch space runs on its image with an empty /work on top (FS-563).
    let image = match &scratch {
        Some(_) => crate::containerd::Image { chain_id: d.ctrd.with_work(&image).await?, ..image },
        None => image,
    };
    let (creating, mut rootfs) = create_unit(d, &unit, &image, &spec, labels(d, a, role)).await?;
    a.units.lock().unwrap().push(unit.clone());
    // The unit is registered, so its removal removes its scratch space from here on.
    if let Some(u) = unkept.take() {
        u.keep();
    }
    register_unit(d, a, &unit, role, &image.digest);
    // containerd mounts its scratch space with its rootfs, as root (FS-563).
    if let Some(s) = &scratch {
        crate::scratch::mount_into(&mut rootfs, s);
    }
    if role == "program" {
        // A program's streams are kept apart, through FIFOs of their own, for every attempt (1.16,
        // FS-692): read from once its task exists, and taken by its end.
        let fifos = crate::streams::fifos(d, &unit)?;
        d.ctrd.start_task_fifos(&unit, rootfs, &fifos.stdout, &fifos.stderr).await?;
        crate::streams::hold(&a.id, crate::streams::read(fifos));
    } else {
        let (out, err) = unit_logs(d, &unit).map_err(|e| e.to_string())?;
        d.ctrd.start_task(&unit, rootfs, &out, &err).await?;
    }
    drop(creating);
    d.log(format!("{}: {role} unit {unit} started, isolation {}", a.id, a.profile.isolation()));
    // Its run-time limit runs from now, on the durable clock (FS-339).
    if let Some(limit) = a.given.as_ref().and_then(|g| g.max_run_seconds) {
        spawn_run_limit(d, a, &unit, limit);
    }
    // Its unit's memory is read while it runs, to ask about a unit that stands at its limit (7.13).
    if let Some(mib) = a.given.as_ref().and_then(|g| g.memory_mib) {
        crate::unit_memory::watch(d, a, &unit, mib);
    }

    let (d2, a2) = (d.clone(), a.clone());
    tokio::spawn(async move {
        tokio::select! {
            status = d2.ctrd.wait(&unit, "") => {
                // A unit drome removes as it stops cleanly has not stopped of itself; and a runner
                // that lost touch does not see its unit stop (4.1).
                if !a2.is_done_in_unit() && !d2.stopping.load(Ordering::SeqCst) && !a2.renewals_stopped.load(Ordering::SeqCst) {
                    // The kernel's kills for its memory limit are read before its cgroup goes with
                    // it (FS-340).
                    let events = crate::resources::memory_events(&unit);
                    let oom = if a2.given.as_ref().is_some_and(|g| g.memory_mib.is_some()) { events.map(|(_, kills)| kills) } else { None };
                    // Its output is complete once its task is gone, which closes the task's I/O.
                    let _ = remove_unit(&d2, &unit).await;
                    // A kill while the unit stood under its own limit is the host's, out of
                    // memory: the attempt fails `transient` (7.11, FS-732).
                    if let Some((0, kills)) = events.filter(|(_, kills)| *kills > 0) {
                        d2.log(format!("{}: unit {unit} stopped ({status:?}): the kernel killed {kills} of its processes when the host ran out of memory", a2.id));
                        end(&d2, &a2, host_out_of_memory(&a2, &unit, kills, &status)).await;
                        cleanup(&d2, &a2).await;
                        return;
                    }
                    if let Some(kills) = oom.filter(|k| *k > 0) {
                        d2.log(format!("{}: unit {unit} stopped ({status:?}): the kernel killed {kills} of its processes at its memory limit", a2.id));
                        end(&d2, &a2, over_memory(&a2, &unit, kills, &status)).await;
                        cleanup(&d2, &a2).await;
                        return;
                    }
                    // A program that exits 0 holding a final answer from `drome-output answer`
                    // hands it over now, as if it had sent it last (5.23, FS-687).
                    if let Some(digest) = held_answer_at_exit(&d2, &a2, &unit, &status) {
                        d2.log(format!("{}: unit {unit} exited 0 holding a final answer: {digest} handed over", a2.id));
                        crate::unit_api::hand_over_held(d2.clone(), a2.clone(), digest);
                        return;
                    }
                    // With file:// URIs the shim writes stderr into the stdout file.
                    let out = std::fs::read(d2.state.join("units").join(format!("{unit}.out"))).unwrap_or_default();
                    let out = String::from_utf8_lossy(&out[out.len().saturating_sub(2000)..]).trim().to_string();
                    d2.log(format!("{}: unit {unit} stopped ({status:?}) before its attempt ended; its output: {out:?}", a2.id));
                    end(&d2, &a2, unit_stopped(&d2, &a2, &unit, status)).await;
                }
            }
            _ = a2.end.notified() => {}
        }
        cleanup(&d2, &a2).await;
    });
    Ok(())
}

/// The attempt's sandbox unit, and the socket that serves it (FS-49, FS-375), made the first
/// time a sandbox tool is called.
pub async fn sandbox_unit(d: &Arc<Drome>, a: &Arc<Attempt>, tool: &Resolved) -> Result<String, String> {
    let got = try_sandbox_unit(d, a, tool).await;
    // One a clean stop cut off is no failure of the tool's call: nothing is answered, and drome
    // exits meanwhile (issue #134).
    if got.is_err() && d.made.is_stopping() {
        std::future::pending::<()>().await;
    }
    got
}

async fn try_sandbox_unit(d: &Arc<Drome>, a: &Arc<Attempt>, tool: &Resolved) -> Result<String, String> {
    let mut slot = a.sandbox.lock().await;
    if let Some(id) = slot.as_ref() {
        return Ok(id.clone());
    }
    // A VM sandbox runs drome's own image, drome-vm (1.15); any other, the image it names.
    let vm = crate::vm::unit_of(d, &tool.spec);
    let image_name = match &vm {
        Some(_) => crate::vm::image(),
        None => tool.spec["sandbox"]["image"].as_str().ok_or("the tool names no image")?.to_string(),
    };
    let image = d.ctrd.unpacked(&image_name).await?;
    let listener = socket_dir(&a.sandbox_dir, &a.sandbox_token)?;
    // Where drome-input's mount stands, in the read-only attempt mount (1.13).
    std::fs::create_dir_all(a.sandbox_dir.join("bin")).map_err(|e| format!("{}: {e}", a.sandbox_dir.display()))?;
    serve_socket(d, a, listener, "sandbox", &a.sandbox_token);
    let id = format!("{}-s{:04x}", a.id, rand::random::<u16>());
    let spec = crate::units::sandbox_spec(&id, &d.loop_path, &a.sandbox_dir, &a.profile, vm.as_ref());
    let (creating, rootfs) = create_unit(d, &id, &image, &spec, labels(d, a, "sandbox")).await?;
    a.units.lock().unwrap().push(id.clone());
    register_unit(d, a, &id, "sandbox", &image.digest);
    let (out, err) = unit_logs(d, &id).map_err(|e| e.to_string())?;
    d.ctrd.start_task(&id, rootfs, &out, &err).await?;
    drop(creating);
    // An amending agent finds its last named outputs at their files before its first call (2.7,
    // FS-681).
    if let Err(e) = crate::outputs::place_last(d, a, &id).await {
        d.log(format!("{}: its last outputs could not be put back in {id}: {e}", a.id));
    }
    *slot = Some(id.clone());
    Ok(id)
}

/// The labels of a unit: `drome.job`, `drome.node`, `drome.attempt` and `drome.role`, as
/// ARCHITECTURE.md names them, and the drome that started it.
pub fn labels(d: &Drome, a: &Attempt, role: &str) -> HashMap<String, String> {
    HashMap::from([
        ("drome.job".into(), a.job.clone()),
        ("drome.node".into(), a.node.clone()),
        ("drome.attempt".into(), a.id.clone()),
        ("drome.role".into(), role.into()),
        (crate::containerd::INSTANCE.into(), d.instance.clone()),
        (crate::containerd::RUN.into(), crate::containerd::run().into()),
    ])
}

/// Files a unit's stdout and stderr are appended to, made by drome so they stay drome's.
pub fn unit_logs(d: &Drome, unit: &str) -> std::io::Result<(PathBuf, PathBuf)> {
    let dir = d.state.join("units");
    std::fs::create_dir_all(&dir)?;
    let out = dir.join(format!("{unit}.out"));
    let err = dir.join(format!("{unit}.err"));
    for p in [&out, &err] {
        std::fs::OpenOptions::new().create(true).append(true).open(p)?;
    }
    Ok((out, err))
}

/// The final answer a program's unit holds from `drome-output answer` as its process exits 0 of
/// itself, killed by nothing (5.23, FS-687): handed over then. Any other exit fails or stalls as
/// `unit_stopped` says, whatever it holds.
fn held_answer_at_exit(d: &Drome, a: &Attempt, unit: &str, status: &Result<u32, String>) -> Option<String> {
    if !matches!(status, Ok(0)) || !a.is_program() || a.resolves.is_some() || d.killed.lock().unwrap().contains(unit) {
        return None;
    }
    crate::outputs::held_answer(d, &a.job, &a.id).unwrap_or_else(|e| {
        d.log(format!("{}: its held final answer could not be read: {e}", a.id));
        None
    })
}

/// How an attempt ends whose unit stopped before it did. Killed or lost from outside — through
/// the API, by a signal, or gone from containerd — it stalled (FS-119). Its process having
/// exited of itself, it failed: nothing structural or typed says why, so the classifier classes
/// it (FS-94), and the unit's exit is the record that shows it (FS-91).
fn unit_stopped(d: &Drome, a: &Attempt, unit: &str, status: Result<u32, String>) -> Ending {
    let killed = d.killed.lock().unwrap().contains(unit);
    match status {
        Ok(code) if !killed && code < 128 => {
            let event = UnitEvent {
                attempt: a.id.clone(),
                unit: unit.into(),
                event: "exited".into(),
                status: Some(code),
                reason: format!("its process exited with status {code} before the attempt handed over an output or ended"),
            };
            Ending {
                before: vec![event.record()],
                // Its reason quotes the end of its standard error (1.16, FS-693).
                quote_stderr: true,
                ..Ending::fail(
                    CLASSIFIER_CLASS,
                    "classifier",
                    &format!("the attempt's unit exited with status {code} without handing over an output"),
                    vec![Ev::Before(0)],
                )
            }
        }
        _ => Ending::stalled(),
    }
}

/// Stops the attempt once it has run `limit` seconds on the durable clock from its unit's start,
/// if it is still running then (FS-339): it fails `budget`, reason `run-time`, with the unit's
/// stop as the fact, its unit is killed and removed as it ends, and its checkpoint is kept
/// (FS-113). Its node blocks, as a budget failure's does.
fn spawn_run_limit(d: &Arc<Drome>, a: &Arc<Attempt>, unit: &str, limit: u64) {
    let (d, a, unit) = (d.clone(), a.clone(), unit.to_string());
    let due = crate::db::clock() + std::time::Duration::from_secs(limit);
    tokio::spawn(async move {
        // The host's load over its run, sampled once a second (FS-561).
        let units = |d: &Drome| d.units.lock().unwrap().iter().map(|u| u.unit.clone()).collect::<Vec<_>>();
        let mut load = crate::hostload::Sampler::start(&units(&d));
        loop {
            if a.is_done_in_unit() || a.renewals_stopped.load(Ordering::SeqCst) {
                return;
            }
            if crate::db::clock() >= due {
                break;
            }
            if load.due() {
                load.sample(&units(&d));
            }
            tokio::time::sleep(std::time::Duration::from_millis(100)).await;
        }
        load.sample(&units(&d));
        let host_load = load.summary();
        // The unit's memory, when it declares any: whether it stood at its limit (7.13, FS-741).
        let memory = a.given.as_ref().and_then(|g| g.memory_mib).map(|mib| crate::unit_memory::at_stop(&a.id, &unit, mib));
        let busy = host_load.as_ref().and_then(|l| Some((l["busy"].as_f64()?, l["cpus"].as_u64()?)));
        let mut beside = busy.map(|(b, n)| format!("; the host's {n} CPUs were {:.0}% busy meanwhile", b * 100.0)).unwrap_or_default();
        if let Some(m) = &memory {
            beside.push_str(&format!("; {}", crate::unit_memory::said(m)));
        }
        d.log(format!("{}: still running {limit} s after unit {unit} started: stopped at its run-time limit{beside}", a.id));
        let event = UnitEvent {
            attempt: a.id.clone(),
            unit: unit.clone(),
            event: "stopped".into(),
            status: None,
            reason: format!("run-time: the attempt was still running at its run-time limit of {limit} s"),
        };
        let ending = Ending {
            before: vec![event.record()],
            host_load,
            memory,
            ..Ending::fail("budget", "structural", &format!("run-time: the attempt ran past its limit of {limit} s{beside}"), vec![Ev::Before(0)])
        };
        end(&d, &a, ending).await;
    });
}

/// How an attempt ends whose unit the kernel stopped at its memory limit (FS-340): `budget`,
/// reason `memory`, with the unit's stop as the fact.
fn over_memory(a: &Attempt, unit: &str, kills: u64, status: &Result<u32, String>) -> Ending {
    let limit = a.given.as_ref().and_then(|g| g.memory_mib).unwrap_or_default();
    let event = UnitEvent {
        attempt: a.id.clone(),
        unit: unit.into(),
        event: "oom-killed".into(),
        status: status.as_ref().ok().copied(),
        reason: format!("memory: the kernel killed {kills} of its processes at its limit of {limit} MiB"),
    };
    Ending {
        before: vec![event.record()],
        ..Ending::fail("budget", "structural", &format!("memory: the attempt went past its limit of {limit} MiB"), vec![Ev::Before(0)])
    }
}

/// How an attempt ends whose unit lost a process to the kernel while it stood under its own
/// memory limit, the host out of memory (FS-732): `transient`, reason `host-memory`, with the
/// unit's stop as the fact. The host failed, not the attempt.
fn host_out_of_memory(a: &Attempt, unit: &str, kills: u64, status: &Result<u32, String>) -> Ending {
    let event = UnitEvent {
        attempt: a.id.clone(),
        unit: unit.into(),
        event: "oom-killed".into(),
        status: status.as_ref().ok().copied(),
        reason: format!("host-memory: the kernel killed {kills} of its processes when the host ran out of memory"),
    };
    Ending {
        before: vec![event.record()],
        ..Ending::fail("transient", "structural", HOST_MEMORY, vec![Ev::Before(0)])
    }
}

/// The reason of an attempt the kernel killed when the host ran out of memory (FS-732).
pub const HOST_MEMORY: &str = "host-memory: the kernel killed a process of the attempt when the host ran out of memory";

/// The class drome's classifier gives an attempt that failed with no structural fact and no
/// typed reason: in v0 it is a rule (FS-94).
pub const CLASSIFIER_CLASS: &str = "capability";

/// Removes an ended attempt's units, sockets and directories. Its tokens stay known, as ended.
/// How long an attempt that has handed over its output waits for its units to be removed before
/// its grant is given back (7.16).
const GIVE_BACK_WAIT: std::time::Duration = std::time::Duration::from_secs(60);

/// Gives back what an attempt declaring resources was given, once every unit of it has been
/// removed, as `hand_over` has its units removed: its output's Checks are then placed as if it
/// held nothing (7.16, FS-761). Before this area the grant stayed on the attempt's claim, which
/// is released only when its attempt ends, after its contract is decided: a Check that needed
/// what its own node held waited for it, and ended `error` after its wait (issue #314).
pub async fn give_back(d: &Arc<Drome>, a: &Arc<Attempt>) {
    if a.given.is_none() {
        return;
    }
    let Some((_, generation)) = a.claim.lock().unwrap().clone() else { return };
    let since = std::time::Instant::now();
    while !a.units.lock().unwrap().is_empty() {
        if since.elapsed() > GIVE_BACK_WAIT {
            d.log(format!("{}: its units are not removed after {} s; it keeps what it was given while its output is checked", a.id, GIVE_BACK_WAIT.as_secs()));
            return;
        }
        tokio::time::sleep(std::time::Duration::from_millis(50)).await;
    }
    match d.db.give_back(&a.job, &a.id, generation) {
        Ok(true) => d.log(format!("{}: its unit has ended; what it was given is free", a.id)),
        Ok(false) => {}
        Err(e) => d.log(format!("{}: what it was given could not be given back: {e}", a.id)),
    }
}

pub(crate) async fn cleanup(d: &Arc<Drome>, a: &Arc<Attempt>) {
    // The seam "Removals": a clean-up may be delayed (a test build only).
    d.seams.cleaning_up().await;
    // Each unit stays listed until it is removed, so that a stop of drome meanwhile removes it too.
    let units: Vec<String> = a.units.lock().unwrap().clone();
    for u in &units {
        if let Err(e) = remove_unit(d, u).await {
            d.log(format!("{}: unit {u} could not be removed: {e}", a.id));
        }
    }
    a.units.lock().unwrap().retain(|u| !units.contains(u));
    // Nothing removes them again after this: the register need not remember them removed.
    d.made.forget(&units);
    for s in a.servers.lock().unwrap().drain(..) {
        s.abort();
    }
    d.attempts.lock().unwrap().remove(&a.id);
    let _ = std::fs::remove_dir_all(&a.dir);
    let _ = std::fs::remove_dir_all(&a.sandbox_dir);
}

//// A record a failure's class rests on (FS-91): one already in the log, by its seq, or one of
/// the records appended with the attempt's end, by its place among them.
#[derive(Clone, Debug, PartialEq)]
pub enum Ev {
    Seq(i64),
    Before(usize),
}

/// How an attempt ends: its outcome, and what its node becomes.
pub struct Ending {
    pub outcome: &'static str,
    /// For a failure: its class and the class's source, `structural`, `task` or `classifier`
    /// (FS-90, FS-91).
    pub class: Option<(&'static str, &'static str)>,
    /// The node's new state, or None to leave it as it is. A failure's is decided by recovery.
    pub node_state: Option<&'static str>,
    pub node_outcome: Option<&'static str>,
    pub reason: String,
    /// Digests the attempt's end references as evidence (FS-84).
    pub evidence: Vec<String>,
    /// The records that show a failure's fact (FS-91).
    pub records: Vec<Ev>,
    /// For a lapse whose runner lost touch: its unit is left running, since that runner does not
    /// notice (ARCHITECTURE.md, "The fence").
    pub keep_unit: bool,
    /// Classes a stricter one overruled (FS-95).
    pub overruled: Vec<Value>,
    /// Records appended before the attempt's end, in the same transaction.
    pub before: Vec<Record>,
    /// What the question a failure blocks its node on names, if it names anything: a complaint's
    /// input and its producer (FS-107).
    pub names: Option<Names>,
    /// The options that question offers, where the task gave any (FS-209).
    pub options: Vec<String>,
    /// For an attempt a request ended: the question it raised, which its `attempt-ended` names
    /// (4.8, FS-518).
    pub request: Option<String>,
    /// For an attempt stopped at its run-time limit: the host's CPU use over its run, which the
    /// record ending it gives as `hostLoad` (FS-561).
    pub host_load: Option<Value>,
    /// For an attempt stopped at its run-time limit that declares `memoryMiB`: its unit's memory,
    /// `{"limitMiB", "peakMiB", "atLimit"}`, which the record ending it gives as `memory` (7.13,
    /// FS-741).
    pub memory: Option<Value>,
    /// For a program's unit that exited without handing over an output: its reason quotes the end
    /// of its standard error (1.16, FS-693).
    pub quote_stderr: bool,
    /// A program's kept streams, `{"stdout", "stderr"}`, which the record ending it names (FS-692).
    pub streams: Option<Value>,
}

impl Ending {
    fn plain(outcome: &'static str, node_state: Option<&'static str>, node_outcome: Option<&'static str>, reason: String, before: Vec<Record>) -> Ending {
        Ending {
            outcome,
            class: None,
            node_state,
            node_outcome,
            reason,
            evidence: vec![],
            records: vec![],
            overruled: vec![],
            before,
            names: None,
            options: vec![],
            keep_unit: false,
            request: None,
            host_load: None,
            memory: None,
            quote_stderr: false,
            streams: None,
        }
    }
    pub fn success(before: Vec<Record>) -> Ending {
        Ending::plain("success", Some("success"), Some("success"), "published".into(), before)
    }
    pub fn cancelled() -> Ending {
        Ending::plain("cancelled", Some("cancelled"), Some("cancelled"), "the job was cancelled".into(), vec![])
    }
    /// The attempt is cancelled, and its node left as it is: a branch cancelled once a firstPass
    /// fuse has emitted (FS-188).
    pub fn cancelled_only(reason: String) -> Ending {
        Ending::plain("cancelled", None, None, reason, vec![])
    }
    /// Stopped because an input it read was superseded: its node is stale, and handled as its
    /// policy says (2.3).
    pub fn stale() -> Ending {
        Ending::plain("cancelled", None, None, "an input it read was superseded".into(), vec![])
    }
    /// A failure, with its class, the class's source, and the records that show it. What
    /// follows it is recovery's to decide.
    pub fn fail(class: &'static str, source: &'static str, reason: &str, records: Vec<Ev>) -> Ending {
        Ending {
            outcome: "failed",
            class: Some((class, source)),
            node_state: None,
            node_outcome: None,
            reason: reason.into(),
            evidence: vec![],
            records,
            overruled: vec![],
            before: vec![],
            names: None,
            options: vec![],
            keep_unit: false,
            request: None,
            host_load: None,
            memory: None,
            quote_stderr: false,
            streams: None,
        }
    }
    /// An act denied: anything but an allow (FS-36 to FS-38); its class is `policy` (FS-92).
    pub fn denied(reason: String, before: Vec<Record>, records: Vec<Ev>) -> Ending {
        Ending { before, ..Ending::fail("policy", "structural", &reason, records) }
    }
    /// Ended so the node can wait for an answer, without failing (FS-35, FS-44).
    pub fn blocked(reason: String, before: Vec<Record>) -> Ending {
        Ending::plain("blocked", Some("blocked"), None, reason, before)
    }
    /// Ended by a request, `question`, raised in `before`: blocked, with no failure class (4.8,
    /// FS-518, FS-519).
    pub fn requested(reason: String, question: String, before: Vec<Record>) -> Ending {
        Ending { request: Some(question), ..Ending::blocked(reason, before) }
    }
    /// The unit stopped while drome runs (FS-119). A stall is not a failure; what follows is
    /// decided with it (FS-120 to FS-123).
    pub fn stalled() -> Ending {
        Ending::plain("stalled", None, None, "the attempt's unit stopped before it ended".into(), vec![])
    }
    /// Its claim's lease lapsed (FS-207): stalled, as FS-119 says, with the `lease` record of the
    /// lapse, `lapse`, appended first in the same append.
    pub fn lapsed(lapse: Record, keep_unit: bool) -> Ending {
        let reason = "the lease of its claim lapsed: its runner did not renew it in time".to_string();
        Ending { keep_unit, ..Ending::plain("stalled", None, None, reason, vec![lapse]) }
    }
}

/// The records that end an attempt that did not fail.
pub fn ending_records(a: &Attempt, ending: &Ending) -> Vec<Record> {
    let mut ended = AttemptEnded { attempt: a.id.clone(), outcome: ending.outcome.into(), evidence: ending.evidence.clone(), streams: ending.streams.clone(), ..Default::default() }.record();
    // An attempt a request ended names it (4.8): `{"outcome": "blocked", "request": <question>}`.
    if let Some(q) = &ending.request {
        ended.body["request"] = serde_json::json!(q);
    }
    let mut recs = vec![ended];
    if let Some(state) = ending.node_state {
        recs.push(NodeState::new(&a.node, state, ending.node_outcome).record());
    }
    recs
}

/// The node's attempts, in order, as its log records them: what recovery decides from.
pub fn history(d: &Drome, job: &str, node: &str) -> Result<Vec<Past>, String> {
    let started = d.db.records_where(job, AttemptStarted::KIND, "node", node).map_err(|e| e.to_string())?;
    let ended = d.db.bodies(job, AttemptEnded::KIND).map_err(|e| e.to_string())?;
    Ok(started
        .into_iter()
        .filter_map(|(_, _, b)| serde_json::from_value::<AttemptStarted>(b).ok())
        // A resolver's attempt is not one of the node's (4.2), nor a comparison's (7.2).
        .filter(AttemptStarted::is_of_node)
        .map(|s| {
            let last = ended.iter().rev().find(|e| e["attempt"] == s.attempt.as_str());
            Past {
                model: s.model.clone(),
                kind: s.recovery.as_ref().map(|r| r.kind.clone()),
                outcome: last.and_then(|e| e["outcome"].as_str().map(str::to_string)),
                class: last.and_then(|e| e["class"].as_str().map(str::to_string)),
                attempt: s.attempt,
            }
        })
        .collect())
}

/// The question a complaint about an input with no producer in the job asks: `<attempt>-upstream`
/// (7.4, FS-559).
pub fn unproduced_question(attempt: &str) -> String {
    format!("{attempt}-upstream")
}

/// A question that blocks a node after its attempt failed with the class `raised_by`, or
/// stalled.
pub fn block_question(a: &Attempt, to: &str, raised_by: &str, why: &str) -> Question {
    let what = if raised_by == "stalled" { "stalled".to_string() } else { format!("failed with the class {raised_by}") };
    Question {
        question: format!("{}-q", a.id),
        node: a.node.clone(),
        addressed_to: to.into(),
        raised_by: raised_by.into(),
        needed: format!("how {} goes on after its attempt {} {what}", a.node, a.id),
        why: why.into(),
        options: vec![],
        waiting: vec![a.node.clone()],
        route: vec![to.into()],
        deadline: None,
        on_expiry: None,
        default: None,
        names: None,
        attempt: Some(a.id.clone()),
        from: None,
        labels: None,
        text: None,
    }
}

/// The options of the question drome raises itself after a failed or stalled attempt (4.11,
/// FS-752): any other answer starts an attempt as `retry` does; `fail` fails the node (FS-753).
pub const RETRY_OR_FAIL: [&str; 2] = ["retry", "fail"];

fn retry_or_fail(mut q: Question) -> Question {
    q.options = RETRY_OR_FAIL.iter().map(|o| o.to_string()).collect();
    q
}

/// Whether `question`, of `attempt`, is the one drome raised itself after that attempt failed or
/// stalled, `<attempt>-q`, offering `retry` and `fail`, and not one whose options a task gave
/// ending itself (4.11): the answer `fail` fails its node, and a newer attempt of the node closes
/// it. With the attempt's end, which gives its class and its reason.
/// Whether the question after a failure is one the task asks a person, keeping the task's
/// options: an `underspecified` end, or any end of its own that gave options (FS-209). Any
/// other failure, or a stall, gets drome's own question, `retry` or `fail` (4.11, FS-752).
pub fn asks_a_person(source: &str, class: &str, options: &[String]) -> bool {
    source == "task" && (class == "underspecified" || (class != "budget" && !options.is_empty()))
}

pub fn own_question(d: &Drome, job: &str, attempt: &str, question: &str) -> Result<Option<Value>, String> {
    if question != format!("{attempt}-q") {
        return Ok(None);
    }
    let asked = d.db.records_where(job, Question::KIND, "question", question).map_err(|e| e.to_string())?;
    let offers = asked.last().is_some_and(|(_, _, b)| b["options"] == serde_json::json!(RETRY_OR_FAIL));
    if !offers {
        return Ok(None);
    }
    let ended = d.db.records_where(job, AttemptEnded::KIND, "attempt", attempt).map_err(|e| e.to_string())?;
    Ok(ended.into_iter().last().map(|(_, _, b)| b).filter(|b| match b["outcome"].as_str() {
        Some("stalled") => true,
        Some("failed") => !(b["class"] == "upstream" || (b["classSource"] == "task" && b["class"] == "underspecified")),
        _ => false,
    }))
}

/// The records closing every open question drome raised for an earlier attempt of `node`, now
/// that `started` have started, each naming the one that started in its place, else the first
/// (4.11, FS-755). A question a task raised, and an approval, are not closed so.
fn closings(d: &Drome, job: &str, node: &str, started: &[(String, Option<String>)]) -> Result<Vec<Record>, String> {
    let Some((first, _)) = started.first() else { return Ok(vec![]) };
    let mut out = Vec::new();
    for q in d.db.questions(job, node).map_err(|e| e.to_string())? {
        let Some(earlier) = q.attempt.as_deref().filter(|_| q.open) else { continue };
        if started.iter().any(|(id, _)| id == earlier) || own_question(d, job, earlier, &q.question)?.is_none() {
            continue;
        }
        let by = started.iter().find(|(_, r)| r.as_deref() == Some(earlier)).map(|(id, _)| id).unwrap_or(first);
        d.log(format!("{job}/{node}: {} is closed: {by} has started", q.question));
        out.push(crate::records::Closed { question: q.question.clone(), reason: SUPERSEDED.into(), reapplied: None, by: Some(by.clone()) }.record());
    }
    Ok(out)
}

/// The `reason` of the `closed` record of a question a newer attempt of its node closed (4.11).
pub const SUPERSEDED: &str = "superseded";

/// What follows the end of an attempt, once it is recorded.
enum Then {
    Nothing,
    Start(Start, std::time::Duration),
    /// A complaint the producer may repair: its node waits (2.4).
    Complaint(crate::complaint::Follow),
}

/// Ends an attempt once: records it, refuses its tokens from now on (FS-55), and lets its units
/// be removed (FS-46). A failure is recorded with its class and evidence, and what follows it is
/// decided and recorded in the same append (1.5); a stall likewise (FS-119 to FS-123). Returns
/// the reason, for the loop's `ended` answer.
pub async fn end(d: &Arc<Drome>, a: &Arc<Attempt>, ending: Ending) -> String {
    // A resolver is never retried or recovered: an end that is not its answer declines the
    // question it was started for (4.2).
    if let Some(q) = &a.resolves {
        if a.is_ended() {
            return ending.reason;
        }
        return crate::questions::resolver_ended(d, a, q, ending).await;
    }
    // Nor is a comparison's: it ends alone (7.2).
    if a.role.is_some() {
        if a.is_ended() {
            return ending.reason;
        }
        return crate::registrations::ended_comparison(d, a, ending).await;
    }
    if a.ended.swap(true, Ordering::SeqCst) {
        return ending.reason;
    }
    // An attempt of a job abandoned or failed that ends any way but its own success was stopped
    // with the job, whatever it met first as its unit went (FS-264, FS-265).
    let mut ending = if matches!(ending.outcome, "failed" | "stalled") && job_stopped(d, &a.job) {
        Ending::cancelled_only("the job was stopped, and this attempt with it".into())
    } else {
        ending
    };
    // A program's streams, kept to their end and stored before the record ending it, which names
    // them; a failure of its unit quotes standard error (1.16, FS-692, FS-693). Its unit is
    // removed for that, and an end its own call to drome made — a refusal at a fence, a hand-over —
    // would be cut off with the call's connection: the rest of the end runs on a task of its own.
    if !ending.keep_unit && crate::streams::held(&a.id) {
        let (d2, a2) = (d.clone(), a.clone());
        // Ended in memory, its end not yet in the log: what reads the log for what is still to
        // end (a cancellation) waits for it (`ends_recorded`).
        let pending = Pending::of(&a.job);
        let done = tokio::spawn(async move {
            let _pending = pending;
            if let Some((recs, named, stderr)) = crate::streams::settle(&d2, &a2).await {
                if let Err(e) = d2.db.append(&a2.job, "", &recs) {
                    d2.log(format!("{}: its streams could not be recorded: {e}", a2.id));
                } else {
                    ending.streams = Some(named);
                }
                if ending.quote_stderr {
                    ending.reason = crate::streams::with_quote(&ending.reason, &stderr);
                }
            }
            record_end(&d2, &a2, ending)
        });
        return done.await.unwrap_or_else(|e| format!("its end could not be recorded: {e}"));
    }
    record_end(d, a, ending)
}

/// Per job, the attempts ended in memory whose end is still being recorded (their streams
/// settling).
static PENDING_ENDS: Mutex<BTreeMap<String, usize>> = Mutex::new(BTreeMap::new());

/// One end of `job` being recorded, until dropped.
struct Pending(String);

impl Pending {
    fn of(job: &str) -> Pending {
        *PENDING_ENDS.lock().unwrap().entry(job.to_string()).or_default() += 1;
        Pending(job.to_string())
    }
}

impl Drop for Pending {
    fn drop(&mut self) {
        let mut m = PENDING_ENDS.lock().unwrap();
        if let Some(n) = m.get_mut(&self.0) {
            *n -= 1;
            if *n == 0 {
                m.remove(&self.0);
            }
        }
    }
}

/// Waits until every end of `job` decided so far is in the log, or `ENDS_WAIT` has passed: an
/// attempt ended in memory is no longer among the running, and its own records are still to come.
pub async fn ends_recorded(job: &str) {
    const ENDS_WAIT: std::time::Duration = std::time::Duration::from_secs(10);
    let until = tokio::time::Instant::now() + ENDS_WAIT;
    while PENDING_ENDS.lock().unwrap().contains_key(job) && tokio::time::Instant::now() < until {
        tokio::time::sleep(std::time::Duration::from_millis(10)).await;
    }
}

/// Records an attempt's end once it is decided, and what follows it.
fn record_end(d: &Arc<Drome>, a: &Arc<Attempt>, ending: Ending) -> String {
    let fanned = crate::fanout::width(&a.decl) > 1;
    let then = match ending.outcome {
        "failed" | "stalled" if fanned => record_branch_end(d, a, &ending),
        "success" if fanned => record_candidate(d, a, &ending),
        "failed" => record_failure(d, a, &ending),
        "stalled" => record_stall(d, a, &ending),
        _ => {
            let mut recs = ending.before.clone();
            let mut tail = ending_records(a, &ending);
            // An owner's outcome waits until every node created below it has ended (FS-239).
            if ending.node_state == Some("success") && crate::growth::waits_for_below(d, &a.job, &a.node).unwrap_or(false) {
                tail.retain(|r| r.kind != NodeState::KIND);
            }
            recs.extend(tail);
            d.db.append_with(&a.job, "", |_, first| Ok(crate::staleness::link(recs, first))).map(|_| Then::Nothing).map_err(|e| e.to_string())
        }
    };
    let then = then.unwrap_or_else(|e| {
        d.log(format!("{}: its end ({}) could not be recorded: {e}", a.id, ending.outcome));
        Then::Nothing
    });
    for t in d.tokens.lock().unwrap().values_mut().filter(|t| t.attempt == a.id) {
        t.ended = true;
    }
    if !ending.keep_unit {
        a.end.notify_one();
    }
    // What it held is free: an attempt waiting for it may be claimed (FS-337).
    crate::claims::wake(d);
    match then {
        Then::Start(start, delay) => start_later(d, &a.job, &a.node, start, delay),
        Then::Complaint(follow) => crate::complaint::spawn_follow(d, &a.job, follow),
        Then::Nothing => {}
    }
    // A stale node may have waited for this one to settle (2.3); a node that complained about
    // this one's output, for what it published (2.4).
    crate::staleness::spawn_settle(d, &a.job);
    crate::complaint::spawn_resolve(d, &a.job, &a.node);
    // An owner may have waited for this node, or this one for the nodes below it (FS-239).
    crate::growth::spawn_finish(d, &a.job);
    ending.reason
}

/// Whether the job was abandoned or failed (5.4).
pub fn job_stopped(d: &Drome, job: &str) -> bool {
    d.db.job(job).ok().flatten().is_some_and(|j| matches!(j.outcome.as_deref(), Some("abandoned" | "failed")))
}

/// Ends an attempt once with the records `build` makes, given the seq the first of them will get:
/// for an ending recovery does not decide, such as a fuse's rejection (FS-370). Returns false if
/// the attempt had ended already, and nothing was recorded.
pub async fn end_with(d: &Arc<Drome>, a: &Arc<Attempt>, build: impl FnOnce(i64) -> Vec<Record>) -> Result<bool, String> {
    if a.ended.swap(true, Ordering::SeqCst) {
        return Ok(false);
    }
    let appended = d.db.append_with(&a.job, "", |_, first| Ok(build(first))).map_err(|e| e.to_string());
    for t in d.tokens.lock().unwrap().values_mut().filter(|t| t.attempt == a.id) {
        t.ended = true;
    }
    a.end.notify_one();
    crate::claims::wake(d);
    appended?;
    Ok(true)
}

/// Records a candidate of a fanned-out node: its publication and its attempt's end, and, if every
/// other branch has ended, the node's outcome, in one append (FS-175). The node's fuse is then
/// started, if it is ready (FS-177).
fn record_candidate(d: &Arc<Drome>, a: &Arc<Attempt>, ending: &Ending) -> Result<Then, String> {
    let artifact = ending.before.iter().find(|r| r.kind == Publication::KIND).and_then(|r| r.body["artifact"].as_str().map(str::to_string));
    let mut recs = ending.before.clone();
    recs.push(AttemptEnded { attempt: a.id.clone(), outcome: "success".into(), evidence: ending.evidence.clone(), streams: ending.streams.clone(), ..Default::default() }.record());
    let width = crate::fanout::width(&a.decl);
    let mut done = None;
    d.db
        .append_with(&a.job, "", |tx, first| {
            let mut recs = crate::staleness::link(recs, first);
            let closing = crate::fanout::completed(tx, &a.job, &a.node, width, &a.limits, (&a.id, "success", None, artifact.as_deref()))?;
            done = closing.as_ref().map(|r| r.body["state"] == "success");
            recs.extend(closing);
            Ok(recs)
        })
        .map_err(|e| e.to_string())?;
    if done == Some(true) {
        spawn_consumers(d, &a.job, &a.node);
    }
    // A firstPass fuse starts with the first candidate, and a fuse waiting for a round goes on
    // (3.2).
    crate::cascade::spawn_follow(d, &a.job, &a.node);
    Ok(Then::Nothing)
}

/// Records the failure or the stall of an attempt of a fanned-out node, and what follows in its
/// branch alone: a `transient` retry while the branch has one, and otherwise nothing — no
/// escalation, no question, no producer re-derived — and the branch has ended (FS-384, FS-383).
/// If it was the last branch running, the node's outcome is in the same append (FS-178).
fn record_branch_end(d: &Arc<Drome>, a: &Arc<Attempt>, ending: &Ending) -> Result<Then, String> {
    let stalled = ending.outcome == "stalled";
    let (class, source) = if stalled { ("transient", "structural") } else { ending.class.unwrap_or((CLASSIFIER_CLASS, "classifier")) };
    let class_of_end = (!stalled).then_some(class);
    let mut seen = d.db.read(|c| crate::fanout::Seen::read(c, &a.job, &a.node)).map_err(|e| e.to_string())?;
    seen.end(&a.id, ending.outcome, class_of_end, None);
    let next = crate::fanout::next_in_branch(&a.limits, &seen.history(a.branch), class);
    let width = crate::fanout::width(&a.decl);
    let mut done = None;
    d.db
        .append_with(&a.job, "", |tx, first| {
            let mut recs = ending.before.clone();
            if stalled {
                for (call, _, class) in crate::db::open_calls(tx, &a.job, &a.id)? {
                    let closing = match class.as_deref() {
                        Some("acts") => Closing::of(
                            &call,
                            "unknown",
                            "the attempt's unit stopped between the act's intent and its settlement: whether it happened is not known",
                        ),
                        _ => Closing::of(&call, "interrupted", "the attempt's unit stopped before the call settled"),
                    };
                    recs.push(closing.record());
                }
                recs.push(AttemptEnded { attempt: a.id.clone(), outcome: "stalled".into(), reason: Some(ending.reason.clone()), streams: ending.streams.clone(), ..Default::default() }.record());
            } else {
                let records = ending
                    .records
                    .iter()
                    .map(|e| match e {
                        Ev::Seq(s) => *s,
                        Ev::Before(i) => first + *i as i64,
                    })
                    .collect();
                let ended = AttemptEnded {
                    attempt: a.id.clone(),
                    outcome: "failed".into(),
                    class: Some(class.into()),
                    class_source: Some(source.into()),
                    evidence: ending.evidence.clone(),
                    evidence_records: records,
                    reason: Some(ending.reason.clone()),
                    overruled: ending.overruled.clone(),
                    text: None,
                    streams: ending.streams.clone(),
                };
                let mut ended = ended.record();
                if let Some(load) = &ending.host_load {
                    ended.body["hostLoad"] = load.clone();
                }
                if let Some(memory) = &ending.memory {
                    ended.body["memory"] = memory.clone();
                }
                recs.push(ended);
            }
            if next.is_none() {
                let closing = crate::fanout::completed(tx, &a.job, &a.node, width, &a.limits, (&a.id, ending.outcome, class_of_end, None))?;
                done = closing.as_ref().map(|r| r.body["state"] == "success");
                recs.extend(closing);
            }
            Ok(recs)
        })
        .map_err(|e| e.to_string())?;
    d.log(format!("{}: {} in branch {} of {}, class {class}; then {next:?}", a.id, ending.outcome, a.branch, a.node));
    if done == Some(true) {
        spawn_consumers(d, &a.job, &a.node);
    }
    if done.is_some() {
        crate::cascade::spawn_follow(d, &a.job, &a.node);
    }
    Ok(match next {
        Some(Next::Retry { model, k, delay }) => {
            let kind = if stalled { "stall" } else { recovery::retry_kind(class) };
            Then::Start(Start { model, k: Some(k), ..Start::after(&a.id, kind) }, delay)
        }
        _ => Then::Nothing,
    })
}

/// Records a failed attempt with its class, its source and its evidence, and what follows:
/// nothing more of the node, a question, or — once recorded — a new attempt.
fn record_failure(d: &Arc<Drome>, a: &Arc<Attempt>, ending: &Ending) -> Result<Then, String> {
    let (class, source) = ending.class.unwrap_or((CLASSIFIER_CLASS, "classifier"));
    let mut past = history(d, &a.job, &a.node)?;
    if let Some(p) = past.iter_mut().find(|p| p.attempt == a.id) {
        p.outcome = Some("failed".into());
        p.class = Some(class.into());
    }
    // A complaint about an item of a Dataset, or a Model's weights, has no producer to re-derive:
    // no attempt starts, and a person is asked (FS-559).
    let unproduced = (class == "upstream").then_some(ending.names.as_ref()).flatten().filter(|n| n.dataset.is_some() || n.model.is_some());
    // An approval the owner withdrew is the owner's to give again: no attempt starts, and a
    // person is asked (5.30, FS-855).
    let withdrawn = crate::held::is_withdrawal(&ending.reason);
    let next = if unproduced.is_some() || withdrawn { Next::Block { to: "person" } } else { recovery::decide(&a.limits, &past, class) };
    // A complaint its producer may repair: the node stays `running`, with no attempt, until the
    // replacement or the question ends the wait (FS-150).
    let follow = match next {
        Next::Block { .. } => crate::complaint::follow(d, a, class, ending.names.as_ref())?,
        _ => None,
    };
    let mut then = Then::Nothing;
    let mut after: Vec<Record> = Vec::new();
    match &next {
        Next::Block { .. } if follow.is_some() => then = Then::Complaint(follow.expect("checked")),
        Next::Retry { model, k, delay } => {
            then = Then::Start(Start { model: model.clone(), k: Some(*k), ..Start::after(&a.id, recovery::retry_kind(class)) }, *delay);
        }
        Next::Escalate { model, k } => {
            let skipped = a.limits.skipped(Some(model.as_str()));
            then = Then::Start(Start { model: Some(model.clone()), k: Some(*k), skipped, ..Start::after(&a.id, "escalation") }, Default::default());
        }
        Next::Block { to } => {
            let to = recovery::addressee(to, crate::complaint::blocks(d, &a.job, &a.node)?, &a.limits);
            let mut blocked = NodeState::new(&a.node, "blocked", None);
            // A pool run out lists what placement passed over, so a person sees why (6.4).
            if class == "capability" {
                blocked.skipped = a.limits.skipped(None);
            }
            after.push(blocked.record());
            let mut q = block_question(a, to, class, &ending.reason);
            // At a run-time ending, it says whether the unit stood at its memory limit (FS-741).
            if let Some(memory) = &ending.memory {
                q.needed = format!("{}: {}", q.needed, crate::unit_memory::said(memory));
            }
            q.names = ending.names.clone();
            // drome's own question offers `retry` and `fail`; one a task raised with `drome_end`
            // keeps the task's options, or none (4.11, FS-752; FS-209).
            // A program's own `budget` before its memory limit gets the question a unit stopped
            // at its limit gets (FS-340, as amended in specs-fixes-15-v5).
            // A task asking a person, `underspecified`, keeps its own options, none included: an
            // answer to it is the person's words to the next attempt (FS-209).
            q.options = if asks_a_person(source, class, &ending.options) {
                ending.options.clone()
            } else {
                RETRY_OR_FAIL.iter().map(|o| o.to_string()).collect()
            };
            if unproduced.is_some() {
                q.question = unproduced_question(&a.id);
                q.options = vec!["retry".into(), "fail".into()];
            }
            crate::questions::finish(d, &a.job, &mut q);
            // What is wrong in a Dataset is a person's to correct: never a resolver's (FS-559).
            // And what is outside is trusted by the owner alone (FS-855).
            if unproduced.is_some() || withdrawn {
                q.addressed_to = "person".into();
                q.route = vec!["person".into()];
            }
            after.push(q.record());
        }
        // An owner's outcome waits until every node created below it has ended (FS-239).
        Next::Fail if crate::growth::waits_for_below(d, &a.job, &a.node)? => {}
        Next::Fail => after.push(NodeState::new(&a.node, "failed", Some("failed")).record()),
    }
    let before = ending.before.clone();
    d.db
        .append_with(&a.job, "", |_, first| {
            let records = ending
                .records
                .iter()
                .map(|e| match e {
                    Ev::Seq(s) => *s,
                    Ev::Before(i) => first + *i as i64,
                })
                .collect();
            let ended = AttemptEnded {
                attempt: a.id.clone(),
                outcome: "failed".into(),
                class: Some(class.into()),
                class_source: Some(source.into()),
                evidence: ending.evidence.clone(),
                evidence_records: records,
                reason: Some(ending.reason.clone()),
                overruled: ending.overruled.clone(),
                text: None,
                streams: ending.streams.clone(),
            };
            let mut recs = before;
            let mut ended = ended.record();
            // The host's load beside a run-time limit (FS-561).
            if let Some(load) = &ending.host_load {
                ended.body["hostLoad"] = load.clone();
            }
            // And its unit's memory, when it declares any (7.13, FS-741).
            if let Some(memory) = &ending.memory {
                ended.body["memory"] = memory.clone();
            }
            recs.push(ended);
            recs.extend(after);
            Ok(recs)
        })
        .map_err(|e| e.to_string())?;
    d.log(format!("{}: failed, class {class} from {source}: {}; then {next:?}", a.id, ending.reason));
    Ok(then)
}

/// Records a stalled attempt (FS-119) and what follows: a derivation is replaced by one new
/// attempt, as a `transient` retry is, after the same backoff, and with its retries spent blocks
/// on a question to a person (FS-120, FS-383); an effect is not replaced (FS-121). Its open calls
/// are closed in the same append: an act `unknown`, which makes the node `unknown` and asks a
/// person (FS-122), anything else `interrupted`; an effect with no open act blocks on a question
/// to a person (FS-123).
fn record_stall(d: &Arc<Drome>, a: &Arc<Attempt>, ending: &Ending) -> Result<Then, String> {
    let derivation = a.kind == "derivation";
    let next = if derivation { Some(stall_next(d, a)?) } else { None };
    // What a question for a person records beyond what raised it, whichever it is (4.2).
    let mut asked = block_question(a, "person", "stalled", "");
    crate::questions::finish(d, &a.job, &mut asked);
    let finished = |mut q: Question| {
        q.waiting = asked.waiting.clone();
        q.deadline = asked.deadline.clone();
        q.on_expiry = asked.on_expiry.clone();
        q.labels = asked.labels.clone();
        q
    };
    d.db
        .append_with(&a.job, "", |tx, _| {
            let mut recs = ending.before.clone();
            let mut unknown_act = None;
            for (call, target, class) in crate::db::open_calls(tx, &a.job, &a.id)? {
                if class.as_deref() == Some("acts") {
                    let why = "the attempt's unit stopped between the act's intent and its settlement: whether it happened is not known";
                    recs.push(Closing::of(&call, "unknown", why).record());
                    unknown_act.get_or_insert((call, target));
                } else {
                    recs.push(Closing::of(&call, "interrupted", "the attempt's unit stopped before the call settled").record());
                }
            }
            let ended = AttemptEnded { attempt: a.id.clone(), outcome: "stalled".into(), reason: Some(ending.reason.clone()), streams: ending.streams.clone(), ..Default::default() };
            recs.push(ended.record());
            if let Some(next) = &next {
                if !matches!(next, Next::Retry { .. }) {
                    let why = "the attempt's unit stopped, and the node has no transient retry left to replace it";
                    recs.push(NodeState::new(&a.node, "blocked", None).record());
                    recs.push(finished(retry_or_fail(block_question(a, "person", "stalled", why))).record());
                }
                return Ok(recs);
            }
            match unknown_act {
                Some((call, tool)) => {
                    recs.push(NodeState::new(&a.node, "unknown", Some("unknown")).record());
                    let mut q = person_question(
                        &a.job,
                        0,
                        &a.node,
                        "unknown",
                        format!("whether call {call} to {tool} acted"),
                        "the attempt's unit stopped after the act's intent was recorded and before its settlement, so whether it acted is not known".into(),
                        Names::of(&call, Some(tool), None),
                    );
                    q.question = format!("{call}-q");
                    q.attempt = Some(a.id.clone());
                    recs.push(finished(q).record());
                }
                None => {
                    let why = "the unit of an effect node stopped; it is not replaced, since a new attempt could repeat its acts";
                    recs.push(NodeState::new(&a.node, "blocked", None).record());
                    recs.push(finished(retry_or_fail(block_question(a, "person", "stalled", why))).record());
                }
            }
            Ok(recs)
        })
        .map_err(|e| e.to_string())?;
    d.log(format!("{}: stalled; then {next:?}", a.id));
    Ok(match next {
        Some(Next::Retry { model, k, delay }) => Then::Start(Start { model, k: Some(k), ..Start::after(&a.id, "stall") }, delay),
        _ => Then::Nothing,
    })
}

/// What follows a stalled derivation: a retry, if the node has a `transient` retry left, and
/// otherwise a question to a person (FS-383).
fn stall_next(d: &Drome, a: &Attempt) -> Result<Next, String> {
    let mut past = history(d, &a.job, &a.node)?;
    if let Some(p) = past.iter_mut().find(|p| p.attempt == a.id) {
        p.outcome = Some("stalled".into());
    }
    Ok(match recovery::decide(&a.limits, &past, "transient") {
        retry @ Next::Retry { .. } => retry,
        _ => Next::Block { to: "person" },
    })
}

/// Hands over an attempt's output: nothing more of it runs in a unit, so its tokens are refused
/// from now on (FS-55) and its units removed (FS-46), and the unit's stopping is no stall. The
/// attempt has not ended: the checker records its end once the contract is decided (FS-83,
/// FS-84).
pub fn hand_over(d: &Arc<Drome>, a: &Arc<Attempt>) {
    if a.emitted.swap(true, Ordering::SeqCst) {
        return;
    }
    for t in d.tokens.lock().unwrap().values_mut().filter(|t| t.attempt == a.id) {
        t.ended = true;
    }
    a.end.notify_one();
}

/// What recovery found to do once drome answers again: attempts to go on, and nodes to start.
#[derive(Default)]
pub struct Plan {
    pub resume: Vec<(String, String, String)>,
    pub start: Vec<(String, String, Start)>,
    /// Nodes whose next attempt, after a failure, a stall or an answer, had not started (1.5).
    pub go_on: Vec<(String, String)>,
    /// Branches of fanned-out nodes whose retry, after a failure or a stall, had not started
    /// (3.1).
    pub go_on_branches: Vec<(String, String, u64)>,
    /// Approvals allowed whose call drome had not yet made: made now (FS-374).
    pub allowed: Vec<(String, String)>,
    /// Outputs of effect nodes handed over and not yet decided: checked again, as they stand.
    pub check: Vec<(String, String, String, String)>,
    /// Attempts whose call a started Tool's server kept as a task when drome stopped: the unit
    /// did not outlive that drome, and the attempt fails `transient` (10.2, FS-772). Each with
    /// its job, node and call.
    pub tool_ended: Vec<(String, String, String, String)>,
}

#[derive(Default)]
struct CallSeen {
    attempt: String,
    target_kind: String,
    target_name: String,
    class: Option<String>,
    ended: bool,
    /// An act of drome's own, a compensation, which no attempt makes (FS-145).
    by_drome: bool,
}

/// Recovers every unfinished job from its log. Appends what recovery decides, and returns what
/// is to be started once drome serves.
pub fn recover(d: &Drome) -> Result<Plan, String> {
    let mut plan = Plan::default();
    for job in d.db.unfinished_jobs().map_err(|e| e.to_string())? {
        let rows = d.db.records(&job, 0).map_err(|e| e.to_string())?;
        if let Some(seq) = crate::db::chain_break(&job, &rows) {
            return Err(format!("the log of {job} is broken at seq {seq}: refusing to recover it"));
        }
        // No runner of the previous run holds anything now; each attempt that goes on is claimed
        // again, with a new generation (4.1).
        crate::claims::release_after_restart(d, &job)?;
        let mut kinds: HashMap<String, String> = HashMap::new();
        let mut widths: HashMap<String, u64> = HashMap::new();
        // The last attempt of each branch of each node, by (node, branch).
        let mut last_in: HashMap<(String, u64), String> = HashMap::new();
        let mut node_state: HashMap<String, String> = HashMap::new();
        let mut attempts: BTreeMap<u64, (String, String, Option<String>)> = BTreeMap::new();
        let mut last_of: HashMap<String, String> = HashMap::new();
        let mut calls: BTreeMap<u64, (String, CallSeen)> = BTreeMap::new();
        let mut questions = 0u64;
        let mut cancelled = false;
        let mut question_call: HashMap<String, String> = HashMap::new();
        let mut allowed: Vec<String> = Vec::new();
        let mut intended: std::collections::HashSet<String> = std::collections::HashSet::new();
        let mut closed: std::collections::HashSet<String> = std::collections::HashSet::new();
        let mut emitted: HashMap<String, String> = HashMap::new();
        // Resolvers that were running, each with the question it answers: never recovered (4.2).
        let mut resolving: BTreeMap<String, String> = BTreeMap::new();
        // Comparison attempts that were running: never recovered either (7.2).
        let mut comparing: std::collections::BTreeSet<String> = std::collections::BTreeSet::new();
        // Calls their tool keeps running as a task, and whether drome started the tool (10.2).
        let mut kept: HashMap<String, bool> = HashMap::new();
        for r in &rows {
            let seq = r.seq as u64;
            match r.kind.as_str() {
                Admitted::KIND => {
                    for n in records::read::<Admitted>(&r.body).map(|a| a.nodes).unwrap_or_default() {
                        widths.insert(n.name.clone(), n.width.unwrap_or(1));
                        kinds.insert(n.name, n.kind);
                    }
                }
                Created::KIND => {
                    if let Some(c) = records::read::<Created>(&r.body) {
                        widths.insert(c.node.clone(), c.resolved.width.unwrap_or(1));
                        kinds.insert(c.node, c.resolved.kind);
                    }
                }
                NodeState::KIND => {
                    if let Some(n) = records::read::<NodeState>(&r.body) {
                        node_state.insert(n.node, n.state);
                    }
                }
                Cancelled::KIND => cancelled = true,
                Task::KIND => {
                    if let Some(t) = records::read::<Task>(&r.body) {
                        kept.insert(t.call, t.started);
                    }
                }
                AttemptStarted::KIND => {
                    if let Some(a) = records::read::<AttemptStarted>(&r.body) {
                        if let Some(q) = a.resolves {
                            resolving.insert(a.attempt, q);
                            continue;
                        }
                        if a.role.is_some() {
                            comparing.insert(a.attempt);
                            continue;
                        }
                        last_of.insert(a.node.clone(), a.attempt.clone());
                        last_in.insert((a.node.clone(), a.branch()), a.attempt.clone());
                        attempts.insert(seq, (a.attempt, a.node, None));
                    }
                }
                AttemptEnded::KIND => {
                    if let Some(e) = records::read::<AttemptEnded>(&r.body) {
                        resolving.remove(&e.attempt);
                        comparing.remove(&e.attempt);
                        for (id, _, outcome) in attempts.values_mut() {
                            if *id == e.attempt {
                                *outcome = Some(e.outcome.clone());
                            }
                        }
                    }
                }
                Emitted::KIND => {
                    if let Some(e) = records::read::<Emitted>(&r.body) {
                        emitted.insert(e.attempt, e.output);
                    }
                }
                Answer::KIND => {
                    // What was answered is written text, in the store (OQ-22).
                    let mut body: Value = serde_json::from_str(&r.body).unwrap_or(Value::Null);
                    d.db.resolve_text(Answer::KIND, &mut body);
                    if let Ok(a) = serde_json::from_value::<Answer>(body) {
                        if a.by.kind != "error" && a.answer == "allow" {
                            allowed.push(a.question);
                        }
                    }
                }
                Intent::KIND => {
                    if let Some(i) = records::read::<Intent>(&r.body) {
                        intended.insert(i.call.clone());
                        let seen = CallSeen {
                            attempt: i.attempt,
                            target_kind: i.target.kind,
                            target_name: i.target.name,
                            class: i.class,
                            ended: false,
                            by_drome: serde_json::from_str::<Value>(&r.body).is_ok_and(|b| b["by"] == "drome"),
                        };
                        calls.insert(seq, (i.call, seen));
                    }
                }
                Settlement::KIND | Closing::KIND => {
                    let call: Option<String> = serde_json::from_str::<Value>(&r.body)
                        .ok()
                        .and_then(|b| b["call"].as_str().map(str::to_string));
                    for (id, seen) in calls.values_mut() {
                        if call.as_deref() == Some(id.as_str()) {
                            seen.ended = true;
                        }
                    }
                    closed.extend(call);
                }
                Question::KIND => {
                    questions += 1;
                    if let Some(q) = records::read::<Question>(&r.body) {
                        // A declassification is about an output, not a call (2.5).
                        if let Some(n) = q.names.filter(|n| !n.call.is_empty()) {
                            question_call.insert(q.question, n.call);
                        }
                    }
                }
                _ => {}
            }
        }

        let mut recs = Vec::new();
        // A compensation open at the stop may have acted: it is closed `unknown`, never made
        // again, and its node is handled as for a compensation that failed (FS-145).
        for (call, _) in calls.values().filter(|(_, c)| c.by_drome && !c.ended) {
            let why = "drome stopped between the compensation's intent and its settlement: whether it happened is not known";
            recs.push(vec![Closing::of(call, "unknown", why).record()]);
        }
        let mut live_nodes = std::collections::HashSet::new();
        for (attempt, node, outcome) in attempts.values() {
            if outcome.is_some() {
                continue;
            }
            live_nodes.insert(node.clone());
            // Handed over, and neither published nor failed: stopped at step 1 or 2 of
            // publishing. Nothing of it is readable, and a derivation is re-derived.
            if let Some(output) = emitted.get(attempt) {
                let kind = kinds.get(node).map(String::as_str).unwrap_or("derivation");
                if cancelled {
                    recs.push(end_records(attempt, node, "cancelled", "cancelled", Some("cancelled")));
                } else if kind == "derivation" {
                    recs.push(end_records(attempt, node, "interrupted", "running", None));
                    plan.start.push((job.clone(), node.clone(), Start::after(attempt, "interrupted")));
                } else {
                    plan.check.push((job.clone(), node.clone(), attempt.clone(), output.clone()));
                }
                continue;
            }
            // A call an endpoint Tool keeps as a task is not in doubt: its attempt goes on, and
            // drome asks about the task again, sending no second call (10.2, FS-772).
            let open: Vec<&(String, CallSeen)> =
                calls.values().filter(|(id, c)| c.attempt == *attempt && !c.ended && kept.get(id) != Some(&false)).collect();
            // One a Tool drome started kept: its unit did not outlive the drome that started it.
            if let Some((call, _)) = open.iter().find(|(id, _)| kept.get(id) == Some(&true)).filter(|_| !cancelled) {
                plan.tool_ended.push((job.clone(), node.clone(), attempt.clone(), call.clone()));
                continue;
            }
            if open.is_empty() {
                if cancelled {
                    recs.push(end_records(attempt, node, "cancelled", "cancelled", Some("cancelled")));
                } else {
                    plan.resume.push((job.clone(), node.clone(), attempt.clone()));
                }
                continue;
            }
            let mut unknown: Option<(String, String)> = None;
            let mut interrupted_call = None;
            for (call, c) in &open {
                if c.target_kind == "model" {
                    if let Some(bytes) = d.details.read_wire(&job, call).map_err(|e| e.to_string())? {
                        let content = d.store.put(&bytes).map_err(|e| e.to_string())?;
                        recs.push(vec![Response { call: call.clone(), content, error: true }.record()]);
                    }
                }
                if c.class.as_deref() == Some("acts") {
                    recs.push(vec![Closing::of(
                        call,
                        "unknown",
                        "drome stopped between the act's intent and its settlement: whether it happened is not known",
                    )
                    .record()]);
                    unknown = Some((call.clone(), c.target_name.clone()));
                } else {
                    recs.push(vec![Closing::of(call, "interrupted", "drome stopped between the call's intent and its settlement").record()]);
                    interrupted_call = Some(call.clone());
                }
            }
            let kind = kinds.get(node).map(String::as_str).unwrap_or("derivation");
            if let Some((call, tool)) = unknown {
                questions += 1;
                let mut r = end_records(attempt, node, "unknown", "unknown", Some("unknown"));
                let mut q = person_question(
                    &job,
                    questions,
                    node,
                    "unknown",
                    format!("whether call {call} to {tool} acted"),
                    "drome stopped after recording the act's intent and before its settlement, so it cannot tell whether the act happened".into(),
                    Names::of(&call, Some(tool), None),
                );
                crate::questions::finish(d, &job, &mut q);
                r.push(q.record());
                recs.push(r);
            } else if kind == "derivation" {
                recs.push(end_records(attempt, node, "interrupted", "running", None));
                plan.start.push((job.clone(), node.clone(), Start::after(attempt, "interrupted")));
            } else {
                questions += 1;
                let call = interrupted_call.expect("an open call that is not an act");
                let mut r = end_records(attempt, node, "interrupted", "blocked", None);
                let mut q = person_question(
                    &job,
                    questions,
                    node,
                    "interrupted",
                    format!("how {node} goes on after call {call} was interrupted"),
                    "drome stopped during a call of an effect node; it is neither resumed nor re-derived".into(),
                    Names::of(&call, None, None),
                );
                crate::questions::finish(d, &job, &mut q);
                r.push(q.record());
                recs.push(r);
            }
        }
        for (node, state) in &node_state {
            // A fanned-out node's branches are recovered each as a node of width 1 is (3.1).
            let width = widths.get(node).copied().unwrap_or(1);
            if width > 1 && state == "running" && !cancelled {
                for b in 1..=width {
                    let Some(last) = last_in.get(&(node.clone(), b)) else { continue };
                    match attempts.values().find(|(id, _, _)| id == last).and_then(|(_, _, o)| o.as_deref()) {
                        Some("interrupted") => plan.start.push((job.clone(), node.clone(), Start::after(last, "interrupted"))),
                        Some("failed" | "stalled") => plan.go_on_branches.push((job.clone(), node.clone(), b)),
                        _ => {}
                    }
                }
                continue;
            }
            if live_nodes.contains(node) {
                continue;
            }
            let last_interrupted = last_of
                .get(node)
                .and_then(|a| attempts.values().find(|(id, _, _)| id == a))
                .is_some_and(|(_, _, o)| o.as_deref() == Some("interrupted"));
            let last_outcome = last_of
                .get(node)
                .and_then(|a| attempts.values().find(|(id, _, _)| id == a))
                .and_then(|(_, _, o)| o.clone());
            if state == "admitted" || (state == "running" && last_interrupted) {
                if cancelled {
                    recs.push(vec![NodeState::new(node, "cancelled", Some("cancelled")).record()]);
                } else {
                    let start = match (state.as_str(), last_of.get(node)) {
                        ("running", Some(a)) => Start::after(a, "interrupted"),
                        _ => Start::default(),
                    };
                    plan.start.push((job.clone(), node.clone(), start));
                }
            } else if state == "running" && matches!(last_outcome.as_deref(), Some("failed" | "stalled")) && !cancelled {
                // Its last attempt failed or stalled, and what follows had not started when
                // drome stopped: a retry still in its backoff, an escalation, a replacement, or
                // the attempt an answer starts.
                plan.go_on.push((job.clone(), node.clone()));
            }
        }
        // An allow recorded, and drome stopped before the call's intent: nothing of the act has
        // happened, so it is made now.
        for q in allowed {
            if question_call.get(&q).is_some_and(|c| !intended.contains(c) && !closed.contains(c)) && !cancelled {
                plan.allowed.push((job.clone(), q));
            }
        }
        // A resolver running when drome stopped has not answered: its attempt ends, and the
        // question it was offered is declined by it and goes on along its route (4.2).
        for (attempt, question) in &resolving {
            let mut r = vec![AttemptEnded { attempt: attempt.clone(), outcome: "interrupted".into(), reason: Some("drome stopped while it ran".into()), ..Default::default() }.record()];
            let open = d.db.question(&job, question).map_err(|e| e.to_string())?.is_some_and(|q| q.open && q.at() == Some(crate::questions::RESOLVER));
            if open {
                let why = "the resolver ended without an answer: drome stopped while it ran".to_string();
                r.push(Declined { question: question.clone(), by: attempt.clone(), reason: why }.record());
            }
            recs.push(r);
        }
        // A comparison attempt running when drome stopped ends with its calls; the registration
        // it was for was never offered, and its node is recovered as any is (7.2).
        for attempt in &comparing {
            let mut r = Vec::new();
            for (call, _) in calls.values().filter(|(_, c)| c.attempt == *attempt && !c.ended) {
                r.push(Closing::of(call, "interrupted", "drome stopped between the call's intent and its settlement").record());
            }
            r.push(AttemptEnded { attempt: attempt.clone(), outcome: "interrupted".into(), reason: Some("drome stopped while it ran".into()), ..Default::default() }.record());
            recs.push(r);
        }
        let recs: Vec<Record> = recs.into_iter().flatten().collect();
        if !recs.is_empty() {
            d.db.append(&job, "", &recs).map_err(|e| format!("recovering {job}: {e}"))?;
            d.log(format!("{job}: recovered, {} records appended", recs.len()));
        }
    }
    Ok(plan)
}

pub fn end_records(attempt: &str, node: &str, outcome: &str, node_state: &str, node_outcome: Option<&str>) -> Vec<Record> {
    vec![
        AttemptEnded { attempt: attempt.into(), outcome: outcome.into(), ..Default::default() }.record(),
        NodeState::new(node, node_state, node_outcome).record(),
    ]
}

pub fn person_question(job: &str, n: u64, node: &str, raised_by: &str, needed: String, why: String, names: Names) -> Question {
    Question {
        question: format!("{job}-q{n}"),
        node: node.into(),
        addressed_to: "person".into(),
        raised_by: raised_by.into(),
        needed,
        why,
        options: vec![],
        waiting: vec![node.into()],
        route: vec!["person".into()],
        deadline: None,
        on_expiry: None,
        default: None,
        names: Some(names),
        attempt: None,
        from: None,
        labels: None,
        text: None,
    }
}

/// What earlier runs of this drome left in containerd (OQ-20): their units' containers; the
/// snapshots their units' rootfs were prepared in, a container naming one or not yet; and their
/// leases. Each carries this drome's instance; the snapshots and leases also a run, never this
/// one's.
pub struct Left {
    pub containers: Vec<String>,
    pub snapshots: Vec<String>,
    pub leases: Vec<String>,
}

pub async fn left_by_earlier_runs(d: &Drome) -> crate::containerd::Result<Left> {
    use crate::containerd::{INSTANCE, RUN, run};
    let filter = vec![format!("labels.\"{INSTANCE}\"=={}", d.instance)];
    let earlier = |labels: &HashMap<String, String>| labels.get(RUN).is_none_or(|r| r != run());
    Ok(Left {
        containers: d.ctrd.labelled(INSTANCE, &d.instance).await?,
        snapshots: d.ctrd.snapshots_left(&d.instance).await?,
        leases: d.ctrd.lease_list(filter).await?.into_iter().filter(|(_, l)| earlier(l)).map(|(id, _)| id).collect(),
    })
}

/// The folders of attempts in drome's state directory, `attempts/<attempt>` and
/// `sandboxes/<attempt>`, removed whole: how many were. Off the runtime's threads, since a VM
/// sandbox's folder holds its disk.
pub async fn remove_attempt_folders(d: &Drome) -> usize {
    let state = d.state.clone();
    let removed = tokio::task::spawn_blocking(move || {
        let mut removed = 0;
        for folder in ["attempts", "sandboxes"] {
            let Ok(entries) = std::fs::read_dir(state.join(folder)) else { continue };
            for entry in entries.flatten() {
                let path = entry.path();
                let gone = if path.is_dir() { std::fs::remove_dir_all(&path) } else { std::fs::remove_file(&path) };
                match gone {
                    Ok(()) => removed += 1,
                    // A clean-up removed it meanwhile.
                    Err(e) if e.kind() == std::io::ErrorKind::NotFound => {}
                    Err(e) => eprintln!("{} drome: {} could not be removed: {e}", crate::db::now(), path.display()),
                }
            }
        }
        removed
    })
    .await;
    removed.unwrap_or(0)
}

/// What earlier runs left of their units, removed before anything of this run starts: each unit
/// whole, its task killed first (`remove_unit`); then the folders of their attempts (fixes-21,
/// FS-978), every one there now, since an attempt's id is never used again by another and one
/// this run goes on with makes its folders again. How many folders were removed.
pub async fn remove_left_units(d: &Drome, left: &Left) -> usize {
    for id in &left.containers {
        if let Err(e) = remove_unit(d, id).await {
            d.log(format!("a unit {id} left by an earlier run could not be removed: {e}"));
        }
    }
    remove_attempt_folders(d).await
}

/// Removes the rest of what earlier runs left, once their units and folders are gone
/// (`remove_left_units`): any snapshot no container named, which a drome killed while it created
/// a unit leaves; then their leases; then their orphaned shims. Logs when it has finished.
pub async fn remove_left(d: &Drome, left: Left, folders: usize) {
    for key in &left.snapshots {
        if let Err(e) = d.ctrd.remove_snapshot_key(key).await {
            d.log(format!("a snapshot {key} left by an earlier run could not be removed: {e}"));
        }
    }
    for id in &left.leases {
        if let Err(e) = d.ctrd.delete_lease(id).await {
            d.log(format!("a lease {id} left by an earlier run could not be deleted: {e}"));
        }
    }
    // A creation cut off by a kill can leave a shim, and the task it was making stuck in `runc
    // init`, that containerd no longer lists once its container is gone: found on the host, and
    // taken back. Looked for twice, since containerd may finish a cut-off creation after this
    // start has begun.
    let mut reclaimed = 0;
    for pass in 0..2 {
        if pass > 0 {
            tokio::time::sleep(std::time::Duration::from_secs(5)).await;
        }
        for id in orphaned_shims(d).await {
            match reclaim(d, &id).await {
                Ok(()) => reclaimed += 1,
                Err(e) => d.log(format!("the shim of a unit {id} left by an earlier run could not be taken back: {e}")),
            }
        }
    }
    d.log(format!(
        "what earlier runs left is removed: {} units, {folders} folders of attempts, {} snapshots, {} leases, {reclaimed} shims",
        left.containers.len(),
        left.snapshots.len(),
        left.leases.len()
    ));
}

/// The units of drome's namespace whose shim still runs on this host, of a job of this drome,
/// and not made by this run: what a creation cut off by a kill leaves (OQ-20). A unit's id is
/// `<attempt>-u<n>`, and an attempt's begins with its job's.
async fn orphaned_shims(d: &Drome) -> Vec<String> {
    let mut out = Vec::new();
    for id in shims_on_host() {
        let Some(job) = id.split('-').next() else { continue };
        if !d.db.job(job).ok().flatten().is_some() {
            continue;
        }
        let ours = match d.ctrd.container_labels(&id).await {
            Ok(Some(l)) => l.get(crate::containerd::RUN).is_some_and(|r| r == crate::containerd::run()),
            Ok(None) => false,
            Err(_) => true,
        };
        if !ours {
            out.push(id);
        }
    }
    out
}

/// The unit ids of the shims of drome's namespace running on this host, from their command lines.
fn shims_on_host() -> Vec<String> {
    let mut out = Vec::new();
    for e in std::fs::read_dir("/proc").into_iter().flatten().flatten() {
        let Ok(cmd) = std::fs::read(e.path().join("cmdline")) else { continue };
        let args: Vec<String> = cmd.split(|b| *b == 0).map(|a| String::from_utf8_lossy(a).into_owned()).collect();
        if !args.first().is_some_and(|a| a.contains("containerd-shim")) {
            continue;
        }
        let arg = |name: &str| args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).cloned();
        if arg("-namespace").as_deref() == Some(crate::containerd::NAMESPACE) {
            out.extend(arg("-id"));
        }
    }
    out
}

/// Takes back the orphaned shim of the unit `id`: a task created again under its id is handed to
/// the shim still serving it, which refuses it, and containerd then deletes the shim's task and
/// shuts it down; what the new creation made is removed with it.
async fn reclaim(d: &Drome, id: &str) -> Result<(), String> {
    let _ = remove_unit(d, id).await;
    let dir = d.state.join("reclaim").join(id);
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let spec = crate::units::agent_spec(id, &dir, &crate::units::Profile::default());
    let labels = HashMap::from([
        (crate::containerd::INSTANCE.to_string(), d.instance.clone()),
        (crate::containerd::RUN.to_string(), crate::containerd::run().to_string()),
        ("drome.role".to_string(), "reclaim".to_string()),
    ]);
    // A unit drome made, in the register as any other, so that a stop meanwhile removes it too.
    let (creating, rootfs) = create_unit(d, id, &d.agent_image, &spec, labels).await?;
    let created = match unit_logs(d, id) {
        Ok((out, err)) => d.ctrd.start_task(id, rootfs, &out, &err).await,
        Err(e) => Err(e.to_string()),
    };
    let removed = remove_unit(d, id).await;
    drop(creating);
    removed?;
    let _ = std::fs::remove_dir_all(&dir);
    let gone = async {
        while shims_on_host().iter().any(|s| s == id) {
            tokio::time::sleep(std::time::Duration::from_millis(100)).await;
        }
    };
    if tokio::time::timeout(std::time::Duration::from_secs(20), gone).await.is_err() {
        return Err(format!("its shim still runs after a task was created again ({created:?}) and removed"));
    }
    d.log(format!("the shim of a unit {id} left by an earlier run is taken back"));
    Ok(())
}

/// Starts, once drome serves, what recovery planned: removes the units an earlier run left, and
/// resumes attempts in new units and starts new ones.
pub async fn run_plan(d: &Arc<Drome>, plan: Plan) {
    run_plan_with(d, plan, true).await
}

/// Lists what earlier runs left and has it removed: before anything of this run starts, so the
/// list holds only what earlier runs left. Removing a unit can wait on its task, and no attempt
/// needs them gone, so they are removed while this run's units start.
pub async fn clear_earlier_runs(d: &Arc<Drome>) {
    match left_by_earlier_runs(d).await {
        Ok(left) => {
            // Their units, then their attempts' folders, before this run's plan (FS-978); the rest
            // meanwhile.
            let folders = remove_left_units(d, &left).await;
            let d = d.clone();
            tokio::spawn(async move { remove_left(&d, left, folders).await });
        }
        Err(e) => {
            d.log(format!("what earlier runs left could not be listed: {e}"));
            let folders = remove_attempt_folders(d).await;
            d.log(format!("what earlier runs left is removed: their units unknown, {folders} folders of attempts"));
        }
    }
}

/// `run_plan`; `clear`, what earlier runs left is listed and removed first, which a start that
/// listed it before its kept servers started (11.4) has done already.
pub async fn run_plan_with(d: &Arc<Drome>, plan: Plan, clear: bool) {
    if clear {
        clear_earlier_runs(d).await;
    }
    for (job, node, attempt) in plan.resume {
        match attempt_of(d, &job, &node, &attempt) {
            Ok(a) => {
                // What its program starts from there, where it declares a checkpoint (issue #296).
                let from = match crate::unit_api::declared_checkpoint(&a).map(|_| crate::unit_api::last_checkpoint(d, &a)) {
                    Some(Ok(Some(digest))) => format!(", from checkpoint {digest}"),
                    Some(Ok(None)) => ", with no checkpoint".to_string(),
                    _ => String::new(),
                };
                d.log(format!("{attempt}: goes on in a new unit{from}"));
                launch(d, a).await
            }
            Err(e) => d.log(format!("{attempt} cannot go on: {e}")),
        }
    }
    for (job, node, start) in plan.start {
        start_node(d, &job, &node, start).await;
    }
    for (job, node, attempt, call) in plan.tool_ended {
        match attempt_of(d, &job, &node, &attempt) {
            Ok(a) => {
                let reason = format!(
                    "{}: drome stopped while the Tool's server kept the run of call {call}; a started Tool's unit does not outlive the drome that started it, and its state is kept",
                    crate::tool_units::SERVER_ENDED
                );
                d.log(format!("{attempt}: {reason}"));
                end(d, &a, Ending::fail("transient", "structural", &reason, vec![])).await;
                cleanup(d, &a).await;
            }
            Err(e) => d.log(format!("{attempt} cannot be ended: {e}")),
        }
    }
    for (job, node) in plan.go_on {
        // A fuse whose last attempt rejected its round goes on with the round (3.2).
        match crate::cascade::go_on(d, &job, &node).await {
            Ok(true) => continue,
            Ok(false) => {}
            Err(e) => d.log(format!("{job}/{node}: the fuse could not go on: {e}")),
        }
        if let Err(e) = go_on(d, &job, &node) {
            d.log(format!("{job}/{node}: its next attempt could not be started: {e}"));
        }
    }
    for (job, node, branch) in plan.go_on_branches {
        if let Err(e) = go_on_in_branch(d, &job, &node, branch) {
            d.log(format!("{job}/{node}: the next attempt of its branch {branch} could not be started: {e}"));
        }
    }
    for (job, node, attempt, output) in plan.check {
        match attempt_of(d, &job, &node, &attempt) {
            Ok(a) => {
                a.emitted.store(true, Ordering::SeqCst);
                d.log(format!("{attempt}: its output is checked again"));
                tokio::spawn(crate::checker::publish(d.clone(), a, output));
            }
            Err(e) => d.log(format!("{attempt}: its output cannot be checked: {e}")),
        }
    }
    for (job, question) in plan.allowed {
        if let Err(e) = crate::approval::act_on(d, &job, &question).await {
            d.log(format!("{job}: the allowed call of {question} could not be made: {e}"));
        }
    }
    // Stale nodes whose handling drome had not finished, and compensations accepted and not
    // yet made (2.3).
    for job in d.db.unfinished_jobs().unwrap_or_default() {
        crate::staleness::settle(d, &job).await;
        // Owners whose nodes ended while drome was stopping (FS-239).
        crate::growth::finish_owners(d, &job).await;
        // Nodes a re-application called for re-deriving, and none has started (5.5).
        if let Err(e) = crate::reapply::resume(d, &job) {
            d.log(format!("{job}: its re-application could not be gone on with: {e}"));
        }
    }
    // Results published whose decision by the acceptance contract was not recorded (5.3).
    crate::acceptance::resume(d).await;
}

/// Starts what follows a node's last attempt, when drome stopped before it started: the attempt
/// an answer to its question starts; a stalled derivation's replacement; or the retry or the
/// escalation its failure called for, a retry no sooner than its backoff allows.
fn go_on(d: &Arc<Drome>, job: &str, node: &str) -> Result<(), String> {
    let past = history(d, job, node)?;
    let last = past.last().cloned().ok_or("the node has no attempt")?;
    let question = crate::gateway::resuming_question(&d.db, job, &last.attempt).map_err(|e| e.to_string())?;
    let answered = d.db.question(job, &question).map_err(|e| e.to_string())?.is_some_and(|q| !q.open);
    if answered {
        start_later(d, job, node, Start::after(&last.attempt, "answer"), Default::default());
        return Ok(());
    }
    match last.outcome.as_deref() {
        Some("stalled") => {
            let a = attempt_of(d, job, node, &last.attempt)?;
            if let Next::Retry { model, k, delay } = stall_next(d, &a)? {
                let start = Start { model, k: Some(k), ..Start::after(&last.attempt, "stall") };
                start_later(d, job, node, start, delay.saturating_sub(since_end(d, job, &last.attempt)?));
            }
        }
        // A complaint whose producer was to repair it: that goes on, or the node asks (2.4).
        Some("failed") if last.class.as_deref() == Some("upstream") && crate::complaint::go_on(d, job, node)? => {}
        Some("failed") => {
            let a = attempt_of(d, job, node, &last.attempt)?;
            let class = last.class.as_deref().unwrap_or(CLASSIFIER_CLASS);
            match recovery::decide(&a.limits, &past, class) {
                Next::Retry { model, k, delay } => {
                    let start = Start { model, k: Some(k), ..Start::after(&last.attempt, recovery::retry_kind(class)) };
                    start_later(d, job, node, start, delay.saturating_sub(since_end(d, job, &last.attempt)?));
                }
                Next::Escalate { model, k } => {
                    let skipped = a.limits.skipped(Some(model.as_str()));
                    let start = Start { model: Some(model), k: Some(k), skipped, ..Start::after(&last.attempt, "escalation") };
                    start_later(d, job, node, start, Default::default());
                }
                other => d.log(format!("{job}/{node}: nothing to start after {}: {other:?}", last.attempt)),
            }
        }
        _ => {}
    }
    Ok(())
}

/// Starts the retry a branch of a fanned-out node was due when drome stopped, no sooner than its
/// backoff allows; a branch with no retry left has ended, and nothing starts (FS-384).
fn go_on_in_branch(d: &Arc<Drome>, job: &str, node: &str, branch: u64) -> Result<(), String> {
    let seen = d.db.read(|c| crate::fanout::Seen::read(c, job, node)).map_err(|e| e.to_string())?;
    let past = seen.history(branch);
    let last = past.last().cloned().ok_or("the branch has no attempt")?;
    let a = attempt_of(d, job, node, &last.attempt)?;
    let (class, kind) = match last.outcome.as_deref() {
        Some("stalled") => ("transient".to_string(), "stall"),
        _ => {
            let class = last.class.clone().unwrap_or_else(|| CLASSIFIER_CLASS.into());
            let kind = recovery::retry_kind(&class);
            (class, kind)
        }
    };
    if let Some(Next::Retry { model, k, delay }) = crate::fanout::next_in_branch(&a.limits, &past, &class) {
        let start = Start { model, k: Some(k), ..Start::after(&last.attempt, kind) };
        start_later(d, job, node, start, delay.saturating_sub(since_end(d, job, &last.attempt)?));
    }
    Ok(())
}

/// How long ago `attempt` ended: what is left of a backoff after a restart.
fn since_end(d: &Drome, job: &str, attempt: &str) -> Result<std::time::Duration, String> {
    let ended = d.db.records_where(job, AttemptEnded::KIND, "attempt", attempt).map_err(|e| e.to_string())?;
    Ok(ended
        .last()
        .and_then(|(_, at, _)| humantime::parse_rfc3339(at).ok())
        .and_then(|t| crate::db::clock().duration_since(t).ok())
        .unwrap_or_default())
}

#[cfg(test)]
mod tests {
    use super::Resolved;
    use serde_json::json;

    #[tokio::test]
    async fn a_cancellation_waits_for_an_end_still_being_recorded() {
        let pending = super::Pending::of("j-pending");
        let dropped = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
        let flag = dropped.clone();
        tokio::spawn(async move {
            tokio::time::sleep(std::time::Duration::from_millis(50)).await;
            flag.store(true, std::sync::atomic::Ordering::SeqCst);
            drop(pending);
        });
        super::ends_recorded("j-pending").await;
        assert!(dropped.load(std::sync::atomic::Ordering::SeqCst));
        assert!(!super::PENDING_ENDS.lock().unwrap().contains_key("j-pending"));
        super::ends_recorded("j-none").await;
    }

    #[test]
    fn a_model_is_asked_for_what_it_declares_never_its_name() {
        let r = |spec| Resolved::new("tm", 2, spec);

        for asked in ["gemma4:e2b-text", "openai/gpt-oss-20b", "qwen/qwen3.8-27b:free"] {
            assert_eq!(r(json!({"model": asked, "endpoint": "http://h/v1"})).asked(), asked);
        }
        assert_eq!(r(json!({"endpoint": "http://h/v1"})).asked(), "tm");
    }
}
