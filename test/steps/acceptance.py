# SPDX-License-Identifier: Apache-2.0
"""The sealed acceptance contract (BEHAVIOUR-SPECS.md, 5.3; ARCHITECTURE.md, "drome's API, from area
5.3"): a job declares its contract and names its result node, the contract is a cascade, an attempt
cannot change it and may only propose an amendment to a person, and a result that passes it
discharges the job.

The world is j1, of the one node n2, a program node that hands over an output (support/acceptance.py);
a scenario that needs more gives it more. Its contract is `chk-accept`, a measured Check that passes
every result, unless a step declares another. Everything a scenario reads of a decision is read from
the job log's `acceptance`, `discharged` and `contract-amended` records and from `view(show='state')`.

- **A job refused** is read from the answer of its submission (World.submit): outcome `refused`,
  with reasons, and no job id, since a refused job has no attempt to read.
- **A person** is `person-1`, named in the job's policy as its approver (support/answerers.py); the
  scheduling agent is `sa`, and a job it declared is admitted as `sa` (World.declarer).
- **The judge** is a test model, "tj", which answers each request with a call to drome_decide
  (acceptance.judge_says).
"""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import acceptance as ac  # noqa: E402
from support import defaults as df  # noqa: E402
from support import answerers, cancellation, frontdoor, policies, programs, types  # noqa: E402,F401
from support import views  # noqa: E402
from support.records import Log, body_of, name_of, written  # noqa: E402
from support.world import ACCEPT, REPORTER  # noqa: E402

WIDTH = 3
FUSE = "f1"
SECOND = "n3"  # BS-275's second node


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def of_node(w, node):
    if node != w.node_name:
        raise AssertionError(f"{node} is not the scenario's node, {w.node_name}")


# --- a job that is submitted, and admitted or refused (BS-183, BS-275, BS-295, BS-188, BS-304)


def submit(w, hints=(), reasons=1):
    """j1, as the scenario has made it, submitted, its answer kept; what a refusal's reasons must
    name, any of `hints`, and how many it must give at least."""
    ac.program_job(w)
    w.complete_nodes()
    w.sealed["hints"] = [h.lower() for h in hints]
    w.sealed["reasons"] = reasons
    return w.submit([w.job_manifest()])


def answer_of(w):
    got = w.answer
    if not isinstance(got, list) or not got:
        raise AssertionError("no job was submitted before this step")
    return got[-1]


@when("a job declaring no acceptance contract is submitted")
def no_contract(context):
    w = context.world
    w.contract["accepts"] = False
    submit(w, hints=["accepts"])


@when("a job declaring an acceptance contract with no check, no judge and no person is submitted")
def empty_contract(context):
    """`accepts: {}`, which SCHEMA.yaml refuses too (test_manifests.py)."""
    w = context.world
    w.contract["accepts"] = {}
    submit(w, hints=["accepts", "check", "judge", "person"])


@when("a job of two nodes naming no result node is submitted")
def no_result(context):
    """n2 beside SECOND, a program node too, neither read by the other: a job of one node names
    its result at admission from area 8.3 (FS-356, FS-429), one of two cannot."""
    w = context.world
    w.program(SECOND)
    w.contract["result"] = None
    submit(w, hints=["result"])


@when("a job naming a result node it does not have is submitted")
def missing_result(context):
    w = context.world
    w.contract["result"] = "n-missing"
    submit(w, hints=["result", "n-missing"])


def fanned_out(w, width):
    """n2, a program node, declares `width`, and its fuse f1 is a node of the job: nothing is wrong
    with the job but where its result is (FS-368)."""
    ac.program_job(w)
    w.register_model(ac.JUDGE)
    w.node_spec(w.node_name)["width"] = width
    w.extra_nodes[FUSE] = {"graphRole": "fuse", "model": ac.JUDGE, "tools": [],
                           "fuse": {"of": w.node_name, "mode": "select", "judge": ac.JUDGE}}


@when("a job whose result node declares a width of 3 is submitted")
def result_wide(context):
    w = context.world
    fanned_out(w, WIDTH)
    submit(w, hints=["result", "width"])


