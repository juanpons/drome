// SPDX-License-Identifier: Apache-2.0

//! The inbox (ARCHITECTURE.md, "drome's API, from area 4.6"; FUNCTIONAL-SPECS.md, 4.6, FS-419 to
//! FS-425): drome's own notification channel, read by a person rather than called.
//!
//! - **An entry is a `notified` record**, appended with the `offered` it follows (questions.rs),
//!   numbered by the append in one sequence for the whole drome; the table `inbox_entry` holds
//!   each, and whether it stands is its question's state, read with it: open, of a job not
//!   finished, and its latest offer (FS-422).
//! - **A caller reads the entries of the questions they may answer** (FS-218, FS-421): a person
//!   the job's policy's `approvers` name, and for a registration the owner alone (FS-326). To one
//!   the question's labels do not allow (FS-221), an entry gives only where the question waits
//!   (FS-423).
//! - **From area 4.7, an entry names the failure** its question's attempt began after, or null
//!   (FS-503), cut with `needed` and `why`.
//! - **A wait** holds the read until an entry it would give is recorded, or its time has passed,
//!   at most `MAX_WAIT` (FS-424); it looks again each time an append records an entry.
//! - **From area 4.8 it is read with `requests`** (FS-522): each entry names whom it is offered
//!   to, `to` — `session` or `owner` for a request, `person` for any other question — and the
//!   request's `expects`. Read as the session, it gives the entries offered to the session; as the
//!   owner, those offered to a person or the owner; naming no one, both. The session's entries are
//!   read only with the owner's credentials (FS-464's rule), and an entry offered to the owner by
//!   the owner or a person the job's policy names as an approver.
use std::collections::HashMap;
use std::sync::Arc;
use std::time::Duration;

use serde_json::{Value, json};

use crate::Drome;
use crate::db::InboxRow;
use crate::questions;

/// The longest a read may wait, in seconds (ARCHITECTURE.md, "Reading it").
pub const MAX_WAIT: u64 = 300;

/// Whose entries a read gives (4.8, FS-522): `as` `session`, `owner`, or naming no one, both.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum As {
    Session,
    Owner,
    Both,
}

impl As {
    /// A read's `as`: None for a value that is neither, which is refused `bad-as`.
    pub fn parse(v: Option<&str>) -> Option<As> {
        match v {
            None => Some(As::Both),
            Some(crate::requests::SESSION) => Some(As::Session),
            Some(crate::requests::OWNER) => Some(As::Owner),
            Some(_) => None,
        }
    }

    /// Whether an entry offered to `to` is one this read gives.
    fn gives(self, to: &str) -> bool {
        match self {
            As::Session => to == crate::requests::SESSION,
            As::Owner => to != crate::requests::SESSION,
            As::Both => true,
        }
    }
}

/// What a reader may do with the questions of one job.
struct Reader {
    answers: bool,
    owner: bool,
    policy: Value,
}

fn reader(d: &Drome, job: &str, user: &str) -> Result<Reader, String> {
    let j = d.db.job(job).map_err(|e| e.to_string())?.ok_or_else(|| format!("no job {job}"))?;
    let policy = crate::runner::policy(d, &j.policy)?;
    let answers = policy.approvers().iter().any(|a| a == user) && d.scheduling_agent.as_deref() != Some(user);
    Ok(Reader { answers, owner: crate::projects::is_owner(d, user), policy: policy.spec })
}

/// Whom the `offer`-th offer of `question` was to: the `to` of its `offered` record.
fn offered_to(d: &Drome, job: &str, question: &str, offer: u64) -> Result<String, String> {
    let offers = d.db.records_where(job, <crate::records::Offered as crate::records::Kind>::KIND, "question", question).map_err(|e| e.to_string())?;
    let nth = offers.into_iter().nth(offer.saturating_sub(1) as usize);
    Ok(nth.and_then(|(_, _, b)| b["to"].as_str().map(str::to_string)).unwrap_or_else(|| questions::PERSON.to_string()))
}

