# SPDX-License-Identifier: Apache-2.0
"""Artifacts, references and the store; inputs, and what a consumer reads (BS-76 to BS-81 and
what area 2.1 shows for earlier areas: ARCHITECTURE.md, "drome's API, from area 2.1").

A job of two nodes names its producer first and its consumer second: the consumer is the
scenario's node (World.node_name), the one steps about "the node" mean, and the producer is a
program node until a step says otherwise, so that its output is exactly the bytes its script
hands over and the test computes their digest itself. A node's inputs are kept apart from its
spec (World.inputs), so a step that declares a node afresh keeps what the Background declared.

A reference is read from the `publication` record of an output, the `ready` record that makes a
consumer ready, and what an attempt read from its `read` records; content from the store,
through the client. The store's files are looked at only where ARCHITECTURE.md, "Resolving a
reference, and the store", says a test sees identical content held once: one file per digest.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles.tm import text_of  # noqa: E402
from support import context as ctx  # noqa: E402
from support import contracts as ct  # noqa: E402
from support import programs, types  # noqa: E402,F401
from support.records import Log, name_of, sha256, the_attempt  # noqa: E402
from support.producers import input_digests, produce  # noqa: E402,F401
from support.world import REPORTER, RUNNING, SETTLE_WAIT  # noqa: E402

READY_WAIT = 30.0   # how long after the last input's publication the ready record is waited for
STALL_WAIT = 60.0   # the longest an attempt is waited for to end once its unit is killed
MAX_KILLS = 4       # a node replaced for ever is shown by its third attempt; this many is enough
HELD = 20           # how many of the model's requests are held when its units are to be killed
WINDOW = 32         # "no byte of the output": no run of this many bytes of it, nor its marker


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def of_model(w, model):
    if model not in w.models:
        raise AssertionError(f"{model} is not a test model of this scenario")


# --- producers: program nodes whose output the test knows


def emits(w, node, text):
    """`node` hands over `text`, exactly these bytes."""
    w.producers.setdefault(node, {})["emit"] = programs.emit(text)
    w.emitted[node] = text.encode()
    produce(w, node)


def marked(w, m):
    """An output holding the marker: a JSON object, which the least contract accepts."""
    return json.dumps({"marker": w.marker(m)})


def digest_of(w, node):
    if node not in w.emitted:
        raise AssertionError(f"the scenario never said what {node} emits")
    return sha256(w.emitted[node])


# --- what drome recorded


def publications(w, node, log=None):
    return ct.publications_of(log or w.log(), node=node)


def wait_published(w, node, n=1):
    """The publication records of `node`, once there are `n` of them."""
    return w.wait_for(f"the output of {node} published" + (f" {n} times" if n > 1 else ""),
                      lambda: (lambda p: p if len(p) >= n else None)(publications(w, node)))


def reference_of(w, node, log=None):
    """The reference drome gives the output of `node`: its latest publication record's."""
    found = publications(w, node, log)
    if not found:
        raise AssertionError(f"no publication record names an output of {node}")
    return found[-1]["body"].get("artifact")


def reads_of(log, attempts):
    """The artifacts the attempts' `read` records name."""
    return {r["body"].get("artifact") for r in log.kind("read")
            if r["body"].get("attempt") in attempts}


def attempts_of(w, node, log=None):
    return [a.get("attempt") for a in (log or w.log()).attempts_of(node)]


def step_requests(w, model):
    of_model(w, model)
    got = ctx.step_requests(w.invocations(model))
    if not got:
        raise AssertionError(f"{model} received no step request")
    return got


# --- the job and its nodes


@given('a job "{job:Name}" with the nodes "{a:Name}" and "{b:Name}"')
def job_with_two_nodes(context, job, a, b):
    """`b`, the consumer, is the scenario's node; `a`, the producer, a program node handing
    over an output of its own until the scenario says what it emits."""
    w = context.world
    w.job_name, w.node_name, w.node = job, b, {}
    w.extra_nodes[a] = {}
    emits(w, a, json.dumps(f"output of {a} {programs.nonce()}"))


@given('"{node:Name}" declares the output of "{src:Name}" as an input')
@given('"{node:Name}" also declares the output of "{src:Name}" as an input')
def declares_input(context, node, src):
    w = context.world
    w.node_spec(node), w.node_spec(src)
    declared = w.inputs.setdefault(node, [])
    if src not in declared:
        declared.append(src)