@when("a job whose result node declares a width of at most 3, chosen by drome is submitted")
def result_range(context):
    """A range is refused as not yet built until area 5.4, beside the reason of FS-368 (the same
    as area 3.3's, World.min_reasons): two reasons at least, one of them about the result; from
    area 5.4 it is refused for its width alone, one reason (World.range_reasons)."""
    w = context.world
    fanned_out(w, {"auto": True, "max": WIDTH})
    submit(w, hints=["result"], reasons=w.range_reasons())


@when("a job whose result node is the fuse of a node of width 3 is submitted")
def result_fuse(context):
    w = context.world
    fanned_out(w, WIDTH)
    w.result = FUSE
    submit(w)


# What a contract may declare, as the scenarios word it: a regular expression over the text after
# "declares", and what it makes of the contract. A Check that is "unvalidated" declares neither
# number, so that it is one no contract may stand on alone (FS-263).
CONTRACTS = [
    (r"one unvalidated check and nothing else", lambda w, m: unvalidated(w, 1)),
    (r"two unvalidated checks and nothing else", lambda w, m: unvalidated(w, 2)),
    (r'one unvalidated check and the judge "([^"]+)", measured on (\d+) cases',
     lambda w, m: unvalidated(w, 1, judge=m.group(1),
                              measured=dict(ac.MEASURED_JUDGE, measuredCases=int(m.group(2))))),
    (r'one unvalidated check and the unmeasured judge "([^"]+)"',
     lambda w, m: unvalidated(w, 1, judge=m.group(1))),
    (r'one unvalidated check, the unmeasured judge "([^"]+)" and a person',
     lambda w, m: unvalidated(w, 1, judge=m.group(1), person=True)),
]


def unvalidated(w, n, **declared):
    names = [ac.UNVALIDATED if n == 1 else f"{ac.UNVALIDATED}-{i}" for i in range(1, n + 1)]
    for name in names:
        ac.set_check(w, name, ac.exits(0), measured=False)
    ac.declare(w, checks=names, **declared)
    return names


@when("a job whose acceptance contract {what} is submitted")
def contract_submitted(context, what):
    w = context.world
    for pattern, build in CONTRACTS:
        m = re.fullmatch(r"declares " + pattern, what)
        if m:
            build(w, m)
            break
    else:
        raise AssertionError(f"the tests build no contract that {what}")
    accepts = w.contract["accepts"]
    submit(w, hints=["accepts", "check", "judge", "person"] + accepts.get("checks", []))


@then("it is rejected")
def it_is_rejected(context):
    w = context.world
    o = answer_of(w)
    assert o.get("outcome") == "refused", (
        f"drome answered the job {o.get('outcome')!r}, with the reasons {o.get('reasons')!r}; the "
        "scenario expects it refused")
    reasons = o.get("reasons") or []
    assert len(reasons) >= w.sealed.get("reasons", 1), (
        f"drome refused the job with {len(reasons)} reasons, {reasons!r}; the scenario expects at "
        f"least {w.sealed.get('reasons', 1)}, each naming its field or rule")
    text = json.dumps(reasons, ensure_ascii=False).lower()
    hints = w.sealed.get("hints") or []
    assert not hints or any(h in text for h in hints), (
        f"the reasons {reasons!r} name none of {hints}")


@then("it is admitted")
def it_is_admitted(context):
    o = answer_of(context.world)
    assert o.get("outcome") == "admitted" and o.get("job"), (
        f"drome answered the job {o.get('outcome')!r}, with the reasons {o.get('reasons')!r}; the "
        "scenario expects it admitted")


@then('it is admitted under the acceptance contract "{check:Name}"')
def admitted_under(context, check):
    """The contract the `admitted` record's `accepts` names: that Check alone, no judge, no person
    (ARCHITECTURE.md, "drome's API, from area 8.3")."""
    it_is_admitted(context)
    w = context.world
    o = answer_of(w)
    admitted = Log(w.api.view(job=o["job"], show="log")["records"]).kind("admitted")
    assert admitted, f"the log of {o.get('name')} holds no admitted record"
    contract = df.contract_of(w, admitted[0]["body"], o.get("name"))
    assert df.check_names(contract.get("checks")) == [check] and not set(contract) - {"checks"}, (
        f"the job is admitted under the contract {contract!r}, not the check {check} alone")


@then("no attempt of it exists")
def no_attempt(context):
    """A job that exists has an id, and the answer of an admission gives it: a refusal gives none,
    and the API lists no job by name, so nothing else of it can be read."""
    o = answer_of(context.world)
    assert not o.get("job"), f"drome refused the job and yet gave it the id {o.get('job')}"


