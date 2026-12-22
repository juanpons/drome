# SPDX-License-Identifier: Apache-2.0
"""Edges and readiness: what admission refuses in a job's edges, when a consumer starts, and nodes
that do not wait for one another (BS-82 to BS-87; ARCHITECTURE.md, "drome's API, from area 2.2").

The job is area 2.1's, of a producer "p1" and a consumer "n1" (test/steps/artifacts.py). Area
2.2's Background registers no tool and no model, so a node the scenario says nothing more of is
a program node that hands over an output and ends (World.complete_nodes), and REPORTER, through
which a program waits for the test, is registered by the tests when a program needs it.

A job refused for an edge must be refused for that edge: its reasons name the nodes and the
input the refusal is about (World.refusal_names, checked by '"…" is rejected').

A node that must still be running when something happens elsewhere waits for the test at its
first step, a call to REPORTER that REPORTER holds (support/producers.py, "gate"): its attempt has
started and is running, and hands over nothing until the test lets it go.
"""
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then  # noqa: E402

from support import contracts as ct  # noqa: E402
from support import types  # noqa: E402,F401
from support.client import Api  # noqa: E402
from support.producers import produce  # noqa: E402
from support.world import REPORTER, RUNNING  # noqa: E402

ACTS = "probe-acts"   # the acts tool an effect node calls
MODEL = "tm"          # the test model an agent node runs on, when the scenario registered none


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def gate(w, node, match):
    """`node` waits at its first step, a call to REPORTER held while its arguments match
    `match`, until REPORTER is released."""
    w.producers.setdefault(node, {})["gate"] = True
    produce(w, node)
    w.ensure_reporter().control("hold", {"match": match})


def seq_of(record):
    return record.get("seq", 0)


def publications(w, node, log=None):
    return ct.publications_of(log or w.log(), node=node)


# --- what admission refuses (FS-131 to FS-133)


@given('"{node:Name}" declares an input naming the node "{absent:Name}"')
def input_naming_absent(context, node, absent):
    w = context.world
    w.node_spec(node)
    if absent in [w.node_name, *w.extra_nodes]:
        raise AssertionError(f"the job has a node {absent}, so the input names something")
    w.inputs.setdefault(node, []).append(absent)
    w.refusal_names = [absent, node]


@given('"{node:Name}" declares an input of type "{kind:Name}" naming the output of "{src:Name}"')
def input_of_type(context, node, kind, src):
    """The input's `type` is the JSON Schema {"type": <kind>} (SCHEMA.yaml, input)."""
    w = context.world
    w.node_spec(node), w.node_spec(src)
    declared = w.inputs.setdefault(node, [])
    if src not in declared:
        declared.append(src)
    w.input_types[(node, src)] = {"type": kind}
    w.refusal_names = [node, src]


def cycle(w, nodes):
    """Each node reads the one before it, and the first reads the last."""
    for i, node in enumerate(nodes):
        w.node_spec(node)
        w.inputs[node] = [nodes[i - 1]]
    w.refusal_names = list(nodes)


@given('the nodes of "{job:Name}" declare "{x:Name}" and "{y:Name}" each reading the other\'s output')
def two_node_cycle(context, job, x, y):
    w = context.world
    of_job(w, job)
    cycle(w, [x, y])


@given('the nodes of "{job:Name}" declare a chain of three nodes closing on itself')
def three_node_cycle(context, job):
    """The Background's producer and consumer, and a third node "q1": "n1" reads "p1", "q1"
    reads "n1", and "p1" reads "q1"."""
    w = context.world
    of_job(w, job)
    producer = next(iter(w.extra_nodes), None)
    if producer is None:
        raise AssertionError(f"{job} has no node beside {w.node_name}")
    w.extra_nodes.setdefault("q1", {})
    cycle(w, [producer, w.node_name, "q1"])


@given('"{job:Name}" also has the node "{node:Name}", which declares the output of "{src:Name}" as '
       'an input')
def also_has_reader(context, job, node, src):
    """A node of the job's own kind — an agent on the first model the scenario registered, or a
    program if it registered none — reading `src`. A refusal for it names both (BS-116)."""
    w = context.world
    of_job(w, job)
    w.node_spec(src)
    w.extra_nodes.setdefault(node, {})
    w.inputs[node] = [src]
    w.refusal_names = [src, node]


# --- a consumer waits for its input (FS-134)


