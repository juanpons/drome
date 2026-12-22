# SPDX-License-Identifier: Apache-2.0
"""Growth: a node creates nodes only as its declaration allows, each admitted like a declared
one, owned, recorded and ended with its owner; consulting again unrolls (BS-161 to BS-170,
BS-272 and BS-273; ARCHITECTURE.md, "drome's API, from area 4.4").

The Background's job has one node, "p1", an agent on "tm". A node creates by calling
`drome_create` from its model (support/growth.py): each creating node follows a script of its
own on tm, and drome's answer to each creation is the tool message its model receives next.

- **"p1" creates "k1"** unless the scenario names another node: a created node is an agent on
  tm, granted nothing, with the least output contract.
- **"a node reading a node created after it"** (BS-162) names as its input "k2", a node "p1"
  would create next; "p1" does not go on to create it, since the Then says the graph is
  unchanged.
- **BS-163's creations after the restart** are scripted before the job is admitted, as every
  script is, and wait at tm until the When releases them: "p1" creates "n2" and "n3", then asks
  for "n4", the fourth; "k1", at depth 2, asks for "d3", at depth 3.
- **BS-272's "has created the node "k1""** is made when the scenario acts, so that the When can
  say what "k1" declares or does; the Given sets up no more than who creates what.
- **BS-170's rounds** follow ARCHITECTURE.md, "For the test session": "g1", a node the steps
  add, declaring `grows` and granted what "p1" is, reads the output of "p1" and consults it,
  creating "r2"; once "r2" has published, it consults "r2", creating "r3". A round takes the
  declaration of the round it consults, so the context budget "the third round declares" is the
  one "p1" declares, and every round runs the same script: two calls to "probe-reads", then an
  answer. Each round's output and each result is RESULT_TOKENS tokens, and the budget fits
  three and a half of them beside OVERHEAD, as in area 1.3 (test/steps/context.py): the third
  round's last request, two earlier-round inputs and two results, is the first that does not
  fit.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import context as ctx  # noqa: E402
from support import growth as gr  # noqa: E402
from support import runtime, types  # noqa: E402,F401
from support import programs  # noqa: E402
from support.world import REPORTER, SETTLE_WAIT, UNIT_WAIT  # noqa: E402

RESULT_TOKENS = 4000
OVERHEAD = 1000
FORCING_BUDGET = OVERHEAD + RESULT_TOKENS * 7 // 2
CONSULTER = "g1"   # the node that consults "p1" and then the round it created (BS-170)
AFTER = 3.0        # how long an owner whose own work has ended is watched for a wrong end


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def creates(w, owner, decl, names=()):
    """`owner` creates `decl`; the scenario's job is admitted, and drome's answer awaited.
    `names` are what a refusal's reasons must name, so that a refusal for anything else is not
    taken for this one."""
    g = gr.state(w)
    gr.script(w, owner, [gr.create(decl)])
    g["asked"] = [decl["name"]]
    g["names"] = list(names)
    w.ensure_applied()
    gr.answered(w, g["asked"])


def soft_wait(w, ready, timeout=SETTLE_WAIT):
    """Waits until ready() or `timeout`, whichever is first, failing on nothing: what did not
    happen is the Then steps' to find."""
    deadline = time.time() + timeout
    while time.time() < deadline and w.drome.alive():
        try:
            if ready():
                return
        except AssertionError:
            pass
        time.sleep(0.5)


# --- BS-161: no growth that is not declared


@given('"{node:Name}" declares no growth allowance')
def no_allowance(context, node):
    gr.grower(context.world, node, None)


@when('"{node:Name}" calls drome\'s growth tools')
def calls_growth_tools(context, node):
    """drome_create, drome's one growth tool, with a node it could admit."""
    w = context.world
    creates(w, node, gr.declaration(w, "k1"))


@then("every call is refused")
def every_call_refused(context):
    """Refused `no-allowance`, as a tool error (ARCHITECTURE.md, "Creating a node")."""
    w = context.world
    problems = [p for p in (gr.refusal(w, n, "no-allowance") for n in gr.state(w)["asked"]) if p]
    assert not problems, "; ".join(problems)


