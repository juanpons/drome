// SPDX-License-Identifier: Apache-2.0

//! Resources (ARCHITECTURE.md, "drome's API, from area 7.3"; FS-335 to FS-340): what the host
//! offers, the ledger of what units hold, and what a unit that declares resources is given.
//!
//! - **What the host offers** is declared when drome starts, `--host-resources <file>`, and what
//!   the file leaves out is detected: processors from the affinity drome runs with, memory from
//!   `MemTotal`. GPUs are never detected, since their kinds are the owner's names; `--gpus <n>`
//!   (4.1) adds n of kind `gpu` with no devices. A GPU's devices are host character devices.
//! - **The ledger** is what the current attempts hold, their claims' `resources` (4.1: a fenced
//!   attempt holds nothing), and what the Checks running hold. GPUs and the processors of a
//!   cpuset are held by index; processors without a cpuset, and memory, by count.
//! - **What an attempt is given** is fixed when it starts and recorded on its `attempt-started`
//!   record: the GPUs and processors free then, or, when they are busy, the ones it then waits
//!   for. It is claimed only once all of it is free, and never starts with part (FS-337).
//! - **Its unit gets exactly that** (FS-335): a CPU quota and, for whole processors, a cpuset;
//!   `memory.max` with no swap; each GPU's device nodes allowed and mounted at their paths, and
//!   their host groups mapped into its user namespace and held by its process, so that it can
//!   open them (BS-531); the file `/run/drome/resources.json` and `DROME_GPUS`.
use std::collections::BTreeSet;
use std::os::unix::fs::{FileTypeExt, MetadataExt};
use std::path::Path;

use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

/// The kind of the GPUs `--gpus <n>` declares (4.1): counted, with no devices.
pub const COUNTED_KIND: &str = "gpu";
/// The file a unit that declares resources reads what it was given from, in its attempt's
/// directory and so at /run/drome.
pub const GIVEN_FILE: &str = "resources.json";
/// What raises the question of a node past its resource wait.
pub const RAISED_BY: &str = "resources";
/// A CPU quota's period, in microseconds.
const PERIOD: u64 = 100_000;

/// One device node of a GPU, as the host has it.
#[derive(Clone, Debug, PartialEq)]
pub struct Device {
    pub path: String,
    pub major: u64,
    pub minor: u64,
    /// Its host group, which a unit given it maps and holds (ARCHITECTURE.md, "A unit can open
    /// its GPU").
    pub gid: u32,
}

/// One GPU the host offers.
#[derive(Clone, Debug, PartialEq)]
pub struct Gpu {
    pub index: u64,
    pub kind: String,
    pub devices: Vec<Device>,
    /// Host folders bound read-only, at their own paths, into every unit given this GPU: the
    /// user-space half of its driver that must be the host's, as WSL keeps CUDA's in
    /// /usr/lib/wsl (7.7, FS-602).
    pub libraries: Vec<String>,
    /// The backend the owner declares the GPU driven by, compared with an image's
    /// `org.drome.gpu.backend` (7.7, FS-604); none, and the image's probe decides.
    pub backend: Option<String>,
    /// What drome read of its device at start (7.6, FS-585).
    pub facts: Facts,
}

impl Gpu {
    /// A GPU of `kind` with `devices` and nothing else declared.
    pub fn new(index: u64, kind: impl Into<String>, devices: Vec<Device>) -> Gpu {
        Gpu { index, kind: kind.into(), devices, libraries: vec![], backend: None, facts: Facts::default() }
    }
}

/// A GPU's facts (7.6, FS-585): its kernel driver's name, the kernel release, and its device's
/// PCI vendor and device ids; each null when the host does not give it. With an image's digest,
/// they name a pair, which a probe proves (FS-586).
#[derive(Clone, Debug, Default, PartialEq, Eq, Hash, PartialOrd, Ord, Serialize, Deserialize)]
pub struct Facts {
    pub driver: Option<String>,
    pub kernel: Option<String>,
    pub vendor: Option<String>,
    pub device: Option<String>,
}

impl Facts {
    pub fn to_json(&self) -> Value {
        json!({"driver": self.driver, "kernel": self.kernel, "vendor": self.vendor, "device": self.device})
    }

    /// The facts as a reason names them: `<driver> <kernel> <vendor>:<device>`, `null` for one
    /// missing.
    pub fn named(&self) -> String {
        let f = |v: &Option<String>| v.clone().unwrap_or_else(|| "null".into());
        format!("{} {} {}:{}", f(&self.driver), f(&self.kernel), f(&self.vendor), f(&self.device))
    }

    /// What a GPU's DRM node shows on this host (ARCHITECTURE.md, "The host's GPU facts"): the
    /// first of `devices` that is `/dev/dri/renderD<n>` or `/dev/dri/card<n>`, read under
    /// `sysfs`. A GPU with no DRM node has none of them.
    pub fn read(devices: &[Device], sysfs: &Path, kernel: Option<String>) -> Facts {
        let Some(node) = devices.iter().find_map(|d| drm_node(&d.path)) else { return Facts::default() };
        let dev = sysfs.join("class/drm").join(node).join("device");
        let text = |name: &str| std::fs::read_to_string(dev.join(name)).ok().map(|t| t.trim().to_string()).filter(|t| !t.is_empty());
        let driver = std::fs::read_link(dev.join("driver")).ok().and_then(|p| p.file_name().map(|n| n.to_string_lossy().into_owned()));
        Facts { driver, kernel, vendor: text("vendor"), device: text("device") }
    }

    /// Facts as the test seam's file gives them for a kind: each one a string or null.
    fn of_seam(v: &Value) -> Result<Facts, String> {
        let one = |k: &str| match &v[k] {
            Value::Null => Ok(None),
            Value::String(s) => Ok(Some(s.clone())),
            other => Err(format!("--test-gpu-facts: {k} is {other}, not a string or null")),
        };
        Ok(Facts { driver: one("driver")?, kernel: one("kernel")?, vendor: one("vendor")?, device: one("device")? })
    }
}

/// The DRM node's name of a device path, `renderD128` or `card0`, if it is one.
fn drm_node(path: &str) -> Option<&str> {
    let name = path.strip_prefix("/dev/dri/")?;
    let digits = name.strip_prefix("renderD").or_else(|| name.strip_prefix("card"))?;
    (!digits.is_empty() && digits.bytes().all(|b| b.is_ascii_digit())).then_some(name)
}

/// The kernel release drome runs on, as `uname -r` gives it.
fn kernel_release() -> Option<String> {
    let mut u: libc::utsname = unsafe { std::mem::zeroed() };
    if unsafe { libc::uname(&mut u) } != 0 {
        return None;
    }
    let release = unsafe { std::ffi::CStr::from_ptr(u.release.as_ptr()) };
    Some(release.to_string_lossy().into_owned()).filter(|r| !r.is_empty())
}

/// What the host drome runs units on offers.
#[derive(Clone, Debug, PartialEq)]
pub struct Inventory {
    /// Processors, as declared or detected.
    pub cpus: u64,
    /// The processors a cpuset names, by slot: slot `s` is `cpu_ids[s % len]`.
    pub cpu_ids: Vec<u32>,
    pub memory_mib: u64,
    pub gpus: Vec<Gpu>,
    /// Scratch space drome may hand out, in MiB: as declared, or the free space of its state
    /// directory at start (FS-563).
    pub disk_mib: u64,
    /// Whether the host lists `kvm`, its /dev/kvm checked at start (1.15, FS-661).
    pub kvm: bool,
    /// The host's /dev/kvm as the start found it, when the host lists `kvm`: what a VM sandbox
    /// unit given KVM is given, its group mapped and held (FS-682).
    pub kvm_device: Option<Device>,
}

impl Default for Inventory {
    fn default() -> Self {
        Inventory { cpus: 0, cpu_ids: vec![], memory_mib: 0, gpus: vec![], disk_mib: 0, kvm: false, kvm_device: None }
    }
}

/// The free space of the filesystem `path` is on, in MiB: what scratch space may take when the
/// owner declares none (FS-563).
fn free_disk(path: &Path) -> Result<u64, String> {
    use std::os::unix::ffi::OsStrExt;
    let c = std::ffi::CString::new(path.as_os_str().as_bytes()).map_err(|e| e.to_string())?;
    let mut s: libc::statvfs = unsafe { std::mem::zeroed() };
    if unsafe { libc::statvfs(c.as_ptr(), &mut s) } != 0 {
        return Err(format!("the free space of {}: {}", path.display(), std::io::Error::last_os_error()));
    }
    Ok((s.f_bavail as u64).saturating_mul(s.f_frsize as u64) >> 20)
}

