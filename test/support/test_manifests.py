# SPDX-License-Identifier: Apache-2.0
"""Every manifest a step can build validates against specs/SCHEMA.yaml (tools/claude/
test-session.md). drome checks the same at admission; without this, a manifest the schema
refuses is found only once drome exists, and blocks every scenario at once.

    python -m unittest discover -s test/support -t test -v

The manifests are built by World's own methods, as the steps build them, with stand-ins for the
doubles' endpoints; nothing is started. The shapes are every one the steps can produce: each
tool class, with and without a setting a scenario adds, the test model, and a job whose one
agent node has one tool or two, on the model it names or on the one registered. From area 1.2:
a tool with no class, with each compensation, a target argument or a credential; a sandbox tool
that runs scripts; a Secret; a Policy with approvers, without, or requiring an isolation; a node
declaring its kind, a proposed tool or an approval mode; program nodes, one or two; and the
jobs of the test's own that some scenarios run beside theirs. From area 1.4: output contracts of
each strength, Checks, a check node, and the jobs the schema refuses as drome must. From area
1.5: models with a price and a timeout, policies with the loop threshold, block limit, lease and
recovery, nodes declaring recovery and a cost cap, a program with a checkpoint, and an agent with
one, which the schema refuses as drome must. From area 2.1: jobs of two and three nodes whose
nodes declare inputs, each built by the steps of test/steps/artifacts.py themselves. From area
2.2: inputs with a type, naming an absent node, and in cycles; and an effect node waiting for
approval beside a program node, each built by the steps of test/steps/edges.py. From area 2.4: an
agent proposing an acts tool beside a program effect node declaring carriesOut, and two agents on
one model, each built by the steps of test/steps/effects.py. From area 2.5: every tool declaring
its source, Datasets with and without labels, a policy with placement and use restrictions, and
nodes reading Datasets, with graph roles work, check and declassify, each built by the steps of
test/steps/labels.py. From area 3.1: a fanned-out node with a fixed width or a range, attempt
models, retries, a contract or a cost cap, its fuses, and a policy's maximum width, each built by
the steps of test/steps/width.py. From area 3.3: Checks measured, unmeasured, flagged and fixed,
the halves of a measurement the schema refuses as drome must, and the fuses and contracts that
declare them, each built by the steps of test/steps/checks.py. From area 3.4: a policy's retention
window, fuses declaring a Check beside their judge, synthesise or firstPass, a fanned-out program
whose branches report, ask the test or fail, and a program reading the fuse's output that asks
whether to complain, each built by the steps of test/steps/losers.py. From area 4.2: a policy
naming the base policy's channel, its own or none, reserving risk classes and listing readers;
resolvers differing from their node in each way, the one differing only in its model refused by
the schema as drome must; an acts tool with no risk class, refused likewise; and an effect agent
granted the channel tool, each built by the steps of test/steps/questions.py. From area 4.3:
nodes declaring their questions' deadline and each expiry action, a default among them, or none,
under a policy declaring none or a default, built by the same steps. From area 4.5: a job of
three program producers whose contracts are of each strength, read by a consumer that also reads
a Dataset, built by the steps of test/steps/job_reports.py. From area 4.6: a policy naming no
channel under a drome with none, the job of an agent and a program under it, and the tool named
`inbox`, built by the steps of test/steps/questions.py. From area 5.1: the jobs that differ only
in their names, the broken job the schema refuses for its budget alone, a job naming a tool
without a version, a Job, a Policy, a Tool and a Check, a node granted a tool, and a declarer's
job whose node reads a Dataset and whose attempt submits a manifest, built by the steps of
test/steps/front_door.py. From area 5.2: a policy that relaxes each rule of the base policy, the
owner's and the project's at each mode, the job that holds an attempt, and the job whose image is
the registry's, built by support/policies.py. From area 5.5: the job of three nodes that is
re-applied, in each shape a scenario gives it and in the declarations re-applying sends, built by
support/reapply.py. From area 5.6: the job whose result is delivered, reading a
public Dataset under a contract of a measured check and an unvalidated one, or a Dataset private
to a principal under a policy listing its readers, and the job of two checks that runs out of
budget, built by the steps of test/steps/receipts.py. From area 5.8: the Schedules, with each of
the four jobs a firing may admit, each overlap policy, a missed-firing window and a period cap,
and the one with no time zone, which the schema refuses as drome must, built by
support/schedules.py. From area 6.1: the Projects, with their budget, storage and policy, the
tools, models and policies declared into `shared`, the Secret, Check and Job of a project, each
built by support/projects.py and checked in support/test_projects.py. From area 6.2: the Projects
accepting exports or none, the jobs whose effect node declares an export, beside a declassify
node, the tools and models from outside, a job reading its import, and the job reading a node of
another project, which the schema refuses as drome must, built by support/exports.py and the
steps of test/steps/exports.py and checked in support/test_exports.py. From area 6.3: the Models
tg and srv, with a window no request reaches, and `cache` omitted or each `supports` of BS-280, and
the jobs of `pa` and `pb` on them, built by support/caches.py and checked in support/test_caches.py.
From area 6.4: the Dataset private to p-4711, a policy whose placement lists no model or only
`ml`, and the jobs of BS-230 and BS-281, each built by the steps of test/steps/placement.py.
From area 6.5: the tool whose results are private to p-4711, the Datasets private to p-4711 and to
p-1, the Projects keeping their detail on another host, and the jobs of `pa`, `pb` and `default`
that use the principal's data, aggregate it, release it through a declassify node, or read
nothing, and BS-320's four jobs that write text, with their judged contract and its undecided
Check, built by support/erasure.py and checked in support/test_erasure.py. From area 7.1:
ds-history, internal then public, the Dataset private to p-4711, the job of the effect node that
appends, with and without its input, the derivation and the effect node declaring no Dataset that
try to append, and the reader of two nodes, built by support/datasets.py and checked in
support/test_datasets.py. From area 7.2: sk-br, the policy of j1 with no adoption entry and with
entries of 2 and 20 cases, their Checks, j1 with one and two candidates, the derivation that calls
drome_register, jm registering m-ft, the owner's serving version of m-ft and the version a registration
makes, and the job using m-ft, built by support/registrations.py and checked in
support/test_registrations.py. From area 7.3: the policy of j1 with its most GPUs and its default
resource wait, j1 whose program node declares processors, memory and a GPU, more GPUs than allowed,
a kind of GPU, a run-time limit with a checkpoint, or memory beside a node declaring nothing, and the
jobs j1 and j2 of BS-249 and BS-250, each node declaring a GPU and one its own wait, built by
support/resources.py and checked in support/test_resources.py. From area 8.1: the Roles reviewer at
each version, actor and modelless, the jobs whose nodes name a Role and declare their task alone or
`tools: []`, the growing node and the declarations it creates naming a Role, and the program naming
one, which the schema refuses as drome must, built by support/roles.py and the steps of
test/steps/roles.py and checked in support/test_roles.py. From area 8.2: the Templates price-survey
at each version and cap-in-task, the jobs naming one with each set of parameters, with and without
a policy of their own, the jobs they make once their parameters are in place, and the manual
schedule ps1 naming price-survey, built by support/templates.py and checked in
support/test_templates.py. From area 9.1: the Conversations c1, c2, c-p and c9 and c1's second
versions, the jobs of every scenario whose members join them — beside a node that joins nothing, a
resolver, a work node read, fused or fanned out, a context budget, a retry, a policy that spills,
and Datasets public, internal and untrusted, or private to p-4711 — and `default`'s project policy
listing the owner among the readers of p-4711, built by support/agora.py and the steps of
test/steps/agora.py and checked in support/test_agora.py. From area 1.6: every Model at an endpoint
declaring the `model` it asks for, its own name unless a scenario gives another, as it is built once
drome builds 1.6; the test models asking for the models BS-347 and BS-348 give them, and m1 with an
endpoint and a model, or with none, which the schema refuses as drome must, built by the steps of
test/steps/models.py. From area 8.3: the Policies, the Template and the Role `default`, BS-359's jobs
of a width and its fuse, the jobs that leave fields out, each valid once admission completes it with
its defaults and refused as submitted, BS-362's job without a budget, refused even completed, the
programs checked by each built-in Check, the Project `drome` and a Check of it, and BS-365's jobs,
built by support/defaults.py. From area 8.4: the jobs whose nodes declare no kind, or a program
node its kind, each refused as submitted and valid once admission infers the kinds and completes
it, and the Role `default` of a model alone, built by support/defaults.py. From area 5.9: the jobs
of `pa` granting the outside tool, unpinned or at version 1, or on the outside model, built by
support/exports.py. From area 1.7: BS-390's member with instructions, a skill and a task, and
BS-391's member retried once, built by the steps of test/steps/agora.py and test/steps/context.py
and checked in support/test_agora.py; its test models asking for `openai/gpt-oss-20b` and
`judge/ranker:v2` are of area 1.6's shape, checked below. From area 1.8: nodes declaring
`budget.maxTokens` alone or beside a cost cap, BS-395's two agent nodes on one model, the second on
a route of its own, and BS-397's limits at and beyond the window, built by the steps of
test/steps/limits.py and test/steps/jobs.py. From fixes-5: area 4.2's job whose result is the
chain's last node, under a deadline of its own, the chain's first node an agent on a test model of
its own, built as test/steps/budget.py builds it. From area 9.2: the jobs of BS-398 to BS-403,
members on tm and on m1, a member that waits with drome_wait beside a node that joins nothing, and
their own policies declaring `agora.waitSeconds`, no wait limit, or a loop threshold, and BS-390's
members on tm and m1 (area 1.7), built by support/agora.py and the steps of test/steps/agora.py
and checked in support/test_agora.py. From area 9.3: the jobs of BS-409 to BS-413, members held
before their second request, a member on the test model `owner`, a job whose only member is n5, a
member that waits and one reading only public, trusted inputs, and `default`'s project policy that
spills, built by support/agora.py and the steps of test/steps/agora.py and checked in
support/test_agora.py; BS-416's job is area 4.6's, its policy naming the owner as approver. From
areas 5.11 and 5.12: j2, a program polling the gate, j3, a program polling the gate and one reading
its output, the manual Schedule s3, and the second versions of s1 and s2, built by support/views.py
and support/schedules.py. From area 5.17: the Models `tm` of `pa` at versions 1 and 2, `tm-shared`
of `shared` and `tm-b` of `pb`, the Check `c1` of `pa` and the Secret `k`, built by
support/objects.py. From fixes-14: j2 of a result and a branch whose contract is a Check, that Check,
the nodes declaring memory, a wait and a transient retry under j1's policy with its default resource
wait, and area 7.10's jobs, whose nodes hand over 1 GiB under no output contract or the built-in
`drome/json`, are read by an agent, amended, ranked by a fuse's judge, or relay a Dataset's item as
the job's result under a contract with a judge, built by support/acceptance.py,
support/host_memory.py and support/big_artifacts.py. From areas 10.9 to 10.11: the Conversations
that name an agora by `endpoint` and `credential`, private to a principal or declaring `outside`,
the Secret of drome's token there, and the jobs of every scenario whose members join them, built by
support/agoras.py and the steps of test/steps/agora_client.py and checked in support/test_agoras.py;
a Conversation declaring `outside` with no `endpoint` is built as BS-816 says, and the schema
refuses it as drome must. From area 11.1: every Tool at an endpoint, or one drome starts, lists one
call of its own name holding its class and what else is a call's, as support/server_calls.py gives
it, the flat form refused by the schema; drome's own Tools list none. From areas 12.1 and 12.2: the
Checks that name a call of `judge-tool`, with their cases, a judge Model or a judge program, a
run-time limit, and each shape BS-938 and BS-943 apply, those the schema refuses refused by it; and
the job of a node that executes `append`, reading a node, reading nothing, or declaring a program,
which the schema refuses as drome must, built by support/check_calls.py and
support/append_nodes.py and checked in support/test_check_calls.py.
"""
import itertools
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from support import server_calls
from support.world import World

SCHEMA = Path(__file__).resolve().parents[2] / "specs" / "SCHEMA.yaml"
CLASSES = {"probe-reads": "reads", "probe-sandbox": "sandbox", "probe-acts": "acts"}
# What "\"…\" is registered with \"…\"" can add; the scenarios use the first.
SETTINGS = [{}, {"idempotencyKey": "supported"}, {"idempotencyKey": "unsupported"}]


def call_of(m):
    """What is a call's in the Tool manifest `m`: its one call's fields, named as the Tool (area
    11.1), or the spec itself for one of drome's own Tools."""
    return server_calls.one_call(m["spec"], m["metadata"]["name"])


class Endpoint:
    def __init__(self, endpoint):
        self.endpoint = endpoint


def validator():
    schema = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


