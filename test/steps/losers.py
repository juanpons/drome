# SPDX-License-Identifier: Apache-2.0
"""Losing branches: what a fuse did not emit is kept for a window and then dropped to a record,
its lineage says why each candidate lost, a complaint about its output promotes the runner-up or
re-derives the fanned-out node, and a fanned-out node's result says what it cost (BEHAVIOUR-SPECS.md,
3.4; ARCHITECTURE.md, "drome's API, from area 3.4").

The Background is area 3.3's: "w1", of width 3, is a program whose branches each hand over a
candidate of their own (support/cascade.py, by_branch), fused by "f1", whose judge "tj" is the
one test model registered, so that tj receives the fuse's requests and nothing else.

- **tj ranks in the order presented** unless a scenario says otherwise, c1 first. A, B and C are
  the candidates in the order of the ranking the fuse's `fused` record gives, as applied.
- **The test clock** is the seam set_clock(advance=…), and drome's durable clock is real time
  plus every advance (ARCHITECTURE.md, "The clock"): that is how a step knows where in a window
  it reads. A window starts at the fuse's publication, whose record's `at` is on that clock.
  While the clock is moved through a window, every losing candidate is read at the start and
  after each sixth of it, each read counting only if the window was still open when it was made.
- **"n1" is a program** reading the fuse's output (World.complete_nodes: tj is only a judge). It
  asks the test, through REPORTER, whether to complain about its input
  (programs.complains_when_told). Its question is held until the scenario's state is set up —
  the fuse has emitted, and whatever a Given asked for, such as its losers dropped — and is then
  answered "complain", with the reason, once; any later attempt of "n1" is told to accept, and
  hands over a text naming what it read.
- **A dropped candidate** resolves through client.artifact() to 410 `dropped`, with its retention
  record, and the job log holds a `retention` record for it.
- **The first request of a program's attempt** is its first request to drome, GET /v1/attempt,
  read with what drome answers it: what the first request to its model gives an agent, as
  ARCHITECTURE.md puts them side by side ("A complaint about a fuse's output"). Each attempt of
  "w1" reports that answer through REPORTER once a complaint is scripted.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import cascade as cs  # noqa: E402
from support import clock  # noqa: E402
from support import context as ctx  # noqa: E402
from support import fanout, programs, types  # noqa: E402,F401
from support.records import moment, name_of, sha256  # noqa: E402

IN_ORDER = [["c1"], ["c2"], ["c3"]]  # tj's ranking unless a scenario gives another
DEFAULT_WINDOW = 432000  # FS-199: a policy declaring no window keeps losing candidates 5 days
DROPPED_WINDOW = 60      # the window a scenario whose losers must be dropped declares, if none
READS = 6                # how many reads of each loser a window is cut into
MARGIN = 0.5             # how far inside its window a read must be made to count
RETENTION_WAIT = 30.0    # the longest a closed window is waited for to be applied
COMPLAINT = "M-COMPLAINT"  # the marker of a complaint's reason when the scenario names none
REASON = "the output does not answer the task: {}"


def judge_of(w, judge):
    if judge not in w.models:
        raise AssertionError(f"{judge} is not a registered test model")
    return judge


def ranks_in_order(w):
    """tj ranks the survivors in the order presented, unless a step scripted it otherwise."""
    if cs.JUDGE not in w.model_scripts:
        cs.judge_ranks(w, IN_ORDER)


advance, now = clock.advance, clock.now


def window(w):
    return (w.policy or {}).get("candidateRetentionSeconds", DEFAULT_WINDOW)


def outputs(w, fuse, log):
    return {p["body"].get("artifact") for p in log.kind("publication", node=fuse)}


def losers(w, fuse, log=None):
    """The candidates of the node `fuse` fuses whose digest is no output the fuse published."""
    log = log or w.log()
    out = outputs(w, fuse, log)
    return [c for c in cs.candidates(w, cs.fused_node(w, fuse), log) if c["artifact"] not in out]


def dropped(w, fuse, log=None):
    """{digest: its retention record's body} of the candidates of `fuse`'s node."""
    log = log or w.log()
    digests = {c["artifact"] for c in cs.candidates(w, cs.fused_node(w, fuse), log)}
    return {r["body"].get("artifact"): r["body"] for r in log.kind("retention")
            if r["body"].get("artifact") in digests}


def read_losers(w, fuse):
    """One read of every losing candidate: when, on drome's clock, and whether each resolved to
    its own bytes."""
    got = {}
    for c in losers(w, fuse):
        r = w.api.resolution(c["artifact"])
        got[c["artifact"]] = "data" in r and sha256(r["data"]) == c["artifact"]
    w.cascade.setdefault("reads", []).append({"at": now(w), "resolved": got})


def ranking(w, fuse, log=None):
    """A, B and C: the digests of the first ranking the fuse's fused records give, in order."""
    log = log or w.log()
    judged = [r["body"] for r in cs.fused(w, fuse, log) if r["body"].get("rule") == "judge"]
    if not judged:
        raise AssertionError(f"the job log holds no fused record of {fuse} by the rule judge: "
                             f"{[r['body'].get('rule') for r in cs.fused(w, fuse, log)]}")
    tiers = judged[0].get("ranking") or []
    flat = [d for t in tiers for d in t]
    if len(flat) != 3 or len(tiers) != 3:
        raise AssertionError(f"the ranking of {fuse} is {tiers!r}, not three candidates each in a "
                             "tier of its own")
    return flat


def first_output(w, fuse, log=None):
    pubs = (log or w.log()).kind("publication", node=fuse)
    if not pubs:
        raise AssertionError(f"the job log holds no publication of {fuse}")
    return pubs[0]


# --- retention (FS-199, FS-200)


@given('"{fuse:Name}" has emitted {n:d} of the {m:d} candidates')
def has_emitted(context, fuse, n, m):
    """The job runs until nothing more happens: the fuse publishes one candidate, chosen by tj,
    and every candidate is read once, the window having just started."""
    w = context.world
    node = cs.fused_node(w, fuse)
    ranks_in_order(w)
    w.run()
    log = w.log()
    got = cs.candidates(w, node, log)
    if len(got) != m:
        raise AssertionError(f"{node} published {len(got)} candidates, not {m}: {got}")
    out = outputs(w, fuse, log)
    if len(out) != n or not out <= {c["artifact"] for c in got}:
        raise AssertionError(f"{fuse} published {sorted(out)}, not {n} of the candidates of {node}")
    w.cascade["window from"] = moment(first_output(w, fuse, log).get("at"))
    read_losers(w, fuse)


@when('{n:d} seconds pass on the test clock')
def time_passes(context, n):
    """The clock is moved on in steps, every losing candidate read before each, if a fuse has
    emitted; then the step waits until every window that closed has been applied, and until
    nothing more happens."""
    w = context.world
    w.flush_givens()
    if w.cancelled_at is None and w.budget.get("deadlineSeconds"):
        # The moment a job's own deadline may stop it: "within n seconds" counts from here (BS-394).
        w.cancelled_at = time.time()
    fuse = w.result if "window from" in w.cascade else None
    step = max(1, n // READS)
    moved = 0
    while fuse and moved + step < n:
        advance(w, step)
        moved += step
        read_losers(w, fuse)
    advance(w, n - moved)
    if fuse:
        deadline = time.time() + RETENTION_WAIT
        while time.time() < deadline:
            left = [c for c in losers(w, fuse) if c["artifact"] not in dropped(w, fuse)]
            if not left or now(w) < w.cascade["window from"] + window(w):
                break
            time.sleep(0.5)
    w.settle()


@then('every losing candidate resolved throughout the window')
def resolved_throughout(context):
    """Every read made while the window was open found each losing candidate's own bytes; and
    the reads cover the window, the last of them past three quarters of it."""
    w = context.world
    reads = w.cascade.get("reads") or []
    start = w.cascade.get("window from")
    if start is None or not reads:
        raise AssertionError("no fuse emitted, and no losing candidate was read, before this step")
    win = window(w)
    inside = [r for r in reads if r["at"] < start + win - MARGIN]
    width = fanout.width_of(w, cs.fused_node(w, w.result))
    assert inside and len(inside[0]["resolved"]) == width - 1, (
        f"the reads within the window found the losing candidates {[r['resolved'] for r in inside]}"
        f"; {width - 1} were expected")
    last = max(r["at"] for r in inside) - start
    assert last >= 0.75 * win, (f"the last read within the window was {last:.1f} s into it, of "
                                f"{win}: the window was not read through")
    bad = [(round(r["at"] - start, 1), d) for r in inside for d, ok in r["resolved"].items() if not ok]
    assert not bad, (f"losing candidates did not resolve within the window, as (seconds into it, "
                     f"digest): {bad}")


@then('every losing candidate resolves afterwards to a retention record naming its attempt and '
      'the window, and to no content')
def resolves_to_record(context):
    """Each answers 410 `dropped`, its retention record naming the attempt that published it and
    the window, and the job log holds one `retention` record of it saying the same, with the
    window's start and when it was dropped (ARCHITECTURE.md, "Retention")."""
    w = context.world
    fuse = w.result
    log = w.log()
    win = window(w)
    lost = losers(w, fuse, log)
    width = fanout.width_of(w, cs.fused_node(w, fuse))
    assert len(lost) == width - 1, f"{fuse} left {len(lost)} losing candidates, not {width - 1}"
    records = {}
    for r in log.kind("retention"):
        records.setdefault(r["body"].get("artifact"), []).append(r["body"])
    for c in lost:
        d = c["artifact"]
        got = w.api.resolution(d)
        assert "data" not in got, f"the losing candidate {d} still resolves to {got['data'][:200]!r}"
        body = got.get("body") or {}
        ret = body.get("retention") or {}
        assert (got.get("status"), got.get("error")) == (410, "dropped"), (
            f"the losing candidate {d} resolves to {got.get('status')} {got.get('error')!r}: {body}")
        assert (ret.get("attempt"), ret.get("windowSeconds")) == (c["attempt"], win) and \
            ret.get("droppedAt"), (
                f"the retention record {d} resolves to is {ret!r}; it was published by "
                f"{c['attempt']}, under a window of {win} seconds")
        mine = records.get(d) or []
        assert len(mine) == 1, f"the job log holds {len(mine)} retention records of {d}: {mine}"
        b = mine[0]
        assert (b.get("attempt"), b.get("windowSeconds")) == (c["attempt"], win) and \
            b.get("from") and b.get("droppedAt"), (
                f"the retention record of {d} in the job log is {b}; it was published by "
                f"{c['attempt']}, under a window of {win} seconds")


@then('the output of "{fuse:Name}" still resolves')
def output_resolves(context, fuse):
    w = context.world
    out, _ = cs.output(w, fuse)
    got = w.api.resolution(out)
    assert "data" in got and sha256(got["data"]) == out, (
        f"the output of {fuse}, {out}, resolves to {got.get('status')} {got.get('error')!r}: "
        f"{got.get('body')}")


# --- lineage (FS-201)


@given('the check "{check:Name}" rejects {n:d} candidate')
@given('the check "{check:Name}" rejects {n:d} candidates')
def check_rejects(context, check, n):
    """The fuse declares the Check, validated for the width of the node it fuses, beside its
    judge; it passes the candidates of the first branches and rejects those of the last n."""
    w = context.world
    fuse = w.result
    node = cs.fused_node(w, fuse)
    width = fanout.width_of(w, node)
    if not 0 < n < width:
        raise AssertionError(f"{node} has {width} branches, and the scenario rejects {n}")
    cs.set_check(w, check, cs.passes([cs.candidate_text(w, node, k)
                                      for k in range(1, width - n + 1)]))
    w.check_specs[check] = dict(cs.MEASURED, validatedCandidates=width)
    spec = cs.fuse_of(w, fuse)
    spec["checks"] = list(dict.fromkeys([*(spec.get("checks") or []), check]))
    w.cascade["rejected"] = list(range(width - n + 1, width + 1))
    w.cascade["check"] = check
    ranks_in_order(w)


@given('"{judge:Name}" outranks {a:d} of the {b:d} that survive')
def outranks(context, judge, a, b):
    """It ranks the b survivors in the order presented, each in a tier of its own, so that the
    one it emits is first and the other a places below."""
    w = context.world
    judge_of(w, judge)
    width = fanout.width_of(w, cs.fused_node(w, w.result))
    if b != width - len(w.cascade.get("rejected") or []) or a != b - 1:
        raise AssertionError(f"of {width} candidates, {len(w.cascade.get('rejected') or [])} are "
                             f"rejected; the scenario has {b} survive and {a} outranked")
    cs.judge_ranks(w, [[f"c{k}"] for k in range(1, b + 1)])


def lineage_of(w, fuse):
    out, _ = cs.output(w, fuse)
    lin = w.api.lineage(out)
    if not isinstance(lin, dict):
        raise AssertionError(f"lineage({out}) returned {lin!r}, not an object")
    return out, lin


@then('the lineage of "{fuse:Name}" names both candidates it did not emit')
def lineage_names_losers(context, fuse):
    """lineage(<the fuse's output>) gives `candidates`: every candidate the fuse read, the one it
    emitted with `emitted` true and `lost` null, each other with `emitted` false and why it lost."""
    w = context.world
    log = w.log()
    out, lin = lineage_of(w, fuse)
    node = cs.fused_node(w, fuse)
    assert (lin.get("artifact"), lin.get("node")) == (out, fuse), (
        f"lineage({out}) is of {lin.get('artifact')} of {lin.get('node')}, not of the output of "
        f"{fuse}")
    published = {c["artifact"]: c for c in cs.candidates(w, node, log)}
    got = {c.get("artifact"): c for c in lin.get("candidates") or []}
    assert set(got) == set(published), (f"the lineage of {fuse} names the candidates "
                                        f"{sorted(got)}; {node} published {sorted(published)}")
    for d, c in got.items():
        assert c.get("branch") == published[d]["branch"] and \
            c.get("attempt") == published[d]["attempt"], (
                f"the lineage of {fuse} gives the candidate {d} as {c}; it was published by "
                f"{published[d]['attempt']}, of branch {published[d]['branch']}")
    emitted = [d for d, c in got.items() if c.get("emitted") is True and c.get("lost") is None]
    others = {d: c for d, c in got.items() if d != out}
    assert emitted == [out], f"the lineage of {fuse} gives as emitted {emitted}, not {out}"
    unsaid = [d for d, c in others.items() if c.get("emitted") is not False or not c.get("lost")]
    assert len(others) == 2 and not unsaid, (
        f"the lineage of {fuse} gives the candidates it did not emit as {others}; each must say "
        "it was not emitted, and why it lost")
    w.cascade["lost"] = {d: c["lost"] for d, c in others.items()}


@then('it gives the failed check result for the first and the ranking position for the second')
def lineage_says_why(context):
    """The candidate the Check rejected lost `by` check, naming the Check, the version the fuse
    ran and its result `fail`, as the fuse's check record gives them; the one tj outranked lost
    `by` rank, at its place in the ranking the fused record gives as applied."""
    w = context.world
    lost = w.cascade.get("lost")
    if lost is None:
        raise AssertionError("no lineage was read before this step")
    fuse, check = w.result, w.cascade.get("check")
    node = cs.fused_node(w, fuse)
    log = w.log()
    rejected = {cs.of_branch(w, node, k, log) for k in w.cascade.get("rejected") or []}
    if len(rejected) != 1 or not rejected <= set(lost):
        raise AssertionError(f"the scenario rejected {sorted(rejected)}; the lineage names "
                             f"{sorted(lost)}")
    first = rejected.pop()
    results = [r["body"] for r in cs.checks_of(w, fuse, check, log)
               if r["body"].get("candidate") == first]
    assert results and results[-1].get("result") == "fail", (
        f"the job log holds the results {[r.get('result') for r in results]} of {check} on {first}")
    why = lost[first]
    want = {"by": "check", "check": check, "version": results[-1].get("version"), "result": "fail"}
    got = dict(why, check=name_of(why.get("check")))
    assert {k: got.get(k) for k in want} == want, (
        f"the lineage says the rejected candidate {first} lost as {why}, not {want}")
    second = next(d for d in lost if d != first)
    records = [r["body"] for r in cs.fused(w, fuse, log) if r["body"].get("rule") == "judge"]
    assert records, f"the job log holds no fused record of {fuse} by the rule judge"
    flat = [d for t in records[-1].get("ranking") or [] for d in t]
    position = flat.index(second) + 1 if second in flat else None
    assert lost[second] == {"by": "rank", "position": position} and position == 2, (
        f"the lineage says the outranked candidate {second} lost as {lost[second]}; the ranking "
        f"as applied, {flat}, places it {position}")


# --- a complaint about the fuse's output (FS-202, FS-203)


@given('"{judge:Name}" ranks the 3 candidates A, B and C')
def ranks_abc(context, judge):
    w = context.world
    judge_of(w, judge)
    cs.judge_ranks(w, IN_ORDER)


@given('"{fuse:Name}" has emitted A')
def emitted_a(context, fuse):
    """Shown as the job runs, before the complaint: the fuse's first output is the candidate its
    ranking places first."""
    w = context.world
    cs.fuse_of(w, fuse)
    w.cascade["emits A"] = fuse


@given('every candidate of "{fuse:Name}" has been emitted or dropped')
def all_spent(context, fuse):
    """Its losers are dropped: under a window of 60 seconds, unless the policy declares one, the
    clock is moved past it once the fuse has emitted, before the complaint, until the job log
    holds a retention record of each."""
    w = context.world
    cs.fuse_of(w, fuse)
    w.policy_of(w.job_name).setdefault("candidateRetentionSeconds", DROPPED_WINDOW)
    ranks_in_order(w)

    def drop(pub):
        lost = losers(w, fuse)
        if not lost:
            raise AssertionError(f"{fuse} emitted every candidate there was; none to drop")
        advance(w, window(w) + 1)
        w.wait_for(f"every losing candidate of {fuse} dropped",
                   lambda: {c["artifact"] for c in lost} <= set(dropped(w, fuse)), RETENTION_WAIT)
    w.cascade.setdefault("before complaint", []).append(drop)


@given('"{fuse:Name}" declares the mode "{mode:Name}" and a second candidate passed')
def first_pass_with_second(context, fuse, mode):
    """A firstPass fuse has no judge and a validated Check (FS-189): "chk-schema", passing every
    candidate. Each branch reports just before it hands over, a report held until every branch
    has made it, so that the candidates are published together: the first is emitted, and a
    second, handed over before drome cancels what still runs, is published too, a candidate the
    Check passes (ARCHITECTURE.md, "firstPass"). That it is is shown before the complaint."""
    w = context.world
    if mode != "firstPass":
        raise AssertionError(f"a fuse that emits the first candidate to pass is firstPass, not {mode}")
    node = cs.fused_node(w, fuse)
    width = fanout.width_of(w, node)
    spec = cs.fuse_of(w, fuse)
    spec["mode"] = mode
    spec.pop("judge", None)
    cs.set_check(w, cs.CHECK, cs.PASS_ALL)
    w.check_specs[cs.CHECK] = dict(cs.MEASURED, validatedCandidates=width)
    spec["checks"] = [cs.CHECK]
    w.cascade["report emitting"] = True
    match = {"report": "emitting", "node": node}
    reporter = w.ensure_reporter()
    reporter.control("hold", {"match": match})

    def together():
        w.wait_for(f"every branch of {node} about to hand over",
                   lambda: len([r for r in w.reports("emitting", node) if r.get("held")]) >= width)
        reporter.control("release", {"match": match})
    w.during_run.append(together)

    def second(pub):
        w.wait_for(f"a second candidate of {node} published",
                   lambda: len(cs.candidates(w, node)) >= 2)
    w.cascade.setdefault("before complaint", []).append(second)


def complain(w, node, m):
    """`node`, the program reading the fuse's output, complains about it once the scenario's state
    is set up; the job runs until nothing more happens."""
    arm_complaint(w, node, m)
    w.run()


def arm_complaint(w, node, m):
    """Everything complain() sets up before the job is submitted: `node`'s program, its question
    held, and the answers it will get."""
    srcs = w.inputs.get(node) or []
    if len(srcs) != 1:
        raise AssertionError(f"{node} declares {srcs}, not one input to complain about")
    fuse = srcs[0]
    cs.fuse_of(w, fuse)
    reason = REASON.format(w.marker(m))
    w.program(node, programs.complains_when_told(node))
    w.cascade.update({"round kind": "complaint", "report attempt": True,
                      "complaint": {"node": node, "fuse": fuse, "reason": reason}})
    if cs.fuse_of(w, fuse).get("judge"):
        ranks_in_order(w)
    match = {"report": "ask", "node": node}
    reporter = w.ensure_reporter()
    reporter.control("hold", {"match": match})
    reporter.control("answer", {"match": match,
                                "results": [f"{programs.ANSWER}complain:{reason}"],
                                "then": f"{programs.ANSWER}accept"})

    def act():
        pub = w.wait_for(f"{fuse} emitted", lambda: w.log().kind("publication", node=fuse))[0]
        if w.cascade.get("emits A") == fuse:
            a = ranking(w, fuse)[0]
            if pub["body"].get("artifact") != a:
                raise AssertionError(f"{fuse} emitted {pub['body'].get('artifact')}, not A, {a}")
        w.wait_for(f"{node} asking whether to complain",
                   lambda: [r for r in w.reports("ask", node) if r.get("held")])
        for prep in w.cascade.pop("before complaint", []):
            prep(pub)
        w.cascade["emitted"] = pub
        w.cascade["judge heard"] = len(cs.requests(w)) if cs.JUDGE in w.doubles else 0
        reporter.control("release", {"match": match})
    w.during_run.append(act)


@when('"{node:Name}" complains about its input')
def complains(context, node):
    complain(context.world, node, COMPLAINT)


@when('"{node:Name}" complains about its input with a reason holding marker "{m:Name}"')
def complains_with_marker(context, node, m):
    complain(context.world, node, m)


def complaint_call(w, node, log):
    """The call to drome's complain that ended an attempt of `node`."""
    found = [r["body"].get("call") for r in log.intents(node=node, target="drome_complain")]
    if len(found) != 1:
        raise AssertionError(f"the job log holds {len(found)} calls of {node} to drome_complain: "
                             f"{found}")
    return found[0]


@then('the replacement "{fuse:Name}" emits is B')
def replacement_is_b(context, fuse):
    """The fuse's first publication is A, and the next of another artifact B, decided by a fused
    record of the rule `promoted` (ARCHITECTURE.md, "A complaint about a fuse's output")."""
    w = context.world
    log = w.log()
    a, b, _ = ranking(w, fuse, log)
    pubs = log.kind("publication", node=fuse)
    got = [p["body"].get("artifact") for p in pubs]
    assert got and got[0] == a, f"{fuse} published {got}, the first of them not A, {a}"
    later = [p for p in pubs if p["body"].get("artifact") != a]
    assert later and later[0]["body"].get("artifact") == b, (
        f"{fuse} published {got}; its replacement is not B, {b}")
    decided = [r["body"] for r in log.kind("fused") if r.get("seq") == later[0]["body"].get("fused")]
    assert decided and decided[0].get("rule") == "promoted", (
        f"the publication of B names the fused record {later[0]['body'].get('fused')!r}, of the "
        f"rule {decided[0].get('rule') if decided else None!r}, not promoted")


@then('its lineage names A as superseded and the complaint as the reason')
def lineage_supersedes_a(context):
    """lineage(B)'s `supersedes`: A, and the reason {complaint: the call, by: the complaining
    node, text: its reason}."""
    w = context.world
    fuse = w.result
    c = w.cascade.get("complaint")
    if not c:
        raise AssertionError("no complaint was made before this step")
    log = w.log()
    a, b, _ = ranking(w, fuse, log)
    lin = w.api.lineage(b)
    sup = (lin or {}).get("supersedes") or {}
    call = complaint_call(w, c["node"], log)
    want = {"complaint": call, "by": c["node"], "text": c["reason"]}
    reason = sup.get("reason") or {}
    assert sup.get("artifact") == a and {k: reason.get(k) for k in want} == want, (
        f"lineage({b}) gives supersedes {sup!r}; the scenario expects A, {a}, and the reason {want}")


@then('"{judge:Name}" has received {n:d} requests since "{fuse:Name}" emitted A')
def judge_since(context, judge, n, fuse):
    """Every step request tj received after the test saw A published, and any earlier one whose
    reading of the job log already held that publication."""
    w = context.world
    judge_of(w, judge)
    pub = w.cascade.get("emitted")
    if pub is None or w.cascade.get("emits A") != fuse:
        raise AssertionError(f"{fuse} was not seen to emit A before this step")
    reqs = cs.requests(w, judge)
    heard = w.cascade.get("judge heard", 0)
    since = [e.get("n") for i, e in enumerate(reqs)
             if i >= heard or pub.get("seq") in {r.get("seq") for r in
                                                  ((e.get("log") or {}).get("records") or [])}]
    assert len(since) == n, (f"{judge} received {len(since)} requests since {fuse} emitted A, "
                             f"{since}; not {n}")


@then('"{node:Name}" has no attempt besides its first {n:d}')
def no_other_attempt(context, node, n):
    w = context.world
    started = [(a.get("attempt"), a.get("branch"), (a.get("recovery") or {}).get("kind"))
               for a in w.log().attempts_of(node)]
    assert len(started) == n, (f"{node} has the attempts (attempt, branch, recovery) {started}, "
                               f"not its first {n} alone")


@then('the first request of each new attempt contains "{m:Name}"')
def first_request_contains(context, m):
    """For each attempt of the new round: an agent's first request to its model, or a program's
    GET /v1/attempt, as it reported what drome answered it."""
    w = context.world
    new = w.cascade.get("round 2")
    if not new:
        raise AssertionError("no new attempts were found before this step")
    node = cs.fused_node(w, w.result)
    marker = w.marker(m)
    if w.node_spec(node).get("program"):
        attempts = w.report_attempts()
        first = {}
        for r in w.reports("attempt", node):
            a = attempts.get(r.get("nonce"))
            if a in new:
                first.setdefault(a, r.get("attempt") or "")
        missing = [a for a in new if a not in first]
        assert not missing, f"the new attempts {missing} of {node} reported no GET /v1/attempt"
        without = [a for a in new if marker not in first[a]]
        assert not without, (f"GET /v1/attempt answered the new attempts {without} of {node} "
                             f"without {m}: {[first[a][:400] for a in without]}")
        return
    model = w.fan.model if w.fan else w.model()
    for a in new:
        mine = [e for e in cs.requests(w, model) if (e.get("body") or {}).get("user") == a]
        assert mine, f"{model} received no request of the new attempt {a}"
        assert marker.encode() in ctx.raw(mine[0]), (
            f"the first request of {a}, {mine[0].get('n')}, does not contain {m}")


# --- what a result cost (FS-204)


def publishing(w, node, k):
    """The first k branches of `node`, a program, hand over their candidates; each later one ends
    its attempt through drome_fail, class capability, which a branch does not retry (FS-384)."""
    if not w.node_spec(node).get("program"):
        raise AssertionError(f"{node} is not a program whose branches the test can script")
    width = fanout.width_of(w, node)
    if not 0 < k <= width:
        raise AssertionError(f"{node} has {width} branches, and the scenario has {k} publish")
    for b in range(k + 1, width + 1):
        cs.branch_acts(w, node, b, programs.fails_with(
            "capability", "a branch of a behaviour test that publishes nothing") + "; ")
    if cs.fuse_of(w, w.result).get("judge"):
        ranks_in_order(w)


@given('"{node:Name}" declares a width of {n:d} and {k:d} of its attempts publish candidates')
def width_and_publishing(context, node, n, k):
    w = context.world
    w.node_spec(node)["width"] = n
    publishing(w, node, k)


@given('{k:d} of the attempts of "{node:Name}" publish candidates')
def attempts_publish(context, k, node):
    """Counted by branch: a branch whose first attempt fails and whose retry hands over publishes
    once."""
    publishing(context.world, node, k)


@then('the record of the result of "{node:Name}" says {a:d} attempts and {c:d} candidates')
def result_cost(context, node, a, c):
    """The last `node` record of the node, as its round ended, gives `attempts` and `candidates`
    (ARCHITECTURE.md, "What a result cost"), once the job log shows as many attempts started and
    candidates published."""
    w = context.world
    log = w.log()
    records = log.kind("node", node=node)
    assert records, f"the job log holds no node record of {node}"
    started, published = log.attempts_of(node), cs.candidates(w, node, log)
    assert (len(started), len(published)) == (a, c), (
        f"the job log holds {len(started)} attempts of {node} and {len(published)} candidates, "
        f"not {a} and {c}")
    b = records[-1]["body"]
    assert (b.get("attempts"), b.get("candidates")) == (a, c), (
        f"the last node record of {node} says {b.get('attempts')!r} attempts and "
        f"{b.get('candidates')!r} candidates, not {a} and {c}: {b}")
