// SPDX-License-Identifier: Apache-2.0

//! Sandbox tools (ARCHITECTURE.md, "A `sandbox` tool is not MCP"): each call is one exec in the
//! attempt's sandbox unit, whose exec id is the call's id. Its input is the call's arguments, as
//! one JSON object on the exec's stdin, which drome then closes; its output is everything the
//! command writes to stdout; a non-zero exit makes the result an error, stderr kept as detail.
use std::os::unix::ffi::OsStrExt;
use std::path::Path;
use std::sync::Arc;

use serde_json::json;

use crate::Drome;
use crate::mcp::Exchange;
use crate::runner::{self, Attempt, Resolved};


fn mkfifo(path: &Path) -> std::io::Result<()> {
    let _ = std::fs::remove_file(path);
    let c = std::ffi::CString::new(path.as_os_str().as_bytes()).unwrap();
    if unsafe { libc::mkfifo(c.as_ptr(), 0o600) } != 0 {
        return Err(std::io::Error::last_os_error());
    }
    Ok(())
}

/// Opens a FIFO for reading without waiting for a writer, which the exec's shim becomes.
pub(crate) fn fifo_reader(path: &Path) -> std::io::Result<std::fs::File> {
    use std::os::unix::fs::OpenOptionsExt;
    mkfifo(path)?;
    std::fs::OpenOptions::new().read(true).custom_flags(libc::O_NONBLOCK).open(path)
}

/// A FIFO opened by `fifo_reader`, made to block: its writer is attached by now, so its end is the
/// exec's.
pub(crate) fn blocking(f: std::fs::File) -> std::io::Result<std::fs::File> {
    use std::os::fd::AsRawFd;
    let fd = f.as_raw_fd();
    unsafe {
        let flags = libc::fcntl(fd, libc::F_GETFL);
        if flags < 0 || libc::fcntl(fd, libc::F_SETFL, flags & !libc::O_NONBLOCK) < 0 {
            return Err(std::io::Error::last_os_error());
        }
    }
    Ok(f)
}

/// Reads a FIFO to its end, blocking: its writer is attached by now, so the end is the exec's.
pub(crate) fn read_to_end(f: std::fs::File) -> std::io::Result<Vec<u8>> {
    let mut f = blocking(f)?;
    let mut out = Vec::new();
    std::io::Read::read_to_end(&mut f, &mut out)?;
    Ok(out)
}

/// Runs drome's own exec `command` in the sandbox unit `unit`, with `input` on its stdin, as the
/// unit's user in its working directory: its exit status, stdout and stderr (2.6, 2.7).
pub async fn run(d: &Arc<Drome>, unit: &str, exec_id: &str, command: &[String], input: &[u8]) -> Result<(u32, Vec<u8>, Vec<u8>), String> {
    run_with(d, unit, exec_id, command, Box::new(std::io::Cursor::new(input.to_vec())), read_to_end).await
}

/// `run`, its stdin streamed from `input` and its stdout given to `out` as it comes, so that
/// neither is held whole (7.10, FS-727): what `out` made of its stdout stands for it.
pub async fn run_with<T: Send + 'static>(
    d: &Arc<Drome>,
    unit: &str,
    exec_id: &str,
    command: &[String],
    mut input: Box<dyn std::io::Read + Send>,
    out: impl FnOnce(std::fs::File) -> std::io::Result<T> + Send + 'static,
) -> Result<(u32, T, Vec<u8>), String> {
    let dir = d.state.join("units").join(unit);
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let stdin = dir.join(format!("{exec_id}.in"));
    mkfifo(&stdin).map_err(|e| format!("{}: {e}", stdin.display()))?;
    let (stdout, stderr) = (dir.join(format!("{exec_id}.out")), dir.join(format!("{exec_id}.err")));
    let out_reader = fifo_reader(&stdout).map_err(|e| format!("{}: {e}", stdout.display()))?;
    let err_reader = fifo_reader(&stderr).map_err(|e| format!("{}: {e}", stderr.display()))?;
    let mut writer = std::fs::OpenOptions::new().read(true).write(true).open(&stdin).map_err(|e| e.to_string())?;
    d.ctrd.exec(unit, exec_id, &crate::units::exec_process(command), &stdin, &stdout, &stderr).await?;
    // Read while its stdin is written, so that what it writes meanwhile cannot block it.
    let out = tokio::task::spawn_blocking(move || out(out_reader));
    let err = tokio::task::spawn_blocking(move || read_to_end(err_reader));
    tokio::task::spawn_blocking(move || std::io::copy(&mut input, &mut writer).map(|_| ()))
        .await
        .map_err(|e| e.to_string())?
        .map_err(|e| format!("writing the exec's stdin: {e}"))?;
    d.ctrd.close_stdin(unit, exec_id).await?;
    let status = d.ctrd.wait(unit, exec_id).await?;
    let out = out.await.map_err(|e| e.to_string())?.map_err(|e| format!("reading the exec's stdout: {e}"))?;
    let err = err.await.map_err(|e| e.to_string())?.map_err(|e| format!("reading the exec's stderr: {e}"))?;
    d.ctrd.delete_exec(unit, exec_id).await;
    for p in [&stdin, &stdout, &stderr] {
        let _ = std::fs::remove_file(p);
    }
    Ok((status, out, err))
}

