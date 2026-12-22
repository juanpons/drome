# SPDX-License-Identifier: Apache-2.0
"""A program calls a Tool with drome-call (BEHAVIOUR-SPECS.md, 10.5; ARCHITECTURE.md, "`drome-call`").
The script, what each command gave, and `probe` are support/drome_call.py's; "When the job runs"
is steps/jobs.py's wording, which runs this area's job for its scenarios.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then  # noqa: E402

from support import drome_call as dc  # noqa: E402
from support import ext_tools as xt  # noqa: E402
from support import outputs as op  # noqa: E402
from support import program_commands as pc  # noqa: E402
from support import types  # noqa: E402,F401

TEXT = "what probe answers a program"
SPILL = {"limitBytes": 64 * 1024, "headBytes": 1024, "tailBytes": 1024}   # BS-774's and BS-775's third rows


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


# --- the Givens


@given('"{node:Name}" is a program node granted "{tool:Name}", whose script runs "{c1:Name}" and "{c2:Name}", the '
       'file holding the object with "id" "a"')
def runs_two(context, node, tool, c1, c2):
    w = context.world
    dc.node(w, node, tool, [c1, c2], {"args.json": json.dumps(dc.ARGS)})
    xt.server(w).control("script", {"then": TEXT})


@given('"{node:Name}" is a program node with the input "{inp:Name}", granted "{tool:Name}", whose script runs '
       '"{c1:Name}"')
def runs_with_input(context, node, inp, tool, c1):
    the("input", inp, xt.NOTES)
    dc.node(context.world, node, tool, [c1], notes=True)


@given('"{node:Name}" is a program node granted "{tool:Name}", whose script runs "{c1:Name}"')
def runs_one(context, node, tool, c1):
    dc.node(context.world, node, tool, [c1])


@given('"{node:Name}" is a program node granted "{tool:Name}", whose script runs "{c1:Name}" and then "{c2:Name}"')
def runs_then(context, node, tool, c1, c2):
    dc.node(context.world, node, tool, [c1, c2])


@given('"{node:Name}" is a program node granted "{tool:Name}", whose script runs "{c1:Name}", the file "{f:Name}" '
       'holding a JSON array')
def runs_with_bad_file(context, node, tool, c1, f):
    dc.node(context.world, node, tool, [c1], {f: "[1]"})


@given('"{tool:Name}" answers the field "{field:Name}" naming an artifact it made, in a result of a few bytes')
def probe_makes(context, tool, field):
    w = context.world
    dc.probe(w, tool)
    xt.server(w).control("artifact_out", {"field": field, "bytes": 4096})


@given('"{tool:Name}" answers the field "{field:Name}" naming an artifact it made, in a result of 1 MiB of text '
       'under a spill limit of 64 KiB')
def probe_makes_spilled(context, tool, field):
    """specs-tools-v8, BS-774's third row (FS-792): the result's text is 1 MiB of free text, beside
    a structured content of a few bytes that names the artifact at `field`; the job's policy
    spills results over 64 KiB, keeping 1 KiB of head and of tail. The artifact is 4096 bytes as
    in the other rows."""
    w = context.world
    dc.probe(w, tool)
    xt.server(w).control("artifact_out", {"field": field, "bytes": 4096, "textBytes": xt.MIB})
    w.job_name = w.job_name or "j1"
    w.policy_of(w.job_name).setdefault("context", {})["spill"] = dict(SPILL)


@given('"{tool:Name}" answers the error "{text:Name}" and no class')
def probe_errors(context, tool, text):
    w = context.world
    dc.probe(w, tool)
    xt.server(w).control("error", {"text": text})


@given('"{tool:Name}" answers the error "{text:Name}" and the class "{cls:Name}"')
def probe_errors_classed(context, tool, text, cls):
    w = context.world
    dc.probe(w, tool)
    xt.server(w).control("error", {"text": text, "class": cls})


@given('"{tool:Name}" answers the error "{text:Name}" and the class "{cls:Name}", in 1 MiB of text under a spill '
       'limit of 64 KiB')
def probe_errors_spilled(context, tool, text, cls):
    """specs-tools-v5, BS-775's third row (FS-793): the error's text is `text` and then filling, 1 MiB
    in all, and the job's policy spills results over 64 KiB, keeping 1 KiB of head and of tail."""
    w = context.world
    dc.probe(w, tool)
    long = text + " " + "x" * (xt.MIB - len(text) - 1)
    xt.server(w).control("error", {"text": long, "class": cls})
    w.job_name = w.job_name or "j1"
    w.policy_of(w.job_name).setdefault("context", {})["spill"] = dict(SPILL)


# --- the Thens


def calls(w):
    return xt.received(w, "tools/call")


@then('"{tool:Name}" received two calls with "id" "a", each recorded as a call of the attempt')
def received_two(context, tool):
    w = context.world
    node = dc.state(w)["node"]
    got = [e.get("arguments") for e in calls(w)]
    problems = [] if got == [dc.ARGS, dc.ARGS] else [f"it received the calls {got}"]
    n = len(xt.calls_of(w, node, tool))
    if n != 2:
        problems.append(f"the job's log holds {n} calls of {tool} by {node}")
    xt.no_problems(f"{tool}; {op.node_story(w, node)}", problems)


