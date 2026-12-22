# SPDX-License-Identifier: Apache-2.0
"""A node that appends its inputs (BEHAVIOUR-SPECS.md, 12.2, BS-946; FUNCTIONAL-SPECS.md, FS-953).

How the scenario is set up, and where each Then reads what it asserts, is support/append_nodes.py's
docstring.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import append_nodes as an  # noqa: E402
from support import server_tools as st  # noqa: E402
from support import types  # noqa: E402,F401


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


@given('a job whose node "{node:Name}" writes a text item, and an append node reading "{read:Name}", appending '
       'to "{dataset:Name}"')
def job_reading(context, node, read, dataset):
    the("Dataset", dataset, an.CORPUS)
    the("node read", read, node)
    an.background(context.world, node, an.SHAPES[0])


@given('a job whose node "{node:Name}" writes a text item, and an append node reading "{read:Name}", appending '
       'to "{dataset:Name}", with a program')
def job_with_program(context, node, read, dataset):
    the("Dataset", dataset, an.CORPUS)
    the("node read", read, node)
    an.background(context.world, node, an.SHAPES[1])


@given('a job whose node "{node:Name}" writes a text item, and an append node reading nothing, appending to '
       '"{dataset:Name}"')
def job_reading_nothing(context, node, dataset):
    the("Dataset", dataset, an.CORPUS)
    an.background(context.world, node, an.SHAPES[2])


@when('"{who:Name}" applies the job')
def applies_the_job(context, who):
    an.apply(context.world, who)


@then('"{dataset:Name}" gains one version with one item more, whose digest is "{node:Name}"\'s output\'s, and no '
      'unit is started for the append node')
def gains_one_version(context, dataset, node):
    the("Dataset", dataset, an.CORPUS)
    the("node", node, an.TEXT)
    w = context.world
    an.job(w)
    no_problems(f"{dataset}", an.gained_problems(w))
    no_problems("the append node", an.unit_problems(w))


@then('the job is refused "{code:Name}", naming the append node')
def refused_naming_node(context, code):
    w = context.world
    got = an.answer(w)
    problems = st.refusal_problems(got, code, naming=(an.APPEND,))
    if got.get("job"):
        problems.insert(0, f"drome admitted it as {got.get('job')}")
    no_problems("the job", problems)


@then('the append node fails "{cls:Name}", "{reason:Name}"')
def append_fails(context, cls, reason):
    w = context.world
    an.job(w)
    states = an.node_states(w)
    got, text = an.failure(w)
    problems = []
    if got != cls:
        problems.append(f"its class is {got!r}, not {cls}")
    if reason not in text:
        problems.append(f"its reason does not hold {reason!r}")
    no_problems(f"the append node, in the state {json.dumps(states[an.APPEND])}, of which the log says "
                f"{text[-600:]!r}", problems)
