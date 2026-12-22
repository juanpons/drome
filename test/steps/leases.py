# SPDX-License-Identifier: Apache-2.0
"""Claiming and leases: one runner claims an attempt, its claim is a lease it renews, a lapsed
lease stalls the attempt and fences it, and a signal to a superseded attempt is refused
(BEHAVIOUR-SPECS.md, 4.1; ARCHITECTURE.md, "drome's API, from area 4.1").

The Background is a job "j1" with one node "n1" under a lease of 10 seconds. No model is
registered, so "n1" is a program (World.complete_nodes), granted REPORTER as every program is.

- **A claim is read from the job log**: its `lease` records, `op` `claim`, `renew`, `release` or
  `lapse`, each naming the attempt, the runner and the claim's generation, `at` on the durable
  clock. Only the runner holding the claim starts the attempt's unit, so a unit running is an
  attempt claimed.
- **Runners that lose touch** are the seam `stop_renewals(job, node)`, test build only: the
  runner stops renewing and driving that attempt, as a lost runner would, and its unit runs on.
  A later renewal from it is `stop_renewals(job, node, resume=True)`, whose answer is the
  renewal's outcome. Where a later Given still adds to the job (BS-269), admitting it and
  stopping the runner wait until every Given has run (World.flush_givens).
- **The test clock** is support/clock.py's. 10 seconds on it lapse a 10-second lease whose
  renewals stopped; `set_clock` renews every other live claim first, so nothing else lapses.
- **A fenced unit acts** as its own program: it polls a gate, the reads tool GATE of the
  test's own, until drome stops serving it or the test opens the gate, then calls each tool the
  node is granted and hands over an output (programs.gated). A gate drome closed makes it wait
  a few seconds first, and the lapse step requires units() to show the unit still running once
  the stalled end is recorded: a drome that kills the unit at the lapse fails there, rather
  than passing with a unit that never tried. The step waits until the program has ended, which
  it does only after trying all of them; what the Then steps count is what reached the tools
  and the store.
- **A GPU is counted, not attached** (ARCHITECTURE.md, "Resources, as far as the fence needs
  them"): drome is started again with `--gpus 1` before the scenario gives it anything, and an
  attempt that must wait for it appends a `waiting` record naming it.
- **BS-141's rounds** are jobs from j1's manifest, each applied after `start_runners("j1", 8)`
  and released with `release_runners(job)`, a few rounds in flight at once. Each is counted
  once its node has ended: the `lease` records claiming its first attempt, and the units
  `units(job)` gives for that attempt.
- **BS-144's supersession** is a1 blocking with a question, the answer starting a2, and a
  second answer to the same question addressed, as every answer is, to the attempt that raised
  it: a1.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import clock, programs, renamed, types  # noqa: E402,F401
from support.records import Log, moment, sha256  # noqa: E402
from support.world import RUNNING, UNIT_WAIT  # noqa: E402

LEASE_WAIT = 30.0        # the longest a lapse, a claim or an answer's attempt is waited for
REPLACEMENT_WAIT = 60.0  # the longest a stalled attempt's replacement is waited for, far short
                         # of the 600 seconds it would wait for a GPU still counted as held
ROUND_WAIT = 90.0        # the longest one of BS-141's rounds is waited for to end
IN_FLIGHT = 4            # how many of BS-141's rounds run at once
RUN_FOR = 60.0           # BS-142: how long the attempt runs, in real time
ACT_TOOLS = {"probe-reads": "reads", "probe-acts": "acts"}
GATE_POLLED = 30.0       # the longest a gated program is waited for to reach its gate


def of_node(w, node):
    if node != w.node_name:
        raise AssertionError(f"the scenario has no node {node}")


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def leases(log, attempt, *ops):
    """The `lease` records of `attempt`, in order; only those whose `op` is one of `ops`, if given."""
    return [r for r in log.kind("lease", attempt=attempt) if not ops or r["body"].get("op") in ops]


def ended(log, attempt):
    return log.kind("attempt-ended", attempt=attempt)


def keeps_running(w, node):
    """`node` is a program whose unit runs until the end of the scenario, unless a step already
    gave it a program."""
    spec = w.node_spec(node)
    if not spec.get("program"):
        w.program(node, programs.stay())
    return spec


def running_unit(w, attempt, timeout=UNIT_WAIT):
    """The id of `attempt`'s program unit, once it runs: its runner claimed it, since only the
    runner holding the claim starts the unit."""
    return w.unit_id(w.wait_unit(attempt, "program", {"running"}, timeout=timeout))


# --- a runner that stops renewing (FS-207, FS-352)


def fence(w, node):
    """Admits the job, waits until the first attempt of `node` runs — and, for a gated program,
    until it polls its gate — then stops its runner's renewals."""
    w.ensure_applied()
    attempt = w.wait_attempt(node)
    unit = running_unit(w, attempt)
    if programs.GATE in w.doubles:
        w.wait_for(f"{node} polling its gate", lambda: w.doubles[programs.GATE].count(),
                   GATE_POLLED)
    w.api.seam("stop_renewals", w.job_id, node)
    w.leases.update(node=node, fenced=attempt, unit=unit)


