// SPDX-License-Identifier: Apache-2.0

//! The labeller (ARCHITECTURE.md, "Labeller", "drome's API, from area 2.5"; FUNCTIONAL-SPECS.md,
//! 2.5, FS-153 to FS-167): every artifact drome stores carries three labels — a confidentiality,
//! the use restrictions, an integrity — computed from where its content came from, never declared
//! on an output and never lowered by the node that holds them.
//!
//! - **In by declared source.** An item imported into a Dataset carries the Dataset's labels, and
//!   a tool's result its declared `source`'s (FS-154, FS-157). A dimension either omits is the
//!   strictest: `private` to the job — or, for an import, which has no job, to the Dataset — every
//!   use restriction the policy names — or, for an import, any registered policy — and
//!   `untrusted` (FS-155).
//! - **On by what an attempt read.** What an attempt has read — each input given whole, when the
//!   first request carrying it is sent; each read through `drome_read` or the unit protocol; each
//!   tool result, when it is received — makes its labels: the most restrictive confidentiality,
//!   the union of the use restrictions, `untrusted` if any is. Whatever the attempt stores — its
//!   output, a spilled result, a note, a checkpoint — carries them (FS-156, FS-159).
//! - **Identical bytes labelled twice carry the most restrictive of both**, so a digest never loses
//!   a restriction; only an approved declassification lowers one (FS-166).
//!
//! And they bind at the fences: a model request or a tool call the policy's placement does not
//! allow for what the attempt read is not made (FS-160, FS-162), nor admitted (FS-163);
//! `evaluation-only` content is read by a check or a declassify node alone (FS-164); an attempt
//! that has read anything `untrusted` asks before it acts (FS-165). A refusal at a fence ends the
//! attempt `policy` (FS-161).
use std::collections::BTreeSet;
use std::sync::Arc;

use serde_json::{Value, json};

use crate::Drome;
use crate::db::{Db, QuestionRow};
use crate::records::*;
use crate::runner::{self, Attempt, Ending, Ev};

/// The confidentiality levels, least restrictive first.
pub const LEVELS: [&str; 3] = ["public", "internal", "private"];
/// The use restriction only a check or a declassify node may read (FS-164).
pub const EVALUATION_ONLY: &str = "evaluation-only";
/// What raises a declassification's question, and the graph role that asks it.
pub const DECLASSIFY: &str = "declassify";

/// An artifact's three labels (FS-153).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Labels {
    /// `public`, `internal` or `private`.
    pub level: String,
    /// For `private`, whose: one principal, or several once content of two is combined.
    pub principals: BTreeSet<String>,
    pub uses: BTreeSet<String>,
    pub untrusted: bool,
}

fn rank(level: &str) -> usize {
    LEVELS.iter().position(|l| *l == level).unwrap_or(LEVELS.len() - 1)
}

fn strings(v: &Value) -> BTreeSet<String> {
    match v {
        Value::String(s) => BTreeSet::from([s.clone()]),
        Value::Array(items) => items.iter().filter_map(|i| i.as_str().map(str::to_string)).collect(),
        _ => BTreeSet::new(),
    }
}

impl Labels {
    /// What an attempt that has read nothing has: its job's own declaration adds nothing.
    pub fn public() -> Labels {
        Labels { level: "public".into(), principals: BTreeSet::new(), uses: BTreeSet::new(), untrusted: false }
    }

    /// The strictest labels there are for content with no declared labels (FS-155): `private` to
    /// `principal`, every use restriction in `uses`, `untrusted`.
    pub fn strictest(principal: &str, uses: BTreeSet<String>) -> Labels {
        Labels { level: "private".into(), principals: BTreeSet::from([principal.to_string()]), uses, untrusted: true }
    }

    /// The most restrictive of both (FS-156): the stricter confidentiality — `private` to every
    /// principal either is private to — the union of the use restrictions, and `untrusted` if
    /// either is.
    pub fn join(&self, other: &Labels) -> Labels {
        let level = if rank(&other.level) > rank(&self.level) { other.level.clone() } else { self.level.clone() };
        let mut principals = BTreeSet::new();
        if level == "private" {
            for l in [self, other].into_iter().filter(|l| l.level == "private") {
                principals.extend(l.principals.iter().cloned());
            }
        }
        Labels {
            level,
            principals,
            uses: self.uses.union(&other.uses).cloned().collect(),
            untrusted: self.untrusted || other.untrusted,
        }
    }

