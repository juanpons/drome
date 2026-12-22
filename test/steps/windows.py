# SPDX-License-Identifier: Apache-2.0
"""A Model's context window from its server (BEHAVIOUR-SPECS.md, 1.12; ARCHITECTURE.md, "drome's API,
from area 1.12"): a Model that declares no window takes its server's, read once when it is applied; a
declared window is checked against it; a server that names none gives the default, and one that
cannot be reached refuses an undeclared window; the window and where it came from are shown.

How the scenarios are set up is support/windows.py's docstring.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import claude_code as cc  # noqa: E402
from support import context as cx  # noqa: E402
from support import roles as ro  # noqa: E402
from support import types  # noqa: E402,F401
from support import windows as wn  # noqa: E402

DEFAULT_WINDOW = 8192


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


def no_window(field):
    the("field", field, "contextWindow")


# --- the servers


@given('a test model server whose "/models" lists the id "{model_id:Name}" with "{field:Name}" {n:d}')
def lists_one(context, model_id, field, n):
    wn.listing(context.world, [wn.entry(model_id, field, n)])


@given('a test model server whose "/models" lists only the id "{model_id:Name}" with "{field:Name}" {n:d}')
def lists_only_other(context, model_id, field, n):
    wn.listing(context.world, [wn.entry(model_id, field, n)])


@given('a test model server whose "/models" lists the ids "{a:Name}" with "{field:Name}" {n:d} and "{b:Name}"')
def lists_two(context, a, field, n, b):
    wn.listing(context.world, [wn.entry(a, field, n), wn.entry(b)])


@given('a test model server whose "/models" lists the id "{model_id:Name}" with no window')
def lists_no_window(context, model_id):
    wn.listing(context.world, [wn.entry(model_id)])


@given('a test model server answering "/models" with status {status:d}')
def answers_status(context, status):
    wn.failing(context.world, status)


@given('a closed port')
def closed_port(context):
    wn.closed_port(context.world)


@given('the fake claude reports "{field:Name}" {n:d} for "{model:Name}" in its result\'s "{usage:Name}"')
def claude_reports(context, field, n, model, usage):
    the("field", (field, usage), ("contextWindow", "modelUsage"))
    wn.claude_reports(context.world, {model: {"inputTokens": 10, "outputTokens": 1, "contextWindow": n}})


@given('the fake claude reports no "{usage:Name}" in its result')
def claude_reports_none(context, usage):
    the("field", usage, "modelUsage")
    wn.claude_reports(context.world, None)


@when('the server\'s "{field:Name}" becomes {n:d}')
def server_becomes(context, field, n):
    wn.set_window(context.world, field, n)


# --- applying a Model


@given('the owner applied the Model "{name:Name}" with the model "{model:Name}" on that server and no '
       '"{field:Name}"')
def applied(context, name, model, field):
    no_window(field)
    wn.applied(context.world, name, model, "that server")


@when('the owner applies the Model "{name:Name}" with the model "{model:Name}" on that server and no '
      '"{field:Name}"')
def applies_no_window(context, name, model, field):
    no_window(field)
    wn.apply(context.world, name, model, "that server")


@when('the owner applies the Model "{name:Name}" with the model "{model:Name}" on that server and '
      '"{field:Name}" {n:d}')
def applies_window(context, name, model, field, n):
    no_window(field)
    wn.apply(context.world, name, model, "that server", n)


@when('the owner applies the Model "{name:Name}" on that server with the model "{model:Name}" and no '
      '"{field:Name}"')
def applies_on_server_no_window(context, name, model, field):
    no_window(field)
    wn.apply(context.world, name, model, "that server")


@when('the owner applies the Model "{name:Name}" on that server with the model "{model:Name}" and '
      '"{field:Name}" {n:d}')
def applies_on_server_window(context, name, model, field, n):
    no_window(field)
    wn.apply(context.world, name, model, "that server", n)


@when('the owner applies the Model "{name:Name}" on "{where:Name}" with the model "{model:Name}" and no '
      '"{field:Name}"')
def applies_on(context, name, where, model, field):
    no_window(field)
    wn.apply(context.world, name, model, where)


@when('the owner applies the same declaration of "{name:Name}" again')
def applies_again(context, name):
    wn.again(context.world, name)


# --- the window, and the answer


@then('the window of "{name:Name}" version {v:d} is {tokens:d} with the source "{source:Name}"')
def window_is(context, name, v, tokens, source):
    no_problems(f"{name} version {v}", wn.window_problems(context.world, name, v, tokens, source))


@then('the window of "{name:Name}" version {v:d} is {tokens:d} with the source "{source:Name}", the answer '
      'warning "{code:Name}" naming the refused connection')
def window_warning_refused(context, name, v, tokens, source, code):
    w = context.world
    problems = wn.window_problems(w, name, v, tokens, source)
    found = [x for x in wn.warnings_of(wn.answer(w)) if x.get("code") == code]
    if not found:
        problems.append(f"the answer warns {wn.warnings_of(wn.answer(w))}, not {code}")
    elif "refused" not in json.dumps(found).lower():
        problems.append(f"its warning {found} does not name the refused connection")
    no_problems(f"{name} version {v}, the answer {wn.answer(w)}", problems)


@then('the window of "{name:Name}" version {v:d} is {tokens:d} with the source "{source:Name}", the answer '
      'warning "{code:Name}" naming {a:d} and {b:d}')
def window_warning_values(context, name, v, tokens, source, code, a, b):
    w = context.world
    problems = wn.window_problems(w, name, v, tokens, source)
    found = [x for x in wn.warnings_of(wn.answer(w)) if x.get("code") == code]
    if not found or (found[0].get("declared"), found[0].get("served")) != (a, b):
        problems.append(f"the answer warns {wn.warnings_of(wn.answer(w))}, not {code} naming {a} and {b}")
    no_problems(f"{name} version {v}, the answer {wn.answer(w)}", problems)


@then('the window of "{name:Name}" version {v:d} is {tokens:d} with the source "{source:Name}", the answer '
      'carrying no warning')
def window_no_warning(context, name, v, tokens, source):
    w = context.world
    problems = wn.window_problems(w, name, v, tokens, source)
    if wn.warnings_of(wn.answer(w)):
        problems.append(f"the answer warns {wn.warnings_of(wn.answer(w))}")
    no_problems(f"{name} version {v}, the answer {wn.answer(w)}", problems)


@then('the apply is refused "{code:Name}" naming the endpoint and the refused connection, and "{name:Name}" '
      'has no version')
def refused_connection(context, code, name):
    w = context.world
    got = wn.answer(w)
    problems = wn.refusal_problems(got, code)
    text = json.dumps(got).lower()
    port = str(wn.state(w).get("closed"))
    if port not in text:
        problems.append(f"its reasons do not name the endpoint, port {port}")
    if "refused" not in text.replace(f'"{code}"', ""):
        problems.append("its reasons do not name the refused connection")
    problems += wn.no_version_problems(w, name)
    no_problems(f"the apply answered {got}", problems)


@then('the apply is refused "{code:Name}" naming the status {status:d}, and "{name:Name}" has no version')
def refused_status(context, code, status, name):
    w = context.world
    got = wn.answer(w)
    problems = wn.refusal_problems(got, code)
    if str(status) not in json.dumps(got):
        problems.append(f"its reasons do not name the status {status}")
    problems += wn.no_version_problems(w, name)
    no_problems(f"the apply answered {got}", problems)


@then('the apply is refused "{code:Name}" naming {a:d} and {b:d}, and "{name:Name}" has no version')
def refused_values(context, code, a, b, name):
    w = context.world
    got = wn.answer(w)
    problems = wn.refusal_problems(got, code)
    text = json.dumps(got)
    problems += [f"its reasons do not name {n}" for n in (a, b) if str(n) not in text]
    problems += wn.no_version_problems(w, name)
    no_problems(f"the apply answered {got}", problems)


@then('the server received one "GET /models", with no "Authorization" header, and no other request')
def one_listing_only(context):
    w = context.world
    got = wn.listings(w)
    problems = [] if len(got) == 1 else [f"it received {len(got)} GET /models"]
    problems += [f"listing {x.get('n')} carried Authorization {x.get('authorization')!r}"
                 for x in got if x.get("authorization") is not None]
    others = wn.server(w).received()
    if others:
        problems.append(f"it received {len(others)} other requests")
    no_problems("the test model server", problems)


@then('the server received one "GET /models"')
def one_listing(context):
    got = wn.listings(context.world)
    assert len(got) == 1, f"the test model server received {len(got)} GET /models, not one: {got}"


@then('the fake claude ran once')
def claude_ran_once(context):
    got = cc.print_runs(context.world)
    assert len(got) == 1, f"the fake claude ran {len(got)} times, not once"


@then('the answer to the apply gives the cost of that run')
def answer_gives_cost(context):
    got = wn.answer(context.world)
    read = got.get("windowRead") if isinstance(got.get("windowRead"), dict) else {}
    assert read.get("costUsd") == wn.COST, (f"the answer's windowRead is {got.get('windowRead')!r}, not "
                                           f"the run's cost, {wn.COST}: {got}")


# --- the jobs


@when('a job runs whose node "{node:Name}" on "{model:Name}" declares the budget "{budget:Name}"')
def job_runs_budget(context, node, model, budget):
    w = context.world
    wn.require(w)
    wn.agent_node(w, node, model, budget)
    w.ensure_applied()
    w.settle()


@when('a job is submitted whose node "{node:Name}" on "{model:Name}" declares the budget {n:d}')
def job_submitted_budget(context, node, model, n):
    submit(context.world, node, model, n)


@when('a job is submitted whose node "{node:Name}" on "{model:Name}" declares the budget "{budget:Name}" and '
      'an input of {size:d} bytes')
def job_submitted_input(context, node, model, budget, size):
    the("input's size", size, wn.INPUT_SIZE)
    w = context.world
    wn.require(w)
    wn.agent_node(w, node, model, budget)
    wn.big_input(w, node)
    submit(w, node, model, budget, set_node=False)


def submit(w, node, model, budget, set_node=True):
    wn.require(w)
    if set_node:
        wn.agent_node(w, node, model, budget)
    w.complete_nodes()
    w.script_model()
    got = w.submit([w.job_manifest()])[0]
    wn.state(w)["submitted"] = got
    if got.get("job"):
        w.job_id = got["job"]
        w.on_admitted(w.api)


@when('a job registers weights as "{model:Name}" version {v:d}, a Model with no version yet, with no '
      'endpoint and the "{field:Name}" {n:d}')
def job_registers(context, model, v, field, n):
    no_window(field)
    the("version", v, 1)
    w = context.world
    wn.require(w)
    wn.registers(w, model, v, n)


@then('"{node:Name}" ran with a budget of {n:d}')
def ran_with_budget(context, node, n):
    got = wn.started_budget(context.world, node)
    assert got == n, f"the first attempt of {node} started with the budget {got!r}, not {n}"


@then('the job is rejected, the reason naming "{node:Name}" and {n:d}')
def job_rejected(context, node, n):
    got = wn.state(context.world).get("submitted") or {}
    problem = ro.rejection_problems(got, node, [str(n)])
    assert problem is None, problem


@then('"{node:Name}" runs with a budget of {n:d}, its request naming the input for "{tool:Name}" and not '
      'carrying it')
def runs_reading_input(context, node, n, tool):
    w = context.world
    got = wn.state(w).get("submitted") or {}
    if not got.get("job"):
        raise AssertionError(f"drome did not admit the job: {got}")
    w.settle()
    problems = []
    budget = wn.started_budget(w, node)
    if budget != n:
        problems.append(f"its first attempt started with the budget {budget!r}, not {n}")
    requests = cx.step_requests(w.doubles[w.model()].received())
    if not requests:
        raise AssertionError(f"{node} made no request")
    text = "\n".join(str(cx.text_of(m.get("content"))) for m in cx.messages(requests[0]))
    inp = wn.state(w)["input"]
    if inp["marker"] in text:
        problems.append("its first request carries the input")
    lines = [line for line in text.splitlines() if inp["digest"] in line]
    if not any(tool in line for line in lines):
        problems.append(f"its first request names the input {inp['digest']} with {tool} on no line: {lines}")
    no_problems(node, problems)


# --- BS-604


@given('the Models "{a:Name}" with a served window, "{b:Name}" with the default window and "{c:Name}" with a '
       'declared window')
def three_models(context, a, b, c):
    the("Models", [a, b, c], list(wn.REPORT_MODELS))
    w = context.world
    wn.require(w)
    wn.report_models(w)


@when('a job runs whose nodes use "{a:Name}", "{b:Name}" and "{c:Name}"')
def job_using(context, a, b, c):
    wn.report_job(context.world, [a, b, c])


def expected_windows():
    return {"ms": (wn.SERVED, "served"), "md": (DEFAULT_WINDOW, "default"),
            "mc": (wn.REPORT_MODELS["mc"][1], "declared")}


@then('each Model\'s object gives its version\'s "window" with its tokens and its source')
def objects_give_windows(context):
    w = context.world
    problems = []
    for name, (tokens, source) in expected_windows().items():
        problems += [f"{name}: {p}" for p in wn.window_problems(w, name, 1, tokens, source)]
    no_problems("the Models", problems)


@then('the job\'s report names, for each Model, its version, window and source')
def report_names_windows(context):
    w = context.world
    report = wn.state(w).get("report") or {}
    models = report.get("models") if isinstance(report, dict) else None
    if not isinstance(models, list):
        raise AssertionError(f"the job's report gives no models: {json.dumps(report)[:800]}")
    problems = []
    for name, (tokens, source) in expected_windows().items():
        found = [m for m in models if isinstance(m, dict) and str(m.get("model") or "").split("@")[0] == name]
        want = {"tokens": tokens, "source": source}
        if not found or found[0].get("version") != 1 or found[0].get("window") != want:
            problems.append(f"{name} is reported as {found}, not version 1 with the window {want}")
    no_problems(f"the job's report's models, {models}", problems)
