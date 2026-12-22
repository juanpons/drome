// SPDX-License-Identifier: Apache-2.0

//! The proxy's client for MCP's Streamable HTTP transport (ARCHITECTURE.md, "Tools: `mcp://` is
//! Streamable HTTP"; "MCP's revision, on both sides (area 10.1)"): `mcp://host:port/path` is
//! `http://host:port/path`.
//!
//! - **Modern**, MCP's revision 2026-07-28: every request is a `POST` whose `_meta` carries its
//!   protocol version, the client's capabilities and its name, with the headers
//!   `MCP-Protocol-Version`, `Mcp-Method` and, for `tools/call`, `resources/read`, `tasks/get`
//!   and `tasks/cancel`, `Mcp-Name`, taken from the request's own body where these headers are
//!   made, in base64 where a header cannot hold it as it is (FS-955, FS-956); no `initialize`
//!   opens a session and no `Mcp-Session-Id` is sent (FS-763).
//! - **Legacy**, 2025-06-18: a server that answers the first modern request with a 4xx whose
//!   body is none of the modern revision's errors `-32020`, `-32021` and `-32022` is opened with
//!   `initialize`, once, and called in that session; its era is kept in memory until drome next
//!   starts (FS-764). A result with no `resultType` is `complete`, so a server that answers a
//!   modern request with a plain result is called as modern.
//! - `-32022` whose `supported` does not hold 2026-07-28 names a modern server drome cannot
//!   speak to: no fallback, and the failure carries the class `policy` (FS-765).
//!
//! The idempotency key, when the tool takes one, travels in the request's `_meta` as
//! `drome/idempotencyKey` (FS-11). A credential travels as `Authorization: Bearer <value>` on the
//! requests to the endpoint of the tool that names it, and nowhere else, and never in the call's
//! detail, which records messages, not headers (FS-57, FS-58, FS-59).
//!
//! A server that sends no byte for the Tool's `timeoutSeconds`, answers 429, or drops the
//! connection after it was made gives a structural fact (FS-92); one that cannot be reached at
//! all gives none, and the call's result is an error.
use std::collections::HashMap;
use std::sync::{LazyLock, Mutex};
use std::time::Duration;

use base64::Engine;
use serde_json::{Value, json};

/// Why a call returned nothing: its structural fact, if it has one, and what happened.
#[derive(Debug)]
pub struct Failure {
    /// `timed out`, `was rate-limited` or `dropped the connection`.
    pub fact: Option<&'static str>,
    pub message: String,
    /// How the attempt that made the call ends, where the failure says so itself: its class
    /// and its reason, which begins with its code (FS-765, FS-773 to FS-778, FS-783, FS-789).
    pub ends: Option<(&'static str, String)>,
    /// The call never reached its tool: an act it would have made did not happen.
    pub unsent: bool,
}

impl Failure {
    pub fn plain(message: String) -> Failure {
        Failure { fact: None, message, ends: None, unsent: false }
    }

    pub fn fact(fact: &'static str, message: String) -> Failure {
        Failure { fact: Some(fact), message, ends: None, unsent: false }
    }

    /// A failure that ends the attempt with `class`, its reason `reason`.
    pub fn ends(class: &'static str, reason: String) -> Failure {
        Failure { fact: None, message: reason.clone(), ends: Some((class, reason)), unsent: false }
    }

    pub fn policy(message: String) -> Failure {
        Failure { unsent: true, ..Failure::ends("policy", message) }
    }

