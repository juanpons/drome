# SPDX-License-Identifier: Apache-2.0
"""The front door's support code on its own, shown without drome:

    python -m unittest discover -s test/support -t test -v

The clients of the CLI and of the MCP server against stand-ins (fake_surfaces.py), the
declaration with its name taken out, what a reason is taken to name, and what the tap's record of
an exchange is taken to hold.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from support import frontdoor
from support.records import sha256

FAKE = str(Path(__file__).resolve().parent / "fake_surfaces.py")
JOB = {"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": "j1", "version": 1},
       "spec": {"result": "n1"}}


def named(name):
    doc = json.loads(json.dumps(JOB))
    doc["metadata"]["name"] = name
    return doc


class DeclarationTest(unittest.TestCase):
    def test_the_digest_is_of_the_canonical_form_without_the_name(self):
        a, b = named("j1"), named("j2")
        self.assertEqual(frontdoor.digest_without_name(a), frontdoor.digest_without_name(b))
        want = sha256(b'{"apiVersion":"drome/v0","kind":"Job","metadata":{"version":1},'
                      b'"spec":{"result":"n1"}}')
        self.assertEqual(frontdoor.digest_without_name(a), want)

    def test_a_difference_beside_the_name_changes_it(self):
        other = named("j2")
        other["spec"]["result"] = "n2"
        self.assertNotEqual(frontdoor.digest_without_name(named("j1")),
                            frontdoor.digest_without_name(other))

    def test_a_declaration_with_no_name_is_refused(self):
        with self.assertRaises(AssertionError):
            frontdoor.digest_without_name({"metadata": {}})

    def test_the_declaration_is_what_the_admitted_record_names(self):
        digest = "d" * 64
        doc = named("j1")

        class Api:
            def view(self, job=None, show="all"):
                assert show == "log", show
                return {"records": [{"seq": 1, "kind": "admitted", "body": {"declaration": digest}}]}

            def artifact(self, d):
                assert d == digest
                return json.dumps(doc).encode()
        self.assertEqual(frontdoor.declaration_of(Api(), "job-1"), doc)

    def test_no_declaration_digest_is_an_assertion(self):
        class Api:
            def view(self, job=None, show="all"):
                assert show == "log", show
                return {"records": [{"seq": 1, "kind": "admitted", "body": {"declaration": None}}]}
        with self.assertRaises(AssertionError):
            frontdoor.declaration_of(Api(), "job-1")


class ReasonsTest(unittest.TestCase):
    REASONS = ["spec.budget.costCapUsd: -1 is not greater than 0",
               "node n1: a width of 8 exceeds the policy's maximum of 4",
               "node n2: its input comes from ghost, which the job does not have"]

    def test_each_reason_names_its_rule(self):
        got = frontdoor.rules_named(self.REASONS)
        self.assertEqual([v for v in got.values()],
                         [["the schema violation"], ["the width above the policy's maximum"],
                          ["the edge to nothing"]])

    def test_a_reason_that_names_nothing_is_found(self):
        self.assertEqual(frontdoor.rules_named(["no"]), {"no": []})

    def test_reasons_of_one_object_and_of_a_refusal_of_the_whole_call(self):
        m = [named("j1")]
        self.assertEqual(frontdoor.reasons_of({"objects": [{"reasons": ["a", "b"]}]}, m), ["a", "b"])
        self.assertEqual(frontdoor.reasons_of({"error": "not-a-member", "reasons": ["c"]}, m), ["c"])
        with self.assertRaises(AssertionError):
            frontdoor.reasons_of({"nothing": 1}, m)

    def test_a_reason_that_is_an_object_is_taken_as_its_text(self):
        got = frontdoor.reasons_of({"objects": [{"reasons": [{"rule": "x", "field": "y"}]}]},
                                   [named("j1")])
        self.assertEqual(got, ['{"field": "y", "rule": "x"}'])


class SentTest(unittest.TestCase):
    def test_a_manifest_is_found_as_sent_wrapped_or_as_text(self):
        m = named("j1")
        for body in (m, [m], {"manifests": [m]}, json.dumps(m), {"manifests": json.dumps(m)},
                     json.dumps({"manifests": [m]})):
            with self.subTest(body=body):
                self.assertTrue(frontdoor.sent(json.dumps(body).encode(), m))

    def test_a_yaml_text_is_found_too(self):
        text = ("apiVersion: drome/v0\nkind: Job\nmetadata:\n  name: j1\n  version: 1\n"
                "spec:\n  result: n1\n")
        self.assertTrue(frontdoor.sent(json.dumps({"manifests": text}).encode(), named("j1")))

    def test_a_manifest_that_changed_on_the_way_is_not(self):
        changed = named("j1")
        changed["spec"]["result"] = "n2"
        self.assertFalse(frontdoor.sent(json.dumps([changed]).encode(), named("j1")))

    def test_the_reasons_drome_answered(self):
        body = json.dumps({"objects": [{"outcome": "refused", "reasons": ["a", "b"]}]}).encode()
        self.assertEqual(frontdoor.answered_reasons(body), ["a", "b"])
        self.assertEqual(frontdoor.answered_reasons(b'{"error": "x", "reasons": ["c"]}'), ["c"])
        with self.assertRaises(AssertionError):
            frontdoor.answered_reasons(b"not json")


class AttemptTest(unittest.TestCase):
    def test_the_answer_of_unit_is_a_status_and_a_body(self):
        got = frontdoor.answer_of('HTTP/1.1 403 Forbidden\n\n{"error": "not-a-member", "reasons": []}\n')
        self.assertEqual((got["status"], got["body"]), (403, {"error": "not-a-member", "reasons": []}))

    def test_an_answer_that_is_not_one(self):
        got = frontdoor.answer_of("")
        self.assertEqual((got["status"], got["body"]), (None, None))

    def test_the_script_reads_applies_reports_and_ends(self):
        script = frontdoor.submits("n1", ["a" * 64], '{"kind": "Job"}')
        self.assertLess(script.index("/v1/artifacts/" + "a" * 64), script.index("/v1/apply"))
        self.assertLess(script.index("/v1/apply"), script.index("report=apply"))
        self.assertTrue(script.rstrip().endswith("exit 0"))


class MembersTest(unittest.TestCase):
    def test_the_owner_may_write_every_kind_and_use_every_tool(self):
        entry = frontdoor.owner_entry()
        self.assertEqual(entry["tools"], ["*"])
        for kind in ("Job", "Policy", "Tool", "Model", "Check", "Secret", "Dataset"):
            self.assertIn(kind, entry["kinds"])

    def test_the_file_names_the_owner_and_each_entry(self):
        with tempfile.TemporaryDirectory() as d:
            path = frontdoor.write_members(Path(d) / "m.json", "tester",
                                           {"sa": {"kinds": ["Job"], "tools": ["*"]}})
            doc = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(sorted(doc), ["sa", "tester"])
            self.assertEqual(doc["sa"], {"kinds": ["Job"], "tools": ["*"]})
            self.assertEqual(doc["tester"], frontdoor.owner_entry())
            self.assertNotIn(b"\r", path.read_bytes())


class McpTest(unittest.TestCase):
    def mcp(self, *extra):
        m = frontdoor.Mcp([sys.executable, "-I", FAKE, "mcp", *extra], wait=20)
        self.addCleanup(m.stop)
        return m.start()

    def test_the_tools_are_read_and_apply_takes_the_one_string_argument(self):
        m = self.mcp()
        self.assertEqual(sorted(m.tools), ["apply"])
        self.assertEqual(m.argument_for("apply", "manifests"), "manifests")

    def test_an_admission_is_the_apis_answer(self):
        got = self.mcp().apply(named("j1"))
        self.assertFalse(got["isError"])
        self.assertEqual(got["json"]["objects"][0]["outcome"], "admitted")

    def test_a_refusal_is_a_result_with_is_error(self):
        got = self.mcp().apply(named("bad-1"))
        self.assertTrue(got["isError"])
        self.assertEqual(got["json"]["objects"][0]["reasons"], ["no"])

    def test_a_tool_the_server_does_not_offer_is_an_assertion(self):
        with self.assertRaises(AssertionError):
            self.mcp().argument_for("report", "job")

    def test_a_server_that_goes_away_is_an_assertion_not_an_error(self):
        m = self.mcp("--cut")
        with self.assertRaises(AssertionError) as e:
            m.apply(named("j1"))
        self.assertIn("not implemented", str(e.exception))

    def test_a_command_that_does_not_exist_is_an_assertion_in_the_steps_own_words(self):
        m = frontdoor.Mcp([sys.executable, "-c", "import sys; sys.exit(2)"], wait=20)
        self.addCleanup(m.stop)
        with self.assertRaises(AssertionError) as e:
            m.start()
        self.assertIn("not implemented", str(e.exception))


class CliTest(unittest.TestCase):
    COMMAND = [sys.executable, "-I", FAKE, "cli"]

    def apply(self, name):
        with tempfile.TemporaryDirectory() as d:
            return frontdoor.cli_apply(self.COMMAND, "/sock", named(name), d)

    def test_an_answer_and_its_exit_status(self):
        got = self.apply("j1")
        self.assertEqual((got["status"], got["json"]["objects"][0]["outcome"]), (0, "admitted"))

    def test_a_refusal_exits_1_with_the_answer_on_standard_output(self):
        got = self.apply("bad-1")
        self.assertEqual((got["status"], got["json"]["objects"][0]["outcome"]), (1, "refused"))

    def test_an_answer_that_is_not_json_is_an_assertion(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(AssertionError) as e:
                frontdoor.cli_apply([sys.executable, "-c", "print('usage')"], "/sock",
                                    named("j1"), d)
            self.assertIn("not implemented", str(e.exception))

    def test_a_program_that_is_not_there_is_an_assertion(self):
        with self.assertRaises(AssertionError):
            frontdoor.cli("/no/such/drome", "/sock", "build")


if __name__ == "__main__":
    unittest.main()
