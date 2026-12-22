# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/templates.py and the steps of area 8.2 (test/steps/templates.py): the
Templates, the jobs naming them and the schedule ps1 against SCHEMA.yaml, the jobs the Templates
make once their parameters are in place, and the readings of what drome made, of tm's requests and
of a job's refusal. No drome is needed."""
import copy
import shutil
import tempfile
import unittest
from unittest import mock

from support import templates as tp
from support.records import Log
from support.test_manifests import CLASSES, Endpoint, validator
from support.world import ACCEPT, World

V1 = "price the servers in ${spec}"
V2 = "survey ${spec} again"
PARAMS = {"spec": "srv-1", "cap": 2}


def put(value, params):
    """What drome makes of a Template's value (ARCHITECTURE.md, "Making the job", step 3), for the
    shapes the tests' Templates hold: a whole placeholder takes its parameter with its type, one
    inside text its text."""
    if isinstance(value, dict):
        return {k: put(v, params) for k, v in value.items()}
    if isinstance(value, list):
        return [put(v, params) for v in value]
    if isinstance(value, str):
        m = tp.PLACEHOLDER.fullmatch(value)
        return params[m.group(1)] if m else tp.filled(value, params)
    return value


class Received:
    def __init__(self, entries):
        self.entries = entries

    def received(self):
        return copy.deepcopy(self.entries)


def request(n, user, task):
    body = {"user": user, "messages": [{"role": "system", "content": "instructions"},
                                       {"role": "user", "content": task}]}
    return {"n": n, "body": body}