    /// As the API and the records carry them: `{"confidentiality": {"level", "principal"}, "use",
    /// "integrity"}`, `principal` one name, or a list of several.
    pub fn to_json(&self) -> Value {
        let mut conf = json!({"level": self.level});
        match self.principals.len() {
            0 => {}
            1 => conf["principal"] = json!(self.principals.iter().next()),
            _ => conf["principal"] = json!(self.principals),
        }
        json!({
            "confidentiality": conf,
            "use": self.uses,
            "integrity": if self.untrusted { "untrusted" } else { "trusted" },
        })
    }

    /// Labels written by `to_json`, all three dimensions present.
    pub fn parse(v: &Value) -> Option<Labels> {
        let level = v["confidentiality"]["level"].as_str().filter(|l| LEVELS.contains(l))?;
        let integrity = v["integrity"].as_str()?;
        Some(Labels {
            level: level.into(),
            principals: strings(&v["confidentiality"]["principal"]),
            uses: strings(v.get("use")?),
            untrusted: integrity != "trusted",
        })
    }

    /// The labels `declared` states, each dimension it omits taken from `rest`: a source's
    /// declaration over the strictest labels (FS-155), or a declassification's over what drome
    /// computed (FS-166). A `private` that names no principal keeps `rest`'s, if it has any.
    pub fn declared(declared: &Value, rest: &Labels) -> Labels {
        let mut out = rest.clone();
        let conf = &declared["confidentiality"];
        let level = conf.as_str().or_else(|| conf["level"].as_str()).filter(|l| LEVELS.contains(l));
        if let Some(level) = level {
            out.level = level.into();
            out.principals = if level == "private" {
                let named = strings(&conf["principal"]);
                if named.is_empty() && rest.level == "private" { rest.principals.clone() } else { named }
            } else {
                BTreeSet::new()
            };
        }
        if let Some(uses) = declared.get("use").filter(|u| !u.is_null()) {
            out.uses = strings(uses);
        }
        if let Some(integrity) = declared["integrity"].as_str() {
            out.untrusted = integrity != "trusted";
        }
        out
    }
}

// --- where labels are kept

/// The labels recorded for `digest`, if it has any.
pub fn of(db: &Db, digest: &str) -> Result<Option<Labels>, String> {
    Ok(db.labels(digest).map_err(|e| e.to_string())?.and_then(|t| serde_json::from_str::<Value>(&t).ok()).and_then(|v| Labels::parse(&v)))
}

/// The labels of `digest` as the attempt `a` reads it: as an input it was given, its producer's
/// publication's; else its bytes' (FS-156, FS-688).
pub fn of_given(d: &Drome, a: &Attempt, digest: &str) -> Result<Option<Labels>, String> {
    match a.input(digest) {
        Some(i) => of_read(&d.db, &a.job, digest, i.produced_by.as_deref()),
        None => of(&d.db, digest),
    }
}

/// The labels of an input as read through an edge: the publication's of the attempt that
/// published it, when another node's did (FS-156, issue #278), else its bytes' (FS-688).
pub fn of_read(db: &Db, job: &str, artifact: &str, produced_by: Option<&str>) -> Result<Option<Labels>, String> {
    if let Some(p) = produced_by {
        if let Some(l) = db.publication_labels(job, p, artifact).map_err(|e| e.to_string())?.and_then(|v| Labels::parse(&v)) {
            return Ok(Some(l));
        }
    }
    of(db, artifact)
}

/// Records `labels` on `digest`, joined with any it has: a digest never loses a restriction.
/// Returns what it carries now.
pub fn record(db: &Db, digest: &str, labels: &Labels) -> Result<Labels, String> {
    let mut now = labels.clone();
    db.label_with(digest, |old| {
        if let Some(old) = old.and_then(|t| serde_json::from_str::<Value>(t).ok()).and_then(|v| Labels::parse(&v)) {
            now = old.join(labels);
        }
        crate::canon::to_string(&now.to_json())
    })
    .map_err(|e| e.to_string())?;
    Ok(now)
}

/// Records `labels` on `digest` whatever it had: a released declassification alone does this
/// (FS-166).
pub fn replace(db: &Db, digest: &str, labels: &Labels) -> Result<(), String> {
    db.label_with(digest, |_| crate::canon::to_string(&labels.to_json())).map_err(|e| e.to_string())
}

