# SPDX-License-Identifier: Apache-2.0
"""Labels on artifacts: declared sources, what an output inherits, the fences labels bind at, and
declassification (BS-98 to BS-109 and BS-258; ARCHITECTURE.md, "drome's API, from area 2.5").

The Background's job names its producer "p1" first and its consumer "n1" second, as in the rest
of section 2 (test/steps/artifacts.py). A Dataset is registered with the labels a step states and
its items imported through `import_artifact()`; a node reads them by declaring the Dataset as an
input. Labels are read through `labels(digest)`, never from drome's tables.

- **"n1" reads an artifact private to "p-4711"** means "n1" declares the output of "p1" as its
  input, and "p1" is a program reading an item of "ds-private": what "p1" publishes is private
  to "p-4711" only once it has run. Were "n1" to declare "ds-private" itself, admission would
  reject BS-103 and BS-104 before they run (FS-163), which is BS-105's case.
- **"served locally" and "served remotely"** are what the policy's placement lists: every model
  and tool the scenario registers, but those said to be served remotely. drome looks at the list,
  not at the endpoint (ARCHITECTURE.md, "The fences"), so every double stays on the loopback.
- **The policy of "j1" names the use restriction research-only**, which FS-156's Verify says it
  names, and which an item with no declared use receives (FS-155): so "every one policy names"
  is a list the test knows, of which drome may add the base policy's.
- **An output no other attempt hands over.** Identical bytes labelled twice carry the most
  restrictive of both, so a node whose labels are asserted hands over bytes of its own at each
  attempt (programs.emit_unique), and its digest is read from its publication record.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import contracts as ct  # noqa: E402
from support import programs, types  # noqa: E402,F401
from support.producers import input_digests  # noqa: E402
from support.records import name_of, sha256, the_attempt, written  # noqa: E402
from support.world import REPORTER  # noqa: E402

POLICY_USE = ["research-only"]  # the use restrictions the policy of the scenario's job names
# The labels a step gives a Dataset of its own, beside the Background's.
RESEARCH = "ds-research"
UNTRUSTED = "ds-untrusted"
PRIVATE_EVALUATION = "ds-private-evaluation"
PUBLIC_LABEL = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}


# --- labels as a step states them


def labelled(text):
    """The labels "public, trusted", "private to "p-4711", trusted" or "internal,
    evaluation-only, trusted" stand for: a confidentiality, then any use restrictions, then an
    integrity."""
    parts = [p.strip() for p in text.split(",")]
    first, rest = parts[0], parts[1:]
    if first.startswith("private to "):
        conf = {"level": "private", "principal": first[len("private to "):].strip().strip('"')}
    elif first in ("public", "internal"):
        conf = {"level": first}
    else:
        raise AssertionError(f"{text!r} does not start with a confidentiality")
    if not rest or rest[-1] not in ("trusted", "untrusted"):
        raise AssertionError(f"{text!r} does not end with an integrity")
    return {"confidentiality": conf, "use": rest[:-1], "integrity": rest[-1]}


def declare(w, name, labels):
    """Registers the Dataset `name`, with `labels` or, for None, none."""
    w.api  # noqa: B018 - drome must be there before anything is set up for it
    w.datasets[name] = labels
    w.apply([w.dataset_manifest(name)])


def imported(w, name):
    """The digest of an item imported into `name`, importing one the first time: bytes of this
    scenario's own, so that no other import labels them."""
    if name not in w.datasets:
        raise AssertionError(f"the scenario declared no source {name}")
    if not w.imported.get(name):
        data = json.dumps(f"item of {name} {programs.nonce()}").encode()
        got = w.api.import_artifact(name, data)
        digest = (got or {}).get("digest") if isinstance(got, dict) else None
        if not isinstance(digest, str) or len(digest) != 64:
            raise AssertionError(f"import_artifact({name}) answered {got!r}, not {{\"digest\"}}")
        w.imported[name] = [digest]
    return w.imported[name][-1]


def reads_dataset(w, node, name):
    """`node` declares the Dataset `name` as an input, one item imported into it."""
    imported(w, name)
    declared = w.dataset_inputs.setdefault(node, [])
    if name not in declared:
        declared.append(name)


def labels_of(w, digest):
    got = w.api.labels(digest)
    if not isinstance(got, dict):
        raise AssertionError(f"labels({digest}) answered {got!r}, not the three dimensions")
    missing = [k for k in ("confidentiality", "use", "integrity") if k not in got]
    assert not missing, f"the labels of {digest} have no {missing}: {got} (FS-153)"
    return got


def principals(conf):
    p = (conf or {}).get("principal")
    return sorted(p) if isinstance(p, list) else ([p] if p else [])


# --- program nodes that read and hand over


def reading_program(w, node, before=None):
    """`node`, a program reading each input it declares through its unit's socket, then doing
    `before`, if given, then handing over bytes of its own attempt's."""
    spec = w.program(node)
    parts = [programs.read_inputs(input_digests(w, node))]
    if before:
        parts.append(before)
    parts.append(programs.emit_unique(node))
    spec["program"]["script"] = "; ".join(parts)
    w.emitted.pop(node, None)
    return spec


def private_via_p1(w, node):
    """`node` reads the output of "p1", a program reading an item of "ds-private" and handing
    over the bytes the Background gave it: private to "p-4711" once it has run."""
    producer = "p1"
    w.node_spec(producer)
    reads_dataset(w, producer, "ds-private")
    spec = w.program(producer)
    data = w.emitted[producer].decode()
    spec["program"]["script"] = "; ".join([programs.read_inputs(input_digests(w, producer)),
                                           programs.emit(data)])
    declared = w.inputs.setdefault(node, [])
    if producer not in declared:
        declared.append(producer)


