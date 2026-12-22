// SPDX-License-Identifier: Apache-2.0

//! A Model's context window from its server (area 1.12, OQ-61; ARCHITECTURE.md, "drome's API, from
//! area 1.12"): read once, when a new version is applied, and recorded with where it came from.
//!
//! - **The read** (FS-610, FS-611): `GET <endpoint>/models` with no credential and a timeout of
//!   10 s, the window the first positive integer of `meta.n_ctx`, `max_model_len` and
//!   `context_length` of the entry whose `id` is the Model's `model`, else of the only entry; on
//!   `claude-code:`, one `claude` run under no job, the window its result's
//!   `modelUsage.<model>.contextWindow`. A version with no endpoint is not read (FS-617), nor is a
//!   `claude-code:` version that declares its window: it is kept, with the warning
//!   `window-not-checked` (FS-616, as specs-1.12-v3 has it; the owner's decision, 2026-11-10).
//! - **What is decided** (FS-612 to FS-616): `decide` keeps the declared window, takes the served
//!   one or the default, warns, or refuses, with no I/O, so that it is tested on its own.
//! - **What is recorded**: the version's spec gains `window`, `{"tokens", "source"}`. A version
//!   recorded before this area has none, and is `declared` from its `contextWindow` (`of`).
use std::sync::Arc;
use std::time::Duration;

use serde_json::{Value, json};

use crate::Drome;

/// The window of a Model whose server names none (FS-612).
pub const DEFAULT: u64 = 8192;
/// How long the model list has to answer.
pub const READ_TIMEOUT: Duration = Duration::from_secs(10);
/// The one message of the run that reads Claude Code's window (FS-611).
pub const PROMPT: &str = "Reply with the word ok.";
/// The fields a model list names a window in, in the order they are read (FS-610).
const FIELDS: [&str; 3] = ["meta.n_ctx", "max_model_len", "context_length"];

pub const NOT_READ: &str = "window-not-read";
pub const EXCEEDS: &str = "window-exceeds-served";
pub const BELOW: &str = "window-below-served";
pub const NOT_CHECKED: &str = "window-not-checked";
/// The reason a declared window on Claude Code's wire is not checked (FS-616, specs-1.12-v3).
pub const CLAUDE_NOT_ASKED: &str = "Claude Code is not asked for a declared window";

/// A version's window, `{"tokens", "source"}`: the one recorded, or, for a version recorded before
/// area 1.12, its declared `contextWindow`.
pub fn of(spec: &Value) -> Value {
    if spec["window"]["tokens"].is_u64() {
        return spec["window"].clone();
    }
    match spec["contextWindow"].as_u64() {
        Some(w) => json!({"tokens": w, "source": "declared"}),
        None => Value::Null,
    }
}

/// The tokens of a version's window, which every reader of a Model's window uses (FS-619).
pub fn tokens(spec: &Value) -> Option<u64> {
    of(spec)["tokens"].as_u64()
}

/// What a read of a version's server found.
#[derive(Clone, Debug, PartialEq)]
pub enum Read {
    /// The server named this window.
    Served(u64),
    /// It answered, and named none.
    Unnamed,
    /// It could not be read: the reason, naming the endpoint and the failure.
    Failed(String),
}

/// What applying a version records, warns of, or refuses.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Decided {
    /// `{"tokens", "source"}`, when the version is recorded.
    pub window: Value,
    pub warnings: Vec<Value>,
    /// `{"url" | "claude", "costUsd"}`, when a read was made.
    pub read: Option<Value>,
    /// The refusal's reason and its details, when the version is refused.
    pub refusal: Option<(String, Value)>,
}

impl Decided {
    /// The fields the apply's answer gains (ARCHITECTURE.md, "The answer to `apply`").
    pub fn answer(&self) -> Value {
        let mut v = json!({});
        if let Some((_, detail)) = &self.refusal {
            v["refusal"] = detail.clone();
        } else {
            v["window"] = self.window.clone();
            v["warnings"] = json!(self.warnings);
        }
        if let Some(r) = &self.read {
            v["windowRead"] = r.clone();
        }
        v
    }

