# SPDX-License-Identifier: Apache-2.0
"""Datasets that grow (BEHAVIOUR-SPECS.md, 7.1; ARCHITECTURE.md, "drome's API, from area 7.1"): each
append is a new version of a Dataset's series, only a declared effect appends, an item is never
rewritten, an appended item keeps the labels of what made it, and a reader sees the version it was
admitted with.

`owner` is the tests' own user, who declares ds-history, imports its first item and submits every
job (support/datasets.py).

- **A step that needs this area fails as not implemented** until drome's build lists area 7.1.
- **"Version"** is a Dataset's series version: version 1 is ds-history with its one imported item,
  and each append makes the next ("A Dataset's versions").
- **"ap1 appends"** runs jap, whose program ap1 makes the appends the step says through
  `drome_append` and then hands over an output; each append must be answered settled, and the step
  waits until ap1 has ended.
- **"the first item"** is item 1, the one the Background imported; **"that item"** and **"the new
  version"** are what ap1's append added and made.
- **"every read of ds-history by jr"** is each `ready` entry of ds-history in jr's log and the
  `datasetVersions` of each of its nodes in `admitted`, as "For the test session" says, and every
  `read` record of jr names an item of that version only.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import datasets as ds  # noqa: E402
from support import erasure as er  # noqa: E402
from support import exports as ex  # noqa: E402
from support import registrations as rg  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import Log  # noqa: E402


def history(name):
    if name != ds.HISTORY:
        raise AssertionError(f"the scenario's Dataset is {ds.HISTORY}, not {name}")


def the_appender(node):
    if node != ds.APPENDER:
        raise AssertionError(f"the scenario's appender is {ds.APPENDER}, not {node}")


def entries(items):
    """A version's items as (item, digest) pairs, which is what a version is."""
    return [(i.get("item"), i.get("digest")) for i in items]


def added_by(w, before):
    """The items the newest version holds beyond version `before`: [(item, digest)]."""
    now = ds.dataset(w)["version"]
    old, new = entries(ds.version(w, before)), entries(ds.version(w, now))
    assert new[:len(old)] == old, (f"version {now} of {ds.HISTORY} holds {new}, which does not begin "
                                   f"with every item of version {before}, {old}")
    return new[len(old):]


# --- the Background


@given('the Dataset "{name:Name}" holds {n:d} item at version {v:d}')
def dataset_holds(context, name, n, v):
    w = context.world
    ds.require(w)
    history(name)
    if (n, v) != (1, 1):
        raise AssertionError(f"the step is about one item at version 1, not {n} at version {v}")
    ds.history(w)


@given('"{node:Name}" is an effect node declared to append to "{name:Name}"')
def declared_appender(context, node, name):
    w = context.world
    ds.require(w)
    the_appender(node)
    ds.declare_appender(w, name)


# --- BS-235: each append makes a new version, and the old ones stay


@when('"{node:Name}" appends {n:d} item and then {m:d} more')
def appends_then_more(context, node, n, m):
    w = context.world
    the_appender(node)
    plan = ds.appender(w)
    plan["appends"] = [[ds.content(f"item {k + 1} of append {a + 1}") for k in range(count)]
                       for a, count in enumerate((n, m))]
    ds.appended(w, 2)


@then('"{name:Name}" has versions {a:d} and {b:d}, with {x:d} and {y:d} items')
def has_versions(context, name, a, b, x, y):
    """Each append made the next version, holding every item of the one before and its own, each
    numbered on from the last and resolving to the text appended; the series ends at `b`."""
    w = context.world
    history(name)
    got = ds.at_version(w, b)
    numbers = ds.version_numbers(got)
    assert a in numbers and b in numbers, f"{name} has the versions {numbers}, not {a} and {b}"
    plan = ds.appender(w)
    first = ds.first(w)
    expected, before = [(1, first["digest"])], 1
    for v, count, items in ((a, x, plan["appends"][0]), (b, y, plan["appends"][1])):
        held = entries(ds.version(w, v))
        assert len(held) == count, f"version {v} of {name} holds {len(held)} items, not {count}: {held}"
        assert held[:len(expected)] == expected, (
            f"version {v} of {name} holds {held}, which does not begin with every item of version "
            f"{before}, {expected}")
        new = held[len(expected):]
        assert [i for i, _ in new] == list(range(len(expected) + 1, count + 1)), (
            f"the items version {v} added are numbered {[i for i, _ in new]}, not on from {len(expected)}")
        assert len(new) == len(items), (
            f"version {v} added {len(new)} items, and its append made {len(items)}")
        for (n, digest), entry in zip(new, items):
            ds.resolves(w, digest, entry["content"].encode(), f"item {n} of {name}")
        expected, before = held, v
    results = [r.get("version") if isinstance(r, dict) else r for r in ds.append_results(w)]
    assert results == [a, b], (f"the settlements of {ds.APPENDER}'s two appends name the versions "
                               f"{results}, not {a} and {b}")


