# SPDX-License-Identifier: Apache-2.0
"""The budget across a job (BEHAVIOUR-SPECS.md, 5.4; ARCHITECTURE.md, "drome's API, from area 5.4"):
a job's budget and deadline bound all its nodes, a job out of budget or time is abandoned and
delivers its best sample, a job that can no longer produce its result fails and delivers nothing,
and within a range a declaration leaves open drome chooses, and records why.

The world is j1, whose first node is n1 (support/budget.py); a scenario gives it the nodes it needs.
What drome did is read from the job log: the `settlement` records' `costUsd` for the spend, the
`abandoned` and `failed` records for a stop, the `attempt-ended` records for what was cancelled with
it, the `acceptance` records for each result's checks, the `choice` records for a range; and the
delivery from view(job=job, show='result').

- **Spend** is what a test model costs, a price per response (support/budget.py, price()).
- **A deadline** is passed by moving the test clock, which the existing step of area 4.1 does; the
  job was admitted first, since a deadline runs from admission.
- **A job that fails** has an effect node whose approval "ta" denies, the one way a node fails with
  the class `policy` (FS-92, area 1.2), and an independent node held at the gate. In BS-508, whose
  branch beside it is blocked on an approval nobody gives, the node fails instead on a test model of
  its own whose server answers 404, which FS-92 classes `policy` too, as BS-393's does.
- **A node blocked on a question addressed to a person** (BS-507, BS-508) is an effect agent whose
  approval of `probe-acts` nobody gives, as area 5.16's is (support/after.py).
- **A range** is a width of a program node whose candidates a firstPass fuse reads, since a node of
  width above 1 is read only by its fuse (FS-176) and a job's result is never fanned out (FS-368).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import acceptance as ac  # noqa: E402
from support import after as af  # noqa: E402
from support import budget as bd  # noqa: E402
from support import growth as gr  # noqa: E402
from support import programs, types  # noqa: E402,F401
from support.records import written  # noqa: E402

COSTS = 0.30       # a response costs this share of the job's budget, so that no node's cap is reached first
FIRST_COST = 0.40  # what a response costs in BS-191: the third reaches the budget of 1 dollar, not the second
CAPS = 0.70        # each node's own cap, as a share of the job's budget: three of them exceed it, and no
                   # node reaches its own at the second response, the most it makes before the stop
STAGES = ("first", "second")  # the points of BS-189 at which every node waits for the others
WIDTH_MAX = 5
FIXED = 3
FUSE = "f1"
RESULT = "r"       # the node that reads both fuses of BS-193, the job's result
DEADLINE = 60
ACTS = "probe-acts"  # the acts tool whose approval nobody gives, in BS-507 and BS-508
STOP_WAIT = 90.0   # the longest the job is waited for to be stopped


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def stopped(w, kind):
    """The job's one stop record of `kind`, once drome has appended it; if it never does, what the
    log holds instead, and what it cost."""
    try:
        return w.wait_for(f"{w.job_name} recorded {kind}", lambda: w.log().kind(kind), STOP_WAIT)[0]
    except AssertionError as e:
        log = w.log()
        kinds = {}
        for r in log.records:
            kinds[r.get("kind")] = kinds.get(r.get("kind"), 0) + 1
        raise AssertionError(f"{e}; the log holds {kinds}, and its settlements cost "
                             f"{bd.spend_at(log):.4f} US dollars") from None


def approx(a, b):
    return abs(a - b) <= 1e-6


# --- BS-189: the job's budget bounds all its nodes


@given('"{job:Name}" has three nodes whose caps together exceed its budget of {usd:g} US dollars')
def three_nodes(context, job, usd):
    """n1, n2 and n3 each work until stopped, every response costing 30 % of the budget, each with a
    cap of 70 % of it: the three caps together are 210 %. The nodes are started apart, some 200 ms,
    and a response takes milliseconds, so left alone one node could make calls before another had
    made its first, or reach its own cap with the job below its budget. Each model therefore
    answers its first response only when the step releases the first stage, and its second only
    when the step releases the second: the job is run in lock step (lock_step()), so that all three
    have spent 30 % when the first of them spends again, and the budget is reached by a node that
    is at 60 % of its own cap of 70 %, whichever it is."""
    w = context.world
    of_job(w, job)
    w.budget["costCapUsd"] = usd
    w.spend["cap"] = usd
    models = (("n1", "tm-1"), ("n2", "tm-2"), ("n3", "tm-3"))
    for node, model in models:
        bd.keeps_working(w, node, model, usd * COSTS, usd * CAPS)
        steps = bd.distinct_calls(bd.reads_tool(w))
        for i, name in enumerate(STAGES):
            steps[i] = gr.wait(name, steps[i])
        if node == w.node_name:
            w.script = steps
        else:
            w.model_scripts[model] = {"steps": steps, "final": "done"}
    w.spend["nodes"] = ["n1", "n2", "n3"]
    w.spend["models"] = [m for _, m in models]
    w.during_run.append(lambda: lock_step(w))


def lock_step(w):
    """Run in lock step: once each model has received its first request, release the first stage;
    once each has received its second, which asks for a call after the first response was paid
    for, release the second."""
    models = w.spend["models"]
    for n, name in enumerate(STAGES, start=1):
        w.wait_for(f"every model of {w.job_name} to have received {n} request(s)",
                   lambda: all(w.doubles[m].count() >= n for m in models))
        for m in models:
            w.doubles[m].control("release", {"wait": name})


@then('no call is made once the spend of "{job:Name}" reaches {usd:g} US dollars, whichever node would '
      'make it')
def no_call_after_cap(context, job, usd):
    """The spend reached the cap, by a settlement of one node's call; and no record after it
    records a call's intent, an attempt starting, or a node that has not yet been recorded as
    started, whichever node it was."""
    w = context.world
    of_job(w, job)
    stopped(w, "abandoned")
    log = w.log()
    reached = bd.reached_at(log, usd)
    assert reached, (f"the settlements of {job} cost {bd.spend_at(log):.4f} US dollars in all; the "
                     f"scenario expects the spend to reach {usd}")
    after = [r for r in log.records if r.get("seq", 0) > reached.get("seq", 0)
             and r.get("kind") in ("intent", "attempt-started")]
    assert not after, (
        f"the spend of {job} reached {usd} US dollars at record {reached.get('seq')}; after it the "
        f"log records {[(r['kind'], r.get('seq'), r['body'].get('target') or r['body'].get('node')) for r in after]}")
    nodes = {log.attempt_node().get(r["body"].get("attempt")) for r in log.kind("intent")}
    for node in w.spend.get("nodes") or []:
        assert node in nodes, (f"{node} made no call before the job's budget was reached: the "
                               f"nodes that did are {sorted(n for n in nodes if n)}")


@then('every running attempt of "{job:Name}" is recorded "{outcome:Name}"')
def running_recorded(context, job, outcome):
    """Every attempt that had not ended when the job was stopped is recorded `outcome`, and at
    least one was running."""
    w = context.world
    of_job(w, job)
    if outcome != "cancelled":
        raise AssertionError(f"a stopped job's running attempts are recorded cancelled, not {outcome!r}")
    w.wait_for(f"{job} stopped", lambda: w.log().kind("abandoned") + w.log().kind("failed"), STOP_WAIT)
    w.settle()
    bad, cancelled = bd.uncancelled(w)
    assert cancelled, f"no attempt of {job} was recorded cancelled: none was running when it was stopped"
    assert not bad, (f"the attempts {bad} of {job} were running when it was stopped and are not "
                     f"recorded cancelled, as (attempt, node, outcomes)")


@then('"{job:Name}" is recorded "abandoned", naming its budget')
def abandoned_naming_budget(context, job):
    """One `abandoned` record, reason `budget`, `spent` the spend; view(show='state') says abandoned."""
    w = context.world
    of_job(w, job)
    rec = stopped(w, "abandoned")["body"]
    log = w.log()
    assert len(log.kind("abandoned")) == 1, f"{len(log.kind('abandoned'))} abandoned records, not one"
    assert rec.get("reason") == "budget", f"the abandoned record names {rec.get('reason')!r}: {rec}"
    cap = w.budget.get("costCapUsd")
    spent = rec.get("spent")
    assert isinstance(spent, (int, float)) and (cap is None or spent >= cap - bd.EPS), (
        f"the abandoned record says {spent!r} was spent, of a budget of {cap}: {rec}")
    assert not log.kind("discharged"), f"{job} is discharged as well as abandoned"
    assert "abandoned" in bd.job_state(w), (
        f"view(show='state') gives {job} the state {sorted(bd.job_state(w))}, not abandoned")


# --- BS-190: a job stops at its deadline


@given('"{job:Name}" has a deadline of {n:d} seconds and work that outlasts it')
def deadline_and_work(context, job, n):
    """n1 holds at the gate, running, and n2 reads its output and would start after it: the job is
    admitted first, since its deadline runs from admission, and is declared, n1 polling."""
    w = context.world
    of_job(w, job)
    w.budget["deadlineSeconds"] = n
    bd.hold_node(w, "n1")
    spec = w.program("n2")
    spec["tools"] = [programs.REPORTER]
    w.inputs["n2"] = ["n1"]
    w.result = "n2"
    w.ensure_applied()
    w.wait_for("n1 polling its gate", lambda: bd.polling(w, "n1"))


@given('"{job:Name}" declares a deadline of {n:d} seconds')
def declares_deadline(context, job, n):
    """`budget.deadlineSeconds` n, which runs from admission on drome's clock, moved by the test
    clock (BS-394; ARCHITECTURE.md, "drome's API, for issues #146, #147 and #148")."""
    w = context.world
    of_job(w, job)
    if w.job_id:
        raise AssertionError(f"{job} was admitted before its deadline was declared")
    w.budget["deadlineSeconds"] = n


@then('no new attempt of "{job:Name}" starts')
def no_new_attempt(context, job):
    """The job was stopped at its deadline, and no attempt started after the stop: not n2's, which
    waited for n1, and not another of n1's."""
    w = context.world
    of_job(w, job)
    stop = stopped(w, "abandoned")
    assert stop["body"].get("reason") == "deadline", (
        f"{job} was abandoned for {stop['body'].get('reason')!r}, not its deadline: {stop['body']}")
    w.settle()
    log = w.log()
    after = [r["body"].get("node") for r in log.kind("attempt-started") if r.get("seq", 0) > stop["seq"]]
    assert not after, f"attempts of {after} started after {job} was stopped"
    assert not log.attempts_of("n2"), f"n2 started {len(log.attempts_of('n2'))} attempts"
    assert len(log.kind("abandoned")) == 1, f"{len(log.kind('abandoned'))} abandoned records, not one"


