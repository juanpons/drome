// SPDX-License-Identifier: Apache-2.0

//! The question router (ARCHITECTURE.md, "Question router", "drome's API, from area 4.2"; FUNCTIONAL-SPECS.md,
//! 4.2, FS-209 to FS-223, FS-353, FS-354, FS-369): holds each question, offers it along its route,
//! reserves risk classes for a person, and notifies a person within the question's labels.
//!
//! - **A question's route is fixed when it is raised** (`finish`): a person alone for a question
//!   its requirement addresses to a person, and for an approval of an act whose tool's risk class
//!   is reserved — `delete`, `spend` and `send-outside` under every policy, and the policy's
//!   `reservedForPerson` (FS-215, FS-216); otherwise the node's resolver if it declares one, then
//!   the scheduling agent if drome has one, then a person (FS-213). From area 4.8 a request's
//!   route is its own, fixed by what raised it: the session, then the owner, or the owner alone
//!   (FS-520, FS-521; requests.rs). The session's turn ends as the scheduling agent's does, once
//!   the policy's `questions.agentSeconds` have run, and an offer to the session or the owner is
//!   an entry in the inbox, as a person's is.
//! - **Each offer is an `offered` record, and each step that ends without an answer a `declined`
//!   record**, the next offer in the same append, so the order of the route is read from the log.
//!   A resolver is an attempt drome starts for the question; the scheduling agent's turn ends when
//!   it answers, passes, or its policy's `questions.agentSeconds` have run on the durable clock; a
//!   person's step does not end.
//! - **Each offer to a person is followed by one call to the policy's channel**, drome's own act
//!   on its own record: its intent names no attempt, it waits for no approval (FS-369), and it
//!   carries only where the question waits if the question's labels do not allow the channel under
//!   the policy's placement (FS-222, FS-223). drome reads nothing from a channel (FS-219).
//!   Under drome's own channel, the inbox, the call is a `notified` record instead, in the append
//!   that offers it: an entry a person reads (4.6, FS-420; inbox.rs).
//! - **Every question has a deadline** (FS-224), from its node's `questions`, else its policy's,
//!   else the base policy's, which drome is started with; admission rejects a job that would have
//!   none (FS-225). **At its deadline, unanswered, it expires** (FS-226): an `expired` record, and
//!   what its action does, in one append â€” the node failed, the declared default taken as its
//!   answer, or every node waiting on it cancelled; an approval is denied, whatever it declares
//!   (FS-227). The router looks every 250 ms, at once after the clock seam moves the clock, and
//!   at startup before drome answers, so a deadline that passed while drome was stopped acts once
//!   (FS-228); the `expired` record is what makes it once.
use std::sync::Arc;
use std::time::Duration;

use axum::http::StatusCode;
use serde_json::{Value, json};

use crate::Drome;
use crate::admission::tool_class;
use crate::canon;
use crate::db::QuestionRow;
use crate::labels::Labels;
use crate::records::*;
use crate::runner::{self, Attempt, Ending, Resolved};

pub const RESOLVER: &str = "resolver";
pub const SCHEDULER: &str = "scheduler";
pub const PERSON: &str = "person";

/// drome's own notification channel, a reserved name, never a Tool (4.6, FS-419, FS-425).
pub const INBOX: &str = "inbox";

/// The risk classes the base policy reserves for a person under every policy (FS-216).
pub const RESERVED: &[&str] = &["delete", "spend", "send-outside"];

/// How long a question is offered to the scheduling agent when its policy says nothing (FS-213).
pub const AGENT_SECONDS: u64 = 600;

/// How often the router looks at the open questions, besides whenever an append wakes it.
const TICK: Duration = Duration::from_millis(250);

// --- what a question records

/// Fills in what a question records beyond what raised it: its route, the nodes waiting on it,
/// its deadline and expiry action, and its labels (FS-209, FS-213, FS-215, FS-216, FS-221). What
/// raised it gives the rest, whom it is addressed to among them.
pub fn finish(d: &Drome, job: &str, q: &mut Question) {
    if let Err(e) = try_finish(d, job, q) {
        d.log(format!("{job}: the question {} could not be given its route: {e}", q.question));
    }
}

fn try_finish(d: &Drome, job: &str, q: &mut Question) -> Result<(), String> {
    let declaration = runner::declaration(d, job)?;
    let decl = runner::node_decl(&declaration, &q.node);
    let j = d.db.job(job).map_err(|e| e.to_string())?.ok_or_else(|| format!("no job {job}"))?;
    let policy = runner::policy(d, &j.policy)?;
    let routed = q.addressed_to == RESOLVER || (q.raised_by == "approval" && !reserved(d, job, &q.node, q, &policy.spec)?);
    let request = q.raised_by == crate::requests::REQUEST;
    let mut route = Vec::new();
    if request {
        // A request's route is what raised it fixed: no resolver, no scheduling agent (4.8).
        route = q.route.clone();
    } else if routed {
        if decl.get("resolver").is_some_and(|r| r.is_object()) {
            route.push(RESOLVER.to_string());
        }
        if d.scheduling_agent.is_some() {
            route.push(SCHEDULER.to_string());
        }
    }
    if !request {
        route.push(PERSON.to_string());
    }
    // `addressedTo` stays whom its requirement addresses it to, `resolver` or `person`, whoever the
    // route offers it to first; it is never `scheduler` (ARCHITECTURE.md, "The route").
    q.route = route;
    // The node and every node that reads its output, directly or through others (FS-209).
    let mut waiting: Vec<String> = q.waiting.clone();
    if !waiting.contains(&q.node) {
        waiting.insert(0, q.node.clone());
    }
    let nodes = declaration["spec"]["nodes"].as_array().cloned().unwrap_or_default();
    let mut i = 0;
    while i < waiting.len() {
        let from = waiting[i].clone();
        for n in &nodes {
            let name = n["name"].as_str().unwrap_or_default().to_string();
            if !waiting.contains(&name) && crate::admission::sources_of(n).contains(&from) {
                waiting.push(name);
            }
        }
        i += 1;
    }
    q.waiting = waiting;
    // Its deadline, expiry action and default: the node's, else its policy's, else the base
    // policy's (ARCHITECTURE.md, "Deadlines").
    let declares = |v: &&Value| v["deadlineSeconds"].as_u64().is_some();
    let base = d.base_questions();
    let questions = [&decl["questions"], &policy.spec["questions"], &base].into_iter().find(declares).cloned().unwrap_or(Value::Null);
    if let Some(secs) = questions["deadlineSeconds"].as_u64() {
        q.deadline = Some(crate::db::at(crate::db::clock() + Duration::from_secs(secs)));
    }
    if let Some(on) = questions["onExpiry"].as_str() {
        q.on_expiry = Some(on.to_string());
        if on == DEFAULT {
            q.default = questions.get("default").cloned();
        }
    }
    // Its labels: what the attempt that raised it had read (FS-156, FS-221).
    let labels = match &q.attempt {
        Some(a) => crate::labels::read_by(d, job, a, &[])?,
        None => Labels::public(),
    };
    q.labels = Some(labels.to_json());
    Ok(())
}

