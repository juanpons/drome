# SPDX-License-Identifier: Apache-2.0
"""The fuse as a cascade: deterministic checks first, a judge on what survives, rounds when nothing
does (BEHAVIOUR-SPECS.md, 3.2; ARCHITECTURE.md, "drome's API, from area 3.2").

The Background fans out "w1", an agent on tm of width 3, each branch handing over a candidate of
its own, and fuses it with "f1", which declares the Check "chk-schema" and the judge "tj". How
the Checks decide, how tj ranks, and how what drome decided is read are in support/cascade.py.

- **"the first", "the second", "the third" candidate or attempt** are those of branches 1, 2
  and 3: the branches are let go in that order when a scenario times them (BS-126), and a Check
  that passes some candidates passes the first branches' (BS-121, BS-122).
- **A job rejected for its fuse** is rejected naming the fuse and what is wrong with it, as the
  admission table of area 3.2 says (World.refusal_names).
- **The test clock** is the seam `set_clock(advance=…)`, test build only (ARCHITECTURE.md, "The
  clock").
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import cascade as cs  # noqa: E402
from support import context as ctx  # noqa: E402
from support import contracts as ct  # noqa: E402
from support import erasure as er  # noqa: E402
from support import fanout, types  # noqa: E402,F401
from support import waits  # noqa: E402
from support.records import name_of, sha256  # noqa: E402

READS = "probe-reads"      # the reads tool a branch calls to put a marker in its history
PRIVATE = "probe-private"  # a reads tool whose results are private to the scenario's principal
# The ranking tj gives unless a scenario says otherwise: the order presented.
IN_ORDER = [["c1"], ["c2"], ["c3"]]
# BS-123's: not the order presented, so that the candidate emitted is the judge's choice.
RANKED = [["c3"], ["c1"], ["c2"]]
# BS-130's ranking of no candidate it was given: labels past the three presented.
NONE_GIVEN = [["c4"], ["c5"]]
TIMEOUT = 3                # tj's timeoutSeconds when it times out, well under tm's silence
RUN_WAIT = 120.0           # the longest one run of the fuse is waited for (BS-124)


def fuse_spec(node, judge=cs.JUDGE):
    """A fuse of `node`: an agent, since the schema requires a model or a program of every node;
    drome records its model and runs its judge (ARCHITECTURE.md, "The judge")."""
    return {"graphRole": "fuse", "fuse": {"of": node, "mode": "select", "judge": judge},
            "model": judge, "tools": []}


def fan_of(w, fuse):
    return fanout.fan(w, cs.fused_node(w, fuse))


def one_output(w, fuse, log=None):
    out, pub = cs.output(w, fuse, log)
    if not out:
        raise AssertionError(f"the publication of {fuse} names no artifact: {pub['body']}")
    return out, pub


# --- the Background


@given('a job "{job:Name}" with the node "{node:Name}" of width {n:d} and its fuse "{fuse:Name}"')
def job_with_width_and_fuse(context, job, node, n, fuse):
    w = context.world
    w.job_name, w.node_name = job, node
    w.node = {"tools": [], "width": n}
    w.extra_nodes[fuse] = fuse_spec(node)
    w.result = fuse


@given('"{fuse:Name}" declares the check "{check:Name}", validated for {n:d} candidates, and the '
       'judge "{judge:Name}"')
def declares_check_and_judge(context, fuse, check, n, judge):
    """The Check passes every candidate unless a scenario says otherwise; tj ranks the survivors
    in the order presented."""
    w = context.world
    if judge not in w.models:
        raise AssertionError(f"{judge} is not a registered test model")
    cs.set_check(w, check, cs.PASS_ALL)
    w.check_specs[check] = dict(cs.MEASURED, validatedCandidates=n)
    spec = cs.fuse_of(w, fuse)
    spec.update(checks=[check], judge=judge)
    w.extra_nodes[fuse]["model"] = judge
    cs.judge_ranks(w, IN_ORDER)


@given('each attempt of "{node:Name}" publishes a candidate with its own marker')
def candidates_with_markers(context, node):
    cs.own_candidates(context.world, node)


# --- what the branches do


@given('the working history of each attempt of "{node:Name}" holds its own history marker')
def history_markers(context, node):
    """Each branch's first response calls the reads tool with its own history marker, so that
    its next request carries it, in the call and in its result; then it hands over its
    candidate."""
    w = context.world
    f = fanout.fan(w, node)
    if READS not in w.classes:
        w.add_tool(READS, "reads")
    spec = w.node_spec(node)
    spec["tools"] = list(dict.fromkeys([*(spec.get("tools") or []), READS]))
    for k in range(1, f.width + 1):
        f.routes.setdefault(k, {"final": cs.candidate_text(w, node, k)})["steps"] = [
            {"call": {"name": READS, "arguments": {"note": w.marker(f"H-{node}-{k}")}}}]
    w.cascade["history"] = {k: w.marker(f"H-{node}-{k}") for k in range(1, f.width + 1)}


@given('{a:d} candidate is private to "{principal:Name}" and {b:d} are public')
def one_private(context, a, principal, b):
    """The first `a` branches call a reads tool whose results are private to the principal before
    they hand over; the others read nothing. tj ranks a public candidate first, so that the
    fuse's output is private only for what it read, not for what it emits (FS-191)."""
    w = context.world
    f = fan_of(w, w.result)
    if a + b != f.width:
        raise AssertionError(f"{f.node} has {f.width} branches, and the scenario labels {a + b}")
    w.add_tool(PRIVATE, "reads", {"source": {"confidentiality": {"level": "private",
                                                                 "principal": principal},
                                             "use": [], "integrity": "trusted"}})
    spec = w.node_spec(f.node)
    spec["tools"] = list(dict.fromkeys([*(spec.get("tools") or []), PRIVATE]))
    for k in range(1, a + 1):
        f.routes.setdefault(k, {"final": cs.candidate_text(w, f.node, k)})["steps"] = [
            {"call": {"name": PRIVATE, "arguments": {"q": k}}}]
    public = a + 1
    cs.judge_ranks_later(w, lambda log: [[cs.of_branch(w, f.node, public, log)]] + IN_ORDER)


