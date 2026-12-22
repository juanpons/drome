# SPDX-License-Identifier: Apache-2.0
"""fixes-13 in area 5.22: a deleted Dataset stays among the objects, marked deleted (BS-671, FS-689),
and an object naming deleted bytes says so (BS-672, FS-690) (BEHAVIOUR-SPECS.md, 5.22; ARCHITECTURE.md,
"drome's API, for fixes-13").

- **The Background's `ds`** is area 5.22's (support/dataset_deletes.py); its object versions are
  counted by the World, `ds` declared once by the Background: "applied at versions 1 and 2" applies
  its declaration once more.
- **"Listing the objects with all"** is area 5.28's `objects` with `all` (support/listings.py),
  which BS-671 asks for since fixes-16.
- **Listing and reading the objects** is area 5.17's on each surface (support/objects.py): the CLI's
  `drome objects` and `drome object <kind> <name> [<version>]`, the MCP tools `objects` and
  `object`, and the API's `GET /v0/objects` and `GET /v0/objects/<kind>/<name>?version=<n>`, each
  as the owner.
- **"The time of the delete"** lies between the wall clock just before the delete was asked and just
  after it answered; a `deleted.at` is read as the log's times are (support/records.py, moment).
- **`m`** is a Model of `default` naming item 1's digest as its `weights`, with no endpoint; **`t`**
  a sandbox Tool whose `vm.disk` is item 2's digest. "Nothing but ds holds the bytes" is that the
  Background's items are texts of the scenario's own; item 1's bytes are kept before the delete,
  for "imports the bytes of item 1 into ds2", a Dataset of `default`, public and trusted.
"""
import copy
import json
import sys
import time
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import dataset_deletes as dd  # noqa: E402
from support import listings as ls  # noqa: E402
from support import objects as ob  # noqa: E402
from support import outside as oa  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import moment  # noqa: E402
from support.world import TRUSTED_SOURCE  # noqa: E402

OWNER = oa.OWNER
DEFAULT = "default"


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


def state(w):
    return w.proj.setdefault("deleted objects", {})


def surface_of(text):
    if not text.startswith("through "):
        raise AssertionError(f"{text!r} names no surface")
    return dd.surface_of(text[len("through "):])


def listing(w, surface):
    got = ob.list_objects(w, OWNER, surface)
    return ob.entries(w, got)


def read(w, surface, kind, name, version=None):
    if surface == "the API":
        path = f"/v0/objects/{quote(kind)}/{quote(name)}" + (f"?version={version}" if version else "")
        got = ob.api(w, OWNER, path)
    else:
        got = ob.read_object(w, OWNER, surface, kind, name, version)
    if got["refused"] or not isinstance(got["answer"], dict):
        raise AssertionError(f"{ob.not_built(w)}{surface} answered the read of {kind} {name}"
                             f"{' version ' + str(version) if version else ''}: {json.dumps(got['answer'])[:400]}")
    return got["answer"]


def at_problems(w, where, deleted):
    """Whether `deleted` is {"at"} at the time of the delete."""
    s = dd.state(w)
    if "asked at" not in s:
        return ["no delete was asked for before this step"]
    if not isinstance(deleted, dict) or "at" not in deleted:
        return [f"{where} is marked {deleted!r}, not deleted at a time"]
    try:
        at = moment(deleted["at"])
    except Exception:  # noqa: BLE001 - what drome gave is reported
        return [f"{where} is deleted at {deleted['at']!r}, not a time"]
    if not (s["asked at"] - 2 <= at <= s["answered at"] + 2):
        return [f"{where} is deleted at {deleted['at']!r}, not between {s['asked at']} and {s['answered at']}, "
                "when the delete was asked and answered"]
    return []


def entry(found, kind, name):
    """The entry of `kind` `name` in its project: a Dataset in default; a Model or a Tool in shared,
    where the harness declares them (World.placed), or in default before area 6.1."""
    projects = ("shared", DEFAULT) if kind in ("Model", "Tool") else (DEFAULT,)
    got = [e for e in found if isinstance(e, dict) and (e.get("kind"), e.get("name")) == (kind, name)
           and e.get("project") in projects]
    if len(got) != 1:
        raise AssertionError(f"the listing holds {len(got)} entries of {kind} {name}: {found[:20]}")
    return got[0]


