// SPDX-License-Identifier: Apache-2.0

//! The context assembler (ARCHITECTURE.md, "drome's API, from area 1.3"): builds each step
//! request of an agent from recorded parts, within the node's budget, in FS-65's order —
//! instructions, skills, task, the inputs (2.1), what the attempt remembered, the working
//! history — and never accumulates one (FS-62 to FS-81, FS-344).
//!
//! What is sent is a function of the log and the store: the rounds of the working history are
//! the attempt's settled step responses with their calls' results, a summary stands in for the
//! range it replaced, and pruning removes the oldest results until the request fits. Nothing
//! here writes; the gateway records what it sends.
use serde_json::{Value, json};

use crate::canon;

/// How drome counts tokens: one per 3 bytes of a request's body, rounded up, whatever the model
/// ("How drome counts tokens").
pub fn tokens(bytes: usize) -> u64 {
    (bytes as u64).div_ceil(3)
}

/// A request's tokens as it is sent: with what its Model's cache step adds, which drome adds as
/// the request is sent, after the fit (FS-66; "drome's API, for issue #143").
pub fn sent_tokens(step: &str, body: &[u8]) -> u64 {
    tokens(crate::cache::sent_len(step, body))
}

pub const SUMMARISE: &str = "drome: summarise";
pub const SUMMARY_PREFIX: &str = "drome: summary of earlier steps:";
pub const REMEMBERED: &str = "drome: remembered";
pub const PROPOSAL: &str = "Proposal only: drome records the call and does not make it.";

/// The context budget a node runs with: the one it declares, or, for `auto` or none, its
/// policy's default, or else its model's window (FS-67, FS-68). The window is an upper limit
/// on any budget (SCHEMA.yaml, `contextWindow`).
pub fn budget(node: &Value, policy: &Value, model: &Value) -> u64 {
    let window = crate::windows::tokens(model);
    let declared = node["context"]["budget"].as_u64().or_else(|| policy["context"]["defaultBudget"].as_u64());
    match (declared, window) {
        (Some(b), Some(w)) => b.min(w),
        (Some(b), None) => b,
        (None, Some(w)) => w,
        (None, None) => u64::MAX,
    }
}

/// The policy's warning fraction, if it sets one (FS-78).
pub fn warn_fraction(policy: &Value) -> Option<f64> {
    policy["context"]["warnFraction"].as_f64()
}

/// When a tool result is spilled, and how much of it stays (FS-72).
#[derive(Clone, Copy, Debug)]
pub struct Spill {
    pub limit: usize,
    pub head: usize,
    pub tail: usize,
}

pub fn spill(policy: &Value) -> Option<Spill> {
    let s = &policy["context"]["spill"];
    Some(Spill {
        limit: s["limitBytes"].as_u64()? as usize,
        head: s["headBytes"].as_u64()? as usize,
        tail: s["tailBytes"].as_u64()? as usize,
    })
}

/// The node's fixed parts, as a request carries them: the one `system` message, the instructions
/// then each skill's text in order, separated by a blank line, and the task as a `user` message
/// ("How a request is laid out", FS-416). With neither instructions nor skills, no system message.
pub fn fixed_messages(instructions: &str, skills: &[String], task: &str) -> Vec<Value> {
    let parts: Vec<&str> = std::iter::once(instructions).chain(skills.iter().map(String::as_str)).filter(|p| !p.is_empty()).collect();
    let mut out = Vec::new();
    if !parts.is_empty() {
        out.push(json!({"role": "system", "content": parts.join("\n\n")}));
    }
    out.push(json!({"role": "user", "content": task}));
    out
}

/// The line that tells a model its drome alias (FS-450 as corrected by issue #148): the Model's
/// name, the same in every job. The `model` it is served as is left out, since the models know it.
pub fn model_line(name: &str) -> String {
    format!("drome: your drome alias is {name}")
}

/// The line that tells a member of `conversation` the other members of its job, by the tags their
/// posts are signed with (FS-451 as corrected in area 9.2): `[a]`, `[a] and [b]`, `[a], [b] and
/// [c]`, or `not yet known` when there are none.
pub fn agora_line(conversation: &str, others: &[String]) -> String {
    let tags: Vec<String> = others.iter().map(|t| format!("[{t}]")).collect();
    let listed = match tags.as_slice() {
        [] => "not yet known".to_string(),
        [one] => one.clone(),
        [init @ .., last] => format!("{} and {last}", init.join(", ")),
    };
    format!("drome: in the agora {conversation} the other members are {listed}")
}

/// The one system message's text, if the messages begin with one whose content is text.
fn system_text(messages: &[Value]) -> Option<&str> {
    messages.first().filter(|m| m["role"] == "system").and_then(|m| m["content"].as_str())
}