@given('the candidates of "{node:Name}" are published at {a:d}, {b:d} and {c:d} seconds')
def published_on_time(context, node, a, b, c):
    w = context.world
    cs.on_time(w, node, w.result, [a, b, c])


# --- the Checks


def check_name(w, check):
    if check not in w.checks:
        raise AssertionError(f"the scenario declared no Check {check}")


@given('"{check:Name}" passes every candidate')
def passes_every(context, check):
    w = context.world
    check_name(w, check)
    cs.set_check(w, check, cs.PASS_ALL)
    w.cascade["passing"] = list(range(1, fan_of(w, w.result).width + 1))


@given('"{check:Name}" passes {p:d} candidate and rejects {r:d}')
@given('"{check:Name}" passes {p:d} candidates and rejects {r:d}')
def passes_some(context, check, p, r):
    """The first p branches' candidates pass; the rest are rejected."""
    w = context.world
    check_name(w, check)
    f = fan_of(w, w.result)
    if p + r != f.width:
        raise AssertionError(f"{f.node} has {f.width} branches, and the scenario checks {p + r}")
    cs.set_check(w, check, cs.passes([cs.candidate_text(w, f.node, k) for k in range(1, p + 1)]))
    w.cascade["passing"] = list(range(1, p + 1))
    w.cascade["rejected"] = list(range(p + 1, f.width + 1))


@given('"{check:Name}" rejects the {a:Ordinal} and passes the {b:Ordinal}')
def rejects_then_passes(context, check, a, b):
    """The candidate of branch b passes; that of branch a, and any other, is rejected."""
    w = context.world
    check_name(w, check)
    f = fan_of(w, w.result)
    if a == b or not (1 <= a <= f.width and 1 <= b <= f.width):
        raise AssertionError(f"{f.node} has {f.width} branches; the scenario names {a} and {b}")
    cs.set_check(w, check, cs.passes([cs.candidate_text(w, f.node, b)]))
    w.cascade["passing"] = [b]


@given('"{check:Name}" rejects every candidate')
def rejects_every(context, check):
    w = context.world
    check_name(w, check)
    cs.set_check(w, check, 'echo "every candidate is rejected"; exit 1')
    w.cascade["passing"] = []


@given('"{check:Name}" rejects every candidate of the first round and passes every candidate of '
       'the second')
def rejects_first_round(context, check):
    """The first round's candidates are each branch's own; a new attempt follows tm's script,
    whose final answers hold a marker of the second round, numbered so that each differs. The
    Check passes that marker alone."""
    w = context.world
    check_name(w, check)
    f = fan_of(w, w.result)
    second = w.marker(f"R2-{f.node}")
    w.final_text = f"candidate of {f.node}, second round: {second}"
    w.tm_numbered = True
    cs.set_check(w, check, cs.passes([second]))


# --- the fuse's declaration


@given('"{fuse:Name}" declares the mode "{mode:Name}"')
def declares_mode(context, fuse, mode):
    w = context.world
    cs.fuse_of(w, fuse)["mode"] = mode
    if mode == "synthesise":
        cs.judge_ranks(w, IN_ORDER)


@given('"{fuse:Name}" declares the mode "{mode:Name}", with "{check:Name}" and no judge')
def mode_without_judge(context, fuse, mode, check):
    """Refused, when it is, naming the fuse (ARCHITECTURE.md, "drome's API, from area 3.2",
    "Admission")."""
    w = context.world
    check_name(w, check)
    spec = cs.fuse_of(w, fuse)
    spec.update(mode=mode, checks=[check])
    spec.pop("judge", None)
    w.refusal_names = [fuse]


