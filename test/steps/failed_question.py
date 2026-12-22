# SPDX-License-Identifier: Apache-2.0
"""A failed node's question, its options and its end (BEHAVIOUR-SPECS.md, 4.11, BS-734 to BS-737), in
batch fixes-15: the question drome raises for a node with nothing left to try offers retry and
fail, fail fails the node, an errored Check is called an error, and the question is closed when a
newer attempt of its node starts.

How the scenarios are set up is support/failed_question.py's docstring. BS-257's Givens, "drome
handles the failure" and "has no attempt besides the failed one" are area 1.5's
(steps/failures.py).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import failed_question as fq  # noqa: E402
from support import types  # noqa: E402,F401


def no_problems(problems, what):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- BS-734: the options


@then('"{node:Name}" has exactly {n:d} open question, addressed to a person, with the options "{a:Name}" '
      'and "{b:Name}"')
def question_with_options(context, node, n, a, b):
    w = context.world
    fq.require(w)
    qs = fq.open_questions(w, node)
    to = [q.get("addressedTo") for q in qs]
    assert len(qs) == n and all(t == "person" for t in to), (
        f"{node} has {len(qs)} open questions, addressed to {to}; the scenario expects {n}, each to a person")
    got = fq.option_names(fq.text_of(w, qs[0]["question"]).get("options"))
    assert sorted(map(str, got)) == sorted([a, b]), f"the question {qs[0]['question']} offers {got}, not {a} and {b}"
    w.that_question = qs[0]


# --- BS-735: the answer


@when('"{who:Name}" answers the question of "{node:Name}" with "{text:Name}"')
def answers_with(context, who, node, text):
    w = context.world
    fq.answer(w, who, node, text)
    w.settle()


@then('"{node:Name}" is failed with class "{cls:Name}", its reason naming the question, and has no attempt '
      'besides the failed one')
def failed_by_answer(context, node, cls):
    w = context.world
    fq.require(w)
    qid = fq.state(w).get("question")
    if not qid:
        raise AssertionError("no question was answered before this step")
    fq.wait_state(w, node, "failed")
    got, klass, text = fq.node_failure(w, node)
    problems = [] if got == "failed" else [f"its state is {got!r}, not failed"]
    if klass != cls:
        problems.append(f"its class is {klass!r}, not {cls}")
    if qid not in text:
        problems.append(f"its reason does not name the question {qid}")
    started = w.log().attempts_of(node)
    if len(started) != 1:
        problems.append(f"it has {len(started)} attempts: {[s.get('attempt') for s in started]}")
    no_problems(problems, f"{node}, as drome gives it: {text[:1200]}")


@then('"{node:Name}" has a second attempt')
def has_second_attempt(context, node):
    w = context.world
    fq.require(w)
    try:
        w.wait_attempt(node, 2)
    except AssertionError:
        raise AssertionError(f"{node} has the attempts {[s.get('attempt') for s in w.log().attempts_of(node)]}, "
                             f"not a second one after the answer {fq.state(w).get('answered')}") from None


# --- BS-736: an errored Check


@given('the output contract of "{node:Name}" is a Check that exits {code:d} and writes "{m:Name}"')
def check_exits_writing(context, node, code, m):
    w = context.world
    if code != 3:
        raise AssertionError(f"area 3.3's executable Check is made to exit 3 here, not {code}")
    fq.errored_check(w, node, w.marker(m))


@when('"{node:Name}" emits an output and drome handles the failure')
def emits_and_handles(context, node):
    w = context.world
    if node != w.node_name:
        raise AssertionError(f"the scenario's node is {w.node_name}, not {node}")
    w.run()


@then('the reason of the failed attempt of "{node:Name}" names the Check, and holds "{a:Name}" and '
      '"{m:Name}", and not "{b:Name}"')
def errored_reason(context, node, a, m, b):
    w = context.world
    fq.require(w)
    texts = fq.attempt_reason(w, node)
    assert texts, f"no attempt of {node} failed"
    text = " ".join(texts)
    no_problems(fq.reason_problems(text, fq.CHECK, [a, w.marker(m)], b), f"the reason {text[:800]!r}")
    fq.state(w)["holds"] = ([a, w.marker(m)], b)


@then('the question of "{node:Name}" says the same in its "{field:Name}"')
def question_says_same(context, node, field):
    w = context.world
    holds, not_holds = fq.state(w).get("holds") or (None, None)
    if holds is None:
        raise AssertionError("the attempt's reason was not read before this step")
    q = fq.the_question(w, node)
    text = str(fq.text_of(w, q["question"]).get(field) or "")
    no_problems(fq.reason_problems(text, fq.CHECK, holds, not_holds), f"the {field} of {q['question']}, {text[:800]!r}")


# --- BS-737: the question closed by a newer attempt


@given('"{name:Name}" is a derivation node with the model "{model:Name}" that declares no escalation pool, '
       'reading "{src:Name}"')
def node_reading(context, name, model, src):
    w = context.world
    if w.node_name is None:
        w.job_name, w.node_name = "j1", name
    if name != w.node_name:
        raise AssertionError(f"the job's node is {w.node_name}, not {name}")
    fq.ensure_tm(w, model)
    w.node = {}
    fq.route(w, src, [{"content": f"first output of {src}"}, {"content": f"second output of {src}"}])
    fq.state(w)["reads"] = (name, src)
    w.inputs[name] = [src]
    w.result = name


@given('the attempt of "{node:Name}" fails with class "{cls:Name}", and "{same:Name}" has an open question')
def reader_fails_and_asks(context, node, cls, same):
    w = context.world
    if same != node or fq.state(w).get("reads", (None,))[0] != node:
        raise AssertionError(f"the scenario's reading node is {fq.state(w).get('reads')}, not {node}")
    fq.route(w, node, [fq.fail_step(cls, f"{node} cannot do this")])
    w.ensure_applied()
    try:
        w.wait_for(f"{node} with an open question", lambda: fq.open_questions(w, node))
    except AssertionError:
        raise AssertionError(f"{node} has no open question: its state is {w.node_info(node).get('state')!r}, "
                             f"its attempts {[s.get('attempt') for s in w.log().attempts_of(node)]}") from None
    fq.state(w)["question"] = fq.open_questions(w, node)[0]["question"]


@when('the output of "{src:Name}" is superseded, and a new attempt of "{node:Name}" starts')
def superseded_and_new_attempt(context, src, node):
    w = context.world
    before = len(w.log().attempts_of(node))
    w.api.rederive(w.job_id, src)
    try:
        fq.state(w)["new_attempt"] = w.wait_attempt(node, before + 1)
    except AssertionError:
        raise AssertionError(f"after {src} was derived again, {node} started no attempt besides "
                             f"{[s.get('attempt') for s in w.log().attempts_of(node)]}") from None
    w.settle()


@then('"{node:Name}" has no open question, and no reader is offered the earlier one')
def no_question_left(context, node):
    w = context.world
    fq.require(w)
    qid = fq.state(w)["question"]
    problems = []
    left = fq.open_questions(w, node)
    if left:
        problems.append(f"it has the open questions {[q.get('question') for q in left]}")
    where = fq.offered_anywhere(w, qid)
    if where:
        problems.append(f"{qid} is still offered in {where}")
    no_problems(problems, node)


@then('the log records that the question was closed, naming the new attempt')
def question_closed_record(context):
    w = context.world
    fq.require(w)
    qid, new = fq.state(w)["question"], fq.state(w).get("new_attempt")
    got = fq.closed_records(w, qid)
    assert got, f"the job log holds no closed record of {qid} with the reason superseded"
    assert any(b.get("by") == new for b in got), f"the question-closed records of {qid}, {got}, do not name {new}"
