# SPDX-License-Identifier: Apache-2.0
"""Optional outputs and skipped nodes (BEHAVIOUR-SPECS.md, 2.8, BS-679 to BS-681; ARCHITECTURE.md,
"drome's API, from area 2.8").

How the scenarios are set up is support/optional_outputs.py's docstring.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import optional_outputs as oo  # noqa: E402
from support import outputs as op  # noqa: E402
from support import types  # noqa: E402,F401


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- BS-679: an optional output may be left out


@given('"{node:Name}" is a program declaring {decl}, each checked by "{check:Name}"')
def program_checked(context, node, decl, check):
    oo.program_declaring(context.world, node, oo.declared(decl), check)


@when('"{node:Name}" hands over {handed} and its final answer')
def hands_over(context, node, handed):
    w = context.world
    if oo.state(w).get("node") != node:
        raise AssertionError(f"the scenario's program is {oo.state(w).get('node')}, not {node}")
    oo.hands_over(w, node, oo.quoted(handed))
    oo.run(w)


@then('the attempt of "{node:Name}" succeeded')
def attempt_succeeded(context, node):
    a, body = oo.attempt_ended(context.world, node)
    assert body.get("outcome") == "success", f"the attempt {a} of {node} ended {oo.told(body)}"


@then('the attempt of "{node:Name}" failed "{code:Name}", naming "{output:Name}"')
def attempt_failed_naming(context, node, code, output):
    a, body = oo.attempt_ended(context.world, node)
    problems = []
    if body.get("outcome") != "failed":
        problems.append(f"it ended {body.get('outcome')!r}")
    text = oo.ending_text(context.world, body)
    for x in (code, output):
        if x not in text:
            problems.append(f"its ending names no {x}")
    no_problems(f"the attempt {a} of {node} ended {text}", problems)


@then('"{absent:Name}" is recorded absent, "{check:Name}" ran twice, and the rest are published')
def absent_and_rest(context, absent, check):
    w = context.world
    node = oo.state(w)["node"]
    pubs = oo.publications(w, node)
    problems = []
    if not any(absent in (p.get("absent") or []) for p in pubs):
        problems.append(f"no publication of {node} lists {absent} absent: {[oo.told(p) for p in pubs]}")
    runs = oo.check_runs(w, check)
    if len(runs) != 2:
        problems.append(f"{check} ran {len(runs)} times")
    outs = op.outputs(w, node)
    rest = [o for o in oo.state(w).get("handed") or []]
    missing = [o for o in rest if not (outs.get(o) or {}).get("digest")]
    if missing:
        problems.append(f"GET /v0/jobs/<job> gives {node} no published {missing}: {outs}")
    if absent in outs and (outs.get(absent) or {}).get("digest"):
        problems.append(f"{absent} is published: {outs[absent]}")
    no_problems(f"what {node} published", problems)


@then('nothing of it is published')
def nothing_published(context):
    w = context.world
    node = oo.state(w)["node"]
    pubs = oo.publications(w, node)
    assert not pubs, f"{node} published {[oo.told(p) for p in pubs]}"


# --- BS-680 and BS-681: skipped readers


@given('"{node:Name}" is a program declaring {decl}, which hands over {handed} and its final answer')
def program_handing_over(context, node, decl, handed):
    w = context.world
    oo.program_declaring(w, node, oo.declared(decl))
    oo.hands_over(w, node, oo.quoted(handed))


@given('"{a:Name}", "{b:Name}" and "{c:Name}" each read the output of "{src:Name}" of the same number')
def each_reads_same_number(context, a, b, c, src):
    w = context.world
    for name in (a, b, c):
        number = name.lstrip("abcdefghijklmnopqrstuvwxyz-")
        op.consumer(w, name)
        op.reads(w, name, src, f"part-{number}")


@given('"{node:Name}" reads the outputs of "{a:Name}", "{b:Name}" and "{c:Name}", and is the result of '
       '"{job:Name}"')
def gathers(context, node, a, b, c, job):
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario's job is {w.job_name}, not {job}")
    op.consumer(w, node)
    for src in (a, b, c):
        op.reads(w, node, src)
    w.result = node
    oo.state(w)["result"] = node


@given('"{node:Name}" reads only the output of "{src:Name}"')
def reads_only_output(context, node, src):
    w = context.world
    op.consumer(w, node)
    op.reads(w, node, src)


@given('"{node:Name}" reads the output "{output:Name}" of "{src:Name}", and is the result of "{job:Name}"')
def reads_named_output_result(context, node, output, src, job):
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario's job is {w.job_name}, not {job}")
    op.consumer(w, node)
    op.reads(w, node, src, output)
    w.result = node
    oo.state(w)["result"] = node


@then('"{a:Name}" and "{b:Name}" are recorded "skipped", each naming its absent input, with no attempt and '
      'no question')
def both_skipped(context, a, b):
    w = context.world
    problems = []
    for name in (a, b):
        rec = oo.skipped(w, name)
        info = w.node_info(name)
        if rec is None:
            problems.append(f"{name} has no skipped record; GET /v0/jobs/<job> gives it {info.get('state')!r}")
            continue
        if not rec.get("absent"):
            problems.append(f"the skipped record of {name} names no absent input: {oo.told(rec)}")
        if info.get("state") != "skipped":
            problems.append(f"GET /v0/jobs/<job> gives {name} the state {info.get('state')!r}")
        if w.log().attempts_of(name):
            problems.append(f"{name} has attempts")
        if w.questions(name, open_only=False):
            problems.append(f"{name} has a question")
    no_problems("the skipped nodes", problems)


@then('"{node:Name}" started only after "{a:Name}" and "{b:Name}" succeeded')
def started_after(context, node, a, b):
    w = context.world
    log = w.log()
    started = [r for r in log.kind("attempt-started") if r["body"].get("node") == node]
    if not started:
        raise AssertionError(f"{node} never started")
    first = started[0]["seq"]
    problems = []
    for src in (a, b):
        pubs = [r for r in log.kind("publication") if r["body"].get("node") == src]
        if not pubs:
            problems.append(f"{src} published nothing")
        elif pubs[0]["seq"] > first:
            problems.append(f"{src} published at record {pubs[0]['seq']}, after {node} started at {first}")
    no_problems(f"the start of {node}", problems)


@then('the request of "{node:Name}" carries the outputs of "{a:Name}" and "{b:Name}" and no input line for '
      '"{c:Name}"')
def gather_request(context, node, a, b, c):
    w = context.world
    got = op.requests(w, node)
    if not got:
        raise AssertionError(f"tm received no request of {node}")
    text = "\n".join(op.message_texts(got[0]))
    problems = []
    for src in (a, b):
        if f"output of {src}" not in text:
            problems.append(f"it does not carry the output of {src}")
    if any(c in line and line.startswith("drome: input") for line in text.splitlines()):
        problems.append(f"it has an input line for {c}")
    no_problems(f"the first request of {node}", problems)


@then('"{job:Name}" is discharged')
def discharged(context, job):
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario's job is {w.job_name}, not {job}")
    w.settle()
    got = w.job() or {}
    assert "discharged" in (got.get("state"), got.get("outcome")), (
        f"{job} is {got.get('state')!r}, outcome {got.get('outcome')!r}, not discharged")