@given('"{fuse:Name}" declares the mode "{mode:Name}" with "{check:Name}" and the judge '
       '"{judge:Name}"')
def mode_with_judge(context, fuse, mode, check, judge):
    """Refused naming the fuse and its judge."""
    w = context.world
    check_name(w, check)
    cs.fuse_of(w, fuse).update(mode=mode, checks=[check], judge=judge)
    w.refusal_names = [fuse, judge]


@given('"{fuse:Name}" declares the mode "{mode:Name}" with only the unvalidated check '
       '"{check:Name}"')
def mode_with_unvalidated(context, fuse, mode, check):
    """A Check declaring neither falsePositiveRate nor validatedCandidates, the fuse's only one;
    refused naming the fuse and the check."""
    w = context.world
    cs.set_check(w, check, 'echo "a check no one measured"; exit 0', measured=False)
    spec = cs.fuse_of(w, fuse)
    spec.update(mode=mode, checks=[check])
    spec.pop("judge", None)
    w.refusal_names = [fuse, check]


@given('"{node:Name}" is granted the tool "{tool:Name}" of class "{cls:Name}"')
def granted_tool_of_class(context, node, tool, cls):
    """Registered with that class if it is not yet; refused, when it is, naming the node and
    the tool."""
    w = context.world
    if tool not in w.classes:
        w.add_tool(tool, cls)
    elif w.classes[tool] != cls:
        raise AssertionError(f"{tool} is registered with class {w.classes[tool]}, not {cls}")
    spec = w.node_spec(node)
    spec["tools"] = list(dict.fromkeys([*(spec.get("tools") or []), tool]))
    w.refusal_names = [node, tool]


@given('"{fuse:Name}" declares no check and no judge')
def neither(context, fuse):
    """Refused naming the fuse. SCHEMA.yaml refuses it too: a fuse requires one of the two."""
    w = context.world
    spec = cs.fuse_of(w, fuse)
    spec.pop("checks", None)
    spec.pop("judge", None)
    w.refusal_names = [fuse]


@given('the policy of "{job:Name}" keeps losing candidates for {n:d} seconds')
def retention(context, job, n):
    context.world.policy_of(job)["candidateRetentionSeconds"] = n


# --- the judge


def judge_of(w, judge):
    if judge not in w.models:
        raise AssertionError(f"{judge} is not a registered test model")
    return judge


@given('"{judge:Name}" ranks the rejected candidate first')
def ranks_rejected_first(context, judge):
    """By its digest, which drome gives it no label for, since it is not presented; then the
    survivors in the order presented."""
    w = context.world
    judge_of(w, judge)
    rejected = w.cascade.get("rejected") or []
    if len(rejected) != 1:
        raise AssertionError(f"the scenario rejected the candidates of the branches {rejected}, "
                             "not one")
    node = cs.fused_node(w, w.result)
    w.cascade["ranked first"] = rejected[0]
    cs.judge_ranks_later(w, lambda log: [[cs.of_branch(w, node, rejected[0], log)], ["c1"], ["c2"]])


@given('"{judge:Name}" ranks them')
def ranks_them(context, judge):
    """Not in the order presented: the third presented first."""
    w = context.world
    judge_of(w, judge)
    cs.judge_ranks(w, RANKED)
    w.cascade["ranking"] = RANKED


@given('"{judge:Name}" times out')
def judge_times_out(context, judge):
    """Every request gets no byte for longer than the judge's timeout, which its Model declares
    short, so that drome abandons each as timed out (area 1.5)."""
    w = context.world
    judge_of(w, judge)
    w.timeouts[judge] = TIMEOUT
    w.register_model(judge)
    w.model_setup.append((judge, "fault", {"fault": "timeout", "every": True}))


@given('"{judge:Name}" is unavailable')
def judge_unavailable(context, judge):
    """Its Model names an endpoint no server listens on, so no request reaches it. Area 6.5 says the
    same of a host whose detail an erasure must reach (BS-284): a name a step of that area
    introduced as a host is made unavailable through the seam host_unavailable."""
    w = context.world
    if judge in er.hosts(w):
        er.require(w)
        er.host_unavailable(w, judge)
        return
    judge_of(w, judge)
    w.model_endpoints[judge] = cs.dead_endpoint()
    w.register_model(judge)