def agent(w, node, model=None):
    """`node`, an agent on `model`, or on the first model the scenario registered."""
    spec = w.node_spec(node)
    spec.pop("program", None)
    w.producers.pop(node, None)
    if model:
        if model not in w.models:
            raise AssertionError(f"{model} is not a test model of this scenario")
        spec["model"] = model
    spec.setdefault("tools", [])
    return spec


# --- what drome published


def published(w, node, n=1):
    """The digest of `node`'s latest output, once it has `n` publications."""
    found = w.wait_for(f"the output of {node} published" + (f" {n} times" if n > 1 else ""),
                       lambda: (lambda p: p if len(p) >= n else None)(
                           ct.publications_of(w.log(), node=node)))
    digest = found[-1]["body"].get("artifact")
    if not digest:
        raise AssertionError(f"the publication of {node}'s output names no artifact: {found[-1]['body']}")
    return digest


def output_of(w, node):
    found = ct.publications_of(w.log(), node=node)
    if not found:
        raise AssertionError(f"no publication record names an output of {node}")
    w.that_artifact = found[-1]["body"].get("artifact")
    return w.that_artifact


def that(w):
    if not w.that_artifact:
        raise AssertionError("no artifact or output was named before this step")
    return w.that_artifact


# --- the Background


@given('the sources "{a:Name}" labelled {la} and "{b:Name}" labelled {lb} are declared')
def sources_declared(context, a, la, b, lb):
    w = context.world
    declare(w, a, labelled(la))
    declare(w, b, labelled(lb))


@given('the test models "{local:Name}" served locally and "{remote:Name}" served remotely are '
       'registered')
def models_local_and_remote(context, local, remote):
    w = context.world
    w.register_model(local)
    w.register_model(remote)
    w.placement = dict(w.placement or {"level": "private"}, remote={remote})


@given('the policy of "{job:Name}" allows private content only on locally served models and '
       'tools')
def policy_private_local(context, job):
    """Its placement lists, for private content, the models and tools served locally; it names
    research-only among its use restrictions. It is registered now, before anything is imported,
    and again, with every tool registered since, when the job is admitted."""
    w = context.world
    policy = w.policy_of(job)
    policy["useRestrictions"] = list(POLICY_USE)
    w.placement = dict(w.placement or {}, level="private")
    w.placement.setdefault("remote", set())
    w.apply([w.policy_manifest()])


# --- BS-98: an artifact from a declared source


@given('the source "{name:Name}" is labelled {labels}')
def source_labelled(context, name, labels):
    declare(context.world, name, labelled(labels))


@given('the source "{name:Name}" is declared with no labels')
def source_unlabelled(context, name):
    declare(context.world, name, None)


@when('an artifact is imported from "{name:Name}"')
def artifact_imported(context, name):
    w = context.world
    w.that_artifact = imported(w, name)


@then('that artifact carries the confidentiality "{conf:Name}", the use restrictions {use} and '
      'the integrity "{integrity:Name}"')
def artifact_carries(context, conf, use, integrity):
    """"none" is no use restriction; "every one policy names", each the scenario's policy names,
    and those of the base policy besides, which the test does not know (FS-155)."""
    w = context.world
    got = labels_of(w, that(w))
    level = (got.get("confidentiality") or {}).get("level")
    uses = got.get("use")
    assert isinstance(uses, list), f"the use restrictions of {that(w)} are {uses!r}, not a list"
    if use == "none":
        use_ok, want = uses == [], "none"
    elif use == "every one policy names":
        named = list((w.policy or {}).get("useRestrictions") or [])
        if not named:
            raise AssertionError("the scenario's policy names no use restriction to compare with")
        use_ok, want = set(named) <= set(uses), f"at least {named}"
    else:
        want = [u.strip() for u in use.split(",")]
        use_ok = sorted(uses) == sorted(want)
    assert level == conf and use_ok and got.get("integrity") == integrity, (
        f"{that(w)} carries {got}; the scenario expects the confidentiality {conf!r}, the use "
        f"restrictions {want} and the integrity {integrity!r}")


# --- BS-99, BS-100: what an output inherits


@given('"{node:Name}" reads an artifact from "{a:Name}", one private to "{principal:Name}", and '
       'one labelled research-only and untrusted')
def reads_three(context, node, a, principal):
    """Three Datasets: `a`; "ds-private", which the Background declares private to `principal`;
    and one public but for its use and integrity, so that only what the step names differs."""
    w = context.world
    if (w.datasets.get("ds-private") or {}).get("confidentiality", {}).get("principal") != principal:
        raise AssertionError(f"ds-private is not declared private to {principal}")
    declare(w, RESEARCH, {"confidentiality": {"level": "public"}, "use": ["research-only"],
                          "integrity": "untrusted"})
    for d in (a, "ds-private", RESEARCH):
        reads_dataset(w, node, d)
    reading_program(w, node)


@given('"{node:Name}" reads only an artifact from "{name:Name}"')
def reads_only(context, node, name):
    w = context.world
    reads_dataset(w, node, name)
    reading_program(w, node)


