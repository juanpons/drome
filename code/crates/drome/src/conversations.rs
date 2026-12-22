// SPDX-License-Identifier: Apache-2.0

//! The agora (ARCHITECTURE.md, "drome's API, from area 9.1"; FUNCTIONAL-SPECS.md, 9.1, FS-400 to
//! FS-413): running agents of one project talk through a declared Conversation, which drome carries
//! into their requests.
//!
//! - **A Conversation** is an object of one project, never of `shared`, whose labels are completed
//!   as an import's and fixed by its first version: every message carries them (FS-409, FS-412).
//! - **A node joins** by declaring `agora`, checked at admission: Conversations of its job's own
//!   project, joined by a work agent that is not fanned out, whose declared inputs fit their labels
//!   (FS-400, FS-401, FS-406). A created node joins none.
//! - **A post** is a call of drome's own `drome_post`, shown to a member's step requests alone
//!   (FS-402). It is checked against the conversation's labels and the policy's spill limit, and is
//!   not an act: it has no intent or settlement. Made, it is a `posted` record, the message stored
//!   by digest and numbered in the conversation's log across jobs, and its call closed `posted`;
//!   refused, its call is closed `refused` and nothing is stored (FS-407). Either way the call's
//!   tool message says what became of it.
//! - **The push**: before each step request of a member's attempt, drome takes the messages new to
//!   it — from the first, for an attempt's first request — but its own, within the spill limit, and
//!   carries them in one `user` message after the working history (FS-403, FS-404, FS-408). What it
//!   carried is recorded as `pushed` before the request is sent, so the request is rebuilt (FS-410);
//!   the push stays in later requests where it entered, and is pruned as a tool result (FS-405).
//!   Carrying one is a read of the conversation's labels (FS-409).
//!
//! From areas 10.9 to 10.11 drome holds no conversation itself (ARCHITECTURE.md, "The agora, from
//! areas 10.9 to 10.11"): a conversation's messages are held and numbered by its **agora**, a
//! service of its own, the one drome starts or the one the Conversation's `endpoint` names, and
//! drome is its client (agora_client.rs). What stays here is what is drome's: a Conversation's
//! labels and their checks, the tags, the push and its records, the joins declared at admission,
//! people's joins, and drome's copy of every message it carried.
//!
//! - **Where**: a Conversation with no `endpoint` is the conversation `<project>/<name>` of
//!   drome's own agora; one with an `endpoint` is the conversation `<name>` there, drome calling
//!   with the Secret its `credential` names. Both are fixed by the first version (FS-824).
//! - **A post** is checked here, then posted to the agora under its call's id, in the name
//!   `<job> <node> <attempt>`; the number the agora answers is the `posted` record's (FS-825).
//! - **The push** reads each joined conversation from its agora above the last number pushed to
//!   the attempt, and keeps a copy of each message as an artifact with the Conversation's labels,
//!   indexed by its number; a request is rebuilt from the log and those copies, with no agora
//!   (FS-826). A message another participant posted is tagged `[<participant>]`, or
//!   `[<participant> <as>]` (FS-832).
//! - **An agora that cannot be reached** at a post, a push or a wait fails the attempt
//!   `transient`, `agora-not-reached`; one whose task asks for input, `policy`,
//!   `agora-asked-input` (FS-827).
//! - **`outside: true`** (FS-834, FS-835): the Conversation's labels carry the use restriction
//!   `outside-provenance`, so whatever an attempt makes after it was pushed one of its messages
//!   carries it, as everything derived does; and a job joins it only once the owner has
//!   approved it for the project.
use std::collections::BTreeMap;
use std::sync::Arc;

use serde_json::{Value, json};

use crate::Drome;
use crate::agora_client::{self, Fail, Place, Posted as AgoraPosted};
use crate::canon;
use crate::context;
use crate::db::{Db, MessageRow, Poster};
use crate::labels::{self, LEVELS, Labels};
use crate::records::*;
use crate::runner::{self, Attempt};
use crate::unit_api::Fault;

/// drome's own post, as a member's model sees it.
pub const POST: &str = "drome_post";
/// drome's own wait for the next post, as a member's model sees it (9.2).
pub const WAIT: &str = "drome_wait";
/// What a wait closes its call with.
pub const WAITED: &str = "waited";
/// The longest one wait waits when no policy declares `agora.waitSeconds` (FS-460).
pub const WAIT_SECONDS: u64 = 60;
/// How a request's reading of a message, or of the messages left out of a push, is recorded.
pub const READ_AS: &str = "message";
/// What a post made closes its call with.
pub const POSTED: &str = "posted";
/// The owner, as a join, a post and its tag name them (9.3).
pub const OWNER: &str = "owner";
/// The owner's session, calling through drome's MCP server (9.3).
pub const SESSION: &str = "session";

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

// --- a Conversation

/// The labels a Conversation's declaration completes to, as an import's are (FS-155): a dimension
/// omitted is the strictest, `private` to the Conversation, every use restriction any registered
/// policy names, `untrusted`.
///
/// A Conversation whose agora is outside the owner's custody carries `outside-provenance` beside
/// them: every message of it does, and so does what is made from one (FS-834).
fn complete(db: &Db, name: &str, spec: &Value) -> Result<Labels, String> {
    let mut uses = std::collections::BTreeSet::new();
    for p in db.manifests("Policy").map_err(err)? {
        uses.extend(labels::policy_uses(&p["spec"]));
    }
    let mut labels = Labels::declared(&spec["labels"], &Labels::strictest(name, uses));
    if spec["outside"] == true {
        labels.uses.insert(crate::exports::OUTSIDE.to_string());
    }
    Ok(labels)
}

/// The most bytes a message of a conversation drome's own agora holds may have: drome's own
/// limit is its policy's spill limit, checked before the post (FS-407), and the agora's is set
/// out of its way.
const OWN_MAX_BYTES: u64 = 32 << 20;

/// Where the Conversation `name` of `project` is held, from the spec of its first version: at
/// its `endpoint`, as `name`, with the Secret its `credential` names; or, naming none, in
/// drome's own agora, as `<project>/<name>` (FS-823, FS-824).
fn place_of(d: &Drome, project: &str, name: &str, spec: &Value) -> Result<Place, String> {
    match spec["endpoint"].as_str() {
        Some(endpoint) => {
            let token = match spec["credential"].as_str() {
                Some(r) => {
                    let (secret, version) = crate::admission::parse_ref(r)?;
                    let found = d.db.resolve_in(project, "Secret", &secret, version).map_err(err)?;
                    let (_, m) = found.ok_or_else(|| format!("no-credential: the project {project} holds no secret {r}, which the Conversation {name} names as its credential"))?;
                    Some(m["spec"]["value"].as_str().unwrap_or_default().to_string())
                }
                None => None,
            };
            Ok(Place { endpoint: endpoint.to_string(), token, name: name.to_string(), conversation: name.to_string() })
        }
        None => {
            let own = d.agora.as_ref().ok_or("drome's own agora is not running: this drome does not serve")?;
            Ok(Place { endpoint: own.endpoint.clone(), token: Some(own.token.clone()), name: own_name(&d.db, project, name), conversation: name.to_string() })
        }
    }
}

/// The name drome's own agora holds the Conversation `name` of `project` under: `<project>/<name>`.
/// One moved into `project` keeps the name it had where it was, so that its messages are read
/// through the move; one applied again under a name `project` moved away is another conversation,
/// `<project>~<moves>/<name>`, a project's name holding no `~` (FS-985).
fn own_name(db: &Db, project: &str, name: &str) -> String {
    if let Ok(Some(from)) = db.moved_from(project, "Conversation", name) {
        return format!("{from}/{name}");
    }
    match db.moves_from(project, "Conversation", name) {
        Ok((_, moves)) if moves > 0 => format!("{project}~{moves}/{name}"),
        _ => format!("{project}/{name}"),
    }
}

/// Where the registered Conversation `name` of `project` is held.
pub fn place(d: &Drome, project: &str, name: &str) -> Result<Place, String> {
    let m = first(&d.db, project, name)?.ok_or_else(|| format!("no Conversation {name} is registered in {project}"))?;
    place_of(d, project, name, &m["spec"])
}

/// What a conversation is created with at its agora: drome's own takes whatever drome lets
/// through; another's is created as that agora creates one.
pub(crate) fn max_bytes(p: &Place) -> Option<u64> {
    (p.name != p.conversation).then_some(OWN_MAX_BYTES)
}

/// drome's participant name at the agora that holds the Conversation: `drome` at its own, and
/// at another what that agora answered its join with, asked again if drome does not hold it.
async fn me(d: &Drome, project: &str, p: &Place) -> Result<String, Fail> {
    if p.name != p.conversation {
        return Ok(agora_client::OWN_PARTICIPANT.to_string());
    }
    if let Ok(Some(held)) = d.db.agora_participant(project, &p.conversation) {
        return Ok(held);
    }
    let named = agora_client::ensure(d, p, max_bytes(p)).await?;
    let named = named.ok_or_else(|| Fail::NotReached("its join did not say which participant drome's token names".into()))?;
    let _ = d.db.set_agora_participant(project, &p.conversation, &named);
    Ok(named)
}

/// What registering a Conversation does at its agora, before its version is recorded (FS-824):
/// the conversation is created there, or joined where it exists. The reason it is refused with,
/// `agora-not-reached`, naming the endpoint and the failure, when it cannot.
pub async fn reach(d: &Drome, project: &str, m: &Value) -> Result<(), String> {
    let name = m["metadata"]["name"].as_str().unwrap_or_default();
    // Where its first version put it: a later version names the same agora, or is refused.
    let spec = match first(&d.db, project, name)? {
        Some(held) => held["spec"].clone(),
        None => m["spec"].clone(),
    };
    let at = if spec["endpoint"].is_string() { "/spec/endpoint" } else { "/spec" };
    let p = place_of(d, project, name, &spec).map_err(|e| format!("{at}: {e}"))?;
    match agora_client::ensure(d, &p, max_bytes(&p)).await {
        Ok(named) => {
            if let (Some(named), true) = (named, p.name == p.conversation) {
                d.db.set_agora_participant(project, name, &named).map_err(err)?;
            }
            Ok(())
        }
        Err(f) => Err(format!("{at}: {}", f.text(&p))),
    }
}