@given('"{judge:Name}" answers with a ranking of no candidate it was given')
def ranks_no_candidate(context, judge):
    """Every request, a drome_rank naming only labels drome gave no survivor, since the fuse
    presents c1 to c3: drome answers it bad-ranking, and the judge that has not ranked within 8
    requests fails the attempt (ARCHITECTURE.md, "A ranking must name a survivor")."""
    w = context.world
    judge_of(w, judge)
    w.model_scripts[judge] = {"steps": [cs.rank_step(NONE_GIVEN)], "cycle": True}


@given('"{judge:Name}" answers with {output:Output}')
def judge_answers(context, judge, output):
    """It ranks the survivors, then its final answer, the synthesis, is exactly these bytes."""
    w = context.world
    judge_of(w, judge)
    cs.judge_ranks(w, IN_ORDER, final=output)


# --- running the fuse


@when('"{fuse:Name}" is run {n:d} times, each time on {k:d} candidates')
def run_many(context, fuse, n, k):
    """Once as the job runs, then re-derived n - 1 times (ARCHITECTURE.md, "Re-deriving a
    node"), each new attempt of the fuse reading the same candidates and waited for until it
    ends."""
    w = context.world
    node = cs.fused_node(w, fuse)
    w.run()
    got = cs.candidates(w, node)
    if len(got) != k:
        raise AssertionError(f"{node} published {len(got)} candidates, not {k}: {got}")

    def ended(i):
        started = w.log().attempts_of(fuse)
        if len(started) < i:
            return None
        return w.log().kind("attempt-ended", attempt=started[i - 1].get("attempt"))
    w.wait_for(f"the first attempt of {fuse} ended", lambda: ended(1), RUN_WAIT)
    for i in range(2, n + 1):
        w.api.rederive(w.job_id, fuse)
        w.wait_for(f"attempt {i} of {fuse} ended", lambda: ended(i), RUN_WAIT)
    w.cascade["runs"] = (n, k)


@when('"{fuse:Name}" runs and {n:d} seconds pass on the test clock')
def runs_and_time_passes(context, fuse, n):
    """The job runs until nothing more happens; the test clock is moved on; and it runs until
    nothing more happens again."""
    w = context.world
    w.node_spec(fuse)
    w.run()
    w.api.seam("set_clock", advance=n)
    w.settle()


# --- what the judge received


@then('the first request "{judge:Name}" received holds {n:d} distinguishable candidates')
def first_request_holds(context, judge, n):
    """Each candidate a part beginning with its "drome: candidate" line, in a user message of its
    own or joined to the one before it (FS-179, FS-506), naming a digest the fanned-out node
    published, no two the same; each holding its own candidate's marker and no other's: no two
    run together with nothing between them naming the second."""
    w = context.world
    reqs = cs.requests(w, judge_of(w, judge))
    assert reqs, f"{judge} received no request"
    node = cs.fused_node(w, w.result)
    by_digest = {c["artifact"]: c for c in cs.candidates(w, node)}
    got = cs.presented(reqs[0])
    digests = [g["digest"] for g in got]
    assert len(got) == n, (f"the first request {judge} received holds {len(got)} parts beginning "
                           f"with a line {cs.CANDIDATE!r}, not {n}: {[g['text'][:120] for g in got]}")
    assert len(set(digests)) == n and set(digests) <= set(by_digest), (
        f"the candidates of the first request name the digests {digests}; {node} published "
        f"{sorted(by_digest)}")
    markers = {d: w.marker(f"C-{node}-{c['branch']}") for d, c in by_digest.items()}
    for g in got:
        others = [m for d, m in markers.items() if d != g["digest"] and m in g["text"]]
        assert markers[g["digest"]] in g["text"] and not others, (
            f"the message of candidate {g['digest']} holds its own candidate: "
            f"{markers[g['digest']] in g['text']}, and the candidates of others: {others}")
    w.cascade["first request"] = got


@then('each candidate in it names the attempt that produced it and its check results')
def each_names_attempt_and_checks(context):
    """The attempt whose publication it is, and each check record the fuse made on it, as
    <check>@<version> <result> (ARCHITECTURE.md, "The judge")."""
    w = context.world
    got = w.cascade.get("first request")
    if not got:
        raise AssertionError("no request was read before this step")
    node = cs.fused_node(w, w.result)
    log = w.log()
    by_digest = {c["artifact"]: c for c in cs.candidates(w, node, log)}
    mine = {a.get("attempt") for a in log.attempts_of(w.result)}
    for g in got:
        c = by_digest[g["digest"]]
        assert g["attempt"] == c["attempt"], (
            f"the candidate {g['digest']} names the attempt {g['attempt']!r}; it was published by "
            f"{c['attempt']}")
        records = [r["body"] for r in log.kind("check")
                   if r["body"].get("candidate") == g["digest"] and r["body"].get("fuse") in mine]
        assert records, f"the job log holds no check of {w.result} on {g['digest']}"
        for r in records:
            want = (name_of(r.get("check")), str(r.get("version")), r.get("result"))
            assert want in g["checks"], (f"the candidate {g['digest']} names the checks "
                                         f"{g['checks']}, not {want}")


