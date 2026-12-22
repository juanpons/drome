// SPDX-License-Identifier: Apache-2.0

//! An installed tool's skill (ARCHITECTURE.md, "An installed tool's skill (area 11.6)"; FS-936 to
//! FS-941): the skills an installation read (FS-901), served beside drome's own client skills and
//! in the same way, from the bytes drome kept, never from the server of the moment.
//!
//! - **An installed skill** is a skill of the latest version of an installed Tool that is not
//!   deleted; its entry is a client skill's (FS-441), with `tool`, `{name, version}`, beside.
//! - **Who is given it**: a member of the project that holds its Tool, and the owner; drome's own
//!   client skills are given to every caller (FS-941).
use serde_json::{Value, json};

use crate::Drome;

/// One installed skill.
#[derive(Clone, Debug)]
pub struct Installed {
    pub project: String,
    pub tool: String,
    pub version: u64,
    pub name: String,
    /// Its files: `(path, sha256, bytes)`, `SKILL.md` first.
    pub files: Vec<(String, String, u64)>,
}

/// Every project a Tool may be held in.
fn projects(d: &Drome) -> Vec<String> {
    let mut out = vec![crate::projects::DEFAULT.to_string(), crate::projects::SHARED.to_string()];
    for p in crate::projects::names(&d.db).unwrap_or_default() {
        if !out.contains(&p) {
            out.push(p);
        }
    }
    out
}

/// Every installed skill, in every project.
pub fn all(d: &Drome) -> Vec<Installed> {
    let mut out = Vec::new();
    for project in projects(d) {
        for tool in d.db.names_in(&project, "Tool").unwrap_or_default() {
            let Ok(Some((version, manifest))) = d.db.resolve_in(&project, "Tool", &tool, None) else { continue };
            if d.db.version_deleted(&project, "Tool", &tool, version).ok().flatten().is_some() {
                continue;
            }
            for (name, mut files) in crate::install::kept_skills(&manifest["spec"]) {
                files.sort_by_key(|(p, _, _)| (p != "SKILL.md", p.clone()));
                out.push(Installed { project: project.clone(), tool: tool.clone(), version, name, files });
            }
        }
    }
    out
}

/// The project and the Tool that serve the installed skill `name`, if one does.
pub fn holder(d: &Drome, name: &str) -> Option<(String, String)> {
    all(d).into_iter().find(|i| i.name == name).map(|i| (i.project, i.tool))
}

/// The installed skills `user` is given: those of the projects it is a member of, every one for
/// the owner (FS-941).
pub fn visible(d: &Drome, user: &str) -> Vec<Installed> {
    let owner = crate::projects::is_owner(d, user);
    all(d)
        .into_iter()
        .filter(|i| owner || crate::projects::entry(&d.db, &i.project, user).ok().flatten().is_some())
        .collect()
}

/// A file of an installed skill, from drome's store.
pub fn file(d: &Drome, i: &Installed, path: &str) -> Option<Vec<u8>> {
    let (_, digest, _) = i.files.iter().find(|(p, _, _)| p == path)?;
    d.store.get(digest.strip_prefix("sha256:").unwrap_or(digest)).ok().flatten()
}

/// Its entry, as a client skill's is (FS-441), with its Tool (FS-936).
pub fn entry(d: &Drome, i: &Installed) -> Value {
    let front = file(d, i, "SKILL.md").and_then(|b| String::from_utf8(b).ok()).and_then(|t| crate::skills::frontmatter(&t).ok()).unwrap_or(Value::Null);
    let resources: Vec<Value> = i
        .files
        .iter()
        .map(|(path, digest, bytes)| {
            let digest = if digest.starts_with("sha256:") { digest.clone() } else { format!("sha256:{digest}") };
            json!({"uri": crate::skills::uri(&i.name, path), "digest": digest, "size": bytes})
        })
        .collect();
    json!({"uri": crate::skills::uri(&i.name, "SKILL.md"), "frontmatter": front, "resources": resources, "tool": {"name": i.tool, "version": i.version}})
}
