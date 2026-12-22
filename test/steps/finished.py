# SPDX-License-Identifier: Apache-2.0
"""A Schedule's job and its defaults, and a finished job's view (BS-438 to BS-441;
BEHAVIOUR-SPECS.md, 5.13; ARCHITECTURE.md, "drome's API, from area 5.13"): a Schedule's job is
checked as drome's defaults complete it, each firing completes it with the defaults current then,
a cancelled job's result is answered, and a follow of a finished job's status says how it ended.

How s5, j2 and j4 are made, and what following through drome's API is, is in
test/support/finished.py; the surfaces are area 5.11's (test/support/views.py), and the view of
BS-440 is area 5.11's step (test/steps/views.py).

- **"Applies a schedule"** is the owner's `apply` of s5, its answer kept whatever it is.
- **"Its output checked by"** is the `check` record of each attempt of `n1`'s output, by the
  Check's name, its project kept for drome's own: `drome/nonempty`, or `c1`.
- **"Records the Role default of shared and its version"** is the `admitted` record's
  `defaults.role`, `shared/default@<the version registered>`, as area 8.3 reads it.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import defaults as df  # noqa: E402
from support import finished as fn  # noqa: E402
from support import types  # noqa: E402,F401
from support import views as vw  # noqa: E402

API = "drome's API"


def no_problems(problems):
    assert not problems, "\n".join(problems)


def owner_only(who):
    if who != "owner":
        raise AssertionError(f"the step is about owner, not {who}")


def of_s5(name):
    if name != fn.SCHEDULE:
        raise AssertionError(f"the scenario's schedule is {fn.SCHEDULE}, not {name}")


# --- BS-438: a schedule's job is checked as its defaults complete it


def applies(context, who, model, budget):
    owner_only(who)
    if model != fn.MODEL:
        raise AssertionError(f"the schedule's job runs on {fn.MODEL}, not {model}")
    fn.apply(context.world, budget=budget)


@when('"{who:Name}" applies a schedule with a manual trigger whose job is one agent node declaring '
      'the model "{model:Name}" and its task, with a budget, and nothing else')
def applies_with_budget(context, who, model):
    applies(context, who, model, True)


@when('"{who:Name}" applies a schedule with a manual trigger whose job is one agent node declaring '
      'the model "{model:Name}" and its task, with no budget, and nothing else')
def applies_without_budget(context, who, model):
    applies(context, who, model, False)


@then("it is registered, its version's digest that of the declaration as applied")
def registered_as_applied(context):
    w = context.world
    a = fn.applied(w)
    o = a["answer"]
    if o.get("outcome") != "registered":
        raise AssertionError(f"{fn.not_built(w)}drome answered the Schedule {fn.SCHEDULE} "
                             f"{o.get('outcome')!r}, not 'registered': {o.get('reasons')}")
    versions = vw.drome_schedule(w, fn.SCHEDULE).get("versions") or []
    want = fn.spec_digest(a["manifest"])
    if len(versions) != 1:
        raise AssertionError(f"the read of {fn.SCHEDULE} lists the versions {versions}, not one")
    got = versions[0].get("digest")
    assert fn.bare(got) == fn.bare(want), (
        f"version {versions[0].get('version')} of {fn.SCHEDULE} has the digest {got!r}, not that of "
        f"the declaration as applied, {want}: drome registered something other than what was applied")


@then('it is refused, the reason naming "{field:Name}"')
def refused_naming(context, field):
    """Of the Schedule s5 (area 5.13), or of the Model BS-937 applied (test/steps/limits.py)."""
    w = context.world
    model = w.limits.get("applied")
    if model and not fn.state(w)["applied"]:
        o = model["answer"]
        name = model["manifest"]["metadata"]["name"]
        if o.get("outcome") == "registered":
            raise AssertionError(f"drome registered the Model {name}; the scenario expects it refused "
                                 f"naming {field}")
        text = json.dumps(o.get("reasons"), ensure_ascii=False)
        assert o.get("reasons") and field in text, (
            f"drome answered the Model {name} {o.get('outcome')!r} with the reasons "
            f"{o.get('reasons')!r}, which do not name {field}")
        # A drome that does not build the field refuses it anywhere, as not built: that is not
        # the refusal of the field on this wire the scenario asks for (FS-946).
        unbuilt = [r for r in o.get("reasons") or [] if field in str(r) and "not built" in str(r)]
        assert not unbuilt, (f"drome refused the Model {name} because it does not build {field} "
                             f"yet, not for declaring it on this wire: {unbuilt}")
        return
    o = fn.applied(w)["answer"]
    if o.get("outcome") == "registered":
        raise AssertionError(f"drome registered the Schedule {fn.SCHEDULE}, whose job no default gives "
                             f"a budget; the scenario expects it refused naming {field}")
    text = json.dumps(o.get("reasons"), ensure_ascii=False)
    assert o.get("reasons") and field in text, (
        f"{fn.not_built(w)}drome answered the Schedule {fn.SCHEDULE} {o.get('outcome')!r} with the "
        f"reasons {o.get('reasons')!r}, which do not name {field}")


# --- BS-439: each firing completes its job with the defaults current then


@given('the schedule "{name:Name}" is registered')
def schedule_registered(context, name):
    of_s5(name)
    fn.registered(context.world)


@when('"{name:Name}" fires, the Role "{role:Name}" in "{project:Name}" is registered declaring the '
      'output contract of "{check:Name}", and "{again:Name}" fires again')
def fires_role_fires(context, name, role, project, check, again):
    w = context.world
    of_s5(name)
    of_s5(again)
    if (role, project, check) != (df.DEFAULT, df.SHARED, fn.C1):
        raise AssertionError(f"the scenario registers the Role {df.DEFAULT} in {df.SHARED} with "
                             f"{fn.C1}, not {role} in {project} with {check}")
    fn.fire(w)
    df.declare(w, "Role", df.SHARED, fn.role_output_spec(fn.C1))
    fn.fire(w)


@then('the first job\'s "{node:Name}" had its output checked by "{a:Name}", and the second job\'s '
      'by "{b:Name}"')
def checked_by(context, node, a, b):
    w = context.world
    problems = []
    for n, check in ((1, a), (2, b)):
        job = fn.fired(w, n)
        log = fn.log_of(w, job)
        if not df.checks_of(log, node, check):
            got = sorted({df.check_names([r["body"].get("check")])[0] for r in log.kind("check")
                          if r["body"].get("attempt") in {x.get("attempt") for x in log.attempts_of(node)}})
            problems.append(f"{fn.not_built(w)}the output of {node} in the job of firing {n}, {job}, was "
                            f"checked by {got or 'nothing'}, not {check}")
    no_problems(problems)


@then('the second job\'s admission records the Role "{name:Name}" of "{project:Name}" and its version')
def second_records_role(context, name, project):
    w = context.world
    if name != df.DEFAULT:
        raise AssertionError(f"the step is about the Role {df.DEFAULT}, not {name}")
    job = fn.fired(w, 2)
    admitted = fn.log_of(w, job).kind("admitted")
    if not admitted:
        raise AssertionError(f"the log of {job} holds no admitted record")
    want = df.reference(w, "Role", project)
    defaults = admitted[0]["body"].get("defaults")
    got = defaults.get("role") if isinstance(defaults, dict) else None
    assert got == want, (f"{fn.not_built(w)}the admission of {job}, the second firing's job, records the "
                         f"Role default {got!r}, not {want}: its defaults are {defaults!r}")


@then('"{name:Name}" has {n:d} version')
@then('"{name:Name}" has {n:d} versions')
def has_versions(context, name, n):
    w = context.world
    of_s5(name)
    versions = vw.drome_schedule(w, name).get("versions") or []
    assert len(versions) == n, (f"{name} has {len(versions)} versions, not {n}: "
                                f"{[v.get('version') for v in versions]}")


# --- BS-440: a cancelled job's result is answered


@given('"{who:Name}" has cancelled "{job:Name}"')
def has_cancelled(context, who, job):
    w = context.world
    owner_only(who)
    fn.cancel(w, vw.job_alias(w, job))


def views_of(w):
    views = [a for a in vw.state(w)["asked"] if a["kind"] == "view"]
    if len(views) < 2:
        raise AssertionError("the scenario made fewer than two views")
    return views[-2], views[-1]


@then('the first answers the state "{st:Name}", no artifact, and "{field:Name}" naming "{who:Name}" '
      'and the time of the cancellation')
def first_answers_cancelled(context, st, field, who):
    w = context.world
    owner_only(who)
    if (st, field) != ("cancelled", "cancelled"):
        raise AssertionError(f"the step reads a cancellation, not {st} and {field}")
    first, _ = views_of(w)
    got = vw.answered(w, first, f"the {first['show']} of {first['job']}", fn.AREA)
    no_problems([f"{first['surface']} answered {json.dumps(got, default=str)[:500]}: {p}"
                 for p in fn.cancelled_answer_problems(w, got, first["job_id"])])


@then('the first equals drome\'s read of "{part:Name}" of "{job:Name}"')
def first_equals_read(context, part, job):
    w = context.world
    first, _ = views_of(w)
    if (first["job"], first["show"]) != (job, part):
        raise AssertionError(f"the first view was of {first['show']} of {first['job']}, not {part} of {job}")
    got = vw.answered(w, first, f"the {part} of {job}", fn.AREA)
    after = vw.drome_part(w, first["job_id"], part)
    no_problems(vw.part_problems(part, got, first["before"][part], after))


@then('in the second "{part:Name}" holds the first answer')
def second_holds_first(context, part):
    w = context.world
    first, second = views_of(w)
    want = vw.answered(w, first, f"the {part} of {first['job']}", fn.AREA)
    got = vw.answered(w, second, f"the view of {second['job']}", fn.AREA)
    if not isinstance(got, dict):
        raise AssertionError(f"{second['surface']} answered {got!r}, not one object holding the parts")
    assert got.get(part) == want, (
        f"{fn.not_built(w)}in the second view {part} holds "
        f"{json.dumps(got.get(part), default=str)[:500]}, not the first answer "
        f"{json.dumps(want, default=str)[:500]}")


# --- BS-441: following a finished job answers its outcome


def j4(job):
    if job != "j4":
        raise AssertionError(f"the scenario's finished job is j4, not {job}")


@given('"{job:Name}" is failed, "{node:Name}" failing with class "{cls:Name}"')
def is_failed(context, job, node, cls):
    j4(job)
    if (node, cls) != (fn.NODE, "policy"):
        raise AssertionError(f"j4's {fn.NODE} fails with class policy, not {node} with {cls}")
    fn.describe_j4(context.world, "failed")


@given('"{job:Name}" is abandoned at its deadline')
def is_abandoned_at_deadline(context, job):
    """j4 in area 5.13; j1, the same, in area 5.12's BS-506."""
    fn.describe_j4(context.world, "abandoned", job)