/// The first version of the Conversation `name` of `project`, if it is registered there: the
/// first applied since the project moved one of that name away, which is another (FS-985).
fn first(db: &Db, project: &str, name: &str) -> Result<Option<Value>, String> {
    let (moved, _) = db.moves_from(project, "Conversation", name).map_err(err)?;
    let Some((v, _, _, _)) = db.versions_in(project, "Conversation", name).map_err(err)?.into_iter().find(|(v, _, _, _)| *v > moved) else { return Ok(None) };
    Ok(db.resolve_in(project, "Conversation", name, Some(v)).map_err(err)?.map(|(_, m)| m))
}

/// The labels of the Conversation `name` of `project`, as its first version completes them: what
/// every message of it carries (FS-412). None for one not registered there.
pub fn labels_of(db: &Db, project: &str, name: &str) -> Result<Option<Labels>, String> {
    match first(db, project, name)? {
        Some(m) => Ok(Some(complete(db, name, &m["spec"])?)),
        None => Ok(None),
    }
}

/// What refuses a Conversation's registration besides its schema and who declares it: one applied
/// to `shared`, `conversation-not-shareable` (FS-400); a credential that names no Secret of the
/// project; a new version naming another agora than the first, by its `endpoint` or its
/// `credential`, `conversation-agora-fixed` (FS-824); a new version whose labels, completed,
/// differ from the first version's, `conversation-labels-fixed`, naming both (FS-412).
pub fn registration_reasons(db: &Db, project: &str, m: &Value) -> Result<Vec<String>, String> {
    let name = m["metadata"]["name"].as_str().unwrap_or_default();
    if project == crate::db::SHARED {
        return Ok(vec![format!(
            "/metadata/project: conversation-not-shareable: the Conversation {name} is applied to shared, and a conversation belongs to one project and never crosses projects"
        )]);
    }
    if let Some(r) = m["spec"]["credential"].as_str() {
        if let Err(e) = crate::admission::resolve(db, project, "Secret", r) {
            return Ok(vec![format!("/spec/credential: {e}")]);
        }
    }
    if let Some(held) = first(db, project, name)? {
        let said = |v: &Value| v.as_str().map(|s| format!("{s:?}")).unwrap_or_else(|| "none".into());
        for field in ["endpoint", "credential"] {
            if held["spec"][field] != m["spec"][field] {
                return Ok(vec![format!(
                    "/spec/{field}: conversation-agora-fixed: the Conversation {name} names the {field} {} since its first version, and this version names {}: the agora that holds a conversation never changes, and one held elsewhere is a new Conversation",
                    said(&held["spec"][field]),
                    said(&m["spec"][field])
                )]);
            }
        }
    }
    let Some(held) = labels_of(db, project, name)? else { return Ok(vec![]) };
    let new = complete(db, name, &m["spec"])?;
    if new == held {
        return Ok(vec![]);
    }
    Ok(vec![format!(
        "/spec/labels: conversation-labels-fixed: the Conversation {name} is labelled {} since its first version, and this version declares {}: a conversation's labels never change, and one with other labels is a new Conversation",
        canon::to_string(&held.to_json()),
        canon::to_string(&new.to_json())
    )])
}

/// `GET /v0/conversations/<name>`'s answer: the Conversation of `project`, as `role(name)` answers,
/// with its labels as completed. None for one not registered there.
pub fn record(db: &Db, project: &str, name: &str) -> Result<Option<Value>, String> {
    let Some(labels) = labels_of(db, project, name)? else { return Ok(None) };
    let versions: Vec<Value> = db
        .versions_in(project, "Conversation", name)
        .map_err(err)?
        .into_iter()
        .map(|(v, by, at, digest)| json!({"version": v, "by": by, "at": at, "digest": digest.trim_start_matches("sha256:")}))
        .collect();
    let rows = db.joins(project, name).map_err(err)?;
    let joined: Vec<Value> = crate::db::joined_by(&rows).into_iter().map(|(who, since)| json!({"as": who, "since": since})).collect();
    let joins: Vec<Value> = rows.iter().map(|r| json!({"as": r.who, "action": r.action, "surface": r.surface, "at": r.at})).collect();
    Ok(Some(json!({"name": name, "project": project, "versions": versions, "labels": labels.to_json(), "joined": joined, "joins": joins})))
}

/// The project of `user`'s in which the Conversation `name` is registered: `default` first, then
/// the others it is a member of; the owner reads every project's. None if none holds it.
pub fn holding(d: &Drome, user: &str, name: &str) -> Result<Option<String>, String> {
    let mut projects = crate::projects::projects_of(&d.db, user)?;
    if crate::projects::is_owner(d, user) {
        for p in crate::projects::names(&d.db)? {
            if !projects.contains(&p) {
                projects.push(p);
            }
        }
        if !projects.iter().any(|p| p == crate::db::DEFAULT) {
            projects.push(crate::db::DEFAULT.into());
        }
    }
    projects.sort_by_key(|p| p != crate::db::DEFAULT);
    for p in projects.into_iter().filter(|p| p != crate::db::SHARED) {
        if first(&d.db, &p, name)?.is_some() {
            return Ok(Some(p));
        }
    }
    Ok(None)
}

/// Whether `user` may read the conversation `name` of `project`, labelled `labels` (FS-413): one
/// not `private` is read by every member of its project; one private to principals, by whom the
/// project's policy lists as `readers` of each, and, for a conversation private to itself, its
/// `approvers` (FS-221).
pub fn may_read(d: &Drome, project: &str, name: &str, labels: &Labels, user: &str) -> Result<bool, String> {
    if labels.level != "private" {
        return Ok(true);
    }
    let policy = match crate::projects::policy_of(&d.db, project)? {
        Some(r) => crate::admission::resolve(&d.db, project, "Policy", &r).map(|(_, m)| m["spec"].clone()).unwrap_or(Value::Null),
        None => Value::Null,
    };
    Ok(crate::questions::may_read(None, name, &policy, labels, user))
}

/// The messages of the conversation `name` of `project` above `after`, oldest first, as `GET
/// /v0/conversations/<name>/messages` gives them: each its `seq`, `from`, `at` and `text`, or,
/// erased, `erased` in place of the text; and from area 4.8 its `tag`, without its brackets, as a
/// push made now signs it (FS-530), an erased message's kept.
///
/// They are read from the conversation's agora, as drome's participant, and drome keeps its copy
/// of each (FS-829): what a message is given with is its copy's. A message another participant
/// posted names it, `from` `{"participant", "as"}`; one its agora erased before drome copied it
/// is `erased: true`.
pub async fn listed(d: &Drome, project: &str, name: &str, after: u64) -> Result<Vec<Value>, String> {
    let rows = read(d, project, name, after).await.map_err(|(f, p)| f.text(&p))?;
    let mut out = Vec::new();
    let mut tagger = Tagger::new(d, project.to_string());
    for row in rows {
        let mut m = json!({"seq": row.seq, "from": poster_of(&row).from_json(), "at": row.at, "tag": tagger.of_post(&row)?});
        match crate::erasure::of_artifact(d, &row.message)? {
            Some(e) => m["erased"] = crate::erasure::resolved(&e),
            None => match stored(d, &row.message)?.get("text") {
                Some(text) => m["text"] = text.clone(),
                None => m["erased"] = json!(true),
            },
        }
        out.push(m);
    }
    Ok(out)
}

/// Who posted the message a copy's index entry is of.
fn poster_of(row: &MessageRow) -> Poster {
    match (&row.person, &row.participant) {
        (Some(p), _) => Poster::Person(p.clone()),
        (None, Some(participant)) => Poster::Other { participant: participant.clone(), as_name: row.as_name.clone() },
        (None, None) => Poster::Member { job: row.job.clone(), node: row.node.clone(), attempt: row.attempt.clone() },
    }
}

/// The name a member's post is made in at its agora: its job, node and attempt (FS-825).
fn member_name(job: &str, node: &str, attempt: &str) -> String {
    format!("{job} {node} {attempt}")
}

/// Who posted a message, from the participant its agora names and the name it was posted in
/// (10.11): drome's own participant posts for its members, as `<job> <node> <attempt>`, and for
/// the owner and their session, as `owner` and `session`; anything else is another's.
fn poster_named(me: &str, participant: &str, as_name: Option<&str>) -> Poster {
    if participant == me {
        let parts: Vec<&str> = as_name.unwrap_or_default().split(' ').collect();
        match parts.as_slice() {
            [who] if *who == OWNER || *who == SESSION => return Poster::Person(crate::db::Person { who: who.to_string(), by: String::new(), surface: String::new() }),
            [job, node, attempt] if parts.iter().all(|p| !p.is_empty()) => return Poster::Member { job: job.to_string(), node: node.to_string(), attempt: attempt.to_string() },
            _ => {}
        }
    }
    Poster::Other { participant: participant.to_string(), as_name: as_name.map(str::to_string) }
}

/// How long a read waits for the copy of a message this drome posted, which its poster records
/// once the agora has answered it, before it makes the copy itself.
const OWN_COPY_WAIT: std::time::Duration = std::time::Duration::from_secs(2);

