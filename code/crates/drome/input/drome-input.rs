// SPDX-License-Identifier: Apache-2.0

//! `drome-input`, placed read-only at /run/drome/bin/drome-input in every sandbox unit (ARCHITECTURE.md,
//! "drome's API, from area 1.13"; FS-645): code in a sandbox reads its node's inputs with it, through
//! the sandbox's socket, so every read is recorded as any is.
//!
//!     drome-input list          one line per input: its name and digest, tab-separated; a Dataset
//!                               item's line is its Dataset, its number, its path and its digest
//!     drome-input read <name>   the input's bytes on standard output
//!
//! Exit 0; 1 for a name the attempt may not read, or a read drome refuses; 2 for a usage error; 3
//! when the socket is not reached. Built by drome's build script with the standard library alone,
//! linked statically, so that it runs in any image.
//!
//! A named output of another node is listed and read as `<node>/<output>` (2.6, FS-672).
//!
//! Run as `drome-output`, the name drome installs beside it in /run/drome/bin, which a program's
//! unit mounts too (ARCHITECTURE.md, "drome's API, from area 2.6"; FS-669):
//!
//!     drome-output <name> <file>   hands over the file as the node's named output <name>
//!
//! through `POST /v1/output?name=<name>` with the file's bytes. Exit 0; 1 for a name the node does
//! not declare, naming it, or a hand-over drome refuses; 2 for a usage error or a file that cannot
//! be read; 3 when the socket is not reached.
//!
//!     drome-output answer <file>   hands over the file as the program's final answer (5.23, FS-687)
//!
//! `answer`, which no named output may take (FS-665), is sent the same way: drome holds it, a later
//! one replacing it, and hands it over as the final answer when the program exits 0. In a sandbox
//! unit, or an agent's, it exits 1, `output-not-declared`.
use std::io::{Read, Write};
use std::os::unix::net::UnixStream;
use std::process::exit;

const SOCKET: &str = "/run/drome/drome.sock";
const TOKEN: &str = "/run/drome/token";

fn fail(code: i32, message: &str) -> ! {
    let _ = writeln!(std::io::stderr(), "{}: {message}", program());
    exit(code)
}

/// The name this binary runs under: `drome-input`, `drome-output` or `drome-call`.
fn program() -> String {
    let name = std::env::args().next().unwrap_or_default();
    let base = name.rsplit('/').next().unwrap_or_default();
    if base == "drome-output" || base == "drome-call" { base.to_string() } else { "drome-input".to_string() }
}

// --- drome-call (10.5): one call of a granted Tool, from a program's unit.
//
//     drome-call [--json] [--input <argument>=<name>]... [--output <field>[=<name>]]... <tool> [<file>]
//
// makes one call of the Tool <tool> with the JSON object in <file> as its arguments, an empty
// object when no file is given, through `POST /v1/tool/call`, as a program's own call is made
// (FS-790). It writes the result's text to standard output, or with --json the result's
// structuredContent. --input sets an argument to the artifact of one of the node's inputs
// (FS-791); --output publishes the artifact the result names at <field> as the node's output, or
// as its named output <name> (FS-792). Exit 0; 1, naming the Tool, when the Tool is not granted,
// the call is refused or its result is an error, whose text goes to standard error, the attempt
// ended first with the class the tool gave in `_meta["drome/class"]`, when it gave one (FS-793);
// 2 for a usage error or a file that is not a JSON object; 3 when the socket is not reached
// (FS-794).

