# SPDX-License-Identifier: Apache-2.0
"""A Tool is a server (BEHAVIOUR-SPECS.md, 11.1; ARCHITECTURE.md, "A Tool is a server (area 11.1)"):
a server Tool's manifest lists its calls, each with its class; a node is granted a call, or the
Tool for all its calls; and a call the manifest does not list is made by no one.

- What each wording means, and what each scenario's Tool, node and job are, is support/
  server_tools.py's header; what the section shares, `kit` among it, is support/plugins.py's.
- **"The Tool is applied"** and **"the Tool is refused as not matching the schema"** read drome's
  answer to the owner's last apply of a Tool, where area 1.13 keeps it (support/tool_defs.py):
  area 11.4's applies are read by the same two.
- **"`<member>` declares a job whose node's `tools` is …"** serves area 11.3 too (BS-889).
- Wordings other areas defined serve these scenarios where they say the same: "the job runs"
  (steps/jobs.py), "the job is admitted" and "the job is rejected" (steps/exports.py), "the job
  is rejected, naming …" (steps/model_inputs.py), "the recorded kind of …" (steps/state.py), and
  area 10.5's `drome-call` steps (steps/drome_call.py), whose node BS-868 and BS-876 run.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import plugins as pl  # noqa: E402
from support import projects as pj  # noqa: E402
from support import server_tools as st  # noqa: E402
from support import tool_defs as td  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import name_of  # noqa: E402


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


# --- BS-859 to BS-862, BS-870, BS-871 and BS-877: what the owner applies


@when('the owner applies an endpoint Tool with no "calls"')
def applies_no_calls(context):
    w = context.world
    st.apply(w, st.EP, st.no_calls(st.kit_endpoint(w)))


@when('the owner applies a started Tool with an empty "calls"')
def applies_empty_calls(context):
    from support import programs
    w = context.world
    st.require(w)
    st.apply(w, st.EP, st.empty_calls(f"docker.io/drome-test/no-such-image:{programs.nonce()}"))


@when('the owner applies drome\'s ssh Tool with the call "{name:Name}"')
def applies_ssh_with_call(context, name):
    from support import programs
    w = context.world
    st.require(w)
    w.apply([{"apiVersion": "drome/v0", "kind": "Secret", "metadata": {"name": st.SSH_SECRET, "version": 1},
              "spec": {"value": f"key-{programs.nonce()}"}}])
    st.apply(w, st.EP, st.ssh_spec(calls={name: st.call()}))


@when('the owner applies a Tool of class "sandbox" with the call "{name:Name}"')
def applies_sandbox_with_call(context, name):
    from doubles import sandbox
    w = context.world
    st.require(w)
    st.apply(w, st.EP, st.sandbox_spec(sandbox.IMAGE, sandbox.COMMAND, {name: st.call()}), source=False)


@when('the owner applies an endpoint Tool listing the call "{name:Name}" of class "reads"')
def applies_listing(context, name):
    """`read` is read from the server, which lists it (BS-859); a name the server does not list
    declares its own definition (BS-870)."""
    w = context.world
    endpoint = st.kit_endpoint(w)
    served = name in [e["name"] for e in pl.listed(w)]
    st.apply(w, st.EP, st.one_call(endpoint, name) if served else st.named_call(endpoint, name))


@when('the owner applies an endpoint Tool listing the call "read", declaring "{field:Name}" beside "calls"')
def applies_beside(context, field):
    w = context.world
    st.apply(w, st.EP, st.beside(st.kit_endpoint(w), field))


@when('the owner applies an endpoint Tool whose call "write", of class "acts", declares a risk class, an '
      'idempotency key, a target argument, a compensation, a description and parameters')
def applies_all_on_call(context):
    w = context.world
    st.apply(w, st.EP, st.all_on_call(st.kit_endpoint(w)))


def applies_one_call(context, row):
    w = context.world
    st.apply(w, st.EP, st.whose_one_call(st.kit_endpoint(w), row))


@when('the owner applies an endpoint Tool whose one call is of class "acts" with no compensation')
def applies_acts_no_compensation(context):
    applies_one_call(context, 'of class "acts" with no compensation')


@when('the owner applies an endpoint Tool whose one call is of class "acts" with no risk class')
def applies_acts_no_risk(context):
    applies_one_call(context, 'of class "acts" with no risk class')


@when('the owner applies an endpoint Tool whose one call is of no class, with no compensation and no risk '
      'class')
def applies_unclassed_bare(context):
    applies_one_call(context, "of no class, with no compensation and no risk class")


@when('the owner applies an endpoint Tool whose one call is of no class, with a compensation and a risk class')
def applies_unclassed_whole(context):
    applies_one_call(context, "of no class, with a compensation and a risk class")


@when('the owner applies an endpoint Tool whose name has 30 characters, listing a call whose name has '
      '{length:d} characters')
def applies_long_name(context, length):
    w = context.world
    name = st.call_of_length(length)
    st.apply(w, st.LONG_TOOL, st.named_call(st.kit_endpoint(w), name))
    st.state(w)["long call"] = name


@when('the owner applies an endpoint Tool whose call\'s compensation names the tool "{reference:Name}"')
def applies_compensated(context, reference):
    """The Tools `kit`, listing two calls, and `probe`, listing one, are applied first."""
    w = context.world
    st.ensure_kit(w)
    st.ensure_probe(w)
    st.apply(w, st.EP, st.compensated_by(st.kit_endpoint(w), reference))


@when('the owner applies a Tool naming "{server:Name}" that lists "read", declaring neither a description nor '
      'parameters, and "absent", declaring {declaring:Name}')
def applies_absent(context, server, declaring):
    w = context.world
    the("test tool server", server, st.KIT)
    st.apply(w, st.EP, st.absent_spec(st.kit_endpoint(w), declaring))


@then('the Tool is applied')
def tool_applied(context):
    pl.no_problems("the owner's apply", st.applied_problems(td.answer(context.world)))


@then('the Tool is refused as not matching the schema')
def tool_refused_by_schema(context):
    pl.no_problems("the owner's apply", st.refusal_problems(td.answer(context.world)))


@then('the Tool is refused "{code:Name}", naming the call')
def tool_refused_naming_call(context, code):
    w = context.world
    name = st.state(w).get("long call")
    if not name:
        raise AssertionError("the scenario applied no Tool listing a call of a given length")
    pl.no_problems("the owner's apply", st.refusal_problems(td.answer(w), code, naming=(name,)))


@then('the Tool is refused "{code:Name}", naming "{what:Name}"')
def tool_refused_naming(context, code, what):
    pl.no_problems("the owner's apply", st.refusal_problems(td.answer(context.world), code, naming=(what,)))


@then('the Tool is refused "{code:Name}", naming "{what:Name}" and not "{other:Name}"')
def tool_refused_naming_not(context, code, what, other):
    pl.no_problems("the owner's apply",
                   st.refusal_problems(td.answer(context.world), code, naming=(what,), not_naming=(other,)))


@then('no version of the Tool is recorded')
def no_version_recorded(context):
    from support import registrations as rg
    w = context.world
    a = st.applied(w)
    version = a["doc"]["metadata"]["version"]
    got = rg.object_or_none(w, "Tool", a["name"], version)
    assert got is None, f"object(Tool, {a['name']}, {version}) gives {json.dumps(got)[:400]}"


# --- BS-863, BS-864 and BS-869: the Tools a scenario applies itself


@given('a Tool naming "{server:Name}" whose call "write" has no class, a compensation of none and the risk '
       'class "{risk:Name}"')
def unclassed_tool(context, server, risk):
    w = context.world
    st.require(w)
    the("test tool server and risk class", (server, risk), (st.KIT, st.RISK))
    pl.registered(w, pl.tool_manifest(w, st.KIT, st.unclassed_write(st.kit_endpoint(w))), st.AREA)


@given('the owner applied the Tool "{tool:Name}" whose call "read" declares neither a description nor '
       'parameters and whose call "write" declares both')
def served_and_declared(context, tool):
    w = context.world
    st.require(w)
    the("Tool", tool, st.KIT)
    endpoint = st.kit_endpoint(w)
    st.state(w)["first served"] = pl.listed_entry(w, "read")
    pl.registered(w, pl.tool_manifest(w, tool, st.served_and_declared(endpoint)), st.AREA)


@given('the descriptions "{server:Name}" serves were then changed')
def descriptions_changed(context, server):
    w = context.world
    st.require(w)
    pl.change_description(w, server)


@given('the owner applied version {n:d} of the Tool "{tool:Name}"')
def applied_version(context, n, tool):
    w = context.world
    st.require(w)
    the("Tool", tool, st.KIT)
    while w.versions.get(tool, 0) < n:
        pl.kit_tool(w, st.AREA, name=tool)
    the("version", w.versions[tool], n)


# --- the agent node


@given('"{node:Name}" is an agent node granted that Tool, the test model scripted to call "{call:Name}" of it')
def agent_granted_that(context, node, call):
    w = context.world
    st.require(w)
    st.agent(w, node, [st.KIT], [(st.KIT, call)], approve=st.acts(w, st.KIT, call))


@given('"{node:Name}" is an agent node whose "tools" is "{tools:Name}", the test model scripted to call '
       '"{call:Name}" of "{tool:Name}"')
def agent_calls_one(context, node, tools, call, tool):
    w = context.world
    st.ensure_kit(w)
    st.agent(w, node, [tools], [(tool, call)],
             approve=st.granted([tools], tool, call) and st.acts(w, tool, call))


@given('"{node:Name}" is an agent node whose "tools" is "{tools:Name}", the test model scripted to call '
       '"{a:Name}" and then "{b:Name}" of "{tool:Name}"')
def agent_calls_two(context, node, tools, a, b, tool):
    w = context.world
    st.ensure_kit(w)
    st.agent(w, node, [tools], [(tool, a), (tool, b)],
             approve=any(st.granted([tools], tool, c) and st.acts(w, tool, c) for c in (a, b)))


@given('"{node:Name}" is an agent node whose "tools" is "{tools:Name}", the test model scripted to call '
       '"{offered:Name}"')
def agent_calls_offered(context, node, tools, offered):
    w = context.world
    st.ensure_kit(w)
    st.agent(w, node, [tools], [offered])


@given('"{node:Name}" is an agent node declared "{kind:Name}" whose "tools" is "{tools:Name}"')
def agent_declared(context, node, kind, tools):
    w = context.world
    st.ensure_kit(w)
    st.agent(w, node, [tools], kind=kind)


@when('the job is admitted')
def job_admitted(context):
    st.admit(context.world)


@when('a job granted "{tool:Name}" runs')
def job_granted_runs(context, tool):
    w = context.world
    st.require(w)
    st.agent(w, st.NODE, [tool])
    st.run(w)


# --- what the model was offered, and what the server received


@then('every request of "{node:Name}" offers "{call:Name}" of "{tool:Name}" and none offers "{other:Name}"')
def offers_one(context, node, call, tool, other):
    w = context.world
    pl.no_problems(f"the requests of {node}", st.offers_problems(
        st.requests(w), [st.offered(tool, call)], [st.offered(tool, other)]))


@then('every request of "{node:Name}" offers "{a:Name}" and "{b:Name}" of "{tool:Name}" and none offers '
      '"{other:Name}"')
def offers_two(context, node, a, b, tool, other):
    w = context.world
    pl.no_problems(f"the requests of {node}", st.offers_problems(
        st.requests(w), [st.offered(tool, a), st.offered(tool, b)], [st.offered(tool, other)]))


@then('every request of "{node:Name}" offers the name "{name:Name}"')
def offers_name(context, node, name):
    w = context.world
    pl.no_problems(f"the requests of {node}", st.offers_problems(st.requests(w), [name]))


@then('every request of the job offers "read" and "write" with those definitions')
def offers_definitions(context):
    w = context.world
    first = st.state(w).get("first served")
    if first is None:
        raise AssertionError("the scenario kept no definition its server first served")
    entries = st.requests(w)
    problems = st.definition_offered_problems(entries, st.offered(st.KIT, "read"), first["description"],
                                              first["inputSchema"])
    problems += st.definition_offered_problems(entries, st.offered(st.KIT, "write"), st.DESCRIPTION,
                                               st.PARAMETERS)
    pl.no_problems("the requests of the job", problems)


@then('reading the Tool "{tool:Name}" gives "read" with the description and the schema "{server:Name}" first '
      'served, "write" with the manifest\'s, and no "{other:Name}"')
def reads_definitions(context, tool, server, other):
    w = context.world
    first = st.state(w).get("first served")
    if first is None:
        raise AssertionError("the scenario kept no definition its server first served")
    obj = pl.read_tool(w, tool)
    problems = pl.definition_problems(obj, "read", first["description"], first["inputSchema"])
    problems += pl.definition_problems(obj, "write", st.DESCRIPTION, st.PARAMETERS)
    if other in pl.calls_of(obj):
        problems.append(f"it reads with the call {other}")
    pl.no_problems(f"the Tool {tool}", problems)


@then('"{server:Name}" received one "tools/list"')
def received_one_list(context, server):
    w = context.world
    got = pl.received(w, server, "tools/list")
    assert len(got) == 1, f"{server} received {len(got)} tools/list: {pl.summary(pl.received(w, server))}"


@then('"{server:Name}" received no "tools/call" for "{call:Name}"')
def received_no_call(context, server, call):
    w = context.world
    got = pl.calls_received(w, server, call)
    assert not got, f"{server} received {len(got)} tools/call for {call}: {pl.summary(pl.received(w, server))}"


def one_call_problems(w, server, call):
    got = pl.calls_received(w, server, call)
    return [] if len(got) == 1 else [f"{server} received {len(got)} tools/call for {call}: "
                                     f"{pl.summary(pl.received(w, server))}"]


@then('"{server:Name}" received one "tools/call" for "{a:Name}" and one for "{b:Name}"')
def received_two_calls(context, server, a, b):
    w = context.world
    pl.no_problems(f"what {server} received", one_call_problems(w, server, a) + one_call_problems(w, server, b))


@then('"{server:Name}" received one "tools/call" whose name is "{call:Name}"')
def received_one_named(context, server, call):
    w = context.world
    got = pl.calls_received(w, server)
    names = [e.get("name") for e in got]
    assert names == [call], f"{server} received the tools/call {names}, not one whose name is {call}"


# --- records


@then('the intent record of the call gives the class "{cls:Name}"')
def intent_class(context, cls):
    w = context.world
    body = st.one_intent(w, st.state(w)["node"], st.KIT)
    assert body.get("class") == cls, f"the intent record gives the class {body.get('class')!r}, not {cls}: {body}"


@then('the intent records of the two calls give the classes "{a:Name}" and "{b:Name}"')
def intent_classes(context, a, b):
    w = context.world
    node = st.state(w)["node"]
    got = [r["body"].get("class") for r in st.intents(w, node, st.KIT)]
    if got != [a, b]:
        from support import outputs as op
        raise AssertionError(f"the intent records of {node}'s calls of {st.KIT} give the classes {got}, not "
                             f"{[a, b]}; {op.node_story(w, node)}")


@then('the intent record of the call gives the target "{tool:Name}" at version {version:d} and the call '
      '"{call:Name}"')
def intent_names(context, tool, version, call):
    """The record's `target`: its `name`, its `version` and `call`, the call's name (FS-880,
    specs-11-v2); the record's own `call` stays the call's id."""
    w = context.world
    body = st.one_intent(w, st.state(w)["node"], st.KIT)
    target = body.get("target") or {}
    problems = []
    if name_of(target.get("name")) != tool or str(target.get("version")) != str(version):
        problems.append(f"its target names {target.get('name')!r} at version {target.get('version')!r}, not "
                        f"{tool} at version {version}")
    if target.get("call") != call:
        problems.append(f"its target's call is {target.get('call')!r}, not {call}")
    if body.get("call") == call:
        problems.append(f"its own `call` is the call's name, {call!r}, not the call's id")
    pl.no_problems(f"the intent record {json.dumps(body)[:600]}", problems)


@then('the job log holds one closing record for the call with outcome "{outcome:Name}"')
def one_closing(context, outcome):
    w = context.world
    the("outcome", outcome, "refused")
    node = st.state(w)["node"]
    got = st.refused_closings(w, node)
    if len(got) != 1:
        from support import outputs as op
        raise AssertionError(f"the job log holds {len(got)} closing records with outcome refused for the call "
                             f"of {node}: {[r['body'] for r in got]}; {op.node_story(w, node)}")


# --- BS-874 and BS-889: what a member's entry lists


@given('a project whose member "{a:Name}" lists the tool "{ta:Name}" and whose member "{b:Name}" lists the '
       'tool "{tb:Name}"')
def project_of_two(context, a, ta, b, tb):
    w = context.world
    st.ensure_kit(w)
    st.members_project(w, {a: [ta], b: [tb]})


@when('"{member:Name}" declares a job whose node\'s "tools" is "{tools:Name}"')
def member_declares(context, member, tools):
    st.declare_job(context.world, member, [tools])


# --- BS-875: a reference to a call its Tool does not list


@when('a job is declared whose node "{node:Name}" names "{reference:Name}" in {place}')
def declared_naming(context, node, reference, place):
    st.declare_naming(context.world, node, reference, place)


@then('the job is rejected "{code:Name}", naming "{a:Name}" and "{b:Name}"')
def rejected_code_naming(context, code, a, b):
    w = context.world
    pj.refused_with((w.answer or [{}])[-1], "the job", code, a, b)


# --- BS-876: drome-call names a call, or a Tool that lists one


@given('"{node:Name}" is a program node granted "{a:Name}" and "{b:Name}", whose script runs "{c1:Name}", '
       '"{c2:Name}" and "{c3:Name}"')
def runs_three(context, node, a, b, c1, c2, c3):
    """Area 10.5's script (support/drome_call.py, `node`), its node granted two Tools of this area."""
    import shlex

    from support import drome_call as dc
    from support import ext_tools as xt
    from support import program_commands as pc
    from support import programs
    w = context.world
    the("Tools", (a, b), (st.KIT, st.PROBE))
    st.ensure_kit(w)
    st.ensure_probe(w)
    xt.require(w, dc.AREA)
    xt.program_node(w, node, [a, b])
    parts = [pc.in_tmp()]
    for c in (c1, c2, c3):
        words = shlex.split(c)
        parts.append(pc.run_reported(node, words[0], [programs.q(x) for x in words]))
    parts.append("exit 0")
    xt.set_script(w, node, "; ".join(parts))
    dc.state(w).update(node=node, tool=a, commands=[c1, c2, c3])


