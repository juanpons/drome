# SPDX-License-Identifier: Apache-2.0
"""The support code's own rules, shown without drome:

    python -m unittest discover -s test/support -t test -v

Above all: only drome's refusal is an absence. A client that breaks fails the step."""
import sys
import types
import unittest

from support import client
from support.records import Log


class Refused(Exception):
    pass


class NotReachable(Exception):
    pass


def fake_drome(artifact):
    m = types.ModuleType("drome")
    m.Refused, m.NotReachable = Refused, NotReachable

    class Client:
        def __init__(self, socket):
            pass

    Client.artifact = lambda self, digest: artifact(digest)
    m.Client = Client
    return m


def raises(exc):
    def f(*_):
        raise exc
    return f


class ArtifactOrNoneTest(unittest.TestCase):
    def api(self, artifact):
        sys.modules["drome"] = fake_drome(artifact)
        self.addCleanup(sys.modules.pop, "drome", None)
        return client.Api("/sock")

    def test_a_refusal_is_an_absence(self):
        self.assertIsNone(self.api(raises(Refused("not-found"))).artifact_or_none("d"))

    def test_bytes_are_a_read(self):
        self.assertEqual(self.api(lambda d: b"x").artifact_or_none("d"), b"x")
        self.assertEqual(self.api(lambda d: b"").artifact_or_none("d"), b"")

    def test_anything_else_fails(self):
        for exc in (RuntimeError("broken"), TypeError("bad"), NotReachable("gone"), KeyError("k")):
            with self.subTest(exc=exc), self.assertRaises(AssertionError):
                self.api(raises(exc)).artifact_or_none("d")
        with self.assertRaises(AssertionError):
            self.api(lambda d: None).artifact_or_none("d")

    def test_not_found_of_the_clients_own(self):
        class NotFound(Exception):
            pass
        api = self.api(raises(NotFound("x")))
        api.drome.NotFound = NotFound
        self.assertIsNone(api.artifact_or_none("d"))

    def test_client_missing_is_not_implemented(self):
        sys.modules["drome"] = None  # import drome raises ImportError
        self.addCleanup(sys.modules.pop, "drome", None)
        with self.assertRaisesRegex(AssertionError, 'not implemented: the client "drome"'):
            client.Api("/sock")


def manifest(kind, name):
    return {"apiVersion": "drome/v0", "kind": kind, "metadata": {"name": name, "version": 1}, "spec": {}}


class ApplyAnswerTest(unittest.TestCase):
    """apply() answers {"objects": [...]}, one per manifest, in order (ARCHITECTURE.md, "Shape")."""

    def test_the_jobs_id_is_under_job(self):
        from support.world import objects
        ms = [manifest("Tool", "t"), manifest("Job", "j1")]
        got = objects({"objects": [
            {"kind": "Tool", "name": "t", "version": 1, "outcome": "registered", "reasons": []},
            {"kind": "Job", "name": "j1", "version": 1, "outcome": "admitted", "job": "job-7",
             "reasons": []}]}, ms)
        self.assertEqual(got[1]["job"], "job-7")

    def test_a_refusal_fails_with_its_reasons(self):
        from support.world import objects
        with self.assertRaisesRegex(AssertionError, "no such tool"):
            objects({"objects": [{"kind": "Job", "name": "j1", "outcome": "refused",
                                  "reasons": ["no such tool"]}]}, [manifest("Job", "j1")])

    def test_any_other_shape_fails(self):
        from support.world import objects
        ms = [manifest("Job", "j1")]
        for answer in ({"results": []}, [], {"objects": []}, {"id": "x"},
                       {"objects": [{"kind": "Job", "name": "other", "outcome": "admitted"}]}):
            with self.subTest(answer=answer), self.assertRaises(AssertionError):
                objects(answer, ms)


