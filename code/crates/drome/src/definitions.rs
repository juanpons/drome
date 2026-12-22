// SPDX-License-Identifier: Apache-2.0

//! A Tool version's definition (ARCHITECTURE.md, "drome's API, from area 1.13"; FS-640 to FS-645,
//! FS-655, FS-663): the description and parameters a model is offered for it, decided once when the
//! version is applied and recorded with it as `spec.definition`, `{"description", "parameters",
//! "source"}`.
//!
//! - **Declared**: what the manifest declares. A Tool declaring both is not read.
//! - **Served**: an `mcp://` Tool missing either takes it from its server's `tools/list`, read once
//!   at the apply (FS-641); a server that cannot be read refuses the version, `definition-not-read`
//!   (FS-642).
//! - **drome's**: the ssh Tool (FS-655) and the VM sandbox (FS-663) carry drome's own, the
//!   manifest's description after it.
//! - A `sandbox` Tool's description ends with drome's paragraph on inputs (FS-644).
//!
//! Parameters must be a JSON Schema of an object (FS-643), `parameters-not-a-schema`. A Tool
//! recorded before this area has no definition, and is offered as it was: "<name> (<class>
//! tool)" and `{"type": "object"}`.
use std::sync::Arc;
use std::time::Duration;

use serde_json::{Value, json};

use crate::Drome;

/// drome's paragraph on reading inputs, after a sandbox Tool's description and a blank line (FS-644),
/// and from area 2.6 on handing over an output (FS-676): one fixed paragraph, whether or not the
/// node declares outputs.
pub const PARAGRAPH: &str = "Code you run here may read this node's inputs and nothing else: `drome-input list` prints each input's name and digest, and a Dataset item's number and path; `drome-input read <name>` writes its bytes to standard output. The sandbox reaches no network and calls no tool. To hand over a file as one of this node's outputs, write it at the path that output's `file` names, then call `drome_publish` with the output's name.";

/// How long the read at the apply waits for the server (ARCHITECTURE.md, "The read").
const READ_WAIT: Duration = Duration::from_secs(10);

pub const NOT_READ: &str = "definition-not-read";
pub const NOT_A_SCHEMA: &str = "parameters-not-a-schema";

/// drome's ssh Tool's endpoint (area 1.14).
pub const SSH_ENDPOINT: &str = "drome:ssh";

/// Whether a Tool's spec is drome's ssh Tool.
pub fn is_ssh(spec: &Value) -> bool {
    spec["endpoint"] == SSH_ENDPOINT
}

/// Whether a Tool's spec is a VM sandbox (area 1.15).
pub fn is_vm(spec: &Value) -> bool {
    spec["vm"].is_object()
}

/// The names of the hosts an ssh Tool lists.
pub fn ssh_hosts(spec: &Value) -> Vec<String> {
    spec["ssh"]["hosts"].as_array().into_iter().flatten().filter_map(|h| h["name"].as_str().map(str::to_string)).collect()
}

/// The ports a VM sandbox forwards, `[22]` when it declares none.
pub fn vm_ports(spec: &Value) -> Vec<u64> {
    match spec["vm"]["ports"].as_array() {
        Some(p) => p.iter().filter_map(Value::as_u64).collect(),
        None => vec![22],
    }
}

/// Whether `p` is a JSON Schema whose `type` is `object` (FS-643).
pub fn is_object_schema(p: &Value) -> bool {
    p.is_object() && p["type"] == "object" && jsonschema::meta::is_valid(p)
}

fn joined(head: &str, tail: Option<&str>) -> String {
    match tail.filter(|t| !t.is_empty()) {
        Some(t) => format!("{head} {t}"),
        None => head.to_string(),
    }
}

/// drome's definition of its ssh Tool (FS-655).
fn ssh(spec: &Value) -> Value {
    let hosts = ssh_hosts(spec);
    let description = format!(
        "Runs one command on one of these hosts over ssh and answers its exit status, standard output and standard error, each cut at 1 MiB: {}. A command may read `stdin`.",
        hosts.join(", ")
    );
    json!({
        "description": joined(&description, spec["description"].as_str()),
        "parameters": {
            "type": "object",
            "properties": {
                "host": {"enum": hosts},
                "command": {"type": "string"},
                "stdin": {"type": "string"},
            },
            "required": ["host", "command"],
        },
        "source": "drome",
    })
}

