# SPDX-License-Identifier: Apache-2.0
"""Deleting a Dataset (BEHAVIOUR-SPECS.md, 5.22; ARCHITECTURE.md, "drome's API, from area 5.22"): the
owner deletes a Dataset that nothing live uses, from the CLI, the MCP server and the API; its name is
free, its content erased unless something else holds it, and lineage keeps its items, marked deleted.

How the scenarios are set up is support/dataset_deletes.py's docstring.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import dataset_deletes as dd  # noqa: E402
from support import datasets as ds  # noqa: E402
from support import folder_imports as fi  # noqa: E402
from support import projects as pj  # noqa: E402
from support import types  # noqa: E402,F401


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- the Background, and what ds holds


@given('the Dataset "{name:Name}" holds {items:d} items in {versions:d} versions')
def background(context, name, items, versions):
    dd.background(context.world, name, items, versions)


@then('"{name:Name}" holds {items:d} items in {versions:d} versions')
def still_holds(context, name, items, versions):
    no_problems(name, dd.holds_problems(context.world, name, items, versions))


# --- the delete


@when('"{who:Name}" deletes "{name:Name}" through {surface}')
def deletes(context, who, name, surface):
    w = context.world
    got = dd.delete(w, who, surface, name)
    if got["refused"] and dd.state(w).get("reader"):
        # BS-618: its job has finished, so nothing keeps the delete from being made.
        raise AssertionError(f"drome refused the delete of {name} through {surface} after {dd.READER_JOB} "
                             f"finished: {got['answer']}")


@then('reading "{name:Name}" is refused "{code:Name}"')
def reading_refused(context, name, code):
    got = dd.read_refusal(context.world, name)
    no_problems(f"reading {name} answered {got['answer']}", dd.refusal_problems(got, code))


@then('after "{who:Name}" applies "{name:Name}" again and imports one item, "{name2:Name}" holds version '
      '{v:d} with that item alone, numbered {n:d}')
def applied_again(context, who, name, name2, v, n):
    the("user", who, pj.OWNER)
    the("Dataset", name2, name)
    w = context.world
    got, data = dd.apply_again_and_import(w, name)
    digest = fi.si.sha(data)
    problems = []
    if not isinstance(got, dict) or (got.get("version"), got.get("item"), got.get("digest")) != (v, n, digest):
        problems.append(f"import_artifact({name}) answered {got!r}, not version {v}, item {n} and the "
                        f"item's digest {digest}")
    now = ds.dataset(w, name)
    if now["version"] != v or [x for x in ds.version_numbers(now) if x > v]:
        problems.append(f"it is at version {now['version']}, listing {ds.version_numbers(now)}")
    held = [(i.get("item"), i.get("digest")) for i in ds.version(w, v, name)]
    if held != [(n, digest)]:
        problems.append(f"its version {v} holds {held}, not item {n} alone, {digest}")
    no_problems(f"{name}, applied again after its delete", problems)


@then('the delete is refused "{code:Name}"')
def delete_refused(context, code):
    got = dd.last_delete(context.world)
    no_problems(f"the delete through {got['surface']} answered {got['answer']}", dd.refusal_problems(got, code))


# --- BS-618: what is erased, what is kept, and lineage


@given('item {n:d} of "{name:Name}" holds the bytes "{alias:Name}", and the Dataset "{other:Name}" holds an '
       'item of the bytes "{alias2:Name}"')
def same_bytes(context, n, name, alias, other, alias2):
    the("bytes", alias2, alias)
    w = context.world
    if dd.state(w).get("name") != name:
        raise AssertionError(f"the Background declared no Dataset {name}")
    dd.same_bytes(w, n, name, other)
    dd.state(w)["alias"] = alias


@given('a job read items {a:d} and {b:d} of "{name:Name}" and finished')
def job_read(context, a, b, name):
    dd.run_reader(context.world, name, [a, b])


@then('resolving the digest of item {n:d} returns the deletion record')
def resolves_to_deletion(context, n):
    w = context.world
    s = dd.state(w)
    digest = s["items"][n]["digest"]
    got = w.api.resolution(digest)
    if "data" in got:
        raise AssertionError(f"item {n}'s digest, {digest}, still resolves to {got['data'][:200]!r}")
    body = got.get("body") or {}
    found = [o for o in fi.objects_naming(body, s["name"]) if "generation" in o]
    assert found, (f"resolving item {n}'s digest answered {got.get('status')} {got.get('error')!r}, "
                   f"{json.dumps(body)[:600]}: no deletion record of {s['name']}, "
                   "{dataset, generation, at, by, items, erased, kept}")


@then('the digest of "{alias:Name}" still resolves through "{other:Name}"')
def still_resolves(context, alias, other):
    w = context.world
    same = dd.state(w).get("same") or {}
    the("bytes", alias, dd.state(w).get("alias"))
    the("Dataset", other, same.get("other"))
    ds.resolves(w, same["digest"], same["data"], f"the digest of {alias}")
    held = [i.get("digest") for i in fi.latest_items(w, other)]
    assert same["digest"] in held, f"{other} holds {held}, no longer {same['digest']}"


@then('the answer counts {items:d} items, {erased:d} erased and {kept:d} kept')
def answer_counts(context, items, erased, kept):
    doc = dd.deleted(context.world)
    got = {k: doc.get(k) for k in ("items", "erased", "kept")}
    want = {"items": items, "erased": erased, "kept": kept}
    assert got == want, f"the delete answered {doc}, counting {got}, not {want}"


@then('the job\'s lineage names items {a:d} and {b:d} with their digests, paths and labels, marked '
      '"{mark:Name}"')
def lineage_marked(context, a, b, mark):
    the("mark", mark, "deleted")
    w = context.world
    s = dd.state(w)
    lineage = w.api.lineage(dd.reader(w)["output"])
    problems = []
    for n in (a, b):
        rec = s["items"][n]
        found = list(fi.objects_naming(lineage, rec["digest"]))
        good = [o for o in found if o.get("path") == rec.get("path") and isinstance(o.get("labels"), dict)
                and o.get(mark) is True]
        if not good:
            problems.append(f"item {n} is named as {found or 'nothing'}, not with its digest, its path "
                            f"{rec.get('path')!r}, its labels and \"{mark}\": true")
    no_problems(f"lineage() of {dd.READER}'s output, {json.dumps(lineage)[:1200]}", problems)


@then('the digests of the job\'s log records are unchanged')
def log_unchanged(context):
    w = context.world
    before = dd.reader(w)["log"]
    after = dd.log_snapshot(w, dd.READER_JOB)
    changed = [seq for seq, rec in before.items() if after.get(seq) != rec]
    assert not changed, (f"the records {changed} of {dd.READER_JOB} changed: before {[before[s] for s in changed]}, "
                         f"after {[after.get(s) for s in changed]}")


# --- BS-619: a Dataset in use


@given('a job held running reads "{name:Name}"')
def held_reader(context, name):
    dd.hold_reader(context.world, name)


@given('an active Schedule\'s job reads "{name:Name}"')
def schedule_reads(context, name):
    dd.schedule(context.world, name)


@then('the delete is refused "{code:Name}", naming the job and the Schedule')
def refused_in_use(context, code):
    w = context.world
    got = dd.last_delete(w)
    problems = dd.refusal_problems(got, code)
    doc = got["answer"] if isinstance(got["answer"], dict) else {}
    job, schedule = dd.state(w).get("held") or "", dd.state(w).get("schedule") or ""
    if job not in json.dumps(doc.get("jobs")):
        problems.append(f"its jobs, {doc.get('jobs')!r}, do not name {job}")
    if schedule not in json.dumps(doc.get("schedules")):
        problems.append(f"its schedules, {doc.get('schedules')!r}, do not name {schedule}")
    no_problems(f"the delete answered {doc}", problems)


@when('the job finishes, the Schedule ends, and "{who:Name}" deletes "{name:Name}" through {surface}')
def finishes_then_deletes(context, who, name, surface):
    w = context.world
    dd.release_held(w)
    dd.end_schedule(w)
    got = dd.delete(w, who, surface, name)
    if got["refused"]:
        # BS-619: its job has finished and its Schedule has ended, so nothing keeps the delete from being made.
        raise AssertionError(f"drome refused the delete of {name} through {surface} after {dd.HELD_JOB} finished "
                             f"and {dd.SCHEDULE} ended: {got['answer']}")
