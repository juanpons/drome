# SPDX-License-Identifier: Apache-2.0
"""Checks that judge many cases (BEHAVIOUR-SPECS.md, 7.9, BS-691 to BS-696; ARCHITECTURE.md, "drome's API,
from area 7.9").

How the scenarios are set up is support/case_checks.py's docstring.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import case_checks as cc  # noqa: E402
from support import requests_to as rt  # noqa: E402
from support import types  # noqa: E402,F401

RESULT_WORDS = {"passes": "pass", "fails": "fail", "is undecided on": "undecided"}


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- BS-691: a result for each case


def program_results(text):
    """[(case, result)] of "passes item 1, fails item 2 and is undecided on item 3", "passes items 1
    and 2 and writes nothing for item 3", or "passes items 1 to 3 and item 4"."""
    m = re.fullmatch(r"passes items (\d+) to (\d+) and item (\d+)", text)
    if m:
        return [(k, "pass") for k in range(int(m.group(1)), int(m.group(2)) + 1)] + [(int(m.group(3)), "pass")]
    m = re.fullmatch(r"passes items (\d+) and (\d+) and writes nothing for item (\d+)", text)
    if m:
        return [(int(m.group(1)), "pass"), (int(m.group(2)), "pass")]
    out = []
    for part in re.split(r", | and (?=passes|fails|is undecided)", text):
        m = re.fullmatch(r"(passes|fails|is undecided on) item (\d+)", part.strip())
        if not m:
            raise AssertionError(f"the steps do not know what a program that {text!r} writes")
        out.append((int(m.group(2)), RESULT_WORDS[m.group(1)]))
    return out


@given('the Check "{check:Name}" declares the cases "{ds:Name}", and its program {writes}')
def check_with_program(context, check, ds, writes):
    w = context.world
    cc.require(w)
    cc.cases(w)
    cc.registered(w, check, cc.results_script(program_results(writes)), {"cases": ds})
    cc.state(w)["check"] = check


@then('three "check" records, "{a:Name}", "{b:Name}" and "{c:Name}", each naming its case')
def three_records(context, a, b, c):
    w = context.world
    check = cc.state(w)["check"]
    got = {cc.case_of(r): r.get("result") for r in cc.check_records(w, check)}
    want = {1: a, 2: b, 3: c}
    assert got == want, f"the check records of {check} give {got}, not {want}: {cc.told(cc.check_records(w, check))}"


@then('the Check\'s result is "{result:Name}", naming case {k:d} as {why}')
def result_naming_case(context, result, k, why):
    w = context.world
    check = cc.state(w)["check"]
    recs = [r for r in cc.check_records(w, check) if r.get("result") == result]
    good = [r for r in recs if str(k) in cc.told(r) and why in cc.told(r)]
    assert good, f"no {result} record of {check} names case {k} as {why}: {cc.told(cc.check_records(w, check))}"


# --- BS-692: the cases must be evaluation-only


@when('"{who:Name}" applies a Check declaring the cases "{ds:Name}"')
def applies_check(context, who, ds):
    w = context.world
    cc.require(w)
    if who != "owner":
        raise AssertionError(f"the step is about owner, not {who}")
    if ds == cc.CASES:
        cc.cases(w)
    else:
        cc.public_dataset(w)
    name = f"chk-{ds}"
    cc.register_check(w, name, cc.results_script([(1, "pass")]), {"cases": ds})
    cc.state(w)["applied"] = name


def applied(w):
    name = cc.state(w).get("applied")
    if not name:
        raise AssertionError("no Check was applied before this step")
    return name, cc.state(w)["checks"][name]["answer"]


@then('the Check is registered')
def check_registered(context):
    name, got = applied(context.world)
    assert got.get("outcome") == "registered", f"drome answered {name} {got.get('outcome')!r}: {got.get('reasons')!r}"


@then('the Check is refused "{code:Name}", naming "{ds:Name}"')
def check_refused(context, code, ds):
    name, got = applied(context.world)
    text = json.dumps(got.get("reasons"))
    assert got.get("outcome") in ("refused", "rejected") and code in text and ds in text, (
        f"drome answered {name} {got.get('outcome')!r}, with the reasons {got.get('reasons')!r}")


# --- BS-693: adoption counts passes case by case


def adoption_checks(w, model, checks, scripts):
    for check in checks:
        if check not in w.check_versions:
            cc.registered(w, check, scripts[check], cc.state(w)["specs"][check])
    cc.adoption_policy(w, model, checks)


