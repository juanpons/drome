# SPDX-License-Identifier: Apache-2.0
"""Templates: a job names a Template and supplies its parameters; drome checks them, pins the
Template at admission, and records the job it made; a schedule's firing resolves its Template
again; only the owner and those permitted write a Template (BS-328 to BS-332; ARCHITECTURE.md,
"drome's API, from area 8.2"). How the steps build and read each is in test/support/templates.py.

- **The Background** registers `price-survey`, its job's test model and contract check first, as
  the closed areas' Backgrounds register theirs.
- **BS-328's job** is j1, naming `price-survey` and declaring its own policy, `policy-j1`.
- **BS-329's jobs** must be refused naming the parameter and its reason's code: `missing-parameter`
  for `spec`, `unknown-parameter` for `cores`, `parameter-type` for `cap` "two", and `not-a-string`
  for `cap` placed inside the task of `cap-in-task`; and nothing of them is admitted.
- **BS-330's job** is admitted with tm holding its node's first request, so that version 2 is
  registered after the admission and before the first attempt ends; it is then let go and run.
- **BS-331's schedule** is `ps1`, manual, declared and approved by the owner and fired through the
  API; its first job is let end before version 2 is registered and it fires again, since a firing
  while the previous job runs is skipped for `overlap` (area 5.8).
- **BS-332's declarers** are the tests' own user, the owner; "person-1", a member of `default` whose
  kinds list `Template`; and "sa", the scheduling agent, a member whose kinds list `Job` alone.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import projects as pj  # noqa: E402
from support import schedules as sch  # noqa: E402
from support import templates as tp  # noqa: E402
from support import types  # noqa: E402,F401


def of_template(w, name):
    if name not in tp.state(w)["versions"]:
        raise AssertionError(f"the scenario registered no Template {name}")


def no_problems(problems, what):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- the Templates


@given('the Template "{name:Name}" is registered at version {n:d}, with a string parameter '
       '"{s:Name}" and a number parameter "{c:Name}", a task reading "{task:Name}" and a cost cap '
       'of "{cap:Name}"')
def template_registered(context, name, n, s, c, task, cap):
    w = context.world
    if tp.next_version(w, name) != n:
        raise AssertionError(f"{name} is at version {tp.next_version(w, name) - 1}, so it cannot be "
                             f"registered at version {n}")
    tp.register(w, name, tp.template_spec(w, task, {s: "string", c: "number"}, cap=cap))


# --- BS-328: a job made from a Template


@when('a job naming "{name:Name}" with "{p:Name}" "{v:Name}" and "{q:Name}" {n:d}, and declaring '
      'its own policy, is submitted')
def job_with_policy(context, name, p, v, q, n):
    w = context.world
    of_template(w, name)
    tp.submit_job(w, name, {p: v, q: n}, policy=True)


@then('the job is admitted, its task reading "{task:Name}"')
def admitted_with_task(context, task):
    w = context.world
    tp.admitted_or_fail(w)
    s = tp.state(w)
    name = s["template"]
    body = tp.admitted_body(w.log(), w.job_name)
    ref = f"{name}@{s['versions'][name][-1]}"
    doc = tp.made_spec(w, body.get("made"), f"the admitted record of {w.job_name}")
    no_problems(tp.made_problems(body, doc, ref, task), f"the job {w.job_name} as made")


@then("its cost cap is {n:d}, and its policy is the job's own")
def cap_and_policy(context, n):
    w = context.world
    tp.admitted_or_fail(w)
    body = tp.admitted_body(w.log(), w.job_name)
    doc = tp.made_spec(w, body.get("made"), f"the admitted record of {w.job_name}")
    no_problems(tp.cap_problems(body, doc, n) + tp.policy_problems(body, doc, w.policy_name()),
                f"the job {w.job_name} as made")


# --- BS-329: parameters checked at admission


@when('a job naming "{name:Name}" with only "{q:Name}" {n:d} is submitted')
def job_missing_parameter(context, name, q, n):
    w = context.world
    of_template(w, name)
    tp.submit_job(w, name, {q: n}, expect=tp.MISSING)


@when('a job naming "{name:Name}" with "{p:Name}" "{v:Name}", "{q:Name}" {n:d} and "{r:Name}" {m:d} '
      'is submitted')
def job_unknown_parameter(context, name, p, v, q, n, r, m):
    w = context.world
    of_template(w, name)
    tp.submit_job(w, name, {p: v, q: n, r: m}, expect=tp.UNKNOWN)


@when('a job naming "{name:Name}" with "{p:Name}" "{v:Name}" and "{q:Name}" "{u:Name}" is submitted')
def job_wrong_type(context, name, p, v, q, u):
    w = context.world
    of_template(w, name)
    tp.submit_job(w, name, {p: v, q: u}, expect=tp.TYPE)


@when('a job naming a Template placing the number "{c:Name}" in its task with "{p:Name}" "{v:Name}" '
      'and "{q:Name}" {n:d} is submitted')
def job_number_in_text(context, c, p, v, q, n):
    """`cap-in-task`: `price-survey` but for its task, "survey for ${cap}"."""
    w = context.world
    base = tp.spec_of(w, tp.SURVEY)
    if base["params"].get(c, {}).get("type") != "number":
        raise AssertionError(f"{tp.SURVEY} declares no number parameter {c}")
    tp.register(w, tp.CAP_IN_TASK, tp.with_task(base, f"survey for ${{{c}}}"))
    tp.submit_job(w, tp.CAP_IN_TASK, {p: v, q: n}, expect=tp.NOT_STRING)


@then('the job is rejected, the reason naming the parameter "{p:Name}"')
def rejected_naming_parameter(context, p):
    w = context.world
    s = tp.state(w)
    answer = s.get("answer") or {}
    if "object" not in answer:
        raise AssertionError("no job naming a Template was submitted before this step")
    problem = tp.rejection_problems(answer["object"], p, s.get("expect"))
    assert not problem, problem


# --- BS-330: pinned at admission


@given('a job naming "{name:Name}" without a version, with "{p:Name}" "{v:Name}" and "{q:Name}" '
       '{n:d}, has been admitted')
def job_admitted_held(context, name, p, v, q, n):
    """tm holds the node's first request, so that the first attempt goes on until it is let go."""
    w = context.world
    of_template(w, name)
    tp.submit_job(w, name, {p: v, q: n}, hold=True)
    tp.admitted_or_fail(w)
    tp.state(w)["held"] = True
    w.wait_for(f"{tp.MODEL} received the first request of {tp.NODE}",
               lambda: w.doubles[tp.MODEL].count() >= 1)


