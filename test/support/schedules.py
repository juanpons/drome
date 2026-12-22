# SPDX-License-Identifier: Apache-2.0
"""Area 5.8's world: a schedule, its firings and the jobs they admit (BEHAVIOUR-SPECS.md, 5.8;
ARCHITECTURE.md, "drome's API, from area 5.8").

- **The schedules** are `s1`, the Background's, declared by the owner, and `s2`, which `sa`
  declares; from area 5.12, `s3`, the owner's, whose trigger is manual. Each fires "every Monday at 07:00 in UTC", `cron: "0 7 * * 1"` with `timeZone: UTC`,
  and runs one inline job of one node. What the node is depends on the scenario: a program that
  hands over its output and ends (`quick`), a program that holds at the gate until it is let go
  (`hold`), an agent on the test model priced at COST per response (`agent`), or an agent that
  makes one call to ``probe-reads`` (`tool`).
- **A schedule is registered when a step first needs it**, since a Given after the Background may
  still say how it overlaps, what it does about missed firings and what it may spend (World.sched).
- **The clock is the seam of area 4.3.** Nothing here waits for a Monday: a firing is made due by
  moving the durable clock to just past the next 07:00 of a Monday in UTC (fire()). Before the
  first schedule is registered the clock is moved to an hour after one, so that the first firing
  falls a week less an hour after the schedule's first admission, and the scenario knows which of
  its firings fall in which period (POSITION). That also keeps a due time of the real clock from
  falling during a scenario: the next one is a week away, and every due time is one the test made.
- **Who is who.** `sa` is the scheduling agent and `person-1` a person, each with a members entry
  (support/answerers.py); the owner is the tests' own user. A job a firing admits is admitted as the
  schedule's declarer, so `sa` may declare jobs and schedules, and `person-1` schedules.
- **What a firing is** is read from `view(schedule=name)`, whose firings carry `due`, `outcome`
  (`ran`, `skipped` or `missed`), `job`, `reason` and `period`, as ARCHITECTURE.md has them; a job
  it admitted is read from view(show='state') and view(show='log'), whose `admitted` record names the schedule.
"""
import copy
import datetime
import math
import time

from support import answerers, clock, frontdoor, policies, programs
from support import budget as bd
from support.records import Log
from support.world import ACCEPT

SCHEDULE, OTHER, MANUAL = "s1", "s2", "s3"
CRON, ZONE = "0 7 * * 1", "UTC"
NODE = "n1"
TOOL, MODEL = "probe-reads", "tm"
PERSON, AGENT = answerers.PERSON_1, answerers.SCHEDULING_AGENT
HOUR, DAY, WEEK = 3600, 86400, 7 * 86400
POSITION = HOUR            # the schedules are first admitted an hour after a Monday's 07:00
MARGIN = 30                # how far past a due time the clock is moved
COST = 0.5                 # what each response of an agent on the test model costs, in dollars
CAP = 0.9                  # the period cap that two runs of COST reach and one does not
PERIOD = 22 * DAY          # firings 1 to 3 fall in period 0, firing 4 in period 1
UNLIMITED = (1000.0, 10 * 365 * DAY)   # a cap and a period that no scenario reaches
WAIT = 60.0                # the longest drome is waited for to decide a firing
LONG = 90.0                # ... and for a job to end
CALM = 3.0                 # how long a firing that is not decided is waited for
SETTLED = 2.0              # how long nothing new must happen for a firing to be taken as none
TERMINAL = {"discharged", "abandoned", "failed", "cancelled"}
OUTCOMES = {"ran", "skipped", "missed"}
NODES = ("quick", "hold", "agent", "tool")


# --- the world's notes


def state(w):
    """What this scenario's steps note of its schedules; one entry per schedule, made when a
    step first names it."""
    if not w.sched:
        w.sched = {"schedules": {}, "prepared": False, "positioned": False}
    return w.sched


def sched(w, name):
    got = state(w)["schedules"]
    if name not in got:
        if name not in (SCHEDULE, OTHER, MANUAL):
            raise AssertionError(f"the scenario has no schedule {name}")
        got[name] = {"name": name, "by": "owner", "node": "quick", "version": 0, "registered": False,
                     "overlap": None, "missed": None, "cap": UNLIMITED[0], "period": UNLIMITED[1],
                     "dues": [], "tool_v2": False, "manual": name == MANUAL}
    return got[name]


