// SPDX-License-Identifier: Apache-2.0

//! The model gateway (ARCHITECTURE.md, "Models: the gateway speaks OpenAI chat completions"):
//! assembles each model request from what the attempt's log holds, records its intent, sends it
//! streamed, keeps every byte as it arrives, and settles it (1.1).
//!
//! What a step request holds is the context assembler's (`context`, area 1.3): drome builds every
//! request from what the log and the store hold, within the node's budget, and the loop never
//! supplies one (FS-62). A request the model refuses as too long is compacted and sent once
//! more, only if compaction changed it (FS-76, FS-77).
//!
//! Every request is priced as it settles, from the usage the server reports or else from drome's
//! count of what was sent and what arrived, and none is sent once the node's spend has reached
//! its cap (FS-108). A server that sends no byte for the Model's `timeoutSeconds`, answers 429,
//! or closes the connection before the response is whole gives the structural fact that classes
//! the attempt's failure `transient` (FS-92).
use std::collections::{BTreeMap, HashSet};
use std::io::Write;
use std::sync::Arc;

use serde_json::{Value, json};

use crate::Drome;
use crate::admission::tool_class;
use crate::canon;
use crate::context::{self, Parts, Round};
use crate::db::CallRow;
use crate::proxy;
use crate::records::*;
use crate::runner::{self, Attempt, Ending, Ev, Resolved};
use crate::seams::Point;
use crate::unit_api::Fault;

/// A model response as it streams: server-sent events, each chunk a JSON delta.
#[derive(Default, Debug)]
pub struct Stream {
    buf: Vec<u8>,
    /// Chunks read so far: the events that carry JSON.
    pub chunks: u64,
    /// `data: [DONE]` was read.
    pub done: bool,
    pub finish: Option<String>,
    pub content: String,
    /// The model's reasoning, where its server streams it apart (`delta.reasoning_content`).
    pub reasoning: String,
    pub tool_calls: BTreeMap<u64, (String, String, String)>,
    pub error: Option<Value>,
    /// The usage the server reported, if it did: a last chunk with no choices, as OpenAI's
    /// servers send it.
    pub usage: Option<Value>,
}

impl Stream {
    /// Reads more of the stream.
    pub fn feed(&mut self, bytes: &[u8]) {
        self.buf.extend_from_slice(bytes);
        loop {
            let text = &self.buf;
            let end = text.windows(2).position(|w| w == b"\n\n").map(|i| (i, 2));
            let end = end.or_else(|| text.windows(4).position(|w| w == b"\r\n\r\n").map(|i| (i, 4)));
            let Some((at, len)) = end else { return };
            let event: Vec<u8> = self.buf.drain(..at + len).collect();
            self.event(&String::from_utf8_lossy(&event[..at]));
        }
    }

    fn event(&mut self, event: &str) {
        let data: Vec<&str> = event
            .lines()
            .filter_map(|l| l.trim_end_matches('\r').strip_prefix("data:"))
            .map(|d| d.strip_prefix(' ').unwrap_or(d))
            .collect();
        if data.is_empty() {
            return;
        }
        let data = data.join("\n");
        if data.trim() == "[DONE]" {
            self.done = true;
            return;
        }
        let Ok(chunk) = serde_json::from_str::<Value>(&data) else { return };
        self.chunks += 1;
        if chunk["usage"].is_object() {
            self.usage = Some(chunk["usage"].clone());
        }
        if chunk.get("error").is_some() {
            self.error = Some(chunk["error"].clone());
            return;
        }
        let choice = &chunk["choices"][0];
        if let Some(c) = choice["delta"]["content"].as_str() {
            self.content.push_str(c);
        }
        if let Some(r) = choice["delta"]["reasoning_content"].as_str() {
            self.reasoning.push_str(r);
        }
        for tc in choice["delta"]["tool_calls"].as_array().into_iter().flatten() {
            let index = tc["index"].as_u64().unwrap_or(0);
            let entry = self.tool_calls.entry(index).or_default();
            if let Some(id) = tc["id"].as_str() {
                entry.0 = id.into();
            }
            if let Some(name) = tc["function"]["name"].as_str() {
                entry.1.push_str(name);
            }
            if let Some(args) = tc["function"]["arguments"].as_str() {
                entry.2.push_str(args);
            }
        }
        if let Some(f) = choice["finish_reason"].as_str() {
            self.finish = Some(f.into());
        }
    }

    /// The bytes of the text the model produced: its content, its reasoning and its tool calls'
    /// arguments, as UTF-8, never the stream's framing (FS-418).
    pub fn produced(&self) -> usize {
        self.content.len() + self.reasoning.len() + self.tool_calls.values().map(|(_, _, args)| args.len()).sum::<usize>()
    }

    /// Whether the response arrived whole: a finish, then `[DONE]`. Anything less was cut off.
    pub fn complete(&self) -> bool {
        self.done && self.finish.is_some() && self.error.is_none()
    }

    /// The response as an assistant message, as the next request carries it.
    pub fn message(&self) -> Value {
        let mut m = json!({"role": "assistant", "content": if self.content.is_empty() { Value::Null } else { json!(self.content) }});
        if !self.tool_calls.is_empty() {
            m["tool_calls"] = self
                .tool_calls
                .values()
                .map(|(id, name, args)| json!({"id": id, "type": "function", "function": {"name": name, "arguments": args}}))
                .collect();
        }
        m
    }
}

/// The response of a settled model call, as an assistant message.
pub fn settled_message(d: &Drome, call: &CallRow) -> Result<Value, Fault> {
    Ok(model_output(d, call)?["message"].clone())
}

pub fn tool_calls(message: &Value) -> Vec<Value> {
    message["tool_calls"].as_array().cloned().unwrap_or_default()
}

fn settled_answer(call: &str, message: &Value) -> Value {
    let calls: Vec<Value> = tool_calls(message)
        .iter()
        .enumerate()
        .map(|(i, tc)| json!({"index": i, "name": tc["function"]["name"]}))
        .collect();
    json!({"outcome": "settled", "call": call, "content": message["content"], "toolCalls": calls})
}

pub fn ended(reason: &str) -> Value {
    json!({"outcome": "ended", "reason": reason})
}

/// What a tool call's settled output says, as text for the model: the text of its content, its
/// text parts joined ("What a tool's result is, in a request").
pub fn result_text(d: &Drome, call: &CallRow) -> Result<String, Fault> {
    let digest = call.output.as_deref().unwrap_or_default();
    let bytes = d.store.get(digest).map_err(Fault::io)?.unwrap_or_default();
    if call.class.as_deref() == Some("sandbox") {
        return Ok(String::from_utf8_lossy(&bytes).into_owned());
    }
    let v: Value = serde_json::from_slice(&bytes).unwrap_or(Value::Null);
    let texts: Vec<&str> = v["content"].as_array().into_iter().flatten().filter_map(|c| c["text"].as_str()).collect();
    Ok(if texts.is_empty() { canon::to_string(&v) } else { texts.join("\n") })
}

/// What a request reads, each artifact with how it is read: `input`, `call-output`, or `answer`.
pub type Reads = Vec<(String, &'static str)>;

/// A tool result as a request carries it: whole, or past the policy's spill limit, its head, its
/// tail and a reference to the whole text, stored (FS-72, FS-73). What it reads is added to
/// `reads`.
pub fn rendered(d: &Drome, a: &Attempt, call: &CallRow, reads: &mut Reads) -> Result<String, Fault> {
    reads.push((call.output.clone().unwrap_or_default(), "call-output"));
    let text = result_text(d, call)?;
    match context::spill(&a.policy.spec) {
        // A read of a large artifact is stored spilled already, its reference the artifact itself
        // (FS-728): it is carried as it is.
        Some(s) if text.len() > s.limit && !(call.target_name == proxy::READ && context::is_spilled(&text)) => {
            let reference = d.store.put(text.as_bytes()).map_err(Fault::io)?;
            // A spilled result is the call's result: it carries its labels.
            if let Some(l) = crate::labels::of(&d.db, call.output.as_deref().unwrap_or_default()).map_err(|e| Fault::internal(&e))? {
                crate::labels::record(&d.db, &reference, &l).map_err(|e| Fault::internal(&e))?;
            }
            reads.push((reference.clone(), "call-output"));
            Ok(context::spilled(&text, &reference, s))
        }
        _ => Ok(text),
    }
}

/// What the model is told of a call it asked for that drome did not make. A refusal is an error
/// result, since a tool message has no error flag of its own (ARCHITECTURE.md, "Outcomes").
fn not_made(d: &Drome, job: &str, c: &CallRow, node: &str) -> Result<String, Fault> {
    let reason = d.db.records_where(job, Closing::KIND, "call", &c.call).map_err(Fault::db)?;
    let reason = reason.last().and_then(|(_, _, b)| b["reason"].as_str().map(str::to_string)).unwrap_or_default();
    // A post, made or refused, is told what became of it (9.1), and a wait how many came (9.2).
    if c.target_name == crate::conversations::POST || c.target_name == crate::conversations::WAIT {
        if let Some(told) = crate::conversations::told(c.outcome.as_deref(), &reason) {
            return Ok(told);
        }
    }
    Ok(match c.outcome.as_deref() {
        // A call that tried to set a label (FS-158).
        Some("refused") if reason.starts_with(proxy::LABELS_NOT_SETTABLE) => canon::to_string(&json!({"error": {
            "code": proxy::LABELS_NOT_SETTABLE,
            "message": format!("the call to {} was not made: {reason}", c.target_name),
        }})),
        Some("refused") => canon::to_string(&json!({"error": {
            "code": "refused",
            "message": format!("{} is not granted to {node}: the call was not made", c.target_name),
        }})),
        Some("proposed") => canon::to_string(&json!({"proposed": {
            "call": c.call,
            "message": format!("the call to {} is recorded as a proposed action; it was not made", c.target_name),
        }})),
        other => format!("the call was not made: {}", other.unwrap_or("closed")),
    })
}

/// A model call's settled output, as stored: `{"content", "message", "finishReason", "error"}`.
fn model_output(d: &Drome, call: &CallRow) -> Result<Value, Fault> {
    let digest = call.output.as_deref().ok_or_else(|| Fault::internal("a settled call has no output"))?;
    let bytes = d.store.get(digest).map_err(Fault::io)?.ok_or_else(|| Fault::internal("a settled output is missing"))?;
    serde_json::from_slice(&bytes).map_err(|_| Fault::internal("a model output is not JSON"))
}

/// A response that arrived whole: neither cut off nor refused.
fn whole(output: &Value) -> bool {
    output["error"].is_null() && !output["finishReason"].is_null()
}

/// A request the model refused as too long for its window (ARCHITECTURE.md, "Models"): the code
/// OpenAI's servers answer, or the type llama.cpp's server answers (FS-76, issue #280).
fn too_long(output: &Value) -> bool {
    output["error"]["code"] == "context_length_exceeded" || output["error"]["type"] == "exceed_context_size_error"
}

/// A request refused as too long that cannot be sent again is the model's limit, a structural
/// fact, on every wire: `capability` (FS-77, FS-92, issue #280).
fn too_long_source(_spec: &Value) -> &'static str {
    "structural"
}

fn is_step(c: &CallRow) -> bool {
    c.target_kind == "model" && c.purpose.as_deref() != Some("summary")
}

