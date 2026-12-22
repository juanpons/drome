# SPDX-License-Identifier: Apache-2.0
"""Moving an object to the project `default` (BEHAVIOUR-SPECS.md, 5.29, BS-984 to BS-987;
ARCHITECTURE.md, "Deleting a Project and moving an object, for batch project-delete"): the owner
moves a Dataset with its items and an outside Model with its approval, a move is refused where
a delete is, and where `default` has the name, a moved Model keeps the record of the job that made
it, and a move out of `shared` ends the approvals other projects held.

How each surface is asked, what the Dataset, the Model and the jobs are, and what is read are in
test/support/moves.py.

- **Who is who**, as in areas 5.28 to 5.30 (support/listings.py): `owner` is the tests' own user, a
  member of `default`, `pa` and `pb`; `member-1` is person-1, a member of `pa` alone.
- **"The job"** is the one held running on the Model `tm`, named in a refusal by its id.
- **"Every object named"** is each object the scenario's Givens put in a project, the Project `pa`
  and the built-in Check `nonempty`.
"""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import exports as ex  # noqa: E402
from support import listings as ls  # noqa: E402
from support import moves as mv  # noqa: E402
from support import object_deletes as od  # noqa: E402
from support import projects as pj  # noqa: E402
from support import registrations as rg  # noqa: E402
from support import types  # noqa: E402,F401

OWNER = ls.OWNER
BUILT_IN_CHECK = ("Check", "nonempty", ls.BUILT_IN)


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def note(w, **kw):
    mv.state(w)["noted"].update(kw)


def noted(w, key):
    got = mv.state(w)["noted"]
    if key not in got:
        raise AssertionError(f"the scenario made no {key} before this step")
    return got[key]


def start(w):
    od.require(w)
    ls.members(w)


# --- BS-984: the owner moves an object to the project default


@given('"{project:Name}" holds the Dataset "{ds:Name}" at versions {a:d} and {b:d} with two items and the outside '
       'Model "{om:Name}" approved for "{project2:Name}", and the finished job "{job:Name}" of "{project3:Name}" '
       'read "{ds2:Name}"')
def dataset_and_outside_model(context, project, ds, a, b, om, project2, job, project3, ds2):
    w = context.world
    the("project", (project2, project3), (project, project))
    the("versions", (a, b), (1, 2))
    the("Dataset read", ds2, ds)
    start(w)
    mv.dataset_with_items(w, project, ds)
    mv.outside_model(w, project, om)
    mv.reader(w, job, project, ds)
    note(w, pair=(ds, om), project=project)


def moves_pair(context, who, ds, om, project, surface):
    w = context.world
    the("objects", (ds, om), noted(w, "pair"))
    od.require(w)
    for kind, name in (("Dataset", ds), ("Model", om)):
        mv.move(w, who, surface, kind, name, project)


for _surface in ls.SURFACES:
    when(f'"{{who:Name}}" moves the Dataset "{{ds:Name}}" and the Model "{{om:Name}}" of "{{project:Name}}" '
         f'through {_surface}')(
        lambda context, who, ds, om, project, surface=_surface: moves_pair(context, who, ds, om, project, surface))


def pair(w):
    ds, om = noted(w, "pair")
    project = noted(w, "project")
    return mv.obj(w, "Dataset", ds, project), mv.obj(w, "Model", om, project)


@then('each answer names the object, its latest version, "{was:Name}" as where it was and "{now:Name}" as where it '
      'is')
def answers_name(context, was, now):
    w = context.world
    the("project it was in", was, noted(w, "project"))
    problems = []
    for rec in pair(w):
        got = mv.move_of(w, rec["kind"], rec["name"])
        problems += [f"the move of the {rec['kind']} {rec['name']} through {got['surface']}: {p}"
                     for p in mv.answer_problems(got, rec, now)]
    ls.no_problems("the moves' answers", problems)


@then('"{ds:Name}" reads in "{to:Name}" at versions {a:d} and {b:d} with both items, and "{om:Name}" is approved '
      'for "{to2:Name}"')
def reads_there(context, ds, to, a, b, om, to2):
    w = context.world
    the("project", to2, to)
    the("objects", (ds, om), noted(w, "pair"))
    dataset, model = pair(w)
    the("versions", [a, b], dataset["versions"])
    problems = mv.there_problems(w, dataset, to) + mv.items_problems(w, dataset, to)
    problems += mv.there_problems(w, model, to)
    standing = mv.approvals_of(w, om)
    if [(r.get("project"), r.get("version")) for r in standing] != [(to, model["versions"][-1])]:
        problems.append(f"the approvals of {om} are {standing}, not one for {to} at version "
                        f"{model['versions'][-1]}")
    ls.no_problems(f"{ds} and {om}, moved", problems)