/// The use restrictions a policy names.
pub fn policy_uses(policy: &Value) -> BTreeSet<String> {
    strings(&policy["useRestrictions"])
}

/// The strictest labels for content that arrives in a job with none declared: `private` to the
/// job, every use restriction its policy names, `untrusted` (FS-155).
pub fn job_default(job: &str, policy: &Value) -> Labels {
    Labels::strictest(job, policy_uses(policy))
}

/// The labels of a tool's results: its declared `source`, each dimension it omits the strictest
/// (FS-155, FS-157).
pub fn tool_result(job: &str, policy: &Value, tool: &Value) -> Labels {
    Labels::declared(&tool["source"], &job_default(job, policy))
}

/// The labels an item imported into the Dataset `name` gets: those the Dataset declares, each
/// dimension it omits the strictest for content outside any job — `private` to the Dataset, every
/// use restriction any registered policy names, `untrusted` (FS-154, FS-155).
pub fn dataset(db: &Db, name: &str) -> Result<(u64, Labels), String> {
    let (version, manifest) =
        db.resolve("Dataset", name, None).map_err(|e| e.to_string())?.ok_or_else(|| format!("no Dataset {name} is registered"))?;
    Ok((version, declared_of(db, name, &manifest)?))
}

/// The labels the Dataset `name`, as `manifest` declares it, gives an item imported now.
fn declared_of(db: &Db, name: &str, manifest: &Value) -> Result<Labels, String> {
    let mut uses = BTreeSet::new();
    for p in db.manifests("Policy").map_err(|e| e.to_string())? {
        uses.extend(policy_uses(&p["spec"]));
    }
    Ok(Labels::declared(&manifest["spec"]["labels"], &Labels::strictest(name, uses)))
}

/// The Dataset `name` as a job of `project` names it (FS-965): the one of that name in the project,
/// else in `shared`, as the key it is stored under with its manifest. A name neither holds is
/// refused as a name no project holds is, word for word, whatever another project holds.
pub fn job_dataset(db: &Db, project: &str, name: &str) -> Result<(String, Value), String> {
    let (held, _, manifest) =
        db.resolve_from(project, "Dataset", name, None).map_err(|e| e.to_string())?.ok_or_else(|| format!("no Dataset {name} is registered"))?;
    Ok((db.dataset_key(&held, name).map_err(|e| e.to_string())?, manifest))
}

/// The labels of what an input from a Dataset would be read as, before anything runs, for a job of
/// `project`: its items so far combined, or, with none, what an item imported now would carry
/// (FS-163, FS-965).
pub fn dataset_input(db: &Db, project: &str, name: &str) -> Result<Labels, String> {
    dataset_input_at(db, project, name, None)
}

/// `dataset_input`, for the items of version `version` of the Dataset, or of the version now
/// (7.1).
pub fn dataset_input_at(db: &Db, project: &str, name: &str, version: Option<u64>) -> Result<Labels, String> {
    let (key, manifest) = job_dataset(db, project, name)?;
    let items = db.dataset_items_at(&key, version).map_err(|e| e.to_string())?;
    if items.is_empty() {
        return declared_of(db, name, &manifest);
    }
    let mut out = Labels::public();
    for i in items {
        if let Some(l) = of(db, &i)? {
            out = out.join(&l);
        }
    }
    Ok(out)
}

/// What an attempt has read, and `extra` besides — what a request is about to carry: every
/// artifact it has read as an input or as a call's output, and every tool result it has received,
/// combined (FS-156, FS-157). An answer a person gave is not content the attempt read. An attempt
/// whose node uses an outside model or is granted an outside tool carries `outside-provenance`
/// whether or not it called it (FS-307).
pub fn of_attempt(d: &Drome, a: &Attempt, extra: &[String]) -> Result<Labels, String> {
    // An input about to be read through an edge carries its producer's publication's labels
    // (FS-156); anything else, its bytes'.
    let (given, rest): (Vec<String>, Vec<String>) = extra.iter().cloned().partition(|x| a.input(x).is_some_and(|i| i.produced_by.is_some()));
    let mut out = read_by(d, &a.job, &a.id, &rest)?;
    for x in &given {
        if let Some(l) = of_given(d, a, x)? {
            out = out.join(&l);
        }
    }
    if crate::exports::outside(a) {
        out.uses.insert(crate::exports::OUTSIDE.to_string());
    }
    Ok(out)
}