@then('no request "{judge:Name}" received contains a history marker')
def no_history_marker(context, judge):
    """In any byte of any request; and each marker reached its own branch's next request to tm,
    so the branch's working history held it (FS-180)."""
    w = context.world
    marks = w.cascade.get("history")
    if not marks:
        raise AssertionError("the scenario gave no history marker before this step")
    reqs = w.doubles[judge_of(w, judge)].received()
    assert reqs, f"{judge} received no request, so what it would have seen is not shown"
    leaks = [(e.get("n"), m) for e in reqs for m in marks.values() if m.encode() in ctx.raw(e)]
    assert not leaks, f"requests to {judge} hold history markers, as (request, marker): {leaks}"
    f = w.fan
    held = {k: any(m.encode() in ctx.raw(e) and (e.get("body") or {}).get("user") == f.attempts[k]
                   for e in w.doubles[f.model].received())
            for k, m in marks.items()}
    missing = [k for k, ok in held.items() if not ok]
    assert not missing, (f"no request of the branches {missing} carried their history marker, so "
                         "their working history never held it and the scenario shows nothing")


@then('"{check:Name}" ran on all {n:d} candidates, with results recorded, before "{judge:Name}" '
      'received anything')
def checks_before_judge(context, check, n, judge):
    """A check record of `check` by the fuse on each candidate, with a result; each before the
    intent of the fuse's first model request, and in the log as it stood when tj received it
    (FS-181)."""
    w = context.world
    node = cs.fused_node(w, w.result)
    log = w.log()
    digests = [c["artifact"] for c in cs.candidates(w, node, log)]
    assert len(digests) == n, f"{node} published {len(digests)} candidates, not {n}"
    records = cs.checks_of(w, w.result, check, log)
    on = {}
    for r in records:
        if r["body"].get("result") in ct.RESULTS:
            on.setdefault(r["body"].get("candidate"), r.get("seq"))
    missing = [d for d in digests if d not in on]
    assert not missing, (f"{check} has no recorded result on the candidates {missing}: "
                         f"{ct.described(records)}")
    intents = log.intents(node=w.result, target_kind="model")
    assert intents, f"{w.result} made no model request"
    last = max(on[d] for d in digests)
    assert intents[0].get("seq", 0) > last, (
        f"the first model request of {w.result} is record {intents[0].get('seq')}, and the last "
        f"result of {check} record {last}")
    reqs = cs.requests(w, judge_of(w, judge))
    assert reqs, f"{judge} received no request"
    snap = (reqs[0].get("log") or {}).get("records")
    if snap is not None:
        seen = {r.get("seq") for r in snap}
        unseen = [d for d in digests if on[d] not in seen]
        assert not unseen, (f"when {judge} received its first request, the job log held no "
                            f"result of {check} on {unseen}")


@then('at least {m:d} of the orders "{judge:Name}" received differ')
def orders_differ(context, m, judge):
    """One request per run, each presenting the run's candidates; the orders, as the digests the
    messages give in turn."""
    w = context.world
    n, k = w.cascade.get("runs") or (None, None)
    if n is None:
        raise AssertionError("the fuse was not run several times before this step")
    reqs = cs.requests(w, judge_of(w, judge))
    assert len(reqs) >= n, f"{judge} received {len(reqs)} requests over {n} runs"
    orders = [tuple(g["digest"] for g in cs.presented(e)) for e in reqs]
    short = [(e.get("n"), len(o)) for e, o in zip(reqs, orders) if len(o) != k or len(set(o)) != k]
    assert not short, f"requests to {judge} did not each present {k} candidates: {short}"
    assert len(set(orders)) >= m, (f"the {len(orders)} requests to {judge} present "
                                   f"{len(set(orders))} different orders, not at least {m}")
    w.cascade["orders"] = list(zip(reqs, orders))


@then('the order of each request is recorded')
def orders_recorded(context):
    """Each request's intent record, of the attempt its `user` names, holds `candidates`: the
    digests in the order the request presented them (FS-185)."""
    w = context.world
    pairs = w.cascade.get("orders")
    if not pairs:
        raise AssertionError("no orders were read before this step")
    intents = cs.model_intents(w, w.result)
    by_attempt = {}
    for i in intents:
        by_attempt.setdefault(i.get("attempt"), []).append(i)
    seen = {}
    for e, order in pairs:
        user = (e.get("body") or {}).get("user")
        k = seen.get(user, 0)
        seen[user] = k + 1
        mine = by_attempt.get(user) or []
        assert len(mine) > k, (f"the job log holds {len(mine)} model requests of {user}; {e.get('n')} "
                               f"is its request {k + 1}")
        got = mine[k].get("candidates")
        assert got == list(order), (f"the intent of request {e.get('n')} records the order {got!r}; "
                                    f"it presented {list(order)}")


