# SPDX-License-Identifier: Apache-2.0
"""Requests to the session or the owner (BEHAVIOUR-SPECS.md, 4.8; ARCHITECTURE.md, "drome's API,
from area 4.8"): a node asks with drome's tool `end` and the class `request`, to the session or
the owner; a request is not a failure; one to the session passes to the owner after
`questions.agentSeconds`, one to the owner goes to the owner alone; `requests` and `response`
replace `inbox` and `answer` on every surface; the session responds only to a request offered to
it, as the form asks, and its response is untrusted; the report and the receipt name who
responded; a message is read with its tag. How each surface is reached, and as whom, is in
test/support/requests_to.py.

- **The Background's job** is `j1`, `n1` its node and `n2` to `n4` beside it, all on `tm`, its
  policy naming the owner as its approver; drome is started with no `--notify` (environment.py).
- **A Given that raises a request** applies the job and runs it until the node is blocked on the
  request; a Given's response must be taken; a When's is kept, whatever drome answers, for the
  Then to judge. A response that drome takes is followed until the attempt it starts has sent its
  first request.
- **What other areas define** and 4.8 reuses: "is a derivation node", the escalation pool and the
  block limit (area 1.5); "reads an artifact labelled trusted" (area 2.5); "the first request of
  the next attempt of … carries marker" (area 9.3's BS-416); the Conversation, the joins and the
  jobs of BS-492 (areas 9.1 to 9.4); the description of `response` (area 9.4's wording); the
  skill's headings (area 5.17).
"""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import agora as ag  # noqa: E402
from support import budget as bd  # noqa: E402
from support import clock  # noqa: E402
from support import context as ctx  # noqa: E402
from support import joins as jn  # noqa: E402
from support import programs  # noqa: E402
from support import receipts as rc  # noqa: E402
from support import requests_to as rq  # noqa: E402
from support import skills as sk  # noqa: E402
from support import types  # noqa: E402,F401
from support import unit_memory as um  # noqa: E402
from support import views as vw  # noqa: E402
from support.answerers import SCHEDULING_AGENT  # noqa: E402
from support.records import moment, name_of, written  # noqa: E402
from support.world import BASE_DEADLINE  # noqa: E402

OFFER_WAIT = 30.0   # how long an offer moved by the clock is waited for, at most


def no_problems(problems, what):
    assert not problems, f"{what}: " + "; ".join(problems)


def owner_only(who):
    if who != rq.OWNER:
        raise AssertionError(f"the step is about {rq.OWNER}, not {who}")


def own_end(own):
    if own != "end":
        raise AssertionError(f"the step scripts drome's tool end, not {own}")


def to_of(words):
    """"the session" or "the owner", as a step names whom a request is to."""
    return {"session": rq.SESSION, "owner": rq.OWNER}[words]


# --- the Background


@given('a job "{job:Name}" with the nodes "{a:Name}", "{b:Name}", "{c:Name}" and "{d:Name}" on '
       '"{model:Name}", whose policy names "{who:Name}" as its approver')
def background_job(context, job, a, b, c, d, model, who):
    owner_only(who)
    rq.background_job(context.world, job, [a, b, c, d], model)


@given("drome is started with a scheduling agent")
def with_scheduling_agent(context):
    """Started again over the same state, before the job is admitted, with "sa" as its scheduling
    agent (area 4.2), and still no channel."""
    w = context.world
    if w.agent != SCHEDULING_AGENT:
        w.reconfigure(channel=False, agent=SCHEDULING_AGENT, expiry=w.with_expiry)


# --- raising requests


def raise_and_wait(w, pairs):
    """Each (node, to, expects) raised at once; then until each node is blocked on it."""
    for node, to, expects in pairs:
        rq.raises(w, node, to, expects=expects)
    rq.apply(w)
    for node, to, _ in pairs:
        q = rq.wait_blocked(w, node)
        rq.state(w)["last"] = (node, q)
        rq.state(w).setdefault("to", {})[q] = to


@given('"{node:Name}" raises a request to the session')
def raises_to_session(context, node):
    raise_and_wait(context.world, [(node, rq.SESSION, None)])


@when('"{node:Name}" raises a request to the owner')
def raises_to_owner(context, node):
    raise_and_wait(context.world, [(node, rq.OWNER, None)])


@given('"{node:Name}" raises a request to the session with expects {schema:Json}')
def raises_with_expects(context, node, schema):
    raise_and_wait(context.world, [(node, rq.SESSION, schema)])


@given('"{a:Name}" raises a request to the session and "{b:Name}" a request to the owner')
def two_raise(context, a, b):
    raise_and_wait(context.world, [(a, rq.SESSION, None), (b, rq.OWNER, None)])


@given('"{a:Name}" raises a request to the session, "{b:Name}" a request to the owner, and "{c:Name}", '
       'granted "{tool:Name}" under an approval, proposes a call to it')
def three_raise(context, a, b, c, tool):
    """`c`, an effect agent granted `tool` whose every act waits for an approval: its first response
    calls `tool`, which raises the approval, offered to the owner, a person."""
    w = context.world
    rq.under_approval(w, c, tool)
    raise_and_wait(w, [(a, rq.SESSION, None), (b, rq.OWNER, None)])
    q = rq.wait_blocked(w, c)
    rq.wait_offered(w, q, "person")


@given('"{node:Name}" raises a request to the session, which the session responds to, and then a '
       'second, which the session responds to')