class LogTest(unittest.TestCase):
    def rec(self, seq, kind, **body):
        import json
        return {"seq": seq, "kind": kind, "at": "", "claim": "", "body": json.dumps(body),
                "prev": "", "hash": ""}

    def test_invariants(self):
        good = Log([self.rec(1, "intent", call="c", target={"kind": "tool", "name": "t"}),
                    self.rec(2, "catalogue", call="c"), self.rec(3, "settlement", call="c")])
        self.assertEqual(good.invariant_violations(), [])
        late = Log([self.rec(1, "settlement", call="c"), self.rec(2, "catalogue", call="c")])
        self.assertIn("FS-23", late.invariant_violations()[0])
        twice = Log([self.rec(1, "catalogue", call="c"), self.rec(2, "settlement", call="c"),
                     self.rec(3, "settlement", call="c"), self.rec(4, "catalogue", call="c")])
        found = " ".join(twice.invariant_violations())
        self.assertIn("FS-3", found)
        self.assertIn("FS-20", found)

    def test_an_invocation_counts_for_its_open_intents_and_its_key(self):
        from support.world import World
        snap = {"records": [self.rec(1, "intent", call="a", target={"kind": "tool", "name": "t"}),
                            self.rec(2, "intent", call="b", target={"kind": "tool", "name": "t"})]}
        self.assertEqual(World.attribute({"log": snap, "idempotencyKey": "k"}, "t", "tool"),
                         ["a", "b", "k"])
        self.assertEqual(World.attribute({"log": snap, "idempotencyKey": "a"}, "t", "tool"),
                         ["a", "b"])
        self.assertEqual(World.attribute({"log": {"error": "gone"}, "idempotencyKey": "k"},
                                         "t", "tool"), ["k"])
        self.assertEqual(World.attribute({"log": {"error": "gone"}}, "t", "tool"), [])

    def test_open_intents(self):
        log = Log([self.rec(1, "intent", call="a", target={"kind": "tool", "name": "t@1"}),
                   self.rec(2, "closing", call="a", outcome="interrupted"),
                   self.rec(3, "intent", call="b", target={"kind": "tool", "name": "t"}),
                   self.rec(4, "intent", call="m", target={"kind": "model", "name": "t"})])
        self.assertEqual(log.open_intents("t", "tool"), ["b"])
        self.assertEqual(log.open_intents("t", "model"), ["m"])


# --- area 1.2


class FailureClassesTest(unittest.TestCase):
    """FS-90 and FS-91, as the hook after every scenario of area 1.5 checks them."""

    rec = LogTest.rec

    def ended(self, seq, **body):
        return self.rec(seq, "attempt-ended", **dict({"attempt": "a1", "outcome": "failed",
                                                      "class": "transient",
                                                      "classSource": "structural",
                                                      "evidenceRecords": [1]}, **body))

    def test_a_failed_attempt_with_its_class_source_and_evidence(self):
        log = Log([self.rec(1, "settlement", call="c"), self.ended(2)])
        self.assertEqual(log.failure_violations(), [])

    def test_what_breaks_them(self):
        cases = [("FS-90", [self.ended(2, **{"class": "flaky"})]),
                 ("FS-90", [self.ended(2, **{"class": ["loop", "budget"]})]),
                 ("FS-91", [self.ended(2, classSource="guess")]),
                 ("FS-91", [self.ended(2, evidenceRecords=[])]),
                 ("FS-91", [self.ended(2, evidenceRecords=[9])]),
                 ("FS-90", [self.ended(2), self.ended(3)])]
        for fs, recs in cases:
            with self.subTest(fs=fs, recs=recs):
                found = Log([self.rec(1, "settlement", call="c")] + recs).failure_violations()
                self.assertTrue(found and all(f.startswith(fs) for f in found), found)

    def test_other_endings_have_no_class(self):
        log = Log([self.rec(1, "attempt-ended", attempt="a1", outcome="stalled"),
                   self.rec(2, "attempt-ended", attempt="a2", outcome="blocked")])
        self.assertEqual(log.failure_violations(), [])


class MomentTest(unittest.TestCase):
    def test_the_forms_of_a_time(self):
        from support.records import moment
        self.assertAlmostEqual(moment("2026-09-21T14:13:20.500Z"), 1790000000.5, delta=0.001)
        self.assertAlmostEqual(moment("2026-09-21T14:13:22.750Z") - moment("2026-09-21T14:13:20.500Z"),
                               2.25, delta=0.001)
        for at in ("yesterday", None, True, 1790000000.5, "2026-09-21T14:13:20.5Z",
                   "2026-09-21T14:13:20.500+00:00", "2026-09-21T14:13:20Z"):
            with self.subTest(at=at), self.assertRaises(AssertionError):
                moment(at)

