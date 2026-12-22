# SPDX-License-Identifier: Apache-2.0
"""Self-test of fixes-9's support in area 1.2 (support/unpack.py), before any step relies on it.

    python -m unittest discover -s test/support -t test -p test_unpack.py -v

Nothing here needs drome. One test imports an image with no unpack, prepares and labels an
extraction, runs the garbage collector and removes them again, in containerd's namespace
`drome`; it is skipped unless DROME_SELFTEST_CONTAINERD is set.
"""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import unpack as up  # noqa: E402

C1 = "sha256:" + "1" * 64
C2 = "sha256:" + "2" * 64
LISTING = (
    "KEY" + " " * 70 + "PARENT" + " " * 66 + "KIND\n"
    f"j1-a1-u4   {C1} Active\n"
    f"{C1}   Committed\n"
    f"extract-drome {C2}   {C1} Active\n"
    f"extract-1730000000000-ab12 {C2}   Active\n")


class Listing(unittest.TestCase):
    def test_keys_with_a_space_are_read_whole(self):
        got = up.parse_snapshots(LISTING)
        self.assertEqual(got, {"j1-a1-u4": (C1, "Active"), C1: ("", "Committed"),
                               f"extract-drome {C2}": (C1, "Active"),
                               f"extract-1730000000000-ab12 {C2}": ("", "Active")})

    def test_extractions_of_a_chain(self):
        got = up.parse_snapshots(LISTING)
        self.assertEqual(up.extractions_of(got, {C2}),
                         [f"extract-1730000000000-ab12 {C2}", f"extract-drome {C2}"])
        self.assertEqual(up.extractions_of(got, {C1}), [])


class Throughout(unittest.TestCase):
    def watch(self, *listings, created=("t0",)):
        w = up.Watch([C1])
        times = iter(created)
        for listing in listings:
            w.sample(listing, info_of=lambda key: {"Created": next(times)})
        return w

    def test_unpacked_once_and_kept(self):
        extracting = {f"extract-drome {C1}": ("", "Active")}
        done = {C1: ("", "Committed")}
        w = self.watch({}, extracting, done, done, done)
        self.assertEqual(w.problems({C1: {"Created": "t0"}}), [])

    def test_missing_once_unpacked(self):
        done = {C1: ("", "Committed")}
        w = self.watch(done, {}, done, created=("t0", "t1"))
        self.assertEqual(len(w.problems({C1: {"Created": "t1"}})), 1)

    def test_created_again_between_two_listings(self):
        done = {C1: ("", "Committed")}
        w = self.watch(done, done)
        self.assertEqual(len(w.problems({C1: {"Created": "t9"}})), 1)

    def test_extracted_twice(self):
        a = {f"extract-drome {C1}": ("", "Active")}
        b = {f"extract-17-ab {C1}": ("", "Active"), C1: ("", "Committed")}
        w = self.watch(a, {}, b, {C1: ("", "Committed")})
        self.assertEqual(len(w.problems({C1: {"Created": "t0"}})), 1)

    def test_not_unpacked_at_the_end(self):
        self.assertEqual(len(self.watch({}).problems({C1: None})), 1)


@unittest.skipUnless(os.environ.get("DROME_SELFTEST_CONTAINERD"), "needs containerd")
class Containerd(unittest.TestCase):
    def test_an_image_with_no_unpack_and_other_extractions(self):
        class W:
            sealed, watchers = {}, []
        w = W()
        try:
            image = up.import_unpacked_not(w)
            listing = up.snapshots()
            self.assertNotIn(image["chains"][0], listing)
            others = up.other_extractions(w)
            listing = up.snapshots()
            for key in others.values():
                self.assertIn(key, listing)
            labels = (up.info(others["another drome"]) or {}).get("Labels") or {}
            self.assertIn("drome.instance", labels)
            self.assertEqual(up.extractions_of_instance(labels["drome.instance"]),
                             [others["another drome"]])
            up.collect_garbage()
            listing = up.snapshots()
            for key in others.values():
                self.assertIn(key, listing, "an extraction the test prepared was collected")
        finally:
            for x in w.watchers:
                x.stop()
        listing = up.snapshots()
        for key in others.values():
            self.assertNotIn(key, listing)
        self.assertNotIn(image["name"], up.ctr("images", "ls", "-q").stdout.split())


if __name__ == "__main__":
    unittest.main()
