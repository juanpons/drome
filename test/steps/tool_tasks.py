# SPDX-License-Identifier: Apache-2.0
"""A call the tool keeps running (BEHAVIOUR-SPECS.md, 10.2; ARCHITECTURE.md, "A kept run"): the Tool
`slow` of the modern test tool server answers a call with a task whose course the step plans
(doubles/toolserver.py, control `task`); the server records each `tools/call`, `tasks/get` and
`tasks/cancel` with its time and headers.

- A planned task's poll interval is 250 ms unless the step gives one, so that a scenario does not
  wait drome's default of five seconds between two answers.
- "Is stopped and started" stops the scenario's drome once it has asked about the task, and starts
  it over the same state, as area 1.1's restarts do; the task is then let complete.
- "The job's log holds, for that call" reads the records naming the call's id and holding a
  `message`: `task-status`, as ARCHITECTURE names them at this writing, or any kind whose name
  holds "status".
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import ext_tools as xt  # noqa: E402
from support import outputs as op  # noqa: E402
from support import types  # noqa: E402,F401
from support import waits  # noqa: E402
from support.records import Log  # noqa: E402

AREA = "10.2"
POLL = 250
ASKED_WAIT = 60.0


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


def plan(w, **fields):
    xt.require(w, AREA)
    fields.setdefault("pollIntervalMs", POLL)
    xt.server(w).control("task", fields)
    xt.state(w)["plan"] = fields


def working(message=None):
    step = {"status": "working"}
    if message is not None:
        step["statusMessage"] = message
    return step


def gets(w):
    return xt.received(w, "tasks/get")


def cancels(w):
    return xt.received(w, "tasks/cancel")


def the_call(w):
    # Read again until the server has received it (issue #330, BS-758: under load drome's call
    # came after the When step had settled).
    calls = waits.until(w, lambda: xt.received(w, "tools/call"), bool)
    if len(calls) != 1:
        raise AssertionError(f"the server received {len(calls)} tools/call, not one: "
                             f"{xt.summary(xt.server(w).received())}")
    return calls[0]


def task_id(w):
    tid = the_call(w).get("answeredTask")
    if not tid:
        raise AssertionError("the server answered the call with no task: the call did not declare the "
                             f"tasks extension ({json.dumps(the_call(w).get('meta'))[:300]})")
    return tid


def call_record(w):
    node = w.node_name
    found = xt.calls_of(w, node, xt.SLOW)
    if len(found) != 1:
        raise AssertionError(f"the job's log holds {len(found)} intents of {node}'s calls of {xt.SLOW}, not "
                             f"one; {op.node_story(w, node)}")
    return found[0][0]


# --- the Background, and the Tool's limits


@given('"{node:Name}" is an agent node on the test model granted the Tool "{tool:Name}" of the modern test tool '
       'server')
def background(context, node, tool):
    w = context.world
    the("Tool", tool, xt.SLOW)
    xt.endpoint_tool(w, tool, AREA)
    xt.agent(w, node, tool)


@given('the Tool "{tool:Name}" declares a timeout of {seconds:d} seconds')
def declares_timeout(context, tool, seconds):
    xt.endpoint_tool(context.world, tool, AREA, timeoutSeconds=seconds)


@given('the Tool "{tool:Name}" declares a timeout of {seconds:d} seconds and a run-time limit of {limit:d} seconds')
def declares_limits(context, tool, seconds, limit):
    w = context.world
    xt.endpoint_tool(w, tool, AREA, timeoutSeconds=seconds, maxRunSeconds=limit)
    xt.fails_once(w)


# --- the task's course


@given('a task of the test tool has a poll interval of {ms:d} ms and completes at its third "tasks/get"')
def completes_at_third(context, ms):
    plan(context.world, pollIntervalMs=ms, gets=[working("at work"), working("at work")],
         then={"status": "completed"})


@given('a task of the test tool stays "working" until the step ends it')
def stays_working(context):
    plan(context.world, hold=True)


@given('a task of the test tool works for {seconds:d} seconds and then completes')
def works_for(context, seconds):
    plan(context.world, workSeconds=seconds, pollIntervalMs=500)


@given('a task of the test tool ends "failed" with the error {code:d}')
def ends_failed(context, code):
    w = context.world
    plan(w, gets=[working(), {"status": "failed", "error": {"code": code, "message": "the task's server broke"}}])
    xt.fails_once(w)


@given('a task of the test tool answers its second "tasks/get" with the error {code:d}')
def lost(context, code):
    w = context.world
    plan(w, gets=[working(), {"rpcError": code}], then={"rpcError": code})
    xt.fails_once(w)


@given('a task of the test tool ends "cancelled" with no cancel from drome')
def ends_cancelled(context):
    w = context.world
    plan(w, gets=[working(), {"status": "cancelled"}])
    xt.fails_once(w)


@given('a task of the test tool answers the status messages "{a:Name}", "{b:Name}" and "{c:Name}", and then '
       'completes')
def status_messages(context, a, b, c):
    plan(context.world, gets=[working(a), working(b), working(c)], then={"status": "completed"})


@given('a task of the test tool answers its second "tasks/get" with the status "input_required" and an elicitation')
def asks_input(context):
    w = context.world
    plan(w, gets=[working()], then={"status": "input_required"})
    xt.fails_once(w)


# --- the calls


def call_and_wait_asked(w, tool, node):
    """The job applied with tm's one call of `tool`, and drome seen to ask about its task."""
    xt.require(w, AREA)
    xt.declare_calls(w, node, tool, 1)
    w.ensure_applied()
    try:
        w.wait_for("a tasks/get reached the server", lambda: gets(w), ASKED_WAIT)
    except AssertionError as e:
        raise AssertionError(f"{e}: it received {xt.summary(xt.server(w).received())}; "
                             f"{op.node_story(w, node)}") from None