def two_requests_answered(context, node):
    """Three responses of `node`'s model: a request to the session, a second, and a third held
    until the When releases it. The session responds to each of the first two through the MCP
    server, and drome must take both."""
    w = context.world
    rq.raises(w, node, rq.SESSION)
    rq.raises(w, node, rq.SESSION)
    steps = rq.steps_of(w, node)
    steps.append(rq.gated(w, node, rq.end_call(rq.SESSION, f"a third request of {node}")))
    rq.apply(w)
    for _ in range(2):
        q = rq.wait_blocked(w, node)
        rq.state(w)["last"] = (node, q)
        rq.ok(w, rq.respond(w, rq.SESSION, rq.MCP, node, q, rq.response_text(w)))
        rq.wait_next_request(w, node, q)


@when('the attempt of "{node:Name}" raises a third request to the session')
def third_request(context, node):
    w = context.world
    if len(rq.questions_of(w, node)) != 2:
        raise AssertionError(f"{node} raised {len(rq.questions_of(w, node))} requests before this step, "
                             "not two")
    rq.release_gate(w, node)
    rq.state(w)["last"] = (node, rq.wait_blocked(w, node))


# --- BS-477, BS-478: end, and what it cannot carry


@when('"{model:Name}" responds to "{node:Name}" with a call to drome\'s "{own:Name}" tool with class '
      '"{cls:Name}", to "{to:Name}", reason "{m:Name}" and expects {schema:Json}')
def responds_with_end(context, model, node, own, cls, to, m, schema):
    w = context.world
    own_end(own)
    if rq.model_of(w, node) != model:
        raise AssertionError(f"{node} runs on {rq.model_of(w, node)}, not {model}")
    rq.require_built(w, f"{node} cannot call drome_end")
    rq.steps_of(w, node).append(rq.end_call(to, f"I need the path of the file: {w.marker(m)}", schema,
                                            cls))
    rq.apply(w)
    rq.state(w)["last"] = (node, rq.wait_blocked(w, node))


ARGUMENTS = re.compile(r'with class "(?P<cls>[^"]+)"(?:(?P<noto> and no to)|(?:,| and) to "(?P<to>[^"]+)")?'
                       r'(?: and expects "(?P<expects>[^"]*)")?$')


@when('"{model:Name}" responds to "{node:Name}" with a call to drome\'s "{own:Name}" tool {arguments}, '
      'and then a final answer')
def responds_with_bad_end(context, model, node, own, arguments):
    """One response calling drome_end with what `arguments` say, its tool-call id rq.CONCERNS[0], by
    which its result is found; then the final answer. The job runs until the node ends."""
    w = context.world
    own_end(own)
    if rq.model_of(w, node) != model:
        raise AssertionError(f"{node} runs on {rq.model_of(w, node)}, not {model}")
    got = ARGUMENTS.match(arguments)
    if not got:
        raise AssertionError(f"the step cannot read the arguments {arguments!r}")
    expects = got["expects"]
    rq.steps_of(w, node).append(rq.end_call(got["to"], f"a call of {node} drome must answer",
                                            expects, got["cls"], call_id=rq.CONCERNS[0]))
    rq.state(w)["bad end"] = node
    rq.apply(w)
    rq.wait_ended(w, [node])


@then('the attempt of "{node:Name}" ends "{outcome:Name}" with no failure class')
def attempt_ends_no_class(context, node, outcome):
    """The attempt that raised the node's question: its `attempt-ended` record."""
    w = context.world
    q = rq.question_of(w, node)
    attempt = rq.question_record(w, q)["body"].get("attempt")
    ended = [r["body"] for r in w.log().kind("attempt-ended") if r["body"].get("attempt") == attempt]
    if not ended:
        raise AssertionError(f"the attempt {attempt} of {node}, which raised {q}, has not ended")
    e = ended[-1]
    problems = []
    if e.get("outcome") != outcome:
        problems.append(f"it ended {e.get('outcome')!r}, not {outcome}")
    if e.get("class") is not None:
        problems.append(f"it has the failure class {e.get('class')!r}")
    if e.get("request") != q:
        problems.append(f"its request is {e.get('request')!r}, not the question {q}")
    no_problems(problems, f"the attempt {attempt} of {node}")


@then('"{node:Name}" has one open question whose to is "{to:Name}", whose expects is {schema:Json} and '
      'whose needed text holds "{m:Name}"')
def one_open_question(context, node, to, schema, m):
    w = context.world
    info = w.node_info(node)
    open_ = [q.get("question") for q in info.get("questions") or [] if q.get("open")]
    if len(open_) != 1:
        raise AssertionError(f"{node} has the open questions {open_}, not one")
    record = rq.question_record(w, open_[0])
    body = record["body"]
    problems = []
    if body.get("to") != to:
        problems.append(f"its to is {body.get('to')!r}, not {to}")
    if body.get("expects") != schema:
        problems.append(f"its expects is {body.get('expects')!r}, not {schema}")
    if body.get("raisedBy") != "request":
        problems.append(f"it was raised by {body.get('raisedBy')!r}, not request")
    needed = written(w.api, record).get("needed")
    if not isinstance(needed, str) or w.marker(m) not in needed:
        problems.append(f"its needed text, {str(needed)[:300]!r}, does not hold {m}")
    no_problems(problems, f"the question {open_[0]} of {node}")


@then('no request of "{node:Name}" offers a tool "{tool:Name}"')
def no_request_offers_a_tool(context, node, tool):
    w = context.world
    reqs = rq.requests_of(w, node)
    if not reqs:
        raise AssertionError(f"{rq.model_of(w, node)} received no request of {node}")
    bad = [e["n"] for e in reqs if any(name_of(n) == tool for n in rq.tool_names(e.get("body")))]
    assert not bad, f"requests {bad} of {node} offer the tool {tool}"


