# SPDX-License-Identifier: Apache-2.0
"""academia checks a training file (BEHAVIOUR-SPECS.md, 7.8; ARCHITECTURE.md, "drome's API, from area
7.8"): a Check running `academia validate`, in the academia image the pin names, fails the node that
wrote a bad file, and the next attempt fixes it. What academia validate names, and why, is
academia's since 2026-12-02 (OQ-79, choice L).

How the scenarios are set up is support/validate.py's docstring. "The job runs" is steps/jobs.py's:
the job admitted and every node of it ended.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then  # noqa: E402

from support import context as cx  # noqa: E402
from support import resources as rs  # noqa: E402
from support import types  # noqa: E402,F401
from support import validate as va  # noqa: E402


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- BS-616: a Check running it


@given('the Check "{name:Name}" runs "{text}" in the academia image the pin names')
def check_runs(context, name, text):
    va.fmt_check(context.world, name, text)


@given('"{node:Name}" is an agent node declaring the Check "{check:Name}" and "{setting:Name}"')
def agent_with_check(context, node, check, setting):
    the("setting", setting, "seeFailure")
    va.node_with_check(context.world, node, check)


@given('the test model\'s first answer for "{node:Name}" is a JSON Lines file whose lines {a:d} and {b:d} '
       'are not training examples, and its second the same file fixed')
def model_answers(context, node, a, b):
    va.answers(context.world, node, [a, b])


@then('the first attempt of "{node:Name}" failed "{check:Name}", the report naming lines {a:d} and {b:d}')
def first_failed(context, node, check, a, b):
    w = context.world
    va.require(w)
    attempts = va.attempts(w, node)
    if not attempts:
        raise AssertionError(f"{node} has no attempt")
    rec = va.check_on(w, attempts[0])
    detail = rs.check_detail(w, rec)
    va.state(w)["report"] = detail
    problems = [] if rec.get("result") == "fail" else [f"its result is {rec.get('result')!r}, not fail"]
    for n in (a, b):
        if f"line {n}:" not in detail:
            problems.append(f"its report does not name line {n}")
    no_problems(f"{check} on the first attempt of {node}, {rec}, reporting {detail[:800]!r}", problems)


@then('the second attempt\'s request carried that report')
def second_carried(context):
    w = context.world
    report = va.state(w).get("report")
    if report is None:
        raise AssertionError("the first attempt's report was not read before this step")
    got = cx.step_requests(w.doubles[va.MODELS[0]].received())
    if len(got) < 2:
        raise AssertionError(f"the test model received {len(got)} requests, not one of a second attempt")
    text = "\n".join(str(cx.text_of(m.get("content"))) for m in cx.messages(got[1]))
    missing = [line for line in report.splitlines() if line.strip() and line.strip() not in text]
    assert not missing, f"the second attempt's first request does not carry the report's lines {missing}"


@then('the second attempt\'s output passed "{check:Name}"')
def second_passed(context, check):
    w = context.world
    va.require(w)
    attempts = va.attempts(w, w.node_name)
    if len(attempts) < 2:
        raise AssertionError(f"{w.node_name} has {len(attempts)} attempts, not a second")
    rec = va.check_on(w, attempts[1])
    assert rec.get("result") == "pass", (f"{check} on the second attempt's output is {rec.get('result')!r}, "
                                         f"not pass: {rs.check_detail(w, rec)[:800]!r}")
