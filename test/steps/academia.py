# SPDX-License-Identifier: Apache-2.0
"""Training a model: academia (BEHAVIOUR-SPECS.md, 7.4; ARCHITECTURE.md, "drome's API, from area 7.4"):
what is left to drome since academia moved to its own repository (OQ-79, choice L) — a program node
that complains about an item of a Dataset that is not a training example is failed "upstream", and
a person is asked about the item. A node reading a Model's weights is steps/model_inputs.py's.

How the scenarios are set up is support/academia.py's docstring.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import academia as ac  # noqa: E402
from support import resources as rs  # noqa: E402
from support import types  # noqa: E402,F401


# --- BS-521: an item that is not a training example


@when('"{node:Name}" runs on the CPU')
def runs_on_cpu(context, node):
    ac.run_cpu(context.world, node)


@given('the Dataset "{dataset:Name}" also holds the item "{alias:Name}"')
def also_holds_item(context, dataset, alias):
    ac.also_holds(context.world, dataset, alias)


@given('"{node:Name}" is a program node reading the Dataset "{dataset:Name}", whose program complains of '
       '"{alias:Name}" with the reason "{text:Name}" and exits')
def complaining_program(context, node, dataset, alias, text):
    ac.complainer(context.world, node, dataset, alias, text)


@then('the attempt of "{node:Name}" ends with the failure class "{cls:Name}", its complaint naming the digest '
      'of "{alias:Name}"')
def ends_complaining(context, node, cls, alias):
    w = context.world
    digest = ac.item(w, alias)
    lg = ac.log(w)
    ends = ac.ended(lg, node)
    assert ends, f"no attempt of {node} has ended"
    got = (ends[0].get("outcome"), ends[0].get("class"))
    assert got == ("failed", cls), f"the first attempt of {node} ended {got}, not failed, {cls}"
    said = ac.complaints(w, lg, node)
    ok = [c for c in said if isinstance(c, dict) and c.get("input") == digest]
    assert ok, f"{node} complained {said}; the scenario expects a complaint naming {digest}"


@then('no new attempt of any node starts')
def no_new_attempt(context):
    w = context.world
    time.sleep(ac.QUIET)
    started = ac.log(w).kind("attempt-started")
    assert len(started) == 1, (f"the job has {len(started)} attempts, "
                               f"{[r['body'].get('node') for r in started]}, not the one that complained")


@then('"{node:Name}" is blocked with exactly {n:d} open question, naming the digest of "{alias:Name}", '
      '"{dataset:Name}", its version and "{text:Name}"')
def blocked_naming_item(context, node, n, alias, dataset, text):
    w = context.world
    digest = ac.item(w, alias)
    s = ac.state(w)
    # The Dataset that holds the item: the area's examples.
    version = (s.get("versions") or {}).get(dataset) or (s.get("pairs") or {}).get("version")
    try:
        w.wait_for(f"{node} blocked", lambda: rs.node_info(w, node).get("state") == "blocked", rs.WAIT)
    except AssertionError:
        pass
    info = rs.node_info(w, node)
    qs = rs.open_questions(info)
    assert info.get("state") == "blocked", f"the state of {node} is {info.get('state')!r}, not blocked"
    assert len(qs) == n, f"{node} has {len(qs)} open questions, {qs}; the scenario expects {n}"
    problems = [p for q in qs for p in ac.question_problems(q, digest, dataset, version, text)]
    assert not problems, f"the question of {node}, {qs}: " + "; ".join(problems)
