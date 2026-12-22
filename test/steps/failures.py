# SPDX-License-Identifier: Apache-2.0
"""Failure classes and recovery (area 1.5): the facts that give a class, what a task may claim,
retries, escalation, spend, the loop detector, checkpoints, stalled units, and the questions that
follow (ARCHITECTURE.md, "drome's API, from area 1.5").

A class is read from the attempt's attempt-ended record — `class`, `classSource`,
`evidenceRecords` — and from view(show='state'); a new attempt's lineage from its attempt-started
record's `model`, `replaces` and `recovery`. Each test model is a tm of its own: the node's is
scripted as in earlier areas, any other through World.model_scripts, and each fault or usage a
scenario sets on one through World.model_setup.
"""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles.tm import text_of  # noqa: E402
from support import context as ctx  # noqa: E402
from support import programs, renamed, tls, types  # noqa: E402,F401
from support.records import moment, name_of  # noqa: E402
from support.world import DEFAULT_ARGS, SETTLE_WAIT, UNIT_WAIT  # noqa: E402

# A price is made exact through the usage tm reports: USAGE_TOKENS prompt tokens a response, at
# the price per million that makes them the scenario's dollars. A request priced from drome's
# own count instead, one token per 3 bytes, holds far more than USAGE_TOKENS, so costs more.
USAGE_TOKENS = 100
TIMEOUT_SECONDS = 2      # a Model's timeoutSeconds, when a scenario makes tm time out
STALL_WAIT = 60.0        # the longest an attempt is watched for its end once its unit is killed
RESOLVER_CLASSES = ("underspecified", "upstream")  # FS-105, FS-107; every other class, a person
ANSWER = "The repository is drome."


def of_model(w, model):
    if model not in w.models:
        raise AssertionError(f"{model} is not a test model of this scenario")


def of_node(w, node):
    """The scenario's node. A feature with no Background (area 1.17, whose steps are area 1.5's) has
    no job until its first Given names its node: j1 then, with that node."""
    if w.node_name is None:
        w.job_name, w.node_name = "j1", node
    if node != w.node_name:
        raise AssertionError(f"the job has no node {node}")
    return w.node


def own_tool(name):
    """drome's own tool, as a model sees it (ARCHITECTURE.md, "drome's own tools"); `end`, until
    area 4.8 `fail`, as drome offers it (support/renamed.py)."""
    if name not in ("end", "complain", "concern", "remember"):
        raise AssertionError(f"drome has no own tool {name}")
    return renamed.end_tool() if name == "end" else f"drome_{name}"


def fail_step(cls, reason):
    return {"call": {"name": renamed.end_tool(), "arguments": {"class": cls, "reason": reason}}}


def reads_tool(w):
    tools = [t for t in w.node.get("tools") or [] if w.classes.get(t) == "reads"]
    if not tools:
        raise AssertionError(f"{w.node_name} is granted no reads tool to call")
    return tools[0]


def distinct_calls(tool, n=50):
    """Calls that are never identical, so the loop detector never counts them as one."""
    return [{"call": {"name": tool, "arguments": {"q": i}}} for i in range(1, n + 1)]


def recovery(w, node):
    return of_node(w, node).setdefault("recovery", {})


def price(w, model, usd):
    """Every whole response of `model` costs `usd`: it reports USAGE_TOKENS prompt tokens, priced
    so. The model is registered again with that price."""
    of_model(w, model)
    w.prices[model] = {"inputPerMTok": usd * 1e6 / USAGE_TOKENS, "outputPerMTok": 0}
    w.model_setup.append((model, "usage", {"prompt_tokens": USAGE_TOKENS, "completion_tokens": 0}))
    w.register_model(model)


def fault(w, model, what, requests=None):
    of_model(w, model)
    body = {"fault": what}
    body.update({"requests": list(requests)} if requests else {"every": True})
    w.model_setup.append((model, "fault", body))


# --- reading classes and lineage


def attempts_started(w, node):
    """attempt-started records of `node`, in order, whole: their `at` is needed too."""
    return [r for r in w.log().kind("attempt-started") if r["body"].get("node") == node]


def failed_record(w, attempt, log=None):
    """The attempt's failed attempt-ended record: its last, since an attempt that waited for an
    approval ended blocked first (FS-38)."""
    log = log or w.log()
    ended = log.kind("attempt-ended", attempt=attempt)
    failed = [r for r in ended if r["body"].get("outcome") == "failed"]
    if not failed:
        raise AssertionError(f"attempt {attempt} has not failed: it ended "
                             f"{[r['body'].get('outcome') for r in ended] or 'never'}")
    return failed[-1]


def state_class(w, node, attempt):
    found = [x for x in w.node_info(node).get("attempts") or [] if x.get("attempt") == attempt]
    return found[0].get("class") if found else None


def class_is(w, attempt, cls, source=None):
    b = failed_record(w, attempt)["body"]
    got = (b.get("class"), b.get("classSource"))
    want = (cls, source if source is not None else got[1])
    assert got == want, (f"attempt {attempt} failed with the class {got[0]!r} from "
                         f"{got[1]!r}; the scenario expects {cls!r}"
                         + (f" from {source!r}" if source else ""))
    in_state = state_class(w, w.node_name, attempt)
    assert in_state == cls, f"view(show='state') gives attempt {attempt} the class {in_state!r}, not {cls!r}"


# --- a structural fact, one set-up each (BS-56)


def spend_cap(w):
    """The node's cap is the price of one response: the next request is one the cap has already
    been reached for (FS-108)."""
    w.node["budget"] = {"costCapUsd": 0.10}
    price(w, w.model(), 0.10)
    w.script = distinct_calls(reads_tool(w))


def loop(w):
    w.policy_of(w.job_name)["loopThreshold"] = 3
    w.script = [{"call": {"name": reads_tool(w), "arguments": dict(DEFAULT_ARGS)}}]
    w.tm_cycle = True


def unit_start(w):
    w.api.seam("unit_start_fails", count=1)


def model_timeout(w):
    """tm sends nothing for longer than the Model's timeout (ARCHITECTURE.md, "How an attempt's
    failure is classed")."""
    model = w.model()
    w.timeouts[model] = TIMEOUT_SECONDS
    w.register_model(model)
    fault(w, model, "timeout", [1])


def contract(w):
    """A final answer that is JSON, and not the object the node's contract requires."""
    w.node["output"] = {"schema": {"type": "object", "required": ["answer"]}, "strength": "schema"}
    w.final_text = '{"other": 1}'


FACTS = {
    "spend cap reached": spend_cap,
    "loop detector fired": loop,
    "unit failed to start": unit_start,
    "model timed out": model_timeout,
    "model rate-limited": lambda w: fault(w, w.model(), "429", [1]),
    "model dropped connection": lambda w: fault(w, w.model(), "drop", [1]),
    "output failed its contract": contract,
    # A server's status, with the message llama.cpp's server answers it with (issue #113).
    "model answered 500": lambda w: fault(w, w.model(), "500", [1]),
    "model answered 404": lambda w: fault(w, w.model(), "404", [1]),
    # Served over https with a self-signed certificate (issue #128, support/tls.py).
    "model's certificate untrusted": lambda w: tls.serve_https(w, w.model(), trusted=False),
}


@given('the structural fact "{fact}" holds for attempt "{attempt:Name}"')
def structural_fact(context, fact, attempt):
    w = context.world
    if fact not in FACTS:
        raise AssertionError(f"no set-up for the structural fact {fact!r}: {sorted(FACTS)}")
    if attempt not in w.attempt_aliases:
        raise AssertionError(f"the scenario never introduced the attempt {attempt}")
    FACTS[fact](w)


@when('attempt "{attempt:Name}" ends')
def attempt_ends(context, attempt):
    """The job runs until the node's first attempt has an attempt-ended record."""
    w = context.world
    if attempt not in w.attempt_aliases:
        raise AssertionError(f"the scenario never introduced the attempt {attempt}")
    w.ensure_applied()
    a = w.wait_attempt(w.node_name)
    w.attempt_aliases[attempt] = a
    w.wait_for(f"{attempt} ended", lambda: w.log().kind("attempt-ended", attempt=a), SETTLE_WAIT)


@then('attempt "{attempt:Name}" has exactly {n:d} failure class, "{cls:Name}", from source '
      '"{source:Name}"')