/// The conversation's messages above `after`, read from its agora, each as drome's copy of it:
/// the one drome holds, or one made now, an artifact with the Conversation's labels (FS-826).
async fn read(d: &Drome, project: &str, name: &str, after: u64) -> Result<Vec<MessageRow>, (Fail, Place)> {
    let internal = |e: String, p: &Place| (Fail::NotReached(e), p.clone());
    let p = place(d, project, name).map_err(|e| (Fail::NotReached(e.clone()), Place { endpoint: String::new(), token: None, name: name.to_string(), conversation: name.to_string() }))?;
    let found = agora_client::messages(d, &p, after, max_bytes(&p)).await.map_err(|f| (f, p.clone()))?;
    if found.is_empty() {
        return Ok(vec![]);
    }
    let me = me(d, project, &p).await.map_err(|f| (f, p.clone()))?;
    let labels = labels_of(&d.db, project, name).map_err(|e| internal(e, &p))?.ok_or_else(|| internal(format!("no Conversation {name} is registered in {project}"), &p))?;
    let mut rows = Vec::new();
    for m in &found {
        let Some(seq) = m["seq"].as_u64() else { return Err(internal(format!("its messages hold one with no seq: {}", canon::to_string(m)), &p)) };
        let poster = poster_named(&me, m["from"]["participant"].as_str().unwrap_or_default(), m["from"]["as"].as_str());
        let mut held = d.db.copy_at(project, name, seq).map_err(|e| internal(e.to_string(), &p))?;
        if held.is_none() && !matches!(poster, Poster::Other { .. }) {
            let until = tokio::time::Instant::now() + OWN_COPY_WAIT;
            while held.is_none() && tokio::time::Instant::now() < until {
                tokio::time::sleep(std::time::Duration::from_millis(25)).await;
                held = d.db.copy_at(project, name, seq).map_err(|e| internal(e.to_string(), &p))?;
            }
        }
        let row = match held {
            Some(row) => row,
            None => {
                let at = m["at"].as_str().map(str::to_string).unwrap_or_else(crate::db::now);
                d.db.copy(&d.store, project, name, seq, &poster, &at, m["text"].as_str(), &labels).map_err(|e| internal(e.to_string(), &p))?
            }
        };
        rows.push(row);
    }
    Ok(rows)
}

/// A message as stored, or, erased, `{"erased"}` with the erasure.
fn stored(d: &Drome, digest: &str) -> Result<Value, String> {
    if let Some(e) = crate::erasure::of_artifact(d, digest)? {
        return Ok(json!({"erased": crate::erasure::resolved(&e)}));
    }
    let bytes = d.store.get(digest).map_err(err)?.ok_or_else(|| format!("the message {digest} is not in the store"))?;
    serde_json::from_slice(&bytes).map_err(|e| format!("the message {digest} is not JSON: {e}"))
}

// --- admission

/// The Conversations a node declares it joins, as its `admitted` record names them.
pub fn declared(node: &Value) -> Vec<String> {
    node["agora"].as_array().into_iter().flatten().filter_map(|c| c.as_str().map(str::to_string)).collect()
}

/// The reason a node may not join a conversation, `agora-not-allowed`, with why (FS-401).
pub fn not_allowed(at: &str, node: &str, why: &str, detail: &str) -> String {
    format!("{at}: agora-not-allowed: the node {node} declares agora, and may not join a conversation ({why}): {detail}")
}

/// Each dimension in which labels `l` exceed a conversation's `c`, in words; none if they fit:
/// a higher confidentiality, or `private` to a principal `c` is not private to; a use restriction
/// `c` does not carry; or `untrusted` where `c` is `trusted`.
pub fn exceeds(l: &Labels, c: &Labels) -> Vec<String> {
    let rank = |level: &str| LEVELS.iter().position(|x| *x == level).unwrap_or(LEVELS.len() - 1);
    let mut out = Vec::new();
    if rank(&l.level) > rank(&c.level) {
        out.push(format!("confidentiality: {} above {}", l.level, c.level));
    } else if l.level == "private" && c.level == "private" {
        let beyond: Vec<&str> = l.principals.iter().filter(|p| !c.principals.contains(*p)).map(String::as_str).collect();
        if !beyond.is_empty() {
            out.push(format!("confidentiality: private to {}, which the conversation is not private to", beyond.join(", ")));
        }
    }
    let uses: Vec<&str> = l.uses.iter().filter(|u| !c.uses.contains(*u)).map(String::as_str).collect();
    if !uses.is_empty() {
        out.push(format!("use: {}, which the conversation does not carry", uses.join(", ")));
    }
    if l.untrusted && !c.untrusted {
        out.push("integrity: untrusted, and the conversation is trusted".into());
    }
    out
}

/// What admission refuses of a node's `agora`, every reason together, each naming the node at
/// `/spec/nodes/<i>/agora` (FS-245): a node that is not a work agent, or is fanned out,
/// `agora-not-allowed` (FS-401); a name with no Conversation in the job's own project,
/// `conversation-not-found` (FS-400); a Dataset input whose labels exceed a conversation's,
/// `labels-exceed-conversation`, as FS-163 compares them (FS-406).
pub fn admission_reasons(db: &Db, project: &str, i: usize, node: &Value) -> Vec<String> {
    let joins = declared(node);
    if joins.is_empty() {
        return vec![];
    }
    let name = node["name"].as_str().unwrap_or_default();
    let at = format!("/spec/nodes/{i}/agora");
    let mut out = Vec::new();
    let fanned = node["width"].is_object() || node["width"].as_u64().is_some_and(|w| w > 1);
    if node["executes"] == "program" {
        out.push(not_allowed(&at, name, "program", "only a work agent joins a conversation"));
    } else if fanned {
        out.push(not_allowed(&at, name, "fanned-out", "a fanned-out node's candidates stay isolated, and none joins a conversation"));
    }
    let role = labels::role(node);
    if matches!(role, "check" | "fuse" | "declassify") {
        out.push(not_allowed(&at, name, "graph-role", &format!("its graph role is {role}, which keeps its independence from the work it decides on")));
    }
    let datasets: Vec<(String, Result<Labels, String>)> = node["inputs"]
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(|i| i["dataset"].as_str())
        .map(|ds| (ds.to_string(), labels::dataset_input(db, project, ds)))
        .collect();
    for c in &joins {
        let conversation = match labels_of(db, project, c) {
            Ok(Some(l)) => l,
            Ok(None) => {
                out.push(format!(
                    "{at}: conversation-not-found: the node {name} joins {c}, and no Conversation {c} is registered in the project {project}: a conversation is joined only in its job's own project"
                ));
                continue;
            }
            Err(e) => {
                out.push(format!("{at}: {e}"));
                continue;
            }
        };
        // A deleted Conversation is joined by no new job (5.29, FS-847).
        if let Ok(Some(when)) = db.object_deleted(project, "Conversation", c) {
            out.push(format!("{at}: deleted: the node {name} joins {c}, and the Conversation {c} of {project} was deleted at {when}: no job names a deleted object"));
            continue;
        }
        // A Conversation at an agora outside the owner's custody is joined only once the owner
        // has approved it for the project, as an outside tool is used (FS-835, FS-308).
        if let Ok(Some((version, manifest))) = db.resolve_in(project, "Conversation", c, None) {
            if manifest["spec"]["outside"] == true && !matches!(db.outside_approval("Conversation", c, version, project), Ok(Some(d)) if d == crate::admission::spec_digest(&manifest)) {
                out.push(format!(
                    "{at}: outside-not-approved: the node {name} joins the Conversation {c} version {version}, whose agora is outside the owner's custody, and the owner has not approved that version for the project {project}"
                ));
            }
        }
        for (ds, l) in &datasets {
            let Ok(l) = l else { continue };
            let over = exceeds(l, &conversation);
            if !over.is_empty() {
                out.push(format!(
                    "{at}: labels-exceed-conversation: the node {name} reads the Dataset {ds}, whose labels exceed those of the conversation {c}: {}",
                    over.join("; ")
                ));
            }
        }
    }
    out
}

// --- members

/// The conversations the attempt joined: its node's, as admitted, for an attempt of the node
/// itself. A resolver and a comparison's attempt act for the node, and join none (FS-402).
pub fn joined(d: &Drome, a: &Attempt) -> Result<Vec<String>, String> {
    if a.resolves.is_some() || a.role.is_some() || a.is_program() {
        return Ok(vec![]);
    }
    runner::admitted_list(d, &a.job, &a.node, "agora")
}

/// The definition of `drome_post`, as a member's step requests carry it: its description and its
/// parameters.
pub fn definition(joined: &[String]) -> (String, Value) {
    (
        format!(
            "Post a message to a conversation this node joined ({}): every other member running receives it in its next request. It is not an act, and is refused if what you have read is more restricted than the conversation.",
            joined.join(", ")
        ),
        json!({
            "type": "object",
            "properties": {
                "conversation": {"type": "string", "enum": joined},
                "text": {"type": "string"},
            },
            "required": ["conversation", "text"],
        }),
    )
}

/// The definition of `drome_wait`, as a member's step requests carry it beside `drome_post`
/// (FS-459; ARCHITECTURE.md, "drome's API, from area 9.2").
pub fn wait_definition() -> (String, Value) {
    (
        "Wait for the next post to a conversation you joined: it returns as soon as one comes, or after the seconds, with how many came; they come in your next request.".into(),
        json!({
            "type": "object",
            "properties": {"seconds": {"type": "integer", "minimum": 1}},
            "required": ["seconds"],
        }),
    )
}

// --- tags

/// A Model's alias from a reference to one of its versions, `[project/]name[@version]`: its name,
/// as the alias line gives it (FS-450).
pub fn alias(model: &str) -> String {
    let name = model.rsplit_once('/').map(|(_, n)| n).unwrap_or(model);
    name.split('@').next().unwrap_or(name).to_string()
}

/// A member of a job: its node, the conversations it joins, and the alias of the Model it declares.
struct Member {
    node: String,
    joins: Vec<String>,
    alias: String,
}

/// What tags are worked out from, each read once while one request is assembled: the members of
/// each job, the alias each posting attempt ran on, and who has posted to each conversation.
struct Tagger<'a> {
    d: &'a Drome,
    project: String,
    members: BTreeMap<String, Vec<Member>>,
    aliases: BTreeMap<(String, String), String>,
    posters: BTreeMap<String, Vec<(String, String, String)>>,
}

impl<'a> Tagger<'a> {
    fn new(d: &'a Drome, project: String) -> Self {
        Tagger { d, project, members: BTreeMap::new(), aliases: BTreeMap::new(), posters: BTreeMap::new() }
    }

    /// The job's nodes, in its order, each with what it joins and its declared Model's alias.
    fn members(&mut self, job: &str) -> Result<&[Member], String> {
        if !self.members.contains_key(job) {
            let found = runner::admitted_nodes(self.d, job)?
                .into_iter()
                .map(|n| Member { alias: n.model.as_deref().map(alias).unwrap_or_else(|| n.name.clone()), node: n.name, joins: n.agora })
                .collect();
            self.members.insert(job.to_string(), found);
        }
        Ok(&self.members[job])
    }

