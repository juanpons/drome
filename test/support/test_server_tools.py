# SPDX-License-Identifier: Apache-2.0
"""Area 11.1's support, on its own (tools/claude/test-session.md): every Tool and every node its
steps build is held against specs/SCHEMA.yaml, the Tools the schema must refuse are refused by it
and the others are valid; and the helpers that read refusals, requests and intent records do what
their steps rely on.

    python -m unittest support.test_server_tools
"""
import unittest
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from support import plugins as pl
from support import server_tools as st

SCHEMA = Path(__file__).resolve().parents[2] / "specs" / "SCHEMA.yaml"
ENDPOINT = "mcp://127.0.0.1:9000/mcp"
IMAGE = "docker.io/drome-test/mcptool:0123456789ab"


class W:
    """A stand-in for the World: what pl.tool_manifest reads of it."""

    def __init__(self):
        self.versions, self.proj = {}, {}

    @staticmethod
    def areas_built():
        return {"2.5"}

    @staticmethod
    def placed(doc):
        doc["metadata"]["project"] = "shared"
        return doc


def job(node):
    entry = dict({"name": "n1", "executes": "agent", "instructions": "i", "task": "t",
                  "output": {"schema": {}, "strength": "schema"}}, **node)
    return {"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": "j1", "version": 1},
            "spec": {"nodes": [entry], "result": "n1", "accepts": {"checks": ["accept"]},
                     "budget": {"costCapUsd": 1, "deadlineSeconds": 60}}}


class Manifests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        cls.v = Draft202012Validator(schema)

    def tool(self, spec, name=st.EP, source=True):
        return pl.tool_manifest(W(), name, spec, source=source)

    def valid(self, spec, **kw):
        errors = [e.message for e in self.v.iter_errors(self.tool(spec, **kw))]
        self.assertEqual(errors, [], spec)

    def refused(self, spec, **kw):
        self.assertFalse(self.v.is_valid(self.tool(spec, **kw)), spec)

    def test_bs_859(self):
        self.refused(st.no_calls(ENDPOINT))
        self.refused(st.empty_calls(IMAGE))
        self.valid(st.ssh_spec())
        self.refused(st.ssh_spec(calls={"run": st.call()}))
        self.valid(st.sandbox_spec("s:1", ["run"]), source=False)
        self.refused(st.sandbox_spec("s:1", ["run"], {"run": st.call()}), source=False)
        self.valid(st.one_call(ENDPOINT))

    def test_bs_860_each_field_beside_calls_is_what_the_schema_refuses(self):
        self.valid(st.endpoint_spec(ENDPOINT, {"read": st.call()}))
        for field in ("class", "riskClass", "idempotencyKey", "targetArg", "compensation", "description",
                      "parameters"):
            self.refused(st.beside(ENDPOINT, field))
        with self.assertRaises(AssertionError):
            st.beside(ENDPOINT, "source")

    def test_bs_861(self):
        spec = st.all_on_call(ENDPOINT)
        self.assertEqual(sorted(spec["calls"]["write"]), ["class", "compensation", "description",
                                                           "idempotencyKey", "parameters", "riskClass",
                                                           "targetArg"])
        self.valid(spec)

    def test_bs_862(self):
        for row, (_, applied) in st.ONE_CALL.items():
            (self.valid if applied else self.refused)(st.whose_one_call(ENDPOINT, row))
        self.assertNotIn("class", st.unclassed_write(ENDPOINT)["calls"]["write"])
        self.valid(st.unclassed_write(ENDPOINT))

    def test_bs_864_and_bs_865(self):
        spec = st.served_and_declared(ENDPOINT)
        self.assertEqual(spec["calls"]["read"], {"class": "reads"})
        self.assertEqual(spec["calls"]["write"]["description"], st.DESCRIPTION)
        self.valid(spec)
        for declaring in ("neither", "both"):
            spec = st.absent_spec(ENDPOINT, declaring)
            self.assertEqual("description" in spec["calls"]["absent"], declaring == "both")
            self.assertEqual(spec["calls"]["read"], {"class": "reads"})
            self.valid(spec)

    def test_bs_870_and_bs_871(self):
        self.refused(st.named_call(ENDPOINT, "a.b"))
        self.refused(st.named_call(ENDPOINT, "a b"))
        self.valid(st.named_call(ENDPOINT, "read_All-2"))
        self.assertEqual(len(st.LONG_TOOL), 30)
        for n in (33, 34):   # the schema takes both: the limit of 64 is drome's (FS-882)
            name = st.call_of_length(n)
            self.assertEqual(len(name), n)
            self.valid(st.named_call(ENDPOINT, name), name=st.LONG_TOOL)
        self.assertEqual(len(st.offered(st.LONG_TOOL, st.call_of_length(33))), 64)

    def test_bs_877(self):
        for reference in ("kit", "kit.write", "probe"):
            self.valid(st.compensated_by(ENDPOINT, reference))

    def test_bs_879_and_bs_880(self):
        spec = st.state_spec(IMAGE)
        self.assertEqual((sorted(spec["calls"]), spec["server"]["stateMiB"]), (["a", "b"], 16))
        self.valid(spec, name="st")
        spec = st.timeouts_spec(ENDPOINT)
        self.assertEqual((spec["timeoutSeconds"], spec["calls"]["slow"]["timeoutSeconds"]), (300, 1))
        self.assertNotIn("timeoutSeconds", spec["calls"]["read"])
        self.valid(spec, name="tk")

    def test_the_tool_kit_and_probe(self):
        self.valid({"endpoint": ENDPOINT, "calls": pl.KIT_CALLS}, name="kit")
        self.valid({"endpoint": ENDPOINT, "calls": pl.KIT_CALLS, "outside": True}, name="kit")
        self.valid({"endpoint": ENDPOINT, "calls": {"probe": st.call()}}, name="probe")

    def test_bs_875_each_place_is_valid_to_the_schema(self):
        for place in st.PLACES:
            node = st.naming_in(place, "kit.other", "tm")
            errors = [e.message for e in self.v.iter_errors(job(node))]
            self.assertEqual(errors, [], place)
            self.assertIn("kit.other", str(node))
        with self.assertRaises(AssertionError):
            st.naming_in("its inputs", "kit.other", "tm")

    def test_nodes_granted_calls(self):
        for tools in (["kit.read"], ["kit.write"], ["kit"], ["kit", "probe"]):
            self.assertTrue(self.v.is_valid(job({"model": "tm", "tools": tools, "touches": "derivation"})), tools)
        self.assertTrue(self.v.is_valid(job({"model": "tm", "tools": ["kit"], "approval": {"mode": "each"}})))


