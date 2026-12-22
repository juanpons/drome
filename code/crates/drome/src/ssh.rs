// SPDX-License-Identifier: Apache-2.0

//! drome's ssh Tool (ARCHITECTURE.md, "drome's API, from area 1.14"; FS-646 to FS-655): a Tool whose
//! `endpoint` is `drome:ssh` runs one command on a host its manifest lists and pins, logged in with
//! the private key its credential holds.
//!
//! - **Where it runs** (OQ-63, 1a): drome's own binary serves it, `drome tool ssh`, an MCP server
//!   over Streamable HTTP on a loopback port, started by drome at its first call and kept while
//!   drome runs (it ends with drome). The proxy calls it as any `mcp://` Tool, so intents,
//!   approvals, labels and settlements are area 1.2's. With each call travel the version's hosts
//!   and timeout, in the request's `_meta` as `drome/ssh`, and the credential's value, base64 in
//!   `Authorization`, as a credential travels (FS-58): in no message, so in no detail.
//! - **A call**, `{"host", "command", "stdin"?}`: a host the version does not list is refused
//!   `host-not-listed` before any connection (FS-647); a host presenting a key other than its
//!   pinned one, `host-key-mismatch` before authenticating (FS-648); a key it does not accept, or
//!   none, `login-refused` (FS-649). The command runs in one exec channel, `stdin` written and
//!   closed; its result is `{"exitStatus", "stdout", "stderr", "stdoutOmitted", "stderrOmitted"}`,
//!   each stream its first 1 MiB (FS-650). A non-zero exit is a result, not an error.
//! - **The timeout** (FS-651): at `timeoutSeconds` (300 by default) the channel is sent `TERM` and
//!   closed, then the session, and the result is an error `timed out` with what was written.
use std::sync::Arc;
use std::time::Duration;

use base64::Engine;
use serde_json::{Value, json};

/// The most of each stream a result holds (FS-650).
pub const CUT: usize = 1 << 20;
/// The tool's name on its server.
const NAME: &str = "ssh";
/// What `_meta` carries the version's hosts and timeout under.
pub const META: &str = "drome/ssh";
/// How long a connection and its login may take.
const CONNECT_WAIT: Duration = Duration::from_secs(30);

// --- drome's side: the server's process, and what a call carries to it

static SERVER: tokio::sync::Mutex<Option<(tokio::process::Child, u16)>> = tokio::sync::Mutex::const_new(None);

/// The endpoint of drome's ssh server, started now if it is not running.
pub async fn endpoint() -> Result<String, String> {
    let mut slot = SERVER.lock().await;
    if let Some((child, port)) = slot.as_mut() {
        if child.try_wait().ok().flatten().is_none() {
            return Ok(format!("mcp://127.0.0.1:{port}/mcp"));
        }
    }
    let exe = std::env::current_exe().map_err(|e| format!("drome's own binary: {e}"))?;
    let mut cmd = tokio::process::Command::new(exe);
    cmd.args(["tool", "ssh"]).stdin(std::process::Stdio::null()).stdout(std::process::Stdio::piped()).kill_on_drop(true);
    // It ends with drome, however drome ends.
    unsafe {
        cmd.pre_exec(|| {
            libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGTERM);
            Ok(())
        });
    }
    let mut child = cmd.spawn().map_err(|e| format!("drome tool ssh did not start: {e}"))?;
    let stdout = child.stdout.take().ok_or("drome tool ssh has no stdout")?;
    let mut lines = tokio::io::AsyncBufReadExt::lines(tokio::io::BufReader::new(stdout));
    let line = tokio::time::timeout(Duration::from_secs(10), lines.next_line())
        .await
        .map_err(|_| "drome tool ssh said nothing in 10 s".to_string())?
        .map_err(|e| e.to_string())?
        .ok_or("drome tool ssh ended before it said its port")?;
    let port = serde_json::from_str::<Value>(&line).ok().and_then(|v| v["port"].as_u64()).ok_or_else(|| format!("drome tool ssh said {line}"))? as u16;
    *slot = Some((child, port));
    Ok(format!("mcp://127.0.0.1:{port}/mcp"))
}

/// What a call's `_meta` carries of the version: its hosts and its timeout.
pub fn meta(spec: &Value) -> Value {
    json!({META: {"hosts": spec["ssh"]["hosts"].clone(), "timeoutSeconds": spec["timeoutSeconds"].clone()}})
}

/// The credential's value as it travels to the server: base64, since a header holds one line.
pub fn travelling(value: &str) -> String {
    base64::engine::general_purpose::STANDARD.encode(value)
}