# --- what the fuse emitted


@then('the output of "{fuse:Name}" is the candidate that passed')
def output_is_the_survivor(context, fuse):
    """The one candidate the fuse's check passed: its publication's artifact, with the rule
    `one survivor` (FS-182)."""
    w = context.world
    log = w.log()
    survivors = set()
    for check in cs.fuse_of(w, fuse).get("checks") or []:
        survivors |= cs.passed(w, fuse, check, log)
    node = cs.fused_node(w, fuse)
    want = [cs.of_branch(w, node, k, log) for k in w.cascade.get("passing") or []]
    assert sorted(survivors) == sorted(want) and len(want) == 1, (
        f"the fuse's checks passed {sorted(survivors)}; the scenario passes {want}")
    out, _ = one_output(w, fuse, log)
    assert out == want[0], f"the output of {fuse} is {out}, not the candidate that passed, {want[0]}"
    rules = [r["body"].get("rule") for r in cs.fused(w, fuse, log)]
    assert rules and rules[-1] == "one survivor", (f"the fused records of {fuse} give the rules "
                                                   f"{rules}, not one survivor")


@then('the output of "{fuse:Name}" is a candidate that passed "{check:Name}"')
def output_passed(context, fuse, check):
    """And not the one the judge ranked first, which it rejected (FS-183)."""
    w = context.world
    log = w.log()
    out, _ = one_output(w, fuse, log)
    ok = cs.passed(w, fuse, check, log)
    assert out in ok, f"the output of {fuse}, {out}, is not among what {check} passed: {sorted(ok)}"
    node = cs.fused_node(w, fuse)
    first = w.cascade.get("ranked first")
    if first is not None:
        rejected = cs.of_branch(w, node, first, log)
        assert out != rejected, f"the output of {fuse} is the rejected candidate {rejected}"


@then('the record of "{fuse:Name}" holds a ranking of all {n:d} candidates')
def ranking_recorded(context, fuse, n):
    """The last fused record's ranking: tiers of digests, holding each candidate once."""
    w = context.world
    log = w.log()
    records = cs.fused(w, fuse, log)
    assert records, f"the job log holds no fused record of {fuse}"
    b = records[-1]["body"]
    ranking = b.get("ranking")
    assert isinstance(ranking, list) and all(isinstance(t, list) for t in ranking), (
        f"the fused record of {fuse} holds the ranking {ranking!r}, not tiers of candidates")
    flat = [d for t in ranking for d in t]
    node = cs.fused_node(w, fuse)
    digests = {c["artifact"] for c in cs.candidates(w, node, log)}
    assert len(flat) == n and set(flat) == digests, (
        f"the ranking of {fuse} holds {flat}; the candidates are {sorted(digests)}")
    assert b.get("rule") == "judge", f"the fused record of {fuse} gives the rule {b.get('rule')!r}"
    w.cascade["fused"] = b


@then('the output of "{fuse:Name}" is the candidate ranked first')
def output_ranked_first(context, fuse):
    """The candidate tj ranked first, by the label drome gave it in the order its request's
    intent records: first in the fused record's ranking, its `chosen`, and the fuse's output
    (FS-184)."""
    w = context.world
    ranking = w.cascade.get("ranking")
    b = w.cascade.get("fused")
    if not ranking or not b:
        raise AssertionError("the scenario neither ranked nor read the ranking before this step")
    intents = cs.model_intents(w, fuse)
    assert intents, f"{fuse} made no model request"
    order = intents[-1].get("candidates") or []
    label = ranking[0][0]
    index = int(label[1:]) - 1
    assert len(order) > index, f"the intent of the judge's request records the order {order!r}"
    first = order[index]
    out, _ = one_output(w, fuse)
    assert (b["ranking"][0][0], b.get("chosen"), out) == (first, first, first), (
        f"{label} was {first}; the fused record ranks {b['ranking'][0][0]} first and chose "
        f"{b.get('chosen')}, and the output of {fuse} is {out}")


@then('the output of "{fuse:Name}" has the digest of one candidate')
def output_is_a_candidate(context, fuse):
    w = context.world
    log = w.log()
    out, _ = one_output(w, fuse, log)
    digests = {c["artifact"] for c in cs.candidates(w, cs.fused_node(w, fuse), log)}
    assert out in digests, f"the output of {fuse}, {out}, is none of the candidates {sorted(digests)}"