    /// The spec recorded: the declared one with its `window`.
    pub fn recorded(&self, spec: &Value) -> Value {
        let mut s = spec.clone();
        if let Some(o) = s.as_object_mut() {
            o.insert("window".into(), self.window.clone());
        }
        s
    }
}

/// FS-612 to FS-617: the window of a version that declares `declared`, its server's read being
/// `read` (None for a version that is not read), from `endpoint`.
pub fn decide(declared: Option<u64>, read: Option<&Read>, endpoint: &str) -> Decided {
    let window = |tokens: u64, source: &str| json!({"tokens": tokens, "source": source});
    let mut out = Decided::default();
    match (declared, read) {
        (Some(w), None) => {
            out.window = window(w, "declared");
            // On Claude Code's wire a declared window is kept unread, and said so (FS-616).
            if endpoint == crate::claude_code::SCHEME {
                out.warnings.push(json!({"code": NOT_CHECKED, "reason": CLAUDE_NOT_ASKED}));
            }
        }
        (None, None) => out.window = window(DEFAULT, "default"),
        (None, Some(Read::Served(s))) => out.window = window(*s, "served"),
        (None, Some(Read::Unnamed)) => out.window = window(DEFAULT, "default"),
        (None, Some(Read::Failed(why))) => {
            out.refusal = Some((
                format!(
                    "{NOT_READ}: drome could not read the context window of {endpoint}: {why}. Start the server and apply again, \
                     or declare contextWindow"
                ),
                json!({"code": NOT_READ, "endpoint": endpoint, "reason": why}),
            ));
        }
        (Some(w), Some(Read::Served(s))) if w > *s => {
            out.refusal = Some((
                format!("{EXCEEDS}: the declared contextWindow {w} is larger than the window of {s} tokens {endpoint} serves"),
                json!({"code": EXCEEDS, "declared": w, "served": s}),
            ));
        }
        (Some(w), Some(Read::Served(s))) => {
            out.window = window(w, "declared");
            if w < *s {
                out.warnings.push(json!({"code": BELOW, "declared": w, "served": s}));
            }
        }
        (Some(w), Some(Read::Unnamed)) => {
            out.window = window(w, "declared");
            out.warnings.push(json!({"code": NOT_CHECKED, "reason": format!("{endpoint} names no window")}));
        }
        (Some(w), Some(Read::Failed(why))) => {
            out.window = window(w, "declared");
            out.warnings.push(json!({"code": NOT_CHECKED, "reason": why}));
        }
    }
    out
}

/// The window a model list names for `model` (FS-610): the entry whose `id` it is, else the only
/// entry; its first positive integer of `FIELDS`. None when the list names none.
pub fn listed(body: &Value, model: &str) -> Option<u64> {
    let data = body["data"].as_array()?;
    let entry = data.iter().find(|e| e["id"].as_str() == Some(model)).or_else(|| if data.len() == 1 { data.first() } else { None })?;
    FIELDS.iter().find_map(|f| {
        let v = f.split('.').fold(entry, |v, k| &v[k]);
        v.as_u64().filter(|n| *n > 0)
    })
}

/// The window `modelUsage` names for `model` (FS-611): its key that is the model, or its one key.
pub fn reported(usage: &Value, model: &str) -> Option<u64> {
    let o = usage.as_object()?;
    let entry = o.get(model).or_else(|| if o.len() == 1 { o.values().next() } else { None })?;
    entry["contextWindow"].as_u64().filter(|n| *n > 0)
}

/// Whether a version of a Model with this spec is read when applied.
pub fn is_read(spec: &Value) -> bool {
    match spec["endpoint"].as_str() {
        None | Some("") => false,
        Some(crate::claude_code::SCHEME) => spec["contextWindow"].as_u64().is_none(),
        Some(_) => true,
    }
}

