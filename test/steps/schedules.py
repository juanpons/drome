# SPDX-License-Identifier: Apache-2.0
"""Schedules (BEHAVIOUR-SPECS.md, 5.8; ARCHITECTURE.md, "drome's API, from area 5.8"): each firing
is a job of its own, a time is never implied, overlapping runs and missed firings are handled as
declared, a run that did not happen is on record, a schedule spends within its period, an agent's
schedule waits for a person, and a person suspends one at once.

The schedules are `s1` and `s2` of support/schedules.py, registered when a step first needs them.
A firing is made due by moving the durable clock to just past its time, and what drome decided is
read from `view(schedule=name)`.

- **Where a scenario's wording leaves a choice**: "fires at its next due time" (BS-300) is read as
  a firing that runs, so the run that was going is let go and ends first, since a firing that falls
  due while a run goes is another scenario's (BS-211); "the new run starts" is a job admitted by
  the firing, with its first attempt started.
- **The reasons** a firing that did not run is recorded with are those ARCHITECTURE.md names:
  `overlap`, `budget`, `unapproved` and `suspended` for a skipped one, `down` and `outside-window`
  for a missed one.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import answerers  # noqa: E402
from support import budget as bd  # noqa: E402
from support import schedules as sch  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import moment  # noqa: E402

DEFAULT_ZONE_REASON = "timezone"   # what a refusal of a cron with no zone names: the field timeZone


def no_problems(problems):
    assert not problems, "\n".join(problems)


def calm(w, name, seconds=sch.SETTLED):
    """What the firings are after nothing has happened for a while, so that a firing that must not
    start is not found a moment too soon."""
    time.sleep(seconds)
    return sch.read(w, name)["firings"]


# --- the Background, and what a schedule is declared to do


@given('the schedule "{name:Name}" fires a job every Monday at 07:00 in the time zone "{zone:Name}"')
def background(context, name, zone):
    """Only names the schedule: it is registered when a step first needs it, since a Given may
    still say how it overlaps, what it does about missed firings and what it spends."""
    if zone != sch.ZONE:
        raise AssertionError(f"the scenario's schedules fire in {sch.ZONE}, not {zone}")
    sch.sched(context.world, name)


@given('"{name:Name}" declares the overlap policy "{overlap:Name}"')
def overlap_policy(context, name, overlap):
    """`none` declares no policy, which skips (FS-291)."""
    st = sch.sched(context.world, name)
    if st["registered"]:
        raise AssertionError(f"{name} is registered: its overlap policy is declared before")
    if overlap not in ("skip", "queue", "replace", "none"):
        raise AssertionError(f"the scenario's overlap policies are skip, queue, replace and none, "
                             f"not {overlap}")
    st["overlap"] = None if overlap == "none" else overlap


@given('"{name:Name}" declares a missed-firing window of {hours:d} hours')
def missed_window(context, name, hours):
    st = sch.sched(context.world, name)
    if st["registered"]:
        raise AssertionError(f"{name} is registered: its missed-firing window is declared before")
    st["missed"] = {"runLatest": True, "withinSeconds": hours * 3600}


# --- BS-209: each firing is a new job


@given('version {n:d} of "{tool:Name}" is published between two firings of "{name:Name}"')
def published_between(context, n, tool, name):
    """The job each firing admits calls the tool once, so that the version each firing resolved is
    on its log; the new version is published once the first run has ended."""
    if (tool, n) != (sch.TOOL, 2):
        raise AssertionError(f"the scenario publishes version 2 of {sch.TOOL}, not version {n} of {tool}")
    st = sch.sched(context.world, name)
    st["node"], st["tool_v2"] = "tool", True


@when('"{name:Name}" fires twice')
def fires_twice(context, name):
    w = context.world
    st = sch.ensure(w, name)
    first = sch.run_once(w, name)
    if st["tool_v2"]:
        w.settings.setdefault(sch.TOOL, {})["idempotencyKey"] = "supported"
        w.register_tool(sch.TOOL)
        assert w.versions[sch.TOOL] == 2, f"{sch.TOOL} is at version {w.versions[sch.TOOL]}, not 2"
    second = sch.run_once(w, name)
    st["runs"] = [first, second]


@then("there are {n:d} jobs with separate logs")
def separate_logs(context, n):
    w = context.world
    got = sch.ran(w, sch.SCHEDULE)
    assert len(got) == n, f"{len(got)} firings of {sch.SCHEDULE} ran, not {n}: {got}"
    jobs = [sch.job_of(f) for f in got]
    assert len(set(jobs)) == n, f"the {n} firings admitted the jobs {jobs}, which are not {n} jobs"
    numbers = []
    for f, job in zip(got, jobs):
        log = sch.log_of(w, job)
        records = log.kind("admitted")
        assert len(records) == 1, f"the log of {job} holds {len(records)} admitted records, not its own"
        by = records[0]["body"].get("schedule")
        assert isinstance(by, dict) and by.get("name") == sch.SCHEDULE, (
            f"the admitted record of {job} names the schedule {by!r}, not {sch.SCHEDULE}")
        numbers.append(by.get("firing"))
    assert len(set(map(json.dumps, numbers))) == n, f"the jobs name the firings {numbers}, not one each"


def versions_called(w, job, tool):
    return {(r["body"].get("target") or {}).get("version")
            for r in sch.log_of(w, job).intents(target=tool, target_kind="tool")}


@then('the second resolved "{tool:Name}" to version {n:d}')
def second_resolved(context, tool, n):
    w = context.world
    got = sch.ran(w, sch.SCHEDULE)
    assert len(got) >= 2, f"{len(got)} firings of {sch.SCHEDULE} ran, not two"
    first, second = (versions_called(w, sch.job_of(f), tool) for f in got[:2])
    assert second == {n}, f"the second job called {tool} at the versions {sorted(map(str, second))}, not {n}"
    assert first == {n - 1}, (f"the first job called {tool} at the versions {sorted(map(str, first))}, "
                              f"not {n - 1}: its references were not resolved at its own firing")


# --- BS-210: a time is never implied


def declare(w, user, zone):
    """The Schedule, declared as `user`, with the zone or none; drome's answer is kept."""
    sch.prepare(w)
    sch.install(w, sch.SCHEDULE)
    m = sch.manifest(w, sch.SCHEDULE, zone)
    w.sched["declared"] = sch.apply_as(w, user, [m])[0]


