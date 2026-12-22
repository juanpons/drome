# SPDX-License-Identifier: Apache-2.0
"""The most tokens one response may hold (area 1.8; ARCHITECTURE.md, "drome's API, from area 1.8"):
a node's `budget.maxTokens`, sent as `max_tokens` with each of its step requests and with no
other request; no limit when a node declares none; a response cut at its length ending the
attempt `capability`; and a limit beyond the Model's window refused at admission.

What drome sent is read from what tm received, each request told to a node by its `user`, the
attempt it is for (support/limits.py); what drome recorded, from view(show='log') and the artifacts
its records name.

- **BS-395's two nodes** are the two-node job of test/steps/artifacts.py, each then declared an
  agent node on tm (test/steps/jobs.py): the first, n1, is the scenario's node and the job's
  result, and n2 runs beside it, following the same script on a route of tm's of its own
  (World.beside), so that each makes the same calls and only n1's budget forces a summary.
- **BS-397's job** is one node, n1, a derivation on tm with no tool, submitted as area 8.1's steps
  submit theirs: drome's answer is kept for "the job is admitted" (test/steps/exports.py) and
  "the job is rejected, the reason naming the node" (test/steps/roles.py), and an admitted job
  runs until its node ends.
- **BS-936's tm2** is a test model whose Model declares `responseLimit` (World.response_limits), and
  **BS-937's Model** area 1.11's registration on Claude Code's wire with `responseLimit` beside;
  drome's answer is read by test/steps/finished.py's "it is refused, the reason naming …".
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import claude_code as cc  # noqa: E402
from support import context as ctx  # noqa: E402
from support import limits as lm  # noqa: E402
from support import roles as rl  # noqa: E402
from support import types  # noqa: E402,F401

JOB, NODE = "j1", "n1"  # BS-397's job and its one node


def of_model(w, model):
    if model not in w.models or model not in w.doubles:
        raise AssertionError(f"{model} is not a test model of this scenario")


def no_problems(problems, what):
    assert not problems, f"of {what}: " + "; ".join(problems)


# --- what a node declares, and what tm answers


@given('"{node:Name}" declares a maximum of {n:d} tokens per response')
def declares_max_tokens(context, node, n):
    lm.declare(context.world, node, n)


@given('"{model:Name}" answers with {n:d} tokens of text and the finish reason "{reason:Name}"')
def answers_cut(context, model, n, reason):
    """One response of n tokens of text, as the gateway counts them (3n ASCII bytes that need no
    escaping, with a marker of its own), whose last chunk's finish_reason is `reason`, then
    [DONE]. Every attempt is answered so, its first request being its step 0."""
    w = context.world
    of_model(w, model)
    if model != w.model():
        raise AssertionError(f"{w.node_name} runs on {w.model()}, not {model}")
    marker = w.marker("M-CUT")
    text = ctx.filler(f"cut {marker} ", n * 3)
    w.script = [{"chunks": lm.cut_chunks(text)}]
    if reason != "length":
        w.script[0]["chunks"][-1]["choices"][0]["finish_reason"] = reason
    w.limits["cut"] = {"model": model, "text": text, "reason": reason}


# --- BS-936 and BS-937: the field a Model names for its limit (FS-945, FS-946)


@given('the test model "{model:Name}" is registered, declaring the response limit "{field:Name}"')
def test_model_with_response_limit(context, model, field):
    """A tm like any other, its Model declaring `field` as its `responseLimit`: a drome that does
    not build fixes-18 refuses the field, and the scenario fails there."""
    w = context.world
    if field not in lm.LIMITS:
        raise AssertionError(f"{field!r} is none of the response limits {lm.LIMITS}")
    w.response_limits[model] = field
    w.register_model(model)


@when('a Model at "{endpoint:Name}" declaring the response limit "{field:Name}" is applied')
def model_with_response_limit_applied(context, endpoint, field):
    """A Model on Claude Code's wire as area 1.11 declares one, with `responseLimit` beside: drome's
    answer is kept for "it is refused, the reason naming …" (test/steps/finished.py)."""
    w = context.world
    if endpoint != lm.CC:
        raise AssertionError(f"the step applies a Model at {lm.CC}, not {endpoint}")
    manifest = cc.registration(lm.CC_MODEL, endpoint, cc.VERSION)
    manifest["spec"]["responseLimit"] = field
    w.api  # noqa: B018
    w.limits["applied"] = {"manifest": manifest, "answer": w.submit([manifest])[0]}


@then('no request "{model:Name}" received carries "{field:Name}"')
def no_request_carries(context, model, field):
    """Every request the model received, of any node and purpose, at least one."""
    w = context.world
    of_model(w, model)
    if field not in lm.LIMITS:
        raise AssertionError(f"{field!r} is none of the response limits {lm.LIMITS}")
    got = w.doubles[model].received()
    if not got:
        raise AssertionError(f"{model} received no request")
    no_problems([f"request {e.get('n')} carries {field} {(e.get('body') or {})[field]}"
                 for e in got if field in (e.get("body") or {})],
                f"the {len(got)} requests {model} received")


# --- BS-397: a limit beyond the window


@when('a job whose node on "{model:Name}" declares a maximum of {n:d} tokens per response is '
      'submitted')
def job_with_limit_submitted(context, model, n):
    w = context.world
    of_model(w, model)
    w.job_name = w.job_name or JOB
    w.node_name = w.node_name or NODE
    w.node = {"kind": "derivation", "tools": [], "model": model}
    lm.declare(w, w.node_name, n)
    w.complete_nodes()
    w.script_model()
    got = w.submit([w.job_manifest()])[0]
    rl.state(w)["answer"] = {"object": got}
    rl.state(w)["expect"] = []
    w.job_id = got.get("job") if got.get("outcome") == "admitted" else None
    if w.job_id:
        w.on_admitted(w.api)
        w.settle()


# --- BS-395: what each request carries


@then('every step request of "{node:Name}" that "{model:Name}" received carries the response limit '
      '"{limit:Name}" of {n:d}')
def step_requests_carry_limit(context, node, model, limit, n):
    w = context.world
    of_model(w, model)
    if limit not in lm.LIMITS:
        raise AssertionError(f"{limit!r} is none of the response limits {lm.LIMITS}")
    w.node_spec(node)
    got = [e for e in lm.requests_of(w, node, [model]) if not lm.is_summary(e)]
    if not got:
        raise AssertionError(f"{model} received no step request of {node}, whose attempts are "
                             f"{lm.attempts(w, node)}")
    problems = [f"step request {e['n']} carries {lm.limits(e) or 'no response limit'}"
                for e in got if lm.limits(e).get(limit) != n]
    no_problems(problems, f"the {len(got)} step requests of {node}, each expected to carry "
                          f"{limit} {n}")


@then('no summary request of "{node:Name}" carries a response limit')
def no_summary_carries_limit(context, node):
    """At least one, since the scenario's budget forced one (FS-452)."""
    w = context.world
    w.node_spec(node)
    got = [e for e in lm.requests_of(w, node) if lm.is_summary(e)]
    if not got:
        raise AssertionError(f"no test model received a summary request of {node}")
    no_problems([f"summary request {e['n']} carries {lm.limits(e)}" for e in got if lm.limits(e)],
                f"the {len(got)} summary requests of {node}")