@then('the call is answered "{code:Name}"')
def call_answered(context, code):
    """The result of the drome_end call is the tool message of the node's next request,
    `{"error": {"code": ...}}`."""
    w = context.world
    node = rq.state(w).get("bad end")
    if not node:
        raise AssertionError("no call of drome_end was scripted before this step")
    reqs = rq.requests_of(w, node)
    asked = [e for e in reqs for tc in e.get("tool_calls") or [] if tc.get("id") == rq.CONCERNS[0]]
    if not asked:
        raise AssertionError(f"{node} was never answered with the call of drome_end: it made "
                             f"{len(reqs)} requests")
    later = [e for e in reqs if e["n"] > asked[0]["n"]]
    if not later:
        raise AssertionError(f"no request of {node} followed its call of drome_end, so drome did not "
                             "answer it as a tool result: the attempt ended at it")
    result = rq.tool_result(later[0], rq.CONCERNS[0])
    assert rq.error_code(result) == code, (
        f"the call of drome_end is answered {json.dumps(result)[:300]}, not the error {code}")


@then('"{node:Name}" raises no question and its attempt ends with its final answer')
def no_question_final(context, node):
    w = context.world
    log = w.log()
    problems = []
    raised = [r["body"].get("question") for r in log.kind("question") if r["body"].get("node") == node]
    if raised:
        problems.append(f"it raised the questions {raised}")
    ids = rq.attempts(w, node)
    if len(ids) != 1:
        problems.append(f"it has the attempts {ids}, not one")
    ended = [r["body"] for r in log.kind("attempt-ended") if r["body"].get("attempt") in ids]
    if not ended or ended[-1].get("outcome") != "success":
        problems.append(f"its attempt ended {[e.get('outcome') for e in ended]}, not success")
    if not [r for r in log.kind("emitted") if r["body"].get("attempt") in ids]:
        problems.append("its attempt handed over no output")
    no_problems(problems, node)


# --- BS-479: a request is not a failure


@then('the attempts the two responses start run on "{model:Name}"')
def response_attempts_on(context, model):
    w = context.world
    node, _ = rq.state(w).get("last") or (w.node_name, None)
    started = rq.response_attempts(w, node)
    if len(started) < 2:
        raise AssertionError(f"the responses started {len(started)} attempts of {node}: "
                             f"{[a.get('attempt') for a in started]}")
    bad = [(a.get("attempt"), name_of(a.get("model"))) for a in started[:2] if name_of(a.get("model")) != model]
    assert not bad, f"the attempts the responses started run on {bad}, not {model}"


@then('no attempt of "{node:Name}" has a failure class')
def no_failure_class(context, node):
    w = context.world
    ids = rq.attempts(w, node)
    bad = [(r["body"].get("attempt"), r["body"].get("class")) for r in w.log().kind("attempt-ended")
           if r["body"].get("attempt") in ids and r["body"].get("class") is not None]
    assert not bad, f"attempts of {node} ended with a failure class: {bad}"


def only_offer_when_raised(w, q, to):
    log = w.log()
    found = rq.offers(log, q)
    tos = [r["body"].get("to") for r in found]
    problems = []
    if tos != [to]:
        problems.append(f"its offers are to {tos}, not to {to} alone")
    else:
        raised, offered = rq.question_record(w, q, log), found[0]
        if moment(offered["at"]) != moment(raised["at"]):
            problems.append(f"it was offered at {offered['at']}, and raised at {raised['at']}")
    no_problems(problems, f"the question {q}")


@then('the third request\'s only offer is to "{to:Name}", made when it is raised')
def third_offer(context, to):
    w = context.world
    node, _ = rq.state(w).get("last") or (w.node_name, None)
    qs = rq.questions_of(w, node)
    if len(qs) < 3:
        raise AssertionError(f"{node} raised {len(qs)} requests, not three")
    only_offer_when_raised(w, qs[2], to)


@then('the question\'s only offer is to "{to:Name}", made when it is raised')
def question_offer(context, to):
    w = context.world
    _, q = rq.state(w).get("last") or (None, None)
    if not q:
        raise AssertionError("no request was raised before this step")
    only_offer_when_raised(w, q, to)


@then('the report of "{job:Name}" lists the three requests among its questions, each with to '
      '"{to:Name}"')
def report_lists_three(context, job, to):
    w = context.world
    rq.of_job(w, job)
    node, _ = rq.state(w).get("last") or (w.node_name, None)
    qs = rq.questions_of(w, node)
    listed = rq.report_questions(w, rq.report(w))
    problems = []
    for q in qs[:3]:
        if q not in listed:
            problems.append(f"it does not list {q}")
        elif listed[q].get("to") != to:
            problems.append(f"it lists {q} with to {listed[q].get('to')!r}")
    if len(qs) < 3:
        problems.append(f"{node} raised {len(qs)} requests, not three")
    no_problems(problems, f"the report of {job}")


# --- BS-480, BS-481: who is offered a request


@given('the policy of "{job:Name}" sets questions.agentSeconds to {n:d}')
def agent_seconds(context, job, n):
    """SCHEMA.yaml's `questions` requires a deadline and an expiry action: the base policy's, which
    drome is started with (World.base_flags), so that only `agentSeconds` differs."""
    w = context.world
    rq.of_job(w, job)
    questions = w.policy_of(job).setdefault("questions", {})
    questions.setdefault("deadlineSeconds", BASE_DEADLINE)
    questions.setdefault("onExpiry", "fail")
    questions["agentSeconds"] = n


