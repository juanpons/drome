# SPDX-License-Identifier: Apache-2.0
"""Replacement and staleness: a re-derived output supersedes the one before it, whatever read it
is stale and handled as it declares, a stale effect asks, and one output is read by all its
consumers (BS-88 to BS-94; ARCHITECTURE.md, "drome's API, from area 2.3").

The job is area 2.1's, a program producer "p1" and a consumer "n1" (test/steps/artifacts.py);
the Background registers the test model "tm", so a consumer the scenario says nothing more of is
an agent node on it. A re-derivation is asked for through the API, `rederive(job, node)`.

A producer whose re-derivation must publish content of the scenario's choosing is a chooser: its
program asks REPORTER, at each attempt, what to hand over (programs.emit_chosen), and the test
scripts REPORTER's answer before the attempt starts. A producer the scenario calls deterministic
hands over the same bytes at every attempt. Consumers' final answers are numbered by "tm" (its
"numbered" script), so that a consumer re-derived publishes content different from its first.

What drome did is read from the job log — `supersession`, `stale`, `staleness`, `withdrawn`,
`publication`'s `supersedes`, the `ready` and `read` records of a reused input, and `intent` —
and a node's state and questions from view(show='state').
"""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import contracts as ct  # noqa: E402
from support import programs, types  # noqa: E402,F401
from support.producers import produce  # noqa: E402
from support.records import name_of, sha256  # noqa: E402
from support.world import RUNNING, SETTLE_WAIT  # noqa: E402

PERSON = "person-1"   # the test person who answers: the tests' user, named the policy's approver
MODEL = "tm"          # the model an effect node runs on, when the scenario registered none
CALM = 3.0            # how long the log must not grow, with nothing left to do, for it to settle
TEXT = re.compile(r"[a-z0-9-]+")  # what a chooser can be told to hand over
COMPENSATION = re.compile(r"[^@\s]+@\d+")  # a stale effect's question names its tool so


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def nodes_of(w):
    return [w.node_name, *w.extra_nodes]


def publications(w, node, log=None):
    return ct.publications_of(log or w.log(), node=node)


def refs(w, node, log=None):
    return [r["body"].get("artifact") for r in publications(w, node, log)]


# --- producers the test chooses the output of


def choose(w, node, text):
    """What the chooser `node` hands over at its next attempt: the JSON string of `text`."""
    if not TEXT.fullmatch(text):
        raise AssertionError(f"a chooser hands over a text of lowercase letters, digits and '-', "
                             f"not {text!r}")
    w.choices[node] = text
    w.emitted[node] = json.dumps(text).encode()
    answer = "".join(f"@{n}={t};" for n, t in w.choices.items())
    w.ensure_reporter().control("script", {"results": [], "then": answer})


def chooser(w, node, text=None):
    """Makes the program node `node` a chooser, told `text`, or a text of its own; a chooser
    already keeps its text unless `text` is given."""
    if node in w.deterministic:
        raise AssertionError(f"{node} is deterministic, so it cannot be told what to hand over")
    spec = w.node_spec(node)
    if not spec.get("program"):
        w.program(node)
    parts = w.producers.setdefault(node, {})
    parts["emit"] = programs.emit_chosen(node)
    produce(w, node)
    if text is None and node in w.choices:
        text = w.choices[node]
    choose(w, node, text or f"{node}-{programs.nonce()}")


def prepare(w, choosers=None):
    """Before the job is admitted: every program producer the scenario did not call
    deterministic is a chooser, unless `choosers` names them; the model numbers its answers."""
    if w.job_id:
        return
    for node in (choosers if choosers is not None else nodes_of(w)):
        if w.node_spec(node).get("program") and node not in w.deterministic \
                and node not in w.choices:
            chooser(w, node)
    w.tm_numbered = True


def publish_all(w, nodes=None):
    """Admits the job if it is not yet, and waits until each of `nodes`, every node of the job
    by default, has published an output; each output published is kept in its history."""
    w.ensure_applied()
    nodes = nodes or nodes_of(w)
    w.wait_for(f"the outputs of {', '.join(nodes)} published",
               lambda: all(publications(w, n) for n in nodes))
    log = w.log()
    for n in nodes:
        if n in w.emitted and not w.history.get(n):
            w.history[n] = [w.emitted[n]]
        found = refs(w, n, log)
        if n in w.history and sha256(w.history[n][0]) != found[0]:
            raise AssertionError(f"{n} published {found[0]}, not the digest of the "
                                 f"{w.history[n][0][:80]!r} it handed over")


