// SPDX-License-Identifier: Apache-2.0

//! Generates containerd's gRPC client from the protos under `proto/`. They are compiled by protox,
//! in Rust, so building drome needs no `protoc` on the host.
use std::path::PathBuf;

const PROTOS: &[&str] = &[
    "containers/v1/containers.proto",
    "content/v1/content.proto",
    "diff/v1/diff.proto",
    "images/v1/images.proto",
    "leases/v1/leases.proto",
    "snapshots/v1/snapshots.proto",
    "tasks/v1/tasks.proto",
    "version/v1/version.proto",
];

fn main() {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("proto");
    println!("cargo:rerun-if-changed={}", root.display());
    let files: Vec<PathBuf> = PROTOS
        .iter()
        .map(|p| root.join("github.com/containerd/containerd/api/services").join(p))
        .collect();
    let fds = protox::compile(&files, [&root]).expect("containerd's protos compile");
    let out = PathBuf::from(std::env::var("OUT_DIR").unwrap()).join("containerd.fds");
    std::fs::write(&out, prost::Message::encode_to_vec(&fds)).unwrap();
    tonic_prost_build::configure()
        .build_server(false)
        .skip_protoc_run()
        .file_descriptor_set_path(&out)
        .compile_protos(&files, &[root])
        .expect("containerd's gRPC client generates");
}