@then('the output of "{fuse:Name}" is a new artifact whose lineage names all {n:d} candidates')
def output_is_new(context, fuse, n):
    """No candidate's digest; its attempt read every candidate as an input, and its fused record
    names each (FS-186)."""
    w = context.world
    log = w.log()
    out, pub = one_output(w, fuse, log)
    digests = {c["artifact"] for c in cs.candidates(w, cs.fused_node(w, fuse), log)}
    assert len(digests) == n, f"{cs.fused_node(w, fuse)} published {len(digests)} candidates, not {n}"
    assert out not in digests, f"the output of {fuse} is the candidate {out}, not a new artifact"
    attempt = pub["body"].get("attempt")
    read = {r["body"].get("artifact") for r in log.kind("read", attempt=attempt)
            if r["body"].get("as") == "input"}
    assert digests <= read, (f"the attempt {attempt} that published the output of {fuse} read "
                             f"{sorted(read)}, not every candidate {sorted(digests)}")
    named = {c.get("artifact") for r in cs.fused(w, fuse, log) if r["body"].get("attempt") == attempt
             for c in r["body"].get("candidates") or []}
    assert digests <= named, f"the fused record of {attempt} names {sorted(named)}"


@then('the output of "{fuse:Name}" is the {k:Ordinal} candidate, emitted before the {m:Ordinal} is '
      'published')
def output_first_to_pass(context, fuse, k, m):
    """Branch k's candidate is the fuse's output, by the rule `first pass`; no candidate of branch
    m is published before it (FS-187)."""
    w = context.world
    log = w.log()
    node = cs.fused_node(w, fuse)
    want = cs.of_branch(w, node, k, log)
    out, pub = one_output(w, fuse, log)
    assert out == want, f"the output of {fuse} is {out}, not the candidate of branch {k}, {want}"
    rules = [r["body"].get("rule") for r in cs.fused(w, fuse, log)]
    assert rules and rules[-1] == "first pass", f"the fused records of {fuse} give the rules {rules}"
    before = [c for c in cs.candidates(w, node, log)
              if c["branch"] == m and c["seq"] < pub.get("seq", 0)]
    assert not before, f"the candidate of branch {m} was published before the output of {fuse}: {before}"


@then('the {k:Ordinal} attempt of "{node:Name}" is recorded "{outcome:Name}", with its unit stopped')
def attempt_recorded_unit_stopped(context, k, node, outcome):
    """The first attempt of branch k: its attempt-ended record and view(show='state') give the outcome,
    and client.units() its agent unit stopped or removed (FS-188)."""
    w = context.world
    f = fanout.fan(w, node)
    a = f.attempts.get(k)
    if not a:
        raise AssertionError(f"branch {k} of {node} had no attempt started")
    ended = w.log().kind("attempt-ended", attempt=a)
    assert ended and ended[-1]["body"].get("outcome") == outcome, (
        f"the attempt {a} of branch {k} of {node} ended "
        f"{[r['body'].get('outcome') for r in ended] or 'never'}, not {outcome}")
    info = [x for x in w.node_info(node).get("attempts") or [] if x.get("attempt") == a]
    assert info and info[0].get("outcome") == outcome, (
        f"view(show='state') gives the attempt {a} as {info!r}, not {outcome}")
    w.wait_unit(a, "agent", {"stopped", "removed"})


# --- a fuse that fails, and its candidates


@then('every candidate of "{node:Name}" still resolves')
def candidates_resolve(context, node):
    """Each candidate's digest, read from the store, gives bytes of that digest (FS-193)."""
    w = context.world
    got = cs.candidates(w, node)
    assert got, f"{node} published no candidate"
    for c in got:
        data = w.api.artifact_or_none(c["artifact"])
        assert data is not None and sha256(data) == c["artifact"], (
            f"the candidate {c['artifact']} of branch {c['branch']} of {node} no longer resolves: "
            f"{None if data is None else data[:200]!r}")


# --- rounds


def rounds(w, node, log):
    """The attempts of `node`: the first round's, then those that started a new one."""
    started = log.attempts_of(node)
    width = fanout.width_of(w, node)
    first = [a.get("attempt") for a in started[:width]]
    later = [a for a in started[width:]]
    return first, later


@then('a new set of attempts of "{node:Name}" starts')
def new_round(context, node):
    """One attempt per branch beyond the first round's, each started as `rejected` after the
    fuse's attempt (ARCHITECTURE.md, "Rounds"); or, after a complaint about the fuse's output,
    as `complaint` (ARCHITECTURE.md, "A complaint about a fuse's output")."""
    w = context.world
    log = w.log()
    first, later = rounds(w, node, log)
    width = fanout.width_of(w, node)
    want = w.cascade.get("round kind", "rejected")
    kinds = [(a.get("attempt"), a.get("branch"), (a.get("recovery") or {}).get("kind")) for a in later]
    assert len(later) == width and sorted(a.get("branch") or 0 for a in later) == \
        list(range(1, width + 1)) and all(k == want for _, _, k in kinds), (
            f"beyond its first round {first}, {node} started (attempt, branch, recovery) {kinds}; "
            f"the scenario expects one {want} attempt for each of its {width} branches")
    w.cascade["round 1"] = first
    w.cascade["round 2"] = [a.get("attempt") for a in later]


