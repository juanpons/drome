# SPDX-License-Identifier: Apache-2.0
"""The session's surface, for batch fixes-20 (BEHAVIOUR-SPECS.md, BS-965 to BS-968; FS-967 to
FS-970; ARCHITECTURE.md, "The trust boundary and the session's surface, for batch fixes-20").

- **BS-965 and BS-967**: the test's modern client sends one request to `drome mcp`
  (support/mcp_clients.py) or to area 10.9's `agora serve` (support/agoras.py, as `ana`), and the
  result must hold `ttlMs`, the integer 0, and `cacheScope`, `private`. A legacy client's results
  are not read here: the revision 2025-06-18 has neither field.
- **BS-966**: `j1` is area 10.1's finished job and `s1` area 5.8's schedule, registered first, as
  its declarer, the owner (support/schedules.py). Each call's `structuredContent` is validated with
  a real JSON Schema validator against the `outputSchema` its tool is listed with, as BS-753's step
  does (test/steps/tool_revisions.py); the steps of the calls keep what that step reads.
- **BS-968**: `j1` runs `n1` and then `n2`, each a program held at a call of REPORTER the test lets
  go (support/resources.py, gate). A call's time is from when it was sent to when it was answered,
  on `time.monotonic()`; "at once" is mc.AT_ONCE.
"""
import json
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import agoras as av  # noqa: E402
from support import ext_tools as xt  # noqa: E402
from support import mcp_clients as mc  # noqa: E402
from support import programs  # noqa: E402
from support import resources as rs  # noqa: E402
from support import schedules as sch  # noqa: E402
from support import types  # noqa: E402,F401

TTL, SCOPE = 0, "private"
WITHIN = 5.0         # FS-970: the first call is answered within 5 s of the release
HOLD_MOST = 30.0     # FS-970: a held view is answered after 30 s at most


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


def request_of(text):
    """(method, params) of a request as a row of BS-965 writes it: a method alone, or
    "resources/read of <uri>"."""
    method, _, uri = text.partition(" of ")
    return method, ({"uri": uri} if uri else None)


# --- BS-965 and BS-967: a result a client may keep says for how long, and for whom


@when('a modern client sends "{request:Name}" to "{server:Name}"')
def modern_sends(context, request, server):
    w = context.world
    method, params = request_of(request)
    s = mc.state(w)
    if server == "drome mcp":
        xt.require(w, "10.1")
        got = mc.ask(w, "modern", method, params)
        s["kept"] = {"result": got.get("result"), "error": got.get("error"), "said": mc.said(got)}
    elif server == "agora serve":
        av.require(w, "10.9")   # build() was read when the scenario's drome started
        got = av.the_agora(w).caller(av.ANA).send(method, params)
        message = got["message"] or {}
        s["kept"] = {"result": message.get("result"), "error": message.get("error"), "said": av.said(got)}
    else:
        raise AssertionError(f"the step is about \"drome mcp\" or \"agora serve\", not {server!r}")
    s["request"] = request


@then('the result holds "ttlMs" {ttl:d} and "cacheScope" "{scope:Name}"')
def result_holds_cache(context, ttl, scope):
    s = mc.state(context.world)
    kept = s["kept"]
    result = kept["result"]
    if kept["error"] is not None or not isinstance(result, dict):
        raise AssertionError(f"{s['request']} was answered {kept['said']}, not a result")
    problems = []
    got = result.get("ttlMs", "absent")
    if isinstance(got, bool) or not isinstance(got, int) or got != ttl:
        problems.append(f"its ttlMs is {got!r}, not the integer {ttl}")
    if result.get("cacheScope", "absent") != scope:
        problems.append(f"its cacheScope is {result.get('cacheScope', 'absent')!r}, not {scope!r}")
    xt.no_problems(f"the result of {s['request']}, {json.dumps(result)[:400]}", problems)


# --- BS-966: every form of a tool's answer fits its shape


@given('the job "{job:Name}" has succeeded, and the schedule "{name:Name}" is registered')
def succeeded_and_schedule(context, job, name):
    """The schedule first, since registering it may restart drome with its members; then the job,
    run to its end."""
    w = context.world
    xt.require(w, "10.1")
    xt.state(w)
    the("schedule", name, sch.SCHEDULE)
    sch.ensure(w, name)
    mc.gated_job(w, job, "n1")
    mc.start_job(w)
    mc.release(w)
    mc.succeeded(w)
    mc.state(w)["schedule"] = name


def calls(context, tool, arguments, uri=None):
    """What BS-753's Then reads: the list, the call and the tool; and the URI a file was asked
    by."""
    w = context.world
    xt.require(w, "10.1")
    s = mc.state(w)
    s["list"] = mc.ask(w, "modern", "tools/list")
    s["call"] = mc.call(w, "modern", tool, arguments)
    s["tool"], s["uri"] = tool, uri


def of_j1(w, job):
    the("job", job, w.job_name)
    return w.job_id


