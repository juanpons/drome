# SPDX-License-Identifier: Apache-2.0
"""A fenced JSON answer (BEHAVIOUR-SPECS.md, 1.18, BS-745), in batch fixes-15: an agent's answer that is
exactly one fenced block, under a contract naming drome/json, is judged and published without its
fence, and the check's record says so.

How the scenarios are set up is support/fenced.py's docstring. "Its output is checked" is area 3.4's
step (steps/defaults.py): the job runs until n1's output has a result of its Check.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then  # noqa: E402

from support import fenced as fc  # noqa: E402
from support import types  # noqa: E402,F401


def no_problems(problems, what):
    assert not problems, f"{what}: " + "; ".join(problems)


@given('"{node:Name}" is an agent node whose output contract is the Check "{check:Name}"')
def agent_under_check(context, node, check):
    fc.node(context.world, node, "agent", check)


@given('"{node:Name}" is a program node whose output contract is the Check "{check:Name}"')
def program_under_check(context, node, check):
    fc.node(context.world, node, "program", check)


@given('it emits {content:Json} fenced with the language "{lang:Name}"')
def emits_fenced_lang(context, content, lang):
    fc.emits(context.world, fc.fence(json.dumps(content), lang))


@given('it emits {content:Json} fenced with no language')
def emits_fenced_bare(context, content):
    fc.emits(context.world, fc.fence(json.dumps(content)))


@given('it emits a sentence, then {content:Json} fenced with the language "{lang:Name}"')
def emits_sentence_then_fenced(context, content, lang):
    fc.emits(context.world, fc.fence(json.dumps(content), lang, before=fc.SENTENCE))


@then('the output of "{node:Name}" is exactly {content:Json}, and the check\'s record says a fence was '
      'removed and names the digest emitted')
def published_unfenced(context, node, content):
    w = context.world
    fc.require(w)
    emitted = fc.text(w)
    content = json.dumps(content)   # as the scenario writes it, {"a": 1}
    problems = []
    got = fc.output_bytes(w, node)
    if got != content.encode("utf-8"):
        problems.append(f"its output is {got[:300]!r}, not {content!r}")
    records = fc.check_records(w, fc.state(w)["check"])
    if not records:
        problems.append(f"no check record of {fc.state(w)['check']}")
    else:
        r = records[-1]
        if r.get("fenceRemoved") is not True:
            problems.append(f"its check record gives fenceRemoved {r.get('fenceRemoved', 'nothing')!r}")
        if not fc.same_digest(r.get("emitted"), fc.digest(emitted)):
            problems.append(f"its check record gives emitted {r.get('emitted')!r}, not the digest of the "
                            f"answer as emitted, {fc.digest(emitted)}")
        else:
            back = bytes(w.api.artifact(r["emitted"]))
            if back.strip() != emitted.encode("utf-8").strip():
                problems.append(f"the digest emitted resolves to {back[:300]!r}, not the answer as emitted")
    no_problems(problems, node)


@then('the check fails, and "{node:Name}" has no output')
def check_fails_no_output(context, node):
    w = context.world
    fc.require(w)
    records = fc.check_records(w, fc.state(w)["check"])
    problems = [] if any(r.get("result") == "fail" for r in records) else [
        f"its checks by {fc.state(w)['check']} gave {[r.get('result') for r in records]}, not fail"]
    if fc.published(w, node):
        problems.append(f"it published {fc.published(w, node)}")
    no_problems(problems, node)


@then('the output of "{node:Name}" is the fenced answer as emitted')
def published_as_emitted(context, node):
    w = context.world
    fc.require(w)
    emitted = fc.text(w)
    got = fc.output_bytes(w, node)
    assert got.strip() == emitted.encode("utf-8").strip(), f"its output is {got[:300]!r}, not {emitted!r}"
    records = fc.check_records(w, fc.state(w)["check"])
    removed = [r for r in records if r.get("fenceRemoved")]
    assert not removed, f"the check records of {fc.state(w)['check']} say a fence was removed: {removed}"