@given('the policy\'s adoption for "{model:Name}" names the Checks "{c3:Name}" and "{c1:Name}", margin {m:d}')
def adoption_two(context, model, c3, c1, m):
    w = context.world
    cc.require(w)
    if m != 1:
        raise AssertionError(f"the area's margin is 1, not {m}")
    cc.cases(w)
    s = cc.state(w)
    s["specs"] = {c3: {"cases": cc.CASES}, c1: {}}
    adoption_checks(w, model, [c3, c1], {c3: cc.judged_results_script(c3, 3), c1: cc.single_case_script(c1)})
    s.update(model=model, checks=(c3, c1))


def passes_of(ks, a, b, checks):
    """[(check, k)]: cases `ks` of the first Check, and the second's one case."""
    c3, c1 = checks
    if (a, b) != (c3, c1):
        raise AssertionError(f"the adoption names {c3} and {c1}, not {a} and {b}")
    return [(c3, k) for k in ks] + [(c1, 1)]


@given('the current version of "{model:Name}" passes case {k:d} of "{a:Name}" and "{b:Name}"')
def current_passes(context, model, k, a, b):
    w = context.world
    cc.current_version(w, cc.weights_text(passes_of([k], a, b, cc.state(w)["checks"])))


@given('the candidate passes case {k:d} of "{a:Name}" and "{b:Name}"')
def candidate_passes_one(context, k, a, b):
    w = context.world
    cc.state(w)["candidate"] = cc.weights_text(passes_of([k], a, b, cc.state(w)["checks"]))


@given('the candidate passes cases {k1:d} and {k2:d} of "{a:Name}" and "{b:Name}"')
def candidate_passes_two(context, k1, k2, a, b):
    w = context.world
    cc.state(w)["candidate"] = cc.weights_text(passes_of([k1, k2], a, b, cc.state(w)["checks"]))


@when('the comparison runs')
def comparison_runs(context):
    w = context.world
    s = cc.state(w)
    got = cc.submit_registering(w, cc.registering_job(w, s["model"], s["candidate"]))
    job = got.get("job")
    if not job:
        raise AssertionError(f"drome did not admit the registering job: {got.get('outcome')!r}, {got.get('reasons')!r}")
    s["job"] = job
    w.helper_jobs.append(job)
    cc.wait_comparison(w, job)


def registration_question(w):
    job = cc.state(w)["job"]
    qs = [q for q in cc.open_questions(w, job) if "regist" in cc.told(q)]
    lg = cc.job_log(w, job)
    recs = [r for r in cc.question_records(lg) if "regist" in cc.told(r)]
    return qs, recs


@then('the registration is offered to "{who:Name}", the question listing {n:d} cases with both versions\' '
      'results')
def offered_listing(context, who, n):
    w = context.world
    qs, recs = registration_question(w)
    problems = []
    if not qs:
        problems.append(f"no registration question is open in the registering job: {cc.told(recs)}")
    else:
        # The question's names.comparison is the comparison record's seq, where the owner reads every
        # case and both results (ARCHITECTURE.md, "The comparison"); or the question lists them itself.
        q = recs[-1] if recs else qs[-1]
        body = q.get("body", q) if isinstance(q, dict) else {}
        seq = (body.get("names") or {}).get("comparison") if isinstance(body.get("names"), dict) else None
        lg = cc.job_log(w, cc.state(w)["job"])
        comp = [r["body"] for r in lg.kind("comparison") if r.get("seq") == seq]
        listed = cc.cases_listed(comp[-1]) if comp else cc.cases_listed(q)
        if len(listed) != n:
            problems.append(f"the question lists {len(listed)} cases with two results, not {n}: "
                            f"{cc.told(q)}; the comparison it names, {seq}: {cc.told(comp)}")
    no_problems("the registration", problems)


@then('the registration is refused, recorded with its comparison')
def registration_refused(context):
    w = context.world
    from support import registrations as rg
    lg = cc.job_log(w, cc.state(w)["job"])
    _, closings = rg.register_records(lg)   # the call of drome_register, closed refused, did-not-beat
    regs = [r["body"] for r in closings]
    comps = lg.kind("comparison")
    problems = []
    if not comps:
        problems.append("the registering job records no comparison")
    elif comps[-1]["body"].get("outcome") != "did-not-beat":
        problems.append(f"its comparison is {cc.told(comps[-1]['body'])}, not did-not-beat")
    if not regs or regs[-1].get("outcome") != "refused":
        problems.append(f"the call of drome_register is closed {cc.told(regs)}, not refused")
    qs, _ = registration_question(w)
    if qs:
        problems.append(f"a registration question is open: {cc.told(qs)}")
    no_problems("the registration", problems)