@then('no attempt of "{node:Name}" starts while the output of "{src:Name}" is unpublished')
def no_attempt_while_unpublished(context, node, src):
    """Once the producer has handed its output over and its check is held, so that its output is
    stored and not published: the consumer has no attempt, in the log or in view(show='state')."""
    w = context.world
    if getattr(w, "check_held", None) != src:
        raise AssertionError(f"the contract check of the output of {src} was not held open")
    w.wait_for(f"{src} handed over its output", lambda: ct.emitted(w, src))
    log = w.log()
    if publications(w, src, log):
        raise AssertionError(f"the output of {src} was published while its check was held, so "
                             "the scenario cannot show what its consumer does before then")
    started = log.attempts_of(node)
    assert not started, (f"{node} started {[s.get('attempt') for s in started]} while the output "
                         f"of {src} was unpublished")
    info = w.node_info(node)
    assert not info.get("attempts") and info.get("state") == "admitted", (
        f"view(show='state') gives {node} the state {info.get('state')!r} and the attempts "
        f"{info.get('attempts')!r} while the output of {src} is unpublished; the scenario expects "
        "it admitted, with no attempt")
    w.waited = (node, src)


@then('an attempt of "{node:Name}" starts after it is published')
def attempt_after_published(context, node):
    """The check is released; the consumer's first attempt-started record comes after the
    producer's publication record."""
    w = context.world
    if getattr(w, "waited", (None,))[0] != node:
        raise AssertionError(f"the scenario did not first show that {node} waits")
    src = w.waited[1]
    w.api.seam("hold_check", w.job_id, src, release=True)
    published = w.wait_for(f"the output of {src} published", lambda: publications(w, src))[0]
    w.wait_attempt(node)
    started = [r for r in w.log().kind("attempt-started") if r["body"].get("node") == node]
    assert seq_of(started[0]) > seq_of(published), (
        f"the first attempt of {node} is record {seq_of(started[0])}, and the publication of the "
        f"output of {src} record {seq_of(published)}")


# --- independent nodes run at the same time (FS-135)


def reads_nothing_of(w, node, other):
    if other in (w.inputs.get(node) or []):
        raise AssertionError(f"{node} declares the output of {other} as an input")


@given('"{x:Name}" and "{y:Name}" are program nodes that read nothing of each other\'s')
def independent_programs(context, x, y):
    w = context.world
    for node, other in ((x, y), (y, x)):
        reads_nothing_of(w, node, other)
        if not w.node_spec(node).get("program"):
            w.program(node)
        produce(w, node)
    w.independent = [x, y]


@given('each ends only when the test releases it')
def each_held(context):
    """Through the hold-attempt seam, which holds an attempt at its output, running, until
    released (ARCHITECTURE.md, "The seam area 2.2 adds"). The seam names the job by its id, so it
    is armed as soon as the job is admitted; until then each program waits at its first step,
    so that it cannot hand over its output first."""
    w = context.world
    nodes = getattr(w, "independent", None)
    if not nodes:
        raise AssertionError("the scenario named no nodes before this step")
    for node in nodes:
        gate(w, node, {"report": "gate"})

    def arm():
        try:
            for node in nodes:
                w.api.seam("hold_attempt", w.job_id, node)
                w.attempt_holds.append(node)
        finally:
            w.doubles[REPORTER].control("release")
    w.after_applied.append(arm)


@then('"{x:Name}" and "{y:Name}" are running at the same time')
def running_together(context, x, y):
    """Each has an attempt started and not ended, in the log, and each is running in
    view(show='state'), at one reading of each. The holds are released after."""
    w = context.world
    try:
        log = w.log()
        nodes = w.job().get("nodes") or {}
        problems = []
        for node in (x, y):
            started = log.attempts_of(node)
            if not started:
                problems.append(f"{node} has no attempt")
                continue
            ended = [r["body"].get("outcome") for s in started
                     for r in log.kind("attempt-ended", attempt=s.get("attempt"))]
            if len(ended) >= len(started):
                problems.append(f"every attempt of {node} has ended: {ended}")
            state = (nodes.get(node) or {}).get("state")
            if state != "running":
                problems.append(f"view(show='state') gives {node} the state {state!r}")
        assert not problems, ("the two nodes are not running at the same time: "
                              + "; ".join(problems))
    finally:
        for node in list(w.attempt_holds):
            try:
                w.api.seam("hold_attempt", w.job_id, node, release=True)
            except AssertionError:
                pass
        w.attempt_holds = []


# --- a blocked node does not stop an independent one (FS-136)