@then('"{server:Name}" received one "tools/call" for "{call:Name}" and "{other:Name}" one for "{call2:Name}", '
      'and both commands exited 0')
def two_servers_one_each(context, server, call, other, call2):
    from support import drome_call as dc
    from support import program_commands as pc
    w = context.world
    problems = one_call_problems(w, server, call) + one_call_problems(w, other, call2)
    runs = dc.runs(w)
    if len(runs) < 2:
        problems.append(f"the node reported {len(runs)} runs of drome-call")
    problems += [f"{pc.said(r)}: not 0" for r in runs[:2] if r["status"] != "0"]
    pl.no_problems("the first two commands", problems)


@then('the third drome-call exited {status:d}, naming "{a:Name}" and "{b:Name}", and no call reached a tool '
      'for it')
def third_exited(context, status, a, b):
    from support import drome_call as dc
    from support import program_commands as pc
    w = context.world
    r = dc.the_run(w, 2, 3)
    problems = [] if r["status"] == str(status) else [f"it exited {r['status']}"]
    problems += [f"it does not name {n}" for n in (a, b) if n.encode() not in r["err"] + r["out"]]
    calls = {s: [e.get("name") for e in pl.calls_received(w, s)] for s in (st.KIT, st.PROBE)}
    if calls != {st.KIT: ["read"], st.PROBE: [st.PROBE]}:
        problems.append(f"the servers received the tools/call {calls}, one more than the first two commands'")
    pl.no_problems(pc.said(r), problems)


