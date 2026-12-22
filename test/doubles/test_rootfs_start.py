# SPDX-License-Identifier: Apache-2.0
"""rootfs.start() on its own (area 10.8: a server of an image's own, left running by the test): the
command runs in the image until stop(), which ends it and gives its writable binds back to the
tests' user.

    DROME_SELFTEST_CONTAINERD=1 python -m unittest discover -s test/doubles -t test -v

Runs only where `ctr` reaches containerd, as on drome-ci; elsewhere it is skipped and says so.
"""
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

try:
    from . import images, rootfs
except ImportError:
    import images
    import rootfs


@unittest.skipUnless(shutil.which("ctr") and os.environ.get("DROME_SELFTEST_CONTAINERD") == "1"
                     and sys.platform == "linux" and shutil.which("cc"),
                     "set DROME_SELFTEST_CONTAINERD=1 where ctr reaches containerd")
class StartTest(unittest.TestCase):
    def setUp(self):
        self.ref = images.program_image(applets=("chown", "touch"))
        self.digest = images.images()[self.ref]
        self.work = Path(tempfile.mkdtemp(prefix="rootfs-start-"))
        self.work.chmod(0o777)
        self.addCleanup(shutil.rmtree, self.work, True)

    def started(self, script):
        s = rootfs.start(self.ref, self.digest, ["/bin/sh", "-c", script], [(str(self.work), "/work", False)])
        self.addCleanup(s.stop)
        return s

    def wait_for(self, what, ask, timeout=60):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if ask():
                return
            time.sleep(0.2)
        self.fail(f"{what} did not happen within {timeout} s")

    def test_a_command_runs_until_it_is_stopped_and_its_files_come_back(self):
        s = self.started("echo up; touch /work/made; sleep 300")
        self.wait_for("the command printing", lambda: "up" in s.output())
        self.assertTrue(s.alive())
        began = time.time()
        s.stop()
        self.assertLess(time.time() - began, 15)
        self.assertFalse(s.alive())
        self.assertIn("up", s.said)
        made = self.work / "made"
        self.assertTrue(made.is_file())
        self.assertEqual(made.stat().st_uid, os.getuid())
        made.unlink()   # the tests' user can remove what the run, as root, wrote

    def test_a_command_that_ends_by_itself_is_seen_ended_with_what_it_printed(self):
        s = self.started("echo no weights >&2; exit 3")
        self.wait_for("the command ending", lambda: not s.alive())
        self.assertEqual(s.proc.returncode, 3)
        self.assertIn("no weights", s.output())
        s.stop()
        s.stop()   # a second stop is nothing

    def test_a_command_that_ignores_sigterm_is_killed_and_its_files_still_come_back(self):
        s = self.started("trap '' TERM; echo up; touch /work/kept; while true; do sleep 1; done")
        self.wait_for("the command printing", lambda: "up" in s.output())
        s.stop(grace=3)
        self.assertFalse(s.alive())
        self.assertEqual((self.work / "kept").stat().st_uid, os.getuid())


if __name__ == "__main__":
    unittest.main()
