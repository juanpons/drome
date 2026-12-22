# SPDX-License-Identifier: Apache-2.0
"""What a failed attempt leaves (BEHAVIOUR-SPECS.md, 1.16, BS-673 to BS-675; ARCHITECTURE.md,
"drome's API, from area 1.16"): a unit's streams kept, cut and labelled; a failure's reason quoting
the end of standard error; an output that failed, readable by its digest alone as evidence.

How the scenarios are set up is support/failed_attempts.py's docstring.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then  # noqa: E402

from support import contracts as ct  # noqa: E402
from support import failed_attempts as fa  # noqa: E402
from support import outside as oa  # noqa: E402
from support import types  # noqa: E402,F401


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- BS-673: a program's and a Check's streams


@given('"{node:Name}" is a program node reading an input private to "{principal:Name}", whose command '
       'writes "{out:Name}" and then 3 MiB to standard output and "{err:Name}" to standard error, and '
       'then hands over its output and exits 0')
def streams_hands_over(context, node, principal, out, err):
    fa.streams_program(context.world, node, out, err, hands_over=True)
    if principal != fa.PRINCIPAL:
        raise AssertionError(f"the scenario's principal is {fa.PRINCIPAL}, not {principal}")


@given('"{node:Name}" is a program node reading an input private to "{principal:Name}", whose command '
       'writes "{out:Name}" and then 3 MiB to standard output and "{err:Name}" to standard error, and '
       'then exits 1 without handing over an output')
def streams_fails(context, node, principal, out, err):
    fa.streams_program(context.world, node, out, err, hands_over=False)
    if principal != fa.PRINCIPAL:
        raise AssertionError(f"the scenario's principal is {fa.PRINCIPAL}, not {principal}")


@given('"{node:Name}"\'s output has the Check "{check:Name}", run in a unit, which writes "{m:Name}" to '
       'standard error and passes')
def unit_check(context, node, check, m):
    fa.unit_check(context.world, node, check, m)


@then('the ending record of the attempt of "{node:Name}" names the digests of its standard output and '
      'its standard error')
def ending_names_streams(context, node):
    w = context.world
    streams = fa.streams_of_attempt(w, node)
    a, body = fa.ended_record(w, node)
    named = json.dumps(body.get("streams"))
    missing = [n for n, d in streams.items() if d not in named]
    assert not missing, (f"the ending record of {a} names the streams {body.get('streams')!r}, not the "
                         f"digests of its {', '.join(missing)}: {streams}")
    fa.state(w)["streams"] = streams


def streams(w):
    s = fa.state(w).get("streams")
    if s is None:
        node = fa.state(w).get("node")
        s = fa.state(w)["streams"] = fa.streams_of_attempt(w, node)
    return s


@then('reading the standard output\'s digest through each surface gives its first 1048576 bytes, starting '
      '"{out:Name}", marked with the number of bytes left out')
def stdout_cut(context, out):
    w = context.world
    s = fa.state(w)
    if s.get("out") != out:
        raise AssertionError(f"the scenario's program writes {s.get('out')!r}, not {out!r}")
    digest = streams(w)["stdout"]
    written = len(out) + fa.LARGE
    want = (out + "a" * (fa.CUT - len(out))).encode()
    mark = re.compile(rb"drome: %d bytes left out" % (written - fa.CUT))
    problems = []
    for surface in fa.SURFACES:
        got = fa.read(w, surface, oa.OWNER, digest)
        data = got["bytes"]
        if got["refused"]:
            problems.append(f"{surface} refused it: {got['said']}")
        elif data[:fa.CUT] != want:
            problems.append(f"{surface} gave {got['said']}, beginning {data[:40]!r}, not the first "
                            f"{fa.CUT} bytes written")
        elif not mark.search(data[fa.CUT:]):
            problems.append(f"{surface} gave, after the first {fa.CUT} bytes, {data[fa.CUT:][:200]!r}, "
                            f"not drome's line naming the {written - fa.CUT} bytes left out")
    no_problems(f"the standard output {digest}", problems)


@then('reading the standard error\'s digest through each surface gives "{err:Name}"')
def stderr_read(context, err):
    w = context.world
    digest = streams(w)["stderr"]
    problems = []
    for surface in fa.SURFACES:
        got = fa.read(w, surface, oa.OWNER, digest)
        if got["refused"] or not fa.same(got["bytes"], err.encode()):
            problems.append(f"{surface} gave {got['said']}: {got['bytes'][:200]!r}")
    no_problems(f"the standard error {digest}", problems)


@then('both are labelled private to "{principal:Name}"')
def both_private(context, principal):
    w = context.world
    problems = [f"{name} {d} carries {fa.labels(w, d)}" for name, d in streams(w).items()
                if not fa.private_to(fa.labels(w, d), principal)]
    no_problems(f"the streams are not private to {principal}", problems)


@then('"{who:Name}" is refused both through each surface')
def member_refused(context, who):
    w = context.world
    if who != fa.MEMBER:
        raise AssertionError(f"the scenario's member is {fa.MEMBER}, not {who}")
    problems = []
    for name, d in streams(w).items():
        for surface in fa.SURFACES:
            got = fa.read(w, surface, who, d)
            if not got["refused"]:
                problems.append(f"{surface} gave {who} the {name} {d}: {got['said']}")
    no_problems(f"{who} was not refused", problems)


@then('the result record of "{check:Name}" names the digest of a standard error that reads "{m:Name}"')
def check_stderr(context, check, m):
    w = context.world
    log = w.log()
    results = [r["body"] for r in log.kind("check") if ct.check_named(r) == check]
    if not results:
        raise AssertionError(f"the job log holds no result record of {check}")
    named = set(re.findall(r"[0-9a-f]{64}", json.dumps(results)))
    kept = {s.get("digest") for s in fa.stream_records(w, name="stderr") if s.get("check") is not None}
    found = []
    for d in named & kept if kept else named:
        data = w.api.artifact_or_none(d)
        if data is not None and fa.same(data, m.encode()):
            found.append(d)
    assert found, (f"no digest the result records of {check} name is of a standard error reading {m!r}: "
                   f"they name {sorted(named)}, and the check's stream records are {sorted(kept)}")


@then('"{check:Name}" did not run')
def check_did_not_run(context, check):
    w = context.world
    ran = [r["body"] for r in w.log().kind("check") if ct.check_named(r) == check]
    assert not ran, f"{check} ran: {ran}"


# --- BS-674: the reason quotes the end of standard error


@given('"{node:Name}" is a program node whose command writes the lines "line {a:d}" to "line {b:d}" to '
       'standard error and exits 1')
def writes_lines(context, node, a, b):
    fa.stderr_program(context.world, node, fa.lines_script(a, b))


@given('"{node:Name}" is a program node whose command writes one line of {n:d} "x" to standard error and '
       'exits 1')
def writes_long_line(context, node, n):
    fa.stderr_program(context.world, node, fa.long_line_script(n))


@given('"{node:Name}" is a program node whose command writes nothing and exits 1')
def writes_nothing(context, node):
    fa.stderr_program(context.world, node, "exit 1")


@then('the failure\'s reason of the attempt of "{node:Name}" ends with the lines "line {a:d}" to '
      '"line {b:d}", and no other')
def reason_ends_lines(context, node, a, b):
    reason = fa.failure_reason(context.world, node)
    q = fa.quoted(reason)
    want = "\n".join(f"line {i}" for i in range(a, b + 1))
    assert q == want and reason.rstrip("\n").endswith(want), (
        f"the reason of {node} quotes {q!r}, not the lines line {a} to line {b} alone: {reason[-800:]!r}")


@then('the failure\'s reason of the attempt of "{node:Name}" ends with the last {n:d} bytes of that line')
def reason_ends_bytes(context, node, n):
    reason = fa.failure_reason(context.world, node)
    q = fa.quoted(reason)
    assert q == "x" * n and reason.rstrip("\n").endswith("x" * n), (
        f"the reason of {node} quotes {len(q or '')} bytes, {(q or '')[:40]!r}…, not the line's last {n}: "
        f"{reason[:300]!r}")


@then('the failure\'s reason of the attempt of "{node:Name}" ends with no quoted line')
def reason_quotes_nothing(context, node):
    reason = fa.failure_reason(context.world, node)
    assert fa.quoted(reason) is None, f"the reason of {node} quotes standard error: {reason[-400:]!r}"


@then('the reason of the question of "{node:Name}" equals the failure\'s reason of its attempt')
def question_reason(context, node):
    w = context.world
    reason = fa.failure_reason(w, node)
    got, _ = fa.question_reason(w, node)
    assert got == reason, f"the question of {node} gives the reason {got!r}, not its attempt's {reason!r}"


# --- BS-675: an output that failed its contract


@given('"{node:Name}" is a derivation node on "{model:Name}" with the contract "drome/json" and no '
       'escalation pool, whose output "{reader:Name}" reads')
def json_contract(context, node, model, reader):
    if model != "tm":
        raise AssertionError(f"the scenario's model is tm, not {model}")
    fa.rejected_setting(context.world, node, reader)


@given('"{model:Name}" answers "{node:Name}" with the final answer \'{text}\'')
def final_answer_text(context, model, node, text):
    w = context.world
    if node != w.node_name:
        raise AssertionError(f"the scenario's first node is {w.node_name}, not {node}")
    w.script = []
    w.final_text = text
    fa.state(w)["text"] = text


def rejected_digest(w, node):
    asked = [q for q in w.questions(node, open_only=False)]
    if not asked:
        raise AssertionError(f"{node} has no question")
    names = asked[-1].get("names") or {}
    d = names.get("rejected") if isinstance(names, dict) else None
    if not isinstance(d, str):
        raise AssertionError(f"the question of {node} names {names!r}, no rejected digest beside its reason")
    return d


@then('the question of "{node:Name}" names a digest beside its reason')
def question_names_digest(context, node):
    w = context.world
    reason, body = fa.question_reason(w, node)
    if not reason:
        raise AssertionError(f"the question of {node} gives no reason: {body}")
    fa.state(w)["rejected"] = rejected_digest(w, node)


@then('reading that digest through each surface gives \'{text}\', labelled as the attempt of "{node:Name}"')
def read_rejected(context, text, node):
    w = context.world
    d = fa.state(w).get("rejected") or rejected_digest(w, node)
    a = fa.attempt_of(w, node)
    problems = []
    for surface in fa.SURFACES:
        got = fa.read(w, surface, oa.OWNER, d)
        if got["refused"] or not fa.same(got["bytes"], text.encode()):
            problems.append(f"{surface} gave {got['said']}: {got['bytes'][:200]!r}")
    rejected = [r["body"] for r in w.log().kind("rejected") if r["body"].get("digest") == d]
    if not rejected or rejected[-1].get("attempt") != a:
        problems.append(f"no rejected record names {d} as the output of {a}: {rejected}")
    labels = fa.labels(w, d)
    if not all(k in labels for k in ("confidentiality", "use", "integrity")):
        problems.append(f"its labels are {labels}")
    no_problems(f"the failed output {d} of {node}", problems)


@then('no publication names that digest')
def no_publication_names(context):
    w = context.world
    d = fa.state(w).get("rejected")
    if not d:
        raise AssertionError("the scenario read no failed output's digest before this step")
    named = [r["body"] for r in w.log().kind("publication") if d in json.dumps(r["body"])]
    assert not named, f"publications name {d}: {named}"


@then('"{node:Name}" has not started')
def has_not_started(context, node):
    started = context.world.log().attempts_of(node)
    assert not started, f"{node} has started: {[s.get('attempt') for s in started]}"
