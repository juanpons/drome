// SPDX-License-Identifier: Apache-2.0

//! The checker (ARCHITECTURE.md, "Checker", "How an output is checked"): runs an output's
//! contract outside the producer's unit, records every check it applies, and publishes the output
//! only if all of them pass (FS-83 to FS-89).
//!
//! The checks run in a fixed order — a check node's `verdict`, the `schema`, each invariant, each
//! executable check, as the contract names them — and the first that does not pass ends it: the
//! attempt fails with that check's result as its evidence (FS-84), and the checks after it are
//! not applied. drome checks a verdict and a schema itself; a Check is a program, run in a unit
//! of its own that sees the output as a read-only file and has no socket (FS-85).
//!
//! Publishing is three steps, each a seam point (FS-87): the output stored and its emission
//! recorded, which the unit protocol does; the checks recorded; and one append holding the
//! publication and the attempt's end. Only that append makes the output readable, and makes
//! ready the nodes that wait for it (FS-134).
use std::collections::BTreeMap;
use std::os::unix::fs::PermissionsExt;
use std::sync::{Arc, Mutex};
use std::time::Duration;

use serde_json::{Value, json};

use crate::Drome;
use crate::canon;
use crate::records::{Check, Kind, Publication};
use crate::runner::{self, Attempt, Ending, Ev, Resolved};

/// How long a Check may run before its result is an error.
const CHECK_TIMEOUT: Duration = Duration::from_secs(600);

/// One check of a contract, in the order they run.
enum Step {
    /// A check node's output is a verdict with evidence (FS-89).
    Verdict,
    Schema(Value),
    /// An invariant or an executable check: a Check, at the version admitted.
    Program(Resolved),
}

/// What a check found: its result, and what it reported, kept as the result's detail.
#[derive(Debug, PartialEq)]
pub struct Found {
    /// `pass`, `fail`, `undecided` or `error`.
    pub result: &'static str,
    pub report: Vec<u8>,
}

impl Found {
    fn of(errors: Vec<String>) -> Found {
        let result = if errors.is_empty() { "pass" } else { "fail" };
        Found { result, report: canon::to_vec(&json!({"result": result, "errors": errors})) }
    }
}

/// The attempts whose contract is being decided, by id. An attempt that handed its output over is
/// no longer among those running, its unit gone: this is where what cancels its node finds it, to
/// end it as it ends any other (5.3, FS-725, issue #298).
static UNDECIDED: Mutex<BTreeMap<String, Arc<Attempt>>> = Mutex::new(BTreeMap::new());

/// One attempt among `UNDECIDED`, until dropped.
struct Deciding(String);

impl Deciding {
    fn of(a: &Arc<Attempt>) -> Deciding {
        UNDECIDED.lock().unwrap().insert(a.id.clone(), a.clone());
        Deciding(a.id.clone())
    }
}

impl Drop for Deciding {
    fn drop(&mut self) {
        UNDECIDED.lock().unwrap().remove(&self.0);
    }
}

/// The attempts of `job` that handed over an output whose contract is not decided yet, and have
/// not ended.
pub fn undecided(job: &str) -> Vec<Arc<Attempt>> {
    UNDECIDED.lock().unwrap().values().filter(|a| a.job == job && !a.is_ended()).cloned().collect()
}

/// Why a contract was not decided: its attempt was ended meanwhile, its node cancelled.
const STOPPED: &str = "its attempt was ended before its contract was decided";

/// How often a contract being decided looks whether its attempt was ended.
const ENDED_POLL: Duration = Duration::from_millis(100);

/// Returns once `a` has ended, if `stop`; never otherwise.
pub(crate) async fn ended(stop: bool, a: &Attempt) {
    if !stop {
        std::future::pending::<()>().await;
    }
    while !a.is_ended() {
        tokio::time::sleep(ENDED_POLL).await;
    }
}

/// Checks the output an attempt handed over, `output` being its digest, and either publishes it
/// or ends the attempt failed. Runs outside every unit, whether or not the producer's is still
/// there. An attempt ended meanwhile, its node cancelled, has its Check's unit stopped and
/// removed, no further step started, and nothing more recorded (FS-725, FS-726).
pub async fn publish(d: Arc<Drome>, a: Arc<Attempt>, output: String) {
    let _deciding = Deciding::of(&a);
    if let Err(e) = try_publish(&d, &a, &output).await {
        if a.is_ended() {
            d.log(format!("{}: the contract of its output {output} is not decided, its attempt was ended: {e}", a.id));
            return;
        }
        // Its job's cancellation ends it, `cancelled`: no check of its output is recorded after
        // the `cancelled` record (issue #139).
        if crate::cancellation::job_cancelled(&d, &a.job) {
            d.log(format!("{}: its output {output} is not checked, its job is cancelled: {e}", a.id));
            return;
        }
        d.log(format!("{}: its output {output} could not be checked: {e}", a.id));
        // No structural fact and no typed reason: the classifier's, shown by the emission.
        let emitted = d.db.seq_of(&a.job, crate::records::Emitted::KIND, "attempt", &a.id).ok().flatten();
        let ending = Ending::fail(runner::CLASSIFIER_CLASS, "classifier", "its output could not be checked", emitted.into_iter().map(Ev::Seq).collect());
        runner::end(&d, &a, ending).await;
    }
}

fn steps(a: &Attempt) -> Vec<Step> {
    let contract = &a.decl["output"];
    let mut steps = Vec::new();
    if a.decl["graphRole"] == "check" {
        steps.push(Step::Verdict);
    }
    if let Some(schema) = contract.get("schema") {
        steps.push(Step::Schema(schema.clone()));
    }
    steps.extend(a.invariants.iter().chain(&a.checks).cloned().map(Step::Program));
    steps
}

