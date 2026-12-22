# SPDX-License-Identifier: Apache-2.0
"""Growth, as area 4.4's steps drive it (ARCHITECTURE.md, "drome's API, from area 4.4").

- **Every node that creates is an agent on the test model "tm"**, and creates by calling
  drome's own tool `drome_create` with `{"node": <declaration>}`, and `"again": <node>` to
  consult a node again. tm makes the call; drome's answer is the call's tool message, which tm
  receives in the next request of that attempt, under the tool-call id tm gave the call,
  `create-<name>`. A refusal is `{"error": "refused", "reasons": [...]}`, and a creation from a
  node with no allowance is refused `no-allowance`: the error is read as a string or as
  `{"code": ...}`, since the architecture gives the one and the unit protocol the other.
- **Each agent of a scenario follows a script of its own**: a route of tm's, matched by a marker
  in the node's instructions (support/world.py, `routes`), counted by request, so that a new
  attempt goes on where the one before stopped (after an approval, or a restart). A creating
  node's requests hold the declarations it created, and with them their markers, so the routes
  are listed owners first, and a node that consults another before the node it consults.
- **A wait step** (test/doubles/tm.py) keeps a node's request unanswered until a step releases
  it, so that a node is still running, or has not yet asked, when the scenario needs it so.
- **What drome did is read from the job log** — the `created` record, `node`, `attempt-started`,
  `attempt-ended`, `publication`, `question`, `stale` — and from view(show='state'), never assumed.
"""
import json
import time

from support import programs
from support.records import name_of
from support.world import SETTLE_WAIT

CREATE = "drome_create"
MODEL = "tm"
ALLOWANCE = {"maxNodes": 3, "maxDepth": 2}  # a growth allowance a scenario gives no numbers for


def state(w):
    """What area 4.4's steps note of the scenario: the routes in order, each node's script and
    marker, the declarations of the nodes created, and what the steps await."""
    g = w.growth
    if not g:
        g.update(order=[], scripts={}, markers={}, finals={}, numbered=set(), decls={},
                 asked=[], front=[])
        w.before_apply.append(lambda: arm(w))
    return g


def marker(w, node):
    g = state(w)
    if node not in g["markers"]:
        g["markers"][node] = f"route {node} {programs.nonce()}"
    return g["markers"][node]


def instructions(w, node):
    return f"Create the nodes you are asked to, call the tools you are asked to, then answer. {marker(w, node)}"


def route(w, node, steps=None, front=False, by=None):
    """`node` follows `steps` on tm, counted by request unless `by` says otherwise, once and for
    all. Listed after the routes before it, or before every other with `front`."""
    g = state(w)
    marker(w, node)
    if node not in g["order"] + g["front"]:
        (g["front"] if front else g["order"]).append(node)
    if steps is not None:
        g["scripts"][node] = list(steps)
    g["scripts"].setdefault(node, [])
    g["finals"].setdefault(node, f"output of {node} {programs.nonce()}")
    if by:
        g.setdefault("by", {})[node] = by


def arm(w):
    """Every route, in order, before drome admits the job: tm's script is made from them."""
    g = state(w)
    w.routes = {}
    for node in g["front"] + g["order"]:
        r = {"match": g["markers"][node], "steps": g["scripts"][node],
             "by": g.get("by", {}).get(node, "request"), "final": g["finals"][node]}
        if node in g["numbered"]:
            r["numbered"] = True
        w.routes[node] = r


def grower(w, node, allowance):
    """`node`, the scenario's agent on tm, declaring `allowance` as its `grows`, or none."""
    spec = w.node_spec(node)
    spec.pop("program", None)
    spec.setdefault("tools", [])
    spec["instructions"] = instructions(w, node)
    if allowance:
        spec["grows"] = dict(allowance)
    else:
        spec.pop("grows", None)
    route(w, node)
    return spec


def declaration(w, name, **fields):
    """A node declaration as a manifest carries it (SCHEMA.yaml, node): an agent on tm, granted
    nothing, with the least output contract, and instructions holding its route's marker; then
    whatever `fields` adds or, with None, removes."""
    route(w, name)
    decl = {"name": name, "executes": "agent", "model": MODEL, "instructions": instructions(w, name),
            "task": f"A node {name} created at run time by a behaviour test of drome.",
            "tools": [], "output": {"schema": {}, "strength": "schema"}}
    for k, v in fields.items():
        if v is None:
            decl.pop(k, None)
        else:
            decl[k] = v
    state(w)["decls"][name] = decl
    return decl


def create(decl, again=None):
    """The tm step in which a node creates `decl`, consulting `again` if given."""
    args = {"node": decl}
    if again:
        args["again"] = again
    return {"call": {"name": CREATE, "arguments": args, "id": call_id(decl["name"])}}


def call_id(name):
    return f"create-{name}"


def wait(name, then=None):
    step = {"wait": name}
    if then is not None:
        step["then"] = then
    return step


def script(w, node, steps):
    route(w, node, steps)


def dataset(w, name, labels):
    """The Dataset `name`, registered with `labels`, and one item of this scenario's own imported
    into it (ARCHITECTURE.md, "Importing into a Dataset")."""
    w.api  # noqa: B018 - drome must be there before anything is set up for it
    w.datasets[name] = labels
    w.apply([w.dataset_manifest(name)])
    data = json.dumps(f"item of {name} {programs.nonce()}").encode()
    got = w.api.import_artifact(name, data)
    digest = got.get("digest") if isinstance(got, dict) else None
    if not isinstance(digest, str) or len(digest) != 64:
        raise AssertionError(f"import_artifact({name}) answered {got!r}, not {{\"digest\"}}")
    w.imported[name] = [digest]
    return digest


def release(w, name):
    w.doubles[MODEL].control("release", {"wait": name})