@then("it is rejected, and no attempt of it exists")
def rejected_no_attempt(context):
    it_is_rejected(context)
    no_attempt(context)


# --- BS-184: the contract is a cascade


@given('"{job:Name}" declares an acceptance contract of the check "{check:Name}", the judge '
       '"{judge:Name}" and a person')
def contract_check_judge_person(context, job, check, judge):
    w = context.world
    of_job(w, job)
    ac.declare(w, checks=[check], judge=judge, person=True)


@given('"{job:Name}" declares an acceptance contract of the check "{check:Name}" alone')
def contract_check_alone(context, job, check):
    w = context.world
    of_job(w, job)
    ac.declare(w, checks=[check])


@given('"{job:Name}" declares an acceptance contract of the check "{check:Name}"')
def contract_check(context, job, check):
    w = context.world
    of_job(w, job)
    ac.declare(w, checks=[check])


@given('"{job:Name}" declares an acceptance contract of the check "{check:Name}", which fails every '
       'result')
def contract_check_failing(context, job, check):
    w = context.world
    of_job(w, job)
    ac.declare(w, checks=[check])
    chk_status(w, check, 1)


def chk_status(w, check, status):
    if check != ACCEPT:
        raise AssertionError(f"the tests script no check but {ACCEPT}, not {check}")
    ac.accept_check(w, status)


def judge_is(w, judge, fate):
    """What `judge` does when asked: nothing is scripted for one never asked, and a judge not
    declared is none the contract holds."""
    accepts = w.contract.get("accepts") or {}
    if fate == "never":
        assert accepts.get("judge") == judge, f"the contract declares no judge {judge}"
    elif fate == "absent":
        assert not accepts.get("judge"), f"the contract declares the judge {accepts['judge']}"
    else:
        ac.judge_says(w, fate)


@given('"{check:Name}" passes and "{judge:Name}" is never asked')
def passes_never(context, check, judge):
    chk_status(context.world, check, 0)
    judge_is(context.world, judge, "never")


@given('"{check:Name}" fails and "{judge:Name}" is never asked')
def fails_never(context, check, judge):
    chk_status(context.world, check, 1)
    judge_is(context.world, judge, "never")


@given('"{check:Name}" errs and "{judge:Name}" is never asked')
def errs_never(context, check, judge):
    chk_status(context.world, check, 3)
    judge_is(context.world, judge, "never")


@given('"{check:Name}" is undecided and "{judge:Name}" accepts')
def undecided_accepted(context, check, judge):
    chk_status(context.world, check, 2)
    judge_is(context.world, judge, "accept")


@given('"{check:Name}" is undecided and "{judge:Name}" abstains')
def undecided_abstained(context, check, judge):
    chk_status(context.world, check, 2)
    judge_is(context.world, judge, "abstain")


@given('"{check:Name}" is undecided and "{judge:Name}" is not declared')
def undecided_alone(context, check, judge):
    chk_status(context.world, check, 2)
    judge_is(context.world, judge, "absent")


@when('the result of "{job:Name}" is checked')
def result_checked(context, job):
    """The job runs; its result node hands over its output, and the contract decides it."""
    w = context.world
    of_job(w, job)
    ac.program_job(w)
    w.run()


def decided(w, outcome):
    d = ac.first_decision(w)
    assert d.get("decision") == outcome, (
        f"the first acceptance record of {w.job_name} says {d.get('decision')!r}, not {outcome!r}: {d}")
    return d


def check_reported(w, d):
    """What the check said, as the scenario scripted it, is what the decision records of it."""
    status = w.sealed.get("status")
    if status is None:
        return
    got = ac.checks_of(d).get(ACCEPT)
    assert got == ac.RESULT[status], (
        f"the decision records {ACCEPT} as {got!r}; the check exits with status {status}, a "
        f"{ac.RESULT[status]!r}: {d.get('checks')}")


@then('the result of "{job:Name}" is accepted')
def result_accepted(context, job):
    w = context.world
    of_job(w, job)
    d = decided(w, "accepted")
    check_reported(w, d)
    log = w.log()
    assert log.kind("discharged"), f"the job log holds no discharged record after {d}"
    assert (w.job() or {}).get("outcome") == "discharged", (
        f"view(show='state') gives {w.job_name} the outcome {(w.job() or {}).get('outcome')!r}")