@when('"{name:Name}" is registered at version {n:d}, with a task reading "{task:Name}"')
def registered_again(context, name, n, task):
    """The new version differs from the last in its task alone. A job held at tm is then let go,
    and runs until its node ends."""
    w = context.world
    of_template(w, name)
    if tp.next_version(w, name) != n:
        raise AssertionError(f"{name} is at version {tp.next_version(w, name) - 1}, so its next is "
                             f"not {n}")
    try:
        tp.register(w, name, tp.with_task(tp.spec_of(w, name), task))
    finally:
        if tp.state(w).pop("held", False):
            w.release_model()
    w.settle()


@then('the job\'s admission names "{ref:Name}", its parameters and the job as resolved')
def admission_names_template(context, ref):
    w = context.world
    tp.admitted_or_fail(w)
    s = tp.state(w)
    name, _, version = ref.partition("@")
    if not version.isdigit() or (name, int(version)) not in s["tasks"]:
        raise AssertionError(f"the scenario registered no {ref}")
    params = s["params"]
    body = tp.admitted_body(w.log(), w.job_name)
    problems = []
    if body.get("params") != params:
        problems.append(f"its admitted record names the parameters {body.get('params')!r}, not "
                        f"{params!r}")
    doc = tp.made_spec(w, body.get("made"), f"the admitted record of {w.job_name}")
    problems += tp.made_problems(body, doc, ref, tp.filled(s["tasks"][(name, int(version))], params))
    info = w.job() or {}
    if tp.bare(info.get("template")) != ref:
        problems.append(f"view(show='state') names the Template {info.get('template')!r}, not {ref}")
    if info.get("params") != params:
        problems.append(f"view(show='state') names the parameters {info.get('params')!r}, not {params!r}")
    no_problems(problems, f"the admission of {w.job_name}")


