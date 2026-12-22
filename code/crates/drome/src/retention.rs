// SPDX-License-Identifier: Apache-2.0

//! Retention of losing candidates (ARCHITECTURE.md, "Retention"; FS-193, FS-199, FS-200).
//!
//! A losing candidate is a candidate of a fanned-out node whose digest is no output its fuse has
//! published. It stays readable for its policy's `candidateRetentionSeconds`, 432000 when the
//! policy declares none, counted on the durable clock from its fuse's first publication after the
//! candidate's own; until then nothing starts its window. When the window closes, a `retention`
//! record is appended and the bytes leave the store, unless something else still holds the
//! digest: a publication that is not a losing candidate's, another window still open, a Dataset
//! item, or a record of another job.
//!
//! Everything is read from the log, so a restart finds every window that closed while drome was
//! down and applies it before it answers.
use std::collections::{HashMap, HashSet};
use std::sync::Arc;
use std::time::{Duration, SystemTime};

use serde_json::Value;

use crate::Drome;
use crate::records::{Kind, Publication, Retention};

/// FS-199: a policy that declares no window keeps losing candidates for 5 days.
pub const DEFAULT_WINDOW: u64 = 432_000;
/// How often windows are looked at, at most, while nothing wakes the task sooner.
const TICK: Duration = Duration::from_millis(250);

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// The window a job's policy declares, in seconds.
pub fn window(d: &Drome, job: &str) -> Result<u64, String> {
    let j = d.db.job(job).map_err(err)?.ok_or_else(|| format!("no job {job}"))?;
    let policy = crate::runner::policy(d, &j.policy)?;
    Ok(policy.spec["candidateRetentionSeconds"].as_u64().unwrap_or(DEFAULT_WINDOW))
}

/// The retention record `digest` resolves to, once it was dropped.
pub fn dropped(d: &Drome, digest: &str) -> Result<Option<Retention>, String> {
    Ok(d.db.dropped(digest).map_err(err)?.and_then(|b| serde_json::from_value(b).ok()))
}

/// What a dropped candidate answers a read with, over the API or the unit protocol (FS-200).
pub fn answer(r: &Retention) -> Value {
    serde_json::json!({
        "error": "dropped",
        "retention": {"attempt": r.attempt, "windowSeconds": r.window_seconds, "droppedAt": r.dropped_at},
    })
}

/// One publication, as retention reads it.
#[derive(Clone, Debug)]
struct Pub {
    seq: i64,
    at: String,
    body: Publication,
}

/// A losing candidate, with when its window started, if it has.
#[derive(Clone, Debug)]
struct Loser {
    job: String,
    artifact: String,
    attempt: String,
    from: Option<String>,
}

fn time(at: &str) -> Option<SystemTime> {
    humantime::parse_rfc3339(at).ok()
}

/// Every losing candidate of `job`, each with the start of its window.
fn losers(d: &Drome, job: &str) -> Result<Vec<Loser>, String> {
    let pubs: Vec<Pub> = d
        .db
        .records_of(job, Publication::KIND)
        .map_err(err)?
        .into_iter()
        .filter_map(|(seq, at, b)| serde_json::from_value::<Publication>(b).ok().map(|body| Pub { seq, at, body }))
        .collect();
    if !pubs.iter().any(|p| p.body.branch.is_some()) {
        return Ok(vec![]);
    }
    // Each fanned-out node's fuse, and what that fuse has published, in order.
    let mut fuse_of: HashMap<String, Option<String>> = HashMap::new();
    let mut out = Vec::new();
    for c in pubs.iter().filter(|p| p.body.branch.is_some()) {
        let node = &c.body.node;
        if !fuse_of.contains_key(node) {
            fuse_of.insert(node.clone(), crate::cascade::fuse_node_of(d, job, node)?);
        }
        let Some(fuse) = fuse_of[node].as_ref() else { continue };
        let by_fuse: Vec<&Pub> = pubs.iter().filter(|p| p.body.node == *fuse).collect();
        if by_fuse.iter().any(|p| p.body.artifact == c.body.artifact) {
            continue;
        }
        let from = by_fuse.iter().find(|p| p.seq > c.seq).map(|p| p.at.clone());
        out.push(Loser { job: job.into(), artifact: c.body.artifact.clone(), attempt: c.body.attempt.clone(), from });
    }
    Ok(out)
}

