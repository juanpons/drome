# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/datasets.py and the steps of area 7.1 (test/steps/datasets.py): the manifests
they build against SCHEMA.yaml, the programs that append, and the readings of drome's answers. No
drome is needed: the world's API is the recorder of test_projects.py, which admits what validates,
with this area's reads answered from what each test gives it."""
import json
import shutil
import tempfile
import unittest

from support import datasets as ds
from support import exports as ex
from support.test_manifests import CLASSES, Endpoint, validator
from support.test_projects import Offline, Recorder
from support.world import REPORTER, World

D1, D2 = "1" * 64, "2" * 64


def node_of(doc, name):
    return [n for n in doc["spec"]["nodes"] if n["name"] == name][0]


def record(seq, kind, **body):
    return {"seq": seq, "kind": kind, "at": "2026-10-08T00:00:00.000Z", "body": body,
            "hash": f"{seq:064x}", "prev": f"{seq - 1:064x}"}


class Reads(Recorder):
    """The recorder, answering imports, the reads of a Dataset and the logs from what a test sets."""

    def __init__(self, test):
        super().__init__(test)
        self.imports, self.answers, self.logs, self.seams = [], {}, {}, []

    def import_artifact(self, dataset, data):
        self.imports.append((dataset, data))
        return dict({"digest": f"{len(self.imports):064x}", "dataset": dataset, "version": 1, "item": 1},
                    **self.answers.get("import", {}))

    def dataset(self, name):
        return self.answers["dataset"]

    def dataset_version(self, name, v):
        return self.answers["versions"][v]

    def view(self, job=None, show="all", after=0):
        assert show == "log", show
        return {"records": self.logs.get(job, [])}

    def labels(self, digest):
        return {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}

    def seam(self, name, *args, **kwargs):
        self.seams.append((name, args, kwargs))