@then('a job of "{project:Name}" that reads "{ds:Name}" and runs a node on "{om:Name}" is admitted and reads both '
      'items')
def job_there(context, project, ds, om):
    w = context.world
    the("objects", (ds, om), noted(w, "pair"))
    dataset, _ = pair(w)
    answer = mv.default_job(w, ds, om, project)
    assert answer.get("outcome") == "admitted" and answer.get("job"), (
        f"drome answered a job of {project} reading {ds} on {om} {answer.get('outcome')!r}, with the reasons "
        f"{answer.get('reasons')!r}; the scenario expects it admitted")
    got = mv.given_from(w, answer["job"], ds)
    want = [i["digest"] for i in dataset["items"]]
    assert sorted(got) == sorted(want), (
        f"the node of the job of {project} was given, from {ds}, {got}; the scenario expects both items, {want}")


@then('"{ds:Name}" and "{om:Name}" read in "{project:Name}" at each version marked moved, naming "{to:Name}"')
def read_moved(context, ds, om, project, to):
    w = context.world
    the("objects", (ds, om), noted(w, "pair"))
    the("project they left", project, noted(w, "project"))
    problems = []
    for rec in pair(w):
        problems += mv.moved_problems(w, rec, to)
    ls.no_problems(f"{ds} and {om}, read where they were", problems)


@then('the lineage of the result of "{job:Name}" names "{ds:Name}" of "{project:Name}"')
def lineage_names(context, job, ds, project):
    w = context.world
    rec = mv.the_reader(w, job)
    the("Dataset and project", (ds, project), (rec["dataset"], rec["project"]))
    ls.no_problems(f"the lineage of the result of {job}", mv.lineage_problems(w, rec))


# --- BS-985: a move is refused where a delete is, and where default has the name


@given('"{project:Name}" holds the Model "{held:Name}" with a job held running on it, the Model "{model:Name}", '
       'the Secret "{secret:Name}" and the cancelled Schedule "{s:Name}"')
def project_holds_four(context, project, held, model, secret, s):
    w = context.world
    start(w)
    od.hold_schedule(w, project, s)
    mv.keep(w, "Schedule", s, project, od.obj(w, s)["versions"])
    od.hold_secret(w, project, secret)
    mv.keep(w, "Secret", secret, project, od.obj(w, secret)["versions"])
    mv.plain_model(w, project, model)
    note(w, held=mv.held_model(w, project, held), project=project)


@given('"{project:Name}" holds the Model "{model:Name}", and held a Model "{gone:Name}" that "{who:Name}" deleted')
def default_holds(context, project, model, gone, who):
    w = context.world
    the("user", who, OWNER)
    the("project", project, ls.DEFAULT)
    start(w)
    mv.plain_model(w, project, model)
    mv.plain_model(w, project, gone)
    ls.delete_as_owner(w, "Model", gone, project)
    keys = mv.named(w, [("Project", noted(w, "project"), None), BUILT_IN_CHECK])
    note(w, keys=keys, before=mv.where(w, keys))


def moves_one(context, who, kind, name, project):
    w = context.world
    od.require(w)
    mv.move(w, who, ls.CLI, kind, name, project)


@when('"{who:Name}" moves the {kind:Word} "{name:Name}" of "{project:Name}" through the CLI')
def moves_of_project(context, who, kind, name, project):
    moves_one(context, who, kind, name, project)


@when('"{who:Name}" moves the {kind:Word} "{name:Name}" through the CLI')
def moves_naming_none(context, who, kind, name):
    moves_one(context, who, kind, name, None)


@then('the move is refused "{code:Name}", naming the job')
def move_refused_naming_job(context, code):
    w = context.world
    got = mv.last_move(w)
    ls.no_problems(f"the move of the {got['kind']} {got['name']}, {ls.text_of(got)[:400]}",
                   ls.refusal_problems(got, code, noted(w, "held")))


@then('the move is refused "{code:Name}"')
def move_refused(context, code):
    got = mv.last_move(context.world)
    ls.no_problems(f"the move of the {got['kind']} {got['name']}, {ls.text_of(got)[:400]}",
                   ls.refusal_problems(got, code))


@then('every object named reads where it was, as before')
def reads_where_it_was(context):
    w = context.world
    before, now = noted(w, "before"), mv.where(w, noted(w, "keys"))
    problems = [f"the {k} read {json.dumps(before[k])[:300]} before, and reads {json.dumps(now[k])[:300]}"
                for k in before if now[k] != before[k]]
    ls.no_problems("what the refused move left", problems)