/// The `read` records that count as what an attempt has read; a person's answer is not one. A
/// message a request carried, or the messages its push left out, count from area 9.1 (FS-409);
/// the session's response to a request, untrusted, from area 4.8 (FS-526).
/// From area 2.7, an amending node's last outputs, read by its new attempt (FS-679).
pub const READ_AS: [&str; 8] =
    ["input", "call-output", "question", "skill", "model", crate::conversations::READ_AS, crate::requests::READ_AS, crate::outputs::LAST_OUTPUT];

/// The attempt an `attempt-started` record's attempt follows, when it was started on the answer
/// to a question that attempt raised (FS-723).
pub fn answered_after(started: &serde_json::Value) -> Option<&str> {
    let r = &started["recovery"];
    if r["kind"] == "answer" { r["after"].as_str().filter(|a| !a.is_empty()) } else { None }
}

/// What the attempt `attempt` of `job` has read, and `extra` besides, as `of_attempt` combines it.
/// A resolver's read of the question it answers counts too (4.2).
pub fn read_by(d: &Drome, job: &str, attempt: &str, extra: &[String]) -> Result<Labels, String> {
    let e = |e: rusqlite::Error| e.to_string();
    let mut digests: BTreeSet<String> = BTreeSet::new();
    // An input read through an edge carries its producer's publication's labels (FS-156).
    let mut through: Vec<Labels> = Vec::new();
    for (artifact, producer) in d.db.input_reads(job, attempt).map_err(e)? {
        match producer {
            Some(p) => through.extend(of_read(&d.db, job, &artifact, Some(&p))?),
            None => {
                digests.insert(artifact);
            }
        }
    }
    for how in READ_AS.iter().filter(|h| **h != "input") {
        digests.extend(d.db.reads_as(job, attempt, how).map_err(e)?);
    }
    for c in d.db.calls(job, attempt).map_err(e)? {
        if c.target_kind == "tool" && c.state == "settled" {
            digests.extend(c.output);
        }
    }
    digests.extend(extra.iter().filter(|x| !x.is_empty()).cloned());
    // A node created at run time starts with what its owner's creating attempt had read (FS-235).
    let started = d.db.records_where(job, AttemptStarted::KIND, "attempt", attempt).map_err(e)?;
    let node = started.first().and_then(|(_, _, b)| b["node"].as_str().map(str::to_string));
    let mut out = match node {
        Some(n) => crate::growth::inherited(d, job, &n)?.unwrap_or_else(Labels::public),
        None => Labels::public(),
    };
    // An attempt started on a question's answer, an act allowed or a request responded to,
    // starts with what the attempt that asked had read, and adds what the answer brings (FS-723).
    if let Some(after) = started.first().and_then(|(_, _, b)| answered_after(b)) {
        if after != attempt {
            out = out.join(&read_by(d, job, after, &[])?);
        }
    }
    for digest in digests {
        if let Some(l) = of(&d.db, &digest)? {
            out = out.join(&l);
        }
    }
    for l in through {
        out = out.join(&l);
    }
    Ok(out)
}

/// Records the labels of what the attempt has read on each of `digests`, which it stored.
pub fn stored(d: &Drome, a: &Attempt, digests: &[&str]) -> Result<Labels, String> {
    let labels = of_attempt(d, a, &[])?;
    for digest in digests.iter().filter(|x| !x.is_empty()) {
        record(&d.db, digest, &labels)?;
    }
    Ok(labels)
}

// --- the fences

/// A node's graph role: `work` unless it declares another.
pub fn role(decl: &Value) -> &str {
    decl["graphRole"].as_str().unwrap_or("work")
}

/// Whether a node of `role` may read content carrying `labels`: `evaluation-only` content is
/// read by a check or a declassify node alone (FS-164).
pub fn may_read(role: &str, labels: &Labels) -> bool {
    !labels.uses.contains(EVALUATION_ONLY) || matches!(role, "check" | "declassify")
}

/// Whether the policy's placement lets content at `level` reach the model or the tool `name`
/// (`field` is `models` or `tools`): with an entry for the level, only what it lists; with none,
/// anything (FS-160, FS-162).
pub fn placed(policy: &Value, level: &str, field: &str, name: &str) -> bool {
    match placement_list(policy, level, field) {
        None => true,
        Some(listed) => listed.iter().any(|l| bare(l) == bare(name)),
    }
}