@then('version {v:d} still resolves to its single item')
def still_resolves(context, v):
    w = context.world
    first = ds.first(w)
    held = entries(ds.version(w, v))
    assert held == [(1, first["digest"])], (
        f"version {v} of {ds.HISTORY} holds {held}, not its single item (1, {first['digest']})")
    ds.resolves(w, first["digest"], first["data"], f"item 1 of {ds.HISTORY}")


# --- BS-236: only a declared effect appends


@when('a derivation node tries to append to "{name:Name}"')
def derivation_tries(context, name):
    w = context.world
    history(name)
    ds.run(w, ds.trying_doc(w, "jdn", "dn", {}))
    ds.state(w)["tried"] = "jdn"


@when('an effect node that does not declare "{declared:Name}" tries to append to "{name:Name}"')
def undeclared_effect_tries(context, declared, name):
    w = context.world
    history(declared)
    history(name)
    ds.run(w, ds.trying_doc(w, "jen", "en", {"touches": "effect"}))
    ds.state(w)["tried"] = "jen"


@then('the append is refused')
def append_refused(context):
    w = context.world
    tried = ds.state(w).get("tried")
    if not tried:
        raise AssertionError("no node tried to append before this step")
    ds.assert_refused(w, tried, "append-not-declared")


@then('"{name:Name}" is still at version {v:d}')
def still_at_version(context, name, v):
    """Of ds-history, its series version (area 7.1); of the Skill sk-br, its newest version, with version 1
    as the owner declared it (area 7.2, support/registrations.py)."""
    w = context.world
    if name == rg.SKILL:
        rg.skill_at_version(w, v)
        if v == 1:
            rg.unchanged_v1(w)
        return
    history(name)
    ds.at_version(w, v)
    if v == 1:
        held = entries(ds.version(w, 1))
        first = ds.first(w)
        assert held == [(1, first["digest"])], (
            f"version 1 of {name} holds {held}, not its single item (1, {first['digest']})")


# --- BS-237: a correction is a new item, and the old one stays


@when('"{node:Name}" appends a correction of the first item')
def appends_correction(context, node):
    w = context.world
    the_appender(node)
    ds.state(w)["first-record"] = ds.item(w, 1)
    plan = ds.appender(w)
    plan["appends"] = [[ds.content("a correction of item 1", supersedes=1)]]
    ds.appended(w, 1)


@then('the new version holds both items')
def new_version_holds_both(context):
    w = context.world
    got = ds.at_version(w, 2)
    held = entries(ds.version(w, got["version"]))
    first = ds.first(w)
    assert len(held) == 2 and held[0] == (1, first["digest"]) and held[1][0] == 2, (
        f"version 2 of {ds.HISTORY} holds {held}, not item 1, {first['digest']}, and the correction, "
        "item 2")
    correction = ds.appender(w)["appends"][0][0]
    ds.resolves(w, held[1][1], correction["content"].encode(), f"item 2 of {ds.HISTORY}")


@then("the correction's record names the first item as superseded")
def correction_names_first(context):
    w = context.world
    rec = ds.item(w, 2)
    assert rec.get("supersedes") == 1, (
        f"the record of item 2 of {ds.HISTORY}, the correction, names {rec.get('supersedes')!r} as the "
        f"item it supersedes, not item 1: {rec}")


@then('the first item is unchanged')
def first_unchanged(context):
    """Item 1's record is what it was before the correction — its digest, its version, its labels,
    and no item it supersedes — and its bytes are those imported."""
    w = context.world
    before = ds.state(w).get("first-record")
    if before is None:
        raise AssertionError("the record of item 1 was not read before the correction")
    rec = ds.item(w, 1)
    first = ds.first(w)
    assert rec == before, f"the record of item 1 of {ds.HISTORY} was {before} and is now {rec}"
    assert rec.get("digest") == first["digest"] and rec.get("version") == 1 and rec.get("supersedes") is None, (
        f"the record of item 1 of {ds.HISTORY} is {rec}, not the item imported at version 1, "
        f"{first['digest']}, superseding nothing")
    ds.resolves(w, first["digest"], first["data"], f"item 1 of {ds.HISTORY}")