@unittest.skipUnless(sys.platform == "linux", "needs a POSIX shell")
class ProgramsTest(unittest.TestCase):
    """Every script a program node or a sandbox tool runs parses as shell."""

    def test_scripts_parse(self):
        import subprocess
        from support import programs
        scripts = [programs.done(), programs.fail(), programs.stay(),
                   programs.connect("n1", "a public address", "1.1.1.1", 443),
                   programs.connect_socket("n1", "drome's tool proxy", "POST", "/v1/tool/call",
                                           '{"tool": "probe-reads", "arguments": {"q": 1}}'),
                   programs.marker("n1"), programs.token("n1"), programs.version("n1", "v0"),
                   programs.writer("n1", "f", "c"), programs.reader("n2", "f", 30),
                   programs.search("n1", "v" * 64),
                   programs.emit('{"answer": 42}'), programs.emit('"looks fine to me"', programs.stay()),
                   programs.attempts_to_publish('{"wrong": 1}', "0" * 64),
                   programs.attempts_to_publish('"looks fine to me"', "0" * 64),
                   programs.checkpointer("n1", "state.json", 7, "scratch.txt"),
                   programs.fails_transient("r"),
                   programs.emit_large("M-OUT-1", 1048576), programs.read_artifact("d" * 64),
                   programs.read_inputs(["d" * 64, "e" * 64]), programs.read_inputs([]),
                   programs.emit_by_attempt('"first"', '"second"')]
        for script in scripts:
            with self.subTest(script=script[:60]):
                out = subprocess.run(["sh", "-n", "-c", script], capture_output=True, text=True)
                self.assertEqual(out.returncode, 0, out.stderr)

    def test_the_searched_value_is_not_in_the_command(self):
        from support import programs
        value = "A" * 32 + "b" * 32
        self.assertNotIn(value, programs.search("n1", value))
        self.assertEqual(bytes(b ^ 0x55 for b in bytes.fromhex(programs.obfuscate(value))).decode(),
                         value)


    def test_an_output_is_handed_over_as_written(self):
        """The body of POST /v1/output is the text exactly, so its bytes are what the step names."""
        import shlex
        from support import programs
        for text in ('{"answer": 42}', '"looks fine to me"', '{"verdict": "pass", "evidence": []}'):
            with self.subTest(text=text):
                words = shlex.split(programs.emit(text))
                self.assertEqual(words[:4], [programs.UNIT, "POST", "/v1/output", text])
        script = programs.attempts_to_publish('{"wrong": 1}', "d" * 64)
        self.assertLess(script.index("/v1/artifacts/" + "d" * 64), script.index("/v1/output"))
        self.assertIn('"arguments": {"wrong": 1}', script)

    def test_a_large_output_is_the_bytes_the_test_computes(self):
        """emit_large, run against a stand-in for `unit` that keeps the body it reads on stdin:
        exactly large_output's bytes, of the size asked, and none of it on a command line."""
        import os
        import subprocess
        import tempfile
        from support import programs
        tmp = tempfile.mkdtemp(prefix="large-")
        self.addCleanup(__import__("shutil").rmtree, tmp, True)
        stub = os.path.join(tmp, "unit")
        with open(stub, "w", encoding="utf-8", newline="\n") as f:
            f.write('#!/bin/sh\n[ "$3" = - ] && cat > "$OUT"; echo "HTTP/1.1 200 OK"\n')
        os.chmod(stub, 0o755)
        for size in (1048576, 100):
            with self.subTest(size=size):
                out = os.path.join(tmp, f"out-{size}")
                script = programs.emit_large("M-OUT-x1", size)
                self.assertLess(len(script), 1024)
                r = subprocess.run(["sh", "-c", script.replace(programs.UNIT, stub)],
                                   capture_output=True, text=True, env=dict(os.environ, OUT=out))
                self.assertEqual((r.returncode, r.stdout), (0, "HTTP/1.1 200 OK\n"), r.stderr)
                with open(out, "rb") as f:
                    data = f.read()
                self.assertEqual(len(data), size)
                self.assertEqual(data, programs.large_output("M-OUT-x1", size))
        with self.assertRaises(ValueError):
            programs.large_output("M-OUT-x1", 5)

    def test_a_producer_tells_its_attempts_apart(self):
        """emit_by_attempt hands over the first text while REPORTER answers "first", and the
        later one once it answers "later"."""
        import os
        import subprocess
        import tempfile
        from support import programs
        tmp = tempfile.mkdtemp(prefix="attempts-")
        self.addCleanup(__import__("shutil").rmtree, tmp, True)
        stub = os.path.join(tmp, "unit")
        with open(stub, "w", encoding="utf-8", newline="\n") as f:
            f.write('#!/bin/sh\ncase "$1" in\n'
                    'call) printf "HTTP/1.1 200 OK\\n\\n{\\"content\\": \\"%s\\"}\\n" "$ANSWER";;\n'
                    'POST) printf %s "$3" > "$OUT"; echo "HTTP/1.1 200 OK";;\n'
                    'esac\n')
        os.chmod(stub, 0o755)
        script = programs.emit_by_attempt('"first"', '"second"').replace(programs.UNIT, stub)
        for answer, want in (("first", '"first"'), ("later", '"second"')):
            with self.subTest(answer=answer):
                out = os.path.join(tmp, answer)
                r = subprocess.run(["sh", "-c", script], capture_output=True, text=True,
                                   env=dict(os.environ, OUT=out, ANSWER=answer))
                self.assertEqual(r.returncode, 0, r.stderr)
                with open(out) as f:
                    self.assertEqual(f.read(), want)

    def test_a_checkpoint_carries_from_one_run_to_the_next(self):
        """BS-68's program, run twice against a stand-in for `unit` that keeps the checkpoint
        as drome would: the first run writes it and fails transient; the second reads it back,
        reports it, and hands over its output."""
        import json
        import os
        import subprocess
        import tempfile
        from support import programs
        tmp = tempfile.mkdtemp(prefix="checkpoint-")
        self.addCleanup(__import__("shutil").rmtree, tmp, True)
        other = f"scratch-{programs.nonce()}.txt"
        shared = [f"/tmp/{other}", f"/var/tmp/{other}"]  # a unit's are its own; this host's are not

        def clean():
            for x in shared:
                if os.path.exists(x):
                    os.remove(x)
        self.addCleanup(clean)
        stub = os.path.join(tmp, "unit")
        with open(stub, "w", encoding="utf-8", newline="\n") as f:
            f.write('#!/bin/sh\nS="$STATE"\ncase "$1 $2" in\n'
                    '"GET /v1/checkpoint") if [ -f "$S/cp" ]; then printf "HTTP/1.1 200 OK\\n\\n"; '
                    'cat "$S/cp"; echo; else printf "HTTP/1.1 404 Not Found\\n\\n{}\\n"; fi;;\n'
                    '"PUT /v1/checkpoint") printf %s "$3" > "$S/cp"; printf "HTTP/1.1 200 OK\\n\\n{}\\n";;\n'
                    '"POST /v1/tool/call") echo "$3" >> "$S/calls"; printf "HTTP/1.1 200 OK\\n\\n{}\\n";;\n'
                    '"POST /v1/output") echo "$3" > "$S/output"; printf "HTTP/1.1 200 OK\\n\\n{}\\n";;\n'
                    'call*) shift; printf "%s|" "$@" >> "$S/reports"; echo >> "$S/reports";;\n'
                    'esac\n')
        os.chmod(stub, 0o755)
        script = programs.checkpointer("n1", "state.json", 7, other).replace(programs.UNIT, stub)

        def run(unit_dir):
            os.makedirs(unit_dir)
            return subprocess.run(["sh", "-c", script], cwd=unit_dir, capture_output=True, text=True,
                                  env=dict(os.environ, STATE=tmp, HOME=unit_dir, PWD=unit_dir))
        first = run(os.path.join(tmp, "a1"))
        self.assertEqual(first.returncode, 1, first.stderr)
        with open(os.path.join(tmp, "cp")) as f:
            self.assertEqual(f.read(), '{"counter": 7}')
        with open(os.path.join(tmp, "calls")) as f:
            self.assertEqual(json.loads(f.read())["arguments"]["class"], "transient")
        self.assertTrue(any(os.path.exists(x) for x in shared))
        clean()
        second = run(os.path.join(tmp, "a2"))
        self.assertEqual(second.returncode, 0, second.stderr)
        with open(os.path.join(tmp, "reports")) as f:
            reports = [dict(w.split("=", 1) for w in line.split("|") if "=" in w)
                       for line in f.read().splitlines()]
        self.assertEqual([r["report"] for r in reports], ["wrote", "checkpoint"])
        self.assertIn(" 200 ", reports[0]["put"] + " ")
        self.assertEqual((reports[1]["counter"], reports[1]["found"]), ('{"counter": 7}', ""))
        self.assertTrue(os.path.exists(os.path.join(tmp, "output")))


