# SPDX-License-Identifier: Apache-2.0
"""Self-test of batch fixes-17's support, on its own, before any step relies on it: what the steps
of BS-858 read of an Import (support/listings.py), and what those of BS-855 to BS-857 read of a
result's text, of a call that is refused and of what a server wrote, with the test's client that
declares tasks against the test tool server (support/outside_clients.py).

    python -m unittest discover -s test/support -t test -p test_fixes17.py -v

Nothing here needs drome or academia. The batch builds no manifest of a new shape: BS-858's
projects and export jobs are those of areas 5.28 and 6.2.
"""
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import listings as ls  # noqa: E402
from support import outside as oa  # noqa: E402
from support import tool_client as tc  # noqa: E402

A, B = "a" * 64, "b" * 64


def read(answer, refused=False):
    return {"refused": refused, "answer": answer, "surface": "the API", "who": "member-2"}


class Imports(unittest.TestCase):
    def test_member_2_is_person_2(self):
        self.assertEqual(oa.user_of(ls.MEMBER_2), "person-2")
        self.assertIsNone(ls.project_for(ls.MEMBER_2, ls.PB))
        self.assertEqual(ls.project_for(ls.OWNER, ls.PB), ls.PB)

    def test_a_digest_is_found_wherever_the_record_holds_it(self):
        self.assertEqual(ls.hexes("sha256:" + A), A)
        self.assertEqual(ls.hexes(A), A)
        self.assertEqual(ls.digests_in({"digest": "sha256:" + A}), [A])
        self.assertEqual(ls.digests_in({"spec": {"digest": A, "from": {"record": "r"}}, "version": 2}), [A])
        self.assertEqual(ls.digests_in({"versions": [{"digest": A}, {"digest": B}]}), [A, B])
        self.assertEqual(ls.digests_in({"name": "digest", "labels": None}), [])

    def test_a_read_answers_the_digest_of_the_version_asked(self):
        versions = {1: A, 2: B}
        latest = read({"kind": "Import", "name": "report", "version": 2, "digest": "sha256:" + B})
        self.assertEqual(ls.import_read_problems(latest, versions), [])
        self.assertEqual(ls.import_read_problems(read({"spec": {"digest": A}}), versions, 1), [])
        # the latest where version 1 was asked, every version at once, and a refusal
        self.assertTrue(ls.import_read_problems(latest, versions, 1))
        both = read({"versions": [{"digest": A}, {"digest": B}]})
        self.assertIn("another version", " ".join(ls.import_read_problems(both, versions)))
        refused = read({"error": "bad-kind"}, refused=True)
        self.assertIn("refused", ls.import_read_problems(refused, versions)[0])

    def test_the_imports_versions_are_the_apis(self):
        w = types.SimpleNamespace(proj={})
        answer = {"project": "pb", "name": "report",
                  "versions": [{"version": 1, "digest": "sha256:" + A}, {"version": 2, "digest": B}]}
        with mock.patch.object(ls.ob, "client_call", return_value={"refused": False, "answer": answer}) as call:
            self.assertEqual(ls.keep_import(w, "pb", "report", [A, "sha256:" + B]), {1: A, 2: B})
            call.assert_called_with(w, ls.OWNER, "import_record", "pb", "report")
            self.assertEqual(ls.the_import(w)["versions"], {1: A, 2: B})
            with self.assertRaises(AssertionError):
                ls.keep_import(w, "pb", "report", [A])          # one export, two versions
            with self.assertRaises(AssertionError):
                ls.keep_import(w, "pb", "report", [B, A])       # the other order
        with mock.patch.object(ls.ob, "client_call", return_value={"refused": True, "answer": {"error": "x"}}):
            with self.assertRaises(AssertionError):
                ls.import_versions(w, "pb", "report")
        with self.assertRaises(AssertionError):
            ls.the_import(types.SimpleNamespace(proj={}))

    def test_a_delete_is_asked_as_area_5_29_asks_it(self):
        asked = {}

        def call(w, who, surface, area, command, **how):
            asked.update(how, who=who, surface=surface, area=area, command=command)
            return {"refused": True}

        with mock.patch.object(ls, "call", call):
            ls.delete_object(None, ls.OWNER, ls.CLI, "Import", "report", "pb")
        self.assertEqual((asked["command"], asked["area"]), ("delete", "5.28"))
        self.assertEqual(asked["api"], ("DELETE", "/v0/objects/Import/report?project=pb"))
        self.assertEqual(asked["cli"], ["Import", "report", "--project", "pb"])
        self.assertEqual(asked["arguments"], {"kind": "Import", "name": "report", "project": "pb"})
        self.assertEqual(asked["lib"], (("Import", "report"), {"project": "pb"}))


def answer(result=None, error=None):
    message = {"jsonrpc": "2.0", "id": 1}
    message.update({"error": error} if error is not None else {"result": result})
    return {"status": 200, "message": message, "result": result, "error": error, "took": 0.1}


def refusal(text, cls="underspecified", **more):
    return answer(dict({"isError": True, "content": [{"type": "text", "text": text}],
                        "_meta": {tc.CLASS: cls}}, **more))


if __name__ == "__main__":
    unittest.main()