@when('"{user:Name}" declares a schedule firing every Monday at 07:00 with no time zone')
def declares_without_zone(context, user):
    declare(context.world, user, None)


@when('"{user:Name}" declares a schedule firing every Monday at 07:00 in the time zone "{zone:Name}"')
def declares_with_zone(context, user, zone):
    declare(context.world, user, zone)


@then("the schedule is rejected")
def rejected(context):
    got = context.world.sched.get("declared")
    assert got, "no schedule was declared"
    assert got.get("outcome") == "refused", (
        f"drome answered the schedule with no time zone {got.get('outcome')!r}, not refused")
    reasons = json.dumps(got.get("reasons") or [], ensure_ascii=False).lower()
    assert DEFAULT_ZONE_REASON in reasons, (
        f"the reasons for refusing the schedule do not name its time zone: {got.get('reasons')}")


@then("the schedule is admitted")
def admitted_schedule(context):
    got = context.world.sched.get("declared")
    assert got, "no schedule was declared"
    assert got.get("outcome") == "registered", (
        f"drome answered the schedule in the time zone {got.get('outcome')!r}, not registered: "
        f"{got.get('reasons')}")


# --- BS-211: overlapping runs


def going(context, name):
    w = context.world
    sch.sched(w, name)["node"] = "hold"
    sch.hold_run(w, name)