    /// The alias of the Model the attempt ran on, as its `attempt-started` record names it; its
    /// node's declared one when the record names none.
    fn of_attempt(&mut self, job: &str, node: &str, attempt: &str) -> Result<String, String> {
        let key = (job.to_string(), attempt.to_string());
        if let Some(a) = self.aliases.get(&key) {
            return Ok(a.clone());
        }
        let got = match runner::started_record(self.d, job, attempt)?.and_then(|s| s.model) {
            Some(m) => alias(&m),
            None => self.members(job)?.iter().find(|m| m.node == node).map(|m| m.alias.clone()).unwrap_or_else(|| node.to_string()),
        };
        self.aliases.insert(key, got.clone());
        Ok(got)
    }

    /// Each node that has posted to the conversation, `(job, node, alias)` once for each alias it
    /// posted under.
    fn posters(&mut self, conversation: &str) -> Result<Vec<(String, String, String)>, String> {
        if !self.posters.contains_key(conversation) {
            let rows = self.d.db.messages(&self.project, conversation, 0).map_err(err)?;
            let mut found: Vec<(String, String, String)> = Vec::new();
            for r in rows.into_iter().filter(|r| r.person.is_none() && r.participant.is_none()) {
                let a = self.of_attempt(&r.job, &r.node, &r.attempt)?;
                let entry = (r.job, r.node, a);
                if !found.contains(&entry) {
                    found.push(entry);
                }
            }
            self.posters.insert(conversation.to_string(), found);
        }
        Ok(self.posters[conversation].clone())
    }

    /// A post's tag, as it is pushed (FS-456, FS-457): the alias of the Model its attempt ran on,
    /// and its node after a space when another node of its job joins the conversation on a Model
    /// of that alias, or another node has posted to it from an attempt on one.
    fn of_post(&mut self, row: &MessageRow) -> Result<String, String> {
        // The owner's post is signed `[owner]`, the session's `[session]` (9.3, FS-466).
        if let Some(p) = &row.person {
            return Ok(p.who.clone());
        }
        // A message another participant posted is signed with its name, and the name it posted
        // in where it has one; no alias is looked for (10.11, FS-832).
        if let Some(participant) = &row.participant {
            return Ok(match &row.as_name {
                Some(as_name) => format!("{participant} {as_name}"),
                None => participant.clone(),
            });
        }
        self.of_member(&row.job, &row.node, &row.attempt, &row.conversation)
    }

    /// The tag of a post to the conversation `c` by the attempt `attempt` of `node` in `job`, as
    /// `of_post` gives it.
    fn of_member(&mut self, job: &str, node: &str, attempt: &str, c: &str) -> Result<String, String> {
        let a = self.of_attempt(job, node, attempt)?;
        let in_job = self.members(job)?.iter().any(|m| m.node != node && m.alias == a && m.joins.iter().any(|j| j == c));
        let posted = self.posters(c)?.iter().any(|(j, n, x)| (j != job || n != node) && *x == a);
        Ok(if in_job || posted || is_people(&a) { format!("{a} {node}") } else { a })
    }
}

/// `text` without the tag its poster's post is signed with, `[<tag>]`, at its start: removed
/// repeatedly, each with the whitespace after it (FS-456 corrected, issue #161). What is left may
/// be empty; anything else, another's signature among it, is the poster's.
pub fn unsigned<'t>(text: &'t str, tag: &str) -> &'t str {
    let signature = format!("[{tag}]");
    let mut rest = text;
    while let Some(r) = rest.strip_prefix(signature.as_str()) {
        rest = r.trim_start();
    }
    rest
}

/// Whether a tag would be the owner's or the session's, which a member's never is: its node is
/// added (9.3, FS-467).
fn is_people(tag: &str) -> bool {
    tag == OWNER || tag == SESSION
}

/// The people joined to the conversation `name` of `project` now, as the agora line names them:
/// `owner` if the owner is, then `session` if the session is (FS-468).
pub fn people(db: &Db, project: &str, name: &str) -> Result<Vec<String>, String> {
    Ok(crate::db::joined_by(&db.joins(project, name).map_err(err)?).into_iter().map(|(who, _)| who).collect())
}

/// The agora lines of a member's step requests, one for each conversation it joins, in its order
/// (FS-451 as corrected in area 9.2): the other nodes of its job that join it, in the job's order,
/// each by the alias of the Model it declares, and its node too when another member of the job
/// joining it declares a Model of the same alias, or one named `owner` or `session`; then
/// `[owner]` and `[session]` while they are joined (9.3, FS-468). With them, the people each line
/// named, by conversation, for those that named any: what the request's intent records.
pub fn agora_lines(d: &Drome, a: &Attempt, joined: &[String]) -> Result<(String, BTreeMap<String, Vec<String>>), String> {
    let project = runner::project_of(d, &a.job);
    let mut t = Tagger::new(d, project.clone());
    let members = t.members(&a.job)?;
    let mut lines = Vec::new();
    let mut named = BTreeMap::new();
    for c in joined {
        let joining: Vec<&Member> = members.iter().filter(|m| m.joins.contains(c)).collect();
        let mut others: Vec<String> = joining
            .iter()
            .filter(|m| m.node != a.node)
            .map(|m| {
                let shared = joining.iter().any(|o| o.node != m.node && o.alias == m.alias);
                if shared || is_people(&m.alias) { format!("{} {}", m.alias, m.node) } else { m.alias.clone() }
            })
            .collect();
        let people = people(&d.db, &project, c)?;
        others.extend(people.iter().cloned());
        if !people.is_empty() {
            named.insert(c.clone(), people);
        }
        lines.push(context::agora_line(c, &others));
    }
    Ok((lines.join("\n"), named))
}

// --- a post

/// A call of drome's own `tool` refused: its call closed `refused`, its reason the error's code
/// and then the error itself, which its tool message carries; nothing is stored in the
/// conversation (FS-407).
async fn refuse(d: &Arc<Drome>, a: &Arc<Attempt>, tool: &str, call: &str, arguments: &str, from: Option<FromResponse>, error: Value) -> Result<Value, Fault> {
    let code = error["code"].as_str().unwrap_or("refused").to_string();
    let reason = format!("{code}: {}", canon::to_string(&error));
    let rec = Closing {
        target: Some(Target { kind: "tool".into(), name: tool.into(), version: None, call: None }),
        from,
        attempt: Some(a.id.clone()),
        arguments: Some(arguments.into()),
        ..Closing::of(call, "refused", reason.clone())
    };
    if let Err(e) = d.db.append(&a.job, "", &[rec.record()]) {
        return Err(Fault::log_refused(d, a, e).await);
    }
    d.log(format!("{}: {call}, a call of {tool}, refused: {code}", a.id));
    Ok(json!({"outcome": "refused", "call": call, "reason": reason}))
}

/// A call of `drome_post` by a member's attempt: refused, in this order, for a conversation it did
/// not join, `not-joined`; for what the attempt has read exceeding the conversation's labels,
/// `labels-exceed-conversation`; for a text longer than the policy's spill limit,
/// `message-too-long` (FS-407). Otherwise the message is posted, and every wait wakes to look.
pub async fn call(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, arguments: Result<Value, String>, from: Option<FromResponse>) -> Result<Value, Fault> {
    let internal = |e: String| Fault::internal(&e);
    let args = arguments.clone().unwrap_or_else(|_| json!({}));
    let digest = d.store.put(&canon::to_vec(&args)).map_err(Fault::io)?;
    labels::stored(d, a, &[&digest]).map_err(internal)?;
    if let Err(e) = arguments {
        return refuse(d, a, POST, call, &digest, from, json!({"code": "malformed", "message": e})).await;
    }
    let joined = joined(d, a).map_err(internal)?;
    let conversation = args["conversation"].as_str().unwrap_or_default().to_string();
    if !joined.contains(&conversation) {
        let message = format!("{} joined {}, and not {conversation:?}", a.node, if joined.is_empty() { "no conversation".into() } else { joined.join(", ") });
        return refuse(d, a, POST, call, &digest, from, json!({"code": "not-joined", "message": message})).await;
    }
    let Some(text) = args["text"].as_str() else {
        return refuse(d, a, POST, call, &digest, from, json!({"code": "malformed", "message": "a post's text is a string"})).await;
    };
    // A Conversation at an agora outside the owner's custody whose approval the owner withdrew
    // is posted to no more (5.30, FS-855).
    if let Some(stop) = crate::held::stop_if_conversation_withdrawn(d, a, Some(&conversation)).await? {
        return Ok(stop);
    }
    let project = runner::project_of(d, &a.job);
    // The text as it is stored: without the tag drome will sign it with (issue #161).
    let tag = Tagger::new(d, project.clone()).of_member(&a.job, &a.node, &a.id, &conversation).map_err(internal)?;
    let text = unsigned(text, &tag);
    let Some(labels) = labels_of(&d.db, &project, &conversation).map_err(internal)? else {
        let message = format!("no Conversation {conversation} is registered in {project}");
        return refuse(d, a, POST, call, &digest, from, json!({"code": "not-joined", "message": message})).await;
    };
    let read = labels::of_attempt(d, a, &[]).map_err(internal)?;
    if !exceeds(&read, &labels).is_empty() {
        let error = json!({"code": "labels-exceed-conversation", "labels": read.to_json(), "conversation": labels.to_json()});
        return refuse(d, a, POST, call, &digest, from, error).await;
    }
    if let Some(s) = context::spill(&a.policy.spec).filter(|s| text.len() > s.limit) {
        return refuse(d, a, POST, call, &digest, from, json!({"code": "message-too-long", "bytes": text.len(), "limit": s.limit})).await;
    }
    // Checked, it is posted to the conversation's agora, once, under the call's id, in the name
    // of its job, node and attempt; the number is the agora's (FS-825). An agora that cannot be
    // reached fails the attempt, and nothing is recorded as posted (FS-827).
    let place = place(d, &project, &conversation).map_err(internal)?;
    let seq = match agora_client::post(d, &place, text, &member_name(&a.job, &a.node, &a.id), call, max_bytes(&place)).await {
        Ok(AgoraPosted::Seq(seq)) => seq,
        Ok(AgoraPosted::Refused { word, text: said, structured }) => {
            let mut error = json!({"code": word, "message": said});
            if word == "message-too-long" {
                error["bytes"] = json!(text.len());
                error["limit"] = structured["maxBytes"].clone();
            }
            return refuse(d, a, POST, call, &digest, from, error).await;
        }
        Err(f) => return Ok(failed(d, a, &f, &place).await),
    };
    let posted = d.db.post(&d.store, &project, &conversation, seq, (&a.job, &a.node, &a.id), text, &labels, |seq, message| {
        let closing = Closing {
            target: Some(Target { kind: "tool".into(), name: POST.into(), version: None, call: None }),
            from: from.clone(),
            attempt: Some(a.id.clone()),
            arguments: Some(digest.clone()),
            ..Closing::of(call, POSTED, format!("{POSTED}: {}", canon::to_string(&json!({"seq": seq}))))
        };
        vec![Posted { attempt: a.id.clone(), conversation: conversation.clone(), seq, message: message.into() }.record(), closing.record()]
    });
    match posted {
        Ok(message) => {
            d.log(format!("{}: {call} posted message {seq} of {conversation}, {message}", a.id));
            Ok(json!({"outcome": "settled", "call": call, "error": false}))
        }
        Err(e) => Err(Fault::log_refused(d, a, e).await),
    }
}