# --- time


def next_due(after):
    """The first Monday 07:00 in UTC after `after`, seconds since the epoch."""
    t = datetime.datetime.fromtimestamp(after, tz=datetime.timezone.utc)
    day = t.replace(hour=7, minute=0, second=0, microsecond=0)
    day += datetime.timedelta(days=(0 - t.weekday()) % 7)
    if day <= t:
        day += datetime.timedelta(days=7)
    return day.timestamp()


def when(text):
    """A firing's `due`, `at` or a period's start or end, as seconds since the epoch: RFC 3339 in
    UTC, as every time drome records is."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return float(text)
    if not isinstance(text, str):
        raise AssertionError(f"{text!r} is not a time")
    try:
        return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        raise AssertionError(f"{text!r} is not an RFC 3339 time") from None


def advance_to(w, target):
    """The durable clock moved to `target`, never back."""
    seconds = math.ceil(target - clock.now(w))
    if seconds > 0:
        clock.advance(w, seconds)


def position(w):
    """The clock an hour past a Monday's 07:00, once, before the first schedule exists. It moves
    nothing but the clock, so no firing is made."""
    s = state(w)
    if s["positioned"]:
        return
    s["positioned"] = True
    due = next_due(clock.now(w))
    advance_to(w, due + POSITION)


def fire(w, name):
    """The next due time of the schedule, made due: the clock is moved to just past it. Returns
    the due time."""
    due = next_due(clock.now(w))
    advance_to(w, due + MARGIN)
    sched(w, name)["dues"].append(due)
    return due


# --- what a schedule runs


def job_spec(w, st):
    """The job each firing admits, inline in the Schedule: one node, named NODE."""
    node = st["node"]
    if node == "quick":
        spec = {"program": {"image": w.program_image(), "script": programs.done()}, "tools": []}
        model = None
    elif node == "hold":
        spec = {"program": {"image": w.program_image(),
                            "script": programs.gated(NODE, [], '"done"')},
                "tools": [programs.GATE]}
        model = None
    else:
        spec = {"tools": [TOOL] if node == "tool" else []}
        model = MODEL
    doc = w.job_doc(f"job-of-{st['name']}", [(NODE, spec)], model=model)
    return copy.deepcopy(doc["spec"])


def manifest(w, name, zone=ZONE):
    """The Schedule, in the version it is at now; with `zone` None it names no time zone. A manual
    schedule's trigger is `manual` alone."""
    st = sched(w, name)
    trigger = {"cron": CRON}
    if zone is not None:
        trigger["timeZone"] = zone
    if st.get("manual"):
        trigger = {"manual": True}
    spec = {"trigger": trigger, "job": job_spec(w, st),
            "budget": {"perPeriodUsd": st["cap"], "periodSeconds": st["period"]}}
    if st["overlap"]:
        spec["overlap"] = st["overlap"]
    if st["missed"]:
        spec["missed"] = dict(st["missed"])
    return {"apiVersion": "drome/v0", "kind": "Schedule",
            "metadata": {"name": name, "version": st["version"] + 1}, "spec": spec}


def install(w, name):
    """What the schedule's job needs registered before it is declared: the base policy's channel,
    the acceptance contract's check, and for each kind of node the gate, or the test model with
    the response it is priced at, or the tool it calls."""
    st = sched(w, name)
    w.api  # noqa: B018 - drome must be there before anything is set up for it
    w.ensure_channel()
    w.ensure_contract_checks([{"kind": "Job", "spec": {"accepts": {"checks": [ACCEPT]}}}])
    w.job_name, w.node_name = f"job-of-{name}", NODE
    if st["node"] == "hold":
        policies.answer_node(w, NODE, then=programs.GATE_WAIT)
    elif st["node"] in ("agent", "tool"):
        if st["node"] == "agent" and MODEL not in w.prices:
            bd.price(w, MODEL, COST)
        elif MODEL not in w.models:
            w.register_model(MODEL)
        if st["node"] == "tool":
            if TOOL not in w.classes:
                w.add_tool(TOOL, "reads")
            w.script = [{"call": {"name": TOOL, "arguments": {"q": 1}}}]
        w.script_model()


