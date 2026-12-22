# SPDX-License-Identifier: Apache-2.0
"""Suspending and resuming a job (BS-442 to BS-447; BEHAVIOUR-SPECS.md, 5.14; ARCHITECTURE.md,
"drome's API, from area 5.14"): a suspended job starts no attempt, not a retry and not an
answer's, until it is resumed; what runs finishes; its questions expire and its deadline runs on,
unless a new one is set; a suspension is recorded, shown and counted; and every surface suspends
and resumes a job.

How the jobs are made, how the operations are called and how the test clock is read is in
test/support/suspensions.py; the surfaces, `j2` and `j3` are area 5.11's (test/support/views.py).

- **"The attempt of n1 fails with class transient"** and **"asks a question"** are told to the
  attempt running when j1 was suspended, through the gate; **"owner answers it"** is `answer`
  through the API, while j1 is suspended.
- **"n1 finishes"** lets `n1` of j3 go: it hands over its output, which is checked and published.
- **"No attempt … starts while suspended, and one starts after"** reads the log's
  `attempt-started` records against the `suspended` and `resumed` records' sequence numbers.
- **BS-445's acts** are made at their times on the test clock; what is left of "n seconds pass"
  after the last act is moved by the Then, which reads the job just before its expected time and
  then at it (ARCHITECTURE.md, "For the test session").
- **BS-447's `j1`** is area 5.6's job, run to its discharge first; `s1` is area 5.8's schedule,
  named only, since both refusals it meets are the surface's own.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import clock, policies, programs, types  # noqa: E402,F401
from support import receipts as rc  # noqa: E402
from support import schedules as sch  # noqa: E402
from support import suspensions as sp  # noqa: E402
from support import views as vw  # noqa: E402


def no_problems(problems):
    assert not problems, "\n".join(problems)


def owner_only(*who):
    for x in who:
        if x != "owner":
            raise AssertionError(f"the step is about owner, not {x}")


def of_j1(w, job):
    sp.of_j1(w, job)
    if not w.job_id:
        raise AssertionError(f"{job} was not admitted before this step")
    return w.job_id


# --- BS-442: a suspended job starts no attempt


@when('"{who:Name}" suspends "{job:Name}", "{node:Name}" finishes, and "{again:Name}" resumes "{job2:Name}"')
def suspends_finishes_resumes(context, who, job, node, again, job2):
    w = context.world
    owner_only(who, again)
    held = vw.state(w).get("sequential")
    if not held or (held[0], held[1]) != (job, node) or job2 != job:
        raise AssertionError(f"the scenario has no job {job} whose first node {node} is running")
    job_id = vw.job_alias(w, job)
    if job_id == job:
        raise AssertionError(f"{job} was not admitted before this step")
    sp.suspend(w, job_id)
    policies.let_go(w, node)
    sp.wait_log(w, f"the publication of {node}'s output",
                lambda lg: [r for r in lg.kind("publication") if r["body"].get("node") == node], job_id=job_id)
    sp.pause()
    sp.resume(w, job_id)
    second = held[2]
    sp.wait_log(w, f"an attempt of {second} started after {job} was resumed",
                lambda lg: sp.started(lg, second), job_id=job_id)
    sp.state(w)["job"] = job_id


@then('the attempt of "{node:Name}" ends "{outcome:Name}" and publishes while "{job:Name}" is suspended')
def ends_and_publishes_while_suspended(context, node, outcome, job):
    w = context.world
    lg = sp.log(w, vw.job_alias(w, job))
    sus, res = sp.window(lg, f"{node}'s attempt")
    attempts = {r["body"].get("attempt") for r in sp.started(lg, node)}
    ends = [r for r in lg.kind("attempt-ended") if r["body"].get("attempt") in attempts
            and r["body"].get("outcome") == outcome]
    pubs = [r for r in lg.kind("publication") if r["body"].get("node") == node]
    inside = (lambda s: s > sus and (res is None or s < res))
    problems = []
    if not [r for r in ends if inside(r["seq"])]:
        problems.append(f"no attempt of {node} ended {outcome} while {job} was suspended: its ends are "
                        f"{[(r['seq'], r['body'].get('outcome')) for r in lg.kind('attempt-ended')]}, the "
                        f"suspension from {sus} to {res}")
    if not [r for r in pubs if inside(r["seq"])]:
        problems.append(f"{node} published nothing while {job} was suspended: its publications are at "
                        f"{[r['seq'] for r in pubs]}, the suspension from {sus} to {res}")
    no_problems(problems)


@then('no attempt of "{node:Name}" starts before "{job:Name}" is resumed, and one starts after')
def none_before_resumed(context, node, job):
    w = context.world
    no_problems(sp.attempts_problems(sp.log(w, vw.job_alias(w, job)), node))


# --- BS-443: a retry and an answer's attempt wait for the resumption


@given('"{node:Name}" is running in "{job:Name}"')
def running_in(context, node, job):
    w = context.world
    sp.of_j1(w, job, node)
    sp.running_in(w)


def suspended_then(context, who, job, node, act):
    w = context.world
    owner_only(who)
    job_id = of_j1(w, job)
    sp.of_j1(w, job, node)
    sp.suspend(w, job_id)
    act(w, job_id)
    sp.pause()
    sp.resume(w, job_id)
    sp.wait_log(w, f"the next attempt of {node} started after {job} was resumed",
                lambda lg: (lambda s: s if len(s) >= 2 else None)(sp.started(lg, node)))


def fails_transient(w, job_id):
    sp.steer(w, programs.GATE_FAIL)
    sp.wait_log(w, f"the attempt of {sp.NODE} ended failed",
                lambda lg: lg.kind("attempt-ended", outcome="failed"))


def asks_and_answered(w, job_id):
    sp.steer(w, sp.GATE_ASK)
    q = w.wait_for(f"{sp.NODE} blocked with an open question", lambda: sp.open_question(w),
                   sp.STARTED_WAIT)
    w.api.answer(job_id, q, sp.answer_text(w))
    sp.wait_log(w, f"the answer to {q} recorded", lambda lg: lg.kind("answer", question=q))


@when('"{who:Name}" suspends "{job:Name}", the attempt of "{node:Name}" fails with class "{cls:Name}", '
      'and "{again:Name}" resumes "{job2:Name}"')
def suspends_fails_resumes(context, who, job, node, cls, again, job2):
    owner_only(again)
    if (cls, job2) != ("transient", job):
        raise AssertionError(f"the attempt fails transient and {job} is resumed, not {cls} and {job2}")
    suspended_then(context, who, job, node, fails_transient)


@when('"{who:Name}" suspends "{job:Name}", the attempt of "{node:Name}" asks a question, and '
      '"{answerer:Name}" answers it, and "{again:Name}" resumes "{job2:Name}"')
def suspends_asks_resumes(context, who, job, node, answerer, again, job2):
    owner_only(answerer, again)
    if job2 != job:
        raise AssertionError(f"the scenario resumes {job2}, not {job}")
    suspended_then(context, who, job, node, asks_and_answered)


@then('no next attempt of "{node:Name}" starts while "{job:Name}" is suspended, and one starts after')
def no_next_while_suspended(context, node, job):
    w = context.world
    no_problems(sp.attempts_problems(sp.log(w, of_j1(w, job)), node, earlier=1))


# --- BS-444: a suspended job's questions stay open, and expire


@given('"{node:Name}" has an open question with a deadline of {s:d} seconds and the expiry action '
       '"{action:Name}"')
def open_question(context, node, s, action):
    w = context.world
    sp.of_j1(w, w.job_name, node)
    sp.asking(w, s, action)
    sp.state(w)["question deadline"] = s


@when('"{who:Name}" suspends "{job:Name}", and {s:d} seconds pass on the test clock')
def suspends_and_time_passes(context, who, job, s):
    w = context.world
    owner_only(who)
    job_id = of_j1(w, job)
    if s != sp.state(w).get("question deadline"):
        raise AssertionError(f"the question's deadline is {sp.state(w).get('question deadline')} s, not {s}")
    sp.suspend(w, job_id)
    clock.advance(w, s)
    q = sp.state(w)["question"]
    sp.wait_log(w, f"the question {q} recorded expired", lambda lg: lg.kind("expired", question=q))
    w.settle()


@then('the question is recorded expired and "{node:Name}" fails, while "{job:Name}" is suspended')
def expired_while_suspended(context, node, job):
    w = context.world
    lg = sp.log(w, of_j1(w, job))
    q = sp.state(w)["question"]
    sus, res = sp.window(lg, "the expiry")
    problems = []
    expired = lg.kind("expired", question=q)
    failed = [r for r in lg.kind("node") if r["body"].get("node") == node and r["body"].get("state") == "failed"]
    if not expired:
        problems.append(f"the question {q} is not recorded expired")
    elif expired[0]["seq"] < sus:
        problems.append(f"the question {q} expired before {job} was suspended")
    if not failed:
        problems.append(f"{node} did not fail: its node records are "
                        f"{[r['body'].get('state') for r in lg.kind('node') if r['body'].get('node') == node]}")
    elif failed[0]["seq"] < sus:
        problems.append(f"{node} failed before {job} was suspended")
    if res is not None:
        problems.append(f"{job} was resumed, at the record {res}, though nobody resumed it")
    no_problems(problems)


# --- BS-445: a suspended job's deadline keeps running, and can be set again


def acts_on_clock(context, who, job, acts):
    """`acts`: (seconds after the admission, op, new deadline or None), made in order."""
    w = context.world
    owner_only(who)
    job_id = of_j1(w, job)
    for seconds, op, deadline in acts:
        sp.at(w, seconds)
        sp.api_act(w, op, job_id, deadline)


@when('"{who:Name}" suspends "{job:Name}" after {t:d} seconds, and {s:d} seconds pass on the test clock')
def suspends_after(context, who, job, t, s):
    acts_on_clock(context, who, job, [(t, "suspend", None)])


@when('"{who:Name}" suspends "{job:Name}" after {t:d} seconds with a new deadline of {d:d} seconds, '
      '{s:d} seconds pass, and "{again:Name}" resumes "{job2:Name}"')
def suspends_new_deadline_resumes(context, who, job, t, d, s, again, job2):
    owner_only(again)
    if job2 != job:
        raise AssertionError(f"the scenario resumes {job2}, not {job}")
    acts_on_clock(context, who, job, [(t, "suspend", d), (t + s, "resume", None)])


@when('"{who:Name}" suspends "{job:Name}" after {t:d} seconds, and resumes it after {r:d} seconds with '
      'a new deadline of {d:d} seconds')
def suspends_resumes_new_deadline(context, who, job, t, r, d):
    acts_on_clock(context, who, job, [(t, "suspend", None), (r, "resume", d)])


@then('"{job:Name}" is recorded "{outcome:Name}" with the reason "{reason:Name}" at {n:d} seconds after '
      'its admission, and not before')
def recorded_at(context, job, outcome, reason, n):
    w = context.world
    job_id = of_j1(w, job)
    a = sp.state(w).setdefault("admitted", sp.admitted_at(w))
    sp.advance_to(w, a + n - sp.BEFORE, f"{n - sp.BEFORE:.0f} s after the admission")
    early = sp.ended(sp.log(w, job_id))
    assert not early, (f"{sp.not_built(w)}{job} was recorded {early[0].get('kind')} "
                       f"{sp.json_of(early[0]['body'], 300)} at {early[0].get('at')}, before {n} s after "
                       f"its admission")
    sp.advance_to(w, a + n, f"{n} s after the admission")
    try:
        rec = sp.wait_log(w, f"{job} recorded {outcome}", lambda lg: lg.kind(outcome), sp.STARTED_WAIT)[0]
    except AssertionError as e:
        got = sp.ended(sp.log(w, job_id))
        raise AssertionError(f"{sp.not_built(w)}{e}; it is recorded "
                             f"{[r.get('kind') for r in got] or 'with no end'}") from None
    problems = []
    if rec["body"].get("reason") != reason:
        problems.append(f"it was recorded {outcome} for {rec['body'].get('reason')!r}, not {reason}")
    lasted = sp.moment(rec.get("at")) - a
    if not (n - 1 <= lasted <= n + sp.SLACK):
        problems.append(f"it was recorded {outcome} {lasted:.1f} s after its admission, not at {n}")
    no_problems([f"{job}: {p}" for p in problems])
    sp.state(w)["ended"] = rec


@then('"{job:Name}" is still suspended when it is abandoned')
def still_suspended(context, job):
    w = context.world
    lg = sp.log(w, of_j1(w, job))
    end = lg.kind("abandoned")
    if not end:
        raise AssertionError(f"{job} is not recorded abandoned")
    sus, res = sp.window(lg, "the abandonment")
    assert sus < end[0]["seq"] and (res is None or res > end[0]["seq"]), (
        f"{job} was suspended at the record {sus} and resumed at {res}, so not suspended when it was "
        f"abandoned at {end[0]['seq']}")


@then('the "{kind:Name}" record of "{job:Name}" names the new deadline and "{who:Name}"')
def record_names_deadline(context, kind, job, who):
    w = context.world
    owner_only(who)
    lg = sp.log(w, of_j1(w, job))
    acts = [a for a in sp.state(w)["acts"] if a["deadline"] is not None]
    if not acts:
        raise AssertionError("the scenario set no new deadline")
    op = {"suspended": "suspend", "resumed": "resume"}.get(kind)
    if acts[-1]["op"] != op:
        raise AssertionError(f"the new deadline was given to {acts[-1]['op']}, not to the {kind} record")
    found = sp.one(lg, kind, f"the {kind} record")
    no_problems([f"the {kind} record {sp.json_of(found[-1]['body'], 300)}: {p}"
                 for p in sp.deadline_problems(found[-1], acts[-1]["deadline"], w.me())])


# --- BS-446: a suspension is recorded, shown and counted


@when('"{who:Name}" suspends "{job:Name}", {s:d} seconds pass on the test clock, "{again:Name}" resumes '
      '"{job2:Name}", and "{job3:Name}" is discharged')
def suspension_counted(context, who, job, s, again, job2, job3):
    w = context.world
    owner_only(who, again)
    if job2 != job or job3 != job:
        raise AssertionError(f"the scenario is about {job}, not {job2} and {job3}")
    job_id = of_j1(w, job)
    reads = sp.state(w)["reads"]
    started = time.monotonic()
    sp.suspend(w, job_id)
    reads["during"] = {p: vw.drome_part(w, job_id, p) for p in ("state", "status")}
    clock.advance(w, s)
    sp.resume(w, job_id)
    reads["real"] = time.monotonic() - started
    reads["advanced"] = s
    policies.let_go(w, sp.NODE)
    got = vw.wait_outcome(w, job_id)
    if got != "discharged":
        raise AssertionError(f"{job} ended {got!r}, not discharged")
    reads["after"] = {p: vw.drome_part(w, job_id, p) for p in ("state", "status")}


@then('the log of "{job:Name}" holds one "{a:Name}" and one "{b:Name}" record, each naming "{who:Name}"')
def one_each(context, job, a, b, who):
    w = context.world
    owner_only(who)
    lg = sp.log(w, of_j1(w, job))
    problems = []
    for kind in (a, b):
        found = lg.kind(kind)
        if len(found) != 1:
            problems.append(f"{sp.not_built(w)}the log holds {len(found)} {kind} records, not one")
        for r in found:
            problems += [f"the {kind} record {sp.json_of(r['body'], 300)}: {p}" for p in sp.by_problems(r, w.me())]
    no_problems(problems)


@then('the state and the status of "{job:Name}" read while it was suspended named "{what:Name}", with '
      '"{who:Name}" and its time, and after it did not')
def shown_while_suspended(context, job, what, who):
    w = context.world
    owner_only(who)
    if what != "suspended":
        raise AssertionError(f"the step reads a suspension, not {what}")
    reads = sp.state(w)["reads"]
    if "during" not in reads:
        raise AssertionError(f"{job} was not read while suspended")
    lg = sp.log(w, of_j1(w, job))
    record = sp.one(lg, "suspended", "the suspension")[0]
    problems = []
    for part in ("state", "status"):
        problems += sp.shown_problems(reads["during"][part], part, w.me(), record)
        after = reads["after"][part]
        if not isinstance(after, dict):
            problems.append(f"the {part} after is {after!r}, not an object")
            continue
        if part == "state" and after.get("state") == "suspended":
            problems.append("the state after the resumption still names suspended")
        if after.get("suspended") is not None:
            problems.append(f"the {part} after the resumption names suspended {after.get('suspended')!r}, "
                            "not null")
    no_problems([f"{sp.not_built(w)}{p}" for p in problems])


@then('the report of "{job:Name}" counts at least {n:d} seconds waiting, {m:d} of them suspended')
def report_counts(context, job, n, m):
    w = context.world
    job_id = of_j1(w, job)
    reads = sp.state(w)["reads"]
    report = vw.drome_part(w, job_id, "report")
    waiting = report.get("waiting") if isinstance(report, dict) else None
    if not isinstance(waiting, dict):
        raise AssertionError(f"{sp.not_built(w)}the report's waiting is {waiting!r}, not "
                             "{\"seconds\", \"suspended\"}")
    seconds, suspended = waiting.get("seconds"), waiting.get("suspended")
    problems = []
    longest = m + (reads.get("real") or 0) + 2
    if not isinstance(suspended, (int, float)) or not (m <= suspended <= longest):
        problems.append(f"it counts {suspended!r} s suspended, not {m}: the job was suspended for {m} s on "
                        f"the test clock and {reads.get('real', 0):.1f} s of real time")
    if not isinstance(seconds, (int, float)) or seconds < n or (
            isinstance(suspended, (int, float)) and seconds < suspended):
        problems.append(f"it counts {seconds!r} s waiting, not at least {n} and its suspended time")
    no_problems([f"the report's waiting {sp.json_of(waiting, 200)}: {p}" for p in problems])


# --- BS-450: a job never suspended counts no time suspended


@when('"{job:Name}" is discharged, never suspended')
def discharged_never_suspended(context, job):
    """n1, polling its gate, is let go, and the job runs to its discharge; nothing suspends it."""
    w = context.world
    job_id = of_j1(w, job)
    policies.let_go(w, sp.NODE)
    got = vw.wait_outcome(w, job_id)
    if got != "discharged":
        raise AssertionError(f"{job} ended {got!r}, not discharged")
    lg = sp.log(w, job_id)
    found = [k for k in ("suspended", "resumed") if lg.kind(k)]
    if found:
        raise AssertionError(f"the log of {job} holds {found} records, though nothing suspended it")


@then('the report of "{job:Name}" counts {n:d} seconds suspended, written in its body with no minus sign')
def report_counts_no_minus(context, job, n):
    """The report's raw JSON, as drome writes it (ARCHITECTURE.md, "drome's API, from areas 1.9 and
    5.15": "Written in its body with no minus sign")."""
    w = context.world
    job_id = of_j1(w, job)
    data = sp.raw_body(w, vw.part_path(job_id, "report"))
    no_problems([f"{sp.not_built(w)}the report of {job}: {p}" for p in sp.suspended_problems(data, n)])


