# SPDX-License-Identifier: Apache-2.0
"""A Schedule's operations from the CLI and MCP, and its end (BS-428 to BS-437; BEHAVIOUR-SPECS.md,
5.12; ARCHITECTURE.md, "drome's API, from areas 5.11 and 5.12"): a schedule is read through `view`
and waited on, fired, suspended and resumed on every surface, cancelled for good, its name used
once, cancelled only by a person of its project, `cancel` takes a job or a schedule, a job that has
an outcome is not cancelled (BS-506), and the owner approves a schedule's version on every surface.

- **A job that has an outcome** (BS-506) is j1 described as area 5.13's j4 is, or as area 5.6's
  discharged job (support/finished.py, describe_j4), and run to that end by the step that cancels
  it, before the cancel; its log's length then is what the cancel must leave unchanged.

The schedules are area 5.8's (support/schedules.py): `s1`, the Background's, declared by the owner,
`s2` declared by `sa`, and `s3`, the owner's, whose trigger is manual. The surfaces are area
5.11's (support/views.py).

- **"Has fired 3 times"**: the clock moved across three due times of `s1`, each firing run and
  its job ended (ARCHITECTURE.md, "For the test session").
- **"Asks to <operation> s1"** is the API's request, through the client, as area 5.8's steps make
  it: `fire(name)`, `suspend(schedule=name)`, `resume(schedule=name)` (from area 5.14),
  `approve("Schedule", name, version=<the version registered>)`, `cancel(schedule=name)`. "Cancels the schedule" with no surface is the
  owner's `cancel(schedule=name)`, which drome must record.
- **The held view**: the MCP server is started, then its `view` is called with `after` and `wait`
  while the step waits a moment for the read to reach drome (support/joins.py, READ_GRACE); then
  the clock is moved across the next due time. "Within 5 seconds of the firing" is from that
  move, on `time.monotonic()`.
- **"Two due times pass, and drome is restarted across a third"**: the clock moved across two due
  times while drome runs, then drome stopped and started again with the clock moved across a third
  (BS-212's stop and restart).
- **`member-1`** is `person-1` of the test machine, a member of `pa` alone (area 5.9): the
  scenario's members leave it out of `default`, s1's project.
"""
import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import answerers, types  # noqa: E402,F401
from support import exports as ex  # noqa: E402
from support import finished as fn  # noqa: E402
from support import joins as jn  # noqa: E402
from support import outside as oa  # noqa: E402
from support import schedules as sch  # noqa: E402
from support import views as vw  # noqa: E402

AREA = "5.12"
ENDED_GRACE = 2.0   # how long after a refused cancel the log is given to show a record drome appended
CALLERS = {"sa": answerers.SCHEDULING_AGENT, "member-1": answerers.PERSON_1}


def no_problems(problems):
    assert not problems, "\n".join(problems)


def owner_only(who):
    if who != "owner":
        raise AssertionError(f"the step is about owner, not {who}")


def ops(w):
    """What the steps of this area note, beside area 5.8's notes of each schedule."""
    return sch.state(w).setdefault("operations", {})


def firings(w, name):
    return sorted(sch.read(w, name)["firings"], key=lambda f: f.get("firing") or 0)


def versions_of(read):
    return [v.get("version") for v in read.get("versions") or []]


def digest_of(read, version):
    found = [v.get("digest") for v in read.get("versions") or [] if v.get("version") == version]
    return found[0] if found else None


# --- BS-428 and BS-429: a schedule read through the view


@given('"{name:Name}" has fired {n:d} times')
def has_fired(context, name, n):
    w = context.world
    sch.ensure(w, name)
    for _ in range(n):
        sch.run_once(w, name)


def view_twice(context, who, name, surface, n):
    w = context.world
    owner_only(who)
    vw.surface_of(surface)
    sch.ensure(w, name)
    first = vw.view(w, surface, schedule=name, area=AREA)
    second = vw.view(w, surface, schedule=name, after=n, area=AREA)
    ops(w)["views"] = {"name": name, "after": n, "first": first, "second": second,
                       "read": vw.drome_schedule(w, name)}