def prepare(w):
    """The members of the scenario, `sa` and `person-1`, whom drome is started with before it is
    given anything; and the clock, positioned. Once. A scenario that sets "people" false leaves
    `person-1` out, so that it can be a member of another project alone (BS-434)."""
    s = state(w)
    if not s["prepared"]:
        s["prepared"] = True
        entries = {AGENT: (["Job", "Schedule"], [], None)}
        if s.get("people", True):
            entries[PERSON] = (["Schedule"], [], None)
        w.members_with(entries)
    position(w)


def apply_as(w, user, manifests):
    """apply() of `manifests` as `user`, the owner being the tests' own: one object per manifest,
    whatever the outcome."""
    if user == "owner":
        return w.submit(manifests)
    got = answerers.call(w.drome.socket, user, "apply", manifests)
    if "refused" in got:
        r = got["refused"]
        answer = {"error": r.get("error"), "reasons": r.get("reasons")}
    else:
        answer = got["ok"]
    return frontdoor.as_objects(answer, manifests)


def register(w, name, zone=ZONE):
    """The schedule declared, as its declarer, in its next version. drome must admit it."""
    st = sched(w, name)
    prepare(w)
    install(w, name)
    m = manifest(w, name, zone)
    o = apply_as(w, st["by"], [m])[0]
    if o.get("outcome") != "registered":
        raise AssertionError(f"drome answered {m['kind']} {name} {o.get('outcome')!r}, not "
                             f"'registered': {o.get('reasons')}")
    st["version"] += 1
    st["registered"] = True
    return o


def ensure(w, name):
    st = sched(w, name)
    if not st["registered"]:
        register(w, name)
    return st


# --- reading what drome recorded


def read(w, name):
    got = w.api.view(schedule=name)
    if not isinstance(got, dict) or not isinstance(got.get("firings"), list):
        raise AssertionError(f"schedule({name}) answered {got!r}, not an object with its firings")
    return got


def firing_for(firings, due, slack=2.0):
    """The firing that fell due at `due`, or None."""
    for f in firings:
        if abs(when(f.get("due")) - due) <= slack:
            return f
    return None


def poll(ask, timeout=WAIT, every=0.25):
    deadline = time.time() + timeout
    while True:
        got = ask()
        if got:
            return got
        if time.time() > deadline:
            return None
        time.sleep(every)


def decided(w, name, due, timeout=WAIT):
    """The firing due at `due` once drome has decided it, or None."""
    def ask():
        f = firing_for(read(w, name)["firings"], due)
        return f if f and f.get("outcome") in OUTCOMES else None
    return poll(ask, timeout)


def firing(w, name, due, timeout=WAIT):
    """The decided firing of `due`; the step fails if drome recorded none."""
    f = decided(w, name, due, timeout)
    if not f:
        got = [(x.get("due"), x.get("outcome"), x.get("reason")) for x in read(w, name)["firings"]]
        raise AssertionError(f"drome recorded no decision for the firing of {name} due at "
                             f"{iso(due)} within {timeout:.0f} s; its firings are {got}")
    return f


