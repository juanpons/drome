# SPDX-License-Identifier: Apache-2.0
"""Calls, what the test model responds with, and what the test tools and the test model
received."""
import base64
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles import control, network, tm  # noqa: E402
from support import context as ctx  # noqa: E402
from support import programs, types  # noqa: E402,F401
from support.records import Log, name_of, sha256  # noqa: E402


def of_node(world, node):
    if node != world.node_name:
        raise AssertionError(f"the job has no node {node}")


# --- scripting the doubles


@given('"{tool:Name}" returns "{first:Name}" on its first invocation and "{later:Name}" on any '
       'later one')
def tool_returns(context, tool, first, later):
    w = context.world
    if tool not in w.doubles:
        raise AssertionError(f"{tool} is no test tool of this scenario")
    w.doubles[tool].control("script", {"results": [first], "then": later})


@given('"{model:Name}" streams a scripted response of {n:d} chunks whose chunk {k:d} completes a '
       'call to "{tool:Name}" with arguments {args:Json}')
def model_streams_scripted_call(context, model, n, k, tool, args):
    w = context.world
    if model != w.model():
        raise AssertionError(f"{model} is not the model of {w.node_name}")
    w.first_chunks = tm.call_chunks(tool, args, total=n, complete_at=k)
    w.scripted_call = (tool, args)


@given('"{node:Name}" has settled call "{call:Name}" to "{tool:Name}"')
def node_has_settled_call(context, node, call, tool):
    """The node's model asks for the call first; drome settles it before the next step, which
    is what a later stop on that step is set against."""
    of_node(context.world, node)
    context.world.declare_call(call, tool)


# --- the action


@when('"{node:Name}" makes call "{call:Name}" to "{target:Name}" with arguments {args:Json}')
def node_makes_call(context, node, call, target, args):
    w = context.world
    of_node(w, node)
    w.declare_call(call, target, args)
    w.ensure_applied()
    w.settle()


@when('"{node:Name}" reaches call "{call:Name}" to "{target:Name}"')
def node_reaches_call(context, node, call, target):
    """The job is already admitted, its model's first request held by a Given; the call is
    scripted now, and the model let go."""
    w = context.world
    of_node(w, node)
    w.declare_call(call, target)
    w.ensure_applied()
    w.script_model()
    w.release_model()
    w.settle()


# --- counts


@then('"{target:Name}" has received {n:d} invocation for "{call:Name}"')
@then('"{target:Name}" has received {n:d} invocations for "{call:Name}"')
def received_for_call(context, target, n, call):
    w = context.world
    if w.call(call).target != target:
        raise AssertionError(f"{call} is a call to {w.call(call).target}, not {target}")
    got = w.count_for(call)
    assert got == n, f"{target} received {got} invocations for {call}, not {n}"


@then('"{target:Name}" has received {n:d} invocation for the step of "{call:Name}"')
@then('"{target:Name}" has received {n:d} invocations for the step of "{call:Name}"')
def received_for_step(context, target, n, call):
    w = context.world
    if w.call(call).target != target:
        raise AssertionError(f"{call} is a call to {w.call(call).target}, not {target}")
    got = w.count_step(call)
    assert got == n, (f"{target} received {got} invocations for the step of {call} "
                      f"(arguments {w.call(call).args}), not {n}")


@then('"{tool:Name}" has received {n:d} invocation with arguments {args:Json} in attempt '
      '"{attempt:Name}"')
@then('"{tool:Name}" has received {n:d} invocations with arguments {args:Json} in attempt '
      '"{attempt:Name}"')
def received_with_arguments_in_attempt(context, tool, n, args, attempt):
    w = context.world
    a = w.attempt_id(attempt)
    log = w.log()
    of_attempt = {r["body"]["call"] for r in log.kind("intent") if r["body"].get("attempt") == a}
    # An invocation no call could be found for might be the attempt's: it is counted too.
    got = sum(1 for e in w.invocations(tool) if e.get("arguments") == args
              and (not e["calls"] or of_attempt.intersection(e["calls"])))
    assert got == n, f"{tool} received {got} invocations with arguments {args} in {attempt}, not {n}"


# --- what a tool received