class DatasetsHold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="datasets-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.__class__ = Offline
        w._api = Reads(self)
        w.classes = dict(CLASSES)
        w.doubles = {t: Endpoint(f"mcp://127.0.0.1:{9700 + i}/mcp") for i, t in enumerate(CLASSES)
                     if CLASSES[t] != "sandbox"}
        w.doubles["tm"] = Endpoint("http://127.0.0.1:9790/v1")
        w.models = ["tm"]
        w.built = {"2.5", "6.1", "6.2", "7.1"}
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        self.w = w

    def assertValid(self, manifest):
        errors = sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def test_every_manifest_of_area_7_1(self):
        """ds-history, internal then public; the Dataset private to p-4711; jap with and without its
        input; BS-236's two jobs; and jr."""
        w = self.w
        ds.history(w)
        ds.declare(w, ds.HISTORY, ds.PUBLIC)
        from support import erasure as er
        er.dataset(w, ds.PRIVATE_DATASET, "p-4711")
        datasets = [m for m in w._api.applied if m["kind"] == "Dataset"]
        self.assertEqual([(m["metadata"]["name"], m["metadata"]["version"]) for m in datasets],
                         [(ds.HISTORY, 1), (ds.HISTORY, 2), (ds.PRIVATE_DATASET, 1)])
        self.assertEqual(datasets[0]["spec"]["labels"], ds.INTERNAL)
        self.assertEqual(datasets[1]["spec"]["labels"], ds.PUBLIC)
        ds.declare_appender(w, ds.HISTORY)
        ds.appender(w)["appends"] = [[ds.content("a")], [ds.content("b"), ds.content("c", supersedes=1)]]
        plain = ds.appender_doc(w)
        ds.appender(w)["reads"].append(ds.PRIVATE_DATASET)
        reading = ds.appender_doc(w)
        docs = [plain, reading, ds.trying_doc(w, "jdn", "dn", {}),
                ds.trying_doc(w, "jen", "en", {"touches": "effect"}), ds.reader_doc(w)]
        for doc in docs:
            with self.subTest(job=doc["metadata"]["name"]):
                self.assertValid(doc)
                self.assertEqual(doc["metadata"]["project"], ds.DEFAULT)
        ap1 = node_of(plain, ds.APPENDER)
        self.assertEqual((ap1["touches"], ap1["appendsTo"], ap1["tools"]), ("effect", ds.HISTORY, [REPORTER]))
        self.assertNotIn("approval", ap1)
        self.assertNotIn("inputs", ap1)
        self.assertEqual(node_of(reading, ds.APPENDER)["inputs"], [{"dataset": ds.PRIVATE_DATASET}])
        self.assertNotIn("touches", node_of(docs[2], "dn"))
        self.assertNotIn("appendsTo", node_of(docs[3], "en"))
        self.assertEqual(node_of(docs[3], "en")["touches"], "effect")
        jr = docs[4]
        self.assertEqual(jr["spec"]["result"], ds.RESULT)
        self.assertEqual(node_of(jr, ds.RESULT)["inputs"], [{"from": ds.HELD}, {"dataset": ds.HISTORY}])
        self.assertEqual(node_of(jr, ds.HELD)["inputs"], [{"dataset": ds.HISTORY}])

    def test_the_appending_program(self):
        """Each append is one call of drome_append with its items, reported, then an output."""
        a, b = [ds.content("a")], [ds.content("b"), ds.content("c", supersedes=1)]
        script = ds.appending(ds.APPEND_JOB, ds.APPENDER, [a, b], reads=True)
        self.assertTrue(script.startswith(ex.inputs_read()))
        for items in (a, b):
            body = json.dumps({"tool": "drome_append", "arguments": {"items": items}})
            self.assertIn(ds.append_request(items), script)
            self.assertIn(body, script)
        self.assertEqual(script.count("report=append"), 2)
        self.assertIn("/v1/output", script.split(";")[-2] + script.split(";")[-1])
        self.assertEqual(b[1]["supersedes"], 1)
        self.assertNotEqual(ds.content("x")["content"], ds.content("x")["content"])
        self.assertNotIn(ex.inputs_read(), ds.appending(ds.APPEND_JOB, ds.APPENDER, [a]))

    def test_the_background_reads_drome_s_answer(self):
        w = self.w
        got = ds.history(w)
        self.assertEqual(ds.first(w)["digest"], got["digest"])
        self.assertEqual(w.imported[ds.HISTORY], [got["digest"]])
        w2 = self.w
        w2._api.answers["import"] = {"version": 3}
        with self.assertRaises(AssertionError) as e:
            ds.history(w2)
        self.assertIn("version 1", str(e.exception))

    def test_a_version_is_read_and_checked(self):
        w = self.w
        w._api.answers["dataset"] = {"name": ds.HISTORY, "project": "default", "version": 2,
                                     "versions": [{"version": 0}, {"version": 1}, {"version": 2}]}
        w._api.answers["versions"] = {1: {"name": ds.HISTORY, "version": 1, "items": [{"item": 1, "digest": D1}]},
                                      2: {"name": ds.HISTORY, "version": 2, "items": []}}
        ds.at_version(w, 2)
        with self.assertRaises(AssertionError):
            ds.at_version(w, 1)
        self.assertEqual(ds.version(w, 1), [{"item": 1, "digest": D1}])
        w._api.answers["versions"][2] = {"version": 1, "items": []}
        with self.assertRaises(AssertionError):
            ds.version(w, 2)

    def test_a_refused_append_is_read_from_the_answer_and_the_log(self):
        w = self.w
        ex.state(w).setdefault("jobs", {})["jdn"] = {"name": "jdn", "project": "default", "answer": {},
                                                     "job": "J1", "nodes": ["dn"]}
        refusal = json.dumps({"outcome": "refused", "call": "c1", "reason": "append-not-declared: dn"})
        w.invocations = lambda target: [{"arguments": {"report": "append", "job": "jdn", "node": "dn",
                                                       "status": "HTTP/1.1 200 OK", "body": refusal}}]
        closing = record(3, "closing", call="c1", target={"kind": "tool", "name": "drome_append"},
                         outcome="refused", reason="append-not-declared: dn is a derivation")
        w._api.logs["J1"] = [record(1, "admitted", nodes=[]), closing]
        ds.assert_refused(w, "jdn", "append-not-declared")
        w._api.logs["J1"] = [closing, record(4, "intent", call="c1", target={"kind": "tool", "name": "drome_append"})]
        with self.assertRaises(AssertionError) as e:
            ds.assert_refused(w, "jdn", "append-not-declared")
        self.assertIn("intent", str(e.exception))
        w._api.logs["J1"] = [record(3, "closing", call="c1", target={"kind": "tool", "name": "drome_append"},
                                    outcome="denied", reason="append-not-declared")]
        with self.assertRaises(AssertionError):
            ds.assert_refused(w, "jdn", "append-not-declared")
        settled = json.dumps({"outcome": "settled", "call": "c1", "result": {"version": 2}})
        w.invocations = lambda target: [{"arguments": {"report": "append", "job": "jdn", "node": "dn",
                                                       "status": "HTTP/1.1 200 OK", "body": settled}}]
        w._api.logs["J1"] = [closing]
        with self.assertRaises(AssertionError):
            ds.assert_refused(w, "jdn", "append-not-declared")

    def test_the_settlement_results_are_read_from_the_answers(self):
        w = self.w
        bodies = [{"outcome": "settled", "call": "c1", "result": {"dataset": ds.HISTORY, "version": 2, "items": [2]}},
                  {"outcome": "settled", "call": "c2", "result": json.dumps({"version": 3})}]
        w.invocations = lambda target: [{"arguments": {"report": "append", "job": ds.APPEND_JOB, "node": ds.APPENDER,
                                                       "status": "HTTP/1.1 200 OK", "body": json.dumps(b)}}
                                        for b in bodies]
        self.assertEqual([r["version"] for r in ds.append_results(w)], [2, 3])

    def test_the_second_delivery_names_the_settled_call(self):
        w = self.w
        ex.state(w).setdefault("jobs", {})[ds.APPEND_JOB] = {"name": ds.APPEND_JOB, "project": "default",
                                                            "answer": {}, "job": "JA", "nodes": [ds.APPENDER]}
        settled = json.dumps({"outcome": "settled", "call": "c7", "result": {"version": 2}})
        w.invocations = lambda target: [{"arguments": {"report": "append", "job": ds.APPEND_JOB,
                                                       "node": ds.APPENDER, "status": "HTTP/1.1 200 OK",
                                                       "body": settled}}]
        w._api.logs["JA"] = [record(1, "intent", call="c7"), record(2, "settlement", call="c7"),
                             record(3, "settlement", call="c8")]
        ds.redeliver(w)
        self.assertEqual(w._api.seams, [("redeliver", ("JA", "c7"), {})])
        got = ds.state(w)["again"]
        self.assertEqual((got["call"], got["before"], got["after"]), ("c7", 2, 2))
        w.invocations = lambda target: [{"arguments": {"report": "append", "job": ds.APPEND_JOB,
                                                       "node": ds.APPENDER, "status": "HTTP/1.1 500 x",
                                                       "body": "oops"}}]
        with self.assertRaises(AssertionError):
            ds.redeliver(w)

    def test_the_reader_is_held_once_admitted(self):
        w = self.w
        w._api.answers["dataset"] = {"name": ds.HISTORY, "version": 1, "versions": [{"version": 0}, {"version": 1}]}
        w._api.raw.apply = lambda manifests: {"objects": [
            {"kind": m["kind"], "name": m["metadata"]["name"], "version": 1,
             "outcome": "admitted" if m["kind"] == "Job" else "registered", "job": "JR", "reasons": []}
            for m in manifests]}
        w.wait_attempt = lambda node, n=1, job=None: "JR-a1"
        self.assertEqual(ds.admit_reader(w), "JR")
        self.assertEqual(w._api.seams, [("hold_attempt", ("JR", ds.HELD), {})])
        ds.release_reader(w)
        self.assertEqual(w._api.seams[-1], ("hold_attempt", ("JR", ds.HELD), {"release": True}))
        with self.assertRaises(AssertionError):
            ds.release_reader(w)


if __name__ == "__main__":
    unittest.main()