@when('"{who:Name}" views the schedule "{name:Name}" through the MCP server, and again after firing {n:d}')
def views_schedule_mcp(context, who, name, n):
    view_twice(context, who, name, vw.MCP, n)


@when('"{who:Name}" views the schedule "{name:Name}" through the CLI, and again after firing {n:d}')
def views_schedule_cli(context, who, name, n):
    view_twice(context, who, name, vw.CLI, n)


@when('"{who:Name}" views the schedule "{name:Name}" through the Python library, and again after '
      'firing {n:d}')
def views_schedule_lib(context, who, name, n):
    view_twice(context, who, name, vw.LIB, n)


def the_views(w):
    got = ops(w).get("views")
    if not got:
        raise AssertionError("the scenario viewed no schedule before this step")
    return got


@then('the first answer equals drome\'s read of "{name:Name}"')
def first_equals_read(context, name):
    w = context.world
    v = the_views(w)
    got = vw.answered(w, v["first"], f"the view of {name}", AREA)
    assert got == v["read"], (f"{v['first']['surface']} answered the schedule "
                              f"{json.dumps(got, default=str, sort_keys=True)[:800]}, and drome's read "
                              f"{json.dumps(v['read'], default=str, sort_keys=True)[:800]}")


@then("the second holds firing {n:d} alone, with the same versions and state")
def second_holds_firing(context, n):
    w = context.world
    v = the_views(w)
    first = vw.answered(w, v["first"], "the first view", AREA)
    got = vw.answered(w, v["second"], f"the view after firing {v['after']}", AREA)
    if not isinstance(got, dict):
        raise AssertionError(f"{v['second']['surface']} answered {got!r}, not the schedule")
    problems = []
    numbers = [f.get("firing") for f in got.get("firings") or []]
    if numbers != [n]:
        problems.append(f"it holds the firings {numbers}, not firing {n} alone")
    for key in ("versions", "state"):
        if got.get(key) != first.get(key):
            problems.append(f"its {key} is {got.get(key)!r}, not the first answer's {first.get(key)!r}")
    no_problems(problems)


@when('"{who:Name}" views the schedule "{name:Name}" through the MCP server after firing {n:d}, '
      'waiting {seconds:d} seconds, and "{other:Name}" fires')
def held_view_fires(context, who, name, n, seconds, other):
    w = context.world
    owner_only(who)
    if other != name:
        raise AssertionError(f"the scenario waits on {name} and fires {other}")
    sch.ensure(w, name)
    server = vw.mcp_server(w, wait=vw.HELD_WAIT)
    out = {}

    def read():
        try:
            out["got"] = vw.view(w, vw.MCP, schedule=name, after=n, wait=seconds, area=AREA,
                                 server=server)
        except AssertionError as e:
            out["error"] = str(e)
    reader = threading.Thread(target=read, daemon=True)
    try:
        reader.start()
        time.sleep(jn.READ_GRACE)
        early = not reader.is_alive()
        fired_at = time.monotonic()
        due = sch.fire(w, name)
        reader.join(vw.HELD_WAIT)
    finally:
        server.stop()
    if "error" in out:
        raise AssertionError(out["error"])
    if "got" not in out:
        raise AssertionError(f"the MCP server did not answer the held view of {name} within "
                             f"{vw.HELD_WAIT:.0f} s")
    ops(w)["held"] = {"got": out["got"], "early": early, "fired_at": fired_at, "due": due,
                      "seconds": seconds}


@when('"{who:Name}" views the schedule "{name:Name}" through the CLI after firing {n:d}, waiting '
      '{seconds:d} seconds, and nothing fires')
def held_view_nothing(context, who, name, n, seconds):
    w = context.world
    owner_only(who)
    sch.ensure(w, name)
    got = vw.view(w, vw.CLI, schedule=name, after=n, wait=seconds, area=AREA)
    ops(w)["held"] = {"got": got, "early": None, "fired_at": None, "due": None, "seconds": seconds}


def held(w):
    got = ops(w).get("held")
    if not got:
        raise AssertionError("the scenario made no held view of a schedule before this step")
    return got


