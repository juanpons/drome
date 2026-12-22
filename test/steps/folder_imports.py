# SPDX-License-Identifier: Apache-2.0
"""Importing a folder as a Dataset (BEHAVIOUR-SPECS.md, 5.21; ARCHITECTURE.md, "drome's API, from
area 5.21"): `drome dataset import` takes a folder, keeps each item's path, skips hidden, linked and
binary files, makes one version per import, added whole or not at all, one file open at a time,
skips what is present and corrects what changed; the path shows wherever an item is named.

How the scenarios are set up is support/folder_imports.py's docstring. Running the command, "the
command exited n, naming …" and the Background are area 5.19's steps (steps/session_imports.py).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import datasets as ds  # noqa: E402
from support import folder_imports as fi  # noqa: E402
from support import projects as pj  # noqa: E402
from support import session_imports as si  # noqa: E402
from support import types  # noqa: E402,F401


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


def folder_name(folder):
    the("folder", folder, "F")


# --- the files


@given('the folder "{folder:Name}" holds "{a:Name}", "{b:Name}", "{c:Name}" and "{d:Name}"')
def folder_of_four(context, folder, a, b, c, d):
    folder_name(folder)
    for name in (a, b, c, d):
        fi.text_file(context.world, fi.in_folder(folder, name))


@given('the folder "{folder:Name}" holds "{a:Name}", "{b:Name}" and "{c:Name}"')
def folder_of_three(context, folder, a, b, c):
    folder_name(folder)
    for name in (a, b, c):
        fi.text_file(context.world, fi.in_folder(folder, name))


@given('the folder "{folder:Name}" holds "{a:Name}" and "{b:Name}"')
def folder_of_two(context, folder, a, b):
    folder_name(folder)
    for name in (a, b):
        fi.text_file(context.world, fi.in_folder(folder, name))


@given('the folder "{folder:Name}" holds "{a:Name}"')
def folder_of_one(context, folder, a):
    folder_name(folder)
    fi.text_file(context.world, fi.in_folder(folder, a))


@given('the folder "{folder:Name}" holds "{a:Name}", "{h1:Name}", "{h2:Name}", "{img:Name}" with a zero '
       'byte at offset {offset:d}, and "{latin:Name}" of Latin-1 text holding "{char:Name}"')
def folder_to_skip(context, folder, a, h1, h2, img, offset, latin, char):
    folder_name(folder)
    w = context.world
    for name in (a, h1, h2):
        fi.text_file(w, fi.in_folder(folder, name))
    fi.binary(w, fi.in_folder(folder, img), offset)
    fi.latin1(w, fi.in_folder(folder, latin), char)


@given('the folder "{folder:Name}" holds "{name:Name}", a symbolic link to "{target:Name}"')
def folder_link(context, folder, name, target):
    folder_name(folder)
    fi.link(context.world, fi.in_folder(folder, name), target)


@given('the folder "{folder:Name}" holds {n:d} files of 1 KiB')
def folder_of_many(context, folder, n):
    folder_name(folder)
    fi.many(context.world, folder, n, 1024)


@given('the files "{a:Name}", "{b:Name}" and "{c:Name}"')
def three_named_files(context, a, b, c):
    for name in (a, b, c):
        fi.text_file(context.world, name)


@given('the file "{name:Name}"')
def one_file(context, name):
    fi.text_file(context.world, name)


@given('the directory "{d:Name}" holds "{a:Name}" and "{b:Name}", and "{c:Name}" is beside "{d2:Name}"')
def directory_and_beside(context, d, a, b, c, d2):
    the("directory", d2, d)
    w = context.world
    for name in (a, b):
        fi.text_file(w, f"{d}/{name}")
    fi.text_file(w, c)


@given('the owner cannot read "{rel:Name}"')
def cannot_read(context, rel):
    fi.unreadable(context.world, rel)


@given('nothing more')
def nothing_more(context):
    pass


@given('"{who:Name}" ran "drome dataset import {args:Name}", then changed "{rel:Name}" and ran it again')
def ran_changed_ran(context, who, args, rel):
    the("user", who, pj.OWNER)
    w = context.world
    for k in range(2):
        if k:
            fi.change(w, rel)
        got = fi.run(w, f"drome dataset import {args}")
        if got["status"] != 0:
            raise AssertionError(f"`drome dataset import {args}` failed: {si.said(got)}")


# --- the command


@when('"{who:Name}" runs "drome dataset import {args:Name}" again')
def runs_again(context, who, args):
    the("user", who, pj.OWNER)
    fi.run(context.world, f"drome dataset import {args}")


@when('"{rel:Name}" changes, and "{who:Name}" runs "drome dataset import {args:Name}"')
def changes_and_runs(context, rel, who, args):
    the("user", who, pj.OWNER)
    fi.change(context.world, rel)
    fi.run(context.world, f"drome dataset import {args}")


@when('"{rel:Name}" changes back, and "{who:Name}" runs "drome dataset import {args:Name}"')
def changes_back_and_runs(context, rel, who, args):
    the("user", who, pj.OWNER)
    fi.change_back(context.world, rel)
    fi.run(context.world, f"drome dataset import {args}")


@when('"{who:Name}" runs "drome dataset import {args:Name}" with a limit of {n:d} open files')
def runs_limited(context, who, args, n):
    the("user", who, pj.OWNER)
    fi.run(context.world, f"drome dataset import {args}", open_files=n)


@when('"{who:Name}" runs "drome dataset import {args:Name}" in "{where:Name}"')
def runs_in(context, who, args, where):
    the("user", who, pj.OWNER)
    fi.run(context.world, f"drome dataset import {args}", where=where)


# --- what the Dataset holds


@then('"{name:Name}" has versions {v1:d} and {v2:d}, holding {n1:d} and {n2:d} items')
def has_two_versions(context, name, v1, v2, n1, n2):
    w = context.world
    fi.require(w)
    got = [(v, len(items)) for v, items in fi.new_versions(w, name)]
    assert got == [(v1, n1), (v2, n2)], (
        f"{name} gained the versions, with their numbers of items, {got}; the scenario expects "
        f"{[(v1, n1), (v2, n2)]}")


@then('"{name:Name}" has one version, holding {n:d} items')
def has_one_version(context, name, n):
    w = context.world
    fi.require(w)
    got = [(v, len(items)) for v, items in fi.new_versions(w, name)]
    assert len(got) == 1 and got[0][1] == n, (
        f"{name} gained the versions, with their numbers of items, {got}; the scenario expects one "
        f"holding {n}")


@then('"{name:Name}" has no version')
def has_no_version(context, name):
    w = context.world
    fi.require(w)
    no_problems(f"{name}, after {si.said(si.ran(w))}", fi.no_version_problems(w, name))


@then('items {first:d} to {last:d} of "{name:Name}" have the paths "{a:Name}", "{b:Name}", "{c:Name}" '
      'and "{d:Name}", each digest the SHA-256 of its file')
def items_have_paths(context, first, last, name, a, b, c, d):
    w = context.world
    fi.require(w)
    paths = [a, b, c, d]
    the("items", last - first + 1, len(paths))
    got = si.ran(w)
    problems = []
    for n, path in zip(range(first, last + 1), paths):
        want = si.state(w)["files"].get(fi.path_key(w, got, path))
        problems += [f"item {n}: {p}" for p in fi.item_problems(ds.item(w, n, name), path, want)]
    no_problems(name, problems)


@then('each command printed one answer naming its version and its items')
def each_printed_one_answer(context):
    w = context.world
    fi.require(w)
    problems = []
    before = fi.baseline(w)
    for k, got in enumerate(fi.runs(w), start=1):
        name = got["dataset"]
        try:
            doc = fi.answer(got)
        except AssertionError as e:
            problems.append(f"command {k}: {e}")
            continue
        after = got["versions after"] or []
        new = [v for v in after if v not in before]
        if len(new) != 1 or doc.get("version") != new[0]:
            problems.append(f"command {k} made the versions {new}, and its answer names the version "
                            f"{doc.get('version')!r}")
        else:
            held = {i.get("item") for i in ds.version(w, new[0], name)}
            earlier = {i.get("item") for i in ds.version(w, max(before), name)} if before else set()
            items = fi.items_of(doc)
            if sorted(i.get("item") for i in items) != sorted(held - earlier):
                problems.append(f"command {k}'s answer names the items {[i.get('item') for i in items]}, "
                                f"not those its version added, {sorted(held - earlier)}")
            for i in items:
                rec = ds.item(w, i.get("item"), name)
                bad = fi.item_problems(rec, i.get("path"), i.get("digest"))
                problems += [f"command {k}'s item {i.get('item')}, {i}: {p}" for p in bad]
        before = after
    no_problems("the commands", problems)


@then('"{name:Name}" holds the items "{a:Name}" and "{b:Name}", each the bytes of its file')
def holds_items_bytes(context, name, a, b):
    w = context.world
    fi.require(w)
    got = si.ran(w)
    items = fi.latest_items(w, name)
    problems = []
    paths = [ds.item(w, i.get("item"), name).get("path") for i in items]
    if paths != [a, b]:
        problems.append(f"its items have the paths {paths}, not {[a, b]}")
    for i, path in zip(items, paths):
        key = fi.path_key(w, got, path or "")
        data = si.state(w).get("bytes", {}).get(key)
        if data is not None and w.api.artifact(i.get("digest")) != data:
            problems.append(f"the item {path} does not resolve to the bytes of {key}")
    no_problems(name, problems)


@then('"{name:Name}" holds the items "{a:Name}" and "{b:Name}"')
def holds_items(context, name, a, b):
    w = context.world
    fi.require(w)
    got = si.ran(w)
    items = fi.latest_items(w, name)
    problems = []
    recs = [ds.item(w, i.get("item"), name) for i in items]
    if [r.get("path") for r in recs] != [a, b]:
        problems.append(f"its items have the paths {[r.get('path') for r in recs]}, not {[a, b]}")
    for r in recs:
        want = si.state(w)["files"].get(fi.path_key(w, got, r.get("path") or ""))
        if r.get("digest") != want:
            problems.append(f"the item {r.get('path')} has the digest {r.get('digest')}, not its file's {want}")
    no_problems(f"{name}, after {si.said(got)}", problems)


@then('"{name:Name}" holds one item, "{path:Name}", and the answer counts {n:d} "present"')
def holds_one_item(context, name, path, n):
    w = context.world
    fi.require(w)
    got = si.ran(w)
    items = fi.latest_items(w, name)
    problems = []
    if len(items) != 1:
        problems.append(f"it holds {len(items)} items")
    else:
        want = si.state(w)["files"].get(fi.path_key(w, got, path))
        problems += fi.item_problems(ds.item(w, items[0].get("item"), name), path, want)
    present = fi.answer(got).get("present")
    if not isinstance(present, list) or len(present) != n:
        problems.append(f"the answer's present is {present!r}, not {n} paths")
    no_problems(f"{name}, after {si.said(got)}", problems)


# --- what the command said


@then('the command exited {status:d}')
def exited(context, status):
    got = si.ran(context.world)
    assert got["status"] == status, f"the command exited {got['status']}, not {status}: {si.said(got)}"


@then('the command exited {status:d}, printing the refusal naming "{name:Name}"')
def exited_printing_refusal(context, status, name):
    fi.require(context.world)
    got = si.ran(context.world)
    problems = [] if got["status"] == status else [f"it exited {got['status']}, not {status}"]
    docs = [d for d in si.json_lines(got["stdout"] + "\n" + got["stderr"]) if isinstance(d, dict)]
    refusals = [d for d in docs if d.get("error")]
    if not refusals:
        problems.append("it printed no refusal as the API gives it, {\"error\", \"reasons\"}")
    elif not any(name in json.dumps(d) for d in refusals):
        problems.append(f"its refusal, {refusals}, does not name {name}")
    no_problems(si.said(got), problems)


@then('the command exited {status:d}, naming "{path:Name}", and "{name:Name}" has no version')
def exited_naming_no_version(context, status, path, name):
    w = context.world
    fi.require(w)
    got = si.ran(w)
    problems = [] if got["status"] == status else [f"it exited {got['status']}, not {status}"]
    if path not in got["stdout"] + got["stderr"]:
        problems.append(f"it does not name {path}")
    problems += fi.no_version_problems(w, name)
    no_problems(si.said(got), problems)


@then('the answer lists "{h1:Name}" and "{h2:Name}" as "{hidden:Name}", "{lk:Name}" as "{link:Name}" and '
      '"{img:Name}" as "{binary:Name}"')
def answer_lists_skipped(context, h1, h2, hidden, lk, link, img, binary):
    w = context.world
    fi.require(w)
    doc = fi.answer(si.ran(w))
    skipped = doc.get("skipped")
    if not isinstance(skipped, list):
        raise AssertionError(f"the answer {json.dumps(doc)[:600]} holds no list of what was skipped")
    got = {(s.get("path"), s.get("reason")) for s in skipped if isinstance(s, dict)}
    want = {(h1, hidden), (h2, hidden), (lk, link), (img, binary)}
    missing = sorted(want - got)
    assert not missing, f"the answer's skipped, {skipped}, does not list {missing}"


@then('the second import made no version, exited {status:d}, and its answer counts {n:d} "present"')
def second_made_none(context, status, n):
    w = context.world
    fi.require(w)
    got = fi.runs(w)
    if len(got) < 2:
        raise AssertionError(f"the scenario ran {len(got)} imports")
    first, second = got[0], got[1]
    problems = [] if second["status"] == status else [f"it exited {second['status']}, not {status}"]
    if second["versions after"] != first["versions after"]:
        problems.append(f"the Dataset's versions went from {first['versions after']} to "
                        f"{second['versions after']}")
    doc = fi.answer(second)
    if doc.get("version") is not None:
        problems.append(f"its answer names the version {doc.get('version')!r}, not null")
    if not isinstance(doc.get("present"), list) or len(doc["present"]) != n:
        problems.append(f"its answer's present is {doc.get('present')!r}, not {n} paths")
    no_problems(si.said(second), problems)


@then('version {v:d} of "{name:Name}" adds item {n:d}, path "{path:Name}", superseding item {old:d}, its '
      'answer naming "corrects {named:d}"')
def version_adds_correction(context, v, name, n, path, old, named):
    the("item corrected", named, old)
    w = context.world
    fi.require(w)
    held = [i.get("item") for i in ds.version(w, v, name)]
    earlier = [i.get("item") for i in ds.version(w, v - 1, name)]
    problems = []
    added = [i for i in held if i not in earlier]
    if added != [n]:
        problems.append(f"version {v} adds the items {added}, not {n} alone")
    want = None
    for got in fi.runs(w):
        try:
            doc = fi.answer(got)
        except AssertionError:
            continue
        if doc.get("version") == v:
            entry = [i for i in fi.items_of(doc) if i.get("item") == n]
            want = entry[0].get("digest") if entry else None
            if not entry or (entry[0].get("supersedes") != old and f"corrects {old}" not in got["stdout"]):
                problems.append(f"the answer that made version {v}, {json.dumps(doc)[:400]}, does not "
                                f"name item {n} correcting {old}")
            break
    else:
        problems.append(f"no command's answer names version {v}")
    problems += fi.item_problems(ds.item(w, n, name), path, want, supersedes=old)
    no_problems(name, problems)


@then('items {a:d} and {b:d} of "{name:Name}" are unchanged')
def items_unchanged(context, a, b, name):
    w = context.world
    fi.require(w)
    added = {}
    for got in fi.runs(w):
        try:
            for i in fi.items_of(fi.answer(got)):
                added.setdefault(i.get("item"), i)
        except AssertionError:
            continue
    problems = []
    for n in (a, b):
        when = added.get(n)
        if when is None:
            problems.append(f"no command's answer added item {n}")
            continue
        rec = ds.item(w, n, name)
        problems += [f"item {n}: {p}" for p in fi.item_problems(rec, when.get("path"), when.get("digest"),
                                                              supersedes=when.get("supersedes"))]
        if si.sha(w.api.artifact(rec.get("digest"))) != when.get("digest"):
            problems.append(f"item {n} no longer resolves to the bytes of its digest")
    no_problems(name, problems)


# --- BS-612: the path wherever an item is named


@when('a job runs whose agent node "{agent:Name}" on the test model and program node "{program:Name}" '
      'read "{name:Name}"')
def job_reads(context, agent, program, name):
    the("agent node", agent, fi.AGENT)
    the("program node", program, fi.PROGRAM)
    fi.run_reader_job(context.world, name)


def two_items(w, name):
    one, two = ds.item(w, 1, name), ds.item(w, 2, name)
    return one, two


def names_item_problems(where, doc, rec, supersedes):
    """Whether some object in `doc` names the item `rec` by its digest, with its path, and with
    `supersedes` when given."""
    found = list(fi.objects_naming(doc, rec.get("digest")))
    if not found:
        return [f"{where} names no object of item {rec.get('item')}'s digest"]
    good = [o for o in found if o.get("path") == rec.get("path")
            and (supersedes is None or o.get("supersedes") == supersedes)]
    return [] if good else [f"{where} names item {rec.get('item')} as {found}, not with the path "
                            f"{rec.get('path')!r}" + (f" superseding {supersedes}" if supersedes else "")]


@then('the item read, the version\'s listing and "lineage()" give each item\'s path and the second item\'s '
      'supersession of the first')
def path_on_three_surfaces(context):
    w = context.world
    fi.require(w)
    name = w.dataset_inputs[fi.PROGRAM][0]
    one, two = two_items(w, name)
    path = one.get("path")
    problems = fi.item_problems(one, path or "(a path)", None, supersedes=None)
    problems += fi.item_problems(two, path or "(a path)", None, supersedes=1)
    if not path:
        problems.append("item 1 has no path")
    listing = {i.get("item"): i for i in fi.latest_items(w, name)}
    for rec, sup in ((one, None), (two, 1)):
        entry = listing.get(rec.get("item")) or {}
        problems += [f"the version's listing of item {rec.get('item')}: {p}"
                     for p in fi.item_problems(entry, rec.get("path"), rec.get("digest"), supersedes=sup)]
    lineage = w.api.lineage(fi.ac.output_digest(w, fi.PROGRAM))
    problems += names_item_problems("lineage()", lineage, one, None)
    problems += names_item_problems("lineage()", lineage, two, 1)
    no_problems(name, problems)


@then('"GET /v1/attempt" of "{node:Name}" gives each input\'s path and supersession')
def attempt_gives_paths(context, node):
    the("program node", node, fi.PROGRAM)
    w = context.world
    fi.require(w)
    one, two = two_items(w, w.dataset_inputs[node][0])
    body = fi.attempt_of(w, node)
    inputs = body.get("inputs") if isinstance(body, dict) else None
    problems = names_item_problems("GET /v1/attempt's inputs", inputs, one, None)
    problems += names_item_problems("GET /v1/attempt's inputs", inputs, two, 1)
    no_problems(f"{node}'s attempt, {json.dumps(body)[:800]}", problems)


@then('the request of "{node:Name}" carries the input lines "{a}" and "{b}"')
def request_carries_lines(context, node, a, b):
    the("agent node", node, fi.AGENT)
    w = context.world
    fi.require(w)
    lines = fi.request_lines(w)
    missing = [p for p in (a, b) if not any(line.startswith(p) and line[len(p):len(p) + 1] in (",", " ")
                                            for line in lines)]
    assert not missing, (f"the first request of {node} carries no line starting {missing}; its lines "
                         f"starting \"drome: input\": {[x for x in lines if x.startswith('drome: input')]}")


# --- fixes-13: a reader is given the current items, or every item when it asks (FS-691, OQ-70)


ALL_READER = "n2"


@when('a job runs whose agent node "{agent:Name}" on the test model and program node "{program:Name}" '
      'read "{name:Name}" with items "{items:Name}"')
def job_reads_items(context, agent, program, name, items):
    """BS-612 as amended: both inputs declare `items`."""
    the("agent node", agent, fi.AGENT)
    the("program node", program, fi.PROGRAM)
    w = context.world
    for node in (agent, program):
        w.dataset_items[(node, name)] = items
    fi.run_reader_job(w, name)


@given('"{name:Name}" holds "{a:Name}" as item 1 and "{b:Name}" as item 2, and item 3 corrects item 1')
def holds_with_correction(context, name, a, b):
    w = context.world
    fi.require(w)
    folder = "F"
    for f in (a, b):
        fi.text_file(w, f"{folder}/{f}")
    for k in range(2):
        if k:
            fi.change(w, f"{folder}/{a}")
        got = fi.run(w, f"drome dataset import {name} {folder}")
        if got["status"] != 0:
            raise AssertionError(f"the scenario cannot be set up: `drome dataset import {name} {folder}` "
                                 f"failed: {si.said(got)}")
    items = {i.get("item"): i for i in fi.latest_items(w, name)}
    if sorted(items) != [1, 2, 3]:
        raise AssertionError(f"the scenario cannot be set up: {name}'s version holds the items {sorted(items)}, "
                             "not 1, 2 and 3")
    fi.state(w)["items"] = items


@when('a job runs whose agent node "{agent:Name}" on the test model and program node "{program:Name}" '
      'read "{name:Name}", and whose node "{other:Name}" on the test model reads "{name2:Name}" with items '
      '"{items:Name}"')
def job_reads_current_and_all(context, agent, program, name, other, name2, items):
    the("agent node", agent, fi.AGENT)
    the("program node", program, fi.PROGRAM)
    the("node reading every item", other, ALL_READER)
    the("Dataset", name2, name)
    w = context.world
    fi.require(w)
    fi.reader_nodes(w, name)
    route = f"drome-test-route {other} {fi.programs.nonce()}"
    w.extra_nodes[other] = {"model": fi.MODEL, "tools": [],
                            "instructions": f"Call the tools you are asked to, then answer. ({route})"}
    w.routes[other] = {"match": route, "steps": [], "by": "request", "final": f"output of {other}"}
    w.dataset_inputs[other] = [name]
    w.dataset_items[(other, name)] = items
    fi.state(w)["route"] = route
    w.program(program, fi.listing_and_read(program, f"{name}/1"), image=fi.input_image())
    fi.run_reader_job(w, name, nodes_set=True)


def lines_of(w, node):
    """The lines of the first step request of `node` to the test model."""
    route = fi.state(w).get("route")
    got = fi.cx.step_requests(w.doubles[fi.MODEL].received())
    if node == ALL_READER:
        got = [e for e in got if route and route.encode() in fi.cx.raw(e)]
    else:
        got = [e for e in got if not (route and route.encode() in fi.cx.raw(e))]
    if not got:
        raise AssertionError(f"{fi.MODEL} received no request of {node}")
    return [line for m in fi.cx.messages(got[0])
            for line in str(fi.text_of(m.get("content")) or "").splitlines()]


def item_lines(lines, name, n):
    return [x for x in lines if x.startswith(f"drome: input from {name} item {n} ")
            or x == f"drome: input from {name} item {n}" or x.startswith(f"drome: input from {name} item {n},")]


@then('the request of "{node:Name}" carries input lines for items {a:d} and {b:d} of "{name:Name}" and none '
      'for item {c:d}')
def lines_two_not_one(context, node, a, b, name, c):
    w = context.world
    lines = lines_of(w, node)
    missing = [n for n in (a, b) if not item_lines(lines, name, n)]
    extra = item_lines(lines, name, c)
    assert not missing and not extra, (
        f"the request of {node} has no input line for items {missing} and lines {extra} for item {c}: "
        f"{[x for x in lines if x.startswith('drome: input')]}")


@then('the request of "{node:Name}" carries input lines for items {a:d}, {b:d} and {c:d} of "{name:Name}"')
def lines_three(context, node, a, b, c, name):
    w = context.world
    lines = lines_of(w, node)
    missing = [n for n in (a, b, c) if not item_lines(lines, name, n)]
    assert not missing, (f"the request of {node} has no input line for items {missing}: "
                         f"{[x for x in lines if x.startswith('drome: input')]}")


@then('"drome-input list" in "{node:Name}" names items {a:d} and {b:d} alone, and "drome-input read" of item '
      '{c:d} exits 1, naming it')
def program_list_and_read(context, node, a, b, c):
    the("program node", node, fi.PROGRAM)
    w = context.world
    listed, read = fi.listed_and_read(w, node)
    name = w.dataset_inputs[node][0]
    rows = [x.split("\t") for x in listed["out"].decode("utf-8", "replace").splitlines() if x.strip()]
    numbers = sorted(int(r[1]) for r in rows if len(r) >= 3 and r[0] == name and r[1].isdigit())
    problems = []
    if numbers != [a, b]:
        problems.append(f"drome-input list names the items {numbers} of {name}, not {a} and {b}: {rows}")
    if str(read["status"]) != "1":
        problems.append(f"drome-input read {name}/{c} exited {read['status']}, not 1")
    if f"{name}/{c}".encode() not in read["out"] + read["err"]:
        problems.append(f"drome-input read {name}/{c} does not name it: {read['err'][:200]!r}")
    no_problems(f"{node}'s commands", problems)


@then('the lineage of "{node:Name}" records reading items {a:d} and {b:d} of "{name:Name}" alone')
def lineage_items(context, node, a, b, name):
    the("program node", node, fi.PROGRAM)
    w = context.world
    items = fi.state(w).get("items") or {i.get("item"): i for i in fi.latest_items(w, name)}
    lineage = json.dumps(w.api.lineage(fi.ac.output_digest(w, node)))
    named = sorted(n for n, i in items.items() if i.get("digest") and i["digest"] in lineage)
    assert named == [a, b], f"the lineage of {node} names the items {named} of {name}, not {a} and {b} alone"


@then('the listing of the version of "{name:Name}" the job read gives items {a:d}, {b:d} and {c:d}')
def listing_all(context, name, a, b, c):
    w = context.world
    got = sorted(i.get("item") for i in fi.latest_items(w, name))
    assert got == [a, b, c], f"the listing of {name}'s version gives the items {got}, not {a}, {b} and {c}"