/// What an output's contract found: every check passed, with the seq of each record; or the first
/// that did not, its name, the digest of its report, and the seq of its record.
pub enum Contract {
    Passed(Vec<i64>),
    /// `error`: for a Check whose result is `error`, what it reported, which the attempt's reason
    /// and its question's `why` quote (4.11, FS-754).
    Failed { name: String, detail: String, seqs: Vec<i64>, error: Option<String> },
}

async fn try_publish(d: &Arc<Drome>, a: &Arc<Attempt>, output: &str) -> Result<(), String> {
    // Every output the node declares is required: an attempt that ends without one fails its
    // contract, naming each, and publishes nothing (2.6, FS-670).
    let held = crate::outputs::held(d, &a.job, &a.id)?;
    let missing = crate::outputs::missing(&a.decl, &held);
    if !missing.is_empty() {
        d.log(format!("{}: it handed over no {}", a.id, missing.join(", ")));
        let reason = format!(
            "{}: the attempt ended without handing over the output{} {}, which its node declares",
            crate::outputs::MISSING,
            if missing.len() > 1 { "s" } else { "" },
            missing.join(", ")
        );
        let emitted = d.db.seq_of(&a.job, crate::records::Emitted::KIND, "attempt", &a.id).map_err(|e| e.to_string())?;
        runner::end(d, a, Ending::fail("capability", "structural", &reason, emitted.into_iter().map(Ev::Seq).collect())).await;
        return Ok(());
    }
    // An agent's answer under `drome/json` that is one fenced block is judged and published as its
    // content; the answer as emitted is what a failure names (1.18, FS-762).
    let emitted = output.to_string();
    let content = unfence(d, a, output)?;
    let output = content.as_deref().unwrap_or(output);
    let fence = content.is_some().then_some(emitted.as_str());
    let failed = |name: String, detail: String, seqs: Vec<i64>, what: String, digest: String, error: Option<String>| {
        // A contract failure is the plainest structural fact there is: `capability` (FS-92). A
        // Check that ended in error never judged the output, and says why (4.11, FS-754).
        let reason = match error {
            Some(why) => format!("the check {name} ended in error: {why}"),
            None => format!("{what} did not pass the check {name}"),
        };
        d.log(format!("{}: {reason}", a.id));
        let records = seqs.iter().copied().map(Ev::Seq).collect();
        // What failed is kept as the failure's evidence, and its question names it (FS-694).
        let rejected = crate::records::Rejected { attempt: a.id.clone(), digest: digest.clone(), reason: reason.clone() };
        let names = crate::records::Names { rejected: Some(digest), reason: Some(reason.clone()), ..crate::records::Names::of("", None, None) };
        Ending { evidence: vec![detail], before: vec![rejected.record()], names: Some(names), ..Ending::fail("capability", "structural", &reason, records) }
    };
    // Its unit has ended: what it was given is free before the first Check is given a unit
    // (7.16, FS-761).
    runner::give_back(d, a).await;
    let passed = match contract_of(d, a, output, true, fence).await? {
        Contract::Passed(passed) => passed,
        Contract::Failed { name, detail, seqs, error } => {
            runner::end(d, a, failed(name, detail, seqs, "its output".into(), emitted.clone(), error)).await;
            return Ok(());
        }
    };
    // Each named output, judged by its own Checks, as a Check reads any output (FS-671).
    let mut named = Vec::new();
    for o in crate::outputs::declared(&a.decl) {
        let Some((digest, _)) = held.get(&o.name) else { continue };
        match named_checks(d, a, &o.checks, digest).await? {
            Contract::Passed(seqs) => named.push(Named { name: o.name, digest: digest.clone(), checks: seqs, labels: o.labels }),
            Contract::Failed { name, detail, seqs, error } => {
                runner::end(d, a, failed(name, detail, seqs, format!("its output {}", o.name), digest.clone(), error)).await;
                return Ok(());
            }
        }
    }
    publish_named(d, a, output, passed, named).await
}

/// What a Check that ended `error` reported, trimmed, its last 2,000 bytes; None for any other
/// result (4.11, FS-754).
fn errored(found: &Found) -> Option<String> {
    if found.result != "error" {
        return None;
    }
    let text = String::from_utf8_lossy(&found.report);
    let text = text.trim();
    let mut from = text.len().saturating_sub(2000);
    while !text.is_char_boundary(from) {
        from += 1;
    }
    Some(if text.is_empty() { "it reported nothing".to_string() } else { text[from..].to_string() })
}

/// A named output that passed its Checks, to be published with its attempt's final answer (2.6).
pub struct Named {
    pub name: String,
    pub digest: String,
    pub checks: Vec<i64>,
    /// The labels it declares, added to its attempt's (FS-673).
    pub labels: Value,
}

/// Runs the Checks `checks` names on the named output `digest`, each recorded as any check is, and
/// stops at the first that does not pass (FS-671).
async fn named_checks(d: &Arc<Drome>, a: &Arc<Attempt>, checks: &[String], digest: &str) -> Result<Contract, String> {
    if !d.store.has(digest) {
        return Err("a named output is not in the store".into());
    }
    let mut passed = Vec::new();
    for reference in checks {
        if a.is_ended() {
            return Err(STOPPED.into());
        }
        let check = runner::resolve_for(d, &a.job, "Check", reference)?;
        let (found, unit) = run_check_of(d, a, &check, digest, true).await;
        let detail = d.store.put(&found.report).map_err(|e| e.to_string())?;
        crate::labels::stored(d, a, &[&detail])?;
        let (mut recs, streams) = match crate::streams::of_check(d, a, &check.name, &unit)? {
            Some((r, s)) => (r, Some(s)),
            None => (vec![], None),
        };
        let rec = Check {
            fence_removed: None,
            emitted: None,
            streams,
            attempt: a.id.clone(),
            artifact: digest.into(),
            check: check.name.clone(),
            version: json!(check.version),
            result: found.result.into(),
            detail: detail.clone(),
            ran_in: unit,
            candidate: None,
            fuse: None,
        };
        // A Check with cases records each case's result instead (7.9, FS-710).
        match crate::cases::take(&rec.ran_in) {
            Some(o) => recs.extend(crate::cases::records(&rec, &o, &[])),
            None => recs.push(rec.record()),
        }
        let seqs = record_checks(d, a, recs, true)?;
        if found.result != "pass" {
            return Ok(Contract::Failed { name: check.name, detail, seqs, error: errored(&found) });
        }
        passed.extend(seqs);
    }
    Ok(Contract::Passed(passed))
}

