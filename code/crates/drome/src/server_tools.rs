// SPDX-License-Identifier: Apache-2.0

//! A Tool is a server (ARCHITECTURE.md, "A Tool is a server (area 11.1)"; FS-870 to FS-890): a
//! Tool that names an `mcp://` endpoint or a `server` lists its **calls**, each the tool of its
//! server drome may call, with what differs between calls; drome's own Tools, its ssh Tool and the
//! `sandbox` Tools, list none.
//!
//! - **A pair** is a Tool's version and one of its calls. Everything drome checks or does of "a
//!   tool" it does of a pair, and a pair is resolved as the Tool's spec with its call's fields laid
//!   over it, `calls` left out: so a call's class, risk class, compensation, target argument,
//!   idempotency key, timeout and definition are read where a Tool's were.
//! - **The reference** `<tool>.<call>` names one pair, the Tool's project and version before the
//!   `.`; a server Tool's reference with no call is each call it lists (FS-877), in the order
//!   drome holds the manifest, which is by name.
//! - **The name a model is offered** is `<tool>_<call>` (FS-879); a Tool's name holds no `_`, so
//!   the first one divides the two. A name with no `_` is one of drome's own Tools.
//! - **A version of an earlier drome**, a server Tool with no `calls`, is read as listing one call
//!   named as the Tool, the fields that are a call's moved to it: what such a Tool was (FS-641).
//!   It is not rewritten.
use serde_json::{Map, Value, json};

/// The fields that are a call's, and not the server's (FS-871).
pub const CALL_FIELDS: &[&str] = &["class", "riskClass", "idempotencyKey", "targetArg", "compensation", "description", "parameters"];
/// The longest name a model's server takes for a function (FS-882).
pub const OFFERED_MAX: usize = 64;
pub const NAME_TOO_LONG: &str = "call-name-too-long";
pub const UNKNOWN_CALL: &str = "unknown-call";
pub const NOT_ONE_CALL: &str = "compensation-not-one-call";

/// Whether a Tool's spec is a server Tool's: it names a `server`, or an `mcp://` endpoint.
pub fn is_server(spec: &Value) -> bool {
    spec.get("server").is_some_and(|s| !s.is_null()) || spec["endpoint"].as_str().is_some_and(|e| e.starts_with("mcp://"))
}

/// `spec` with its calls listed: as it is for one that lists them and for drome's own Tools; for
/// a server Tool of an earlier drome, one call named `name` holding the fields that are a call's.
pub fn listed(name: &str, spec: &Value) -> Value {
    if !is_server(spec) || spec["calls"].is_object() {
        return spec.clone();
    }
    let mut out = Map::new();
    let mut call = Map::new();
    for (k, v) in spec.as_object().into_iter().flatten() {
        if CALL_FIELDS.contains(&k.as_str()) || k == "definition" {
            call.insert(k.clone(), v.clone());
        } else {
            out.insert(k.clone(), v.clone());
        }
    }
    out.insert("calls".into(), json!({name: Value::Object(call)}));
    Value::Object(out)
}

/// The names of the calls a server Tool lists, by name; none for one of drome's own.
pub fn call_names(name: &str, spec: &Value) -> Vec<String> {
    if !is_server(spec) {
        return vec![];
    }
    listed(name, spec)["calls"].as_object().map(|m| m.keys().cloned().collect()).unwrap_or_default()
}

/// The spec of the pair `call` of the Tool `name`: the server's part, with the call's fields laid
/// over it. None for a call the Tool does not list.
pub fn pair_spec(name: &str, spec: &Value, call: &str) -> Option<Value> {
    let s = listed(name, spec);
    let c = s["calls"].get(call)?.as_object()?.clone();
    let mut out = s.as_object().cloned().unwrap_or_default();
    out.remove("calls");
    for (k, v) in c {
        out.insert(k, v);
    }
    Some(Value::Object(out))
}

/// A reference as a grant names it: the Tool's reference, and its call where it names one.
pub fn split_ref(r: &str) -> (&str, Option<&str>) {
    match r.split_once('.') {
        Some((tool, call)) => (tool, Some(call)),
        None => (r, None),
    }
}

/// The name a model is offered for `call` of the Tool `name`, `<tool>_<call>`; the Tool's name for
/// one of drome's own.
pub fn offered(name: &str, call: Option<&str>) -> String {
    match call {
        Some(c) => format!("{name}_{c}"),
        None => name.to_string(),
    }
}

/// A name a model called, divided at its first `_`: the Tool's name and the call's; the name
/// whole for one of drome's own Tools, and for one drome offers itself, `drome_…`.
pub fn split_offered(called: &str) -> (&str, Option<&str>) {
    match called.split_once('_') {
        Some((tool, call)) if !tool.is_empty() && tool != "drome" && !call.is_empty() => (tool, Some(call)),
        _ => (called, None),
    }
}

/// The reference of a pair: `<tool>@<version>.<call>`, or `<tool>@<version>`.
pub fn pair_ref(name: &str, version: u64, call: Option<&str>) -> String {
    match call {
        Some(c) => format!("{name}@{version}.{c}"),
        None => format!("{name}@{version}"),
    }
}

