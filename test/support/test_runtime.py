# SPDX-License-Identifier: Apache-2.0
"""support/runtime.py's container lookup (fixes-10 v2): every label given must match.

    cd test && python -m unittest support.test_runtime

The last test reads containerd's namespace `drome` when DROME_SELFTEST_CONTAINERD is set and it
holds a container; it writes nothing.
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import runtime  # noqa: E402


class LabelFilter(unittest.TestCase):
    def test_labels_are_one_filter_joined_by_commas(self):
        got = runtime.label_filter({"drome.job": "j1a2", "drome.role": "check"})
        self.assertEqual(got, 'labels."drome.job"==j1a2,labels."drome.role"==check')

    def test_one_label(self):
        self.assertEqual(runtime.label_filter({"drome.instance": "i9"}),
                         'labels."drome.instance"==i9')

    def test_no_label_is_no_filter(self):
        self.assertEqual(runtime.label_filter({}), "")

    def test_containers_passes_a_single_filter(self):
        with mock.patch.object(runtime, "ctr", return_value="c1\nc2\n") as ctr:
            got = runtime.containers(**{"drome.job": "j1", "drome.role": "check"})
        self.assertEqual(got, ["c1", "c2"])
        ctr.assert_called_once_with("containers", "ls", "-q",
                                    'labels."drome.job"==j1,labels."drome.role"==check')

    def test_containers_with_no_label_lists_all(self):
        with mock.patch.object(runtime, "ctr", return_value="") as ctr:
            self.assertEqual(runtime.containers(), [])
        ctr.assert_called_once_with("containers", "ls", "-q")


@unittest.skipUnless(os.environ.get("DROME_SELFTEST_CONTAINERD"), "needs containerd")
class InContainerd(unittest.TestCase):
    def test_a_label_it_lacks_excludes_a_container(self):
        """A container matched by one of its labels is not matched once a label it does not carry
        is added: containerd ANDs the terms of one filter, as it ORs separate filters."""
        try:
            ids = runtime.containers()
        except AssertionError as e:
            self.skipTest(str(e))
        labelled = [(c, runtime.container(c).get("Labels") or {}) for c in ids[:20]]
        labelled = [(c, lb) for c, lb in labelled if lb]
        if not labelled:
            self.skipTest("containerd's namespace holds no labelled container")
        cid, labels = labelled[0]
        key, value = next(iter(labels.items()))
        if not all(ch.isalnum() or ch in "-_.:/" for ch in value):
            self.skipTest(f"{cid}'s label {key} has a value a bare filter cannot name")
        self.assertIn(cid, runtime.containers(**{key: value}))
        self.assertNotIn(cid, runtime.containers(**{key: value, "drome.selftest": "absent"}))


if __name__ == "__main__":
    unittest.main()