    pub fn unsent(mut self) -> Failure {
        self.unsent = true;
        self
    }
}

/// The legacy revision drome keeps: the one it spoke before area 10.1.
pub const PROTOCOL: &str = "2025-06-18";
/// The modern revision.
pub const MODERN: &str = "2026-07-28";
pub const META_VERSION: &str = "io.modelcontextprotocol/protocolVersion";
pub const META_CAPABILITIES: &str = "io.modelcontextprotocol/clientCapabilities";
pub const META_CLIENT: &str = "io.modelcontextprotocol/clientInfo";
pub const META_SERVER: &str = "io.modelcontextprotocol/serverInfo";
/// The one extension drome's tool client declares (area 10.2).
pub const TASKS: &str = "io.modelcontextprotocol/tasks";
pub const KEY: &str = "drome/idempotencyKey";
/// The reason of an attempt whose Tool's server takes no revision drome speaks.
pub const REVISION_UNSUPPORTED: &str = "tool-revision-unsupported";
/// The modern revision's own JSON-RPC errors: a 4xx carrying one names a modern server.
pub const MODERN_ERRORS: [i64; 3] = [-32020, -32021, -32022];
pub const UNSUPPORTED_VERSION: i64 = -32022;

/// What a header holds in place of a value it cannot hold as it is (FS-956): the value's UTF-8
/// bytes in base64, between these two.
const ENCODED: (&str, &str) = ("=?base64?", "?=");

/// The field of its params that a modern request's `Mcp-Name` holds, where it carries one
/// (FS-955).
fn named_by(method: &str) -> Option<&'static str> {
    match method {
        "tools/call" => Some("name"),
        "resources/read" => Some("uri"),
        "tasks/get" | "tasks/cancel" => Some("taskId"),
        _ => None,
    }
}

/// `value` as a header holds it (FS-956).
fn header_value(value: &str) -> String {
    let printable = value.bytes().all(|b| (b' '..=b'~').contains(&b));
    let encoded = value.strip_prefix(ENCODED.0).is_some_and(|rest| rest.ends_with(ENCODED.1));
    if printable && !encoded && value.trim_matches(' ') == value {
        return value.to_string();
    }
    format!("{}{}{}", ENCODED.0, base64::engine::general_purpose::STANDARD.encode(value), ENCODED.1)
}

/// The headers of the modern request `method` in `version`, whose body's params are `params`:
/// the one place they are made, so `Mcp-Name` is always what the body names (FS-763, FS-955).
fn modern_headers(method: &str, params: &Value, version: &str) -> Vec<(&'static str, String)> {
    let mut headers = vec![("MCP-Protocol-Version", version.to_string()), ("Mcp-Method", method.to_string())];
    if let Some(name) = named_by(method).and_then(|field| params[field].as_str()) {
        headers.push(("Mcp-Name", header_value(name)));
    }
    headers
}

/// What drome's tool client declares: no `elicitation`, `sampling` or `roots`, and the tasks
/// extension (FS-771, FS-778).
pub fn client_capabilities() -> Value {
    json!({"extensions": {TASKS: {}}})
}

/// `params` with the modern revision's three `_meta` keys beside whatever it already carries.
pub fn modern_params(params: Value, capabilities: &Value) -> Value {
    modern_params_at(params, capabilities, MODERN)
}

/// `modern_params`, naming `version` as the request's: what `drome tool check` sends to see a
/// version a server does not speak refused (TOOLS.md, T-3).
pub fn modern_params_at(mut params: Value, capabilities: &Value, version: &str) -> Value {
    if !params.is_object() {
        params = json!({});
    }
    if !params["_meta"].is_object() {
        params["_meta"] = json!({});
    }
    params["_meta"][META_VERSION] = json!(version);
    params["_meta"][META_CAPABILITIES] = capabilities.clone();
    params["_meta"][META_CLIENT] = json!({"name": "drome", "version": env!("CARGO_PKG_VERSION")});
    params
}

