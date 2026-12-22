# SPDX-License-Identifier: Apache-2.0
"""Self-test of batch fixes-18's support, on its own, before any step relies on it: the manifests the
steps of BS-933 to BS-937 build (areas 1.2 and 1.8), what "it is refused, the reason naming …" reads
of BS-937's Model, and World.checks_pending, the wait for a contract's checks that issue #349 adds
to World.settle.

    python -m unittest discover -s test/support -t test -p test_fixes18.py -v

Nothing here needs drome. The manifests of the batch's new shapes are validated in
test/support/test_manifests.py, test_every_manifest_of_fixes_18.
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import claude_code as cc  # noqa: E402
from support import limits as lm  # noqa: E402
from support.test_manifests import CLASSES, Endpoint, validator  # noqa: E402
from support.world import World  # noqa: E402

STEPS = str(Path(__file__).resolve().parents[1] / "steps")


class Context:
    pass


class Offline(World):
    """A World whose API is the test's own, answering what the waits read."""

    @property
    def api(self):
        return self._api


class Api:
    def __init__(self):
        self.job, self.records = {"state": "running"}, []

    def view(self, job=None, show="all", after=0):
        return {"records": self.records} if show == "log" else self.job

    def build(self):
        return {"areas": ["1.4", "2.5", "5.3"]}


def rec(seq, kind, **body):
    return {"seq": seq, "kind": kind, "body": body}