# --- waiting for staleness to be handled


def pending(w, log, nodes):
    """The nodes drome still has something to do for: running or admitted, or recorded stale —
    or answered about being stale — after the last `staleness` record that handled them. The last
    answer to a stale effect's questions is always followed by one (ARCHITECTURE.md,
    "Compensation")."""
    out = []
    asked = {r["body"].get("question"): r["body"].get("node") for r in log.kind("question")}
    for node in nodes_of(w):
        if (nodes.get(node) or {}).get("state") in RUNNING:
            out.append(node)
            continue
        marks = [r["seq"] for r in log.kind("stale", node=node)]
        marks += [r["seq"] for r in log.kind("answer") if asked.get(r["body"].get("question")) == node]
        handled = [r["seq"] for r in log.kind("staleness", node=node)]
        if marks and max(marks) > max(handled, default=0):
            out.append(node)
    return out


def settle_staleness(w):
    """Waits until no node has anything left to do and the log has not grown for CALM seconds,
    or SETTLE_WAIT has passed; what is still pending then is the Then steps' to find."""
    deadline = time.time() + SETTLE_WAIT
    size, since = -1, time.time()
    while time.time() < deadline and w.drome.alive():
        log = w.log()
        if len(log) != size:
            size, since = len(log), time.time()
        elif not pending(w, log, (w.job() or {}).get("nodes") or {}) and time.time() - since > CALM:
            return
        time.sleep(0.5)


def rederive(w, node, text=None):
    """Re-derives `node` through the API once every node has published, the chooser told `text`
    first if given; then waits for its new attempt to end — and, when it hands over something
    new, for its publication — and for what follows to settle."""
    publish_all(w)
    log = w.log()
    before = refs(w, node, log)
    w.before = {"node": node, "reference": before[-1], "data": w.api.artifact(before[-1])}
    started = len(log.attempts_of(node))
    if text is not None:
        choose(w, node, text)
    w.api.rederive(w.job_id, node)
    w.rederived = node

    def ended():
        log = w.log()
        attempts = log.attempts_of(node)
        if len(attempts) <= started:
            return None
        return log.kind("attempt-ended", attempt=attempts[started].get("attempt"))
    w.wait_for(f"the attempt re-deriving {node} ended", ended)
    if text is not None:
        w.wait_for(f"{node} published again", lambda: len(refs(w, node)) > len(before))
        w.history.setdefault(node, []).append(w.emitted[node])
    settle_staleness(w)


# --- the Givens


@given('the output of "{node:Name}" is published, holding "{text:Name}"')
def published_holding(context, node, text):
    w = context.world
    chooser(w, node, text)
    prepare(w)
    publish_all(w, [node])


@given('"{a:Name}" and "{b:Name}" have each published an output')
def two_published(context, a, b):
    w = context.world
    prepare(w)
    publish_all(w, [a, b])


@given('"{a:Name}", "{b:Name}" and "{c:Name}" have each published an output')
def three_published(context, a, b, c):
    w = context.world
    prepare(w)
    publish_all(w, [a, b, c])


@given('"{node:Name}" declares the staleness policy "{policy:Name}"')
def declares_policy(context, node, policy):
    context.world.node_spec(node)["staleness"] = policy


@given('"{node:Name}" is a deterministic program node whose output does not change')
def deterministic(context, node):
    """The same script at every attempt, handing over the same bytes."""
    w = context.world
    if node in w.choices:
        raise AssertionError(f"{node} was made a chooser before this step")
    if not w.node_spec(node).get("program") or node not in w.emitted:
        w.program(node)
        produce(w, node)
    w.deterministic.add(node)


def effect_node(w, node, tool, policy=None):
    """An agent node on the scenario's model, granted the acts tool `tool`, with no approval
    mode, so that its acts are made as soon as its model asks (FS-34)."""
    if node != w.node_name:
        raise AssertionError(f"{node} is not the scenario's node, whose calls it names")
    if not w.models:
        w.register_model(MODEL)
    if w.classes.get(tool) != "acts":
        raise AssertionError(f"{tool} is not registered as an acts tool")
    spec = w.node_spec(node)
    spec.clear()
    spec.update({"kind": "effect", "model": w.models[0], "tools": [tool]})
    if policy:
        spec["staleness"] = policy
    return spec