@then("the view answers within {limit:d} seconds of the firing, holding firing {n:d}")
def answers_within(context, limit, n):
    w = context.world
    h = held(w)
    got = vw.answered(w, h["got"], "the held view", AREA)
    problems = []
    if h["early"]:
        problems.append("the view answered before the schedule fired: it was not held")
    took = h["got"]["ended"] - h["fired_at"]
    if took > limit:
        problems.append(f"the view answered {took:.1f} s after the firing, not within {limit} s")
    numbers = [f.get("firing") for f in (got or {}).get("firings") or []] if isinstance(got, dict) else got
    if numbers != [n]:
        problems.append(f"it holds the firings {numbers}, not firing {n}")
    no_problems(problems)


@then("the view answers after at least {limit:d} seconds, holding no firing")
def answers_after(context, limit):
    w = context.world
    h = held(w)
    got = vw.answered(w, h["got"], "the held view", AREA)
    problems = []
    took = h["got"]["ended"] - h["got"]["started"]
    if took < limit:
        problems.append(f"the view answered after {took:.1f} s, before {limit} s had passed")
    held_firings = got.get("firings") if isinstance(got, dict) else got
    if held_firings != []:
        problems.append(f"it holds the firings {json.dumps(held_firings, default=str)[:300]}, not none")
    no_problems(problems)


# --- BS-430: fired, suspended and resumed from every surface


@given('the schedule "{name:Name}" has a manual trigger')
def manual_trigger(context, name):
    w = context.world
    st = sch.sched(w, name)
    if not st["manual"]:
        raise AssertionError(f"the scenario's manual schedule is {sch.MANUAL}, not {name}")
    sch.ensure(w, name)


def op_answered(w, got, op, name):
    if got["refused"]:
        raise AssertionError(f"{vw.not_built(w, AREA)}{got['surface']} refused to {op} {name}: "
                             f"{json.dumps(got['answer'], default=str)[:400]}")
    return got["answer"]


def fire_through(w, surface, name):
    """Fires the schedule through `surface`, then waits for the firing to be decided and, when it
    ran, for its job to end, so that the next firing is not one an overlap skips."""
    before = len(sch.read(w, name)["firings"])
    got = vw.schedule_op(w, surface, "fire", name)
    op_answered(w, got, "fire", name)
    f = sch.numbered(w, name, before + 1)
    if not f:
        raise AssertionError(f"drome decided no firing {before + 1} of {name} after it was fired: its "
                             f"firings are {sch.read(w, name)['firings']}")
    if f.get("outcome") == "ran":
        sch.wait_finished(w, sch.job_of(f))
    return f


def fire_suspend_resume(context, who, name, surface):
    w = context.world
    owner_only(who)
    vw.surface_of(surface)
    if not sch.sched(w, name)["manual"]:
        raise AssertionError(f"{name} has no manual trigger")
    sch.ensure(w, name)
    for op in ("fire", "suspend", "fire", "resume", "fire"):
        if op == "fire":
            fire_through(w, surface, name)
        else:
            op_answered(w, vw.schedule_op(w, surface, op, name), op, name)


@when('"{who:Name}" fires "{name:Name}", suspends it, fires it, resumes it and fires it, through the '
      'MCP server')
def sequence_mcp(context, who, name):
    fire_suspend_resume(context, who, name, vw.MCP)


@when('"{who:Name}" fires "{name:Name}", suspends it, fires it, resumes it and fires it, through the CLI')
def sequence_cli(context, who, name):
    fire_suspend_resume(context, who, name, vw.CLI)


@when('"{who:Name}" fires "{name:Name}", suspends it, fires it, resumes it and fires it, through the '
      'Python library')
def sequence_lib(context, who, name):
    fire_suspend_resume(context, who, name, vw.LIB)


def fire_timed(context, who, name, surface):
    w = context.world
    owner_only(who)
    sch.ensure(w, name)
    before = sch.read(w, name)["firings"]
    got = vw.schedule_op(w, surface, "fire", name)
    ops(w)["fired"] = {"name": name, "got": got, "before": before}


