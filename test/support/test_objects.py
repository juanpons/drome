# SPDX-License-Identifier: Apache-2.0
"""Area 5.17's support on its own, shown without drome:

    python -m unittest discover -s test/support -t test -v

The paths the API is asked with, what keeps a list's entries from holding exactly their four fields
in order, a refusal that lists no entry, and the text under a level-2 heading of SKILL.md.
"""
import unittest

from support import objects as ob
from support import skills as sk


class PathsTest(unittest.TestCase):
    def test_list_and_read(self):
        self.assertEqual(ob.list_path(), "/v0/objects")
        self.assertEqual(ob.list_path(kind="Model"), "/v0/objects?kind=Model")
        self.assertEqual(ob.list_path("Model", "pa"), "/v0/objects?kind=Model&project=pa")
        self.assertEqual(ob.list_path(project="pb"), "/v0/objects?project=pb")
        self.assertEqual(ob.read_path("Model", "tm", project="pa"), "/v0/objects/Model/tm?project=pa")
        self.assertEqual(ob.read_path("Model", "tm", 1, "pa"), "/v0/objects/Model/tm?version=1&project=pa")
        self.assertEqual(ob.read_path("Secret", "a b"), "/v0/objects/Secret/a%20b")


def entry(kind, name, project, version=1):
    return {"kind": kind, "name": name, "project": project, "version": version}


class EntriesTest(unittest.TestCase):
    def test_exactly_four_fields_in_order(self):
        good = [entry("Check", "c1", "pa"), entry("Check", "nonempty", "drome"), entry("Model", "tm", "pa", 2),
                entry("Model", "tm", "shared"), entry("Model", "tm-shared", "shared"), entry("Secret", "k", "pa")]
        self.assertEqual(ob.entry_problems(good), [])
        self.assertEqual(len(ob.entry_problems(list(reversed(good)))), 1)
        extra = [dict(good[0], spec={})] + good[1:]
        self.assertIn("does not hold exactly", ob.entry_problems(extra)[0])
        short = [{k: v for k, v in good[0].items() if k != "version"}] + good[1:]
        self.assertIn("does not hold exactly", ob.entry_problems(short)[0])

    def test_byte_order(self):
        """Compared byte by byte: an upper-case name before a lower-case one."""
        self.assertEqual(ob.entry_problems([entry("Model", "Zed", "pa"), entry("Model", "abc", "pa")]), [])
        self.assertTrue(ob.entry_problems([entry("Model", "abc", "pa"), entry("Model", "Zed", "pa")]))

    def test_find(self):
        found = [entry("Model", "tm", "pa", 2), entry("Model", "tm", "shared")]
        self.assertEqual(ob.find(found, "Model", "tm", "pa"), [found[0]])
        self.assertEqual(ob.find(found, "Check", "tm", "pa"), [])


class RefusalTest(unittest.TestCase):
    def test_refusal_with_no_entry(self):
        got = {"refused": True, "answer": {"error": "refused", "reasons": ["project-required"]}}
        self.assertEqual(ob.refusal_problems(got, "project-required")[0], [])
        self.assertEqual(len(ob.refusal_problems(got, "bad-kind")[0]), 1)
        listed = {"refused": False, "answer": {"objects": [entry("Model", "tm", "pa")]}}
        self.assertEqual(len(ob.refusal_problems(listed, "other-project")[0]), 3)


SKILL_MD = """---
name: drome-create-job
description: Makes, runs and follows a job.
---

# Creating a job

## Before it runs

Write it under `drome/jobs/`, with `costCapUsd` and `deadlineSeconds`.
Run `apply` only on the person's yes.

### A level-3 heading stays inside

## While it runs

Use as owner only when the owner has said so in chat.
"""


class UnderTest(unittest.TestCase):
    def test_text_under_a_level_2_heading(self):
        got = sk.under(SKILL_MD, "Before it runs")
        self.assertIn("Run `apply` only on the person's yes.", got)
        self.assertIn("### A level-3 heading stays inside", got)
        self.assertNotIn("Use as owner only when the owner has said so in chat.", got)
        self.assertEqual([line for line in sk.under(SKILL_MD, "While it runs") if line],
                         ["Use as owner only when the owner has said so in chat."])
        with self.assertRaises(AssertionError):
            sk.under(SKILL_MD, "A level-3 heading stays inside")
        with self.assertRaises(AssertionError):
            sk.under(SKILL_MD, "Creating a job")


if __name__ == "__main__":
    unittest.main()
