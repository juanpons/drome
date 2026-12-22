# SPDX-License-Identifier: Apache-2.0
"""Area 5.10's support on its own, shown without drome:

    python -m unittest discover -s test/support -t test -v

How SKILL.md's frontmatter and "What this skill uses" are read, a command matched against the
usage, a tar's entries, a tool taken to set a Secret, the line ending a scenario writes, the closed
port, and the MCP client's whole answers and the CLI's bytes, against stand-ins.
"""
import io
import json
import socket
import sys
import tarfile
import unittest
from pathlib import Path

from support import frontdoor
from support import skills as sk
from support.test_manifests import validator

FAKE = str(Path(__file__).resolve().parent / "fake_surfaces.py")

SKILL_MD = """---
name: drome-add-model
description: Adds a model to drome, asking what it needs.
metadata:
  by: drome
---

# Adding a model

Run `drome secret set <name> --stdin` on drome's host.

```
`drome endpoint-models <url>` in a fence
```

## What this skill uses

- `endpoint_models`: what the endpoint serves
- `apply`
* `drome secret set <name> --stdin [--project <p>]`
1. `status`

## Next

- `not-listed`
"""


class FrontmatterTest(unittest.TestCase):
    def test_parsed_as_yaml(self):
        doc = sk.frontmatter(SKILL_MD)
        self.assertEqual(doc["name"], "drome-add-model")
        self.assertEqual(doc["metadata"], {"by": "drome"})

    def test_missing_or_unclosed(self):
        with self.assertRaises(AssertionError):
            sk.frontmatter("# no frontmatter\n")
        with self.assertRaises(AssertionError):
            sk.frontmatter("---\nname: x\n")
        with self.assertRaises(AssertionError):
            sk.frontmatter("---\n- a list\n---\n")


class UsesTest(unittest.TestCase):
    def test_the_list_under_the_heading_alone(self):
        tools, commands, items = sk.uses(SKILL_MD)
        self.assertEqual(tools, ["endpoint_models", "apply", "status"])
        self.assertEqual(commands, ["drome secret set <name> --stdin [--project <p>]"])
        self.assertEqual(len(items), 4)

    def test_no_heading(self):
        with self.assertRaises(AssertionError):
            sk.uses("---\nname: x\n---\n# What this skill uses\n- `a`\n")

    def test_commands_in_the_text(self):
        self.assertEqual(sk.drome_commands(SKILL_MD), [
            "drome secret set <name> --stdin", "drome endpoint-models <url>",
            "drome secret set <name> --stdin [--project <p>]"])

    def test_command_words_and_usage(self):
        self.assertEqual(sk.command_words("drome secret set <name> --stdin"), "drome secret set")
        self.assertEqual(sk.command_words("drome  skill get [x]"), "drome skill get")
        usage = "usage:\n  drome secret set <name>   --stdin\n  drome skill   get <name>\n"
        self.assertTrue(sk.in_usage("drome secret set <n> --stdin", usage))
        self.assertTrue(sk.in_usage("drome skill get <n>", usage))
        self.assertFalse(sk.in_usage("drome endpoint-models <url>", usage))