def fenced(w):
    if "fenced" not in w.leases:
        raise AssertionError("no runner was made to stop renewing before this step")
    return w.leases["fenced"]


@given('the runner of the attempt of "{node:Name}" stops renewing while the unit keeps running')
def stops_renewing(context, node):
    """Done once every Given has run, since a later one may still add to the job."""
    w = context.world
    of_node(w, node)
    keeps_running(w, node)
    w.before_when.append(lambda: fence(w, node))


def lapsed(w, attempt):
    """The attempt's end, once the log holds one: its outcome must be stalled."""
    got = ended(w.log(), attempt)
    return got[0]["body"] if got else None


@given('{n:d} seconds pass on the test clock, so the attempt of "{node:Name}" is recorded "{outcome:Name}"')
@when('{n:d} seconds pass on the test clock, so the attempt of "{node:Name}" is recorded "{outcome:Name}"')
def clock_lapses(context, n, node, outcome):
    """The clock is moved on once, by `n` seconds; then the attempt whose runner stopped
    renewing is waited for until the log records its end, which must be `outcome`. drome checks
    lapses at once after set_clock."""
    w = context.world
    of_node(w, node)
    w.flush_givens()
    attempt = fenced(w)
    clock.advance(w, n)
    end = w.wait_for(f"the end of {attempt} recorded after {n} s on the test clock",
                     lambda: lapsed(w, attempt), LEASE_WAIT)
    if end.get("outcome") != outcome:
        raise AssertionError(f"{n} s after its runner stopped renewing, {attempt} was recorded "
                             f"{end.get('outcome')!r}, not {outcome!r}: {end}")
    unit = w.unit_of(attempt, "program") or {}
    assert unit.get("state") == "running", (
        f"once {attempt} was recorded {outcome!r}, units() gives its unit as "
        f"{unit.get('state')!r}; the scenario has it keep running (stop_renewals: \"its unit "
        "keeps running\")")


@then('the attempt of "{node:Name}" is recorded "{outcome:Name}"')
def attempt_recorded(context, node, outcome):
    """The attempt whose runner stopped renewing, or the node's one attempt: its end in the log,
    and its outcome in view(show='state')."""
    w = context.world
    of_node(w, node)
    log = w.log()
    attempt = w.leases.get("fenced")
    if attempt is None:
        started = log.attempts_of(node)
        if len(started) != 1:
            raise AssertionError(f"{node} has {len(started)} attempts, so 'the attempt' names none")
        attempt = started[0].get("attempt")
    got = [r["body"].get("outcome") for r in ended(log, attempt)]
    state = [x.get("outcome") for x in w.node_info(node).get("attempts") or []
             if x.get("attempt") == attempt]
    assert got == [outcome] and state == [outcome], (
        f"{attempt} of {node} is recorded {got} in the job log and {state} in view(show='state'); the "
        f"scenario expects {outcome!r}")


