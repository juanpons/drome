# SPDX-License-Identifier: Apache-2.0
"""Approvals: a node's approval mode, "ta", the test approver, and the questions an act raises.

"ta" is the tests' own user, named in the job's policy as its one approver, answering through
drome's API (ARCHITECTURE.md, "Answering an approval"). Until area 4.2 nothing tells an
approver there is a question: ta looks at view(show='state'), as the owner would."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import types  # noqa: E402,F401
from support.records import sha256, written  # noqa: E402

TA = "ta"


def of_ta(who):
    if who != TA:
        raise AssertionError(f"the scenario's approver is {TA}, not {who}")


def of_node(w, node):
    return w.node_spec(node)


# --- approval modes


@given('"{node:Name}" declares the approval mode "{mode:Name}"')
def approval_mode(context, node, mode):
    w = context.world
    of_node(w, node)["approval"] = {"mode": mode}
    w.approvals_by_me()


@given('"{node:Name}" declares the approval mode "preApproved" for "{tool:Name}" at target '
       '"{target:Name}" with a count of {n:d}')
def pre_approved(context, node, tool, target, n):
    w = context.world
    of_node(w, node)["approval"] = {"mode": "preApproved", "tools": [tool], "targets": [target],
                                    "count": n}
    w.approvals_by_me()


@given('"{node:Name}" declares no approval')
def no_approval(context, node):
    """Its manifest has no `approval` (World.complete_nodes adds none of its own): what an act of a
    reserved risk class does then is FS-942's."""
    of_node(context.world, node).pop("approval", None)


@given('"{node:Name}" declares the approval mode "preApproved" for "{tool:Name}" with a count of '
       '{n:d} and no targets')
def pre_approved_by_count(context, node, tool, n):
    """A pre-approval bounded by count alone (FS-943), as SCHEMA.yaml allows it since
    specs-fixes-18-v1."""
    w = context.world
    of_node(w, node)["approval"] = {"mode": "preApproved", "tools": [tool], "count": n}
    w.approvals_by_me()


# --- how ta answers


def answers(w, how):
    """With "none", the policy declares an empty list of approvers: absent, the owner would answer
    from area 8.3 (FS-429), and the tests' user is the owner (FS-36, `specs-8.3-v3`)."""
    w.approver = how
    if how == "none":
        if w.policy is None:
            w.policy = {}
        w.policy["approvers"] = []


@given('"{who:Name}" does not answer')
def ta_silent(context, who):
    of_ta(who)
    answers(context.world, None)


@given('"{who:Name}" answers "{answer:Name}"')
def ta_answers(context, who, answer):
    of_ta(who)
    if answer not in ("allow", "deny"):
        raise AssertionError(f"ta answers allow or deny through the client, not {answer!r}")
    answers(context.world, answer)


@given('"{who:Name}" answers with an error')
def ta_errs(context, who):
    of_ta(who)
    answers(context.world, "error")


@given('"{who:Name}" answers with a malformed answer')
def ta_malformed(context, who):
    of_ta(who)
    answers(context.world, "malformed")


@given('"{who:Name}" answers nothing, its policy declaring an empty list of approvers')
def ta_absent(context, who):
    of_ta(who)
    answers(context.world, "none")


@given('"{who:Name}" allows every approval it is asked for')
def ta_allows_all(context, who):
    of_ta(who)
    answers(context.world, "allow")


# --- a node waiting for an approval


@given('"{node:Name}" is blocked on the approval of call "{call:Name}" to "{tool:Name}"')
def blocked_on_approval(context, node, call, tool):
    w = context.world
    if node != w.node_name:
        raise AssertionError(f"the job has no node {node}")
    w.declare_call(call, tool)
    w.approver = None
    w.ensure_applied()
    w.wait_for(f"{node} blocked on the approval of {call}",
               lambda: w.node_state() == "blocked" and w.question_for(call))


@when('"{who:Name}" allows "{call:Name}"')
def ta_allows(context, who, call):
    of_ta(who)
    w = context.world
    qs = w.question_for(call)
    if len(qs) != 1:
        raise AssertionError(f"the job log holds {len(qs)} approval questions for {call}, not 1")
    w.answer_question(qs[0]["body"]["question"], "allow")
    w.settle()


# --- questions


def one_open_question(w, node, n):
    qs = w.questions(node)
    assert len(qs) == n, f"{node} has {len(qs)} open questions: {qs}; the scenario expects {n}"
    return qs[0] if n == 1 else None


@then('"{node:Name}" has exactly {n:d} open question, naming "{call:Name}"')
@then('"{node:Name}" has exactly {n:d} open questions, naming "{call:Name}"')
def open_question_naming(context, node, n, call):
    w = context.world
    q = one_open_question(w, node, n)
    call_id = w.call_id(call)
    names = (q or {}).get("names") or {}
    assert names.get("call") == call_id, (f"the open question of {node} names {names}, not the "
                                          f"call {call} ({call_id})")