@then('the graph of "{job:Name}" is unchanged')
def graph_unchanged(context, job):
    w = context.world
    of_job(w, job)
    changes = gr.graph_changes(w)
    assert not changes, f"the graph of {job} changed: {'; '.join(changes)}"


# --- BS-162: a created node passes admission and reads only what exists


@given('"{node:Name}" declares a growth allowance of {n:d} nodes and depth {d:d}')
def allowance_of(context, node, n, d):
    gr.grower(context.world, node, {"maxNodes": n, "maxDepth": d})


@when('"{node:Name}" creates a node with a mistyped edge')
def creates_mistyped(context, node):
    """"k1" reads the output of "p1" as a string, where the contract of "p1" allows every JSON
    type (FS-132; ARCHITECTURE.md, "Admission of edges")."""
    w = context.world
    decl = gr.declaration(w, "k1", inputs=[{"from": node, "type": {"type": "string"}}])
    creates(w, node, decl, ["k1", node])


@when('"{node:Name}" creates a node naming an absent tool')
def creates_absent_tool(context, node):
    w = context.world
    absent = f"probe-absent-{programs.nonce()}"
    creates(w, node, gr.declaration(w, "k1", tools=[absent]), [absent])


@when('"{node:Name}" creates a node reading a node created after it')
def creates_reading_later(context, node):
    w = context.world
    creates(w, node, gr.declaration(w, "k1", inputs=[{"from": "k2"}]), ["k2"])


@then("the creation is refused")
def creation_refused(context):
    """Refused, as a tool error whose reasons name what is wrong (ARCHITECTURE.md, "Creating a
    node"), and nothing recorded."""
    w = context.world
    g = gr.state(w)
    if not g["asked"]:
        raise AssertionError("no creation was asked for before this step")
    name = g["asked"][-1]
    problem = gr.refusal(w, name)
    assert not problem, problem
    text = gr.result_of(w, name)
    missing = [n for n in g.get("names") or [] if n not in text]
    assert not missing, (f"drome refused the creation of {name} with {text[:300]!r}, which does "
                         f"not name {missing}")


# --- BS-163: caps, and depth across a restart


@given('"{node:Name}" has created a node at depth {d:d}')
def created_at_depth(context, node, d):
    """"k1", created by "p1" at depth 2, its model then waiting at "restart"; "p1" waits there
    too. Both then wait at "when" for the creations the When asks for."""
    w = context.world
    if node != w.node_name:
        raise AssertionError(f"{node} is not the job's declared node")
    if d != 2:
        raise AssertionError(f"a node {node} creates is at depth 2, its own plus one; not {d}")
    later = {n: gr.declaration(w, n) for n in ("n2", "n3", "n4")}
    k1 = gr.declaration(w, "k1")
    gr.script(w, "k1", [gr.wait("restart"), gr.wait("when", gr.create(gr.declaration(w, "d3")))])
    gr.script(w, node, [gr.create(k1), gr.wait("restart"),
                        gr.wait("when", gr.create(later["n2"])),
                        gr.create(later["n3"]), gr.create(later["n4"])])
    w.ensure_applied()
    gr.created(w, "k1")
    gr.wait_waiting(w, node, "restart")
    gr.wait_waiting(w, "k1", "restart")


@given("drome has been restarted")
def has_been_restarted(context):
    """Stopped as an operator stops it, then the same command over the same state, once it
    answers (ARCHITECTURE.md, "Starting and restarting drome")."""
    w = context.world
    w.api  # noqa: B018 - drome must be running for a restart to mean anything
    w.flush_givens()
    w.drome.stop()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w._api = None
    w.drome.start()
    w.first_answer_of(lambda api: api.raw.view(job=w.job_id, show="log")["records"])
    w._api = None


@when('"{node:Name}" asks to create a fourth node, and a node at depth {d:d}')
def asks_fourth_and_deeper(context, node, d):
    w = context.world
    if d != 3:
        raise AssertionError(f"the node at depth {d} is not the one BS-163 has k1 ask for, at 3")
    g = gr.state(w)
    g["asked"] = ["n4", "d3"]
    gr.release(w, "when")
    gr.answered(w, ["n2", "n3", "n4", "d3"])