/// Whether an approval's act is in a risk class reserved for a person: the tool's `riskClass`
/// is one of the three the base policy reserves, or one the policy's `reservedForPerson` lists.
fn reserved(d: &Drome, job: &str, node: &str, q: &Question, policy: &Value) -> Result<bool, String> {
    let Some(tool) = q.names.as_ref().and_then(|n| n.tool.clone()) else { return Ok(false) };
    // The question names the call as a model is offered it, `<tool>_<call>` (11.1).
    let (name, call) = crate::server_tools::split_offered(&tool);
    let name = name.split('@').next().unwrap_or(name).to_string();
    // The version the node was admitted with, else the newest.
    let admitted = d.db.node(job, node).map_err(|e| e.to_string())?.map(|n| n.tools).unwrap_or_default();
    let reference = admitted
        .into_iter()
        .find(|t| {
            let (base, c) = crate::server_tools::split_ref(t);
            base.split('@').next() == Some(name.as_str()) && (c == call || c.is_none())
        })
        .unwrap_or_else(|| name.clone());
    let pairs = runner::resolve_pairs_for(d, job, &reference).unwrap_or_default();
    let spec = pairs.iter().find(|p| p.call.as_deref() == call || call.is_none()).map(|r| r.spec.clone()).unwrap_or(Value::Null);
    Ok(reserved_risk(&spec, policy))
}

/// Whether a tool's risk class is reserved for a person under `policy` (a policy's spec): one of
/// the three the base policy reserves, or one its `reservedForPerson` or base rules list
/// (FS-215, FS-216). A tool with no risk class is reserved by none.
pub fn reserved_risk(tool_spec: &Value, policy: &Value) -> bool {
    let Some(risk) = tool_spec["riskClass"].as_str() else { return false };
    // The two lists are read together, with the base policy's three (5.2).
    let in_list = |v: &Value| v.as_array().into_iter().flatten().any(|c| c.as_str() == Some(risk));
    let listed = in_list(&policy["reservedForPerson"]) || in_list(&policy["baseRules"]["reservedClasses"]);
    RESERVED.contains(&risk) || listed
}

/// A question's record, as it was raised.
pub fn record_of(d: &Drome, job: &str, question: &str) -> Result<Option<Value>, String> {
    let recs = d.db.records_where(job, Question::KIND, "question", question).map_err(|e| e.to_string())?;
    Ok(recs.into_iter().next().map(|(_, _, b)| b))
}

/// The labels a question records, or none restricting it for a question raised before area 4.2.
pub fn labels_of(record: &Value) -> Labels {
    Labels::parse(&record["labels"]).unwrap_or_else(Labels::public)
}

// --- who answers, and who reads