# --- BS-447: a job is suspended and resumed from every surface


def discharged(w, job):
    """j1, area 5.6's job, run to its discharge once: its id."""
    rc.of_job(w, job)
    if not w.job_id or not vw.outcome_of(w, w.job_id):
        rc.decided(w)
    return w.job_id


def every_operation(context, who, j2, j1, s1, d, surface):
    w = context.world
    owner_only(who)
    sch.sched(w, s1)
    running = vw.job_alias(w, j2)
    if running == j2:
        raise AssertionError(f"{j2} was not admitted before this step")
    done = discharged(w, j1)
    server = vw.mcp_server(w) if surface == vw.MCP else None
    try:
        got = [sp.surface_act(w, surface, op, job=running, server=server)
               for op in ("suspend", "suspend", "resume", "resume")]
        got.append(sp.surface_act(w, surface, "suspend", job=done, server=server))
        got.append(sp.surface_act(w, surface, "suspend", server=server))
        got.append(sp.surface_act(w, surface, "suspend", schedule=s1, deadline=d, server=server))
    finally:
        if server:
            server.stop()
    sp.state(w)["surfaces"] = {"surface": surface, "answers": got, "j2": running}


@when('"{who:Name}", through the MCP server, suspends "{j2:Name}", suspends it again, resumes it, resumes '
      'it again, suspends "{j1:Name}", suspends naming neither a job nor a schedule, and suspends '
      '"{s1:Name}" with a new deadline of {d:d} seconds')