/// The processors drome may run on: its affinity.
fn affinity() -> Vec<u32> {
    let mut set: libc::cpu_set_t = unsafe { std::mem::zeroed() };
    if unsafe { libc::sched_getaffinity(0, std::mem::size_of::<libc::cpu_set_t>(), &mut set) } != 0 {
        let n = std::thread::available_parallelism().map(|n| n.get()).unwrap_or(1);
        return (0..n as u32).collect();
    }
    (0..libc::CPU_SETSIZE as usize).filter(|i| unsafe { libc::CPU_ISSET(*i, &set) }).map(|i| i as u32).collect()
}

/// The machine's memory, in MiB, from /proc/meminfo's `MemTotal`.
fn mem_total() -> Result<u64, String> {
    host_memory().map(|m| m.total_mib)
}

/// The file the seam `--test-host-memory` names, read in place of /proc/meminfo (7.11): set only
/// by a test build's start.
static HOST_MEMORY_FILE: std::sync::OnceLock<std::path::PathBuf> = std::sync::OnceLock::new();

/// A test build's `--test-host-memory <file>`: the host's memory is read from `file` from now on.
#[cfg(feature = "test-seams")]
pub fn seam_host_memory(file: &Path) {
    let _ = HOST_MEMORY_FILE.set(file.to_path_buf());
}

/// The host's memory, and how much of it is available, in MiB.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct HostMemory {
    pub total_mib: u64,
    pub available_mib: u64,
}

/// The host's memory as it is now (FS-729): `MemTotal` and `MemAvailable` of /proc/meminfo, or, in
/// a test build started with the seam, `memTotalMiB` and `memAvailableMiB` of its file, read each
/// time.
pub fn host_memory() -> Result<HostMemory, String> {
    if let Some(file) = HOST_MEMORY_FILE.get() {
        let text = std::fs::read_to_string(file).map_err(|e| format!("--test-host-memory {}: {e}", file.display()))?;
        let v: Value = serde_json::from_str(&text).map_err(|e| format!("--test-host-memory {}: not JSON: {e}", file.display()))?;
        return match (v["memTotalMiB"].as_u64(), v["memAvailableMiB"].as_u64()) {
            (Some(total_mib), Some(available_mib)) => Ok(HostMemory { total_mib, available_mib }),
            _ => Err(format!("--test-host-memory {}: it gives no memTotalMiB and memAvailableMiB", file.display())),
        };
    }
    let text = std::fs::read_to_string("/proc/meminfo").map_err(|e| format!("/proc/meminfo: {e}"))?;
    meminfo_in(&text)
}

fn meminfo_in(text: &str) -> Result<HostMemory, String> {
    let kib = |name: &str| {
        text.lines()
            .find_map(|l| l.strip_prefix(name))
            .and_then(|v| v.split_whitespace().next())
            .and_then(|v| v.parse::<u64>().ok())
            .ok_or(format!("/proc/meminfo names no {}", name.trim_end_matches(':')))
    };
    Ok(HostMemory { total_mib: kib("MemTotal:")? / 1024, available_mib: kib("MemAvailable:")? / 1024 })
}

/// What placing an attempt reads of the host's memory (FS-729, FS-730), in MiB: what is available;
/// what the running units that were given memory use of what they were given; and what every
/// running unit uses.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct MemoryNow {
    pub available_mib: u64,
    pub given_used_mib: u64,
    pub units_used_mib: u64,
}

/// What a unit uses now, in bytes: its cgroup's `memory.current`. None when it cannot be read.
pub fn unit_memory(unit: &str) -> Option<u64> {
    std::fs::read_to_string(format!("/sys/fs/cgroup/drome/{unit}/memory.current")).ok()?.trim().parse().ok()
}

/// The memory, in MiB, an attempt may start with while `held_mib` is given out (FS-729): the
/// lesser of the host's memory less what was given, and the available memory less what was given
/// and is not used. With no reading of the host, the first alone, as before area 7.11.
pub fn placeable(inv: &Inventory, held_mib: u64, now: Option<&MemoryNow>) -> u64 {
    let of_host = inv.memory_mib.saturating_sub(held_mib);
    match now {
        Some(m) => of_host.min(m.available_mib.saturating_sub(held_mib.saturating_sub(m.given_used_mib))),
        None => of_host,
    }
}

/// A device node of a declared GPU: a host character device, or a reason naming it.
fn device(path: &str) -> Result<Device, String> {
    let meta = std::fs::metadata(path).map_err(|e| format!("the GPU device {path}: {e}"))?;
    if !meta.file_type().is_char_device() {
        return Err(format!("the GPU device {path} is not a character device"));
    }
    let rdev = meta.rdev();
    let d = Device { path: path.into(), major: libc::major(rdev) as u64, minor: libc::minor(rdev) as u64, gid: meta.gid() };
    openable_by_group(&d, meta.mode(), "the GPU device", "render")?;
    Ok(d)
}

/// The host's KVM device, which a VM sandbox unit given KVM opens through its group (FS-682).
pub const KVM: &str = "/dev/kvm";

/// What a refusal of the host's /dev/kvm adds: how drome starts without it.
const NO_KVM: &str = "; remove kvm from --host-resources to start drome without it: VM sandboxes then boot emulated, and a Tool declaring vm.kvm: true is refused no-kvm";

/// The host's /dev/kvm, when the host lists `kvm`: checked as a GPU's devices are (FS-682), a
/// character device whose group is not root's and can read and write it; drome's own user need
/// not be in that group, since only the units given it open it. A refusal names what failed.
fn kvm_device(path: &str) -> Result<Device, String> {
    let meta = std::fs::metadata(path).map_err(|e| format!("--host-resources: kvm is true, but {path}: {e}{NO_KVM}"))?;
    if !meta.file_type().is_char_device() {
        return Err(format!("--host-resources: kvm is true, but {path} is not a character device{NO_KVM}"));
    }
    let rdev = meta.rdev();
    let d = Device { path: path.into(), major: libc::major(rdev) as u64, minor: libc::minor(rdev) as u64, gid: meta.gid() };
    openable_by_group(&d, meta.mode(), "--host-resources: kvm is true, but the device", "kvm").map_err(|e| format!("{e}{NO_KVM}"))?;
    Ok(d)
}

/// A unit opens a device it is given (a GPU's, or /dev/kvm) through the device's group, which its
/// user namespace maps: a group of root's would map a host root id into it, and a mode without
/// group read and write would not let it open the device anyway. Either refuses the start, naming
/// the device as `what`, and a group such as `example` it could have.
fn openable_by_group(d: &Device, mode: u32, what: &str, example: &str) -> Result<(), String> {
    if d.gid == 0 {
        return Err(format!("{what} {}: its group is root's (gid 0); give it a group of its own, such as {example}", d.path));
    }
    if mode & 0o060 != 0o060 {
        return Err(format!(
            "{what} {}: its group (gid {}) cannot both read and write it (mode {:04o})",
            d.path,
            d.gid,
            mode & 0o7777
        ));
    }
    Ok(())
}

impl Inventory {
    /// What `drome serve` is started with: the file `--host-resources` names, if any, and the
    /// GPUs `--gpus` counts. What the file leaves out is detected; a file that does not parse, a
    /// device that is not a character device, or GPUs given both ways, is refused, naming it.
    pub fn load(file: Option<&Path>, counted: u64, state: &Path) -> Result<Inventory, String> {
        Inventory::load_with(file, counted, state, None)
    }

    /// As `load`, each GPU's facts read from the host at start, or, for a kind the test seam's
    /// file names, `--test-gpu-facts`, taken from it (7.6, FS-585).
    pub fn load_with(file: Option<&Path>, counted: u64, state: &Path, test_facts: Option<&Path>) -> Result<Inventory, String> {
        let doc: Value = match file {
            Some(p) => {
                let text = std::fs::read_to_string(p).map_err(|e| format!("--host-resources {}: {e}", p.display()))?;
                let v: Value = serde_json::from_str(&text).map_err(|e| format!("--host-resources {}: not JSON: {e}", p.display()))?;
                if !v.is_object() {
                    return Err(format!("--host-resources {}: not a JSON object", p.display()));
                }
                v
            }
            None => json!({}),
        };
        let mut inv = Inventory::from_doc(&doc, counted, &affinity(), mem_total, device)?;
        // A host that lists kvm has a /dev/kvm its units can open through its group, or drome
        // does not start (1.15, FS-682).
        if inv.kvm {
            inv.kvm_device = Some(kvm_device(KVM)?);
        }
        if doc["diskMiB"].is_null() {
            inv.disk_mib = free_disk(state)?;
        }
        let seam = match test_facts {
            Some(p) => {
                let text = std::fs::read_to_string(p).map_err(|e| format!("--test-gpu-facts {}: {e}", p.display()))?;
                let v: Value = serde_json::from_str(&text).map_err(|e| format!("--test-gpu-facts {}: not JSON: {e}", p.display()))?;
                v.as_object().ok_or_else(|| format!("--test-gpu-facts {}: not a JSON object", p.display()))?.clone()
            }
            None => Default::default(),
        };
        let kernel = kernel_release();
        for g in &mut inv.gpus {
            g.facts = match seam.get(&g.kind) {
                Some(v) => Facts::of_seam(v)?,
                None => Facts::read(&g.devices, Path::new("/sys"), kernel.clone()),
            };
        }
        Ok(inv)
    }

