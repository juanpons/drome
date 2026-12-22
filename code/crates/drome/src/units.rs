// SPDX-License-Identifier: Apache-2.0

//! Execution units: the OCI specs drome hands containerd for an attempt's agent unit, program
//! unit and sandbox unit (ARCHITECTURE.md, "What `full` isolation is", "The socket").
//!
//! A unit gets its own process, mount, network, IPC, UTS, cgroup and user namespaces, the
//! attempt unprivileged inside the last; a network namespace with loopback alone, so its socket
//! is its only way out (FS-51); a read-only root; no host device; no capabilities and no new
//! privileges; a seccomp profile that refuses what no unit needs; and memory, CPU and process
//! limits. That is `full` (FS-52). A test build can start units without one of the four
//! features a runtime profile names, and then records `partial`.
use std::path::Path;

use serde_json::{Value, json};

use crate::image::UID;

/// The isolation features a runtime profile can leave out (ARCHITECTURE.md, "The seams area
/// 1.2 adds").
pub const FEATURES: &[&str] = &["user-namespace", "seccomp", "read-only-root", "limits"];

/// Where the attempt's directory — its socket and its token — is mounted in its units.
pub const ATTEMPT_MOUNT: &str = "/run/drome";
/// The attempt's socket and token, in its directory and so in the unit.
pub const SOCKET: &str = "drome.sock";
pub const TOKEN: &str = "token";
/// Where a sandbox unit finds the loop, whose `pause` is its init process.
pub const PAUSE_PATH: &str = "/.drome/loop";

const MEMORY: u64 = 512 << 20;
const PIDS: u64 = 256;
/// The host ids a unit's user namespace maps its ids onto: nobody's on the host, and never
/// drome's own, so a process that left its unit would hold no one's files.
const HOST_ID_BASE: u64 = 1 << 30;
/// How many ids a unit's own range maps, from 0. A unit given GPUs also maps each device's host
/// group alone, at unit gids from here (ARCHITECTURE.md, "A unit can open its GPU").
pub const ID_RANGE: u64 = 65536;

/// The host id a unit's id `id` is, under its spec: mapped, in a user namespace, else itself.
pub fn host_id(spec: &Value, id: u64) -> u32 {
    if spec["linux"].get("uidMappings").is_some() { (HOST_ID_BASE + id) as u32 } else { id as u32 }
}

/// What a unit is started with: every isolation feature, or all but one.
#[derive(Clone, Debug, Default)]
pub struct Profile {
    pub without: Option<String>,
}

impl Profile {
    pub fn has(&self, feature: &str) -> bool {
        self.without.as_deref() != Some(feature)
    }

    /// `full` or `partial`, as the unit's attempt records it (FS-52): what it was given.
    pub fn isolation(&self) -> &'static str {
        if FEATURES.iter().all(|f| self.has(f)) { "full" } else { "partial" }
    }
}

fn process(args: Vec<String>, env: Vec<String>, cwd: &str) -> Value {
    json!({
        "terminal": false,
        "user": {"uid": UID, "gid": UID},
        "args": args,
        "env": env,
        "cwd": cwd,
        "capabilities": {"bounding": [], "effective": [], "permitted": [], "ambient": []},
        "rlimits": [{"type": "RLIMIT_NOFILE", "hard": 1024u64, "soft": 1024u64}],
        "noNewPrivileges": true,
        // The kernel takes a unit before it takes drome, when the host runs out of memory
        // (7.11, FS-731): every unit's process, and each exec in it.
        "oomScoreAdj": OOM_SCORE_ADJ,
    })
}

/// The `oom_score_adj` every process of a unit runs at (FS-731): above drome's own.
pub const OOM_SCORE_ADJ: i64 = 500;

/// System calls no unit needs, refused with EPERM: mounting, namespaces, the kernel's keys,
/// modules and clock, tracing other processes, and reaching the host's handles.
const REFUSED_SYSCALLS: &[&str] = &[
    "acct", "add_key", "bpf", "clock_adjtime", "clock_settime", "create_module", "delete_module",
    "finit_module", "fsconfig", "fsmount", "fsopen", "fspick", "get_kernel_syms", "init_module",
    "io_uring_enter", "io_uring_register", "io_uring_setup", "ioperm", "iopl", "kcmp",
    "kexec_file_load", "kexec_load", "keyctl", "lookup_dcookie", "mount", "mount_setattr",
    "move_mount", "name_to_handle_at", "nfsservctl", "open_by_handle_at", "open_tree",
    "perf_event_open", "pivot_root", "process_vm_readv", "process_vm_writev", "ptrace",
    "query_module", "quotactl", "reboot", "request_key", "setns", "settimeofday", "swapoff",
    "swapon", "syslog", "umount2", "unshare", "uselib", "userfaultfd", "ustat",
];