@given('"{node:Name}" declares a resolver')
def declares_resolver(context, node):
    """A resolver on tm, which would answer whatever it is asked, told apart by its instructions."""
    w = context.world
    rq.node_spec(w, node)["resolver"] = {"instructions": rq.RESOLVER_TEXT}
    w.routes["resolver"] = {"match": rq.RESOLVER_TEXT, "final": "The path is src/main.rs."}


def read_as(w, who, as_):
    """The session's read is the MCP tool `requests` with `as` `session`; the owner's, the client's
    requests(as_="owner") ("For the test session")."""
    if who == rq.SESSION:
        return rq.items(w, rq.read(w, rq.MCP, as_), f"the read of the requests as {as_}")
    owner_only(who)
    return rq.items(w, rq.read(w, rq.LIB, as_), f"the read of the requests as {as_}")


def its_entry(w, found, to, who, as_):
    _, q = rq.state(w).get("last") or (None, None)
    if not q:
        raise AssertionError("no request was raised before this step")
    mine = rq.entries_of(found, q)
    assert len(mine) == 1 and mine[0].get("to") == to, (
        f"{rq.not_built(w)}the read of {who} as {as_} gives the entries (question, to) "
        f"{rq.described(found)}, not one of {q} offered to {to}")


@given('the session reads the requests as the session, which hold its entry offered to "{to:Name}"')
@then('the session reads the requests as the session, which hold its entry offered to "{to:Name}"')
def session_reads_entry(context, to):
    w = context.world
    its_entry(w, read_as(w, rq.SESSION, "session"), to, rq.SESSION, "session")


@given('the session reads the requests as the session, which hold no entry')
@then('the session reads the requests as the session, which hold no entry')
def session_reads_none(context):
    w = context.world
    found = read_as(w, rq.SESSION, "session")
    assert not found, f"the read of the session as the session gives the entries (question, to) {rq.described(found)}"


@given('"{who:Name}" reads the requests as the owner, which hold its entry offered to "{to:Name}"')
@then('"{who:Name}" reads the requests as the owner, which hold its entry offered to "{to:Name}"')
def owner_reads_entry(context, who, to):
    w = context.world
    its_entry(w, read_as(w, who, "owner"), to, who, "owner")


@given('"{who:Name}" reads the requests as the owner, which hold no entry')
@then('"{who:Name}" reads the requests as the owner, which hold no entry')
def owner_reads_none(context, who):
    w = context.world
    found = read_as(w, who, "owner")
    assert not found, f"the read of {who} as the owner gives the entries (question, to) {rq.described(found)}"


@when("the test clock moves {n:d} seconds")
def clock_moves(context, n):
    """The durable clock moved on; then until each request offered to the session is offered to
    the owner, which drome checks at once after set_clock ("The route"); one that is not is left
    to the Then steps."""
    w = context.world
    clock.advance(w, n)
    pending = [q for q, to in (rq.state(w).get("to") or {}).items() if to == rq.SESSION]
    deadline = time.time() + OFFER_WAIT
    while pending and time.time() < deadline:
        log = w.log()
        pending = [q for q in pending
                   if not any(r["body"].get("to") == rq.OWNER for r in rq.offers(log, q))]
        time.sleep(0.25)


@then('the offers of the question are to "{a:Name}", then to "{b:Name}"')
def offers_in_order(context, a, b):
    w = context.world
    _, q = rq.state(w).get("last") or (None, None)
    if not q:
        raise AssertionError("no request was raised before this step")
    tos = [r["body"].get("to") for r in rq.offers(w.log(), q)]
    assert tos == [a, b], f"the offers of {q} are to {tos}, not to {a}, then to {b}"


def resolver_problems(w, node):
    log = w.log()
    qs = set(rq.questions_of(w, node))
    problems = [f"the resolver's attempt {r['body'].get('attempt')} for {r['body'].get('resolves')}"
                for r in log.kind("attempt-started") if r["body"].get("resolves") in qs]
    problems += [f"an offer of {r['body'].get('question')} to the resolver"
                 for r in log.kind("offered") if r["body"].get("question") in qs
                 and r["body"].get("to") == "resolver"]
    return problems


@then('no attempt of the resolver of "{node:Name}" is recorded')
def no_resolver_attempt(context, node):
    w = context.world
    no_problems(resolver_problems(w, node), f"the log of {w.job_name} records")


@then('no attempt of the resolver of "{node:Name}" and no offer to the scheduling agent is recorded')
def no_resolver_nor_agent(context, node):
    w = context.world
    qs = set(rq.questions_of(w, node))
    problems = resolver_problems(w, node)
    problems += [f"an offer of {r['body'].get('question')} to the scheduling agent"
                 for r in w.log().kind("offered") if r["body"].get("question") in qs
                 and r["body"].get("to") == "scheduler"]
    no_problems(problems, f"the log of {w.job_name} records")


# --- BS-482, BS-483: requests, and what is no more


SURFACE_NAMES = {"the API": rq.API, "the CLI": rq.CLI, "the MCP server": rq.MCP,
                 "the Python client": rq.LIB}


@when('"{who:Name}" reads the requests through {surface} as the session, as the owner, and naming no one')
def reads_three_ways(context, who, surface):
    w = context.world
    owner_only(who)
    if surface not in SURFACE_NAMES:
        raise AssertionError(f"the requests are read through {sorted(SURFACE_NAMES)}, not {surface}")
    rq.state(w)["read through"] = SURFACE_NAMES[surface]
    for as_ in ("session", "owner", None):
        rq.read(w, SURFACE_NAMES[surface], as_)