@given('"{node:Name}" is an effect node with the tool "{tool:Name}", declaring the staleness '
       'policy "{policy:Name}"')
def effect_with_policy(context, node, tool, policy):
    effect_node(context.world, node, tool, policy)


def compensated_by(w, comp):
    """The acts tool whose manifest names `comp` as its compensating tool."""
    found = [t for t, s in w.settings.items()
             if isinstance((s or {}).get("compensation"), dict) and s["compensation"].get("tool") == comp]
    if len(found) != 1:
        raise AssertionError(f"{len(found)} tools of the scenario name {comp} as their "
                             "compensating tool, not one")
    return found[0]


def offering(w, node, comp, call):
    """What BS-93's node is before its producer is re-derived: an effect node on the model,
    granted the tool `comp` compensates, whose model makes `call` to it first, under a policy
    naming the tests' user, PERSON, its one approver; its staleness policy is the default."""
    tool = compensated_by(w, comp)
    effect_node(w, node, tool)
    w.declare_call(call, tool)
    if w.policy is None:
        w.policy = {}
    w.policy["approvers"] = [w.me()]
    prepare(w)
    return tool


def offers(names, comp):
    """Whether a question's `names` offers `comp`: its `compensation` is `comp@<version>`."""
    got = (names or {}).get("compensation") if isinstance(names, dict) else None
    return isinstance(got, str) and COMPENSATION.fullmatch(got) is not None and name_of(got) == comp


def open_offer(w, node, comp):
    """The open questions of `node`, as view(show='state') gives them, that offer `comp`."""
    return [q for q in w.questions(node) if offers(q.get("names"), comp)]


@given('"{node:Name}" is blocked on a question offering the compensation "{comp:Name}" for its '
       'settled call "{call:Name}"')
def blocked_on_offer(context, node, comp, call):
    """Its producer is re-derived with different content once every node has published, and the
    node, stale after an act, blocks with the question (ARCHITECTURE.md, "Staleness")."""
    w = context.world
    offering(w, node, comp, call)
    producer = next(iter(w.extra_nodes))
    rederive(w, producer, f"{producer}-{programs.nonce()}")
    qs = w.wait_for(f"{node} blocked on a question offering {comp}",
                    lambda: w.node_state() == "blocked" and open_offer(w, node, comp))
    if len(qs) != 1:
        raise AssertionError(f"{node} has {len(qs)} open questions offering {comp}, not one")
    w.offered = qs[0]


@given('"{job:Name}" also has the node "{node:Name}", which declares the outputs of "{a:Name}" and '
       '"{b:Name}" as inputs, so that it starts after "{after:Name}" ends')
def also_has_two_input_reader(context, job, node, a, b, after):
    """An agent node on the scenario's model, as the consumer is. It is ready once both inputs
    are published, so after `after` has ended, since `after` publishes as it ends."""
    w = context.world
    of_job(w, job)
    w.node_spec(a), w.node_spec(b)
    if after not in (a, b):
        raise AssertionError(f"{node} declares no input of {after}, so nothing makes it start "
                             "after it")
    w.extra_nodes[node] = {}
    w.inputs[node] = [a, b]


@given('"{node:Name}" has published an output from attempt "{attempt:Name}"')
def published_from_attempt(context, node, attempt):
    """The attempt alias names the attempt its publication record names."""
    w = context.world
    w.ensure_applied()
    found = w.wait_for(f"the output of {node} published", lambda: publications(w, node))
    w.attempt_aliases[attempt] = found[0]["body"].get("attempt")
    if not w.attempt_aliases[attempt]:
        raise AssertionError(f"the publication of the output of {node} names no attempt: "
                             f"{found[0]['body']}")


# --- the actions


@when('"{node:Name}" is re-derived and publishes "{text:Name}"')
def rederived_publishing(context, node, text):
    w = context.world
    if node not in w.choices:
        raise AssertionError(f"{node} was never told what to hand over, so it cannot be told again")
    if w.choices[node] == text:
        raise AssertionError(f"{node} already published {text!r}, so this is not different content")
    rederive(w, node, text)


@when('"{node:Name}" is re-derived and publishes different content')
def rederived_different(context, node):
    w = context.world
    prepare(w)
    if node not in w.choices:
        raise AssertionError(f"{node} was admitted before it could be told what to hand over")
    rederive(w, node, f"{node}-{programs.nonce()}")