@given('"{job:Name}" also has the node "{node:Name}", which reads the output of "{src:Name}"')
def also_has_reader(context, job, node, src):
    """An agent node on the scenario's model, as the consumer is unless a step says otherwise."""
    w = context.world
    of_job(w, job)
    w.node_spec(src)
    w.extra_nodes[node] = {}
    w.inputs[node] = [src]


@given('"{job:Name}" also has the node "{node:Name}", a program node that emits the same bytes')
def also_has_same_bytes(context, job, node):
    """The same script as the producer the scenario last gave a size, so the same bytes."""
    w = context.world
    of_job(w, job)
    src = getattr(w, "sized", None)
    if not src:
        raise AssertionError("the scenario gave no node bytes of a size before this step")
    w.extra_nodes[node] = {}
    w.producers[node] = dict(w.producers[src])
    w.emitted[node] = w.emitted[src]
    produce(w, node)


@given('"{job:Name}" also has the node "{node:Name}", whose published output holds the marker '
       '"{m:Name}" and which "{other:Name}" does not declare')
def also_has_undeclared(context, job, node, m, other):
    w = context.world
    of_job(w, job)
    w.extra_nodes[node] = {}
    if node in (w.inputs.get(other) or []):
        raise AssertionError(f"{other} declares the output of {node}")
    w.output_markers[node] = m
    emits(w, node, marked(w, m))


# --- what a producer emits, and what its attempt holds


@given('"{node:Name}" is a program node that emits {n:d} bytes holding the marker "{m:Name}"')
def emits_sized(context, node, n, m):
    """A JSON string of exactly `n` bytes, the marker first (programs.large_output)."""
    w = context.world
    w.program(node)
    value = w.marker(m)
    w.producers.setdefault(node, {})["emit"] = programs.emit_large(value, n)
    w.emitted[node] = programs.large_output(value, n)
    w.output_markers[node] = m
    w.sized = node
    produce(w, node)


@given('"{node:Name}" is a program node that emits "{first:Name}" and then, on its next attempt, '
       '"{later:Name}"')
def emits_then(context, node, first, later):
    """Each attempt asks REPORTER, scripted to answer "first" once and "later" after, which
    attempt it is (programs.emit_by_attempt); what it hands over is the JSON string of the
    step's text, as a quoted Output is written."""
    w = context.world
    w.program(node)
    if REPORTER not in w.doubles:
        raise AssertionError(f"{REPORTER}, which tells the attempts of {node} apart, is not "
                             "registered")
    w.doubles[REPORTER].control("script", {"results": ["first"], "then": "later"})
    texts = (json.dumps(first), json.dumps(later))
    w.producers.setdefault(node, {})["emit"] = programs.emit_by_attempt(*texts)
    w.emitted[node] = texts[0].encode()
    produce(w, node)


@given('the working history of the attempt of "{node:Name}" holds the marker "{m:Name}"')
def history_holds(context, node, m):
    """Its program calls REPORTER with the marker as an argument: a call of its attempt, in its
    log, never in its output."""
    w = context.world
    w.producers.setdefault(node, {})["history"] = w.marker(m)
    produce(w, node)


@given('the published output of "{node:Name}" holds the marker "{m:Name}"')
def output_holds(context, node, m):
    w = context.world
    w.output_markers[node] = m
    emits(w, node, marked(w, m))


# --- consumers


def derivation_reading(w, node, model, instructions=None, task=None):
    """An agent node on `model`, granted the Background's reads tool, whose inputs drome gives
    in its requests (ARCHITECTURE.md, "Inputs, and when a consumer starts")."""
    of_model(w, model)
    if not w.inputs.get(node):
        raise AssertionError(f"{node} declares no input to read")
    spec = w.node_spec(node)
    spec.clear()
    spec.update({"kind": "derivation", "model": model, "tools": [REPORTER]})
    if instructions:
        spec["instructions"] = instructions
    if task:
        spec["task"] = task
    return spec


@given('"{node:Name}" is a derivation node with the model "{model:Name}" that reads its input')
def derivation_node_reading(context, node, model):
    derivation_reading(context.world, node, model)


