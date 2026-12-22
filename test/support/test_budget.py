# SPDX-License-Identifier: Apache-2.0
"""Area 5.4's manifests, scripts and readers, without drome:

    python -m unittest discover -s test/support -t test -v

Every manifest a step of test/steps/budget.py can build validates against specs/SCHEMA.yaml: the
job with its budget, its objective and its ranges, the models priced for the spend, the checks. The
scripts a node runs are parsed by a shell where there is one, and the readers of the job log are
given logs of their own. The steps' own functions build everything, over an API that answers
without drome.
"""
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

from support import budget as bd
from support.records import Log
from support.test_manifests import CLASSES, Endpoint, validator
from support.world import ACCEPT, JOB_DEADLINE, World

STEPS = str(Path(__file__).resolve().parents[1] / "steps")


class Context:
    pass


class Api:
    """What drome answers, as far as the steps read it: each manifest admitted or registered, and
    validated as it arrives."""

    def __init__(self, test):
        self.test = test
        self.applied = []

    def apply(self, manifests):
        for m in manifests:
            self.test.assertValid(m)
        self.applied += manifests
        return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                             "version": m["metadata"]["version"], "reasons": [],
                             "outcome": "admitted" if m["kind"] == "Job" else "registered",
                             **({"job": "job-1"} if m["kind"] == "Job" else {})}
                            for m in manifests]}

    def build(self):
        return {"areas": ["2.5", "5.4"]}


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


def record(seq, kind, **body):
    return {"seq": seq, "kind": kind, "body": body}


