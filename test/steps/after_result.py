# SPDX-License-Identifier: Apache-2.0
"""Effects after the result (BEHAVIOUR-SPECS.md, 5.16; ARCHITECTURE.md, "drome's API, from area
5.16"): a job whose result passes is decided at once, but ends only when what reads its result has
ended, and its receipt says how that went.

The world is support/after.py's: j1, its result p1 a program node read by e1, the effect agent on
tm, beside n2, a program node with no edge to or from p1. Order is read from the job log's `seq`.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import after as af  # noqa: E402
from support import types  # noqa: E402,F401
from support import views as vw  # noqa: E402

# --- the Background


@given('a job "{job:Name}" with the nodes "{a:Name}", "{b:Name}" and "{c:Name}" whose result is '
       '"{result:Name}"')
def job_of_three(context, job, a, b, c, result):
    af.three_nodes(context.world, job, [a, b, c], result)


@given('the acceptance contract of "{job:Name}" is the check "{check:Name}" alone, which passes '
       'every output')
def contract_passes_every_output(context, job, check):
    af.contract_alone(context.world, job, check)


# --- BS-461: discharged once the effect after the result has ended


@given('"{node:Name}" reads no output of "{job:Name}" and no node reads its output')
def reads_nothing_and_unread(context, node, job):
    w = context.world
    af.of_job(w, job)
    af.independent(w, node)


@given('"{node:Name}" is still running when the output of "{src:Name}" is published')
def running_at_publication(context, node, src):
    af.still_running_at_publication(context.world, node, src)


@given('"{node:Name}" is held running after it starts')
def held_after_start(context, node):
    af.held_running(context.world, node)


@when('a follow of the status of "{job:Name}" is started')
def follow_started(context, job):
    """Through the Python library, once the result is published; then the follower is given
    ATTACHED seconds to attach."""
    w = context.world
    af.of_job(w, job)
    w.ensure_applied()
    follower = vw.Follower(w, vw.LIB, w.job_id)
    w.watchers.append(follower)
    af.state(w)["follower"] = follower
    follower.thread.join(vw.ATTACHED)


@when('"{node:Name}" is released and runs to its end')
def released_runs_to_end(context, node):
    w = context.world
    af.released_and_ended(w, node, af.state(w).get("follower"))


@then('the acceptance decision of "{job:Name}" is recorded "{decision:Name}" before the attempt of '
      '"{node:Name}" starts')
def decided_before_start(context, job, decision, node):
    w = context.world
    af.of_job(w, job)
    af.problems_or_none(af.order_problems(w.log(), decision, node))


@then('"{node:Name}" is recorded "{outcome:Name}" at the decision')
def recorded_at_decision(context, node, outcome):
    """Its node record ending it follows the accepting decision, and comes before the node after
    the result, held, was let go; and view(show='state') gives it that outcome."""
    w = context.world
    at = af.state(w).get("at release") or {}
    problems = af.at_decision_problems(w.log(), node, outcome, at.get("seq"))
    info = w.node_info(node)
    if outcome not in (info.get("state"), info.get("outcome")):
        problems.append(f"view(show='state') gives {node} the state {info.get('state')!r} and the "
                        f"outcome {info.get('outcome')!r}")
    af.problems_or_none(problems)


@then('"{job:Name}" is recorded "{outcome:Name}" only after "{node:Name}" is recorded '
      '"{node_outcome:Name}"')
def recorded_only_after(context, job, outcome, node, node_outcome):
    """view(show='state') gives the job `outcome`; its log's one record of an outcome, `outcome`,
    follows the node record ending `node`; and when `node` was let go the job had none."""
    w = context.world
    af.of_job(w, job)
    problems = af.only_after_problems(w.log(), outcome, node, node_outcome)
    at = af.state(w).get("at release") or {}
    if at.get("outcome"):
        r = at["outcome"]
        problems.append(f"{job} was already recorded {r['kind']} at seq {r['seq']} when {node} was "
                        "let go")
    got = w.job() or {}
    if outcome not in (got.get("state"), got.get("outcome")):
        problems.append(f"view(show='state') gives {job} the state {got.get('state')!r} and the "
                        f"outcome {got.get('outcome')!r}")
    af.problems_or_none(problems)


@then('the follow ends only after "{job:Name}" is recorded "{outcome:Name}"')
def follow_ends_after(context, job, outcome):
    """The follow had not ended when the node after the result was let go; it has ended now, and
    the job's outcome as drome read it the moment the stream closed is `outcome`."""
    w = context.world
    af.of_job(w, job)
    s = af.state(w)
    follower = s.get("follower")
    if follower is None:
        raise AssertionError("no follow was started before this step")
    problems = []
    if (s.get("at release") or {}).get("follow ended"):
        problems.append(f"the follow had ended before the node after the result was let go, having "
                        f"given {len(follower.received())} messages")
    if s.get("follow problem"):
        problems.append(s["follow problem"])
    elif not follower.done:
        problems.append("the follow has not ended")
    elif follower.outcome_at_end != outcome:
        problems.append(f"the follow ended while {job}'s outcome was {follower.outcome_at_end!r}, "
                        f"not {outcome!r}")
    af.problems_or_none(problems)