/// A refusal of the API, as a status, a code and a reason.
pub type Refusal = (StatusCode, &'static str, String);

/// Who is answering `q` as `user`, if they may (ARCHITECTURE.md, "Who answers"): the scheduling
/// agent while the question is offered to it, and never one reserved for a person (FS-217); a
/// person the policy's `approvers` name, at any point of the route.
pub fn answerer(agent: Option<&str>, approvers: &[String], q: &QuestionRow, user: &str) -> Result<AnsweredBy, Refusal> {
    if agent == Some(user) {
        if q.for_person_alone() {
            return Err((StatusCode::FORBIDDEN, "reserved-for-person", format!("{} is reserved for a person, and {user} is the scheduling agent", q.question)));
        }
        if q.at() != Some(SCHEDULER) {
            return Err((StatusCode::FORBIDDEN, "not-an-answerer", format!("{} is not offered to the scheduling agent now", q.question)));
        }
        return Ok(AnsweredBy { kind: SCHEDULER.into(), identity: user.into() });
    }
    if approvers.iter().any(|a| a == user) {
        return Ok(AnsweredBy { kind: PERSON.into(), identity: user.into() });
    }
    Err((StatusCode::FORBIDDEN, "not-an-answerer", format!("{user} is not one of the people the policy's approvers name")))
}

/// Whether `user` may read a question labelled `labels` of `job` (FS-221): for each principal it
/// is private to, one the policy's `readers` list for it, or for the job's own principal, one of
/// its approvers or the scheduling agent. A question that is not private, anyone may read.
pub fn may_read(agent: Option<&str>, job: &str, policy: &Value, labels: &Labels, user: &str) -> bool {
    if labels.level != "private" {
        return true;
    }
    let approvers: Vec<&str> = policy["approvers"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
    labels.principals.iter().all(|p| {
        if p == job {
            return approvers.contains(&user) || agent == Some(user);
        }
        policy["readers"]
            .as_array()
            .into_iter()
            .flatten()
            .filter(|r| r["principal"] == p.as_str())
            .any(|r| r["people"].as_array().into_iter().flatten().any(|x| x.as_str() == Some(user)))
    })
}

/// Who reads a question, beside their name: the owner, and whether as the session, which reads
/// with the owner's credentials (4.8, 5.24).
#[derive(Clone, Copy, Debug, Default)]
pub struct Who {
    pub owner: bool,
    pub session: bool,
}

/// The principals of a private question whose readers leave `user` out (5.24, FS-708, FS-709,
/// amending FS-221): for a principal the policy's `readers` give no entry, the owner and the
/// session read; an entry decides alone, its `people` naming people, and `session` for the
/// session. What is private to the job itself its approvers and the scheduling agent read.
pub fn cut_by(agent: Option<&str>, job: &str, policy: &Value, labels: &Labels, user: &str, who: Who) -> Vec<String> {
    if labels.level != "private" {
        return vec![];
    }
    let approvers: Vec<&str> = policy["approvers"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
    labels
        .principals
        .iter()
        .filter(|p| {
            if p.as_str() == job {
                return !(approvers.contains(&user) || agent == Some(user));
            }
            let entries: Vec<&Value> = policy["readers"].as_array().into_iter().flatten().filter(|r| r["principal"] == p.as_str()).collect();
            if entries.is_empty() {
                return !(who.owner || who.session);
            }
            let me = if who.session { crate::requests::SESSION } else { user };
            !entries.iter().any(|r| r["people"].as_array().into_iter().flatten().any(|x| x.as_str() == Some(me)))
        })
        .cloned()
        .collect()
}

/// The principals of a private question someone may not read, for the refusal.
pub fn principals(labels: &Labels) -> Vec<String> {
    labels.principals.iter().cloned().collect()
}

// --- the route

/// Looks at the open questions every 250 ms, and whenever an append raises or moves one or the
/// clock seam moves the clock: each whose deadline has passed expires, and the rest go on along
/// their routes.
pub fn spawn(d: &Arc<Drome>) {
    let d = d.clone();
    tokio::spawn(async move {
        loop {
            tokio::select! {
                _ = tokio::time::sleep(TICK) => {}
                _ = d.db.questions.notified() => {}
            }
            expire_due(&d).await;
            route(&d).await;
        }
    });
}

/// Offers each open question that waits for its next step, and ends the scheduling agent's turn on
/// each whose time with it has run out.
pub async fn route(d: &Arc<Drome>) {
    let open = match d.db.open_questions() {
        Ok(q) => q,
        Err(e) => return d.log(format!("the open questions could not be read: {e}")),
    };
    for (job, q) in open {
        let done = if q.offers == q.declines {
            offer_next(d, &job, &q).await
        } else if q.at() == Some(SCHEDULER) && agent_time_up(d, &job, &q) {
            let secs = agent_seconds(d, &job);
            decline(d, &job, &q, "timeout", &format!("the scheduling agent did not answer or pass within {secs} s")).await
        } else if q.at() == Some(crate::requests::SESSION) && agent_time_up(d, &job, &q) {
            // A closed session must not hold a node: its request passes to the owner (FS-520).
            let secs = agent_seconds(d, &job);
            decline(d, &job, &q, "timeout", &format!("the session did not respond within {secs} s")).await
        } else {
            Ok(())
        };
        if let Err(e) = done {
            d.log(format!("{job}: the question {} could not be routed: {e}", q.question));
        }
    }
}

/// How long the job's policy offers a question to the scheduling agent (FS-213).
fn agent_seconds(d: &Drome, job: &str) -> u64 {
    let policy = d.db.job(job).ok().flatten().and_then(|j| runner::policy(d, &j.policy).ok());
    policy.and_then(|p| p.spec["questions"]["agentSeconds"].as_u64()).unwrap_or(AGENT_SECONDS)
}

fn agent_time_up(d: &Drome, job: &str, q: &QuestionRow) -> bool {
    let Some(at) = q.offered_at.as_deref().and_then(|t| humantime::parse_rfc3339(t).ok()) else { return false };
    crate::db::clock().duration_since(at).unwrap_or_default() >= Duration::from_secs(agent_seconds(d, job))
}

/// Offers the question to the step after those that declined it: a resolver is started for it; the
/// scheduling agent is offered it; a person is offered it and notified.
async fn offer_next(d: &Arc<Drome>, job: &str, q: &QuestionRow) -> Result<(), String> {
    let _routing = d.routing.lock().await;
    let Some(q) = fresh(d, job, q)? else { return Ok(()) };
    // A question of a job that has ended goes no further: the job's end closes it (FS-436, issues
    // #139 and #146).
    if crate::cancellation::job_ended(d, job) {
        return Ok(());
    }
    match q.route.get(q.declines as usize).map(String::as_str) {
        // A resolver that cannot be started has not answered: the question goes on without it.
        Some(RESOLVER) => match start_resolver(d, job, &q).await {
            Err(e) => {
                d.log(format!("{job}: a resolver for {} could not be started: {e}", q.question));
                let mut now = d.db.question(job, &q.question).map_err(|e| e.to_string())?.unwrap_or(q);
                if now.offers == now.declines {
                    let offered = Offered { question: now.question.clone(), to: RESOLVER.into(), attempt: None };
                    append_if_unmoved(d, job, &now, vec![offered.record()])?;
                    now = d.db.question(job, &now.question).map_err(|e| e.to_string())?.unwrap_or(now);
                }
                decline_held(d, job, &now, RESOLVER, &format!("the resolver could not be started: {e}"))
            }
            ok => ok,
        },
        Some(_) => {
            let (recs, call) = step_records(d, job, &q, q.declines as usize)?;
            if append_if_unmoved(d, job, &q, recs)? {
                if let Some(call) = call {
                    spawn_notify(d, job, call);
                }
            }
            Ok(())
        }
        None => Ok(()),
    }
}

/// The question as it is now, if it is still open and where `q` saw it.
fn fresh(d: &Drome, job: &str, q: &QuestionRow) -> Result<Option<QuestionRow>, String> {
    let now = d.db.question(job, &q.question).map_err(|e| e.to_string())?;
    Ok(now.filter(|n| n.open && n.offers == q.offers && n.declines == q.declines))
}

/// Appends `recs` if the question is still open and has moved on neither by an offer nor by a
/// decline since `q` was read. Returns whether it appended them.
fn append_if_unmoved(d: &Drome, job: &str, q: &QuestionRow, recs: Vec<Record>) -> Result<bool, String> {
    let mut appended = false;
    d.db
        .append_with(job, "", |tx, _| {
            let row: Option<(i64, i64, i64)> = tx
                .query_row(
                    "SELECT open, offers, declines FROM question WHERE job_id = ?1 AND question = ?2",
                    rusqlite::params![job, q.question],
                    |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)),
                )
                .ok();
            if row != Some((1, q.offers as i64, q.declines as i64)) {
                return Ok(vec![]);
            }
            appended = true;
            Ok(recs)
        })
        .map_err(|e| e.to_string())?;
    Ok(appended)
}

/// A notification to make, once its intent is recorded.
pub struct Notify {
    pub call: String,
    pub tool: Resolved,
    pub arguments: Value,
}

/// The records that offer the question to step `k` of its route, the scheduling agent, a person,
/// the session or the owner, and for a person or the owner the intent of the notification that
/// follows, which is returned to be made once they are appended. Under the inbox, an offer to a
/// person, the session or the owner is an entry instead (4.6, 4.8).
fn step_records(d: &Drome, job: &str, q: &QuestionRow, k: usize) -> Result<(Vec<Record>, Option<Notify>), String> {
    step_records_of(d, job, q, k, None)
}

/// The records that offer a question being raised to the first step of its route, in the append
/// that raises it: a request is offered when it is raised (4.8, FS-519, FS-521). `record` is the
/// question's record, not yet in the log. The notification, if any, is made once they are appended.
pub fn first_offer(d: &Drome, job: &str, q: &Question, record: &Value) -> Result<(Vec<Record>, Option<Notify>), String> {
    let row = QuestionRow {
        question: q.question.clone(),
        node: q.node.clone(),
        open: true,
        raised_by: q.raised_by.clone(),
        attempt: q.attempt.clone(),
        names: q.names.clone(),
        addressed_to: q.addressed_to.clone(),
        route: q.route.clone(),
        offers: 0,
        declines: 0,
        offered_to: None,
        offered_at: None,
        deadline: q.deadline.clone(),
        expired: false,
        closed: None,
    };
    step_records_of(d, job, &row, 0, Some(record))
}

/// `step_records`, with the question's record given when it is not yet in the log.
fn step_records_of(d: &Drome, job: &str, q: &QuestionRow, k: usize, record: Option<&Value>) -> Result<(Vec<Record>, Option<Notify>), String> {
    let to = q.route.get(k).cloned().unwrap_or_else(|| PERSON.into());
    let mut recs = vec![Offered { question: q.question.clone(), to: to.clone(), attempt: None }.record()];
    let session = to == crate::requests::SESSION;
    if !(to == PERSON || to == crate::requests::OWNER || session) {
        return Ok((recs, None));
    }
    let tool = match channel(d, job)? {
        // The session reads its requests from the inbox alone: a channel's Tool notifies people.
        Channel::Tool(_) if session => return Ok((recs, None)),
        Channel::Tool(tool) => tool,
        // An entry in the inbox, numbered by the append (FS-420): no intent, no settlement.
        Channel::Inbox => {
            recs.push(Notified { question: q.question.clone(), offer: q.offers + 1, channel: INBOX.into(), seq: 0 }.record());
            return Ok((recs, None));
        }
    };
    let arguments = notification(d, job, q, &tool, record)?;
    let digest = d.store.put(&canon::to_vec(&arguments)).map_err(|e| e.to_string())?;
    let class = tool_class(&tool.spec);
    let secret = crate::proxy::credential(d, job, &tool).map_err(|f| f.reason)?.map(|(s, _)| s);
    let call = format!("{}-n{}", q.question, q.offers + 1);
    let intent = NotifyIntent {
        call: call.clone(),
        by: "drome".into(),
        node: q.node.clone(),
        question: q.question.clone(),
        target: Target { kind: "tool".into(), name: tool.name.clone(), version: Some(tool.version), call: tool.call.clone() },
        compensation: (class == "acts").then(|| crate::proxy::compensation(d, job, &tool)),
        class,
        secret,
        arguments: digest,
    };
    recs.push(intent.record());
    Ok((recs, Some(Notify { call, tool, arguments })))
}

/// Where a person is notified: a Tool drome calls, or drome's own inbox.
enum Channel {
    Tool(Resolved),
    Inbox,
}

/// The job's channel: the one its admission resolved, else the base policy's: the Tool drome is
/// started with, else the inbox (FS-419).
fn channel(d: &Drome, job: &str) -> Result<Channel, String> {
    let admitted = d.db.bodies(job, Admitted::KIND).map_err(|e| e.to_string())?;
    let pinned = admitted.first().and_then(|a| a["notify"].as_str().map(str::to_string));
    match pinned.or_else(|| d.notify.clone()) {
        Some(r) if r == INBOX => Ok(Channel::Inbox),
        // A channel names its Tool (11.1): one that lists calls is called by its first.
        Some(r) => runner::resolve_pairs_for(d, job, &r)?.into_iter().next().map(Channel::Tool).ok_or_else(|| format!("the channel {r} lists no call")),
        None => Ok(Channel::Inbox),
    }
}

/// What a notification carries (FS-222, FS-223): the job, the question and where it waits, and
/// what it asks — or, where its labels do not allow the channel under the policy's placement,
/// only the job, the question and where it waits.
fn notification(d: &Drome, job: &str, q: &QuestionRow, tool: &Resolved, record: Option<&Value>) -> Result<Value, String> {
    let record = match record {
        Some(r) => r.clone(),
        None => record_of(d, job, &q.question)?.unwrap_or(Value::Null),
    };
    let where_ = format!("/v0/jobs/{job}/questions/{}", q.question);
    let mut out = json!({"job": job, "question": q.question, "where": where_});
    let j = d.db.job(job).map_err(|e| e.to_string())?.ok_or_else(|| format!("no job {job}"))?;
    let policy = runner::policy(d, &j.policy)?;
    let labels = labels_of(&record);
    if crate::labels::placed(&policy.spec, &labels.level, "tools", &tool.name) {
        out["node"] = json!(q.node);
        out["needed"] = record["needed"].clone();
        out["why"] = record["why"].clone();
        out["options"] = record["options"].clone();
    }
    Ok(out)
}

/// Makes a notification whose intent is recorded, in a task of its own.
pub fn spawn_notify(d: &Arc<Drome>, job: &str, n: Notify) {
    let (d, job) = (d.clone(), job.to_string());
    tokio::spawn(async move {
        if let Err(e) = notify(&d, &job, &n).await {
            d.log(format!("{job}: the notification {} could not be recorded: {e}", n.call));
        }
    });
}

/// drome's own call to the channel, once: its catalogue entry and settlement after it returns, as
/// any call's (1.1); an act whose request failed is closed `unknown`, since it may have acted.
async fn notify(d: &Arc<Drome>, job: &str, n: &Notify) -> Result<(), String> {
    let class = tool_class(&n.tool.spec);
    if class == "sandbox" {
        let rec = Closing::of(&n.call, "interrupted", "a sandbox tool runs in an attempt's sandbox unit, and a notification has no attempt");
        d.db.append(job, "", &[rec.record()]).map_err(|e| e.to_string())?;
        return Ok(());
    }
    let secret = crate::proxy::credential(d, job, &n.tool).map_err(|f| f.reason)?;
    let key = (n.tool.spec["idempotencyKey"] == "supported").then_some(n.call.as_str());
    let endpoint = n.tool.spec["endpoint"].as_str().unwrap_or_default();
    let wait = crate::gateway::timeout_of(&n.tool.spec);
    let made = crate::mcp::call(&d.http, endpoint, n.tool.served_name(), &n.arguments, key, secret.as_ref().map(|(_, v)| v.as_str()), wait).await;

    let exchange = match made {
        Ok(x) => x,
        Err(e) if class == "acts" => {
            let rec = Closing::of(&n.call, "unknown", format!("the notification's request failed: {}", e.message));
            d.db.append(job, "", &[rec.record()]).map_err(|e| e.to_string())?;
            return Ok(());
        }
        Err(e) => crate::mcp::Exchange {
            output: canon::to_vec(&json!({"content": [{"type": "text", "text": format!("the tool could not be reached: {}", e.message)}], "isError": true})),
            lines: vec![json!({"error": e.message})],
            is_error: true,
        },
    };
    let output = d.store.put(&exchange.output).map_err(|e| e.to_string())?;
    let j = d.db.job(job).map_err(|e| e.to_string())?.ok_or_else(|| format!("no job {job}"))?;
    let policy = runner::policy(d, &j.policy)?;
    crate::labels::record(&d.db, &output, &crate::labels::tool_result(job, &policy.spec, &n.tool.spec))?;
    let host = crate::projects::detail_host_of_job(d, job);
    let (reference, detail) = d.details.write(&host, job, &n.call, &exchange.lines).map_err(|e| e.to_string())?;
    let recs = [
        Catalogue { call: n.call.clone(), reference, digest: detail, host, labels: json!({}) }.record(),
        Settlement::of(&n.call, output).record(),
    ];
    d.db.settle_if_open(job, &n.call, &recs).map_err(|e| e.to_string())?;
    d.log(format!("{job}: notified through {}: {}", n.tool.name, n.call));
    Ok(())
}

/// Ends the step the question is offered to without an answer, `by` whoever declined it, and
/// offers it to the next step in the same append.
pub async fn decline(d: &Arc<Drome>, job: &str, q: &QuestionRow, by: &str, reason: &str) -> Result<(), String> {
    let _routing = d.routing.lock().await;
    decline_held(d, job, q, by, reason)
}

/// `decline`, with the routing lock held.
fn decline_held(d: &Arc<Drome>, job: &str, q: &QuestionRow, by: &str, reason: &str) -> Result<(), String> {
    let Some(q) = fresh(d, job, q)? else { return Ok(()) };
    if q.offers <= q.declines {
        return Ok(());
    }
    let mut recs = vec![Declined { question: q.question.clone(), by: by.into(), reason: reason.into() }.record()];
    let next = q.declines as usize + 1;
    // A resolver is only ever a route's first step: what follows it is offered here.
    let mut call = None;
    if next < q.route.len() && q.route[next] != RESOLVER {
        let moved = QuestionRow { declines: q.declines + 1, ..q.clone() };
        let (more, n) = step_records(d, job, &moved, next)?;
        recs.extend(more);
        call = n;
    }
    if append_if_unmoved(d, job, &q, recs)? {
        d.log(format!("{job}: {} declined by {by}: {reason}", q.question));
        if let Some(n) = call {
            spawn_notify(d, job, n);
        }
    }
    Ok(())
}

/// The scheduling agent passes a question offered to it: it goes on along its route at once.
pub async fn pass(d: &Arc<Drome>, job: &str, q: &QuestionRow, user: &str) -> Result<(), Refusal> {
    let _routing = d.routing.lock().await;
    let now = d.db.question(job, &q.question).map_err(|e| internal(e.to_string()))?.unwrap_or_else(|| q.clone());
    if d.scheduling_agent.as_deref() != Some(user) || !now.open || now.at() != Some(SCHEDULER) {
        return Err((StatusCode::FORBIDDEN, "not-offered", format!("{} is not offered to {user}", q.question)));
    }
    decline_held(d, job, &now, user, "the scheduling agent passed it").map_err(internal)
}

fn internal(e: String) -> Refusal {
    (StatusCode::INTERNAL_SERVER_ERROR, "internal", e)
}

// --- expiry

/// The expiry actions a node or a policy declares (FS-226), and what an approval's expiry does
/// whatever it declares (FS-227).
pub const FAIL: &str = "fail";
pub const DEFAULT: &str = "default";
pub const CANCEL_SUBGRAPH: &str = "cancelSubgraph";
pub const DENY: &str = "deny";
/// What an acceptance question's expiry does, whatever it declares: the job is abandoned, naming
/// it (FS-357). An amendment's expiry leaves the contract as it is.
pub const ABANDON: &str = "abandon";
pub const LAPSE: &str = "lapse";

/// Expires every open question whose deadline has passed on the durable clock, unanswered
/// (ARCHITECTURE.md, "Expiry").
pub async fn expire_due(d: &Arc<Drome>) {
    // A question whose text an erasure took expires whatever its deadline: here too, so that one
    // an erasure left open when drome stopped expires at the next start (OQ-22).
    expire_erased(d).await;
    let open = match d.db.open_questions() {
        Ok(q) => q,
        Err(e) => return d.log(format!("the open questions could not be read for their deadlines: {e}")),
    };
    let now = crate::db::now();
    for (job, q) in open {
        if q.deadline.as_deref().is_some_and(|t| t <= now.as_str()) {
            if let Err(e) = expire(d, &job, &q, None).await {
                d.log(format!("{job}: the question {} could not expire: {e}", q.question));
            }
        }
    }
}

/// What a question's expiry does: `deny` for an approval â€” and for a declassification, which
/// likewise releases only on an allow â€” whatever it declares; otherwise what it declares.
pub fn expiry_action(raised_by: &str, declared: Option<&str>) -> &'static str {
    if raised_by == "approval" || raised_by == crate::labels::DECLASSIFY {
        return DENY;
    }
    if raised_by == crate::acceptance::RAISED_BY {
        return ABANDON;
    }
    if raised_by == crate::acceptance::AMENDMENT {
        return LAPSE;
    }
    match declared {
        Some(DEFAULT) => DEFAULT,
        Some(CANCEL_SUBGRAPH) => CANCEL_SUBGRAPH,
        _ => FAIL,
    }
}

