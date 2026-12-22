# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/registrations.py and the steps of area 7.2 (test/steps/registrations.py): the
manifests they build against SCHEMA.yaml, the programs that register, and the readings of drome's
answers. No drome is needed: the world's API is the recorder of test_projects.py, which admits what
validates, with this area's reads answered from what each test gives it."""
import json
import shutil
import subprocess
import tempfile
import unittest

from support import exports as ex
from support import registrations as rg
from support.test_manifests import CLASSES, Endpoint, validator
from support.test_projects import Offline, Recorder
from support.world import REPORTER, World

D1, D2 = "1" * 64, "2" * 64


def node_of(doc, name):
    return [n for n in doc["spec"]["nodes"] if n["name"] == name][0]


def record(seq, kind, **body):
    return {"seq": seq, "kind": kind, "at": "2026-10-10T00:00:00.000Z", "body": body,
            "hash": f"{seq:064x}", "prev": f"{seq - 1:064x}"}


class Double(Endpoint):
    def __init__(self, endpoint):
        super().__init__(endpoint)
        self.controls = []

    def control(self, path, body=None):
        self.controls.append((path, body))
        return {}


class Reads(Recorder):
    """The recorder, answering objects and logs from what a test sets."""

    def __init__(self, test):
        super().__init__(test)
        self.objects, self.logs = {}, {}

    def object(self, kind, name, version=None):
        held = self.objects.get((kind, name)) or {}
        if version is None:
            version = max(held) if held else None
        if version not in held:
            raise self.drome.Refused(f"no {kind} {name} {version}")
        return held[version]

    def absent(self):
        return (self.drome.Refused,)

    def view(self, job=None, show="all", after=0):
        assert show == "log", show
        return {"records": self.logs.get(job, [])}

    def labels(self, digest):
        return {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}