/// The attempt ended as an agora's failure ends it (FS-827): what its unit is told.
async fn failed(d: &Arc<Drome>, a: &Arc<Attempt>, f: &Fail, place: &Place) -> Value {
    let (class, reason) = f.ends(place);
    d.log(format!("{}: {reason}", a.id));
    crate::gateway::ended(&runner::end(d, a, runner::Ending::fail(class, "structural", &reason, vec![])).await)
}

/// How a step request's push failed: at an agora, which ends the attempt as `failed` does, or
/// within drome.
pub enum PushError {
    Agora(Fail, Place),
    Internal(String),
}

impl From<String> for PushError {
    fn from(e: String) -> PushError {
        PushError::Internal(e)
    }
}

impl PushError {
    /// What the attempt's unit is told: its attempt ended for an agora's failure, or the fault.
    pub async fn told(self, d: &Arc<Drome>, a: &Arc<Attempt>) -> Result<Value, Fault> {
        match self {
            PushError::Agora(f, place) => Ok(failed(d, a, &f, &place).await),
            PushError::Internal(e) => Err(Fault::internal(&e)),
        }
    }
}

// --- the owner and the session (9.3)

/// The longest a read of a conversation's messages is held (FS-471), as a read of the inbox is.
pub const MAX_READ_WAIT: u64 = 300;

/// The spill limit a post of the owner or their session is held to (FS-470): the spill limit of
/// the project's policy, as layered on the owner's, the lower where both declare one; none where
/// neither does.
pub fn people_limit(d: &Drome, project: &str) -> Result<Option<usize>, String> {
    let mut limit = context::spill(&crate::projects::owner_policy(d)?).map(|s| s.limit);
    if let Some(r) = crate::projects::policy_of(&d.db, project)? {
        if let Ok((_, m)) = crate::admission::resolve(&d.db, project, "Policy", &r) {
            if let Some(s) = context::spill(&m["spec"]) {
                limit = Some(limit.map_or(s.limit, |l| l.min(s.limit)));
            }
        }
    }
    Ok(limit)
}

/// Posts `text` to the conversation `name` of `project` as `person`, the owner or their session,
/// labelled with the conversation's labels, and wakes every wait (FS-466, FS-469, FS-470). The
/// caller has checked the join and the length. Returns its seq.
///
/// It is posted to the conversation's agora as drome's participant, in the name `owner` or
/// `session` (FS-829), and drome keeps its copy.
pub async fn post_as(d: &Drome, project: &str, name: &str, person: &crate::db::Person, text: &str) -> Result<u64, PeopleError> {
    let labels = labels_of(&d.db, project, name)?.ok_or_else(|| format!("no Conversation {name} is registered in {project}"))?;
    // Stored without the `[owner]` or `[session]` it is signed with (issue #161).
    let text = unsigned(text, &person.who);
    let place = place(d, project, name)?;
    // Posted once: the key is this post's alone.
    let key = format!("drome-{}-{:032x}", person.who, rand::random::<u128>());
    let seq = match agora_client::post(d, &place, text, &person.who, &key, max_bytes(&place)).await {
        Ok(AgoraPosted::Seq(seq)) => seq,
        Ok(AgoraPosted::Refused { word, structured, .. }) if word == "message-too-long" => {
            return Err(PeopleError::TooLong { bytes: text.len(), limit: structured["maxBytes"].as_u64().unwrap_or_default() as usize });
        }
        Ok(AgoraPosted::Refused { word, text: said, .. }) => return Err(PeopleError::Agora(Fail::NotReached(format!("post was refused {word}: {said}")).text(&place))),
        Err(f) => return Err(PeopleError::Agora(f.text(&place))),
    };
    let message = d.db.post_as(&d.store, project, name, seq, person, text, &labels).map_err(err)?;
    d.log(format!("{} posted message {seq} of {name}, {message}, through {}", person.who, person.surface));
    Ok(seq)
}

/// Why a post or a read of the owner or their session came to nothing.
#[derive(Debug)]
pub enum PeopleError {
    /// The conversation's agora takes no message that long.
    TooLong { bytes: usize, limit: usize },
    /// Its agora was not reached: the reason, `agora-not-reached` first.
    Agora(String),
    Internal(String),
}

impl From<String> for PeopleError {
    fn from(e: String) -> PeopleError {
        PeopleError::Internal(e)
    }
}

/// The messages of the conversation `name` of `project` above `after`, as `listed` gives them;
/// with `wait`, when there are none, held until one is posted or `wait` seconds pass, at most
/// MAX_READ_WAIT, measured on drome's durable clock as a member's wait is (FS-471).
///
/// The wait is the agora's (10.10): one `messages` call with `wait`, kept there as a task, which
/// drome cancels when its own seconds have passed.
pub async fn listed_wait(d: &Arc<Drome>, project: &str, name: &str, after: u64, wait: Option<u64>) -> Result<Vec<Value>, String> {
    let until = crate::db::clock() + std::time::Duration::from_secs(wait.unwrap_or(0).min(MAX_READ_WAIT));
    let left = || until.duration_since(crate::db::clock()).unwrap_or_default();
    loop {
        let got = listed(d, project, name, after).await?;
        if !got.is_empty() || left().is_zero() {
            return Ok(got);
        }
        let place = place(d, project, name)?;
        agora_client::wait_any(d, &[(place, after)], &left, &|| false).await.map_err(|(f, p)| f.text(&p))?;
    }
}

/// The tool message of a call of `drome_post` or `drome_wait` drome closed, from its closing's
/// `outcome` and `reason`: `{"seq": <n>}` for a post made, `{"posts": <n>}` for a wait, and
/// `{"error": ...}` for either refused. None for a reason of another kind, such as
/// `labels-not-settable`'s, which is told as any other call's.
pub fn told(outcome: Option<&str>, reason: &str) -> Option<String> {
    if outcome == Some(WAITED) {
        return serde_json::from_str::<Value>(reason).ok().map(|v| canon::to_string(&v));
    }
    let (code, rest) = reason.split_once(": ")?;
    let v: Value = serde_json::from_str(rest).ok()?;
    match outcome {
        Some(POSTED) if code == POSTED => Some(canon::to_string(&v)),
        Some("refused") if v["code"] == code => Some(canon::to_string(&json!({"error": v}))),
        _ => None,
    }
}

// --- a wait

/// The longest one `drome_wait` of the attempt waits (FS-460): its policy's `agora.waitSeconds`,
/// 60 when it declares none, and never more than the owner's policy allows, 60 without one, nor
/// than the project's layer declares: a project's policy or a job's may lower it, never raise it
/// (FS-300).
pub fn wait_limit(d: &Drome, a: &Attempt) -> u64 {
    let of = |spec: &Value| spec["agora"]["waitSeconds"].as_u64().filter(|s| *s >= 1);
    let owner = crate::projects::owner_policy(d).ok().and_then(|p| of(&p)).unwrap_or(WAIT_SECONDS);
    let mut limit = of(&a.policy.spec).unwrap_or(WAIT_SECONDS).min(owner);
    if let Some(version) = &a.policy.project {
        if let Some(s) = runner::policy(d, version).ok().and_then(|p| of(&p.spec)) {
            limit = limit.min(s);
        }
    }
    limit
}