/// Where in drome a question waits, as an entry and a notification name it.
pub fn where_(job: &str, question: &str) -> String {
    format!("/v0/jobs/{job}/questions/{question}")
}

/// The entry of `row` as `user` reads it, if they may answer its question and `as_` gives it.
fn entry(d: &Drome, row: &InboxRow, user: &str, as_: As, readers: &mut HashMap<String, Reader>) -> Result<Option<Value>, String> {
    if !readers.contains_key(&row.job) {
        readers.insert(row.job.clone(), reader(d, &row.job, user)?);
    }
    let r = &readers[&row.job];
    let Some(q) = d.db.question(&row.job, &row.question).map_err(|e| e.to_string())? else { return Ok(None) };
    let to = offered_to(d, &row.job, &row.question, row.offer)?;
    if !as_.gives(&to) {
        return Ok(None);
    }
    let answers = if crate::registrations::is_registration(&q) || to == crate::requests::SESSION {
        r.owner
    } else if to == crate::requests::OWNER {
        r.owner || r.answers
    } else {
        r.answers
    };
    if !answers {
        return Ok(None);
    }
    let mut out = json!({
        "seq": row.seq,
        "job": row.job,
        "node": row.node,
        "question": row.question,
        "offer": row.offer,
        "offeredAt": row.offered_at,
        "deadline": row.deadline,
        "where": where_(&row.job, &row.question),
        "to": to,
    });
    let record = questions::record_of(d, &row.job, &row.question)?.unwrap_or(Value::Null);
    let labels = questions::labels_of(&record);
    // Every entry carries its question's labels, and one cut says which principals cut it (5.24,
    // FS-708); an entry offered to the session is the session's to read (FS-709).
    out["labels"] = labels.to_json();
    let who = questions::Who { owner: r.owner, session: to == crate::requests::SESSION };
    let cut = questions::cut_by(d.scheduling_agent.as_deref(), &row.job, &r.policy, &labels, user, who);
    if !cut.is_empty() {
        out["cut"] = json!({"principals": cut});
    } else {
        out["needed"] = record["needed"].clone();
        out["why"] = record["why"].clone();
        out["options"] = record["options"].clone();
        // From area 4.8, what a request's response must meet, or null (FS-522, FS-525).
        out["expects"] = record.get("expects").cloned().unwrap_or(Value::Null);
        // From area 4.7, the failure the question's attempt began after, or null (FS-503).
        out["failure"] = crate::gateway::failure_of_question(d, &row.job, &record).map_err(|e| e.reason)?;
    }
    Ok(Some(out))
}

/// What the inbox gives `user` now, after `after`, as `as_`: `{"pending", "items"}` (FS-421,
/// FS-522).
pub fn read(d: &Drome, user: &str, after: u64, as_: As) -> Result<Value, String> {
    let rows = d.db.inbox_entries(after).map_err(|e| e.to_string())?;
    let mut readers = HashMap::new();
    let mut items = Vec::new();
    for row in &rows {
        if let Some(e) = entry(d, row, user, as_, &mut readers)? {
            items.push(e);
        }
    }
    Ok(json!({"pending": !items.is_empty(), "items": items}))
}

/// `read`, held until it gives an entry or `wait` seconds have passed, at most `MAX_WAIT`
/// (FS-424). Without `wait`, at once.
pub async fn wait(d: &Arc<Drome>, user: &str, after: u64, wait: Option<u64>, as_: As) -> Result<Value, String> {
    let until = tokio::time::Instant::now() + Duration::from_secs(wait.unwrap_or(0).min(MAX_WAIT));
    let mut recorded = d.db.inbox.subscribe();
    loop {
        // Marked seen before the look, so that an entry recorded after it wakes the wait.
        recorded.borrow_and_update();
        let got = read(d, user, after, as_)?;
        if got["pending"] == true || tokio::time::Instant::now() >= until {
            return Ok(got);
        }
        match tokio::time::timeout_at(until, recorded.changed()).await {
            Ok(Ok(())) => {}
            // The time has passed, or drome is stopping: one last look.
            _ => return read(d, user, after, as_),
        }
    }
}