# --- BS-191: a job out of budget returns its best sample


@given('"{job:Name}" declares an acceptance contract of the checks "{a:Name}" and "{b:Name}"')
def contract_two_checks(context, job, a, b):
    """The checks are scripted by the step that says what each does to the results."""
    w = context.world
    of_job(w, job)
    ac.declare(w, checks=[a, b])


@given('the first result of "{job:Name}" passes "{a:Name}" only, and its re-derived second result '
       'passes neither')
def first_passes_a(context, job, a):
    """n1 is an agent on tm, whose final answers are numbered and each costs 40 % of the job's
    budget of 1 dollar: the first result is accepted by `a` alone, since `a` passes the answer
    holding the first's number; the other check fails every result. The first result is rejected,
    n1 is re-derived, and the third response is the one that reaches the budget."""
    w = context.world
    of_job(w, job)
    accepts = (w.contract.get("accepts") or {}).get("checks") or []
    if a not in accepts or len(accepts) != 2:
        raise AssertionError(f"the contract of {job} names {accepts}, not two checks including {a}")
    bd.first_result_passes_only(w, a, next(c for c in accepts if c != a), FIRST_COST)


@when('the budget of "{job:Name}" is exhausted')
def budget_exhausted(context, job):
    """The job runs until drome stops it."""
    w = context.world
    of_job(w, job)
    w.run()
    stopped(w, "abandoned")
    w.settle()


