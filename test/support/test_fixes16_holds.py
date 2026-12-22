# SPDX-License-Identifier: Apache-2.0
"""Self-test of areas 5.28 to 5.30's support, on its own, before any step relies on it: every
manifest its steps can build validates against SCHEMA.yaml (the objects of the ten kinds a delete
ends, the Schedules and jobs a listing holds, the jobs and the Schedule that name a deleted Check,
the outside Conversation of `pa`), and what the steps read of an answer (support/listings.py,
support/object_deletes.py, support/withdrawals.py).

    python -m unittest discover -s test/support -t test -p test_fixes16_holds.py -v

Nothing here needs drome: what the support would declare is caught where it would be applied.
"""
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import agoras as av  # noqa: E402
from support import listings as ls  # noqa: E402
from support import object_deletes as od  # noqa: E402
from support import objects as ob  # noqa: E402
from support import projects as pj  # noqa: E402
from support import templates as tp  # noqa: E402
from support import withdrawals as wd  # noqa: E402
from support.test_manifests import CLASSES, Endpoint, validator  # noqa: E402
from support.world import World  # noqa: E402


class Manifests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fixes16-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.classes = dict(CLASSES)
        w.doubles = {t: Endpoint(f"mcp://127.0.0.1:{9000 + i}/mcp")
                     for i, t in enumerate(CLASSES) if CLASSES[t] != "sandbox"}
        for name in ("tm", ob.SERVER, ls.HELD_SERVER):
            w.doubles[name] = Endpoint("http://127.0.0.1:9100/v1")
        w.doubles[pj.SINK] = Endpoint("mcp://127.0.0.1:9200/mcp")
        w.models = ["tm"]
        w.job_name, w.node_name = "j1", "n1"
        w.ensure_channel = lambda: None
        self.w = w
        self.applied = []

        def registered(_w, _user, manifest):
            self.applied.append(manifest)
            return {"outcome": "registered", "version": manifest["metadata"]["version"]}
        for target, name, new in ((pj, "registered", registered), (pj, "ensure_accept", lambda *_: None),
                                  (tp, "prepare", lambda *_: None), (av, "require", lambda *_: None)):
            p = mock.patch.object(target, name, new)
            p.start()
            self.addCleanup(p.stop)

    def assertValid(self, manifest):
        errors = sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def test_the_objects_a_delete_ends(self):
        w = self.w
        od.hold_model(w, ls.SHARED, "tm-x") if False else None
        od.hold_tool(w, ls.PA, "t1")
        od.hold_check(w, ls.PA, "c1")
        od.hold_policy(w, ls.PA, "pol")
        od.hold_secret(w, ls.PA, "k")
        od.hold_conversation(w, ls.PA, "cv")
        od.hold_role(w, ls.PA, "r1")
        od.hold_template(w, ls.PA, "tp")
        kinds = [m["kind"] for m in self.applied]
        self.assertEqual(kinds, ["Tool"] * 2 + ["Check"] * 2 + ["Policy"] * 2 + ["Secret"] * 2 + ["Conversation"]
                         + ["Role"] * 2 + ["Template"] * 2)
        for m in self.applied:
            with self.subTest(kind=m["kind"], version=m["metadata"]["version"]):
                self.assertEqual(m["metadata"]["project"], ls.PA)
                self.assertValid(m)
        for name in ("t1", "c1", "pol", "k", "r1", "tp"):
            self.assertEqual(od.obj(w, name)["versions"], [1, 2])
        self.assertEqual(od.obj(w, "cv")["versions"], [1])
        values = od.state(w)["values"]["k"]
        self.assertEqual([len(values[v]) for v in (1, 2)], [32, 32])
        self.assertNotEqual(values[1], values[2])
        self.assertEqual(od.last(w)["name"], "tp")

    def test_a_model_of_the_objects_step_is_taken_as_it(self):
        w = self.w
        with mock.patch.object(ob, "ensure_project", lambda *_: None):
            rec = od.hold_model(w, ls.PA, "tm")
        self.assertEqual((rec["kind"], rec["versions"]), ("Model", [1, 2]))
        for m in self.applied:
            self.assertValid(m)
        self.assertEqual(od.apply_next(w, rec), 3)
        self.assertEqual(self.applied[-1]["metadata"], {"name": "tm", "version": 3, "project": ls.PA})
        self.assertValid(self.applied[-1])

    def test_schedules_and_the_manifests_that_name_a_check(self):
        w = self.w
        for m in (ls.schedule_manifest(w, "s1", ls.PA, 1, "tm"), od.job_naming(w, "j-naming", ls.PA, "c1"),
                  od.job_naming(w, "j-naming", ls.PA, "c1@1"), od.schedule_naming(w, "s-naming", ls.PA, "c1"),
                  ls.dataset_manifest(w, "ds", ls.PA)):
            with self.subTest(kind=m["kind"], name=m["metadata"]["name"]):
                self.assertEqual(m["metadata"]["project"], ls.PA)
                self.assertValid(m)
        s = ls.schedule_manifest(w, "s1", ls.PA, 2, "tm")
        self.assertEqual(s["spec"]["trigger"], {"manual": True})
        self.assertEqual(s["spec"]["job"]["nodes"][0]["model"], "tm")
        named = od.schedule_naming(w, "s-naming", ls.PA, "c1")["spec"]["job"]["nodes"][0]
        self.assertEqual(named["output"], {"checks": ["c1"], "strength": "executable"})

    def test_the_jobs_that_use_what_is_outside(self):
        w = self.w
        from support import exports as ex
        for spec in ({"model": "om", "tools": [wd.READS]}, {"model": "tm", "tools": ["ot"]},
                     {"model": "tm", "tools": [], "agora": ["oc"]}):
            with self.subTest(spec=spec):
                self.assertValid(ex.job_doc(w, wd.JOB, wd.PA, [(wd.NODE, spec)]))
        m = av.conversation_manifest("oc", 1, wd.PA, av.INTERNAL, "mcp://127.0.0.1:9300/mcp", "agora-token-pa", True)
        self.assertValid(m)
        secret = av.secret_manifest("agora-token-pa", "t" * 20)
        secret["metadata"]["project"] = wd.PA
        self.assertValid(secret)