/// Runs one call of a sandbox tool, with `input` on stdin.
pub async fn exec(d: &Arc<Drome>, a: &Arc<Attempt>, tool: &Resolved, call: &str, input: &[u8]) -> Result<Exchange, String> {
    // A VM sandbox's call runs drome's driver, its disk put in place first at a boot (1.15).
    let command = crate::vm::command_of(&tool.spec);
    let unit = runner::sandbox_unit(d, a, tool).await?;
    let arguments: serde_json::Value = serde_json::from_slice(input).unwrap_or_default();
    crate::vm::prepare(d, a, tool, &arguments).await?;
    let dir = d.state.join("units").join(&unit);
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let stdin = dir.join(format!("{call}.in"));
    mkfifo(&stdin).map_err(|e| format!("{}: {e}", stdin.display()))?;
    // Output comes back through FIFOs, not files: with file:// the shim would write stderr into
    // stdout, and a call's output is its stdout alone. They are opened before the exec exists.
    let (stdout, stderr) = (dir.join(format!("{call}.out")), dir.join(format!("{call}.err")));
    let out_reader = fifo_reader(&stdout).map_err(|e| format!("{}: {e}", stdout.display()))?;
    let err_reader = fifo_reader(&stderr).map_err(|e| format!("{}: {e}", stderr.display()))?;
    // Held open for reading and writing, the FIFO keeps what is written to it until the exec
    // reads it, whichever opens first. The shim holds the FIFO open too, so the end of input is
    // delivered by closing the exec's stdin through containerd, once all of it is written.
    let mut writer = std::fs::OpenOptions::new().read(true).write(true).open(&stdin).map_err(|e| e.to_string())?;
    // A VM sandbox given /dev/kvm opens it through its group, in every call (FS-682).
    let groups = crate::units::sandbox_groups(&a.profile, crate::vm::unit_of(d, &tool.spec).as_ref());
    d.ctrd.exec(&unit, call, &crate::units::exec_process_holding(&command, &groups), &stdin, &stdout, &stderr).await?;
    let data = input.to_vec();
    tokio::task::spawn_blocking(move || std::io::Write::write_all(&mut writer, &data))
        .await
        .map_err(|e| e.to_string())?
        .map_err(|e| format!("writing the call's arguments: {e}"))?;
    d.ctrd.close_stdin(&unit, call).await?;
    // The shim holds the writing ends from the exec's start, so each read ends when it is done.
    let out = tokio::task::spawn_blocking(move || read_to_end(out_reader));
    let err = tokio::task::spawn_blocking(move || read_to_end(err_reader));
    let status = d.ctrd.wait(&unit, call).await?;
    let out = out.await.map_err(|e| e.to_string())?.map_err(|e| format!("reading the exec's stdout: {e}"))?;
    let err = err.await.map_err(|e| e.to_string())?.map_err(|e| format!("reading the exec's stderr: {e}"))?;
    d.ctrd.delete_exec(&unit, call).await;
    if status != 0 {
        let tail = String::from_utf8_lossy(&err[err.len().saturating_sub(800)..]).into_owned();
        d.log(format!("{call}: its exec in {unit} exited {status}: {}", tail.trim()));
    }
    for p in [&stdin, &stdout, &stderr] {
        let _ = std::fs::remove_file(p);
    }
    Ok(Exchange {
        lines: vec![
            json!({"unit": unit, "exec": call, "command": command, "stdin": String::from_utf8_lossy(input)}),
            json!({"exit": status, "stdout": String::from_utf8_lossy(&out), "stderr": String::from_utf8_lossy(&err)}),
        ],
        output: out,
        is_error: status != 0,
    })
}
