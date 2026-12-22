# SPDX-License-Identifier: Apache-2.0
"""Effects across two nodes: a proposal carried out by the node declared for it, and a complaint
that re-derives its producer (BS-95 to BS-97; ARCHITECTURE.md, "drome's API, from area 2.4").

The Background's job names its producer "p1" first and its consumer "n1" second, as in the rest
of section 2 (test/steps/artifacts.py); here "p1" is an agent on the test model. In BS-95 and
BS-96, "n1" is a program effect node declaring carriesOut: it reads the proposal from
GET /v1/attempt and makes the call (programs.carry_out). In BS-97 both are agents on "tm", each
following its own script: "p1"'s is a route of tm's, chosen by a text in its instructions, and
numbers its final answers, so that its re-derivation hands over different bytes.

What drome did is read from the log: `proposed`, `intent`, `attempt-started`, `publication` and
`read` records. The one write outside the API is BS-96's, into the proposal's file in the store,
which ARCHITECTURE.md, "Carrying out a proposal", allows for this alone.
"""
import json
import os
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then  # noqa: E402

from support import contracts as ct  # noqa: E402
from support import programs, types  # noqa: E402,F401
from support.world import REPORTER  # noqa: E402

PROPOSAL_WAIT = 60.0  # the longest the carrier is waited for at its gate, once the job runs


def of_model(w, model):
    if model not in w.models:
        raise AssertionError(f"{model} is not a test model of this scenario")


def attempts_of(w, node, log=None):
    return [a.get("attempt") for a in (log or w.log()).attempts_of(node)]


def publications(w, node, log=None):
    return ct.publications_of(log or w.log(), node=node)


def reads_of(log, attempts):
    """The artifacts the attempts' `read` records name."""
    return {r["body"].get("artifact") for r in log.kind("read")
            if r["body"].get("attempt") in attempts}


# --- a proposal (FS-148, FS-149)


def acts_tool(w, tool):
    if w.classes.get(tool) != "acts":
        raise AssertionError(f"{tool} is not registered as an acts tool")


def proposer(w, node, model, tool):
    """An agent node on `model`, granted no tool, that may propose `tool` (FS-32). It was the
    producer the Background made a program of; what that program would have emitted is
    forgotten, since its output is now its model's final answer."""
    of_model(w, model)
    acts_tool(w, tool)
    spec = w.node_spec(node)
    spec.clear()
    spec.update({"kind": "derivation", "model": model, "tools": [], "proposes": [tool]})
    w.producers.pop(node, None)
    w.emitted.pop(node, None)
    return spec


def proposes_call(w, model, tool, args):
    """The model's first response calls `tool` with `args`, then it answers."""
    of_model(w, model)
    w.script = [{"call": {"name": tool, "arguments": args}}]
    w.proposal = (tool, args)


@given('"{node:Name}" is a derivation node with the model "{model:Name}", declaring "{tool:Name}" '
       'under proposes')
def derivation_proposing(context, node, model, tool):
    proposer(context.world, node, model, tool)


@given('"{model:Name}" responds with a call to "{tool:Name}" with arguments {args:Json}')
def responds_with_call(context, model, tool, args):
    proposes_call(context.world, model, tool, args)


@given('"{node:Name}" has proposed a call to "{tool:Name}" with arguments {args:Json}')
def has_proposed(context, node, tool, args):
    """An agent node on the scenario's model that proposes the call and then answers, which it
    does once the job runs, before any node declared to carry it out can start."""
    w = context.world
    if not w.models:
        raise AssertionError("the scenario registered no test model for the proposing node")
    proposer(w, node, w.models[0], tool)
    proposes_call(w, w.models[0], tool, args)


def build_carrier(w):
    """The carrier's script, from what the scenario has said so far: with a gate if the proposal
    is to be altered before it reads it."""
    node = getattr(w, "carrier", None)
    if node:
        w.node_spec(node)["program"]["script"] = programs.carry_out(
            node, gate=getattr(w, "alter_before", None) == node)


@given('"{node:Name}" is a program effect node that carries out the proposal of "{src:Name}"')
def carries_out(context, node, src):
    """Declared touches: effect and carriesOut: src (SCHEMA.yaml), granted the tool `src` may
    propose, with no approval mode, so the call is made as soon as the program asks (FS-34)."""
    w = context.world
    proposed = w.node_spec(src).get("proposes") or []
    if len(proposed) != 1:
        raise AssertionError(f"{src} declares {proposed} under proposes, not one tool to carry out")
    spec = w.program(node)
    spec["tools"] = [proposed[0]] + [t for t in spec["tools"] if t != proposed[0]]
    spec.update({"kind": "effect", "touches": "effect", "carriesOut": src})
    w.inputs.pop(node, None)
    w.carrier = node
    build_carrier(w)