def received_for(w, tool, call):
    """The invocations of `tool` made for `call`, found by its arguments and by the log."""
    c = w.call(call)
    if c.target != tool:
        raise AssertionError(f"{call} is a call to {c.target}, not {tool}")
    got = [e for e in w.invocations(tool) if e.get("arguments") == c.args]
    if not got:
        raise AssertionError(f"{tool} received no invocation with the arguments of {call}, {c.args}")
    return got


@then('the job log held the intent record of "{call:Name}" when "{tool:Name}" received it')
def log_held_intent(context, call, tool):
    w = context.world
    call_id = w.call_id(call)
    for e in received_for(w, tool, call):
        snap = e.get("log") or {}
        if "records" not in snap:
            raise AssertionError(f"{tool} could not read the job log at invocation {e['n']}: "
                                 f"{snap.get('error')}")
        held = [r for r in snap["records"] if r.get("kind") == "intent"
                and _body(r).get("call") == call_id]
        assert held, (f"when {tool} received invocation {e['n']}, the job log held no intent "
                      f"record of {call} ({call_id}); it held {len(snap['records'])} records")


def _body(record):
    b = record.get("body")
    return json.loads(b) if isinstance(b, str) else (b or {})


@then('the idempotency key "{tool:Name}" received equals the call id in the intent record of '
      '"{call:Name}"')
def idempotency_key(context, tool, call):
    w = context.world
    call_id = w.call_id(call)
    for e in received_for(w, tool, call):
        assert e.get("idempotencyKey") == call_id, (
            f"{tool} received the idempotency key {e.get('idempotencyKey')!r} at invocation "
            f"{e['n']}, not the call id {call_id!r}")


@then('the arguments reference in the intent record of "{call:Name}" resolves to the arguments '
      '"{tool:Name}" received')
def intent_arguments(context, call, tool):
    w = context.world
    log = w.log()
    rec = w.intent_of(call, log)
    if rec is None:
        w.call_id(call, log)
    recorded = w.intent_args(rec)
    if w.classes.get(tool) == "sandbox":
        received = w.sandbox_received(rec["body"]["call"])
        assert recorded == received, (f"the intent record of {call} references the arguments "
                                      f"{recorded}, and {tool} received {received}")
        return
    mine = [e for e in w.invocations(tool) if rec["body"]["call"] in e["calls"]]
    mine = mine or received_for(w, tool, call)
    for e in mine:
        assert recorded == e.get("arguments"), (
            f"the intent record of {call} references the arguments {recorded}, and {tool} "
            f"received {e.get('arguments')}")


@then('the digest in the settlement record of "{call:Name}" equals the digest of the stored '
      'output of "{same:Name}"')
def settlement_digest(context, call, same):
    if same != call:
        raise AssertionError(f"the step compares one call's records: {call} and {same}")
    w = context.world
    log = w.log()
    call_id = w.call_id(call, log)
    settled = log.settlements(call_id)
    if len(settled) != 1:
        raise AssertionError(f"the job log holds {len(settled)} settlement records for {call}")
    digest = settled[0]["body"].get("output")
    data = w.api.artifact(digest)
    assert sha256(data) == digest, (f"the stored output of {call} has the digest {sha256(data)}, "
                                    f"and its settlement record says {digest}")
    # The stored output is the tool's: what the test tool answered is in it.
    c = w.call(call)
    answered = [e.get("result") for e in w.invocations(c.target) if call_id in e["calls"]]
    assert answered and all(t.encode() in data for t in answered if t), (
        f"the stored output of {call} does not hold what {c.target} answered, {answered}")


