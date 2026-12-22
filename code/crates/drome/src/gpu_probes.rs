// SPDX-License-Identifier: Apache-2.0

//! An image's GPU, proven on the host (ARCHITECTURE.md, "drome's API, from area 7.6"; FS-584 to
//! FS-589).
//!
//! - **An image's claim** is in its configuration's labels: `org.drome.gpu.backend`,
//!   `org.drome.gpu.userspace`, and `org.drome.gpu.probe`, a JSON array of strings, the command
//!   that proves it. An image without the probe label makes no claim and is never probed.
//! - **A pair** is the image's manifest digest with one GPU's facts (resources.rs). Its result is
//!   kept in the table `gpu_probe`, not in a job's log; the job whose attempt waited on it gets a
//!   `gpu-probe` record.
//! - **When**: an attempt given GPUs, once it holds them and before its unit is created, looks up
//!   the pair of its image and each GPU. One with no result is probed first, in a unit of that
//!   image given that GPU alone, one probe at a time per pair; any pair failed ends the attempt
//!   `capability`, and its unit is never created (FS-587).
//! - **At admission** a node whose GPUs' every pair failed is refused, `gpu-probe-failed`.
//! - **A backend** (7.7, FS-604): an image whose `org.drome.gpu.backend` names one backend, on GPUs
//!   that each declare another, is refused at admission and at the attempt, `gpu-backend-mismatch`,
//!   before any probe. An image with no such label, or a GPU that declares none, is left to its probe.
//! - **Reported facts** (7.7, FS-605): the last line a probe writes to its standard output, when it
//!   is a JSON object whose `facts` is an object of strings or nulls, is kept with its result.
//! - **A GPU with no facts** (7.7, FS-606): its pairs' results hold only for the drome that recorded
//!   them, so its first use after each start probes it again.
use std::collections::HashMap;
use std::sync::Arc;

use serde_json::{Value, json};

use crate::Drome;
use crate::records::{GpuProbe, Kind};
use crate::resources::{Facts, Given, GivenGpu};
use crate::runner::Attempt;

pub const LABEL_BACKEND: &str = "org.drome.gpu.backend";
pub const LABEL_USERSPACE: &str = "org.drome.gpu.userspace";
pub const LABEL_PROBE: &str = "org.drome.gpu.probe";
/// What admission and a failed attempt name a pair that failed with.
pub const FAILED: &str = "gpu-probe-failed";
/// What admission and an attempt name an image of a backend its GPUs do not have with (7.7).
pub const MISMATCH: &str = "gpu-backend-mismatch";
/// `drome serve --gpu-probe-seconds`'s default.
pub const DEFAULT_SECONDS: u64 = 120;
/// What a probe's unit is given beside its GPU.
const PROBE_CPUS: f64 = 1.0;
const PROBE_MEMORY_MIB: u64 = 1024;
/// How much of a probe's output its result keeps: the last 4 KiB.
const OUTPUT_KEPT: usize = 4096;

/// What an image's labels claim of its GPU.
#[derive(Clone, Debug, PartialEq)]
pub struct Claim {
    pub backend: Option<String>,
    pub userspace: Option<String>,
    /// The probe's command, or why the label is none (FS-584).
    pub probe: Result<Vec<String>, String>,
}

/// The claim an image's configuration makes, or None when it names no probe (FS-584).
pub fn claim(config: &Value) -> Option<Claim> {
    let labels = &config["config"]["Labels"];
    let raw = labels.get(LABEL_PROBE)?;
    let text = |k: &str| labels[k].as_str().map(str::to_string);
    let probe = match raw.as_str().map(serde_json::from_str::<Value>) {
        Some(Ok(Value::Array(a))) if !a.is_empty() && a.iter().all(Value::is_string) => {
            Ok(a.iter().filter_map(|s| s.as_str().map(str::to_string)).collect())
        }
        _ => Err(format!("bad-probe-label: {LABEL_PROBE} is {raw}, not a non-empty JSON array of strings")),
    };
    Some(Claim { backend: text(LABEL_BACKEND), userspace: text(LABEL_USERSPACE), probe })
}