/// drome's definition of a VM sandbox (FS-663).
fn vm(spec: &Value) -> Value {
    let ports: Vec<String> = vm_ports(spec).iter().map(u64::to_string).collect();
    let description = format!(
        "A VM in this sandbox, booted fresh from its disk image for this attempt, with code beside it. Actions: `boot` starts the VM and answers the local port each of its ports {} is forwarded to, at 127.0.0.1 beside it; `run` with `command` runs the command in the sandbox beside the VM; `vm` with `command` runs it in the VM; `put` with `input` (an input's name) and `path` copies that input into the VM at the path. `run` and `vm` answer the exit status, standard output and standard error, each cut at 1 MiB.",
        ports.join(", ")
    );
    json!({
        "description": format!("{}\n\n{PARAGRAPH}", joined(&description, spec["description"].as_str())),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"enum": ["boot", "run", "vm", "put"]},
                "command": {"type": "string"},
                "input": {"type": "string"},
                "path": {"type": "string"},
            },
            "required": ["action"],
        },
        "source": "drome",
    })
}

/// What a version's server gave at the read: an entry's description and input schema.
pub struct Served {
    pub description: Option<String>,
    pub parameters: Option<Value>,
}

/// The definition of a Tool named `name` whose spec is `spec`, with what its server gave when it
/// was read; or the refusal's reason.
pub fn decide(name: &str, spec: &Value, served: Option<&Served>) -> Result<Value, String> {
    if is_ssh(spec) {
        return Ok(ssh(spec));
    }
    if is_vm(spec) {
        return Ok(vm(spec));
    }
    let class = crate::admission::tool_class(spec);
    let declared_description = spec["description"].as_str().map(str::to_string);
    let declared_parameters = spec.get("parameters").cloned();
    let description = declared_description
        .clone()
        .or_else(|| served.and_then(|s| s.description.clone()))
        .unwrap_or_else(|| format!("{name} ({class} tool)"));
    let parameters = declared_parameters.clone().or_else(|| served.and_then(|s| s.parameters.clone())).unwrap_or_else(|| json!({"type": "object"}));
    if !is_object_schema(&parameters) {
        return Err(format!(
            "{NOT_A_SCHEMA}: the parameters of {name}, {}, are not a JSON Schema whose type is object: a model's server takes a function's parameters only as an object's schema",
            crate::canon::to_string(&parameters)
        ));
    }
    let source = if served.is_some() && (declared_description.is_none() || declared_parameters.is_none()) { "served" } else { "declared" };
    let description = if class == "sandbox" { format!("{description}\n\n{PARAGRAPH}") } else { description };
    Ok(json!({"description": description, "parameters": parameters, "source": source}))
}

/// Whether a Tool's version is read from its server at the apply: an `mcp://` Tool declaring
/// neither its description nor its parameters, or only one of them (FS-641).
pub fn needs_read(spec: &Value) -> bool {
    spec["endpoint"].as_str().is_some_and(|e| e.starts_with("mcp://")) && (spec.get("description").is_none() || spec.get("parameters").is_none())
}

/// Whether a started Tool's version is read by starting its server once at the apply: one that
/// declares neither its description nor its parameters (10.3, FS-781).
pub fn needs_start(spec: &Value) -> bool {
    crate::tool_units::is_started(spec) && spec.get("description").is_none() && spec.get("parameters").is_none()
}

/// An error and every error under it, as one line: reqwest's own leaves out why it failed.
pub(crate) fn chain(e: &dyn std::error::Error) -> String {
    let mut out = e.to_string();
    let mut at = e.source();
    while let Some(s) = at {
        let text = s.to_string();
        if !out.contains(&text) {
            out.push_str(": ");
            out.push_str(&text);
        }
        at = s.source();
    }
    out
}