/// A model's or a tool's name without its version.
fn bare(name: &str) -> &str {
    name.split('@').next().unwrap_or(name)
}

/// The confidentiality a placement entry is for.
fn entry_level(entry: &Value) -> Option<&str> {
    entry["confidentiality"].as_str().or_else(|| entry["confidentiality"]["level"].as_str())
}

/// The list of `field`, `models` or `tools`, a policy's placement entry for `level` has: none
/// where it has no entry for the level, or an entry without that list, so that it does not bind
/// (FS-963).
pub fn placement_list<'a>(policy: &'a Value, level: &str, field: &str) -> Option<Vec<&'a str>> {
    let entry = policy["placement"].as_array().into_iter().flatten().find(|e| entry_level(e) == Some(level))?;
    Some(entry[field].as_array()?.iter().filter_map(Value::as_str).collect())
}

/// The first layer, in the order given (the owner's, the project's, the job's), whose placement
/// does not let content at `level` reach `name`: its `<name>@<version>` (FS-963, "A refusal names
/// its layer").
pub fn unplaced_by<'a>(layers: &'a [(String, Value)], level: &str, field: &str, name: &str) -> Option<&'a str> {
    layers.iter().find(|(_, spec)| !placed(spec, level, field, name)).map(|(n, _)| n.as_str())
}

/// The placement every layer together allows (FS-963): for each confidentiality some layer has an
/// entry for, and each of `models` and `tools` some layer lists, the names every layer that lists
/// that kind lists. A layer with no entry, or no list of the kind, does not bind it.
pub fn placement_of_layers(layers: &[(String, Value)]) -> Value {
    let mut levels: Vec<&str> = Vec::new();
    for (_, spec) in layers {
        for e in spec["placement"].as_array().into_iter().flatten() {
            if let Some(l) = entry_level(e).filter(|l| !levels.contains(l)) {
                levels.push(l);
            }
        }
    }
    let entries: Vec<Value> = levels
        .into_iter()
        .map(|level| {
            let mut entry = json!({"confidentiality": level});
            for field in ["models", "tools"] {
                let lists: Vec<Vec<&str>> = layers.iter().filter_map(|(_, spec)| placement_list(spec, level, field)).collect();
                if let Some((first, rest)) = lists.split_first() {
                    let both: Vec<&str> = first.iter().copied().filter(|n| rest.iter().all(|l| l.iter().any(|m| bare(m) == bare(n)))).collect();
                    entry[field] = json!(both);
                }
            }
            entry
        })
        .collect();
    json!(entries)
}

/// What a project's policy places that the owner's does not (FS-962): for each confidentiality
/// both have an entry for, and each of `models` and `tools` both list, each name the project lists
/// and the owner does not, as `(level, field, name, the owner's list)`.
pub fn placement_relaxed(owner: &Value, project: &Value) -> Vec<(String, &'static str, String, String)> {
    let mut out = Vec::new();
    for e in project["placement"].as_array().into_iter().flatten() {
        let Some(level) = entry_level(e) else { continue };
        for field in ["models", "tools"] {
            let (Some(theirs), Some(ours)) = (placement_list(project, level, field), placement_list(owner, level, field)) else { continue };
            for name in theirs {
                if !ours.iter().any(|o| bare(o) == bare(name)) {
                    out.push((level.to_string(), field, name.to_string(), json!(ours).to_string()));
                }
            }
        }
    }
    out
}

/// Stops what a fence refused, records it — the fence, what it would have reached or read, and
/// the labels the attempt had read — and ends the attempt failed, `policy`, structural, shown by
/// that record (FS-161). Returns the reason, for the loop's `ended`.
pub async fn refuse(d: &Arc<Drome>, a: &Arc<Attempt>, fence: &str, what: &str, labels: &Labels) -> String {
    // A placement fence names the layer whose policy does not place it, the first in the order
    // owner, project, job (FS-963, "A refusal names its layer"), in its record too.
    let (reason, recorded) = match fence {
        "read" => (format!("{what} carries {EVALUATION_ONLY}, which a {} node may not read", role(&a.decl)), None),
        _ => {
            let field = if fence == "model" { "models" } else { "tools" };
            let r = format!(
                "the policy {} does not place {} content on the {fence} {what}, and the attempt has read {} content",
                a.policy.unplaced_by(&labels.level, field, what),
                labels.level,
                labels.level
            );
            (r.clone(), Some(r))
        }
    };
    d.log(format!("{}: refused at the fence {fence}: {reason}", a.id));
    let rec = Refused { attempt: a.id.clone(), fence: fence.into(), what: what.into(), labels: labels.to_json(), reason: recorded };
    let ending = Ending { before: vec![rec.record()], ..Ending::fail("policy", "structural", &reason, vec![Ev::Before(0)]) };
    runner::end(d, a, ending).await
}