@then('attempt "{attempt:Name}" has exactly {n:d} failure classes, "{cls:Name}", from source '
      '"{source:Name}"')
def exactly_n_classes(context, attempt, n, cls, source):
    """One failed attempt-ended record, whose class is one value, as FS-90 counts it."""
    w = context.world
    a = w.attempt_id(attempt)
    ended = w.log().kind("attempt-ended", attempt=a)
    failed = [r["body"] for r in ended if r["body"].get("outcome") == "failed"]
    got = [(b.get("class"), b.get("classSource")) for b in failed]
    assert len(failed) == n and got == [(cls, source)] * n, (
        f"{attempt} ended {[r['body'].get('outcome') for r in ended]}, with the classes and "
        f"sources {got}; the scenario expects {n}, {cls!r} from {source!r}")
    in_state = state_class(w, w.node_name, a)
    assert in_state == cls, f"view(show='state') gives {attempt} the class {in_state!r}, not {cls!r}"


@then('the failure class record of "{attempt:Name}" references at least {n:d} evidence record')
@then('the failure class record of "{attempt:Name}" references at least {n:d} evidence records')
def references_evidence(context, attempt, n):
    """`evidenceRecords`: the seq of each record that shows the fact, every one in the log."""
    w = context.world
    log = w.log()
    rec = failed_record(w, w.attempt_id(attempt), log)
    ev = rec["body"].get("evidenceRecords")
    seqs = {r.get("seq"): r.get("kind") for r in log.records}
    if not isinstance(ev, list):
        raise AssertionError(f"the failure class record of {attempt} has evidenceRecords {ev!r}, "
                             "not a list of records")
    held = [x for x in ev if x in seqs and x != rec.get("seq")]
    assert len(held) >= n and len(held) == len(ev), (
        f"the failure class record of {attempt} references {ev}, of which the log holds "
        f"{[(x, seqs[x]) for x in held]}; the scenario expects at least {n}, all held")


@then('the failure class record of "{attempt:Name}" names the source "{source:Name}"')
def names_source(context, attempt, source):
    w = context.world
    b = failed_record(w, w.attempt_id(attempt))["body"]
    assert b.get("classSource") == source, (
        f"the failure class record of {attempt} names the source {b.get('classSource')!r}, "
        f"class {b.get('class')!r}; the scenario expects {source!r}")


@then('the failure class of attempt "{attempt:Name}" is "{cls:Name}"')
def failure_class_is(context, attempt, cls):
    w = context.world
    class_is(w, w.attempt_id(attempt), cls)


@then('the failure class of the last attempt of "{node:Name}" is "{cls:Name}"')
def last_attempt_class(context, node, cls):
    w = context.world
    started = w.log().attempts_of(node)
    if not started:
        raise AssertionError(f"the job log records no attempt of {node}")
    class_is(w, started[-1].get("attempt"), cls)


@then('attempt "{attempt:Name}" has no failure class "{cls:Name}"')
def no_failure_class(context, attempt, cls):
    w = context.world
    a = w.attempt_id(attempt)
    got = [r["body"].get("class") for r in w.log().kind("attempt-ended", attempt=a)]
    assert cls not in got, f"{attempt} ended with the classes {got}"
    in_state = state_class(w, w.node_name, a)
    assert in_state != cls, f"view(show='state') gives {attempt} the class {cls!r}"


# --- a node that fails on its own


@given('"{name:Name}" is a program node whose command exits with status {status:d} having emitted '
       'no output')
def program_exits(context, name, status):
    context.world.program(name, f"exit {status}")


@given('"{model:Name}" responds with a call to drome\'s "{own:Name}" tool with class "{cls:Name}" '
       'and reason "{reason:Name}"')
def responds_fail(context, model, own, cls, reason):
    w = context.world
    of_model(w, model)
    if model != w.model():
        raise AssertionError(f"{model} is not the model of {w.node_name}")
    w.script = [{"call": {"name": own_tool(own), "arguments": {"class": cls, "reason": reason}}}]


@given('"{model:Name}" responds with a call to drome\'s "{own:Name}" tool with class "{cls:Name}" '
       'and reason "{reason:Name}", and then a final answer')
def responds_fail_then_answer(context, model, own, cls, reason):
    """By assistant messages: the request after the call, carrying it, gets the final answer."""
    responds_fail(context, model, own, cls, reason)
    context.world.claimed = own_tool(own)


@then("the result of that call is an error")
def result_is_error(context):
    """The request after the response that made the call carries its tool message, holding a JSON
    object with "error", as drome's own tools answer an error (ARCHITECTURE.md, "drome's own
    tools area 1.3 builds")."""
    w = context.world
    tool = getattr(w, "claimed", None)
    if not tool:
        raise AssertionError("no call to one of drome's own tools was scripted before this step")
    model = w.model()
    requests = w.invocations(model)
    asked = [(e, tc) for e in requests for tc in e.get("tool_calls") or []
             if name_of(tc.get("name")) == tool]
    if not asked:
        raise AssertionError(f"{model} never responded with a call to {tool}")
    e, tc = asked[0]
    # The call was one to drome's own tool, as drome offered it, and not a tool drome refused as
    # not granted (FS-29), whose error says nothing of what the tool does with a class.
    offered = [((t or {}).get("function") or {}).get("name") for t in e["body"].get("tools") or []]
    assert tool in [name_of(n) for n in offered], (
        f"the request that asked for the call to {tool} did not offer it: its tools are {offered}")
    later = [x for x in requests if x["n"] > e["n"] and not x.get("summary")]
    assert later, f"{model} received no request after the response calling {tool}"
    msgs = [m for m in later[0]["body"].get("messages") or []
            if m.get("role") == "tool" and m.get("tool_call_id") == tc["id"]]
    assert msgs, (f"the next request, {later[0]['n']}, carries no tool message for the call to "
                  f"{tool} (tool-call id {tc['id']})")
    c = msgs[-1].get("content")
    text = "".join(p.get("text", "") for p in c if isinstance(p, dict)) if isinstance(c, list) else c
    try:
        result = json.loads(text) if isinstance(text, str) else text
    except ValueError:
        raise AssertionError(f"the result of the call to {tool} is not JSON: {text[:300]!r}")
    assert isinstance(result, dict) and result.get("error"), (
        f"the result of the call to {tool} is {result!r}, not an error")
    code = result["error"].get("code") if isinstance(result["error"], dict) else None
    assert code != "refused", (f"the call to {tool} was refused, so drome did not make it: "
                               f"{result!r}")


# --- the loop detector (FS-110, FS-95)


@given('the policy of "{job:Name}" sets a loop threshold of {n:d}')
def loop_threshold(context, job, n):
    """In area 9.2 (BS-403), the policy of a job support/agora.py builds (test/steps/agora.py)."""
    w = context.world
    if w.agora:
        from support import agora as ag
        ag.job_policy(w, job)["loopThreshold"] = n
        return
    w.policy_of(job)["loopThreshold"] = n


@given('"{model:Name}" responds with the same call to "{tool:Name}" {n:d} times')
def same_call_n_times(context, model, tool, n):
    w = context.world
    of_model(w, model)
    w.same_call = (tool, dict(DEFAULT_ARGS))
    w.script = [{"call": {"name": tool, "arguments": dict(DEFAULT_ARGS)}}] * n


@given('"{model:Name}" then responds with that call a {k:Ordinal} time together with a call to '
       '"{own:Name}" with class "{cls:Name}"')
def that_call_again_with_fail(context, model, k, own, cls):
    """One response: the same call again, and drome's own tool after it."""
    w = context.world
    of_model(w, model)
    if not getattr(w, "same_call", None) or w.script is None:
        raise AssertionError("no call was scripted before this step")
    if k != len(w.script) + 1:
        raise AssertionError(f"the call was scripted {len(w.script)} times, so the next is not "
                             f"number {k}")
    tool, args = w.same_call
    w.script = w.script + [{"calls": [
        {"name": tool, "arguments": dict(args)},
        {"name": own_tool(own), "arguments": {"class": cls, "reason": "the same call again"}}]}]


@given('"{model:Name}" responds with the call to "{tool:Name}" with arguments {args:Json} on every '
       'request')
