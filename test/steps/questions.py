# SPDX-License-Identifier: Apache-2.0
"""Questions and answers (area 4.2): what a question records, its route, resolvers, who may
answer and who may read it, and the notification a person is sent (ARCHITECTURE.md, "drome's
API, from area 4.2").

The Background's job is "n1", read by "q1" and "q2" in turn, beside the independent chain "x1",
"x2" and "x3". "n1" is an agent on the Background's "tm", and the scenario says how it blocks;
the others are program nodes that hand over an output and end, so that the model's requests are
those of "n1", of its resolvers, and of any node a scenario makes an agent, each told apart by a
route of its own.

The answerers are Unix users (support/answerers.py): "person-1" and "person-2", whom the job's
policy names as its approvers, and "sa", drome's scheduling agent for this area's scenarios
(environment.py). A step that has a question offered to a person has "sa" pass it on when it is
offered to "sa" first.

A Given that says a node "is blocked" leaves the wait for it until every Given has run
(World.before_when), since a later Given may still add to the job, as a resolver or a drome with
no scheduling agent does; the When admits the job and waits.

Expiry (area 4.3, ARCHITECTURE.md, "drome's API, from area 4.3"): the Background's job is "n1",
read by "q1". "n1" blocks as in area 4.2, declaring its own deadline and expiry action, and
nobody answers: drome has no scheduling agent, and nobody the steps run answers. Its deadline is
passed on the test clock alone, with set_clock, or while drome is stopped, with
`drome serve --advance-clock` as it starts again.

The inbox (area 4.6, ARCHITECTURE.md, "drome's API, from area 4.6"): drome is started with no
`--notify` and no scheduling agent, and the Background's job is "n1", an agent on "tm" that
blocks as in area 4.2, beside the program "n2", under a policy naming no channel whose approvers
are "person-1" and "person-2". Every offer of a question to a person is then an entry in the
inbox, found in the log as its `notified` record, and each person reads the inbox as their own
Unix user (support/inbox.py). BS-354's question for "person-1" alone is one of a job of the
test's own, "j2", under a policy of its own, since approvers are a job's policy's
(specs-4.6-v2).
"""
import json
import os
import stat
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import answerers, clock, inbox, renamed  # noqa: E402
from support import contracts as ct  # noqa: E402
from support import outputs, programs, types  # noqa: E402,F401
from support.answerers import PERSON_1, PERSON_2, SCHEDULING_AGENT  # noqa: E402
from support.producers import produce  # noqa: E402
from support.projects import OWNER  # noqa: E402
from support.records import Log, moment, name_of, sha256, written  # noqa: E402
from support.world import CRASH_WAIT, REPORTER, RUNNING, SETTLE_WAIT, TRUSTED_SOURCE  # noqa: E402

ACTS = "probe-acts"      # the acts tool an approval question is raised for
PRIVATE = "ds-private"   # the Dataset whose item a node reads to hold content private to a principal
RESOLVER_INPUT = "ds-resolver"  # the Dataset a resolver differing in its inputs reads
# What only a resolver's first request carries (ARCHITECTURE.md, "Resolvers"), by which tm
# answers every resolver with a script of its own.
RESOLVER_TEXT = "is blocked and asks you"
WHY = "which repository is meant?"
OPTIONS = ["drome", "drome-tester"]  # what a blocking node gives as its question's options (FS-209)
# The questions of area 4.2's policy, and of a node area 4.3 does not let expire: no such
# question expires within a scenario.
QUESTIONS = {"deadlineSeconds": 86400, "onExpiry": "fail"}
# A question's deadline in area 4.3's scenarios, passed on the test clock alone, and how far past
# it the clock is moved.
DEADLINE = 3600
PAST = 60
# How far a question's recorded deadline may lie from its record plus what it takes (BS-158).
SLACK = 30.0
# The expiry actions as the scenarios name them, and as a manifest declares them.
ACTIONS = {"fail the node": "fail", "take default": "default", "cancel subgraph": "cancelSubgraph"}
# The seven things a question records (FS-209), under the names its record gives them: "who may
# answer" is its route, which says who is offered it.
SEVEN = {"what is needed": "needed", "why": "why", "the options": "options",
         "the waiting nodes": "waiting", "who may answer": "route", "a deadline": "deadline",
         "what happens if nobody answers": "onExpiry"}


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def qa(w):
    return w.qa.setdefault("questions", {})


def fail_step(cls, reason, options=None):
    arguments = {"class": cls, "reason": reason}
    if options is not None:
        arguments["options"] = list(options)
    return {"call": {"name": renamed.end_tool(), "arguments": arguments}}


def of_n1(w, node):
    """The node whose blocking a step scripts: the job's first, the one agent on tm's main script."""
    if node != w.node_name:
        raise AssertionError(f"only {w.node_name} is scripted to block in this area's job, not {node}")
    return w.node


# --- reading questions from the log


def question_record(w, q, log=None):
    found = [r for r in (log or w.log()).kind("question") if r["body"].get("question") == q]
    if not found:
        raise AssertionError(f"the job log holds no question record of {q}")
    return found[0]


def offers(log, q):
    return [r for r in log.kind("offered") if r["body"].get("question") == q]


def declines(log, q):
    return [r for r in log.kind("declined") if r["body"].get("question") == q]


def answers_to(log, q):
    return [r for r in log.kind("answer") if r["body"].get("question") == q]


def resolver_attempts(log, questions):
    return [r for r in log.kind("attempt-started") if r["body"].get("resolves") in questions]


def the_question(w):
    node = w.qa.get("subject")
    if not node:
        raise AssertionError("no question was raised before this step")
    q = qa(w).get(node)
    if not q:
        raise AssertionError(f"the question of {node} was never found")
    return q


def open_question(w, node, call=None):
    """The id of `node`'s open question, naming `call`'s id if given, once `node` is blocked."""
    info = w.node_info(node)
    if info.get("state") != "blocked":
        return None
    for q in info.get("questions") or []:
        if not q.get("open"):
            continue
        if call is None or (q.get("names") or {}).get("call") == call:
            return q.get("question")
    return None


# --- blocking


def blocks_underspecified(w, node, reason=WHY):
    """`node`'s first request is answered with a call to drome_fail, class underspecified, giving
    OPTIONS, which blocks it with a question (FS-105, FS-209); the next request, as after an
    answer, with its output."""
    of_n1(w, node)
    w.script = [fail_step("underspecified", reason, OPTIONS)]
    w.tm_by = "request"
    w.qa["subject"] = node


def wait_blocked(w, node, call_alias=None):
    """Admits the job, if it is not yet, and waits until `node` is blocked with an open question,
    naming the call `call_alias` if given; notes that question as `node`'s."""
    w.ensure_applied()

    def find():
        call = w.call_id(call_alias) if call_alias and w.question_for(call_alias) else None
        if call_alias and not call:
            return None
        return open_question(w, node, call)
    what = f"{node} blocked on " + (f"the approval of {call_alias}" if call_alias else "a question")
    qa(w)[node] = w.wait_for(what, find)
    return qa(w)[node]


def later(w, node, call_alias=None):
    w.before_when.append(lambda: wait_blocked(w, node, call_alias))


def approval_of(w, node, risk):
    """`node`, an effect agent granted ACTS, of the risk class `risk`, whose every act waits for an
    approval (mode "each"): its first response calls ACTS, which raises the question, and the
    attempt an allow starts hands over its output."""
    spec = of_n1(w, node)
    w.add_tool(ACTS, "acts", {"riskClass": risk})
    spec.update({"kind": "effect", "tools": [ACTS], "approval": {"mode": "each"}})
    w.declare_call("act", ACTS)
    w.tm_by = "request"
    w.qa["subject"] = node
    later(w, node, "act")


def private_content(w, node, principal):
    """`node` declares as an input an item of a Dataset private to `principal`, which its first
    request carries (ARCHITECTURE.md, "What carries labels"); the job's policy lets "person-1"
    alone read what is private to it (FS-221)."""
    of_n1(w, node)
    labels = {"confidentiality": {"level": "private", "principal": principal}, "use": [],
              "integrity": "trusted"}
    dataset(w, PRIVATE, labels)
    w.dataset_inputs.setdefault(node, []).append(PRIVATE)
    w.policy_of(w.job_name)["readers"] = [{"principal": principal, "people": [PERSON_1]}]


def dataset(w, name, labels):
    """The Dataset `name`, registered with `labels`, and one item of this scenario's own imported
    into it."""
    w.api  # noqa: B018 - drome must be there before anything is set up for it
    w.datasets[name] = labels
    w.apply([w.dataset_manifest(name)])
    data = json.dumps(f"item of {name} {programs.nonce()}").encode()
    got = w.api.import_artifact(name, data)
    digest = got.get("digest") if isinstance(got, dict) else None
    if not isinstance(digest, str) or len(digest) != 64:
        raise AssertionError(f"import_artifact({name}) answered {got!r}, not {{\"digest\"}}")
    w.imported[name] = [digest]


# --- the route


def to_person(w, q):
    """Waits until `q` is offered to a person, "sa" passing it on if it is offered to "sa"
    first (ARCHITECTURE.md, "The route"); a route that never reaches a person fails the step."""
    passed = set()

    def reached():
        found = offers(w.log(), q)
        if any(r["body"].get("to") == "person" for r in found):
            return found
        if found and found[-1]["body"].get("to") == "scheduler" and q not in passed:
            passed.add(q)
            answerers.ok(w.drome.socket, SCHEDULING_AGENT, "pass_question", w.job_id, q)
        return None
    w.wait_for(f"the question {q} offered to a person", reached)


def notifications(w, tool, q):
    """What `tool`, a channel, received for the question `q`: the invocations whose arguments
    name it (ARCHITECTURE.md, "Notifications")."""
    if tool not in w.doubles:
        raise AssertionError(f"{tool} is not a channel of this scenario")
    return [e for e in w.doubles[tool].received()
            if isinstance(e.get("arguments"), dict) and e["arguments"].get("question") == q]


def by_inbox(w):
    """Whether the job's channel is drome's own, the inbox (area 4.6): its policy names `inbox`,
    or names none under a drome started with no channel, whose base policy's channel is then the
    inbox (FS-419)."""
    notify = (w.policy or {}).get("notify")
    return notify == inbox.CHANNEL or (not notify and not w.channel and not w.with_channel)


def inbox_offers(log, q):
    """The `notified` records of `q` in the inbox: one for each offer of it to a person (FS-420)."""
    return [r for r in log.kind("notified") if r["body"].get("question") == q
            and r["body"].get("channel") == inbox.CHANNEL]


def channel(w):
    """The channel of the job's policy: its own, or the base policy's it names."""
    got = (w.policy or {}).get("notify") or w.channel
    if not got:
        raise AssertionError("the scenario's drome has no notification channel: it does not take "
                             "--notify yet, so no question can be notified")
    return got


# --- the Background


@given('a job "{job:Name}" with the nodes "{a:Name}", "{b:Name}" and "{c:Name}", where "{b2:Name}" '
       'reads "{a2:Name}" and "{c2:Name}" reads "{b3:Name}"')
def job_with_three(context, job, a, b, c, b2, a2, c2, b3):
    """`a`, the node a scenario blocks, is an agent; `b` and `c` are program nodes that hand over
    an output and end. The job's policy names "person-1" and "person-2" as its approvers, and
    declares QUESTIONS, the deadline and expiry every question records (FS-209)."""
    w = context.world
    if (b2, a2, c2, b3) != (b, a, c, b):
        raise AssertionError(f"the step reads {b} reads {a} and {c} reads {b}, not {b2} reads {a2} "
                             f"and {c2} reads {b3}")
    w.job_name, w.node_name = job, a
    w.node = {}
    w.qa = {"questions": {}, "subject": None}
    for node, src in ((b, a), (c, b)):
        w.extra_nodes[node] = {}
        w.program(node)
        w.inputs[node] = [src]
    w.policy_of(job)["approvers"] = [PERSON_1, PERSON_2]
    w.policy["questions"] = dict(QUESTIONS)


@given('"{job:Name}" also has the independent chain "{a:Name}", "{b:Name}" and "{c:Name}"')
def independent_chain(context, job, a, b, c):
    """Program nodes, each reading the one before and handing over an output of its own."""
    w = context.world
    of_job(w, job)
    for node, src in ((a, None), (b, a), (c, b)):
        w.extra_nodes[node] = {}
        produce(w, node)
        if src:
            w.inputs[node] = [src]
    w.qa["chain"] = [a, b, c]


# --- BS-145, BS-146: what a question records, and what runs while a node is blocked


