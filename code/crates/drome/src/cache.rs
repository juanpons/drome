// SPDX-License-Identifier: Apache-2.0

//! Caches per project (6.3; ARCHITECTURE.md, "Caches per project" and "drome's API, from area
//! 6.3"). drome's gateway holds no cache of its own: every cache is a model server's, and a Model
//! declares what its server supports. drome applies the highest isolation step in ARCHITECTURE.md's
//! order and records which (FS-309):
//!
//! 1. `namespace`: the request carries the project's scope as `cache_salt`;
//! 2. `salt`: the first line of the request's one system message is `drome-cache-scope: <scope>`,
//!    then a blank line, inert, so that no block of one project's request keys like another's
//!    (FS-416: a request with no system message gets one holding the marker alone);
//! 3. `credential`: nothing is added, the provider isolates by key, the Model's `credential`
//!    resolved in the attempt's project;
//! 4. `none`: the marker of a fresh scope, new for every request, and `cache_prompt: false`.
//!
//! The scope is opaque, so a project's name never reaches a provider: the first 16 hex characters
//! of SHA-256 over `drome-cache-scope`, the drome's instance and the project.
use serde_json::{Value, json};

use crate::canon;

/// The first line of a request's system message a salt or no reuse is applied to: this, then the
/// scope.
pub const MARKER: &str = "drome-cache-scope: ";

/// The step a Model gets, from its `cache.supports`, which omitted is `[prefix]`: the first that
/// holds of namespace, prefix (the salt), a credential the Model declares, and no reuse.
pub fn step(spec: &Value) -> &'static str {
    let supports: Vec<&str> = match spec["cache"]["supports"].as_array() {
        Some(list) => list.iter().filter_map(Value::as_str).collect(),
        None => vec!["prefix"],
    };
    if supports.contains(&"namespace") {
        "namespace"
    } else if supports.contains(&"prefix") {
        "salt"
    } else if supports.contains(&"credential") && spec["credential"].is_string() {
        "credential"
    } else {
        "none"
    }
}

/// The project's scope on this drome: the same for every request of the project, and different
/// for every other project.
pub fn scope(instance: &str, project: &str) -> String {
    canon::sha256(format!("drome-cache-scope\n{instance}\n{project}").as_bytes())[..16].to_string()
}

/// A scope of no project's, new for every call: what `none` puts at the front.
fn fresh() -> String {
    hex::encode(rand::random::<[u8; 8]>())
}

