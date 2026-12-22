# SPDX-License-Identifier: Apache-2.0
"""Retrying a capability failure on the same model (BEHAVIOUR-SPECS.md, 1.17, BS-676 to BS-678;
ARCHITECTURE.md, "drome's API, from area 1.17").

- **A step that needs this area fails as not implemented** until drome's build lists 1.17: each
  Given that declares capability retries, before anything is set up.
- **"Fails its contract"** is the final answer {"wrong": 1} against n1's contract, the schema
  {"type": "object", "required": ["answer"]}, and "passes" {"answer": 42}, as in area 1.4. Each
  attempt starts afresh, so a model's script is counted by request across attempts: its k-th
  request answers the k-th answer the step gives, and the last one after.
- **"With the marker M-WHY in the check's reason"** (BS-677): the contract also holds the Check
  `chk-why`, run in a unit, which prints the marker and fails an output whose answer is not 42; the
  first answer, {"answer": 1}, satisfies the schema, which drome checks first:
  the check's output is part of the seeFailure message (FS-499), which a schema's reason need not
  quote.
- **"Ends every attempt with its own end of class capability"** is drome's `end` tool called with
  class "capability" in the attempt's first request, on every attempt.
- **"The base policy"**: the job declares no maxCapabilityRetries of its own, so the base policy's,
  2, holds (FS-697).
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then  # noqa: E402

from support import context as ctx  # noqa: E402
from support import renamed, types  # noqa: E402,F401
from support.records import name_of  # noqa: E402

AREA = "1.17"
SCHEMA = {"type": "object", "required": ["answer"]}
FAILS, PASSES = '{"wrong": 1}', '{"answer": 42}'
WHY_FAILS = '{"answer": 1}'
WHY_CHECK = "chk-why"


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which a "
                             "capability failure is retried on the same model before escalating")


def node_of(w, node):
    if node != w.node_name:
        raise AssertionError(f"the scenario's node is {w.node_name}, not {node}")
    return w.node


def capability(w, node):
    return node_of(w, node).setdefault("recovery", {}).setdefault("capability", {})


def declare_retries(w, node, n):
    require(w)
    model = node_of(w, node).get("model")
    if model and model not in w.models:
        w.register_model(model)
    capability(w, node)["retries"] = n
    w.node["output"] = {"schema": dict(SCHEMA), "strength": "schema"}


def answers(w, model, texts, final, cycle=False):
    """`model` answers its k-th request with texts[k], and every later one with `final`."""
    if model not in w.models:
        w.register_model(model)   # area 1.17 has no Background registering m1 and m2
    steps = [{"content": t} for t in texts]
    spec = {"steps": steps, "by": "request", "final": final, "cycle": cycle}
    if model == w.node.get("model"):
        w.script, w.tm_by, w.tm_cycle, w.final_text = steps, "request", cycle, final
    else:
        w.model_scripts[model] = spec


# --- the declarations


@given('"{node:Name}" declares {n:d} capability retries and no escalation pool')
@given('"{node:Name}" declares {n:d} capability retry and no escalation pool')
def retries_no_pool(context, node, n):
    w = context.world
    declare_retries(w, node, n)
    capability(w, node).pop("pool", None)


@given('"{node:Name}" declares {n:d} capability retries and the escalation pool "{a:Name}" and "{b:Name}"')
@given('"{node:Name}" declares {n:d} capability retry and the escalation pool "{a:Name}" and "{b:Name}"')
def retries_and_pool(context, node, n, a, b):
    w = context.world
    declare_retries(w, node, n)
    capability(w, node)["pool"] = [a, b]


@given('"{node:Name}" declares {n:d} capability retry and seeFailure false')
@given('"{node:Name}" declares {n:d} capability retries and seeFailure false')
def retries_see_failure_false(context, node, n):
    w = context.world
    declare_retries(w, node, n)
    node_of(w, node).setdefault("recovery", {})["seeFailure"] = False


@given('"{node:Name}" declares {n:d} capability retries')
@given('"{node:Name}" declares {n:d} capability retry')
def retries_only(context, node, n):
    declare_retries(context.world, node, n)


@given('the policy of "{job:Name}" allows {n:d} capability retries and escalation to "{a:Name}" and '
       '"{b:Name}"')
def policy_retries_escalation(context, job, n, a, b):
    w = context.world
    rec = w.policy_of(job).setdefault("recovery", {})
    rec["maxCapabilityRetries"] = n
    rec["escalationModels"] = [a, b]


@given('the policy of "{job:Name}" allows {n:d} capability retries')
def policy_retries(context, job, n):
    context.world.policy_of(job).setdefault("recovery", {})["maxCapabilityRetries"] = n


@given('"{job:Name}" runs under the base policy')
def base_policy(context, job):
    """The job's policy declares nothing of what the scenario is about: the base policy's holds.
    Area 1.17's maxCapabilityRetries; area 4.10's sessionResponses (support/session_trust.py)."""
    w = context.world
    if w.job_name is None:
        # Area 4.10 has no Background: its steps are area 4.8's, whose job this is.
        from support import session_trust as st
        st.background(w, job)
    if job != w.job_name:
        raise AssertionError(f"the scenario's job is {w.job_name}, not {job}")
    w.proj["base policy"] = True
    rec = (w.policy or {}).get("recovery") or {}
    rec.pop("maxCapabilityRetries", None)
    (w.policy or {}).pop("sessionResponses", None)


# --- what the models answer


@given('"{model:Name}" fails its contract twice and then passes')
def fails_twice(context, model):
    answers(context.world, model, [FAILS, FAILS], PASSES)


@given('"{model:Name}" fails its contract every time, and "{other:Name}" fails it once and then passes')
def fails_always_then_other(context, model, other):
    w = context.world
    answers(w, model, [FAILS], FAILS, cycle=True)
    answers(w, other, [FAILS], PASSES)


@given('"{model:Name}" ends every attempt with its own "end" of class "capability"')
def ends_capability(context, model):
    w = context.world
    step = {"call": {"name": renamed.end_tool(), "arguments": {"class": "capability",
                                                               "reason": f"{model} cannot do this"}}}
    if model != w.node.get("model"):
        raise AssertionError(f"{model} is not the model of {w.node_name}")
    w.script, w.tm_by, w.tm_cycle = [step], "assistant", True


@given('"{model:Name}" fails its contract once, with the marker "{m:Name}" in the check\'s reason, and '
       'then passes')
def fails_once_with_marker(context, model, m):
    w = context.world
    # The first answer satisfies the schema, which drome checks first, so that chk-why is what fails it.
    script = (f'case "$(cat /run/drome/output)" in *42*) echo "the answer is 42"; exit 0;; '
              f'*) echo "{m}: the answer is not 42"; exit 1;; esac')
    w.checks[WHY_CHECK] = script
    w.apply([w.check_manifest(WHY_CHECK)])
    w.node["output"] = {"schema": dict(SCHEMA), "checks": [WHY_CHECK], "strength": "executable"}
    answers(w, model, [WHY_FAILS], PASSES)
    w.proj["why marker"] = m


# --- what drome did


def started(w, node):
    got = w.log().attempts_of(node)
    if not got:
        raise AssertionError(f"the job log records no attempt of {node}")
    return got


@then('the attempts of "{node:Name}" ran on {models}, in that order')
def ran_on(context, node, models):
    w = context.world
    want = re.findall(r'"([^"]+)"', models)
    w.settle()
    got = [name_of(s.get("model")) for s in started(w, node)]
    assert got == want, f"the attempts of {node} ran on {got}, not {want}"


@then('"{node:Name}" succeeded, and no question was raised')
def succeeded_no_question(context, node):
    w = context.world
    info = w.node_info(node)
    asked = w.questions(node, open_only=False)
    problems = []
    if info.get("outcome") != "success" and info.get("state") not in ("succeeded", "published"):
        problems.append(f"it is {info.get('state')!r}, outcome {info.get('outcome')!r}")
    if asked:
        problems.append(f"it raised {len(asked)} questions: {[q.get('reason') for q in asked]}")
    assert not problems, f"{node}: " + "; ".join(problems)


@then('the first request of the second attempt of "{node:Name}" carries the class "{cls:Name}" and '
      '"{m:Name}"')
def second_attempt_told(context, node, cls, m):
    w = context.world
    attempts = [s.get("attempt") for s in started(w, node)]
    if len(attempts) < 2:
        raise AssertionError(f"{node} has {len(attempts)} attempts, not two")
    second = attempts[1]
    model = w.node.get("model")
    got = [e for e in ctx.step_requests(w.invocations(model)) if ctx.attempt_of(e, node) == second]
    if not got:
        raise AssertionError(f"{model} received no request of {second}, the second attempt of {node}")
    text = ctx.raw(got[0]).decode("utf-8", "replace")
    missing = [x for x in (cls, m) if x not in text]
    assert not missing, (f"the first request of {second} does not carry {missing}: "
                         f"{json.dumps(ctx.messages(got[0]))[:800]}")


@then('"{job:Name}" is rejected, naming "{field:Name}"')
def job_rejected_naming(context, job, field):
    """The scenario's "rejected" is admission's outcome `refused`, as BS-72's step reads it."""
    w = context.world
    o = (w.answer or [{}])[-1]
    assert o.get("kind") == "Job" and o.get("name") == job and o.get("outcome") == "refused", (
        f"drome answered {job} {o.get('outcome')!r}, with the reasons {o.get('reasons')!r}; the "
        f"scenario expects it rejected, naming {field}")
    assert field in json.dumps(o.get("reasons")), (
        f"drome rejected {job} with the reasons {o.get('reasons')!r}, which do not name {field}")
