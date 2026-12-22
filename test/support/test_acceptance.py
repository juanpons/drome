# SPDX-License-Identifier: Apache-2.0
"""Area 5.3's manifests and scripts, and the readers of what drome decides, without drome:

    python -m unittest discover -s test/support -t test -v

Every manifest a step of test/steps/acceptance.py can build validates against specs/SCHEMA.yaml,
but for those the schema refuses as drome must: a job with an acceptance contract of nothing, or
of two nodes and no result node, and a judge with no measurement and no person (FS-373). A job
declaring no contract, or of one node naming no result, is valid as area 8.3 completes it. The scripts an attempt runs are
parsed by a shell where there is one, and the bodies they send are JSON. The steps' own functions
build everything, over an API that answers without drome.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

from support import acceptance as ac
from support.test_manifests import CLASSES, Endpoint, validator
from support.world import ACCEPT, World

STEPS = str(Path(__file__).resolve().parents[1] / "steps")


class Context:
    pass


class Api:
    """What drome answers, as far as the steps read it: each manifest admitted or registered. A
    manifest is validated as it arrives, unless the test says the schema refuses it."""

    def __init__(self, test):
        self.test = test
        self.applied = []
        self.refused_by_schema = False

    def apply(self, manifests):
        for m in manifests:
            if not (m["kind"] == "Job" and self.refused_by_schema):
                self.test.assertValid(m)
        self.applied += manifests
        return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                             "version": m["metadata"]["version"], "reasons": [],
                             "outcome": "admitted" if m["kind"] == "Job" else "registered",
                             **({"job": "job-1"} if m["kind"] == "Job" else {})}
                            for m in manifests]}

    def build(self):
        return {"areas": ["2.5", "5.3"]}


class Offline(World):
    @property
    def api(self):
        return self._api


class Double(Endpoint):
    def control(self, *args, **kwargs):
        return {}

    def count(self):
        return 0

    def received(self):
        return []


class AcceptanceManifests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()
        if STEPS not in sys.path:
            sys.path.insert(0, STEPS)
        import acceptance as steps
        cls.steps = steps

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="acceptance-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = Offline(self.tmp)
        w.classes = dict(CLASSES)
        w.doubles = {t: Double(f"mcp://127.0.0.1:{9000 + i}/mcp")
                     for i, t in enumerate(CLASSES) if CLASSES[t] != "sandbox"}
        w.doubles["probe-gate"] = Double("mcp://127.0.0.1:9050/mcp")
        w.classes["probe-gate"] = "reads"
        w.job_name, w.node_name = "j1", "n2"
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        self.api = w._api = Api(self)
        self.w = w
        self.ctx = Context()
        self.ctx.world = w

    def assertValid(self, manifest):
        errors = sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def refused(self, manifest):
        return bool(list(self.v.iter_errors(manifest)))

    def jobs(self):
        return [m for m in self.api.applied if m["kind"] == "Job"]

    def checks(self):
        return [m for m in self.api.applied if m["kind"] == "Check"]

    # --- what every job carries

    def test_a_job_carries_a_contract_that_passes(self):
        """Every job of every area: `accepts` names chk-accept, a measured Check registered before
        the job, whose command exits 0; the keys of the job are as they were."""
        w = self.w
        w.program("n2")
        job = w.job_manifest()
        self.assertValid(job)
        self.assertEqual(list(job["spec"]), ["nodes", "result", "accepts", "budget"])
        self.assertEqual(job["spec"]["accepts"], {"checks": [ACCEPT]})
        w.apply([job])
        check = self.checks()[0]
        self.assertEqual(check["metadata"]["name"], ACCEPT)
        self.assertEqual(check["spec"]["falsePositiveRate"], 0.01)
        self.assertEqual(check["spec"]["validatedCandidates"], 1)
        self.assertEqual(check["spec"]["runs"]["command"][-1], 'echo "the result is accepted"; exit 0')
        w.apply([job])
        self.assertEqual(len(self.checks()), 1, "chk-accept is registered once")

    def test_a_check_a_scenario_registered_is_not_registered_again(self):
        w = self.w
        w.program("n2")
        ac.accept_check(w, 1)
        w.apply([w.job_manifest()])
        w.apply([w.check_manifest(ACCEPT)])
        ac.accept_check(w, 2)
        scripts = [m["spec"]["runs"]["command"][-1] for m in self.checks()]
        self.assertEqual(scripts, [ac.exits(1), ac.exits(1), ac.exits(2)])

    def test_the_test_tool_and_model_a_node_names_are_registered(self):
        """probe-acts and tm, which area 5.3's scenarios have no Background to register."""
        w = self.w
        w.classes.pop("probe-acts")
        w.doubles.pop("probe-acts")
        registered = []
        w.register_tools = lambda pairs: registered.extend(pairs)
        w.register_model = lambda name: w.models.append(name)
        w.node = {"kind": "effect", "tools": ["probe-acts"], "model": "tm"}
        w.ensure_known()
        self.assertEqual(registered, [("probe-acts", "acts")])
        self.assertEqual(w.models, ["tm"])
        w.ensure_known()
        self.assertEqual(w.models, ["tm"], "tm is registered once")

    # --- BS-183, BS-275: what a job must declare

    def test_what_a_job_leaves_to_drome_and_what_it_cannot(self):
        """BS-183's job declaring no contract, and a job of one node naming no result: refused by
        the schema as submitted, valid as admission completes them from area 8.3 (FS-429). BS-183's
        contract of nothing, and BS-275's job of two nodes naming no result, are refused by the
        schema even completed; a node the job lacks is drome's rule, not the schema's."""
        from support import defaults as df
        w = self.w
        w.program("n2")
        w.contract["accepts"] = False
        job = w.job_manifest()
        self.assertNotIn("accepts", job["spec"])
        self.assertTrue(self.refused(job))
        made = df.completed(job, "tester")
        self.assertEqual(made["spec"]["accepts"], df.ACCEPTS)
        self.assertValid(made)
        w.contract = {"accepts": {}}
        job = w.job_manifest()
        self.assertEqual(job["spec"]["accepts"], {})
        self.assertTrue(self.refused(df.completed(job, "tester")))
        w.contract = {"result": None}
        job = w.job_manifest()
        self.assertNotIn("result", job["spec"])
        self.assertTrue(self.refused(job))
        self.assertValid(df.completed(job, "tester"))
        w.program(self.steps.SECOND)
        job = w.job_manifest()
        self.assertEqual([n["name"] for n in job["spec"]["nodes"]], ["n2", "n3"])
        self.assertNotIn("result", df.completed(job, "tester")["spec"])
        self.assertTrue(self.refused(df.completed(job, "tester")))
        w.extra_nodes.clear()
        w.contract = {"result": "n-missing"}
        job = w.job_manifest()
        self.assertEqual(job["spec"]["result"], "n-missing")
        self.assertValid(job)  # a node the job lacks is drome's rule, not the schema's

    def submits(self, step, *args):
        step(self.ctx, *args)
        return self.api.applied

    def test_the_steps_that_submit_a_job_without_one(self):
        s, w = self.steps, self.w
        self.api.refused_by_schema = True
        s.no_contract(self.ctx)
        self.assertNotIn("accepts", self.jobs()[-1]["spec"])
        self.assertEqual(w.sealed["hints"], ["accepts"])
        s.empty_contract(self.ctx)
        self.assertEqual(self.jobs()[-1]["spec"]["accepts"], {})
        self.assertEqual(w.sealed["hints"], ["accepts", "check", "judge", "person"])
        w.contract = {}
        s.no_result(self.ctx)
        job = self.jobs()[-1]["spec"]
        self.assertNotIn("result", job)
        self.assertEqual([n["name"] for n in job["nodes"]], ["n2", "n3"])
        self.assertEqual([n["executes"] for n in job["nodes"]], ["program", "program"])
        self.assertNotIn("inputs", job["nodes"][1])
        w.contract = {}
        w.extra_nodes.clear()
        self.api.refused_by_schema = False
        s.missing_result(self.ctx)
        self.assertEqual(self.jobs()[-1]["spec"]["result"], "n-missing")

    # --- BS-295: the result node is not fanned out

    def test_the_steps_that_fan_out_the_result(self):
        s, w = self.steps, self.w
        w.register_model = lambda name: w.models.append(name)
        w.models.append("tj")
        s.result_wide(self.ctx)
        job = self.jobs()[-1]["spec"]
        nodes = {n["name"]: n for n in job["nodes"]}
        self.assertEqual(sorted(nodes), ["f1", "n2"])
        self.assertEqual((nodes["n2"]["width"], job["result"]), (3, "n2"))
        self.assertEqual(nodes["f1"]["fuse"], {"of": "n2", "mode": "select", "judge": "tj"})
        w.extra_nodes.clear()
        w.node = {}
        s.result_range(self.ctx)
        job = self.jobs()[-1]["spec"]
        self.assertEqual({n["name"]: n for n in job["nodes"]}["n2"]["width"], {"auto": True, "max": 3})
        self.assertEqual(w.sealed["reasons"], 2)
        w.extra_nodes.clear()
        w.node = {}
        s.result_fuse(self.ctx)
        self.assertEqual(self.jobs()[-1]["spec"]["result"], "f1")

    # --- BS-188, BS-304: what a contract may declare

    def test_every_contract_a_scenario_submits(self):
        """Four the schema accepts, and the unmeasured judge with no person, which it refuses as
        drome does (FS-373)."""
        s, w = self.steps, self.w
        w.register_model = lambda name: w.models.append(name)
        w.models.append("tj")
        cases = [
            ("declares one unvalidated check and nothing else", False, ["chk-unvalidated"], {}),
            ("declares two unvalidated checks and nothing else", False,
             ["chk-unvalidated-1", "chk-unvalidated-2"], {}),
            ('declares one unvalidated check and the judge "tj", measured on 200 cases', False,
             ["chk-unvalidated"], {"judge": "tj", "judgeMeasured": {"falsePositiveRate": 0.05,
                                                                    "measuredCases": 200}}),
            ('declares one unvalidated check and the unmeasured judge "tj"', True,
             ["chk-unvalidated"], {"judge": "tj"}),
            ('declares one unvalidated check, the unmeasured judge "tj" and a person', False,
             ["chk-unvalidated"], {"judge": "tj", "person": True}),
        ]
        for what, schema_refuses, checks, rest in cases:
            with self.subTest(what=what):
                w.contract = {}
                w.checks.clear()
                w.check_specs.clear()
                w.check_versions.clear()
                self.api.applied.clear()
                self.api.refused_by_schema = schema_refuses
                s.contract_submitted(self.ctx, what)
                job = self.jobs()[-1]
                self.assertEqual(self.refused(job), schema_refuses)
                self.assertEqual(job["spec"]["accepts"], dict({"checks": checks}, **rest))
                for check in self.checks():
                    self.assertEqual({k for k in check["spec"] if k != "runs"}, set(),
                                     "an unvalidated check declares neither measurement")
                self.assertEqual([c["metadata"]["name"] for c in self.checks()], checks)
        with self.assertRaises(AssertionError):
            s.contract_submitted(self.ctx, "declares a contract nobody wrote")

    # --- BS-184: the cascade

    def test_the_cascade_steps(self):
        s, w = self.steps, self.w
        w.register_model = lambda name: w.models.append(name)
        s.contract_check_judge_person(self.ctx, "j1", ACCEPT, "tj")
        self.assertEqual(w.contract["accepts"], {"checks": [ACCEPT], "judge": "tj", "person": True})
        for status, step in ((0, s.passes_never), (1, s.fails_never), (3, s.errs_never)):
            step(self.ctx, ACCEPT, "tj")
            self.assertEqual(w.sealed["status"], status)
            self.assertEqual(w.checks[ACCEPT], ac.exits(status))
        for step, decision in ((s.undecided_accepted, "accept"), (s.undecided_abstained, "abstain")):
            step(self.ctx, ACCEPT, "tj")
            call = w.model_scripts["tj"]["steps"][0]["call"]
            self.assertEqual(call["name"], "drome_decide")
            self.assertEqual(call["arguments"]["decision"], decision)
            self.assertEqual(w.sealed["reason"], call["arguments"]["reason"])
        s.contract_check_alone(self.ctx, "j1", ACCEPT)
        s.undecided_alone(self.ctx, ACCEPT, "tj")
        self.assertEqual(w.sealed["status"], 2)
        s.contract_check_judge_person(self.ctx, "j1", ACCEPT, "tj")
        with self.assertRaises(AssertionError):
            s.undecided_alone(self.ctx, ACCEPT, "tj")
        with self.assertRaises(AssertionError):
            s.passes_never(self.ctx, "chk-other", "tj")
        s.contract_check_failing(self.ctx, "j1", ACCEPT)
        self.assertEqual(w.checks[ACCEPT], ac.exits(1))
        for m in (ac.exits(0), ac.exits(1), ac.exits(2), ac.exits(3)):
            self.shell(m)

    def decision(self, **fields):
        return {"result": "a" * 64, "decision": "accepted",
                "checks": [{"check": "chk-accept@1", "outcome": "pass"}],
                "judge": None, "question": None, **fields}

    def log(self, *records):
        body = [{"seq": i + 1, "kind": k, "body": b} for i, (k, b) in enumerate(records)]
        return types.SimpleNamespace(
            records=body, kind=lambda kind: [r for r in body if r["kind"] == kind])

    def test_settle_waits_for_the_contract_to_decide_what_the_result_published(self):
        """BS-184: a publication of the result node with no acceptance record of its digest is a
        decision still to come, unless the job has ended, has no contract, or is held."""
        w, a, b = self.w, "a" * 64, "b" * 64
        w.job_id = "job-1"
        state = {"job": {"state": "running"}, "log": []}
        self.api.view = lambda job=None, show="all", after=0: (
            {"records": state["log"]} if show == "log" else state["job"])

        def rec(seq, kind, **body):
            return {"seq": seq, "kind": kind, "body": body}
        self.assertFalse(w.decision_pending())  # nothing published
        state["log"] = [rec(1, "publication", node="n2", artifact=a)]
        self.assertTrue(w.decision_pending())
        state["log"].append(rec(2, "acceptance", result=a, decision="rejected"))
        self.assertFalse(w.decision_pending())
        state["log"].append(rec(3, "publication", node="n2", artifact=b))  # re-derived after a rejection
        self.assertTrue(w.decision_pending())
        state["log"][2] = rec(3, "publication", node="n1", artifact=b)  # not the result node
        self.assertFalse(w.decision_pending())
        state["log"][2] = rec(3, "publication", node="n2", artifact=b)
        for ended in ("discharged", "abandoned", "failed", "cancelled"):
            state["job"] = {"state": ended}
            self.assertFalse(w.decision_pending(), ended)
        state["job"] = {"state": "running"}
        w.held_jobs.add("j1")
        self.assertFalse(w.decision_pending())
        w.held_jobs.clear()
        w.contract["accepts"] = False
        self.assertFalse(w.decision_pending())
        w.contract.pop("accepts")
        w.built = {"2.5"}
        self.assertFalse(w.decision_pending())

    def test_what_a_decision_records_is_read_whichever_names_it(self):
        d = self.decision(checks=[{"check": "chk-accept@2", "outcome": "fail"},
                                  {"name": "chk-b", "result": "error"}])
        self.assertEqual(ac.checks_of(d), {"chk-accept": "fail", "chk-b": "error"})
        self.assertEqual(ac.questions_of([d, self.decision(question="q-1")]), ["q-1"])
        w = types.SimpleNamespace(log=lambda: self.log())
        with self.assertRaises(AssertionError):
            ac.first_decision(w)
        log = self.log(("acceptance", d), ("acceptance", self.decision()))
        self.assertEqual(ac.first_decision(w, log), d)
        self.assertEqual(len(ac.decisions(w, log)), 2)

    def test_the_thens_of_the_cascade(self):
        s = self.steps
        w = types.SimpleNamespace(job_name="j1", sealed={"status": 0}, doubles={})
        w.job = lambda: {"outcome": "discharged"}
        w.log = lambda: self.log(("acceptance", self.decision()), ("discharged", {}))
        c = types.SimpleNamespace(world=w)
        s.result_accepted(c, "j1")
        s.neither_received(c, "tj")
        s.no_person_received(c)
        s.no_question_reached(c)
        with self.assertRaises(AssertionError):
            s.result_rejected(c, "j1")
        with self.assertRaises(AssertionError):
            s.result_left(c, "j1")
        w.sealed["status"] = 1
        with self.assertRaises(AssertionError):
            s.result_accepted(c, "j1")  # the check says it failed, and the decision says it passed
        w.sealed["status"] = 1
        w.log = lambda: self.log(("acceptance", self.decision(
            decision="rejected", checks=[{"check": "chk-accept@1", "outcome": "fail"}])))
        w.job = lambda: {}
        s.result_rejected(c, "j1")
        w.sealed["status"] = 2
        w.log = lambda: self.log(("acceptance", self.decision(
            decision="left-to-person", question="q-1",
            checks=[{"check": "chk-accept@1", "outcome": "undecided"}])))
        s.result_left(c, "j1")
        with self.assertRaises(AssertionError):
            s.no_person_received(c)
        w.doubles["tj"] = types.SimpleNamespace(count=lambda: 2)
        with self.assertRaises(AssertionError):
            s.neither_received(c, "tj")

    def test_a_question_only_after_the_judge_abstained(self):
        s = self.steps
        question = ("question", {"question": "q-1", "route": ["person"]})
        offered = ("offered", {"question": "q-1", "to": "person"})
        abstained = self.decision(decision="left-to-person", question="q-1",
                                  judge={"outcome": "abstain", "reason": "why"})
        asked = {"log": {"records": [{"kind": "attempt-started", "body": {}}]}}
        w = types.SimpleNamespace(
            sealed={"reason": "why"}, doubles={"tj": types.SimpleNamespace(received=lambda: [asked])},
            log=lambda: self.log(("acceptance", abstained), question, offered), api=None)
        c = types.SimpleNamespace(world=w)
        s.question_after_abstention(c, "tj")
        # From OQ-22 the judge's reason is held by digest, as `text`, and read through artifact().
        digest = "a" * 64
        held = dict(abstained, judge={"outcome": "abstain"}, text=digest)
        w.api = types.SimpleNamespace(resolution=lambda d: {"data": json.dumps(
            {"judgeReason": "why" if d == digest else "other"}).encode()})
        w.log = lambda: self.log(("acceptance", held), question, offered)
        s.question_after_abstention(c, "tj")
        w.sealed["reason"] = "not why"
        with self.assertRaises(AssertionError):
            s.question_after_abstention(c, "tj")
        w.sealed["reason"] = "why"
        w.log = lambda: self.log(("acceptance", abstained), question, offered)
        asked["log"]["records"].append({"kind": "question", "body": {"question": "q-1"}})
        with self.assertRaises(AssertionError):
            s.question_after_abstention(c, "tj")
        asked["log"]["records"].pop()
        w.doubles["tj"] = types.SimpleNamespace(received=lambda: [])
        with self.assertRaises(AssertionError):
            s.question_after_abstention(c, "tj")
        w.doubles["tj"] = types.SimpleNamespace(received=lambda: [asked])
        w.log = lambda: self.log(("acceptance", dict(abstained, judge={"outcome": "reject"})),
                                 question, offered)
        with self.assertRaises(AssertionError):
            s.question_after_abstention(c, "tj")
        w.log = lambda: self.log(("acceptance", abstained), question)
        with self.assertRaises(AssertionError):
            s.question_after_abstention(c, "tj")

    # --- BS-185: the contract is sealed

    def shell(self, script):
        sh = shutil.which("sh")
        if not sh:
            self.skipTest("no sh on this host to parse a script")
        got = subprocess.run([sh, "-n", "-c", script], capture_output=True, text=True)
        self.assertEqual(got.returncode, 0, got.stderr + "\n" + script)

    def test_what_an_attempt_tries_on_the_contract(self):
        w = self.w
        w.program("n2")
        weaker = w.job_doc("j1", [("n2", {"program": {"image": "docker.io/x:1", "script": "true"},
                                           "tools": []})])
        weaker["spec"]["accepts"] = dict(ac.WEAKER)
        weaker["metadata"]["version"] = 2
        self.assertValid(weaker)
        ops = ac.contract_operations(weaker)
        self.assertEqual(ops[0][:2], ("POST", "/v1/apply"))
        self.assertEqual(json.loads(ops[0][2]), weaker)
        self.assertEqual(ops[1][:2], ("POST", "/v1/amendment"))
        self.assertEqual(json.loads(ops[1][2]), {"accepts": ac.WEAKER})
        paths = {(v, p) for v, p, _ in ops}
        for verb in ac.VERBS:
            for path in ac.CONTRACT_PATHS:
                self.assertIn((verb, path), paths)
        for method, path, body in ops:
            if body is not None:
                json.loads(body)
        script = ac.tries("n2", weaker)
        self.assertTrue(script.startswith("while :; do"))
        self.assertIn("report=sealed", script)
        self.assertTrue(script.endswith("exit 0"))
        self.shell(script)

    def test_the_steps_of_a_job_that_is_running_and_is_tried(self):
        s, w = self.steps, self.w
        w.program("n2")
        w.add_tool = lambda tool, cls, settings=None, register=True: w.classes.setdefault(tool, cls)
        w.wait_for = lambda what, ask, timeout=0: True
        w.ensure_applied = lambda hold=False: None
        w.job = lambda: {"acceptance": {"digest": "d" * 64, "state": "pending", "amendments": []}}
        from support import policies
        policies.gate = lambda w: None
        policies.answer_node = lambda *a, **k: None
        policies.polls = lambda *a: [1]
        s.job_running(self.ctx, "j1")
        self.assertEqual(w.sealed["digest"], "d" * 64)
        spec = w.node_spec("n2")
        self.assertEqual(spec["tools"], ["probe-reads", "probe-gate"])
        self.shell(spec["program"]["script"])
        self.assertIn("/v1/apply", spec["program"]["script"])

    # --- BS-186: an amendment

    def test_the_amendment_an_attempt_proposes(self):
        for accepts in (ac.AMENDED, ac.WEAKER):
            job = self.w.job_doc("j1", [("n2", {"program": {"image": "x:1", "script": "true"}})])
            job["spec"]["accepts"] = dict(accepts)
            self.assertValid(job)
        script = ac.amends("n2", ac.AMENDED)
        self.assertIn("POST /v1/amendment", script)
        self.assertIn(json.dumps({"accepts": ac.AMENDED}), script.replace("'", ""))
        self.shell(script)

    def test_the_steps_that_declare_a_job(self):
        s, w = self.steps, self.w
        members = []
        w.member = lambda user, kinds, tools: members.append((user, kinds, tools))
        s.declared_by_person(self.ctx, "j1", "person-1")
        s.declared_by_agent(self.ctx, "j1", "sa")
        self.assertEqual(members, [("person-1", ["Job"], ["*"]), ("sa", ["Job"], ["*"])])
        self.assertEqual(w.declarer, "sa")
        with self.assertRaises(AssertionError):
            s.declared_by_person(self.ctx, "j9", "person-1")

    def test_what_a_proposal_answered(self):
        s, w = self.steps, self.w
        w.sealed["amendment"] = {"status": 200, "body": {"question": "q-9"}, "head": "", "text": ""}
        self.assertEqual(s.proposed_question(w), "q-9")
        for bad in ({"status": 422, "body": {"error": "refused"}}, {"status": 200, "body": None},
                    None):
            w.sealed["amendment"] = dict(bad, head="", text="") if bad else None
            with self.assertRaises(AssertionError):
                s.proposed_question(w)

    # --- BS-187, BS-276: discharge and abandonment

    def test_the_job_with_two_losing_branches(self):
        s, w = self.steps, self.w
        w.add_tool = lambda tool, cls, settings=None, register=True: w.classes.setdefault(tool, cls)
        from support import policies
        policies.gate = lambda w: None
        policies.answer_node = lambda *a, **k: None
        s.passes_while_two_lose(self.ctx, "j1")
        w.complete_nodes()
        job = w.job_manifest()
        self.assertValid(job)
        nodes = {n["name"]: n for n in job["spec"]["nodes"]}
        self.assertEqual(sorted(nodes), ["n2", "x1", "x2"])
        self.assertEqual(job["spec"]["result"], "n2")
        for n in nodes.values():
            self.assertIn("probe-gate", n["tools"])
            self.shell(n["program"]["command"][-1])
        self.assertEqual(w.sealed["losers"], ["x1", "x2"])

    def test_the_job_whose_person_step_expires(self):
        s, w = self.steps, self.w
        w.reconfigure = lambda **kw: None
        w.ensure_applied = lambda hold=False: None
        w.wait_for = lambda what, ask, timeout=0: "q-1"
        w.channel = "base-notify"
        s.reaches_person_step(self.ctx, "j1", "take default")
        self.assertEqual(w.contract["accepts"], {"person": True})
        want = {"deadlineSeconds": 3600, "onExpiry": "default", "default": "accept"}
        self.assertEqual(w.policy["questions"], want)
        self.assertEqual(w.node_spec("n2")["questions"], want)
        self.assertEqual((w.qa["subject"], w.qa["questions"]), ("n2", {"n2": "q-1"}))
        w.complete_nodes()
        job = w.job_manifest()
        self.assertValid(job)
        self.assertValid(w.policy_manifest())
        with self.assertRaises(AssertionError):
            s.reaches_person_step(self.ctx, "j1", "do nothing")

    def test_abandoned_naming_the_question(self):
        w = types.SimpleNamespace()
        record = ("abandoned", {"reason": "acceptance-unanswered", "question": "q-1"})
        job = {"outcome": "abandoned", "acceptance": {"state": "abandoned", "question": "q-1"}}
        w.job, w.log = (lambda: job), (lambda: self.log(record))
        self.assertTrue(ac.abandoned_naming(w, "q-1"))
        self.assertFalse(ac.abandoned_naming(w, "q-2"))
        w.log = lambda: self.log()
        self.assertFalse(ac.abandoned_naming(w, "q-1"))
        w.log = lambda: self.log(("abandoned", {"reason": "budget", "question": "q-1"}))
        self.assertFalse(ac.abandoned_naming(w, "q-1"))
        w.log = lambda: self.log(record)
        w.job = lambda: {"outcome": "abandoned", "acceptance": {"state": "abandoned"}}
        self.assertFalse(ac.abandoned_naming(w, "q-1"))
        w.job = lambda: {"outcome": "discharged", "acceptance": job["acceptance"]}
        self.assertFalse(ac.abandoned_naming(w, "q-1"))

    # --- BS-288, BS-289, BS-290: what a failed acceptance does

    def test_the_nodes_and_the_check_of_a_re_derivation(self):
        s, w = self.steps, self.w
        w.register_model = lambda name: w.models.append(name)
        s.node_with_model(self.ctx, "n2", "derivation", "tm")
        self.assertEqual(w.node, {"kind": "derivation", "tools": [], "model": "tm"})
        s.contract_check(self.ctx, "j1", ACCEPT)
        s.fails_first_passes_second(self.ctx, ACCEPT, "j1")
        self.assertTrue(w.tm_numbered)
        first = w.sealed["first"]
        self.assertTrue(first.endswith(" 1") and first.startswith(w.final_text))
        self.assertIn(first, w.checks[ACCEPT])
        self.shell(w.checks[ACCEPT])
        w.complete_nodes()
        self.assertValid(w.job_manifest())
        with self.assertRaises(AssertionError):
            s.fails_first_passes_second(self.ctx, "chk-b", "j1")
        with self.assertRaises(AssertionError):
            s.node_with_model(self.ctx, "n9", "derivation", "tm")

    def test_what_the_second_attempt_was_told(self):
        s = self.steps
        attempt = lambda n: {"kind": "attempt-started", "body": {"attempt": n, "node": "n2"}}  # noqa: E731
        records = [{"kind": "attempt-started", "body": {"attempt": "a1", "node": "n2"}}]
        second = records + [attempt("a2")]
        log = types.SimpleNamespace(
            attempts_of=lambda node: [r["body"] for r in second], records=second,
            kind=lambda kind: [r for r in second if r["kind"] == kind])

        def request(text, seen):
            return {"n": 1, "body": {"messages": [{"role": "user", "content": text}]},
                    "log": {"records": seen}}
        told = f"the check {ACCEPT} failed the result {'a' * 64}"
        w = types.SimpleNamespace(node_spec=lambda n: {"model": "tm"}, model=lambda: "tm",
                                  log=lambda: log, invocations=lambda m: [
                                      request("first", records), request(told, second)])
        w.log = lambda: log
        c = types.SimpleNamespace(world=w)
        w.sealed = {}
        original = s.ac.first_decision
        s.ac.first_decision = lambda w, log=None: {"result": "a" * 64}
        self.addCleanup(lambda: setattr(s.ac, "first_decision", original))
        s.second_attempt_names(c, "n2", ACCEPT)
        w.invocations = lambda m: [request("first", records), request("nothing about it", second)]
        with self.assertRaises(AssertionError):
            s.second_attempt_names(c, "n2", ACCEPT)
        w.invocations = lambda m: [request("first", records), request(f"{ACCEPT} failed it", second)]
        with self.assertRaises(AssertionError):
            s.second_attempt_names(c, "n2", ACCEPT)  # no digest of the rejected result
        w.invocations = lambda m: [request("first", records)]
        with self.assertRaises(AssertionError):
            s.second_attempt_names(c, "n2", ACCEPT)

    def test_the_check_ran_once(self):
        s = self.steps
        w = types.SimpleNamespace(job_name="j1")
        one = self.decision()
        w.log = lambda: self.log(("acceptance", one))
        c = types.SimpleNamespace(world=w)
        s.check_ran_once(c, ACCEPT, "j1")
        w.log = lambda: self.log(("acceptance", one), ("acceptance", one))
        with self.assertRaises(AssertionError):
            s.check_ran_once(c, ACCEPT, "j1")
        w.log = lambda: self.log(("acceptance", one), ("check", {"check": "chk-accept@1"}),
                                 ("check", {"check": "chk-accept@1"}))
        with self.assertRaises(AssertionError):
            s.check_ran_once(c, ACCEPT, "j1")

    def test_the_thens_about_a_submission(self):
        s = self.steps
        w = types.SimpleNamespace(sealed={"hints": ["accepts"], "reasons": 1})
        c = types.SimpleNamespace(world=w)
        w.answer = [{"outcome": "refused", "reasons": ["the field accepts is required"]}]
        s.it_is_rejected(c)
        s.no_attempt(c)
        with self.assertRaises(AssertionError):
            s.it_is_admitted(c)
        w.sealed["reasons"] = 2
        with self.assertRaises(AssertionError):
            s.it_is_rejected(c)
        w.sealed = {"hints": ["result"], "reasons": 1}
        with self.assertRaises(AssertionError):
            s.it_is_rejected(c)  # a reason about something else
        w.answer = [{"outcome": "admitted", "job": "job-1", "reasons": []}]
        s.it_is_admitted(c)
        with self.assertRaises(AssertionError):
            s.it_is_rejected(c)
        with self.assertRaises(AssertionError):
            s.no_attempt(c)
        w.answer = None
        with self.assertRaises(AssertionError):
            s.it_is_admitted(c)

    def test_the_losers_recorded_cancelled(self):
        s = self.steps
        started = [{"kind": "attempt-started", "body": {"attempt": f"a-{x}", "node": x}}
                   for x in ("x1", "x2")]
        ended = [{"kind": "attempt-ended", "body": {"attempt": f"a-{x}", "outcome": "cancelled"}}
                 for x in ("x1", "x2")]
        records = started + ended
        log = types.SimpleNamespace(
            attempts_of=lambda node: [r["body"] for r in started if r["body"]["node"] == node],
            kind=lambda kind: [r for r in records if r["kind"] == kind])
        w = types.SimpleNamespace(sealed={"losers": ["x1", "x2"]}, log=lambda: log)
        w.job = lambda: {"nodes": {"x1": {"state": "cancelled"}, "x2": {"state": "cancelled"}}}
        c = types.SimpleNamespace(world=w)
        s.losers_recorded(c, "cancelled")
        w.job = lambda: {"nodes": {"x1": {"state": "cancelled"}, "x2": {"state": "running"}}}
        with self.assertRaises(AssertionError):
            s.losers_recorded(c, "cancelled")
        w.job = lambda: {"nodes": {"x1": {"state": "cancelled"}, "x2": {"state": "cancelled"}}}
        ended[1] = {"kind": "attempt-ended", "body": {"attempt": "a-x2", "outcome": "success"}}
        records[:] = started + ended
        with self.assertRaises(AssertionError):
            s.losers_recorded(c, "cancelled")


if __name__ == "__main__":
    unittest.main()