def every_operation_mcp(context, who, j2, j1, s1, d):
    every_operation(context, who, j2, j1, s1, d, vw.MCP)


@when('"{who:Name}", through the CLI, suspends "{j2:Name}", suspends it again, resumes it, resumes it '
      'again, suspends "{j1:Name}", suspends naming neither a job nor a schedule, and suspends "{s1:Name}" '
      'with a new deadline of {d:d} seconds')
def every_operation_cli(context, who, j2, j1, s1, d):
    every_operation(context, who, j2, j1, s1, d, vw.CLI)


@when('"{who:Name}", through the Python library, suspends "{j2:Name}", suspends it again, resumes it, '
      'resumes it again, suspends "{j1:Name}", suspends naming neither a job nor a schedule, and suspends '
      '"{s1:Name}" with a new deadline of {d:d} seconds')
def every_operation_lib(context, who, j2, j1, s1, d):
    every_operation(context, who, j2, j1, s1, d, vw.LIB)


def surfaces(w):
    got = sp.state(w).get("surfaces")
    if not got:
        raise AssertionError("no surface suspended or resumed anything before this step")
    return got


@then('the four answers for "{job:Name}" are "{a:Name}" changed, unchanged, "{b:Name}" changed, and '
      'unchanged')
def four_answers(context, job, a, b):
    w = context.world
    s = surfaces(w)
    want = [(a, True), (a, False), (b, True), (b, False)]
    problems = []
    for k, (got, (st, changed)) in enumerate(zip(s["answers"][:4], want), 1):
        if got["refused"]:
            problems.append(f"{sp.not_built(w)}answer {k} is a refusal: {sp.json_of(got['answer'], 300)}")
            continue
        answer = got["answer"] if isinstance(got["answer"], dict) else {}
        if (answer.get("job"), answer.get("state"), answer.get("changed")) != (s["j2"], st, changed):
            problems.append(f"answer {k} is {sp.json_of(got['answer'], 300)}, not {job} {st} with changed "
                            f"{str(changed).lower()}")
    no_problems([f"{s['surface']}: {p}" for p in problems])