@when('"{node:Name}" is re-derived and publishes the same content')
def rederived_same(context, node):
    w = context.world
    if node not in w.deterministic and node not in w.choices:
        raise AssertionError(f"the scenario never said {node} hands over the same content again")
    prepare(w)
    rederive(w, node)


def answer_offer(w, who, answer):
    if who != PERSON:
        raise AssertionError(f"the scenario's person is {PERSON}, not {who}")
    if not w.offered:
        raise AssertionError("no question offering a compensation was open before this step")
    w.api.answer(w.job_id, w.offered["question"], answer)
    settle_staleness(w)


@when('"{who:Name}" accepts the compensation')
def accepts(context, who):
    answer_offer(context.world, who, "accept")


@when('"{who:Name}" declines the compensation')
def declines(context, who):
    answer_offer(context.world, who, "decline")


@when('"{a:Name}" and "{b:Name}" both run to completion')
def both_complete(context, a, b):
    w = context.world
    w.node_spec(a), w.node_spec(b)
    w.ensure_applied()
    w.wait_for(f"{a} and {b} ended", lambda: all(
        (w.node_info(n).get("state") not in RUNNING) for n in (a, b)))
    w.settle()


# --- supersession (FS-137, FS-138, FS-142)


@then('there are {n:d} artifacts of "{node:Name}", with different references')
def artifacts_of(context, n, node):
    """Its publication records, each naming the digest of what it handed over, in order."""
    w = context.world
    got = refs(w, node)
    want = [sha256(b) for b in w.history.get(node) or []]
    assert len(got) == n and len(set(got)) == n, (
        f"{node} has {len(got)} publications, of {len(set(got))} references: {got}; the "
        f"scenario expects {n}, each different")
    assert got == want, f"{node} published {got}; what it handed over has the digests {want}"


@then('both resolve to the content they were published with')
def both_resolve(context):
    w = context.world
    node = w.rederived
    if not node:
        raise AssertionError("nothing was re-derived before this step")
    found, history = refs(w, node), w.history.get(node) or []
    if len(found) != len(history) or len(found) < 2:
        raise AssertionError(f"{node} has {len(found)} publications, and handed over "
                             f"{len(history)} outputs")
    for ref, data in zip(found, history):
        got = w.api.artifact_or_none(ref)
        assert got == data, (f"{ref}, an output of {node}, resolves to "
                             f"{got[:200] if got is not None else 'nothing'!r}, not {data[:200]!r}")


def supersessions(log, node):
    return log.kind("supersession", node=node)


def superseded(w, node, log):
    """The earlier and the later of `node`'s outputs, each published: the later's publication
    names the earlier as `supersedes`, and a supersession record says so."""
    found = publications(w, node, log)
    if len(found) < 2:
        raise AssertionError(f"{node} has {len(found)} publications, so nothing of it was "
                             "superseded")
    first, last = found[0]["body"], found[-1]["body"]
    assert last.get("supersedes") == first.get("artifact"), (
        f"the publication of {last.get('artifact')} names {last.get('supersedes')!r} as the "
        f"artifact it supersedes, not {first.get('artifact')}")
    recs = [r["body"] for r in supersessions(log, node)
            if r["body"].get("artifact") == first.get("artifact")
            and r["body"].get("by") == last.get("artifact")]
    assert recs, (f"the job log holds no supersession record of {first.get('artifact')} by "
                  f"{last.get('artifact')}: {[r['body'] for r in supersessions(log, node)]}")


@then('the lineage of the second names the first as the artifact it supersedes')
def second_supersedes_first(context):
    w = context.world
    if not w.rederived:
        raise AssertionError("nothing was re-derived before this step")
    superseded(w, w.rederived, w.log())


@then('the job log of "{job:Name}" holds {n:d} supersession record for the output of "{node:Name}"')
@then('the job log of "{job:Name}" holds {n:d} supersession records for the output of "{node:Name}"')
def supersession_count(context, job, n, node):
    w = context.world
    of_job(w, job)
    log = w.log()
    mine = set(refs(w, node, log))
    got = [r["body"] for r in log.kind("supersession")
           if r["body"].get("node") == node or r["body"].get("artifact") in mine]
    assert len(got) == n, f"the job log holds {len(got)} supersession records for {node}: {got}"


