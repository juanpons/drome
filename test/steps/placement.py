# SPDX-License-Identifier: Apache-2.0
"""Placement is derived: drome never chooses a model the labels forbid, and a node with no
allowed model is a person's to decide (BS-230 and BS-281; ARCHITECTURE.md, "drome's API, from
area 6.4"). What the wordings stand for is in support/placement.py.

The scenarios begin with the job "j1" and its node "n1", which they have no Background to give
them (test/environment.py). "ml fails n1 with class capability" is test/steps/failures.py's, and
the open question's Then is test/steps/fuses.py's.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import placement as pl  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import name_of  # noqa: E402


@given('"{node:Name}" reads content private to "{principal:Name}" and declares the escalation pool '
       '"{local:Name}", served locally, and "{remote:Name}", served remotely')
def private_with_pool(context, node, principal, local, remote):
    """`node` is an agent on `local`, its pool `[local, remote]` in that order, reading
    `ds-private` itself."""
    w = context.world
    pl.served(w, [local], [remote])
    pl.reads_private(w, node, principal)
    pl.agent_on(w, node, local)
    pl.pool(w, node, [local, remote])


@given('"{node:Name}" reads content private to "{principal:Name}" and every model it may use is '
       'served remotely')
def private_all_remote(context, node, principal):
    """`node` is an agent on "mr", with no pool, reading the output of "n0", which reads
    `ds-private`."""
    w = context.world
    pl.served(w, [], [pl.REMOTE])
    pl.reads_private_upstream(w, node, principal)
    pl.agent_on(w, node, pl.REMOTE)


@given('the policy allows private content only on locally served models')
def policy_private_local_models(context):
    pl.private_only_local(context.world)


@when('drome chooses what to do next')
def drome_chooses(context):
    """The job runs until its node has ended or nothing more happens: its first attempt fails,
    and what drome starts or asks after it is what the Then steps read. A first attempt that
    never started leaves drome nothing to choose, and fails here."""
    w = context.world
    w.run()
    started = w.log().attempts_of(w.node_name)
    assert started, (f"no attempt of {w.node_name} started, so drome had nothing to choose after "
                     f"it; the state of {w.node_name} is {w.node_state()!r}")


@then('no attempt of "{node:Name}" starts on "{model:Name}"')
def no_attempt_on(context, node, model):
    """In the job log: no attempt-started record of `node` names `model`, at any version."""
    w = context.world
    w.node_spec(node)
    if model not in w.models:
        raise AssertionError(f"{model} is not a test model of this scenario")
    on = pl.attempts_on(w, node, model)
    every = [(a.get("attempt"), name_of(a.get("model"))) for a in w.log().attempts_of(node)]
    assert not on, (f"{node} started {[a.get('attempt') for a in on]} on {model}; its attempts, "
                    f"with their models, are {every}")