class RegistrationsHold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="registrations-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.__class__ = Offline
        w._api = Reads(self)
        w.classes = dict(CLASSES)
        w.doubles = {t: Double(f"mcp://127.0.0.1:{9800 + i}/mcp") for i, t in enumerate(CLASSES)
                     if CLASSES[t] != "sandbox"}
        w.doubles["tm"] = Double("http://127.0.0.1:9890/v1")
        w.doubles[rg.FT_DOUBLE] = Double("http://127.0.0.1:9891/v1")
        w.models = ["tm"]
        w.built = {"2.5", "6.1", "6.2", "7.1", "7.2"}
        w.channel, w.channel_registered = "base-notify", True
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        rg.state(w).update(ready=True, cases=rg.DEFAULT_CASES, margin=rg.DEFAULT_MARGIN, current=0,
                           adoption=True, policy_version=0, candidates=[], allow=False,
                           markers={"current": "skill-current-x"})
        self.w = w

    def assertValid(self, manifest):
        errors = sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def test_every_manifest_of_area_7_2(self):
        """The policy with and without its entry, of 2 cases and of 20; the Checks; sk-br; j1 with one and
        two candidates; the derivation's job; jm; the serving version of m-ft; ju."""
        w = self.w
        s = rg.state(w)
        w.skills[rg.SKILL] = "sk-br, version 1"
        self.assertValid(w.skill_manifest(rg.SKILL))
        rg.declare_policy(w)
        s["adoption"] = False
        no_cases = rg.policy_manifest(w)
        self.assertValid(no_cases)
        self.assertNotIn("adoption", no_cases["spec"])
        s.update(adoption=True, cases=20, margin=2)
        rg.declare_policy(w)
        policies = [m for m in w._api.applied if m["kind"] == "Policy"]
        self.assertEqual([m["metadata"]["version"] for m in policies], [1, 3])
        entry = policies[-1]["spec"]["adoption"][0]
        self.assertEqual((entry["kind"], entry["name"], entry["model"], entry["margin"]), ("Skill", rg.SKILL, "tm", 2))
        self.assertEqual([c["check"] for c in entry["cases"]], [f"chk-case-{k:02d}" for k in range(1, 21)])
        self.assertEqual(policies[-1]["spec"]["approvers"], [rg.NOT_OWNER])
        checks = [m["metadata"]["name"] for m in w._api.applied if m["kind"] == "Check"]
        self.assertEqual(checks, [f"chk-case-{k:02d}" for k in range(1, 21)])
        rg.candidate(w)
        rg.candidate(w, 3)
        one, two = rg.skill_doc(w, 1), rg.skill_doc(w, 2)
        derivation = rg.registering_doc(w, rg.DERIVATION_JOB, rg.DERIVATION, None,
                                        [("s1", rg.producer(w, "x"))], ask=False, touches=False)
        rg.state(w)["ft"] = {"weights": D1, "registered": 1}
        docs = [one, two, derivation, rg.ft_doc(w), rg.user_doc(w, 1), rg.user_doc(w, 2)]
        for doc in docs:
            with self.subTest(job=doc["metadata"]["name"]):
                self.assertValid(doc)
                self.assertEqual(doc["metadata"]["project"], rg.DEFAULT)
        g1 = node_of(two, rg.REGISTERER)
        self.assertEqual((g1["touches"], g1["registers"], g1["tools"]), ("effect", {"kind": "Skill", "name": rg.SKILL},
                                                                        [REPORTER]))
        self.assertEqual(g1["inputs"], [{"from": "s1"}, {"from": "s2"}])
        self.assertEqual(two["spec"]["result"], rg.REGISTERER)
        self.assertEqual(two["spec"]["policy"], rg.POLICY)
        self.assertEqual(node_of(two, "s1")["output"]["checks"], [rg.TEXT_CHECK])
        self.assertNotIn("touches", node_of(derivation, rg.DERIVATION))
        self.assertNotIn("registers", node_of(derivation, rg.DERIVATION))
        jm = docs[3]
        self.assertEqual(node_of(jm, rg.FT_REGISTERER)["registers"], {"kind": "Model", "name": rg.FT})
        self.assertEqual(node_of(jm, rg.TRAINER)["inputs"], [{"dataset": rg.PRIVATE_DATASET}])
        self.assertEqual(node_of(docs[4], rg.USER)["model"], rg.FT)
        self.assertEqual(docs[5]["metadata"]["version"], 2)
        serving = rg.serving_manifest(w, 2)
        self.assertValid(serving)
        self.assertEqual((serving["spec"]["weights"], serving["metadata"]["project"]), (D1, rg.DEFAULT))
        self.assertTrue(serving["spec"]["endpoint"].startswith("http://"))
        registered = {"apiVersion": "drome/v0", "kind": "Model", "metadata": {"name": rg.FT, "version": 1},
                      "spec": {"weights": D1, "contextWindow": rg.WINDOW, "price": dict(rg.FREE)}}
        self.assertValid(registered)

    def test_the_registering_program(self):
        """It reads its inputs, asks, registers the input the answer names, reports, then hands over an
        output; the derivation registers its first input at once."""
        script = rg.registering(rg.JOB, rg.REGISTERER)
        self.assertTrue(script.startswith(ex.inputs_read()))
        self.assertIn("set -- $ds", script)
        self.assertIn("report=ask", script)
        for i in (1, 2):
            self.assertIn(f"*{rg.ASK}r{i}*)", script)
            self.assertIn(f'\\"reference\\":\\"${i}\\"', script)
        self.assertEqual(script.count("report=register"), 2)
        self.assertNotIn("; ;", script)
        self.assertIn("/v1/output", script.split(";")[-2])
        direct = rg.registering(rg.DERIVATION_JOB, rg.DERIVATION, ask=False)
        self.assertNotIn("report=ask", direct)
        self.assertEqual(direct.count("report=register"), 1)
        model = rg.registering(rg.FT_JOB, rg.FT_REGISTERER, {"contextWindow": 8, "price": {"inputPerMTok": 0}})
        self.assertIn('\\"contextWindow\\":8', model)
        sh = shutil.which("sh")
        if sh:
            for s in (script, direct, model):
                r = subprocess.run([sh, "-n", "-c", s], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_the_body_a_program_sends_is_json(self):
        """The register request, run through the shell with $1 set, is the JSON drome must read."""
        sh = shutil.which("sh")
        if not sh:
            self.skipTest("no shell")
        req = rg.register_request("1", {"price": {"inputPerMTok": 0}})
        echo = req.replace(rg.programs.UNIT + " POST /v1/tool/call ", "printf '%s' ")
        r = subprocess.run([sh, "-c", f"set -- {D1}; {echo}"], capture_output=True, text=True)
        self.assertEqual(json.loads(r.stdout), {"tool": rg.REGISTER_TOOL,
                                                "arguments": {"reference": D1, "price": {"inputPerMTok": 0}}})

    def test_tm_answers_by_the_skill_text(self):
        w = self.w
        s = rg.state(w)
        s.update(cases=20, current=12)
        c = rg.candidate(w, 15)
        rg.script_model(w)
        path, body = w.doubles["tm"].controls[0]
        self.assertEqual(path, "script")
        routes = {r["match"]: json.loads(r["final"]) for r in body["routes"]}
        self.assertIn("case-12;", routes["skill-current-x"])
        self.assertNotIn("case-13;", routes["skill-current-x"])
        self.assertIn("case-15;", routes[c["marker"]])
        self.assertNotIn("case-16;", routes[c["marker"]])
        self.assertNotIn("case-", json.loads(body["final"]))
        self.assertEqual(w.doubles["tm"].controls[1][0], "usage")
        self.assertIn(c["marker"], c["text"])

    def test_a_comparison_is_judged(self):
        s = {"cases": 3, "current": 1, "margin": 2}
        body = {"call": "c1", "object": {"kind": "Skill", "name": rg.SKILL}, "current": 1, "margin": 2,
                "cases": [{"case": k, "check": f"chk-case-{k:02d}@1", "current": "pass" if k <= 1 else "fail",
                           "candidate": "pass" if k <= 3 else "fail"} for k in (1, 2, 3)],
                "passes": {"current": 1, "candidate": 3}, "outcome": "offered"}
        rg.assert_comparison(body, s, 3, "offered")
        with self.assertRaises(AssertionError):
            rg.assert_comparison(body, s, 3, "did-not-beat")
        body["cases"][1]["candidate"] = "undecided"
        with self.assertRaises(AssertionError):
            rg.assert_comparison(body, s, 3, "offered")
        lg = rg.Log([record(1, "attempt-started", attempt="c1-cmp-current-1", role="comparison"),
                     record(2, "attempt-started", attempt="c1-cmp-candidate-1"),
                     record(3, "attempt-started", attempt="g1-a1"),
                     record(4, "comparison", **dict(body, outcome="did-not-beat"))])
        self.assertEqual(rg.comparison_attempts(lg, "c1"), {"c1-cmp-current-1", "c1-cmp-candidate-1"})
        self.assertEqual(len(rg.comparisons(lg)), 1)
        self.assertEqual(rg.comparison_at(lg, 4)["call"], "c1")
        with self.assertRaises(AssertionError):
            rg.comparison_at(lg, 3)

    def test_a_skill_s_version_is_read(self):
        w = self.w
        w.skills[rg.SKILL] = "v1 text"
        v1 = {"kind": "Skill", "name": rg.SKILL, "version": 1, "spec": {"text": "v1 text"}, "labels": None,
              "registration": None}
        w._api.objects[("Skill", rg.SKILL)] = {1: v1}
        rg.state(w)["v1"] = dict(v1)
        rg.skill_at_version(w, 1)
        rg.unchanged_v1(w)
        self.assertIsNone(rg.object_or_none(w, "Skill", rg.SKILL, 2))
        w._api.objects[("Skill", rg.SKILL)][2] = dict(v1, version=2)
        with self.assertRaises(AssertionError):
            rg.skill_at_version(w, 1)
        w._api.objects[("Skill", rg.SKILL)][1] = dict(v1, spec={"text": "changed"})
        with self.assertRaises(AssertionError):
            rg.unchanged_v1(w)

    def test_a_refused_registration_is_read_from_the_answer_and_the_log(self):
        w = self.w
        ex.state(w).setdefault("jobs", {})["jdr"] = {"name": "jdr", "project": "default", "answer": {},
                                                     "job": "J1", "nodes": ["dr"]}
        refusal = json.dumps({"outcome": "refused", "call": "c1", "reason": "register-not-declared: dr"})
        w.invocations = lambda target: [{"arguments": {"report": "register", "job": "jdr", "node": "dr",
                                                       "status": "HTTP/1.1 200 OK", "body": refusal}}]
        closing = record(3, "closing", call="c1", target={"kind": "tool", "name": rg.REGISTER_TOOL},
                         outcome="refused", reason="register-not-declared: dr is a derivation")
        w._api.logs["J1"] = [record(1, "admitted", nodes=[]), closing]
        rg.assert_refused(w, "jdr", "register-not-declared")
        w._api.logs["J1"] = [closing, record(4, "intent", call="c1", target={"kind": "tool", "name": rg.REGISTER_TOOL})]
        with self.assertRaises(AssertionError) as e:
            rg.assert_refused(w, "jdr", "register-not-declared")
        self.assertIn("intent", str(e.exception))
        w._api.logs["J1"] = [closing]
        with self.assertRaises(AssertionError):
            rg.assert_refused(w, "jdr", "did-not-beat")

    def test_questions_are_told_apart(self):
        w = self.w
        decide = rg.decider(w)
        reg = {"question": "c1-q", "raisedBy": "registration", "names": {"call": "c1"}}
        self.assertIsNone(decide("g1", reg))
        rg.state(w)["allow"] = True
        self.assertEqual(decide("g1", reg), "allow")
        self.assertEqual(decide("g1", {"question": "q", "names": {"object": {}, "reference": D1}}), "allow")
        with self.assertRaises(AssertionError):
            decide("g1", {"question": "q2", "raisedBy": "approval", "names": {"call": "c2"}})

    def test_g1_is_told_what_to_register(self):
        w = self.w
        rg.answer_asks(w, rg.JOB, rg.REGISTERER, 2)
        path, body = w.doubles[REPORTER].controls[-1]
        self.assertEqual(path, "answer")
        self.assertEqual(body["match"], {"report": "ask", "node": rg.REGISTERER, "job": rg.JOB})
        self.assertEqual(body["results"], [f"{rg.ASK}r1", f"{rg.ASK}r2"])
        self.assertEqual(body["then"], rg.NONE)

    def test_the_jobs_of_bs_321(self):
        """jt in each row: n1 an agent effect node exporting to pb, appending to ds-history, registering
        sk-br under a policy with the adoption entry, or declaring none of them; and a derivation."""
        rows = {"export": lambda w: rg.exporting(w, ex.PB), "append": lambda w: rg.appending(w, rg.ds.HISTORY),
                "register": lambda w: rg.registering_skill(w, rg.SKILL), "none": lambda w: {}}
        for row, declares in rows.items():
            with self.subTest(row=row):
                self.setUp()
                w = self.w
                w.job_name, w.node_name = "jt", "n1"
                rg.act_node(w, "n1", "tm", declares(w))
                job = w.job_manifest()
                self.assertValid(job)
                n1 = node_of(job, "n1")
                self.assertEqual((n1["executes"], n1["touches"], n1["model"], n1["tools"]),
                                 ("agent", "effect", "tm", []))
                self.assertEqual([k for k in ("exportsTo", "appendsTo", "registers") if k in n1],
                                 {"export": ["exportsTo"], "append": ["appendsTo"], "register": ["registers"],
                                  "none": []}[row])
                self.assertEqual("policy" in job["spec"], row == "register")
                for m in w._api.applied:
                    self.assertValid(m)
                if row == "register":
                    policy = w.policy_manifest()
                    self.assertValid(policy)
                    self.assertEqual(policy["metadata"]["name"], job["spec"]["policy"])
                    self.assertEqual(policy["spec"]["adoption"][0]["name"], rg.SKILL)
                if row == "export":
                    pb = [m for m in w._api.applied if m["kind"] == "Project" and m["metadata"]["name"] == ex.PB]
                    self.assertEqual(pb[-1]["spec"]["acceptsExportsFrom"], [rg.DEFAULT])
                self.assertEqual(w.qualify([job])[0]["metadata"].get("project"),
                                 rg.DEFAULT if row == "export" else None)
        w = self.w
        w.job_name, w.node_name = "jt", "n1"
        w.node = {"kind": "derivation", "tools": [], "model": "tm"}
        job = w.job_manifest()
        self.assertValid(job)
        self.assertNotIn("touches", node_of(job, "n1"))
        with self.assertRaises(AssertionError):
            rg.act_node(w, "n2", "tm", {})

    def test_the_act_tools_a_request_defines(self):
        w = self.w

        def request(n, *names):
            return {"n": n, "body": {"tools": [{"type": "function", "function": {"name": f"{t}@1", "description": t}}
                                               for t in names]}}
        w.invocations = lambda target: [request(1, "probe-reads", rg.REGISTER_TOOL), request(2, rg.REGISTER_TOOL)]
        self.assertEqual(rg.act_tools_defined(w, "tm"), [(1, [rg.REGISTER_TOOL]), (2, [rg.REGISTER_TOOL])])
        rg.assert_act_tools(w, "tm", [rg.REGISTER_TOOL])
        for want in ([], [ex.EXPORT_TOOL]):
            with self.assertRaises(AssertionError):
                rg.assert_act_tools(w, "tm", want)
        w.invocations = lambda target: [request(1, "drome_read", "probe-reads")]
        rg.assert_act_tools(w, "tm", [])
        w.invocations = lambda target: [request(1), request(2, rg.ds.APPEND_TOOL, rg.REGISTER_TOOL)]
        with self.assertRaises(AssertionError) as e:
            rg.assert_act_tools(w, "tm", [])
        self.assertIn("request 2", str(e.exception))
        w.invocations = lambda target: []
        with self.assertRaises(AssertionError):
            rg.assert_act_tools(w, "tm", [])


if __name__ == "__main__":
    unittest.main()