class BudgetManifests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()
        if STEPS not in sys.path:
            sys.path.insert(0, STEPS)
        import budget as steps
        cls.steps = steps

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="budget-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = Offline(self.tmp)
        w.classes = dict(CLASSES)
        w.doubles = {t: Double(f"mcp://127.0.0.1:{9000 + i}/mcp")
                     for i, t in enumerate(CLASSES) if CLASSES[t] != "sandbox"}
        w.doubles["probe-gate"] = Double("mcp://127.0.0.1:9050/mcp")
        w.classes["probe-gate"] = "reads"
        w.job_name, w.node_name = "j1", "n1"
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        self.api = w._api = Api(self)
        self.w = w

        def register_model(name):
            w.models.append(name)
            w.doubles[name] = Double(f"http://127.0.0.1:{9100 + len(w.models)}/v1")
            w.apply([w.model_manifest(name)])
        w.register_model = register_model
        w.add_tool = lambda tool, cls, settings=None, register=True: w.classes.setdefault(tool, cls)
        w.wait_for = lambda what, ask, timeout=0: ask()
        w.ensure_applied = lambda hold=False: None
        from support import policies
        policies.gate = lambda w: None
        policies.answer_node = lambda *a, **k: None
        policies.polls = lambda *a: [1]
        self.ctx = Context()
        self.ctx.world = w

    def assertValid(self, manifest):
        errors = sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def job(self):
        self.w.complete_nodes()
        job = self.w.job_manifest()
        self.assertValid(job)
        return job

    def nodes(self, job):
        return {n["name"]: n for n in job["spec"]["nodes"]}

    def shell(self, script):
        """The script, parsed by a shell, where there is one: the shell of the image is busybox's."""
        sh = shutil.which("sh")
        if not sh:
            self.skipTest("no shell")
        done = subprocess.run([sh, "-n", "-c", script], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    # --- what every job carries

    def test_a_job_declares_a_deadline_no_advance_reaches(self):
        w = self.w
        w.program("n1")
        job = self.job()
        self.assertEqual(job["spec"]["budget"], {"costCapUsd": 1000, "deadlineSeconds": JOB_DEADLINE})
        self.assertGreaterEqual(JOB_DEADLINE, 315360000)
        self.assertNotIn("objective", job["spec"])

    def test_what_a_scenario_declares_of_the_budget_is_laid_over_the_default(self):
        w = self.w
        w.program("n1")
        w.budget["deadlineSeconds"] = 60
        w.objective = bd.objective("speed")
        job = self.job()
        self.assertEqual(job["spec"]["budget"], {"costCapUsd": 1000, "deadlineSeconds": 60})
        self.assertEqual(job["spec"]["objective"], {"maximise": "speed", "within": ["budget", "deadline"]})
        self.assertEqual(bd.objective("checks passed")["maximise"], "checksPassed")

    def test_a_range_is_refused_for_one_reason_once_5_4_is_built(self):
        w = self.w
        self.assertEqual(w.range_reasons(), 1)
        w.built = {"2.5", "5.3"}
        self.assertEqual(w.range_reasons(), 2)

    # --- BS-189

    def test_three_nodes_whose_caps_exceed_the_budget(self):
        s, w = self.steps, self.w
        s.three_nodes(self.ctx, "j1", 1.0)
        job = self.job()
        nodes = self.nodes(job)
        self.assertEqual(sorted(nodes), ["n1", "n2", "n3"])
        caps = [n["budget"]["costCapUsd"] for n in nodes.values()]
        self.assertGreater(sum(caps), job["spec"]["budget"]["costCapUsd"])
        self.assertEqual(job["spec"]["budget"]["costCapUsd"], 1.0)
        self.assertEqual(sorted(n["model"] for n in nodes.values()), ["tm-1", "tm-2", "tm-3"])
        for model in ("tm-1", "tm-2", "tm-3"):
            price = w.prices[model]["inputPerMTok"]
            self.assertAlmostEqual(bd.USAGE_TOKENS * price / 1e6, 0.30)
        call = lambda q: {"call": {"name": "probe-reads", "arguments": {"q": q}}}  # noqa: E731
        self.assertEqual(w.script[:3], [{"wait": "first", "then": call(1)},
                                        {"wait": "second", "then": call(2)}, call(3)])
        self.assertEqual(sorted(w.model_scripts), ["tm-2", "tm-3"])
        self.assertEqual(w.model_scripts["tm-3"]["steps"][:2], w.script[:2])
        self.assertEqual(len({str(c) for c in w.script}), bd.CALLS)
        self.assertEqual([caps[0] / 1.0] * 3, caps)
        self.assertLess(2 * 0.30, caps[0])
        self.assertGreater(caps[0], 0.6)
        # The lock step: each stage is released on every model once each has the requests.
        seen = []

        class Model:
            def __init__(self, name):
                self.name, self.n = name, 0

            def count(self):
                self.n += 1
                return self.n

            def control(self, what, body=None):
                seen.append((self.name, what, body))

        w.doubles.update({m: Model(m) for m in ("tm-1", "tm-2", "tm-3")})
        w.wait_for = lambda what, ask, timeout=0: [ask() for _ in range(3)][-1]
        w.during_run[0]()
        self.assertEqual([(m, b["wait"]) for m, _, b in seen],
                         [(m, st) for st in ("first", "second") for m in ("tm-1", "tm-2", "tm-3")])
        with self.assertRaises(AssertionError):
            s.three_nodes(self.ctx, "j9", 1.0)

    def test_no_call_after_the_cap(self):
        s, w = self.steps, self.w
        w.spend["nodes"] = ["n1", "n2"]
        base = [record(1, "attempt-started", attempt="a1", node="n1"),
                record(2, "attempt-started", attempt="a2", node="n2"),
                record(3, "intent", attempt="a1", call="c1"),
                record(4, "intent", attempt="a2", call="c2"),
                record(5, "settlement", call="c1", costUsd=0.6),
                record(6, "settlement", call="c2", costUsd=0.6)]
        stop = [record(7, "abandoned", reason="budget", spent=1.2)]
        logs = {"log": Log(base + stop)}
        w.log = lambda: logs["log"]
        c = self.ctx
        s.no_call_after_cap(c, "j1", 1.0)
        logs["log"] = Log(base + [record(7, "intent", attempt="a1", call="c3")] + [
            record(8, "abandoned", reason="budget", spent=1.2)])
        with self.assertRaises(AssertionError):
            s.no_call_after_cap(c, "j1", 1.0)
        logs["log"] = Log(base[:5] + stop)
        with self.assertRaises(AssertionError):  # the spend never reached the cap
            s.no_call_after_cap(c, "j1", 1.0)
        w.spend["nodes"] = ["n1", "n3"]
        logs["log"] = Log(base + stop)
        with self.assertRaises(AssertionError):  # n3 made no call
            s.no_call_after_cap(c, "j1", 1.0)

    def test_every_running_attempt_recorded_cancelled(self):
        s, w = self.steps, self.w
        w.settle = lambda: None
        started = [record(1, "attempt-started", attempt="a1", node="n1"),
                   record(2, "attempt-started", attempt="a2", node="n2"),
                   record(3, "attempt-started", attempt="a3", node="n3")]
        stop = record(4, "abandoned", reason="budget", spent=1.0)
        ended = [record(5, "attempt-ended", attempt="a1", outcome="cancelled"),
                 record(6, "attempt-ended", attempt="a2", outcome="cancelled"),
                 record(7, "attempt-ended", attempt="a3", outcome="cancelled")]
        logs = {"log": Log(started + [stop] + ended)}
        w.log = lambda: logs["log"]
        s.running_recorded(self.ctx, "j1", "cancelled")
        # Cancelled before the stop's record, in the same append, is as good.
        logs["log"] = Log(started + ended + [record(8, "abandoned", reason="budget", spent=1.0)])
        s.running_recorded(self.ctx, "j1", "cancelled")
        # One attempt that ended as it was stopped, in another way, or never ended.
        logs["log"] = Log(started + [stop] + ended[:2] + [record(7, "attempt-ended", attempt="a3",
                                                                 outcome="success")])
        with self.assertRaises(AssertionError):
            s.running_recorded(self.ctx, "j1", "cancelled")
        logs["log"] = Log(started + [stop] + ended[:2])
        with self.assertRaises(AssertionError):
            s.running_recorded(self.ctx, "j1", "cancelled")
        # One that ended before the stop, blocked, is not running.
        logs["log"] = Log(started + [record(3, "attempt-ended", attempt="a3", outcome="blocked"),
                                     stop] + ended[:2])
        s.running_recorded(self.ctx, "j1", "cancelled")
        # Nothing was running: the scenario never tested what it says.
        logs["log"] = Log(started + [record(3, "attempt-ended", attempt=a, outcome="success")
                                     for a in ("a1", "a2", "a3")] + [stop])
        with self.assertRaises(AssertionError):
            s.running_recorded(self.ctx, "j1", "cancelled")
        with self.assertRaises(AssertionError):
            s.running_recorded(self.ctx, "j1", "success")

    def test_abandoned_naming_the_budget(self):
        s, w = self.steps, self.w
        w.budget["costCapUsd"] = 1.0
        stop = record(4, "abandoned", reason="budget", spent=1.2)
        logs = {"log": Log([stop]), "job": {"state": "abandoned"}}
        w.log, w.job = (lambda: logs["log"]), (lambda: logs["job"])
        s.abandoned_naming_budget(self.ctx, "j1")
        logs["job"] = {"state": "running", "outcome": "abandoned"}
        s.abandoned_naming_budget(self.ctx, "j1")
        for bad in (record(4, "abandoned", reason="deadline"),
                    record(4, "abandoned", reason="budget", spent=0.5),
                    record(4, "abandoned", reason="budget")):
            logs["log"] = Log([bad])
            with self.assertRaises(AssertionError):
                s.abandoned_naming_budget(self.ctx, "j1")
        logs["log"] = Log([stop, record(5, "discharged", result="d")])
        with self.assertRaises(AssertionError):
            s.abandoned_naming_budget(self.ctx, "j1")
        logs["log"] = Log([stop])
        logs["job"] = {"state": "running"}
        with self.assertRaises(AssertionError):
            s.abandoned_naming_budget(self.ctx, "j1")

    # --- BS-190

    def test_a_job_with_a_deadline_and_work_that_outlasts_it(self):
        s, w = self.steps, self.w
        s.deadline_and_work(self.ctx, "j1", 60)
        job = self.job()
        nodes = self.nodes(job)
        self.assertEqual(sorted(nodes), ["n1", "n2"])
        self.assertEqual(job["spec"]["budget"]["deadlineSeconds"], 60)
        self.assertEqual(job["spec"]["result"], "n2")
        self.assertEqual(nodes["n2"]["inputs"], [{"from": "n1"}])
        self.assertIn("probe-gate", nodes["n1"]["tools"])
        self.shell(nodes["n1"]["program"]["command"][-1])
        self.shell(nodes["n2"]["program"]["command"][-1])

    def test_no_new_attempt_after_the_deadline(self):
        s, w = self.steps, self.w
        w.settle = lambda: None
        a = record(1, "attempt-started", attempt="a1", node="n1")
        stop = record(2, "abandoned", reason="deadline")
        end = record(3, "attempt-ended", attempt="a1", outcome="cancelled")
        logs = {"log": Log([a, stop, end])}
        w.log = lambda: logs["log"]
        s.no_new_attempt(self.ctx, "j1")
        logs["log"] = Log([a, stop, record(3, "attempt-started", attempt="a2", node="n2"), end])
        with self.assertRaises(AssertionError):
            s.no_new_attempt(self.ctx, "j1")
        logs["log"] = Log([a, record(2, "abandoned", reason="budget"), end])
        with self.assertRaises(AssertionError):
            s.no_new_attempt(self.ctx, "j1")

    # --- BS-191

    def test_the_steps_of_a_job_out_of_budget(self):
        s, w = self.steps, self.w
        s.contract_two_checks(self.ctx, "j1", "chk-a", "chk-b")
        s.first_passes_a(self.ctx, "j1", "chk-a")
        job = self.job()
        w.apply([job])
        self.assertEqual(job["spec"]["accepts"], {"checks": ["chk-a", "chk-b"]})
        self.assertEqual(job["spec"]["budget"], {"costCapUsd": 1.0, "deadlineSeconds": JOB_DEADLINE})
        node = self.nodes(job)["n1"]
        self.assertEqual((node["executes"], node["model"]), ("agent", "tm"))
        self.assertAlmostEqual(bd.USAGE_TOKENS * w.prices["tm"]["inputPerMTok"] / 1e6, 0.40)
        self.assertTrue(w.tm_numbered)
        checks = {m["metadata"]["name"]: m for m in self.api.applied if m["kind"] == "Check"}
        self.assertEqual(sorted(checks), ["chk-a", "chk-b"])
        for m in checks.values():
            self.assertEqual(m["spec"]["falsePositiveRate"], 0.01)
        first = w.sealed["first"]
        script_a = w.checks["chk-a"]
        self.shell(script_a)
        for text, status in ((first, 0), (f"{w.final_text} 2", 1), (f"{w.final_text} 11", 1)):
            out = Path(self.tmp) / "output"
            out.write_text(text, encoding="utf-8")
            sh = shutil.which("sh")
            if not sh:
                self.skipTest("no shell")
            done = subprocess.run([sh, "-c", script_a.replace("/run/drome/output", out.as_posix())],
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, status, text)
        self.assertEqual(w.checks["chk-b"], 'echo "the check exits with status 1"; exit 1')
        with self.assertRaises(AssertionError):
            s.first_passes_a(self.ctx, "j1", "chk-c")

    def test_the_artifact_delivered(self):
        s, w = self.steps, self.w
        w.spend["checks"] = ("chk-a", "chk-b")
        w.job_id = "job-1"
        d1 = record(1, "acceptance", result="d1", decision="rejected", checks=[
            {"check": "chk-a@1", "outcome": "pass"}, {"check": "chk-b@1", "outcome": "fail"}])
        d2 = record(2, "acceptance", result="d2", decision="rejected", checks=[
            {"check": "chk-a@1", "outcome": "fail"}, {"check": "chk-b@1", "outcome": "fail"}])
        logs = {"log": Log([d1, d2]), "result": {"state": "abandoned", "artifact": "d1", "failure": None}}
        w.log = lambda: logs["log"]
        w._api = types.SimpleNamespace(view=lambda job=None, show="all": logs[show])
        s.delivered_first(self.ctx, "j1")
        logs["result"] = {"state": "abandoned", "artifact": "d2", "failure": None}
        with self.assertRaises(AssertionError):
            s.delivered_first(self.ctx, "j1")
        logs["result"] = {"state": "discharged", "artifact": "d1", "failure": None}
        with self.assertRaises(AssertionError):
            s.delivered_first(self.ctx, "j1")
        logs["result"] = {"state": "abandoned", "artifact": "d1", "failure": None}
        logs["log"] = Log([d1])
        with self.assertRaises(AssertionError):
            s.delivered_first(self.ctx, "j1")
        d3 = record(2, "acceptance", result="d1", decision="rejected", checks=[
            {"check": "chk-a@1", "outcome": "fail"}, {"check": "chk-b@1", "outcome": "fail"}])
        logs["log"] = Log([d1, d3])
        with self.assertRaises(AssertionError):
            s.delivered_first(self.ctx, "j1")

    # --- BS-192

    def test_a_job_whose_only_path_fails(self):
        s, w = self.steps, self.w
        w.classes["probe-acts"] = "acts"
        s.only_path(self.ctx, "j1", "n1", "x1")
        job = self.job()
        nodes = self.nodes(job)
        self.assertEqual(sorted(nodes), ["n1", "n2", "x1"])
        self.assertEqual(job["spec"]["result"], "n2")
        self.assertEqual(nodes["n2"]["inputs"], [{"from": "n1"}])
        self.assertNotIn("inputs", nodes["x1"])
        self.assertEqual((nodes["n1"]["tools"], nodes["n1"]["approval"]), (["probe-acts"], {"mode": "each"}))
        self.assertEqual(w.approver, "deny")
        self.assertEqual(w.policy["approvers"], [w.me()])
        self.assertIn("c1", w.calls)
        self.shell(nodes["x1"]["program"]["command"][-1])
        with self.assertRaises(AssertionError):
            s.only_path(self.ctx, "j1", "n7", "x1")

    def test_the_thens_of_a_failed_job(self):
        s, w = self.steps, self.w
        w.job_id = "job-1"
        failed = record(4, "failed", node="n1", **{"class": "policy"}, reason="denied")
        logs = {"log": Log([failed]), "job": {"state": "failed"},
                "result": {"state": "failed", "artifact": None,
                           "failure": {"node": "n1", "class": "policy", "reason": "denied"}}}
        w.log, w.job = (lambda: logs["log"]), (lambda: logs["job"])
        w._api = types.SimpleNamespace(view=lambda job=None, show="all": logs[show])
        s.failed_naming(self.ctx, "j1", "n1", "policy")
        s.result_is_failure(self.ctx, "j1")
        with self.assertRaises(AssertionError):
            s.failed_naming(self.ctx, "j1", "n2", "policy")
        with self.assertRaises(AssertionError):
            s.failed_naming(self.ctx, "j1", "n1", "capability")
        logs["log"] = Log([failed, record(5, "abandoned", reason="budget")])
        with self.assertRaises(AssertionError):
            s.failed_naming(self.ctx, "j1", "n1", "policy")
        logs["log"] = Log([failed])
        logs["job"] = {"state": "abandoned"}
        with self.assertRaises(AssertionError):
            s.failed_naming(self.ctx, "j1", "n1", "policy")
        logs["result"] = dict(logs["result"], artifact="d1")
        with self.assertRaises(AssertionError):
            s.result_is_failure(self.ctx, "j1")
        logs["result"] = {"state": "failed", "artifact": None,
                          "failure": {"node": "n1", "class": "policy", "reason": "other"}}
        with self.assertRaises(AssertionError):
            s.result_is_failure(self.ctx, "j1")
        logs["result"] = {"state": "abandoned", "artifact": None, "failure": None}
        with self.assertRaises(AssertionError):
            s.result_is_failure(self.ctx, "j1")

    def test_a_node_fails_with_the_class_policy_alone(self):
        s, w = self.steps, self.w
        w.node = {"program": {"image": "i", "script": "true"}, "tools": []}
        with self.assertRaises(AssertionError):
            s.node_fails(self.ctx, "n1", "capability")

    # --- BS-193 to BS-195

    def test_a_range_and_a_fixed_width(self):
        s, w = self.steps, self.w
        s.range_and_fixed(self.ctx, "n1", 5, "n2", 3)
        s.maximises_within(self.ctx, "j1")
        job = self.job()
        nodes = self.nodes(job)
        self.assertEqual(sorted(nodes), ["f-n1", "f-n2", "n1", "n2", "r"])
        self.assertEqual((nodes["n1"]["width"], nodes["n2"]["width"]), ({"auto": True, "max": 5}, 3))
        self.assertEqual(nodes["f-n1"]["fuse"], {"of": "n1", "mode": "firstPass", "checks": ["chk-schema"]})
        self.assertEqual(job["spec"]["result"], "r")
        self.assertEqual(nodes["r"]["inputs"], [{"from": "f-n1"}, {"from": "f-n2"}])
        self.assertEqual(job["spec"]["objective"], {"maximise": "checksPassed", "within": ["budget", "deadline"]})
        check = [m for m in self.api.applied if m["kind"] == "Check"]
        self.assertEqual(len(check), 1)
        self.assertGreaterEqual(check[0]["spec"]["validatedCandidates"], 5)
        self.shell(nodes["n1"]["program"]["command"][-1])
        with self.assertRaises(AssertionError):
            s.range_and_fixed(self.ctx, "n1", 4, "n2", 3)

    def test_a_range_alone_and_its_objectives(self):
        s, w = self.steps, self.w
        s.range_new_class(self.ctx, "n1", 5)
        job = self.job()
        self.assertEqual(sorted(self.nodes(job)), ["f-n1", "n1"])
        self.assertEqual(job["spec"]["result"], "f-n1")
        self.assertNotIn("objective", job["spec"])
        s.no_objective(self.ctx, "j1")
        self.assertEqual(w.refusal_names, ["objective"])
        self.assertNotIn("objective", self.job()["spec"])
        for step, want in ((s.maximises_checks, "checksPassed"), (s.maximises_speed, "speed"),
                           (s.maximises_within, "checksPassed")):
            step(self.ctx, "j1")
            self.assertEqual(self.job()["spec"]["objective"],
                             {"maximise": want, "within": ["budget", "deadline"]})
        with self.assertRaises(AssertionError):
            s.maximises_speed(self.ctx, "j9")
        with self.assertRaises(AssertionError):
            s.range_declared(self.ctx, "n1", 3)

    def choice(self, node="n1", value=1, rule="no history: cheapest", history=0, objective=None):
        return record(2, "choice", node=node, field="width", value=value, rule=rule, inputs={
            "taskClass": node, "history": history,
            "objective": objective or {"maximise": "checksPassed", "within": ["budget", "deadline"]}})

    def test_the_width_recorded(self):
        s, w = self.steps, self.w
        s.range_and_fixed(self.ctx, "n1", 5, "n2", 3)
        s.maximises_within(self.ctx, "j1")
        attempts = [record(3, "attempt-started", attempt="a1", node="n1"),
                    record(4, "attempt-started", attempt="a2", node="n2"),
                    record(5, "attempt-started", attempt="a3", node="n2"),
                    record(6, "attempt-started", attempt="a4", node="n2")]
        logs = {"log": Log([self.choice(value=1)] + attempts)}
        w.log = lambda: logs["log"]
        s.width_between(self.ctx, "n1", 1, 5)
        s.width_is(self.ctx, "n2", 3)
        with self.assertRaises(AssertionError):  # a width that was declared is no choice
            logs["log"] = Log([self.choice(value=1), self.choice(node="n2", value=3)] + attempts)
            s.width_is(self.ctx, "n2", 3)
        logs["log"] = Log([self.choice(value=1)] + attempts[:1] + attempts[1:3])
        with self.assertRaises(AssertionError):
            s.width_is(self.ctx, "n2", 3)
        for bad in (self.choice(value=6), self.choice(value=2), self.choice(rule="guess"),
                    self.choice(objective={"maximise": "speed", "within": ["budget"]})):
            logs["log"] = Log([bad] + attempts)
            with self.assertRaises(AssertionError):
                s.width_between(self.ctx, "n1", 1, 5)
        logs["log"] = Log(attempts)
        with self.assertRaises(AssertionError):  # no choice record
            s.width_between(self.ctx, "n1", 1, 5)
        late = record(9, "choice", node="n1", field="width", value=1, rule="cheapest", inputs={
            "taskClass": "n1", "history": 0, "objective": w.objective})
        logs["log"] = Log(attempts + [late])
        with self.assertRaises(AssertionError):  # after the first attempt
            s.width_between(self.ctx, "n1", 1, 5)

    def test_the_rule_recorded(self):
        s, w = self.steps, self.w
        s.range_new_class(self.ctx, "n1", 5)
        s.maximises_speed(self.ctx, "j1")
        speed = {"maximise": "speed", "within": ["budget", "deadline"]}
        attempts = [record(3, "attempt-started", attempt="a1", node="n1")]
        logs = {"log": Log([self.choice(objective=speed)] + attempts)}
        w.log = lambda: logs["log"]
        s.width_is(self.ctx, "n1", 1)
        s.names_rule(self.ctx, "no history: cheapest")
        for bad in (self.choice(objective=speed, rule="cheapest"), self.choice(objective=speed, history=2),
                    self.choice(objective=speed, value=2), self.choice()):
            logs["log"] = Log([bad] + attempts)
            with self.assertRaises(AssertionError):
                s.names_rule(self.ctx, "no history: cheapest")
                s.width_is(self.ctx, "n1", 1)


class Readers(unittest.TestCase):
    def test_spend_is_the_sum_of_settlements_whichever_node(self):
        log = Log([record(1, "settlement", call="c1", costUsd=0.3),
                   record(2, "settlement", call="c2"),
                   record(3, "settlement", call="c3", costUsd=0.3),
                   record(4, "intent", call="c4"),
                   record(5, "settlement", call="c4", costUsd=0.4)])
        self.assertAlmostEqual(bd.spend_at(log), 1.0)
        self.assertAlmostEqual(bd.spend_at(log, 3), 0.6)
        self.assertEqual(bd.reached_at(log, 1.0)["seq"], 5)
        self.assertIsNone(bd.reached_at(log, 1.5))
        self.assertEqual(bd.reached_at(log, 0.6)["seq"], 3)

    def test_the_stop_is_the_only_one(self):
        w = types.SimpleNamespace(log=lambda: Log([record(1, "abandoned", reason="budget")]))
        self.assertEqual(bd.stop_of(w)["kind"], "abandoned")
        w = types.SimpleNamespace(log=lambda: Log([]))
        with self.assertRaises(AssertionError):
            bd.stop_of(w)
        w = types.SimpleNamespace(log=lambda: Log([record(1, "abandoned"), record(2, "failed")]))
        with self.assertRaises(AssertionError):
            bd.stop_of(w)

    def test_the_default_check_is_unchanged(self):
        self.assertEqual(ACCEPT, "chk-accept")


if __name__ == "__main__":
    unittest.main()