class CrateCopyTest(unittest.TestCase):
    """Area 5.23: the crate's copy of drome-create-job (FS-684 as amended), and SKILL.md's table of
    reference files."""
    FOUR = ["planning.md", "programs.md", "recovery.md", "tools-and-datasets.md"]

    def test_the_crate_copy_is_read_as_bytes(self):
        for path in ["SKILL.md", *self.FOUR]:
            data = sk.crate_copy(sk.CREATE_JOB, path)
            self.assertTrue(data)
            self.assertNotIn(b"\r\n", data, f"{path} has CRLF line ends in this tree")
        with self.assertRaises(AssertionError):
            sk.crate_copy(sk.CREATE_JOB, "absent.md")

    def test_the_crate_skill_md_has_the_table(self):
        text = sk.crate_copy(sk.CREATE_JOB, "SKILL.md").decode()
        heading, rows, rest = sk.first_table(text)
        self.assertEqual(heading, "# Making a job on drome")
        self.assertEqual(len(rows), 4)
        for name in self.FOUR:
            self.assertTrue(any(name in c for r in rows for c in sk.cells(r)), name)
            self.assertIn(name, "\n".join(rest))

    def test_a_table_only_under_the_first_heading(self):
        text = "---\nname: x\n---\n\n# One\n\ntext\n\n## Two\n\n| a | b |\n|---|---|\n| c | d |\n"
        with self.assertRaises(AssertionError):
            sk.first_table(text)
        text = ("# One\n\n```\n| x |\n```\n| File | When |\n|---|---|\n| `a.md` | now |\n"
                "| `b.md` | later |\n\nafter a.md\n")
        heading, rows, rest = sk.first_table(text)
        self.assertEqual([sk.cells(r)[0] for r in rows], ["`a.md`", "`b.md`"])
        self.assertEqual(rest, ["", "after a.md"])


class TarTest(unittest.TestCase):
    def archive(self, entries):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as t:
            for name, data in entries:
                if data is None:
                    info = tarfile.TarInfo(name)
                    info.type = tarfile.DIRTYPE
                    t.addfile(info)
                else:
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    t.addfile(info, io.BytesIO(data))
        return buf.getvalue()

    def test_entries(self):
        data = self.archive([("s/", None), ("s/SKILL.md", b"hi")])
        self.assertEqual(sk.tar_entries(data), [("s", "dir", None), ("s/SKILL.md", "file", b"hi")])

    def test_not_a_tar(self):
        with self.assertRaises(AssertionError):
            sk.tar_entries(b'{"error": "refused"}')


class SecretTest(unittest.TestCase):
    def test_tools_taking_a_secret(self):
        tools = {"apply": {"inputSchema": {"properties": {"manifests": {}}}},
                 "endpoint_models": {"inputSchema": {"properties": {"url": {}, "credential": {},
                                                                    "project": {}}}},
                 "set_secret": {"inputSchema": {"properties": {"name": {}}}},
                 "put": {"inputSchema": {"properties": {"value": {}}}}}
        self.assertEqual(sk.tools_taking_a_secret(tools), ["set_secret", "put"])

    def test_ending(self):
        self.assertEqual(sk.ending_of("\\r\\n"), b"\r\n")
        self.assertEqual(sk.ending_of("\\n"), b"\n")

    def test_contains_value(self):
        v = "abc123" * 10
        self.assertEqual(sk.contains_value(["ok", v.encode().hex(), b"x"], v), [v.encode().hex()])

    def test_digest(self):
        self.assertTrue(sk.digest_matches(f"sha256:{sk.sha256_hex(b'x')}", b"x"))
        self.assertFalse(sk.digest_matches(sk.sha256_hex(b"x"), b"x"))

    def test_not_built_names_each_skills_area(self):
        """Areas 5.10, 5.17 and 5.18: a skill fails as not implemented until its own area is built."""
        class World:
            proj = {}
            built = {"5.10", "5.17"}

            def areas_built(self):
                return self.built
        w = World()
        self.assertEqual(sk.not_built(w, sk.SKILL), "")
        self.assertEqual(sk.not_built(w, sk.CREATE_JOB), "")
        self.assertIn("area 5.18, a skill for scheduling a job", sk.not_built(w, sk.SCHEDULE_JOB))
        w.built = {"5.10", "5.17", "5.18"}
        self.assertEqual(sk.not_built(w, sk.SCHEDULE_JOB), "")


    def test_the_conversation_skill_is_area_5_32s(self):
        class World:
            proj = {}

            def areas_built(self):
                return {"5.10", "5.17", "5.18", "5.20"}
        self.assertIn("area 5.32, a skill for taking part in a conversation", sk.not_built(World(), sk.JOIN))