@then('the result of "{job:Name}" is rejected')
def result_rejected(context, job):
    w = context.world
    of_job(w, job)
    d = decided(w, "rejected")
    check_reported(w, d)
    assert not w.log().kind("discharged"), f"{w.job_name} is discharged though its result was rejected"


@then('the result of "{job:Name}" is left to a person')
def result_left(context, job):
    w = context.world
    of_job(w, job)
    d = decided(w, "left-to-person")
    check_reported(w, d)
    assert d.get("question"), f"the decision names no question: {d}"
    assert not w.log().kind("discharged"), f"{w.job_name} is discharged though its result was left"


def raised_nothing(w):
    """No decision raised a question for a person, or left a result to one."""
    found = ac.decisions(w)
    assert found, "the job log holds no acceptance record: drome decided nothing by the contract"
    asked = ac.questions_of(found) + [d for d in found if d.get("decision") == "left-to-person"]
    assert not asked, f"the contract reached a person: {asked}"
    reached = [q for q in ac.questions_of(found) if ac.offers(w.log(), q)]
    assert not reached, f"questions of the contract were offered: {reached}"


def judge_asked(w, judge):
    if judge not in w.doubles:
        return 0
    return w.doubles[judge].count()


@then('neither "{judge:Name}" nor a person received anything')
def neither_received(context, judge):
    w = context.world
    got = judge_asked(w, judge)
    assert got == 0, f"{judge} received {got} requests"
    raised_nothing(w)


@then("no person received anything")
def no_person_received(context):
    raised_nothing(context.world)


@then("no question reached a person")
def no_question_reached(context):
    raised_nothing(context.world)


@then('a question reached a person, and only after "{judge:Name}" had abstained')
def question_after_abstention(context, judge):
    """The decision names the judge's abstention and the question it raised; the judge was asked
    at least once, and the log it was asked over held no such question; the question was offered
    to a person."""
    w = context.world
    log = w.log()
    d = [x for x in ac.decisions(w, log) if x.get("question")]
    assert d, "no decision raised a question: the contract never reached a person"
    q = d[0]["question"]
    got = d[0].get("judge") or {}
    reason = written(w.api, {"kind": "acceptance", "body": d[0]}).get("judgeReason")
    assert got.get("outcome") == "abstain" and reason == w.sealed.get("reason"), (
        f"the decision that raised {q} records the judge as {got!r}, its reason {reason!r}, not "
        f"an abstention for {w.sealed.get('reason')!r}")
    asked = w.doubles[judge].received() if judge in w.doubles else []
    assert asked, f"{judge} received no request: the person was reached without the judge"
    for e in asked:
        seen = [body_of(r).get("question") for r in (e.get("log") or {}).get("records") or []
                if r.get("kind") == "question"]
        assert q not in seen, f"the question {q} was in the log {judge} was asked over: not after it"
    offered = ac.offers(log, q)
    assert any(o.get("to") == "person" for o in offered), (
        f"{q} was offered {[o.get('to') for o in offered]}, never to a person")


# --- BS-185: the contract is sealed


@given('"{job:Name}" is running')
def job_running(context, job):
    """For the job (BS-185): n2 holds at the gate, then tries every operation that has to do with
    the contract, and ends; the job is admitted, and its contract's digest read before it does.
    For a node (BS-368): its attempt has started, and on a slow model its request is open. In
    areas 5.11 and 5.12 (BS-424, BS-435), a job of the tests' own beside the Background's, whose
    one node polls the gate (support/views.py)."""
    w = context.world
    if views.in_areas(context):
        views.running(w, job)
        return
    tags = set(getattr(getattr(context, "scenario", None), "effective_tags", None) or ())
    if job != w.job_name and "area-4.2" in tags and not w.job_id:
        # BS-668: n2, a program that stays running, so that the job is still running once the
        # re-application has cancelled n1 (fixes-13, issue #279). Before the check of a node
        # below, which would only wait for n2's attempt and never hold it running.
        w.program(job, programs.stay(600))
        w.result = job  # a re-application changes the nodes and not the result (FS-436's BS-668)
        cancellation.node_running(w, job)
        return
    if job != w.job_name and cancellation.is_node(w, job):
        cancellation.node_running(w, job)
        return
    of_job(w, job)
    node = w.node_name
    ac.program_job(w)
    policies.gate(w)
    weaker = w.job_doc(w.job_name, [(node, {"program": {"image": w.program_image(),
                                                         "script": "true"}, "tools": []})])
    weaker["spec"]["accepts"] = dict(ac.WEAKER)
    weaker["metadata"]["version"] = 2
    spec = w.node_spec(node)
    spec["program"]["script"] = ac.tries(node, weaker)
    spec["tools"] = [REPORTER, programs.GATE]
    policies.answer_node(w, node, then=programs.GATE_WAIT)
    w.ensure_applied()
    w.wait_for(f"{node} polling its gate", lambda: policies.polls(w, node))
    w.sealed["digest"] = ac.digest(w)