/// Runs the attempt's contract on `output`, recording every check it applies, and stops at the
/// first that does not pass.
pub async fn contract(d: &Arc<Drome>, a: &Arc<Attempt>, output: &str) -> Result<Contract, String> {
    contract_of(d, a, output, false, None).await
}

/// The content of an agent's answer that is one fenced block, stored and labelled as the
/// attempt's, when its contract names `drome/json` (1.18, FS-762): its digest, or None.
fn unfence(d: &Arc<Drome>, a: &Arc<Attempt>, output: &str) -> Result<Option<String>, String> {
    let json = a.checks.iter().chain(&a.invariants).any(|c| crate::defaults::built_in_name(&c.name) == Some(crate::defaults::JSON));
    if a.is_program() || !json {
        return Ok(None);
    }
    let Some(answer) = d.store.get(output).map_err(|e| e.to_string())? else { return Ok(None) };
    let Some(content) = crate::defaults::unfenced(&answer) else { return Ok(None) };
    let digest = d.store.put(&content).map_err(|e| e.to_string())?;
    crate::labels::stored(d, a, &[&digest])?;
    d.log(format!("{}: its answer {output} is one fenced block; its content {digest} is judged", a.id));
    Ok(Some(digest))
}

/// Appends the records of one check, and returns the seq of its `check` record. With `stop`,
/// nothing is appended once the attempt has ended: decided under the log's write lock, and an end
/// marks its attempt ended before it appends, so no `check` record follows the end (FS-726).
fn record_checks(d: &Drome, a: &Attempt, recs: Vec<crate::records::Record>, stop: bool) -> Result<Vec<i64>, String> {
    let seqs = d.db.append_with(&a.job, "", |_, _| Ok(if stop && a.is_ended() { vec![] } else { recs })).map_err(|e| e.to_string())?;
    if seqs.is_empty() {
        return Err(STOPPED.into());
    }
    Ok(seqs[seqs.len() - 1..].to_vec())
}

/// `contract`, and with `stop`, for an attempt that handed its output over: once the attempt has
/// ended, its node cancelled, a held contract is let go, a Check running is stopped and its unit
/// removed, no further step is started and no check recorded (5.3, FS-725, FS-726).
async fn contract_of(d: &Arc<Drome>, a: &Arc<Attempt>, output: &str, stop: bool, fence: Option<&str>) -> Result<Contract, String> {
    tokio::select! {
        _ = d.seams.checking(&a.job, &a.node) => {}
        _ = ended(stop, a) => return Err(STOPPED.into()),
    }
    if !d.store.has(output) {
        return Err("the output is not in the store".into());
    }
    // Read whole only for a step drome itself judges, which reads JSON; a Check in a unit is given
    // the stored file (FS-549).
    let mut whole: Option<Vec<u8>> = None;
    let mut bytes = || -> Result<Vec<u8>, String> {
        if whole.is_none() {
            whole = Some(d.store.get(output).map_err(|e| e.to_string())?.ok_or("the output is not in the store")?);
        }
        Ok(whole.clone().unwrap_or_default())
    };
    let mut passed = Vec::new();
    for step in steps(a) {
        if stop && a.is_ended() {
            return Err(STOPPED.into());
        }
        let (name, version, found, ran_in) = match step {
            Step::Verdict => {
                let reads = d.db.reads(&a.job, &a.id).map_err(|e| e.to_string())?;
                ("verdict".to_string(), json!(1), verdict(&bytes()?, &reads), "drome".to_string())
            }
            Step::Schema(schema) => {
                let version = canon::sha256(&canon::to_vec(&schema));
                ("schema".to_string(), json!(version), check_schema(&schema, &bytes()?), "drome".to_string())
            }
            Step::Program(check) => {
                let (found, unit) = run_check_of(d, a, &check, output, stop).await;
                (check.name.clone(), json!(check.version), found, unit)
            }
        };
        let detail = d.store.put(&found.report).map_err(|e| e.to_string())?;
        crate::labels::stored(d, a, &[&detail])?;
        let (mut recs, streams) = match crate::streams::of_check(d, a, &name, &ran_in)? {
            Some((r, s)) => (r, Some(s)),
            None => (vec![], None),
        };
        let json = crate::defaults::built_in_name(&name) == Some(crate::defaults::JSON);
        let rec = Check {
            streams,
            fence_removed: fence.filter(|_| json).map(|_| true),
            emitted: fence.filter(|_| json).map(str::to_string),
            attempt: a.id.clone(),
            artifact: output.into(),
            check: name.clone(),
            version,
            result: found.result.into(),
            detail: detail.clone(),
            ran_in,
            candidate: None,
            fuse: None,
        };
        // A Check with cases records each case's result instead (7.9, FS-710).
        match crate::cases::take(&rec.ran_in) {
            Some(o) => recs.extend(crate::cases::records(&rec, &o, &[])),
            None => recs.push(rec.record()),
        }
        let seqs = record_checks(d, a, recs, stop)?;
        if found.result != "pass" {
            return Ok(Contract::Failed { name, detail, seqs, error: errored(&found) });
        }
        passed.extend(seqs);
    }
    Ok(Contract::Passed(passed))
}

/// Publishes an output whose contract passed, with the seq of each check that did.
pub async fn publish_passed(d: &Arc<Drome>, a: &Arc<Attempt>, output: &str, passed: Vec<i64>) -> Result<(), String> {
    publish_named(d, a, output, passed, vec![]).await
}

