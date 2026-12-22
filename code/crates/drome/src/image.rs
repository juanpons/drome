// SPDX-License-Identifier: Apache-2.0

//! The agent unit's image: the loop, a static binary, and nothing else (FS-48; ARCHITECTURE.md,
//! "An agent's unit holds the loop and nothing else"). It is built here, from the loop drome
//! carries, as an OCI image of one uncompressed layer, and imported into containerd by drome
//! itself, so nothing is pulled from a registry.
use serde_json::json;

use crate::canon;

pub const MANIFEST: &str = "application/vnd.oci.image.manifest.v1+json";
const CONFIG: &str = "application/vnd.oci.image.config.v1+json";
pub const LAYER: &str = "application/vnd.oci.image.layer.v1.tar";
/// Where the loop is, in the agent's image.
pub const LOOP_PATH: &str = "/loop";
/// The unprivileged user every unit's processes run as.
pub const UID: u32 = 65534;

pub struct Blobs {
    pub layer: Vec<u8>,
    pub config: Vec<u8>,
    pub manifest: Vec<u8>,
}

impl Blobs {
    pub fn layer_digest(&self) -> String {
        format!("sha256:{}", canon::sha256(&self.layer))
    }
    pub fn config_digest(&self) -> String {
        format!("sha256:{}", canon::sha256(&self.config))
    }
    pub fn manifest_digest(&self) -> String {
        format!("sha256:{}", canon::sha256(&self.manifest))
    }
}

pub fn arch() -> &'static str {
    match std::env::consts::ARCH {
        "x86_64" => "amd64",
        "aarch64" => "arm64",
        other => other,
    }
}

/// The image's blobs, the same bytes for the same loop.
pub fn agent_image(loop_bin: &[u8]) -> Blobs {
    let mut tar = tar::Builder::new(Vec::new());
    for dir in ["dev", "proc", "sys", "tmp", "run", "run/drome"] {
        let mut h = tar::Header::new_gnu();
        h.set_entry_type(tar::EntryType::Directory);
        h.set_mode(0o755);
        h.set_size(0);
        h.set_mtime(0);
        h.set_cksum();
        tar.append_data(&mut h, format!("{dir}/"), std::io::empty()).expect("a tar entry is written");
    }
    let mut h = tar::Header::new_gnu();
    h.set_entry_type(tar::EntryType::Regular);
    h.set_mode(0o755);
    h.set_size(loop_bin.len() as u64);
    h.set_mtime(0);
    h.set_cksum();
    tar.append_data(&mut h, LOOP_PATH.trim_start_matches('/'), loop_bin).expect("the loop is written");
    let layer = tar.into_inner().expect("the layer is finished");
    let diff_id = format!("sha256:{}", canon::sha256(&layer));
    let config = canon::to_vec(&json!({
        "architecture": arch(),
        "os": "linux",
        "config": {"Entrypoint": [LOOP_PATH], "User": format!("{UID}:{UID}")},
        "rootfs": {"type": "layers", "diff_ids": [diff_id]},
    }));
    let manifest = canon::to_vec(&json!({
        "schemaVersion": 2,
        "mediaType": MANIFEST,
        "config": {"mediaType": CONFIG, "digest": format!("sha256:{}", canon::sha256(&config)), "size": config.len()},
        "layers": [{"mediaType": LAYER, "digest": diff_id, "size": layer.len()}],
    }));
    Blobs { layer, config, manifest }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_image_holds_the_loop_and_nothing_else() {
        let blobs = agent_image(b"\x7fELF not really");
        let mut archive = tar::Archive::new(blobs.layer.as_slice());
        let files: Vec<String> = archive
            .entries()
            .unwrap()
            .map(|e| e.unwrap())
            .filter(|e| e.header().entry_type().is_file())
            .map(|e| e.path().unwrap().display().to_string())
            .collect();
        assert_eq!(files, vec!["loop"]);
    }

    #[test]
    fn the_same_loop_is_the_same_image() {
        assert_eq!(agent_image(b"x").manifest_digest(), agent_image(b"x").manifest_digest());
        assert_ne!(agent_image(b"x").manifest_digest(), agent_image(b"y").manifest_digest());
    }
}

/// A layer holding one empty directory, `work/`: the mount point of a unit's scratch space, laid
/// on top of its image's layers (FS-563). The same bytes every time, so its snapshot is shared.
pub fn work_layer() -> Vec<u8> {
    dir_layer("work")
}

/// A layer holding one empty directory, `<name>/`: `work_layer`, and the mount point of a started
/// Tool's `/state` (10.3, FS-784).
pub fn dir_layer(name: &str) -> Vec<u8> {
    let mut tar = tar::Builder::new(Vec::new());
    let mut h = tar::Header::new_gnu();
    h.set_entry_type(tar::EntryType::Directory);
    h.set_mode(0o755);
    h.set_uid(0);
    h.set_gid(0);
    h.set_mtime(0);
    h.set_size(0);
    tar.append_data(&mut h, format!("{name}/"), std::io::empty()).expect("a tar entry is written");
    tar.into_inner().expect("the layer is finished")
}