def same_call_every_request(context, model, tool, args):
    w = context.world
    of_model(w, model)
    w.script = [{"call": {"name": tool, "arguments": args}}]
    w.tm_cycle = True


@given('"{model:Name}" responds with the call to "{tool:Name}" with arguments {a:Json} and the call '
       'with arguments {b:Json} in turn, {n:d} times')
def alternating_calls(context, model, tool, a, b, n):
    w = context.world
    of_model(w, model)
    w.script = [{"call": {"name": tool, "arguments": (a, b)[i % 2]}} for i in range(n)]


@then('"{tool:Name}" has received exactly {n:d} invocation')
@then('"{tool:Name}" has received exactly {n:d} invocations')
@then('"{tool:Name}" has received {n:d} invocation')
@then('"{tool:Name}" has received {n:d} invocations')
def received_n(context, tool, n):
    got = context.world.invocations(tool)
    assert len(got) == n, (f"{tool} received {len(got)} invocations, with the arguments "
                           f"{[e.get('arguments') for e in got][:12]}; not {n}")


@then('"{tool:Name}" has received {n:d} invocation from "{attempt:Name}"')
@then('"{tool:Name}" has received {n:d} invocations from "{attempt:Name}"')
def received_n_from(context, tool, n, attempt):
    """Invocations made for a call of `attempt`, by the intents its log names; one the log cannot
    attribute to any call counts too, so that an error is never taken for an absence."""
    w = context.world
    a = w.attempt_id(attempt)
    mine = {r["body"].get("call") for r in w.log().kind("intent", attempt=a)}
    got = [e for e in w.invocations(tool) if not e.get("calls") or set(e["calls"]) & mine]
    assert len(got) == n, (f"{tool} received {len(got)} invocations from {attempt} ({a}), with the "
                           f"arguments {[e.get('arguments') for e in got][:12]}; not {n}")


# --- retries (FS-96 to FS-99, FS-346)


def declare_retries(w, node, n, backoff=None):
    transient = recovery(w, node).setdefault("transient", {})
    transient["retries"] = n
    if backoff is not None:
        transient["backoffSeconds"] = backoff


@given('"{node:Name}" declares {n:d} transient retry')
@given('"{node:Name}" declares {n:d} transient retries')
def declares_retries(context, node, n):
    declare_retries(context.world, node, n)


@given('"{node:Name}" declares {n:d} transient retry with a base backoff of {b:d} seconds')
@given('"{node:Name}" declares {n:d} transient retries with a base backoff of {b:d} seconds')
def declares_retries_backoff(context, node, n, b):
    declare_retries(context.world, node, n, b)


@given('"{node:Name}" declares {n:d} transient retry and "{setting}"')
@given('"{node:Name}" declares {n:d} transient retries and "{setting}"')
def declares_retries_and(context, node, n, setting):
    """The setting is `key: value`, as the node's recovery declares it: "seeFailure: true"."""
    w = context.world
    key, sep, value = setting.partition(":")
    key, value = key.strip(), value.strip()
    if not sep or key != "seeFailure" or value not in ("true", "false"):
        raise AssertionError(f'"{setting}" is not "seeFailure: true" or "seeFailure: false"')
    declare_retries(w, node, n)
    recovery(w, node)["seeFailure"] = value == "true"


@given('"{node:Name}" declares {n:d} transient retry and the pool "{model:Name}"')
@given('"{node:Name}" declares {n:d} transient retries and the pool "{model:Name}"')
def declares_retries_and_pool(context, node, n, model):
    w = context.world
    declare_retries(w, node, n)
    recovery(w, node).setdefault("capability", {})["pool"] = [model]


@given('"{model:Name}" drops the connection on every request')
def drops_every(context, model):
    fault(context.world, model, "drop")


@given('"{name:Name}" is {kind:Kind} node with the model "{model:Name}" that declares no transient '
       'retries')
@given('"{name:Name}" is {kind:Kind} node with the model "{model:Name}" that declares no escalation '
       'pool')
def node_declaring_no_recovery(context, name, kind, model):
    """Granted no tool: what fails it is its model's doing. A feature with no Background (area 4.11)
    has the test model registered here."""
    w = context.world
    of_node(w, name)
    w.node = {"kind": kind, "tools": [], "model": model}
    if model == "tm" and model not in w.models:
        w.register_model(model)


@given('the policy of "{job:Name}" allows {n:d} transient retry')
@given('the policy of "{job:Name}" allows {n:d} transient retries')
def policy_retries(context, job, n):
    context.world.policy_of(job).setdefault("recovery", {})["maxTransientRetries"] = n


@then('"{node:Name}" has exactly {n:d} attempt')
@then('"{node:Name}" has exactly {n:d} attempts')
@then('"{node:Name}" has {n:d} attempt')
@then('"{node:Name}" has {n:d} attempts')
def exactly_n_attempts(context, node, n):
    """As the log records them started, and as view(show='state') gives them."""
    w = context.world
    logged = [a.get("attempt") for a in w.log().attempts_of(node)]
    state = [x.get("attempt") for x in w.node_info(node).get("attempts") or []]
    assert len(logged) == n and len(state) == n, (
        f"{node} has {len(logged)} attempts in the job log, {logged}, and {len(state)} in "
        f"view(show='state'); the scenario expects {n}")


@then('every attempt of "{node:Name}" used the model "{model:Name}" and the input references of '
      '"{attempt:Name}"')
def same_configuration(context, node, model, attempt):
    """Each attempt-started names the model; the inputs are what each attempt read as `input`."""
    w = context.world
    log = w.log()
    first = w.attempt_id(attempt)

    def inputs(a):
        return sorted(r["body"].get("artifact") for r in log.kind("read", attempt=a)
                      if r["body"].get("as") == "input")
    started = log.attempts_of(node)
    assert started, f"the job log records no attempt of {node}"
    for s in started:
        assert name_of(s.get("model")) == model, (
            f"attempt {s.get('attempt')} of {node} used the model {s.get('model')!r}, not {model}")
        assert inputs(s.get("attempt")) == inputs(first), (
            f"attempt {s.get('attempt')} of {node} read the inputs {inputs(s.get('attempt'))}, and "
            f"{attempt} read {inputs(first)}")


def gap(w, node, k):
    """Seconds from the failure of attempt k of `node` to the start of attempt k + 1, by the
    records' `at`."""
    started = attempts_started(w, node)
    if len(started) < k + 1:
        raise AssertionError(f"the job log records {len(started)} attempts of {node}, so there is "
                             f"no attempt {k + 1}")
    failed = failed_record(w, started[k - 1]["body"].get("attempt"))
    return moment(started[k]["at"]) - moment(failed["at"])


@then('the first retry started at least {s:d} seconds after "{attempt:Name}" failed')
def first_retry_after(context, s, attempt):
    w = context.world
    started = attempts_started(w, w.node_name)
    if not started or started[0]["body"].get("attempt") != w.attempt_id(attempt):
        raise AssertionError(f"{attempt} is not the first attempt of {w.node_name}")
    got = gap(w, w.node_name, 1)
    assert got >= s, f"the first retry started {got:.2f} s after {attempt} failed, not {s} s or more"


@then('the second retry started at least {s:d} seconds after the first retry failed')
def second_retry_after(context, s):
    got = gap(context.world, context.world.node_name, 2)
    assert got >= s, (f"the second retry started {got:.2f} s after the first retry failed, not "
                      f"{s} s or more")


@then('the lineage of "{node:Name}" records a retry allowance of {n:d}')
def retry_allowance(context, node, n):
    """Each retry's attempt-started records the node's allowance, in `recovery`."""
    w = context.world
    retries = [s for s in w.log().attempts_of(node) if (s.get("recovery") or {}).get("kind") == "retry"]
    assert retries, (f"no attempt of {node} is recorded as a retry: "
                     f"{[s.get('recovery') for s in w.log().attempts_of(node)]}")
    got = [s["recovery"].get("allowance") for s in retries]
    assert all(g == n for g in got), f"the retries of {node} record the allowances {got}, not {n}"


# --- escalation (FS-100 to FS-102, FS-118, FS-347)


def declare_pool(w, node, models, cap=None):
    capability = recovery(w, node).setdefault("capability", {})
    capability["pool"] = list(models)
    if cap is not None:
        capability["maxEscalations"] = cap


