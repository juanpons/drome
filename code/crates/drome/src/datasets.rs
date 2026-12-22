// SPDX-License-Identifier: Apache-2.0

//! Importing a folder as a Dataset (area 5.21) and deleting a Dataset (area 5.22): ARCHITECTURE.md,
//! "drome's API, from area 5.21" and "from area 5.22".
//!
//! - **One import, one request**: `POST /v0/datasets/<name>/import`, a body of entries, each one
//!   line of JSON `{"path", "size"}` and then exactly `size` bytes, until the body ends. Each
//!   entry's bytes are stored as they arrive; only once the body has ended whole is one version
//!   published, holding what the import added (FS-623, FS-624). A body that ends early, an entry
//!   that is not one, or a path drome refuses publishes nothing.
//! - **A Dataset's generation**: its name reads the generation after its last deletion; a delete
//!   records the deletion, then removes each payload nothing else holds (FS-635, FS-636). The rows
//!   stay, so lineage still finds them, marked deleted (FS-637).
use std::cmp::Ordering;
use std::sync::Arc;

use axum::extract::connect_info::ConnectInfo;
use axum::extract::{Json, Path, State};
use axum::http::StatusCode;
use serde_json::{Value, json};

use crate::Drome;
use crate::api::{ApiError, Peer, user_name};

type Result<T> = std::result::Result<T, ApiError>;

/// The longest an entry's head may be.
const HEAD_LIMIT: usize = 64 * 1024;

/// Why a Dataset's name reads nothing: never registered, or deleted and not applied again.
pub fn unknown(name: &str, deleted: bool) -> ApiError {
    let why = if deleted { format!("the Dataset {name} was deleted, and nothing was applied under its name since") } else { format!("no Dataset {name} is registered") };
    ApiError::new(StatusCode::NOT_FOUND, "unknown-dataset", why)
}

/// The project of the Dataset `name` reads now, or `unknown-dataset`.
pub fn project_of(d: &Drome, name: &str) -> Result<String> {
    Ok(stored(d, name)?.0)
}

/// The project of the Dataset `name` reads now, found as a reader that names no project finds
/// it, and the key it is stored under (FS-965); or `unknown-dataset`.
pub fn stored(d: &Drome, name: &str) -> Result<(String, String)> {
    let project = d.db.project_holding("Dataset", name, None).map_err(ApiError::internal)?.ok_or_else(|| unknown(name, false))?;
    let key = d.db.dataset_key(&project, name).map_err(ApiError::internal)?;
    if d.db.dataset_deleted(&key).map_err(ApiError::internal)?.is_some() {
        return Err(unknown(name, true));
    }
    Ok((project, key))
}

/// Why `path` is no item's path, as the API refuses it `malformed`, or None (5.21's terms): empty,
/// absolute, or holding an empty, `.` or `..` part, or a `\`.
pub fn path_problem(path: &str) -> Option<String> {
    if path.is_empty() {
        return Some("an item's path is not empty".into());
    }
    if path.starts_with('/') {
        return Some(format!("{path} is absolute: an item's path is relative to the folder imported"));
    }
    if path.contains('\\') {
        return Some(format!("{path} holds a \\: an item's path is /-separated"));
    }
    if path.split('/').any(|p| p.is_empty() || p == "." || p == "..") {
        return Some(format!("{path} holds an empty, . or .. part"));
    }
    if path.contains('\0') {
        return Some(format!("{path:?} holds a zero byte"));
    }
    None
}

/// Natural order (5.21's terms): paths compared part by part, a run of digits as a number and any
/// other character by its bytes, ties broken by the bytes of the whole path.
pub fn natural(a: &str, b: &str) -> Ordering {
    let (pa, pb): (Vec<&str>, Vec<&str>) = (a.split('/').collect(), b.split('/').collect());
    for (x, y) in pa.iter().zip(pb.iter()) {
        match natural_part(x.as_bytes(), y.as_bytes()) {
            Ordering::Equal => continue,
            o => return o,
        }
    }
    pa.len().cmp(&pb.len()).then_with(|| a.as_bytes().cmp(b.as_bytes()))
}

