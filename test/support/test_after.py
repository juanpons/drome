# SPDX-License-Identifier: Apache-2.0
"""Self-test of area 5.16's judgements (support/after.py), on made-up records and receipts, before
any step relies on them: the decision before the effect starts, a node cancelled at the decision,
the job discharged only after the effect ends, and the receipt's `after`."""
import unittest

from support import after as af
from support.records import Log


def rec(seq, kind, **body):
    return {"seq": seq, "kind": kind, "at": "2026-10-28T10:00:00.000Z", "body": body}


def built_log():
    """BS-461 as area 5.16 has it: p1 published and accepted, n2 cancelled at the decision, e1
    started after it and ended success, and only then j1 discharged."""
    return Log([
        rec(1, "node", node="p1", state="running", outcome=None),
        rec(2, "node", node="n2", state="running", outcome=None),
        rec(3, "publication", node="p1", artifact="a" * 64),
        rec(4, "acceptance", result="a" * 64, decision="accepted", checks=[], judge=None, question=None),
        rec(5, "node", node="n2", state="cancelled", outcome="cancelled"),
        rec(6, "attempt-started", node="e1", attempt="e1-1"),
        rec(7, "node", node="e1", state="running", outcome=None),
        rec(8, "node", node="e1", state="success", outcome="success"),
        rec(9, "discharged", result="a" * 64),
    ])


def unbuilt_log():
    """The same before area 5.16: discharged at the decision, e1 running after it."""
    return Log([
        rec(1, "node", node="n2", state="running", outcome=None),
        rec(2, "publication", node="p1", artifact="a" * 64),
        rec(3, "acceptance", result="a" * 64, decision="accepted", checks=[], judge=None, question=None),
        rec(4, "discharged", result="a" * 64),
        rec(5, "node", node="n2", state="cancelled", outcome="cancelled"),
        rec(6, "attempt-started", node="e1", attempt="e1-1"),
        rec(7, "node", node="e1", state="success", outcome="success"),
    ])


class OrderTest(unittest.TestCase):
    def test_the_decision_before_the_effect_starts(self):
        self.assertEqual(af.order_problems(built_log(), "accepted", "e1"), [])
        late = Log([rec(1, "attempt-started", node="e1", attempt="e1-1"),
                    rec(2, "acceptance", decision="accepted")])
        self.assertTrue(af.order_problems(late, "accepted", "e1"))
        self.assertTrue(af.order_problems(Log([rec(1, "attempt-started", node="e1")]), "accepted", "e1"))
        self.assertTrue(af.order_problems(Log([rec(1, "acceptance", decision="accepted")]), "accepted", "e1"))
        self.assertTrue(af.order_problems(built_log(), "rejected", "e1"))

    def test_cancelled_at_the_decision(self):
        self.assertEqual(af.at_decision_problems(built_log(), "n2", "cancelled", 7), [])
        # cancelled only once the node after the result was let go, at seq 7
        late = Log(built_log().records[:4] + [rec(8, "node", node="n2", state="cancelled",
                                                   outcome="cancelled")])
        self.assertTrue(af.at_decision_problems(late, "n2", "cancelled", 7))
        # ended success, before the decision
        early = Log([rec(1, "node", node="n2", state="success", outcome="success"),
                     rec(2, "acceptance", decision="accepted")])
        self.assertTrue(af.at_decision_problems(early, "n2", "cancelled", 7))
        self.assertTrue(af.at_decision_problems(Log([rec(1, "acceptance", decision="accepted")]),
                                                "n2", "cancelled", 7))

    def test_discharged_only_after_the_effect(self):
        self.assertEqual(af.only_after_problems(built_log(), "discharged", "e1", "success"), [])
        self.assertTrue(af.only_after_problems(unbuilt_log(), "discharged", "e1", "success"))
        self.assertTrue(af.only_after_problems(built_log(), "discharged", "e1", "failed"))
        abandoned = Log(built_log().records[:-1] + [rec(9, "abandoned", reason="deadline")])
        self.assertTrue(af.only_after_problems(abandoned, "discharged", "e1", "success"))

    def test_the_outcome_record(self):
        self.assertEqual(af.outcome_record(built_log())["seq"], 9)
        self.assertIsNone(af.outcome_record(Log(built_log().records[:-1])))
        self.assertEqual(af.node_end(built_log(), "e1")["seq"], 8)
        self.assertIsNone(af.node_end(built_log(), "p1"))


class ReceiptTest(unittest.TestCase):
    def receipt(self, **entry):
        e = {"node": "e1", "outcome": "success", "class": None, "reason": None, "cancelledBy": None}
        e.update(entry)
        return {"subject": "a" * 64, "outcome": "accepted", "after": [e]}

    def test_each_outcome_as_named(self):
        self.assertEqual(af.entry_problems(self.receipt(), "e1", "success", log=built_log()), [])
        failed = self.receipt(outcome="failed", **{"class": "capability", "reason": "not an object"})
        self.assertEqual(af.entry_problems(failed, "e1", "failed", cls="capability", reason=True), [])
        cancelled = self.receipt(outcome="cancelled", cancelledBy="deadline")
        self.assertEqual(af.entry_problems(cancelled, "e1", "cancelled", by="deadline"), [])

    def test_what_differs_is_found(self):
        self.assertTrue(af.entry_problems({"outcome": "accepted"}, "e1", "success"))
        self.assertTrue(af.entry_problems({"after": []}, "e1", "success"))
        two = self.receipt()
        two["after"].append({"node": "n2", "outcome": "cancelled"})
        self.assertTrue(af.entry_problems(two, "e1", "success"))
        self.assertTrue(af.entry_problems(self.receipt(outcome="failed"), "e1", "success"))
        no_reason = self.receipt(outcome="failed", **{"class": "capability", "reason": ""})
        self.assertTrue(af.entry_problems(no_reason, "e1", "failed", cls="capability", reason=True))
        wrong_class = self.receipt(outcome="failed", **{"class": "policy", "reason": "r"})
        self.assertTrue(af.entry_problems(wrong_class, "e1", "failed", cls="capability", reason=True))
        by_budget = self.receipt(outcome="cancelled", cancelledBy="budget")
        self.assertTrue(af.entry_problems(by_budget, "e1", "cancelled", by="deadline"))
        stray = self.receipt(cancelledBy="deadline")
        self.assertTrue(af.entry_problems(stray, "e1", "success"))
        # the receipt says success, the log ends e1 failed
        log = Log([rec(1, "node", node="e1", state="failed", outcome="failed")])
        self.assertTrue(af.entry_problems(self.receipt(), "e1", "success", log=log))


if __name__ == "__main__":
    unittest.main()