/// A call of `drome_wait` by a member's attempt (FS-459 to FS-461): it returns at once when a
/// message new to the attempt is in a conversation it joined, otherwise as soon as one is posted,
/// or when its seconds pass, at most the policy's limit, on drome's durable clock, as the job's
/// deadline counts them; its call is closed `waited`, the reason
/// its result, `{"posts": <n>}`. A call without a whole number of seconds of at least 1 is refused
/// `bad-arguments`, the attempt going on. Like a post, it is not an act, and the loop detector
/// counts it as no call (FS-110); the attempt's lease is renewed meanwhile, as at any time its
/// unit is alive (FS-119). A wait ends with its attempt.
///
/// The wait is the agora's (FS-828): with nothing new, one `messages` call with `wait` for each
/// conversation it joined, kept there as a task, so that a message another participant posts
/// to its agora ends it as a member's post does; drome cancels the tasks when the seconds have
/// passed or the attempt has ended.
pub async fn wait(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, arguments: Result<Value, String>, from: Option<FromResponse>) -> Result<Value, Fault> {
    let internal = |e: String| Fault::internal(&e);
    let args = arguments.clone().unwrap_or_else(|_| json!({}));
    let digest = d.store.put(&canon::to_vec(&args)).map_err(Fault::io)?;
    labels::stored(d, a, &[&digest]).map_err(internal)?;
    let Some(seconds) = arguments.ok().and_then(|v| v["seconds"].as_u64()).filter(|s| *s >= 1) else {
        return refuse(d, a, WAIT, call, &digest, from, json!({"code": "bad-arguments"})).await;
    };
    if let Some(stop) = crate::held::stop_if_conversation_withdrawn(d, a, None).await? {
        return Ok(stop);
    }
    let seconds = seconds.min(wait_limit(d, a));
    // Measured on the durable clock, the system's, and not by the monotonic timer alone, which
    // may run fast against it (seen on a WSL2 test machine, by about 2%).
    let until = crate::db::clock() + std::time::Duration::from_secs(seconds);
    let left = || until.duration_since(crate::db::clock()).unwrap_or_default();
    let joined = joined(d, a).map_err(internal)?;
    d.log(format!("{}: {call} waits up to {seconds} s for a post", a.id));
    let project = runner::project_of(d, &a.job);
    let posts = loop {
        let (new, seen) = match fresh(d, a, &joined).await {
            Ok(found) => found,
            Err(e) => return e.told(d, a).await,
        };
        if !new.is_empty() || left().is_zero() {
            break new.len();
        }
        if a.is_ended() {
            return Ok(crate::gateway::ended("the attempt has ended"));
        }
        if crate::gateway::is_cancelled(d, a)? {
            return Ok(crate::gateway::ended(&runner::end(d, a, runner::Ending::cancelled()).await));
        }
        // Above what each conversation holds now: the attempt's own posts among it.
        let mut at = Vec::new();
        for (c, held) in &seen {
            at.push((place(d, &project, c).map_err(internal)?, *held));
        }
        let stop = || a.is_ended() || crate::gateway::is_cancelled(d, a).unwrap_or(false);
        if let Err((f, place)) = agora_client::wait_any(d, &at, &left, &stop).await {
            return Ok(failed(d, a, &f, &place).await);
        }
    };
    let result = canon::to_string(&json!({"posts": posts}));
    let rec = Closing {
        target: Some(Target { kind: "tool".into(), name: WAIT.into(), version: None, call: None }),
        from,
        attempt: Some(a.id.clone()),
        arguments: Some(digest),
        ..Closing::of(call, WAITED, result.clone())
    };
    if let Err(e) = d.db.append(&a.job, "", &[rec.record()]) {
        return Err(Fault::log_refused(d, a, e).await);
    }
    d.log(format!("{}: {call} waited: {result}", a.id));
    Ok(json!({"outcome": "settled", "call": call, "error": false}))
}

// --- the push

/// What a step request is about to carry of the attempt's conversations: the digests of the
/// messages carried, in order, each one's tag, those left out and the references to them, and the
/// `user` message that carries them.
#[derive(Clone, Debug)]
pub struct Push {
    pub messages: Vec<String>,
    pub earlier: Option<String>,
    pub tags: Vec<String>,
    pub left: Vec<String>,
    pub earlier_by: BTreeMap<String, String>,
    /// The `user` message that carries them.
    pub message: Value,
}

impl Push {
    /// The `pushed` record of the model request `call` that carries it.
    pub fn record(&self, attempt: &str, call: &str) -> Pushed {
        Pushed {
            attempt: attempt.into(),
            call: call.into(),
            messages: self.messages.clone(),
            earlier: self.earlier.clone(),
            tags: self.tags.clone(),
            left: self.left.clone(),
            earlier_by: if self.earlier_by.len() > 1 { self.earlier_by.clone() } else { BTreeMap::new() },
        }
    }

    /// Every digest the push makes the attempt read: the messages carried and the references to
    /// those left out.
    pub fn reads(&self) -> Vec<String> {
        let mut out = self.messages.clone();
        for r in self.earlier_by.values() {
            if !out.contains(r) {
                out.push(r.clone());
            }
        }
        out
    }
}

/// The line that begins a conversation's part of a push (FS-456).
pub fn header(conversation: &str) -> String {
    format!("drome: agora {conversation}")
}

/// The line saying what a push left out of a conversation (FS-458).
pub fn earlier_line(count: usize, reference: &str) -> String {
    format!("drome: earlier messages left out: {count}; drome_read {reference} gives them")
}

/// A message's line, `[<tag>] <text>`, a text of several lines kept as it is; an erased message's
/// says so in place of its text.
fn line(tag: &str, stored: &Value) -> String {
    match stored["text"].as_str() {
        Some(text) => format!("[{tag}] {text}"),
        None => format!("[{tag}] drome: this message was erased"),
    }
}

/// The `user` message of a push: for each conversation in `joined` that has something for it, its
/// line; what was left out of it, `(count, reference)`; then its messages' lines, oldest first.
/// Conversations are separated by a blank line.
fn carrying(joined: &[String], lines: &BTreeMap<String, Vec<String>>, left: &BTreeMap<String, (usize, String)>) -> Value {
    let mut blocks = Vec::new();
    for c in joined {
        let (shown, out) = (lines.get(c), left.get(c));
        if shown.is_none() && out.is_none() {
            continue;
        }
        let mut block = vec![header(c)];
        if let Some((count, reference)) = out {
            block.push(earlier_line(*count, reference));
        }
        block.extend(shown.into_iter().flatten().cloned());
        blocks.push(block.join("\n"));
    }
    json!({"role": "user", "content": blocks.join("\n\n")})
}

/// The highest message of each conversation pushed to the attempt so far, carried or left out
/// (FS-404): what its next request starts above.
fn pushed_so_far(d: &Drome, a: &Attempt) -> Result<BTreeMap<String, u64>, String> {
    let mut out: BTreeMap<String, u64> = BTreeMap::new();
    let mut seen = |conversation: &str, seq: u64| {
        let e = out.entry(conversation.to_string()).or_insert(0);
        *e = (*e).max(seq);
    };
    for (_, _, body) in d.db.records_where(&a.job, Pushed::KIND, "attempt", &a.id).map_err(err)? {
        let Ok(p) = serde_json::from_value::<Pushed>(body) else { continue };
        for m in p.messages.iter().chain(&p.left) {
            if let Some(row) = d.db.message(m).map_err(err)? {
                seen(&row.conversation, row.seq);
            }
        }
        // A push recorded before area 9.2 stored what it left out as JSON, and listed it nowhere
        // else.
        let Some(earlier) = p.earlier.as_ref().filter(|_| p.left.is_empty()) else { continue };
        for m in old_earlier(d, earlier)? {
            if let (Some(c), Some(seq)) = (m["conversation"].as_str(), m["seq"].as_u64()) {
                seen(c, seq);
            }
        }
    }
    Ok(out)
}

/// The messages an `earlier` artifact of area 9.1 holds, as stored; none for one of area 9.2's,
/// which is text.
fn old_earlier(d: &Drome, reference: &str) -> Result<Vec<Value>, String> {
    let left: Value = d.store.get(reference).map_err(err)?.and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or(Value::Null);
    Ok(left["messages"].as_array().cloned().unwrap_or_default())
}

/// The messages new to the attempt in the conversations it joined, each with its conversation's
/// labels: for each, in its order, those its agora holds above the last pushed to it, but its
/// own, by `seq`, each as drome's copy of it (FS-826). And the highest number each conversation
/// held when it was read.
async fn fresh(d: &Drome, a: &Attempt, joined: &[String]) -> Result<(Vec<(MessageRow, Labels)>, BTreeMap<String, u64>), PushError> {
    let mut seen = BTreeMap::new();
    if joined.is_empty() {
        return Ok((vec![], seen));
    }
    let project = runner::project_of(d, &a.job);
    let last = pushed_so_far(d, a)?;
    let mut new = Vec::new();
    for c in joined {
        let Some(labels) = labels_of(&d.db, &project, c)? else { continue };
        let after = last.get(c).copied().unwrap_or(0);
        let rows = read(d, &project, c, after).await.map_err(|(f, p)| PushError::Agora(f, p))?;
        seen.insert(c.clone(), rows.last().map(|r| r.seq).unwrap_or(after));
        for row in rows {
            if row.participant.is_none() && row.person.is_none() && row.job == a.job && row.attempt == a.id {
                continue;
            }
            new.push((row, labels.clone()));
        }
    }
    Ok((new, seen))
}

/// What the attempt's next step request carries of its conversations, if anything is new to it:
/// for each it joined, in its order, the messages above the last pushed to it but its own, by
/// `seq`, each signed with its tag (FS-456, FS-457); within the policy's spill limit, the newest
/// of them that fit, by `at`, those left out of each conversation stored as one text artifact of
/// their lines, labelled with its conversation's labels, which the push names (FS-403, FS-404,
/// FS-408, FS-458).
///
/// They are read from each conversation's agora now; one that cannot be reached is the push's
/// failure, and its attempt's (FS-827).
pub async fn pending(d: &Drome, a: &Attempt) -> Result<Option<Push>, PushError> {
    let joined = joined(d, a)?;
    let (found, _) = fresh(d, a, &joined).await?;
    let new: Vec<(MessageRow, Value, Labels)> = found.into_iter().map(|(row, l)| stored(d, &row.message).map(|m| (row, m, l))).collect::<Result<_, String>>()?;
    if new.is_empty() {
        return Ok(None);
    }
    // The newest that fit, by `at`; what does not fit, and everything older, is left out.
    let mut kept = vec![true; new.len()];
    if let Some(limit) = context::spill(&a.policy.spec).map(|s| s.limit) {
        let mut order: Vec<usize> = (0..new.len()).collect();
        order.sort_by(|x, y| (&new[*y].0.at, new[*y].0.seq).cmp(&(&new[*x].0.at, new[*x].0.seq)));
        let mut total = 0;
        let mut full = false;
        for i in order {
            let size = new[i].1["text"].as_str().map(str::len).unwrap_or(0);
            if !full && total + size <= limit {
                total += size;
            } else {
                full = true;
                kept[i] = false;
            }
        }
    }
    let mut t = Tagger::new(d, runner::project_of(d, &a.job));
    let mut push = Push { messages: vec![], earlier: None, tags: vec![], left: vec![], earlier_by: BTreeMap::new(), message: Value::Null };
    let mut lines: BTreeMap<String, Vec<String>> = BTreeMap::new();
    let mut left_lines: BTreeMap<String, (Vec<String>, Labels)> = BTreeMap::new();
    for ((row, m, l), keep) in new.iter().zip(&kept) {
        let tag = t.of_post(row)?;
        if *keep {
            lines.entry(row.conversation.clone()).or_default().push(line(&tag, m));
            push.messages.push(row.message.clone());
            push.tags.push(tag);
        } else {
            left_lines.entry(row.conversation.clone()).or_insert_with(|| (vec![], l.clone())).0.push(line(&tag, m));
            push.left.push(row.message.clone());
        }
    }
    let mut left = BTreeMap::new();
    for c in &joined {
        let Some((text, l)) = left_lines.get(c) else { continue };
        let reference = d.store.put(text.join("\n").as_bytes()).map_err(err)?;
        labels::record(&d.db, &reference, l)?;
        push.earlier.get_or_insert_with(|| reference.clone());
        push.earlier_by.insert(c.clone(), reference.clone());
        left.insert(c.clone(), (text.len(), reference));
    }
    push.message = carrying(&joined, &lines, &left);
    Ok(Some(push))
}