@given('"{node:Name}" is a derivation node with the model "{model:Name}" that reads its input, '
       'with instructions holding marker "{mi:Name}" and a task holding marker "{mt:Name}"')
def derivation_node_reading_marked(context, node, model, mi, mt):
    w = context.world
    derivation_reading(w, node, model,
                       instructions=f"Call the tools you are asked to, then answer. {w.marker(mi)}",
                       task=f"A step of a behaviour test of drome. {w.marker(mt)}")


@given('"{node:Name}" is a program node whose graph role is "{role:Name}", reading its input')
def check_node_reading(context, node, role):
    """A program node granted no tool, with that graph role, reading each input it declares
    through its unit's socket before it hands over its output."""
    w = context.world
    if not w.inputs.get(node):
        raise AssertionError(f"{node} declares no input to read")
    spec = w.program(node)
    spec["tools"] = []
    spec["graphRole"] = role
    w.reading.add(node)
    produce(w, node)


def verdict(w, node, evidence):
    spec = w.node_spec(node)
    if not spec.get("program"):
        raise AssertionError(f"{node} is not a program node, so its output is not a script's")
    emits(w, node, json.dumps({"verdict": "pass", "evidence": [evidence]}))


@given('"{node:Name}" emits a pass verdict citing the digest of the output of "{src:Name}"')
def verdict_citing_digest(context, node, src):
    w = context.world
    verdict(w, node, digest_of(w, src))


@given('"{node:Name}" emits a pass verdict citing "{evidence:Name}"')
def verdict_citing_text(context, node, evidence):
    verdict(context.world, node, evidence)


# --- publication, references and the store


@when('the outputs of "{a:Name}" and "{b:Name}" are published')
def outputs_published(context, a, b):
    w = context.world
    w.ensure_applied()
    for node in (a, b):
        wait_published(w, node)
    w.published = [a, b]


@when('the output of "{node:Name}" is published')
def output_is_published(context, node):
    w = context.world
    w.ensure_applied()
    wait_published(w, node)
    w.published = [node]


@then('the reference of each equals the digest of the content, as the test computes it')
def reference_is_digest(context):
    w = context.world
    if not w.published:
        raise AssertionError("no output was published before this step")
    log = w.log()
    for node in w.published:
        got, want = reference_of(w, node, log), digest_of(w, node)
        assert got == want, (f"the reference of the output of {node} is {got!r}; the digest of "
                             f"the {len(w.emitted[node])} bytes it emitted is {want}")


@then('the two references are equal')
def references_equal(context):
    w = context.world
    if len(w.published) != 2:
        raise AssertionError(f"two outputs were not published before this step: {w.published}")
    log = w.log()
    refs = {node: reference_of(w, node, log) for node in w.published}
    assert len(set(refs.values())) == 1, f"the references differ: {refs}"


@then('the store holds the content once')
def store_holds_once(context):
    """One file per digest, <state>/store/<first two hex digits>/<digest> (ARCHITECTURE.md,
    "Resolving a reference, and the store"): the content's file is there, and no other file in
    the store holds the same bytes."""
    w = context.world
    if not w.published:
        raise AssertionError("no output was published before this step")
    data = w.emitted[w.published[0]]
    d = sha256(data)
    store = Path(w.drome.state) / "store"
    if not store.is_dir():
        raise AssertionError(f"drome's state holds no store at {store}")
    holding = []
    for f in store.rglob("*"):
        try:
            if f.is_file() and f.stat().st_size == len(data) and f.read_bytes() == data:
                holding.append(f.relative_to(store).as_posix())
        except OSError as e:
            raise AssertionError(f"the store's file {f} could not be read: {e}")
    want = f"{d[:2]}/{d}"
    assert holding == [want], (
        f"the store holds the content in {len(holding)} files, {holding}; the scenario expects it "
        f"once, at {want}")


@given('the output of "{node:Name}" is published and its reference is held')
def published_and_held(context, node):
    """The reference from its publication record, and what it resolves to now."""
    w = context.world
    w.ensure_applied()
    wait_published(w, node)
    ref = reference_of(w, node)
    w.held = {"node": node, "reference": ref, "data": w.api.artifact(ref)}


