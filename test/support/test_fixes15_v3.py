# SPDX-License-Identifier: Apache-2.0
"""Self-test of specs-fixes-15-v3's and v4's support, on its own, before any step relies on it: a fenced
answer (area 1.18), a question's options and an errored
Check's reason (area 4.11), and a re-application's changes (area 5.27).

    python -m unittest discover -s test/support -t test -p test_fixes15_v3.py -v

Nothing here needs drome or academia. Its tests of areas 7.14's and 7.15's support went with those
areas' scenarios, withdrawn in batch academia-pin (OQ-79, choice L).
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class V4Test(unittest.TestCase):
    def test_a_fence(self):
        from support import fenced as fc
        self.assertEqual(fc.fence('{"a": 1}', "json"), '```json\n{"a": 1}\n```')
        self.assertEqual(fc.fence('{"a": 1}'), '```\n{"a": 1}\n```')
        self.assertEqual(fc.fence('{"a": 1}', "json", before="Hi."), 'Hi.\n```json\n{"a": 1}\n```')
        self.assertTrue(fc.same_digest("sha256:" + "a" * 64, "a" * 64))
        self.assertEqual(fc.digest("x"), "2d711642b726b04401627ca9fbac32f5c8530fb1903cc4db02258717921a4881")

    def test_a_questions_options_and_an_errored_checks_reason(self):
        from support import failed_question as fq
        self.assertEqual(fq.option_names(["retry", {"value": "fail"}, {"name": "x"}]), ["retry", "fail", "x"])
        text = "the check errs-writing ended in error: M-ERR-7"
        self.assertEqual(fq.reason_problems(text, fq.CHECK, ["error", "M-ERR-7"], "did not pass"), [])
        self.assertEqual(len(fq.reason_problems("its output did not pass the check errs-writing", fq.CHECK,
                                                ["error", "M-ERR-7"], "did not pass")), 2)
        self.assertIn("exit 3", fq.errs_writing("M"))

    def test_a_re_applications_changes(self):
        from support import reapply_checks as rc
        ch = {"added": [], "next": [], "checks": [{"node": "n1", "check": "c1", "from": 1, "to": 2}]}
        self.assertEqual(rc.check_change_problems(ch, "n1", "c1", 1, 2), [])
        self.assertEqual(rc.check_change_problems({"checks": [{"node": "n1", "check": "c1", "from": "c1@1",
                                                               "to": "c1@2"}]}, "n1", "c1", 1, 2), [])
        self.assertEqual(len(rc.check_change_problems(ch, "n1", "c1", 2, 3)), 1)
        self.assertEqual(len(rc.check_change_problems({}, "n1", "c1", 1, 2)), 1)
        self.assertEqual(rc.nodes_named(ch), ["n1"])
        self.assertEqual(rc.nodes_named({"added": [], "checks": []}), [])
        self.assertEqual(rc.nodes_named({"next": ["n2"]}), ["n2"])


if __name__ == "__main__":
    unittest.main()