fn seccomp() -> Value {
    let arches: &[&str] = match std::env::consts::ARCH {
        "x86_64" => &["SCMP_ARCH_X86_64", "SCMP_ARCH_X86", "SCMP_ARCH_X32"],
        "aarch64" => &["SCMP_ARCH_AARCH64", "SCMP_ARCH_ARM"],
        _ => &[],
    };
    json!({
        "defaultAction": "SCMP_ACT_ALLOW",
        "architectures": arches,
        "syscalls": [{"names": REFUSED_SYSCALLS, "action": "SCMP_ACT_ERRNO", "errnoRet": 1}],
    })
}

fn spec(id: &str, process: Value, extra_mounts: Vec<Value>, profile: &Profile) -> Value {
    let mut mounts = vec![
        json!({"destination": "/proc", "type": "proc", "source": "proc", "options": ["nosuid", "noexec", "nodev"]}),
        json!({"destination": "/dev", "type": "tmpfs", "source": "tmpfs", "options": ["nosuid", "strictatime", "mode=755", "size=65536k"]}),
        json!({"destination": "/dev/pts", "type": "devpts", "source": "devpts",
               "options": ["nosuid", "noexec", "newinstance", "ptmxmode=0666", "mode=0620"]}),
        json!({"destination": "/dev/shm", "type": "tmpfs", "source": "shm", "options": ["nosuid", "noexec", "nodev", "mode=1777", "size=65536k"]}),
        json!({"destination": "/dev/mqueue", "type": "mqueue", "source": "mqueue", "options": ["nosuid", "noexec", "nodev"]}),
        json!({"destination": "/sys", "type": "sysfs", "source": "sysfs", "options": ["nosuid", "noexec", "nodev", "ro"]}),
        json!({"destination": "/tmp", "type": "tmpfs", "source": "tmpfs", "options": ["nosuid", "nodev", "mode=1777", "size=65536k"]}),
    ];
    mounts.extend(extra_mounts);
    let mut namespaces = vec![
        json!({"type": "pid"}),
        json!({"type": "ipc"}),
        json!({"type": "uts"}),
        json!({"type": "mount"}),
        json!({"type": "network"}),
        json!({"type": "cgroup"}),
    ];
    let mut resources = json!({"devices": [{"allow": false, "access": "rwm"}]});
    if profile.has("limits") {
        resources["memory"] = json!({"limit": MEMORY});
        resources["pids"] = json!({"limit": PIDS});
        resources["cpu"] = json!({"shares": 1024u64});
    }
    let mut linux = json!({
        "resources": resources,
        "cgroupsPath": format!("/drome/{id}"),
        "maskedPaths": ["/proc/acpi", "/proc/asound", "/proc/kcore", "/proc/keys", "/proc/latency_stats",
                        "/proc/timer_list", "/proc/timer_stats", "/proc/sched_debug", "/proc/scsi",
                        "/sys/firmware", "/sys/devices/virtual/powercap"],
        "readonlyPaths": ["/proc/bus", "/proc/fs", "/proc/irq", "/proc/sys", "/proc/sysrq-trigger"],
    });
    if profile.has("user-namespace") {
        namespaces.push(json!({"type": "user"}));
        let map = json!([{"containerID": 0, "hostID": HOST_ID_BASE, "size": ID_RANGE}]);
        linux["uidMappings"] = map.clone();
        linux["gidMappings"] = map;
    }
    if profile.has("seccomp") {
        linux["seccomp"] = seccomp();
    }
    linux["namespaces"] = json!(namespaces);
    json!({
        "ociVersion": "1.1.0",
        "process": process,
        "root": {"path": "rootfs", "readonly": profile.has("read-only-root")},
        "hostname": "unit",
        "mounts": mounts,
        "linux": linux,
    })
}

/// The attempt's directory, mounted read-only where the unit protocol says its socket is.
fn attempt_mount(dir: &Path) -> Value {
    json!({"destination": ATTEMPT_MOUNT, "type": "bind", "source": dir.display().to_string(),
           "options": ["rbind", "ro", "nosuid", "nodev", "noexec"]})
}