@when('"{who:Name}" fires "{name:Name}" through the MCP server')
def fires_mcp(context, who, name):
    fire_timed(context, who, name, vw.MCP)


@when('"{who:Name}" fires "{name:Name}" through the CLI')
def fires_cli(context, who, name):
    fire_timed(context, who, name, vw.CLI)


@when('"{who:Name}" fires "{name:Name}" through the Python library')
def fires_lib(context, who, name):
    fire_timed(context, who, name, vw.LIB)


@then('the firings of "{name:Name}" are recorded "{a:Name}", "{b:Name}" for "{why:Name}", and "{c:Name}"')
def firings_recorded(context, name, a, b, why, c):
    w = context.world
    got = firings(w, name)
    seen = [(f.get("outcome"), f.get("reason")) for f in got]
    want = [(a, None), (b, why), (c, None)]
    problems = []
    if len(got) != 3:
        problems.append(f"{name} has {len(got)} firings, not 3: {seen}")
    else:
        for i, (f, (outcome, reason)) in enumerate(zip(got, want), 1):
            if f.get("outcome") != outcome:
                problems.append(f"firing {i} is {f.get('outcome')!r}, not {outcome}")
            if reason is not None and f.get("reason") != reason:
                problems.append(f"firing {i} is {f.get('outcome')} for {f.get('reason')!r}, not {reason}")
    no_problems(problems)


@then('no job is admitted for the second firing of "{name:Name}"')
def second_admits_none(context, name):
    w = context.world
    got = firings(w, name)
    if len(got) < 2:
        raise AssertionError(f"{name} has {len(got)} firings, not a second")
    second = got[1]
    jobs = [f.get("job") for f in got if f.get("job")]
    problems = []
    if second.get("job"):
        problems.append(f"the second firing names the job {second['job']}")
    if len(jobs) != len([f for f in got if f.get("outcome") == "ran"]) or len(set(jobs)) != len(jobs):
        problems.append(f"the firings name the jobs {jobs}, not one for each that ran")
    no_problems(problems)


@then('firing "{name:Name}" is refused "{code:Name}"')
def firing_refused(context, name, code):
    w = context.world
    f = ops(w).get("fired")
    if not f or f["name"] != name:
        raise AssertionError(f"the scenario did not fire {name} through a surface")
    got = f["got"]
    assert got["refused"], (f"{got['surface']} fired {name}: "
                            f"{json.dumps(got['answer'], default=str)[:300]}, not refused")
    assert vw.refused_with(got, code), (f"{got['surface']} refused firing {name} {got['code']!r}, not "
                                        f"{code}: {json.dumps(got['answer'], default=str)[:300]}")
    after = sch.read(w, name)["firings"]
    assert len(after) == len(f["before"]), f"firing {name} was refused, and drome recorded a firing"


# --- BS-431: cancelling a schedule ends it


@given('a run of "{name:Name}" is going, with a firing queued behind it')
def run_going_queued(context, name):
    w = context.world
    st = sch.sched(w, name)
    if st["overlap"] != "queue":
        raise AssertionError(f"{name} declares the overlap policy {st['overlap']!r}, not queue")
    st["node"] = "hold"
    sch.hold_run(w, name)
    due = sch.fire(w, name)
    if not sch.queued(w, name, due):
        f = sch.firing_for(sch.read(w, name)["firings"], due)
        raise AssertionError(f"the firing of {name} due at {sch.iso(due)} is {f!r}, not queued behind "
                             "the run that is going")
    st["queued_due"] = due


@when('"{who:Name}" cancels the schedule "{name:Name}"')
def cancels_schedule(context, who, name):
    w = context.world
    owner_only(who)
    sch.ensure(w, name)
    sch.cancel_owner(w, name)
    ops(w)["cancelled_at"] = sch.clock.now(w)


@given('"{who:Name}" has cancelled the schedule "{name:Name}"')
def has_cancelled(context, who, name):
    cancels_schedule(context, who, name)


