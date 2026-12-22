# SPDX-License-Identifier: Apache-2.0
"""Areas 9.1 and 9.2's support: Conversations, the nodes that join them, what their agents post,
what drome pushes into their requests, and how a member waits (BEHAVIOUR-SPECS.md, 9.1 and 9.2;
ARCHITECTURE.md, "drome's API, from area 9.1" and "from area 9.2").

- **A Conversation** is applied by the owner, the tests' own user, into the project its step names,
  with the labels the step gives it and a description of its own; its versions are counted here,
  from 1, and read back with `conversation(name)`. Everything the scenario declares names its
  project, `default` unless it says another (World.project): BS-333 makes the owner a member of
  `other` too, and drome then refuses a manifest that names none.
- **A member** is an agent on `tm` whose instructions hold a text of its own, by which `tm`
  answers it with a route of its own, counted by request, so that a new attempt goes on where the
  last stopped ("For the test session": every member is an agent on tm). In area 9.2 a step may
  put a node on another test model, `m1`, registered by the Background as a tm of its own: that
  node's route is then m1's, and its requests are read from m1. A node that joins nothing
  is built the same way, without `agora`. A post is `tm`'s call of `drome_post` with the marker in
  its `text`; a node that reads calls `probe-reads`, or `probe-private`, whose declared source is
  private to `p-4711` (area 2.5), or `drome_read`.
- **A job** holds the members its steps name, the first named its result, and is submitted as World
  submits one, its contract's decision held as in the earlier areas, so that a member that ends
  first does not end the others (FS-262). Several jobs of one scenario share `tm`; a request is a
  node's when its `user` is one of the node's attempts in its job's log (area 3.1), a resolver's
  when that attempt `resolves` a question (area 4.2).
- **What waits for what.** "Held before its nth request" is the seam `hold_request(job, node, n)`,
  armed by the job's manifest name before the job is applied, and released once the post it waits
  for is recorded as `posted` in the posting job's log. A member that posts waits at `tm` first,
  at a wait step of its own, until the members that must have sent their first request have.
- **A push** (area 9.2, "The push") is a `user` message of a request holding, for each
  conversation, the line `drome: agora <conversation>`; then, when messages were left out,
  `drome: earlier messages left out: <n>; drome_read <digest> gives them`; then each message as
  `[<tag>] <text>`, a text of several lines kept as it is. A request **carries a marker** when a
  message of a push holds it, and carries it **signed `[t]`** when that message's line begins
  `[t] `. Area 9.1's push, `drome: agora: ` and its JSON, is no push here: a drome that sends it
  is told so in the step's failure.
- **The message a push carried** is named as from a job, a node and an attempt by the `pushed`
  record of the request: the message artifacts its `messages` list, each `from` as stored, the job
  by its id or its manifest name, the attempt by its id or its number among the node's attempts,
  which the specs leave to the code.
- **A wait** is the member's scripted call of `drome_wait`. How long it took is the time from the
  test model's sending the whole response that carries the call ("doneAt") to its receiving the
  request that carries the call's result ("arrivedAt"), as the test model saw them ("For the test
  session").
"""
import copy
import json
import re
import time

from doubles.tm import text_of
from support import answerers, renamed
from support import context as ctx
from support import projects as pj
from support.records import Log, name_of
from support.world import RUNNING, SETTLE_WAIT

