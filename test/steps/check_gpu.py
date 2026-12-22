# SPDX-License-Identifier: Apache-2.0
"""A Check answers on its GPU (BEHAVIOUR-SPECS.md, 7.12; ARCHITECTURE.md, "drome's API, from area
7.12"), in batch fixes-15: a Check that declares a run-time limit runs to it, and a run-time limit
alone needs no resource wait. BS-714 to BS-716, academia's own behaviour, were withdrawn in batch
academia-pin (OQ-79, choice L).

How the scenarios are set up is support/check_gpu.py's docstring.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import case_checks as cc  # noqa: E402
from support import check_gpu as cg  # noqa: E402
from support import types  # noqa: E402,F401


# --- the Check's result


@then('the Check\'s result is "{result:Name}"')
def checks_result(context, result):
    """The scenario's Check: the one a later area's step had judge an output (area 12.1), which
    area 7.9's support keeps as the scenario's, or else check_gpu's CHECK."""
    w = context.world
    check = cc.state(w).get("check") or cg.CHECK
    recs = cg.check_records(w, check)
    got = [r["body"].get("result") for r in recs]
    assert got and all(r == result for r in got), (
        f"the check records of {check} give the results {got}, not {result} alone")


# --- BS-717: a Check's declared run-time limit replaces the 600 seconds


@given('the Check "{check:Name}" declares a run-time limit of {s:d} seconds, and its program exits '
       '{status:d} after {t:d} seconds')
def check_limit_exits(context, check, s, status, t):
    cg.slow_check(context.world, check, s, f"sleep {t}; exit {status}")


@given('the Check "{check:Name}" declares a run-time limit of {s:d} seconds, and its program never exits')
def check_limit_never(context, check, s):
    cg.slow_check(context.world, check, s, "sleep 100000")


@given('the Check "{check:Name}" declares no resources, and its program never exits')
def check_none_never(context, check):
    cg.slow_check(context.world, check, None, "sleep 100000")


@when('"{check:Name}" runs on an output and {s:d} seconds pass on the test clock')
def check_runs_clock(context, check, s):
    cg.runs_and_clock_moves(context.world, check, s)


@then('the result of "{check:Name}" is "{result:Name}"')
def result_is(context, check, result):
    w = context.world
    cg.slow(w, check)
    got = cg.result_of(w, check)["body"]
    assert got.get("result") == result, (
        f"the result of {check} is {got.get('result')!r}, not {result!r}: {cc.told(got)}")


def errs_naming(context, check, s):
    w = context.world
    cg.slow(w, check)
    record = cg.result_of(w, check)
    got = record["body"].get("result")
    text = cg.reason_text(w, record)
    assert got == "error" and f"limit of {s} s" in text, (
        f"the result of {check} is {got!r}, its record and detail {text[-600:]!r}; the scenario expects "
        f"\"error\" naming the limit of {s} s")
    left = cg.units_removed(w, w.node_name)
    assert not left, f"the unit of {check} is not removed: {left}"


@then('the result of "{check:Name}" is "error", naming its limit of {s:d} s, its unit removed')
def result_error_its_limit(context, check, s):
    if cg.slow(context.world, check)["max_run"] != s:
        raise AssertionError(f"{check} declared no limit of {s} s")
    errs_naming(context, check, s)


@then('the result of "{check:Name}" is "error", naming the limit of {s:d} s, its unit removed')
def result_error_the_limit(context, check, s):
    errs_naming(context, check, s)
