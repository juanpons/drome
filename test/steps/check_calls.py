# SPDX-License-Identifier: Apache-2.0
"""A Check that calls a Tool (BEHAVIOUR-SPECS.md, 12.1, BS-938 to BS-945; FUNCTIONAL-SPECS.md, FS-947 to
FS-952; specs/TOOLS.md, T-17).

How the scenarios are set up, and where each Then reads what it asserts, is support/check_calls.py's
docstring. Wordings these scenarios share with closed areas are defined there: "the Check is
registered", "three "check" records, …, each naming its case", "the Check's result is "error", naming
case 3 as missing" and "the comparison runs" (steps/case_checks.py, area 7.9); "it is refused "…""
and "it is refused "…", naming "…"" (steps/tool_definitions.py, area 1.13); "the Check's result is
"…"" (steps/check_gpu.py, area 7.12).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import case_checks as cc  # noqa: E402
from support import check_calls as ck  # noqa: E402
from support import server_tools as st  # noqa: E402
from support import types  # noqa: E402,F401


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


def said(x):
    return json.dumps(x, ensure_ascii=False, default=str)[:800]


# --- judge-tool, and what its calls answer


@given('the test tool "{tool:Name}" is installed')
def installed(context, tool):
    the("test tool", tool, ck.TOOL)
    ck.install(context.world)


@given('the test tool "{tool:Name}" is installed, outside and not approved for the project')
def installed_outside(context, tool):
    the("test tool", tool, ck.TOOL)
    ck.install(context.world, outside=True)


@given('the test tool "{tool:Name}" is installed, and "{call:Name}" answers three results')
def answers_three_results(context, tool, call):
    the("test tool", tool, ck.TOOL)
    w = context.world
    ck.install(w)
    ck.answers(w, call, ck.results([(1, "pass"), (2, "pass"), (3, "pass")]))


@given('the test tool "{tool:Name}" is installed, and "{call:Name}" answers the result "{result:Name}"')
def answers_the_result(context, tool, call, result):
    the("test tool", tool, ck.TOOL)
    w = context.world
    ck.install(w)
    ck.answers(w, call, {"result": result, "why": f"{result}, said the test tool"})


@given('the test tool "{tool:Name}" is installed, and "{call:Name}" answers the results pass, fail and undecided')
def answers_each_result(context, tool, call):
    the("test tool", tool, ck.TOOL)
    w = context.world
    ck.install(w)
    ck.answers(w, call, ck.results([(1, "pass"), (2, "fail"), (3, "undecided")]))


@given('the test tool "{tool:Name}" is installed, and "{call:Name}" answers results for cases {a:d} and {b:d} '
       'alone')
def answers_two_results(context, tool, call, a, b):
    the("test tool", tool, ck.TOOL)
    w = context.world
    ck.install(w)
    ck.answers(w, call, ck.results([(a, "pass"), (b, "pass")]))


@given('the test tool "{tool:Name}" is installed, and "{call:Name}" answers three answers')
def answers_three_answers(context, tool, call):
    """BS-941's row judged by `tm`: the Tool's source is private to p-4711, so that its labels are
    told from the cases' and the output's (support/check_calls.py)."""
    the("test tool", tool, ck.TOOL)
    w = context.world
    ck.install(w, source=ck.PRIVATE_SOURCE)
    ck.answers(w, call, ck.three_answers(w))


@given('the test tool "{tool:Name}" is installed, and "{call:Name}" answers three answers, the first holding '
       '"{marker:Name}"')
def answers_three_answers_marked(context, tool, call, marker):
    the("test tool", tool, ck.TOOL)
    the("marker", marker, ck.MARKER)
    w = context.world
    ck.install(w)
    ck.answers(w, call, ck.three_answers(w, first_holds=marker))


@given('the test tool "{tool:Name}" is installed, and "{call:Name}" answers an error of class "{cls:Name}"')
def answers_an_error(context, tool, call, cls):
    the("test tool", tool, ck.TOOL)
    w = context.world
    ck.install(w)
    ck.errs(w, call, cls)


@given('the test tool "{tool:Name}" is installed, and "{call:Name}" answers the text "{text:Name}"')
def answers_the_text(context, tool, call, text):
    the("test tool", tool, ck.TOOL)
    w = context.world
    ck.install(w)
    ck.answers(w, call, text=text)


@given('the test tool "{tool:Name}" is installed, and "{call:Name}" completes as a task after {s:d} s with '
       '"{result:Name}"')
def completes_as_a_task(context, tool, call, s, result):
    the("test tool", tool, ck.TOOL)
    w = context.world
    ck.install(w)
    ck.kept_as_task(w, call, result)
    ck.state(w)["completes after"] = s


@given('the test tool "{tool:Name}" is installed, and "{call:Name}" fails with class "{cls:Name}"')
def fails_with_class(context, tool, call, cls):
    the("test tool", tool, ck.TOOL)
    w = context.world
    ck.install(w)
    ck.errs(w, call, cls)


# --- BS-938, BS-943: applying a Check


def applies(context, who, row):
    the("declarer", who, "owner")
    w = context.world
    ck.require(w)
    if row not in ck.ROWS:
        raise AssertionError(f"the area's rows are {sorted(ck.ROWS)}, not {row!r}")
    ck.apply_check(w, ck.APPLIED, ck.ROWS[row][0])


@when('"{who:Name}" applies a Check whose call names "{reference:Name}"')
def applies_call(context, who, reference):
    applies(context, who, f'whose call names "{reference}"')


@when('"{who:Name}" applies a Check declaring runs and a call naming "{reference:Name}"')
def applies_runs_and_call(context, who, reference):
    applies(context, who, f'declaring runs and a call naming "{reference}"')


@when('"{who:Name}" applies a Check declaring neither runs nor call')
def applies_neither(context, who):
    applies(context, who, "declaring neither runs nor call")


@when('"{who:Name}" applies a Check whose call\'s arguments hold its output argument "{arg:Name}"')
def applies_drome_argument(context, who, arg):
    applies(context, who, f'whose call\'s arguments hold its output argument "{arg}"')


@when('"{who:Name}" applies a Check declaring runs and a judge program')
def applies_runs_and_judge(context, who):
    applies(context, who, "declaring runs and a judge program")


@when('"{who:Name}" applies a Check whose call names "{reference:Name}", with resources')
def applies_with_resources(context, who, reference):
    applies(context, who, f'whose call names "{reference}", with resources')


# --- BS-939, BS-941, BS-942: a Check judges a test output


@when('"{check:Name}" judges a test output')
def judges(context, check):
    w = context.world
    ck.require(w)
    ck.ensure_check(w, check)
    ck.judge(w, check)


def one_call(w):
    """The one call of `verdict` the test tool received: its recorded request."""
    got = ck.received(w, call="verdict")
    if len(got) != 1:
        raise AssertionError(f"{ck.TOOL} received {len(got)} calls of verdict, not one: "
                             f"{said([e.get('arguments') for e in got])}; the check records are "
                             f"{said([r['body'] for r in ck.records(w, cc.state(w).get('check') or ck.C_CALL)])}")
    return got[0]


@then('"{tool:Name}" receives one call whose argument "{arg:Name}" names that output\'s artifact by its digest')
def receives_output(context, tool, arg):
    the("test tool", tool, ck.TOOL)
    w = context.world
    e = one_call(w)
    digest, size = ck.named(e.get("arguments"), arg)
    want = ck.output_digest(w)
    problems = []
    if digest != want:
        problems.append(f"it names {digest}, and the output of {w.node_name} is {want}")
    data = w.api.artifact_or_none(want)
    if data is not None and size != len(bytes(data)):
        problems.append(f"it gives {size} bytes, and the output holds {len(bytes(data))}")
    if (e.get("held") or {}).get(digest) != size:
        problems.append(f"the tool held {(e.get('held') or {}).get(digest)} bytes of it when the call arrived")
    no_problems(f"the argument {arg} of the call {tool} received, {said(e.get('arguments'))}", problems)
    context.judging_call = e


@then('its argument "{arg:Name}" names an artifact of {n:d} lines, with the cases {a:d} to {b:d} in order')
def names_cases(context, arg, n, a, b):
    w = context.world
    e = getattr(context, "judging_call", None) or one_call(w)
    digest, size = ck.named(e.get("arguments"), arg)
    data = ck.held(w, digest)
    if data is None:
        raise AssertionError(f"{ck.TOOL} holds no artifact {digest}, which the argument {arg} names: drome "
                             "did not send it before the call")
    lines = [x for x in data.decode("utf-8", "replace").split("\n") if x.strip()]
    questions = cc.state(w)["datasets"][cc.CASES]
    problems = []
    if len(lines) != n:
        problems.append(f"it holds {len(lines)} lines, not {n}")
    for k, text in zip(range(a, b + 1), lines):
        try:
            obj = json.loads(text)
        except ValueError:
            problems.append(f"line {k - a + 1} is not JSON: {text[:200]!r}")
            continue
        if not isinstance(obj, dict) or obj.get("case") != k or "item" not in obj:
            problems.append(f"line {k - a + 1} is {text[:200]!r}, not {{\"case\": {k}, \"item\": …}}")
        elif questions[k]["question"] not in json.dumps(obj.get("item"), ensure_ascii=False):
            problems.append(f"line {k - a + 1}'s item is not case {k}, which asks "
                            f"{questions[k]['question']!r}: {text[:300]!r}")
    no_problems(f"the artifact the argument {arg} names", problems)


@then('no unit is started for "{check:Name}"')
def no_unit(context, check):
    w = context.world
    if not ck.records(w, check):
        raise AssertionError(f"the job's log holds no check record of {check}: it did not judge the output")
    found = ck.check_units(w)
    assert not found, f"the job has units of a Check, {found}; the scenario expects none for {check}"


# --- BS-940: a comparison


@given('the policy\'s adoption for "{model:Name}" names the Check "{check:Name}", margin {m:d}')
def adoption_names(context, model, check, m):
    w = context.world
    ck.require(w)
    cc.require(w)
    the("margin", m, 1)
    ck.ensure_check(w, check)
    cc.adoption_policy(w, model, [check])
    cc.current_version(w, cc.weights_text())
    cc.state(w).update(model=model, check=check, candidate=cc.weights_text())


@then('"{tool:Name}" receives {n:d} calls, one naming each version\'s weights')
def receives_each_version(context, tool, n):
    the("test tool", tool, ck.TOOL)
    w = context.world
    s = cc.state(w)
    if "current" not in s:
        raise AssertionError("no comparison was set up before this step")
    got = ck.received(w, call="verdict")
    named = []
    for e in got:
        try:
            named.append(ck.named(e.get("arguments"), ck.OUTPUT_ARG)[0])
        except AssertionError:
            named.append(None)
    job = s.get("job")
    candidate = [r["body"].get("artifact") for r in cc.job_log(w, job).kind("publication")
                 if r["body"].get("node") == "p1"] if job else []
    want = sorted([s["current"]["digest"]] + candidate[-1:])
    assert len(got) == n and sorted(x or "" for x in named) == want, (
        f"{tool} received {len(got)} calls of verdict, their {ck.OUTPUT_ARG} naming {named}; the scenario "
        f"expects {n}, one naming the current version's weights and one the candidate's, {want}")


# --- BS-941: what the call answers is the Check's result


def the_check(w):
    check = cc.state(w).get("check")
    if not check:
        raise AssertionError("no Check judged an output before this step")
    return check


def result_is(context, result, *holds):
    w = context.world
    check = the_check(w)
    no_problems(f"the result of {check}", ck.result_problems(w, check, result, holds))


@then('the Check\'s result is "{result:Name}", of class "{cls:Name}"')
def result_of_class(context, result, cls):
    result_is(context, result, cls)


@then('the Check\'s result is "{result:Name}", "{code:Name}"')
def result_with_code(context, result, code):
    result_is(context, result, code)


@then('three results given by "{model:Name}", each request holding its answer and "{tool:Name}"\'s labels')
def results_by_model(context, model, tool):
    the("test tool", tool, ck.TOOL)
    w = context.world
    check = the_check(w)
    recs = [r["body"] for r in ck.records(w, check)]
    by = {cc.case_of(r): r.get("judgedBy") for r in recs}
    problems = []
    if sorted(k for k in by if isinstance(k, int)) != [1, 2, 3]:
        problems.append(f"the cases recorded are {sorted(by, key=str)}")
    bad = {k: v for k, v in by.items()
           if not (isinstance(v, dict) and str(v.get("model", "")).split("@")[0] == model)}
    if bad:
        problems.append(f"cases judged by {bad}")
    answers = ck.state(w).get("answers") or []
    requests = [json.dumps(e.get("body"), ensure_ascii=False) for e in w.doubles[model].received()] \
        if model in w.doubles else []
    for a in answers:
        n = sum(1 for body in requests if a["answer"] in body)
        if n != 1:
            problems.append(f"{model} received {n} requests holding the answer of case {a['case']}")
    source = ck.state(w)["source"]
    intents = ck.judge_intents(w, model, check)
    if len(intents) != 3:
        problems.append(f"the job's log holds {len(intents)} intent records of {check}'s requests of {model}")
    for b in intents:
        labels = ck.request_labels(w, b)
        if not ck.carries(labels, source):
            problems.append(f"the request {b.get('call')} holds the labels {said(labels)}, which do not carry "
                            f"{tool}'s, {said(source)}")
    no_problems(f"the judging of {check}, whose records are {said(recs)}", problems)


# --- BS-942: a judge program


@then('the judge program\'s unit reads {a:d} answers and {c:d} cases')
def program_reads(context, a, c):
    w = context.world
    text = ck.stream_text(w)
    got = ck.read_counts(text)
    assert got == (a, c), (f"the judge program's standard error says it read {got}, not {(a, c)}: "
                           f"{text[-600:]!r}")


@then('three "{kind:Name}" records are written, "{a:Name}", "{b:Name}" and "{c:Name}"')
def three_written(context, kind, a, b, c):
    the("record kind", kind, "check")
    w = context.world
    check = the_check(w)
    recs = [r["body"] for r in ck.records(w, check)]
    got = {cc.case_of(r): r.get("result") for r in recs}
    assert got == {1: a, 2: b, 3: c}, f"the check records of {check} give {got}, not {a}, {b} and {c}: {said(recs)}"


# --- BS-944: the gates of what it judges


def declares(context, check, member, private=False):
    w = context.world
    ck.require(w)
    ck.ensure_check(w, check)
    ck.declare(w, check, member, private)
    ck.judged(w, check)


@when('a job whose contract names "{check:Name}" is declared by "{member:Name}"')
def declared_by(context, check, member):
    declares(context, check, member)


@when('a job whose contract names "{check:Name}" is declared by "{member:Name}", its output private')
def declared_private(context, check, member):
    declares(context, check, member, private=True)


@then('its output is judged by a call written in the project\'s log as "{check:Name}"\'s')
def judged_by_logged_call(context, check):
    w = context.world
    d = ck.declared(w)
    problems = []
    if not d["answer"].get("job"):
        problems.append(f"drome did not admit the job: {d['answer'].get('outcome')!r}, "
                        f"{said(d['answer'].get('reasons'))}")
    else:
        if not ck.records(w, check):
            problems.append(f"the job's log holds no check record of {check}")
        if len(ck.received(w, call="verdict")) != 1:
            problems.append(f"{ck.TOOL} received {len(ck.received(w, call='verdict'))} calls of verdict, not one")
        entries = ck.made_calls(w)
        found = ck.logged_as(entries, check, ck.VERDICT)
        if len(found) != 1:
            problems.append(f"the project's log holds {len(found)} calls of {ck.VERDICT} naming {check}: "
                            f"{said(entries)}")
        else:
            missing = [k for k in ("at", "outcome") if not found[0].get(k)]
            if missing:
                problems.append(f"the entry gives no {' and no '.join(missing)}: {said(found[0])}")
    no_problems(f"the job whose contract names {check}", problems)


@then('the job is refused "{code:Name}", naming "{a:Name}" and "{b:Name}"')
def job_refused_naming(context, code, a, b):
    w = context.world
    got = ck.declared(w)["answer"]
    problems = st.refusal_problems(got, code, naming=(a, b))
    if got.get("job"):
        problems.insert(0, f"drome admitted it as {got.get('job')}")
    no_problems("the job", problems)


@then('the Check\'s result is "{result:Name}", "{code:Name}", and "{tool:Name}" receives no call')
def result_and_no_call(context, result, code, tool):
    the("test tool", tool, ck.TOOL)
    w = context.world
    result_is(context, result, code)
    got = ck.received(w)
    assert not got, f"{tool} received {len(got)} calls: {said([(e.get('name'), e.get('arguments')) for e in got])}"


# --- BS-945: the Check's run-time limit


@when('a Check whose call names "{reference:Name}" judges a test output, on the test clock')
def timed(context, reference):
    ck.timed(context.world, reference)


@when('a Check whose call names "{reference:Name}", declaring maxRunSeconds {n:d} judges a test output, on the '
      'test clock')
def timed_declaring(context, reference, n):
    ck.timed(context.world, reference, n)


@then('the call is cancelled at {s:d} s and the result is "{result:Name}", naming {t:d} s')
def cancelled_at(context, s, result, t):
    w = context.world
    timing = ck.timing(w)
    the("limit", timing["limit"], s)
    problems = []
    if timing["moved"] != s:
        problems.append(f"the test clock was moved {timing['moved']} s: {ck.TOOL} received no call to cancel")
    if timing["before"]:
        problems.append(f"{ck.TOOL} received {timing['before']} tasks/cancel before {s} s had passed")
    if timing["after"] != 1:
        problems.append(f"{ck.TOOL} received {timing['after']} tasks/cancel once {s} s had passed, not one")
    problems += ck.result_problems(w, ck.TIMED, result, (f"{t} s",))
    no_problems(f"the call of {timing['call']}", problems)


@then('"{tool:Name}" receives {n:d} call and the result is "{result:Name}", of class "{cls:Name}"')
def one_call_and_class(context, tool, n, result, cls):
    the("test tool", tool, ck.TOOL)
    w = context.world
    timing = ck.timing(w)
    got = ck.received(w, call=timing["call"])
    problems = []
    if len(got) != n:
        problems.append(f"{tool} received {len(got)} calls of {timing['call']}, not {n}")
    problems += ck.result_problems(w, ck.TIMED, result, (cls,))
    no_problems(f"the call of {timing['call']}", problems)
