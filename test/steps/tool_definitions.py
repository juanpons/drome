# SPDX-License-Identifier: Apache-2.0
"""Telling a model how to use a tool (BEHAVIOUR-SPECS.md, 1.13; ARCHITECTURE.md, "drome's API, from area
1.13"): a Tool's description and parameters are what a model is offered, from its manifest or read once
from its MCP server; a sandbox Tool's description ends with drome's paragraph on inputs, which
`drome-input` serves in every sandbox.

How the scenarios are set up is support/tool_defs.py's docstring.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import tool_defs as td  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import sha256  # noqa: E402


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- the Tools


@given('the Tool "{tool:Name}" declares the description "{text:Name}" and parameters with a required string '
       '"{param:Name}"')
def tool_declares(context, tool, text, param):
    the("Tool", tool, td.PROBE)
    w = context.world
    params = td.params_with_required_string(param)
    td.state(w)["declared"] = {"description": text, "parameters": params}
    td.declared_tool(w, text, params)


@given('a test tool server lists "{tool:Name}" with the description "{text:Name}" and an input schema with a '
       'required string "{param:Name}"')
def server_lists(context, tool, text, param):
    the("Tool", tool, td.PROBE)
    w = context.world
    params = td.params_with_required_string(param)
    td.state(w)["declared"] = {"description": text, "parameters": params}
    td.listing(w, [td.entry(tool, text, params)])


@given('the owner applied the Tool "{tool:Name}" on that server, declaring neither a description nor parameters')
def applied_on_server(context, tool):
    the("Tool", tool, td.PROBE)
    td.served_tool(context.world)


@given('the sandbox Tool "{tool:Name}" declares the description "{text:Name}"')
def sandbox_declares(context, tool, text):
    w = context.world
    td.state(w)["declared"] = {"description": text}
    td.sandbox_tool(w, tool, text)


@given('"{node:Name}" is an agent node on the test model granted "{tool:Name}"')
def agent_granted(context, node, tool):
    w = context.world
    if tool not in w.classes:
        raise AssertionError(f"the scenario applied no Tool {tool}")
    td.agent_node(w, node, tool)


# --- the applies


def applies(w, tool, endpoint, description=None, parameters=None):
    the("Tool", tool, td.PROBE)
    td.require(w)
    td.state(w)["declared"] = {"description": description, "parameters": parameters}
    td.apply(w, td.manifest(w, tool, endpoint, description=description, parameters=parameters))


@when('the owner applies the Tool "{tool:Name}" on a closed port, declaring neither a description nor '
      'parameters')
def applies_closed_neither(context, tool):
    w = context.world
    applies(w, tool, td.closed_endpoint(w))


@when('the owner applies the Tool "{tool:Name}" on a test tool server that lists only "{other:Name}", declaring '
      'neither')
def applies_lists_other(context, tool, other):
    w = context.world
    td.listing(w, [td.entry(other, "Another tool.", {"type": "object"})])
    applies(w, tool, td.server(w).endpoint)


@when('the owner applies the Tool "{tool:Name}" on a closed port, declaring a description and parameters')
def applies_closed_both(context, tool):
    w = context.world
    applies(w, tool, td.closed_endpoint(w), "Reads one probe.", td.params_with_required_string("id"))


@when('the owner applies the Tool "{tool:Name}" on a closed port, declaring a description and parameters of '
      'type "{t:Name}"')
def applies_closed_typed(context, tool, t):
    w = context.world
    applies(w, tool, td.closed_endpoint(w), "Reads one probe.", {"type": t})


@then('it is refused "{code:Name}", naming the refused connection')
def refused_connection(context, code):
    w = context.world
    got = td.answer(w)
    problems = td.refusal_problems(got, code)
    text = td.refusal_text(got).lower()
    port = str(td.state(w).get("closed"))
    if port not in text:
        problems.append(f"its reasons do not name the endpoint, port {port}")
    if "refused" not in text.replace(f'"{code}"', ""):
        problems.append("its reasons do not name the refused connection")
    no_problems(f"the apply answered {json.dumps(got)[:800]}", problems)


@then('it is refused "{code:Name}", naming "{name:Name}"')
def refused_naming(context, code, name):
    got = td.answer(context.world)
    problems = td.refusal_problems(got, code)
    if name not in td.refusal_text(got).replace(f'"{code}"', ""):
        problems.append(f"its reasons do not name {name}")
    no_problems(f"the apply answered {json.dumps(got)[:800]}", problems)


@then('it is refused "{code:Name}"')
def refused_code(context, code):
    got = td.answer(context.world)
    no_problems(f"the apply answered {json.dumps(got)[:800]}", td.refusal_problems(got, code))


@then('it is applied with its own definition')
def applied_own(context):
    w = context.world
    got = td.answer(w)
    if got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the Tool {got.get('outcome')!r}, not registered: {got.get('reasons')}")
    d = td.state(w)["declared"]
    no_problems("the Tool", td.definition_problems(w, td.PROBE, d["description"], d["parameters"], "declared"))


# --- the runs


@when('two jobs granted "{tool:Name}" run, and then the server\'s description of "{same:Name}" changes')
def two_jobs_run(context, tool, same):
    the("Tool", (tool, same), (td.PROBE, td.PROBE))
    w = context.world
    td.two_jobs(w)
    td.change_description(w)


@when('the test model calls that Tool once on "{node:Name}"')
def calls_that_tool_once(context, node):
    td.calls_once(context.world, node)


# --- what is offered


@then('every request of "{node:Name}" offers "{tool:Name}" with the description "{text:Name}" and those '
      'parameters')
def offers_declared(context, node, tool, text):
    w = context.world
    the("node", node, w.node_name)
    params = td.state(w)["declared"]["parameters"]
    no_problems(f"the requests of {node}", td.offers_problems(td.requests(w), tool, td.exact(text, params)))


@then('every request of both jobs offers "{tool:Name}" with the description "{text:Name}" and that input schema')
def offers_served(context, tool, text):
    w = context.world
    params = td.state(w)["declared"]["parameters"]
    no_problems("the requests of j1 and j2", td.offers_problems(td.requests(w), tool, td.exact(text, params)))


@then('every request of "{node:Name}" offers "{tool:Name}" with a description starting "{text:Name}" and then '
      'naming "{a:Name}" and "{b:Name}"')
def offers_paragraph(context, node, tool, text, a, b):
    w = context.world
    the("node", node, w.node_name)
    the("paragraph's commands", (a, b), td.PARAGRAPH)
    no_problems(f"the requests of {node}", td.offers_problems(td.requests(w), tool, td.paragraph_follows(text)))


@then('the server received one "tools/list"')
def one_tools_list(context):
    got = td.listings(context.world)
    assert got == 1, f"the test tool server answered {got} tools/list, not one"


@then('the object of "{tool:Name}" gives that description and schema as its version\'s definition')
def object_gives_definition(context, tool):
    w = context.world
    d = td.state(w)["declared"]
    no_problems(f"the Tool {tool}", td.definition_problems(w, tool, d["description"], d["parameters"], "served"))


# --- drome-input


@given('the Dataset "{name:Name}" holds the items "{a:Name}" and "{b:Name}", imported from a folder')
def dataset_from_folder(context, name, a, b):
    the("Dataset", name, td.DS)
    td.dataset_from_folder(context.world, a, b)


@given('"{node:Name}" reads the input "{notes:Name}" and the Dataset "{name:Name}", granted a sandbox Tool whose '
       'script runs "{c1:Name}", "{c2:Name}" and "{c3:Name}"')
def reads_inputs_granted(context, node, notes, name, c1, c2, c3):
    the("commands", (c1, c2, c3), ("drome-input list", f"drome-input read {notes}", "drome-input read other"))
    the("Dataset", name, td.DS)
    td.reader_node(context.world, node, notes, name)


@then('the list names "{notes:Name}" and the items of "{name:Name}" with their paths "{a:Name}" and "{b:Name}"')
def list_names(context, notes, name, a, b):
    w = context.world
    sec, text = td.sections(w)
    lines = [x for x in sec.get("list") or [] if x]
    problems = []
    if td.status_of(sec, "list") != "0":
        problems.append(f"drome-input list exited {td.status_of(sec, 'list')}")
    digest = sha256(w.emitted[notes])
    if not any(notes in x and digest in x for x in lines):
        problems.append(f"no line names {notes} with its digest {digest}")
    items = td.state(w).get("items") or {}
    for path in (a, b):
        item = items.get(path) or {}
        d = item.get("digest")
        if not any(path in x and (d is None or d in x) for x in lines):
            problems.append(f"no line names the item {path} of {name} with its digest {d}")
    no_problems(f"the list printed {lines} (the script printed {text[:600]!r})", problems)


@then('the read of "{notes:Name}" gives its bytes, recorded as a read of the attempt')
def read_gives_bytes(context, notes):
    w = context.world
    sec, text = td.sections(w)
    problems = []
    if td.status_of(sec, notes) != "0":
        problems.append(f"drome-input read {notes} exited {td.status_of(sec, notes)}")
    inner = json.loads(w.emitted[notes].decode())
    got = "\n".join(sec.get(notes) or [])
    if inner not in got:
        problems.append(f"it wrote {got[:300]!r}, not the bytes of {notes}, {w.emitted[notes]!r}")
    log = w.log()
    attempts = {a.get("attempt") for a in log.attempts_of(w.node_name)}
    digest = sha256(w.emitted[notes])
    reads = {r["body"].get("artifact") for r in log.kind("read") if r["body"].get("attempt") in attempts}
    if digest not in reads:
        problems.append(f"no read record of the attempts {sorted(a for a in attempts if a)} names {digest}; "
                        f"they name {sorted(x for x in reads if x)}")
    no_problems(f"the read (the script printed {text[:600]!r})", problems)


@then('the read of "{other:Name}" exits {n:d}, naming "{same:Name}"')
def read_exits(context, other, n, same):
    the("name", same, other)
    sec, text = td.sections(context.world)
    problems = []
    if td.status_of(sec, other) != str(n):
        problems.append(f"drome-input read {other} exited {td.status_of(sec, other)}, not {n}")
    if other not in "\n".join(sec.get(other) or []):
        problems.append(f"what it wrote does not name {other}: {sec.get(other)}")
    no_problems(f"the read (the script printed {text[:600]!r})", problems)