@when('the test model calls "{tool:Name}" once on "{node:Name}", drome is stopped and started, and then the task '
      'completes')
def restart_between(context, tool, node):
    w = context.world
    call_and_wait_asked(w, tool, node)
    s = xt.state(w)
    w.drome.stop()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w._api = None
    s["restarted"] = time.time()
    time.sleep(1.0)   # nothing asks meanwhile: what comes after is the started drome's
    w.drome.start()
    w.first_answer = Log(w.first_answer_of(lambda api: api.raw.view(job=w.job_id, show="log")["records"]))
    try:
        w.wait_for("a tasks/get after the restart",
                   lambda: [e for e in gets(w) if e["at"] > s["restarted"]], ASKED_WAIT)
    except AssertionError:
        pass   # the Then step says it
    xt.server(w).control("end", {"status": "completed"})
    w.settle()


@when('the test model calls "{tool:Name}" once on "{node:Name}", and the job is cancelled')
def cancelled_meanwhile(context, tool, node):
    w = context.world
    call_and_wait_asked(w, tool, node)
    w.cancelled_at = time.time()
    w.api.cancel(job=w.job_id)
    try:
        w.wait_for("a tasks/cancel reached the server", lambda: cancels(w), 30.0)
    except AssertionError:
        pass   # the Then step says it
    time.sleep(8 * POLL / 1000.0)   # long enough for a tasks/get that should not come
    w.settle()


# --- what the server received


@then('the server received one "tools/call" declaring the tasks extension and three "tasks/get", each {ms:d} ms '
      'or more after the answer before it')
def asked_three_times(context, ms):
    w = context.world
    call = the_call(w)
    got = gets(w)
    problems = []
    if not call.get("declaresTasks"):
        problems.append("the tools/call did not declare the tasks extension")
    if len(got) != 3:
        problems.append(f"it received {len(got)} tasks/get")
    before = call
    for i, e in enumerate(got):
        gap = (e["at"] - before["answeredAt"]) * 1000
        if gap < ms:
            problems.append(f"tasks/get {i + 1} came {gap:.0f} ms after the answer before it")
        before = e
    xt.no_problems(f"the server received {xt.summary(xt.server(w).received())}", problems)


@then('each "tasks/get" carried the header "Mcp-Name" holding the task\'s id')
def gets_named(context):
    w = context.world
    tid = task_id(w)
    bad = [e.get("headers", {}).get("mcp-name") for e in gets(w)
           if e.get("headers", {}).get("mcp-name") != tid or e.get("taskId") != tid]
    if bad or not gets(w):
        raise AssertionError(f"the tasks/get of the task {tid} carried the Mcp-Name headers {bad}")


def result_text(w):
    return f"the result of the task {task_id(w)}"


