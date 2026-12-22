# SPDX-License-Identifier: Apache-2.0
"""Deleting a Project (BEHAVIOUR-SPECS.md, 5.29, BS-979 to BS-983; ARCHITECTURE.md, "Deleting a
Project and moving an object, for batch project-delete"): a Project is deleted once it holds
nothing live, what it leaves is the owner's to read, its name stays taken, and it is no project
of its members.

The delete itself is area 5.29's step, `"owner" deletes the Project "pa" through <surface>`
(steps/object_deletes.py), and "the delete is refused" area 5.22's. How a project is emptied, how
a Project is read and what a job left are in test/support/project_deletes.py.

- **Who is who**, as in areas 5.28 to 5.30 (support/listings.py): `owner` is the tests' own user;
  `member-1` is person-1, a member of `pa` alone. In BS-982 and BS-983 `pa` has no member but the
  owner, and in BS-983 `default` is not declared, so that the owner is a member of it as every
  caller is (area 6.1) and of `pa` alone beside it.
- **"The job"** of BS-979 is held running on a Model of the harness's own in `pa`, so that `tm`
  can be deleted while it runs; it is named in a refusal by its id. It is admitted before `pa`
  names `pol` as its policy: a job admitted under that policy names it until it finishes (FS-846),
  and the scenario deletes `pol` while the job still runs.
- **"Reads as before"** compares drome's read of the Project, as the owner, with the one the Given
  kept; **"marked deleted"** is `deleted`, `{"at"}`, a time between the wall clock just before the
  delete drome made was asked and just after it answered.
- **"Each of the three"** is the job's status, its result and its result's artifact.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import listings as ls  # noqa: E402
from support import object_deletes as od  # noqa: E402
from support import objects as ob  # noqa: E402
from support import project_deletes as pd  # noqa: E402
from support import types  # noqa: E402,F401

OWNER, MEMBER = ls.OWNER, ls.MEMBER
HELD_JOB = "j-held"
MODEL = "tm-alone"   # the Model BS-983 applies naming no project


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def note(w, **kw):
    pd.state(w).setdefault("noted", {}).update(kw)


def noted(w, key):
    got = pd.state(w).get("noted", {})
    if key not in got:
        raise AssertionError(f"the scenario made no {key} before this step")
    return got[key]


def start(w):
    od.require(w)
    ls.members(w)


# --- BS-979: a Project is deleted once it holds nothing live


@given('"{project:Name}" holds the Model "{model:Name}", the cancelled Schedule "{s:Name}", the Policy '
       '"{policy:Name}" that "{project2:Name}" names as its policy and a job held running, and the Project '
       '"{other:Name}" accepts exports from "{project3:Name}"')
def project_holding(context, project, model, s, policy, project2, other, project3):
    w = context.world
    the("project", (project2, project3), (project, project))
    start(w)
    od.hold_model(w, project, model, count=1)
    od.hold_schedule(w, project, s)
    job = ls.held_job(w, HELD_JOB, project)
    od.hold_policy(w, project, policy, count=1)
    od.project_names_policy(w, project, policy)
    pd.accepts_exports_from(w, other, project)
    note(w, held=job["job"], named=(model, s, policy), other=other, project=project,
         before=pd.read(w, project))


@then('the delete is refused "{code:Name}", its reason naming "{a:Name}", "{b:Name}", "{c:Name}", the job and '
      '"{d:Name}"')
def refused_naming_all(context, code, a, b, c, d):
    w = context.world
    got = od.last_delete(w)
    ls.no_problems(f"the delete of the {got['kind']} {got['name']} through {got['surface']}, "
                   f"{ls.text_of(got)[:400]}", ls.refusal_problems(got, code, a, b, c, noted(w, "held"), d))


@then('the Project "{name:Name}" reads as before, not marked deleted')
def project_as_before(context, name):
    w = context.world
    the("Project", name, noted(w, "project"))
    before, now = noted(w, "before"), pd.read(w, name)
    problems = []
    if now != before:
        problems.append(f"it read {json.dumps(before)[:300]} before, and reads {json.dumps(now)[:300]}")
    if now["refused"] or "deleted" in (now["answer"] or {}):
        problems.append(f"it reads {json.dumps(now['answer'])[:300]}")
    ls.no_problems(f"the Project {name}", problems)


@when('"{who:Name}" deletes "{model:Name}" and "{s:Name}", applies "{project:Name}" naming no policy and deletes '
      '"{policy:Name}", the job finishes, and "{other:Name}" is applied accepting exports from no project')
def empties(context, who, model, s, project, policy, other):
    """Each in the order the scenario gives; then what the harness itself put in the project, the
    Check its jobs' contracts name and the Model the job ran on, is deleted too, so that the project
    holds nothing live (support/project_deletes.py)."""
    w = context.world
    the("user", who, OWNER)
    the("objects", (model, s, policy), noted(w, "named"))
    the("Projects", (project, other), (noted(w, "project"), noted(w, "other")))
    od.require(w)
    for name in (model, s):
        od.made(w, od.delete_held(w, who, ls.LIB, od.obj(w, name)))
    pd.without(w, project, "policy")
    od.made(w, od.delete_held(w, who, ls.LIB, od.obj(w, policy)))
    job = noted(w, "held")
    ls.release(w)
    ls.wait("the outcome of the job held running", lambda: ls.final(w, job))
    pd.without(w, other, "acceptsExportsFrom")
    pd.empty(w, project)


@then('the answer names "{name:Name}", its latest version and the time')
def answer_names_project(context, name):
    w = context.world
    got = od.last_delete(w)
    the("Project deleted last", (got["kind"], got["name"]), ("Project", name))
    doc = od.made_or_none(got)
    if doc is None:
        raise AssertionError(f"drome refused the delete of the Project {name} through {got['surface']}: "
                             f"{ls.text_of(got)[:400]}")
    latest = pd.latest(w, name)
    problems = [f"its {k} is {doc.get(k)!r}, not {v!r}" for k, v in (("name", name), ("version", latest))
                if doc.get(k) != v]
    near = [t for t, at in od.times_in(doc) if got["asked"] - ls.SLACK <= at <= got["answered"] + ls.SLACK]
    if not near:
        problems.append(f"it names no time between when it was asked and answered: {od.times_in(doc)}")
    ls.no_problems(f"the delete of the Project {name} through {got['surface']}, {ls.text_of(got)[:300]}", problems)


@then('the Project "{name:Name}" reads at each of its versions marked deleted')
def project_marked(context, name):
    w = context.world
    ls.no_problems(f"the reads of the Project {name}", pd.marked_problems(w, name))


# --- BS-981: what a deleted Project leaves


@given('"{who:Name}" is a member of "{project:Name}", whose job "{job:Name}" has finished with a result, and '
       '"{project2:Name}" holds nothing live')
def member_and_finished_job(context, who, project, job, project2):
    w = context.world
    the("member", who, MEMBER)
    the("project", (project, project2), (ls.PA, ls.PA))
    start(w)
    pd.finished_with_result(w, job, project)
    pd.empty(w, project)


@then('"{who:Name}" reads the status of "{job:Name}", its result and its result\'s artifact as before the '
      'deletion')
def owner_reads_as_before(context, who, job):
    w = context.world
    the("user", who, OWNER)
    rec = pd.the_job(w, job)
    od.made(w, od.last_delete(w))
    now = pd.job_reads(w, who, rec["job"], rec["digest"])
    problems = [f"its {k} read {json.dumps(rec['before'][k])[:300]} before the deletion, and reads "
                f"{json.dumps(now[k])[:300]}" for k in pd.READS if now[k] != rec["before"][k]]
    ls.no_problems(f"what {who} reads of {job}", problems)


@then('"{who:Name}" is refused "{code:Name}" for each of the three')
def member_refused_each(context, who, code):
    w = context.world
    the("user", who, MEMBER)
    rec = pd.last_job(w)
    got = pd.job_reads(w, who, rec["job"], rec["digest"])
    problems = []
    for k in pd.READS:
        answer = dict(got[k], surface=ls.LIB, who=who)
        problems += [f"reading its {k}, {p}" for p in ls.refusal_problems(answer, code)]
    ls.no_problems(f"what {who} reads of {rec['name']}", problems)


@then('the Projects listed hold no "{name:Name}", and with all hold "{name2:Name}" marked deleted')
def projects_listed(context, name, name2):
    w = context.world
    the("Project", name2, name)
    window = od.project_deleted(w, name)["window"]
    plain, with_all = pd.project_entries(w, False), pd.project_entries(w, True)
    problems = [] if name not in plain else [f"the listing holds {plain[name]}"]
    if name not in with_all:
        problems.append(f"the listing with all holds no {name}: {sorted(with_all)}")
    elif window is None:
        problems.append(f"drome made no delete of the Project {name}")
    else:
        problems += ls.deleted_problems("its entry with all", with_all[name].get("deleted"), window)
    ls.no_problems(f"the listings of the kind Project, for {name}", problems)


# --- BS-982: a deleted Project's name stays taken


@given('"{who:Name}" has deleted the Project "{name:Name}", which held nothing live')
def has_deleted_project(context, who, name):
    w = context.world
    the("user", who, OWNER)
    od.require(w)
    pd.declared_alone(w, name)
    pd.empty(w, name)
    pd.deleted_by_owner(w, name)


@when('"{who:Name}" applies a Project named "{name:Name}", and a Model whose project is "{name2:Name}"')
def applies_under_deleted(context, who, name, name2):
    w = context.world
    the("user", who, OWNER)
    the("project", name2, name)
    od.require(w)
    latest = pd.latest(w, name)
    model = pd.model_manifest(w, "tm-of-deleted", name)
    note(w, applied=[("the Project " + name, pd.applied(w, pd.project_manifest(w, name, latest + 1))),
                     ("the Model of " + name, pd.applied(w, model))],
         model=model["metadata"]["name"], project=name)


@then('each is refused with a reason naming "{name:Name}" and "{word:Name}"')
def each_refused_naming(context, name, word):
    w = context.world
    problems = []
    for what, answer in noted(w, "applied"):
        problems += [f"{what}: {p}" for p in pd.naming_problems(answer, name, word)]
    ls.no_problems("what was applied under the deleted Project's name", problems)


@then('every version of the Project "{name:Name}" reads marked deleted, and no such Model is registered')
def versions_marked_and_no_model(context, name):
    w = context.world
    the("Project", name, noted(w, "project"))
    problems = pd.marked_problems(w, name)
    latest = pd.latest(w, name)
    more = pd.read(w, name, latest + 1)
    if not more["refused"]:
        problems.append(f"the Project reads at version {latest + 1}: {json.dumps(more['answer'])[:300]}")
    entry = pd.project_entries(w, True).get(name)
    if entry is None or "deleted" not in entry or entry.get("version") != latest:
        problems.append(f"the listing of the kind Project with all gives it as {entry!r}, not marked deleted at "
                        f"version {latest}")
    model = noted(w, "model")
    got = ls.read_as_owner(w, "Model", model, project=name)
    if not got["refused"]:
        problems.append(f"the Model {model} reads in {name}: {json.dumps(got['answer'])[:300]}")
    listing = ob.client_call(w, OWNER, "objects", kind="Model", project=name, all=True)
    found = [] if listing["refused"] or not isinstance(listing["answer"], dict) else [
        e for e in listing["answer"].get("objects") or [] if isinstance(e, dict) and e.get("name") == model]
    if found:
        problems.append(f"the listing of {name} with all holds the Model: {found}")
    ls.no_problems(f"the deleted Project {name}", problems)


# --- BS-983: a deleted Project is no project of its members


@given('"{who:Name}" is a member of "{a:Name}" and of "{b:Name}" alone, and "{b2:Name}" holds nothing live')
def member_of_two(context, who, a, b, b2):
    w = context.world
    the("user", who, OWNER)
    the("projects", (a, b, b2), (ls.DEFAULT, ls.PA, ls.PA))
    od.require(w)
    if w.project_declared:
        raise AssertionError(f"the scenario's owner is to be a member of {a} and {b} alone, and the harness "
                             f"has declared {sorted(w.project_declared)}")
    pd.declared_alone(w, b)
    pd.empty(w, b)


def applies_and_lists(w):
    """The Model applied naming no project, the same manifest each time, and the objects listed
    naming none: drome's two answers."""
    return {"apply": pd.applied(w, pd.model_manifest(w, MODEL, None, 1)),
            "listing": ob.client_call(w, OWNER, "objects")}


