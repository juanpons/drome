// SPDX-License-Identifier: Apache-2.0

//! Execution detail: what a call sent and received, logged as JSONL on the host that ran it, and
//! pointed at by the call's catalogue entry — an opaque reference, a digest, the host (FS-20,
//! FS-23, FS-24; ALT-1, "Where logs live"). A detail file is written once, whole and synced,
//! before the catalogue entry naming its digest is appended, and never changed after.
//!
//! From area 6.1 a detail log is written under the host its project names, `detail/<host>/`
//! (FS-303): drome is one machine, so a host is a name.
//!
//! A model response is also appended, as its bytes arrive, to a `.wire` file beside it, so that
//! what drome had read is still there if it stops while the response streams (FS-18).
use std::fs;
use std::io::{self, Write};
use std::path::{Path, PathBuf};

use serde_json::Value;

use crate::canon;

pub struct Details {
    root: PathBuf,
}

impl Details {
    pub fn open(state: &Path) -> io::Result<Details> {
        let root = state.join("detail");
        fs::create_dir_all(&root)?;
        Ok(Details { root })
    }

    fn reference(host: &str, job: &str, call: &str) -> String {
        format!("detail/{host}/{job}/{call}.jsonl")
    }

    /// Writes a call's detail on `host`, one JSON object per line, and returns its reference and
    /// digest.
    pub fn write(&self, host: &str, job: &str, call: &str, lines: &[Value]) -> io::Result<(String, String)> {
        if host.is_empty() || host.contains('/') || host == "." || host == ".." {
            return Err(io::Error::new(io::ErrorKind::InvalidInput, format!("{host:?} is not a host's name")));
        }
        let mut data = Vec::new();
        for line in lines {
            data.extend(canon::to_vec(line));
            data.push(b'\n');
        }
        let dir = self.root.join(host).join(job);
        fs::create_dir_all(&dir)?;
        let path = dir.join(format!("{call}.jsonl"));
        let mut f = fs::File::create(&path)?;
        f.write_all(&data)?;
        f.sync_all()?;
        Ok((Self::reference(host, job, call), canon::sha256(&data)))
    }

    /// Whether this drome holds detail for `host`.
    pub fn holds(&self, host: &str) -> bool {
        !host.is_empty() && !host.contains('/') && host != "." && host != ".." && self.root.join(host).is_dir()
    }

    /// How many detail logs of `jobs` each host holds: `detail/<host>/<job>/*.jsonl`, and those
    /// written before area 6.1 under `detail/<job>/`, which are `own`'s.
    pub fn count_by_host(&self, jobs: &[String], own: &str) -> io::Result<std::collections::BTreeMap<String, u64>> {
        let count = |dir: &Path| -> io::Result<u64> {
            match fs::read_dir(dir) {
                Ok(entries) => Ok(entries.filter_map(Result::ok).filter(|e| e.path().extension().is_some_and(|x| x == "jsonl")).count() as u64),
                Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(0),
                Err(e) => Err(e),
            }
        };
        let mut out = std::collections::BTreeMap::new();
        for entry in fs::read_dir(&self.root)? {
            let entry = entry?;
            if !entry.file_type()?.is_dir() {
                continue;
            }
            let name = entry.file_name().to_string_lossy().into_owned();
            let mut n = 0;
            if jobs.contains(&name) {
                *out.entry(own.to_string()).or_insert(0) += count(&entry.path())?;
                continue;
            }
            for job in jobs {
                n += count(&entry.path().join(job))?;
            }
            if n > 0 {
                *out.entry(name).or_insert(0) += n;
            }
        }
        out.retain(|_, n| *n > 0);
        Ok(out)
    }

    /// The detail a reference names, on this host.
    pub fn read(&self, reference: &str) -> io::Result<Option<Vec<u8>>> {
        let Some(rest) = reference.strip_prefix("detail/") else { return Ok(None) };
        if rest.split('/').any(|p| p.is_empty() || p == "." || p == "..") {
            return Ok(None);
        }
        match fs::read(self.root.join(rest)) {
            Ok(d) => Ok(Some(d)),
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(None),
            Err(e) => Err(e),
        }
    }

    /// Deletes the detail a reference names, and what streamed of the call's response beside it:
    /// only an erasure does (6.5). Nothing there is nothing to delete.
    pub fn remove(&self, reference: &str, job: &str, call: &str) -> io::Result<()> {
        let gone = |p: PathBuf| match fs::remove_file(p) {
            Err(e) if e.kind() != io::ErrorKind::NotFound => Err(e),
            _ => Ok(()),
        };
        if let Some(rest) = reference.strip_prefix("detail/").filter(|r| !r.split('/').any(|p| p.is_empty() || p == "." || p == "..")) {
            gone(self.root.join(rest))?;
        }
        if !job.contains('/') && !call.contains('/') && !matches!(job, "" | "." | "..") {
            gone(self.wire_path(job, call))?;
        }
        Ok(())
    }

    pub fn wire_path(&self, job: &str, call: &str) -> PathBuf {
        self.root.join(job).join(format!("{call}.wire"))
    }

    /// Opens the file a model response's bytes are appended to as they arrive.
    pub fn open_wire(&self, job: &str, call: &str) -> io::Result<fs::File> {
        let path = self.wire_path(job, call);
        fs::create_dir_all(path.parent().unwrap())?;
        fs::OpenOptions::new().create(true).truncate(true).write(true).open(path)
    }

    /// What was read of a model response before drome stopped, if it had begun reading one.
    pub fn read_wire(&self, job: &str, call: &str) -> io::Result<Option<Vec<u8>>> {
        match fs::read(self.wire_path(job, call)) {
            Ok(d) => Ok(Some(d)),
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(None),
            Err(e) => Err(e),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn a_reference_resolves_to_detail_of_its_digest() {
        let dir = tempfile::tempdir().unwrap();
        let d = Details::open(dir.path()).unwrap();
        let (r, digest) = d.write("h1", "j1", "c1", &[json!({"request": 1}), json!({"response": 2})]).unwrap();
        let data = d.read(&r).unwrap().unwrap();
        assert_eq!(canon::sha256(&data), digest);
        assert_eq!(data.iter().filter(|b| **b == b'\n').count(), 2);
    }

    #[test]
    fn detail_is_counted_on_the_host_it_was_written_on() {
        let dir = tempfile::tempdir().unwrap();
        let d = Details::open(dir.path()).unwrap();
        d.write("h2", "j1", "c1", &[json!({})]).unwrap();
        d.write("h2", "j1", "c2", &[json!({})]).unwrap();
        d.write("here", "j2", "c1", &[json!({})]).unwrap();
        assert!(d.holds("h2") && !d.holds("h3") && !d.holds(".."));
        let got = d.count_by_host(&["j1".into()], "here").unwrap();
        assert_eq!(got.into_iter().collect::<Vec<_>>(), vec![("h2".to_string(), 2)]);
        assert!(d.write("../x", "j1", "c3", &[json!({})]).is_err());
    }

    #[test]
    fn a_reference_cannot_leave_the_detail_tree() {
        let dir = tempfile::tempdir().unwrap();
        let d = Details::open(dir.path()).unwrap();
        assert_eq!(d.read("detail/../drome.db").unwrap(), None);
        assert_eq!(d.read("/etc/passwd").unwrap(), None);
    }
}
