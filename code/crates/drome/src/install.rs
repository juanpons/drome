// SPDX-License-Identifier: Apache-2.0

//! Installing a tool (ARCHITECTURE.md, "Installing a tool (area 11.3)"; FS-894 to FS-905):
//! `POST /v0/install` names where a tool's server is, reads its template and its skills from it,
//! and applies the `Tool` at once, by the code that applies any Tool.
//!
//! - **The order**: the caller is the owner; `spec` holds the server's part alone; the server is
//!   reached, or started once in a unit of its own; `resources/list`; the template is read and
//!   validated; each skill's files are read and its `SKILL.md` checked, and its name is one drome
//!   does not serve already (FS-938); `tools/list`; the manifest is built from the arguments and
//!   the template; and it is applied, every refusal of an apply a refusal of the installation.
//!   Nothing is recorded until the apply succeeds.
//! - **`installed`** is recorded in the version's spec, as a definition is (1.13): `{at,
//!   template, calls: {<call>: {definition}}, skills: {<name>: [{path, sha256, bytes}]}}`, each a
//!   SHA-256 digest; a skill's files are kept in drome's store, by digest.
//! - **The comparison** (FS-903, FS-904): before a call of an installed Tool, its server's
//!   `tools/list` against what the version recorded, an endpoint's at most once in 60 seconds, in
//!   memory; a version found to differ is `changed`, durably, and is called no more.
use std::collections::HashMap;
use std::sync::{Arc, LazyLock, Mutex};
use std::time::Duration;

use axum::Json;
use axum::extract::{ConnectInfo, State};
use axum::http::StatusCode;
use serde_json::{Map, Value, json};

use crate::Drome;
use crate::api::{ApiError, Peer, user_name};
use crate::brings::Asks;

pub const NOT_READ: &str = "template-not-read";
pub const NOT_THE_SERVERS: &str = "not-the-servers";
pub const TWICE: &str = "server-named-twice";
pub const SKILL_NOT_READ: &str = "skill-not-read";
pub const NAME_TAKEN: &str = "skill-name-taken";
pub const CHANGED: &str = "tool-changed";
/// How long an endpoint's comparison stands (FS-903).
const COMPARED_FOR: Duration = Duration::from_secs(60);
/// How long a server is given to answer each request of an installation.
const WAIT: Duration = Duration::from_secs(30);

fn refuse(status: StatusCode, code: &'static str, why: impl std::fmt::Display) -> ApiError {
    ApiError::new(status, code, format!("{code}: {why}"))
}

/// The reason codes an apply refuses with, as an installation's error names them.
const APPLY_CODES: &[&str] = &[
    crate::definitions::NOT_READ,
    crate::definitions::NOT_A_SCHEMA,
    crate::server_tools::NAME_TOO_LONG,
    crate::server_tools::NOT_ONE_CALL,
    crate::server_tools::UNKNOWN_CALL,
    "server-not-started",
    "version-exists",
    "kind-not-permitted",
    "not-a-member",
    "reserved-name",
];

/// An apply's refusal as an installation's: its first reason's code, every reason given.
fn refused(reasons: Vec<String>) -> ApiError {
    let code = reasons.iter().find_map(|r| APPLY_CODES.iter().find(|c| r.starts_with(*c) || r.contains(&format!(": {c}:")))).copied().unwrap_or("refused");
    ApiError { status: StatusCode::UNPROCESSABLE_ENTITY, error: code, reasons, extra: Default::default() }
}

/// A server an installation reads: at an endpoint, or started once in a unit.
enum Reached {
    Http(Box<crate::mcp::Http>),
    Unit(Box<crate::tool_units::Server>),
}

impl Asks for Reached {
    async fn ask(&mut self, method: &str, params: Value) -> Result<Value, String> {
        match self {
            Reached::Http(h) => h.ask(method, params).await,
            Reached::Unit(s) => s.ask(method, params).await,
        }
    }
}

/// The SHA-256 digest of a call's definition as its server listed it (FS-902): of the JSON of
/// `{description, inputSchema}`, its keys sorted and no insignificant whitespace, in UTF-8.
pub fn definition_digest(entry: &Value) -> String {
    let def = json!({"description": entry.get("description").cloned().unwrap_or(Value::Null), "inputSchema": entry.get("inputSchema").cloned().unwrap_or(Value::Null)});
    crate::canon::sha256(&crate::canon::to_vec(&def))
}