@when('a modern client lists the tools of "drome mcp" and calls "{tool:Name}" on "{job:Name}" with no part named')
def calls_on_job_whole(context, tool, job):
    calls(context, tool, {"job": of_j1(context.world, job)})


@when('a modern client lists the tools of "drome mcp" and calls "{tool:Name}" on "{job:Name}" showing its '
      '"{part:Name}"')
def calls_on_job_part(context, tool, job, part):
    calls(context, tool, {"job": of_j1(context.world, job), "show": part})


@when('a modern client lists the tools of "drome mcp" and calls "{tool:Name}" on the schedule "{name:Name}"')
def calls_on_schedule(context, tool, name):
    the("schedule", name, mc.state(context.world).get("schedule"))
    calls(context, tool, {"schedule": name})


@when('a modern client lists the tools of "drome mcp" and calls "{tool:Name}" with the URI "{uri:Name}"')
def calls_with_uri(context, tool, uri):
    calls(context, tool, {"uri": uri}, uri=uri)


@then('the result\'s structured content is valid against the output schema "{tool:Name}" is listed with')
def valid_against_listed(context, tool):
    from jsonschema import Draft202012Validator
    w = context.world
    s = mc.state(w)
    the("tool", tool, s["tool"])
    tools = {t.get("name"): t for t in mc.result_of(s["list"], "the list").get("tools") or []}
    if tool not in tools:
        raise AssertionError(f"drome mcp lists no {tool}, only {sorted(tools)}")
    schema = tools[tool].get("outputSchema")
    result = mc.result_of(s["call"], f"the call of {tool}")
    doc = result.get("structuredContent")
    problems = []
    if not isinstance(schema, dict):
        problems.append(f"{tool} is listed with the output schema {json.dumps(schema)[:300]}")
    if result.get("isError"):
        problems.append(f"it is an error: {mc.text_of(result)[:300]!r}")
    if not isinstance(doc, dict):
        problems.append(f"its structured content is {json.dumps(doc)[:200]}, not an object")
    elif isinstance(schema, dict):
        problems += [f"it is not valid at {'/'.join(str(p) for p in e.absolute_path) or 'its root'}: "
                     f"{e.message[:200]}" for e in list(Draft202012Validator(schema).iter_errors(doc))[:3]]
    if s.get("uri") and isinstance(doc, dict) and doc.get("uri") != s["uri"]:
        # A listing answered to a call that named a file is not the file's form (FS-971).
        problems.append(f"it is not the file {s['uri']}: it holds the keys {sorted(doc)}")
    xt.no_problems(f"the result of {tool}, {json.dumps(doc)[:400]}", problems)


# --- BS-968: a job is followed by a client that declares no tasks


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


def at_gate(w, node):
    w.wait_reports(f"{node} at its gate", lambda got: [r for r in got if r.get("report") == "gate"
                                                         and r.get("node") == node])


def let_go(w, node):
    w.doubles[xt.REPORTER].control("release", {"match": rs.gate_match(node)})


@given('the job "{job:Name}" runs "{first:Name}" and then "{second:Name}", and "{held:Name}" is held')
def two_held(context, job, first, second, held):
    """Both nodes are held at their gate until the test lets each go; `first` is running, at it."""
    w = context.world
    xt.require(w, "10.6")
    xt.state(w)
    the("node held", held, first)
    w.job_name, w.node_name = job, first
    for node in (first, second):
        w.program(node, "; ".join([rs.gate(node), programs.done()]))
    w.inputs[second] = [first]
    w.result = second
    reporter = w.ensure_reporter()
    for node in (first, second):
        reporter.control("hold", {"match": rs.gate_match(node)})
    s = mc.state(w)
    s["gate"], s["nodes"] = first, (first, second)
    mc.start_job(w)


def later(seconds, act):
    """`act` run `seconds` from now, beside the call; the time it ran is kept in the returned
    dict."""
    done = {}

    def run():
        done["at"], done["wall"] = time.monotonic(), time.time()
        act()
    timer = threading.Timer(seconds, run)
    timer.daemon = True
    timer.start()
    return timer, done


def follows(context, kind, job, first, later_s, second, held_s, same):
    w = context.world
    xt.require(w, "10.6")
    s = mc.state(w)
    the("job", job, w.job_name)
    the("job", same, w.job_name)
    the("nodes", (first, second), s.get("nodes"))
    args = mc.view_args(w)

    timer, released = later(later_s, lambda: let_go(w, first))
    s["first"] = mc.call(w, kind, "view", args)
    timer.join()
    s["released"] = released["at"] - s["first"]["sent"]
    s["released wall"] = released["wall"]

    at_gate(w, second)
    w.wait_for(f"{second} running", lambda: mc.node_state(w, second) == "running", xt.WAIT)
    timer, _ = later(held_s, lambda: let_go(w, second))
    s["second"] = mc.call(w, kind, "view", args)
    s["held"] = held_s
    timer.join()

    mc.succeeded(w)
    s["third"] = mc.call(w, kind, "view", args)