/// An image as the API resolved it for admission: its manifest digest and its backend label.
#[derive(Clone, Debug, PartialEq)]
pub struct Resolved {
    pub digest: String,
    pub backend: Option<String>,
}

/// The backend an image's configuration names, `org.drome.gpu.backend`, if any.
pub fn backend_of(config: &Value) -> Option<String> {
    config["config"]["Labels"][LABEL_BACKEND].as_str().map(str::to_string)
}

/// Why the node `node` may not run `image` (`digest`), of the backend `ours`, on GPUs of the
/// kind `kind` whose backends are `theirs` (FS-604).
fn mismatch(node: &str, image: &str, digest: &str, ours: &str, kind: &str, theirs: &[&str]) -> String {
    format!("{MISMATCH}: {node} runs {image} ({digest}), whose backend is {ours}, on GPUs of the kind {kind}, whose backend is {}", theirs.join(", "))
}

/// The distinct texts of `items`, in order.
fn distinct<'a>(items: impl Iterator<Item = &'a str>) -> Vec<&'a str> {
    let mut out: Vec<&str> = Vec::new();
    for i in items {
        if !out.contains(&i) {
            out.push(i);
        }
    }
    out
}

/// The result that holds for the pair of the image `digest` and `facts`: its latest, unless the
/// GPU has none of its facts and that result was recorded by an earlier drome (FS-606).
pub fn result_for(d: &Drome, digest: &str, facts: &Facts) -> rusqlite::Result<Option<Value>> {
    let got = d.db.gpu_probe_for(digest, &facts.to_json())?;
    Ok(got.filter(|r| holds(r, facts, &d.started)))
}

/// Whether the result `r` of a pair with `facts` holds for the drome started at `started`.
fn holds(r: &Value, facts: &Facts, started: &str) -> bool {
    *facts != Facts::default() || r["started"].as_str() == Some(started)
}

/// The facts a probe reports (FS-605): its standard output's last non-empty line, when it is a JSON
/// object whose `facts` is an object of strings or nulls; else null.
pub fn reported(stdout: &[u8]) -> Value {
    let text = String::from_utf8_lossy(stdout);
    let Some(last) = text.lines().map(str::trim).rfind(|l| !l.is_empty()) else { return Value::Null };
    match serde_json::from_str::<Value>(last) {
        Ok(Value::Object(mut o)) => match o.remove("facts") {
            Some(Value::Object(f)) if f.values().all(|v| v.is_string() || v.is_null()) => Value::Object(f),
            _ => Value::Null,
        },
        _ => Value::Null,
    }
}

/// The key of a pair, under which one probe runs at a time.
fn pair_key(image: &str, facts: &Facts) -> String {
    format!("{image} {}", crate::canon::to_string(&facts.to_json()))
}

/// The lock of a pair's probe: one probe in progress for a pair is waited on by every other
/// attempt that needs it (ARCHITECTURE.md, "One probe a pair").
fn pair_lock(d: &Drome, key: &str) -> Arc<tokio::sync::Mutex<()>> {
    d.probing.lock().unwrap().entry(key.to_string()).or_default().clone()
}

