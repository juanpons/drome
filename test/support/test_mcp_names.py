# SPDX-License-Identifier: Apache-2.0
"""Self-test of batch fixes-19's second part (support/mcp_names.py; BS-948 and BS-949, area 10.1), on
its own, before any step relies on it: what it reads of the requests a test tool server recorded,
and the manifest its steps build. The server's own check of `Mcp-Name` is tested in
doubles/test_toolserver.py.

    python -m unittest discover -s test/support -t test -p test_mcp_names.py -v

Nothing here needs drome.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml  # noqa: E402
from jsonschema import Draft202012Validator  # noqa: E402

from doubles import control, toolserver  # noqa: E402
from support import kept_requests  # noqa: E402
from support import mcp_names as mn  # noqa: E402
from support import tool_client as tc  # noqa: E402

SCHEMA = Path(__file__).resolve().parents[2] / "specs" / "SCHEMA.yaml"


class World:
    """What the support reads of a World: the state the steps share, and the doubles."""

    def __init__(self):
        self.proj, self.doubles = {}, {}


class Requests(unittest.TestCase):
    def setUp(self):
        self.s = control.toolserver()
        self.addCleanup(self.s.stop)
        self.w = World()
        mn.checks(self.w, self.s, "Mcp-Name")

    def test_a_refused_request_is_a_problem_that_says_what_it_carried(self):
        c = tc.Endpoint(self.s.endpoint)
        c.ask("tools/call", {"name": "probe", "arguments": {}}, name="probe")
        c.ask("tools/list")
        self.assertEqual(mn.refused(mn.received(self.w)), [])
        mn.no_problems(self.w, [])
        c.ask("tools/call", {"name": "probe", "arguments": {}}, name="kit")
        c.ask("resources/read", {"uri": toolserver.TEMPLATE_URI})
        got = mn.refused(mn.received(self.w))
        self.assertEqual(len(got), 2)
        self.assertIn("tools/call of 'probe' whose Mcp-Name was 'kit'", got[0])
        self.assertIn(f"resources/read of '{toolserver.TEMPLATE_URI}' whose Mcp-Name was None", got[1])
        with self.assertRaises(AssertionError) as e:
            mn.no_problems(self.w, [])
        self.assertIn("'kit'", str(e.exception))

    def test_another_refusal_is_not_one_for_the_header(self):
        c = tc.Endpoint(self.s.endpoint)
        got = c.ask("tools/call", {"name": "absent", "arguments": {}}, name="absent")
        self.assertEqual(got["status"], 400)
        self.assertEqual(mn.refused(mn.received(self.w)), [])

    def test_the_task_has_the_id_the_given_says(self):
        mn.state(self.w)["task id"] = " task-1"
        mn.completes(self.w)
        c = tc.Endpoint(self.s.endpoint)
        got = c.result("tools/call", {"name": "slow", "arguments": {}}, tasks=True, name="slow")
        self.assertEqual((got["taskId"], got["pollIntervalMs"]), (" task-1", mn.POLL))

    def test_another_header_is_not_the_one_the_servers_check(self):
        with self.assertRaises(AssertionError):
            mn.checks(self.w, self.s, "Mcp-Method")


class Kept(unittest.TestCase):
    def test_the_servers_requests_are_kept_where_asked_and_nowhere_else(self):
        a, gone, other = control.toolserver(), control.toolserver(), control.probe("probe-reads")
        for d in (a, gone, other):
            self.addCleanup(d.stop)
        tc.Endpoint(a.endpoint).ask("tools/call", {"name": "probe", "arguments": {}}, name="kit")
        gone.stop()
        doubles = {"kit": a, "gone": gone, "probe-reads": other}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "drome"
            with mock.patch.dict(os.environ):
                os.environ.pop(kept_requests.KEEP, None)
                self.assertIsNone(kept_requests.keep(doubles, folder, "BS-1-1.1.log"))
                self.assertFalse(folder.exists())
                os.environ[kept_requests.KEEP] = "1"
                self.assertIsNone(kept_requests.keep({"probe-reads": other}, folder, "BS-1-1.1.log"))
                path = kept_requests.keep(doubles, folder, "BS-1-1.1.log")
            self.assertEqual(path.name, "BS-1-1.1.requests.json")
            got = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(sorted(got), ["gone", "kit"])
        self.assertIn("error", got["gone"])
        self.assertEqual([(e["method"], e["code"], e["headers"]["mcp-name"]) for e in got["kit"]],
                         [("tools/call", toolserver.HEADER_MISMATCH, "kit")])


class Headers(unittest.TestCase):
    def entry(self, value, header, method="tasks/get"):
        return {"method": method, toolserver.NAMED[method]: value,
                "headers": {} if header is None else {"mcp-name": header}}

    def test_each_request_naming_the_value_must_carry_exactly_the_header(self):
        right = self.entry("tâche-1", "=?base64?dMOiY2hlLTE=?=")
        self.assertEqual(mn.header_problems([right, self.entry("other", "x")], "tâche-1",
                                            "=?base64?dMOiY2hlLTE=?="), [])
        for wrong in (None, "tâche-1", "=?base64?dMOiY2hlLTE?="):
            got = mn.header_problems([right, self.entry("tâche-1", wrong)], "tâche-1",
                                     "=?base64?dMOiY2hlLTE=?=")
            self.assertEqual(len(got), 1, wrong)

    def test_no_request_naming_the_value_is_a_problem(self):
        self.assertTrue(mn.header_problems([], "task 1", "task 1"))
        self.assertTrue(mn.header_problems([self.entry("task 2", "task 2")], "task 1", "task 1"))


class Manifest(unittest.TestCase):
    def test_the_tool_kit_is_valid(self):
        doc = {"apiVersion": "drome/v0", "kind": "Tool", "metadata": {"name": mn.KIT, "version": 1},
               "spec": {"endpoint": "mcp://127.0.0.1:9/mcp", "calls": mn.CALLS}}
        schema = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
        errors = [e.message for e in Draft202012Validator(schema).iter_errors(json.loads(json.dumps(doc)))]
        self.assertEqual(errors, [])

    def test_a_reference_is_one_of_its_calls(self):
        self.assertEqual([mn.call_of(r) for r in ("kit.read", "kit.slow")], ["read", "slow"])
        for bad in ("kit.write", "judge-tool.read", "read"):
            with self.assertRaises(AssertionError):
                mn.call_of(bad)


if __name__ == "__main__":
    unittest.main()