/// The end of the JSON value that starts at `i` in `s`, after any white space; None when there
/// is no value there.
fn value_end(s: &[u8], mut i: usize) -> Option<usize> {
    while i < s.len() && s[i].is_ascii_whitespace() {
        i += 1;
    }
    match *s.get(i)? {
        b'"' => {
            i += 1;
            while i < s.len() {
                match s[i] {
                    b'\\' => i += 2,
                    b'"' => return Some(i + 1),
                    _ => i += 1,
                }
            }
            None
        }
        open @ (b'{' | b'[') => {
            let close = if open == b'{' { b'}' } else { b']' };
            i += 1;
            loop {
                while i < s.len() && s[i].is_ascii_whitespace() {
                    i += 1;
                }
                if *s.get(i)? == close {
                    return Some(i + 1);
                }
                if open == b'{' {
                    if s[i] != b'"' {
                        return None;
                    }
                    i = value_end(s, i)?;
                    while i < s.len() && s[i].is_ascii_whitespace() {
                        i += 1;
                    }
                    if *s.get(i)? != b':' {
                        return None;
                    }
                    i += 1;
                }
                i = value_end(s, i)?;
                while i < s.len() && s[i].is_ascii_whitespace() {
                    i += 1;
                }
                match *s.get(i)? {
                    b',' => i += 1,
                    c if c == close => return Some(i + 1),
                    _ => return None,
                }
            }
        }
        _ => {
            let start = i;
            while i < s.len() && !matches!(s[i], b',' | b'}' | b']') && !s[i].is_ascii_whitespace() {
                i += 1;
            }
            let word = std::str::from_utf8(&s[start..i]).ok()?;
            (matches!(word, "true" | "false" | "null") || word.parse::<f64>().is_ok()).then_some(i)
        }
    }
}

/// Whether `text` is one JSON object and nothing else.
fn is_object(text: &str) -> bool {
    let t = text.trim();
    t.starts_with('{') && value_end(t.as_bytes(), 0) == Some(t.len())
}

/// The value of `key` in the JSON object `object`, as its text.
fn member<'a>(object: &'a str, key: &str) -> Option<&'a str> {
    let s = object.as_bytes();
    let mut i = object.find('{')? + 1;
    loop {
        while i < s.len() && (s[i].is_ascii_whitespace() || s[i] == b',') {
            i += 1;
        }
        if *s.get(i)? != b'"' {
            return None;
        }
        let name_end = value_end(s, i)?;
        let name = text_of(&object[i..name_end]);
        i = name_end;
        while i < s.len() && (s[i].is_ascii_whitespace() || s[i] == b':') {
            i += 1;
        }
        let end = value_end(s, i)?;
        if name.as_deref() == Some(key) {
            return Some(object[i..end].trim());
        }
        i = end;
    }
}

/// The elements of the JSON array `array`, each as its text.
fn elements(array: &str) -> Vec<&str> {
    let s = array.as_bytes();
    let mut out = Vec::new();
    let Some(mut i) = array.find('[').map(|at| at + 1) else { return out };
    loop {
        while i < s.len() && (s[i].is_ascii_whitespace() || s[i] == b',') {
            i += 1;
        }
        if i >= s.len() || s[i] == b']' {
            return out;
        }
        let Some(end) = value_end(s, i) else { return out };
        out.push(array[i..end].trim());
        i = end;
    }
}

/// The text of a JSON string, its escapes undone; None for a value that is no string.
fn text_of(value: &str) -> Option<String> {
    let inner = value.trim().strip_prefix('"')?.strip_suffix('"')?;
    let mut out = String::new();
    let mut chars = inner.chars();
    let mut high: Option<u32> = None;
    while let Some(c) = chars.next() {
        if c != '\\' {
            out.push(c);
            continue;
        }
        match chars.next()? {
            'n' => out.push('\n'),
            't' => out.push('\t'),
            'r' => out.push('\r'),
            'b' => out.push('\u{8}'),
            'f' => out.push('\u{c}'),
            'u' => {
                let hex: String = chars.by_ref().take(4).collect();
                let unit = u32::from_str_radix(&hex, 16).ok()?;
                match (high.take(), unit) {
                    (Some(h), 0xDC00..=0xDFFF) => out.push(char::from_u32(0x10000 + ((h - 0xD800) << 10) + (unit - 0xDC00))?),
                    (_, 0xD800..=0xDBFF) => high = Some(unit),
                    _ => out.push(char::from_u32(unit)?),
                }
            }
            other => out.push(other),
        }
    }
    Some(out)
}