@given('"{node:Name}" blocks with class "{cls:Name}"')
def blocks_with_class(context, node, cls):
    """The chain's first node waits at its first step until `node` is blocked, so that the chain
    still has its work to do then (support/producers.py, "gate")."""
    w = context.world
    if cls != "underspecified":
        raise AssertionError(f"a node of this area blocks with the class underspecified, not {cls}")
    blocks_underspecified(w, node)
    chain = w.qa.get("chain")
    if not chain:
        return
    first = chain[0]
    w.producers.setdefault(first, {})["gate"] = True
    produce(w, first)
    reporter = w.ensure_reporter()
    reporter.control("hold", {"match": {"report": "gate", "node": first}})

    def release_when_blocked():
        w.wait_for(f"{node} blocked", lambda: w.node_info(node).get("state") == "blocked")
        w.qa["chain let go"] = True
        reporter.control("release")
    w.during_run.append(release_when_blocked)


@when('the question of "{node:Name}" is read')
def question_read(context, node):
    """By "person-1", one of the policy's approvers, through question()."""
    w = context.world
    w.flush_givens()
    q = qa(w).get(node) or wait_blocked(w, node)
    w.qa["read"] = answerers.ok(w.drome.socket, PERSON_1, "question", w.job_id, q)


@then('it records what is needed, why, the options, the waiting nodes, who may answer, a deadline '
      'and what happens if nobody answers')
def records_seven(context):
    """FS-209's seven, each present and not empty, in what question() answered."""
    got = context.world.qa.get("read")
    if not isinstance(got, dict):
        raise AssertionError(f"question() answered {got!r}, not the question's record")
    empty = [f"{what} ({key})" for what, key in SEVEN.items() if got.get(key) in (None, "", [], {})]
    assert not empty, f"the question does not record {', '.join(empty)}: {got}"


@then('its waiting nodes are "{a:Name}", "{b:Name}" and "{c:Name}"')
def waiting_nodes(context, a, b, c):
    got = (context.world.qa.get("read") or {}).get("waiting")
    assert isinstance(got, list) and sorted(got) == sorted([a, b, c]), (
        f"the question's waiting nodes are {got!r}, not {a}, {b} and {c}")


@then('no execution unit of "{node:Name}" is running')
def no_unit_running(context, node):
    """`node` is blocked, it had a unit, and no unit of any of its attempts is running (FS-210)."""
    w = context.world
    state = w.node_info(node).get("state")
    if state != "blocked":
        raise AssertionError(f"{node} is {state!r}, not blocked, so its units show nothing")
    attempts = {a.get("attempt") for a in w.log().attempts_of(node) if not a.get("resolves")}
    units = [u for u in w.units() if u.get("attempt") in attempts]
    if not units:
        raise AssertionError(f"client.units() lists no unit of {node}'s attempts {sorted(attempts)}, "
                             "so its running none shows nothing")
    running = [w.unit_id(u) for u in units if u.get("state") == "running"]
    assert not running, f"units of the blocked {node} are running: {running}"


@then('"{a:Name}", "{b:Name}" and "{c:Name}" run to completion while "{node:Name}" is blocked')
def chain_completes(context, a, b, c, node):
    """`node` is blocked from before the chain's first node was let go until now, and each node of
    the chain ended with success and published its output after `node` was blocked (FS-211)."""
    w = context.world
    if not w.qa.get("chain let go"):
        raise AssertionError(f"{node} never became blocked, so the chain was never let go")
    log = w.log()
    states = log.kind("node", node=node)
    blocked = [r["seq"] for r in states if r["body"].get("state") == "blocked"]
    if not blocked:
        raise AssertionError(f"the job log records no node record of {node} blocked")
    left = [r["body"].get("state") for r in states
            if r["seq"] > blocked[0] and r["body"].get("state") != "blocked"]
    assert not left, f"{node} left its blocked state after record {blocked[0]}: {left}"
    assert w.node_info(node).get("state") == "blocked", f"{node} is no longer blocked"
    for x in (a, b, c):
        attempts = {s.get("attempt") for s in log.attempts_of(x)}
        done = [r for r in log.kind("attempt-ended") if r["body"].get("attempt") in attempts
                and r["body"].get("outcome") == "success"]
        assert done, f"no attempt of {x} ended with success"
        assert done[-1]["seq"] > blocked[0], (
            f"{x} ended at record {done[-1]['seq']}, before {node} was blocked at {blocked[0]}")
        assert ct.publications_of(log, node=x), f"the output of {x} was never published"
        info = w.node_info(x)
        assert info.get("outcome") == "success" and info.get("state") not in RUNNING, (
            f"view(show='state') gives {x} the state {info.get('state')!r} and the outcome "
            f"{info.get('outcome')!r}, not success")


# --- BS-147: an answer resumes the node


@given('"{node:Name}" is blocked on a question')
def blocked_on_question(context, node):
    w = context.world
    blocks_underspecified(w, node)
    later(w, node)


@given('"{node:Name}" runs, and its state is "{state:Name}"')
def runs_until_state(context, node, state):
    """BS-448: the job is admitted and `node` runs until it is blocked with an open question, as
    its scripted response leaves it, a concern's; that question is the node's. tm answers by
    request, so that the attempt an answer starts reads the next step, its final answer, rather
    than the concern again."""
    w = context.world
    of_n1(w, node)
    if state != "blocked":
        raise AssertionError(f"the step runs {node} until it is blocked, not {state}")
    w.tm_by = "request"
    w.qa["subject"] = node
    wait_blocked(w, node)


@when('"{who:Name}" answers the open question of "{node:Name}" with marker "{m:Name}"')
def answers_open_question(context, who, node, m):
    w = context.world
    if w.qa.get("subject") != node or not qa(w).get(node):
        raise AssertionError(f"{node} was not found blocked on an open question before this step")
    answers_with_marker(context, who, m)


@when('"{who:Name}" answers it with marker "{m:Name}"')
def answers_with_marker(context, who, m):
    """Through answer(), as `who`; then until a new attempt of the node has started, and nothing
    more happens."""
    w = context.world
    w.flush_givens()
    q = the_question(w)
    node = w.qa["subject"]
    before = len([a for a in w.log().attempts_of(node) if not a.get("resolves")])
    answerers.ok(w.drome.socket, who, "answer", w.job_id, q, f"The answer is {w.marker(m)}.")
    try:
        w.wait_for(f"a new attempt of {node}",
                   lambda: len([a for a in w.log().attempts_of(node)
                                if not a.get("resolves")]) > before)
    except AssertionError:
        pass  # the Then steps say what did not happen
    w.settle()


# --- BS-148: the route, in order


@given('"{r:Name}" cannot answer it and no scheduling agent is present')
def resolver_cannot_answer(context, r):
    """The node declares `r`, which differs from it in its instructions and ends through
    drome_fail, having answered nothing; drome is started again with no scheduling agent."""
    w = context.world
    node = w.qa.get("subject")
    if not node:
        raise AssertionError("no node was said to be blocked before this step")
    w.node_spec(node)["resolver"] = {"instructions": f"You are {r}: answer what you are asked."}
    w.routes[r] = {"match": RESOLVER_TEXT, "steps": [fail_step("capability", f"{r} cannot answer")],
                   "final": f"{r} answers nothing"}
    w.qa["resolver"] = r
    w.reconfigure(channel=True, agent=None)


@when("the question is routed")
def question_routed(context):
    """Until the question is offered to a person, or SETTLE_WAIT has passed; then until nothing
    more happens. The Then steps read the offers from the log."""
    w = context.world
    w.flush_givens()
    q = the_question(w)
    try:
        w.wait_for(f"the question {q} offered to a person",
                   lambda: any(r["body"].get("to") == "person" for r in offers(w.log(), q)))
    except AssertionError:
        pass  # the Then steps say where the route stopped
    w.settle()


@then('"{r:Name}" was offered it first')
def resolver_offered_first(context, r):
    w = context.world
    q = the_question(w)
    log = w.log()
    found = offers(log, q)
    if not found:
        raise AssertionError(f"the job log holds no offered record of {q}")
    first = found[0]["body"]
    assert first.get("to") == "resolver", (
        f"{q} was offered first to {first.get('to')!r}, not the resolver {r}: "
        f"{[o['body'] for o in found]}")
    started = resolver_attempts(log, {q})
    assert started and first.get("attempt") in {s["body"].get("attempt") for s in started}, (
        f"the first offer of {q} names the attempt {first.get('attempt')!r}, and no attempt "
        f"resolving {q} started as it: {[s['body'] for s in started]}")


@then('"{p:Name}" was offered it only after "{r:Name}" returned no answer')
def person_after_resolver(context, p, r):
    """A person's first offer comes after the resolver's attempt declined it, with no answer
    before; no scheduling agent was offered it; and `p` is one of the people who may answer."""
    w = context.world
    q = the_question(w)
    log = w.log()
    found = offers(log, q)
    people = [o["seq"] for o in found if o["body"].get("to") == "person"]
    if not people:
        raise AssertionError(f"{q} was never offered to a person: {[o['body'] for o in found]}")
    resolvers = {s["body"].get("attempt") for s in resolver_attempts(log, {q})}
    declined = [d["seq"] for d in declines(log, q) if d["body"].get("by") in resolvers]
    assert declined and declined[0] < people[0], (
        f"{q} was offered to a person at record {people[0]}, and {r} declined it at "
        f"{declined or 'no record'}")
    answered = [a["seq"] for a in answers_to(log, q) if a["seq"] < people[0]]
    assert not answered, f"{q} was answered at {answered}, before it was offered to a person"
    agent = [o["body"] for o in found if o["body"].get("to") == "scheduler"]
    assert not agent, f"{q} was offered to a scheduling agent, though none is present: {agent}"
    assert p in (w.policy or {}).get("approvers", []), f"{p} is not one of the job's approvers"


# --- BS-149: a resolver differs from what it resolves


def resolver_route(w, r):
    w.routes[r] = {"match": RESOLVER_TEXT, "final": f"{r} answers: the repository is drome"}
    w.qa["resolver"] = r


@given('the resolver "{r:Name}" of "{node:Name}" differs from "{same:Name}" only in its model')
def resolver_model_only(context, r, node, same):
    """A test model of its own, registered beside tm: all else is the node's. The refusal names
    the node and the resolver (ARCHITECTURE.md, "Resolvers")."""
    w = context.world
    if same != node:
        raise AssertionError(f"the step compares {r} with {node}, and names {same}")
    model = f"tm-{r}"
    w.register_model(model)
    w.node_spec(node)["resolver"] = {"model": model}
    resolver_route(w, r)
    w.refusal_names += [node, "resolver"]


@given('the resolver "{r:Name}" of "{node:Name}" differs from "{same:Name}" in its {what}')
def resolver_differs(context, r, node, same, what):
    """Its inputs: an item of a public Dataset, where the node declares none. Its instructions:
    its own. Its granted tools: REPORTER, where the node is granted none."""
    w = context.world
    if same != node:
        raise AssertionError(f"the step compares {r} with {node}, and names {same}")
    spec = w.node_spec(node)
    if what == "inputs":
        dataset(w, RESOLVER_INPUT, dict(TRUSTED_SOURCE))
        resolver = {"inputs": [{"dataset": RESOLVER_INPUT}]}
    elif what == "instructions":
        resolver = {"instructions": f"You are {r}: answer the question you are asked."}
    elif what == "granted tools":
        w.ensure_reporter()
        resolver = {"tools": [REPORTER]}
    else:
        raise AssertionError(f"a resolver differs in its inputs, instructions or granted tools, "
                             f"not {what!r}")
    if spec.get("tools"):
        raise AssertionError(f"{node} is granted tools, so {r} cannot differ by granting one")
    spec["resolver"] = resolver
    resolver_route(w, r)


@when('"{job:Name}" is submitted and "{node:Name}" blocks on a question')
def submitted_and_blocks(context, job, node):
    """Submitted with `node` scripted to block; if drome admits it, until `node` has raised a
    question and a resolver has started for it, or SETTLE_WAIT has passed, then until nothing
    more happens. The question is read from the log, since a resolver may answer it at once."""
    w = context.world
    of_job(w, job)
    blocks_underspecified(w, node)
    w.complete_nodes()
    if w.policy is not None:
        w.apply([w.policy_manifest()])
    w.script_model()
    got = w.submit([w.job_manifest()])[0]
    w.job_id = got.get("job") if got.get("outcome") == "admitted" else None
    if not w.job_id:
        return
    w.on_admitted(w.api)

    def raised():
        found = [r["body"]["question"] for r in w.log().kind("question", node=node)]
        return found[0] if found else None
    qa(w)[node] = w.wait_for(f"{node} blocked on a question", raised)
    try:
        w.wait_for(f"a resolver of {qa(w)[node]} started",
                   lambda: resolver_attempts(w.log(), {qa(w)[node]}))
    except AssertionError:
        pass  # "r1" is run says it did not
    w.settle()