@given('"{node:Name}" declares the escalation pool "{a:Name}" and "{b:Name}"')
def pool_of_two(context, node, a, b):
    declare_pool(context.world, node, [a, b])


@given('"{node:Name}" declares the escalation pool "{a:Name}", "{b:Name}" and "{c:Name}"')
def pool_of_three(context, node, a, b, c):
    declare_pool(context.world, node, [a, b, c])


@given('"{node:Name}" declares the escalation pool "{a:Name}" and "{b:Name}", with at most '
       '{n:d} escalations')
@given('"{node:Name}" declares the escalation pool "{a:Name}" and "{b:Name}", with at most '
       '{n:d} escalation')
def pool_of_two_capped(context, node, a, b, n):
    declare_pool(context.world, node, [a, b], n)


@given('"{node:Name}" declares the escalation pool "{a:Name}", "{b:Name}" and "{c:Name}", with at '
       'most {n:d} escalations')
@given('"{node:Name}" declares the escalation pool "{a:Name}", "{b:Name}" and "{c:Name}", with at '
       'most {n:d} escalation')
def pool_of_three_capped(context, node, a, b, c, n):
    declare_pool(context.world, node, [a, b, c], n)


def allow_escalation(w, job, models):
    w.policy_of(job).setdefault("recovery", {})["escalationModels"] = list(models)


@given('the policy of "{job:Name}" allows escalation to "{a:Name}" and "{b:Name}"')
def policy_escalation_two(context, job, a, b):
    allow_escalation(context.world, job, [a, b])


@given('the policy of "{job:Name}" allows escalation to "{a:Name}", "{b:Name}" and "{c:Name}"')
def policy_escalation_three(context, job, a, b, c):
    allow_escalation(context.world, job, [a, b, c])


@given('the policy of "{job:Name}" allows {n:d} transient retries and escalation to "{a:Name}" and '
       '"{b:Name}"')
def policy_retries_and_escalation(context, job, n, a, b):
    w = context.world
    w.policy_of(job).setdefault("recovery", {})["maxTransientRetries"] = n
    allow_escalation(w, job, [a, b])


def model_fails(w, model, cls):
    """Every request the model gets is answered with drome's fail tool, class `cls`: a new
    attempt starts afresh, so its first request is the model's first step again."""
    of_model(w, model)
    w.model_scripts[model] = {"steps": [fail_step(cls, f"{model} cannot do this")],
                              "by": "assistant"}


@given('"{model:Name}" fails "{attempt:Name}" with class "{cls:Name}"')
def model_fails_attempt(context, model, attempt, cls):
    """`attempt` is an attempt the scenario introduced (BS-61), or its node, whose attempts on
    `model` each fail so (BS-230)."""
    w = context.world
    if attempt not in w.attempt_aliases and attempt != w.node_name:
        raise AssertionError(f"the scenario never introduced the attempt {attempt}")
    if model != w.model():
        raise AssertionError(f"{attempt} runs on {w.model()}, the model of {w.node_name}, not "
                             f"{model}")
    model_fails(w, model, cls)


@given('"{model:Name}" fails the next attempt of "{node:Name}" with class "{cls:Name}"')
def model_fails_next(context, model, node, cls):
    """The attempt after those the scenario has named so far, on `model`; the When's "next
    attempt" is then the one after it."""
    w = context.world
    of_node(w, node)
    model_fails(w, model, cls)
    w.attempts_named = getattr(w, "attempts_named", 1) + 1


@given('every model fails "{node:Name}" with class "{cls:Name}"')
def every_model_fails(context, node, cls):
    w = context.world
    of_node(w, node)
    for model in w.models:
        model_fails(w, model, cls)


@given('the attempt of "{node:Name}" fails with class "{cls:Name}"')
def the_attempt_fails(context, node, cls):
    w = context.world
    of_node(w, node)
    model_fails(w, w.model(), cls)


@when('drome starts the next attempt of "{node:Name}"')
def next_attempt(context, node):
    """The job runs until the attempt after those the Givens named — a1, and any "next attempt"
    a Given made fail (BS-61) — has started, and then until nothing more happens; that attempt
    is the one the Then steps name."""
    w = context.world
    of_node(w, node)
    if w.before_run:
        w.before_run()
    w.ensure_applied()
    w.that_attempt = w.wait_attempt(node, getattr(w, "attempts_named", 1) + 1)
    w.settle()


@when('"{attempt:Name}" emits an output and drome starts the next attempt of "{node:Name}"')
def emits_then_next_attempt(context, attempt, node):
    """Area 1.9 (BS-451): the node's model answers its first request with its final answer, the
    attempt's output, which its contract's Check fails; then as "drome starts the next attempt".
    The attempt is shown to have emitted, so that a next attempt for any other reason is not
    taken for one after a failed check."""
    w = context.world
    if attempt not in w.attempt_aliases:
        raise AssertionError(f"the scenario never introduced the attempt {attempt}")
    next_attempt(context, node)
    a = w.attempt_id(attempt)
    if not w.log().kind("emitted", attempt=a):
        raise AssertionError(f"{attempt} ({a}) handed over no output, so no check failed it")


@when("that attempt runs to its end")
def that_attempt_ends(context):
    """Area 1.10 (BS-459): the job runs until the attempt the When before found has an
    attempt-ended record, and then until nothing more happens."""
    w = context.world
    if not w.that_attempt:
        raise AssertionError("no attempt was found before this step")
    a = w.that_attempt
    w.wait_for(f"{a} ended", lambda: w.log().kind("attempt-ended", attempt=a), SETTLE_WAIT)
    w.settle()


@given("drome handles the failure")
@when("drome handles the failure")
def handles_failure(context):
    context.world.run()


@then('that attempt uses the model "{model:Name}"')
def that_attempt_model(context, model):
    w = context.world
    if not w.that_attempt:
        raise AssertionError("no attempt was found before this step")
    started = [s for s in w.log().attempts_of(w.node_name) if s.get("attempt") == w.that_attempt]
    assert started, f"the job log holds no attempt-started record of {w.that_attempt}"
    got = started[0].get("model")
    assert name_of(got) == model, f"{w.that_attempt} uses the model {got!r}, not {model}"


@then('"{node:Name}" has no attempt besides the failed one')
def only_the_failed_one(context, node):
    w = context.world
    started = w.log().attempts_of(node)
    assert len(started) == 1, (f"{node} has {len(started)} attempts: "
                               f"{[s.get('attempt') for s in started]}")
    failed_record(w, started[0].get("attempt"))


# --- an effect node's approval, as area 1.2 declares it


@given('"{name:Name}" is {kind:Kind} node with the tool "{tool:Name}" and the model "{model:Name}", '
       'declaring the approval mode "{mode:Name}"')
def node_with_approval(context, name, kind, tool, model, mode):
    w = context.world
    of_node(w, name)
    w.node = {"kind": kind, "tools": [tool], "model": model, "approval": {"mode": mode}}
    w.approvals_by_me()


# --- spend (FS-108, FS-109)


@given('every request to "{model:Name}" costs {usd:g} US dollars')
def request_costs(context, model, usd):
    price(context.world, model, usd)


@given('"{node:Name}" declares a cost cap of {usd:g} US dollars and {n:d} transient retry')
@given('"{node:Name}" declares a cost cap of {usd:g} US dollars and {n:d} transient retries')
def cost_cap_and_retries(context, node, usd, n):
    w = context.world
    of_node(w, node)["budget"] = {"costCapUsd": usd}
    declare_retries(w, node, n)


@given('"{model:Name}" answers {n:d} request and then drops the connection, and answers every '
       'request after that')
@given('"{model:Name}" answers {n:d} requests and then drops the connection, and answers every '
       'request after that')
def answers_then_drops(context, model, n):
    """Each answer asks for another call, so the node keeps asking until something stops it."""
    w = context.world
    of_model(w, model)
    if model != w.model():
        raise AssertionError(f"{model} is not the model of {w.node_name}")
    w.script = distinct_calls(reads_tool(w))
    fault(w, model, "drop", [n + 1])


@then('"{model:Name}" has received exactly {n:d} request from "{node:Name}" across all its attempts')
@then('"{model:Name}" has received exactly {n:d} requests from "{node:Name}" across all its '
      'attempts')
