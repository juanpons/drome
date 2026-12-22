# SPDX-License-Identifier: Apache-2.0
"""Self-test of area 5.19's support (support/session_imports.py), on its own, before any step relies
on it.

    python -m unittest discover -s test/support -t test -p test_session_imports.py -v

Nothing here needs drome. One test runs a program the way the CLI step runs `drome dataset import`
and reads its peak resident memory under GNU time, and runs only where /usr/bin/time is.
"""
import hashlib
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import session_imports as si  # noqa: E402


def world(tmp):
    w = types.SimpleNamespace(proj={}, tmp=Path(tmp), drome=types.SimpleNamespace(socket=Path(tmp) / "s"))
    w.areas_built = lambda: ["5.19"]
    w.api = types.SimpleNamespace(dataset=lambda name: None)   # no drome: run() reads no versions
    return w


class AnswerTest(unittest.TestCase):
    DIGEST = hashlib.sha256(b"seed one").hexdigest()

    def test_the_api_answer(self):
        got = {"isError": False, "text": "", "json": {"digest": self.DIGEST, "dataset": "ds", "version": 1, "item": 1}}
        self.assertEqual(si.answer_problems(got, self.DIGEST, "ds", 1, 1), [])
        self.assertEqual(len(si.answer_problems(got, self.DIGEST, "ds", 2, 2)), 2)

    def test_an_error_or_no_json(self):
        self.assertEqual(len(si.answer_problems({"isError": True, "text": "x", "json": None}, self.DIGEST, "ds", 1, 1)), 1)
        self.assertEqual(len(si.answer_problems({"json": None, "text": "hello"}, self.DIGEST, "ds", None, 1)), 1)

    def test_labels(self):
        self.assertEqual(si.labels_problems(dict(si.PUBLIC)), [])
        self.assertEqual(len(si.labels_problems({"confidentiality": {"level": "private"}, "integrity": "untrusted"})), 2)
        self.assertEqual(len(si.labels_problems(None)), 1)

    def test_lines(self):
        text = '{"digest": "a"}\n\nnot json\n{"error": "x", "reasons": []}\n'
        self.assertEqual(si.json_lines(text), [{"digest": "a"}, None, {"error": "x", "reasons": []}])

    def test_sizes(self):
        self.assertEqual(si.size_of("64 MiB"), 64 << 20)
        with self.assertRaises(AssertionError):
            si.size_of("1 GiB")


class FilesTest(unittest.TestCase):
    def test_files_and_their_digests(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = world(tmp)
            p = si.random_file(w, "big.bin", (1 << 20) + 5)
            self.assertEqual(p.stat().st_size, (1 << 20) + 5)
            self.assertEqual(si.state(w)["files"]["big.bin"], hashlib.sha256(p.read_bytes()).hexdigest())
            q = si.make_file(w, "a.txt", b"a")
            self.assertEqual(si.state(w)["files"]["a.txt"], hashlib.sha256(b"a").hexdigest())
            self.assertEqual(q.parent, p.parent)

    def test_a_build_without_the_area_is_not_implemented(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = world(tmp)
            w.areas_built = lambda: []
            with self.assertRaisesRegex(AssertionError, "not implemented"):
                si.run(w, "drome dataset import ds a.txt")

    @unittest.skipUnless(os.access(si.TIME, os.X_OK), f"{si.TIME} is GNU time, on Linux")
    def test_the_peak_is_the_command_s_own_not_its_parent_s(self):
        """A parent holding 100 MiB, as behave may, does not count in the command's peak."""
        held = bytearray(100 << 20)
        for i in range(0, len(held), 4096):
            held[i] = 1
        with tempfile.TemporaryDirectory() as tmp:
            w = world(tmp)
            with mock.patch.object(si.oa, "prefix", lambda w, who: ["/bin/true"]):
                got = si.run(w, "drome dataset import ds a.txt")
        self.assertEqual(got["status"], 0)
        self.assertIsNotNone(got["peak_kib"])
        self.assertLess(got["peak_kib"], 16 * 1024)
        del held

    @unittest.skipUnless(os.access(si.TIME, os.X_OK), f"{si.TIME} is GNU time, on Linux")
    def test_run_reads_status_output_and_peak_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = world(tmp)
            script = Path(tmp) / "fake"
            script.write_text("#!/bin/sh\nshift 2\necho \"{\\\"args\\\": \\\"$*\\\"}\"\necho said >&2\nexit 1\n")
            script.chmod(0o755)
            with mock.patch.object(si.oa, "prefix", lambda w, who: [str(script)]):
                got = si.run(w, "drome dataset import nope a.txt b.txt")
            self.assertEqual(got["status"], 1)
            self.assertEqual(json.loads(got["stdout"]), {"args": "dataset import nope a.txt b.txt"})
            self.assertEqual(got["stderr"].strip(), "said")
            self.assertEqual(got["args"], ["nope", "a.txt", "b.txt"])
            self.assertTrue(0 < got["peak_kib"] < 32 * 1024)


if __name__ == "__main__":
    unittest.main()