/// The skills an installed Tool's latest version keeps, each name with its files `(path, sha256,
/// bytes)`: what area 11.6 serves.
pub fn kept_skills(spec: &Value) -> Vec<(String, Vec<(String, String, u64)>)> {
    spec["installed"]["skills"]
        .as_object()
        .into_iter()
        .flatten()
        .map(|(name, files)| {
            let files = files
                .as_array()
                .into_iter()
                .flatten()
                .filter_map(|f| Some((f["path"].as_str()?.to_string(), f["sha256"].as_str()?.to_string(), f["bytes"].as_u64()?)))
                .collect();
            (name.clone(), files)
        })
        .collect()
}

/// `POST /v0/install` (FS-894 to FS-901): the owner's alone, refused `not-the-owner` before any
/// request is sent (FS-899). The answer: `{tool, project, version, calls: [{name, class,
/// riskClass}], skills: [<name>]}` (FS-895).
pub async fn install(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, body: axum::body::Bytes) -> Result<Json<Value>, ApiError> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    if !crate::projects::is_owner(&d, &user) {
        return Err(refuse(StatusCode::FORBIDDEN, "not-the-owner", format!("{user} is not the owner, who alone installs a tool: an installation makes drome reach an address, or start an image, at a person's word (FS-899)")));
    }
    let b: Value = serde_json::from_slice(&body).map_err(|e| refuse(StatusCode::BAD_REQUEST, "malformed", format!("the body is not JSON: {e}")))?;
    let text = |k: &str| b[k].as_str().filter(|s| !s.is_empty()).map(str::to_string);
    let endpoint = text("endpoint");
    let image = text("image");
    let command: Vec<String> = b["command"].as_array().into_iter().flatten().filter_map(|c| c.as_str().map(str::to_string)).collect();
    match (&endpoint, &image) {
        (Some(_), Some(_)) | (None, None) => {
            return Err(refuse(StatusCode::BAD_REQUEST, "malformed", "an installation names an endpoint, or an image and its command: one of the two"));
        }
        (None, Some(_)) if command.is_empty() => return Err(refuse(StatusCode::BAD_REQUEST, "malformed", "an installation by an image names its command")),
        _ => {}
    }
    // What is a call's comes from the tool, and what is the server's from the owner (FS-898).
    let spec = match &b["spec"] {
        Value::Null => Map::new(),
        Value::Object(m) => m.clone(),
        _ => return Err(refuse(StatusCode::BAD_REQUEST, "malformed", "an installation's spec is an object")),
    };
    for k in spec.keys() {
        if k == "calls" || crate::server_tools::CALL_FIELDS.contains(&k.as_str()) {
            return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, NOT_THE_SERVERS, format!("the spec names {k}, which is a call's: the calls and what is each call's are the tool's template's, and the spec holds the server's part alone")));
        }
        if k == "endpoint" || k == "server" {
            return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, TWICE, format!("the spec names {k}, and the installation names where the server is already: it is named once")));
        }
    }
    let keep = b["keep"] == true;
    let state_mib = b["stateMiB"].as_u64();
    if endpoint.is_some() && (keep || state_mib.is_some()) {
        return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, "malformed", "keep and stateMiB are a started Tool's server's: an installation at an endpoint takes neither"));
    }
    let named = text("name");
    let project_named = text("project");
    let credential = text("credential");
    let outside = b["outside"] == true;
    // The project, as an apply of a Tool by the owner reads it (FS-516).
    let probe = json!({"apiVersion": "drome/v0", "kind": "Tool", "metadata": {"name": named.clone().unwrap_or_else(|| "tool".into()), "project": project_named}, "spec": {}});
    let mut probe = probe;
    if probe["metadata"]["project"].is_null() {
        probe["metadata"].as_object_mut().map(|m| m.remove("project"));
    }
    let project = match crate::projects::declare_into(&d, &user, "Tool", &probe).map_err(ApiError::internal)? {
        Ok(p) => p,
        Err(reasons) => return Err(refused(reasons)),
    };

    // The server's part, as the Tool will hold it.
    let mut server_part = spec.clone();
    if let Some(c) = &credential {
        server_part.insert("credential".into(), json!(c));
    }
    if outside {
        server_part.insert("outside".into(), json!(true));
    }
    match (&endpoint, &image) {
        (Some(e), _) => {
            server_part.insert("endpoint".into(), json!(e));
        }
        (_, Some(i)) => {
            let mut server = json!({"image": i, "command": command});
            if keep {
                server["keep"] = json!(true);
            }
            if let Some(m) = state_mib {
                server["stateMiB"] = json!(m);
            }
            server_part.insert("server".into(), server);
        }
        _ => {}
    }
    let server_spec = Value::Object(server_part.clone());
    let credential_value = crate::definitions::credential_of(&d, &project, &server_spec);
    let label = named.clone().unwrap_or_else(|| "the tool".into());

    // Reached, or started once (FS-896).
    let mut reached = match (&endpoint, &image) {
        (Some(e), _) => match crate::mcp::Http::new(&d.http, e, credential_value.as_deref(), WAIT) {
            Ok(h) => Reached::Http(Box::new(h)),
            Err(f) => return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, NOT_READ, format!("the server {e} could not be reached: {}", f.message))),
        },
        (_, Some(i)) => {
            let mut resources = json!({});
            for k in ["cpus", "memoryMiB"] {
                if let Some(v) = spec.get("resources").and_then(|r| r.get(k)) {
                    resources[k] = v.clone();
                }
            }
            let timeout = crate::gateway::timeout_of(&server_spec);
            let arguments = json!({});
            let call = crate::tool_units::Call {
                tool: &label,
                call: None,
                server: &server_spec["server"],
                resources,
                max_run_seconds: None,
                wait_seconds: timeout.as_secs(),
                timeout: timeout.min(WAIT.max(Duration::from_secs(1))).max(Duration::from_secs(5)),
                arguments: &arguments,
                artifacts: &[],
                with_state: false,
                with_gpus: false,
                kept_state: None,
            };
            match crate::tool_units::start(&d, crate::tool_units::Owner::unit_of(&d, "install", &project, named.as_deref().unwrap_or("tool"), None, &format!("the installation of the image {i}")), call).await {
                Ok(s) => Reached::Unit(Box::new(s)),
                Err(f) => return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, NOT_READ, format!("the server of the image {i} could not be started: {}", f.message))),
            }
        }
        _ => unreachable!("checked"),
    };
    let from = endpoint.clone().unwrap_or_else(|| format!("the image {}", image.clone().unwrap_or_default()));
    let read = read_all(&d, &mut reached, &from).await;
    if let Reached::Unit(s) = reached {
        s.close(&d, "", false).await;
    }
    let (template_text, doc, skills, tools) = read?;

    let name = named.clone().or_else(|| doc["metadata"]["name"].as_str().map(str::to_string)).unwrap_or_default();
    // A skill's name is one drome does not serve already (FS-938): drome's own, or another
    // Tool's installed in any project; a new version of this Tool takes its own place.
    for skill in skills.keys() {
        if crate::skills::find(skill).is_some() {
            return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, NAME_TAKEN, format!("the tool serves the skill {skill}, the name of a client skill of drome's own: one name is one skill")));
        }
        if let Some((p, t)) = crate::installed_skills::holder(&d, skill) {
            if !(p == project && t == name) {
                return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, NAME_TAKEN, format!("the tool serves the skill {skill}, which the Tool {t} of the project {p} serves already: one name is one skill")));
            }
        }
    }
    // Its skills' files, kept by digest (FS-901).
    let mut kept = Map::new();
    for (skill, files) in &skills {
        let mut list = Vec::new();
        for (path, bytes) in files {
            let digest = d.store.put(bytes).map_err(ApiError::internal)?;
            list.push(json!({"path": path, "sha256": digest, "bytes": bytes.len()}));
        }
        kept.insert(skill.clone(), Value::Array(list));
    }
    let mut spec_out = server_part;
    spec_out.insert("calls".into(), doc["spec"]["calls"].clone());
    // The next version of that name in the project (FS-894, FS-905).
    let next = d.db.versions_in(&project, "Tool", &name).map_err(ApiError::internal)?.iter().map(|v| v.0).max().unwrap_or(0) + 1;
    let mut manifest = json!({"apiVersion": "drome/v0", "kind": "Tool", "metadata": {"name": name, "version": next, "project": project}, "spec": Value::Object(spec_out)});
    if project.is_empty() {
        manifest["metadata"].as_object_mut().map(|m| m.remove("project"));
    }
    // Each call's definition from the list read, in place of a second read at the apply.
    let mut definition = match crate::definitions::decide_calls(&name, &manifest["spec"], Some(&tools), &from) {
        Ok(def) => def,
        Err(why) => {
            let checked = crate::api::apply_one(&d, &manifest, &user, true).map_err(ApiError::internal)?;
            let mut reasons = checked.reasons;
            if reasons.is_empty() {
                reasons.push(why);
            }
            return Err(refused(reasons));
        }
    };
    let mut calls = Map::new();
    for (call, _) in manifest["spec"]["calls"].as_object().into_iter().flatten() {
        if let Some(entry) = tools.as_array().into_iter().flatten().find(|t| t["name"] == call.as_str()) {
            calls.insert(call.clone(), json!({"definition": definition_digest(entry)}));
        }
    }
    definition["installed"] = json!({
        "at": crate::db::now(),
        "template": crate::canon::sha256(template_text.as_bytes()),
        "calls": calls,
        "skills": kept,
    });
    // A kept server is started before its version is recorded (11.4, FS-906 to FS-908).
    let kept = crate::kept::is_kept(&manifest["spec"]);
    if kept {
        if let Err(why) = crate::kept::prestart(&d, &project, &name, next, &manifest["spec"]).await {
            return Err(refused(vec![why]));
        }
    }
    let answer = crate::api::apply_tool(&d, &manifest, &user, false, Ok(definition));
    if kept {
        crate::kept::settle_apply(&d, &user, &manifest, answer.as_ref().ok()).await;
    }
    let answer = answer.map_err(ApiError::internal)?;
    if answer.outcome != "registered" {
        return Err(refused(answer.reasons));
    }
    let version = answer.version.unwrap_or_default();
    let listed: Vec<Value> = manifest["spec"]["calls"]
        .as_object()
        .into_iter()
        .flatten()
        .map(|(c, v)| {
            let class = crate::admission::tool_class(v);
            let mut e = json!({"name": c, "class": class});
            if class == "acts" {
                e["riskClass"] = v["riskClass"].clone();
            }
            e
        })
        .collect();
    d.log(format!("{user} installed the Tool {name} version {version} in {} from {from}", if project.is_empty() { "drome" } else { &project }));
    Ok(Json(json!({"tool": name, "project": project, "version": version, "calls": listed, "skills": skills.keys().collect::<Vec<_>>()})))
}

