# SPDX-License-Identifier: Apache-2.0
"""Area 11.4's support, checked on its own (tools/claude/test-session.md): every manifest its steps
build validates against specs/SCHEMA.yaml, the two BS-895 says the schema refuses are refused, and
what reads a kept Tool, an attempt's failure and a call's answer says what it should.

    python -m unittest support.test_kept_tools        (from test/)

Nothing is started: the images are names, and the World has no drome.
"""
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from support import kept_tools as kt
from support import plugins as pl
from support.world import World

SCHEMA = Path(__file__).resolve().parents[2] / "specs" / "SCHEMA.yaml"
IMAGE = "docker.io/drome-test/mcptool:0123456789ab"
PROGRAM = "docker.io/drome-test/program:0123456789ab"


class Manifests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        cls.v = Draft202012Validator(schema)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="kept-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.w = World(self.tmp)

    def errors(self, doc):
        return [e.message for e in self.v.iter_errors(doc)]

    def tool(self, spec, name=kt.TOOL):
        return pl.tool_manifest(self.w, name, spec)

    def test_the_kept_tools_validate(self):
        gpu = {"cpus": 1, "memoryMiB": 256, "gpus": 1, "gpuKind": "g1"}
        for what, spec in [
                ("a kept Tool", kt.kept_spec(IMAGE)),
                ("one with no state", kt.kept_spec(IMAGE, state_mib=None)),
                ("one with a timeout", kt.kept_spec(IMAGE, timeoutSeconds=2)),
                ("one declaring a GPU", kt.kept_spec(IMAGE, resources=gpu)),
                ("one declaring memory", kt.kept_spec(IMAGE, resources={"memoryMiB": 1024}))]:
            doc = self.tool(spec)
            self.assertEqual(self.errors(doc), [], what)
            self.assertIs(doc["spec"]["server"]["keep"], True, what)
            self.assertEqual(sorted(doc["spec"]["calls"]), [kt.CALL], what)

    def test_the_schema_refuses_what_bs_895_says(self):
        self.assertTrue(self.errors(self.tool(kt.kept_spec(IMAGE, state_key=["x"]))))
        self.assertTrue(self.errors(self.tool(kt.endpoint_with_server("mcp://127.0.0.1:9000/mcp", IMAGE))))

    def test_the_jobs_validate(self):
        w = self.w
        plain = kt.caller_spec("n-a", kt.TOOL, {"id": "x"}, PROGRAM)
        gated = kt.caller_spec("n-held", kt.TOOL, {"id": "x"}, PROGRAM, gates=("held-before", "held-after"))
        other = kt.caller_spec("n-after", "kit", {"id": "x"}, PROGRAM, call="read")
        for label, spec in (("a", plain), ("held", gated), ("after", other)):
            doc = kt.job_doc(w, label, spec)
            self.assertEqual(self.errors(doc), [], label)
            self.assertEqual(doc["spec"]["nodes"][0]["recovery"], {"transient": {"retries": 0}})
        self.assertEqual(plain["tools"][0], "kept.read")
        self.assertEqual(other["tools"][0], "kit.read")
        self.assertIn("held-before", gated["program"]["script"])
        self.assertLess(gated["program"]["script"].index("held-before"),
                        gated["program"]["script"].index("/v1/tool/call"))
        self.assertLess(gated["program"]["script"].index("/v1/tool/call"),
                        gated["program"]["script"].index("held-after"))
        sized = dict(kt.caller_spec("n1", "kt", {"id": "x"}, PROGRAM), toolResources={"kt": {"memoryMiB": 256}})
        self.assertEqual(self.errors(w.job_doc("j1", [("n1", sized)])), [])


class Reading(unittest.TestCase):
    def test_kept_is_read_at_the_top_or_in_the_spec(self):
        kept = {"state": "running", "since": "2026-11-26T10:00:00.000Z", "starts": 1}
        self.assertEqual(kt.kept_of({"kept": kept}), kept)
        self.assertEqual(kt.kept_of({"spec": {"kept": kept}}), kept)
        self.assertIsNone(kt.kept_of({"spec": {}}))

    def test_kept_problems(self):
        kept = {"state": "running", "since": "2026-11-26T10:00:00.000Z", "starts": 2}
        self.assertEqual(kt.kept_problems(kept, "running", 2), [])
        self.assertEqual(len(kt.kept_problems(kept, "down", 5)), 2)
        self.assertEqual(len(kt.kept_problems(dict(kept, since=None), "running", 2)), 1)
        self.assertEqual(len(kt.kept_problems(None, "running", 1)), 1)

    def test_class_problems(self):
        body = {"attempt": "a1", "class": "transient", "outcome": "failed"}
        text = kt.reason_text("tool-server-ended: the server of kept exited with status 3", body)
        self.assertEqual(kt.class_problems("a1", body, text, "transient", "tool-server-ended", ("3",)), [])
        self.assertTrue(kt.class_problems("a1", body, text, "policy", "tool-server-ended", ("3",)))
        self.assertTrue(kt.class_problems("a1", body, text, "transient", "tool-server-down", ()))
        # what a reason must hold beside its code is looked for outside the code
        text = kt.reason_text("tool-server-down", body)
        self.assertTrue(kt.class_problems("a1", body, text, "transient", "tool-server-down", ("down",)))

    def test_version_problems(self):
        held = {"start": "aa", "startedMs": 1000}
        new = {"start": "bb", "startedMs": 3000}
        self.assertEqual(kt.version_problems(held, new, 2000), [])
        self.assertTrue(kt.version_problems(new, new, 2000))
        self.assertTrue(kt.version_problems(held, held, 2000))
        self.assertTrue(kt.version_problems(None, new, 2000))

    def test_lines_and_errors(self):
        self.assertEqual(kt.lines_problems([{"lines": 1}, {"lines": 2}, {"lines": 3}], (1, 2, 3)), [])
        self.assertTrue(kt.lines_problems([{"lines": 1}, None, {"lines": 1}], (1, 2, 3)))
        self.assertTrue(kt.is_error({"raw": 'HTTP/1.1 200 OK\n\n{"result": {"isError": true}}'}))
        self.assertFalse(kt.is_error({"raw": '{"result": {"isError": false}}'}))
        self.assertFalse(kt.is_error(None))


if __name__ == "__main__":
    unittest.main()
