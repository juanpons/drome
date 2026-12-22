# SPDX-License-Identifier: Apache-2.0
"""support/server_calls.py on its own: the form area 11.1 gives a server Tool, and the names a
model is offered for its calls (FS-870, FS-871, FS-879), as the harness of the earlier areas reads
them; and the test model's choice of a name (doubles/tm.py, function_name).

    python -m unittest support.test_server_calls -v     (from test/)
"""
import unittest
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from doubles import tm
from support import server_calls as sc
from support.records import name_of

SCHEMA = Path(__file__).resolve().parents[2] / "specs" / "SCHEMA.yaml"
NONE = {"reason": "a test tool: its act changes nothing outside it"}
SOURCE = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}


def tool(name, spec):
    return {"apiVersion": "drome/v0", "kind": "Tool", "metadata": {"name": name, "version": 1}, "spec": spec}


def request(*names):
    return {"tools": [{"type": "function", "function": {"name": n, "parameters": {}}} for n in names]}


class Listed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
        cls.v = Draft202012Validator(schema)

    def test_an_endpoint_tool_lists_one_call_of_its_name(self):
        flat = {"class": "acts", "endpoint": "mcp://127.0.0.1:9/mcp", "riskClass": "probe",
                "compensation": dict(NONE), "targetArg": "device", "idempotencyKey": "supported",
                "description": "Acts.", "parameters": {"type": "object"}, "credential": "k",
                "timeoutSeconds": 5, "source": dict(SOURCE)}
        got = sc.listed(flat, "probe-acts")
        self.assertEqual(sorted(got), ["calls", "credential", "endpoint", "source", "timeoutSeconds"])
        self.assertEqual(got["calls"], {"probe-acts": {k: flat[k] for k in sc.CALL_FIELDS}})
        self.assertEqual(flat["class"], "acts")   # the spec given is left as it was
        # The schema refuses the flat form and takes the listed one (FS-870, FS-871).
        self.assertTrue(list(self.v.iter_errors(tool("probe-acts", flat))))
        self.assertEqual([e.message for e in self.v.iter_errors(tool("probe-acts", got))], [])

    def test_a_started_tool_keeps_its_server_part(self):
        flat = {"class": "reads", "server": {"image": "t:1", "command": ["serve"], "stateMiB": 16},
                "resources": {"memoryMiB": 256}, "maxRunSeconds": 30, "description": "Reads.",
                "parameters": {"type": "object"}}
        got = sc.listed(flat, "probe")
        self.assertEqual(got["calls"], {"probe": {"class": "reads", "description": "Reads.",
                                                  "parameters": {"type": "object"}}})
        self.assertEqual({k: got[k] for k in ("server", "resources", "maxRunSeconds")},
                         {k: flat[k] for k in ("server", "resources", "maxRunSeconds")})
        self.assertEqual([e.message for e in self.v.iter_errors(tool("probe", got))], [])

    def test_a_tool_with_no_class_lists_a_call_with_none(self):
        got = sc.listed({"endpoint": "mcp://h/t", "riskClass": "probe", "compensation": dict(NONE)}, "t")
        self.assertEqual(got["calls"], {"t": {"riskClass": "probe", "compensation": NONE}})
        self.assertEqual([e.message for e in self.v.iter_errors(tool("t", got))], [])

    def test_dromes_own_tools_and_a_listed_tool_are_left_alone(self):
        own = [{"class": "sandbox", "sandbox": {"image": "s:1", "command": ["run"]}},
               {"class": "sandbox", "vm": {"disk": "sha256:" + "a" * 64}},
               {"endpoint": "drome:ssh", "class": "reads", "credential": "k",
                "ssh": {"hosts": [{"name": "r", "address": "10.0.0.1", "user": "root",
                                   "hostKey": "ssh-ed25519 AAAA"}]}}]
        for spec in own:
            with self.subTest(spec=spec):
                self.assertIs(sc.listed(spec, "t"), spec)
        already = sc.listed({"class": "reads", "endpoint": "mcp://h/t"}, "t")
        self.assertIs(sc.listed(already, "t"), already)
        self.assertEqual(sc.listed(already, "other"), already)

    def test_listing_rewrites_a_tool_manifest_and_no_other(self):
        m = tool("t", {"class": "reads", "endpoint": "mcp://h/t"})
        self.assertIs(sc.listing(m), m)
        self.assertEqual(m["spec"], {"endpoint": "mcp://h/t", "calls": {"t": {"class": "reads"}}})
        model = {"kind": "Model", "metadata": {"name": "tm"}, "spec": {"endpoint": "http://h/v1"}}
        self.assertEqual(sc.listing(dict(model)), model)

    def test_one_call_reads_what_is_a_calls(self):
        listed = sc.listed({"class": "acts", "endpoint": "mcp://h/t", "riskClass": "spend"}, "t")
        self.assertEqual(sc.one_call(listed, "t")["riskClass"], "spend")
        self.assertEqual(sc.one_call(listed)["class"], "acts")
        own = {"class": "sandbox", "sandbox": {}}
        self.assertIs(sc.one_call(own, "t"), own)
        two = {"endpoint": "mcp://h/t", "calls": {"a": {"class": "reads"}, "b": {"class": "reads"}}}
        self.assertEqual(sc.one_call(two, "c"), {})
        self.assertEqual(sc.one_call(two, "b"), {"class": "reads"})


