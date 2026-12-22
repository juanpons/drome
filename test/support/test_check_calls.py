# SPDX-License-Identifier: Apache-2.0
"""Section 12's support, on its own (tools/claude/test-session.md): every Check and every append node
its steps build is held against specs/SCHEMA.yaml, those the schema must refuse are refused by it
and the others are valid; the judge program judges answers as its Check says; and the helpers that
read a call's arguments, labels and the project's log do what their steps rely on.

    python -m unittest support.test_check_calls
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from support import append_nodes as an
from support import case_checks as cc
from support import check_calls as ck

SCHEMA = Path(__file__).resolve().parents[2] / "specs" / "SCHEMA.yaml"
IMAGE = "docker.io/drome-test/program:0123456789ab"
PROGRAM = {"image": IMAGE, "command": ["/bin/sh", "-c", "exit 0"]}


def job(*nodes, result):
    return {"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": an.JOB, "version": 1},
            "spec": {"nodes": list(nodes), "result": result, "accepts": {"checks": ["chk-accept"]},
                     "budget": {"costCapUsd": 1, "deadlineSeconds": 60}}}


TEXT_NODE = {"name": an.TEXT, "executes": "program", "program": PROGRAM, "tools": [],
             "output": {"schema": {}, "strength": "schema"}}


class Manifests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        cls.v = Draft202012Validator(schema)

    def errors(self, doc):
        return [e.message[:200] for e in self.v.iter_errors(doc)]

    def test_the_four_checks_of_the_area_are_valid(self):
        for name in (ck.C_CALL, ck.C_CALL_1, ck.C_CALL_MODEL, ck.C_CALL_PROG):
            with self.subTest(check=name):
                spec = ck.named_spec(name, image=IMAGE, marker="M-A-0123")
                self.assertEqual(self.errors(ck.manifest(name, 1, spec)), [])
                self.assertEqual((spec["call"]["tool"], spec["call"]["output"]), (ck.VERDICT, "weights"))
        self.assertEqual(ck.named_spec(ck.C_CALL)["cases"], cc.CASES)
        self.assertEqual(ck.named_spec(ck.C_CALL)["call"]["cases"], "cases")
        self.assertNotIn("cases", ck.named_spec(ck.C_CALL_1))
        self.assertNotIn("cases", ck.named_spec(ck.C_CALL_1)["call"])
        self.assertEqual(ck.named_spec(ck.C_CALL_MODEL)["judge"], {"model": "tm"})
        self.assertIn("M-A-0123", ck.named_spec(ck.C_CALL_PROG, IMAGE, "M-A-0123")["judge"]["program"]["command"][2])

    def test_each_row_a_check_is_applied_with_is_valid_or_refused_as_the_schema_says(self):
        self.assertEqual(len(ck.ROWS), 7)
        for row, (spec, valid) in ck.ROWS.items():
            with self.subTest(row=row):
                doc = ck.manifest(ck.APPLIED, 1, spec)
                self.assertEqual(self.errors(doc) == [], valid, self.errors(doc))

    def test_the_rows_hold_what_their_wordings_say(self):
        rows = {k: v[0] for k, v in ck.ROWS.items()}
        self.assertEqual(rows['whose call names "judge-tool.missing"']["call"]["tool"], "judge-tool.missing")
        both = rows['declaring runs and a call naming "judge-tool.verdict"']
        self.assertTrue("runs" in both and "call" in both)
        self.assertEqual(rows["declaring neither runs nor call"], {})
        held = rows['whose call\'s arguments hold its output argument "weights"']["call"]
        self.assertIn(held["output"], held["arguments"])
        judged = rows["declaring runs and a judge program"]
        self.assertTrue("runs" in judged and "program" in judged["judge"] and "call" not in judged)
        res = rows['whose call names "judge-tool.verdict", with resources']
        self.assertTrue("resources" in res and "judge" not in res)

    def test_a_timed_check_declares_its_limit_in_its_call(self):
        for max_run in (None, 900):
            with self.subTest(max_run=max_run):
                spec = ck.timed_spec("judge-tool.slow", max_run)
                self.assertEqual(self.errors(ck.manifest(ck.TIMED, 1, spec)), [])
                self.assertEqual(spec["call"].get("maxRunSeconds"), max_run)
                self.assertNotIn("resources", spec)

    def test_the_image_of_a_program_is_the_test_image(self):
        class W:
            @staticmethod
            def program_image():
                return IMAGE
        spec = ck.with_image(W(), ck.named_spec(ck.C_CALL_PROG))
        self.assertEqual(spec["judge"]["program"]["image"], IMAGE)
        self.assertEqual(ck.named_spec(ck.C_CALL_PROG)["judge"]["program"]["image"], "image")

    def test_the_template_judge_tool_brings_lists_its_four_calls(self):
        doc = yaml.safe_load(ck.template())
        self.assertEqual(doc["metadata"]["name"], "judge-tool")
        self.assertEqual(doc["spec"]["calls"], {c: {"class": "reads"} for c in ("verdict", "other", "slow", "flaky")})
        self.assertEqual(ck.install_spec(), {"source": {"confidentiality": {"level": "public"}, "use": [],
                                                        "integrity": "trusted"}})
        self.assertEqual(ck.install_spec(ck.PRIVATE_SOURCE)["source"]["confidentiality"],
                         {"level": "private", "principal": "p-4711"})

    def test_member_2_lists_every_tool_but_judge_tool(self):
        got = ck.member_entries(["judge-tool", "probe-reads"])
        self.assertEqual(got["member-1"], (["Job", "Model"], ["*"]))
        self.assertEqual(got["member-2"], (["Job", "Model"], ["probe-reads"]))

    def test_the_append_node_of_each_row(self):
        valid = {an.SHAPES[0]: True, an.SHAPES[1]: False, an.SHAPES[2]: True}
        for shape, ok in valid.items():
            with self.subTest(shape=shape):
                node = an.shaped(shape, an.CORPUS, an.TEXT, PROGRAM)
                doc = job(TEXT_NODE, node, result=an.APPEND)
                self.assertEqual(self.errors(doc) == [], ok, self.errors(doc))
                self.assertEqual((node["executes"], node["touches"], node["appendsTo"]),
                                 ("append", "effect", "corpus-text"))
        self.assertEqual(an.shaped(an.SHAPES[0], an.CORPUS, an.TEXT, PROGRAM)["inputs"], [{"from": "text"}])
        self.assertNotIn("inputs", an.shaped(an.SHAPES[2], an.CORPUS, an.TEXT, PROGRAM))
        self.assertIn("program", an.shaped(an.SHAPES[1], an.CORPUS, an.TEXT, PROGRAM))
        with self.assertRaises(AssertionError):
            an.shaped("reading everything", an.CORPUS, an.TEXT, PROGRAM)


class Helpers(unittest.TestCase):
    def test_the_call_a_reference_names(self):
        self.assertEqual((ck.call_of("verdict"), ck.call_of("judge-tool.slow")), ("verdict", "slow"))
        for bad in ("judge-tool.missing", "kit.verdict"):
            with self.assertRaises(AssertionError):
                ck.call_of(bad)

    def test_results_as_a_tool_answers_them(self):
        got = ck.results([(1, "pass"), (2, "fail")])
        self.assertEqual([(r["case"], r["result"]) for r in got["results"]], [(1, "pass"), (2, "fail")])
        self.assertTrue(all(r["why"] for r in got["results"]))

    def test_the_artifact_an_argument_names(self):
        d = "a" * 64
        self.assertEqual(ck.named({"weights": {"artifact": f"sha256:{d}", "bytes": 7}}, "weights"), (d, 7))
        for bad in ({"weights": d}, {"cases": {"artifact": f"sha256:{d}", "bytes": 7}}, None):
            with self.assertRaises(AssertionError):
                ck.named(bad, "weights")

    def test_labels_that_carry_a_source(self):
        private = {"confidentiality": {"level": "private", "principal": ["p-4711", "j-1"]},
                   "use": ["evaluation-only"], "integrity": "trusted"}
        self.assertTrue(ck.carries(private, ck.PRIVATE_SOURCE))
        self.assertTrue(ck.carries(dict(private, confidentiality={"level": "private", "principal": "p-4711"}),
                                   ck.PRIVATE_SOURCE))
        internal = {"confidentiality": {"level": "internal"}, "use": ["evaluation-only"], "integrity": "trusted"}
        self.assertFalse(ck.carries(internal, ck.PRIVATE_SOURCE))
        self.assertFalse(ck.carries(dict(private, confidentiality={"level": "private", "principal": ["p-1"]}),
                                    ck.PRIVATE_SOURCE))
        self.assertFalse(ck.carries(None, ck.PRIVATE_SOURCE))
        untrusted = dict(ck.PRIVATE_SOURCE, integrity="untrusted", use=["research-only"])
        self.assertFalse(ck.carries(private, untrusted))
        self.assertTrue(ck.carries(dict(private, integrity="untrusted", use=["research-only"]), untrusted))

    def test_a_call_of_the_project_s_log_that_names_its_check(self):
        entries = [
            {"id": "c1", "caller": "owner", "call": "judge-tool.verdict", "tool": "judge-tool", "outcome": "answered"},
            {"id": "c2", "check": "c-call@1", "call": "judge-tool.verdict", "tool": "judge-tool", "at": "t"},
            {"id": "c3", "caller": {"check": "c-call"}, "call": "verdict", "tool": "judge-tool"},
            {"id": "c4", "check": "c-call@1", "call": "kit.read", "tool": "kit"},
            {"id": "c5", "check": "c-other@1", "call": "judge-tool.verdict", "tool": "judge-tool"},
        ]
        self.assertEqual([e["id"] for e in ck.logged_as(entries, "c-call", "judge-tool.verdict")], ["c2", "c3"])

    def test_what_the_judge_program_says_it_read(self):
        self.assertEqual(ck.read_counts("noise\ndrome-test read 3 answers and 3 cases\n"), (3, 3))
        self.assertIsNone(ck.read_counts("it read nothing"))


@unittest.skipUnless(os.name == "posix" and shutil.which("sh"), "no POSIX shell to run the judge program in")
class JudgeProgram(unittest.TestCase):
    """The judge program, run by this host's shell over files of its own in place of /run/drome,
    with a `drome-input` of the test's that lists three cases."""

    def run_program(self, answers, last_newline=True):
        root = Path(tempfile.mkdtemp(prefix="judge-"))
        self.addCleanup(shutil.rmtree, root, True)
        text = "\n".join(json.dumps(a) for a in answers) + ("\n" if last_newline else "")
        (root / "answers.jsonl").write_text(text, encoding="utf-8")
        tool = root / "bin" / "drome-input"
        tool.parent.mkdir()
        tool.write_text("#!/bin/sh\nprintf '1 a.json %s\\n2 b.json %s\\n3 c.json %s\\n' x y z\n", encoding="utf-8")
        tool.chmod(0o755)
        script = ck.judge_program("M-A-77").replace("/run/drome/", f"{root}/")
        r = subprocess.run(["sh", "-c", script], capture_output=True, text=True, timeout=30,
                           env=dict(os.environ, PATH=f"{tool.parent}:{os.environ['PATH']}"))
        lines = [json.loads(x) for x in (root / "results.jsonl").read_text(encoding="utf-8").splitlines()]
        return r, lines

    def test_it_passes_the_answer_that_holds_the_marker_and_fails_the_others(self):
        answers = [{"case": 1, "answer": "answer 1 n M-A-77"}, {"case": 2, "answer": "answer 2 n"},
                   {"case": 3, "answer": "answer 3 n"}]
        for last_newline in (True, False):
            with self.subTest(last_newline=last_newline):
                r, lines = self.run_program(answers, last_newline)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual([(x["case"], x["result"]) for x in lines], [(1, "pass"), (2, "fail"), (3, "fail")])
                self.assertEqual(ck.read_counts(r.stderr), (3, 3))


if __name__ == "__main__":
    unittest.main()