@then('the result of the task reached "{node:Name}" as the call\'s result')
def task_result_reached(context, node):
    w = context.world
    if not xt.reached(w, result_text(w)):
        raise AssertionError(f"no request of {node} carries the task's result; {op.node_story(w, node)}")


@then("the job's log holds one intent and one settlement for the call")
def one_intent_one_settlement(context):
    w = context.world
    call = call_record(w)
    n = len(w.log().settlements(call))
    if n != 1:
        raise AssertionError(f"the job's log holds {n} settlements of the call {call}, not one")


@then('the server received one "tools/call" in all')
def one_call_in_all(context):
    the_call(context.world)


@then('it received a "tasks/get" for the same task after the restart')
def asked_after_restart(context):
    w = context.world
    tid, at = task_id(w), xt.state(w)["restarted"]
    after = [e for e in gets(w) if e["at"] > at]
    if not after or any(e.get("taskId") != tid for e in after):
        raise AssertionError(f"after the restart the server received the tasks/get of "
                             f"{[e.get('taskId') for e in after]}, not of the task {tid}")


def settled_with_result(w):
    call = call_record(w)
    text = xt.settled_text(w, call)
    if text is None:
        raise AssertionError(f"the call {call} did not settle; {op.node_story(w, w.node_name)}")
    if task_id(w) not in text:
        raise AssertionError(f"the call {call} settled with {text[:300]!r}, not the task's result")


@then("the call settled with the task's result")
def call_settled(context):
    settled_with_result(context.world)


@then("the call settles with the task's result")
def call_settles(context):
    settled_with_result(context.world)


@then('the server received one "tasks/cancel" and the attempt of "{node:Name}" failed with class "{cls:Name}"')
def cancelled_and_failed(context, node, cls):
    w = context.world
    problems = xt.failure_problems(w, node, cls)
    if len(cancels(w)) != 1:
        problems.append(f"the server received {len(cancels(w))} tasks/cancel")
    xt.no_problems(f"the attempt of {node}", problems)


@then('the server received one "tasks/cancel" naming the task')
def one_cancel(context):
    w = context.world
    tid = task_id(w)
    got = cancels(w)
    if len(got) != 1 or got[0].get("taskId") != tid:
        raise AssertionError(f"the server received the tasks/cancel of {[e.get('taskId') for e in got]}, not "
                             f"one of the task {tid}")


@then('it received no "tasks/get" after it')
def no_get_after_cancel(context):
    w = context.world
    got = cancels(w)
    if not got:
        raise AssertionError("the server received no tasks/cancel")
    late = [e for e in gets(w) if e["n"] > got[0]["n"]]
    if late:
        raise AssertionError(f"the server received {len(late)} tasks/get after the tasks/cancel")


@then('the attempt of "{node:Name}" failed with class "{cls:Name}" and the reason "{code:Name}", holding the '
      'task\'s id')
def failed_holding_task(context, node, cls, code):
    w = context.world
    xt.no_problems(f"the attempt of {node}", xt.failure_problems(w, node, cls, code, [task_id(w)]))


@then('the job\'s log holds, for that call, "{a:Name}" once and then "{b:Name}" once, each with a time')
def status_kept(context, a, b):
    w = context.world
    call = call_record(w)
    found = [r for r in w.log().records
             if "status" in str(r.get("kind")) and r["body"].get("call") == call and "message" in r["body"]]
    got = [r["body"].get("message") for r in found]
    problems = []
    if [m for m in got if m in (a, b)] != [a, b]:
        problems.append(f"it holds the messages {got}")
    if any(not r.get("at") for r in found):
        problems.append("a record has no time")
    xt.no_problems(f"the status messages of the call {call}", problems)


@then('no "tools/call" drome sent declared an elicitation, sampling or roots capability')
def declared_no_input(context):
    w = context.world
    call = the_call(w)
    caps = (call.get("meta") or {}).get(xt.CAPS) or {}
    found = [c for c in ("elicitation", "sampling", "roots") if c in caps]
    if found:
        raise AssertionError(f"the tools/call declared {found}: {json.dumps(caps)[:300]}")


@then('the server received one "tasks/cancel" and no "tasks/update"')
def cancel_no_update(context):
    w = context.world
    n, u = len(cancels(w)), len(xt.received(w, "tasks/update"))
    if n != 1 or u:
        raise AssertionError(f"the server received {n} tasks/cancel and {u} tasks/update: "
                             f"{xt.summary(xt.server(w).received())}")