fn natural_part(a: &[u8], b: &[u8]) -> Ordering {
    let (mut i, mut j) = (0, 0);
    while i < a.len() && j < b.len() {
        if a[i].is_ascii_digit() && b[j].is_ascii_digit() {
            let (si, sj) = (i, j);
            while i < a.len() && a[i].is_ascii_digit() {
                i += 1;
            }
            while j < b.len() && b[j].is_ascii_digit() {
                j += 1;
            }
            // As numbers: leading zeros dropped, then the longer run is the larger.
            let (x, y) = (trim_zeros(&a[si..i]), trim_zeros(&b[sj..j]));
            match x.len().cmp(&y.len()).then_with(|| x.cmp(y)) {
                Ordering::Equal => continue,
                o => return o,
            }
        }
        match a[i].cmp(&b[j]) {
            Ordering::Equal => {
                i += 1;
                j += 1;
            }
            o => return o,
        }
    }
    (a.len() - i).cmp(&(b.len() - j))
}

fn trim_zeros(digits: &[u8]) -> &[u8] {
    let k = digits.iter().position(|c| *c != b'0').unwrap_or(digits.len());
    &digits[k..]
}

/// An entry's head (`{"path", "size"}`) and its bytes, read from the body in turn.
struct Entries {
    stream: axum::body::BodyDataStream,
    buf: Vec<u8>,
    ended: bool,
}

/// Why an import's body was not read whole: drome's to say, `malformed` or `cut-short`.
enum Bad {
    Malformed(String),
    Cut(String),
    Io(String),
}

impl Entries {
    /// More of the body into `buf`: false once it has ended.
    async fn more(&mut self) -> std::result::Result<bool, Bad> {
        use futures_util::StreamExt;
        if self.ended {
            return Ok(false);
        }
        match self.stream.next().await {
            Some(Ok(chunk)) => {
                self.buf.extend_from_slice(&chunk);
                Ok(true)
            }
            Some(Err(e)) => Err(Bad::Cut(e.to_string())),
            None => {
                self.ended = true;
                Ok(false)
            }
        }
    }

    /// The next entry's path and size, or None once the body has ended between entries.
    async fn head(&mut self) -> std::result::Result<Option<(String, u64)>, Bad> {
        loop {
            if let Some(nl) = self.buf.iter().position(|b| *b == b'\n') {
                let line: Vec<u8> = self.buf.drain(..=nl).collect();
                let v: Value = serde_json::from_slice(&line[..nl]).map_err(|e| Bad::Malformed(format!("an entry's head is not JSON: {e}")))?;
                let (Some(path), Some(size)) = (v["path"].as_str(), v["size"].as_u64()) else {
                    return Err(Bad::Malformed("an entry's head is {\"path\", \"size\"}".into()));
                };
                if let Some(why) = path_problem(path) {
                    return Err(Bad::Malformed(why));
                }
                return Ok(Some((path.to_string(), size)));
            }
            if self.buf.len() > HEAD_LIMIT {
                return Err(Bad::Malformed(format!("an entry's head is longer than {HEAD_LIMIT} bytes")));
            }
            if !self.more().await? {
                return if self.buf.is_empty() { Ok(None) } else { Err(Bad::Cut("the body ended inside an entry's head".into())) };
            }
        }
    }

    /// The entry's `size` bytes, stored as they arrive: their digest.
    async fn bytes(&mut self, d: &Drome, mut size: u64) -> std::result::Result<String, Bad> {
        let mut w = d.store.writer().await.map_err(|e| Bad::Io(e.to_string()))?;
        loop {
            let take = (size as usize).min(self.buf.len());
            if take > 0 {
                let part: Vec<u8> = self.buf.drain(..take).collect();
                w.write(&part).await.map_err(|e| Bad::Io(e.to_string()))?;
                size -= take as u64;
            }
            if size == 0 {
                break;
            }
            if !self.more().await? {
                w.abort();
                return Err(Bad::Cut(format!("the body ended with {size} bytes of an entry still to come")));
            }
        }
        w.finish().await.map_err(|e| Bad::Io(e.to_string()))
    }
}

