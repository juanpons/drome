# SPDX-License-Identifier: Apache-2.0
"""The three layers of a job's policy (BEHAVIOUR-SPECS.md, 6.1, BS-955 to BS-961; ARCHITECTURE.md,
"The trust boundary and the session's surface, for batch fixes-20"): the owner's policy is the
Policy `owner` of `shared`, in force with no restart and named by no option of `drome serve`; a
project's policy places nothing the owner's does not; a job is held to the placement of every
layer, at admission, where drome chooses its model and at the fences; and its admission and its
attempts name every layer.

What each wording stands for is in support/trust_layers.py. BS-959 and BS-960 reuse area 2.5's
steps for what a node reads, declares and is granted (test/steps/labels.py), over area 2.5's
Background, which their first Given sets up (trust_layers.background()).

- **"drome not restarted between them"** is drome's process, the same before the first declaration
  and after the last.
- **"drome serve" started with an option** is the scenario's drome, stopped and started over its
  own state with the option added, the Policy `owner` of `shared` registered first, so that a
  drome that still takes the option has the policy it names. What it prints, and its status if it
  exits within START_EXIT seconds, are kept; a drome still serving then is stopped, and the
  scenario's drome is started again as it was.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import policies, reaper, types  # noqa: E402,F401
from support import projects as pj  # noqa: E402
from support import trust_layers as tl  # noqa: E402
from support.records import Log  # noqa: E402

START_EXIT = 30.0  # how long a drome started with an option it should refuse is given to exit


def project_of(project):
    if project not in ("pa", "pb"):
        raise AssertionError(f"the scenario has no project {project}")


def the_owner(user):
    if user != pj.OWNER:
        raise AssertionError(f"the step is about {pj.OWNER}, not {user}")


def owner_policy_named(name, project):
    if (name, project) != (pj.OWNER_POLICY, pj.SHARED):
        raise AssertionError(f"the owner's policy is the Policy {pj.OWNER_POLICY} of {pj.SHARED}, "
                             f"not {name} of {project}")


# --- BS-955: the owner's policy is the Policy "owner" of "shared", in force with no restart


@given('no Policy "{name:Name}" is registered in "{project:Name}"')
def no_policy_registered(context, name, project):
    w = context.world
    pj.require(w)
    owner_policy_named(name, project)
    assert policies.unregistered(w, name), f"drome holds a Policy {name} before the scenario applied one"


@when('"{user:Name}" declares a policy for "{a:Name}" allowing a width of {n:d}, applies the Policy '
      '"{name:Name}" in "{project:Name}" allowing a width of at most {m:d}, and declares a policy for '
      '"{b:Name}" allowing a width of {k:d}, drome not restarted between them')
def declares_applies_declares(context, user, a, n, name, project, m, b, k):
    w = context.world
    the_owner(user)
    project_of(a), project_of(b)
    owner_policy_named(name, project)
    pj.require(w)
    w.api  # noqa: B018 - drome is up before its process is noted
    before = w.drome.proc.pid if w.drome.proc else None
    first = tl.project_policy(w, a, {"maxWidth": n})
    pj.owner_policy(w, {"maxWidth": m})
    second = tl.project_policy(w, b, {"maxWidth": k})
    after = w.drome.proc.pid if w.drome.alive() else None
    if before is None or after != before:
        raise AssertionError(f"drome was started again while the policies were declared: its process "
                             f"was {before} and is {after}")
    w.proj["widths"] = {a: first, b: second, "owner": m}


def width_policy(w, project):
    got = (w.proj.get("widths") or {}).get(project)
    if got is None:
        raise AssertionError(f"the scenario declared no policy for {project}")
    return got


@then('the policy for "{project:Name}" is admitted')
def policy_for_admitted(context, project):
    w = context.world
    problems = tl.admission_problems(w, width_policy(w, project))
    assert not problems, "; ".join(problems) + ("; the scenario expects it admitted, declared before "
                                               "the owner's policy was applied")


@then('the policy for "{project:Name}" is rejected, the reason naming the width')
def policy_for_rejected_width(context, project):
    w = context.world
    p = width_policy(w, project)
    answer = tl.refused(w, p)
    pj.refused_with(answer, f"the policy {p['name']}, wider than the owner's {w.proj['widths']['owner']}",
                    "width")


# --- BS-956: drome serve takes no option naming the owner's policy


@when('"drome serve" is started with "{option:Name}"')
def serve_started_with(context, option):
    w = context.world
    pj.require(w)
    pj.owner_policy(w, {})
    w.drome.stop()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    out = w.tmp / f"serve-{int(time.time() * 1000)}.out"
    command = w.drome.command() + option.split()
    with open(out, "wb") as f:
        proc = reaper.popen(command, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            env=dict(os.environ, **w.drome.env) if w.drome.env else None)
        try:
            status = proc.wait(START_EXIT)
        except subprocess.TimeoutExpired:
            status = None
        if status is None:
            reaper.stop(proc, 10)
    said = out.read_text(encoding="utf-8", errors="replace")
    pj.state(w)["serve"] = {"command": " ".join(command), "status": status, "said": said}
    policies.restart(w)


@then('it exits with a status that is not {n:d}, naming "{what:Name}"')
def exits_not_naming(context, n, what):
    got = pj.state(context.world).get("serve")
    if got is None:
        raise AssertionError("the scenario started no drome serve of its own")
    problems = []
    if got["status"] is None:
        problems.append(f"it was still serving after {START_EXIT:.0f} s")
    elif got["status"] == n:
        problems.append(f"it exits {n}")
    if what not in got["said"]:
        problems.append(f"what it prints does not name {what}")
    assert not problems, (f"{got['command']}: " + "; ".join(problems) +
                          f"; it printed: {got['said'][-1500:]!r}")


# --- BS-957: a project's policy places nothing the owner's does not


@given('the owner\'s policy places private content on the models "{a:Name}" and "{b:Name}" alone')
def owner_places_two(context, a, b):
    w = context.world
    pj.require(w)
    tl.models(w, a, b)
    pj.owner_policy(w, {"placement": tl.placing(models=[a, b])})


@given('the owner\'s policy places private content on the model "{m:Name}" alone')
def owner_places_one(context, m):
    w = context.world
    pj.require(w)
    tl.models(w, m)
    pj.owner_policy(w, {"placement": tl.placing(models=[m])})


def declares_placing(w, user, project, placement):
    the_owner(user)
    project_of(project)
    spec = {"placement": placement} if placement is not None else {}
    w.proj["policy"] = tl.project_policy(w, project, spec)


@when('"{user:Name}" declares a policy for "{project:Name}" placing private content on the model '
      '"{m:Name}" alone')
def declares_placing_one(context, user, project, m):
    w = context.world
    tl.models(w, m)
    declares_placing(w, user, project, tl.placing(models=[m]))


@when('"{user:Name}" declares a policy for "{project:Name}" placing private content on the models '
      '"{a:Name}" and "{b:Name}"')
def declares_placing_two(context, user, project, a, b):
    w = context.world
    tl.models(w, a, b)
    declares_placing(w, user, project, tl.placing(models=[a, b]))


@when('"{user:Name}" declares a policy for "{project:Name}" with no placement')
def declares_no_placement(context, user, project):
    declares_placing(context.world, user, project, None)


def that_policy(w):
    got = w.proj.get("policy")
    if got is None:
        raise AssertionError("the scenario declared no policy for a project")
    return got


@then('that policy is admitted')
def that_policy_admitted(context):
    w = context.world
    problems = tl.admission_problems(w, that_policy(w))
    assert not problems, "; ".join(problems) + "; the scenario expects it admitted"


@then('that policy is rejected, the reason naming "{token:Name}"')
def that_policy_rejected_naming(context, token):
    w = context.world
    p = that_policy(w)
    pj.refused_with(tl.refused(w, p), f"the policy {p['name']}", token)


# --- BS-958: a job is held to the placement of every layer


@given('the policy of "{project:Name}" places private content on the model "{m:Name}" alone')
def project_places_one(context, project, m):
    w = context.world
    project_of(project)
    tl.models(w, m)
    tl.project_policy_held(w, project, {"placement": tl.placing(models=[m])})


@when('a job of "{project:Name}" naming the Policy "{policy:Name}", which has no placement, whose node '
      'declares the model "{model:Name}" and an input private to "{principal:Name}", is submitted')
def job_naming_loose(context, project, policy, model, principal):
    w = context.world
    project_of(project)
    pj.require(w)
    tl.policy_in(w, project, policy, {})
    tl.submit_placed(w, project, model, principal, policy=policy)


@when('a job of "{project:Name}" naming no policy, whose node declares the model "{model:Name}" and '
      'an input private to "{principal:Name}", is submitted')
def job_naming_no_policy(context, project, model, principal):
    w = context.world
    project_of(project)
    tl.submit_placed(w, project, model, principal)


@then('it is rejected before any attempt, the reason naming the Policy "{name:Name}"')
def rejected_naming_policy(context, name):
    w = context.world
    if name != pj.OWNER_POLICY:
        raise AssertionError(f"the step is about the owner's policy, {pj.OWNER_POLICY}, not {name}")
    tl.rejected_naming(w, w.answer[-1], tl.owner_layer(w), f"the Policy {name}")


@then('it is rejected before any attempt, the reason naming the policy of "{project:Name}"')
def rejected_naming_project_policy(context, project):
    w = context.world
    tl.rejected_naming(w, w.answer[-1], tl.project_layer(w, project), f"the policy of {project}")


# --- BS-959: a tool the project's policy does not place is not called


@given('the policy of "{project:Name}" places private content on the tool "{tool:Name}" alone, and '
       'the job of "{node:Name}", of "{same:Name}", names the Policy "{policy:Name}", which has no '
       'placement')
def project_places_tool(context, project, tool, node, same, policy):
    w = context.world
    project_of(project)
    if same != project or node != "n1" or policy != tl.LOOSE:
        raise AssertionError(f"the step is about the job of n1, of {project}, naming {tl.LOOSE}")
    pj.require(w)
    tl.ensure_project(w, project)
    w.add_tool(tool, "reads")
    tl.project_policy_held(w, project, {"placement": tl.placing(tools=[tool])})
    tl.background(w, project)


@then('the refusal names the policy of "{project:Name}"')
def refusal_names_project_policy(context, project):
    """The `refused` record the tool fence wrote for an attempt of n1 (ARCHITECTURE.md, "Placement":
    `attempt`, `fence`, `what`, `labels`; "A refusal names its layer": its reason) has the fence
    `tool`, `what` naming probe-remote, and a `reason` naming the project's policy as
    `<name>@<version>`."""
    w = context.world
    layer = tl.named(tl.project_layer(w, project))
    tool = "probe-remote"  # the tool BS-959 grants n1, at a public endpoint (steps/labels.py)
    log = w.log()
    attempts = [a.get("attempt") for a in log.attempts_of(w.node_name)]
    records = [r["body"] for r in log.kind("refused") if r["body"].get("attempt") in attempts]
    assert records, f"the job log holds no refused record of an attempt of {w.node_name}"
    at_tool = [b for b in records if b.get("fence") == "tool" and tool in str(b.get("what") or "")]
    assert at_tool, (f"no refused record of {w.node_name} has the fence tool and names {tool} as what "
                     f"it would have reached: {records}")
    reasons = [b.get("reason") for b in at_tool]
    assert any(isinstance(r, str) and tl.names_policy(r, layer.rsplit("@", 1)[0]) and layer in r
               for r in reasons), (
        f"the refused record of {w.node_name} at the tool fence gives the reasons {reasons!r}, none "
        f"naming {layer}, the policy of {project}: {at_tool}")


# --- BS-960: no attempt starts on a model the owner's policy does not place


@given('the owner\'s policy places private content on the model "{m:Name}" alone, and the job of '
       '"{node:Name}" names the Policy "{policy:Name}", which has no placement')
def owner_places_and_loose(context, m, node, policy):
    w = context.world
    if node != "n1" or policy != tl.LOOSE:
        raise AssertionError(f"the step is about the job of n1 naming {tl.LOOSE}")
    pj.require(w)
    tl.background(w, None)
    pj.owner_policy(w, {"placement": tl.placing(models=[m])})


# --- BS-961: a job's admission and its attempts name every layer


@given('the Policy "{owner:Name}" in "{shared:Name}" is at version {v:d}, "{project:Name}" has the '
       'policy "{boundary:Name}" at version {pv:d}, and the Policy "{loose:Name}" is registered in '
       '"{same:Name}" at version {lv:d}')
def three_layers(context, owner, shared, v, project, boundary, pv, loose, same, lv):
    w = context.world
    pj.require(w)
    owner_policy_named(owner, shared)
    project_of(project)
    if same != project or (v, pv, lv) != (1, 1, 1):
        raise AssertionError("the step is about version 1 of each, the job's Policy in the project's")
    got = pj.owner_policy(w, {})
    assert got == v, f"the scenario registered version {got} of {owner}, not {v}"
    tl.project_policy_held(w, project, {}, name=boundary)
    tl.policy_in(w, project, loose, {})
    tl.state(w)["three"] = {"project": project, "loose": loose}


@when('a job of "{project:Name}" naming the Policy "{policy:Name}" is admitted and its first attempt '
      'starts')
def job_admitted_and_starts(context, project, policy):
    w = context.world
    project_of(project)
    from support import programs
    answer = pj.submit(w, pj.OWNER, tl.JOB, project, pj.program_node(w, programs.done()), policy=policy)
    if answer.get("outcome") != "admitted" or not answer.get("job"):
        raise AssertionError(f"drome answered the job of {project} naming {policy} "
                             f"{answer.get('outcome')!r}, with the reasons {answer.get('reasons')!r}")
    w.answer = [answer]
    w.wait_attempt(pj.NODE, 1, job=answer["job"])
    tl.state(w)["log"] = Log(w.api.view(job=answer["job"], show="log")["records"])


def layers_log(w):
    got = tl.state(w).get("log")
    if got is None:
        raise AssertionError("no job of the scenario was admitted")
    return got


@then('its admission names "{owner:Name}" as the owner\'s policy, "{project:Name}" as its project\'s '
      'and "{own:Name}" as its own')
def admission_names_three(context, owner, project, own):
    w = context.world
    admitted = layers_log(w).kind("admitted")
    assert admitted, "the log of the job holds no admitted record"
    got = admitted[0]["body"].get("policies")
    want = {"owner": owner, "project": project, "job": own}
    assert got == want, f"the admitted record's policies are {got!r}, not {want!r}"
    tl.state(w)["three_named"] = want


@then('the start of that attempt names the same three')
def attempt_names_three(context):
    w = context.world
    want = tl.state(w).get("three_named")
    if want is None:
        raise AssertionError("no step named the three layers before this one")
    started = layers_log(w).kind("attempt-started")
    assert started, "the log of the job holds no attempt-started record"
    identity = started[0]["body"].get("identity") or {}
    got = {"owner": identity.get("ownerPolicyVersion"), "project": identity.get("projectPolicyVersion"),
           "job": identity.get("policyVersion")}
    assert got == want, (f"the first attempt's identity names ownerPolicyVersion, projectPolicyVersion "
                         f"and policyVersion {got!r}, not {want!r}")