# --- BS-878: the owner's approval of an outside Tool is of all its calls


@given('the Tool "{tool:Name}" is declared outside the trust boundary')
def tool_outside(context, tool):
    from support import exports as ex
    w = context.world
    st.require(w)
    the("Tool", tool, st.KIT)
    ex.require(w)
    st.ensure_kit(w, outside=True)


@given('the owner has not approved "{tool:Name}" for the project "{project:Name}"')
def not_approved(context, tool, project):
    from support import exports as ex
    w = context.world
    st.require(w)
    the("project", project, ex.PA)
    ex.projects(w)


@given('the owner has approved "{tool:Name}" for the project "{project:Name}"')
def approved(context, tool, project):
    """One approval, of the Tool's version registered, read back."""
    from support import exports as ex
    w = context.world
    st.require(w)
    the("project", project, ex.PA)
    ex.projects(w)
    version = w.versions[tool]
    w.api.approve("Tool", tool, version, project)
    got = [a for a in ex.approvals(w.api.approvals())
           if (a.get("kind"), a.get("name"), a.get("version"), a.get("project")) == ("Tool", tool, version, project)]
    assert got, f"approvals() lists no approval of {tool} version {version} for {project}"


@when('a job in "{project:Name}" grants its node "{reference:Name}"')
def job_grants(context, project, reference):
    st.grant_job(context.world, project, reference)


