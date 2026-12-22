# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/exports.py and the steps of area 6.2 (test/steps/exports.py): the manifests they
build against SCHEMA.yaml, the job BS-223 submits refused by the schema as drome must, the scripts
the programs run against a stand-in for `unit`, and the readings of drome's answers. No drome is
needed: the world's API is the recorder of test_projects.py, which admits what validates."""
import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from support import exports as ex
from support import programs
from support import projects as pj
from support.test_manifests import CLASSES, Endpoint, validator
from support.test_projects import Offline, Recorder
from support.world import World

D1, D2 = "a" * 64, "b" * 64
# What the stand-in for `unit` answers GET /v1/attempt with: two inputs, as area 2.1 lists them.
ATTEMPT = json.dumps({"attempt": "x", "inputs": [{"from": "p0", "reference": D1, "digest": D1},
                                                  {"from": "p1", "reference": D2, "digest": D2}]},
                     indent=1)
# `unit`, as a shell script: it logs each of its arguments on a line of its own, then a line
# "--", and answers as drome would: the attempt, a refused tool call, or an empty 200.
STUB = """#!/bin/sh
for a in "$@"; do printf '%s\\n' "$a" >> "$LOG"; done
echo -- >> "$LOG"
case "$1 $2" in
"GET /v1/attempt") printf 'HTTP/1.1 200 OK\\n\\n%s\\n' "$ATTEMPT" ;;
"POST /v1/tool/call") printf 'HTTP/1.1 403 Forbidden\\n\\n{"error": {"code": "label"}}\\n' ;;
call*) ;;
*) printf 'HTTP/1.1 200 OK\\n\\n' ;;
esac
"""


def node_of(doc, name):
    return [n for n in doc["spec"]["nodes"] if n["name"] == name][0]