@given('"{job:Name}" is failed')
def is_failed_alone(context, job):
    """BS-506: as j4 is failed, its one node failing with class policy."""
    fn.describe_j4(context.world, "failed", job)


@given('"{job:Name}" is cancelled')
def is_cancelled(context, job):
    j4(job)
    fn.describe_j4(context.world, "cancelled")


def follows(context, who, job, surface):
    """j4 run to its end, then its status followed once it has its outcome."""
    w = context.world
    owner_only(who)
    j4(job)
    s = fn.state(w)
    if s["j4"] is None:
        # "j4 is discharged" is area 5.6's step, which describes the World's job (support/receipts.py).
        if w.job_name != job:
            raise AssertionError(f"the scenario said nothing of how {job} ends")
        s["j4"] = "discharged"
    job_id = fn.finish(w)
    fn.state(w)["followed"] = fn.follow(w, surface, job_id)


@when('"{who:Name}" follows the status of "{job:Name}" through drome\'s API')
def follows_api(context, who, job):
    follows(context, who, job, API)


@when('"{who:Name}" follows the status of "{job:Name}" through the CLI')
def follows_cli(context, who, job):
    follows(context, who, job, vw.CLI)


@when('"{who:Name}" follows the status of "{job:Name}" through the Python library')
def follows_lib(context, who, job):
    follows(context, who, job, vw.LIB)


@then('one message comes, naming the outcome "{ended:Name}" with {detail:Detail}, and {text:ClosingText}, '
      'and the follow ends')
def one_closing_message(context, ended, detail, text):
    """An error "followed by the reason its result's failure gives" is the value and then the
    `reason` the job's result gives in words for its failure, which must be no digest; a text
    "followed by that error" is the value and then that error (ARCHITECTURE.md, "Following a
    finished job", corrected for issue #176)."""
    w = context.world
    got = fn.state(w).get("followed")
    if got is None:
        raise AssertionError("no status was followed before this step")
    want = None
    if detail:
        field, value, follows = detail
        if follows is not None:
            value += fn.failure_reason(w, w.job_id)
        want = (field, value)
    words, then_error = text
    if then_error:
        if not want or want[0] != "error":
            raise AssertionError("the text is followed by an error the step does not name")
        words += want[1]
    no_problems([f"{fn.not_built(w)}{p}" for p in fn.closing_problems(got, ended, want, words)])
