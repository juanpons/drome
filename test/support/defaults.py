# SPDX-License-Identifier: Apache-2.0
"""Area 8.3's support: the defaults a job or node takes for what it leaves out, drome's built-in
Checks, and what admission and the receipt record of them (BEHAVIOUR-SPECS.md, 8.3;
ARCHITECTURE.md, "drome's API, from area 8.3").

- **Who is who.** The tests' own user is the owner, the user drome runs as, as everywhere; `pa`
  and `pb` are Projects the owner declares, as in area 6.1 (support/projects.py). A Policy,
  Template or Role named `default` is the owner's declaration into `shared` or `pa`, as each
  scenario says. Each scenario starts with a drome of its own, so none is left from another.
- **drome as area 8.3 starts it** (environment.py): with the base policy's channel, as the closed
  areas', but with no `--question-deadline`, so that the base policy's deadline is drome's own
  3600 s (FS-429); and no job's contract decision is held, since BS-365 reads a discharge.
- **A job that leaves a field out** is built here as the scenario declares it, never through
  World.job_manifest, which completes every job as the closed areas need. It is the job as
  submitted; `completed()` is what admission makes of it once 8.3 is built ("Completed first, then
  checked"), which the manifests' self-test validates against SCHEMA.yaml, as drome will.
- **What admission recorded** is the `admitted` record's `defaults`: `policy`, `template` and
  `role`, each `<project>/default@<version>` or null, and `drome`, an object of each field drome
  supplied to its value, a node's under `nodes`; the contract it sealed is the artifact `accepts`
  names, its budget `costCapUsd` and `deadline` (area 5.4).
- **A built-in Check's run** is its `check` record, whose `ranIn` is `drome`; a Check's unit would
  be one of `units(job)` with the role `check` (ARCHITECTURE.md, "drome's API, from area 1.4").
- **A receipt** is read by the digest result(job) delivers, as area 5.6 reads it; it says acceptance
  checked only presence with `checkedOnly: "presence"`.
"""
import copy
import json

from support import programs
from support import projects as pj
from support.records import Log, moment, name_of
from support.world import ACCEPT, ACCEPT_MEASURED, ACCEPT_PASSES, JOB_DEADLINE

JOB, NODE = "j1", "n1"
MODEL = "tm"
DEFAULT = "default"
SHARED = pj.SHARED
OWNER = pj.OWNER
C1 = "c1"
NONEMPTY, JSON_CHECK = "drome/nonempty", "drome/json"
BUILT_IN = (NONEMPTY, JSON_CHECK)
RESERVED = "drome"
# drome's own values (FS-429; ARCHITECTURE.md, "Where a default comes from, in order", 3).
QUESTIONS = {"deadlineSeconds": 3600, "onExpiry": "fail"}
INSTRUCTIONS = "Do the task you are given."
OUTPUT = {"strength": "executable", "checks": [NONEMPTY]}
ACCEPTS = {"checks": [NONEMPTY]}
TASK = "A step of a behaviour test of drome, declaring its task and nothing else."
INSTRUCTIONS_OF_TESTS = "Call the tools you are asked to, then answer."
LEAST_OUTPUT = {"schema": {}, "strength": "schema"}
BUDGET = {"costCapUsd": 1000, "deadlineSeconds": JOB_DEADLINE}
# BS-359: the fanned-out node and its fuse, as area 5.4 builds a width (support/budget.py).
FUSE, JUDGE, FUSE_CHECK = "f1", "tj", "chk-fuse"
WIDE = 2
DEADLINE_SLACK = 30.0  # seconds a recorded deadline may lie from its admission plus the budget's


def state(w):
    """What the steps note: the defaults declared, {(kind, project): version}, and the jobs
    submitted, {name: {"project", "manifest", "answer", "job"}}."""
    s = w.proj.setdefault("defaults", {})
    if not s:
        s.update(declared={}, jobs={})
    return s


def require_built(w, what):
    if "8.3" not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area 8.3, defaults "
                             f"and built-in Checks: {what}")


# --- the defaults a scenario declares


