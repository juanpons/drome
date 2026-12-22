# SPDX-License-Identifier: Apache-2.0
"""Listing what is declared, and what runs (BEHAVIOUR-SPECS.md, 5.28, BS-828 to BS-832 and BS-858;
ARCHITECTURE.md, "What drome holds, from areas 5.28 to 5.30"): `objects` with `all`, a Project read
by `objects` and `object`, `views` with its filters, the kind Job refused by name, and an Import
listed and read, and not deleted (BS-858, FS-869).

How each surface is asked, who is who and what a job "held running" is are in
test/support/listings.py.

- **"The first listing" and "the second"** are a scenario's listing without `all` and with it;
  **"the listing"** is the last `views` asked, or the last `objects` where the scenario asked for
  no views.
- **"Marked deleted at the time of its deletion"** is an entry's `deleted`, `{"at"}`, a time
  between the wall clock just before the owner's delete was asked and just after it answered.
- **A job is named in a listing by its id**, the one its admission answered or its firing names.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import listings as ls  # noqa: E402
from support import types  # noqa: E402,F401


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def note(w, **kw):
    ls.state(w).setdefault("noted", {}).update(kw)


def noted(w, key):
    got = ls.state(w).get("noted", {})
    if key not in got:
        raise AssertionError(f"the scenario made no {key} before this step")
    return got[key]


# --- BS-828: objects, without all and with it


@given('"{project:Name}" holds the Model "{model:Name}", and the Dataset "{dataset:Name}" and the Check '
       '"{check:Name}", both deleted')
def holds_and_deleted(context, project, model, dataset, check):
    w = context.world
    ls.require(w)
    ls.holds_model_and_deleted(w, project, model, dataset, check)
    note(w, project=project, live=("Model", model), gone=[("Dataset", dataset), ("Check", check)])


def lists_both(context, who, surface):
    w = context.world
    project = ls.project_for(who, ls.state(w).get("noted", {}).get("project", ls.PA))
    note(w, listings=[ls.list_objects(w, who, surface, project=project),
                      ls.list_objects(w, who, surface, project=project, all_=True)])


for _surface in ls.SURFACES:
    when(f'"{{who:Name}}" lists the objects through {_surface}, without all and with all')(
        lambda context, who, surface=_surface: lists_both(context, who, surface))


@then('the first listing holds "{model:Name}", and neither "{a:Name}" nor "{b:Name}"')
def first_holds(context, model, a, b):
    w = context.world
    project = noted(w, "project")
    got = noted(w, "listings")[0]
    found = ls.entries(got)
    kinds = dict((n, k) for k, n in [noted(w, "live")] + noted(w, "gone"))
    problems = []
    if ls.entry_of(found, kinds[model], model, project) is None:
        problems.append(f"it holds no entry of the {kinds[model]} {model} of {project}")
    for name in (a, b):
        e = ls.entry_of(found, kinds[name], name, project)
        if e is not None:
            problems.append(f"it holds the deleted {kinds[name]} {name}: {e}")
    ls.no_problems(f"the listing without all {got['surface']}, {[ls.ob.key(e) for e in found]}", problems)


@then('the second holds "{model:Name}" with exactly "kind", "name", "project" and "version", and "{a:Name}" and '
      '"{b:Name}" each marked deleted at the time of its deletion')
def second_holds(context, model, a, b):
    w = context.world
    project = noted(w, "project")
    got = noted(w, "listings")[1]
    found = ls.entries(got)
    kinds = dict((n, k) for k, n in [noted(w, "live")] + noted(w, "gone"))
    problems = []
    e = ls.entry_of(found, kinds[model], model, project)
    if e is None:
        problems.append(f"it holds no entry of the {kinds[model]} {model} of {project}")
    elif sorted(e) != sorted(ls.FIELDS):
        problems.append(f"the entry of {model} is {e}, not exactly {', '.join(ls.FIELDS)}")
    for name in (a, b):
        e = ls.entry_of(found, kinds[name], name, project)
        if e is None:
            problems.append(f"it holds no entry of the deleted {kinds[name]} {name}")
            continue
        problems += ls.deleted_problems(f"the entry of {name}", e.get("deleted"),
                                        ls.state(w)["deleted"][name]["window"])
    ls.no_problems(f"the listing with all {got['surface']}, {[ls.ob.key(e) for e in found]}", problems)


# --- BS-829: a Project, listed and read


@given('"{who:Name}" has declared the Project "{twice:Name}" at versions {a:d} and {b:d}, and the Project '
       '"{once:Name}"')
def declared_projects(context, who, twice, a, b, once):
    w = context.world
    the("declarer", who, ls.OWNER)
    the("versions", (a, b), (1, 2))
    ls.require(w)
    ls.declare_projects(w, twice, once)


def lists_and_reads_projects(context, a, b, kind, p1, p2, v, p3, p4, surface):
    w = context.world
    the("kind", kind, "Project")
    the("Project read at a version", p2, p1)
    got = {}
    for who in (a, b):
        got[who] = {"listing": ls.list_objects(w, who, surface, kind=kind, project=ls.project_for(who, p1)),
                    "reads": [(name, version, ls.read_object(w, who, surface, kind, name, version))
                              for name, version in ((p1, None), (p2, v), (p3, None), (p4, None))]}
    note(w, projects=got)


for _surface in ls.SURFACES:
    when(f'"{{a:Name}}" and "{{b:Name}}" each list the kind "{{kind:Name}}" and read the Projects "{{p1:Name}}", '
         f'"{{p2:Name}}" at version {{v:d}}, "{{p3:Name}}" and "{{p4:Name}}" through {_surface}')(
        lambda context, a, b, kind, p1, p2, v, p3, p4, surface=_surface:
        lists_and_reads_projects(context, a, b, kind, p1, p2, v, p3, p4, surface))


def project_entries(got):
    return {e.get("name"): e for e in ls.entries(got) if e.get("kind") == "Project"}


@then('the listing of "{who:Name}" holds "{a:Name}" at version {v:d} and "{b:Name}", and that of "{other:Name}" '
      'holds "{c:Name}" alone')
def project_listings(context, who, a, v, b, other, c):
    w = context.world
    got = noted(w, "projects")
    problems = []
    mine = project_entries(got[who]["listing"])
    if a not in mine or mine[a].get("version") != v:
        problems.append(f"the listing of {who} gives {a} as {mine.get(a)!r}, not at version {v}")
    if b not in mine:
        problems.append(f"the listing of {who} holds no {b}: {sorted(mine)}")
    for name, e in mine.items():
        if e.get("project") != name or sorted(e) != sorted(ls.FIELDS):
            problems.append(f"the entry of {name} is {e}, not its kind, name, the same project and its version")
    theirs = ls.entries(got[other]["listing"])
    if [(e.get("kind"), e.get("name")) for e in theirs] != [("Project", c)]:
        problems.append(f"the listing of {other} holds {[ls.ob.key(e) for e in theirs]}, not {c} alone")
    ls.no_problems(f"the listings of the kind Project {got[who]['listing']['surface']}", problems)


@then('each read of "{name:Name}" answers the spec of the version asked, as the API\'s read of the project gives '
      'it')
def project_reads(context, name):
    w = context.world
    got = noted(w, "projects")
    now = ls.project_read(w, name)
    specs = ls.state(w)["project specs"]
    problems = []
    for who, asked in got.items():
        for read_name, version, answer in asked["reads"]:
            if read_name != name:
                continue
            what = f"the read of {name}{'' if version is None else f' at version {version}'} by {who}"
            if answer["refused"] or not isinstance(answer["answer"], dict):
                problems.append(f"{what} was refused: {ls.text_of(answer)[:300]}")
                continue
            doc = answer["answer"]
            want_version = version or now.get("version")
            want_spec = now.get("spec") if version is None else specs.get(version)
            if doc.get("version") != want_version:
                problems.append(f"{what} names version {doc.get('version')!r}, not {want_version}")
            if doc.get("spec") != want_spec:
                problems.append(f"{what} answers the spec {doc.get('spec')!r}, not {want_spec!r}")
    ls.no_problems(f"the reads of the Project {name}", problems)


def reads_of(w, name, who=None):
    out = []
    for asker, asked in noted(w, "projects").items():
        if who in (None, asker):
            out += [(asker, answer) for read_name, _, answer in asked["reads"] if read_name == name]
    if not out:
        raise AssertionError(f"the scenario read no Project {name}" + (f" as {who}" if who else ""))
    return out


@then('the read of "{name:Name}" by "{who:Name}" is refused "{code:Name}"')
def project_read_refused(context, name, who, code):
    w = context.world
    problems = []
    for asker, answer in reads_of(w, name, who):
        problems += [f"as {asker}, {p}" for p in ls.refusal_problems(answer, code)]
    ls.no_problems(f"the read of the Project {name}", problems)


@then('each read of "{name:Name}" is refused "{code:Name}"')
def project_reads_refused(context, name, code):
    w = context.world
    problems = []
    for asker, answer in reads_of(w, name):
        problems += [f"as {asker}, {p}" for p in ls.refusal_problems(answer, code)]
    ls.no_problems(f"the reads of the Project {name}", problems)


# --- BS-830: views of a project


@given('"{project:Name}" holds the active Schedule "{name:Name}", fired twice, the job of its second firing held '
       'running')
def schedule_fired_twice(context, project, name):
    w = context.world
    ls.require(w)
    f = ls.active_fired_twice(w, project, name)
    note(w, project=project, firing=f)


@given('"{project:Name}" holds the job "{job:Name}", applied by "{who:Name}" after that firing and held running')
def job_after_firing(context, project, job, who):
    w = context.world
    ls.require(w)
    time.sleep(1.1)
    ls.held_job(w, job, project, who)


@given('"{project:Name}" holds a job held running')
def other_project_job(context, project):
    w = context.world
    ls.require(w)
    ls.members(w)
    ls.held_job(w, f"j-of-{project}", project)
    note(w, other=project)


def lists_views(context, who, surface, **filters):
    w = context.world
    ls.list_views(w, who, surface, project=ls.project_for(who), **filters)


for _surface in ls.SURFACES:
    when(f'"{{who:Name}}" lists the views through {_surface}')(
        lambda context, who, surface=_surface: lists_views(context, who, surface))


def view_listing(w):
    got = ls.last_listing(w, "views")
    return got, ls.views(got)


@then('the listing holds, in this order, "{s:Name}", "{j:Name}" and the job of the second firing of "{s2:Name}", and '
      'nothing of "{other:Name}"')
def listing_in_order(context, s, j, s2, other):
    w = context.world
    the("Schedule", s2, s)
    got, found = view_listing(w)
    fired = ls.schedule(w, s)["firings"].get(2)
    want = [("Schedule", s, None), ("Job", None, ls.job(w, j)["job"]), ("Job", None, fired)]
    have = [(e.get("kind"), e.get("name") if e.get("kind") == "Schedule" else None, e.get("id")) for e in found]
    problems = [] if have == want else [f"it holds {ls.brief(found)}, not {s}, then {j}, {want[1][2]}, then the "
                                        f"job of firing 2, {fired}"]
    theirs = [e for e in found if e.get("project") == other]
    if theirs:
        problems.append(f"it holds entries of {other}: {ls.brief(theirs)}")
    ls.no_problems(f"the views {got['surface']}", problems)


@then('the entry of "{s:Name}" gives its version, the state "{state:Name}" and a last firing numbered {n:d}')
def schedule_entry(context, s, state, n):
    w = context.world
    got, found = view_listing(w)
    mine = [e for e in ls.schedule_entries(found) if e.get("name") == s]
    if len(mine) != 1:
        raise AssertionError(f"the views {got['surface']} hold {len(mine)} entries of the Schedule {s}: "
                             f"{ls.brief(found)}")
    e = mine[0]
    rec = ls.schedule(w, s)
    problems = []
    if e.get("version") != rec["versions"][-1]:
        problems.append(f"its version is {e.get('version')!r}, not {rec['versions'][-1]}")
    if e.get("project") != rec["project"]:
        problems.append(f"its project is {e.get('project')!r}, not {rec['project']}")
    if e.get("state") != state:
        problems.append(f"its state is {e.get('state')!r}, not {state}")
    last = e.get("lastFiring")
    if not isinstance(last, dict) or last.get("number") != n:
        problems.append(f"its lastFiring is {last!r}, not numbered {n}")
    else:
        try:
            ls.moment(last.get("at"))
        except AssertionError as err:
            problems.append(f"its lastFiring's at: {err}")
    ls.no_problems(f"the entry of {s} {got['surface']}, {e}", problems)


@then('each job\'s entry gives its id, name, project, version, state and time of admission, and that of the '
      'firing\'s job the schedule "{s:Name}" and the firing {n:d}')
def job_entries_give(context, s, n):
    w = context.world
    got, found = view_listing(w)
    project = ls.schedule(w, s)["project"]
    fired = ls.schedule(w, s)["firings"].get(n)
    by_id = {rec["job"]: name for name, rec in ls.state(w)["jobs"].items()}
    problems = []
    for e in ls.job_entries(found):
        job_id = e.get("id")
        what = f"the entry of {job_id}"
        problems += [f"{what}: {p}" for p in ls.job_entry_problems(w, e, job_id, project, by_id.get(job_id))]
        if job_id == fired:
            if e.get("schedule") != {"name": s, "firing": n}:
                problems.append(f"{what} gives the schedule {e.get('schedule')!r}, not {s} and the firing {n}")
        elif "schedule" in e:
            problems.append(f"{what}, which no firing admitted, gives the schedule {e['schedule']!r}")
    if fired not in [e.get("id") for e in ls.job_entries(found)]:
        problems.append(f"no entry of the job of firing {n}, {fired}")
    ls.no_problems(f"the jobs' entries {got['surface']}", problems)


@then('the listing is not truncated')
def not_truncated(context):
    got, _ = view_listing(context.world)
    assert got["answer"].get("truncated") is False, (
        f"the views {got['surface']} answer truncated {got['answer'].get('truncated')!r}, not false")


# --- BS-831: what is live, and the filters


@given('"{project:Name}" holds the cancelled Schedule "{gone:Name}" and the active Schedule "{live:Name}"')
def two_schedules(context, project, gone, live):
    w = context.world
    ls.require(w)
    ls.members(w)
    ls.apply_schedule(w, gone, project)
    ls.cancel_schedule(w, gone)
    ls.apply_schedule(w, live, project)
    note(w, project=project, gone=gone, live=live)


@given('"{project:Name}" holds three finished jobs, one of them cancelled and one admitted by "{s:Name}", and one '
       'job held running')
def four_jobs(context, project, s):
    w = context.world
    ls.require(w)
    order = [ls.finished_job(w, "j-finished", project)["job"]]
    time.sleep(1.1)
    order.append(ls.fire(w, s, finish=True)["job"])
    time.sleep(1.1)
    cancelled = ls.cancelled_job(w, "j-cancelled", project)["job"]
    order.append(cancelled)
    time.sleep(1.1)
    running = ls.held_job(w, "j-running", project)["job"]
    order.append(running)
    note(w, order=order, fired=order[1], cancelled=cancelled, running=running)


@when('"{who:Name}" lists the views through the CLI with no option')
def views_plain(context, who):
    lists_views(context, who, ls.CLI)


@when('"{who:Name}" lists the views through the CLI with all')
def views_all(context, who):
    lists_views(context, who, ls.CLI, all=True)


@when('"{who:Name}" lists the views through the CLI with all and the kind "{kind:Name}"')
def views_all_kind(context, who, kind):
    lists_views(context, who, ls.CLI, all=True, kind=kind)


@when('"{who:Name}" lists the views through the CLI with all and the schedule "{s:Name}"')
def views_all_schedule(context, who, s):
    lists_views(context, who, ls.CLI, all=True, schedule=s)


@when('"{who:Name}" lists the views through the CLI with all and the limit {n:d}')
def views_all_limit(context, who, n):
    lists_views(context, who, ls.CLI, all=True, limit=n)


@when('"{who:Name}" lists the views through the CLI with the kind "{kind:Name}"')
def views_kind(context, who, kind):
    lists_views(context, who, ls.CLI, kind=kind)


def ids(found):
    return [e.get("id") for e in ls.job_entries(found)]


def schedule_names(found):
    return [e.get("name") for e in ls.schedule_entries(found)]


def newest_first(w):
    return list(reversed(noted(w, "order")))


@then('the listing holds "{s:Name}" and the running job alone')
def holds_live(context, s):
    w = context.world
    got, found = view_listing(w)
    problems = []
    if schedule_names(found) != [s]:
        problems.append(f"its Schedules are {schedule_names(found)}, not {s} alone")
    if ids(found) != [noted(w, "running")]:
        problems.append(f"its jobs are {ids(found)}, not the running job {noted(w, 'running')} alone")
    ls.no_problems(f"the views {got['surface']}, {ls.brief(found)}", problems)


@then('the listing holds both Schedules, "{s:Name}" with the state "{state:Name}", and the four jobs, each finished '
      'one with its outcome')
def holds_all(context, s, state):
    w = context.world
    got, found = view_listing(w)
    problems = []
    want = sorted([noted(w, "gone"), noted(w, "live")])
    if schedule_names(found) != want:
        problems.append(f"its Schedules are {schedule_names(found)}, not {want}, ordered by name")
    states = {e.get("name"): e.get("state") for e in ls.schedule_entries(found)}
    if states.get(s) != state:
        problems.append(f"the state of {s} is {states.get(s)!r}, not {state}")
    if ids(found) != newest_first(w):
        problems.append(f"its jobs are {ids(found)}, not the four, the last admitted first: {newest_first(w)}")
    for e in ls.job_entries(found):
        if e.get("id") == noted(w, "running"):
            if "outcome" in e:
                problems.append(f"the running job gives the outcome {e['outcome']!r}")
        elif e.get("outcome") not in ls.FINAL:
            problems.append(f"the finished job {e.get('id')} gives the outcome {e.get('outcome')!r}")
        elif e.get("id") == noted(w, "cancelled") and e["outcome"] != "cancelled":
            problems.append(f"the cancelled job gives the outcome {e['outcome']!r}")
    ls.no_problems(f"the views with all {got['surface']}, {ls.brief(found)}", problems)


@then('the listing holds the four jobs alone')
def holds_jobs_alone(context):
    w = context.world
    got, found = view_listing(w)
    problems = [] if not ls.schedule_entries(found) else [f"it holds the Schedules {schedule_names(found)}"]
    if ids(found) != newest_first(w) or len(found) != len(ids(found)):
        problems.append(f"it holds {ls.brief(found)}, not the four jobs alone, the last admitted first: "
                        f"{newest_first(w)}")
    ls.no_problems(f"the views of the kind Job {got['surface']}", problems)


@then('the listing holds the one job "{s:Name}" admitted')
def holds_schedules_job(context, s):
    w = context.world
    got, found = view_listing(w)
    assert ids(found) == [noted(w, "fired")], (
        f"the views of the schedule {s} {got['surface']} hold the jobs {ids(found)}, not the one its firing "
        f"admitted, {noted(w, 'fired')}")


@then('the listing holds both Schedules and the two jobs last admitted, and is truncated')
def holds_limited(context):
    w = context.world
    got, found = view_listing(w)
    problems = []
    want = sorted([noted(w, "gone"), noted(w, "live")])
    if schedule_names(found) != want:
        problems.append(f"its Schedules are {schedule_names(found)}, not {want}")
    if ids(found) != newest_first(w)[:2]:
        problems.append(f"its jobs are {ids(found)}, not the two last admitted, {newest_first(w)[:2]}")
    if got["answer"].get("truncated") is not True:
        problems.append(f"truncated is {got['answer'].get('truncated')!r}, not true")
    ls.no_problems(f"the views with the limit 2 {got['surface']}, {ls.brief(found)}", problems)


@then('the listing is refused "{code:Name}"')
def listing_refused(context, code):
    w = context.world
    got = noted(w, "kind listing") if "kind listing" in ls.state(w).get("noted", {}) else ls.last_listing(w, "views")
    ls.no_problems(f"the listing {got['surface']}", ls.refusal_problems(got, code))


# --- BS-832: the kind Job


@given('the job "{job:Name}" has finished')
def job_finished(context, job):
    w = context.world
    ls.require(w)
    ls.members(w)
    ls.finished_job(w, job, ls.PA)


def lists_and_reads_kind(context, who, kind, name, kind2, surface):
    w = context.world
    the("kind read", kind2, kind)
    project = ls.project_for(who)
    note(w, **{"kind listing": ls.list_objects(w, who, surface, kind=kind, project=project),
               "kind read": ls.read_object(w, who, surface, kind, name, project=project)})


for _surface in ls.SURFACES:
    when(f'"{{who:Name}}" lists the objects of the kind "{{kind:Name}}" and reads the object "{{name:Name}}" of the '
         f'kind "{{kind2:Name}}" through {_surface}')(
        lambda context, who, kind, name, kind2, surface=_surface:
        lists_and_reads_kind(context, who, kind, name, kind2, surface))


@then('the listing is refused "{code:Name}", its reason naming "{word:Name}"')
def kind_listing_refused(context, code, word):
    got = noted(context.world, "kind listing")
    problems = ls.refusal_problems(got, code, word)
    if isinstance(got["answer"], dict) and got["answer"].get("objects") is not None:
        problems.append(f"it answers a list, {got['answer']['objects']!r}")
    ls.no_problems(f"the listing of the kind Job {got['surface']}", problems)


@then('the read is refused "{code:Name}", its reason naming "{word:Name}"')
def kind_read_refused(context, code, word):
    got = noted(context.world, "kind read")
    ls.no_problems(f"the read of the kind Job {got['surface']}", ls.refusal_problems(got, code, word))


# --- BS-858: an Import, listed and read
#
# "Both listings" are the one of the kind Import and the one with no kind; the listing by
# "member-1" and the owner's delete are asked through the scenario's surface, when their steps run.


def lists_and_reads_imports(context, who, kind, a, b, v, c, surface):
    w = context.world
    the("kind", kind, ls.IMPORT)
    the("Import read at a version", b, a)
    project = ls.project_for(who, ls.the_import(w)["project"])
    note(w, imports={
        "who": who, "surface": surface,
        "listings": [ls.list_objects(w, who, surface, kind=kind, project=project),
                     ls.list_objects(w, who, surface, project=project)],
        "reads": [(name, version, ls.read_object(w, who, surface, kind, name, version, project=project))
                  for name, version in ((a, None), (b, v), (c, None))]})


for _surface in ls.SURFACES:
    when(f'"{{who:Name}}" lists the kind "{{kind:Name}}", lists with no kind, and reads the Imports "{{a:Name}}", '
         f'"{{b:Name}}" at version {{v:d}} and "{{c:Name}}" through {_surface}')(
        lambda context, who, kind, a, b, v, c, surface=_surface:
        lists_and_reads_imports(context, who, kind, a, b, v, c, surface))


@then('both listings hold the Import "{name:Name}" at version {v:d}')
def both_hold_import(context, name, v):
    w = context.world
    got = noted(w, "imports")
    project = ls.the_import(w)["project"]
    problems = []
    for what, listing in zip(("the listing of the kind Import", "the listing with no kind"), got["listings"]):
        try:
            e = ls.entry_of(ls.entries(listing), ls.IMPORT, name, project)
        except AssertionError as err:
            problems.append(f"{what}: {err}")
            continue
        if e is None:
            problems.append(f"{what} holds no Import {name} of {project}: {ls.text_of(listing)[:400]}")
        elif e.get("version") != v:
            problems.append(f"{what} gives {name} as {e}, not at version {v}")
    ls.no_problems(f"the listings of {got['who']} {got['surface']}", problems)


@then('each read of "{name:Name}" answers the digest of the version asked, as the API\'s read of the import '
      'gives it')
def import_reads(context, name):
    w = context.world
    got = noted(w, "imports")
    held = ls.the_import(w)
    the("import", name, held["name"])
    versions = ls.import_versions(w, held["project"], name)
    problems = []
    for read_name, version, answer in got["reads"]:
        if read_name == name:
            what = f"the read of {name}{'' if version is None else f' at version {version}'}"
            problems += [f"{what}: {p}" for p in ls.import_read_problems(answer, versions, version)]
    ls.no_problems(f"the reads of the Import {name} by {got['who']} {got['surface']}", problems)


@then('the read of "{name:Name}" is refused "{code:Name}"')
def import_read_refused(context, name, code):
    w = context.world
    got = noted(w, "imports")
    asked = [answer for read_name, _, answer in got["reads"] if read_name == name]
    if not asked:
        raise AssertionError(f"the scenario read no Import {name}")
    problems = [p for answer in asked for p in ls.refusal_problems(answer, code)]
    ls.no_problems(f"the read of the Import {name} by {got['who']} {got['surface']}", problems)


@then('the listing of the kind "{kind:Name}" by "{who:Name}" holds no "{name:Name}"')
def other_listing_holds_none(context, kind, who, name):
    w = context.world
    surface = noted(w, "imports")["surface"]
    listing = ls.list_objects(w, who, surface, kind=kind, project=ls.project_for(who))
    found = [e for e in ls.entries(listing) if e.get("name") == name]
    assert not found, f"the listing of the kind {kind} by {who} {surface} holds {found}"


@then('a delete of the Import "{name:Name}" by "{who:Name}" is refused "{code:Name}", and the import is still '
      'read')
def import_delete_refused(context, name, who, code):
    w = context.world
    got = noted(w, "imports")
    held = ls.the_import(w)
    the("import", name, held["name"])
    asked = ls.delete_object(w, who, got["surface"], ls.IMPORT, name, ls.project_for(who, held["project"]))
    problems = ls.refusal_problems(asked, code)
    now = ls.import_versions(w, held["project"], name)
    if now != held["versions"]:
        problems.append(f"the API's read of the import gives the versions {now}, and gave {held['versions']} "
                        "before the delete")
    reader = got["who"]
    read = ls.read_object(w, reader, got["surface"], ls.IMPORT, name,
                          project=ls.project_for(reader, held["project"]))
    problems += [f"the read of {name} by {reader} after the delete: {p}"
                 for p in ls.import_read_problems(read, held["versions"])]
    ls.no_problems(f"the delete of the Import {name} by {who} {got['surface']}", problems)