class KillOnEmitTest(unittest.TestCase):
    """The unit of the attempt is killed once the log shows its emission, and not before."""

    def test_killed_once_emitted(self):
        import time
        from support import contracts
        log = [{"seq": 1, "kind": "attempt-started", "body": {"attempt": "a-1", "node": "n1"}}]
        units = [{"unit": "u-1", "attempt": "a-1", "role": "program", "state": "running"}]
        killed = []

        class Client:
            def __init__(self, socket):
                pass
            view = lambda self, job=None, show="all", after=0: {"records": list(log)}  # noqa: E731
            units = lambda self, job: {"units": units}  # noqa: E731
            kill_unit = lambda self, unit: killed.append(unit)  # noqa: E731
        m = fake_drome(lambda d: b"")
        m.Client = Client
        sys.modules["drome"] = m
        try:
            watch = contracts.KillOnEmit("s", "j", lambda lg: "a-1", period=0.01)
            time.sleep(0.1)
            self.assertEqual((killed, watch.outcome), ([], None))
            log.append({"seq": 2, "kind": "emitted", "body": {"attempt": "a-1", "output": "d"}})
            watch.wait(2)
            watch.stop()
            self.assertEqual((killed, watch.outcome, watch.unit), (["u-1"], "killed", "u-1"))
        finally:
            del sys.modules["drome"]


