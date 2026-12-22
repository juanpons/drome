// SPDX-License-Identifier: Apache-2.0

//! Scratch space (FS-563): a unit declaring `resources.diskMiB`, a program node's or a Check's,
//! has a writable `/work` of that size on the host's disk, empty when it starts and removed with
//! its unit.
//!
//! The size is kept by a filesystem of that size, made by drome and mounted by containerd, since
//! drome is not root and cannot mount: a file in drome's state directory,
//! `scratch/<unit>.img`, allocated whole, holding an ext4 filesystem with no journal and no
//! reserved blocks, its root owned by the host id the unit's user maps to. It is one more of the
//! task's rootfs mounts, `loop` among its options, at `/work` in the rootfs: containerd's shim,
//! as root, sets up the loop device (autoclear) and mounts it there before the unit starts, and
//! unmounts it when the task goes. Its mount point is an empty `/work` in one more layer on top
//! of the image's, which containerd unpacks once per image (`Containerd::with_work`), so that no
//! image need have `/work`; a lowerdir of drome's own would not do, since containerd id-maps a
//! unit's lowerdirs through their common parent.
//! The unit's spec binds `/work` from the task's rootfs as well, so the spec says where it is on
//! the host. A write past it fails with `ENOSPC` in the program, and nothing else on the host
//! shares it. Removing the unit removes the file, a launch that fails before its unit is
//! registered removes it at once (`Unkept`), and drome's start removes any a stop left behind.

use std::path::{Path, PathBuf};
use std::process::Command;

use serde_json::{Value, json};

/// Where a unit finds its scratch space.
pub const WORK: &str = "/work";

/// Where containerd's shim mounts a task's rootfs, on the host (containerd 2.x, runc v2 shim).
const TASKS: &str = "/run/containerd/io.containerd.runtime.v2.task";

fn dir(state: &Path) -> PathBuf {
    state.join("scratch")
}

fn image(state: &Path, unit: &str) -> PathBuf {
    dir(state).join(format!("{unit}.img"))
}

/// A unit's scratch space, made and not yet mounted.
#[derive(Clone, Debug)]
pub struct Scratch {
    pub image: PathBuf,
}

fn run(what: &str, cmd: &mut Command) -> Result<(), String> {
    let out = cmd.output().map_err(|e| format!("{what}: {e}"))?;
    if out.status.success() {
        return Ok(());
    }
    Err(format!("{what}: {}: {}", out.status, String::from_utf8_lossy(&out.stderr).trim()))
}

/// Allocates `bytes` to `file` on the disk, so the space is the unit's; where the filesystem
/// cannot, the file is only sized.
fn allocate(file: &std::fs::File, bytes: u64) -> Result<(), String> {
    use std::os::unix::io::AsRawFd;
    let r = unsafe { libc::fallocate(file.as_raw_fd(), 0, 0, bytes as libc::off_t) };
    if r == 0 {
        return Ok(());
    }
    file.set_len(bytes).map_err(|e| e.to_string())
}

/// Makes the scratch space of `unit`, `mib` MiB, its root owned by `owner` (the host uid and gid
/// of the unit's user), unmounted.
pub fn make(state: &Path, unit: &str, mib: u64, owner: u32) -> Result<Scratch, String> {
    std::fs::create_dir_all(dir(state)).map_err(|e| format!("the scratch space of {mib} MiB: {e}"))?;
    make_at(&image(state, unit), mib, owner)
}

/// `make`, at the file `img`: also the filesystem a started Tool's `/state` is kept in between
/// calls of the same content (10.3, FS-784).
pub fn make_at(img: &Path, mib: u64, owner: u32) -> Result<Scratch, String> {
    let img = img.to_path_buf();
    let fail = |e: String| {
        let _ = std::fs::remove_file(&img);
        format!("the scratch space of {mib} MiB: {e}")
    };
    let file = std::fs::OpenOptions::new().write(true).create_new(true).open(&img).map_err(|e| fail(format!("{}: {e}", img.display())))?;
    allocate(&file, mib << 20).map_err(|e| fail(format!("{}: {e}", img.display())))?;
    drop(file);
    run(
        "mkfs.ext4",
        Command::new("mkfs.ext4")
            .args(["-q", "-F", "-m", "0", "-O", "^has_journal", "-E"])
            .arg(format!("root_owner={owner}:{owner}"))
            .arg(&img),
    )
    .map_err(fail)?;
    // ext4's own lost+found is not the unit's.
    let _ = run("debugfs", Command::new("debugfs").args(["-w", "-R", "rmdir lost+found"]).arg(&img));
    Ok(Scratch { image: img })
}

/// A scratch space not yet in its unit's keeping: dropped, it removes the image, so a launch that
/// fails, or is dropped, between making it and registering the unit leaves no file behind. Once
/// the unit is registered, `keep` hands the image to it, and the unit's removal removes it.
#[must_use]
pub struct Unkept {
    image: Option<PathBuf>,
}

impl Unkept {
    pub fn new(s: &Scratch) -> Self {
        Unkept { image: Some(s.image.clone()) }
    }

    /// The unit is registered: its removal removes the image now.
    pub fn keep(mut self) {
        self.image = None;
    }
}