/// The template, its document, the skills' files and the tools a server lists, read in the
/// installation's order; or the refusal.
async fn read_all(d: &Drome, server: &mut Reached, from: &str) -> Result<(String, Value, std::collections::BTreeMap<String, Vec<(String, Vec<u8>)>>, Value), ApiError> {
    let brought = crate::brings::read(server).await;
    let text = match brought.template {
        None => {
            let why = brought.unlisted.unwrap_or_else(|| "its resources/list lists none".into());
            return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, NOT_READ, format!("{from} serves no template, {}: {why}", crate::brings::TEMPLATE_URI)));
        }
        Some(Err(e)) => return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, NOT_READ, format!("the template {} of {from} could not be read: {e}", crate::brings::TEMPLATE_URI))),
        Some(Ok(t)) => t,
    };
    // A call the server does not list is the apply's to refuse, definition-not-read (FS-897).
    let doc = crate::brings::template(&d.admission, &text, None).map_err(|e| refuse(StatusCode::UNPROCESSABLE_ENTITY, NOT_READ, format!("{from}: {e}")))?;
    let mut skills = std::collections::BTreeMap::new();
    for (name, files) in &brought.skills {
        if let Err(e) = crate::brings::skill(name, files) {
            return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, SKILL_NOT_READ, format!("{from}: {e}")));
        }
        skills.insert(name.clone(), files.iter().map(|(p, f)| (p.clone(), f.clone().unwrap_or_default())).collect());
    }
    let listed = server.ask("tools/list", json!({})).await.map_err(|e| refuse(StatusCode::UNPROCESSABLE_ENTITY, crate::definitions::NOT_READ, format!("the tools/list of {from}: {e}")))?;
    if let Some(e) = listed.get("error") {
        return Err(refuse(StatusCode::UNPROCESSABLE_ENTITY, crate::definitions::NOT_READ, format!("the tools/list of {from} answered the error {}", crate::canon::to_string(e))));
    }
    Ok((text, doc, skills, listed["result"]["tools"].clone()))
}