/// `POST /v0/datasets/<name>/import` (5.21, FS-621 to FS-628): one import, one version, as the
/// user who sends it. The answer: `{"dataset", "version" (null when nothing was added), "items":
/// [{"item", "path", "digest", "supersedes"}], "present": [<path>...]}`.
pub async fn import(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(dataset): Path<String>, body: axum::body::Body) -> Result<Json<Value>> {
    let (_, key) = stored(&d, &dataset)?;
    let (declared, labels) = crate::labels::dataset(&d.db, &dataset).map_err(|_| unknown(&dataset, false))?;
    let by = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let mut entries = Entries { stream: body.into_data_stream(), buf: Vec::new(), ended: false };
    let mut got: Vec<(String, String)> = Vec::new();
    let refused = |b: Bad| match b {
        Bad::Malformed(why) => ApiError::new(StatusCode::BAD_REQUEST, "malformed", format!("{why}: nothing was added to {dataset}")),
        Bad::Cut(why) => ApiError::new(StatusCode::BAD_REQUEST, "cut-short", format!("{why}: nothing was added to {dataset}")),
        Bad::Io(why) => ApiError::internal(why),
    };
    loop {
        let Some((path, size)) = entries.head().await.map_err(refused)? else { break };
        let digest = entries.bytes(&d, size).await.map_err(refused)?;
        crate::labels::record(&d.db, &digest, &labels).map_err(ApiError::internal)?;
        got.push((path, digest));
    }
    let made = d.db.import_entries(&key, declared, &got, &by).map_err(ApiError::internal)?;
    match made.version {
        Some(v) => d.log(format!("{dataset} version {v}: {} items imported by {by}, {} present", made.items.len(), made.present.len())),
        None => d.log(format!("{dataset}: nothing imported by {by}, {} present", made.present.len())),
    }
    Ok(Json(json!({"dataset": dataset, "version": made.version, "items": made.items, "present": made.present})))
}

/// The delete of the Dataset `name` by the owner `user` (5.22, FS-635 to FS-638), which `DELETE
/// /v0/objects/Dataset/<name>` makes since area 5.29 (FS-845): refused `in-use` while a job not
/// finished or a Schedule not ended reads it; otherwise the deletion recorded, then each payload
/// nothing else holds removed. Its record: `{"dataset", "generation", "at", "by", "items",
/// "erased", "kept"}`.
pub async fn delete_now(d: &Drome, name: &str, user: &str) -> Result<Value> {
    let (d, name, user) = (d, name.to_string(), user.to_string());
    let (_, key) = stored(d, &name)?;
    let (jobs, schedules) = users_of(d, &name).map_err(ApiError::internal)?;
    if !jobs.is_empty() || !schedules.is_empty() {
        let mut names: Vec<String> = jobs.iter().map(|j| format!("the job {j}")).collect();
        names.extend(schedules.iter().map(|s| format!("the Schedule {s}")));
        return Err(ApiError::new(
            StatusCode::CONFLICT,
            "in-use",
            format!("{name} is read by {}: it is deleted once nothing live reads it (FS-638)", names.join(", ")),
        )
        .with("jobs", json!(jobs))
        .with("schedules", json!(schedules)));
    }
    let version = d.db.dataset_version(&key).map_err(ApiError::internal)?;
    let items = d.db.dataset_rows_at(&key, version).map_err(ApiError::internal)?;
    let generation = d.db.dataset_generation(&key).map_err(ApiError::internal)?;
    // A payload stays when an item of another Dataset, or of a generation not this one, holds it,
    // or an artifact a job published does (FS-636).
    let mut erased: Vec<String> = Vec::new();
    let (mut erased_count, mut kept) = (0u64, 0u64);
    for i in &items {
        if held_elsewhere(d, &key, generation, &i.digest).map_err(ApiError::internal)? {
            kept += 1;
        } else {
            erased_count += 1;
            if !erased.contains(&i.digest) {
                erased.push(i.digest.clone());
            }
        }
    }
    let record = d.db.delete_dataset(&key, &user, items.len() as u64, erased_count, kept, &erased).map_err(ApiError::internal)?;
    for digest in &erased {
        d.store.remove(digest).map_err(ApiError::internal)?;
    }
    d.db.forget_texts();
    d.log(format!("{name} generation {generation} deleted by {user}: {} items, {erased_count} erased, {kept} kept", items.len()));
    Ok(record)
}

