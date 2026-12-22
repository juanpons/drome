# SPDX-License-Identifier: Apache-2.0
"""Area 11.3's support works on its own, and what its steps build validates against
specs/SCHEMA.yaml: the templates a test tool serves against `toolTemplate`, the Tool an
installation's `spec` would make, the Tool `hand` and a member's entry that lists no tool.

    python -m unittest support.test_installs        (from test/)
"""
import copy
import hashlib
import unittest
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from doubles import toolserver
from support import installs as ins
from support import plugins as pl

SCHEMA = Path(__file__).resolve().parents[2] / "specs" / "SCHEMA.yaml"


def validators():
    schema = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
    return (Draft202012Validator(schema),
            Draft202012Validator({"$ref": "#/$defs/toolTemplate", "$defs": schema["$defs"]}))


def tool(spec, name="t"):
    return {"apiVersion": "drome/v0", "kind": "Tool", "metadata": {"name": name, "version": 1}, "spec": spec}


class Shapes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v, cls.tv = validators()

    def test_the_templates_the_test_tools_serve(self):
        self.assertTrue(self.tv.is_valid(yaml.safe_load(pl.template_text(pl.KIT, pl.TEMPLATE_CALLS))))
        self.assertTrue(self.tv.is_valid(yaml.safe_load(toolserver.TEMPLATES[None])))
        # Each switch of T-15 that is to be refused as no template is one the schema refuses; the
        # call its server does not list is the comparison's to find, and what is not YAML no document.
        for way in ("T-15:no-calls", "T-15:endpoint", "T-15:credential", "T-15:no-compensation"):
            self.assertFalse(self.tv.is_valid(yaml.safe_load(toolserver.TEMPLATES[way])), way)
        self.assertTrue(self.tv.is_valid(yaml.safe_load(toolserver.TEMPLATES["T-15:absent"])))
        with self.assertRaises(yaml.YAMLError):
            yaml.safe_load(toolserver.TEMPLATES["T-15:not-yaml"])

    def test_the_tool_a_spec_of_the_servers_part_makes(self):
        calls = yaml.safe_load(toolserver.TEMPLATES[None])["spec"]["calls"]
        spec = dict(ins.spec_for("a timeout of 30 seconds and a source of public confidentiality"),
                    endpoint="mcp://127.0.0.1:9000/mcp", credential="kit-key", calls=calls)
        self.assertTrue(self.v.is_valid(tool(spec, pl.PROBE_KIT)), list(self.v.iter_errors(tool(spec))))
        # What BS-887's other rows hold is what the schema refuses beside `calls`, or a second server.
        self.assertFalse(self.v.is_valid(tool(dict(spec, **ins.spec_for('"class"')))))
        self.assertEqual(sorted(ins.spec_for('"calls"')), ["calls"])
        self.assertEqual(sorted(ins.spec_for('"endpoint"')), ["endpoint"])
        with self.assertRaises(AssertionError):
            ins.spec_for('"server"')

    def test_hand_an_installed_started_tool_and_an_entry_of_no_tool(self):
        hand = {"endpoint": "mcp://127.0.0.1:9000/mcp", "calls": {"read": {"class": "reads"}}}
        self.assertTrue(self.v.is_valid(tool(hand, "hand")))
        started = pl.started_spec("docker.io/drome-test/replaced-abc:1", pl.TEMPLATE_CALLS, state_mib=16)
        self.assertTrue(self.v.is_valid(tool(started, "kit")), list(self.v.iter_errors(tool(started))))
        project = {"apiVersion": "drome/v0", "kind": "Project", "metadata": {"name": "pa", "version": 1},
                   "spec": {"members": [{"principal": "sa", "kinds": ["Job"], "tools": []},
                                        {"principal": "sa", "kinds": ["Job"], "tools": ["kit"]}]}}
        self.assertTrue(self.v.is_valid(project), list(self.v.iter_errors(project)))

    def test_the_conforming_server_lists_what_its_template_lists(self):
        entries = ins.conforming_listing()
        self.assertEqual([e["name"] for e in entries], ["probe", "slow"])
        description, schema = ins.listed_definition(entries, "probe")
        self.assertTrue(description and schema["type"] == "object")
        with self.assertRaises(AssertionError):
            ins.listed_definition(entries, "absent")
        self.assertEqual([pl.entry(t)["name"] for t in ("read", "write")],
                         [e["name"] for e in ins.changed_entries(("read", "write"), "read")])
        changed = ins.changed_entries(("read", "write"), "read")
        self.assertNotEqual(changed[0]["description"], pl.entry("read")["description"])
        self.assertEqual(changed[1], pl.entry("write"))