/// The failure of a server that answered `-32022` without 2026-07-28 among the versions it
/// takes, if `answer` is that (FS-765): `what` names the endpoint, or the started Tool.
pub fn unsupported(answer: &Value, what: &str) -> Option<Failure> {
    let e = answer.get("error")?;
    if e["code"].as_i64() != Some(UNSUPPORTED_VERSION) {
        return None;
    }
    let supported: Vec<&str> = e["data"]["supported"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
    if supported.contains(&MODERN) {
        return None;
    }
    Some(Failure::policy(format!(
        "{REVISION_UNSUPPORTED}: {what} takes MCP's versions {}, and drome speaks {MODERN} and {PROTOCOL}",
        if supported.is_empty() { "it does not name".to_string() } else { supported.join(", ") }
    )))
}

/// What one invocation sent and received.
pub struct Exchange {
    /// The call's output, as drome stores it.
    pub output: Vec<u8>,
    /// Every message sent and received, for the call's execution detail.
    pub lines: Vec<Value>,
    pub is_error: bool,
}

pub fn http_url(endpoint: &str) -> Result<String, String> {
    endpoint
        .strip_prefix("mcp://")
        .map(|rest| format!("http://{rest}"))
        .ok_or_else(|| format!("{endpoint} is not an mcp:// endpoint"))
}

/// The JSON-RPC answer to request `id` in a response body: JSON, or server-sent events.
pub fn answer(content_type: &str, body: &[u8], id: u64) -> Result<Value, String> {
    if content_type.starts_with("text/event-stream") {
        let text = String::from_utf8_lossy(body);
        for event in text.replace("\r\n", "\n").split("\n\n") {
            let data: Vec<&str> = event.lines().filter_map(|l| l.strip_prefix("data:")).map(str::trim_start).collect();
            if let Ok(v) = serde_json::from_str::<Value>(&data.join("\n")) {
                if v["id"] == id {
                    return Ok(v);
                }
            }
        }
        return Err(format!("the event stream held no answer to request {id}"));
    }
    let v: Value = serde_json::from_slice(body).map_err(|e| format!("the answer is not JSON: {e}"))?;
    match v {
        Value::Array(items) => items.into_iter().find(|m| m["id"] == id).ok_or_else(|| format!("no answer to request {id}")),
        v => Ok(v),
    }
}

/// The era of an endpoint, found by its first request and kept until drome next starts (FS-764).
#[derive(Clone, Debug, PartialEq)]
enum Era {
    Modern,
    /// Its session, once `initialize` opened one.
    Legacy(Option<String>),
}

static ERAS: LazyLock<Mutex<HashMap<String, Era>>> = LazyLock::new(|| Mutex::new(HashMap::new()));

fn era_of(url: &str) -> Option<Era> {
    ERAS.lock().unwrap().get(url).cloned()
}

fn set_era(url: &str, era: Era) {
    ERAS.lock().unwrap().insert(url.to_string(), era);
}

/// One HTTP answer: its status, and its body's JSON-RPC answer to the request, if it holds one.
struct Raw {
    status: u16,
    answer: Result<Value, String>,
}

/// drome's tool client pointed at one endpoint, for the requests of one call.
pub struct Http {
    http: reqwest::Client,
    pub endpoint: String,
    url: String,
    credential: Option<String>,
    wait: Duration,
    /// Every message sent and received, for the call's execution detail.
    pub lines: Vec<Value>,
    next: u64,
    /// Only the legacy revision is spoken: drome's own ssh server (area 1.14).
    legacy_only: bool,
    capabilities: Value,
}

impl Http {
    pub fn new(http: &reqwest::Client, endpoint: &str, credential: Option<&str>, wait: Duration) -> Result<Http, Failure> {
        let url = http_url(endpoint).map_err(Failure::plain)?;
        Ok(Http { http: http.clone(), endpoint: endpoint.to_string(), url, credential: credential.map(str::to_string), wait, lines: Vec::new(), next: 0, legacy_only: false, capabilities: client_capabilities() })
    }

    /// The capabilities its modern requests declare, where they are not the tool client's own:
    /// `drome tool check` sends a call that declares no tasks (TOOLS.md, T-7).
    pub fn declaring(mut self, capabilities: Value) -> Http {
        self.capabilities = capabilities;
        self
    }

    /// Where its requests go: `http://host:port/path`.
    pub fn url(&self) -> &str {
        &self.url
    }

    /// The client and the credential its requests carry, for the artifact routes under the
    /// same endpoint (area 10.4).
    pub fn carrier(&self) -> (&reqwest::Client, Option<&str>, Duration) {
        (&self.http, self.credential.as_deref(), self.wait)
    }

    fn timed_out(&self) -> Failure {
        Failure::fact("timed out", format!("{}: no answer for {} s", self.url, self.wait.as_secs_f64()))
    }

    async fn post(&mut self, message: &Value, headers: &[(&str, String)]) -> Result<Raw, Failure> {
        self.lines.push(json!({"sent": message}));
        let mut req = self
            .http
            .post(&self.url)
            .header("Content-Type", "application/json")
            .header("Accept", "application/json, text/event-stream")
            .body(message.to_string());
        for (k, v) in headers {
            req = req.header(*k, v);
        }
        if let Some(value) = &self.credential {
            req = req.bearer_auth(value);
        }
        let response = match tokio::time::timeout(self.wait, req.send()).await {
            Err(_) => return Err(self.timed_out()),
            Ok(Err(e)) if e.is_connect() => return Err(Failure::plain(format!("{}: {}", self.url, crate::definitions::chain(&e)))),
            Ok(Err(e)) => return Err(Failure::fact("dropped the connection", format!("{}: {e}", self.url))),
            Ok(Ok(r)) => r,
        };
        let session = response.headers().get("Mcp-Session-Id").and_then(|v| v.to_str().ok()).map(str::to_string);
        let status = response.status().as_u16();
        let content_type = response.headers().get("Content-Type").and_then(|v| v.to_str().ok()).unwrap_or_default().to_string();
        let body = match tokio::time::timeout(self.wait, response.bytes()).await {
            Err(_) => return Err(self.timed_out()),
            Ok(Err(e)) => return Err(Failure::fact("dropped the connection", format!("{}: {e}", self.url))),
            Ok(Ok(b)) => b,
        };
        self.lines.push(json!({"status": status, "received": String::from_utf8_lossy(&body)}));
        if let (Some(id), Some(Era::Legacy(_))) = (session, era_of(&self.url)) {
            set_era(&self.url, Era::Legacy(Some(id)));
        }
        let answer = match message.get("id").and_then(Value::as_u64) {
            Some(id) => answer(&content_type, &body, id),
            None => Err("a notification has no answer".into()),
        };
        Ok(Raw { status, answer })
    }

    fn id(&mut self) -> u64 {
        self.next += 1;
        self.next
    }

    /// One modern request, as it is: the HTTP status and the JSON-RPC answer.
    async fn modern(&mut self, method: &str, params: &Value) -> Result<Raw, Failure> {
        self.modern_at(method, params, MODERN).await
    }

    /// One request of the modern revision in `version`, as it is, whatever the endpoint's era:
    /// the HTTP status, and the JSON-RPC answer where the body holds one. `drome tool check`
    /// asks so, with no fallback (TOOLS.md, T-1 and T-3).
    pub async fn modern_raw(&mut self, method: &str, params: &Value, version: &str) -> Result<(u16, Option<Value>), Failure> {
        let raw = self.modern_at(method, params, version).await?;
        Ok((raw.status, raw.answer.ok()))
    }

    async fn modern_at(&mut self, method: &str, params: &Value, version: &str) -> Result<Raw, Failure> {
        let id = self.id();
        let message = json!({"jsonrpc": "2.0", "id": id, "method": method, "params": modern_params_at(params.clone(), &self.capabilities, version)});
        let headers = modern_headers(method, &message["params"], version);
        self.post(&message, &headers).await
    }

    fn legacy_headers(&self) -> Vec<(&'static str, String)> {
        match era_of(&self.url) {
            Some(Era::Legacy(Some(id))) => vec![("Mcp-Session-Id", id), ("MCP-Protocol-Version", PROTOCOL.to_string())],
            _ => vec![],
        }
    }

    /// Opens the legacy session: `initialize` at 2025-06-18 and its notification. Gives the
    /// answer to `initialize`.
    async fn initialize(&mut self) -> Result<Raw, Failure> {
        set_era(&self.url, Era::Legacy(None));
        let id = self.id();
        let raw = self
            .post(
                &json!({"jsonrpc": "2.0", "id": id, "method": "initialize", "params": {
                    "protocolVersion": PROTOCOL,
                    "capabilities": {},
                    "clientInfo": {"name": "drome", "version": env!("CARGO_PKG_VERSION")},
                }}),
                &[],
            )
            .await?;
        if (200..300).contains(&raw.status) {
            let headers = self.legacy_headers();
            self.post(&json!({"jsonrpc": "2.0", "method": "notifications/initialized"}), &headers).await?;
        }
        Ok(raw)
    }

    /// The older revision as the endpoint answers it, for `drome tool check` (TOOLS.md, T-14):
    /// `initialize` at 2025-06-18 with its notification, then `tools/list` under the session it
    /// opened. Each JSON-RPC answer where there was one; `tools/list` is asked only of a server
    /// that answered the handshake with a result. What drome keeps of the endpoint's era is left
    /// as it was.
    pub async fn older_raw(&mut self) -> Result<(Option<Value>, Option<Value>), Failure> {
        let before = era_of(&self.url);
        let made = async {
            let opened = self.initialize().await?.answer.ok();
            let mut listed = None;
            if opened.as_ref().is_some_and(|a| a.get("result").is_some()) {
                let id = self.id();
                let headers = self.legacy_headers();
                listed = self.post(&json!({"jsonrpc": "2.0", "id": id, "method": "tools/list", "params": {}}), &headers).await?.answer.ok();
            }
            Ok((opened, listed))
        }
        .await;
        match before {
            Some(era) => set_era(&self.url, era),
            None => {
                ERAS.lock().unwrap().remove(&self.url);
            }
        }
        made
    }

    /// One legacy request in the endpoint's session, opened first when it has none, and once
    /// more when the server no longer knows it.
    async fn legacy(&mut self, method: &str, params: &Value) -> Result<Value, Failure> {
        let mut opened = false;
        if !matches!(era_of(&self.url), Some(Era::Legacy(Some(_)))) || self.legacy_only {
            let raw = self.initialize().await?;
            self.settle(raw)?;
            opened = true;
        }
        loop {
            let id = self.id();
            let headers = self.legacy_headers();
            let raw = self.post(&json!({"jsonrpc": "2.0", "id": id, "method": method, "params": params}), &headers).await?;
            // A session the server forgot is answered 404, or 400: it is opened again, once.
            if !opened && (raw.status == 404 || raw.status == 400) && raw.answer.as_ref().map_or(true, |a| a.get("error").is_none()) {
                let again = self.initialize().await?;
                self.settle(again)?;
                opened = true;
                continue;
            }
            return self.settle(raw);
        }
    }

    /// The JSON-RPC answer of an HTTP answer, or why there is none.
    fn settle(&self, raw: Raw) -> Result<Value, Failure> {
        if raw.status == 429 {
            return Err(Failure::fact("was rate-limited", format!("{} answered {}", self.url, raw.status)));
        }
        match raw.answer {
            // A JSON-RPC error travels on a 4xx in the modern revision: it is the answer.
            Ok(a) if (200..300).contains(&raw.status) || a.get("error").is_some() => Ok(a),
            _ if !(200..300).contains(&raw.status) => Err(Failure::plain(format!("{} answered {}", self.url, raw.status))),
            Ok(a) => Ok(a),
            Err(e) => Err(Failure::plain(e)),
        }
    }

    /// One request, in the endpoint's era, found by this request when it is not known yet.
    /// `params` carries no `_meta` of the revision. Gives the JSON-RPC answer, `result` or
    /// `error`.
    pub async fn request(&mut self, method: &str, params: Value) -> Result<Value, Failure> {
        if self.legacy_only {
            return self.legacy(method, &params).await;
        }
        match era_of(&self.url) {
            Some(Era::Legacy(_)) => return self.legacy(method, &params).await,
            Some(Era::Modern) => {
                let raw = self.modern(method, &params).await?;
                let answer = self.settle(raw)?;
                return match unsupported(&answer, &self.endpoint) {
                    Some(f) => Err(f),
                    None => Ok(answer),
                };
            }
            None => {}
        }
        let raw = self.modern(method, &params).await?;
        if raw.status == 429 {
            return self.settle(raw);
        }
        let modern_error = raw.answer.as_ref().ok().and_then(|a| a["error"]["code"].as_i64()).is_some_and(|c| MODERN_ERRORS.contains(&c));
        if (400..500).contains(&raw.status) && !modern_error {
            // No modern server answered: it is opened as a legacy one (FS-764), unless its
            // answer to `initialize` says it speaks the modern revision after all.
            let opened = self.initialize().await?;
            if let Some(a) = opened.answer.as_ref().ok().filter(|a| a["error"]["code"].as_i64() == Some(UNSUPPORTED_VERSION)) {
                if a["error"]["data"]["supported"].as_array().is_some_and(|s| s.iter().any(|v| v == MODERN)) {
                    set_era(&self.url, Era::Modern);
                    return self.settle(raw);
                }
            }
            self.settle(opened)?;
            let id = self.id();
            let headers = self.legacy_headers();
            let raw = self.post(&json!({"jsonrpc": "2.0", "id": id, "method": method, "params": params}), &headers).await?;
            return self.settle(raw);
        }
        if (200..300).contains(&raw.status) || modern_error {
            set_era(&self.url, Era::Modern);
        }
        let answer = self.settle(raw)?;
        match unsupported(&answer, &self.endpoint) {
            Some(f) => Err(f),
            None => Ok(answer),
        }
    }
}

/// What a `tools/call` answer is as an exchange's result: its result, or its error as one.
pub fn call_result(answer: &Value) -> (Value, bool) {
    match answer.get("result") {
        Some(r) => (r.clone(), r["isError"] == true),
        None => (json!({"error": answer.get("error").cloned().unwrap_or(Value::Null)}), true),
    }
}

/// The params of a `tools/call`: the tool, its arguments, and its idempotency key when it takes one.
pub fn call_params(tool: &str, arguments: &Value, key: Option<&str>, meta: Option<&Value>) -> Value {
    let mut params = json!({"name": tool, "arguments": arguments});
    if let Some(key) = key {
        params["_meta"] = json!({KEY: key});
    }
    if let Some(Value::Object(more)) = meta {
        if !params["_meta"].is_object() {
            params["_meta"] = json!({});
        }
        for (k, v) in more {
            params["_meta"][k] = v.clone();
        }
    }
    params
}

/// Calls `tool` once with `arguments`, and takes its answer as it is: a call the server keeps as
/// a task is the proxy's (tools.rs), never made through here.
pub async fn call(
    http: &reqwest::Client,
    endpoint: &str,
    tool: &str,
    arguments: &Value,
    key: Option<&str>,
    credential: Option<&str>,
    wait: Duration,
) -> Result<Exchange, Failure> {
    let mut c = Http::new(http, endpoint, credential, wait)?.declaring(json!({}));
    let answer = c.request("tools/call", call_params(tool, arguments, key, None)).await?;
    let (result, is_error) = call_result(&answer);
    Ok(Exchange { output: crate::canon::to_vec(&result), lines: c.lines, is_error })
}

/// As `call`, in the legacy revision alone and in a session of its own, with more in the
/// request's `_meta` beside the idempotency key: what drome's own ssh server is told of the
/// Tool's version (1.14), which area 10.1 does not change.
#[allow(clippy::too_many_arguments)]
pub async fn call_with(
    http: &reqwest::Client,
    endpoint: &str,
    tool: &str,
    arguments: &Value,
    key: Option<&str>,
    credential: Option<&str>,
    wait: Duration,
    meta: Option<&Value>,
) -> Result<Exchange, Failure> {
    let mut c = Http::new(http, endpoint, credential, wait)?;
    c.legacy_only = true;
    let answer = c.request("tools/call", call_params(tool, arguments, key, meta)).await?;
    let (result, is_error) = call_result(&answer);
    Ok(Exchange { output: crate::canon::to_vec(&result), lines: c.lines, is_error })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_mcp_endpoint_is_http() {
        assert_eq!(http_url("mcp://127.0.0.1:9/mcp").unwrap(), "http://127.0.0.1:9/mcp");
        assert!(http_url("http://x").is_err());
    }

    #[test]
    fn an_answer_is_found_in_json_or_in_events() {
        let v = answer("application/json", br#"{"jsonrpc":"2.0","id":2,"result":{}}"#, 2).unwrap();
        assert_eq!(v["id"], 2);
        let sse = b"event: message\ndata: {\"jsonrpc\":\"2.0\",\"method\":\"note\"}\n\nevent: message\ndata: {\"jsonrpc\":\"2.0\",\"id\":2,\"result\":{\"isError\":false}}\n\n";
        assert_eq!(answer("text/event-stream", sse, 2).unwrap()["result"]["isError"], false);
        assert!(answer("text/event-stream", sse, 3).is_err());
    }

    #[test]
    fn a_modern_request_carries_its_version_capabilities_and_client() {
        let p = modern_params(json!({"name": "probe", "_meta": {KEY: "c1"}}), &client_capabilities());
        assert_eq!(p["_meta"][META_VERSION], MODERN);
        assert!(p["_meta"][META_CAPABILITIES]["extensions"].get(TASKS).is_some());
        assert_eq!(p["_meta"][META_CLIENT]["name"], "drome");
        assert_eq!(p["_meta"][KEY], "c1");
        // No elicitation, sampling or roots (FS-778).
        for c in ["elicitation", "sampling", "roots"] {
            assert!(p["_meta"][META_CAPABILITIES].get(c).is_none());
        }
    }

    #[test]
    fn mcp_name_is_the_field_its_method_names_in_the_body() {
        let params = json!({"name": "read", "uri": "drome://tool.yaml", "taskId": "t 1", "arguments": {"name": "other"}});
        for (method, name) in [
            ("tools/call", Some("read")),
            ("resources/read", Some("drome://tool.yaml")),
            ("tasks/get", Some("t 1")),
            ("tasks/cancel", Some("t 1")),
            ("tools/list", None),
            ("resources/list", None),
            ("server/discover", None),
        ] {
            let mut expected = vec![("MCP-Protocol-Version", MODERN.to_string()), ("Mcp-Method", method.to_string())];
            expected.extend(name.map(|n| ("Mcp-Name", n.to_string())));
            assert_eq!(modern_headers(method, &params, MODERN), expected, "{method}");
        }
        // A body that names nothing gives nothing to send.
        assert_eq!(modern_headers("tasks/get", &json!({}), MODERN).len(), 2);
        assert_eq!(modern_headers("tasks/get", &json!({"taskId": 1}), MODERN).len(), 2);
    }

    #[test]
    fn a_value_a_header_cannot_hold_is_sent_in_base64() {
        for plain in ["read", "task 1", "drome://tool.yaml", "~!", "", "=?base64?", "=?base64?=", "=?base64?YQ==", "YQ==?=", "x=?base64?YQ==?="] {
            assert_eq!(header_value(plain), plain);
        }
        for (value, sent) in [
            ("tâche-1", "=?base64?dMOiY2hlLTE=?="),
            (" task-1", "=?base64?IHRhc2stMQ==?="),
            ("task-1 ", "=?base64?dGFzay0xIA==?="),
            ("=?base64?YQ==?=", "=?base64?PT9iYXNlNjQ/WVE9PT89?="),
            ("=?base64??=", "=?base64?PT9iYXNlNjQ/Pz0=?="),
            ("skill://probe-kit/résumé.md", "=?base64?c2tpbGw6Ly9wcm9iZS1raXQvcsOpc3Vtw6kubWQ=?="),
            ("a\tb", "=?base64?YQli?="),
            ("a\r\nb", "=?base64?YQ0KYg==?="),
            ("\u{7f}", "=?base64?fw==?="),
        ] {
            assert_eq!(header_value(value), sent, "{value:?}");
        }
    }

    #[test]
    fn a_server_of_another_version_is_a_policy_failure() {
        let a = json!({"error": {"code": -32022, "data": {"supported": ["2027-01-01"], "requested": MODERN}}});
        let f = unsupported(&a, "mcp://h/mcp").unwrap();
        assert_eq!(f.ends.as_ref().map(|e| e.0), Some("policy"));
        assert!(f.message.starts_with(REVISION_UNSUPPORTED) && f.message.contains("2027-01-01") && f.message.contains("mcp://h/mcp"));
        let ours = json!({"error": {"code": -32022, "data": {"supported": [MODERN]}}});
        assert!(unsupported(&ours, "x").is_none());
        assert!(unsupported(&json!({"error": {"code": -32602}}), "x").is_none());
        assert!(unsupported(&json!({"result": {}}), "x").is_none());
    }
}
