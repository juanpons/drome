# SPDX-License-Identifier: Apache-2.0
"""A unit that stands at its memory limit (BEHAVIOUR-SPECS.md, 7.13; ARCHITECTURE.md, "drome's API, from
area 7.13"), in batch fixes-15: drome asks the session, then the owner, about a running attempt whose
unit stands at its memory limit, ends the attempt on the response "end", and records the unit's
memory when an attempt is stopped at its run-time limit.

How the scenarios are set up is support/unit_memory.py's docstring. "<node> is a program node
declaring 1 GiB of memory, and <node> is running" is area 7.11's step (steps/host_memory.py); "the
session responds to the request of … with …" is area 4.8's (steps/requests_to.py), which answers
this area's question when the scenario is this area's.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import requests_to as rq  # noqa: E402
from support import resources as rs  # noqa: E402
from support import types  # noqa: E402,F401
from support import unit_memory as um  # noqa: E402
from support.records import moment  # noqa: E402


def no_problems(problems, what):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- the node, and what drome reads of its unit


@given('"{node:Name}" is a program node declaring {n:d} GiB of memory and a run-time limit of {s:d} '
       'seconds, and "{same:Name}" is running')
def memory_and_limit_running(context, node, n, s, same):
    if same != node:
        raise AssertionError(f"the scenario's node running is {node}, not {same}")
    um.running_node(context.world, node, n, s)
    um.state(context.world)["limit"] = (n * 1024, s)


@given('drome reads the unit of "{node:Name}" as standing at its limit for {s:d} seconds')
@when('drome reads the unit of "{node:Name}" as standing at its limit for {s:d} seconds')
def reads_at_limit(context, node, s):
    um.reads_for(context.world, node, "at-limit", s)


@when('drome reads the unit of "{node:Name}" as standing at its limit for {s:d} seconds more')
def reads_at_limit_more(context, node, s):
    um.reads_more(context.world, node, s)


@when('drome reads the unit of "{node:Name}" as at its limit with half of it file cache for {s:d} '
      'seconds')
def reads_file_cache(context, node, s):
    um.reads_for(context.world, node, "file-cache", s)


@given('from {t:d} seconds on drome reads the unit of "{node:Name}" as standing at its limit, and its '
       'question is answered "{response:Name}"')
def from_then_at_limit(context, t, node, response):
    """The clock moved to `t` s after the attempt started; the reading set; the clock moved on until
    the readings span the 60 seconds and 10 more (270 s for 200), when the question is answered."""
    w = context.world
    um.require(w)
    a, _ = um.running(w, node)
    start = um.started_at(w, a)
    um.move_to(w, start + t)
    um.set_reading(w, node, "at-limit")
    um.move_to(w, start + t + 70)
    q = um.wait_question(w, node)
    if q is None:
        raise AssertionError(f"{node} has no question about its memory {t + 70} s after it started, its "
                             f"unit read as standing at its limit from {t} s: its open questions are "
                             f"{um.open_questions(w, node)}")
    um.state(w)["question"] = q.get("question")
    entry = um.respond(w, node, response)
    if entry["got"]["refused"]:
        raise AssertionError(f"the session's response {response!r} to {q.get('question')} was refused"
                             f"{um.response_told(w)}")


@given('drome never reads the unit of "{node:Name}" as at its limit')
def never_at_limit(context, node):
    w = context.world
    um.require(w)
    um.running(w, node)
    um.state(w)["never"] = True


@when('{s:d} seconds have passed on the test clock since "{node:Name}" started')
def seconds_since_started(context, s, node):
    w = context.world
    a, _ = um.running(w, node)
    um.move_to(w, um.started_at(w, a) + s)
    um.wait_ended(w, a)


# --- BS-718: the question


@then('"{node:Name}" has exactly {n:d} open question, naming {mib:d} MiB and {s:d} seconds, with the '
      'options "{a:Name}" and "{b:Name}"')
def exactly_naming_options(context, node, n, mib, s, a, b):
    w = context.world
    um.wait_question(w, node)
    qs = um.open_questions(w, node)
    assert len(qs) == n, f"{node} has {len(qs)} open questions, {qs}; the scenario expects {n}"
    mine = [q for q in qs if um.is_memory_question(q)]
    assert mine, f"the open questions of {node}, {qs}, hold none about its memory (<attempt>-memory)"
    q = mine[0]
    um.state(w)["question"] = q.get("question")
    no_problems(um.question_problems(w, q, mib, s, (a, b)), f"the question {q.get('question')}")


@then('the question is offered to "{who:Name}"')
def question_offered_to(context, who):
    w = context.world
    qid = um.noted_question(w, w.node_name)
    try:
        w.wait_for(f"{qid} offered to {who}", lambda: who in um.offered_to(w, qid), um.ASK_WAIT)
    except AssertionError:
        raise AssertionError(f"{qid} is offered to {um.offered_to(w, qid) or 'nobody'}, not {who}") from None


@then("the session's read of the requests holds its entry")
def session_read_holds(context):
    w = context.world
    qid = um.noted_question(w, w.node_name)
    found = rq.items(w, rq.read(w, rq.MCP, "session"), "the session's read of the requests")
    mine = rq.entries_of(found, qid)
    assert len(mine) == 1, (f"the session's read of the requests gives the entries (question, to) "
                            f"{rq.described(found)}, not one of {qid}")


@then('the attempt of "{node:Name}" is still running, and "{same:Name}" is not blocked')
def still_running_not_blocked(context, node, same):
    w = context.world
    if same != node:
        raise AssertionError(f"the scenario's node is {node}, not {same}")
    problems = um.still_running_problems(w, node)
    got = rs.node_info(w, node).get("state")
    if got == "blocked":
        problems.append(f"{node} is blocked, with the open questions {um.open_questions(w, node)}")
    no_problems(problems, f"{node}{um.response_told(w)}")


@then('after {s:d} seconds more "{node:Name}" still has exactly {n:d} open question')
def after_more_still(context, s, node, n):
    w = context.world
    qid = um.noted_question(w, node)
    um.reads_more(w, node, s)
    time.sleep(um.QUIET)
    qs = um.open_questions(w, node)
    raised = [r["body"].get("question") for r in w.log().kind("question") if um.is_memory_question(r["body"])]
    assert len(qs) == n and len(set(raised)) == 1, (
        f"{s} s later {node} has the open questions {qs}, and the memory questions raised are {raised}; "
        f"the scenario expects {n}, {qid}")


# --- BS-719: the response


@then('the attempt of "{node:Name}" is recorded failed with class "{cls:Name}", its reason beginning '
      '"{text:Name}", its unit removed, and "{same:Name}" is blocked')
def failed_reason_removed_blocked(context, node, cls, text, same):
    w = context.world
    if same != node:
        raise AssertionError(f"the scenario's node is {node}, not {same}")
    a, _ = um.running(w, node)
    body = um.wait_ended(w, a)
    assert body is not None, (f"{a} has not ended: {um.still_running_problems(w, node) or 'it runs'}"
                              f"{um.response_told(w)}")
    got = (body.get("outcome"), body.get("class"), body.get("classSource"))
    assert got == ("failed", cls, "structural"), (
        f"{a} ended {got}; the scenario expects failed, {cls}, structural{um.response_told(w)}")
    reason = um.reason_of(w, body)
    assert isinstance(reason, str) and reason.startswith(text), (
        f"the reason of {a} is {reason!r}, which does not begin {text!r}")
    left = um.units_removed(w, a)
    assert not left, f"the unit of {a} is not removed: {left}"
    assert um.wait_blocked(w, node), f"the state of {node} is {rs.node_info(w, node).get('state')!r}, not blocked"


@then('the attempt of "{node:Name}" is still running, and "{same:Name}" has no open question')
def still_running_no_question(context, node, same):
    w = context.world
    if same != node:
        raise AssertionError(f"the scenario's node is {node}, not {same}")
    problems = um.still_running_problems(w, node)
    qs = um.open_questions(w, node)
    if qs:
        problems.append(f"it has the open questions {qs}")
    no_problems(problems, f"{node}{um.response_told(w)}")


# --- BS-720: file cache raises no question


@then('"{node:Name}" has no open question')
def has_no_open_question(context, node):
    w = context.world
    time.sleep(um.QUIET)
    qs = um.open_questions(w, node)
    assert not qs, f"{node} has the open questions {qs}"


# --- BS-721: an attempt stopped at its run-time limit records its unit's memory


@then('the attempt of "{node:Name}" is recorded failed with class "{cls:Name}" at its run-time limit, '
      'its "{field:Name}" giving "{a:Name}" {x:d} and "{b:Name}" {flag:Word}')
def failed_at_limit_memory(context, node, cls, field, a, x, b, flag):
    w = context.world
    if flag not in ("true", "false"):
        raise AssertionError(f"{b} is true or false, not {flag}")
    attempt, _ = um.running(w, node)
    body = um.wait_ended(w, attempt, timeout=1.0)
    assert body is not None, f"{attempt} has not ended: {um.still_running_problems(w, node) or 'it runs'}"
    got = (body.get("outcome"), body.get("class"))
    assert got == ("failed", cls), f"{attempt} ended {got}, reason {um.reason_of(w, body)!r}; the scenario expects failed, {cls}"
    _, limit = um.state(w).get("limit") or (None, None)
    ended_at = [r for r in rs.ended(w, attempt)][-1].get("at")
    if limit and ended_at:
        ran = moment(ended_at) - um.started_at(w, attempt)
        assert ran >= limit - 1, f"{attempt} was stopped {ran:.0f} s after it started, before its {limit} s"
    memory = body.get(field)
    want = {a: x, b: flag == "true"}
    have = {k: memory.get(k) for k in want} if isinstance(memory, dict) else memory
    assert have == want, f"the record ending {attempt} gives {field} {memory!r}, not {want}: {body}"
    um.state(w)["ended_memory"] = (x, flag == "true")


@then('the question "{node:Name}" then raises says the same')
def question_says_same(context, node):
    w = context.world
    got = um.state(w).get("ended_memory")
    if got is None:
        raise AssertionError(f"the record ending the attempt of {node} was not read before this step")
    limit_mib, at_limit = got
    assert um.wait_blocked(w, node), f"the state of {node} is {rs.node_info(w, node).get('state')!r}, not blocked"
    q = um.limit_question(w, node)
    assert q is not None, f"{node} is blocked with no open question but {um.open_questions(w, node)}"
    needed = um.described(w, q)["needed"]
    said = ("stood at its memory limit of {0} MiB" if at_limit else "peaked at … of {0} MiB").format(limit_mib)
    assert um.says_memory(needed, at_limit, limit_mib), (
        f"the question {q.get('question')} says {needed!r}, not that the unit {said}")