class Answers(unittest.TestCase):
    def test_an_answers_calls_and_skills(self):
        listed = {"tool": "kit", "version": 1, "skills": ["kit-skill"], "calls": [
            {"name": "read", "class": "reads"}, {"name": "write", "class": "acts", "riskClass": "send-outside"}]}
        mapped = dict(listed, calls={"read": {"class": "reads"},
                                     "write": {"class": "acts", "riskClass": "send-outside"}},
                      skills=[{"name": "kit-skill"}])
        for answer in (listed, mapped):
            calls = ins.answer_calls(answer)
            self.assertEqual(calls["write"], {"class": "acts", "riskClass": "send-outside"})
            self.assertEqual(ins.answer_skills(answer), ["kit-skill"])
            self.assertEqual(ins.class_of(calls), "acts")
        self.assertEqual(ins.class_of({"read": {"class": "reads"}}), "reads")
        with self.assertRaises(AssertionError):
            ins.answer_calls({"calls": "read"})
        with self.assertRaises(AssertionError):
            ins.answer_skills({})

    def test_what_is_new_among_the_tools_listed(self):
        found = [("pa", {"kind": "Tool", "name": "kit", "version": 1}),
                 (None, {"kind": "Tool", "name": "probe-reads", "version": 3})]
        self.assertEqual(ins.new_tools(found, {"kit": 1}, {"probe-reads"}), [])
        self.assertEqual(ins.new_tools(found, {}, {"probe-reads"}), found[:1])
        later = [("pa", {"kind": "Tool", "name": "kit", "version": 2})]
        self.assertEqual(ins.new_tools(later, {"kit": 1}), later)
        self.assertEqual(ins.new_tools([("pa", {"kind": "Tool", "name": "kit-2", "version": 1})], {"kit": 1}),
                         [("pa", {"kind": "Tool", "name": "kit-2", "version": 1})])

    def test_an_error_is_found_wherever_the_answer_holds_it(self):
        self.assertFalse(ins.is_error({"result": {"isError": False, "content": []}}))
        self.assertTrue(ins.is_error({"result": {"isError": True}}))
        self.assertTrue(ins.is_error({"text": '{"isError": true}'}))
        self.assertFalse(ins.is_error("isError is a word here"))


class Installed(unittest.TestCase):
    def setUp(self):
        self.served = {"SKILL.md": pl.skill_md("kit-skill"), "notes.md": "notes\n"}
        files = [{"path": p, "sha256": hashlib.sha256(t.encode()).hexdigest(), "bytes": len(t.encode())}
                 for p, t in self.served.items()]
        self.installed = {"at": "2026-11-26T00:00:00.000Z", "template": "a" * 64,
                          "calls": {"read": {"definition": "sha256:" + "b" * 64},
                                    "write": {"definition": "c" * 64}},
                          "skills": {"kit-skill": files}}

    def test_a_skills_files_with_their_digests_and_sizes(self):
        self.assertEqual(ins.skill_problems(self.installed, "kit-skill", self.served), [])
        self.assertTrue(ins.skill_problems(self.installed, "other", self.served))
        short = dict(self.served, **{"notes.md": "other notes\n"})
        self.assertEqual(len(ins.skill_problems(self.installed, "kit-skill", short)), 1)
        self.assertEqual(len(ins.skill_problems(self.installed, "kit-skill", {"SKILL.md": self.served["SKILL.md"]})), 1)
        prefixed = copy.deepcopy(self.installed)
        for f in prefixed["skills"]["kit-skill"]:
            f["sha256"] = "sha256:" + f["sha256"]
        self.assertEqual(ins.skill_problems(prefixed, "kit-skill", self.served), [])

    def test_two_tools_of_the_same_digests(self):
        a, b = {"installed": self.installed}, {"spec": {"installed": copy.deepcopy(self.installed)}}
        self.assertEqual(ins.same_digest_problems(a, b, ("read", "write")), [])
        b["spec"]["installed"]["calls"]["read"]["definition"] = "d" * 64
        self.assertEqual(len(ins.same_digest_problems(a, b, ("read", "write"))), 1)
        b["spec"]["installed"]["template"] = "abc"
        self.assertEqual(len(ins.same_digest_problems(a, b, ("read", "write"))), 2)
        self.assertTrue(ins.same_digest_problems(a, {"spec": {}}, ("read",)))
        self.assertIsNone(ins.installed_of({"spec": {"endpoint": "mcp://h/t"}}))

    def test_a_tool_that_reads_as_changed(self):
        changed = {"changed": {"at": "2026-11-26T00:00:00.000Z", "calls": ["read"]}}
        self.assertEqual(ins.changed_problems(changed, "read"), [])
        self.assertEqual(ins.changed_problems({"spec": changed}, "read"), [])
        self.assertEqual(len(ins.changed_problems(changed, "write")), 1)
        self.assertTrue(ins.changed_problems({"spec": {}}, "read"))
        self.assertIsNone(ins.changed_of({"spec": {}}))


if __name__ == "__main__":
    unittest.main()