def proposed_records(w, node, log=None):
    log = log or w.log()
    attempts = set(attempts_of(w, node, log))
    return [r for r in log.kind("proposed") if r["body"].get("attempt") in attempts]


@given('the proposal artifact is altered before "{node:Name}" reads it')
def proposal_altered(context, node):
    """The carrier's first act is a report through REPORTER, which holds it. Meanwhile the test
    finds the proposal's `proposed` record and writes other bytes — the same JSON with one more
    member — into its file in the store, <state>/store/<xx>/<digest>; then lets the carrier go
    on to read the proposal."""
    w = context.world
    w.alter_before = node
    build_carrier(w)
    w.ensure_reporter().control("hold", {"match": {"report": "gate", "node": node}})

    def alter():
        try:
            w.wait_reports(f"{node} at its gate",
                           lambda rs: [r for r in rs if r.get("report") == "gate"
                                       and r.get("node") == node], PROPOSAL_WAIT)
            src = w.node_spec(node).get("carriesOut")
            found = proposed_records(w, src)
            if len(found) != 1:
                raise AssertionError(f"the job log holds {len(found)} proposed records of {src}, "
                                     "not one to alter")
            digest = found[0]["body"].get("arguments")
            path = Path(w.drome.state) / "store" / str(digest)[:2] / str(digest)
            if not path.is_file():
                raise AssertionError(f"the store holds no file {path} for the proposal's arguments")
            before = path.read_bytes()
            value = json.loads(before)
            if not isinstance(value, dict):
                raise AssertionError(f"the proposal's arguments are {before[:200]!r}, not an object")
            value["altered"] = programs.nonce()
            after = json.dumps(value).encode()
            mode = path.stat().st_mode
            os.chmod(path, mode | stat.S_IWUSR)
            try:
                path.write_bytes(after)
            finally:
                os.chmod(path, stat.S_IMODE(mode))
            w.altered = {"path": path, "before": before, "after": after}
        finally:
            w.doubles[REPORTER].control("release")
    w.during_run.append(alter)


@then('"{tool:Name}" has received exactly {n:d} invocation, with arguments {args:Json}')
@then('"{tool:Name}" has received exactly {n:d} invocations, with arguments {args:Json}')
def received_with_arguments(context, tool, n, args):
    w = context.world
    got = w.invocations(tool)
    assert len(got) == n, (f"{tool} received {len(got)} invocations, with the arguments "
                           f"{[e.get('arguments') for e in got][:12]}; not {n}")
    wrong = [e.get("arguments") for e in got if e.get("arguments") != args]
    assert not wrong, f"{tool} received the arguments {wrong}, not {args}"
    w.those_invocations = got


@then('that invocation was made for an attempt of "{node:Name}"')
def invocation_for_attempt(context, node):
    """The call it was made for — by its idempotency key, or the intent open when it arrived —
    has its intent in an attempt of `node`, and that intent names the proposal it carries out."""
    w = context.world
    got = getattr(w, "those_invocations", None)
    if not got or len(got) != 1:
        raise AssertionError(f"one invocation was not found before this step: {got}")
    log = w.log()
    mine = set(attempts_of(w, node, log))
    intents = [log.intent(c) for c in got[0]["calls"]]
    intents = [r for r in intents if r is not None]
    if not intents:
        raise AssertionError(f"the job log holds no intent for the calls {got[0]['calls']} the "
                             "invocation was made for")
    attempts = {r["body"].get("attempt") for r in intents}
    assert attempts <= mine, (f"the invocation was made for the attempts {sorted(attempts)}; "
                              f"those of {node} are {sorted(mine)}")
    src = w.node_spec(node).get("carriesOut")
    proposals = {r["body"].get("call") for r in proposed_records(w, src, log)} if src else set()
    named = {r["body"].get("proposal") for r in intents}
    assert src is None or (named and named <= proposals), (
        f"the intent of the call names the proposal {sorted(map(str, named))}; {src} proposed "
        f"{sorted(proposals)}")


# --- a complaint re-derives its producer (FS-150 to FS-152)


@given('"{node:Name}" has published an output that meets its contract')
def has_published(context, node):
    """An agent on the scenario's model, following its own script there: a final answer, told
    apart from every other request by a text in its instructions, and numbered, so that each of
    its attempts hands over different bytes. The least contract takes any output (area 1.4). It
    publishes once the job runs, before anything that reads it can start."""
    w = context.world
    if not w.models:
        raise AssertionError("the scenario registered no test model for the producer")
    route = f"route-{node}-{programs.nonce()}"
    spec = w.node_spec(node)
    spec.clear()
    spec.update({"kind": "derivation", "model": w.models[0], "tools": [],
                 "instructions": f"Answer with your output. {route}"})
    w.producers.pop(node, None)
    w.emitted.pop(node, None)
    w.routes[node] = {"match": route, "final": f"output of {node} {programs.nonce()}",
                      "numbered": True}
    w.published_node = node