/// The request as it is sent, with the step applied, and what its intent records as `cache`.
pub fn apply(step: &str, scope: &str, request: &[u8]) -> (Vec<u8>, Value) {
    let Ok(mut body) = serde_json::from_slice::<Value>(request) else {
        return (request.to_vec(), json!({"step": step, "scope": scope}));
    };
    let marker = |body: &mut Value, scope: &str| {
        if let Some(messages) = body["messages"].as_array_mut() {
            match messages.first_mut() {
                Some(first) if first["role"] == "system" && first["content"].is_string() => {
                    let content = first["content"].as_str().unwrap_or_default();
                    first["content"] = json!(format!("{MARKER}{scope}

{content}"));
                }
                _ => messages.insert(0, json!({"role": "system", "content": format!("{MARKER}{scope}")})),
            }
        }
    };
    let recorded = match step {
        "namespace" => {
            body["cache_salt"] = json!(scope);
            scope.to_string()
        }
        "salt" => {
            marker(&mut body, scope);
            scope.to_string()
        }
        "none" => {
            let own = fresh();
            marker(&mut body, &own);
            body["cache_prompt"] = json!(false);
            own
        }
        _ => return (request.to_vec(), json!({"step": step, "scope": scope})),
    };
    (canon::to_vec(&body), json!({"step": step, "scope": recorded}))
}

/// The size of `request` as it is sent under `step`, with exactly the bytes the step adds: what
/// every budget fit counts (FS-66; "drome's API, for issue #143"). A scope is always 16 hex
/// characters, a project's or a fresh one, so any such scope gives the size.
pub fn sent_len(step: &str, request: &[u8]) -> usize {
    match step {
        "namespace" | "salt" | "none" => apply(step, "0000000000000000", request).0.len(),
        _ => request.len(),
    }
}

/// A request as sent, without what its step added: what drome built it from, so that a request
/// built again is compared with it, not with its marker (compaction, FS-77).
pub fn unmarked(sent: &[u8]) -> Vec<u8> {
    let Ok(mut body) = serde_json::from_slice::<Value>(sent) else { return sent.to_vec() };
    if let Some(o) = body.as_object_mut() {
        o.remove("cache_salt");
        o.remove("cache_prompt");
    }
    if let Some(messages) = body["messages"].as_array_mut() {
        let first = messages.first().filter(|m| m["role"] == "system").and_then(|m| m["content"].as_str()).filter(|c| c.starts_with(MARKER));
        match first.map(|c| c.split_once("

").map(|(_, rest)| rest.to_string())) {
            Some(Some(rest)) => messages[0]["content"] = json!(rest),
            Some(None) => {
                messages.remove(0);
            }
            None => {}
        }
    }
    canon::to_vec(&body)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn what_a_step_adds_is_taken_off_again() {
        for s in ["namespace", "salt", "credential", "none"] {
            assert_eq!(unmarked(&apply(s, "0123456789abcdef", &request()).0), request(), "{s}");
        }
    }

    fn request() -> Vec<u8> {
        canon::to_vec(&json!({"model": "m", "messages": [{"role": "system", "content": "i"}, {"role": "user", "content": "t"}], "stream": true}))
    }

    fn body(bytes: &[u8]) -> Value {
        serde_json::from_slice(bytes).unwrap()
    }

    #[test]
    fn the_highest_step_the_server_supports_is_chosen() {
        assert_eq!(step(&json!({})), "salt");
        assert_eq!(step(&json!({"cache": {"supports": ["prefix", "namespace"]}})), "namespace");
        assert_eq!(step(&json!({"cache": {"supports": ["prefix"]}})), "salt");
        assert_eq!(step(&json!({"cache": {"supports": ["credential"]}, "credential": "k"})), "credential");
        assert_eq!(step(&json!({"cache": {"supports": ["credential"]}})), "none");
        assert_eq!(step(&json!({"cache": {"supports": []}})), "none");
    }

    #[test]
    fn a_scope_is_opaque_the_same_for_a_project_and_different_between_projects() {
        let a = scope("i1", "pa");
        assert_eq!(a.len(), 16);
        assert!(a.chars().all(|c| c.is_ascii_hexdigit() && !c.is_ascii_uppercase()));
        assert_eq!(a, scope("i1", "pa"));
        assert_ne!(a, scope("i1", "pb"));
        assert_ne!(a, scope("i2", "pa"));
        assert!(!a.contains("pa"));
    }

    #[test]
    fn a_namespace_is_the_scope_in_cache_salt_and_the_messages_are_untouched() {
        let (sent, rec) = apply("namespace", "0123456789abcdef", &request());
        let b = body(&sent);
        assert_eq!(b["cache_salt"], "0123456789abcdef");
        assert_eq!(b["messages"], body(&request())["messages"]);
        assert_eq!(rec, json!({"step": "namespace", "scope": "0123456789abcdef"}));
    }

    #[test]
    fn a_salt_is_the_first_line_of_the_one_system_message() {
        let (sent, rec) = apply("salt", "0123456789abcdef", &request());
        let b = body(&sent);
        assert_eq!(b["messages"][0], json!({"role": "system", "content": "drome-cache-scope: 0123456789abcdef

i"}));
        assert_eq!(b["messages"].as_array().unwrap().len(), 2);
        assert!(b.get("cache_salt").is_none());
        assert_eq!(rec["step"], "salt");
    }

    #[test]
    fn a_request_with_no_system_message_gets_one_holding_the_marker() {
        let plain = canon::to_vec(&json!({"model": "m", "messages": [{"role": "user", "content": "t"}], "stream": true}));
        let (sent, _) = apply("salt", "0123456789abcdef", &plain);
        let b = body(&sent);
        assert_eq!(b["messages"][0], json!({"role": "system", "content": "drome-cache-scope: 0123456789abcdef"}));
        assert_eq!(b["messages"].as_array().unwrap().len(), 2);
        assert_eq!(unmarked(&sent), plain);
    }

    #[test]
    fn no_reuse_is_a_fresh_scope_every_request_and_cache_prompt_false() {
        let (one, r1) = apply("none", "0123456789abcdef", &request());
        let (two, r2) = apply("none", "0123456789abcdef", &request());
        let (b1, b2) = (body(&one), body(&two));
        assert_eq!(b1["cache_prompt"], false);
        assert_ne!(b1["messages"][0], b2["messages"][0]);
        assert_ne!(r1["scope"], "0123456789abcdef");
        assert_ne!(r1["scope"], r2["scope"]);
        assert_eq!(b1["messages"][0]["content"], format!("{MARKER}{}

i", r1["scope"].as_str().unwrap()));
    }

    #[test]
    fn the_size_as_sent_is_the_size_of_what_apply_sends() {
        let plain = canon::to_vec(&json!({"model": "m", "messages": [{"role": "user", "content": "t"}], "stream": true}));
        for r in [request(), plain] {
            for s in ["namespace", "salt", "credential", "none"] {
                assert_eq!(sent_len(s, &r), apply(s, "fedcba9876543210", &r).0.len(), "{s}");
            }
            assert!(sent_len("salt", &r) > r.len());
            assert!(sent_len("none", &r) > sent_len("salt", &r));
            assert_eq!(sent_len("credential", &r), r.len());
        }
    }

    #[test]
    fn a_credential_adds_nothing() {
        let (sent, rec) = apply("credential", "0123456789abcdef", &request());
        assert_eq!(sent, request());
        assert_eq!(rec["step"], "credential");
    }
}
