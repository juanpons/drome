// SPDX-License-Identifier: Apache-2.0

//! Claude Code as a model's wire (area 1.11, OQ-51; ARCHITECTURE.md, "drome's API, from area
//! 1.11"): a Model whose `endpoint` is `claude-code:` is answered by `claude -p`, run once per
//! request, as a child of drome, with nothing of drome's host but its login.
//!
//! - **The run** (FS-532, FS-533): `<state>/claude-code/run/<call>/` holds the system prompt
//!   file, the tools file, and the empty `work` and `home` folders `claude` runs in; all of it is
//!   removed when the request ends. The prompt goes to its standard input, one `user` message as
//!   its text, a longer conversation as a transcript.
//! - **The pass-through and the proxy** (FS-535, FS-536): one listener on loopback, bound the
//!   first time a request needs it. `claude`'s `ANTHROPIC_BASE_URL` is
//!   `http://127.0.0.1:<port>/claude-code/<call>/`; each request on it is forwarded to Anthropic,
//!   and recorded, its credentials redacted, as an `upstream` record of the call. Its
//!   `HTTPS_PROXY` is `http://<call>@127.0.0.1:<port>`, a CONNECT proxy that lets through
//!   `platform.claude.com:443` alone, each CONNECT a `connection` record.
//! - **The stub** (FS-537): `drome claude-code-stub <tools.json>`, an MCP server over stdio that
//!   lists the request's tools and runs none. When a message of Claude's ends in `tool_use`, the
//!   gateway stops `claude` and answers with the calls, which drome makes.
//! - **The answer** is written as OpenAI server-sent-event chunks, so that the gateway records and
//!   reads it as it reads any server's: its text, its tool calls, its finish and the usage
//!   Anthropic counted (FS-540).
use std::collections::HashMap;
use std::io::Write as _;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use serde_json::{Value, json};
use tokio::io::{AsyncBufReadExt, AsyncRead, AsyncReadExt, AsyncWrite, AsyncWriteExt, BufReader};
use tokio::net::{TcpListener, TcpStream};

use crate::Drome;
use crate::gateway::Stream;
use crate::records::Record;

/// The `endpoint` that names Claude Code's wire.
pub const SCHEME: &str = "claude-code:";
/// The folder of drome's state directory that holds the login the owner copied there (FS-534).
pub const LOGIN: &str = "claude-code";
/// Where Anthropic's API is, unless the test build's seam names another.
pub const ANTHROPIC: &str = "https://api.anthropic.com";
/// The one place a CONNECT is let through to: where Claude Code refreshes its login (FS-536).
pub const REFRESH_HOST: &str = "platform.claude.com";
pub const REFRESH_PORT: u16 = 443;
/// The prefix Claude Code gives the stub's tools (FS-537).
pub const TOOL_PREFIX: &str = "mcp__drome__";
/// The record of each request through the pass-through, and of each CONNECT.
pub const UPSTREAM: &str = "upstream";
pub const CONNECTION: &str = "connection";
/// What a credential header's value is recorded as (FS-535).
pub const REDACTED: &str = "<redacted>";
const CREDENTIALS: [&str; 3] = ["authorization", "x-api-key", "cookie"];
/// The lines around a transcript (FS-533).
pub const OPENING: &str = "Earlier turns of this conversation. Every tool call in it has been made and its result is shown; never make one again.";
pub const CLOSING: &str = "The last turn is a tool result: answer from it.";
/// How long `claude` has, after its message ends with tool calls, before it is stopped: time for
/// the stub to answer a call it makes, never time to send Anthropic another request, which the
/// pass-through holds back meanwhile.
const AFTER_TOOL_USE: Duration = Duration::from_secs(1);
/// From SIGTERM to SIGKILL (ARCHITECTURE.md, "The adapter").
const KILL_AFTER: Duration = Duration::from_secs(2);
/// The longest a request's head may be, at the listener.
const HEAD_LIMIT: usize = 256 * 1024;
/// How long the pass-through waits for Anthropic's next byte before it gives up on a response.
const UPSTREAM_IDLE: Duration = Duration::from_secs(900);

/// Whether a Model is on Claude Code's wire.
pub fn is_wire(spec: &Value) -> bool {
    spec["endpoint"].as_str() == Some(SCHEME)
}

/// The listener, the calls it serves, and where it forwards to: one per drome.
#[derive(Default)]
pub struct Hub {
    port: tokio::sync::OnceCell<u16>,
    calls: Mutex<HashMap<String, Arc<Call>>>,
    /// The seam's `baseUrl`, in the test build: where the pass-through forwards, and where a
    /// let-through tunnel goes, in Anthropic's place.
    upstream: Mutex<Option<String>>,
}

/// What the listener knows of a call whose `claude` is running.
struct Call {
    job: String,
    labels: crate::labels::Labels,
    inner: Mutex<CallInner>,
    /// Told when a request comes once the call's answer is complete.
    late: tokio::sync::Notify,
    /// Told when a request forwarded has been recorded.
    recorded: tokio::sync::Notify,
}

#[derive(Default)]
struct CallInner {
    /// The requests forwarded so far.
    n: u64,
    /// The status Anthropic answered the last one with, and the error message it gave, if any.
    last: Option<(u16, String)>,
    /// What Anthropic counted, over every response: input, cache writes and cache reads together,
    /// and output (FS-540).
    tokens_in: u64,
    tokens_out: u64,
    counted: bool,
    /// The answer is complete: nothing more is forwarded.
    done: bool,
    /// Requests being forwarded, not yet recorded.
    inflight: u64,
}

impl Hub {
    /// The seam: from now on, forward to `base` in place of Anthropic.
    pub fn set_upstream(&self, base: Option<String>) {
        *self.upstream.lock().unwrap() = base;
    }

    fn upstream(&self) -> Upstream {
        let base = self.upstream.lock().unwrap().clone().unwrap_or_else(|| ANTHROPIC.into());
        Upstream::parse(&base).unwrap_or_else(|| Upstream::parse(ANTHROPIC).unwrap())
    }

    fn call(&self, id: &str) -> Option<Arc<Call>> {
        self.calls.lock().unwrap().get(id).cloned()
    }
}

/// The listener's port, bound on first use.
async fn port(d: &Arc<Drome>) -> Result<u16, String> {
    d.claude_code
        .port
        .get_or_try_init(|| async {
            let l = TcpListener::bind(("127.0.0.1", 0)).await.map_err(|e| format!("the gateway's loopback listener could not be bound: {e}"))?;
            let port = l.local_addr().map_err(|e| e.to_string())?.port();
            let hub = d.clone();
            tokio::spawn(async move {
                loop {
                    let Ok((s, _)) = l.accept().await else { continue };
                    let d = &hub;
                    let d = d.clone();
                    tokio::spawn(async move { serve_conn(&d, s).await });
                }
            });
            d.log(format!("Claude Code's pass-through and proxy on 127.0.0.1:{port}"));
            Ok(port)
        })
        .await
        .copied()
}

// --- the upstream: Anthropic, or what the seam names

#[derive(Clone, Debug, PartialEq)]
struct Upstream {
    tls: bool,
    host: String,
    port: u16,
}