/// Whether `digest` is held by something other than the generation `generation` of `name`: an
/// item of another Dataset or generation not deleted, or an artifact a job published.
fn held_elsewhere(d: &Drome, name: &str, generation: u64, digest: &str) -> std::result::Result<bool, String> {
    d.db.held_beside(digest, name, generation).map_err(|e| e.to_string())
}

/// What still reads the Dataset (FS-638): each job not in a final state whose admitted nodes read
/// it or declare it in `appendsTo`, and each Schedule not ended whose job does.
pub fn users_of(d: &Drome, name: &str) -> std::result::Result<(Vec<String>, Vec<String>), String> {
    let mut jobs = Vec::new();
    for id in d.db.unfinished_jobs().map_err(|e| e.to_string())? {
        let Some(j) = d.db.job(&id).map_err(|e| e.to_string())? else { continue };
        // Its admitted inputs, each Dataset pinned at admission (7.1), or what it appends to.
        let decl: Value = serde_json::from_str(&j.declaration).unwrap_or(Value::Null);
        let reads = crate::runner::pinned_version(d, &id, name)?.is_some() || job_reads(&decl["spec"], name) || job_reads(&decl, name);
        if reads {
            jobs.push(j.job_id.clone());
        }
    }
    let mut schedules = Vec::new();
    for (sname, manifest) in crate::schedule::live(d)? {
        if job_reads(&manifest["spec"]["job"], name) {
            schedules.push(sname);
        }
    }
    Ok((jobs, schedules))
}

