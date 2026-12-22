# SPDX-License-Identifier: Apache-2.0
"""academia's tools (BEHAVIOUR-SPECS.md, 10.8; ARCHITECTURE.md, "academia's tools, from area 10.8";
specs/TOOLS.md): the academia drome pins keeps the tool specification, and a node trains by
calling it with drome-call. What academia's tools take and answer is academia's since batch
academia-pin (OQ-79, choice L). How each scenario is set up, and what its words are read as, is
support/academia_tools.py's docstring. "When the job runs" is steps/jobs.py's wording, which
runs area 10.5's job, and so this area's.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import academia as ac  # noqa: E402
from support import academia_tools as at  # noqa: E402
from support import drome_call as dc  # noqa: E402
from support import ext_tools as xt  # noqa: E402
from support import outputs as op  # noqa: E402
from support import program_commands as pc  # noqa: E402
from support import resources as rs  # noqa: E402
from support import tool_client as tc  # noqa: E402
from support import types  # noqa: E402,F401


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- BS-785: academia serve keeps the tool specification


def said(got):
    return (f"`drome tool check {' '.join(got['args'])}` exited {got['status']} and wrote "
            f"{got['out'][-1200:]!r} ({got['err'].strip()[-400:]!r})")


@when('"{command:Name}" is run on "{server:Name}" started from the image the pin names')
def check_started(context, command, server):
    w = context.world
    at.the("command", command, "drome tool check")
    at.the("server", server, at.SERVE)
    at.require(w)
    at.check(w, ["--image", ac.image_ref(), "--", "academia", "serve"])


@when('"{command:Name}" is run on "{server:Name}" at an endpoint on the test host, with the call "{tool:Name}", '
      'the kind "{kind:Name}" and the artifact argument "{arg:Name}"')
def check_endpoint(context, command, server, tool, kind, arg):
    w = context.world
    at.the("command", command, "drome tool check")
    at.the("server", server, at.SERVE)
    at.serve(w)
    at.check(w, [at.endpoint(w), *at.check_args(w, tool, kind, arg)])


@then('it writes no "fail" and exits 0')
def no_fail(context):
    got = at.state(context.world).get("check")
    assert got is not None, "the scenario ran no drome tool check"
    failed = [line.strip() for line in got["out"].splitlines() if "fail" in line.split()]
    problems = [f"it writes {line!r}" for line in failed]
    if not any(line.split()[:1] and line.split()[0].startswith("T-") for line in got["out"].splitlines()):
        problems.append("it writes no line for a rule")
    if got["status"] != 0:
        problems.append(f"it exits {got['status']}")
    no_problems(said(got), problems)


# --- BS-788: a node trains by calling the tool


@given('the Model "{model:Name}" holds weights, and the Dataset "{dataset:Name}" holds two training examples')
def model_and_examples(context, model, dataset):
    w = context.world
    at.model(w, model)
    at.dataset(w, dataset, good=2)


@given('"{node:Name}" is a training node of the academia Tool "{tool:Name}", its inputs "{model:Name}" and '
       '"{dataset:Name}", its arguments the device "{device:Name}"')
def training_node_with_inputs(context, node, tool, model, dataset, device):
    at.training_node(context.world, node, tool, {"device": device}, model, dataset)


@then('"{node:Name}" emits a weights artifact whose "academia.json" gives "made" as "{made:Name}", the digest of '
      '"{model:Name}"\'s weights as its base and the digest of both examples')
def emits_trained(context, node, made, model):
    w = context.world
    s = at.state(w)
    got = at.academia_json(w)
    want = sorted(s["datasets"][s["dataset"]]["examples"])
    checks = [("made", got.get("made"), made), ("base", got.get("base"), s["models"][model]),
              ("examples", sorted(got.get("examples") or []), want)]
    problems = [f"{k} is {g!r}, not {x!r}" for k, g, x in checks if g != x]
    if len(want) != 2:
        problems.append(f"the scenario imported {len(want)} examples, not both of two")
    no_problems(f"the academia.json of the output of {node}, {json.dumps(got)[:900]}", problems)


# --- BS-789: the commands that became tools


@then('it exits {status:d}, naming "{name:Name}"')
def exits_naming(context, status, name):
    got = at.state(context.world).get("command")
    assert got is not None, "no command was run in academia's image before this step"
    problems = [] if got["status"] == status else [f"it exited {got['status']}"]
    if name not in got["said"]:
        problems.append(f"it does not name {name}")
    no_problems(f"`{got['command']}`, which wrote {got['said'][-600:]!r}", problems)


# --- BS-791: a run resumes from the state its call's content left


@given('the academia Tool "{tool:Name}" declares {mib:d} MiB of state keyed by the arguments "{a:Name}" and '
       '"{b:Name}"')
def tool_declares_state(context, tool, mib, a, b):
    at.the("state's key", [a, b], at.STATE_KEY.get(tool))
    at.tool(context.world, tool, state_mib=mib)


@given('"{node:Name}" is a training node of it on the tiny model, its arguments {steps:d} steps, a checkpoint every '
       '{every:d} steps and the device "{device:Name}", whose first attempt\'s training exits after step {n:d}')
def training_node_exits(context, node, steps, every, device, n):
    w = context.world
    declared = at.state(w).get("declared") or {}
    assert len(declared) == 1, f"\"it\" is one academia Tool a step before declared, not {sorted(declared)}"
    at.training_node(w, node, next(iter(declared)), {"steps": steps, "checkpoint_every": every, "device": device},
                     exit_after=n)


@when('the job runs, and then a second job with the same inputs, and the same arguments but the stop, runs')
def job_then_second(context):
    w = context.world
    dc.run(w)
    at.second_job(w)


def resumed_problems(got, resumed, trained):
    problems = []
    if got.get("resumedFrom") != resumed:
        problems.append(f"resumedFrom is {got.get('resumedFrom')!r}, not {resumed!r}")
    steps = got.get("steps")
    if not isinstance(steps, int) or steps - (resumed or 0) != trained:
        problems.append(f"of its {steps!r} steps it trained {steps - (resumed or 0) if isinstance(steps, int) else '?'} "
                        f"after step {resumed or 0}, not {trained}")
    return problems


@then('the second attempt\'s "academia.json" says it resumed at step {n:d} and trained {k:d} steps')
def second_attempt_resumed(context, n, k):
    w = context.world
    node = at.node_of(w)
    got = at.academia_json(w)
    lg = ac.log(w)
    ends = [(e.get("outcome"), e.get("class")) for e in ac.ended(lg, node)]
    problems = [] if len(ends) == 2 and ends[0][0] == "failed" and ends[1][0] == "success" else [
        f"the attempts of {node} ended {ends}, not a failure and then a success"]
    problems += resumed_problems(got, n, k)
    no_problems(f"the academia.json of the output of {node}, {json.dumps(got)[:900]}", problems)


@then('the second job\'s "academia.json" says it trained from step {n:d}, in one attempt')
def second_job_from(context, n):
    w = context.world
    at.the("step", n, 0)
    job = at.state(w).get("second")
    assert job, "no second job ran before this step"
    got = at.academia_json(w, job)
    problems = resumed_problems(got, None, got.get("steps") if isinstance(got.get("steps"), int) else -1)
    ends = [(e.get("outcome"), e.get("class")) for e in ac.ended(ac.log(w, job), at.node_of(w))]
    if [o for o, _ in ends] != ["success"]:
        problems.append(f"its attempts ended {ends}, not one success")
    no_problems(f"the academia.json of the second job's output, {json.dumps(got)[:900]}", problems)


# --- BS-792: a tool's failure is a result that carries its class


@given('the academia Tool "{tool:Name}" declares no GPU')
def tool_declares_no_gpu(context, tool):
    at.tool(context.world, tool)


@given('"{node:Name}" is a training node of it on the tiny model, its arguments naming no device')
def training_node_no_device(context, node):
    w = context.world
    declared = at.state(w).get("declared") or {}
    assert len(declared) == 1, f"\"it\" is one academia Tool a step before declared, not {sorted(declared)}"
    at.training_node(w, node, next(iter(declared)), {})


@then('the tool\'s result is an error whose "_meta" holds the class "{cls:Name}"')
def result_holds_class(context, cls):
    w = context.world
    text, doc = at.tool_result(w)
    problems = [] if at.is_error(doc) else ["it is no error result"]
    got = at.find(doc, tc.CLASS)
    if got != [cls]:
        problems.append(f"it holds the classes {got} under {tc.CLASS}, not {cls}")
    no_problems(f"the result the call of {at.state(w)['tool']} settled with, {text[:700]!r}", problems)


@then('the attempt of "{node:Name}" failed with class "{cls:Name}", source "{source:Name}", its reason saying that '
      'no GPU was given')
def failed_no_gpu(context, node, cls, source):
    w = context.world
    no_problems(f"the attempt of {node}", xt.failure_problems(w, node, cls, holds=["no GPU"], source=source))


# --- BS-793: a complaint about an input


@given('the Dataset "{dataset:Name}" holds one training example and one item that is not one')
def dataset_with_bad_item(context, dataset):
    at.dataset(context.world, dataset, good=1, bad=True)


def bad_item(w):
    s = at.state(w)
    digest = ((s.get("datasets") or {}).get(s.get("dataset")) or {}).get("bad")
    assert digest, "the scenario gave its Dataset no item that is not a training example"
    return digest


@then('the tool\'s result is an error whose "_meta" holds a complaint naming that item\'s digest')
def result_holds_complaint(context):
    w = context.world
    digest = bad_item(w)
    text, doc = at.tool_result(w)
    problems = [] if at.is_error(doc) else ["it is no error result"]
    got = at.find(doc, tc.COMPLAINT)
    if len(got) != 1 or not isinstance(got[0], dict):
        problems.append(f"it holds {got} under {tc.COMPLAINT}, not one object")
    else:
        if got[0].get("artifact") != f"sha256:{digest}":
            problems.append(f"its complaint names the artifact {got[0].get('artifact')!r}, not sha256:{digest}")
        if not isinstance(got[0].get("reason"), str) or not got[0]["reason"]:
            problems.append(f"its complaint's reason is {got[0].get('reason')!r}")
    no_problems(f"the result the call of {at.state(w)['tool']} settled with, {text[:700]!r}", problems)


@then('no training step ran')
def no_step_ran(context):
    w = context.world
    node = at.node_of(w)
    got, _ = at.statuses(w)
    named = [m for _, m in got if at.step_of(m)]
    lg = ac.log(w)
    problems = [f"a status message names a step: {named[:5]}"] if named else []
    if ac.emitted(lg, node) or ac.published(lg, node):
        problems.append(f"{node} handed over an output")
    no_problems(f"the call of {node}", problems)


@then('a person is asked about that item of "{dataset:Name}"')
def person_asked(context, dataset):
    w = context.world
    node, digest = at.node_of(w), bad_item(w)
    version = at.state(w)["datasets"][dataset]["version"]
    try:
        w.wait_for(f"{node} blocked", lambda: rs.node_info(w, node).get("state") == "blocked", rs.WAIT)
    except AssertionError:
        pass
    info = rs.node_info(w, node)
    qs = rs.open_questions(info)
    said = [pc.said(r) for r in dc.runs(w)]
    assert info.get("state") == "blocked" and len(qs) == 1, (
        f"the state of {node} is {info.get('state')!r} with the open questions {qs}, not blocked with one; "
        f"{said}; {op.node_story(w, node)}")
    no_problems(f"the question of {node}, {qs}", ac.question_problems(qs[0], digest, dataset, version, ""))