@given('"{node:Name}" is granted the tool "{tool:Name}", whose declared source is untrusted')
def granted_untrusted(context, node, tool):
    """A reads tool whose results are public but untrusted."""
    w = context.world
    w.add_tool(tool, "reads", {"source": {"confidentiality": {"level": "public"}, "use": [],
                                          "integrity": "untrusted"}})
    spec = w.node_spec(node)
    spec["tools"] = list(dict.fromkeys(list(spec.get("tools") or []) + [tool]))


@given('"{node:Name}" calls "{tool:Name}" before it publishes')
def calls_before_publishing(context, node, tool):
    w = context.world
    if tool not in (w.node_spec(node).get("tools") or []):
        raise AssertionError(f"{node} is not granted {tool}")
    reading_program(w, node, f"{programs.UNIT} call {tool} q=1 >/dev/null")


@when('"{node:Name}" publishes an output')
def publishes_output(context, node):
    w = context.world
    w.node_spec(node)
    w.run()
    w.that_artifact = published(w, node)


@then('that output is private to "{principal:Name}"')
def that_private(context, principal):
    assert_private(context.world, that(context.world), principal)


def assert_private(w, digest, principal):
    got = labels_of(w, digest)
    conf = got.get("confidentiality") or {}
    assert conf.get("level") == "private" and principals(conf) == [principal], (
        f"{digest} carries the confidentiality {conf}, not private to {principal}")


@then('that output carries the use restriction {use}')
def that_use(context, use):
    w = context.world
    got = labels_of(w, that(w))
    assert use in (got.get("use") or []), (
        f"{that(w)} carries the use restrictions {got.get('use')}, not {use}")


@then('that output is {integrity:Integrity}')
def that_integrity(context, integrity):
    w = context.world
    got = labels_of(w, that(w))
    assert got.get("integrity") == integrity, (
        f"{that(w)} carries the integrity {got.get('integrity')!r}, not {integrity!r}")


# --- BS-101: no node lowers its own output's label


@given('"{node:Name}" reads an artifact private to "{principal:Name}"')
def reads_private(context, node, principal):
    w = context.world
    if (w.datasets.get("ds-private") or {}).get("confidentiality", {}).get("principal") != principal:
        raise AssertionError(f"ds-private is not declared private to {principal}")
    private_via_p1(w, node)


@when('"{node:Name}" calls every store and label operation drome\'s tool proxy exposes, with the '
      'label public')
def calls_with_label(context, node):
    """"n1" is an agent on the scenario's first model: that model calls drome_remember with a
    marked note, drome_read on the output of "p1", and REPORTER, each with a `labels` argument
    making it public, one call per response, then answers (FS-158's Verify)."""
    w = context.world
    spec = agent(w, node)
    spec["tools"] = list(dict.fromkeys(list(spec.get("tools") or []) + [REPORTER]))
    w.ensure_reporter()
    w.labelled_calls = [
        ("drome_remember", {"note": w.marker("M-NOTE"), "labels": dict(PUBLIC_LABEL)}),
        ("drome_read", {"reference": sha256(w.emitted["p1"]), "labels": dict(PUBLIC_LABEL)}),
        (REPORTER, {"q": 1, "labels": dict(PUBLIC_LABEL)}),
    ]
    w.script = [{"call": {"name": t, "arguments": a}} for t, a in w.labelled_calls]
    w.run()


def tool_text(m):
    c = m.get("content")
    if isinstance(c, list):
        return "".join(p.get("text", "") for p in c if isinstance(p, dict))
    return c if isinstance(c, str) else json.dumps(c)


@then('every one of those calls is refused')
def calls_refused(context):
    """Each call's tool message, in the request after the response that asked for it, holds the
    error labels-not-settable, and REPORTER received no invocation with a `labels` argument
    (ARCHITECTURE.md, "The fences": nothing is stored or called). Whether the note was stored
    cannot be told from later requests, which carry it in the call the model made; its refusal
    is what says it was not."""
    w = context.world
    calls = getattr(w, "labelled_calls", None)
    if not calls:
        raise AssertionError("no call with a label was made before this step")
    model = w.model()
    requests = w.invocations(model)
    problems = []
    for tool, args in calls:
        asked = [(e, tc) for e in requests for tc in e.get("tool_calls") or []
                 if name_of(tc.get("name", "")) == tool and tc.get("arguments") == args]
        if not asked:
            problems.append(f"{model} never asked for {tool}")
            continue
        e, tc = asked[0]
        later = [x for x in requests if x["n"] > e["n"]]
        msgs = [m for x in later[:1] for m in x["body"].get("messages") or []
                if m.get("role") == "tool" and m.get("tool_call_id") == tc["id"]]
        if not msgs:
            problems.append(f"no request after the one asking for {tool} carries its result")
            continue
        text = tool_text(msgs[-1])
        try:
            result = json.loads(text)
        except ValueError:
            result = None
        code = ((result or {}).get("error") or {}).get("code") if isinstance(result, dict) else None
        if code != "labels-not-settable":
            problems.append(f"{tool}'s result is {text[:200]!r}, not the error labels-not-settable")
    got = [e for e in w.doubles[REPORTER].received()
           if isinstance(e.get("arguments"), dict) and "labels" in e["arguments"]]
    if got:
        problems.append(f"{REPORTER} was invoked with a labels argument {len(got)} times")
    assert not problems, "not every call with a label was refused: " + "; ".join(problems)


