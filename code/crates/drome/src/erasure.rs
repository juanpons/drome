// SPDX-License-Identifier: Apache-2.0

//! Erasure and release (ARCHITECTURE.md, "Erasure", "drome's API, from area 6.5"; FS-313 to
//! FS-318).
//!
//! - **What an erasure reaches.** Every stored artifact whose current labels are private to the
//!   principal, alone or among several, in every project: the labels are per digest, so whatever
//!   the store holds under such a digest goes, the strict side. An artifact a declassify node
//!   released no longer names the principal, and is kept (FS-314). And the detail of every call
//!   that handled one: whose catalogue entry is private to the principal, or whose records name
//!   an artifact the erasure reaches (FS-313).
//! - **The record is never rewritten** (FS-315): one `erasure` row, and an `erased` record
//!   appended to every job it touched, in one transaction; then the bytes leave the store and the
//!   detail trees. A stop between the two leaves bytes no reference resolves to, and every start
//!   removes them again.
//! - **A host that is unavailable** keeps its detail: the erasure names it in `notReached`, and
//!   the sweep deletes it when the host returns, and at every start (FS-314).
//! - **A release** is a delivered result; the principals its lineage reaches are its labels',
//!   what each declassification lowered out of them, and those of everything it read, back to
//!   the first (FS-318). And every act that may have reached the world — settled, or closed
//!   `unknown` — releases what its attempt had read before its intent; a compensation, what its
//!   act released and the act's result; a notification carrying a question's text, the question's
//!   labels (FS-389, OQ-19). Computed when read, from the logs: no index.
use std::collections::{BTreeMap, BTreeSet, HashSet};

use serde_json::{Value, json};

use crate::Drome;
use crate::db::{ErasedOfJob, ErasureRow};
use crate::labels::Labels;
use crate::records::{Abandoned, AttemptStarted, Catalogue, Closing, Discharged, Intent, Kind, Publication, Read, Settlement};

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// One erasure or sweep at a time, so that two never take the same detail for theirs.
static ERASING: std::sync::Mutex<()> = std::sync::Mutex::new(());

/// The records that name a call, and what the call sent and received.
const CALL_KINDS: &[&str] = &["intent", "settlement", "response", "closing", "catalogue"];

pub fn private_to(labels: &Labels, principal: &str) -> bool {
    labels.level == "private" && labels.principals.contains(principal)
}

/// Every digest `value` names, at any depth.
pub fn digests_in(value: &Value, out: &mut BTreeSet<String>) {
    match value {
        Value::String(s) if crate::canon::is_digest(s) => {
            out.insert(s.clone());
        }
        Value::Array(items) => items.iter().for_each(|v| digests_in(v, out)),
        Value::Object(fields) => fields.values().for_each(|v| digests_in(v, out)),
        _ => {}
    }
}

/// The detail of one call, as its catalogue entry names it.
struct Entry {
    job: String,
    catalogue: Catalogue,
}

