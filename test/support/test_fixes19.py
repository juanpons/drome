# SPDX-License-Identifier: Apache-2.0
"""Self-test of batch fixes-19's support, on its own, before any step relies on it: the containerd
namespace of a scenario's own (support/namespaces.py; BS-947, area 10.7). The batch's steps build no
manifest; mcptool's `older` is tested in doubles/test_toolserver.py.

    python -m unittest discover -s test/support -t test -p test_fixes19.py -v

Nothing here needs drome. The namespace's own test needs containerd, as on drome-ci, and runs only
with DROME_SELFTEST_CONTAINERD set.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from doubles import images  # noqa: E402
from support import namespaces  # noqa: E402
from support import plugins as pl  # noqa: E402


class Names(unittest.TestCase):
    def test_rows_are_the_first_column_without_the_header(self):
        self.assertEqual(namespaces.rows("KEY PARENT KIND\nsha256:a  Committed\nu1 sha256:a Active\n\n"),
                         ["sha256:a", "u1"])
        self.assertEqual(namespaces.rows(""), [])

    def test_what_a_check_left_is_what_was_not_there_before(self):
        before = {"containers": [], "tasks": [], "snapshots": ["layer"], "leases": []}
        self.assertEqual(namespaces.added(before, dict(before)), {})
        after = dict(before, snapshots=["layer", "unit"], leases=["l1"])
        self.assertEqual(namespaces.added(before, after), {"snapshots": ["unit"], "leases": ["l1"]})

    def test_each_has_names_of_its_own_that_do_not_hold_drome(self):
        a, b = namespaces.Namespace(), namespaces.Namespace()
        self.assertEqual(len({a.name, b.name, a.image, b.image}), 4)
        self.assertFalse([n for n in (a.name, a.image) if "drome" in n])


@unittest.skipUnless(os.environ.get("DROME_SELFTEST_CONTAINERD"), "DROME_SELFTEST_CONTAINERD is not set")
class OwnNamespace(unittest.TestCase):
    def test_an_image_is_imported_there_alone_and_the_namespace_is_removed_whole(self):
        ns = namespaces.Namespace()
        self.addCleanup(ns.stop)
        self.assertFalse(ns.exists())
        ns.remove()   # nothing yet, and nothing to do
        images.tool_image_in(ns.name, ns.image, {"older": 1}, images.tool_files(**pl.conforming_brings()))
        self.assertTrue(ns.exists())
        self.assertIn(ns.image, images.images(ns.name))
        self.assertNotIn(ns.image, images.images())
        held = ns.held()
        self.assertEqual((held["containers"], held["tasks"], held["leases"]), ([], [], []))
        # Unpacked as it is imported, so that a snapshot found after a check is the check's own.
        self.assertEqual(len(held["snapshots"]), 1)
        # What a check could leave is seen, and is no obstacle to removing the namespace.
        ns.ctr("leases", "create", "--id", "left-lease")
        ns.ctr("snapshots", "--snapshotter", namespaces.SNAPSHOTTER, "prepare", "left-snapshot",
               held["snapshots"][0])
        # From a spec, not the image: ctr would mount the image itself, which only root may.
        spec = Path(tempfile.mkdtemp(prefix="fixes19-")) / "spec.json"
        self.addCleanup(shutil.rmtree, spec.parent, True)
        spec.write_text(json.dumps({"ociVersion": "1.0.2", "process": {"args": ["/bin/sh"], "cwd": "/"},
                                    "root": {"path": "rootfs"}}), encoding="utf-8")
        ns.ctr("containers", "create", "--config", str(spec), "left-container")
        left = namespaces.added(held, ns.held())
        self.assertEqual((left["leases"], left["containers"]), (["left-lease"], ["left-container"]))
        self.assertIn("left-snapshot", left["snapshots"])
        ns.remove()
        self.assertFalse(ns.exists())


if __name__ == "__main__":
    unittest.main()
