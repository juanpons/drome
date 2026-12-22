# SPDX-License-Identifier: Apache-2.0
"""Self-test of fixes-15's support, on its own, before any step relies on it: what BS-714 reads of an
image's programs, a Check's report and what BS-716's script says of the files academia wrote
(support/check_gpu.py, area 7.12); the clock's moves, the question about a unit's memory and what
a run-time ending's question says of it (support/unit_memory.py, area 7.13).

    python -m unittest discover -s test/support -t test -p test_fixes15.py -v

Nothing here needs drome. What runs a shell needs Linux's, as the units have it.
"""
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import unit_memory as um  # noqa: E402
from support.records import Log  # noqa: E402

LINUX = sys.platform == "linux" and shutil.which("sh")

SYCL_LDD = (0, "\tlinux-vdso.so.1 (0x00007ffd)\n\tlibsycl.so.9 => /opt/academia/venv/lib/libsycl.so.9 (0x7f)\n"
               "\tlibc.so.6 => /lib/x86_64-linux-gnu/libc.so.6 (0x7f)\n")
CPU_LDD = (0, "\tlinux-vdso.so.1 (0x00007ffd)\n\tlibc.so.6 => /lib/x86_64-linux-gnu/libc.so.6 (0x7f)\n")


class FakeApi:
    def __init__(self, texts):
        self.texts = texts

    def resolution(self, digest):
        return {"data": json.dumps(self.texts[digest])}


class FakeWorld:
    def __init__(self, records, texts=None):
        self.records = records
        self.api = FakeApi(texts or {})

    def log(self):
        return Log(json.loads(json.dumps(self.records)))


class UnitMemoryTest(unittest.TestCase):
    def test_the_clock_moves(self):
        self.assertEqual(um.moves_for(60, more=False), 7)
        self.assertEqual(um.moves_for(120, more=True), 12)
        self.assertEqual(um.moves_for(120, more=False), 13)
        with self.assertRaises(AssertionError):
            um.moves_for(65, more=False)

    def test_a_memory_question(self):
        self.assertTrue(um.is_memory_question({"question": "a7-memory"}))
        self.assertTrue(um.is_memory_question({"question": "q9", "raisedBy": "memory"}))
        self.assertFalse(um.is_memory_question({"question": "a7-resources", "raisedBy": "resources"}))

    def test_what_the_question_names(self):
        text = "t" * 64
        w = FakeWorld([{"seq": 3, "kind": "question",
                        "body": {"question": "a7-memory", "node": "t1", "raisedBy": "memory", "to": "session",
                                 "names": {"memoryMiB": 1024, "seconds": 60}, "text": text}}],
                      {text: {"needed": "the unit of t1 has stood at its memory limit of 1024 MiB for 60 s",
                              "why": "", "options": ["wait", "end"]}})
        q = {"question": "a7-memory", "open": True}
        self.assertEqual(um.question_problems(w, q, 1024, 60, ("wait", "end")), [])
        self.assertEqual(len(um.question_problems(w, q, 2048, 60, ("wait", "end"))), 1)
        self.assertEqual(len(um.question_problems(w, q, 1024, 60, ("wait", "stop"))), 1)
        self.assertEqual(um.described(w, q)["to"], "session")

    def test_options_as_objects(self):
        self.assertEqual([um.option_value(o) for o in ({"value": "wait"}, {"name": "end"}, "x")],
                         ["wait", "end", "x"])

    def test_what_a_run_time_ending_says(self):
        self.assertTrue(um.says_memory("ran past 300 s; the unit stood at its memory limit of 1024 MiB", True, 1024))
        self.assertFalse(um.says_memory("ran past 300 s; the unit's memory peaked at 3 of 1024 MiB", True, 1024))
        self.assertTrue(um.says_memory("ran past 300 s; the unit's memory peaked at 3 of 1024 MiB", False, 1024))
        self.assertFalse(um.says_memory("ran past 300 s", False, 1024))


if __name__ == "__main__":
    unittest.main()