@given('the previous run of "{name:Name}" is still going when the next firing is due')
def previous_run_going(context, name):
    going(context, name)


@given('a run of "{name:Name}" is going')
def a_run_is_going(context, name):
    going(context, name)


@when("the next firing is due")
def next_firing_due(context):
    """The clock is moved to the next due time with the run going, and the firing is waited for:
    a firing that is queued is not decided until the run ends, so it may not come."""
    w = context.world
    st = sch.sched(w, sch.SCHEDULE)
    st["attempts_before"] = len(sch.log_of(w, st["going"]).attempts_of(sch.NODE))
    due = sch.fire(w, sch.SCHEDULE)
    st["next_due"] = due
    st["firing"] = sch.decided(w, sch.SCHEDULE, due, timeout=sch.CALM + 5)


@then("the new run is skipped")
def new_run_skipped(context):
    w = context.world
    st = sch.sched(w, sch.SCHEDULE)
    f = st["firing"]
    assert f, (f"drome decided no firing of {sch.SCHEDULE} due at {sch.iso(st['next_due'])}: a firing "
               "that is skipped is recorded (FS-293)")
    no_problems(sch.skipped_problems(f, "overlap"))
    firings = calm(w, sch.SCHEDULE)
    ran = [x for x in firings if x.get("outcome") == "ran"]
    assert len(ran) == 1, f"{len(ran)} firings of {sch.SCHEDULE} ran, not only the run that was going"


@then("the new run starts after the previous one ends")
def new_run_after(context):
    w = context.world
    st = sch.sched(w, sch.SCHEDULE)
    previous = st["going"]
    f = st["firing"]
    assert not f or f.get("outcome") != "skipped", (
        f"the firing was skipped for {f.get('reason')!r}, not held until the previous run ends")
    firings = calm(w, sch.SCHEDULE)
    assert len([x for x in firings if x.get("outcome") == "ran"]) == 1, (
        "the new run started while the previous one was going")
    sch.let_go(w)
    sch.wait_finished(w, previous)
    f = sch.firing(w, sch.SCHEDULE, st["next_due"])
    assert f.get("outcome") == "ran", (f"the firing due at {sch.iso(st['next_due'])} is "
                                       f"{f.get('outcome')} for {f.get('reason')!r}, not run")
    new = sch.job_of(f)
    ended = [r for r in sch.log_of(w, previous).records if r["kind"] in sch.TERMINAL]
    assert ended, f"the log of the previous run {previous} records no outcome"
    start = sch.admitted(w, new)
    assert moment(start["at"]) >= moment(ended[-1]["at"]), (
        f"the new run was admitted at {start['at']}, before the previous one ended at {ended[-1]['at']}")
    w.wait_attempt(sch.NODE, 1, new)


@then("the new run starts, and the previous one starts no new attempt and has its running attempts "
      "cancelled")
def new_run_replaces(context):
    w = context.world
    st = sch.sched(w, sch.SCHEDULE)
    previous = st["going"]
    f = sch.firing(w, sch.SCHEDULE, st["next_due"])
    assert f.get("outcome") == "ran", (f"the firing due at {sch.iso(st['next_due'])} is "
                                       f"{f.get('outcome')} for {f.get('reason')!r}, not run")
    new = sch.job_of(f)
    assert new != previous, "the new run is the previous one"
    w.wait_attempt(sch.NODE, 1, new)
    abandoned = sch.poll(lambda: sch.log_of(w, previous).kind("abandoned"), sch.WAIT)
    assert abandoned, f"the log of the previous run {previous} records no abandoned"
    body = abandoned[0]["body"]
    assert body.get("reason") == "replaced" and body.get("firing"), (
        f"the previous run was abandoned as {body!r}, not for \"replaced\" by the new firing")

    def cancelled():
        log = sch.log_of(w, previous)
        started = [a.get("attempt") for a in log.attempts_of(sch.NODE)]
        ended = {r["body"].get("attempt"): r["body"].get("outcome") for r in log.kind("attempt-ended")}
        return bool(started) and all(ended.get(a) == "cancelled" for a in started)
    assert sch.poll(cancelled, sch.WAIT), (
        "the running attempts of the previous run did not all end cancelled: "
        f"{[(r['body'].get('attempt'), r['body'].get('outcome')) for r in sch.log_of(w, previous).kind('attempt-ended')]}")
    log = sch.log_of(w, previous)
    started = log.attempts_of(sch.NODE)
    assert len(started) == st["attempts_before"], (
        f"the previous run has {len(started)} attempts, not the {st['attempts_before']} it had")
    after = [r for r in log.kind("attempt-started") if r["seq"] > abandoned[0]["seq"]]
    assert not after, f"the previous run started {len(after)} attempts after it was abandoned"