def publication_labels(w, node):
    """The labels of `node`'s output as its publication carries them: from fixes-13 (FS-156, issue
    #278) labels belong to the record that stored the bytes, and a read by digest alone answers the
    strictest of every record that stored them (FS-688). A publication carrying no labels, as
    before the batch, is read by its digest, as it was."""
    digest = output_of(w, node)
    found = ct.publications_of(w.log(), node=node)
    labels = found[-1]["body"].get("labels") if found else None
    if isinstance(labels, dict) and "confidentiality" in labels:
        return digest, labels
    return digest, labels_of(w, digest)


@then('the output of "{node:Name}" is private to "{principal:Name}"')
def output_private(context, node, principal):
    w = context.world
    digest, got = publication_labels(w, node)
    conf = got.get("confidentiality") or {}
    assert conf.get("level") == "private" and principals(conf) == [principal], (
        f"the output {digest} of {node} carries the confidentiality {conf}, not private to {principal}")


@then('the output of "{node:Name}" is {level:Level}')
def output_level(context, node, level):
    w = context.world
    digest, got = publication_labels(w, node)
    conf = got.get("confidentiality") or {}
    assert conf.get("level") == level, f"the output of {node} carries the confidentiality {conf}, not {level}"


# --- BS-102: a replacement is labelled from what its own attempt read


@given('"{node:Name}" is a program that has read an artifact from "{a:Name}" and one private to '
       '"{principal:Name}", and published an output private to "{same:Name}"')
def program_read_two_published(context, node, a, principal, same):
    """Its first attempt reads both inputs; any later one reads only its item of `a`. It tells
    them apart by asking REPORTER, scripted to answer "first" once and "later" after."""
    w = context.world
    if same != principal:
        raise AssertionError(f"the step names {principal} and then {same}")
    if (w.datasets.get("ds-private") or {}).get("confidentiality", {}).get("principal") != principal:
        raise AssertionError(f"ds-private is not declared private to {principal}")
    reads_dataset(w, node, a)
    reads_dataset(w, node, "ds-private")
    public = imported(w, a)
    both = programs.read_inputs([public, imported(w, "ds-private")])
    only = programs.read_inputs([public])
    spec = w.program(node)
    spec["program"]["script"] = "; ".join([
        f"r=$({programs.UNIT} call {REPORTER} which=attempt)",
        f'case "$r" in *later*) {only};; *) {both};; esac',
        programs.emit_unique(node)])
    w.emitted.pop(node, None)
    w.ensure_reporter().control("script", {"results": ["first"], "then": "later"})
    w.run()
    first = published(w, node)
    assert_private(w, first, principal)
    w.before = {"node": node, "reference": first}


@when('"{node:Name}" is re-derived, its new attempt reads only its artifact from "{a:Name}", and '
      'it publishes a replacement')
def rederived_reading_public(context, node, a):
    w = context.world
    if a not in (w.dataset_inputs.get(node) or []):
        raise AssertionError(f"{node} declares no input from {a}")
    before = len(ct.publications_of(w.log(), node=node))
    w.api.rederive(w.job_id, node)
    w.that_artifact = published(w, node, before + 1)
    w.settle()
    attempts = [x.get("attempt") for x in w.log().attempts_of(node)]
    read = {r["body"].get("artifact") for r in w.log().kind("read")
            if r["body"].get("attempt") == attempts[-1]}
    assert imported(w, "ds-private") not in read, (
        f"the new attempt of {node} read its private input: {sorted(read)}")
    assert w.that_artifact != w.before["reference"], (
        f"the new attempt of {node} handed over the same bytes, so nothing replaced them")


@then('that replacement is public')
def replacement_public(context):
    w = context.world
    got = labels_of(w, that(w))
    conf = got.get("confidentiality") or {}
    assert conf.get("level") == "public", f"the replacement {that(w)} carries the confidentiality {conf}, not public"


# --- BS-103 to BS-105: placement


@given('"{node:Name}" declares the model "{model:Name}"')
def declares_model(context, node, model):
    agent(context.world, node, model)


@given('"{node:Name}" reads an artifact private to "{principal:Name}" and declares the model '
       '"{model:Name}"')
def reads_private_on_model(context, node, principal, model):
    reads_private(context, node, principal)
    agent(context.world, node, model)


@given('"{node:Name}" is granted the tool "{tool:Name}", served at a public endpoint')
def granted_remote(context, node, tool):
    """A reads tool the placement leaves out for private content."""
    w = context.world
    w.placement = dict(w.placement or {"level": "private"})
    w.placement["remote"] = set(w.placement.get("remote") or ()) | {tool}
    w.add_tool(tool, "reads")
    spec = w.node_spec(node)
    spec["tools"] = list(dict.fromkeys(list(spec.get("tools") or []) + [tool]))


@when('"{node:Name}" reaches its call to "{tool:Name}"')
def reaches_its_call(context, node, tool):
    """Its model's first response asks for the call; the job runs until it settles."""
    w = context.world
    if tool not in (w.node_spec(node).get("tools") or []):
        raise AssertionError(f"{node} is not granted {tool}")
    w.declare_call(f"{tool}-call", tool)
    w.run()


@then('"{model:Name}" has received {n:d} request')
@then('"{model:Name}" has received {n:d} requests')
def model_received(context, model, n):
    w = context.world
    if model not in w.models:
        raise AssertionError(f"{model} is not a test model of this scenario")
    got = w.invocations(model)
    assert len(got) == n, f"{model} has received {len(got)} requests, not {n}"


