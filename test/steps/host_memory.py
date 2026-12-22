# SPDX-License-Identifier: Apache-2.0
"""Memory on a shared host (BEHAVIOUR-SPECS.md, 7.11; ARCHITECTURE.md, "drome's API, from area 7.11"),
in batch fixes-14: an attempt starts only with memory the host has available, `hosts` shows what is
in use outside drome, every process of a unit runs at oom_score_adj 500, and an attempt the kernel
killed when the host ran out of memory fails transient and is retried.

How the scenarios are set up is support/host_memory.py's docstring. "<node> becomes ready" and
"<node> has waited n seconds on the test clock" are area 7.3's steps (test/steps/resources.py),
unchanged: the node they name is the one node of j2.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import host_memory as hm  # noqa: E402
from support import resources as rs  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import written  # noqa: E402
from support.world import UNIT_WAIT  # noqa: E402


# --- what the host reports


@given('drome runs units on the host "{host:Name}", which reports {total:d} GiB of memory and '
       '{available:d} GiB of it available')
def host_reports(context, host, total, available):
    hm.host(context.world, host, total, available)


# --- the nodes


@given('"{node:Name}" is a program node declaring {n:d} GiB of memory')
def declaring_memory(context, node, n):
    hm.waiting_node(context.world, node, n)


@given('"{node:Name}" is a program node declaring {n:d} GiB of memory and a wait of {s:d} seconds')
def declaring_memory_and_wait(context, node, n, s):
    hm.waiting_node(context.world, node, n, wait=s)


@given('"{a:Name}" and "{b:Name}" are program nodes each declaring {n:d} GiB of memory, and '
       '"{c:Name}" is running')
def memory_pair_running(context, a, b, n, c):
    if c != a:
        raise AssertionError(f"the scenario's node running is {a}, not {c}")
    hm.pair(context.world, a, b, n)


@given('"{node:Name}" is a program node declaring {n:d} GiB of memory, and "{same:Name}" is running')
def declaring_memory_running(context, node, n, same):
    if same != node:
        raise AssertionError(f"the scenario's node running is {node}, not {same}")
    hm.running_node(context.world, node, n)


# --- BS-708: an attempt waits for memory the host does not have available


@then('"{node:Name}" is recorded waiting on memory, with {mib:d} MiB free')
def waiting_on_memory_with(context, node, mib):
    w = context.world
    job = hm.second_job(w, node)
    body = rs.wait_waiting(w, job, node)
    _, wanted = hm.state(w)["node"]
    problems = hm.waiting_problems(body, wanted, mib)
    assert not problems, f"{node} is recorded waiting, {body}, and: " + "; ".join(problems)


@then('no unit of "{node:Name}" is started')
def no_unit_started(context, node):
    """Watched for longer than drome's retry of a node waiting on memory alone, every 10 seconds:
    none of its tries starts it short."""
    w = context.world
    job = hm.second_job(w, node)
    until = time.time() + hm.WATCH
    while time.time() < until:
        units = rs.units_of(w, job)
        assert not units, f"{node} waits for memory and yet has the units {units}"
        assert not hm.reported_running(w, node), f"{node} waits for memory and yet its program runs"
        time.sleep(0.5)


@then('within {s:d} seconds of "{host:Name}" reporting {n:d} GiB available, "{node:Name}" starts')
def starts_once_available(context, s, host, n, node):
    w = context.world
    job = hm.second_job(w, node)
    if host != hm.HOST:
        raise AssertionError(f"the scenario's host is {hm.HOST}, not {host}")
    at = hm.reports_available(w, n)
    try:
        hm.started(w, node, job, s)
    except AssertionError:
        raise AssertionError(
            f"{s} s after {host} reported {n} GiB available, {node} has not started: its waiting "
            f"records are {rs.waiting(w, job)}, its units {rs.units_of(w, job)}, and {host} is "
            f"{hm.host_named(w, host)}") from None
    took = time.time() - at
    assert took <= s, f"{node} started {took:.1f} s after {host} reported {n} GiB available, not within {s}"


# --- BS-709: memory given to a running unit and not yet used is not given twice


@then('"{node:Name}" is recorded waiting on memory until "{other:Name}" ends')
def waiting_on_memory_until(context, node, other):
    """Recorded waiting, wanting its memory with less free, and no unit started while `other` runs,
    watched past a retry; then the hold on `other` is released, and `other` ends."""
    w = context.world
    job = hm.second_job(w, node)
    if other != w.node_name:
        raise AssertionError(f"{other} is not the scenario's first node, {w.node_name}")
    body = rs.wait_waiting(w, job, node)
    _, wanted = hm.state(w)["node"]
    problems = hm.waiting_problems(body, wanted)
    assert not problems, f"{node} is recorded waiting, {body}, and: " + "; ".join(problems)
    a = rs.state(w)["first_attempt"]
    until = time.time() + hm.WATCH
    while time.time() < until:
        units = rs.units_of(w, job)
        assert not units, f"{node} waits for memory given to {other} and yet has the units {units}"
        time.sleep(0.5)
    assert not rs.ended(w, a), f"{other} ended while held: {rs.ended(w, a)}"
    rs.release_held(w)
    w.wait_for(f"{other} ended", lambda: rs.ended(w, a), UNIT_WAIT)


@then('"{node:Name}" then starts')
def then_starts(context, node):
    w = context.world
    job = hm.second_job(w, node)
    try:
        hm.started(w, node, job, UNIT_WAIT)
    except AssertionError:
        raise AssertionError(f"{node} has not started: its waiting records are {rs.waiting(w, job)}, "
                             f"and its units {rs.units_of(w, job)}") from None


# --- BS-710: past its declared wait, a node says it waits for memory


@then('"{node:Name}" is blocked with exactly {n:d} open question, naming memory')
def blocked_naming_memory(context, node, n):
    w = context.world
    job = hm.second_job(w, node)
    info = rs.node_info(w, node, job)
    qs = rs.open_questions(info)
    assert info.get("state") == "blocked", f"the state of {node} is {info.get('state')!r}, not blocked"
    assert len(qs) == n, f"{node} has {len(qs)} open questions, {qs}; the scenario expects {n}"
    _, wanted = hm.state(w)["node"]
    problems = [p for q in qs for p in hm.question_problems(q, wanted)]
    assert not problems, f"the question of {node}, {qs}: " + "; ".join(problems)


# --- BS-711: hosts shows the memory in use outside drome


@when('"{request:Name}" is read')
def request_read(context, request):
    w = context.world
    if request != "GET /v0/hosts":
        raise AssertionError(f"the tests read GET /v0/hosts here, not {request}")
    hm.state(w)["hosts"] = hm.hosts(w)


@then('the host "{host:Name}" has "{a:Name}" {x:d}, "{b:Name}" {y:d} and free "{c:Name}" {z:d}')
def host_has(context, host, a, x, b, y, c, z):
    w = context.world
    hosts = hm.state(w).get("hosts")
    if hosts is None:
        raise AssertionError("GET /v0/hosts was not read before this step")
    found = [h for h in hosts if isinstance(h, dict) and h.get("name") == host]
    assert len(found) == 1, f"GET /v0/hosts gives the hosts {[h.get('name') for h in hosts]}, not {host} once"
    h = found[0]
    free = h.get("free") if isinstance(h.get("free"), dict) else {}
    got = {a: h.get(a), b: h.get(b), f"free.{c}": free.get(c)}
    want = {a: x, b: y, f"free.{c}": z}
    assert got == want, f"GET /v0/hosts gives {host} {got}; the scenario expects {want}: {h}"


# --- BS-712: the kernel takes a unit before it takes drome


def running_unit(context, what):
    w = context.world
    unit = hm.UNITS[what](w)
    hm.state(w)["unit"] = unit
    hm.state(w)["what"] = what


@when('the unit of a program node is running')
def program_unit_running(context):
    running_unit(context, "the unit of a program node")


@when('the loop unit of a derivation node is running')
def loop_unit_running(context):
    running_unit(context, "the loop unit of a derivation node")


@when('the sandbox unit of a derivation node is running')
def sandbox_unit_running(context):
    running_unit(context, "the sandbox unit of a derivation node")


@when('the unit of a Check is running')
def check_unit_running(context):
    running_unit(context, "the unit of a Check")


def that_unit(w):
    unit = hm.state(w).get("unit")
    if not unit:
        raise AssertionError("no unit was running before this step")
    return unit, hm.state(w).get("what") or "the unit"


@then('every process of that unit has the oom_score_adj {n:d}')
def every_process_has(context, n):
    w = context.world
    unit, what = that_unit(w)
    procs = hm.unit_processes(unit)
    if not procs:
        raise AssertionError(f"no process of {what}, {unit}, was found in /proc by its cgroup")
    wrong = [p for p in procs if p["oom_score_adj"] != n]
    assert not wrong, (f"of the {len(procs)} processes of {what}, {unit}, these do not run at "
                       f"oom_score_adj {n} (FS-731): {wrong}")
    hm.state(w)["unit_adj"] = min(p["oom_score_adj"] for p in procs)


@then('the drome process has a lower oom_score_adj')
def drome_lower(context):
    w = context.world
    that_unit(w)
    lowest = hm.state(w).get("unit_adj")
    if lowest is None:
        raise AssertionError("the unit's processes were not read before this step")
    own = hm.own_oom_score_adj(w.drome.proc.pid)
    assert own < lowest, (f"the drome process runs at oom_score_adj {own}, not lower than its "
                          f"unit's {lowest} (FS-731)")


# --- BS-713: an attempt killed when the host ran out of memory is retried


@when('the kernel kills a process of the unit of "{node:Name}" in a host-wide out-of-memory')
def kernel_kills(context, node):
    """The seam host-oom-kill on the unit of the node's running attempt, then that attempt's end,
    waited for."""
    w = context.world
    s = hm.state(w)
    if not s.get("unit") or node != w.node_name:
        raise AssertionError(f"{node} was not running before this step")
    w.api.seam("host_oom_kill", s["unit"])
    a = s["attempt"]
    try:
        w.wait_for(f"{a} ended once a process of its unit was killed", lambda: rs.ended(w, a), hm.WAIT)
    except AssertionError:
        pass  # what it is instead is the Then's to say


@then('the first attempt of "{node:Name}" is recorded failed with class "{cls:Name}" and source '
      '"{source:Name}"')
def first_attempt_failed(context, node, cls, source):
    w = context.world
    a = hm.state(w).get("attempt")
    if not a or node != w.node_name:
        raise AssertionError(f"no attempt of {node} was running before this step")
    ended = [r["body"] for r in rs.ended(w, a)]
    assert ended, f"the first attempt of {node}, {a}, has not ended"
    body = ended[-1]
    got = (body.get("outcome"), body.get("class"), body.get("classSource"))
    assert got == ("failed", cls, source), (
        f"the first attempt of {node} ended {got}, reason {body.get('reason')!r}; the scenario "
        f"expects failed, {cls}, {source}")
    hm.state(w)["ended"] = body


@then('its reason begins "{text:Name}"')
def reason_begins(context, text):
    w = context.world
    body = hm.state(w).get("ended")
    if body is None:
        raise AssertionError("no failed attempt was read before this step")
    # The reason is written text (OQ-22, FS-387): in the text the record's `text` names, read as
    # every step reads one (support/records.py, written).
    reason = written(w.api, {"kind": "attempt-ended", "body": body}).get("reason")
    assert isinstance(reason, str) and reason.startswith(text), (
        f"the attempt's reason is {reason!r}, which does not begin {text!r}")


@then('a second attempt of "{node:Name}" starts')
def second_attempt_starts(context, node):
    w = context.world
    if node != w.node_name:
        raise AssertionError(f"{node} is not the scenario's node, {w.node_name}")
    try:
        w.wait_for(f"a second attempt of {node}", lambda: len(w.attempts_started(node)) >= 2, hm.WAIT)
    except AssertionError:
        info = w.node_info(node)
        raise AssertionError(f"{node} has had {len(w.attempts_started(node))} attempt, and its state "
                             f"is {info.get('state')!r}: no second attempt started") from None
    a = w.attempts_started(node)[1]["attempt"]
    w.wait_unit(a, "program", {"running"})