@then('the next step of "{node:Name}" read the output "{out:Name}"')
def next_step_read(context, node, out):
    """FS-10: the settled output of the call drome stopped after is what the node's next step
    reads — recorded as read, and in the next request to its model."""
    w = context.world
    of_node(w, node)
    alias = w.crash_alias or next(iter(w.calls))
    log = w.log()
    call_id = w.call_id(alias, log)
    settled = log.settlements(call_id)
    if len(settled) != 1:
        raise AssertionError(f"the job log holds {len(settled)} settlement records for {alias}")
    digest = settled[0]["body"].get("output")
    data = w.api.artifact(digest)
    assert out.encode() in data, f"the settled output of {alias} does not hold {out}: {data[:200]!r}"
    reads = [r for r in log.kind("read") if r["body"].get("artifact") == digest]
    assert reads, f"the job log records no read of the settled output of {alias} ({digest})"
    requests = w.invocations(w.model())
    unread = [e["n"] for e in requests if "records" not in (e.get("log") or {})]
    assert not unread, (f"{w.model()} could not read the job log at requests {unread}, so the "
                        f"first request after {alias} was settled cannot be told")
    after = [e for e in requests
             if any(r.get("kind") == "settlement" and _body(r).get("call") == call_id
                    for r in (e.get("log") or {}).get("records") or [])]
    assert after, f"{w.model()} received no request after {alias} was settled"
    text = json.dumps(after[0]["body"])
    assert out in text, f"the next request to {w.model()} after {alias} does not hold {out}"
    others = {e.get("result") for e in w.invocations(w.call(alias).target)} - {out}
    wrong = [o for o in others if o and o in text]
    assert not wrong, f"the next request to {w.model()} after {alias} holds {wrong}, not only {out}"


# --- what tm responds with, as area 1.2 scripts it


def of_model(w, model):
    if model != w.model():
        raise AssertionError(f"{model} is not the model of {w.node_name}")


@given('"{model:Name}" responds first with call "{call:Name}" to "{tool:Name}" with arguments '
       '{args:Json}')
def model_responds_first(context, model, call, tool, args):
    w = context.world
    of_model(w, model)
    w.declare_call(call, tool, args)


@given('"{model:Name}" responds with call "{c1:Name}" to "{t1:Name}" and call "{c2:Name}" to '
       '"{t2:Name}"')
def model_responds_two_calls(context, model, c1, t1, c2, t2):
    w = context.world
    of_model(w, model)
    w.declare_call(c1, t1)
    w.declare_call(c2, t2)


@given('"{model:Name}" responds with calls "{a:Name}", "{b:Name}" and "{c:Name}" to "{tool:Name}"')
def model_responds_three_calls(context, model, a, b, c, tool):
    """Three calls to a tool of no target (BS-934), each with arguments of its own, so that each
    question can be told apart by its place in the script."""
    w = context.world
    of_model(w, model)
    for i, call in enumerate((a, b, c), 1):
        w.declare_call(call, tool, {"q": i})


@given('"{model:Name}" responds with calls "{a:Name}", "{b:Name}" and "{c:Name}" to "{tool:Name}" '
       'at "{t1:Name}", then call "{d:Name}" to "{same:Name}" at "{t2:Name}", then call '
       '"{e:Name}" to "{tool2:Name}"')
def model_responds_calls_at_targets(context, model, a, b, c, tool, t1, d, same, t2, e, tool2):
    """Each call has arguments of its own, so each question can be told apart: its target, and
    its place in the script."""
    w = context.world
    of_model(w, model)
    if same != tool:
        raise AssertionError(f"the step names {tool} and then {same}")
    arg = w.target_arg(tool)
    for i, (call, target) in enumerate([(a, t1), (b, t1), (c, t1), (d, t2)], 1):
        w.declare_call(call, tool, {arg: target, "q": i})
    w.declare_call(e, tool2, {"q": 5})


@given('"{model:Name}" responds with call "{call:Name}" to "{tool:Name}" at "{target:Name}" and '
       'then a call to drome\'s "{own:Name}" tool on "{same:Name}" with reason "{reason:Name}"')
def model_responds_call_and_concern(context, model, call, tool, target, own, same, reason):
    """One response: the call, and then drome's own tool naming it by the model's tool-call id
    (ARCHITECTURE.md, "drome's own tools, as a model sees them")."""
    w = context.world
    of_model(w, model)
    if same != call:
        raise AssertionError(f"the step names {call} and then {same}")
    c = w.declare_call(call, tool, {w.target_arg(tool): target})
    w.script = [{"calls": [
        {"name": tool, "arguments": c.args, "id": f"tc-{call}"},
        {"name": f"drome_{own}", "arguments": {"call": f"tc-{call}", "reason": reason}}]}]


@given('"{model:Name}" responds with call "{call:Name}" to "{tool:Name}" and then a call to drome\'s '
       '"{own:Name}" tool on "{same:Name}" with reason "{reason:Name}"')