/// Whether a job's spec has a node that reads the Dataset `name` or appends to it.
fn job_reads(spec: &Value, name: &str) -> bool {
    spec["nodes"].as_array().into_iter().flatten().any(|n| {
        n["inputs"].as_array().into_iter().flatten().any(|i| i["dataset"].as_str().is_some_and(|ds| crate::admission::parse_ref(ds).map(|(n, _)| n).unwrap_or_default() == name))
            || n["appendsTo"].as_str().is_some_and(|ds| crate::admission::parse_ref(ds).map(|(n, _)| n).unwrap_or_default() == name)
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::db::Db;

    fn db(dir: &tempfile::TempDir) -> Db {
        Db::open(&dir.path().join("d.db")).unwrap()
    }

    fn e(path: &str, digest: &str) -> (String, String) {
        (path.into(), digest.into())
    }

    /// 5.21: one import is one version; a path present is skipped, a changed one corrects the
    /// latest item at it, and a path given twice is present the second time.
    #[test]
    fn an_import_skips_what_is_present_and_corrects_what_changed() {
        let dir = tempfile::tempdir().unwrap();
        let db = db(&dir);
        let first = db.import_entries("ds", 1, &[e("a", "d1"), e("b", "d2"), e("a", "d9")], "owner").unwrap();
        assert_eq!((first.version, first.items.len(), first.present.clone()), (Some(1), 2, vec!["a".to_string()]));
        let again = db.import_entries("ds", 1, &[e("a", "d1"), e("b", "d2")], "owner").unwrap();
        assert_eq!((again.version, again.present.len()), (None, 2), "nothing added, no version");
        let fix = db.import_entries("ds", 1, &[e("a", "d3")], "owner").unwrap();
        assert_eq!(fix.items, vec![json!({"item": 3, "path": "a", "digest": "d3", "supersedes": 1})]);
        let back = db.import_entries("ds", 1, &[e("a", "d1")], "owner").unwrap();
        assert_eq!(back.items[0]["supersedes"], 3, "the latest at the path is superseded");
        let paths: Vec<String> = db.dataset_rows_at("ds", 3).unwrap().into_iter().filter_map(|i| i.path).collect();
        assert_eq!(paths, ["a", "b", "a", "a"]);
        assert_eq!(db.dataset_version("ds").unwrap(), 3);
    }

    /// 5.22: a deletion ends a generation, whose rows stay for lineage; the name, applied again,
    /// starts from item 1, and all of it survives a restart.
    #[test]
    fn a_deleted_generation_stays_and_the_name_starts_again() {
        let dir = tempfile::tempdir().unwrap();
        let manifest = json!({"kind": "Dataset", "metadata": {"name": "ds", "version": 1}, "spec": {}});
        {
            let db = db(&dir);
            db.register("Dataset", "ds", 1, &manifest).unwrap();
            db.import_entries("ds", 1, &[e("a", "d1"), e("b", "d2")], "owner").unwrap();
            db.import("ds2", 1, "d1", "owner").unwrap();
            assert!(db.held_beside("d1", "ds", 1).unwrap(), "ds2 holds d1");
            assert!(!db.held_beside("d2", "ds", 1).unwrap());
            let rec = db.delete_dataset("ds", "owner", 2, 1, 1, &["d2".to_string()]).unwrap();
            assert_eq!((rec["generation"].as_u64(), rec["erased"].as_u64(), rec["kept"].as_u64()), (Some(1), Some(1), Some(1)));
        }
        let db = db(&dir);
        assert!(db.dataset_deleted("ds").unwrap().is_some());
        assert_eq!(db.deletion_of("d2").unwrap().unwrap()["dataset"], "ds");
        assert!(db.deletion_of("d1").unwrap().is_none(), "never erased");
        assert!(db.generation_deleted("ds", 1).unwrap());
        assert_eq!(db.dataset_item_in("ds", Some(1), 2).unwrap().unwrap().path.as_deref(), Some("b"));
        db.register_in(crate::db::DEFAULT, "Dataset", "ds", None, &manifest, "owner").unwrap();
        assert!(db.dataset_deleted("ds").unwrap().is_none(), "applied again");
        assert_eq!(db.dataset_version("ds").unwrap(), 0);
        assert_eq!(db.import("ds", 2, "d2", "owner").unwrap(), (1, 1));
        assert!(db.deletion_of("d2").unwrap().is_none(), "held again");
        assert_eq!(db.dataset_item("ds", 1).unwrap().unwrap().generation, 2);
    }

    #[test]
    fn natural_order_reads_numbers_as_numbers() {
        let mut got = vec!["a/b/c.md", "10.md", "a/1.md", "2.md"];
        got.sort_by(|a, b| natural(a, b));
        assert_eq!(got, vec!["2.md", "10.md", "a/1.md", "a/b/c.md"]);
        let mut files: Vec<String> = (1..=12).rev().map(|k| format!("f{k}.txt")).collect();
        files.sort_by(|a, b| natural(a, b));
        assert_eq!(files[..3], ["f1.txt", "f2.txt", "f3.txt"]);
        assert_eq!(natural("01.md", "1.md"), Ordering::Less, "a tie is broken by the bytes");
        assert_eq!(natural("a.md", "a.md"), Ordering::Equal);
    }

    #[test]
    fn a_path_is_relative_and_plain() {
        for bad in ["", "/a", "a/../b", "./a", "a//b", "a\\b", "a/."] {
            assert!(path_problem(bad).is_some(), "{bad}");
        }
        for good in ["a.md", "incidents/0001.md", ".env", "a/.git/config"] {
            assert!(path_problem(good).is_none(), "{good}");
        }
    }

    #[test]
    fn a_job_reads_a_dataset_by_its_inputs_or_appends() {
        let spec = json!({"nodes": [{"name": "n1", "inputs": [{"dataset": "ds@2"}]}, {"name": "n2", "appendsTo": "out"}]});
        assert!(job_reads(&spec, "ds"));
        assert!(job_reads(&spec, "out"));
        assert!(!job_reads(&spec, "other"));
    }
}