class TemplatesHold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="templates-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.classes = dict(CLASSES)
        w.doubles = {"tm": Endpoint("http://127.0.0.1:9900/v1")}
        w.models = ["tm"]
        w.job_name, w.node_name = tp.JOB, tp.NODE
        self.w = w

    def errors(self, manifest):
        return sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))

    def assertValid(self, manifest):
        errors = self.errors(manifest)
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def made(self, spec, params):
        return {"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": tp.JOB, "version": 1},
                "spec": put(spec["job"], params)}

    # --- the Templates, and the jobs they make

    def test_every_template_validates(self):
        w = self.w
        v1 = tp.template_spec(w, V1)
        shapes = {"price-survey@1": v1, "price-survey@2": tp.with_task(v1, V2),
                  "cap-in-task": tp.with_task(v1, tp.CAP_IN_TASK_TEXT),
                  "price-survey@3": tp.template_spec(w, V1, by=tp.MEMBER)}
        for what, spec in shapes.items():
            with self.subTest(what):
                name, _, version = what.partition("@")
                m = tp.manifest(name, int(version or 1), spec)
                self.assertValid(m)
                self.assertEqual(m["kind"], "Template")
                self.assertEqual(spec["params"], {"spec": {"type": "string"}, "cap": {"type": "number"}})
                self.assertEqual(spec["job"]["budget"]["costCapUsd"], "${cap}")
                self.assertEqual([n["name"] for n in spec["job"]["nodes"]], [tp.NODE])
                self.assertEqual(spec["job"]["accepts"], {"checks": [ACCEPT]})
        self.assertNotEqual(shapes["price-survey@3"], v1, "a new version differs from the last")
        self.assertEqual(shapes["price-survey@2"]["job"]["nodes"][0]["task"], V2)
        self.assertEqual(v1["job"]["nodes"][0]["task"], V1)

    def test_the_jobs_the_templates_make_validate(self):
        w = self.w
        v1 = tp.template_spec(w, V1)
        for what, spec in {"v1": v1, "v2": tp.with_task(v1, V2)}.items():
            with self.subTest(what):
                job = self.made(spec, PARAMS)
                self.assertValid(job)
                self.assertEqual(job["spec"]["budget"]["costCapUsd"], 2)
        self.assertEqual(self.made(v1, PARAMS)["spec"]["nodes"][0]["task"], "price the servers in srv-1")
        self.assertEqual(self.made(tp.with_task(v1, V2), PARAMS)["spec"]["nodes"][0]["task"],
                         "survey srv-1 again")
        # A policy the job declares replaces the Template's, which names none.
        self.assertNotIn("policy", v1["job"])
        with_policy = self.made(v1, PARAMS)
        with_policy["spec"]["policy"] = w.policy_name()
        self.assertValid(with_policy)
        # cap as text in a job's cost cap is what the schema refuses, as drome must (FS-396).
        self.assertTrue(self.errors(self.made(v1, {"spec": "srv-1", "cap": "two"})))

    def test_every_job_naming_a_template_validates(self):
        w = self.w
        jobs = {"BS-328": tp.job_manifest(w, tp.SURVEY, PARAMS, w.policy_name()),
                "BS-329 missing": tp.job_manifest(w, tp.SURVEY, {"cap": 2}),
                "BS-329 unknown": tp.job_manifest(w, tp.SURVEY, dict(PARAMS, cores=8)),
                "BS-329 type": tp.job_manifest(w, tp.SURVEY, {"spec": "srv-1", "cap": "two"}),
                "BS-329 text": tp.job_manifest(w, tp.CAP_IN_TASK, PARAMS),
                "BS-330": tp.job_manifest(w, tp.SURVEY, PARAMS)}
        for what, m in jobs.items():
            with self.subTest(what):
                self.assertValid(m)
                self.assertEqual(m["metadata"]["name"], tp.JOB)
                self.assertNotIn("nodes", m["spec"])
                self.assertNotIn("@", m["spec"]["template"], "named without a version")
        self.assertEqual(jobs["BS-328"]["spec"]["policy"], "policy-j1")
        self.assertNotIn("policy", jobs["BS-330"]["spec"])

    def test_the_schedule_validates(self):
        m = tp.schedule_manifest(self.w, 1, PARAMS)
        self.assertValid(m)
        self.assertEqual(m["spec"]["trigger"], {"manual": True})
        self.assertEqual(m["spec"]["job"], {"template": tp.SURVEY, "params": PARAMS})

    def test_versions_are_counted_from_what_drome_registered(self):
        w = self.w
        answers = iter([{"kind": "Template", "name": tp.SURVEY, "version": 1, "outcome": "registered"},
                        {"kind": "Template", "name": tp.SURVEY, "outcome": "refused", "reasons": ["x"]},
                        {"kind": "Template", "name": tp.SURVEY, "version": 2, "outcome": "registered"}])
        sent = []

        def apply_as(world, user, manifests):
            sent.append((user, manifests[0]["metadata"]["version"]))
            return [next(answers)]
        for module, name, stand_in in ((tp.pj, "apply_as", apply_as), (tp, "prepare", lambda w: None)):
            original = getattr(module, name)
            setattr(module, name, stand_in)
            self.addCleanup(setattr, module, name, original)
        tp.submit(w, tp.SURVEY, tp.template_spec(w, V1))
        tp.submit(w, tp.SURVEY, tp.template_spec(w, V1, by=tp.AGENT), user=tp.AGENT)
        tp.submit(w, tp.SURVEY, tp.with_task(tp.spec_of(w, tp.SURVEY), V2), user=tp.MEMBER)
        self.assertEqual(sent, [(tp.OWNER, 1), (tp.AGENT, 2), (tp.MEMBER, 2)])
        s = tp.state(w)
        self.assertEqual(s["versions"][tp.SURVEY], [1, 2])
        self.assertEqual(s["by"][tp.SURVEY], [tp.OWNER, tp.MEMBER])
        self.assertEqual(s["tasks"], {(tp.SURVEY, 1): V1, (tp.SURVEY, 2): V2})
        self.assertEqual(tp.next_version(w, tp.SURVEY), 3)
        self.assertEqual(tp.spec_of(w, tp.SURVEY, 1)["job"]["nodes"][0]["task"], V1)

    def test_a_template_registered_after_the_job_keeps_the_jobs_answer(self):
        """BS-330: version 2 is registered once the job is admitted, and the Then steps still read
        the job's admission; BS-332's read the registration."""
        from steps import templates as steps
        w = self.w
        registrations = iter([{"kind": "Template", "name": tp.SURVEY, "version": 1, "outcome": "registered"},
                              {"kind": "Template", "name": tp.SURVEY, "version": 2, "outcome": "registered"}])
        job = {"kind": "Job", "name": tp.JOB, "outcome": "admitted", "job": "j-1"}
        stand_ins = ((tp.pj, "apply_as", lambda world, user, manifests: [next(registrations)]),
                     (tp, "prepare", lambda w: None),
                     (w, "script_model", lambda: None), (w, "submit", lambda manifests: [dict(job)]),
                     (w, "on_admitted", lambda api: None), (w, "areas_built", lambda: {"8.2"}))
        for target, name, stand_in in stand_ins:
            original = getattr(target, name)
            setattr(target, name, stand_in)
            self.addCleanup(setattr, target, name, original)
        api = mock.patch.object(World, "api", new_callable=mock.PropertyMock, return_value=None)
        api.start()
        self.addCleanup(api.stop)
        tp.register(w, tp.SURVEY, tp.template_spec(w, V1))
        tp.submit_job(w, tp.SURVEY, PARAMS)
        tp.register(w, tp.SURVEY, tp.with_task(tp.spec_of(w, tp.SURVEY), V2))
        self.assertEqual(tp.admitted_or_fail(w), job)
        self.assertEqual(w.job_id, "j-1")
        got = steps.submitted(w)
        self.assertEqual((got["name"], got["version"], got["object"]["outcome"]),
                         (tp.SURVEY, 2, "registered"))
        self.assertEqual(tp.state(w)["answer"], {"object": job})

    def test_no_answer_is_taken_for_another(self):
        from steps import templates as steps
        w = self.w
        with self.assertRaisesRegex(AssertionError, "no job naming a Template"):
            tp.admitted_or_fail(w)
        with self.assertRaisesRegex(AssertionError, "no Template was submitted"):
            steps.submitted(w)

    # --- what drome made

    def test_what_was_made_is_read_from_the_record_and_the_artifact(self):
        w = self.w
        v1 = tp.template_spec(w, V1)
        doc = put(v1["job"], PARAMS)
        doc["policy"] = "policy-j1"
        body = {"template": "default/price-survey@1", "params": PARAMS, "made": "abc",
                "costCapUsd": 2, "policies": {"owner": "policy-j1@1", "project": None}}
        task = "price the servers in srv-1"
        self.assertEqual(tp.made_problems(body, doc, "price-survey@1", task), [])
        self.assertTrue(tp.made_problems(body, doc, "price-survey@2", task))
        self.assertTrue(tp.made_problems(body, doc, "price-survey@1", "survey srv-1 again"))
        self.assertEqual(tp.cap_problems(body, doc, 2), [])
        self.assertTrue(tp.cap_problems(body, dict(doc, budget={"costCapUsd": "2"}), 2))
        self.assertTrue(tp.cap_problems(dict(body, costCapUsd=1000), doc, 2))
        self.assertEqual(tp.policy_problems(body, doc, "policy-j1"), [])
        self.assertEqual(tp.policy_problems({"policy": "policy-j1@1"}, doc, "policy-j1"), [])
        self.assertTrue(tp.policy_problems(dict(body, policies={"owner": "base@1"}), doc, "policy-j1"))
        self.assertTrue(tp.policy_problems(body, dict(doc, policy=None), "policy-j1"))

    def test_the_made_job_is_its_spec_however_it_is_stored(self):
        w = self.w
        spec = put(tp.template_spec(w, V1)["job"], PARAMS)
        import json
        for stored in (spec, {"apiVersion": "drome/v0", "kind": "Job", "spec": spec}):
            with self.subTest(sorted(stored)):
                api = type("Api", (), {"artifact": lambda self, d, s=stored: json.dumps(s).encode()})()
                with mock.patch.object(World, "api", new_callable=mock.PropertyMock, return_value=api):
                    self.assertEqual(tp.made_task(tp.made_spec(w, "abc", "j1")), "price the servers in srv-1")
        with self.assertRaises(AssertionError):
            tp.made_spec(w, None, "j1")

    def test_requests_are_the_nodes_by_its_attempts(self):
        w = self.w
        w.doubles["tm"] = Received([request(1, "a-1", "price the servers in srv-1"),
                                    request(2, "a-9", "survey srv-1 again")])
        w.log = lambda: Log([{"seq": 1, "kind": "attempt-started",
                              "body": {"node": tp.NODE, "attempt": "a-1"}}])
        got = tp.requests_of(w)
        self.assertEqual([e["n"] for e in got], [1])
        self.assertTrue(tp.carries(got[0], "price the servers in srv-1"))
        self.assertFalse(tp.carries(got[0], "survey srv-1 again"))

    # --- refusals

    def test_a_rejection_names_the_parameter_and_its_reason(self):
        refused = {"kind": "Job", "outcome": "refused",
                   "reasons": ["/spec/params/spec: missing-parameter: declared by price-survey@1"]}
        self.assertIsNone(tp.rejection_problems(refused, "spec", tp.MISSING))
        self.assertIn("unknown-parameter", tp.rejection_problems(refused, "spec", tp.UNKNOWN))
        self.assertIn("do not name the parameter cap", tp.rejection_problems(refused, "cap", tp.MISSING))
        text = dict(refused, reasons=["/spec/nodes/0/task: not-a-string: cap is a number"])
        self.assertIsNone(tp.rejection_problems(text, "cap", tp.NOT_STRING))
        self.assertIn("parameter spec", tp.rejection_problems(text, "spec", tp.NOT_STRING),
                      "the /spec of a path is not the parameter spec")
        capacity = dict(refused, reasons=["parameter-type: capacity"])
        self.assertIn("parameter cap", tp.rejection_problems(capacity, "cap", tp.TYPE))
        admitted = {"kind": "Job", "outcome": "admitted", "job": "j-1"}
        self.assertIn("expects it refused", tp.rejection_problems(admitted, "spec", tp.MISSING))
        with_job = dict(refused, job="j-1")
        self.assertIn("nothing of a rejected job", tp.rejection_problems(with_job, "spec", tp.MISSING))

    def test_names_and_placeholders(self):
        self.assertEqual(tp.bare("default/price-survey@1"), "price-survey@1")
        self.assertEqual(tp.name_only("default/price-survey@1"), "price-survey")
        self.assertEqual(tp.filled(V1, PARAMS), "price the servers in srv-1")
        self.assertEqual(tp.filled(tp.CAP_IN_TASK_TEXT, PARAMS), "survey for 2")
        self.assertEqual(tp.PLACEHOLDER.fullmatch("${cap}").group(1), "cap")


if __name__ == "__main__":
    unittest.main()