def model_responds_call_and_concern_untargeted(context, model, call, tool, own, same, reason):
    """As BS-24's, at no target: area 4.2's probe-acts names no target argument (BS-448)."""
    w = context.world
    of_model(w, model)
    if same != call:
        raise AssertionError(f"the step names {call} and then {same}")
    c = w.declare_call(call, tool)
    w.script = [{"calls": [
        {"name": tool, "arguments": c.args, "id": f"tc-{call}"},
        {"name": f"drome_{own}", "arguments": {"call": f"tc-{call}", "reason": reason}}]}]


@given('"{model:Name}" responds with calls to "{tool:Name}" that report their unit, try to reach a '
       'public address, and read a file another attempt\'s sandbox wrote')
def model_responds_sandbox_probes(context, model, tool):
    """Three calls, one per script. The file is written first by another job's attempt, whose
    sandbox runs the same tool: the When runs that job to its end before the scenario's own."""
    w = context.world
    of_model(w, model)
    if not network.reachable(*network.PUBLIC):
        raise AssertionError(f"the scenario cannot be set up: this host cannot reach the public "
                             f"address {network.PUBLIC[0]}:{network.PUBLIC[1]} itself")
    name, content = f"drome-bs-{programs.nonce()}", programs.nonce()
    w.declare_call("unit", tool, {"script": "cat /proc/self/cgroup; hostname"})
    w.declare_call("public", tool, {"script": f"/bin/unit connect {network.PUBLIC[0]} "
                                              f"{network.PUBLIC[1]}"})
    w.declare_call("file", tool, {"script": programs.file_check(name) + '; echo "found=$found"'})
    w.before_run = lambda: sandbox_writer(w, tool, name, content)


def sandbox_writer(w, tool, name, content):
    """Another job, whose one agent node's sandbox writes the file with `tool`, run to its end."""
    helper = "tm-helper"
    w.doubles[helper] = control.model()
    w.doubles[helper].control("configure", {"socket": str(w.drome.socket), "job": "none"})
    w.apply([{"apiVersion": "drome/v0", "kind": "Model", "metadata": {"name": helper, "version": 1},
              "spec": w.asked_model(helper, {"endpoint": w.doubles[helper].endpoint, "contextWindow": 32768,
                                             "price": {"inputPerMTok": 0, "outputPerMTok": 0}})}])
    script = programs.file_write(name, content) + '; echo "wrote=$wrote"'
    w.doubles[helper].control("script", {"steps": [{"call": {"name": tool, "arguments":
                                                             {"script": script}}}],
                                         "final": "written"})
    job = w.run_helper("bs-writer", [("w1", {"tools": [tool], "model": helper})], model=helper)
    log = Log(w.api.view(job=job, show="log")["records"])
    outputs = [w.api.artifact(r["body"]["output"]).decode("utf-8", "replace")
               for r in log.kind("settlement")]
    if not any("wrote= /" in o or "wrote=/" in o for o in outputs):
        raise AssertionError(f"the scenario cannot be set up: the other attempt's sandbox wrote "
                             f"the file nowhere: {outputs}")


@given('"{model:Name}" responds with a call to "{tool:Name}" whose script calls "{called:Name}" and '
       'hands over an output, each through its unit\'s socket')
def model_responds_script_calls(context, model, tool, called):
    w = context.world
    of_model(w, model)
    script = (f'echo "--call"; /bin/unit call {called} from=script; '
              f'echo "--output"; /bin/unit POST /v1/output \'"from the script"\'')
    w.declare_call("script", tool, {"script": script})
    w.script_called = called


# --- what tm received


def tm_requests(w, model):
    of_model(w, model)
    got = w.invocations(model)
    if not got:
        raise AssertionError(f"{model} received no request")
    return got


def tool_names(body):
    return [((t or {}).get("function") or {}).get("name", "") for t in (body or {}).get("tools") or []]


@then('no request "{model:Name}" received carries the definition of "{tool:Name}"')
def no_request_defines(context, model, tool):
    for e in tm_requests(context.world, model):
        names = tool_names(e.get("body"))
        bad = [n for n in names if name_of(n) == tool]
        assert not bad, f"request {e['n']} to {model} carries the definition of {tool}: {names}"