# --- BS-986: a moved Model keeps the record of the job that made it


@given('"{project:Name}" holds the Model "{model:Name}" at version {a:d}, applied by "{who:Name}", and at version '
       '{b:d}, registered by the finished job "{job:Name}" of "{project2:Name}" and allowed by "{who2:Name}"')
def holds_registered_model(context, project, model, a, who, b, job, project2, who2):
    w = context.world
    the("project", project2, project)
    the("users", (who, who2), (OWNER, OWNER))
    the("versions", (a, b), (1, 2))
    start(w)
    rg.require(w)
    mv.registered_model(w, project, model, job)
    note(w, registered=(model, project))


def the_registered(w, name, version, want):
    model, project = noted(w, "registered")
    the("Model", name, model)
    the("version", version, want)
    return mv.obj(w, "Model", model, project)


@then('version {v:d} of "{name:Name}" reads in "{to:Name}" with the registration it read with in "{project:Name}", '
      'naming "{job:Name}", its artifact\'s digest and that artifact\'s receipt')
def reads_with_registration(context, v, name, to, project, job):
    w = context.world
    rec = the_registered(w, name, v, 2)
    the("project and job", (project, job), (rec["project"], rec["job"]))
    ls.no_problems(f"version {v} of {name}, moved to {to}", mv.registration_problems(w, rec, v, to))


@then('version {v:d} of "{name:Name}" reads in "{to:Name}" with no registration')
def reads_with_no_registration(context, v, name, to):
    w = context.world
    rec = the_registered(w, name, v, 1)
    ls.no_problems(f"version {v} of {name}, moved to {to}", mv.no_registration_problems(w, rec, v, to))


@then('the receipt version {v:d} names is served')
def receipt_served(context, v):
    w = context.world
    model, _ = noted(w, "registered")
    rec = the_registered(w, model, v, 2)
    ls.no_problems(f"the receipt of version {v} of {model}", mv.receipt_problems(w, rec, v))


# --- BS-987: a move out of shared ends the approvals other projects held


@given('"{project:Name}" holds the outside Model "{om:Name}", approved for "{a:Name}" and for "{b:Name}", and no '
       'job or Schedule names it')
def shared_holds_outside_model(context, project, om, a, b):
    w = context.world
    the("project", project, pj.SHARED)
    start(w)
    mv.shared_outside_model(w, om, [a, b])
    note(w, outside=om)


def the_outside(w, name):
    the("Model", name, noted(w, "outside"))
    return mv.obj(w, "Model", name, pj.SHARED)


@then('the approvals hold none of "{name:Name}", and with all hold both as ended, "{why:Name}", by "{who:Name}" at '
      'the time of the move')
def approvals_ended_by_move(context, name, why, who):
    w = context.world
    the("user", who, OWNER)
    rec = the_outside(w, name)
    the("number of approvals", len(rec["approved_for"]), 2)
    ls.no_problems(f"the approvals of {name}", mv.ended_problems(w, rec, why, w.me()))


@then('a job of "{project:Name}" that runs a node on "{name:Name}" is refused at admission as one never approved '
      'is')
def job_refused_never_approved(context, project, name):
    w = context.world
    the_outside(w, name)
    doc = mv.model_job_doc(w, name, project)
    note(w, job_doc=doc)
    answer = ex.submit(w, copy.deepcopy(doc))
    pj.refused_with(answer, f"a job of {project} that runs a node on {name}, moved there with no approval for "
                            f"{project}", "outside-not-approved", name, project)


@when('"{who:Name}" approves "{name:Name}" for "{project:Name}"')
def approves_for(context, who, name, project):
    w = context.world
    the("user", who, OWNER)
    od.require(w)
    rec = the_outside(w, name)
    got = mv.approve_there(w, rec, project)
    assert not got["refused"], (f"drome refused the owner's approval of {name} at version {rec['versions'][-1]} "
                                f"for {project}: {json.dumps(got['answer'])[:400]}")


@then('the same job is admitted')
def same_job_admitted(context):
    w = context.world
    doc = noted(w, "job_doc")
    answer = ex.submit(w, copy.deepcopy(doc))
    assert answer.get("outcome") == "admitted" and answer.get("job"), (
        f"drome answered the same job, {doc['metadata']['name']} of {doc['metadata']['project']}, "
        f"{answer.get('outcome')!r}, with the reasons {answer.get('reasons')!r}; the scenario expects it "
        "admitted")