@then('a later renewal from that runner is refused')
def renewal_refused(context):
    """The stopped runner renews its claim once more; drome answers the renewal's outcome, and
    appends no renewal after the lapse."""
    w = context.world
    attempt = fenced(w)
    got = w.api.seam("stop_renewals", w.job_id, w.leases["node"], resume=True)
    assert isinstance(got, dict) and got.get("renewal") == "refused" \
        and got.get("error") == "lease-lapsed", (
            f"drome answered the renewal of {attempt}'s lapsed claim with {got!r}; the scenario "
            'expects {"renewal": "refused", "error": "lease-lapsed"}')
    records = leases(w.log(), attempt)
    ops = [r["body"].get("op") for r in records]
    if "lapse" not in ops:
        raise AssertionError(f"the job log holds no lapse of {attempt}'s claim: its lease records "
                             f"are {ops}")
    after = ops[ops.index("lapse") + 1:]
    assert not after, f"after the lapse of {attempt}'s claim, the job log holds the lease records {after}"


# --- what a fenced unit tries (FS-352)


@given('"{node:Name}" is granted the tools "{t1:Name}" and "{t2:Name}"')
def granted_tools(context, node, t1, t2):
    """Each registered with its class. The node is a program that polls the gate until its
    attempt is fenced, then calls each tool and hands over an output of its own
    (programs.gated). Its policy names the tests' user as approver, who allows every act: an
    act drome went on to serve would then reach its tool, rather than wait for an approval."""
    w = context.world
    of_node(w, node)
    tools = [t1, t2]
    for t in tools:
        if t not in ACT_TOOLS:
            raise AssertionError(f"the tests know no class for {t}")
        w.add_tool(t, ACT_TOOLS[t])
    w.add_tool(programs.GATE, "reads")
    w.doubles[programs.GATE].control("script", {"then": programs.GATE_WAIT})
    text = json.dumps(f"the output of a fenced {node} {programs.nonce()}")
    w.leases["emits"] = text.encode()
    spec = w.program(node, programs.gated(node, tools, text))
    spec["tools"] = tools + [programs.GATE]
    spec["kind"] = "effect" if any(ACT_TOOLS[t] == "acts" for t in tools) else "derivation"
    w.approvals_by_me()
    w.approver = "allow"


def unit_acts(w):
    """Opens the gate, for a drome that still serves the fenced attempt, and waits until its
    program has tried every way out and ended."""
    attempt = fenced(w)
    if programs.GATE not in w.doubles:
        raise AssertionError("the node is no program that polls a gate, so its unit cannot be "
                             "made to act")
    w.doubles[programs.GATE].control("script", {"then": programs.GATE_GO})
    w.wait_for(f"the program of {attempt} ending, once it has tried every way out",
               lambda: (w.unit_of(attempt, "program") or {}).get("state") not in (None, "running"))
    w.settle()


@when('that unit calls "{tool:Name}"')
def unit_calls(context, tool):
    w = context.world
    if tool not in w.node.get("tools", []):
        raise AssertionError(f"{w.node_name} is not granted {tool}, so its program does not call it")
    unit_acts(w)


@when('that unit emits an output')
def unit_emits(context):
    unit_acts(context.world)


@then('no output of that attempt can be read from the store')
def no_output_readable(context):
    """Nothing the fenced attempt handed over is in the log, and its bytes resolve to nothing."""
    w = context.world
    attempt = fenced(w)
    data = w.leases.get("emits")
    if data is None:
        raise AssertionError("the fenced program was given no output to hand over")
    log = w.log()
    found = [(r.get("kind"), r["body"].get("output") or r["body"].get("artifact"))
             for r in log.records if r.get("kind") in ("emitted", "publication")
             and r["body"].get("attempt") == attempt]
    assert not found, f"the job log records what the fenced {attempt} handed over: {found}"
    got = w.api.artifact_or_none(sha256(data))
    assert got is None, (f"the output the fenced {attempt} handed over, {data[:80]!r}, is read "
                         f"from the store: {got[:80]!r}")


# --- resources (FS-352, FS-337)


@given('"{node:Name}" is a program node declaring 1 GPU, which is the only GPU of the host, and a '
       'wait of {s:d} seconds')
def one_gpu(context, node, s):
    """drome is started again with one GPU; the node's program runs until the end of the
    scenario."""
    w = context.world
    of_node(w, node)
    w.serve_with(["--gpus", "1"])
    spec = w.program(node, programs.stay())
    spec["resources"] = {"gpus": 1, "maxWaitSeconds": s}


def replacement(w, node, attempt):
    for a in w.log().attempts_of(node):
        if attempt in (a.get("replaces"), (a.get("recovery") or {}).get("after")):
            return a
    return None