def requests_across_attempts(context, model, n, node):
    """Every request the model received, the one that met a fault among them: the job has one node."""
    w = context.world
    of_model(w, model)
    of_node(w, node)
    got = w.invocations(model)
    assert len(got) == n, (f"{model} received {len(got)} requests, "
                           f"{[(e['n'], e.get('fault') or e.get('step')) for e in got]}; not {n}")


# --- tokens out: the server's usage, or a count of the model's text (FS-417, FS-418)


def final_of_bytes(w, model, n):
    """The node's model answers at once, with `n` bytes of ASCII content, which nothing escapes."""
    of_model(w, model)
    if model != w.model():
        raise AssertionError(f"{model} is not the model of {w.node_name}")
    w.script = []
    w.final_text = ctx.filler("final answer ", n)


@given('"{model:Name}" answers with a final answer of {n:d} bytes of content, reporting {k:d} '
       'completion tokens')
def final_reporting_usage(context, model, n, k):
    w = context.world
    final_of_bytes(w, model, n)
    w.model_setup.append((model, "usage", {"prompt_tokens": USAGE_TOKENS, "completion_tokens": k}))


@given('"{model:Name}" answers with a final answer of {n:d} bytes of content, reporting no usage')
def final_reporting_no_usage(context, model, n):
    """tm reports no usage unless told to ("drome's API, for issues #111 to #113")."""
    w = context.world
    final_of_bytes(w, model, n)
    if any(name == model and what == "usage" for name, what, _ in w.model_setup):
        raise AssertionError(f"the scenario set a usage on {model}")


@then('every request "{model:Name}" received asks for its usage')
def asks_for_usage(context, model):
    """FS-417: `"stream_options": {"include_usage": true}` in every request's body."""
    w = context.world
    of_model(w, model)
    got = w.invocations(model)
    assert got, f"{model} received no request"
    bad = [(e["n"], (e.get("body") or {}).get("stream_options", "none")) for e in got
           if (e.get("body") or {}).get("stream_options") != {"include_usage": True}]
    assert not bad, (f"of the {len(got)} requests {model} received, these carry no "
                     f"stream_options {{\"include_usage\": true}}: {bad}")


def the_settlement(w, model):
    """The settlement record of the one model request to `model`, whole."""
    of_model(w, model)
    log = w.log()
    intents = log.intents(target=model, target_kind="model")
    assert len(intents) == 1, (f"the job log records {len(intents)} requests to {model}, "
                               f"{[r['body'].get('call') for r in intents]}; the scenario has one")
    call = intents[0]["body"].get("call")
    settled = log.settlements(call)
    assert len(settled) == 1, (f"the request {call} to {model} has {len(settled)} settlement "
                               "records, not 1")
    return call, settled[0]


@then('the settlement of the request to "{model:Name}" records {n:d} output token')
@then('the settlement of the request to "{model:Name}" records {n:d} output tokens')
def settlement_tokens_out(context, model, n):
    """FS-418: the one model request's settlement records `tokensOut`."""
    call, settled = the_settlement(context.world, model)
    got = settled["body"].get("tokensOut")
    assert got == n, (f"the settlement of the request {call} to {model} records tokensOut {got!r}; "
                      f"the scenario expects {n}")


@then('the settlement of the request to "{model:Name}" records {i:d} input tokens and {o:d} output '
      'tokens')
def settlement_tokens_in_out(context, model, i, o):
    """FS-434: a request drome could not send settles `tokensIn` and `tokensOut` as given."""
    call, settled = the_settlement(context.world, model)
    got = (settled["body"].get("tokensIn"), settled["body"].get("tokensOut"))
    assert got == (i, o), (f"the settlement of the request {call} to {model} records tokensIn "
                           f"{got[0]!r} and tokensOut {got[1]!r}; the scenario expects {i} and {o}")


# --- checkpoints (FS-113 to FS-115)


@given('"{name:Name}" is a program node declaring the checkpoint "{path:Name}"')
def program_with_checkpoint(context, name, path):
    w = context.world
    w.program(name)["checkpoint"] = path


@given('"{name:Name}" is {kind:Kind} node with the tool "{tool:Name}" and the model "{model:Name}", '
       'declaring the checkpoint "{path:Name}"')
def agent_with_checkpoint(context, name, kind, tool, model, path):
    """What FS-115 has drome reject; SCHEMA.yaml refuses it too (test_manifests.py)."""
    w = context.world
    of_node(w, name)
    w.node = {"kind": kind, "tools": [tool], "model": model, "checkpoint": path}


@given('the command of "{node:Name}" writes the counter {k:d} to "{path:Name}" and a file at '
       '"{other:Name}", and then fails')
def command_writes_checkpoint(context, node, k, path, other):
    w = context.world
    spec = w.node_spec(node)
    if spec.get("checkpoint") != path:
        raise AssertionError(f"{node} declares the checkpoint {spec.get('checkpoint')!r}, not {path}")
    spec["program"]["script"] = programs.checkpointer(node, path, k, other)
    w.checkpoint = (path, json.dumps({"counter": k}), other)


def that_attempts_report(w):
    if not w.that_attempt:
        raise AssertionError("no attempt was found before this step")
    got = [r for r in w.reports("checkpoint", w.node_name)
           if w.report_attempts().get(r.get("nonce")) == w.that_attempt]
    if not got:
        wrote = w.reports("wrote", w.node_name)
        raise AssertionError(f"{w.that_attempt} reported no checkpoint it read; the attempt before "
                             f"it reported {wrote}")
    return got[0]


@then('that attempt reads the counter {k:d} from "{path:Name}"')
def reads_counter(context, k, path):
    w = context.world
    written = getattr(w, "checkpoint", None)
    if not written or written[0] != path:
        raise AssertionError(f"no program was set to write {path}")
    got = that_attempts_report(w).get("counter", "")
    want = json.dumps({"counter": k})
    assert got.strip() == want, f"{w.that_attempt} read {got!r} as its checkpoint, not {want!r}"


@then('that attempt finds no file at "{other:Name}"')
def finds_no_file(context, other):
    w = context.world
    wrote = [r for r in w.reports("wrote", w.node_name) if r.get("wrote", "").strip()]
    if not wrote:
        raise AssertionError(f"the scenario cannot be set up: the first attempt reported writing "
                             f"{other} nowhere: {w.reports('wrote', w.node_name)}")
    found = that_attempts_report(w).get("found", "")
    assert not found.strip(), f"{w.that_attempt} found {other}: {found}"


# --- an attempt that goes on in a new unit after drome's restart (fixes-14, FS-724, BS-703)


def unit_task(w, unit):
    """The process id containerd gives the unit's task, or None: a unit made anew has another,
    whatever drome names it."""
    from support import runtime
    try:
        for line in runtime.ctr("tasks", "ls").splitlines()[1:]:
            cols = line.split()
            if len(cols) >= 2 and cols[0] == unit:
                return cols[1]
    except AssertionError:
        pass
    return None


def program_reports(w, node):
    """What `node`'s program reported at each start, in order: "wrote" or "checkpoint"."""
    return [r for r in w.reports(node=node) if r.get("report") in ("wrote", "checkpoint")]


@given('the command of "{node:Name}" writes the counter {k:d} to "{path:Name}" and then waits')
def command_writes_and_waits(context, node, k, path):
    w = context.world
    spec = w.node_spec(node)
    if spec.get("checkpoint") != path:
        raise AssertionError(f"{node} declares the checkpoint {spec.get('checkpoint')!r}, not {path}")
    spec["program"]["script"] = programs.checkpoint_then_wait(node, path, k)
    w.checkpoint = (path, json.dumps({"counter": k}), None)