/// `publish_passed`, with the named outputs that passed theirs, all published together (2.6).
async fn publish_named(d: &Arc<Drome>, a: &Arc<Attempt>, output: &str, passed: Vec<i64>, named: Vec<Named>) -> Result<(), String> {
    d.seams.published(&a.job, &a.job_name, &a.node, 2);
    // A declassify node's output waits for a person to allow its lower labels (FS-166).
    if crate::labels::role(&a.decl) == crate::labels::DECLASSIFY {
        return crate::labels::declassify(d, a, output).await;
    }
    // The optional outputs it did not hand over are absent, listed by its final answer's
    // publication (2.8, FS-698).
    let absent = crate::outputs::absent(&a.decl, &crate::outputs::held(d, &a.job, &a.id)?);
    // Its labels are what its attempt read (FS-156): the publication's own, whatever other records
    // stored the same bytes; the bytes themselves carry the strictest of all (FS-688, issue #278).
    let labels = crate::labels::stored(d, a, &[])?;
    // Each named output's, made more restrictive by those it declares (FS-673).
    let mut with = Vec::new();
    for n in named {
        let own = crate::outputs::labels_of(&labels, &n.labels);
        crate::labels::record(&d.db, &n.digest, &own)?;
        with.push((n, own));
    }
    crate::labels::record(&d.db, output, &labels)?;
    d.log(format!("{}: publishes {output} labelled {}", a.id, crate::canon::to_string(&labels.to_json())));
    published_with(d, a, output, passed, labels, None, with, absent).await
}

/// Publishes a checked output with its labels, and, for a declassify node's, what it lowered and
/// the answer that allowed it (FS-166): one append holding the publication and the attempt's end
/// (FS-87), then the nodes that wait for it.
pub async fn published(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    output: &str,
    passed: Vec<i64>,
    labels: crate::labels::Labels,
    declassified: Option<Value>,
) -> Result<(), String> {
    published_with(d, a, output, passed, labels, declassified, vec![], vec![]).await
}

/// `published`, with the attempt's named outputs and their labels: the final answer's publication
/// first, then each named output's, one after another, then what each supersedes, all in the one
/// append that ends the attempt (2.6, FS-671, FS-674).
async fn published_with(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    output: &str,
    passed: Vec<i64>,
    labels: crate::labels::Labels,
    declassified: Option<Value>,
    named: Vec<(Named, crate::labels::Labels)>,
    absent: Vec<String>,
) -> Result<(), String> {
    let mut publication = Publication {
        attempt: a.id.clone(),
        node: a.node.clone(),
        artifact: output.into(),
        checks: passed,
        supersedes: None,
        labels: Some(labels.to_json()),
        declassified,
        branch: None,
        fused: crate::cascade::fused_seq(d, a),
        output: None,
        absent: (!absent.is_empty()).then_some(absent),
    };
    // A branch's candidate names its branch, and supersedes no other branch's (FS-175).
    let fanned = crate::fanout::width(&a.decl) > 1;
    if fanned {
        publication.branch = Some(a.branch);
    }
    // A different digest supersedes the node's earlier output, and whatever read it is stale, in
    // the same append; an identical one supersedes nothing (FS-137 to FS-139, FS-142).
    let mut records = Vec::new();
    let mut stale = Vec::new();
    if let Some(earlier) = crate::staleness::last_published(d, &a.job, &a.node)?.filter(|e| e != output && !fanned) {
        stale = crate::staleness::readers(d, &a.job, &a.node, &earlier)?;
        records = crate::staleness::superseded(d, &a.job, &a.node, &earlier, output, &stale)?;
        publication.supersedes = Some(earlier);
    }
    // Each named output is superseded on its own, and only its readers are stale (FS-674).
    let mut publications = vec![publication.record()];
    for (n, l) in &named {
        let mut p = Publication {
            attempt: a.id.clone(),
            node: a.node.clone(),
            artifact: n.digest.clone(),
            checks: n.checks.clone(),
            supersedes: None,
            labels: Some(l.to_json()),
            declassified: None,
            branch: fanned.then_some(a.branch),
            fused: None,
            output: Some(n.name.clone()),
            absent: None,
        };
        if let Some(earlier) = crate::staleness::last_published_output(d, &a.job, &a.node, &n.name)?.filter(|e| *e != n.digest && !fanned) {
            let more: Vec<_> = crate::staleness::readers_of(d, &a.job, &a.node, Some(&n.name), &earlier)?
                .into_iter()
                .filter(|r| !stale.iter().any(|s| s.node == r.node))
                .collect();
            records.extend(crate::staleness::superseded_output(d, &a.job, &a.node, Some(&n.name), &earlier, &n.digest, &more)?);
            stale.extend(more);
            p.supersedes = Some(earlier);
        }
        publications.push(p.record());
    }
    publications.extend(records);
    runner::end(d, a, Ending::success(publications)).await;
    // An attempt ended before this, its node cancelled, published nothing: nothing follows it
    // (FS-726).
    if d.db.seq_of(&a.job, Publication::KIND, "attempt", &a.id).map_err(|e| e.to_string())?.is_none() {
        return Err(STOPPED.into());
    }
    d.seams.published(&a.job, &a.job_name, &a.node, 3);
    crate::staleness::stop_running(d, &stale).await;
    // The job's contract decides the result node's output before anything that reads it starts, so
    // that a job discharged by it stops what still runs (FS-262).
    crate::acceptance::after_publication(d, a, output).await;
    runner::start_consumers(d, &a.job, &a.node).await;
    Ok(())
}