@then("both creations are refused")
def both_refused(context):
    """"n4", the fourth below "p1" after "k1", "n2" and "n3" were created; "d3", at depth 3."""
    w = context.world
    log = w.log()
    problems = [f"{n} was not created before {w.growth['asked'][0]}, so it is not the fourth"
                for n in ("k1", "n2", "n3") if not gr.created_records(w, log, n)]
    problems += [p for p in (gr.refusal(w, n) for n in w.growth["asked"]) if p]
    assert not problems, "; ".join(problems)


@then('the node created before the restart is still recorded at depth {d:d}')
def still_at_depth(context, d):
    w = context.world
    recs = gr.created_records(w, node="k1")
    assert len(recs) == 1, f"the job log holds {len(recs)} created records of k1, not 1"
    got = recs[0]["body"].get("depth")
    info = ((w.job() or {}).get("nodes") or {}).get("k1") or {}
    assert (got, info.get("depth")) == (d, d), (
        f"k1 is recorded at depth {got!r} in its created record and {info.get('depth')!r} in "
        f"view(show='state'), not {d}")


# --- BS-164: a created node has no more authority than its owner


@given('"{node:Name}" is granted "{tool:Name}" and the model "{model:Name}", and declares a '
       'growth allowance')
def granted_and_growing(context, node, tool, model):
    w = context.world
    if model not in w.models:
        raise AssertionError(f"{model} is not a test model of this scenario")
    spec = gr.grower(w, node, gr.ALLOWANCE)
    spec.update({"tools": [tool], "model": model})


@when('"{node:Name}" creates a node granted "{tool:Name}"')
def creates_granted(context, node, tool):
    w = context.world
    if tool not in w.classes:
        raise AssertionError(f"{tool} is not registered")
    creates(w, node, gr.declaration(w, "k1", tools=[tool]), [tool])


@when('"{node:Name}" creates a node declaring the model "{model:Name}", which "{owner:Name}" does '
      'not have')
def creates_other_model(context, node, model, owner):
    """"mr", registered as a test model of its own, so that only authority refuses it."""
    w = context.world
    if owner != node:
        raise AssertionError(f"the step has {node} create and names {owner} as the owner")
    if model == w.model():
        raise AssertionError(f"{node} runs on {model}")
    if model not in w.models:
        w.register_model(model)
    creates(w, node, gr.declaration(w, "k1", model=model), [model])


@when('"{node:Name}" creates a node declaring the graph role "{role:Name}", which "{owner:Name}" '
      'does not have')
def creates_other_role(context, node, role, owner):
    """A declassify node declares what its output is lowered to (SCHEMA.yaml, node)."""
    w = context.world
    if owner != node:
        raise AssertionError(f"the step has {node} create and names {owner} as the owner")
    if role != "declassify":
        raise AssertionError(f"BS-164 withholds the graph role declassify, not {role}")
    decl = gr.declaration(w, "k1", graphRole=role, declassifyTo={"integrity": "trusted"})
    creates(w, node, decl, [role])


# --- BS-272: a created node grows under its owner's allowance


@given('"{owner:Name}" has created the node "{child:Name}"')
def has_created_node(context, owner, child):
    w = context.world
    w.node_spec(owner)
    g = gr.state(w)
    g["child"], g["owner"] = child, owner
    gr.declaration(w, child)


def child_of(w, child):
    g = gr.state(w)
    if g.get("child") != child:
        raise AssertionError(f"the scenario had no node create {child}")
    return g["owner"], g["decls"][child]


@when('"{child:Name}" declares a growth allowance of its own')
def child_declares_allowance(context, child):
    w = context.world
    owner, decl = child_of(w, child)
    decl["grows"] = {"maxNodes": 1, "maxDepth": 2}
    creates(w, owner, decl)


@then('the creation of "{child:Name}" is refused')
def creation_of_refused(context, child):
    problem = gr.refusal(context.world, child)
    assert not problem, problem


@when('"{child:Name}" creates a node, then {n:d} more below it')
def child_creates(context, child, n):
    """"g1", then "g2" and "g3", each created by the child, so that the child and they are four
    nodes below its owner (ARCHITECTURE.md, "For the test session")."""
    w = context.world
    owner, decl = child_of(w, child)
    below = [gr.declaration(w, f"g{i}") for i in range(1, n + 2)]
    gr.script(w, child, [gr.create(d) for d in below])
    g = gr.state(w)
    gr.script(w, owner, [gr.create(decl)])
    g["below"] = [child] + [d["name"] for d in below]
    g["asked"] = list(g["below"])
    w.ensure_applied()
    gr.created(w, child)
    gr.answered(w, g["below"][1:])