class ReleaseWhenBlocked:
    """Reads view(show='state') every `period` seconds from when the job is admitted; once `node` is
    blocked, releases REPORTER, and with it the node waiting at its first step. Any failure is
    kept in `errors`, for the step that needs it."""

    def __init__(self, socket, job, node, reporter, period=0.2):
        self.api = Api(socket)
        self.job, self.node, self.reporter, self.period = job, node, reporter, period
        self.released_at = None
        self.errors = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop.is_set() and self.released_at is None:
            try:
                info = ((self.api.view(job=self.job, show="state") or {}).get("nodes") or {}).get(self.node) or {}
                if info.get("state") == "blocked":
                    self.reporter.control("release")
                    self.released_at = info
            except Exception as e:  # noqa: BLE001 - kept; the step that needs it fails with it
                self.errors.append(f"{type(e).__name__}: {e}")
            self._stop.wait(self.period)

    def stop(self):
        self._stop.set()
        self._thread.join(5)


@given('"{node:Name}" is an effect node blocked on an approval that is never answered')
def effect_blocked(context, node):
    """An agent node granted the acts tool ACTS, whose every act waits for approval (mode
    "each"), with the tests' user as the policy's one approver, who never answers. Its model
    asks for one call to ACTS, which waits for approval, and the node blocks (ARCHITECTURE.md,
    "An approval releases the unit")."""
    w = context.world
    spec = w.node_spec(node)
    if not w.models:
        w.register_model(MODEL)
    if ACTS not in w.doubles:
        w.add_tool(ACTS, "acts")
    spec.clear()
    spec.update({"kind": "effect", "model": w.models[0], "tools": [ACTS],
                 "approval": {"mode": "each"}})
    w.emitted.pop(node, None)
    w.producers.pop(node, None)
    w.approvals_by_me()
    w.approver = None
    w.declare_call("act", ACTS)
    w.blocked_node = node


@given('"{node:Name}" reads nothing of "{other:Name}"')
def reads_nothing(context, node, other):
    """A program node that hands over its output and ends. If the scenario blocks `other`, it
    waits at its first step until `other` is blocked, so that it still has its work to do then."""
    w = context.world
    reads_nothing_of(w, node, other)
    spec = w.node_spec(node)
    if not spec.get("program"):
        spec.clear()
        w.program(node)
    blocked = getattr(w, "blocked_node", None)
    if blocked != other:
        produce(w, node)
        return
    gate(w, node, {"report": "gate", "node": node})

    def start():
        w.release_watch = ReleaseWhenBlocked(w.drome.socket, w.job_id, other, w.doubles[REPORTER])
        w.watchers.append(w.release_watch)
    w.after_applied.append(start)


@then('"{node:Name}" runs to completion while "{other:Name}" is blocked')
def completes_while_blocked(context, node, other):
    """`other` is blocked, and stays blocked from before `node`'s attempt ends with success until
    now; `node`'s output is published, and view(show='state') gives it the outcome success."""
    w = context.world
    watch = getattr(w, "release_watch", None)
    if watch is not None and watch.released_at is None:
        raise AssertionError(f"{other} never became blocked, so {node} was never let go"
                             + (f": {watch.errors[-1]}" if watch.errors else ""))
    log = w.log()
    states = [r for r in log.kind("node", node=other)]
    blocked = [r for r in states if r["body"].get("state") == "blocked"]
    if not blocked:
        raise AssertionError(f"the job log records no node record of {other} blocked: "
                             f"{[r['body'].get('state') for r in states]}")
    since = seq_of(blocked[0])
    left = [r["body"].get("state") for r in states
            if seq_of(r) > since and r["body"].get("state") != "blocked"]
    assert not left, f"{other} left its blocked state after record {since}: {left}"
    info = w.node_info(other)
    assert info.get("state") == "blocked", (
        f"view(show='state') gives {other} the state {info.get('state')!r}, not blocked")
    attempts = [s.get("attempt") for s in log.attempts_of(node)]
    ends = [r for r in log.kind("attempt-ended") if r["body"].get("attempt") in attempts]
    done = [r for r in ends if r["body"].get("outcome") == "success"]
    assert done, (f"no attempt of {node} ended with success: "
                  f"{[r['body'].get('outcome') for r in ends] or 'none ended'}")
    assert seq_of(done[-1]) > since, (
        f"{node} ended at record {seq_of(done[-1])}, before {other} was blocked at record {since}")
    assert publications(w, node, log), f"the output of {node} was never published"
    mine = w.node_info(node)
    assert mine.get("outcome") == "success" and mine.get("state") not in RUNNING, (
        f"view(show='state') gives {node} the state {mine.get('state')!r} and the outcome "
        f"{mine.get('outcome')!r}, not success")