@then('"{job:Name}" is rejected and no attempt of "{same:Name}" exists')
def rejected_without_attempt(context, job, same):
    """Refused at admission, its reasons naming what the scenario's refusal is for, so that a
    refusal for anything else is not taken for it; and no job whose attempt could exist."""
    w = context.world
    of_job(w, job)
    if same != job:
        raise AssertionError(f"the step names {job} and {same}")
    o = (w.answer or [{}])[-1]
    assert o.get("kind") == "Job" and o.get("outcome") == "refused" and o.get("reasons"), (
        f"drome answered {job} {o.get('outcome')!r}, with the reasons {o.get('reasons')!r}; the "
        "scenario expects it refused, with a reason")
    text = json.dumps(o.get("reasons"), ensure_ascii=False)
    missing = [n for n in w.refusal_names if n not in text]
    assert not missing, f"drome refused {job} with {o.get('reasons')!r}, which do not name {missing}"
    assert not o.get("job") and not w.job_id, f"drome gave the refused {job} the id {o.get('job')}"


@then('"{r:Name}" is run')
def resolver_run(context, r):
    """An attempt resolving the node's question started, and ran in a unit of its own."""
    w = context.world
    if not w.job_id:
        o = (w.answer or [{}])[-1]
        raise AssertionError(f"drome did not admit {w.job_name}: {o.get('outcome')!r}, "
                             f"{o.get('reasons')!r}")
    node = w.node_name
    q = qa(w).get(node)
    if not q:
        raise AssertionError(f"{node} raised no question, so {r} had nothing to resolve")
    started = resolver_attempts(w.log(), {q})
    assert started, f"no attempt resolving {q}, the question of {node}, started"
    attempts = {s["body"].get("attempt") for s in started}
    units = [u for u in w.units() if u.get("attempt") in attempts]
    assert units, f"client.units() lists no unit of {r}'s attempts {sorted(attempts)}"


# --- BS-150, BS-151: questions reserved for a person


@given('the policy of "{job:Name}" reserves the risk class "{cls:Name}" for a person')
def reserves_class(context, job, cls):
    context.world.policy_of(job)["reservedForPerson"] = [cls]


@given('the policy of "{job:Name}" reserves no risk class')
def reserves_none(context, job):
    context.world.policy_of(job)["reservedForPerson"] = []


@given('"{node:Name}" raises an approval question for a tool in the class "{cls:Name}"')
def raises_approval(context, node, cls):
    approval_of(context.world, node, cls)


@then("its route holds only a person")
def route_only_person(context):
    """The question's recorded route is a person alone, and it was offered to a person and to
    nobody else (FS-215, FS-216)."""
    w = context.world
    q = the_question(w)
    log = w.log()
    route = question_record(w, q, log)["body"].get("route")
    assert route == ["person"], f"the route of {q} is {route!r}, not a person alone"
    to = [o["body"].get("to") for o in offers(log, q)]
    assert to and set(to) == {"person"}, f"{q} was offered to {to}, not to a person alone"


@then('an answer to it from "{who:Name}" is refused, and the question stays open')
def answer_refused(context, who):
    """`who` answers "allow" through answer(); drome refuses it, records no answer, and the
    question stays open (FS-217)."""
    w = context.world
    q = the_question(w)
    got = answerers.call(w.drome.socket, who, "answer", w.job_id, q, "allow")
    assert "refused" in got, f"drome accepted {who}'s answer to {q}: {got.get('ok')!r}"
    still_open(w, q)


def still_open(w, q):
    log = w.log()
    recorded = [a["body"] for a in answers_to(log, q)]
    assert not recorded, f"the job log records answers to {q}: {recorded}"
    node = question_record(w, q, log)["body"].get("node")
    listed = [x for x in w.questions(node, open_only=False) if x.get("question") == q]
    assert listed and listed[0].get("open"), f"view(show='state') does not list {q} open: {listed}"


# --- BS-152: every answer records who gave it


def blocks_until_answered(node, token):
    """A program that ends through drome_fail, class underspecified, giving OPTIONS, which blocks
    its node; the attempt an answer holding `token` starts, which finds it in GET /v1/attempt,
    hands over its output (ARCHITECTURE.md, "Questions, until area 4.2")."""
    body = json.dumps({"tool": renamed.end_tool(), "arguments": {"class": "underspecified",
                                                            "reason": WHY, "options": OPTIONS}})
    return (f"att=$({programs.UNIT} GET /v1/attempt | tr -d '\\n'); "
            f'case "$att" in *{token}*) {programs.done()};; '
            f"*) {programs.UNIT} POST /v1/tool/call {programs.q(body)} >/dev/null; exit 1;; esac")


@given('"{a:Name}", "{b:Name}" and "{c:Name}" are each blocked on a question')
def each_blocked(context, a, b, c):
    """`a`, the agent, declares a resolver, which tm holds at its first request (the second tm
    receives, the programs sending none) until the When lets it answer; `b` and `c` are programs
    that block, declaring no resolver, so that their questions go to "sa" and then a person. The
    job is admitted, and each is waited for, blocked with an open question."""
    w = context.world
    blocks_underspecified(w, a)
    w.node_spec(a)["resolver"] = {"instructions": "You resolve the questions you are asked."}
    w.routes["resolver"] = {"match": RESOLVER_TEXT, "final": "The repository is drome."}
    token = f"ANSWERED-{programs.nonce()}"
    for node in (b, c):
        spec = w.node_spec(node)
        spec.clear()
        w.producers.pop(node, None)
        w.program(node, blocks_until_answered(node, token))
        w.emitted[node] = b'"done"'
    w.qa.update({"each": [a, b, c], "token": token})
    w.flush_givens()
    w.doubles[w.model()].control("hold", {"request": 2})
    for node in (a, b, c):
        wait_blocked(w, node)


@when('"{r:Name}" answers the first, "{s:Name}" the second and "{p:Name}" the third')
def three_answer(context, r, s, p):
    """The first question by its resolver, which tm now lets answer; the second by `s`, the
    scheduling agent, while it is offered to it; the third by `p`, a person. Then until every
    one is answered, and nothing more happens."""
    w = context.world
    if s != SCHEDULING_AGENT:
        raise AssertionError(f"the scheduling agent is {SCHEDULING_AGENT}, not {s}")
    first, second, third = (qa(w)[n] for n in w.qa["each"])
    w.qa["answerers"] = {first: ("resolver", r), second: ("scheduler", s), third: ("person", p)}
    w.release_model()
    w.wait_for(f"{second} offered to {s}", lambda: any(
        o["body"].get("to") == "scheduler" for o in offers(w.log(), second)))
    answerers.ok(w.drome.socket, s, "answer", w.job_id, second, f"Go on. {w.qa['token']}")
    answerers.ok(w.drome.socket, p, "answer", w.job_id, third, f"Go on. {w.qa['token']}")
    try:
        w.wait_for("the three questions answered", lambda: all(
            answers_to(w.log(), q) for q in (first, second, third)))
    except AssertionError:
        pass  # the Then step says which was not
    w.settle()


@then("each answer's record names its kind and its identity")
def answers_name_who(context):
    """A resolver's by its attempt, the one resolving that question; the scheduling agent's and
    a person's by their user (ARCHITECTURE.md, "Who answers")."""
    w = context.world
    log = w.log()
    problems = []
    for q, (kind, who) in w.qa["answerers"].items():
        got = answers_to(log, q)
        if len(got) != 1:
            problems.append(f"{q} has {len(got)} answer records, not 1")
            continue
        by = got[0]["body"].get("by") or {}
        if kind == "resolver":
            want = {s["body"].get("attempt") for s in resolver_attempts(log, {q})}
            ok = by.get("kind") == "resolver" and by.get("identity") in want
            expected = f"resolver, one of {sorted(want)} ({who})"
        else:
            ok = (by.get("kind"), by.get("identity")) == (kind, who)
            expected = f"{kind}, {who}"
        if not ok:
            problems.append(f"the answer to {q} is by {by}, not {expected}")
    assert not problems, "; ".join(problems)


# --- BS-154: an approval is bound to what it approved


@given('"{who:Name}" has approved a proposed action of "{node:Name}"')
def approved_action(context, who, node):
    """`node` asks to act (its call to ACTS waits for an approval), drome is armed to stop at P1
    of that call, and `who` allows it: drome stops there, before the call is made."""
    w = context.world
    approval_of(w, node, "probe")
    w.api.seam("crash_point", w.job_name, node, ACTS, "P1", nth=1)
    w.flush_givens()
    q = qa(w)[node]
    w.qa["approved"] = (q, question_record(w, q)["body"].get("names") or {})
    answerers.ok(w.drome.socket, who, "answer", w.job_id, q, "allow")
    code = w.drome.wait_exit(CRASH_WAIT)
    if code != 3:
        raise AssertionError(f"drome did not stop at P1 of the approved call of {node}: "
                             f"{'still running' if code is None else f'status {code}'}\n{w.drome.tail()}")
    w._api = None


@given("the action is altered after approval")
def action_altered(context):
    """Other bytes — the same JSON with one more member — written into the approved arguments'
    file in the store, <state>/store/<xx>/<digest>, while drome is stopped (ARCHITECTURE.md, "An
    approval is bound to its digest")."""
    w = context.world
    q, names = w.qa.get("approved") or (None, {})
    digest = names.get("arguments")
    if not digest:
        raise AssertionError(f"the approval question {q} names no arguments: {names}")
    path = Path(w.drome.state) / "store" / str(digest)[:2] / str(digest)
    if not path.is_file():
        raise AssertionError(f"the store holds no file {path} for the approved arguments")
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise AssertionError(f"the approved arguments are {value!r}, not an object")
    value["altered"] = programs.nonce()
    after = json.dumps(value).encode()
    os.chmod(path, path.stat().st_mode | stat.S_IWUSR)
    path.write_bytes(after)
    w.qa["altered"] = (value, sha256(after))


@when('"{node:Name}" reaches the altered action')
def reaches_altered(context, node):
    """drome is started again over its state, and recovery goes on with the approved call."""
    w = context.world
    w.node_spec(node)
    w.restart()


@then("a new approval question is raised")
def new_approval_question(context):
    """Another approval question for the call's tool, naming the altered arguments' digest."""
    w = context.world
    q, names = w.qa["approved"]
    _, digest = w.qa["altered"]
    found = [r["body"] for r in w.log().kind("question")
             if r["body"].get("question") != q
             and name_of((r["body"].get("names") or {}).get("tool")) == ACTS]
    assert found, f"no approval question for {ACTS} was raised besides the approved {q}"
    got = [(f.get("names") or {}).get("arguments") for f in found]
    assert digest in got, (f"the new approval questions name the arguments {got}, not the "
                           f"altered ones, {digest}")


@then("the altered action is not made")
def altered_not_made(context):
    """ACTS received nothing — neither the altered arguments nor the approved ones — and no
    call of it was settled."""
    w = context.world
    got = w.invocations(ACTS)
    assert not got, f"{ACTS} received {[e.get('arguments') for e in got]}"
    log = w.log()
    settled = [r["body"]["call"] for r in log.intents(target=ACTS, target_kind="tool")
               if log.settlements(r["body"]["call"])]
    assert not settled, f"calls of {ACTS} were settled: {settled}"


# --- BS-271: a policy whose channel names nothing


@given('the policy of "{job:Name}" names the notification channel "{tool:Name}", which is not '
       'registered')
def unregistered_channel(context, job, tool):
    """A channel that is neither `inbox` nor a registered Tool (FS-354, as corrected in
    specs-4.6-v4): since area 4.6 an absent channel is the inbox, so what is refused is a channel
    that names nothing. The policy is registered, since drome resolves `notify` when a job runs
    under it; the job is refused naming notify."""
    w = context.world
    if tool in w.classes or tool in w.doubles or tool == "inbox":
        raise AssertionError(f"{tool} names something the scenario has: the step needs a channel "
                             "that names nothing")
    w.policy_of(job)["notify"] = tool
    w.refusal_names.append("notify")


# --- BS-153: a reply to a notification


@given('"{node:Name}" is blocked on an approval question')
def blocked_on_approval_question(context, node):
    """An act of a risk class no policy reserves, so that its question goes the whole route."""
    approval_of(context.world, node, "probe")


@when('an email replying "{reply:Name}" to its notification arrives')
def email_reply(context, reply):
    """The channel answers the notification's call with a reply naming the question and `reply`:
    the one way anything from a channel reaches drome. Then the question is offered to a person,
    notified, and nothing more happens (FS-219)."""
    w = context.world
    w.flush_givens()
    q = the_question(w)
    tool = channel(w)
    w.doubles[tool].control("script", {"then": f"Re: the question {q}: {reply}"})
    to_person(w, q)
    w.wait_for(f"{tool} called for {q}", lambda: notifications(w, tool, q))
    w.settle()