@when('"{who:Name}" applies a Model naming no project, and lists the objects naming no project')
def applies_and_lists_naming_none(context, who):
    w = context.world
    the("user", who, OWNER)
    od.require(w)
    note(w, first=applies_and_lists(w))


@then('both are refused "{code:Name}"')
def both_refused(context, code):
    w = context.world
    got = noted(w, "first")
    problems = [f"the apply: {p}" for p in pd.naming_problems(got["apply"], code)]
    listing = dict(got["listing"], surface=ls.LIB, who=OWNER)
    problems += [f"the listing: {p}" for p in ls.refusal_problems(listing, code)]
    registered = ls.read_as_owner(w, "Model", MODEL, project=ls.DEFAULT)
    if not registered["refused"]:
        problems.append(f"the Model is registered in {ls.DEFAULT}: {json.dumps(registered['answer'])[:300]}")
    ls.no_problems("what the owner asked naming no project", problems)


@when('"{who:Name}" deletes the Project "{name:Name}" through the CLI, applies the Model again, and lists again')
def deletes_and_asks_again(context, who, name):
    w = context.world
    the("user", who, OWNER)
    od.require(w)
    od.delete(w, who, ls.CLI, "Project", name)
    note(w, second=applies_and_lists(w), deleted=name)


@then('the Model is registered in "{project:Name}", and the listing is that of "{project2:Name}"')
def registered_in_default(context, project, project2):
    w = context.world
    the("project", project2, project)
    od.made(w, od.last_delete(w))
    got = noted(w, "second")
    problems = []
    if got["apply"].get("outcome") != "registered":
        problems.append(f"drome answered the Model {got['apply'].get('outcome')!r}: "
                        f"{json.dumps(got['apply'])[:300]}")
    held = ls.read_as_owner(w, "Model", MODEL, project=project)
    if held["refused"] or (held["answer"] or {}).get("project") != project:
        problems.append(f"the Model reads in {project} as {json.dumps(held['answer'])[:300]}")
    named = ob.client_call(w, OWNER, "objects", project=project)
    if got["listing"]["refused"]:
        problems.append(f"the listing naming no project is refused: {json.dumps(got['listing']['answer'])[:300]}")
    elif named["refused"]:
        problems.append(f"the listing of {project} is refused: {json.dumps(named['answer'])[:300]}")
    elif got["listing"]["answer"] != named["answer"]:
        problems.append(f"the listing naming no project is {json.dumps(got['listing']['answer'])[:400]}, and "
                        f"that of {project} {json.dumps(named['answer'])[:400]}")
    elif not any(isinstance(e, dict) and (e.get("kind"), e.get("name"), e.get("project")) == ("Model", MODEL,
                                                                                               project)
                 for e in (named["answer"] or {}).get("objects") or []):
        problems.append(f"the listing of {project} does not hold the Model: {json.dumps(named['answer'])[:400]}")
    ls.no_problems(f"what the owner asked naming no project, once {noted(w, 'deleted')} is deleted", problems)