    fn from_doc(
        doc: &Value,
        counted: u64,
        affinity: &[u32],
        mem_total: impl Fn() -> Result<u64, String>,
        device: impl Fn(&str) -> Result<Device, String>,
    ) -> Result<Inventory, String> {
        let known = ["cpus", "memoryMiB", "gpus", "diskMiB", "kvm"];
        if let Some(k) = doc.as_object().into_iter().flat_map(|m| m.keys()).find(|k| !known.contains(&k.as_str())) {
            return Err(format!("--host-resources: {k} is not one of cpus, memoryMiB, diskMiB, gpus and kvm"));
        }
        let kvm = match &doc["kvm"] {
            Value::Null => false,
            Value::Bool(b) => *b,
            v => return Err(format!("--host-resources: kvm is {v}, not true or false")),
        };
        // Declared, or, by `load`, the free space of the state directory (FS-563).
        let disk_mib = match &doc["diskMiB"] {
            Value::Null => 0,
            v => v.as_u64().filter(|n| *n >= 1).ok_or_else(|| format!("--host-resources: diskMiB is {v}, not a count of MiB"))?,
        };
        let cpus = match &doc["cpus"] {
            Value::Null => affinity.len() as u64,
            v => v.as_u64().filter(|n| *n >= 1).ok_or_else(|| format!("--host-resources: cpus is {v}, not a count of processors"))?,
        };
        let mut cpu_ids: Vec<u32> = affinity.iter().copied().take(cpus as usize).collect();
        if cpu_ids.is_empty() {
            cpu_ids.push(0);
        }
        let memory_mib = match &doc["memoryMiB"] {
            Value::Null => mem_total()?,
            v => v.as_u64().filter(|n| *n >= 1).ok_or_else(|| format!("--host-resources: memoryMiB is {v}, not a count of MiB"))?,
        };
        let mut gpus = Vec::new();
        let declared = match &doc["gpus"] {
            Value::Null => vec![],
            Value::Array(a) => a.clone(),
            v => return Err(format!("--host-resources: gpus is {v}, not a list")),
        };
        if !declared.is_empty() && counted > 0 {
            return Err(format!(
                "GPUs are given both by --gpus {counted} and in --host-resources ({} declared): give them one way",
                declared.len()
            ));
        }
        for (i, g) in declared.iter().enumerate() {
            let kind = g["kind"].as_str().filter(|k| !k.is_empty()).ok_or_else(|| format!("--host-resources: gpus/{i} names no kind"))?;
            let paths = g["devices"].as_array().ok_or_else(|| format!("--host-resources: gpus/{i} ({kind}) names no devices"))?;
            let devices = paths
                .iter()
                .map(|p| p.as_str().ok_or_else(|| format!("--host-resources: gpus/{i} names a device that is not a path: {p}")).and_then(&device))
                .collect::<Result<Vec<_>, _>>()?;
            // Each an absolute path to a folder on this host, or drome does not start (FS-603).
            let libraries = match &g["libraries"] {
                Value::Null => vec![],
                Value::Array(a) => a
                    .iter()
                    .map(|p| {
                        p.as_str()
                            .filter(|p| p.starts_with('/') && Path::new(p).is_dir())
                            .map(String::from)
                            .ok_or_else(|| format!("--host-resources: gpus/{i} ({kind}) names a library that is not a folder: {}", p.as_str().map(String::from).unwrap_or_else(|| p.to_string())))
                    })
                    .collect::<Result<Vec<_>, _>>()?,
                v => return Err(format!("--host-resources: gpus/{i} ({kind}) libraries is {v}, not a list of folders")),
            };
            let backend = match &g["backend"] {
                Value::Null => None,
                Value::String(b) if !b.is_empty() => Some(b.clone()),
                v => return Err(format!("--host-resources: gpus/{i} ({kind}) backend is {v}, not a name")),
            };
            gpus.push(Gpu { libraries, backend, ..Gpu::new(i as u64, kind, devices) });
        }
        for i in 0..counted {
            gpus.push(Gpu::new(i, COUNTED_KIND, vec![]));
        }
        Ok(Inventory { cpus, cpu_ids, memory_mib, gpus, disk_mib, kvm, kvm_device: None })
    }

    /// The GPU of index `i`.
    pub fn gpu(&self, i: u64) -> Option<&Gpu> {
        self.gpus.iter().find(|g| g.index == i)
    }

    /// The host's kinds of GPU, in order, once each.
    pub fn kinds(&self) -> Vec<String> {
        let mut out: Vec<String> = Vec::new();
        for g in &self.gpus {
            if !out.contains(&g.kind) {
                out.push(g.kind.clone());
            }
        }
        out
    }

    /// The host as `GET /v0/hosts` gives it, with what `held` leaves free.
    pub fn to_json(&self, name: &str, held: &[Given]) -> Value {
        self.to_json_now(name, held, None)
    }

    /// `to_json`, with the host's memory as it is now (FS-730): `free.memoryMiB` is what an
    /// attempt could start with, and `memoryOutsideMiB` what is in use outside drome's units, the
    /// host's memory less what is available less what its running units use.
    pub fn to_json_now(&self, name: &str, held: &[Given], now: Option<&MemoryNow>) -> Value {
        let mut host = json!({
            "name": name,
            "cpus": self.cpus,
            "memoryMiB": self.memory_mib,
            "diskMiB": self.disk_mib,
            "gpus": self.gpus.iter().map(|g| json!({"index": g.index, "kind": g.kind, "facts": g.facts.to_json(), "libraries": g.libraries, "backend": g.backend})).collect::<Vec<_>>(),
            "free": free_now(self, held, now),
            "resources": {"kvm": self.kvm},
        });
        if let Some(m) = now {
            host["memoryOutsideMiB"] = json!(self.memory_mib.saturating_sub(m.available_mib).saturating_sub(m.units_used_mib));
        }
        host
    }
}

/// A number as JSON: whole numbers without a fraction.
fn num(x: f64) -> Value {
    if x.fract() == 0.0 && x.abs() < 1e15 { json!(x as i64) } else { json!(x) }
}

/// One GPU given to a unit.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct GivenGpu {
    pub index: u64,
    pub kind: String,
    pub devices: Vec<String>,
}

/// What a unit that declares resources is given, as its `attempt-started` record, its claim and
/// its `/run/drome/resources.json` hold it.
#[derive(Clone, Debug, Default, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Given {
    pub cpus: Option<f64>,
    /// The cpuset's slots, for whole processors: what `nproc` in the unit counts.
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub cpuset: Vec<u64>,
    #[serde(rename = "memoryMiB")]
    pub memory_mib: Option<u64>,
    /// Scratch space at `/work`, for a program node's unit or a Check's (FS-563).
    #[serde(rename = "diskMiB", default, skip_serializing_if = "Option::is_none")]
    pub disk_mib: Option<u64>,
    #[serde(default)]
    pub gpus: Vec<GivenGpu>,
    pub max_run_seconds: Option<u64>,
}

impl Given {
    pub fn to_json(&self) -> Value {
        serde_json::to_value(self).unwrap_or(Value::Null)
    }

    /// What `/run/drome/resources.json` holds.
    pub fn file(&self) -> Value {
        let mut file = json!({
            "cpus": self.cpus.map(num),
            "memoryMiB": self.memory_mib,
            "gpus": self.gpus,
            "maxRunSeconds": self.max_run_seconds,
        });
        if let Some(d) = self.disk_mib {
            file["diskMiB"] = json!(d);
        }
        file
    }

    /// `DROME_GPUS`: the indices, comma separated.
    pub fn gpu_indices(&self) -> String {
        self.gpus.iter().map(|g| g.index.to_string()).collect::<Vec<_>>().join(",")
    }

    /// The processors of its cpuset on `inv`, as `cpu.cpus` names them.
    pub fn cpu_list(&self, inv: &Inventory) -> Option<String> {
        if self.cpuset.is_empty() || inv.cpu_ids.is_empty() {
            return None;
        }
        let ids: BTreeSet<u32> = self.cpuset.iter().map(|s| inv.cpu_ids[*s as usize % inv.cpu_ids.len()]).collect();
        Some(ids.iter().map(u32::to_string).collect::<Vec<_>>().join(","))
    }
}

/// What a node declares under `resources` that the ledger counts, or None when it declares
/// nothing to hold: a wait alone holds nothing, and a run-time limit alone holds nothing either,
/// but is still given, so that it is kept.
pub fn declares(resources: &Value) -> bool {
    resources.as_object().is_some_and(|m| m.keys().any(|k| k != "maxWaitSeconds"))
}