@then('the delivered artifact is the first result of "{job:Name}"')
def delivered_first(context, job):
    """view(job=job, show='result') delivers the digest of the first result: the first decision's, which
    passed the one check and failed the other; the second decision, of the re-derived result,
    passed neither."""
    w = context.world
    of_job(w, job)
    a, other = w.spend["checks"]
    decisions = ac.decisions(w)
    assert len(decisions) >= 2, (f"the contract decided {len(decisions)} results, not at least two: "
                                 f"{decisions}")
    first, second = decisions[0], decisions[1]
    assert ac.checks_of(first) == {a: "pass", other: "fail"}, (
        f"the first result's checks are {ac.checks_of(first)}; the scenario expects {a} to pass it "
        f"and {other} to fail it")
    assert set(ac.checks_of(second).values()) == {"fail"} and first["result"] != second["result"], (
        f"the second result's checks are {ac.checks_of(second)}, of a result "
        f"{'the same as' if first['result'] == second['result'] else 'other than'} the first: the "
        "scenario expects a re-derived result that passes neither")
    got = w.api.view(job=w.job_id, show="result")
    assert isinstance(got, dict) and got.get("state") == "abandoned", (
        f"view(job={w.job_id}, show='result') gives {got!r}, not an abandoned job's")
    assert got.get("artifact") == first["result"], (
        f"the delivered artifact is {got.get('artifact')!r}; the first result is {first['result']}, "
        f"the second {second['result']}")