/// Reads the window of the Model `name` version `version`, declared `spec`, from its server, and
/// decides what is recorded (FS-610 to FS-617).
pub async fn read(d: &Arc<Drome>, name: &str, version: Option<u64>, spec: &Value) -> Decided {
    let declared = spec["contextWindow"].as_u64();
    let endpoint = spec["endpoint"].as_str().unwrap_or_default().to_string();
    if !is_read(spec) {
        return decide(declared, None, &endpoint);
    }
    let model = spec["model"].as_str().unwrap_or_default();
    let (got, made) = if endpoint == crate::claude_code::SCHEME {
        claude(d, name, version, spec, model).await
    } else {
        listing(d, &endpoint, model).await
    };
    let mut out = decide(declared, Some(&got), &endpoint);
    out.read = Some(made);
    out
}

/// `GET <endpoint>/models`, from drome's host, with no credential (FS-610).
async fn listing(d: &Arc<Drome>, endpoint: &str, model: &str) -> (Read, Value) {
    let target = format!("{}/models", endpoint.trim_end_matches('/'));
    let made = json!({"url": target, "costUsd": 0});
    let request = d
        .http
        .get(&target)
        .header(reqwest::header::ACCEPT, "application/json")
        .header(crate::api::ANTHROPIC_VERSION.0, crate::api::ANTHROPIC_VERSION.1)
        .timeout(READ_TIMEOUT);
    let failed = |why: String| (Read::Failed(format!("{target}: {why}")), made.clone());
    let response = match request.send().await {
        Ok(r) => r,
        Err(e) => return failed(chain(&e)),
    };
    let status = response.status();
    let bytes = match response.bytes().await {
        Ok(b) => b,
        Err(e) => return failed(chain(&e)),
    };
    if status.as_u16() != 200 {
        return failed(format!("it answered with status {}", status.as_u16()));
    }
    let Ok(body) = serde_json::from_slice::<Value>(&bytes) else {
        return failed("it answered a body that is not JSON".into());
    };
    match listed(&body, model) {
        Some(w) => (Read::Served(w), made),
        None => (Read::Unnamed, made),
    }
}

/// A reqwest error with what lies beneath it, which says why a connection failed.
fn chain(e: &reqwest::Error) -> String {
    let mut out = e.to_string();
    let mut source = std::error::Error::source(e);
    while let Some(s) = source {
        out.push_str(&format!(": {s}"));
        source = s.source();
    }
    out
}