/// One MCP session with the Tool's server, `initialize` and `tools/list`, and the entry named
/// `name` (ARCHITECTURE.md, "The read"); the refusal's reason when it cannot be read.
pub async fn read(http: &reqwest::Client, name: &str, endpoint: &str, credential: Option<&str>) -> Result<Served, String> {
    let tools = read_list(http, name, endpoint, credential).await?;
    served_entry(name, &tools).map_err(|why| format!("{NOT_READ}: the definition of {name} could not be read from {endpoint}: {why}"))
}

/// The tools an endpoint's `tools/list` gives, in one session with its server; the refusal's
/// reason, `definition-not-read`, when it cannot be read.
pub async fn read_list(http: &reqwest::Client, name: &str, endpoint: &str, credential: Option<&str>) -> Result<Value, String> {
    let refuse = |why: String| {
        format!("{NOT_READ}: the definition of {name} could not be read from {endpoint}: {why}")
    };
    // In the endpoint's era: the modern revision, or the legacy one it falls back to (10.1).
    let mut client = crate::mcp::Http::new(http, endpoint, credential, READ_WAIT).map_err(|f| refuse(f.message))?;
    let answer = client.request("tools/list", json!({})).await.map_err(|f| refuse(f.message))?;
    if let Some(e) = answer.get("error") {
        return Err(refuse(format!("tools/list answered the error {}", crate::canon::to_string(e))));
    }
    Ok(answer["result"]["tools"].clone())
}

/// Whether a server Tool's version is read from its server at the apply: a call declares neither
/// its description nor its parameters, or only one of them (FS-873).
pub fn calls_need_read(spec: &Value) -> bool {
    spec["calls"].as_object().into_iter().flatten().any(|(_, c)| c.get("description").is_none() || c.get("parameters").is_none())
}

/// Each call's definition, `{"calls": {<call>: <definition>}}`, from the tools its server listed,
/// or none read; refused `definition-not-read` naming every call the list does not hold (FS-874).
pub fn decide_calls(name: &str, spec: &Value, tools: Option<&Value>, from: &str) -> Result<Value, String> {
    let mut out = serde_json::Map::new();
    let mut missing = Vec::new();
    for (call, _) in spec["calls"].as_object().into_iter().flatten() {
        let pair = crate::server_tools::pair_spec(name, spec, call).unwrap_or_default();
        let served = match tools {
            Some(t) => match served_entry(call, t) {
                Ok(s) => Some(s),
                Err(_) => {
                    missing.push(call.clone());
                    continue;
                }
            },
            None => None,
        };
        let named = crate::server_tools::offered(name, Some(call));
        out.insert(call.clone(), decide(&named, &pair, served.as_ref())?);
    }
    // Each call its server does not list, and none it does: the owner lists what reaches a model.
    if !missing.is_empty() {
        return Err(format!(
            "{NOT_READ}: the Tool {name} lists the call{} {}, which the tools/list of {from} holds no entry for: no version is recorded",
            if missing.len() > 1 { "s" } else { "" },
            missing.join(", "),
        ));
    }
    Ok(json!({"calls": out}))
}

/// The entry named `name` among the tools a `tools/list` gave, or why there is none.
pub fn served_entry(name: &str, tools: &Value) -> Result<Served, String> {
    let tools = tools.as_array().cloned().unwrap_or_default();
    let Some(entry) = tools.iter().find(|t| t["name"] == name) else {
        let listed: Vec<&str> = tools.iter().filter_map(|t| t["name"].as_str()).collect();
        return Err(format!("its tools/list lists no tool {name}, only {}", if listed.is_empty() { "nothing".to_string() } else { listed.join(", ") }));
    };
    Ok(Served { description: entry["description"].as_str().map(str::to_string), parameters: entry.get("inputSchema").cloned() })
}