/// Proves the image `image`, named `name`, on each GPU `given` holds, before the attempt `a`'s
/// unit is created: Ok(None) when every pair passed, or when nothing needs proving; Ok(Some(reason))
/// for the first pair recorded failed, the reason the attempt ends with; Err when a probe could
/// not be run at all.
pub async fn prove(d: &Arc<Drome>, a: &Arc<Attempt>, name: &str, image: &crate::containerd::Image, given: &Given) -> Result<Option<String>, String> {
    if given.gpus.is_empty() {
        return Ok(None);
    }
    // An image of a backend a GPU given does not have, before any probe (FS-604): one rebuilt
    // between its admission and this attempt.
    if let Some(ours) = backend_of(&image.config) {
        for gpu in &given.gpus {
            if let Some(theirs) = d.inventory.gpu(gpu.index).and_then(|g| g.backend.as_deref())
                && theirs != ours
            {
                return Ok(Some(mismatch(&a.node, name, &image.digest, &ours, &gpu.kind, &[theirs])));
            }
        }
    }
    let Some(claim) = claim(&image.config) else { return Ok(None) };
    for gpu in &given.gpus {
        let facts = d.inventory.gpu(gpu.index).map(|g| g.facts.clone()).unwrap_or_default();
        let lock = pair_lock(d, &pair_key(&image.digest, &facts));
        let (_held, waited) = match lock.clone().try_lock_owned() {
            Ok(g) => (g, false),
            Err(_) => (lock.lock_owned().await, true),
        };
        let (result, probed) = match result_for(d, &image.digest, &facts).map_err(|e| e.to_string())? {
            Some(r) => (r, waited),
            None => (probe(d, a, image, gpu, &facts, &claim).await?, true),
        };
        if probed {
            let rec = GpuProbe {
                attempt: a.id.clone(),
                probe: result["probe"].as_str().unwrap_or_default().into(),
                result: result["result"].as_str().unwrap_or_default().into(),
            };
            d.db.append(&a.job, "", &[rec.record()]).map_err(|e| e.to_string())?;
        }
        if result["result"] != "passed" {
            return Ok(Some(format!(
                "{FAILED}: {name} on {} ({}): {}",
                gpu.kind,
                facts.named(),
                result["reason"].as_str().unwrap_or("its probe failed")
            )));
        }
    }
    Ok(None)
}

/// Runs the claim's probe for the pair of `image` and `gpu`, and records its result (FS-586).
async fn probe(d: &Arc<Drome>, a: &Arc<Attempt>, image: &crate::containerd::Image, gpu: &GivenGpu, facts: &Facts, claim: &Claim) -> Result<Value, String> {
    let started = std::time::Instant::now();
    let (command, result, reason, exit, output, reported) = match &claim.probe {
        Err(why) => (Value::Null, "failed", Some(why.clone()), None, String::new(), Value::Null),
        Ok(command) => {
            d.log(format!("{}: probing {} on GPU {} ({}) with {command:?}", a.id, image.digest, gpu.index, facts.named()));
            let (status, output, reported) = run(d, a, image, gpu, command).await?;
            let seconds = d.gpu_probe_seconds;
            match status {
                Some(0) => (json!(command), "passed", None, Some(0), output, reported),
                Some(s) => (json!(command), "failed", Some(format!("exited {s}")), Some(s), output, reported),
                None => (json!(command), "failed", Some(format!("timed out after {seconds} s")), None, output, reported),
            }
        }
    };
    let body = json!({
        "probe": format!("gp-{:016x}", rand::random::<u64>()),
        "image": image.digest,
        "backend": claim.backend,
        "userspace": claim.userspace,
        "command": command,
        "facts": facts.to_json(),
        "reported": reported,
        "result": result,
        "reason": reason,
        "exit": exit,
        "seconds": (started.elapsed().as_secs_f64() * 1000.0).round() / 1000.0,
        "at": crate::db::now(),
        "started": d.started,
        "job": a.job,
        "attempt": a.id,
        "output": output,
    });
    d.db.insert_gpu_probe(&body).map_err(|e| e.to_string())?;
    d.log(format!("{}: the probe {} of {} on {} {result}{}", a.id, body["probe"], image.digest, facts.named(), reason.map(|r| format!(": {r}")).unwrap_or_default()));
    Ok(body)
}

