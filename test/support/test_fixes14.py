# SPDX-License-Identifier: Apache-2.0
"""Self-test of fixes-14's support, on its own, before any step relies on it: the Check that runs
until it is signalled and what a log holds after a cancellation (support/acceptance.py, BS-704 and
BS-705), the host's figures, a `waiting` record and a question on memory, and a unit's processes
read from /proc (support/host_memory.py, area 7.11), drome's peak memory, the bytes a unit makes
and "big", with what a request must carry of it (support/big_artifacts.py, area 7.10).

    python -m unittest discover -s test/support -t test -p test_fixes14.py -v

Nothing here needs drome. What runs a shell needs Linux's, as the units have it.
"""
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import acceptance as ac  # noqa: E402
from support import big_artifacts as ba  # noqa: E402
from support import host_memory as hm  # noqa: E402
from support import programs  # noqa: E402
from support.records import Log  # noqa: E402

LINUX = sys.platform == "linux" and shutil.which("sh")


def record(seq, kind, **body):
    return {"seq": seq, "kind": kind, "body": body}


class FakeWorld:
    def __init__(self, records):
        self.records = records

    def log(self):
        return Log(json.loads(json.dumps(self.records)))


class AfterCancellationTest(unittest.TestCase):
    BASE = [record(1, "attempt-started", attempt="a1", node="n1"),
            record(2, "emitted", attempt="a1", output="d" * 64),
            record(3, "node", node="n1", state="cancelled"),
            record(4, "attempt-ended", attempt="a1", outcome="cancelled")]

    def test_nothing_after_it_is_no_problem(self):
        w = FakeWorld(self.BASE + [record(5, "publication", node="r1", artifact="e" * 64),
                                   record(6, "node", node="n1", state="cancelled")])
        self.assertEqual(ac.after_cancellation(w, "n1", "a1"), [])

    def test_a_check_a_publication_or_another_state_after_it_is_named(self):
        for extra, word in ((record(5, "check", attempt="a1", check="c1@1", result="pass"), "check"),
                            (record(5, "check", artifact="d" * 64, check="c1@1", result="pass"), "check"),
                            (record(5, "publication", node="n1", artifact="d" * 64), "publication"),
                            (record(5, "node", node="n1", state="success"), "node")):
            with self.subTest(extra=extra):
                got = ac.after_cancellation(FakeWorld(self.BASE + [extra]), "n1", "a1")
                self.assertEqual(len(got), 1, got)
                self.assertIn(f"a {word} record follows it", got[0])

    def test_an_attempt_never_cancelled_is_said(self):
        got = ac.after_cancellation(FakeWorld(self.BASE[:3]), "n1", "a1")
        self.assertIn("no attempt-ended record", got[0])


@unittest.skipUnless(LINUX, "needs a shell and signals, as a unit has them")
class WaitsForReleaseTest(unittest.TestCase):
    def test_it_runs_until_sigusr1_and_then_passes(self):
        p = subprocess.Popen(["sh", "-c", ac.waits_for_release()], stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: p.poll() is None and p.kill())
        self.assertEqual(p.stdout.readline().strip(), "waiting for the test")
        time.sleep(1.0)
        self.assertIsNone(p.poll(), "the Check ended before it was released")
        p.send_signal(signal.SIGUSR1)
        self.assertEqual(p.wait(10), 0)
        self.assertIn(ac.RELEASED, p.stdout.read())
        p.stdout.close()