# --- BS-671: a deleted Dataset stays listed and readable


@given('the Dataset "{name:Name}" has been applied at versions 1 and 2')
def applied_twice(context, name):
    w = context.world
    s = dd.state(w)
    if s.get("name") != name:
        raise AssertionError(f"the Background's Dataset is {s.get('name')}, not {name}")
    while w.dataset_versions.get(name, 0) < 2:
        w.apply([w.dataset_manifest(name)])


@then('listing the objects with all {surface} gives "{name:Name}" at version {v:d}, marked deleted at the time '
      'of the delete')
def listed_deleted(context, surface, name, v):
    """fixes-16 (FS-689 as amended, FS-840): a listing shows what is live, so the deleted Dataset is
    listed with `all` alone."""
    w = context.world
    found = ls.entries(ls.list_objects(w, OWNER, surface_of(surface), all_=True))
    dd.state(w)["listing"] = found
    e = entry(found, "Dataset", name)
    problems = [] if e.get("version") == v else [f"its version is {e.get('version')!r}, not {v}"]
    problems += at_problems(w, f"the entry of {name}", e.get("deleted"))
    no_problems(f"the listing {surface}", problems)


@then('reading "{name:Name}" at version {a:d} and at version {b:d} {surface} gives each marked deleted at that '
      'time')
@then('reading "{name:Name}" at version {a:d} and at version {b:d} {surface} still gives each marked deleted')
def read_deleted(context, name, a, b, surface):
    w = context.world
    problems = []
    for v in (a, b):
        doc = read(w, surface_of(surface), "Dataset", name, v)
        problems += at_problems(w, f"{name} version {v}", doc.get("deleted"))
    no_problems(f"the reads {surface}", problems)


@then('every other entry of the listing holds exactly "kind", "name", "project" and "version"')
def others_plain(context):
    w = context.world
    found = dd.state(w).get("listing")
    if found is None:
        raise AssertionError("the scenario listed no objects before this step")
    name = dd.state(w).get("name")
    others = [e for e in found if not (e.get("kind") == "Dataset" and e.get("name") == name)]
    bad = [e for e in others if sorted(e) != sorted(ob.FIELDS)]
    assert not bad, f"entries hold more or less than {ob.FIELDS}: {bad[:5]}"


@when('"{who:Name}" applies "{name:Name}" again')
def applies_again(context, who, name):
    w = context.world
    if who != OWNER:
        raise AssertionError(f"the step is about {OWNER}, not {who}")
    manifest = w.dataset_manifest(name)
    o = w.submit([manifest])[0]
    state(w)["applied again"] = o


@then('listing the objects {surface} gives "{name:Name}" at version {v:d}, not marked deleted')
def listed_not_deleted(context, surface, name, v):
    w = context.world
    e = entry(listing(w, surface_of(surface)), "Dataset", name)
    problems = [] if e.get("version") == v else [f"its version is {e.get('version')!r}, not {v}"]
    if "deleted" in e:
        problems.append(f"it is marked deleted: {e['deleted']!r}")
    no_problems(f"the listing {surface}", problems)


# --- BS-672: an object naming a deleted item


def item_digest(w, n):
    items = dd.state(w).get("items") or {}
    rec = items.get(n)
    if not rec or not rec.get("digest"):
        raise AssertionError(f"the Background's Dataset has no item {n}: {sorted(items)}")
    return rec["digest"]


@given('the Model "{model:Name}" names as its weights the item {n:d} of "{name:Name}"')
def model_weights(context, model, n, name):
    w = context.world
    d = item_digest(w, n)
    manifest = {"apiVersion": "drome/v0", "kind": "Model", "metadata": {"name": model, "version": 1},
                "spec": {"weights": d, "contextWindow": 32768, "price": {"inputPerMTok": 0, "outputPerMTok": 0}}}
    w.apply([w.placed(manifest)])
    state(w).setdefault("named", {})[model] = ("Model", "weights", d)


