# SPDX-License-Identifier: Apache-2.0
"""support/reaper.py on its own (issue #270): what the test support starts ends with the scenario
and with the run, however the run ends.

    cd test && python -m unittest support.test_reaper -v

Each case starts a stand-in for a double, `sleep` under a shell that starts a second `sleep` of
its own, so that its process group holds more than the process started; and, for the run's end, a
stand-in for behave: a Python process that installs the reaper, starts one, prints the pids and
waits to be ended. Linux only, as the suite.
"""
import os
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

from support import reaper

TEST = Path(__file__).resolve().parents[1]
DOUBLE = "sleep 300 & echo $!; exec sleep 300"
RUNNER = """
import sys, time
sys.path.insert(0, {test!r})
from support import reaper
reaper.install()
p = reaper.popen(["/bin/sh", "-c", {double!r}], stdout=__import__("subprocess").PIPE, text=True)
print(p.pid, p.stdout.readline().strip(), flush=True)
time.sleep(300)
"""


def running(pid):
    """Whether `pid` is a process that has not ended (a zombie has)."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


def gone(pids, wait=15.0):
    deadline = time.time() + wait
    while time.time() < deadline:
        if not any(running(p) for p in pids):
            return True
        time.sleep(0.1)
    return False


@unittest.skipUnless(sys.platform.startswith("linux"), "process groups and setpriv are Linux's")
class ReaperTest(unittest.TestCase):
    def double(self):
        p = reaper.popen(["/bin/sh", "-c", DOUBLE], stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (reaper.stop(p, 2), p.stdout.close()))
        child = int(p.stdout.readline())
        return p, child

    def test_stop_ends_the_group(self):
        p, child = self.double()
        self.assertTrue(running(child))
        reaper.stop(p, 5)
        self.assertTrue(gone([p.pid, child]), "a process of the double's group is still running")

    def test_reap_since_ends_what_was_started_after_the_mark(self):
        before, _ = self.double()
        mark = reaper.mark()
        p, child = self.double()
        q, other = self.double()
        reaped = reaper.reap_since(mark, grace=5)
        self.assertEqual(sorted(reaped), sorted([p.pid, q.pid]))
        self.assertTrue(gone([p.pid, child, q.pid, other]))
        self.assertTrue(running(before.pid), "a process started before the mark was stopped")

    def runner(self):
        code = RUNNER.format(test=str(TEST), double=DOUBLE)
        r = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (r.poll() is None and r.kill(), r.wait(), r.stdout.close()))
        double, child = map(int, r.stdout.readline().split())
        self.assertTrue(running(double) and running(child))
        return r, [double, child]

    def test_a_runner_ended_by_sigterm_ends_its_doubles(self):
        r, pids = self.runner()
        r.send_signal(signal.SIGTERM)
        self.assertEqual(r.wait(15), -signal.SIGTERM, "the runner did not end as SIGTERM ends it")
        self.assertTrue(gone(pids), "a double outlived the runner ended by SIGTERM")

    def test_a_runner_ended_by_sighup_ends_its_doubles(self):
        r, pids = self.runner()
        r.send_signal(signal.SIGHUP)
        r.wait(15)
        self.assertTrue(gone(pids), "a double outlived the runner ended by SIGHUP")

    @unittest.skipUnless(reaper.SETPRIV, "setpriv is not on this host")
    def test_a_runner_killed_outright_takes_its_doubles_with_it(self):
        """The double itself is sent SIGTERM by the kernel; what it started is its own to stop, as
        drome stops what it started on SIGTERM. The runner's handlers cannot run."""
        r, pids = self.runner()
        r.kill()
        r.wait(15)
        self.assertTrue(gone(pids[:1]), "the double outlived the runner killed by SIGKILL")
        os.kill(pids[1], signal.SIGKILL)

    def test_a_signal_ignored_as_nohup_ignores_it_stays_ignored(self):
        old, term, installed = signal.getsignal(signal.SIGHUP), signal.getsignal(signal.SIGTERM), reaper._installed
        self.addCleanup(lambda: (signal.signal(signal.SIGHUP, old), signal.signal(signal.SIGTERM, term),
                                 setattr(reaper, "_installed", installed)))
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        reaper._installed = False
        reaper.install()
        self.assertIs(signal.getsignal(signal.SIGHUP), signal.SIG_IGN)

    def test_a_runner_that_exits_ends_its_doubles(self):
        code = RUNNER.format(test=str(TEST), double=DOUBLE).replace("time.sleep(300)", "sys.exit(0)")
        r = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        self.addCleanup(r.stdout.close)
        pids = list(map(int, r.stdout.readline().split()))
        self.assertEqual(r.wait(30), 0)
        self.assertTrue(gone(pids), "a double outlived the runner's exit")


if __name__ == "__main__":
    unittest.main()