/// Erases `principal`, as the owner `by` asked (FS-313 to FS-317). Returns the erasure.
pub fn erase(d: &Drome, principal: &str, by: &str) -> Result<ErasureRow, String> {
    let _one = ERASING.lock().unwrap_or_else(|e| e.into_inner());
    // Every stored artifact whose labels name the principal, that no earlier erasure took.
    let mut artifacts = BTreeSet::new();
    for (digest, labels) in d.db.labelled().map_err(err)? {
        let Some(labels) = serde_json::from_str::<Value>(&labels).ok().and_then(|v| Labels::parse(&v)) else { continue };
        if private_to(&labels, principal) && d.db.erased_artifact(&digest).map_err(err)?.is_none() {
            artifacts.insert(digest);
        }
    }
    // Every call that handled one, and where its detail is.
    let mut handled = HashSet::new();
    let mut entries = Vec::new();
    for (job, kind, body) in d.db.records_of_kinds(CALL_KINDS).map_err(err)? {
        let Some(call) = body["call"].as_str().map(str::to_string) else { continue };
        if kind == Catalogue::KIND {
            let Ok(c) = serde_json::from_value::<Catalogue>(body) else { continue };
            if Labels::parse(&c.labels).is_some_and(|l| private_to(&l, principal)) {
                handled.insert((job.clone(), call));
            }
            entries.push(Entry { job, catalogue: c });
            continue;
        }
        let mut named = BTreeSet::new();
        digests_in(&body, &mut named);
        if named.iter().any(|x| artifacts.contains(x)) {
            handled.insert((job, call));
        }
    }
    let mut jobs: BTreeMap<String, ErasedOfJob> = BTreeMap::new();
    let mut reached_detail = Vec::new();
    let mut not_reached: BTreeMap<String, Vec<Value>> = BTreeMap::new();
    let mut deleting = Vec::new();
    for e in entries {
        let c = &e.catalogue;
        if !handled.contains(&(e.job.clone(), c.call.clone())) || d.db.erased_detail(&e.job, &c.call).map_err(err)?.is_some() {
            continue;
        }
        if d.seams.host_unavailable(&c.host) {
            not_reached.entry(c.host.clone()).or_default().push(json!({"job": e.job, "call": c.call}));
            continue;
        }
        reached_detail.push(json!({"job": e.job, "call": c.call, "host": c.host}));
        jobs.entry(e.job.clone()).or_default().detail.push(json!({"call": c.call, "host": c.host}));
        deleting.push(e);
    }
    for digest in &artifacts {
        for job in d.db.jobs_holding(digest).map_err(err)? {
            jobs.entry(job).or_default().artifacts.push(digest.clone());
        }
    }
    let hosts_not_reached = not_reached.len();
    let reached = json!({"artifacts": artifacts, "detail": reached_detail});
    let not_reached: Vec<Value> = not_reached.into_iter().map(|(host, entries)| json!({"host": host, "entries": entries})).collect();
    let id = d.db.erase(principal, by, &reached, &json!(not_reached), &jobs).map_err(err)?;
    // The record is made: now the payloads go.
    for digest in &artifacts {
        d.store.remove(digest).map_err(err)?;
    }
    for e in &deleting {
        d.details.remove(&e.catalogue.reference, &e.job, &e.catalogue.call).map_err(err)?;
    }
    // Written text read back before is gone now too (OQ-22).
    d.db.forget_texts();
    d.log(format!(
        "erasure {id} of {principal}, by {by}: {} artifacts, the detail of {} calls, {hosts_not_reached} hosts not reached",
        artifacts.len(),
        deleting.len(),
    ));
    d.db.erasure(id).map_err(err)?.ok_or_else(|| format!("erasure {id} is not recorded"))
}

/// Deletes what every erasure left on `host` while it was unavailable, and records it (FS-314).
/// Nothing, while it still is.
pub fn sweep(d: &Drome, host: &str) -> Result<(), String> {
    let _one = ERASING.lock().unwrap_or_else(|e| e.into_inner());
    if d.seams.host_unavailable(host) {
        return Ok(());
    }
    for e in d.db.erasures().map_err(err)? {
        let on: Vec<&Value> = e.not_reached.as_array().into_iter().flatten().filter(|h| h["host"] == host).collect();
        if on.is_empty() {
            continue;
        }
        let mut jobs: BTreeMap<String, ErasedOfJob> = BTreeMap::new();
        for entry in on.iter().flat_map(|h| h["entries"].as_array().into_iter().flatten()) {
            let (Some(job), Some(call)) = (entry["job"].as_str(), entry["call"].as_str()) else { continue };
            if let Some(c) = d.db.catalogue(job, call).map_err(err)? {
                d.details.remove(&c.reference, job, call).map_err(err)?;
            }
            jobs.entry(job.into()).or_default().detail.push(json!({"call": call, "host": host}));
        }
        d.db.swept(e.id, host, &jobs).map_err(err)?;
        d.log(format!("erasure {}: swept the detail it could not reach on {host}", e.id));
    }
    Ok(())
}

/// At every start: what a stop left of what was erased goes again, and each host an erasure could
/// not reach that is available now is swept.
pub fn recover(d: &Drome) -> Result<(), String> {
    let (digests, calls) = d.db.erased_all().map_err(err)?;
    for digest in digests {
        d.store.remove(&digest).map_err(err)?;
    }
    // So do the payloads a Dataset's deletion removed that nothing holds again (5.22, FS-636).
    for digest in d.db.dataset_erased_all().map_err(err)? {
        d.store.remove(&digest).map_err(err)?;
    }
    for (job, call) in calls {
        if let Some(c) = d.db.catalogue(&job, &call).map_err(err)? {
            if !d.seams.host_unavailable(&c.host) {
                d.details.remove(&c.reference, &job, &call).map_err(err)?;
            }
        }
    }
    let hosts: BTreeSet<String> = d
        .db
        .erasures()
        .map_err(err)?
        .iter()
        .flat_map(|e| e.not_reached.as_array().cloned().unwrap_or_default())
        .filter_map(|h| h["host"].as_str().map(str::to_string))
        .collect();
    for host in hosts {
        sweep(d, &host)?;
    }
    Ok(())
}