/// drome's own check of a check node's output (FS-89): a JSON object `{"verdict": "pass" |
/// "fail", "evidence": [...]}` with at least one item of evidence; each item the digest of an
/// artifact the node read, if it read any, and otherwise a non-empty string.
pub fn verdict(output: &[u8], reads: &[String]) -> Found {
    let Ok(v) = serde_json::from_slice::<Value>(output) else {
        return Found::of(vec!["the output is not JSON".into()]);
    };
    let mut errors = Vec::new();
    if !v.is_object() {
        return Found::of(vec!["the output is not a JSON object".into()]);
    }
    if !matches!(v["verdict"].as_str(), Some("pass" | "fail")) {
        errors.push(format!("verdict is {}, not \"pass\" or \"fail\"", v["verdict"]));
    }
    match v["evidence"].as_array() {
        None => errors.push("evidence is not a list".into()),
        Some(items) if items.is_empty() => errors.push("evidence is empty: a verdict gives at least one item".into()),
        Some(items) => {
            for (i, item) in items.iter().enumerate() {
                match item.as_str() {
                    Some(s) if !reads.is_empty() && !reads.iter().any(|r| r == s) => {
                        errors.push(format!("evidence/{i}: {s} is not the digest of an artifact the node read"))
                    }
                    Some(s) if s.is_empty() => errors.push(format!("evidence/{i} is empty")),
                    Some(_) => {}
                    None => errors.push(format!("evidence/{i} is not a string")),
                }
            }
        }
    }
    Found::of(errors)
}

/// The contract's schema, checked by drome itself. An output that is JSON is checked as that
/// value; any other — an agent's final answer is text — as the JSON string of its text, so the
/// least schema, `{}`, passes every output.
pub fn check_schema(schema: &Value, output: &[u8]) -> Found {
    let validator = match jsonschema::validator_for(schema) {
        Ok(v) => v,
        Err(e) => {
            let report = canon::to_vec(&json!({"result": "error", "errors": [format!("the schema cannot be compiled: {e}")]}));
            return Found { result: "error", report };
        }
    };
    let v = serde_json::from_slice::<Value>(output).unwrap_or_else(|_| Value::String(String::from_utf8_lossy(output).into_owned()));
    Found::of(
        validator
            .iter_errors(&v)
            .map(|e| {
                let at = e.instance_path.to_string();
                format!("{}: {e}", if at.is_empty() { "/" } else { &at })
            })
            .collect(),
    )
}

/// A Check's result from its exit status (FS-366): 0 pass, 1 fail, 2 undecided, anything else
/// an error.
pub fn result_of(status: u32) -> &'static str {
    match status {
        0 => "pass",
        1 => "fail",
        2 => "undecided",
        _ => "error",
    }
}

/// Runs a Check over the output in a unit of its own, and returns what it found and the unit it
/// ran in. What it writes to stdout is its report; stderr goes to drome's log. `output` is the
/// digest of what it judges, which it is given as the stored file, never read whole (FS-549).
pub(crate) async fn run_check(d: &Arc<Drome>, a: &Arc<Attempt>, check: &Resolved, output: &str) -> (Found, String) {
    run_check_of(d, a, check, output, false).await
}

/// `run_check`, and with `stop`, for the contract of an attempt that handed its output over: once
/// the attempt has ended, the Check waits for nothing more, its unit is not started, or is stopped
/// and removed, and what it found is an error nothing records (FS-725).
async fn run_check_of(d: &Arc<Drome>, a: &Arc<Attempt>, check: &Resolved, output: &str, stop: bool) -> (Found, String) {
    // A built-in Check runs in drome, as the schema does: no unit, no image; its detail is one
    // line, `pass` or the reason it failed (8.3, FS-430).
    if let Some(name) = crate::defaults::built_in_name(&check.name) {
        // Read from the stored file as a stream, never whole (7.10, FS-727).
        let checked = match d.store.file(output).ok().flatten() {
            Some((file, _)) => {
                let name = name.to_string();
                tokio::task::spawn_blocking(move || crate::defaults::check_stored(&name, &file)).await.unwrap_or_else(|e| Err(e.to_string()))
            }
            None => crate::defaults::check(name, b""),
        };
        let found = match checked {
            Ok(()) => Found { result: "pass", report: b"pass".to_vec() },
            Err(why) => Found { result: "fail", report: why.into_bytes() },
        };
        return (found, crate::defaults::RESERVED.to_string());
    }
    // A Check that names a call is judged by that call, which drome makes itself, with no unit
    // (12.1, FS-948).
    if crate::judging::declares(&check.spec) {
        // On the heap: the call's future is a direct call's, and deep.
        return Box::pin(crate::judging::run(d, a, check, output, stop)).await;
    }
    in_unit(d, a, check, Judged::Output(output), stop).await
}