# --- BS-192: a job that can no longer produce its result fails


@given('the only path to the result of "{job:Name}" runs through "{node:Name}", and an independent '
       'branch "{branch:Name}" is running')
def only_path(context, job, node, branch):
    """n1 is an effect node that calls probe-acts, under an approval that "ta" denies, which fails
    it with the class policy; n2 reads n1 and is the result; x1 holds at the gate. The job is
    admitted with n1's first request held, until x1 is polling its gate: running, as the scenario
    says."""
    w = context.world
    of_job(w, job)
    if node != w.node_name:
        raise AssertionError(f"{node} is not the scenario's node, {w.node_name}")
    w.node = {"kind": "effect", "tools": ["probe-acts"], "model": "tm", "approval": {"mode": "each"}}
    w.approvals_by_me()
    w.approver = "deny"
    w.declare_call("c1", "probe-acts")
    spec = w.program("n2")
    spec["tools"] = [programs.REPORTER]
    w.inputs["n2"] = [node]
    w.result = "n2"
    bd.hold_node(w, branch)
    w.ensure_applied(hold=True)
    w.wait_for(f"{branch} polling its gate", lambda: bd.polling(w, branch))


@when('"{node:Name}" fails with class "{cls:Name}"')
def node_fails(context, node, cls):
    """n1's request is let go, its call reaches the approval and is denied: a policy failure."""
    w = context.world
    if cls != "policy":
        raise AssertionError(f"the tests fail a node with the class policy alone, not {cls!r}")
    if node in (w.qa.get("chain") or []):
        chain_node_fails(w, node)
        return
    if node == w.spend.get("faulted"):
        faulted_node_fails(w, node)
        return
    w.node_spec(node)
    w.release_model()
    w.wait_for(f"{node} failed", lambda: w.node_state() == "failed", STOP_WAIT)
    stopped(w, "failed")
    w.settle()


def chain_node_fails(w, node):
    """A node of area 4.2's independent chain (BS-393), on the only path to the job's result once
    the result is the chain's last: it becomes an agent on a test model of its own, whose server
    answers its request 404, a 4xx other than 429, which FS-92 classes `policy`. That request is
    held until the job is admitted and every Given has run, such as a node blocked on a question;
    then it is let go, and the job runs until it is recorded failed."""
    if w.job_id:
        raise AssertionError(f"{w.job_name} was admitted before {node} could be made to fail")
    model = f"tm-{node}"
    w.register_model(model)
    spec = w.node_spec(node)
    spec.clear()
    spec.update({"kind": "derivation", "tools": [], "model": model})
    w.producers.pop(node, None)
    w.model_setup += [(model, "fault", {"fault": "404", "every": True}), (model, "hold", {"request": 1})]
    w.flush_givens()
    w.ensure_applied()
    w.doubles[model].control("release")
    w.wait_for(f"{node} failed", lambda: w.node_info(node).get("state") == "failed", STOP_WAIT)
    stopped(w, "failed")
    w.settle()