@then('the reference of the output of "{node:Name}" resolves to the same bytes as before')
def same_bytes(context, node):
    """Its latest publication names the reference it had before the re-derivation, which still
    resolves to what it did."""
    w = context.world
    before = w.before
    if not before or before["node"] != node:
        raise AssertionError(f"the reference of the output of {node} was not kept before it was "
                             "re-derived")
    now = refs(w, node)[-1]
    got = w.api.artifact_or_none(now)
    assert now == before["reference"] and got == before["data"], (
        f"the output of {node} is {now}, resolving to {got[:200] if got else got!r}; it was "
        f"{before['reference']}, resolving to {before['data'][:200]!r}")


# --- staleness (FS-139 to FS-142)


def stale_records(log, node):
    return log.kind("stale", node=node)


def of_stale(state):
    if state != "stale":
        raise AssertionError(f"a node is recorded stale by a record of its own; {state!r} is not")


@then('"{a:Name}" and "{b:Name}" are both recorded "{state:Name}"')
def both_stale(context, a, b, state):
    """Each has a stale record naming a supersession record the log holds."""
    of_stale(state)
    w = context.world
    log = w.log()
    seqs = {r["seq"] for r in log.kind("supersession")}
    problems = []
    for node in (a, b):
        recs = [r["body"] for r in stale_records(log, node)]
        if not recs:
            problems.append(f"{node} has no stale record")
        elif not any(x.get("supersession") in seqs for x in recs):
            problems.append(f"the stale records of {node}, {recs}, name no supersession record "
                            f"of the log's, {sorted(seqs)}")
    assert not problems, "; ".join(problems)


@then('"{node:Name}" is not recorded "{state:Name}"')
def not_stale(context, node, state):
    of_stale(state)
    w = context.world
    recs = [r["body"] for r in stale_records(w.log(), node)]
    state = w.node_info(node).get("state")
    assert not recs and state != "stale", (
        f"{node} has the stale records {recs} and the state {state!r}")


def staleness_of(log, node):
    return [r["body"] for r in log.kind("staleness", node=node)]


def handled(log, node, policy, outcome):
    got = staleness_of(log, node)
    assert any(x.get("policy") == policy and x.get("outcome") == outcome for x in got), (
        f"the job log holds no staleness record of {node} with the policy {policy} and the "
        f"outcome {outcome}: {got}")


@then('the output of "{node:Name}" stays published and marked stale')
def stays_published(context, node):
    """Its first output is still its only one, not withdrawn and resolvable; the node is stale,
    its policy recorded as continue, kept."""
    w = context.world
    log = w.log()
    found = refs(w, node, log)
    withdrawn = [r["body"] for r in log.kind("withdrawn", node=node)]
    assert len(found) == 1 and not withdrawn, (
        f"{node} has the publications {found} and the withdrawn records {withdrawn}; the "
        "scenario expects its one output still published")
    assert w.api.artifact_or_none(found[0]) is not None, f"{found[0]}, the output of {node}, " \
                                                         "no longer resolves"
    state = w.node_info(node).get("state")
    assert state == "stale", f"view(show='state') gives {node} the state {state!r}, not stale"
    handled(log, node, "continue", "kept")


@then('the output of "{node:Name}" is withdrawn')
def is_withdrawn(context, node):
    """A withdrawn record names its output, which no later publication replaces; its policy is
    recorded as discard, withdrawn."""
    w = context.world
    log = w.log()
    found = refs(w, node, log)
    if not found:
        raise AssertionError(f"{node} never published an output to withdraw")
    withdrawn = [r["body"] for r in log.kind("withdrawn", node=node)]
    assert any(x.get("artifact") == found[0] for x in withdrawn), (
        f"the job log holds no withdrawn record of {found[0]}, the output of {node}: {withdrawn}")
    assert len(found) == 1, f"{node} published again after it was withdrawn: {found}"
    handled(log, node, "discard", "withdrawn")


@then('the output of "{node:Name}" is superseded by a new one')
def superseded_by_new(context, node):
    w = context.world
    superseded(w, node, w.log())


# --- a stale effect (FS-143 to FS-145)


@then('"{node:Name}" has no attempt besides its first')
def no_attempt_besides_first(context, node):
    w = context.world
    logged = [a.get("attempt") for a in w.log().attempts_of(node)]
    state = [x.get("attempt") for x in w.node_info(node).get("attempts") or []]
    assert len(logged) == 1 and state == logged, (
        f"{node} has the attempts {logged} in the job log and {state} in view(show='state'); the "
        "scenario expects its first alone")


