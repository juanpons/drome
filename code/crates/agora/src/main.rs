// SPDX-License-Identifier: Apache-2.0

//! The binary `agora` (area 10.9): `agora serve` and `agora participant add`, of this crate
//! alone. Whoever wants only the agora builds `-p agora`, and compiles nothing of drome.
fn main() -> std::process::ExitCode {
    agora::run(std::env::args().skip(1).collect())
}
