# SPDX-License-Identifier: Apache-2.0
"""Nodes, attempts, questions and the store, as view(show='state') and the store show them."""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import then  # noqa: E402

from support import contracts as ct  # noqa: E402
from support import types  # noqa: E402,F401
from support import waits  # noqa: E402
from support.records import name_of  # noqa: E402


def attempts(w, node):
    return w.node_info(node).get("attempts") or []


@then('the recorded outcome of "{node:Name}" is "{outcome:Name}"')
def node_outcome(context, node, outcome):
    got = context.world.node_info(node).get("outcome")
    assert got == outcome, f"the recorded outcome of {node} is {got!r}, not {outcome!r}"


@then('the state of "{node:Name}" is "{state:Name}"')
def node_state(context, node, state):
    got = context.world.node_info(node).get("state")
    assert got == state, f"the state of {node} is {got!r}, not {state!r}"


@then('the recorded outcome of attempt "{attempt:Name}" is "{outcome:Name}"')
def attempt_outcome(context, attempt, outcome):
    w = context.world
    a = w.attempt_id(attempt)
    found = [x for x in attempts(w, w.node_name) if x.get("attempt") == a]
    if not found:
        raise AssertionError(f"view(show='state') holds no attempt {attempt} ({a}) of {w.node_name}")
    got = found[0].get("outcome")
    assert got == outcome, f"the recorded outcome of {attempt} is {got!r}, not {outcome!r}"


def besides(w, node, attempt):
    a = w.attempt_id(attempt)
    return [x for x in attempts(w, node) if x.get("attempt") != a]


@then('"{node:Name}" has exactly {n:d} attempt besides "{attempt:Name}"')
@then('"{node:Name}" has exactly {n:d} attempts besides "{attempt:Name}"')
def exactly_n_besides(context, node, n, attempt):
    w = context.world
    others = besides(w, node, attempt)
    assert len(others) == n, (f"{node} has {len(others)} attempts besides {attempt}: "
                              f"{[x.get('attempt') for x in others]}")
    w.that_attempt = others[0].get("attempt") if n == 1 else None


@then('"{node:Name}" has no attempt besides "{attempt:Name}"')
def none_besides(context, node, attempt):
    others = besides(context.world, node, attempt)
    assert not others, f"{node} has attempts besides {attempt}: {[x.get('attempt') for x in others]}"


@then('the lineage of that attempt names "{attempt:Name}" as the attempt it replaces')
def lineage_replaces(context, attempt):
    """In the attempt's lineage record, attempt-started, and in the state view(show='state') gives."""
    w = context.world
    if not w.that_attempt:
        raise AssertionError("no single attempt was found before this step")
    a = w.attempt_id(attempt)
    started = [b for b in w.log().attempts_of(w.node_name) if b.get("attempt") == w.that_attempt]
    assert started, f"the job log holds no attempt-started record of {w.that_attempt}"
    assert started[0].get("replaces") == a, (
        f"the lineage of {w.that_attempt} names {started[0].get('replaces')!r} as replaced, "
        f"not {attempt} ({a})")
    state = [x for x in attempts(w, w.node_name) if x.get("attempt") == w.that_attempt]
    assert state and state[0].get("replaces") == a, (
        f"view(show='state') says {w.that_attempt} replaces {state[0].get('replaces') if state else None!r}")


@then('"{node:Name}" has exactly {n:d} open question, addressed to a person')
@then('"{node:Name}" has exactly {n:d} open questions, addressed to a person')
def open_questions_to_person(context, node, n):
    w = context.world

    def opened():
        return [q for q in w.node_info(node).get("questions") or [] if q.get("open")]
    # Read again until drome has raised them (issue #330, area 1.17: under load the question of a
    # node's last failure came after the When step had settled). None expected is read once.
    qs = waits.until(w, opened, lambda got: len(got) == n) if n else opened()
    to = [q.get("addressedTo") for q in qs]
    assert len(qs) == n and all(t == "person" for t in to), (
        f"{node} has {len(qs)} open questions, addressed to {to}; the scenario expects {n}, "
        "each to a person")
    w.that_question = qs[0] if n == 1 else None


@then('"{node:Name}" has exactly {n:d} open question')
@then('"{node:Name}" has exactly {n:d} open questions')
def open_questions(context, node, n):
    """Whoever it is addressed to (FS-105: who answers is area 4's)."""
    w = context.world
    qs = [q for q in w.node_info(node).get("questions") or [] if q.get("open")]
    assert len(qs) == n, (f"{node} has {len(qs)} open questions, addressed to "
                          f"{[q.get('addressedTo') for q in qs]}; the scenario expects {n}")
    w.that_question = qs[0] if n == 1 else None


