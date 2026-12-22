# SPDX-License-Identifier: Apache-2.0
"""Every long-lived process the test support starts — drome, the doubles, `drome mcp`, a follow —
ends when the scenario ends, or when the run that started it ends, however it ends (issue #270:
`drome serve`, tm.py and probe.py left running on drome-ci, re-parented to init).

- **`popen(command, **kw)`** starts it as `subprocess.Popen` does, and keeps it in a list of this
  process's children. It runs in a session of its own, so its process group is its own and holds
  whatever it starts in turn; and, on Linux, through util-linux's `setpriv --pdeathsig TERM`, so
  that it is sent SIGTERM the moment the thread that started it dies, even by SIGKILL. That is
  only done from the main thread, since a thread that ends would take its children with it; and
  it does not survive a setuid program such as `sudo`, which the other two ways still cover.
- **`stop(proc)`** stops one: SIGTERM to its group, SIGKILL after `grace` seconds.
- **`mark()` and `reap_since(mark)`**: the world takes a mark when a scenario begins and, at its
  teardown, stops every child started since that is still running, whatever kept or lost it (a
  double replaced under the same name, a follow never stopped).
- **`install()`**, called once by behave's `before_all` (test/environment.py): at exit, and on
  SIGTERM or SIGHUP, every child still running is stopped before the process ends as the signal
  would end it. SIGINT is behave's own: it ends the run, and the exit handler runs. A signal the
  process was started ignoring, as `nohup` ignores SIGHUP, stays ignored.
"""
import atexit
import os
import shutil
import signal
import subprocess
import sys
import threading
import time

GRACE = 10.0
SETPRIV = shutil.which("setpriv") if sys.platform.startswith("linux") else None

_children = []   # [(n, Popen)], in the order started
_count = 0
_lock = threading.Lock()
_installed = False


def wrapped(command):
    """`command`, run under setpriv --pdeathsig TERM when it can be."""
    if SETPRIV and threading.current_thread() is threading.main_thread():
        return [SETPRIV, "--pdeathsig", "TERM", "--", *map(str, command)]
    return list(command)


def popen(command, **kw):
    global _count
    if os.name == "posix":
        kw.setdefault("start_new_session", True)
    proc = subprocess.Popen(wrapped(command), **kw)
    with _lock:
        _count += 1
        _children.append((_count, proc))
    atexit_once()
    return proc


def mark():
    with _lock:
        return _count


def alive(proc):
    return proc.poll() is None


def signal_group(proc, sig):
    """`sig` to the process group `proc` leads, or to `proc` alone when it leads none."""
    try:
        if os.name == "posix" and os.getpgid(proc.pid) == proc.pid:
            os.killpg(proc.pid, sig)
            return
    except (ProcessLookupError, PermissionError, OSError):
        pass
    try:
        proc.send_signal(sig)
    except (ProcessLookupError, OSError):
        pass


def stop(proc, grace=GRACE):
    """SIGTERM to its group, SIGKILL after `grace`; its status, or None if it did not end."""
    if alive(proc):
        signal_group(proc, signal.SIGTERM)
        try:
            return proc.wait(grace)
        except subprocess.TimeoutExpired:
            signal_group(proc, getattr(signal, "SIGKILL", signal.SIGTERM))
            try:
                return proc.wait(grace)
            except subprocess.TimeoutExpired:
                return None
    forget(proc)
    return proc.returncode


def forget(proc):
    with _lock:
        _children[:] = [(n, p) for n, p in _children if p is not proc]


def reap_since(n, grace=GRACE):
    """Stops every child started after mark `n` that still runs, all at once; their pids."""
    with _lock:
        mine = [p for k, p in _children if k > n]
    running = [p for p in mine if alive(p)]
    for p in running:
        signal_group(p, signal.SIGTERM)
    deadline = time.time() + grace
    for p in running:
        try:
            p.wait(max(0.1, deadline - time.time()))
        except subprocess.TimeoutExpired:
            signal_group(p, getattr(signal, "SIGKILL", signal.SIGTERM))
            try:
                p.wait(grace)
            except subprocess.TimeoutExpired:
                pass
    with _lock:
        _children[:] = [(k, p) for k, p in _children if k <= n or alive(p)]
    return [p.pid for p in running]


def reap_all(grace=GRACE):
    return reap_since(0, grace)


_atexit = False


def atexit_once():
    global _atexit
    if not _atexit:
        _atexit = True
        atexit.register(reap_all)


def on_signal(sig, frame):
    reap_all()
    signal.signal(sig, signal.SIG_DFL)
    os.kill(os.getpid(), sig)


def install():
    """At exit, and on SIGTERM and SIGHUP, every child still running is stopped."""
    global _installed
    atexit_once()
    if _installed or threading.current_thread() is not threading.main_thread():
        return
    _installed = True
    for name in ("SIGTERM", "SIGHUP"):
        sig = getattr(signal, name, None)
        if sig is not None and signal.getsignal(sig) in (signal.SIG_DFL, None):
            signal.signal(sig, on_signal)