def policy_spec(w, width):
    spec = {"maxWidth": width}
    if w.channel:
        spec["notify"] = w.channel
    return spec


def template_spec(check, cost, seconds):
    """A Template `default` declaring the acceptance contract and the budget, and no nodes: what it
    supplies is the top-level fields a job leaves out (FS-427)."""
    return {"description": "The default of a behaviour test of drome: a contract and a budget.",
            "job": {"accepts": {"checks": [check]},
                    "budget": {"costCapUsd": cost, "deadlineSeconds": seconds}}}


def role_spec(model, check):
    """A Role `default` declaring the model and an output contract of the Check, and nothing else:
    no instructions, which drome supplies (FS-429)."""
    return {"description": "The default of a behaviour test of drome: a model and an output contract.",
            "model": model, "output": {"checks": [check], "strength": "executable"}}


def role_model_spec(model):
    """BS-376's Role `default`: the model alone, beside its description (area 8.4)."""
    return {"description": "The default of a behaviour test of drome: a model.", "model": model}


def manifest(kind, project, version, spec, name=DEFAULT):
    return {"apiVersion": "drome/v0", "kind": kind,
            "metadata": {"name": name, "version": version, "project": project},
            "spec": copy.deepcopy(spec)}


def declare(w, kind, project, spec):
    """The `default` of `kind` in `project`, declared by the owner as its next version; drome must
    register it. Its version is kept for what admission records."""
    s = state(w)
    version = s["declared"].get((kind, project), 0) + 1
    if kind == "Policy":
        w.ensure_channel()
    o = pj.apply_as(w, OWNER, [manifest(kind, project, version, spec)])[0]
    if o.get("outcome") != "registered":
        raise AssertionError(f"drome answered the {kind} {DEFAULT} of {project} {o.get('outcome')!r}, "
                             f"not 'registered': {o.get('reasons')}")
    s["declared"][(kind, project)] = o.get("version") or version
    return o


def reference(w, kind, project):
    """`<project>/default@<version>`, as admission records a default it used."""
    version = state(w)["declared"].get((kind, project))
    if version is None:
        raise AssertionError(f"the scenario declared no {kind} {DEFAULT} in {project}")
    return f"{project}/{DEFAULT}@{version}"


# --- the jobs


def ensure_shared_checks(w, *names):
    """The Checks a job of `pa` or `pb` names, declared into `shared`, which every project reads:
    the harness's contract, and BS-359's fuse's, measured for the fuse's width."""
    done = state(w).setdefault("shared checks", set())
    for name in names:
        if name in done:
            continue
        if name == ACCEPT:
            w.checks[name] = ACCEPT_PASSES
            w.check_specs[name] = dict(ACCEPT_MEASURED)
        else:
            w.checks[name] = 'echo "every candidate passes"; exit 0'
            w.check_specs[name] = {"falsePositiveRate": 0.01, "validatedCandidates": WIDE}
        m = w.check_manifest(name)
        m["metadata"].update(version=1, project=SHARED)
        pj.registered(w, OWNER, m)
        done.add(name)


def wide_job(w, name, project):
    """A job of `project` naming no policy: `n1`, a program of width 2 whose every attempt hands
    over an output of its own, fused by `f1`, a firstPass fuse of a Check that passes every
    candidate, which is the job's result, as area 5.4 builds a width."""
    wide = {"program": {"image": w.program_image(), "script": programs.emit_unique(NODE)},
            "tools": [], "width": WIDE}
    fuse = {"graphRole": "fuse", "model": JUDGE, "tools": [],
            "fuse": {"of": NODE, "mode": "firstPass", "checks": [FUSE_CHECK]}}
    doc = w.job_doc(name, [(NODE, wide), (FUSE, fuse)], model=JUDGE)
    doc["spec"]["result"] = FUSE
    doc["metadata"]["project"] = project
    return doc


def agent_node(name=NODE, model=None, instructions=False, output=False):
    """An agent node declaring its task, and only what the arguments add."""
    node = {"name": name, "executes": "agent", "task": TASK}
    if model:
        node["model"] = model
    if instructions:
        node["instructions"] = INSTRUCTIONS_OF_TESTS
        node["tools"] = []
    if output:
        node["output"] = copy.deepcopy(LEAST_OUTPUT)
    return node