/// Expires at once every open question whose written text an erasure took, naming the erasure:
/// with its options gone, no answer could be checked against them (OQ-22). Its action is what
/// its deadline's would be, an approval denied.
pub async fn expire_erased(d: &Arc<Drome>) {
    let open = match d.db.open_questions() {
        Ok(q) => q,
        Err(e) => return d.log(format!("the open questions could not be read for erased text: {e}")),
    };
    for (job, q) in open {
        let erasure = match record_of(d, &job, &q.question) {
            Ok(Some(r)) => r.get(crate::texts::ERASED).and_then(|e| e["erasure"].as_i64()),
            Ok(None) => None,
            Err(e) => {
                d.log(format!("{job}: the question {} could not be read: {e}", q.question));
                None
            }
        };
        if let Some(erasure) = erasure {
            if let Err(e) = expire(d, &job, &q, Some(erasure)).await {
                d.log(format!("{job}: the question {}, whose text erasure {erasure} took, could not expire: {e}", q.question));
            }
        }
    }
}

/// Expires the question `q`, if it is still open: its `expired` record and what its action does,
/// in one append. Then any resolver still running for it is stopped, its output ignored, and any
/// attempt still running of a node the action ended is cancelled. `erasure` is the erasure that
/// took its text, when that is why it expires.
async fn expire(d: &Arc<Drome>, job: &str, q: &QuestionRow, erasure: Option<i64>) -> Result<(), String> {
    let ended = {
        let _routing = d.routing.lock().await;
        let Some(q) = d.db.question(job, &q.question).map_err(|e| e.to_string())?.filter(|n| n.open) else { return Ok(()) };
        let record = record_of(d, job, &q.question)?.unwrap_or(Value::Null);
        let action = expiry_action(&q.raised_by, record["onExpiry"].as_str());
        let expired = Expired { question: q.question.clone(), action: action.into(), erasure }.record();
        match erasure {
            Some(e) => d.log(format!("{job}: {} expired, its text taken by erasure {e}: {action}", q.question)),
            None => d.log(format!("{job}: {} expired unanswered: {action}", q.question)),
        }
        // A `no-placement` question takes `fail` on expiry, as its answer would fail the node, and
        // never `retry`, which could loop (6.4).
        let no_placement = q.raised_by == crate::placement::NO_PLACEMENT && (action == FAIL || record["default"] == "retry");
        match action {
            _ if no_placement => {
                let g = crate::approval::Given::of(json!(FAIL), AnsweredBy::expiry(), vec![expired]);
                crate::approval::given(d, job, &q, g).await?;
                vec![q.node.clone()]
            }
            DENY | DEFAULT => {
                let answer = if action == DENY { json!(DENY) } else { record["default"].clone() };
                let g = crate::approval::Given::of(answer, AnsweredBy::expiry(), vec![expired]);
                crate::approval::given(d, job, &q, g).await?;
                vec![]
            }
            // The job is abandoned, naming the question: not discharged, whatever a default says
            // (FS-357). Everything else still running stops with it.
            ABANDON => {
                let (more, nodes) = crate::acceptance::abandon_records(d, job, &q)?;
                let mut recs = vec![expired];
                recs.extend(more);
                d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
                nodes
            }
            // An amendment nobody answered changes nothing.
            LAPSE => {
                d.db.append(job, "", &[expired]).map_err(|e| e.to_string())?;
                vec![]
            }
            _ => {
                // `fail` ends the node; `cancelSubgraph` every node waiting on the question, the
                // blocked one with them. A node that has ended already is left as it is.
                let (nodes, state) = if action == FAIL {
                    (vec![q.node.clone()], "failed")
                } else {
                    let waiting: Vec<String> = record["waiting"].as_array().into_iter().flatten().filter_map(Value::as_str).map(str::to_string).collect();
                    (if waiting.is_empty() { vec![q.node.clone()] } else { waiting }, "cancelled")
                };
                let mut recs = vec![expired];
                let mut ended = Vec::new();
                for n in nodes {
                    let row = d.db.node(job, &n).map_err(|e| e.to_string())?;
                    if row.is_some_and(|r| ["success", "failed", "cancelled", "unknown"].contains(&r.state.as_str())) {
                        continue;
                    }
                    let mut rec = NodeState::new(&n, state, Some(state));
                    rec.reason = Some(if action == FAIL { "expired".to_string() } else { format!("{} expired unanswered", q.question) });
                    recs.push(rec.record());
                    ended.push(n);
                }
                d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
                ended
            }
        }
    };
    stop_resolvers(d, job, &q.question).await;
    let running: Vec<Arc<Attempt>> = d
        .attempts
        .lock()
        .unwrap()
        .values()
        .filter(|a| a.job == job && a.resolves.is_none() && ended.contains(&a.node) && !a.is_ended())
        .cloned()
        .collect();
    for a in running {
        runner::end(d, &a, Ending::cancelled_only(format!("{} expired, and its node ended", q.question))).await;
    }
    // An owner may have waited for a node the expiry ended (FS-239).
    crate::growth::finish_owners(d, job).await;
    Ok(())
}