@when('"{node:Name}" is re-derived and publishes again')
def rederived(context, node):
    """Through the API (ARCHITECTURE.md, "Re-deriving a node"), then until a new publication of
    the node is recorded."""
    w = context.world
    before = len(publications(w, node))
    if not before:
        raise AssertionError(f"the output of {node} was never published, so it cannot be re-derived")
    w.api.rederive(w.job_id, node)
    wait_published(w, node, before + 1)


@then('resolving the held reference returns "{text:Name}"')
def held_resolves(context, text):
    w = context.world
    if not w.held:
        raise AssertionError("no reference was held before this step")
    node, ref = w.held["node"], w.held["reference"]
    later = [r["body"].get("artifact") for r in publications(w, node)][-1]
    if later == ref:
        raise AssertionError(f"the re-derived {node} published under the held reference {ref} "
                             "again, so it did not publish different content")
    data = w.api.artifact(ref)
    want = json.dumps(text).encode()
    assert data == w.held["data"] and data == want, (
        f"the held reference {ref} resolves to {data[:200]!r}; it resolved to "
        f"{w.held['data'][:200]!r} when held, and the scenario expects {want!r}")


# --- the record that makes a consumer ready


def ready_record(w, node):
    return w.wait_for(f"the ready record of {node}",
                      lambda: w.log().kind("ready", node=node), READY_WAIT)[-1]


@then('the record that makes "{node:Name}" ready holds the reference and digest of the output')
def ready_holds_reference(context, node):
    """`inputs` names each input by its producer and its digest, which is its reference."""
    w = context.world
    if len(w.published) != 1:
        raise AssertionError(f"one output was not published before this step: {w.published}")
    src = w.published[0]
    rec = ready_record(w, node)
    w.that_record = rec
    want = {"from": src, "artifact": reference_of(w, src)}
    if want["artifact"] != digest_of(w, src):
        raise AssertionError(f"the output of {src} was published as {want['artifact']}, not the "
                             f"digest of its content, {digest_of(w, src)}")
    inputs = rec["body"].get("inputs")
    found = [i for i in inputs or [] if isinstance(i, dict)
             and {k: i.get(k) for k in want} == want]
    assert found, f"the ready record of {node} holds the inputs {inputs!r}, not {want}"


def raw_record(w, seq):
    """The record as view(show='log') returns it, before any of it is parsed."""
    found = [r for r in w.api.view(job=w.job_id, show="log")["records"] if r.get("seq") == seq]
    if not found:
        raise AssertionError(f"view(show='log') holds no record {seq}")
    return found[0]


@then('that record contains no byte of the output')
def record_holds_no_byte(context):
    """Neither the output's marker nor any run of WINDOW bytes of it, in the record as the log
    returns it: the output is its marker and filler, so that covers every part of it."""
    w = context.world
    rec = getattr(w, "that_record", None)
    if rec is None:
        raise AssertionError("no record was found before this step")
    src = w.published[0]
    data = w.emitted[src]
    text = json.dumps(raw_record(w, rec["seq"]), ensure_ascii=False).encode()
    marker = w.marker(w.output_markers[src]).encode() if src in w.output_markers else None
    if marker is not None:
        assert marker not in text, f"the record holds the marker of the output of {src}"
    windows = {data[i:i + WINDOW] for i in range(len(data) - WINDOW + 1)}
    found = [text[i:i + WINDOW] for i in range(len(text) - WINDOW + 1)
             if text[i:i + WINDOW] in windows]
    assert not found, f"the record holds {len(found)} runs of {WINDOW} bytes of the output: {found[:3]}"


@then('that record is smaller than {n:d} bytes')
def record_smaller_than(context, n):
    w = context.world
    rec = getattr(w, "that_record", None)
    if rec is None:
        raise AssertionError("no record was found before this step")
    size = len(json.dumps(raw_record(w, rec["seq"]), ensure_ascii=False,
                          separators=(",", ":")).encode())
    assert size < n, f"the record is {size} bytes as the log returns it, not fewer than {n}"


# --- what the consumer's model received


@then('no request "{model:Name}" received contains "{m:Name}"')
def no_request_contains(context, model, m):
    w = context.world
    of_model(w, model)
    got = w.invocations(model)
    if not got:
        raise AssertionError(f"{model} received no request, so what none contains shows nothing")
    marker = w.marker(m).encode()
    found = [e["n"] for e in got if marker in ctx.raw(e)]
    assert not found, f"requests {found} to {model} contain {m}"


