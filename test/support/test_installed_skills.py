# SPDX-License-Identifier: Apache-2.0
"""Self-test of area 11.6's support (support/installed_skills.py), with no drome and no containerd:

    python -m unittest support.test_installed_skills        (from test/)

The template the test tool `kit` serves validates against SCHEMA.yaml's `toolTemplate`; the
`SKILL.md` of each skill the steps serve is an Agent Skill, its frontmatter naming it with a
description of 1 to 1,024 characters (FS-442); and the helpers that judge what drome answered
find what is wrong and nothing else.
"""
import io
import tarfile
import unittest
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from support import installed_skills as ik
from support import plugins as pl
from support import skills as sk

SCHEMA = Path(__file__).resolve().parents[2] / "specs" / "SCHEMA.yaml"


class World:
    def __init__(self):
        self.proj = {}


def tar_of(files):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as t:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return out.getvalue()


class WhatIsServed(unittest.TestCase):
    def test_the_template_is_a_tool_template(self):
        schema = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
        v = Draft202012Validator({"$ref": "#/$defs/toolTemplate", "$defs": schema["$defs"]})
        for name in (ik.KIT, "kit-2", "kit-b"):
            doc = yaml.safe_load(pl.template_text(name, pl.TEMPLATE_CALLS))
            self.assertEqual([e.message for e in v.iter_errors(doc)], [])
            self.assertEqual(doc["metadata"], {"name": name})

    def test_each_skill_md_is_an_agent_skill(self):
        w = World()
        skills = dict(pl.kit_skills(w), **ik.more_skill())
        skills["drome-add-model"] = {"SKILL.md": pl.skill_md("drome-add-model")}
        for name, files in skills.items():
            front = sk.frontmatter(files["SKILL.md"])
            self.assertEqual(front["name"], name)
            self.assertTrue(1 <= len(front["description"]) <= 1024)
        self.assertEqual(sorted(skills[ik.KIT_SKILL]), ["SKILL.md", "notes.md"])

    def test_two_makings_of_the_skill_differ(self):
        w = World()
        a, b = pl.kit_skills(w), pl.kit_skills(w)
        self.assertNotEqual(a[ik.KIT_SKILL]["SKILL.md"], b[ik.KIT_SKILL]["SKILL.md"])

    def test_another_skill_md_keeps_the_other_files(self):
        w = World()
        served = {"template": "t", "skills": pl.kit_skills(w)}
        ik.state(w)["installs"].append({"server": ik.KIT, "served": served, "answer": {}, "requests": 3})
        again = ik.another_skill_md(w)
        self.assertNotEqual(again[ik.KIT_SKILL]["SKILL.md"], served["skills"][ik.KIT_SKILL]["SKILL.md"])
        self.assertEqual(again[ik.KIT_SKILL]["notes.md"], served["skills"][ik.KIT_SKILL]["notes.md"])
        self.assertEqual(ik.served_bytes(ik.last(w), ik.KIT_SKILL, "notes.md"),
                         served["skills"][ik.KIT_SKILL]["notes.md"].encode())
        with self.assertRaises(AssertionError):
            ik.served_bytes(ik.last(w), ik.KIT_SKILL, "absent.md")
        with self.assertRaises(AssertionError):
            ik.last(w, "kit-2")


class Entries(unittest.TestCase):
    FOUND = [{"uri": "skill://drome-add-model/SKILL.md"},
             {"uri": "skill://kit-skill/SKILL.md", "tool": {"name": "kit", "version": 1},
              "resources": [{"uri": "skill://kit-skill/SKILL.md", "digest": "sha256:" + "a" * 64, "size": 5},
                            {"uri": "skill://kit-skill/notes.md", "digest": "b" * 64, "size": 7}]}]

    def test_named(self):
        self.assertEqual(len(ik.named(self.FOUND, "kit-skill")), 1)
        self.assertEqual(ik.named(self.FOUND, "kit-more"), [])
        with self.assertRaises(AssertionError):
            ik.one(self.FOUND, "kit-more")

    def test_tool(self):
        own, kit = self.FOUND
        self.assertEqual(ik.tool_problems(kit, "kit-skill", "kit", 1), [])
        self.assertEqual(len(ik.tool_problems(kit, "kit-skill", "kit", 2)), 1)
        self.assertEqual(len(ik.tool_problems(own, "drome-add-model", "kit", 1)), 1)
        self.assertEqual(ik.tool_problems(own, "drome-add-model", None, None), [])
        self.assertEqual(len(ik.tool_problems(kit, "kit-skill", None, None)), 1)

    def test_digest_with_or_without_prefix(self):
        kit = self.FOUND[1]
        self.assertEqual(ik.entry_digest(kit, "kit-skill", "SKILL.md"), "a" * 64)
        self.assertEqual(ik.entry_digest(kit, "kit-skill", "notes.md"), "b" * 64)
        with self.assertRaises(AssertionError):
            ik.entry_digest(kit, "kit-skill", "absent.md")

    def test_installed(self):
        files = [{"path": "SKILL.md", "sha256": "sha256:" + "a" * 64, "bytes": 5}]
        for obj in ({"installed": {"skills": {"kit-skill": files}}},
                    {"spec": {"installed": {"skills": {"kit-skill": files}}}}):
            self.assertEqual(ik.installed_files(obj, "kit-skill"), {"SKILL.md": ("a" * 64, 5)})
        with self.assertRaises(AssertionError):
            ik.installed_files({"version": 1}, "kit-skill")
        self.assertEqual(ik.version_of({"version": 2}), 2)
        self.assertEqual(ik.version_of({"metadata": {"version": 3}}), 3)