// --- resolvers

/// The node a resolver attempt belongs to, as its declaration holds it: the node's own, with the
/// resolver's instructions and inputs where it declares them, run as an agent (ARCHITECTURE.md,
/// "Resolvers").
pub fn resolver_decl(node: &Value) -> Value {
    let r = &node["resolver"];
    let mut decl = node.clone();
    if let Some(o) = decl.as_object_mut() {
        for k in ["resolver", "width", "attemptModels", "fuse", "graphRole", "program", "checkpoint", "carriesOut", "proposes", "recovery"] {
            o.remove(k);
        }
        o.insert("executes".into(), json!("agent"));
        if let Some(i) = r.get("instructions") {
            o.insert("instructions".into(), i.clone());
        }
        if let Some(i) = r.get("inputs") {
            o.insert("inputs".into(), i.clone());
        }
    }
    decl
}

/// What a resolver reads: its own inputs, each as it is now — a Dataset's items, another node's
/// current output — or, where it declares none, the node's.
pub fn resolver_inputs(d: &Drome, job: &str, node: &Value) -> Result<Vec<ReadyInput>, String> {
    let Some(inputs) = node["resolver"]["inputs"].as_array() else {
        return runner::ready_inputs(d, job, node["name"].as_str().unwrap_or_default());
    };
    let mut out = Vec::new();
    for i in inputs {
        if let Some(ds) = i["dataset"].as_str() {
            // At the job's pinned version, or the version now if the job pins none of it (7.1).
            out.extend(runner::dataset_inputs(d, &runner::project_of(d, job), ds, runner::pinned_version(d, job, ds)?)?);
        } else if let Some(from) = i["from"].as_str() {
            if let Some((artifact, attempt)) = crate::staleness::current_output(d, job, from)? {
                out.push(ReadyInput { from: from.into(), artifact, produced_by: Some(attempt), reused: Some(true), dataset: None, branch: None, attempt: None, earlier_round: None, round: None, import: None, version: None, model: None, item: None, path: None, supersedes: None, generation: None, output: None });
            }
        }
    }
    Ok(out)
}