# --- BS-212: missed firings


@given('drome is stopped across {n:d} firings of "{name:Name}"')
def stopped_across(context, n, name):
    """drome stops with the schedule registered; the firings are the next n due times, which the
    clock reaches while it is stopped (the restart's step)."""
    w = context.world
    st = sch.ensure(w, name)
    dues, t = [], sch.clock.now(w)
    for _ in range(n):
        d = sch.next_due(t)
        dues.append(d)
        t = d + 1
    st["missed_dues"] = dues
    sch.stop(w)


@when("drome is restarted {hours:d} hours after the latest firing")
def restarted_after(context, hours):
    w = context.world
    st = sch.sched(w, sch.SCHEDULE)
    sch.restart_at(w, st["missed_dues"][-1] + hours * 3600)


def after_restart(w, name):
    """Every firing of the stop decided, and nothing further after a while: the firings, in the
    order of their due times."""
    st = sch.sched(w, name)
    dues = st["missed_dues"]

    def all_decided():
        got = sch.read(w, name)["firings"]
        return all((lambda f: f and f.get("outcome") in sch.OUTCOMES)(sch.firing_for(got, d))
                   for d in dues)
    if not sch.poll(all_decided, sch.WAIT):
        got = [(f.get("due"), f.get("outcome"), f.get("reason")) for f in sch.read(w, name)["firings"]]
        raise AssertionError(f"drome did not decide the {len(dues)} firings that fell due while it was "
                             f"stopped, at {[sch.iso(d) for d in dues]}: its firings are {got}")
    return calm(w, name)


def count_runs(w, name, n):
    firings = after_restart(w, name)
    st = sch.sched(w, name)
    ran = [f for f in firings if f.get("outcome") == "ran"]
    assert len(ran) == n, f"{len(ran)} runs of {name} started, not {n}: {[(f.get('due'), f.get('outcome'), f.get('reason')) for f in firings]}"
    st["expected_runs"] = n
    if n:
        sch.job_of(ran[0])


@then('exactly {n:d} run of "{name:Name}" starts')
def exactly_runs(context, n, name):
    count_runs(context.world, name, n)


@then('no run of "{name:Name}" starts')
def no_run(context, name):
    count_runs(context.world, name, 0)


@then("every firing that did not run is recorded as missed, with why")
def recorded_as_missed(context):
    w = context.world
    st = sch.sched(w, sch.SCHEDULE)
    runs = st["expected_runs"]
    why = "down" if runs else "outside-window"
    no_problems(sch.missed_problems(sch.read(w, sch.SCHEDULE)["firings"], st["missed_dues"], runs, why))


# --- BS-213: a schedule spends within its period