# --- BS-238: an appended item keeps the labels of what made it


@given('"{name:Name}" is declared public')
def declared_public(context, name):
    w = context.world
    history(name)
    ds.declare(w, name, ds.PUBLIC)


@given('the attempt of "{node:Name}" has read content private to "{principal:Name}"')
def read_private(context, node, principal):
    """ap1 declares as an input the Dataset ds-p-4711, private to the principal and trusted, with one
    item, and reads it before it appends."""
    w = context.world
    the_appender(node)
    if principal != "p-4711":
        raise AssertionError(f"the scenario's private content is p-4711's, not {principal}'s")
    er.dataset(w, ds.PRIVATE_DATASET, principal)
    ds.appender(w)["reads"].append(ds.PRIVATE_DATASET)


@when('"{node:Name}" appends an item')
def appends_an_item(context, node):
    w = context.world
    the_appender(node)
    before = ds.dataset(w)["version"]
    plan = ds.appender(w)
    plan["appends"] = [[ds.content("an item")]]
    ds.appended(w, 1)
    new = added_by(w, before)
    assert len(new) == 1, f"ap1's append of one item added {new} to {ds.HISTORY}"
    ds.state(w)["that"] = new[0]


def principals(conf):
    p = (conf or {}).get("principal")
    return sorted(p) if isinstance(p, list) else ([p] if p else [])


@then('that item is private to "{principal:Name}"')
def that_item_private(context, principal):
    """Its record's labels, and the labels drome holds of its digest, are private to the principal:
    what the attempt read, not ds-history's declared public."""
    w = context.world
    that = ds.state(w).get("that")
    if not that:
        raise AssertionError("no item was appended before this step")
    n, digest = that
    rec = ds.item(w, n)
    assert rec.get("digest") == digest, f"the record of item {n} names {rec.get('digest')}, not {digest}"
    for what, labels in ((f"the record of item {n}", rec.get("labels")), (f"labels({digest})", w.api.labels(digest))):
        conf = (labels or {}).get("confidentiality") if isinstance(labels, dict) else None
        assert (conf or {}).get("level") == "private" and principal in principals(conf), (
            f"{what} of {ds.HISTORY} gives the labels {labels!r}, not private to {principal}")


# --- BS-239: a reader sees the version it was admitted with


@given('a job "{job:Name}" reading "{name:Name}" has been admitted at version {v:d}')
def reader_admitted(context, job, name, v):
    w = context.world
    history(name)
    if (job, v) != (ds.READER_JOB, 1):
        raise AssertionError(f"the scenario's reader is {ds.READER_JOB}, admitted at version 1, not "
                             f"{job} at version {v}")
    ds.admit_reader(w)


@when('"{node:Name}" appends an item while "{job:Name}" runs')
def appends_while_reader_runs(context, node, job):
    """ap1 appends while r0 is held at its output, so that jr runs throughout and r1 is made ready
    only after the append; then r0 is let go, and both of jr's nodes end."""
    w = context.world
    the_appender(node)
    if job != ds.READER_JOB:
        raise AssertionError(f"the scenario's reader is {ds.READER_JOB}, not {job}")
    reader = ex.job_of(w, job)["job"]
    plan = ds.appender(w)
    plan["appends"] = [[ds.content("an item appended while jr runs")]]
    ds.appended(w, 1)
    ds.at_version(w, 2)
    early = ds.published_by(w, reader, ds.HELD)
    assert not early, (f"{ds.HELD} of {job} published before ap1's append had been made, so {job} was "
                       f"not held while it ran: {[r['body'] for r in early]}")
    ds.state(w)["after"] = added_by(w, 1)
    ds.release_reader(w)
    for n, info in ds.reader_ended(w).items():
        assert info.get("state") == "success" or info.get("outcome") == "success", (
            f"{n} of {job} ended {info!r}, not successfully")