/// The erasure, as a reference to what it removed resolves to: `{"erasure", "principal", "at",
/// "by"}`.
pub fn resolved(e: &ErasureRow) -> Value {
    json!({"erasure": e.id, "principal": e.principal, "at": e.at, "by": e.by})
}

/// The erasure an artifact resolves to, if one removed it.
pub fn of_artifact(d: &Drome, digest: &str) -> Result<Option<ErasureRow>, String> {
    match d.db.erased_artifact(digest).map_err(err)? {
        Some(id) => d.db.erasure(id).map_err(err),
        None => Ok(None),
    }
}

/// The erasure a call's detail resolves to, if one deleted it.
pub fn of_detail(d: &Drome, job: &str, call: &str) -> Result<Option<ErasureRow>, String> {
    match d.db.erased_detail(job, call).map_err(err)? {
        Some(id) => d.db.erasure(id).map_err(err),
        None => Ok(None),
    }
}

/// The principals `digest`'s lineage reaches: its labels', what a declassification lowered out of
/// them, and those of everything the attempt that published it read, back to the first.
pub fn principals_reached(d: &Drome, digest: &str) -> Result<BTreeSet<String>, String> {
    let mut out = BTreeSet::new();
    let mut seen = HashSet::new();
    let mut next = vec![digest.to_string()];
    while let Some(digest) = next.pop() {
        if !seen.insert(digest.clone()) {
            continue;
        }
        if let Some(l) = crate::labels::of(&d.db, &digest)?.filter(|l| l.level == "private") {
            out.extend(l.principals);
        }
        for (job, _, body) in d.db.publications_of(&digest).map_err(err)? {
            let Ok(p) = serde_json::from_value::<Publication>(body) else { continue };
            if let Some(from) = p.declassified.as_ref().and_then(|x| Labels::parse(&x["from"])).filter(|l| l.level == "private") {
                out.extend(from.principals);
            }
            for (_, _, r) in d.db.records_where(&job, Read::KIND, "attempt", &p.attempt).map_err(err)? {
                if let Ok(r) = serde_json::from_value::<Read>(r) {
                    next.push(r.artifact);
                }
            }
        }
    }
    Ok(out)
}

/// Every release whose lineage reaches `principal` (FS-318, FS-389), ordered by `at`: each
/// delivered result, `via` `result`, and each act, compensation and notification that released
/// it, `via` `act` or `notification`.
pub fn releases(d: &Drome, principal: &str) -> Result<Vec<Value>, String> {
    let mut out = results(d, principal)?;
    for job in d.db.acting_jobs().map_err(err)? {
        for r in acts_of(d, &job)? {
            if r.principals.contains(principal) {
                out.push(r.entry(d)?);
            }
        }
    }
    // A missing time sorts first; ISO times sort as they read.
    out.sort_by(|a, b| a["at"].as_str().cmp(&b["at"].as_str()));
    Ok(out)
}

/// One call that released what it carried (OQ-19): what it reached, and its entry's fields.
struct Released {
    via: &'static str,
    job: String,
    call: String,
    tool: String,
    arguments: String,
    outcome: &'static str,
    at: String,
    labels: Labels,
    principals: BTreeSet<String>,
    question: Option<String>,
}

impl Released {
    fn entry(&self, d: &Drome) -> Result<Value, String> {
        let erased = d.db.erased_artifact(&self.arguments).map_err(err)?.is_some();
        let mut e = json!({
            "via": self.via, "digest": self.arguments, "job": self.job, "call": self.call, "tool": self.tool,
            "outcome": self.outcome, "at": self.at, "labels": self.labels.to_json(), "erased": erased,
        });
        if let Some(q) = &self.question {
            e["question"] = json!(q);
        }
        Ok(e)
    }
}

/// What an intent was, for the release query.
enum Made {
    /// An attempt's act: what the attempt had read when it was recorded, and its node.
    Act { read: BTreeSet<String>, node: String },
    /// drome's compensation of the act `compensates`.
    Compensation { compensates: String },
    /// drome's notification for `question`.
    Notification { question: String },
}

struct Intended {
    made: Made,
    tool: String,
    arguments: String,
}

/// How a call ended, if it may have reached the world: settled, or closed `unknown` (FS-6).
struct Ended {
    outcome: &'static str,
    at: String,
    output: Option<String>,
}