def job(nodes, budget=True, result=None, name=JOB):
    """A Job declaring `nodes`, its budget unless told not to, its result when given, and nothing
    else: no policy, template or acceptance contract."""
    spec = {"nodes": copy.deepcopy(nodes)}
    if budget:
        spec["budget"] = dict(BUDGET)
    if result:
        spec["result"] = result
    return {"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": name, "version": 1},
            "spec": spec}


def nodes_and_result(w):
    """BS-360's job: its nodes and its result, and nothing else. Its one node is complete, an agent
    on tm with the tests' instructions and the least contract, so that only the Template's fields
    are left to a default."""
    m = job([agent_node(model=MODEL, instructions=True, output=True)], budget=False, result=NODE)
    return m


def task_only(w):
    """BS-361's job: its node declares its task, and nothing else; the job its budget, so that
    the Role is the only declared default it needs."""
    return job([agent_node()])


def model_and_task(w, budget):
    """BS-362's job: one agent node declaring its model and its task, a budget or none, and nothing
    else."""
    return job([agent_node(model=MODEL)], budget=budget)


# --- what admission makes of a job: completed, then checked (ARCHITECTURE.md, "Completed first")


def completed(m, owner, template=None, role=None):
    """The Job `m` as admission completes it once area 8.3 is built: each top-level field it leaves
    out from the Template's `job` (never its nodes), each field an agent node leaves out from the
    Role, and then drome's own: an agent's instructions, a node's output contract, the job's
    acceptance contract and its result when it has one node. What no default supplies stays out,
    for the schema to refuse. The base policy's questions and approvers are the policy's, not the
    job's, so they are not here."""
    done = copy.deepcopy(m)
    spec = done["spec"]
    for field, value in ((template or {}).get("job") or {}).items():
        if field != "nodes" and field not in spec:
            spec[field] = copy.deepcopy(value)
    for node in spec.get("nodes") or []:
        if node.get("executes") == "agent" and "role" not in node:
            for field, value in (role or {}).items():
                if field != "description" and field not in node:
                    node[field] = copy.deepcopy(value)
            node.setdefault("instructions", INSTRUCTIONS)
        node.setdefault("output", copy.deepcopy(OUTPUT))
    spec.setdefault("accepts", copy.deepcopy(ACCEPTS))
    if "result" not in spec and len(spec.get("nodes") or []) == 1:
        spec["result"] = spec["nodes"][0]["name"]
    return done


# --- submitting


def submit(w, name, m, project=None):
    """`m` submitted by the owner, into `project` when given, its answer kept whatever it is; a job
    admitted is told to the doubles once it is the scenario's own."""
    if project:
        m["metadata"]["project"] = project
    w.ensure_channel()
    o = pj.apply_as(w, OWNER, [m])[0]
    state(w)["jobs"][name] = {"project": project, "manifest": m, "answer": o, "job": o.get("job")}
    w.answer = [o]
    return o


def own_job(w, m):
    """`m` is the scenario's job, j1 with n1, on tm scripted to answer at once."""
    w.job_name, w.node_name = JOB, NODE
    w.node = {"model": MODEL, "tools": []}
    w.script_model()
    o = submit(w, JOB, m)
    if o.get("outcome") == "admitted" and o.get("job"):
        w.job_id = o["job"]
        w.on_admitted(w.api)
    return o


def submitted(w, name=JOB):
    got = state(w)["jobs"].get(name)
    if got is None:
        raise AssertionError(f"the scenario submitted no job {name}")
    return got


def admitted_answer(w, name=JOB):
    """The answer to `name`, which must be admitted, with its id."""
    got = submitted(w, name)
    o = got["answer"]
    if o.get("outcome") != "admitted" or not got.get("job"):
        built = "" if "8.3" in w.areas_built() else "not implemented: drome's build does not list area 8.3; "
        raise AssertionError(f"{built}drome answered {name} {o.get('outcome')!r}, not admitted, with "
                             f"the reasons {o.get('reasons')!r}")
    return got


