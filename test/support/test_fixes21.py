# SPDX-License-Identifier: Apache-2.0
"""Self-test of batch fixes-21's support, on its own, before any step relies on it: how drome's own
log is read for the deletions asked of a unit's task and for the units not removed, the folders of
the state directory, the wait for a settled count of deletions (support/removals.py), and the
removal of a scenario's own images when it ends (support/own_images.py, issue #365).

    python -m unittest discover -s test/support -t test -p test_fixes21.py -v

Nothing here needs drome or containerd. The batch builds no manifest of a new shape: BS-975's
derivation with the sandbox Tool is area 7.11's, BS-976 to BS-978's program node the Background's.
"""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import own_images  # noqa: E402
from support import removals as rm  # noqa: E402

LOG = """2026-12-08T10:00:00Z drome: listening
2026-12-08T10:00:01Z drome: test seam: deletion of the task of the unit j1-a1-u1 asked
2026-12-08T10:00:02Z drome: test seam: deletion of the task of the unit j1-a1-u10 asked
2026-12-08T10:00:03Z drome: deletion of the task of the unit j1-a1-u1 asked
2026-12-08T10:00:04Z drome: j1-a1: unit j1-a1-u1 could not be removed: ttrpc: closed
2026-12-08T10:00:05Z drome: stopping: the unit j1-a2-u1 could not be removed: ttrpc: closed
2026-12-08T10:00:06Z drome: the Check's unit j1-a3-u1 could not be removed: gone
"""


class Drome:
    def __init__(self, root):
        self.log_path = root / "drome.log"
        self.state = root / "state"
        self.live = True

    def alive(self):
        return self.live


class World:
    def __init__(self, root):
        self.drome = Drome(root)
        self.res = {}
        self.listeners = []


class LogLines(unittest.TestCase):
    def test_deletions_of_one_unit_alone(self):
        self.assertEqual(rm.deletions(LOG, "j1-a1-u1"), 2)
        self.assertEqual(rm.deletions(LOG, "j1-a1-u10"), 1)
        self.assertEqual(rm.deletions(LOG, "j1-a1-u2"), 0)

    def test_units_not_removed_in_both_forms_and_the_checks(self):
        self.assertEqual(rm.not_removed(LOG), ["j1-a1-u1", "j1-a2-u1", "j1-a3-u1"])
        self.assertEqual(rm.not_removed("drome: unit j1-a1-u1 removed\n"), [])


class StateDirectory(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.w = World(self.root)

    def test_entries_of_a_folder_and_of_one_attempt(self):
        self.assertEqual(rm.entries(self.w, "attempts"), [])   # no folder: no entry
        for name in ("j1-a1", "j1-a2"):
            (self.w.drome.state / "attempts" / name).mkdir(parents=True)
        (self.w.drome.state / "sandboxes").mkdir()
        self.assertEqual(rm.entries(self.w, "attempts"), ["j1-a1", "j1-a2"])
        self.assertEqual(rm.entries(self.w, "attempts", "j1-a2"), ["j1-a2"])
        self.assertEqual(rm.entries(self.w, "sandboxes"), [])

    def test_log_read_from_where_a_start_began(self):
        self.w.drome.log_path.write_text("before\n", encoding="utf-8")
        since = rm.log_size(self.w)
        with open(self.w.drome.log_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"{rm.EARLIER_REMOVED}: 1 units\n")
        self.assertEqual(rm.log_text(self.w, since), f"{rm.EARLIER_REMOVED}: 1 units\n")


class SettledCount(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.w = World(self.root)
        self.w.drome.log_path.write_text("", encoding="utf-8")

    def append(self, unit, after):
        def later():
            time.sleep(after)
            with open(self.w.drome.log_path, "a", encoding="utf-8", newline="\n") as f:
                f.write(f"drome: deletion of the task of the unit {unit} asked\n")
        threading.Thread(target=later, daemon=True).start()

    def test_one_too_many_is_seen(self):
        self.append("u1", 0.1)
        self.append("u1", 0.6)
        with mock.patch.object(rm, "QUIET", 1.0):
            self.assertEqual(rm.settled_deletions(self.w, "u1", 1), 2)

    def test_too_few_is_read_once_the_wait_is_over(self):
        self.append("u1", 0.1)
        with mock.patch.object(rm, "QUIET", 0.3), mock.patch.object(rm, "REMOVAL_WAIT", 1.0):
            self.assertEqual(rm.settled_deletions(self.w, "u1", 3), 1)


class OwnImages(unittest.TestCase):
    def test_removed_once_each_when_the_scenario_ends(self):
        w = World(Path(tempfile.mkdtemp()))
        self.assertEqual(own_images.remove_at_end(w, "docker.io/drome-test/mcptool:a"), "docker.io/drome-test/mcptool:a")
        own_images.remove_at_end(w, "docker.io/drome-test/mcptool:a")
        own_images.remove_at_end(w, "docker.io/drome-test/program:b")
        self.assertEqual(len(w.listeners), 1)
        removed = []
        with mock.patch.object(own_images.images, "remove", removed.append):
            w.listeners[0].stop()
        self.assertEqual(removed, ["docker.io/drome-test/mcptool:a", "docker.io/drome-test/program:b"])

    def test_a_failed_removal_stops_no_other(self):
        w = World(Path(tempfile.mkdtemp()))
        own_images.remove_at_end(w, "x:1")
        own_images.remove_at_end(w, "y:1")
        removed = []

        def remove(name):
            if name == "x:1":
                raise RuntimeError("ctr gone")
            removed.append(name)
        with mock.patch.object(own_images.images, "remove", remove):
            w.listeners[0].stop()
        self.assertEqual(removed, ["y:1"])


if __name__ == "__main__":
    unittest.main()