@then('a request "{model:Name}" received contains "{m:Name}"')
def a_request_contains(context, model, m):
    w = context.world
    of_model(w, model)
    got = w.invocations(model)
    marker = w.marker(m).encode()
    assert any(marker in ctx.raw(e) for e in got), (
        f"none of the {len(got)} requests {model} received contains {m}")


@then('"{node:Name}" reads the outputs of "{a:Name}" and "{b:Name}"')
def reads_outputs(context, node, a, b):
    """Its attempts' read records name the published output of each."""
    w = context.world
    log = w.log()
    attempts = attempts_of(w, node, log)
    if not attempts:
        raise AssertionError(f"{node} has no attempt, so it read nothing")
    read = reads_of(log, attempts)
    missing = {}
    for src in (a, b):
        ref = reference_of(w, src, log)
        if ref not in read:
            missing[src] = ref
    assert not missing, (f"the attempts of {node}, {attempts}, record no read of the outputs "
                         f"{missing}; they read {sorted(x for x in read if x)}")


# --- code in a sandbox reads its attempt's input (FS-375)


@given('"{model:Name}" responds with a call to "{tool:Name}" whose script reads the input of '
       '"{node:Name}" through its unit\'s socket')
def script_reads_input(context, model, tool, node):
    """GET /v1/artifacts/<digest> on the sandbox's socket, the digest of the node's one input."""
    w = context.world
    of_model(w, model)
    digests = input_digests(w, node)
    if len(digests) != 1:
        raise AssertionError(f"{node} declares {len(digests)} inputs, not one to read")
    w.declare_call("script", tool, {"script": programs.read_artifact(digests[0])})


@then('the script read "{m:Name}"')
def script_read(context, m):
    w = context.world
    sections, text = programs.script_sections(w)
    lines = [x for x in sections.get("read", []) if x]
    assert lines and lines[0].startswith("HTTP/") and lines[0].split()[1:2] == ["200"], (
        f"drome answered the script's read with {lines[:3]} (the script printed {text[:400]!r})")
    assert w.marker(m) in "\n".join(lines), (
        f"what the script read does not hold {m}: {lines[:3]}")


# --- reads a model asks for (FS-63, FS-64)


@given('"{model:Name}" responds with a read of the output of "{a:Name}" and then a read of the '
       'output of "{b:Name}"')
def responds_reads(context, model, a, b):
    """Two calls to drome_read, one a response, each with the digest of an output as the test
    computes it, then a final answer."""
    w = context.world
    of_model(w, model)
    w.read_refs = {a: digest_of(w, a), b: digest_of(w, b)}
    w.script = [{"call": {"name": "drome_read", "arguments": {"reference": w.read_refs[n]}}}
                for n in (a, b)]


def read_result(w, node):
    """What the model was given for its read of the output of `node`: the tool message answering
    the drome_read call whose reference is that output's digest, in a later request."""
    refs = getattr(w, "read_refs", None) or {}
    if node not in refs:
        raise AssertionError(f"the scenario scripted no read of the output of {node}")
    for e in step_requests(w, w.model()):
        ids = []
        for msg in ctx.messages(e):
            if msg.get("role") != "assistant":
                continue
            for tc in msg.get("tool_calls") or []:
                f = tc.get("function") or {}
                try:
                    args = json.loads(f.get("arguments") or "{}")
                except ValueError:
                    continue
                if name_of(f.get("name")) == "drome_read" and isinstance(args, dict) \
                        and args.get("reference") == refs[node]:
                    ids.append(tc.get("id"))
        for call_id, text in ctx.results_of(e):
            if call_id in ids:
                return text
    raise AssertionError(f"no request {w.model()} received carries the result of the read of the "
                         f"output of {node}")


@then('the read of the output of "{node:Name}" succeeded')
def read_succeeded(context, node):
    w = context.world
    got = read_result(w, node)
    m = w.output_markers.get(node)
    if not m:
        raise AssertionError(f"the output of {node} holds no marker to find")
    assert w.marker(m) in got and "not-readable" not in got, (
        f"the read of the output of {node} gave {got[:300]!r}, not its content")