/// Whether a declaration asks for anything the ledger holds, and so may wait for it (FS-338): a
/// run-time limit alone is waited for by nothing, so a Check declaring only `maxRunSeconds` needs
/// no wait (7.12, FS-737).
pub fn waits_for(resources: &Value) -> bool {
    resources.as_object().is_some_and(|m| m.keys().any(|k| k != "maxWaitSeconds" && k != "maxRunSeconds"))
}

/// What is wanted, as a `waiting` record and a question name it: what the node declares, without
/// its wait.
pub fn wanted(resources: &Value) -> Value {
    let mut w = resources.clone();
    if let Some(m) = w.as_object_mut() {
        m.remove("maxWaitSeconds");
    }
    w
}

/// The GPUs, processors' slots, processors and memory `held` holds.
struct Held {
    gpus: BTreeSet<u64>,
    slots: BTreeSet<u64>,
    cpus: f64,
    memory: u64,
    disk: u64,
}

fn held(list: &[Given]) -> Held {
    let mut h = Held { gpus: BTreeSet::new(), slots: BTreeSet::new(), cpus: 0.0, memory: 0, disk: 0 };
    for g in list {
        h.gpus.extend(g.gpus.iter().map(|x| x.index));
        h.slots.extend(g.cpuset.iter().copied());
        h.cpus += g.cpus.unwrap_or(0.0);
        h.memory += g.memory_mib.unwrap_or(0);
        h.disk += g.disk_mib.unwrap_or(0);
    }
    h
}

/// What `held` leaves free on `inv`, as a `waiting` record and `GET /v0/hosts` give it.
pub fn free(inv: &Inventory, list: &[Given]) -> Value {
    free_now(inv, list, None)
}

/// `free`, its memory what an attempt could start with on the host as it is `now` (FS-729).
pub fn free_now(inv: &Inventory, list: &[Given], now: Option<&MemoryNow>) -> Value {
    let h = held(list);
    json!({
        "cpus": num((inv.cpus as f64 - h.cpus).max(0.0)),
        "memoryMiB": placeable(inv, h.memory, now),
        "diskMiB": inv.disk_mib.saturating_sub(h.disk),
        "gpus": inv.gpus.iter().map(|g| g.index).filter(|i| !h.gpus.contains(i)).collect::<Vec<_>>(),
    })
}

/// What a unit declaring `resources` is given on `inv`, while `list` is held: the GPUs of its kind
/// and the processors' slots free now, first, and busy ones for what is not, which it then waits
/// for. Admission has made sure the host has enough of each.
pub fn plan(inv: &Inventory, list: &[Given], resources: &Value) -> Given {
    let h = held(list);
    let pick = |all: Vec<u64>, busy: &BTreeSet<u64>, n: usize| -> Vec<u64> {
        let (free, taken): (Vec<u64>, Vec<u64>) = all.into_iter().partition(|i| !busy.contains(i));
        free.into_iter().chain(taken).take(n).collect()
    };
    let kind = resources["gpuKind"].as_str();
    let n = resources["gpus"].as_u64().unwrap_or(0) as usize;
    let of_kind: Vec<u64> = inv.gpus.iter().filter(|g| kind.is_none_or(|k| g.kind == k)).map(|g| g.index).collect();
    let gpus = pick(of_kind, &h.gpus, n)
        .into_iter()
        .filter_map(|i| inv.gpu(i))
        .map(|g| GivenGpu { index: g.index, kind: g.kind.clone(), devices: g.devices.iter().map(|d| d.path.clone()).collect() })
        .collect();
    let cpus = resources["cpus"].as_f64();
    let cpuset = match cpus {
        Some(c) if c >= 1.0 && c.fract() == 0.0 => pick((0..inv.cpus).collect(), &h.slots, c as usize),
        _ => vec![],
    };
    Given {
        cpus,
        cpuset,
        memory_mib: resources["memoryMiB"].as_u64(),
        disk_mib: resources["diskMiB"].as_u64(),
        gpus,
        max_run_seconds: resources["maxRunSeconds"].as_u64(),
    }
}

/// Whether `given` is all free on `inv` while `list` is held (FS-337).
pub fn fits(inv: &Inventory, list: &[Given], given: &Given) -> bool {
    fits_now(inv, list, given, None)
}

/// `fits`, and the memory `given` holds is no more than an attempt may start with on the host as
/// it is `now` (FS-729).
pub fn fits_now(inv: &Inventory, list: &[Given], given: &Given, now: Option<&MemoryNow>) -> bool {
    let h = held(list);
    given.memory_mib.is_none_or(|m| m <= placeable(inv, h.memory, now))
        && given.gpus.iter().all(|g| !h.gpus.contains(&g.index))
        && given.cpuset.iter().all(|s| !h.slots.contains(s))
        && h.cpus + given.cpus.unwrap_or(0.0) <= inv.cpus as f64 + 1e-9
        && h.memory + given.memory_mib.unwrap_or(0) <= inv.memory_mib
        && h.disk + given.disk_mib.unwrap_or(0) <= inv.disk_mib
}

/// What admission refuses of what `who` declares under `resources`, at `path`, against `policy`
/// and the host (FS-336, FS-338): each value above the policy's `maxResources`,
/// `resources-over-policy`; a count beyond the host's, or a kind of GPU it has not,
/// `no-host-offers`; resources with no wait from it or its policy, `no-resource-wait`.
pub fn admission_reasons(path: &str, who: &str, resources: &Value, policy: &Value, inv: &Inventory) -> Vec<String> {
    let mut out = Vec::new();
    if resources.is_null() {
        return out;
    }
    let limits = &policy["maxResources"];
    for field in ["cpus", "memoryMiB", "diskMiB", "gpus", "maxRunSeconds"] {
        if let (Some(v), Some(limit)) = (resources[field].as_f64(), limits[field].as_f64())
            && v > limit
        {
            out.push(format!(
                "{path}/{field}: resources-over-policy: {who} declares {field} {}, above its policy's limit of {}",
                resources[field], limits[field]
            ));
        }
    }
    let offers = |what: String| format!("{what}; the host offers {} processors, {} MiB of memory and the GPUs {}", inv.cpus, inv.memory_mib, gpu_list(inv));
    if let Some(c) = resources["cpus"].as_f64().filter(|c| *c > inv.cpus as f64) {
        out.push(offers(format!("{path}/cpus: no-host-offers: {who} declares cpus {}, and no host drome runs units on has that many", num(c))));
    }
    if let Some(m) = resources["memoryMiB"].as_u64().filter(|m| *m > inv.memory_mib) {
        out.push(offers(format!("{path}/memoryMiB: no-host-offers: {who} declares memoryMiB {m}, and no host drome runs units on has that much")));
    }
    if let Some(m) = resources["diskMiB"].as_u64().filter(|m| *m > inv.disk_mib) {
        out.push(format!(
            "{path}/diskMiB: no-host-offers: {who} declares diskMiB {m}, and no host drome runs units on has that much; the host offers {} MiB of scratch space",
            inv.disk_mib
        ));
    }
    let n = resources["gpus"].as_u64().unwrap_or(0);
    match resources["gpuKind"].as_str() {
        Some(kind) if !inv.gpus.iter().any(|g| g.kind == kind) => out.push(offers(format!(
            "{path}/gpuKind: no-host-offers: {who} declares GPUs of the kind {kind}, which no host drome runs units on offers"
        ))),
        Some(kind) if n > inv.gpus.iter().filter(|g| g.kind == kind).count() as u64 => out.push(offers(format!(
            "{path}/gpus: no-host-offers: {who} declares gpus {n} of the kind {kind}, and no host drome runs units on has that many"
        ))),
        None if n > inv.gpus.len() as u64 => out.push(offers(format!(
            "{path}/gpus: no-host-offers: {who} declares gpus {n}, and no host drome runs units on has that many"
        ))),
        _ => {}
    }
    if waits_for(resources) && resources["maxWaitSeconds"].is_null() && policy["resourceWaitSeconds"].is_null() {
        out.push(format!(
            "{path}/maxWaitSeconds: no-resource-wait: {who} declares resources and no wait for them, and its policy declares no resourceWaitSeconds"
        ));
    }
    out
}

fn gpu_list(inv: &Inventory) -> String {
    if inv.gpus.is_empty() {
        return "none".into();
    }
    inv.gpus.iter().map(|g| format!("{} ({})", g.index, g.kind)).collect::<Vec<_>>().join(", ")
}

/// How long a unit declaring `resources` waits for them before its node blocks: its own wait, else
/// its policy's (FS-338).
pub fn wait_of(resources: &Value, policy: &Value) -> Option<u64> {
    resources["maxWaitSeconds"].as_u64().or_else(|| policy["resourceWaitSeconds"].as_u64())
}