@then("the question stays open")
def stays_open(context):
    still_open(context.world, the_question(context.world))


# --- BS-155: a question carries the labels of what it came from


@given('"{node:Name}" has read content private to "{p:Name}" and blocks')
def read_private_blocks(context, node, p):
    w = context.world
    private_content(w, node, p)
    blocks_underspecified(w, node)
    later(w, node)


@when('an answerer not allowed "{p:Name}" reads the question of "{node:Name}"')
def unallowed_reads(context, p, node):
    """"person-2", one of the policy's approvers, whom its readers do not list for `p`."""
    w = context.world
    readers = [x for x in (w.policy or {}).get("readers") or [] if x.get("principal") == p]
    if any(PERSON_2 in x.get("people", []) for x in readers):
        raise AssertionError(f"the policy lets {PERSON_2} read what is private to {p}")
    w.flush_givens()
    q = qa(w).get(node) or wait_blocked(w, node)
    w.qa["read"] = answerers.call(w.drome.socket, PERSON_2, "question", w.job_id, q)


@then("the read is refused")
def read_refused(context):
    """Refused 403, as a read by someone not allowed a principal is (ARCHITECTURE.md, "Who
    answers"). In area 6.2 (BS-301) the read is an attempt's, of another project's artifact,
    which support/exports.py checks."""
    if context.world.between.get("read"):
        from support import exports
        exports.assert_read_refused(context.world)
        return
    got = context.world.qa.get("read") or {}
    r = got.get("refused")
    # 403, or in area 9.1 what its read step says: 404 to a reader outside the project.
    status = context.world.qa.get("read status", 403)
    assert r and r.get("status") == status, f"the read was not refused {status}: {got}"


@then('the question is labelled private to "{p:Name}"')
def labelled_private(context, p):
    """As "person-1", whom the policy's readers list for `p`, reads it through question()."""
    w = context.world
    q = the_question(w)
    got = answerers.ok(w.drome.socket, PERSON_1, "question", w.job_id, q)
    conf = ((got or {}).get("labels") or {}).get("confidentiality") or {}
    principal = conf.get("principal")
    principals = principal if isinstance(principal, list) else [principal]
    assert conf.get("level") == "private" and p in principals, (
        f"the question {q} is labelled {got.get('labels') if isinstance(got, dict) else got!r}, "
        f"not private to {p}")


# --- BS-156, BS-296: notifications


@given('the policy of "{job:Name}" declares the notification channel "{tool:Name}" and allows '
       'private content on no channel')
def declares_channel(context, job, tool):
    """`tool`, a reads tool recording every call, is the policy's channel; its placement lets
    private content reach every model and tool of the scenario but `tool`."""
    w = context.world
    w.add_tool(tool, "reads")
    w.policy_of(job)["notify"] = tool
    w.placement = {"level": "private", "remote": [tool]}


@given('"{node:Name}" has read content private to "{p:Name}" and blocks with a question holding '
       'marker "{m:Name}"')
def read_private_blocks_marked(context, node, p, m):
    w = context.world
    private_content(w, node, p)
    blocks_underspecified(w, node, f"{WHY} {w.marker(m)}")
    w.qa["marker"] = m
    later(w, node)


@when('the question is offered to "{who:Name}"')
def offered_to(context, who):
    """To a person, `who` being one of the policy's approvers; then until the channel has been
    called for it and nothing more happens. Where the channel is the inbox (area 4.6), until the
    offer is recorded there instead (steps/inbox.py)."""
    w = context.world
    if who not in (w.policy or {}).get("approvers", []):
        raise AssertionError(f"{who} is not one of the job's approvers")
    w.flush_givens()
    q = the_question(w)
    if by_inbox(w):
        offered_in_inbox(w, q, [who])
        w.settle()
        return
    tool = channel(w)
    to_person(w, q)
    try:
        w.wait_for(f"{tool} called for {q}", lambda: notifications(w, tool, q))
    except AssertionError:
        pass  # the Then steps count what arrived
    w.settle()


@then('"{tool:Name}" has received exactly {n:d} call for that offer')
@then('"{tool:Name}" has received exactly {n:d} calls for that offer')
def calls_for_offer(context, tool, n):
    w = context.world
    q = the_question(w)
    got = notifications(w, tool, q)
    assert len(got) == n, (f"{tool} received {len(got)} calls for {q}, not {n}: "
                           f"{[e.get('arguments') for e in got]}")
    w.qa["notification"] = got[0] if got else None


def notification(w):
    got = w.qa.get("notification")
    if not got:
        raise AssertionError("no notification was found before this step")
    return got


@then("that call names where in drome the question waits")
def names_where(context):
    w = context.world
    q = the_question(w)
    args = notification(w).get("arguments") or {}
    where = f"/v0/jobs/{w.job_id}/questions/{q}"
    assert (args.get("job"), args.get("question"), args.get("where")) == (w.job_id, q, where), (
        f"the notification's arguments are {args}, not naming the job {w.job_id}, the question "
        f"{q} and {where}")


@then('that call does not contain "{m:Name}"')
def call_without(context, m):
    """The question holds the marker, and the notification does not (FS-223)."""
    w = context.world
    value = w.marker(m)
    q = the_question(w)
    held = question_record(w, q)
    # Its text is its body's, or from OQ-22 what its `text` resolves to.
    record = [held["body"], written(w.api, held)]
    if value not in json.dumps(record, ensure_ascii=False):
        raise AssertionError(f"the question {q} does not hold {m}, so its absence from the "
                             f"notification shows nothing: {record}")
    got = notification(w)
    text = json.dumps(got.get("arguments"), ensure_ascii=False)
    assert value not in text, f"the notification of {q} contains {m}: {text}"


@given('the tool "{tool:Name}" of class "{cls:Name}" and risk class "{risk:Name}" is the '
       'notification channel of the policy of "{job:Name}"')
def channel_with_risk(context, tool, cls, risk, job):
    w = context.world
    w.add_tool(tool, cls, {"riskClass": risk})
    w.policy_of(job)["notify"] = tool


@given('"{node:Name}" is an effect node with the tool "{tool:Name}", declaring the approval mode '
       '"{mode:Name}"')
def effect_with_mode(context, node, tool, mode):
    """An agent on the scenario's model, following a script of its own there, told apart by a
    text in its instructions."""
    w = context.world
    if not w.models:
        raise AssertionError("the scenario registered no test model for the effect node")
    if tool not in w.classes:
        raise AssertionError(f"{tool} was never registered")
    route = f"route-{node}-{programs.nonce()}"
    spec = w.node_spec(node)
    spec.clear()
    spec.update({"kind": "effect", "model": w.models[0], "tools": [tool],
                 "approval": {"mode": mode}, "instructions": f"Call the tool, then answer. {route}"})
    w.producers.pop(node, None)
    w.emitted.pop(node, None)
    w.routes[node] = {"match": route, "steps": [], "final": f"output of {node}", "by": "request"}


@given('"{node:Name}" has reached call "{call:Name}" to "{tool:Name}"')
def reached_call(context, node, call, tool):
    """Its first response calls `tool`, which waits for an approval."""
    w = context.world
    if node not in w.routes:
        raise AssertionError(f"{node} is not an agent following a script of its own")
    c = w.declare_call(call, tool)
    w.routes[node]["steps"] = [{"call": {"name": tool, "arguments": c.args}}]

    def wait():
        w.ensure_applied()
        w.wait_for(f"{node} blocked on the approval of {call}",
                   lambda: w.question_for(call) and w.node_info(node).get("state") == "blocked")
    w.before_when.append(wait)


@then("no approval question was raised for that offer")
def no_question_for_offer(context):
    """drome's own call to the channel for the offer — an intent with no attempt — is named by no
    question (FS-369)."""
    w = context.world
    q = the_question(w)
    tool = channel(w)
    log = w.log()
    calls = []
    for r in log.intents(target=tool, target_kind="tool"):
        if r["body"].get("attempt"):
            continue
        args = w.artifact_json(r["body"]["arguments"]) if r["body"].get("arguments") else {}
        if isinstance(args, dict) and args.get("question") == q:
            calls.append(r["body"]["call"])
    if not calls:
        raise AssertionError(f"the job log holds no intent of drome's own call to {tool} for {q}")
    named = [r["body"]["question"] for r in log.kind("question")
             if (r["body"].get("names") or {}).get("call") in calls]
    assert not named, f"approval questions were raised for the notification of {q}: {named}"


# --- area 4.3: expiry


def expired_records(log, q):
    return [r for r in log.kind("expired") if r["body"].get("question") == q]


def declares_expiry(w, node, action, default=None):
    """`node` declares its own questions: DEADLINE, and `action`; for "take default", `default`,
    or a marker of the scenario's own, which the next attempt's first request must carry."""
    if action not in ACTIONS:
        raise AssertionError(f"the expiry actions are {', '.join(ACTIONS)}, not {action!r}")
    questions = {"deadlineSeconds": DEADLINE, "onExpiry": ACTIONS[action]}
    if questions["onExpiry"] == "default":
        questions["default"] = default if default is not None else \
            f"The repository is {w.marker('M-DEFAULT')}."
    w.node_spec(node)["questions"] = questions


def declared_expiry(w):
    """The questions the blocked node declares, as declares_expiry() set them."""
    node = w.qa.get("subject")
    got = w.node_spec(node).get("questions") if node else None
    if not got:
        raise AssertionError(f"{node or 'no node'} declares no deadline and expiry action of its own")
    return got


@given('a job "{job:Name}" with the nodes "{a:Name}" and "{b:Name}", where "{b2:Name}" reads '
       '"{a2:Name}"')
def job_with_two(context, job, a, b, b2, a2):
    """`a`, the node a scenario blocks, is an agent on the test model "tm", registered here; `b`
    is a program node that reads its output, hands over an output of its own and ends. `b`
    declares QUESTIONS, so that a node declaring none is the one the scenario names (BS-158)."""
    w = context.world
    if (b2, a2) != (b, a):
        raise AssertionError(f"the step reads {b} reads {a}, not {b2} reads {a2}")
    w.job_name, w.node_name = job, a
    w.node = {}
    w.qa = {"questions": {}, "subject": None}
    w.register_model("tm")
    w.extra_nodes[b] = {"questions": dict(QUESTIONS)}
    w.program(b)
    w.inputs[b] = [a]


# --- BS-157, BS-160: a question expires


@given('"{node:Name}" is blocked on a question with a deadline and the expiry action "{action:Name}"')
@given('"{node:Name}" is blocked on a question with the expiry action "{action:Name}"')
def blocked_with_expiry(context, node, action):
    """Its deadline is DEADLINE: the scenario passes it on the test clock alone."""
    w = context.world
    declares_expiry(w, node, action)
    blocks_underspecified(w, node)
    later(w, node)


@when("the deadline passes on the test clock, unanswered")
def deadline_passes(context):
    """Once the node is blocked, and while its question has no answer, the question's record must
    give it a deadline (FS-224); the test clock is moved past it in one advance, as far as the
    node declared plus PAST, since the question was raised before now. Then until drome records
    the question expired, and nothing more happens."""
    w = context.world
    w.flush_givens()
    q = the_question(w)
    log = w.log()
    record = question_record(w, q, log)["body"]
    if record.get("deadline") in (None, ""):
        raise AssertionError(f"the question {q} records no deadline: {record}")
    answered = [a["body"] for a in answers_to(log, q)]
    if answered:
        raise AssertionError(f"the question {q} was answered before its deadline: {answered}")
    clock.advance(w, declared_expiry(w)["deadlineSeconds"] + PAST)
    w.wait_for(f"the question {q} recorded expired", lambda: expired_records(w.log(), q))
    w.settle()


@then('a new attempt of "{node:Name}" starts reading the default')
def resumes_with_default(context, node):
    """The expiry's answer holds the declared default, by `{"kind": "expiry"}`; an attempt of the
    node, not a resolver's, started after it; and the first request the model received once it
    had started carries the default (ARCHITECTURE.md, "Expiry")."""
    w = context.world
    q = the_question(w)
    default = declared_expiry(w).get("default")
    log = w.log()
    got = [a for a in answers_to(log, q) if (a["body"].get("by") or {}).get("kind") == "expiry"]
    assert got, (f"the job log records no answer to {q} by the expiry: "
                 f"{[a['body'] for a in answers_to(log, q)]}")
    answer = written(w.api, got[0]).get("answer")
    assert answer == default, f"the expiry answered {q} {answer!r}, not the default {default!r}"
    started = [r["body"]["attempt"] for r in log.kind("attempt-started")
               if r["body"].get("node") == node and not r["body"].get("resolves")
               and r["seq"] > got[0]["seq"]]
    assert started, f"no attempt of {node} started after the expiry answered {q}"
    text = first_request(w, started[0])
    assert default in text, f"the first request of {started[0]} does not contain the default {default!r}"