/// How long the proxy waits for the server's answer: the command's timeout, and time to connect.
pub fn wait(spec: &Value) -> Duration {
    crate::gateway::timeout_of(spec) + CONNECT_WAIT + Duration::from_secs(15)
}

// --- the server, `drome tool ssh`

/// `drome tool ssh`: serves until drome ends, after printing `{"port": n}`.
pub fn serve_main() -> std::process::ExitCode {
    let runtime = tokio::runtime::Runtime::new().expect("a runtime starts");
    match runtime.block_on(serve()) {
        Ok(()) => std::process::ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("drome tool ssh: {e}");
            std::process::ExitCode::FAILURE
        }
    }
}

async fn serve() -> Result<(), String> {
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.map_err(|e| e.to_string())?;
    let port = listener.local_addr().map_err(|e| e.to_string())?.port();
    println!("{}", json!({"port": port}));
    use std::io::Write;
    let _ = std::io::stdout().flush();
    let app = axum::Router::new().route("/mcp", axum::routing::post(rpc));
    axum::serve(listener, app).await.map_err(|e| e.to_string())
}

async fn rpc(headers: axum::http::HeaderMap, body: bytes::Bytes) -> axum::response::Response {
    use axum::response::IntoResponse;
    let Ok(message) = serde_json::from_slice::<Value>(&body) else {
        return (axum::http::StatusCode::BAD_REQUEST, "not JSON").into_response();
    };
    let id = message.get("id").cloned();
    let result = match message["method"].as_str().unwrap_or_default() {
        "initialize" => json!({
            "protocolVersion": crate::mcp::PROTOCOL,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "drome-ssh", "version": env!("CARGO_PKG_VERSION")},
        }),
        "tools/list" => json!({"tools": [{"name": NAME, "description": "drome's ssh Tool", "inputSchema": {"type": "object"}}]}),
        "tools/call" => {
            let credential = headers
                .get("Authorization")
                .and_then(|v| v.to_str().ok())
                .and_then(|v| v.strip_prefix("Bearer "))
                .and_then(|v| base64::engine::general_purpose::STANDARD.decode(v).ok())
                .and_then(|v| String::from_utf8(v).ok());
            let params = &message["params"];
            call(&params["arguments"], &params["_meta"][META], credential.as_deref()).await
        }
        _ if id.is_none() => return axum::http::StatusCode::ACCEPTED.into_response(),
        "ping" => json!({}),
        other => {
            return axum::Json(json!({"jsonrpc": "2.0", "id": id, "error": {"code": -32601, "message": format!("no method {other}")}})).into_response();
        }
    };
    let mut response = axum::Json(json!({"jsonrpc": "2.0", "id": id, "result": result})).into_response();
    response.headers_mut().insert("Mcp-Session-Id", axum::http::HeaderValue::from_static("drome-ssh"));
    response
}

/// An error result naming its code.
fn error(code: &str, reason: String, extra: Value) -> Value {
    let mut body = json!({"error": code, "reason": format!("{code}: {reason}")});
    if let (Some(b), Some(e)) = (body.as_object_mut(), extra.as_object()) {
        b.extend(e.clone());
    }
    json!({"content": [{"type": "text", "text": body.to_string()}], "structuredContent": body, "isError": true})
}

fn result(body: Value) -> Value {
    json!({"content": [{"type": "text", "text": body.to_string()}], "structuredContent": body, "isError": false})
}

/// A stream as a result holds it: its first CUT bytes, and how many were left out.
pub fn cut(bytes: &[u8], total: u64) -> (String, u64) {
    let kept = &bytes[..bytes.len().min(CUT)];
    (String::from_utf8_lossy(kept).into_owned(), total.saturating_sub(kept.len() as u64))
}

/// What a stream gathers: its first CUT bytes, and how many it saw.
#[derive(Default)]
struct Stream {
    kept: Vec<u8>,
    total: u64,
}

impl Stream {
    fn push(&mut self, data: &[u8]) {
        self.total += data.len() as u64;
        let room = CUT.saturating_sub(self.kept.len());
        self.kept.extend_from_slice(&data[..data.len().min(room)]);
    }

    fn cut(&self) -> (String, u64) {
        cut(&self.kept, self.total)
    }
}

struct Pinned {
    key: russh::keys::PublicKey,
    presented: Option<String>,
}

impl russh::client::Handler for Pinned {
    type Error = russh::Error;

