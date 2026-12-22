# SPDX-License-Identifier: Apache-2.0
"""The owner's approval from the CLI and MCP (BEHAVIOUR-SPECS.md, 5.9; ARCHITECTURE.md, "drome's API,
from area 5.9"): the owner approves what comes from outside the trust boundary through either
surface, only the owner may, an approval naming no version binds to the latest and one naming no
project is for the caller's only one, and the approvals read the same from both. How the steps
reach each surface, and as whom, is in test/support/outside.py.

- **The Background** marks the tool "to" and the test model "tm" as from outside, area 6.2's steps
  (test/steps/exports.py): both are the owner's, in `shared`.
- **"Approves … for pa"** names the version registered; "naming no version" leaves it out, and
  "naming no project" the project.
- **A job in `pa`** is the owner's: a program granted the tool, or an agent on the model, as area
  6.2 builds them (support/exports.py). It is admitted, or refused `outside-not-approved`, naming
  the object and the project; "at version 1" grants `to@1`.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import exports as ex  # noqa: E402
from support import outside as oa  # noqa: E402
from support import programs, types  # noqa: E402,F401
from support import projects as pj  # noqa: E402
from support import views as vw  # noqa: E402

NODE = "n1"


def owner_only(who):
    if who != oa.OWNER:
        raise AssertionError(f"the step is about {oa.OWNER}, not {who}")


def project_of(project):
    if project not in (ex.PA, ex.PB):
        raise AssertionError(f"the scenario has no project {project}: {ex.PA}, {ex.PB}")


def asked(w):
    got = oa.state(w)["asked"]
    if not got:
        raise AssertionError("the scenario asked for no approval")
    return got[-1]


def approve(context, who, kind, name, surface, project, named_version=True):
    """`who` approves the outside object through `surface`: what drome recorded before is kept, for
    "nothing is recorded", and what the surface answered."""
    w = context.world
    o = ex.outside(w, name)
    if kind != o["kind"]:
        raise AssertionError(f"{name} is a {o['kind']}, not a {kind}")
    if project is not None:
        project_of(project)
    if who != oa.OWNER:
        oa.ensure_projects(w, member=who)
    elif project is not None:
        oa.ensure_projects(w)
    before = oa.recorded(w)
    version = o["version"] if named_version else None
    got = oa.approve(w, who, surface, kind, name, version, project)
    oa.state(w)["asked"].append(dict(got, who=who, kind=kind, name=name, version=o["version"],
                                     project=project, before=before))


# --- the approvals asked for


@when('"{who:Name}" approves the {kind:Name} "{name:Name}" for "{project:Name}" through the CLI')
def approves_cli(context, who, kind, name, project):
    approve(context, who, kind, name, "the CLI", project)


@when('"{who:Name}" approves the {kind:Name} "{name:Name}" for "{project:Name}" through the MCP server')
def approves_mcp(context, who, kind, name, project):
    approve(context, who, kind, name, "the MCP server", project)


@when('"{who:Name}" approves the {kind:Name} "{name:Name}" for "{project:Name}" through the CLI, '
      'naming no version')
def approves_cli_no_version(context, who, kind, name, project):
    approve(context, who, kind, name, "the CLI", project, named_version=False)


@when('"{who:Name}" approves the {kind:Name} "{name:Name}" through the MCP server, naming no project')
def approves_mcp_no_project(context, who, kind, name):
    approve(context, who, kind, name, "the MCP server", None)


@then('the approval record of "{name:Name}" names "{who:Name}"')
def record_names(context, name, who):
    """approvals() holds the record of what was asked, naming the owner as `by`; the surface
    answered that record."""
    w = context.world
    owner_only(who)
    a = asked(w)
    if a["name"] != name:
        raise AssertionError(f"the scenario asked for the approval of {a['name']}, not {name}")
    if a["refused"]:
        raise AssertionError(f"{oa.not_built(w)}{a['surface']} refused the approval of {name}: "
                             f"{a['answer']!r}")
    got = [r for r in oa.recorded(w) if oa.key(r) == (a["kind"], name, a["version"], a["project"])]
    assert got, (f"approvals() lists no approval of {a['kind']} {name} version {a['version']} "
                 f"for {a['project']}: {oa.recorded(w)!r}")
    assert got[-1].get("by") == w.me(), (
        f"the approval of {name} names {got[-1].get('by')!r}, not the owner {w.me()}")
    answered = a["answer"]
    assert isinstance(answered, dict) and oa.key(answered) == oa.key(got[-1]), (
        f"{a['surface']} answered {answered!r}, not the record {got[-1]!r}")


@then('the approval is refused "{code:Name}", and nothing is recorded')
def refused_nothing_recorded(context, code):
    w = context.world
    a = asked(w)
    text = json.dumps(a["answer"], ensure_ascii=False)
    assert a["refused"] and code in text, (
        f"{oa.not_built(w)}{a['surface']} answered the approval asked by {a['who']} "
        f"{'as a refusal' if a['refused'] else 'as a success'}, {a['answer']!r}; the scenario expects "
        f"it refused {code}")
    after = oa.recorded(w)
    assert oa.comparable(after) == oa.comparable(a["before"]), (
        f"approvals() listed {a['before']!r} before the approval was asked for, and {after!r} "
        "after it was refused")


@then('the approval is recorded for "{project:Name}"')
def recorded_for(context, project):
    w = context.world
    a = asked(w)
    if a["refused"]:
        raise AssertionError(f"{oa.not_built(w)}{a['surface']} refused the approval of {a['name']} "
                             f"naming no project: {a['answer']!r}")
    answered = a["answer"]
    assert isinstance(answered, dict) and answered.get("project") == project, (
        f"{a['surface']} answered the record {answered!r}, not one for {project}")
    want = (a["kind"], a["name"], a["version"], project)
    assert any(oa.key(r) == want for r in oa.recorded(w)), (
        f"approvals() lists no approval {want}: {oa.recorded(w)!r}")


@then('the answer names version {n:d} of "{name:Name}" and its digest')
def answer_names_version(context, n, name):
    """In area 5.12 (BS-436), a Schedule's approval through a surface (support/views.py)."""
    w = context.world
    if vw.in_areas(context):
        vw.assert_approval_answer(w, n, name)
        return
    a = asked(w)
    if a["refused"]:
        raise AssertionError(f"{oa.not_built(w)}{a['surface']} refused the approval of {name}: "
                             f"{a['answer']!r}")
    answered = a["answer"] if isinstance(a["answer"], dict) else {}
    problems = []
    if (answered.get("name"), answered.get("version")) != (name, n):
        problems.append(f"it names {answered.get('name')!r} version {answered.get('version')!r}, not "
                        f"{name} version {n}")
    if not oa.is_digest(answered.get("digest")):
        problems.append(f"its digest is {answered.get('digest')!r}, not a SHA-256 in hex")
    held = [r for r in oa.recorded(w) if oa.key(r) == (a["kind"], name, n, a["project"])]
    if not held:
        problems.append(f"approvals() lists no approval of version {n} for {a['project']}")
    elif held[-1].get("digest") != answered.get("digest"):
        problems.append(f"approvals() records the digest {held[-1].get('digest')!r}")
    assert not problems, f"{a['surface']} answered {answered!r}: " + "; ".join(problems)