@then('the fourth node below "{owner:Name}" is refused')
def fourth_below_refused(context, owner):
    """The first three are created, each charged to the allowance of `owner`; the fourth is
    refused."""
    w = context.world
    below = gr.state(w).get("below") or []
    if len(below) < 4:
        raise AssertionError(f"the scenario created {below} below {owner}: fewer than four")
    log = w.log()
    problems = []
    for name in below[:3]:
        recs = gr.created_records(w, log, name)
        if not recs:
            problems.append(f"{name} was not created: {gr.result_of(w, name)!r}")
        elif recs[0]["body"].get("allowance") != owner:
            problems.append(f"{name} is charged to {recs[0]['body'].get('allowance')!r}, not {owner}")
    problem = gr.refusal(w, below[3])
    if problem:
        problems.append(problem)
    assert not problems, "; ".join(problems)


# --- BS-165, BS-166: what a created node inherits, and untrusted content


@given('"{node:Name}" declares a growth allowance and has read content private to "{p:Name}"')
def growing_read_private(context, node, p):
    """"p1" declares an item of a Dataset private to `p` as its input, which its first request
    carries, before it creates (ARCHITECTURE.md, "What carries labels")."""
    w = context.world
    gr.grower(w, node, gr.ALLOWANCE)
    gr.dataset(w, "ds-private", {"confidentiality": {"level": "private", "principal": p},
                                 "use": [], "integrity": "trusted"})
    w.dataset_inputs.setdefault(node, []).append("ds-private")


@when('"{node:Name}" creates a node that reads only public inputs, and it publishes')
def creates_public_reader(context, node):
    """"k1" reads an item of a Dataset public and trusted; its output is "that output"."""
    w = context.world
    gr.dataset(w, "ds-public", {"confidentiality": {"level": "public"}, "use": [],
                                "integrity": "trusted"})
    decl = gr.declaration(w, "k1", inputs=[{"dataset": "ds-public"}])
    gr.script(w, node, [gr.create(decl)])
    w.ensure_applied()
    gr.created(w, "k1")
    w.that_artifact = gr.wait_published(w, "k1")


@given('"{node:Name}" declares a growth allowance and has read an input labelled untrusted')
def growing_read_untrusted(context, node):
    """An item of a Dataset public but untrusted, so that its integrity is all that matters; the
    job's policy names the tests' user as its approver, who answers only when a step does."""
    w = context.world
    gr.grower(w, node, gr.ALLOWANCE)
    gr.dataset(w, "ds-untrusted", {"confidentiality": {"level": "public"}, "use": [],
                                   "integrity": "untrusted"})
    w.dataset_inputs.setdefault(node, []).append("ds-untrusted")
    w.approvals_by_me()


def creation_questions(w, node, log=None):
    """The questions `node` raised with something named: nothing but its creation asks in BS-166,
    since it reads and calls nothing else."""
    return [r for r in (log or w.log()).kind("question", node=node) if r["body"].get("names")]


@when('"{node:Name}" asks to create a node within its allowance')
def asks_to_create(context, node):
    w = context.world
    g = gr.state(w)
    gr.script(w, node, [gr.create(gr.declaration(w, "k1"))])
    g["asked"], g["asker"] = ["k1"], node
    w.ensure_applied()
    w.wait_for(f"the creation of k1 by {node} asked about, answered or recorded",
               lambda: creation_questions(w, node) or gr.created_records(w, node="k1")
               or gr.result_of(w, "k1") is not None)


@then("an approval question is raised")
def approval_raised(context):
    w = context.world
    node = gr.state(w).get("asker")
    found = creation_questions(w, node)
    assert found, (f"{node} raised no question naming its creation; drome answered it "
                   f"{gr.result_of(w, 'k1')!r}")
    q = found[0]["body"].get("question")
    open_ = [x for x in w.questions(node) if x.get("question") == q]
    assert open_, f"view(show='state') does not list the question {q} of {node} as open"
    gr.state(w)["question"] = q