@then('the job is admitted, and its output carries the restriction "{restriction:Name}"')
def admitted_and_marked(context, restriction):
    from support import exports as ex
    w = context.world
    ex.admitted((w.answer or [{}])[-1], "the job")
    use, labels, states = st.output_use(w)
    assert isinstance(use, list) and restriction in use, (
        f"the output of the job's node carries the use restrictions {use!r}, without {restriction}: "
        f"{json.dumps(labels, default=str)[:400]}; its node ended as {states}")


# --- BS-879: a started Tool's state is kept for each call apart


@given('a started Tool with 16 MiB of state listing the calls "a" and "b", whose server appends a line to '
       '"/state/log" and answers the file as an error')
def state_tool(context):
    w = context.world
    st.require(w)
    image = pl.tool_image(w, {"state": 1, "error_always": 1}, tools=["a", "b"], journal=False)
    pl.registered(w, pl.tool_manifest(w, "st", st.state_spec(image)), st.AREA)


@when('a node calls "a", then "b", then "a", each with the arguments "x" 1')
def calls_a_b_a(context):
    from support import ext_tools as xt
    w = context.world
    st.require(w)
    st.caller(w, st.NODE, "st", ["st.a", "st.b", "st.a"], {"x": 1})
    xt.run_programs(w, [st.NODE])