@then('every read of "{name:Name}" by "{job:Name}" returns version {v:d}')
def every_read_returns(context, name, job, v):
    w = context.world
    history(name)
    reader = ex.job_of(w, job)["job"]
    log = Log(w.api.view(job=reader, show="log")["records"])
    held = [d for _, d in entries(ds.version(w, v))]
    later = [d for _, d in ds.state(w).get("after") or []]
    problems = []
    admitted = log.kind("admitted")
    if not admitted:
        problems.append(f"the log of {job} holds no admitted record")
    else:
        nodes = {n.get("name"): n for n in admitted[0]["body"].get("nodes") or []}
        for node in (ds.RESULT, ds.HELD):
            got = (nodes.get(node) or {}).get("datasetVersions")
            if got != {name: v}:
                problems.append(f"{node} is admitted with the datasetVersions {got!r}, not {{{name!r}: {v}}}")
    for node in (ds.RESULT, ds.HELD):
        ready = log.kind("ready", node=node)
        if not ready:
            problems.append(f"the log of {job} holds no ready record of {node}")
        for r in ready:
            mine = [e for e in r["body"].get("inputs") or [] if isinstance(e, dict) and e.get("dataset") == name]
            if [e.get("artifact") for e in mine] != held or any(e.get("version") != v for e in mine):
                problems.append(f"the ready record of {node} gives {name} as {mine}, not the items of "
                                f"version {v}, {held}, each of version {v}")
    reads = [r["body"] for r in log.kind("read") if r["body"].get("artifact") in later]
    if reads:
        problems.append(f"{job} read the items appended after version {v}: {reads}")
    assert not problems, "; ".join(problems)


# --- BS-240: an append delivered twice adds its items once


@when('one append by "{node:Name}" is delivered twice with the same call id')
def delivered_twice(context, node):
    """ap1 appends two items, once; then the seam redeliver hands that settled call to drome again,
    under the same call id ("The redelivery seam")."""
    w = context.world
    the_appender(node)
    plan = ds.appender(w)
    plan["appends"] = [[ds.content("item 1 of the append"), ds.content("item 2 of the append")]]
    ds.appended(w, 1)
    ds.redeliver(w)


@then('"{name:Name}" is at version {v:d}, holding the appended items once')
def holding_once(context, name, v):
    """One version made, holding the first item and each appended item once; the redelivery answered
    that version, and drome recorded nothing of it."""
    w = context.world
    history(name)
    ds.at_version(w, v)
    first = ds.first(w)
    held = entries(ds.version(w, v))
    items = ds.appender(w)["appends"][0]
    assert len(held) == 1 + len(items) and held[0] == (1, first["digest"]), (
        f"version {v} of {name} holds {held}, not item 1 and the {len(items)} items appended, once each")
    for (n, digest), entry in zip(held[1:], items):
        ds.resolves(w, digest, entry["content"].encode(), f"item {n} of {name}")
    again = ds.state(w)["again"]
    first_result = ds.append_results(w)[0]
    assert isinstance(again["answer"], dict) and again["answer"].get("version") == v, (
        f"redeliver answered {again['answer']!r}, not the version the append made, {v}")
    if isinstance(first_result, dict):
        assert again["answer"] == first_result, (
            f"redeliver answered {again['answer']!r}, and the append's settlement result was {first_result!r}")
    assert again["after"] == again["before"], (
        f"the job log of {ds.APPEND_JOB} holds {again['after']} records of the call {again['call']} after the "
        f"redelivery, and held {again['before']} before: the seam appends no record")


@then('no node of "{job:Name}" is recorded "{state:Name}"')
def no_node_recorded(context, job, state):
    if state != "stale":
        raise AssertionError(f"a node is recorded stale by a record of its own; {state!r} is not")
    w = context.world
    reader = ex.job_of(w, job)["job"]
    recs = [r["body"] for r in Log(w.api.view(job=reader, show="log")["records"]).kind("stale")]
    nodes = (w.api.view(job=reader, show="state") or {}).get("nodes") or {}
    stale = {n: (info or {}).get("state") for n, info in nodes.items() if (info or {}).get("state") == "stale"}
    assert not recs and not stale, f"{job} has the stale records {recs}, and the stale nodes {stale}"


# --- fixes-7 (BS-467): a Dataset a refused job would append to


@given('the Dataset "{name:Name}" is registered')
def dataset_registered(context, name):
    """Registered with no labels and no item: nothing is appended to it, since the job that names
    it is refused at admission."""
    w = context.world
    w.api  # noqa: B018 - drome must be there before anything is set up for it
    w.datasets[name] = None
    w.apply([w.dataset_manifest(name)])