@given('drome is stopped while the attempt of "{node:Name}" waits')
def stopped_while_waiting(context, node):
    """The job runs until the node's one attempt has written its checkpoint, drome has recorded it,
    and every call of the attempt is settled: it waits with no call open (FS-724). Its unit and
    that unit's task are noted, and drome is stopped as an operator stops it (crashes.py)."""
    w = context.world
    of_node(w, node)
    w.flush_givens()
    w.ensure_applied()
    a = w.wait_attempt(node)
    wrote = w.wait_reports(f"{node} reporting that it wrote its checkpoint",
                           lambda rs: [r for r in rs if r.get("report") == "wrote" and r.get("node") == node],
                           UNIT_WAIT)[0]
    if " 200" not in f" {wrote.get('put')} " and " 204" not in f" {wrote.get('put')} ":
        raise AssertionError(f"the scenario cannot be set up: drome answered the checkpoint of {a} "
                             f"{wrote.get('put')!r}")
    w.wait_for(f"the checkpoint of {a} recorded", lambda: w.log().kind("checkpoint", attempt=a), UNIT_WAIT)

    def none_open():
        log = w.log()
        return all(log.settlements(r["body"]["call"]) or log.closings(r["body"]["call"])
                   for r in log.intents(node))
    w.wait_for(f"every call of {a} settled", none_open, UNIT_WAIT)
    ended = w.log().kind("attempt-ended", attempt=a)
    if ended:
        raise AssertionError(f"the scenario cannot be set up: {a} ended before drome was stopped: "
                             f"{[r['body'] for r in ended]}")
    u = w.wait_unit(a, "program", {"running"})
    unit = w.unit_id(u)
    w.resumed = {"node": node, "attempt": a, "unit": unit, "task": unit_task(w, unit),
                 "reports": len(program_reports(w, node))}
    w.drome.stop()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w._api = None


@then('the attempt of "{node:Name}" goes on in a new unit')
def goes_on_in_new_unit(context, node):
    """After the restart, the same attempt runs its program again, in a unit that is not the one it
    had: the program reports once more, in a call the log gives to that attempt; no other attempt
    of the node has started; and the attempt's program unit is running under another id, or with
    another task. That attempt is the one "that attempt" then means."""
    w = context.world
    s = getattr(w, "resumed", None)
    if not s or s["node"] != node:
        raise AssertionError(f"drome was not stopped while an attempt of {node} waited before this step")
    a = s["attempt"]

    def again():
        new = program_reports(w, node)[s["reports"]:]
        nonces = w.report_attempts()
        return [r for r in new if r.get("nonce") in nonces] or None
    try:
        new = w.wait_for(f"the program of {node} started again after the restart", again, UNIT_WAIT)
    except AssertionError:
        started = [x.get("attempt") for x in w.log().attempts_of(node)]
        ended = [r["body"] for r in w.log().kind("attempt-ended", attempt=a)]
        raise AssertionError(f"after the restart the program of {node} reported nothing more: its "
                             f"attempts are {started}, and {a} has ended {ended or 'never'}") from None
    by = w.report_attempts().get(new[0].get("nonce"))
    assert by == a, (f"after the restart the program of {node} runs as the attempt {by}, not as {a}, "
                     "the attempt that was running when drome stopped")
    u = w.wait_unit(a, "program", {"running"})
    unit = w.unit_id(u)
    task = unit_task(w, unit)
    assert unit != s["unit"] or (task and task != s["task"]), (
        f"{a} runs in the unit {unit}, task {task}, which is the unit it had before drome was "
        f"stopped, {s['unit']}, task {s['task']}")
    w.that_attempt, w.that_node = a, node


@then('"{node:Name}" has had {n:d} attempt')
def has_had_attempts(context, node, n):
    w = context.world
    w.node_spec(node)
    started = [a.get("attempt") for a in w.log().attempts_of(node)]
    assert len(started) == n, f"{node} has had {len(started)} attempts, {started}; the scenario expects {n}"


# --- blocking, and a person after the block limit (FS-117)


@given('the policy of "{job:Name}" sets a block limit of {n:d}')
def block_limit(context, job, n):
    context.world.policy_of(job)["blockLimit"] = n


@given('"{model:Name}" calls drome\'s "{own:Name}" tool with class "{cls:Name}" on every attempt')
def fails_every_attempt(context, model, own, cls):
    w = context.world
    of_model(w, model)
    if model != w.model():
        raise AssertionError(f"{model} is not the model of {w.node_name}")
    w.script = [{"call": {"name": own_tool(own), "arguments": {"class": cls, "reason": "which one?"}}}]


@given('each question is answered, after which "{node:Name}" blocks the same way again')
def each_question_answered(context, node):
    """By the tests' own user, whom the job's policy names as its approver: until area 4.2, any
    question is answered so (ARCHITECTURE.md, "Questions, until area 4.2")."""
    w = context.world
    of_node(w, node)
    w.policy_of(w.job_name)["approvers"] = [w.me()]
    w.answer_blocks = True


def node_questions(w, node, log=None):
    return [r["body"] for r in (log or w.log()).kind("question") if r["body"].get("node") == node]


@when('"{node:Name}" has blocked {k:d} times')
def has_blocked(context, node, k):
    """Each open question of the node is answered, until the node has raised `k`; the last is
    left open."""
    w = context.world
    of_node(w, node)
    if not getattr(w, "answer_blocks", False):
        raise AssertionError("the scenario did not say the questions are answered")
    w.ensure_applied()
    answered = set()

    def blocked():
        qs = node_questions(w, node)
        if len(qs) >= k:
            return qs
        for q in w.questions(node):
            if q.get("question") not in answered:
                answered.add(q.get("question"))
                w.api.answer(w.job_id, q["question"], ANSWER)
        return None
    w.blocks = w.wait_for(f"{node} blocked {k} times", blocked, SETTLE_WAIT * k)
    w.settle()


def addressee(w, question, log):
    """Whom a question is addressed to by its own requirement: a resolver for the class that
    raised it if underspecified or upstream (FS-105, FS-107), a person otherwise."""
    attempt = question.get("attempt")
    if not attempt:
        raise AssertionError(f"the question {question.get('question')} names no attempt that "
                             f"raised it: {question}")
    cls = failed_record(w, attempt, log)["body"].get("class")
    return "resolver" if cls in RESOLVER_CLASSES else "person"


@then('the first {n:d} questions were addressed as their own requirements say')
def first_addressed(context, n):
    w = context.world
    log = w.log()
    qs = node_questions(w, w.node_name, log)
    if len(qs) < n:
        raise AssertionError(f"{w.node_name} raised {len(qs)} questions, not {n} or more")
    for q in qs[:n]:
        want = addressee(w, q, log)
        assert q.get("addressedTo") == want, (
            f"the question {q.get('question')} is addressed to {q.get('addressedTo')!r}; its own "
            f"requirement addresses it to {want!r}")


@then('the {k:Ordinal} question is addressed to a person')
def kth_to_person(context, k):
    w = context.world
    qs = node_questions(w, w.node_name)
    if len(qs) < k:
        raise AssertionError(f"{w.node_name} raised {len(qs)} questions, so no question {k}")
    assert qs[k - 1].get("addressedTo") == "person", (
        f"question {k}, {qs[k - 1].get('question')}, is addressed to "
        f"{qs[k - 1].get('addressedTo')!r}, not a person")


# --- what a new attempt sees (FS-112, FS-116)


@given('the working history of "{attempt:Name}" holds marker "{m:Name}"')
def history_holds_marker(context, attempt, m):
    """Its first response calls the node's reads tool with the marker as an argument, so every
    later request of the attempt carries it. Counted by request, so that the new attempt goes on
    with the script's next step rather than calling again."""
    w = context.world
    if attempt not in w.attempt_aliases:
        raise AssertionError(f"the scenario never introduced the attempt {attempt}")
    w.script = [{"call": {"name": reads_tool(w), "arguments": {"note": w.marker(m)}}}]
    w.tm_by = "request"
    w.history_marker = m


@given('"{attempt:Name}" fails with class "{cls:Name}" and a reason holding marker "{m:Name}"')
def fails_with_marker(context, attempt, cls, m):
    w = context.world
    if attempt not in w.attempt_aliases:
        raise AssertionError(f"the scenario never introduced the attempt {attempt}")
    w.script = (w.script or []) + [fail_step(cls, f"cannot go on: {w.marker(m)}")]
    w.tm_by = "request"


def attempt_model(w, node, attempt):
    """The test model `attempt` ran on, as its attempt-started record names it: after an
    escalation (area 1.9) not the node's own. The node's own when the record names none of
    this scenario's models."""
    started = [s for s in w.log().attempts_of(node) if s.get("attempt") == attempt]
    model = name_of(started[0].get("model")) if started and started[0].get("model") else None
    return model if model in w.models else w.model()


