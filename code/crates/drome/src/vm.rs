// SPDX-License-Identifier: Apache-2.0

//! drome's VM sandbox (ARCHITECTURE.md, "drome's API, from area 1.15"; FS-656 to FS-664): a `sandbox`
//! Tool declaring `vm` boots, in its attempt's sandbox unit, a fresh VM from the Dataset item
//! `vm.disk` names, with QEMU and a driver drome ships in its image, `drome-vm:<drome's version>`
//! (built by code/vm/build.py). Each call is one exec of the driver in the unit, as any sandbox
//! call is; what drome does beside it is here:
//!
//! - **The unit** runs drome-vm, with memory for the VM and room in /tmp for its writes, and
//!   /dev/kvm when the Tool declares `vm.kvm` and the host lists `kvm` (FS-661). Its network is
//!   any unit's, loopback alone, so the VM reaches what the unit reaches (FS-660).
//! - **At a `boot`**, before the driver runs, the stored item is hard-linked into the sandbox's
//!   folder, read-only at /run/drome/vm/disk in the unit (and the key at /run/drome/vm/key), beside
//!   the version's `vm` as /run/drome/vm/config.json. QEMU runs it with `-snapshot`, so the item is
//!   never written (FS-656). The first boot records the item, and the key, as read by the attempt,
//!   so their labels bind its output and lineage names them (FS-657).
use std::path::Path;
use std::sync::Arc;

use serde_json::{Value, json};

use crate::Drome;
use crate::records::Kind;
use crate::runner::{Attempt, Resolved};

/// The driver's command in drome-vm.
pub const DRIVER: &[&str] = &["/usr/bin/python3", "/usr/local/lib/drome-vm/driver.py"];
/// The VM's folder in the sandbox's, /run/drome/vm in the unit.
const FOLDER: &str = "vm";

/// drome's VM image, at drome's own version.
pub fn image() -> String {
    format!("drome-vm:{}", env!("CARGO_PKG_VERSION"))
}

/// What a VM sandbox's unit needs, if the Tool is one: KVM only where the host lists it, the host's
/// /dev/kvm as drome's start found it (FS-661, FS-682).
pub fn unit_of(d: &Drome, spec: &Value) -> Option<crate::units::VmUnit> {
    let vm = spec.get("vm").filter(|v| v.is_object())?;
    let kvm = if vm["kvm"] == true && d.inventory.kvm { d.inventory.kvm_device.clone() } else { None };
    Some(crate::units::VmUnit { memory_mib: vm["memoryMiB"].as_u64().unwrap_or(512), kvm })
}

/// The command a sandbox Tool's call runs: the driver for a VM sandbox, else its own.
pub fn command_of(spec: &Value) -> Vec<String> {
    if crate::definitions::is_vm(spec) {
        return DRIVER.iter().map(|s| s.to_string()).collect();
    }
    spec["sandbox"]["command"].as_array().into_iter().flatten().filter_map(|c| c.as_str().map(str::to_string)).collect()
}

/// What the driver reads of the version: its `vm`, completed with its defaults.
fn config(spec: &Value) -> Value {
    let vm = &spec["vm"];
    json!({
        "ports": crate::definitions::vm_ports(spec),
        "user": vm["user"].as_str().unwrap_or("root"),
        "key": vm["key"].is_string(),
        "address": vm["address"],
        "memoryMiB": vm["memoryMiB"].as_u64().unwrap_or(512),
        "cpus": vm["cpus"].as_u64().unwrap_or(1),
    })
}

/// Puts `digest`'s stored file at `to`: a hard link, or a copy where none can be made.
fn place(d: &Drome, digest: &str, to: &Path) -> Result<(), String> {
    if to.exists() {
        return Ok(());
    }
    let Some((from, _)) = d.store.file(digest).map_err(|e| e.to_string())? else {
        return Err(format!("unknown-item: the store holds no item {digest}"));
    };
    if std::fs::hard_link(&from, to).is_err() {
        std::fs::copy(&from, to).map_err(|e| format!("{}: {e}", to.display()))?;
    }
    Ok(())
}

/// Before a call's exec: for a `boot`, the disk, the key and the config in the sandbox's folder,
/// and the first boot's reads recorded. Returns the refusal's reason when a read is refused.
pub async fn prepare(d: &Arc<Drome>, a: &Arc<Attempt>, tool: &Resolved, arguments: &Value) -> Result<(), String> {
    if !crate::definitions::is_vm(&tool.spec) || arguments["action"] != "boot" {
        return Ok(());
    }
    let dir = a.sandbox_dir.join(FOLDER);
    std::fs::create_dir_all(&dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    let vm = &tool.spec["vm"];
    let mut items = vec![("disk", vm["disk"].as_str().unwrap_or_default().to_string())];
    if let Some(k) = vm["key"].as_str() {
        items.push(("key", k.to_string()));
    }
    for (name, digest) in &items {
        // The label check a read makes (FS-164), then the read recorded once (FS-657).
        if let Some(reason) = crate::unit_api::read_fence(d, a, digest).await.map_err(|f| f.reason)? {
            return Err(format!("read-refused: {reason}"));
        }
        let read = d.db.reads_as(&a.job, &a.id, "input").map_err(|e| e.to_string())?;
        if !read.iter().any(|r| r == digest) {
            d.db.append(&a.job, "", &[a.read(digest, "input").record()]).map_err(|e| e.to_string())?;
        }
        place(d, digest, &dir.join(name))?;
    }
    let path = dir.join("config.json");
    std::fs::write(&path, crate::canon::to_vec(&config(&tool.spec))).map_err(|e| format!("{}: {e}", path.display()))?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_vm_sandbox_runs_the_driver_with_its_defaults() {
        let spec = json!({"class": "sandbox", "vm": {"disk": "a"}});
        assert_eq!(command_of(&spec)[1], "/usr/local/lib/drome-vm/driver.py");
        let c = config(&spec);
        assert_eq!(c["ports"], json!([22]));
        assert_eq!(c["user"], "root");
        assert_eq!(c["key"], false);
        assert_eq!(c["memoryMiB"], 512);
        let spec = json!({"class": "sandbox", "sandbox": {"image": "i", "command": ["/bin/unit", "run-script"]}});
        assert_eq!(command_of(&spec), vec!["/bin/unit", "run-script"]);
        assert!(image().starts_with("drome-vm:"));
    }
}
