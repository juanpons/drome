# SPDX-License-Identifier: Apache-2.0
"""A cancelled job ends what it still runs (issue #129, FS-435, BS-368): the attempt still running
recorded `cancelled` with its unit stopped, and its model request closed, which the test model
sees (support/cancellation.py). The cancellation itself is job_log.py's step, and the job's status
reports.py's. From fixes-5 (issue #147, BS-394), a job stopped at its deadline ends them the same
way, and its open request is recorded and settled; "within n seconds" then counts from the moment
the test clock was moved (test/steps/losers.py)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then  # noqa: E402

from doubles import tm  # noqa: E402
from support import cancellation as cn  # noqa: E402
from support import limits as lm  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import moment  # noqa: E402

RECORD_WAIT = 10.0  # how long after the attempt had to end its open request may take to be recorded


@given('"{model:Name}" streams its answer one chunk every {n:d} seconds')
def streams_slowly(context, model, n):
    """Every response of `model` sends one chunk, then waits `n` seconds before the next, watching
    for its client closing the connection (tm's control `slow`)."""
    w = context.world
    if model not in w.doubles:
        raise AssertionError(f"the scenario registered no test model {model}")
    w.slow[model] = n
    w.model_setup.append((model, "slow", {"seconds": n}))


@then('within {n:d} seconds the attempt of "{node:Name}" is recorded "{outcome:Name}", with its unit '
      'stopped')
def attempt_ended_within(context, n, node, outcome):
    """Within `n` seconds of the cancellation, on the wall clock: the attempt the node was running
    has an attempt-ended record with `outcome`, view(show='state') gives it so, and client.units() lists
    its unit `stopped` or `removed`."""
    w = context.world
    w.within = n
    a = cn.attempt_of(w, node)

    def ask():
        ended = [r["body"].get("outcome") for r in w.log().kind("attempt-ended", attempt=a)]
        info = [x.get("outcome") for x in w.node_info(node).get("attempts") or []
                if x.get("attempt") == a]
        units = {w.unit_id(u): u.get("state") for u in w.units() if u.get("attempt") == a}
        done = (ended[-1:] == [outcome] and info == [outcome] and units
                and all(s in ("stopped", "removed") for s in units.values()))
        return done, (ended, info, units)

    done, seen = cn.until(w, f"the attempt {a} of {node} {outcome}", ask, cn.deadline(w))
    if not done:
        ended, info, units = seen
        raise AssertionError(
            f"{n} s after the cancellation, the attempt {a} of {node} has ended "
            f"{ended or 'never'} in the log, view(show='state') gives it {info or 'nothing'}, and its "
            f"units are {units or 'none listed'}; the scenario expects {outcome!r} with its unit "
            "stopped")


NODE_WAIT = 30.0  # how long a node is waited for to be recorded cancelled once its job has ended


def node_cancelled_at(w, node):
    """When `node` was cancelled, on the wall clock: the cancellation of its job, when the scenario
    recorded one; otherwise the moment of its first `node` record with the state `cancelled`, which
    its job's discharge appends (FS-262, FS-507), waited for NODE_WAIT seconds."""
    if w.cancelled_at is not None:
        return w.cancelled_at

    def cancelled():
        return [r for r in w.log().kind("node", node=node) if r["body"].get("state") == "cancelled"]
    try:
        found = w.wait_for(f"{node} recorded cancelled", cancelled, NODE_WAIT)
    except AssertionError:
        states = [r["body"].get("state") for r in w.log().kind("node", node=node)]
        job = w.job() or {}
        raise AssertionError(f"{node} was never recorded cancelled: its node records give the states "
                             f"{states}, and its job is {job.get('state')!r}, "
                             f"{job.get('outcome')!r}") from None
    at = found[0].get("at")
    w.cancelled_at = moment(at) if at else time.time()
    return w.cancelled_at


@then('within {n:d} seconds the attempt of "{node:Name}" is recorded "{outcome:Name}"')
def attempt_recorded_within(context, n, node, outcome):
    """Within `n` seconds of the node's cancellation, on the wall clock (fixes-14, FS-725): the
    node's attempt has an attempt-ended record with `outcome`, and view(show='state') gives it so.
    Its attempt may have handed over its output, with its contract undecided, so no unit of its own
    is looked for; a Check's unit is the next step's."""
    w = context.world
    w.within = n
    a = cn.attempt_of(w, node)
    node_cancelled_at(w, node)

    def ask():
        ended = [r["body"].get("outcome") for r in w.log().kind("attempt-ended", attempt=a)]
        info = [x.get("outcome") for x in w.node_info(node).get("attempts") or []
                if x.get("attempt") == a]
        return (ended[-1:] == [outcome] and info == [outcome]), (ended, info)

    done, seen = cn.until(w, f"the attempt {a} of {node} {outcome}", ask, cn.deadline(w))
    if not done:
        ended, info = seen
        raise AssertionError(
            f"{n} s after {node} was cancelled, its attempt {a} has ended {ended or 'never'} in the "
            f"log, and view(show='state') gives it {info or 'nothing'}; the scenario expects "
            f"{outcome!r}")


@then('the open request of "{node:Name}" is recorded as an error response holding what "{model:Name}" '
      'sent, and settled')
def open_request_recorded(context, node, model):
    """The model request of the attempt "<node> is running" waited for whose stream drome closed
    (#147; ARCHITECTURE.md, "drome's API, for issues #146, #147 and #148"): by the time the
    attempt had to be ended, its call has one `response` record marked as an error, whose content
    holds every frame tm wrote before the close and nothing tm did not write, and one
    `settlement`; and its detail is answered."""
    w = context.world
    if model not in w.doubles:
        raise AssertionError(f"the scenario registered no test model {model}")
    a = cn.attempt_of(w, node)

    def closed():
        return [e for e in cn.model_requests(w, model)
                if (e.get("body") or {}).get("user") == a and e.get("closed") and not e.get("completed")]

    def ask():
        log = w.log()
        calls = lm.model_calls(log, a, "step")
        call = calls[-1] if calls else None
        seen = (call, log.responses(call) if call else [], log.settlements(call) if call else [])
        return bool(call and seen[1] and seen[2] and closed()), seen

    done, seen = cn.until(w, f"the open request of {node} recorded", ask,
                          max(cn.deadline(w), time.time()) + RECORD_WAIT)
    log = w.log()
    calls = lm.model_calls(log, a, "step")
    if not done:
        call, responses, settled = seen or (None, [], [])
        raise AssertionError(
            f"the attempt {a} of {node} has the step requests {calls or 'none'} in the log; the last, "
            f"{call}, has {len(responses)} response and {len(settled)} settlement records, and "
            f"{model} saw {len(closed())} of its streams closed; the scenario expects the open "
            "request recorded as an error response and settled")
    call = calls[-1]
    entry = closed()[-1]
    problems = []
    responses = log.responses(call)
    if len(responses) != 1 or responses[0]["body"].get("error") is not True:
        problems.append(f"its response records are {[r['body'] for r in responses]}, not one "
                        "marked as an error")
    else:
        data = w.api.artifact(responses[0]["body"].get("content"))
        sent = lm.sent_bytes(entry)
        whole = tm.stream_bytes(entry.get("chunks") or [])
        if not (data.startswith(sent) and whole.startswith(data)):
            problems.append(f"its recorded response is {len(data)} bytes, {data[:200]!r}; {model} "
                            f"wrote {len(sent)} bytes before the close, {sent[:200]!r}")
    if len(log.settlements(call)) != 1:
        problems.append(f"it has {len(log.settlements(call))} settlement records, not one")
    detail = w.api.detail_resolution(w.job_id, call)
    if "data" not in detail:
        problems.append(f"its detail is not answered: {detail}")
    assert not problems, f"of the request {call} of {node}'s attempt {a}: " + "; ".join(problems)


@then('"{model:Name}" saw its stream closed by drome')
def stream_closed(context, model):
    """A request of `model` whose connection drome closed before [DONE], by the time the attempt
    had to be ended: tm records it "closed", and none was answered in full."""
    w = context.world
    if model not in w.doubles:
        raise AssertionError(f"the scenario registered no test model {model}")

    def ask():
        got = cn.model_requests(w, model)
        return [e for e in got if e.get("closed") and not e.get("completed")], got

    done, seen = cn.until(w, f"{model}'s stream closed", ask, cn.deadline(w))
    if not done:
        shown = [{k: e.get(k) for k in ("n", "sent", "completed", "closed", "broken")}
                 for e in seen or []]
        raise AssertionError(f"{model} saw no stream closed by drome by the deadline: its requests "
                             f"were {shown or 'none'}")