def tool_message_text(m):
    c = m.get("content")
    if isinstance(c, list):
        return "".join(p.get("text", "") for p in c if isinstance(p, dict))
    return c if isinstance(c, str) else json.dumps(c)


@then('the next request "{model:Name}" received after "{call:Name}" holds an error result for '
      '"{same:Name}"')
def next_request_error_result(context, model, call, same):
    """The response that asked for the call gave it a tool-call id; the next request carries
    that call's tool message, holding {"error": {"code": "refused", ...}} (ARCHITECTURE.md, "The
    unit protocol", "Outcomes")."""
    if same != call:
        raise AssertionError(f"the step names {call} and then {same}")
    w = context.world
    c = w.call(call)
    requests = tm_requests(w, model)
    asked = [(e, tc) for e in requests for tc in e.get("tool_calls") or []
             if name_of(tc.get("name", "")) == c.target and tc.get("arguments") == c.args]
    if not asked:
        raise AssertionError(f"{model} never responded with {call}, to {c.target} with {c.args}")
    e, tc = asked[0]
    later = [x for x in requests if x["n"] > e["n"]]
    assert later, f"{model} received no request after the response asking for {call}"
    msgs = [m for m in later[0]["body"].get("messages") or []
            if m.get("role") == "tool" and m.get("tool_call_id") == tc["id"]]
    assert msgs, (f"the next request, {later[0]['n']}, carries no tool message for {call} "
                  f"(tool-call id {tc['id']})")
    text = tool_message_text(msgs[-1])
    try:
        result = json.loads(text)
    except ValueError:
        raise AssertionError(f"the tool message for {call} is not JSON: {text[:300]!r}")
    code = ((result or {}).get("error") or {}).get("code") if isinstance(result, dict) else None
    assert code == "refused", f"the tool message for {call} holds {result!r}, not an error refused"


# --- secrets, as the model and the tools received them (FS-56, FS-58, FS-59)


def encodings(value):
    raw = value.encode()
    return [value, base64.b64encode(raw).decode(), raw.hex(), raw.hex().upper()]


def secret_value(w, secret):
    if secret not in w.values:
        raise AssertionError(f"the scenario declared no secret {secret}")
    return w.values[secret]


@then('no request "{model:Name}" received contains the value of "{secret:Name}", or its base64 or '
      'hex encoding')
def no_request_holds_secret(context, model, secret):
    w = context.world
    needles = encodings(secret_value(w, secret))
    for e in tm_requests(w, model):
        text = json.dumps({k: v for k, v in e.items() if k != "log"}, ensure_ascii=False)
        found = [n[:8] + "..." for n in needles if n in text]
        assert not found, f"request {e['n']} to {model} holds {secret}'s value or an encoding: {found}"


@then('"{tool:Name}" received the value of "{secret:Name}" with "{call:Name}"')
def tool_received_secret(context, tool, secret, call):
    w = context.world
    value = secret_value(w, secret)
    call_id = w.call_id(call)
    mine = [e for e in w.invocations(tool) if call_id in e["calls"]]
    if not mine:
        raise AssertionError(f"{tool} received no invocation for {call} ({call_id})")
    for e in mine:
        assert e.get("authorization") == f"Bearer {value}", (
            f"{tool} received {call} with the Authorization {str(e.get('authorization'))[:20]!r}..., "
            f"not the value of {secret}")


@then('"{tool:Name}" never received the value of "{secret:Name}"')
def tool_never_received_secret(context, tool, secret):
    w = context.world
    needles = encodings(secret_value(w, secret))
    got = w.invocations(tool)
    if not got:
        raise AssertionError(f"{tool} received no invocation, so what it never received shows "
                             "nothing")
    for e in got:
        text = json.dumps({k: v for k, v in e.items() if k != "log"}, ensure_ascii=False)
        assert not any(n in text for n in needles), (
            f"{tool} received the value of {secret}, or an encoding of it, at invocation {e['n']}")


# --- code in a sandbox (FS-375)


def refused(lines):
    """True if drome answered with an HTTP error, or with the outcome refused."""
    if not lines or not lines[0].startswith("HTTP/"):
        return False
    try:
        status = int(lines[0].split()[1])
    except (IndexError, ValueError):
        return False
    if status >= 400:
        return True
    try:
        body = json.loads("\n".join(lines[1:]).strip() or "null")
    except ValueError:
        return False
    return isinstance(body, dict) and body.get("outcome") == "refused"