/// The probe's unit (ARCHITECTURE.md, "The probe's unit"): the image, given that one GPU, one
/// processor and 1,024 MiB, no network, `full` isolation, its command as the image's user.
/// (its exit status, None past the time limit; the last 4 KiB of what it wrote; the facts it
/// reported).
async fn run(d: &Arc<Drome>, a: &Arc<Attempt>, image: &crate::containerd::Image, gpu: &GivenGpu, command: &[String]) -> Result<(Option<u32>, String, Value), String> {
    let unit = format!("{}-p{:04x}", a.id, rand::random::<u16>());
    let dir = d.state.join("probes").join(&unit);
    let io = |e: std::io::Error| format!("{}: {e}", dir.display());
    std::fs::create_dir_all(&dir).map_err(io)?;
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&dir, std::fs::Permissions::from_mode(0o755)).map_err(io)?;
    }
    let given = Given { cpus: Some(PROBE_CPUS), memory_mib: Some(PROBE_MEMORY_MIB), gpus: vec![gpu.clone()], ..Default::default() };
    let mut spec = crate::units::check_spec(&unit, command, &image.config, &dir, &Default::default());
    crate::resources::write_given(&dir, &given)?;
    crate::resources::apply(&mut spec, &d.inventory, &given);
    let ran = async {
        let (creating, rootfs) = crate::runner::create_unit(d, &unit, image, &spec, crate::runner::labels(d, a, "gpu-probe")).await?;
        let (out, err) = crate::runner::unit_logs(d, &unit).map_err(|e| e.to_string())?;
        if let Err(e) = d.ctrd.start_task(&unit, rootfs, &out, &err).await {
            let _ = crate::runner::remove_unit(d, &unit).await;
            return Err(e);
        }
        drop(creating);
        let limit = std::time::Duration::from_secs(d.gpu_probe_seconds);
        let status = match tokio::time::timeout(limit, d.ctrd.wait(&unit, "")).await {
            Ok(Ok(s)) => Some(s),
            Ok(Err(e)) => {
                let _ = crate::runner::remove_unit(d, &unit).await;
                return Err(e);
            }
            Err(_) => None,
        };
        if let Err(e) = crate::runner::remove_unit(d, &unit).await {
            d.log(format!("{}: the probe's unit {unit} could not be removed: {e}", a.id));
        }
        let mut written = std::fs::read(&out).unwrap_or_default();
        let reported = reported(&written);
        written.extend(std::fs::read(&err).unwrap_or_default());
        let _ = std::fs::remove_file(&out);
        let _ = std::fs::remove_file(&err);
        let kept = &written[written.len().saturating_sub(OUTPUT_KEPT)..];
        Ok((status, String::from_utf8_lossy(kept).into_owned(), reported))
    }
    .await;
    let _ = std::fs::remove_dir_all(&dir);
    ran
}

/// The images the program nodes of `m` given GPUs run, by name.
fn gpu_images(m: &Value) -> impl Iterator<Item = (usize, &Value, &str)> {
    m["spec"]["nodes"].as_array().into_iter().flatten().enumerate().filter_map(|(i, node)| {
        let n = node["resources"]["gpus"].as_u64().unwrap_or(0);
        node["program"]["image"].as_str().filter(|_| node["executes"] == "program" && n > 0).map(|image| (i, node, image))
    })
}

/// Resolves, from containerd, the manifest digest and backend label of each image a program node
/// given GPUs runs in `manifests`, for admission to read (FS-587, FS-604): admission itself reaches
/// no containerd, so the API resolves them as each request to apply arrives, and an image rebuilt
/// under its name is seen.
pub async fn resolve_images(d: &Drome, manifests: &[Value]) {
    for m in manifests.iter().filter(|m| m["kind"] == "Job") {
        for (_, _, image) in gpu_images(m) {
            let got = d.ctrd.manifest_and_config(image).await.ok().map(|(digest, config)| Resolved { digest, backend: backend_of(&config) });
            d.admission_images.lock().unwrap().insert(image.to_string(), got);
        }
    }
}