def that_attempts_requests(w):
    if not w.that_attempt:
        raise AssertionError("no attempt was found before this step")
    node = w.that_node or w.node_name
    model = attempt_model(w, node, w.that_attempt)
    route = (w.routes.get(node) or {}).get("match")
    got = [e for e in w.invocations(model)
           if not e.get("summary") and (route is None or route.encode() in ctx.raw(e))
           and ctx.attempt_of(e, node) == w.that_attempt]
    if not got:
        raise AssertionError(f"{model} received no request of {w.that_attempt}")
    return got


@then('no request of that attempt contains "{m:Name}"')
def that_attempt_without(context, m):
    """Shown against an earlier request that held the marker, or it shows nothing."""
    w = context.world
    marker = w.marker(m).encode()
    mine = that_attempts_requests(w)
    earlier = [e for e in w.invocations(w.model()) if e["n"] < mine[0]["n"] and marker in ctx.raw(e)]
    if not earlier:
        raise AssertionError(f"no request before {w.that_attempt} contains {m}, so its absence "
                             "shows nothing")
    found = [e["n"] for e in mine if marker in ctx.raw(e)]
    assert not found, f"requests {found} of {w.that_attempt} contain {m}"


@then('the first request of that attempt contains "{m:Name}"')
def first_request_with(context, m):
    w = context.world
    first = that_attempts_requests(w)[0]
    assert w.marker(m).encode() in ctx.raw(first), (
        f"the first request of {w.that_attempt}, {first['n']}, does not contain {m}")


@then('the first request of that attempt does not contain "{m:Name}"')
def first_request_without(context, m):
    w = context.world
    first = that_attempts_requests(w)[0]
    assert w.marker(m).encode() not in ctx.raw(first), (
        f"the first request of {w.that_attempt}, {first['n']}, contains {m}")


@then('in every request of that attempt after the save, the markers appear in the order "{a:Name}", '
      '"{b:Name}", "{c:Name}"')
def after_save_in_order(context, a, b, c):
    """Area 1.10 (BS-459): the save is the request of that attempt answered with a call to
    drome_remember; each request of the attempt after it holds the markers in order, read as
    ARCHITECTURE.md, "drome's API, from area 1.10", reads them."""
    w = context.world
    mine = that_attempts_requests(w)
    saves = [e for e in mine
             if any(name_of(tc.get("name")) == "drome_remember" for tc in e.get("tool_calls") or [])]
    if not saves:
        raise AssertionError(f"no request of {w.that_attempt} was answered with a call to "
                             "drome_remember")
    later = [e for e in mine if e["n"] > saves[0]["n"]]
    if not later:
        raise AssertionError(f"{w.that_attempt} sent no request after the save, request "
                             f"{saves[0]['n']}")
    needles = [(m, w.marker(m)) for m in (a, b, c)]
    problems = [f"request {e['n']}: {p}" for e in later
                for p in [ctx.order_problem(e, needles)] if p]
    assert not problems, f"of the requests of {w.that_attempt} after the save, " + "; ".join(problems)


def check_written(w):
    written = getattr(w, "check_written", None)
    if not written:
        raise AssertionError("no Check that writes was declared before this step")
    return written


def first_request_texts(w):
    """The first request of that attempt, and the text of each of its messages, as the model
    reads them: what the Check wrote is looked for there, unescaped."""
    first = that_attempts_requests(w)[0]
    return first, [text_of(m.get("content")) for m in ctx.messages(first)]


@then('the first request of that attempt contains the first {n:d} bytes written, a line naming '
      '{total:d} bytes, and not "{m:Name}"')
def first_request_cut(context, n, total, m):
    """Area 1.9 (FS-499): one message holds the first `n` bytes the Check wrote, and a line naming
    `total` bytes, drome's "cut to 4000 of <n> bytes"; none holds the marker that ends it."""
    w = context.world
    written = check_written(w)
    if len(written) != total:
        raise AssertionError(f"the Check wrote {len(written)} bytes, not {total}")
    first, texts = first_request_texts(w)
    end = w.marker(m)
    problems = []
    if not any(written[:n] in t for t in texts):
        begun = any(written[:40] in t for t in texts)
        problems.append(f"no message holds the first {n} bytes the Check wrote"
                        + ("; a message holds its first 40, so it was cut elsewhere" if begun else ""))
    if not any(re.search(rf"(?<!\d){total} bytes", line) for t in texts for line in t.splitlines()):
        problems.append(f"no line names {total} bytes")
    if end in "".join(texts) or end.encode() in ctx.raw(first):
        problems.append(f"it holds {m}, the end of what the Check wrote")
    assert not problems, f"the first request of {w.that_attempt}, {first['n']}: " + "; ".join(problems)


@then('the first request of that attempt contains neither the first {n:d} bytes written nor "{m:Name}"')
def first_request_neither(context, n, m):
    w = context.world
    written = check_written(w)
    first, texts = first_request_texts(w)
    found = [what for what, s in ((f"the first {n} bytes the Check wrote", written[:n]), (m, w.marker(m)))
             if any(s in t for t in texts) or s.encode() in ctx.raw(first)]
    assert not found, f"the first request of {w.that_attempt}, {first['n']}, holds {' and '.join(found)}"


# --- area 4.7: a failure, its question and its answer (FS-502, FS-504)
#
# ARCHITECTURE.md, "drome's API, from area 4.7": a1 runs on the node's model and fails; the next
# attempt, an escalation, runs on another model of the pool and blocks on a question through
# drome_fail; the attempt the answer starts runs on that same model (FS-504), and is found by its
# attempt-started record, `recovery.kind` `answer` (steps/questions.py).


@given('"{model:Name}" emits an output on "{attempt:Name}"')
def model_emits_on(context, model, attempt):
    """`attempt` runs on `model`, the node's own, which answers its first request with its final
    answer, the attempt's output; the node's contract then judges it (BS-455's Check fails it).
    The When shows that the attempt did hand over an output."""
    w = context.world
    of_model(w, model)
    if attempt not in w.attempt_aliases:
        raise AssertionError(f"the scenario never introduced the attempt {attempt}")
    if model != w.model():
        raise AssertionError(f"{attempt} runs on {w.model()}, the model of {w.node_name}, not "
                             f"{model}")
    w.script = []
    w.emits_on = attempt


@given('"{model:Name}" calls drome\'s "{own:Name}" tool with class "{cls:Name}" on the next attempt '
       'of "{node:Name}"')
def calls_own_tool_next(context, model, own, cls, node):
    """The attempt after those named so far runs on `model`, another of the pool than the node's
    own, and answers its first request with drome's tool, which blocks the node with a question
    (FS-105). Counted by request, so that the next request `model` gets, the first of the attempt
    an answer starts on it (ARCHITECTURE.md, "Counting recovery"), takes the script's next step:
    the final answer, unless a later Given scripts another."""
    w = context.world
    of_node(w, node)
    of_model(w, model)
    if model == w.model():
        raise AssertionError(f"{model} is the model of {node}'s first attempt; the next attempt "
                             "this step scripts is an escalation, on another")
    step = {"call": {"name": own_tool(own),
                     "arguments": {"class": cls, "reason": f"{model} asks which repository is meant"}}}
    w.model_scripts[model] = {"steps": [step], "by": "request"}
    w.attempts_named = getattr(w, "attempts_named", 1) + 1


@given('"{model:Name}" fails the attempt the answer starts with class "{cls:Name}"')
def fails_answer_attempt(context, model, cls):
    """The attempt an answer starts runs on the blocked attempt's model, `model`, whose next
    request after the one that blocked is answered with drome's fail tool, class `cls`."""
    w = context.world
    of_model(w, model)
    spec = w.model_scripts.get(model)
    if not spec or spec.get("by") != "request" or len(spec.get("steps") or []) != 1:
        raise AssertionError(f"no Given before this step had an attempt on {model} block on a "
                             "question")
    spec["steps"].append(fail_step(cls, f"{model} cannot do this"))


def answer_attempt_first(w):
    """The first request of the attempt the answer started, and its messages' texts in order."""
    attempt = getattr(w, "answer_attempt", None)
    if not attempt:
        raise AssertionError("no attempt was started by an answer before this step")
    w.that_attempt = attempt
    return first_request_texts(w)