def the_read(w, as_):
    surface = rq.state(w).get("read through")
    got = (rq.state(w)["reads"].get(surface) or {}).get(as_) if surface else None
    if got is None:
        raise AssertionError("the requests were not read three ways before this step")
    return rq.items(w, got, f"the read of the requests through {surface} as {as_}")


def holds_alone(w, as_, node, to):
    found = the_read(w, as_)
    q = rq.question_of(w, node)
    assert [(e.get("question"), e.get("to")) for e in found] == [(q, to)], (
        f"{rq.not_built(w)}the read as {as_ or 'no one'} gives the entries (question, to) "
        f"{rq.described(found)}, not that of {node}, {q}, alone, with to {to}")


@then('the read as the session holds the entry of "{node:Name}" alone, with to "{to:Name}"')
def read_as_session(context, node, to):
    holds_alone(context.world, "session", node, to)


@then('the read as the owner holds the entry of "{node:Name}" alone, with to "{to:Name}"')
def read_as_owner(context, node, to):
    holds_alone(context.world, "owner", node, to)


@then("the read naming no one holds both entries")
def read_naming_none(context):
    w = context.world
    found = the_read(w, None)
    want = sorted(q for qs in rq.state(w)["questions"].values() for q in qs)
    got = sorted(e.get("question") for e in found)
    assert got == want, f"the read naming no one gives the entries (question, to) {rq.described(found)}, not those of {want}"


@given('"{node:Name}" calls drome\'s "{own:Name}" tool with class "{cls:Name}", and its question is '
       'offered to "{who:Name}"')
def calls_end_offered(context, node, own, cls, who):
    """Its model answers its first request with a call to drome_end, class `cls`; with no resolver
    and no scheduling agent, the question goes to a person, the owner, whom the policy names."""
    w = context.world
    own_end(own)
    owner_only(who)
    rq.require_built(w, f"{node} cannot call drome_end")
    rq.steps_of(w, node).append(rq.end_call(None, f"Which repository, {node}?", cls=cls))
    rq.apply(w)
    q = rq.wait_blocked(w, node)
    rq.state(w)["last"] = (node, q)
    rq.wait_offered(w, q, "person")


@when('"{who:Name}" requests "{request}", and posts to the "{route:Name}" route of the question of '
      '"{node:Name}" with marker "{m:Name}"')
def old_routes(context, who, request, route, node, m):
    """Both raw requests on drome's socket, as the owner: `request`, then a POST to the question's
    `route`, the body `{route: text}` as the old route took it."""
    w = context.world
    owner_only(who)
    method, _, path = request.partition(" ")
    q = rq.question_of(w, node)
    first = rq.raw(w, method, path)
    second = rq.raw(w, "POST", f"/v0/jobs/{w.job_id}/questions/{q}/{route}",
                    {route: rq.response_text(w, m)})
    rq.state(w)["old routes"] = [(request, first), (f"POST …/{route}", second)]


@then("both are answered {status:d}")
def both_answered(context, status):
    w = context.world
    got = rq.state(w).get("old routes")
    if not got:
        raise AssertionError("no old route was requested before this step")
    bad = [f"{what} is answered {a!r}" for what, a in got if a.status != status]
    no_problems(bad, f"not {status}")


@then('the question of "{node:Name}" stays open')
def question_stays_open(context, node):
    w = context.world
    q = rq.question_of(w, node)
    no_problems(open_problems(w, q), f"the question {q} of {node}")


def open_problems(w, q):
    problems = []
    if rq.answers_to(w.log(), q):
        problems.append("it has an answer record")
    node = rq.question_record(w, q)["body"].get("node")
    listed = [x for x in w.node_info(node).get("questions") or [] if x.get("question") == q]
    if not listed or not listed[0].get("open"):
        problems.append(f"view(show='state') does not give it open: {listed}")
    return problems


@then('the tools of "drome mcp" name neither "{a:Name}" nor "{b:Name}"')
def tools_name_neither(context, a, b):
    w = context.world
    tools = sorted(jn.mcp_tools(w))
    bad = [t for t in (a, b) if t in tools]
    assert not bad, f"{rq.not_built(w)}drome mcp offers the tools {bad}: it offers {tools}"


@then('the usage of the CLI names neither "{a:Name}" nor "{b:Name}"')
def usage_names_neither(context, a, b):
    w = context.world
    text = sk.usage(w)
    commands = vw.usage_commands(text)
    bad = [c for c in (a, b) if c in commands]
    assert not bad, f"{rq.not_built(w)}the CLI's usage names the commands {bad}: {sorted(commands)}"


# --- responding


SURFACES_AS = {"the API": (rq.API, None), "the CLI": (rq.CLI, None), "the Python client": (rq.LIB, None),
               "the MCP server as the owner": (rq.MCP, rq.OWNER)}


def respond_and_follow(w, who, surface, node, q, text, note=None, as_=None):
    """The response; when drome takes it, until the attempt it starts has sent its first request."""
    entry = rq.respond(w, who, surface, node, q, text, note, as_)
    if not entry["got"]["refused"]:
        rq.wait_next_request(w, node, q)
    return entry


@when('"{who:Name}" responds to the question of "{node:Name}" through {surface} with marker "{m:Name}" '
      'and the note "{note:Name}"')