/// `messages` with `line` first in their one system message, then a blank line, then what it
/// held; with no system message, one holding `line` alone is added first (FS-416, FS-450). A
/// system message that already begins with `line` is left as it is.
pub fn named(mut messages: Vec<Value>, line: &str) -> Vec<Value> {
    match system_text(&messages) {
        Some(text) if text == line || text.starts_with(&format!("{line}\n\n")) => {}
        Some(text) => {
            let joined = if text.is_empty() { line.to_string() } else { format!("{line}\n\n{text}") };
            messages[0]["content"] = json!(joined);
        }
        None => messages.insert(0, json!({"role": "system", "content": line})),
    }
    messages
}

/// `messages` with `line` last in their one system message, after a blank line (FS-451); with no
/// system message, one holding `line` alone is added first.
pub fn ending(mut messages: Vec<Value>, line: &str) -> Vec<Value> {
    match system_text(&messages) {
        Some(text) => {
            let joined = if text.is_empty() { line.to_string() } else { format!("{text}\n\n{line}") };
            messages[0]["content"] = json!(joined);
        }
        None => messages.insert(0, json!({"role": "system", "content": line})),
    }
    messages
}

/// A request's body as drome sends every one: streamed, asking the server for its usage (FS-417),
/// its `user` messages joined so that no two are in a row (FS-506).
pub fn request(model: &str, messages: Vec<Value>) -> Value {
    json!({"model": model, "messages": joined(messages), "stream": true, "stream_options": {"include_usage": true}})
}

/// `messages` with each `user` message that follows a `user` message appended to it, after a
/// blank line, and not sent on its own (FS-506; "drome's API, from area 1.10"). Requests are
/// built part by part, so pruning, counting and the rebuild work on the parts; this is the send.
pub fn joined(messages: Vec<Value>) -> Vec<Value> {
    let mut out: Vec<Value> = Vec::with_capacity(messages.len());
    for m in messages {
        if let (Some(text), Some(p)) = (m["content"].as_str().filter(|_| m["role"] == "user"), out.last_mut().filter(|p| p["role"] == "user")) {
            if let Some(head) = p["content"].as_str() {
                let both = format!("{head}\n\n{text}");
                p["content"] = json!(both);
                continue;
            }
        }
        out.push(m);
    }
    out
}

/// What the fixed parts count as: their messages as a request's body holds them (FS-344).
pub fn fixed_tokens(fixed: &[Value]) -> u64 {
    tokens(canon::to_vec(&json!({"messages": fixed})).len())
}

/// The longest prefix of `s` of at most `n` bytes, cut at a character's boundary.
fn head_of(s: &str, n: usize) -> &str {
    let mut end = n.min(s.len());
    while !s.is_char_boundary(end) {
        end -= 1;
    }
    &s[..end]
}

/// The longest suffix of `s` of at most `n` bytes, cut at a character's boundary.
fn tail_of(s: &str, n: usize) -> &str {
    let mut start = s.len().saturating_sub(n);
    while !s.is_char_boundary(start) {
        start += 1;
    }
    &s[start..]
}

/// A result past the spill limit, as its tool message holds it: `{"spilled": {"reference",
/// "bytes", "head", "tail"}}` (FS-72). `reference` is the digest of the whole text.
pub fn spilled(text: &str, reference: &str, s: Spill) -> String {
    canon::to_string(&json!({"spilled": {
        "reference": reference,
        "bytes": text.len(),
        "head": head_of(text, s.head),
        "tail": tail_of(text, s.tail),
    }}))
}

/// What `drome_read` gives of an artifact past the spill limit (FS-728): the spilled form, from the
/// first and last bytes of its stored file, its own digest as the reference and its size. Text cut
/// inside a character at either end loses that character.
pub fn spilled_ends(head: &[u8], tail: &[u8], bytes: u64, reference: &str) -> String {
    let cut = match std::str::from_utf8(head) {
        Err(e) if e.error_len().is_none() => e.valid_up_to(),
        _ => head.len(),
    };
    let skip = tail.iter().take(3).take_while(|b| (**b & 0xC0) == 0x80).count();
    canon::to_string(&json!({"spilled": {
        "reference": reference,
        "bytes": bytes,
        "head": String::from_utf8_lossy(&head[..cut]),
        "tail": String::from_utf8_lossy(&tail[skip..]),
    }}))
}

/// Whether `text` is a spilled result, as `spilled` and `spilled_ends` write one.
pub fn is_spilled(text: &str) -> bool {
    serde_json::from_str::<Value>(text).ok().is_some_and(|v| {
        v.as_object().is_some_and(|o| o.len() == 1) && v["spilled"]["reference"].is_string() && v["spilled"]["bytes"].is_u64()
    })
}

/// The budget warning, naming the request's size (FS-78).
pub fn warning(n: u64, budget: u64) -> String {
    format!(
        "drome: budget warning: this request is {n} of {budget} tokens; earlier tool results will be removed first. \
         Save what you need with drome_remember."
    )
}