/// One `claude` run, as area 1.11 runs a request, under no job (FS-611): its result's
/// `modelUsage` names the window. Its upstream and connection records go to drome's own log.
async fn claude(d: &Arc<Drome>, name: &str, version: Option<u64>, spec: &Value, model: &str) -> (Read, Value) {
    let call = format!("window-{name}-{}", version.map(|v| v.to_string()).unwrap_or_else(|| "next".into()));
    let mut made = json!({"claude": call, "costUsd": 0});
    let request = json!({"model": model, "messages": [{"role": "user", "content": PROMPT}]});
    let wait = crate::gateway::timeout_of(spec);
    let run = match crate::claude_code::prepare(d, "", &call, spec, &serde_json::to_vec(&request).unwrap_or_default(), None, crate::labels::Labels::public(), wait).await {
        Ok(run) => run,
        Err(e) => return (Read::Failed(format!("claude-code: {e}")), made),
    };
    let mut sink = match std::fs::OpenOptions::new().write(true).open("/dev/null") {
        Ok(f) => f,
        Err(e) => return (Read::Failed(format!("claude-code: {e}")), made),
    };
    let (mut wire, mut stream) = (Vec::new(), crate::gateway::Stream::default());
    let got = crate::claude_code::exchange(run, model, wait, std::future::pending::<()>(), &mut sink, &mut wire, &mut stream).await;
    let out = match got {
        Ok(x) => x,
        Err(e) => return (Read::Failed(format!("claude-code: {e}")), made),
    };
    if let Some(cost) = out.claude_cost {
        made["costUsd"] = json!(cost);
    }
    d.log(format!("{call}: claude ran to read the window of {name}, costing {}", made["costUsd"]));
    let result = match (&out.result, &stream.error) {
        (Some(r), _) if r["is_error"].as_bool() != Some(true) => r,
        (_, Some(e)) => return (Read::Failed(format!("claude-code: claude ended in an error: {e}")), made),
        _ => return (Read::Failed("claude-code: claude gave no result".into()), made),
    };
    match reported(&result["modelUsage"], model) {
        Some(w) => (Read::Served(w), made),
        None => (Read::Unnamed, made),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_list_names_the_window_of_its_entry_or_its_only_one() {
        let one = json!({"data": [{"id": "tm", "meta": {"n_ctx": 16384}}]});
        assert_eq!(listed(&one, "tm"), Some(16384));
        let other = json!({"data": [{"id": "other", "max_model_len": 24576}]});
        assert_eq!(listed(&other, "tm"), Some(24576));
        let two = json!({"data": [{"id": "tm", "context_length": 40960}, {"id": "tm-big", "context_length": 9}]});
        assert_eq!(listed(&two, "tm"), Some(40960));
        assert_eq!(listed(&two, "tm-small"), None);
        assert_eq!(listed(&json!({"data": [{"id": "tm"}]}), "tm"), None);
        assert_eq!(listed(&json!({"data": [{"id": "tm", "meta": {"n_ctx": 0}, "max_model_len": 4096}]}), "tm"), Some(4096));
        assert_eq!(listed(&json!({"nothing": 1}), "tm"), None);
    }

    #[test]
    fn claude_names_the_window_of_its_model_or_its_one_key() {
        assert_eq!(reported(&json!({"haiku": {"contextWindow": 1000000}}), "haiku"), Some(1000000));
        assert_eq!(reported(&json!({"claude-haiku-4-5": {"contextWindow": 200000}}), "haiku"), Some(200000));
        assert_eq!(reported(&json!({"a": {"contextWindow": 1}, "b": {"contextWindow": 2}}), "haiku"), None);
        assert_eq!(reported(&Value::Null, "haiku"), None);
    }

    #[test]
    fn what_is_recorded_warned_or_refused() {
        let e = "http://127.0.0.1:9/v1";
        assert_eq!(decide(None, Some(&Read::Served(16384)), e).window, json!({"tokens": 16384, "source": "served"}));
        assert_eq!(decide(None, Some(&Read::Unnamed), e).window, json!({"tokens": DEFAULT, "source": "default"}));
        let refused = decide(None, Some(&Read::Failed("connection refused".into())), e);
        assert!(refused.refusal.as_ref().unwrap().0.starts_with(NOT_READ));
        let over = decide(Some(32768), Some(&Read::Served(16384)), e);
        assert_eq!(over.refusal.unwrap().1, json!({"code": EXCEEDS, "declared": 32768, "served": 16384}));
        let below = decide(Some(8192), Some(&Read::Served(16384)), e);
        assert_eq!((below.window, below.warnings), (json!({"tokens": 8192, "source": "declared"}), vec![json!({"code": BELOW, "declared": 8192, "served": 16384})]));
        assert!(decide(Some(16384), Some(&Read::Served(16384)), e).warnings.is_empty());
        let down = decide(Some(32768), Some(&Read::Failed("connection refused".into())), e);
        assert_eq!(down.warnings[0]["code"], NOT_CHECKED);
        let none = decide(Some(4096), None, "");
        assert_eq!((none.window, none.warnings.len()), (json!({"tokens": 4096, "source": "declared"}), 0));
        let claude = decide(Some(200000), None, crate::claude_code::SCHEME);
        assert_eq!(claude.window, json!({"tokens": 200000, "source": "declared"}));
        assert_eq!(claude.warnings, vec![json!({"code": NOT_CHECKED, "reason": CLAUDE_NOT_ASKED})]);
    }

    #[test]
    fn a_version_before_the_area_is_declared_and_a_declared_claude_is_not_read() {
        assert_eq!(of(&json!({"contextWindow": 200000})), json!({"tokens": 200000, "source": "declared"}));
        assert_eq!(tokens(&json!({"contextWindow": 1, "window": {"tokens": 7, "source": "served"}})), Some(7));
        assert!(!is_read(&json!({"weights": "x", "contextWindow": 1})));
        assert!(!is_read(&json!({"endpoint": "claude-code:", "contextWindow": 1})));
        assert!(is_read(&json!({"endpoint": "claude-code:"})));
        assert!(is_read(&json!({"endpoint": "http://h/v1", "contextWindow": 1})));
    }
}