/// The `user` message a recorded push carried, as later requests of its attempt carry it again,
/// from the messages, tags and references it names.
pub fn carried(d: &Drome, a: &Attempt, p: &Pushed) -> Result<Value, String> {
    let mut joined = joined(d, a)?;
    let mut t = Tagger::new(d, runner::project_of(d, &a.job));
    let mut lines: BTreeMap<String, Vec<String>> = BTreeMap::new();
    let seen = |c: &str, joined: &mut Vec<String>| {
        if !joined.iter().any(|j| j == c) {
            joined.push(c.to_string());
        }
    };
    for (i, m) in p.messages.iter().enumerate() {
        let Some(row) = d.db.message(m).map_err(err)? else { continue };
        let tag = match p.tags.get(i) {
            Some(tag) => tag.clone(),
            None => t.of_post(&row)?,
        };
        seen(&row.conversation, &mut joined);
        lines.entry(row.conversation.clone()).or_default().push(line(&tag, &stored(d, m)?));
    }
    let mut left: BTreeMap<String, (usize, String)> = BTreeMap::new();
    for m in &p.left {
        let Some(row) = d.db.message(m).map_err(err)? else { continue };
        seen(&row.conversation, &mut joined);
        let reference = p.earlier_by.get(&row.conversation).or(p.earlier.as_ref()).cloned().unwrap_or_default();
        left.entry(row.conversation).or_insert((0, reference)).0 += 1;
    }
    if let Some(earlier) = p.earlier.as_ref().filter(|_| p.left.is_empty()) {
        // A push of area 9.1 stored what it left out as JSON: its count goes to the conversation
        // of the first.
        let old = old_earlier(d, earlier)?;
        if let Some(c) = old.first().and_then(|m| m["conversation"].as_str()) {
            seen(c, &mut joined);
            left.insert(c.to_string(), (old.len(), earlier.clone()));
        }
    }
    Ok(carrying(&joined, &lines, &left))
}

/// The pushes recorded for the attempt, by the model request each entered with.
pub fn recorded(d: &Drome, a: &Attempt) -> Result<BTreeMap<String, Pushed>, String> {
    let mut out = BTreeMap::new();
    for (_, _, body) in d.db.records_where(&a.job, Pushed::KIND, "attempt", &a.id).map_err(err)? {
        if let Ok(p) = serde_json::from_value::<Pushed>(body) {
            out.insert(p.call.clone(), p);
        }
    }
    Ok(out)
}

/// The labels a member of `node` could read from its conversations: theirs, combined. What
/// placement judges an attempt's model against, before it starts (6.4).
pub fn reachable(d: &Drome, job: &str, node: &str) -> Result<Option<Labels>, String> {
    let project = runner::project_of(d, job);
    let mut out: Option<Labels> = None;
    for c in runner::admitted_list(d, job, node, "agora")? {
        if let Some(l) = labels_of(&d.db, &project, &c)? {
            out = Some(match out {
                Some(o) => o.join(&l),
                None => l,
            });
        }
    }
    Ok(out)
}

// --- erasure, and what a drome built before area 10.10 held

/// After an erasure (FS-830): for each message whose copy is among `digests`, which the erasure
/// took, the conversation's agora is asked to erase it, once. One that could not be asked is
/// asked again at drome's next start, and after the next erasure.
pub async fn erase_at_agoras(d: &Drome, digests: &[String]) {
    for digest in digests {
        let Ok(Some((project, row))) = d.db.copy_of(digest) else { continue };
        if d.db.agora_erased(&project, &row.conversation, row.seq).unwrap_or(false) {
            continue;
        }
        let asked = match place(d, &project, &row.conversation) {
            Ok(p) => agora_client::erase(d, &p, row.seq).await.map_err(|f| f.text(&p)),
            Err(e) => Err(e),
        };
        match asked {
            Ok(()) => {
                if let Err(e) = d.db.set_agora_erased(&project, &row.conversation, row.seq) {
                    d.log(format!("the erasure of message {} of {} at its agora could not be recorded: {e}", row.seq, row.conversation));
                }
            }
            Err(e) => d.log(format!("message {} of the Conversation {} of {project} is not erased at its agora yet: {e}", row.seq, row.conversation)),
        }
    }
}

/// At drome's start: what every erasure took of drome's copies is erased at its agora, where an
/// earlier run could not ask.
pub async fn erase_pending(d: &Drome) {
    let Ok(erasures) = d.db.erasures() else { return };
    let digests: Vec<String> = erasures.iter().flat_map(|e| e.reached["artifacts"].as_array().cloned().unwrap_or_default()).filter_map(|v| v.as_str().map(str::to_string)).collect();
    erase_at_agoras(d, &digests).await;
}