    async fn check_server_key(&mut self, server_public_key: &russh::keys::PublicKeyOrCertificate) -> Result<bool, Self::Error> {
        // A certificate is no key the Tool pins.
        let russh::keys::PublicKeyOrCertificate::PublicKey { key, .. } = server_public_key else {
            self.presented = Some("a certificate".into());
            return Ok(false);
        };
        let same = key.key_data() == self.key.key_data();
        if !same {
            self.presented = key.to_openssh().ok();
        }
        Ok(same)
    }
}

/// One call, as the server makes it.
async fn call(arguments: &Value, version: &Value, credential: Option<&str>) -> Value {
    let host_name = arguments["host"].as_str().unwrap_or_default();
    let Some(command) = arguments["command"].as_str() else {
        return error("bad-arguments", "a call names a command".into(), json!({}));
    };
    let hosts = version["hosts"].as_array().cloned().unwrap_or_default();
    // A host the version does not list is refused before any connection (FS-647).
    let Some(host) = hosts.iter().find(|h| h["name"] == host_name) else {
        let listed: Vec<&str> = hosts.iter().filter_map(|h| h["name"].as_str()).collect();
        return error("host-not-listed", format!("{host_name} is not a host this Tool lists ({})", listed.join(", ")), json!({"host": host_name}));
    };
    let timeout = Duration::from_secs_f64(version["timeoutSeconds"].as_f64().filter(|t| *t > 0.0).unwrap_or(300.0));
    let stdin = arguments["stdin"].as_str().map(str::to_string);
    run(host, command, stdin.as_deref(), credential, timeout).await
}

async fn run(host: &Value, command: &str, stdin: Option<&str>, credential: Option<&str>, timeout: Duration) -> Value {
    let name = host["name"].as_str().unwrap_or_default();
    let address = host["address"].as_str().unwrap_or_default();
    let port = host["port"].as_u64().unwrap_or(22) as u16;
    let user = host["user"].as_str().unwrap_or_default();
    let pinned = match russh::keys::PublicKey::from_openssh(host["hostKey"].as_str().unwrap_or_default()) {
        Ok(k) => k,
        Err(e) => return error("host-key-mismatch", format!("the key the Tool pins for {name} cannot be read: {e}"), json!({"host": name})),
    };
    // No key, or one that is not a private key, logs in to nothing (FS-649).
    let Some(text) = credential else {
        return error("login-refused", format!("the Tool names no credential, so there is no key to log in to {name} with"), json!({"host": name}));
    };
    let key = match russh::keys::decode_secret_key(text, None) {
        Ok(k) => k,
        Err(_) => return error("login-refused", format!("the credential holds no private key drome can log in to {name} with"), json!({"host": name})),
    };
    let config = Arc::new(russh::client::Config { inactivity_timeout: None, ..Default::default() });
    let handler = Pinned { key: pinned, presented: None };
    let connected = tokio::time::timeout(CONNECT_WAIT, connect(config, (address, port), handler)).await;
    let mut session = match connected {
        Err(_) => return error("connection-failed", format!("{name} ({address}:{port}) answered nothing in {} s", CONNECT_WAIT.as_secs()), json!({"host": name})),
        Ok(Err(Connect::Mismatch(presented))) => {
            return error(
                "host-key-mismatch",
                format!("{name} presented a key other than the one the Tool pins for it{}: no command is sent", presented.map(|p| format!(" ({p})")).unwrap_or_default()),
                json!({"host": name}),
            );
        }
        Ok(Err(Connect::Failed(e))) => return error("connection-failed", format!("{name} ({address}:{port}): {e}"), json!({"host": name})),
        Ok(Ok(s)) => s,
    };
    let hash = session.best_supported_rsa_hash().await.ok().flatten().flatten();
    let auth = tokio::time::timeout(CONNECT_WAIT, session.authenticate_publickey(user, russh::keys::PrivateKeyWithHashAlg::new(Arc::new(key), hash))).await;
    match auth {
        Ok(Ok(r)) if r.success() => {}
        Ok(Ok(_)) => return error("login-refused", format!("{name} does not accept the credential's key for {user}"), json!({"host": name})),
        Ok(Err(e)) => return error("login-refused", format!("{name} refused the login as {user}: {e}"), json!({"host": name})),
        Err(_) => return error("login-refused", format!("{name} did not answer the login in {} s", CONNECT_WAIT.as_secs()), json!({"host": name})),
    }
    let mut channel = match session.channel_open_session().await {
        Ok(c) => c,
        Err(e) => return error("connection-failed", format!("{name}: no session: {e}"), json!({"host": name})),
    };
    if let Err(e) = channel.exec(true, command).await {
        return error("connection-failed", format!("{name}: the command was not taken: {e}"), json!({"host": name}));
    }
    if let Some(input) = stdin {
        let _ = channel.data(input.as_bytes()).await;
    }
    let _ = channel.eof().await;
    let (mut out, mut err) = (Stream::default(), Stream::default());
    let mut status: Option<u32> = None;
    let deadline = tokio::time::Instant::now() + timeout;
    let timed_out = loop {
        match tokio::time::timeout_at(deadline, channel.wait()).await {
            Err(_) => break true,
            Ok(None) => break false,
            Ok(Some(russh::ChannelMsg::Data { data })) => out.push(&data),
            Ok(Some(russh::ChannelMsg::ExtendedData { data, ext: 1 })) => err.push(&data),
            Ok(Some(russh::ChannelMsg::ExitStatus { exit_status })) => status = Some(exit_status),
            Ok(Some(russh::ChannelMsg::Close)) => break false,
            Ok(Some(_)) => {}
        }
    };
    let (stdout, stdout_omitted) = out.cut();
    let (stderr, stderr_omitted) = err.cut();
    let written = json!({"host": name, "stdout": stdout, "stderr": stderr, "stdoutOmitted": stdout_omitted, "stderrOmitted": stderr_omitted});
    if timed_out {
        // Ended on its host: TERM, the channel closed, then the session (FS-651).
        let _ = channel.signal(russh::Sig::TERM).await;
        let _ = channel.close().await;
        let _ = session.disconnect(russh::Disconnect::ByApplication, "timed out", "en").await;
        return error("timed out", format!("the command ran past the Tool's timeout of {} s on {name}, and was ended", timeout.as_secs_f64()), written);
    }
    let _ = session.disconnect(russh::Disconnect::ByApplication, "", "en").await;
    let mut body = written;
    body["exitStatus"] = json!(status);
    result(body)
}