/// `text` as a JSON string.
fn quoted(text: &str) -> String {
    let mut out = String::from("\"");
    for c in text.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

/// A POST of `body` on the unit's socket: its status and its answer's body.
fn post(path: &str, body: &str) -> (u16, String) {
    let token = std::fs::read_to_string(TOKEN).unwrap_or_else(|e| fail(3, &format!("{TOKEN}: {e}")));
    let mut s = UnixStream::connect(SOCKET).unwrap_or_else(|e| fail(3, &format!("{SOCKET}: {e}")));
    let request = format!(
        "POST {path} HTTP/1.0\r\nHost: drome\r\nAuthorization: Bearer {}\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\r\n{body}",
        token.trim(),
        body.len()
    );
    s.write_all(request.as_bytes()).unwrap_or_else(|e| fail(3, &format!("{SOCKET}: {e}")));
    let mut answer = Vec::new();
    s.read_to_end(&mut answer).unwrap_or_else(|e| fail(3, &format!("{SOCKET}: {e}")));
    let text = String::from_utf8_lossy(&answer).into_owned();
    let status: u16 = text.split_whitespace().nth(1).and_then(|c| c.parse().ok()).unwrap_or(0);
    if status == 0 {
        fail(3, "the socket closed before its answer");
    }
    (status, text.split_once("\r\n\r\n").map(|(_, b)| b.to_string()).unwrap_or_default())
}

/// The digest of the artifact `structured` names at `field`, a member's name or several joined
/// by dots.
fn artifact_at(structured: &str, field: &str) -> Option<String> {
    let mut at = structured;
    for part in field.split('.') {
        at = member(at, part)?;
    }
    let named = member(at, "artifact").and_then(text_of)?;
    let hex = named.strip_prefix("sha256:")?;
    (hex.len() == 64).then(|| hex.to_string())
}

const CALL_USAGE: &str = "usage: drome-call [--json] [--input <argument>=<name>]... [--output <field>[=<name>]]... <tool> [<file>]";

fn call(args: &[String]) -> ! {
    let (mut json, mut inputs, mut outputs, mut rest) = (false, Vec::new(), Vec::new(), Vec::new());
    let mut it = args.iter();
    while let Some(a) = it.next() {
        match a.as_str() {
            "--json" => json = true,
            "--input" => match it.next().and_then(|v| v.split_once('=')) {
                Some((argument, name)) if !argument.is_empty() && !name.is_empty() => inputs.push((argument.to_string(), name.to_string())),
                _ => fail(2, CALL_USAGE),
            },
            "--output" => match it.next() {
                Some(v) if !v.is_empty() && !v.starts_with('=') => {
                    let (field, name) = v.split_once('=').unwrap_or((v, "answer"));
                    if name.is_empty() {
                        fail(2, CALL_USAGE);
                    }
                    outputs.push((field.to_string(), name.to_string()));
                }
                _ => fail(2, CALL_USAGE),
            },
            flag if flag.starts_with("--") => fail(2, CALL_USAGE),
            _ => rest.push(a.clone()),
        }
    }
    let (tool, file) = match rest.as_slice() {
        [tool] => (tool, None),
        [tool, file] => (tool, Some(file)),
        _ => fail(2, CALL_USAGE),
    };
    let arguments = match file {
        None => "{}".to_string(),
        Some(f) => {
            let text = std::fs::read_to_string(f).unwrap_or_else(|e| fail(2, &format!("{f}: {e}")));
            if !is_object(&text) {
                fail(2, &format!("{f} does not hold a JSON object: a call's arguments are one"));
            }
            text.trim().to_string()
        }
    };
    // An argument given once names one input; given again, the list of them all in the order
    // given (FS-791).
    let mut grouped: Vec<(&String, Vec<&String>)> = Vec::new();
    for (a, n) in &inputs {
        match grouped.iter_mut().find(|(g, _)| *g == a) {
            Some((_, names)) => names.push(n),
            None => grouped.push((a, vec![n])),
        }
    }
    let named: Vec<String> = grouped
        .iter()
        .map(|(a, names)| match names.as_slice() {
            [n] => format!("{}:{}", quoted(a), quoted(n)),
            _ => format!("{}:[{}]", quoted(a), names.iter().map(|n| quoted(n)).collect::<Vec<_>>().join(",")),
        })
        .collect();
    let body = format!("{{\"tool\":{},\"arguments\":{arguments},\"inputs\":{{{}}}}}", quoted(tool), named.join(","));
    let (status, answer) = post("/v1/tool/call", &body);
    if status != 200 {
        let reason = member(&answer, "reason").and_then(text_of).unwrap_or(answer.clone());
        fail(1, &format!("drome refused the call of {tool}: {status} {reason}"));
    }
    let outcome = member(&answer, "outcome").and_then(text_of).unwrap_or_default();
    if outcome != "settled" {
        let reason = member(&answer, "reason").and_then(text_of).unwrap_or_default();
        fail(1, &format!("the call of {tool} was {outcome}: {reason}"));
    }
    let result = member(&answer, "result").unwrap_or("{}");
    let text: String = member(result, "content")
        .map(elements)
        .unwrap_or_default()
        .into_iter()
        .filter(|p| member(p, "type").and_then(text_of).as_deref() == Some("text"))
        .filter_map(|p| member(p, "text").and_then(text_of))
        .collect::<Vec<_>>()
        .join("\n");
    // A result past the spill limit has no text but its head, its tail and its reference:
    // those are written, and not the structured content beside them, which `--json` writes.
    let text = match (member(result, "content"), member(result, "spilled")) {
        (None, Some(spilled)) => format!("{{\"spilled\":{spilled}}}"),
        (None, None) => result.to_string(),
        _ => text,
    };
    if member(&answer, "error").is_some_and(|e| e != "false") || member(result, "isError") == Some("true") {
        let _ = writeln!(std::io::stderr(), "drome-call: {tool}: {text}");
        // A tool that says why it failed ends the attempt with that class, as a program does; a
        // class drome's `end` does not take leaves the call a plain error (FS-793).
        // A result past the spill limit keeps its class beside `spilled`: the reason then names
        // the reference of the whole.
        let text = match member(result, "spilled").and_then(|s| member(s, "reference")).and_then(text_of) {
            Some(reference) => format!("tool-result-spilled: the result of {tool} is past the spill limit; the whole is {reference}"),
            None => text,
        };
        // A tool cannot call drome, so its complaint about an artifact it was given is carried
        // by its result and made here, naming the input that artifact is: the attempt then ends
        // as a complaint ends one (FS-811, FS-106).
        if let Some(complaint) = member(result, "_meta").and_then(|m| member(m, "drome/complaint")) {
            if let Some(body) = complain_body(complaint, &text) {
                let _ = post("/v1/tool/call", &body);
                exit(1)
            }
        }
        if let Some(class) = member(result, "_meta").and_then(|m| member(m, "drome/class")).and_then(text_of) {
            let end = format!("{{\"tool\":\"drome_end\",\"arguments\":{{\"class\":{},\"reason\":{}}}}}", quoted(&class), quoted(&text));
            let _ = post("/v1/tool/call", &end);
        }
        exit(1)
    }
    let structured = member(result, "structuredContent");
    // Every output is found before any is published: a field that names none publishes nothing.
    let mut found = Vec::new();
    for (field, name) in &outputs {
        match structured.and_then(|s| artifact_at(s, field)) {
            Some(digest) => found.push((name, digest)),
            None => fail(1, &format!("the result of {tool} names no artifact at {field}")),
        }
    }
    for (name, digest) in found {
        let (status, answer) = post(&format!("/v1/output?name={}&artifact={digest}", encoded(name)), "");
        if status != 200 {
            fail(1, &format!("drome refused {name}, the artifact {digest} of {tool}: {status} {answer}"));
        }
    }
    let mut out = std::io::stdout().lock();
    let said = if json { structured.unwrap_or("null") } else { text.as_str() };
    let _ = writeln!(out, "{said}");
    exit(0)
}

/// The call of drome's own `drome_complain` for a tool's complaint, `{"artifact": "sha256:<hex>",
/// "reason": ...}`: the input is that artifact's digest, as the attempt was given it, and the
/// reason the complaint's, or the result's text where it gives none. None when the complaint
/// names no artifact.
fn complain_body(complaint: &str, text: &str) -> Option<String> {
    let artifact = member(complaint, "artifact").and_then(text_of)?;
    let input = artifact.strip_prefix("sha256:").unwrap_or(&artifact);
    if input.is_empty() {
        return None;
    }
    let reason = member(complaint, "reason").and_then(text_of).filter(|r| !r.is_empty()).unwrap_or_else(|| text.to_string());
    Some(format!("{{\"tool\":\"drome_complain\",\"arguments\":{{\"input\":{},\"reason\":{}}}}}", quoted(input), quoted(&reason)))
}

/// A name in a query: every byte but an unreserved one percent-encoded.
fn encoded(name: &str) -> String {
    name.bytes()
        .map(|b| if b.is_ascii_alphanumeric() || b"-._~".contains(&b) { (b as char).to_string() } else { format!("%{b:02X}") })
        .collect()
}

/// `drome-output <name> <file>`: the file's bytes, posted as the named output, streamed.
fn hand_over(name: &str, file: &str) -> ! {
    let mut f = std::fs::File::open(file).unwrap_or_else(|e| fail(2, &format!("{file}: {e}")));
    let size = f.metadata().map(|m| m.len()).unwrap_or_else(|e| fail(2, &format!("{file}: {e}")));
    let token = std::fs::read_to_string(TOKEN).unwrap_or_else(|e| fail(3, &format!("{TOKEN}: {e}")));
    let mut s = UnixStream::connect(SOCKET).unwrap_or_else(|e| fail(3, &format!("{SOCKET}: {e}")));
    let request = format!(
        "POST /v1/output?name={} HTTP/1.0\r\nHost: drome\r\nAuthorization: Bearer {}\r\nContent-Type: application/octet-stream\r\nContent-Length: {size}\r\n\r\n",
        encoded(name),
        token.trim()
    );
    s.write_all(request.as_bytes()).unwrap_or_else(|e| fail(3, &format!("{SOCKET}: {e}")));
    std::io::copy(&mut f, &mut s).unwrap_or_else(|e| fail(3, &format!("{SOCKET}: {e}")));
    let mut answer = Vec::new();
    s.read_to_end(&mut answer).unwrap_or_else(|e| fail(3, &format!("{SOCKET}: {e}")));
    let text = String::from_utf8_lossy(&answer).into_owned();
    let status: u16 = text.split_whitespace().nth(1).and_then(|c| c.parse().ok()).unwrap_or(0);
    let body = text.split_once("\r\n\r\n").map(|(_, b)| b.to_string()).unwrap_or_default();
    match status {
        200 => {
            let _ = writeln!(std::io::stdout(), "{name}\t{}", field(&body, "digest").unwrap_or_default());
            exit(0)
        }
        404 => fail(1, &format!("{name} is not an output this node declares: {}", field(&body, "reason").unwrap_or(body.clone()))),
        0 => fail(3, "the socket closed before its answer"),
        _ => fail(1, &format!("drome refused {name}: {status} {body}")),
    }
}

/// A GET on the sandbox's socket: its status, and the stream positioned at its body.
fn get(path: &str) -> (u16, Vec<u8>, UnixStream) {
    let token = std::fs::read_to_string(TOKEN).unwrap_or_else(|e| fail(3, &format!("{TOKEN}: {e}")));
    let mut s = UnixStream::connect(SOCKET).unwrap_or_else(|e| fail(3, &format!("{SOCKET}: {e}")));
    let request = format!("GET {path} HTTP/1.0\r\nHost: drome\r\nAuthorization: Bearer {}\r\n\r\n", token.trim());
    s.write_all(request.as_bytes()).unwrap_or_else(|e| fail(3, &format!("{SOCKET}: {e}")));
    // The head, up to the blank line; what came after it is the body's start.
    let mut head = Vec::new();
    let mut buf = [0u8; 8192];
    loop {
        let n = s.read(&mut buf).unwrap_or_else(|e| fail(3, &format!("{SOCKET}: {e}")));
        if n == 0 {
            fail(3, "the socket closed before its answer's head");
        }
        head.extend_from_slice(&buf[..n]);
        if let Some(at) = head.windows(4).position(|w| w == b"\r\n\r\n") {
            let rest = head.split_off(at + 4);
            let status = String::from_utf8_lossy(&head).split_whitespace().nth(1).and_then(|c| c.parse().ok()).unwrap_or(0);
            return (status, rest, s);
        }
    }
}

fn body(path: &str) -> (u16, Vec<u8>) {
    let (status, mut got, mut s) = get(path);
    s.read_to_end(&mut got).unwrap_or_else(|e| fail(3, &format!("{SOCKET}: {e}")));
    (status, got)
}

/// A string field of a JSON object, by a small reader of drome's own answer: `"key":"value"`.
fn field(object: &str, key: &str) -> Option<String> {
    let pattern = format!("\"{key}\":");
    let at = object.find(&pattern)? + pattern.len();
    let rest = object[at..].trim_start();
    if let Some(stripped) = rest.strip_prefix('"') {
        let mut out = String::new();
        let mut chars = stripped.chars();
        while let Some(c) = chars.next() {
            match c {
                '"' => return Some(out),
                '\\' => match chars.next() {
                    Some('n') => out.push('\n'),
                    Some('t') => out.push('\t'),
                    Some('u') => {
                        let hex: String = chars.by_ref().take(4).collect();
                        if let Some(c) = u32::from_str_radix(&hex, 16).ok().and_then(char::from_u32) {
                            out.push(c);
                        }
                    }
                    Some(other) => out.push(other),
                    None => return None,
                },
                c => out.push(c),
            }
        }
        return None;
    }
    let end = rest.find([',', '}']).unwrap_or(rest.len());
    let v = rest[..end].trim();
    if v == "null" { None } else { Some(v.to_string()) }
}

/// The objects of the answer's `inputs` array: each a flat object, as drome writes them.
fn inputs(answer: &str) -> Vec<String> {
    let Some(at) = answer.find("\"inputs\":[") else { return vec![] };
    let mut out = Vec::new();
    let (mut depth, mut start, mut in_string, mut escaped) = (0usize, None, false, false);
    for (i, c) in answer[at + 10..].char_indices() {
        if in_string {
            match (escaped, c) {
                (true, _) => escaped = false,
                (false, '\\') => escaped = true,
                (false, '"') => in_string = false,
                _ => {}
            }
            continue;
        }
        match c {
            '"' => in_string = true,
            '{' => {
                if depth == 0 {
                    start = Some(i);
                }
                depth += 1;
            }
            '}' => {
                depth -= 1;
                if depth == 0 {
                    if let Some(s) = start.take() {
                        out.push(answer[at + 10 + s..at + 10 + i + 1].to_string());
                    }
                }
            }
            ']' if depth == 0 => break,
            _ => {}
        }
    }
    out
}

struct Input {
    name: String,
    digest: String,
    item: Option<(String, String, String)>,
}

impl Input {
    fn names(&self) -> Vec<String> {
        match &self.item {
            None => vec![self.name.clone()],
            Some((dataset, n, path)) => vec![path.clone(), format!("{dataset}/{n}"), format!("{dataset}/{path}")],
        }
    }
}

fn listed() -> Vec<Input> {
    let (status, got) = body("/v1/attempt");
    let text = String::from_utf8_lossy(&got).into_owned();
    if status != 200 {
        fail(3, &format!("drome answered {status}: {text}"));
    }
    inputs(&text)
        .iter()
        .filter_map(|o| {
            let digest = field(o, "digest")?;
            let item = field(o, "dataset").map(|ds| (ds, field(o, "item").unwrap_or_default(), field(o, "path").unwrap_or_default()));
            let name = field(o, "from").or_else(|| item.as_ref().map(|(ds, _, _)| ds.clone())).unwrap_or_else(|| digest.clone());
            // A named output of another node is `<node>/<output>` (2.6).
            let name = match field(o, "output") {
                Some(out) => format!("{name}/{out}"),
                None => name,
            };
            Some(Input { name, digest, item })
        })
        .collect()
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if program() == "drome-call" {
        call(&args);
    }
    if program() == "drome-output" {
        match args.as_slice() {
            [name, file] => hand_over(name, file),
            _ => fail(2, "usage: drome-output <name> <file>"),
        }
    }
    match args.iter().map(String::as_str).collect::<Vec<_>>().as_slice() {
        ["list"] => {
            let mut out = std::io::stdout().lock();
            for i in listed() {
                let line = match &i.item {
                    None => format!("{}\t{}", i.name, i.digest),
                    Some((dataset, n, path)) => format!("{dataset}\t{n}\t{path}\t{}", i.digest),
                };
                let _ = writeln!(out, "{line}");
            }
        }
        ["read", name] => {
            let Some(input) = listed().into_iter().find(|i| i.names().iter().any(|n| n == name)) else {
                fail(1, &format!("{name} is not an input this attempt may read"));
            };
            let (status, start, mut s) = get(&format!("/v1/artifacts/{}", input.digest));
            if status != 200 {
                let mut rest = start;
                let _ = s.read_to_end(&mut rest);
                fail(1, &format!("drome refused the read of {name}: {status} {}", String::from_utf8_lossy(&rest)));
            }
            let mut out = std::io::stdout().lock();
            if out.write_all(&start).is_err() || std::io::copy(&mut s, &mut out).is_err() {
                fail(3, &format!("the read of {name} was cut off"));
            }
        }
        _ => fail(2, "usage: drome-input list | drome-input read <name>"),
    }
}