class Reading(unittest.TestCase):
    def test_a_surface_names_its_filters_alike(self):
        self.assertEqual(ls.query(kind="Job", all=True, project=None, limit=2), "?kind=Job&all=true&limit=2")
        self.assertEqual(ls.query(all=False), "")
        self.assertEqual(ls.flags(kind="Job", all=True, project=None, limit=2), ["--kind", "Job", "--all", "--limit", "2"])
        self.assertEqual(ls.given(kind="Job", all=False, project=None), {"kind": "Job"})
        self.assertEqual(ls.surface_of("through the Python client"), ls.LIB)
        with self.assertRaises(AssertionError):
            ls.surface_of("through the Python library")
        self.assertIsNone(ls.project_for(ls.MEMBER))
        self.assertEqual(ls.project_for(ls.OWNER), ls.PA)

    def test_a_word_is_named_whole(self):
        self.assertTrue(ls.names("bad-kind: jobs are listed by `views`", "views"))
        self.assertFalse(ls.names("bad-kind: jobs are listed by `views`", "view"))
        self.assertTrue(ls.names('{"error": "in-use", "reasons": ["cancel it first"]}', "cancel"))
        self.assertFalse(ls.names("the Schedule is cancelled", "cancel"))
        self.assertTrue(ls.names('{"schedules": ["s1"]}', "s1"))
        self.assertFalse(ls.names('{"schedules": ["s10"]}', "s1"))

    def test_a_refusal(self):
        got = {"refused": True, "answer": {"error": "bad-kind", "reasons": ["a Job is read by view"]}}
        self.assertEqual(ls.refusal_problems(got, "bad-kind", "view"), [])
        self.assertEqual(len(ls.refusal_problems(got, "bad-kind", "views")), 1)
        self.assertEqual(len(ls.refusal_problems(dict(got, refused=False), "bad-kind")), 1)
        self.assertEqual(len(ls.refusal_problems(got, "not-found")), 1)

    def test_times(self):
        now = time.time()
        at = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now)) + ".000Z"
        self.assertEqual(ls.deleted_problems("x", {"at": at}, (now - 1, now + 1)), [])
        self.assertEqual(len(ls.deleted_problems("x", {"at": at}, (now + 60, now + 61))), 1)
        self.assertEqual(len(ls.deleted_problems("x", None, (now - 1, now + 1))), 1)
        self.assertEqual(len(ls.deleted_problems("x", {"at": "yesterday"}, (now - 1, now + 1))), 1)
        self.assertAlmostEqual(ls.moment("2026-11-24T10:00:00Z"), ls.moment("2026-11-24T10:00:00.000Z"))
        doc = {"kind": "Model", "name": "tm", "version": 2, "deleted": {"at": at}, "digest": "2026abcd" * 8}
        self.assertEqual([t for t, _ in od.times_in(doc)], [at])
        got = {"refused": False, "answer": doc, "asked": now - 1, "answered": now + 1}
        self.assertEqual(od.answer_problems(got, "Model", "tm", 2), [])
        self.assertEqual(len(od.answer_problems(got, "Model", "tm", 3)), 1)
        self.assertEqual(len(od.answer_problems(dict(got, asked=now + 60, answered=now + 61), "Model", "tm", 2)), 1)

    def test_first_json(self):
        self.assertEqual(ls.first_json("", 'drome: refused\n{"error": "in-use"}\n'), {"error": "in-use"})
        self.assertIsNone(ls.first_json("usage: drome <command>", ""))

    def test_an_entry_is_found_once(self):
        found = [{"kind": "Model", "name": "tm", "project": "pa", "version": 2},
                 {"kind": "Check", "name": "tm", "project": "pa", "version": 1}]
        self.assertEqual(ls.entry_of(found, "Model", "tm", "pa")["version"], 2)
        self.assertIsNone(ls.entry_of(found, "Model", "tm", "pb"))
        with self.assertRaises(AssertionError):
            ls.entry_of(found + found[:1], "Model", "tm", "pa")

    def test_an_approval_ended_and_a_version_named(self):
        r = {"kind": "Tool", "name": "ot", "version": 2, "digest": "sha256:" + "a" * 64, "project": "pa",
             "ended": {"at": "2026-11-24T10:00:00.000Z", "by": "owner", "why": "withdrawn"}}
        self.assertEqual(wd.record_problems(r), [])
        self.assertEqual(wd.ended_problems(r, "owner", "withdrawn"), [])
        self.assertEqual(len(wd.ended_problems(r, "owner", "deleted")), 1)
        self.assertEqual(len(wd.ended_problems(r, "tester", "withdrawn")), 1)
        self.assertEqual(len(wd.ended_problems({"kind": "Tool"}, None, "withdrawn")), 1)
        self.assertEqual(wd.of([r, dict(r, version=1)], "ot", 2), [r])
        self.assertTrue(wd.names_version("approval-withdrawn: the Model om@3", "om", 3))
        self.assertTrue(wd.names_version('{"object": "om", "version": 3}', "om", 3))
        self.assertFalse(wd.names_version('{"object": "om", "version": 31}', "om", 3))


if __name__ == "__main__":
    unittest.main()