@then('the read of the output of "{node:Name}" was refused')
def read_refused(context, node):
    """With the error result drome_read gives for what the attempt may not read."""
    w = context.world
    got = read_result(w, node)
    try:
        value = json.loads(got)
    except ValueError:
        value = None
    code = ((value or {}).get("error") or {}).get("code") if isinstance(value, dict) else None
    m = w.output_markers.get(node)
    assert code == "not-readable" and not (m and w.marker(m) in got), (
        f"the read of the output of {node} gave {got[:300]!r}, not the error not-readable")


@then('every marker found in a request "{model:Name}" received belongs to an artifact the lineage '
      'of the attempt lists as read')
def markers_are_read(context, model):
    """Each output marker the scenario placed, found in a step request, belongs to an output the
    read records of the attempt the request was made in name. At least one must be found, or
    the check shows nothing."""
    w = context.world
    log = w.log()
    owners = {w.marker(m): node for node, m in w.output_markers.items()}
    found, bad = 0, []
    for e in step_requests(w, model):
        data = ctx.raw(e)
        attempt = ctx.attempt_of(e, w.node_name)
        read = reads_of(log, {attempt})
        for marker, node in owners.items():
            if marker.encode() in data:
                found += 1
                if digest_of(w, node) not in read:
                    bad.append(f"request {e['n']} holds the marker of the output of {node}, "
                               f"which the lineage of {attempt} does not list as read")
    if not found:
        raise AssertionError(f"no request {model} received holds a marker of "
                             f"{sorted(owners.values())}, so the check shows nothing")
    assert not bad, "; ".join(bad)


# --- a complaint about an input (FS-106, FS-107)


@given('"{model:Name}" responds with a call to drome\'s "{own:Name}" tool on the output of '
       '"{node:Name}" with reason "{reason:Name}"')
def responds_complain(context, model, own, node, reason):
    w = context.world
    of_model(w, model)
    if own != "complain":
        raise AssertionError(f"drome's own tool about an input is complain, not {own}")
    w.script = [{"call": {"name": "drome_complain",
                          "arguments": {"input": digest_of(w, node), "reason": reason}}}]


@then('the failure class of the attempt of "{node:Name}" is "{cls:Name}"')
def class_of_the_attempt(context, node, cls):
    """Its one attempt's failed attempt-ended record, and view(show='state'). A node failing with a
    class drome recovers from by another attempt may have more, and the step reads its first
    (records.the_attempt)."""
    w = context.world
    log = w.log()
    a = the_attempt(log, node, cls)
    ended = [r["body"] for r in log.kind("attempt-ended", attempt=a)]
    failed = [b for b in ended if b.get("outcome") == "failed"]
    if not failed:
        raise AssertionError(f"the attempt {a} of {node} has not failed: it ended "
                             f"{[b.get('outcome') for b in ended] or 'never'}")
    assert failed[-1].get("class") == cls, (
        f"the attempt {a} of {node} failed with the class {failed[-1].get('class')!r} from "
        f"{failed[-1].get('classSource')!r}, not {cls!r}")
    state = [x.get("class") for x in w.node_info(node).get("attempts") or []
             if x.get("attempt") == a]
    assert state == [cls], f"view(show='state') gives the attempt {a} the class {state}, not {cls!r}"


@then('"{node:Name}" has exactly {n:d} open question, naming the output of "{src:Name}" and '
      '"{producer:Name}"')
def open_question_naming_input(context, node, n, src, producer):
    """The question's `names` holds `input`, the digest complained about, and `producer`, the
    node that published it (ARCHITECTURE.md, "A complaint's question"): in its record in the log,
    and as view(show='state') gives it."""
    w = context.world
    qs = [q for q in w.node_info(node).get("questions") or [] if q.get("open")]
    assert len(qs) == n, (f"{node} has {len(qs)} open questions, addressed to "
                          f"{[q.get('addressedTo') for q in qs]}; the scenario expects {n}")
    want = {"input": digest_of(w, src), "producer": producer}
    log = w.log()
    for q in qs:
        recs = [r["body"] for r in log.kind("question") if r["body"].get("question") == q.get("question")]
        if not recs:
            raise AssertionError(f"the job log holds no record of the question {q.get('question')}")
        for where, names in (("its record", recs[0].get("names")), ("view(show='state')", q.get("names"))):
            got = {k: (names or {}).get(k) for k in want}
            assert got == want, (f"the question {q.get('question')} names {names!r} in {where}; "
                                 f"the scenario expects input {want['input']} and producer "
                                 f"{producer}")


