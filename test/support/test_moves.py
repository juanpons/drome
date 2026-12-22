# SPDX-License-Identifier: Apache-2.0
"""Batch project-delete's support on its own, shown without drome:

    python -m unittest discover -s test/support -t test -v

The route a move is asked at, what keeps a move's answer from naming what FS-985 says, what keeps
an apply's answer from being a refusal that names a deleted Project, and every manifest the
batch's steps build, each valid against specs/SCHEMA.yaml: the Dataset and the outside Model of a
project, the reader of the Dataset, the job of `default`, the Project applied under a deleted
one's name, the Model naming a project or none, and, for BS-986 and BS-987, the Model the owner
applies with weights, the Check and the Policy of its adoption, the job that registers it and the
job of `default` on a Model.
"""
import shutil
import tempfile
import time
import unittest

from support import moves as mv
from support import project_deletes as pd
from support.test_manifests import Endpoint, validator
from support.world import World


class MovePathTest(unittest.TestCase):
    def test_the_route(self):
        self.assertEqual(mv.move_path("Dataset", "ds1", "pa"), "/v0/objects/Dataset/ds1/move?project=pa")
        self.assertEqual(mv.move_path("Project", "pa"), "/v0/objects/Project/pa/move")


def answered(doc, refused=False):
    now = time.time()
    return {"refused": refused, "answer": doc, "asked": now - 1, "answered": now, "surface": "the API"}


def stamp(at=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at or time.time()))


class MoveAnswerTest(unittest.TestCase):
    REC = {"kind": "Dataset", "name": "ds1", "project": "pa", "versions": [1, 2]}

    def doc(self, **more):
        return dict({"kind": "Dataset", "name": "ds1", "version": 2, "from": "pa", "to": "default",
                     "at": stamp()}, **more)

    def test_names_what_it_must(self):
        self.assertEqual(mv.answer_problems(answered(self.doc()), self.REC), [])

    def test_each_field_is_looked_at(self):
        for field, value in (("version", 1), ("from", "default"), ("to", "pa"), ("name", "ds2"),
                             ("kind", "Model")):
            with self.subTest(field=field):
                self.assertEqual(len(mv.answer_problems(answered(self.doc(**{field: value})), self.REC)), 1)
        self.assertEqual(len(mv.answer_problems(answered(self.doc(at=stamp(time.time() - 3600))), self.REC)), 1)

    def test_a_refusal_is_no_answer(self):
        got = answered({"error": "refused", "reasons": ["not-movable"]}, refused=True)
        self.assertIn("refused", mv.answer_problems(got, self.REC)[0])


class NamingTest(unittest.TestCase):
    def test_a_refusal_naming_the_project_and_deleted(self):
        refused = {"outcome": "refused", "reasons": ["the Project pa is deleted"]}
        self.assertEqual(pd.naming_problems(refused, "pa", "deleted"), [])
        self.assertEqual(len(pd.naming_problems(refused, "pb", "deleted")), 1)
        self.assertEqual(len(pd.naming_problems({"outcome": "registered", "version": 2}, "pa", "deleted")), 3)
        whole = {"error": "project-required", "reasons": ["name a project"], "status": 400}
        self.assertEqual(pd.naming_problems(whole, "project-required"), [])


class ManifestsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="moves-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.built = {"1.6", "1.13", "2.5", "6.1", "6.2"}
        w.doubles = {"om1": Endpoint("http://127.0.0.1:9101/v1"), "objects-tm": Endpoint("http://127.0.0.1:9102/v1")}
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        self.w = w

    def assertValid(self, manifest):
        errors = [f"{list(e.absolute_path)}: {e.message[:200]}" for e in self.v.iter_errors(manifest)]
        self.assertEqual(errors, [], manifest)

    def test_the_dataset_of_a_project_at_two_versions(self):
        got = [mv.dataset_manifest(self.w, "pa", "ds1") for _ in range(2)]
        self.assertEqual([m["metadata"]["version"] for m in got], [1, 2])
        for m in got:
            self.assertEqual(m["metadata"]["project"], "pa")
            self.assertValid(m)

    def test_the_outside_model_of_a_project(self):
        m = mv.outside_manifest(self.w, "pa", "om1")
        self.assertEqual((m["metadata"]["project"], m["spec"]["outside"]), ("pa", True))
        self.assertValid(m)

    def test_the_jobs(self):
        doc = mv.default_doc(self.w, "ds1", "om1")
        self.assertEqual(doc["metadata"]["project"], "default")
        self.assertEqual(doc["spec"]["nodes"][0]["inputs"], [{"dataset": "ds1"}])
        self.assertValid(doc)
        node = mv.reader_doc_node(self.w, "j1", ["a" * 64, "b" * 64])
        reader = self.w.job_doc("j1", [("n1", node)])
        reader["spec"]["nodes"][0]["inputs"] = [{"dataset": "ds1"}]
        self.assertValid(reader)

    def test_the_registered_model_of_a_project(self):
        w = self.w
        w.channel = None
        model = mv.weights_model_manifest("pa", "rm", "a" * 64)
        self.assertEqual((model["metadata"]["project"], model["metadata"]["version"]), ("pa", 1))
        self.assertNotIn("endpoint", model["spec"])
        self.assertValid(model)
        store = mv.dataset_manifest(w, "pa", mv.WEIGHTS_DATASET.format("rm"))
        self.assertValid(store)
        check = mv.weights_check_manifest(w, "pa", "rm")
        self.assertEqual((check["metadata"]["name"], check["metadata"]["project"]), ("chk-weights-rm", "pa"))
        self.assertValid(check)
        policy = mv.adoption_policy_manifest(w, "pa", "rm")
        self.assertEqual(policy["spec"]["adoption"][0]["cases"], [{"check": "chk-weights-rm"}])
        self.assertValid(policy)
        doc = mv.registering_doc(w, "j2", "pa", "rm", mv.weights_text("rm", True))
        self.assertEqual((doc["metadata"]["project"], doc["spec"]["policy"], doc["spec"]["result"]),
                         ("pa", "adopt-rm", "g1"))
        g1 = doc["spec"]["nodes"][0]
        self.assertEqual((g1["registers"], g1["inputs"]), ({"kind": "Model", "name": "rm"}, [{"from": "p1"}]))
        self.assertValid(doc)

    def test_the_weights_and_their_check(self):
        passing, failing = mv.weights_text("rm", True), mv.weights_text("rm", False)
        self.assertIn("pass:rm:1", passing)
        self.assertNotIn("pass:rm:1", failing)
        self.assertNotEqual(passing, mv.weights_text("rm", True))
        self.assertIn("pass:rm:1", mv.weights_check_script("rm"))

    def test_the_job_of_default_on_a_model(self):
        doc = mv.model_job_doc(self.w, "om1")
        self.assertEqual((doc["metadata"]["project"], doc["spec"]["nodes"][0]["model"]), ("default", "om1"))
        self.assertValid(doc)

    def test_what_is_applied_around_a_deleted_project(self):
        project = pd.project_manifest(self.w, "pa", 3)
        self.assertEqual(project["metadata"], {"name": "pa", "version": 3})
        self.assertValid(project)
        named = pd.model_manifest(self.w, "tm-of-deleted", "pa")
        self.assertEqual(named["metadata"]["project"], "pa")
        self.assertValid(named)
        none = pd.model_manifest(self.w, "tm-alone")
        self.assertNotIn("project", none["metadata"])
        self.assertValid(none)


if __name__ == "__main__":
    unittest.main()