MODEL = "tm"
DEFAULT = "default"
OTHER = "other"                      # the project of c9 (area 6.1's steps)
READS = "probe-reads"
PRIVATE_TOOL = "probe-private"       # a reads tool whose results are private to p-4711 (BS-340)
POST = "drome_post"
READ = "drome_read"
WAIT = "drome_wait"
OLD_PREFIX = "drome: agora: "        # area 9.1's push, its JSON after it: not area 9.2's
HEADER = re.compile(r"drome: agora ([^\s:]\S*)")
EARLIER = re.compile(r"drome: earlier messages left out: (\d+); drome_read (\S+) gives them")
SIGNED = re.compile(r"\[([^\]\n]+)\] ")
PRINCIPAL = "p-4711"
OWNER = pj.OWNER
MEMBER_DEFAULT = answerers.PERSON_1  # a member of `default` its policy does not allow p-4711
MEMBER_OTHER = answerers.PERSON_2    # a member of `other`
# What only a resolver's first request carries (area 4.2, test/steps/questions.py).
RESOLVER_TEXT = "is blocked and asks you"
WHY = "which repository is meant?"
OPTIONS = ["drome", "drome-tester"]
NOT_ENDED = RUNNING | {None, "blocked"}
POSTED_WAIT = 90.0                   # the longest a post is waited for to be recorded
SPILL = {"limitBytes": 65536, "headBytes": 4096, "tailBytes": 4096}
# BS-338: what alternates in the requests of its member, each part this many bytes, and how many
# rounds of a result and a message: 2 * ROUNDS * PART / 3 tokens, three times its budget of 8000.
PART = 3600
ROUNDS = 10
# BS-337: tm's context window, so that the member's budget, which is the window's, holds the two
# newest messages and the one drome_read gives back without pruning either.
WIDE_WINDOW = 200000
LABELS = {
    "internal, no use restriction, trusted":
        {"confidentiality": {"level": "internal"}, "use": [], "integrity": "trusted"},
    "internal, research-only, untrusted":
        {"confidentiality": {"level": "internal"}, "use": ["research-only"], "integrity": "untrusted"},
    "public, trusted":
        {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"},
    "internal, untrusted":
        {"confidentiality": {"level": "internal"}, "use": [], "integrity": "untrusted"},
}


def private_to(principal):
    """"Labelled private to p-4711", as a Conversation declares it: the confidentiality alone, the
    rest completed as an import's is (ARCHITECTURE.md, "Registering a Conversation")."""
    return {"confidentiality": {"level": "private", "principal": principal}}


def private_trusted(principal):
    """Data private to `principal`, as a Dataset or a tool's source declares it."""
    return {"confidentiality": {"level": "private", "principal": principal}, "use": [],
            "integrity": "trusted"}


def state(w):
    """What the steps note: the Conversations, the nodes and jobs, the holds and waits, and the
    answer to the scenario's last submission."""
    s = w.agora
    if not s:
        s.update(conversations={}, nodes={}, jobs={}, routes=[], holds=[], answer=None,
                 order=[], markers={}, reads={})
    return s


def require_built(w, what):
    """A step that cannot go on without area 9.1 says so, as not built, rather than erring."""
    if "9.1" not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area 9.1, the agora: {what}")


def in_project(w):
    """Every manifest of the scenario names its project, `default` unless a step names another."""
    if w.project is None:
        w.project = DEFAULT


# --- Conversations


def manifest(name, version, project, labels, description):
    spec = {"description": description}
    if labels is not None:
        spec["labels"] = copy.deepcopy(labels)
    return {"apiVersion": "drome/v0", "kind": "Conversation",
            "metadata": {"name": name, "version": version, "project": project}, "spec": spec}


def describe(name, version):
    return f"A conversation of a behaviour test of drome, {name}, as declared at version {version}."


def submit_conversation(w, name, project, labels, description=None):
    """The next version of the Conversation `name` of `project`, by the owner: drome's answer,
    whatever it is, kept for the Then steps. A version registered is counted."""
    in_project(w)
    s = state(w)
    held = s["conversations"].get(name)
    version = (held["versions"][-1] if held and held["versions"] else 0) + 1
    m = manifest(name, version, project, labels, description or describe(name, version))
    o = pj.apply_as(w, OWNER, [m])[0]
    s["answer"] = {"kind": "Conversation", "name": name, "version": version, "object": o,
                   "labels": copy.deepcopy(labels)}
    if o.get("outcome") == "registered":
        entry = s["conversations"].setdefault(name, {"project": project, "labels": copy.deepcopy(labels),
                                                     "versions": []})
        entry["versions"].append(o.get("version") or version)
    return o


def register(w, name, project, labels):
    """The Conversation, registered: drome must register it."""
    if project != DEFAULT:
        pj.set_project(w, project, as_owner_only=True)
    o = submit_conversation(w, name, project, labels)
    if o.get("outcome") != "registered":
        built = "" if "9.1" in w.areas_built() else "not implemented: drome's build does not list area 9.1; "
        raise AssertionError(f"{built}drome answered Conversation {name} {o.get('outcome')!r}, not "
                             f"'registered': {o.get('reasons')}")
    return o


def of_conversation(w, name):
    got = state(w)["conversations"].get(name)
    if not got:
        raise AssertionError(f"the scenario registered no Conversation {name}")
    return got


def conversation_record(w, name):
    """GET /v0/conversations/<name>: as role(name) answers, with the completed `labels`."""
    got = w.api.conversation(name)
    if not isinstance(got, dict) or not isinstance(got.get("versions"), list):
        raise AssertionError(f"client.conversation({name}) answered {got!r}, not {{\"name\", "
                             "\"project\", \"versions\": [...], \"labels\"}")
    return got


# --- the doubles


def ensure_model(w, window=None):
    """tm, registered once, with the window a scenario needs or the harness's."""
    if MODEL in w.models:
        return
    if window:
        w.windows[MODEL] = window
    w.register_model(MODEL)


def ensure_reads(w):
    if READS not in w.classes:
        w.register_tools([(READS, "reads")])


def ensure_private_tool(w, principal=PRINCIPAL):
    """PRIVATE_TOOL, a reads tool of `shared` whose results are private to `principal`."""
    if PRIVATE_TOOL not in w.classes:
        w.add_tool(PRIVATE_TOOL, "reads", {"source": private_trusted(principal)})


def dataset(w, name, labels):
    """The Dataset `name` of the scenario's project, with `labels` and one item of its own."""
    from support import programs
    if name not in w.datasets:
        w.datasets[name] = copy.deepcopy(labels)
        w.apply([w.dataset_manifest(name)])
    if not w.imported.get(name):
        data = json.dumps(f"item of {name} {programs.nonce()}").encode()
        got = w.api.import_artifact(name, data)
        digest = (got or {}).get("digest") if isinstance(got, dict) else None
        if not isinstance(digest, str) or len(digest) != 64:
            raise AssertionError(f"import_artifact({name}) answered {got!r}, not {{\"digest\"}}")
        w.imported[name] = [digest]
    return name


def dataset_named(labels):
    """A Dataset's name for its labels, the same labels naming the same Dataset."""
    conf = labels["confidentiality"]
    parts = [conf["level"], conf.get("principal") or "", *labels.get("use", []), labels["integrity"]]
    return "ds-" + "-".join(p for p in parts if p)


# --- members, their scripts and their jobs


def tag(w, node):
    """The text only `node`'s instructions hold, by which tm tells its requests apart."""
    return f"agora member {node} {w.marker('agora-' + node)}"


def post(conversation, text):
    return {"call": {"name": POST, "arguments": {"conversation": conversation, "text": text}}}


def call(tool, arguments):
    return {"call": {"name": tool, "arguments": dict(arguments)}}


def gated(name, step):
    """`step`, once the wait `name` is released at tm."""
    return {"wait": name, "then": step}


def fail_question():
    """drome_fail, class underspecified, with options: the node blocks with a question (FS-105)."""
    return {"call": {"name": renamed.end_tool(), "arguments": {"class": "underspecified", "reason": WHY,
                                                         "options": list(OPTIONS)}}}


def node(w, name, job, conversations=(), steps=(), **extra):
    """`name`, an agent on tm in `job`, joining `conversations` (none for []), answered at tm by
    `steps` and then a final answer of its own; `extra` is what else it declares, such as a
    resolver, a context budget or its recovery."""
    in_project(w)
    s = state(w)
    if name in s["nodes"] and s["nodes"][name]["job"] != job:
        raise AssertionError(f"{name} is a node of {s['nodes'][name]['job']}, not of {job}")
    entry = s["nodes"].setdefault(name, {"job": job, "conversations": [], "steps": [], "extra": {},
                                         "inputs": [], "reads": []})
    if conversations:
        entry["conversations"] = list(conversations)
    if steps:
        entry["steps"] = list(steps)
    entry["extra"].update(copy.deepcopy(extra))
    jobs = s["jobs"].setdefault(job, {"nodes": [], "policy": None, "job": None, "answer": None})
    if name not in jobs["nodes"]:
        jobs["nodes"].append(name)
    if name not in s["order"]:
        s["order"].append(name)
    return entry


def of_node(w, name):
    got = state(w)["nodes"].get(name)
    if not got:
        raise AssertionError(f"the scenario has no node {name}")
    return got


def model_of(w, name):
    """The test model the node runs on: the one a step declared ("n3 on m1"), else tm."""
    return of_node(w, name)["extra"].get("model") or MODEL


def models_of(w):
    """The test models the scenario's nodes run on, tm first."""
    out = [MODEL]
    for n in state(w)["order"]:
        m = model_of(w, n)
        if m not in out:
            out.append(m)
    return out


def job_of(w, name):
    """The job of the node `name`, or the job `name` itself."""
    s = state(w)
    if name in s["jobs"]:
        return s["jobs"][name]
    return s["jobs"][of_node(w, name)["job"]]


def job_name_of(w, node_name):
    return of_node(w, node_name)["job"]


def job_policy(w, job):
    """The job's own Policy spec, made empty the first time a step gives it anything: a step of a
    closed area that sets a job's policy, such as its loop threshold (area 1.5), sets it here once
    a Conversation is registered."""
    j = state(w)["jobs"].setdefault(job, {"nodes": [], "policy": None, "job": None, "answer": None})
    if j["policy"] is None:
        j["policy"] = {}
    return j["policy"]


def spill_policy(w, job, spill=None):
    """The job's own Policy, spilling as `spill` or SPILL says."""
    job_policy(w, job).setdefault("context", {})["spill"] = dict(spill or SPILL)


def wait_limit(w, job, seconds):
    """The job's own Policy, declaring `agora.waitSeconds` (FS-460), or no wait limit for None: a
    Policy of its own that declares none."""
    spec = job_policy(w, job)
    if seconds is None:
        spec.pop("agora", None)
    else:
        spec.setdefault("agora", {})["waitSeconds"] = seconds


def node_spec(w, name):
    """The node as the job declares it (World.node_entry builds its entry)."""
    entry = of_node(w, name)
    spec = {"model": MODEL, "tools": [], "instructions":
            f"Call the tools you are asked to, then answer. You are {tag(w, name)}.",
            "task": f"A step {name} of a behaviour test of drome, which talks through the agora."}
    for step in entry["steps"]:
        spec_step = step.get("then", step) if isinstance(step, dict) else step
        target = ((spec_step or {}).get("call") or {}).get("name")
        if target in (READS, PRIVATE_TOOL) and target not in spec["tools"]:
            spec["tools"].append(target)
    if entry["conversations"]:
        spec["agora"] = list(entry["conversations"])
    spec.update(copy.deepcopy(entry["extra"]))
    return spec


def policy_manifest(w, job):
    spec = copy.deepcopy(state(w)["jobs"][job]["policy"])
    if w.channel and "notify" not in spec:
        spec["notify"] = w.channel
    return {"apiVersion": "drome/v0", "kind": "Policy",
            "metadata": {"name": f"policy-{job}", "version": 1}, "spec": spec}


def job_manifest(w, job):
    """The Job `job`: its nodes in the order the steps named them, the first its result; each
    declares the outputs and the Datasets it reads."""
    j = state(w)["jobs"][job]
    nodes = [(n, node_spec(w, n)) for n in j["nodes"]]
    doc = w.job_doc(job, nodes, policy=f"policy-{job}" if j["policy"] is not None else None)
    for entry in doc["spec"]["nodes"]:
        n = of_node(w, entry["name"])
        inputs = [{"from": p} for p in n["reads"]] + [{"dataset": d} for d in n["inputs"]]
        if inputs:
            entry["inputs"] = inputs
    return doc


def route(w, name):
    entry = of_node(w, name)
    return {"match": tag(w, name), "steps": copy.deepcopy(entry["steps"]), "by": "request",
            "final": f"output of {name} {w.marker('final-' + name)}"}


def script(w, resolvers=()):
    """Each test model answers the nodes on it by their routes, tm the resolvers first, since a
    resolver's request may hold what its node's does; the routes are kept in this order, so that a
    route added later (add_route) keeps the others' counts. tm is registered first, unless a step
    registered it already, since every member runs on it unless a step says otherwise, and no step
    of BS-335 or BS-342 registers it; any other model is the Background's."""
    ensure_model(w)
    s = state(w)
    s["routes"] = {}
    s["scripted"] = set(s["order"])
    for m in models_of(w):
        if m in (w.claude.get("models") or {}):
            continue  # a Model on Claude Code's wire, scripted by area 1.11's steps
        if m not in w.doubles:
            w.register_model(m)
        names = [n for n in s["order"] if model_of(w, n) == m]
        theirs = list(resolvers) if m == MODEL else []
        routes = [{"match": RESOLVER_TEXT, "final": f"{r} answers: the repository is {OPTIONS[0]}"}
                  for r in theirs]
        routes += [route(w, n) for n in names]
        s["routes"][m] = [("resolver", r) for r in theirs] + [("node", n) for n in names]
        w.doubles[m].control("script", {"steps": [], "by": "request", "final": "no route matched",
                                        "routes": routes})


def add_route(w, name, steps):
    """`name`'s route added after those there are on its model, with `steps`: for a node whose
    request waits at its model while the test reads it."""
    s = state(w)
    of_node(w, name)["steps"] = list(steps)
    m = model_of(w, name)
    w.doubles[m].control("route", route(w, name))
    s["routes"].setdefault(m, []).append(("node", name))
    s["scripted"].add(name)


def route_index(w, name):
    """The index of `name`'s route on its model."""
    m = model_of(w, name)
    for i, (kind, n) in enumerate(state(w)["routes"].get(m) or []):
        if kind == "node" and n == name:
            return i
    raise AssertionError(f"{m} has no route for {name}")


def arm_holds(w, holds):
    """The seam hold-request on each (node, n), by its job's manifest name, before the job is
    applied."""
    for node_name, n in holds:
        job = job_name_of(w, node_name)
        w.api.seam("hold_request", job, node_name, n)
        state(w)["holds"].append((job, node_name, n))


def release_hold(w, node_name, n):
    job = job_name_of(w, node_name)
    w.api.seam("hold_request", job, node_name, n, release=True)


def release_wait(w, name):
    """The wait `name`, released at every test model the nodes run on: each name is one node's."""
    for m in models_of(w):
        if m in w.doubles:
            w.doubles[m].control("release", {"wait": name})


def submit_jobs(w, jobs):
    """Each of `jobs` submitted, as World submits a job, with its own policy first if it has one;
    each must be admitted. The doubles read the first one's log."""
    s = state(w)
    for job in jobs:
        j = s["jobs"][job]
        if j["policy"] is not None:
            w.apply([policy_manifest(w, job)])
        got = w.submit([job_manifest(w, job)])[0]
        j["answer"], j["job"] = got, got.get("job")
        if got.get("outcome") != "admitted" or not got.get("job"):
            raise AssertionError(f"drome answered the job {job} {got.get('outcome')!r}, not admitted: "
                                 f"{got.get('reasons')}")
        if not w.job_id:
            w.job_name, w.job_id = job, got["job"]
            for d in w.doubles.values():
                d.control("configure", {"socket": str(w.drome.socket), "job": w.job_id})
        else:
            w.helper_jobs.append(got["job"])


def submit_one(w, job):
    """`job` submitted, whatever drome answers, the answer kept as the steps of the closed areas
    read a submission's: World.answer, and area 8.1's for "the job is rejected, the reason naming
    the node"."""
    from support import roles as rl
    s = state(w)
    j = s["jobs"][job]
    if j["policy"] is not None:
        w.apply([policy_manifest(w, job)])
    got = w.submit([job_manifest(w, job)])[0]
    j["answer"], j["job"] = got, got.get("job") if got.get("outcome") == "admitted" else None
    s["answer"] = {"kind": "Job", "name": job, "object": got}
    rl.state(w)["answer"] = {"object": got}
    return got


def job_id(w, job):
    j = state(w)["jobs"].get(job)
    if not j:
        raise AssertionError(f"the scenario has no job {job}")
    if not j["job"]:
        a = j["answer"] or {}
        raise AssertionError(f"{job} was not admitted: drome answered {a.get('outcome')!r}, "
                             f"{a.get('reasons')!r}")
    return j["job"]


def log_of(w, job):
    return Log(w.api.view(job=job_id(w, job), show="log")["records"])


def node_state(w, node_name):
    info = (((w.api.view(job=job_id(w, job_name_of(w, node_name)), show="state") or {}).get("nodes") or {})
            .get(node_name)) or {}
    return info


def wait_for(w, what, ask, timeout=SETTLE_WAIT):
    got = ctx.wait_until(lambda: ask() if w.drome.alive() else "stopped", timeout)
    if got == "stopped":
        raise w.drome.not_reachable(f"drome stopped while waiting for {what}")
    if not got:
        raise AssertionError(f"{what} had not happened after {timeout:.0f} s")
    return got


def ended(w, nodes, timeout=SETTLE_WAIT):
    """Waits until each of `nodes` has ended; one that has not is left to the Then steps."""
    try:
        wait_for(w, f"{', '.join(nodes)} ended",
                 lambda: all(node_state(w, n).get("state") not in NOT_ENDED for n in nodes), timeout)
    except AssertionError:
        pass


def all_nodes(w):
    return [n for j in state(w)["jobs"].values() if j["job"] for n in j["nodes"]]


# --- what tm received


def received(w, model=None):
    """What `model` received, or every test model the nodes run on, each request marked with its
    model under "model"; a request's "n" is its number at its own model."""
    out = []
    for m in ([model] if model else models_of(w)):
        if m not in w.doubles:
            continue
        for e in w.doubles[m].received():
            e["model"] = m
            out.append(e)
    return out


def attempts(w, node_name, log=None):
    """The node's own attempts, in order, as their attempt-started records: not its resolver's."""
    log = log or log_of(w, job_name_of(w, node_name))
    return [a for a in log.attempts_of(node_name) if not a.get("resolves")]


def resolver_attempts(w, node_name, log=None):
    log = log or log_of(w, job_name_of(w, node_name))
    return [r["body"] for r in log.kind("attempt-started") if r["body"].get("resolves")]


def requests_by(w, attempt_ids, step_only=True, got=None):
    got = received(w) if got is None else got
    if step_only:
        got = ctx.step_requests(got)
    return [e for e in got if (e.get("body") or {}).get("user") in attempt_ids]


def requests_of(w, node_name, step_only=True, attempt=None):
    """The requests tm received for `node_name`'s attempts, or its `attempt`-th alone (from 1)."""
    found = attempts(w, node_name)
    if attempt is not None:
        if len(found) < attempt:
            raise AssertionError(f"{node_name} had {len(found)} attempts, not an attempt {attempt}: "
                                 f"{[a.get('attempt') for a in found]}")
        found = [found[attempt - 1]]
    return requests_by(w, {a.get("attempt") for a in found} - {None}, step_only)


def mine(w, node_name, step_only=True, attempt=None):
    """As requests_of, at least one: a node that never asked its model leaves nothing to check."""
    got = requests_of(w, node_name, step_only, attempt)
    if not got:
        raise AssertionError(f"{model_of(w, node_name)} received no request of {node_name}"
                             + (f"'s attempt {attempt}" if attempt else "") +
                             f", whose attempts are {[a.get('attempt') for a in attempts(w, node_name)]}; "
                             f"it received {len(received(w))} requests in all")
    return got


def with_calls(w, node_name):
    """Every request of `node_name`'s attempts, step and summary requests alike, each with "calls":
    the model call it was sent for. An attempt makes one model call at a time, so its step
    requests at tm, in order, are its step intents to the model in the log, in order, and its
    summary requests its summary intents."""
    log = log_of(w, job_name_of(w, node_name))
    got = received(w)
    out = []
    for a in attempts(w, node_name, log):
        aid = a.get("attempt")
        intents = [r["body"] for r in log.kind("intent")
                   if r["body"].get("attempt") == aid and (r["body"].get("target") or {}).get("kind") == "model"]
        for summary in (False, True):
            reqs = [e for e in got if (e.get("body") or {}).get("user") == aid
                    and bool(e.get("summary") or ctx.is_summary(e.get("body"))) == summary]
            calls = [i.get("call") for i in intents if (i.get("purpose") == "summary") == summary]
            if len(calls) != len(reqs):
                raise AssertionError(f"attempt {aid} of {node_name} sent {MODEL} {len(reqs)} "
                                     f"{'summary' if summary else 'step'} requests, and its job's log "
                                     f"records {len(calls)} such model calls: {calls}")
            for e, c in zip(reqs, calls):
                e["calls"] = [c]
                out.append(e)
    if not out:
        raise AssertionError(f"{MODEL} received no request of {node_name}")
    return sorted(out, key=lambda e: e.get("n", 0))


def user_texts(entry):
    return [text_of(m.get("content")) for m in ctx.messages(entry)
            if isinstance(m, dict) and m.get("role") == "user"]


def pushes(entry):
    """The pushes a request carries, one for each conversation's block, in order: {"conversation",
    "earlier": {"count", "reference", "line"} or None, "lines": the block's lines, "messages":
    [{"tag", "text", "line", "conversation"}]}. A line after a message's that is no line of drome's
    and not signed is that message's text going on."""
    out = []
    for t in user_texts(entry):
        lines = t.split("\n")
        if not any(HEADER.fullmatch(line) for line in lines):
            continue
        block, msg = None, None
        for line in lines:
            h = HEADER.fullmatch(line)
            if h:
                block, msg = {"conversation": h.group(1), "earlier": None, "lines": [line],
                              "messages": []}, None
                out.append(block)
                continue
            if block is None:
                continue
            block["lines"].append(line)
            e = EARLIER.fullmatch(line)
            if e and not block["messages"] and block["earlier"] is None:
                block["earlier"] = {"count": int(e.group(1)), "reference": e.group(2), "line": line}
                continue
            s = SIGNED.match(line)
            if s:
                msg = {"tag": s.group(1), "text": line[s.end():], "line": line,
                       "conversation": block["conversation"]}
                block["messages"].append(msg)
            elif msg is not None:
                msg["text"] += "\n" + line
    for block in out:
        for msg in block["messages"]:
            msg["text"] = msg["text"].rstrip("\n")
    return out


def old_form(entry):
    """What to say of a request carrying area 9.1's push, `drome: agora: ` and its JSON, in place of
    area 9.2's lines: "" when it carries none."""
    if any(t.startswith(OLD_PREFIX) for t in user_texts(entry)):
        return (f"; it carries a push in area 9.1's form, {OLD_PREFIX!r} and its JSON, not area "
                "9.2's signed lines")
    return ""


def pushed(entry):
    """Every message the request's pushes carry, in order."""
    return [m for p in pushes(entry) for m in p["messages"]]


def carrying(w, entry, marker):
    """The messages pushed in `entry` whose text holds `marker`."""
    value = w.marker(marker)
    return [m for m in pushed(entry) if value in m["text"]]


def described(entry):
    """What a failure says a request pushes: each message's line, cut short."""
    return [m["line"][:80] for m in pushed(entry)]


def signed_problems(w, entry, marker, tag):
    """What keeps `entry` from carrying `marker` signed `[tag]`: a line of a push that begins
    `[tag] ` and holds the marker."""
    found = carrying(w, entry, marker)
    if not found:
        return [f"request {entry.get('n')} carries no pushed message holding marker {marker}: it "
                f"pushes {described(entry)}{old_form(entry)}"]
    if not any(m["tag"] == tag for m in found):
        return [f"request {entry.get('n')} carries marker {marker} signed "
                f"{['[' + m['tag'] + ']' for m in found]}, not [{tag}]"]
    return []


# --- what the pushed records name


def pushed_records(w, node_name, attempt=None):
    """The `pushed` records of `node_name`'s attempts, or of its `attempt`-th alone (from 1), in
    order."""
    log = log_of(w, job_name_of(w, node_name))
    found = attempts(w, node_name, log)
    if attempt is not None:
        found = found[attempt - 1:attempt]
    ids = {a.get("attempt") for a in found} - {None}
    return [r["body"] for r in log.kind("pushed") if r["body"].get("attempt") in ids]


def message_artifact(w, digest):
    """The message a `pushed` record lists, as stored: its canonical JSON."""
    data = w.api.artifact(digest)
    try:
        got = json.loads(data.decode("utf-8") if isinstance(data, bytes) else data)
    except (ValueError, AttributeError):
        raise AssertionError(f"the message {digest} a pushed record lists is not JSON: {str(data)[:200]!r}")
    if not isinstance(got, dict):
        raise AssertionError(f"the message {digest} a pushed record lists is {got!r}, not an object")
    return got


def pushed_holding(w, records, marker):
    """The messages the `records` list whose text holds `marker`."""
    value = w.marker(marker)
    out = []
    for r in records:
        for d in r.get("messages") or []:
            m = message_artifact(w, d)
            if value in str(m.get("text") or ""):
                out.append(m)
    return out


def from_problems(w, message, job, node_name, attempt):
    """What keeps `message` from being named as from `job`, `node_name` and its attempt number
    `attempt`."""
    frm = message.get("from") if isinstance(message.get("from"), dict) else {}
    problems = []
    if frm.get("job") not in (job_id(w, job), job):
        problems.append(f"it names the job {frm.get('job')!r}, not {job} ({job_id(w, job)})")
    if frm.get("node") != node_name:
        problems.append(f"it names the node {frm.get('node')!r}, not {node_name}")
    found = attempts(w, node_name)
    want = found[attempt - 1].get("attempt") if len(found) >= attempt else None
    if frm.get("attempt") not in (want, attempt) or frm.get("attempt") is None:
        problems.append(f"it names the attempt {frm.get('attempt')!r}, not attempt {attempt} of "
                        f"{node_name} ({want})")
    return problems


def calls_in(entry):
    """The tool calls tm answered `entry` with: [{"id", "name", "arguments"}]."""
    return list(entry.get("tool_calls") or [])


def result_for(entries, call_id):
    """The text of the tool message for `call_id` in the first of `entries` that carries one."""
    for e in entries:
        for cid, text in ctx.results_of(e):
            if cid == call_id:
                return e, text
    return None, None


def post_answer(w, node_name):
    """The result drome gave `node_name`'s first call of drome_post, as JSON: (call, request, result)."""
    got = mine(w, node_name)
    for i, e in enumerate(got):
        for c in calls_in(e):
            if name_of(c.get("name")) == POST:
                after, text = result_for(got[i + 1:], c.get("id"))
                if after is None:
                    raise AssertionError(f"no request of {node_name} after request {e['n']} carries "
                                         f"the result of its drome_post call {c.get('id')}")
                try:
                    return c, after, json.loads(text)
                except ValueError:
                    return c, after, text
    raise AssertionError(f"tm never answered {node_name} with a call of {POST}")


def messages_of(w, conversation, user=OWNER):
    """messages(name) as `user`: {"conversation", "labels", "messages"}, or {"refused": {...}}."""
    if user == OWNER:
        drome = w.api.drome
        try:
            from doubles.common import plain
            return plain(w.api.raw.messages(conversation))
        except AttributeError:
            raise AssertionError("not implemented: the client has no messages()") from None
        except drome.Refused as e:
            from doubles.common import plain
            return {"refused": {"error": e.error, "reasons": plain(e.reasons),
                                "status": getattr(e, "status", None), "body": plain(getattr(e, "body", None))}}
        except drome.NotReachable as e:
            raise AssertionError(f"drome not reachable: messages({conversation}): {e}") from None
    got = answerers.call(w.drome.socket, user, "messages", conversation)
    return got["ok"] if "ok" in got else {"refused": got["refused"]}


def listed(w, conversation):
    """The messages the owner reads of `conversation`: drome must give them."""
    got = messages_of(w, conversation)
    if "refused" in got:
        r = got["refused"]
        raise AssertionError(f"drome refused the owner's read of {conversation}: {r.get('status')} "
                             f"{r.get('error')}: {r.get('reasons')}")
    msgs = got.get("messages") if isinstance(got, dict) else None
    if not isinstance(msgs, list):
        raise AssertionError(f"messages({conversation}) answered {got!r}, not {{\"conversation\", "
                             "\"labels\", \"messages\": [...]}")
    return msgs


# --- what the jobs' logs hold


def posted(w, job, conversation=None):
    """The `posted` records of `job`'s log, of `conversation` if given."""
    return [r["body"] for r in log_of(w, job).kind("posted")
            if conversation is None or r["body"].get("conversation") == conversation]


def wait_posted(w, job, n, what):
    """Waits until `job`'s log holds `n` posted records."""
    return wait_for(w, what, lambda: len(posted(w, job)) >= n, POSTED_WAIT)


def wait_requests(w, node_name, n, what):
    """Waits until the node's model has received `n` step requests by `node_name`'s route, whoever
    they are attributed to in the log: a request is seen before its attempt is read back."""
    idx = route_index(w, node_name)
    m = model_of(w, node_name)
    return wait_for(w, what, lambda: len([e for e in ctx.step_requests(received(w, m))
                                          if e.get("route") == idx or tag(w, node_name).encode()
                                          in ctx.raw(e)]) >= n, POSTED_WAIT)


def admitted_node(w, job, node_name):
    admitted = log_of(w, job).kind("admitted")
    if not admitted:
        raise AssertionError(f"the log of {job} holds no admitted record")
    found = [n for n in admitted[0]["body"].get("nodes") or [] if n.get("name") == node_name]
    if not found:
        raise AssertionError(f"the admitted record of {job} names no node {node_name}")
    return found[0]


def publication(w, node_name):
    """The digest `node_name` published, from its job's publication record."""
    got = [r["body"] for r in log_of(w, job_name_of(w, node_name)).kind("publication")
           if r["body"].get("node") == node_name]
    if not got:
        raise AssertionError(f"the log of {job_name_of(w, node_name)} holds no publication of {node_name}")
    return got[-1].get("artifact")


# --- the scenarios' runs


def released_in_turn(w, poster, conversation, members, marker, holds_at=2):
    """BS-336, BS-343: `poster` posts once the `members` have each sent their first request; once
    the post is recorded, each member's hold before its second request is released."""
    for m in members:
        wait_requests(w, m, 1, f"the first request of {m}")
    release_wait(w, f"post-{poster}")
    wait_posted(w, job_name_of(w, poster), 1, f"the post of {poster} to {conversation} recorded")
    for m in members:
        release_hold(w, m, holds_at)


def unblock(w, nodes):
    """Lets every wait at tm and every hold the scenario armed go, so that nothing it held
    outlives the run."""
    for m in models_of(w):
        try:
            w.doubles[m].control("release")
        except Exception:  # noqa: BLE001 - a double gone is found by what follows
            pass
    for job, node_name, n in state(w)["holds"]:
        try:
            w.api.seam("hold_request", job, node_name, n, release=True)
        except AssertionError:
            pass


def run(w):
    """Every job the steps built, run until each of its nodes has ended, as the scenario's Givens
    arranged it: a member that fails as transient once it has posted (BS-342), the alternation of
    BS-338, or each node by its route alone."""
    s = state(w)
    if s.get("alternation"):
        return run_alternation(w)
    script(w, resolvers=s.get("resolvers", ()))
    if s.get("transient"):
        # The fault falls on the failing node's second request, the third tm receives: its first
        # and the other member's are in first, and the other waits at tm until the retry has begun.
        w.doubles[MODEL].control("fault", {"fault": "drop", "requests": [len(received(w, MODEL)) + 3]})
    arm_holds(w, s.get("pending holds", []))
    submit_jobs(w, [j for j in s["jobs"] if s["jobs"][j]["job"] is None])
    if s.get("transient"):
        run_transient(w)
    ended(w, all_nodes(w))


def run_transient(w):
    """BS-342: the poster posts once both members have sent their first request; its second
    request meets a dropped connection, a transient failure, and its new attempt starts; then the
    other member goes on."""
    poster, other = state(w)["transient"]
    for n in (poster, other):
        wait_requests(w, n, 1, f"the first request of {n}")
    release_wait(w, f"post-{poster}")
    wait_posted(w, job_name_of(w, poster), 1, f"the post of {poster} recorded")
    wait_for(w, f"a second attempt of {poster}", lambda: len(attempts(w, poster)) >= 2)
    wait_for(w, f"the first request of the second attempt of {poster}",
             lambda: requests_of(w, poster, attempt=2))
    release_wait(w, f"after-{poster}")


def run_alternation(w):
    """BS-338: in each round the member's request is answered with a call of probe-reads, whose
    result carries the round's marker, and the member is held before its next request until the
    poster's post of the round, holding its own marker, is recorded."""
    s = state(w)
    poster, member = s["alternation"]["poster"], s["alternation"]["member"]
    script(w)
    w.doubles[READS].control("script", {"results": [text_of_part(w, f"alt-R{i}")
                                                    for i in range(1, ROUNDS + 1)]})
    arm_holds(w, [(member, n) for n in range(2, ROUNDS + 2)])
    submit_jobs(w, [j for j in s["jobs"] if s["jobs"][j]["job"] is None])
    job = job_name_of(w, poster)
    for i in range(1, ROUNDS + 1):
        wait_requests(w, member, i, f"request {i} of {member}")
        release_wait(w, f"post-{poster}-{i}")
        wait_posted(w, job, i, f"post {i} of {poster} recorded")
        release_hold(w, member, i + 1)
    ended(w, all_nodes(w))


def text_of_part(w, alias):
    """A part of BS-338's alternation, PART bytes holding the marker `alias` stands for."""
    return ctx.filler(f"part {w.marker(alias)} ", PART)


def alternate(w, poster, member, conversation):
    """BS-338's two members: `poster` posting one message per round, each a part with a marker of
    its own, and `member` calling probe-reads once per round."""
    s = state(w)
    job = job_name_of(w, member)
    spill_policy(w, job)
    node(w, poster, job, [conversation],
         [gated(f"post-{poster}-{i}", post(conversation, text_of_part(w, f"alt-P{i}")))
          for i in range(1, ROUNDS + 1)])
    of_node(w, member)["steps"] = [call(READS, {"q": i}) for i in range(1, ROUNDS + 1)]
    ensure_reads(w)
    s["alternation"] = {"poster": poster, "member": member,
                        "entered": [a for i in range(1, ROUNDS + 1) for a in (f"alt-R{i}", f"alt-P{i}")]}


def alternation_problems(w, member):
    """What keeps the markers from leaving `member`'s requests oldest first: request k carries a
    suffix of the 2(k-1) parts entered before it, the round's result before its message, and that
    suffix never starts earlier than the last request's did; and at least one result and one
    message have left."""
    entered = state(w)["alternation"]["entered"]
    problems, start, left = [], 0, set()
    for k, e in enumerate(mine(w, member), 1):
        delivered = entered[:2 * (k - 1)]
        text = ctx.raw(e).decode("utf-8", "replace")
        present = [i for i, a in enumerate(delivered) if w.marker(a) in text]
        first = len(delivered) - len(present)
        if present != list(range(first, len(delivered))):
            problems.append(f"request {e['n']} (step request {k} of {member}) carries the parts "
                            f"{[delivered[i] for i in present]} of {delivered}: not the newest of them")
        elif first < start:
            problems.append(f"request {e['n']} (step request {k} of {member}) carries "
                            f"{delivered[first]} again, which had left")
        start = max(start, first)
        left.update(delivered[:first])
    if not problems and not (any("-R" in a for a in left) and any("-P" in a for a in left)):
        problems.append(f"only {sorted(left) or 'nothing'} left the requests of {member}: a result "
                        "and a message must both have left for the order to show")
    return problems


# --- BS-337: messages posted in an earlier job


def backlog(w, conversation, size, markers):
    """`conversation` holds len(markers) messages of `size` bytes, in order, posted by "n0", a
    member in the job "j0", which has ended, its contract decided, before the scenario's job."""
    ensure_model(w, WIDE_WINDOW)
    state(w)["markers"]["backlog"] = list(markers)
    spill_policy(w, "j0")
    node(w, "n0", "j0", [conversation],
         [post(conversation, ctx.filler(f"message {w.marker(m)} ", size)) for m in markers])
    script(w)
    submit_jobs(w, ["j0"])
    wait_posted(w, "j0", len(markers), f"the {len(markers)} posts of n0 recorded")
    ended(w, ["n0"])
    if node_state(w, "n0").get("state") in NOT_ENDED:
        raise AssertionError("n0, which posted the backlog, had not ended")
    if "j0" in w.held_jobs:
        w.hold_acceptance("j0", release=True)
    wait_for(w, "j0 ended", lambda: (w.api.view(job=job_id(w, "j0"), show="state") or {}).get("state") not in NOT_ENDED)


def run_reader(w, job, reader):
    """BS-337: `reader`'s first request waits at tm while the test reads the reference its push
    carries; `reader` is then answered with a call of drome_read on it, then its final answer."""
    s = state(w)
    m = model_of(w, reader)
    first = len(received(w, m)) + 1
    w.doubles[m].control("hold", {"request": first})
    submit_jobs(w, [job])
    wait_for(w, f"the first request of {reader}", lambda: len(received(w, m)) >= first)
    entry = received(w, m)[first - 1]
    earlier = [p["earlier"] for p in pushes(entry) if p["earlier"]]
    ref = earlier[0]["reference"] if earlier else None
    s["reads"][reader] = {"request": first, "reference": ref}
    add_route(w, reader, [call(READ, {"reference": ref})] if isinstance(ref, str) else [])
    w.doubles[m].control("release")
    ended(w, [reader])


# --- who reads a conversation


def project_readers(w, principal):
    """`default`'s project policy, which lists the owner, the tests' own user, among the readers
    of `principal` ("For the test session", BS-346's readers)."""
    name = "agora-project"
    if w.project_extra.get(DEFAULT, {}).get("policy") == name:
        return
    spec = {"readers": [{"principal": principal, "people": [w.me()]}]}
    if w.channel:
        spec["notify"] = w.channel
    pj.registered(w, OWNER, {"apiVersion": "drome/v0", "kind": "Policy",
                             "metadata": {"name": name, "version": 1, "project": DEFAULT},
                             "spec": spec})
    w.project_extra.setdefault(DEFAULT, {})["policy"] = name
    pj.declare_all(w)


def project_spill(w, project, spill=None):
    """`project`'s own Policy, spilling as `spill` or SPILL says (area 9.3, BS-414: the spill
    limit of an owner's post is the project's policy's, as layered on the owner's)."""
    if project != DEFAULT:
        raise AssertionError(f"this area's project policy is {DEFAULT}'s, not {project}'s")
    name = "agora-project-spill"
    if w.project_extra.get(DEFAULT, {}).get("policy") == name:
        return
    if w.project_extra.get(DEFAULT, {}).get("policy"):
        raise AssertionError(f"{DEFAULT} already has the policy {w.project_extra[DEFAULT]['policy']}")
    spec = {"context": {"spill": dict(spill or SPILL)}}
    if w.channel:
        spec["notify"] = w.channel
    pj.registered(w, OWNER, {"apiVersion": "drome/v0", "kind": "Policy",
                             "metadata": {"name": name, "version": 1, "project": DEFAULT},
                             "spec": spec})
    w.project_extra.setdefault(DEFAULT, {})["policy"] = name
    pj.declare_all(w)


def readers_of_two_projects(w):
    """A member of `default`, MEMBER_DEFAULT, and one of `other`, MEMBER_OTHER, each declaring
    jobs: drome is started again with the owner named, before any job is admitted."""
    w.members_with({MEMBER_DEFAULT: (["Job"], [], None), MEMBER_OTHER: (["Job"], [], OTHER)})


def private_post(w, poster, conversation, principal, marker, job="j1"):
    """`poster`, a member of `conversation` that reads a Dataset private to `principal`, posts a
    message holding `marker`, in `job`, which runs until the post is recorded and the node ends."""
    project_readers(w, principal)
    ensure_model(w)
    name = dataset(w, dataset_named(private_trusted(principal)), private_trusted(principal))
    entry = node(w, poster, job, [conversation],
                 [post(conversation, f"A message of a behaviour test of drome holding {w.marker(marker)}.")])
    if name not in entry["inputs"]:
        entry["inputs"].append(name)
    script(w)
    submit_jobs(w, [job])
    wait_posted(w, job, 1, f"the post of {poster} to {conversation} recorded")
    ended(w, [poster])
    state(w)["markers"]["post"] = marker
    state(w)["poster"] = poster


# --- area 9.2: a member waits for a post (drome_wait)


def wait_call(seconds):
    return call(WAIT, {"seconds": seconds})


def waiting(w, node_name, seconds, times=1):
    """`node_name` calls drome_wait with `seconds`, `times` in a row, then gives its final answer;
    how many it was scripted to make is kept for the Then steps."""
    of_node(w, node_name)["steps"] = [wait_call(seconds) for _ in range(times)]
    state(w).setdefault("waits", {})[node_name] = [seconds] * times


def sent_wait(w, node_name):
    """The request of `node_name` whose response, sent whole, carries its first call of drome_wait:
    when that call reached drome. None until then."""
    idx = route_index(w, node_name)
    for e in ctx.step_requests(received(w, model_of(w, node_name))):
        if e.get("route") != idx or not e.get("doneAt"):
            continue
        if any(name_of(c.get("name")) == WAIT for c in calls_in(e)):
            return e
    return None


def wait_then_post(w, waiter, poster, conversation, text, delay):
    """BS-401: `poster` is held before its first request (hold_request), whose response posts
    `text`; it is let go `delay` seconds after the response carrying `waiter`'s call of drome_wait
    was sent whole, as its model saw it ("For the test session")."""
    s = state(w)
    of_node(w, poster)["steps"] = [post(conversation, text)]
    script(w)
    arm_holds(w, [(poster, 1)])
    submit_jobs(w, [j for j in s["jobs"] if s["jobs"][j]["job"] is None])
    sent = wait_for(w, f"the call of {WAIT} by {waiter} sent", lambda: sent_wait(w, waiter), POSTED_WAIT)
    left = sent["doneAt"] + delay - time.time()
    if left > 0:
        time.sleep(left)
    release_hold(w, poster, 1)
    s["post"] = {"poster": poster, "waiter": waiter, "released": time.time()}
    wait_posted(w, job_name_of(w, poster), 1, f"the post of {poster} to {conversation} recorded")
    ended(w, all_nodes(w))


def result_json(text):
    try:
        return json.loads(text) if isinstance(text, str) else text
    except ValueError:
        return text


def waits(w, node_name):
    """Each call of drome_wait `node_name`'s model answered it with, in order: {"call", "asked",
    "response", the request answered with the call, "after", the next request of its attempt that
    carries the call's result (None if none does), "result", that result as JSON, and "took", the
    seconds from the response being sent whole to that request arriving (None if either time is
    missing)}."""
    got = mine(w, node_name)
    out = []
    for i, e in enumerate(got):
        for c in calls_in(e):
            if name_of(c.get("name")) != WAIT:
                continue
            user = (e.get("body") or {}).get("user")
            later = [x for x in got[i + 1:] if (x.get("body") or {}).get("user") == user]
            after, text = result_for(later, c.get("id"))
            took = None
            if after is not None and e.get("doneAt") and after.get("arrivedAt"):
                took = after["arrivedAt"] - e["doneAt"]
            out.append({"call": c, "asked": (c.get("arguments") or {}).get("seconds"), "response": e,
                        "after": after, "result": result_json(text), "took": took})
    return out


def post_sent(w, poster):
    """When the response carrying `poster`'s call of drome_post was sent whole, as its model saw
    it: the post's time."""
    for e in mine(w, poster):
        if any(name_of(c.get("name")) == POST for c in calls_in(e)):
            if not e.get("doneAt"):
                raise AssertionError(f"{model_of(w, poster)} did not send whole the response carrying "
                                     f"{poster}'s call of {POST}, request {e.get('n')}")
            return e["doneAt"]
    raise AssertionError(f"{model_of(w, poster)} never answered {poster} with a call of {POST}")
