// SPDX-License-Identifier: Apache-2.0

//! What section 11 keeps in the database beside a Tool's versions (OPEN.md, OQ-79): an installed
//! version that served another definition (FS-903), a kept server's starts and ends (FS-910,
//! FS-911), and the direct calls of a project (FS-924, FS-925).
use rusqlite::{OptionalExtension, params};
use serde_json::{Value, json};

use crate::db::Db;

/// A kept server as recorded: its state, since when, its starts and the times of its last ends.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct KeptRow {
    pub state: String,
    pub since: String,
    pub starts: u64,
    pub ends: Vec<String>,
}

/// A direct call as recorded.
#[derive(Clone, Debug, PartialEq)]
pub struct DirectCall {
    pub id: String,
    pub project: String,
    pub caller: String,
    pub tool: String,
    pub version: u64,
    pub call: String,
    pub at: String,
    pub ended: Option<String>,
    pub outcome: String,
    /// For a judging call (12.1, FS-951): the Check whose call it is, `<check>@<version>`, and the
    /// job whose output it judged. None for a direct call.
    pub check: Option<String>,
    pub job: Option<String>,
}

impl DirectCall {
    /// As `calls` with `made` lists it (FS-924): the reference, `<tool>.<call>`, as `call`.
    pub fn to_json(&self) -> Value {
        let mut v = json!({"id": self.id, "caller": self.caller, "call": format!("{}.{}", self.tool, self.call), "tool": self.tool,
               "version": self.version, "at": self.at, "ended": self.ended, "outcome": self.outcome, "project": self.project});
        // A judging call is its Check's (FS-951).
        if let Some(check) = &self.check {
            v["check"] = json!(check);
            v["job"] = json!(self.job);
        }
        v
    }
}

impl Db {
    /// When the installed Tool version was found to serve another definition, and of which calls.
    pub fn tool_changed(&self, project: &str, name: &str, version: u64) -> rusqlite::Result<Option<(String, Vec<String>)>> {
        let conn = self.reader.lock().unwrap();
        let row: Option<(String, String)> = conn
            .query_row(
                "SELECT at, calls FROM tool_changed WHERE project = ?1 AND name = ?2 AND version = ?3",
                params![project, name, version as i64],
                |r| Ok((r.get(0)?, r.get(1)?)),
            )
            .optional()?;
        Ok(row.map(|(at, calls)| (at, serde_json::from_str(&calls).unwrap_or_default())))
    }

    /// Records that the version serves another definition of `calls`: once, its first finding kept.
    pub fn set_tool_changed(&self, project: &str, name: &str, version: u64, calls: &[String]) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "INSERT OR IGNORE INTO tool_changed (project, name, version, at, calls) VALUES (?1, ?2, ?3, ?4, ?5)",
            params![project, name, version as i64, crate::db::now(), serde_json::to_string(calls).unwrap_or_default()],
        )?;
        Ok(())
    }

    pub fn kept(&self, project: &str, name: &str, version: u64) -> rusqlite::Result<Option<KeptRow>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT state, since, starts, ends FROM kept_server WHERE project = ?1 AND name = ?2 AND version = ?3",
            params![project, name, version as i64],
            |r| {
                let ends: String = r.get(3)?;
                Ok(KeptRow { state: r.get(0)?, since: r.get(1)?, starts: r.get::<_, i64>(2)? as u64, ends: serde_json::from_str(&ends).unwrap_or_default() })
            },
        )
        .optional()
    }

    pub fn set_kept(&self, project: &str, name: &str, version: u64, row: &KeptRow) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "INSERT INTO kept_server (project, name, version, state, since, starts, ends) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7) \
             ON CONFLICT (project, name, version) DO UPDATE SET state = excluded.state, since = excluded.since, \
             starts = excluded.starts, ends = excluded.ends",
            params![project, name, version as i64, row.state, row.since, row.starts as i64, serde_json::to_string(&row.ends).unwrap_or_default()],
        )?;
        Ok(())
    }

    pub fn insert_direct_call(&self, c: &DirectCall) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "INSERT INTO direct_call (id, project, caller, tool, version, call, at, ended, outcome, check_name, job) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11)",
            params![c.id, c.project, c.caller, c.tool, c.version as i64, c.call, c.at, c.ended, c.outcome, c.check, c.job],
        )?;
        Ok(())
    }

    /// Ends a direct call with its outcome, once: a call ended already keeps its end.
    pub fn end_direct_call(&self, id: &str, outcome: &str) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "UPDATE direct_call SET ended = ?2, outcome = ?3 WHERE id = ?1 AND ended IS NULL",
            params![id, crate::db::now(), outcome],
        )?;
        Ok(())
    }

    fn direct_rows(&self, sql: &str, p: &[&dyn rusqlite::ToSql]) -> rusqlite::Result<Vec<DirectCall>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare(sql)?;
        let rows = stmt.query_map(p, |r| {
            Ok(DirectCall {
                id: r.get(0)?,
                project: r.get(1)?,
                caller: r.get(2)?,
                tool: r.get(3)?,
                version: r.get::<_, i64>(4)? as u64,
                call: r.get(5)?,
                at: r.get(6)?,
                ended: r.get(7)?,
                outcome: r.get(8)?,
                check: r.get(9)?,
                job: r.get(10)?,
            })
        })?;
        rows.collect()
    }

    /// The direct calls of `project`, the newest first.
    pub fn direct_calls(&self, project: &str) -> rusqlite::Result<Vec<DirectCall>> {
        self.direct_rows(
            "SELECT id, project, caller, tool, version, call, at, ended, outcome, check_name, job FROM direct_call WHERE project = ?1 ORDER BY at DESC, rowid DESC",
            &[&project],
        )
    }

    /// Keeps an artifact a direct call's tool made as one of `project`'s, servable by its digest
    /// until the project's erasure (FS-929).
    pub fn keep_project_artifact(&self, project: &str, digest: &str, id: &str) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "INSERT OR IGNORE INTO artifact (job_id, digest, what) VALUES (?1, ?2, 'direct-call')",
            params![format!("direct-call/{project}/{id}"), digest],
        )?;
        Ok(())
    }

    pub fn direct_call(&self, id: &str) -> rusqlite::Result<Option<DirectCall>> {
        Ok(self.direct_rows("SELECT id, project, caller, tool, version, call, at, ended, outcome, check_name, job FROM direct_call WHERE id = ?1", &[&id])?.into_iter().next())
    }
}