@given('the period cap of "{name:Name}" is reached after {n:d} runs')
def cap_reached(context, name, n):
    """Each run is one response of the test model, which costs COST; the cap is below two runs'
    spend and above one's. The first n firings run, each to its end, so that their spend is
    settled."""
    w = context.world
    if n != 2:
        raise AssertionError(f"the scenario's cap is reached after 2 runs of {sch.COST} dollars, not {n}")
    st = sch.sched(w, name)
    st["node"], st["cap"], st["period"] = "agent", sch.CAP, sch.PERIOD
    sch.ensure(w, name)
    spent = 0.0
    for _ in range(n):
        f = sch.run_once(w, name)
        spent += bd.spend_at(sch.log_of(w, sch.job_of(f)))
    assert spent >= sch.CAP, (f"the {n} runs cost {spent} dollars in all, which does not reach the cap "
                              f"of {sch.CAP}: the premise of the scenario does not hold")


@when("\"{name:Name}\" fires a third time in the same period, and a fourth time in the next one")
def third_and_fourth(context, name):
    w = context.world
    for _ in range(2):
        sch.firing(w, name, sch.fire(w, name))


def firing_n(w, name, n):
    due = sch.sched(w, name)["dues"][n - 1]
    return sch.firing(w, name, due)


@then("no job is admitted for the third firing")
def third_admits_none(context):
    w = context.world
    f = firing_n(w, sch.SCHEDULE, 3)
    assert f.get("outcome") != "ran" and not f.get("job"), (
        f"the third firing is {f.get('outcome')} and names the job {f.get('job')}")
    due = sch.when(f["due"])
    ran = [x for x in sch.ran(w, sch.SCHEDULE) if sch.when(x["due"]) <= due]
    assert len(ran) == 2, f"{len(ran)} firings up to the third ran, not the first two"


@then("the third firing is recorded as skipped for budget, naming its period")
def third_skipped(context):
    w = context.world
    f = firing_n(w, sch.SCHEDULE, 3)
    no_problems(sch.skipped_problems(f, "budget") + sch.period_problems(f, 0, sch.PERIOD))
    for n in (1, 2):
        no_problems(sch.period_problems(firing_n(w, sch.SCHEDULE, n), 0, sch.PERIOD))


@then("a job is admitted for the fourth firing")
def fourth_admits(context):
    w = context.world
    f = firing_n(w, sch.SCHEDULE, 4)
    assert f.get("outcome") == "ran", (f"the fourth firing is {f.get('outcome')} for {f.get('reason')!r}, "
                                       "not run")
    sch.admitted(w, sch.job_of(f))
    no_problems(sch.period_problems(f, 1, sch.PERIOD))


# --- BS-214: an agent's schedule waits for a person


@given('the schedule "{name:Name}" is declared by "{user:Name}"')
def declared_by(context, name, user):
    w = context.world
    st = sch.sched(w, name)
    st["by"], st["node"] = user, "quick"
    sch.register(w, name)


def the_agents(w):
    st = sch.sched(w, sch.OTHER)
    if not st["registered"]:
        raise AssertionError(f"{sch.OTHER} is not declared")
    return st


@when("its first due time passes")
def first_due_passes(context):
    w = context.world
    st = the_agents(w)
    due = sch.fire(w, sch.OTHER)
    st["first"] = sch.decided(w, sch.OTHER, due, timeout=sch.CALM + 5)


@then('"{name:Name}" has not fired')
def has_not_fired(context, name):
    w = context.world
    st = the_agents(w)
    f = st["first"]
    assert f, (f"drome decided no firing of {name} at its first due time: a firing that did not run "
               "is recorded (FS-293)")
    no_problems(sch.skipped_problems(f, "unapproved"))
    assert not sch.ran(w, name), f"{name} fired, though no person approved it"


@then('after "{person:Name}" approves it, "{name:Name}" fires at its next due time')
def fires_after_approval(context, person, name):
    w = context.world
    st = the_agents(w)
    answerers.ok(w.drome.socket, person, "approve", "Schedule", name, version=st["version"])
    f = sch.run_once(w, name)
    assert f.get("version") == st["version"], (
        f"the firing ran version {f.get('version')} of {name}, not {st['version']}")
    by = sch.admitted(w, sch.job_of(f))["body"].get("by")
    assert by == st["by"], f"the job of the firing was admitted by {by!r}, not by {st['by']}"


