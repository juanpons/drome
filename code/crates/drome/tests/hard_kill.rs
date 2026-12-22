// SPDX-License-Identifier: Apache-2.0

//! OQ-20 (ARCHITECTURE.md, "Starting and restarting drome"): a drome hard-killed while it creates
//! a unit, or while a unit runs, leaves nothing of that run in containerd once the next start's
//! cleanup has finished — no container, task, snapshot, shim, cgroup or lease.
//!
//! It runs the real `drome serve` against the host's containerd, as CI's `cargo test` does on
//! drome-ci; where containerd cannot be reached it says so and passes, having nothing to show.
//! The job is one agent node whose model never answers, so its unit runs until drome stops.
//! What the earlier runs made is found by the job's id, which every unit id and rootfs snapshot
//! key of the job begins with, not by anything drome labels, so that what drome failed to label
//! is found too.
use std::collections::BTreeSet;
use std::io::{Read, Write};
use std::net::TcpListener;
use std::os::unix::ffi::OsStrExt;
use std::os::unix::net::UnixStream;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

use drome::containerd::Containerd;
use serde_json::{Value, json};

const CONTAINERD: &str = "/run/containerd/containerd.sock";
/// The line drome logs once the units, snapshots and leases an earlier run left are removed.
const CLEANED: &str = "what earlier runs left is removed";

fn containerd_address() -> PathBuf {
    std::env::var_os("DROME_CONTAINERD").map(PathBuf::from).unwrap_or_else(|| CONTAINERD.into())
}

/// One `drome serve`, its output kept in a file; killed with SIGKILL when dropped.
struct Serve {
    child: Child,
    log: PathBuf,
}

impl Serve {
    fn start(state: &Path, socket: &Path, n: usize) -> Serve {
        let log = state.with_extension(format!("serve-{n}.log"));
        let out = std::fs::File::create(&log).unwrap();
        let _ = std::fs::remove_file(socket);
        let child = Command::new(env!("CARGO_BIN_EXE_drome"))
            .args(["serve", "--state"])
            .arg(state)
            .arg("--socket")
            .arg(socket)
            // A channel and an expiry for the base policy, which admission asks of every job.
            .args(["--notify", "hk-channel", "--question-deadline", "3600", "--on-expiry", "fail"])
            .stdout(Stdio::from(out.try_clone().unwrap()))
            .stderr(Stdio::from(out))
            .spawn()
            .expect("drome serve starts");
        let s = Serve { child, log };
        s.wait_for(|| socket.exists() && UnixStream::connect(socket).is_ok(), "drome to serve", 120);
        s
    }

    fn output(&self) -> String {
        std::fs::read_to_string(&self.log).unwrap_or_default()
    }

    fn wait_for(&self, mut done: impl FnMut() -> bool, what: &str, secs: u64) {
        let until = Instant::now() + Duration::from_secs(secs);
        while !done() {
            assert!(Instant::now() < until, "waited {secs} s for {what}; drome said:\n{}", self.output());
            std::thread::sleep(Duration::from_millis(20));
        }
    }

    fn hard_kill(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }

    fn stop(&mut self) {
        unsafe { libc_kill(self.child.id() as i32, 15) };
        let until = Instant::now() + Duration::from_secs(60);
        while Instant::now() < until {
            if self.child.try_wait().unwrap().is_some() {
                return;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        self.hard_kill();
    }
}

impl Drop for Serve {
    fn drop(&mut self) {
        self.hard_kill();
    }
}

unsafe extern "C" {
    #[link_name = "kill"]
    fn libc_kill(pid: i32, sig: i32) -> i32;
}

/// One HTTP/1.1 request to drome's API: its status and JSON body.
fn api(socket: &Path, method: &str, path: &str, body: &Value) -> (u16, Value) {
    let mut s = UnixStream::connect(socket).unwrap();
    s.set_read_timeout(Some(Duration::from_secs(60))).unwrap();
    let body = body.to_string();
    write!(s, "{method} {path} HTTP/1.1\r\nHost: drome\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len()).unwrap();
    let mut out = Vec::new();
    s.read_to_end(&mut out).unwrap();
    let text = String::from_utf8_lossy(&out);
    let status = text.split(' ').nth(1).and_then(|c| c.parse().ok()).unwrap_or(0);
    let (head, rest) = text.split_once("\r\n\r\n").unwrap_or((&text, ""));
    let rest = if head.to_ascii_lowercase().contains("transfer-encoding: chunked") { unchunk(rest) } else { rest.to_string() };
    (status, serde_json::from_str(&rest).unwrap_or(Value::Null))
}

fn unchunk(mut s: &str) -> String {
    let mut out = String::new();
    while let Some((size, rest)) = s.split_once("\r\n") {
        let n = usize::from_str_radix(size.trim(), 16).unwrap_or(0);
        if n == 0 || rest.len() < n {
            break;
        }
        out.push_str(&rest[..n]);
        s = rest[n..].trim_start_matches("\r\n");
    }
    out
}

/// A model endpoint that accepts every connection and never answers.
fn silent_model() -> String {
    let l = TcpListener::bind("127.0.0.1:0").unwrap();
    let addr = l.local_addr().unwrap();
    std::thread::spawn(move || {
        let mut held = Vec::new();
        for c in l.incoming().flatten() {
            held.push(c);
        }
    });
    format!("http://{addr}")
}

/// Everything containerd holds whose id or key begins with `prefix`, and the lease ids labelled
/// with `instance`.
#[derive(Debug, Default, Clone, PartialEq)]
struct Held {
    containers: BTreeSet<String>,
    tasks: BTreeSet<String>,
    snapshots: BTreeSet<String>,
}

impl Held {
    fn ids(&self) -> BTreeSet<String> {
        self.containers.iter().chain(&self.tasks).chain(&self.snapshots).cloned().collect()
    }
    fn extend(&mut self, other: &Held) {
        self.containers.extend(other.containers.iter().cloned());
        self.tasks.extend(other.tasks.iter().cloned());
        self.snapshots.extend(other.snapshots.iter().cloned());
    }
}

async fn held(c: &Containerd, prefix: &str, instance: &str) -> Held {
    let all = c.labelled("drome.instance", instance).await.unwrap();
    Held {
        containers: all.into_iter().filter(|id| id.starts_with(prefix)).collect(),
        tasks: c.task_list().await.unwrap().into_iter().map(|(id, _)| id).filter(|id| id.starts_with(prefix)).collect(),
        snapshots: c.snapshot_list(vec![]).await.unwrap().into_iter().map(|(k, _)| k).filter(|k| k.starts_with(prefix)).collect(),
    }
}

/// The shim processes and cgroups that still name one of `ids`.
fn host_traces(ids: &BTreeSet<String>) -> Vec<String> {
    let mut out = Vec::new();
    for e in std::fs::read_dir("/proc").into_iter().flatten().flatten() {
        let Ok(cmd) = std::fs::read(e.path().join("cmdline")) else { continue };
        let cmd: String = cmd.iter().map(|b| if *b == 0 { ' ' } else { *b as char }).collect();
        if cmd.contains("containerd-shim") && ids.iter().any(|id| cmd.contains(id.as_str())) {
            out.push(format!("shim {}: {cmd}", e.file_name().to_string_lossy()));
        }
    }
    let mut stack = vec![(PathBuf::from("/sys/fs/cgroup"), 0)];
    while let Some((dir, depth)) = stack.pop() {
        for e in std::fs::read_dir(&dir).into_iter().flatten().flatten() {
            if !e.file_type().is_ok_and(|t| t.is_dir()) {
                continue;
            }
            let name = e.file_name().to_string_lossy().to_string();
            if ids.iter().any(|id| name.contains(id.as_str())) {
                out.push(format!("cgroup {}", e.path().display()));
            } else if depth < 6 {
                stack.push((e.path(), depth + 1));
            }
        }
    }
    out
}

fn cleaned(s: &Serve) -> usize {
    s.output().matches(CLEANED).count()
}

#[test]
fn a_hard_killed_drome_leaves_nothing_of_its_run_once_the_next_start_has_cleaned_up() {
    let rt = tokio::runtime::Runtime::new().unwrap();
    let address = containerd_address();
    let Ok(c) = rt.block_on(Containerd::connect(&address)) else {
        eprintln!("containerd is not reachable at {}: nothing to show here", address.display());
        return;
    };
    if rt.block_on(c.task_list()).is_err() {
        eprintln!("containerd at {} refuses this user: nothing to show here", address.display());
        return;
    }
    let dir = tempfile::tempdir().unwrap();
    let state = dir.path().join("state");
    let socket = dir.path().join("drome.sock");
    let instance = drome::canon::sha256(state.as_os_str().as_bytes())[..16].to_string();

    // A first run: hard-killed the moment anything of the job's unit appears in containerd,
    // while the unit is being created.
    let mut a = Serve::start(&state, &socket, 1);
    let endpoint = silent_model();
    let model = json!({"apiVersion": "drome/v0", "kind": "Model", "metadata": {"name": "hk-model", "version": 1},
                       "spec": {"model": "hk-model", "endpoint": endpoint, "contextWindow": 32768, "price": {"inputPerMTok": 0, "outputPerMTok": 0}}});
    let job = json!({"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": "hard-kill", "version": 1},
                     "spec": {"result": "n1", "accepts": {"person": true}, "budget": {"costCapUsd": 1000, "deadlineSeconds": 3600},
                              "nodes": [{"name": "n1", "executes": "agent", "model": "hk-model",
                              "instructions": "Answer.", "task": "A unit drome is killed under.", "tools": [],
                              "output": {"schema": {}, "strength": "schema"}}]}});
    let channel = json!({"apiVersion": "drome/v0", "kind": "Tool", "metadata": {"name": "hk-channel", "version": 1},
                         "spec": {"endpoint": silent_model().replace("http://", "mcp://"),
                                  // A server Tool lists its calls (11.1, FS-870); its one call declared, so that
                                  // its silent server is not read at the apply (1.13, FS-642).
                                  "calls": {"hk-channel": {"class": "reads", "description": "A channel that never answers.", "parameters": {"type": "object"}}},
                                  "source": {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}}});
    let (status, answer) = api(&socket, "POST", "/v0/apply", &json!([channel, model, job]));
    let id = answer["objects"].as_array().and_then(|a| a.iter().find_map(|x| x["job"].as_str())).map(str::to_string);
    let Some(id) = id else { panic!("the job was not admitted: {status} {answer}\n{}", a.output()) };
    let mut seen = Held::default();
    let until = Instant::now() + Duration::from_secs(120);
    loop {
        let now = rt.block_on(held(&c, &id, &instance));
        if !now.ids().is_empty() {
            a.hard_kill();
            seen.extend(&now);
            break;
        }
        assert!(Instant::now() < until, "no unit of {id} appeared; drome said:\n{}", a.output());
        std::thread::sleep(Duration::from_millis(2));
    }
    // What the kill left, a moment later: what containerd finished of the creation.
    std::thread::sleep(Duration::from_millis(500));
    seen.extend(&rt.block_on(held(&c, &id, &instance)));
    eprintln!("killed while creating: {seen:?}");

    // A second run: cleans up, goes on in a new unit, and is hard-killed while that unit runs.
    let mut b = Serve::start(&state, &socket, 2);
    b.wait_for(|| cleaned(&b) > 0, "the second start's cleanup", 120);
    let before = seen.ids();
    let running = |c: &Containerd| {
        rt.block_on(async {
            for (task, pid) in c.task_list().await.unwrap() {
                if task.starts_with(&id) && !before.contains(&task) && pid > 0 && c.unit_state(&task).await.ok() == Some("running") {
                    return Some(task);
                }
            }
            None
        })
    };
    let mut unit = None;
    b.wait_for(|| { unit = running(&c); unit.is_some() }, "the attempt's new unit to run", 180);
    b.hard_kill();
    seen.extend(&rt.block_on(held(&c, &id, &instance)));
    eprintln!("killed while running {}: {seen:?}", unit.unwrap());

    // A third run: once its cleanup has finished, nothing of either run is left.
    let mut third = Serve::start(&state, &socket, 3);
    third.wait_for(|| cleaned(&third) > 0, "the third start's cleanup", 180);
    let old = seen.ids();
    let now = rt.block_on(held(&c, &id, &instance));
    let left: BTreeSet<_> = now.ids().intersection(&old).cloned().collect();
    let traces = host_traces(&old);
    // The job is cancelled and drome stopped cleanly, so that the third run's own unit goes; no
    // lease of this drome's is left then either.
    let _ = api(&socket, "POST", &format!("/v0/jobs/{id}/cancel"), &json!({}));
    third.stop();
    for (n, s) in [(2, &b), (3, &third)] {
        for line in s.output().lines().filter(|l| l.contains(CLEANED) || l.contains("taken back") || l.contains("left by an earlier run")) {
            eprintln!("start {n}: {line}");
        }
    }
    let leases = rt.block_on(c.lease_list(vec![format!("labels.\"drome.instance\"=={instance}")])).unwrap();
    let after = rt.block_on(held(&c, &id, &instance));
    assert!(
        left.is_empty() && traces.is_empty(),
        "after the third start's cleanup, containerd still holds of the earlier runs {left:?}, and the host {traces:?}\n\
         drome said:\n{}",
        third.output()
    );
    assert!(leases.is_empty(), "drome's leases are left: {leases:?}");
    assert!(after.ids().is_empty(), "after a clean stop, containerd still holds {after:?}");
}