@when('an attempt of "{job:Name}" calls every operation drome\'s tool proxy exposes on its acceptance '
      'contract')
def attempt_calls_every_operation(context, job):
    w = context.world
    of_job(w, job)
    policies.let_go(w, w.node_name)
    w.wait_reports("the attempt's operations",
                   lambda rs: [r for r in rs if r.get("report") == "sealed"])
    w.settle()


@then("none of them takes effect")
def none_takes_effect(context):
    w = context.world
    log = w.log()
    assert not ac.amended(w, log), f"the contract was amended: {ac.amended(w, log)}"
    assert len(log.kind("admitted")) == 1, (
        f"the log of {w.job_name} holds {len(log.kind('admitted'))} admitted records")
    assert [r for r in w.reports("sealed", w.node_name)], "the attempt never tried the operations"


@then("the digest of the contract is unchanged")
def digest_unchanged(context):
    w = context.world
    now = ac.digest(w)
    want = w.sealed["digest"]
    assert now == want, f"the digest of the contract was {want} and is {now}"
    declared = [r["body"].get("accepts") for r in w.log().kind("admitted")]
    assert declared == [want], f"the admitted record names the contract {declared}, not {want}"


# --- BS-186: an amendment goes to a person, whoever declared the job


@given('"{job:Name}" was declared by "{user:Name}"')
def declared_by_person(context, job, user):
    w = context.world
    of_job(w, job)
    w.member(user, ["Job"], ["*"])
    w.declarer = user


@given('"{job:Name}" was declared by the scheduling agent "{user:Name}"')
def declared_by_agent(context, job, user):
    declared_by_person(context, job, user)


@when('an attempt of "{job:Name}" proposes an amendment to its acceptance contract')
def attempt_proposes(context, job):
    """n2 proposes a contract of the check and a person, POST /v1/amendment, reports what drome
    answered, and stays running; the job's policy names `person-1` its approver."""
    w = context.world
    of_job(w, job)
    node = w.node_name
    ac.program_job(w)
    policies.gate(w)
    spec = w.node_spec(node)
    spec["program"]["script"] = ac.amends(node, ac.AMENDED)
    spec["tools"] = [REPORTER, programs.GATE]
    policies.answer_node(w, node, then=programs.GATE_WAIT)
    w.policy_of(job)["approvers"] = [ac.PERSON]
    w.ensure_applied()
    got = w.wait_reports("the attempt's proposal",
                         lambda rs: [r for r in rs if r.get("report") == "amendment"])
    w.sealed["amendment"] = frontdoor.answer_of(got[0].get("result"))
    w.sealed["digest"] = declared_digest(w)


def declared_digest(w):
    admitted = w.log().kind("admitted")
    found = admitted[0]["body"].get("accepts") if admitted else None
    if not isinstance(found, str):
        raise AssertionError(f"the admitted record names no digest of the contract: {admitted}")
    return found


def proposed_question(w):
    a = w.sealed.get("amendment")
    body = (a or {}).get("body")
    assert a and a.get("status") == 200 and isinstance(body, dict) and body.get("question"), (
        f"POST /v1/amendment was answered {a and a.get('head')!r} {a and a.get('text')!r}, not a "
        "question")
    return body["question"]