/// An agent's unit: the loop, and the attempt's directory.
pub fn agent_spec(id: &str, attempt_dir: &Path, profile: &Profile) -> Value {
    spec(id, process(vec![crate::image::LOOP_PATH.into()], vec![], "/"), vec![attempt_mount(attempt_dir)], profile)
}

/// A program's unit: the image it declares (FS-47) running its command, with the environment
/// and working directory the image's config gives, and the attempt's directory.
pub fn program_spec(id: &str, command: &[String], config: &Value, attempt_dir: &Path, profile: &Profile) -> Value {
    let c = &config["config"];
    let mut env: Vec<String> =
        c["Env"].as_array().into_iter().flatten().filter_map(|e| e.as_str().map(str::to_string)).collect();
    if !env.iter().any(|e| e.starts_with("PATH=")) {
        env.push(format!("PATH={DEFAULT_PATH}"));
    }
    let cwd = c["WorkingDir"].as_str().filter(|w| w.starts_with('/')).unwrap_or("/");
    spec(id, process(command.to_vec(), env, cwd), vec![attempt_mount(attempt_dir)], profile)
}

/// The file a Check's unit finds the output it checks in, under /run/drome (ARCHITECTURE.md,
/// "How an output is checked").
pub const CHECKED_OUTPUT: &str = "output";

/// A Check's unit: its image running its command, fenced as a program's is, with no socket at
/// all, since it needs nothing from drome. Its directory, mounted read-only at /run/drome, holds
/// the output alone.
pub fn check_spec(id: &str, command: &[String], config: &Value, check_dir: &Path, profile: &Profile) -> Value {
    program_spec(id, command, config, check_dir, profile)
}

/// Where drome-input is in a sandbox unit, first on its PATH (1.13, FS-645).
pub const INPUT_MOUNT: &str = "/run/drome/bin";
/// drome-input's file name, in its folder and in the unit.
pub const INPUT_NAME: &str = "drome-input";

/// drome-output's file name, beside drome-input, which it is (2.6, FS-669).
pub const OUTPUT_NAME: &str = "drome-output";

/// drome-call's file name, beside them, which it is too (10.5, FS-790).
pub const CALL_NAME: &str = "drome-call";

/// Mounts drome's folder of drome-input and drome-output at /run/drome/bin in a program's unit, as
/// a sandbox unit has it (2.6, FS-669).
pub fn give_bin(spec: &mut Value, loop_bin: &Path) {
    if let Some(m) = spec["mounts"].as_array_mut() {
        m.push(json!({"destination": INPUT_MOUNT, "type": "bind", "source": input_dir(loop_bin).display().to_string(),
                      "options": ["rbind", "ro", "nosuid", "nodev"]}));
    }
    // Last on the unit's PATH, so a program calls them by name and the image's own commands are
    // found first (FS-686, issue #277).
    if let Some(env) = spec["process"]["env"].as_array_mut() {
        match env.iter_mut().find(|e| e.as_str().is_some_and(|e| e.starts_with("PATH="))) {
            Some(p) => {
                let path = p.as_str().unwrap_or("PATH=").to_string();
                *p = json!(format!("{path}:{INPUT_MOUNT}"));
            }
            None => env.push(json!(format!("PATH={DEFAULT_PATH}:{INPUT_MOUNT}"))),
        }
    }
}

/// containerd's PATH for an image that sets none.
pub const DEFAULT_PATH: &str = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin";

/// The folder drome-input is installed in, beside the loop.
pub fn input_dir(loop_bin: &Path) -> std::path::PathBuf {
    loop_bin.parent().unwrap_or(Path::new("/")).join("input")
}

/// What a VM sandbox's unit needs beside a sandbox unit's (1.15): memory for the VM's own, room in
/// /var/tmp for the writes QEMU's `-snapshot` keeps there, and the host's /dev/kvm when it is
/// given (FS-661, FS-682).
#[derive(Clone, Debug, Default)]
pub struct VmUnit {
    pub memory_mib: u64,
    pub kvm: Option<crate::resources::Device>,
}