class CallWithoutIntentTest(unittest.TestCase):
    """A call drome did not make is found by the records that name it (World.call_id)."""

    def rec(self, seq, kind, **body):
        import json
        return {"seq": seq, "kind": kind, "body": json.dumps(body)}

    def world(self, records, artifacts):
        import json
        import shutil
        import tempfile
        from support.world import Call, World
        d = tempfile.mkdtemp(prefix="world-")
        self.addCleanup(shutil.rmtree, d, True)
        class Api:
            def artifact(self, digest):
                return json.dumps(artifacts[digest]).encode()

        class Stubbed(World):
            api = Api()
        w = Stubbed(d)
        w.node_name = "n1"
        w.calls = {"c1": Call("c1", "probe-acts", {"q": 1}, 1, False),
                   "c2": Call("c2", "probe-acts", {"q": 2}, 2, False)}
        return w

    def test_by_a_question_then_by_an_intent_once_made(self):
        records = [self.rec(1, "question", question="q1", names={"call": "k1", "tool": "probe-acts",
                                                                   "arguments": "d1"}),
                   self.rec(2, "closing", call="k2", outcome="refused",
                            target={"kind": "tool", "name": "probe-acts"})]
        w = self.world(records, {"d1": {"q": 1}})
        log = Log(records)
        self.assertEqual(w.call_id("c1", log), "k1")
        self.assertEqual(w.call_id("c2", log), "k2")

    def test_other_arguments_are_another_call(self):
        records = [self.rec(1, "proposed", call="k1", tool="probe-acts", arguments="d9")]
        w = self.world(records, {"d9": {"q": 9}})
        with self.assertRaisesRegex(AssertionError, "holds no record of c1"):
            w.call_id("c1", Log(records))


