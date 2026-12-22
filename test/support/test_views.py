# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/views.py's judgements, on made-up answers, before any step relies on them:
a part equal to drome's read, a status snapshot read between two of drome's, a follow of one
message per change, the CLI's commands in its usage text, and a refusal's code."""
import unittest

from support import views as vw


def node(seq, name, state):
    return {"seq": seq, "kind": "node", "body": {"node": name, "state": state}}


class PartsTest(unittest.TestCase):
    def test_an_equal_part_passes(self):
        read = {"records": [{"seq": 1}]}
        self.assertEqual(vw.part_problems("log", dict(read), read, read), [])

    def test_a_different_part_fails(self):
        self.assertTrue(vw.part_problems("result", {"state": "failed"}, {"state": "discharged"},
                                         {"state": "discharged"}))

    def test_a_snapshot_read_between_passes(self):
        lo = {"job": "j", "seq": 9, "at": "2026-10-25T10:00:00.100Z", "outcome": "discharged"}
        hi = dict(lo, at="2026-10-25T10:00:00.300Z")
        got = dict(lo, at="2026-10-25T10:00:00.200Z")
        self.assertEqual(vw.part_problems("status", got, lo, hi), [])

    def test_a_snapshot_read_outside_fails(self):
        lo = {"job": "j", "seq": 9, "at": "2026-10-25T10:00:00.100Z"}
        hi = dict(lo, at="2026-10-25T10:00:00.300Z")
        self.assertTrue(vw.part_problems("status", dict(lo, at="2026-10-25T10:00:01.000Z"), lo, hi))

    def test_a_snapshot_that_differs_but_for_at_fails(self):
        lo = {"job": "j", "seq": 9, "at": "2026-10-25T10:00:00.100Z"}
        hi = dict(lo, at="2026-10-25T10:00:00.300Z")
        self.assertTrue(vw.part_problems("status", dict(lo, seq=8, at="2026-10-25T10:00:00.200Z"), lo, hi))

    def test_only_the_status_may_differ_in_at(self):
        lo = {"at": "2026-10-25T10:00:00.100Z"}
        hi = {"at": "2026-10-25T10:00:00.300Z"}
        self.assertTrue(vw.part_problems("report", {"at": "2026-10-25T10:00:00.200Z"}, lo, hi))


class FollowTest(unittest.TestCase):
    """One message per change of a node's state, in order, each carrying its node's outcome, from a
    follow that ended once the job had an outcome (specs-5.11-v2)."""
    CHANGES = [node(5, "n1", "succeeded"), node(7, "n2", "running"), node(9, "n2", "succeeded")]

    def messages(self):
        return [{"seq": r["seq"], "node": r["body"]["node"], "state": r["body"]["state"],
                 "outcome": "success" if r["body"]["state"] == "succeeded" else None}
                for r in self.CHANGES]

    def test_one_message_per_change_passes(self):
        self.assertEqual(vw.follow_problems(self.messages(), self.CHANGES, "discharged"), [])

    def test_a_missing_message_fails(self):
        self.assertTrue(vw.follow_problems(self.messages()[1:], self.CHANGES, "discharged"))

    def test_an_extra_message_fails(self):
        extra = self.messages() + [{"seq": 10, "node": None, "state": None, "outcome": "discharged"}]
        self.assertTrue(vw.follow_problems(extra, self.CHANGES, "discharged"))

    def test_messages_out_of_order_fail(self):
        self.assertTrue(vw.follow_problems(self.messages()[::-1], self.CHANGES, "discharged"))

    def test_a_follow_that_ends_before_the_outcome_fails(self):
        self.assertTrue(vw.follow_problems(self.messages(), self.CHANGES, None))

    def test_no_change_at_all_fails(self):
        self.assertTrue(vw.follow_problems([], [], "discharged"))


class NamesTest(unittest.TestCase):
    def test_the_commands_of_a_usage_text(self):
        text = ("usage: drome [--socket <path>] <command>, the command one of:\n"
                "  drome apply <file>...\n  drome view <job> [--show <part>]\n"
                "  drome skill get <name>\n  drome endpoint-models <url>\nor drome serve --state <dir>")
        self.assertEqual(vw.usage_commands(text), {"apply", "view", "skill", "endpoint-models", "serve"})

    def test_a_refusal_names_its_code(self):
        got = {"refused": True, "code": None, "answer": {"error": "refused",
                                                         "reasons": ["not-a-person: sa"]}}
        self.assertTrue(vw.refused_with(got, "not-a-person"))
        self.assertFalse(vw.refused_with(got, "other-project"))
        self.assertEqual(vw.code_of({"body": {"error": "cancelled"}}), "cancelled")
        self.assertFalse(vw.refused_with(dict(got, refused=False), "not-a-person"))


if __name__ == "__main__":
    unittest.main()