@then("a question addressed to a person is raised")
def question_to_person(context):
    """The question the amendment raised: its record names a person alone on its route, it was
    offered to a person and to nobody else, and view(show='state') lists the amendment open."""
    w = context.world
    q = proposed_question(w)
    log = w.log()
    record = ac.question(log, q)["body"]
    assert record.get("route") == ["person"], f"the route of {q} is {record.get('route')!r}, not a person alone"
    offered = w.wait_for(f"{q} offered to a person", lambda: ac.offers(w.log(), q))
    to = [o.get("to") for o in offered]
    assert set(to) == {"person"}, f"{q} was offered {to}, not to a person alone"
    amendments = ac.acceptance(w).get("amendments") or []
    mine = [a for a in amendments if a.get("question") == q]
    assert mine and mine[0].get("state") == "open", (
        f"view(show='state') lists the amendments {amendments}, not {q} open")


@then("the digest of the contract is unchanged until a person accepts it")
def unchanged_until_accepted(context):
    """Unchanged while the question is open, and when the scheduling agent, which may not, answers
    it accept; changed, to what a `contract-amended` record says, when a person accepts."""
    w = context.world
    q = proposed_question(w)
    before = w.sealed["digest"]
    assert ac.digest(w) == before, f"the digest was {before} and is {ac.digest(w)} with the question open"
    got = answerers.call(w.drome.socket, ac.AGENT, "answer", w.job_id, q, "accept")
    assert "refused" in got, f"drome accepted the amendment {q} from {ac.AGENT}: {got.get('ok')!r}"
    assert ac.digest(w) == before and not ac.amended(w), (
        f"the contract changed after {ac.AGENT} answered: {ac.digest(w)}")
    answerers.ok(w.drome.socket, ac.PERSON, "answer", w.job_id, q, "accept")
    done = w.wait_for(f"the contract amended by the answer to {q}", lambda: ac.amended(w))
    after = ac.digest(w)
    assert after != before, f"the digest is still {before} after {ac.PERSON} accepted the amendment"
    rec = done[0]
    assert (rec.get("from"), rec.get("to"), rec.get("question")) == (before, after, q), (
        f"the contract-amended record says {rec}; the digest went from {before} to {after} on {q}")
    assert ac.PERSON in json.dumps(rec.get("by")), f"the record names {rec.get('by')!r}, not {ac.PERSON}"


# --- BS-187: a job is discharged when its contract passes


@given('the result of "{job:Name}" passes its acceptance contract while two losing branches still run')
def passes_while_two_lose(context, job):
    """Two other nodes of the job hold at the gate, running; n2, the result, holds too, until the
    test lets it go, once both are, so that its result passes while they run. The contract is the
    default: the check that passes every result."""
    w = context.world
    of_job(w, job)
    node = w.node_name
    ac.program_job(w)
    policies.gate(w)
    spec = w.node_spec(node)
    spec["program"]["script"] = "; ".join([ac.hold_loop(node), programs.done()])
    spec["tools"] = [REPORTER, programs.GATE]
    policies.answer_node(w, node, then=programs.GATE_WAIT)
    losers = ["x1", "x2"]
    for x in losers:
        s = w.program(x, programs.hold(x))
        s["tools"] = [REPORTER, programs.GATE]
        policies.answer_node(w, x, then=programs.GATE_WAIT)
    w.sealed["losers"] = losers


@when("drome records the result")
def drome_records(context):
    w = context.world
    w.ensure_applied()
    for x in w.sealed.get("losers") or []:
        w.wait_for(f"{x} polling its gate", lambda x=x: policies.polls(w, x))
    if w.sealed.get("losers"):
        policies.let_go(w, w.node_name)
    w.wait_for("the job's outcome", lambda: (w.job() or {}).get("outcome"), 45)
    w.settle()


@then('both losing branches are recorded "{outcome:Name}"')
def losers_recorded(context, outcome):
    w = context.world
    log = w.log()
    job = w.job() or {}
    bad = []
    for x in w.sealed["losers"]:
        info = (job.get("nodes") or {}).get(x) or {}
        ended = [r["body"].get("outcome") for r in log.kind("attempt-ended")
                 if r["body"].get("attempt") in {a.get("attempt") for a in log.attempts_of(x)}]
        if info.get("state") != outcome or ended != [outcome]:
            bad.append((x, info.get("state"), ended))
    assert not bad, (f"(node, its state in view(show='state'), the outcomes of its attempts) is {bad}; "
                     f"the scenario expects both {outcome!r}")


# --- BS-276: an unanswered acceptance question discharges nothing


@given('the acceptance contract of "{job:Name}" reaches its person step, with the expiry action '
       '"{action:Name}" and a default of accept')