/// One round of the working history: a settled step response and its calls' results.
#[derive(Clone, Debug)]
pub struct Round {
    /// The response's call id.
    pub response: String,
    /// The response as an assistant message, with its tool calls.
    pub message: Value,
    /// Each tool call's result, by the tool call's id, as its tool message's content.
    pub results: Vec<(String, String)>,
}

/// Everything a step request is built from.
#[derive(Clone, Debug, Default)]
pub struct Parts {
    pub model: String,
    /// The attempt the request is for, in the chat completion's `user` field: outside the
    /// messages, so no model sees another attempt through it (FS-169, FS-172).
    pub user: String,
    pub fixed: Vec<Value>,
    /// The node's inputs, one message each (FS-65; 2.1). Only those from an earlier round are
    /// ever pruned (FS-241).
    pub inputs: Vec<Value>,
    /// The inputs from an earlier round, each by its place among `inputs` and its round: removed
    /// before any tool result, the lowest round first (FS-241).
    pub earlier: Vec<(usize, u64)>,
    /// What the attempt remembered, in order (FS-79).
    pub notes: Vec<String>,
    /// Messages before the rounds: what a new attempt reads first after an approval (FS-374).
    pub preamble: Vec<Value>,
    /// The summary standing in for the rounds before these, if any (FS-75).
    pub summary: Option<String>,
    pub rounds: Vec<Round>,
    /// What drome pushed of the attempt's conversations, each the `user` message it entered as and
    /// its place: after that many of `rounds` (9.1). It stays where it entered, as working history.
    pub pushes: Vec<(usize, Value)>,
    pub tools: Vec<Value>,
    /// The Model's cache step (6.3): what it adds is counted by every fit, though it is added
    /// only as the request is sent.
    pub step: &'static str,
    /// The node's `budget.maxTokens`, the most tokens one of its responses may hold: each step
    /// request carries it as `max_tokens`, counted in its size and held by its rebuild (FS-452).
    pub max_tokens: Option<u64>,
    /// The field `max_tokens` is sent under: the Model's `responseLimit`, `max_tokens` where it
    /// declares none (FS-945).
    pub limit_field: &'static str,
}

/// One thing of the working history pruning may remove: a push, by its place among `pushes`, or
/// a round's results, by the round's place.
#[derive(Clone, Copy, Debug, PartialEq)]
enum Item {
    Push(usize),
    Results(usize),
}

/// The fields a Model's `responseLimit` may name, the default first (SCHEMA.yaml, FS-945).
pub const RESPONSE_LIMITS: &[&str] = &["max_tokens", "max_completion_tokens"];

/// The field a Model's endpoint takes the response limit under: its `responseLimit`, else
/// `max_tokens` (FS-945). Admission has refused any other value.
pub fn response_limit(model_spec: &Value) -> &'static str {
    let named = model_spec["responseLimit"].as_str();
    RESPONSE_LIMITS.iter().copied().find(|f| Some(*f) == named).unwrap_or(RESPONSE_LIMITS[0])
}

impl Parts {
    /// What pruning may remove, in the order it removes them: the inputs from an earlier round,
    /// the lowest round first (FS-241), then the (call, result) pairs and the pushes, oldest first
    /// by their place: every one but the last round's, and the pushes after it, which the model
    /// has not yet seen (FS-70; FS-405).
    pub fn removable(&self) -> usize {
        self.earlier.len() + self.order().iter().map(|(_, n)| n).sum::<usize>()
    }

    /// The working history's removable things, oldest first, each with how many removals it takes:
    /// one per result of a round, one for a push.
    fn order(&self) -> Vec<(Item, usize)> {
        let last = self.rounds.len().saturating_sub(1);
        let mut out = Vec::new();
        for i in 0..self.rounds.len() {
            for (k, (at, _)) in self.pushes.iter().enumerate() {
                if *at == i {
                    out.push((Item::Push(k), 1));
                }
            }
            if i < last {
                out.push((Item::Results(i), self.rounds[i].results.len()));
            }
        }
        out
    }

    /// The inputs a request carries once `pruned` things are removed, and how many results go.
    fn cut(&self, pruned: usize) -> (Vec<Value>, usize) {
        let mut order = self.earlier.clone();
        order.sort_by_key(|(i, round)| (*round, *i));
        let dropped: Vec<usize> = order.iter().take(pruned).map(|(i, _)| *i).collect();
        let inputs = self.inputs.iter().enumerate().filter(|(i, _)| !dropped.contains(i)).map(|(_, m)| m.clone()).collect();
        (inputs, pruned.saturating_sub(self.earlier.len()))
    }