/// The definition a Tool manifest's apply records, its server read when it needs one; None for
/// anything but a Tool, and for a manifest refused before any read — one the schema or its project
/// refuses, a version already held — and on a dry run, which reads nothing.
pub async fn at_apply(d: &Arc<Drome>, m: &Value, user: &str, dry_run: bool) -> Option<Result<Value, String>> {
    if m["kind"] != "Tool" || !m["spec"].is_object() || !d.admission.schema_reasons(m).is_empty() {
        return None;
    }
    let Ok(Ok(project)) = crate::projects::declare_into(d, user, "Tool", m) else { return None };
    let name = m["metadata"]["name"].as_str()?;
    if let Some(v) = m["metadata"]["version"].as_u64() {
        if d.db.resolve_in(&project, "Tool", name, Some(v)).ok()?.is_some() {
            return None;
        }
    }
    let spec = &m["spec"];
    // A server Tool: each call's definition, from one list of its server's when a call declares
    // either part of it no more (11.1, FS-873, FS-874).
    if crate::server_tools::is_server(spec) && spec["calls"].is_object() {
        // A kept Tool's server is started at the apply, before its version is recorded, and its
        // definitions are read from it (11.4, FS-907, FS-908).
        if crate::kept::is_kept(spec) {
            if dry_run {
                return None;
            }
            let version = match m["metadata"]["version"].as_u64() {
                Some(v) => v,
                None => d.db.versions_in(&project, "Tool", name).ok()?.iter().map(|v| v.0).max().unwrap_or(0) + 1,
            };
            if let Err(why) = crate::kept::prestart(d, &project, name, version, spec).await {
                return Some(Err(why));
            }
            if !calls_need_read(spec) {
                return Some(decide_calls(name, spec, None, ""));
            }
            let image = spec["server"]["image"].as_str().unwrap_or_default().to_string();
            let listed = match crate::kept::handle(d, &project, name, version, spec) {
                Ok(h) => h.request("tools/list", json!({})).await.map_err(|f| f.message),
                Err(f) => Err(f.message),
            };
            return Some(match listed {
                Ok(a) if a.get("result").is_some() => decide_calls(name, spec, Some(&a["result"]["tools"]), &format!("the image {image}")),
                Ok(a) => Err(format!("{NOT_READ}: the tools/list of {name}'s kept server answered the error {}", crate::canon::to_string(&a["error"]))),
                Err(why) => Err(format!("{NOT_READ}: the tools/list of {name}'s kept server: {why}")),
            });
        }
        if !calls_need_read(spec) {
            return Some(decide_calls(name, spec, None, ""));
        }
        if dry_run {
            return None;
        }
        if crate::tool_units::is_started(spec) {
            let image = spec["server"]["image"].as_str().unwrap_or_default().to_string();
            return Some(match crate::tool_units::read_list(d, name, spec).await {
                Ok(tools) => decide_calls(name, spec, Some(&tools), &format!("the image {image}")),
                Err(why) => Err(why),
            });
        }
        let credential = credential_of(d, &project, spec);
        let endpoint = spec["endpoint"].as_str().unwrap_or_default();
        return Some(match read_list(&d.http, name, endpoint, credential.as_deref()).await {
            Ok(tools) => decide_calls(name, spec, Some(&tools), endpoint),
            Err(why) => Err(why),
        });
    }
    if needs_start(spec) {
        if dry_run {
            return None;
        }
        return Some(match crate::tool_units::read_definition(d, name, spec).await {
            Ok(served) => decide(name, spec, Some(&served)),
            Err(why) => Err(why),
        });
    }
    if !needs_read(spec) {
        return Some(decide(name, spec, None));
    }
    if dry_run {
        return None;
    }
    // The credential the Tool's calls carry, as a call carries it (FS-58).
    let credential = spec["credential"].as_str().and_then(|r| {
        let (secret, version) = crate::admission::parse_ref(r).ok()?;
        let (_, manifest) = d.db.resolve_in(&project, "Secret", &secret, version).ok()??;
        manifest["spec"]["value"].as_str().map(str::to_string)
    });
    let endpoint = spec["endpoint"].as_str().unwrap_or_default();
    Some(match read(&d.http, name, endpoint, credential.as_deref()).await {
        Ok(served) => decide(name, spec, Some(&served)),
        Err(why) => Err(why),
    })
}

/// The value of the Secret a Tool names as its credential, in `project`, as a call carries it
/// (FS-58).
pub fn credential_of(d: &Drome, project: &str, spec: &Value) -> Option<String> {
    spec["credential"].as_str().and_then(|r| {
        let (secret, version) = crate::admission::parse_ref(r).ok()?;
        let (_, manifest) = d.db.resolve_in(project, "Secret", &secret, version).ok()??;
        manifest["spec"]["value"].as_str().map(str::to_string)
    })
}

