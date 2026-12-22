# SPDX-License-Identifier: Apache-2.0
"""How many calls a Model takes at once (BEHAVIOUR-SPECS.md, 3.5, BS-682 to BS-684; ARCHITECTURE.md,
"drome's API, from area 3.5").

How the scenarios are set up is support/concurrency.py's docstring.
"""
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import concurrency as cc  # noqa: E402
from support import projects as pj  # noqa: E402
from support import requests_to as rt  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import Log, moment  # noqa: E402


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- the Models


@given('the Model "{model:Name}" "concurrency" {n:d}')
@given('the Model "{model:Name}" declares "concurrency" {n:d}')
def model_concurrency(context, model, n):
    cc.model(context.world, model, n)


@given('the Model "{model:Name}" no "concurrency"')
def model_unlimited(context, model):
    cc.model(context.world, model)


# --- BS-682


@given('"{a:Name}", "{b:Name}" and "{c:Name}" are derivation nodes on "{model:Name}", ready at once, each '
       'making {n:d} requests')
def three_nodes(context, a, b, c, model, n):
    w = context.world
    if cc.state(w).get("model") != model:
        raise AssertionError(f"the scenario registered no Model {model} before this step")
    for node in (a, b, c):
        cc.route(w, node, model, cc.calls(n - 1))
    w.policy_of(w.job_name)["approvers"] = [w.me()]
    cc.state(w)["nodes"] = [a, b, c]


@given('the test model holds each response for {s:d} second')
@given('the test model holds each response for {s:d} seconds')
def holds_each(context, s):
    w = context.world
    w.model_setup.append((cc.state(w).get("double") or "tm", "delay", {"seconds": s}))
    cc.state(w)["delay"] = s


@given('the second request of "{node:Name}" is answered with a request to a person, which "{who:Name}" '
       'answers')
def second_is_request(context, node, who):
    w = context.world
    if who != "owner":
        raise AssertionError(f"the scenario's person is owner, not {who}")
    steps = w.routes[node]["steps"]
    if len(steps) < 2:
        raise AssertionError(f"{node} makes fewer than two requests")
    steps[1] = rt.end_call("owner", f"a request of {node} to a person")
    others = [n for n in cc.state(w).get("nodes") or [] if n != node]
    cc.answer_after_others(w, node, others)
    cc.state(w)["blocked"] = node


@then('the test model had at most {n:d} requests open at once')
@then('the test model had at most {n:d} request open at once')
def at_most_open(context, n):
    w = context.world
    most = cc.most_open(w)
    assert 1 <= most <= n, f"the test model had at most {most} requests open at once, not at most {n}"


@then('"{a:Name}", "{b:Name}" and "{c:Name}" succeeded')
def three_succeeded(context, a, b, c):
    cc.succeeded(context.world, [a, b, c])


@then('the requests were served in the order they were sent, and "{a:Name}" and "{c:Name}" finished while '
      '"{b:Name}" was blocked')
def fifo_and_blocked(context, a, c, b):
    w = context.world
    log = w.log()
    sent = cc.intents(w, cc.state(w)["model"], log)
    problems = []
    asked = [cc.asked_at(r) for r in sent]
    if asked != sorted(asked):
        problems.append(f"the requests asked at {[round(x, 2) for x in asked]}, in the order sent, which is "
                        "not the order they asked in")
    if any(r["body"].get("queuedMs") is None for r in sent):
        problems.append("an intent records no queuedMs")
    blocked = [r for r in log.kind("attempt-ended")
               if r["body"].get("outcome") == "blocked" and r["body"].get("node", b) == b
               and r["body"].get("attempt") in {s.get("attempt") for s in log.attempts_of(b)}]
    later = log.attempts_of(b)
    if not blocked or len(later) < 2:
        problems.append(f"{b} was not blocked and started again: {len(blocked)} blocked endings, "
                        f"{len(later)} attempts")
    else:
        start, again = blocked[0]["seq"], next(r for r in log.kind("attempt-started")
                                               if r["body"].get("attempt") == later[1].get("attempt"))["seq"]
        for node in (a, c):
            pubs = [r["seq"] for r in log.kind("publication") if r["body"].get("node") == node]
            if not pubs or not (start < pubs[0] < again):
                problems.append(f"{node} published at {pubs[:1]}, not between {b}'s block at {start} and its "
                                f"next attempt at {again}")
    no_problems("the order of the requests", problems)


@then('"{a:Name}", "{b:Name}" and "{c:Name}" had requests open at the same time')
def open_together(context, a, b, c):
    w = context.world
    got = cc.double(w).control("received")["received"]
    routes = {n: w.routes[n]["match"] for n in (a, b, c)}
    spans = {}
    for n, text in routes.items():
        spans[n] = [(e["arrivedAt"], e.get("doneAt") or time.time()) for e in got
                    if text in str(e.get("body"))]
    for x in spans[a]:
        for y in spans[b]:
            for z in spans[c]:
                if max(x[0], y[0], z[0]) < min(x[1], y[1], z[1]):
                    return
    raise AssertionError(f"no moment had a request of each of {a}, {b} and {c} open: {spans}")


# --- BS-683