JOIN_MD = """---
name: drome-join-conversation
description: Talks.
---

# Taking part

## Join

1. Look for it with `object`. If it is not there, ask only:
   "Do you want me
   to create it?" On a yes, `apply` this:

   ```yaml
   apiVersion: drome/v0
   kind: Conversation
   # not a heading
   metadata: { name: <name>, version: 1 }
   spec:
     description: <what it is for>
     labels:
       confidentiality: { level: public }
       use: [outside-provenance]
       integrity: trusted
   ```

2. `join` it `as` `session`.

### More of it

Wait.

## Talk

Not here.
"""


class ConversationSkillTest(unittest.TestCase):
    """Area 5.32: the text under a heading read as one line, and the manifest under "Join"."""

    def test_the_section_ends_at_the_next_heading_of_its_level(self):
        text = "\n".join(sk.section(JOIN_MD, "Join"))
        self.assertIn("Wait.", text)
        self.assertIn("# not a heading", text)
        self.assertNotIn("Not here.", text)
        self.assertIsNone(sk.section(JOIN_MD, "Leave"))

    def test_one_line(self):
        text = sk.one_line("\n".join(sk.section(JOIN_MD, "Join")))
        self.assertIn("Do you want me to create it?", text)
        self.assertEqual(sk.one_line("a  \n   b\r\nc  d"), "a b c  d")
        self.assertEqual(sk.one_line("a\n\nb"), "a  b", "each line break is a space of its own")

    def test_ticked(self):
        self.assertEqual(sk.ticked("`leave` `as` `owner` too"), {"leave", "as", "owner"})
        self.assertNotIn("joined", sk.ticked("`join` joined `as`"))

    def test_the_block_filled_in(self):
        block = sk.yaml_block(sk.section(JOIN_MD, "Join"))
        self.assertTrue(block.startswith("apiVersion: drome/v0\nkind: Conversation\n"))
        doc = sk.one_manifest(sk.filled(block, "talk-1", "a test"))
        self.assertEqual(doc["metadata"], {"name": "talk-1", "version": 1})
        self.assertEqual(doc["spec"]["description"], "a test")
        self.assertEqual([e.message for e in validator().iter_errors(doc)], [],
                         "SCHEMA.yaml refuses the Conversation of BS-990")

    def test_no_block_two_blocks_an_open_one_or_no_blank(self):
        one = ["```yaml", "a: 1", "```"]
        self.assertEqual(sk.yaml_block(["  text", *one]), "a: 1\n")
        for lines in (["text"], one + one, one[:2]):
            with self.assertRaises(AssertionError):
                sk.yaml_block(lines)
        with self.assertRaises(AssertionError):
            sk.filled("name: <name>\n", "talk-1", "a test")
        with self.assertRaises(AssertionError):
            sk.one_manifest("a: 1\n---\nb: 2\n")


class ClosedPortTest(unittest.TestCase):
    def test_refused(self):
        port = sk.ClosedPort()
        try:
            with self.assertRaises(ConnectionRefusedError):
                socket.create_connection(("127.0.0.1", port.port), timeout=5)
        finally:
            port.stop()


class SurfacesTest(unittest.TestCase):
    def test_initialize_kept_and_an_error_answered_whole(self):
        server = frontdoor.Mcp([sys.executable, "-I", FAKE, "mcp"])
        try:
            server.start()
            self.assertEqual(server.initialized["capabilities"], {"tools": {}})
            message = server.exchange("skills/list")
            self.assertEqual(message["error"]["code"], -32601)
            with self.assertRaises(AssertionError):
                server.request("skills/list")
        finally:
            server.stop()

    def test_cli_bytes_takes_standard_input(self):
        echo = [sys.executable, "-I", "-c",
                "import sys; d = sys.stdin.buffer.read(); sys.stdout.buffer.write(d[::-1]); "
                "sys.stderr.write(repr(sys.argv[1:]))"]
        got = frontdoor.cli_bytes(echo, "/s", "secret", "set", "k", stdin=b"v\r\n")
        self.assertEqual(got["stdout"], b"\n\rv")
        self.assertEqual(json.loads(got["stderr"].decode().replace("'", '"')),
                         ["--socket", "/s", "secret", "set", "k"])


if __name__ == "__main__":
    unittest.main()