impl Upstream {
    fn parse(base: &str) -> Option<Upstream> {
        let (tls, rest) = if let Some(r) = base.strip_prefix("https://") {
            (true, r)
        } else if let Some(r) = base.strip_prefix("http://") {
            (false, r)
        } else {
            return None;
        };
        let authority = rest.split('/').next().unwrap_or_default();
        let (host, port) = match authority.rsplit_once(':') {
            Some((h, p)) if !h.is_empty() && p.parse::<u16>().is_ok() => (h.to_string(), p.parse().unwrap()),
            _ => (authority.to_string(), if tls { 443 } else { 80 }),
        };
        (!host.is_empty()).then_some(Upstream { tls, host, port })
    }

    /// The `Host` header's value.
    fn authority(&self) -> String {
        if self.port == if self.tls { 443 } else { 80 } { self.host.clone() } else { format!("{}:{}", self.host, self.port) }
    }
}

trait Io: AsyncRead + AsyncWrite + Unpin + Send {}
impl<T: AsyncRead + AsyncWrite + Unpin + Send> Io for T {}

fn tls_config() -> Arc<rustls::ClientConfig> {
    static CONFIG: std::sync::OnceLock<Arc<rustls::ClientConfig>> = std::sync::OnceLock::new();
    CONFIG
        .get_or_init(|| {
            // drome's host's trusted certificates, as the gateway's own client trusts them (FS-433).
            let mut roots = rustls::RootCertStore::empty();
            for cert in rustls_native_certs::load_native_certs().certs {
                let _ = roots.add(cert);
            }
            let config = rustls::ClientConfig::builder_with_provider(Arc::new(rustls::crypto::ring::default_provider()))
                .with_safe_default_protocol_versions()
                .expect("rustls's defaults are valid")
                .with_root_certificates(roots)
                .with_no_client_auth();
            Arc::new(config)
        })
        .clone()
}

async fn connect(up: &Upstream) -> std::io::Result<Box<dyn Io>> {
    let tcp = tokio::time::timeout(Duration::from_secs(10), TcpStream::connect((up.host.as_str(), up.port)))
        .await
        .map_err(|_| std::io::Error::new(std::io::ErrorKind::TimedOut, "no connection in 10 s"))??;
    if !up.tls {
        return Ok(Box::new(tcp));
    }
    let name = rustls::pki_types::ServerName::try_from(up.host.clone()).map_err(|e| std::io::Error::other(e.to_string()))?;
    let tls = tokio_rustls::TlsConnector::from(tls_config()).connect(name, tcp).await?;
    Ok(Box::new(tls))
}

// --- the listener: the pass-through and the proxy

/// A request's head, as it came.
struct Head {
    method: String,
    target: String,
    headers: Vec<(String, String)>,
}

impl Head {
    fn get(&self, name: &str) -> Option<&str> {
        self.headers.iter().find(|(k, _)| k.eq_ignore_ascii_case(name)).map(|(_, v)| v.as_str())
    }
}

/// Reads a message's head, up to its blank line; None at the end of the stream.
async fn read_head<R: AsyncBufReadExt + Unpin>(r: &mut R) -> std::io::Result<Option<Vec<u8>>> {
    let mut head = Vec::new();
    loop {
        let mut line = Vec::new();
        let n = r.read_until(b'\n', &mut line).await?;
        if n == 0 {
            return if head.is_empty() { Ok(None) } else { Err(std::io::ErrorKind::UnexpectedEof.into()) };
        }
        if head.is_empty() && (line == b"\r\n" || line == b"\n") {
            continue; // a stray blank line between messages
        }
        let end = line == b"\r\n" || line == b"\n";
        head.extend_from_slice(&line);
        if end {
            return Ok(Some(head));
        }
        if head.len() > HEAD_LIMIT {
            return Err(std::io::Error::new(std::io::ErrorKind::InvalidData, "a head too long"));
        }
    }
}

fn parse_head(raw: &[u8]) -> Option<Head> {
    let text = String::from_utf8_lossy(raw);
    let mut lines = text.split('\n').map(|l| l.trim_end_matches('\r'));
    let first = lines.next()?;
    let mut parts = first.split(' ');
    let (method, target) = (parts.next()?.to_string(), parts.next()?.to_string());
    let headers = lines
        .filter(|l| !l.is_empty())
        .filter_map(|l| l.split_once(':').map(|(k, v)| (k.to_string(), v.trim().to_string())))
        .collect();
    Some(Head { method, target, headers })
}

/// A body by its `Content-Length`, or its chunks, de-chunked.
async fn read_body<R: AsyncBufReadExt + Unpin>(r: &mut R, head: &Head) -> std::io::Result<Vec<u8>> {
    if head.get("transfer-encoding").is_some_and(|v| v.to_ascii_lowercase().contains("chunked")) {
        let mut out = Vec::new();
        loop {
            let mut line = String::new();
            r.read_line(&mut line).await?;
            let size = usize::from_str_radix(line.split(';').next().unwrap_or("").trim(), 16).map_err(|_| std::io::Error::new(std::io::ErrorKind::InvalidData, "a chunk's size"))?;
            if size == 0 {
                loop {
                    let mut t = String::new();
                    if r.read_line(&mut t).await? == 0 || t == "\r\n" || t == "\n" {
                        return Ok(out);
                    }
                }
            }
            let at = out.len();
            out.resize(at + size, 0);
            r.read_exact(&mut out[at..]).await?;
            let mut crlf = String::new();
            r.read_line(&mut crlf).await?;
        }
    }
    let len = head.get("content-length").and_then(|v| v.parse::<usize>().ok()).unwrap_or(0);
    let mut body = vec![0; len];
    r.read_exact(&mut body).await?;
    Ok(body)
}

async fn answer<W: AsyncWrite + Unpin>(w: &mut W, status: &str, body: &str) -> std::io::Result<()> {
    let msg = format!("HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\r\n{body}", body.len());
    w.write_all(msg.as_bytes()).await?;
    w.flush().await
}

async fn serve_conn(d: &Arc<Drome>, s: TcpStream) {
    let (r, mut w) = s.into_split();
    let mut r = BufReader::new(r);
    loop {
        let raw = match read_head(&mut r).await {
            Ok(Some(raw)) => raw,
            _ => return,
        };
        let Some(head) = parse_head(&raw) else { return };
        if head.method.eq_ignore_ascii_case("CONNECT") {
            let r = r.into_inner().reunite(w);
            if let Ok(s) = r {
                tunnel(d, s, &head).await;
            }
            return;
        }
        let body = match read_body(&mut r, &head).await {
            Ok(b) => b,
            Err(_) => return,
        };
        match pass(d, &head, body, &mut w).await {
            Ok(true) => continue,
            _ => return,
        }
    }
}

/// The path a request names past `/claude-code/<call>`, and the call: from its origin form, or
/// the absolute form a client sends its proxy.
fn route(target: &str) -> Option<(String, String)> {
    let path = match target.strip_prefix("http://") {
        Some(rest) => rest.find('/').map(|i| &rest[i..]).unwrap_or("/"),
        None => target,
    };
    let rest = path.strip_prefix("/claude-code/")?;
    let (call, tail) = match rest.find(['/', '?']) {
        Some(i) => (&rest[..i], &rest[i..]),
        None => (rest, ""),
    };
    if call.is_empty() {
        return None;
    }
    let tail = if tail.starts_with('/') { tail.to_string() } else { format!("/{tail}") };
    Some((call.to_string(), tail))
}

