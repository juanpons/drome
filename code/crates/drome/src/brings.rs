// SPDX-License-Identifier: Apache-2.0

//! What a tool brings (ARCHITECTURE.md, "What a tool brings (area 11.2)"; specs/TOOLS.md, T-15 and
//! T-16): its template, a `Tool` manifest of its name and its calls alone, served as the resource
//! `drome://tool.yaml`, and its skills, each under `skill://<name>/`. `drome tool check` reads
//! them to judge the two rules, and an installation (area 11.3) to apply the Tool.
//!
//! - **Reading**: `resources/list`, every page of it, then `resources/read` of the template and of
//!   each file of a skill. A server that answers the list with an error, `method not found` among
//!   them, or lists neither, brings nothing.
//! - **The template** is YAML matching SCHEMA.yaml's `toolTemplate`, compiled in with the schema,
//!   and lists no call the server's `tools/list` does not.
//! - **A skill** has a `SKILL.md` beginning with YAML frontmatter whose `name` is the skill's and
//!   whose `description` is 1 to 1,024 characters (FS-442).
use std::collections::BTreeMap;

use base64::Engine;
use serde_json::{Value, json};

/// The template's resource (T-15).
pub const TEMPLATE_URI: &str = "drome://tool.yaml";
/// What a skill's resources begin with (T-16).
pub const SKILL_PREFIX: &str = "skill://";
/// How many pages of `resources/list` are read at most.
const PAGES: usize = 50;

/// A server one asks: a request of the modern revision and its JSON-RPC answer, or why there is
/// none.
pub(crate) trait Asks {
    async fn ask(&mut self, method: &str, params: Value) -> Result<Value, String>;
}

impl Asks for crate::mcp::Http {
    async fn ask(&mut self, method: &str, params: Value) -> Result<Value, String> {
        self.request(method, params).await.map_err(|f| f.message)
    }
}

impl Asks for crate::tool_units::Server {
    async fn ask(&mut self, method: &str, params: Value) -> Result<Value, String> {
        self.request(method, params).await.map_err(|f| f.message)
    }
}

/// What a server brings, as read.
#[derive(Debug, Default)]
pub struct Brought {
    /// Why `resources/list` gave nothing: an error, or no answer. None when it was answered.
    pub unlisted: Option<String>,
    /// The template's text, or why it could not be read; None when it is not listed.
    pub template: Option<Result<String, String>>,
    /// Each skill's files by path, each its bytes or why it could not be read.
    pub skills: BTreeMap<String, BTreeMap<String, Result<Vec<u8>, String>>>,
}

impl Brought {
    /// Whether it brings anything: a template or a skill listed.
    pub fn brings(&self) -> bool {
        self.template.is_some() || !self.skills.is_empty()
    }
}

/// The text of what `resources/read` answered for `uri`: its first content's `text`, or its
/// `blob` decoded.
fn content(answer: &Value, uri: &str) -> Result<Vec<u8>, String> {
    if let Some(e) = answer.get("error") {
        return Err(format!("resources/read of {uri} answered the error {}", crate::canon::to_string(e)));
    }
    let contents = answer["result"]["contents"].as_array().cloned().unwrap_or_default();
    let first = contents.iter().find(|c| c["uri"] == uri).or(contents.first()).ok_or_else(|| format!("resources/read of {uri} answered no contents"))?;
    if let Some(t) = first["text"].as_str() {
        return Ok(t.as_bytes().to_vec());
    }
    if let Some(b) = first["blob"].as_str() {
        return base64::engine::general_purpose::STANDARD.decode(b).map_err(|e| format!("resources/read of {uri} answered a blob that is not base64: {e}"));
    }
    Err(format!("resources/read of {uri} answered a content with neither text nor blob"))
}

/// Reads what `server` brings: its resource list, the template and every skill's files.
pub(crate) async fn read<A: Asks>(server: &mut A) -> Brought {
    let mut out = Brought::default();
    let mut uris = Vec::new();
    let mut cursor: Option<String> = None;
    for _ in 0..PAGES {
        let params = match &cursor {
            Some(c) => json!({"cursor": c}),
            None => json!({}),
        };
        let answer = match server.ask("resources/list", params).await {
            Ok(a) => a,
            Err(e) => {
                out.unlisted = Some(format!("resources/list: {e}"));
                return out;
            }
        };
        if let Some(e) = answer.get("error") {
            out.unlisted = Some(format!("resources/list answered the error {}", crate::canon::to_string(e)));
            return out;
        }
        for r in answer["result"]["resources"].as_array().into_iter().flatten() {
            if let Some(u) = r["uri"].as_str() {
                uris.push(u.to_string());
            }
        }
        cursor = answer["result"]["nextCursor"].as_str().map(str::to_string);
        if cursor.is_none() {
            break;
        }
    }
    for uri in uris {
        let is_template = uri == TEMPLATE_URI;
        let skill = uri.strip_prefix(SKILL_PREFIX).and_then(|rest| rest.split_once('/')).filter(|(n, p)| !n.is_empty() && !p.is_empty());
        if !is_template && skill.is_none() {
            continue;
        }
        let got = match server.ask("resources/read", json!({"uri": uri})).await {
            Ok(a) => content(&a, &uri),
            Err(e) => Err(format!("resources/read of {uri}: {e}")),
        };
        if is_template {
            out.template = Some(got.and_then(|b| String::from_utf8(b).map_err(|_| format!("{TEMPLATE_URI} is not UTF-8 text"))));
        } else if let Some((name, path)) = skill {
            out.skills.entry(name.to_string()).or_default().insert(path.to_string(), got);
        }
    }
    out
}

