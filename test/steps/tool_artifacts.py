# SPDX-License-Identifier: Apache-2.0
"""Artifacts a call names (BEHAVIOUR-SPECS.md, 10.4; ARCHITECTURE.md, "Artifacts beside a call"): a
program node names its input `notes` in a call's arguments, which drome delivers to the endpoint
test tool by its artifact routes, or to the started test tool as a file; a result names an
artifact the tool made, which drome fetches, checks and stores.

- The callers, `notes` and what a call was answered are support/ext_tools.py's. The endpoint test
  tool carries a credential, so that its artifact routes are seen to carry it too.
- **"That digest"** is the digest the tool named: the test tool server lists what its results
  named (control `artifacts`); the started test tool's is read from the reference the caller was
  given, and checked against the bytes drome's store holds for it.
- **"drome's store gained no artifact"**: the digest the result named is not readable through the
  API; where the delivery was refused, the tool received no call, so nothing was named.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import ext_tools as xt  # noqa: E402
from support import outputs as op  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import sha256  # noqa: E402

AREA = "10.4"
HEX = re.compile(r"[0-9a-f]{64}")


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


def named(name):
    return {"drome/artifact": name}


def note(w, **kw):
    s = xt.state(w).setdefault("artifacts", {})
    s.update(kw)
    return s


def endpoint_probe(w, name):
    if name not in w.classes:
        xt.endpoint_tool(w, name, AREA, credential=True)
    note(w, kind="endpoint", tool=name)


def started_probe(w, name, options=None):
    if name not in w.classes:
        xt.started_tool(w, name, AREA, options=options or {})
    note(w, kind="started", tool=name)


def reader(w, node, name):
    xt.program_node(w, node, [name])
    xt.with_notes(w, node)
    note(w, node=node)


# --- the Givens


@given('"{node:Name}" is a program node with the input "{inp:Name}", granted the endpoint test tool "{name:Name}"')
def reader_of_endpoint(context, node, inp, name):
    w = context.world
    the("input", inp, xt.NOTES)
    xt.require(w, AREA)
    endpoint_probe(w, name)
    reader(w, node, name)


@given('"{node:Name}" is a program node with the input "{inp:Name}", granted the started test tool "{name:Name}"')
def reader_of_started(context, node, inp, name):
    w = context.world
    the("input", inp, xt.NOTES)
    xt.require(w, AREA)
    started_probe(w, name)
    reader(w, node, name)


@given('"{node:Name}" is a program node with the input "{inp:Name}", granted "{name:Name}"')
def reader_of_probe(context, node, inp, name):
    w = context.world
    the("input", inp, xt.NOTES)
    if name not in w.classes:
        raise AssertionError(f"the scenario applied no Tool {name}")
    reader(w, node, name)
    xt.fails_once(w, node)


@given('the endpoint test tool "{name:Name}" answers the field "{field:Name}" naming an artifact of 1 MiB it made')
def endpoint_makes(context, name, field):
    w = context.world
    xt.require(w, AREA)
    endpoint_probe(w, name)
    xt.server(w).control("artifact_out", {"field": field, "bytes": xt.MIB})
    note(w, field=field)


@given('the started test tool "{name:Name}" answers the field "{field:Name}" naming an artifact of 1 MiB it made')
def started_makes(context, name, field):
    w = context.world
    the("field", field, "weights")
    xt.require(w, AREA)
    started_probe(w, name, {"out": xt.MIB})
    note(w, field=field)


def faulty(context, name, **fault):
    w = context.world
    xt.require(w, AREA)
    endpoint_probe(w, name)
    if "put" in fault:
        xt.server(w).control("put_status", {"status": fault["put"]})
    else:
        xt.server(w).control("artifact_out", {"field": "weights", "bytes": xt.MIB, "fault": fault["get"]})
    note(w, fault=fault)


@given('the endpoint test tool "{name:Name}" names in its result a digest its "GET" answers 404 for')
def names_missing(context, name):
    faulty(context, name, get="404")


@given('the endpoint test tool "{name:Name}" names in its result a digest its "GET" answers other bytes for')
def names_other_bytes(context, name):
    faulty(context, name, get="other")


@given('the endpoint test tool "{name:Name}" answers 500 to the "PUT" of an artifact')
def refuses_put(context, name):
    faulty(context, name, put=500)


# --- the calls


def run_calls(w, node, name, arguments_list):
    xt.require(w, AREA)
    xt.set_script(w, node, xt.calls_script(node, [(name, a) for a in arguments_list]))
    note(w, node=node, tool=name)
    xt.run_programs(w, [node])


@when('"{node:Name}" calls "{name:Name}" with the argument "{arg:Name}" naming the artifact "{a:Name}", and again '
      'with "{same:Name}" naming the artifact "{b:Name}"')
def calls_naming_two(context, node, name, arg, a, same, b):
    the("argument", same, arg)
    run_calls(context.world, node, name, [{arg: named(a)}, {arg: named(b)}])


@when('"{node:Name}" calls "{name:Name}" twice with the argument "{arg:Name}" naming the artifact "{a:Name}"')
def calls_naming_twice(context, node, name, arg, a):
    # A second argument tells the two calls apart; the artifact named is the same.
    run_calls(context.world, node, name, [{arg: named(a), "n": 1}, {arg: named(a), "n": 2}])


@when('"{node:Name}" calls "{name:Name}" once with the argument "{arg:Name}" naming the artifact "{a:Name}"')
def calls_naming_once(context, node, name, arg, a):
    run_calls(context.world, node, name, [{arg: named(a)}])


@when('"{node:Name}" calls "{name:Name}" once')
def calls_once(context, node, name):
    run_calls(context.world, node, name, [{"x": 1}])


# --- what the tool received


def calls_received(w):
    return xt.received(w, "tools/call")


def object_problems(w, got):
    n = xt.notes(w)
    want = {"artifact": f"sha256:{n['digest']}", "bytes": n["bytes"]}
    return [] if got == want else [f"it received {json.dumps(got)[:300]}, not {json.dumps(want)}"]


@then('the tool received one call, its "{arg:Name}" the object naming the digest and the size of "{inp:Name}"')
def received_one_call(context, arg, inp):
    w = context.world
    got = calls_received(w)
    problems = [] if len(got) == 1 else [f"it received {len(got)} calls"]
    if got:
        problems += object_problems(w, (got[0].get("arguments") or {}).get(arg))
    xt.no_problems(f"the tool; {op.node_story(w, xt.state(w)['artifacts']['node'])}", problems)


@then('the job\'s log records "{inp:Name}" as read by the attempt')
def recorded_read(context, inp):
    w = context.world
    node = xt.state(w)["artifacts"]["node"]
    log = w.log()
    attempts = {a.get("attempt") for a in log.attempts_of(node)}
    reads = {r["body"].get("artifact") for r in log.kind("read") if r["body"].get("attempt") in attempts}
    digest = xt.notes(w)["digest"]
    if digest not in reads and f"sha256:{digest}" not in reads:
        raise AssertionError(f"no read record of the attempts of {node} names {digest}; they name "
                             f"{sorted(x for x in reads if x)}")


@then('the second call was answered with the error "{code:Name}", naming "{name:Name}"')
def second_refused(context, code, name):
    w = context.world
    raw = xt.answer_n(w, xt.state(w)["artifacts"]["node"], 2)["raw"]
    problems = [] if code in raw else [f"it does not hold {code}"]
    if name not in raw.replace(code, ""):
        problems.append(f"it does not name {name}")
    xt.no_problems(f"the answer to the second call, {raw[:500]!r}", problems)


@then('the server received one "PUT" of the bytes of "{inp:Name}" with the Tool\'s credential before the first '
      'call, and a "HEAD" and no "PUT" before the second')
def delivered_once(context, inp):
    w = context.world
    digest = xt.notes(w)["digest"]
    got = xt.server(w).received()
    calls = [e for e in got if e.get("method") == "tools/call"]
    problems = []
    if len(calls) != 2:
        problems.append(f"it received {len(calls)} calls")
    else:
        first = [e for e in got if e["n"] < calls[0]["n"] and e.get("artifact")]
        second = [e for e in got if calls[0]["n"] < e["n"] < calls[1]["n"] and e.get("artifact")]
        puts = [e for e in first if e["http"] == "PUT"]
        if len(puts) != 1 or puts[0].get("artifact") != digest or puts[0].get("body_sha256") != digest:
            problems.append(f"before the first call it received the PUTs "
                            f"{[(e.get('artifact'), e.get('body_bytes')) for e in puts]}, not one of {digest}")
        elif puts[0].get("authorization") != f"Bearer {w.values[xt.SECRET]}":
            problems.append("the PUT did not carry the Tool's credential")
        if not [e for e in second if e["http"] == "HEAD" and e.get("artifact") == digest]:
            problems.append("before the second call it received no HEAD of the artifact")
        if [e for e in second if e["http"] == "PUT"]:
            problems.append("before the second call it received a PUT")
    xt.no_problems(f"the server received {xt.summary(got)}", problems)


@then('each unit read the bytes of "{inp:Name}" at "/artifacts/" under its digest, and could not write there')
def units_read(context, inp):
    w = context.world
    node = xt.state(w)["artifacts"]["node"]
    n = xt.notes(w)
    problems = []
    for i in (1, 2):
        p = xt.payload_n(w, node, i)
        problems += [f"call {i}: {x}" for x in object_problems(w, (p.get("arguments") or {}).get("doc"))]
        arts = (p.get("record") or {}).get("artifacts") or []
        a = arts[0] if arts else {}
        if (a.get("hex"), a.get("read"), a.get("sha256")) != (n["digest"], n["bytes"], n["digest"]):
            problems.append(f"the unit of call {i} read {json.dumps(a)[:300]}")
        for what in ("write", "overwrite"):
            if not str(a.get(what)).startswith("failed"):
                problems.append(f"the unit of call {i} could {what} under /artifacts: {a.get(what)!r}")
    starts = {(xt.payload_n(w, node, i).get("record") or {}).get("start") for i in (1, 2)}
    if len(starts) != 2:
        problems.append("the two calls were answered by one unit")
    xt.no_problems("the units", problems)


# --- what the tool made


def reference(w):
    """(the value the caller received at the field, the digests it holds)."""
    s = xt.state(w)["artifacts"]
    ans = xt.answer_n(w, s["node"], 1)

    def find(value, depth=0):
        if depth > 8:
            return None
        if isinstance(value, dict):
            if s["field"] in value:
                return value[s["field"]]
            for v in value.values():
                got = find(v, depth + 1)
                if got is not None:
                    return got
        elif isinstance(value, list):
            for v in value:
                got = find(v, depth + 1)
                if got is not None:
                    return got
        elif isinstance(value, str) and "{" in value:
            try:
                return find(json.loads(value), depth + 1)
            except ValueError:
                return None
        return None
    got = find(ans["json"] if ans["json"] is not None else ans["raw"])
    if got is None:
        raise AssertionError(f"the result {s['node']} received holds no {s['field']}: {ans['raw'][:600]!r}")
    return got, HEX.findall(json.dumps(got))


def made_digest(w):
    s = xt.state(w)["artifacts"]
    if s["kind"] == "endpoint":
        made = xt.server(w).control("artifacts")["named"]
        if len(made) != 1:
            raise AssertionError(f"the tool named {len(made)} artifacts, not one: it received "
                                 f"{xt.summary(xt.server(w).received())}")
        return made[0]
    _, digests = reference(w)
    if not digests:
        raise AssertionError("the result the caller received names no digest")
    return digests[0]


@then('drome\'s store holds an artifact of that digest, labelled as the source of "{name:Name}"')
def store_holds(context, name):
    w = context.world
    digest = made_digest(w)
    data = w.api.artifact_or_none(digest)
    problems = []
    if data is None:
        problems.append(f"the store holds no artifact {digest}")
    elif (sha256(data), len(data)) != (digest, xt.MIB):
        problems.append(f"the artifact {digest} holds {len(data)} bytes whose digest is {sha256(data)}")
    else:
        labels = w.api.labels(digest) or {}
        if ((labels.get("confidentiality") or {}).get("level"), labels.get("integrity")) != ("public", "trusted"):
            problems.append(f"it is labelled {json.dumps(labels)[:300]}, not public and trusted as {name}'s source")
    xt.no_problems("the store", problems)


@then('the result "{node:Name}" received holds at "{field:Name}" a reference that reads those bytes')
def holds_reference(context, node, field):
    w = context.world
    value, digests = reference(w)
    digest = made_digest(w)
    problems = []
    if digest not in digests:
        problems.append(f"it holds {json.dumps(value)[:300]}, which does not name {digest}")
    elif w.api.artifact_or_none(digest) is None:
        problems.append(f"the reference's artifact {digest} cannot be read")
    xt.no_problems(f"the result of {node}", problems)


@then('the attempt of "{node:Name}" failed with class "{cls:Name}" and the reason "{code:Name}", naming the digest')
def failed_naming_digest(context, node, cls, code):
    w = context.world
    fault = xt.state(w)["artifacts"]["fault"]
    if "put" in fault:
        digest = xt.notes(w)["digest"]
    else:
        made = xt.server(w).control("artifacts")["named"]
        if not made:
            raise AssertionError(f"the tool named no artifact: it received {xt.summary(xt.server(w).received())}")
        digest = made[0]
    xt.no_problems(f"the attempt of {node}", xt.failure_problems(w, node, cls, code, [digest]))


@then("drome's store gained no artifact")
def store_gained_nothing(context):
    w = context.world
    fault = xt.state(w)["artifacts"]["fault"]
    made = xt.server(w).control("artifacts")["named"]
    problems = []
    if "put" in fault:
        if calls_received(w) or made:
            problems.append(f"the tool received {len(calls_received(w))} calls though the delivery was refused")
    for digest in made:
        if w.api.artifact_or_none(digest) is not None:
            problems.append(f"the store holds {digest}, which the result named")
    xt.no_problems("the store", problems)


# --- specs-tools-v4, BS-824: an input that reads a Dataset is a list of its items


@given('the Dataset "{dataset:Name}" holds three items, and "{node:Name}" is a program node whose input "{inp:Name}" '
       'reads them all, granted the endpoint test tool "{name:Name}"')
def reader_of_items(context, dataset, node, inp, name):
    w = context.world
    the("input", inp, dataset)
    xt.require(w, AREA)
    endpoint_probe(w, name)
    xt.program_node(w, node, [name])
    xt.with_items(w, node, dataset, 3)
    note(w, node=node, dataset=dataset)


@when('"{node:Name}" calls "{name:Name}" with the argument "{arg:Name}" naming the artifact "{a:Name}"')
def calls_naming(context, node, name, arg, a):
    run_calls(context.world, node, name, [{arg: named(a)}])


@then('the tool received "{arg:Name}" as a list of three objects, naming the digests and the sizes of the items of '
      '"{dataset:Name}" in their order')
def received_items(context, arg, dataset):
    w = context.world
    want = xt.named_objects(xt.items(w, dataset))
    got = [(e.get("arguments") or {}).get(arg) for e in calls_received(w)]
    if got != [want]:
        raise AssertionError(f"the tool received {arg} as {json.dumps(got)[:500]}, not once as {json.dumps(want)}; "
                             f"{op.node_story(w, xt.state(w)['artifacts']['node'])}")


@then("the job's log records each of the three items as read by the attempt")
def recorded_items_read(context):
    w = context.world
    s = xt.state(w)["artifacts"]
    log = w.log()
    attempts = {a.get("attempt") for a in log.attempts_of(s["node"])}
    reads = {str(r["body"].get("artifact")).replace("sha256:", "") for r in log.kind("read")
             if r["body"].get("attempt") in attempts}
    missing = [e["digest"] for e in xt.items(w, s["dataset"]) if e["digest"] not in reads]
    if missing:
        raise AssertionError(f"no read record of the attempts of {s['node']} names the items {missing}; they name "
                             f"{sorted(reads)}")