/// Everything the attempt's next step request is built from, from the log and the store, and
/// what reading it reads.
fn parts(d: &Drome, a: &Attempt, model: &Resolved, calls: &[CallRow]) -> Result<(Parts, Reads, People), Fault> {
    let mut reads: Reads = Vec::new();
    let decl = &a.decl;
    // The fixed parts as the request carries them: the Model line first in the system message, and
    // for a member of a conversation the agora line last, both counted in the request's tokens
    // and not in the node's fixed parts (1.7, FS-450, FS-451).
    let fixed = context::fixed_messages(decl["instructions"].as_str().unwrap_or_default(), &a.skills, decl["task"].as_str().unwrap_or_default());
    let mut fixed = context::named(fixed, &context::model_line(&model.name));
    // The owner and the session are named in it while joined, as the joins stand now (9.3).
    let joined = crate::conversations::joined(d, a).map_err(|e| Fault::internal(&e))?;
    let mut people = People::new();
    if !joined.is_empty() {
        let (lines, named) = crate::conversations::agora_lines(d, a, &joined).map_err(|e| Fault::internal(&e))?;
        fixed = context::ending(fixed, &lines);
        people = named;
    }
    let mut inputs = input_messages(d, a, model, &fixed, &mut reads)?;
    // An amending node reads its last outputs after its inputs, and which input changed (2.7).
    let amend = amend_messages(d, a, model, &fixed, &inputs, &mut reads)?;
    inputs.extend(amend);
    // A Skill version that carries labels is read as it is loaded, with the first request (7.2).
    for digest in &a.loaded {
        reads.push((digest.clone(), "skill"));
    }
    let mut notes = Vec::new();
    for c in calls.iter().filter(|c| c.target_name == proxy::REMEMBER && c.state == "settled") {
        reads.push((c.output.clone().unwrap_or_default(), "call-output"));
        notes.push(result_text(d, c)?);
    }
    // An attempt that follows one that waited for an approval starts afresh, and reads first
    // the answer and the result of the act drome made on it (FS-212, FS-374).
    let mut preamble = Vec::new();
    if let Some(before) = &a.replaces {
        for c in d.db.approved_calls(&a.job, before).map_err(Fault::db)? {
            let arguments = d.store.get(&c.arguments).map_err(Fault::io)?.unwrap_or_default();
            let result = rendered(d, a, &c, &mut reads)?;
            preamble.push(json!({"role": "user", "content": format!(
                "Your call {} to {} with the arguments {} waited for an approval, which allowed it. drome made it, and it returned:\n{}",
                c.call,
                c.target_name,
                String::from_utf8_lossy(&arguments),
                result,
            )}));
        }
    }
    // An attempt that follows a failure starts afresh (FS-112), and sees the failure's class and
    // reason only if its node declares so (FS-116); one an answer started reads the question and
    // its answer (ARCHITECTURE.md, "Questions, until area 4.2").
    for text in recovery_messages(d, a, &mut reads)? {
        preamble.push(json!({"role": "user", "content": text}));
    }
    // A resolver reads the question it was started for, after the fixed parts and its inputs, and
    // its labels grow by the question's (ARCHITECTURE.md, "Resolvers"; FS-221).
    if let Some(q) = &a.resolves {
        let record = crate::questions::record_of(d, &a.job, q).map_err(|e| Fault::internal(&e))?.unwrap_or_default();
        let text = crate::questions::ask_message(&record);
        let digest = d.store.put(text.as_bytes()).map_err(Fault::io)?;
        crate::labels::record(&d.db, &digest, &crate::questions::labels_of(&record)).map_err(|e| Fault::internal(&e))?;
        reads.push((digest, "question"));
        preamble.push(json!({"role": "user", "content": text}));
    }
    // The latest summary stands in for every round up to the response it names (FS-75).
    let mut summary = None;
    let mut covered: Option<String> = None;
    for c in calls.iter().filter(|c| c.purpose.as_deref() == Some("summary") && c.state == "settled") {
        let out = model_output(d, c)?;
        if !whole(&out) {
            continue;
        }
        let intent = d.db.intent(&a.job, &c.call).map_err(Fault::db)?.unwrap_or_default();
        reads.push((c.output.clone().unwrap_or_default(), "call-output"));
        summary = Some(out["content"].as_str().unwrap_or_default().trim().to_string());
        covered = intent["summarises"].as_str().map(str::to_string);
    }
    // What was pushed of the attempt's conversations stays where it entered, before the round its
    // request was answered with, unless a summary covers it (9.1, FS-405).
    let recorded = crate::conversations::recorded(d, a).map_err(|e| Fault::internal(&e))?;
    let mut pushes = Vec::new();
    let mut rounds = Vec::new();
    let mut past = covered.is_none();
    for m in calls.iter().filter(|c| is_step(c)) {
        if let Some(p) = recorded.get(&m.call).filter(|_| past) {
            pushes.push((rounds.len(), crate::conversations::carried(d, a, p).map_err(|e| Fault::internal(&e))?));
        }
        if m.state != "settled" {
            continue;
        }
        let out = model_output(d, m)?;
        if past && whole(&out) {
            let message = out["message"].clone();
            let mut results = Vec::new();
            for (i, tc) in tool_calls(&message).iter().enumerate() {
                let Some(c) = calls.iter().find(|c| c.from_response.as_deref() == Some(&m.call) && c.from_index == Some(i as u64)) else {
                    continue;
                };
                let content = if c.state == "settled" { rendered(d, a, c, &mut reads)? } else { not_made(d, &a.job, c, &a.node)? };
                results.push((tc["id"].as_str().unwrap_or_default().to_string(), content));
            }
            rounds.push(Round { response: m.call.clone(), message, results });
        }
        if covered.as_deref() == Some(m.call.as_str()) {
            past = true;
        }
    }
    // An input from an earlier round is pruned first, the lowest round first (FS-241): each
    // input is one message, in the node's order.
    let earlier = a.inputs.iter().enumerate().filter(|(_, i)| i.earlier_round == Some(true)).map(|(k, i)| (k, i.round.unwrap_or(1))).collect();
    let p = Parts { model: model.asked().to_string(), user: a.id.clone(), fixed, inputs, earlier, notes, preamble, summary, rounds, pushes, tools: tool_definitions(d, a), step: crate::cache::step(&model.spec), max_tokens: max_tokens(a), limit_field: crate::context::response_limit(&model.spec) };
    Ok((p, reads, people))
}

/// The node's limit on each of its responses, `budget.maxTokens` (FS-452): its step requests
/// alone carry it. A resolver's and a comparison's are not the node's answer, and carry none.
pub(crate) fn max_tokens(a: &Attempt) -> Option<u64> {
    if a.resolves.is_some() || a.role.is_some() {
        return None;
    }
    a.decl["budget"]["maxTokens"].as_u64()
}

/// The node's inputs, as its step requests carry them: one `user` message each, in the order the
/// node declares them, after the fixed parts (FS-65). An input whose content is UTF-8 and fits,
/// beside the fixed parts and the inputs before it, within the node's budget, is given whole,
/// and read as `input` (FS-64); any other is named, for `drome_read` to read. Inputs are never
/// pruned (ARCHITECTURE.md, "Inputs, and when a consumer starts").
fn input_messages(d: &Drome, a: &Attempt, model: &Resolved, fixed: &[Value], reads: &mut Reads) -> Result<Vec<Value>, Fault> {
    let budget = a.budget.unwrap_or(u64::MAX);
    // Counted as sent, with what the Model's cache step adds (issue #143).
    let step = crate::cache::step(&model.spec);
    let mut out: Vec<Value> = Vec::new();
    for input in &a.inputs {
        // One far larger than the budget could hold is named without being read (FS-727).
        let bytes = d.store.get_fitting(&input.artifact, budget).map_err(Fault::io)?;
        let whole = bytes.and_then(|b| String::from_utf8(b).ok()).map(|text| {
            json!({"role": "user", "content": format!("drome: input from {}, {}:\n{text}", input.source(), input.artifact)})
        });
        let fits = whole.as_ref().is_some_and(|m| {
            let mut messages = fixed.to_vec();
            messages.extend(out.iter().cloned());
            messages.push(m.clone());
            context::sent_tokens(step, &canon::to_vec(&context::request(model.asked(), messages))) <= budget
        });
        match whole {
            Some(m) if fits => {
                reads.push((input.artifact.clone(), "input"));
                out.push(m);
            }
            _ => out.push(json!({"role": "user", "content": format!(
                "drome: input from {} is {}; read it with {}",
                input.source(),
                input.artifact,
                proxy::READ
            )})),
        }
    }
    Ok(out)
}

/// What an amending node's new attempt reads after its inputs (ARCHITECTURE.md, "drome's API, from
/// area 2.7"; FS-678 to FS-680): for its final answer, as `answer`, then each named output of its
/// last attempt that handed any over, `drome: your last output <name>, <digest>:` and the output
/// whole when it fits the budget beside what is before it, or `drome: your last output <name> is
/// <digest>; read it with drome_read`; each read as `last-output`. Then, for each input whose
/// artifact is not the one that attempt read, `drome: input <name> changed since your last output:
/// <old digest> is now <new digest>`. Nothing for a node that does not amend, or before any
/// attempt of it has handed anything over.
fn amend_messages(d: &Drome, a: &Attempt, model: &Resolved, fixed: &[Value], inputs: &[Value], reads: &mut Reads) -> Result<Vec<Value>, Fault> {
    if !crate::outputs::amends(&a.decl) || a.resolves.is_some() || a.role.is_some() {
        return Ok(vec![]);
    }
    let Some((past, items)) = crate::outputs::last_outputs(d, a).map_err(|e| Fault::internal(&e))? else { return Ok(vec![]) };
    let budget = a.budget.unwrap_or(u64::MAX);
    let step = crate::cache::step(&model.spec);
    let mut out: Vec<Value> = Vec::new();
    for (name, digest) in items {
        // One far larger than the budget could hold is named without being read (FS-727).
        let bytes = d.store.get_fitting(&digest, budget).map_err(Fault::io)?;
        let whole = bytes.and_then(|b| String::from_utf8(b).ok()).map(|text| {
            json!({"role": "user", "content": format!("drome: your last output {name}, {digest}:\n{text}")})
        });
        let fits = whole.as_ref().is_some_and(|m| {
            let mut messages = fixed.to_vec();
            messages.extend(inputs.iter().cloned());
            messages.extend(out.iter().cloned());
            messages.push(m.clone());
            context::sent_tokens(step, &canon::to_vec(&context::request(model.asked(), messages))) <= budget
        });
        reads.push((digest.clone(), crate::outputs::LAST_OUTPUT));
        match whole {
            Some(m) if fits => out.push(m),
            _ => out.push(json!({"role": "user", "content": format!(
                "drome: your last output {name} is {digest}; read it with {}",
                proxy::READ
            )})),
        }
    }
    for (source, old, new) in crate::outputs::changed_inputs(d, a, &past).map_err(|e| Fault::internal(&e))? {
        out.push(json!({"role": "user", "content": format!("drome: input {source} changed since your last output: {old} is now {new}")}));
    }
    Ok(out)
}