/// The request as it is sent on: its target the path past the call, its `Host` Anthropic's, its
/// body whole by its length, asked uncompressed and on a connection closed after it. What it
/// leaves out is the client's and its proxy's own: how the connection is kept and the call's
/// name in its proxy authorisation.
fn upstream_request(head: &Head, path: &str, body: &[u8], up: &Upstream) -> Vec<u8> {
    const HOP: [&str; 7] = ["connection", "keep-alive", "proxy-authorization", "proxy-connection", "te", "trailer", "upgrade"];
    let mut out = format!("{} {} HTTP/1.1\r\n", head.method, path).into_bytes();
    let mut host_seen = false;
    let mut length_seen = false;
    let mut lines: Vec<(String, String)> = Vec::new();
    for (k, v) in &head.headers {
        let lower = k.to_ascii_lowercase();
        if HOP.contains(&lower.as_str()) || lower == "transfer-encoding" {
            continue;
        }
        match lower.as_str() {
            "host" => {
                host_seen = true;
                lines.push((k.clone(), up.authority()));
            }
            "content-length" => {
                length_seen = true;
                lines.push((k.clone(), body.len().to_string()));
            }
            "accept-encoding" => lines.push((k.clone(), "identity".into())),
            _ => lines.push((k.clone(), v.clone())),
        }
    }
    if !host_seen {
        lines.insert(0, ("Host".into(), up.authority()));
    }
    if !length_seen && (!body.is_empty() || head.get("transfer-encoding").is_some()) {
        lines.push(("Content-Length".into(), body.len().to_string()));
    }
    lines.push(("Connection".into(), "close".into()));
    for (k, v) in lines {
        out.extend_from_slice(format!("{k}: {v}\r\n").as_bytes());
    }
    out.extend_from_slice(b"\r\n");
    out.extend_from_slice(body);
    out
}

/// A request's bytes with every credential header's value replaced by `<redacted>` (FS-535).
pub fn redact(request: &[u8]) -> Vec<u8> {
    let split = request.windows(4).position(|w| w == b"\r\n\r\n").map(|i| i + 4).unwrap_or(request.len());
    let (head, body) = request.split_at(split);
    let text = String::from_utf8_lossy(head);
    let mut out = String::new();
    for (i, line) in text.split_inclusive("\r\n").enumerate() {
        if i > 0 {
            if let Some((k, _)) = line.split_once(':') {
                if CREDENTIALS.contains(&k.trim().to_ascii_lowercase().as_str()) {
                    out.push_str(&format!("{k}: {REDACTED}\r\n"));
                    continue;
                }
            }
        }
        out.push_str(line);
    }
    let mut bytes = out.into_bytes();
    bytes.extend_from_slice(body);
    bytes
}