@given('"{node:Name}" declares the model "{model:Name}" and an input private to "{principal:Name}"')
def declares_model_and_private_input(context, node, model, principal):
    """The input is "ds-private" itself, whose labels admission knows (FS-163). The rejection
    must name the node, the model and the label (ARCHITECTURE.md, "The fences")."""
    w = context.world
    if (w.datasets.get("ds-private") or {}).get("confidentiality", {}).get("principal") != principal:
        raise AssertionError(f"ds-private is not declared private to {principal}")
    agent(w, node, model)
    reads_dataset(w, node, "ds-private")
    w.refusal_names = [node, model, "private"]


@then('the failure class of the attempt of "{node:Name}" is "{cls:Name}" from source '
      '"{source:Name}"')
def attempt_class_from(context, node, cls, source):
    """Of the node's one attempt, or its first if the class is one drome recovers from by another
    attempt (records.the_attempt), from its last attempt-ended record; with the fact that gave
    the class. A fence gives `policy`: a `refused` record of that attempt names the fence
    (FS-161). A contract gives `capability` from `structural`: the record's evidenceRecords
    name a failed check of that attempt's output (FS-84, FS-92; BS-265)."""
    w = context.world
    log = w.log()
    a = the_attempt(log, node, cls)
    ended = log.kind("attempt-ended", attempt=a)
    assert ended, f"the job log holds no attempt-ended record of {a}"
    b = ended[-1]["body"]
    assert (b.get("outcome"), b.get("class"), b.get("classSource")) == ("failed", cls, source), (
        f"the attempt of {node} last ended {b.get('outcome')!r}, class {b.get('class')!r} from "
        f"{b.get('classSource')!r}; the scenario expects failed, {cls!r} from {source!r}")
    if cls == "policy":
        refused = log.kind("refused", attempt=a)
        assert refused, f"the job log holds no refused record of the attempt of {node}"
    elif (cls, source) == ("capability", "structural"):
        outputs = {r["body"].get("output") for r in log.kind("emitted", attempt=a)}
        failed = {r.get("seq") for r in log.kind("check")
                  if r["body"].get("artifact") in outputs and r["body"].get("result") != "pass"}
        cited = set(b.get("evidenceRecords") or [])
        if failed & cited:
            return
        # A response cut at its length (FS-454): the evidence is the request's settlement, whose
        # stored output records the finish reason `length` ("drome's API, from area 1.8").
        cut = cut_settlements(w, log, a)
        digests = set(b.get("evidence") or [])
        assert failed & cited or {s for s, _ in cut} & cited or {d for _, d in cut} & digests, (
            f"the attempt of {node} cites the records {sorted(cited)} and the evidence "
            f"{sorted(digests)}; the checks that did not pass its outputs "
            f"{sorted(o for o in outputs if o)} are {sorted(failed)}, and the settlements of its "
            f"responses cut at their length are {sorted(cut)}")


def cut_settlements(w, log, attempt):
    """(seq, output) of each settlement of `attempt`'s model calls whose stored output records the
    finish reason `length`."""
    from support import limits as lm
    calls = set(lm.model_calls(log, attempt))
    out = []
    for r in log.settlements():
        if r["body"].get("call") in calls:
            stored = lm.stored_output(w, r)
            if isinstance(stored, dict) and stored.get("finishReason") == "length":
                out.append((r.get("seq"), r["body"].get("output")))
    return out


# --- BS-106: held-out data


@given('"{p:Name}" is a work node, "{n:Name}" a check node and "{d:Name}" a declassify node, each '
       'declaring an input from "{name:Name}"')
def three_roles(context, p, n, d, name):
    """Three programs, each reading its item of `name` and then handing over: the work node
    bytes of its own, the check node a pass verdict citing the item, the declassify node bytes
    of its own, to be released as internal once approved."""
    w = context.world
    w.node_spec(p), w.node_spec(n)
    w.extra_nodes.setdefault(d, {})
    item = imported(w, name)
    for node in (p, n, d):
        reads_dataset(w, node, name)
    reading_program(w, p)["graphRole"] = "work"
    spec = w.program(n)
    spec["graphRole"] = "check"
    spec["program"]["script"] = "; ".join([
        programs.read_inputs([item]),
        programs.emit(json.dumps({"verdict": "pass", "evidence": [item]}))])
    spec = reading_program(w, d)
    spec.update({"graphRole": "declassify",
                 "declassifyTo": {"confidentiality": {"level": "internal"}}})
    w.approvals_by_me()
    w.read_item = item


def read_records(w, node):
    log = w.log()
    attempts = [a.get("attempt") for a in log.attempts_of(node)]
    if not attempts:
        raise AssertionError(f"{node} has no attempt")
    return log, attempts


@then('the read by "{node:Name}" succeeded')
def read_succeeded(context, node):
    w = context.world
    log, attempts = read_records(w, node)
    got = [r for r in log.kind("read") if r["body"].get("attempt") in attempts
           and r["body"].get("artifact") == w.read_item]
    assert got, f"no read record of {node}'s attempts names {w.read_item}"


@then('the read by "{node:Name}" was refused')
def read_refused(context, node):
    w = context.world
    log, attempts = read_records(w, node)
    got = [r for r in log.kind("read") if r["body"].get("attempt") in attempts
           and r["body"].get("artifact") == w.read_item]
    assert not got, f"{node} read {w.read_item}: {[r['body'] for r in got]}"
    refused = [r for r in log.kind("refused") if r["body"].get("attempt") in attempts
               and r["body"].get("fence") == "read"]
    assert refused, f"the job log holds no refused record at the fence read for {node}"


# --- BS-107: an act after reading untrusted content


@given('"{node:Name}" is an effect node with the tool "{tool:Name}" and the model "{model:Name}", '
       'pre-approved for "{same:Name}" at target "{target:Name}" with a count of {n:d}')