class Names(unittest.TestCase):
    def test_offered(self):
        self.assertEqual(sc.offered("probe-reads"), "probe-reads_probe-reads")
        self.assertEqual(sc.offered("kit", "read"), "kit_read")
        self.assertEqual(sc.offered("kit@2", "read_All-2"), "kit_read_All-2")

    def test_split_divides_at_the_first_underscore(self):
        self.assertEqual(sc.split("kit_read_All-2"), ("kit", "read_All-2"))
        self.assertEqual(sc.split("probe-reads_probe-reads"), ("probe-reads", "probe-reads"))
        self.assertEqual(sc.split("probe-reads@2_probe-reads"), ("probe-reads", "probe-reads"))
        self.assertEqual(sc.split("probe-sandbox"), ("probe-sandbox", None))
        self.assertEqual(sc.split("probe-sandbox@3"), ("probe-sandbox", None))
        self.assertEqual(sc.split("drome_read"), ("drome_read", None))
        self.assertEqual(sc.split(""), ("", None))

    def test_tool_of_and_name_of_read_the_tool(self):
        for name, want in (("probe-reads_probe-reads", "probe-reads"), ("probe-reads@2", "probe-reads"),
                           ("probe-reads", "probe-reads"), ("drome_read", "drome_read"),
                           ("mcp__drome__probe-reads_probe-reads", "probe-reads"),
                           ("mcp__drome__drome_post", "drome_post"), ("tm", "tm"),
                           ("drome/json@1", "drome/json"), (None, "")):
            with self.subTest(name=name):
                self.assertEqual(sc.tool_of(name), want)
                self.assertEqual(name_of(name), want)

    def test_is_offer_of(self):
        self.assertTrue(sc.is_offer_of("probe-reads_probe-reads", "probe-reads"))
        self.assertTrue(sc.is_offer_of("kit_read", "kit.read"))
        self.assertTrue(sc.is_offer_of("kit_read", "kit_read"))
        self.assertTrue(sc.is_offer_of("probe-sandbox", "probe-sandbox"))
        self.assertTrue(sc.is_offer_of("mcp__drome__probe-reads_probe-reads", "probe-reads"))
        self.assertFalse(sc.is_offer_of("kit_read", "kit"))       # a Tool of several calls is no one call
        self.assertFalse(sc.is_offer_of("kit_read", "kit.write"))
        self.assertFalse(sc.is_offer_of("drome_read", "drome"))

    def test_chosen_and_called(self):
        names = ["drome_end", "probe-reads_probe-reads", "kit_read", "kit_write", "probe-sandbox"]
        self.assertEqual(sc.chosen(names, "probe-reads"), "probe-reads_probe-reads")
        self.assertEqual(sc.chosen(names, "kit.write"), "kit_write")
        self.assertEqual(sc.chosen(names, "kit_read"), "kit_read")
        self.assertEqual(sc.chosen(names, "probe-sandbox"), "probe-sandbox")
        self.assertIsNone(sc.chosen(names, "probe-acts"))
        self.assertEqual(sc.called("kit.other"), "kit_other")
        self.assertEqual(sc.called("probe-acts"), "probe-acts")


class TheTestModelsChoice(unittest.TestCase):
    """doubles/tm.py's function_name, which keeps its own copy of the rule, since a double runs on
    the standard library alone and from its own folder."""

    def test_a_tools_name_is_its_one_call(self):
        body = request("drome_end", "probe-reads_probe-reads", "probe-acts_probe-acts")
        self.assertEqual(tm.function_name(body, "probe-reads"), "probe-reads_probe-reads")
        self.assertEqual(tm.function_name(body, "probe-acts"), "probe-acts_probe-acts")
        self.assertEqual(tm.function_name(body, "drome_end"), "drome_end")

    def test_a_call_reference_and_an_offered_name(self):
        body = request("kit_read", "kit_write", "probe_probe")
        self.assertEqual(tm.function_name(body, "kit.write"), "kit_write")
        self.assertEqual(tm.function_name(body, "kit_read"), "kit_read")
        self.assertEqual(tm.function_name(body, "probe"), "probe_probe")
        # A Tool of several calls named alone is none of them: sent as it is, for drome to refuse.
        self.assertEqual(tm.function_name(body, "kit"), "kit")

    def test_dromes_own_tools_keep_their_names(self):
        body = request("probe-sandbox", "router@2", "drome_read")
        self.assertEqual(tm.function_name(body, "probe-sandbox"), "probe-sandbox")
        self.assertEqual(tm.function_name(body, "router"), "router@2")

    def test_what_no_request_offers(self):
        body = request("kit_read")
        self.assertEqual(tm.function_name(body, "probe-acts"), "probe-acts")
        self.assertEqual(tm.function_name(body, "kit.other"), "kit_other")
        self.assertEqual(tm.function_name({}, "kit.write"), "kit_write")

    def test_it_agrees_with_the_supports_rule(self):
        names = ["drome_end", "probe-reads_probe-reads", "kit_read", "kit_write", "probe-sandbox", "t@2"]
        for target in ("probe-reads", "kit.read", "kit_write", "probe-sandbox", "t", "kit.other",
                       "probe-acts", "drome_end"):
            with self.subTest(target=target):
                self.assertEqual(tm.function_name(request(*names), target),
                                 sc.chosen(names, target) or sc.called(target))


if __name__ == "__main__":
    unittest.main()