class HostMemoryTest(unittest.TestCase):
    def test_the_seams_file_is_what_the_scenario_says_and_is_replaced_whole(self):
        d = tempfile.mkdtemp(prefix="host-memory-")
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, "host-memory.json")
        doc = hm.figures(16, 2)
        self.assertEqual(doc, {"memTotalMiB": 16384, "memAvailableMiB": 2048})
        hm.write_figures(path, doc)
        hm.write_figures(path, dict(doc, memAvailableMiB=8192))
        with open(path, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"memTotalMiB": 16384, "memAvailableMiB": 8192})
        self.assertEqual(os.listdir(d), ["host-memory.json"])

    def test_a_waiting_record_on_memory(self):
        body = {"attempt": "a1", "resources": {"memoryMiB": 4096}, "free": {"memoryMiB": 2048, "gpus": []}}
        self.assertEqual(hm.waiting_problems(body, 4096, 2048), [])
        self.assertEqual(hm.waiting_problems(body, 4096), [])
        self.assertTrue(hm.waiting_problems(body, 4096, 2000))
        self.assertTrue(hm.waiting_problems(dict(body, free={"memoryMiB": 4096}), 4096))
        self.assertTrue(hm.waiting_problems(dict(body, free={"gpus": []}), 4096))
        self.assertTrue(hm.waiting_problems(dict(body, resources={"gpus": 1}), 4096))
        self.assertTrue(hm.waiting_problems({"attempt": "a1", "on": "memory"}, 4096))

    def test_the_question_past_a_wait_on_memory(self):
        q = {"question": "j2-a1-resources", "raisedBy": "resources", "addressedTo": "person",
             "names": {"resources": {"memoryMiB": 4096}, "free": {"memoryMiB": 2048}}}
        self.assertEqual(hm.question_problems(q, 4096), [])
        for change in ({"raisedBy": "stalled"}, {"addressedTo": "resolver"}, {"question": "j2-a1-q"},
                       {"names": {"resources": {"gpus": 1}, "free": {"gpus": []}}},
                       {"names": {"resources": {"memoryMiB": 4096}, "free": {"memoryMiB": 8192}}}):
            with self.subTest(change=change):
                self.assertTrue(hm.question_problems(dict(q, **change), 4096))

    def test_the_reason_of_an_ended_attempt_is_read_from_its_written_text(self):
        """BS-713: the reason is in the text the record's `text` names (OQ-22), not in its body;
        a record that holds it inline, as a drome before that build wrote it, is read there."""
        from types import SimpleNamespace

        from steps import host_memory as steps
        reason = "host-memory: the kernel killed a process of the attempt"

        class Api:
            def resolution(self, digest):
                return {"data": json.dumps({"reason": reason}).encode()} if digest == "d1" else {}

        w = SimpleNamespace(api=Api(), res={})
        context = SimpleNamespace(world=w)
        for body in ({"outcome": "failed", "text": "d1"}, {"outcome": "failed", "reason": reason}):
            with self.subTest(body=body):
                hm.state(w)["ended"] = body
                steps.reason_begins(context, "host-memory")
                with self.assertRaises(AssertionError):
                    steps.reason_begins(context, "budget")
        hm.state(w)["ended"] = {"outcome": "failed", "text": "d2"}
        with self.assertRaises(AssertionError):
            steps.reason_begins(context, "host-memory")

    def fake_proc(self, procs):
        d = tempfile.mkdtemp(prefix="proc-")
        self.addCleanup(shutil.rmtree, d, True)
        for pid, (cgroup, adj, comm) in procs.items():
            os.mkdir(os.path.join(d, str(pid)))
            for name, text in (("cgroup", f"0::{cgroup}\n"), ("oom_score_adj", f"{adj}\n"), ("comm", f"{comm}\n")):
                with open(os.path.join(d, str(pid), name), "w", encoding="utf-8") as f:
                    f.write(text)
        os.mkdir(os.path.join(d, "self"))
        return d

    def test_a_units_processes_are_those_in_its_cgroup_or_beneath_it(self):
        proc = self.fake_proc({10: ("/drome/j1-a1-program", 500, "sh"),
                               11: ("/drome/j1-a1-program/exec", -998, "sleep"),
                               12: ("/drome/j1-a1-program-2", 500, "sh"),
                               13: ("/system.slice/containerd.service", -999, "containerd-shim"),
                               14: ("/drome/j1-a2-check", 500, "sh")})
        got = hm.unit_processes("j1-a1-program", proc)
        self.assertEqual([(p["pid"], p["oom_score_adj"], p["comm"]) for p in got],
                         [(10, 500, "sh"), (11, -998, "sleep")])
        self.assertEqual(hm.unit_processes("j1-a9-program", proc), [])
        self.assertEqual(hm.own_oom_score_adj(13, proc), -999)

    def test_the_program_reports_and_sleeps(self):
        script = hm.runs("t1")
        self.assertIn("report=running", script)
        self.assertTrue(script.endswith(programs.stay(hm.rs.LONG)))