/// The groups a sandbox unit's processes hold beside their own: /dev/kvm's, when the unit is given
/// it (FS-682), as a GPU's unit holds its devices' (ARCHITECTURE.md, "A unit can open its GPU"):
/// the unit gid it is mapped at, from 65536, in a user namespace; the host group itself without
/// one. The unit's init process and every exec in it hold them.
pub fn sandbox_groups(profile: &Profile, vm: Option<&VmUnit>) -> Vec<u64> {
    match vm.and_then(|v| v.kvm.as_ref()) {
        Some(_) if profile.has("user-namespace") => vec![ID_RANGE],
        Some(k) => vec![k.gid as u64],
        None => vec![],
    }
}

/// What a VM unit's memory limit adds to the VM's own: QEMU, the driver and /var/tmp.
const VM_OVERHEAD: u64 = 1024 << 20;
const VM_TMP: &str = "size=524288k";

/// A sandbox unit: the sandbox tool's image, idle under the loop's `pause` until drome starts an
/// exec in it for each call (ARCHITECTURE.md, "A `sandbox` tool is not MCP"), with a socket of
/// its own that serves reads alone (FS-375), and drome-input at /run/drome/bin (1.13). The
/// attempt's sandbox folder has a `bin` folder for that mount to stand on.
pub fn sandbox_spec(id: &str, loop_bin: &Path, sandbox_dir: &Path, profile: &Profile, vm: Option<&VmUnit>) -> Value {
    let mut s = spec(
        id,
        process(vec![PAUSE_PATH.into(), "pause".into()], vec![], "/"),
        vec![
            json!({"destination": PAUSE_PATH, "type": "bind", "source": loop_bin.display().to_string(),
                   "options": ["rbind", "ro", "nosuid", "nodev"]}),
            attempt_mount(sandbox_dir),
            json!({"destination": INPUT_MOUNT, "type": "bind", "source": input_dir(loop_bin).display().to_string(),
                   "options": ["rbind", "ro", "nosuid", "nodev"]}),
        ],
        profile,
    );
    if let Some(vm) = vm {
        if profile.has("limits") {
            s["linux"]["resources"]["memory"] = json!({"limit": (vm.memory_mib << 20) + VM_OVERHEAD});
        }
        // QEMU keeps a -snapshot's writes in /var/tmp, whatever TMPDIR says.
        if let Some(m) = s["mounts"].as_array_mut() {
            m.push(json!({"destination": "/var/tmp", "type": "tmpfs", "source": "tmpfs", "options": ["nosuid", "nodev", "mode=1777", VM_TMP]}));
        }
        // KVM, the one device a sandbox unit is ever given, and only this one (FS-661): the host's
        // node, opened through its group, which the user namespace maps alone at a unit gid from
        // 65536 and the unit's processes hold (FS-682). The host's node keeps its owner, group and
        // mode; in a user namespace the runtime binds it, and the mode below is not used.
        if let Some(k) = &vm.kvm {
            s["linux"]["devices"] = json!([{"path": crate::resources::KVM, "type": "c", "major": k.major, "minor": k.minor,
                                            "fileMode": 0o660, "uid": 0, "gid": k.gid}]);
            if let Some(d) = s["linux"]["resources"]["devices"].as_array_mut() {
                d.push(json!({"allow": true, "type": "c", "major": k.major, "minor": k.minor, "access": "rwm"}));
            }
            if let Some(map) = s["linux"].get_mut("gidMappings").and_then(Value::as_array_mut) {
                map.push(json!({"containerID": ID_RANGE, "hostID": k.gid, "size": 1}));
            }
            s["process"]["user"]["additionalGids"] = json!(sandbox_groups(profile, Some(vm)));
        }
    }
    s
}

/// The working directory of every exec in a sandbox unit: the one folder its read-only root lets
/// it write, which lasts the attempt (2.6): a named output's `file` is relative to it (FS-665).
pub const WORK_DIR: &str = "/tmp";

/// One exec in a sandbox unit: the tool's command, as the unit's user, drome-input first on its
/// PATH (1.13), in the unit's working directory (2.6).
pub fn exec_process(command: &[String]) -> Value {
    process(command.to_vec(), vec![format!("PATH={INPUT_MOUNT}:/bin:/usr/bin:/sbin:/usr/sbin")], WORK_DIR)
}