@then('the first request of each new attempt names "{check:Name}" and its result')
def new_round_told(context, check):
    """Its first request to tm holds, for every candidate of the first round, the line
    <check>@<version> <result> on <digest> (ARCHITECTURE.md, "Rounds")."""
    w = context.world
    new = w.cascade.get("round 2")
    if not new:
        raise AssertionError("no new attempts were found before this step")
    node = cs.fused_node(w, w.result)
    log = w.log()
    first = set(w.cascade["round 1"])
    digests = [c["artifact"] for c in cs.candidates(w, node, log) if c["attempt"] in first]
    results = {r["body"].get("candidate"): r["body"].get("result")
               for r in cs.checks_of(w, w.result, check, log)}
    model = w.fan.model
    for a in new:
        mine = [e for e in cs.requests(w, model) if (e.get("body") or {}).get("user") == a]
        assert mine, f"{model} received no request of the new attempt {a}"
        text = ctx.raw(mine[0]).decode("utf-8", "replace")
        for d in digests:
            line = re.compile(re.escape(check) + r"@\d+ " + re.escape(str(results.get(d))) +
                              r" on " + d)
            assert line.search(text), (f"the first request of {a} does not name {check} and its "
                                       f"result {results.get(d)!r} on {d}")


@then('the output of "{fuse:Name}" is a candidate of the second round')
def output_of_second_round(context, fuse):
    w = context.world
    new = set(w.cascade.get("round 2") or [])
    if not new:
        raise AssertionError("no new attempts were found before this step")
    log = w.log()
    out, _ = one_output(w, fuse, log)
    second = {c["artifact"] for c in cs.candidates(w, cs.fused_node(w, fuse), log)
              if c["attempt"] in new}
    assert out in second, f"the output of {fuse}, {out}, is none of the second round's {sorted(second)}"


@then('"{check:Name}" has run on the candidates of the first round only')
def checked_first_round_only(context, check):
    """Once on each candidate of the first round, by the fuse's first attempt; a second round
    started, and no third (FS-371)."""
    w = context.world
    fuse = w.result
    node = cs.fused_node(w, fuse)
    log = w.log()
    width = fanout.width_of(w, node)
    first, later = rounds(w, node, log)
    assert len(later) == width, (f"{node} started {len(later)} attempts beyond its first round, "
                                 f"not one round of {width}")
    ids = set(first)
    round1 = [c["artifact"] for c in cs.candidates(w, node, log) if c["attempt"] in ids]
    assert len(round1) == width, f"the first round of {node} published {round1}"
    records = cs.checks_of(w, fuse, check, log)
    on = {}
    for r in records:
        on.setdefault(r["body"].get("candidate"), []).append(r["body"].get("fuse"))
    fuse_first = log.attempts_of(fuse)[0].get("attempt") if log.attempts_of(fuse) else None
    assert sorted(on) == sorted(set(round1)) and all(v == [fuse_first] for v in on.values()), (
        f"{check} ran, as candidate: [the fuse's attempts], {on}; the first round's candidates are "
        f"{round1}, and the fuse's first attempt {fuse_first}")


@then('"{node:Name}" is blocked with exactly {n:d} open question, addressed to a person')
@then('"{node:Name}" is blocked with exactly {n:d} open questions, addressed to a person')
def blocked_with_questions(context, node, n):
    w = context.world

    def opened(info):
        return [q for q in info.get("questions") or [] if q.get("open")]
    # Read again until drome has blocked the node on its questions (issue #330, BS-281: under
    # load drome raised the placement question after the When step had settled).
    info = waits.until(w, lambda: w.node_info(node),
                       lambda i: i.get("state") == "blocked" and len(opened(i)) == n)
    qs = opened(info)
    to = [q.get("addressedTo") for q in qs]
    assert info.get("state") == "blocked", f"the state of {node} is {info.get('state')!r}, not blocked"
    assert len(qs) == n and all(t == "person" for t in to), (
        f"{node} has {len(qs)} open questions, addressed to {to}; the scenario expects {n}, each "
        "to a person")
    w.that_question = qs[0] if n == 1 else None


@then('that question names "{what:Name}"')
def question_names_check(context, what):
    """Among the checks it names, each <check>@<version> (ARCHITECTURE.md, "Rounds")."""
    w = context.world
    q = w.that_question
    if not q:
        raise AssertionError("no single question was found before this step")
    checks = (q.get("names") or {}).get("checks") or []
    assert what in [name_of(c) for c in checks], (f"the question {q.get('question')} names the "
                                                  f"checks {checks!r}, not {what}")