@then("no node is created until it is allowed")
def none_until_allowed(context):
    """Nothing created while the question is open; then the tests' user allows it, and "k1" is
    created only after the answer."""
    w = context.world
    q = gr.state(w).get("question")
    if not q:
        raise AssertionError("no approval question was found before this step")
    changes = gr.graph_changes(w)
    assert not changes, f"before any answer, the graph changed: {'; '.join(changes)}"
    w.answer_question(q, "allow")
    rec = gr.created(w, "k1")
    answers = w.log().kind("answer", question=q)
    assert answers and rec["seq"] > answers[0]["seq"], (
        f"the created record of k1, at {rec['seq']}, does not follow the answer to {q}, at "
        f"{[a['seq'] for a in answers]}")


# --- BS-167: creation is recorded


@given('"{node:Name}" declares a growth allowance')
def growing(context, node):
    gr.grower(context.world, node, gr.ALLOWANCE)


@when('"{node:Name}" creates a node')
def creates_a_node(context, node):
    w = context.world
    gr.script(w, node, [gr.create(gr.declaration(w, "k1"))])
    gr.state(w)["that"] = "k1"
    w.ensure_applied()
    gr.created(w, "k1")
    gr.wait_published(w, "k1")


@then('the lineage of that node names "{owner:Name}", the attempt that created it, and its depth')
def lineage_names(context, owner):
    """Its created record, view(show='state') and lineage() of its output each name `owner`, the
    attempt whose drome_create call created it, and depth 2, its declared owner's plus one."""
    w = context.world
    name = gr.state(w).get("that")
    log = w.log()
    rec = gr.created(w, name)["body"]
    attempt = gr.creating_attempt(w, name, log)
    if not attempt:
        raise AssertionError(f"the job log holds no drome_create call creating {name}")
    want = {"owner": owner, "attempt": attempt, "depth": 2}
    problems = []
    got = {k: rec.get(k) for k in want}
    if got != want:
        problems.append(f"its created record holds {got}")
    info = ((w.job() or {}).get("nodes") or {}).get(name) or {}
    got = {k: info.get(k) for k in want}
    if got != want:
        problems.append(f"view(show='state') gives it {got}")
    out = gr.published(w, name, log)
    lineage = w.api.lineage(out)
    if not gr.find(lineage, lambda d: all(d.get(k) == v for k, v in want.items())):
        problems.append(f"lineage({out}) names them nowhere: {str(lineage)[:400]}")
    assert not problems, f"the lineage of {name} is not {want}: {'; '.join(problems)}"


# --- BS-168, BS-273: owned nodes follow their owner


@given('"{node:Name}" declares a growth allowance and has created two nodes, one of them running')
def created_two_one_running(context, node):
    """"c1" reads the output of "p1", so it is created and waits; "c2" runs, its model waiting.
    "p1" waits too, so that it is running when it is cancelled."""
    w = context.world
    g = gr.state(w)
    gr.grower(w, node, gr.ALLOWANCE)
    c1 = gr.declaration(w, "c1", inputs=[{"from": node}])
    c2 = gr.declaration(w, "c2")
    gr.script(w, "c2", [gr.wait("c2")])
    gr.script(w, node, [gr.create(c1), gr.create(c2), gr.wait(node)])
    g["children"], g["running"] = ["c1", "c2"], "c2"
    w.ensure_applied()
    gr.created(w, "c1")
    gr.created(w, "c2")
    gr.wait_waiting(w, "c2", "c2")
    gr.wait_waiting(w, node, node)


@when('"{node:Name}" is cancelled')
def node_cancelled(context, node):
    """cancel_node(job, node) (ARCHITECTURE.md, "Owners and their nodes"), then what follows
    is awaited: every node it created has ended."""
    w = context.world
    w.node_spec(node)
    w.api.cancel_node(w.job_id, node)
    soft_wait(w, lambda: all(gr.outcome_record(w, n) for n in gr.state(w)["children"]))