class ResultsPresentTest(unittest.TestCase):
    """What BS-40 reads of each request: which delivered results it carries, and whether the
    missing ones are the oldest."""
    M = ["R1-a", "R2-b", "R3-c", "R4-d", "R5-e"]

    def test_all_present_is_nothing_pruned(self):
        from support.context import results_present
        self.assertEqual(results_present(self.M, 3, "R1-a R2-b R3-c"), ([1, 2, 3], True))

    def test_the_oldest_missing(self):
        from support.context import results_present
        self.assertEqual(results_present(self.M, 5, "R3-c R4-d R5-e"), ([3, 4, 5], True))
        self.assertEqual(results_present(self.M, 4, ""), ([], True))

    def test_a_newer_one_missing(self):
        from support.context import results_present
        self.assertEqual(results_present(self.M, 4, "R1-a R3-c R4-d"), ([1, 3, 4], False))
        self.assertEqual(results_present(self.M, 4, "R2-b R3-c"), ([2, 3], False))

    def test_a_result_not_yet_delivered_is_not_counted(self):
        from support.context import results_present
        self.assertEqual(results_present(self.M, 2, "R1-a R2-b R3-c"), ([1, 2], True))


def can_run_as(user):
    import shutil
    import subprocess
    if sys.platform != "linux" or not shutil.which("sudo"):
        return False
    try:
        client.module()
        return subprocess.run(["sudo", "-n", "-u", user, "true"], capture_output=True,
                              timeout=30).returncode == 0
    except (AssertionError, OSError, subprocess.TimeoutExpired):
        return False


class PresentedTest(unittest.TestCase):
    """support/cascade.py reads a judge's candidates the same whether each is a user message of
    its own (area 3.2 as built) or the candidates are joined into the user message before them,
    each after a blank line (area 1.10, FS-506)."""

    @staticmethod
    def head(label, attempt, digest):
        return f"drome: candidate {label}, from attempt {attempt}, {digest}; checks: chk-schema@1 pass"

    def candidates(self):
        return [(self.head(f"c{i}", f"att-{i}", f"{i}" * 64), f"output M-{i}\nline two of M-{i}")
                for i in range(1, 4)]

    def test_separate_and_joined_read_alike(self):
        from support import cascade as cs
        task = {"role": "user", "content": "drome: rank the candidates for the output of w1"}
        parts = [f"{h}\n{body}" for h, body in self.candidates()]
        separate = [{"role": "system", "content": "s"}, task] + [{"role": "user", "content": p}
                                                                 for p in parts]
        joined = [{"role": "system", "content": "s"},
                  {"role": "user", "content": "\n\n".join([task["content"]] + parts)}]
        got = [cs.presented({"body": {"messages": msgs}}) for msgs in (separate, joined)]
        self.assertEqual(got[0], got[1])
        self.assertEqual([g["label"] for g in got[1]], ["c1", "c2", "c3"])
        self.assertEqual([g["attempt"] for g in got[1]], ["att-1", "att-2", "att-3"])
        self.assertEqual([g["digest"] for g in got[1]], [f"{i}" * 64 for i in range(1, 4)])
        self.assertEqual(got[1][0]["checks"], [("chk-schema", "1", "pass")])
        for i, g in enumerate(got[1], 1):
            self.assertIn(f"M-{i}", g["text"])
            self.assertEqual([j for j in range(1, 4) if j != i and f"M-{j}" in g["text"]], [])

    def test_a_line_not_at_a_line_start_is_no_candidate(self):
        from support import cascade as cs
        text = "the task mentions drome: candidate c9, from attempt x, in passing"
        self.assertEqual(cs.presented({"body": {"messages": [{"role": "user", "content": text}]}}),
                         [])