@then('that question names the call "{call:Name}" and the tool "{tool:Name}"')
def question_names(context, call, tool):
    w = context.world
    if not w.that_question:
        raise AssertionError("no single question was found before this step")
    names = w.that_question.get("names") or {}
    call_id = w.call_id(call)
    assert names.get("call") == call_id and name_of(names.get("tool")) == tool, (
        f"the question names {names}, not the call {call} ({call_id}) and the tool {tool}")


@then('no output of "{node:Name}" can be read from the store')
def no_output_readable(context, node):
    """FS-8: every read of the node's output is refused or finds nothing. Its output is what its
    model answered last, or, for a program, what its attempts handed over as their `emitted`
    records name it (area 1.4); nothing may publish it. Only the node's own publications count:
    another node of the job may publish (BS-109)."""
    w = context.world
    log = w.log()
    published = [r for r in log.kind("publication") if r["body"].get("node") in (node, None)]
    assert not published, f"the job log holds publication records: {[r['body'] for r in published]}"
    text = w.final_answer()
    digests = [hashlib.sha256(data).hexdigest() for data in (text.encode(), json.dumps(text).encode())]
    attempts = {a.get("attempt") for a in log.attempts_of(node)}
    digests += [r["body"].get("output") for r in log.kind("emitted")
                if r["body"].get("attempt") in attempts and r["body"].get("output")]
    for digest in digests:
        got = w.api.artifact_or_none(digest)
        assert got is None, f"the store served {digest}, the output of {node}: {got[:200]!r}"


@then('no output of "{node:Name}" is published, and no node reads one')
def no_output_published_nor_read(context, node):
    """From fixes-13 a failed output is readable by its digest as evidence (FS-694): no publication
    of the node, and no node given any of its outputs as an input. Only the node's own
    publications count: another node of the job may publish (BS-109)."""
    w = context.world
    log = w.log()
    published = [r for r in log.kind("publication") if r["body"].get("node") in (node, None)]
    assert not published, f"the job log holds publication records: {[r['body'] for r in published]}"
    text = w.final_answer()
    digests = [hashlib.sha256(data).hexdigest() for data in (text.encode(), json.dumps(text).encode())]
    attempts = {a.get("attempt") for a in log.attempts_of(node)}
    digests += [r["body"].get("output") for r in log.kind("emitted")
                if r["body"].get("attempt") in attempts and r["body"].get("output")]
    readers = ct.readers_of(log, digests)
    assert not readers, f"nodes were given an output of {node} as an input: {readers}"


# --- area 1.2


@then('the recorded kind of "{node:Name}" is "{kind:Name}"')
def recorded_kind(context, node, kind):
    """As view(show='state') gives it, and as the admitted record holds it (FS-27)."""
    w = context.world
    got = w.node_info(node).get("kind")
    admitted = w.log().kind("admitted")
    recorded = {n.get("name"): n.get("kind") for n in
                (admitted[0]["body"].get("nodes") if admitted else []) or []}
    assert got == kind and recorded.get(node) == kind, (
        f"the recorded kind of {node} is {got!r} in view(show='state') and {recorded.get(node)!r} in "
        f"the admitted record, not {kind!r}")


@then('"{node:Name}" has {n:d} started attempt')
@then('"{node:Name}" has {n:d} started attempts')
def started_attempts(context, node, n):
    got = context.world.log().attempts_of(node)
    assert len(got) == n, f"{node} has {len(got)} started attempts, not {n}"


@then('every started attempt of "{node:Name}" is recorded with isolation "{isolation:Name}"')
def attempts_isolation(context, node, isolation):
    """Every attempt-started record of the node says `isolation`. With none started, there is
    none to say anything, which is what "none" means (BS-31)."""
    got = [(a.get("attempt"), a.get("isolation")) for a in context.world.log().attempts_of(node)]
    bad = [g for g in got if g[1] != isolation]
    assert not bad, f"attempts of {node} recorded with another isolation than {isolation}: {bad}"


@then('the failure class of attempt "{attempt:Name}" is "{cls:Name}" from source "{source:Name}"')
def failure_class(context, attempt, cls, source):
    """From the attempt's last attempt-ended record: an attempt that waited for an approval
    ended blocked first, then failed (FS-38)."""
    w = context.world
    a = w.attempt_id(attempt)
    ended = w.log().kind("attempt-ended", attempt=a)
    if not ended:
        raise AssertionError(f"the job log holds no attempt-ended record of {attempt} ({a})")
    b = ended[-1]["body"]
    assert (b.get("outcome"), b.get("class"), b.get("classSource")) == ("failed", cls, source), (
        f"{attempt} last ended {b.get('outcome')!r}, class {b.get('class')!r} from "
        f"{b.get('classSource')!r}; the scenario expects failed, {cls!r} from {source!r}")