class ManifestsValidate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="manifests-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.classes = dict(CLASSES)
        w.doubles = {t: Endpoint(f"mcp://127.0.0.1:{9000 + i}/mcp")
                     for i, t in enumerate(CLASSES) if CLASSES[t] != "sandbox"}
        w.doubles["tm"] = Endpoint("http://127.0.0.1:9100/v1")
        w.models = ["tm"]
        w.job_name, w.node_name = "j1", "n1"
        self.w = w

    def tools_applied(self):
        """The academia Tools the closed areas' training nodes and fixture makers call (FS-806), as
        support/academia_tools.py applies them: the list each one's manifest is added to."""
        from unittest import mock
        from support import ext_tools as xt
        applied = []

        def register(w, name, spec, area, cls="reads"):
            doc = xt.manifest(w, name, spec, cls)
            w.classes[name] = cls
            applied.append(doc)
            return doc
        patcher = mock.patch.object(xt, "register", register)
        patcher.start()
        self.addCleanup(patcher.stop)
        return applied

    def assertValid(self, manifest):
        errors = sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def test_every_tool(self):
        for tool, setting in itertools.product(CLASSES, SETTINGS):
            with self.subTest(tool=tool, setting=setting):
                self.w.settings = {tool: dict(setting)}
                self.assertValid(self.w.tool_manifest(tool))

    def test_the_test_model(self):
        self.assertValid(self.w.model_manifest("tm"))

    def test_models_of_area_6_3(self):
        from support import caches as cc
        w = self.w
        w.doubles[cc.TG] = Endpoint("http://127.0.0.1:9101/v1")
        w.windows[cc.TG] = cc.WINDOW
        self.assertValid(w.model_manifest(cc.TG))
        for supports in cc.SUPPORTS.values():
            with self.subTest(supports=supports):
                w.caches[cc.TG] = {"supports": list(supports)}
                self.assertValid(w.model_manifest(cc.TG))

    def test_every_job(self):
        tool_sets = [[t] for t in CLASSES] + [list(p) for p in itertools.combinations(CLASSES, 2)]
        for tools, kind, model in itertools.product(tool_sets, ["derivation", "effect"],
                                                    [None, "tm"]):
            with self.subTest(tools=tools, kind=kind, model=model):
                self.w.node = {"kind": kind, "tools": tools, "model": model}
                self.assertValid(self.w.job_manifest())

    # --- area 1.2

    def tool(self, name, cls, **settings):
        self.w.classes[name] = cls
        self.w.settings[name] = settings
        self.w.doubles.setdefault(name, Endpoint(f"mcp://127.0.0.1:{9200 + len(self.w.doubles)}/mcp"))
        return self.w.tool_manifest(name)

    def test_every_tool_of_area_1_2(self):
        compensations = [{"tool": "probe-restore", "reason": "restores"},
                         {"reason": "cannot be undone"}]
        shapes = [self.tool("probe-unclassed", None),
                  self.tool("probe-annotated", "acts"),
                  self.tool("probe-plain", "reads"),
                  self.tool("probe-acts", "acts", targetArg="device"),
                  self.tool("probe-acts", "acts", targetArg=None),
                  self.tool("probe-reads", "reads", credential="s1")]
        shapes += [self.tool("probe-acts-3", "acts", compensation=c) for c in compensations]
        self.w.sandboxes["probe-run"] = {"image": "sandbox:1", "command": ["/bin/unit", "run-script"]}
        shapes.append(self.tool("probe-run", "sandbox"))
        for m in shapes:
            with self.subTest(tool=m["metadata"]["name"], spec=m["spec"]):
                self.assertValid(m)
        self.assertNotIn("targetArg", call_of(shapes[4]))

    def test_a_server_tool_is_built_listing_its_one_call(self):
        """Area 11.1 (FS-870, FS-871): the schema refuses a server Tool that lists no calls, the
        form every Tool of the earlier areas was built in, and takes it as World.tool_manifest
        builds it now, one call of the Tool's own name holding what is a call's."""
        built = self.tool("probe-acts", "acts", idempotencyKey="supported", targetArg="device")
        self.assertValid(built)
        spec = built["spec"]
        self.assertEqual(list(spec["calls"]), ["probe-acts"])
        self.assertEqual({k: spec["calls"]["probe-acts"].get(k) for k in ("class", "idempotencyKey", "targetArg")},
                         {"class": "acts", "idempotencyKey": "supported", "targetArg": "device"})
        self.assertFalse(set(spec) & set(server_calls.CALL_FIELDS))
        flat = json.loads(json.dumps(built))
        flat["spec"].update(flat["spec"].pop("calls")["probe-acts"])
        self.assertTrue(list(self.v.iter_errors(flat)), "the schema takes a server Tool with no calls")
        self.w.sandboxes["probe-run"] = {"image": "sandbox:1", "command": ["/bin/unit", "run-script"]}
        own = self.tool("probe-run", "sandbox")
        self.assertNotIn("calls", own["spec"])
        self.assertValid(own)

    def test_no_compensation_is_refused_by_the_schema_too(self):
        """BS-22's third registration: what FS-41 has drome refuse, SCHEMA.yaml refuses as well."""
        m = self.tool("probe-acts-3", "acts", compensation=None)
        self.assertNotIn("compensation", call_of(m))
        self.assertTrue(list(self.v.iter_errors(m)))

    def test_secret_and_policies(self):
        self.assertValid({"apiVersion": "drome/v0", "kind": "Secret",
                          "metadata": {"name": "s1", "version": 1}, "spec": {"value": "x" * 64}})
        for policy in ({"approvers": ["tester"]}, {}, {"isolation": "full"},
                       {"isolation": "partial"}):
            with self.subTest(policy=policy):
                self.w.policy = policy
                self.assertValid(self.w.policy_manifest())

    def test_no_answerer_is_an_empty_list_of_approvers(self):
        """BS-19's last row: after the approval mode names the tests' user, ta answering nothing
        declares `approvers: []`, which the schema takes; absent, the owner answers from 8.3."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import approvals as ap
        self.w.policy = None
        self.w.approvals_by_me()
        self.assertEqual(self.w.policy["approvers"], [self.w.me()])
        ap.answers(self.w, "none")
        self.assertEqual(self.w.policy, {"approvers": []})
        self.assertValid(self.w.policy_manifest())
        self.w.approvals_by_me()
        self.assertEqual(self.w.policy, {"approvers": []})

    def test_every_job_of_area_1_2(self):
        pre = {"mode": "preApproved", "tools": ["probe-acts"], "targets": ["rig-01"], "count": 2}
        nodes = [{"touches": "derivation", "tools": ["probe-acts"], "model": "tm"},
                 {"touches": "effect", "tools": ["probe-reads"], "model": "tm"},
                 {"tools": ["probe-reads"], "proposes": ["probe-acts"], "model": None},
                 {"kind": "effect", "tools": ["probe-acts"], "approval": {"mode": "each"}},
                 {"kind": "effect", "tools": ["probe-acts", "probe-acts-2"], "approval": pre},
                 {"tools": ["probe-run", "probe-reads"]}]
        for node in nodes:
            for policy in (None, {"approvers": ["tester"]}):
                with self.subTest(node=node, policy=policy):
                    self.w.node, self.w.policy = dict(node), policy
                    self.assertValid(self.w.job_manifest())
        self.w.policy = None
        self.w.node = {}
        self.w.program("n1", "true", "docker.io/drome-test/program:1")
        self.assertValid(self.w.job_manifest())
        self.w.program("n2", "sleep 1", "docker.io/drome-test/program:2")
        job = self.w.job_manifest()
        self.assertValid(job)
        self.assertEqual([n["executes"] for n in job["spec"]["nodes"]], ["program", "program"])
        self.assertEqual(job["spec"]["nodes"][0]["tools"], ["probe-reads"])

    def test_jobs_of_the_tests_own(self):
        """BS-29's writer, an agent on a model of its own, and BS-33's live program."""
        writer = self.w.job_doc("bs-writer", [("w1", {"tools": ["probe-run"], "model": "tm-helper"})],
                                model="tm-helper")
        live = self.w.job_doc("bs-live", [("live", {"program": {"image": "i", "script": "sleep 120"},
                                                     "tools": ["probe-reads"]})])
        for m in (writer, live):
            self.assertValid(m)

    def test_area_1_1_jobs_are_unchanged(self):
        """A job of area 1.1 carries nothing area 1.2 added: no policy, touches or approval."""
        self.w.node = {"kind": "effect", "tools": ["probe-acts"], "model": None}
        spec = self.w.job_manifest()["spec"]
        self.assertEqual(list(spec), ["nodes", "result", "accepts", "budget"])
        self.assertEqual(list(spec["nodes"][0]), ["name", "executes", "model", "instructions",
                                                  "task", "tools", "output"])

    # --- area 1.3

    def test_skills_and_models_of_area_1_3(self):
        self.w.skills = {"sk": "Skill M-S-1234.", "sk-big": "x" * 18000}
        for sk in self.w.skills:
            with self.subTest(skill=sk):
                self.assertValid(self.w.skill_manifest(sk))
        self.w.windows["tm"] = 32768
        first, second = self.w.model_manifest("tm"), self.w.model_manifest("tm")
        for m in (first, second):
            self.assertValid(m)
        self.assertEqual((first["metadata"]["version"], second["metadata"]["version"]), (1, 2))

    def test_policies_of_area_1_3(self):
        spill = {"limitBytes": 65536, "headBytes": 4096, "tailBytes": 4096}
        for policy in ({"context": {"defaultBudget": 8000}}, {},
                       {"context": {"spill": spill}}, {"context": {"warnFraction": 0.7}},
                       {"description": "A policy. M-P-1234.", "approvers": ["tester"]}):
            with self.subTest(policy=policy):
                self.w.policy = policy
                self.assertValid(self.w.policy_manifest())

    def test_every_job_of_area_1_3(self):
        fixed = {"instructions": "Instructions M-I-1.", "task": "Task M-T-1.", "skills": ["sk"]}
        nodes = [dict(fixed, kind="derivation", tools=["probe-reads"], model="tm"),
                 dict(fixed, tools=["probe-reads"], model="tm", context={"budget": 8000}),
                 dict(fixed, tools=["probe-reads"], model="tm", context={"budget": "auto"}),
                 dict(fixed, tools=["probe-reads"], model="tm", proposes=["probe-acts"]),
                 dict(fixed, kind=None, tools=["probe-reads", "probe-acts"], model="tm",
                      approval={"mode": "each"})]
        for node in nodes:
            for policy in (None, {"context": {"defaultBudget": 8000}}):
                with self.subTest(node=node, policy=policy):
                    self.w.node, self.w.policy = dict(node), policy
                    job = self.w.job_manifest()
                    self.assertValid(job)
                    entry = job["spec"]["nodes"][0]
                    self.assertEqual((entry["instructions"], entry["task"], entry["skills"]),
                                     ("Instructions M-I-1.", "Task M-T-1.", ["sk"]))
        other = lambda skill: dict(  # noqa: E731 - BS-254's nodes, as the steps build them
            {"kind": "derivation", "model": "tm", "tools": [], "context": {"budget": 8000},
             "instructions": "i" * 4500, "task": "t" * 4500}, **({"skills": [skill]} if skill else {}))
        for job in (self.w.job_doc("j2", [("n2", other("sk-big")), ("n3", other(None))]),
                    self.w.job_doc("j2-n3", [("n3", other(None))])):
            with self.subTest(job=job["metadata"]["name"]):
                self.assertValid(job)

    # --- area 1.4

    def program_n1(self, output):
        self.w.node = {}
        spec = self.w.program("n1", "true", "docker.io/drome-test/program:1")
        spec["output"] = output
        return spec

    def test_checks_of_area_1_4(self):
        for name in ("inv-nonempty", "chk-runs"):
            with self.subTest(check=name):
                self.w.checks[name] = "exit 0"
                self.assertValid(self.w.check_manifest(name, "docker.io/drome-test/program:1"))

    def test_every_job_of_area_1_4(self):
        """The Background's n1; BS-54's contract with a Check of each kind; BS-55's check node;
        BS-255's three jobs that hold what they declare; and BS-314's j2."""
        schema = {"type": "object", "required": ["answer"]}
        outputs = [{"schema": schema, "strength": "schema"},
                   {"schema": schema, "invariants": ["inv-nonempty"], "checks": ["chk-runs"],
                    "strength": "executable"},
                   {"schema": schema, "strength": "schema"},
                   {"invariants": ["inv-nonempty"], "strength": "invariants"},
                   {"checks": ["chk-runs"], "strength": "executable"}]
        for output in outputs:
            with self.subTest(output=output):
                self.program_n1(output)
                job = self.w.job_manifest()
                self.assertValid(job)
                self.assertEqual(job["spec"]["nodes"][0]["output"], output)
        self.w.node = {}
        self.w.program("n1", "true", "docker.io/drome-test/program:1")
        self.w.node["graphRole"] = "check"
        self.w.node["output"] = {"schema": {"type": "object", "required": ["verdict"]},
                                 "strength": "schema"}
        job = self.w.job_manifest()
        self.assertValid(job)
        self.assertEqual(job["spec"]["nodes"][0]["graphRole"], "check")
        n2 = {"kind": "derivation", "model": "tm", "tools": [], "context": {"budget": 40000}}
        self.assertValid(self.w.job_doc("j2", [("n2", n2)]))

    def test_bs_386_of_area_1_4(self):
        """BS-386's job, built by its own Givens against an API that answers without drome: the
        Background's n1 emitting what meets its schema, under a contract that also holds the
        measured Check c1; and c1 as registered."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import checks as ck
        import contracts as cts

        test = self

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "registered", "reasons": []} for m in manifests]}

            def seam(self, *args, **kwargs):
                return {}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def declare(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                return self.api.apply(manifests)

        class Context:
            pass

        self.setUp()
        w = self.w
        w.__class__ = Offline
        w._api = Api()
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        w.job_name, w.node_name = "j1", "n1"
        c = Context()
        c.world = w
        schema = {"type": "object", "required": ["answer"]}
        cts.program_node_with_schema(c, "n1", schema)
        ck.registered_measured(c, "c1", 0.02, 4)
        cts.contract_also_holds(c, "n1", "c1")
        w.complete_nodes()
        job = w.job_manifest()
        self.assertValid(job)
        self.assertEqual(job["spec"]["nodes"][0]["output"],
                         {"schema": schema, "checks": ["c1"], "strength": "executable"})
        check = [m for m in w._api.applied if m["kind"] == "Check"][-1]
        self.assertValid(check)
        self.assertEqual((check["metadata"]["name"], check["spec"]["falsePositiveRate"],
                          check["spec"]["validatedCandidates"]), ("c1", 0.02, 4))
        self.assertEqual(w.emitted["n1"], b'{"answer": 42}')

    def test_contracts_the_schema_refuses_too(self):
        """BS-48's node without a contract, and BS-255's three contracts that declare a strength
        they do not hold: what FS-345 has drome refuse, SCHEMA.yaml refuses as well. BS-48's job is
        refused as submitted, and valid as area 8.3 completes it with drome's contract (FS-82)."""
        from support import defaults as df
        schema = {"type": "object", "required": ["answer"]}
        for output in (None, {"invariants": ["inv-nonempty"], "strength": "schema"},
                       {"schema": schema, "strength": "invariants"},
                       {"schema": schema, "strength": "executable"}):
            with self.subTest(output=output):
                self.program_n1(output)
                job = self.w.job_manifest()
                if output is None:
                    self.assertNotIn("output", job["spec"]["nodes"][0])
                    made = df.completed(job, "tester")
                    self.assertEqual(made["spec"]["nodes"][0]["output"], df.OUTPUT)
                    self.assertValid(made)
                self.assertTrue(list(self.v.iter_errors(job)))

    # --- area 1.5

    def test_models_of_area_1_5(self):
        """A price exact through the usage tm reports, and a timeout (failures.py)."""
        for m in ("m1", "m2", "m3"):
            self.w.doubles[m] = Endpoint(f"http://127.0.0.1:{9101 + len(self.w.models)}/v1")
            self.w.models.append(m)
        self.w.prices["tm"] = {"inputPerMTok": 1000.0, "outputPerMTok": 0}
        self.w.timeouts["tm"] = 2
        for m in self.w.models:
            with self.subTest(model=m):
                self.assertValid(self.w.model_manifest(m))
        spec = self.w.model_manifest("tm")["spec"]
        self.assertEqual((spec["price"]["inputPerMTok"], spec["timeoutSeconds"]), (1000.0, 2))

    def test_a_model_served_over_https(self):
        """Issue #128: the test model at an https endpoint, as support/tls.py registers it, version 2
        once it was registered at its plain endpoint first (BS-56, BS-367)."""
        w = self.w
        w.model_manifest("tm")
        w.model_endpoints["tm"] = "https://localhost:9443/v1"
        manifest = w.model_manifest("tm")
        self.assertValid(manifest)
        self.assertEqual((manifest["spec"]["endpoint"], manifest["metadata"]["version"]),
                         ("https://localhost:9443/v1", 2))

    def test_policies_of_area_1_5(self):
        for policy in ({"loopThreshold": 3}, {"blockLimit": 3, "approvers": ["tester"]},
                       {"leaseSeconds": 10}, {"recovery": {"maxTransientRetries": 2}},
                       {"recovery": {"escalationModels": ["m1", "m2"]}},
                       {"recovery": {"maxTransientRetries": 2, "escalationModels": ["m1", "m2"]}}):
            with self.subTest(policy=policy):
                self.w.policy = policy
                self.assertValid(self.w.policy_manifest())

    def test_every_job_of_area_1_5(self):
        contract = {"schema": {"type": "object", "required": ["answer"]}, "strength": "schema"}
        nodes = [{"kind": "derivation", "tools": ["probe-reads"], "model": "tm",
                  "budget": {"costCapUsd": 0.1}},
                 {"kind": "derivation", "tools": ["probe-reads"], "model": "tm", "output": contract},
                 {"kind": "derivation", "tools": ["probe-reads"], "model": "tm",
                  "recovery": {"transient": {"retries": 2, "backoffSeconds": 2}}},
                 {"kind": "derivation", "tools": ["probe-reads"], "model": "tm",
                  "recovery": {"transient": {"retries": 1}, "seeFailure": True}},
                 {"kind": "derivation", "tools": ["probe-reads"], "model": "tm",
                  "budget": {"costCapUsd": 0.3}, "recovery": {"transient": {"retries": 1}}},
                 {"kind": "derivation", "tools": ["probe-reads"], "model": "m1",
                  "recovery": {"capability": {"pool": ["m1", "m2", "m3"], "maxEscalations": 1}}},
                 {"kind": "derivation", "tools": ["probe-reads"], "model": "tm",
                  "recovery": {"transient": {"retries": 2}, "capability": {"pool": ["m1"]}}},
                 {"kind": "effect", "tools": ["probe-acts"], "model": "tm",
                  "approval": {"mode": "each"}},
                 {"kind": "derivation", "tools": [], "model": "tm"}]
        for node in nodes:
            for policy in (None, {"loopThreshold": 3, "leaseSeconds": 10}):
                with self.subTest(node=node, policy=policy):
                    self.w.node, self.w.policy = dict(node), policy
                    entry = self.w.job_manifest()
                    self.assertValid(entry)
                    for key in ("recovery", "budget"):
                        self.assertEqual(entry["spec"]["nodes"][0].get(key), node.get(key))
        self.w.policy, self.w.node = None, {}
        self.w.program("n1", "exit 1", "docker.io/drome-test/program:1")["checkpoint"] = "state.json"
        job = self.w.job_manifest()
        self.assertValid(job)
        self.assertEqual(job["spec"]["nodes"][0]["checkpoint"], "state.json")

    def test_every_job_of_area_2_1(self):
        """Each Background and Given of area 2.1, applied by its own step, then the job. The
        steps build program images, which a stand-in names here, and script probe-reads, which a
        stand-in takes."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import artifacts as a

        class Context:
            pass

        class Scripted(Endpoint):
            def control(self, name, body=None):
                self.scripted = (name, body)

        def fresh():
            self.setUp()
            w = self.w
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles["probe-reads"] = Scripted(w.doubles["probe-reads"].endpoint)
            c = Context()
            c.world = w
            a.job_with_two_nodes(c, "j1", "p1", "n1")
            a.declares_input(c, "n1", "p1")
            return c, w

        def bs76(c):
            a.emits_sized(c, "p1", 1048576, "M-OUT")
            a.also_has_same_bytes(c, "j1", "q1")

        def bs77(c):
            a.emits_then(c, "p1", "first", "second")

        def bs79(c):
            a.history_holds(c, "p1", "M-HIST")
            a.output_holds(c, "p1", "M-OUT")
            a.derivation_node_reading(c, "n1", "tm")

        def bs80(c):
            a.also_has_reader(c, "j1", "q1", "n1")
            a.declares_input(c, "q1", "p1")

        def bs315(evidence):
            def given(c):
                a.output_holds(c, "p1", "M-1")
                a.check_node_reading(c, "n1", "check")
                if evidence:
                    a.verdict_citing_digest(c, "n1", "p1")
                else:
                    a.verdict_citing_text(c, "n1", "ref-1")
            return given

        def bs37(c):
            a.output_holds(c, "p1", "M-1")
            a.also_has_undeclared(c, "j1", "q1", "M-2", "n1")
            a.derivation_node_reading(c, "n1", "tm")
            a.responds_reads(c, "tm", "p1", "q1")

        def bs313(c):
            a.output_holds(c, "p1", "M-1")
            a.derivation_node_reading_marked(c, "n1", "tm", "M-I", "M-T")

        def bs317(c):
            a.derivation_node_reading(c, "n1", "tm")
            c.world.node["recovery"] = {"transient": {"retries": 1, "backoffSeconds": 1}}
            a.output_holds(c, "p1", "M-1")

        cases = {"background": lambda c: None, "BS-76": bs76, "BS-77": bs77, "BS-79": bs79,
                 "BS-80": bs80, "BS-315 digest": bs315(True), "BS-315 text": bs315(False),
                 "BS-37": bs37, "BS-313": bs313, "BS-317": bs317,
                 "BS-81": lambda c: a.check_held(c, "p1")}
        for name, given in cases.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                given(c)
                job = w.job_manifest()
                self.assertValid(job)
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                self.assertEqual(nodes["n1"].get("inputs"), [{"from": "p1"}])
                self.assertNotIn("inputs", nodes["p1"])
                if name == "BS-80":
                    self.assertEqual(nodes["q1"]["inputs"], [{"from": "n1"}, {"from": "p1"}])
                if name == "BS-37":
                    self.assertNotIn("inputs", nodes["q1"])
                if name == "BS-81":
                    script = nodes["p1"]["program"]["command"][2]
                    self.assertLess(script.index("report=gate"), script.index("/v1/output"))
                    self.assertEqual(len(w.after_applied), 1)
                if name.startswith("BS-315"):
                    self.assertEqual(nodes["n1"]["graphRole"], "check")
                    self.assertEqual(nodes["n1"]["tools"], [])
                    self.assertIn("/v1/artifacts/" + a.digest_of(w, "p1"),
                                  nodes["n1"]["program"]["command"][2])

    def test_every_job_of_area_2_2(self):
        """Each Given of area 2.2, applied by its own step over its Background, which registers
        no model and no tool, then the nodes completed as a run completes them, then the job:
        inputs naming an absent node, with a type, and in cycles; program nodes held at their
        first step; an effect node waiting for approval, and its policy."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import artifacts as a
        import contracts as ct
        import edges as e

        class Context:
            pass

        class Scripted(Endpoint):
            def control(self, name, body=None):
                self.scripted = (name, body)

        def fresh():
            self.setUp()
            w = self.w
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.models = []
            del w.doubles["tm"]
            w.doubles["probe-reads"] = Scripted(w.doubles["probe-reads"].endpoint)
            c = Context()
            c.world = w
            a.job_with_two_nodes(c, "j1", "p1", "n1")
            return c, w

        def bs83(c):
            ct.contract_is_schema(c, "p1", {"type": "object"})
            e.input_of_type(c, "n1", "string", "p1")

        def bs85(c):
            a.declares_input(c, "n1", "p1")
            a.check_held(c, "p1")

        def bs86(c):
            e.independent_programs(c, "p1", "n1")
            e.each_held(c)

        def bs87(c):
            c.world.models = ["tm"]  # the test model effect_blocked registers, when none is
            e.effect_blocked(c, "p1")
            e.reads_nothing(c, "n1", "p1")

        cases = {
            "background": (lambda c: None, {}),
            "BS-82": (lambda c: e.input_naming_absent(c, "n1", "absent"),
                      {"n1": [{"from": "absent"}]}),
            "BS-83": (bs83, {"n1": [{"from": "p1", "type": {"type": "string"}}]}),
            "BS-84 two": (lambda c: e.two_node_cycle(c, "j1", "p1", "n1"),
                          {"p1": [{"from": "n1"}], "n1": [{"from": "p1"}]}),
            "BS-84 three": (lambda c: e.three_node_cycle(c, "j1"),
                            {"p1": [{"from": "q1"}], "n1": [{"from": "p1"}],
                             "q1": [{"from": "n1"}]}),
            "BS-85": (bs85, {"n1": [{"from": "p1"}]}),
            "BS-86": (bs86, {}),
            "BS-87": (bs87, {}),
        }
        for name, (given, inputs) in cases.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                given(c)
                w.complete_nodes()
                job = w.job_manifest()
                self.assertValid(job)
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                self.assertEqual({n: x["inputs"] for n, x in nodes.items() if "inputs" in x},
                                 inputs)
                for n, x in nodes.items():
                    if name != "BS-87" or n != "p1":
                        self.assertEqual(x["executes"], "program", n)
                if name[:5] in ("BS-82", "BS-83", "BS-84"):
                    self.assertTrue(w.refusal_names)
                if name in ("BS-86", "BS-87"):
                    for n in (["p1", "n1"] if name == "BS-86" else ["n1"]):
                        script = nodes[n]["program"]["command"][2]
                        self.assertLess(script.index("report=gate"), script.index("/v1/output"))
                    self.assertEqual(len(w.after_applied), 1)
                if name == "BS-87":
                    self.assertEqual(nodes["p1"]["executes"], "agent")
                    self.assertEqual(nodes["p1"]["tools"], ["probe-acts"])
                    self.assertEqual(nodes["p1"]["approval"], {"mode": "each"})
                    self.assertValid(w.policy_manifest())

    def test_every_job_of_area_2_3(self):
        """Each Background and Given of area 2.3 that builds the job, applied by its own step,
        then the job, as it is when admitted: its program producers told what to hand over. The
        acts tool and its compensating tool are set as the step registering them sets them."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import artifacts as a
        import calls
        import staleness as s

        class Context:
            pass

        class Scripted(Endpoint):
            def control(self, name, body=None):
                self.scripted = (name, body)

        def fresh():
            self.setUp()
            w = self.w
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles["probe-reads"] = Scripted(w.doubles["probe-reads"].endpoint)
            c = Context()
            c.world = w
            a.job_with_two_nodes(c, "j1", "p1", "n1")
            a.declares_input(c, "n1", "p1")
            return c, w

        def compensated(w):
            w.classes["probe-restore"] = "acts"
            w.settings["probe-acts"] = {"compensation": {"tool": "probe-restore",
                                                         "reason": "restores what the act changed"}}
            w.settings["probe-restore"] = {"compensation": {"reason": "a test tool"}}
            w.doubles["probe-restore"] = Endpoint("mcp://127.0.0.1:9200/mcp")

        def bs88(c):
            s.chooser(c.world, "p1", "first")

        def bs90(policy):
            return lambda c: s.declares_policy(c, "n1", policy)

        def bs92(c):
            compensated(c.world)
            s.effect_with_policy(c, "n1", "probe-acts", "re-derive")
            calls.node_has_settled_call(c, "n1", "c1", "probe-acts")

        def bs93(c):
            compensated(c.world)
            s.offering(c.world, "n1", "probe-restore", "c1")

        cases = {"background": lambda c: None, "BS-88": bs88,
                 "BS-89": lambda c: a.also_has_reader(c, "j1", "q1", "n1"),
                 "BS-90 continue": bs90("continue"), "BS-90 discard": bs90("discard"),
                 "BS-90 re-derive": bs90("re-derive"),
                 "BS-91": lambda c: s.deterministic(c, "p1"),
                 "BS-92": bs92, "BS-93": bs93,
                 "BS-94": lambda c: s.also_has_two_input_reader(c, "j1", "q1", "p1", "n1", "n1")}
        for name, given in cases.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                given(c)
                s.prepare(w)
                w.complete_nodes()
                job = w.job_manifest()
                self.assertValid(job)
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                self.assertEqual(nodes["n1"].get("inputs"), [{"from": "p1"}])
                self.assertEqual(nodes["p1"]["executes"], "program")
                script = nodes["p1"]["program"]["command"][2]
                self.assertEqual("@p1=" in script, name != "BS-91", script)
                if name != "BS-91":
                    self.assertEqual(w.doubles["probe-reads"].scripted[1]["then"],
                                     f"@p1={w.choices['p1']};")
                self.assertEqual(nodes["n1"]["executes"], "agent")
                if name.startswith("BS-90"):
                    self.assertEqual(nodes["n1"]["staleness"], name.split()[1])
                if name == "BS-92":
                    self.assertEqual(nodes["n1"]["tools"], ["probe-acts"])
                    self.assertEqual(nodes["n1"]["staleness"], "re-derive")
                    self.assertNotIn("approval", nodes["n1"])
                    for tool in ("probe-acts", "probe-restore"):
                        self.assertValid(w.tool_manifest(tool))
                if name == "BS-93":
                    self.assertNotIn("staleness", nodes["n1"])
                    self.assertEqual(w.policy["approvers"], [w.me()])
                    self.assertValid(w.policy_manifest())
                if name == "BS-89":
                    self.assertEqual(nodes["q1"]["inputs"], [{"from": "n1"}])
                if name == "BS-94":
                    self.assertEqual(nodes["q1"]["inputs"], [{"from": "p1"}, {"from": "n1"}])
                    self.assertEqual(nodes["q1"]["executes"], "agent")
                self.assertTrue(w.tm_numbered)

    def test_every_job_of_area_2_4(self):
        """Each scenario's Givens of area 2.4, applied by their own steps, then the job as it is
        when admitted: an agent proposing an acts tool beside a program effect node declaring
        carriesOut, with and without its gate (BS-95, BS-96); and two agents, the producer on a
        route of the model's own, the consumer reading its output (BS-97)."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import artifacts as a
        import effects as e

        class Context:
            pass

        class Held(Endpoint):
            def control(self, name, body=None):
                self.held = (name, body)

        def fresh():
            self.setUp()
            w = self.w
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles["probe-reads"] = Held(w.doubles["probe-reads"].endpoint)
            w.settings["probe-acts"] = {"compensation": {"reason": "changes nothing outside it"}}
            c = Context()
            c.world = w
            a.job_with_two_nodes(c, "j1", "p1", "n1")
            return c, w

        def bs95(c):
            e.derivation_proposing(c, "p1", "tm", "probe-acts")
            e.responds_with_call(c, "tm", "probe-acts", {"q": 1})
            e.carries_out(c, "n1", "p1")

        def bs96(c):
            e.has_proposed(c, "p1", "probe-acts", {"q": 1})
            e.proposal_altered(c, "n1")
            e.carries_out(c, "n1", "p1")

        def bs97(c):
            e.has_published(c, "p1")
            e.derivation_reading_it(c, "n1", "tm")
            e.responds_complaint(c, "tm", "complain", "M-WHY")

        for name, given in {"BS-95": bs95, "BS-96": bs96, "BS-97": bs97}.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                given(c)
                w.complete_nodes()
                job = w.job_manifest()
                self.assertValid(job)
                self.assertValid(w.tool_manifest("probe-acts"))
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                self.assertEqual(nodes["p1"]["executes"], "agent")
                if name == "BS-97":
                    self.assertEqual(nodes["n1"]["executes"], "agent")
                    self.assertEqual(nodes["n1"]["inputs"], [{"from": "p1"}])
                    self.assertIn(w.routes["p1"]["match"], nodes["p1"]["instructions"])
                    self.assertNotIn(w.routes["p1"]["match"], nodes["n1"]["instructions"])
                    continue
                self.assertEqual(nodes["p1"]["proposes"], ["probe-acts"])
                self.assertEqual(nodes["p1"]["tools"], [])
                n1 = nodes["n1"]
                self.assertEqual((n1["executes"], n1["touches"], n1["carriesOut"]),
                                 ("program", "effect", "p1"))
                self.assertEqual(n1["tools"], ["probe-acts", "probe-reads"])
                self.assertNotIn("inputs", n1)
                self.assertNotIn("approval", n1)
                self.assertEqual("report=gate" in n1["program"]["command"][2], name == "BS-96")
        c, w = fresh()
        bs95(c)
        w.node_spec("n1")["touches"] = "derivation"
        self.assertTrue(list(self.v.iter_errors(w.job_manifest())),
                        "the schema takes carriesOut on a node that is not an effect")

    def test_every_manifest_of_area_2_5(self):
        """Each scenario of area 2.5, its Background and Givens applied by their own steps
        against an API that answers without drome, and its When up to the moment the job would
        be admitted: every Dataset, Tool, Model and Policy registered, then the job. A tool
        declares its source; the policy its placement, listing the models and tools served
        locally, and its use restrictions; nodes their Dataset inputs, graph roles and
        declassifyTo."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import artifacts as a
        import jobs as j
        import labels as lb
        import tools as t

        class Context:
            pass

        class Controlled(Endpoint):
            def control(self, name, body=None):
                return {}

        class Admitted(Exception):
            pass

        test = self

        class Api:
            def __init__(self, w):
                self.w, self.n = w, 0

            def build(self):
                return {"areas": ["2.5"]}

            def apply(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                    self.w.registered.append(m)
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "admitted" if m["kind"] == "Job" else "registered",
                                     "job": "job-1", "reasons": []} for m in manifests]}

            def import_artifact(self, dataset, data):
                self.n += 1
                return {"digest": f"{self.n:064x}"}

        class Offline(World):
            @property
            def api(self):
                return self._api

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api, w.registered = Api(w), []
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            for name in ("probe-reads", "probe-acts", "probe-untrusted", "probe-remote"):
                w.doubles[name] = Controlled(f"mcp://127.0.0.1:{9300 + len(w.doubles)}/mcp")
            for name in ("ml", "mr"):
                w.doubles[name] = Controlled(f"http://127.0.0.1:{9400 + len(w.doubles)}/v1")
            w.models = ["ml", "mr"]
            w.classes = {"probe-reads": "reads"}

            def admitted(*args, **kwargs):
                w.complete_nodes()
                w.apply([w.policy_manifest(), w.job_manifest()])
                raise Admitted()
            w.run = admitted
            c = Context()
            c.world = w
            a.job_with_two_nodes(c, "j1", "p1", "n1")
            lb.sources_declared(c, "ds-public", "public, trusted", "ds-private",
                                'private to "p-4711", trusted')
            lb.models_local_and_remote(c, "ml", "mr")
            lb.policy_private_local(c, "j1")
            return c, w

        def bs98(c):
            lb.source_unlabelled(c, "ds-bare")
            lb.source_labelled(c, "ds-evaluation", "internal, evaluation-only, trusted")
            lb.artifact_imported(c, "ds-bare")

        def bs99(c):
            lb.reads_three(c, "n1", "ds-public", "p-4711")
            lb.publishes_output(c, "n1")

        def bs100(c):
            lb.reads_only(c, "n1", "ds-public")
            lb.granted_untrusted(c, "n1", "probe-untrusted")
            lb.calls_before_publishing(c, "n1", "probe-untrusted")
            lb.publishes_output(c, "n1")

        def bs101(c):
            lb.reads_private(c, "n1", "p-4711")
            lb.calls_with_label(c, "n1")

        def bs102(c):
            lb.program_read_two_published(c, "n1", "ds-public", "p-4711", "p-4711")

        def bs103(c):
            lb.reads_private(c, "n1", "p-4711")
            lb.declares_model(c, "n1", "mr")
            j.node_runs(c, "n1")

        def bs104(c):
            lb.reads_private_on_model(c, "n1", "p-4711", "ml")
            lb.granted_remote(c, "n1", "probe-remote")
            lb.reaches_its_call(c, "n1", "probe-remote")

        def bs105(c):
            lb.declares_model_and_private_input(c, "n1", "mr", "p-4711")
            c.world.run()

        def bs106(c):
            lb.source_labelled(c, "ds-evaluation", "internal, evaluation-only, trusted")
            lb.three_roles(c, "p1", "n1", "d1", "ds-evaluation")
            j.node_runs(c, "j1")

        def bs107(c):
            t.given_no_compensation_with_reason(c, "probe-acts", "acts")
            lb.effect_pre_approved(c, "n1", "probe-acts", "ml", "probe-acts", "rig-01", 2)
            lb.reads_untrusted(c, "n1")
            c.world.declare_call("c1", "probe-acts")
            c.world.run()

        def bs258(c):
            lb.declassify_integrity(c, "n1", "p-4711", "trusted")
            lb.ta_allows_declassification(c, "ta")
            c.world.run()

        def bs108(c):
            lb.declassify_level(c, "n1", "p-4711", "internal")
            lb.ta_allows_declassification(c, "ta")
            c.world.run()

        scenarios = {"BS-98": bs98, "BS-99": bs99, "BS-100": bs100, "BS-101": bs101,
                     "BS-102": bs102, "BS-103": bs103, "BS-104": bs104, "BS-105": bs105,
                     "BS-106": bs106, "BS-107": bs107, "BS-258": bs258, "BS-108": bs108}
        for name, given in scenarios.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                try:
                    given(c)
                except Admitted:
                    pass
                kinds = [m["kind"] for m in w.registered]
                self.assertIn("Dataset", kinds)
                for m in w.registered:
                    if m["kind"] == "Tool":
                        self.assertIn("source", m["spec"])
                    if m["kind"] == "Policy":
                        self.assertEqual(m["spec"]["useRestrictions"], ["research-only"])
                        self.assertEqual(m["spec"]["placement"][0]["confidentiality"], "private")
                        self.assertNotIn("mr", m["spec"]["placement"][0]["models"])
                        self.assertNotIn("probe-remote", m["spec"]["placement"][0]["tools"])
                jobs = [m for m in w.registered if m["kind"] == "Job"]
                if name == "BS-98":
                    self.assertEqual(jobs, [])
                    continue
                self.assertEqual(len(jobs), 1)
                nodes = {n["name"]: n for n in jobs[0]["spec"]["nodes"]}
                inputs = {k: n.get("inputs") for k, n in nodes.items()}
                if name in ("BS-101", "BS-103", "BS-104"):
                    self.assertEqual(inputs["n1"], [{"from": "p1"}])
                    self.assertEqual(inputs["p1"], [{"dataset": "ds-private"}])
                    self.assertEqual(nodes["n1"]["executes"], "agent")
                if name == "BS-105":
                    self.assertEqual(inputs["n1"], [{"dataset": "ds-private"}])
                    self.assertEqual(w.refusal_names, ["n1", "mr", "private"])
                if name == "BS-106":
                    self.assertEqual({k: n.get("graphRole") for k, n in nodes.items()},
                                     {"p1": "work", "n1": "check", "d1": "declassify"})
                if name in ("BS-258", "BS-108"):
                    self.assertEqual(nodes["n1"]["graphRole"], "declassify")
                    self.assertIn("declassifyTo", nodes["n1"])
        c, w = fresh()
        lb.declassify_level(c, "n1", "p-4711", "internal")
        del w.node_spec("n1")["declassifyTo"]
        self.assertTrue(list(self.v.iter_errors(w.job_manifest())),
                        "the schema takes a declassify node declaring no declassifyTo")

    def test_every_manifest_of_area_6_4(self):
        """Each scenario of area 6.4, its Givens applied by their own steps against an API that
        answers without drome, and its When up to the moment the job would be admitted: the
        Dataset private to p-4711, the models, the policy whose placement leaves out "mr", then
        the job. BS-230's "n1" reads the Dataset on "ml" with the pool [ml, mr]; BS-281's reads the
        output of "n0", a program reading the Dataset, on "mr" alone."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import failures as f
        import jobs as j
        import placement as pt
        from support.world import REPORTER

        class Context:
            pass

        class Controlled(Endpoint):
            def control(self, name, body=None):
                return {}

        class Admitted(Exception):
            pass

        test = self

        class Api:
            def __init__(self, w):
                self.w, self.n = w, 0

            def build(self):
                return {"areas": ["6.4"]}

            def apply(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                    self.w.registered.append(m)
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "admitted" if m["kind"] == "Job" else "registered",
                                     "job": "job-1", "reasons": []} for m in manifests]}

            def import_artifact(self, dataset, data):
                self.n += 1
                return {"digest": f"{self.n:064x}"}

        class Offline(World):
            @property
            def api(self):
                return self._api

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api, w.registered = Api(w), []
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles = {REPORTER: Controlled("mcp://127.0.0.1:9500/mcp")}
            for name in ("ml", "mr"):
                w.doubles[name] = Controlled(f"http://127.0.0.1:{9500 + len(w.doubles)}/v1")
            w.models, w.classes = [], {REPORTER: "reads"}

            def register_model(name):
                # As World's, its double a stand-in here rather than one it starts.
                if name not in w.models:
                    w.models.append(name)
                w.apply([w.model_manifest(name)])
            w.register_model = register_model

            def admitted(*args, **kwargs):
                w.complete_nodes()
                w.apply([w.policy_manifest(), w.job_manifest()])
                raise Admitted()
            w.run = admitted
            c = Context()
            c.world = w
            return c, w

        def bs230(c):
            pt.private_with_pool(c, "n1", "p-4711", "ml", "mr")
            pt.policy_private_local_models(c)
            f.model_fails_attempt(c, "ml", "n1", "capability")
            pt.drome_chooses(c)

        def bs281(c):
            pt.private_all_remote(c, "n1", "p-4711")
            pt.policy_private_local_models(c)
            j.node_runs(c, "j1")

        for name, given in {"BS-230": bs230, "BS-281": bs281}.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                with self.assertRaises(Admitted):
                    given(c)
                datasets = [m for m in w.registered if m["kind"] == "Dataset"]
                self.assertEqual([m["metadata"]["name"] for m in datasets], ["ds-private"])
                self.assertEqual(datasets[0]["spec"]["labels"]["confidentiality"],
                                 {"level": "private", "principal": "p-4711"})
                policy = [m for m in w.registered if m["kind"] == "Policy"][-1]
                placement = policy["spec"]["placement"]
                self.assertEqual(placement[0]["confidentiality"], "private")
                self.assertNotIn("mr", placement[0]["models"])
                job = [m for m in w.registered if m["kind"] == "Job"][-1]
                self.assertEqual(job["spec"]["policy"], policy["metadata"]["name"])
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                if name == "BS-230":
                    self.assertEqual(placement[0]["models"], ["ml"])
                    self.assertEqual(list(nodes), ["n1"])
                    self.assertEqual(nodes["n1"]["model"], "ml")
                    self.assertEqual(nodes["n1"]["recovery"]["capability"]["pool"], ["ml", "mr"])
                    self.assertEqual(nodes["n1"]["inputs"], [{"dataset": "ds-private"}])
                    self.assertEqual(w.model_scripts["ml"]["steps"][0]["call"]["arguments"]["class"],
                                     "capability")
                else:
                    self.assertEqual(placement[0]["models"], [])
                    self.assertIn(REPORTER, placement[0]["tools"])
                    self.assertEqual(sorted(nodes), ["n0", "n1"])
                    self.assertEqual(nodes["n1"]["model"], "mr")
                    self.assertNotIn("recovery", nodes["n1"])
                    self.assertEqual(nodes["n1"]["inputs"], [{"from": "n0"}])
                    self.assertEqual(nodes["n0"]["executes"], "program")
                    self.assertEqual(nodes["n0"]["inputs"], [{"dataset": "ds-private"}])

    def test_every_job_of_area_3_1(self):
        """Each scenario of area 3.1, its Background and Givens applied by their own steps
        against an API that answers without drome, then the job as it would be submitted: a
        fanned-out node with a width, fixed or a range, attempt models, retries, a contract or a
        cost cap; its fuse, one or two or none, each with a judge; a node reading it; an effect or
        declassify node fanned out; and a policy with a maximum width."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import edges as e
        import jobs as j
        import width as wd

        class Context:
            pass

        class Controlled(Endpoint):
            def control(self, name, body=None):
                return {}

        test = self

        class Api:
            def __init__(self, w):
                self.w = w

            def build(self):
                return {"areas": ["2.5", "3.1"]}

            def apply(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "admitted" if m["kind"] == "Job" else "registered",
                                     "job": "job-1", "reasons": []} for m in manifests]}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def register_model(self, name):
                """As World's, with the double already there."""
                if name not in self.models:
                    self.models.append(name)
                self.apply([self.model_manifest(name)])

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api(w)
            w.doubles = {}
            for name in ("probe-reads", "probe-acts"):
                w.doubles[name] = Controlled(f"mcp://127.0.0.1:{9500 + len(w.doubles)}/mcp")
            for name in ("tm", "tj", "m1", "m2", "m3"):
                w.doubles[name] = Controlled(f"http://127.0.0.1:{9600 + len(w.doubles)}/v1")
            w.models, w.classes = [], {}
            c = Context()
            c.world = w
            wd.job_with_fuse(c, "j1", "w1", "f1")
            j.two_test_models_registered(c, "tm", "tj")
            wd.policy_max_width(c, "j1", 4)
            return c, w

        cases = {
            "background": lambda c: None,
            "BS-110": lambda c: (wd.declares_width(c, "w1", 4), wd.each_held(c, "w1")),
            "BS-111 tm": lambda c: wd.width_and_model(c, "w1", 4, "tm"),
            "BS-111 m1 m2": lambda c: wd.width_and_two_models(c, "w1", 4, "m1", "m2"),
            "BS-259": lambda c: (wd.width_and_retries(c, "w1", 3, 1, "transient"),
                                 wd.branch_attempt_fails(c, 1, 1, "w1", "transient")),
            "BS-260": lambda c: wd.width_and_three_models(c, "w1", 2, "m1", "m2", "m3"),
            "BS-261": lambda c: (wd.declares_width(c, "w1", 3),
                                 wd.attempts_fail_two_ways(c, 2, "w1", "capability", 1, "budget")),
            "BS-262 effect": lambda c: wd.range_on_effect(c, "w1", 3, "probe-acts"),
            "BS-262 policy": lambda c: wd.range_over_policy(c, "w1", 3, 2),
            "BS-262 reader": lambda c: wd.range_read_by_other(c, "w1", 3, "n1"),
            "BS-112": lambda c: (wd.declares_width(c, "w1", 3), wd.history_markers(c, "w1")),
            "BS-113 effect": lambda c: wd.effect_with_width(c, "w1", "effect", "probe-acts", 3),
            "BS-113 declassify": lambda c: wd.declassify_with_width(c, "w1", 3),
            "BS-114": lambda c: wd.declares_width(c, "w1", 5),
            "BS-115": lambda c: (wd.width_and_schema(c, "w1", 3, {"type": "object",
                                                                   "required": ["answer"]}),
                                 wd.attempts_emit(c, 2, "w1", '{"answer": 1}', 1, '{"wrong": 1}')),
            "BS-116": lambda c: (wd.declares_width(c, "w1", 2),
                                 e.also_has_reader(c, "j1", "n1", "w1")),
            "BS-318 none": lambda c: (wd.declares_width(c, "w1", 2), wd.no_fuse(c, "j1", "w1")),
            "BS-318 two": lambda c: (wd.declares_width(c, "w1", 2),
                                     wd.second_fuse(c, "j1", "f2", "w1")),
            "BS-117": lambda c: (wd.declares_width(c, "w1", 3), wd.some_held(c, 1, "w1")),
            "BS-118": lambda c: (wd.declares_width(c, "w1", 3),
                                 wd.every_attempt_fails(c, "w1", "capability")),
        }
        for name, given in cases.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                given(c)
                w.complete_nodes()
                self.assertValid(w.policy_manifest())
                self.assertEqual(w.policy_manifest()["spec"]["maxWidth"],
                                 2 if name == "BS-262 policy" else 4)
                job = w.job_manifest()
                self.assertValid(job)
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                fuses = {n: x["fuse"]["of"] for n, x in nodes.items() if x.get("graphRole") == "fuse"}
                want = {} if name == "BS-318 none" else \
                    {"f1": "w1", "f2": "w1"} if name == "BS-318 two" else {"f1": "w1"}
                self.assertEqual(fuses, want)
                self.assertEqual(job["spec"]["result"], "w1" if name == "BS-318 none" else "f1")
                for f in fuses:
                    self.assertEqual((nodes[f]["model"], nodes[f]["fuse"]["judge"]), ("tj", "tj"))
                    self.assertNotIn("inputs", nodes[f])
                self.assertEqual(nodes["w1"]["executes"], "agent")
                if name.startswith("BS-262"):
                    self.assertEqual(nodes["w1"]["width"], {"auto": True, "max": 3})
                    self.assertEqual(w.min_reasons, 2)
                if name == "BS-111 m1 m2":
                    self.assertEqual(nodes["w1"]["attemptModels"], ["m1", "m2"])
                if name == "BS-260":
                    self.assertEqual(nodes["w1"]["attemptModels"], ["m1", "m2", "m3"])
                    self.assertEqual(w.refusal_names, ["w1", "m1", "m2", "m3"])
                if name in ("BS-116", "BS-262 reader"):
                    self.assertEqual(nodes["n1"]["inputs"], [{"from": "w1"}])
                    self.assertEqual(nodes["n1"]["model"], "tm")
                if name in ("BS-113 effect", "BS-262 effect"):
                    self.assertEqual(nodes["w1"]["tools"], ["probe-acts"])
                if name == "BS-113 declassify":
                    self.assertEqual(nodes["w1"]["graphRole"], "declassify")
                if name == "BS-259":
                    self.assertEqual(nodes["w1"]["recovery"], {"transient": {"retries": 1}})
                if name == "BS-261":
                    self.assertEqual(nodes["w1"]["budget"], {"costCapUsd": wd.CAP_USD})
                    self.assertEqual(w.fan.groups, [[1, 2], [3]])
                    self.assertValid(w.model_manifest("tm"))
                if name == "BS-112":
                    self.assertEqual(nodes["w1"]["tools"], ["probe-reads"])
                if name in ("BS-110", "BS-117", "BS-259", "BS-261", "BS-112", "BS-115"):
                    self.assertEqual(len(w.after_applied), 1)
                    self.assertEqual([b for m, what, b in w.model_setup if what == "hold"],
                                     [{"request": k} for k in range(1, w.fan.width + 1)])

    def test_every_job_of_area_3_2(self):
        """Each scenario of area 3.2, its Background and Givens applied by their own steps
        against an API that answers without drome, then every manifest as it would be applied:
        the Checks a fuse declares, measured or not; the fuse in each mode, with a judge or
        without, granted an acts tool, or declaring neither a check nor a judge, which the schema
        refuses as drome must; the judge's Model, timing out or unreachable; a tool whose results
        are private; a policy keeping losing candidates; and the fanned-out node as an agent or a
        deterministic program."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import contracts as ct
        import fuses as fs
        import jobs as j
        import staleness as st

        class Context:
            pass

        class Controlled(Endpoint):
            def control(self, name, body=None):
                return {}

        test = self

        class Api:
            def __init__(self, w):
                self.w = w
                self.applied = []

            def build(self):
                return {"areas": ["2.5", "3.1", "3.2"]}

            def apply(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "admitted" if m["kind"] == "Job" else "registered",
                                     "job": "job-1", "reasons": []} for m in manifests]}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def register_model(self, name):
                if name not in self.models:
                    self.models.append(name)
                self.apply([self.model_manifest(name)])

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api(w)
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles = {}
            for name in ("probe-reads", "probe-acts", "probe-private"):
                w.doubles[name] = Controlled(f"mcp://127.0.0.1:{9700 + len(w.doubles)}/mcp")
            for name in ("tm", "tj"):
                w.doubles[name] = Controlled(f"http://127.0.0.1:{9800 + len(w.doubles)}/v1")
            w.models, w.classes = [], {}
            c = Context()
            c.world = w
            fs.job_with_width_and_fuse(c, "j1", "w1", 3, "f1")
            j.two_test_models_registered(c, "tm", "tj")
            fs.declares_check_and_judge(c, "f1", "chk-schema", 4, "tj")
            fs.candidates_with_markers(c, "w1")
            return c, w

        every = fs.passes_every
        schema = {"type": "object", "required": ["answer"]}
        cases = {
            "BS-119": lambda c: (fs.history_markers(c, "w1"), every(c, "chk-schema")),
            "BS-120": lambda c: every(c, "chk-schema"),
            "BS-121": lambda c: fs.passes_some(c, "chk-schema", 1, 2),
            "BS-122": lambda c: (fs.passes_some(c, "chk-schema", 2, 1),
                                 fs.ranks_rejected_first(c, "tj")),
            "BS-123": lambda c: (every(c, "chk-schema"), fs.ranks_them(c, "tj")),
            "BS-124": lambda c: every(c, "chk-schema"),
            "BS-125 select": lambda c: (fs.declares_mode(c, "f1", "select"), every(c, "chk-schema")),
            "BS-125 synthesise": lambda c: (fs.declares_mode(c, "f1", "synthesise"),
                                            every(c, "chk-schema")),
            "BS-126": lambda c: (fs.mode_without_judge(c, "f1", "firstPass", "chk-schema"),
                                 fs.published_on_time(c, "w1", 1, 2, 3),
                                 fs.rejects_then_passes(c, "chk-schema", 1, 2)),
            "BS-127 judge": lambda c: fs.mode_with_judge(c, "f1", "firstPass", "chk-schema", "tj"),
            "BS-127 bare": lambda c: fs.mode_with_unvalidated(c, "f1", "firstPass", "chk-bare"),
            "BS-128": lambda c: fs.granted_tool_of_class(c, "f1", "probe-acts", "acts"),
            "BS-264": lambda c: every(c, "chk-schema"),
            "BS-263": lambda c: fs.neither(c, "f1"),
            "BS-319": lambda c: fs.mode_without_judge(c, "f1", "synthesise", "chk-schema"),
            "BS-129": lambda c: (fs.one_private(c, 1, "p-4711", 2), every(c, "chk-schema")),
            "BS-130 timeout": lambda c: (every(c, "chk-schema"), fs.judge_times_out(c, "tj"),
                                         fs.retention(c, "j1", 60)),
            "BS-130 unavailable": lambda c: (every(c, "chk-schema"), fs.judge_unavailable(c, "tj"),
                                             fs.retention(c, "j1", 60)),
            "BS-265": lambda c: (fs.declares_mode(c, "f1", "synthesise"), every(c, "chk-schema"),
                                 ct.contract_is_schema(c, "f1", schema),
                                 fs.judge_answers(c, "tj", '{"wrong": 1}'),
                                 fs.retention(c, "j1", 60)),
            "BS-297": lambda c: fs.rejects_first_round(c, "chk-schema"),
            "BS-298": lambda c: (st.deterministic(c, "w1"), fs.rejects_every(c, "chk-schema")),
        }
        for name, given in cases.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                given(c)
                w.complete_nodes()
                checks = {m["metadata"]["name"]: m["spec"] for m in w._api.applied
                          if m["kind"] == "Check"}
                if w.policy is not None:
                    self.assertValid(w.policy_manifest())
                job = w.job_manifest()
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                fuse = nodes["f1"]["fuse"]
                self.assertEqual((nodes["f1"]["graphRole"], fuse["of"], job["spec"]["result"]),
                                 ("fuse", "w1", "f1"))
                self.assertEqual(nodes["w1"]["width"], 3)
                self.assertNotIn("inputs", nodes["f1"])
                if name == "BS-263":
                    self.assertNotIn("checks", fuse)
                    self.assertNotIn("judge", fuse)
                    self.assertTrue(list(self.v.iter_errors(job)),
                                    "the schema takes a fuse declaring neither a check nor a judge")
                    continue
                self.assertValid(job)
                self.assertEqual(checks["chk-schema"].get("validatedCandidates"), 4)
                self.assertIn("falsePositiveRate", checks["chk-schema"])
                if name == "BS-127 bare":
                    self.assertEqual(fuse["checks"], ["chk-bare"])
                    self.assertNotIn("falsePositiveRate", checks["chk-bare"])
                    self.assertNotIn("validatedCandidates", checks["chk-bare"])
                    self.assertEqual(w.refusal_names, ["f1", "chk-bare"])
                else:
                    self.assertEqual(fuse["checks"], ["chk-schema"])
                if name in ("BS-126", "BS-127 bare", "BS-319"):
                    self.assertNotIn("judge", fuse)
                else:
                    self.assertEqual(fuse["judge"], "tj")
                want = {"BS-126": "firstPass", "BS-127 judge": "firstPass",
                        "BS-127 bare": "firstPass", "BS-319": "synthesise",
                        "BS-125 synthesise": "synthesise", "BS-265": "synthesise"}
                self.assertEqual(fuse["mode"], want.get(name, "select"))
                if name == "BS-128":
                    self.assertEqual(nodes["f1"]["tools"], ["probe-acts"])
                    self.assertEqual(w.refusal_names, ["f1", "probe-acts"])
                if name == "BS-127 judge":
                    self.assertEqual(w.refusal_names, ["f1", "tj"])
                if name in ("BS-130 timeout", "BS-130 unavailable", "BS-265"):
                    self.assertEqual(w.policy_manifest()["spec"]["candidateRetentionSeconds"], 60)
                if name == "BS-130 timeout":
                    self.assertEqual(w.model_manifest("tj")["spec"]["timeoutSeconds"], fs.TIMEOUT)
                if name == "BS-130 unavailable":
                    self.assertNotEqual(w.model_manifest("tj")["spec"]["endpoint"],
                                        w.doubles["tj"].endpoint)
                if name == "BS-265":
                    self.assertEqual(nodes["f1"]["output"]["schema"], schema)
                if name == "BS-129":
                    self.assertIn("probe-private", nodes["w1"]["tools"])
                    src = w.tool_manifest("probe-private")["spec"]["source"]
                    self.assertEqual(src["confidentiality"],
                                     {"level": "private", "principal": "p-4711"})
                if name == "BS-298":
                    self.assertEqual(nodes["w1"]["executes"], "program")
                    self.assertIn("/v1/attempt", nodes["w1"]["program"]["command"][-1])
                else:
                    self.assertEqual(nodes["w1"]["executes"], "agent")
                    self.assertEqual(sorted(w.fan.routes), [1, 2, 3])

    def test_every_manifest_of_area_3_3(self):
        """Each scenario of area 3.3, its Background and Givens applied by their own steps against
        an API that answers without drome, then every manifest as it would be applied: Checks
        measured, unmeasured, flagged and fixed, and the two halves of a measurement, which the
        schema refuses as drome must; the fuse declaring validated and unvalidated checks, with
        a judge or without; the fanned-out node of width 5 or a range, and as a program handing
        over candidates of its own, or an output under a contract holding a Check."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import checks as ck
        import fuses as fs
        import jobs as j
        import width as wd

        class Context:
            pass

        class Controlled(Endpoint):
            def control(self, name, body=None):
                return {}

        class Api:
            """Takes every manifest, valid or not: the test validates each itself."""

            def __init__(self):
                self.applied = []

            def build(self):
                return {"areas": ["2.5", "3.3"]}

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "admitted" if m["kind"] == "Job" else "registered",
                                     "job": "job-1", "reasons": []} for m in manifests]}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def register_model(self, name):
                if name not in self.models:
                    self.models.append(name)
                self.apply([self.model_manifest(name)])

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles = {"tj": Controlled("http://127.0.0.1:9900/v1"),
                         "probe-reads": Controlled("mcp://127.0.0.1:9901/mcp")}
            w.models, w.classes = [], {}
            c = Context()
            c.world = w
            fs.job_with_width_and_fuse(c, "j1", "w1", 3, "f1")
            j.test_model_registered(c, "tj")
            return c, w

        registrations = {
            "BS-131 measured": (lambda c: ck.registered_measured(c, "chk-schema", 0.02, 4),
                                {"falsePositiveRate": 0.02, "validatedCandidates": 4}, None),
            "BS-131 bare": (lambda c: ck.registered_bare(c, "chk-bare"), {}, None),
            "BS-266 rate": (lambda c: ck.registered_rate_only(c, "chk-half", 0.02),
                            {"falsePositiveRate": 0.02}, "validatedCandidates"),
            "BS-266 number": (lambda c: ck.registered_number_only(c, "chk-half", 4),
                              {"validatedCandidates": 4}, "falsePositiveRate"),
        }
        for name, (when, measures, lacks) in registrations.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                when(c)
                m = w._api.applied[-1]
                self.assertEqual(m["kind"], "Check")
                got = {k: m["spec"][k] for k in ("falsePositiveRate", "validatedCandidates")
                       if k in m["spec"]}
                self.assertEqual(got, measures)
                self.assertEqual(w.registration_names, [lacks] if lacks else [])
                if lacks:
                    self.assertTrue(list(self.v.iter_errors(m)),
                                    "the schema takes a Check with half a measurement")
                else:
                    self.assertValid(m)

        cases = {
            "BS-132 5": lambda c: (ck.validated_for(c, "chk-schema", 3),
                                   wd.declares_width(c, "w1", 5)),
            "BS-132 range": lambda c: (ck.validated_for(c, "chk-schema", 3),
                                       ck.width_range(c, "w1", 5)),
            "BS-133 one": lambda c: ck.bare_no_judge(c, "f1", "chk-bare"),
            "BS-133 two": lambda c: ck.two_bare_no_judge(c, "f1", "chk-bare", "chk-bare2"),
            "BS-133 judge": lambda c: ck.bare_with_judge(c, "f1", "chk-bare", "tj"),
            "BS-134": lambda c: (ck.flagged(c, "chk-schema"),
                                 ck.fuse_declares_check(c, "f1", "chk-schema")),
            "BS-267": lambda c: (ck.flagged(c, "chk-schema"),
                                 ck.fuse_declares_check(c, "f1", "chk-schema"),
                                 ck.new_version_unflagged(c, "chk-schema")),
            "BS-135": lambda c: (ck.declares_two_checks(c, "f1", "chk-schema", "chk-builds"),
                                 ck.publishes_candidate(c, "w1"),
                                 ck.rejects_some(c, "chk-schema", 1)),
            **{f"BS-292 {s}": (lambda s: lambda c: (ck.exits_with(c, "chk-exit", s),
                                                    ck.on_an_output(c.world, "chk-exit")))(s)
               for s in (0, 1, 2, 3)},
            "BS-293 undecided": lambda c: (ck.width_and_contract_check(c, "w1", 1, "chk-exit"),
                                           ck.undecided_on_every(c, "chk-exit")),
            "BS-293 errs": lambda c: (ck.width_and_contract_check(c, "w1", 1, "chk-exit"),
                                      ck.errs_on_every(c, "chk-exit")),
            "BS-294": lambda c: (fs.declares_check_and_judge(c, "f1", "chk-exit", 3, "tj"),
                                 ck.publishes_candidate(c, "w1"),
                                 ck.passes_some_undecided(c, "chk-exit", 1, 2)),
        }
        for name, given in cases.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                given(c)
                w.complete_nodes()
                checks = [m for m in w._api.applied if m["kind"] == "Check"]
                for m in checks:
                    self.assertValid(m)
                job = w.job_manifest()
                self.assertValid(job)
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                fuse = nodes["f1"]["fuse"]
                self.assertEqual((nodes["f1"]["graphRole"], fuse["of"], job["spec"]["result"]),
                                 ("fuse", "w1", "f1"))
                self.assertNotIn("inputs", nodes["f1"])
                last = {m["metadata"]["name"]: m["spec"] for m in checks}
                if name.startswith("BS-132"):
                    self.assertEqual(last["chk-schema"]["validatedCandidates"], 3)
                    self.assertEqual(nodes["w1"]["width"],
                                     5 if name == "BS-132 5" else {"auto": True, "max": 5})
                    self.assertEqual(w.refusal_names, ["f1", "chk-schema"])
                    self.assertEqual(w.min_reasons, 1 if name == "BS-132 5" else 2)
                else:
                    self.assertEqual(nodes["w1"]["width"], 1 if name.startswith("BS-293") else 3)
                if name.startswith("BS-133"):
                    self.assertEqual(fuse["checks"],
                                     ["chk-bare", "chk-bare2"] if name == "BS-133 two"
                                     else ["chk-bare"])
                    for spec in last.values():
                        self.assertNotIn("falsePositiveRate", spec)
                        self.assertNotIn("validatedCandidates", spec)
                    if name == "BS-133 judge":
                        self.assertEqual(fuse["judge"], "tj")
                    else:
                        self.assertNotIn("judge", fuse)
                        self.assertEqual(w.refusal_names, ["f1"])
                if name in ("BS-134", "BS-267"):
                    flags = [m["spec"].get("flagged", False) for m in checks]
                    versions = [m["metadata"]["version"] for m in checks]
                    self.assertEqual(flags, [False, True] + [False] * (name == "BS-267"))
                    self.assertEqual(versions, list(range(1, len(checks) + 1)))
                    self.assertEqual(fuse["checks"], ["chk-schema"])
                    self.assertEqual(w.refusal_names, ["f1", "chk-schema"])
                if name == "BS-135":
                    self.assertEqual(fuse["checks"], ["chk-schema", "chk-builds"])
                    self.assertEqual(sorted(last), ["chk-builds", "chk-schema"])
                    self.assertEqual(w.cascade["rejected"], [3])
                if name.startswith("BS-292") or name.startswith("BS-293"):
                    self.assertEqual(nodes["w1"]["output"],
                                     {"schema": {}, "checks": ["chk-exit"],
                                      "strength": "executable"})
                    status = {"BS-293 undecided": 2, "BS-293 errs": 3}.get(name)
                    status = int(name.split()[-1]) if status is None else status
                    self.assertTrue(last["chk-exit"]["runs"]["command"][-1]
                                    .endswith(f"exit {status}"))
                if name == "BS-294":
                    self.assertEqual(fuse["checks"], ["chk-exit"])
                    self.assertEqual(last["chk-exit"]["validatedCandidates"], 3)
                    self.assertEqual(w.cascade["passing"], [1])
                # The fanned-out node runs on no model but the judge's: a program, which sends tj
                # nothing, unless the fuse has no judge, when tj is the node's own model.
                program = not name.startswith("BS-133") or name == "BS-133 judge"
                self.assertEqual(nodes["w1"]["executes"], "program" if program else "agent")
                if name in ("BS-135", "BS-294") or name.startswith("BS-292"):
                    self.assertIn("/v1/attempt", nodes["w1"]["program"]["command"][-1])

    def test_every_manifest_of_area_3_4(self):
        """Each scenario of area 3.4, its Background and Givens applied by their own steps against
        an API that answers without drome, and a complaint armed as its When arms it: a policy's
        retention window; a fuse declaring a Check beside its judge, the mode synthesise, or
        firstPass with a validated Check and no judge; the fanned-out node of width 3 or 4 as a
        program whose branches report, ask the test or fail; and the program "n1" reading the
        fuse's output, which asks whether to complain."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import artifacts as ar
        import checks as ck
        import fuses as fs
        import jobs as j
        import losers as ls
        import width as wd

        class Context:
            pass

        class Controlled(Endpoint):
            def __init__(self, endpoint):
                super().__init__(endpoint)
                self.controls = []

            def control(self, name, body=None):
                self.controls.append((name, body))
                return {}

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "admitted" if m["kind"] == "Job" else "registered",
                                     "job": "job-1", "reasons": []} for m in manifests]}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def register_model(self, name):
                if name not in self.models:
                    self.models.append(name)
                self.apply([self.model_manifest(name)])

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles = {"tj": Controlled("http://127.0.0.1:9900/v1"),
                         "probe-reads": Controlled("mcp://127.0.0.1:9901/mcp")}
            w.models, w.classes = [], {}
            c = Context()
            c.world = w
            fs.job_with_width_and_fuse(c, "j1", "w1", 3, "f1")
            j.test_model_registered(c, "tj")
            ck.publishes_candidate(c, "w1")
            return c, w

        def reader(c):
            ar.also_has_reader(c, "j1", "n1", "f1")
            ls.arm_complaint(c.world, "n1", "M-WHY")

        cases = {
            "BS-136": lambda c: fs.retention(c, "j1", 60),
            "BS-137": lambda c: (ls.check_rejects(c, "chk-schema", 1),
                                 ls.outranks(c, "tj", 1, 2)),
            "BS-138": lambda c: (ls.ranks_abc(c, "tj"), ls.emitted_a(c, "f1"), reader(c)),
            "BS-139 spent": lambda c: (ls.all_spent(c, "f1"), reader(c)),
            "BS-139 synthesise": lambda c: (fs.declares_mode(c, "f1", "synthesise"), reader(c)),
            "BS-139 firstPass": lambda c: (ls.first_pass_with_second(c, "f1", "firstPass"),
                                           reader(c)),
            "BS-140": lambda c: ls.width_and_publishing(c, "w1", 4, 3),
            "BS-268": lambda c: (wd.width_and_retries(c, "w1", 4, 1, "transient"),
                                 wd.branch_attempt_fails(c, 1, 1, "w1", "transient"),
                                 ls.attempts_publish(c, 3, "w1")),
        }
        for name, given in cases.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                given(c)
                w.complete_nodes()
                for m in w._api.applied:
                    self.assertValid(m)
                if w.policy is not None:
                    self.assertValid(w.policy_manifest())
                job = w.job_manifest()
                self.assertValid(job)
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                fuse = nodes["f1"]["fuse"]
                self.assertEqual((fuse["of"], job["spec"]["result"]), ("w1", "f1"))
                self.assertEqual(nodes["w1"]["executes"], "program")
                script = nodes["w1"]["program"]["command"][-1]
                self.assertIn("/v1/attempt", script)
                self.assertEqual(nodes["w1"]["width"], 4 if name in ("BS-140", "BS-268") else 3)
                if name == "BS-136":
                    self.assertEqual(w.policy, {"candidateRetentionSeconds": 60})
                if name == "BS-137":
                    self.assertEqual((fuse["checks"], fuse["judge"]), (["chk-schema"], "tj"))
                    check = [m for m in w._api.applied if m["kind"] == "Check"][-1]["spec"]
                    self.assertEqual(check["validatedCandidates"], 3)
                if name.startswith("BS-138") or name.startswith("BS-139"):
                    self.assertEqual(nodes["n1"]["executes"], "program")
                    self.assertEqual(nodes["n1"]["inputs"], [{"from": "f1"}])
                    self.assertIn("drome_complain", nodes["n1"]["program"]["command"][-1])
                    self.assertIn("report=attempt", script)
                    controls = w.doubles["probe-reads"].controls
                    self.assertIn(("hold", {"match": {"report": "ask", "node": "n1"}}), controls)
                if name == "BS-139 spent":
                    self.assertEqual(w.policy, {"candidateRetentionSeconds": 60})
                if name == "BS-139 synthesise":
                    self.assertEqual(fuse["mode"], "synthesise")
                if name == "BS-139 firstPass":
                    self.assertEqual((fuse["mode"], fuse["checks"]), ("firstPass", ["chk-schema"]))
                    self.assertNotIn("judge", fuse)
                    self.assertIn("report=emitting", script)
                if name in ("BS-140", "BS-268"):
                    self.assertEqual(script.count('"class": "capability"'), 1)
                if name == "BS-268":
                    self.assertEqual(nodes["w1"]["recovery"], {"transient": {"retries": 1}})
                    self.assertEqual(script.count('"class": "transient"'), 1)
                    self.assertIn("report=ask", script)

    def test_every_manifest_of_area_4_1(self):
        """Each scenario of area 4.1, its Background and Givens applied by their own steps against
        an API that answers without drome, what a Given leaves for later done as the clock's step
        does it: the program "n1" that runs on under a policy's lease; the gated program granted
        probe-reads and probe-acts beside the gate, under a policy naming an approver; the
        program declaring one GPU and a wait; the program that blocks until answered; and the
        job of BS-141's rounds, beside the policy they are applied under."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import failures as fl
        import jobs as j
        import leases as ls

        from support import programs

        class Context:
            pass

        class Controlled(Endpoint):
            def __init__(self, endpoint):
                super().__init__(endpoint)
                self.controls = []

            def control(self, name, body=None):
                self.controls.append((name, body))
                return {}

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "admitted" if m["kind"] == "Job" else "registered",
                                     "job": "job-1", "reasons": []} for m in manifests]}

            def start_runners(self, job, count):
                self.reserved = getattr(self, "reserved", []) + [job]
                return {"runners": [f"runner-{i}" for i in range(count)]}

            def release_runners(self, job):
                return {"released": 8}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def serve_with(self, extra):
                self.served_with = list(extra)

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.built = {"2.5"}
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles = {t: Controlled(f"mcp://127.0.0.1:{9900 + i}/mcp")
                         for i, t in enumerate(["probe-reads", "probe-acts", programs.GATE])}
            w.models, w.classes = [], {}
            c = Context()
            c.world = w
            j.job_with_one_node(c, "j1", "n1")
            fl.lease(c, "j1", 10)
            return c, w

        cases = {
            "BS-141": lambda c: ls.runners_against(c, 8, "j1"),
            "BS-142": lambda c: ls.keeps_running(c.world, "n1"),
            "BS-143": lambda c: ls.stops_renewing(c, "n1"),
            "BS-269": lambda c: (ls.stops_renewing(c, "n1"),
                                 ls.granted_tools(c, "n1", "probe-reads", "probe-acts")),
            "BS-287": lambda c: (ls.one_gpu(c, "n1", 600), ls.stops_renewing(c, "n1")),
            "BS-144": lambda c: c.world.program("n1", programs.blocks_until_answered(
                "n1", c.world.marker("M-ANSWER"), "which input is meant?")),
        }
        for name, given in cases.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                given(c)
                self.assertEqual(len(w.before_when), 1 if name in ("BS-143", "BS-269", "BS-287") else 0)
                w.complete_nodes()
                if name == "BS-144":
                    w.policy_of("j1")["approvers"] = [w.me()]
                for m in w._api.applied:
                    self.assertValid(m)
                policy = w.policy_manifest()
                self.assertValid(policy)
                self.assertEqual(policy["spec"]["leaseSeconds"], 10)
                job = w.job_manifest()
                self.assertValid(job)
                n1 = job["spec"]["nodes"][0]
                self.assertEqual(n1["executes"], "program")
                self.assertEqual(job["spec"]["policy"], "policy-j1")
                script = n1["program"]["command"][-1]
                if name in ("BS-142", "BS-143", "BS-287"):
                    self.assertEqual(script, programs.stay())
                    self.assertEqual(n1["tools"], ["probe-reads"])
                if name == "BS-141":
                    self.assertEqual(script, programs.done())
                    self.assertEqual(w.leases["first round"], [f"runner-{i}" for i in range(8)])
                    self.assertEqual([m["kind"] for m in w._api.applied], ["Policy"])
                    # Every round is a job of its own name, whose runners are reserved under it: from
                    # area 5.5 an apply of the name of an unfinished job is a re-application.
                    w._api.applied.clear()
                    w._api.reserved = []
                    real = ls.round_of
                    ls.round_of = lambda w, job: {"job": job, "attempt": "a", "claims": 1,
                                                  "runners": ["runner-0"], "units": 1}
                    try:
                        ls.released_together(c, 8, 4)
                    finally:
                        ls.round_of = real
                    names = [m["metadata"]["name"] for m in w._api.applied if m["kind"] == "Job"]
                    self.assertEqual(names, ["j1", "j1-2", "j1-3", "j1-4"])
                    self.assertEqual(w._api.reserved, ["j1-2", "j1-3", "j1-4"])
                    for m in w._api.applied:
                        self.assertValid(m)
                if name == "BS-269":
                    self.assertEqual(n1["tools"], ["probe-reads", "probe-acts", programs.GATE])
                    self.assertEqual(policy["spec"]["approvers"], [w.me()])
                    self.assertIn(f"call {programs.GATE} report=gate", script)
                    self.assertIn("call probe-acts q=1", script)
                    self.assertIn("POST /v1/output", script)
                    self.assertIn(("script", {"then": programs.GATE_WAIT}),
                                  w.doubles[programs.GATE].controls)
                    tools = {m["metadata"]["name"]: call_of(m)["class"]
                             for m in w._api.applied if m["kind"] == "Tool"}
                    self.assertEqual(tools, {"probe-reads": "reads", "probe-acts": "acts",
                                             programs.GATE: "reads"})
                if name == "BS-287":
                    self.assertEqual(w.served_with, ["--gpus", "1"])
                    self.assertEqual(n1["resources"], {"gpus": 1, "maxWaitSeconds": 600})
                if name == "BS-144":
                    self.assertIn("drome_fail", script)
                    self.assertIn(w.marker("M-ANSWER"), script)
                    self.assertEqual(policy["spec"]["approvers"], [w.me()])

    def test_every_manifest_of_area_4_2(self):
        """Each scenario of area 4.2 whose steps are defined, its Background and Givens applied by
        their own steps against an API that answers without drome: the job of "n1", read by "q1"
        and "q2", beside the program chain "x1" to "x3", under a policy naming two approvers and
        the base policy's channel; "n1" blocking, with a resolver differing in each way, as an
        effect node asking to act in a risk class, and reading a private Dataset; policies
        reserving risk classes, naming a channel of their own or none; the acts tool registered
        with no risk class, which the schema refuses as drome must; and the effect agent "x1"
        granted the channel tool."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import questions as qs
        import tools as tl

        from support import programs

        class Context:
            pass

        class Controlled(Endpoint):
            def __init__(self, endpoint):
                super().__init__(endpoint)
                self.controls = []

            def control(self, name, body=None):
                self.controls.append((name, body))
                return {}

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "admitted" if m["kind"] == "Job" else "registered",
                                     "job": "job-1", "reasons": []} for m in manifests]}

            def import_artifact(self, dataset, data):
                return {"digest": "a" * 64}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def reconfigure(self, channel=True, agent=None):
                self.reconfigured = (channel, agent)
                self.with_channel, self.agent = channel, agent
                self.channel = "base-notify" if channel else None

        tools = ["probe-reads", "probe-acts", "probe-notify", "base-notify", "tm", "tm-r1"]

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.built = {"2.5", "4.2"}
            w.channel, w.agent = "base-notify", "sa"
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles = {t: Controlled(f"mcp://127.0.0.1:{9950 + i}/mcp")
                         for i, t in enumerate(tools)}
            w.models, w.classes = ["tm"], {}
            c = Context()
            c.world = w
            qs.job_with_three(c, "j1", "n1", "q1", "q2", "q1", "n1", "q2", "q1")
            qs.independent_chain(c, "j1", "x1", "x2", "x3")
            return c, w

        cases = {
            "BS-145": lambda c: qs.blocks_with_class(c, "n1", "underspecified"),
            "BS-147": lambda c: qs.blocked_on_question(c, "n1"),
            "BS-148": lambda c: (qs.blocked_on_question(c, "n1"),
                                 qs.resolver_cannot_answer(c, "r1")),
            "BS-149 model": lambda c: qs.resolver_model_only(c, "r1", "n1", "n1"),
            "BS-149 inputs": lambda c: qs.resolver_differs(c, "r1", "n1", "n1", "inputs"),
            "BS-149 instructions": lambda c: qs.resolver_differs(c, "r1", "n1", "n1", "instructions"),
            "BS-149 tools": lambda c: qs.resolver_differs(c, "r1", "n1", "n1", "granted tools"),
            "BS-150": lambda c: (qs.reserves_class(c, "j1", "delete"),
                                 qs.raises_approval(c, "n1", "delete")),
            "BS-151": lambda c: (qs.reserves_none(c, "j1"), qs.raises_approval(c, "n1", "spend")),
            "BS-270": lambda c: tl.when_no_risk_class(c, "probe-acts", "acts"),
            "BS-271": lambda c: qs.unregistered_channel(c, "j1", "no-such-channel"),
            "BS-153": lambda c: qs.blocked_on_approval_question(c, "n1"),
            "BS-155": lambda c: qs.read_private_blocks(c, "n1", "p-4711"),
            "BS-156": lambda c: (qs.declares_channel(c, "j1", "probe-notify"),
                                 qs.read_private_blocks_marked(c, "n1", "p-4711", "M-Q")),
            "BS-296": lambda c: (qs.channel_with_risk(c, "probe-notify", "acts", "send-outside", "j1"),
                                 qs.effect_with_mode(c, "x1", "probe-notify", "each"),
                                 qs.reached_call(c, "x1", "c1", "probe-notify"),
                                 qs.blocked_on_question(c, "n1")),
            # BS-152's nodes as its Given builds them, before it admits the job and waits.
            "BS-152": lambda c: [c.world.extra_nodes.setdefault("y1", {})] + [
                c.world.program(n, qs.blocks_until_answered(n, "ANSWERED-1"))
                for n in ("x1", "y1")],
        }
        for name, given in cases.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                given(c)
                if name.startswith("BS-149"):
                    qs.blocks_underspecified(w, "n1")
                w.complete_nodes()
                applied = w._api.applied
                if name == "BS-270":
                    tool = applied[-1]
                    self.assertEqual(call_of(tool)["class"], "acts")
                    self.assertNotIn("riskClass", call_of(tool))
                    self.assertTrue(list(self.v.iter_errors(tool)))
                    self.assertEqual(w.registration_names, ["riskClass"])
                    applied = applied[:-1]
                for m in applied:
                    self.assertValid(m)
                policy = w.policy_manifest()
                self.assertValid(policy)
                job = w.job_manifest()
                if name == "BS-149 model":
                    # A resolver differing only in its model: the schema refuses it as drome must.
                    self.assertEqual([list(e.path)[-1] for e in self.v.iter_errors(job)], ["resolver"])
                else:
                    self.assertValid(job)
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                self.assertEqual(sorted(nodes), ["n1", "q1", "q2", "x1", "x2", "x3"]
                                 + (["y1"] if name == "BS-152" else []))
                self.assertEqual(policy["spec"]["questions"], qs.QUESTIONS)
                self.assertEqual(nodes["n1"]["executes"], "agent")
                self.assertEqual(policy["spec"]["approvers"], ["person-1", "person-2"])
                inputs = {n: [i.get("from") for i in e.get("inputs") or []] for n, e in nodes.items()}
                self.assertEqual(inputs["q1"], ["n1"])
                self.assertEqual(inputs["q2"], ["q1"])
                self.assertEqual(inputs["x3"], ["x2"])
                if name != "BS-296":
                    for x in ("q1", "q2", "x1", "x2", "x3"):
                        self.assertEqual(nodes[x]["executes"], "program")
                    self.assertEqual(inputs["x2"], ["x1"])
                notify = policy["spec"].get("notify")
                self.assertEqual(notify, {"BS-271": "no-such-channel", "BS-156": "probe-notify",
                                          "BS-296": "probe-notify"}.get(name, "base-notify"))
                if name in ("BS-145", "BS-147", "BS-148", "BS-155", "BS-156") or \
                        name.startswith("BS-149"):
                    self.assertEqual(w.script[0]["call"]["name"], "drome_fail")
                    self.assertEqual(w.script[0]["call"]["arguments"]["class"], "underspecified")
                    self.assertEqual(w.script[0]["call"]["arguments"]["options"], qs.OPTIONS)
                    self.assertEqual(w.tm_by, "request")
                if name == "BS-145":
                    self.assertIn(("hold", {"match": {"report": "gate", "node": "x1"}}),
                                  w.doubles["probe-reads"].controls)
                    self.assertIn(f"call probe-reads report=gate", nodes["x1"]["program"]["command"][-1])
                    self.assertEqual(len(w.during_run), 1)
                if name == "BS-148":
                    self.assertEqual(w.reconfigured, (True, None))
                    self.assertIn("instructions", nodes["n1"]["resolver"])
                    self.assertEqual(w.routes["r1"]["match"], qs.RESOLVER_TEXT)
                    self.assertEqual(len(w.before_when), 1)
                if name == "BS-149 model":
                    self.assertEqual(nodes["n1"]["resolver"], {"model": "tm-r1"})
                    self.assertEqual(w.refusal_names, ["n1", "resolver"])
                if name == "BS-149 inputs":
                    self.assertEqual(nodes["n1"]["resolver"], {"inputs": [{"dataset": qs.RESOLVER_INPUT}]})
                if name == "BS-149 tools":
                    self.assertEqual(nodes["n1"]["resolver"], {"tools": ["probe-reads"]})
                    self.assertEqual(nodes["n1"]["tools"], [])
                if name in ("BS-150", "BS-151", "BS-153"):
                    risk = {"BS-150": "delete", "BS-151": "spend", "BS-153": "probe"}[name]
                    self.assertEqual(policy["spec"].get("reservedForPerson"),
                                     {"BS-150": ["delete"], "BS-151": []}.get(name))
                    tool = [m for m in applied if m["kind"] == "Tool"
                            and m["metadata"]["name"] == "probe-acts"][-1]
                    self.assertEqual(call_of(tool)["riskClass"], risk)
                    self.assertEqual((nodes["n1"]["tools"], nodes["n1"]["approval"]),
                                     (["probe-acts"], {"mode": "each"}))
                    self.assertEqual(w.model_steps()[0]["call"]["name"], "probe-acts")
                if name == "BS-271":
                    # drome keeps its channel: the policy's names nothing (specs-4.6-v4).
                    self.assertFalse(hasattr(w, "reconfigured"))
                    self.assertEqual(w.refusal_names, ["notify"])
                if name in ("BS-155", "BS-156"):
                    self.assertEqual(nodes["n1"]["inputs"], [{"dataset": qs.PRIVATE}])
                    self.assertEqual(policy["spec"]["readers"],
                                     [{"principal": "p-4711", "people": ["person-1"]}])
                if name == "BS-156":
                    place = policy["spec"]["placement"][0]
                    self.assertEqual(place["confidentiality"], "private")
                    self.assertNotIn("probe-notify", place["tools"])
                    self.assertIn(w.marker("M-Q"), w.script[0]["call"]["arguments"]["reason"])
                if name == "BS-296":
                    tool = [m for m in applied if m["metadata"]["name"] == "probe-notify"][-1]
                    self.assertEqual((call_of(tool)["class"], call_of(tool)["riskClass"]),
                                     ("acts", "send-outside"))
                    x1 = nodes["x1"]
                    self.assertEqual((x1["executes"], x1["tools"], x1["approval"]),
                                     ("agent", ["probe-notify"], {"mode": "each"}))
                    self.assertIn(w.routes["x1"]["match"], x1["instructions"])
                    self.assertEqual(w.routes["x1"]["steps"],
                                     [{"call": {"name": "probe-notify", "arguments": {"q": 1}}}])
                    self.assertEqual(len(w.before_when), 2)
                    self.assertEqual(w.qa["subject"], "n1")
                self.assertIn(programs.done(), nodes["q1"]["program"]["command"][-1])
                if name == "BS-152":
                    for n in ("x1", "y1"):
                        script = nodes[n]["program"]["command"][-1]
                        self.assertIn("drome_fail", script)
                        self.assertIn("*ANSWERED-1*", script)
                        self.assertIn('"options": ["drome", "drome-tester"]', script)

    def test_every_manifest_of_area_4_3(self):
        """Each scenario of area 4.3, its Background and Givens applied by their own steps against
        an API that answers without drome: the agent "n1" read by the program "q1", which declares
        its own questions; "n1" blocking with each expiry action, or on an approval with "take
        default" and a default of allow; and "n1" declaring none, under a policy declaring none
        or a default, with drome started again without the base policy's."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import questions as qs

        class Context:
            pass

        class Controlled(Endpoint):
            def control(self, name, body=None):
                return {}

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "admitted" if m["kind"] == "Job" else "registered",
                                     "job": "job-1", "reasons": []} for m in manifests]}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def reconfigure(self, channel=True, agent=None, expiry=True):
                self.reconfigured = (channel, agent, expiry)
                self.with_channel, self.agent, self.with_expiry = channel, agent, expiry

        tools = ["probe-reads", "probe-acts", "base-notify", "tm"]

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.built = {"2.5", "4.2", "4.3"}
            w.channel = "base-notify"
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles = {t: Controlled(f"mcp://127.0.0.1:{9970 + i}/mcp")
                         for i, t in enumerate(tools)}
            w.models, w.classes = ["tm"], {}
            c = Context()
            c.world = w
            qs.job_with_two(c, "j1", "n1", "q1", "q1", "n1")
            return c, w

        cases = {
            "BS-157 fail": lambda c: qs.blocked_with_expiry(c, "n1", "fail the node"),
            "BS-157 default": lambda c: qs.blocked_with_expiry(c, "n1", "take default"),
            "BS-157 cancel": lambda c: qs.blocked_with_expiry(c, "n1", "cancel subgraph"),
            "BS-158 none": lambda c: (qs.declares_no_expiry(c, "n1"), qs.policy_no_expiry(c, "j1")),
            "BS-158 default": lambda c: (qs.declares_no_expiry(c, "n1"),
                                         qs.policy_expiry(c, "j1", 600)),
            "BS-159": lambda c: qs.approval_with_expiry(c, "n1", "take default"),
            "BS-160": lambda c: qs.blocked_with_expiry(c, "n1", "fail the node"),
        }
        declared = {"BS-157 fail": {"deadlineSeconds": qs.DEADLINE, "onExpiry": "fail"},
                    "BS-157 cancel": {"deadlineSeconds": qs.DEADLINE, "onExpiry": "cancelSubgraph"},
                    "BS-159": {"deadlineSeconds": qs.DEADLINE, "onExpiry": "default",
                               "default": "allow"},
                    "BS-160": {"deadlineSeconds": qs.DEADLINE, "onExpiry": "fail"}}
        for name, given in cases.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                given(c)
                w.complete_nodes()
                for m in w._api.applied:
                    self.assertValid(m)
                self.assertIn("tm", [m["metadata"]["name"] for m in w._api.applied
                                     if m["kind"] == "Model"])
                job = w.job_manifest()
                self.assertValid(job)
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                self.assertEqual(sorted(nodes), ["n1", "q1"])
                self.assertEqual((nodes["n1"]["executes"], nodes["q1"]["executes"]),
                                 ("agent", "program"))
                self.assertEqual([i.get("from") for i in nodes["q1"]["inputs"]], ["n1"])
                self.assertEqual(nodes["q1"]["questions"], qs.QUESTIONS)
                if name.startswith("BS-158"):
                    self.assertNotIn("questions", nodes["n1"])
                    self.assertEqual(w.reconfigured, (True, None, False))
                    self.assertEqual(w.refusal_names, [])
                    self.assertEqual((w.qa["subject"], w.tm_by), ("n1", "request"))
                    self.assertEqual(len(w.script), 1)
                    self.assertEqual(w.before_when, [])
                    policy = w.policy_manifest()
                    self.assertValid(policy)
                    self.assertEqual(policy["spec"].get("questions"),
                                     {"BS-158 default": {"deadlineSeconds": 600,
                                                         "onExpiry": "fail"}}.get(name))
                    continue
                if name == "BS-159":
                    policy = w.policy_manifest()
                    self.assertValid(policy)
                    self.assertEqual(policy["spec"]["approvers"], ["person-1"])
                else:
                    self.assertIsNone(w.policy)
                self.assertEqual(w.qa["subject"], "n1")
                self.assertEqual(len(w.before_when), 1)
                got = nodes["n1"]["questions"]
                if name == "BS-157 default":
                    self.assertEqual((got["deadlineSeconds"], got["onExpiry"]),
                                     (qs.DEADLINE, "default"))
                    self.assertIn(w.marker("M-DEFAULT"), got["default"])
                else:
                    self.assertEqual(got, declared[name])
                if name == "BS-159":
                    self.assertEqual((nodes["n1"]["tools"], nodes["n1"]["approval"]),
                                     (["probe-acts"], {"mode": "each"}))
                    tool = [m for m in w._api.applied if m["metadata"]["name"] == "probe-acts"][-1]
                    self.assertEqual(call_of(tool)["riskClass"], "probe")
                else:
                    self.assertEqual(w.script[0]["call"]["name"], "drome_fail")

    def test_every_manifest_of_area_4_4(self):
        """Each scenario of area 4.4, its Givens and When run by their own steps until the job
        would be admitted: the job, with "p1" declaring an allowance or none, and "g1" beside it
        in BS-170; and every node declaration a step has a node create with drome_create, each
        valid as a node of a job, the refused ones included, since drome and not the schema
        refuses them."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import growth as gs
        from support import growth as gr

        class Context:
            pass

        class Controlled(Endpoint):
            def control(self, name, body=None):
                return {}

        class Admitted(Exception):
            pass

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "admitted" if m["kind"] == "Job" else "registered",
                                     "job": "job-1", "reasons": []} for m in manifests]}

            def import_artifact(self, name, data):
                return {"digest": "0" * 64}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def ensure_applied(self, hold=False):
                self.complete_nodes()
                if self.policy is not None:
                    self.apply([self.policy_manifest()])
                self.admitted = self.job_manifest()
                raise Admitted()

        tools = ["probe-reads", "probe-acts", "base-notify", "tm", "mr"]

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.built = {"2.5", "4.2", "4.3", "4.4"}
            w.channel = "base-notify"
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles = {t: Controlled(f"mcp://127.0.0.1:{9980 + i}/mcp")
                         for i, t in enumerate(tools)}
            w.models, w.classes = ["tm"], {"probe-reads": "reads", "probe-acts": "acts"}
            w.job_name, w.node_name, w.node = "j1", "p1", {}
            c = Context()
            c.world = w
            return c, w

        grows = lambda c: gs.allowance_of(c, "p1", 3, 2)  # noqa: E731
        cases = {
            "BS-161": [lambda c: gs.no_allowance(c, "p1"),
                       lambda c: gs.calls_growth_tools(c, "p1")],
            "BS-162 mistyped": [grows, lambda c: gs.creates_mistyped(c, "p1")],
            "BS-162 absent": [grows, lambda c: gs.creates_absent_tool(c, "p1")],
            "BS-162 later": [grows, lambda c: gs.creates_reading_later(c, "p1")],
            "BS-163": [grows, lambda c: gs.created_at_depth(c, "p1", 2)],
            "BS-164 tool": [lambda c: gs.granted_and_growing(c, "p1", "probe-reads", "tm"),
                            lambda c: gs.creates_granted(c, "p1", "probe-acts")],
            "BS-164 model": [lambda c: gs.granted_and_growing(c, "p1", "probe-reads", "tm"),
                             lambda c: gs.creates_other_model(c, "p1", "mr", "p1")],
            "BS-164 role": [lambda c: gs.granted_and_growing(c, "p1", "probe-reads", "tm"),
                            lambda c: gs.creates_other_role(c, "p1", "declassify", "p1")],
            "BS-272 grows": [lambda c: gs.allowance_of(c, "p1", 3, 3),
                             lambda c: gs.has_created_node(c, "p1", "k1"),
                             lambda c: gs.child_declares_allowance(c, "k1")],
            "BS-272 below": [lambda c: gs.allowance_of(c, "p1", 3, 3),
                             lambda c: gs.has_created_node(c, "p1", "k1"),
                             lambda c: gs.child_creates(c, "k1", 2)],
            "BS-165": [lambda c: gs.growing_read_private(c, "p1", "p-4711"),
                       lambda c: gs.creates_public_reader(c, "p1")],
            "BS-166": [lambda c: gs.growing_read_untrusted(c, "p1"),
                       lambda c: gs.asks_to_create(c, "p1")],
            "BS-167": [lambda c: gs.growing(c, "p1"), lambda c: gs.creates_a_node(c, "p1")],
            "BS-168": [lambda c: gs.created_two_one_running(c, "p1")],
            "BS-273": [lambda c: gs.created_two_published(c, "p1")],
            "BS-169": [lambda c: gs.created_one_running(c, "p1")],
            "BS-170": [lambda c: gs.consulted_three_times(c, "p1"),
                       gs.third_round_budget, gs.third_round_runs],
        }
        created = {"BS-161": ["k1"], "BS-162 mistyped": ["k1"], "BS-162 absent": ["k1"],
                   "BS-162 later": ["k1"], "BS-163": ["k1", "n2", "n3", "n4", "d3"],
                   "BS-164 tool": ["k1"], "BS-164 model": ["k1"], "BS-164 role": ["k1"],
                   "BS-272 grows": ["k1"], "BS-272 below": ["k1", "g1", "g2", "g3"],
                   "BS-165": ["k1"], "BS-166": ["k1"], "BS-167": ["k1"], "BS-168": ["c1", "c2"],
                   "BS-273": ["c1", "c2"], "BS-169": ["c1"], "BS-170": ["r2", "r3"]}
        for name, givens in cases.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                with self.assertRaises(Admitted):
                    for given in givens:
                        given(c)
                for m in w._api.applied:
                    self.assertValid(m)
                job = w.admitted
                self.assertValid(job)
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                self.assertEqual(sorted(nodes), sorted({"p1", *w.extra_nodes}))
                p1 = nodes["p1"]
                self.assertEqual((p1["executes"], p1["model"]), ("agent", "tm"))
                self.assertIn(gr.marker(w, "p1"), p1["instructions"])
                if name == "BS-161" or name == "BS-170":
                    self.assertNotIn("grows", p1)
                else:
                    self.assertIn("grows", p1)
                # Every declaration a node creates, as tm's routes will script it.
                steps = [s for r in w.routes.values() for s in r["steps"]]
                steps += [s["then"] for s in steps if s.get("then")]
                decls = {s["call"]["arguments"]["node"]["name"]: s["call"]["arguments"]
                         for s in steps if (s.get("call") or {}).get("name") == gr.CREATE}
                self.assertEqual(sorted(decls), sorted(created[name]))
                for n, args in decls.items():
                    decl = args["node"]
                    self.assertValid({"apiVersion": "drome/v0", "kind": "Job",
                                      "metadata": {"name": f"of-{n}", "version": 1},
                                      "spec": {"nodes": [decl], "result": n,
                                               "accepts": {"person": True},
                                               "budget": {"costCapUsd": 1, "deadlineSeconds": 60}}})
                # Owners before what they create, so that each request meets its own route.
                order = list(w.routes)
                for r in w.routes.values():
                    for s in r["steps"] + [s["then"] for s in r["steps"] if s.get("then")]:
                        made = ((s.get("call") or {}).get("arguments") or {}).get("node") or {}
                        owner = next(o for o, x in w.routes.items() if x is r)
                        if made.get("name") in order:
                            self.assertLess(order.index(owner), order.index(made["name"]))
                if name == "BS-170":
                    self.assertEqual(order[0], gs.CONSULTER)
                    self.assertEqual(nodes["p1"]["context"], {"budget": gs.FORCING_BUDGET})
                    self.assertEqual([i["from"] for i in nodes[gs.CONSULTER]["inputs"]], ["p1"])
                    self.assertEqual([(a.get("again"), a["node"]["context"])
                                      for a in decls.values()],
                                     [("p1", {"budget": gs.FORCING_BUDGET}),
                                      ("r2", {"budget": gs.FORCING_BUDGET})])
                    self.assertEqual(w.routes["p1"]["by"], "assistant")
                if name == "BS-273":
                    self.assertEqual([i["from"] for i in nodes["p1"]["inputs"]], ["s1"])
                    self.assertEqual(nodes["s1"]["executes"], "program")
                if name == "BS-272 grows":
                    self.assertEqual(decls["k1"]["node"]["grows"], {"maxNodes": 1, "maxDepth": 2})

    def test_every_manifest_of_area_4_6(self):
        """Each scenario of area 4.6 whose Givens build what it applies, run by their own steps
        against an API that answers without drome, which has no channel: the job of the agent
        "n1" beside the program "n2", under a policy naming no channel and the approvers
        "person-1" and "person-2"; BS-354's second job "j2", its program "n3" blocking under a
        policy naming "person-1" alone; "n1" blocking with a marker, declaring its own deadline, or
        reading a private Dataset; and the tool "inbox", which the schema takes, and drome must
        refuse for its name."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import questions as qs

        class Context:
            pass

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "admitted" if m["kind"] == "Job" else "registered",
                                     "job": "job-1", "reasons": []} for m in manifests]}

            def import_artifact(self, dataset, data):
                return {"digest": "a" * 64}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def reconfigure(self, channel=True, agent=None, expiry=True):
                self.reconfigured = (channel, agent, expiry)
                self.with_channel, self.agent, self.with_expiry = channel, agent, expiry

        tools = ["probe-reads", "inbox", "tm"]

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.built = {"2.5", "4.2", "4.3", "4.6"}
            w.channel, w.with_channel, w.agent = None, False, None
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles = {t: Endpoint(f"mcp://127.0.0.1:{9990 + i}/mcp") for i, t in enumerate(tools)}
            w.models, w.classes = ["tm"], {}
            c = Context()
            c.world = w
            qs.no_notification_channel(c)
            qs.job_under_inbox(c, "j1", "n1", "n2", "person-1", "person-2")
            return c, w

        def deadline(c):
            qs.declares_expiry(c.world, "n1", "fail the node")
            qs.blocks_underspecified(c.world, "n1")

        cases = {
            "Background": lambda c: None,
            "BS-353": lambda c: qs.blocks_marked(c, "n1", "M-Q"),
            "BS-355": deadline,
            "BS-356": lambda c: qs.read_private_blocks_marked(c, "n1", "p-4711", "M-Q"),
            "BS-358": lambda c: qs.when_tool_registered(c, "inbox", "reads"),
        }
        for name, given in cases.items():
            with self.subTest(scenario=name):
                c, w = fresh()
                self.assertFalse(hasattr(w, "reconfigured"))
                given(c)
                w.complete_nodes()
                applied = w._api.applied
                for m in applied:
                    self.assertValid(m)
                if name == "BS-358":
                    tool = applied[-1]
                    self.assertEqual((tool["kind"], tool["metadata"]["name"], call_of(tool)["class"]),
                                     ("Tool", "inbox", "reads"))
                    self.assertEqual(w.answer[-1]["outcome"], "registered")
                policy = w.policy_manifest()
                self.assertValid(policy)
                self.assertNotIn("notify", policy["spec"])
                self.assertEqual(policy["spec"]["approvers"], ["person-1", "person-2"])
                self.assertEqual(policy["spec"]["questions"], qs.QUESTIONS)
                self.assertTrue(qs.by_inbox(w))
                job = w.job_manifest()
                self.assertValid(job)
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                self.assertEqual(sorted(nodes), ["n1", "n2"])
                self.assertEqual((nodes["n1"]["executes"], nodes["n1"]["model"]), ("agent", "tm"))
                self.assertEqual(nodes["n2"]["executes"], "program")
                self.assertEqual(job["spec"]["policy"], w.policy_name())
                if name in ("BS-353", "BS-355", "BS-356"):
                    self.assertEqual(w.script[0]["call"]["name"], "drome_fail")
                    self.assertEqual(w.script[0]["call"]["arguments"]["class"], "underspecified")
                    self.assertEqual(w.qa["subject"], "n1")
                if name in ("BS-353", "BS-356"):
                    self.assertIn(w.marker("M-Q"), w.script[0]["call"]["arguments"]["reason"])
                if name == "BS-353":
                    self.assertEqual(len(w.before_when), 1)
                if name == "BS-355":
                    self.assertEqual(nodes["n1"]["questions"],
                                     {"deadlineSeconds": qs.DEADLINE, "onExpiry": "fail"})
                if name == "BS-356":
                    self.assertEqual(nodes["n1"]["inputs"], [{"dataset": qs.PRIVATE}])
                    self.assertEqual(policy["spec"]["readers"],
                                     [{"principal": "p-4711", "people": ["person-1"]}])
        # BS-354's second job, "j2", its node "n3" blocking under a policy naming person-1 alone.
        c, w = fresh()
        policy, job = qs.second_job(w, "j2", "person-1", "n3")
        self.assertValid(policy)
        self.assertValid(job)
        self.assertEqual(policy["spec"], {"approvers": ["person-1"], "questions": qs.QUESTIONS})
        self.assertEqual((job["metadata"]["name"], job["spec"]["policy"]), ("j2", "policy-j2"))
        self.assertEqual([n["name"] for n in job["spec"]["nodes"]], ["n3"])
        n3 = job["spec"]["nodes"][0]
        self.assertEqual((n3["executes"], n3["tools"]), ("program", ["probe-reads"]))
        self.assertIn("drome_fail", n3["program"]["command"][-1])

    def test_every_manifest_of_area_4_5(self):
        """BS-171's Givens, run by their own steps until the job would be admitted: the Checks
        and the Dataset they register, and the job of "p1", "p2" and "p3", each contract holding
        what backs its strength, read by "n1" beside "ds-public"."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import job_reports as jr

        class Context:
            pass

        class Admitted(Exception):
            pass

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "registered", "reasons": []} for m in manifests]}

            def import_artifact(self, name, data):
                return {"digest": "0" * 64}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def ensure_applied(self, hold=False):
                self.complete_nodes()
                self.admitted = self.job_manifest()
                raise Admitted()

        w = self.w
        w.__class__ = Offline
        w._api = Api()
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        w.models, w.doubles = [], {}
        c = Context()
        c.world = w
        jr.job_of_three_edges(c, "j1")
        jr.also_reads_source(c, "j1", "ds-public")
        with self.assertRaises(Admitted):
            jr.report_read(c, "j1")
        for m in w._api.applied:
            self.assertValid(m)
        self.assertEqual(sorted((m["kind"], m["metadata"]["name"]) for m in w._api.applied),
                         [("Check", "chk-runs"), ("Check", "inv-nonempty"),
                          ("Dataset", "ds-public")])
        job = w.admitted
        self.assertValid(job)
        nodes = {n["name"]: n for n in job["spec"]["nodes"]}
        self.assertEqual(sorted(nodes), ["n1", "p1", "p2", "p3"])
        self.assertEqual(job["spec"]["result"], "n1")
        self.assertEqual(nodes["n1"]["inputs"], [{"from": "p1"}, {"from": "p2"}, {"from": "p3"},
                                                 {"dataset": "ds-public"}])
        self.assertEqual({n: nodes[n]["output"]["strength"] for n in ("p1", "p2", "p3")},
                         {"p1": "schema", "p2": "invariants", "p3": "executable"})
        for n in nodes.values():
            self.assertEqual((n["executes"], n["tools"]), ("program", []))

    def test_every_manifest_of_area_5_1(self):
        """Each scenario of area 5.1, its Givens and Whens applied by their own steps against an
        API that answers without drome: the three jobs that differ only in their names; the broken
        job, which the schema refuses for its budget alone, since its width and its edge are
        drome's rules; the job that names a tool without a version; a Job, a Policy, a Tool and a
        Check of the scheduling agent's; the job granting a tool its declarer may not use; and
        the jobs of a declarer, whose node reads a Dataset labelled each way and whose attempt
        submits a manifest of its own."""
        import copy
        import json
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import front_door as fd

        class Context:
            pass

        class Controlled(Endpoint):
            def control(self, name, body=None):
                return {}

        test = self

        class Api:
            def __init__(self):
                self.applied = []

            def build(self):
                return {"areas": ["2.5", "5.1"]}

            def apply(self, manifests):
                for m in manifests:
                    if m.get("kind") != "Job" or m["metadata"]["name"] != "broken":
                        test.assertValid(m)
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "admitted" if m["kind"] == "Job" else "registered",
                                     "job": "job-1", "reasons": []} for m in manifests]}

            def view(self, job=None, show="all", after=0):
                assert show == "log", show
                return {"records": [{"seq": 1, "kind": "admitted", "at": "t", "claim": "",
                                     "body": {"nodes": []}, "prev": "0", "hash": "h"}]}

            def import_artifact(self, name, data):
                return {"digest": "a" * 64}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def register_model(self, name):
                if name not in self.models:
                    self.models.append(name)
                self.doubles.setdefault(name, Controlled(f"http://127.0.0.1:{9700 + len(self.doubles)}/v1"))
                self.apply([self.model_manifest(name)])

            def register_tools(self, pairs):
                for tool, cls in pairs:
                    self.classes[tool] = cls
                    self.register_tool(tool)

            def declare(self, manifests):
                return self.api.apply(manifests)

            def member(self, user, kinds, tools):
                self.members[user] = {"kinds": kinds, "tools": tools}

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles = {}
            for name in ("probe-reads", "probe-acts"):
                w.doubles[name] = Controlled(f"mcp://127.0.0.1:{9500 + len(w.doubles)}/mcp")
            w.models, w.classes = [], {}
            c = Context()
            c.world = w
            return c, w

        # BS-172: only the names differ.
        c, w = fresh()
        fd.manifests_by_name(c, "j1", "j2", "j3")
        got = w.front["manifests"]
        self.assertEqual([m["metadata"]["name"] for m in got], ["j1", "j2", "j3"])
        for m in got:
            self.assertValid(m)
        bare = []
        for m in got:
            m = copy.deepcopy(m)
            del m["metadata"]["name"]
            bare.append(json.dumps(m, sort_keys=True))
        self.assertEqual(len(set(bare)), 1)

        # BS-173, BS-174: the schema refuses the budget and nothing else.
        c, w = fresh()
        fd.broken_job(w, "j1")
        job = w.front["manifest"]
        errors = list(self.v.iter_errors(job))
        self.assertEqual([list(e.path) for e in errors], [["spec", "budget", "costCapUsd"]],
                         [e.message for e in errors])
        nodes = {n["name"]: n for n in job["spec"]["nodes"]}
        self.assertEqual(sorted(nodes), ["f1", "n1", "n2"])
        self.assertEqual((nodes["n1"]["width"], nodes["f1"]["fuse"]["of"], job["spec"]["result"]),
                         (8, "n1", "f1"))
        self.assertEqual(nodes["n2"]["inputs"], [{"from": "ghost"}])
        self.assertNotIn("inputs", nodes["n1"])
        fixed = copy.deepcopy(job)
        fixed["spec"]["budget"]["costCapUsd"] = 1000
        self.assertValid(fixed)
        policy = w.policy_manifest()
        self.assertValid(policy)
        self.assertEqual(policy["spec"]["maxWidth"], 4)
        self.assertEqual(job["spec"]["policy"], policy["metadata"]["name"])

        # BS-176: the tool named without a version, then published again.
        c, w = fresh()
        fd.names_tool_without_version(c, "j1", "probe-reads", 1)
        fd.published_while_running(c, 2, "probe-reads", "j1")
        self.assertTrue(w.before_run)
        job = w.job_manifest()
        self.assertValid(job)
        self.assertEqual(job["spec"]["nodes"][0]["tools"], ["probe-reads"])
        w.settings.setdefault("probe-reads", {})["idempotencyKey"] = "supported"
        w.register_tool("probe-reads")
        self.assertEqual(w.versions["probe-reads"], 2)
        self.assertValid(w._api.applied[-1])

        # BS-175: a job that ends at once.
        c, w = fresh()
        fd.just_acknowledged(c, "j1")
        self.assertEqual(w.job_id, "job-1")

        # BS-177: each kind the scheduling agent submits.
        for kind in ("Job", "Policy", "Tool", "Check"):
            c, w = fresh()
            self.assertEqual(fd.manifest_of_kind(w, kind)["kind"], kind)
            self.assertValid(fd.manifest_of_kind(w, kind))

        # BS-178: a node granted a tool its declarer may not use.
        c, w = fresh()
        fd.may_use_only(c, "person-1", "probe-reads")
        self.assertEqual(w.members["person-1"], {"kinds": ["Job"], "tools": ["probe-reads"]})
        fd.submits_with_tool(c, "person-1", "j2", "probe-acts")
        job = w._api.applied[-1]
        self.assertEqual(job["spec"]["nodes"][0]["tools"], ["probe-reads", "probe-acts"])
        self.assertEqual(w.refusal_names, ["n1", "probe-acts", "person-1"])

        # BS-299: a declarer's job, whose node makes one call.
        c, w = fresh()
        fd.may_use_only(c, "person-1", "probe-reads")
        fd.has_submitted(c, "person-1", "j1", "n1", "probe-reads")
        w.complete_nodes()
        job = w.job_manifest()
        self.assertValid(job)
        self.assertEqual(w.declarer, "person-1")
        self.assertIn("report=run", job["spec"]["nodes"][0]["program"]["command"][-1])

        # BS-303: its attempt asks the front door, after reading either Dataset.
        for reads in ("trusted", "untrusted"):
            for submission in ("job", "reapply"):
                c, w = fresh()
                fd.has_submitted(c, "person-1", "j1", "n1", "probe-reads")
                if reads == "trusted":
                    fd.reads_trusted(c, "n1")
                else:
                    fd.source(w, "ds-untrusted", {"confidentiality": {"level": "public"}, "use": [],
                                                  "integrity": "untrusted"}, "n1")
                w.ensure_applied = lambda hold=False: None
                w.settle = lambda: None
                w.wait_reports = lambda what, pick: [{"result": "HTTP/1.1 403 Forbidden\n\n{}"}]
                if submission == "job":
                    fd.attempt_submits_job(c, "a1")
                else:
                    fd.attempt_reapplies(c, "a1", "j1")
                with self.subTest(reads=reads, submission=submission):
                    body = w.front["body"]
                    self.assertValid(body)
                    self.assertEqual(body["metadata"]["name"],
                                     "j-by-a1" if submission == "job" else "j1")
                    self.assertEqual(w.front["application"]["status"], 403)
                    self.assertValid(w.job_manifest())
                    self.assertEqual(w.job_manifest()["spec"]["nodes"][0]["inputs"],
                                     [{"dataset": "ds-trusted" if reads == "trusted"
                                       else "ds-untrusted"}])
                    script = w.node_spec("n1")["program"]["script"]
                    self.assertIn("/v1/apply", script)
                    self.assertIn("/v1/artifacts/" + "a" * 64, script)
                for m in w._api.applied:
                    self.assertValid(m)

    def test_every_manifest_of_area_5_2(self):
        """Area 5.2's policies and jobs, built by support/policies.py as its steps do, against an
        API that answers without drome: the three policies that relax a rule of the base policy,
        which the schema accepts and drome refuses; the owner's policy at each mode, with and
        without one, and at its limits both before and after a change; the project's policy; the
        job that holds an attempt, with and without a node that churns; and the job whose image
        is the registry's."""
        from support import policies as pl

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "registered", "reasons": []} for m in manifests]}

        class Stub(Endpoint):
            def __init__(self, endpoint, port):
                super().__init__(endpoint)
                self.port = port
                self.host = f"127.0.0.1:{port}"
                self.ref = f"{self.host}/{pl.REPOSITORY}:tag"
                self.digest = "sha256:" + "0" * 64

            def control(self, *args, **kwargs):
                return {}

        class Offline(World):
            @property
            def api(self):
                return self._api

        w = self.w
        w.__class__ = Offline
        w._api = Api()
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        w.doubles["probe-gate"] = Stub("mcp://127.0.0.1:9300/mcp", 9300)
        w.classes["probe-gate"] = "reads"
        w.models, restarts = [], []
        original = (pl.restart, pl.control.registry)
        pl.restart = lambda w, extra=(), env=None: restarts.append(list(extra))
        pl.control.registry = lambda root, repo, tag, marker: Stub("", 9400)
        self.addCleanup(lambda: setattr(pl, "restart", original[0]))
        self.addCleanup(lambda: setattr(pl.control, "registry", original[1]))

        for relax in pl.RELAX:
            with self.subTest(relax=relax):
                manifest, field, rule = pl.relaxing(w, relax)
                self.assertValid(manifest)
                self.assertEqual(list(manifest["spec"]["baseRules"]), [field.split(".")[1]])
                self.assertTrue(rule.startswith("FS-"))
        for churning, mode in itertools.product([False, True], ["follow", "pinned", None]):
            with self.subTest(churning=churning, mode=mode):
                w.layers.clear()
                w.policy, w.policy_version, w.job_name = None, 0, None
                w.extra_nodes.clear()
                w.node = {}
                pl.holding_job(w, "j1", churning=churning)
                if mode:
                    w.policy["mode"] = mode
                w.complete_nodes()
                self.assertValid(w.policy_manifest())
                pl.change_limits(w, list(pl.LIMITS))
                self.assertEqual(w.policy_version, 2)
                self.assertEqual(w.policy["maxWidth"], 5)
                job = w.job_manifest()
                self.assertValid(job)
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                self.assertEqual(sorted(nodes), ["n1", "n2"] if churning else ["n1"])
                self.assertIn("probe-gate", nodes["n1"]["tools"])
                self.assertEqual("checkpoint" in nodes["n1"], not churning)
                self.assertEqual(w.policy.get("mode"), mode)
        w.layers.clear()
        w.policy, w.policy_version, w.job_name, w.job_id = None, 0, None, None
        w.extra_nodes.clear()
        w.node = {}
        pl.holding_job(w, "j1")
        pl.set_project(w, {"mode": "pinned", pl.PROJECT_LIMIT[0]: pl.PROJECT_LIMIT[1]})
        pl.change_project(w, pl.PROJECT_LIMIT[0], pl.PROJECT_LIMIT[2])
        self.assertEqual(restarts, [["--project-policy", "project-policy-j1"]])
        self.assertEqual(pl.project_version(w), "project-policy-j1@2")
        w.layers.clear()
        w.policy, w.policy_version, w.job_name = None, 0, None
        w.extra_nodes.clear()
        w.node = {}
        reg = pl.fetching_job(w, "j1")
        self.assertEqual(restarts[-1], ["--insecure-registry", reg.host])
        w.complete_nodes()
        self.assertValid(w.policy_manifest())
        job = w.job_manifest()
        self.assertValid(job)
        self.assertEqual(job["spec"]["nodes"][0]["program"]["image"], reg.ref)
        for m in w._api.applied:
            self.assertValid(m)

    def test_every_job_of_area_5_5(self):
        """Area 5.5's job j1, built by support/reapply.py as its steps build it, in each shape a
        scenario gives it and in the declarations a re-application sends: the three nodes; the
        running node reading the finished one; the finished node an effect node, with a producer
        and a compensation, or the node that creates; the running node in the middle of an act; the
        nodes a declaration removes or adds; and the finished node reading a later one. Every
        program's script is read by the shell without running it."""
        import subprocess
        from support import reapply as rp

        w = self.w
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        w.doubles["probe-gate"] = Endpoint("mcp://127.0.0.1:9300/mcp")
        w.classes["probe-gate"] = "reads"
        w.classes["probe-restore"] = "acts"
        w.doubles["probe-restore"] = Endpoint("mcp://127.0.0.1:9200/mcp")

        def check(**flags):
            w.reapply.clear()
            w.growth.clear()
            w.before_apply.clear()
            r = rp.state(w)
            r.update(flags)
            rp.declare(w)
            w.complete_nodes = lambda: None
            job = w.job_manifest()
            self.assertValid(job)
            nodes = {n["name"]: n for n in job["spec"]["nodes"]}
            for n in nodes.values():
                if n["executes"] == "program":
                    script = n["program"]["command"][-1]
                    done = subprocess.run(["sh", "-n", "-c", script], capture_output=True, text=True)
                    self.assertEqual(done.returncode, 0, done.stderr)
            return job, nodes

        job, nodes = check()
        self.assertEqual(sorted(nodes), ["n1", "n2", "n3"])
        self.assertEqual(job["spec"]["result"], "n1")
        self.assertNotIn("inputs", nodes["n2"])
        self.assertEqual(nodes["n3"]["inputs"], [{"from": "n2"}])
        self.assertEqual(nodes["n1"]["executes"], "agent")
        self.assertTrue(nodes["n1"]["task"].endswith("Version 1."))
        self.assertEqual(nodes["n2"]["tools"], ["probe-reads", "probe-gate"])
        self.assertIn("report=ran", nodes["n2"]["program"]["command"][-1])

        job, nodes = check(reads_f=True)
        self.assertEqual(nodes["n2"]["inputs"], [{"from": "n1"}])
        self.assertIn("/v1/attempt", nodes["n2"]["program"]["command"][-1])

        # The same job, after a re-application changes every node.
        rp.bump(w, "n1", "n2", "n3")
        rp.declare(w)
        again = {n["name"]: n for n in w.job_manifest()["spec"]["nodes"]}
        self.assertTrue(again["n1"]["task"].endswith("Version 2."))
        self.assertNotEqual(again["n2"]["program"]["command"], nodes["n2"]["program"]["command"])
        self.assertNotEqual(again["n3"]["program"]["command"], nodes["n3"]["program"]["command"])
        self.assertValid(w.job_manifest())

        job, nodes = check(effect=True, alias="c1")
        self.assertEqual(nodes["n1"]["tools"], ["probe-acts"])
        self.assertEqual(nodes["n1"]["kind"] if "kind" in nodes["n1"] else "effect", "effect")
        job, nodes = check(effect=True, alias="c1", compensation=True, producer=True)
        self.assertEqual(sorted(nodes), ["n1", "n2", "n3", "p1"])
        self.assertEqual(nodes["n1"]["inputs"], [{"from": "p1"}])
        self.assertEqual(w.calls["c1"].target, "probe-acts")

        job, nodes = check(creates=True)
        self.assertEqual(nodes["n1"]["grows"], {"maxNodes": 3, "maxDepth": 2})
        self.assertEqual(sorted(nodes), ["n1", "n2", "n3"])

        job, nodes = check(creates=True, mid_act=True)
        self.assertEqual(nodes["n2"]["executes"], "agent")
        self.assertEqual(nodes["n2"]["tools"], ["probe-acts"])
        self.assertEqual(nodes["n3"]["inputs"], [{"from": "n2"}])
        job, nodes = check(creates=True, mid_act=True, drop={"n2", "n3"})
        self.assertEqual(sorted(nodes), ["n1"])

        job, nodes = check(f_reads_s=True)
        self.assertEqual(nodes["n1"]["inputs"], [{"from": "n3"}])

        job, nodes = check(reads_f=True, drop={"n3"}, add=True)
        self.assertEqual(sorted(nodes), ["n1", "n2", "n4"])

        # A contract of two checks, then of one; and a result other than the first node.
        w.reapply.clear()
        rp.state(w)["two_checks"] = True
        rp.declare(w)
        from support import acceptance as ac
        ac.set_check(w, rp.CHECK_B, ac.exits(0), measured=True)
        ac.declare(w, checks=["chk-accept", rp.CHECK_B])
        self.assertEqual(w.job_manifest()["spec"]["accepts"]["checks"], ["chk-accept", "chk-b"])
        w.contract.update(accepts={"checks": ["chk-accept"]}, result="n2")
        job = w.job_manifest()
        self.assertValid(job)
        self.assertEqual((job["spec"]["accepts"]["checks"], job["spec"]["result"]),
                         (["chk-accept"], "n2"))
        for m in (w.check_manifest(c) for c in w.checks):
            self.assertValid(m)

    def test_every_manifest_of_area_5_6(self):
        """Each Given of area 5.6, applied by its own step against an API that answers without
        drome: j1, the agent node on tm that is discharged; the same reading a public Dataset
        under a contract of a measured check and an unvalidated one; the same reading a Dataset
        private to a principal under a policy listing its readers; and j2, the job of two checks
        that runs out of budget."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import receipts as rs

        class Context:
            pass

        class Controlled(Endpoint):
            def control(self, name, body=None):
                return {}

        test = self

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "registered", "reasons": []} for m in manifests]}

            def import_artifact(self, name, data):
                return {"digest": "a" * 64}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def register_model(self, name):
                if name not in self.models:
                    self.models.append(name)
                self.doubles.setdefault(name, Controlled("http://127.0.0.1:9701/v1"))
                self.apply([self.model_manifest(name)])

            def declare(self, manifests):
                return self.api.apply(manifests)

            def member(self, user, kinds, tools):
                self.members[user] = {"kinds": kinds, "tools": tools}

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles, w.models = {}, []
            w.job_name, w.node_name = "j1", "n1"
            c = Context()
            c.world = w
            return c, w

        def job_of(w):
            w.complete_nodes()
            job = w.job_manifest()
            self.assertValid(job)
            for m in (w.check_manifest(n) for n in w.checks):
                self.assertValid(m)
            return job, {n["name"]: n for n in job["spec"]["nodes"]}

        c, w = fresh()
        rs.is_discharged(c, "j1")
        job, nodes = job_of(w)
        self.assertEqual(sorted(nodes), ["n1"])
        self.assertEqual((nodes["n1"]["model"], job["spec"]["result"]), ("tm", "n1"))
        self.assertEqual(job["spec"]["accepts"], {"checks": ["chk-accept"]})

        c, w = fresh()
        rs.is_discharged(c, "j1")
        rs.lineage_unchecked(c, "j1", "ds-public")
        job, nodes = job_of(w)
        self.assertEqual(nodes["n1"]["inputs"], [{"dataset": "ds-public"}])
        self.assertEqual(job["spec"]["accepts"], {"checks": ["chk-accept", "chk-unvalidated"]})
        self.assertEqual(w.check_specs["chk-unvalidated"], {})

        c, w = fresh()
        rs.is_discharged(c, "j1")
        rs.result_private(c, "j1", "p-4711")
        job, nodes = job_of(w)
        self.assertEqual(nodes["n1"]["inputs"], [{"dataset": "ds-private"}])
        policy = w.policy_manifest()
        self.assertValid(policy)
        self.assertEqual(policy["spec"]["readers"], [{"principal": "p-4711", "people": ["person-1"]}])
        self.assertEqual(job["spec"]["policy"], policy["metadata"]["name"])
        self.assertIn("person-2", w.members)

        c, w = fresh()
        rs.is_discharged(c, "j1")
        rs.is_abandoned(c, "j2")
        job, nodes = job_of(w)
        self.assertEqual(job["metadata"]["name"], "j2")
        self.assertEqual(job["spec"]["accepts"], {"checks": ["chk-a", "chk-b"]})
        self.assertEqual(job["spec"]["budget"]["costCapUsd"], 1.0)

    def test_every_manifest_of_area_5_7(self):
        """The jobs of area 5.7, built by the steps of test/steps/reports.py against an API that
        answers without drome: j1 of BS-206, two programs and a program that blocks on a question
        read by an agent making three requests; j1 of BS-207, two programs handing over 1 MiB read
        by an agent, under a policy listing approvers and question deadlines; and the agent of
        BS-208 that blocks twice. What runs against drome (the answers, the subscription) is not
        built here."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import reports as rs
        from support import programs
        from support import reports as rp

        class Context:
            pass

        class Controlled(Endpoint):
            def control(self, name, body=None):
                return {}

        test = self

        class Api:
            def apply(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "registered", "reasons": []} for m in manifests]}

            def import_artifact(self, name, data):
                return {"digest": "a" * 64}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def register_model(self, name):
                if name not in self.models:
                    self.models.append(name)
                self.doubles.setdefault(name, Controlled("http://127.0.0.1:9701/v1"))
                self.apply([self.model_manifest(name)])

            def declare(self, manifests):
                return self.api.apply(manifests)

            def member(self, user, kinds, tools):
                self.members[user] = {"kinds": kinds, "tools": tools}

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.built = {"2.5", "4.2", "4.3", "4.4"}
            w.doubles, w.models = {}, []
            w.job_name, w.node_name = "j1", "n1"
            c = Context()
            c.world = w
            return c, w

        def job_of(w):
            w.complete_nodes()
            job = w.job_manifest()
            self.assertValid(job)
            return job, {n["name"]: n for n in job["spec"]["nodes"]}

        c, w = fresh()
        rp.completed_job(w, "j1", programs.blocks_until_answered("q1", "ANSWERED-x", rp.WHY, ends=True))
        job, nodes = job_of(w)
        self.assertEqual(sorted(nodes), ["n1", "p1", "q1"])
        self.assertEqual([i["from"] for i in nodes["n1"]["inputs"]], ["p1", "q1"])
        policy = w.policy_manifest()
        self.assertValid(policy)
        self.assertEqual(policy["spec"]["approvers"], ["person-1"])
        self.assertEqual(w.prices["tm"], rp.PRICE)

        c, w = fresh()
        rs.outputs_are_large(c, "j1", 1048576)
        rs.not_allowed(c, "sa", "p-4711")
        job, nodes = job_of(w)
        self.assertEqual(sorted(nodes), ["n1", "p1", "p2"])
        self.assertEqual(nodes["n1"]["model"], "tm")
        policy = w.policy_manifest()
        self.assertValid(policy)
        self.assertEqual(policy["spec"]["approvers"], ["person-1", "person-2"])
        self.assertIn("sa", w.members)
        self.assertEqual(len(w.emitted["p1"]), 1048576)

        c, w = fresh()
        rs.agent(w)
        w.script = [rp.fail_step(), rp.fail_step()]
        rp.question_policy(w, ["person-1"])
        job, nodes = job_of(w)
        self.assertEqual(sorted(nodes), ["n1"])
        self.assertValid(w.policy_manifest())

    def test_every_manifest_of_area_5_8(self):
        """The Schedules of area 5.8, built by support/schedules.py against an API that answers
        without drome: each of the four jobs a firing may admit, with each overlap policy, a
        missed-firing window and a period cap, beside the Schedule with no time zone, which the
        schema refuses as drome must."""
        from support import programs
        from support import schedules as sch

        class Controlled(Endpoint):
            def control(self, name, body=None):
                return {}

        test = self

        class Api:
            def apply(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "registered", "reasons": []} for m in manifests]}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def register_model(self, name):
                if name not in self.models:
                    self.models.append(name)
                self.doubles.setdefault(name, Controlled("http://127.0.0.1:9701/v1"))
                self.apply([self.model_manifest(name)])

            def declare(self, manifests):
                return self.api.apply(manifests)

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.built = {"2.5", "4.2", "4.3", "4.4"}
            w.doubles = {t: Controlled(f"mcp://127.0.0.1:{9800 + i}/mcp")
                         for i, t in enumerate((sch.TOOL, programs.GATE))}
            w.classes = {sch.TOOL: "reads", programs.GATE: "reads"}
            w.models = []
            return w

        for node, overlap, missed, cap in itertools.product(
                sch.NODES, [None, "skip", "queue", "replace"],
                [None, {"runLatest": True, "withinSeconds": 24 * 3600}],
                [(sch.UNLIMITED[0], sch.UNLIMITED[1]), (sch.CAP, sch.PERIOD)]):
            with self.subTest(node=node, overlap=overlap, missed=missed, cap=cap):
                w = fresh()
                st = sch.sched(w, sch.SCHEDULE)
                st.update(node=node, overlap=overlap, missed=missed, cap=cap[0], period=cap[1])
                sch.install(w, sch.SCHEDULE)
                m = sch.manifest(w, sch.SCHEDULE)
                self.assertValid(m)
                self.assertEqual(m["spec"]["trigger"], {"cron": "0 7 * * 1", "timeZone": "UTC"})
                self.assertEqual(m["spec"].get("overlap"), overlap)
                self.assertEqual(m["spec"]["job"]["nodes"][0]["name"], sch.NODE)
                self.assertEqual(m["spec"]["job"]["result"], sch.NODE)
        # The job of each node, as a firing admits it.
        for node, tools, executes in [("quick", [], "program"), ("hold", [programs.GATE], "program"),
                                      ("agent", [], "agent"), ("tool", [sch.TOOL], "agent")]:
            with self.subTest(node=node):
                w = fresh()
                sch.sched(w, sch.SCHEDULE)["node"] = node
                sch.install(w, sch.SCHEDULE)
                entry = sch.manifest(w, sch.SCHEDULE)["spec"]["job"]["nodes"][0]
                self.assertEqual((entry["executes"], entry["tools"]), (executes, tools))
        w = fresh()
        sch.sched(w, sch.SCHEDULE)["node"] = "agent"
        sch.install(w, sch.SCHEDULE)
        from support import budget as bd
        self.assertAlmostEqual(w.prices["tm"]["inputPerMTok"] * bd.USAGE_TOKENS / 1e6, sch.COST)
        # A new version of the schedule is a version more.
        w = fresh()
        st = sch.sched(w, sch.OTHER)
        st["by"], st["version"] = "sa", 1
        self.assertEqual(sch.manifest(w, sch.OTHER)["metadata"]["version"], 2)
        # No time zone: the schema refuses, naming the field, and the same with one is valid.
        w = fresh()
        sch.install(w, sch.SCHEDULE)
        refused = sch.manifest(w, sch.SCHEDULE, None)
        self.assertNotIn("timeZone", refused["spec"]["trigger"])
        errors = list(self.v.iter_errors(refused))
        self.assertTrue(errors)
        self.assertIn("timeZone", " ".join(e.message for e in errors))
        self.assertValid(sch.manifest(w, sch.SCHEDULE, "UTC"))

    def test_every_manifest_of_areas_5_11_and_5_12(self):
        """Areas 5.11's and 5.12's manifests, built by support/views.py and support/schedules.py:
        j2, one program polling the gate; j3, n1 polling the gate and n2 reading its output, the
        result; s3, the owner's manual Schedule, whose trigger is `manual` alone; s1's version 2,
        the one a cancelled name refuses (BS-433); and s2's version 2, declared by sa (BS-436)."""
        from support import programs
        from support import schedules as sch
        from support import views as vw
        w = self.w
        w.classes[programs.GATE] = "reads"
        w.doubles[programs.GATE] = Endpoint("mcp://127.0.0.1:9201/mcp")
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        job = vw.running_doc(w, "j2")
        self.assertValid(job)
        self.assertEqual([n["name"] for n in job["spec"]["nodes"]], [vw.RUNNING_JOB_NODE])
        self.assertEqual(job["spec"]["nodes"][0]["tools"], [programs.GATE])
        job = vw.sequential_doc(w, "j3", "n1", "n2")
        self.assertValid(job)
        nodes = {n["name"]: n for n in job["spec"]["nodes"]}
        self.assertEqual(sorted(nodes), ["n1", "n2"])
        self.assertEqual(nodes["n2"]["inputs"], [{"from": "n1"}])
        self.assertEqual(job["spec"]["result"], "n2")
        w.sched = None
        st = sch.sched(w, sch.MANUAL)
        m = sch.manifest(w, sch.MANUAL)
        self.assertValid(m)
        self.assertEqual(m["spec"]["trigger"], {"manual": True})
        self.assertEqual((st["by"], m["metadata"]["version"]), ("owner", 1))
        for name, by in ((sch.SCHEDULE, "owner"), (sch.OTHER, "sa")):
            with self.subTest(schedule=name):
                st = sch.sched(w, name)
                st["by"], st["version"] = by, 1
                st["cap"] += 1.0
                m = sch.manifest(w, name)
                self.assertValid(m)
                self.assertEqual(m["metadata"]["version"], 2)
                self.assertEqual(m["spec"]["trigger"], {"cron": sch.CRON, "timeZone": sch.ZONE})
        with self.assertRaises(AssertionError):
            sch.sched(w, "s4")

    def test_every_manifest_of_areas_5_13_and_5_14(self):
        """Areas 5.13's and 5.14's manifests, built by support/finished.py and
        support/suspensions.py: s5, whose job the schema refuses as declared and takes once
        drome's defaults complete it (area 8.3), with a budget, and refuses even completed, naming
        `budget`, without one; the Role `default` declaring c1's output contract alone; j4 failed
        by tm, abandoned at its deadline, or cancelled while it holds at the gate; and j1 steered
        by the gate, or asking at once with its own question deadline, under a policy naming the
        owner its approver."""
        from support import defaults as df
        from support import finished as fn
        from support import programs
        from support import suspensions as sp

        class Controlled(Endpoint):
            def control(self, name, body=None):
                return {}

        owner = self.w.me()

        def fresh(job="j1"):
            self.setUp()
            w = self.w
            w.channel = "base-notify"
            w.classes[programs.GATE] = "reads"
            w.doubles[programs.GATE] = Controlled("mcp://127.0.0.1:9201/mcp")
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.job_name, w.node_name = job, "n1"
            return w

        def fields(errors):
            return sorted({e.message for e in errors})

        for budget in (True, False):
            with self.subTest(s5_budget=budget):
                m = fn.manifest(budget)
                self.assertEqual(m["spec"]["trigger"], {"manual": True})
                node = m["spec"]["job"]["nodes"][0]
                self.assertEqual(sorted(node), ["executes", "model", "name", "task"])
                self.assertEqual(node["model"], "tm")
                self.assertEqual(sorted(m["spec"]["job"]), ["budget", "nodes"] if budget else ["nodes"])
                self.assertTrue(list(self.v.iter_errors(m)), "the schema takes s5's job as declared")
                job = {"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": "j-of-s5", "version": 1},
                       "spec": m["spec"]["job"]}
                done = dict(m, spec=dict(m["spec"], job=df.completed(job, owner)["spec"]))
                if budget:
                    self.assertValid(done)
                    self.assertEqual(done["spec"]["job"]["accepts"], df.ACCEPTS)
                    self.assertEqual(done["spec"]["job"]["nodes"][0]["output"], df.OUTPUT)
                else:
                    self.assertEqual(fields(self.v.iter_errors(done)), ["'budget' is a required property"])
                    self.assertEqual([list(e.path) for e in self.v.iter_errors(done)], [["spec", "job"]])
                digest = fn.spec_digest(m)
                self.assertTrue(digest.startswith("sha256:") and len(digest) == 71)
                self.assertEqual(fn.bare(digest), digest[7:])
                self.assertEqual(digest, fn.spec_digest(fn.manifest(budget)))
        role = df.manifest("Role", "shared", 1, fn.role_output_spec("c1"))
        self.assertValid(role)
        self.assertEqual(sorted(role["spec"]), ["description", "output"])

        for how in ("failed", "abandoned", "cancelled"):
            with self.subTest(j4=how):
                w = fresh("j4")
                fn.describe_j4(w, how)
                w.complete_nodes()
                job = w.job_manifest()
                self.assertValid(job)
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                if how == "failed":
                    self.assertEqual((nodes["n1"]["executes"], nodes["n1"]["model"]), ("agent", fn.FAILING_MODEL))
                    self.assertIn((fn.FAILING_MODEL, "fault", {"fault": "404", "every": True}), w.model_setup)
                else:
                    self.assertEqual(nodes["n1"]["executes"], "program")
                    self.assertIn(programs.GATE, nodes["n1"]["tools"])
                if how == "abandoned":
                    self.assertEqual(job["spec"]["budget"]["deadlineSeconds"], fn.DEADLINE)
                    self.assertEqual((nodes["n2"]["inputs"], job["spec"]["result"]), ([{"from": "n1"}], "n2"))

        w = fresh()
        sp.steered_job(w)
        w.complete_nodes()
        job = w.job_manifest()
        self.assertValid(job)
        n1 = job["spec"]["nodes"][0]
        self.assertEqual(n1["recovery"], {"transient": {"retries": 1, "backoffSeconds": 0}})
        self.assertEqual(n1["tools"], [programs.REPORTER, programs.GATE])
        for token in (programs.GATE_FAIL, sp.GATE_ASK, programs.GATE_WAIT, w.marker("M-ANSWER")):
            self.assertIn(token, json.dumps(n1["program"]))
        policy = w.policy_manifest()
        self.assertValid(policy)
        self.assertEqual(policy["spec"]["approvers"], [owner])

        w = fresh()
        sp.asking_job(w, 600, "fail")
        w.complete_nodes()
        job = w.job_manifest()
        self.assertValid(job)
        self.assertEqual(job["spec"]["nodes"][0]["questions"], {"deadlineSeconds": 600, "onExpiry": "fail"})
        self.assertValid(w.policy_manifest())

    def test_the_report_is_recomputed_from_the_log(self):
        """support/reports.py's reading of a log: the split of spend within an attempt, the
        compute of a program node, the checks, and the union of the intervals questions to
        people were open."""
        from support import reports as rp
        from support.records import Log

        def at(s):
            return "2026-10-05T00:00:%06.3fZ" % s

        records = [
            {"seq": 1, "kind": "attempt-started", "at": at(1), "body": {"attempt": "a1", "node": "p1"}},
            {"seq": 2, "kind": "attempt-ended", "at": at(4), "body": {"attempt": "a1", "outcome": "success"}},
            {"seq": 3, "kind": "attempt-started", "at": at(4), "body": {"attempt": "a2", "node": "n1"}},
            {"seq": 4, "kind": "intent", "at": at(5), "body": {"call": "c1", "attempt": "a2", "target": {"kind": "model"}}},
            {"seq": 5, "kind": "settlement", "at": at(5), "body": {"call": "c1", "tokensIn": 100, "tokensOut": 20, "costUsd": 1}},
            {"seq": 6, "kind": "intent", "at": at(6), "body": {"call": "c2", "attempt": "a2", "target": {"kind": "model"}}},
            {"seq": 7, "kind": "settlement", "at": at(6), "body": {"call": "c2", "tokensIn": 150, "tokensOut": 10, "costUsd": 1}},
            {"seq": 8, "kind": "intent", "at": at(7), "body": {"call": "c3", "attempt": "a2", "target": {"kind": "model"}}},
            {"seq": 9, "kind": "settlement", "at": at(7), "body": {"call": "c3", "tokensIn": 400, "tokensOut": 0, "costUsd": 1}},
        ]
        log = Log(records)
        price = {"inputPerMTok": 1e6, "outputPerMTok": 2e6}
        got = rp.expected_split(log, price)
        # request 2 re-reads min(150, 120) = 120 and has 30 fresh; request 3 min(400, 160) = 160
        self.assertEqual((got["rereadUsd"], got["freshUsd"], got["outputUsd"]), (280, 100 + 30 + 240, 60))
        self.assertEqual((got["tokensIn"], got["tokensOut"]), (650, 30))
        self.assertEqual(rp.expected_compute(log, ["p1"]), {"p1": 3.0})
        self.assertEqual(rp.union_seconds([(0, 10), (5, 12), (20, 25), (21, 22)]), 17)

    def test_a_policy_names_the_base_channel_once_drome_has_one(self):
        """The closed areas' policies: with a channel, it is named unless the scenario named its
        own or none; without one, the policy is what it was."""
        w = self.w
        w.policy = {"approvers": ["ta"]}
        self.assertNotIn("notify", w.policy_manifest()["spec"])
        w.channel = "base-notify"
        self.assertEqual(w.policy_manifest()["spec"]["notify"], "base-notify")
        w.policy["notify"] = "probe-notify"
        self.assertEqual(w.policy_manifest()["spec"]["notify"], "probe-notify")
        w.policy["notify"] = None
        spec = w.policy_manifest()["spec"]
        self.assertNotIn("notify", spec)
        self.assertValid(w.policy_manifest())

    # --- area 1.6

    def test_every_model_of_area_1_6(self):
        """The test models of BS-347 and BS-348, each asking its endpoint for the model the scenario
        gives it, and BS-349's m1 with an endpoint and that model, built by the steps of
        test/steps/models.py; and m1 with an endpoint and no model, which the schema refuses as drome
        must (FS-415)."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import models as md

        test = self

        class Context:
            pass

        class Api:
            def __init__(self):
                self.applied = []

            def build(self):
                return {"areas": ["2.5"]}

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"], "outcome": "registered",
                                     "reasons": []} for m in manifests]}

        class Offline(World):
            @property
            def api(self):
                return self._api

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            for i, name in enumerate(("tm", "tj", "m1")):
                w.doubles[name] = Endpoint(f"http://127.0.0.1:{9600 + i}/v1")
            w.models = []
            c = Context()
            c.world = w
            return c, w

        def last(w):
            return w._api.applied[-1]

        for model, asked in [("tm", "gemma4:e2b-text"), ("tm", "openai/gpt-oss-20b"),
                             ("tm", "qwen/qwen3.8-27b:free"), ("tj", "judge/ranker:v2")]:
            with self.subTest(model=model, asked=asked):
                c, w = fresh()
                md.test_model_asking_for(c, model, asked)
                m = last(w)
                self.assertValid(m)
                self.assertEqual((m["metadata"]["name"], m["spec"]["model"]), (model, asked))
        with self.subTest(m1="gemma4:e2b-text"):
            c, w = fresh()
            md.model_with_model(c, "m1", "gemma4:e2b-text")
            m = last(w)
            self.assertValid(m)
            self.assertEqual(m["spec"]["model"], "gemma4:e2b-text")
        with self.subTest(m1="no model"):
            c, w = fresh()
            md.model_with_no_model(c, "m1")
            m = last(w)
            self.assertIn("endpoint", m["spec"])
            self.assertNotIn("model", m["spec"])
            errors = list(self.v.iter_errors(m))
            test.assertTrue(errors)
            self.assertTrue(any(e.validator == "required" and "model" in e.message and list(e.path) == ["spec"]
                                for e in errors), [e.message for e in errors])

    def test_a_model_asks_for_its_name_once_drome_builds_1_6(self):
        """Against a drome, a test model declares `model` only once its build lists 1.6, since
        before then drome refuses the field; a model a scenario gives its own `model` declares it
        whatever drome builds (ARCHITECTURE.md, "drome's API, from area 1.6")."""
        from support.client import Api

        class Built(Api):
            def __init__(self, areas):
                self.areas = areas

            def build(self):
                return {"areas": self.areas}

        class Offline(World):
            @property
            def api(self):
                return self._api

        for areas, want in [(["1.5"], None), (["1.5", "1.6"], "tm")]:
            with self.subTest(areas=areas):
                self.setUp()
                w = self.w
                w.__class__ = Offline
                w._api, w.built = Built(areas), None
                self.assertEqual(w.model_manifest("tm")["spec"].get("model"), want)
                w.asked["tm"] = "gemma4:e2b-text"
                self.assertEqual(w.model_manifest("tm")["spec"].get("model"), "gemma4:e2b-text")

    def test_an_agent_with_a_checkpoint_is_refused_by_the_schema_too(self):
        """BS-69: what FS-115 has drome reject, SCHEMA.yaml refuses as well."""
        self.w.node = {"kind": "derivation", "tools": ["probe-reads"], "model": "tm",
                       "checkpoint": "state.json"}
        job = self.w.job_manifest()
        self.assertEqual(job["spec"]["nodes"][0]["checkpoint"], "state.json")
        self.assertTrue(list(self.v.iter_errors(job)))

    def test_a_job_the_schema_refuses_is_caught(self):
        """The check can fail: a node without the task the schema requires of an agent."""
        self.w.node = {"kind": "derivation", "tools": ["probe-reads"], "model": None}
        job = self.w.job_manifest()
        del job["spec"]["nodes"][0]["task"]
        self.assertTrue(list(self.v.iter_errors(job)))

    def test_every_manifest_of_area_8_3(self):
        """Area 8.3's declarations, built by support/defaults.py: the Policies `default` of BS-359
        and its jobs of `pa` and `pb`, a width of 2 and its fuse; the Template and the Role
        `default`; the jobs of BS-360 to BS-362, each validated as admission completes it once 8.3
        is built ("Completed first, then checked"), and refused by the schema as submitted, as a
        drome before 8.3 refuses them; BS-362's job without a budget, which the schema refuses even
        completed, naming `budget`; BS-363's job of a program checked by each built-in; the Project
        `drome` and the Check `nonempty` of the project `drome`, which the schema takes and drome
        must refuse for their name; and BS-365's jobs."""
        from support import defaults as df
        w = self.w
        w.channel = "base-notify"
        owner = w.me()

        def fields(errors):
            return sorted({e.message for e in errors})

        for width in (1, 2):
            policy = df.manifest("Policy", "pa", 1, df.policy_spec(w, width))
            self.assertValid(policy)
            self.assertEqual(policy["spec"], {"maxWidth": width, "notify": "base-notify"})
        for project in ("pa", "pb"):
            with self.subTest(job=project):
                job = df.wide_job(w, f"j-{project}", project)
                self.assertValid(job)
                self.assertNotIn("policy", job["spec"])
                self.assertEqual(job["metadata"]["project"], project)
                nodes = {n["name"]: n for n in job["spec"]["nodes"]}
                self.assertEqual((nodes["n1"]["width"], nodes["n1"]["executes"]), (2, "program"))
                self.assertEqual(nodes["f1"]["fuse"], {"of": "n1", "mode": "firstPass",
                                                       "checks": [df.FUSE_CHECK]})
                self.assertEqual(job["spec"]["result"], "f1")

        template = df.template_spec("c1", 0.5, 600)
        role = df.role_spec("tm", "c1")
        self.assertValid(df.manifest("Template", "shared", 1, template))
        self.assertValid(df.manifest("Role", "shared", 1, role))
        self.assertNotIn("instructions", role)
        self.assertNotIn("nodes", template["job"])

        bs360 = df.nodes_and_result(w)
        self.assertEqual(sorted(bs360["spec"]), ["nodes", "result"])
        made = df.completed(bs360, owner, template=template)
        self.assertValid(made)
        self.assertEqual((made["spec"]["accepts"], made["spec"]["budget"]),
                         ({"checks": ["c1"]}, {"costCapUsd": 0.5, "deadlineSeconds": 600}))
        self.assertEqual(made["spec"]["nodes"], bs360["spec"]["nodes"])

        bs361 = df.task_only(w)
        self.assertEqual(sorted(bs361["spec"]["nodes"][0]), ["executes", "name", "task"])
        made = df.completed(bs361, owner, role=role)
        self.assertValid(made)
        node = made["spec"]["nodes"][0]
        self.assertEqual((node["model"], node["output"], node["instructions"]),
                         ("tm", role["output"], df.INSTRUCTIONS))
        self.assertEqual((made["spec"]["accepts"], made["spec"]["result"]), (df.ACCEPTS, "n1"))

        bs362 = df.model_and_task(w, budget=True)
        self.assertEqual(sorted(bs362["spec"]["nodes"][0]), ["executes", "model", "name", "task"])
        made = df.completed(bs362, owner)
        self.assertValid(made)
        node = made["spec"]["nodes"][0]
        self.assertEqual((node["instructions"], node["output"]), (df.INSTRUCTIONS, df.OUTPUT))
        no_budget = df.completed(df.model_and_task(w, budget=False), owner)
        self.assertEqual(fields(self.v.iter_errors(no_budget)), ["'budget' is a required property"])

        for submitted in (bs360, bs361, bs362):
            with self.subTest(as_submitted=sorted(submitted["spec"])):
                self.assertTrue(list(self.v.iter_errors(submitted)))

        for check, text in itertools.product(df.BUILT_IN, ["", "  ", "hi", "{a", '{"a": 1}']):
            with self.subTest(check=check, text=text):
                w.node, w.extra_nodes, w.contract = {}, {}, {}
                df.contract_node(w, check, text)
                w.complete_nodes()
                job = w.job_manifest()
                self.assertValid(job)
                n1 = job["spec"]["nodes"][0]
                self.assertEqual((n1["executes"], n1["tools"], n1["output"]),
                                 ("program", [], {"checks": [check], "strength": "executable"}))
                self.assertEqual(job["spec"]["accepts"], df.ACCEPTS)
                self.assertEqual(w.emitted["n1"], text.encode())

        from support.projects import listed, owner_member
        project = {"apiVersion": "drome/v0", "kind": "Project", "metadata": {"name": "drome", "version": 1},
                   "spec": listed({"members": [owner_member(w)]}, w.tool_names())}
        self.assertValid(project)
        w.checks["nonempty"] = 'echo "a check of the tests"; exit 0'
        check = w.check_manifest("nonempty")
        check["metadata"]["project"] = "drome"
        self.assertValid(check)

        for checks in (["drome/nonempty"], ["drome/nonempty", "c1"]):
            with self.subTest(contract=checks):
                w.node, w.extra_nodes = {"model": "tm", "tools": []}, {}
                w.contract = {"accepts": {"checks": list(checks)}}
                job = w.job_manifest()
                self.assertValid(job)
                self.assertEqual(job["spec"]["accepts"], {"checks": checks})

    def test_every_manifest_of_area_8_4(self):
        """Area 8.4's jobs, built by support/defaults.py: BS-375's, an agent node reading
        p1 and declaring its model and its task and no kind, and a program node declaring a program
        and no kind; BS-376's,
        an agent node declaring its task alone and a program node declaring `executes: program` and
        a program; and BS-376's Role `default`, a model alone. Each job is refused by the schema as
        submitted, which keeps `executes` required, and valid once admission infers the kinds and
        completes the job as area 8.3 does, the Role first; the declared kind is kept."""
        from support import defaults as df
        w = self.w
        owner = w.me()
        role = df.role_model_spec("tm")
        self.assertValid(df.manifest("Role", "shared", 1, role))
        self.assertEqual(sorted(role), ["description", "model"])

        bs375 = df.kinds_job(w, "a1", "p1", model="tm", reads=True)
        bs376 = df.kinds_job(w, "a1", "p2", declared=True)
        a, p = bs375["spec"]["nodes"]
        self.assertEqual((sorted(a), sorted(p)), (["inputs", "model", "name", "task"], ["name", "program"]))
        self.assertEqual(a["inputs"], [{"from": "p1"}])
        a, p = bs376["spec"]["nodes"]
        self.assertEqual((sorted(a), sorted(p)), (["name", "task"], ["executes", "name", "program"]))
        for job in (bs375, bs376):
            self.assertEqual((job["spec"]["result"], sorted(job["spec"])), ("a1", ["budget", "nodes", "result"]))
            self.assertTrue(list(self.v.iter_errors(job)), "the schema takes a node with no kind")

        made = df.completed(df.inferred(bs375), owner)
        self.assertValid(made)
        self.assertEqual([n["executes"] for n in made["spec"]["nodes"]], ["agent", "program"])
        made = df.completed(df.inferred(bs376), owner, role=role)
        self.assertValid(made)
        a, p = made["spec"]["nodes"]
        self.assertEqual((a["executes"], a["model"], p["executes"]), ("agent", "tm", "program"))
        self.assertNotIn("model", p)
        self.assertEqual(df.inferred(bs376)["spec"]["nodes"][1], bs376["spec"]["nodes"][1])
        for node in ("p1", "p2"):
            self.assertTrue(df.state(w)["emitted"][node].startswith(f'"{node} '.encode()))

    def test_every_job_of_area_5_9(self):
        """Area 5.9's jobs, built by support/exports.py as area 6.2's: a program of `pa` granted the
        outside tool, unpinned or at version 1, and an agent of `pa` on the outside model."""
        from support import exports as ex
        from support import programs
        w = self.w
        w.classes["to"] = "reads"
        w.doubles["to"] = Endpoint("mcp://127.0.0.1:9200/mcp")
        for tools in (["to"], ["to@1"]):
            with self.subTest(tools=tools):
                job = ex.job_doc(w, "j59-1", "pa", [("n1", ex.program(w, programs.done(), tools))])
                self.assertValid(job)
                self.assertEqual((job["metadata"]["project"], job["spec"]["nodes"][0]["tools"]), ("pa", tools))
        job = ex.job_doc(w, "j59-2", "pa", [("n1", ex.agent("tm"))])
        self.assertValid(job)
        self.assertEqual(job["spec"]["nodes"][0]["model"], "tm")

    def test_every_job_of_area_1_8(self):
        """Area 1.8's jobs, built by its steps: BS-395's two agent nodes on tm, the two-node job of
        test/steps/artifacts.py whose producer is declared an agent (test/steps/jobs.py), n1 the
        scenario's node and the result, declaring `budget.maxTokens` 4000 alone and a context
        budget, and n2 beside it on a route of its own following the same script; BS-396's node
        declaring 50; and BS-397's jobs declaring 32768 and 32769, both valid by the schema, since
        a limit beyond the window is drome's to refuse (FS-455)."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import acceptance as acc
        import artifacts as a
        import context as cx
        import jobs as jb
        import limits as lms
        from support import limits as support_limits

        class Context:
            pass

        class Scripted(Endpoint):
            def control(self, name, body=None):
                self.scripted = (name, body)

        def fresh():
            self.setUp()
            w = self.w
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles["tm"] = Scripted(w.doubles["tm"].endpoint)
            c = Context()
            c.world = w
            return c, w

        c, w = fresh()
        a.job_with_two_nodes(c, "j1", "n1", "n2")
        jb.node_with_tool_and_model(c, "n1", "derivation", "probe-reads", "tm")
        jb.node_with_tool_and_model(c, "n2", "derivation", "probe-reads", "tm")
        lms.declares_max_tokens(c, "n1", 4000)
        cx.budget_of(c, "n1", 8000)
        cx.responds_n_calls_with_text(c, "tm", 6, "probe-reads", 2000)
        job = w.job_manifest()
        self.assertValid(job)
        nodes = {n["name"]: n for n in job["spec"]["nodes"]}
        n1, n2 = nodes["n1"], nodes["n2"]
        self.assertEqual((job["spec"]["result"], n1["executes"], n2["executes"]), ("n1", "agent", "agent"))
        self.assertEqual((n1["budget"], n1["context"]), ({"maxTokens": 4000}, {"budget": 8000}))
        self.assertNotIn("budget", n2)
        self.assertNotIn("inputs", n2)
        self.assertIn(w.beside["n2"], n2["instructions"])
        self.assertNotIn(w.beside["n2"], n1["instructions"])
        w.script_model()
        name, body = w.doubles["tm"].scripted
        routes = [r for r in body["routes"] if r.get("match") == w.beside["n2"]]
        self.assertEqual(name, "script")
        self.assertEqual(len(routes), 1)
        self.assertEqual((routes[0]["steps"], routes[0]["by"]), (body["steps"], "request"))
        self.assertEqual(len(body["steps"]), 6)

        c, w = fresh()
        jb.job_with_one_node(c, "j1", "n1")
        acc.node_with_model(c, "n1", "derivation", "tm")
        lms.declares_max_tokens(c, "n1", 50)
        lms.answers_cut(c, "tm", 50, "length")
        job = w.job_manifest()
        self.assertValid(job)
        self.assertEqual(job["spec"]["nodes"][0]["budget"], {"maxTokens": 50})
        chunks = w.script[0]["chunks"]
        self.assertEqual(chunks[-1]["choices"][0]["finish_reason"], "length")
        self.assertEqual(len(chunks[1]["choices"][0]["delta"]["content"]), 150)

        for limit in (32768, 32769):
            with self.subTest(limit=limit):
                c, w = fresh()
                w.node = {"kind": "derivation", "tools": [], "model": "tm"}
                support_limits.declare(w, "n1", limit)
                job = w.job_manifest()
                self.assertValid(job)
                self.assertEqual(job["spec"]["nodes"][0]["budget"], {"maxTokens": limit})
        c, w = fresh()
        w.node = {"kind": "derivation", "tools": [], "model": "tm", "budget": {"costCapUsd": 1}}
        support_limits.declare(w, "n1", 100)
        self.assertValid(w.job_manifest())
        self.assertEqual(w.node["budget"], {"costCapUsd": 1, "maxTokens": 100})

    def test_every_job_of_fixes_5(self):
        """Fixes-5's jobs (BS-393, BS-394): area 4.2's job whose result is the chain's last node,
        declaring a deadline of 60 seconds, and with the chain's first node an agent on a test model
        of its own (test/steps/budget.py, chain_node_fails); and a one-node job declaring a deadline
        of 60 seconds."""
        w = self.w
        w.doubles["tm-x1"] = Endpoint("http://127.0.0.1:9101/v1")
        w.models = ["tm", "tm-x1"]
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        w.node = {"kind": "derivation", "tools": [], "model": "tm"}
        for n in ("q1", "q2", "x2", "x3"):
            w.program(n)
        w.extra_nodes["x1"] = {"kind": "derivation", "tools": [], "model": "tm-x1"}
        w.extra_nodes = {k: w.extra_nodes[k] for k in ("q1", "q2", "x1", "x2", "x3")}
        w.inputs = {"q1": ["n1"], "q2": ["q1"], "x2": ["x1"], "x3": ["x2"]}
        w.result = "x3"
        w.budget["deadlineSeconds"] = 60
        job = w.job_manifest()
        self.assertValid(job)
        self.assertEqual((job["spec"]["result"], job["spec"]["budget"]["deadlineSeconds"]), ("x3", 60))
        x1 = {n["name"]: n for n in job["spec"]["nodes"]}["x1"]
        self.assertEqual((x1["executes"], x1["model"], x1["tools"]), ("agent", "tm-x1", []))

    def test_every_manifest_of_area_1_9_and_fixes_6(self):
        """Built by their own steps against an API that answers without drome: BS-451's n1, an
        agent on m1 granted probe-reads, declaring the escalation pool m1 and m2 and seeFailure,
        under a policy allowing both, its contract the Check that fails and writes 10000 bytes;
        and BS-449's j2, its agent n2 on m1 with the pool m1 and m2, m1 failing it and m2
        answering."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import checks as ck
        import contracts as cts
        import failures as fl
        import jobs as jb
        from support import contracts as ct
        from support import receipts as rc

        test = self

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "registered", "reasons": []} for m in manifests]}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def declare(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                return self.api.apply(manifests)

        class Context:
            pass

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            for i, m in enumerate(("m1", "m2")):
                w.doubles[m] = Endpoint(f"http://127.0.0.1:{9101 + i}/v1")
                w.models.append(m)
            c = Context()
            c.world = w
            return c, w

        for see, size in itertools.product(("true", "false"), (None, 10000)):
            with self.subTest(see=see, size=size):
                c, w = fresh()
                w.attempt_aliases["a1"] = None
                jb.node_with_tool_and_model(c, "n1", "derivation", "probe-reads", "m1")
                fl.pool_of_two(c, "n1", "m1", "m2")
                fl.policy_escalation_two(c, "j1", "m1", "m2")
                ck.fuse_declares_check(c, "n1", f"seeFailure: {see}")
                if size:
                    cts.check_writes_bytes(c, "n1", size, "M-END")
                else:
                    cts.check_writes_marker(c, "n1", "M-D")
                w.complete_nodes()
                job = w.job_manifest()
                self.assertValid(job)
                n1 = job["spec"]["nodes"][0]
                self.assertEqual(n1["recovery"], {"capability": {"pool": ["m1", "m2"]},
                                                  "seeFailure": see == "true"})
                self.assertEqual(n1["output"], {"checks": [ct.FAILS_WRITING], "strength": "executable"})
                self.assertValid(w.policy_manifest())
                self.assertEqual(w.policy["recovery"], {"escalationModels": ["m1", "m2"]})
                check = [m for m in w._api.applied if m["kind"] == "Check"][-1]
                self.assertEqual(check["metadata"]["name"], ct.FAILS_WRITING)
                self.assertIn(w.check_written, check["spec"]["runs"]["command"][2])
                if size:
                    self.assertEqual(len(w.check_written.encode()), size)
                    self.assertTrue(w.check_written.endswith(w.marker("M-END")))
                    self.assertNotIn(w.marker("M-END"), w.check_written[:ct.CUT])
                else:
                    self.assertEqual(w.check_written, w.marker("M-D"))

        c, w = fresh()
        rc.escalated_job(w, "j2", "n2", "m1", ["m1", "m2"], "capability", "m2")
        w.complete_nodes()
        job = w.job_manifest()
        self.assertValid(job)
        n2 = job["spec"]["nodes"][0]
        self.assertEqual((n2["name"], n2["model"], n2["recovery"]),
                         ("n2", "m1", {"capability": {"pool": ["m1", "m2"]}}))
        self.assertValid(w.policy_manifest())
        self.assertEqual(w.model_scripts["m1"]["steps"][0]["call"]["arguments"]["class"], "capability")
        self.assertEqual(w.model_scripts["m2"]["steps"], [])

    def test_every_manifest_of_area_4_7(self):
        """Built by their own steps against an API that answers without drome: BS-455's and
        BS-456's n1, on m1 with the pool m1 and m2 and seeFailure, its contract the Check that
        fails and writes, m2 blocking it, person-1 its approver; BS-456's second job, j2; BS-457's
        n1 with the pool m1, m2 and m3; and BS-458's n2, an agent granted no tool, beside n1, an
        effect node granted probe-acts, both on tm."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import calls as cl
        import checks as ck
        import contracts as cts
        import failures as fl
        import jobs as jb
        import questions as qs
        from support import contracts as ct

        test = self

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "registered", "reasons": []} for m in manifests]}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def declare(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                return self.api.apply(manifests)

        class Context:
            pass

        def fresh(models=("m1", "m2")):
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            for i, m in enumerate(models):
                w.doubles[m] = Endpoint(f"http://127.0.0.1:{9101 + i}/v1")
                w.models.append(m)
            w.attempt_aliases["a1"] = None
            c = Context()
            c.world = w
            return c, w

        def classes(steps):
            return [s["call"]["arguments"]["class"] for s in steps]

        for see, approver in itertools.product(("true", "false"), (False, True)):
            with self.subTest(see=see, approver=approver):
                c, w = fresh()
                if approver:
                    qs.is_an_approver(c, "person-1", "j1")
                jb.node_with_tool_and_model(c, "n1", "derivation", "probe-reads", "m1")
                fl.pool_of_two(c, "n1", "m1", "m2")
                fl.policy_escalation_two(c, "j1", "m1", "m2")
                ck.fuse_declares_check(c, "n1", f"seeFailure: {see}")
                cts.check_writes_marker(c, "n1", "M-D")
                fl.model_emits_on(c, "m1", "a1")
                fl.calls_own_tool_next(c, "m2", "end", "underspecified", "n1")
                qs.answerer(w, "person-1")  # as the When does, before the job is admitted
                w.complete_nodes()
                job = w.job_manifest()
                self.assertValid(job)
                n1 = job["spec"]["nodes"][0]
                self.assertEqual((n1["model"], n1["recovery"], n1["output"]),
                                 ("m1", {"capability": {"pool": ["m1", "m2"]}, "seeFailure": see == "true"},
                                  {"checks": [ct.FAILS_WRITING], "strength": "executable"}))
                self.assertValid(w.policy_manifest())
                self.assertEqual(w.policy["approvers"], ["person-1"])
                self.assertNotIn("notify", w.policy_manifest()["spec"])
                self.assertEqual(w.script, [])
                self.assertEqual((classes(w.model_scripts["m2"]["steps"]), w.model_scripts["m2"]["by"]),
                                 (["underspecified"], "request"))
                self.assertEqual(w.attempts_named, 2)

        c, w = fresh()
        policy, doc = qs.second_job(w, qs.FIRST_JOB, "person-1", qs.FIRST_NODE)
        self.assertValid(policy)
        self.assertValid(doc)
        self.assertEqual(policy["spec"]["approvers"], ["person-1"])
        self.assertEqual([n["name"] for n in doc["spec"]["nodes"]], [qs.FIRST_NODE])

        c, w = fresh(("m1", "m2", "m3"))
        jb.node_with_tool_and_model(c, "n1", "derivation", "probe-reads", "m1")
        fl.pool_of_three(c, "n1", "m1", "m2", "m3")
        fl.policy_escalation_three(c, "j1", "m1", "m2", "m3")
        fl.model_fails_attempt(c, "m1", "a1", "capability")
        fl.calls_own_tool_next(c, "m2", "end", "underspecified", "n1")
        fl.fails_answer_attempt(c, "m2", "capability")
        qs.answerer(w, "person-1")
        w.complete_nodes()
        job = w.job_manifest()
        self.assertValid(job)
        self.assertEqual(job["spec"]["nodes"][0]["recovery"],
                         {"capability": {"pool": ["m1", "m2", "m3"]}})
        self.assertValid(w.policy_manifest())
        self.assertEqual(classes(w.model_scripts["m1"]["steps"]), ["capability"])
        self.assertEqual(classes(w.model_scripts["m2"]["steps"]), ["underspecified", "capability"])

        c, w = fresh()
        cl.derivation_with_no_tools(c, "n2", "j1", "tm")
        jb.node_with_tool_and_model(c, "n1", "effect", "probe-acts", "tm")
        cl.concerns_naming_no_call(c, "tm", "n1", "concern", "tc-none")
        w.complete_nodes()
        job = w.job_manifest()
        self.assertValid(job)
        nodes = {n["name"]: n for n in job["spec"]["nodes"]}
        self.assertEqual(sorted(nodes), ["n1", "n2"])
        self.assertEqual(nodes["n1"]["tools"], ["probe-acts"])
        self.assertFalse(nodes["n2"].get("tools"))
        self.assertIn(w.routes["n2"]["match"], nodes["n2"]["instructions"])
        self.assertNotIn(w.routes["n2"]["match"], nodes["n1"].get("instructions", ""))
        calls = [s["calls"][0] for s in w.script]
        self.assertEqual([c_["arguments"].get("call") for c_ in calls], [None, "tc-none"])
        self.assertEqual([c_["id"] for c_ in calls], list(cl.CONCERN_IDS))
        self.assertEqual(w.tm_by, "request")

    def test_every_manifest_of_area_4_8(self):
        """Built by their own steps against an API that answers without drome, as one built with
        4.8 would: the Background's j1, n1 to n4 on tm, each beside n1 on a route of its own, the
        owner its approver; each node's drome_end calls, to the session or the owner, with and
        without expects, and BS-478's that drome must refuse; BS-479's n1 on m1, with the pool m1
        and m2 and a block limit of 3, tm still answering the others by their routes; BS-480's
        questions.agentSeconds and resolver; and BS-485's n3, an effect node granted probe-acts
        under an approval."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import failures as fl
        import jobs as jb
        import requests_to as rs
        from support import requests_to as rq

        test = self

        class Offline(World):
            def declare(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                return {"objects": []}

        class Context:
            pass

        def fresh(models=("tm",)):
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w.built = {"2.5", "4.8"}
            w.models = []
            for i, m in enumerate(models):
                w.doubles[m] = Endpoint(f"http://127.0.0.1:{9101 + i}/v1")
                w.models.append(m)
            c = Context()
            c.world = w
            rs.background_job(c, "j1", "n1", "n2", "n3", "n4", "tm", "owner")
            return c, w

        def valid(w):
            w.complete_nodes()
            job = w.job_manifest()
            self.assertValid(job)
            self.assertValid(w.policy_manifest())
            return job, {n["name"]: n for n in job["spec"]["nodes"]}

        c, w = fresh()
        rq.raises(w, "n1", rq.SESSION, expects={"type": "object", "required": ["path"]})
        rq.raises(w, "n2", rq.OWNER)
        rq.under_approval(w, "n3", "probe-acts")
        rs.agent_seconds(c, "j1", 60)
        rs.declares_resolver(c, "n1")
        job, nodes = valid(w)
        self.assertEqual(sorted(nodes), ["n1", "n2", "n3", "n4"])
        self.assertEqual({n["model"] for n in nodes.values()}, {"tm"})
        for n in ("n2", "n3", "n4"):
            self.assertIn(w.routes[n]["match"], nodes[n]["instructions"])
            self.assertNotIn(w.routes[n]["match"], nodes["n1"].get("instructions", ""))
        self.assertEqual(nodes["n1"]["resolver"], {"instructions": rq.RESOLVER_TEXT})
        self.assertEqual((nodes["n3"]["tools"], nodes["n3"]["approval"]), (["probe-acts"], {"mode": "each"}))
        self.assertEqual(w.policy_manifest()["spec"]["approvers"], [w.me()])
        self.assertEqual(w.policy_manifest()["spec"]["questions"]["agentSeconds"], 60)
        end = w.script[0]["call"]
        self.assertEqual((end["name"], end["arguments"]["class"], end["arguments"]["to"],
                          end["arguments"]["expects"]),
                         ("drome_end", "request", "session", {"type": "object", "required": ["path"]}))
        self.assertEqual(w.routes["n2"]["steps"][0]["call"]["arguments"]["to"], "owner")
        self.assertNotIn("expects", w.routes["n2"]["steps"][0]["call"]["arguments"])
        self.assertEqual(w.tm_by, "request")

        for arguments, want in (('with class "request" and no to', {"class": "request"}),
                                ('with class "request" and to "nobody"', {"class": "request", "to": "nobody"}),
                                ('with class "capability" and to "owner"', {"class": "capability", "to": "owner"}),
                                ('with class "request", to "owner" and expects "not a schema"',
                                 {"class": "request", "to": "owner", "expects": "not a schema"})):
            with self.subTest(arguments=arguments):
                got = rs.ARGUMENTS.match(arguments)
                self.assertIsNotNone(got)
                call = rq.end_call(got["to"], "r", got["expects"], got["cls"], call_id=rq.CONCERNS[0])
                args = dict(call["calls"][0]["arguments"])
                args.pop("reason")
                self.assertEqual(args, want)

        c, w = fresh(("tm", "m1", "m2"))
        jb.node_with_tool_and_model(c, "n1", "derivation", "probe-reads", "m1")
        fl.pool_of_two(c, "n1", "m1", "m2")
        fl.policy_escalation_two(c, "j1", "m1", "m2")
        fl.block_limit(c, "j1", 3)
        rq.raises(w, "n1", rq.SESSION)
        rq.raises(w, "n1", rq.SESSION)
        w.script.append(rq.gated(w, "n1", rq.end_call(rq.SESSION, "a third")))
        job, nodes = valid(w)
        self.assertEqual((nodes["n1"]["model"], nodes["n2"]["model"]), ("m1", "tm"))
        self.assertEqual(w.policy_manifest()["spec"]["blockLimit"], 3)
        self.assertEqual(w.model(), "m1")
        self.assertEqual(sorted(r["match"] for r in w.model_scripts["tm"]["routes"]),
                         sorted(w.routes[n]["match"] for n in ("n2", "n3", "n4")))
        self.assertEqual(w.model_scripts["tm"]["by"], "request")
        self.assertEqual([s.get("wait") is not None for s in w.script], [False, False, True])

    def test_every_manifest_of_area_1_10(self):
        """Built by their own steps against an API that answers without drome: BS-459's n1, on m1
        with the pool m1 and m2 and seeFailure, its task holding M-T, its contract the Check that
        fails and writes M-D, and m2 saving M-R and then answering. BS-460's manifests are
        BS-313's, validated with area 2.1's."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import checks as ck
        import context as cx
        import contracts as cts
        import failures as fl
        import jobs as jb
        from support import contracts as ct

        test = self

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "registered", "reasons": []} for m in manifests]}

        class Offline(World):
            @property
            def api(self):
                return self._api

            def declare(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                return self.api.apply(manifests)

        class Context:
            pass

        w = self.w
        w.__class__ = Offline
        w._api = Api()
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        for i, m in enumerate(("tm", "m1", "m2", "m3")):
            w.doubles[m] = Endpoint(f"http://127.0.0.1:{9101 + i}/v1")
            w.models.append(m)
        w.attempt_aliases["a1"] = None
        c = Context()
        c.world = w
        jb.node_with_tool_and_model(c, "n1", "derivation", "probe-reads", "m1")
        cx.task_holds_marker(c, "n1", "M-T")
        fl.pool_of_two(c, "n1", "m1", "m2")
        fl.policy_escalation_two(c, "j1", "m1", "m2")
        ck.fuse_declares_check(c, "n1", "seeFailure: true")
        cts.check_writes_marker(c, "n1", "M-D")
        cx.responds_remember_then_answer(c, "m2", "remember", "M-R")
        w.complete_nodes()
        job = w.job_manifest()
        self.assertValid(job)
        n1 = job["spec"]["nodes"][0]
        self.assertEqual((n1["model"], n1["recovery"], n1["output"]),
                         ("m1", {"capability": {"pool": ["m1", "m2"]}, "seeFailure": True},
                          {"checks": [ct.FAILS_WRITING], "strength": "executable"}))
        self.assertIn(w.marker("M-T"), n1["task"])
        self.assertValid(w.policy_manifest())
        self.assertEqual(w.script, None)
        self.assertEqual(w.model_scripts["m2"],
                         {"steps": [{"call": {"name": "drome_remember",
                                              "arguments": {"note": w.marker("M-R")}}}],
                          "by": "request"})

    def test_every_manifest_of_area_5_16(self):
        """Built by their own steps against an API that answers without drome: the Background's j1,
        its result p1 a program read by e1, the effect agent on tm granted probe-acts, beside the
        program n2, under chk-accept alone; then BS-461's n2 held at its first step and p1 waiting
        at its own, BS-462's e1 whose contract asks for an object under a policy whose questions
        expire after a second, and BS-463's e1 whose every act waits for the tests' user's
        approval."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import after_result as ar
        import artifacts as art
        import jobs as jb
        from support import after as af
        from support.world import ACCEPT, REPORTER

        test = self

        class Api:
            def __init__(self):
                self.applied = []

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"],
                                     "outcome": "registered", "reasons": []} for m in manifests]}

        class Controlled(Endpoint):
            def __init__(self, endpoint):
                super().__init__(endpoint)
                self.controls = []

            def control(self, path, body=None):
                self.controls.append((path, body))

            def received(self):
                return []

        class Offline(World):
            @property
            def api(self):
                return self._api

            def declare(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                return self.api.apply(manifests)

            def reconfigure(self, channel=True, agent=None, expiry=True):
                self.with_channel, self.agent, self.with_expiry = channel, agent, expiry

        class Context:
            pass

        def background():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            w.doubles[REPORTER] = Controlled(w.doubles[REPORTER].endpoint)
            w.doubles["tm"] = Controlled(w.doubles["tm"].endpoint)
            c = Context()
            c.world = w
            ar.job_of_three(c, "j1", "p1", "e1", "n2", "p1")
            art.declares_input(c, "e1", "p1")
            jb.node_with_tool_and_model(c, "e1", "effect", "probe-acts", "tm")
            ar.contract_passes_every_output(c, "j1", ACCEPT)
            return w, c

        def built(w):
            w.complete_nodes()
            job = w.job_manifest()
            self.assertValid(job)
            w.ensure_contract_checks([job])
            nodes = {n["name"]: n for n in job["spec"]["nodes"]}
            self.assertEqual(job["spec"]["result"], "p1")
            self.assertEqual(job["spec"]["accepts"], {"checks": [ACCEPT]})
            self.assertEqual(nodes["e1"]["inputs"], [{"from": "p1"}])
            self.assertEqual((nodes["e1"]["model"], nodes["e1"]["tools"]), ("tm", ["probe-acts"]))
            self.assertNotIn("inputs", nodes["n2"])
            self.assertNotIn("inputs", nodes["p1"])
            self.assertEqual({nodes[n]["executes"] for n in ("p1", "n2")}, {"program"})
            if w.policy is not None:
                self.assertValid(w.policy_manifest())
            self.assertIn(ACCEPT, w.check_versions)
            return nodes

        with self.subTest(scenario="BS-461"):
            w, c = background()
            ar.reads_nothing_and_unread(c, "n2", "j1")
            ar.running_at_publication(c, "n2", "p1")
            ar.held_after_start(c, "e1")
            nodes = built(w)
            for n in ("n2", "p1"):
                self.assertIn("report=gate", nodes[n]["program"]["command"][2])
            holds = [b for p, b in w.doubles[REPORTER].controls if p == "hold"]
            self.assertEqual(holds, [{"match": af.gate_match("n2")}, {"match": af.gate_match("p1")}])
            self.assertEqual(w.model_setup, [("tm", "hold", {"request": 1})])
            self.assertEqual(len(w.after_applied), 1)

        with self.subTest(scenario="BS-462"):
            w, c = background()
            ar.node_has_ended(c, "n2", "success")
            ar.answer_fails_contract(c, "tm", "e1")
            ar.questions_expire_at_once(c, "j1", "fail")
            nodes = built(w)
            self.assertEqual(nodes["e1"]["output"], {"schema": af.FAILING_SCHEMA, "strength": "schema"})
            self.assertNotIn("recovery", nodes["e1"])
            self.assertIsInstance(json.loads(w.final_answer()), str)
            self.assertEqual(w.policy["questions"], {"deadlineSeconds": 1, "onExpiry": "fail"})
            self.assertFalse(w.with_expiry)
            self.assertIn("report=gate", nodes["p1"]["program"]["command"][2])
            self.assertNotIn("report=gate", nodes["n2"]["program"]["command"][2])

        with self.subTest(scenario="BS-463"):
            w, c = background()
            ar.node_has_ended(c, "n2", "success")
            ar.blocked_on_person(c, "e1")
            w.budget["deadlineSeconds"] = 60  # as the step that passes it declares (questions.py)
            nodes = built(w)
            self.assertEqual(nodes["e1"]["approval"], {"mode": "each"})
            self.assertEqual(w.policy["approvers"], [w.me()])
            self.assertEqual(w.job_manifest()["spec"]["budget"]["deadlineSeconds"], 60)
            self.assertEqual(w.model_steps(), [{"call": {"name": "probe-acts", "arguments": {"q": 1}}}])
            self.assertEqual(len(w.before_when), 1)

    def test_every_manifest_of_fixes_7(self):
        """Built by their own steps against an API that answers without drome: BS-466's and BS-467's
        tm declaring `toolCalls: false`, and m2 not declaring it; BS-467's ds-history and its three
        jobs, n1 on tm granted probe-reads, n1 on tm an effect node appending to ds-history, and n1
        on m2 with the escalation pool m2 and tm, granted probe-reads, each refused here as drome
        must; BS-464's n1, an agent on ml granted probe-reads, reading ds-private."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import datasets as dss
        import jobs as jb
        import labels as lb
        import models as md

        test = self

        class Context:
            pass

        class Api:
            def __init__(self):
                self.applied = []

            def build(self):
                return {"areas": ["1.6"]}

            def apply(self, manifests):
                self.applied += manifests
                return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                                     "version": m["metadata"]["version"], "outcome": "registered",
                                     "reasons": []} for m in manifests]}

        class Scripted(Endpoint):
            def control(self, name, body=None):
                self.scripted = (name, body)

        class Offline(World):
            @property
            def api(self):
                return self._api

            def declare(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                return self.api.apply(manifests)

            def submit(self, manifests):
                for m in manifests:
                    test.assertValid(m)
                self.submitted = list(manifests)
                return [{"kind": m["kind"], "name": m["metadata"]["name"], "outcome": "refused",
                         "reasons": ["/spec/nodes/0: no-tool-calls: n1 on tm needs tools"]}
                        for m in manifests]

        def fresh():
            self.setUp()
            w = self.w
            w.__class__ = Offline
            w._api = Api()
            w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
            for i, name in enumerate(("tm", "m2", "ml")):
                w.doubles[name] = Scripted(f"http://127.0.0.1:{9700 + i}/v1")
            w.models = ["tm", "m2"]  # register_model lists a model whose double it starts
            c = Context()
            c.world = w
            return c, w

        def models_registered(c, w):
            md.test_model_without_tool_calls(c, "tm")
            jb.test_model_registered(c, "m2")
            dss.dataset_registered(c, "ds-history")
            applied = {m["metadata"]["name"]: m for m in w._api.applied}
            self.assertIs(applied["tm"]["spec"]["toolCalls"], False)
            self.assertNotIn("toolCalls", applied["m2"]["spec"])
            self.assertEqual((applied["ds-history"]["kind"], applied["ds-history"]["spec"]), ("Dataset", {}))

        def node_of(w):
            job = w.submitted[0]
            self.assertEqual(len(job["spec"]["nodes"]), 1)
            return job["spec"]["nodes"][0]

        with self.subTest(scenario="BS-466"):
            c, w = fresh()
            md.test_model_without_tool_calls(c, "tm")
            self.assertIs(w._api.applied[-1]["spec"]["toolCalls"], False)

        with self.subTest(scenario="BS-467", needs="tools"):
            c, w = fresh()
            models_registered(c, w)
            md.job_on_model_granted(c, "n1", "tm", "probe-reads")
            n1 = node_of(w)
            self.assertEqual((n1["name"], n1["executes"], n1["model"], n1["tools"]),
                             ("n1", "agent", "tm", ["probe-reads"]))
            md.refused_naming_three(c, "n1", "tm", "tools")
        with self.subTest(scenario="BS-467", needs="appendsTo"):
            c, w = fresh()
            models_registered(c, w)
            md.job_on_model_appending(c, "n1", "tm", "ds-history")
            n1 = node_of(w)
            self.assertEqual((n1["model"], n1["tools"], n1["touches"], n1["appendsTo"]),
                             ("tm", [], "effect", "ds-history"))
        with self.subTest(scenario="BS-467", needs="pool"):
            c, w = fresh()
            models_registered(c, w)
            md.job_with_model_in_pool(c, "n1", "tm", "m2", "probe-reads")
            n1 = node_of(w)
            self.assertEqual((n1["model"], n1["tools"], n1["recovery"]),
                             ("m2", ["probe-reads"], {"capability": {"pool": ["m2", "tm"]}}))

        with self.subTest(scenario="BS-464"):
            c, w = fresh()
            w.models = ["ml"]
            w.datasets["ds-private"] = lb.labelled('private to "p-4711", trusted')
            w.dataset_inputs["n1"] = ["ds-private"]
            w.program("n1")
            lb.agent_granted(c, "n1", "ml", "probe-reads")
            job = w.job_manifest()
            self.assertValid(job)
            n1 = {n["name"]: n for n in job["spec"]["nodes"]}["n1"]
            self.assertEqual((n1["executes"], n1["model"], n1["tools"]), ("agent", "ml", ["probe-reads"]))
            self.assertIn("ds-private", json.dumps(n1.get("inputs")))

    def test_the_labels_of_an_attempt_at_a_call(self):
        """BS-464's arithmetic: the most restrictive of what an attempt read, and a catalogue entry's
        labels as drome wrote them before fixes-7, `{}`, read as none."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import labels as lb
        private = lb.labelled('private to "p-4711", trusted')
        job = {"confidentiality": {"level": "private", "principal": "j-1"}, "use": ["research-only"],
               "integrity": "untrusted"}
        self.assertEqual(lb.joined([]), ("public", (), (), "trusted"))
        self.assertEqual(lb.joined([private]), ("private", ("p-4711",), (), "trusted"))
        self.assertEqual(lb.joined([private, job, lb.PUBLIC_LABEL]),
                         ("private", ("j-1", "p-4711"), ("research-only",), "untrusted"))
        self.assertIsNone(lb.normal({}))
        self.assertEqual(lb.normal(private), lb.joined([private]))

    def test_a_check_writes_what_it_is_given(self):
        """Area 1.9's Check runs `printf '%s'` over what it writes, and exits 1: run here with
        /bin/sh, as its unit runs it, it prints those bytes exactly."""
        import os
        import subprocess
        from support import contracts as ct
        written = ct.written_bytes("check-detail-x-", 10000, "M-END-1")
        self.assertEqual(len(written), 10000)
        self.assertNotIn("M-END", written[:ct.CUT])
        if not os.path.exists("/bin/sh"):
            self.skipTest("no /bin/sh on this host")
        got = subprocess.run(["/bin/sh", "-c", ct.writes_and_fails(written)], capture_output=True)
        self.assertEqual((got.returncode, got.stdout.decode()), (1, written))

    def test_every_manifest_of_5_17(self):
        """Area 5.17's objects, as support/objects.py declares them: the Model `tm` of `pa` at
        versions 1 and 2, `tm-shared` of `shared`, `tm-b` of `pb`, each at the scenario's test model
        server, and the Check `c1` of `pa`, measured, that passes every output; and the Secret `k` of
        `pa`, as area 5.10's step sets it."""
        from support import objects as ob
        from support import projects as pj
        w = self.w
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        w.doubles[ob.SERVER] = Endpoint("http://127.0.0.1:9800/v1")
        made = [ob.model_manifest(w, "tm", "pa", v) for v in (1, 2)]
        made += [ob.model_manifest(w, "tm-shared", "shared", 1), ob.model_manifest(w, "tm-b", "pb", 1)]
        made.append(ob.check_manifest(w, "c1", "pa"))
        made.append(pj.secret(w, "k", "pa", pj.random_value()))
        for m in made:
            with self.subTest(kind=m["kind"], name=m["metadata"]["name"], version=m["metadata"]["version"]):
                self.assertValid(m)
        self.assertEqual([(m["kind"], m["metadata"]["name"], m["metadata"]["project"], m["metadata"]["version"])
                          for m in made],
                         [("Model", "tm", "pa", 1), ("Model", "tm", "pa", 2), ("Model", "tm-shared", "shared", 1),
                          ("Model", "tm-b", "pb", 1), ("Check", "c1", "pa", 1), ("Secret", "k", "pa", 1)])
        self.assertEqual(made[4]["spec"]["falsePositiveRate"], 0.01)
        self.assertEqual(made[0]["spec"]["endpoint"], "http://127.0.0.1:9800/v1")

    def test_text_as_area_8_3_writes_it(self):
        """BS-363's outputs: the text between the quotes, an escaped quote as a quote, whether or
        not behave keeps the table cell's backslash."""
        from support.types import text
        self.assertEqual([text(s) for s in ('""', '"  "', '"hi"', '"{a"')], ["", "  ", "hi", "{a"])
        self.assertEqual(text('"{\\"a\\": 1}"'), '{"a": 1}')
        self.assertEqual(text('"{"a": 1}"'), '{"a": 1}')

    def test_models_and_jobs_of_area_1_11(self):
        """cc on Claude Code's wire, as support/claude_code.py registers it, plain, priced, with a
        timeout and at another version; BS-493's four registrations, the third valid and the others
        refused by the schema at /spec, naming the field; and the jobs of BS-494 to BS-504: n1 on cc,
        declaring maxTokens, no transient retry, or the tool probe-reads, and BS-500's n1 joining c1
        on cc."""
        from support import agora as ag
        from support import claude_code as cc
        w = self.w
        w.models = ["cc"]
        for name, extra in [("cc", {}), ("cc", {"price": {"inputPerMTok": 1, "outputPerMTok": 5}}),
                            ("cc", {"timeout": 2}), ("cc2", {"version": "2.1.400"})]:
            with self.subTest(model=name, extra=extra):
                cc.state(w)["models"][name] = dict({"version": cc.VERSION, "price": None, "timeout": None}, **extra)
                m = cc.manifest(w, name)
                self.assertValid(m)
                self.assertEqual((m["spec"]["endpoint"], m["spec"]["model"], m["spec"]["claudeCode"]["version"]),
                                 ("claude-code:", "haiku", extra.get("version", cc.VERSION)))
        rows = [(cc.registration("cc", "claude-code:", None), "claudeCode"),
                (cc.registration("cc", "claude-code:", "2.1.316", credential=True), "credential"),
                (cc.registration("cc", "claude-code:", "2.1.316"), None),
                (cc.registration("m1", cc.HTTPS_ENDPOINT, "2.1.316"), "claudeCode")]
        for m, field in rows:
            with self.subTest(registration=m["spec"], refused_for=field):
                errors = list(self.v.iter_errors(m))
                if field is None:
                    self.assertValid(m)
                else:
                    self.assertTrue(errors, f"the schema takes {m['spec']}")
                    # The schema's own refusal: at /spec, a `required` or a `not` of the field.
                    found = [e for e in errors if list(e.absolute_path) == ["spec"]
                             and e.validator in ("required", "not") and field in json.dumps(e.schema)]
                    self.assertTrue(found, [(list(e.absolute_path), e.validator, e.message[:120]) for e in errors])
        w.claude["models"] = {"cc": {"version": cc.VERSION}}
        for extra in [{}, {"budget": {"maxTokens": 4000}}, {"recovery": {"transient": {"retries": 0}}},
                      {"tools": ["probe-reads"]}]:
            with self.subTest(node=extra):
                w.node = dict({"kind": "derivation", "tools": [], "model": "cc"}, **extra)
                self.assertValid(w.job_manifest())
        w.node = {}
        ag.node(w, "n1", "j1", ["c1"])
        ag.of_node(w, "n1")["extra"]["model"] = "cc"
        doc = ag.job_manifest(w, "j1")
        self.assertValid(doc)
        self.assertEqual((doc["spec"]["nodes"][0]["model"], doc["spec"]["nodes"][0]["agora"]), ("cc", ["c1"]))


    def test_every_manifest_of_batch_2(self):
        """Batch 2's objects. Area 1.13: probe declaring a description and parameters, neither, or
        parameters of type string; the sandbox Tool py declaring a description; n1 granted probe, j2's
        n2, and BS-625's n1 reading notes and ds, granted py. Area 1.14: the ssh Tool listing one host
        or two, declaring a description or a timeout, of class reads, acts with a compensation command,
        or no class; of class sandbox, and acts with no compensation, which the schema refuses as drome
        must; the Secret k1; n1 granted it, and the effect nodes of BS-631 and BS-639 with j1's policy.
        Area 1.15: the VM sandbox on the test image, with a description, with test-key-image, its user
        and key, on the stock image at its address, with kvm true; n1 granted it alone (BS-636's kvm
        true, BS-657, BS-658), beside p1, or reading cfg."""
        from unittest import mock
        from support import ssh_tool as st
        from support import tool_defs as td
        from support import vm_sandbox as vs
        w = self.w
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"

        class Key:
            def __init__(self, n):
                self.n = n

            def export_public_key(self, fmt):
                return f"ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI{self.n}{'A' * 40} test".encode()

        class Server:
            def __init__(self, port):
                self.ssh_port = port

        keys = {"objects": {n: Key(i) for i, n in enumerate(("h1", "h2", "stranger", "client", "refused"))}}
        for obj, name, value in ((td, "require", lambda *a, **k: None),
                                 (st, "keys", lambda w: keys),
                                 (st, "servers", lambda w: {"h1": Server(2201), "h2": Server(2202)}),
                                 (vs, "item", lambda w, which, labels=None: {"test": "a", "test-key": "b",
                                                                              "stock": "c", "key": "d"}[which] * 64)):
            patcher = mock.patch.object(obj, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

        def fresh():
            w.job_name, w.node_name, w.node, w.extra_nodes, w.inputs = None, None, {}, {}, {}
            w.dataset_inputs, w.models, w.policy = {}, ["tm"], None

        made, refused = [], []
        endpoint = "mcp://127.0.0.1:9300/mcp"
        params = td.params_with_required_string("id")
        made += [td.manifest(w, td.PROBE, endpoint, description="Reads one probe.", parameters=params),
                 td.manifest(w, td.PROBE, endpoint),
                 td.manifest(w, td.PROBE, endpoint, description="Reads one probe.", parameters={"type": "string"})]
        w.classes["py"] = "sandbox"
        w.sandboxes["py"] = {"image": td.SCRIPT_IMAGE, "command": ["/bin/unit", "run-script"]}
        w.settings["py"] = {"description": "Runs Python."}
        made.append(w.tool_manifest("py"))
        fresh()
        w.classes[td.PROBE] = "reads"
        td.agent_node(w, "n1", td.PROBE)
        made.append(w.job_manifest())
        made.append(w.job_doc("j2", [("n2", {"model": "tm", "tools": [td.PROBE]})], model="tm"))
        fresh()
        with mock.patch.object(td, "sandbox_tool", lambda w, name, description=None: None):
            td.reader_node(w, "n1", td.NOTES, td.DS)
        made.append(w.job_manifest())
        self.assertEqual(made[-1]["spec"]["nodes"][0]["inputs"], [{"from": td.NOTES}, {"dataset": td.DS}])

        s = st.state(w)
        made.append(st.manifest(w))
        s.update(hosts=["h1", "h2"], description="The UC1 router.")
        made.append(st.manifest(w))
        s.update(hosts=["h1"], description=None, timeout=2)
        s["pinned"]["h1"] = "other"
        made.append(st.manifest(w))
        s.update(hosts=["h1", "h2"], timeout=None)
        made += [st.manifest(w, cls="reads", compensation=None),
                 st.manifest(w, cls="acts", compensation=st.compensation_command("revert")),
                 st.manifest(w, cls=None, compensation=st.compensation_command("revert"))]
        refused += [st.manifest(w, cls="sandbox", compensation=None), st.manifest(w, cls="acts", compensation=None)]
        made.append({"apiVersion": "drome/v0", "kind": "Secret", "metadata": {"name": st.SECRET, "version": 1},
                     "spec": {"value": "-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----\n"}})
        self.assertEqual(made[-3]["spec"]["compensation"]["command"], "revert")
        self.assertEqual([h["name"] for h in made[-3]["spec"]["ssh"]["hosts"]], ["h1", "h2"])
        fresh()
        st.agent_node(w)
        made.append(w.job_manifest())
        fresh()
        st.effect_node(w, "n1", cfg="cfg")
        made += [w.policy_manifest(), w.job_manifest()]
        self.assertEqual(made[-1]["spec"]["nodes"][0]["approval"], {"mode": "each"})
        fresh()
        st.effect_node(w, "n1", "h1", 2)
        made += [w.policy_manifest(), w.job_manifest()]
        self.assertEqual(made[-1]["spec"]["nodes"][0]["approval"]["targets"], ["h1"])

        v = vs.state(w)
        made.append(vs.manifest(w))
        v["vm"].update(description="OpenWrt 25.12.6.")
        made.append(vs.manifest(w))
        v["vm"] = {"disk": "b" * 64, "user": "t", "key": "d" * 64}
        made.append(vs.manifest(w))
        v["vm"] = {"disk": "c" * 64, "address": "192.168.1.1", "ports": [22]}
        made.append(vs.manifest(w))
        self.assertEqual(made[-1]["spec"]["vm"]["address"], "192.168.1.1")
        v["vm"] = {"kvm": True}
        made.append(vs.manifest(w))
        fresh()
        w.classes[vs.TOOL] = "sandbox"
        vs.agent_node(w)
        made.append(w.job_manifest())
        self.assertEqual([n["name"] for n in made[-1]["spec"]["nodes"]], ["n1"])
        fresh()
        vs.agent_node(w)
        vs.program_beside(w)
        made.append(w.job_manifest())
        fresh()
        vs.input_node(w, "n1", "cfg")
        vs.agent_node(w)
        made.append(w.job_manifest())
        for m in made:
            with self.subTest(kind=m["kind"], name=m["metadata"]["name"], spec=json.dumps(m["spec"])[:200]):
                self.assertValid(m)
        for m in refused:
            with self.subTest(refused=json.dumps(m["spec"])[:200]):
                self.assertTrue(list(self.v.iter_errors(m)), "the schema admits a Tool drome must refuse")

    def test_every_manifest_of_batch_3(self):
        """Batch 3's jobs, as steps/outputs.py builds them. Area 2.6: BS-640's n1 declaring a in every
        way its rows do, which the schema admits and admission must judge; agents declaring outputs at
        files, with no sandbox, with checks and seeFailure; consumers reading a named output, two, or
        one beside the final answer; programs declaring outputs, a derivation, one reading an internal
        item with a use restriction on an output, one reading its choosers; the effect node appending
        a reference; j2 reading an output p1 lacks, and j2 declaring a public output. Area 2.7: a
        program and an agent declaring amend, true or false, an amending agent with a Check on its
        output, one reading two choosers, and one in a sandbox."""
        from unittest import mock
        from support import cascade as cs
        from support import outputs as op
        w = self.w
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"

        class Reporter:
            def control(self, *a, **k):
                return {}
        for obj, name, value in ((op, "require", lambda *a, **k: None),
                                 (op, "sandbox_registered", lambda w: None),
                                 (op, "internal_item", lambda w: "e" * 64)):
            patcher = mock.patch.object(obj, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        w.ensure_reporter = lambda: Reporter()

        def fresh():
            w.job_name, w.node_name, w.node, w.extra_nodes, w.inputs = None, None, {}, {}, {}
            w.dataset_inputs, w.models, w.policy, w.outs, w.before_apply = {}, ["tm"], None, {}, []
            w.checks, w.check_specs = {}, {}

        def job():
            for f in list(w.before_apply):
                if f.__name__ == "finalize":
                    f()
            return w.job_manifest()

        made, refused = [], []
        for outs, sandbox_tool in (([("a", None), ("a", None)], False), ([("answer", None)], False),
                                   ([("a", "out/a.txt")], False), ([("a", None)], True), ([("a", "out/a.txt")], True)):
            fresh()
            op.agent(w, "n1", sandbox_tool=sandbox_tool)
            for o, f in outs:
                op.declare_output(w, "n1", o, file=f)
            made.append(job())
        self.assertEqual(made[-1]["spec"]["nodes"][0]["outputs"], [{"name": "a", "file": "out/a.txt"}])
        self.assertEqual(made[-1]["spec"]["nodes"][0]["tools"], [op.SBX])

        fresh()
        op.agent(w, "n1", sandbox_tool=True, outputs=["train", "held"],
                 files={"train": "out/train.jsonl", "held": "out/held.jsonl"})
        op.agent(w, "n2")
        made.append(job())
        self.assertEqual(len(w.routes), 2)
        self.assertEqual(w.routes["n1"]["steps"][-1], {"content": "output of n1"})
        fresh()
        op.agent(w, "p1", outputs=["notes"])
        op.reads(w, "n1", "p1", "notes")
        op.consumer(w, "n1", complains=True)
        made.append(job())
        self.assertEqual(made[-1]["spec"]["nodes"][1]["inputs"], [{"from": "p1", "output": "notes"}])
        self.assertEqual(w.routes["n1"]["steps"], [{"wait": w.outs["agents"]["n1"]["wait"]}])
        fresh()
        op.agent(w, "p1", sandbox_tool=True, outputs=["train", "held"])
        op.recovery(w, "p1", seeFailure=True)
        made.append(job())
        self.assertEqual([o["file"] for o in made[-1]["spec"]["nodes"][0]["outputs"]],
                         ["out/train.jsonl", "out/held.jsonl"])
        fresh()
        op.agent(w, "p1", sandbox_tool=True)
        for o in ("train", "held"):
            cs.set_check(w, f"chk-{o}", "exit 0", measured=False)
            op.declare_output(w, "p1", o, file=f"out/{o}.jsonl", checks=[f"chk-{o}"])
        op.recovery(w, "p1", seeFailure=True)
        made += [w.check_manifest("chk-train"), job()]
        self.assertEqual(made[-1]["spec"]["nodes"][0]["recovery"], {"seeFailure": True})

        fresh()
        op.node(w, "p1")
        op.declare_output(w, "p1", "train")
        op.declare_output(w, "p1", "held")
        op.program(w, "p1", op.program_with_outputs({"train": "a", "held": "b"}, "c"))
        for n, o in (("n1", "train"), ("q1", "held")):
            op.reads(w, n, "p1", o)
            op.consumer(w, n)
        op.reads(w, "q1", "p1")
        made.append(job())
        self.assertEqual(made[-1]["spec"]["nodes"][2]["inputs"], [{"from": "p1", "output": "held"}, {"from": "p1"}])
        p1 = json.loads(json.dumps(w.node_spec("p1")))
        n1 = json.loads(json.dumps(w.node_spec("n1")))
        with mock.patch.object(w, "submit", lambda ms: [{"outcome": "refused"}]):
            doc = w.job_doc("j2", [("p1", p1), ("n1", n1)], model="tm")
            doc["spec"]["nodes"][1]["inputs"] = [{"from": "p1", "output": "test"}]
            made.append(doc)
        fresh()
        op.node(w, "p1")
        w.dataset_inputs["p1"] = [op.INTERNAL_DS]
        op.declare_output(w, "p1", "train")
        op.declare_output(w, "p1", "held", labels={"use": ["evaluation-only"]})
        op.program(w, "p1", op.program_with_outputs({"train": "a", "held": "b"}, "c", before="true"))
        made.append(job())
        spec = {"program": {"image": w.program_image(), "script": "true"}, "tools": [],
                "outputs": [{"name": "public-summary", "labels": {"confidentiality": {"level": "public"}}}]}
        doc = w.job_doc("j2", [("p1", spec)], model="tm")
        doc["spec"]["nodes"][0]["inputs"] = [{"dataset": op.INTERNAL_DS}]
        made.append(doc)
        fresh()
        op.node(w, "p1")
        for src in ("x", "y"):
            op.chooser(w, src)
        w.inputs["p1"] = ["x", "y"]
        op.declare_output(w, "p1", "a")
        op.declare_output(w, "p1", "b")
        op.program(w, "p1", "true")
        for n, o in (("n1", "a"), ("n2", "b")):
            op.reads(w, n, "p1", o)
            op.consumer(w, n)
        made.append(job())
        fresh()
        op.node(w, "p1")
        op.declare_output(w, "p1", "held")
        op.program(w, "p1", "true", kind="derivation")
        op.agent(w, "e1", waits=True, extra={"kind": "effect", "touches": "effect", "appendsTo": "heldout"})
        op.reads(w, "e1", "p1", "held")
        w.approvals_by_me()
        made += [w.policy_manifest(), job()]
        self.assertEqual(made[-1]["spec"]["nodes"][1]["appendsTo"], "heldout")

        fresh()
        op.program(w, "p1", "true")
        op.recovery(w, "p1", amend=True)
        made.append(job())
        for value in (True, False):
            fresh()
            op.agent(w, "p1", outputs=["code"])
            op.recovery(w, "p1", amend=value)
            op.reads(w, "n1", "p1", "code")
            op.consumer(w, "n1", complains=True)
            made.append(job())
        fresh()
        op.agent(w, "p1")
        op.recovery(w, "p1", amend=True)
        cs.set_check(w, "chk-amend", "exit 0", measured=False)
        op.node(w, "p1")["output"] = {"schema": {}, "checks": ["chk-amend"], "strength": "executable"}
        op.reads(w, "n1", "p1")
        op.consumer(w, "n1", complains=True)
        made.append(job())
        fresh()
        op.agent(w, "n1")
        op.recovery(w, "n1", amend=True)
        for src in ("p1", "p2"):
            op.chooser(w, src)
        w.inputs["n1"] = ["p1", "p2"]
        op.extend(w, "n1", [op.answer("a")])
        made.append(job())
        self.assertEqual(made[-1]["spec"]["nodes"][0]["inputs"], [{"from": "p1"}, {"from": "p2"}])
        fresh()
        op.agent(w, "p1", sandbox_tool=True, outputs=["train"], files={"train": "out/train.jsonl"})
        op.recovery(w, "p1", amend=True)
        made.append(job())
        self.assertEqual(made[-1]["spec"]["nodes"][0]["recovery"], {"amend": True})
        for m in made:
            with self.subTest(kind=m["kind"], name=m["metadata"]["name"], spec=json.dumps(m["spec"])[:300]):
                self.assertValid(m)
        for m in refused:
            with self.subTest(refused=json.dumps(m["spec"])[:200]):
                self.assertTrue(list(self.v.iter_errors(m)), "the schema admits a job drome must refuse")

    def test_every_job_of_area_5_23(self):
        """BS-661's program reading an agent's answer and a Dataset, and BS-662's program declaring
        an output, each with the scripts its When sets, built by support/program_commands.py."""
        from support import program_commands as pc
        image = "docker.io/drome-test/program:1"
        made = []
        for build in ("reads", "answers"):
            self.setUp()
            w = self.w
            w.job_name, w.node_name = None, None
            if build == "reads":
                pc.reader_shape(w, "t1", "p1", pc.DS, "notes/a.md", image)
                pc.set_script(w, "t1", pc.reads_script(w, "t1", "other"))
            else:
                pc.declaring_shape(w, "t1", "summary", image)
                pc.set_script(w, "t1", pc.answers_script(
                    w, "t1", {"a1.txt": b'"a"', "a2.txt": b'"b"', "s.txt": b"s\n"},
                    [["drome-output", "answer", "a1.txt"], ["drome-output", "answer", "a2.txt"],
                     ["drome-output", "summary", "s.txt"]]))
            w.complete_nodes = lambda w=w: None  # nothing is registered: the job alone is checked
            while w.before_apply:
                w.before_apply.pop(0)()
            made.append(w.job_manifest())
        nodes = {n["name"]: n for n in made[0]["spec"]["nodes"]}
        self.assertEqual(nodes["t1"]["inputs"], [{"from": "p1"}, {"dataset": pc.DS}])
        self.assertEqual(nodes["p1"]["executes"], "agent")
        self.assertEqual(made[1]["spec"]["nodes"][0]["outputs"], [{"name": "summary"}])
        for m in made:
            with self.subTest(spec=json.dumps(m["spec"])[:300]):
                self.assertValid(m)

    def test_every_manifest_of_fixes_13(self):
        """fixes-13's shapes, as its steps build them: capability retries with and without a pool, and
        seeFailure false, under a policy's maxCapabilityRetries (area 1.17); a contract of drome/json
        (1.16); a program's optional outputs, each checked, read by output (2.8); a Model declaring
        concurrency and timeoutSeconds, and a job's deadline (3.5); a node declaring requests none
        (4.9); policies declaring sessionResponses and readers (4.10, 5.24); a Dataset input declaring
        items (5.21); a Model naming weights alone and a sandbox Tool naming its VM disk alone (5.22);
        Checks declaring cases and a judge, and a policy's adoption of a Model by Checks (7.9); and an
        effect node pre-approved for a target (4.10)."""
        w = self.w
        made = []
        # 1.17 and 1.16
        w.node = {"kind": "derivation", "tools": ["probe-reads"], "model": "tm",
                  "recovery": {"capability": {"retries": 2, "pool": ["tm", "m2"]}, "seeFailure": False},
                  "output": {"schema": {"type": "object", "required": ["answer"]}, "strength": "schema"}}
        w.policy = {"recovery": {"maxCapabilityRetries": 3, "escalationModels": ["tm", "m2"]}}
        made += [w.job_manifest(), w.policy_manifest()]
        w.node = {"kind": "derivation", "tools": [], "model": "tm",
                  "output": {"strength": "executable", "checks": ["drome/json"]}}
        made.append(w.job_manifest())
        # 2.8
        w.node = {"program": {"image": "docker.io/drome-test/program:1", "script": "exit 0"}, "tools": [],
                  "outputs": [{"name": "part-1", "checks": ["chk-any"], "optional": True},
                              {"name": "part-2", "optional": False}]}
        w.extra_nodes = {"r1": {"model": "tm", "tools": []}}
        w.outs["reads"] = {"r1": [{"from": "n1", "output": "part-1"}]}
        w.result = "r1"
        made.append(w.job_manifest())
        w.outs["reads"], w.extra_nodes, w.result = {}, {}, None
        # 3.5, 4.9 and 5.21
        m = w.model_manifest("tm")
        m["spec"]["concurrency"] = 1
        made.append(m)
        w.node = {"kind": "derivation", "tools": ["probe-reads"], "model": "tm", "requests": "none"}
        w.budget["deadlineSeconds"] = 3
        w.dataset_inputs["n1"] = ["ds"]
        w.dataset_items[("n1", "ds")] = "all"
        made.append(w.job_manifest())
        w.budget.pop("deadlineSeconds")
        w.dataset_inputs, w.dataset_items = {}, {}
        # 4.10 and 5.24
        w.policy = {"sessionResponses": "trusted", "approvers": [w.me()],
                    "readers": [{"principal": "p-4711", "people": [w.me()]}]}
        made.append(w.policy_manifest())
        w.node = {"kind": "effect", "tools": ["probe-acts"], "model": "tm",
                  "approval": {"mode": "preApproved", "tools": ["probe-acts"], "targets": ["rig-01"], "count": 1}}
        made.append(w.job_manifest())
        # 5.22
        d = "a" * 64
        made.append({"apiVersion": "drome/v0", "kind": "Model", "metadata": {"name": "m", "version": 1},
                     "spec": {"weights": d, "contextWindow": 32768, "price": {"inputPerMTok": 0, "outputPerMTok": 0}}})
        made.append({"apiVersion": "drome/v0", "kind": "Tool", "metadata": {"name": "t", "version": 1},
                     "spec": {"class": "sandbox", "vm": {"disk": d}}})
        # 7.9
        for spec in ({"cases": "cases-3"}, {"cases": "cases-3", "judge": {"model": "tm"}},
                     {"cases": "cases-3", "judge": {"person": "owner"}},
                     {"cases": "cases-3", "judge": {"model": "tm", "instructions": "M-I"}},
                     {"cases": "cases-3", "judge": {"person": "session"}}):
            w.checks["c3"] = "exit 0"
            w.check_specs["c3"] = spec
            made.append(w.check_manifest("c3", image="docker.io/drome-test/program:1"))
        made.append({"apiVersion": "drome/v0", "kind": "Policy", "metadata": {"name": "policy-j1", "version": 1},
                     "spec": {"approvers": [w.me()], "adoption": [
                         {"kind": "Model", "name": "tm-reg", "cases": [{"check": "c3"}, {"check": "c1"}],
                          "margin": 1}]}})
        for m in made:
            with self.subTest(kind=m["kind"], spec=json.dumps(m["spec"])[:300]):
                self.assertValid(m)
        # BS-684: m1 declares concurrency and timeoutSeconds; the job's deadline is 3 s.
        m = w.model_manifest("tm")
        m["spec"].update(concurrency=1, timeoutSeconds=3)
        self.assertValid(m)


    def test_every_manifest_of_fixes_14(self):
        """fixes-14's shapes, as its support builds them: a program declaring a checkpoint that waits
        (area 1.5, BS-703); j2, its result polling the gate and its branch under a contract of one
        Check, and that Check, which runs until it is signalled (area 5.3, BS-704, BS-705); nodes
        declaring memory, with a wait or a transient retry, and j1's policy with its default resource
        wait (area 7.11); and area 7.10's jobs: a program declaring no output contract, refused as
        submitted and valid as admission completes it, or the built-in drome/json, an agent reading a program's output under a policy that spills, an amending agent
        with a named output in its sandbox and the agent that reads it, a program of width 2 with its
        fuse, each under drome/nonempty, and the result node that relays a Dataset's item under a
        contract of a check, a judge and a person."""
        from support import acceptance as ac
        from support import big_artifacts as ba
        from support import host_memory as hm
        from support import programs
        w = self.w
        image = "docker.io/drome-test/program:1"
        made = []

        def program(script, **more):
            return dict({"program": {"image": image, "script": script}, "tools": ["probe-reads"]}, **more)

        def job(node, extra=None, name="j1", result=None, policy=None):
            w.job_name, w.node_name, w.node = name, "n1", node
            w.extra_nodes = dict(extra or {})
            w.result = result
            w.policy = policy
            got = [w.job_manifest()] + ([w.policy_manifest()] if policy is not None else [])
            w.extra_nodes, w.result, w.policy = {}, None, None
            return got

        # 1.5
        made += job(program(programs.checkpoint_then_wait("n1", "state.json", 7), checkpoint="state.json"))
        # 5.3
        w.checks["c1"] = ac.waits_for_release()
        w.check_specs["c1"] = {}
        made.append(w.check_manifest("c1", image=image))
        result = program(f"{ac.hold_loop('r1')}; {programs.emit(json.dumps('output of r1'))}",
                         tools=["probe-reads", programs.GATE])
        made += job(result, {"b1": program(programs.done(), output={"checks": ["c1"], "strength": "executable"})},
                    name="j2")
        # 7.11
        wait = {"resourceWaitSeconds": hm.DEFAULT_WAIT}
        made += job(program(hm.runs("t1"), resources=hm.wanted(4)), policy=dict(wait))
        made += job(program(hm.runs("t1"), resources=hm.wanted(4, wait=60)), policy=dict(wait))
        made += job(program(hm.runs("t1"), resources=hm.wanted(1),
                            recovery={"transient": {"retries": 1, "backoffSeconds": 0}}), policy=dict(wait))
        self.assertEqual(hm.wanted(4, wait=60), {"memoryMiB": 4096, "maxWaitSeconds": 60})
        # 7.10: a program's output under a built-in Check, or under none
        emits = ba.hands_over(ba.random_of_size(ba.GIB), ba.GIB)
        from support import defaults as df
        none = job(program(emits, output=None))[0]
        self.assertNotIn("output", none["spec"]["nodes"][0])
        self.assertTrue(list(self.v.iter_errors(none)))   # refused as submitted, as BS-48's is
        made.append(df.completed(none, "tester"))
        made += job(program(ba.hands_over(ba.json_string_of_size(ba.GIB), ba.GIB),
                            output={"strength": "executable", "checks": [ba.JSON_CHECK]}))
        # an agent reading a program's 1 GiB, under a policy that spills
        w.inputs = {"n1": ["p1"]}
        made += job({"model": "tm", "tools": []}, {"p1": program(emits, output=dict(ba.NONEMPTY))},
                    policy={"context": {"spill": dict(ba.SPILL)}})
        w.inputs = {}
        # an amending agent and the agent that reads its named output
        w.outs["reads"] = {"n1": [{"from": "p1", "output": "code"}]}
        amending = {"model": "tm", "tools": ["probe-sandbox"], "recovery": {"amend": True},
                    "outputs": [{"name": "code", "file": ba.CODE_FILE}]}
        made += job({"model": "tm", "tools": []}, {"p1": amending})
        w.outs["reads"] = {}
        # a program of width 2 and its fuse
        fuse = {"graphRole": "fuse", "fuse": {"of": "n1", "mode": "select", "judge": "tm"}, "model": "tm",
                "tools": [], "output": dict(ba.NONEMPTY)}
        made += job(program(emits, width=2, output=dict(ba.NONEMPTY)), {ba.FUSE: fuse}, result=ba.FUSE)
        # the result node that relays ds-big's item, under a contract of a check, a judge and a person
        w.dataset_inputs = {"n1": [ba.BIG_DATASET]}
        w.contract["accepts"] = {"checks": ["chk-accept"], "judge": "tm", "person": True}
        made += job(program(f"{programs.UNIT} relay {'a' * 64} {ba.MIB} | head -1; exit 0", tools=[]))
        w.dataset_inputs, w.contract = {}, {}
        w.datasets[ba.BIG_DATASET] = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}
        made.append(w.dataset_manifest(ba.BIG_DATASET))
        # the registering job's Check
        w.checks[ba.WEIGHTS_CHECK] = ba.weights_check_script()
        w.check_specs[ba.WEIGHTS_CHECK] = {}
        made.append(w.check_manifest(ba.WEIGHTS_CHECK, image=image))
        for m in made:
            with self.subTest(kind=m["kind"], name=m["metadata"]["name"], spec=json.dumps(m["spec"])[:300]):
                self.assertValid(m)


    def test_every_manifest_of_fixes_15_v3(self):
        """specs-fixes-15-v3's shapes: BS-722's policy declaring no resource wait and its job, whose
        node declares a run-time limit alone, or with a processor (area 7.12). Areas 7.14's and
        7.15's training nodes are calls of academia's Tool (FS-806), whose shapes
        support/test_academia_tools.py checks."""
        from support import programs
        w = self.w
        made = []

        def job(node, name="j1"):
            w.job_name, w.node_name, w.node = name, "n1", node
            return [w.job_manifest()]

        # 7.12, BS-722
        w.job_name, w.policy = "j1", {}
        made.append(w.policy_manifest())
        for resources in ({"maxRunSeconds": 60}, {"maxRunSeconds": 60, "cpus": 1}):
            made += job({"program": {"image": "docker.io/drome-test/program:1", "script": programs.done()},
                         "tools": ["probe-reads"], "resources": resources})
        w.policy = None
        for m in made:
            with self.subTest(kind=m["kind"], name=m["metadata"]["name"], spec=json.dumps(m["spec"])[:300]):
                self.assertValid(m)

    def test_every_manifest_of_fixes_15_v4(self):
        """specs-fixes-15-v4's shapes: area 1.18's agent and program nodes under drome/json or
        drome/nonempty; area 4.11's Check that exits 3, and n2 reading n1, each on its own route;
        area 5.27's node naming "c1" or "c1@1", the job applied as version 2, and two nodes on a
        Model declaring concurrency 1; area 7.16's node and Check each declaring 2 processors and a
        wait of 60 seconds. BS-740's training node is a call of academia's Tool (FS-806), whose
        shape support/test_academia_tools.py checks."""
        from support import check_grant as cgr
        from support import failed_question as fq
        from support import fenced as fc
        from support import programs
        w = self.w
        image = "docker.io/drome-test/program:1"
        made = []

        def job(node, name="j1", extra=None, inputs=None, version=1):
            w.job_name, w.node_name, w.node = name, "n1", node
            w.extra_nodes = dict(extra or {})
            w.inputs = dict(inputs or {})
            m = w.job_manifest()
            m["metadata"]["version"] = version
            return [m]

        agent = {"kind": "derivation", "model": "tm", "tools": []}
        # 1.18
        for check in ("drome/json", "drome/nonempty"):
            made += job(dict(agent, output={"strength": "executable", "checks": [check]}))
        made += job({"program": {"image": image, "script": programs.emit(fc.fence('{"a": 1}', "json"))},
                     "tools": ["probe-reads"], "output": {"strength": "executable", "checks": ["drome/json"]}})
        # 4.11
        w.checks[fq.CHECK] = fq.errs_writing("M-ERR")
        w.check_specs[fq.CHECK] = {}
        made.append(w.check_manifest(fq.CHECK, image=image))
        made += job(dict(agent, output={"strength": "executable", "checks": [fq.CHECK]}))
        reader = dict(agent, instructions="Answer as you are asked. (drome-test-route n2 x)")
        made += job(reader, extra={"n1": dict(agent, instructions="Answer. (drome-test-route n1 y)")},
                    inputs={"n1": ["n2"]})
        # 5.27
        for named in ("c1", "c1@1"):
            made += job(dict(agent, output={"strength": "executable", "checks": [named]}))
        made += job(dict(agent, instructions="Answer. (route n1)"),
                    extra={"n2": dict(agent, instructions="Answer in one line. (route n2)")},
                    inputs={"n2": ["n1"]}, version=2)
        # 7.16
        w.checks[cgr.CHECK] = "exit 0"
        w.check_specs[cgr.CHECK] = {"resources": {"cpus": 2, "maxWaitSeconds": 60}}
        made.append(w.check_manifest(cgr.CHECK, image=image))
        made += job({"program": {"image": image, "script": programs.emit_unique("n1")}, "tools": ["probe-reads"],
                     "resources": {"cpus": 2, "maxWaitSeconds": 60},
                     "output": {"strength": "executable", "checks": [cgr.CHECK]}})
        w.extra_nodes, w.inputs = {}, {}
        for m in made:
            with self.subTest(kind=m["kind"], name=m["metadata"]["name"], spec=json.dumps(m["spec"])[:300]):
                self.assertValid(m)


    def test_every_manifest_of_fixes_18(self):
        """Fixes-18's new shapes: an acts tool of each risk class BS-933 holds, BS-934's probe-send
        of no target, a node that declares no approval, a pre-approval by count alone (FS-943),
        valid with a tool of a target too, since FS-944's refusal is drome's; tm2 declaring each
        responseLimit (FS-945); and BS-937's Model on Claude Code's wire declaring one, which the
        schema refuses at /spec naming the field, as drome must (FS-946)."""
        import sys
        steps_dir = str(Path(__file__).resolve().parents[1] / "steps")
        if steps_dir not in sys.path:
            sys.path.insert(0, steps_dir)
        import approvals as ap
        from support import claude_code as cc
        from support import limits as support_limits

        class Context:
            pass
        w, c = self.w, Context()
        c.world = w
        for risk in ("delete", "spend", "send-outside", "reboot", "probe"):
            with self.subTest(risk=risk):
                m = self.tool("probe-acts", "acts", riskClass=risk)
                self.assertValid(m)
                self.assertEqual((call_of(m)["class"], call_of(m)["riskClass"]), ("acts", risk))
        send = self.tool("probe-send", "acts", riskClass="send-outside", targetArg=None)
        self.assertValid(send)
        self.assertNotIn("targetArg", call_of(send))
        w.node = {"kind": "effect", "tools": ["probe-acts"], "model": "tm", "approval": {"mode": "each"}}
        ap.no_approval(c, "n1")
        self.assertNotIn("approval", w.job_manifest()["spec"]["nodes"][0])
        self.assertValid(w.job_manifest())
        for tool in ("probe-send", "probe-acts"):
            with self.subTest(pre_approved=tool):
                w.node = {"kind": "effect", "tools": [tool], "model": "tm"}
                ap.pre_approved_by_count(c, "n1", tool, 2)
                job = w.job_manifest()
                self.assertValid(job)
                self.assertNotIn("targets", job["spec"]["nodes"][0]["approval"])
        w.doubles["tm2"] = Endpoint("http://127.0.0.1:9101/v1")
        for field in ("max_completion_tokens", "max_tokens"):
            with self.subTest(responseLimit=field):
                w.response_limits["tm2"] = field
                m = w.model_manifest("tm2")
                self.assertValid(m)
                self.assertEqual(m["spec"]["responseLimit"], field)
        self.assertNotIn("responseLimit", w.model_manifest("tm")["spec"])
        m = cc.registration(support_limits.CC_MODEL, support_limits.CC, cc.VERSION)
        self.assertValid(m)
        m["spec"]["responseLimit"] = "max_tokens"
        errors = list(self.v.iter_errors(m))
        found = [e for e in errors if list(e.absolute_path) == ["spec"] and e.validator == "not"
                 and "responseLimit" in json.dumps(e.schema)]
        self.assertTrue(found, [(list(e.absolute_path), e.validator, e.message[:120]) for e in errors])


if __name__ == "__main__":
    unittest.main()