@given('"{node:Name}" is a derivation node with the model "{model:Name}" that reads it')
def derivation_reading_it(context, node, model):
    """It declares the output the scenario last said was published as its input, and is an agent
    on `model` granted the reads tool, as area 2.1's readers are; drome gives the input in its
    requests (ARCHITECTURE.md, "Inputs, and when a consumer starts")."""
    w = context.world
    of_model(w, model)
    src = getattr(w, "published_node", None)
    if not src:
        raise AssertionError("no output was said to be published before this step")
    w.inputs[node] = [src]
    spec = w.node_spec(node)
    spec.clear()
    spec.update({"kind": "derivation", "model": model, "tools": [REPORTER]})


@given('"{model:Name}" responds with a call to drome\'s "{own:Name}" tool on that input with a '
       'reason holding marker "{m:Name}"')
def responds_complaint(context, model, own, m):
    """The digest of the input is drome's to give, so the consumer's first request waits at the
    model until the producer's output is published; the complaint is scripted then, with that
    digest, and the request let go. Counted by request, so the consumer's next attempt answers."""
    w = context.world
    of_model(w, model)
    if own != "complain":
        raise AssertionError(f"drome's own tool about an input is complain, not {own}")
    node = w.node_name
    srcs = w.inputs.get(node) or []
    if len(srcs) != 1:
        raise AssertionError(f"{node} declares {srcs}, not one input to complain about")
    src = srcs[0]
    reason = f"the output does not answer the task: {w.marker(m)}"
    w.complaint = {"node": node, "src": src, "reason": reason}
    w.script = []
    w.tm_by = "request"
    # The producer's first attempt makes one request, its final answer; the consumer's is next.
    w.model_setup.append((model, "hold", {"request": 2}))

    def complain():
        try:
            pub = w.wait_for(f"the output of {src} published", lambda: publications(w, src))[0]
            digest = pub["body"].get("artifact")
            w.complaint["input"] = digest
            w.script = [{"call": {"name": "drome_complain",
                                  "arguments": {"input": digest, "reason": reason}}}]
            w.script_model()
        finally:
            w.release_model()
    w.during_run.append(complain)


def replacement(w, src, log):
    """The first publication of `src` whose artifact differs from its first one's."""
    pubs = publications(w, src, log)
    if not pubs:
        raise AssertionError(f"the output of {src} was never published")
    first = pubs[0]["body"].get("artifact")
    later = [p for p in pubs[1:] if p["body"].get("artifact") != first]
    return pubs[0], (later[0] if later else None)


@then('exactly {n:d} new attempt of "{node:Name}" starts')
@then('exactly {n:d} new attempts of "{node:Name}" start')
def new_attempts(context, n, node):
    """Attempts of the node beside its first; the first of them is "that attempt"."""
    w = context.world
    log = w.log()
    started = log.attempts_of(node)
    if not started:
        raise AssertionError(f"{node} has no attempt at all")
    new = started[1:]
    assert len(new) == n, (f"{node} has {len(new)} attempts besides its first, "
                           f"{[(a.get('attempt'), a.get('recovery')) for a in new]}; not {n}")
    if new:
        w.that_attempt, w.that_node = new[0].get("attempt"), node


@then('no attempt of "{node:Name}" starts before "{src:Name}" publishes a replacement')
def none_before_replacement(context, node, src):
    """Every attempt of the node after its first started after the publication of a different
    output of `src`."""
    w = context.world
    log = w.log()
    _, later = replacement(w, src, log)
    if later is None:
        raise AssertionError(f"{src} published no replacement: every publication of it names "
                             "the same artifact")
    started = [r for r in log.kind("attempt-started") if r["body"].get("node") == node]
    early = [r["body"].get("attempt") for r in started[1:] if r["seq"] < later["seq"]]
    assert not early, (f"the attempts {early} of {node} started before {src} published its "
                       f"replacement, record {later['seq']}")


@then('the next attempt of "{node:Name}" reads the replacement')
def next_reads_replacement(context, node):
    w = context.world
    log = w.log()
    _, later = replacement(w, src_of(w, node), log)
    if later is None:
        raise AssertionError(f"the producer of {node} published no replacement")
    attempts = attempts_of(w, node, log)
    if len(attempts) < 2:
        raise AssertionError(f"{node} has {len(attempts)} attempts, so no next one read anything")
    want = later["body"].get("artifact")
    read = reads_of(log, {attempts[1]})
    assert want in read, (f"the next attempt of {node}, {attempts[1]}, records the reads "
                          f"{sorted(x for x in read if x)}, not the replacement {want}")


def src_of(w, node):
    srcs = w.inputs.get(node) or []
    if len(srcs) != 1:
        raise AssertionError(f"{node} declares {srcs}, not one producer")
    return srcs[0]