def refusal_problems(o, *tokens):
    """What keeps `o` from being a Job refused with reasons naming each of `tokens`, ignoring case."""
    if not (o.get("kind") == "Job" and o.get("outcome") == "refused" and o.get("reasons")):
        return (f"drome answered the job {o.get('outcome')!r}, with the reasons {o.get('reasons')!r}; "
                "the scenario expects it refused, with a reason")
    text = json.dumps(o.get("reasons"), ensure_ascii=False).lower()
    missing = [t for t in tokens if t.lower() not in text]
    if missing:
        return f"drome refused the job with the reasons {o.get('reasons')!r}, which do not name {missing}"
    return None


# --- what admission recorded


def admitted_body(w, name=JOB):
    got = admitted_answer(w, name)
    records = Log(w.api.view(job=got["job"], show="log")["records"]).kind("admitted")
    if not records:
        raise AssertionError(f"the log of {name} holds no admitted record")
    return records[0]


def defaults_of(body, name=JOB):
    got = body.get("defaults")
    if not isinstance(got, dict):
        raise AssertionError(f"the admitted record of {name} records no `defaults` object: "
                             f"{sorted(body)}")
    return got


def contract_of(w, body, name=JOB):
    """The contract the `admitted` record's `accepts` names, as JSON."""
    digest = body.get("accepts")
    if not isinstance(digest, str) or not digest:
        raise AssertionError(f"the admitted record of {name} names no contract under `accepts`: "
                             f"{digest!r}")
    data = w.api.artifact(digest)
    try:
        return json.loads(data)
    except ValueError:
        raise AssertionError(f"the contract of {name}, {digest}, is not JSON: {data[:200]!r}") from None


def check_names(checks):
    """Check references by their name alone, with a project kept: "default/c1@1" is "c1", and
    "drome/nonempty@1" is "drome/nonempty"."""
    out = []
    for c in checks or []:
        ref = name_of(c)
        project, _, bare = ref.rpartition("/")
        out.append(ref if project == RESERVED else bare)
    return out