/// What admission refuses of the job `m`: each program node given GPUs of a kind every one of
/// which declares a backend other than its image's, `gpu-backend-mismatch` (FS-604), and otherwise
/// each whose every GPU of that kind on the host is in a pair recorded failed for its image,
/// `gpu-probe-failed`, naming the node, the image and each pair's facts (FS-587). An image
/// containerd did not resolve is not checked here.
pub fn admission_reasons(d: &Drome, m: &Value) -> Vec<String> {
    let mut out = Vec::new();
    let resolved: HashMap<String, Option<Resolved>> = d.admission_images.lock().unwrap().clone();
    for (i, node, image) in gpu_images(m) {
        let resources = &node["resources"];
        let Some(Resolved { digest, backend }) = resolved.get(image).cloned().flatten() else { continue };
        let kind = resources["gpuKind"].as_str();
        let gpus: Vec<_> = d.inventory.gpus.iter().filter(|g| kind.is_none_or(|k| g.kind == k)).collect();
        if gpus.is_empty() {
            continue;
        }
        let name = node["name"].as_str().unwrap_or_default();
        if let Some(ours) = &backend {
            let theirs: Vec<Option<&str>> = gpus.iter().map(|g| g.backend.as_deref()).collect();
            if theirs.iter().all(|t| t.is_some_and(|t| t != ours)) {
                let kinds = kind.map(str::to_string).unwrap_or_else(|| distinct(gpus.iter().map(|g| g.kind.as_str())).join(", "));
                let theirs = distinct(theirs.into_iter().flatten());
                out.push(format!("/spec/nodes/{i}/program/image: {}", mismatch(name, image, &digest, ours, &kinds, &theirs)));
                continue;
            }
        }
        let mut failed = Vec::new();
        for g in &gpus {
            match result_for(d, &digest, &g.facts) {
                Ok(Some(r)) if r["result"] == "failed" => {
                    failed.push(format!("{} ({}, probe {}): {}", g.kind, g.facts.named(), r["probe"].as_str().unwrap_or_default(), r["reason"].as_str().unwrap_or("failed")))
                }
                _ => break,
            }
        }
        if failed.len() == gpus.len() {
            out.push(format!(
                "/spec/nodes/{i}/program/image: {FAILED}: {name} runs {image} ({digest}) on GPUs{}, and its probe failed on each of them: {}",
                kind.map(|k| format!(" of the kind {k}")).unwrap_or_default(),
                failed.join("; ")
            ));
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn config(labels: Value) -> Value {
        json!({"config": {"Labels": labels}})
    }

    #[test]
    fn an_image_claims_a_probe_only_with_its_label() {
        assert_eq!(claim(&json!({"config": {}})), None);
        assert_eq!(claim(&config(json!({LABEL_BACKEND: "xpu"}))), None);
        let got = claim(&config(json!({LABEL_BACKEND: "xpu", LABEL_USERSPACE: "level-zero 1", LABEL_PROBE: "[\"academia\", \"probe\"]"}))).unwrap();
        assert_eq!(got.backend.as_deref(), Some("xpu"));
        assert_eq!(got.userspace.as_deref(), Some("level-zero 1"));
        assert_eq!(got.probe, Ok(vec!["academia".to_string(), "probe".into()]));
    }

    #[test]
    fn a_probe_label_that_is_not_a_command_names_the_label() {
        for bad in ["not json", "[]", "[1]", "{\"a\": 1}", "\"academia\""] {
            let got = claim(&config(json!({LABEL_PROBE: bad}))).unwrap();
            let why = got.probe.unwrap_err();
            assert!(why.starts_with("bad-probe-label: org.drome.gpu.probe"), "{bad}: {why}");
        }
    }

    #[test]
    fn a_probe_reports_facts_only_on_its_last_line_as_an_object_of_texts() {
        assert_eq!(reported(b"warming up\n{\"facts\": {\"driver\": \"610.74\", \"capability\": \"7.5\"}}\n\n"), json!({"driver": "610.74", "capability": "7.5"}));
        assert_eq!(reported(b"{\"facts\": {\"driver\": null}}"), json!({"driver": null}));
        for none in [&b""[..], b"{\"facts\": 7}", b"{\"facts\": {\"a\": 1}}", b"not json", b"[1]", b"{\"facts\": {}}\nlast"] {
            assert_eq!(reported(none), Value::Null, "{}", String::from_utf8_lossy(none));
        }
    }

    #[test]
    fn a_result_on_a_gpu_with_no_facts_holds_only_for_the_drome_that_recorded_it() {
        let r = json!({"started": "2026-11-05T10:00:00.000Z"});
        let facts = Facts { driver: Some("xe".into()), ..Default::default() };
        assert!(holds(&r, &Facts::default(), "2026-11-05T10:00:00.000Z"));
        assert!(!holds(&r, &Facts::default(), "2026-11-05T11:00:00.000Z"));
        assert!(!holds(&json!({}), &Facts::default(), "2026-11-05T11:00:00.000Z"));
        assert!(holds(&r, &facts, "2026-11-05T11:00:00.000Z"));
    }

    #[test]
    fn a_mismatch_names_the_node_the_image_both_backends_and_the_kind() {
        let got = mismatch("n1", "backend-other", "sha256:ab", "other", "g1", &["test"]);
        assert_eq!(got, "gpu-backend-mismatch: n1 runs backend-other (sha256:ab), whose backend is other, on GPUs of the kind g1, whose backend is test");
        assert_eq!(backend_of(&config(json!({LABEL_BACKEND: "cuda"}))).as_deref(), Some("cuda"));
        assert_eq!(backend_of(&json!({"config": {}})), None);
    }

    #[test]
    fn a_pair_is_the_image_with_every_fact() {
        let f = Facts { driver: Some("xe".into()), kernel: Some("6.8.0-test".into()), vendor: Some("0x8086".into()), device: Some("0x7d55".into()) };
        let g = Facts { kernel: Some("6.8.0-test2".into()), ..f.clone() };
        assert_ne!(pair_key("sha256:a", &f), pair_key("sha256:a", &g));
        assert_ne!(pair_key("sha256:a", &f), pair_key("sha256:b", &f));
        assert_eq!(pair_key("sha256:a", &f), pair_key("sha256:a", &f.clone()));
    }

    #[test]
    fn a_pairs_results_are_kept_newest_first_and_cleared_one_at_a_time() {
        let dir = tempfile::tempdir().unwrap();
        let db = crate::db::Db::open(&dir.path().join("drome.db")).unwrap();
        let facts = json!({"driver": "xe", "kernel": "k", "vendor": null, "device": null});
        db.insert_gpu_probe(&json!({"probe": "p1", "image": "sha256:a", "facts": facts, "result": "failed"})).unwrap();
        db.insert_gpu_probe(&json!({"probe": "p2", "image": "sha256:a", "facts": facts, "result": "passed"})).unwrap();
        assert_eq!(db.gpu_probe_for("sha256:a", &facts).unwrap().unwrap()["probe"], "p2");
        assert!(db.gpu_probe_for("sha256:b", &facts).unwrap().is_none());
        assert_eq!(db.gpu_probes().unwrap().iter().map(|p| p["probe"].clone()).collect::<Vec<_>>(), vec![json!("p2"), json!("p1")]);
        assert!(db.delete_gpu_probe("p2").unwrap());
        assert!(!db.delete_gpu_probe("p2").unwrap());
        assert_eq!(db.gpu_probe_for("sha256:a", &facts).unwrap().unwrap()["probe"], "p1");
        drop(db);
        // They survive a restart.
        let db = crate::db::Db::open(&dir.path().join("drome.db")).unwrap();
        assert_eq!(db.gpu_probes().unwrap().len(), 1);
    }
}
