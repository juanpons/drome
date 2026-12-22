# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/outside.py, area 5.9's: what each surface is asked as each user, how its
answer is read, the binary another user can run, and how approvals are compared. No drome is
needed."""
import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import outside as oa

DIGEST = "ab" * 32


class Built:
    """A World as far as these helpers ask it: drome's binary and socket, and what is built."""

    def __init__(self, binary, built=("5.9",)):
        self.drome = mock.Mock(bin=Path(binary), socket=Path("/run/test/drome.sock"))
        self.built = set(built)
        self.proj = {}

    def areas_built(self):
        return self.built


class Surfaces(unittest.TestCase):
    def setUp(self):
        self.w = Built("/opt/drome/bin/drome")

    def test_the_owner_runs_the_binary_and_a_member_runs_it_with_sudo(self):
        got = oa.prefix(self.w, "owner")
        self.assertEqual((len(got), Path(got[0])), (1, Path("/opt/drome/bin/drome")))
        with mock.patch.object(oa, "readable_binary", return_value=Path("/tmp/x/drome")):
            got = oa.prefix(self.w, "member-1")
        self.assertEqual(got[:4], ["sudo", "-n", "-u", "person-1"])
        self.assertEqual(Path(got[4]), Path("/tmp/x/drome"))
        with mock.patch.object(oa, "readable_binary", return_value=Path("/tmp/x/drome")):
            got = oa.prefix(self.w, "member-2")
        self.assertEqual(got[:4], ["sudo", "-n", "-u", "person-2"])
        with self.assertRaises(AssertionError):
            oa.user_of("member-3")

    def test_the_cli_is_asked_with_the_version_and_project_only_when_given(self):
        calls = []

        def cli(w, who, *args):
            calls.append((who, args))
            return {"status": 0, "stdout": "{}", "stderr": "", "json": {"kind": "Tool"}}

        with mock.patch.object(oa, "cli", cli):
            oa.approve(self.w, "owner", "the CLI", "Tool", "to", 1, "pa")
            oa.approve(self.w, "owner", "the CLI", "Tool", "to", None, "pa")
            oa.approve(self.w, "member-1", "the CLI", "Model", "tm", 2, None)
        self.assertEqual(calls, [("owner", ("approve", "Tool", "to", "1", "--project", "pa")),
                                 ("owner", ("approve", "Tool", "to", "--project", "pa")),
                                 ("member-1", ("approve", "Model", "tm", "2"))])

    def test_the_mcp_server_is_asked_with_the_version_and_project_only_when_given(self):
        calls = []

        def mcp(w, who, tool, arguments):
            calls.append((who, tool, arguments))
            return {"isError": False, "text": "{}", "json": {}}

        with mock.patch.object(oa, "mcp_call", mcp):
            oa.approve(self.w, "owner", "the MCP server", "Model", "tm", 1, "pa")
            oa.approve(self.w, "owner", "the MCP server", "Tool", "to", 1, None)
        self.assertEqual(calls, [
            ("owner", "approve", {"kind": "Model", "name": "tm", "version": 1, "project": "pa"}),
            ("owner", "approve", {"kind": "Tool", "name": "to", "version": 1})])

    def test_a_refusal_is_an_answer_and_no_json_is_not_built(self):
        refusal = {"error": "refused", "reasons": ["not-the-owner"]}
        got = oa.answer(self.w, "the CLI", "approve", {"status": 1, "stdout": "", "stderr": "", "json": refusal})
        self.assertEqual(got, {"surface": "the CLI", "refused": True, "answer": refusal})
        got = oa.answer(self.w, "the MCP server", "approve", {"isError": True, "text": "", "json": refusal})
        self.assertTrue(got["refused"])
        w = Built("/opt/drome", built=())
        for raw in ({"status": 2, "stdout": "usage", "stderr": "", "json": None},
                    {"status": 2, "stdout": "{}", "stderr": "", "json": {}}):
            with self.assertRaisesRegex(AssertionError, "^not implemented: drome's build does not list area 5.9"):
                oa.answer(w, "the CLI", "approve", raw)
        with self.assertRaisesRegex(AssertionError, "^not implemented"):
            oa.answer(w, "the MCP server", "approve", {"isError": True, "text": "no tool", "json": None})
        with self.assertRaisesRegex(AssertionError, "^`drome approve`"):
            oa.answer(self.w, "the CLI", "approve", {"status": 2, "stdout": "", "stderr": "", "json": None})


class Records(unittest.TestCase):
    def record(self, **over):
        r = {"kind": "Tool", "name": "to", "version": 1, "digest": DIGEST, "project": "pa",
             "by": "tester", "at": "2026-10-20T00:00:00Z"}
        r.update(over)
        return r

    def test_a_record_names_its_five_fields(self):
        self.assertEqual(oa.record_problems(self.record()), [])
        self.assertTrue(oa.record_problems(self.record(digest=None)))
        self.assertTrue(oa.record_problems(self.record(digest="xyz")))
        self.assertTrue(oa.record_problems(self.record(version="1")))
        self.assertTrue(oa.record_problems(self.record(kind="Skill")))
        self.assertTrue(oa.record_problems("to"))

    def test_records_compare_by_their_five_fields_in_any_order(self):
        a, b = self.record(), self.record(kind="Model", name="tm", project="pb")
        self.assertEqual(oa.comparable([a, b]), oa.comparable([dict(b, at="later"), a]))
        self.assertNotEqual(oa.comparable([a, b]), oa.comparable([a, dict(b, version=2)]))
        self.assertEqual(oa.key(a), ("Tool", "to", 1, "pa"))
        self.assertTrue(oa.is_digest(DIGEST))
        self.assertTrue(oa.is_digest("sha256:" + DIGEST))
        self.assertFalse(oa.is_digest(DIGEST.upper()))
        self.assertFalse(oa.is_digest("sha256:" + DIGEST.upper()))
        self.assertFalse(oa.is_digest("sha256:" + DIGEST[:-2]))
        self.assertFalse(oa.is_digest("sha512:" + DIGEST))
        self.assertEqual(oa.record_problems(self.record(digest="sha256:" + DIGEST)), [])


@unittest.skipUnless(hasattr(os, "getuid"), "a binary other users run is linked on Linux")
class ReadableBinary(unittest.TestCase):
    def test_the_binary_is_linked_once_per_build_where_every_user_reads_it(self):
        tmp = Path(tempfile.mkdtemp(prefix="outside-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        private = tmp / "home"
        private.mkdir(mode=0o700)
        binary = private / "drome"
        binary.write_bytes(b"#!/bin/sh\necho drome\n")
        binary.chmod(0o700)
        with mock.patch.object(oa, "BINARIES", tmp / "shared"):
            first = oa.readable_binary(binary)
            again = oa.readable_binary(binary)
            self.assertEqual(first, again)
            self.assertEqual(first.read_bytes(), binary.read_bytes())
            for p in (first, first.parent, first.parent.parent):
                self.assertEqual(stat.S_IMODE(p.stat().st_mode) & 0o005, 0o005, p)
            os.utime(binary, ns=(1, 1))
            rebuilt = oa.readable_binary(binary)
            self.assertNotEqual(rebuilt.parent, first.parent)


if __name__ == "__main__":
    unittest.main()