class Files(unittest.TestCase):
    def test_file_problems(self):
        data = b"the skill"
        digest = sk.sha256_hex(data)
        same = {"the API": data, "drome skill get": data, "the MCP server": data}
        entry = {"uri": "skill://kit-skill/SKILL.md", "digest": f"sha256:{digest}", "size": len(data)}
        self.assertEqual(ik.file_problems("SKILL.md", same, entry, (digest, len(data)), data), [])
        self.assertEqual(len(ik.file_problems("SKILL.md", dict(same, **{"the MCP server": b"other"}), entry,
                                              (digest, len(data)))), 1)
        self.assertEqual(len(ik.file_problems("SKILL.md", same, dict(entry, size=1), (digest, len(data)))), 1)
        self.assertEqual(len(ik.file_problems("SKILL.md", same, entry, ("0" * 64, len(data)))), 1)
        self.assertEqual(len(ik.file_problems("SKILL.md", same, entry, (digest, len(data)), b"served")), 1)
        self.assertEqual(len(ik.file_problems("SKILL.md", dict(same, **{"the API": None}), entry, None)), 1)

    def test_no_such_resource(self):
        u = "skill://kit-more/SKILL.md"
        self.assertEqual(ik.no_such_resource_problems({"error": {"code": -32002, "message": "x"}}, u), [])
        self.assertEqual(len(ik.no_such_resource_problems({"error": {"code": -32602, "message": "Resource not found"}},
                                                          u)), 1)
        self.assertEqual(len(ik.no_such_resource_problems({"error": {"code": -32601, "message": "method not found"}},
                                                          u)), 1)
        self.assertEqual(len(ik.no_such_resource_problems({"error": {"code": -32603, "message": "internal"}}, u)), 1)
        self.assertEqual(len(ik.no_such_resource_problems({"result": {"contents": []}}, u)), 1)

    def test_content_bytes(self):
        u = "skill://kit-skill/SKILL.md"
        self.assertEqual(ik.content_bytes({"result": {"contents": [{"uri": u, "text": "é"}]}}, u), "é".encode())
        self.assertEqual(ik.content_bytes({"result": {"contents": [{"uri": u, "blob": "aGk="}]}}, u), b"hi")
        with self.assertRaises(AssertionError):
            ik.content_bytes({"error": {"code": -32002}}, u)

    def test_skill_get(self):
        refused = {"status": 1, "stdout": b"", "stderr": b'{"error": "unknown-skill"}'}
        self.assertEqual(ik.get_problems(refused, "kit-skill"), [])
        on_stdout = {"status": 1, "stdout": b'{"error": "unknown-skill"}', "stderr": b""}
        self.assertEqual(ik.get_problems(on_stdout, "kit-skill"), [])
        archive = tar_of({"kit-skill/SKILL.md": b"the skill"})
        given = {"status": 0, "stdout": archive, "stderr": b""}
        self.assertEqual(len(ik.get_problems(given, "kit-skill")), 3)
        self.assertEqual(ik.got_file(given, "kit-skill", "SKILL.md"), b"the skill")
        with self.assertRaises(AssertionError):
            ik.got_file(given, "kit-skill", "notes.md")
        with self.assertRaises(AssertionError):
            ik.got_file(refused, "kit-skill", "SKILL.md")


if __name__ == "__main__":
    unittest.main()