/// Every act, compensation and notification of `job` that released something, read from its log
/// in one pass: what each attempt had read is followed record by record, so an act's is what
/// preceded its intent (ARCHITECTURE.md, "drome's API, from area 6.5, for OQ-19").
fn acts_of(d: &Drome, job: &str) -> Result<Vec<Released>, String> {
    let mut read: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
    // Tool calls an attempt made, whose results it receives.
    let mut made_by: BTreeMap<String, String> = BTreeMap::new();
    let mut intended: Vec<(String, Intended)> = Vec::new();
    let mut ended: BTreeMap<String, Ended> = BTreeMap::new();
    for r in d.db.records(job, 0).map_err(err)? {
        let Ok(b) = serde_json::from_str::<Value>(&r.body) else { continue };
        let call = b["call"].as_str().unwrap_or_default().to_string();
        match r.kind.as_str() {
            // An attempt started on an answer starts with what the attempt that asked had read
            // (FS-723).
            AttemptStarted::KIND => {
                if let (Some(attempt), Some(after)) = (b["attempt"].as_str(), crate::labels::answered_after(&b)) {
                    let had = read.get(after).cloned().unwrap_or_default();
                    read.entry(attempt.into()).or_default().extend(had);
                }
            }
            Read::KIND => {
                let how = b["as"].as_str().unwrap_or_default();
                if let (Some(attempt), Some(artifact)) = (b["attempt"].as_str(), b["artifact"].as_str()) {
                    if crate::labels::READ_AS.contains(&how) {
                        read.entry(attempt.into()).or_default().insert(artifact.into());
                    }
                }
            }
            Intent::KIND => {
                if b["target"]["kind"] != "tool" {
                    continue;
                }
                let attempt = b["attempt"].as_str().unwrap_or_default();
                let by_drome = b["by"] == "drome";
                if !attempt.is_empty() && !by_drome {
                    made_by.insert(call.clone(), attempt.to_string());
                }
                // drome's own tools are unversioned, and are not releases: what they carry stays
                // in drome, read and erased as any artifact of where it went.
                let Some(version) = b["target"]["version"].as_u64() else { continue };
                let made = if let (true, Some(q)) = (by_drome, b["question"].as_str()) {
                    Made::Notification { question: q.into() }
                } else if let (true, Some(act)) = (by_drome, b["compensates"].as_str()) {
                    Made::Compensation { compensates: act.into() }
                } else if b["class"] == "acts" && !attempt.is_empty() && !by_drome {
                    let node = b["identity"]["node"].as_str().unwrap_or_default().to_string();
                    Made::Act { read: read.get(attempt).cloned().unwrap_or_default(), node }
                } else {
                    continue;
                };
                let tool = format!("{}@{version}", b["target"]["name"].as_str().unwrap_or_default());
                let arguments = b["arguments"].as_str().unwrap_or_default().to_string();
                intended.push((call, Intended { made, tool, arguments }));
            }
            Settlement::KIND => {
                let output = b["output"].as_str().map(str::to_string);
                if let (Some(attempt), Some(o)) = (made_by.get(&call), &output) {
                    read.entry(attempt.clone()).or_default().insert(o.clone());
                }
                // An act drome refused at the act made nothing.
                if b["refused"].is_null() {
                    ended.entry(call).or_insert(Ended { outcome: "settled", at: r.at, output });
                }
            }
            Closing::KIND if b["outcome"] == "unknown" => {
                ended.entry(call).or_insert(Ended { outcome: "unknown", at: r.at, output: None });
            }
            _ => {}
        }
    }
    // What each act released, for its compensation's sake: its labels and principals.
    let mut of_act: BTreeMap<String, (Labels, BTreeSet<String>)> = BTreeMap::new();
    let mut out = Vec::new();
    for (call, i) in &intended {
        let reached = match &i.made {
            Made::Act { read, node } => {
                // A node created at run time starts with what its creator had read (FS-235).
                let mut labels = crate::growth::inherited(d, job, node)?.unwrap_or_else(Labels::public);
                let mut principals = private_principals(&labels);
                for digest in read {
                    if let Some(l) = crate::labels::of(&d.db, digest)? {
                        labels = labels.join(&l);
                    }
                    principals.extend(principals_reached(d, digest)?);
                }
                of_act.insert(call.clone(), (labels.clone(), principals.clone()));
                Some((labels, principals, None))
            }
            Made::Compensation { compensates } => {
                // It sends the act's arguments and its settled result.
                let (mut labels, mut principals) = of_act.get(compensates).cloned().unwrap_or_else(|| (Labels::public(), BTreeSet::new()));
                if let Some(result) = ended.get(compensates).and_then(|e| e.output.as_deref()) {
                    if let Some(l) = crate::labels::of(&d.db, result)? {
                        labels = labels.join(&l);
                    }
                    principals.extend(principals_reached(d, result)?);
                }
                Some((labels, principals, None))
            }
            Made::Notification { question } => notified(d, job, question, &i.arguments)?.map(|(l, p)| (l, p, Some(question.clone()))),
        };
        let (Some((labels, principals, question)), Some(end)) = (reached, ended.get(call)) else { continue };
        out.push(Released {
            via: if question.is_some() { "notification" } else { "act" },
            job: job.into(),
            call: call.clone(),
            tool: i.tool.clone(),
            arguments: i.arguments.clone(),
            outcome: end.outcome,
            at: end.at.clone(),
            labels,
            principals,
            question,
        });
    }
    Ok(out)
}