class PeakMemoryTest(unittest.TestCase):
    def test_vmhwm_is_read_in_kb(self):
        d = tempfile.mkdtemp(prefix="proc-")
        self.addCleanup(shutil.rmtree, d, True)
        os.mkdir(os.path.join(d, "42"))
        with open(os.path.join(d, "42", "status"), "w", encoding="utf-8") as f:
            f.write("Name:\tdrome\nVmPeak:\t  999999 kB\nVmHWM:\t   52340 kB\nVmRSS:\t   41000 kB\n")
        self.assertEqual(ba.peak_kb(42, d), 52340)
        with self.assertRaises(AssertionError):
            ba.peak_kb(43, d)

    @unittest.skipUnless(sys.platform == "linux", "reads /proc")
    def test_this_process_has_a_peak(self):
        self.assertGreater(ba.peak_kb(os.getpid()), 1000)

    @unittest.skipUnless(sys.platform == "linux", "prlimit")
    def test_a_limited_process_is_refused_what_is_beyond_its_headroom(self):
        """A process limited from outside goes on within its headroom, and is refused beyond it."""
        code = "\n".join(["import sys", "sys.stdin.readline()",
                          "small = bytearray(8 << 20)", "print('small', flush=True)",
                          "try:", "    big = bytearray(512 << 20)", "    print('big', flush=True)",
                          "except MemoryError:", "    print('refused', flush=True)"])
        p = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             text=True)
        self.addCleanup(lambda: p.poll() is None and p.kill())
        time.sleep(0.5)
        limit = ba.limit_growth(p.pid, headroom=128 << 20)
        self.assertGreater(limit, 128 << 20)
        out, _ = p.communicate("go\n", timeout=30)
        self.assertEqual(out.split(), ["small", "refused"])


@unittest.skipUnless(sys.platform == "linux", "flock")
class TurnTest(unittest.TestCase):
    def test_a_second_turn_waits_for_the_first(self):
        import threading
        d = tempfile.mkdtemp(prefix="turn-")
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, "turn.lock")
        first = ba.Turn(path)
        got = []
        t = threading.Thread(target=lambda: got.append(ba.Turn(path)))
        t.start()
        t.join(1.0)
        self.assertTrue(t.is_alive(), "a second turn was taken while the first was held")
        first.stop()
        first.stop()
        t.join(10)
        self.assertEqual(len(got), 1)
        got[0].stop()
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o644)