@then('the job\'s task reads "{task:Name}"')
def task_reads(context, task):
    w = context.world
    tp.admitted_or_fail(w)
    s = tp.state(w)
    body = tp.admitted_body(w.log(), w.job_name)
    doc = tp.made_spec(w, body.get("made"), f"the admitted record of {w.job_name}")
    got = tp.made_task(doc)
    assert got == task, f"the task of {tp.NODE} as made reads {got!r}, not {task!r}"
    later = [tp.filled(t, s["params"]) for (n, v), t in s["tasks"].items()
             if n == s["template"] and tp.filled(t, s["params"]) != task]
    asked = tp.requests_of(w)
    assert asked, (f"{tp.MODEL} received no request of {tp.NODE}, whose attempts are "
                   f"{[a.get('attempt') for a in w.log().attempts_of(tp.NODE)]}")
    bare = [e["n"] for e in asked if not tp.carries(e, task)]
    other = [e["n"] for e in asked if any(tp.carries(e, t) for t in later)]
    assert not bare and not other, (
        f"of the requests of {tp.NODE}, {bare} do not carry the task {task!r} and {other} carry "
        f"the task of another version, {later}: the last reads {tp.texts_of(asked[-1])!r}")


# --- BS-331: a schedule's firing resolves its Template again


@given('the schedule "{sched:Name}" fires a job naming "{name:Name}" without a version, with '
       '"{p:Name}" "{v:Name}" and "{q:Name}" {n:d}')
def schedule_naming_template(context, sched, name, p, v, q, n):
    w = context.world
    if sched != tp.SCHEDULE:
        raise AssertionError(f"the scenario has no schedule {sched}")
    of_template(w, name)
    tp.prepare(w)
    w.script_model()
    params = {p: v, q: n}
    pj.registered(w, tp.OWNER, tp.schedule_manifest(w, 1, params))
    w.api.approve("Schedule", sched, version=1)
    s = tp.state(w)
    s["params"], s["template"] = params, name


@when('"{sched:Name}" fires, "{name:Name}" is registered at version {n:d} with a task reading '
      '"{task:Name}", and "{again:Name}" fires again')
def fires_twice_across_versions(context, sched, name, n, task, again):
    w = context.world
    if sched != tp.SCHEDULE or again != sched:
        raise AssertionError(f"the scenario has no schedule {sched} that fires again")
    of_template(w, name)
    s = tp.state(w)
    first = sch.job_of(tp.fire(w))
    s["jobs"].append(first)
    sch.wait_finished(w, first)
    if tp.next_version(w, name) != n:
        raise AssertionError(f"{name} is at version {tp.next_version(w, name) - 1}, so its next is "
                             f"not {n}")
    tp.register(w, name, tp.with_task(tp.spec_of(w, name), task))
    s["jobs"].append(sch.job_of(tp.fire(w)))


