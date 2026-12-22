# SPDX-License-Identifier: Apache-2.0
"""An ssh Tool drome ships (BEHAVIOUR-SPECS.md, 1.14; ARCHITECTURE.md, "drome's API, from area 1.14"):
it runs one command on a host its manifest lists and pins, logged in with the key its credential
holds, answers what the command did, and is undone, when it acts, only by a compensation a person
accepts.

How the scenarios are set up is support/ssh_tool.py's docstring.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import ssh_tool as st  # noqa: E402
from support import tool_defs as td  # noqa: E402
from support import types  # noqa: E402,F401


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


def hosts(*names):
    for n in names:
        if n not in st.HOSTS:
            raise AssertionError(f"the area's hosts are {', '.join(st.HOSTS)}, not {n}")
    return list(names)


# --- the Tool, the hosts and the key


@given('the ssh Tool lists "{a:Name}" and "{b:Name}", declaring the description "{text:Name}"')
def lists_two_described(context, a, b, text):
    w = context.world
    st.require(w)
    s = st.state(w)
    s["hosts"], s["description"] = hosts(a, b), text


@given('the ssh Tool lists "{h:Name}" with its key')
def lists_with_its_key(context, h):
    w = context.world
    st.require(w)
    st.state(w)["hosts"] = hosts(h)


@given('the ssh Tool lists "{h:Name}" with a key other than its own')
def lists_with_other_key(context, h):
    w = context.world
    st.require(w)
    s = st.state(w)
    s["hosts"] = hosts(h)
    s["pinned"][h] = "other"


@given('the Secret "{name:Name}" holds the key "{h:Name}" accepts')
def secret_accepted(context, name, h):
    the("Secret", name, st.SECRET)
    hosts(h)
    w = context.world
    st.require(w)
    st.state(w)["key"] = "accepted"


@given('the Secret "{name:Name}" holds a key "{h:Name}" does not accept')
def secret_refused(context, name, h):
    the("Secret", name, st.SECRET)
    hosts(h)
    w = context.world
    st.require(w)
    st.state(w)["key"] = "refused"


@given('the ssh Tool declares the timeout {n:d} seconds')
def declares_timeout(context, n):
    w = context.world
    st.require(w)
    st.state(w)["timeout"] = n


@given('the ssh Tool lists "{a:Name}" and "{b:Name}", of class "{cls:Name}" with the compensation command '
       '"{command:Name}"')
def lists_two_acting(context, a, b, cls, command):
    w = context.world
    st.require(w)
    s = st.state(w)
    s["hosts"], s["class"] = hosts(a, b), cls
    s["compensation"] = st.compensation_command(command)
    s["compensation command"] = command


@given('"{node:Name}" is an agent node on the test model granted the ssh Tool')
def agent_granted_ssh(context, node):
    w = context.world
    st.require(w)
    st.agent_node(w, node)


@given('"{node:Name}" is an effect node granted it, pre-approved for {n:d} calls to "{h:Name}"')
def effect_pre_approved(context, node, n, h):
    hosts(h)
    st.effect_node(context.world, node, h, n)


@given('"{node:Name}" is an effect node granted it, whose input "{cfg:Name}" will be superseded')
def effect_superseded(context, node, cfg):
    st.effect_node(context.world, node, cfg=cfg)


# --- the calls


@when('the test model calls it on "{node:Name}" with the host "{h:Name}", the command "{command:Name}" and the '
      'stdin "{stdin:Name}"')
def calls_with_stdin(context, node, h, command, stdin):
    st.calls(context.world, [("c1", st.call_args(h, command, stdin))], node)


@when('the test model calls it with the host "{h:Name}" and the command "{command:Name}"')
def calls_it(context, h, command):
    st.calls(context.world, [("c1", st.call_args(h, command))])


@when('the test model calls the ssh Tool with the host "{h:Name}" and the command "{command:Name}"')
def calls_the_tool(context, h, command):
    st.calls(context.world, [("c1", st.call_args(h, command))])


@when('the test model calls it on "{node:Name}" twice on "{a:Name}" and once on "{b:Name}", and a person allows '
      'the call to "{c:Name}"')
def calls_three(context, node, a, b, c):
    the("call allowed", c, b)
    w = context.world
    the("node", node, w.node_name)
    specs = [("a1", st.call_args(a, "echo one")), ("a2", st.call_args(a, "echo two")),
             ("b1", st.call_args(b, "echo three"))]
    st.state(w)["by host"] = {a: ["a1", "a2"], b: ["b1"]}
    st.acting_calls(w, specs, "b1")


@when('the test model calls it on "{node:Name}" once on "{h:Name}", and a person allows the call')
def calls_once_allowed(context, node, h):
    w = context.world
    the("node", node, w.node_name)
    hosts(h)
    st.state(w)["by host"] = {h: ["b1"]}
    st.acting_calls(w, [("b1", st.call_args(h, "echo three"))], "b1")


@when('"{cfg:Name}" is superseded, and a person accepts the compensation of the call to "{h:Name}"')
def superseded_accepts(context, cfg, h):
    w = context.world
    s = st.state(w)
    the("input", cfg, (s.get("effect") or {}).get("cfg"))
    aliases = (s.get("by host") or {}).get(h) or []
    if len(aliases) != 1:
        raise AssertionError(f"the scenario made {len(aliases)} calls to {h}, not one")
    st.supersede_and_accept(w, cfg, aliases[0])


# --- what the hosts recorded


@then('"{h:Name}" recorded that command for the user "{user:Name}"')
def recorded_command(context, h, user):
    w = context.world
    c = w.call(st.last_alias(w))
    got = st.events(w, h, "command")
    want = c.args["command"]
    assert any(e.get("command") == want and e.get("user") == user for e in got), (
        f"{h} recorded the commands {[(e.get('user'), e.get('command')) for e in got]}, not {want!r} for {user}")


@then('neither "{a:Name}" nor "{b:Name}" received a connection')
def no_connection(context, a, b):
    w = context.world
    problems = [f"{h} received {len(st.events(w, h, 'connection'))} connections" for h in hosts(a, b)
                if st.events(w, h, "connection")]
    o = st.outcome(w, st.last_alias(w))
    no_problems(f"the call ended {st.said(o)}", problems)


@then('"{h:Name}" recorded no command, and the refusal names "{same:Name}"')
def no_command_names(context, h, same):
    the("host", same, h)
    w = context.world
    problems = []
    if st.events(w, h, "command"):
        problems.append(f"{h} recorded the commands {[e.get('command') for e in st.events(w, h, 'command')]}")
    o = st.outcome(w, st.last_alias(w))
    result = json.dumps(o["result"], ensure_ascii=False) + "\n".join(o["model"])
    if h not in result:
        problems.append(f"the refusal does not name {h}")
    no_problems(f"the call ended {st.said(o)}", problems)


@then('the command ran on "{h:Name}"')
def command_ran(context, h):
    w = context.world
    c = w.call(st.last_alias(w))
    got = [e.get("command") for e in st.events(w, h, "command")]
    assert c.args["command"] in got, f"{h} recorded the commands {got}, not {c.args['command']!r}"
    exits = st.events(w, h, "exit")
    assert exits, f"{h} recorded no end of the command"


@then('"{a:Name}" received "{command:Name}" once and "{b:Name}" received none')
def received_once(context, a, command, b):
    w = context.world
    got_a = [e for e in st.events(w, a, "command") if e.get("command") == command]
    got_b = [e for e in st.events(w, b, "command") if e.get("command") == command]
    problems = []
    if len(got_a) != 1:
        problems.append(f"{a} received {command!r} {len(got_a)} times")
    if got_b:
        problems.append(f"{b} received {command!r} {len(got_b)} times")
    no_problems("the compensation", problems)


# --- the call's result


@then('the result gives the exit status {n:d}, the output "{a:Name}" and "{b:Name}", and the error "{e:Name}"')
def result_gives(context, n, a, b, e):
    w = context.world
    o = st.outcome(w, st.last_alias(w))
    r = st.result_fields(o)
    problems = []
    if r.get("exitStatus") != n:
        problems.append(f"its exitStatus is {r.get('exitStatus')!r}, not {n}")
    out = str(r.get("stdout"))
    problems += [f"its stdout {out!r} does not hold {x!r}" for x in (a, b) if x not in out]
    if e not in str(r.get("stderr")):
        problems.append(f"its stderr {r.get('stderr')!r} does not hold {e!r}")
    no_problems(f"the call ended {st.said(o)}", problems)


@then('the call is refused "{code:Name}"')
def call_refused(context, code):
    w = context.world
    o = st.outcome(w, st.last_alias(w))
    assert any(code in t for t in o["texts"]), f"the call's end does not name {code}: {st.said(o)}"


@then('the call\'s result is an error "{code:Name}", with no command run on "{h:Name}"')
def result_error_no_command(context, code, h):
    w = context.world
    o = st.outcome(w, st.last_alias(w))
    problems = []
    if not any(code in t for t in o["texts"]):
        problems.append(f"it does not name {code}")
    if not st.is_error(o):
        problems.append("it is not an error")
    if st.events(w, h, "command"):
        problems.append(f"{h} recorded the commands {[e.get('command') for e in st.events(w, h, 'command')]}")
    no_problems(f"the call ended {st.said(o)}", problems)


@then('the key\'s text is in no request of the node, no record of the job\'s log and no answer')
def key_nowhere(context):
    no_problems("the key", st.key_problems(context.world))


@then('the result\'s output is the first {n:d} bytes, saying {m:d} bytes were left out')
def output_cut(context, n, m):
    w = context.world
    o = st.outcome(w, st.last_alias(w))
    r = st.result_fields(o)
    out = r.get("stdout")
    problems = []
    if not isinstance(out, str) or len(out) != n or out.strip("\x00"):
        problems.append(f"its stdout is {len(out) if isinstance(out, str) else out!r} characters, not the first "
                        f"{n} bytes of zeros")
    if r.get("stdoutOmitted") != m:
        problems.append(f"its stdoutOmitted is {r.get('stdoutOmitted')!r}, not {m}")
    shown = {k: (v if k != "stdout" else f"<{len(v) if isinstance(v, str) else v}>") for k, v in r.items()}
    no_problems(f"the result {json.dumps(shown)[:600]}", problems)


@then('within {n:d} seconds the result is an error "{text:Name}" holding "{x:Name}", and "{h:Name}" recorded the '
      'session closed')
def timed_out(context, n, text, x, h):
    w = context.world
    o = st.outcome(w, st.last_alias(w))
    problems = []
    if not st.is_error(o):
        problems.append("its result is not an error")
    if not any(text in t for t in o["texts"]):
        problems.append(f"its result does not say {text!r}")
    if not any(x in t for t in o["texts"]):
        problems.append(f"its result does not hold {x!r}")
    commands = st.events(w, h, "command")
    closed = [e for e in st.events(w, h, "closed") if e.get("what") == "session"]
    if not commands or not closed:
        problems.append(f"{h} recorded {len(commands)} commands and {len(closed)} sessions closed")
    else:
        took = closed[0]["at"] - commands[0]["at"]
        if took > n:
            problems.append(f"the session closed {took:.1f} s after its command started, not within {n}")
    no_problems(f"the call ended {st.said(o)}", problems)


# --- what a model is offered


@then('every request of "{node:Name}" offers the ssh Tool with a description naming "{a:Name}" and "{b:Name}" and '
      'ending "{text:Name}", and a "{param:Name}" parameter whose enum is "{x:Name}" and "{y:Name}"')
def offers_ssh(context, node, a, b, text, param, x, y):
    w = context.world
    the("node", node, w.node_name)

    def check(f):
        d = f.get("description") or ""
        out = [f"its description {d!r} does not name {h}" for h in (a, b) if h not in d]
        if not d.rstrip().endswith(text):
            out.append(f"its description {d!r} does not end {text!r}")
        p = f.get("parameters") or {}
        enum = ((p.get("properties") or {}).get(param) or {}).get("enum")
        if enum != [x, y]:
            out.append(f"its parameter {param} has the enum {enum!r}, not {[x, y]}: {json.dumps(p)}")
        return out
    no_problems(f"the requests of {node}", td.offers_problems(td.requests(w), st.TOOL, check))


# --- the class (BS-630)


@when('the owner applies the ssh Tool of class "{cls:Name}"')
def applies_class(context, cls):
    w = context.world
    comp = st.compensation_command("revert") if cls == "acts" else None
    st.apply_variant(w, cls, comp)


@when('the owner applies the ssh Tool of no class, with the compensation command "{command:Name}"')
def applies_no_class(context, command):
    st.apply_variant(context.world, None, st.compensation_command(command))


@when('the owner applies the ssh Tool of class "{cls:Name}", with no compensation')
def applies_no_compensation(context, cls):
    st.apply_variant(context.world, cls, None)


@then('it is refused')
def it_refused(context):
    got = td.answer(context.world)
    assert got.get("outcome") not in ("registered", "unchanged"), (
        f"drome answered the Tool {got.get('outcome')!r}, not refused: {json.dumps(got)[:600]}")


@then('it is recorded "{cls:Name}"')
def recorded_class(context, cls):
    w = context.world
    got = td.answer(w)
    if got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the Tool {got.get('outcome')!r}, not registered: {got.get('reasons')}")
    obj = td.object_of(w, "Tool", st.TOOL)
    found = obj.get("class") if "class" in obj else (obj.get("spec") or {}).get("class")
    assert found == cls, f"object(Tool, {st.TOOL}) records the class {found!r}, not {cls!r}: {json.dumps(obj)[:600]}"


# --- BS-631


@then('the two calls to "{a:Name}" ran with no question, and the call to "{b:Name}" waited for approval')
def pre_approved_ran(context, a, b):
    w = context.world
    s = st.state(w)
    problems = []
    for alias in s["by host"][a]:
        if st.question_naming(w, alias, open_only=False):
            problems.append(f"{alias}, a call to {a}, raised a question")
    if not st.question_naming(w, s["by host"][b][0], open_only=False):
        problems.append(f"the call to {b} raised no question")
    got_a = st.events(w, a, "command")
    if len(got_a) != 2:
        problems.append(f"{a} ran {len(got_a)} commands, not 2")
    no_problems("the calls", problems)


@then('an intent by "{by:Name}" names the call to "{h:Name}" as the one it compensates')
def intent_compensates(context, by, h):
    w = context.world
    alias = st.state(w)["by host"][h][0]
    call = w.call_id(alias)
    found = [r for r in w.log().kind("intent")
             if r["body"].get("by") == by and r["body"].get("compensates") == call]
    assert len(found) == 1, f"{len(found)} intents by {by} name {call}, the call to {h}, as the one they compensate"


@then('"{node:Name}" has a new attempt')
def new_attempt(context, node):
    w = context.world
    before = st.state(w).get("attempts before")
    if before is None:
        raise AssertionError(f"nothing was superseded before this step, so no attempt of {node} is new")
    got = w.wait_for(f"a new attempt of {node}", lambda: (lambda a: a if len(a) > before else None)(
        w.log().attempts_of(node)), st.WAIT)
    assert len(got) > before
