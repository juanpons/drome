// SPDX-License-Identifier: Apache-2.0

//! `drome serve --state <dir> [--socket <path>] [--runners <n>] [--gpus <n>] [--host-resources <file>] [--notify <tool>]
//! [--scheduling-agent <user>] [--owner <user>] [--host-name <name>] [--insecure-registry <host:port>]... [--question-deadline <seconds> --on-expiry fail|cancelSubgraph]
//! [--gpu-probe-seconds <seconds>]`, and in a test build `[--advance-clock <seconds>] [--test-gpu-facts <file>] [--test-host-memory <file>]`.
use std::path::PathBuf;
use std::process::ExitCode;

#[cfg(not(feature = "test-seams"))]
const USAGE: &str = "usage: drome serve --state <dir> [--socket <path>] [--runners <n>] [--gpus <n>] [--host-resources <file>] [--notify <tool>]                      [--scheduling-agent <user>] [--owner <user>] [--host-name <name>] [--insecure-registry <host:port>] [--question-deadline <seconds> --on-expiry fail|cancelSubgraph]                      [--gpu-probe-seconds <seconds>]";
#[cfg(feature = "test-seams")]
const USAGE: &str = "usage: drome serve --state <dir> [--socket <path>] [--runners <n>] [--gpus <n>] [--host-resources <file>] [--notify <tool>]                      [--scheduling-agent <user>] [--owner <user>] [--host-name <name>] [--insecure-registry <host:port>] [--question-deadline <seconds> --on-expiry fail|cancelSubgraph]                      [--gpu-probe-seconds <seconds>] [--advance-clock <seconds>] [--test-gpu-facts <file>] [--test-host-memory <file>]";

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    // The stub through which `claude` is offered a request's tools (1.11, FS-537).
    if args.first().map(String::as_str) == Some("claude-code-stub") {
        return drome::claude_code::stub(&args[1..]);
    }
    // drome's ssh Tool's server, which drome starts at its first call (1.14).
    if args.iter().map(String::as_str).collect::<Vec<_>>() == ["tool", "ssh"] {
        return drome::ssh::serve_main();
    }
    if args.first().map(String::as_str) != Some("serve") {
        // The CLI and the MCP server are subcommands of the same binary (5.1).
        return drome::cli::run(&args);
    }
    let mut state = None;
    let mut socket = PathBuf::from(drome::serve::DEFAULT_SOCKET);
    let mut options = drome::serve::Options::default();
    let (mut deadline, mut on_expiry) = (None, None);
    let mut it = args.iter().skip(1);
    while let Some(a) = it.next() {
        match (a.as_str(), it.next()) {
            ("--state", Some(v)) => state = Some(PathBuf::from(v)),
            ("--socket", Some(v)) => socket = PathBuf::from(v),
            ("--runners", Some(v)) if v.parse::<u64>().is_ok_and(|n| n >= 1) => options.runners = v.parse().unwrap(),
            ("--gpus", Some(v)) if v.parse::<u64>().is_ok() => options.gpus = v.parse().unwrap(),
            ("--host-resources", Some(v)) if !v.is_empty() => options.host_resources = Some(PathBuf::from(v)),
            ("--notify", Some(v)) if !v.is_empty() => options.notify = Some(v.clone()),
            ("--scheduling-agent", Some(v)) if !v.is_empty() => options.scheduling_agent = Some(v.clone()),
            ("--owner", Some(v)) if !v.is_empty() => options.owner = Some(v.clone()),
            ("--host-name", Some(v)) if !v.is_empty() && !v.contains('/') && v != "." && v != ".." => options.host_name = Some(v.clone()),
            ("--insecure-registry", Some(v)) if !v.is_empty() => options.insecure_registries.push(v.clone()),
            ("--question-deadline", Some(v)) if v.parse::<u64>().is_ok_and(|n| n >= 1) => deadline = v.parse::<u64>().ok(),
            // `default` needs an answer, which only a node or a policy can declare (4.3).
            ("--on-expiry", Some(v)) if v == "fail" || v == "cancelSubgraph" => on_expiry = Some(v.clone()),
            ("--gpu-probe-seconds", Some(v)) if v.parse::<u64>().is_ok_and(|n| n >= 1) => options.gpu_probe_seconds = v.parse().unwrap(),
            #[cfg(feature = "test-seams")]
            ("--test-gpu-facts", Some(v)) if !v.is_empty() => options.test_gpu_facts = Some(PathBuf::from(v)),
            #[cfg(feature = "test-seams")]
            ("--test-host-memory", Some(v)) if !v.is_empty() => options.test_host_memory = Some(PathBuf::from(v)),
            #[cfg(feature = "test-seams")]
            ("--advance-clock", Some(v)) if v.parse::<f64>().is_ok_and(|s| s.is_finite() && s >= 0.0) => {
                options.advance_clock = v.parse().ok()
            }
            // An option drome does not take is named, `--owner-policy` among them, which batch
            // fixes-20 removed: the owner's policy is the Policy `owner` of `shared` (FS-961).
            (other, _) => {
                eprintln!("drome: {other}: not an option of drome serve, or not given a value it takes");
                eprintln!("{USAGE}");
                return ExitCode::from(2);
            }
        }
    }
    // The base policy's deadline and expiry action come together, or not at all.
    match (deadline, on_expiry) {
        (Some(s), Some(on)) => options.questions = Some((s, on)),
        (None, None) => {}
        _ => {
            eprintln!("drome: --question-deadline and --on-expiry are given together or not at all
{USAGE}");
            return ExitCode::from(2);
        }
    }
    let Some(state) = state else {
        eprintln!("{USAGE}");
        return ExitCode::from(2);
    };
    let runtime = tokio::runtime::Runtime::new().expect("a runtime starts");
    match runtime.block_on(drome::serve::serve_with(state, socket, options)) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("drome: {e}");
            ExitCode::FAILURE
        }
    }
}