# --- fixes-7 (BS-465): what a node after the result reads is not cancelled at the decision
# "n2 runs to its end" is area 4.7's wording, defined in test/steps/jobs.py, which hands a node of
# this area held running to support/after.py.


@then('the attempt of "{node:Name}" starts only after the output of "{src:Name}" is published')
def starts_after_published(context, node, src):
    w = context.world
    w.node_spec(node), w.node_spec(src)
    af.problems_or_none(af.started_after_problems(w.log(), node, src))

# --- the receipt (FS-508)


def receipt_lists(w, job, says, node, outcome, cls=None, reason=False, by=None):
    af.of_job(w, job)
    receipt = af.receipt(w)
    problems = []
    if receipt.get("outcome") != says:
        problems.append(f"the receipt says {receipt.get('outcome')!r}, not {says!r}")
    problems += af.entry_problems(receipt, node, outcome, cls=cls, reason=reason, by=by, log=w.log())
    af.problems_or_none(problems)


@then('the receipt of the result of "{job:Name}" says "{says:Name}" and lists "{node:Name}" after '
      'the result with the outcome "{outcome:Name}"')
def receipt_lists_outcome(context, job, says, node, outcome):
    receipt_lists(context.world, job, says, node, outcome)


@then('the receipt of the result of "{job:Name}" says "{says:Name}" and lists "{node:Name}" after '
      'the result with the outcome "{outcome:Name}", its class "{cls:Name}" and a reason')
def receipt_lists_failure(context, job, says, node, outcome, cls):
    receipt_lists(context.world, job, says, node, outcome, cls=cls, reason=True)


@then('the receipt of the result of "{job:Name}" says "{says:Name}" and lists "{node:Name}" after '
      'the result with the outcome "{outcome:Name}" by "{by:Name}"')
def receipt_lists_cancelled(context, job, says, node, outcome, by):
    receipt_lists(context.world, job, says, node, outcome, by=by)


# --- BS-462: a failure after the result is reported


@given('"{node:Name}" has ended "{outcome:Name}"')
def node_has_ended(context, node, outcome):
    af.has_ended(context.world, node, outcome)


@given('"{model:Name}" responds to "{node:Name}" with an answer that fails its output contract, with '
       'no escalation pool')
def answer_fails_contract(context, model, node):
    af.fails_contract(context.world, model, node)


@given('the questions of "{job:Name}" expire at once with the action "{action:Name}"')
def questions_expire_at_once(context, job, action):
    af.questions_expire(context.world, job, action)


# --- BS-463: the deadline after the result


@given('"{node:Name}" is blocked on a question addressed to a person')
def blocked_on_person(context, node):
    """An approval of the acts tool the node is granted, never answered (support/after.py)."""
    w = context.world
    tools = [t for t in w.node_spec(node).get("tools") or [] if w.classes.get(t) == "acts"]
    if len(tools) != 1:
        raise AssertionError(f"{node} is granted {len(tools)} acts tools, not one: {tools}")
    af.blocked_on_approval(w, node, tools[0], af.wait_blocked)



@then('"{job:Name}" is recorded "{outcome:Name}", not "{other:Name}"')
def recorded_not(context, job, outcome, other):
    w = context.world
    af.of_job(w, job)
    got = w.job() or {}
    problems = []
    if outcome not in (got.get("state"), got.get("outcome")):
        problems.append(f"view(show='state') gives {job} the state {got.get('state')!r} and the "
                        f"outcome {got.get('outcome')!r}, not {outcome!r}")
    log = w.log()
    if not log.kind(outcome):
        problems.append(f"the log of {job} holds no {outcome} record")
    if log.kind(other):
        problems.append(f"the log of {job} holds {len(log.kind(other))} {other} records: "
                        f"{[r['body'] for r in log.kind(other)]}")
    af.problems_or_none(problems)