def first_request(w, attempt):
    """The first request the node's model received once `attempt` had started, as text."""
    model = w.model()
    requests = w.invocations(model)
    unread = [e["n"] for e in requests if "records" not in (e.get("log") or {})]
    assert not unread, f"{model} could not read the job log at requests {unread}"

    def body(r):
        return json.loads(r["body"]) if isinstance(r.get("body"), str) else r.get("body") or {}
    mine = [e for e in requests if any(r.get("kind") == "attempt-started" and
                                       body(r).get("attempt") == attempt for r in e["log"]["records"])]
    assert mine, f"{model} received no request once {attempt} had started"
    return json.dumps(mine[0]["body"], ensure_ascii=False)


# --- BS-158: where a question's expiry comes from


@given('"{node:Name}" declares no question deadline or expiry action')
def declares_no_expiry(context, node):
    """And blocks with a question as soon as it runs, so that the deadline and expiry action its
    question takes can be read from the question's record (FS-225, `specs-8.3-v3`)."""
    w = context.world
    w.node_spec(node).pop("questions", None)
    blocks_underspecified(w, node)


@given('the policy of "{job:Name}" declares no default for them')
def policy_no_expiry(context, job):
    """Nor is the base policy configured with any: drome is started again without
    `--question-deadline` and `--on-expiry`, so that the node's questions take drome's own from
    area 8.3 (FS-225, FS-429)."""
    w = context.world
    w.policy_of(job).pop("questions", None)
    w.reconfigure(channel=w.with_channel, agent=w.agent, expiry=False)


@given('the policy of "{job:Name}" declares a default deadline of {n:d} seconds and fail')
def policy_expiry(context, job, n):
    """drome is started again without the base policy's, so that the node's questions take the
    policy's or drome's own."""
    w = context.world
    w.policy_of(job)["questions"] = {"deadlineSeconds": n, "onExpiry": "fail"}
    w.reconfigure(channel=w.with_channel, agent=w.agent, expiry=False)


@then('"{job:Name}" is admitted, its questions taking {n:d} seconds and "{action:Name}"')
def admitted_taking(context, job, n, action):
    """Admitted, and the question its node blocks with records a deadline `n` seconds, give or
    take SLACK, after the record itself, and that expiry action (ARCHITECTURE.md, "Deadlines")."""
    w = context.world
    of_job(w, job)
    o = (w.answer or [{}])[-1]
    assert o.get("outcome") == "admitted" and w.job_id, (
        f"drome answered {job} {o.get('outcome')!r}, with the reasons {o.get('reasons')!r}; the "
        "scenario expects it admitted")
    wait_blocked(w, w.qa["subject"])
    record = question_record(w, the_question(w))
    body = record["body"]
    if body.get("deadline") in (None, ""):
        raise AssertionError(f"the question {body.get('question')} records no deadline: {body}")
    seconds = moment(body["deadline"]) - moment(record.get("at"))
    assert abs(seconds - n) <= SLACK and body.get("onExpiry") == action, (
        f"the question {body.get('question')} takes {seconds:.0f} seconds and "
        f"{body.get('onExpiry')!r}, recorded at {record.get('at')} with the deadline "
        f"{body['deadline']}; the scenario expects {n} seconds and {action!r}")


# --- BS-159: an unanswered approval is denied


@given('"{node:Name}" is blocked on an approval question with the expiry action "{action:Name}" and '
       'a default of allow')
def approval_with_expiry(context, node, action):
    """An act of a risk class no policy reserves, as in BS-153, its node declaring `action` with
    the default answer "allow". The job's policy names "person-1" as its approver, who never
    answers: with no answerer configured, drome would deny the act at once and raise no question
    (BS-19), and nothing would be left to expire."""
    w = context.world
    approval_of(w, node, "probe")
    declares_expiry(w, node, action, default="allow")
    w.policy_of(w.job_name)["approvers"] = [PERSON_1]


@then("the act is not made")
def act_not_made(context):
    """ACTS received nothing, and no call of it was settled."""
    w = context.world
    got = w.invocations(ACTS)
    assert not got, f"{ACTS} received {[e.get('arguments') for e in got]}"
    log = w.log()
    settled = [r["body"]["call"] for r in log.intents(target=ACTS, target_kind="tool")
               if log.settlements(r["body"]["call"])]
    assert not settled, f"calls of {ACTS} were settled: {settled}"


@then("the approval is recorded denied")
def approval_denied(context):
    """One answer to the approval question, `deny` by `{"kind": "expiry"}`, and one `expired`
    record, its action `deny` (FS-227)."""
    w = context.world
    q = the_question(w)
    log = w.log()
    got = [dict(a["body"], **written(w.api, a)) for a in answers_to(log, q)]
    assert len(got) == 1 and got[0].get("answer") == "deny" and \
        (got[0].get("by") or {}).get("kind") == "expiry", (
            f"the approval {q} is answered {got}, not once, deny, by the expiry")
    actions = [r["body"].get("action") for r in expired_records(log, q)]
    assert actions == ["deny"], f"the expired records of {q} give the actions {actions}, not deny"


# --- BS-160: a deadline passed while drome was stopped


@given("the test clock is advanced past the deadline")
def advanced_while_stopped(context):
    """drome is stopped, so the advance is made as it starts again: `--advance-clock`, one
    advance before recovery runs (ARCHITECTURE.md, "The clock across a restart"), as far as the
    node declared plus PAST."""
    w = context.world
    if w.drome.alive():
        raise AssertionError("drome is running: the scenario advances the clock while it is stopped")
    seconds = declared_expiry(w)["deadlineSeconds"] + PAST
    w.drome.once = ["--advance-clock", str(seconds)]
    w.cascade["advanced"] = w.cascade.get("advanced", 0) + seconds


@then("the expiry action has run exactly once")
def expired_once(context):
    """One `expired` record of the question, its action the declared one, and what that action
    does recorded once: the node failed, the default answered, or each waiting node cancelled."""
    w = context.world
    q = the_question(w)
    node = w.qa["subject"]
    action = declared_expiry(w)["onExpiry"]
    try:
        w.wait_for(f"the question {q} recorded expired", lambda: expired_records(w.log(), q))
    except AssertionError:
        pass  # counted below
    log = w.log()
    actions = [r["body"].get("action") for r in expired_records(log, q)]
    assert actions == [action], f"the expired records of {q} give the actions {actions}, not {action} once"
    if action == "default":
        done = {node: [a for a in answers_to(log, q)
                       if (a["body"].get("by") or {}).get("kind") == "expiry"]}
    else:
        state = "failed" if action == "fail" else "cancelled"
        nodes = [node] if action == "fail" else question_record(w, q, log)["body"].get("waiting") or []
        done = {n: [r for r in log.kind("node", node=n) if r["body"].get("state") == state]
                for n in nodes}
    wrong = {n: len(found) for n, found in done.items() if len(found) != 1}
    assert done and not wrong, f"what {action} does is recorded {wrong} times, not once, for {q}"


# --- area 4.6: the inbox


def offered_in_inbox(w, q, people, since=None, log=None):
    """Until `q` is offered to a person and the offer recorded in the inbox, its `notified`
    record (FS-420), within SETTLE_WAIT. Notes it, the people it was offered to as the step names
    them, and the moments between which it was recorded: after `since`, or the start of the last
    look that did not find it, and by the end of the first look that did. The moments are
    `time.monotonic()`'s, which the machine's clock being stepped cannot move, as `since` must be
    too; Linux's monotonic clock is one for every process, so BS-357 compares them with a wait
    timed in the answerer's own (support/answerers.py). `log` reads the log of the question's
    job, the scenario's own unless a step gives another."""
    log = log or w.log
    deadline = time.monotonic() + SETTLE_WAIT
    after = since
    while True:
        start = time.monotonic()
        got = log()
        found = inbox_offers(got, q)
        seen = time.monotonic()
        if found:
            break
        if not w.drome.alive():
            raise w.drome.not_reachable(f"drome stopped while waiting for the offer of {q}")
        if seen > deadline:
            to = [o["body"].get("to") for o in offers(got, q)]
            raise AssertionError(
                f"the offer of {q} to a person was not recorded in the inbox within "
                f"{SETTLE_WAIT:.0f} s: it was offered to {to or 'nobody'}, and the log holds no "
                f"notified record of it whose channel is {inbox.CHANNEL}: "
                f"{[r['body'] for r in got.kind('notified')]}")
        after = start
        time.sleep(0.1)
    w.inbox.setdefault("offers", {})[q] = {"record": found[-1], "after": after, "by": seen,
                                          "to": list(people)}
    return found[-1]


def the_offer(w, q):
    got = (w.inbox.get("offers") or {}).get(q)
    if not got:
        raise AssertionError(f"the offer of {q} was never recorded in the inbox before this step")
    return got


def approvers_are(w, *people):
    """`people` are among the job's approvers, as the Background names them; "owner" is the
    tests' own user (area 9.3)."""
    approvers = (w.policy or {}).get("approvers") or []
    missing = [p for p in people if (w.me() if p == OWNER else p) not in approvers]
    if missing:
        raise AssertionError(f"{', '.join(missing)} not among the job's approvers, {approvers}")


def blocked_questions(w):
    """{node: question} for every node a step blocked and had offered, in the order they were
    offered (BS-354)."""
    return w.inbox.setdefault("questions", {})


def the_read(w, who):
    got = (w.inbox.get("read") or {}).get(who)
    if got is None:
        raise AssertionError(f"{who} did not read the inbox before this step")
    return got


# --- the Background


@given("drome is started with no notification channel")
def no_notification_channel(context):
    """No `--notify`, so that the base policy's channel is the inbox (FS-419), and no scheduling
    agent, so that a question no resolver takes goes to a person at once. environment.py starts
    area 4.6's drome so; one started otherwise is started again so, before it is given anything."""
    w = context.world
    if w.channel or w.with_channel or w.agent:
        w.reconfigure(channel=False, agent=None, expiry=w.with_expiry)


@given('a job "{job:Name}" with the nodes "{a:Name}" and "{b:Name}" under a policy naming no '
       'channel, whose approvers are "{p1:Name}" and "{p2:Name}"')
def job_under_inbox(context, job, a, b, p1, p2):
    """`a`, the node a scenario blocks, is an agent on the Background's "tm"; `b` is a program node
    that hands over an output and ends. The policy declares no `notify` and QUESTIONS, as area
    4.2's does."""
    w = context.world
    people = [p for p in (p1, p2) if p in answerers.USERS and p != SCHEDULING_AGENT]
    if people != [p1, p2]:
        raise AssertionError(f"the test persons are {PERSON_1} and {PERSON_2}, not {p1} and {p2}")
    w.job_name, w.node_name = job, a
    w.node = {}
    w.qa = {"questions": {}, "subject": None}
    w.extra_nodes[b] = {}
    w.program(b)
    policy = w.policy_of(job)
    policy.update({"approvers": [p1, p2], "questions": dict(QUESTIONS), "notify": None})


# --- BS-352: admitted, notifying through the inbox


@then('its admission records the notification channel "{ch:Name}"')
def admission_records_channel(context, ch):
    """The job's `admitted` record gives `notify` (ARCHITECTURE.md, "The channel")."""
    w = context.world
    if not w.job_id:
        raise AssertionError(f"{w.job_name} was not admitted, so no admission of it records a channel")
    admitted = w.log().kind("admitted")
    if not admitted:
        raise AssertionError(f"the log of {w.job_name} holds no admitted record")
    got = admitted[0]["body"].get("notify")
    assert got == ch, (f"the admitted record of {w.job_name} gives the channel {got!r}, not {ch!r}: "
                       f"{admitted[0]['body']}")


# --- BS-353: an offer is an entry


@given('"{node:Name}" blocks with a question holding marker "{m:Name}"')
def blocks_marked(context, node, m):
    w = context.world
    blocks_underspecified(w, node, f"{WHY} {w.marker(m)}")
    w.qa["marker"] = m
    later(w, node)


@then('the inbox holds exactly {n:d} entry for that offer, naming "{job:Name}", "{node:Name}" and '
      'the question')
@then('the inbox holds exactly {n:d} entries for that offer, naming "{job:Name}", "{node:Name}" and '
      'the question')
def entries_for_offer(context, n, job, node):
    """As the person it was offered to reads it: the entries of the question, each of that offer
    as its `notified` record names it, giving the job's id as drome recorded it, the node, the
    question and where it waits."""
    w = context.world
    of_job(w, job)
    q = the_question(w)
    offer = the_offer(w, q)
    who = offer["to"][0]
    got = inbox.read(w, who)
    mine = inbox.entries_for(got, q)
    oid = offer["record"]["body"].get("offer")
    others = [e.get("offer") for e in mine if e.get("offer") != oid]
    assert len(mine) == n and not others, (
        f"the inbox gives {who} {len(mine)} entries of {q}, not {n} of the offer {oid!r}: {mine}")
    want = {"job": w.job_id, "node": node, "question": q, "where": inbox.where(w.job_id, q)}
    for e in mine:
        wrong = {k: e.get(k) for k, v in want.items() if e.get(k) != v}
        assert not wrong, f"the entry of {q} gives {wrong}, not {want}"