@then('"{node:Name}" has exactly {n:d} open question, carrying the reason "{reason:Name}"')
@then('"{node:Name}" has exactly {n:d} open questions, carrying the reason "{reason:Name}"')
def open_question_reason(context, node, n, reason):
    """view(show='state') gives a question's id; what it carries is in its record in the log, and its
    written text in the store, by the record's `text` (OQ-22)."""
    w = context.world
    q = one_open_question(w, node, n)
    recs = [r for r in w.log().kind("question") if r["body"].get("question") == q.get("question")]
    if not recs:
        raise AssertionError(f"the job log holds no record of the question {q.get('question')}")
    body = [recs[0]["body"], written(w.api, recs[0])]
    assert reason in json.dumps(body, ensure_ascii=False), (
        f"the question {q.get('question')} does not carry the reason {reason!r}: {body}")


@then('no approval question was raised for "{c1:Name}" or "{c2:Name}"')
def no_question_for(context, c1, c2):
    w = context.world
    log = w.log()
    for call in (c1, c2):
        w.call(call)
        found = w.question_for(call, log)
        assert not found, f"{len(found)} approval questions were raised for {call}"
        # A question not raised says nothing about a call never reached: it was made.
        assert w.intent_of(call, log) is not None, (
            f"the job log holds no intent record for {call}, so it was never made and its "
            "question's absence shows nothing")


@then('{n:d} approval question was raised for each of "{a:Name}", "{b:Name}" and "{c:Name}"')
@then('{n:d} approval questions were raised for each of "{a:Name}", "{b:Name}" and "{c:Name}"')
def n_questions_each(context, n, a, b, c):
    w = context.world
    log = w.log()
    got = {call: len(w.question_for(call, log)) for call in (a, b, c)}
    assert all(v == n for v in got.values()), (
        f"approval questions raised: {got}; the scenario expects {n} for each")


# --- after an allow (FS-374)


@then('the arguments "{tool:Name}" received for "{call:Name}" have the digest the approval of '
      '"{same:Name}" records')
def arguments_have_approved_digest(context, tool, call, same):
    if same != call:
        raise AssertionError(f"the step compares one call: {call} and {same}")
    w = context.world
    log = w.log()
    qs = [r["body"]["question"] for r in w.question_for(call, log)]
    approvals = [r["body"] for r in log.kind("answer") if r["body"].get("question") in qs]
    digests = [a.get("digest") for a in approvals if a.get("digest")]
    if len(digests) != 1:
        raise AssertionError(f"the job log holds {len(digests)} answers with a digest for the "
                             f"approval of {call}: {approvals}")
    digest = digests[0]
    data = w.api.artifact(digest)
    assert sha256(data) == digest, f"the artifact {digest} has the digest {sha256(data)}"
    approved = w.artifact_json(digest)
    call_id = w.call_id(call, log)
    received = [e for e in w.invocations(tool) if call_id in e["calls"]]
    if not received:
        raise AssertionError(f"{tool} received no invocation for {call} ({call_id})")
    for e in received:
        assert e.get("arguments") == approved, (
            f"{tool} received {e.get('arguments')} for {call}; the approval records the digest "
            f"of {approved}")


@then('a new attempt of "{node:Name}" starts')
def new_attempt_starts(context, node):
    """An attempt of the node that started after the allowed call was settled; or, where no
    approval was allowed, after the answer to a question the node raised (FS-212, area 4.2),
    a concern's among them, which names the call it stopped (BS-448)."""
    w = context.world
    log = w.log()
    allowed = [r["body"]["question"] for r in log.kind("answer")
               if written(w.api, r).get("answer") == "allow"]
    calls = [(r["body"].get("names") or {}).get("call") for r in log.kind("question")
             if r["body"].get("question") in allowed]
    settled = [r["seq"] for c in calls for r in log.settlements(c)]
    what = "the allowed call was settled"
    if not settled:
        mine = {r["body"].get("question") for r in log.kind("question")
                if r["body"].get("node") == node}
        settled = [r["seq"] for r in log.kind("answer") if r["body"].get("question") in mine]
        what = f"a question of {node} was answered"
    if not settled:
        raise AssertionError(f"no allowed call was settled (allowed questions {allowed}), and no "
                             f"question of {node} was answered, so nothing can have started after one")
    # A resolver's attempt is not an attempt of the node, whatever node its record names (4.2).
    later = [r for r in log.kind("attempt-started")
             if r["body"].get("node") == node and not r["body"].get("resolves")
             and r["seq"] > min(settled)]
    assert later, f"no attempt of {node} started after {what}"
    w.that_attempt = later[0]["body"]["attempt"]


@then('its first request contains "{marker:Name}"')
def first_request_contains(context, marker):
    """The first request the model received once that attempt had started."""
    w = context.world
    if not w.that_attempt:
        raise AssertionError("no attempt was found before this step")
    model = w.model()
    requests = w.invocations(model)
    unread = [e["n"] for e in requests if "records" not in (e.get("log") or {})]
    assert not unread, f"{model} could not read the job log at requests {unread}"
    mine = [e for e in requests if any(
        r.get("kind") == "attempt-started" and
        (json.loads(r["body"]) if isinstance(r.get("body"), str) else r.get("body") or {})
        .get("attempt") == w.that_attempt for r in e["log"]["records"])]
    assert mine, f"{model} received no request once {w.that_attempt} had started"
    text = json.dumps(mine[0]["body"], ensure_ascii=False)
    assert marker in text, f"the first request of {w.that_attempt} does not contain {marker}"