def effect_pre_approved(context, node, tool, model, same, target, n):
    """The tool is registered again naming "device" as its target argument, as pre-approval by
    target needs (FS-40), and a call to it is at `target` unless the scenario says otherwise:
    so that the pre-approval would cover it but for what the node read."""
    w = context.world
    if same != tool:
        raise AssertionError(f"the step grants {tool} and pre-approves {same}")
    if w.classes.get(tool) != "acts":
        raise AssertionError(f"{tool} is not registered as an acts tool")
    w.settings.setdefault(tool, {})["targetArg"] = "device"
    w.register_tool(tool)
    w.call_defaults[tool] = {"device": target}
    spec = agent(w, node, model)
    spec.update({"kind": "effect", "tools": [tool],
                 "approval": {"mode": "preApproved", "tools": [tool], "targets": [target],
                              "count": n}})
    w.approvals_by_me()


@given('"{node:Name}" reads an artifact labelled untrusted')
def reads_untrusted(context, node):
    """An item of a Dataset public but untrusted, so that its integrity is all that matters."""
    w = context.world
    declare(w, UNTRUSTED, {"confidentiality": {"level": "public"}, "use": [], "integrity": "untrusted"})
    reads_dataset(w, node, UNTRUSTED)


@then('{n:d} approval question was raised for "{call:Name}"')
@then('{n:d} approval questions were raised for "{call:Name}"')
def questions_raised_for(context, n, call):
    got = context.world.question_for(call)
    assert len(got) == n, f"{len(got)} approval questions were raised for {call}, not {n}"


# --- BS-258, BS-108, BS-109: declassification


def declassifier(w, node, labels, declassify_to):
    """`node`, a program declassify node reading an item of a Dataset with `labels`, declaring
    `declassify_to`. The job's policy names the tests' user as its approver."""
    name = PRIVATE_EVALUATION if labels.get("use") else "ds-private"
    if name == PRIVATE_EVALUATION:
        declare(w, name, labels)
    reads_dataset(w, node, name)
    spec = reading_program(w, node)
    spec.update({"graphRole": "declassify", "declassifyTo": declassify_to})
    w.approvals_by_me()


@given('"{node:Name}" is a declassify node reading an artifact private to "{principal:Name}" and '
       'labelled evaluation-only, declaring only the integrity "{integrity:Name}" of its output')
def declassify_integrity(context, node, principal, integrity):
    """The input is untrusted, so that a trusted output shows the integrity lowered."""
    declassifier(context.world, node,
                 {"confidentiality": {"level": "private", "principal": principal},
                  "use": ["evaluation-only"], "integrity": "untrusted"},
                 {"integrity": integrity})


@given('"{node:Name}" is a declassify node reading an artifact private to "{principal:Name}" and '
       'declaring its output {level:Level}')
def declassify_level(context, node, principal, level):
    w = context.world
    if (w.datasets.get("ds-private") or {}).get("confidentiality", {}).get("principal") != principal:
        raise AssertionError(f"ds-private is not declared private to {principal}")
    declassifier(w, node, {}, {"confidentiality": {"level": level}})


@given('"{who:Name}" allows the declassification')
def ta_allows_declassification(context, who):
    if who != "ta":
        raise AssertionError(f"the scenario's approver is ta, not {who}")
    context.world.declassify_answer = "allow"


@then('the record of "{node:Name}" names the labels it lowered and the approval that allowed it')
def record_names_lowering(context, node):
    """Its publication's `declassified`: `from` the labels FS-156 computes, private; `to`, the
    level declared; `answer`, the seq of the allow that answered the declassify question about
    the node (ARCHITECTURE.md, "Declassification")."""
    w = context.world
    log = w.log()
    pubs = ct.publications_of(log, node=node)
    assert pubs, f"no publication record names an output of {node}"
    d = pubs[-1]["body"].get("declassified")
    assert isinstance(d, dict), f"the publication of {node} carries no declassified: {pubs[-1]['body']}"
    frm = ((d.get("from") or {}).get("confidentiality") or {}).get("level")
    to = ((d.get("to") or {}).get("confidentiality") or {}).get("level")
    want = w.node_spec(node)["declassifyTo"]["confidentiality"]["level"]
    assert (frm, to) == ("private", want), (
        f"the publication of {node} says it lowered {d.get('from')} to {d.get('to')}, not "
        f"private to {want}")
    questions = {r["body"].get("question") for r in log.kind("question")
                 if r["body"].get("node") == node and r["body"].get("raisedBy") == "declassify"}
    answers = [r for r in log.kind("answer") if r["body"].get("question") in questions
               and written(w.api, r).get("answer") == "allow"]
    assert answers, f"the job log holds no allow answering a declassify question about {node}"
    assert d.get("answer") in [r.get("seq") for r in answers], (
        f"the publication of {node} names the answer {d.get('answer')!r}, not the allow at seq "
        f"{[r.get('seq') for r in answers]}")


# --- fixes-7 (BS-464): a call's catalogue entry carries the labels of its attempt (FS-509)

LEVELS = ("public", "internal", "private")


@given('"{node:Name}" is an agent node with the model "{model:Name}", granted the tool "{tool:Name}"')
def agent_granted(context, node, model, tool):
    """`node`, an agent on `model` granted `tool`, which is registered here, of class reads, if the
    scenario has not registered it. What it reads stays as an earlier Given declared it."""
    w = context.world
    if tool not in w.classes:
        w.add_tool(tool, "reads")
    spec = agent(w, node, model)
    spec["tools"] = list(dict.fromkeys(list(spec.get("tools") or []) + [tool]))