@then("no notification call is recorded for that offer")
def no_call_for_offer(context):
    """The question was offered to a person, and the log holds no intent of drome's own — one
    with no attempt — whose arguments name it: no call to any Tool for the offer (FS-420)."""
    w = context.world
    q = the_question(w)
    log = w.log()
    if not [o for o in offers(log, q) if o["body"].get("to") == "person"]:
        raise AssertionError(f"{q} was never offered to a person, so no call for that offer shows "
                             "nothing")
    calls = []
    for r in log.intents():
        if r["body"].get("attempt"):
            continue
        args = w.artifact_json(r["body"]["arguments"]) if r["body"].get("arguments") else {}
        if isinstance(args, dict) and args.get("question") == q:
            calls.append((r["body"].get("target"), r["body"].get("call")))
    assert not calls, f"drome made calls for the offer of {q}: {calls}"


# --- BS-354: who reads which entries


@given('"{node:Name}" blocks with a question that "{p1:Name}" and "{p2:Name}" may answer, which is '
       'offered to a person')
def blocks_for_both(context, node, p1, p2):
    """The job is admitted and waited for until the offer is recorded in the inbox, before the next
    Given submits anything, so that this question's entry comes first."""
    w = context.world
    approvers_are(w, p1, p2)
    since = time.monotonic()
    blocks_underspecified(w, node)
    w.flush_givens()
    q = wait_blocked(w, node)
    offered_in_inbox(w, q, [p1, p2], since=since)
    blocked_questions(w)[node] = q


def second_job(w, job, p, node):
    """BS-354's second job and its policy: `node`, a program that blocks through drome_fail and
    is granted REPORTER, as every program node is, under a policy naming `p` alone as approver,
    QUESTIONS, and no channel."""
    policy = {"apiVersion": "drome/v0", "kind": "Policy",
              "metadata": {"name": f"policy-{job}", "version": 1},
              "spec": {"approvers": [p], "questions": dict(QUESTIONS)}}
    spec = {"program": {"image": w.program_image(),
                        "script": blocks_until_answered(node, f"ANSWERED-{programs.nonce()}")},
            "tools": [REPORTER]}
    return policy, w.job_doc(job, [(node, spec)], policy=policy["metadata"]["name"])


@given('then a job "{job:Name}", whose policy names "{p:Name}" alone as approver, has its node '
       '"{node:Name}" block with a question, which is offered to a person')
def second_job_blocks(context, job, p, node):
    """A job of the test's own beside the scenario's (ARCHITECTURE.md, "drome's API, from area
    4.6", "For the test session"): its one node a program that ends through drome_fail, class
    underspecified, which blocks it with a question, under a policy of its own naming `p` alone
    as approver and no channel. Submitted once every offer before it is recorded, and waited for
    until its own offer is recorded in the inbox."""
    w = context.world
    if p not in answerers.USERS or p == SCHEDULING_AGENT:
        raise AssertionError(f"the test persons are {PERSON_1} and {PERSON_2}, not {p}")
    if node in [w.node_name, *w.extra_nodes]:
        raise AssertionError(f"{node} already names a node of {w.job_name}")
    w.flush_givens()
    w.ensure_reporter()
    policy, doc = second_job(w, job, p, node)
    w.apply([policy])
    since = time.monotonic()
    got = w.apply([doc])[0]
    jid = got.get("job")
    if not jid:
        raise AssertionError(f"apply() admitted {job} and gave no id under \"job\": {got}")
    w.helper_jobs.append(jid)
    w.inbox.setdefault("jobs", {})[job] = jid

    def log():
        return Log(w.api.view(job=jid, show="log")["records"])

    def raised():
        found = [r["body"]["question"] for r in log().kind("question", node=node)]
        return found[0] if found else None
    q = w.wait_for(f"{node} of {job} blocked on a question", raised)
    offered_in_inbox(w, q, [p], since=since, log=log)
    blocked_questions(w)[node] = q


@when('"{a:Name}" and "{b:Name}" each read the inbox, and "{a2:Name}" reads it again after the '
      'first entry')
def read_and_again(context, a, b, a2):
    """`a` reads, `b` reads, then `a` again, after the `seq` of the first entry it was given."""
    w = context.world
    if a2 != a:
        raise AssertionError(f"the step has {a} read again, and names {a2}")
    first = inbox.read(w, a)
    w.inbox["read"] = {a: first, b: inbox.read(w, b)}
    w.inbox["again"] = (a, inbox.read(w, a, after=first["items"][0]["seq"])
                        if first["items"] else None)


def question_of(w, node):
    got = blocked_questions(w).get(node)
    if not got:
        raise AssertionError(f"{node} was not said to block with a question")
    return got


@then('"{a:Name}" gets the entries of both questions, and "{b:Name}" that of "{node:Name}" only')
def gets_entries(context, a, b, node):
    w = context.world
    both = sorted(blocked_questions(w).values())
    got_a = inbox.questions_in(the_read(w, a))
    got_b = inbox.questions_in(the_read(w, b))
    q = question_of(w, node)
    assert sorted(got_a) == both, f"the inbox gives {a} the entries of {got_a}, not of {both}"
    assert got_b == [q], f"the inbox gives {b} the entries of {got_b}, not of {q} alone"


@then('the second read of "{a:Name}" gets the entry of "{node:Name}" only')
def second_read(context, a, node):
    w = context.world
    who, again = w.inbox.get("again") or (None, None)
    if who != a:
        raise AssertionError(f"{a} did not read the inbox again before this step")
    if again is None:
        raise AssertionError(f"the first read of {a} gave no entry, so there was none to read after")
    q = question_of(w, node)
    got = inbox.questions_in(again)
    assert got == [q], f"the second read of {a} gives the entries of {got}, not of {q} alone"


@then("every read says an entry is pending")
def every_read_pending(context):
    w = context.world
    reads = [(who, a) for who, a in (w.inbox.get("read") or {}).items()]
    who, again = w.inbox.get("again") or (None, None)
    if again is not None:
        reads.append((f"{who}, again", again))
    if not reads:
        raise AssertionError("nobody read the inbox before this step")
    not_pending = [who for who, a in reads if a.get("pending") is not True]
    assert not not_pending, f"the reads of {', '.join(not_pending)} say no entry is pending"


# --- BS-355, BS-357: an entry while its question is open, and a wait for one


@given('"{node:Name}" blocks with a question that is offered to "{who:Name}"')
@when('"{node:Name}" blocks with a question that is offered to "{who:Name}"')
def blocks_and_offered(context, node, who):
    """`node` declares its own deadline, DEADLINE, and fails if nobody answers, so that a scenario
    can pass it on the test clock (area 4.3); the job is admitted, if it is not yet, and waited
    for until the offer is recorded in the inbox, noting when it was. A scenario with no
    Background of area 4.6 (BS-416) gets its job here (job_offering_owner)."""
    w = context.world
    if w.job_name is None:
        job_offering_owner(w, node, who)
    approvers_are(w, who)
    since = time.monotonic()
    declares_expiry(w, node, "fail the node")
    blocks_underspecified(w, node)
    w.flush_givens()
    q = wait_blocked(w, node)
    offered_in_inbox(w, q, [who], since=since)


def job_offering_owner(w, node, who):
    """Area 9.3's BS-416, whose Background is area 9.3's: the job "j1" is `node` alone, an agent on
    the test model that Background registered, under a policy naming no channel whose approver is
    the owner ("For the test session": area 4.6's step, the job's policy naming the owner as
    approver); drome is started again, as area 4.6's is, with no channel and no scheduling agent,
    so that the question is offered to the owner through the inbox."""
    if who != OWNER:
        raise AssertionError(f"a job of this step's own offers its question to {OWNER}, not {who}")
    if w.channel or w.with_channel or w.agent:
        w.reconfigure(channel=False, agent=None, expiry=w.with_expiry)
    w.job_name, w.node_name = "j1", node
    w.node = {}
    w.qa = {"questions": {}, "subject": None}
    w.policy_of("j1").update({"approvers": [w.me()], "questions": dict(QUESTIONS), "notify": None})


@given('"{who:Name}" reads the inbox, which holds its entry')
def reads_its_entry(context, who):
    w = context.world
    q = the_question(w)
    got = inbox.read(w, who)
    if not inbox.entries_for(got, q):
        raise AssertionError(f"the inbox gives {who} no entry of {q}: {got}")


@when('"{who:Name}" answers the question')
def answers_the_question(context, who):
    """Through answer(), as `who`; then until the answer is recorded. "owner" is the tests' own
    user (World.me), who answers through the tests' own client (BS-535). In areas 2.6 and 2.7, the
    question a contract failure raises (support/outputs.py, answers_question)."""
    w = context.world
    if w.outs.get("agents"):
        return outputs.answers_question(w, who)
    w.flush_givens()
    q = the_question(w)
    if who == "owner":
        w.api.answer(w.job_id, q, "The repository is drome.")
    else:
        answerers.ok(w.drome.socket, who, "answer", w.job_id, q, "The repository is drome.")
    w.wait_for(f"the answer of {who} to {q} recorded", lambda: answers_to(w.log(), q))


@then('"{who:Name}" reads the inbox, which holds no entry and says none is pending')
def reads_no_entry(context, who):
    w = context.world
    got = inbox.read(w, who)
    assert not got["items"] and got["pending"] is False, (
        f"the inbox gives {who} {got}, once the question {w.qa.get('subject')} blocked on has ended")


# --- BS-356: what an entry carries


@given('the question is offered to "{a:Name}" and "{b:Name}"')
def offered_to_both(context, a, b):
    """To a person, both being the policy's approvers, and recorded in the inbox."""
    w = context.world
    approvers_are(w, a, b)
    w.flush_givens()
    offered_in_inbox(w, the_question(w), [a, b])


@when('"{a:Name}" and "{b:Name}" each read the inbox')
def each_read(context, a, b):
    w = context.world
    w.flush_givens()
    w.inbox["read"] = {a: inbox.read(w, a), b: inbox.read(w, b)}


def entry_read_by(w, who):
    q = the_question(w)
    got = inbox.entries_for(the_read(w, who), q)
    if len(got) != 1:
        raise AssertionError(f"the inbox gives {who} {len(got)} entries of {q}, not 1: {got}")
    return got[0]


@then('the entry "{who:Name}" reads holds "{m:Name}"')
def entry_holds(context, who, m):
    """The entry in full (FS-423), the marker in what it says is needed or why."""
    w = context.world
    e = entry_read_by(w, who)
    missing = [k for k in inbox.FULL if k not in e]
    assert not missing, f"the entry {who} reads lacks {', '.join(missing)}: {e}"
    assert w.marker(m) in inbox.text_of(e), f"the entry {who} reads does not hold {m}: {e}"


@then('the entry "{who:Name}" reads names where in drome the question waits and does not contain '
      '"{m:Name}"')
def entry_cut(context, who, m):
    """It names the job, the question and where it waits, and nothing of it holds the marker,
    which the question itself holds (FS-423)."""
    w = context.world
    q = the_question(w)
    e = entry_read_by(w, who)
    want = {"job": w.job_id, "question": q, "where": inbox.where(w.job_id, q)}
    wrong = {k: e.get(k) for k, v in want.items() if e.get(k) != v}
    assert not wrong, f"the entry {who} reads gives {wrong}, not {want}"
    value = w.marker(m)
    held = question_record(w, q)
    if value not in json.dumps([held["body"], written(w.api, held)], ensure_ascii=False):
        raise AssertionError(f"the question {q} does not hold {m}, so its absence from the entry "
                             "shows nothing")
    assert value not in inbox.text_of(e), f"the entry {who} reads contains {m}: {e}"


# --- BS-357: a wait


@given('"{who:Name}" waits on the inbox after its last entry, for {seconds:d} seconds')
def waits_on_inbox(context, who, seconds):
    """After the `seq` of the last entry the inbox now gives `who`, or after none if it gives
    none; the wait is made in a thread of its own (support/inbox.py), and given a second to reach
    drome before anything else happens."""
    w = context.world
    got = inbox.read(w, who)
    after = max((e["seq"] for e in got["items"]), default=None)
    w.inbox["wait"] = inbox.Wait(w, who, after, seconds)
    time.sleep(1)


@when("nothing is offered")
def nothing_offered(context):
    """The Background's job is not even submitted."""