enum Connect {
    Mismatch(Option<String>),
    Failed(String),
}

/// Connects, telling a key other than the pinned one apart from any other failure: the handler is
/// gone once the connection fails, so a mismatch is noted where this can read it.
async fn connect(config: Arc<russh::client::Config>, addr: (&str, u16), handler: Pinned) -> Result<russh::client::Handle<Watching>, Connect> {
    let stream = tokio::net::TcpStream::connect(addr).await.map_err(|e| Connect::Failed(e.to_string()))?;
    let presented = Arc::new(std::sync::Mutex::new(None::<Option<String>>));
    let watching = Watching { inner: handler, seen: presented.clone() };
    match russh::client::connect_stream(config, stream, watching).await {
        Ok(h) => Ok(h),
        Err(e) => match presented.lock().unwrap().take() {
            Some(key) => Err(Connect::Mismatch(key)),
            None => Err(Connect::Failed(e.to_string())),
        },
    }
}

/// The pinning handler, watched.
struct Watching {
    inner: Pinned,
    seen: Arc<std::sync::Mutex<Option<Option<String>>>>,
}

impl russh::client::Handler for Watching {
    type Error = russh::Error;

    async fn check_server_key(&mut self, server_public_key: &russh::keys::PublicKeyOrCertificate) -> Result<bool, Self::Error> {
        let same = self.inner.check_server_key(server_public_key).await?;
        if !same {
            *self.seen.lock().unwrap() = Some(self.inner.presented.clone());
        }
        Ok(same)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_stream_keeps_its_first_mib_and_counts_the_rest() {
        let mut s = Stream::default();
        for _ in 0..3 {
            s.push(&vec![0u8; CUT]);
        }
        let (text, omitted) = s.cut();
        assert_eq!(text.len(), CUT);
        assert_eq!(omitted, 2 * CUT as u64);
        let mut s = Stream::default();
        s.push(b"hello\ndone\n");
        assert_eq!(s.cut(), ("hello\ndone\n".to_string(), 0));
    }

    #[test]
    fn the_key_travels_on_one_line() {
        let key = "-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----\n";
        let t = travelling(key);
        assert!(!t.contains('\n'));
        assert_eq!(base64::engine::general_purpose::STANDARD.decode(t).unwrap(), key.as_bytes());
    }

    #[tokio::test]
    async fn a_host_not_listed_is_refused_before_anything() {
        let version = json!({"hosts": [{"name": "h1", "address": "127.0.0.1", "port": 1, "user": "t", "hostKey": "ssh-ed25519 AAAA"}]});
        let got = call(&json!({"host": "h2", "command": "id"}), &version, None).await;
        assert_eq!(got["isError"], true);
        assert_eq!(got["structuredContent"]["error"], "host-not-listed");
    }
}