/// Starts a resolver for the question, in the append that offers it the question: an attempt whose
/// `attempt-started` names the question it resolves, on the resolver's model or the node's. It is
/// claimed, leased and fenced as any attempt, and runs in a unit of its own.
async fn start_resolver(d: &Arc<Drome>, job: &str, q: &QuestionRow) -> Result<(), String> {
    let declaration = runner::declaration(d, job)?;
    let node = runner::node_decl(&declaration, &q.node);
    let admitted = runner::admitted_node(d, job, &q.node)?;
    let resolver = admitted.as_ref().and_then(|n| n.resolver.clone()).unwrap_or(Value::Null);
    let model = resolver["model"].as_str().map(str::to_string).or_else(|| admitted.as_ref().and_then(|n| n.model.clone()));
    let Some(model) = model else {
        return Err("it has no model to run on: neither it nor its node declares one".into());
    };
    let j = d.db.job(job).map_err(|e| e.to_string())?.ok_or_else(|| format!("no job {job}"))?;
    let policy = runner::policy(d, &j.policy)?;
    let profile = d.seams.profile();
    if policy.isolation() == "full" && profile.isolation() != "full" {
        return Err("the policy requires full isolation, and units start with partial isolation".into());
    }
    let decl = resolver_decl(&node);
    let spec = runner::resolve_for(d, job, "Model", &model)?.spec;
    let id = {
        let _starting = d.starting.lock().unwrap();
        // A job cancelled or ended meanwhile starts no resolver: its end would not stop one
        // recorded after it (issues #139 and #146).
        if crate::cancellation::job_ended(d, job) {
            return Ok(());
        }
        // Nor does a suspended one: the question stays where it is, and the router's next look
        // after the resumption starts its resolver (5.14).
        if d.db.suspension(job).map_err(|e| e.to_string())?.is_some() {
            return Ok(());
        }
        let n = d.db.count("SELECT COUNT(*) FROM attempt WHERE job_id = ?1", job).map_err(|e| e.to_string())?;
        let id = format!("{job}-a{}", n + 1);
        let started = AttemptStarted {
            attempt: id.clone(),
            node: q.node.clone(),
            replaces: None,
            identity: Identity { job: job.into(), job_version: j.version, node: q.node.clone(), attempt: id.clone(), policy_version: j.policy.clone(), ..Default::default() },
            model: Some(model.clone()),
            isolation: profile.isolation().into(),
            budget: Some(crate::context::budget(&decl, &policy.spec, &spec)),
            recovery: None,
            branch: None,
            round: None,
            resolves: Some(q.question.clone()),
            role: None,
            resources: None,
        };
        let offered = Offered { question: q.question.clone(), to: RESOLVER.into(), attempt: Some(id.clone()) };
        if !append_if_unmoved(d, job, q, vec![started.record(), offered.record()])? {
            return Ok(());
        }
        id
    };
    d.log(format!("{job}: {} offered to a resolver, {id}, on {model}", q.question));
    let a = runner::attempt_of(d, job, &q.node, &id)?;
    let d = d.clone();
    tokio::spawn(async move { runner::launch(&d, a).await });
    Ok(())
}