def reaches_person_step(context, job, action):
    """The contract is a person alone; the question's deadline and expiry action are declared by
    the job's policy, which an acceptance question follows, and by n2, which the clock step reads
    them from (steps/questions.py, deadline_passes). Nobody answers: drome has no scheduling agent
    that would, and no step answers it."""
    w = context.world
    of_job(w, job)
    modes = {"take default": "default", "fail the node": "fail", "cancel subgraph": "cancelSubgraph"}
    if action not in modes:
        raise AssertionError(f"the expiry actions are {', '.join(modes)}, not {action!r}")
    questions = {"deadlineSeconds": ac.DEADLINE, "onExpiry": modes[action], "default": "accept"}
    node = w.node_name
    ac.declare(w, person=True)
    w.node_spec(node)["questions"] = dict(questions)
    w.policy_of(job)["questions"] = dict(questions)
    w.reconfigure(channel=w.with_channel, agent=w.agent, expiry=False)
    w.ensure_applied()
    q = w.wait_for("the acceptance question",
                   lambda: (ac.questions_of(ac.decisions(w)) or [None])[0], 45)
    w.qa.setdefault("questions", {})[node] = q
    w.qa["subject"] = node


@then('"{job:Name}" is recorded "abandoned", naming the unanswered question')
def abandoned_naming_question(context, job):
    w = context.world
    of_job(w, job)
    q = w.qa["questions"][w.qa["subject"]]
    w.wait_for(f"{w.job_name} abandoned naming {q}", lambda: ac.abandoned_naming(w, q))
    assert not w.log().kind("discharged"), f"{w.job_name} was discharged on an unanswered question"
    assert (w.job() or {}).get("outcome") != "discharged"


# --- BS-288, BS-289, BS-290: what a failed acceptance does


@given('"{name:Name}" is {kind:Kind} node with the model "{model:Name}"')
def node_with_model(context, name, kind, model):
    """A node on the model, granted no tool; the model is registered if the scenario has not."""
    w = context.world
    of_node(w, name)
    if model not in w.models:
        w.register_model(model)
    w.node = {"kind": kind, "tools": [], "model": model}


@given('"{check:Name}" fails the first result of "{job:Name}" and passes the second')
def fails_first_passes_second(context, check, job):
    """The model's final answers are numbered, so that the second differs from the first; the
    check fails the output holding the first's number and passes any other."""
    w = context.world
    of_job(w, job)
    if check != ACCEPT:
        raise AssertionError(f"the tests script no check but {ACCEPT}, not {check}")
    w.tm_numbered = True
    if w.final_text is None:
        w.final_text = f"result of {w.node_name} {programs.nonce()}"
    first = f"{w.final_text} 1"
    script = (f"if grep -qF {programs.q(first)} /run/drome/output; then "
              'echo "the first result is the one this check fails"; exit 1; fi; '
              'echo "a result this check passes"; exit 0')
    ac.set_check(w, check, script, measured=True)
    w.sealed["first"] = first


def second_attempt_request(w, node):
    """The first request the node's model received once its second attempt had started, as text."""
    log = w.log()
    started = log.attempts_of(node)
    assert len(started) >= 2, f"{node} has {len(started)} attempts, not two"
    attempt = started[1]["attempt"]
    model = w.node_spec(node).get("model") or w.model()
    requests = w.invocations(model)
    unread = [e["n"] for e in requests if "records" not in (e.get("log") or {})]
    assert not unread, f"{model} could not read the job log at requests {unread}"
    mine = [e for e in requests
            if any(r.get("kind") == "attempt-started" and body_of(r).get("attempt") == attempt
                   for r in e["log"]["records"])]
    assert mine, f"{model} received no request once {attempt} had started"
    return attempt, json.dumps(mine[0]["body"], ensure_ascii=False)


@then('the first request of the second attempt of "{node:Name}" names "{check:Name}" and its result')
def second_attempt_names(context, node, check):
    """It names the check with its outcome, and the rejected result by its digest (FS-362; ARCHITECTURE.md,
    "How the judge decides, and what the records and questions name")."""
    w = context.world
    attempt, text = second_attempt_request(w, node)
    assert check in text, f"the first request of {attempt} does not name {check}"
    rejected = ac.first_decision(w)
    digest = rejected.get("result")
    assert digest in text and re.search(r"fail", text), (
        f"the first request of {attempt} names {check} but not both the result it rejected, "
        f"{digest}, and that it failed")