impl Drop for Unkept {
    fn drop(&mut self) {
        if let Some(img) = self.image.take() {
            let _ = std::fs::remove_file(img);
        }
    }
}

/// Gives a unit that declares `diskMiB` its scratch space (FS-563): made now, empty, its root
/// owned by the host id of the unit's user, and bound at `/work` in `spec`. None for a unit that
/// declares none. The `Unkept` removes it again if the launch fails before the unit is
/// registered; the caller then unpacks the image `with_work` and adds `mount_into` its rootfs.
pub fn give(state: &Path, unit: &str, spec: &mut Value, given: &crate::resources::Given) -> Result<Option<(Scratch, Unkept)>, String> {
    let Some(mib) = given.disk_mib else { return Ok(None) };
    let owner = crate::units::host_id(spec, crate::image::UID as u64);
    let s = make(state, unit, mib, owner)?;
    let unkept = Unkept::new(&s);
    spec["mounts"].as_array_mut().ok_or("a unit's spec has no mounts")?.push(spec_mount(unit));
    Ok(Some((s, unkept)))
}

/// Adds `s` to a unit's rootfs mounts, after its rootfs: the image, loop-mounted by containerd
/// at `/work`.
pub fn mount_into(rootfs: &mut Vec<crate::containerd::Mount>, s: &Scratch) {
    mount_at(rootfs, s, WORK)
}

/// `mount_into`, at `at` in the rootfs.
pub fn mount_at(rootfs: &mut Vec<crate::containerd::Mount>, s: &Scratch, at: &str) {
    rootfs.push(crate::containerd::Mount {
        r#type: "ext4".into(),
        source: s.image.to_string_lossy().to_string(),
        target: at.into(),
        options: vec!["loop".into(), "rw".into(), "nosuid".into(), "nodev".into()],
    });
}

/// The spec's mount of `/work`: a bind of where containerd mounted it in the task's rootfs.
pub fn spec_mount(unit: &str) -> Value {
    spec_mount_at(unit, WORK)
}

/// `spec_mount`, of `at`.
pub fn spec_mount_at(unit: &str, at: &str) -> Value {
    let source = format!("{TASKS}/{}/{unit}/rootfs{at}", crate::containerd::NAMESPACE);
    json!({"destination": at, "type": "bind", "source": source, "options": ["rbind", "rw", "nosuid", "nodev"]})
}

/// Removes the scratch space of `unit`, if it has one: its file. containerd unmounted it with
/// the task, and its loop device went with that.
pub fn remove(state: &Path, unit: &str) {
    let _ = std::fs::remove_file(image(state, unit));
}

/// Removes what a stop left in drome's scratch directory: drome's start, before any unit runs.
pub fn sweep(state: &Path) {
    let Ok(entries) = std::fs::read_dir(dir(state)) else { return };
    let mut units: Vec<String> = entries
        .filter_map(|e| e.ok())
        .filter_map(|e| e.file_name().to_str().and_then(|n| n.strip_suffix(".img")).map(str::to_string))
        .collect();
    units.sort();
    units.dedup();
    for u in units {
        remove(state, &u);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn overlay() -> crate::containerd::Mount {
        crate::containerd::Mount {
            r#type: "overlay".into(),
            source: "overlay".into(),
            target: String::new(),
            options: vec!["index=off".into(), "lowerdir=/a:/b".into(), "upperdir=/u".into()],
        }
    }

    #[test]
    fn work_is_a_loop_mount_after_the_rootfs() {
        let s = Scratch { image: "/s/scratch/u1.img".into() };
        let mut rootfs = vec![overlay()];
        mount_into(&mut rootfs, &s);
        assert_eq!(rootfs[0], overlay());
        assert_eq!(rootfs[1].target, WORK);
        assert_eq!(rootfs[1].source, "/s/scratch/u1.img");
        assert!(rootfs[1].options.contains(&"loop".to_string()));
        let m = spec_mount("u1");
        assert_eq!(m["destination"], WORK);
        assert_eq!(m["source"], format!("{TASKS}/drome/u1/rootfs/work"));
    }

    #[test]
    fn a_unit_without_scratch_space_is_removed_quietly() {
        let d = tempfile::tempdir().unwrap();
        remove(d.path(), "nothing-here");
        sweep(d.path());
        std::fs::create_dir_all(dir(d.path())).unwrap();
        std::fs::write(dir(d.path()).join("u2.img"), b"x").unwrap();
        sweep(d.path());
        assert!(!dir(d.path()).join("u2.img").exists());
    }

    #[test]
    fn scratch_space_its_unit_never_kept_is_removed() {
        let d = tempfile::tempdir().unwrap();
        std::fs::create_dir_all(dir(d.path())).unwrap();
        let (failed, launched) = (image(d.path(), "u3"), image(d.path(), "u4"));
        std::fs::write(&failed, b"x").unwrap();
        std::fs::write(&launched, b"x").unwrap();
        // A launch that fails before its unit is registered drops it unkept.
        drop(Unkept::new(&Scratch { image: failed.clone() }));
        assert!(!failed.exists());
        // One whose unit is registered leaves it to the unit's removal.
        Unkept::new(&Scratch { image: launched.clone() }).keep();
        assert!(launched.exists());
        remove(d.path(), "u4");
        assert!(!launched.exists());
    }
}