/// What a model is offered for a Tool: its version's definition, or, for one recorded before

/// area 1.13, its name and class and an object's schema.
pub fn offered(name: &str, spec: &Value) -> (String, Value) {
    let d = &spec["definition"];
    match (d["description"].as_str(), d.get("parameters")) {
        (Some(description), Some(parameters)) => (description.to_string(), parameters.clone()),
        _ => (format!("{name} ({} tool)", crate::admission::tool_class(spec)), json!({"type": "object"})),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_declared_definition_is_offered_as_declared() {
        let p = json!({"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]});
        let spec = json!({"class": "reads", "endpoint": "mcp://x/mcp", "description": "Reads one probe.", "parameters": p});
        assert!(!needs_read(&spec));
        let got = decide("probe", &spec, None).unwrap();
        assert_eq!(got, json!({"description": "Reads one probe.", "parameters": p, "source": "declared"}));
        let mut stored = spec.clone();
        stored["definition"] = got;
        assert_eq!(offered("probe", &stored), ("Reads one probe.".to_string(), p));
    }

    #[test]
    fn a_tool_recorded_before_keeps_its_class_and_an_objects_schema() {
        let (d, p) = offered("probe", &json!({"class": "acts"}));
        assert_eq!(d, "probe (acts tool)");
        assert_eq!(p, json!({"type": "object"}));
    }

    #[test]
    fn a_served_definition_fills_what_is_not_declared() {
        let spec = json!({"class": "reads", "endpoint": "mcp://x/mcp", "description": "Mine."});
        assert!(needs_read(&spec));
        let served = Served { description: Some("Theirs.".into()), parameters: Some(json!({"type": "object", "required": ["id"]})) };
        let got = decide("probe", &spec, Some(&served)).unwrap();
        assert_eq!(got["description"], "Mine.");
        assert_eq!(got["parameters"]["required"], json!(["id"]));
        assert_eq!(got["source"], "served");
    }

    #[test]
    fn parameters_must_be_an_objects_schema() {
        for p in [json!({"type": "string"}), json!({"type": "object", "properties": 7}), json!("object")] {
            let spec = json!({"class": "reads", "endpoint": "mcp://x/mcp", "description": "d", "parameters": p});
            let why = decide("probe", &spec, None).unwrap_err();
            assert!(why.starts_with(NOT_A_SCHEMA), "{why}");
        }
    }

    #[test]
    fn a_sandbox_tool_ends_with_the_paragraph() {
        let spec = json!({"class": "sandbox", "sandbox": {"image": "i"}, "description": "Runs Python."});
        let got = decide("py", &spec, None).unwrap();
        let d = got["description"].as_str().unwrap();
        assert!(d.starts_with("Runs Python.\n\n"));
        assert!(d.contains("drome-input list") && d.contains("drome-input read"));
    }

    #[test]
    fn drome_defines_its_ssh_tool_and_its_vm_sandbox() {
        let spec = json!({"endpoint": "drome:ssh", "description": "The UC1 router.", "ssh": {"hosts": [{"name": "h1"}, {"name": "h2"}]}});
        let got = decide("ssh", &spec, None).unwrap();
        let d = got["description"].as_str().unwrap();
        assert!(d.contains("h1") && d.contains("h2") && d.ends_with("The UC1 router."), "{d}");
        assert_eq!(got["parameters"]["properties"]["host"]["enum"], json!(["h1", "h2"]));
        assert_eq!(got["source"], "drome");
        let spec = json!({"class": "sandbox", "description": "OpenWrt 25.12.6.", "vm": {"disk": "a", "ports": [22, 80]}});
        let got = decide("vms", &spec, None).unwrap();
        let d = got["description"].as_str().unwrap();
        let at = d.find("OpenWrt 25.12.6.").unwrap();
        for x in ["boot", "run", "vm", "put", "22", "80"] {
            assert!(d[..at].contains(x), "{x}");
        }
        assert!(d[at..].contains("drome-input list"));
        assert_eq!(got["parameters"]["properties"]["action"]["enum"], json!(["boot", "run", "vm", "put"]));
    }
}
