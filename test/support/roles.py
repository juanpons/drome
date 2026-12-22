# SPDX-License-Identifier: Apache-2.0
"""Area 8.1's support: Roles, the nodes that name them, and what drome resolved them to
(BEHAVIOUR-SPECS.md, 8.1; ARCHITECTURE.md, "drome's API, from area 8.1").

- **A Role is applied as any kind**, by the owner — the tests' own user — unless a step says
  another caller declares it: a member of `default` whose `kinds` list `Role`, or the scheduling
  agent, `sa` (area 6.1's World.members_with). Its versions are counted here, from 1, and read
  back with `role(name)`.
- **`reviewer`** holds instructions with the scenario's marker, the model `tm`, the tool
  `probe-reads`, the least output contract, and `recovery.transient.retries: 1`, which BS-324's
  failed first attempt spends ("For the test session"); no other scenario's node fails, so the
  retry is never used elsewhere.
- **A node naming a Role** declares its task and only what its step names (World.node_entry): the
  rest is its Role's. The job is `j1`; its first node named is the scenario's node.
- **A request of a node** is one of tm's whose `user` is an attempt of that node in the job log
  ("drome's API, from area 3.1"). It **carries a marker** when its instructions, its first
  message past drome's cache marker, a `system` one, hold the marker's text (area 1.3's layout);
  it **carries the definition of** a tool when its `tools` define it (area 1.2).
- **What drome resolved** is read from the `admitted` record's node — `role`, `resolved`, and the
  `model` and `tools` it already recorded — from the artifact `resolved` names, and from
  view(show='state'); a created node's from its `created` record (area 4.4).
"""
import copy
import json

from doubles import tm
from support import answerers
from support import context as ctx
from support import projects as pj

JOB = "j1"
MODEL = "tm"
OWNER = pj.OWNER
MEMBER = answerers.PERSON_1          # a member of `default` permitted to declare Roles
AGENT = answerers.SCHEDULING_AGENT   # the scheduling agent, `sa`
CLASSES = {"probe-reads": "reads", "probe-acts": "acts"}
LEAST_OUTPUT = {"schema": {}, "strength": "schema"}
BARE = "modelless"                   # BS-325's Role that declares no model
TRANSIENT_RETRIES = 1


def state(w):
    """What the steps note: each Role's versions as registered, {name: [version, ...]}, the
    callers that declared them, and what the scenario's last submission must be refused for."""
    s = w.roles
    if not s:
        s.update(versions={}, by={}, expect=[], answer=None)
    return s


def require_built(w, what):
    """A step that cannot go on without area 8.1 says so, as not built, rather than erring."""
    if "8.1" not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area 8.1, Roles: {what}")


# --- the job and its nodes


def node(w, name):
    """The node `name` of j1: the scenario's node if it is the first named, else one beside it."""
    if w.job_name is None:
        w.job_name = JOB
    if w.node_name is None:
        w.node_name = name
    if name == w.node_name:
        return w.node
    return w.extra_nodes.setdefault(name, {})


def naming(w, name, role, **declared):
    """`name` names `role` and declares its task and `declared` alone."""
    spec = node(w, name)
    spec.clear()
    spec.update({"role": role, "task": f"A step {name} of a behaviour test of drome, taking its Role."})
    spec.update(copy.deepcopy(declared))
    return spec


# --- Roles


def instructions(w, marker):
    return f"Call the tools you are asked to, then answer. Role instructions {w.marker(marker)}."


def role_spec(w, marker, model=MODEL, tools=("probe-reads",), recovery=False):
    spec = {"description": "The reusable part of an agent of a behaviour test of drome.",
            "instructions": instructions(w, marker)}
    if model:
        spec["model"] = model
    if tools is not None:
        spec["tools"] = list(tools)
    spec["output"] = copy.deepcopy(LEAST_OUTPUT)
    if recovery:
        spec["recovery"] = {"transient": {"retries": TRANSIENT_RETRIES}}
    return spec


def manifest(name, version, spec):
    return {"apiVersion": "drome/v0", "kind": "Role", "metadata": {"name": name, "version": version},
            "spec": copy.deepcopy(spec)}


def next_version(w, name):
    return (state(w)["versions"].get(name) or [0])[-1] + 1


def submit(w, name, spec, user=OWNER):
    """The next version of the Role `name`, declared by `user`: drome's answer for it, whatever it
    is, kept for the Then steps. A version registered is counted."""
    s = state(w)
    version = next_version(w, name)
    m = manifest(name, version, spec)
    o = pj.apply_as(w, user, [m])[0]
    s["answer"] = {"user": user, "name": name, "version": version, "object": o}
    if o.get("outcome") == "registered":
        s["versions"].setdefault(name, []).append(o.get("version") or version)
        s["by"].setdefault(name, []).append(user)
    return o


def register(w, name, spec, user=OWNER):
    """The Role, registered: drome must register it."""
    o = submit(w, name, spec, user)
    if o.get("outcome") != "registered":
        built = "" if "8.1" in w.areas_built() else "not implemented: drome's build does not list area 8.1; "
        raise AssertionError(f"{built}drome answered Role {name} {o.get('outcome')!r}, not 'registered': "
                             f"{o.get('reasons')}")
    return o


def ensure_doubles(w, tools=(), model=None):
    """The test tools and the test model a Role names, registered as the closed areas' Backgrounds
    register them, unless they already are."""
    for tool in tools:
        if tool not in w.classes:
            if tool not in CLASSES:
                raise AssertionError(f"{tool} is no test tool of the tests: {sorted(CLASSES)}")
            w.register_tools([(tool, CLASSES[tool])])
    if model and model not in w.models:
        if model != MODEL:
            raise AssertionError(f"{model} is no test model of area 8.1's scenarios")
        w.register_model(model)