@when('two due times of "{name:Name}" pass, and drome is restarted across a third')
def two_pass_restart(context, name):
    w = context.world
    st = sch.sched(w, name)
    passed = [sch.fire(w, name), sch.fire(w, name)]
    time.sleep(sch.CALM)
    third = sch.next_due(sch.clock.now(w))
    sch.stop(w)
    sch.restart_at(w, third + sch.MARGIN)
    time.sleep(sch.CALM)
    st["after_cancel"] = passed + [third]


@then('the queued firing is recorded as skipped for "{reason:Name}"')
def queued_skipped(context, reason):
    w = context.world
    st = sch.sched(w, sch.SCHEDULE)
    f = sch.firing_for(sch.read(w, sch.SCHEDULE)["firings"], st["queued_due"])
    if not f:
        raise AssertionError(f"drome holds no firing of {sch.SCHEDULE} due at {sch.iso(st['queued_due'])}")
    no_problems(sch.skipped_problems(f, reason))


@then('no firing of "{name:Name}" is recorded after its cancellation')
def none_after_cancellation(context, name):
    w = context.world
    st = sch.sched(w, name)
    got = sch.read(w, name)["firings"]
    late = [f for f in got for d in st.get("after_cancel") or [] if abs(sch.when(f.get("due")) - d) <= 2.0]
    at = ops(w).get("cancelled_at")
    after = [f for f in got if at is not None and sch.when(f.get("due")) > at + 1.0]
    problems = []
    if late or after:
        problems.append(f"drome recorded the firings "
                        f"{[(f.get('firing'), f.get('due'), f.get('outcome')) for f in late + after]} "
                        "after the cancellation")
    no_problems(problems)


def cancelled_read(w, name):
    got = vw.drome_schedule(w, name)
    if got.get("state") != "cancelled":
        raise AssertionError(f"{vw.not_built(w, AREA)}drome's read of {name} answers the state "
                             f"{got.get('state')!r}, not cancelled")
    return got


@then('the read of "{name:Name}" answers "{what:Name}", naming "{who:Name}"')
def read_answers_naming(context, name, what, who):
    w = context.world
    owner_only(who)
    if what != "cancelled":
        raise AssertionError(f"the step reads a cancellation, not {what}")
    got = cancelled_read(w, name)
    c = got.get("cancelled")
    problems = []
    if not isinstance(c, dict):
        problems.append(f"the read holds the cancellation {c!r}, not {{\"by\", \"at\"}}")
    else:
        if c.get("by") != w.me():
            problems.append(f"the cancellation names {c.get('by')!r}, not the owner {w.me()}")
        try:
            sch.when(c.get("at"))
        except AssertionError as e:
            problems.append(f"the cancellation's at: {e}")
    no_problems(problems)


@then('the read of "{name:Name}" answers "{what:Name}"')
def read_answers(context, name, what):
    w = context.world
    if what != "cancelled":
        raise AssertionError(f"the step reads a cancellation, not {what}")
    cancelled_read(w, name)


# --- BS-432: a cancelled schedule refuses its operations


def ask(context, who, op, name):
    w = context.world
    st = sch.sched(w, name)
    args = {"fire": ((name,), {}), "resume": ((), {"schedule": name}),
            "suspend": ((), {"schedule": name}),
            "approve": (("Schedule", name), {"version": st["version"] or 1}),
            "cancel": ((), {"schedule": name})}[op]
    w.sched["asked"] = sch.call_as(w, who, op, *args[0], **args[1])


@when('"{who:Name}" asks to fire "{name:Name}"')
def asks_fire(context, who, name):
    ask(context, who, "fire", name)


@when('"{who:Name}" asks to resume "{name:Name}"')
def asks_resume(context, who, name):
    ask(context, who, "resume", name)


@when('"{who:Name}" asks to approve "{name:Name}"')
def asks_approve(context, who, name):
    ask(context, who, "approve", name)


@when('"{who:Name}" asks to cancel "{name:Name}"')
def asks_cancel(context, who, name):
    ask(context, who, "cancel", name)


# --- BS-433: a cancelled schedule's name is used once