/// The template `text` as JSON, checked (T-15): YAML, matching `toolTemplate`, and listing no
/// call `tools` lacks, when `tools` is given; or what is wrong with it, naming the field or the
/// call.
pub fn template(admission: &crate::admission::Admission, text: &str, tools: Option<&Value>) -> Result<Value, String> {
    let doc: serde_yaml::Value = serde_yaml::from_str(text).map_err(|e| format!("the template {TEMPLATE_URI} is not YAML: {e}"))?;
    let doc: Value = serde_json::to_value(doc).map_err(|e| format!("the template {TEMPLATE_URI} is not plain data: {e}"))?;
    let wrong = admission.template_reasons(&doc);
    if !wrong.is_empty() {
        return Err(format!("the template {TEMPLATE_URI} does not match the schema's toolTemplate: {}", wrong.join("; ")));
    }
    if let Some(tools) = tools {
        let listed: Vec<&str> = tools.as_array().into_iter().flatten().filter_map(|t| t["name"].as_str()).collect();
        let absent: Vec<&String> = doc["spec"]["calls"].as_object().into_iter().flatten().map(|(c, _)| c).filter(|c| !listed.contains(&c.as_str())).collect();
        if !absent.is_empty() {
            let names: Vec<&str> = absent.iter().map(|s| s.as_str()).collect();
            return Err(format!("the template {TEMPLATE_URI} lists the call{} {}, which the server's tools/list does not", if names.len() > 1 { "s" } else { "" }, names.join(", ")));
        }
    }
    Ok(doc)
}

/// The skill `name`'s frontmatter, checked as FS-442 has it (T-16), or what is wrong with it,
/// naming the skill.
pub fn skill(name: &str, files: &BTreeMap<String, Result<Vec<u8>, String>>) -> Result<Value, String> {
    if let Some((path, Err(e))) = files.iter().find(|(_, f)| f.is_err()) {
        return Err(format!("the skill {name}'s file {path} could not be read: {e}"));
    }
    let Some(Ok(bytes)) = files.get("SKILL.md") else {
        return Err(format!("the skill {name} serves no skill://{name}/SKILL.md"));
    };
    let text = std::str::from_utf8(bytes).map_err(|_| format!("the skill {name}'s SKILL.md is not UTF-8 text"))?;
    let front = crate::skills::frontmatter(text).map_err(|e| format!("the skill {name}'s SKILL.md is no Agent Skill: {e}"))?;
    if front["name"] != name {
        return Err(format!("the skill {name}'s SKILL.md names itself {} in its frontmatter, not {name}, its folder's name", front["name"]));
    }
    let n = front["description"].as_str().map(|d| d.chars().count());
    if !n.is_some_and(|n| (1..=1024).contains(&n)) {
        return Err(format!("the skill {name}'s SKILL.md has a description of {} characters in its frontmatter, not 1 to 1,024", n.unwrap_or(0)));
    }
    Ok(front)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn files(text: &str) -> BTreeMap<String, Result<Vec<u8>, String>> {
        BTreeMap::from([("SKILL.md".to_string(), Ok(text.as_bytes().to_vec()))])
    }

    #[test]
    fn a_template_is_a_tool_of_its_name_and_its_calls_alone() {
        let a = crate::admission::Admission::new();
        let good = "apiVersion: drome/v0\nkind: Tool\nmetadata: { name: probe-kit }\nspec:\n  calls:\n    probe: { class: reads }\n";
        let tools = json!([{"name": "probe"}]);
        assert_eq!(template(&a, good, Some(&tools)).unwrap()["metadata"]["name"], "probe-kit");
        assert!(template(&a, "{ not: yaml: [", None).unwrap_err().contains("not YAML"));
        let endpoint = good.replace("spec:\n", "spec:\n  endpoint: mcp://h/mcp\n");
        assert!(template(&a, &endpoint, None).unwrap_err().contains("endpoint"));
        let acts = good.replace("{ class: reads }", "{ class: acts, riskClass: r }");
        let why = template(&a, &acts, None).unwrap_err();
        assert!(why.contains("probe") && why.contains("compensation"), "{why}");
        let absent = good.replace("probe: { class: reads }", "probe: { class: reads }\n    absent: { class: reads }");
        assert!(template(&a, &absent, Some(&tools)).unwrap_err().contains("absent"));
    }

    #[test]
    fn a_skill_names_itself_and_says_what_it_is_for() {
        assert!(skill("kit", &files("---\nname: kit\ndescription: Uses kit.\n---\nbody")).is_ok());
        assert!(skill("kit", &files("---\nname: other\ndescription: d\n---\n")).unwrap_err().contains("kit"));
        assert!(skill("kit", &files("no frontmatter")).unwrap_err().contains("kit"));
        assert!(skill("kit", &files("---\nname: kit\n---\n")).unwrap_err().contains("description"));
    }
}