def role_record(w, name):
    """GET /v0/roles/<name>: {"name", "project", "versions": [{"version", "by", "at", "digest"}]}."""
    got = w.api.role(name)
    if not isinstance(got, dict) or not isinstance(got.get("versions"), list):
        raise AssertionError(f"client.role({name}) answered {got!r}, not {{\"name\", \"project\", "
                             "\"versions\": [...]}")
    return got


def user_of(w, who):
    """The Unix user drome names as a version's author."""
    return w.me() if who == OWNER else who


# --- what drome resolved


def bare(ref):
    """A reference without its project: "default/reviewer@1" is "reviewer@1"."""
    return str(ref or "").rsplit("/", 1)[-1]


def name_only(ref):
    return bare(ref).split("@")[0]


def admitted_node(w, name, log=None):
    admitted = (log or w.log()).kind("admitted")
    if not admitted:
        raise AssertionError(f"the log of {w.job_name} holds no admitted record")
    found = [n for n in admitted[0]["body"].get("nodes") or [] if n.get("name") == name]
    if not found:
        raise AssertionError(f"the admitted record of {w.job_name} names no node {name}: "
                             f"{[n.get('name') for n in admitted[0]['body'].get('nodes') or []]}")
    return found[0]


def resolved_declaration(w, digest, what):
    """The node as resolved, which `resolved` names: a JSON object the job's callers may read."""
    if not isinstance(digest, str) or not digest:
        raise AssertionError(f"{what} records no `resolved` digest: {digest!r}")
    data = w.api.artifact(digest)
    try:
        doc = json.loads(data)
    except ValueError:
        raise AssertionError(f"the declaration {what} resolved to, {digest}, is not JSON: {data[:200]!r}")
    if not isinstance(doc, dict):
        raise AssertionError(f"the declaration {what} resolved to, {digest}, is {doc!r}, not a node")
    return doc


def resolution_problems(w, doc, name, marker, absent=None):
    """What keeps `doc` from being `name` as resolved from `reviewer`: its own name, the Role's
    instructions with `marker` (and not `absent`'s), its model and tool, and no `role` left."""
    problems = []
    if doc.get("name") != name:
        problems.append(f"it is named {doc.get('name')!r}, not {name}")
    if "role" in doc:
        problems.append(f"it still names the Role {doc['role']!r}")
    text = doc.get("instructions") or ""
    if w.marker(marker) not in text:
        problems.append(f"its instructions do not hold marker {marker}: {text[:200]!r}")
    if absent and w.marker(absent) in text:
        problems.append(f"its instructions hold marker {absent}")
    if name_only(doc.get("model")) != MODEL:
        problems.append(f"its model is {doc.get('model')!r}, not {MODEL}")
    tools = [name_only(t) for t in doc.get("tools") or []]
    if tools != ["probe-reads"]:
        problems.append(f"its tools are {doc.get('tools')!r}, not probe-reads")
    return problems


# --- what tm received


def requests_of(w, name, log=None):
    """The step requests tm received for `name`: those whose `user` is one of its attempts."""
    attempts = {a.get("attempt") for a in (log or w.log()).attempts_of(name)} - {None}
    return [e for e in ctx.step_requests(w.doubles[MODEL].received())
            if (e.get("body") or {}).get("user") in attempts]


def instructions_of(entry):
    msgs = tm.unmarked(ctx.messages(entry))
    first = msgs[0] if msgs and isinstance(msgs[0], dict) else {}
    return tm.text_of(first.get("content")) if first.get("role") == "system" else ""


def carries_marker(w, entry, marker):
    return w.marker(marker) in instructions_of(entry)


def defines(entry, tool):
    return tool in {name_only(n) for n in ctx.definitions(entry)}


def mine(w, name):
    """The requests of `name`, at least one: a node of the scenario that never asked its model
    leaves nothing to check."""
    got = requests_of(w, name)
    if not got:
        log = w.log()
        raise AssertionError(f"{MODEL} received no request of {name}, whose attempts are "
                             f"{[a.get('attempt') for a in log.attempts_of(name)]}; it received "
                             f"{len(w.doubles[MODEL].received())} requests in all")
    return got


def attempts_asking(w, name):
    """The attempts of `name` that sent tm a request, in order."""
    seen = []
    for e in requests_of(w, name):
        user = (e.get("body") or {}).get("user")
        if user not in seen:
            seen.append(user)
    return seen


# --- refusals


def reasons_text(o):
    return json.dumps(o.get("reasons"), ensure_ascii=False)


def rejection_problems(o, node_name, tokens):
    """What keeps `o` from being a Job refused naming `node_name`, by its name or its path
    `/spec/nodes/0`, for the reason `tokens` name."""
    if not (o.get("kind") == "Job" and o.get("outcome") == "refused" and o.get("reasons")):
        return (f"drome answered the job {o.get('outcome')!r}, with the reasons {o.get('reasons')!r}; "
                "the scenario expects it refused, with a reason")
    text = reasons_text(o)
    problems = []
    if node_name not in text and "/spec/nodes/0" not in text:
        problems.append(f"they do not name the node {node_name}")
    missing = [t for t in tokens if t.lower() not in text.lower()]
    if missing:
        problems.append(f"they do not name {missing}")
    if problems:
        return f"drome refused the job with the reasons {o.get('reasons')!r}: {'; '.join(problems)}"
    return None