def responds_through(context, who, node, surface, m, note):
    w = context.world
    owner_only(who)
    if surface not in SURFACES_AS:
        raise AssertionError(f"the owner responds through {sorted(SURFACES_AS)}, not {surface}")
    through, as_ = SURFACES_AS[surface]
    respond_and_follow(w, rq.OWNER, through, node, rq.question_of(w, node), rq.response_text(w, m), note, as_)


def recorded(w):
    """The answer record of the last response's question, which must be there."""
    entry = rq.last_response(w)
    record = rq.answer_of(w, entry["question"])
    if record is None:
        got = entry["got"]
        raise AssertionError(f"{rq.not_built(w)}the question {entry['question']} has no answer record: "
                             f"{got['surface']} answered the response "
                             f"{'as a refusal ' if got['refused'] else ''}{got.get('status') or ''} "
                             f"{json.dumps(got['answer'])[:300]}")
    return entry, record


@then('the response is recorded as the owner\'s, with the note "{note:Name}" and the surface "{s:Name}"')
def recorded_as_owner(context, note, s):
    w = context.world
    entry, record = recorded(w)
    by = record["body"].get("by") or {}
    problems = []
    if (by.get("kind"), by.get("identity")) != ("person", w.me()):
        problems.append(f"it is by {by}, not the person {w.me()}")
    held = written(w.api, record).get("note")
    if held != note:
        problems.append(f"its note is {held!r}, not {note!r}")
    if rq.surface_of(record) != s:
        problems.append(f"its surface is {rq.surface_of(record)!r}, not {s}")
    no_problems(problems, f"the answer to {entry['question']}")


@then('the response is recorded with by kind "{kind:Name}" and the surface "{s:Name}"')
def recorded_by_kind(context, kind, s):
    w = context.world
    entry, record = recorded(w)
    by = record["body"].get("by") or {}
    problems = []
    if (by.get("kind"), by.get("identity")) != (kind, w.me()):
        problems.append(f"it is by {by}, not {kind} with the identity {w.me()}")
    if rq.surface_of(record) != s:
        problems.append(f"its surface is {rq.surface_of(record)!r}, not {s}")
    no_problems(problems, f"the answer to {entry['question']}")


def request_of(w, node):
    return rq.question_of(w, node)


@when('the session responds to the approval of "{node:Name}" through the MCP server ')
def session_responds_approval(context, node):
    w = context.world
    rq.respond(w, rq.SESSION, rq.MCP, node, rq.question_of(w, node), "allow")


@when('the session responds to the request of "{node:Name}" through the MCP server ')
def session_responds(context, node):
    w = context.world
    respond_and_follow(w, rq.SESSION, rq.MCP, node, request_of(w, node), rq.response_text(w))


@when('the session responds to the request of "{node:Name}" through the MCP server as "{as_:Name}"')
def session_responds_as(context, node, as_):
    w = context.world
    respond_and_follow(w, rq.SESSION, rq.MCP, node, request_of(w, node), rq.response_text(w), as_=as_)


@when('the session responds to the request of "{node:Name}" with marker "{m:Name}" through the MCP '
      'server ')
def session_responds_marker(context, node, m):
    w = context.world
    respond_and_follow(w, rq.SESSION, rq.MCP, node, request_of(w, node), rq.response_text(w, m))


@when('"{who:Name}" responds to the request of "{node:Name}" with marker "{m:Name}" through the MCP '
      'server as the owner')
def owner_responds_marker(context, who, node, m):
    w = context.world
    owner_only(who)
    respond_and_follow(w, rq.OWNER, rq.MCP, node, request_of(w, node), rq.response_text(w, m),
                       as_=rq.OWNER)


@then('the response is refused "{code:Name}"')
def response_refused(context, code):
    w = context.world
    entry = rq.last_response(w)
    got = entry["got"]
    assert rq.refused_with(got, code), (
        f"{rq.not_built(w)}the response of {entry['who']} to {entry['question']} through "
        f"{entry['surface']} was answered {'as a refusal' if got['refused'] else 'as a success'} "
        f"{got.get('status') or ''} {json.dumps(got['answer'])[:300]}; the scenario expects it "
        f"refused {code}")


@then("that question stays open, and no response is recorded")
def stays_open_nothing_recorded(context):
    w = context.world
    q = rq.last_response(w)["question"]
    no_problems(open_problems(w, q), f"the question {q}")


@then('the response is refused "{code:Name}", and the question stays open')
def refused_and_open(context, code):
    response_refused(context, code)
    stays_open_nothing_recorded(context)


# --- BS-487: a response meets its request's form


@when('the session responds to the request of "{node:Name}" with "{text}"')
def session_responds_text(context, node, text):
    """Area 4.8's response, followed to the attempt it starts; in a scenario of area 7.13, the
    response to the question about the node's memory, which starts no attempt
    (support/unit_memory.py)."""
    w = context.world
    if um.asked(w, node):
        um.respond(w, node, text)
        return
    respond_and_follow(w, rq.SESSION, rq.MCP, node, request_of(w, node), text)


@when('the session responds to the request of "{node:Name}" with {doc:Json}')
def session_responds_json(context, node, doc):
    w = context.world
    respond_and_follow(w, rq.SESSION, rq.MCP, node, request_of(w, node), json.dumps(doc))


@when('the session responds to the request of "{node:Name}" with a JSON object holding "{key:Name}", '
      '{k:d} KiB longer than the spill limit')