def the_wait(w):
    got = w.inbox.get("wait")
    if not got:
        raise AssertionError("nobody waited on the inbox before this step")
    return got.outcome()


@then('the wait ends within {n:d} seconds of the offer, with its entry')
def wait_ends_with_entry(context, n):
    """The wait was made before the offer, ended after it was recorded and at most `n` seconds
    after the first look that found it, on the monotonic clock, and gave its entry."""
    w = context.world
    q = the_question(w)
    offer = the_offer(w, q)
    got = the_wait(w)
    if offer["after"] is None or got["started"] >= offer["after"]:
        raise AssertionError(f"the wait began at {got['started']}, not before the offer of {q} "
                             f"(after {offer['after']}), so it shows nothing")
    ended = got["ended"]
    assert ended > offer["after"], (
        f"the wait ended {offer['after'] - ended:.1f} s before the offer of {q} was recorded")
    assert ended <= offer["by"] + n, (
        f"the wait ended {ended - offer['by']:.1f} s after the offer of {q}, not within {n} s")
    found = inbox.entries_for(got["answer"], q)
    assert found, f"the wait gave {got['answer']}, without the entry of {q}"


@then('the wait ends after at least {n:d} seconds, with no entry')
def wait_ends_empty(context, n):
    w = context.world
    got = the_wait(w)
    took = got["ended"] - got["started"]
    assert took >= n, f"the wait ended after {took:.1f} s, not at least {n}"
    assert not got["answer"]["items"], f"the wait gave entries: {got['answer']['items']}"


# --- BS-358: the reserved name


@when('the tool "{tool:Name}" of class "{cls:Name}" is registered')
def when_tool_registered(context, tool, cls):
    """Its answer kept, whatever the outcome, for the Then to judge."""
    w = context.world
    w.add_tool(tool, cls, register=False)
    w.submit([w.tool_manifest(tool)])


@then('the registration is refused, the reason naming the name "{name:Name}" as reserved')
def refused_as_reserved(context, name):
    """Refused, with a reason that names `name` and says it is reserved, as `reserved-name`
    does (ARCHITECTURE.md, "The channel")."""
    w = context.world
    o = (w.answer or [{}])[-1]
    reasons = o.get("reasons") or []
    assert o.get("outcome") == "refused" and reasons, (
        f"drome answered the registration of {o.get('name')} {o.get('outcome')!r}, with the reasons "
        f"{reasons!r}; the scenario expects it refused, with a reason")
    text = json.dumps(reasons, ensure_ascii=False)
    assert name in text and "reserved" in text, (
        f"drome refused {o.get('name')} with the reasons {reasons!r}, which do not name {name} as "
        "reserved")


# --- BS-369: a cancelled job's questions are closed


@then('an answer to the question of "{node:Name}" is refused "{error:Name}", and nothing is appended')
def answer_refused_with(context, node, error):
    """"person-1", who answers such a question while it is open, answers it through answer(); drome
    refuses it 409 with `error` and the job log is as long as it was (ARCHITECTURE.md,
    "Cancellation (#129)"; "A job's end closes its questions (#146)": the code is how the job
    ended)."""
    w = context.world
    q = qa(w).get(node)
    if not q:
        raise AssertionError(f"the question of {node} was never found")
    before = w.log().records
    got = answerers.call(w.drome.socket, PERSON_1, "answer", w.job_id, q, "The answer is late.")
    after = w.log().records
    r = got.get("refused")
    assert r, f"drome accepted {PERSON_1}'s answer to {q}, of {w.job_name}, which has ended: {got.get('ok')!r}"
    assert (r.get("status"), r.get("error")) == (409, error), (
        f"the answer to {q} was refused {r.get('status')} {r.get('error')!r}, "
        f"{r.get('reasons')!r}; the scenario expects 409 {error!r}")
    added = after[len(before):]
    assert not added, (f"the answer to {q} was refused, and the log gained "
                       f"{[(x.get('seq'), x.get('kind')) for x in added]}")


# --- BS-393: a job's end closes its open questions, however it ends (#146)
#
# The result of j1 is the chain's last node, so that n1's question is off the result's path
# ("drome's API, for issues #146, #147 and #148", "For the test session"). The chain's first node
# waits at its first step (support/producers.py, "gate") until the ending lets it go, so that
# the job neither ends before n1 is blocked nor is discharged by a chain that ran on: it is
# abandoned at a deadline it declares, fails when the chain's first node fails (test/steps/
# budget.py, chain_node_fails), or is discharged when the chain runs on and its last node's
# output passes the job's contract, the least contract every job declares (World.job_doc).

DEADLINE_ENDING = 60  # the deadline j1 declares when it is to be abandoned at it: below its
                      # questions' deadline, so that the question does not expire first


def chain_end(w, job, node):
    of_job(w, job)
    chain = w.qa.get("chain") or []
    if node not in chain:
        raise AssertionError(f"{node} is not a node of the independent chain {chain}")
    return chain


@given('the result of "{job:Name}" is "{node:Name}"')
def result_is(context, job, node):
    w = context.world
    chain = chain_end(w, job, node)
    w.result = node
    first = chain[0]
    w.producers.setdefault(first, {})["gate"] = True
    produce(w, first)
    w.ensure_reporter().control("hold", {"match": {"report": "gate", "node": first}})
    w.qa["held chain"] = first


def ended(w, kind):
    """The job's one record of `kind` (`abandoned`, `failed`, `discharged`), or of any of the kinds
    of a tuple, once drome has appended it; then until nothing more happens. If it never is, what
    the job holds instead."""
    kinds = kind if isinstance(kind, tuple) else (kind,)
    try:
        w.wait_for(f"{w.job_name} recorded {' or '.join(kinds)}",
                   lambda: [r for k in kinds for r in w.log().kind(k)], SETTLE_WAIT)
    except AssertionError as e:
        nodes = {n: (i.get("state"), i.get("outcome"))
                 for n, i in ((w.job() or {}).get("nodes") or {}).items()}
        ends = [r["kind"] for r in w.log().records
                if r.get("kind") in ("abandoned", "failed", "discharged", "cancelled", "acceptance")]
        raise AssertionError(f"{e}; its nodes are {nodes}, and its log records "
                             f"{ends or 'no end'}") from None
    w.settle()


@when('the deadline of "{job:Name}" passes on the test clock')
def deadline_passes(context, job):
    """j1 declares DEADLINE_ENDING seconds, before it is admitted; once every Given has run, the
    test clock is moved past it. Then until the job is abandoned, or, whose result was accepted
    before, discharged (area 5.16, FS-507): the Then steps say which."""
    w = context.world
    of_job(w, job)
    if w.job_id:
        raise AssertionError(f"{job} was admitted before its deadline could be declared")
    w.budget["deadlineSeconds"] = DEADLINE_ENDING
    w.flush_givens()
    w.ensure_applied()
    clock.advance(w, DEADLINE_ENDING + 1)
    ended(w, ("abandoned", "discharged"))


@when('"{node:Name}" publishes a result that passes the acceptance contract of "{job:Name}"')
def publishes_passing_result(context, node, job):
    """Once every Given has run, the chain is let go: its last node publishes, and its output
    passes the least contract. The harness holds every job's decision in this area
    (World.hold_decisions): once the node has published, the decision is let run on it."""
    w = context.world
    chain_end(w, job, node)
    if w.result != node:
        raise AssertionError(f"the result of {job} is {w.result}, not {node}")
    w.flush_givens()
    w.ensure_applied()
    if not w.qa.get("held chain"):
        raise AssertionError(f"the chain of {job} was not held, so it may have run on already")
    w.doubles[REPORTER].control("release")
    w.wait_for(f"{node} published", lambda: w.log().kind("publication", node=node), SETTLE_WAIT)
    if w.job_name in w.held_jobs:
        w.hold_acceptance(w.job_name, release=True)
        w.held_jobs.discard(w.job_name)
    ended(w, "discharged")


# --- BS-416: the CLI answers a question (area 9.3)
#
# "Answers it through the CLI" runs `drome --socket <socket> answer <job> <question> <answer>
# --note <text>` as the owner (support/outside.py, cli), the answer a text holding the marker;
# "answers it again" runs the same command once more. "The CLI exits n" is its exit status, and
# "printing the refusal" the code in its standard output (ARCHITECTURE.md, "drome's API, from area
# 9.3", "For the test session").


def cli_answered(w):
    got = w.qa.get("cli")
    if got is None:
        raise AssertionError("the question was not answered through the CLI before this step")
    return got


def next_attempt_first(w, node):
    """The first request the test model received of `node`'s second attempt, or None yet."""
    started = w.log().attempts_of(node)
    if len(started) < 2:
        return None
    second = started[1].get("attempt")
    mine = [e for e in w.doubles[w.model()].received() if (e.get("body") or {}).get("user") == second]
    return min(mine, key=lambda e: e.get("n", 0)) if mine else None


def cli_answer(w, args):
    from support import joins as jn
    from support import outside as oa
    got = oa.cli(w, OWNER, *args)
    got["built"] = jn.not_built(w)
    w.qa.setdefault("cli answers", []).append(got)
    w.qa["cli"] = got
    return got


@when('"{who:Name}" answers it through the CLI with marker "{m:Name}" and the note "{note:Name}"')
def answers_through_cli(context, who, m, note):
    """Once drome has taken it, until the answer is recorded and the node's next attempt has sent
    its first request; one that does not come is left to the Then steps."""
    w = context.world
    if who != OWNER:
        raise AssertionError(f"the step is about {OWNER}, not {who}")
    w.flush_givens()
    q = the_question(w)
    args = [renamed.name("answer"), w.job_id, q, f"The answer is {w.marker(m)}.", "--note", note]
    w.qa["cli args"] = args
    got = cli_answer(w, args)
    if got["status"] == 0:
        try:
            w.wait_for(f"the answer to {q} recorded, and the next attempt of {w.qa['subject']} asking "
                       f"{w.model()}", lambda: answers_to(w.log(), q) and next_attempt_first(w, w.qa["subject"]),
                       SETTLE_WAIT)
        except AssertionError:
            pass


@when('"{who:Name}" answers it again through the CLI')
def answers_again_through_cli(context, who):
    w = context.world
    if who != OWNER:
        raise AssertionError(f"the step is about {OWNER}, not {who}")
    args = w.qa.get("cli args")
    if not args:
        raise AssertionError("the question was not answered through the CLI before this step")
    cli_answer(w, args)


def exit_problems(got, status):
    if got["status"] == status:
        return []
    return [f"{got['built']}`drome answer` exited {got['status']}, not {status}; it printed "
            f"{got['stdout'][-300:]!r} and {got['stderr'].strip()[-300:]!r}"]


@then("the CLI exits {status:d}")
def cli_exits(context, status):
    problems = exit_problems(cli_answered(context.world), status)
    assert not problems, problems[0]


@then('the CLI exits {status:d}, printing the refusal "{code:Name}"')
def cli_exits_refused(context, status, code):
    got = cli_answered(context.world)
    problems = exit_problems(got, status)
    if code not in got["stdout"]:
        problems.append(f"its standard output {got['stdout'][-300:]!r} does not hold {code!r}")
    assert not problems, "; ".join(problems)


@then('the answer is recorded as given by "{who:Name}", with the note "{note:Name}"')
def answer_recorded_by(context, who, note):
    """The question's one `answer` record: by the person who is the owner, its note as written
    (FS-218)."""
    w = context.world
    if who != OWNER:
        raise AssertionError(f"the step is about {OWNER}, not {who}")
    q = the_question(w)
    got = answers_to(w.log(), q)
    assert len(got) == 1, (f"the question {q} has {len(got)} answer records, not one"
                           f"{'' if got else '; ' + exit_or_none(w)}")
    by = got[0]["body"].get("by") or {}
    problems = []
    if (by.get("kind"), by.get("identity")) != ("person", w.me()):
        problems.append(f"it is by {by}, not the person {w.me()}")
    held = written(w.api, got[0]).get("note")
    if held != note:
        problems.append(f"its note is {held!r}, not {note!r}")
    assert not problems, f"the answer to {q}: " + "; ".join(problems)


def exit_or_none(w):
    """What the CLI's answer said, for a failure finding no answer recorded."""
    got = w.qa.get("cli")
    if got is None:
        return "it was not answered through the CLI"
    problems = exit_problems(got, 0)
    return problems[0] if problems else "the CLI exited 0"


@then('the first request of the next attempt of "{node:Name}" carries marker "{m:Name}"')
def next_attempt_carries(context, node, m):
    w = context.world
    first = next_attempt_first(w, node)
    if first is None:
        raise AssertionError(f"{w.model()} received no request of a next attempt of {node}: the log "
                             f"records the attempts {[a.get('attempt') for a in w.log().attempts_of(node)]}")
    assert w.marker(m).encode() in ctx_raw(first), (
        f"request {first.get('n')}, the first of the next attempt of {node}, does not carry {m}")


