// SPDX-License-Identifier: Apache-2.0

//! drome's agent loop, the one executable in an agent's execution unit (FS-48).
//!
//! It speaks the unit protocol (ARCHITECTURE.md, "The unit protocol") over the attempt's socket
//! at /run/drome/drome.sock, with the token in /run/drome/token, and does nothing else: it asks
//! drome for the next model response, has drome make each tool call that response holds, one at
//! a time and in order, and hands over the final answer as the attempt's output. It never
//! supplies arguments, builds a request or decides what an ending means; those are drome's.
//!
//! `drome-loop pause` does nothing until it is killed: the init process of a sandbox unit, whose
//! work is the execs drome starts in it. `drome-loop read <path>` and `drome-loop write <path>`
//! are two of those execs, drome's own: a named output taken from its file, and a last one put
//! back there (areas 2.6 and 2.7).
use std::io::{Read, Write};
use std::os::unix::net::UnixStream;
use std::process::exit;

use serde_json::{Value, json};

mod http;

const SOCKET: &str = "/run/drome/drome.sock";
const TOKEN: &str = "/run/drome/token";

fn main() {
    let args: Vec<String> = std::env::args().collect();
    match args.get(1).map(String::as_str) {
        Some("pause") => loop {
            std::thread::park();
        },
        Some("read") => exit(read_file(args.get(2).map(String::as_str).unwrap_or_default())),
        Some("write") => exit(write_file(args.get(2).map(String::as_str).unwrap_or_default())),
        _ => {}
    }
    eprintln!("drome-loop: started");
    let socket = std::env::var("DROME_SOCKET").unwrap_or_else(|_| SOCKET.into());
    let token = match std::fs::read_to_string(std::env::var("DROME_TOKEN").unwrap_or_else(|_| TOKEN.into())) {
        Ok(t) => t.trim().to_string(),
        Err(e) => die(1, &format!("no token: {e}")),
    };
    let unit = Unit { socket, token };
    let status = run(&unit);
    eprintln!("drome-loop: the attempt has ended");
    exit(status);
}

struct Unit {
    socket: String,
    token: String,
}

impl Unit {
    fn request(&self, method: &str, path: &str, body: Option<&Value>) -> Value {
        let mut stream = match UnixStream::connect(&self.socket) {
            Ok(s) => s,
            Err(e) => die(1, &format!("{} is not reachable: {e}", self.socket)),
        };
        let data = body.map(|b| b.to_string()).unwrap_or_default();
        let head = format!(
            "{method} {path} HTTP/1.1\r\nHost: drome\r\nAuthorization: Bearer {}\r\n\
             Content-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
            self.token,
            data.len()
        );
        // One write for the whole request, so drome reads all of it before it answers.
        let request = [head.as_bytes(), data.as_bytes()].concat();
        if let Err(e) = stream.write_all(&request) {
            die(1, &format!("{path}: {e}"));
        }
        let mut raw = Vec::new();
        if let Err(e) = stream.read_to_end(&mut raw) {
            die(1, &format!("{path}: {e}"));
        }
        let response = match http::parse_response(&raw) {
            Ok(r) => r,
            Err(e) => die(1, &format!("{path}: {e}")),
        };
        let value: Value = serde_json::from_slice(&response.body).unwrap_or(Value::Null);
        if response.status / 100 != 2 {
            die(2, &format!("{path}: {} {value}", response.status));
        }
        value
    }
}

/// `drome-loop read <path>`, which drome runs in a sandbox unit to take a named output from the
/// file it declares (ARCHITECTURE.md, "drome's API, from area 2.6"): the file's bytes on standard
/// output. Exit 1 when there is no such file, 2 when it cannot be read.
fn read_file(path: &str) -> i32 {
    let mut f = match std::fs::File::open(path) {
        Ok(f) if f.metadata().is_ok_and(|m| m.is_file()) => f,
        Ok(_) => {
            eprintln!("drome-loop: {path} is not a file");
            return 1;
        }
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
            eprintln!("drome-loop: {path}: no such file");
            return 1;
        }
        Err(e) => {
            eprintln!("drome-loop: {path}: {e}");
            return 2;
        }
    };
    match std::io::copy(&mut f, &mut std::io::stdout().lock()) {
        Ok(_) => 0,
        Err(e) => {
            eprintln!("drome-loop: {path}: {e}");
            2
        }
    }
}

/// `drome-loop write <path>`, which drome runs in a sandbox unit to put a last named output back
/// at its file (2.7, FS-681): standard input written there, making the folders it needs, readable
/// and writable by the code the attempt runs.
fn write_file(path: &str) -> i32 {
    use std::os::unix::fs::PermissionsExt;
    let p = std::path::Path::new(path);
    if let Some(dir) = p.parent().filter(|d| !d.as_os_str().is_empty()) {
        if let Err(e) = std::fs::create_dir_all(dir) {
            eprintln!("drome-loop: {}: {e}", dir.display());
            return 2;
        }
    }
    let written = std::fs::File::create(p).and_then(|mut f| std::io::copy(&mut std::io::stdin().lock(), &mut f).map(|_| ()));
    if let Err(e) = written {
        eprintln!("drome-loop: {path}: {e}");
        return 2;
    }
    let _ = std::fs::set_permissions(p, std::fs::Permissions::from_mode(0o666));
    0
}

fn die(code: i32, message: &str) -> ! {
    eprintln!("drome-loop: {message}");
    exit(code)
}

/// The loop itself. Returns the process's exit status: 0 once drome has ended the attempt.
fn run(unit: &Unit) -> i32 {
    unit.request("GET", "/v1/attempt", None);
    loop {
        let response = unit.request("POST", "/v1/model/next", Some(&json!({})));
        if response["outcome"] != "settled" {
            return 0;
        }
        let call = response["call"].clone();
        let tool_calls = response["toolCalls"].as_array().cloned().unwrap_or_default();
        if tool_calls.is_empty() {
            unit.request("POST", "/v1/output", Some(&json!({ "response": call })));
            return 0;
        }
        for tc in tool_calls {
            let answer = unit.request(
                "POST",
                "/v1/tool/call",
                Some(&json!({ "response": call, "index": tc["index"] })),
            );
            match answer["outcome"].as_str() {
                Some("settled" | "refused" | "proposed") => {}
                _ => return 0,
            }
        }
    }
}
