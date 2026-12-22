# SPDX-License-Identifier: Apache-2.0
"""What a project holds, listed and read (BEHAVIOUR-SPECS.md, 5.17, BS-473 to BS-476; ARCHITECTURE.md,
"drome's API, from area 5.17"). How each surface is asked is in test/support/objects.py.

- **"The answer"** is what the last list or read answered, through the surface the step names.
- **"Holds "x" of "p""** is an entry naming x in p, of the kind the scenario registered it as;
  **"at version n"**, that entry's version, and no other entry of it. **"Nothing of "p""** is no
  entry whose project is p.
- **"The objects of "pa""** is what FS-515 lists for a member of `pa`: the answer holding `tm` and
  `c1` of `pa` (ARCHITECTURE.md, "For the test session").
- **"Equals the API's answer to the same list"** and **"the API's read of it"** are the API asked
  again, by the same user, with the same kind, name, version and project, through the client's
  `_json`; "equals" compares the parsed JSON.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import objects as ob  # noqa: E402
from support import types  # noqa: E402,F401

CHECK = "Check"
MODEL = "Model"


# --- what the projects hold


@given('"{project:Name}" holds the Model "{name:Name}" at versions {a:d} and {b:d} and the Check "{check:Name}"')
def holds_model_and_check(context, project, name, a, b, check):
    w = context.world
    ob.hold_model(w, project, name, (a, b))
    ob.hold_check(w, project, check)


@given('"{project:Name}" holds the Model "{name:Name}" at versions {a:d} and {b:d}')
def holds_model_versions(context, project, name, a, b):
    ob.hold_model(context.world, project, name, (a, b))


@given('"{project:Name}" holds the Model "{name:Name}"')
def holds_model(context, project, name):
    ob.hold_model(context.world, project, name)


# --- listing


def listing(context, who, surface, kind=None, project=None):
    w = context.world
    w.api  # noqa: B018 - drome is there, or the step fails as it does
    ob.list_objects(w, who, surface, kind=kind, project=project)


for _surface in ob.SURFACES:
    def _lists(context, who, surface=_surface):
        listing(context, who, surface)

    def _lists_kind(context, who, kind, surface=_surface):
        listing(context, who, surface, kind=kind)

    def _lists_project(context, who, project, surface=_surface):
        listing(context, who, surface, project=project)

    when(f'"{{who:Name}}" lists the objects through {_surface}')(_lists)
    when(f'"{{who:Name}}" lists the objects through {_surface}, naming no project')(_lists)
    when(f'"{{who:Name}}" lists the objects of the kind "{{kind:Name}}" through {_surface}')(_lists_kind)
    when(f'"{{who:Name}}" lists the objects through {_surface}, naming the kind "{{kind:Name}}"')(_lists_kind)
    when(f'"{{who:Name}}" lists the objects through {_surface}, naming the project "{{project:Name}}"')(
        _lists_project)


def listed(w):
    got = ob.last(w)
    return got, ob.entries(w, got)


def missing_entries(w, found, wanted):
    """Of `wanted`, [(name, project, version or None)], what the answer does not hold as the
    scenario registered it."""
    problems = []
    for name, project, version in wanted:
        kind = (CHECK if (name, project) == ("nonempty", ob.BUILT_IN) else ob.kind_of(w, project, name))
        got = ob.find(found, kind, name, project)
        if not got:
            problems.append(f"no entry of the {kind} {name} of {project}")
        elif len(got) > 1:
            problems.append(f"{len(got)} entries of the {kind} {name} of {project}: {got}")
        elif version is not None and got[0].get("version") != version:
            problems.append(f"the {kind} {name} of {project} at version {got[0].get('version')!r}, not {version}")
    return problems


@then('the answer holds "{m:Name}" at version {v:d} of "{pa:Name}", "{c:Name}" and "{k:Name}" of "{pa2:Name}", '
      '"{ms:Name}" of "{shared:Name}" and the Check "{built_in:Name}" of "{drome:Name}", and nothing of "{pb:Name}"')
def holds_all(context, m, v, pa, c, k, pa2, ms, shared, built_in, drome, pb):
    w = context.world
    got, found = listed(w)
    if (built_in, drome) != ("nonempty", ob.BUILT_IN):
        raise AssertionError(f"the step reads drome's built-in Check nonempty, not {built_in} of {drome}")
    problems = missing_entries(w, found, [(m, pa, v), (c, pa2, None), (k, pa2, None), (ms, shared, None),
                                          (built_in, drome, None)])
    other = [e for e in found if isinstance(e, dict) and e.get("project") == pb]
    if other:
        problems.append(f"entries of {pb}: {other}")
    assert not problems, (f"{got['surface']} answered {len(found)} entries, {[ob.key(e) for e in found]}: "
                          + "; ".join(problems))


@then('each entry holds exactly {fields}, ordered by kind, then name, then project')
def entries_exactly(context, fields):
    w = context.world
    want = [f.strip().strip('"') for f in fields.replace(" and ", ", ").split(",") if f.strip()]
    if sorted(want) != sorted(ob.FIELDS):
        raise AssertionError(f"the step reads the fields {', '.join(ob.FIELDS)}, not {want}")
    got, found = listed(w)
    problems = ob.entry_problems(found, want)
    assert not problems, f"{got['surface']}: " + "; ".join(problems)


@then("the answer equals the API's answer to the same list")
def equals_api_list(context):
    w = context.world
    got = ob.last(w)
    if got["op"] != "list":
        raise AssertionError("the scenario's last answer is a read, not a list")
    want = ob.same_through_api(w, got)
    assert got["answer"] == want["answer"] and got["refused"] == want["refused"], (
        f"{ob.not_built(w)}{got['surface']} answered {json.dumps(got['answer'])[:400]}, and the API "
        f"{json.dumps(want['answer'])[:400]}")


@then('every entry of the answer is a {kind:Name}')
def every_entry_is(context, kind):
    w = context.world
    got, found = listed(w)
    other = [ob.key(e) for e in found if not isinstance(e, dict) or e.get("kind") != kind]
    assert not other, f"{got['surface']} answered entries that are not a {kind}: {other}"


@then('the answer holds "{a:Name}" of "{pa:Name}" and "{b:Name}" of "{pb:Name}"')
def holds_two(context, a, pa, b, pb):
    w = context.world
    got, found = listed(w)
    problems = missing_entries(w, found, [(a, pa, None), (b, pb, None)])
    assert not problems, (f"{got['surface']} answered {[ob.key(e) for e in found]}: " + "; ".join(problems))


@then('the answer holds the objects of "{project:Name}"')
def holds_objects_of(context, project):
    w = context.world
    got, found = listed(w)
    held = sorted(n for (p, n) in ob.state(w)["held"] if p == project)
    if not held:
        raise AssertionError(f"the scenario put nothing in {project}")
    problems = missing_entries(w, found, [(n, project, None) for n in held])
    assert not problems, (f"{got['surface']} answered {[ob.key(e) for e in found]}: " + "; ".join(problems))


@then('the list is refused "{code:Name}", with no entry')
def list_refused(context, code):
    w = context.world
    got = ob.last(w)
    problems, text = ob.refusal_problems(got, code)
    assert not problems, (f"{ob.not_built(w)}{got['surface']} answered {text[:400]}; the scenario expects "
                          f"the list refused {code}, with no entry: " + "; ".join(problems))


# --- reading one object


def reading(context, who, kind, name, project, surface, version=None):
    w = context.world
    w.api  # noqa: B018
    ob.read_object(w, who, surface, kind, name, version=version, project=project)


for _surface in ("the CLI", "the MCP server"):
    def _reads(context, who, kind, name, project, surface=_surface):
        reading(context, who, kind, name, project, surface)

    def _reads_version(context, who, kind, name, project, version, surface=_surface):
        reading(context, who, kind, name, project, surface, version)

    when(f'"{{who:Name}}" reads the {{kind:Name}} "{{name:Name}}" in "{{project:Name}}" through {_surface}')(_reads)
    when(f'"{{who:Name}}" reads the {{kind:Name}} "{{name:Name}}" in "{{project:Name}}" at version {{version:d}} '
         f'through {_surface}')(_reads_version)


def equals_api_read(w):
    got = ob.last(w)
    if got["op"] != "read":
        raise AssertionError("the scenario's last answer is a list, not a read")
    want = ob.same_through_api(w, got)
    if want["refused"]:
        raise AssertionError(f"the API refused the read of the {got['kind']} {got['name']}: "
                             f"{json.dumps(want['answer'])[:300]}")
    assert not got["refused"] and got["answer"] == want["answer"], (
        f"{ob.not_built(w)}{got['surface']} answered {'a refusal' if got['refused'] else 'a success'}, "
        f"{json.dumps(got['answer'])[:400]}, and the API {json.dumps(want['answer'])[:400]}")
    return got


@then("the answer equals the API's read of it, naming version {v:d}")
def equals_api_read_version(context, v):
    w = context.world
    got = equals_api_read(w)
    version = got["answer"].get("version") if isinstance(got["answer"], dict) else None
    assert version == v, f"{got['surface']} read version {version!r} of {got['name']}, not {v}"


@then('the answer equals the API\'s read of it and does not contain the value of "{name:Name}"')
def equals_api_read_no_value(context, name):
    w = context.world
    got = equals_api_read(w)
    found = [t for t in got["texts"] + [json.dumps(got["answer"])] if t and any(
        e in t for e in ob.pj.encodings(w.values[name]))]
    assert not found, f"{got['surface']} wrote the value of {name}, in {len(found)} of its texts"


@then('the read is refused "{code:Name}"')
def read_refused(context, code):
    w = context.world
    got = ob.last(w)
    problems, text = ob.refusal_problems(got, code)
    assert not problems, (f"{ob.not_built(w)}{got['surface']} answered {text[:400]}; the scenario expects "
                          f"the read refused {code}: " + "; ".join(problems))