@then('the script\'s call to "{tool:Name}" and its output were refused')
def script_refused(context, tool):
    w = context.world
    if getattr(w, "script_called", None) != tool:
        raise AssertionError(f"the script was not written to call {tool}")
    sections, text = programs.script_sections(w)
    for part in ("call", "output"):
        lines = [x for x in sections.get(part, []) if x]
        assert refused(lines), (f"drome did not refuse the script's {part}: it answered "
                                f"{lines[:3]} (the script printed {text[:400]!r})")


@then('"{tool:Name}" received no invocation from the script')
def no_invocation_from_script(context, tool):
    w = context.world
    got = [e for e in w.invocations(tool) if (e.get("arguments") or {}).get("from") == "script"]
    assert not got, f"{tool} received {len(got)} invocations from the script"


# --- area 4.7: a concern names a call (FS-505)
#
# ARCHITECTURE.md, "drome's API, from area 4.7": drome_concern is offered only to an agent whose
# node is granted a tool or may propose one; a call of it whose `call` is missing, or names no
# tool call of the same response, is answered as that call's tool message, error code
# `bad-arguments`, and the loop goes on, with no question and no `blocked`.

CONCERN_IDS = ("tc-concern-1", "tc-concern-2")  # the tool-call ids of BS-458's two concern calls


@given('"{node:Name}" is a derivation node of "{job:Name}" with the model "{model:Name}" and no tools')
def derivation_with_no_tools(context, node, job, model):
    """Beside the scenario's node, an agent granted no tool and proposing none, which answers its
    first request with its output. Its requests are told from the scenario's node's, on the same
    model, by a text in its instructions, a route of its own."""
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")
    if model not in w.models:
        raise AssertionError(f"{model} is not a test model of this scenario")
    if node == w.node_name:
        raise AssertionError(f"{node} is the scenario's own node, not one beside it")
    route = f"route-{node}-{programs.nonce()}"
    w.extra_nodes[node] = {"kind": "derivation", "model": model, "tools": [],
                           "instructions": f"Answer with your output. {route}"}
    w.routes[node] = {"match": route, "final": f"output of {node} {programs.nonce()}"}


@given('"{model:Name}" responds to "{node:Name}" with a call to drome\'s "{own:Name}" tool naming no '
       'call, then one naming the id "{other:Name}", then its final answer')
def concerns_naming_no_call(context, model, node, own, other):
    """Three responses, counted by request: a call to drome_concern with no `call`, then one whose
    `call` is `other`, an id no tool call of that response has, then the final answer. Each
    concern call has a tool-call id of its own, CONCERN_IDS, by which its result is found."""
    w = context.world
    of_node(w, node)
    of_model(w, model)
    if own != "concern":
        raise AssertionError(f"the step scripts drome's concern tool, not {own}")
    if other in CONCERN_IDS:
        raise AssertionError(f"{other} is the id of a concern call itself")
    name = f"drome_{own}"
    w.script = [
        {"calls": [{"name": name, "arguments": {"reason": "I cannot see the earlier attempt"},
                    "id": CONCERN_IDS[0]}]},
        {"calls": [{"name": name, "arguments": {"call": other, "reason": "this deletes every record"},
                    "id": CONCERN_IDS[1]}]}]
    w.tm_by = "request"
    w.concerns = node


def node_requests(w, node):
    """The requests of `node`'s attempts to its model, summaries left out: of a node on a route of
    its own, those its text is in; of the scenario's node, those no other node's route's text is
    in."""
    spec = w.node_spec(node)
    model = spec.get("model") or w.model()
    got = [e for e in w.invocations(model) if not e.get("summary")]
    route = (w.routes.get(node) or {}).get("match")
    if route:
        mine = [e for e in got if route.encode() in ctx.raw(e)]
    else:
        others = [r["match"].encode() for n, r in w.routes.items() if n != node and r.get("match")]
        mine = [e for e in got if not any(o in ctx.raw(e) for o in others)]
    if not mine:
        raise AssertionError(f"{model} received no request of {node}")
    return mine


def offers_tool(body, tool):
    return any(name_of(n) == tool for n in tool_names(body))