def iso(t):
    return datetime.datetime.fromtimestamp(t, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def ran(w, name):
    """The firings that ran, in order."""
    return [f for f in read(w, name)["firings"] if f.get("outcome") == "ran"]


def info(w, job):
    return w.api.view(job=job, show="state") or {}


def finished(w, job):
    got = info(w, job)
    return got.get("outcome") in TERMINAL or got.get("state") in TERMINAL


def wait_finished(w, job, timeout=LONG):
    if not poll(lambda: finished(w, job), timeout, 0.5):
        raise AssertionError(f"the job {job} did not end within {timeout:.0f} s: its state is "
                             f"{info(w, job).get('state')!r}")


def log_of(w, job):
    return Log(w.api.view(job=job, show="log")["records"])


def admitted(w, job):
    got = log_of(w, job).kind("admitted")
    if not got:
        raise AssertionError(f"the log of {job} holds no admitted record")
    return got[0]


def job_of(f):
    job = f.get("job")
    if not isinstance(job, str) or not job:
        raise AssertionError(f"the firing {f!r} ran and names no job")
    return job


# --- making a run happen


def run_once(w, name, finish=True):
    """The next firing of the schedule, which must run; waited to its end unless `finish` is
    false. Returns the firing."""
    due = fire(w, name)
    f = firing(w, name, due)
    if f.get("outcome") != "ran":
        raise AssertionError(f"the firing of {name} due at {iso(due)} did not run: it is "
                             f"{f.get('outcome')} for {f.get('reason')!r}")
    if finish:
        wait_finished(w, job_of(f))
    return f


def hold_run(w, name):
    """A run of the schedule that is going, and stays so: its node polls the gate."""
    st = ensure(w, name)
    if st["node"] != "hold":
        raise AssertionError(f"{name} does not run a node that holds at the gate")
    f = run_once(w, name, finish=False)
    job = job_of(f)
    w.wait_attempt(NODE, 1, job)
    w.wait_for(f"{NODE} of {job} polling its gate", lambda: policies.polls(w, NODE))
    st["going"] = job
    return f


def let_go(w):
    policies.let_go(w, NODE)


# --- stopping drome across firings


def stop(w):
    """drome stopped, as the tests stop it between scenarios' steps: its state is kept."""
    w.api  # noqa: B018
    w.drome.stop()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w._api = None


def restart_at(w, target):
    """drome started again over the same state, with the clock moved to `target` before recovery
    runs (`--advance-clock`, ARCHITECTURE.md, "The clock across a restart")."""
    seconds = math.ceil(target - clock.now(w))
    if seconds <= 0:
        raise AssertionError(f"the clock stands at {iso(clock.now(w))}, past the time the scenario "
                             f"restarts drome at, {iso(target)}")
    w.drome.once = ["--advance-clock", str(seconds)]
    w.cascade["advanced"] = w.cascade.get("advanced", 0) + seconds
    w.start_error, w._api, w.built = None, None, None
    w.drome.start()
    w.first_answer_of(lambda api: api.raw.build())


# --- what the firings must say (shown on made-up firings in test_schedules.py)


def missed_problems(firings, dues, runs, why):
    """What is wrong with the firings of `dues` if drome ran `runs` of them: each is decided
    once; those that ran name a job, the latest one when one ran; each that did not is `missed`,
    names no job and says why, as `why` says: the latest firing's reason, when it was not the run,
    is `down`, and every one's is `outside-window` when none was inside the window."""
    out = []
    mine = []
    for d in dues:
        found = [f for f in firings if abs(when(f.get("due")) - d) <= 2.0]
        if len(found) != 1:
            out.append(f"the firing due at {iso(d)} has {len(found)} records, not one")
            continue
        mine.append(found[0])
    if out:
        return out
    ran = [f for f in mine if f.get("outcome") == "ran"]
    if len(ran) != runs:
        out.append(f"{len(ran)} of the {len(mine)} firings ran, not {runs}: "
                   f"{[f.get('outcome') for f in mine]}")
    for f in ran:
        if not f.get("job"):
            out.append(f"the firing due at {f.get('due')} ran and names no job")
    if runs and ran and ran[-1] is not mine[-1]:
        out.append("the firing that ran is not the latest of the firings that fell due")
    for f in mine:
        if f in ran:
            continue
        if f.get("outcome") != "missed":
            out.append(f"the firing due at {f.get('due')} did not run and is recorded "
                       f"{f.get('outcome')!r}, not missed")
        elif f.get("reason") != why:
            out.append(f"the firing due at {f.get('due')} is missed for {f.get('reason')!r}, "
                       f"not {why!r}")
        if f.get("job"):
            out.append(f"the firing due at {f.get('due')} did not run and names the job {f.get('job')}")
    return out


def skipped_problems(f, reason):
    """What is wrong with `f` as a firing skipped for `reason`: it did not run, names no job and
    says why."""
    out = []
    if f.get("outcome") != "skipped":
        out.append(f"the firing due at {f.get('due')} is {f.get('outcome')!r}, not skipped")
    if f.get("reason") != reason:
        out.append(f"the firing due at {f.get('due')} is skipped for {f.get('reason')!r}, "
                   f"not {reason!r}")
    if f.get("job"):
        out.append(f"the firing due at {f.get('due')} was skipped and names the job {f.get('job')}")
    return out


def period_problems(f, index, length):
    """What is wrong with the period a firing records: its index, and a start and an end `length`
    seconds apart."""
    p = f.get("period")
    if not isinstance(p, dict):
        return [f"the firing due at {f.get('due')} records no period: {p!r}"]
    out = []
    if p.get("index") != index:
        out.append(f"the firing due at {f.get('due')} is charged to period {p.get('index')!r}, "
                   f"not {index}")
    try:
        if abs(when(p.get("end")) - when(p.get("start")) - length) > 1.0:
            out.append(f"the period {p!r} is not {length} seconds long")
    except AssertionError as e:
        out.append(f"the period {p!r}: {e}")
    return out


# --- area 5.12: a schedule's operations, and its cancellation


def call_as(w, user, method, *args, **kwargs):
    """The client's `method` as `user`, the owner being the tests' own: {"ok": its answer} or
    {"refused": {"error", "reasons", "status", "body"}}, as support/answerers.py's call() answers
    for another user."""
    if user != "owner":
        try:
            return answerers.call(w.drome.socket, user, method, *args, **kwargs)
        except AssertionError as e:
            if method in ("suspend", "resume") and "unexpected keyword argument" in str(e):
                raise AssertionError(f"not implemented: the client's {method}() does not take what area "
                                     f"5.14 gives it: {e}") from None
            raise
    drome = w.api.drome
    fn = getattr(w.api.raw, method, None)
    if fn is None:
        raise AssertionError(f"not implemented: the client has no {method}()")
    try:
        return {"ok": fn(*args, **kwargs)}
    except drome.Refused as e:
        return {"refused": {"error": e.error, "reasons": e.reasons, "status": e.status,
                            "body": getattr(e, "body", None)}}
    except drome.NotReachable as e:
        raise AssertionError(f"drome not reachable: {method}(): {e}") from None
    except TypeError as e:
        area = "5.14" if method in ("suspend", "resume") else "5.12"
        raise AssertionError(f"not implemented: the client's {method}() does not take what area {area} "
                             f"gives it: {e}") from None


def refusal_names(got, code):
    """Whether a call_as() answer is a refusal naming `code`, as its error or in its reasons."""
    r = got.get("refused") if isinstance(got, dict) else None
    if not r:
        return False
    return r.get("error") == code or code in json_text(r)


def json_text(value):
    import json
    return json.dumps(value, ensure_ascii=False, default=str)


def cancel_owner(w, name):
    """The owner's cancellation of the schedule, through the library, which drome must record:
    its answer."""
    got = call_as(w, "owner", "cancel", schedule=name)
    if "refused" in got:
        r = got["refused"]
        raise AssertionError(f"drome refused the cancellation of {name}: {r.get('status')} "
                             f"{r.get('error')}: {r.get('reasons')}")
    sched(w, name)["cancelled"] = got["ok"]
    return got["ok"]


def queued(w, name, due, timeout=CALM + 5):
    """The firing due at `due` once drome has recorded it queued, or None."""
    def ask():
        f = firing_for(read(w, name)["firings"], due)
        return f if f and f.get("outcome") == "queued" else None
    return poll(ask, timeout)


def numbered(w, name, n, timeout=WAIT):
    """Firing number `n` of the schedule once drome has decided it, or None."""
    def ask():
        found = [f for f in read(w, name)["firings"] if f.get("firing") == n]
        return found[0] if found and found[0].get("outcome") in OUTCOMES else None
    return poll(ask, timeout)


def assert_asked_refused(w, code):
    """The request area 5.8's or this area's step asked for, refused naming `code`: for
    steps/endpoint_models.py's "the request is refused", whose wording is shared."""
    got = w.sched.get("asked")
    assert got and "refused" in got, f"drome did not refuse the request: {got}"
    assert refusal_names(got, code), (
        f"drome refused the request {got['refused'].get('status')} {got['refused'].get('error')!r}, "
        f"not {code}: {got['refused'].get('reasons')}")