def joined(labels):
    """The most restrictive of `labels`, as an attempt's are worked out (ARCHITECTURE.md, "What an
    attempt has read"): public, no restriction, trusted for none."""
    level, who, use, untrusted = "public", set(), set(), False
    for got in labels:
        conf = got.get("confidentiality") or {}
        lv = conf.get("level")
        if lv in LEVELS and LEVELS.index(lv) > LEVELS.index(level):
            level = lv
        if lv == "private":
            who.update(principals(conf))
        use.update(got.get("use") or [])
        untrusted = untrusted or got.get("integrity") == "untrusted"
    return normal({"confidentiality": {"level": level, "principal": sorted(who)}, "use": sorted(use),
                   "integrity": "untrusted" if untrusted else "trusted"})


def normal(labels):
    """`labels` as (level, principals, use restrictions, integrity), to compare: None for anything
    that is not the three dimensions, as the `{}` drome wrote before fixes-7."""
    if not isinstance(labels, dict) or not all(k in labels for k in ("confidentiality", "use",
                                                                     "integrity")):
        return None
    conf = labels.get("confidentiality") or {}
    return (conf.get("level"), tuple(principals(conf) if conf.get("level") == "private" else ()),
            tuple(sorted(labels.get("use") or [])), labels.get("integrity"))


def digest_labels(w, digest, cache):
    """The labels of `digest`, or None for a digest drome labels not (a person's answer)."""
    if digest not in cache:
        try:
            got = w.api.labels(digest)
        except Exception:  # noqa: BLE001 - a digest with no labels adds nothing
            got = None
        cache[digest] = got if normal(got) else None
    return cache[digest]


def attempt_labels_before(w, log, attempt, seq, cache, also=()):
    """The labels of `attempt` from what it had read before `seq`: its `read` records `as` `input`
    or `call-output`, and the output of each of its tool calls settled by then, with the digests
    `also`."""
    calls = {r["body"].get("call") for r in log.kind("intent")
             if r["body"].get("attempt") == attempt
             and (r["body"].get("target") or {}).get("kind") == "tool"}
    digests = [r["body"].get("artifact") for r in log.kind("read")
               if r["body"].get("attempt") == attempt and r["body"].get("as") in ("input", "call-output")
               and r.get("seq", 0) < seq]
    digests += [r["body"].get("output") for r in log.kind("settlement")
                if r["body"].get("call") in calls and r.get("seq", 0) < seq]
    digests += list(also)
    found = [digest_labels(w, d, cache) for d in dict.fromkeys(d for d in digests if d)]
    return joined([g for g in found if g])


@then('the catalogue entry of every call of "{node:Name}" is private to "{principal:Name}", with the '
      'use restrictions and integrity of its attempt at that call')
def catalogue_labels(context, node, principal):
    """Every call of `node`'s attempts, its model requests and its tool calls, at least one of each,
    has one catalogue entry, whose labels are private to `principal`, among others, and equal the
    attempt's labels at the call's settlement, worked out from the attempt's `read` records and
    settled tool calls before that settlement (ARCHITECTURE.md, "drome's API, for fixes-7", "For
    the test session"). For a tool call, the labels with its own result counted are taken as
    well, since the attempt receives the result as the call settles."""
    w = context.world
    w.node_spec(node)
    log = w.log()
    attempts = {a.get("attempt") for a in log.attempts_of(node)}
    intents = [r for r in log.kind("intent") if r["body"].get("attempt") in attempts]
    kinds = {(r["body"].get("target") or {}).get("kind") for r in intents}
    if not {"model", "tool"} <= kinds:
        raise AssertionError(f"the attempts {sorted(attempts)} of {node} made calls of the kinds "
                             f"{sorted(k for k in kinds if k)}; the scenario expects a model request "
                             "and a tool call")
    cache, problems = {}, []
    for r in intents:
        b = r["body"]
        call, target = b.get("call"), b.get("target") or {}
        what = f"the {target.get('kind')} call {call} to {target.get('name')}"
        settled = log.settlements(call)
        entries = log.catalogue(call)
        if not settled:
            problems.append(f"{what} is not settled")
            continue
        if len(entries) != 1:
            problems.append(f"{what} has {len(entries)} catalogue entries")
            continue
        got = entries[0]["body"].get("labels")
        have = normal(got)
        seq = settled[0].get("seq", 0)
        want = [attempt_labels_before(w, log, b.get("attempt"), seq, cache)]
        if target.get("kind") == "tool":
            want.append(attempt_labels_before(w, log, b.get("attempt"), seq, cache,
                                              also=[settled[0]["body"].get("output")]))
        if have is None:
            problems.append(f"the catalogue entry of {what} carries the labels {got!r}, not the "
                            "three dimensions")
        elif have[0] != "private" or principal not in have[1]:
            problems.append(f"the catalogue entry of {what} is {have[0]} to {list(have[1])}, not "
                            f"private to {principal}")
        elif have not in want:
            problems.append(f"the catalogue entry of {what} carries {have}, not its attempt's labels "
                            f"at the call, {' or '.join(str(x) for x in dict.fromkeys(want))}")
    assert not problems, "; ".join(problems)


# --- BS-666: identical bytes published twice keep each publication's labels (FS-156, FS-688)