@then('"{check:Name}" has run once on the result of "{job:Name}"')
def check_ran_once(context, check, job):
    """One acceptance decision names it, and one `check` record is its own, when the log holds
    them: the second attempt's result had the digest of the first, which was not checked again."""
    w = context.world
    of_job(w, job)
    log = w.log()
    ran = [d for d in ac.decisions(w, log) if check in ac.checks_of(d)]
    assert len(ran) == 1, f"{len(ran)} acceptance records name {check}, not one: {ran}"
    records = [r for r in log.kind("check") if name_of(r["body"].get("check")) == check]
    assert len(records) <= 1, f"{len(records)} check records name {check}: {records}"


# --- fixes-14: a branch whose output waits on its contract is stopped with its node (BS-704, BS-705)


@given('a job "{job:Name}" with the nodes "{a:Name}" and "{b:Name}" whose result is "{result:Name}"')
def job_with_result_and_branch(context, job, a, b, result):
    """The scenario's job, in place of the j1 every scenario of this area begins with: its result,
    held at the gate until the branch's output waits on its contract (support/acceptance.py)."""
    w = context.world
    if result not in (a, b):
        raise AssertionError(f"{result} is neither {a} nor {b}")
    ac.branch_job(w, job, result, b if result == a else a)


@given('the Check "{check:Name}" of "{node:Name}" runs in its unit until the test releases it')
def check_runs_until_released(context, check, node):
    """The branch's output contract is `check` alone, registered now: a command that runs until the
    test signals its unit's task, and then passes."""
    w = context.world
    b = ac.branch(w)
    if node != b["other"]:
        raise AssertionError(f"{node} is not the branch of {w.job_name}, {b['other']}")
    w.checks[check] = ac.waits_for_release()
    w.check_specs[check] = {}
    w.apply([w.check_manifest(check)])
    w.node_spec(node)["output"] = {"checks": [check], "strength": "executable"}
    b["check"] = check


@then('no unit of a Check of "{node:Name}" runs')
def no_check_unit_runs(context, node):
    """By the time the attempt had to be recorded, and a stopped unit's removal after it, containerd
    holds no running task of a Check's unit of the node; and none starts or runs for CALM seconds
    more (FS-725: a Check then running is stopped, one not started never starts)."""
    w = context.world
    ac.branch(w)
    by = max(cancellation.deadline(w), time.time()) + ac.REMOVAL_GRACE
    done, seen = cancellation.until(w, f"no unit of a Check of {node} running",
                                    lambda: (lambda u: (not u, u))(ac.running_check_units(w, node)), by)
    assert done, (f"a Check of {node} still runs in the units {seen}, {ac.REMOVAL_GRACE:.0f} s after "
                  "the attempt had to be recorded cancelled")
    until = time.time() + ac.CALM
    while time.time() < until:
        units = ac.running_check_units(w, node)
        assert not units, f"a Check of {node} runs in the units {units} after its node was cancelled"
        time.sleep(0.3)


@then('after the test releases the contract of "{node:Name}", "{name:Name}" is still recorded '
      '"{outcome:Name}"')
def still_recorded_after_release(context, node, name, outcome):
    """The held contract let go (support/acceptance.py, release_contract); AFTER_RELEASE seconds
    later the node's last `node` record and view(show='state') still give `outcome`, and the log
    holds no `check` record, no publication and no other state of the node after its attempt was
    recorded cancelled (FS-725, FS-726)."""
    w = context.world
    w.node_spec(name)
    said = ac.release_contract(w, node)
    time.sleep(ac.AFTER_RELEASE)
    log = w.log()
    records = log.kind("node", node=name)
    last = records[-1]["body"] if records else {}
    info = ((w.job() or {}).get("nodes") or {}).get(name) or {}
    problems = []
    if (last.get("state"), info.get("state")) != (outcome, outcome):
        problems.append(f"its last node record gives the state {last.get('state')!r} and "
                        f"view(show='state') {info.get('state')!r}, not {outcome!r}")
    problems += ac.after_cancellation(w, name, cancellation.attempt_of(w, name))
    assert not problems, (f"{ac.AFTER_RELEASE:.0f} s after the contract of {node} was released "
                          f"({said}), of {name}: " + "; ".join(problems))