@when('"{who:Name}" applies version {n:d} of "{name:Name}"')
def applies_version(context, who, n, name):
    w = context.world
    owner_only(who)
    st = sch.sched(w, name)
    if st["version"] + 1 != n:
        raise AssertionError(f"{name} is at version {st['version']}: its next is {st['version'] + 1}, "
                             f"not {n}")
    st["cap"] += 1.0   # what the new version changes: its period cap
    m = sch.manifest(w, name)
    ops(w)["applied"] = sch.apply_as(w, "owner", [m])[0]


@then('the schedule is refused with a reason naming "{a}" and "{b}"')
def schedule_refused_naming(context, a, b):
    w = context.world
    got = ops(w).get("applied")
    if not got:
        raise AssertionError("no schedule was applied before this step")
    assert got.get("outcome") == "refused", (
        f"{vw.not_built(w, AREA)}drome answered the schedule {got.get('outcome')!r}, not refused: "
        f"{got.get('reasons')}")
    reasons = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in got.get("reasons") or []]
    named = [r for r in reasons if a in r and b in r]
    assert named, f"no reason names both {a} and {b}: {reasons}"


@then('the read of "{name:Name}" lists version {n:d} alone and answers "{what:Name}"')
def read_lists_version(context, name, n, what):
    w = context.world
    if what != "cancelled":
        raise AssertionError(f"the step reads a cancellation, not {what}")
    got = cancelled_read(w, name)
    assert versions_of(got) == [n], f"drome's read of {name} lists the versions {versions_of(got)}, not {n} alone"


@then('no firing of "{name:Name}" follows')
def no_firing_follows(context, name):
    w = context.world
    before = sch.read(w, name)["firings"]
    due = sch.fire(w, name)
    time.sleep(sch.CALM)
    after = sch.read(w, name)["firings"]
    f = sch.firing_for(after, due)
    assert not f and len(after) == len(before), (
        f"{name} fired after its cancellation: {[(x.get('firing'), x.get('outcome')) for x in after]}")


# --- BS-434: only a person of its project cancels a schedule


@when('"{caller:Name}" asks to cancel the schedule "{name:Name}"')
def caller_cancels(context, caller, name):
    w = context.world
    if caller not in CALLERS:
        raise AssertionError(f"the scenario's callers are {', '.join(CALLERS)}, not {caller}")
    if caller == "member-1":
        sch.state(w)["people"] = False
    sch.ensure(w, name)
    if caller == "member-1":
        oa.ensure_projects(w, member=caller)
    w.sched["asked"] = sch.call_as(w, CALLERS[caller], "cancel", schedule=name)
    w.sched["asked_by"] = caller


@then('the request from "{caller:Name}" is refused "{reason:Name}"')
def caller_refused(context, caller, reason):
    """Refused with the reason, and nothing recorded: the schedule is still active."""
    w = context.world
    if w.sched.get("asked_by") != caller:
        raise AssertionError(f"the scenario asked as {w.sched.get('asked_by')}, not {caller}")
    sch.assert_asked_refused(w, reason)
    got = vw.drome_schedule(w, sch.SCHEDULE)
    assert got.get("state") == "active" and not got.get("cancelled"), (
        f"{sch.SCHEDULE} is {got.get('state')!r}, cancelled {got.get('cancelled')!r}, after the refusal")


# --- BS-435: one cancel takes a job or a schedule


def cancel_through(context, who, surface, job=None, schedule=None):
    w = context.world
    owner_only(who)
    if schedule is not None and job is None:
        sch.ensure(w, schedule)
    if job is not None and job == w.job_name and not w.job_id:
        fn.finish_described(w, job)   # BS-506: a job that has an outcome
    job_id = vw.job_alias(w, job) if job is not None else None
    got = vw.cancel(w, surface, job=job_id, schedule=schedule)
    vw.asked(w, "cancel", surface, got, job=job, job_id=job_id, schedule=schedule)


@when('"{who:Name}" cancels the job "{job:Name}" through the MCP server')
def cancels_job_mcp(context, who, job):
    cancel_through(context, who, vw.MCP, job=job)