# --- a stall spends a transient retry (FS-383)


@when('the execution unit of each attempt of "{node:Name}" is killed while it runs')
def each_unit_killed(context, node):
    """An agent's requests to its model are held, so that each attempt's unit runs until it is
    killed through the API. Each new attempt is killed in turn, until the node has none running
    and starts no other, or MAX_KILLS have been killed."""
    w = context.world
    if node != w.node_name:
        raise AssertionError(f"{node} is not the scenario's node")
    role = "program" if w.node.get("program") else "agent"
    if role == "agent":
        model = w.doubles[w.model()]
        for n in range(1, HELD + 1):
            model.control("hold", {"request": n})
    w.ensure_applied()
    w.killed = []
    for k in range(1, MAX_KILLS + 1):
        def next_attempt():
            started = attempts_of(w, node)
            if len(started) >= k:
                return ("attempt", started[k - 1])
            state = w.node_info(node).get("state")
            if k > 1 and state not in RUNNING:
                return ("ended", state)
            return None
        what, value = w.wait_for(f"attempt {k} of {node} started, or {node} ended", next_attempt,
                                 SETTLE_WAIT)
        if what == "ended":
            break
        u = w.wait_unit(value, role, {"running"})
        w.api.kill_unit(w.unit_id(u))
        w.killed.append(value)
        w.wait_for(f"attempt {value} ended once its unit was killed",
                   lambda: w.log().kind("attempt-ended", attempt=value), STALL_WAIT)
    w.settle()


# --- an output not yet published (FS-130)


@given('the contract check of the output of "{node:Name}" is held open')
def check_held(context, node):
    """Through the seam, which names the job by its id (ARCHITECTURE.md, "The seam area 2.1
    adds"): its output is stored and emitted, and neither checked nor published until released.
    The seam is armed as soon as the job is admitted; until then the producer waits at its first
    step, a call to REPORTER that REPORTER holds, so that it cannot hand over its output first."""
    w = context.world
    if not w.node_spec(node).get("program"):
        raise AssertionError(f"{node} is not a program node, so it cannot be made to wait")
    w.producers.setdefault(node, {})["gate"] = True
    produce(w, node)
    w.ensure_reporter().control("hold", {"match": {"report": "gate", "node": node}})

    def arm():
        try:
            w.api.seam("hold_check", w.job_id, node)
        finally:
            w.doubles[REPORTER].control("release")
    w.after_applied.append(arm)
    w.check_held = node


@when('the reference of the output of "{node:Name}" is resolved')
def reference_resolved(context, node):
    """Once the node has handed its output over: the digest its emitted record names."""
    w = context.world
    w.ensure_applied()
    w.wait_for(f"{node} handed over its output", lambda: ct.emitted(w, node))
    ref = ct.output_of(w, node)
    w.resolution = {"node": node, "reference": ref, "data": w.api.artifact_or_none(ref),
                    "published": bool(publications(w, node))}


@then('the resolution finds nothing')
def resolution_finds_nothing(context):
    w = context.world
    got = w.resolution
    if not got:
        raise AssertionError("no reference was resolved before this step")
    assert got["data"] is None, (f"resolving {got['reference']}, the output of {got['node']}, "
                                 f"returned {got['data'][:200]!r}"
                                 + (", and it was published" if got["published"] else ""))


@then('after the contract check passes, the same resolution returns the output')
def resolution_after_check(context):
    w = context.world
    got = w.resolution
    if not got:
        raise AssertionError("no reference was resolved before this step")
    node, ref = got["node"], got["reference"]
    w.api.seam("hold_check", w.job_id, node, release=True)
    w.wait_for(f"the output of {node} published under {ref}",
               lambda: ct.publications_of(w.log(), ref, node))
    data = w.api.artifact(ref)
    assert data == w.emitted[node], (f"resolving {ref} returned {data[:200]!r}, not the "
                                     f"{w.emitted[node][:200]!r} {node} emitted")