@then('no request of "{node:Name}" carries a response limit')
def no_request_carries_limit(context, node):
    """Step and summary requests alike, at least one."""
    w = context.world
    w.node_spec(node)
    got = lm.requests_of(w, node)
    if not got:
        raise AssertionError(f"no test model received a request of {node}, whose attempts are "
                             f"{lm.attempts(w, node)}")
    no_problems([f"request {e['n']} carries {lm.limits(e)}" for e in got if lm.limits(e)],
                f"the {len(got)} requests of {node}")


# --- BS-396: what drome recorded of a response cut at its length


@then('the response "{model:Name}" sent is recorded, with the finish reason "{reason:Name}"')
def response_recorded_with_finish(context, model, reason):
    """Of the first step request of the node's first attempt: its call's one `response` record is
    not an error, and its content is the bytes tm sent, whole; its settlement's stored output
    holds the text tm sent and `finishReason` `reason`."""
    w = context.world
    of_model(w, model)
    cut = w.limits.get("cut") or {}
    if cut.get("model") != model:
        raise AssertionError(f"the scenario scripted no response of {model} to compare with")
    node = w.node_name
    log = w.log()
    ids = lm.attempts(w, node, log)
    if not ids:
        raise AssertionError(f"the job log records no attempt of {node}")
    a = ids[0]
    calls = lm.model_calls(log, a, "step")
    if not calls:
        raise AssertionError(f"the job log records no step request of the attempt {a} of {node}")
    call = calls[0]
    sent = [e for e in w.doubles[model].received()
            if (e.get("body") or {}).get("user") == a and not lm.is_summary(e)]
    if not sent:
        raise AssertionError(f"{model} received no step request of the attempt {a} of {node}")
    entry = sent[0]
    problems = []
    if not entry.get("completed"):
        problems.append(f"{model} did not finish its response to request {entry['n']}: it sent "
                        f"{entry.get('sent')} chunks of {len(entry.get('chunks') or [])}")
    responses = log.responses(call)
    if len(responses) != 1:
        problems.append(f"the job log holds {len(responses)} response records of {call}, not 1")
    else:
        body = responses[0]["body"]
        if body.get("error"):
            problems.append(f"the response record of {call} is marked as an error: {body}")
        data = w.api.artifact(body.get("content"))
        want = lm.sent_bytes(entry)
        if data != want:
            problems.append(f"the recorded response of {call} is {len(data)} bytes, and {model} sent "
                            f"{len(want)}: recorded {data[:200]!r}")
    settled = log.settlements(call)
    if len(settled) != 1:
        problems.append(f"the job log holds {len(settled)} settlement records of {call}, not 1")
    else:
        out = lm.stored_output(w, settled[0])
        if not isinstance(out, dict):
            problems.append(f"the stored output of {call} is not a JSON object: {out!r}")
        else:
            if out.get("finishReason") != reason:
                problems.append(f"the stored output of {call} records the finish reason "
                                f"{out.get('finishReason')!r}, not {reason!r}")
            if out.get("content") != cut["text"]:
                problems.append(f"the stored output of {call} holds the text "
                                f"{str(out.get('content'))[:120]!r}, not what {model} sent")
    no_problems(problems, f"the first step request of {node}'s attempt {a}, the call {call}")