/// What an attempt that follows another is told first, as user messages, and what that reads:
/// after a failure, its class and reason, if the node declares `seeFailure` (FS-116); after an
/// answer, the question and the answer, read as `answer`; started for a complaint about its
/// node's output, the complaint (FS-151); started for a new round, what the fuse rejected
/// (FS-370).
pub fn recovery_messages(d: &Drome, a: &Attempt, reads: &mut Reads) -> Result<Vec<String>, Fault> {
    let Some(r) = &a.recovery else { return Ok(vec![]) };
    let mut out = Vec::new();
    match r.kind.as_str() {
        // A capability retry is told why, whatever the node declares (FS-696).
        "retry" | "escalation" if a.limits.see_failure => {
            if let Some(m) = failure_message(d, &a.job, &r.after)? {
                out.push(m);
            }
        }
        crate::recovery::CAPABILITY_RETRY => {
            if let Some(m) = failure_message(d, &a.job, &r.after)? {
                out.push(m);
            }
        }
        "answer" => {
            // From area 4.7, the failure the blocked attempt began after, before the question
            // (FS-502); none when it began after an answer or was the node's first.
            // From batch 3, the failure that raised the question itself, when an attempt that failed
            // blocked its node, as a contract failure with no escalation pool does (FS-102): the
            // answer starts a new attempt after a failure, which FS-116 and FS-499 then show.
            // A failure the task gave to ask, `underspecified` or `upstream`, is the question itself:
            // then the failure shown is the one before it (FS-502).
            let own = failed_end(d, &a.job, &r.after)?.filter(|e| !matches!(e["class"].as_str(), Some("underspecified" | "upstream")));
            if a.limits.see_failure && own.is_some() {
                if let Some(m) = failure_message(d, &a.job, &r.after)? {
                    out.push(m);
                }
            } else if a.limits.see_failure {
                if let Some(failed) = failure_before(d, &a.job, &r.after)? {
                    if let Some(m) = failure_message(d, &a.job, &failed)? {
                        out.push(m);
                    }
                }
            }
            if let Some((question, answer)) = answer_to(d, &a.job, &r.after)? {
                let digest = d.store.put(answer.as_bytes()).map_err(Fault::io)?;
                // The answer as read carries its text's labels, so an erasure reaches it (OQ-22).
                if let Some(l) = answer_labels(d, &a.job, &r.after)? {
                    crate::labels::record(&d.db, &digest, &l).map_err(|e| Fault::internal(&e))?;
                }
                // The session's response counts as read, untrusted; a person's does not (4.8).
                let session = answered_by(d, &a.job, &r.after)?.as_deref() == Some(crate::requests::SESSION);
                let read_labels = crate::labels::of(&d.db, &digest).map_err(|e| Fault::internal(&e))?;
                d.log(format!("{}: reads the answer to its question, {}, labelled {}", a.id, if session { "the session's" } else { "a person's" }, read_labels.map(|l| crate::canon::to_string(&l.to_json())).unwrap_or_default()));
                reads.push((digest, if session { crate::requests::READ_AS } else { "answer" }));
                out.push(format!("drome: your node asked: {question}\nThe answer: {answer}"));
            }
        }
        crate::complaint::KIND => {
            if let Some(c) = crate::complaint::read_by(d, a).map_err(|e| Fault::internal(&e))? {
                out.push(crate::complaint::message(&c, &a.node));
            }
        }
        // A new round, after its fuse rejected every candidate of the one before (FS-370).
        crate::cascade::REJECTED => {
            if let Some(r) = crate::cascade::rejection(d, &a.job, Some(r)).map_err(|e| Fault::internal(&e))? {
                out.push(r.message());
            }
        }
        // A new attempt of the result node, after its result was rejected by the acceptance contract
        // (FS-362).
        crate::acceptance::KIND => {
            if let Some(m) = crate::acceptance::message(d, a).map_err(|e| Fault::internal(&e))? {
                out.push(m);
            }
        }
        _ => {}
    }
    Ok(out)
}

/// What an attempt with `seeFailure` is told of the failure of `failed` (FS-116): its class and
/// reason, and what the check its output failed wrote (FS-499). None if it did not fail.
fn failure_message(d: &Drome, job: &str, failed: &str) -> Result<Option<String>, Fault> {
    let Some(ended) = failed_end(d, job, failed)? else { return Ok(None) };
    let mut m = format!(
        "drome: the attempt before this one, {failed}, failed with the class {}: {}",
        ended["class"].as_str().unwrap_or_default(),
        shown(&ended, "reason"),
    );
    if let Some(wrote) = check_wrote(d, job, failed)? {
        m.push_str("\n\n");
        m.push_str(&wrote);
    }
    Ok(Some(m))
}

/// The failure `attempt` began after, if it did: the attempt its `attempt-started` names in
/// `after` when it was started by a retry or an escalation (ARCHITECTURE.md, "drome's API, from
/// area 4.7", "After a failure").
pub fn failure_before(d: &Drome, job: &str, attempt: &str) -> Result<Option<String>, Fault> {
    let started = d.db.records_where(job, AttemptStarted::KIND, "attempt", attempt).map_err(Fault::db)?;
    Ok(started.into_iter().filter_map(|(_, _, b)| serde_json::from_value::<AttemptStarted>(b).ok()).find_map(|s| {
        s.recovery.filter(|r| matches!(r.kind.as_str(), "retry" | "escalation" | crate::recovery::CAPABILITY_RETRY)).map(|r| r.after)
    }))
}

/// The failure the question's attempt began after, as an inbox entry names it (FS-503):
/// `{"attempt", "class", "reason", "checkWrote"}`, `checkWrote` what the check wrote as FS-499
/// cuts it, or null; null when the attempt began after no failure.
pub fn failure_of_question(d: &Drome, job: &str, question: &Value) -> Result<Value, Fault> {
    let Some(raised) = question["attempt"].as_str() else { return Ok(Value::Null) };
    let Some(failed) = failure_before(d, job, raised)? else { return Ok(Value::Null) };
    let Some(ended) = failed_end(d, job, &failed)? else { return Ok(Value::Null) };
    let wrote = check_detail(d, job, &failed)?.map(|(_, text)| text);
    Ok(json!({"attempt": failed, "class": ended["class"], "reason": shown(&ended, "reason"), "checkWrote": wrote}))
}

/// The most of a failed check's detail a next attempt is shown, in bytes (FS-499).
pub const CHECK_WROTE_LIMIT: usize = 4000;

/// What the check `attempt`'s output failed wrote, as the next attempt reads it (FS-499): `drome:
/// the check <name> wrote:` and its detail, the first `CHECK_WROTE_LIMIT` bytes cut back to a
/// character's boundary, and a line saying so when it is longer; `erased` for a detail an erasure
/// took. The first check of its contract that did not pass; none if no check failed its output.
fn check_wrote(d: &Drome, job: &str, attempt: &str) -> Result<Option<String>, Fault> {
    Ok(check_detail(d, job, attempt)?.map(|(check, text)| format!("drome: the check {check} wrote:\n{text}")))
}

/// The name of the first check that failed `attempt`'s output, and what it wrote as FS-499 cuts
/// it, or `erased`.
fn check_detail(d: &Drome, job: &str, attempt: &str) -> Result<Option<(String, String)>, Fault> {
    let checks = d.db.records_where(job, Check::KIND, "attempt", attempt).map_err(Fault::db)?;
    let Some(c) = checks.into_iter().filter_map(|(_, _, b)| serde_json::from_value::<Check>(b).ok()).find(|c| c.fuse.is_none() && c.result != "pass")
    else {
        return Ok(None);
    };
    let erased = crate::erasure::of_artifact(d, &c.detail).map_err(|e| Fault::internal(&e))?.is_some();
    let bytes = if erased { None } else { d.store.get(&c.detail).map_err(Fault::io)? };
    let text = match bytes {
        Some(bytes) => cut_written(&bytes, CHECK_WROTE_LIMIT),
        None => ERASED.to_string(),
    };
    Ok(Some((c.check, text)))
}

/// `bytes` as text, its first `limit` bytes cut back to a UTF-8 character's boundary, then a line
/// `drome: cut to <limit> of <n> bytes` when it is longer (FS-499).
fn cut_written(bytes: &[u8], limit: usize) -> String {
    if bytes.len() <= limit {
        return String::from_utf8_lossy(bytes).into_owned();
    }
    let mut end = limit;
    // A continuation byte is 10xxxxxx: step back to the start of the character it belongs to.
    while end > 0 && bytes[end] & 0xC0 == 0x80 {
        end -= 1;
    }
    let text = String::from_utf8_lossy(&bytes[..end]);
    let sep = if text.ends_with('\n') { "" } else { "\n" };
    format!("{text}{sep}drome: cut to {limit} of {} bytes", bytes.len())
}

/// The failed `attempt-ended` body of `attempt`, if it failed.
pub fn failed_end(d: &Drome, job: &str, attempt: &str) -> Result<Option<Value>, Fault> {
    let recs = d.db.records_where(job, AttemptEnded::KIND, "attempt", attempt).map_err(Fault::db)?;
    Ok(recs.into_iter().rev().map(|(_, _, b)| b).find(|b| b["outcome"] == "failed"))
}

/// The question the attempt `attempt` raised as it ended, and the answer it was given, as text.
pub fn answer_to(d: &Drome, job: &str, attempt: &str) -> Result<Option<(String, String)>, Fault> {
    let question = resuming_question(&d.db, job, attempt).map_err(Fault::db)?;
    let asked = d.db.records_where(job, Question::KIND, "question", &question).map_err(Fault::db)?;
    let answered = d.db.records_where(job, Answer::KIND, "question", &question).map_err(Fault::db)?;
    let (Some((_, _, q)), Some((_, _, ans))) = (asked.last(), answered.last()) else { return Ok(None) };
    let text = match &ans["answer"] {
        _ if crate::texts::is_erased(&ans) => ERASED.to_string(),
        Value::String(t) => t.clone(),
        other => canon::to_string(other),
    };
    Ok(Some((format!("{} ({})", shown(q, "needed"), shown(q, "why")), text)))
}

/// The name of the question `attempt` ended blocked on whose answer starts the node's next attempt:
/// its concern's, `<call>-q` (or `<attempt>-concern` in a log from before area 4.7), if it raised
/// one, or its registration's, `<call>-q`, whose answer starts the next attempt as well (#236);
/// and otherwise `<attempt>-q` (ARCHITECTURE.md, "As built (PR #6)"; FS-212).
pub fn resuming_question(db: &crate::db::Db, job: &str, attempt: &str) -> rusqlite::Result<String> {
    let asked = db.records_where(job, Question::KIND, "attempt", attempt)?;
    let resuming = asked.iter().rev().find(|(_, _, b)| b["raisedBy"] == "concern" || b["raisedBy"] == crate::registrations::RAISED_BY);
    if let Some(q) = resuming.and_then(|(_, _, b)| b["question"].as_str()) {
        return Ok(q.to_string());
    }
    // A complaint about an input with no producer in the job asks `<attempt>-upstream` (FS-559).
    let unproduced = crate::runner::unproduced_question(attempt);
    if asked.iter().any(|(_, _, b)| b["question"] == unproduced.as_str()) {
        return Ok(unproduced);
    }
    Ok(format!("{attempt}-q"))
}

/// The kind of whoever answered the question `attempt` raised as it ended, `person`, `session`,
/// `resolver` or `scheduler`, if it is answered.
fn answered_by(d: &Drome, job: &str, attempt: &str) -> Result<Option<String>, Fault> {
    let question = resuming_question(&d.db, job, attempt).map_err(Fault::db)?;
    let answered = d.db.records_where(job, Answer::KIND, "question", &question).map_err(Fault::db)?;
    Ok(answered.last().and_then(|(_, _, b)| b["by"]["kind"].as_str().map(str::to_string)))
}

/// The labels of the text of the answer to the question `attempt` raised as it ended.
fn answer_labels(d: &Drome, job: &str, attempt: &str) -> Result<Option<crate::labels::Labels>, Fault> {
    let question = resuming_question(&d.db, job, attempt).map_err(Fault::db)?;
    let answered = d.db.records_where(job, Answer::KIND, "question", &question).map_err(Fault::db)?;
    let Some(text) = answered.last().and_then(|(_, _, b)| b[crate::texts::TEXT].as_str().map(str::to_string)) else { return Ok(None) };
    crate::labels::of(&d.db, &text).map_err(|e| Fault::internal(&e))
}

/// What an attempt is shown of an erased text (OQ-22).
pub const ERASED: &str = "erased";

/// A field of a record's written text as an attempt is shown it: `erased` once an erasure took it.
fn shown<'a>(body: &'a Value, field: &str) -> &'a str {
    if crate::texts::is_erased(body) { ERASED } else { body[field].as_str().unwrap_or_default() }
}