# --- BS-694: one method per Check


def judge_of(text):
    kind, _, value = text.partition(" ")
    if kind not in ("model", "person"):
        raise AssertionError(f"a judge is a model or a person, not {text!r}")
    return {kind: value.strip('"')}


@given('the Check "{check:Name}" declares the cases "{ds:Name}" and the judge {judge}, and its program writes '
       '{files}')
def check_with_judge(context, check, ds, judge, files):
    w = context.world
    cc.require(w)
    cc.cases(w)
    spec = {"cases": ds, "judge": judge_of(judge)}
    if "model" in spec["judge"] and spec["judge"]["model"] not in w.models:
        w.register_model(spec["judge"]["model"])
    with_results = '"results.jsonl"' in files
    cc.registered(w, check, cc.answers_script(3, with_results), spec)
    if "person" in spec["judge"]:
        w.job_name = w.job_name or cc.JUDGED_JOB
        w.policy_of(w.job_name)["approvers"] = [w.me()]
    cc.state(w)["check"] = check


@then('each case is judged by "{model:Name}", and no result of the program\'s is recorded')
def judged_by_model(context, model):
    w = context.world
    check = cc.state(w)["check"]
    recs = cc.check_records(w, check)
    by = {cc.case_of(r): r.get("judgedBy") for r in recs}
    problems = []
    if sorted(k for k in by if isinstance(k, int)) != [1, 2, 3]:
        problems.append(f"the cases recorded are {sorted(by, key=str)}")
    bad = {k: v for k, v in by.items() if not (isinstance(v, dict) and str(v.get("model", "")).split("@")[0] == model)}
    if bad:
        problems.append(f"cases judged by {bad}")
    if any(r.get("judgedBy") == "program" for r in recs):
        problems.append("a result of the program's is recorded")
    no_problems(f"the records of {check}: {cc.told(recs)}", problems)


@then('one question holding the three answers is raised to "{who:Name}"')
def question_to_person(context, who):
    w = context.world
    qs = [q for q in w.questions(open_only=False) if "check" in cc.told(q)]
    lg = w.log()
    recs = [r for r in cc.question_records(lg) if r.get("raisedBy") == "check" or "check" in cc.told(r.get("raisedBy"))]
    problems = []
    if len(recs) != 1:
        problems.append(f"{len(recs)} questions were raised by the Check: {cc.told(recs)}")
    else:
        text = cc.answers_in(w, recs[0])
        missing = [k for k in (1, 2, 3) if f"answer {k} " not in text]
        if missing:
            problems.append(f"the question holds no answer of the cases {missing}")
        to = recs[0].get("to") or (recs[0].get("route") or {}).get("to")
        if to not in (who, None) and who not in cc.told(recs[0]):
            problems.append(f"it is raised to {to!r}, not {who}")
    no_problems(f"the questions {cc.told(qs)}", problems)


@then('the Check\'s result is "{result:Name}", naming the results it may not write')
def error_results_not_written(context, result):
    w = context.world
    check = cc.state(w)["check"]
    recs = [r for r in cc.check_records(w, check) if r.get("result") == result]
    assert recs and any("results" in cc.told(r) for r in recs), (
        f"no {result} record of {check} names the results: {cc.told(cc.check_records(w, check))}")


# --- BS-695: a judge Model through the gateway


@given('the Check "{check:Name}" declares the cases "{ds:Name}", private to "{p:Name}", the judge model '
       '"{model:Name}" and the instructions "{m:Name}"')
def private_judge_check(context, check, ds, p, model, m):
    w = context.world
    cc.require(w)
    if p != cc.PRINCIPAL:
        raise AssertionError(f"the area's principal is {cc.PRINCIPAL}, not {p}")
    cc.cases(w, cc.PRIVATE_EVAL)
    if model not in w.models:
        w.register_model(model)
    spec = {"cases": ds, "judge": {"model": model, "instructions": w.marker(m)}}
    cc.registered(w, check, cc.answers_script(3), spec)
    cc.state(w).update(check=check, judge=model, marker=m)