@then('both created nodes are recorded "{state:Name}"')
def both_created_recorded(context, state):
    """"stale" is a `stale` record of its own (area 2.3), awaited; any other state is the last
    `node` record's state and outcome, and view(show='state')'s."""
    w = context.world
    children = gr.state(w).get("children") or []
    if len(children) != 2:
        raise AssertionError(f"the scenario created {children}, not two nodes")
    if state == "stale":
        try:
            w.wait_for(f"{' and '.join(children)} recorded stale",
                       lambda: all(w.log().kind("stale", node=n) for n in children))
        except AssertionError:
            log = w.log()
            missing = [n for n in children if not log.kind("stale", node=n)]
            raise AssertionError(f"{missing} have no stale record") from None
        return
    log, nodes = w.log(), (w.job() or {}).get("nodes") or {}
    problems = []
    for n in children:
        recs = gr.node_records(w, n, log)
        last = recs[-1]["body"] if recs else {}
        info = nodes.get(n) or {}
        if (last.get("state"), last.get("outcome"), info.get("state"), info.get("outcome")) != \
                (state,) * 4:
            problems.append(f"{n}'s last node record gives {last.get('state')!r} and "
                            f"{last.get('outcome')!r}, view(show='state') {info.get('state')!r} and "
                            f"{info.get('outcome')!r}")
    assert not problems, f"{'; '.join(problems)}; the scenario expects {state!r}"


@then("the running one's execution unit is stopped")
def running_unit_stopped(context):
    """Every unit of its attempts reported stopped or removed, and containerd running no task
    for any of them."""
    w = context.world
    node = gr.state(w).get("running")
    attempts = set(gr.attempts(w, node))
    if not attempts:
        raise AssertionError(f"{node} never started an attempt")
    last = {}

    def stopped():
        units = [u for u in w.units() if u.get("attempt") in attempts]
        tasks = runtime.running_tasks()
        last["states"] = {w.unit_id(u): u.get("state") for u in units}
        last["live"] = [w.unit_id(u) for u in units if tasks.get(w.unit_id(u)) == "RUNNING"]
        return units and all(s in ("stopped", "removed") for s in last["states"].values()) \
            and not last["live"]
    try:
        w.wait_for(f"the unit of {node} stopped", stopped, UNIT_WAIT)
    except AssertionError:
        raise AssertionError(f"the units of {node} are reported {last.get('states')}, and "
                             f"containerd runs {last.get('live')}") from None


@given('"{node:Name}" declares a growth allowance and has created two nodes, each of which has '
       'published')
def created_two_published(context, node):
    """"p1" reads the output of "s1", a program that hands over bytes of its own at each attempt,
    so that re-deriving it supersedes what "p1" read; "c1" and "c2" answer at once."""
    w = context.world
    g = gr.state(w)
    gr.grower(w, node, gr.ALLOWANCE)
    w.extra_nodes["s1"] = {}
    w.program("s1", programs.emit_unique("s1"))
    w.inputs[node] = ["s1"]
    decls = [gr.declaration(w, n) for n in ("c1", "c2")]
    gr.script(w, node, [gr.create(d) for d in decls])
    g["children"] = ["c1", "c2"]
    w.ensure_applied()
    for n in g["children"]:
        gr.created(w, n)
        gr.wait_published(w, n)


@given('"{node:Name}" has published an output')
def owner_published(context, node):
    w = context.world
    w.node_spec(node)
    gr.wait_published(w, node)


@when('an input "{node:Name}" read is superseded')
def input_superseded(context, node):
    """Its producer re-derived through the API, `rederive(job, node)` (area 2.3), and its new
    output published."""
    w = context.world
    producers = w.inputs.get(node) or []
    if not producers:
        raise AssertionError(f"{node} reads no output of the job")
    producer = producers[0]
    before = gr.published(w, producer)
    w.api.rederive(w.job_id, producer)
    w.wait_for(f"{producer} published anew",
               lambda: (lambda d: d and d != before)(gr.published(w, producer)))


# --- BS-169: an owner finishes after its children


@given('"{node:Name}" declares a growth allowance and has created a node that is still running')
def created_one_running(context, node):
    """"c1" runs, its model waiting; "p1" waits too, until the When lets its work end."""
    w = context.world
    g = gr.state(w)
    gr.grower(w, node, gr.ALLOWANCE)
    gr.script(w, "c1", [gr.wait("c1")])
    gr.script(w, node, [gr.create(gr.declaration(w, "c1")), gr.wait(node)])
    g["children"] = ["c1"]
    w.ensure_applied()
    gr.created(w, "c1")
    gr.wait_waiting(w, "c1", "c1")
    gr.wait_waiting(w, node, node)