@then('suspending "{job:Name}" is refused "{code:Name}"')
def suspending_refused(context, job, code):
    w = context.world
    s = surfaces(w)
    got = s["answers"][4]
    assert got["refused"], (f"{sp.not_built(w)}{s['surface']} suspended the discharged {job}: "
                            f"{sp.json_of(got['answer'], 300)}")
    assert vw.refused_with(got, code), (f"{s['surface']} refused to suspend {job} {got['code']!r}, not "
                                        f"{code}: {sp.json_of(got['answer'], 300)}")


@then('the last two are refused "{a:Name}" and "{b:Name}", and drome\'s API received neither')
def last_two_refused(context, a, b):
    """Refused by the surface itself, as area 5.11 answers it: the CLI exits 2, a usage error, and
    the library's Refused has `status` 0; nothing reached drome."""
    w = context.world
    s = surfaces(w)
    problems = []
    for got, code in zip(s["answers"][5:], (a, b)):
        if not got["refused"]:
            problems.append(f"{sp.not_built(w)}it answered {sp.json_of(got['answer'], 300)}, not a refusal "
                            f"{code}")
            continue
        if not vw.refused_with(got, code):
            problems.append(f"{sp.not_built(w)}it refused {got['code']!r}, not {code}: "
                            f"{sp.json_of(got['answer'], 300)}")
        if got["surface"] == vw.CLI and got["status"] != 2:
            problems.append(f"the CLI exited {got['status']} for {code}, not 2, a usage error")
        if got["surface"] == vw.LIB and got["status"] != 0:
            problems.append(f"the library's refusal {code} has the status {got['status']!r}, not 0")
        if got["sent"]:
            problems.append(f"drome's API received {got['sent']} requests for the refusal {code}")
    no_problems([f"{s['surface']}: {p}" for p in problems])
