# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/agora.py and the steps of areas 9.1 to 9.3 (test/steps/agora.py): the
Conversations, the jobs of every scenario and their policies against SCHEMA.yaml, the test models'
routes, and the readings of what they received — pushes and their signed lines, where a marker
comes from, a post's answer, the parts that leave a request, each request's model call, and each
wait, its result and how long it took. No drome is needed."""
import base64
import json
import shutil
import tempfile
import unittest
from unittest import mock

from support import agora as ag
from support import roles as rl
from support.test_manifests import CLASSES, Endpoint, validator
from support.world import World

IMAGE = "drome-test/program:selftest"
DS_PRIVATE = ag.dataset_named(ag.private_trusted(ag.PRINCIPAL))
DS_PUBLIC = ag.dataset_named(ag.LABELS["public, trusted"])


class Model:
    """tm as the support drives it: what it is told, and what it received."""

    def __init__(self, entries=()):
        self.endpoint = "http://127.0.0.1:9900/v1"
        self.controls = []
        self.entries = list(entries)

    def control(self, name, body=None):
        self.controls.append((name, body))
        return {}

    def received(self):
        return json.loads(json.dumps(self.entries))


class Api:
    """The client, as far as the readings use it: each job's log, by id, the artifacts by digest,
    and each job's nodes."""

    def __init__(self, logs, artifacts=None, jobs=None):
        self.logs = logs
        self.artifacts = artifacts or {}
        self.jobs = jobs or {}

    def view(self, job=None, show="all", after=0):
        assert show in ("log", "state"), show
        if show == "log":
            return {"records": self.logs[job]}
        return self.jobs.get(job, {})

    def artifact(self, digest):
        return self.artifacts[digest]


def record(seq, kind, **body):
    return {"seq": seq, "kind": kind, "body": body}


def request(n, user, messages=(), tool_calls=(), summary=False, raw=None, **times):
    body = {"user": user, "messages": list(messages)}
    data = raw if raw is not None else json.dumps(body).encode()
    return dict({"n": n, "body": body, "raw": base64.b64encode(data).decode(), "summary": summary,
                 "tool_calls": list(tool_calls)}, **times)


def push(*blocks):
    """A push as area 9.2 sends it: each block (conversation, earlier, [(tag, text), ...]) its
    lines, the blocks separated by a blank line."""
    parts = []
    for conversation, earlier, messages in blocks:
        lines = [f"drome: agora {conversation}"]
        if earlier:
            lines.append(f"drome: earlier messages left out: {earlier[0]}; drome_read {earlier[1]} gives them")
        lines += [f"[{tag}] {text}" for tag, text in messages]
        parts.append("\n".join(lines))
    return {"role": "user", "content": "\n\n".join(parts)}


def old_push(*messages):
    """Area 9.1's push, which area 9.2 replaces."""
    return {"role": "user", "content": ag.OLD_PREFIX + json.dumps({"messages": list(messages)})}


def message(text, job="job-1", node="n1", attempt="a-n1-1", seq=1):
    return {"conversation": "c1", "seq": seq, "from": {"job": job, "node": node, "attempt": attempt},
            "at": "2026-10-13T10:00:00Z", "text": text}