class Helpers(unittest.TestCase):
    def test_refusal_problems(self):
        got = {"outcome": "refused", "reasons": [{"code": "definition-not-read", "calls": ["absent"],
                                                  "message": "the server lists no absent"}]}
        self.assertEqual(st.refusal_problems(got, "definition-not-read", ("absent",), ("read",)), [])
        both = {"outcome": "refused", "reasons": ["definition-not-read: absent, read"]}
        self.assertTrue(st.refusal_problems(both, "definition-not-read", ("absent",), ("read",)))
        self.assertTrue(st.refusal_problems({"outcome": "registered", "reasons": []}))
        self.assertTrue(st.refusal_problems({"outcome": "refused", "reasons": []}))
        self.assertTrue(st.refusal_problems(got, "call-name-too-long"))
        # A name is not found in the code that holds it.
        kit = {"outcome": "refused", "reasons": ["compensation-not-one-call"]}
        self.assertTrue(st.refusal_problems(kit, "compensation-not-one-call", ("call",)))

    def test_names_word(self):
        self.assertTrue(st.names_word('["read"]', "read"))
        self.assertTrue(st.names_word("the call read is not listed", "read"))
        self.assertFalse(st.names_word("already-read", "read"))
        self.assertFalse(st.names_word("kit.read", "read"))
        self.assertFalse(st.names_word("reads", "read"))

    def test_applied_problems(self):
        self.assertEqual(st.applied_problems({"outcome": "registered"}), [])
        self.assertTrue(st.applied_problems({"outcome": "refused", "reasons": ["x"]}))

    def test_offers(self):
        e = {"n": 1, "body": {"tools": [
            {"type": "function", "function": {"name": "kit_read", "description": "d", "parameters": {"a": 1}}},
            {"type": "function", "function": {"name": "drome_end"}}]}}
        self.assertEqual(st.offered("kit", "read"), "kit_read")
        self.assertEqual(st.offers_problems([e], ["kit_read"], ["kit_write"]), [])
        self.assertEqual(len(st.offers_problems([e], ["kit_write"], ["kit_read"])), 2)
        self.assertEqual(st.definition_offered_problems([e], "kit_read", "d", {"a": 1}), [])
        self.assertTrue(st.definition_offered_problems([e], "kit_read", "other", {"a": 1}))
        self.assertTrue(st.definition_offered_problems([e], "kit_write", "d", {"a": 1}))

    def test_intent_names(self):
        body = {"call": "c-1", "target": {"kind": "tool", "name": "kit", "version": 2, "call": "read"}}
        self.assertEqual((st.tool_of(body), st.call_name(body)), ("kit@2", "read"))
        self.assertEqual(st.tool_of({"target": {"name": "kit@2", "version": 2}}), "kit@2")
        self.assertEqual(st.tool_of({"tool": "kit@2", "target": {"name": "kit"}}), "kit@2")
        self.assertIsNone(st.call_name({"call": "c-1", "target": {"name": "kit"}}))

    def test_grants_and_classes(self):
        self.assertTrue(st.granted(["kit"], "kit", "write"))
        self.assertTrue(st.granted(["kit.write"], "kit", "write"))
        self.assertFalse(st.granted(["kit.read"], "kit", "write"))
        w = W()
        pl.state(w)["tools"] = {"kit": {"spec": {"calls": {"read": {"class": "reads"}, "write": {},
                                                           "w2": {"class": "acts"}}}}}
        self.assertEqual([st.acts(w, "kit", c) for c in ("read", "write", "w2", "other")],
                         [False, True, True, False])

    def test_members_and_scripts(self):
        self.assertEqual(st.user_of("sa"), "sa")
        self.assertEqual(st.user_of("sb"), "person-2")
        with self.assertRaises(AssertionError):
            st.user_of("sc")
        w = W()
        w.project_specs = {"pa": {"members": [{"principal": "tester"}, {"principal": "sa"}]},
                           "pb": {"members": [{"principal": "tester"}]}}
        self.assertEqual(st.project_of(w, "sa"), "pa")
        with self.assertRaises(AssertionError):
            st.project_of(w, "tester")
        script = st.calling_script("n1", "kit.write")
        self.assertIn('"tool":"kit.write"', script)
        self.assertIn("/v1/tool/call", script)

    def test_timed_out(self):
        for text in ("the tool timed out", "timeout after 1 s", "tool-timed-out", "Time out"):
            self.assertTrue(st.timed_out(text), text)
        self.assertFalse(st.timed_out("the server ended"))


if __name__ == "__main__":
    unittest.main()