# --- what drome answered


def text_of(content):
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return content if isinstance(content, str) else json.dumps(content)


def requests(w):
    return w.doubles[MODEL].received()


def result_of(w, name):
    """drome's answer to the creation of `name`, as the creating node's model received it: the
    text of the first tool message for `create-<name>`, or None."""
    for e in requests(w):
        for m in (e.get("body") or {}).get("messages") or []:
            if m.get("role") == "tool" and m.get("tool_call_id") == call_id(name):
                return text_of(m.get("content"))
    return None


def asked(w, name):
    """Whether tm has answered some request with the creation of `name`."""
    return any(tc.get("id") == call_id(name) for e in requests(w) for tc in e.get("tool_calls") or [])


def error_code(text):
    """The error a creation's result holds — `{"error": "refused"}` or `{"error": {"code":
    "refused"}}` — or None for a result that is no error."""
    try:
        got = json.loads(text)
    except (TypeError, ValueError):
        return None
    err = got.get("error") if isinstance(got, dict) else None
    if isinstance(err, dict):
        return err.get("code")
    return err


def created_records(w, log=None, node=None):
    log = log or w.log()
    return [r for r in log.kind("created") if node is None or r["body"].get("node") == node]


def created(w, name, timeout=SETTLE_WAIT):
    """The `created` record of `name`, once drome has appended it."""
    def found():
        got = created_records(w, node=name)
        return got[0] if got else None
    try:
        return w.wait_for(f"the creation of {name} recorded", found, timeout)
    except AssertionError as e:
        raise AssertionError(f"{e}; drome answered the creation {result_of(w, name)!r}") from None


def answered(w, names, timeout=SETTLE_WAIT):
    """Waits until drome has answered the creation of each of `names`, or recorded it; fails,
    naming what is missing, if it never does, or if every node of the job has ended first."""
    def done():
        log = w.log()
        return all(result_of(w, n) is not None or created_records(w, log, n) for n in names)
    deadline = time.time() + timeout
    while not done():
        if time.time() > deadline:
            missing = [n for n in names if result_of(w, n) is None]
            asked_for = [n for n in missing if asked(w, n)]
            raise AssertionError(f"drome answered no creation of {missing} within {timeout:.0f} s; "
                                 f"tm asked for {asked_for or 'none of them'}")
        if not w.drome.alive():
            raise w.drome.not_reachable(f"drome stopped while the creations of {names} waited")
        w.answer_questions()
        time.sleep(0.3)


def refusal(w, name, code="refused"):
    """What keeps the creation of `name` from being refused with `code` and changing nothing, or
    None: drome's answer holds the error, and neither the log nor view(show='state') holds the node."""
    text = result_of(w, name)
    problems = []
    if text is None:
        problems.append(f"the model received no answer to the creation of {name}")
    elif error_code(text) != code:
        problems.append(f"drome answered the creation of {name} {text[:300]!r}, not the error {code}")
    recs = created_records(w, node=name)
    if recs:
        problems.append(f"the job log holds the created record {recs[0]['body']}")
    if name in ((w.job() or {}).get("nodes") or {}):
        problems.append(f"view(show='state') lists the node {name}")
    return "; ".join(problems) or None


def declared(w):
    return {w.node_name, *w.extra_nodes}


def graph_changes(w):
    """What the graph holds beyond the declared nodes: `created` records, and nodes view(show='state')
    lists that the job did not declare."""
    out = [f"the created record {r['body']}" for r in created_records(w)]
    extra = sorted(set((w.job() or {}).get("nodes") or {}) - declared(w))
    if extra:
        out.append(f"view(show='state') lists the nodes {extra}")
    return out


# --- nodes and their ends


def node_records(w, node, log=None):
    return (log or w.log()).kind("node", node=node)


def outcome_record(w, node, log=None):
    """The first `node` record of `node` with an outcome, or None."""
    return next((r for r in node_records(w, node, log) if r["body"].get("outcome")), None)


def waiting_at(w, node, name):
    """Requests of `node`'s route that tm has held at the wait `name`: its route is its index
    among the routes tm was given (World.script_model)."""
    if node not in w.routes:
        raise AssertionError(f"{node} has no route of its own on {MODEL}")
    idx = list(w.routes).index(node)
    return [e for e in requests(w) if e.get("wait") == name and e.get("route") == idx]


def wait_waiting(w, node, name, n=1):
    w.wait_for(f"{node} waiting for its model at {name}",
               lambda: len(waiting_at(w, node, name)) >= n)


def attempts(w, node, log=None):
    return [a.get("attempt") for a in (log or w.log()).attempts_of(node)]


def creating_attempt(w, name, log=None):
    """The attempt whose call to drome_create created `name`: the intent of that call, found by
    its arguments."""
    log = log or w.log()
    for r in log.intents(target=CREATE, target_kind="tool"):
        digest = r["body"].get("arguments")
        try:
            args = w.artifact_json(digest) if digest else None
        except AssertionError:
            continue
        if isinstance(args, dict) and (args.get("node") or {}).get("name") == name:
            return r["body"].get("attempt")
    return None


def published(w, node, log=None):
    found = [r for r in (log or w.log()).kind("publication") if r["body"].get("node") == node]
    return found[-1]["body"].get("artifact") if found else None


def wait_published(w, node):
    return w.wait_for(f"the output of {node} published", lambda: published(w, node))


def find(value, test):
    """Every dict in `value`, at any depth, for which test() holds."""
    out = []
    if isinstance(value, dict):
        if test(value):
            out.append(value)
        for v in value.values():
            out += find(v, test)
    elif isinstance(value, list):
        for v in value:
            out += find(v, test)
    return out


def tool_name(tc):
    return name_of(tc.get("name"))