/// What the resolver's first request carries after the fixed parts and its inputs (ARCHITECTURE.md,
/// "Resolvers"): the question, as `drome: <node> is blocked and asks you: …`.
pub fn ask_message(record: &Value) -> String {
    let options: Vec<&str> = record["options"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
    format!(
        "drome: {} is blocked and asks you: needed: {}; why: {}; options: {}",
        record["node"].as_str().unwrap_or_default(),
        record["needed"].as_str().unwrap_or_default(),
        record["why"].as_str().unwrap_or_default(),
        if options.is_empty() { "none".to_string() } else { options.join(", ") },
    )
}

/// A resolver's output is its answer: its attempt ends `success`, and the answer is recorded, `by`
/// the resolver's attempt, and acted on as any answer is. A question answered meanwhile ignores it.
pub async fn resolver_output(d: &Arc<Drome>, a: &Arc<Attempt>, question: &str, text: String) -> Result<(), String> {
    let q = {
        let _routing = d.routing.lock().await;
        let q = d.db.question(&a.job, question).map_err(|e| e.to_string())?;
        let open = q.as_ref().is_some_and(|q| q.open && q.at() == Some(RESOLVER));
        let (outcome, reason) = if open { ("success", "it answered") } else { ("cancelled", "the question was answered by someone else first") };
        runner::end_with(d, a, |_| {
            vec![AttemptEnded { attempt: a.id.clone(), outcome: outcome.into(), reason: Some(reason.into()), ..Default::default() }.record()]
        })
        .await?;
        if !open {
            return Ok(());
        }
        q.expect("checked")
    };
    let by = AnsweredBy { kind: RESOLVER.into(), identity: a.id.clone() };
    crate::approval::given(d, &a.job, &q, crate::approval::Given::of(Value::String(text), by, vec![])).await
}

/// Ends a resolver's attempt that has not answered: whatever its ending, it is recorded, and the
/// question is declined by the attempt and goes on along its route. A resolver is never retried or
/// recovered. Returns the reason, for the loop's `ended`.
pub async fn resolver_ended(d: &Arc<Drome>, a: &Arc<Attempt>, question: &str, ending: Ending) -> String {
    let _routing = d.routing.lock().await;
    let ended = AttemptEnded {
        attempt: a.id.clone(),
        outcome: ending.outcome.into(),
        class: ending.class.map(|(c, _)| c.to_string()),
        class_source: ending.class.map(|(_, s)| s.to_string()),
        evidence: ending.evidence.clone(),
        reason: Some(ending.reason.clone()),
        ..Default::default()
    };
    let mut before = ending.before.clone();
    before.push(ended.record());
    let recorded = runner::end_with(d, a, |_| before).await;
    if let Err(e) = recorded {
        d.log(format!("{}: its end could not be recorded: {e}", a.id));
        return ending.reason;
    }
    // A resolver stopped with its job, cancelled or ended, moves its question nowhere: the job's
    // end closes it (FS-436, issue #146).
    if crate::cancellation::job_ended(d, &a.job) {
        return ending.reason;
    }
    match d.db.question(&a.job, question) {
        Ok(Some(q)) if q.open && q.at() == Some(RESOLVER) => {
            if let Err(e) = decline_held(d, &a.job, &q, &a.id, "the resolver ended without an answer") {
                d.log(format!("{}: {question} could not go on along its route: {e}", a.id));
            }
        }
        _ => {}
    }
    ending.reason
}

/// Stops every resolver still running for the question: someone else answered it, so its output
/// is ignored.
pub async fn stop_resolvers(d: &Arc<Drome>, job: &str, question: &str) {
    let running: Vec<Arc<Attempt>> =
        d.attempts.lock().unwrap().values().filter(|a| a.job == job && a.resolves.as_deref() == Some(question)).cloned().collect();
    for a in running {
        runner::end(d, &a, Ending::cancelled_only("the question was answered by someone else".into())).await;
    }
}

// --- reading a question

/// A question as `question()` answers it: its record, its labels, the offers so far, and where on
/// its route it is.
pub fn view(d: &Drome, job: &str, q: &QuestionRow) -> Result<Value, String> {
    let mut out = record_of(d, job, &q.question)?.unwrap_or_else(|| json!({"question": q.question, "node": q.node}));
    let offers: Vec<Value> = d.db.records_where(job, Offered::KIND, "question", &q.question).map_err(|e| e.to_string())?.into_iter().map(|(_, _, b)| b).collect();
    let declines: Vec<Value> =
        d.db.records_where(job, Declined::KIND, "question", &q.question).map_err(|e| e.to_string())?.into_iter().map(|(_, _, b)| b).collect();
    out["labels"] = labels_of(&out).to_json();
    out["offers"] = json!(offers);
    out["declines"] = json!(declines);
    out["at"] = json!(q.at());
    out["open"] = json!(q.open);
    Ok(out)
}

/// A question as `job()` lists it: its id, whom it is addressed to, what it names, whether it is
/// open, what raised it, and where on its route it is. What it names are references — calls,
/// tools, digests, labels — never what it asks, which `question()` alone gives, within its labels
/// (FS-221).
pub fn listed(q: &QuestionRow) -> Value {
    json!({
        "question": q.question,
        "node": q.node,
        "addressedTo": q.addressed_to,
        "names": q.names,
        "open": q.open,
        "raisedBy": q.raised_by,
        "route": q.route,
        "at": q.at(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn row(route: &[&str], offers: u64, declines: u64, to: Option<&str>) -> QuestionRow {
        QuestionRow {
            question: "a1-q".into(),
            node: "n1".into(),
            open: true,
            raised_by: "underspecified".into(),
            attempt: Some("a1".into()),
            names: None,
            addressed_to: route[0].into(),
            route: route.iter().map(|s| s.to_string()).collect(),
            offers,
            declines,
            offered_to: to.map(str::to_string),
            offered_at: None,
            deadline: None,
            expired: false,
            closed: None,
        }
    }

    #[test]
    fn the_scheduling_agent_answers_only_while_offered_it_and_never_for_a_person() {
        let approvers = vec!["person-1".to_string()];
        let q = row(&[SCHEDULER, PERSON], 1, 0, Some(SCHEDULER));
        assert_eq!(answerer(Some("sa"), &approvers, &q, "sa").unwrap().kind, SCHEDULER);
        // A person answers at any point of the route.
        assert_eq!(answerer(Some("sa"), &approvers, &q, "person-1").unwrap(), AnsweredBy { kind: PERSON.into(), identity: "person-1".into() });
        let later = row(&[SCHEDULER, PERSON], 2, 1, Some(PERSON));
        assert_eq!(answerer(Some("sa"), &approvers, &later, "sa").unwrap_err().1, "not-an-answerer");
        let reserved = row(&[PERSON], 1, 0, Some(PERSON));
        assert_eq!(answerer(Some("sa"), &approvers, &reserved, "sa").unwrap_err().1, "reserved-for-person");
        // The agent's user is never a person, whatever approvers name.
        let both = vec!["sa".to_string()];
        assert_eq!(answerer(Some("sa"), &both, &later, "sa").unwrap_err().1, "not-an-answerer");
        assert_eq!(answerer(Some("sa"), &approvers, &q, "person-2").unwrap_err().1, "not-an-answerer");
    }

    #[test]
    fn a_private_question_is_read_only_by_whom_every_principal_allows() {
        let policy = json!({"approvers": ["person-1", "person-2"], "readers": [{"principal": "p-4711", "people": ["person-1"]}]});
        let private = |ps: &[&str]| Labels {
            level: "private".into(),
            principals: ps.iter().map(|p| p.to_string()).collect(),
            uses: Default::default(),
            untrusted: false,
        };
        assert!(may_read(Some("sa"), "j1", &policy, &private(&["p-4711"]), "person-1"));
        assert!(!may_read(Some("sa"), "j1", &policy, &private(&["p-4711"]), "person-2"));
        assert!(!may_read(Some("sa"), "j1", &policy, &private(&["p-4711"]), "sa"));
        // The job's own principal: its approvers and the scheduling agent.
        assert!(may_read(Some("sa"), "j1", &policy, &private(&["j1"]), "person-2"));
        assert!(may_read(Some("sa"), "j1", &policy, &private(&["j1"]), "sa"));
        assert!(!may_read(Some("sa"), "j1", &policy, &private(&["j1"]), "outsider"));
        // Private to both: only someone both allow.
        assert!(may_read(Some("sa"), "j1", &policy, &private(&["j1", "p-4711"]), "person-1"));
        assert!(!may_read(Some("sa"), "j1", &policy, &private(&["j1", "p-4711"]), "person-2"));
        assert!(may_read(None, "j1", &policy, &Labels::public(), "anyone"));
    }

    #[test]
    fn a_resolver_runs_its_nodes_declaration_with_its_own_parts() {
        let node = json!({"name": "n1", "executes": "agent", "model": "tm", "instructions": "node's", "task": "t", "tools": [],
                          "inputs": [{"from": "p1"}], "resolver": {"instructions": "resolver's"}, "recovery": {}});
        let d = resolver_decl(&node);
        assert_eq!(d["instructions"], "resolver's");
        assert_eq!(d["inputs"], json!([{"from": "p1"}]));
        assert_eq!(d["task"], "t");
        assert!(d.get("resolver").is_none() && d.get("recovery").is_none());
        let ask = ask_message(&json!({"node": "n1", "needed": "a repository", "why": "which?", "options": ["a", "b"]}));
        assert_eq!(ask, "drome: n1 is blocked and asks you: needed: a repository; why: which?; options: a, b");
    }
}