@when('the work of "{node:Name}" itself ends')
def owner_work_ends(context, node):
    """"p1" answers, and its attempt ends; AFTER seconds later "c1" is let answer too, and both
    are awaited."""
    w = context.world
    gr.release(w, node)

    def ended():
        log = w.log()
        return [r for a in gr.attempts(w, node, log) for r in log.kind("attempt-ended", attempt=a)]
    w.wait_for(f"the attempt of {node} ended", ended)
    time.sleep(AFTER)
    gr.release(w, "c1")
    soft_wait(w, lambda: gr.outcome_record(w, node) and gr.outcome_record(w, "c1"))


@then('the outcome of "{node:Name}" is recorded only after the created node ends')
def owner_after_child(context, node):
    w = context.world
    log = w.log()
    child = gr.state(w)["children"][0]
    ends = [r for a in gr.attempts(w, node, log) for r in log.kind("attempt-ended", attempt=a)]
    mine, theirs = gr.outcome_record(w, node, log), gr.outcome_record(w, child, log)
    assert theirs, f"{child} has recorded no outcome"
    assert ends and ends[0]["seq"] < theirs["seq"], (
        f"the work of {node} did not end before {child} did: its attempt ended at "
        f"{[r['seq'] for r in ends]}, {child}'s outcome at {theirs['seq']}")
    assert mine, f"{node} has recorded no outcome"
    assert mine["seq"] > theirs["seq"], (
        f"the outcome of {node} is recorded at {mine['seq']}, before {child} ended at "
        f"{theirs['seq']}")


# --- BS-170: consulting again unrolls, and earlier rounds are pruned first


def rounds(w):
    return gr.state(w).setdefault("rounds", [w.node_name, "r2", "r3"])


@given('"{node:Name}" is consulted three times, each round a new node reading the round before')
def consulted_three_times(context, node):
    """"p1" and every round after it call "probe-reads" twice and answer: each round's output
    and each result RESULT_TOKENS tokens, the outputs numbered so that each is its own. "g1"
    reads "p1" and consults; its script is made when the job is admitted, from the declaration
    "p1" then has."""
    w = context.world
    if node != w.node_name:
        raise AssertionError(f"{node} is not the job's declared node")
    g = gr.state(w)
    spec = gr.grower(w, node, None)
    spec["tools"] = [REPORTER]
    w.ensure_reporter()
    size = RESULT_TOKENS * 3
    step = {"call": {"name": REPORTER, "arguments": {"q": 1}}}
    gr.route(w, node, [step, step], by="assistant")
    g["finals"][node] = ctx.filler(f"round output {programs.nonce()} ", size - 4)
    g["numbered"].add(node)
    w.doubles[REPORTER].control("script", {"results": [], "then": ctx.filler("result ", size)})
    w.extra_nodes[CONSULTER] = {"tools": [REPORTER], "instructions": gr.instructions(w, CONSULTER),
                                "grows": dict(gr.ALLOWANCE)}
    w.inputs[CONSULTER] = [node]
    gr.route(w, CONSULTER, front=True)
    rounds(w)


@given("the third round declares a context budget that forces pruning")
def third_round_budget(context):
    """FORCING_BUDGET, declared by "p1", whose declaration every round takes."""
    w = context.world
    w.node_spec(rounds(w)[0])["context"] = {"budget": FORCING_BUDGET}


@when("the third round runs to completion")
def third_round_runs(context):
    w = context.world
    first, second, third = rounds(w)
    decl = w.node_entry(first, w.node_spec(first))
    gr.script(w, CONSULTER, [gr.create(dict(decl, name=second), again=first),
                             gr.wait(second, gr.create(dict(decl, name=third), again=second))])
    w.ensure_applied()
    gr.created(w, second)
    gr.wait_published(w, second)
    gr.release(w, second)
    gr.created(w, third)
    w.wait_for(f"{third} ended", lambda: gr.outcome_record(w, third))


def declaration_of(w, digest, what):
    if not digest:
        raise AssertionError(f"{what} names no declaration")
    return w.artifact_json(digest)