@then('"{node:Name}" has exactly {n:d} open question, naming "{call:Name}" and "{comp:Name}"')
@then('"{node:Name}" has exactly {n:d} open questions, naming "{call:Name}" and "{comp:Name}"')
def open_question_offering(context, node, n, call, comp):
    """Each is one question for one settled act: addressed to a person, raised by
    `stale-effect`, its `names` holding the call, its tool and the compensating tool as
    `name@version` — in its record in the log, and in view(show='state') (ARCHITECTURE.md,
    "Staleness")."""
    w = context.world
    qs = w.questions(node)
    assert len(qs) == n, (f"{node} has {len(qs)} open questions: {qs}; the scenario expects {n}")
    call_id = w.call_id(call)
    log = w.log()
    for q in qs:
        recs = [r["body"] for r in log.kind("question") if r["body"].get("question") == q.get("question")]
        if not recs:
            raise AssertionError(f"the job log holds no record of the question {q.get('question')}")
        body = recs[0]
        assert (body.get("addressedTo"), body.get("raisedBy")) == ("person", "stale-effect"), (
            f"the question {q.get('question')} is addressed to {body.get('addressedTo')!r} and "
            f"raised by {body.get('raisedBy')!r}, not to person by stale-effect")
        tool = w.call(call).target
        for where, names in (("its record", body.get("names")), ("view(show='state')", q.get("names"))):
            ok = (isinstance(names, dict) and names.get("call") == call_id
                  and name_of(names.get("tool")) == tool and offers(names, comp))
            assert ok, (f"the question {q.get('question')} names {names!r} in {where}, not the "
                        f"call {call} ({call_id}) to {tool} with the compensation {comp}@<version>")


@then('every invocation of "{tool:Name}" has its own intent record')
def own_intent(context, tool):
    """Each invocation's idempotency key is the id of an intent to `tool` made by drome itself,
    and no two invocations share one."""
    w = context.world
    log = w.log()
    intents = {r["body"].get("call"): r["body"] for r in log.intents(target=tool, target_kind="tool")}
    keys, problems = [], []
    for e in w.invocations(tool):
        key = e.get("idempotencyKey")
        keys.append(key)
        if key not in intents:
            problems.append(f"invocation {e.get('n')} carries the key {key!r}, the id of no "
                            f"intent to {tool} ({sorted(map(str, intents))})")
        elif intents[key].get("by") != "drome":
            problems.append(f"the intent of {key} is by {intents[key].get('by')!r}, not drome")
    repeated = sorted({str(k) for k in keys if keys.count(k) > 1})
    if repeated:
        problems.append(f"invocations share the intents {repeated}")
    assert not problems, "; ".join(problems)


# --- reuse (FS-146, FS-147)


@then('the lineage of "{a:Name}" and of "{b:Name}" each names "{attempt:Name}" and marks the input '
      'reused')
def lineage_reused(context, a, b, attempt):
    """The attempt's producer's output, as each consumer's ready record and read record hold it:
    `producedBy` the attempt's id and `reused` true (ARCHITECTURE.md, "Reuse")."""
    w = context.world
    a_id = w.attempt_id(attempt)
    log = w.log()
    producer = log.attempt_node().get(a_id)
    if not producer:
        raise AssertionError(f"the job log records no attempt {attempt} ({a_id})")
    problems = []
    for node in (a, b):
        ready = log.kind("ready", node=node)
        entries = [i for i in (ready[-1]["body"].get("inputs") if ready else []) or []
                   if isinstance(i, dict) and i.get("from") == producer]
        if not entries:
            problems.append(f"{node} has no ready record naming an input from {producer}")
            continue
        entry = entries[0]
        if entry.get("reused") is not True or entry.get("producedBy") != a_id:
            problems.append(f"the ready record of {node} holds {entry} for {producer}, not "
                            f"producedBy {attempt} ({a_id}) and reused true")
        attempts = {x.get("attempt") for x in log.attempts_of(node)}
        reads = [r["body"] for r in log.kind("read") if r["body"].get("attempt") in attempts
                 and r["body"].get("artifact") == entry.get("artifact")]
        if not reads:
            problems.append(f"{node} has no read record of {entry.get('artifact')}, the output "
                            f"of {producer}")
        elif not any(x.get("reused") is True and x.get("producedBy") == a_id for x in reads):
            problems.append(f"the read records of {node} of {entry.get('artifact')} are {reads}, "
                            f"none with producedBy {attempt} ({a_id}) and reused true")
    assert not problems, "; ".join(problems)