// --- the comparison (FS-903 to FS-905)

/// When each installed endpoint Tool version was last compared, in memory: after a restart the
/// next call compares.
static COMPARED: LazyLock<Mutex<HashMap<(String, String, u64), std::time::SystemTime>>> = LazyLock::new(|| Mutex::new(HashMap::new()));

/// Whether a Tool version's spec is an installed one's, which is compared.
pub fn is_installed(spec: &Value) -> bool {
    spec["installed"].is_object()
}

/// The calls whose definition `tools`, a server's list, gives otherwise than the version
/// recorded, or no longer lists.
pub fn differing(spec: &Value, tools: &Value) -> Vec<String> {
    let mut out = Vec::new();
    for (call, rec) in spec["installed"]["calls"].as_object().into_iter().flatten() {
        let recorded = rec["definition"].as_str().unwrap_or_default();
        match tools.as_array().into_iter().flatten().find(|t| t["name"] == call.as_str()) {
            Some(entry) if definition_digest(entry) == recorded => {}
            _ => out.push(call.clone()),
        }
    }
    out
}

/// The failure of a call of a version that reads `changed` (FS-903).
pub fn changed_failure(tool: &str, call: &str, calls: &[String]) -> crate::mcp::Failure {
    crate::mcp::Failure::policy(format!(
        "{CHANGED}: the Tool {tool} serves another definition of {} than its installation recorded, so its call {call} is not made: the owner installs it again to take the new one",
        calls.join(", ")
    ))
    .unsent()
}