/// The reasons admission refuses a node whose Dataset inputs' labels, known before it runs, forbid
/// the model or a tool it declares (FS-163): each names the node, the model or tool, the label,
/// and the policy of `layers` that does not place it, the first in the order owner, project, job
/// (FS-963). And a Dataset input naming no registered Dataset.
pub fn admission_reasons(db: &Db, project: &str, i: usize, node: &Value, layers: &[(String, Value)]) -> Vec<String> {
    let name = node["name"].as_str().unwrap_or_default();
    let mut out = Vec::new();
    for (j, input) in node["inputs"].as_array().into_iter().flatten().enumerate() {
        let Some(ds) = input["dataset"].as_str() else { continue };
        let labels = match dataset_input(db, project, ds) {
            Ok(l) => l,
            Err(e) => {
                out.push(format!("/spec/nodes/{i}/inputs/{j}/dataset: {e}"));
                continue;
            }
        };
        let refuse = |field: &str, kind: &str, by: &str, what: &str| {
            format!(
                "/spec/nodes/{i}/{field}: {name} reads {} content from the Dataset {ds}, and the policy {by} does not place {} content on the {kind} {what}",
                labels.level, labels.level
            )
        };
        if let Some(m) = node["model"].as_str() {
            if let Some(by) = unplaced_by(layers, &labels.level, "models", m) {
                out.push(refuse("model", "model", by, m));
            }
        }
        for (k, t) in node["tools"].as_array().into_iter().flatten().enumerate() {
            if let Some(by) = t.as_str().and_then(|t| unplaced_by(layers, &labels.level, "tools", t)) {
                out.push(refuse(&format!("tools/{k}"), "tool", by, t.as_str().unwrap_or_default()));
            }
        }
    }
    out
}

// --- declassification (FS-166, FS-167)

/// The question a declassify node's output waits on.
pub fn question_id(attempt: &str) -> String {
    format!("{attempt}-{DECLASSIFY}")
}

/// A declassify node's output, its contract passed: it is published only once a person allows
/// the lowering. Asks, the first time, naming the output, the labels drome computed and those it
/// would carry; the node is `blocked` meanwhile and its output unreadable. Asked already — drome
/// restarted while it waited — it acts on the answer if there is one.
pub async fn declassify(d: &Arc<Drome>, a: &Arc<Attempt>, output: &str) -> Result<(), String> {
    let id = question_id(&a.id);
    if let Some(q) = d.db.question(&a.job, &id).map_err(|e| e.to_string())? {
        if !q.open {
            let answers = d.db.records_where(&a.job, Answer::KIND, "question", &id).map_err(|e| e.to_string())?;
            if let Some((seq, _, body)) = answers.last() {
                return decided(d, a, &q, body["answer"] == "allow", *seq).await;
            }
        }
        return Ok(());
    }
    let from = of_attempt(d, a, &[])?;
    let to = Labels::declared(&a.decl["declassifyTo"], &from);
    if a.policy.approvers().is_empty() {
        let reason = format!("no answerer configured: the policy {} names no approver to allow the declassification", a.policy.version);
        let seq = d.db.seq_of(&a.job, Emitted::KIND, "attempt", &a.id).map_err(|e| e.to_string())?;
        record(&d.db, output, &from)?;
        runner::end(d, a, Ending::fail("policy", "structural", &reason, seq.into_iter().map(Ev::Seq).collect())).await;
        return Ok(());
    }
    let mut q = Question {
        question: id,
        node: a.node.clone(),
        addressed_to: "person".into(),
        raised_by: DECLASSIFY.into(),
        needed: format!("an approval to release the output of {} with lower labels", a.node),
        why: format!(
            "{} is a declassify node: its output is {} as computed from what it read, and would be published as {}",
            a.node,
            from.level,
            to.level
        ),
        options: vec!["allow".into(), "deny".into()],
        waiting: vec![a.node.clone()],
        route: vec!["person".into()],
        deadline: None,
        on_expiry: None,
        default: None,
        names: Some(Names { artifact: Some(output.into()), from: Some(from.to_json()), to: Some(to.to_json()), ..Names::of("", None, None) }),
        attempt: Some(a.id.clone()),
        from: None,
        labels: None,
        text: None,
    };
    crate::questions::finish(d, &a.job, &mut q);
    d.db.append(&a.job, "", &[NodeState::new(&a.node, "blocked", None).record(), q.record()]).map_err(|e| e.to_string())?;
    d.log(format!("{}: its output {output} waits for a declassification", a.id));
    Ok(())
}