class Fixes18(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()
        if STEPS not in sys.path:
            sys.path.insert(0, STEPS)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fixes18-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.classes = dict(CLASSES)
        w.doubles = {t: Endpoint(f"mcp://127.0.0.1:{9000 + i}/mcp")
                     for i, t in enumerate(CLASSES) if CLASSES[t] != "sandbox"}
        w.doubles["tm"] = Endpoint("http://127.0.0.1:9100/v1")
        w.models = ["tm"]
        w.job_name, w.node_name = "j1", "n1"
        self.w = w
        self.c = Context()
        self.c.world = w

    def assertValid(self, manifest):
        errors = sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def tool(self, name, cls, **settings):
        """As tool_with_risk_class registers it, without drome: World.add_tool's settings."""
        self.w.classes[name] = cls
        self.w.settings[name] = settings
        self.w.doubles.setdefault(name, Endpoint(f"mcp://127.0.0.1:{9200 + len(self.w.doubles)}/mcp"))
        return self.w.tool_manifest(name)

    # --- area 1.2: BS-933 to BS-935

    def test_a_node_that_declares_no_approval(self):
        import approvals as ap
        import jobs as jb
        import questions as qs
        w = self.w
        jb.node_with_tool_and_model(self.c, "n1", "effect", "probe-acts", "tm")
        w.node["approval"] = {"mode": "each"}
        ap.no_approval(self.c, "n1")
        job = w.job_manifest()
        self.assertValid(job)
        node = job["spec"]["nodes"][0]
        self.assertEqual((node["tools"], node.get("approval")), (["probe-acts"], None))
        qs.reserves_class(self.c, "j1", "reboot")  # BS-933's policy
        self.assertEqual(w.policy["reservedForPerson"], ["reboot"])
        self.assertValid(w.policy_manifest())

    def test_a_pre_approval_by_count_alone(self):
        import approvals as ap
        import jobs as jb
        for tool in ("probe-send", "probe-acts"):
            with self.subTest(tool=tool):
                self.setUp()
                w = self.w
                self.tool(tool, "acts", riskClass="send-outside",
                          targetArg=None if tool == "probe-send" else "device")
                jb.node_with_tool_and_model(self.c, "n1", "effect", tool, "tm")
                ap.pre_approved_by_count(self.c, "n1", tool, 2)
                job = w.job_manifest()
                # Valid by the schema in both: that a tool with a target is pre-approved by target
                # is drome's to refuse at admission (FS-944).
                self.assertValid(job)
                self.assertEqual(job["spec"]["nodes"][0]["approval"],
                                 {"mode": "preApproved", "tools": [tool], "count": 2})
                self.assertEqual(w.policy["approvers"], [w.me()])
                self.assertValid(w.policy_manifest())

    def test_three_calls_to_a_tool_of_no_target(self):
        import calls as cl
        import jobs as jb
        w = self.w
        self.tool("probe-send", "acts", riskClass="send-outside", targetArg=None)
        jb.node_with_tool_and_model(self.c, "n1", "effect", "probe-send", "tm")
        cl.model_responds_three_calls(self.c, "tm", "c1", "c2", "c3", "probe-send")
        self.assertEqual([(c.target, c.nth, c.args) for c in w.calls.values()],
                         [("probe-send", i, {"q": i}) for i in (1, 2, 3)])
        self.assertEqual([s["call"] for s in w.model_steps()],
                         [{"name": "probe-send", "arguments": {"q": i}} for i in (1, 2, 3)])
        with self.assertRaises(AssertionError):
            cl.model_responds_three_calls(self.c, "tm2", "c1", "c2", "c3", "probe-send")

    # --- area 1.8: BS-936 and BS-937

    def test_what_bs_937s_then_reads(self):
        import finished as fs
        w = self.w
        m = cc.registration(lm.CC_MODEL, lm.CC, cc.VERSION)
        refused = {"outcome": "refused", "reasons": ["/spec: responseLimit is not allowed on claude-code:"]}
        w.limits["applied"] = {"manifest": m, "answer": refused}
        fs.refused_naming(self.c, "responseLimit")
        with self.assertRaises(AssertionError):
            fs.refused_naming(self.c, "credential")
        w.limits["applied"]["answer"] = {"outcome": "registered", "reasons": []}
        with self.assertRaises(AssertionError):
            fs.refused_naming(self.c, "responseLimit")
        # Refused as not built is not FS-946's refusal (seen against main's drome, f330678's areas).
        w.limits["applied"]["answer"] = {"outcome": "refused", "reasons": [
            "/spec/responseLimit: not built yet: this drome builds areas 1.1, 1.2"]}
        with self.assertRaises(AssertionError):
            fs.refused_naming(self.c, "responseLimit")

    # --- issue #349: the wait for a contract's checks

    def offline(self, output):
        w = Offline(tempfile.mkdtemp(dir=self.tmp))
        w._api = Api()
        w.job_name, w.node_name, w.job_id = "j1", "n1", "job-1"
        w.node = {"kind": "derivation", "output": output}
        return w, w._api

    def test_settle_waits_for_every_check_a_running_attempt_has_declared(self):
        """BS-54: a schema, an invariant and a Check; the attempt has handed over its output, its
        schema check is recorded and its Check's unit has not started."""
        a = "a" * 64
        w, api = self.offline({"schema": {"type": "object"}, "invariants": ["inv-nonempty"],
                               "checks": ["chk-runs"], "strength": "executable"})
        self.assertFalse(w.checks_pending())  # nothing handed over
        api.records = [rec(1, "attempt-started", node="n1", attempt="a1"),
                       rec(2, "emitted", attempt="a1", output=a),
                       rec(3, "check", artifact=a, check="schema", result="pass")]
        self.assertTrue(w.checks_pending())
        api.records.append(rec(4, "check", artifact=a, check="inv-nonempty@1", result="pass"))
        self.assertTrue(w.checks_pending())
        api.records.append(rec(5, "check", artifact=a, check="chk-runs@1", result="pass"))
        self.assertFalse(w.checks_pending())  # all three recorded
        api.records[-1] = rec(5, "attempt-ended", attempt="a1", outcome="failed")
        self.assertFalse(w.checks_pending())  # the attempt ended: none is coming
        api.records[-1] = rec(5, "check", artifact=a, check="inv-nonempty@1", result="fail")
        api.records[3] = rec(4, "check", artifact=a, check="schema", result="fail")
        self.assertFalse(w.checks_pending())  # one failed: the rest need not run
        api.records = api.records[:3]
        for ended in ("discharged", "abandoned", "failed", "cancelled"):
            api.job = {"state": ended}
            self.assertFalse(w.checks_pending(), ended)
        api.job = {"state": "running"}
        self.assertTrue(w.checks_pending())
        w.check_held = "n1"  # the harness holds this node's check open (BS-81)
        self.assertFalse(w.checks_pending())
        w.check_held = None
        api.records[0] = rec(1, "attempt-started", node="n2", attempt="a1")  # not a node it names
        self.assertFalse(w.checks_pending())

    def test_no_contract_and_a_node_beside_it(self):
        a, b = "a" * 64, "b" * 64
        w, api = self.offline(None)
        api.records = [rec(1, "attempt-started", node="n1", attempt="a1"),
                       rec(2, "emitted", attempt="a1", output=a)]
        self.assertFalse(w.checks_pending())  # n1 declares no check
        w.extra_nodes["n2"] = {"output": {"schema": {"type": "object"}, "checks": ["chk-runs"]}}
        api.records += [rec(3, "attempt-started", node="n2", attempt="a2"),
                        rec(4, "emitted", attempt="a2", output=b),
                        rec(5, "check", artifact=b, check="schema", result="pass")]
        self.assertTrue(w.checks_pending())
        self.assertTrue(w.pending())

    def test_settle_ends_on_a_quiet_log_once_nothing_is_pending(self):
        """The two ends settle has: a node ended with nothing pending returns at once; one pending
        keeps the wait going past QUIET, here cut short by the deadline a test sets."""
        from support import world as wd
        w, api = self.offline({"schema": {"type": "object"}, "checks": ["chk-runs"]})
        w.drome = type("D", (), {"alive": staticmethod(lambda: True)})()
        w.doubles, w.events = {}, None
        w.node_state = lambda node=None: "done"
        w.settle()  # nothing handed over: returns on the first quiet look
        api.records = [rec(1, "attempt-started", node="n1", attempt="a1"),
                       rec(2, "emitted", attempt="a1", output="a" * 64),
                       rec(3, "check", artifact="a" * 64, check="schema", result="pass")]
        looks = []
        old_wait, old_quiet = wd.SETTLE_WAIT, wd.QUIET
        wd.SETTLE_WAIT, wd.QUIET = 2.0, 0.0
        try:
            real = w.checks_pending
            w.checks_pending = lambda: looks.append(1) or real()
            w.settle()
        finally:
            wd.SETTLE_WAIT, wd.QUIET = old_wait, old_quiet
        self.assertGreater(len(looks), 1, "settle returned while a check was still to come")


if __name__ == "__main__":
    unittest.main()