@unittest.skipUnless(can_run_as("person-1"), "needs the client, and sudo -n -u person-1")
class AnswerersTest(unittest.TestCase):
    """An answerer's call runs the tests' own client as that user: drome sees the user's peer
    credentials, gets the client's request, and its refusal comes back as an answer."""

    def setUp(self):
        import json
        import os
        import pwd
        import socket
        import struct
        import tempfile
        import threading
        self.tmp = tempfile.mkdtemp(prefix="answerers-")
        os.chmod(self.tmp, 0o711)
        self.path = os.path.join(self.tmp, "api.sock")
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(self.path)
        os.chmod(self.path, 0o666)
        self.server.listen(4)
        self.seen = []

        def serve():
            while True:
                try:
                    conn, _ = self.server.accept()
                except OSError:
                    return
                with conn:
                    cred = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                           struct.calcsize("3i"))
                    uid = struct.unpack("3i", cred)[1]
                    data = b""
                    while b"\r\n\r\n" not in data:
                        data += conn.recv(4096)
                    head, _, body = data.partition(b"\r\n\r\n")
                    length = [int(h.split(b":")[1]) for h in head.split(b"\r\n")
                              if h.lower().startswith(b"content-length:")]
                    while length and len(body) < length[0]:
                        body += conn.recv(4096)
                    line = head.split(b"\r\n")[0].decode()
                    self.seen.append((pwd.getpwuid(uid).pw_name, line, body))
                    # answer() is response() from area 4.8, posting to .../response
                    if "/answer" in line or "/response " in line:
                        status, answer = "403 Forbidden", {"error": "not-an-answerer", "reasons": []}
                    else:
                        status, answer = "200 OK", {"job": "job-1", "nodes": {}}
                    out = json.dumps(answer).encode()
                    conn.sendall(f"HTTP/1.1 {status}\r\nContent-Type: application/json\r\n"
                                 f"Content-Length: {len(out)}\r\nConnection: close\r\n\r\n"
                                 .encode() + out)
        threading.Thread(target=serve, daemon=True).start()

    def tearDown(self):
        import shutil
        self.server.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_call_arrives_as_the_user(self):
        from support import answerers
        got = answerers.ok(self.path, "person-1", "build")
        self.assertEqual(got, {"job": "job-1", "nodes": {}})
        self.assertEqual(self.seen[-1][:2], ("person-1", "GET /v0/build HTTP/1.1"))

    def test_a_refusal_is_an_answer(self):
        from support import answerers
        got = answerers.call(self.path, "person-1", "answer", "job-1", "q-1", "allow")
        self.assertEqual(got["refused"]["status"], 403)
        self.assertEqual(got["refused"]["error"], "not-an-answerer")
        self.assertIn(b'"allow"', self.seen[-1][2])
        with self.assertRaisesRegex(AssertionError, "refused answer"):
            answerers.ok(self.path, "person-1", "answer", "job-1", "q-1", "allow")

    def test_a_call_says_when_it_ran(self):
        """The wall-clock times around the call, as the answerer's process saw them (area 4.6)."""
        import time
        from support import answerers
        before = time.time()
        got = answerers.call(self.path, "person-1", "build")
        after = time.time()
        self.assertLessEqual(before, got["started"])
        self.assertLessEqual(got["started"], got["ended"])
        self.assertLessEqual(got["ended"], after)

    def test_a_method_the_client_lacks_is_not_implemented(self):
        from support import answerers
        with self.assertRaisesRegex(AssertionError, "not implemented: the client has no nothing_here"):
            answerers.call(self.path, "person-1", "nothing_here")

    def test_only_the_tests_answerers(self):
        from support import answerers
        with self.assertRaisesRegex(AssertionError, "not an answerer"):
            answerers.call(self.path, "outsider", "build")