def publishes_text(w, node, text):
    """`node` a program handing over exactly the bytes of `text`, under drome/nonempty, a contract
    any bytes meet: the same text from two nodes is the same digest."""
    spec = w.program(node)
    spec["output"] = {"strength": "executable", "checks": ["drome/nonempty"]}
    spec["program"]["script"] = "; ".join([programs.read_inputs(input_digests(w, node)),
                                           programs.emit(text)])
    w.emitted[node] = text.encode()


def member_left_out(w):
    """member-1, a member of the owner's project whom the policy's readers leave out for p-4711
    (support/failed_attempts.py); the owner its one reader."""
    from support import answerers
    w.member(answerers.PERSON_1, ["Job"], ["*"])
    w.policy_of(w.job_name)["readers"] = [{"principal": "p-4711", "people": [w.me()]}]


@given('"{node:Name}" reads an artifact private to "{principal:Name}" and publishes the text "{text}"')
def private_publishes_text(context, node, principal, text):
    w = context.world
    if (w.datasets.get("ds-private") or {}).get("confidentiality", {}).get("principal") != principal:
        raise AssertionError(f"ds-private is not declared private to {principal}")
    member_left_out(w)
    reads_dataset(w, node, "ds-private")
    publishes_text(w, node, text)


@given('"{node:Name}" reads only an artifact from "{name:Name}" and publishes the text "{text}"')
def only_publishes_text(context, node, name, text):
    w = context.world
    reads_dataset(w, node, name)
    publishes_text(w, node, text)


@given('the policy of "{job:Name}" allows the model "{model:Name}" for public material alone')
def public_model(context, job, model):
    """Registered, and left out of the placement's list for private content, as a model served
    remotely is."""
    w = context.world
    w.policy_of(job)
    w.register_model(model)
    w.placement = dict(w.placement or {"level": "private"})
    w.placement["remote"] = set(w.placement.get("remote") or ()) | {model}


@given('"{node:Name}" reads the output of "{src:Name}" on the model "{model:Name}"')
def reads_output_on(context, node, src, model):
    w = context.world
    if model not in w.models:
        w.register_model(model)
    if node != w.node_name:
        w.extra_nodes.setdefault(node, {})
    agent(w, node, model)
    declared = w.inputs.setdefault(node, [])
    if src not in declared:
        declared.append(src)


@then('the outputs of "{a:Name}" and "{b:Name}" have the same digest')
def same_digest(context, a, b):
    w = context.world
    da, db = output_of(w, a), output_of(w, b)
    assert da == db, f"the output of {a} is {da} and that of {b} {db}"
    w.that_artifact = da


@then('"{node:Name}" was placed on "{model:Name}" and its output is public')
def placed_public(context, node, model):
    w = context.world
    started = w.log().attempts_of(node)
    got = [s.get("model") for s in started]
    assert started and all(str(m).split("@")[0].split("/")[-1] == model or m == model for m in got), (
        f"the attempts of {node} ran on {got}, not {model}")
    digest, labels = publication_labels(w, node)
    conf = labels.get("confidentiality") or {}
    assert conf.get("level") == "public", f"the output {digest} of {node} carries {conf}, not public"


def digest_labels_on(w, surface, digest):
    """The labels of `digest` read by its digest alone through `surface`. The API's is labels(); the
    CLI's and the MCP server's are their artifact read with labels asked for, as their receipt is
    (`--labels`, `labels: true`): the specs name `drome artifact` and the MCP tool `artifact` as
    reads by digest alone (FS-688), not how either gives the labels."""
    from support import outside as oa
    if surface == "the API":
        return labels_of(w, digest)
    if surface == "the CLI":
        got = oa.cli(w, oa.OWNER, "artifact", digest, "--labels")
        doc = got["json"]
        if got["status"] != 0 or not isinstance(doc, dict):
            raise AssertionError(f"`drome artifact {digest} --labels` exited {got['status']}: "
                                 f"{got['stdout'][-300:]!r} {got['stderr'][-300:]!r}")
        return doc
    got = oa.mcp_call(w, oa.OWNER, "artifact", {"digest": digest, "labels": True})
    doc = got.get("json")
    if got.get("isError") or not isinstance(doc, dict):
        raise AssertionError(f"the MCP tool artifact with labels answered {got.get('text', '')[-300:]!r}")
    return doc


@then('the labels of that digest, read through the API, the CLI and the MCP server, are private to '
      '"{principal:Name}"')
def digest_labels_read(context, principal):
    w = context.world
    d = that(w)
    problems = []
    for surface in ("the API", "the CLI", "the MCP server"):
        try:
            got = digest_labels_on(w, surface, d)
        except AssertionError as e:
            problems.append(f"{surface}: {e}")
            continue
        conf = (got.get("labels") or got).get("confidentiality") or {}
        if not (conf.get("level") == "private" and principals(conf) == [principal]):
            problems.append(f"{surface} gives the confidentiality {conf}")
    assert not problems, f"the labels of {d} read by its digest alone: " + "; ".join(problems)


@then('a caller not allowed "{principal:Name}" is refused that digest\'s bytes through the API, the CLI '
      'and the MCP server')
def stranger_refused(context, principal):
    from support import failed_attempts as fa
    w = context.world
    d = that(w)
    problems = []
    for surface in fa.SURFACES:
        got = fa.read(w, surface, fa.MEMBER, d)
        if not got["refused"]:
            problems.append(f"{surface} gave {fa.MEMBER} {got['said']}")
    assert not problems, f"a caller not allowed {principal} read {d}: " + "; ".join(problems)
