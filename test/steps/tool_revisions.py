# SPDX-License-Identifier: Apache-2.0
"""MCP's revision on both sides (BEHAVIOUR-SPECS.md, 10.1; ARCHITECTURE.md, "MCP's revision, on both
sides"): what drome's tool client sends a test tool server, and what `drome mcp` answers the
test's own clients. The steps other areas of section 10 share are here too: the test model's
calls of a Tool, a result reaching its node, and an attempt that failed with a class and a reason.

How the scenarios are set up is support/ext_tools.py's and support/mcp_clients.py's docstrings.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import ext_tools as xt  # noqa: E402
from support import mcp_clients as mc  # noqa: E402
from support import server_calls  # noqa: E402
from support import types  # noqa: E402,F401

AREA = "10.1"
TIMES = {"once": 1, "twice": 2}


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


def area_of(w, tool):
    """The area a call of `tool` belongs to: 10.3 for a started Tool, 10.2 for `slow`, else 10.1."""
    doc = (xt.state(w).get("tools") or {}).get(tool) or {}
    if "server" in (doc.get("spec") or {}):
        return "10.3"
    return "10.2" if tool == xt.SLOW else AREA


# --- the test tool servers and their Tools


@given('a modern test tool server lists "{tool:Name}", and the owner applied the Tool "{same:Name}" on it, '
       'declaring neither a description nor parameters')
def modern_lists(context, tool, same):
    the("Tool", (tool, same), (xt.PROBE, xt.PROBE))
    xt.endpoint_tool(context.world, tool, AREA, declare=False)


@given('a legacy test tool server serves "{tool:Name}", declared with a description and parameters')
def legacy_serves(context, tool):
    w = context.world
    xt.require(w, AREA)
    xt.server(w).control("mode", {"mode": "legacy"})
    xt.endpoint_tool(w, tool, AREA)


@given('a test tool server answers every modern request with the error -32022, supporting only "{version:Name}"')
def neither(context, version):
    w = context.world
    the("version", version, "2027-01-01")
    xt.require(w, AREA)
    xt.server(w).control("mode", {"mode": "neither"})


@given('"{node:Name}" is an agent node on the test model granted its Tool "{tool:Name}", declared with a '
       'description and parameters')
def agent_granted_its_tool(context, node, tool):
    w = context.world
    xt.endpoint_tool(w, tool, AREA)
    xt.agent(w, node, tool)
    xt.fails_once(w)


@given('"{node:Name}" is an agent node on the test model granted "{tool:Name}", declared with a description and '
       'parameters')
def agent_granted_declared(context, node, tool):
    """BS-822: the started Tool a step before applied, which declares both as every started test tool does."""
    w = context.world
    doc = (xt.state(w).get("tools") or {}).get(tool)
    if doc is None or not {"description", "parameters"} <= set(server_calls.one_call(doc["spec"], tool)):
        raise AssertionError(f"the scenario applied no Tool {tool} declaring a description and parameters")
    xt.agent(w, node, tool)
    xt.state(w)["fails"] = True


# --- the test model's calls


@when('the test model calls "{tool:Name}" {times:Word} on "{node:Name}"')
def model_calls(context, tool, times, node):
    w = context.world
    if times not in TIMES:
        raise AssertionError(f"the test model calls a Tool once or twice, not {times}")
    xt.model_calls(w, node, tool, TIMES[times], area_of(w, tool))


def reached_problems(w, node):
    ids = xt.state(w).get("ids") or []
    missing = [x for x in ids if not xt.reached(w, x)]
    return [f"no request of {node} carries the result of the call with id {x}" for x in missing]


@then('the result of the call reached "{node:Name}"')
def result_reached(context, node):
    w = context.world
    xt.no_problems(f"the requests of {node}; {mc.op.node_story(w, node)}", reached_problems(w, node))


@then('both results reached "{node:Name}"')
def both_reached(context, node):
    w = context.world
    the("number of calls", len(xt.state(w).get("ids") or []), 2)
    xt.no_problems(f"the requests of {node}; {mc.op.node_story(w, node)}", reached_problems(w, node))


# --- an attempt that failed


@then('the attempt of "{node:Name}" failed with class "{cls:Name}" and the reason "{code:Name}", naming '
      '"{what:Name}"')
def failed_naming(context, node, cls, code, what):
    w = context.world
    xt.no_problems(f"the attempt of {node}", xt.failure_problems(w, node, cls, code, [what]))


@then('the attempt of "{node:Name}" failed with class "{cls:Name}" and the reason "{code:Name}", holding '
      '"{what:Name}"')
def failed_holding(context, node, cls, code, what):
    w = context.world
    xt.no_problems(f"the attempt of {node}", xt.failure_problems(w, node, cls, code, [what]))


@then('the attempt of "{node:Name}" failed with class "{cls:Name}" and the reason "{code:Name}", holding '
      '"{a:Name}" and "{b:Name}"')
def failed_holding_two(context, node, cls, code, a, b):
    w = context.world
    xt.no_problems(f"the attempt of {node}", xt.failure_problems(w, node, cls, code, [a, b]))


@then('the attempt of "{node:Name}" failed with class "{cls:Name}" and the reason "{code:Name}"')
def failed_with_reason(context, node, cls, code):
    w = context.world
    xt.no_problems(f"the attempt of {node}", xt.failure_problems(w, node, cls, code))


# --- what the server received (BS-747 to BS-749)


def posts(w):
    return [e for e in xt.server(w).received() if e.get("http") == "POST" and e.get("method")]


@then('the server received a "tools/list" and a "tools/call", each with the protocol version "{version:Name}", '
      'client capabilities and the client name "{name:Name}" in its "_meta"')
def received_modern(context, version, name):
    w = context.world
    problems = []
    for method in ("tools/list", "tools/call"):
        got = xt.received(w, method)
        if not got:
            problems.append(f"it received no {method}")
        for e in got:
            meta = e.get("meta") or {}
            if meta.get(xt.V) != version:
                problems.append(f"a {method} carries the protocol version {meta.get(xt.V)!r}")
            if not isinstance(meta.get(xt.CAPS), dict):
                problems.append(f"a {method} carries the client capabilities {meta.get(xt.CAPS)!r}")
            info = meta.get(xt.INFO) or {}
            if not isinstance(info, dict) or info.get("name") != name or not info.get("version"):
                problems.append(f"a {method} carries the client info {info!r}, not {name} and its version")
    if len(xt.received(w, "tools/call")) != 1:
        problems.append(f"it received {len(xt.received(w, 'tools/call'))} tools/call, not one")
    xt.no_problems(f"the server received {xt.summary(posts(w))}", problems)


@then('each carried the headers "MCP-Protocol-Version: {version}" and "Mcp-Method", the call also '
      '"Mcp-Name: {tool:Name}"')
def carried_headers(context, version, tool):
    w = context.world
    problems = []
    for e in xt.received(w, "tools/list") + xt.received(w, "tools/call"):
        h = e.get("headers") or {}
        if h.get("mcp-protocol-version") != version:
            problems.append(f"a {e['method']} carries MCP-Protocol-Version {h.get('mcp-protocol-version')!r}")
        if h.get("mcp-method") != e["method"]:
            problems.append(f"a {e['method']} carries Mcp-Method {h.get('mcp-method')!r}")
        if e["method"] == "tools/call" and h.get("mcp-name") != tool:
            problems.append(f"the call carries Mcp-Name {h.get('mcp-name')!r}, not {tool}")
    xt.no_problems("the requests' headers", problems)


@then('the server received no "initialize" and no "Mcp-Session-Id"')
def no_initialize_no_session(context):
    w = context.world
    got = xt.server(w).received()
    problems = []
    if any(e.get("method") == "initialize" for e in got):
        problems.append("it received an initialize")
    if any("mcp-session-id" in (e.get("headers") or {}) for e in got):
        problems.append("a request carries Mcp-Session-Id")
    xt.no_problems(f"the server received {xt.summary(got)}", problems)


@then('the server received no "initialize"')
def no_initialize(context):
    w = context.world
    if xt.state(w).get("started"):
        # BS-822: a started server's requests are those it wrote to its standard error.
        said = xt.started_stderr(w)
        if "mcptool: request initialize" in said:
            raise AssertionError(f"the started server received an initialize: {said[-600:]!r}")
        return
    got = xt.server(w).received()
    if not got:
        raise AssertionError("the server received no request at all, so drome never asked it")
    xt.no_problems(f"the server received {xt.summary(got)}",
                   ["it received an initialize"] if any(e.get("method") == "initialize" for e in got) else [])


@then('the server received one modern request, which it answered 400, then one "initialize" at "{version:Name}" '
      'and two legacy "tools/call"')
def fell_back_once(context, version):
    w = context.world
    got = posts(w)
    modern = [e for e in got if (e.get("meta") or {}).get(xt.V)]
    inits = [e for e in got if e.get("method") == "initialize"]
    calls = [e for e in got if e.get("method") == "tools/call" and not (e.get("meta") or {}).get(xt.V)]
    problems = []
    if len(modern) != 1 or modern[0].get("status") != 400 or got[0] is not modern[0]:
        problems.append(f"it received {len(modern)} modern requests, answered "
                        f"{[e.get('status') for e in modern]}, not one, first, answered 400")
    if len(inits) != 1 or inits[0].get("protocolVersion") != version:
        problems.append(f"it received the initializes {[e.get('protocolVersion') for e in inits]}, not one at "
                        f"{version}")
    if len(calls) != 2 or any(not e.get("session") or e.get("status") != 200 for e in calls):
        problems.append(f"it received {len(calls)} legacy tools/call, with the sessions "
                        f"{[bool(e.get('session')) for e in calls]}, not two in its session")
    if inits and calls and min(e["n"] for e in calls) < inits[0]["n"]:
        problems.append("a tools/call came before the initialize")
    xt.no_problems(f"the server received {xt.summary(got)}", problems)


# --- drome mcp (BS-750 to BS-753)


@when('a modern client sends "server/discover", "tools/list" and a "tools/call" of "{tool:Name}" to "drome mcp"')
def modern_sends_three(context, tool):
    w = context.world
    xt.require(w, AREA)
    s = mc.state(w)
    s["discover"] = mc.ask(w, "modern", "server/discover")
    s["list"] = mc.ask(w, "modern", "tools/list")
    s["call"] = mc.call(w, "modern", tool, {})
    s["tool"] = tool


@then('the discovery lists the versions "{a:Name}" and "{b:Name}", the capabilities "tools" and "resources", the '
      'extension "{ext:Name}", the server\'s name and version in its "_meta", and its instructions')
def discovery_lists(context, a, b, ext):
    w = context.world
    got = mc.result_of(mc.state(w)["discover"], "server/discover")
    caps = got.get("capabilities") or {}
    problems = []
    if sorted(got.get("supportedVersions") or []) != sorted([a, b]):
        problems.append(f"its versions are {got.get('supportedVersions')!r}")
    problems += [f"its capabilities hold no {c}" for c in ("tools", "resources") if c not in caps]
    if ext not in (caps.get("extensions") or {}):
        problems.append(f"its extensions are {caps.get('extensions')!r}")
    legacy = mc.client(w, "legacy").initialized or {}
    if not got.get("instructions") or got.get("instructions") != legacy.get("instructions"):
        problems.append(f"its instructions are {str(got.get('instructions'))[:80]!r}, not those a legacy "
                        "client is given at its handshake")
    info = (got.get("_meta") or {}).get("io.modelcontextprotocol/serverInfo") or {}
    if not isinstance(info, dict) or not info.get("name") or not info.get("version"):
        problems.append(f"its _meta gives the name and version {info!r}")
    xt.no_problems(f"the discovery {json.dumps(got)[:600]}", problems)


@then('the list and the call are answered with the result type "{kind:Name}"')
def list_and_call_typed(context, kind):
    s = mc.state(context.world)
    problems = []
    for what in ("list", "call"):
        got = mc.result_of(s[what], f"the {what}")
        if got.get("resultType") != kind:
            problems.append(f"the {what}'s result type is {got.get('resultType')!r}")
    xt.no_problems("the modern client's answers", problems)


@then('the list names the tools, and "{tool:Name}" answers the object, that a legacy client is given')
def same_as_legacy(context, tool):
    w = context.world
    s = mc.state(w)
    old = mc.client(w, "legacy")
    names = sorted(t.get("name") for t in mc.result_of(s["list"], "the list").get("tools") or [])
    problems = []
    if names != sorted(old.tools or {}):
        problems.append(f"the modern list names {names}, the legacy one {sorted(old.tools or {})}")
    new = mc.json_of(mc.result_of(s["call"], f"the call of {tool}"))
    was = mc.json_of(mc.result_of(old.legacy("tools/call", {"name": tool, "arguments": {}}), "the legacy call"))
    if new is None or new != was:
        problems.append(f"{tool} answers {json.dumps(new)[:300]} to the modern client and "
                        f"{json.dumps(was)[:300]} to the legacy one")
    xt.no_problems("what the two clients are given", problems)


@given('the conversation "{c:Name}" holds nothing after message {n:d}')
def holds_nothing(context, c, n):
    w = context.world
    the("message", n, 0)
    xt.require(w, AREA)
    mc.conversation(w, c)


@when('a legacy client initializes and calls "messages" on "{c:Name}" after {n:d} with a wait of {seconds:d} '
      'seconds')
def legacy_reads(context, c, n, seconds):
    w = context.world
    xt.require(w, AREA)
    s = mc.state(w)
    s["read"] = mc.call(w, "legacy", "messages", mc.messages_args(c, n, seconds))
    s["seconds"] = seconds


@then('the handshake answers the version "{version:Name}"')
def handshake_version(context, version):
    w = context.world
    older = (xt.state(w).get("outside clients") or {}).get("client") if xt.mine(w) else None
    if older is not None:
        # Area 10.12: the handshake of the test's client of the older revision with a server that
        # is no drome (support/outside_clients.py).
        got = older.initialized or {}
        if got.get("protocolVersion") != version:
            raise AssertionError(f"the handshake answered {json.dumps((older.opened or {}).get('message'))[:400]}, "
                                 f"not the version {version}")
        return
    got = mc.client(w, "legacy").initialized or {}
    if got.get("protocolVersion") != version:
        raise AssertionError(f"the handshake answered {json.dumps(got)[:400]}, not the version {version}")


@then('the call is answered after {seconds:d} seconds with no messages, and no result holds a result type')
def answered_after_no_type(context, seconds):
    w = context.world
    s = mc.state(w)
    problems = mc.held_read_problems(s["read"], seconds)
    old = mc.client(w, "legacy")
    listed = old.legacy("tools/list")
    for what, got in (("the read", s["read"]), ("a tools/list", listed)):
        if "resultType" in (got.get("result") or {}):
            problems.append(f"{what}'s result holds the result type {got['result']['resultType']!r}")
    xt.no_problems(f"the legacy read, {mc.said(s['read'])}", problems)


@when('a client sends "tools/list" to "drome mcp" with the protocol version "{version:Name}"')
def sends_unknown_version(context, version):
    w = context.world
    xt.require(w, AREA)
    mc.state(w)["unknown"] = mc.client(w, "modern").modern("tools/list", version=version)


@then('it is answered with the error {code:d}, supporting "{a:Name}" and "{b:Name}" and naming "{requested:Name}" '
      'as requested')
def answered_unsupported(context, code, a, b, requested):
    got = mc.state(context.world)["unknown"]
    err = got.get("error") or {}
    data = err.get("data") or {}
    problems = []
    if err.get("code") != code:
        problems.append(f"its error is {err.get('code')!r}")
    if sorted(data.get("supported") or []) != sorted([a, b]):
        problems.append(f"it supports {data.get('supported')!r}")
    if data.get("requested") != requested:
        problems.append(f"it names {data.get('requested')!r} as requested")
    xt.no_problems(f"the answer {mc.said(got)}", problems)


@given('the job "{job:Name}" has succeeded')
def job_succeeded(context, job):
    w = context.world
    xt.require(w, AREA)
    xt.state(w)
    mc.gated_job(w, job, "n1")
    mc.start_job(w)
    mc.release(w)
    mc.succeeded(w)


def shape_call(context, tool, arguments):
    w = context.world
    xt.require(w, AREA)
    s = mc.state(w)
    s["list"] = mc.ask(w, "modern", "tools/list")
    s["call"] = mc.call(w, "modern", tool, arguments)
    s["tool"] = tool


@when('a modern client lists the tools of "drome mcp" and calls "{tool:Name}" with nothing')
def lists_and_calls(context, tool):
    shape_call(context, tool, {})


@when('a modern client lists the tools of "drome mcp" and calls "{tool:Name}" on "{job:Name}"')
def lists_and_calls_on(context, tool, job):
    w = context.world
    the("job", job, w.job_name)
    shape_call(context, tool, {"job": w.job_id})


def listed_tool(w, tool):
    tools = {t.get("name"): t for t in mc.result_of(mc.state(w)["list"], "the list").get("tools") or []}
    if tool not in tools:
        raise AssertionError(f"drome mcp lists no {tool}, only {sorted(tools)}")
    return tools[tool]


@then('"{tool:Name}" is listed with an output schema of an object')
def listed_with_schema(context, tool):
    schema = listed_tool(context.world, tool).get("outputSchema")
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise AssertionError(f"{tool} is listed with the output schema {json.dumps(schema)[:400]}")


@then("the result's structured content is valid against it and equals the JSON of its text")
def structured_valid(context):
    from jsonschema import Draft202012Validator
    w = context.world
    s = mc.state(w)
    result = mc.result_of(s["call"], f"the call of {s['tool']}")
    schema = listed_tool(w, s["tool"]).get("outputSchema") or {}
    doc = result.get("structuredContent")
    problems = []
    if result.get("isError"):
        problems.append(f"it is an error: {mc.text_of(result)[:300]!r}")
    if not isinstance(doc, dict):
        problems.append(f"its structured content is {json.dumps(doc)[:200]}, not an object")
    else:
        problems += [f"it is not valid: {e.message[:200]}" for e in
                     list(Draft202012Validator(schema).iter_errors(doc))[:3]]
        if doc != mc.json_of(result):
            problems.append(f"its text holds {mc.text_of(result)[:200]!r}, not the same object")
    xt.no_problems(f"the result of {s['tool']}", problems)