/// What a Check's unit is given to judge: an output, by its digest, for the program a Check
/// `runs`; or the answers a judging call gave, as the lines of `answers.jsonl`, for its judge
/// program (12.1, FS-950).
pub(crate) enum Judged<'a> {
    Output(&'a str),
    Answers(&'a [u8]),
}

/// Runs a Check's program in a unit of its own, holding what the Check's `resources` declare:
/// what it found, and the unit it ran in.
pub(crate) async fn in_unit(d: &Arc<Drome>, a: &Arc<Attempt>, check: &Resolved, judged: Judged<'_>, stop: bool) -> (Found, String) {
    let unit =format!("{}-k{:04x}", a.id, rand::random::<u16>());
    let taken = take_resources(d, &a.id, &a.policy.spec, check, &unit, stop.then_some(&**a)).await;
    let found = match &taken {
        Err(e) => Err(e.clone()),
        Ok(given) => try_run_check(d, a, check, &judged, &unit, given.as_ref(), stop).await,
    };
    // A Check that a clean stop cut off, refused or whose unit it removed, found nothing: nothing
    // is recorded, and drome exits meanwhile (issue #134).
    if d.made.is_stopping() {
        std::future::pending::<()>().await;
    }
    // What it held is free again once its unit is removed (7.3).
    if d.ledger.lock().unwrap().remove(&unit).is_some() {
        crate::claims::wake(d);
    }
    let found = match found {
        Ok(found) => found,
        Err(e) => {
            d.log(format!("{}: the Check {}@{} could not run in {unit}: {e}", a.id, check.name, check.version));
            Found { result: "error", report: format!("the check could not run: {e}").into_bytes() }
        }
    };
    let _ = std::fs::remove_dir_all(d.state.join("checks").join(&unit));
    let _ = std::fs::remove_dir_all(d.state.join("units").join(&unit));
    (found, unit)
}

/// The stored artifact `digest` put at `file`, which a Check's unit reads: linked to the store's
/// file, which never changes, or copied in a stream where it cannot be linked.
fn place_output(d: &Drome, digest: &str, file: &std::path::Path) -> std::io::Result<()> {
    let (stored, _) = d
        .store
        .file(digest)?
        .ok_or_else(|| std::io::Error::new(std::io::ErrorKind::NotFound, format!("{digest} is not in the store")))?;
    if std::fs::hard_link(&stored, file).is_err() {
        std::fs::copy(&stored, file)?;
        std::fs::set_permissions(file, std::fs::Permissions::from_mode(0o444))?;
    }
    Ok(())
}

/// How often a Check waiting for its resources looks again.
const RESOURCE_POLL: std::time::Duration = std::time::Duration::from_millis(250);

/// A Check that declares `resources` takes them from the ledger for `unit`, all at once, before
/// its unit is created (7.3): it waits while they are busy, and past its wait — the job's
/// policy's `resourceWaitSeconds` — it does not run, an error. None for a Check declaring none,
/// which has a unit's fixed limits and takes nothing. It stops waiting once `stop` has ended.
async fn take_resources(
    d: &Arc<Drome>,
    attempt: &str,
    policy: &Value,
    check: &Resolved,
    unit: &str,
    stop: Option<&Attempt>,
) -> Result<Option<crate::resources::Given>, String> {
    let resources = &check.spec["resources"];
    if !crate::resources::declares(resources) {
        return Ok(None);
    }
    let wait = crate::resources::wait_of(resources, policy).unwrap_or(0);
    let until = crate::db::clock() + std::time::Duration::from_secs(wait);
    let mut logged = false;
    loop {
        {
            let mut ledger = d.ledger.lock().unwrap();
            let mut held = d.db.held_resources().map_err(|e| e.to_string())?;
            held.extend(ledger.values().cloned());
            let given = crate::resources::plan(&d.inventory, &held, resources);
            if crate::resources::fits(&d.inventory, &held, &given) {
                ledger.insert(unit.to_string(), given.clone());
                return Ok(Some(given));
            }
        }
        if stop.is_some_and(|a| a.is_ended()) {
            return Err(STOPPED.into());
        }
        if crate::db::clock() >= until {
            return Err(format!("its resources, {}, were not free within its wait of {wait} s", crate::resources::wanted(resources)));
        }
        if !logged {
            d.log(format!("{attempt}: the Check {}@{} waits for {}", check.name, check.version, crate::resources::wanted(resources)));
            logged = true;
        }
        tokio::time::sleep(RESOURCE_POLL).await;
    }
}

async fn try_run_check(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    check: &Resolved,
    judged: &Judged<'_>,
    unit: &str,
    given: Option<&crate::resources::Given>,
    stop: bool,
) -> Result<Found, String> {
    // The program a Check runs, or the one that judges its call's answers (FS-950).
    let runs = match judged {
        Judged::Output(_) => &check.spec["runs"],
        Judged::Answers(_) => &check.spec["judge"]["program"],
    };
    let image_name = runs["image"].as_str().ok_or("the Check names no image")?;
    let image = d.ctrd.unpacked(image_name).await?;
    // Its image proven on each GPU it holds before its unit exists, as a program node's (7.6): a
    // pair that failed runs no unit, an error naming it.
    if let Some(given) = given
        && let Some(reason) = crate::gpu_probes::prove(d, a, image_name, &image, given).await?
    {
        return Err(reason);
    }
    let command: Vec<String> = runs["command"].as_array().into_iter().flatten().filter_map(|c| c.as_str().map(str::to_string)).collect();

    // Its directory, mounted read-only at /run/drome, holds the output alone; a judge program's
    // holds the answers it judges, and no output.
    let dir = d.state.join("checks").join(unit);
    let io = |e: std::io::Error| format!("{}: {e}", dir.display());
    std::fs::create_dir_all(&dir).map_err(io)?;
    std::fs::set_permissions(&dir, std::fs::Permissions::from_mode(0o755)).map_err(io)?;
    let file = match judged {
        Judged::Output(output) => {
            let file = dir.join(crate::units::CHECKED_OUTPUT);
            place_output(d, output, &file).map_err(io)?;
            file
        }
        Judged::Answers(lines) => {
            let file = dir.join(crate::cases::ANSWERS);
            std::fs::write(&file, lines).map_err(io)?;
            std::fs::set_permissions(&file, std::fs::Permissions::from_mode(0o444)).map_err(io)?;
            file
        }
    };
    let what = match judged {
        Judged::Output(output) => output.to_string(),
        Judged::Answers(_) => "its call's answers".to_string(),
    };
    // A Check with cases reads them with drome-input, and writes its files in /run/drome (7.9,
    // FS-710): the folder writable by the unit, with a `bin` folder for drome-input to stand on.
    let cases = if crate::cases::declares(&check.spec) { Some(crate::cases::items(d, &check.spec)?) } else { None };
    if cases.is_some() {
        d.log(format!("{}: the Check {} judges {what}, {} bytes, on its cases", a.id, check.name, std::fs::metadata(&file).map(|m| m.len()).unwrap_or(0)));
        std::fs::set_permissions(&dir, std::fs::Permissions::from_mode(0o777)).map_err(io)?;
        std::fs::create_dir_all(dir.join("bin")).map_err(io)?;
    }

    // Its stdout and stderr come back through FIFOs of their own, kept apart, opened before
    // the task exists, and read while it runs so that a long report cannot block it.
    let fifos = d.state.join("units").join(unit);
    std::fs::create_dir_all(&fifos).map_err(|e| e.to_string())?;
    let (stdout, stderr) = (fifos.join("stdout"), fifos.join("stderr"));
    let out_reader = crate::sandbox::fifo_reader(&stdout).map_err(|e| format!("{}: {e}", stdout.display()))?;
    let err_reader = crate::sandbox::fifo_reader(&stderr).map_err(|e| format!("{}: {e}", stderr.display()))?;

    let mut spec = crate::units::check_spec(unit, &command, &image.config, &dir, &a.profile);
    // With cases: /run/drome writable, the output read-only in it, and drome-input on the PATH,
    // served the cases alone through a socket of the unit's own (7.9, FS-710).
    let mut server = None;
    if let Some(cases) = &cases {
        if let Some(m) = spec["mounts"].as_array_mut() {
            for mount in m.iter_mut().filter(|m| m["destination"] == crate::units::ATTEMPT_MOUNT) {
                mount["options"] = json!(["rbind", "rw", "nosuid", "nodev", "noexec"]);
            }
            // What it judges, read-only in its writable folder: the output, or the answers.
            let name = match judged {
                Judged::Output(_) => crate::units::CHECKED_OUTPUT,
                Judged::Answers(_) => crate::cases::ANSWERS,
            };
            m.push(json!({"destination": format!("{}/{name}", crate::units::ATTEMPT_MOUNT), "type": "bind",
                          "source": file.display().to_string(), "options": ["rbind", "ro", "nosuid", "nodev", "noexec"]}));
        }
        crate::units::give_bin(&mut spec, &d.loop_path);
        server = Some(crate::cases::serve(d, &dir, cases.clone())?);
    }
    // What it declares, it gets exactly, as a program node's unit does (7.3).
    let mut scratch = None;
    if let Some(given) = given {
        crate::resources::write_given(&dir, given)?;
        crate::resources::apply(&mut spec, &d.inventory, given);
        // Its scratch space, at /work, as a program node's: made empty now, removed with its
        // unit, and at once if it fails before its unit is registered (FS-563, fixes-10).
        scratch = crate::scratch::give(&d.state, unit, &mut spec, given)?;
    }
    let image = match &scratch {
        Some(_) => crate::containerd::Image { chain_id: d.ctrd.with_work(&image).await?, ..image },
        None => image,
    };
    // In the register from before its container exists until it is removed, and counted as a
    // creation until its task has started, so that a stop waits for it (issue #134).
    let (creating, mut rootfs) = runner::create_unit(d, unit, &image, &spec, runner::labels(d, a, "check")).await?;
    runner::register_unit(d, a, unit, "check", &image.digest);
    // Registered, its removal removes its scratch space; containerd mounts it with its rootfs.
    if let Some((s, unkept)) = scratch {
        unkept.keep();
        crate::scratch::mount_into(&mut rootfs, &s);
    }
    let started = async {
        d.ctrd.create_task_fifos(unit, rootfs, &stdout, &stderr).await?;
        // The seam hold-unit holds it here, created and not started, until released or drome
        // stops; a stop meanwhile starts nothing.
        let stopped = async {
            tokio::select! { _ = d.made.stopped() => {}, _ = ended(stop, a) => {} }
        };
        d.seams.creating_unit(&a.job, &a.job_name, &a.node, &check.name, stopped).await;
        if d.made.is_stopping() {
            return Err("drome is stopping: the Check's unit is not started".to_string());
        }
        if stop && a.is_ended() {
            return Err(STOPPED.to_string());
        }
        d.ctrd.start_created(unit).await
    };
    if let Err(e) = started.await {
        let _ = runner::remove_unit(d, unit).await;
        return Err(e);
    }
    drop(creating);
    // The shim holds the writing ends once the task exists, so the reads end with it.
    let out = tokio::task::spawn_blocking(move || crate::sandbox::read_to_end(out_reader));
    let err = tokio::task::spawn_blocking(move || crate::sandbox::read_to_end(err_reader));
    // One run-time limit, on the durable clock: its own when it declares one, else CHECK_TIMEOUT
    // (7.12, FS-737). Either stops it as an error (FS-366).
    let limit = given.and_then(|g| g.max_run_seconds).unwrap_or(CHECK_TIMEOUT.as_secs());
    let status = tokio::select! {
        status = d.ctrd.wait(unit, "") => status,
        _ = crate::db::sleep_on_clock(std::time::Duration::from_secs(limit)) => Err(format!("run-time: the check ran past its limit of {limit} s")),
        // Its attempt ended, its node cancelled: its unit is stopped and removed, below (FS-725).
        _ = ended(stop, a) => Err(STOPPED.to_string()),
    };
    // Removing the unit closes its end of the FIFOs, so the reads end even if it did not.
    if let Err(e) = runner::remove_unit(d, unit).await {
        d.log(format!("{}: the Check's unit {unit} could not be removed: {e}", a.id));
    }
    let read = |r: Result<std::io::Result<Vec<u8>>, tokio::task::JoinError>| r.ok().and_then(|r| r.ok()).unwrap_or_default();
    let out = read(out.await);
    let err = read(err.await);
    // Both streams kept, until its result is recorded (1.16, FS-692).
    crate::streams::keep_check(unit, &out, &err);
    if !err.is_empty() {
        d.log(format!("{}: the Check {} in {unit} wrote to stderr: {:?}", a.id, check.name, String::from_utf8_lossy(&err)));
    }
    if let Some(s) = server {
        s.abort();
    }
    // With cases, what it wrote decides, whatever it exited, but for an error; with a judge, the
    // judge (7.9, FS-710, FS-713 to FS-715).
    if let Some(cases) = &cases {
        let outcome = match &status {
            Ok(s) => crate::cases::read_unit(&check.spec, &dir, cases, *s),
            Err(e) => crate::cases::Outcome::Error(e.clone()),
        };
        // An error says what the program printed last, its report (FS-366).
        let outcome = match outcome {
            crate::cases::Outcome::Error(why) if !out.is_empty() => {
                let tail = String::from_utf8_lossy(&out[out.len().saturating_sub(2000)..]).trim().to_string();
                crate::cases::Outcome::Error(format!("{why}; its standard output ends: {tail}"))
            }
            o => o,
        };
        let outcome = crate::cases::judged(d, a, check, outcome, cases, None).await;
        let why = match &outcome {
            crate::cases::Outcome::Error(why) => format!(": {why}"),
            _ => String::new(),
        };
        d.log(format!("{}: the Check {}@{} ran in {unit} on {} cases: {}{why}", a.id, check.name, check.version, cases.len(), outcome.result()));
        let found = Found { result: outcome.result(), report: outcome.report() };
        crate::cases::keep(unit, outcome);
        return Ok(found);
    }
    let status = status?;
    d.log(format!("{}: the Check {}@{} ran in {unit} and exited {status}", a.id, check.name, check.version));
    Ok(Found { result: result_of(status), report: out })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn one_gpu() -> crate::resources::Inventory {
        crate::resources::Inventory {
            cpus: 2,
            cpu_ids: vec![0, 1],
            memory_mib: 1024,
            gpus: vec![crate::resources::Gpu { index: 0, kind: "gpu".into(), devices: vec![], libraries: vec![], backend: None, facts: Default::default() }],
            disk_mib: 0,
            kvm: false,
            kvm_device: None,
        }
    }

    /// 7.3: a Check that declares resources takes them from the ledger before its unit is created,
    /// waits while they are busy, and past the job's policy's wait does not run; one declaring
    /// none takes nothing.
    #[tokio::test]
    async fn a_checks_resources_come_from_the_ledger_and_it_waits_for_them() {
        let dir = tempfile::tempdir().unwrap();
        let d = crate::testing::drome_on(dir.path(), one_gpu());
        let check = Resolved::new("chk", 1, json!({"resources": {"gpus": 1, "memoryMiB": 512}}));
        let bare = Resolved::new("bare", 1, json!({}));
        let policy = json!({"resourceWaitSeconds": 1});
        assert_eq!(take_resources(&d, "a1", &policy, &bare, "k0", None).await, Ok(None));
        let first = take_resources(&d, "a1", &policy, &check, "k1", None).await.unwrap().unwrap();
        assert_eq!((first.gpus.len(), first.memory_mib), (1, Some(512)));
        assert!(d.ledger.lock().unwrap().contains_key("k1"));
        // The GPU is held: past its wait, a second does not run.
        let err = take_resources(&d, "a2", &policy, &check, "k2", None).await.unwrap_err();
        assert!(err.contains("within its wait of 1 s"), "{err}");
        assert!(!d.ledger.lock().unwrap().contains_key("k2"));
        // Freed while it waits, it takes it.
        let freer = {
            let d = d.clone();
            tokio::spawn(async move {
                tokio::time::sleep(Duration::from_millis(300)).await;
                d.ledger.lock().unwrap().remove("k1");
            })
        };
        let second = take_resources(&d, "a2", &json!({"resourceWaitSeconds": 30}), &check, "k2", None).await.unwrap().unwrap();
        freer.await.unwrap();
        assert_eq!(second.gpus[0].index, 0);
        assert_eq!(d.ledger.lock().unwrap().keys().collect::<Vec<_>>(), vec!["k2"]);
    }

    #[test]
    fn a_schema_passes_what_it_describes_and_fails_the_rest() {
        let schema = json!({"type": "object", "required": ["answer"]});
        assert_eq!(check_schema(&schema, br#"{"answer": 42}"#).result, "pass");
        let wrong = check_schema(&schema, br#"{"wrong": 1}"#);
        assert_eq!(wrong.result, "fail");
        let report: Value = serde_json::from_slice(&wrong.report).unwrap();
        assert!(report["errors"][0].as_str().unwrap().contains("answer"), "{report}");
        assert_eq!(check_schema(&schema, b"not json").result, "fail");
        assert_eq!(check_schema(&json!({}), br#""anything""#).result, "pass");
        // An agent's answer, text, is checked as a string.
        assert_eq!(check_schema(&json!({}), b"output of n1").result, "pass");
        assert_eq!(check_schema(&json!({"type": "string"}), b"output of n1").result, "pass");
        assert_eq!(check_schema(&json!({"type": 12}), b"{}").result, "error");
    }

    #[test]
    fn a_verdict_needs_evidence() {
        assert_eq!(verdict(br#"{"verdict": "pass", "evidence": ["ref-1"]}"#, &[]).result, "pass");
        assert_eq!(verdict(br#"{"verdict": "fail", "evidence": ["ref-1"]}"#, &[]).result, "pass");
        assert_eq!(verdict(br#"{"verdict": "pass", "evidence": []}"#, &[]).result, "fail");
        assert_eq!(verdict(br#""looks fine to me""#, &[]).result, "fail");
        assert_eq!(verdict(br#"{"verdict": "maybe", "evidence": ["x"]}"#, &[]).result, "fail");
        assert_eq!(verdict(br#"{"verdict": "pass", "evidence": [""]}"#, &[]).result, "fail");
    }

    #[test]
    fn a_check_node_that_read_cites_what_it_read() {
        let read = vec!["d".repeat(64)];
        let cites = format!(r#"{{"verdict": "pass", "evidence": ["{}"]}}"#, "d".repeat(64));
        assert_eq!(verdict(cites.as_bytes(), &read).result, "pass");
        assert_eq!(verdict(br#"{"verdict": "pass", "evidence": ["ref-1"]}"#, &read).result, "fail");
    }

    #[test]
    fn a_checks_exit_status_is_its_result() {
        assert_eq!([0, 1, 2, 3, 137].map(result_of), ["pass", "fail", "undecided", "error", "error"]);
    }
}
