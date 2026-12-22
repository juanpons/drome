# SPDX-License-Identifier: Apache-2.0
"""Self-test of fixes-12's support, on its own, before any step relies on it: BS-561's registering
program and its reading of `answered` (support/registrations.py), and BS-506's count once a job's
attempts have ended (support/finished.py, #237). Its tests of BS-562 to BS-564's support went with
area 7.5's scenarios, withdrawn in batch academia-pin (OQ-79, choice L).

    python -m unittest discover -s test/support -t test -p test_fixes12.py -v

Nothing here needs drome.
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import finished as fn  # noqa: E402
from support import registrations as rg  # noqa: E402
from support.records import Log  # noqa: E402


def record(seq, kind, **body):
    return {"seq": seq, "kind": kind, "body": body}


class AttemptsEndedTest(unittest.TestCase):
    def test_an_attempt_not_ended_is_left(self):
        log = Log([record(1, "attempt-started", attempt="a1"), record(2, "lease", attempt="a1", op="claim")])
        self.assertEqual(fn.unended(log), ["a1"])

    def test_ended_and_released_is_over(self):
        log = Log([record(1, "attempt-started", attempt="a1"), record(2, "lease", attempt="a1", op="claim"),
                   record(3, "attempt-ended", attempt="a1"), record(4, "lease", attempt="a1", op="release")])
        self.assertEqual(fn.unended(log), [])

    def test_ended_but_still_holding_a_claim_is_left(self):
        log = Log([record(1, "attempt-started", attempt="a1"), record(2, "attempt-ended", attempt="a1"),
                   record(3, "lease", attempt="a1", op="renew")])
        self.assertEqual(fn.unended(log), ["a1"])

    def test_a_lapse_is_over(self):
        log = Log([record(1, "attempt-started", attempt="a1"), record(2, "lease", attempt="a1", op="claim"),
                   record(3, "lease", attempt="a1", op="lapse"), record(4, "attempt-ended", attempt="a1")])
        self.assertEqual(fn.unended(log), [])


class AnsweredTest(unittest.TestCase):
    Q = {"question": "j1-a1-c1-q", "needed": "the owner's approval of sk-br v2", "raisedBy": "registration"}

    def read(self, answered):
        body = {"attempt": "j1-a2", "answered": answered}
        return {"status": 200, "body": body, "text": json.dumps(body)}

    def test_the_answer_and_the_question(self):
        got = self.read({"question": "the owner's approval of sk-br v2 (a registration)", "answer": "allow"})
        self.assertEqual(rg.answered_problems(got, self.Q, "allow"), [])
        got = self.read({"question": "j1-a1-c1-q", "answer": "allow"})
        self.assertEqual(rg.answered_problems(got, self.Q, "allow"), [])

    def test_none_is_not_told(self):
        self.assertEqual(len(rg.answered_problems(self.read(None), self.Q, "allow")), 1)

    def test_another_question_or_answer(self):
        got = self.read({"question": "something else", "answer": "deny"})
        self.assertEqual(len(rg.answered_problems(got, self.Q, "allow")), 2)

    def test_the_program_registers_only_without_an_answer(self):
        script = rg.told("j1", "g1")
        self.assertIn("grep -q '\"answered\" *: *{'", script)
        self.assertIn("drome_register", script)
        self.assertLess(script.index("GET /v1/attempt"), script.index("drome_register"))
        self.assertTrue(script.rstrip().endswith("exit 0"))


if __name__ == "__main__":
    unittest.main()
