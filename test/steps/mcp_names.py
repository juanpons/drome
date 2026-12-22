# SPDX-License-Identifier: Apache-2.0
"""`Mcp-Name` is what the request's body names, in base64 where a header cannot hold it (BEHAVIOUR-SPECS.md,
10.1, BS-948 and BS-949; FUNCTIONAL-SPECS.md, FS-955 and FS-956).

How the scenarios are set up is support/mcp_names.py's docstring. The steps about `drome tool check`
are with its others (steps/tool_check.py), and "the Check's result is "…"" is area 7.12's
(steps/check_gpu.py).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles import toolserver  # noqa: E402
from support import check_calls as ck  # noqa: E402
from support import direct_calls as dc  # noqa: E402
from support import ext_tools as xt  # noqa: E402
from support import installed_skills as isk  # noqa: E402
from support import installs as ins  # noqa: E402
from support import mcp_names as mn  # noqa: E402
from support import plugins as pl  # noqa: E402
from support import skills as sk  # noqa: E402
from support import types  # noqa: E402,F401


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


# --- the servers


@given('the server "{server:Name}", which checks "{header:Name}"')
def server_checks(context, server, header):
    w = context.world
    if server == mn.JUDGE:
        mn.checks(w, pl.kit(w, ck.TOOL, ck.CALLS), header)
    else:
        the("server", server, mn.KIT)
        mn.checks(w, mn.kit(w), header)


@given('the server "{server:Name}", which checks "{header:Name}", and its task\'s id is "{tid:Name}"')
def server_checks_with_task(context, server, header, tid):
    w = context.world
    the("server", server, mn.KIT)
    mn.checks(w, mn.kit(w), header)
    mn.state(w).update({"task id": tid, "value": tid})


@given('the conforming test tool server, which checks "{header:Name}"')
def conforming_checks(context, header):
    w = context.world
    mn.checks(w, xt.server(w), header)


@given('the conforming test tool server, which checks "{header:Name}", and its skill holds the file "{uri:Name}"')
def conforming_checks_with_file(context, header, uri):
    w = context.world
    if not uri.startswith(mn.SKILL_PREFIX):
        raise AssertionError(f"the conforming test tool server's skill is {mn.SKILL_PREFIX}, which holds no {uri!r}")
    server = mn.checks(w, xt.server(w), header)
    server.control("skills", {"skills": {toolserver.KIT: {
        "SKILL.md": toolserver.SKILL, uri[len(mn.SKILL_PREFIX):]: "A file of the test's skill.\n"}}})
    mn.state(w)["value"] = uri


# --- a node's call


@when('a node\'s call of "{reference:Name}" is done')
def node_call(context, reference):
    w = context.world
    mn.node_calls(w, reference)
    xt.run_programs(w, [mn.NODE])


@when('a node\'s call of "{reference:Name}", to its task\'s end is done')
def node_call_to_end(context, reference):
    w = context.world
    the("call", mn.call_of(reference), mn.SLOW)
    mn.completes(w)
    mn.node_calls(w, reference)
    xt.run_programs(w, [mn.NODE])


@when('a node\'s call of "{reference:Name}", its job cancelled while the task works is done')
def node_call_cancelled(context, reference):
    w = context.world
    the("call", mn.call_of(reference), mn.SLOW)
    mn.holds(w)
    mn.node_calls(w, reference)
    w.ensure_applied()
    mn.await_asked(w)
    w.api.cancel(job=w.job_id)
    mn.await_cancel(w)
    w.settle()


@then('the result of the call reached the node')
def result_reached_node(context):
    w = context.world
    mn.no_problems(w, mn.node_result_problems(w))


@then('the task\'s result reached the node as the call\'s result')
def task_result_reached_node(context):
    w = context.world
    mn.no_problems(w, mn.node_result_problems(w, mn.task_text(w)))


@then('the task is "{status:Name}"')
def task_is(context, status):
    w = context.world
    the("task's status", status, "cancelled")
    mn.no_problems(w, dc.task_cancelled_problems(w))


# --- the owner's direct call


@when('the owner\'s direct call of "{reference:Name}" is done')
def direct_call(context, reference):
    mn.direct_call(context.world, reference)


@when('the owner\'s direct call of "{reference:Name}", to its task\'s end is done')
def direct_call_to_end(context, reference):
    w = context.world
    the("call", mn.call_of(reference), mn.SLOW)
    mn.completes(w)
    mn.direct_call(w, reference)
    mn.follow(w)


@when('the owner\'s direct call of "{reference:Name}", cancelled while the task works is done')
def direct_call_cancelled(context, reference):
    w = context.world
    the("call", mn.call_of(reference), mn.SLOW)
    mn.holds(w)
    mn.direct_call(w, reference)
    mn.follow(w, cancel=True)


@then('the direct call is answered its result, not an error')
def direct_answered(context):
    w = context.world
    mn.no_problems(w, mn.direct_result_problems(w))


@then('that server refused no request, and the direct call is answered its result, not an error')
def refused_none_and_direct_answered(context):
    w = context.world
    mn.no_problems(w, mn.direct_result_problems(w))


@then('the direct call and the task are both "{status:Name}"')
def direct_and_task(context, status):
    w = context.world
    the("status", status, "cancelled")
    problems = [] if mn.outcome(w) == status else [
        f"the direct call reads {dc.text_of(mn.noted(w, 'answer'))[:400]}"]
    mn.no_problems(w, problems + dc.task_cancelled_problems(w))


# --- a Check's judging call


@when('a Check\'s judging call of "{reference:Name}", which answers "{result:Name}" is done')
def judging_call(context, reference, result):
    w = context.world
    the("call", reference, ck.VERDICT)
    ck.install(w)
    ck.answers(w, reference, {"result": result, "why": f"{result}, said the test tool"})
    ck.ensure_check(w, ck.C_CALL_1)
    ck.judge(w, ck.C_CALL_1)


# --- an installation


@when("the owner's installation of its endpoint is done")
def installation(context):
    w = context.world
    ins.install(w, endpoint=mn.noted(w, "server").endpoint)


@then('the Tool reads at version {version:d}, and its skill is served')
def tool_and_skill(context, version):
    w = context.world
    name = ins.answer_of(w).get("tool")
    got = pl.read_tool(w, name)
    problems = [] if (name, got.get("version")) == (toolserver.KIT, version) else [
        f"the Tool {name} reads at version {got.get('version')!r}, not {toolserver.KIT} at {version}"]
    entry = isk.one(isk.entries(w), toolserver.KIT)
    problems += isk.tool_problems(entry, toolserver.KIT, toolserver.KIT, version)
    if sk.api_file(w, toolserver.KIT, "SKILL.md") != toolserver.SKILL.encode("utf-8"):
        problems.append("its SKILL.md is not the one the server serves")
    mn.no_problems(w, problems)


# --- what the server received


def one_call_problems(w, method, call):
    the("method", method, "tools/call")
    got = [e.get("name") for e in mn.received(w, method)]
    return [] if got == [call] else [f"it received the {method} of {got}, not one of {call}"]


@then('that server received one "{method:Name}" of "{call:Name}", and refused no request')
def received_one(context, method, call):
    w = context.world
    mn.no_problems(w, one_call_problems(w, method, call))


@then('that server received one "{method:Name}" of "{call:Name}" and at least one "{other:Name}", and refused no '
      'request')
def received_one_and_some(context, method, call, other):
    w = context.world
    problems = one_call_problems(w, method, call)
    if not mn.received(w, other):
        problems.append(f"it received no {other}")
    mn.no_problems(w, problems)


@then('that server received one "{method:Name}" of "{call:Name}" and one "{other:Name}", and refused no request')
def received_one_and_one(context, method, call, other):
    w = context.world
    problems = one_call_problems(w, method, call)
    n = len(mn.received(w, other))
    if n != 1:
        problems.append(f"it received {n} {other}, not one")
    mn.no_problems(w, problems)


@then('that server received a "{method:Name}" of the template and of the skill\'s file, and refused no request')
def received_reads(context, method):
    w = context.world
    the("method", method, "resources/read")
    got = [e.get("uri") for e in mn.received(w, method)]
    mn.no_problems(w, [f"it received no {method} of {uri}, only of {got}" for uri in
                       (toolserver.TEMPLATE_URI, f"{mn.SKILL_PREFIX}SKILL.md") if uri not in got])


@then('that server received a "{a:Name}", a "{b:Name}" and a "{c:Name}", and refused no request')
def received_each(context, a, b, c):
    w = context.world
    mn.no_problems(w, [f"it received no {m}" for m in (a, b, c) if not mn.received(w, m)])


@then('each "{method:Name}" naming that value carried the header "{header:Name}" with exactly "{text:Name}"')
def carried_exactly(context, method, header, text):
    w = context.world
    the("header", header, mn.HEADER)
    mn.no_problems(w, mn.header_problems(mn.received(w, method), mn.noted(w, "value"), text))