@given('the Model "{ma:Name}" in "{pa:Name}" declares "concurrency" {na:d}, and the Model "{mb:Name}" in '
       '"{pb:Name}" declares "concurrency" {nb:d}, both naming the test model')
def two_projects_models(context, ma, pa, na, mb, pb, nb):
    w = context.world
    cc.require(w)
    if "tm" not in w.doubles:
        w.register_model("tm")
    for project in (pa, pb):
        pj.set_project(w, project)
    for name, project, n in ((ma, pa, na), (mb, pb, nb)):
        manifest = {"apiVersion": "drome/v0", "kind": "Model",
                    "metadata": {"name": name, "version": 1, "project": project},
                    "spec": cc.model_spec(w, "tm", n)}
        pj.registered(w, pj.OWNER, manifest)
    cc.state(w).update(double="tm", models={ma: pa, mb: pb})


@given('a job in "{pa:Name}" with two nodes on "{ma:Name}", and a job in "{pb:Name}" with two nodes on '
       '"{mb:Name}", all ready at once')
def two_project_jobs(context, pa, ma, pb, mb):
    w = context.world
    cc.project_jobs(w, [("ja", pa, ma, ["a1", "a2"]), ("jb", pb, mb, ["b1", "b2"])])


@when('both jobs run')
def both_run(context):
    w = context.world
    jobs = cc.state(w).get("jobs") or {}
    answers = {}
    for name, j in jobs.items():
        answers[name] = pj.apply_as(w, pj.OWNER, [j["manifest"]])[0]
    cc.state(w)["answers"] = answers

    def ended():
        out = {}
        for name, j in jobs.items():
            job = answers[name].get("job")
            if not job:
                return {"refused": name}
            got = w.api.view(job=job, show="state") or {}
            ends = {got.get("state"), got.get("outcome")} - {None}
            if not ends & {"discharged", "abandoned", "failed", "cancelled"}:
                return None
            out[name] = sorted(ends)
        return out
    try:
        cc.state(w)["ended"] = w.wait_for("both jobs ended", ended, 120.0)
    except AssertionError:
        pass


@then('both jobs succeeded')
def both_succeeded(context):
    """FS-702: a job is discharged once its result is published, which cancels its other node, so
    the jobs are judged, not their nodes: a job that succeeded is `discharged` (ARCHITECTURE.md,
    "Job: admitted → running → discharged")."""
    w = context.world
    got = cc.state(w).get("ended") or {}
    answers = cc.state(w).get("answers") or {}
    refused = {k: (a.get("outcome"), a.get("reasons")) for k, a in answers.items() if not a.get("job")}
    assert not refused, f"jobs were not admitted: {refused}"
    bad = {n: s for n, s in got.items() if "discharged" not in s}
    assert len(got) == 2 and not bad, f"the two jobs ended {got or 'not within 120 s'}"


# --- BS-684


@given('the Model "{model:Name}" declares "timeoutSeconds" {n:d}')
def model_timeout(context, model, n):
    w = context.world
    if cc.state(w).get("model") != model:
        raise AssertionError(f"the scenario registered no Model {model} before this step")
    cc.timeout(w, model, n)


@given('"{n1:Name}" on "{model:Name}" makes one request that the test model holds for {s:d} seconds')
def first_holds(context, n1, model, s):
    w = context.world
    cc.route(w, n1, model, [], delay=s)
    cc.state(w).update(n1=n1, hold=s)


@given('"{n2:Name}" on "{model:Name}", ready at the same time as "{n1:Name}" and started after it, makes one '
       'request that the test model holds for {s:d} seconds')
def second_waits(context, n2, model, n1, s):
    w = context.world
    if cc.state(w).get("n1") != n1:
        raise AssertionError(f"the scenario set up no request of {n1} before this step")
    cc.route(w, n2, model, [], delay=s)
    cc.start_after(w, n1, n2)
    cc.state(w)["n2"] = n2


@given('"{job:Name}" declares no deadline')
def no_deadline(context, job):
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario's job is {w.job_name}, not {job}")
    w.budget.pop("deadlineSeconds", None)


@then('"{n2:Name}" succeeded, and the record of its request says it waited about {s:d} seconds')
def waited_about(context, n2, s):
    w = context.world
    cc.succeeded(w, [n2])
    log = w.log()
    attempts = {a.get("attempt") for a in log.attempts_of(n2)}
    mine = [r for r in cc.intents(w, cc.state(w)["model"], log) if r["body"].get("attempt") in attempts]
    if not mine:
        raise AssertionError(f"the job log holds no intent of a request of {n2}")
    queued = mine[0]["body"].get("queuedMs")
    assert isinstance(queued, (int, float)) and abs(queued / 1000.0 - s) <= 1.5, (
        f"the request of {n2} records queuedMs {queued!r}, not about {s} s")


@then('"{job:Name}" is recorded "abandoned" at its deadline')
def abandoned_at_deadline(context, job):
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario's job is {w.job_name}, not {job}")
    got = w.wait_for(f"{job} abandoned", lambda: w.log().kind("abandoned"), 60.0)
    body = got[0]["body"]
    assert body.get("reason") == "deadline", f"{job} was abandoned for {body.get('reason')!r}: {body}"
