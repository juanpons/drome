# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/inbox.py, without drome or the answerers: what an answer of the inbox must
be, how its entries are found, and a wait that runs beside the caller."""
import threading
import time
import unittest
from unittest import mock

from support import inbox

ENTRY = {"seq": 3, "job": "job-1", "node": "n1", "question": "q-1", "offer": 7,
         "offeredAt": "2026-10-19T10:00:00.000Z", "deadline": "2026-10-20T10:00:00.000Z",
         "where": "/v0/jobs/job-1/questions/q-1"}


class World:
    class drome:
        socket = "/nowhere/api.sock"

    def __init__(self):
        self.inbox = {}


class AnswerTest(unittest.TestCase):
    def test_an_answer_with_entries(self):
        a = inbox.answer_of({"ok": {"pending": True, "items": [ENTRY]}}, "person-1")
        self.assertEqual(inbox.questions_in(a), ["q-1"])
        self.assertEqual(inbox.entries_for(a, "q-1"), [ENTRY])
        self.assertEqual(inbox.entries_for(a, "q-2"), [])
        self.assertEqual(inbox.where("job-1", "q-1"), ENTRY["where"])

    def test_a_refusal_fails(self):
        with self.assertRaisesRegex(AssertionError, "drome refused inbox\\(\\) from person-1: 404"):
            inbox.answer_of({"refused": {"status": 404, "error": "not-found", "reasons": []}},
                            "person-1")

    def test_an_answer_of_another_shape_fails(self):
        for bad in ({"items": []}, {"pending": "yes", "items": []}, {"pending": False},
                    [ENTRY], None):
            with self.subTest(answer=bad), self.assertRaisesRegex(AssertionError, "not"):
                inbox.answer_of({"ok": bad}, "person-1")

    def test_an_entry_without_what_every_entry_gives_fails(self):
        cut = {k: v for k, v in ENTRY.items() if k != "where"}
        with self.assertRaisesRegex(AssertionError, "entries without"):
            inbox.answer_of({"ok": {"pending": True, "items": [cut]}}, "person-1")

    def test_a_read_is_noted(self):
        w = World()
        with mock.patch.object(inbox.answerers, "call",
                               return_value={"ok": {"pending": False, "items": []}}) as call:
            got = inbox.read(w, "person-2", after=5)
        call.assert_called_once_with(w.drome.socket, "person-2", "inbox", after=5)
        self.assertEqual(w.inbox["reads"], [("person-2", 5, got)])


class WaitTest(unittest.TestCase):
    def test_a_wait_runs_beside_the_caller(self):
        release = threading.Event()

        def call(socket, who, method, **kwargs):
            self.assertEqual((who, method, kwargs), ("person-1", "inbox", {"after": 3, "wait": 2}))
            release.wait(5)
            return {"ok": {"pending": True, "items": [ENTRY]}, "started": 9.0, "ended": 9.5,
                    "mono_started": 1.0, "mono_ended": 2.5}
        with mock.patch.object(inbox.answerers, "call", side_effect=call):
            wait = inbox.Wait(World(), "person-1", 3, 2)
            time.sleep(0.1)
            self.assertTrue(wait.thread.is_alive())
            release.set()
            got = wait.outcome()
        self.assertEqual((got["started"], got["ended"]), (1.0, 2.5))
        self.assertEqual(inbox.questions_in(got["answer"]), ["q-1"])

    def test_a_wait_that_cannot_be_made_fails(self):
        def call(socket, who, method, **kwargs):
            raise AssertionError("not implemented: the client has no inbox()")
        with mock.patch.object(inbox.answerers, "call", side_effect=call):
            wait = inbox.Wait(World(), "person-1", None, 1)
            with self.assertRaisesRegex(AssertionError, "the client has no inbox"):
                wait.outcome()


if __name__ == "__main__":
    unittest.main()
