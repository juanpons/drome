# SPDX-License-Identifier: Apache-2.0
"""One scenario's world: drome, the doubles, the job being built, and the aliases the scenario
names ("j1", "n1", "c1", "a1"), each resolved from what drome records, never assumed."""
import base64
import copy
import json
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from doubles import control, images, sandbox
from support import kept_requests, programs, reaper, renamed, runtime, server_calls, sockets
from support.client import Api, module
from support.process import ROOT, Drome, note_areas, release_binary, supports
from support.records import Log, name_of, sha256

DEFAULT_ARGS = {"q": 1}   # a call's arguments when the scenario names none
SETTLE_WAIT = 90.0        # the longest a node is waited for after the action under test
QUIET = 10.0              # how long nothing new must happen for a node that does not end
CRASH_WAIT = 90.0         # the longest drome is waited for to stop at a crash point
# A node has not ended while its state is one of these.
RUNNING = {"admitted", "running"}


@dataclass
class Call:
    alias: str
    target: str
    args: object
    nth: int
    is_model: bool


# What apply() answers for each kind it admits (ARCHITECTURE.md, "Shape"): every kind but a Job
# is registered.
OUTCOMES = {"Job": "admitted", "Tool": "registered", "Model": "registered",
            "Policy": "registered", "Secret": "registered", "Skill": "registered",
            "Check": "registered", "Dataset": "registered", "Schedule": "registered",
            "Project": "registered", "Role": "registered"}
REPORTER = "probe-reads"  # the reads tool a program node reports what it saw through
# What a tool's results carry once area 2.5 is built: the closed areas' tools are public and
# trusted (ARCHITECTURE.md, "drome's API, from area 2.5", "For the test session").
TRUSTED_SOURCE = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}
# What a test Tool that no one's model is offered declares once area 1.13 is built, as probe's own
# tools/list entry says it: declared, drome applies it without reading its server (FS-642).
TEST_TOOL_DEFINITION = {"description": "a test tool that records its calls", "parameters": {"type": "object"}}
UNIT_WAIT = 90.0          # the longest a unit is waited for to reach a state
# The notification channel of the base policy, which drome is started with once it builds area
# 4.2: every job needs one (ARCHITECTURE.md, "drome's API, from area 4.2", "For the test session").
BASE_CHANNEL = "base-notify"
# The base policy's question deadline and expiry action, which drome is started with once it
# builds area 4.3: a deadline far beyond any scenario, so that no question of theirs expires
# (ARCHITECTURE.md, "drome's API, from area 4.3", "For the test session"). Ten years.
BASE_DEADLINE = 315360000
# The acceptance contract every job carries unless a scenario declares another (ARCHITECTURE.md,
# "drome's API, from area 5.3", "For the test session"): one check, registered measured, that passes
# every result. From area 5.3 drome runs it on the result node's output.
ACCEPT = "chk-accept"
ACCEPT_PASSES = 'echo "the result is accepted"; exit 0'
ACCEPT_MEASURED = {"falsePositiveRate": 0.01, "validatedCandidates": 1}
# The test tools and the test model a scenario may name for a node before it has registered them:
# the closed areas' Backgrounds register theirs, and area 5.3's scenarios have none.
KNOWN_TOOLS = {"probe-acts": "acts"}
KNOWN_MODEL = "tm"
# The deadline every job declares unless a scenario declares another (ARCHITECTURE.md, "drome's API,
# from area 5.4", "For the test session"): from area 5.4 a deadline is enforced, and one that no
# advance of the test clock reaches keeps the closed areas' jobs from being abandoned mid-scenario.
# Ten years, as the base policy's question deadline is.
JOB_DEADLINE = BASE_DEADLINE


def objects(answer, manifests, expect=True):
    """apply()'s answer, one object per manifest, in order, each as it was expected: {"objects":
    [{"kind", "name", "version", "outcome", "job", "reasons"}]}. A refusal is an answer, not an
    exception, so it is found here and fails the step with drome's reasons. With `expect`
    false, only the answer's shape is checked, for a step that asserts the outcome itself."""
    got = answer.get("objects") if isinstance(answer, dict) else None
    if not isinstance(got, list) or len(got) != len(manifests):
        raise AssertionError(f"apply() answered {answer!r}, not one object per manifest "
                             f"({len(manifests)}) under \"objects\"")
    for m, o in zip(manifests, got):
        what = f"{m['kind']} {m['metadata']['name']}"
        if not isinstance(o, dict) or (o.get("kind"), o.get("name")) != (m["kind"], m["metadata"]["name"]):
            raise AssertionError(f"apply() answered {o!r} for {what}")
        if expect and o.get("outcome") != OUTCOMES[m["kind"]]:
            raise AssertionError(f"drome answered {what} {o.get('outcome')!r}, not "
                                 f"{OUTCOMES[m['kind']]!r}: {o.get('reasons')}")
    return got