@when('"{who:Name}" cancels the job "{job:Name}" through the CLI')
def cancels_job_cli(context, who, job):
    cancel_through(context, who, vw.CLI, job=job)


@when('"{who:Name}" cancels the job "{job:Name}" through the Python library')
def cancels_job_lib(context, who, job):
    cancel_through(context, who, vw.LIB, job=job)


@when('"{who:Name}" cancels the schedule "{name:Name}" through the CLI')
def cancels_schedule_cli(context, who, name):
    cancel_through(context, who, vw.CLI, schedule=name)


@when('"{who:Name}" cancels neither a job nor a schedule through the Python library')
def cancels_neither_lib(context, who):
    cancel_through(context, who, vw.LIB)


@when('"{who:Name}" cancels both "{job:Name}" and the schedule "{name:Name}" through the MCP server')
def cancels_both_mcp(context, who, job, name):
    cancel_through(context, who, vw.MCP, job=job, schedule=name)


@then('"{job:Name}" ends "{outcome:Name}"')
def job_ends(context, job, outcome):
    w = context.world
    a = vw.last(w, "cancel")
    if a["job"] != job:
        raise AssertionError(f"the scenario cancelled {a['job']}, not {job}")
    vw.answered(w, a, f"the cancellation of {job}", AREA)
    got = vw.wait_outcome(w, a["job_id"])
    assert got == outcome, f"{job} ended {got!r}, not {outcome}"


@then('the cancel is refused "{code:Name}", and drome\'s API received none of it')
def cancel_refused_none(context, code):
    w = context.world
    a = vw.last(w, "cancel")
    assert a["refused"], (f"{vw.not_built(w, AREA)}{a['surface']} answered the cancel: "
                          f"{json.dumps(a['answer'], default=str)[:400]}, not a refusal")
    assert vw.refused_with(a, code), (f"{a['surface']} refused the cancel {a['code']!r}, not {code}: "
                                      f"{json.dumps(a['answer'], default=str)[:400]}")
    if a["surface"] == vw.LIB:
        assert a["status"] == 0, (f"the library's refusal {code} has the status {a['status']!r}, not 0, "
                                  "a refusal of its own")
    assert a["sent"] == 0, (f"drome's API received {a['sent']} requests while {a['surface']} was asked "
                            "to cancel: it was not refused before drome was called")


# --- BS-506: a job that has an outcome is not cancelled (#209)


@then('the cancel is refused "{code:Name}"')
def cancel_refused(context, code):
    """Refused by drome, through whichever surface, naming the reason."""
    w = context.world
    a = vw.last(w, "cancel")
    assert a["refused"], (f"{a['surface']} answered the cancel of {a.get('job')}, which had an outcome: "
                          f"{json.dumps(a['answer'], default=str)[:400]}, not a refusal")
    assert vw.refused_with(a, code), (f"{a['surface']} refused the cancel {a['code']!r}, not {code}: "
                                      f"{json.dumps(a['answer'], default=str)[:400]}")


@then('the log of "{job:Name}" gains no record, and the state of "{same:Name}" still reads "{state:Name}"')
def log_unchanged(context, job, same, state):
    """The job's log has as many records as when it had ended, ENDED_GRACE seconds after the
    cancel was answered; view(show='state') and view(show='result') still give the state it ended in."""
    w = context.world
    ended = fn.state(w).get("ended")
    if same != job or not ended or ended["job"] != job:
        raise AssertionError(f"the scenario ran no job {job} to its end before the cancel")
    if ended["state"] != state:
        raise AssertionError(f"{job} ended {ended['state']}; the step expects {state}")
    time.sleep(ENDED_GRACE)
    records = w.log().records
    added = records[ended["records"]:]
    problems = []
    if len(records) != ended["records"]:
        problems.append(f"the log of {job} had {ended['records']} records when it ended "
                        f"{ended['state']}, and has {len(records)} after the cancel: "
                        f"{[(r.get('seq'), r.get('kind')) for r in added] or 'fewer'}")
    got = w.job() or {}
    if state not in (got.get("state"), got.get("outcome")):
        problems.append(f"view(show='state') gives {job} the state {got.get('state')!r} and the outcome "
                        f"{got.get('outcome')!r}, not {state}")
    result = w.api.view(job=w.job_id, show="result")
    if not isinstance(result, dict) or result.get("state") != state:
        problems.append(f"view(show='result') gives {json.dumps(result, default=str)[:300]}, not the "
                        f"state {state}")
    no_problems(problems)