@given('the Tool "{tool:Name}" names as its VM disk the item {n:d} of "{name:Name}"')
def tool_disk(context, tool, n, name):
    w = context.world
    d = item_digest(w, n)
    spec = {"class": "sandbox", "vm": {"disk": d}}
    if "2.5" in w.areas_built():
        spec["source"] = dict(TRUSTED_SOURCE)
    w.apply([w.placed({"apiVersion": "drome/v0", "kind": "Tool", "metadata": {"name": tool, "version": 1},
                       "spec": spec})])
    state(w).setdefault("named", {})[tool] = ("Tool", "vm.disk", d)


@given('nothing but "{name:Name}" holds the bytes of those items')
def only_ds_holds(context, name):
    """The Background's items are texts of the scenario's own; item 1's bytes are kept for later."""
    w = context.world
    state(w)["item bytes"] = {n: w.api.artifact(item_digest(w, n)) for n in (1, 2)}


def deleted_problems(doc, field, digest, w, where):
    found = [x for x in doc.get("deleted") or [] if isinstance(x, dict) and x.get("field") == field]
    if not found:
        return [f"{where} answers deleted {doc.get('deleted')!r}, naming no field {field}"]
    problems = []
    if found[0].get("digest") != digest:
        problems.append(f"{where} names {found[0].get('digest')!r} under {field}, not {digest}")
    problems += at_problems(w, where, {"at": found[0].get("at")})
    return problems


@then('reading "{name:Name}" {surface} answers deleted, naming the field "{field:Name}", the digest of item '
      '{n:d} and the time of the delete')
def read_answers_deleted(context, name, surface, field, n):
    w = context.world
    kind, want_field, d = state(w)["named"][name]
    if field != want_field:
        raise AssertionError(f"{name} names its item under {want_field}, not {field}")
    doc = read(w, surface_of(surface), kind, name)
    no_problems(f"{kind} {name} {surface}", deleted_problems(doc, field, item_digest(w, n), w, name))


@then('listing the objects {surface} gives the entries of "{a:Name}" and "{b:Name}" with names-deleted true')
def listed_names_deleted(context, surface, a, b):
    w = context.world
    found = listing(w, surface_of(surface))
    problems = []
    for name in (a, b):
        kind = state(w)["named"][name][0]
        e = entry(found, kind, name)
        if e.get("names-deleted") is not True:
            problems.append(f"the entry of {name} is {e}")
    no_problems(f"the listing {surface}", problems)


@when('"{who:Name}" imports the bytes of item {n:d} into "{other:Name}"')
def imports_into_other(context, who, n, other):
    w = context.world
    if who != OWNER:
        raise AssertionError(f"the step is about {OWNER}, not {who}")
    data = (state(w).get("item bytes") or {}).get(n)
    if data is None:
        raise AssertionError(f"the bytes of item {n} were not kept before the delete")
    w.datasets[other] = copy.deepcopy(dd.PUBLIC)
    w.apply([w.dataset_manifest(other)])
    got = w.api.import_artifact(other, data)
    state(w)["imported"] = got


@then('reading "{name:Name}" {surface} answers no deleted, and its entry has no names-deleted')
def read_answers_not_deleted(context, name, surface):
    w = context.world
    kind = state(w)["named"][name][0]
    s = surface_of(surface)
    doc = read(w, s, kind, name)
    e = entry(listing(w, s), kind, name)
    problems = []
    if doc.get("deleted"):
        problems.append(f"it answers deleted {doc['deleted']!r}")
    if "names-deleted" in e:
        problems.append(f"its entry is {e}")
    no_problems(f"{kind} {name} {surface}", problems)


@then('reading "{name:Name}" {surface} still answers deleted')
def read_still_deleted(context, name, surface):
    w = context.world
    kind, field, d = state(w)["named"][name]
    doc = read(w, surface_of(surface), kind, name)
    found = [x for x in doc.get("deleted") or [] if isinstance(x, dict) and x.get("field") == field]
    assert found and found[0].get("digest") == d, f"{kind} {name} {surface} answers deleted {doc.get('deleted')!r}"