class ExportsHold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="exports-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.__class__ = Offline
        w._api = Recorder(self)
        w.classes = dict(CLASSES)
        w.doubles = {t: Endpoint(f"mcp://127.0.0.1:{9400 + i}/mcp") for i, t in enumerate(CLASSES)
                     if CLASSES[t] != "sandbox"}
        w.doubles["tm"] = Endpoint("http://127.0.0.1:9490/v1")
        w.models = ["tm"]
        w.built = {"2.5", "6.1", "6.2"}
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        self.w = w

    def assertValid(self, manifest):
        errors = sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def export_job(self, exporter, nodes, inputs):
        """The job the export steps submit, as test/steps/exports.py builds it."""
        from steps import exports as steps
        return steps.export_job(self.w, "jexport", exporter, nodes, inputs)

    def test_the_projects_and_the_pairing(self):
        w = self.w
        ex.projects(w)
        ex.projects(w, accepts=[ex.PA])
        projects = [m for m in w._api.applied if m["kind"] == "Project"]
        self.assertEqual([(m["metadata"]["name"], m["metadata"]["version"]) for m in projects],
                         [("pa", 1), ("pb", 1), ("pb", 2)])
        self.assertNotIn("acceptsExportsFrom", projects[1]["spec"])
        self.assertEqual(projects[2]["spec"]["acceptsExportsFrom"], ["pa"])

    def test_every_job_of_area_6_2(self):
        from steps import exports as steps
        w = self.w
        w.classes[ex.PRIVATE_TOOL] = "reads"
        w.doubles[ex.PRIVATE_TOOL] = Endpoint("mcp://127.0.0.1:9480/mcp")
        w.settings[ex.PRIVATE_TOOL] = {"source": {"confidentiality": {"level": "private",
                                                                      "principal": "p-4711"},
                                                  "use": [], "integrity": "trusted"}}
        self.assertValid(w.tool_manifest(ex.PRIVATE_TOOL))
        private = ex.program(w, programs.emit_unique("p1"), [ex.PRIVATE_TOOL])
        declassify = ex.program(w, ex.inputs_read(), graphRole="declassify",
                                declassifyTo={"confidentiality": {"level": "internal"}})
        exporting = {"touches": "effect", "exportsTo": {"project": "pb", "as": "rep-1"}}
        for held in ("p1", "d1"):  # BS-224, at each row
            doc = self.export_job(exporting, [("p1", private), ("d1", declassify)],
                                  {"e1": [{"from": held}], "d1": [{"from": "p1"}]})
            self.assertValid(doc)
            self.assertEqual(doc["spec"]["result"], "e1")
            self.assertEqual(node_of(doc, "e1")["exportsTo"], {"project": "pb", "as": "rep-1"})
            self.assertEqual(node_of(doc, "d1")["graphRole"], "declassify")
            self.assertEqual(doc["metadata"]["project"], "pa")
            self.assertEqual(doc["spec"]["policy"], "approve-pa")
        for exporter in ({}, {"touches": "effect"}, exporting):  # BS-282, at each row; BS-225
            doc = self.export_job(exporter, [("p0", steps.public_source(w))], {"e1": [{"from": "p0"}]})
            self.assertValid(doc)
        policy = [m for m in w._api.applied if m["kind"] == "Policy"]
        self.assertEqual(len(policy), 1)
        self.assertEqual(policy[0]["spec"]["approvers"], [w.me()])
        self.assertEqual(policy[0]["metadata"]["project"], "pa")
        # BS-283's job, BS-227's, BS-301's and BS-225's reader of its import.
        jobs = [ex.job_doc(w, "j1", "pa", [("n1", ex.program(w, programs.done(), **exporting))],
                           policy=ex.approver_policy(w, "pa")),
                ex.job_doc(w, "jgrant", "pb", [("n1", ex.program(w, programs.done(), ["to"]))]),
                ex.job_doc(w, "jpb", "pb", [("n1", ex.program(w, ex.reads_after_gate("jpb", "n1", D1),
                                                              ["probe-reads"]))]),
                ex.job_doc(w, "jimport", "pb", [("n1", ex.program(w, ex.reads_input_and("jimport", "n1",
                                                                                        "rec-1"),
                                                                  ["probe-reads"]))],
                           {"n1": [{"import": "exp-1"}]})]
        # BS-226's job: a program reading an agent on the outside model.
        jobs.append(ex.job_doc(w, "jmarked", "pa", [("n2", ex.program(w, ex.inputs_read())),
                                                    ("n1", ex.agent("tm"))], {"n2": [{"from": "n1"}]}))
        for doc in jobs:
            with self.subTest(job=doc["metadata"]["name"]):
                self.assertValid(doc)

    def test_the_input_from_another_project_is_refused_by_the_schema_too(self):
        """BS-223: `from` names a node of the job, so SCHEMA.yaml refuses "pa/n1" at the input, as
        drome must beside `other-project`."""
        w = self.w
        doc = ex.job_doc(w, "jreader", "pb", [("n1", ex.program(w, programs.done()))],
                         {"n1": [{"from": "pa/n1"}]})
        errors = list(self.v.iter_errors(doc))
        self.assertTrue(errors)
        self.assertTrue(all(list(e.path)[:4] == ["spec", "nodes", 0, "inputs"] for e in errors),
                        [list(e.path) for e in errors])

    def test_outside_objects(self):
        w = self.w
        w.classes["to"] = "reads"
        w.doubles["to"] = Endpoint("mcp://127.0.0.1:9481/mcp")
        w.settings["to"] = {"outside": True}
        tool = w.tool_manifest("to")
        self.assertIs(tool["spec"]["outside"], True)
        self.assertEqual(tool["metadata"]["project"], "shared")
        self.assertValid(tool)
        w.doubles["mo"] = Endpoint("http://127.0.0.1:9491/v1")
        model = w.model_manifest("mo")
        model["spec"]["outside"] = True
        self.assertValid(model)

    def run_script(self, script):
        """Runs `script` with /bin/sh, `unit` being the stand-in: what it was called with, each call
        a list of its arguments."""
        sh = shutil.which("sh")
        if not sh:
            self.skipTest("no sh on this host")
        unit = Path(self.tmp) / "unit"
        unit.write_bytes(STUB.encode())
        unit.chmod(unit.stat().st_mode | stat.S_IEXEC)
        log = Path(self.tmp) / "calls"
        env = dict(os.environ, LOG=str(log), ATTEMPT=ATTEMPT)
        # The script's own exit is the attempt's; what matters is what it called.
        subprocess.run([sh, "-c", script.replace(programs.UNIT, str(unit).replace("\\", "/"))],
                       env=env, check=False, timeout=30, stdout=subprocess.DEVNULL)
        calls, current = [], []
        for line in log.read_text(encoding="utf-8").splitlines():
            if line == "--":
                calls.append(current)
                current = []
            else:
                current.append(line)
        return calls

    def test_the_exporter_exports_its_first_input_and_reports_the_answer(self):
        calls = self.run_script(ex.exporter("jexport", "e1"))
        self.assertEqual(calls[0], ["GET", "/v1/attempt"])
        self.assertEqual(calls[1:3], [["GET", f"/v1/artifacts/{D1}"], ["GET", f"/v1/artifacts/{D2}"]])
        self.assertEqual(calls[3][:2], ["POST", "/v1/tool/call"])
        self.assertEqual(json.loads(calls[3][2]), {"tool": "drome_export", "arguments": {"reference": D1}})
        report = calls[4]
        self.assertEqual(report[:2], ["call", programs.REPORTER])
        args = dict(a.split("=", 1) for a in report[2:])
        self.assertEqual((args["report"], args["job"], args["node"]), ("export", "jexport", "e1"))
        self.assertEqual(args["status"], "HTTP/1.1 403 Forbidden")
        self.assertEqual(json.loads(args["body"]), {"error": {"code": "label"}})
        self.assertTrue(ex.refused(args))
        ex.assert_refused(args, "the export", "label")
        self.assertEqual(calls[5][:2], ["POST", "/v1/output"])

    def test_the_reader_of_an_import_reads_it_and_then_the_record(self):
        calls = self.run_script(ex.reads_input_and("jimport", "n1", "rec-1"))
        self.assertEqual(calls[1], ["GET", f"/v1/artifacts/{D1}"])
        self.assertEqual(dict(a.split("=", 1) for a in calls[2][2:])["report"], "artifact")
        self.assertEqual(json.loads(calls[3][2]), {"tool": "drome_read", "arguments": {"reference": "rec-1"}})
        self.assertEqual(dict(a.split("=", 1) for a in calls[4][2:])["report"], "record")

    def test_the_reader_after_its_gate(self):
        calls = self.run_script(ex.reads_after_gate("jpb", "n1", D1))
        gate = dict(a.split("=", 1) for a in calls[0][2:])
        self.assertEqual((gate["report"], gate["job"]), ("gate", "jpb"))
        self.assertEqual(json.loads(calls[1][2]), {"tool": "drome_read", "arguments": {"reference": D1}})
        self.assertEqual(dict(a.split("=", 1) for a in calls[2][2:])["report"], "read")

    def test_answers_are_read_in_each_shape(self):
        ok = {"status": "HTTP/1.1 200 OK", "body": '{"result": "x"}'}
        self.assertFalse(ex.refused(ok))
        ex.assert_answered(ok, "the export")
        self.assertTrue(ex.refused({"status": "HTTP/1.1 200 OK", "body": '{"error": {"code": "x"}}'}))
        with self.assertRaises(AssertionError):
            ex.refused({"status": "", "body": ""})
        with self.assertRaises(AssertionError):
            ex.assert_refused(ok, "the export")
        rec = {"name": "rep-1", "version": 2, "digest": D2}
        self.assertEqual(ex.newest([{"version": 1}, rec]), rec)
        self.assertEqual(ex.newest({"versions": [{"version": 1}, rec]}), rec)
        self.assertEqual(ex.newest(rec), rec)
        with self.assertRaises(AssertionError):
            ex.newest([])
        self.assertEqual(ex.import_names({"imports": [{"name": "rep-1"}, "exp-1"]}), ["exp-1", "rep-1"])
        self.assertEqual(ex.import_names([]), [])
        self.assertEqual(ex.import_names({"rep-1": {}}), ["rep-1"])
        self.assertEqual(ex.approvals({"approvals": [{"name": "to"}]}), [{"name": "to"}])
        with self.assertRaises(AssertionError):
            ex.approvals("to")

    def test_a_declassification_is_told_from_an_approval_of_a_call(self):
        self.assertTrue(ex.is_declassification({"names": {"artifact": D1, "to": {}}}))
        self.assertFalse(ex.is_declassification({"names": {"call": "c1", "tool": "drome_export"}}))
        self.assertEqual(ex.approve_calls("e1", {"names": {"call": "c1"}}), "allow")
        self.assertIsNone(ex.approve_calls("d1", {"names": {"artifact": D1, "to": {}}}))

    def test_the_step_fails_until_the_area_is_built(self):
        self.w.built = {"2.5", "6.1"}
        with self.assertRaisesRegex(AssertionError, "not implemented"):
            ex.require(self.w)
        self.w.built = {"2.5"}
        with self.assertRaisesRegex(AssertionError, "not implemented"):
            ex.require(self.w)
        self.assertIs(pj.SHARED, "shared")


if __name__ == "__main__":
    unittest.main()