# --- what was approved before


@given('"{owner:Name}" has published version {n:d} of "{name:Name}"')
def published_version(context, owner, n, name):
    """The outside tool registered again by the owner, keeping its mark, until it is at version n."""
    w = context.world
    owner_only(owner)
    o = ex.outside(w, name)
    if o["kind"] != "Tool" or o["version"] >= n:
        raise AssertionError(f"{name} is the {o['kind']} at version {o['version']}; the step publishes "
                             f"a later version {n} of a Tool")
    while ex.outside(w, name)["version"] < n:
        w.register_tool(name)


@given('"{owner:Name}" has approved the Tool "{tool:Name}" for "{pa:Name}" and the Model "{model:Name}" '
       'for "{pb:Name}"')
def approved_both(context, owner, tool, pa, model, pb):
    """Through the library, as area 6.2 approves: each version registered, for its project."""
    w = context.world
    owner_only(owner)
    project_of(pa)
    project_of(pb)
    oa.ensure_projects(w)
    for kind, name, project in (("Tool", tool, pa), ("Model", model, pb)):
        o = ex.outside(w, name)
        if o["kind"] != kind:
            raise AssertionError(f"{name} is a {o['kind']}, not a {kind}")
        try:
            w.api.approve(kind, name, o["version"], project)
        except w.api.drome.Refused as e:
            raise AssertionError(f"the approval of {name} for {project} was refused: {e.error} "
                                 f"{e.reasons!r}") from None