/// Gives a unit's OCI spec what `given` says, on `inv` (FS-335): a CPU quota and the cpuset,
/// `memory.max` with no swap, each GPU's device nodes allowed and mounted at their paths, their
/// groups held by its process, and `DROME_GPUS`.
pub fn apply(spec: &mut Value, inv: &Inventory, given: &Given) {
    let resources = &mut spec["linux"]["resources"];
    if let Some(c) = given.cpus {
        let mut cpu = resources["cpu"].as_object().cloned().unwrap_or_default();
        cpu.insert("quota".into(), json!((c * PERIOD as f64).round() as i64));
        cpu.insert("period".into(), json!(PERIOD));
        if let Some(list) = given.cpu_list(inv) {
            cpu.insert("cpus".into(), json!(list));
        }
        resources["cpu"] = Value::Object(cpu);
    }
    if let Some(m) = given.memory_mib {
        let bytes = m << 20;
        // OCI's swap is memory and swap together: as much as memory is no swap at all.
        resources["memory"] = json!({"limit": bytes, "swap": bytes});
    }
    // Its own cgroup, read-only, through its cgroup namespace: where it reads the limits it was
    // given, and nothing of any other unit's.
    spec["mounts"].as_array_mut().expect("a unit's spec has mounts").push(json!({
        "destination": "/sys/fs/cgroup", "type": "cgroup", "source": "cgroup",
        "options": ["nosuid", "noexec", "nodev", "relatime", "ro"],
    }));
    let devices: Vec<&Device> = given.gpus.iter().filter_map(|g| inv.gpu(g.index)).flat_map(|g| g.devices.iter()).collect();
    if !devices.is_empty() {
        let rules = spec["linux"]["resources"]["devices"].as_array_mut().expect("a unit's spec has device rules");
        for d in &devices {
            rules.push(json!({"allow": true, "type": "c", "major": d.major, "minor": d.minor, "access": "rwm"}));
        }
        let mounts = spec["mounts"].as_array_mut().expect("a unit's spec has mounts");
        for d in &devices {
            mounts.push(json!({"destination": d.path, "type": "bind", "source": d.path, "options": ["bind", "nosuid", "rw"]}));
        }
        hold_groups(spec, &devices);
    }
    // Each library folder of the GPUs given, once, read-only at its own path (FS-602).
    let mut libraries: Vec<&String> = Vec::new();
    for l in given.gpus.iter().filter_map(|g| inv.gpu(g.index)).flat_map(|g| g.libraries.iter()) {
        if !libraries.contains(&l) {
            libraries.push(l);
        }
    }
    if !libraries.is_empty() {
        let mounts = spec["mounts"].as_array_mut().expect("a unit's spec has mounts");
        for l in libraries {
            mounts.push(json!({"destination": l, "type": "bind", "source": l, "options": ["rbind", "nosuid", "nodev", "ro"]}));
        }
    }
    if !given.gpus.is_empty() {
        let env = spec["process"]["env"].as_array_mut().expect("a unit's process has an environment");
        env.retain(|e| !e.as_str().is_some_and(|e| e.starts_with("DROME_GPUS=")));
        env.push(json!(format!("DROME_GPUS={}", given.gpu_indices())));
    }
}

/// Lets the unit's process open its devices through their groups (BS-531; ARCHITECTURE.md, "A
/// unit can open its GPU"). In a user namespace, each distinct host group, in the order the
/// devices are listed, is mapped alone at a unit gid from 65536, past the unit's own range, and
/// the process holds those gids; its user, its own groups and its uid mappings are unchanged.
/// Without one (a test profile's `partial`), the process holds the host groups themselves.
fn hold_groups(spec: &mut Value, devices: &[&Device]) {
    let mut groups: Vec<u32> = Vec::new();
    for d in devices {
        if !groups.contains(&d.gid) {
            groups.push(d.gid);
        }
    }
    // get_mut, not indexing: a spec without a user namespace must not gain a null gidMappings.
    let held: Vec<u64> = match spec["linux"].get_mut("gidMappings").and_then(Value::as_array_mut) {
        Some(map) => groups
            .iter()
            .enumerate()
            .map(|(i, g)| {
                let unit_gid = crate::units::ID_RANGE + i as u64;
                map.push(json!({"containerID": unit_gid, "hostID": g, "size": 1}));
                unit_gid
            })
            .collect(),
        None => groups.iter().map(|g| *g as u64).collect(),
    };
    let user = &mut spec["process"]["user"];
    let mut additional: Vec<Value> = user["additionalGids"].as_array().cloned().unwrap_or_default();
    additional.extend(held.into_iter().map(Value::from));
    user["additionalGids"] = Value::Array(additional);
}

/// Writes what `given` says into the unit's directory, which it reads at
/// `/run/drome/resources.json`.
pub fn write_given(dir: &Path, given: &Given) -> Result<(), String> {
    use std::os::unix::fs::PermissionsExt;
    let path = dir.join(GIVEN_FILE);
    let bytes = serde_json::to_vec(&given.file()).map_err(|e| e.to_string())?;
    std::fs::write(&path, bytes).map_err(|e| format!("{}: {e}", path.display()))?;
    std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o444)).map_err(|e| format!("{}: {e}", path.display()))
}

/// How many times the kernel killed a process of `unit` for its memory limit: its cgroup's
/// `oom_kill`, read before the unit is removed (FS-340). None when it cannot be read.
pub fn oom_kills(unit: &str) -> Option<u64> {
    memory_events(unit).map(|(_, kills)| kills)
}

/// Units the seam `host-oom-kill` killed a process of: their `memory.events` read as `oom 0`,
/// `oom_kill 1` (7.11). Empty but in a test build.
static SEAM_HOST_OOM: std::sync::Mutex<BTreeSet<String>> = std::sync::Mutex::new(BTreeSet::new());

/// A test build's seam `host-oom-kill`: `unit`'s `memory.events` read as a kill by the kernel in a
/// host-wide out-of-memory.
#[cfg(feature = "test-seams")]
pub fn seam_host_oom(unit: &str) {
    SEAM_HOST_OOM.lock().unwrap().insert(unit.to_string());
}

/// `oom` and `oom_kill` of `unit`'s cgroup's `memory.events`, read before the unit is removed:
/// how often it reached its own limit, and how many of its processes the kernel killed (FS-340,
/// FS-732). None when they cannot be read.
pub fn memory_events(unit: &str) -> Option<(u64, u64)> {
    if SEAM_HOST_OOM.lock().unwrap().remove(unit) {
        return Some((0, 1));
    }
    let text = std::fs::read_to_string(format!("/sys/fs/cgroup/drome/{unit}/memory.events")).ok()?;
    Some((memory_event_in(&text, "oom ")?, oom_kills_in(&text)?))
}

fn memory_event_in(events: &str, name: &str) -> Option<u64> {
    events.lines().find_map(|l| l.strip_prefix(name)).and_then(|v| v.trim().parse().ok())
}

