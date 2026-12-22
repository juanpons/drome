# SPDX-License-Identifier: Apache-2.0
"""A node's resources while its output is judged (BEHAVIOUR-SPECS.md, 7.16, BS-744), in batch fixes-15: an
attempt gives back its resources when its unit ends, before the Checks of its output contract
start.

How the scenario is set up is support/check_grant.py's docstring. "n1" runs is area 1.1's step
(steps/jobs.py).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then  # noqa: E402

from support import check_grant as cg  # noqa: E402
from support import types  # noqa: E402,F401


@given('a host of {n:d} processors')
def host_of_processors(context, n):
    w = context.world
    cg.require(w)
    cg.host_of(w, n)


@given('"{node:Name}" is a program node declaring {n:d} processors, that emits an output')
def node_declaring_processors(context, node, n):
    w = context.world
    cg.require(w)
    cg.node(w, node, n)


@given('the output contract of "{node:Name}" is a Check declaring {n:d} processors and a wait of {s:d} '
       'seconds, that passes every output')
def check_declaring_processors(context, node, n, s):
    w = context.world
    cg.require(w)
    cg.check(w, node, n, s)


@then('the Check of "{node:Name}" starts, and does not end "{result:Name}" for want of its resources')
def check_not_starved(context, node, result):
    w = context.world
    cg.require(w)
    try:
        got = w.wait_for(f"the check of {node}", lambda: cg.check_records(w), cg.WAIT + 60)
    except AssertionError:
        raise AssertionError(f"no check of {cg.CHECK} was recorded for {node}: its state is "
                             f"{w.node_info(node).get('state')!r}") from None
    results = [b.get("result") for b in got]
    assert result not in results and "pass" in results, (
        f"the Check {cg.CHECK} of {node} gave {results}; the scenario expects it to start and pass, "
        f"not end {result}")


@then('"{node:Name}" succeeded')
def node_succeeded(context, node):
    w = context.world
    try:
        w.wait_for(f"{node} succeeded", lambda: w.node_info(node).get("state") == "success")
    except AssertionError:
        raise AssertionError(f"{node} is {w.node_info(node).get('state')!r}, not succeeded") from None