@given('"{owner:Name}" is a member of "{project:Name}" alone')
def member_alone(context, owner, project):
    """A drome with no declared Project, where `default` is implicit (area 6.1); or, in area 5.17,
    `member-1` a member of `pa` alone, as area 5.9's steps make it (support/outside.py), with
    `default` declared with the owner alone: while `default` is undeclared, every caller in the group
    `drome` is a member of it (area 6.1), and member-1 is one."""
    w = context.world
    if owner == oa.MEMBER:
        if project != ex.PA:
            raise AssertionError(f"the step makes {oa.MEMBER} a member of {ex.PA}, not of {project}")
        pj.require(w)
        oa.ensure_projects(w, member=owner)
        if oa.DEFAULT not in w.project_specs:
            got = pj.set_project(w, oa.DEFAULT)
            if got is not None and got.get("outcome") != "registered":
                raise AssertionError(f"drome answered the project {oa.DEFAULT} {got.get('outcome')!r}, "
                                     f"with the reasons {got.get('reasons')!r}")
        return
    owner_only(owner)
    if project != oa.DEFAULT:
        raise AssertionError(f"the step is about the implicit project {oa.DEFAULT}, not {project}")
    pj.require(w)
    if w.project_specs or w.project_declared:
        raise AssertionError(f"the scenario declared the Projects {sorted(w.project_declared)}")


@given('"{owner:Name}" is a member of "{a:Name}", "{b:Name}" and "{c:Name}"')
def member_of_three(context, owner, a, b, c):
    """Area 6.1's set-up: `pa` and `pb` declared, beside `default`."""
    w = context.world
    owner_only(owner)
    if (a, b, c) != (oa.DEFAULT, ex.PA, ex.PB):
        raise AssertionError(f"the step is about {oa.DEFAULT}, {ex.PA} and {ex.PB}, not {a}, {b} and {c}")
    oa.ensure_projects(w)


# --- the approvals read


@when('the approvals are read through the CLI and through the MCP server')
def read_both(context):
    w = context.world
    oa.state(w)["read"] = {s: oa.read_approvals(w, s) for s in oa.SURFACES}


@then('both answers list the same {n:d} approvals, each naming its kind, name, version, digest and '
      'project')
def both_list(context, n):
    w = context.world
    got = oa.state(w).get("read")
    if got is None:
        raise AssertionError("the scenario read no approvals")
    problems = []
    for surface, records in got.items():
        if len(records) != n:
            problems.append(f"{surface} lists {len(records)} approvals, not {n}: {records!r}")
        for r in records:
            problems += [f"{surface}'s approval {r!r}: {p}" for p in oa.record_problems(r)]
    cli, mcp = (oa.comparable(got[s]) for s in oa.SURFACES)
    if cli != mcp:
        problems.append(f"the CLI lists {cli}, and the MCP server {mcp}")
    held = oa.comparable(oa.recorded(w))
    if cli != held:
        problems.append(f"the CLI lists {cli}, and approvals() {held}")
    assert not problems, "; ".join(problems)


# --- the jobs that use what was approved


def job(context, project, spec, what):
    w = context.world
    project_of(project)
    oa.ensure_projects(w)
    s = oa.state(w)
    s["jobs"] += 1
    doc = ex.job_doc(w, f"j59-{s['jobs']}", project, [(NODE, spec)])
    return ex.submit(w, doc), what


def rejected(answer, what, name, project):
    pj.refused_with(answer, what, "outside-not-approved", name, project)


@then('a job in "{project:Name}" granting "{tool:Name}" is admitted')
def granting_admitted(context, project, tool):
    w = context.world
    got, what = job(context, project, ex.program(w, programs.done(), [tool]), f"the job granting {tool}")
    ex.admitted(got, what)


@then('a job in "{project:Name}" granting "{tool:Name}" is rejected')
def granting_rejected(context, project, tool):
    w = context.world
    got, what = job(context, project, ex.program(w, programs.done(), [tool]), f"the job granting {tool}")
    rejected(got, what, tool, project)


@then('a job in "{project:Name}" granting "{tool:Name}" at version {n:d} is rejected')
def granting_version_rejected(context, project, tool, n):
    w = context.world
    got, what = job(context, project, ex.program(w, programs.done(), [f"{tool}@{n}"]),
                    f"the job granting {tool}@{n}")
    rejected(got, what, tool, project)


@then('a job in "{project:Name}" with a node on "{model:Name}" is admitted')
def model_admitted(context, project, model):
    got, what = job(context, project, ex.agent(model), f"the job with a node on {model}")
    ex.admitted(got, what)
