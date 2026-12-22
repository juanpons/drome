# SPDX-License-Identifier: Apache-2.0
"""Reports and status (BEHAVIOUR-SPECS.md, 5.7; ARCHITECTURE.md, "drome's API, from area 5.7"): the
scheduling agent follows its jobs without filling its own context.

The world is support/reports.py's; what a report must hold, and the messages a status may carry,
are recomputed from the job log there, never from drome's tables.

- **BS-206's job** has run to completion: a program "p1", a program "q1" that blocks on a question
  to a person, answered by "person-1", and an agent "n1" that reads both and makes three model
  requests. The report is read by area 4.5's step (steps/job_reports.py).
- **BS-207's job** has two program nodes "p1" and "p2" that hand over outputs of 1 MiB, each
  holding a marker, and "n1", which reads them and a Dataset private to "p-4711", then blocks on a
  question whose text holds "M-Q". "sa" is a member the members file allows to subscribe, and the
  policy's `readers` list "person-1" alone for "p-4711". "sa" subscribes as soon as the job is
  admitted and is also asked for a snapshot once "n1" is blocked: every message it received, and
  the snapshot, are searched for the markers and measured.
- **BS-208's job** is "n1", an agent that blocks on two questions in turn. It is admitted with its
  first model request held; "sa" subscribes while it runs; then four changes of its state follow:
  blocked, running, blocked, running (the third request is held, so that nothing follows). Each
  of the four is the first `node` record of a run of equal states (each answer is followed by a
  second `running`, which changes nothing); the messages must be those changes, in order.
- **BS-535's job** (fixes-9) is one program "q1" that blocks on a question to a person, the
  tests' own user ("owner") being the policy's approver. The host's clock stepping back is the
  seam `set_clock` with a negative advance; "owner" answers through area 4.2's step. Every record
  of the log, in `seq` order, must be stamped no earlier than the latest before it, and no
  duration of the report's `waiting` and `questions` may be negative.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import answerers  # noqa: E402
from support import budget as bd  # noqa: E402
from support import programs, types  # noqa: E402,F401
from support import waits  # noqa: E402
from support import reports as rp  # noqa: E402
from support.records import moment, name_of, written  # noqa: E402

SUBSCRIBER = answerers.SCHEDULING_AGENT      # "sa"
ATTACHED = 1.5                               # seconds a subscription is given to attach once it says ready
QUIET = 2.0                                  # seconds that show no further message is coming


def close(a, b):
    return abs(a - b) <= rp.EPS


def moment_of(value):
    """A moment in the report, an RFC 3339 string or seconds, as seconds."""
    if isinstance(value, (int, float)):
        return float(value)
    return moment(value)


# --- BS-206: the report


@given('"{job:Name}" has run to completion')
def has_run(context, job):
    """The job is built, run until "q1" blocks, "person-1" answers, and run on until its outcome."""
    w = context.world
    rp.of_job(w, job)
    token = f"ANSWERED-{programs.nonce()}"
    blocker = programs.blocks_until_answered("q1", token, rp.WHY, ends=True)
    rp.completed_job(w, job, blocker)
    w.flush_givens()
    w.ensure_applied()
    q = rp.wait_question(w, "q1")
    rp.to_person(w, q)
    rp.answer(w, q, f"Go on. {token}")
    rp.decided(w)
    rp.state(w)["decided"] = rp.outcome_record(rp.read_log(w))["kind"]


def the_report(w):
    report = w.job_report
    if not isinstance(report, dict):
        raise AssertionError(f"the report of {w.job_name} was not read before this step: {report!r}")
    return report


def figure(report, *path):
    node = report
    for key in path:
        if not isinstance(node, dict) or key not in node:
            raise AssertionError(f"the report holds no {'.'.join(path)}: {report!r}")
        node = node[key]
    return node


def number(report, *path):
    value = figure(report, *path)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AssertionError(f"the report's {'.'.join(path)} is {value!r}, not a number")
    return value


@then("its re-read, fresh-input and output spend sum to its recorded spend")
def spend_sums(context):
    """FS-285: the three figures are the ones the settlements' tokens give, and add up to the sum
    of the settlements' `costUsd`, which the report's `usd` is."""
    w = context.world
    report = the_report(w)
    log = rp.read_log(w)
    split = figure(report, "cost", "split")
    got = {k: number(report, "cost", "split", k) for k in ("rereadUsd", "freshUsd", "outputUsd")}
    want = rp.expected_split(log, w.prices["tm"])
    assert want["tokensIn"] and want["tokensOut"], (
        "not implemented: the settlements of the job's model requests carry no tokensIn and "
        f"tokensOut (area 5.6), which the split is derived from: {rp.model_requests(log)}")
    assert want["rereadUsd"] > 0 and want["freshUsd"] > 0 and want["outputUsd"] > 0, (
        f"the job's settlements give a spend that has no re-read, fresh or output part: {want}")
    wrong = [f"{k}: the report has {got[k]}, the settlements' tokens give {want[k]}" for k in got
             if not close(got[k], want[k])]
    recorded = bd.spend_at(log)
    total = sum(got.values())
    if not close(total, recorded):
        wrong.append(f"the three sum to {total}, the job's recorded spend is {recorded}")
    if not close(number(report, "cost", "usd"), recorded):
        wrong.append(f"cost.usd is {report['cost']['usd']}, the recorded spend is {recorded}")
    for k in ("tokensIn", "tokensOut"):
        if number(report, "cost", k) != want[k]:
            wrong.append(f"cost.{k} is {report['cost'][k]}, the settlements' sum is {want[k]}")
    assert not wrong, ("the spend split of the report is wrong (FS-285):\n  " + "\n  ".join(wrong)
                       + f"\nsplit: {split}")


@then("its compute time is given in seconds for each program node")
def compute_given(context):
    w = context.world
    report = the_report(w)
    log = rp.read_log(w)
    programs_ = [n for n in ("p1", "q1") if w.node_spec(n).get("program")]
    want = rp.expected_compute(log, programs_)
    compute = figure(report, "cost", "compute")
    assert isinstance(compute, list), f"cost.compute is {compute!r}, not a list"
    got = {}
    for entry in compute:
        if not isinstance(entry, dict) or "node" not in entry:
            raise AssertionError(f"an entry of cost.compute is not {{\"node\", \"seconds\"}}: {entry!r}")
        got.setdefault(name_of(entry["node"]), []).append(entry.get("seconds"))
    wrong = []
    for node, seconds in want.items():
        values = got.get(node)
        if not values or len(values) != 1:
            wrong.append(f"{node}: {len(values or [])} entries, one expected")
        elif isinstance(values[0], bool) or not isinstance(values[0], (int, float)):
            wrong.append(f"{node}: seconds is {values[0]!r}, not a number")
        elif abs(values[0] - seconds) > rp.SECONDS:
            wrong.append(f"{node}: {values[0]} seconds, its attempts in the log add up to {seconds}")
    extra = sorted(set(got) - set(want))
    if extra:
        wrong.append(f"entries for nodes that are not programs: {extra}")
    assert not wrong, ("the compute time of the report is wrong (FS-285):\n  " + "\n  ".join(wrong)
                       + f"\ncompute: {compute}")


@then("it gives checks passed, cost, time, waiting on people, questions and coverage as separate "
      "figures")
def separate_figures(context):
    """FS-286: each figure is present, each recomputes from the log, and none is folded into
    another or into a score."""
    w = context.world
    report = the_report(w)
    log = rp.read_log(w)
    missing = [k for k in rp.FIGURES if k not in report]
    assert not missing, f"the report holds no {missing}: {sorted(report)}"
    folded = [k for k in rp.FOLDED if k in report]
    assert not folded, f"the report folds its figures into {folded}"
    wrong = []

    # the checks passed, with the attempts behind each
    entries = figure(report, "outcome", "checks")
    if not isinstance(entries, list):
        raise AssertionError(f"outcome.checks is {entries!r}, not a list")
    attempts = {}
    for r in log.kind("attempt-started"):
        attempts[r["body"].get("node")] = attempts.get(r["body"].get("node"), 0) + 1
    want = rp.expected_checks(log)
    assert want, "the log of the job holds no check that judged an output"
    got = {(name_of(e.get("check")), str(e.get("version"))): e for e in entries if isinstance(e, dict)}
    for key, (passed, failed, judged) in want.items():
        entry = got.get(key)
        if entry is None:
            wrong.append(f"outcome.checks has no entry for {key}")
            continue
        expected = {"passed": passed, "failed": failed,
                    "attempts": sum(attempts.get(n, 0) for n in judged)}
        for field, value in expected.items():
            if entry.get(field) != value:
                wrong.append(f"outcome.checks {key}: {field} is {entry.get(field)!r}, the log gives {value}")
    for key in set(got) - set(want):
        wrong.append(f"outcome.checks lists {key}, which judged no output")

    # cost, time and waiting
    wrong += problems_of_cost(report, log)
    first, end = log.records[0], rp.outcome_record(log)
    seconds = number(report, "time", "seconds")
    if end is None or abs(seconds - (moment(end["at"]) - moment(first["at"]))) > rp.SECONDS:
        wrong.append(f"time.seconds is {seconds}, admission to outcome in the log is "
                     f"{None if end is None else moment(end['at']) - moment(first['at'])}")
    asked = rp.expected_questions(log)
    people = rp.person_intervals(log, moment(end["at"])) if end else []
    waiting = number(report, "waiting", "seconds")
    expected = rp.union_seconds(people)
    if abs(waiting - expected) > rp.SECONDS:
        wrong.append(f"waiting.seconds is {waiting}, the union of the intervals in which a question "
                     f"was open to a person in the log is {expected}")
    assert people, "the log of the job holds no question that reached a person"

    # the questions and their answer times
    listed = figure(report, "questions")
    if not isinstance(listed, list):
        raise AssertionError(f"questions is {listed!r}, not a list")
    by_id = {e.get("question"): e for e in listed if isinstance(e, dict)}
    for q, node, to, a, b in asked:
        entry = by_id.get(q)
        if entry is None:
            wrong.append(f"questions lists no {q}")
            continue
        if (entry.get("node"), entry.get("addressedTo")) != (node, to):
            wrong.append(f"{q}: node and addressedTo are {entry.get('node')!r} and "
                         f"{entry.get('addressedTo')!r}, the log gives {node!r} and {to!r}")
        try:
            if abs(moment_of(entry.get("askedAt")) - a) > rp.SECONDS:
                wrong.append(f"{q}: askedAt is {entry.get('askedAt')!r}, the log gives {a}")
            if b is None:
                if entry.get("answeredAt") is not None:
                    wrong.append(f"{q}: answeredAt is {entry.get('answeredAt')!r} while it is open")
            else:
                if abs(moment_of(entry.get("answeredAt")) - b) > rp.SECONDS:
                    wrong.append(f"{q}: answeredAt is {entry.get('answeredAt')!r}, the log gives {b}")
                if abs((entry.get("seconds") or 0) - (b - a)) > rp.SECONDS:
                    wrong.append(f"{q}: seconds is {entry.get('seconds')!r}, the log gives {b - a}")
        except AssertionError as e:
            wrong.append(f"{q}: {e}")
    for q in set(by_id) - {q for q, *_ in asked}:
        wrong.append(f"questions lists {q}, which the log does not hold")

    # coverage, from area 4.5, stays as it was
    if not isinstance(report.get("coverage"), list) or not report["coverage"]:
        wrong.append(f"coverage is {report.get('coverage')!r}, not a list of the job's edges")
    assert not wrong, ("the figures of the report are wrong (FS-286):\n  " + "\n  ".join(wrong)
                       + f"\nthe report: {json.dumps(report, default=str)[:2000]}")


def problems_of_cost(report, log):
    """cost.usd is the recorded spend, apart from time and waiting."""
    recorded = bd.spend_at(log)
    value = number(report, "cost", "usd")
    return [] if close(value, recorded) else [f"cost.usd is {value}, the recorded spend is {recorded}"]


# --- BS-207: status carries no payloads


def agent(w):
    """n1 is an agent on tm unless a step has made it something else."""
    if not w.node.get("model"):
        w.node = {"kind": "derivation", "tools": [], "model": "tm"}


@given('the outputs of "{job:Name}" are {n:d} bytes each, holding markers')
def outputs_are_large(context, job, n):
    """"p1" and "p2" are programs that hand over `n` bytes, the markers "M-OUT-1" and "M-OUT-2"
    first; "n1" reads both."""
    w = context.world
    rp.of_job(w, job)
    agent(w)
    markers = []
    for node, alias in (("p1", "M-OUT-1"), ("p2", "M-OUT-2")):
        value = w.marker(alias)
        spec = w.program(node, programs.emit_large(value, n))
        spec["tools"] = []
        w.emitted[node] = programs.large_output(value, n)
        markers.append(alias)
    w.inputs[w.node_name] = ["p1", "p2"]
    rp.state(w)["markers"] = markers
    rp.state(w)["size"] = n


@given('"{user:Name}" is not allowed "{principal:Name}"')
def not_allowed(context, user, principal):
    """A member the members file lets subscribe, whom the policy's `readers` leave out for the
    principal: the policy lists "person-1" alone. The scheduling agent is also the one the
    question is offered to first."""
    w = context.world
    if user != SUBSCRIBER:
        raise AssertionError(f"only {SUBSCRIBER} subscribes in this area, not {user}")
    w.member(user, ["Job"], [])
    rp.question_policy(w, [answerers.PERSON_1, answerers.PERSON_2])
    rp.state(w)["principal"] = principal


@when('"{user:Name}" reads the status of "{job:Name}" after every change')
def reads_status(context, user, job):
    """"sa" subscribes as soon as the job is admitted; the Givens run, "n1" blocks on its question;
    "sa" has been sent the change to `blocked`; then it asks for a snapshot too."""
    w = context.world
    rp.of_job(w, job)
    state = rp.state(w)
    readers = (w.policy or {}).get("readers") or []
    allowed = [x for x in readers if x.get("principal") == state.get("principal")]
    if not allowed or any(user in x.get("people", []) for x in allowed):
        raise AssertionError(f"the policy must list readers of {state.get('principal')} and not {user}")

    def start():
        state["sub"] = rp.subscribe(w, user)
    w.after_applied.append(start)
    w.flush_givens()
    w.ensure_applied()
    sub = state["sub"]
    sub.wait_for("sa received the change of n1 to blocked", lambda got: any(
        m.get("node") == "n1" and m.get("state") == "blocked" for m in got if isinstance(m, dict)))
    w.settle()
    time.sleep(0.5)
    state["messages"] = sub.received()
    state["snapshot"] = answerers.ok(w.drome.socket, user, "view", job=w.job_id, show="status")
    state["question"] = (w.qa.get("questions") or {}).get("n1")


def everything_read(w):
    state = rp.state(w)
    messages = list(state.get("messages") or [])
    if not messages:
        raise AssertionError("no status message reached the subscriber")
    snapshot = state.get("snapshot")
    if not isinstance(snapshot, dict):
        raise AssertionError(f"status() gave {snapshot!r}, not a message")
    return messages + [snapshot]


@then("no status message contains a marker")
def no_marker(context):
    """The two outputs' markers, and the question's: each is in the log (the outputs' bytes are
    the ones the programs hand over, the question's text its `why`), so that finding none in a
    message shows something."""
    w = context.world
    state = rp.state(w)
    log = rp.read_log(w)
    aliases = list(state["markers"]) + [w.qa.get("marker")]
    values = {a: w.marker(a) for a in aliases if a}
    question = state.get("question")
    held = [r for r in log.kind("question") if r["body"].get("question") == question]
    # Its `why` is in its body, or from OQ-22 in what its `text` resolves to.
    assert held and values[w.qa["marker"]] in json.dumps(
            [held[0]["body"], written(w.api, held[0])], ensure_ascii=False), (
        f"the question {question} does not hold {w.qa.get('marker')}, so its absence shows nothing")
    found = []
    for i, message in enumerate(everything_read(w)):
        text = json.dumps(message, ensure_ascii=False)
        found += [f"message {i} ({message.get('seq')}) contains {alias}" for alias, value
                  in values.items() if value in text]
    assert not found, "a status message carries a payload (FS-287):\n  " + "\n  ".join(found)


@then("every status message is smaller than {limit:d} bytes")
def messages_small(context, limit):
    if limit != rp.SPOOL:
        raise AssertionError(f"the scenario's limit is {limit}, the step measures {rp.SPOOL}")
    sizes = [(i, rp.size_of(m)) for i, m in enumerate(everything_read(context.world))]
    big = [f"message {i} is {n} bytes" for i, n in sizes if n >= limit]
    assert not big, "a status message is too large (FS-287): " + ", ".join(big)


@then('the status names where the question of "{node:Name}" waits and does not contain "{m:Name}"')
def names_where(context, node, m):
    """The question's place and state reach a subscriber the policy does not allow: an `open`
    entry for it, naming the node, with a place; and none of `needed`, `why` or `options`, and
    not the marker, anywhere in what "sa" received."""
    w = context.world
    state = rp.state(w)
    q = state.get("question")
    assert q, f"no question of {node} was found"
    snapshot = state["snapshot"]
    entries = [e for e in snapshot.get("open") or [] if isinstance(e, dict) and e.get("question") == q]
    assert len(entries) == 1, f"the snapshot lists {len(entries)} open entries for {q}: {snapshot.get('open')}"
    entry = entries[0]
    assert entry.get("node") == node and entry.get("waitsAt") and entry.get("state"), (
        f"the open entry for {q} does not name its node, its place and its state: {entry}")
    pushed = [e for message in state["messages"] if isinstance(message, dict)
              for e in message.get("open") or [] if isinstance(e, dict) and e.get("question") == q]
    assert pushed, f"no pushed message lists the question {q} among its open ones"
    value = w.marker(m)
    for message in everything_read(w):
        text = json.dumps(message, ensure_ascii=False)
        assert value not in text, f"a status message contains {m}: {text[:500]}"
        for item in message.get("open") or []:
            leaked = [k for k in ("needed", "why", "options") if isinstance(item, dict) and k in item]
            assert not leaked, f"an open entry carries {leaked}: {item}"


# --- BS-208: status is pushed


@given('"{user:Name}" has subscribed to "{job:Name}"')
def has_subscribed(context, user, job):
    """"n1" is admitted with its first model request held, and waited for until it runs; "sa"
    subscribes and is given a moment to attach; the log's head then is the barrier the changes
    after it are counted from."""
    w = context.world
    rp.of_job(w, job)
    if user != SUBSCRIBER:
        raise AssertionError(f"only {SUBSCRIBER} subscribes in this area, not {user}")
    agent(w)
    w.script = [rp.fail_step(), rp.fail_step()]
    w.tm_by = "request"
    w.member(user, ["Job"], [])
    rp.question_policy(w, [answerers.PERSON_1])
    w.flush_givens()
    w.ensure_applied(hold=True)
    w.wait_for("n1 running", lambda: w.node_state() == "running")
    state = rp.state(w)
    sub = rp.subscribe(w, user)
    state["sub"] = sub
    sub.wait_for("the subscription attached", lambda _: sub.ready, 30.0)
    time.sleep(ATTACHED)
    log = rp.read_log(w)
    state["barrier"] = log.records[-1]["seq"]


@when('"{node:Name}" goes through four states')
def four_states(context, node):
    """The held request goes; the first question is answered by "person-1", the second too, and
    the third request is held: blocked, running, blocked, running."""
    w = context.world
    state = rp.state(w)
    if node != w.node_name:
        raise AssertionError(f"the scenario has no node {node}")
    w.release_model()
    w.doubles[w.model()].control("hold", {"request": 3})
    first = rp.wait_question(w, node)
    rp.to_person(w, first)
    rp.answer(w, first)
    second = rp.wait_question(w, node, other_than=first)
    rp.to_person(w, second)
    rp.answer(w, second)
    w.wait_for(f"four changes of {node} in the log",
               lambda: len(changes(w, node)) >= 4 or None)
    w.settle()
    state["node"] = node


def changes(w, node):
    """The records after the barrier that change `node`'s state: a record that repeats the state
    before it is no change."""
    barrier = rp.state(w)["barrier"]
    return rp.state_changes([r for r in rp.read_log(w).kind("node")
                             if r["seq"] > barrier and r["body"].get("node") == node])


@then('"{user:Name}" has received four status messages, each after its change')
def received_four(context, user):
    """Exactly four, each the one change of state: the record that made it, its node and new state,
    in the log's order, and none merged."""
    w = context.world
    state = rp.state(w)
    sub = state["sub"]
    node = state["node"]
    if user != sub.user:
        raise AssertionError(f"{user} did not subscribe; {sub.user} did")
    sub.wait_for("four messages", lambda got: len(got) >= 4, 30.0)
    time.sleep(QUIET)
    got = sub.received()
    sub.check()
    records = changes(w, node)
    want = [(r["seq"], r["body"].get("state")) for r in records]
    assert len(want) == 4, f"the log holds {len(want)} changes of state of {node} after the subscription: {want}"
    seen = [(m.get("seq"), m.get("state"), m.get("node")) for m in got if isinstance(m, dict)]
    assert len(got) == 4, (f"{user} received {len(got)} status messages, not 4 (FS-288): {seen}; "
                           f"the log's changes of {node}: {want}")
    wrong = [f"message {i} is {s} of {n!r} at record {q}, the change is {wq} to {ws}"
             for i, ((q, s, n), (wq, ws)) in enumerate(zip(seen, want)) if (q, s, n) != (wq, ws, node)]
    assert not wrong, ("the messages are not the four changes (FS-288):\n  " + "\n  ".join(wrong))
    head = rp.read_log(w).records[-1]["seq"]
    assert all(isinstance(m.get("seq"), int) and m["seq"] <= head for m in got), (
        "a message reflects a record the log does not hold")


# --- the status after a cancellation (issue #129: BS-368, BS-369)


def status_of(w, job):
    """status(job), the snapshot: a message, with its counts and its open questions."""
    rp.of_job(w, job)
    got = w.api.view(job=w.job_id, show="status")
    if not isinstance(got, dict):
        raise AssertionError(f"status({job}) gave {got!r}, not a message")
    return got


@then('the status of "{job:Name}" counts no node running')
def status_counts_none_running(context, job):
    """The snapshot's `counts`, the job's nodes by state as recorded, has no `running` node, nor a
    `blocked` one: the cancellation ended them (ARCHITECTURE.md, "Cancellation (#129)")."""
    none_running_or_blocked(context.world, job, "its cancellation")


@then('the status of "{job:Name}" counts no node running or blocked')
def status_counts_none_running_or_blocked(context, job):
    """The same, once the job is abandoned or failed (FS-435, BS-507, BS-508)."""
    none_running_or_blocked(context.world, job, "its outcome")


def none_running_or_blocked(w, job, after):
    got = status_of(w, job)
    counts = got.get("counts")
    if not isinstance(counts, dict):
        raise AssertionError(f"the status of {job} has no counts of nodes by state: {got}")
    left = {s: n for s, n in counts.items() if s in ("running", "blocked") and n}
    assert not left, f"the status of {job} counts {left}, after {after}: {counts}"


@then('the status of "{job:Name}" counts {a:d} node "{first:Name}" and {b:d} node "{second:Name}"')
def status_counts_two_states(context, job, a, first, b, second):
    """The snapshot's `counts`, the job's nodes by state as recorded, is exactly these: `a` nodes
    `first`, `b` nodes `second`, and none in any other state (fixes-14, FS-726)."""
    got = status_of(context.world, job)
    counts = got.get("counts")
    if not isinstance(counts, dict):
        raise AssertionError(f"the status of {job} has no counts of nodes by state: {got}")
    have = {s: n for s, n in counts.items() if n}
    want = {s: n for s, n in ((first, a), (second, b)) if n}
    assert have == want, f"the status of {job} counts {have}; the scenario expects {want}"


@then('the status of "{job:Name}" lists no open question')
def status_lists_no_open_question(context, job):
    w = context.world
    got = status_of(w, job)
    if got.get("outcome") and got.get("open"):
        # Once the job has its outcome, read again until drome has closed its questions (issue
        # #330, BS-393): drome records the outcome, then ends what the job runs and closes its
        # questions, each `closed` record an append of its own, and no question is raised after.
        got = waits.until(w, lambda: status_of(w, job), lambda s: not s.get("open"))
    if not isinstance(got.get("open"), list):
        raise AssertionError(f"the status of {job} has no list of open questions: {got}")
    assert not got["open"], f"the status of {job} lists open questions: {got['open']}"


# --- fixes-9: drome's clock never goes back (BS-535, FS-562)


@given('"{job:Name}" has a question waiting for "{who:Name}"')
def question_waiting_for(context, job, who):
    """j1 is one program "q1" that blocks on a question to a person, the policy's one approver
    being the tests' own user, "owner" (World.me); the question is found, passed on to a person
    if "sa" is offered it first, and noted where area 4.2's answer step looks for it."""
    w = context.world
    rp.of_job(w, job)
    if who != "owner":
        raise AssertionError(f"the question of BS-535 waits for owner, not {who}")
    w.job_name, w.node_name = job, "q1"
    w.node = {}
    token = f"ANSWERED-{programs.nonce()}"
    spec = w.program("q1", programs.blocks_until_answered("q1", token, rp.WHY, ends=True))
    spec["tools"] = []
    rp.question_policy(w, [w.me()])
    w.flush_givens()
    w.ensure_applied()
    q = rp.wait_question(w, "q1")
    rp.to_person(w, q)
    w.qa["subject"] = "q1"
    w.qa.setdefault("questions", {})["q1"] = q


@when("the host's clock steps back {n:d} seconds")
def clock_steps_back(context, n):
    """The clock seam with a negative advance, standing in for the host's clock stepping back
    (ARCHITECTURE.md, "drome's API, for fixes-9")."""
    w = context.world
    w.flush_givens()
    w.api.seam("set_clock", advance=-n)
    rp.state(w)["stepped_back"] = n


@then('every record of "{job:Name}" is stamped no earlier than the one before it')
def stamps_never_go_back(context, job):
    w = context.world
    rp.of_job(w, job)
    records = sorted(rp.read_log(w).records, key=lambda r: r["seq"])
    back = rp.stamped_back(records)
    assert not back, (f"{len(back)} records of {job} are stamped before the one before them "
                      f"(FS-562): " + "; ".join(back[:10]))


@then('the report of "{job:Name}" gives its waiting on people as zero seconds or more')
def waiting_not_negative(context, job):
    w = context.world
    rp.of_job(w, job)
    w.settle()
    report = w.api.view(job=w.job_id, show="report")
    if not isinstance(report, dict):
        raise AssertionError(f"the report of {job} is {report!r}, not a report")
    seconds = number(report, "waiting", "seconds")
    negative = rp.negative_seconds({"waiting": report.get("waiting"),
                                    "questions": report.get("questions")})
    assert seconds >= 0 and not negative, (
        f"the report of {job} gives waiting.seconds {seconds}, and negative durations at "
        f"{negative} (FS-562): waiting {report.get('waiting')}, questions {report.get('questions')}")
