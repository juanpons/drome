// SPDX-License-Identifier: Apache-2.0

//! The agora, a service of its own (FUNCTIONAL-SPECS.md, 10.9, FS-814 to FS-822; ARCHITECTURE.md,
//! "The agora, from areas 10.9 to 10.11"): an MCP server written to specs/TOOLS.md that holds
//! conversations, who joined them and their numbered messages, for participants it knows by a
//! token each. It knows nothing of drome: no labels, no jobs, no models. drome is one of its
//! clients.
//!
//! ```text
//! agora serve --http <address> --state <directory>
//! agora participant add <name> --state <directory> [--admin] [--vouches]
//! ```
pub mod server;
pub mod store;

use std::path::PathBuf;
use std::process::ExitCode;

const USAGE: &str = "usage: agora serve --http <address> --state <directory>\n       agora participant add <name> --state <directory> [--admin] [--vouches]\n       agora --version";

/// The value of `--<name>` among `args`, removed with its flag.
fn option(args: &mut Vec<String>, name: &str) -> Option<String> {
    let i = args.iter().position(|a| a == name)?;
    if i + 1 >= args.len() {
        return None;
    }
    args.remove(i);
    Some(args.remove(i))
}

fn flag(args: &mut Vec<String>, name: &str) -> bool {
    match args.iter().position(|a| a == name) {
        Some(i) => {
            args.remove(i);
            true
        }
        None => false,
    }
}

fn usage() -> ExitCode {
    eprintln!("{USAGE}");
    ExitCode::from(2)
}

/// The command line of the binary `agora`, without its own name.
pub fn run(mut args: Vec<String>) -> ExitCode {
    if args.first().is_some_and(|a| a == "--version" || a == "-V") {
        println!("agora {}", env!("CARGO_PKG_VERSION"));
        return ExitCode::SUCCESS;
    }
    let state = option(&mut args, "--state").map(PathBuf::from);
    match args.first().map(String::as_str) {
        Some("serve") => {
            let (Some(address), Some(state)) = (option(&mut args, "--http"), state) else { return usage() };
            if args.len() != 1 {
                return usage();
            }
            let store = match store::Store::open(&state) {
                Ok(s) => s,
                Err(e) => {
                    eprintln!("agora: {e}");
                    return ExitCode::FAILURE;
                }
            };
            let runtime = match tokio::runtime::Builder::new_multi_thread().enable_all().build() {
                Ok(r) => r,
                Err(e) => {
                    eprintln!("agora: {e}");
                    return ExitCode::FAILURE;
                }
            };
            match runtime.block_on(server::serve(&address, store)) {
                Ok(()) => ExitCode::SUCCESS,
                Err(e) => {
                    eprintln!("agora: {e}");
                    ExitCode::FAILURE
                }
            }
        }
        Some("participant") => {
            let (admin, vouches) = (flag(&mut args, "--admin"), flag(&mut args, "--vouches"));
            let (Some(state), [_, add, name]) = (state, args.as_slice()) else { return usage() };
            if add != "add" || name.is_empty() || name.starts_with('-') || name.chars().any(char::is_whitespace) {
                return usage();
            }
            let made = store::Store::open(&state).and_then(|s| s.add_participant(name, admin, vouches));
            match made {
                // The token, once, alone on standard output (FS-815).
                Ok(token) => {
                    println!("{token}");
                    ExitCode::SUCCESS
                }
                Err(e) => {
                    eprintln!("agora: {e}");
                    ExitCode::FAILURE
                }
            }
        }
        _ => usage(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn options_are_taken_from_anywhere_on_the_line() {
        let mut args: Vec<String> = ["participant", "add", "ana", "--state", "/s", "--admin"].iter().map(|s| s.to_string()).collect();
        assert_eq!(option(&mut args, "--state").as_deref(), Some("/s"));
        assert!(flag(&mut args, "--admin") && !flag(&mut args, "--vouches"));
        assert_eq!(args, ["participant", "add", "ana"]);
        assert_eq!(option(&mut args, "--http"), None);
    }
}
