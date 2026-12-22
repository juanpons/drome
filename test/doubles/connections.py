# SPDX-License-Identifier: Apache-2.0
"""The capture of BS-179 (ARCHITECTURE.md, "drome's API, from area 5.2", "For the test session"):
every outbound network connection drome's process makes, from the moment it is started under the
capture until it stops.

How. drome is started with `connect_log.c` preloaded (`env()`), a shared library built here with
the host's C compiler, as `unit` is (images.py). It records, one line each and without changing
what the call does, every connect(2) to an IPv4 or IPv6 address, every datagram sent to one, and
every name looked up, by drome's process and any process it starts (doubles/connect_log.c). Chosen
because it needs nothing beyond what drome-ci has — no root, no packet capture, no package CI does
not install — and because it sees the connection at the moment drome asks for it.

What it does not see: a connection another process makes on drome's behalf, such as containerd's
pull of an image. That one is seen where it arrives, at the registry double (doubles/registry.py),
and each of its connections is matched with the log's image-fetch record. A connection from a
unit at `full` isolation can only reach what drome offers it, which the scenarios of area 1.2 show.

A capture that sees nothing proves nothing: a drome that is not dynamically linked ignores the
preload. `entries()` is how a step tells the two apart, by asking for the connections drome must
have made, such as those to the tool it called.
"""
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

try:
    from . import sandbox
except ImportError:  # run as a script
    import sandbox

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "connect_log.c"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "drome-test"

Unavailable = sandbox.Unavailable


def library():
    """The preloaded library for this host, compiled once per version of connect_log.c."""
    source = SOURCE.read_bytes()
    out = CACHE / f"connect_log-{hashlib.sha256(source).hexdigest()[:16]}.so"
    if out.is_file():
        return out
    with sandbox.images_lock():
        if out.is_file():  # built by another scenario while this one waited for the lock
            return out
        cc = shutil.which("cc") or shutil.which("gcc")
        if not cc:
            raise Unavailable("no C compiler on this host to build the connection capture")
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp")
        r = subprocess.run([cc, "-shared", "-fPIC", "-O2", "-Wall", "-o", str(tmp), str(SOURCE),
                            "-ldl"], capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            raise Unavailable(f"compiling connect_log.c failed: {r.stderr.strip()[-2000:]}")
        tmp.replace(out)
        return out


class Capture:
    """Where the connections of one scenario's drome are written, and how they are read."""

    def __init__(self, path):
        self.path = Path(path)
        self.so = library()

    def env(self):
        """What drome's process is started with."""
        return {"LD_PRELOAD": str(self.so), "DROME_CONNECT_LOG": str(self.path)}

    def entries(self):
        """Every connection recorded so far, in order: {"at": seconds, "call": "connect" |
        "sendto" | ..., "host", "port"} for an address, {"at", "call": "resolve", "name"} for a
        name looked up."""
        try:
            lines = self.path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []
        out = []
        for line in lines:
            parts = line.split()
            if len(parts) != 3:
                continue
            at, call, what = parts
            try:
                at = float(at)
            except ValueError:
                continue
            if call == "resolve":
                out.append({"at": at, "call": call, "name": what})
                continue
            host, _, port = what.rpartition(":")
            if not port.isdigit():
                continue
            out.append({"at": at, "call": call, "host": host.strip("[]"), "port": int(port)})
        return out