fn oom_kills_in(events: &str) -> Option<u64> {
    events.lines().find_map(|l| l.strip_prefix("oom_kill ")).and_then(|v| v.trim().parse().ok())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 7.11, FS-729 and FS-730: an attempt may start with the lesser of the host's memory less
    /// what was given, and the available memory less what was given and is not used.
    #[test]
    fn an_attempt_starts_only_with_memory_the_host_has_available() {
        let host = Inventory { cpus: 4, cpu_ids: vec![0, 1, 2, 3], memory_mib: 16384, ..Inventory::default() };
        let wants = |mib: u64| Given { memory_mib: Some(mib), ..Given::default() };
        let now = |available_mib, given_used_mib, units_used_mib| MemoryNow { available_mib, given_used_mib, units_used_mib };
        // BS-708 and BS-711: 2 GiB available of 16, nothing running.
        let short = now(2048, 0, 0);
        assert_eq!(placeable(&host, 0, Some(&short)), 2048);
        assert!(!fits_now(&host, &[], &wants(4096), Some(&short)));
        assert!(fits_now(&host, &[], &wants(2048), Some(&short)));
        assert!(fits_now(&host, &[], &wants(4096), Some(&now(8192, 0, 0))));
        assert_eq!(free_now(&host, &[], Some(&short))["memoryMiB"], 2048);
        let shown = host.to_json_now("h1", &[], Some(&short));
        assert_eq!((&shown["memoryMiB"], &shown["memoryOutsideMiB"], &shown["free"]["memoryMiB"]), (&json!(16384), &json!(14336), &json!(2048)));
        // BS-709: 6 GiB available, 4 given to a running unit that uses 16 MiB of them.
        let held = [wants(4096)];
        let one = now(6144, 16, 20);
        assert_eq!(placeable(&host, 4096, Some(&one)), 6144 - (4096 - 16));
        assert!(!fits_now(&host, &held, &wants(4096), Some(&one)));
        // What a unit has used is in what is no longer available: it is not counted twice.
        assert_eq!(placeable(&host, 4096, Some(&now(6144, 4096, 4096))), 6144);
        // Never above what the host's memory leaves, and with no reading, that alone, as before.
        assert_eq!(placeable(&host, 4096, Some(&now(60000, 0, 0))), 12288);
        assert_eq!(placeable(&host, 4096, None), 12288);
        assert_eq!(placeable(&host, 20000, Some(&short)), 0);
        assert!(fits(&host, &held, &wants(12288)) && !fits(&host, &held, &wants(12289)));
        // An attempt that declares no memory waits for none; without a reading the host shows none
        // in use outside.
        assert!(fits_now(&host, &[], &Given { cpus: Some(1.0), ..Given::default() }, Some(&now(0, 0, 0))));
        assert!(host.to_json("h1", &[]).get("memoryOutsideMiB").is_none());
        assert_eq!(host.to_json_now("h1", &[], Some(&now(15000, 0, 4000)))["memoryOutsideMiB"], 0);
    }

    #[test]
    fn the_hosts_memory_and_a_units_kills_are_read() {
        let text = "MemTotal:       16384000 kB
MemFree:          100000 kB
MemAvailable:    2097152 kB
";
        assert_eq!(meminfo_in(text), Ok(HostMemory { total_mib: 16000, available_mib: 2048 }));
        assert!(meminfo_in("MemTotal: 1 kB
").unwrap_err().contains("MemAvailable"));
        let events = "low 0
high 0
max 3
oom 0
oom_kill 1
oom_group_kill 0
";
        assert_eq!((memory_event_in(events, "oom "), oom_kills_in(events)), (Some(0), Some(1)));
        assert_eq!(memory_events("no-such-unit"), None);
    }

    fn no_device(p: &str) -> Result<Device, String> {
        Err(format!("the GPU device {p}: no such device"))
    }

    fn null(p: &str) -> Result<Device, String> {
        Ok(Device { path: p.into(), major: 1, minor: 3, gid: 44 })
    }

    fn inv(cpus: u64, memory: u64, gpus: &[&str]) -> Inventory {
        Inventory {
            cpus,
            cpu_ids: (0..cpus as u32).collect(),
            memory_mib: memory,
            gpus: gpus.iter().enumerate().map(|(i, k)| Gpu { index: i as u64, kind: (*k).into(), devices: vec![], libraries: vec![], backend: None, facts: Default::default() }).collect(),
            disk_mib: 1000,
            kvm: false,
            kvm_device: None,
        }
    }

    #[test]
    fn what_the_file_leaves_out_is_detected_and_gpus_never_are() {
        let got = Inventory::from_doc(&json!({}), 0, &[0, 1, 2, 3, 4, 5], || Ok(7900), null).unwrap();
        assert_eq!((got.cpus, got.memory_mib, got.gpus.len()), (6, 7900, 0));
        let doc = json!({"memoryMiB": 32768, "gpus": [{"kind": "arc", "devices": ["/dev/dri/renderD128"]}]});
        let got = Inventory::from_doc(&doc, 0, &[0, 1, 2, 3], || Ok(7900), null).unwrap();
        assert_eq!(got.memory_mib, 32768);
        assert_eq!(got.gpus, vec![Gpu { index: 0, kind: "arc".into(), devices: vec![Device { path: "/dev/dri/renderD128".into(), major: 1, minor: 3, gid: 44 }], libraries: vec![], backend: None, facts: Default::default() }]);
        // Fewer processors declared than drome may run on: the cpuset takes the first.
        let got = Inventory::from_doc(&json!({"cpus": 2}), 0, &[4, 5, 6], || Ok(1), null).unwrap();
        assert_eq!((got.cpus, got.cpu_ids), (2, vec![4, 5]));
    }

    /// FS-682: the host's /dev/kvm is checked as a GPU's devices are; a refusal names what failed
    /// and how drome starts without kvm.
    #[test]
    fn kvm_is_checked_as_a_gpus_devices_are() {
        // /dev/null: a character device, but root's group.
        let e = kvm_device("/dev/null").unwrap_err();
        assert!(e.contains("/dev/null: its group is root's (gid 0)") && e.contains("such as kvm"), "{e}");
        assert!(e.contains("remove kvm from --host-resources") && e.contains("vm.kvm: true is refused no-kvm"), "{e}");
        let e = kvm_device("/nonexistent/kvm").unwrap_err();
        assert!(e.starts_with("--host-resources: kvm is true, but /nonexistent/kvm: ") && e.contains("remove kvm"), "{e}");
        let e = kvm_device("/proc/self/status").unwrap_err();
        assert!(e.contains("is not a character device") && e.contains("remove kvm"), "{e}");
        let d = Device { path: "/dev/kvm".into(), major: 10, minor: 232, gid: 993 };
        assert!(openable_by_group(&d, 0o20660, "the device", "kvm").is_ok());
        assert!(openable_by_group(&d, 0o20640, "the device", "kvm").unwrap_err().contains("cannot both read and write"));
    }

    #[test]
    fn a_bad_declaration_refuses_the_start_naming_it() {
        let e = Inventory::from_doc(&json!({"gpus": [{"kind": "arc", "devices": ["/dev/nope"]}]}), 0, &[0], || Ok(1), no_device).unwrap_err();
        assert!(e.contains("/dev/nope"), "{e}");
        let e = Inventory::from_doc(&json!({"gpus": [{"kind": "arc", "devices": ["/dev/x"]}]}), 1, &[0], || Ok(1), null).unwrap_err();
        assert!(e.contains("--gpus") && e.contains("--host-resources"), "{e}");
        let e = Inventory::from_doc(&json!({"disks": 1}), 0, &[0], || Ok(1), null).unwrap_err();
        assert!(e.contains("disks"), "{e}");
        // --gpus beside a file that declares none adds its GPUs to it (4.1).
        let got = Inventory::from_doc(&json!({"memoryMiB": 64}), 2, &[0], || Ok(1), null).unwrap();
        assert_eq!(got.gpus.iter().map(|g| (g.index, g.kind.as_str())).collect::<Vec<_>>(), vec![(0, "gpu"), (1, "gpu")]);
    }

    #[test]
    fn a_plan_takes_what_is_free_first_and_waits_for_the_rest() {
        let host = inv(4, 32768, &["a", "a", "b"]);
        let first = plan(&host, &[], &json!({"cpus": 2, "memoryMiB": 1024, "gpus": 1, "gpuKind": "a"}));
        assert_eq!((first.cpuset.clone(), first.gpus[0].index), (vec![0, 1], 0));
        let second = plan(&host, std::slice::from_ref(&first), &json!({"cpus": 2, "gpus": 1, "gpuKind": "a"}));
        assert_eq!((second.cpuset.clone(), second.gpus[0].index), (vec![2, 3], 1));
        assert!(fits(&host, std::slice::from_ref(&first), &second));
        // Every GPU of the kind held: it is given a busy one, and waits for it.
        let third = plan(&host, &[first.clone(), second.clone()], &json!({"gpus": 1, "gpuKind": "a"}));
        assert!(!fits(&host, &[first.clone(), second.clone()], &third));
        assert!(fits(&host, std::slice::from_ref(&second), &third));
        // Memory and fractional processors are counted.
        let big = plan(&host, &[], &json!({"memoryMiB": 32000, "cpus": 0.5}));
        assert!(big.cpuset.is_empty());
        assert!(!fits(&host, std::slice::from_ref(&first), &big));
        assert!(fits(&host, &[], &big));
        assert_eq!(free(&host, &[first, second]), json!({"cpus": 0, "memoryMiB": 31744, "diskMiB": 1000, "gpus": [2]}));
    }

    /// Scratch space is counted as memory is: a second unit waits for it, and a declaration past
    /// the host's is refused at admission (FS-563).
    #[test]
    fn scratch_space_is_counted_and_waited_for() {
        let host = inv(4, 4096, &[]);
        let first = plan(&host, &[], &json!({"diskMiB": 600}));
        assert_eq!(first.disk_mib, Some(600));
        assert_eq!(first.file()["diskMiB"], 600);
        let second = plan(&host, std::slice::from_ref(&first), &json!({"diskMiB": 600}));
        assert!(!fits(&host, std::slice::from_ref(&first), &second));
        assert!(fits(&host, &[], &second));
        assert_eq!(free(&host, std::slice::from_ref(&first))["diskMiB"], 400);
        let policy = json!({"resourceWaitSeconds": 600});
        let r = admission_reasons("/spec/nodes/0/resources", "t3", &json!({"diskMiB": 2000}), &policy, &host);
        assert!(r.iter().any(|r| r.contains("diskMiB") && r.contains("no-host-offers") && r.contains("2000")), "{r:?}");
        assert!(admission_reasons("/spec/nodes/0/resources", "t1", &json!({"diskMiB": 600}), &policy, &host).is_empty());
        // Declared, or left to the state directory's free space.
        assert_eq!(Inventory::from_doc(&json!({"diskMiB": 1000}), 0, &[0], || Ok(1), null).unwrap().disk_mib, 1000);
        assert!(Inventory::from_doc(&json!({"diskMiB": 0}), 0, &[0], || Ok(1), null).is_err());
        // A unit that declares none is given none, and its record is as before.
        let none = plan(&host, &[], &json!({"cpus": 1}));
        assert!(none.disk_mib.is_none() && none.to_json().get("diskMiB").is_none());
    }

    #[test]
    fn admission_names_the_field_the_value_and_the_limit() {
        let host = inv(4, 1024, &["drome-test-gpu"]);
        let policy = json!({"maxResources": {"gpus": 2}, "resourceWaitSeconds": 600});
        let r = admission_reasons("/spec/nodes/0/resources", "t1", &json!({"gpus": 3}), &policy, &host);
        assert!(r.iter().any(|r| r.contains("resources-over-policy") && r.contains("t1") && r.contains("gpus 3") && r.contains("2")), "{r:?}");
        let r = admission_reasons("/spec/nodes/0/resources", "t1", &json!({"gpus": 2}), &policy, &host);
        assert_eq!(r.len(), 1, "{r:?}");
        assert!(r[0].contains("no-host-offers") && r[0].contains("/gpus"), "{r:?}");
        let r = admission_reasons("/spec/nodes/0/resources", "t1", &json!({"gpus": 1, "gpuKind": "gpu-xl"}), &policy, &host);
        assert!(r.len() == 1 && r[0].contains("no-host-offers") && r[0].contains("gpuKind") && r[0].contains("gpu-xl"), "{r:?}");
        let r = admission_reasons("/spec/nodes/0/resources", "t1", &json!({"cpus": 8, "memoryMiB": 2048}), &policy, &host);
        assert_eq!(r.iter().filter(|r| r.contains("no-host-offers")).count(), 2, "{r:?}");
        let r = admission_reasons("/spec/nodes/0/resources", "t1", &json!({"cpus": 1, "maxRunSeconds": 60}), &json!({}), &host);
        assert!(r.len() == 1 && r[0].contains("no-resource-wait") && r[0].contains("t1"), "{r:?}");
        // A run-time limit alone is waited for by nothing, so it needs no wait (7.12, BS-717).
        assert!(admission_reasons("/p", "t1", &json!({"maxRunSeconds": 60}), &json!({}), &host).is_empty());
        assert!(admission_reasons("/p", "t1", &json!({"gpus": 1, "maxWaitSeconds": 60}), &json!({}), &host).is_empty());
    }

    #[test]
    fn a_gpus_libraries_are_bound_read_only_into_a_unit_given_it() {
        let lib = tempfile::tempdir().unwrap();
        let path = lib.path().to_str().unwrap().to_string();
        let doc = json!({"gpus": [{"kind": "gtx1650", "devices": [], "libraries": [path, path], "backend": "cuda"}]});
        let host = Inventory::from_doc(&doc, 0, &[0, 1, 2, 3], || Ok(65536), no_device).unwrap();
        assert_eq!(host.gpus[0].backend.as_deref(), Some("cuda"));
        let shown = host.to_json("h1", &[]);
        assert_eq!(shown["gpus"][0]["libraries"], json!([path, path]));
        assert_eq!(shown["gpus"][0]["backend"], "cuda");
        let config = json!({"config": {"Env": ["PATH=/bin"]}});
        let bound = |given: &Given| {
            let mut spec = crate::units::program_spec("u", &["sh".into()], &config, Path::new("/a"), &Default::default());
            apply(&mut spec, &host, given);
            spec["mounts"].as_array().unwrap().iter().filter(|m| m["destination"] == path.as_str()).cloned().collect::<Vec<_>>()
        };
        let with = bound(&plan(&host, &[], &json!({"gpus": 1, "maxRunSeconds": 60})));
        assert_eq!(with, vec![json!({"destination": path, "type": "bind", "source": path, "options": ["rbind", "nosuid", "nodev", "ro"]})]);
        assert!(bound(&plan(&host, &[], &json!({"maxRunSeconds": 60}))).is_empty());
        // A GPU declaring none shows an empty list and a null backend.
        let plain = Inventory::from_doc(&json!({"gpus": [{"kind": "arc", "devices": []}]}), 0, &[0], || Ok(1), no_device).unwrap();
        assert_eq!(plain.to_json("h1", &[])["gpus"][0]["libraries"], json!([]));
        assert_eq!(plain.to_json("h1", &[])["gpus"][0]["backend"], Value::Null);
    }

    #[test]
    fn a_library_that_is_not_an_absolute_folder_stops_the_start() {
        let lib = tempfile::tempdir().unwrap();
        let file = lib.path().join("marker");
        std::fs::write(&file, "x").unwrap();
        for bad in ["/no/such/drome-library", "relative/library", file.to_str().unwrap()] {
            let doc = json!({"gpus": [{"kind": "g1", "devices": [], "libraries": [bad]}]});
            let e = Inventory::from_doc(&doc, 0, &[0], || Ok(1), no_device).unwrap_err();
            assert!(e.contains("g1") && e.contains(bad) && e.contains("not a folder"), "{e}");
        }
        for bad in [json!("/usr"), json!([1])] {
            assert!(Inventory::from_doc(&json!({"gpus": [{"kind": "g1", "devices": [], "libraries": bad}]}), 0, &[0], || Ok(1), no_device).is_err());
        }
        assert!(Inventory::from_doc(&json!({"gpus": [{"kind": "g1", "devices": [], "backend": 3}]}), 0, &[0], || Ok(1), no_device).is_err());
    }

    #[test]
    fn a_unit_gets_exactly_what_it_was_given() {
        let mut host = inv(8, 65536, &[]);
        host.gpus.push(Gpu { index: 0, kind: "arc".into(), devices: vec![Device { path: "/dev/dri/renderD128".into(), major: 226, minor: 128, gid: 993 }], libraries: vec![], backend: None, facts: Default::default() });
        let given = plan(&host, &[], &json!({"cpus": 4, "memoryMiB": 16384, "gpus": 1, "maxRunSeconds": 60}));
        let config = json!({"config": {"Env": ["PATH=/bin"]}});
        let mut spec = crate::units::program_spec("u", &["sh".into()], &config, Path::new("/a"), &Default::default());
        apply(&mut spec, &host, &given);
        let r = &spec["linux"]["resources"];
        assert_eq!((&r["cpu"]["quota"], &r["cpu"]["period"], &r["cpu"]["cpus"]), (&json!(400000), &json!(100000), &json!("0,1,2,3")));
        assert_eq!((&r["memory"]["limit"], &r["memory"]["swap"]), (&json!(16u64 << 30), &json!(16u64 << 30)));
        assert!(r["devices"].as_array().unwrap().contains(&json!({"allow": true, "type": "c", "major": 226, "minor": 128, "access": "rwm"})));
        assert!(spec["mounts"].as_array().unwrap().iter().any(|m| m["destination"] == "/dev/dri/renderD128" && m["source"] == "/dev/dri/renderD128"));
        assert!(spec["process"]["env"].as_array().unwrap().contains(&json!("DROME_GPUS=0")));
        assert_eq!(
            given.file(),
            json!({"cpus": 4, "memoryMiB": 16384, "gpus": [{"index": 0, "kind": "arc", "devices": ["/dev/dri/renderD128"]}], "maxRunSeconds": 60})
        );
        // It travels in its records and back.
        let back: Given = serde_json::from_value(given.to_json()).unwrap();
        assert_eq!(back, given);
    }

    /// A host whose GPUs' devices have the groups `groups`, one GPU per entry.
    fn gpu_host(groups: &[&[u32]]) -> Inventory {
        let mut host = inv(4, 4096, &[]);
        for (i, gids) in groups.iter().enumerate() {
            let devices = gids
                .iter()
                .enumerate()
                .map(|(j, g)| Device { path: format!("/dev/dri/renderD{}", 128 + 10 * i + j), major: 226, minor: (128 + 10 * i + j) as u64, gid: *g })
                .collect();
            host.gpus.push(Gpu { index: i as u64, kind: "arc".into(), devices, libraries: vec![], backend: None, facts: Default::default() });
        }
        host
    }

    /// The spec of a unit given `gpus` GPUs of `host`, under `profile`.
    fn given_spec(host: &Inventory, gpus: u64, profile: &crate::units::Profile) -> Value {
        let given = plan(host, &[], &json!({"gpus": gpus}));
        let config = json!({"config": {"Env": ["PATH=/bin"]}});
        let mut spec = crate::units::program_spec("u", &["sh".into()], &config, Path::new("/a"), profile);
        apply(&mut spec, host, &given);
        spec
    }

    /// The unit's own range, as area 1.2 maps it.
    fn own_range() -> Value {
        crate::units::program_spec("u", &["sh".into()], &json!({"config": {}}), Path::new("/a"), &Default::default())["linux"]["gidMappings"][0].clone()
    }

    #[test]
    fn a_unit_given_no_gpu_maps_its_own_range_alone_and_holds_no_group() {
        let host = gpu_host(&[&[993]]);
        let spec = given_spec(&host, 0, &Default::default());
        assert_eq!(spec["linux"]["gidMappings"], json!([own_range()]));
        assert_eq!(spec["linux"]["uidMappings"], json!([own_range()]));
        assert!(spec["process"]["user"].get("additionalGids").is_none(), "{}", spec["process"]["user"]);
    }

    #[test]
    fn a_unit_given_one_gpu_maps_its_group_at_65536_and_holds_it() {
        let host = gpu_host(&[&[993]]);
        let spec = given_spec(&host, 1, &Default::default());
        assert_eq!(spec["linux"]["gidMappings"], json!([own_range(), {"containerID": 65536, "hostID": 993, "size": 1}]));
        assert_eq!(spec["process"]["user"]["additionalGids"], json!([65536]));
        // Its user, its own group and its uids are unchanged.
        assert_eq!(spec["process"]["user"]["uid"], crate::image::UID);
        assert_eq!(spec["process"]["user"]["gid"], crate::image::UID);
        assert_eq!(spec["linux"]["uidMappings"], json!([own_range()]));
    }

    #[test]
    fn two_gpus_sharing_a_group_map_it_once() {
        let host = gpu_host(&[&[993], &[993]]);
        let spec = given_spec(&host, 2, &Default::default());
        assert_eq!(spec["linux"]["gidMappings"], json!([own_range(), {"containerID": 65536, "hostID": 993, "size": 1}]));
        assert_eq!(spec["process"]["user"]["additionalGids"], json!([65536]));
        assert_eq!(spec["linux"]["resources"]["devices"].as_array().unwrap().iter().filter(|r| r["allow"] == true).count(), 2);
    }

    #[test]
    fn two_gpus_of_two_groups_map_each_in_the_order_their_devices_are_listed() {
        // GPU 0's devices are of groups 993 then 44, GPU 1's of 44 and 993 again: two groups.
        let host = gpu_host(&[&[993, 44], &[44, 993]]);
        let spec = given_spec(&host, 2, &Default::default());
        assert_eq!(
            spec["linux"]["gidMappings"],
            json!([own_range(), {"containerID": 65536, "hostID": 993, "size": 1}, {"containerID": 65537, "hostID": 44, "size": 1}])
        );
        assert_eq!(spec["process"]["user"]["additionalGids"], json!([65536, 65537]));
        assert_eq!(spec["linux"]["uidMappings"], json!([own_range()]));
    }

    #[test]
    fn without_a_user_namespace_the_unit_holds_the_host_groups() {
        let host = gpu_host(&[&[993], &[44]]);
        let profile = crate::units::Profile { without: Some("user-namespace".into()) };
        let spec = given_spec(&host, 2, &profile);
        assert!(spec["linux"].get("gidMappings").is_none());
        assert_eq!(spec["process"]["user"]["additionalGids"], json!([993, 44]));
    }

    #[test]
    fn a_check_given_gpus_gets_the_same() {
        let host = gpu_host(&[&[993], &[44]]);
        let given = plan(&host, &[], &json!({"gpus": 2}));
        let mut spec = crate::units::check_spec("k", &["sh".into()], &json!({"config": {}}), Path::new("/c"), &Default::default());
        apply(&mut spec, &host, &given);
        assert_eq!(spec["linux"]["gidMappings"][1], json!({"containerID": 65536, "hostID": 993, "size": 1}));
        assert_eq!(spec["linux"]["gidMappings"][2], json!({"containerID": 65537, "hostID": 44, "size": 1}));
        assert_eq!(spec["process"]["user"]["additionalGids"], json!([65536, 65537]));
    }

    #[test]
    fn a_device_of_roots_group_or_one_its_group_cannot_read_and_write_refuses_the_start() {
        let d = |gid| Device { path: "/dev/dri/renderD128".into(), major: 226, minor: 128, gid };
        assert!(openable_by_group(&d(993), 0o20660, "the GPU device", "render").is_ok());
        assert!(openable_by_group(&d(993), 0o20666, "the GPU device", "render").is_ok());
        let e = openable_by_group(&d(0), 0o20660, "the GPU device", "render").unwrap_err();
        assert!(e.contains("/dev/dri/renderD128") && e.contains("root"), "{e}");
        for mode in [0o20600, 0o20640, 0o20620, 0o20606] {
            let e = openable_by_group(&d(993), mode, "the GPU device", "render").unwrap_err();
            assert!(e.contains("/dev/dri/renderD128") && e.contains("read and write"), "{mode:o}: {e}");
        }
    }

    proptest::proptest! {
        /// However units come and go, what the ledger lets be held at once never shares a GPU or a
        /// processor of a cpuset, never exceeds the host, and what is planned fits once enough is
        /// free (FS-337).
        #[test]
        fn the_ledger_never_gives_one_thing_twice(steps in proptest::collection::vec((0u8..4, 0u64..3, 0u64..4, 0u64..1500, proptest::bool::ANY), 1..40)) {
            let host = inv(4, 2048, &["a", "b", "a"]);
            let mut holding: Vec<Given> = Vec::new();
            for (op, gpus, cpus, memory, kind) in steps {
                if op == 0 && !holding.is_empty() {
                    holding.remove(0);
                    continue;
                }
                let mut want = json!({"gpus": gpus.min(if kind { 2 } else { 3 })});
                if kind { want["gpuKind"] = json!("a"); }
                if cpus > 0 { want["cpus"] = json!(cpus); }
                if memory > 0 { want["memoryMiB"] = json!(memory); }
                let given = plan(&host, &holding, &want);
                proptest::prop_assert_eq!(given.gpus.len() as u64, want["gpus"].as_u64().unwrap());
                proptest::prop_assert!(given.gpus.iter().all(|g| !kind || g.kind == "a"));
                if fits(&host, &holding, &given) {
                    holding.push(given);
                }
                // Alone on the host, what is planned always fits.
                proptest::prop_assert!(fits(&host, &[], &plan(&host, &[], &want)));
                let mut gpus = BTreeSet::new();
                let mut slots = BTreeSet::new();
                for g in &holding {
                    for x in &g.gpus { proptest::prop_assert!(gpus.insert(x.index)); }
                    for s in &g.cpuset { proptest::prop_assert!(slots.insert(*s)); }
                }
                proptest::prop_assert!(holding.iter().map(|g| g.memory_mib.unwrap_or(0)).sum::<u64>() <= host.memory_mib);
                proptest::prop_assert!(holding.iter().map(|g| g.cpus.unwrap_or(0.0)).sum::<f64>() <= host.cpus as f64);
            }
        }
    }

    #[test]
    fn a_gpus_facts_are_read_from_its_drm_node_and_null_without_one() {
        let sys = tempfile::tempdir().unwrap();
        let dev = sys.path().join("class/drm/renderD128/device");
        std::fs::create_dir_all(&dev).unwrap();
        std::fs::create_dir_all(sys.path().join("bus/pci/drivers/xe")).unwrap();
        std::os::unix::fs::symlink(sys.path().join("bus/pci/drivers/xe"), dev.join("driver")).unwrap();
        std::fs::write(dev.join("vendor"), "0x8086\n").unwrap();
        std::fs::write(dev.join("device"), "0x7d55\n").unwrap();
        let d = |p: &str| Device { path: p.into(), major: 226, minor: 128, gid: 993 };
        let got = Facts::read(&[d("/dev/dri/card0x"), d("/dev/dri/renderD128")], sys.path(), Some("6.8.0".into()));
        assert_eq!(got, Facts { driver: Some("xe".into()), kernel: Some("6.8.0".into()), vendor: Some("0x8086".into()), device: Some("0x7d55".into()) });
        assert_eq!(got.named(), "xe 6.8.0 0x8086:0x7d55");
        assert_eq!(Facts::read(&[d("/dev/drome-gpu0")], sys.path(), Some("6.8.0".into())), Facts::default());
        // A node whose files are missing gives null for those.
        let got = Facts::read(&[d("/dev/dri/card1")], sys.path(), Some("6.8.0".into()));
        assert_eq!((got.driver, got.kernel, got.vendor), (None, Some("6.8.0".into()), None));
        assert_eq!(Facts::of_seam(&json!({"driver": "xe", "kernel": null})).unwrap().driver.as_deref(), Some("xe"));
        assert!(Facts::of_seam(&json!({"driver": 1})).is_err());
    }

    #[test]
    fn the_kernels_kills_are_read_from_memory_events() {
        assert_eq!(oom_kills_in("low 0\nhigh 0\nmax 12\noom 1\noom_kill 1\noom_group_kill 0\n"), Some(1));
        assert_eq!(oom_kills_in("low 0\n"), None);
    }
}