/// Records the answer to a declassification's question, and acts on it: only `allow`, arrived
/// whole, releases (FS-166).
pub async fn answered(d: &Arc<Drome>, job: &str, q: &QuestionRow, g: crate::approval::Given) -> Result<(), String> {
    let allowed = g.by.kind != "error" && g.answer == "allow";
    let artifact = q.names.as_ref().and_then(|n| n.artifact.clone());
    let mut recs = g.with;
    recs.push(Answer { question: q.question.clone(), answer: g.answer, by: g.by, digest: artifact, note: g.note, text: None, surface: g.surface }.record());
    let seq = *d.db.append(job, "", &recs).map_err(|e| e.to_string())?.last().ok_or("nothing was appended")?;
    let attempt = q.attempt.clone().ok_or("the declassification names no attempt")?;
    let a = runner::attempt_of(d, job, &q.node, &attempt)?;
    decided(d, &a, q, allowed, seq).await
}

/// Publishes the output with the labels the declassification puts in, recording what it lowered
/// and the answer that allowed it; or, on anything but an allow, ends the attempt `policy`.
async fn decided(d: &Arc<Drome>, a: &Arc<Attempt>, q: &QuestionRow, allowed: bool, answer: i64) -> Result<(), String> {
    let names = q.names.clone().ok_or("the declassification names nothing")?;
    let output = names.artifact.clone().ok_or("the declassification names no output")?;
    let from = names.from.as_ref().and_then(Labels::parse).ok_or("the declassification names no labels")?;
    if !allowed {
        record(&d.db, &output, &from)?;
        let reason = "the declassification was not allowed".to_string();
        runner::end(d, a, Ending::fail("policy", "structural", &reason, vec![Ev::Seq(answer)])).await;
        return Ok(());
    }
    let to = names.to.as_ref().and_then(Labels::parse).ok_or("the declassification names no labels to release with")?;
    let checks = d
        .db
        .records_where(&a.job, Check::KIND, "attempt", &a.id)
        .map_err(|e| e.to_string())?
        .into_iter()
        .filter(|(_, _, b)| b["artifact"] == output.as_str() && b["result"] == "pass")
        .map(|(seq, _, _)| seq)
        .collect();
    replace(&d.db, &output, &to)?;
    let declassified = json!({"from": from.to_json(), "to": to.to_json(), "answer": answer});
    crate::checker::published(d, a, &output, checks, to, Some(declassified)).await
}

#[cfg(test)]
mod tests {
    use super::*;

    fn l(v: Value) -> Labels {
        Labels::parse(&v).unwrap()
    }

