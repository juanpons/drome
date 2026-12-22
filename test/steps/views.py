# SPDX-License-Identifier: Apache-2.0
"""One view of a job or a schedule (BS-422 to BS-427; BEHAVIOUR-SPECS.md, 5.11; ARCHITECTURE.md,
"drome's API, from areas 5.11 and 5.12"): every surface reads a job through `view`, whose parts
answer as drome's reads of them do, a part keeps its refusal, a view that names the wrong things
is refused before drome is called, the old reads are gone, and a job's status is followed.

How each surface is reached, and what "drome's read" and "received none" are, is in
test/support/views.py. The steps shared with area 5.12 — the listing of the surfaces, a schedule's
view — are here too.

- **"Views <part> of j1"** names `show`; **"showing nothing"** leaves `show` out, which is `all`.
  j1 is run to its outcome first (support/receipts.py).
- **"Views "nothing" of j1"** names `show` `nothing`, which no part is; **"following"** adds
  `follow`; **"waiting 5 seconds"** adds `wait` 5.
- **"Follows the status of j3 from its admission"** starts following once j3 is admitted and its
  first node holds at the gate, so that every change of a node's state comes after the follower
  has attached; then the gate is let go, and the follow runs until it ends.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import policies, types  # noqa: E402,F401
from support import receipts as rc  # noqa: E402
from support import reports as rp  # noqa: E402
from support import skills as sk  # noqa: E402
from support import joins as jn  # noqa: E402
from support import views as vw  # noqa: E402

JOB_PARTS = set(vw.PARTS)


def no_problems(problems):
    assert not problems, "\n".join(problems)


def discharged(w, job):
    """j1, run to its outcome once: its id."""
    rc.of_job(w, job)
    if not w.job_id or not vw.outcome_of(w, w.job_id):
        rc.decided(w)
    return w.job_id


def view_job(context, who, job, surface, show=None, **more):
    """A view of the job; j1, the Background's, is run to its outcome first. A `show` that is no
    part (BS-425's "nothing") is refused before drome is called, so j1 is not run for it, and
    drome's reads are not made."""
    w = context.world
    jn_owner(who)
    vw.surface_of(surface)
    if show is not None and show not in JOB_PARTS:
        return refusal_view(context, who, surface, job=vw.job_alias(w, job), show=show, **more)
    job_id = discharged(w, job) if job == w.job_name else vw.job_alias(w, job)
    before = {p: vw.drome_part(w, job_id, p) for p in vw.PARTS}
    got = vw.view(w, surface, job=job_id, show=show, **more)
    return vw.asked(w, "view", surface, got, job=job, job_id=job_id, show=show, before=before)


def jn_owner(who):
    if who != "owner":
        raise AssertionError(f"the step is about owner, not {who}")


# --- BS-422: one view reads each part


@when('"{who:Name}" views "{part:Name}" of "{job:Name}" through the MCP server')
def views_part_mcp(context, who, part, job):
    view_job(context, who, job, vw.MCP, show=part)


@when('"{who:Name}" views "{part:Name}" of "{job:Name}" through the CLI')
def views_part_cli(context, who, part, job):
    view_job(context, who, job, vw.CLI, show=part)


@when('"{who:Name}" views "{part:Name}" of "{job:Name}" through the Python library')
def views_part_lib(context, who, part, job):
    view_job(context, who, job, vw.LIB, show=part)


@then('the answer equals drome\'s read of "{part:Name}" of "{job:Name}"')
def answer_equals_read(context, part, job):
    w = context.world
    a = vw.last(w, "view")
    if (a["job"], a["show"]) != (job, part):
        raise AssertionError(f"the scenario viewed {a['show']} of {a['job']}, not {part} of {job}")
    got = vw.answered(w, a, f"the {part} of {job}")
    after = vw.drome_part(w, a["job_id"], part)
    no_problems(vw.part_problems(part, got, a["before"][part], after))


# --- BS-423: showing nothing is all


@when('"{who:Name}" views "{job:Name}" through the MCP server, showing nothing')
def views_all_mcp(context, who, job):
    view_job(context, who, job, vw.MCP)


@when('"{who:Name}" views "{job:Name}" through the CLI, showing nothing')
def views_all_cli(context, who, job):
    view_job(context, who, job, vw.CLI)


@when('"{who:Name}" views "{job:Name}" through the Python library, showing nothing')
def views_all_lib(context, who, job):
    view_job(context, who, job, vw.LIB)


@then('the answer holds "{a:Name}", "{b:Name}", "{c:Name}", "{d:Name}" and "{e:Name}", each equal to '
      'drome\'s read of that part of "{job:Name}"')
def answer_holds_all(context, a, b, c, d, e, job):
    w = context.world
    names = [a, b, c, d, e]
    if set(names) != JOB_PARTS:
        raise AssertionError(f"a job's parts are {', '.join(vw.PARTS)}, not {', '.join(names)}")
    got_view = vw.last(w, "view")
    got = vw.answered(w, got_view, f"the view of {job}")
    if not isinstance(got, dict):
        raise AssertionError(f"{got_view['surface']} answered {got!r}, not one object holding the parts")
    problems = []
    if set(got) != JOB_PARTS:
        problems.append(f"the view holds {sorted(got)}, not the parts {sorted(JOB_PARTS)}")
    for part in vw.PARTS:
        if part in got:
            after = vw.drome_part(w, got_view["job_id"], part)
            problems += vw.part_problems(part, got[part], got_view["before"][part], after)
    no_problems(problems)


# --- BS-424: a part keeps its refusal


def view_then_all(context, who, part, job, surface, again):
    w = context.world
    if again != job:
        raise AssertionError(f"the scenario views {part} of {job}, then {again}")
    view_job(context, who, job, surface, show=part)
    view_job(context, who, job, surface)


@when('"{who:Name}" views "{part:Name}" of "{job:Name}" through the MCP server, and then views '
      '"{again:Name}" showing nothing')
def views_part_then_all_mcp(context, who, part, job, again):
    view_then_all(context, who, part, job, vw.MCP, again)


@when('"{who:Name}" views "{part:Name}" of "{job:Name}" through the CLI, and then views '
      '"{again:Name}" showing nothing')
def views_part_then_all_cli(context, who, part, job, again):
    view_then_all(context, who, part, job, vw.CLI, again)


@when('"{who:Name}" views "{part:Name}" of "{job:Name}" through the Python library, and then views '
      '"{again:Name}" showing nothing')
def views_part_then_all_lib(context, who, part, job, again):
    view_then_all(context, who, part, job, vw.LIB, again)


def two_views(w):
    views = [a for a in vw.state(w)["asked"] if a["kind"] == "view"]
    if len(views) < 2:
        raise AssertionError("the scenario made fewer than two views")
    return views[-2], views[-1]


@then('the first is refused "{code:Name}"')
def first_refused(context, code):
    first, _ = two_views(context.world)
    assert first["refused"], (f"{vw.not_built(context.world)}{first['surface']} answered the "
                              f"{first['show']} of {first['job']}: "
                              f"{json.dumps(first['answer'], default=str)[:400]}, not a refusal")
    assert vw.refused_with(first, code), (
        f"{first['surface']} refused the {first['show']} of {first['job']} {first['code']!r}, not "
        f"{code}: {json.dumps(first['answer'], default=str)[:400]}")


@then('in the second "{part:Name}" holds the refusal "{code:Name}", and "{a:Name}", "{b:Name}", '
      '"{c:Name}" and "{d:Name}" are answered')
def second_holds_refusal(context, part, code, a, b, c, d):
    w = context.world
    _, second = two_views(w)
    others = [a, b, c, d]
    if set(others) | {part} != JOB_PARTS:
        raise AssertionError(f"a job's parts are {', '.join(vw.PARTS)}, not {part} and {others}")
    got = vw.answered(w, second, f"the view of {second['job']}")
    if not isinstance(got, dict):
        raise AssertionError(f"{second['surface']} answered {got!r}, not one object holding the parts")
    problems = []
    held = got.get(part)
    if not (isinstance(held, dict) and held.get("error") == code):
        problems.append(f"{part} holds {json.dumps(held, default=str)[:300]}, not the refusal "
                        f"{{\"error\": \"{code}\"}}")
    for name in others:
        if name not in got:
            problems.append(f"the view holds no {name}")
        elif not isinstance(got[name], dict) or "error" in got[name]:
            problems.append(f"{name} is not answered: {json.dumps(got[name], default=str)[:300]}")
    no_problems(problems)


# --- BS-425: what a view may take


def refusal_view(context, who, surface, **what):
    w = context.world
    jn_owner(who)
    vw.surface_of(surface)
    got = vw.view(w, surface, **what)
    return vw.asked(w, "view", surface, got, job=what.get("job"), job_id=what.get("job"),
                    show=what.get("show"), before={})


@when('"{who:Name}" views neither a job nor a schedule through the CLI')
def views_neither_cli(context, who):
    refusal_view(context, who, vw.CLI)


@when('"{who:Name}" views both "{job:Name}" and the schedule "{name:Name}" through the MCP server')
def views_both_mcp(context, who, job, name):
    refusal_view(context, who, vw.MCP, job=vw.job_alias(context.world, job), schedule=name)


@when('"{who:Name}" views "{show:Name}" of the schedule "{name:Name}" through the MCP server')
def views_schedule_show_mcp(context, who, show, name):
    refusal_view(context, who, vw.MCP, schedule=name, show=show)


@when('"{who:Name}" views "{show:Name}" of "{job:Name}", following through the CLI')
def views_following_cli(context, who, show, job):
    refusal_view(context, who, vw.CLI, job=vw.job_alias(context.world, job), show=show, follow=True)


@when('"{who:Name}" views "{job:Name}", waiting {seconds:d} seconds through the Python library')
def views_waiting_lib(context, who, job, seconds):
    refusal_view(context, who, vw.LIB, job=vw.job_alias(context.world, job), wait=seconds)


@then('the view is refused "{code:Name}"')
def view_refused(context, code):
    """Refused by the surface itself, as ARCHITECTURE.md has it: the CLI exits 2, a usage error,
    and the library's Refused has `status` 0."""
    w = context.world
    a = vw.last(w, "view")
    assert a["refused"], (f"{vw.not_built(w)}{a['surface']} answered the view: "
                          f"{json.dumps(a['answer'], default=str)[:400]}, not a refusal")
    assert vw.refused_with(a, code), (f"{a['surface']} refused the view {a['code']!r}, not {code}: "
                                      f"{json.dumps(a['answer'], default=str)[:400]}")
    if a["surface"] == vw.CLI:
        assert a["status"] == 2, f"the CLI exited {a['status']} for {code}, not 2, a usage error"
    if a["surface"] == vw.LIB:
        assert a["status"] == 0, (f"the library's refusal {code} has the status {a['status']!r}, not 0, "
                                  "a refusal of its own")


@then("drome's API received none of them")
def received_none(context):
    w = context.world
    a = vw.last(w)
    assert a["sent"] == 0, (f"drome's API received {a['sent']} requests while {a['surface']} was asked "
                            f"for its {a['kind']}: it was not refused before drome was called")


# --- BS-426 and BS-437: the surfaces' names


@when("the MCP server's tools, the CLI's usage text and the Python library's methods are listed")
def surfaces_listed(context):
    w = context.world
    s = vw.state(w)
    s["names"] = {vw.MCP: set(jn.mcp_tools(w)), vw.CLI: vw.usage_commands(sk.usage(w)),
                  vw.LIB: vw.library_methods(w)}


def names(w):
    got = vw.state(w).get("names")
    if got is None:
        raise AssertionError("the surfaces were not listed before this step")
    return got


def has_problems(w, want, unwanted=(), surfaces=vw.SURFACES):
    problems = []
    listed = names(w)
    for surface in surfaces:
        missing = [n for n in want if n not in listed[surface]]
        kept = [n for n in unwanted if n in listed[surface]]
        if missing:
            problems.append(f"{surface} has no {', '.join(missing)}: it has {sorted(listed[surface])}")
        if kept:
            problems.append(f"{surface} still has {', '.join(kept)}")
    return problems


@then('each has "{a:Name}" and "{b:Name}", and none has "{c:Name}", "{d:Name}", "{e:Name}", "{f:Name}", '
      '"{g:Name}", "{h:Name}" or "{i:Name}"')
def each_has_and_none(context, a, b, c, d, e, f, g, h, i):
    w = context.world
    problems = has_problems(w, [a, b], [c, d, e, f, g, h, i])
    no_problems([f"{vw.not_built(w)}{p}" for p in problems])


@then('each has "{a:Name}", "{b:Name}", "{c:Name}", "{d:Name}", "{e:Name}", "{f:Name}" and "{g:Name}"')
def each_has_seven(context, a, b, c, d, e, f, g):
    w = context.world
    problems = has_problems(w, [a, b, c, d, e, f, g])
    no_problems([f"{vw.not_built(w, '5.12')}{p}" for p in problems])


@then('the Python library has none of "{a:Name}", "{b:Name}", "{c:Name}", "{d:Name}", "{e:Name}" or '
      '"{f:Name}"')
def library_has_none(context, a, b, c, d, e, f):
    w = context.world
    problems = has_problems(w, [], [a, b, c, d, e, f], surfaces=[vw.LIB])
    no_problems([f"{vw.not_built(w, '5.12')}{p}" for p in problems])


@then('the receipt of the result of "{job:Name}", read through the artifact on each surface, equals '
      'drome\'s receipt of it')
def receipt_through_artifact(context, job):
    w = context.world
    job_id = discharged(w, job)
    result = vw.drome_part(w, job_id, "result")
    digest = result.get("artifact") if isinstance(result, dict) else None
    if not isinstance(digest, str) or not digest:
        raise AssertionError(f"drome's read of the result of {job} names no artifact: {result!r}")
    want = vw.drome_receipt(w, digest)
    problems = []
    for surface in vw.SURFACES:
        got = vw.artifact_receipt(w, surface, digest)
        if got["refused"]:
            problems.append(f"{vw.not_built(w)}{surface} refused the receipt of {digest}: "
                            f"{json.dumps(got['answer'], default=str)[:300]}")
        elif got["answer"] != want:
            problems.append(f"{surface} answered the receipt "
                            f"{json.dumps(got['answer'], default=str, sort_keys=True)[:500]}, and drome "
                            f"{json.dumps(want, default=str, sort_keys=True)[:500]}")
    no_problems(problems)


# --- BS-427: a job's status, followed


@given('"{job:Name}" has the nodes "{first:Name}" and "{second:Name}", run one after the other')
def sequential_nodes(context, job, first, second):
    """Admitted when it is followed: the step says from when."""
    vw.state(context.world)["sequential"] = (job, first, second)


def follow(context, who, job, surface):
    w = context.world
    jn_owner(who)
    held = vw.state(w).get("sequential")
    if not held or held[0] != job:
        raise AssertionError(f"the scenario has no job {job} of two nodes run one after the other")
    _, first, second = held
    job_id = vw.sequential(w, job, first, second)
    follower = vw.Follower(w, surface, job_id)
    w.watchers.append(follower)
    time.sleep(vw.ATTACHED)
    follower.check()
    log = rp.Log(vw.drome_part(w, job_id, "log").get("records") or [])
    barrier = log.records[-1]["seq"] if log.records else 0
    policies.let_go(w, first)
    outcome = vw.wait_outcome(w, job_id)
    follower.wait_done()
    vw.state(w)["followed"] = {"job": job, "job_id": job_id, "barrier": barrier, "outcome": outcome,
                               "messages": follower.received(), "surface": surface,
                               "outcome_at_end": follower.outcome_at_end,
                               "nodes": (first, second)}


@when('"{who:Name}" follows the status of "{job:Name}" through the CLI from its admission')
def follows_cli(context, who, job):
    follow(context, who, job, vw.CLI)


@when('"{who:Name}" follows the status of "{job:Name}" through the Python library from its admission')
def follows_lib(context, who, job):
    follow(context, who, job, vw.LIB)


@then("one message comes for each change of a node's state, in order, and the follow ends once the job "
      "has an outcome")
def one_message_per_change(context):
    w = context.world
    f = vw.state(w).get("followed")
    if not f:
        raise AssertionError("no status was followed before this step")
    log = rp.Log(vw.drome_part(w, f["job_id"], "log").get("records") or [])
    after = [r for r in log.kind("node") if r["seq"] > f["barrier"]]
    changes = []
    for node in f["nodes"]:
        changes += rp.state_changes([r for r in after if r["body"].get("node") == node])
    changes.sort(key=lambda r: r["seq"])
    no_problems(vw.follow_problems(f["messages"], changes, f["outcome_at_end"]))