@then('the first request of the attempt the answer starts contains "{a:Name}" before "{b:Name}"')
def answer_attempt_in_order(context, a, b):
    """FS-502: the failure's message, with what the Check wrote, comes before the question and its
    answer, in the order the model reads the request's messages."""
    w = context.world
    first, texts = answer_attempt_first(w)
    joined = "\n".join(texts)
    ma, mb = w.marker(a), w.marker(b)
    missing = [alias for alias, s in ((a, ma), (b, mb)) if s not in joined]
    assert not missing, (f"the first request of {w.that_attempt}, {first['n']}, does not contain "
                         f"{' or '.join(missing)}")
    at = {alias: next(i for i, t in enumerate(texts) if s in t) for alias, s in ((a, ma), (b, mb))}
    assert joined.index(ma) < joined.index(mb), (
        f"the first request of {w.that_attempt}, {first['n']}, holds {b} (message {at[b]}) before "
        f"{a} (message {at[a]})")


@then('the first request of the attempt the answer starts contains "{a:Name}" and does not contain '
      '"{b:Name}"')
def answer_attempt_without(context, a, b):
    w = context.world
    first, texts = answer_attempt_first(w)
    joined = "\n".join(texts)
    ma, mb = w.marker(a), w.marker(b)
    assert ma in joined, f"the first request of {w.that_attempt}, {first['n']}, does not contain {a}"
    assert mb not in joined and mb.encode() not in ctx.raw(first), (
        f"the first request of {w.that_attempt}, {first['n']}, contains {b}")


# --- stalled units (FS-119 to FS-123)


@given('the policy of "{job:Name}" sets a lease of {n:d} seconds')
def lease(context, job, n):
    context.world.policy_of(job)["leaseSeconds"] = n


def unit_role(w):
    return "program" if w.node.get("program") else "agent"


@given('attempt "{attempt:Name}" is running')
def attempt_running(context, attempt):
    """An agent's first request to its model is held, so its unit runs on."""
    w = context.world
    if attempt not in w.attempt_aliases:
        raise AssertionError(f"the scenario never introduced the attempt {attempt}")
    w.ensure_applied(hold=unit_role(w) == "agent")
    a = w.wait_attempt(w.node_name)
    w.attempt_aliases[attempt] = a
    w.wait_unit(a, unit_role(w), {"running"})


@given('"{tool:Name}" is handling call "{call:Name}" of "{attempt:Name}"')
def tool_handling(context, tool, call, attempt):
    """The call is scripted as the node's first; the tool holds it, unanswered, until the end of
    the scenario."""
    w = context.world
    if attempt not in w.attempt_aliases:
        raise AssertionError(f"the scenario never introduced the attempt {attempt}")
    c = w.declare_call(call, tool)
    w.doubles[tool].control("hold", {"match": c.args})
    w.ensure_applied()
    w.wait_for(f"{tool} handling {call}", lambda: [
        e for e in w.doubles[tool].received() if e.get("arguments") == c.args])
    w.attempt_aliases[attempt] = w.wait_attempt(w.node_name)


@given('"{attempt:Name}" is waiting for a response from "{model:Name}"')
def waiting_for_model(context, attempt, model):
    """The model holds the attempt's first request, unanswered, until the end of the scenario."""
    w = context.world
    if attempt not in w.attempt_aliases:
        raise AssertionError(f"the scenario never introduced the attempt {attempt}")
    if model != w.model():
        raise AssertionError(f"{model} is not the model of {w.node_name}")
    w.ensure_applied(hold=True)
    w.wait_for(f"{model} received the first request", lambda: w.doubles[model].count() >= 1)
    w.attempt_aliases[attempt] = w.wait_attempt(w.node_name)


@when('the execution unit of "{attempt:Name}" is killed')
def unit_killed(context, attempt):
    """Killed through the API (ARCHITECTURE.md, "Units"). How long until view(show='state') first gave
    the attempt an outcome is kept, with that outcome; then the job runs until nothing more
    happens. What the scenario holds stays held."""
    w = context.world
    a = w.attempt_id(attempt)
    u = w.wait_unit(a, unit_role(w), {"running"})
    killed = time.time()
    w.api.kill_unit(w.unit_id(u))
    w.stall = {"attempt": attempt, "outcome": None, "after": None}
    while time.time() - killed < STALL_WAIT:
        found = [x for x in w.node_info(w.node_name).get("attempts") or [] if x.get("attempt") == a]
        if found and found[0].get("outcome"):
            w.stall.update(outcome=found[0]["outcome"], after=time.time() - killed)
            break
        time.sleep(0.2)
    w.settle()


@then('within {n:d} seconds the recorded outcome of attempt "{attempt:Name}" is "{outcome:Name}"')
def outcome_within(context, n, attempt, outcome):
    w = context.world
    seen = w.stall
    if not seen or seen["attempt"] != attempt:
        raise AssertionError(f"the unit of {attempt} was not killed")
    assert seen["outcome"] == outcome and seen["after"] <= n, (
        f"{STALL_WAIT:.0f} s after its unit was killed, {attempt} had the outcome "
        f"{seen['outcome']!r}" + (f", first seen after {seen['after']:.1f} s" if seen["after"] else "")
        + f"; the scenario expects {outcome!r} within {n} s")


# --- BS-746: a program may end with budget when its reason begins memory (FS-382, specs-fixes-15-v5)


END_RESULT = "end-result"


@given('it calls drome\'s "{own:Name}" tool with class "{cls:Name}" and reason "{reason:Name}"')
def node_calls_own_tool(context, own, cls, reason):
    """The scenario's node calls the tool: a program node over the unit protocol, as area 1.5's
    programs do (support/programs.py, fails_with), then reports what drome answered through
    REPORTER, its lines joined, and exits 1; an agent node as BS-316's does, its model calling the
    tool and then answering."""
    w = context.world
    node = w.node_name
    if w.node.get("program"):
        body = json.dumps({"tool": own_tool(own), "arguments": {"class": cls, "reason": reason}})
        w.node["program"]["script"] = (
            f"r=$({programs.UNIT} POST /v1/tool/call {programs.q(body)} 2>&1 | tr '\\n\"' '  '); "
            + programs.report(END_RESULT, node, result='"$r"') + "; exit 1")
        w.claimed_by_program = True
        return
    responds_fail(context, w.model(), own, cls, reason)
    w.claimed = own_tool(own)


def program_call_problems(w):
    """[] when drome answered the program's call with an error: a status that is not 2xx, or a
    body naming "error"."""
    try:
        got = w.wait_for("the program's report of its call", lambda: w.reports(END_RESULT, w.node_name))
    except AssertionError:
        return [f"{w.node_name} reported nothing of its call: drome may have ended its attempt "
                "on the call, as for an allowed class"]
    text = str(got[-1].get("result") or "")
    m = re.search(r"HTTP/\S+ (\d{3})", text)
    status = int(m.group(1)) if m else None
    if (status is not None and status >= 400) or "error" in text:
        return []
    return [f"drome answered the call {text[:400]!r}, not an error"]


@then('the result of that call is an error, and attempt "{attempt:Name}" has no failure class "{cls:Name}"')
def call_error_and_no_class(context, attempt, cls):
    w = context.world
    if getattr(w, "claimed_by_program", False):
        problems = program_call_problems(w)
        assert not problems, "; ".join(problems)
    else:
        result_is_error(context)
    no_failure_class(context, attempt, cls)


@then('attempt "{attempt:Name}" has the failure class "{cls:Name}" with source "{source:Name}", and '
      '"{node:Name}" is blocked')
def class_source_blocked(context, attempt, cls, source, node):
    w = context.world
    a = w.attempt_id(attempt)
    try:
        w.wait_for(f"{a} ended", lambda: w.log().kind("attempt-ended", attempt=a))
    except AssertionError:
        raise AssertionError(f"{attempt} ({a}) has not ended") from None
    b = failed_record(w, a)["body"]
    got = (b.get("class"), b.get("classSource"))
    assert got == (cls, source), (f"{attempt} ended with the class {got[0]!r}, source {got[1]!r}; the "
                                  f"scenario expects {cls}, {source}")
    try:
        w.wait_for(f"{node} blocked", lambda: w.node_info(node).get("state") == "blocked")
    except AssertionError:
        raise AssertionError(f"{node} is {w.node_info(node).get('state')!r}, not blocked") from None