@when('a legacy client calls "view" on "{job:Name}" showing its status with wait, "{first:Name}" being released '
      '{later_s:d} seconds later; calls it again while "{second:Name}" is held for {held_s:d} seconds; and calls '
      'it again once "{same:Name}" has succeeded')
def legacy_follows(context, job, first, later_s, second, held_s, same):
    follows(context, "legacy", job, first, later_s, second, held_s, same)


@when('a modern client that declares no tasks calls "view" on "{job:Name}" showing its status with wait, '
      '"{first:Name}" being released {later_s:d} seconds later; calls it again while "{second:Name}" is held '
      'for {held_s:d} seconds; and calls it again once "{same:Name}" has succeeded')
def modern_follows(context, job, first, later_s, second, held_s, same):
    follows(context, "modern", job, first, later_s, second, held_s, same)


def view_of(got, what):
    result = mc.result_of(got, what)
    view = mc.json_of(result)
    if result.get("isError") or not isinstance(view, dict):
        raise AssertionError(f"{what} was answered {mc.said(got)}, not a view")
    return view


@then('the first call was answered when the state of "{node:Name}" changed and not before, with the view at '
      'that moment')
def first_when_changed(context, node):
    s = mc.state(context.world)
    got = s["first"]
    took, released = got["took"], s["released"]
    problems = []
    if took < released:
        problems.append(f"it was answered {took:.1f} s after it was sent, before {node} was let go at "
                        f"{released:.1f} s")
    elif took > released + WITHIN:
        problems.append(f"it was answered {took - released:.1f} s after {node} was let go, not within "
                        f"{WITHIN:.0f} s")
    view = view_of(got, "the first call")
    problems += changed_problems(view, node, s["released wall"])
    xt.no_problems(f"the first call, {json.dumps(view)[:400]}", problems)


WAITING = ("running", "admitted", "ready")   # the states of BS-968's two nodes before n1 is let go


def epoch_of(at):
    """An RFC 3339 `at` as seconds since the epoch, or None."""
    if not isinstance(at, str):
        return None
    try:
        return datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def changed_problems(view, node, released):
    """What shows the view is the job as it stands after `node` changed state. A view that names
    the node gives it a state other than the ones it waited in. A status snapshot names no node
    (ARCHITECTURE.md: "A snapshot is the same message for the job as it stands, without `node`"),
    so it must show the change by what it carries: `counts` counting a node in a state it did not
    wait in, and fewer than both nodes in waiting states (before the release, n1 was running and
    n2 not yet started); and an `at` no earlier than the release (`released`, seconds since the
    epoch, on the same host's clock; 1 ms for the record's rounding)."""
    state = node_in(view, node)
    if state is not None:
        return [] if state not in WAITING else [f"its view gives {node} the state {state!r}, not "
                                                "the one it changed to"]
    problems = []
    counts = view.get("counts")
    if not isinstance(counts, dict):
        return [f"its view names no state of {node} and holds no counts: it does not show the change"]
    waiting = sum(n for k, n in counts.items() if k in WAITING and isinstance(n, int))
    moved = {k: n for k, n in counts.items() if k not in WAITING and isinstance(n, int) and n > 0}
    if not moved:
        problems.append(f"its counts {counts} count no node in a state other than {', '.join(WAITING)}: "
                        f"{node}'s change is not in it")
    if waiting >= 2:
        problems.append(f"its counts {counts} still count {waiting} nodes waiting, as before {node} "
                        "was let go")
    at = epoch_of(view.get("at"))
    if at is None:
        problems.append(f"its at, {view.get('at')!r}, is not a time")
    elif at < released - 0.001:
        problems.append(f"its at, {view.get('at')}, is {released - at:.3f} s before {node} was let go")
    return problems


@then('the second call was answered after {seconds:d} seconds or more, with an outcome of null')
def second_after(context, seconds):
    """FS-970: a held view is answered after 30 s at most, so the second call must be answered
    while n2 is still held: by HOLD_MOST + 8 s (BS-780's margin), and before n2 is let go."""
    s = mc.state(context.world)
    got = s["second"]
    problems = []
    if got["took"] < seconds:
        problems.append(f"it was answered after {got['took']:.1f} s")
    if got["took"] > HOLD_MOST + 8:
        problems.append(f"it was answered after {got['took']:.1f} s, not by {HOLD_MOST:.0f} s")
    if got["took"] >= s["held"]:
        problems.append(f"it was answered after {got['took']:.1f} s, once the node held for "
                        f"{s['held']} s was let go, not while it was held")
    view = view_of(got, "the second call")
    if "outcome" not in view or view["outcome"] is not None:
        problems.append(f"its outcome is {view.get('outcome', 'absent')!r}")
    xt.no_problems(f"the second call, {json.dumps(view)[:400]}", problems)


@then('the third call was answered at once')
def third_at_once(context):
    got = mc.state(context.world)["third"]
    view_of(got, "the third call")
    if got["took"] > mc.AT_ONCE:
        raise AssertionError(f"the third call was answered after {got['took']:.1f} s, not at once")
