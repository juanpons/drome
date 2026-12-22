# SPDX-License-Identifier: Apache-2.0
"""The job log: what it holds, the records around one call, and the invariants of area 1.1."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import json  # noqa: E402
import time  # noqa: E402

from behave import given, then, when  # noqa: E402

from doubles import tm  # noqa: E402
from support import types  # noqa: E402,F401
from support import waits  # noqa: E402
from support.records import name_of, sha256  # noqa: E402


def of_job(world, job):
    if job != world.job_name:
        raise AssertionError(f"the scenario has no job {job}")


# --- Givens that act on the job log


@given('the cancellation of "{job:Name}" is recorded')
@when('the cancellation of "{job:Name}" is recorded')
def cancellation_recorded(context, job):
    """cancel(job), once what the Givens left to be done is done (BS-369's node blocked); the
    wall-clock time just before it is kept, which "within n seconds" counts from (BS-368)."""
    w = context.world
    of_job(w, job)
    w.flush_givens()
    w.ensure_applied(hold=True)
    w.cancelled_at = time.time()
    w.api.cancel(job=w.job_id)
    assert w.log().kind("cancelled"), f"the log of {job} holds no cancelled record after cancel()"


@given('the job log of "{job:Name}" refuses appends')
def log_refuses_appends(context, job):
    w = context.world
    of_job(w, job)
    w.ensure_applied(hold=True)
    w.api.seam("refuse_appends", w.job_id)


# --- one call's records


@then('the job log holds {n:d} settlement record for "{call:Name}"')
@then('the job log holds {n:d} settlement records for "{call:Name}"')
def settlements_for(context, n, call):
    w = context.world
    log = w.log()
    got = len(log.settlements(w.call_id(call, log)))
    assert got == n, f"the job log holds {got} settlement records for {call}, not {n}"


@then('the job log holds {n:d} closing record for "{call:Name}" with outcome "{outcome:Name}"')
@then('the job log holds {n:d} closing records for "{call:Name}" with outcome "{outcome:Name}"')
def closings_for(context, n, call, outcome):
    w = context.world

    def read():
        log = w.log()
        return log.closings(w.call_id(call, log))
    # Read again until drome has closed the call (issue #330, BS-19's row "with an error": drome
    # sees an answer cut off only when its connection ends, after the When step had settled). No
    # closing record expected is read once.
    if n:
        waits.until(w, waits.tolerant(read), lambda got: got is not None and len(got) >= n)
    closings = read()   # read once more, so that what is missing is said as it was
    got = [r for r in closings if r["body"].get("outcome") == outcome]
    assert len(got) == n and len(closings) == n, (
        f"the job log holds {len(closings)} closing records for {call}, with outcomes "
        f"{[r['body'].get('outcome') for r in closings]}; the scenario expects {n} {outcome}")


def partial_response(w, call):
    log = w.log()
    found = log.responses(w.call_id(call, log))
    if len(found) != 1:
        raise AssertionError(f"the job log holds {len(found)} response records for {call}, not 1")
    return found[0]["body"]


@then('the job log holds a partial response for "{call:Name}" that is a prefix of the scripted '
      'response')
def partial_is_prefix(context, call):
    """The recorded response is the bytes as they arrived on the wire, server-sent events and
    all, up to where drome stopped reading (ARCHITECTURE.md, "The log's records"): a byte prefix
    of the stream tm was scripted to send."""
    w = context.world
    if not w.first_chunks:
        raise AssertionError("the scenario scripted no response to compare with")
    data = w.api.artifact(partial_response(w, call).get("content"))
    scripted = tm.stream_bytes(w.first_chunks)
    assert scripted.startswith(data), (
        f"the recorded response of {call} is not a byte prefix of the scripted stream: "
        f"{len(data)} bytes against {len(scripted)}, first difference at byte "
        f"{next((i for i, (x, y) in enumerate(zip(data, scripted)) if x != y), len(scripted))}; "
        f"recorded {data[:200]!r}")


@then('the partial response for "{call:Name}" is marked as an error response')
def partial_is_error(context, call):
    body = partial_response(context.world, call)
    assert body.get("error") is True, f"the response record of {call} has error {body.get('error')!r}"


# --- the invariants, as BS-11 states them


@then("after every append to the job log of \"{job:Name}\", each settlement record's call has a "
      "catalogue entry")
def every_append_catalogued(context, job):
    w = context.world
    of_job(w, job)
    bad = w.log().settled_without_catalogue()
    assert bad is None, (f"after the append of seq {bad[0]}, the settled calls {bad[1]} have no "
                         "catalogue entry")


@then("no call id appears in {n:d} settlement records")
@then("no call id appears in {n:d} settlement record")
def no_call_settled_n_times(context, n):
    counts = {}
    for r in context.world.log().settlements():
        counts[r["body"].get("call")] = counts.get(r["body"].get("call"), 0) + 1
    bad = {c: k for c, k in counts.items() if k >= n}
    assert not bad, f"calls in {n} or more settlement records: {bad}"


@then("no call id appears in {n:d} catalogue entries")
@then("no call id appears in {n:d} catalogue entry")
def no_call_catalogued_n_times(context, n):
    counts = {}
    for r in context.world.log().catalogue():
        counts[r["body"].get("call")] = counts.get(r["body"].get("call"), 0) + 1
    bad = {c: k for c, k in counts.items() if k >= n}
    assert not bad, f"calls in {n} or more catalogue entries: {bad}"


@then("every catalogue entry resolves on its host to detail whose digest equals the entry's digest")
def catalogue_resolves(context):
    w = context.world
    for r in w.log().catalogue():
        b = r["body"]
        data = w.api.detail(w.job_id, b.get("call"))
        assert sha256(data) == b.get("digest"), (
            f"the detail of {b.get('call')} on {b.get('host')} has the digest {sha256(data)}, "
            f"and its catalogue entry says {b.get('digest')}")


# --- FS-378


@then('the first answer drome gives about "{job:Name}" already holds the closing record of '
      '"{call:Name}"')
def first_answer_holds_closing(context, job, call):
    w = context.world
    of_job(w, job)
    if w.first_answer is None:
        raise AssertionError("drome was not restarted, so it gave no first answer")
    call_id = w.call_id(call)
    assert w.first_answer.closings(call_id), (
        f"drome's first answer after the restart holds {len(w.first_answer)} records, and no "
        f"closing record of {call} ({call_id})")


# --- what an intent record says (area 1.2)


def intent_body(w, call):
    log = w.log()
    rec = w.intent_of(call, log)
    if rec is None:
        w.call_id(call, log)  # names what the log holds of the call instead
        raise AssertionError(f"the job log holds no intent record for {call}")
    return rec["body"]


@then('the intent record of "{call:Name}" gives the class "{cls:Name}"')
def intent_class(context, call, cls):
    got = intent_body(context.world, call).get("class")
    assert got == cls, f"the intent record of {call} gives the class {got!r}, not {cls!r}"


@then('the intent record of "{call:Name}" names the compensation "{tool:Name}" with its version')
def intent_compensation_tool(context, call, tool):
    """{"tool": <name>, "version": <n>}, the version the compensating tool was registered at."""
    w = context.world
    got = intent_body(w, call).get("compensation")
    want = {"tool": tool, "version": w.versions.get(tool)}
    assert isinstance(got, dict) and (name_of(got.get("tool")), got.get("version")) == (
        tool, want["version"]), f"the intent record of {call} names the compensation {got!r}, not {want}"


@then('the intent record of "{call:Name}" names the compensation "{none:Name}"')
def intent_compensation_none(context, call, none):
    got = intent_body(context.world, call).get("compensation")
    assert got == none, f"the intent record of {call} names the compensation {got!r}, not {none!r}"


@then('the intent record of "{call:Name}" names the secret "{secret:Name}" version {version:d}')
def intent_secret(context, call, secret, version):
    got = intent_body(context.world, call).get("secret")
    assert isinstance(got, dict) and (name_of(got.get("name")), got.get("version")) == (
        secret, version), f"the intent record of {call} names the secret {got!r}"


@then('the job log holds {n:d} proposed-action record for "{tool:Name}" with the digest of '
      '{args:Json}')
@then('the job log holds {n:d} proposed-action records for "{tool:Name}" with the digest of '
      '{args:Json}')
def proposed_records(context, n, tool, args):
    """A proposed record naming the tool, whose arguments digest is that of an artifact holding
    those arguments."""
    w = context.world
    recs = [r["body"] for r in w.log().kind("proposed") if name_of(r["body"].get("tool")) == tool]
    matching = []
    for b in recs:
        digest = b.get("arguments")
        data = w.api.artifact(digest) if digest else b""
        if digest and sha256(data) == digest and w.artifact_json(digest) == args:
            matching.append(b)
    assert len(matching) == n and len(recs) == n, (
        f"the job log holds {len(recs)} proposed records for {tool}, {len(matching)} of them with "
        f"the digest of {args}; the scenario expects {n}")


@then('attempt "{attempt:Name}" made no call after "{call:Name}"')
def no_call_after(context, attempt, call):
    """No intent of the attempt, to a tool or a model, after the first record naming the call."""
    w = context.world
    log = w.log()
    a = w.attempt_id(attempt)
    call_id = w.call_id(call, log)
    first = min(r["seq"] for r in log.records if call_id in (
        r["body"].get("call"), (r["body"].get("names") or {}).get("call")))
    later = [r["body"].get("call") for r in log.kind("intent", attempt=a) if r["seq"] > first]
    assert not later, f"{attempt} made the calls {later} after {call}"


# --- identities (FS-54)


@given('"{node:Name}" has had attempts "{a1:Name}" and "{a2:Name}", each making calls')
def had_two_attempts(context, node, a1, a2):
    """Its first attempt calls probe-reads twice; drome is stopped at P3 of the second call and
    restarted, so that attempt is interrupted and a second one re-derives the node, making the
    same calls (area 1.1, FS-16, FS-17)."""
    w = context.world
    if node != w.node_name:
        raise AssertionError(f"the job has no node {node}")
    tool = next(t for t in w.node.get("tools") or [] if w.classes.get(t) == "reads")
    w.declare_call("first", tool, {"q": 1})
    w.declare_call("second", tool, {"q": 2})
    w.crash("second", "P3")
    w.restart()
    w.attempt_specs[a1] = (node, 1)
    w.attempt_specs[a2] = (node, 2)
    for alias in (a1, a2):
        a = w.attempt_id(alias)
        made = w.log().kind("intent", attempt=a)
        assert made, f"{alias} ({a}) made no call"


@when('the job log of "{job:Name}" is read')
def job_log_read(context, job):
    w = context.world
    of_job(w, job)
    w.read_log = w.log()


def read_log(w):
    return getattr(w, "read_log", None) or w.log()


@then("every intent record names an attempt identity")
def every_intent_identity(context):
    log = read_log(context.world)
    intents = log.kind("intent")
    assert intents, "the job log holds no intent record"
    keys = {"job", "jobVersion", "node", "attempt", "policyVersion"}
    bad = [r["body"].get("call") for r in intents
           if not isinstance(r["body"].get("identity"), dict) or not keys <= set(r["body"]["identity"])]
    assert not bad, f"intent records that name no identity with {sorted(keys)}: {bad}"


def identity_of(w, log, alias):
    a = w.attempt_id(alias)
    started = [b for b in log.attempts_of(w.node_name) if b.get("attempt") == a]
    if not started:
        raise AssertionError(f"the job log holds no attempt-started record of {alias} ({a})")
    return a, started[0].get("identity")


@then('the identities of "{a1:Name}" and "{a2:Name}" differ')
def identities_differ(context, a1, a2):
    w = context.world
    log = read_log(w)
    x, y = identity_of(w, log, a1)[1], identity_of(w, log, a2)[1]
    assert x and y and x != y, f"{a1} and {a2} have the identities {x} and {y}"


@then('each identity names "{job:Name}", its version, "{node:Name}", its attempt and the policy '
      'version of "{same:Name}"')
def identity_fields(context, job, node, same):
    """Each intent's identity is its attempt's, as attempt-started records it, and names the
    job's id, the version it was admitted at, the node, the attempt, and the policy version:
    "base@1" for a job that declares no policy (ARCHITECTURE.md, "The log's records")."""
    w = context.world
    of_job(w, job)
    if same != job:
        raise AssertionError(f"the step names {job} and then {same}")
    log = read_log(w)
    admitted = log.kind("admitted")
    version = admitted[0]["body"].get("version") if admitted else None
    policy = (f"{w.policy_name()}@{w.policy_version}" if w.policy is not None else "base@1")
    for r in log.kind("intent"):
        b = r["body"]
        ident = b.get("identity") or {}
        want = {"job": w.job_id, "jobVersion": version, "node": node, "attempt": b.get("attempt"),
                "policyVersion": policy}
        got = {k: ident.get(k) for k in want}
        assert got == want, f"the intent of {b.get('call')} names the identity {ident}, not {want}"
        started = [s for s in log.attempts_of(node) if s.get("attempt") == b.get("attempt")]
        assert started and started[0].get("identity") == ident, (
            f"the identity in the intent of {b.get('call')} is not the one its attempt was "
            f"started with: {started[0].get('identity') if started else None}")


# --- no record carries a secret (FS-57)


def digests_in(value):
    """Every artifact reference in a record: a value of 64 lowercase hex characters."""
    if isinstance(value, dict):
        for v in value.values():
            yield from digests_in(v)
    elif isinstance(value, list):
        for v in value:
            yield from digests_in(v)
    elif isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value):
        yield value


@then("no job-log record, catalogue entry, execution-detail log, lineage record or stored artifact "
      "contains them")
def no_record_holds_secret(context):
    """Every record of the log — catalogue entries and lineage records among them — the detail
    each catalogue entry references, and every artifact any record references."""
    w = context.world
    if not w.values:
        raise AssertionError("the scenario declared no secret")
    import base64
    needles = []
    for v in w.values.values():
        raw = v.encode()
        needles += [raw, base64.b64encode(raw), raw.hex().encode(), raw.hex().upper().encode()]

    def holds(data):
        return any(n in data for n in needles)
    log = w.log()
    for r in log.records:
        assert not holds(json.dumps(r, ensure_ascii=False).encode()), (
            f"the {r.get('kind')} record at seq {r.get('seq')} holds a secret's value or an encoding")
    for r in log.catalogue():
        data = w.api.detail(w.job_id, r["body"].get("call"))
        assert not holds(data), f"the execution detail of {r['body'].get('call')} holds a secret"
    for d in sorted({d for r in log.records for d in digests_in(r["body"])}):
        data = w.api.artifact_or_none(d)
        assert data is None or not holds(data), f"the stored artifact {d} holds a secret"