class AgoraHolds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agora-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.w = self.world()

    def world(self):
        w = World(tempfile.mkdtemp(dir=self.tmp))
        w.classes = dict(CLASSES)
        w.classes[ag.PRIVATE_TOOL] = "reads"
        w.doubles = {t: Endpoint(f"mcp://127.0.0.1:{9800 + i}/mcp")
                     for i, t in enumerate(w.classes) if w.classes[t] != "sandbox"}
        w.doubles[ag.MODEL] = Model()
        w.doubles["m1"] = Model()
        w.models = [ag.MODEL, "m1"]
        w.program_image = lambda marker=None: IMAGE
        return w

    def errors(self, manifest):
        return sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))

    def assertValid(self, manifest):
        errors = self.errors(manifest)
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def use(self, target, name, stand_in):
        original = getattr(target, name)
        setattr(target, name, stand_in)
        self.addCleanup(setattr, target, name, original)

    # --- the Conversations

    def test_every_conversation_validates(self):
        shapes = {"c1": ("default", ag.LABELS["internal, no use restriction, trusted"]),
                  "c2": ("default", ag.LABELS["internal, research-only, untrusted"]),
                  "c-p": ("default", ag.private_to(ag.PRINCIPAL)),
                  "c9": ("other", ag.LABELS["internal, no use restriction, trusted"])}
        for name, (project, labels) in shapes.items():
            with self.subTest(name):
                m = ag.manifest(name, 1, project, labels, ag.describe(name, 1))
                self.assertValid(m)
                self.assertEqual((m["kind"], m["metadata"]["project"]), ("Conversation", project))
        # BS-345: a version with a new description alone, and one with other labels.
        same = ag.manifest("c1", 2, "default", shapes["c1"][1], "described anew")
        private = ag.manifest("c1", 2, "default", ag.private_to(ag.PRINCIPAL), ag.describe("c1", 2))
        self.assertValid(same)
        self.assertValid(private)
        self.assertEqual(private["spec"]["labels"], {"confidentiality": {"level": "private",
                                                                         "principal": ag.PRINCIPAL}})

    def test_versions_are_counted_from_what_drome_registered(self):
        w = self.w
        answers = iter([{"kind": "Conversation", "name": "c1", "version": 1, "outcome": "registered"},
                        {"kind": "Conversation", "name": "c1", "outcome": "refused", "reasons": ["x"]},
                        {"kind": "Conversation", "name": "c1", "version": 2, "outcome": "registered"}])
        sent = []

        def apply_as(world, user, manifests):
            sent.append((user, manifests[0]["metadata"]["version"], manifests[0]["metadata"]["project"]))
            return [next(answers)]
        self.use(ag.pj, "apply_as", apply_as)
        labels = ag.LABELS["internal, no use restriction, trusted"]
        ag.submit_conversation(w, "c1", "default", labels)
        ag.submit_conversation(w, "c1", "default", ag.private_to(ag.PRINCIPAL))
        ag.submit_conversation(w, "c1", "default", labels, "described anew")
        self.assertEqual(sent, [(ag.OWNER, 1, "default"), (ag.OWNER, 2, "default"),
                                (ag.OWNER, 2, "default")])
        self.assertEqual(ag.of_conversation(w, "c1")["versions"], [1, 2])
        self.assertEqual(ag.of_conversation(w, "c1")["labels"], labels)
        self.assertEqual(w.project, "default", "every manifest names its project")

    # --- the jobs

    def jobs_of(self, build):
        """The Jobs, Policies and Datasets `build` makes in a world of its own."""
        w = self.world()
        build(w)
        out = []
        for name, j in ag.state(w)["jobs"].items():
            if j["policy"] is not None:
                out.append(w.qualify([ag.policy_manifest(w, name)])[0])
            out.append(w.qualify([ag.job_manifest(w, name)])[0])
        return w, out

    def test_every_job_of_the_area_validates(self):
        c1 = "c1"
        hold = [ag.call(ag.READS, {"q": 1})]

        def bs333(w):
            ag.node(w, "n1", "j1", ["no-such"])

        def program(w):
            ag.node(w, "n1", "j1", [c1], program={"image": IMAGE, "script": "exit 0"})

        def width(w):
            ag.node(w, "n1", "j1", [c1], width=3)

        def role(name):
            def build(w):
                extra = {"check": {"graphRole": "check"},
                         "declassify": {"graphRole": "declassify",
                                        "declassifyTo": {"confidentiality": {"level": "internal"}}},
                         "fuse": {"graphRole": "fuse", "fuse": {"of": "w1", "mode": "select",
                                                                "judge": ag.MODEL}}}[name]
                ag.node(w, "n1", "j1", [c1], **extra)
                ag.node(w, "w1", "j1", **({"width": 3} if name == "fuse" else {}))
                if name != "fuse":
                    ag.of_node(w, "n1")["reads"] = ["w1"]
            return build

        def bs335(w):
            ag.node(w, "n1", "j1", [c1], resolver={"instructions": "You are the resolver of n1."},
                    steps=[ag.fail_question()])
            ag.node(w, "n2", "j1")

        def bs336(w):
            ag.node(w, "n1", "j1", [c1], [ag.gated("post-n1", ag.post(c1, "M1"))])
            ag.node(w, "n2", "j1", [c1], hold)
            ag.node(w, "n3", "j2", [c1], hold)
            ag.node(w, "n4", "j2", (), hold)

        def bs337(w):
            ag.spill_policy(w, "j0")
            ag.node(w, "n0", "j0", [c1], [ag.post(c1, "B1"), ag.post(c1, "B2"), ag.post(c1, "B3")])
            ag.spill_policy(w, "j3", {"limitBytes": 65536, "headBytes": 4096, "tailBytes": 4096})
            ag.node(w, "n5", "j3", [c1], [ag.call(ag.READ, {"reference": "a" * 64})])

        def bs338(w):
            ag.node(w, "n2", "j1", [c1], context={"budget": 8000})
            self.use(ag, "ensure_reads", lambda world: None)
            ag.alternate(w, "n1", "n2", c1)

        def bs339(w):
            ag.node(w, "n1", "j1", [c1])["inputs"].append(DS_PUBLIC)

        def bs340(w):
            ag.spill_policy(w, "j1")
            ag.node(w, "n1", "j1", [c1], [ag.call(ag.PRIVATE_TOOL, {"q": 1}), ag.post(c1, "M")])

        def bs341(w):
            ag.node(w, "n1", "j1", ["c2"], [ag.gated("post-n1", ag.post("c2", "M"))])
            ag.node(w, "n2", "j1", ["c2"], hold)["inputs"].append(DS_PUBLIC)
            ag.node(w, "n3", "j1", ["c2"])["inputs"].append(DS_PUBLIC)

        def bs342(w):
            ag.node(w, "n1", "j1", [c1], [ag.gated("post-n1", ag.post(c1, "P1"))],
                    recovery={"transient": {"retries": 1}})
            ag.node(w, "n2", "j1", [c1], [ag.gated("after-n1", ag.call(ag.READS, {"q": 1}))])

        def bs344(w):
            ag.node(w, "n1", "j1", ["c-p"], [ag.post("c-p", "E1")])["inputs"].append(DS_PRIVATE)

        def bs398(w):
            ag.node(w, "n1", "j1", [c1], [ag.gated("post-n1", ag.post(c1, "M1"))], model="tm")
            ag.node(w, "n3", "j1", [c1], hold, model="m1")

        def bs399(w):
            ag.node(w, "n1", "j1", [c1], [ag.gated("post-n1", ag.post(c1, "M1"))], model="tm")
            ag.node(w, "n2", "j1", [c1], hold, model="tm")
            ag.node(w, "n3", "j1", [c1], [ag.gated("post-n3", ag.post(c1, "M3"))], model="m1")

        def bs401(w):
            ag.node(w, "n1", "j1", [c1], [ag.post(c1, "M1")])
            ag.node(w, "n3", "j1", [c1])
            ag.node(w, "n2", "j1")
            ag.waiting(w, "n3", 30)

        def bs402(limit):
            def build(w):
                ag.wait_limit(w, "j1", limit)
                ag.node(w, "n3", "j1", [c1])
                ag.waiting(w, "n3", 600)
            return build

        def bs403(w):
            ag.job_policy(w, "j1")["loopThreshold"] = 3
            ag.node(w, "n3", "j1", [c1])
            ag.waiting(w, "n3", 2, times=5)

        builds = {"BS-333": bs333, "BS-334 program": program, "BS-334 width": width,
                  "BS-334 check": role("check"), "BS-334 fuse": role("fuse"),
                  "BS-334 declassify": role("declassify"), "BS-335": bs335, "BS-336": bs336,
                  "BS-337": bs337, "BS-338": bs338, "BS-339": bs339, "BS-340": bs340, "BS-341": bs341,
                  "BS-342": bs342, "BS-344": bs344, "BS-398": bs398, "BS-399": bs399, "BS-401": bs401,
                  "BS-402 limit": bs402(5), "BS-402 none": bs402(None), "BS-403": bs403}
        made = {}
        for what, build in builds.items():
            with self.subTest(what):
                w, manifests = self.jobs_of(build)
                made[what] = manifests
                for m in manifests:
                    self.assertValid(m)
                    self.assertEqual(m["metadata"].get("project"), "default")
                    if m["kind"] != "Job":
                        continue
                    first = m["spec"]["nodes"][0]
                    self.assertEqual(m["spec"]["result"], first["name"])
                    for n in m["spec"]["nodes"]:
                        joins = ag.of_node(w, n["name"])["conversations"]
                        self.assertEqual(n.get("agora"), joins or None, n["name"])
                        if n.get("executes") == "agent":
                            self.assertIn(ag.tag(w, n["name"]), n["instructions"])
        jobs = {what: {m["metadata"]["name"]: m for m in ms if m["kind"] == "Job"} for what, ms in made.items()}
        nodes = lambda what, job: {n["name"]: n for n in jobs[what][job]["spec"]["nodes"]}  # noqa: E731
        self.assertEqual(nodes("BS-334 program", "j1")["n1"]["executes"], "program")
        self.assertEqual(nodes("BS-334 width", "j1")["n1"]["width"], 3)
        self.assertEqual(nodes("BS-334 check", "j1")["n1"]["inputs"], [{"from": "w1"}])
        self.assertEqual(nodes("BS-334 fuse", "j1")["w1"]["width"], 3)
        self.assertEqual(nodes("BS-335", "j1")["n1"]["resolver"]["instructions"], "You are the resolver of n1.")
        self.assertNotIn("agora", nodes("BS-335", "j1")["n2"])
        self.assertEqual(sorted(jobs["BS-336"]), ["j1", "j2"])
        self.assertEqual(nodes("BS-336", "j1")["n2"]["tools"], [ag.READS])
        self.assertEqual(jobs["BS-337"]["j3"]["spec"]["policy"], "policy-j3")
        self.assertEqual(nodes("BS-338", "j1")["n2"]["context"], {"budget": 8000})
        self.assertEqual(nodes("BS-339", "j1")["n1"]["inputs"], [{"dataset": DS_PUBLIC}])
        self.assertEqual(nodes("BS-340", "j1")["n1"]["tools"], [ag.PRIVATE_TOOL])
        self.assertEqual(nodes("BS-342", "j1")["n1"]["recovery"], {"transient": {"retries": 1}})
        self.assertEqual(nodes("BS-344", "j1")["n1"]["inputs"], [{"dataset": DS_PRIVATE}])
        policy = [m for m in made["BS-340"] if m["kind"] == "Policy"][0]
        self.assertEqual(policy["spec"]["context"]["spill"], ag.SPILL)
        # Area 9.2: the nodes' models, the wait limit or none, the loop threshold.
        self.assertEqual({n: x["model"] for n, x in nodes("BS-398", "j1").items()}, {"n1": "tm", "n3": "m1"})
        self.assertEqual({n: x["model"] for n, x in nodes("BS-399", "j1").items()},
                         {"n1": "tm", "n2": "tm", "n3": "m1"})
        self.assertEqual(nodes("BS-401", "j1")["n3"]["tools"], [], "drome_wait is drome's own")
        self.assertNotIn("agora", nodes("BS-401", "j1")["n2"])
        policies = {what: [m["spec"] for m in made[what] if m["kind"] == "Policy"]
                    for what in ("BS-402 limit", "BS-402 none", "BS-403")}
        self.assertEqual(policies["BS-402 limit"], [{"agora": {"waitSeconds": 5}}])
        self.assertEqual(policies["BS-402 none"], [{}], "a policy of its own, declaring no wait limit")
        self.assertEqual(policies["BS-403"], [{"loopThreshold": 3}])
        self.assertEqual(jobs["BS-402 none"]["j1"]["spec"]["policy"], "policy-j1")

    def test_the_jobs_of_area_1_7_validate(self):
        """BS-390's members, n1 on tm with instructions, a skill and a task, each with its marker,
        keeping the tag its model routes it by, and n3 on m1, beside n2 joining nothing; BS-391's
        member alone in its job beside n2."""
        from steps import agora as steps
        from steps import context as context_steps

        class Context:
            pass

        def bs390(w):
            c = Context()
            c.world = w
            applied = []
            w.apply = applied.extend
            steps.job_holds_two_on_models_and_not(c, "j1", "n1", "tm", "n3", "m1", "c1", "n2")
            context_steps.fixed_parts_with_markers(c, "n1", "M-I", "sk", "M-S", "M-T")
            for m in applied:
                self.assertValid(m)
            self.assertEqual([m["kind"] for m in applied], ["Skill"])
            self.assertIn(w.marker("M-S"), applied[0]["spec"]["text"])

        def bs391(w):
            c = Context()
            c.world = w
            steps.job_holds_member_and_not(c, "j1", "n1", "c1", "n2")

        w, made = self.jobs_of(bs390)
        nodes = {n["name"]: n for n in made[0]["spec"]["nodes"]}
        self.assertValid(made[0])
        self.assertEqual(list(nodes), ["n1", "n3", "n2"])
        n1 = nodes["n1"]
        self.assertEqual((n1["agora"], n1["skills"], n1["model"]), (["c1"], ["sk"], "tm"))
        self.assertLess(n1["instructions"].index(w.marker("M-I")), n1["instructions"].index(ag.tag(w, "n1")))
        self.assertIn(w.marker("M-T"), n1["task"])
        self.assertEqual((nodes["n3"]["agora"], nodes["n3"]["model"]), (["c1"], "m1"))
        self.assertNotIn("agora", nodes["n2"])

        w, made = self.jobs_of(bs391)
        self.assertValid(made[0])
        nodes = {n["name"]: n for n in made[0]["spec"]["nodes"]}
        self.assertEqual((nodes["n1"]["agora"], nodes["n1"].get("recovery")), (["c1"], None))
        self.assertNotIn("agora", nodes["n2"])

    def test_the_jobs_of_area_9_3_validate(self):
        """BS-409 to BS-413's jobs, built by their steps: members held before their second
        request, a member on the test model "owner", members on tm and m1 and a job of n5 alone, a
        member that waits, and one reading only public, trusted inputs."""
        from steps import agora as steps

        class Context:
            pass

        def ctx_of(w):
            c = Context()
            c.world = w
            return c

        def bs409(w):
            c = ctx_of(w)
            steps.job_holds_two(c, "j1", "n1", "n2", "c1")
            steps.job_holds_member_and_not(c, "j2", "n3", "c1", "n4")
            steps.four_held(c, "n1", "n2", "n3", "n4")

        def bs410(w):
            c = ctx_of(w)
            steps.job_holds_two_on_models(c, "j1", "n1", "owner", "n3", "tm", "c1")
            steps.one_held(c, "n3")

        def bs411(w):
            c = ctx_of(w)
            steps.job_holds_two_on_models(c, "j1", "n1", "tm", "n3", "m1", "c1")
            steps.one_held(c, "n1")
            ag.node(w, "n5", "j2", ["c1"])

        def bs412(w):
            c = ctx_of(w)
            steps.job_holds_one(c, "j1", "n3", "c1")
            steps.calls_wait(c, "n3", ag.WAIT, 30)

        def bs413(w):
            self.use(ag, "dataset", lambda world, name, labels: name)
            steps.joins_reads_public(ctx_of(w), "n2", "c2")
            steps.held_before_second(w, ["n2"])

        made = {}
        for what, build in {"BS-409": bs409, "BS-410": bs410, "BS-411": bs411, "BS-412": bs412,
                            "BS-413": bs413}.items():
            with self.subTest(what):
                w, manifests = self.jobs_of(build)
                made[what] = {m["metadata"]["name"]: m for m in manifests if m["kind"] == "Job"}
                for m in manifests:
                    self.assertValid(m)
                    self.assertEqual(m["metadata"].get("project"), "default")
        nodes = lambda what, job: {n["name"]: n for n in made[what][job]["spec"]["nodes"]}  # noqa: E731
        self.assertEqual(sorted(made["BS-409"]), ["j1", "j2"])
        self.assertEqual({n: x["tools"] for n, x in nodes("BS-409", "j2").items()},
                         {"n3": [ag.READS], "n4": [ag.READS]})
        self.assertNotIn("agora", nodes("BS-409", "j2")["n4"])
        self.assertEqual({n: x["model"] for n, x in nodes("BS-410", "j1").items()}, {"n1": "owner", "n3": "tm"})
        self.assertEqual(list(nodes("BS-411", "j2")), ["n5"])
        self.assertEqual(nodes("BS-411", "j2")["n5"]["agora"], ["c1"])
        self.assertEqual(nodes("BS-412", "j1")["n3"]["agora"], ["c1"])
        self.assertEqual(nodes("BS-413", "j1")["n2"]["inputs"], [{"dataset": DS_PUBLIC}])
        self.assertEqual(nodes("BS-413", "j1")["n2"]["agora"], ["c2"])

    def test_the_project_policy_that_spills_validates(self):
        """BS-414: `default`'s own Policy, spilling as the step says, registered once."""
        w = self.w
        sent = []
        self.use(ag.pj, "registered", lambda world, user, m: sent.append((user, m)))
        self.use(ag.pj, "declare_all", lambda world: None)
        ag.project_spill(w, "default", dict(ag.SPILL))
        ag.project_spill(w, "default", dict(ag.SPILL))
        self.assertEqual(len(sent), 1, "registered once")
        user, m = sent[0]
        self.assertEqual(user, ag.OWNER)
        self.assertValid(m)
        self.assertEqual((m["kind"], m["metadata"]["project"]), ("Policy", "default"))
        self.assertEqual(m["spec"]["context"]["spill"], ag.SPILL)
        self.assertEqual(w.project_extra["default"], {"policy": "agora-project-spill"})
        with self.assertRaises(AssertionError):
            ag.project_spill(w, "other")

    def test_the_datasets_and_the_project_policy_validate(self):
        w = self.w
        for labels in (ag.LABELS["public, trusted"], ag.private_trusted(ag.PRINCIPAL),
                       ag.LABELS["internal, untrusted"]):
            name = ag.dataset_named(labels)
            w.datasets[name] = labels
            self.assertValid(w.dataset_manifest(name))
        self.assertEqual(DS_PRIVATE, "ds-private-p-4711-trusted")
        sent = []
        self.use(ag.pj, "registered", lambda world, user, m: sent.append(m))
        self.use(ag.pj, "declare_all", lambda world: None)
        ag.project_readers(w, ag.PRINCIPAL)
        ag.project_readers(w, ag.PRINCIPAL)
        self.assertEqual(len(sent), 1, "registered once")
        self.assertValid(sent[0])
        self.assertEqual(sent[0]["spec"]["readers"], [{"principal": ag.PRINCIPAL, "people": [w.me()]}])
        self.assertEqual(w.project_extra["default"], {"policy": "agora-project"})

    def test_labels_as_the_steps_name_them(self):
        from steps import agora as steps
        self.assertEqual(steps.labels_named("public, trusted"), ag.LABELS["public, trusted"])
        self.assertEqual(steps.labels_named('private to "p-4711"'), ag.private_trusted("p-4711"))
        self.assertEqual(steps.labels_named("internal, untrusted")["integrity"], "untrusted")
        with self.assertRaises(AssertionError):
            steps.labels_named("secret")

    # --- tm's routes

    def test_the_routes_put_resolvers_first_and_count_by_request(self):
        w = self.w
        ag.node(w, "n1", "j1", ["c1"], [ag.fail_question()])
        ag.node(w, "n2", "j1")
        ag.script(w, resolvers=["r1"])
        name, body = w.doubles[ag.MODEL].controls[-1]
        self.assertEqual(name, "script")
        routes = body["routes"]
        self.assertEqual(routes[0]["match"], ag.RESOLVER_TEXT)
        self.assertEqual([r["match"] for r in routes[1:]], [ag.tag(w, "n1"), ag.tag(w, "n2")])
        self.assertTrue(all(r["by"] == "request" for r in routes[1:]))
        self.assertNotEqual(routes[1]["final"], routes[2]["final"], "each output is bytes of its own")
        self.assertEqual(ag.route_index(w, "n2"), 2)
        ag.node(w, "n5", "j3", ["c1"])
        ag.add_route(w, "n5", [ag.call(ag.READ, {"reference": "r"})])
        self.assertEqual(w.doubles[ag.MODEL].controls[-1][0], "route")
        self.assertEqual(ag.route_index(w, "n5"), 3)
        self.assertEqual(w.doubles["m1"].controls, [], "no node runs on m1")

    def test_a_node_on_another_model_is_routed_and_read_there(self):
        """Area 9.2: n3 on m1 is m1's first route; tm keeps the others; a wait released at both."""
        w = self.w
        ag.node(w, "n1", "j1", ["c1"], model="tm")
        ag.node(w, "n2", "j1", ["c1"])
        ag.node(w, "n3", "j1", ["c1"], model="m1")
        self.assertEqual((ag.model_of(w, "n2"), ag.model_of(w, "n3")), ("tm", "m1"))
        self.assertEqual(ag.models_of(w), ["tm", "m1"])
        ag.script(w)
        tm_routes = w.doubles[ag.MODEL].controls[-1][1]["routes"]
        m1_routes = w.doubles["m1"].controls[-1][1]["routes"]
        self.assertEqual([r["match"] for r in tm_routes], [ag.tag(w, "n1"), ag.tag(w, "n2")])
        self.assertEqual([r["match"] for r in m1_routes], [ag.tag(w, "n3")])
        self.assertEqual((ag.route_index(w, "n2"), ag.route_index(w, "n3")), (1, 0))
        ag.release_wait(w, "post-n3")
        for m in ("tm", "m1"):
            self.assertEqual(w.doubles[m].controls[-1], ("release", {"wait": "post-n3"}))
        w.doubles["m1"].entries = [{"n": 1, "body": {"user": "a-n3-1"}}]
        self.assertEqual([(e["n"], e["model"]) for e in ag.received(w)], [(1, "m1")])
        self.assertEqual(ag.received(w, "tm"), [])

    def test_tm_is_registered_before_it_is_scripted(self):
        """BS-335 and BS-342: no step registers tm before the job runs, and script() must."""
        w = self.w
        del w.doubles[ag.MODEL]
        w.models = []
        registered = []

        def register_model(name):
            registered.append(name)
            w.doubles[name] = Model()
            w.models.append(name)
        self.use(w, "register_model", register_model)
        ag.node(w, "n1", "j1", ["c1"], [ag.fail_question()])
        ag.node(w, "n2", "j1")
        ag.script(w, resolvers=["r1"])
        ag.script(w)
        self.assertEqual(registered, [ag.MODEL], "registered once")
        self.assertEqual(w.doubles[ag.MODEL].controls[-1][0], "script")

    # --- what tm received

    def world_with(self, entries, logs, artifacts=None, jobs=None):
        w = self.w
        w.doubles[ag.MODEL] = Model(entries)
        api = mock.patch.object(World, "api", new_callable=mock.PropertyMock,
                                return_value=Api(logs, artifacts, jobs))
        api.start()
        self.addCleanup(api.stop)
        return w

    def jobs_admitted(self, w, *jobs):
        for i, job in enumerate(jobs, 1):
            ag.state(w)["jobs"].setdefault(job, {"nodes": [], "policy": None, "job": None, "answer": None})
            ag.state(w)["jobs"][job]["job"] = f"job-{i}"

    def test_a_push_is_read_in_its_lines(self):
        """Area 9.2's push: each conversation's line, the line saying what was left out, each
        message signed, a text of several lines kept whole; area 9.1's JSON is no push."""
        digest = "d" * 64
        p = push(("c1", (1, digest), [("tm", "first B2-x"), ("tm n1", "two\nlines M1-x")]),
                 ("c2", None, [("m1", "M3-x")]))
        e = request(3, "a-n2-1", [{"role": "system", "content": "drome: agora c9"}, p])
        got = ag.pushes(e)
        self.assertEqual([b["conversation"] for b in got], ["c1", "c2"])
        self.assertEqual(got[0]["earlier"], {"count": 1, "reference": digest, "line":
                                             f"drome: earlier messages left out: 1; drome_read {digest} gives them"})
        self.assertIsNone(got[1]["earlier"])
        self.assertEqual([(m["tag"], m["text"]) for m in ag.pushed(e)],
                         [("tm", "first B2-x"), ("tm n1", "two\nlines M1-x"), ("m1", "M3-x")])
        self.assertEqual(got[0]["lines"][:2], ["drome: agora c1", got[0]["earlier"]["line"]])
        w = self.w
        w.marker_values.update({"M1": "M1-x", "M3": "M3-x", "B2": "B2-x"})
        self.assertEqual(ag.signed_problems(w, e, "M1", "tm n1"), [])
        self.assertEqual(ag.signed_problems(w, e, "M3", "m1"), [])
        self.assertIn("not [tm]", ag.signed_problems(w, e, "M1", "tm")[0])
        old = request(4, "a-n2-1", [old_push(message("holding M1-x"))])
        self.assertEqual(ag.pushes(old), [])
        self.assertIn("area 9.1's form", ag.signed_problems(w, old, "M1", "tm n1")[0])
        self.assertEqual(ag.old_form(e), "")

    def test_a_push_is_named_by_its_pushed_record(self):
        m1 = message("holding M1-x", attempt="a-n1-1")
        entries = [request(1, "a-n1-1"), request(2, "a-n2-1"),
                   request(3, "a-n2-1", [{"role": "system", "content": "i"},
                                         push(("c1", None, [("tm n1", "holding M1-x")]))])]
        digest = "e" * 64
        logs = {"job-1": [record(1, "attempt-started", attempt="a-n1-1", node="n1"),
                          record(2, "attempt-started", attempt="a-n2-1", node="n2"),
                          record(3, "pushed", attempt="a-n2-1", call="m-3", messages=[digest], earlier=None,
                                 tags=["tm n1"])]}
        w = self.world_with(entries, logs, artifacts={digest: json.dumps(m1).encode()})
        ag.node(w, "n1", "j1", ["c1"])
        ag.node(w, "n2", "j1", ["c1"])
        self.jobs_admitted(w, "j1")
        w.marker_values["M1"] = "M1-x"
        got = ag.mine(w, "n2")
        self.assertEqual([e["n"] for e in got], [2, 3])
        self.assertEqual([m["tag"] for m in ag.carrying(w, got[1], "M1")], ["tm n1"])
        self.assertEqual(ag.carrying(w, got[0], "M1"), [])
        records = ag.pushed_records(w, "n2")
        self.assertEqual(len(records), 1)
        self.assertEqual(ag.pushed_records(w, "n1"), [])
        self.assertEqual(ag.pushed_holding(w, records, "M1"), [m1])
        self.assertEqual(ag.from_problems(w, m1, "j1", "n1", 1), [])
        self.assertEqual(ag.from_problems(w, dict(m1, **{"from": {"job": "j1", "node": "n1", "attempt": 1}}),
                                          "j1", "n1", 1), [], "by name and number")
        wrong = ag.from_problems(w, dict(m1, **{"from": {"job": "job-9", "node": "n2", "attempt": "a-x"}}),
                                 "j1", "n1", 1)
        self.assertEqual(len(wrong), 3)
        from steps import agora as steps
        self.assertEqual(steps.from_record_problems(w, "n2", "M1", "j1", "n1", 1, records), [])
        self.assertIn("no pushed record", steps.from_record_problems(w, "n2", "M1", "j1", "n1", 1, [])[0])
        self.assertEqual(steps.next_request(w, "n2")["n"], 3)

    def test_no_ids_are_looked_for_in_the_push_alone(self):
        """BS-398, as the owner decided: the request's own `user`, the member's attempt id, which
        embeds its job's id, is no part of what is checked; the push is."""
        def entries(text):
            return [request(1, "job-1-a2"), request(2, "job-1-a2", [push(("c1", None, [("tm", text)]))])]
        logs = {"job-1": [record(1, "attempt-started", attempt="job-1-a1", node="n1"),
                          record(2, "attempt-started", attempt="job-1-a2", node="n3")]}
        from steps import agora as steps

        class Context:
            pass
        for text, ok in (("holding M1-x", True), ("holding M1-x from job-1-a1", False)):
            with self.subTest(text):
                self.setUp()
                w = self.world_with(entries(text), logs)
                ag.node(w, "n1", "j1", ["c1"])
                ag.node(w, "n3", "j1", ["c1"])
                self.jobs_admitted(w, "j1")
                c = Context()
                c.world = w
                if ok:
                    steps.next_request_holds_no_ids(c, "n3", "j1", "n1")
                else:
                    with self.assertRaisesRegex(AssertionError, "the push in request 2 of n3 holds"):
                        steps.next_request_holds_no_ids(c, "n3", "j1", "n1")

    def test_each_wait_its_result_and_how_long_it_took(self):
        """Area 9.2: a wait is read from the response carrying the call and the request carrying
        its result, timed as the test model saw them."""
        wait = {"id": "call-1-0", "name": "drome_wait@1", "arguments": {"seconds": 30}}
        post = {"id": "call-3-0", "name": "drome_post@1", "arguments": {"conversation": "c1", "text": "M1"}}
        entries = [request(1, "a-n3-1", tool_calls=[wait], arrivedAt=100.0, doneAt=100.5),
                   request(2, "a-n1-1", tool_calls=[post], arrivedAt=101.0, doneAt=102.5),
                   request(3, "a-n3-1", [{"role": "tool", "tool_call_id": "call-1-0",
                                          "content": json.dumps({"posts": 1})},
                                         push(("c1", None, [("tm", "holding M1-x")]))],
                           arrivedAt=103.0, doneAt=103.2)]
        logs = {"job-1": [record(1, "attempt-started", attempt="a-n1-1", node="n1"),
                          record(2, "attempt-started", attempt="a-n3-1", node="n3"),
                          record(3, "attempt-ended", attempt="a-n3-1", outcome="success")]}
        jobs = {"job-1": {"nodes": {"n3": {"attempts": [{"attempt": "a-n3-1", "outcome": "success"}]}}}}
        w = self.world_with(entries, logs, jobs=jobs)
        ag.node(w, "n1", "j1", ["c1"])
        ag.node(w, "n3", "j1", ["c1"])
        ag.waiting(w, "n3", 30)
        self.jobs_admitted(w, "j1")
        got = ag.waits(w, "n3")
        self.assertEqual(len(got), 1)
        self.assertEqual((got[0]["asked"], got[0]["result"], got[0]["after"]["n"]), (30, {"posts": 1}, 3))
        self.assertAlmostEqual(got[0]["took"], 2.5)
        self.assertEqual(ag.post_sent(w, "n1"), 102.5)
        self.use(ag, "route_index", lambda world, name: None)
        self.assertEqual(ag.sent_wait(w, "n3")["n"], 1)
        from steps import agora as steps
        self.assertEqual(steps.next_request(w, "n3")["n"], 3)

        class Context:
            pass
        c = Context()
        c.world = w
        ag.state(w)["post"] = {"poster": "n1"}
        steps.wait_returns_within(c, "n3", {"posts": 1}, 2)
        with self.assertRaisesRegex(AssertionError, "not within 0 s"):
            steps.wait_returns_within(c, "n3", {"posts": 1}, 0)
        steps.wait_returns_after(c, "n3", {"posts": 1}, 3)
        with self.assertRaisesRegex(AssertionError, "not 5 s within a second"):
            steps.wait_returns_after(c, "n3", {"posts": 1}, 5)
        with self.assertRaisesRegex(AssertionError, "not \\{'posts': 0\\}"):
            steps.wait_returns_after(c, "n3", {"posts": 0}, 3)
        steps.each_wait_returns(c, "n3", {"posts": 1})
        ag.waiting(w, "n3", 2, times=5)
        with self.assertRaisesRegex(AssertionError, "not the 5 scripted"):
            steps.each_wait_returns(c, "n3", {"posts": 1})
        steps.attempt_recorded_never(c, "n3", "success", "stalled")
        logs["job-1"].append(record(4, "attempt-ended", attempt="a-n3-1", outcome="stalled"))
        with self.assertRaisesRegex(AssertionError, "recorded 'stalled'"):
            steps.attempt_recorded_never(c, "n3", "success", "stalled")

    def test_a_posts_answer_is_its_tool_message(self):
        call = {"id": "call-1-0", "name": "drome_post@1", "arguments": {"conversation": "c1", "text": "t"}}
        result = {"role": "tool", "tool_call_id": "call-1-0",
                  "content": json.dumps({"error": {"code": "message-too-long", "bytes": 9, "limit": 8}})}
        entries = [request(1, "a-n1-1", tool_calls=[call]), request(2, "a-n1-1", [result])]
        w = self.world_with(entries, {"job-1": [record(1, "attempt-started", attempt="a-n1-1", node="n1")]})
        ag.node(w, "n1", "j1", ["c1"])
        self.jobs_admitted(w, "j1")
        c, after, got = ag.post_answer(w, "n1")
        self.assertEqual((c["id"], after["n"], got["error"]["code"]), ("call-1-0", 2, "message-too-long"))

    def test_each_request_is_paired_with_its_model_call(self):
        entries = [request(1, "a-n2-1"), request(2, "a-n1-1"), request(3, "a-n2-1"),
                   request(4, "a-n2-1", summary=True)]
        model = {"kind": "model", "name": "tm"}
        logs = {"job-1": [record(1, "attempt-started", attempt="a-n1-1", node="n1"),
                          record(2, "attempt-started", attempt="a-n2-1", node="n2"),
                          record(3, "intent", call="m-1", attempt="a-n2-1", target=model, purpose="step"),
                          record(4, "intent", call="m-2", attempt="a-n1-1", target=model, purpose="step"),
                          record(5, "intent", call="t-1", attempt="a-n2-1",
                                 target={"kind": "tool", "name": "probe-reads"}),
                          record(6, "intent", call="m-3", attempt="a-n2-1", target=model, purpose="step"),
                          record(7, "intent", call="m-4", attempt="a-n2-1", target=model, purpose="summary")]}
        w = self.world_with(entries, logs)
        ag.node(w, "n1", "j1", ["c1"])
        ag.node(w, "n2", "j1", ["c1"])
        self.jobs_admitted(w, "j1")
        got = ag.with_calls(w, "n2")
        self.assertEqual([(e["n"], e["calls"]) for e in got], [(1, ["m-1"]), (3, ["m-3"]), (4, ["m-4"])])
        from steps import context as context_steps
        self.assertEqual([e["n"] for e in context_steps.entries(w, "n2")], [1, 3, 4])
        logs["job-1"].pop()
        with self.assertRaisesRegex(AssertionError, "summary requests"):
            ag.with_calls(w, "n2")

    def alternation(self, present_by_request):
        """A member's step requests, the k-th holding the parts `present_by_request[k-1]` names."""
        w = self.w
        ag.node(w, "n2", "j1", ["c1"])
        ag.state(w)["alternation"] = {"poster": "n1", "member": "n2", "entered":
                                      [a for i in range(1, 4) for a in (f"alt-R{i}", f"alt-P{i}")]}
        entries = []
        for k, parts in enumerate(present_by_request, 1):
            raw = " ".join(w.marker(p) for p in parts).encode()
            entries.append(request(k, "a-n2-1", raw=raw))
        self.world_with(entries, {"job-1": [record(1, "attempt-started", attempt="a-n2-1", node="n2")]})
        self.jobs_admitted(w, "j1")
        return ag.alternation_problems(w, "n2")

    def test_the_parts_leave_oldest_first(self):
        good = [[], ["alt-R1", "alt-P1"], ["alt-P1", "alt-R2", "alt-P2"], ["alt-R3", "alt-P3"]]
        self.assertEqual(self.alternation(good), [])
        self.setUp()
        hole = [[], ["alt-R1", "alt-P1"], ["alt-R1", "alt-R2", "alt-P2"], ["alt-R3", "alt-P3"]]
        self.assertIn("not the newest", self.alternation(hole)[0])
        self.setUp()
        nothing_left = [[], ["alt-R1", "alt-P1"], ["alt-R1", "alt-P1", "alt-R2", "alt-P2"]]
        self.assertIn("must both have left", self.alternation(nothing_left)[0])
        self.setUp()
        back = [[], ["alt-R1", "alt-P1"], ["alt-R2", "alt-P2"], ["alt-P2", "alt-R3", "alt-P3"],
                ["alt-R1", "alt-P1", "alt-R2", "alt-P2", "alt-R3", "alt-P3"]]
        self.assertTrue(self.alternation(back), "a part that left and came back is found")

    # --- a refused job, as area 8.1's step reads it

    def test_a_submission_is_kept_where_the_closed_areas_read_it(self):
        w = self.w
        ag.node(w, "n1", "j1", ["no-such"])
        refused = {"kind": "Job", "name": "j1", "outcome": "refused",
                   "reasons": [{"code": "conversation-not-found", "path": "/spec/nodes/0/agora"}]}
        self.use(w, "submit", lambda manifests: [dict(refused)])
        got = ag.submit_one(w, "j1")
        self.assertEqual(got, refused)
        self.assertEqual(rl.state(w)["answer"], {"object": refused})
        self.assertIsNone(rl.rejection_problems(refused, "n1", ["conversation-not-found"]))
        self.assertIsNone(ag.state(w)["jobs"]["j1"]["job"])
        with self.assertRaisesRegex(AssertionError, "was not admitted"):
            ag.job_id(w, "j1")


if __name__ == "__main__":
    unittest.main()