@then('after "{agent:Name}" publishes version {n:d} of "{name:Name}", it does not fire again until '
      '"{person:Name}" approves that version')
def waits_for_the_version(context, agent, n, name, person):
    w = context.world
    st = the_agents(w)
    assert agent == st["by"], f"{name} is declared by {st['by']}, not {agent}"
    before = len(sch.ran(w, name))
    st["cap"] += 1.0   # what the agent changes: its own period cap, which no approval covered
    sch.register(w, name)
    assert st["version"] == n, f"{name} is at version {st['version']}, not {n}"
    due = sch.fire(w, name)
    f = sch.firing(w, name, due)
    no_problems(sch.skipped_problems(f, "unapproved"))
    assert len(sch.ran(w, name)) == before, f"{name} fired version {n} before a person approved it"
    answerers.ok(w.drome.socket, person, "approve", "Schedule", name, version=n)
    f = sch.run_once(w, name)
    assert f.get("version") == n, f"the firing ran version {f.get('version')} of {name}, not {n}"


# --- BS-215 and BS-300: suspending


@when('"{user:Name}" suspends "{name:Name}"')
def suspends(context, user, name):
    """From area 5.14, a schedule is suspended by `suspend(schedule=name)`; a client that does not
    take it is that area not built."""
    w = context.world
    try:
        if user == "owner":
            w.api.suspend(schedule=name)
        else:
            answerers.ok(w.drome.socket, user, "suspend", schedule=name)
    except AssertionError as e:
        if "5.14" in w.areas_built() or "unexpected keyword argument" not in str(e):
            raise
        raise AssertionError(f"not implemented: drome's build does not list area 5.14, whose client "
                             f"suspends a schedule by suspend(schedule=...): {e}") from None


@then('no firing of "{name:Name}" is admitted after "{user:Name}" suspends it')
def none_after_suspension(context, name, user):
    w = context.world
    before = len(sch.ran(w, name))
    due = sch.fire(w, name)
    f = sch.firing(w, name, due)
    no_problems(sch.skipped_problems(f, "suspended"))
    firings = calm(w, name)
    assert len([x for x in firings if x.get("outcome") == "ran"]) == before, (
        f"a firing of {name} was admitted after {user} suspended it")
    state = sch.read(w, name).get("state")
    assert state == "suspended", f"{name} is {state!r}, not suspended"


@then("the running job completes")
def running_completes(context):
    w = context.world
    job = sch.sched(w, sch.SCHEDULE)["going"]
    sch.let_go(w)
    sch.wait_finished(w, job)
    outcome = sch.info(w, job).get("outcome")
    assert outcome == "discharged", f"the running job ended {outcome!r}, not discharged: it was interrupted"


@when('"{user:Name}" asks to suspend "{name:Name}"')
def asks_to_suspend(context, user, name):
    w = context.world
    w.sched["asked"] = sch.call_as(w, user, "suspend", schedule=name)


@then('the request from "{user:Name}" is refused')
def request_refused(context, user):
    w = context.world
    got = w.sched.get("asked")
    assert got and "refused" in got, f"drome did not refuse the request from {user}: {got}"
    text = json.dumps(got["refused"], ensure_ascii=False, default=str)
    assert "not-a-person" in text, f"drome refused {user} for {text}, not as not-a-person"
    state = sch.read(w, sch.SCHEDULE).get("state")
    assert state == "active", f"{sch.SCHEDULE} is {state!r} after the refusal, not active"


@then('"{name:Name}" fires at its next due time')
def fires_next(context, name):
    """The run that was going, if one is, ends first, so that the firing is not one an overlap
    skips (BS-215, BS-300); with none going (BS-434, BS-436), the next due time is made due."""
    w = context.world
    job = sch.sched(w, name).get("going")
    if job:
        sch.let_go(w)
        sch.wait_finished(w, job)
    sch.run_once(w, name)