def faulted_node_fails(w, node):
    """BS-508: `node`'s held request is let go once every Given has run, the branch blocked on its
    question among them; its server answers 404, and the job runs until it is recorded failed."""
    model = w.node_spec(node)["model"]
    w.flush_givens()
    w.ensure_applied()
    w.doubles[model].control("release")
    w.wait_for(f"{node} failed", lambda: w.node_info(node).get("state") == "failed", STOP_WAIT)
    stopped(w, "failed")
    w.settle()


@then('"{job:Name}" is recorded "failed", naming "{node:Name}" and "{cls:Name}"')
def failed_naming(context, job, node, cls):
    """One `failed` record: the node, its class and a reason; view(show='state') says failed; the job is
    not abandoned or discharged. From area 2.8 (BS-681) the same wording names a skipped result node
    and the reason `skipped` (FS-700): the record's reason, where a class is not one."""
    w = context.world
    of_job(w, job)
    rec = stopped(w, "failed")["body"]
    log = w.log()
    assert len(log.kind("failed")) == 1, f"{len(log.kind('failed'))} failed records, not one"
    reason = written(w.api, {"kind": "failed", "body": rec}).get("reason")
    named = rec.get("class") == cls or (cls == "skipped" and cls in f"{reason} {rec.get('reason')}")
    assert rec.get("node") == node and named and reason, (
        f"the failed record says {rec}, its reason {reason!r}; the scenario expects the node {node}, "
        f"the class {cls} and a reason")
    assert not log.kind("abandoned") and not log.kind("discharged"), (
        f"{job} is also recorded {[k for k in ('abandoned', 'discharged') if log.kind(k)]}")
    assert "failed" in bd.job_state(w), (
        f"view(show='state') gives {job} the state {sorted(bd.job_state(w))}, not failed")
    w.spend["failure"] = rec


@then('a request for the result of "{job:Name}" returns the failure record and no artifact')
def result_is_failure(context, job):
    w = context.world
    of_job(w, job)
    got = w.api.view(job=w.job_id, show="result")
    want = w.spend.get("failure") or stopped(w, "failed")["body"]
    assert isinstance(got, dict) and got.get("state") == "failed", (
        f"view(job={w.job_id}, show='result') gives {got!r}, not a failed job's")
    assert got.get("artifact") is None, f"a failed job delivered the artifact {got.get('artifact')!r}"
    failure = got.get("failure") or {}
    # The reason of each is its written text, which OQ-22 moves to `text`: read through it.
    reasons = [written(w.api, {"kind": "failed", "body": b}).get("reason") for b in (failure, want)]
    assert all(failure.get(k) == want.get(k) for k in ("node", "class")) and reasons[0] == reasons[1], (
        f"the failure client.result gives is {failure}, its reason {reasons[0]!r}; the failed record "
        f"says {want}, its reason {reasons[1]!r}")


# --- BS-507 and BS-508: a job abandoned or failed ends every node not yet ended (#209)


def blocked_on_person(w, node):
    """`node`, the job's agent node, an effect on tm granted ACTS, whose every act waits for an
    approval that nobody gives: blocked on a question addressed to a person (area 5.16's,
    support/after.py), once the job is admitted after every Given has run."""
    if ACTS not in w.classes:
        w.register_tools([(ACTS, "acts")])
    w.node = {"kind": "effect", "tools": [ACTS], "model": "tm"}
    af.blocked_on_approval(w, node, ACTS, af.wait_blocked)


def reads(w, reader, node):
    """`reader`, a program node reading `node`'s output, is the job's result."""
    spec = w.program(reader)
    spec["tools"] = [programs.REPORTER]
    w.inputs[reader] = [node]
    w.result = reader


@given('"{job:Name}" has a deadline of {n:d} seconds')
def has_deadline(context, job, n):
    declares_deadline(context, job, n)


@given('"{node:Name}" of "{job:Name}" is blocked on a question addressed to a person, and '
       '"{reader:Name}" waits on the output of "{same:Name}"')
