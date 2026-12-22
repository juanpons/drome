# SPDX-License-Identifier: Apache-2.0
"""Self-test of areas 5.13's and 5.14's judgements (support/finished.py, support/suspensions.py),
on made-up messages and records, before any step relies on them: a follow's closing message, the
detail a step names, attempts started against a suspension, a recorded new deadline, and a
suspension shown in a state."""
import unittest

from support import finished as fn
from support import suspensions as sp
from support.records import Log
from support.types import closing_text, detail

ME = "tester"


def rec(seq, kind, at="2026-10-26T10:00:00.000Z", **body):
    return {"seq": seq, "kind": kind, "at": at, "body": body}


class ClosingTest(unittest.TestCase):
    def message(self, **more):
        m = {"job": "j", "at": "2026-10-26T10:00:00.000Z", "ended": "completed", "error": None,
             "reason": None, "text": "completed"}
        m.update(more)
        return m

    def test_the_details_a_step_names(self):
        self.assertIsNone(detail("nothing"))
        self.assertEqual(detail('the error "n1: policy: " followed by the reason its result\'s failure '
                                'gives, which is not a digest'),
                         ("error", "n1: policy: ", "failure reason"))
        self.assertEqual(detail('the error "n1: policy: "'), ("error", "n1: policy: ", None))
        self.assertEqual(detail('the reason "deadline"'), ("reason", "deadline", None))
        self.assertEqual(closing_text('the text "finished with error " followed by that error'),
                         ("finished with error ", True))
        self.assertEqual(closing_text('the text "completed"'), ("completed", False))

    def test_one_message_as_named_passes(self):
        self.assertEqual(fn.closing_problems([self.message()], "completed", None, "completed"), [])
        m = self.message(ended="failed", error="n1: capability: no tools",
                         text="finished with error n1: capability: no tools")
        self.assertEqual(fn.closing_problems([m], "failed", ("error", "n1: capability: no tools"),
                                             "finished with error n1: capability: no tools"), [])
        m = self.message(ended="abandoned", reason="deadline", text="abandoned: deadline")
        self.assertEqual(fn.closing_problems([m], "abandoned", ("reason", "deadline"), "abandoned: deadline"), [])

    def test_a_failure_reason_is_words_never_a_digest(self):
        """BS-441's failed row (issue #176): the reason the result gives, read through a record's
        `text` where it gives only that; a digest is refused, never taken for words."""
        class Api:
            def __init__(self, result, texts=None):
                self.result, self.texts = result, texts or {}

            def view(self, job=None, show=None):
                return self.result

            def resolution(self, digest):
                return {"data": self.texts[digest]} if digest in self.texts else {"status": 404}

        class W:
            def __init__(self, api):
                self.api = api

        failure = {"node": "n1", "class": "policy", "reason": "the server answered 404"}
        self.assertEqual(fn.failure_reason(W(Api({"state": "failed", "failure": failure})), "j"),
                         "the server answered 404")
        digest = "a" * 64
        stored = {"node": "n1", "class": "policy", "text": digest}
        api = Api({"failure": stored}, {digest: b'{"reason": "the server answered 404"}'})
        self.assertEqual(fn.failure_reason(W(api), "j"), "the server answered 404")
        for reason in (digest, "sha256:" + digest, "", None):
            with self.subTest(reason=reason):
                with self.assertRaises(AssertionError):
                    fn.failure_reason(W(Api({"failure": dict(failure, reason=reason)})), "j")
        with self.assertRaises(AssertionError):
            fn.failure_reason(W(Api({"state": "failed", "failure": None})), "j")

    def test_none_or_two_messages_fail(self):
        self.assertTrue(fn.closing_problems([], "completed", None, "completed"))
        self.assertTrue(fn.closing_problems([self.message()] * 2, "completed", None, "completed"))

    def test_another_outcome_detail_or_text_fails(self):
        self.assertTrue(fn.closing_problems([self.message()], "cancelled", None, "completed"))
        self.assertTrue(fn.closing_problems([self.message(reason="deadline")], "completed", None, "completed"))
        self.assertTrue(fn.closing_problems([self.message()], "completed", None, "done"))
        m = self.message(ended="abandoned", reason="replaced", text="abandoned: deadline")
        self.assertTrue(fn.closing_problems([m], "abandoned", ("reason", "deadline"), "abandoned: deadline"))

    def test_a_node_message_fails(self):
        node = {"job": "j", "seq": 3, "node": "n1", "state": "running", "outcome": None}
        self.assertTrue(fn.closing_problems([node], "completed", None, "completed"))

    def test_a_spec_digest_is_of_the_spec_alone(self):
        m = fn.manifest()
        other = dict(m, metadata={"name": "s5", "version": 2})
        self.assertEqual(fn.spec_digest(m), fn.spec_digest(other))
        self.assertNotEqual(fn.spec_digest(m), fn.spec_digest(fn.manifest(budget=False)))