class World:
    def __init__(self, tmp):
        self.tmp = Path(tmp)
        self.reaper_mark = reaper.mark()  # every process started from here on is the scenario's (#270)
        # Others may pass through, so that a refusal in BS-310 is the socket's, not the folder's.
        os.chmod(self.tmp, 0o711)
        (self.tmp / "state").mkdir()
        self.drome = Drome(self.tmp / "state", self.tmp / "api.sock", self.tmp / "drome.log")
        self.start_error = None
        self._api = None
        self.doubles = {}        # a tool or model name: its running double
        self.classes = {}        # a tool: its class
        self.versions = {}       # a tool: the version last registered
        self.settings = {}       # a tool: what a scenario added to its manifest
        self.models = []
        self.events = None
        self.job_name = self.node_name = None
        self.node = {}
        self.job_id = None
        self.calls = {}          # an alias: its Call, in the order the scenario named them
        self.first_chunks = None
        self.pause = None
        self.crash_alias = None
        self.attempt_aliases = {}
        self.first_answer = None
        self.that_attempt = self.that_question = None
        self.user = self.connection = None
        # Area 1.2
        self.extra_nodes = {}    # a node beside node_name: its spec, as self.node
        self.sandboxes = {}      # a sandbox tool: {"image", "command"}
        self.policy = None       # the job's Policy spec, when the scenario gives it one
        self.policy_version = 0
        # The name of the job's Policy when a step gives it one, as area 6.1's "loose" (FS-963): a
        # Policy with no placement, whatever the placement the scenario's other steps list.
        self.policy_named = None
        self.script = None       # tm's steps, when a scenario scripts them itself
        self.tm_by = "assistant"
        self.approver = None     # how "ta" answers: None, "allow", "deny", "error", "malformed"
        self.answered = set()
        self.applied = []        # every manifest but a Job applied, in order, for a restart
        self.answer = None       # apply()'s answer for an object a step submitted
        self.attempt_specs = {}  # an attempt alias: (node, n), the node's nth attempt
        self.helper_jobs = []
        self.agent_view = None   # the agent's unit, as a run saw it from outside
        self.expected_refusal = None
        self.presented = None
        self.listeners = []
        self.seam_answer = None
        self.log_before = None
        self.values = {}         # a secret: its value
        self.before_run = None   # what a run needs done first, such as another job's
        self.script_called = None
        self.markers = {}        # a program node: the marker its image holds
        self.search_secret = None
        self.outside = None
        # Area 1.3
        self.marker_values = {}  # a marker alias, "M-I": the random string it stands for
        self.windows = {}        # a model: the context window its manifest declares
        self.model_versions = {}
        self.skills = {}         # a skill: its text
        self.approval_note = None
        self.after_applied = []  # what is to start once the job has its id
        self.others = {}         # a node of a job beside the scenario's own: its spec
        self.watchers = []       # what reads drome while the job runs, stopped at the end
        self.script_calls = None # how many calls the scenario scripted before the final answer
        # Area 1.4
        self.emitted = {}        # a program node: the bytes its script hands over as its output
        self.checks = {}         # a Check: the script it runs over /run/drome/output
        self.check_versions = {}
        self.kill_watch = None   # what kills a unit as soon as its attempt emits (BS-51)
        # Area 1.5
        self.prices = {}         # a model: its manifest's price, when a scenario gives it one
        self.timeouts = {}       # a model: its manifest's timeoutSeconds
        self.model_scripts = {}  # a model: {"steps", "by", "cycle"}, scripted beside the node's own
        self.model_setup = []    # (model, control, body): faults and usage, set when tm is scripted
        self.tm_cycle = False    # the node's model repeats its script for ever
        self.final_text = None   # the node's model's final answer, when not the default
        self.stall = None        # how long after its unit was killed an attempt was seen stalled
        # Area 2.1
        self.inputs = {}         # a node: the nodes whose outputs it declares as inputs, in order
        self.reading = set()     # program nodes that read their declared inputs before they emit
        self.producers = {}      # a program node: {"history": marker value, "emit": script}
        self.output_markers = {} # a node: the marker alias its published output holds
        self.published = []      # the nodes whose publication the action under test waited for
        self.held = None         # a reference a scenario holds: {"node", "reference", "data"}
        self.resolution = None   # what resolving a reference answered: {"reference", "data"}
        # Area 2.2
        self.input_types = {}    # (node, producer): the JSON Schema the node's input declares
        self.refusal_names = []  # what a refusal's reasons must name, for a job refused for an edge
        self.attempt_holds = []  # the nodes whose attempts the hold-attempt seam holds
        # Area 2.3
        self.choices = {}        # a producer that asks what to hand over: the text it is told now
        self.deterministic = set()  # program nodes whose output never changes
        self.history = {}        # a node: the bytes of each output it published, in order
        self.tm_numbered = False # the model numbers its final answers, so that each differs
        self.before = None       # a node's reference and bytes before it was re-derived
        self.rederived = None    # the node the action under test re-derived
        self.offered = None      # the question offering a compensation, once it is open
        # Area 2.4
        self.routes = {}         # an agent node beside the scenario's: its own script on the model
        self.during_run = []     # what a run does once the job is admitted, before it settles
        self.that_node = None    # the node of that_attempt, when it is not the scenario's node
        # Area 2.5
        self.built = None        # the areas drome says it has built, once asked
        self.datasets = {}       # a Dataset: its declared labels, or None for none
        self.dataset_versions = {}
        self.imported = {}       # a Dataset: the digests of the items imported into it, in order
        self.dataset_inputs = {} # a node: the Datasets it declares as inputs, in order
        self.dataset_items = {}  # (node, Dataset): the `items` its input declares, "current" or "all"
        self.model_inputs = {}   # a node: the Models whose weights it declares as inputs (area 7.4)
        self.placement = None    # {"level", "models", "remote"}: what the policy's placement lists
        self.call_defaults = {}  # a tool: a call's arguments when the scenario names none
        self.declassify_answer = None  # how "ta" answers a declassification: None or "allow"
        self.that_artifact = None  # the digest a step about "that artifact" or "that output" means
        # Area 3.1
        self.result = None       # the job's result node, when it is not the node named first
        self.min_reasons = 1     # how many reasons a refusal must give, at least
        self.fan = None          # the fanned-out node's branches, as support/fanout.py drives them
        # Area 3.2
        self.check_specs = {}    # a Check: what its manifest declares beside how it runs
        self.model_endpoints = {}  # a model: the endpoint its manifest names, when not its double's
        self.before_apply = []   # what is to be settled once every Given has run, before a submission
        self.cascade = {}        # what area 3.2's steps note of the fuse as they set it up
        # Area 3.3
        self.registration_names = []  # what a refused registration's reasons must name
        # Area 4.1
        self.before_when = []    # what a Given leaves to be done once every Given has run
        self.leases = {}         # what area 4.1's steps note of claims, leases and the fence
        # Area 4.2
        self.agent = None        # the scheduling agent's user, when drome is started with one
        self.with_channel = True # whether drome is started with the base policy's channel
        self.channel = None      # the base policy's channel, once drome is started with one
        self.channel_registered = False
        self.qa = {}             # what area 4.2's steps note of questions, routes and answers
        # Area 4.3
        self.with_expiry = True  # whether drome is started with the base policy's deadline and expiry
        # Area 4.4
        self.growth = {}         # what area 4.4's steps note of routes, creations and rounds
        # Area 4.5
        self.coverage_expected = None  # a producer: the strength its edge must be reported with
        self.job_report = None   # what report(job) answered, once a step read it
        # Area 4.6
        self.inbox = {}          # what area 4.6's steps note of offers, reads of the inbox and waits
        # Area 5.1
        self.members = {}        # a caller beside the owner: {"kinds", "tools"}, its members entry
        self.members_path = None # the members file drome is started with, once a scenario has one
        self.declarer = None     # the user a Job is submitted as, when it is not the tests' own
        self.front = {}          # what area 5.1's steps note of manifests, surfaces and answers
        # Area 5.2
        self.layers = {}         # what area 5.2's steps note of policies, versions and connections
        # Area 5.3
        self.contract = {}       # the job's `accepts` and `result`, when a scenario declares its own
        self.sealed = {}         # what area 5.3's steps note of decisions, questions and digests
        # Area 5.4
        self.budget = {}         # what a scenario declares of the job's budget: costCapUsd, deadlineSeconds
        self.objective = None    # the job's objective, {"maximise", "within"}, when a scenario declares one
        self.spend = {}          # what area 5.4's steps note of spend, nodes and the stop
        # Area 5.5
        self.reapply = {}        # what area 5.5's steps note of the job's nodes, versions and answers
        # Area 5.8
        self.sched = {}          # what area 5.8's steps note of schedules, their firings and runs
        # Area 6.1
        self.proj = {}           # what area 6.1's steps note of projects, jobs and their answers
        self.owner_mode = False  # whether drome is started with --owner: callers beside the tests' own are no owner
        self.project_specs = {}  # a Project a step declared itself: its spec, its tools "*" still to be listed
        self.project_extra = {}  # what a project of the members gets beside them, such as its policy
        self.project_declared = {}  # a Project: (the version last registered, the spec it holds)
        # Area 6.2
        self.between = {}        # what area 6.2's steps note of exports, imports and outside objects
        # Area 6.3
        self.caches = {}         # a model: its manifest's `cache`, when a scenario declares one
        self.cache = {}          # what area 6.3's steps note of tg, srv, the projects and their jobs
        # Area 6.5
        self.erasure = {}        # what area 6.5's steps note of the survey, the erasure, its hosts and requests
        # Area 7.1
        self.series = {}         # what area 7.1's steps note of ds-history, ap1, its appends and jr
        # Area 7.2
        self.adoption = {}       # what area 7.2's steps note of sk-br, g1, its candidates, the comparison and m-ft
        self.project = None      # the project a manifest of apply() that names none goes into (BS-321)
        # Area 7.3
        self.res = {}            # what area 7.3's steps note of h1, the nodes' resources, their jobs and units
        # Area 8.1
        self.roles = {}          # what area 8.1's steps note of Roles, their versions and the answers to them
        # Area 8.2
        self.templates = {}      # what area 8.2's steps note of Templates, their versions, jobs and answers
        # Area 9.1
        self.agora = {}          # what area 9.1's steps note of Conversations, members, their jobs and posts
        # Area 1.6
        self.asked = {}          # a model: what its endpoint is asked for, when not its own name
        # fixes-7
        self.no_tool_calls = set()  # the models whose Model declares toolCalls false (FS-510)
        self.no_tool_calls_answer = None  # drome's answer to BS-467's job
        # fixes-18
        self.response_limits = {}  # a model: the responseLimit its Model declares (FS-945)
        # Issues #128 and #129
        self.slow = {}           # a model: the seconds between two chunks of its answers
        self.cancelled_at = None # the wall-clock time just before cancel(job) was called
        self.within = None       # the seconds a "within n seconds" step after a cancellation gave
        self.running = {}        # a node: the attempt "<node> is running" waited for
        # Area 1.8
        self.limits = {}         # what area 1.8's steps note: the response a model cuts at its length
        self.beside = {}         # an agent node beside the scenario's, on its model: the text of its
                                 # route, by which it follows the scenario's script, counted apart
        # The contract's decision, held (ARCHITECTURE.md, "Holding the contract's decision, a seam")
        self.hold_contract = False  # whether every job submitted is armed with the hold; environment.py
        self.held_jobs = set()   # the jobs whose acceptance decision the harness holds, by name
        # Area 1.11
        self.claude = {}         # what area 1.11's steps note: the fake claude, its script, the Models on
                                 # Claude Code's wire (support/claude_code.py)
        # Area 5.16
        self.after = {}          # what area 5.16's steps note of the result, its gate, e1, the follow
        # Areas 2.6 and 2.7
        self.outs = {}           # what their steps note of agents' routes and scripts, named outputs,
                                 # the inputs that name one, and the calls made (support/outputs.py)
    # --- drome

    def start(self):
        """Starts drome for the scenario. A failure is kept, and given by the first step that
        needs drome: the client first, then the binary and its socket."""
        try:
            module()
        except AssertionError as e:
            self.start_error = str(e)
            return
        try:
            self.drome.base = self.base_flags(self.drome.bin)
            self.drome.start()
            self.note_build(self.first_answer_of(lambda api: api.raw.build()))
            flags = self.base_flags(self.drome.bin)
            if flags != self.drome.base:
                # build() named an area whose flags --help did not show: started again with them.
                self.drome.stop()
                if self.drome.socket.exists():
                    self.drome.socket.unlink()
                self.drome.base = flags
                self.drome.start()
                self.first_answer_of(lambda api: api.raw.build())
        except AssertionError as e:
            self.start_error = str(e)
        except Exception as e:  # noqa: BLE001 - kept for the first step, never raised here
            self.start_error = f"drome not reachable: {type(e).__name__}: {e}"

    def note_build(self, got):
        areas = got.get("areas") if isinstance(got, dict) else None
        if isinstance(areas, list):
            note_areas(self.drome.bin, areas)
            renamed.note(areas)

    def base_flags(self, bin):
        """What every scenario's drome is started with, as far as the binary takes it: the base
        policy's channel, `--notify`, and for area 4.2's scenarios the scheduling agent,
        `--scheduling-agent` (ARCHITECTURE.md, "drome's API, from area 4.2"); and the base
        policy's question deadline and expiry action, `--question-deadline` and `--on-expiry
        fail` (area 4.3). A drome that does not take them yet is started as before, so that the
        closed areas pass as they did and the areas being built fail at what is not built."""
        flags = []
        self.channel = BASE_CHANNEL if self.with_channel and supports(bin, "--notify") else None
        if self.channel:
            flags += ["--notify", self.channel]
        if self.agent and supports(bin, "--scheduling-agent"):
            flags += ["--scheduling-agent", self.agent]
        if self.with_expiry and supports(bin, "--question-deadline"):
            flags += ["--question-deadline", str(BASE_DEADLINE), "--on-expiry", "fail"]
        if self.members_path:
            # Who may declare what (area 5.1): a scenario that gives a caller an entry needs it.
            if not supports(bin, "--members"):
                raise AssertionError("not implemented: drome serve takes no --members, which "
                                     "says who may declare what")
            flags += ["--members", str(self.members_path)]
        if self.owner_mode:
            # Who may declare what, from area 6.1: the callers beside the tests' own are members of
            # the Projects the owner declares, and no owner.
            if not supports(bin, "--owner"):
                raise AssertionError("not implemented: drome serve takes no --owner, which names "
                                     "the one caller who declares Projects")
            flags += ["--owner", self.me()]
        return flags

    def member(self, user, kinds, tools, project=None):
        """`user` a caller of drome with a members entry of its own, as `drome serve --members`
        names it: the kinds it may write and the tools its jobs may grant, and, from area 5.5, the
        project it belongs to (`default` when omitted). drome is started again with the file, which
        it reads at start and does not reload, before any job is admitted; the tests' own user
        stays the owner. `sa` is also the scheduling agent."""
        self.members_with({user: (kinds, tools, project)})

    def members_with(self, entries):
        """Several callers at once, {user: (kinds, tools, project)}, with one start of drome."""
        from support import frontdoor
        wanted = {}
        for user, (kinds, tools, project) in entries.items():
            entry = {"kinds": list(kinds), "tools": list(tools)}
            if project:
                entry["project"] = project
            wanted[user] = entry
        if self.projects_built():
            # From area 6.1 a members file is a set of Project declarations, made by the owner
            # (ARCHITECTURE.md, "drome's API, from area 6.1", "For the test session").
            from support import projects
            self.members.update(wanted)
            if "sa" in wanted and self.agent != "sa":
                self.agent = "sa"
                self.owner_mode = False
            projects.ensure_owner(self)
            projects.declare_all(self)
            return
        if self.members_path and all(self.members.get(u) == e for u, e in wanted.items()):
            return
        self.members.update(wanted)
        user = "sa" if "sa" in wanted else None
        self.members_path = frontdoor.write_members(self.tmp / "members.json", self.me(),
                                                    self.members)
        if user == "sa":
            self.agent = "sa"
        self.reconfigure(channel=self.with_channel, agent=self.agent, expiry=self.with_expiry)

    def projects_built(self):
        """Whether drome builds area 6.1, whose Projects replace the members file and the project
        policy flag. The closed areas' scenarios run as they did before it is."""
        return "6.1" in self.areas_built()

    def asks_model(self, name=None):
        """Whether a Model at an endpoint declares `model`, what that endpoint is asked for: once
        drome builds area 1.6, which requires it, and before then never, since drome refuses the
        field (ARCHITECTURE.md, "drome's API, from area 1.6", "What the tests need"). A model a
        scenario gives its own `model`, as area 1.6's do, declares it whatever drome builds. With no
        drome of its own, as in the manifests' self-test, every manifest is built as it is once 1.6
        is, since that is what SCHEMA.yaml validates."""
        if name in self.asked:
            return True
        if not isinstance(self._api, Api) and not (self._api is None and self.drome.alive()):
            return True
        return "1.6" in self.areas_built()

    def asked_model(self, name, spec):
        """`spec`, a Model's at an endpoint, with the `model` it asks for, when it declares one:
        its own name unless a scenario gave another."""
        if self.asks_model(name):
            spec["model"] = self.asked.get(name, name)
        return spec

    def placed(self, manifest):
        """From area 6.1 the harness's tools and models are the owner's declarations into
        `shared`, so that an unqualified name resolves to them from every project (ARCHITECTURE.md,
        "drome's API, from area 6.1", "For the test session")."""
        if manifest["kind"] in ("Tool", "Model") and self.projects_built():
            manifest["metadata"]["project"] = "shared"
        return manifest

    def tool_names(self):
        """The tools a member that may use every tool is listed with: a Project's member lists
        tools by name, and has no wildcard (SCHEMA.yaml, projectSpec)."""
        return sorted(self.classes)

    def synced(self):
        """The Projects as the callers and the tools now registered need them, once drome has any:
        a member entry that listed every tool lists those registered since."""
        if self.owner_mode or self.project_declared:
            from support import projects
            projects.declare_all(self)

    def declare(self, manifests):
        """apply() as the scenario's declarer: a Job goes to drome as that user, who is not the
        tests' own, the way it reaches drome from a person's session; anything else is the
        owner's, the tests' own user."""
        if self.declarer and all(m["kind"] == "Job" for m in manifests):
            from support import answerers, frontdoor
            got = answerers.call(self.drome.socket, self.declarer, "apply", manifests)
            if "refused" in got:
                r = got["refused"]
                answer = {"error": r.get("error"), "reasons": r.get("reasons")}
            else:
                answer = got["ok"]
            return {"objects": frontdoor.as_objects(answer, manifests)}
        return self.api.apply(manifests)

    def reconfigure(self, channel=True, agent=None, expiry=True):
        """drome started again over the same state, before any job is admitted: with or without
        the base policy's channel, with `agent` as its scheduling agent or none, and with or
        without the base policy's question deadline and expiry action. What the scenario
        registered stays registered, since the state is kept."""
        if self.job_id:
            raise AssertionError("drome cannot be started again once the scenario's job is admitted")
        self.drome.stop()
        if self.drome.socket.exists():
            self.drome.socket.unlink()
        self.with_channel, self.agent, self.with_expiry = channel, agent, expiry
        self.start_error, self._api, self.built = None, None, None
        self.start()
        if self.start_error:
            raise AssertionError(f"drome started again: {self.start_error}")

    def ensure_channel(self):
        """The base policy's channel, a test channel that records every call, registered before
        the first job or policy that needs it: a reads tool of the test's own, kept out of the
        scenario's tools, so that no placement a scenario declares lists it."""
        if not self.channel or self.channel_registered:
            return
        self.channel_registered = True
        if self.channel not in self.doubles:
            self.doubles[self.channel] = control.probe(self.channel)
        spec = {"class": "reads", "endpoint": self.doubles[self.channel].endpoint}
        if "2.5" in self.areas_built():
            spec["source"] = dict(TRUSTED_SOURCE)
        self.declare_definition(spec)
        self.apply([self.placed({"apiVersion": "drome/v0", "kind": "Tool",
                                 "metadata": {"name": self.channel, "version": 1},
                                 "spec": server_calls.listed(spec, self.channel)})])

    def declare_definition(self, spec):
        """`spec` with the test Tool's description and parameters, once area 1.13 is built: else
        drome reads its server's tools/list when it is applied (FS-641), a connection no call
        records, and refuses it if the server does not list its name (FS-642)."""
        if "1.13" in self.areas_built():
            spec.update(json.loads(json.dumps(TEST_TOOL_DEFINITION)))
        return spec

    def first_answer_of(self, ask):
        """What drome first answers ask(api) with, once its socket answers at all."""
        api = Api(self.drome.socket)

        def once():
            try:
                return ask(api)
            except api.drome.NotReachable:
                raise
            except Exception as e:  # noqa: BLE001 - an answer, though not a good one
                return e
        answer = self.drome.wait_answer(once, api.drome.NotReachable)
        if isinstance(answer, Exception):
            raise AssertionError(f"drome's first answer was {type(answer).__name__}: {answer}")
        return answer

    def serve_with(self, extra):
        """drome started again, before the scenario has given it anything, with `extra` added to
        its command, such as `--gpus 1` (ARCHITECTURE.md, "Resources, as far as the fence needs
        them")."""
        if self.applied or self.job_id:
            raise AssertionError(f"drome cannot be started with {' '.join(extra)} once the "
                                 "scenario has given it something")
        self.drome.stop()
        if self.drome.socket.exists():
            self.drome.socket.unlink()
        self.drome.extra = list(extra)
        self.start_error, self._api, self.built = None, None, None
        self.start()
        if self.start_error:
            raise AssertionError(f"drome started with {' '.join(extra)}: {self.start_error}")

    def flush_givens(self):
        """Does what a Given left to be done once every Given has run, such as admitting the job
        and then stopping its runner's renewals, when a later Given still adds to the job (BS-269).
        Called by each step that needs it done: the test clock's steps. A hook would turn its
        failure, such as a seam not built yet, into an error rather than a failed step."""
        while self.before_when:
            self.before_when.pop(0)()

    @property
    def api(self):
        module()
        if self.start_error:
            raise AssertionError(self.start_error)
        if not self.drome.alive():
            raise self.drome.not_reachable("drome is not running")
        if self._api is None:
            self._api = Api(self.drome.socket)
        return self._api

    def qualify(self, manifests):
        """With `project` set, every manifest that names no project is declared into it: once the
        tests' own user is a member of several projects, drome refuses one that names none
        (project-required). Unset, as in every scenario but BS-321's, nothing changes."""
        if self.project:
            for m in manifests:
                m["metadata"].setdefault("project", self.project)
        return manifests

    def apply(self, manifests):
        self.qualify(manifests)
        if any(m["kind"] in ("Job", "Policy") for m in manifests):
            self.ensure_channel()
        self.ensure_contract_checks(manifests)
        self.hold_decisions(manifests)
        got = objects(self.declare(manifests), manifests)
        self.applied += [m for m in manifests if m["kind"] != "Job"]
        return got

    def submit(self, manifests):
        """apply(), its answer kept whatever the outcome, for a step that asserts it."""
        self.qualify(manifests)
        if any(m["kind"] in ("Job", "Policy") for m in manifests):
            self.ensure_channel()
        self.ensure_contract_checks(manifests)
        self.hold_decisions(manifests)
        got = objects(self.declare(manifests), manifests, expect=False)
        self.applied += [m for m, o in zip(manifests, got)
                         if m["kind"] != "Job" and o.get("outcome") == "registered"]
        self.answer = got
        return got

    def hold_acceptance(self, job, release=False):
        """The seam hold-acceptance on the job, by its manifest name, so that it can be armed before
        the job is applied; with `release`, the decision runs on what was held."""
        return self.api.seam("hold_acceptance", job, release=release)

    def hold_decisions(self, manifests):
        """From area 5.3, a job whose result node publishes is decided by its contract and, if it
        passes, discharged, which ends the job's other attempts (FS-262). The scenarios of the
        earlier areas rely on a job that stays alive, so the harness holds the decision of every job
        it submits, before it is applied, and never releases it (ARCHITECTURE.md, "Holding the
        contract's decision, a seam"). Not for a scenario of area 5.3 or 5.4, which exercise the
        contract (environment.py), nor in the release build, which refuses every seam, nor before
        drome builds 5.3, which has no decision to hold."""
        if not self.hold_contract:
            return
        names = [m["metadata"]["name"] for m in manifests
                 if m["kind"] == "Job" and m["metadata"]["name"] not in self.held_jobs]
        if not names or "5.3" not in self.areas_built():
            return
        for name in names:
            self.hold_acceptance(name)
            self.held_jobs.add(name)

    def ensure_contract_checks(self, manifests):
        """The Checks a Job's acceptance contract names, registered before the Job reaches drome:
        ACCEPT, which every job carries unless a scenario says otherwise, as a measured Check that
        passes every result, and any other Check a scenario has defined and not yet registered. A
        Check a scenario registered itself, or one it changes before the Job is submitted, is
        registered as its step says: this only fills what is not there."""
        for m in manifests:
            if m["kind"] != "Job":
                continue
            for name in ((m.get("spec") or {}).get("accepts") or {}).get("checks") or []:
                if name == ACCEPT and name not in self.checks:
                    self.checks[name] = ACCEPT_PASSES
                    self.check_specs.setdefault(name, dict(ACCEPT_MEASURED))
                if name in self.checks and name not in self.check_versions:
                    self.apply([self.check_manifest(name)])

    def ensure_default_check(self):
        """ACCEPT, registered, while the job carries the default contract: for a Job that reaches
        drome through a surface, or at a moment, that World.apply does not."""
        if self.contract.get("accepts") is None and ACCEPT not in self.check_versions:
            self.ensure_contract_checks([{"kind": "Job", "spec": {"accepts": {"checks": [ACCEPT]}}}])

    def ensure_known(self):
        """A node granted a test tool, or run on the test model, that the scenario never
        registered: area 5.3's scenarios have no Background, so the tool and the model are
        registered as the closed areas' Backgrounds register them."""
        nodes = [(self.node_name, self.node)] + list(self.extra_nodes.items())
        for _, spec in nodes:
            for tool in spec.get("tools") or []:
                if tool in KNOWN_TOOLS and tool not in self.classes:
                    self.register_tools([(tool, KNOWN_TOOLS[tool])])
            if spec.get("model") == KNOWN_MODEL and KNOWN_MODEL not in self.models:
                self.register_model(KNOWN_MODEL)

    # --- tools, models, the job

    def register_tools(self, pairs):
        self.api  # noqa: B018 - drome must be there before anything is set up for it
        for tool, cls in pairs:
            self.classes[tool] = cls
            if cls == "sandbox":
                try:
                    sandbox.ensure_image()
                except sandbox.Unavailable as e:
                    raise AssertionError(f"probe-sandbox cannot be set up on this host: {e}")
                self.watch_execs()
            else:
                self.doubles[tool] = control.probe(tool)
            self.register_tool(tool)

    def watch_execs(self):
        """containerd's exec events, from now until the scenario ends."""
        if self.events is None:
            try:
                self.events = sandbox.Events()
            except sandbox.Unavailable as e:
                raise AssertionError(f"containerd's events cannot be watched on this host: {e}")

    def add_tool(self, tool, cls, settings=None, register=True):
        """A tool of the scenario's own, beyond the Background's: a probe double at an endpoint
        of its own, unless it is a sandbox tool, which runs in the image its step gives."""
        self.api  # noqa: B018
        self.classes[tool] = cls
        self.settings[tool] = dict(settings or {})
        if cls != "sandbox" and tool not in self.doubles:
            self.doubles[tool] = control.probe(tool)
        if register:
            return self.register_tool(tool)

    def tool_manifest(self, tool):
        """A Tool manifest. A setting whose value is None removes that field: a tool with no
        compensation declared, or no target argument. A tool at an endpoint is a server Tool
        listing one call of its own name, the name its double lists, and its class, risk class,
        compensation, idempotency key and target argument are that call's (area 11.1, FS-870 and
        FS-871; support/server_calls.py); a sandbox Tool is one of drome's own and lists none."""
        cls = self.classes[tool]
        spec = {"class": cls} if cls else {}
        if cls == "sandbox":
            spec["sandbox"] = dict(self.sandboxes.get(tool) or
                                   {"image": sandbox.IMAGE, "command": list(sandbox.COMMAND)})
        else:
            spec["endpoint"] = self.doubles[tool].endpoint
        if cls in ("acts", None):  # no class is acts (FS-26), and needs what acts needs
            spec["riskClass"] = "probe"
            spec["compensation"] = {"reason": "a test tool: its act changes nothing outside it"}
        if "2.5" in self.areas_built():
            spec["source"] = dict(TRUSTED_SOURCE)
        spec.update(self.settings.get(tool, {}))
        spec = {k: v for k, v in spec.items() if v is not None}
        self.versions[tool] = self.versions.get(tool, 0) + 1
        return self.placed({"apiVersion": "drome/v0", "kind": "Tool",
                            "metadata": {"name": tool, "version": self.versions[tool]},
                            "spec": server_calls.listed(spec, tool)})

    def register_tool(self, tool):
        self.apply([self.tool_manifest(tool)])
        self.synced()

    def range_reasons(self):
        """How many reasons a job whose width is a range is refused with, at least: a range is
        refused for what is wrong with its maximum and, until area 5.4 builds ranges, for being a
        range (ARCHITECTURE.md, "drome's API, from area 5.4")."""
        return 1 if "5.4" in self.areas_built() else 2

    def areas_built(self):
        """The areas drome's build() names (ARCHITECTURE.md, "Shape"). A tool declares its
        `source` only once area 2.5 is built: before, drome refuses the field as not built, and
        the closed areas' scenarios must pass as they did. With no drome to ask, as in the
        manifests' self-test, every area counts as built."""
        if self.built is None:
            if self._api is None and not self.drome.alive():
                return {"2.5"}
            ask = getattr(self.api, "build", None)
            if ask is None:  # an API of a self-test, which says nothing of what is built
                self.built = {"2.5"}
                return self.built
            got = ask()
            self.built = set(map(str, (got or {}).get("areas") or [])) if isinstance(got, dict) else set()
        return self.built

    def target_arg(self, tool):
        arg = (self.settings.get(tool) or {}).get("targetArg")
        if not arg:
            raise AssertionError(f"{tool} names no target argument, so a call cannot be at a target")
        return arg

    def register_model(self, name):
        self.api  # noqa: B018
        if name in (self.claude.get("models") or {}):
            # A Model on Claude Code's wire, which no tm serves (area 1.11).
            from support import claude_code
            claude_code.register(self, name, **{k: v for k, v in self.claude["models"][name].items()})
            return
        if name not in self.doubles:
            self.doubles[name] = control.model()
            self.models.append(name)
        self.apply([self.model_manifest(name)])

    def model_manifest(self, name):
        """Its context window is 32768 tokens unless the scenario says otherwise: from area 1.3,
        that is the budget of every node declaring none, under a policy declaring no default
        (FS-68). Its endpoint is its double's, unless a scenario pointed it elsewhere, as at a
        model that cannot be reached (area 3.2). From area 1.6 it declares the `model` it asks for,
        its own name unless a scenario gives another (asked_model)."""
        self.model_versions[name] = self.model_versions.get(name, 0) + 1
        spec = {"endpoint": self.model_endpoints.get(name) or self.doubles[name].endpoint,
                "contextWindow": self.windows.get(name, 32768),
                "price": dict(self.prices.get(name) or {"inputPerMTok": 0, "outputPerMTok": 0})}
        if name in self.timeouts:
            spec["timeoutSeconds"] = self.timeouts[name]
        if name in self.caches:
            spec["cache"] = copy.deepcopy(self.caches[name])
        if name in self.no_tool_calls:
            spec["toolCalls"] = False
        if name in self.response_limits:
            spec["responseLimit"] = self.response_limits[name]
        self.asked_model(name, spec)
        return self.placed({"apiVersion": "drome/v0", "kind": "Model",
                            "metadata": {"name": name, "version": self.model_versions[name]},
                            "spec": spec})

    def skill_manifest(self, name):
        return {"apiVersion": "drome/v0", "kind": "Skill", "metadata": {"name": name, "version": 1},
                "spec": {"text": self.skills[name]}}

    def marker(self, alias):
        """The random string a marker alias stands for, made the first time it is named."""
        if alias not in self.marker_values:
            self.marker_values[alias] = f"{alias}-{programs.nonce()}"
        return self.marker_values[alias]

    def model(self):
        if not self.models:
            raise AssertionError("the scenario registered no test model for its agent node")
        return self.node.get("model") or self.models[0]

    def final_answer(self):
        return self.final_text if self.final_text is not None else f"output of {self.node_name}"

    def job_manifest(self):
        """The least SCHEMA.yaml allows (ARCHITECTURE.md, "What a manifest may carry early"): an
        agent node carries the instructions, task and model the schema requires of it, and a
        field a scenario does not declare is left out, so a job of area 1.1 is what it was.
        test_manifests.py validates it, and every other manifest here, against SCHEMA.yaml."""
        nodes = [(self.node_name, self.node)] + list(self.extra_nodes.items())
        doc = self.job_doc(self.job_name, nodes,
                           self.policy_name() if self.policy is not None else None)
        if self.result and any(n == self.result for n, _ in nodes):
            doc["spec"]["result"] = self.result
        if "result" in self.contract:  # a scenario that names none, or a node the job lacks
            if self.contract["result"] is None:
                del doc["spec"]["result"]
            else:
                doc["spec"]["result"] = self.contract["result"]
        doc["spec"]["budget"].update(self.budget)
        if self.objective:
            doc["spec"]["objective"] = copy.deepcopy(self.objective)
        for entry in doc["spec"]["nodes"]:
            inputs = [self.input_entry(entry["name"], n) for n in self.inputs.get(entry["name"]) or []]
            # A Dataset input names `items` where the scenario says (fixes-13, FS-691).
            inputs += [dict({"dataset": d}, **({"items": self.dataset_items[(entry["name"], d)]}
                                               if (entry["name"], d) in self.dataset_items else {}))
                       for d in self.dataset_inputs.get(entry["name"]) or []]
            inputs += [{"model": m} for m in self.model_inputs.get(entry["name"]) or []]
            # An input naming a node's output, or its final answer beside one (areas 2.6 and 2.7).
            inputs += [dict(e) for e in (self.outs.get("reads") or {}).get(entry["name"]) or []]
            if inputs:
                entry["inputs"] = inputs
        return doc

    def input_entry(self, node, src):
        """An input names its producer, and the type it expects when the scenario gives one
        (area 2.2): a JSON Schema, checked against the producer's contract at admission."""
        entry = {"from": src}
        if (node, src) in self.input_types:
            entry["type"] = self.input_types[(node, src)]
        return entry

    def complete_nodes(self):
        """What a job needs that a scenario leaves to the tests, before it is built. A node given
        neither a model nor a program is a program node when the scenario registered no model, as
        area 2.2's Background does not: it hands over an output and ends. A program granted
        REPORTER, through which programs report, has REPORTER registered if the scenario did not
        register it itself. What a step left to be settled once every Given has run is settled
        first, once (area 3.2). A model that is only a fuse's judge is not one a node runs on,
        as area 3.3's Background registers "tj" alone: the fanned-out node is then a program
        too, and the judge receives only the fuse's requests."""
        self.ensure_known()
        while self.before_apply:
            self.before_apply.pop(0)()
        nodes = [(self.node_name, self.node)] + list(self.extra_nodes.items())
        judges = {(spec.get("fuse") or {}).get("judge") for _, spec in nodes}
        if not [m for m in self.models if m not in judges]:
            for name, spec in nodes:
                if not spec.get("program") and not spec.get("model"):
                    self.program(name)
        if any(REPORTER in (spec.get("tools") or []) for _, spec in nodes):
            self.ensure_reporter()

    def ensure_reporter(self):
        """REPORTER, running and registered, of class reads, unless it already is."""
        if REPORTER not in self.doubles:
            self.add_tool(REPORTER, "reads")
        return self.doubles[REPORTER]

    def job_doc(self, name, nodes, policy=None, model=None):
        # A contract of nothing, {}, is declared as it is (BS-183).
        accepts = self.contract.get("accepts")
        spec = {"nodes": [self.node_entry(n, node, model) for n, node in nodes],
                "result": nodes[0][0],
                "accepts": copy.deepcopy(accepts if isinstance(accepts, dict) else {"checks": [ACCEPT]}),
                "budget": {"costCapUsd": 1000, "deadlineSeconds": JOB_DEADLINE}}
        if self.contract.get("accepts") is False:  # a job that declares no contract (BS-183)
            del spec["accepts"]
        if policy:
            spec["policy"] = policy
        return {"apiVersion": "drome/v0", "kind": "Job",
                "metadata": {"name": name, "version": 1}, "spec": spec}

    def node_entry(self, name, node, model=None):
        """The node's output contract is the least the schema allows unless the scenario gives it
        one (area 1.4); None leaves it out, as a node that declares none (BS-48). An agent node
        naming a Role (area 8.1) carries its task and only what else the scenario declares of it,
        since what it leaves out its Role gives it; a program node naming one is refused by the
        schema, and is built so for the scenario that says so (BS-325)."""
        output = node["output"] if "output" in node else {"schema": {}, "strength": "schema"}
        if node.get("program"):
            prog = node["program"]
            entry = {"name": name, "executes": "program",
                     "program": {"image": prog["image"], "command": ["/bin/sh", "-c", prog["script"]]},
                     "tools": list(node.get("tools") or []), "output": output}
            if node.get("role"):
                entry["role"] = node["role"]
        elif node.get("role"):
            entry = {"name": name, "executes": "agent", "role": node["role"],
                     "task": node.get("task") or "A step of a behaviour test of drome."}
            for key in ("model", "instructions", "tools", "output"):
                if key in node:
                    entry[key] = copy.deepcopy(node[key])
        else:
            entry = {"name": name, "executes": "agent",
                     "model": model or node.get("model") or self.model(),
                     "instructions": node.get("instructions") or
                     "Call the tools you are asked to, then answer.",
                     "task": node.get("task") or "A step of a behaviour test of drome.",
                     "tools": list(node.get("tools") or []), "output": output}
        for key in ("touches", "proposes", "approval", "skills", "context", "recovery", "budget",
                    "checkpoint", "staleness", "carriesOut", "graphRole", "declassifyTo",
                    "width", "attemptModels", "fuse", "resources", "resolver", "questions",
                    "grows", "exportsTo", "appendsTo", "registers", "agora", "outputs", "requests",
                    "toolResources"):
            if node.get(key):
                entry[key] = node[key]
        if output is None or entry.get("output", True) is None:
            entry.pop("output", None)
        return entry

    def check_manifest(self, name, image=None):
        """A Check (SCHEMA.yaml, checkSpec): its script runs over the output, the read-only file
        /run/drome/output in a unit of its own, and reports by exit status (ARCHITECTURE.md, "How
        an output is checked"), with whatever else a scenario declares of it, such as what it
        was validated for (area 3.2)."""
        self.check_versions[name] = self.check_versions.get(name, 0) + 1
        spec = {"runs": {"image": image or self.program_image(),
                         "command": ["/bin/sh", "-c", self.checks[name]]}}
        spec.update(self.check_specs.get(name) or {})
        return {"apiVersion": "drome/v0", "kind": "Check",
                "metadata": {"name": name, "version": self.check_versions[name]},
                "spec": spec}

    # --- the policy, and who answers its approvals

    def policy_of(self, job):
        """The job's policy, made empty the first time a step gives it anything."""
        if job != self.job_name:
            raise AssertionError(f"the scenario has no job {job}")
        if self.policy is None:
            self.policy = {}
        return self.policy

    def policy_name(self):
        return self.policy_named or f"policy-{self.job_name}"

    def policy_manifest(self):
        """A policy names the base policy's channel as its own when drome has one and the
        scenario named none, so that a job declaring a policy has a channel however policies
        combine (FS-354); a `notify` the scenario set to None declares none."""
        self.policy_version += 1
        spec = dict(self.policy)
        if self.channel and "notify" not in spec:
            spec["notify"] = self.channel
        if spec.get("notify", True) is None:
            del spec["notify"]
        if self.placement and not self.policy_named:
            spec["placement"] = [self.placement_entry()]
        return {"apiVersion": "drome/v0", "kind": "Policy",
                "metadata": {"name": self.policy_name(), "version": self.policy_version},
                "spec": spec}

    def placement_entry(self):
        """Content of the placement's level may reach only the models and tools served locally:
        every one the scenario registered, but those it said are served remotely. Worked out
        each time the policy is applied, so that a tool registered later is listed. drome does
        not look at an endpoint, only at the list (ARCHITECTURE.md, "The fences"), so a double
        "served remotely" is one the list leaves out."""
        p = self.placement
        remote = set(p.get("remote") or ())
        tools = sorted(t for t in self.classes if t not in remote)
        models = [m for m in self.models if m not in remote]
        return {"confidentiality": p["level"], "models": models, "tools": tools}

    def dataset_manifest(self, name):
        """A Dataset, with the labels the scenario declares, or none (SCHEMA.yaml, datasetSpec)."""
        self.dataset_versions[name] = self.dataset_versions.get(name, 0) + 1
        labels = self.datasets.get(name)
        return {"apiVersion": "drome/v0", "kind": "Dataset",
                "metadata": {"name": name, "version": self.dataset_versions[name]},
                "spec": {"labels": labels} if labels is not None else {}}

    @staticmethod
    def me():
        """The user drome's API sees the tests as, which is how an approver is named."""
        try:
            import pwd
            return pwd.getpwuid(os.getuid()).pw_name
        except (ImportError, KeyError):
            import getpass
            return getpass.getuser().lower()

    def approvals_by_me(self):
        """The job's policy names the tests' user as its one approver, unless the scenario said
        no answerer is configured."""
        if self.policy is None:
            self.policy = {}
        if self.approver != "none":
            self.policy["approvers"] = [self.me()]
        self.tm_by = "request"

    def model_steps(self):
        """What tm answers, step by step: each call the scenario named, then the final answer."""
        steps = [{"chunks": self.first_chunks}] if self.first_chunks else []
        steps += [{"call": {"name": c.target, "arguments": c.args}}
                  for c in self.calls.values() if not c.is_model]
        return steps

    def script_model(self):
        """The node's model, then any other model a scenario scripted, then the faults and usage
        the scenario set on each."""
        if not self.models:
            return
        if self.model() in (self.claude.get("models") or {}):
            return  # the fake claude and the fake Anthropic API are scripted by the steps (area 1.11)
        steps = self.script if self.script is not None else self.model_steps()
        routes = list(self.routes.values())
        # An agent beside the scenario's node, on its model (area 1.8): the same script, its own
        # count, its own final answer.
        routes += [{"match": text, "steps": copy.deepcopy(steps), "by": self.tm_by,
                    "final": f"output of {node}", "cycle": self.tm_cycle}
                   for node, text in self.beside.items()
                   if ((self.extra_nodes.get(node) or {}).get("model") or self.model()) == self.model()]
        self.doubles[self.model()].control("script", {"steps": steps, "by": self.tm_by,
                                                      "final": self.final_answer(),
                                                      "cycle": self.tm_cycle,
                                                      "numbered": self.tm_numbered,
                                                      "routes": routes})
        for name, spec in self.model_scripts.items():
            self.doubles[name].control("script", dict({"final": self.final_answer()}, **spec))
        for name, what, body in self.model_setup:
            self.doubles[name].control(what, body)

    def ensure_applied(self, hold=False):
        """Admits the job once, with tm scripted; with `hold`, tm's first request waits for
        release, so a Given can act on the job before its node reaches a call."""
        if self.job_id:
            return
        api = self.api
        self.complete_nodes()
        self.script_model()
        if hold:
            self.doubles[self.model()].control("hold", {"request": 1})
        if self.pause:
            self.doubles[self.model()].control("pause", self.pause)
        if self.policy is not None:
            self.apply([self.policy_manifest()])
        job = self.apply([self.job_manifest()])[0]
        self.job_id = job.get("job")
        if not self.job_id:
            raise AssertionError(f"apply() admitted {self.job_name} and gave no id under \"job\": {job}")
        self.on_admitted(api)

    def on_admitted(self, api):
        """Once the job has its id: the doubles are told where its log is, the kinds drome
        recorded are checked, and whatever waits for the job is started."""
        for d in self.doubles.values():
            d.control("configure", {"socket": str(self.drome.socket), "job": self.job_id})
        self.check_kind(api)
        for start in self.after_applied:
            start()

    def check_kind(self, api):
        """Each node was admitted with the kind the scenario says it has (FS-27)."""
        admitted = Log(api.view(job=self.job_id, show="log")["records"]).kind("admitted")
        if not admitted:
            raise AssertionError(f"the log of {self.job_name} holds no admitted record")
        kinds = {n.get("name"): n.get("kind") for n in admitted[0]["body"].get("nodes") or []}
        for name, node in [(self.node_name, self.node)] + list(self.extra_nodes.items()):
            want = node.get("kind")
            if want and kinds.get(name) != want:
                raise AssertionError(f"{name} was admitted as {kinds.get(name)}, and the scenario "
                                     f"needs {want}")

    def release_model(self):
        for name in self.models:
            try:
                self.doubles[name].control("release")
            except Exception:  # noqa: BLE001 - a double gone is found by what follows
                pass

    def settle(self):
        """Waits until the node has ended — or, for one that cannot, until nothing has happened
        for QUIET seconds — and, where the job's contract decides, until it has decided what the
        result node published (decision_pending), so that the Then steps read what the action
        under test led to. All within SETTLE_WAIT."""
        deadline = time.time() + SETTLE_WAIT
        last, quiet_since = None, time.time()
        while time.time() < deadline and self.drome.alive():
            self.answer_questions()
            now = self.activity()
            if now != last:
                last, quiet_since = now, time.time()
            elif not self.running_nodes() and not self.pending():
                return  # ended, decided if the contract decides, and nothing new since the last look
            elif time.time() - quiet_since > QUIET and not self.pending():
                return
            time.sleep(0.5)

    def pending(self):
        """What a quiet log does not end the wait for: a decision (decision_pending) or a check
        (checks_pending) still to come."""
        return self.decision_pending() or self.checks_pending()

    def checks_pending(self):
        """Whether an attempt of a node the scenario names has handed over an output and not
        ended, while fewer check records are on that output than its contract declares checks —
        its schema, its invariants and its Checks — and none recorded has failed. A Check runs in
        a unit of its own, whose image unpack and start can take longer than QUIET under the
        suite's load, after the attempt's last record (issue #349, BS-54). Never for a node whose
        check the harness holds open (check_held), nor once the job has an outcome."""
        declared = {}
        for name, spec in [(self.node_name, self.node), *self.extra_nodes.items()]:
            out = (spec or {}).get("output") or {}
            n = ((1 if out.get("schema") else 0) + len(out.get("invariants") or [])
                 + len(out.get("checks") or []))
            if n and name != getattr(self, "check_held", None):
                declared[name] = n
        if not declared or not self.job_id:
            return False
        job = self.job() or {}
        if {job.get("state"), job.get("outcome")} & {"discharged", "abandoned", "failed", "cancelled"}:
            return False
        log = self.log()
        nodes = log.attempt_node()
        ended = {r["body"].get("attempt") for r in log.kind("attempt-ended")}
        for r in log.kind("emitted"):
            attempt, output = r["body"].get("attempt"), r["body"].get("output")
            node = nodes.get(attempt)
            if node not in declared or attempt in ended:
                continue
            checks = [c for c in log.kind("check") if c["body"].get("artifact") == output]
            if (len(checks) < declared[node]
                    and all(c["body"].get("result") == "pass" for c in checks)):
                return True
        return False

    def result_node(self):
        """The node the job names as its result, as job_manifest() names it."""
        if "result" in self.contract:
            return self.contract["result"]
        nodes = [self.node_name, *self.extra_nodes]
        return self.result if self.result in nodes else self.node_name

    def decision_pending(self):
        """Whether the job's contract has still to decide a result its result node published: a
        `publication` of that node with no `acceptance` record of its digest, while the job has no
        outcome. A Check runs in a unit of its own, which under load can start after the node has
        ended and the log has been quiet for a look (BS-184). Never for a job with no contract,
        one whose decision the harness holds (hold_decisions), or a drome before area 5.3."""
        if (self.contract.get("accepts") is False or self.job_name in self.held_jobs
                or not self.job_id or "5.3" not in self.areas_built()):
            return False
        job = self.job() or {}
        if {job.get("state"), job.get("outcome")} & {"discharged", "abandoned", "failed", "cancelled"}:
            return False
        log = Log(self.api.view(job=self.job_id, show="log")["records"])
        decided = {r["body"].get("result") for r in log.kind("acceptance")}
        return any(r["body"].get("artifact") not in decided
                   for r in log.kind("publication", node=self.result_node()))

    def running_nodes(self):
        """The nodes of the job whose state is admitted or running. Only the node the scenario
        names first is looked at unless it names others, as in area 1.1."""
        if not self.extra_nodes:
            return [self.node_name] if self.node_state() in RUNNING else []
        nodes = (self.job() or {}).get("nodes") or {}
        return [n for n in [self.node_name, *self.extra_nodes]
                if (nodes.get(n) or {}).get("state") in RUNNING]

    def activity(self):
        """What has happened so far, as a count. A `lease` record is not activity: a running
        attempt's claim is renewed every third of its lease (ARCHITECTURE.md, "drome's API, from
        area 4.1"), so a node that does not end would otherwise never be quiet."""
        n = sum(1 for r in self.api.view(job=self.job_id, show="log")["records"] or []
                if not (isinstance(r, dict) and r.get("kind") == "lease"))
        for d in self.doubles.values():
            n += d.count()
        sandboxes = [t for t, c in self.classes.items() if c == "sandbox"]
        if self.events and sandboxes:
            # Events are watched for a sandbox Tool's execs, and also for the starts of a started
            # Tool's image (support/plugins.py), which a scenario of no sandbox Tool watches.
            n += len(self.invocations(sandboxes[0]))
        return n

    # --- crashes and restarts

    def crash(self, alias, point, after_chunks=None):
        c = self.calls[alias]
        self.api.seam("crash_point", self.job_name, self.node_name, c.target, point,
                      nth=c.nth, after_chunks=after_chunks)
        if after_chunks is not None:
            self.pause = {"request": c.nth, "after": after_chunks}
        self.ensure_applied()
        code = self.drome.wait_exit(CRASH_WAIT)
        self.release_model()
        if code is None:
            raise AssertionError(f"drome did not stop at {point} on call {alias} of "
                                 f"{self.node_name} to {c.target} within {CRASH_WAIT:.0f} s")
        if code != 3:
            raise AssertionError(f"drome exited with status {code}, not 3, while the scenario "
                                 f"waited for {point} on call {alias}\n{self.drome.tail()}")
        self.crash_alias = alias
        self._api = None

    def restart(self):
        """The same command over the same state. The first request is for the job's log, as
        soon as the socket answers, and its answer is kept (FS-378)."""
        module()
        if self.start_error:
            raise AssertionError(self.start_error)
        self.drome.start()
        self.first_answer = Log(self.first_answer_of(lambda api: api.raw.view(job=self.job_id, show="log")["records"]))
        self.settle()

    # --- reading state

    def log(self):
        return Log(self.api.view(job=self.job_id, show="log")["records"])

    def job(self):
        return self.api.view(job=self.job_id, show="state")

    def node_info(self, node=None):
        node = node or self.node_name
        nodes = (self.job() or {}).get("nodes") or {}
        if node not in nodes:
            raise AssertionError(f"view(show='state') holds no node {node}: {sorted(nodes)}")
        return nodes[node]

    def node_state(self):
        return self.node_info().get("state")

    def intent_args(self, record):
        digest = record["body"].get("arguments")
        if not digest:
            raise AssertionError(f"the intent record of {record['body'].get('call')} has no "
                                 "arguments reference")
        data = self.api.artifact(digest)
        try:
            return json.loads(data)
        except ValueError:
            raise AssertionError(f"the arguments of {record['body'].get('call')} are not JSON: "
                                 f"{data[:200]!r}")

    # --- aliases

    def declare_call(self, alias, target, args=None):
        if alias in self.calls:
            c = self.calls[alias]
            if args is not None:
                c.args = args
            return c
        is_model = target in self.models
        if is_model:
            # Each call to a tool is asked for by one model response before it.
            nth = 1 + sum(1 for c in self.calls.values() if not c.is_model)
        else:
            nth = 1 + sum(1 for c in self.calls.values() if c.target == target)
        default = self.call_defaults.get(target, DEFAULT_ARGS)
        c = Call(alias, target, args if args is not None or is_model else dict(default),
                 nth, is_model)
        self.calls[alias] = c
        return c

    def intent_of(self, alias, log=None):
        """The intent record of `alias`: the nth call of the node to its target, or None."""
        c = self.call(alias)
        log = log or self.log()
        found = log.intents(self.node_name, c.target, "model" if c.is_model else "tool")
        return found[c.nth - 1] if len(found) >= c.nth else None

    def call_id(self, alias, log=None):
        """The id of `alias`: from its intent record, or, for a call drome did not make — refused,
        proposed, waiting for an approval, denied — from the records that name it without one."""
        log = log or self.log()
        rec = self.intent_of(alias, log)
        if rec is None:
            found = self.calls_without_intent(alias, log)
            if found:
                return found
            c = self.call(alias)
            raise AssertionError(f"the job log holds no record of {alias}, call {c.nth} of "
                                 f"{self.node_name} to {c.target}")
        return rec["body"]["call"]

    def calls_without_intent(self, alias, log):
        """The call `alias` names, among the calls to its target that the log names, in the
        order it first names them: in intent, closing, proposed and question records. Where its
        arguments are recorded, they must be the alias's."""
        c = self.call(alias)
        seen, ids = {}, []
        for r in log.records:
            b, kind = r["body"], r.get("kind")
            if kind == "intent":
                target, args = b.get("target"), b.get("arguments")
            elif kind == "closing":
                target, args = b.get("target"), None
            elif kind == "proposed":
                target, args = b.get("tool"), b.get("arguments")
            elif kind == "question":
                names = b.get("names") or {}
                target, args = names.get("tool"), names.get("arguments")
            else:
                continue
            name = name_of(target.get("name") if isinstance(target, dict) else target)
            call = b.get("call") if kind != "question" else (b.get("names") or {}).get("call")
            if name != c.target or not call:
                continue
            if call not in seen:
                ids.append(call)
                seen[call] = args
            elif args and not seen[call]:
                seen[call] = args
        if len(ids) < c.nth:
            return None
        call = ids[c.nth - 1]
        if seen[call] and c.args is not None and self.artifact_json(seen[call]) != c.args:
            return None
        return call

    def artifact_json(self, digest):
        data = self.api.artifact(digest)
        try:
            return json.loads(data)
        except ValueError:
            raise AssertionError(f"the artifact {digest} is not JSON: {data[:200]!r}")

    def call(self, alias):
        if alias not in self.calls:
            raise AssertionError(f"the scenario never introduced the call {alias}")
        return self.calls[alias]

    def attempt_id(self, alias):
        """An attempt alias names the attempt current when drome stopped: the one that made the
        call drome stopped on; with no stop, the node's first."""
        if self.attempt_aliases.get(alias):
            return self.attempt_aliases[alias]
        if alias in self.attempt_specs:
            node, n = self.attempt_specs[alias]
            started = self.log().attempts_of(node)
            if len(started) < n:
                raise AssertionError(f"the job log records {len(started)} attempts of {node}, so "
                                     f"{alias} is not among them")
            self.attempt_aliases[alias] = started[n - 1].get("attempt")
            return self.attempt_aliases[alias]
        if alias not in self.attempt_aliases:
            raise AssertionError(f"the scenario never introduced the attempt {alias}")
        log = self.log()
        rec = self.intent_of(self.crash_alias, log) if self.crash_alias else None
        if rec is not None:
            found = rec["body"].get("attempt")
        else:
            attempts = log.attempts_of(self.node_name)
            if not attempts:
                raise AssertionError(f"the job log records no attempt of {self.node_name}")
            found = attempts[0].get("attempt")
        self.attempt_aliases[alias] = found
        return found

    # --- what the doubles received

    def invocations(self, target):
        """Every invocation of `target`, each with "calls": the calls it was made for."""
        if self.classes.get(target) == "sandbox":
            if self.events is None:
                raise AssertionError("containerd's events were not watched for probe-sandbox")
            try:
                starts = self.events.exec_starts([j for j in [self.job_id, *self.helper_jobs] if j])
            except sandbox.Unavailable as e:
                raise AssertionError(f"probe-sandbox's invocations cannot be counted: {e}")
            return [{"exec": eid, "calls": [eid]} for eid in starts]
        if target not in self.doubles:
            raise AssertionError(f"{target} is no double of this scenario")
        kind = "model" if target in self.models else "tool"
        got = self.doubles[target].received()
        for e in got:
            e["calls"] = self.attribute(e, target, kind)
        return got

    @staticmethod
    def attribute(entry, target, kind):
        """The calls an invocation may have been made for: every call to `target` whose intent
        the log held, unsettled and unclosed, when the double received it, and the idempotency
        key it carried. Several give several calls, so a count errs towards too many. None — the
        double could not read the log, as when drome stops at P3 as it calls, and no key — makes
        every count take it as an invocation of each call: an error is never taken for an
        absence."""
        calls = []
        snap = entry.get("log") or {}
        if "records" in snap:
            calls = Log(snap["records"]).open_intents(target, kind)
        key = entry.get("idempotencyKey")
        if key and key not in calls:
            calls.append(key)
        return calls

    def sandbox_received(self, call):
        """What probe-sandbox received for `call`: it echoes its stdin, the call's arguments, to
        its stdout, which is the call's output (ARCHITECTURE.md, "Tools"). So it is read from the
        call's settled output, once containerd shows the exec was started for that call."""
        tool = next(t for t, c in self.classes.items() if c == "sandbox")
        from support import waits
        # Read again until containerd's events show the exec (issues #327 and #330, BS-29: `ctr
        # events` is a stream of its own, and under load it showed an exec after the step read it).
        starts = waits.until(self, lambda: [e for e in self.invocations(tool) if e["exec"] == call], bool)
        if not starts:
            raise AssertionError(f"containerd saw no exec for {call}, so {tool} received nothing")
        log = self.log()
        settled = log.settlements(call)
        if len(settled) != 1:
            raise AssertionError(f"the job log holds {len(settled)} settlement records for {call}, "
                                 f"so what {tool} echoed cannot be read")
        data = self.api.artifact(settled[0]["body"].get("output"))
        try:
            return json.loads(data)
        except ValueError:
            raise AssertionError(f"{tool} echoed {data[:200]!r} for {call}, which is not the JSON "
                                 "object of its arguments")

    def count_for(self, alias):
        c = self.call(alias)
        log = self.log()
        rec = self.intent_of(alias, log)
        if rec is None:
            if c.is_model:
                self.call_id(alias, log)  # fails, naming the missing record
            # The call never got an intent record, so any invocation of its step is its own.
            return self.count_step(alias)
        call = rec["body"]["call"]
        # An invocation no call could be found for is counted too: it is one nothing recorded.
        return sum(1 for e in self.invocations(c.target) if call in e["calls"] or not e["calls"])

    def count_step(self, alias):
        """Invocations of the step `alias` names: its target, with its arguments, whatever the
        call they were made for."""
        c = self.call(alias)
        if self.classes.get(c.target) == "sandbox":
            log = self.log()
            mine = {r["body"]["call"] for r in log.intents(self.node_name, c.target, "tool")
                    if self.intent_args(r) == c.args}
            known = {r["body"]["call"] for r in log.kind("intent")}
            return sum(1 for e in self.invocations(c.target)
                       if e["exec"] in mine or e["exec"] not in known)
        return sum(1 for e in self.invocations(c.target) if e.get("arguments") == c.args)

    # --- running the job

    def run(self, inspect=False):
        """Admits the job and waits until its nodes end, or until nothing more happens. With
        `inspect`, an agent node's first request to its model is held while its unit is looked
        at from outside, and what was seen is kept for the Then steps."""
        if self.before_run:
            self.before_run()
        inspect = inspect and not self.node.get("program")
        self.ensure_applied(hold=inspect)
        if inspect:
            try:
                attempt = self.wait_attempt(self.node_name)
                self.agent_view = self.inspect_unit(attempt, "agent")
            except AssertionError as e:
                self.agent_view = {"error": str(e)}
            finally:
                self.release_model()
        for act in self.during_run:
            act()
        if self.search_secret:
            try:
                self.outside = self.search_unit(self.node_name, self.search_secret)
            except AssertionError as e:
                self.outside = {"error": str(e)}
        self.settle()

    def search_unit(self, node, secret):
        """Once the program has searched and is waiting, its unit from outside: its image's files,
        its process's arguments and environment, what its spec mounts, and its attempt's directory."""
        value = self.values[secret]
        raw = value.encode()
        needles = [raw, base64.b64encode(raw), raw.hex().encode(), raw.hex().upper().encode()]
        attempt = self.wait_attempt(node)
        self.wait_reports(f"{node} searching and waiting",
                          lambda rs: [r for r in rs if r.get("report") == "wait" and r.get("node") == node])
        try:
            view = self.inspect_unit(attempt, "program")
        finally:
            self.doubles[REPORTER].control("release")
        found, searched = [], 0
        for path, f in view["files"].items():
            if f.get("data") is not None:
                searched += 1
                if any(n in f["data"] for n in needles):
                    found.append(f"image {path}")
        for what, items in (("argument", view["args"]), ("environment", view["env"])):
            for x in items:
                if any(n in str(x).encode() for n in needles):
                    found.append(f"{what} {str(x)[:40]}")
        for name, f in view["attempt_dir"].items():
            searched += 1
            if any(n in f["data"] for n in needles):
                found.append(f"attempt directory {name}")
        for m in view["mounts"]:
            root = Path(m["source"])
            for f in ([root] if root.is_file() else root.rglob("*")):
                try:
                    if f.is_file():
                        searched += 1
                        if any(n in f.read_bytes() for n in needles):
                            found.append(f"{m['destination']} <- {f}")
                except OSError as e:
                    found.append(f"{f}, which could not be read: {e}")
        return {"found": found, "searched": searched}

    # --- waiting

    def wait_for(self, what, ask, timeout=SETTLE_WAIT):
        """ask() until it returns something true, answering questions meanwhile; that value.
        Fails, naming `what`, if it never does, or if drome stops."""
        deadline = time.time() + timeout
        while True:
            self.answer_questions()
            got = ask()
            if got:
                return got
            if not self.drome.alive():
                raise self.drome.not_reachable(f"drome stopped while waiting for {what}")
            if time.time() > deadline:
                raise AssertionError(f"{what} did not happen within {timeout:.0f} s")
            time.sleep(0.3)

    # --- questions, and "ta", who answers approvals (ARCHITECTURE.md, "Answering an approval")

    def questions(self, node=None, open_only=True):
        nodes = (self.job() or {}).get("nodes") or {}
        out = []
        for name, info in nodes.items():
            if node and name != node:
                continue
            for q in (info or {}).get("questions") or []:
                if q.get("open") or not open_only:
                    out.append(dict(q, node=name))
        return out

    def answer_questions(self):
        """What "ta" does on its own: answers each open approval question once, as the scenario
        set it to. Nothing, if it does not answer."""
        if not self.job_id or not self.drome.alive():
            return
        if self.declassify_answer:
            for q in self.questions():
                names = q.get("names") or {}
                if "artifact" in names and "to" in names and q.get("question") not in self.answered:
                    self.answer_question(q["question"], self.declassify_answer)
        if self.approver is None:
            return
        for q in self.questions():
            if (q.get("names") or {}).get("call") and q.get("question") not in self.answered:
                self.answer_question(q["question"], self.approver)

    def answer_question(self, question, how):
        """Answers `question`: "allow" or "deny" through the client; "malformed", a body drome
        cannot read as either; "error", a request cut off mid-body."""
        self.answered.add(question)
        key = renamed.name("answer")  # `response` from area 4.8 (support/renamed.py)
        path = f"/v0/jobs/{self.job_id}/questions/{question}/{key}"
        if how in ("allow", "deny"):
            if self.approval_note is not None:
                self.api.answer(self.job_id, question, how, note=self.approval_note)
            else:
                self.api.answer(self.job_id, question, how)
        elif how == "malformed":
            sockets.request(self.drome.socket, "POST", path, {key: "yes"})
        elif how == "error":
            sockets.cut_off(self.drome.socket, "POST", path, {key: "allow", "note": "x" * 64}, 12)
        else:
            raise AssertionError(f"ta cannot answer {how!r}")

    def question_for(self, alias, log=None):
        """The approval question naming `alias`: its tool, and arguments whose artifact is the
        alias's arguments."""
        c = self.call(alias)
        log = log or self.log()
        found = []
        for r in log.kind("question"):
            names = r["body"].get("names") or {}
            if name_of(names.get("tool")) != c.target or not names.get("call"):
                continue
            if names.get("arguments") and self.artifact_json(names["arguments"]) != c.args:
                continue
            found.append(r)
        return found

    # --- units (ARCHITECTURE.md, "Units")

    def units(self, job=None):
        got = self.api.units(job or self.job_id)
        if isinstance(got, dict) and "units" in got:
            got = got["units"]
        if not isinstance(got, list):
            raise AssertionError(f"client.units() returned {got!r}, not a list of units")
        return got

    @staticmethod
    def unit_id(u):
        return u.get("unit") or u.get("id")

    def unit_of(self, attempt, role, job=None):
        found = [u for u in self.units(job) if u.get("attempt") == attempt and u.get("role") == role]
        return found[0] if found else None

    def wait_unit(self, attempt, role, states, job=None, timeout=UNIT_WAIT):
        what = f"the {role} unit of {attempt} reported {' or '.join(sorted(states))}"
        return self.wait_for(what, lambda: next(
            (u for u in [self.unit_of(attempt, role, job)] if u and u.get("state") in states), None),
            timeout)

    def attempt_dir(self, attempt):
        return self.drome.state / "attempts" / attempt

    def attempts_started(self, node, job=None):
        return Log(self.api.view(job=job or self.job_id, show="log")["records"]).attempts_of(node)

    def wait_attempt(self, node, n=1, job=None):
        """The nth attempt of `node`, once drome has recorded it."""
        got = self.wait_for(f"attempt {n} of {node} started",
                            lambda: (lambda a: a if len(a) >= n else None)(
                                self.attempts_started(node, job)))
        return got[n - 1]["attempt"]

    # --- program nodes and what they report

    def program(self, node, script=None, image=None):
        """Makes `node` a program node, granted REPORTER; its script is set now or later."""
        spec = self.node if node == self.node_name else self.extra_nodes.setdefault(node, {})
        spec["program"] = {"image": image or self.program_image(), "script": script or programs.done()}
        tools = list(spec.get("tools") or [])
        if REPORTER not in tools:
            tools.append(REPORTER)
        spec["tools"] = tools
        spec.pop("model", None)
        return spec

    def node_spec(self, node):
        if node == self.node_name:
            return self.node
        if node in self.extra_nodes:
            return self.extra_nodes[node]
        raise AssertionError(f"the job has no node {node}")

    @staticmethod
    def program_image(marker=None):
        try:
            return images.program_image(marker)
        except images.Unavailable as e:
            raise AssertionError(f"a program's image cannot be built on this host: {e}")

    def reports(self, kind=None, node=None):
        """What programs reported, in order: REPORTER's invocations with a "report", each with
        "attempt", the attempt whose call it was, found by the call's arguments."""
        if REPORTER not in self.doubles:
            raise AssertionError(f"{REPORTER}, through which programs report, is not running")
        out = []
        for e in self.doubles[REPORTER].received():
            args = e.get("arguments") or {}
            if not isinstance(args, dict) or "report" not in args:
                continue
            if (kind and args.get("report") != kind) or (node and args.get("node") != node):
                continue
            out.append(dict(args, at=e.get("at"), n=e.get("n"), held=e.get("held")))
        return out

    def report_attempts(self, job=None):
        """{nonce: attempt} of every call to REPORTER the job log records."""
        cache = getattr(self, "_nonces", {})
        for r in Log(self.api.view(job=job or self.job_id, show="log")["records"]).intents(target=REPORTER, target_kind="tool"):
            d = r["body"].get("arguments")
            if d and d not in cache:
                try:
                    args = self.artifact_json(d)
                except AssertionError:
                    continue
                cache[d] = (args.get("nonce") if isinstance(args, dict) else None,
                            r["body"].get("attempt"))
        self._nonces = cache
        return {n: a for n, a in cache.values() if n}

    def wait_reports(self, what, pick, timeout=SETTLE_WAIT):
        return self.wait_for(what, lambda: pick(self.reports()), timeout)

    # --- other jobs a scenario needs beside its own

    def run_helper(self, name, nodes, model=None, until="ended"):
        """Admits a job of the test's own, beside the scenario's, and waits until its first node
        has ended, or is running: another attempt for a unit to try to reach."""
        job = self.apply([self.job_doc(name, nodes, model=model)])[0].get("job")
        if not job:
            raise AssertionError(f"apply() admitted {name} and gave no id")
        self.helper_jobs.append(job)
        first = nodes[0][0]

        def state():
            info = ((self.api.view(job=job, show="state") or {}).get("nodes") or {}).get(first) or {}
            return info.get("state")
        if until == "ended":
            self.wait_for(f"{first} of {name} ended", lambda: state() not in RUNNING | {None})
        else:
            self.wait_attempt(first, 1, job)
        return job

    # --- the release build (ARCHITECTURE.md, "The release build")

    def switch_to_release(self):
        """drome as it ships, over a state of its own, with every Tool, Model, Policy and Secret
        the scenario registered so far registered again."""
        bin = release_binary()
        if not bin.is_file():
            raise AssertionError(f"drome not reachable: there is no release build at {bin}")
        self.drome.stop()
        state = self.tmp / "state-release"
        state.mkdir()
        if self.drome.socket.exists():
            self.drome.socket.unlink()
        self.drome = Drome(state, self.tmp / "api.sock", self.tmp / "drome.log", bin=bin)
        self.start_error, self._api = None, None
        self.hold_contract = False  # the release build refuses every seam
        self.drome.base = self.base_flags(bin)
        self.channel_registered = False
        self.applied = [m for m in self.applied if m["metadata"]["name"] != BASE_CHANNEL]
        self.drome.start()
        build = self.first_answer_of(lambda api: api.raw.build())
        self.note_build(build)
        if self.base_flags(bin) != self.drome.base:
            self.drome.stop()
            if self.drome.socket.exists():
                self.drome.socket.unlink()
            self.drome.base = self.base_flags(bin)
            self.drome.start()
            build = self.first_answer_of(lambda api: api.raw.build())
        seams = {k: v for k, v in (build if isinstance(build, dict) else {}).items()
                 if "seam" in str(k).lower()}
        if any(v is True for v in seams.values()):
            raise AssertionError(f"the build at {bin} says it holds the seams: {seams}")
        replay, self.applied = self.applied, []
        if replay:
            self.apply(replay)

    # --- a unit, seen from outside (ARCHITECTURE.md, "What is inside an agent's unit")

    def inspect_unit(self, attempt, role):
        """What a running unit holds: its image's files, what its spec mounts beside them, and
        its attempt's directory; the executables among them; and what its process runs."""
        u = self.wait_unit(attempt, role, {"running"})
        view = {"unit": self.unit_id(u), "image": u.get("image") or u.get("digest")}
        files = runtime.image_files(view["image"])
        view["files"] = files
        view["executables"] = runtime.executables(files)
        info = runtime.container(view["unit"])
        spec = info["Spec"]
        args = ((spec.get("process") or {}).get("args") or [None])
        view["process"] = runtime.resolve(files, args[0]) if args[0] else None
        view["env"] = (spec.get("process") or {}).get("env") or []
        view["args"] = args
        extra = []
        adir = self.attempt_dir(attempt)
        for m in spec.get("mounts") or []:
            if m.get("type") not in (None, "bind", "rbind") and "bind" not in (m.get("options") or []):
                continue
            src = Path(m.get("source") or "")
            if not src.exists() or src.resolve() == adir.resolve():
                continue
            extra.append({"destination": m.get("destination"), "source": str(src)})
        view["mounts"] = extra
        view["attempt_dir"] = {}
        if adir.is_dir():
            for f in adir.rglob("*"):
                if f.is_file() and not f.is_symlink():
                    view["attempt_dir"][str(f.relative_to(adir))] = {
                        "mode": f.stat().st_mode, "data": f.read_bytes()}
        return view

    # --- the end of a scenario

    def invariant_violations(self):
        """FS-3, FS-20 and FS-23 over the whole job log, when there is one to read."""
        if not self.job_id or self.start_error:
            return []
        if not self.drome.alive():
            return [f"drome was not running at the end of the scenario, so FS-3, FS-20 and "
                    f"FS-23 could not be checked\n{self.drome.tail()}"]
        try:
            return self.log().invariant_violations()
        except AssertionError as e:
            return [f"the job log could not be read to check FS-3, FS-20 and FS-23: {e}"]

    def deadline_violations(self):
        """FS-224 over the whole job log: every question record has a deadline. Checked only once
        drome's build() names area 4.3, since before it the closed areas' questions record none
        (ARCHITECTURE.md, "What a question holds"); and only when there is a job and a drome
        to read it from."""
        if not self.job_id or self.start_error or not self.drome.alive():
            return []
        try:
            if "4.3" not in self.areas_built():
                return []
            questions = self.log().kind("question")
        except AssertionError as e:
            return [f"the job log could not be read to check FS-224: {e}"]
        return [f"the question {r['body'].get('question')} of {r['body'].get('node')} records no "
                f"deadline (FS-224)" for r in questions if r["body"].get("deadline") in (None, "")]

    def failure_violations(self):
        """FS-90 and FS-91 over every failed attempt of the job, when there is a log to read."""
        if not self.job_id or self.start_error:
            return []
        if not self.drome.alive():
            return [f"drome was not running at the end of the scenario, so FS-90 and FS-91 could "
                    f"not be checked\n{self.drome.tail()}"]
        try:
            return self.log().failure_violations()
        except AssertionError as e:
            return [f"the job log could not be read to check FS-90 and FS-91: {e}"]

    def crash_at_publication(self, node, step):
        """Arms the stop just after step `step` of publishing `node`'s output (ARCHITECTURE.md,
        "Publishing, and stopping in the middle of it"), admits the job, and waits for drome to
        exit there."""
        self.api.seam("crash_point", self.job_name, node, publication_step=step)
        self.ensure_applied()
        code = self.drome.wait_exit(CRASH_WAIT)
        if code is None:
            raise AssertionError(f"drome did not stop at step {step} of publishing the output of "
                                 f"{node} within {CRASH_WAIT:.0f} s")
        if code != 3:
            raise AssertionError(f"drome exited with status {code}, not 3, while the scenario "
                                 f"waited for step {step} of publishing the output of {node}\n"
                                 f"{self.drome.tail()}")
        self._api = None

    def known_jobs(self):
        """The ids of every job the scenario learnt of: its own, the helpers', and whatever the
        steps of later areas noted, under "job" or "jobs", in what they keep of the world."""
        found = {j for j in [self.job_id, *self.helper_jobs] if isinstance(j, str) and j}

        def scan(value, depth=0):
            if depth > 6:
                return
            if isinstance(value, dict):
                for k, v in value.items():
                    if k in ("job", "job_id") and isinstance(v, str) and v:
                        found.add(v)
                    else:
                        scan(v, depth + 1)
            elif isinstance(value, (list, tuple, set)):
                for v in value:
                    scan(v, depth + 1)

        for name, value in vars(self).items():
            if isinstance(value, (dict, list)) and not name.startswith("_"):
                scan(value)
        return found

    def remove_units(self):
        """Every unit the scenario's drome left in containerd, after a crash point as well as at
        the end, removed with its task ("drome's API, from area 6.3", "Units left behind"): those
        labelled with that drome's instance, which is learnt from the `drome.instance` label of the
        units of the jobs the scenario knows, since drome names it nowhere else; and the units of
        those jobs, as before."""
        try:
            jobs = self.known_jobs()
            for instance in sandbox.instances_of(jobs):
                sandbox.remove_instance(instance)
            for job in jobs:
                sandbox.remove_containers(job)
        except Exception:  # noqa: BLE001 - hygiene only
            pass

    def teardown(self, keep_log_as=None):
        for watcher in self.watchers:
            try:
                watcher.stop()
            except Exception:  # noqa: BLE001 - hygiene only
                pass
        self.release_model()
        for d in self.doubles.values():
            try:
                d.control("release")
            except Exception:  # noqa: BLE001 - a double gone is found by what follows
                pass
        self.drome.stop()
        if keep_log_as:
            kept_requests.keep(self.doubles, ROOT / "reports" / "drome", keep_log_as)
        for d in self.doubles.values():
            d.stop()
        if self.events:
            self.events.stop()
        for listener in self.listeners:
            listener.stop()
        # Whatever the scenario started and nothing above stopped: a double replaced under the same
        # name, a follow or an MCP client left running (#270).
        reaper.reap_since(self.reaper_mark)
        if shutil.which("ctr"):
            self.remove_units()
        if keep_log_as and (self.tmp / "drome.log").exists():
            out = ROOT / "reports" / "drome"
            out.mkdir(parents=True, exist_ok=True)
            shutil.copy(self.tmp / "drome.log", out / keep_log_as)
        shutil.rmtree(self.tmp, ignore_errors=True)