/// As `exec_process`, holding `groups` beside the unit's user's own, as the unit's init process
/// does (`sandbox_groups`, FS-682).
pub fn exec_process_holding(command: &[String], groups: &[u64]) -> Value {
    let mut p = exec_process(command);
    if !groups.is_empty() {
        p["user"]["additionalGids"] = json!(groups);
    }
    p
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 7.11, FS-731: every unit's process, and every exec in one, runs at oom_score_adj 500.
    #[test]
    fn every_units_process_is_taken_by_the_kernel_before_drome() {
        let dir = Path::new("/tmp/x");
        let profile = Profile::default();
        let command = vec!["true".to_string()];
        let specs = [
            agent_spec("u", dir, &profile),
            program_spec("u", &command, &json!({}), dir, &profile),
            check_spec("u", &command, &json!({}), dir, &profile),
            sandbox_spec("u", dir, dir, &profile, None),
        ];
        for s in &specs {
            assert_eq!(s["process"]["oomScoreAdj"], 500, "{}", s["process"]);
        }
        assert_eq!(exec_process(&command)["oomScoreAdj"], 500);
        assert_eq!(exec_process_holding(&command, &[7])["oomScoreAdj"], 500);
    }

    fn namespaces(s: &Value) -> Vec<&str> {
        s["linux"]["namespaces"].as_array().unwrap().iter().map(|n| n["type"].as_str().unwrap()).collect()
    }

    #[test]
    fn a_sandbox_unit_has_drome_input_and_a_vm_unit_kvm_only_when_given() {
        let s = sandbox_spec("s", Path::new("/state/bin/drome-loop"), Path::new("/state/sandboxes/a"), &Profile::default(), None);
        let input = s["mounts"].as_array().unwrap().iter().find(|m| m["destination"] == INPUT_MOUNT).unwrap();
        assert_eq!(input["source"], "/state/bin/input");
        assert!(!input["options"].as_array().unwrap().contains(&json!("noexec")));
        assert!(s["linux"].get("devices").is_none());
        assert_eq!(s["linux"]["resources"]["memory"]["limit"], MEMORY);
        let vm = VmUnit { memory_mib: 512, kvm: None };
        let s = sandbox_spec("s", Path::new("/b/drome-loop"), Path::new("/s"), &Profile::default(), Some(&vm));
        assert!(s["linux"].get("devices").is_none());
        assert!(s["process"]["user"].get("additionalGids").is_none());
        assert_eq!(s["linux"]["gidMappings"].as_array().unwrap().len(), 1);
        assert_eq!(s["linux"]["resources"]["memory"]["limit"], (512u64 << 20) + VM_OVERHEAD);
        assert!(exec_process(&["x".into()])["env"][0].as_str().unwrap().starts_with("PATH=/run/drome/bin:"));
        let image = json!({"config": {"Env": ["A=1", "PATH=/usr/local/bin:/usr/bin:/bin"]}});
        let mut p = program_spec("p", &["x".into()], &image, Path::new("/s"), &Profile::default());
        give_bin(&mut p, Path::new("/b/drome-loop"));
        assert_eq!(p["process"]["env"][1], "PATH=/usr/local/bin:/usr/bin:/bin:/run/drome/bin");
        let mut p = program_spec("p", &["x".into()], &json!({}), Path::new("/s"), &Profile::default());
        give_bin(&mut p, Path::new("/b/drome-loop"));
        assert_eq!(p["process"]["env"][0], format!("PATH={DEFAULT_PATH}:/run/drome/bin"));
        assert!(exec_process_holding(&["x".into()], &sandbox_groups(&Profile::default(), Some(&vm)))["user"].get("additionalGids").is_none());
    }

    /// FS-682: a unit given /dev/kvm has the host's node, allowed by its numbers, its host group
    /// mapped alone at 65536 and held by the unit's process and every exec; without a user
    /// namespace, the host group itself.
    #[test]
    fn a_unit_given_kvm_holds_its_group() {
        let kvm = crate::resources::Device { path: "/dev/kvm".into(), major: 1, minor: 3, gid: 993 };
        let vm = VmUnit { memory_mib: 512, kvm: Some(kvm) };
        let s = sandbox_spec("s", Path::new("/b/drome-loop"), Path::new("/s"), &Profile::default(), Some(&vm));
        assert_eq!(s["linux"]["devices"], json!([{"path": "/dev/kvm", "type": "c", "major": 1, "minor": 3, "fileMode": 0o660, "uid": 0, "gid": 993}]));
        assert!(s["linux"]["resources"]["devices"].as_array().unwrap().contains(&json!({"allow": true, "type": "c", "major": 1, "minor": 3, "access": "rwm"})));
        assert_eq!(s["linux"]["gidMappings"][1], json!({"containerID": ID_RANGE, "hostID": 993, "size": 1}));
        assert_eq!(s["linux"]["uidMappings"].as_array().unwrap().len(), 1);
        assert_eq!(s["process"]["user"]["additionalGids"], json!([ID_RANGE]));
        let groups = sandbox_groups(&Profile::default(), Some(&vm));
        assert_eq!(exec_process_holding(&["x".into()], &groups)["user"]["additionalGids"], json!([ID_RANGE]));
        let partial = Profile { without: Some("user-namespace".into()) };
        let s = sandbox_spec("s", Path::new("/b/drome-loop"), Path::new("/s"), &partial, Some(&vm));
        assert!(s["linux"].get("gidMappings").is_none());
        assert_eq!(s["process"]["user"]["additionalGids"], json!([993]));
        assert_eq!(sandbox_groups(&partial, Some(&vm)), vec![993]);
    }

    #[test]
    fn a_unit_has_loopback_alone_and_its_socket_read_only() {
        let s = agent_spec("a-u1", Path::new("/state/attempts/a"), &Profile::default());
        assert!(namespaces(&s).contains(&"network"));
        let bind = s["mounts"].as_array().unwrap().iter().find(|m| m["destination"] == ATTEMPT_MOUNT).unwrap();
        assert!(bind["options"].as_array().unwrap().contains(&json!("ro")));
        assert_eq!(s["root"]["readonly"], true);
        assert_eq!(s["process"]["user"]["uid"], UID);
        assert_eq!(s["process"]["capabilities"]["bounding"], json!([]));
    }

    #[test]
    fn full_is_every_feature_and_each_one_left_out_is_partial() {
        let full = Profile::default();
        assert_eq!(full.isolation(), "full");
        let s = agent_spec("u", Path::new("/a"), &full);
        assert!(namespaces(&s).contains(&"user"));
        assert_eq!(s["linux"]["uidMappings"][0]["containerID"], 0);
        assert!(s["linux"]["seccomp"]["syscalls"][0]["names"].as_array().unwrap().contains(&json!("mount")));
        assert!(s["linux"]["resources"]["memory"]["limit"].is_u64());
        for f in FEATURES {
            let p = Profile { without: Some(f.to_string()) };
            assert_eq!(p.isolation(), "partial");
            let s = agent_spec("u", Path::new("/a"), &p);
            let gone = match *f {
                "user-namespace" => !namespaces(&s).contains(&"user") && s["linux"].get("uidMappings").is_none(),
                "seccomp" => s["linux"].get("seccomp").is_none(),
                "read-only-root" => s["root"]["readonly"] == false,
                "limits" => s["linux"]["resources"].get("memory").is_none(),
                _ => unreachable!(),
            };
            assert!(gone, "{f} is still in the spec");
        }
    }

    #[test]
    fn a_program_runs_its_command_with_its_image_environment() {
        let config = json!({"config": {"Env": ["PATH=/bin"], "WorkingDir": "/"}});
        let cmd = vec!["/bin/sh".to_string(), "-c".into(), "true".into()];
        let s = program_spec("p", &cmd, &config, Path::new("/a"), &Profile::default());
        assert_eq!(s["process"]["args"], json!(cmd));
        assert_eq!(s["process"]["env"], json!(["PATH=/bin"]));
    }

    #[test]
    fn a_check_sees_its_directory_alone_read_only_and_is_fenced_as_a_program() {
        let config = json!({"config": {}});
        let cmd = vec!["/bin/sh".to_string(), "-c".into(), "exit 0".into()];
        let s = check_spec("k", &cmd, &config, Path::new("/state/checks/k"), &Profile::default());
        let binds: Vec<&Value> = s["mounts"].as_array().unwrap().iter().filter(|m| m["type"] == "bind").collect();
        assert_eq!(binds.len(), 1, "{binds:?}");
        assert_eq!(binds[0]["source"], "/state/checks/k");
        assert_eq!(binds[0]["destination"], ATTEMPT_MOUNT);
        assert!(binds[0]["options"].as_array().unwrap().contains(&json!("ro")));
        assert!(namespaces(&s).contains(&"network"));
        assert_eq!(s["root"]["readonly"], true);
    }
}