def seconds_of(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return moment(value)


def drome_problems(w, own, owner):
    """What keeps `own`, the `admitted` record's `defaults.drome`, from holding the five values
    BS-362 names, and drome's instructions for n1."""
    problems = []
    if not isinstance(own, dict):
        return [f"`defaults.drome` is {own!r}, not an object of each field to its value"]
    if own.get("questions") != QUESTIONS:
        problems.append(f"its questions are {own.get('questions')!r}, not {QUESTIONS}")
    node = (own.get("nodes") or {}).get(NODE)
    if not isinstance(node, dict):
        problems.append(f"it holds no node {NODE} under `nodes`: {own.get('nodes')!r}")
        node = {}
    if node.get("instructions") != INSTRUCTIONS:
        problems.append(f"the instructions of {NODE} are {node.get('instructions')!r}, not "
                        f"{INSTRUCTIONS!r}")
    output = node.get("output")
    if not isinstance(output, dict) or (output.get("strength"), check_names(output.get("checks"))) != (
            OUTPUT["strength"], OUTPUT["checks"]):
        problems.append(f"the output contract of {NODE} is {output!r}, not {OUTPUT}")
    accepts = own.get("accepts")
    if not isinstance(accepts, dict) or check_names(accepts.get("checks")) != ACCEPTS["checks"] or \
            set(accepts) - {"checks"}:
        problems.append(f"its acceptance contract is {accepts!r}, not {ACCEPTS}")
    if own.get("result") != NODE:
        problems.append(f"its result is {own.get('result')!r}, not {NODE}")
    if own.get("approvers") != [owner]:
        problems.append(f"its approvers are {own.get('approvers')!r}, not the owner, [{owner!r}]")
    return problems


# --- the built-in Checks


def contract_node(w, check, text):
    """j1's one node, n1, a program that hands over `text`, exactly these bytes, whose output
    contract is the Check `check`; the job's contract is drome/nonempty, a built-in too, so that no
    Check of the job runs in a unit."""
    w.job_name, w.node_name = JOB, NODE
    w.node = {"program": {"image": w.program_image(), "script": programs.emit(text)}, "tools": [],
              "output": {"checks": [check], "strength": "executable"}}
    w.emitted[NODE] = text.encode()
    w.contract["accepts"] = copy.deepcopy(ACCEPTS)


def checks_of(log, node, check):
    """The `check` records of `check` on the outputs of `node`'s attempts."""
    mine = {a.get("attempt") for a in log.attempts_of(node)}
    return [r["body"] for r in log.kind("check")
            if r["body"].get("attempt") in mine and check_names([r["body"].get("check")]) == [check]]


def check_units(units):
    return [u for u in units if u.get("role") == "check"]


# --- the receipt


def checked_only(receipt):
    return receipt.get("checkedOnly")


# --- area 8.4: a node's kind, inferred (ARCHITECTURE.md, "drome's API, from area 8.4")


def require_kinds(w):
    return "" if "8.4" in w.areas_built() else (
        "not implemented: drome's build does not list area 8.4, a node's kind inferred; ")


def program_of(w, node):
    """A program that hands over a JSON string of its own, `"<node> <nonce>"`, and nothing else of
    a program node's; the bytes are kept, to tell that it ran."""
    text = f'"{node} {programs.nonce()}"'
    state(w).setdefault("emitted", {})[node] = text.encode()
    return {"image": w.program_image(), "command": ["/bin/sh", "-c", programs.emit(text)]}


def kinds_job(w, agent, program, model=None, declared=False, reads=False):
    """BS-375's and BS-376's job: the agent node declaring its task, and its model when given, and no
    kind; the program node declaring a program and, when `declared`, `executes: program`, and
    nothing else. The job declares its budget and its result, the agent node, since it has two
    nodes; drome supplies the rest (area 8.3). With `reads`, the agent node reads the program
    node's output, so that the program runs before the job is discharged: FS-262 cancels what does
    not feed the result (BS-375)."""
    a = {"name": agent, "task": TASK}
    if model:
        a["model"] = model
    if reads:
        a["inputs"] = [{"from": program}]
    p = {"name": program}
    if declared:
        p["executes"] = "program"
    p["program"] = program_of(w, program)
    return job([a, p], result=agent)


def inferred(m):
    """`m` with each node that declares no kind given the one drome infers: a program node if it
    declares `program`, an agent node otherwise (FS-440)."""
    done = copy.deepcopy(m)
    for node in done["spec"]["nodes"]:
        if "executes" not in node:
            node["executes"] = "program" if "program" in node else "agent"
    return done


def own_kinds_job(w, m, agent, program):
    """`m` submitted as the scenario's job, its agent node on tm scripted to answer at once, and
    waited for to end once admitted."""
    w.job_name, w.node_name = JOB, agent
    w.node = {"model": MODEL, "tools": []}
    w.extra_nodes = {program: {}}
    w.script_model()
    o = submit(w, JOB, m)
    if o.get("outcome") == "admitted" and o.get("job"):
        w.job_id = o["job"]
        w.on_admitted(w.api)
        w.settle()
    return o


def kinds_recorded(w):
    """The `admitted` record's `defaults.drome.nodes`, each node's values drome supplied."""
    got = submitted(w)
    o = got["answer"]
    if o.get("outcome") != "admitted" or not got.get("job"):
        raise AssertionError(f"{require_kinds(w)}drome answered {JOB} {o.get('outcome')!r}, not "
                             f"admitted, with the reasons {o.get('reasons')!r}")
    own = defaults_of(admitted_body(w)["body"]).get("drome")
    nodes = own.get("nodes") if isinstance(own, dict) else None
    if not isinstance(nodes, dict):
        raise AssertionError(f"{require_kinds(w)}the admitted record of {JOB} records no "
                             f"`defaults.drome.nodes`: {own!r}")
    return nodes


def executes_of(nodes, node):
    entry = nodes.get(node)
    return entry.get("executes") if isinstance(entry, dict) else None