    /// The working history with the oldest `pruned` pairs and pushes removed, each call with its
    /// result (FS-70, FS-71; FS-405). A response left with neither content nor calls goes too.
    pub fn history(&self, pruned: usize) -> Vec<Value> {
        let mut out = Vec::new();
        if let Some(s) = &self.summary {
            out.push(json!({"role": "assistant", "content": format!("{SUMMARY_PREFIX} {s}")}));
        }
        // How many of each round's results go, the oldest first, and which pushes.
        let mut dropped = vec![0; self.rounds.len()];
        let mut gone = vec![false; self.pushes.len()];
        let mut left = pruned;
        for (item, n) in self.order() {
            if left == 0 {
                break;
            }
            match item {
                Item::Push(k) => {
                    gone[k] = true;
                    left -= 1;
                }
                Item::Results(i) => {
                    dropped[i] = left.min(n);
                    left -= dropped[i];
                }
            }
        }
        let pushes_at = |out: &mut Vec<Value>, i: usize| {
            for (k, (at, m)) in self.pushes.iter().enumerate() {
                if *at == i && !gone[k] {
                    out.push(m.clone());
                }
            }
        };
        for (i, r) in self.rounds.iter().enumerate() {
            pushes_at(&mut out, i);
            let kept = &r.results[dropped[i]..];
            let mut m = r.message.clone();
            let calls: Vec<Value> = m["tool_calls"]
                .as_array()
                .into_iter()
                .flatten()
                .filter(|tc| kept.iter().any(|(id, _)| tc["id"].as_str() == Some(id)))
                .cloned()
                .collect();
            if calls.is_empty() {
                if let Some(o) = m.as_object_mut() {
                    o.remove("tool_calls");
                }
                if m["content"].as_str().is_none_or(str::is_empty) {
                    continue;
                }
            } else {
                m["tool_calls"] = json!(calls);
            }
            out.push(m);
            for (id, text) in kept {
                out.push(json!({"role": "tool", "tool_call_id": id, "content": text}));
            }
        }
        pushes_at(&mut out, self.rounds.len());
        out
    }

    /// The request's body, as canonical JSON: the fixed parts, the inputs, what was remembered,
    /// the preamble, the history with `pruned` pairs removed, and the warning if one is given.
    pub fn body(&self, pruned: usize, warning: Option<&str>) -> Vec<u8> {
        let mut messages = self.fixed.clone();
        let (inputs, pruned) = self.cut(pruned);
        messages.extend(inputs);
        if !self.notes.is_empty() {
            messages.push(json!({"role": "user", "content": format!("{REMEMBERED}:\n{}", self.notes.join("\n"))}));
        }
        messages.extend(self.preamble.iter().cloned());
        messages.extend(self.history(pruned));
        if let Some(w) = warning {
            messages.push(json!({"role": "user", "content": w}));
        }
        let mut body = request(&self.model, messages);
        if !self.user.is_empty() {
            body["user"] = json!(self.user);
        }
        if !self.tools.is_empty() {
            body["tools"] = json!(self.tools);
        }
        if let Some(n) = self.max_tokens {
            let field = if self.limit_field.is_empty() { RESPONSE_LIMITS[0] } else { self.limit_field };
            body[field] = json!(n);
        }
        canon::to_vec(&body)
    }

    /// The body with the warning, its size stated in it: a fixpoint, since the number is part
    /// of what it counts.
    fn warned(&self, pruned: usize, budget: u64) -> (Vec<u8>, u64) {
        let mut n = self.sent(&self.body(pruned, None));
        for _ in 0..8 {
            let b = self.body(pruned, Some(&warning(n, budget)));
            let m = self.sent(&b);
            if m == n {
                return (b, m);
            }
            n = m;
        }
        let b = self.body(pruned, Some(&warning(n, budget)));
        let m = self.sent(&b);
        (b, m)
    }

    /// A body's tokens as it is sent, with what the cache step adds.
    pub fn sent(&self, body: &[u8]) -> u64 {
        sent_tokens(self.step, body)
    }

    /// The step request: the fewest oldest pairs pruned that bring it within `budget`, with the
    /// warning if `warn_over` is given and the request is past it (FS-66, FS-70, FS-78). None if
    /// no pruning brings it within the budget: a summary is then due.
    pub fn fit(&self, budget: u64, warn_over: Option<f64>) -> Option<Vec<u8>> {
        for pruned in 0..=self.removable() {
            let plain = self.body(pruned, None);
            if self.sent(&plain) > budget {
                continue;
            }
            if let Some(over) = warn_over {
                let (warned, n) = self.warned(pruned, budget);
                if n as f64 > over {
                    if n <= budget {
                        return Some(warned);
                    }
                    continue;
                }
            }
            return Some(plain);
        }
        None
    }

    /// The messages a summary would replace: the history before the last round, as pruning left
    /// it once nothing more can be removed.
    pub fn summarisable(&self) -> Vec<Value> {
        if self.rounds.len() < 2 && self.summary.is_none() {
            return vec![];
        }
        let kept = self.rounds.len().saturating_sub(1);
        // A push entered with the last round's request is after what a summary covers (9.1).
        let pushes = self.pushes.iter().filter(|(at, _)| *at < kept).cloned().collect();
        let before = Parts { rounds: self.rounds[..kept].to_vec(), pushes, ..self.clone() };
        let all = before.rounds.iter().map(|r| r.results.len()).sum::<usize>() + before.pushes.len();
        before.history(all)
    }
}