@then("the first wrote the result's text and the second the result's structured content, and both exited 0")
def wrote_text_then_structured(context):
    w = context.world
    dc.the_run(w, 1, 2)
    first, second = dc.runs(w)[:2]
    problems = []
    if (first["status"], second["status"]) != ("0", "0"):
        problems.append(f"they exited {first['status']} and {second['status']}")
    if first["out"].decode("utf-8", "replace").strip() != TEXT:
        problems.append(f"the first wrote {first['out'][:200]!r}, not the result's text {TEXT!r}")
    try:
        doc = json.loads(second["out"])
    except ValueError:
        doc = None
    want = {"arguments": dc.ARGS, "tool": dc.state(w)["tool"], "text": TEXT}
    if doc != want:
        problems.append(f"the second wrote {second['out'][:300]!r}, not {json.dumps(want)}")
    xt.no_problems(f"the two runs: {pc.said(first)}; {pc.said(second)}", problems)


@then('"{tool:Name}" received "{arg:Name}" as the object naming the digest and the size of "{inp:Name}"')
def received_artifact(context, tool, arg, inp):
    w = context.world
    n = xt.notes(w)
    want = {"artifact": f"sha256:{n['digest']}", "bytes": n["bytes"]}
    got = [(e.get("arguments") or {}).get(arg) for e in calls(w)]
    if got != [want]:
        said = [pc.said(r) for r in dc.runs(w)]
        raise AssertionError(f"{tool} received {arg} as {json.dumps(got)[:300]}, not once as {json.dumps(want)}; "
                             f"{said}; {op.node_story(w, dc.state(w)['node'])}")


def publications(w, node):
    return [r["body"] for r in w.log().kind("publication") if r["body"].get("node") == node]


@then('the output of "{node:Name}" is the artifact the tool made')
def output_is_made(context, node):
    w = context.world
    made = xt.server(w).control("artifacts")["named"]
    got = [p.get("artifact") for p in publications(w, node)]
    if len(made) != 1 or got != made:
        said = [pc.said(r) for r in dc.runs(w)]
        raise AssertionError(f"{node} published {got}, and the tool made {made}; {said}; {op.node_story(w, node)}")


@then('drome-call exited {status:d}, naming "{name:Name}", and "{node:Name}" published no output')
def exited_naming_no_output(context, status, name, node):
    w = context.world
    r = dc.the_run(w)
    problems = [] if r["status"] == str(status) else [f"it exited {r['status']}"]
    if name.encode() not in r["err"] + r["out"]:
        problems.append(f"it does not name {name}")
    got = publications(w, node)
    if got:
        problems.append(f"{node} published {[p.get('artifact') for p in got]}")
    xt.no_problems(pc.said(r), problems)


@then('drome-call exited {status:d} with "{text:Name}" on its standard error, and the script wrote "{after:Name}"')
def exited_with_error(context, status, text, after):
    w = context.world
    r = dc.the_run(w)
    problems = [] if r["status"] == str(status) else [f"it exited {r['status']}"]
    if text.encode() not in r["err"]:
        problems.append(f"its standard error does not hold {text!r}")
    echoed = dc.runs(w, "echo")
    if not echoed or after.encode() not in echoed[-1]["out"]:
        problems.append(f"the script did not go on to write {after!r}")
    xt.no_problems(pc.said(r), problems)


@then('the attempt of "{node:Name}" failed with class "{cls:Name}", source "{source:Name}" and the reason '
      '"{reason:Name}"')
def failed_with_source(context, node, cls, source, reason):
    w = context.world
    xt.no_problems(f"the attempt of {node}", xt.failure_problems(w, node, cls, reason, source=source))


@then('drome-call exited {status:d}, naming "{name:Name}"')
def exited_naming(context, status, name):
    r = dc.the_run(context.world)
    problems = [] if r["status"] == str(status) else [f"it exited {r['status']}"]
    if name.encode() not in r["err"] + r["out"]:
        problems.append(f"it does not name {name}")
    xt.no_problems(pc.said(r), problems)


@then('drome-call exited {status:d}')
def exited(context, status):
    r = dc.the_run(context.world)
    if r["status"] != str(status):
        raise AssertionError(f"{pc.said(r)}: not {status}")


@then('no call reached a tool')
def no_call_reached(context):
    w = context.world
    if calls(w):
        raise AssertionError(f"the test tool server received {xt.summary(calls(w))}")


# --- specs-tools-v4, BS-825: --input gives a Dataset's items as a list, and given again adds to it


@given('the Dataset "{dataset:Name}" holds three items, and "{node:Name}" is a program node with the input '
       '"{inp:Name}" and the input "{other:Name}" reading them all, granted "{tool:Name}", whose script runs '
       '"{c1:Name}"')
def runs_with_items(context, dataset, node, inp, other, tool, c1):
    w = context.world
    the("input", inp, xt.NOTES)
    the("input", other, dataset)
    dc.node(w, node, tool, [c1], notes=True)
    xt.with_items(w, node, dataset, 3)


def received_list(w, tool, arg, want):
    got = [(e.get("arguments") or {}).get(arg) for e in calls(w)]
    if got != [want]:
        said = [pc.said(r) for r in dc.runs(w)]
        raise AssertionError(f"{tool} received {arg} as {json.dumps(got)[:600]}, not once as {json.dumps(want)}; "
                             f"{said}; {op.node_story(w, dc.state(w)['node'])}")


@then('"{tool:Name}" received "{arg:Name}" as a list of three objects, the items of "{dataset:Name}" in their order')
def received_three(context, tool, arg, dataset):
    w = context.world
    received_list(w, tool, arg, xt.named_objects(xt.items(w, dataset)))


@then('"{tool:Name}" received "{arg:Name}" as a list of four objects, "{inp:Name}" first and then the items of '
      '"{dataset:Name}"')
def received_four(context, tool, arg, inp, dataset):
    w = context.world
    the("input", inp, xt.NOTES)
    received_list(w, tool, arg, xt.named_objects([xt.notes(w)] + xt.items(w, dataset)))
