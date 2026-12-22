// SPDX-License-Identifier: Apache-2.0

//! Builds the agent loop, crates/drome-loop, as a static executable and hands its path to drome,
//! which embeds it: drome then carries the one binary its agent units run, and builds their image
//! from it, so the loop and drome always speak the same protocol version (ARCHITECTURE.md, "The
//! unit protocol", "Versions").
use std::path::PathBuf;
use std::process::Command;

fn main() {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let loop_dir = manifest.join("../drome-loop");
    println!("cargo:rerun-if-changed={}", loop_dir.join("src").display());
    println!("cargo:rerun-if-changed={}", loop_dir.join("Cargo.toml").display());
    let out = PathBuf::from(std::env::var("OUT_DIR").unwrap());
    let target = std::env::var("TARGET").unwrap();
    let target_dir = out.join("loop");
    let cargo = std::env::var("CARGO").unwrap_or_else(|_| "cargo".into());
    let mut cmd = Command::new(cargo);
    cmd.args(["build", "--release", "--manifest-path"])
        .arg(loop_dir.join("Cargo.toml"))
        .args(["--target", &target, "--target-dir"])
        .arg(&target_dir);
    // The outer build's flags and jobserver are its own; the loop gets exactly these.
    for var in ["RUSTFLAGS", "CARGO_ENCODED_RUSTFLAGS", "CARGO_BUILD_RUSTFLAGS", "CARGO_TARGET_DIR",
                "CARGO_BUILD_TARGET", "CARGO_MAKEFLAGS", "MAKEFLAGS", "MFLAGS"] {
        cmd.env_remove(var);
    }
    cmd.env("CARGO_ENCODED_RUSTFLAGS", "-Ctarget-feature=+crt-static");
    let status = cmd.status().expect("cargo runs for the agent loop");
    assert!(status.success(), "the agent loop did not build");
    let bin = target_dir.join(&target).join("release").join("drome-loop");
    println!("cargo:rustc-env=DROME_LOOP_BIN={}", bin.display());

    // drome-input, the client every sandbox unit reads its inputs with (1.13, FS-645): one file of
    // the standard library alone, linked statically so that it runs in any image.
    let input = manifest.join("input/drome-input.rs");
    println!("cargo:rerun-if-changed={}", input.display());
    let rustc = std::env::var("RUSTC").unwrap_or_else(|_| "rustc".into());
    let input_bin = out.join("drome-input");
    let status = Command::new(rustc)
        .args(["--edition", "2024", "-C", "opt-level=2", "-C", "target-feature=+crt-static", "-C", "strip=symbols", "--target", &target, "-o"])
        .arg(&input_bin)
        .arg(&input)
        .env_remove("CARGO_MAKEFLAGS")
        .status()
        .expect("rustc runs for drome-input");
    assert!(status.success(), "drome-input did not build");
    println!("cargo:rustc-env=DROME_INPUT_BIN={}", input_bin.display());
}