/// One step of a range a summary replaces, as text: its role, then its content, then each tool
/// call it makes, by name and arguments, and the call a tool result answers (FS-75).
fn step_text(m: &Value) -> String {
    let role = m["role"].as_str().unwrap_or("message");
    let mut out = match m["tool_call_id"].as_str() {
        Some(id) => format!("{role} ({id}):"),
        None => format!("{role}:"),
    };
    let content = match &m["content"] {
        Value::String(s) => s.clone(),
        Value::Array(parts) => parts.iter().filter_map(|p| p["text"].as_str()).collect::<Vec<_>>().join(""),
        Value::Null => String::new(),
        other => canon::to_string(other),
    };
    if !content.is_empty() {
        out.push(' ');
        out.push_str(&content);
    }
    for c in m["tool_calls"].as_array().into_iter().flatten() {
        let f = &c["function"];
        out.push_str(&format!(
            "\ncall {} ({}): {}",
            f["name"].as_str().unwrap_or(""),
            c["id"].as_str().unwrap_or(""),
            f["arguments"].as_str().map(str::to_string).unwrap_or_else(|| canon::to_string(&f["arguments"]))
        ));
    }
    out
}

/// A summary request: a `system` message holding the Model line `named` (FS-450), then text
/// beginning `drome: summarise`; then one `user` message holding the range as text, each step in
/// order as its role and content, the oldest of it left out until the request fits `budget` as it
/// is sent under the cache step `step` (FS-66, FS-75): a model whose chat template refuses a
/// request without a `user` message answers it (issue #281). Like every model request, it names
/// its attempt in `user`.
pub fn summary_body(model: &str, named: &str, user: &str, range: &[Value], budget: u64, step: &str) -> Vec<u8> {
    let head = json!({"role": "system", "content": format!(
        "{named}\n\n{SUMMARISE} the steps below in a few sentences, keeping every fact a later step may need."
    )});
    let mut from = 0;
    loop {
        let mut messages = vec![head.clone()];
        let steps: Vec<String> = range[from..].iter().map(step_text).collect();
        messages.push(json!({"role": "user", "content": steps.join("\n\n")}));
        let mut body = request(model, messages);
        body["user"] = json!(user);
        let body = canon::to_vec(&body);
        if sent_tokens(step, &body) <= budget || from >= range.len() {
            return body;
        }
        from += 1;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn round(n: usize, size: usize) -> Round {
        let id = format!("call-{n}");
        Round {
            response: format!("r{n}"),
            message: json!({"role": "assistant", "content": null, "tool_calls": [
                {"id": id, "type": "function", "function": {"name": "probe-reads", "arguments": "{}"}}]}),
            results: vec![(id, format!("R{n} {}", "x".repeat(size)))],
        }
    }

    fn parts(n: usize, size: usize) -> Parts {
        Parts {
            model: "tm".into(),
            fixed: fixed_messages("Instructions M-I.", &["Skill M-S.".into()], "Task M-T."),
            rounds: (1..=n).map(|i| round(i, size)).collect(),
            ..Parts::default()
        }
    }

    fn text(body: &[u8]) -> String {
        String::from_utf8(body.to_vec()).unwrap()
    }

    #[test]
    fn the_model_line_comes_first_and_the_agora_line_last() {
        let line = model_line("tm");
        assert_eq!(line, "drome: your drome alias is tm");
        let fixed = named(fixed_messages("I M-I.", &["S M-S.".into()], "T M-T."), &line);
        assert_eq!(fixed[0]["content"], json!(format!("{line}\n\nI M-I.\n\nS M-S.")));
        // Named twice, it is named once.
        assert_eq!(named(fixed.clone(), &line), fixed);
        let member = ending(fixed, &agora_line("c1", &["m1".into()]));
        assert_eq!(member[0]["content"], json!(format!("{line}\n\nI M-I.\n\nS M-S.\n\ndrome: in the agora c1 the other members are [m1]")));
        let tags = |t: &[&str]| t.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        assert_eq!(agora_line("c1", &[]), "drome: in the agora c1 the other members are not yet known");
        assert_eq!(agora_line("c1", &tags(&["a", "b"])), "drome: in the agora c1 the other members are [a] and [b]");
        assert_eq!(agora_line("c1", &tags(&["a", "b", "tm n3"])), "drome: in the agora c1 the other members are [a], [b] and [tm n3]");
        // A request with no system message gets one holding the line alone.
        let bare = named(fixed_messages("", &[], "T"), &line);
        assert_eq!(bare[0], json!({"role": "system", "content": line}));
        assert_eq!(bare[1]["role"], "user");
    }

    #[test]
    fn a_summary_request_names_its_model_before_summarise() {
        let body: Value = serde_json::from_slice(&summary_body("m", "drome: your drome alias is tm", "a1", &[], u64::MAX, "salt")).unwrap();
        let text = body["messages"][0]["content"].as_str().unwrap();
        assert!(text.starts_with("drome: your drome alias is tm\n\ndrome: summarise "), "{text}");
    }

    /// FS-75, issue #281: the range goes in as text inside one `user` message.
    #[test]
    fn a_summary_request_holds_one_user_message_with_the_range() {
        let r = round(1, 4);
        let range = vec![r.message.clone(), json!({"role": "tool", "tool_call_id": "call-1", "content": "R1 M-7"})];
        let body: Value = serde_json::from_slice(&summary_body("m", "n", "a1", &range, u64::MAX, "salt")).unwrap();
        let roles: Vec<&str> = body["messages"].as_array().unwrap().iter().map(|m| m["role"].as_str().unwrap()).collect();
        assert_eq!(roles, ["system", "user"]);
        let user = body["messages"][1]["content"].as_str().unwrap();
        assert!(user.contains("call probe-reads (call-1): {}") && user.contains("tool (call-1): R1 M-7"), "{user}");
    }

    #[test]
    fn tokens_are_bytes_over_three_rounded_up() {
        assert_eq!((tokens(0), tokens(1), tokens(3), tokens(4)), (0, 1, 1, 2));
    }

    #[test]
    fn the_fixed_parts_come_first_in_order() {
        let b = text(&parts(2, 10).body(0, None));
        let at = |s: &str| b.find(s).unwrap();
        assert!(at("M-I") < at("M-S") && at("M-S") < at("M-T") && at("M-T") < at("R1"));
    }

    #[test]
    fn inputs_come_after_the_task_and_before_the_history() {
        let mut p = parts(2, 10);
        p.inputs = vec![json!({"role": "user", "content": "drome: input from p1, d: M-1"})];
        let b = text(&p.body(0, None));
        let at = |s: &str| b.find(s).unwrap();
        assert!(at("M-T") < at("M-1") && at("M-1") < at("R1"));
        // Never pruned: every pruning keeps it.
        assert!(text(&p.body(p.removable(), None)).contains("M-1"));
    }

    #[test]
    fn earlier_rounds_go_first_the_lowest_round_first_before_any_result() {
        let mut p = parts(3, 1500);
        p.inputs = vec![
            json!({"role": "user", "content": format!("drome: input from p1: E-1 {}", "x".repeat(3000))}),
            json!({"role": "user", "content": format!("drome: input from r2: E-2 {}", "x".repeat(3000))}),
            json!({"role": "user", "content": "drome: input from s1: M-1"}),
        ];
        p.earlier = vec![(1, 2), (0, 1)];
        assert_eq!(p.removable(), 4);
        let one = text(&p.body(1, None));
        assert!(!one.contains("E-1") && one.contains("E-2") && one.contains("R1 "), "the lowest round goes first");
        let two = text(&p.body(2, None));
        assert!(!two.contains("E-2") && two.contains("M-1") && two.contains("R1 "), "every earlier round before any result");
        assert!(!text(&p.body(3, None)).contains("R1 "));
        // A budget that fits no earlier round but every result: both rounds go, no result does.
        let budget = tokens(p.body(2, None).len());
        let t = text(&p.fit(budget, None).unwrap());
        assert!(t.contains("R1 ") && t.contains("R2 ") && !t.contains("E-1") && !t.contains("E-2"));
    }

    #[test]
    fn pruning_removes_the_oldest_results_with_their_calls_and_never_the_last() {
        let p = parts(5, 3000);
        let b = p.fit(4000, None).unwrap();
        assert!(tokens(b.len()) <= 4000);
        let t = text(&b);
        assert!(!t.contains("R1 ") && t.contains("R5 "), "{}", &t[..200]);
        assert!(!t.contains("call-1\""), "a pruned result's call goes with it");
        // Whatever the budget, the last round stays: a budget below it cannot be met by pruning.
        assert!(p.fit(900, None).is_none());
        assert_eq!(p.removable(), 4);
    }

    /// A node's `maxTokens` is in every step body, as `max_tokens`, and counted by the fit; a
    /// summary request carries no limit, and a node that declares none sets none (FS-452, FS-453).
    #[test]
    fn a_step_request_carries_the_nodes_max_tokens_and_a_summary_none() {
        let mut p = parts(3, 600);
        let plain = p.body(0, None);
        assert!(!text(&plain).contains("max_tokens"));
        p.max_tokens = Some(4000);
        let body: Value = serde_json::from_slice(&p.body(0, None)).unwrap();
        assert_eq!(body["max_tokens"], json!(4000));
        assert!(p.sent(&p.body(0, None)) > p.sent(&plain));
        let fitted: Value = serde_json::from_slice(&p.fit(u64::MAX, None).unwrap()).unwrap();
        assert_eq!(fitted["max_tokens"], json!(4000));
        let summary: Value = serde_json::from_slice(&summary_body("m", "n", "a1", &[], u64::MAX, "salt")).unwrap();
        for k in ["max_tokens", "max_completion_tokens", "n_predict"] {
            assert!(summary.get(k).is_none(), "{k}");
        }
    }

    /// A Model that names `max_completion_tokens` has the limit sent under it, and under no other
    /// field (FS-945); one that names none, or anything else, under `max_tokens`.
    #[test]
    fn a_models_response_limit_names_the_field() {
        let mut p = parts(3, 600);
        p.max_tokens = Some(4000);
        p.limit_field = response_limit(&json!({"responseLimit": "max_completion_tokens"}));
        let body: Value = serde_json::from_slice(&p.body(0, None)).unwrap();
        assert_eq!(body["max_completion_tokens"], json!(4000));
        assert!(body.get("max_tokens").is_none());
        assert_eq!(response_limit(&json!({})), "max_tokens");
        assert_eq!(response_limit(&json!({"responseLimit": "n_predict"})), "max_tokens");
    }

    /// A request fitted right at its budget without what the cache step adds is over it once the
    /// step is applied: the fit counts the request as it is sent (issue #143).
    #[test]
    fn a_fitted_request_is_within_its_budget_as_it_is_sent() {
        for step in ["namespace", "salt", "credential", "none"] {
            let mut p = parts(5, 3000);
            p.step = step;
            // Exactly the unmarked size of the request with one result pruned.
            let budget = tokens(p.body(1, None).len());
            let b = p.fit(budget, None).unwrap();
            assert!(p.sent(&b) <= budget, "{step}: {} of {budget}", p.sent(&b));
            assert!(tokens(crate::cache::apply(step, "0123456789abcdef", &b).0.len()) <= budget, "{step}");
            if step != "credential" {
                assert_ne!(b, p.body(1, None), "{step}: the step's bytes must cost a result");
            }
            // The warning states the size as sent.
            let w = p.fit(budget, Some(0.0)).unwrap();
            assert!(text(&w).contains(&format!("this request is {} of {budget} tokens", p.sent(&w))), "{step}");
        }
    }

    /// FS-506: the task, the inputs, what was remembered, the preamble and the warning are sent
    /// as one user message, in their order; a user message after an assistant or tool message is
    /// sent as now.
    #[test]
    fn no_request_holds_two_user_messages_in_a_row() {
        let mut p = parts(1, 10);
        p.inputs = vec![json!({"role": "user", "content": "drome: input from p1, d: M-1"})];
        p.notes = vec!["M-R".into()];
        p.preamble = vec![json!({"role": "user", "content": "drome: the attempt before this one M-D"})];
        p.pushes = vec![(1, json!({"role": "user", "content": "drome: agora: P1"})), (1, json!({"role": "user", "content": "drome: agora: P2"}))];
        let body: Value = serde_json::from_slice(&p.body(0, Some("drome: budget warning: W"))).unwrap();
        let messages = body["messages"].as_array().unwrap();
        let roles: Vec<&str> = messages.iter().map(|m| m["role"].as_str().unwrap()).collect();
        assert_eq!(roles, ["system", "user", "assistant", "tool", "user"]);
        assert_eq!(messages[1]["content"], json!("Task M-T.\n\ndrome: input from p1, d: M-1\n\ndrome: remembered:\nM-R\n\ndrome: the attempt before this one M-D"));
        assert_eq!(messages[4]["content"], json!("drome: agora: P1\n\ndrome: agora: P2\n\ndrome: budget warning: W"));
        // Pruning still works on the parts: the input goes, and the rest stay joined.
        p.earlier = vec![(0, 0)];
        let pruned = text(&p.body(1, None));
        assert!(!pruned.contains("M-1") && pruned.contains("Task M-T.\\n\\ndrome: remembered:\\nM-R"), "{pruned}");
        // A message whose content is not text is never joined.
        let odd = joined(vec![json!({"role": "user", "content": "a"}), json!({"role": "user", "content": [{"type": "text", "text": "b"}]})]);
        assert_eq!(odd.len(), 2);
    }

    #[test]
    fn a_summary_request_is_within_its_budget_as_it_is_sent() {
        let range: Vec<Value> = (0..6).map(|i| json!({"role": "user", "content": format!("S{i} {}", "x".repeat(900))})).collect();
        let at = tokens(summary_body("m", "n", "a1", &range[1..], u64::MAX, "credential").len());
        for step in ["namespace", "salt", "none"] {
            let b = summary_body("m", "n", "a1", &range, at, step);
            assert!(sent_tokens(step, &b) <= at, "{step}");
        }
    }

    /// A push stays where it entered, among the rounds, and is pruned as a tool result is, by its
    /// place, oldest first; the newest, which the model has not yet seen, never is (FS-405).
    #[test]
    fn a_push_is_pruned_as_a_result_by_its_place() {
        let mut p = parts(3, 10);
        let push = |m: &str| json!({"role": "user", "content": format!("drome: agora: {m}")});
        p.pushes = vec![(1, push("P1")), (2, push("P2")), (3, push("P3"))];
        let t = text(&p.body(0, None));
        let at = |t: &str, s: &str| t.find(s).unwrap();
        assert!(at(&t, "R1 ") < at(&t, "P1") && at(&t, "P1") < at(&t, "R2 ") && at(&t, "P2") < at(&t, "R3 ") && at(&t, "R3 ") < at(&t, "P3"));
        // R1, P1, R2, P2 may go, in that order; R3 and P3 stay.
        assert_eq!(p.removable(), 4);
        let gone = |n: usize| {
            let t = text(&p.body(n, None));
            ["R1 ", "P1", "R2 ", "P2", "R3 ", "P3"].iter().filter(|m| !t.contains(*m)).map(|m| m.trim().to_string()).collect::<Vec<_>>()
        };
        assert_eq!(gone(1), vec!["R1"]);
        assert_eq!(gone(2), vec!["R1", "P1"]);
        assert_eq!(gone(3), vec!["R1", "P1", "R2"]);
        assert_eq!(gone(4), vec!["R1", "P1", "R2", "P2"]);
        // A summary's range is the history before the last round's request, pruned: no push
        // entered with that request or after it is in it.
        let range = canon::to_string(&json!(p.summarisable()));
        assert!(!range.contains("P2") && !range.contains("P3"), "{range}");
    }

    #[test]
    fn every_call_in_a_pruned_history_has_its_result() {
        let p = parts(6, 500);
        for pruned in 0..=p.removable() {
            let h = p.history(pruned);
            let calls: Vec<&str> = h.iter().flat_map(|m| m["tool_calls"].as_array().into_iter().flatten()).filter_map(|t| t["id"].as_str()).collect();
            let results: Vec<&str> = h.iter().filter(|m| m["role"] == "tool").filter_map(|m| m["tool_call_id"].as_str()).collect();
            assert_eq!(calls, results);
        }
    }

    #[test]
    fn the_warning_comes_once_the_request_is_past_the_fraction_and_counts_itself() {
        let p = parts(3, 1500);
        let size = tokens(p.body(0, None).len());
        let b = p.fit(10_000, Some(size as f64 - 10.0)).unwrap();
        let n = tokens(b.len());
        assert!(text(&b).contains(&format!("this request is {n} of 10000 tokens")));
        let b = p.fit(10_000, Some(size as f64 + 1000.0)).unwrap();
        assert!(!text(&b).contains("budget warning"));
    }

    #[test]
    fn a_large_result_spills_to_its_head_its_tail_and_a_reference() {
        let s = spilled(&"é".repeat(10), "d", Spill { limit: 4, head: 3, tail: 3 });
        let v: Value = serde_json::from_str(&s).unwrap();
        assert_eq!(v["spilled"]["head"], "é");
        assert_eq!(v["spilled"]["tail"], "é");
        assert_eq!(v["spilled"]["bytes"], 20);
    }

    /// FS-728: a read's spilled form is made from the two ends of the file, names the artifact
    /// itself, and loses a character cut at either end.
    #[test]
    fn a_reads_spilled_form_is_made_from_the_ends_of_its_file() {
        let text = "é".repeat(10);
        let b = text.as_bytes();
        let s = spilled_ends(&b[..3], &b[b.len() - 3..], 20, "d");
        assert_eq!(s, spilled(&text, "d", Spill { limit: 4, head: 3, tail: 3 }));
        assert!(is_spilled(&s));
        let v: Value = serde_json::from_str(&spilled_ends(b"abc", b"xyz", 1 << 30, "d")).unwrap();
        assert_eq!(v, json!({"spilled": {"reference": "d", "bytes": 1u64 << 30, "head": "abc", "tail": "xyz"}}));
        assert!(!is_spilled("plain text"));
        assert!(!is_spilled(r#"{"spilled": {"reference": "d", "bytes": 3}, "more": 1}"#));
        assert!(!is_spilled(r#"{"spilled": true}"#));
    }

    #[test]
    fn a_budget_is_the_declared_one_the_policy_default_or_the_window() {
        let m = json!({"contextWindow": 32768});
        assert_eq!(budget(&json!({"context": {"budget": 8000}}), &json!({}), &m), 8000);
        assert_eq!(budget(&json!({"context": {"budget": "auto"}}), &json!({"context": {"defaultBudget": 8000}}), &m), 8000);
        assert_eq!(budget(&json!({}), &json!({}), &m), 32768);
        assert_eq!(budget(&json!({"context": {"budget": 99999}}), &json!({}), &m), 32768);
    }
}