/// Forwards one request of a call to Anthropic and its response back, and records both. Whether
/// the client's connection may carry another request.
async fn pass<W: AsyncWrite + Unpin>(d: &Arc<Drome>, head: &Head, body: Vec<u8>, w: &mut W) -> std::io::Result<bool> {
    let Some((id, path)) = route(&head.target) else {
        answer(w, "404 Not Found", r#"{"error":"no call is named in this path"}"#).await?;
        return Ok(true);
    };
    let Some(call) = d.claude_code.call(&id) else {
        answer(w, "404 Not Found", r#"{"error":"no running call of that name"}"#).await?;
        return Ok(true);
    };
    let taken = {
        let mut inner = call.inner.lock().unwrap();
        if !inner.done {
            inner.inflight += 1;
        }
        !inner.done
    };
    if !taken {
        // Its answer is complete, and claude is being stopped: nothing more reaches Anthropic.
        call.late.notify_waiters();
        answer(w, "503 Service Unavailable", r#"{"type":"error","error":{"type":"api_error","message":"the request has been answered"}}"#).await?;
        return Ok(true);
    }
    let out = forward(d, &call, &id, head, &path, &body, w).await;
    call.inner.lock().unwrap().inflight -= 1;
    call.recorded.notify_waiters();
    out
}

/// `pass`'s forwarding of one request, and its record.
async fn forward<W: AsyncWrite + Unpin>(d: &Arc<Drome>, call: &Call, id: &str, head: &Head, path: &str, body: &[u8], w: &mut W) -> std::io::Result<bool> {
    let up = d.claude_code.upstream();
    let request = upstream_request(head, path, body, &up);
    let mut conn = match connect(&up).await {
        Ok(c) => c,
        Err(e) => {
            d.log(format!("{id}: Anthropic could not be reached: {e}"));
            answer(w, "502 Bad Gateway", &json!({"type": "error", "error": {"type": "api_error", "message": format!("drome could not reach Anthropic: {e}")}}).to_string()).await?;
            return Ok(true);
        }
    };
    conn.write_all(&request).await?;
    conn.flush().await?;
    // The response, relayed as it arrives and kept whole, until Anthropic closes the connection.
    let mut response = Vec::new();
    let mut buf = vec![0; 16 * 1024];
    let mut client_gone = false;
    loop {
        let n = match tokio::time::timeout(UPSTREAM_IDLE, conn.read(&mut buf)).await {
            Ok(Ok(0)) | Err(_) => break,
            Ok(Ok(n)) => n,
            // A TLS server that closes with no close_notify has still sent its response.
            Ok(Err(_)) => break,
        };
        response.extend_from_slice(&buf[..n]);
        // Recorded before the client has the response's last byte, so that what claude reports
        // of it never runs ahead of its record.
        let last = whole(&response, head.method.eq_ignore_ascii_case("HEAD"));
        if last {
            record(d, call, id, &request, &response);
        }
        if !client_gone && (w.write_all(&buf[..n]).await.is_err() || w.flush().await.is_err()) {
            client_gone = true;
        }
        if last {
            return Ok(!client_gone);
        }
    }
    record(d, call, id, &request, &response);
    Ok(false)
}

/// Whether a response's bytes are all of it, by its framing: its length, its last chunk, or none
/// for a HEAD, a 1xx, 204 or 304. A response with no framing is whole at the end of its stream.
fn whole(raw: &[u8], head_request: bool) -> bool {
    let Some(at) = raw.windows(4).position(|w| w == b"\r\n\r\n") else { return false };
    let Some(h) = parse_head(&raw[..at + 4]) else { return false };
    let status: u16 = String::from_utf8_lossy(&raw[..at]).split(' ').nth(1).and_then(|s| s.parse().ok()).unwrap_or(0);
    let body = &raw[at + 4..];
    if head_request || (100..200).contains(&status) || status == 204 || status == 304 {
        return true;
    }
    if h.get("transfer-encoding").is_some_and(|v| v.to_ascii_lowercase().contains("chunked")) {
        return chunks_end(body);
    }
    match h.get("content-length").and_then(|v| v.parse::<usize>().ok()) {
        Some(n) => body.len() >= n,
        None => false,
    }
}

/// Whether a chunked body holds its last chunk and the blank line after it.
fn chunks_end(body: &[u8]) -> bool {
    let mut rest = body;
    loop {
        let Some(nl) = rest.windows(2).position(|w| w == b"\r\n") else { return false };
        let Ok(size) = usize::from_str_radix(String::from_utf8_lossy(&rest[..nl]).split(';').next().unwrap_or("").trim(), 16) else { return false };
        rest = &rest[nl + 2..];
        if size == 0 {
            return rest.windows(2).any(|w| w == b"\r\n");
        }
        if rest.len() < size + 2 {
            return false;
        }
        rest = &rest[size + 2..];
    }
}

/// Records a request forwarded and its response: the `upstream` record, and what the call has
/// learned of Anthropic's answers.
fn record(d: &Arc<Drome>, call: &Call, id: &str, request: &[u8], response: &[u8]) {
    let parsed = Parsed::of(response);
    let request_digest = d.store.put(&redact(request)).ok();
    let response_digest = d.store.put(response).ok();
    for digest in [&request_digest, &response_digest].into_iter().flatten() {
        let _ = crate::labels::record(&d.db, digest, &call.labels);
    }
    let n = {
        let mut inner = call.inner.lock().unwrap();
        inner.n += 1;
        inner.last = parsed.status.map(|s| (s, parsed.error_message()));
        if let Some((i, o)) = parsed.usage() {
            inner.tokens_in += i;
            inner.tokens_out += o;
            inner.counted = true;
        }
        inner.n
    };
    let record = Record {
        kind: UPSTREAM,
        body: json!({"call": id, "n": n, "status": parsed.status, "request": request_digest, "response": response_digest}),
    };
    if call.job.is_empty() {
        // A call of no job, a window's read (1.12): drome's own log.
        d.log(format!("{UPSTREAM} {}", record.body));
    } else if let Err(e) = d.db.append(&call.job, "", &[record]) {
        d.log(format!("{id}: the upstream record of request {n} could not be appended: {e:?}"));
    }
}

/// A response's bytes, read: its status, its body, and whether its length was told.
struct Parsed {
    status: Option<u16>,
    body: Vec<u8>,
}

impl Parsed {
    fn of(raw: &[u8]) -> Parsed {
        let Some(at) = raw.windows(4).position(|w| w == b"\r\n\r\n") else {
            return Parsed { status: None, body: vec![] };
        };
        let head = parse_head(&raw[..at + 4]);
        let status = head.as_ref().and_then(|_| String::from_utf8_lossy(&raw[..at]).split(' ').nth(1).and_then(|s| s.parse().ok()));
        let mut body = raw[at + 4..].to_vec();
        let chunked = head.as_ref().and_then(|h| h.get("transfer-encoding")).is_some_and(|v| v.to_ascii_lowercase().contains("chunked"));
        if chunked {
            body = dechunk(&body);
        }
        Parsed { status, body }
    }

    /// The message of an error body, Anthropic's `{"error": {"message"}}`.
    fn error_message(&self) -> String {
        let v: Value = serde_json::from_slice(&self.body).unwrap_or(Value::Null);
        v["error"]["message"].as_str().map(str::to_string).unwrap_or_else(|| String::from_utf8_lossy(&self.body).chars().take(2000).collect())
    }

    /// What Anthropic counted, for a message, streamed or whole: (input, cache writes and cache
    /// reads together; output, its last count).
    fn usage(&self) -> Option<(u64, u64)> {
        if !self.status.is_some_and(|s| (200..300).contains(&s)) {
            return None;
        }
        let input = |u: &Value| ["input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"].iter().map(|k| u[*k].as_u64().unwrap_or(0)).sum::<u64>();
        if let Ok(m) = serde_json::from_slice::<Value>(&self.body) {
            return m["usage"].is_object().then(|| (input(&m["usage"]), m["usage"]["output_tokens"].as_u64().unwrap_or(0)));
        }
        let (mut i, mut o, mut seen) = (0, 0, false);
        for e in sse_data(&self.body) {
            match e["type"].as_str() {
                Some("message_start") => {
                    let u = &e["message"]["usage"];
                    i = input(u);
                    o = u["output_tokens"].as_u64().unwrap_or(o);
                    seen = true;
                }
                Some("message_delta") => {
                    let u = &e["usage"];
                    if let Some(out) = u["output_tokens"].as_u64() {
                        o = out;
                    }
                    if u["input_tokens"].is_u64() {
                        i = input(u);
                    }
                    seen = true;
                }
                _ => {}
            }
        }
        seen.then_some((i, o))
    }
}

fn dechunk(body: &[u8]) -> Vec<u8> {
    let mut out = Vec::new();
    let mut rest = body;
    loop {
        let Some(nl) = rest.windows(2).position(|w| w == b"\r\n") else { return out };
        let size = usize::from_str_radix(String::from_utf8_lossy(&rest[..nl]).split(';').next().unwrap_or("").trim(), 16).unwrap_or(0);
        rest = &rest[nl + 2..];
        if size == 0 || rest.len() < size {
            out.extend_from_slice(&rest[..size.min(rest.len())]);
            return out;
        }
        out.extend_from_slice(&rest[..size]);
        rest = rest.get(size + 2..).unwrap_or_default();
    }
}

/// The JSON of each server-sent event's data.
fn sse_data(body: &[u8]) -> Vec<Value> {
    String::from_utf8_lossy(body)
        .lines()
        .filter_map(|l| l.trim_end_matches('\r').strip_prefix("data:"))
        .filter_map(|d| serde_json::from_str(d.trim()).ok())
        .collect()
}

/// The call a CONNECT names in its proxy authorisation, `Basic <call>:`.
fn proxy_call(head: &Head) -> Option<String> {
    use base64::Engine as _;
    let v = head.get("proxy-authorization")?;
    let (scheme, data) = v.split_once(' ')?;
    if !scheme.eq_ignore_ascii_case("basic") {
        return None;
    }
    let decoded = base64::engine::general_purpose::STANDARD.decode(data.trim()).ok()?;
    let text = String::from_utf8(decoded).ok()?;
    let user = text.split(':').next()?.to_string();
    (!user.is_empty()).then_some(user)
}

/// A CONNECT: let through to the login's refresh alone, for a running call, and recorded (FS-536).
async fn tunnel(d: &Arc<Drome>, mut s: TcpStream, head: &Head) {
    let (host, port) = match head.target.rsplit_once(':') {
        Some((h, p)) => (h.trim_matches(['[', ']']).to_string(), p.parse::<u16>().unwrap_or(0)),
        None => (head.target.clone(), 0),
    };
    let call = proxy_call(head).and_then(|id| d.claude_code.call(&id).map(|c| (id, c)));
    let allowed = call.is_some() && host.eq_ignore_ascii_case(REFRESH_HOST) && port == REFRESH_PORT;
    let outcome = if allowed { "allowed" } else { "refused" };
    match &call {
        Some((id, c)) => {
            let record = Record { kind: CONNECTION, body: json!({"call": id, "host": host, "port": port, "outcome": outcome}) };
            if c.job.is_empty() {
                d.log(format!("{CONNECTION} {}", record.body));
            } else if let Err(e) = d.db.append(&c.job, "", &[record]) {
                d.log(format!("{id}: the connection record could not be appended: {e:?}"));
            }
        }
        None => d.log(format!("a CONNECT to {host}:{port} named no running call: refused")),
    }
    if !allowed {
        let _ = s.write_all(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n").await;
        return;
    }
    // Through to the login's refresh: in the test build, where the seam names.
    let to = match d.claude_code.upstream.lock().unwrap().as_deref().and_then(Upstream::parse) {
        Some(seamed) => (seamed.host, seamed.port),
        None => (host.clone(), port),
    };
    let out = tokio::time::timeout(Duration::from_secs(10), TcpStream::connect((to.0.as_str(), to.1))).await;
    let Ok(Ok(mut out)) = out else {
        let _ = s.write_all(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n").await;
        return;
    };
    if s.write_all(b"HTTP/1.1 200 Connection Established\r\n\r\n").await.is_err() {
        return;
    }
    let _ = tokio::io::copy_bidirectional(&mut s, &mut out).await;
}

// --- the transcript (FS-533)

fn text_of(content: &Value) -> String {
    match content {
        Value::String(s) => s.clone(),
        Value::Array(parts) => parts.iter().filter_map(|p| p["text"].as_str()).collect(),
        _ => String::new(),
    }
}

/// The system prompt and the prompt of a request's messages: its system messages, in order; one
/// `user` message alone as its text, more as a transcript.
pub fn prompt_of(messages: &[Value]) -> (String, String) {
    let system: Vec<String> = messages.iter().filter(|m| m["role"] == "system").map(|m| text_of(&m["content"])).collect();
    let turns: Vec<&Value> = messages.iter().filter(|m| m["role"] != "system").collect();
    if turns.len() == 1 && turns[0]["role"] == "user" {
        return (system.join("\n\n"), text_of(&turns[0]["content"]));
    }
    let mut names = HashMap::new();
    for m in &turns {
        for tc in m["tool_calls"].as_array().into_iter().flatten() {
            names.insert(tc["id"].as_str().unwrap_or_default().to_string(), tc["function"]["name"].as_str().unwrap_or_default().to_string());
        }
    }
    let mut out = vec![OPENING.to_string(), String::new()];
    for m in &turns {
        match m["role"].as_str() {
            Some("assistant") => {
                let mut body = text_of(&m["content"]);
                for tc in m["tool_calls"].as_array().into_iter().flatten() {
                    if !body.is_empty() {
                        body.push('\n');
                    }
                    let args = match &tc["function"]["arguments"] {
                        Value::String(s) => s.clone(),
                        Value::Null => "{}".into(),
                        v => v.to_string(),
                    };
                    body.push_str(&format!(
                        "<tool_call id=\"{}\" name=\"{}\">{}</tool_call>",
                        tc["id"].as_str().unwrap_or_default(),
                        tc["function"]["name"].as_str().unwrap_or_default(),
                        args
                    ));
                }
                out.extend(["<assistant>".to_string(), body, "</assistant>".into(), String::new()]);
            }
            Some("tool") => {
                let id = m["tool_call_id"].as_str().unwrap_or_default();
                let name = names.get(id).cloned().unwrap_or_default();
                out.extend([format!("<tool_result id=\"{id}\" name=\"{name}\">"), text_of(&m["content"]), "</tool_result>".into(), String::new()]);
            }
            _ => out.extend(["<user>".to_string(), text_of(&m["content"]), "</user>".into(), String::new()]),
        }
    }
    if turns.last().is_some_and(|m| m["role"] == "tool") {
        out.push(CLOSING.into());
    }
    let mut prompt = out.join("\n");
    while prompt.ends_with('\n') {
        prompt.pop();
    }
    prompt.push('\n');
    (system.join("\n\n"), prompt)
}

// --- the run

/// What the gateway learned from one `claude`, beside the chunks it wrote.
pub struct Exchange {
    /// The status the answer stands for: 200 for a result, Anthropic's last for an error, none for
    /// a `claude` that reached no request or ended mid-answer.
    pub status: Option<u16>,
    /// The structural fact of a failure, if one (FS-92, FS-538, FS-541).
    pub fact: Option<&'static str>,
    /// Whether any request reached Anthropic.
    pub connected: bool,
    /// The attempt ended while `claude` ran, and drome stopped it.
    pub closed: bool,
    /// What `claude` reported its run cost (FS-540).
    pub claude_cost: Option<f64>,
    /// Its `result` event, when it wrote one: where a window is read from (1.12, FS-611).
    pub result: Option<Value>,
}

/// A run's folders and files, removed when it is dropped.
pub struct Run {
    dir: PathBuf,
    work: PathBuf,
    env: Vec<(String, String)>,
    args: Vec<String>,
    prompt: String,
    call: String,
    d: Arc<Drome>,
}

impl Drop for Run {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.dir);
        self.d.claude_code.calls.lock().unwrap().remove(&self.call);
    }
}

/// The run folder of a call.
pub fn run_dir(d: &Drome, call: &str) -> PathBuf {
    d.state.join(LOGIN).join("run").join(call)
}

/// Prepares the run of `call` and checks the installed `claude`'s version (FS-539): its folders,
/// its system prompt and tools files, its arguments and environment. An error is why the
/// request is not sent, `policy`.
#[allow(clippy::too_many_arguments)]
pub async fn prepare(d: &Arc<Drome>, job: &str, call: &str, spec: &Value, request: &[u8], max_tokens: Option<u64>, labels: crate::labels::Labels, wait: Duration) -> Result<Run, String> {
    let body: Value = serde_json::from_slice(request).map_err(|e| format!("the request to Claude Code is not JSON: {e}"))?;
    let port = port(d).await?;
    let dir = run_dir(d, call);
    let _ = std::fs::remove_dir_all(&dir);
    let (work, home) = (dir.join("work"), dir.join("home"));
    let tmp = home.join("tmp");
    for f in [&work, &tmp] {
        std::fs::create_dir_all(f).map_err(|e| format!("the folders of claude's run could not be made: {e}"))?;
    }
    d.claude_code.calls.lock().unwrap().insert(
        call.to_string(),
        Arc::new(Call { job: job.to_string(), labels, inner: Mutex::new(CallInner::default()), late: tokio::sync::Notify::new(), recorded: tokio::sync::Notify::new() }),
    );
    let run_without_args = |args, env, prompt| Run { dir: dir.clone(), work: work.clone(), env, args, prompt, call: call.to_string(), d: d.clone() };
    let messages = body["messages"].as_array().cloned().unwrap_or_default();
    let (system, prompt) = prompt_of(&messages);
    let system_file = dir.join("system.txt");
    let mut env = vec![
        ("PATH".to_string(), std::env::var("PATH").unwrap_or_default()),
        ("HOME".into(), home.display().to_string()),
        ("TMPDIR".into(), tmp.display().to_string()),
        ("CLAUDE_CONFIG_DIR".into(), d.state.join(LOGIN).display().to_string()),
        ("ANTHROPIC_BASE_URL".into(), format!("http://127.0.0.1:{port}/claude-code/{call}/")),
        ("HTTPS_PROXY".into(), format!("http://{call}@127.0.0.1:{port}")),
        ("HTTP_PROXY".into(), format!("http://{call}@127.0.0.1:{port}")),
        ("CLAUDE_CODE_MAX_RETRIES".into(), "0".into()),
        ("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC".into(), "1".into()),
        ("ENABLE_TOOL_SEARCH".into(), "false".into()),
    ];
    if let Some(m) = max_tokens {
        env.push(("CLAUDE_CODE_MAX_OUTPUT_TOKENS".into(), m.to_string()));
    }
    // Made here, so that a failure below still removes it.
    let mut run = run_without_args(vec![], env, prompt);
    std::fs::write(&system_file, system.as_bytes()).map_err(|e| format!("the system prompt file could not be written: {e}"))?;
    let mut args: Vec<String> = vec![
        "-p".into(),
        "--model".into(),
        spec["model"].as_str().unwrap_or_default().into(),
        "--tools".into(),
        String::new(),
        "--system-prompt-file".into(),
        system_file.display().to_string(),
        "--setting-sources".into(),
        "local".into(),
        "--strict-mcp-config".into(),
        "--disable-slash-commands".into(),
        "--no-session-persistence".into(),
        "--output-format".into(),
        "stream-json".into(),
        "--verbose".into(),
        "--include-partial-messages".into(),
    ];
    let tools = body["tools"].as_array().cloned().unwrap_or_default();
    if !tools.is_empty() {
        let tools_file = dir.join("tools.json");
        std::fs::write(&tools_file, serde_json::to_vec(&tools).unwrap_or_default()).map_err(|e| format!("the tools file could not be written: {e}"))?;
        let exe = std::env::current_exe().map_err(|e| format!("drome's binary could not be found: {e}"))?;
        let config = json!({"mcpServers": {"drome": {"type": "stdio", "command": exe.display().to_string(), "args": ["claude-code-stub", tools_file.display().to_string()]}}});
        args.push("--mcp-config".into());
        args.push(config.to_string());
    }
    run.args = args;
    // The version, in the same environment (FS-539).
    let want = spec["claudeCode"]["version"].as_str().unwrap_or_default();
    let got = version(&run, wait).await?;
    if got != want {
        return Err(format!("the installed claude reports version {got}, and the Model declares version {want}: what Claude Code adds to a request changes with its version, so the request is not sent"));
    }
    Ok(run)
}

fn command(run: &Run, args: &[String]) -> tokio::process::Command {
    let mut c = tokio::process::Command::new("claude");
    c.args(args).env_clear().envs(run.env.iter().map(|(k, v)| (k, v))).current_dir(&run.work).process_group(0).kill_on_drop(true);
    c
}

/// `claude --version`'s first word.
async fn version(run: &Run, wait: Duration) -> Result<String, String> {
    let mut c = command(run, &["--version".to_string()]);
    c.stdin(std::process::Stdio::null()).stdout(std::process::Stdio::piped()).stderr(std::process::Stdio::piped());
    let child = c.spawn().map_err(|e| format!("claude could not be run from drome's PATH: {e}"))?;
    let out = tokio::time::timeout(wait, child.wait_with_output())
        .await
        .map_err(|_| format!("claude --version gave no answer in {} s", wait.as_secs_f64()))?
        .map_err(|e| format!("claude --version could not be read: {e}"))?;
    let text = String::from_utf8_lossy(&out.stdout);
    text.split_whitespace().next().map(str::to_string).ok_or_else(|| format!("claude --version reported no version: {}", String::from_utf8_lossy(&out.stderr).trim()))
}

/// Stops a `claude` and everything it started: SIGTERM to its group, SIGKILL 2 s later.
async fn stop(child: &mut tokio::process::Child) {
    if let Some(pid) = child.id() {
        unsafe {
            libc::kill(-(pid as i32), libc::SIGTERM);
        }
        if tokio::time::timeout(KILL_AFTER, child.wait()).await.is_err() {
            unsafe {
                libc::kill(-(pid as i32), libc::SIGKILL);
            }
            let _ = child.wait().await;
        }
        // Whatever of its group is left.
        unsafe {
            libc::kill(-(pid as i32), libc::SIGKILL);
        }
    }
}

/// One OpenAI chunk, as server-sent-event bytes.
fn chunk(call: &str, model: &str, delta: Value, finish: Option<&str>) -> Vec<u8> {
    let c = json!({"id": call, "object": "chat.completion.chunk", "model": model, "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]});
    format!("data: {c}\n\n").into_bytes()
}

/// Writes `bytes` as the response's next bytes: to the wire file, the record, and the stream.
fn emit(bytes: &[u8], wire_file: &mut std::fs::File, wire: &mut Vec<u8>, stream: &mut Stream) -> Result<(), std::io::Error> {
    wire_file.write_all(bytes)?;
    wire.extend_from_slice(bytes);
    stream.feed(bytes);
    Ok(())
}

/// A tool call of Claude's as it streams: its id, its name and its arguments' text.
#[derive(Default)]
struct Use {
    id: String,
    name: String,
    args: String,
}

/// Runs `claude` for the request and writes its answer as OpenAI chunks (FS-532 to FS-541).
#[allow(clippy::too_many_arguments)]
pub async fn exchange(
    run: Run,
    asked: &str,
    wait: Duration,
    ended: impl std::future::Future<Output = ()>,
    wire_file: &mut std::fs::File,
    wire: &mut Vec<u8>,
    stream: &mut Stream,
) -> Result<Exchange, std::io::Error> {
    let call_state = run.d.claude_code.call(&run.call);
    let mut c = command(&run, &run.args);
    c.stdin(std::process::Stdio::piped()).stdout(std::process::Stdio::piped()).stderr(std::process::Stdio::piped());
    let mut out = Exchange { status: None, fact: None, connected: false, closed: false, claude_cost: None, result: None };
    let mut child = match c.spawn() {
        Ok(ch) => ch,
        Err(e) => {
            stream.error = Some(json!(format!("claude could not be run: {e}")));
            out.fact = Some(crate::gateway::NOT_SENT);
            return Ok(out);
        }
    };
    if let Some(mut stdin) = child.stdin.take() {
        let prompt = run.prompt.clone();
        tokio::spawn(async move {
            let _ = stdin.write_all(prompt.as_bytes()).await;
            let _ = stdin.shutdown().await;
        });
    }
    let stderr = child.stderr.take();
    let err_tail = Arc::new(Mutex::new(Vec::<u8>::new()));
    if let Some(mut e) = stderr {
        let tail = err_tail.clone();
        tokio::spawn(async move {
            let mut buf = [0u8; 4096];
            while let Ok(n) = e.read(&mut buf).await {
                if n == 0 {
                    break;
                }
                let mut t = tail.lock().unwrap();
                t.extend_from_slice(&buf[..n]);
                let len = t.len();
                if len > 4000 {
                    t.drain(..len - 4000);
                }
            }
        });
    }
    let mut lines = BufReader::new(child.stdout.take().expect("piped")).lines();
    tokio::pin!(ended);
    let mut uses: std::collections::BTreeMap<u64, Use> = Default::default();
    let mut text_seen = false;
    let mut tool_use = false;
    let mut result: Option<Value> = None;
    loop {
        let line = tokio::select! {
            l = tokio::time::timeout(wait, lines.next_line()) => l,
            _ = &mut ended => {
                out.closed = true;
                stream.error = Some(json!(crate::gateway::CLOSED_BY_DROME));
                break;
            }
        };
        let line = match line {
            Ok(Ok(Some(l))) => l,
            Ok(Ok(None)) | Ok(Err(_)) => break,
            Err(_) => {
                stream.error = Some(json!(format!("claude wrote nothing for {} s", wait.as_secs_f64())));
                out.fact = Some("timed out");
                break;
            }
        };
        let Ok(ev) = serde_json::from_str::<Value>(&line) else { continue };
        match ev["type"].as_str() {
            Some("stream_event") => {
                let e = &ev["event"];
                match e["type"].as_str() {
                    Some("message_start") => uses.clear(),
                    Some("content_block_start") if e["content_block"]["type"] == "tool_use" => {
                        let b = &e["content_block"];
                        uses.insert(
                            e["index"].as_u64().unwrap_or(uses.len() as u64),
                            Use { id: b["id"].as_str().unwrap_or_default().into(), name: b["name"].as_str().unwrap_or_default().into(), args: String::new() },
                        );
                    }
                    Some("content_block_delta") => {
                        let delta = &e["delta"];
                        if delta["type"] == "text_delta" {
                            if let Some(t) = delta["text"].as_str().filter(|t| !t.is_empty()) {
                                text_seen = true;
                                emit(&chunk(&run.call, asked, json!({"content": t}), None), wire_file, wire, stream)?;
                            }
                        } else if delta["type"] == "input_json_delta" {
                            if let Some(u) = uses.get_mut(&e["index"].as_u64().unwrap_or(0)) {
                                u.args.push_str(delta["partial_json"].as_str().unwrap_or_default());
                            }
                        }
                    }
                    Some("message_delta") if e["delta"]["stop_reason"] == "tool_use" && !uses.is_empty() => {
                        tool_use = true;
                        break;
                    }
                    _ => {}
                }
            }
            Some("assistant") => {
                let content = ev["message"]["content"].as_array().cloned().unwrap_or_default();
                let calls: Vec<&Value> = content.iter().filter(|b| b["type"] == "tool_use").collect();
                if !calls.is_empty() {
                    if uses.is_empty() {
                        for (i, b) in calls.iter().enumerate() {
                            uses.insert(i as u64, Use { id: b["id"].as_str().unwrap_or_default().into(), name: b["name"].as_str().unwrap_or_default().into(), args: b["input"].to_string() });
                        }
                    }
                    tool_use = true;
                    break;
                }
                if !text_seen {
                    let t: String = content.iter().filter(|b| b["type"] == "text").filter_map(|b| b["text"].as_str()).collect();
                    if !t.is_empty() {
                        text_seen = true;
                        emit(&chunk(&run.call, asked, json!({"content": t}), None), wire_file, wire, stream)?;
                    }
                }
            }
            Some("result") => {
                result = Some(ev);
                break;
            }
            _ => {}
        }
    }
    let state = call_state.as_ref();
    if let Some(s) = state {
        s.inner.lock().unwrap().done = true;
    }
    if tool_use {
        // Time for the stub to answer a call claude makes on it, and no more: a request it sends
        // Anthropic meanwhile is held back, and ends the wait.
        let late = state.map(|s| s.late.notified());
        tokio::select! {
            _ = child.wait() => {}
            _ = tokio::time::sleep(AFTER_TOOL_USE) => {}
            _ = async { match late { Some(n) => n.await, None => std::future::pending().await } } => {}
        }
    } else if result.is_some() {
        let _ = tokio::time::timeout(Duration::from_secs(5), child.wait()).await;
    }
    stop(&mut child).await;
    // Every request claude made is recorded before its answer is read from the records.
    if let Some(s) = state {
        let _ = tokio::time::timeout(Duration::from_secs(10), async {
            loop {
                let wait = s.recorded.notified();
                if s.inner.lock().unwrap().inflight == 0 {
                    break;
                }
                wait.await;
            }
        })
        .await;
    }

    let (n, last, counted) = match state {
        Some(s) => {
            let i = s.inner.lock().unwrap();
            (i.n, i.last.clone(), i.counted.then_some((i.tokens_in, i.tokens_out)))
        }
        None => (0, None, None),
    };
    out.connected = n > 0;
    let usage_chunk = |counted: Option<(u64, u64)>, reported: &Value| {
        let (i, o) = counted.unwrap_or_else(|| {
            let u = &reported["usage"];
            let i = ["input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"].iter().map(|k| u[*k].as_u64().unwrap_or(0)).sum();
            (i, u["output_tokens"].as_u64().unwrap_or(0))
        });
        let c = json!({"id": run.call, "object": "chat.completion.chunk", "model": asked, "choices": [], "usage": {"prompt_tokens": i, "completion_tokens": o, "total_tokens": i + o}});
        format!("data: {c}\n\n").into_bytes()
    };
    if tool_use {
        let calls: Vec<Value> = uses
            .values()
            .enumerate()
            .map(|(i, u)| {
                let name = u.name.strip_prefix(TOOL_PREFIX).unwrap_or(&u.name);
                let args = if u.args.trim().is_empty() { "{}".to_string() } else { u.args.clone() };
                json!({"index": i, "id": u.id, "type": "function", "function": {"name": name, "arguments": args}})
            })
            .collect();
        emit(&chunk(&run.call, asked, json!({"tool_calls": calls}), None), wire_file, wire, stream)?;
        emit(&chunk(&run.call, asked, json!({}), Some("tool_calls")), wire_file, wire, stream)?;
        emit(&usage_chunk(counted, &Value::Null), wire_file, wire, stream)?;
        emit(b"data: [DONE]\n\n", wire_file, wire, stream)?;
        out.status = Some(200);
        return Ok(out);
    }
    let Some(result) = result else {
        if !out.closed && out.fact.is_none() {
            // claude ended before its result: what it wrote is a cut-off response (FS-541).
            let status = child.try_wait().ok().flatten().map(|s| s.to_string()).unwrap_or_else(|| "stopped".into());
            let tail = String::from_utf8_lossy(&err_tail.lock().unwrap()).trim().to_string();
            stream.error = Some(json!(format!("claude ended before its result ({status}){}", if tail.is_empty() { String::new() } else { format!(": {tail}") })));
            out.fact = Some("dropped the connection");
        }
        return Ok(out);
    };
    out.claude_cost = result["total_cost_usd"].as_f64();
    out.result = Some(result.clone());
    if result["is_error"].as_bool() == Some(true) {
        // Classed by what Anthropic answered its last request (FS-538).
        let said = result["result"].as_str().map(str::to_string).unwrap_or_else(|| result["result"].to_string());
        match last {
            Some((s, message)) if s >= 400 => {
                out.status = Some(s);
                let too_long = s == 400 && message.to_ascii_lowercase().contains("prompt is too long");
                stream.error = Some(if too_long {
                    json!({"code": "context_length_exceeded", "message": message, "status": s})
                } else {
                    json!({"message": message, "status": s, "claude": said})
                });
            }
            Some((s, _)) => {
                out.status = Some(s);
                stream.error = Some(json!({"message": said, "status": s}));
            }
            None => {
                stream.error = Some(json!(format!("claude reported an error before any request reached Anthropic: {said}")));
                out.fact = Some(crate::gateway::NOT_SENT);
            }
        }
        return Ok(out);
    }
    let finish = if result["stop_reason"] == "max_tokens" { "length" } else { "stop" };
    if !text_seen {
        if let Some(t) = result["result"].as_str().filter(|t| !t.is_empty()) {
            emit(&chunk(&run.call, asked, json!({"content": t}), None), wire_file, wire, stream)?;
        }
    }
    emit(&chunk(&run.call, asked, json!({}), Some(finish)), wire_file, wire, stream)?;
    emit(&usage_chunk(counted, &result), wire_file, wire, stream)?;
    emit(b"data: [DONE]\n\n", wire_file, wire, stream)?;
    out.status = Some(200);
    Ok(out)
}

// --- the stub (FS-537)

/// `drome claude-code-stub <tools.json>`: an MCP server over stdio listing the request's tools,
/// each `tools/call` answered with an error, nothing run.
pub fn stub(args: &[String]) -> std::process::ExitCode {
    use std::io::BufRead as _;
    let Some(path) = args.first() else {
        eprintln!("usage: drome claude-code-stub <tools.json>");
        return std::process::ExitCode::from(2);
    };
    let tools: Vec<Value> = std::fs::read(Path::new(path)).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
    let listed: Vec<Value> = tools
        .iter()
        .map(|t| {
            let f = if t["function"].is_object() { &t["function"] } else { t };
            json!({"name": f["name"], "description": f["description"].as_str().unwrap_or_default(), "inputSchema": if f["parameters"].is_object() { f["parameters"].clone() } else { json!({"type": "object"}) }})
        })
        .collect();
    let stdin = std::io::stdin();
    let mut stdout = std::io::stdout();
    for line in stdin.lock().lines() {
        let Ok(line) = line else { break };
        let Ok(msg) = serde_json::from_str::<Value>(&line) else { continue };
        let Some(id) = msg.get("id").cloned() else { continue };
        let result = match msg["method"].as_str() {
            Some("initialize") => json!({"result": {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "drome", "version": env!("CARGO_PKG_VERSION")}}}),
            Some("tools/list") => json!({"result": {"tools": listed}}),
            Some("tools/call") => json!({"result": {"isError": true, "content": [{"type": "text", "text": "drome makes this call itself, once this message is answered; it is not run here"}]}}),
            Some("ping") => json!({"result": {}}),
            _ => json!({"error": {"code": -32601, "message": "method not found"}}),
        };
        let mut reply = json!({"jsonrpc": "2.0", "id": id});
        for (k, v) in result.as_object().unwrap() {
            reply[k] = v.clone();
        }
        if writeln!(stdout, "{reply}").and_then(|_| stdout.flush()).is_err() {
            break;
        }
    }
    std::process::ExitCode::SUCCESS
}

#[cfg(test)]
mod tests {
    use super::*;

    fn user(t: &str) -> Value {
        json!({"role": "user", "content": t})
    }

    #[test]
    fn one_user_message_is_its_text_and_the_system_message_apart() {
        let (s, p) = prompt_of(&[json!({"role": "system", "content": "be brief"}), user("the task")]);
        assert_eq!(s, "be brief");
        assert_eq!(p, "the task");
    }

    #[test]
    fn a_conversation_is_a_transcript_in_order_with_its_lines() {
        let msgs = [
            json!({"role": "system", "content": "sys"}),
            user("the task"),
            json!({"role": "assistant", "content": null, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "probe-reads", "arguments": "{\"q\":1}"}}]}),
            json!({"role": "tool", "tool_call_id": "c1", "content": "R"}),
        ];
        let (_, p) = prompt_of(&msgs);
        let at = |s: &str| p.find(s).unwrap_or_else(|| panic!("{s} not in {p}"));
        assert!(p.starts_with(OPENING));
        assert!(at("<user>\nthe task\n</user>") < at("<tool_call id=\"c1\" name=\"probe-reads\">{\"q\":1}</tool_call>"));
        assert!(at("</tool_call>") < at("<tool_result id=\"c1\" name=\"probe-reads\">\nR\n</tool_result>"));
        assert!(p.trim_end().ends_with(CLOSING));
    }

    #[test]
    fn a_transcript_ending_with_the_user_has_no_closing_line() {
        let (_, p) = prompt_of(&[user("a"), json!({"role": "assistant", "content": "b"}), user("c")]);
        assert!(!p.contains(CLOSING));
        assert!(p.contains("<assistant>\nb\n</assistant>"));
    }

    #[test]
    fn credentials_are_redacted_and_nothing_else() {
        let req = b"POST /v1/messages HTTP/1.1\r\nAuthorization: Bearer T\r\nx-api-key: K\r\nCookie: c=1\r\nX-Other: v\r\n\r\nAuthorization: Bearer T";
        let r = String::from_utf8(redact(req)).unwrap();
        assert!(r.contains("Authorization: <redacted>\r\n") && r.contains("x-api-key: <redacted>\r\n") && r.contains("Cookie: <redacted>\r\n"));
        assert!(r.contains("X-Other: v\r\n"));
        assert!(r.ends_with("\r\n\r\nAuthorization: Bearer T"), "the body is untouched");
    }

    #[test]
    fn a_route_names_its_call_and_the_path_past_it() {
        assert_eq!(route("/claude-code/a1-c1/v1/messages?beta=true"), Some(("a1-c1".into(), "/v1/messages?beta=true".into())));
        assert_eq!(route("http://127.0.0.1:9/claude-code/a1-c1/api/hello"), Some(("a1-c1".into(), "/api/hello".into())));
        assert_eq!(route("/v1/messages"), None);
    }

    #[test]
    fn the_request_sent_on_has_anthropics_host_its_length_and_no_hop_headers() {
        let head = parse_head(b"POST /claude-code/c/v1/messages HTTP/1.1\r\nHost: 127.0.0.1:5\r\nProxy-Authorization: Basic x\r\nConnection: keep-alive\r\nTransfer-Encoding: chunked\r\nAuthorization: Bearer T\r\n\r\n").unwrap();
        let up = Upstream::parse("https://api.anthropic.com").unwrap();
        let out = String::from_utf8(upstream_request(&head, "/v1/messages", b"{}", &up)).unwrap();
        assert!(out.starts_with("POST /v1/messages HTTP/1.1\r\nHost: api.anthropic.com\r\nAuthorization: Bearer T\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}"), "{out}");
    }

    #[test]
    fn usage_adds_cache_writes_and_reads_to_input_and_takes_the_last_output() {
        let body = "event: message_start\ndata: {\"type\":\"message_start\",\"message\":{\"usage\":{\"input_tokens\":100,\"cache_creation_input_tokens\":50,\"cache_read_input_tokens\":30,\"output_tokens\":1}}}\n\nevent: message_delta\ndata: {\"type\":\"message_delta\",\"usage\":{\"output_tokens\":20}}\n\n";
        let raw = format!("HTTP/1.1 200 OK\r\nContent-Length: {}\r\n\r\n{body}", body.len());
        let p = Parsed::of(raw.as_bytes());
        assert_eq!(p.status, Some(200));
        assert_eq!(p.usage(), Some((180, 20)));
    }

    #[test]
    fn a_chunked_body_is_read_whole() {
        assert_eq!(dechunk(b"3\r\nabc\r\n2\r\nde\r\n0\r\n\r\n"), b"abcde");
    }

    #[test]
    fn an_upstream_is_its_scheme_host_and_port() {
        assert_eq!(Upstream::parse("http://127.0.0.1:8080"), Some(Upstream { tls: false, host: "127.0.0.1".into(), port: 8080 }));
        assert_eq!(Upstream::parse("https://api.anthropic.com/"), Some(Upstream { tls: true, host: "api.anthropic.com".into(), port: 443 }));
        assert_eq!(Upstream::parse("ftp://x"), None);
    }
}