/// The tools a model is offered: those its node is granted; those it may propose, each marked
/// as a proposal only (FS-380); and drome's own (ARCHITECTURE.md, "drome's own tools, as a model
/// sees them"). Any other tool is absent (FS-28).
fn tool_definitions(d: &Drome, a: &Attempt) -> Vec<Value> {
    let function = |name: &str, description: String, parameters: Value| {
        json!({"type": "function", "function": {"name": name, "description": description, "parameters": parameters}})
    };
    let mut out: Vec<Value> =
        a.tools.iter().map(|t| {
            let (description, parameters) = crate::definitions::offered(&t.offered(), &t.spec);
            function(&t.offered(), description, parameters)
        }).collect();
    let _ = d;
    for p in &a.proposes {
        let class = if p.version == 0 { "acts".to_string() } else { tool_class(&p.spec) };
        let named = p.offered();
        out.push(function(&named, format!("{} {named} ({class} tool)", context::PROPOSAL), json!({"type": "object"})));
    }

    // A concern is the stop of a call: offered only to an agent with a tool to call (FS-505).
    if !a.tools.is_empty() || !a.proposes.is_empty() {
        out.push(function(
            proxy::CONCERN,
            "Raise a concern about a call of yours in the same response: it is not made, and a person is asked whether it should be."
                .into(),
            json!({
                "type": "object",
                "properties": {
                    "call": {"type": "string", "description": "the id of your tool call the concern is about"},
                    "reason": {"type": "string", "description": "why the call should not be made as it stands"},
                },
                "required": ["call", "reason"],
            }),
        ));
    }
    out.push(function(
        proxy::REMEMBER,
        "Save a note: it is in every later request of this attempt, whatever else is removed to keep within the budget.".into(),
        json!({"type": "object", "properties": {"note": {"type": "string"}}, "required": ["note"]}),
    ));
    // drome's own `end`, `fail` until area 4.8, which also asks the session or the owner (FS-518);
    // without the class `request`, its `to` and `expects`, for a node that never asks (FS-704).
    let mut classes: Vec<&str> = crate::recovery::TASK_CLASSES.to_vec();
    if crate::requests::may_ask(&a.decl) {
        classes.push(crate::requests::REQUEST);
        out.push(function(
            proxy::END,
            "End this attempt, giving its class and why: transient (the same again may work), capability (another model may do it), underspecified (the task needs an answer first), or request: ask for what you lack, to the session (the person's session, which holds their project) or the owner, with reason saying what you need and, optionally, expects, a JSON Schema the response must meet; the next attempt reads the response.".into(),
            json!({
                "type": "object",
                "properties": {
                    "class": {"type": "string", "enum": classes},
                    "reason": {"type": "string"},
                    "to": {"type": "string", "enum": [crate::requests::SESSION, crate::requests::OWNER], "description": "with class request: whom you ask"},
                    "expects": {"type": "object", "description": "with class request, optional: a JSON Schema the response must meet"},
                },
                "required": ["class", "reason"],
            }),
        ));
    } else {
        out.push(function(
            proxy::END,
            "End this attempt, giving its class and why: transient (the same again may work), capability (another model may do it) or underspecified (the task needs an answer first).".into(),
            json!({
                "type": "object",
                "properties": {
                    "class": {"type": "string", "enum": classes},
                    "reason": {"type": "string"},
                },
                "required": ["class", "reason"],
            }),
        ));
    }
    out.push(function(
        proxy::COMPLAIN,
        "End this attempt because one of its inputs is wrong, naming the input by its digest and why.".into(),
        json!({
            "type": "object",
            "properties": {"input": {"type": "string", "description": "the input's digest"}, "reason": {"type": "string"}},
            "required": ["input", "reason"],
        }),
    ));
    // Offered only to a node that grows under an allowance (FS-229, FS-355).
    if crate::growth::may_create(d, a) {
        out.push(function(
            crate::growth::CREATE,
            "Create a node in this job, declared as a manifest's node is, name included; with again, a new round of an earlier, finished node, which reads its output.".into(),
            json!({
                "type": "object",
                "properties": {
                    "node": {"type": "object", "description": "the node's declaration"},
                    "again": {"type": "string", "description": "a finished node of this job to consult again"},
                },
                "required": ["node"],
            }),
        ));
    }
    // drome's own act tools, each offered only where its node declares the act it carries out
    // (FS-388).
    for (name, description, parameters) in act_tools(d, a) {
        out.push(function(name, description, parameters));
    }
    // drome's own publish, to a node that declares named outputs alone (2.6, FS-666).
    if let Some((description, parameters)) = crate::outputs::definition(a) {
        out.push(function(crate::outputs::PUBLISH, description, parameters));
    }
    // drome's own post and wait, offered to a member's step requests alone (9.1, FS-402; 9.2,
    // FS-459).
    let joined = crate::conversations::joined(d, a).unwrap_or_default();
    if !joined.is_empty() {
        let (description, parameters) = crate::conversations::definition(&joined);
        out.push(function(crate::conversations::POST, description, parameters));
        let (description, parameters) = crate::conversations::wait_definition();
        out.push(function(crate::conversations::WAIT, description, parameters));
    }
    out.push(function(
        proxy::READ,
        "Read an artifact you may read, by its reference: one of your inputs, or the whole of a result that was spilled.".into(),
        json!({"type": "object", "properties": {"reference": {"type": "string", "description": "the artifact's digest"}}, "required": ["reference"]}),
    ));
    out
}

/// The definitions of drome's own act tools the attempt is shown (ARCHITECTURE.md, "drome's API,
/// from area 7.2, for OQ-23"): `drome_export`, `drome_append` and `drome_register`, each to an
/// attempt of an effect node that declares its act. A resolver and a comparison's attempt act for
/// the node, not as it, and are shown none. A call from anywhere else is refused as before.
fn act_tools(d: &Drome, a: &Attempt) -> Vec<(&'static str, String, Value)> {
    let mut out = Vec::new();
    if a.resolves.is_some() || a.role.is_some() {
        return out;
    }
    if let Ok(Some((project, name))) = crate::exports::declared(d, a) {
        out.push((
            crate::exports::EXPORT,
            format!(
                "Export an artifact you may read to the project {project}, which this node declares in exportsTo, where it becomes the next version of {name}. It is an act: it may wait for a person's approval, and this node exports at most once."
            ),
            json!({
                "type": "object",
                "properties": {"reference": {"type": "string", "description": "the digest of the artifact to export"}},
                "required": ["reference"],
            }),
        ));
    }
    if let Ok(Some(dataset)) = crate::appends::declared(d, a) {
        out.push((
            crate::appends::APPEND,
            format!(
                "Append items to the Dataset {dataset}, which this node declares in appendsTo, as its next version. An item is never rewritten: a correction is a new item that supersedes an earlier one, by its number, and both stay."
            ),
            json!({
                "type": "object",
                "properties": {"items": {
                    "type": "array",
                    "minItems": 1,
                    "description": "each item content to store or the digest of an artifact you may read, with the number of an earlier item it supersedes, if it corrects one",
                    "items": {
                        "type": "object",
                        "properties": {
                            "content": {"type": "string"},
                            "reference": {"type": "string"},
                            "supersedes": {"type": "integer"},
                        },
                    },
                }},
                "required": ["items"],
            }),
        ));
    }
    if let Ok(Some((kind, name))) = crate::registrations::declared(d, a) {
        out.push((
            crate::registrations::REGISTER,
            format!(
                "Register an artifact as a new version of the {kind} {name}, which this node declares in registers. It is compared with the current version on the owner's adoption cases, and then waits for the owner, who alone adopts it."
            ),
            json!({
                "type": "object",
                "properties": {
                    "reference": {"type": "string", "description": "the digest of the artifact to register"},
                    "contextWindow": {"type": "integer", "description": "in tokens: required for the first version of a Model only"},
                    "price": {
                        "type": "object",
                        "description": "required for the first version of a Model only",
                        "properties": {"inputPerMTok": {"type": "number"}, "outputPerMTok": {"type": "number"}},
                    },
                },
                "required": ["reference"],
            }),
        ));
    }
    out
}

pub fn is_cancelled(d: &Drome, a: &Attempt) -> Result<bool, Fault> {
    Ok(d.db.job(&a.job).map_err(Fault::db)?.is_some_and(|j| j.cancelled))
}