def marked(inp, prev, k):
    """Whether `inp`, an input or what holds it, reads `prev` marked as from round `k`."""
    def mark(d):
        return d.get("earlierRound") is True and d.get("round") == k
    return inp.get("from") == prev and (mark(inp) or bool(gr.find(inp, mark)))


@then("each round after the first reads the previous one's output marked as from an earlier round")
def rounds_marked(context):
    """Each round's created record names the round it consults and its own round; its
    declaration, or the record, marks that round's output as from an earlier round; and its
    attempt read that output."""
    w = context.world
    log = w.log()
    order = rounds(w)
    problems = []
    for k, (prev, cur) in enumerate(zip(order, order[1:]), 1):
        recs = gr.created_records(w, log, cur)
        if not recs:
            problems.append(f"{cur} was not created")
            continue
        body = recs[0]["body"]
        if (body.get("again"), body.get("round")) != (prev, k + 1):
            problems.append(f"the created record of {cur} gives again {body.get('again')!r} and "
                            f"round {body.get('round')!r}, not {prev!r} and {k + 1}")
        decl = declaration_of(w, body.get("declaration"), f"the created record of {cur}")
        if not gr.find([body, decl], lambda d: marked(d, prev, k)):
            problems.append(f"{cur} reads no output of {prev} marked as from round {k}")
        out = gr.published(w, prev, log)
        mine = set(gr.attempts(w, cur, log))
        if not out or not [r for r in log.kind("read", artifact=out)
                            if r["body"].get("attempt") in mine]:
            problems.append(f"no attempt of {cur} read the output of {prev}, {out}")
    assert not problems, "; ".join(problems)


@then('no edge in "{job:Name}" points back to an earlier round')
def no_edge_back(context, job):
    """No round reads a round after it: the declared node's inputs from the job's admitted
    declaration, each created round's from its own."""
    w = context.world
    of_job(w, job)
    log = w.log()
    order = rounds(w)
    admitted = log.kind("admitted")
    if not admitted:
        raise AssertionError(f"the log of {job} holds no admitted record")
    manifest = declaration_of(w, admitted[0]["body"].get("declaration"), "the admitted record")
    decls = {n.get("name"): n for n in ((manifest.get("spec") or {}).get("nodes") or [])}
    for name in order[1:]:
        recs = gr.created_records(w, log, name)
        if not recs:
            raise AssertionError(f"{name} was not created")
        decls[name] = declaration_of(w, recs[0]["body"].get("declaration"),
                                     f"the created record of {name}")
    back = [(n, i.get("from")) for n in order for i in (decls.get(n) or {}).get("inputs") or []
            if i.get("from") in order and order.index(i.get("from")) >= order.index(n)]
    assert not back, f"these rounds read a round not before them: {back}"


@then("no request of the third round lacks a tool result while it carries an earlier-round input")
def pruned_earlier_first(context):
    """The third round's requests are those whose `user` is one of its attempts. An earlier-round
    input is carried when the request names its output's digest. The budget must have forced
    pruning: some request with a tool result carries fewer earlier rounds than the round reads."""
    w = context.world
    log = w.log()
    order = rounds(w)
    third = order[-1]
    mine = set(gr.attempts(w, third, log))
    earlier = {n: gr.published(w, n, log) for n in order[:-1]}
    if not all(earlier.values()):
        raise AssertionError(f"not every earlier round published: {earlier}")
    entries = [e for e in gr.requests(w)
               if (e.get("body") or {}).get("user") in mine and not e.get("summary")]
    assert entries, f"tm received no request of {third} ({sorted(mine)})"
    problems, pruned = [], False
    for e in entries:
        raw = ctx.raw(e)
        carried = [n for n, d in earlier.items() if d.encode() in raw]
        made = ctx.calls_of(e)
        answered = {i for i, _ in ctx.results_of(e)}
        missing = [i for i in made if i not in answered]
        if carried and missing:
            problems.append(f"request {e['n']} carries {carried} and lacks the results of {missing}")
        if answered and len(carried) < len(earlier):
            pruned = True
    assert not problems, "; ".join(problems)
    assert pruned, (f"the budget forced no pruning of an earlier-round input: each of the "
                    f"{len(entries)} requests of {third} with a tool result carried {list(earlier)}")