@given('"{model:Name}" answers the judge\'s request for case 1 with pass, for case 2 with fail, and for case 3 '
       'with prose')
def judge_answers(context, model):
    cc.judge_routes(context.world, model, {1: "pass", 2: "fail", 3: "prose"})


@given('the policy of "{job:Name}" allows "{model:Name}" for "{p:Name}"')
def allows_model(context, job, model, p):
    w = context.world
    w.job_name = w.job_name or cc.JUDGED_JOB   # the job the Check runs in, set up later
    w.policy_of(job)
    w.placement = {"level": "private", "remote": set()}


@given('the policy of "{job:Name}" allows no model for "{p:Name}"')
def allows_no_model(context, job, p):
    w = context.world
    w.job_name = w.job_name or cc.JUDGED_JOB   # the job the Check runs in, set up later
    w.policy_of(job)
    w.placement = {"level": "private", "remote": set(w.models)}


@given('the policy\'s adoption for "{model:Name}" names "{check:Name}"')
def adoption_names_judge(context, model, check):
    """BS-695's third row: the registering job registers a version of the judge itself, `tm`, which
    is declared into `default` so that what refuses the job is the judge being judged."""
    w = context.world
    cc.model_of_default(w, model)
    cc.adoption_policy(w, model, [check])
    cc.state(w)["model"] = model


@when('a job registering a new version of "{model:Name}" is submitted')
def registering_submitted(context, model):
    w = context.world
    got = cc.submit_registering(w, cc.registering_job(w, model, cc.weights_text()))
    cc.state(w)["job"] = got.get("job")


def details(w, recs):
    for r in recs:
        d = r.get("detail")
        if isinstance(d, str):
            data = w.api.artifact_or_none(d)
            return None if data is None else bytes(data)[:600].decode("utf-8", "replace")
    return None


@then('its cases are recorded "pass", "fail" and "undecided", each judge request holding "{m:Name}", the case and '
      'the answer, recorded as the Check\'s call')
def judged_through_gateway(context, m):
    w = context.world
    s = cc.state(w)
    check, model = s["check"], s["judge"]
    recs = cc.check_records(w, check)
    got = {cc.case_of(r): r.get("result") for r in recs}
    problems = [] if got == {1: "pass", 2: "fail", 3: "undecided"} else [
        f"the cases are recorded {got}: {cc.told([{k: r.get(k) for k in ('case', 'result', 'reason', 'code', 'why', 'detail') if k in r} for r in recs])}; "
        f"the first detail: {details(w, recs)}"]
    reqs = cc.judge_requests(w, model)
    for k, found in reqs.items():
        if len(found) != 1:
            problems.append(f"{model} received {len(found)} judge requests of case {k}")
            continue
        body = json.dumps(found[0].get("body"))
        if w.marker(m) not in body or f"answer {k} " not in body:
            problems.append(f"the judge request of case {k} does not hold the instructions and the answer")
    intents = [r["body"] for r in w.log().intents(None, model, "model")]
    if len(intents) < 3 or not all(check in cc.told(b) for b in intents):
        problems.append(f"the judge requests are not recorded as calls of {check}: {cc.told(intents)}")
    no_problems(f"the judging of {check}", problems)


@then('each case is recorded "{result:Name}", "{code:Name}", and no judge request was sent')
def no_placement(context, result, code):
    w = context.world
    s = cc.state(w)
    recs = cc.check_records(w, s["check"])
    got = {cc.case_of(r): (r.get("result"), code in cc.told(r)) for r in recs}
    sent = {k: len(v) for k, v in cc.judge_requests(w, s["judge"]).items() if v}
    assert got == {k: (result, True) for k in (1, 2, 3)} and not sent, (
        f"the cases are recorded {got}, and judge requests were sent {sent}")


@then('it is refused "{code:Name}" before any unit runs')
def refused_before_units(context, code):
    w = context.world
    got = cc.state(w).get("registering") or {}
    text = json.dumps(got.get("reasons"))
    problems = []
    if got.get("job") or code not in text:
        problems.append(f"drome answered the registering job {got.get('outcome')!r}, {text}")
    no_problems("the registration", problems)


# --- BS-696: a person judges every case of a comparison


@given('the policy\'s adoption for "{model:Name}" names the Check "{check:Name}", declaring the cases "{ds:Name}" '
       'and the judge person "{person:Name}"')