@unittest.skipUnless(LINUX, "runs what a unit runs, in a shell")
class MadeInAUnitTest(unittest.TestCase):
    """The shell that makes an artifact, at a size a test can hold: exactly the bytes it says."""

    def made(self, script):
        out = subprocess.run(["sh", "-c", script], capture_output=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout

    def test_text_of_a_size_begins_with_its_lead_and_a_prefix_of_its_own(self):
        size = 3 * ba.MIB + 7
        lead = " pass:c-weights:1 nonce:abc "
        a, b = self.made(ba.text_of_size(size, lead)), self.made(ba.text_of_size(size, lead))
        for data in (a, b):
            self.assertEqual(len(data), size)
            self.assertTrue(data.startswith(lead.encode() + b"drome-test "))
            self.assertEqual(set(data[len(lead) + ba.PREFIX_BYTES:]), {ord("a")})
        self.assertNotEqual(a, b, "two attempts would hand over the same bytes")

    def test_a_json_string_of_a_size_is_one_json_string(self):
        size = ba.MIB + 3
        data = self.made(ba.json_string_of_size(size))
        self.assertEqual(len(data), size)
        self.assertIsInstance(json.loads(data), str)

    def test_random_bytes_of_a_size(self):
        self.assertEqual(len(self.made(ba.random_of_size(ba.MIB + 1))), ba.MIB + 1)

    def test_the_weights_check_reads_the_first_bytes_alone(self):
        d = tempfile.mkdtemp(prefix="weights-")
        self.addCleanup(shutil.rmtree, d, True)
        script = ba.weights_check_script().replace("/run/drome/output", os.path.join(d, "output"))
        for text, status in ((f" pass:{ba.WEIGHTS_CHECK}:1 nonce:x " + "a" * 100000, 0),
                             (" nonce:y ", 1),
                             ("a" * 100000 + f" pass:{ba.WEIGHTS_CHECK}:1 ", 1)):
            with self.subTest(text=text[:40]):
                with open(os.path.join(d, "output"), "w", encoding="utf-8") as f:
                    f.write(text)
                self.assertEqual(subprocess.run(["sh", "-c", script], timeout=60).returncode, status)


class BigTest(unittest.TestCase):
    def test_big_is_a_json_string_of_its_size_that_never_repeats(self):
        data = ba.big_bytes(ba.MIB, "0123abcd")
        self.assertEqual(len(data), ba.MIB)
        text = json.loads(data)
        self.assertTrue(text.startswith(ba.HEAD_MARK) and text.endswith(f"{ba.TAIL_MARK}-0123abcd"))
        middle = data[4096:-4096].decode()
        seen = {middle[k:k + 32] for k in range(0, len(middle) - 32, 16)}
        self.assertEqual(len(seen), len(range(0, len(middle) - 32, 16)))

    def request(self, tool_message):
        body = {"messages": [{"role": "user", "content": "read it"},
                             {"role": "assistant", "tool_calls": [{"id": "c1", "type": "function",
                                                                   "function": {"name": "drome_read"}}]},
                             {"role": "tool", "tool_call_id": "c1", "content": tool_message}]}
        import base64
        return {"n": 2, "body": body, "raw": base64.b64encode(json.dumps(body).encode()).decode()}

    def test_what_a_request_must_carry_of_it(self):
        data = ba.big_bytes(ba.MIB, "0123abcd")
        text = data.decode()
        b = {"data": data, "digest": hashlib.sha256(data).hexdigest(), "call": "c1"}
        good = {"spilled": {"reference": b["digest"], "head": text[:4096], "tail": text[-4096:],
                            "bytes": len(data)}}
        b["request"] = self.request(json.dumps(good))
        e, s = ba.spilled_in(b)
        self.assertEqual(ba.head_tail_problems(b, e, s, 4096), [])
        for change, word in (({"head": text[:8192]}, "head"), ({"tail": text[-100:]}, "tail"),
                             ({"reference": "x"}, "reference"), ({"bytes": 5}, "bytes")):
            with self.subTest(change=list(change)):
                b["request"] = self.request(json.dumps({"spilled": dict(good["spilled"], **change)}))
                e, s = ba.spilled_in(b)
                self.assertTrue(any(word in p for p in ba.head_tail_problems(b, e, s, 4096)))
        b["request"] = self.request(text)   # the whole artifact, as a read gave it until now
        with self.assertRaises(AssertionError):
            ba.spilled_in(b)
        b["request"] = self.request(json.dumps(dict(good, more=text[5000:6000])))
        e, s = ba.spilled_in(b)
        self.assertTrue(any("between its head and tail" in p for p in ba.head_tail_problems(b, e, s, 4096)))

    def test_what_hands_over_streams_through_unit_emit(self):
        self.assertEqual(ba.hands_over("printf x", 1), f"printf x | {programs.UNIT} emit 1 | head -1; exit 0")


if __name__ == "__main__":
    unittest.main()