/// What became of one model request.
pub(crate) enum Sent {
    Settled { call: String, message: Value },
    /// Refused as too long for the model's window (FS-76), with its settlement's seq.
    TooLong { settlement: i64 },
    /// Cut off, or refused for another reason (FS-18), with its settlement's seq: `fact` is the
    /// structural fact it gives, if it gives one — `timed out`, `rate-limited` or `dropped`, or
    /// the server's status, `SERVER_FAILED` or `SERVER_REFUSED` (FS-92).
    Broken { fact: Option<&'static str>, why: String, settlement: i64 },
    /// The attempt ended while it waited, and its call was closed: nothing is settled.
    Gone,
    /// A label check stopped it before it was sent, and ended the attempt (FS-160, FS-164), for
    /// this reason.
    Refused(String),
}

/// The fact of a server that answered a 5xx: `transient` (FS-92, issue #113).
pub(crate) const SERVER_FAILED: &str = "the server failed";
/// The fact of a server that answered a 4xx other than 429 and a request too long: `policy`.
pub(crate) const SERVER_REFUSED: &str = "the server refused the request";

/// The fact of a model endpoint drome could not reach as its Model declares it: its server's
/// certificate is not one drome's host trusts, or the TLS handshake failed: `policy` (FS-92,
/// issue #128).
pub(crate) const UNREACHABLE: &str = "the endpoint could not be reached as declared";
/// The fact of a request on Claude Code's wire that `claude` ended with an error before any of
/// its requests reached Anthropic: `policy`, as a refusal is (FS-538).
pub(crate) const NOT_SENT: &str = "claude sent no request to Anthropic";

/// The fact of a response the server ended for its length, `finish_reason` `length`, whether at
/// the node's limit or the server's own: `capability`, since another model or a larger limit may
/// do it (FS-454, area 1.8).
pub(crate) const AT_LENGTH: &str = "the response ended at a length limit";
/// The `finish_reason` of such a response.
const AT_LENGTH_REASON: &str = "length";

/// What a model request that ended because its attempt had ended records as its error (FS-435).
pub(crate) const CLOSED_BY_DROME: &str ="drome closed the request: its attempt had ended";

/// Resolves once the attempt has ended, by whatever ended it, looked at every 100 ms: a request
/// still open is then closed (FS-435). Never, for a request made for an attempt that had ended
/// before it was sent — an acceptance contract's judge's, for the attempt whose result it
/// decides (5.3) — which runs to its end.
async fn attempt_ended(a: &Attempt, watch: bool) {
    if !watch {
        return std::future::pending().await;
    }
    while !a.is_ended() {
        tokio::time::sleep(std::time::Duration::from_millis(100)).await;
    }
}

/// An error with every error beneath it, as the evidence of a request that could not be sent.
fn chain(e: &(dyn std::error::Error + 'static)) -> String {
    let mut out = e.to_string();
    let mut next = e.source();
    while let Some(s) = next {
        let text = s.to_string();
        if !out.contains(&text) {
            out.push_str(": ");
            out.push_str(&text);
        }
        next = s.source();
    }
    out
}

/// Whether the error beneath a failed connection is TLS's: a rustls error — a certificate not
/// trusted, for another name or expired, or a handshake that failed — reached as itself or inside
/// an I/O error; or a server that closed the connection mid-handshake, an I/O error of kind
/// `UnexpectedEof`. A refused connection or a name that does not resolve is neither.
fn is_tls(e: &(dyn std::error::Error + 'static)) -> bool {
    if e.is::<rustls::Error>() {
        return true;
    }
    // An I/O error's `source` is its inner error's source, past the inner error itself: the
    // connector's error is an I/O error around tokio-rustls's, which is one around rustls's.
    if let Some(io) = e.downcast_ref::<std::io::Error>() {
        if io.kind() == std::io::ErrorKind::UnexpectedEof {
            return true;
        }
        if let Some(inner) = io.get_ref() {
            return is_tls(inner);
        }
    }
    e.source().is_some_and(is_tls)
}

/// The structural fact of a request that could not be sent (FS-92): a TLS failure is the endpoint
/// not reached as declared, `policy`; a timeout timed out; anything else — a refused connection, a
/// name that does not resolve, a connection lost — is the server dropping it, `transient`.
fn unsent_fact(e: &reqwest::Error) -> &'static str {
    if e.is_timeout() {
        "timed out"
    } else if e.is_connect() && is_tls(e) {
        UNREACHABLE
    } else {
        "dropped the connection"
    }
}

/// The structural fact a server's status gives, if it gives one: 429 is rate-limited, any other
/// 4xx a refusal, a 5xx the server's failure. A request too long is told by its body (FS-76).
fn status_fact(status: u16) -> Option<&'static str> {
    match status {
        429 => Some("was rate-limited"),
        400..=499 => Some(SERVER_REFUSED),
        500..=599 => Some(SERVER_FAILED),
        _ => None,
    }
}

/// The ending of an attempt whose request broke: `transient`, if the break is a structural fact,
/// or `policy` for a request the server refused; else the classifier's class. Its evidence is
/// the request's settlement (FS-91), whose output holds the server's status message.
pub(crate) fn broken(fact: Option<&'static str>, why: &str, settlement: i64) -> Ending {
    match fact {
        Some(f) if f == SERVER_REFUSED || f == UNREACHABLE || f == NOT_SENT =>Ending::fail("policy", "structural", &format!("the model's request: {f}: {why}"), vec![Ev::Seq(settlement)]),
        Some(f) if f == SERVER_FAILED => Ending::fail("transient", "structural", &format!("the model's request: {f}: {why}"), vec![Ev::Seq(settlement)]),
        Some(f) if f == AT_LENGTH => Ending::fail("capability", "structural", f, vec![Ev::Seq(settlement)]),
        Some(f) => Ending::fail("transient", "structural", &format!("the model's request {f}: {why}"), vec![Ev::Seq(settlement)]),
        None => Ending::fail(runner::CLASSIFIER_CLASS, "classifier", &format!("the model's response was refused: {why}"), vec![Ev::Seq(settlement)]),
    }
}

/// The ending of an attempt whose node has spent its cap: `budget`, shown by the settlements
/// that spent it (FS-108, FS-109). None while the node is under its cap.
pub fn over_budget(d: &Drome, a: &Attempt) -> Result<Option<Ending>, Fault> {
    let Some(cap) = a.limits.cost_cap else { return Ok(None) };
    let (spent, seqs) = d.db.spend(&a.job, &a.node).map_err(Fault::db)?;
    // A cent's millionth of slack, so that sums of prices meet the cap they add up to.
    if spent + 1e-9 < cap || seqs.is_empty() {
        return Ok(None);
    }
    let reason = format!("{} has spent {spent:.6} US dollars of its cap of {cap}: no call is made past it", a.node);
    Ok(Some(Ending::fail("budget", "structural", &reason, seqs.into_iter().map(Ev::Seq).collect())))
}

/// What a request cost, in US dollars, by the Model's price: from the usage the server reported,
/// or, with none, from drome's count of the bytes sent and of the text the model produced, so
/// that no request is free ("How drome counts tokens", FS-418).
pub fn price(spec: &Value, usage: Option<&Value>, sent: usize, produced: usize) -> f64 {
    let per = |k: &str| spec["price"][k].as_f64().unwrap_or(0.0) / 1e6;
    let (input, output) = usage_tokens(usage, sent, produced);
    input as f64 * per("inputPerMTok") + output as f64 * per("outputPerMTok")
}

/// The tokens a request was sent and the tokens the model produced: what the server reported, or
/// else drome's own count, of the request's bytes and of the model's text (area 5.6, "Tokens come
/// from the settlement"; FS-418).
pub fn usage_tokens(usage: Option<&Value>, sent: usize, produced: usize) -> (u64, u64) {
    match usage {
        Some(u) => (u["prompt_tokens"].as_f64().unwrap_or(0.0) as u64, u["completion_tokens"].as_f64().unwrap_or(0.0) as u64),
        None => (context::tokens(sent), context::tokens(produced)),
    }
}

/// How long a Model or a Tool may send no byte before its request is abandoned as timed out
/// (FS-92): its `timeoutSeconds`, 300 by default.
pub fn timeout_of(spec: &Value) -> std::time::Duration {
    std::time::Duration::from_secs_f64(spec["timeoutSeconds"].as_f64().filter(|t| *t > 0.0).unwrap_or(300.0))
}

/// Whether an earlier step request of the attempt was past the warning fraction, and so carried
/// the warning: only the first does (FS-78).
fn warned_before(d: &Drome, calls: &[CallRow], over: f64) -> Result<bool, Fault> {
    for c in calls.iter().filter(|c| is_step(c)) {
        let size = d.store.get(&c.arguments).map_err(Fault::io)?.map(|b| b.len()).unwrap_or(0);
        if context::tokens(size) as f64 > over {
            return Ok(true);
        }
    }
    Ok(false)
}

/// `POST /v1/model/next`: the next model response of the attempt.
pub async fn next(d: &Arc<Drome>, a: &Arc<Attempt>) -> Result<Value, Fault> {
    if is_cancelled(d, a)? {
        return Ok(ended(&runner::end(d, a, Ending::cancelled()).await));
    }
    let model = a.model.clone().ok_or_else(|| Fault::bad("no-model", "the attempt's node has no model"))?;
    let budget = a.budget.unwrap_or(u64::MAX);
    let calls = d.db.calls(&a.job, &a.id).map_err(Fault::db)?;
    // An attempt that goes on in a new unit first finishes the response it was on: its loop
    // asks again, and gets the same response, whose calls made already are not made again.
    if let Some(last) = calls.iter().rev().find(|c| is_step(c) && c.state == "settled") {
        let out = model_output(d, last)?;
        let message = &out["message"];
        let made = |i: usize| {
            calls.iter().any(|c| c.from_response.as_deref() == Some(&last.call) && c.from_index == Some(i as u64) && c.state != "pending")
        };
        // Not one cut at its length, whose calls are never made (FS-454).
        if whole(&out) && out["finishReason"] != AT_LENGTH_REASON && (0..tool_calls(message).len()).any(|i| !made(i)) {
            return Ok(settled_answer(&last.call, message));
        }
    }
    // Held before this step request, by the seam, until released: nothing is pushed, counted or
    // sent meanwhile (9.1).
    let nth = calls.iter().filter(|c| is_step(c)).count() as u64 + 1;
    d.seams.before_request(&a.job, &a.job_name, &a.node, nth, || a.is_ended()).await;
    if a.is_ended() {
        return Ok(ended("the attempt has ended"));
    }
    // How many step requests in a row the model has refused as too long: one is compacted and
    // sent once more, if compaction changes it; a second fails the attempt (FS-76, FS-77).
    let mut refused = 0;
    for c in calls.iter().rev().filter(|c| is_step(c) && c.state == "settled") {
        if !too_long(&model_output(d, c)?) {
            break;
        }
        refused += 1;
    }
    let mut summarised = false;
    let mut last_refusal = None;
    loop {
        if refused >= 2 {
            // No structural fact says why the model could not take the request: the classifier
            // classes it (FS-94), shown by the second refusal's settlement.
            let seq = match last_refusal {
                Some(seq) => Some(seq),
                None => calls.iter().rev().find(|c| is_step(c)).map(|c| d.db.seq_of(&a.job, Settlement::KIND, "call", &c.call)).transpose().map_err(Fault::db)?.flatten(),
            };
            let ending = Ending::fail(runner::CLASSIFIER_CLASS, too_long_source(&model.spec), "the model refused the request as too long twice", seq.into_iter().map(Ev::Seq).collect());
            return Ok(ended(&runner::end(d, a, ending).await));
        }
        if let Some(ending) = over_budget(d, a)? {
            return Ok(ended(&runner::end(d, a, ending).await));
        }
        // A Model from outside whose approval the owner withdrew is sent no further request, and
        // a Conversation whose approval was withdrawn is read no more (5.30, FS-855).
        if let Some(stop) = crate::held::stop_if_withdrawn(d, a, "Model", &model.name, model.version, &model.spec).await? {
            return Ok(stop);
        }
        if let Some(stop) = crate::held::stop_if_conversation_withdrawn(d, a, None).await? {
            return Ok(stop);
        }
        let calls = d.db.calls(&a.job, &a.id).map_err(Fault::db)?;
        let (mut parts, mut reads, people) = parts(d, a, &model, &calls)?;
        // What is new to it in its conversations, after the working history; carrying it is a read
        // of each message, and of what was left out (9.1, FS-403, FS-404, FS-409).
        // They are read from each conversation's agora: one that cannot be reached fails the
        // attempt, and nothing is recorded as pushed (10.10, FS-826, FS-827).
        let push = match crate::conversations::pending(d, a).await {
            Ok(push) => push,
            Err(e) => return e.told(d, a).await,
        };
        if let Some(p) = &push {
            parts.pushes.push((parts.rounds.len(), p.message.clone()));
            for m in p.reads() {
                reads.push((m, crate::conversations::READ_AS));
            }
        }
        let over = context::warn_fraction(&a.policy.spec).map(|f| f * budget as f64);
        let warn_over = match over {
            Some(o) if !warned_before(d, &calls, o)? => Some(o),
            _ => None,
        };
        let fitted = if refused == 1 {
            // Compaction: every result that can go goes, and the request is sent again only if
            // that changed it.
            let last = calls.iter().rev().find(|c| is_step(c)).map(|c| c.arguments.clone()).unwrap_or_default();
            let last = crate::cache::unmarked(&d.store.get(&last).map_err(Fault::io)?.unwrap_or_default());
            Some(parts.body(parts.removable(), None)).filter(|b| *b != last)
        } else {
            parts.fit(budget, warn_over)
        };
        let body = match fitted {
            Some(b) => b,
            None => {
                // Nothing left to prune: a range of the history is summarised (FS-70, FS-75).
                let range = parts.summarisable();
                if !summarised && !range.is_empty() {
                    summarised = true;
                    match summarise(d, a, &model, &parts, &range, budget).await? {
                        Sent::Settled { .. } => {}
                        Sent::Gone => return Ok(ended("the attempt has ended")),
                        Sent::Refused(reason) => return Ok(ended(&reason)),
                        Sent::TooLong { settlement } => {
                            let ending = broken(None, "the summary request was refused as too long", settlement);
                            return Ok(ended(&runner::end(d, a, ending).await));
                        }
                        Sent::Broken { fact, why, settlement } => {
                            return Ok(ended(&runner::end(d, a, broken(fact, &format!("the summary request: {why}"), settlement)).await));
                        }
                    }
                    continue;
                }
                if refused == 1 {
                    let why = "the model refused the request as too long, and compaction could not change it";
                    let seq = calls.iter().rev().find(|c| is_step(c)).map(|c| d.db.seq_of(&a.job, Settlement::KIND, "call", &c.call)).transpose().map_err(Fault::db)?.flatten();
                    let ending = Ending::fail(runner::CLASSIFIER_CLASS, too_long_source(&model.spec), why, seq.into_iter().map(Ev::Seq).collect());
                    return Ok(ended(&runner::end(d, a, ending).await));
                }
                // Nothing that can be removed is left: the model decides (FS-76, FS-77).
                parts.body(parts.removable(), None)
            }
        };
        let pushed = push;
        match request_with(d, a, &model, body, "step", None, reads, None, pushed, people).await? {
            Sent::Settled { call, message } => return Ok(settled_answer(&call, &message)),
            Sent::TooLong { settlement } => {
                refused += 1;
                last_refusal = Some(settlement);
            }
            Sent::Broken { fact, why, settlement } => {
                // A response cut off or refused is kept as an error, and its tool calls are
                // never made (FS-18, FS-19); what it gives the failure is its fact (FS-92).
                return Ok(ended(&runner::end(d, a, broken(fact, &why, settlement)).await));
            }
            Sent::Gone => return Ok(ended("the attempt has ended")),
            Sent::Refused(reason) => return Ok(ended(&reason)),
        }
    }
}

/// Makes a summary request of `range`, the history before the last round, to the node's own
/// model (FS-75).
async fn summarise(d: &Arc<Drome>, a: &Arc<Attempt>, model: &Resolved, parts: &Parts, range: &[Value], budget: u64) -> Result<Sent, Fault> {
    let upto = parts.rounds.iter().rev().nth(1).map(|r| r.response.clone());
    let body = context::summary_body(model.asked(), &context::model_line(&model.name), &a.id, range, budget, crate::cache::step(&model.spec));
    request(d, a, model, body, "summary", upto, vec![], None).await
}

/// A request's body with the Model line first in its one system message (FS-450). Every builder
/// puts it there already, so that the budget counts it; this keeps the rule for any request that
/// reaches the gateway without it, and changes nothing otherwise.
fn named(request: &[u8], line: &str) -> Vec<u8> {
    let Ok(mut body) = serde_json::from_slice::<Value>(request) else { return request.to_vec() };
    let Some(messages) = body["messages"].as_array() else { return request.to_vec() };
    let with = context::named(messages.clone(), line);
    if with == *messages {
        return request.to_vec();
    }
    body["messages"] = json!(with);
    canon::to_vec(&body)
}

/// Whether a Model's server serves tool calls: its `toolCalls`, true unless declared false (FS-510).
pub fn serves_tool_calls(spec: &Value) -> bool {
    spec["toolCalls"].as_bool().unwrap_or(true)
}

/// `request` as a Model is sent it: with no `tools` and no `tool_choice` member for one whose
/// server serves no tool calls (FS-510), its messages unchanged; as it was otherwise.
fn for_model(request: Vec<u8>, spec: &Value) -> Vec<u8> {
    if serves_tool_calls(spec) {
        return request;
    }
    let Ok(Value::Object(mut body)) = serde_json::from_slice::<Value>(&request) else { return request };
    if body.remove("tools").is_none() & body.remove("tool_choice").is_none() {
        return request;
    }
    canon::to_vec(&Value::Object(body))
}

/// Makes one model request between its two commits: its intent, with the request's bytes as its
/// arguments, so that it can be rebuilt byte for byte (FS-62); the request, streamed, every byte
/// kept as it arrives; then its response, catalogue entry and settlement (1.1). A fuse's request
/// to its judge records the order it presented the candidates in, as `candidates` (FS-185).
#[allow(clippy::too_many_arguments)]
pub(crate) async fn request(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    model: &Resolved,
    request: Vec<u8>,
    purpose: &str,
    summarises: Option<String>,
    reads: Reads,
    candidates: Option<Vec<String>>,
) -> Result<Sent, Fault> {
    request_with(d, a, model, request, purpose, summarises, reads, candidates, None, People::new()).await
}

/// The people a member's agora lines named, by conversation (9.3).
type People = std::collections::BTreeMap<String, Vec<String>>;

/// `request`, for a step request that carries what is new to the attempt in its conversations:
/// the digests of the messages, in order, and the reference to those left out, recorded as
/// `pushed` with its intent, before it is sent (9.1, FS-410).
///
/// The request runs on a task of its own, so that what closes and records it does not depend on
/// whoever asked for it: a unit stopped with its job drops its loop's connection, and the handler
/// with it, and the request is still closed by drome, its response, catalogue entry and
/// settlement recorded and its wire file removed (issue #147).
#[allow(clippy::too_many_arguments)]
pub(crate) async fn request_with(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    model: &Resolved,
    request: Vec<u8>,
    purpose: &str,
    summarises: Option<String>,
    reads: Reads,
    candidates: Option<Vec<String>>,
    pushed: Option<crate::conversations::Push>,
    people: People,
) -> Result<Sent, Fault> {
    let (d, a, model, purpose) = (d.clone(), a.clone(), model.clone(), purpose.to_string());
    let task = tokio::spawn(async move { request_on(&d, &a, &model, request, &purpose, summarises, reads, candidates, pushed, people).await });
    task.await.map_err(|e| Fault::internal(&format!("a model request's task failed: {e}")))?
}

/// `request_with`'s work, on its own task.
#[allow(clippy::too_many_arguments)]
async fn request_on(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    model: &Resolved,
    request: Vec<u8>,
    purpose: &str,
    summarises: Option<String>,
    reads: Reads,
    candidates: Option<Vec<String>>,
    pushed: Option<crate::conversations::Push>,
    people: People,
) -> Result<Sent, Fault> {
    let mut reads = reads;
    // Using a Model is reading it: the labels of the weights it names are read before the request
    // is sent (FS-333).
    if let Some((weights, _)) = crate::registrations::model_labels(&d.db, &model.spec).map_err(|e| Fault::internal(&e))? {
        reads.push((weights, "model"));
    }
    let calls = d.db.calls(&a.job, &a.id).map_err(Fault::db)?;
    let already: HashSet<String> = d.db.reads(&a.job, &a.id).map_err(Fault::db)?.into_iter().collect();
    // The label checks, before anything is recorded or sent: what the request carries for the
    // first time is read as it is sent, so it counts (ARCHITECTURE.md, "What carries labels").
    // evaluation-only content reaches a check or a declassify node alone (FS-164); the model must
    // be one the policy places what the attempt has read on (FS-160).
    // A judge request carries its case and its answer each time, read before or not: neither
    // counts among what its attempt read, so each labels the request it is in (7.9, 12.1).
    let judging = crate::cases::judging(purpose);
    let new: Vec<String> = reads.iter().filter(|(r, how)| !r.is_empty() && *how != "answer" && (judging || !already.contains(r))).map(|(r, _)| r.clone()).collect();
    let fault = |e: String| Fault::internal(&e);
    // A judge request is the Check's, made on its behalf: what it carries is read as a check
    // reads it, and placement alone may stop it (7.9, FS-714).
    let role = if judging { "check" } else { crate::labels::role(&a.decl) };
    for r in &new {
        if let Some(l) = crate::labels::of_given(d, a, r).map_err(fault)? {
            if !crate::labels::may_read(role, &l) {
                let seen = crate::labels::of_attempt(d, a, &new).map_err(fault)?;
                return Ok(Sent::Refused(crate::labels::refuse(d, a, "read", r, &seen).await));
            }
        }
    }
    let labels = crate::labels::of_attempt(d, a, &new).map_err(fault)?;
    if !crate::labels::placed(&a.policy.spec, &labels.level, "models", &model.name) {
        let what = format!("{}@{}", model.name, model.version);
        return Ok(Sent::Refused(crate::labels::refuse(d, a, "model", &what, &labels).await));
    }
    // The cache step of the model's server, applied to the request as it is sent and recorded,
    // under the scope of the job's project (6.3, FS-309); a credential the step needs is the
    // project's own secret, or the request is refused before it is sent.
    let request = for_model(named(&request, &context::model_line(&model.name)), &model.spec);
    let project = runner::project_of(d, &a.job);
    let step = crate::cache::step(&model.spec);
    let (request, cache) = crate::cache::apply(step, &crate::cache::scope(&d.instance, &project), &request);
    let (secret, no_credential) = match proxy::credential_in(d, &project, model)? {
        Ok(secret) => (secret, None),
        Err(why) => (None, Some(why)),
    };
    let arguments = d.store.put(&request).map_err(Fault::io)?;
    crate::labels::record(&d.db, &arguments, &labels).map_err(fault)?;
    let call = format!("{}-c{}", a.id, calls.len() + 1);
    let nth = d.db.calls_to(&a.job, &a.node, &model.name).map_err(Fault::db)? + 1;
    let at = a.at(&model.name, nth);

    d.seams.at(&at, Point::P1);
    let mut recs: Vec<Record> = Vec::new();
    let mut seen = already;
    for (r, how) in reads {
        if !r.is_empty() && seen.insert(r.clone()) {
            recs.push(a.read(&r, how).record());
        }
    }
    if let Some(p) = pushed {
        recs.push(p.record(&a.id, &call).record());
    }
    recs.push(
        Intent {
            call: call.clone(),
            attempt: a.id.clone(),
            identity: a.identity(),
            target: Target { kind: "model".into(), name: model.name.clone(), version: Some(model.version), call: None },
            class: None,
            compensation: None,
            secret: secret.as_ref().map(|(s, _)| s.clone()),
            arguments,
            from: None,
            tokens: Some(context::tokens(request.len())),
            purpose: Some(purpose.into()),
            summarises,
            proposal: None,
            candidates,
            cache: Some(cache),
            people: Some(people).filter(|p| !p.is_empty()),
        }
        .record(),
    );
    // A slot of its server, taken before the request is recorded or sent and given back when it
    // settles, however it settles; the time it waited is recorded with its intent, and counts
    // toward the job's deadline alone: a waiting request whose attempt ends is never sent (3.5,
    // FS-701 to FS-703).
    let server = crate::queue::key(&model.spec);
    let _slot = match crate::queue::limit(d, &server) {
        Some(limit) => {
            let asked = std::time::Instant::now();
            // Shown in `view` as waiting for its Model while it waits (5.27, FS-760).
            let marked = crate::queue::mark(&a.id, &model.name);
            let slot = tokio::select! {
                s = crate::queue::take(server.clone(), limit) => s,
                _ = attempt_ended(a, true) => {
                    d.log(format!("{call}: its attempt ended while it waited for a slot of {} {}", server.0, server.1));
                    return Ok(Sent::Gone);
                }
            };
            drop(marked);
            let waited = asked.elapsed().as_millis() as u64;
            if waited > 0 {
                d.log(format!("{call}: waited {waited} ms for a slot of {} {} (limit {limit})", server.0, server.1));
            }
            if let Some(intent) = recs.last_mut() {
                intent.body["queuedMs"] = json!(waited);
            }
            Some(slot)
        }
        None => None,
    };
    if let Err(e) = d.db.append(&a.job, "", &recs) {
        return Err(Fault::log_refused(d, a, e).await);
    }
    d.seams.at(&at, Point::P2);

    // A Model whose credential the attempt's project does not hold receives nothing: the request
    // is closed refused, naming the project, and the attempt cannot go on without it (6.3).
    if let Some(why) = no_credential {
        if let Err(e) = d.db.append(&a.job, "", &[Closing::of(&call, "refused", why.clone()).record()]) {
            return Err(Fault::log_refused(d, a, e).await);
        }
        d.log(format!("{call}: {why}"));
        return Ok(Sent::Refused(runner::end(d, a, Ending::fail("policy", "structural", &why, vec![])).await));
    }

    // On Claude Code's wire, `claude` is made ready and its version checked first; one of another
    // version is not run, and the request is closed refused (FS-539).
    let claude = if crate::claude_code::is_wire(&model.spec) {
        match crate::claude_code::prepare(d, &a.job, &call, &model.spec, &request, max_tokens(a), labels.clone(), timeout_of(&model.spec)).await {
            Ok(run) => Some(run),
            Err(why) => {
                if let Err(e) = d.db.append(&a.job, "", &[Closing::of(&call, "refused", why.clone()).record()]) {
                    return Err(Fault::log_refused(d, a, e).await);
                }
                d.log(format!("{call}: {why}"));
                return Ok(Sent::Refused(runner::end(d, a, Ending::fail("policy", "structural", &why, vec![])).await));
            }
        }
    } else {
        None
    };

    let url = match claude {
        Some(_) => crate::claude_code::SCHEME.to_string(),
        None => format!("{}/chat/completions", model.spec["endpoint"].as_str().unwrap_or_default().trim_end_matches('/')),
    };
    let mut wire_file = d.details.open_wire(&a.job, &call).map_err(Fault::io)?;
    let mut wire = Vec::new();
    let mut stream = Stream::default();
    // No byte for the Model's timeout, and the request is abandoned (FS-92).
    let wait = timeout_of(&model.spec);
    let mut fact: Option<&'static str> = None;
    let mut post = d.http.post(&url).header("Content-Type", "application/json").header("Accept", "text/event-stream");
    if let Some((_, value)) = &secret {
        post = post.bearer_auth(value);
    }
    // Whether drome had a connection to the server, TLS included: a request that never had one
    // settles no tokens (FS-434).
    let mut connected = true;
    // Whether the attempt ended while its request was open, which drome then closed (FS-435).
    let mut closed = false;
    let watch = !a.is_ended();
    // What `claude` reported its run cost, on Claude Code's wire (FS-540).
    let mut claude_cost = None;
    let status = if let Some(run) = claude {
        let x = crate::claude_code::exchange(run, model.spec["model"].as_str().unwrap_or_default(), wait, attempt_ended(a, watch), &mut wire_file, &mut wire, &mut stream)
            .await
            .map_err(Fault::io)?;
        connected = x.connected;
        closed = x.closed;
        fact = x.fact;
        claude_cost = x.claude_cost;
        x.status
    } else {
    let sent = tokio::select! {
        sent = tokio::time::timeout(wait, post.body(request.clone()).send()) => Some(sent),
        _ = attempt_ended(a, watch) => None,
    };
    match sent {
        None => {
            stream.error = Some(json!(CLOSED_BY_DROME));
            closed = true;
            None
        }
        Some(Ok(Ok(mut response))) => {
            let status = response.status().as_u16();
            loop {
                let chunk = tokio::select! {
                    chunk = tokio::time::timeout(wait, response.chunk()) => chunk,
                    _ = attempt_ended(a, watch) => {
                        // Dropping the response closes its connection: the server sees its
                        // stream closed by drome.
                        stream.error = Some(json!(CLOSED_BY_DROME));
                        closed = true;
                        break;
                    }
                };
                match chunk {
                    Ok(Ok(Some(bytes))) => {
                        wire_file.write_all(&bytes).map_err(Fault::io)?;
                        wire.extend_from_slice(&bytes);
                        stream.feed(&bytes);
                        d.seams.chunks(&at, stream.chunks);
                    }
                    Ok(Ok(None)) => break,
                    // A stream whole by its own protocol, its finish and [DONE] read, has nothing
                    // left to lose: a connection that then ends uncleanly, as a TLS server's that
                    // closes it with no close_notify, does not cut it off (FS-18).
                    Ok(Err(_)) if stream.complete() => break,
                    Ok(Err(e)) => {
                        stream.error = Some(json!(format!("the response broke off: {}", chain(&e))));
                        fact = Some("dropped the connection");
                        break;
                    }
                    Err(_) => {
                        stream.error = Some(json!(format!("no byte of the response came for {} s", wait.as_secs_f64())));
                        fact = Some("timed out");
                        break;
                    }
                }
            }
            Some(status)
        }
        Some(Ok(Err(e))) => {
            stream.error = Some(json!(format!("the request could not be sent: {}", chain(&e))));
            connected = !e.is_connect();            fact = Some(unsent_fact(&e));
            None
        }
        Some(Err(_)) => {
            stream.error = Some(json!(format!("no answer came for {} s", wait.as_secs_f64())));
            fact = Some("timed out");
            None
        }
    }
    };
    d.seams.at(&at, Point::P3);

    // A refusal is a JSON error body, not a stream.
    if let Some(s) = status.filter(|s| !(200..300).contains(s)) {
        if stream.error.is_none() {
            let body: Value = serde_json::from_slice(&wire).unwrap_or(Value::Null);
            stream.error = Some(if body["error"].is_null() { json!(format!("the model answered {s}")) } else { body["error"].clone() });
        }
    }
    let complete = status.is_some_and(|s| (200..300).contains(&s)) && stream.complete();
    if let Some(f) = status.and_then(status_fact) {
        fact = Some(f);
    } else if fact.is_none() && status.is_some_and(|s| (200..300).contains(&s)) && !complete && stream.error.is_none() {
        // The stream ended before its finish and [DONE]: the connection closed before the
        // response was whole.
        fact = Some("dropped the connection");
    }
    let content = d.store.put(&wire).map_err(Fault::io)?;
    let message = stream.message();
    let output = json!({"content": message["content"], "message": message, "finishReason": stream.finish, "error": stream.error, "usage": stream.usage});
    let refused_too_long = too_long(&output);
    let why = stream.error.as_ref().map(|e| e.as_str().map(str::to_string).unwrap_or_else(|| canon::to_string(e))).unwrap_or_else(|| "cut off".into());
    let (cost, (tokens_in, tokens_out)) = if connected {
        (price(&model.spec, stream.usage.as_ref(), request.len(), stream.produced()), usage_tokens(stream.usage.as_ref(), request.len(), stream.produced()))
    } else {
        (0.0, (0, 0))
    };
    let output = d.store.put(&canon::to_vec(&output)).map_err(Fault::io)?;
    // What the model answered, from what it was sent, carries the same labels.
    for digest in [&content, &output] {
        crate::labels::record(&d.db, digest, &labels).map_err(fault)?;
    }
    let shown: Value = serde_json::from_slice(&request).unwrap_or(Value::Null);
    let host = crate::projects::detail_host_of_job(d, &a.job);
    let (reference, digest) = d
        .details
        .write(
            &host,
            &a.job,
            &call,
            &[
                json!({"call": call, "url": url, "request": shown}),
                json!({"status": status, "response": String::from_utf8_lossy(&wire), "complete": complete}),
            ],
        )
        .map_err(Fault::io)?;
    let recs = [
        Response { call: call.clone(), content, error: !complete }.record(),
        Catalogue { call: call.clone(), reference, digest, host, labels: json!({}) }.record(),
        Settlement { cost_usd: Some(cost), tokens_in: Some(tokens_in), tokens_out: Some(tokens_out), claude_cost_usd: claude_cost, ..Settlement::of(&call, output) }.record(),
    ];
    // An attempt whose unit stopped while it waited has had this call closed: nothing settles.
    let seqs = match d.db.settle_if_open(&a.job, &call, &recs) {
        Ok(Some(seqs)) => seqs,
        Ok(None) => {
            d.log(format!("{call}: its answer came after its attempt {} ended; it is not recorded", a.id));
            return Ok(Sent::Gone);
        }
        Err(e) => return Err(Fault::log_refused(d, a, e).await),
    };
    let _ = std::fs::remove_file(d.details.wire_path(&a.job, &call));
    d.seams.at(&at, Point::P4);
    let settlement = seqs[2];

    Ok(if closed {
        Sent::Gone
    } else if complete && stream.finish.as_deref() == Some(AT_LENGTH_REASON) {
        // Whole by its protocol and recorded as received, but the model did not finish: its tool
        // calls, if any, are not made, as a cut-off response's are not (FS-19, FS-454).
        Sent::Broken { fact: Some(AT_LENGTH), why: AT_LENGTH.into(), settlement }
    } else if complete {
        Sent::Settled { call, message }
    } else if refused_too_long {
        Sent::TooLong { settlement }
    } else {
        Sent::Broken { fact, why, settlement }
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A Model without tool calls is sent no `tools` and no `tool_choice`, its messages as they
    /// were; any other is sent the request unchanged (FS-510).
    #[test]
    fn a_model_without_tool_calls_is_sent_none() {
        let body = canon::to_vec(&json!({"model": "tm", "messages": [{"role": "user", "content": "hi"}],
                                         "tools": [{"type": "function"}], "tool_choice": "auto"}));
        assert_eq!(for_model(body.clone(), &json!({})), body);
        assert_eq!(for_model(body.clone(), &json!({"toolCalls": true})), body);
        let sent: Value = serde_json::from_slice(&for_model(body, &json!({"toolCalls": false}))).unwrap();
        assert_eq!(sent, json!({"model": "tm", "messages": [{"role": "user", "content": "hi"}]}));
        let plain = canon::to_vec(&json!({"model": "tm", "messages": []}));
        assert_eq!(for_model(plain.clone(), &json!({"toolCalls": false})), plain);
    }

    /// What a check wrote is cut at 4000 bytes, never inside a character, and says so (FS-499).
    #[test]
    fn what_a_check_wrote_is_cut_at_a_characters_boundary() {
        assert_eq!(cut_written(b"M-D", 4000), "M-D");
        let long = format!("{}M-END", "x".repeat(9995));
        let got = cut_written(long.as_bytes(), 4000);
        assert!(got.starts_with(&"x".repeat(4000)));
        assert!(got.ends_with("\ndrome: cut to 4000 of 10000 bytes"));
        assert!(!got.contains("M-END"));
        // A two-byte character across the limit is left out whole.
        let across = format!("{}é{}", "x".repeat(3999), "y".repeat(10));
        let got = cut_written(across.as_bytes(), 4000);
        assert_eq!(got.split('\n').next().unwrap(), "x".repeat(3999));
        assert!(got.ends_with(&format!("cut to 4000 of {} bytes", across.len())));
    }

    /// A response cut at its length is whole by its protocol, and its fact is `capability`, from
    /// the structure, shown by its settlement (FS-454, a row of FS-92's table).
    #[test]
    fn a_response_cut_at_its_length_is_capability() {
        let mut s = Stream::default();
        s.feed(&frame(1, chunk(json!({"content": "cut"}), None)));
        s.feed(&frame(2, chunk(json!({}), Some("length"))));
        s.feed(b"data: [DONE]\n\n");
        assert!(s.complete());
        assert_eq!(s.finish.as_deref(), Some(AT_LENGTH_REASON));
        let e = broken(Some(AT_LENGTH), AT_LENGTH, 7);
        assert_eq!((e.outcome, e.class), ("failed", Some(("capability", "structural"))));
        assert_eq!(e.reason, "the response ended at a length limit");
        assert!(matches!(e.records.as_slice(), [Ev::Seq(7)]));
    }

    fn frame(n: u64, chunk: Value) -> Vec<u8> {
        format!("id: {n}\ndata: {chunk}\n\n").into_bytes()
    }

    fn chunk(delta: Value, finish: Option<&str>) -> Value {
        json!({"choices": [{"index": 0, "delta": delta, "finish_reason": finish}]})
    }

    #[test]
    fn a_streamed_tool_call_is_assembled_from_its_pieces() {
        let mut s = Stream::default();
        let mut wire = Vec::new();
        wire.extend(frame(1, chunk(json!({"role": "assistant"}), None)));
        wire.extend(frame(2, chunk(json!({"tool_calls": [{"index": 0, "id": "call-1", "function": {"name": "probe-reads", "arguments": ""}}]}), None)));
        wire.extend(frame(3, chunk(json!({"tool_calls": [{"index": 0, "function": {"arguments": "{\"q\":"}}]}), None)));
        wire.extend(frame(4, chunk(json!({"tool_calls": [{"index": 0, "function": {"arguments": "7}"}}]}), None)));
        wire.extend(frame(5, chunk(json!({}), Some("tool_calls"))));
        wire.extend(b"data: [DONE]\n\n");
        // Byte by byte, as a network may hand it over.
        for b in &wire {
            s.feed(std::slice::from_ref(b));
        }
        assert_eq!(s.chunks, 5);
        assert!(s.complete());
        let m = s.message();
        assert_eq!(m["tool_calls"][0]["function"]["name"], "probe-reads");
        assert_eq!(m["tool_calls"][0]["function"]["arguments"], "{\"q\":7}");
    }

    #[test]
    fn a_stream_without_its_end_is_cut_off() {
        let mut s = Stream::default();
        s.feed(&frame(1, chunk(json!({"content": "hel"}), None)));
        s.feed(&frame(2, chunk(json!({"content": "lo"}), Some("stop"))));
        assert!(!s.complete(), "no [DONE]");
        assert_eq!(s.message()["content"], "hello");
        s.feed(b"data: [DONE]\n\n");
        assert!(s.complete());
    }

    #[test]
    fn chunks_are_counted_as_they_complete() {
        let mut s = Stream::default();
        let f = frame(1, chunk(json!({"content": "x"}), None));
        s.feed(&f[..f.len() - 1]);
        assert_eq!(s.chunks, 0);
        s.feed(&f[f.len() - 1..]);
        assert_eq!(s.chunks, 1);
    }

    #[test]
    fn the_usage_chunk_is_read_for_its_usage_and_the_text_is_what_the_model_produced() {
        let mut s = Stream::default();
        s.feed(&frame(1, chunk(json!({"reasoning_content": "think"}), None)));
        s.feed(&frame(2, chunk(json!({"content": "héllo"}), None)));
        s.feed(&frame(3, chunk(json!({"tool_calls": [{"index": 0, "id": "c", "function": {"name": "t", "arguments": "{}"}}]}), Some("tool_calls"))));
        s.feed(&frame(4, json!({"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 4}})));
        s.feed(b"data: [DONE]\n\n");
        assert!(s.complete());
        assert_eq!(s.finish.as_deref(), Some("tool_calls"));
        assert_eq!(s.usage, Some(json!({"prompt_tokens": 9, "completion_tokens": 4})));
        assert_eq!(s.produced(), "think".len() + "héllo".len() + "{}".len());
        assert_eq!(s.message()["content"], "héllo");
    }

    #[test]
    fn a_servers_status_gives_its_fact() {
        assert_eq!(status_fact(429), Some("was rate-limited"));
        assert_eq!(status_fact(404), Some(SERVER_REFUSED));
        assert_eq!(status_fact(400), Some(SERVER_REFUSED));
        assert_eq!(status_fact(500), Some(SERVER_FAILED));
        assert_eq!(status_fact(503), Some(SERVER_FAILED));
        assert_eq!(status_fact(200), None);
    }

    /// The connector's error for a certificate drome's host does not trust, as reqwest gives it:
    /// an I/O error around tokio-rustls's I/O error around rustls's (issue #128).
    fn untrusted() -> std::io::Error {
        let rustls = rustls::Error::InvalidCertificate(rustls::CertificateError::UnknownIssuer);
        std::io::Error::other(std::io::Error::new(std::io::ErrorKind::InvalidData, rustls))
    }

    #[test]
    fn a_certificate_not_trusted_or_a_handshake_cut_short_is_tls_and_a_refusal_is_not() {
        assert!(is_tls(&untrusted()));
        assert!(is_tls(&rustls::Error::InvalidCertificate(rustls::CertificateError::Expired)));
        assert!(is_tls(&std::io::Error::new(std::io::ErrorKind::UnexpectedEof, "tls handshake eof")));
        assert!(!is_tls(&std::io::Error::from(std::io::ErrorKind::ConnectionRefused)));
        assert!(!is_tls(&std::io::Error::other("failed to lookup address information: Name or service not known")));
    }

    #[test]
    fn the_endpoint_not_reached_as_declared_is_policy() {
        let e = broken(Some(UNREACHABLE), "invalid peer certificate: UnknownIssuer", 7);
        assert_eq!((e.outcome, e.class), ("failed", Some(("policy", "structural"))));
        assert!(e.reason.contains(UNREACHABLE), "{}", e.reason);
        assert_eq!(e.records, vec![Ev::Seq(7)]);
        let e = broken(Some("dropped the connection"), "connection refused", 7);
        assert_eq!(e.class, Some(("transient", "structural")));
    }

    #[test]
    fn an_error_is_shown_with_every_error_beneath_it() {
        let shown = chain(&untrusted());
        assert!(shown.contains("UnknownIssuer"), "{shown}");
    }

    #[test]
    fn tokens_are_the_servers_usage_or_drome_s_count() {
        assert_eq!(usage_tokens(Some(&json!({"prompt_tokens": 12, "completion_tokens": 5})), 999, 999), (12, 5));
        assert_eq!(usage_tokens(None, 9, 4), (3, 2));
        let spec = json!({"price": {"inputPerMTok": 1000000.0, "outputPerMTok": 2000000.0}});
        assert!((price(&spec, Some(&json!({"prompt_tokens": 3, "completion_tokens": 1})), 0, 0) - 5.0).abs() < 1e-9);
    }
}

#[cfg(test)]
mod fence_tests {
    use super::*;
    use crate::labels::Labels;
    use crate::testing;

    fn manifest(kind: &str, name: &str, spec: Value) -> Value {
        json!({"apiVersion": "drome/v0", "kind": kind, "metadata": {"name": name, "version": 1}, "spec": spec})
    }

    /// From area 6.4 the model fence is a backstop (FS-160, FS-161): drome chooses no model the
    /// labels an attempt could reach forbid, so only a request carrying content the attempt was
    /// never given reaches it. Such a request is refused before anything of it is recorded or
    /// sent, and the attempt fails `policy` from `structural`, its `refused` record naming the fence.
    #[tokio::test]
    async fn a_request_the_placement_forbids_is_refused_before_it_is_sent() {
        let dir = tempfile::tempdir().unwrap();
        let d = testing::drome(dir.path());
        let nowhere = "http://127.0.0.1:9";
        for m in [
            manifest("Tool", "ch", json!({"endpoint": "mcp://127.0.0.1:9/mcp", "source": {"confidentiality": {"level": "public"}, "integrity": "trusted"}, "calls": {"ch": {"class": "reads"}}})),
            manifest("Model", "mr", json!({"model": "mr", "endpoint": format!("{nowhere}/v1"), "contextWindow": 32768, "price": {"inputPerMTok": 0, "outputPerMTok": 0}})),
            manifest("Policy", "p", json!({"placement": [{"confidentiality": "private", "models": ["ml"]}]})),
        ] {
            let a = testing::apply(&d, m);
            assert_eq!(a.outcome, "registered", "{:?}", a.reasons);
        }
        let job = manifest(
            "Job",
            "j1",
            json!({"nodes": [{"name": "n1", "executes": "agent", "model": "mr", "tools": [], "instructions": "i", "task": "t",
                              "output": {"schema": {}, "strength": "schema"}}],
                   "result": "n1", "accepts": {"person": true}, "policy": "p",
                   "budget": {"costCapUsd": 1000, "deadlineSeconds": 86400}}),
        );
        let a = testing::apply(&d, job);
        assert_eq!(a.outcome, "admitted", "{:?}", a.reasons);
        let job = a.job.unwrap();
        // n1 could reach nothing private, so its attempt starts on mr.
        let ids = runner::record_start(&d, &job, "n1", &runner::Start::default()).unwrap();
        assert_eq!(ids.len(), 1);
        let at = runner::attempt_of(&d, &job, "n1", &ids[0]).unwrap();
        let private = d.store.put(b"\"private to p-4711\"").unwrap();
        crate::labels::record(&d.db, &private, &Labels::strictest("p-4711", Default::default())).unwrap();
        let model = at.model.clone().unwrap();
        let Ok(sent) = request(&d, &at, &model, br#"{"messages": []}"#.to_vec(), "step", None, vec![(private, "input")], None).await else {
            panic!("the request failed rather than being refused");
        };
        assert!(matches!(sent, Sent::Refused(_)), "the request was not refused");
        assert!(d.db.calls(&job, &at.id).unwrap().is_empty(), "the refused request was recorded as a call");
        let refused = d.db.records_where(&job, Refused::KIND, "attempt", &at.id).unwrap();
        assert_eq!(refused.iter().map(|r| r.2["fence"].clone()).collect::<Vec<_>>(), vec![json!("model")]);
        let ended = d.db.records_where(&job, AttemptEnded::KIND, "attempt", &at.id).unwrap();
        let e = &ended.last().expect("the attempt has not ended").2;
        assert_eq!((&e["outcome"], &e["class"], &e["classSource"]), (&json!("failed"), &json!("policy"), &json!("structural")));
    }

    fn names(tools: &[Value]) -> Vec<String> {
        tools.iter().map(|t| t["function"]["name"].as_str().unwrap_or_default().to_string()).collect()
    }

    /// drome's own act tools are shown only to an attempt of an effect node declaring their act
    /// (FS-388): an agent appending to ds is shown drome_append, naming ds; one declaring nothing,
    /// a resolver and a comparison's attempt of the appending node, none of the three.
    #[tokio::test]
    async fn an_act_tool_is_shown_only_where_its_act_is_declared() {
        let dir = tempfile::tempdir().unwrap();
        let d = testing::drome(dir.path());
        for m in [
            manifest("Tool", "ch", json!({"endpoint": "mcp://127.0.0.1:9/mcp", "source": {"confidentiality": {"level": "public"}, "integrity": "trusted"}, "calls": {"ch": {"class": "reads"}}})),
            manifest("Model", "mr", json!({"model": "mr", "endpoint": "http://127.0.0.1:9/v1", "contextWindow": 32768, "price": {"inputPerMTok": 0, "outputPerMTok": 0}})),
            manifest("Dataset", "ds", json!({})),
        ] {
            let a = testing::apply(&d, m);
            assert_eq!(a.outcome, "registered", "{:?}", a.reasons);
        }
        let agent = |name: &str, extra: Value| {
            let mut n = json!({"name": name, "executes": "agent", "touches": "effect", "model": "mr", "tools": [], "instructions": "i", "task": "t",
                               "output": {"schema": {}, "strength": "schema"}});
            n.as_object_mut().unwrap().extend(extra.as_object().unwrap().clone());
            n
        };
        let job = manifest(
            "Job",
            "j1",
            json!({"nodes": [agent("n1", json!({"appendsTo": "ds"})), agent("n2", json!({}))],
                   "result": "n1", "accepts": {"person": true},
                   "budget": {"costCapUsd": 1000, "deadlineSeconds": 86400}}),
        );
        let a = testing::apply(&d, job);
        assert_eq!(a.outcome, "admitted", "{:?}", a.reasons);
        let job = a.job.unwrap();
        let attempt = |node: &str| {
            let ids = runner::record_start(&d, &job, node, &runner::Start::default()).unwrap();
            runner::attempt_of(&d, &job, node, &ids[0]).unwrap()
        };
        let acts = [crate::exports::EXPORT, crate::appends::APPEND, crate::registrations::REGISTER];
        let shown = |a: &Attempt| names(&tool_definitions(&d, a)).into_iter().filter(|n| acts.contains(&n.as_str())).collect::<Vec<_>>();
        let n1 = attempt("n1");
        assert_eq!(shown(&n1), vec![crate::appends::APPEND]);
        let def = tool_definitions(&d, &n1).into_iter().find(|t| t["function"]["name"] == crate::appends::APPEND).unwrap();
        assert!(def["function"]["description"].as_str().unwrap().contains("Dataset ds"), "{def}");
        assert_eq!(def["function"]["parameters"]["required"], json!(["items"]));
        assert!(shown(&attempt("n2")).is_empty());
        let mut resolver = Arc::try_unwrap(n1).ok().expect("n1's attempt is held elsewhere");
        resolver.resolves = Some("q1".into());
        assert!(shown(&resolver).is_empty(), "a resolver acts for the node, not as it");
        resolver.resolves = None;
        resolver.role = Some(crate::registrations::COMPARISON);
        assert!(shown(&resolver).is_empty(), "a comparison's attempt acts on the node's output, not as it");
    }
}