@then('the replacement attempt of "{node:Name}" starts with the GPU')
def replacement_starts(context, node):
    """The attempt that replaces the fenced one is claimed and its unit runs, well within the
    600 seconds it would wait for a GPU still counted as the fenced attempt's."""
    w = context.world
    of_node(w, node)
    old = fenced(w)
    new = w.wait_for(f"an attempt of {node} replacing {old}", lambda: replacement(w, node, old),
                     REPLACEMENT_WAIT)
    attempt = new.get("attempt")
    w.leases["replacement"] = attempt
    running_unit(w, attempt, REPLACEMENT_WAIT)
    claims = leases(w.log(), attempt, "claim")
    assert claims, f"the replacement {attempt} runs, and the job log holds no claim of it"


@then('it is not recorded waiting on the GPU')
def not_waiting(context):
    w = context.world
    attempt = w.leases.get("replacement")
    if not attempt:
        raise AssertionError("no replacement attempt was found before this step")
    waits = [r["body"] for r in w.log().kind("waiting", attempt=attempt)]
    assert not waits, f"the replacement {attempt} is recorded waiting: {waits}"


# --- renewals (FS-206)


@given('the attempt of "{node:Name}" runs for {s:d} seconds')
def runs_for(context, node, s):
    """In real time, from its claim: the runner's own renewals are what is measured, so the test
    clock is not moved, since set_clock renews every live claim itself."""
    w = context.world
    of_node(w, node)
    keeps_running(w, node)
    w.ensure_applied()
    attempt = w.wait_attempt(node)
    running_unit(w, attempt)
    claims = leases(w.log(), attempt, "claim")
    if not claims:
        raise AssertionError(f"{attempt} runs, and the job log holds no claim of it")
    since = moment(claims[0].get("at"))
    w.wait_for(f"{attempt} running for {s} s", lambda: clock.now(w) >= since + s or ended(w.log(), attempt),
               s + LEASE_WAIT)
    end = ended(w.log(), attempt)
    if end:
        raise AssertionError(f"{attempt} ended before it had run for {s} s: {end[0]['body']}")
    w.leases.update(watched=attempt, until=clock.now(w))


@then('no gap between the lease renewals of that attempt exceeds {s:d} seconds')
def renewal_gaps(context, s):
    """Its claim, each renewal after it, and the time it had run to when the log was read: no
    two consecutive ones further apart than `s`."""
    w = context.world
    attempt = w.leases.get("watched")
    if not attempt:
        raise AssertionError("no attempt was run before this step")
    log = getattr(w, "read_log", None) or w.log()
    records = leases(log, attempt, "claim", "renew")
    if not records or records[0]["body"].get("op") != "claim":
        raise AssertionError(f"the lease records of {attempt} do not begin with its claim: "
                             f"{[r['body'].get('op') for r in records]}")
    times = [moment(r.get("at")) for r in records] + [w.leases["until"]]
    gaps = [round(b - a, 3) for a, b in zip(times, times[1:])]
    over = [(i, g) for i, g in enumerate(gaps) if g > s]
    assert not over, (f"{attempt} has {len(records) - 1} renewals after its claim, and the gaps "
                      f"(index, seconds) {over} exceed {s} s; every gap: {gaps}")


# --- several runners (FS-205)


def runners_started(w, n, name=None):
    name = name or w.job_name
    got = w.api.start_runners(name, n)
    ids = (got or {}).get("runners") if isinstance(got, dict) else None
    if not isinstance(ids, list) or len(set(map(str, ids))) != n:
        raise AssertionError(f"start_runners({name!r}, {n}) answered {got!r}, not {n} runners")
    return ids


@given('{n:d} runners are started against "{job:Name}"')
def runners_against(context, n, job):
    """For the first round: j1's policy is registered, and `n` runners are reserved for the next
    job applied under its name."""
    w = context.world
    of_job(w, job)
    w.complete_nodes()
    if w.policy is not None:
        w.apply([w.policy_manifest()])
    w.leases["runners"] = n
    w.leases["first round"] = runners_started(w, n)