@then('the answers hold one line, one line and two lines')
def answers_hold_lines(context):
    from support import ext_tools as xt
    w = context.world
    got = [(xt.payload_n(w, st.NODE, i).get("record") or {}).get("lines") for i in (1, 2, 3)]
    assert got == [1, 1, 2], f"the answers hold {got} lines of /state/log, not [1, 1, 2]"


# --- BS-880: a call's timeout is used in place of its Tool's

SLOW_SERVER, SLOW_TOOL = "slow-kit", "tk"


@given('a Tool with a timeout of 300 seconds listing "slow", with a timeout of 1 second, and "read", with '
       'none, whose server is silent for 5 seconds before each answer')
def timeouts_tool(context):
    w = context.world
    st.require(w)
    server = pl.kit(w, SLOW_SERVER, tools=("slow", "read"))
    server.control("long", {"names": []})
    server.control("delay", {"seconds": 5})
    pl.registered(w, pl.tool_manifest(w, SLOW_TOOL, st.timeouts_spec(server.endpoint)), st.AREA)


@when('one node calls "slow" and another calls "read"')
def two_nodes_call(context):
    from support import ext_tools as xt
    w = context.world
    st.require(w)
    st.caller(w, "n1", SLOW_TOOL, [f"{SLOW_TOOL}.slow"], {"id": "s"}, retries=0)
    st.caller(w, "n2", SLOW_TOOL, [f"{SLOW_TOOL}.read"], {"id": "r"})
    xt.run_programs(w, ["n1", "n2"])


@then('the attempt that called "slow" failed with class "{cls:Name}", as timed out')
def slow_timed_out(context, cls):
    from support import ext_tools as xt
    w = context.world
    attempt, body, text = xt.failed_attempt(w, "n1")
    problems = [] if body.get("class") == cls else [f"it failed with class {body.get('class')!r}, not {cls}"]
    if not st.timed_out(text):
        problems.append("its reason does not say that it timed out")
    pl.no_problems(f"the attempt {attempt} of n1, which says {text[:600]!r}", problems)


@then('the call of "read" was answered')
def read_answered(context):
    from support import ext_tools as xt
    w = context.world
    p = xt.payload_n(w, "n2", 1)
    got = pl.calls_received(w, SLOW_SERVER, "read")
    assert p.get("tool") == "read" and len(got) == 1, (
        f"the call of read was answered {json.dumps(p)[:300]}, and the server received {len(got)} calls of it")