def session_responds_long(context, node, key, k):
    """The spill limit is `default`'s Project policy's, as in area 9.3 ("For the test session"):
    declared here, ag.SPILL's, since a person's text has no limit when no policy declares one.
    The response, `{key: <text>}`, is that limit and `k` KiB long in UTF-8 bytes."""
    w = context.world
    ag.project_spill(w, ag.DEFAULT)
    limit = ag.SPILL["limitBytes"]
    size = limit + 1024 * k
    shell = json.dumps({key: ""})
    text = json.dumps({key: ctx.filler(f"path {programs.nonce()} ", size - len(shell.encode()))})
    if len(text.encode()) != size:
        raise AssertionError(f"the response is {len(text.encode())} bytes, not {size}")
    respond_and_follow(w, rq.SESSION, rq.MCP, node, request_of(w, node), text)


@then('the first request of the next attempt of "{node:Name}" carries "{text}"')
def next_attempt_carries_text(context, node, text):
    w = context.world
    q = rq.last_response(w)["question"]
    a = rq.next_attempt(w, node, q)
    first = rq.first_request_of(w, node, a) if a else None
    if first is None:
        raise AssertionError(f"{rq.not_built(w)}{rq.model_of(w, node)} received no request of an attempt "
                             f"of {node} after {q}: the log records the attempts {rq.attempts(w, node)}")
    assert text.encode() in ctx.raw(first), (
        f"request {first.get('n')}, the first of the attempt of {node} after {q}, does not carry {text!r}")


# --- BS-488, BS-489: labels, the report and the receipt


def responds_then_ends(w, who, node, n2, as_=None):
    if n2 != node:
        raise AssertionError(f"the step names {node} and then {n2}")
    respond_and_follow(w, who, rq.MCP, node, request_of(w, node), rq.response_text(w), as_=as_)
    rq.wait_ended(w, [node])


@when('the session responds to the request of "{node:Name}" through the MCP server , and the next '
      'attempt of "{n2:Name}" gives a final answer')
def session_responds_final(context, node, n2):
    responds_then_ends(context.world, rq.SESSION, node, n2)


@when('"{who:Name}" responds to the request of "{node:Name}" through the MCP server as the owner, and '
      'the next attempt of "{n2:Name}" gives a final answer')
def owner_responds_final(context, who, node, n2):
    owner_only(who)
    responds_then_ends(context.world, rq.OWNER, node, n2, as_=rq.OWNER)


@then('the output of "{node:Name}" is labelled "{label:Name}"')
def output_labelled(context, node, label):
    w = context.world
    found = [r["body"] for r in w.log().kind("publication") if r["body"].get("node") == node]
    if not found:
        raise AssertionError(f"{rq.not_built(w)}the log of {w.job_name} holds no publication of {node}")
    # From fixes-13 a publication carries its own labels (FS-156, issue #278); one that carries
    # none, as before, is read by its digest.
    got = found[-1].get("labels")
    if not (isinstance(got, dict) and "confidentiality" in got):
        got = w.api.labels(found[-1].get("artifact"))
    if not isinstance(got, dict):
        raise AssertionError(f"labels() of the output of {node} answered {got!r}, not the three dimensions")
    assert got.get("integrity") == label, (
        f"the output of {node} is labelled {got.get('integrity')!r}, not {label}: {got}")


@when('the session responds to the request of "{node:Name}" through the MCP server, and the next attempt '
      'of "{n2:Name}" gives the result, which is accepted')
def session_responds_result(context, node, n2):
    """The attempt the response starts hands over the job's result; until the job's contract has
    decided (environment.py does not hold the decision of BS-489)."""
    w = context.world
    responds_then_ends(w, rq.SESSION, node, n2)
    try:
        w.wait_for(f"the outcome of {w.job_name}",
                   lambda: [k for k in ("discharged", "abandoned", "failed") if w.log().kind(k)])
    except AssertionError:
        pass  # the Then steps say what is missing


def responded(entry, to, by, s):
    problems = []
    if entry.get("to") != to:
        problems.append(f"its to is {entry.get('to')!r}, not {to}")
    if rq.responded_by(entry) != (by, s):
        problems.append(f"it was responded by {entry.get('respondedBy')!r}, not {by} through {s}")
    return problems


@then('the report of "{job:Name}" lists the request with to "{to:Name}", responded by "{by:Name}" through '
      '"{s:Name}"')
def report_lists_request(context, job, to, by, s):
    w = context.world
    rq.of_job(w, job)
    _, q = rq.state(w).get("last") or (None, None)
    listed = rq.report_questions(w, rq.report(w))
    if q not in listed:
        raise AssertionError(f"the report of {job} does not list {q}: it lists {sorted(listed)}")
    no_problems(responded(listed[q], to, by, s), f"the report of {job} lists {q}, but")


@then('the receipt of the result lists the request of "{node:Name}" with to "{to:Name}", responded by '
      '"{by:Name}" through "{s:Name}"')
def receipt_lists_request(context, node, to, by, s):
    w = context.world
    q = rq.question_of(w, node)
    digest = rc.delivered(w).get("artifact")
    if not digest:
        raise AssertionError(f"{w.job_name} delivered no result: {rc.delivered(w)}")
    receipt = rc.receipt_of(w, digest)
    found = receipt.get("requests")
    if not isinstance(found, list):
        raise AssertionError(f"{rq.not_built(w)}the receipt of the result lists no requests: {sorted(receipt)}")
    mine = [r for r in found if isinstance(r, dict) and r.get("question") == q]
    if len(mine) != 1:
        raise AssertionError(f"the receipt lists the requests {found}, not {q} once")
    problems = responded(mine[0], to, by, s)
    if mine[0].get("node") != node:
        problems.append(f"its node is {mine[0].get('node')!r}, not {node}")
    no_problems(problems, f"the receipt lists {q}, but")