def round_of(w, job):
    """One round, once its node has ended: the claims of its first attempt, the runners that
    made them, and the units started for it."""
    node = w.node_name

    def state():
        info = ((w.api.view(job=job, show="state") or {}).get("nodes") or {}).get(node) or {}
        return info.get("state")
    w.wait_for(f"{node} of {job} ended", lambda: state() not in RUNNING | {None}, ROUND_WAIT)
    log = Log(w.api.view(job=job, show="log")["records"])
    started = log.attempts_of(node)
    if not started:
        raise AssertionError(f"{node} of {job} ended with no attempt started")
    attempt = started[0].get("attempt")
    claims = leases(log, attempt, "claim")
    units = [u for u in w.units(job) if u.get("attempt") == attempt]
    if any(u.get("state") != "removed" for u in units):
        w.helper_jobs.append(job)
    return {"job": job, "attempt": attempt, "claims": len(claims),
            "runners": sorted({str(r["body"].get("runner")) for r in claims}), "units": len(units)}


@when('all {n:d} are released together, {k:d} times over')
def released_together(context, n, k):
    """Each round: `n` runners reserved for a new job of j1's manifest, released together once it
    is admitted. A few rounds are in flight at once, each counted once its node has ended. The
    first round's job is named j1; each later round's has a name of its own, "j1-<round>", since
    from area 5.5 an apply of the name of an unfinished job is a re-application of it."""
    w = context.world
    if w.leases.get("runners") != n:
        raise AssertionError(f"{n} runners were not started against {w.job_name}")
    rounds, pending = [], []
    began = time.time()
    for i in range(k):
        manifest = w.job_manifest()
        name = w.job_name
        if i:
            name = manifest["metadata"]["name"] = f"{w.job_name}-{i + 1}"
            runners_started(w, n, name)
        job = w.apply([manifest])[0].get("job")
        if not job:
            raise AssertionError(f"round {i + 1}: apply() admitted {name} and gave no id")
        w.job_id = w.job_id or job
        got = w.api.release_runners(job)
        if not isinstance(got, dict) or got.get("released") != n:
            raise AssertionError(f"round {i + 1}: release_runners({job!r}) answered {got!r}, not "
                                 f"{n} runners released")
        pending.append(job)
        while len(pending) >= IN_FLIGHT:
            rounds.append(round_of(w, pending.pop(0)))
    while pending:
        rounds.append(round_of(w, pending.pop(0)))
    took = time.time() - began
    print(f"BS-141: {k} rounds in {took:.1f} s, {took / max(k, 1):.3f} s a round")
    w.leases["rounds"] = rounds


def rounds(w):
    got = w.leases.get("rounds")
    if not got:
        raise AssertionError("no rounds were run before this step")
    return got


@then('every time exactly {n:d} runner claimed the attempt of "{node:Name}"')
def exactly_n_claimed(context, n, node):
    w = context.world
    of_node(w, node)
    bad = [(i + 1, r["job"], r["claims"], r["runners"]) for i, r in enumerate(rounds(w))
           if r["claims"] != n or len(r["runners"]) != n]
    assert not bad, (f"{len(bad)} of {len(rounds(w))} rounds had other than {n} claim of the "
                     f"attempt of {node}; (round, job, claims, runners): {bad[:10]}")


@then('every time exactly {n:d} execution unit started for it')
def exactly_n_units(context, n):
    w = context.world
    bad = [(i + 1, r["job"], r["units"]) for i, r in enumerate(rounds(w)) if r["units"] != n]
    assert not bad, (f"{len(bad)} of {len(rounds(w))} rounds started other than {n} unit for the "
                     f"attempt; (round, job, units): {bad[:10]}")


# --- a signal to a superseded attempt (FS-208)


@given('the attempt "{a1:Name}" of "{node:Name}" has been superseded by "{a2:Name}"')
def superseded(context, a1, node, a2):
    """a1 blocks with a question (programs.blocks_until_answered); the tests' user, whom the
    policy names as approver, answers it; the answer starts a2, whose unit then runs."""
    w = context.world
    of_node(w, node)
    answer = w.marker("M-ANSWER")
    w.program(node, programs.blocks_until_answered(node, answer, "which input is meant?"))
    w.policy_of(w.job_name)["approvers"] = [w.me()]
    w.ensure_applied()
    q = w.wait_for(f"{node} blocked with a question", lambda: w.questions(node), LEASE_WAIT)[0]
    first = w.wait_attempt(node)
    w.api.answer(w.job_id, q["question"], answer)
    started = w.wait_for(f"the attempt of {node} the answer starts",
                         lambda: [a for a in w.log().attempts_of(node)
                                  if first in (a.get("replaces"), (a.get("recovery") or {}).get("after"))],
                         LEASE_WAIT)
    second = started[0].get("attempt")
    running_unit(w, second)
    w.attempt_aliases.update({a1: first, a2: second})
    w.leases.update(question=q["question"], answer=answer, superseded=(a1, a2))