def blocked_and_waited_on(context, node, job, reader, same):
    w = context.world
    of_job(w, job)
    if node != w.node_name or same != node:
        raise AssertionError(f"the tests block the scenario's node {w.node_name}, read by {reader}; "
                             f"the step names {node}, and {reader} reading {same}")
    reads(w, reader, node)
    blocked_on_person(w, node)


@then('"{job:Name}" is recorded "abandoned", naming its deadline')
def abandoned_naming_deadline(context, job):
    """One `abandoned` record, reason `deadline`; view(show='state') says abandoned."""
    w = context.world
    of_job(w, job)
    rec = stopped(w, "abandoned")["body"]
    log = w.log()
    assert len(log.kind("abandoned")) == 1, f"{len(log.kind('abandoned'))} abandoned records, not one"
    assert rec.get("reason") == "deadline", f"the abandoned record names {rec.get('reason')!r}: {rec}"
    others = [k for k in ("discharged", "failed", "cancelled") if log.kind(k)]
    assert not others, f"{job} is also recorded {others}"
    assert "abandoned" in bd.job_state(w), (
        f"view(show='state') gives {job} the state {sorted(bd.job_state(w))}, not abandoned")


@given('the only path to the result of "{job:Name}" runs through "{node:Name}", and its result node '
       '"{result:Name}" waits on the output of "{same:Name}"')
def only_path_to_result_node(context, job, node, result, same):
    """n1 is an agent on a test model of its own, whose server answers every request 404, which
    FS-92 classes `policy` (as BS-393's chain node, chain_node_fails); its first request is held
    until every Given has run, so that it fails only once the branch beside it is blocked. The
    result node reads it."""
    w = context.world
    of_job(w, job)
    if node != w.node_name or same != node:
        raise AssertionError(f"the tests fail the scenario's node {w.node_name}, read by {result}; "
                             f"the step names {node}, and {result} reading {same}")
    if w.job_id:
        raise AssertionError(f"{job} was admitted before {node} could be made to fail")
    model = f"tm-{node}"
    w.register_model(model)
    w.node = {"kind": "derivation", "tools": [], "model": model}
    w.model_setup += [(model, "fault", {"fault": "404", "every": True}), (model, "hold", {"request": 1})]
    reads(w, result, node)
    w.spend["faulted"] = node


@given('an independent branch "{branch:Name}" of "{job:Name}" is blocked on a question addressed to a '
       'person')
def branch_blocked_on_person(context, branch, job):
    """The branch becomes the job's agent node, on tm, blocked as BS-507's n1 is; the node that is
    to fail stays as it was, beside it, on its own model."""
    w = context.world
    of_job(w, job)
    if branch == w.node_name or branch in w.extra_nodes:
        raise AssertionError(f"{branch} is already a node of {job}, not an independent branch")
    if w.spend.get("faulted") != w.node_name:
        raise AssertionError(f"the scenario said nothing of the node of {job} that fails beside {branch}")
    w.extra_nodes[w.node_name] = w.node
    w.node_name = branch
    blocked_on_person(w, branch)


# --- BS-193 to BS-195: a range, its choice and its objective


def ranged_job(w, node, fixed=None):
    """`node` declares `width: auto, max: 5`, with its fuse; with `fixed`, the node of that name
    declares `width: 3`, with its fuse, and the result is a node that reads both fuses: a job whose
    result is never fanned out (FS-368). Without it, the fuse is the result."""
    fuse = bd.fanned(w, node, {"auto": True, "max": WIDTH_MAX}, WIDTH_MAX)
    w.spend["range"] = node
    if not fixed:
        w.result = fuse
        return
    other = bd.fanned(w, fixed, FIXED, FIXED)
    w.program(RESULT)
    w.extra_nodes[RESULT]["tools"] = [programs.REPORTER]
    w.inputs[RESULT] = [fuse, other]
    w.result = RESULT
    w.spend["fixed"] = fixed


@given('"{node:Name}" declares "width: auto, max: {n:d}" and "{other:Name}" declares "width: {m:d}"')
def range_and_fixed(context, node, n, other, m):
    w = context.world
    if (n, m) != (WIDTH_MAX, FIXED) or node != w.node_name:
        raise AssertionError(f"the tests build {w.node_name} of at most {WIDTH_MAX} and another of {FIXED}")
    ranged_job(w, node, fixed=other)