class AttemptsTest(unittest.TestCase):
    def log(self, *records):
        return Log([dict(r) for r in records])

    def test_none_while_suspended_and_one_after_passes(self):
        lg = self.log(rec(1, "attempt-started", node="n1"), rec(2, "suspended", by=ME),
                      rec(3, "attempt-ended", outcome="failed"), rec(4, "resumed", by=ME),
                      rec(5, "attempt-started", node="n1"))
        self.assertEqual(sp.attempts_problems(lg, "n1", earlier=1), [])

    def test_one_started_while_suspended_fails(self):
        lg = self.log(rec(1, "attempt-started", node="n1"), rec(2, "suspended", by=ME),
                      rec(3, "attempt-started", node="n1"), rec(4, "resumed", by=ME),
                      rec(5, "attempt-started", node="n1"))
        self.assertTrue(sp.attempts_problems(lg, "n1", earlier=1))

    def test_none_after_or_no_resumption_fails(self):
        lg = self.log(rec(1, "suspended", by=ME), rec(2, "resumed", by=ME))
        self.assertTrue(sp.attempts_problems(lg, "n2"))
        lg = self.log(rec(1, "suspended", by=ME), rec(2, "attempt-started", node="n2"))
        self.assertTrue(sp.attempts_problems(lg, "n2"))

    def test_no_suspension_fails_the_step(self):
        with self.assertRaises(AssertionError):
            sp.attempts_problems(self.log(rec(1, "attempt-started", node="n1")), "n1")

    def test_the_window_is_the_last_suspension(self):
        lg = self.log(rec(1, "suspended"), rec(2, "resumed"), rec(3, "suspended"), rec(4, "resumed"))
        self.assertEqual(sp.window(lg, "x"), (3, 4))
        self.assertEqual(sp.window(self.log(rec(1, "suspended")), "x"), (1, None))


class DeadlineTest(unittest.TestCase):
    def test_a_new_deadline_n_seconds_after_its_record_passes(self):
        r = rec(7, "suspended", at="2026-10-26T10:00:10.000Z", by=ME, deadline="2026-10-26T10:03:30.000Z")
        self.assertEqual(sp.deadline_problems(r, 200, ME), [])

    def test_another_deadline_or_author_fails(self):
        r = rec(7, "resumed", at="2026-10-26T10:00:40.000Z", by=ME, seconds=30,
                deadline="2026-10-26T10:01:40.000Z")
        self.assertTrue(sp.deadline_problems(r, 30, ME))
        r = rec(7, "resumed", at="2026-10-26T10:00:40.000Z", by="sa", deadline="2026-10-26T10:01:10.000Z")
        self.assertTrue(sp.deadline_problems(r, 30, ME))
        r = rec(7, "resumed", at="2026-10-26T10:00:40.000Z", by=ME, deadline=None)
        self.assertTrue(sp.deadline_problems(r, 30, ME))


class ShownTest(unittest.TestCase):
    record = rec(5, "suspended", at="2026-10-26T10:00:10.000Z", by=ME)

    def test_a_suspension_shown_with_who_and_when_passes(self):
        s = {"by": ME, "at": "2026-10-26T10:00:10.000Z"}
        self.assertEqual(sp.shown_problems({"state": "suspended", "suspended": s}, "state", ME, self.record), [])
        self.assertEqual(sp.shown_problems({"nodes": {}, "suspended": s}, "status", ME, self.record), [])

    def test_a_running_state_or_another_time_fails(self):
        s = {"by": ME, "at": "2026-10-26T10:00:10.000Z"}
        self.assertTrue(sp.shown_problems({"state": "running", "suspended": s}, "state", ME, self.record))
        s = {"by": ME, "at": "2026-10-26T10:00:11.000Z"}
        self.assertTrue(sp.shown_problems({"state": "suspended", "suspended": s}, "state", ME, self.record))
        self.assertTrue(sp.shown_problems({"state": "suspended", "suspended": None}, "state", ME, self.record))


class NoMinusTest(unittest.TestCase):
    """BS-450: the report's body as written, its waiting's `suspended` 0 with no minus sign."""

    def test_zero_as_written_passes(self):
        for body in (b'{"waiting": {"seconds": 1.5, "suspended": 0}}',
                     b'{"waiting":{"seconds":1.5,"suspended":0.0}}'):
            with self.subTest(body=body):
                self.assertEqual(sp.suspended_problems(body, 0), [])

    def test_a_minus_sign_or_another_count_fails(self):
        for body in (b'{"waiting": {"seconds": 1.5, "suspended": -0.0}}',
                     b'{"waiting": {"seconds": 1.5, "suspended": 2.0}}',
                     b'{"waiting": {"seconds": 1.5}}',
                     b'{"waiting": {"seconds": 1.5, "suspended": "0"}}',
                     b'not json'):
            with self.subTest(body=body):
                self.assertTrue(sp.suspended_problems(body, 0))


if __name__ == "__main__":
    unittest.main()