@when('an answer addressed to "{a1:Name}" is delivered')
def answer_to_superseded(context, a1):
    """A second answer to the question a1 raised: every answer is addressed to the attempt that
    raised its question. drome's refusal is kept, with its status and body."""
    w = context.world
    if (w.leases.get("superseded") or (None,))[0] != a1:
        raise AssertionError(f"{a1} was not superseded before this step")
    q = w.leases["question"]
    w.leases["answers before"] = len(w.log().kind("answer", question=q))
    d = w.api.drome
    # answer(), response() from area 4.8 (support/renamed.py)
    name = renamed.client_method("answer", lambda n: hasattr(w.api.raw, n))
    try:
        getattr(w.api.raw, name)(w.job_id, q, w.marker("M-LATE"))
        w.leases["refusal"] = None
    except d.NotReachable as e:
        raise AssertionError(f"drome not reachable: {name}(): {e}") from None
    except d.Refused as e:
        body = getattr(e, "body", None)
        w.leases["refusal"] = {"status": getattr(e, "status", None),
                               "error": getattr(e, "error", None),
                               "body": body if isinstance(body, dict) else {}}
    except Exception as e:  # noqa: BLE001 - the client is under test too
        raise AssertionError(f"client {name}() raised {type(e).__name__}: {e}") from None


@then('the answer is refused')
def answer_refused(context):
    """409 `not-current`, naming a1 and a2 as the attempt addressed and the current one, and no
    answer appended (ARCHITECTURE.md, "The fence")."""
    w = context.world
    if "refusal" not in w.leases:
        raise AssertionError("no answer was delivered before this step")
    a1, a2 = (w.attempt_aliases[a] for a in w.leases["superseded"])
    got = w.leases["refusal"]
    assert got is not None, "drome accepted the answer addressed to the superseded attempt"
    body = got["body"]
    assert (got["status"], got["error"] or body.get("error"), body.get("attempt"),
            body.get("current")) == (409, "not-current", a1, a2), (
        f"drome refused the answer with {got}; the scenario expects 409 "
        f'{{"error": "not-current", "attempt": "{a1}", "current": "{a2}"}}')
    q = w.leases["question"]
    now = len(w.log().kind("answer", question=q))
    assert now == w.leases["answers before"], (
        f"the job log holds {now} answers to {q}, and held {w.leases['answers before']} before the "
        "refused one")


@then('"{a2:Name}" is unaffected')
def unaffected(context, a2):
    """A moment later, a2 is still the node's latest attempt, has not ended, holds its claim, and
    its unit runs."""
    w = context.world
    if (w.leases.get("superseded") or (None, None))[1] != a2:
        raise AssertionError(f"{a2} did not supersede anything before this step")
    attempt = w.attempt_id(a2)
    time.sleep(2)
    log = w.log()
    node = w.node_name
    later = [a.get("attempt") for a in log.attempts_of(node)]
    assert later[-1:] == [attempt], f"{node} has the attempts {later}, and {attempt} is not its latest"
    assert not ended(log, attempt), f"{attempt} ended: {ended(log, attempt)[0]['body']}"
    state = [x for x in w.node_info(node).get("attempts") or [] if x.get("attempt") == attempt]
    assert state and not state[0].get("outcome"), f"view(show='state') gives {attempt} as {state}"
    ops = [r["body"].get("op") for r in leases(log, attempt)]
    assert "claim" in ops and not {"release", "lapse"} & set(ops), (
        f"the lease records of {attempt} are {ops}: it does not hold its claim")
    unit = w.unit_of(attempt, "program") or {}
    assert unit.get("state") == "running", f"the unit of {attempt} is {unit.get('state')!r}"