/// What a notification for `question` released, if its arguments carried the question's text:
/// the question's labels, and the principals they and its text's lineage name (FS-221, OQ-22).
fn notified(d: &Drome, job: &str, question: &str, arguments: &str) -> Result<Option<(Labels, BTreeSet<String>)>, String> {
    let sent = d.store.get(arguments).map_err(err)?.and_then(|b| serde_json::from_slice::<Value>(&b).ok());
    if sent.is_none_or(|s| s.get("needed").is_none()) {
        return Ok(None);
    }
    let record = crate::questions::record_of(d, job, question)?.unwrap_or(Value::Null);
    let labels = crate::questions::labels_of(&record);
    let mut principals = private_principals(&labels);
    if let Some(text) = record[crate::texts::TEXT].as_str() {
        principals.extend(principals_reached(d, text)?);
    }
    Ok(Some((labels, principals)))
}

fn private_principals(l: &Labels) -> BTreeSet<String> {
    if l.level == "private" { l.principals.iter().cloned().collect() } else { BTreeSet::new() }
}

/// Every delivered result whose lineage reaches `principal` (FS-318): `{"via", "digest", "job",
/// "at", "labels", "erased"}`.
fn results(d: &Drome, principal: &str) -> Result<Vec<Value>, String> {
    let mut out = Vec::new();
    for job in d.db.delivering_jobs().map_err(err)? {
        let Some(delivered) = crate::stopper::delivery(d, &job)? else { continue };
        let Some(digest) = delivered["artifact"].as_str() else { continue };
        if !principals_reached(d, digest)?.contains(principal) {
            continue;
        }
        let kind = if delivered["state"] == "discharged" { Discharged::KIND } else { Abandoned::KIND };
        let at = d.db.records_of(&job, kind).map_err(err)?.first().map(|(_, at, _)| at.clone());
        let labels = crate::labels::of(&d.db, digest)?.map(|l| l.to_json());
        let erased = d.db.erased_artifact(digest).map_err(err)?.is_some();
        out.push(json!({"via": "result", "digest": digest, "job": job, "at": at, "labels": labels, "erased": erased}));
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::records::Read as ReadRecord;
    use proptest::prelude::*;

    fn labels(level: &str, principals: &[&str]) -> Labels {
        Labels { level: level.into(), principals: principals.iter().map(|p| p.to_string()).collect(), uses: BTreeSet::new(), untrusted: false }
    }

    /// Stores `data` labelled `l`, and records `job` reading it.
    fn held(d: &Drome, job: &str, data: &[u8], l: &Labels) -> String {
        let digest = d.store.put(data).unwrap();
        crate::labels::record(&d.db, &digest, l).unwrap();
        let read = ReadRecord { attempt: format!("{job}-n1-1"), artifact: digest.clone(), read_as: "input".into(), produced_by: None, reused: None };
        d.db.append(job, "", &[read.record()]).unwrap();
        digest
    }

    /// A call of `job` whose detail lives on `host`, its catalogue entry labelled `l`.
    fn called(d: &Drome, job: &str, call: &str, host: &str, l: &Labels) -> String {
        let (reference, digest) = d.details.write(host, job, call, &[json!({"returned": "what the tool said"})]).unwrap();
        let c = Catalogue { call: call.into(), reference: reference.clone(), digest, host: host.into(), labels: l.to_json() };
        d.db.append(job, "", &[c.record()]).unwrap();
        reference
    }

    #[test]
    fn an_erasure_removes_what_carries_the_label_and_leaves_the_log_whole() {
        let dir = tempfile::tempdir().unwrap();
        let rt = tokio::runtime::Runtime::new().unwrap();
        let _rt = rt.enter();
        let d = crate::testing::drome(dir.path());
        let mine = held(&d, "j1", b"mine", &labels("private", &["p-4711"]));
        let both = held(&d, "j1", b"both", &labels("private", &["p-1", "p-4711"]));
        let other = held(&d, "j1", b"other", &labels("private", &["p-1"]));
        let released = held(&d, "j2", b"released", &labels("internal", &[]));
        let reference = called(&d, "j1", "c1", &d.host, &labels("private", &["p-4711"]));
        let kept = called(&d, "j2", "c1", &d.host, &labels("internal", &[]));
        let before = d.db.records("j1", 0).unwrap();

        let e = erase(&d, "p-4711", crate::testing::OWNER).unwrap();
        assert_eq!(e.reached["artifacts"], json!(BTreeSet::from([mine.clone(), both.clone()])));
        assert_eq!(e.reached["detail"], json!([{"job": "j1", "call": "c1", "host": d.host}]));
        assert_eq!(e.not_reached, json!([]));
        for gone in [&mine, &both] {
            assert_eq!(d.store.get(gone).unwrap(), None);
            assert_eq!(of_artifact(&d, gone).unwrap().map(|x| x.id), Some(e.id));
        }
        for kept in [&other, &released] {
            assert!(d.store.get(kept).unwrap().is_some());
            assert!(of_artifact(&d, kept).unwrap().is_none());
        }
        assert_eq!(d.details.read(&reference).unwrap(), None);
        assert_eq!(of_detail(&d, "j1", "c1").unwrap().map(|x| x.id), Some(e.id));
        assert!(d.details.read(&kept).unwrap().is_some());
        // Every earlier record is as it was, and one `erased` record follows them.
        let after = d.db.records("j1", 0).unwrap();
        assert_eq!(after[..before.len()], before[..]);
        assert_eq!(after.len(), before.len() + 1);
        let erased: Value = serde_json::from_str(&after[before.len()].body).unwrap();
        assert_eq!(after[before.len()].kind, "erased");
        assert_eq!(erased["erasure"], json!(e.id));
        assert_eq!(erased["detail"], json!([{"call": "c1", "host": d.host}]));
        assert!(crate::db::chain_break("j1", &after).is_none());
        // j2 held nothing of the principal's, and is not touched.
        assert!(d.db.records("j2", 0).unwrap().iter().all(|r| r.kind != "erased"));
        // A second erasure finds nothing left to take.
        let again = erase(&d, "p-4711", crate::testing::OWNER).unwrap();
        assert_eq!(again.reached, json!({"artifacts": [], "detail": []}));
    }

    #[test]
    fn a_release_reaches_what_its_declassification_lowered() {
        let dir = tempfile::tempdir().unwrap();
        let rt = tokio::runtime::Runtime::new().unwrap();
        let _rt = rt.enter();
        let d = crate::testing::drome(dir.path());
        let digest = d.store.put(b"lowered").unwrap();
        crate::labels::record(&d.db, &digest, &labels("internal", &[])).unwrap();
        let p = Publication {
            attempt: "j1-d1-1".into(),
            node: "d1".into(),
            artifact: digest.clone(),
            checks: vec![],
            supersedes: None,
            labels: None,
            declassified: Some(json!({"from": labels("private", &["p-4711"]).to_json(), "to": labels("internal", &[]).to_json()})),
            branch: None,
            fused: None,
            output: None,
            absent: None,
        };
        d.db.append("j1", "", &[p.record()]).unwrap();
        assert_eq!(principals_reached(&d, &digest).unwrap(), BTreeSet::from(["p-4711".to_string()]));
    }

    /// The intent of the call `call` of j1's attempt `j1-a1-1` to `tool`, of `class`.
    fn intent_of(d: &Drome, call: &str, tool: &str, class: &str) -> Intent {
        Intent {
            call: call.into(),
            attempt: "j1-a1-1".into(),
            identity: crate::records::Identity { job: "j1".into(), job_version: 1, node: "a1".into(), attempt: "j1-a1-1".into(), policy_version: crate::records::base_policy(), ..Default::default() },
            target: crate::records::Target { kind: "tool".into(), name: tool.into(), version: Some(1), call: None },
            class: Some(class.into()),
            compensation: None,
            secret: None,
            arguments: d.store.put(format!("{{\"call\":\"{call}\"}}").as_bytes()).unwrap(),
            from: None,
            tokens: None,
            purpose: None,
            summarises: None,
            proposal: None,
            candidates: None,
            cache: None,
            people: None,
        }
    }

    fn calls_released(d: &Drome, principal: &str) -> Vec<(String, String, String)> {
        let got = releases(d, principal).unwrap();
        got.iter().map(|e| (e["via"].as_str().unwrap().into(), e["call"].as_str().unwrap_or_default().into(), e["outcome"].as_str().unwrap_or_default().into())).collect()
    }

    #[test]
    fn an_act_releases_what_its_attempt_read_before_its_intent() {
        let dir = tempfile::tempdir().unwrap();
        let rt = tokio::runtime::Runtime::new().unwrap();
        let _rt = rt.enter();
        let d = crate::testing::drome(dir.path());
        let private = d.store.put(b"private").unwrap();
        crate::labels::record(&d.db, &private, &labels("private", &["p-4711"])).unwrap();
        let public = d.store.put(b"done").unwrap();
        crate::labels::record(&d.db, &public, &labels("public", &[])).unwrap();
        let c2 = intent_of(&d, "c2", "probe-acts", "acts");
        let mut own = intent_of(&d, "c6", "drome_export", "acts");
        own.target.version = None;
        let compensation = crate::records::DromeIntent { intent: intent_of(&d, "c5", "restore", "acts"), by: "drome".into(), node: "a1".into(), compensates: "c1".into() };
        let recs = vec![
            // c1 acts before the attempt reads anything private.
            intent_of(&d, "c1", "probe-acts", "acts").record(),
            Settlement::of("c1", public.clone()).record(),
            // A tool result received is read, and the read itself is no release.
            intent_of(&d, "cp", "probe-private", "reads").record(),
            Settlement::of("cp", private.clone()).record(),
            c2.record(),
            Settlement::of("c2", public.clone()).record(),
            intent_of(&d, "c3", "probe-acts", "acts").record(),
            Closing::of("c3", "unknown", "drome stopped").record(),
            intent_of(&d, "c4", "probe-acts", "acts").record(),
            Closing::of("c4", "refused", "no credential").record(),
            own.record(),
            Settlement::of("c6", public.clone()).record(),
            compensation.record(),
            Settlement::of("c5", public.clone()).record(),
        ];
        d.db.append("j1", "", &recs).unwrap();
        let got = calls_released(&d, "p-4711");
        assert_eq!(got, vec![("act".into(), "c2".into(), "settled".into()), ("act".into(), "c3".into(), "unknown".into())]);
        let e = releases(&d, "p-4711").unwrap().remove(0);
        assert_eq!(e["digest"], json!(c2.arguments));
        assert_eq!(e["tool"], json!("probe-acts@1"));
        assert_eq!(e["labels"], labels("private", &["p-4711"]).to_json());
        assert_eq!(e["erased"], json!(false));
        // c1 released nothing private, so neither does its compensation; one of c2 does.
        assert!(calls_released(&d, "p-1").is_empty());
        let later = crate::records::DromeIntent { intent: intent_of(&d, "c7", "restore", "acts"), by: "drome".into(), node: "a1".into(), compensates: "c2".into() };
        d.db.append("j1", "", &[later.record(), Settlement::of("c7", public).record()]).unwrap();
        assert_eq!(calls_released(&d, "p-4711").last(), Some(&("act".into(), "c7".into(), "settled".into())));
    }

    #[test]
    fn a_notification_releases_the_question_only_with_its_text() {
        let dir = tempfile::tempdir().unwrap();
        let rt = tokio::runtime::Runtime::new().unwrap();
        let _rt = rt.enter();
        let d = crate::testing::drome(dir.path());
        let mut q = crate::runner::person_question("j1", 1, "a1", "approval", "an approval".into(), "it acts".into(), crate::records::Names::of("c1", None, None));
        q.labels = Some(labels("private", &["p-4711"]).to_json());
        let sent = |call: &str, text: bool| {
            let mut a = json!({"job": "j1", "question": q.question, "where": "/v0/jobs/j1/questions/x"});
            if text {
                a["needed"] = json!("an approval");
                a["why"] = json!("it acts");
                a["options"] = json!(["allow", "deny"]);
            }
            crate::records::NotifyIntent {
                call: call.into(),
                by: "drome".into(),
                node: "a1".into(),
                question: q.question.clone(),
                target: crate::records::Target { kind: "tool".into(), name: "base-notify".into(), version: Some(1), call: None },
                class: "acts".into(),
                compensation: None,
                secret: None,
                arguments: d.store.put(&crate::canon::to_vec(&a)).unwrap(),
            }
        };
        let recs = vec![
            q.record(),
            sent("n1", true).record(),
            Settlement::of("n1", d.store.put(b"{}").unwrap()).record(),
            sent("n2", false).record(),
            Settlement::of("n2", d.store.put(b"{}").unwrap()).record(),
        ];
        d.db.append("j1", "", &recs).unwrap();
        let got = releases(&d, "p-4711").unwrap();
        assert_eq!(got.len(), 1, "{got:?}");
        assert_eq!((got[0]["via"].as_str(), got[0]["call"].as_str(), got[0]["question"].as_str()), (Some("notification"), Some("n1"), Some(q.question.as_str())));
    }

    #[cfg(feature = "test-seams")]
    #[test]
    fn detail_on_an_unavailable_host_is_named_and_swept_when_it_returns() {
        let dir = tempfile::tempdir().unwrap();
        let rt = tokio::runtime::Runtime::new().unwrap();
        let _rt = rt.enter();
        let d = crate::testing::drome(dir.path());
        held(&d, "j1", b"mine", &labels("private", &["p-4711"]));
        let reference = called(&d, "j1", "c1", "h2", &labels("private", &["p-4711"]));
        d.seams.set_host_unavailable("h2", true);
        let e = erase(&d, "p-4711", crate::testing::OWNER).unwrap();
        assert_eq!(e.not_reached, json!([{"host": "h2", "entries": [{"job": "j1", "call": "c1"}]}]));
        assert!(d.details.read(&reference).unwrap().is_some());
        assert!(of_detail(&d, "j1", "c1").unwrap().is_none());
        sweep(&d, "h2").unwrap();
        assert!(d.details.read(&reference).unwrap().is_some(), "nothing is swept while the host is unavailable");
        d.seams.set_host_unavailable("h2", false);
        sweep(&d, "h2").unwrap();
        assert_eq!(d.details.read(&reference).unwrap(), None);
        assert_eq!(of_detail(&d, "j1", "c1").unwrap().map(|x| x.id), Some(e.id));
        assert_eq!(d.db.erasure(e.id).unwrap().unwrap().not_reached, json!([]));
        let erased: Vec<_> = d.db.records("j1", 0).unwrap().into_iter().filter(|r| r.kind == "erased").collect();
        assert_eq!(erased.len(), 2);
        assert_eq!(serde_json::from_str::<Value>(&erased[1].body).unwrap()["detail"], json!([{"call": "c1", "host": "h2"}]));
    }

    proptest! {
        #![proptest_config(ProptestConfig::with_cases(16))]
        /// What an erasure took stays erased across a restart, and nothing else is: drome opened
        /// again on the same state resolves each artifact as the first did, and the start removes
        /// any bytes a stop left behind.
        #[test]
        fn an_erasure_survives_a_restart(owners in prop::collection::vec(prop::sample::select(vec!["p-4711", "p-1", "both", "none"]), 1..8)) {
            let dir = tempfile::tempdir().unwrap();
            let mut digests = Vec::new();
            {
                let rt = tokio::runtime::Runtime::new().unwrap();
                let _rt = rt.enter();
                let d = crate::testing::drome(dir.path());
                for (i, o) in owners.iter().enumerate() {
                    let l = match *o {
                        "both" => labels("private", &["p-1", "p-4711"]),
                        "none" => labels("public", &[]),
                        p => labels("private", &[p]),
                    };
                    digests.push(held(&d, "j1", format!("item {i}").as_bytes(), &l));
                }
                erase(&d, "p-4711", crate::testing::OWNER).unwrap();
                // As if drome stopped before the bytes went.
                d.store.put(b"item 0").unwrap();
            }
            let rt = tokio::runtime::Runtime::new().unwrap();
            let _rt = rt.enter();
            let d = crate::testing::drome(dir.path());
            recover(&d).unwrap();
            for (digest, o) in digests.iter().zip(&owners) {
                let taken = matches!(*o, "p-4711" | "both");
                prop_assert_eq!(of_artifact(&d, digest).unwrap().is_some(), taken);
                prop_assert_eq!(d.store.get(digest).unwrap().is_none(), taken);
            }
        }
    }

    #[test]
    fn every_digest_a_body_names_is_found_at_any_depth() {
        let a = "a".repeat(64);
        let b = "b".repeat(64);
        let mut out = BTreeSet::new();
        digests_in(&json!({"x": a, "y": [{"z": b}, "not a digest", 3], "w": "A".repeat(64)}), &mut out);
        assert_eq!(out, BTreeSet::from([a, b]));
    }

    #[test]
    fn private_to_names_one_principal_among_several() {
        let both = Labels::parse(&json!({"confidentiality": {"level": "private", "principal": ["p-1", "p-4711"]}, "use": [], "integrity": "trusted"})).unwrap();
        assert!(private_to(&both, "p-4711") && private_to(&both, "p-1") && !private_to(&both, "p-2"));
        let internal = Labels::parse(&json!({"confidentiality": {"level": "internal"}, "use": [], "integrity": "trusted"})).unwrap();
        assert!(!private_to(&internal, "p-4711"));
    }
}