/// Once, at the first start of a drome whose state an earlier build made (ARCHITECTURE.md,
/// "drome as its client"): the messages that drome held itself are posted to its own agora, in
/// their order, so that each keeps its number; one an erasure took is posted empty and erased.
/// A file under the agora's state says it was done.
pub async fn import_own(d: &Drome) -> Result<(), String> {
    let marker = d.state.join("agora").join("imported");
    if marker.exists() {
        return Ok(());
    }
    for (project, conversation) in d.db.copied_conversations().map_err(err)? {
        let Some(m) = first(&d.db, &project, &conversation)? else { continue };
        if m["spec"]["endpoint"].is_string() {
            continue;
        }
        let p = place_of(d, &project, &conversation, &m["spec"])?;
        agora_client::ensure(d, &p, max_bytes(&p)).await.map_err(|f| f.text(&p))?;
        let held = agora_client::messages(d, &p, 0, None).await.map_err(|f| f.text(&p))?;
        let last = held.last().and_then(|m| m["seq"].as_u64()).unwrap_or(0);
        let rows = d.db.messages(&project, &conversation, last).map_err(err)?;
        let count = rows.len();
        for row in rows {
            let name = match poster_of(&row) {
                Poster::Member { job, node, attempt } => member_name(&job, &node, &attempt),
                Poster::Person(person) => person.who,
                Poster::Other { .. } => continue,
            };
            let kept = stored(d, &row.message)?;
            let text = kept["text"].as_str();
            match agora_client::post(d, &p, text.unwrap_or_default(), &name, &format!("drome-import-{}", row.seq), None).await {
                Ok(AgoraPosted::Seq(seq)) if seq == row.seq => {}
                Ok(AgoraPosted::Seq(seq)) => return Err(format!("message {} of the Conversation {conversation} of {project} was numbered {seq} by drome's agora: the import stops", row.seq)),
                Ok(AgoraPosted::Refused { word, text, .. }) => return Err(format!("message {} of the Conversation {conversation} of {project} was refused {word} by drome's agora: {text}", row.seq)),
                Err(f) => return Err(f.text(&p)),
            }
            if text.is_none() {
                agora_client::erase(d, &p, row.seq).await.map_err(|f| f.text(&p))?;
                d.db.set_agora_erased(&project, &conversation, row.seq).map_err(err)?;
            }
        }
        if count > 0 {
            d.log(format!("{count} messages of the Conversation {conversation} of {project}, which drome held itself, are now held by its agora, under their numbers"));
        }
    }
    std::fs::write(&marker, b"").map_err(|e| format!("{}: {e}", marker.display()))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn l(v: Value) -> Labels {
        Labels::parse(&v).unwrap()
    }

    fn internal_trusted() -> Labels {
        l(json!({"confidentiality": {"level": "internal"}, "use": [], "integrity": "trusted"}))
    }

    #[test]
    fn labels_exceed_a_conversation_in_each_dimension() {
        let c = internal_trusted();
        assert!(exceeds(&l(json!({"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"})), &c).is_empty());
        assert!(exceeds(&c, &c).is_empty());
        let private = l(json!({"confidentiality": {"level": "private", "principal": "p-4711"}, "use": [], "integrity": "trusted"}));
        assert_eq!(exceeds(&private, &c).len(), 1);
        let untrusted = l(json!({"confidentiality": {"level": "internal"}, "use": [], "integrity": "untrusted"}));
        assert!(exceeds(&untrusted, &c)[0].starts_with("integrity"));
        let research = l(json!({"confidentiality": {"level": "public"}, "use": ["research-only"], "integrity": "trusted"}));
        assert!(exceeds(&research, &c)[0].starts_with("use"));
        // Private to the same principal fits; to another, it does not.
        assert!(exceeds(&private, &private).is_empty());
        let other = l(json!({"confidentiality": {"level": "private", "principal": "p-9"}, "use": [], "integrity": "trusted"}));
        assert!(exceeds(&other, &private)[0].contains("p-9"));
    }

    #[test]
    fn a_message_is_this_dromes_or_another_participants() {
        let member = poster_named("drome", "drome", Some(&member_name("j-1", "n1", "j-1-n1-a1")));
        assert_eq!(member, Poster::Member { job: "j-1".into(), node: "n1".into(), attempt: "j-1-n1-a1".into() });
        assert!(matches!(poster_named("drome", "drome", Some("owner")), Poster::Person(p) if p.who == OWNER));
        assert!(matches!(poster_named("drome", "drome", Some("session")), Poster::Person(p) if p.who == SESSION));
        // Another participant's is its own, whatever name it posts in: another drome's too.
        let other = poster_named("drome", "d2", Some("p1 n1"));
        assert_eq!(other, Poster::Other { participant: "d2".into(), as_name: Some("p1 n1".into()) });
        assert_eq!(other.from_json(), json!({"participant": "d2", "as": "p1 n1"}));
        assert_eq!(poster_named("drome", "d2", Some("j-1 n1 j-1-n1-a1")), Poster::Other { participant: "d2".into(), as_name: Some("j-1 n1 j-1-n1-a1".into()) });
        assert_eq!(poster_named("drome", "ana", None).from_json(), json!({"participant": "ana"}));
        // And so is one of drome's own participant in a name drome never posts in.
        assert!(matches!(poster_named("drome", "drome", Some("someone")), Poster::Other { .. }));
        assert!(matches!(poster_named("drome", "drome", None), Poster::Other { .. }));
    }

    #[test]
    fn a_conversation_names_its_agora_once_and_an_outside_one_is_marked() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        let labels = json!({"confidentiality": {"level": "internal"}, "use": [], "integrity": "trusted"});
        let m = |spec: Value| json!({"kind": "Conversation", "metadata": {"name": "c1", "version": 1}, "spec": spec});
        let held = m(json!({"labels": labels, "endpoint": "mcp://a:1/mcp"}));
        db.register_in(crate::db::DEFAULT, "Conversation", "c1", Some(1), &held, "owner").unwrap();
        assert!(registration_reasons(&db, crate::db::DEFAULT, &held).unwrap().is_empty());
        for other in [json!({"labels": labels, "endpoint": "mcp://b:1/mcp"}), json!({"labels": labels})] {
            let r = registration_reasons(&db, crate::db::DEFAULT, &m(other)).unwrap();
            assert!(r.len() == 1 && r[0].contains("conversation-agora-fixed") && r[0].contains("mcp://a:1/mcp"), "{r:?}");
        }
        // A credential names a Secret of the project.
        let r = registration_reasons(&db, crate::db::DEFAULT, &m(json!({"labels": labels, "endpoint": "mcp://a:1/mcp", "credential": "nope"}))).unwrap();
        assert!(r.len() == 1 && r[0].starts_with("/spec/credential"), "{r:?}");
        // Outside the owner's custody: its labels carry outside-provenance, and so every message.
        let outside = complete(&db, "c2", &json!({"labels": labels, "endpoint": "mcp://a:1/mcp", "outside": true})).unwrap();
        assert!(outside.uses.contains(crate::exports::OUTSIDE));
        assert!(!complete(&db, "c2", &json!({"labels": labels})).unwrap().uses.contains(crate::exports::OUTSIDE));
        // And a node joins it only once the owner approved that version for the project.
        let c3 = json!({"kind": "Conversation", "metadata": {"name": "c3", "version": 1}, "spec": {"labels": labels, "endpoint": "mcp://a:1/mcp", "outside": true}});
        db.register_in(crate::db::DEFAULT, "Conversation", "c3", Some(1), &c3, "owner").unwrap();
        let node = json!({"name": "n1", "executes": "agent", "agora": ["c3"]});
        let r = admission_reasons(&db, crate::db::DEFAULT, 0, &node);
        assert!(r.len() == 1 && r[0].contains("outside-not-approved") && r[0].contains("c3"), "{r:?}");
        let (_, version, manifest) = db.resolve_from(crate::db::DEFAULT, "Conversation", "c3", None).unwrap().unwrap();
        let approval = crate::db::OutsideApproval { kind: "Conversation".into(), name: "c3".into(), version, project: crate::db::DEFAULT.into(), digest: crate::admission::spec_digest(&manifest), by: "owner".into(), at: String::new() };
        db.approve_outside(&approval).unwrap();
        assert!(admission_reasons(&db, crate::db::DEFAULT, 0, &node).is_empty());
    }

    #[test]
    fn a_post_is_told_its_seq_or_its_error() {
        assert_eq!(told(Some(POSTED), "posted: {\"seq\":3}").as_deref(), Some("{\"seq\":3}"));
        let reason = "message-too-long: {\"bytes\":9,\"code\":\"message-too-long\",\"limit\":4}";
        let got: Value = serde_json::from_str(&told(Some("refused"), reason).unwrap()).unwrap();
        assert_eq!(got["error"]["code"], "message-too-long");
        assert_eq!(got["error"]["limit"], 4);
        // Another refusal's reason is told as any other call's.
        assert!(told(Some("refused"), "labels-not-settable: labels are computed by drome").is_none());
        // A wait is told how many posts came, and refused as a post is (9.2).
        assert_eq!(told(Some(WAITED), "{\"posts\":2}").as_deref(), Some("{\"posts\":2}"));
        let got: Value = serde_json::from_str(&told(Some("refused"), "bad-arguments: {\"code\":\"bad-arguments\"}").unwrap()).unwrap();
        assert_eq!(got, json!({"error": {"code": "bad-arguments"}}));
    }

    #[test]
    fn a_post_loses_only_its_own_signature_at_its_start() {
        assert_eq!(unsigned("[tm] [tm] M2 [owner] M3", "tm"), "M2 [owner] M3");
        assert_eq!(unsigned("[tm n1]\n[tm n1]M2", "tm n1"), "M2");
        assert_eq!(unsigned("[tm]", "tm"), "");
        assert_eq!(unsigned("[m1] [tm] M2", "tm"), "[m1] [tm] M2");
        assert_eq!(unsigned("M2 [tm]", "tm"), "M2 [tm]");
        assert_eq!(unsigned("[owner] [owner] hi", "owner"), "hi");
    }

    #[test]
    fn an_alias_is_the_models_name() {
        assert_eq!(alias("tm@1"), "tm");
        assert_eq!(alias("shared/gpt-oss-120b-groq@3"), "gpt-oss-120b-groq");
        assert_eq!(alias("m1"), "m1");
    }

    #[test]
    fn a_push_is_signed_lines_by_conversation() {
        let joined = vec!["c1".to_string(), "c2".to_string()];
        let mut lines = BTreeMap::new();
        lines.insert("c1".to_string(), vec![line("tm n1", &json!({"text": "M1"})), line("m1", &json!({"text": "two
lines"}))]);
        lines.insert("c2".to_string(), vec![line("tm", &json!({"erased": {}}))]);
        let mut left = BTreeMap::new();
        left.insert("c1".to_string(), (1, "abc".to_string()));
        let got = carrying(&joined, &lines, &left);
        assert_eq!(got["role"], "user");
        assert_eq!(
            got["content"],
            "drome: agora c1
drome: earlier messages left out: 1; drome_read abc gives them
[tm n1] M1
[m1] two
lines

drome: agora c2
[tm] drome: this message was erased"
        );
        // A conversation with nothing for the request has no part of it.
        let only = carrying(&joined, &BTreeMap::new(), &left);
        assert_eq!(only["content"], "drome: agora c1
drome: earlier messages left out: 1; drome_read abc gives them");
    }

    #[test]
    fn a_conversation_is_refused_in_shared_and_with_other_labels() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        let m = |labels: Value| json!({"kind": "Conversation", "metadata": {"name": "c1", "version": 1}, "spec": {"description": "d", "labels": labels}});
        let declared = json!({"confidentiality": {"level": "internal"}, "use": [], "integrity": "trusted"});
        let r = registration_reasons(&db, crate::db::SHARED, &m(declared.clone())).unwrap();
        assert!(r[0].contains("conversation-not-shareable"), "{r:?}");
        assert!(registration_reasons(&db, crate::db::DEFAULT, &m(declared.clone())).unwrap().is_empty());
        db.register_in(crate::db::DEFAULT, "Conversation", "c1", Some(1), &m(declared.clone()), "owner").unwrap();
        assert_eq!(labels_of(&db, crate::db::DEFAULT, "c1").unwrap(), Some(internal_trusted()));
        assert!(registration_reasons(&db, crate::db::DEFAULT, &m(declared)).unwrap().is_empty());
        let r = registration_reasons(&db, crate::db::DEFAULT, &m(json!({"confidentiality": {"level": "private", "principal": "p-4711"}}))).unwrap();
        assert!(r[0].contains("conversation-labels-fixed"), "{r:?}");
        // Omitted, a dimension is the strictest, private to the Conversation itself.
        let bare = complete(&db, "c2", &Value::Null).unwrap();
        assert_eq!(bare.to_json()["confidentiality"], json!({"level": "private", "principal": "c2"}));
        assert!(bare.untrusted);
    }

    #[test]
    fn only_a_work_agent_not_fanned_out_joins_a_conversation_of_its_own_project() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        let c = json!({"kind": "Conversation", "metadata": {"name": "c1", "version": 1}, "spec": {"labels": {"confidentiality": {"level": "internal"}, "use": [], "integrity": "trusted"}}});
        db.register_in(crate::db::DEFAULT, "Conversation", "c1", Some(1), &c, "owner").unwrap();
        db.register_in("other", "Conversation", "c9", Some(1), &json!({"kind": "Conversation", "metadata": {"name": "c9"}, "spec": {}}), "owner").unwrap();
        let node = |extra: Value| {
            let mut n = json!({"name": "n1", "executes": "agent", "agora": ["c1"]});
            n.as_object_mut().unwrap().extend(extra.as_object().unwrap().clone());
            n
        };
        assert!(admission_reasons(&db, crate::db::DEFAULT, 0, &node(json!({}))).is_empty());
        for (extra, why) in [
            (json!({"executes": "program"}), "program"),
            (json!({"width": 3}), "fanned-out"),
            (json!({"width": {"auto": true, "max": 3}}), "fanned-out"),
            (json!({"graphRole": "fuse"}), "graph-role"),
            (json!({"graphRole": "check"}), "graph-role"),
            (json!({"graphRole": "declassify"}), "graph-role"),
        ] {
            let r = admission_reasons(&db, crate::db::DEFAULT, 0, &node(extra));
            assert!(r.len() == 1 && r[0].contains("agora-not-allowed") && r[0].contains(why) && r[0].contains("n1"), "{r:?}");
        }
        for c in ["no-such", "c9"] {
            let r = admission_reasons(&db, crate::db::DEFAULT, 0, &node(json!({"agora": [c]})));
            assert!(r.len() == 1 && r[0].contains("conversation-not-found") && r[0].contains("n1"), "{r:?}");
        }
    }
}