@then('the spend of "{job:Name}" equals that of its model calls')
def spend_of_model_calls(context, job):
    """The report's cost, in US dollars and tokens, is the sum over the settlements of the job's
    model calls, and so is the sum over all its settlements: a response settles nothing and adds
    nothing (FS-527)."""
    w = context.world
    rq.of_job(w, job)
    log = w.log()
    models = rq.model_settlements(log)
    every = log.kind("settlement")
    usd = sum(bd.spend_of(r) for r in models)
    tokens_in = sum(r["body"].get("tokensIn") or 0 for r in models)
    tokens_out = sum(r["body"].get("tokensOut") or 0 for r in models)
    cost = rq.report(w).get("cost")
    problems = []
    if not isinstance(cost, dict):
        problems.append(f"the report has no cost: {cost!r}")
    else:
        if abs((cost.get("usd") or 0) - usd) > rc.EPS:
            problems.append(f"the report's cost is {cost.get('usd')} US dollars; its model calls cost {usd}")
        if (cost.get("tokensIn"), cost.get("tokensOut")) != (tokens_in, tokens_out):
            problems.append(f"the report's cost is in {cost.get('tokensIn')}, out {cost.get('tokensOut')} "
                            f"tokens; its model calls in {tokens_in}, out {tokens_out}")
    if abs(sum(bd.spend_of(r) for r in every) - usd) > rc.EPS:
        problems.append(f"its settlements cost {sum(bd.spend_of(r) for r in every)}, more than its model "
                        f"calls, {usd}")
    no_problems(problems, f"the spend of {job}")


# --- BS-492: a message is read with its tag


@when('"{a:Name}" posts a message holding marker "{ma:Name}" to "{ca:Name}", "{b:Name}" posts a message '
      'holding marker "{mb:Name}" to "{cb:Name}", "{who:Name}" posts a message holding marker "{mo:Name}" '
      'to "{co:Name}" through the API, and the session posts a message holding marker "{ms:Name}" to '
      '"{cs:Name}" through the MCP server')
def four_post(context, a, ma, ca, b, mb, cb, who, mo, co, ms, cs):
    """The members post through drome_post, their jobs running until both posts are recorded; then
    the owner posts through the API and the session through the MCP server; then until every
    member has ended."""
    w = context.world
    owner_only(who)
    if len({ca, cb, co, cs}) != 1:
        raise AssertionError(f"the four posts are to one conversation, not to {ca}, {cb}, {co} and {cs}")
    ag.ensure_model(w)
    ag.of_node(w, a)["steps"] = [ag.post(ca, jn.text(w, ma))]
    ag.of_node(w, b)["steps"] = [ag.post(cb, jn.text(w, mb))]
    ag.script(w)
    jobs = sorted({ag.job_name_of(w, n) for n in (a, b)})
    ag.submit_jobs(w, [j for j in ag.state(w)["jobs"] if not ag.state(w)["jobs"][j]["job"]])
    for job in jobs:
        n = [ag.job_name_of(w, x) for x in (a, b)].count(job)
        ag.wait_posted(w, job, n, f"the posts of {a} and {b} recorded")
    jn.posted(w, rq.OWNER, co, jn.text(w, mo), jn.API)
    jn.posted(w, rq.SESSION, cs, jn.text(w, ms), jn.MCP)
    ag.ended(w, ag.all_nodes(w))


def messages_through(w, surface, c):
    if surface == "the API":
        got = rq.from_raw(w, rq.raw(w, "GET", f"/v0/conversations/{c}/messages?after=0"),
                          f"GET /v0/conversations/{c}/messages")
    elif surface == "the Python client":
        got = rq.client(w, "messages", c)
    elif surface == "the CLI":
        got = rq.cli(w, "messages", c)
    elif surface == "the MCP server":
        got = rq.mcp(w, "messages", {"conversation": c})
    else:
        raise AssertionError(f"the messages are read through the API, the Python client, the CLI or the "
                             f"MCP server, not {surface}")
    if got["refused"]:
        raise AssertionError(f"{surface} refused the read of {c}: {got['answer']!r}")
    msgs = got["answer"].get("messages") if isinstance(got["answer"], dict) else None
    if not isinstance(msgs, list):
        raise AssertionError(f"{surface} answered the read of {c} with {got['answer']!r}, not "
                             "{\"messages\": [...]}")
    return msgs


@then('the messages of "{c:Name}", read through {surface}, give the message holding "{m1:Name}" the tag '
      '"{t1:Name}", "{m2:Name}" the tag "{t2:Name}", "{m3:Name}" the tag "{t3:Name}" and "{m4:Name}" the '
      'tag "{t4:Name}"')
def messages_give_tags(context, c, surface, m1, t1, m2, t2, m3, t3, m4, t4):
    w = context.world
    msgs = messages_through(w, surface, c)
    problems = []
    for m, t in ((m1, t1), (m2, t2), (m3, t3), (m4, t4)):
        found = jn.holding(w, msgs, m)
        if len(found) != 1:
            problems.append(f"{len(found)} messages hold {m}")
        elif found[0].get("tag") != t:
            problems.append(f"the message holding {m} has the tag {found[0].get('tag')!r}, not {t!r}")
    no_problems(problems, f"{rq.not_built(w)}the messages of {c} read through {surface}")