def adoption_person(context, model, check, ds, person):
    w = context.world
    cc.require(w)
    cc.cases(w)
    cc.state(w)["specs"] = {check: {"cases": ds, "judge": {"person": person}}}
    adoption_checks(w, model, [check], {check: cc.judged_answers_script(3)})
    cc.current_version(w, cc.weights_text(answer_tag="current"))
    cc.state(w).update(model=model, check=check, person=person,
                       candidate=cc.weights_text(answer_tag="candidate"))


@when('the comparison\'s two units have written their answers')
def units_written(context):
    w = context.world
    s = cc.state(w)
    got = cc.submit_registering(w, cc.registering_job(w, s["model"], s["candidate"]))
    if not got.get("job"):
        raise AssertionError(f"drome did not admit the registering job: {got.get('outcome')!r}, {got.get('reasons')!r}")
    s["job"] = got["job"]
    w.helper_jobs.append(got["job"])

    def raised():
        return [r for r in cc.question_records(cc.job_log(w, s["job"])) if "check" in cc.told(r.get("raisedBy"))] or None
    try:
        w.wait_for("the Check's question", raised, 180.0)
    except AssertionError:
        pass


def person_questions(w):
    return [r for r in cc.question_records(cc.job_log(w, cc.state(w)["job"]))
            if "check" in cc.told(r.get("raisedBy"))]


@then('exactly one question is raised for "{check:Name}", offered first to "{person:Name}"')
def one_question_for(context, check, person):
    w = context.world
    recs = person_questions(w)
    problems = []
    if len(recs) != 1:
        problems.append(f"{len(recs)} questions were raised by a Check")
    else:
        lg = cc.job_log(w, cc.state(w)["job"])
        offers = [r["body"] for r in lg.kind("offer") if r["body"].get("question") == recs[0].get("question")]
        first = offers[0].get("to") if offers else recs[0].get("to")
        if first != person:
            problems.append(f"it was offered first to {first!r}: {cc.told(offers)}")
    no_problems(f"the questions of {check}: {cc.told(recs)}", problems)


@then('it holds the three cases, each with the current version\'s answer and the candidate\'s side by side')
def side_by_side(context):
    w = context.world
    recs = person_questions(w)
    if not recs:
        raise AssertionError("no question was raised by the Check")
    text = cc.answers_in(w, recs[0])
    missing = [f"{tag}-{k}" for k in (1, 2, 3) for tag in ("current", "candidate") if f"{tag}-{k}" not in text]
    assert not missing, f"the question does not hold the answers {missing}: {cc.told(recs[0])}"


@when('"{who:Name}" answers with a result for each case and each version')
def person_answers(context, who):
    w = context.world
    s = cc.state(w)
    recs = person_questions(w)
    if not recs:
        raise AssertionError("no question was raised by the Check")
    q = recs[0].get("question")
    versions = sorted(set(re.findall(r'"version": (\d+)', json.dumps(recs[0])))) or ["1", "2"]
    results = [{"case": k, "version": int(v), "result": "pass" if int(v) == max(map(int, versions)) else "fail"}
               for k in (1, 2, 3) for v in versions]
    body = json.dumps({"results": results})
    job = s["job"]
    if who == "session":
        got = rt.mcp(w, "response", {"job": job, "question": q, "response": body})
    else:
        got = rt.from_raw(w, rt.raw(w, "POST", f"/v0/jobs/{job}/questions/{q}/response", {"response": body}),
                          "the owner's response")
    s["answered"] = {"who": who, "got": got, "results": results}
    cc.wait_comparison(w, job)


@then('six "check" records follow that answer, each naming its case, its version and who answered')
def six_records(context):
    w = context.world
    s = cc.state(w)
    recs = cc.check_records(w, s["check"], cc.job_log(w, s["job"]))
    answered = [r for r in recs if r.get("judgedBy") not in (None, "program") and "version" in r]
    who = s["answered"]["who"]
    bad = [r for r in answered if who not in cc.told(r.get("judgedBy"))]
    assert len(answered) == 6 and not bad, (f"the check records after the answer are {cc.told(recs)}; "
                                            f"the scenario expects six, each answered by {who}")


@then('the comparison counts them')
def comparison_counts(context):
    w = context.world
    s = cc.state(w)
    comps = [r["body"] for r in cc.job_log(w, s["job"]).kind("comparison")]
    assert comps and len(cc.cases_listed(comps[-1])) >= 3, f"the comparison records are {cc.told(comps)}"