/// Whether anything besides losing candidates holds `digest`: a publication of it that is no
/// losing candidate's, in any job; a Dataset item; or a record of a job other than `job`.
fn held(d: &Drome, job: &str, digest: &str, losing: &HashSet<(String, String)>) -> Result<bool, String> {
    if d.db.referenced_elsewhere(job, digest).map_err(err)? || d.db.is_dataset_item(digest).map_err(err)? {
        return Ok(true);
    }
    for (j, _, b) in d.db.publications_of(digest).map_err(err)? {
        let attempt = b["attempt"].as_str().unwrap_or_default().to_string();
        if !losing.contains(&(j, attempt)) {
            return Ok(true);
        }
    }
    Ok(false)
}

/// Applies every window that has closed: a `retention` record for each losing candidate whose
/// window closed and whose digest nothing else holds, and its bytes removed from the store.
/// Returns how many were dropped.
pub fn apply_closed(d: &Drome) -> Result<usize, String> {
    let now = crate::db::clock();
    let mut all: Vec<(Loser, u64)> = Vec::new();
    for job in d.db.jobs_with_candidates().map_err(err)? {
        let win = window(d, &job)?;
        for l in losers(d, &job)? {
            all.push((l, win));
        }
    }
    let done: HashSet<(String, String)> = d.db.retained().map_err(err)?.into_iter().collect();
    let losing: HashSet<(String, String)> = all.iter().map(|(l, _)| (l.job.clone(), l.attempt.clone())).collect();
    let closed = |l: &Loser, win: u64| l.from.as_deref().and_then(time).is_some_and(|f| now >= f + Duration::from_secs(win));
    let mut dropped = 0;
    for (l, win) in &all {
        if done.contains(&(l.job.clone(), l.attempt.clone())) || !closed(l, *win) {
            continue;
        }
        // Another candidate of the same bytes whose window is open, or not started, holds them.
        let open = all.iter().any(|(o, w)| o.artifact == l.artifact && o.attempt != l.attempt && !done.contains(&(o.job.clone(), o.attempt.clone())) && !closed(o, *w));
        if open || held(d, &l.job, &l.artifact, &losing)? {
            continue;
        }
        let rec = Retention {
            artifact: l.artifact.clone(),
            attempt: l.attempt.clone(),
            window_seconds: *win,
            from: l.from.clone().unwrap_or_default(),
            dropped_at: crate::db::now(),
        };
        d.db.append(&l.job, "", &[rec.record()]).map_err(err)?;
        d.store.remove(&l.artifact).map_err(err)?;
        d.log(format!("{}: the losing candidate {} of {} dropped, its window of {win} s closed", l.job, l.artifact, l.attempt));
        dropped += 1;
    }
    Ok(dropped)
}

/// Removes the bytes of every digest the index marks dropped that are still in the store: a stop
/// between the record and the removal leaves them there.
pub fn sweep(d: &Drome) -> Result<(), String> {
    for digest in d.db.dropped_digests().map_err(err)? {
        d.store.remove(&digest).map_err(err)?;
    }
    Ok(())
}

/// Looks at the windows at least once a second, and at once when `wake` is notified: after the
/// clock seam moves the clock.
pub fn spawn(d: &Arc<Drome>) {
    let d = d.clone();
    tokio::spawn(async move {
        loop {
            if let Err(e) = apply_closed(&d) {
                d.log(format!("retention: the windows could not be applied: {e}"));
            }
            tokio::select! {
                _ = tokio::time::sleep(TICK) => {}
                _ = d.retention.notified() => {}
            }
        }
    });
}