/// What refuses a Tool version's calls beside the schema: an offered name over 64 characters
/// (FS-882), and a compensation naming a server Tool of several calls by its name alone
/// (FS-887), which `resolves` gives the calls of.
pub fn version_reasons(name: &str, spec: &Value, resolves: &dyn Fn(&str) -> Option<Vec<String>>) -> Vec<String> {
    let mut out = Vec::new();
    let mut compensations: Vec<(String, String)> = Vec::new();
    if is_server(spec) {
        for (call, c) in listed(name, spec)["calls"].as_object().into_iter().flatten() {
            let named = offered(name, Some(call));
            if named.len() > OFFERED_MAX {
                out.push(format!(
                    "/spec/calls/{call}: {NAME_TOO_LONG}: the call {call} is offered to a model as {named}, {} characters, and a model's server takes at most {OFFERED_MAX}",
                    named.len()
                ));
            }
            if let Some(t) = c["compensation"]["tool"].as_str() {
                compensations.push((format!("/spec/calls/{call}/compensation/tool"), t.to_string()));
            }
        }
    } else if let Some(t) = spec["compensation"]["tool"].as_str() {
        compensations.push(("/spec/compensation/tool".into(), t.to_string()));
    }
    for (at, r) in compensations {
        let (tool, call) = split_ref(&r);
        if call.is_some() {
            continue;
        }
        if let Some(calls) = resolves(tool).filter(|c| c.len() > 1) {
            out.push(format!(
                "{at}: {NOT_ONE_CALL}: the compensation names {r}, a server Tool listing the calls {}: what undoes an act is one call, named as {r}.<call>",
                calls.join(", ")
            ));
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_tool_of_an_earlier_drome_lists_one_call_of_its_name() {
        let old = json!({"endpoint": "mcp://h/mcp", "class": "acts", "riskClass": "r", "compensation": {"reason": "x"}, "timeoutSeconds": 5, "definition": {"description": "d"}});
        let l = listed("probe", &old);
        assert_eq!(l["calls"]["probe"]["class"], "acts");
        assert_eq!(l["calls"]["probe"]["definition"]["description"], "d");
        assert_eq!(l["timeoutSeconds"], 5);
        assert!(l.get("class").is_none());
        assert_eq!(call_names("probe", &old), vec!["probe".to_string()]);
        let sandbox = json!({"class": "sandbox", "sandbox": {"image": "i"}});
        assert_eq!(listed("py", &sandbox), sandbox);
        assert!(call_names("py", &sandbox).is_empty());
    }

    #[test]
    fn a_pair_is_the_server_with_its_call_laid_over() {
        let spec = json!({"endpoint": "mcp://h/mcp", "timeoutSeconds": 300, "credential": "k",
                          "calls": {"slow": {"class": "reads", "timeoutSeconds": 1}, "read": {"class": "reads"}}});
        let slow = pair_spec("kit", &spec, "slow").unwrap();
        assert_eq!((slow["timeoutSeconds"].clone(), slow["credential"].clone(), slow.get("calls").is_none()), (json!(1), json!("k"), true));
        assert_eq!(pair_spec("kit", &spec, "read").unwrap()["timeoutSeconds"], 300);
        assert!(pair_spec("kit", &spec, "other").is_none());
    }

    #[test]
    fn a_called_name_divides_at_its_first_underscore() {
        assert_eq!(split_offered("kit_read_All-2"), ("kit", Some("read_All-2")));
        assert_eq!(split_offered("probe"), ("probe", None));
        assert_eq!(split_offered("drome_read"), ("drome_read", None));
        assert_eq!(split_ref("shared/kit@2.read"), ("shared/kit@2", Some("read")));
        assert_eq!(offered("kit", Some("read")), "kit_read");
    }

    #[test]
    fn an_offered_name_is_at_most_64_characters_and_a_compensation_one_call() {
        let name = "a".repeat(30);
        let spec = |call: &str| json!({"endpoint": "mcp://h/mcp", "calls": {call: {"class": "reads"}}});
        let none = |_: &str| None;
        assert!(version_reasons(&name, &spec(&"b".repeat(33)), &none).is_empty());
        let long = version_reasons(&name, &spec(&"b".repeat(34)), &none);
        assert!(long.len() == 1 && long[0].contains(NAME_TOO_LONG), "{long:?}");
        let comp = |t: &str| json!({"endpoint": "mcp://h/mcp", "calls": {"w": {"class": "acts", "riskClass": "r", "compensation": {"tool": t, "reason": "x"}}}});
        let kit = |t: &str| (t == "kit").then(|| vec!["read".to_string(), "write".to_string()]);
        assert!(version_reasons("t", &comp("kit"), &kit)[0].contains(NOT_ONE_CALL));
        assert!(version_reasons("t", &comp("kit.write"), &kit).is_empty());
        assert!(version_reasons("t", &comp("probe"), &kit).is_empty());
    }
}