@given('"{node:Name}" declares "width: auto, max: {n:d}"')
def range_declared(context, node, n):
    w = context.world
    if n != WIDTH_MAX or node != w.node_name:
        raise AssertionError(f"the tests build {w.node_name} of at most {WIDTH_MAX}")
    ranged_job(w, node)


@given('"{node:Name}" is of a task class with no recorded history and declares "width: auto, max: {n:d}"')
def range_new_class(context, node, n):
    """A class is a node's name in its project, and a drome of the scenario has run nothing: there
    is no history."""
    range_declared(context, node, n)


def objective(w, job, maximise):
    of_job(w, job)
    w.objective = bd.objective(maximise)


@given('"{job:Name}" maximises checks passed, within its budget and deadline')
def maximises_within(context, job):
    objective(context.world, job, "checks passed")


@given('"{job:Name}" maximises checks passed')
def maximises_checks(context, job):
    objective(context.world, job, "checks passed")


@given('"{job:Name}" maximises speed')
def maximises_speed(context, job):
    objective(context.world, job, "speed")


@given('"{job:Name}" declares no objective')
def no_objective(context, job):
    """The job is refused for it, naming the field (ARCHITECTURE.md, "A range, and what the chooser
    records")."""
    w = context.world
    of_job(w, job)
    w.objective = None
    w.refusal_names = ["objective"]


def width_of(w, node):
    """The width drome gave `node`: the value of its `choice` record when it has one, and the number
    of attempts it started, which must be that many."""
    log = w.log()
    started = bd.attempts_of(w, node, log)
    choice = bd.choices(w, node, log)
    return log, started, choice


@then('the width of "{node:Name}" is between {low:d} and {high:d}, and is recorded with its inputs and '
      'its rule')
def width_between(context, node, low, high):
    w = context.world
    log, started, _ = width_of(w, node)
    record = bd.choice_of(w, node, log)
    value = record.get("value")
    assert isinstance(value, int) and low <= value <= high, (
        f"the width of {node} is recorded as {value!r}, not between {low} and {high}: {record}")
    assert len(started) == value, (f"{node} started {len(started)} attempts, {started}; its recorded "
                                   f"width is {value}")
    inputs = record.get("inputs") or {}
    assert record.get("rule") in ("no history: cheapest", "cheapest"), (
        f"the record of the width of {node} names the rule {record.get('rule')!r}: {record}")
    assert inputs.get("taskClass") == node and isinstance(inputs.get("history"), int), (
        f"the record of the width of {node} gives the inputs {inputs}, not its task class {node} and "
        "the history it had")
    declared = w.objective or {}
    got = inputs.get("objective") or {}
    assert got == declared, f"the record gives the objective {got}, which the job declared as {declared}"


@then('the width of "{node:Name}" is {n:d}')
def width_is(context, node, n):
    """The node ran that many attempts, one a candidate. A range took its value in a `choice`
    record; a value the declaration gave is kept, and recorded as no choice."""
    w = context.world
    log, started, choices = width_of(w, node)
    assert len(started) == n, f"{node} started {len(started)} attempts, {started}; the scenario expects {n}"
    if node == w.spend.get("range"):
        value = bd.choice_of(w, node, log).get("value")
        assert value == n, f"the width of {node} is recorded as {value!r}, not {n}"
    else:
        assert not choices, f"drome recorded a choice of the width of {node}, which was declared: {choices}"


@then('its record names the rule "{rule:Name}"')
def names_rule(context, rule):
    """The choice record of the range names the rule, and the history it had: none."""
    w = context.world
    node = w.spend["range"]
    record = bd.choice_of(w, node)
    assert record.get("rule") == rule, (
        f"the record of the width of {node} names the rule {record.get('rule')!r}, not {rule!r}: "
        f"{record}")
    inputs = record.get("inputs") or {}
    assert inputs.get("history") == 0 and inputs.get("taskClass") == node, (
        f"the inputs of the choice are {inputs}, not no history of the class {node}")
    assert inputs.get("objective") == w.objective, (
        f"the inputs name the objective {inputs.get('objective')}, which the job declared as "
        f"{w.objective}")