# --- BS-436: the owner approves a schedule's version from every surface


@given('the schedule "{name:Name}" is declared by "{user:Name}", with versions {a:d} and {b:d}')
def declared_with_versions(context, name, user, a, b):
    w = context.world
    if (a, b) != (1, 2):
        raise AssertionError(f"the scenario declares versions 1 and 2, not {a} and {b}")
    st = sch.sched(w, name)
    st["by"], st["node"] = user, "quick"
    sch.register(w, name)
    st["cap"] += 1.0   # what version 2 changes: its period cap
    sch.register(w, name)


@given('the tool "{tool:Name}" is marked by "{owner:Name}" as from outside the trust boundary, and '
       'approved by "{who:Name}" for "{project:Name}"')
def tool_outside_approved(context, tool, owner, who, project):
    """Area 6.2's mark, and the owner's approval of the version registered through the library,
    as area 5.9's Givens approve."""
    w = context.world
    owner_only(owner)
    owner_only(who)
    ex.require(w)
    ex.mark_tool_outside(w, tool)
    o = ex.outside(w, tool)
    w.api.approve("Tool", tool, o["version"], project)
    ops(w)["outside"] = dict(o, project=project)


def approve_through(context, who, kind, name, surface):
    w = context.world
    owner_only(who)
    if kind != "Schedule":
        raise AssertionError(f"the step approves a Schedule, not a {kind}")
    got = vw.approve(w, surface, kind, name)
    vw.asked(w, "approve", surface, got, name=name)


@when('"{who:Name}" approves the {kind:Name} "{name:Name}" through the MCP server, naming no version')
def approves_mcp(context, who, kind, name):
    approve_through(context, who, kind, name, vw.MCP)


@when('"{who:Name}" approves the {kind:Name} "{name:Name}" through the CLI, naming no version')
def approves_cli(context, who, kind, name):
    approve_through(context, who, kind, name, vw.CLI)


@when('"{who:Name}" approves the {kind:Name} "{name:Name}" through the Python library, naming no version')
def approves_lib(context, who, kind, name):
    approve_through(context, who, kind, name, vw.LIB)


def list_through(context, who, surface):
    w = context.world
    owner_only(who)
    vw.asked(w, "approvals", surface, vw.approvals(w, surface))


@when('"{who:Name}" lists the approvals through the MCP server')
def lists_mcp(context, who):
    list_through(context, who, vw.MCP)


@when('"{who:Name}" lists the approvals through the CLI')
def lists_cli(context, who):
    list_through(context, who, vw.CLI)


@when('"{who:Name}" lists the approvals through the Python library')
def lists_lib(context, who):
    list_through(context, who, vw.LIB)


@then('the list holds the approval of "{name:Name}" with the kind "{kind:Name}", version {n:d} and its '
      'digest, and that of "{tool:Name}" with the kind "{tkind:Name}"')
def list_holds(context, name, kind, n, tool, tkind):
    w = context.world
    a = vw.last(w, "approvals")
    got = ex.approvals(vw.answered(w, a, "the approvals", AREA))
    want = digest_of(vw.drome_schedule(w, name), n)
    problems = []
    mine = [r for r in got if (r.get("kind"), r.get("name")) == (kind, name)]
    if not [r for r in mine if r.get("version") == n and want and r.get("digest") == want]:
        problems.append(f"it holds no approval of {kind} {name} version {n} with its digest {want!r}: "
                        f"{json.dumps(mine, default=str)[:400]}")
    if not [r for r in got if (r.get("kind"), r.get("name")) == (tkind, tool)]:
        problems.append(f"it holds no approval of {tkind} {tool}")
    no_problems([f"{a['surface']} listed {json.dumps(got, default=str)[:600]}: {p}" for p in problems])