    #[test]
    fn the_most_restrictive_of_what_was_read_wins() {
        let public = l(json!({"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}));
        let private = l(json!({"confidentiality": {"level": "private", "principal": "p-4711"}, "use": [], "integrity": "trusted"}));
        let research = l(json!({"confidentiality": {"level": "public"}, "use": ["research-only"], "integrity": "untrusted"}));
        let all = public.join(&private).join(&research);
        assert_eq!(
            all.to_json(),
            json!({"confidentiality": {"level": "private", "principal": "p-4711"}, "use": ["research-only"], "integrity": "untrusted"})
        );
        assert_eq!(public.join(&public), public);
        let other = l(json!({"confidentiality": {"level": "private", "principal": "p-9"}, "use": [], "integrity": "trusted"}));
        assert_eq!(private.join(&other).to_json()["confidentiality"]["principal"], json!(["p-4711", "p-9"]));
        let internal = l(json!({"confidentiality": {"level": "internal"}, "use": [], "integrity": "trusted"}));
        assert_eq!(internal.join(&public).level, "internal");
        assert_eq!(public.join(&internal).level, "internal");
    }

    #[test]
    fn an_attempt_started_on_an_answer_follows_the_one_that_asked() {
        let answer = json!({"attempt": "a2", "recovery": {"after": "a1", "kind": "answer"}});
        assert_eq!(answered_after(&answer), Some("a1"));
        let retry = json!({"attempt": "a2", "recovery": {"after": "a1", "kind": "transient"}});
        assert_eq!(answered_after(&retry), None);
        assert_eq!(answered_after(&json!({"attempt": "a1"})), None);
    }

    #[test]
    fn a_dimension_left_undeclared_is_the_strictest() {
        let strict = Labels::strictest("j1", BTreeSet::from(["research-only".to_string()]));
        let none = Labels::declared(&Value::Null, &strict);
        assert_eq!(none, strict);
        assert_eq!(none.to_json()["integrity"], "untrusted");
        let public = Labels::declared(&json!({"confidentiality": {"level": "public"}, "integrity": "trusted"}), &strict);
        assert_eq!(public.to_json(), json!({"confidentiality": {"level": "public"}, "use": ["research-only"], "integrity": "trusted"}));
        let named = Labels::declared(&json!({"confidentiality": {"level": "private", "principal": "p-4711"}, "use": []}), &strict);
        assert_eq!(named.to_json(), json!({"confidentiality": {"level": "private", "principal": "p-4711"}, "use": [], "integrity": "untrusted"}));
    }

    #[test]
    fn a_declassification_changes_only_what_it_declares() {
        let from = l(json!({"confidentiality": {"level": "private", "principal": "p-4711"}, "use": ["evaluation-only"], "integrity": "untrusted"}));
        let to = Labels::declared(&json!({"integrity": "trusted"}), &from);
        assert_eq!(to.level, "private");
        assert!(to.uses.contains(EVALUATION_ONLY) && !to.untrusted);
        let to = Labels::declared(&json!({"confidentiality": {"level": "internal"}}), &from);
        assert_eq!(to.to_json(), json!({"confidentiality": {"level": "internal"}, "use": ["evaluation-only"], "integrity": "untrusted"}));
    }

    #[test]
    fn placement_restricts_only_the_levels_it_lists() {
        let policy = json!({"placement": [{"confidentiality": "private", "models": ["ml"], "tools": ["probe-reads"]}]});
        assert!(placed(&policy, "private", "models", "ml@1"));
        assert!(!placed(&policy, "private", "models", "mr@1"));
        assert!(!placed(&policy, "private", "tools", "probe-remote"));
        assert!(placed(&policy, "public", "models", "mr@1"));
        assert!(placed(&json!({}), "private", "models", "mr"));
    }

    #[test]
    fn evaluation_only_content_is_a_checks_or_a_declassifiers() {
        let eval = l(json!({"confidentiality": {"level": "internal"}, "use": ["evaluation-only"], "integrity": "trusted"}));
        assert!(!may_read("work", &eval));
        assert!(!may_read("fuse", &eval));
        assert!(may_read("check", &eval));
        assert!(may_read("declassify", &eval));
        assert!(may_read("work", &Labels::public()));
    }

    #[test]
    fn labelled_twice_a_digest_keeps_the_stricter() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        let d = "a".repeat(64);
        assert_eq!(of(&db, &d).unwrap(), None);
        record(&db, &d, &Labels::public()).unwrap();
        let strict = Labels::strictest("j1", BTreeSet::new());
        assert_eq!(record(&db, &d, &strict).unwrap(), strict);
        assert_eq!(record(&db, &d, &Labels::public()).unwrap(), strict);
        replace(&db, &d, &Labels::public()).unwrap();
        assert_eq!(of(&db, &d).unwrap(), Some(Labels::public()));
    }

    #[test]
    fn an_import_is_private_to_its_dataset_with_every_policys_restrictions() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Policy", "p", 1, &json!({"spec": {"useRestrictions": ["research-only"]}})).unwrap();
        db.register("Policy", "q", 1, &json!({"spec": {"useRestrictions": ["no-training"]}})).unwrap();
        db.register("Dataset", "ds-bare", 1, &json!({"spec": {}})).unwrap();
        let (_, bare) = dataset(&db, "ds-bare").unwrap();
        assert_eq!(
            bare.to_json(),
            json!({"confidentiality": {"level": "private", "principal": "ds-bare"}, "use": ["no-training", "research-only"], "integrity": "untrusted"})
        );
        assert!(dataset(&db, "nothing").is_err());
    }
}