/// Whether the version of `tool` reads `changed`, and of which calls: refused before any request.
pub fn changed_of(d: &Drome, project: &str, tool: &str, version: u64) -> Option<Vec<String>> {
    d.db.tool_changed(project, tool, version).ok().flatten().map(|(_, calls)| calls)
}

/// Compares an installed endpoint Tool before a call, where it was not compared in the last 60
/// seconds: one `tools/list` on `conn`. A version that differs is recorded `changed`.
pub async fn compare_endpoint(d: &Drome, project: &str, tool: &str, version: u64, spec: &Value, conn: &mut crate::mcp::Http) -> Result<(), Vec<String>> {
    let key = (project.to_string(), tool.to_string(), version);
    // On drome's durable clock, which a test moves (FS-903).
    if COMPARED.lock().unwrap().get(&key).is_some_and(|at| crate::db::clock().duration_since(*at).is_ok_and(|age| age < COMPARED_FOR)) {
        return Ok(());
    }
    let listed = match conn.request("tools/list", json!({})).await {
        Ok(a) => a,
        // A server that cannot be reached is the call's to find: it fails as it does.
        Err(_) => return Ok(()),
    };
    COMPARED.lock().unwrap().insert(key, crate::db::clock());
    let differ = differing(spec, &listed["result"]["tools"]);
    if differ.is_empty() {
        return Ok(());
    }
    let _ = d.db.set_tool_changed(project, tool, version, &differ);
    d.log(format!("the installed Tool {tool} version {version} serves another definition of {}: it reads changed", differ.join(", ")));
    Err(differ)
}

/// Compares an installed started Tool in its call's unit: one `tools/list` before the call
/// (FS-904).
pub async fn compare_unit(d: &Drome, project: &str, tool: &str, version: u64, spec: &Value, s: &mut crate::tool_units::Server) -> Result<(), Vec<String>> {
    let Ok(listed) = s.request("tools/list", json!({})).await else { return Ok(()) };
    let differ = differing(spec, &listed["result"]["tools"]);
    if differ.is_empty() {
        return Ok(());
    }
    let _ = d.db.set_tool_changed(project, tool, version, &differ);
    d.log(format!("the installed Tool {tool} version {version} serves another definition of {}: it reads changed", differ.join(", ")));
    Err(differ)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_definition_is_digested_as_sorted_compact_json() {
        let e = json!({"name": "read", "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}}, "description": "Reads."});
        let text = r#"{"description":"Reads.","inputSchema":{"properties":{"id":{"type":"string"}},"type":"object"}}"#;
        assert_eq!(definition_digest(&e), crate::canon::sha256(text.as_bytes()));
        let spec = json!({"installed": {"calls": {"read": {"definition": definition_digest(&e)}, "gone": {"definition": "x"}}}});
        assert_eq!(differing(&spec, &json!([e])), vec!["gone".to_string()]);
    }
}
