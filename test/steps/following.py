# SPDX-License-Identifier: Apache-2.0
"""Following without the model asking (BEHAVIOUR-SPECS.md, 10.6; ARCHITECTURE.md, "Reads that wait as
tasks"): to a client that declares MCP's tasks, `drome mcp` answers `messages` with `wait`, and
`view` of a job's status with `wait`, with a task; a client that declares none is answered as
before. The clients, c1 and j1 are support/mcp_clients.py's.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import ext_tools as xt  # noqa: E402
from support import mcp_clients as mc  # noqa: E402
from support import types  # noqa: E402,F401

AREA = "10.6"
POLL = 2.0          # the tasks' poll interval, which the test's client keeps
END_WAIT = 40.0     # the longest a task is asked about once what it waits for has happened


def get(w, task):
    return mc.ask(w, "modern", "tasks/get", {"taskId": task})


def task_of(got, what):
    result = mc.result_of(got, what)
    if result.get("resultType") != "task" or not result.get("taskId"):
        raise AssertionError(f"{what} was answered {mc.said(got)}, not a task")
    return result


def follow(w, task, until, act=None, act_at=None, t0=None):
    """Asks about `task` every POLL seconds, each answer kept with when it came, until its status is
    terminal or END_WAIT has passed since `act` ran; `act` runs once, `act_at` seconds after `t0`."""
    seen, acted = [], None
    t0 = t0 if t0 is not None else time.monotonic()
    while True:
        if act is not None and acted is None and time.monotonic() - t0 >= (act_at or 0):
            act()
            acted = time.monotonic()
        got = get(w, task)
        result = got.get("result") or {}
        seen.append({"at": time.monotonic(), "status": result.get("status"), "got": got,
                     "after_act": acted is not None})
        if result.get("status") in until or got.get("error"):
            break
        if acted is not None and time.monotonic() - acted > END_WAIT:
            break
        time.sleep(POLL if acted is None else 0.5)
    return seen, acted


# --- BS-777


@when('a modern client that declares tasks calls "messages" on "{c:Name}" after {n:d} with a wait of {seconds:d} '
      'seconds, and "{text:Name}" is posted to "{same:Name}" {later:d} seconds later')
def reads_as_task(context, c, n, seconds, text, same, later):
    w = context.world
    xt.require(w, AREA)
    mc.conversation(w, c)
    s = mc.state(w)
    s["first"] = got = mc.call(w, "modern", "messages", mc.messages_args(c, n, seconds), tasks=True)
    s["text"], s["later"] = text, later
    result = got.get("result") or {}
    if result.get("resultType") != "task":
        mc.post(w, c, text)
        return   # the Then steps say what it was answered instead
    s["seen"], s["posted"] = follow(w, result["taskId"], ("completed", "failed", "cancelled"),
                                    act=lambda: mc.post(w, c, text), act_at=later, t0=got["sent"])


@then('the call was answered at once with a task whose lifetime is null and whose poll interval is 2,000 ms')
def answered_with_task(context):
    got = mc.state(context.world)["first"]
    t = task_of(got, "the call")
    problems = []
    if got["took"] > mc.AT_ONCE:
        problems.append(f"it was answered after {got['took']:.1f} s")
    if "ttlMs" not in t or t["ttlMs"] is not None:
        problems.append(f"its ttlMs is {t.get('ttlMs', 'absent')!r}")
    if t.get("pollIntervalMs") != 2000:
        problems.append(f"its pollIntervalMs is {t.get('pollIntervalMs')!r}")
    if t.get("status") != "working":
        problems.append(f"its status is {t.get('status')!r}")
    xt.no_problems(f"the task {json.dumps(t)[:400]}", problems)


@then('"tasks/get" answered "working" until the post, and then "completed" with the message "{text:Name}"')
def working_then_completed(context, text):
    s = mc.state(context.world)
    seen = s.get("seen") or []
    if not seen:
        raise AssertionError("the call was answered with no task, so nothing was asked about")
    before = [x for x in seen if not x["after_act"]]
    last = seen[-1]
    problems = []
    if not before:
        problems.append("no tasks/get was answered before the post")
    if any(x["status"] != "working" for x in before):
        problems.append(f"before the post it answered {[x['status'] for x in before]}")
    if last["status"] != "completed":
        problems.append(f"after the post it answered {[x['status'] for x in seen if x['after_act']]}")
    else:
        result = (last["got"]["result"] or {}).get("result") or {}
        doc = mc.json_of(result) or {}
        texts = json.dumps(doc.get("messages"))
        if text not in texts or result.get("isError"):
            problems.append(f"its result holds {mc.text_of(result)[:300]!r}, not the message {text}")
        took = last["at"] - s["first"]["sent"]
        if took < s["later"]:
            problems.append(f"it completed {took:.1f} s after the call, before the {s['later']} s of the post")
    xt.no_problems("the task of the read", problems)


# --- BS-778


@given('the job "{job:Name}" runs "{first:Name}" and then "{second:Name}"')
def job_of_two(context, job, first, second):
    w = context.world
    xt.require(w, AREA)
    xt.state(w)
    mc.gated_job(w, job, first, second)


@when('a modern client that declares tasks calls "view" on "{job:Name}" showing its status with wait, while '
      '"{node:Name}" runs, and again once "{same:Name}" has succeeded')
def views_as_task(context, job, node, same):
    w = context.world
    xt.require(w, AREA)
    mc.start_job(w)
    s = mc.state(w)
    s["first"] = got = mc.call(w, "modern", "view", mc.view_args(w), tasks=True)
    result = got.get("result") or {}
    if result.get("resultType") == "task":
        s["before"] = get(w, result["taskId"])
        s["seen"], s["released"] = follow(w, result["taskId"], ("completed", "failed", "cancelled"),
                                          act=lambda: mc.release(w), act_at=0)
        s["state_then"] = mc.node_state(w, node)
    else:
        mc.release(w)
    mc.succeeded(w)
    s["second"] = mc.call(w, "modern", "view", mc.view_args(w), tasks=True)


def node_in(view, node):
    """The state the view gives `node`, wherever it lists its nodes, or None."""
    if isinstance(view, dict):
        nodes = view.get("nodes")
        if isinstance(nodes, dict) and isinstance(nodes.get(node), dict):
            return nodes[node].get("state")
        if isinstance(nodes, list):
            for n in nodes:
                if isinstance(n, dict) and n.get("name") == node:
                    return n.get("state")
        for v in view.values():
            got = node_in(v, node)
            if got is not None:
                return got
    return None


@then('the first call was answered with a task that completed when the state of "{node:Name}" changed, its '
      'result the view at that moment')
def first_was_task(context, node):
    w = context.world
    s = mc.state(w)
    task_of(s["first"], "the first call")
    seen = s.get("seen") or []
    problems = []
    before = (s["before"].get("result") or {}).get("status")
    if before != "working":
        problems.append(f"while {node} ran and nothing changed, tasks/get answered {before!r}")
    if not seen or seen[-1]["status"] != "completed":
        problems.append(f"once {node} was let go, it answered {[x['status'] for x in seen]}")
    else:
        result = (seen[-1]["got"]["result"] or {}).get("result") or {}
        view = mc.json_of(result)
        if not isinstance(view, dict) or result.get("isError"):
            problems.append(f"its result is {mc.text_of(result)[:300]!r}, not a view")
        elif node_in(view, node) in ("running", "admitted"):
            problems.append(f"its view gives {node} the state {node_in(view, node)!r}: "
                            f"{json.dumps(view)[:400]}")
    xt.no_problems("the task of the view", problems)


@then('the second call was answered at once with the view, and with no task')
def second_at_once(context):
    s = mc.state(context.world)
    got = s["second"]
    result = mc.result_of(got, "the second call")
    problems = []
    if got["took"] > mc.AT_ONCE:
        problems.append(f"it was answered after {got['took']:.1f} s")
    if result.get("resultType") != "complete" or result.get("taskId"):
        problems.append(f"its result type is {result.get('resultType')!r}")
    if not isinstance(mc.json_of(result), dict) or result.get("isError"):
        problems.append(f"it holds {mc.text_of(result)[:300]!r}, not a view")
    xt.no_problems(f"the second call, {mc.said(got)}", problems)


# --- BS-779


@given('a modern client that declares tasks called "messages" on "{c:Name}" after {n:d} with a wait of '
       '{seconds:d} seconds')
def called_as_task(context, c, n, seconds):
    w = context.world
    xt.require(w, AREA)
    mc.conversation(w, c)
    got = mc.call(w, "modern", "messages", mc.messages_args(c, n, seconds), tasks=True)
    mc.state(w)["task"] = task_of(got, "the call")["taskId"]


@when('the client sends "tasks/cancel" for the task, then "tasks/get" for it and for the task "{other:Name}"')
def cancels_and_asks(context, other):
    w = context.world
    s = mc.state(w)
    s["cancel"] = mc.ask(w, "modern", "tasks/cancel", {"taskId": s["task"]})
    s["after"] = get(w, s["task"])
    s["other"] = get(w, other)


@then('the cancel is acknowledged and the task\'s status is "{status:Name}"')
def cancel_acknowledged(context, status):
    s = mc.state(context.world)
    mc.result_of(s["cancel"], "the cancel")
    got = mc.result_of(s["after"], "the tasks/get")
    if got.get("status") != status:
        raise AssertionError(f"the task's status is {got.get('status')!r}, not {status}: {mc.said(s['after'])}")


@then('the "tasks/get" for "{other:Name}" is answered with the error {code:d}')
def unknown_task(context, other, code):
    got = mc.state(context.world)["other"]
    if (got.get("error") or {}).get("code") != code:
        raise AssertionError(f"the tasks/get for {other} was answered {mc.said(got)}, not the error {code}")


# --- BS-780


@given('the job "{job:Name}" is running')
def job_running(context, job):
    w = context.world
    xt.require(w, AREA)
    xt.state(w)
    mc.gated_job(w, job, "n1")
    mc.start_job(w)


def plain_reads(context, kind, c, n, seconds, job):
    w = context.world
    xt.require(w, AREA)
    if job != w.job_name:
        raise AssertionError(f"the scenario's job is {w.job_name}, not {job}")
    mc.conversation(w, c)
    s = mc.state(w)
    s["seconds"] = seconds
    s["read"] = mc.call(w, kind, "messages", mc.messages_args(c, n, seconds))
    s["states before"] = node_states(w)
    s["view"] = mc.call(w, kind, "view", mc.view_args(w))
    s["states after"] = node_states(w)


def node_states(w):
    """{node: its state} of the scenario's job, as drome's API gives it now."""
    return {n: (v or {}).get("state") for n, v in ((w.job() or {}).get("nodes") or {}).items()}


@when('a legacy client calls "messages" on "{c:Name}" after {n:d} with a wait of {seconds:d} seconds, and '
      '"view" on "{job:Name}" showing its status with wait')
def legacy_plain(context, c, n, seconds, job):
    plain_reads(context, "legacy", c, n, seconds, job)


@when('a modern client that declares no tasks calls "messages" on "{c:Name}" after {n:d} with a wait of '
      '{seconds:d} seconds, and "view" on "{job:Name}" showing its status with wait')
def modern_plain(context, c, n, seconds, job):
    plain_reads(context, "modern", c, n, seconds, job)


@then('"messages" is answered after {seconds:d} seconds with no messages, and "view" not before the next '
      'change of a node\'s state or {most:d} seconds')
def answered_as_before(context, seconds, most):
    """FS-798 as amended, FS-970: the view of a running job whose node is held at its gate, so
    that no node's state changes, is held for `most` seconds and then answered; were a state to
    change meanwhile, it could be answered sooner."""
    s = mc.state(context.world)
    problems = mc.held_read_problems(s["read"], seconds)
    view = mc.result_of(s["view"], "the view")
    took = s["view"]["took"]
    changed = s["states before"] != s["states after"]
    if not changed and took < most:
        problems.append(f"view was answered after {took:.1f} s, while no node's state changed "
                        f"({s['states before']})")
    if took > most + 8:
        problems.append(f"view was answered after {took:.1f} s, not by {most} s")
    if view.get("isError") or not isinstance(mc.json_of(view), dict):
        problems.append(f"view holds {mc.text_of(view)[:300]!r}, not a view")
    xt.no_problems("the two reads", problems)


@then('no result\'s type is "{kind:Name}"')
def no_result_typed(context, kind):
    """Of BS-780's two reads, or of BS-968's three views (test/steps/session_surface.py)."""
    s = mc.state(context.world)
    whats = ("first", "second", "third") if "third" in s else ("read", "view")
    typed = [what for what in whats if (s[what].get("result") or {}).get("resultType") == kind]
    if typed:
        raise AssertionError(f"the {' and the '.join(typed)} were answered with a {kind}")