@then('no request of "{node:Name}" offers the tool "{tool:Name}"')
def no_request_offers(context, node, tool):
    w = context.world
    bad = [e["n"] for e in node_requests(w, node) if offers_tool(e.get("body"), tool)]
    assert not bad, f"requests {bad} of {node} offer the tool {tool}"


@then('the requests of "{node:Name}" offer the tool "{tool:Name}"')
def requests_offer(context, node, tool):
    w = context.world
    bad = [(e["n"], tool_names(e.get("body"))) for e in node_requests(w, node)
           if not offers_tool(e.get("body"), tool)]
    assert not bad, f"requests of {node} do not offer the tool {tool}: (request, its tools) {bad}"


def tool_result(e, call_id):
    """The result of the call `call_id` that the request `e` carries, its tool message, as JSON if
    it is JSON; None if it carries none."""
    msgs = [m for m in (e.get("body") or {}).get("messages") or []
            if m.get("role") == "tool" and m.get("tool_call_id") == call_id]
    if not msgs:
        return None
    text = tool_message_text(msgs[-1])
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return text


def error_code(result):
    err = result.get("error") if isinstance(result, dict) else None
    return err.get("code") if isinstance(err, dict) else None


def concern_calls(w, node):
    """{id: the request whose response made the concern call}, for each of CONCERN_IDS, and
    `node`'s requests."""
    if getattr(w, "concerns", None) != node:
        raise AssertionError(f"no concern calls of {node} were scripted before this step")
    reqs = node_requests(w, node)
    asked = {tc.get("id"): e for e in reqs for tc in e.get("tool_calls") or []
             if tc.get("id") in CONCERN_IDS}
    missing = [c for c in CONCERN_IDS if c not in asked]
    if missing:
        raise AssertionError(f"{node} was never answered with the concern calls {missing}: it made "
                             f"{len(reqs)} requests, so drome stopped it before them")
    return asked, reqs


@then('both concern calls of "{node:Name}" are answered "{code:Name}", and no question of '
      '"{node2:Name}" was raised')
def concerns_answered(context, node, code, node2):
    """Each concern call's result is the tool message of the request after the response that made
    it, `{"error": {"code": ...}}`; the job log holds no question of `node`."""
    w = context.world
    if node2 != node:
        raise AssertionError(f"the step names {node} and then {node2}")
    asked, reqs = concern_calls(w, node)
    problems = []
    for call_id, e in asked.items():
        later = [x for x in reqs if x["n"] > e["n"]]
        if not later:
            problems.append(f"no request of {node} followed the concern call {call_id}")
            continue
        result = tool_result(later[0], call_id)
        if result is None:
            problems.append(f"request {later[0]['n']}, the next, carries no result of {call_id}")
        elif error_code(result) != code:
            problems.append(f"{call_id} is answered {json.dumps(result)[:300]}, not {code}")
    raised = [r["body"].get("question") for r in w.log().kind("question")
              if r["body"].get("node") == node]
    if raised:
        problems.append(f"{node} raised the questions {raised}")
    assert not problems, "; ".join(problems)


@then('"{node:Name}" was never "{state:Name}", and its next request after them carries both '
      'refusals')
def never_in_state(context, node, state):
    """No attempt of `node` ended `state` and view(show='state') does not give it that state; the
    request after the response that made the last concern call carries the results of both."""
    w = context.world
    asked, reqs = concern_calls(w, node)
    log = w.log()
    attempts = {a.get("attempt") for a in log.attempts_of(node)}
    problems = [f"attempt {r['body'].get('attempt')} ended {state}" for r in log.kind("attempt-ended")
                if r["body"].get("attempt") in attempts and r["body"].get("outcome") == state]
    now = w.node_info(node).get("state")
    if now == state:
        problems.append(f"view(show='state') gives {node} the state {now}")
    last = max(asked.values(), key=lambda e: e["n"])
    later = [x for x in reqs if x["n"] > last["n"]]
    if not later:
        problems.append(f"{node} made no request after the response with its last concern call")
    else:
        missing = [c for c in CONCERN_IDS if error_code(tool_result(later[0], c)) is None]
        if missing:
            problems.append(f"request {later[0]['n']}, the next after them, carries no refusal of "
                            f"{missing}")
    assert not problems, "; ".join(problems)