def ctx_raw(entry):
    from support import context as ctx
    return ctx.raw(entry)


# --- area 4.7: a failure, its question and its answer (FS-502 to FS-504)
#
# ARCHITECTURE.md, "drome's API, from area 4.7". Area 4.7's Background is area 1.9's, a job of one
# node, whose policy names no approver: "answers its question" is area 4.2's, whose Background
# names "person-1" an approver, so the person who answers is named one before the job is
# admitted. Area 4.7's drome is started with no channel, as area 4.6's is (environment.py), so
# that every offer to a person is an entry in the inbox. The question's node blocks on its second
# attempt, an escalation that began after a1 failed.

FIRST_JOB, FIRST_NODE = "j2", "f1"  # BS-456's job whose only node blocks on its first attempt
ANSWER_TEXT = "The repository is drome."


def answerer(w, who):
    """`who` among the job's approvers, added before the job is admitted."""
    if who not in (PERSON_1, PERSON_2):
        raise AssertionError(f"the test persons are {PERSON_1} and {PERSON_2}, not {who}")
    approvers = w.policy_of(w.job_name).setdefault("approvers", [])
    if who in approvers:
        return
    if w.job_id:
        raise AssertionError(f"{who} is not an approver of {w.job_name}, admitted before this step")
    approvers.append(who)


@given('"{who:Name}" is an approver of "{job:Name}"')
def is_an_approver(context, who, job):
    w = context.world
    of_job(w, job)
    answerer(w, who)


def blocked_after_failure(w, node):
    """The job is admitted and runs until `node` is blocked on a question, offered to a person;
    the question is noted as `node`'s. It must have been raised by an attempt after the first,
    which handed over an output if a Given said it emits one, so that a failure came before it."""
    of_n1(w, node)
    w.qa["subject"] = node
    w.flush_givens()
    if w.before_run:
        w.before_run()
    q = wait_blocked(w, node)
    log = w.log()
    first = w.attempt_id("a1") if "a1" in w.attempt_aliases else None
    raised = question_record(w, q, log)["body"].get("attempt")
    if first and raised == first:
        raise AssertionError(f"the scenario cannot be set up: {node} blocked on {q}, raised by its "
                             f"first attempt {first}, not by one after its failure")
    emits = getattr(w, "emits_on", None)
    if emits and not log.kind("emitted", attempt=w.attempt_id(emits)):
        raise AssertionError(f"{emits} ({w.attempt_id(emits)}) handed over no output, so no check "
                             "failed it")
    to_person(w, q)
    return q


def answer_attempts(w, node):
    """The attempts of `node` an answer started, in order: `recovery.kind` `answer`."""
    return [a.get("attempt") for a in w.log().attempts_of(node)
            if (a.get("recovery") or {}).get("kind") == "answer"]


def the_answer_attempt(w, node):
    got = answer_attempts(w, node)
    if not got:
        started = [(a.get("attempt"), (a.get("recovery") or {}).get("kind"))
                   for a in w.log().attempts_of(node)]
        raise AssertionError(f"no attempt of {node} was started by the answer: the log records "
                             f"(attempt, recovery) {started}")
    return got[0]


@when('"{node:Name}" runs until it is blocked, and "{who:Name}" answers its question with marker '
      '"{m:Name}"')
def blocked_and_answered_with_marker(context, node, who, m):
    """As area 4.2's "answers it with marker"; the attempt the answer starts is noted."""
    w = context.world
    answerer(w, who)
    blocked_after_failure(w, node)
    answers_with_marker(context, who, m)
    w.answer_attempt = the_answer_attempt(w, node)


@when('"{node:Name}" runs until it is blocked, and "{who:Name}" reads the inbox')
def blocked_and_inbox_read(context, node, who):
    """Once the question's offer to a person is recorded in the inbox, `who` reads it."""
    w = context.world
    approvers_are(w, who)
    since = time.monotonic()
    q = blocked_after_failure(w, node)
    offered_in_inbox(w, q, [who], since=since)
    w.inbox["read"] = {who: inbox.read(w, who)}
    w.inbox["reader"] = who


@when('"{node:Name}" runs until it is blocked, "{who:Name}" answers its question, and drome starts '
      'the attempt after the answer\'s')
def blocked_answered_and_next(context, node, who):
    """Answered through answer(), as `who`; then until the attempt the answer starts, and the one
    after it, have started, and nothing more happens. That later one is the attempt the Then
    steps name."""
    w = context.world
    answerer(w, who)
    blocked_after_failure(w, node)
    answerers.ok(w.drome.socket, who, "answer", w.job_id, the_question(w), ANSWER_TEXT)
    w.answer_attempt = w.wait_for(f"the attempt of {node} the answer starts",
                                  lambda: (answer_attempts(w, node) or [None])[0])

    def after():
        ids = [a.get("attempt") for a in w.log().attempts_of(node)]
        i = ids.index(w.answer_attempt)
        return ids[i + 1] if len(ids) > i + 1 else None
    w.that_attempt = w.wait_for(f"an attempt of {node} after {w.answer_attempt}", after)
    w.settle()


def reader(w):
    who = w.inbox.get("reader")
    if not who:
        raise AssertionError("nobody read the inbox before this step")
    return who


def entry_of(w, who, got, q):
    found = inbox.entries_for(got, q)
    if not found:
        raise AssertionError(f"the inbox gives {who} no entry of {q}: {got}")
    return found[-1]


@then('the entry of the question of "{node:Name}" names the failure of "{attempt:Name}", with the '
      'class "{cls:Name}" and marker "{m:Name}"')
def entry_names_failure(context, node, attempt, cls, m):
    """FS-503: the entry's `failure`, `{"attempt", "class", "reason", "checkWrote"}`."""
    w = context.world
    who = reader(w)
    q = qa(w).get(node)
    if not q:
        raise AssertionError(f"{node} was not found blocked on a question before this step")
    entry = entry_of(w, who, the_read(w, who), q)
    if "failure" not in entry:
        raise AssertionError(f"the entry of {q} has no failure: {inbox.text_of(entry)[:800]}")
    f = entry["failure"]
    if not isinstance(f, dict):
        raise AssertionError(f"the entry of {q} names no failure: its failure is {f!r}")
    a = w.attempt_id(attempt)
    problems = []
    if f.get("attempt") != a:
        problems.append(f"its attempt is {f.get('attempt')!r}, not {attempt} ({a})")
    if f.get("class") != cls:
        problems.append(f"its class is {f.get('class')!r}, not {cls}")
    if not isinstance(f.get("reason"), str) or not f["reason"]:
        problems.append(f"its reason is {f.get('reason')!r}")
    wrote = f.get("checkWrote")
    if not isinstance(wrote, str) or w.marker(m) not in wrote:
        problems.append(f"its checkWrote, {str(wrote)[:300]!r}, does not hold {m}")
    assert not problems, f"the failure the entry of {q} names: " + "; ".join(problems)


@then("the entry of a question a job's first attempt raises names no failure")
def first_attempt_entry(context):
    """ARCHITECTURE.md, "drome's API, from area 4.7", "For the test session": a second job of the
    scenario, FIRST_JOB, whose only node, a program, blocks on its first attempt through
    drome_fail, class underspecified, under a policy naming the inbox's reader alone as its
    approver, as BS-354's second job does (area 4.6). The reader reads the inbox again; that
    question's entry has `failure` null."""
    w = context.world
    who = reader(w)
    second_job_blocks(context, FIRST_JOB, who, FIRST_NODE)
    q = question_of(w, FIRST_NODE)
    entry = entry_of(w, who, inbox.read(w, who), q)
    assert "failure" in entry, f"the entry of {q} has no failure: {inbox.text_of(entry)[:800]}"
    assert entry["failure"] is None, (f"the entry of {q}, raised by the first attempt of "
                                      f"{FIRST_JOB}, names the failure {entry['failure']!r}")


# --- BS-668: a re-application closes a cancelled node's questions (FS-436, issue #279)


def readers_of(w, node):
    """Every node of the job that reads `node`, directly or through another."""
    out, changed = {node}, True
    while changed:
        changed = False
        for name, srcs in w.inputs.items():
            if name not in out and any(s in out for s in srcs or []):
                out.add(name)
                changed = True
    return out - {node}


@when('"{job:Name}" is re-applied without "{node:Name}"')
def reapplied_without(context, job, node):
    """The job's declaration less `node` and the nodes that read it, which could not be without
    it, applied again by the owner; drome's answer kept."""
    from support import reapply as rp
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario's job is {w.job_name}, not {job}")
    w.flush_givens()
    w.ensure_applied()
    dropped = {node} | readers_of(w, node)
    manifest = w.job_manifest()
    manifest["spec"]["nodes"] = [n for n in manifest["spec"]["nodes"] if n["name"] not in dropped]
    if manifest["spec"].get("result") in dropped:
        kept = [n["name"] for n in manifest["spec"]["nodes"]]
        manifest["spec"]["result"] = kept[-1]
    w.qa["reapplied"] = rp.answer(w, [manifest])
    w.qa["dropped"] = sorted(dropped)


@then('the re-application answers "{outcome:Name}", with "{node:Name}" cancelled')
def reapplication_answers(context, outcome, node):
    w = context.world
    got = w.qa.get("reapplied")
    if got is None:
        raise AssertionError("no re-application was made before this step")
    assert got.get("outcome") == outcome, (f"drome answered the re-application {got.get('outcome')!r}, "
                                           f"{got.get('reasons')!r}, not {outcome}")
    cancelled = (got.get("changes") or {}).get("cancel") or (got.get("changes") or {}).get("cancelled") or []
    assert node in json.dumps(cancelled), f"the re-application cancels {cancelled!r}, not {node}"


@then('"{job:Name}" is still running')
def still_running(context, job):
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario's job is {w.job_name}, not {job}")
    got = w.job() or {}
    assert got.get("state") == "running", f"{job} is {got.get('state')!r}, outcome {got.get('outcome')!r}"


@then('the status of "{job:Name}" lists no open question of "{node:Name}"')
def status_no_open_of(context, job, node):
    w = context.world
    got = w.api.view(job=w.job_id, show="status") or {}
    listed = got.get("open")
    if not isinstance(listed, list):
        raise AssertionError(f"the status of {job} has no list of open questions: {got}")
    mine = [q for q in listed if node in json.dumps(q)]
    assert not mine, f"the status of {job} lists open questions of {node}: {mine}"


@then('an answer to the question of "{node:Name}" is refused "{error:Name}", naming the re-application, and '
      'nothing is appended')
def answer_refused_naming_reapply(context, node, error):
    w = context.world
    q = qa(w).get(node)
    if not q:
        raise AssertionError(f"the question of {node} was never found")
    reapplied = w.log().kind("reapplied")
    if not reapplied:
        raise AssertionError(f"the job log holds no reapplied record of {w.job_name}")
    seq = reapplied[-1]["seq"]
    before = w.log().records
    got = answerers.call(w.drome.socket, PERSON_1, "answer", w.job_id, q, "The answer is late.")
    after = w.log().records
    r = got.get("refused")
    assert r, f"drome accepted {PERSON_1}'s answer to {q}, of a node the re-application cancelled: {got.get('ok')!r}"
    assert (r.get("status"), r.get("error")) == (409, error), (
        f"the answer to {q} was refused {r.get('status')} {r.get('error')!r}, {r.get('reasons')!r}; the "
        f"scenario expects 409 {error!r}")
    said = json.dumps([r.get("reasons"), r.get("body")], default=str)
    assert str(seq) in said, (f"the refusal {said[:400]} does not name the re-application, the reapplied "
                              f"record {seq}")
    # The job is still running (n2 stays): what n2's chain appends meanwhile, an attempt's lease
    # renewed, a `node` record of another node's state, a `ready` record of n1's reader, is not
    # the answer's doing. Left out is only a record that names another node or another node's
    # attempt (in its body's `attempt` or its `claim`, `<attempt>/<generation>`) and nothing of
    # n1's; an `answer` record, or anything naming n1 or its attempts, is always counted.
    owner = Log(after).attempt_node()
    mine = {a for a, n in owner.items() if n == node}
    others = {a for a, n in owner.items() if n != node}

    def another_nodes(x):
        b = x.get("body") or {}
        if x.get("kind") == "answer":
            return False
        ids = {b.get("attempt"), (x.get("claim") or "").split("/")[0] or None} - {None}
        if ids & mine or b.get("node") == node:
            return False
        return bool(ids & others) or b.get("node") not in (None, node)

    added = [x for x in after[len(before):] if not another_nodes(x)]
    assert not added, f"the log gained {[(x.get('seq'), x.get('kind')) for x in added]}"
