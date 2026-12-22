# SPDX-License-Identifier: Apache-2.0
"""drome's process for one scenario: `drome serve --state <dir> --socket <path>`, started, stopped
at a crash point, and restarted over the same state (ARCHITECTURE.md, "Starting and restarting
drome")."""
import os
import subprocess
import time
from pathlib import Path

from support import reaper

ROOT = Path(__file__).resolve().parents[2]
START_WAIT = 60.0


def binary():
    return Path(os.environ.get("DROME_BIN") or ROOT / "code" / "target" / "debug" / "drome")


def release_binary():
    """The build that ships, without the seams (ARCHITECTURE.md, "The release build")."""
    return Path(os.environ.get("DROME_RELEASE_BIN") or ROOT / "code" / "target" / "release" / "drome")


_HELP = {}
_AREAS = {}
# The flags an area's API adds to `drome serve`, which a build of that area takes.
FLAGS = {"--notify": "4.2", "--scheduling-agent": "4.2", "--question-deadline": "4.3",
         "--on-expiry": "4.3", "--advance-clock": "4.3", "--members": "5.1",
         "--project-policy": "5.2", "--insecure-registry": "5.2", "--owner": "6.1",
         "--host-name": "6.1",
         "--host-resources": "7.3", "--test-gpu-facts": "7.6", "--gpu-probe-seconds": "7.6",
         "--test-host-memory": "7.11"}


def _key(bin):
    bin = Path(bin)
    try:
        return (str(bin), bin.stat().st_mtime)
    except OSError:
        return None


def note_areas(bin, areas):
    """What build() said the binary at `bin` has built, so that supports() knows the flags of
    those areas whatever its --help prints."""
    key = _key(bin)
    if key:
        _AREAS[key] = set(map(str, areas or []))


def supports(bin, flag):
    """Whether `drome serve` at `bin` takes `flag`: a build of the area that adds it does
    (FLAGS), as build() said once drome answered; otherwise, what its --help prints. A drome
    built before that area refuses to start with it, and the closed areas must pass against it
    as they did. False when there is no binary to ask."""
    key = _key(bin)
    if key is None:
        return False
    if FLAGS.get(flag) in _AREAS.get(key, ()):
        return True
    if key not in _HELP:
        bin = Path(bin)
        try:
            out = subprocess.run([str(bin), "serve", "--help"], capture_output=True, text=True,
                                 timeout=30, stdin=subprocess.DEVNULL)
            _HELP[key] = out.stdout + out.stderr
        except (OSError, subprocess.TimeoutExpired):
            _HELP[key] = ""
    return flag in _HELP[key]


class Drome:
    def __init__(self, state, socket, log_path, bin=None):
        self.bin = bin or binary()
        self.state, self.socket, self.log_path = state, socket, log_path
        self.proc = None
        self.log_file = None
        self.base = []   # what every scenario's drome is started with, such as its channel (4.2)
        self.extra = []  # what a scenario adds to the command, such as the host's GPUs (area 4.1)
        self.once = []   # what the next start alone adds, such as --advance-clock (area 4.3)
        self.env = {}    # what drome's process has beside the tests' own environment (area 5.2)

    def command(self):
        return [str(self.bin), "serve", "--state", str(self.state), "--socket", str(self.socket),
                *self.base, *self.extra, *self.once]

    def start(self):
        """Starts drome; raises AssertionError("drome not reachable: …") if there is no binary."""
        if not self.bin.is_file():
            raise AssertionError(f"drome not reachable: there is no binary at {self.bin}")
        if self.log_file is None:
            self.log_file = open(self.log_path, "ab")
        command = self.command()
        self.once = []
        self.log_file.write(f"\n--- {' '.join(command)}\n".encode())
        self.log_file.flush()
        self.proc = reaper.popen(command, stdout=self.log_file,
                                     stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                     env=dict(os.environ, **self.env) if self.env else None)

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def tail(self, n=20):
        try:
            lines = Path(self.log_path).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return ""
        return "\n".join(lines[-n:])

    def not_reachable(self, why):
        status = self.proc.poll() if self.proc else None
        extra = f", drome exited with status {status}" if status is not None else ""
        return AssertionError(f"drome not reachable: {why}{extra}\n{self.tail()}")

    def wait_answer(self, ask, not_reachable_error, timeout=START_WAIT):
        """Calls ask() until drome answers, and returns that first answer. Only the client's
        NotReachable is retried: any other answer, a refusal included, is the first answer."""
        deadline = time.time() + timeout
        while True:
            if not self.alive():
                raise self.not_reachable("drome stopped before its socket answered")
            try:
                return ask()
            except not_reachable_error:
                pass
            if time.time() > deadline:
                raise self.not_reachable(f"no answer on {self.socket} within {timeout:.0f} s")
            time.sleep(0.02)

    def kill(self):
        """drome killed outright, with no chance to clean up, as a crash would leave it (area
        5.1: an acknowledgement is durable). Its state is kept, for restart()."""
        if self.alive():
            self.proc.kill()
            self.wait_exit(10)

    def wait_exit(self, timeout):
        try:
            return self.proc.wait(timeout)
        except subprocess.TimeoutExpired:
            return None

    def stop(self):
        if self.alive():
            reaper.stop(self.proc, 10)  # its process group, which holds what it started too (#270)
        if self.log_file:
            self.log_file.close()
            self.log_file = None