@then('the first job is made from "{r1:Name}" and the second from "{r2:Name}"')
def jobs_made_from(context, r1, r2):
    w = context.world
    s = tp.state(w)
    if len(s["jobs"]) != 2:
        raise AssertionError(f"{tp.SCHEDULE} admitted {len(s['jobs'])} jobs, not two")
    problems = []
    for which, job, ref in (("the first", s["jobs"][0], r1), ("the second", s["jobs"][1], r2)):
        name, _, version = ref.partition("@")
        if not version.isdigit() or (name, int(version)) not in s["tasks"]:
            raise AssertionError(f"the scenario registered no {ref}")
        body = sch.admitted(w, job)["body"]
        doc = tp.made_spec(w, body.get("made"), f"the admitted record of {job}")
        task = tp.filled(s["tasks"][(name, int(version))], s["params"])
        problems += [f"{which} job, {job}: {p}" for p in tp.made_problems(body, doc, ref, task)]
        if (body.get("schedule") or {}).get("name") != tp.SCHEDULE:
            problems.append(f"{which} job, {job}, names the schedule {body.get('schedule')!r}, not "
                            f"{tp.SCHEDULE}")
    no_problems(problems, f"the jobs of {tp.SCHEDULE}")


# --- BS-332: who writes a Template


def new_version(w, name, by):
    return tp.template_spec(w, tp.spec_of(w, name)["job"]["nodes"][0]["task"],
                            {k: v["type"] for k, v in tp.spec_of(w, name)["params"].items()}, by=by)


@when('the owner submits a new version of the Template "{name:Name}"')
def owner_submits_template(context, name):
    w = context.world
    of_template(w, name)
    tp.submit(w, name, new_version(w, name, "the owner"))


@when('a member permitted to declare Templates submits a new version of the Template "{name:Name}"')
def member_submits_template(context, name):
    w = context.world
    of_template(w, name)
    w.members_with({tp.MEMBER: (["Template"], ["*"], None)})
    tp.submit(w, name, new_version(w, name, tp.MEMBER), user=tp.MEMBER)


@when('the scheduling agent submits a new version of the Template "{name:Name}"')
def agent_submits_template(context, name):
    """`sa`, a member whose kinds list `Job` alone, as the scheduling agent is (area 5.1)."""
    w = context.world
    of_template(w, name)
    w.members_with({tp.AGENT: (["Job"], ["*"], None)})
    tp.submit(w, name, new_version(w, name, tp.AGENT), user=tp.AGENT)


def submitted(w):
    answer = tp.state(w).get("registration")
    if not answer:
        raise AssertionError("no Template was submitted before this step")
    return answer


def listed_versions(w, name):
    return [str(v.get("version")) for v in tp.template_record(w, name)["versions"]]


@then("the Template is registered")
def template_is_registered(context):
    w = context.world
    s = submitted(w)
    o, name, user = s["object"], s["name"], s["user"]
    assert o.get("outcome") == "registered", (
        f"drome answered the Template {name} of {tp.user_of(w, user)} {o.get('outcome')!r}, with "
        f"the reasons {o.get('reasons')!r}; the scenario expects it registered")
    record = tp.template_record(w, name)
    want = [str(v) for v in tp.state(w)["versions"][name]]
    got = [str(v.get("version")) for v in record["versions"]]
    assert got == want, f"client.template({name}) lists the versions {got}, not {want}, oldest first"
    by = record["versions"][-1].get("by")
    assert by == tp.user_of(w, user), (f"client.template({name}) names {by!r} as the author of its "
                                       f"newest version, not {tp.user_of(w, user)}")


@then("the Template is refused")
def template_is_refused(context):
    w = context.world
    s = submitted(w)
    o, name, user = s["object"], s["name"], s["user"]
    assert o.get("outcome") == "refused" and o.get("reasons"), (
        f"drome answered the Template {name} of {user} {o.get('outcome')!r}, with the reasons "
        f"{o.get('reasons')!r}; the scenario expects it refused, with a reason")
    text = tp.reasons_text(o)
    assert "kind-not-permitted" in text, (
        f"drome refused the Template {name} of {user} with the reasons {o.get('reasons')!r}, which "
        "do not name kind-not-permitted")
    want = [str(v) for v in tp.state(w)["versions"][name]]
    got = listed_versions(w, name)
    assert got == want, (f"client.template({name}) lists the versions {got}, not {want}, after the "
                         "refusal")