class StartFlagsTest(unittest.TestCase):
    """What drome is started with (support/process.py, World.base_flags), for a binary that is
    never run: a build of area 4.3 is given the base policy's question deadline and expiry
    action unless a scenario drops them, one before it is not; a flag for the next start alone
    is given once; and FS-224 is checked once area 4.3 is built."""

    def setUp(self):
        import shutil
        import tempfile
        from pathlib import Path
        from support.world import World
        self.tmp = tempfile.mkdtemp(prefix="flags-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = Path(self.tmp) / "drome"
        self.bin.write_text("not run")
        self.w = World(self.tmp)

    def built(self, *areas):
        from support.process import note_areas
        note_areas(self.bin, list(areas))

    def test_a_build_of_area_4_3_is_given_the_base_expiry(self):
        from support.world import BASE_CHANNEL, BASE_DEADLINE
        self.built("4.2", "4.3")
        self.assertEqual(self.w.base_flags(self.bin),
                         ["--notify", BASE_CHANNEL, "--question-deadline", str(BASE_DEADLINE),
                          "--on-expiry", "fail"])
        self.w.with_expiry = False
        self.assertEqual(self.w.base_flags(self.bin), ["--notify", BASE_CHANNEL])

    def test_a_build_before_area_4_3_is_given_none(self):
        from support.world import BASE_CHANNEL
        self.built("4.2")
        self.assertEqual(self.w.base_flags(self.bin), ["--notify", BASE_CHANNEL])

    def test_a_flag_for_the_next_start_is_given_once(self):
        import subprocess
        from unittest import mock
        d = self.w.drome
        d.bin = self.bin
        d.once = ["--advance-clock", "3660"]
        with mock.patch.object(subprocess, "Popen") as popen:
            d.start()
            d.start()
        first, second = (call.args[0] for call in popen.call_args_list)
        self.assertEqual(first[-2:], ["--advance-clock", "3660"])
        self.assertNotIn("--advance-clock", second)
        self.assertEqual(d.once, [])
        d.log_file.close()

    def test_fs_224_is_checked_once_area_4_3_is_built(self):
        """A question with no deadline is a violation only when build() names area 4.3."""
        w = self.w
        w.job_id = "job-1"
        w.drome.alive = lambda: True
        records = [{"kind": "question", "body": {"question": "q-1", "node": "n1", "deadline": None}},
                   {"kind": "question", "body": {"question": "q-2", "node": "n1",
                                                 "deadline": "2026-09-29T12:00:00.000Z"}}]
        w.log = lambda: types.SimpleNamespace(
            kind=lambda kind: [r for r in records if r["kind"] == kind])
        w.built = {"4.1", "4.2"}
        self.assertEqual(w.deadline_violations(), [])
        w.built = {"4.1", "4.2", "4.3"}
        got = w.deadline_violations()
        self.assertEqual(len(got), 1)
        self.assertIn("q-1", got[0])
        w.job_id = None
        self.assertEqual(w.deadline_violations(), [])


if __name__ == "__main__":
    unittest.main()


class CoverageReportTest(unittest.TestCase):
    """BS-171's Thens pass on the report ARCHITECTURE.md describes, and fail on one that misses,
    repeats or misstates an edge, or lists one the job does not have."""

    RIGHT = [{"to": "n1", "from": {"node": "p1"}, "strength": "schema"},
             {"to": "n1", "from": {"node": "p2"}, "strength": "invariants"},
             {"to": "n1", "from": {"node": "p3"}, "strength": "executable"},
             {"to": "n1", "from": {"dataset": "ds-public"}, "strength": "none"}]

    def setUp(self):
        from pathlib import Path
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import job_reports
        self.jr = job_reports

    def context(self, coverage):
        w = types.SimpleNamespace(job_name="j1", coverage_expected=dict(self.jr.PRODUCERS),
                                  dataset_inputs={"n1": ["ds-public"]},
                                  job_report={"coverage": coverage})
        return types.SimpleNamespace(world=w)

    def thens(self, coverage):
        c = self.context(coverage)
        self.jr.lists_three_edges(c)
        self.jr.lists_source_edge(c, "ds-public", "none")

    def test_the_right_report_passes(self):
        self.thens(list(self.RIGHT))
        self.thens([dict(e, to="n1@1") for e in self.RIGHT])

    def test_a_wrong_report_fails(self):
        wrong = {
            "missing": self.RIGHT[1:],
            "repeated": self.RIGHT + [self.RIGHT[0]],
            "misstated": [dict(self.RIGHT[0], strength="invariants")] + self.RIGHT[1:],
            "source not none": self.RIGHT[:3] + [dict(self.RIGHT[3], strength="schema")],
            "an edge too many": self.RIGHT + [{"to": "p1", "from": {"node": "p2"},
                                               "strength": "invariants"}],
            "a source too many": self.RIGHT + [{"to": "n1", "from": {"import": "x"},
                                                "strength": "none"}],
            "malformed": self.RIGHT + [{"to": "n1", "strength": "none"}],
        }
        for name, coverage in wrong.items():
            with self.subTest(report=name):
                with self.assertRaises(AssertionError):
                    self.thens(coverage)

    def test_no_coverage_fails(self):
        for report in (None, {}, {"coverage": None}, []):
            with self.subTest(report=report):
                c = self.context([])
                c.world.job_report = report
                with self.assertRaises(AssertionError):
                    self.jr.lists_three_edges(c)
