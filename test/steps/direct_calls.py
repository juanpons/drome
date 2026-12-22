# SPDX-License-Identifier: Apache-2.0
"""`calls` and `call` (BEHAVIOUR-SPECS.md, 11.5; ARCHITECTURE.md, "`calls` and `call` (area 11.5)"): the
front door lists the calls of the installed tools its caller may make, and makes one. What each
wording stands for is in support/direct_calls.py.

- **A When with no Given before it** (BS-912, BS-924) sets `kit` up as the area's preamble has it.
- **"Through <surface>"** is the section's four surfaces; a step that names none uses the API.
- **"No server received a request"** counts what `kit`, `far` and `old` received since the
  scenario's Givens ended, the artifact routes too.
- **BS-921's client** is area 10.6's modern client on a `drome mcp` of the owner's
  (support/mcp_clients.py), declaring the tasks extension in the call's capabilities.
- **BS-924's "before any other request was made to drome"**: the server recorded the call between
  the moment the test sent its one request and the moment drome answered it, so nothing but that
  request let it through.
- **BS-995's reads** are the artifact and its labels, on each surface as support/direct_calls.py
  names them, by three forms of the digest and, beside them, by 64 hexadecimal characters drome
  never saw: "answered not found" is answered as that one is. Through the command the bytes may
  end with the newline it adds.
- **BS-996 to BS-998's result** is the MCP tool's whole result, its content blocks as `drome mcp`
  sent them; "byte for byte" is the size and the SHA-256 of what the test tool made.
- **BS-926's units** are told apart by the `start` each result's `record` gives; "no unit of it
  remains" reads containerd for the containers of the scenario's own image (support/plugins.py).
"""
import json
import secrets
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import direct_calls as dc  # noqa: E402
from support import exports as ex  # noqa: E402
from support import listings as li  # noqa: E402
from support import mcp_clients as mc  # noqa: E402
from support import plugins as pl  # noqa: E402
from support import programs  # noqa: E402
from support import projects as pj  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import sha256  # noqa: E402
from support.world import TRUSTED_SOURCE  # noqa: E402

KIB = 1024


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


def tool_and_call(reference):
    tool, _, call = reference.partition(".")
    return tool, call


def note(w, **kw):
    dc.state(w).update(kw)


def noted(w, key):
    if key not in dc.state(w):
        raise AssertionError(f"no step of the scenario left its {key}")
    return dc.state(w)[key]


# --- BS-910: calls lists the calls its caller may make


@given('the Tool "{tool:Name}" is at version {n:d}')
def tool_at_version(context, tool, n):
    w = context.world
    the("Tool", tool, dc.KIT)
    dc.require(w)
    for _ in range(n):
        dc.kit_tool(w)
    the("version", dc.version_of(w), n)
    dc.mark(w)


@when('the owner lists the calls of "{project:Name}" through {surface}')
def owner_lists(context, project, surface):
    w = context.world
    the("project", project, dc.PA)
    dc.require(w)
    pl.surface_of(surface)
    dc.ensure_kit(w)
    dc.list_calls(w, dc.OWNER, surface)


def listing(w):
    got = dc.last(w, "lists")
    return dc.answered(w, got, "the listing of the calls")


@then('the answer holds "{a:Name}" and "{b:Name}", each with version {n:d} and its class, and "{c:Name}" with its '
      'risk class')
def answer_holds_calls(context, a, b, n, c):
    w = context.world
    doc = listing(w)
    declared = dc.state(w)["kit"]["spec"]["calls"]
    problems = []
    for ref in (a, b):
        tool, call = tool_and_call(ref)
        the("Tool", tool, dc.KIT)
        want = declared[call]
        risk = want.get("riskClass") if ref == c else None
        if ref == c and not risk:
            raise AssertionError(f"the scenario's {ref} declares no risk class")
        problems += dc.listed_problems(dc.entry_for(doc, ref), ref, n, want.get("class", "acts"), risk)
    pl.no_problems(f"the listing {json.dumps(doc)[:600]}", problems)


@then('each holds the description and the parameters that reading the Tool gives for it')
def each_holds_definition(context):
    w = context.world
    doc = listing(w)
    read = pl.calls_of(pl.read_tool(w, dc.KIT, project=dc.PA))
    problems = []
    for call in ("read", "write"):
        ref = f"{dc.KIT}.{call}"
        entry = dc.entry_for(doc, ref)
        d = (read.get(call) or {}).get("definition") or {}
        if not d.get("description") or not isinstance(d.get("parameters"), dict):
            problems.append(f"reading the Tool gives {call} the definition {d!r}")
        if entry.get("description") != d.get("description"):
            problems.append(f"{ref} is listed with the description {entry.get('description')!r}, not "
                            f"{d.get('description')!r}")
        if entry.get("parameters") != d.get("parameters"):
            problems.append(f"{ref} is listed with the parameters {json.dumps(entry.get('parameters'))}, not "
                            f"{json.dumps(d.get('parameters'))}")
    pl.no_problems("the listing", problems)


# --- BS-911: calls lists nothing its caller would be refused


@given('the project of refusals')
def project_of_refusals(context):
    dc.refusals(context.world)


@given('the owner has approved nothing')
def approved_nothing(context):
    """A row of BS-911's outline: `far` stays as the project of refusals has it, not approved."""
    dc.require(context.world)


@given('the owner has approved "{tool:Name}" for "{project:Name}"')
def approved_for(context, tool, project):
    w = context.world
    the("project", project, dc.PA)
    dc.require(w)
    dc.approve(w, tool)
    dc.mark(w)


@when('"{who:Name}" lists the calls of "{project:Name}"')
def member_lists(context, who, project):
    w = context.world
    the("project", project, dc.PA)
    dc.require(w)
    dc.list_calls(w, who)


@then('the answer holds "{a:Name}" alone')
def answer_holds_one(context, a):
    w = context.world
    pl.no_problems("the listing", dc.alone_problems(listing(w), [a]))


@then('the answer holds "{a:Name}" and "{b:Name}" alone')
def answer_holds_two(context, a, b):
    w = context.world
    pl.no_problems("the listing", dc.alone_problems(listing(w), [a, b]))


# --- BS-912: call makes one call and answers its result


@when('the owner calls "{reference:Name}" with "{key:Name}" "{value:Name}" through {surface}')
def owner_calls_through(context, reference, key, value, surface):
    w = context.world
    dc.require(w)
    pl.surface_of(surface)
    dc.ensure_kit(w)
    dc.mark(w)
    dc.call(w, dc.OWNER, reference, {key: value}, surface)


@then('"{server:Name}" received one "tools/call" for "{call:Name}" with "{key:Name}" "{value:Name}"')
def received_one_with(context, server, call, key, value):
    w = context.world
    got = dc.calls_since(w, server)
    mine = [e for e in got if e.get("name") == call and (e.get("arguments") or {}).get(key) == value]
    assert len(got) == 1 and len(mine) == 1, (
        f"{server} received the tools/call {[(e.get('name'), e.get('arguments')) for e in got]}, not one for "
        f"{call} with {key} {value!r}; the call was answered {dc.text_of(dc.last(w))[:400]}")


@then("the answer holds an id, the Tool's version, and the result's text and structured content, not an error")
def answer_holds_result(context):
    w = context.world
    got = dc.last(w)
    answer = dc.answered(w, got)
    problems = dc.answer_problems(answer, dc.version_of(w))
    sc = dc.result_of(answer).get("structuredContent")
    if isinstance(sc, dict) and sc.get("arguments") != got["arguments"]:
        problems.append(f"its structured content holds the arguments {sc.get('arguments')!r}, not those sent")
    pl.no_problems(f"the answer {json.dumps(answer)[:600]}", problems)


# --- BS-913: a call its caller may not make


@when('"{who:Name}" calls "{reference:Name}"')
def member_calls(context, who, reference):
    w = context.world
    dc.require(w)
    dc.user_of(who)
    dc.call(w, who, reference)


@then('the call is refused "{code:Name}", naming "{reference:Name}"')
def call_refused(context, code, reference):
    w = context.world
    got = dc.last(w)
    pl.no_problems(f"the call of {reference}", dc.refusal_problems(got, code, reference))


@then('no server received a request, and the calls made in "{project:Name}" list none')
def no_server_received(context, project):
    w = context.world
    the("project", project, dc.PA)
    problems = [f"{name} received {pl.summary(dc.since(w, name))}" for name in dc.state(w)["servers"]
                if dc.since(w, name)]
    made = dc.entries(dc.answered(w, dc.list_calls(w, dc.OWNER, made=True), "the calls made"))
    if made:
        problems.append(f"the calls made in {project} list {made}")
    pl.no_problems("after the refusal", problems)


# --- BS-914: the credential


@given('the Tool "{tool:Name}" names the credential "{name:Name}", whose value is "{value:Name}"')
def tool_names_credential(context, tool, name, value):
    w = context.world
    the("Tool", tool, dc.KIT)
    dc.require(w)
    dc.project(w)
    dc.secret(w, name, value)
    dc.kit_tool(w, credential=name)
    dc.mark(w)


@when('the owner calls "{reference:Name}", lists the calls and reads the direct call\'s record')
def owner_calls_lists_reads(context, reference):
    w = context.world
    dc.require(w)
    answer = dc.called(w, dc.OWNER, reference)
    listed = dc.list_calls(w, dc.OWNER)
    made = dc.list_calls(w, dc.OWNER, made=True)
    record = dc.read_call(w, dc.OWNER, answer.get("id"))
    note(w, texts={"the answer": dc.last(w)["texts"], "the listing": listed["texts"],
                   "the record": made["texts"] + record["texts"]})


@then('"{server:Name}" received the header "Authorization: Bearer {value:Name}"')
def received_header(context, server, value):
    w = context.world
    got = dc.calls_since(w, server)
    want = f"Bearer {value}"
    assert got and all(e.get("authorization") == want for e in got), (
        f"the tools/call {server} received carried the Authorization "
        f"{[('set' if e.get('authorization') else None) for e in got]}, not the credential's value")


@then('neither the answer, the listing nor the record holds "{value:Name}"')
def none_holds_value(context, value):
    w = context.world
    found = [what for what, texts in noted(w, "texts").items() if any(value in t for t in texts)]
    assert not found, f"the value is held by {found}"


# --- BS-915: each direct call is recorded in its project


@given('the owner called "{reference:Name}" and was answered, and "{who:Name}" then called "{same:Name}" with '
       'arguments the tool answered as an error')
def two_calls_made(context, reference, who, same):
    w = context.world
    the("reference", same, reference)
    dc.require(w)
    tool, call = tool_and_call(reference)
    the("Tool", tool, dc.KIT)
    dc.kit_tool(w, sa_tools=[reference])
    marker = f"fail-{programs.nonce()}"
    w.doubles[dc.KIT].control("error", {"text": f"the test tool refuses {marker}", "match": {"fail": marker}})
    first = dc.called(w, dc.OWNER, reference, {"id": f"first-{programs.nonce()}"})
    time.sleep(1.1)   # the newest first: the two are made in different seconds
    second = dc.answered(w, dc.call(w, who, reference, {"fail": marker}), f"the call of {who}")
    if dc.result_of(second).get("isError") is not True:
        raise AssertionError(f"the scenario cannot be set up: the call of {who} was answered "
                             f"{json.dumps(second)[:400]}, not the tool's error")
    note(w, made=[{"who": who, "id": second.get("id")}, {"who": dc.OWNER, "id": first.get("id")}],
         reference=reference)
    dc.mark(w)


@when('the owner lists the calls made in "{project:Name}" through {surface}')
def owner_lists_made(context, project, surface):
    w = context.world
    the("project", project, dc.PA)
    dc.require(w)
    pl.surface_of(surface)
    dc.list_calls(w, dc.OWNER, surface, made=True)


def principal(w, who):
    return w.me() if who == dc.OWNER else dc.user_of(who)


@then('the answer holds two entries, that of "{who:Name}" first, each with its id, its caller, "{reference:Name}", '
      'the Tool\'s version and both times')
def two_entries(context, who, reference):
    w = context.world
    found = dc.entries(listing(w))
    made = noted(w, "made")
    the("first caller", made[0]["who"], who)
    problems = [] if len(found) == 2 else [f"it holds {len(found)} entries"]
    for entry, want in zip(found, made):
        mine = dc.record_problems(entry, principal(w, want["who"]), reference, dc.version_of(w))
        if entry.get("id") != want["id"]:
            mine.append(f"its id is {entry.get('id')!r}, not {want['id']!r}, the id its call was answered")
        problems += [f"the entry of {want['who']}: {p}" for p in mine]
    pl.no_problems(f"the calls made {json.dumps(found)[:800]}", problems)


@then('their outcomes are "{first:Name}" and "{second:Name}"')
def their_outcomes(context, first, second):
    w = context.world
    got = [e.get("outcome") for e in dc.entries(listing(w))]
    assert got == [first, second], f"the outcomes of the calls made are {got}, not {[first, second]}"


# --- BS-916: the record holds neither the arguments nor the result


@given('the owner called "{reference:Name}" with "{key:Name}" "{value:Name}", and the tool answered the text '
       '"{text:Name}"')
def owner_called_with(context, reference, key, value, text):
    w = context.world
    dc.require(w)
    dc.ensure_kit(w)
    w.doubles[dc.KIT].control("script", {"results": [], "then": text})
    answer = dc.called(w, dc.OWNER, reference, {key: value})
    if dc.result_of(answer).get("text") != text:
        raise AssertionError(f"the scenario cannot be set up: the call was answered {json.dumps(answer)[:400]}, "
                             f"not the text {text!r}")
    note(w, id=answer.get("id"))
    dc.mark(w)


@when("the owner reads the direct call's record in the calls made, and by its id after drome is stopped and "
      "started")
def reads_record_twice(context):
    w = context.world
    dc.require(w)
    made = dc.list_calls(w, dc.OWNER, made=True)
    found = [e for e in dc.entries(dc.answered(w, made, "the calls made")) if e.get("id") == noted(w, "id")]
    assert len(found) == 1, f"the calls made hold {len(found)} entries of the call {noted(w, 'id')}: {made['texts']}"
    dc.restart(w)
    by_id = dc.read_call(w, dc.OWNER, noted(w, "id"))
    dc.answered(w, by_id, "the read of the direct call by its id")
    note(w, texts={"the calls made": made["texts"], "the read by its id": by_id["texts"]})


@then('neither holds "{a:Name}" or "{b:Name}"')
def neither_holds(context, a, b):
    w = context.world
    found = [f"{what} holds {x}" for what, texts in noted(w, "texts").items() for x in (a, b)
             if any(x in t for t in texts)]
    assert not found, "; ".join(found)


# --- BS-917: what a direct call sends is not checked against labels


@given('a policy whose channels let content of "{level:Level}" confidentiality alone be sent to "{tool:Name}"')
def policy_public_only(context, level, tool):
    w = context.world
    the("confidentiality", level, "public")
    the("Tool", tool, dc.KIT)
    dc.require(w)
    dc.kit_tool(w)
    dc.private_source_tool(w)
    w.ensure_channel()
    name = f"public-only-{programs.nonce()}"
    local = [dc.PRIVATE_SRC] + ([w.channel] if w.channel else [])
    pj.registered(w, pj.OWNER, dc.policy_manifest(w, name, {"placement": dc.public_only_placement(local, tool)}))
    note(w, policy=name)
    dc.mark(w)


@when('a node that read "{level:Level}" content calls "{reference:Name}", and the owner calls "{same:Name}" '
      'directly')
def node_and_owner_call(context, level, reference, same):
    w = context.world
    the("confidentiality", level, "private")
    the("reference", same, reference)
    dc.require(w)
    node_id, owner_id = f"node-{programs.nonce()}", f"owner-{programs.nonce()}"
    node, job = "n1", f"j-labels-{programs.nonce()}"
    script = "; ".join([dc.tool_call_line(dc.PRIVATE_SRC, {"q": 1}),
                        dc.tool_call_line(reference, {"id": node_id}), programs.done()])
    dc.node_job(w, job, node, script, [dc.PRIVATE_SRC, reference], policy=noted(w, "policy"))
    read = [e for e in w.doubles[dc.PRIVATE_SRC].received() if e.get("tool") == dc.PRIVATE_SRC]
    if not read:
        raise AssertionError(f"the scenario cannot be set up: the node never read {dc.PRIVATE_SRC}; "
                             f"{[r['kind'] for r in ex.log_of(w, job).records][-12:]}")
    dc.call(w, dc.OWNER, reference, {"id": owner_id})
    note(w, node_id=node_id, owner_id=owner_id, job=job, node=node)


@then('the node\'s call is refused, and "{server:Name}" received one "tools/call", the owner\'s')
def node_refused_owner_made(context, server):
    w = context.world
    got = dc.calls_since(w, server)
    ids = [(e.get("arguments") or {}).get("id") for e in got]
    problems = []
    if ids != [noted(w, "owner_id")]:
        problems.append(f"{server} received the tools/call of {ids}; the node's is {noted(w, 'node_id')} and the "
                        f"owner's {noted(w, 'owner_id')}")
    log = ex.log_of(w, noted(w, "job"))
    attempts = [a.get("attempt") for a in log.attempts_of(noted(w, "node"))]
    failed = [r["body"] for r in log.kind("attempt-ended")
              if r["body"].get("attempt") in attempts and r["body"].get("outcome") == "failed"]
    if not log.kind("refused") and not any(b.get("class") == "policy" for b in failed):
        problems.append("the node's job records no refusal at a fence and no attempt failed with class policy: "
                        f"its attempts ended {[(b.get('outcome'), b.get('class')) for b in failed]}")
    if dc.last(w)["refused"]:
        problems.append(f"the owner's direct call was refused: {dc.text_of(dc.last(w))[:400]}")
    pl.no_problems("the two calls", problems)


# --- BS-918: the answer carries the Tool's labels


@given('the Tool "{tool:Name}" with a source of "{level:Level}" confidentiality and "{integrity:Integrity}" '
       'integrity')
def tool_with_source(context, tool, level, integrity):
    w = context.world
    the("Tool", tool, dc.KIT)
    dc.require(w)
    dc.kit_tool(w, source={"confidentiality": {"level": level}, "use": [], "integrity": integrity})
    note(w, it=f"{tool}.read")
    dc.mark(w)


@given('the outside Tool "{tool:Name}", approved for "{project:Name}", declaring no source')
def outside_tool_approved(context, tool, project):
    w = context.world
    the("Tool", tool, dc.FAR)
    the("project", project, dc.PA)
    dc.require(w)
    dc.project_policy(w)
    dc.far_tool(w, source=False, approved=True)
    note(w, it=f"{tool}.read")
    dc.mark(w)


@when('the owner calls a call of it')
def owner_calls_a_call(context):
    w = context.world
    dc.require(w)
    dc.call(w, dc.OWNER, noted(w, "it"), {"id": f"labels-{programs.nonce()}"})


def labels_of_answer(w):
    answer = dc.answered(w, dc.last(w))
    return answer.get("labels"), answer


@then('the answer\'s labels are "{level:Level}" and "{integrity:Integrity}"')
def labels_are(context, level, integrity):
    w = context.world
    labels, answer = labels_of_answer(w)
    pl.no_problems(f"the answer's labels {json.dumps(labels)}",
                   dc.labels_problems(labels, level, integrity, (), exact_use=True))


@then('the answer\'s labels are private, untrusted, every use restriction the policy names and '
      '"{use:Name}"')
def labels_most_restrictive(context, use):
    w = context.world
    the("use restriction", use, dc.OUTSIDE)
    labels, answer = labels_of_answer(w)
    pl.no_problems(f"the answer's labels {json.dumps(labels)}",
                   dc.labels_problems(labels, "private", "untrusted", (dc.USE, use)))


# --- BS-919: a direct call names an artifact drome holds


@given('the store of "{project:Name}" holds the artifact "{a:Name}", which the owner may read, and no artifact of '
       'the digest "{d:Name}"')
def store_holds(context, project, a, d):
    w = context.world
    the("project", project, dc.PA)
    dc.require(w)
    dc.kit_tool(w)
    held = dc.stored_artifact(w, a)
    got = w.api.artifact(held["digest"])
    if got != held["data"]:
        raise AssertionError(f"the scenario cannot be set up: artifact({a}) gives the owner {got[:80]!r}")
    note(w, artifacts={a: held, d: {"digest": secrets.token_hex(32), "bytes": 16}})
    dc.mark(w)


@when('the owner calls "{reference:Name}" with "{field:Name}" naming "{alias:Name}"')
def owner_calls_naming(context, reference, field, alias):
    w = context.world
    dc.require(w)
    held = noted(w, "artifacts")[alias]
    dc.call(w, dc.OWNER, reference, {field: dc.artifact_argument(held["digest"], held["bytes"])})


@then('"{server:Name}" holds the bytes of "{alias:Name}" when the call reaches it')
def server_holds_bytes(context, server, alias):
    w = context.world
    held = noted(w, "artifacts")[alias]
    dc.answered(w, dc.last(w))
    got = dc.calls_since(w, server)
    assert len(got) == 1, f"{server} received {len(got)} tools/call: {dc.text_of(dc.last(w))[:400]}"
    at_call = (got[0].get("held") or {}).get(held["digest"])
    puts = [e for e in dc.since(w, server) if e.get("http") == "PUT" and e.get("artifact") == held["digest"]]
    problems = []
    if at_call != held["bytes"]:
        problems.append(f"when the call arrived it held {at_call!r} bytes of {alias}, not {held['bytes']}")
    if not any(e.get("body_sha256") == held["digest"] for e in puts):
        problems.append(f"it was sent {[(e.get('body_sha256'), e.get('body_bytes')) for e in puts]}, not the "
                        f"bytes of {alias}")
    pl.no_problems(f"the artifact {alias} at {server}", problems)


@then('the call is refused "{code:Name}", naming "{alias:Name}", and "{server:Name}" received nothing')
def refused_naming_digest(context, code, alias, server):
    w = context.world
    held = noted(w, "artifacts")[alias]
    problems = dc.refusal_problems(dc.last(w), code, held["digest"])
    if dc.since(w, server):
        problems.append(f"{server} received {pl.summary(dc.since(w, server))}")
    pl.no_problems("the call", problems)


# --- BS-920: an artifact the tool made


@given('the call "{call:Name}" of "{tool:Name}" answers the field "{field:Name}" naming an artifact of {n:d} KiB '
       'it made')
def call_makes_artifact(context, call, tool, field, n):
    w = context.world
    the("Tool", tool, dc.KIT)
    dc.require(w)
    dc.kit_tool(w, extra=[call])
    w.doubles[tool].control("artifact_out", {"field": field, "bytes": n * KIB, "name": call})
    note(w, field=field, size=n * KIB)
    dc.mark(w)


@when('the owner calls "{reference:Name}", and reads the digest the answer gives with "artifact"')
def owner_calls_and_reads(context, reference):
    w = context.world
    dc.require(w)
    answer = dc.called(w, dc.OWNER, reference)
    named = (dc.result_of(answer).get("structuredContent") or {}).get(noted(w, "field"))
    digest = named.get("artifact") if isinstance(named, dict) else None
    data = w.api.artifact_or_none(digest.split(":", 1)[-1]) if isinstance(digest, str) else None
    note(w, named=named, data=data)


def made_by_tool(w):
    got = w.doubles[dc.KIT].control("artifacts").get("named") or []
    if not got:
        raise AssertionError("the test tool made no artifact")
    return got[-1]


@then('the answer\'s "{field:Name}" names the digest and the size')
def answer_names_artifact(context, field):
    w = context.world
    named = noted(w, "named")
    want = {"artifact": f"sha256:{made_by_tool(w)}", "bytes": noted(w, "size")}
    got = {k: named.get(k) for k in want} if isinstance(named, dict) else named
    assert got == want, f"the answer's {field} is {named!r}, not {want}"


@then('"artifact" gives the {n:d} KiB, byte for byte, with the labels of the Tool')
def artifact_gives(context, n):
    w = context.world
    data, digest = noted(w, "data"), made_by_tool(w)
    problems = []
    if not isinstance(data, (bytes, bytearray)) or len(data) != n * KIB or sha256(bytes(data)) != digest:
        problems.append(f"artifact gives {len(data) if data is not None else None} bytes"
                        f"{' of another digest' if data else ''}, not the {n * KIB} the tool made")
    labels = w.api.labels(digest)
    src = TRUSTED_SOURCE
    problems += dc.labels_problems(labels, src["confidentiality"]["level"], src["integrity"], src["use"],
                                   exact_use=True)
    pl.no_problems("the artifact the tool made", problems)


# --- BS-995 to BS-998 (batch artifact-read): a read by digest in either form, and what the MCP
# tool `artifact` gives of a picture, of other bytes that are not text, and of text


def call_makes(w, call, tool, field, **how):
    """`call` of `kit` answers `field` naming an artifact the test tool made as `how` says."""
    the("Tool", tool, dc.KIT)
    dc.require(w)
    dc.kit_tool(w, extra=[call])
    w.doubles[tool].control("artifact_out", dict({"field": field, "name": call}, **how))
    note(w, field=field)
    dc.mark(w)


@given('the call "{call:Name}" of "{tool:Name}" answers the field "{field:Name}" naming {picture:Picture} of {n:d} KiB '
       'it made, which is not UTF-8')
def call_makes_picture(context, call, tool, field, picture, n):
    call_makes(context.world, call, tool, field, bytes=n * KIB, kind=picture)


@given('the call "{call:Name}" of "{tool:Name}" answers the field "{field:Name}" naming a PNG of {n:d} bytes it made')
def call_makes_png(context, call, tool, field, n):
    call_makes(context.world, call, tool, field, bytes=n, kind="png")


@given('the call "{call:Name}" of "{tool:Name}" answers the field "{field:Name}" naming an artifact it made, '
       '{n:d} KiB neither UTF-8 nor a picture')
def call_makes_binary(context, call, tool, field, n):
    call_makes(context.world, call, tool, field, bytes=n * KIB, kind="binary")


@given('the call "{call:Name}" of "{tool:Name}" answers the field "{field:Name}" naming an artifact it made, '
       'the text "{text:Name}"')
def call_makes_text(context, call, tool, field, text):
    call_makes(context.world, call, tool, field, bytes=len(text.encode()), text=text)


def called_and_named(w, reference):
    """The owner's call of `reference`: the digest its answer names at the scenario's field, as
    the answer gives it, kept with what the test tool made, its digest and its size."""
    dc.require(w)
    answer = dc.called(w, dc.OWNER, reference)
    field = noted(w, "field")
    named = (dc.result_of(answer).get("structuredContent") or {}).get(field)
    digest = named.get("artifact") if isinstance(named, dict) else None
    if not isinstance(digest, str):
        raise AssertionError(f"the answer's {field} is {named!r}, naming no artifact")
    made = made_by_tool(w)
    size = w.doubles[dc.KIT].control("artifacts")["artifacts"].get(made)
    note(w, named=named, made=made, size=size)
    return digest


@when('the owner calls "{reference:Name}", and reads the artifact and its labels through {surface} by the digest as '
      'the answer gives it, by its {n:d} hexadecimal characters alone, and by those characters after "{prefix:Name}"')
def owner_reads_three_ways(context, reference, surface, n, prefix):
    w = context.world
    digest = called_and_named(w, reference)
    forms = dc.digest_forms(digest, prefix)
    the("digest the answer gives", digest, f"sha256:{noted(w, 'made')}")
    the("number of hexadecimal characters", len(forms[1]), n)
    reads = dc.reads_by_digest(w, surface, forms + [secrets.token_hex(32)])
    note(w, reads=reads[:3], unseen=reads[3], surface=pl.SURFACES.get(surface, surface))


@then('the first two reads give the same {n:d} KiB and the same labels')
def first_two_reads_same(context, n):
    w = context.world
    reads = noted(w, "reads")
    the("artifact's size", noted(w, "size"), n * KIB)
    pl.no_problems("the reads by digest", dc.same_reads_problems(reads[0], reads[1], noted(w, "made"), n * KIB,
                                                                 newline=noted(w, "surface") == li.CLI))


@then('the third read is answered not found')
def third_read_not_found(context):
    w = context.world
    with_status = noted(w, "surface") in (li.API, li.LIB)
    pl.no_problems("the third read", dc.not_found_problems(noted(w, "reads")[2], noted(w, "unseen"), with_status))


@when('the owner calls "{reference:Name}", and reads the digest the answer gives with the MCP tool "{tool:Name}"')
def owner_reads_with_tool(context, reference, tool):
    w = context.world
    digest = called_and_named(w, reference)
    note(w, result=dc.mcp_results(w, [(tool, {"digest": digest})])[0])


@then('the result is no error and holds one content block, of type "{kind:Name}" with the "{key:Name}" "{value:Name}"')
def result_one_block_with(context, kind, key, value):
    result = noted(context.world, "result")
    problems = dc.block_problems(result, kind)
    got = dc.blocks_of(result)
    if not problems and got[0].get(key) != value:
        problems.append(f"the block's {key} is {got[0].get(key)!r}, not {value}")
    pl.no_problems("the result of the MCP tool", problems)


@then('the block\'s "{key:Name}", decoded from base64, is the artifact byte for byte')
def block_is_artifact(context, key):
    w = context.world
    pl.no_problems("the block", dc.data_problems(noted(w, "result"), key, noted(w, "made"), noted(w, "size")))


@then('the result\'s text is a JSON object with the digest as "{digest_key:Name}", the "{size_key:Name}" {n:d}, and '
      '"{base64_key:Name}" that decodes to the artifact byte for byte')
def result_is_base64_object(context, digest_key, size_key, n, base64_key):
    w = context.world
    the("artifact's size", noted(w, "size"), n)
    pl.no_problems("the result of the MCP tool", dc.base64_object_problems(
        noted(w, "result"), digest_key, size_key, base64_key, noted(w, "made"), n))


@then('the result\'s text is "{text:Name}"')
def result_text_is(context, text):
    result = noted(context.world, "result")
    problems = dc.block_problems(result, "text")
    if dc.result_text(result) != text:
        problems.append(f"its text is {dc.result_text(result)[:200]!r}, not {text!r}")
    pl.no_problems("the result of the MCP tool", problems)


@then('the result holds one content block, of type "{kind:Name}", whose "{key:Name}" decodes to the artifact byte for '
      'byte')
def result_one_block_decodes(context, kind, key):
    w = context.world
    result = noted(w, "result")
    problems = dc.block_problems(result, kind)
    pl.no_problems("the result of the MCP tool",
                   problems or dc.data_problems(result, key, noted(w, "made"), noted(w, "size")))


@then('the result is an error "{code:Name}" with "{key:Name}" {n:d} and "{key2:Name}" {n2:d}, holding no '
      '"{absent:Name}" and no image block')
def result_too_large(context, code, key, n, key2, n2, absent):
    w = context.world
    the("artifact's size", noted(w, "size"), n2 if key2 == "size" else n)
    pl.no_problems("the result of the MCP tool",
                   dc.too_large_problems(noted(w, "result"), code, {key: n, key2: n2}, absent))


# --- BS-921: a long direct call is a task


@given('the call "{call:Name}" of "{tool:Name}" is kept as a task for {seconds:d} seconds with the status message '
       '"{message:Name}"')
def call_kept_as_task(context, call, tool, seconds, message):
    w = context.world
    the("call", (tool, call), (dc.KIT, dc.SLOW))
    dc.require(w)
    dc.kit_tool(w, extra=[call])
    dc.slow_task(w, seconds, message)
    dc.mark(w)


def task_call(w, reference):
    got = mc.call(w, "modern", "call", {"call": reference, "arguments": {}, "project": dc.PA}, tasks=True)
    note(w, first=got)
    result = got.get("result") or {}
    if got.get("error") is not None or result.get("resultType") != "task" or not result.get("taskId"):
        raise AssertionError(f"the call was answered {mc.said(got)}, not a task")
    return result["taskId"]


def task_get(w, task):
    got = mc.ask(w, "modern", "tasks/get", {"taskId": task})
    return {"status": (got.get("result") or {}).get("status"),
            "message": (got.get("result") or {}).get("statusMessage"), "got": got}


def follow(w, task):
    seen, deadline = [], time.time() + dc.END_WAIT
    while True:
        seen.append(task_get(w, task))
        if seen[-1]["status"] in dc.TERMINAL or seen[-1]["got"].get("error") or time.time() > deadline:
            return seen
        time.sleep(1)


@when('a modern client that declares tasks calls "{reference:Name}" through the MCP tool, and follows it to its '
      'end')
def client_follows(context, reference):
    w = context.world
    dc.require(w)
    note(w, seen=follow(w, task_call(w, reference)))


@when('a modern client that declares tasks calls "{reference:Name}" through the MCP tool, and cancels it after '
      '{seconds:d} seconds')
def client_cancels(context, reference, seconds):
    w = context.world
    dc.require(w)
    task = task_call(w, reference)
    time.sleep(seconds)
    note(w, cancel=mc.ask(w, "modern", "tasks/cancel", {"taskId": task}), seen=follow(w, task))


@then('the call was answered at once with a task')
def answered_with_task(context):
    w = context.world
    got = noted(w, "first")
    assert got["took"] < dc.AT_ONCE, f"the call was answered after {got['took']:.1f} s"


@then('"tasks/get" answered "working" with "{message:Name}" and then "{status:Name}" with the result')
def tasks_get_answered(context, message, status):
    w = context.world
    seen = noted(w, "seen")
    summary = [(s["status"], s["message"]) for s in seen]
    problems = []
    if not any(s["status"] == "working" and s["message"] == message for s in seen[:-1]):
        problems.append(f"no tasks/get answered working with {message!r}")
    last = seen[-1]
    if last["status"] != status:
        problems.append(f"the last answered {last['status']!r}, not {status}")
    result = ((last["got"].get("result") or {}).get("result")) or {}
    answer = mc.json_of(result) or result.get("structuredContent") or {}
    inner = dc.result_of(answer)
    if result.get("isError") or inner.get("isError") is not False or not inner.get("text"):
        problems.append(f"its result is {json.dumps(result)[:400]}, not the call's answer with the tool's result")
    pl.no_problems(f"tasks/get answered {summary}", problems)


@then('drome\'s task and the tool\'s are both "{status:Name}"')
def both_cancelled(context, status):
    w = context.world
    the("status", status, "cancelled")
    seen = noted(w, "seen")
    problems = [] if seen[-1]["status"] == status else [
        f"drome's task reads {[(s['status'], s['message']) for s in seen]}; its cancel was answered "
        f"{mc.said(noted(w, 'cancel'))}"]
    pl.no_problems("the cancelled call", problems + dc.task_cancelled_problems(w))


# --- BS-922: any other caller reads a long direct call by its id


def command_call(w, reference):
    got = dc.call(w, dc.OWNER, reference, None, pl.COMMAND)
    answer = dc.answered(w, got)
    note(w, first=got, id=answer.get("id"), t0=got["asked"])
    return answer


def wait_until(t0, seconds):
    left = t0 + seconds - time.time()
    if left > 0:
        time.sleep(left)


@when('the owner calls "{reference:Name}" through the command, and reads it by its id after {a:d} and after {b:d} '
      'seconds')
def command_reads(context, reference, a, b):
    w = context.world
    dc.require(w)
    command_call(w, reference)
    reads = []
    for seconds in (a, b):
        wait_until(noted(w, "t0"), seconds)
        reads.append(dc.read_call(w, dc.OWNER, noted(w, "id"), pl.COMMAND))
    note(w, reads=reads)


@when('the owner calls "{reference:Name}" through the command, and cancels it by its id after {seconds:d} seconds')
def command_cancels(context, reference, seconds):
    w = context.world
    dc.require(w)
    command_call(w, reference)
    wait_until(noted(w, "t0"), seconds)
    cancel = dc.read_call(w, dc.OWNER, noted(w, "id"), pl.COMMAND, cancel=True)
    note(w, cancel=cancel, reads=[dc.read_until(w, noted(w, "id"), pl.COMMAND)])


@then('the call was answered at once with an id and the outcome "{outcome:Name}"')
def answered_with_id(context, outcome):
    w = context.world
    got = noted(w, "first")
    answer = got["answer"]
    problems = []
    if got["answered"] - got["asked"] >= dc.AT_ONCE + 2:   # the command's own start is in the time
        problems.append(f"it was answered after {got['answered'] - got['asked']:.1f} s")
    if not answer.get("id"):
        problems.append("it holds no id")
    if answer.get("outcome") != outcome:
        problems.append(f"its outcome is {answer.get('outcome')!r}, not {outcome}")
    pl.no_problems(f"the answer {json.dumps(answer)[:400]}", problems)


@then('the reads give "working" with "{message:Name}" and then "{outcome:Name}" with the result')
def reads_give(context, message, outcome):
    w = context.world
    first, second = [dc.answered(w, r, "a read of the direct call") for r in noted(w, "reads")]
    problems = []
    if first.get("outcome") != "working" or first.get("statusMessage") != message:
        problems.append(f"the first read gives {first.get('outcome')!r} with {first.get('statusMessage')!r}")
    r = dc.result_of(second)
    if second.get("outcome") != outcome or r.get("isError") is not False or not r.get("text"):
        problems.append(f"the second read gives {json.dumps(second)[:400]}")
    pl.no_problems("the reads of the direct call", problems)


@then('it reads "{outcome:Name}", and the tool\'s task is "{status:Name}"')
def reads_cancelled(context, outcome, status):
    w = context.world
    the("status", status, "cancelled")
    last = dc.answered(w, noted(w, "reads")[-1], "the read of the direct call")
    problems = [] if last.get("outcome") == outcome else [
        f"it reads {json.dumps(last)[:300]}; its cancel was answered {dc.text_of(noted(w, 'cancel'))[:300]}"]
    pl.no_problems("the cancelled call", problems + dc.task_cancelled_problems(w))


# --- BS-923: a direct call's run ends at the Tool's limit


@given('the Tool "{tool:Name}" has a run-time limit of {limit:d} seconds, and its call "{call:Name}" runs '
       '{seconds:d} seconds')
def tool_with_limit(context, tool, limit, call, seconds):
    w = context.world
    the("call", (tool, call), (dc.KIT, dc.SLOW))
    dc.require(w)
    dc.kit_tool(w, extra=[call], maxRunSeconds=limit)
    dc.slow_task(w, seconds, "running")
    dc.mark(w)


@when('the owner calls "{reference:Name}", and reads it by its id after {seconds:d} seconds')
def owner_calls_and_reads_by_id(context, reference, seconds):
    w = context.world
    dc.require(w)
    got = dc.call(w, dc.OWNER, reference)
    answer = dc.answered(w, got)
    wait_until(got["asked"], seconds)
    note(w, id=answer.get("id"), reads=[dc.read_call(w, dc.OWNER, answer.get("id"))])


@then('its outcome is "{outcome:Name}", and the tool\'s task is "{status:Name}"')
def outcome_and_task(context, outcome, status):
    w = context.world
    the("status", status, "cancelled")
    last = dc.answered(w, noted(w, "reads")[-1], "the read of the direct call")
    problems = [] if last.get("outcome") == outcome else [f"it reads {json.dumps(last)[:300]}"]
    pl.no_problems("the direct call at its Tool's limit", problems + dc.task_cancelled_problems(w))


# --- BS-924 and BS-925: a call that acts is not held, and carries its id as the key


@given('the call "{acts:Name}" of "{tool:Name}" declares that it supports an idempotency key, and "{reads:Name}" '
       'declares none')
def write_supports_key(context, acts, tool, reads):
    w = context.world
    the("calls", (tool, acts, reads), (dc.KIT, "write", "read"))
    dc.require(w)
    dc.kit_tool(w, supported=True)
    dc.mark(w)


@when('the owner calls "{reference:Name}"')
def owner_calls(context, reference):
    w = context.world
    dc.require(w)
    if "kit" not in dc.state(w):
        dc.ensure_kit(w)
        dc.mark(w)
    dc.call(w, dc.OWNER, reference, {"id": f"direct-{programs.nonce()}"})


def the_request(w, server, call=None):
    dc.answered(w, dc.last(w))
    got = dc.calls_since(w, server, call)
    assert len(got) == 1, (f"{server} received {len(got)} tools/call"
                           f"{' for ' + call if call else ''}: {pl.summary(dc.since(w, server))}")
    return got[0]


@then('"{server:Name}" received the "tools/call" for "{call:Name}" before any other request was made to drome')
def received_before_any_other(context, server, call):
    w = context.world
    got = dc.last(w)
    e = the_request(w, server, call)
    at = e.get("at")
    assert isinstance(at, (int, float)) and got["asked"] - 1 <= at <= got["answered"] + 1, (
        f"{server} recorded the call at {at!r}; the owner's one request was sent at {got['asked']:.1f} and "
        f"answered at {got['answered']:.1f}")


@then('"approvals" and "requests" list nothing for it')
def nothing_listed(context):
    w = context.world
    answer = dc.answered(w, dc.last(w))
    approvals = ex.approvals(w.api.approvals())
    requests = w.api.requests()
    items = requests.get("items") if isinstance(requests, dict) else requests
    needles = [n for n in (str(answer.get("id") or ""), dc.last(w)["reference"]) if n]
    problems = []
    if any(a.get("name") == dc.KIT for a in approvals):
        problems.append(f"approvals lists {[a for a in approvals if a.get('name') == dc.KIT]}")
    if items or any(n in json.dumps(requests) for n in needles):
        problems.append(f"requests lists {json.dumps(requests)[:400]}")
    pl.no_problems("after the direct call that acts", problems)


@then('the request "{server:Name}" received held the answer\'s id as its key')
def held_id_as_key(context, server):
    w = context.world
    e = the_request(w, server)
    answer = dc.last(w)["answer"]
    assert answer.get("id") and dc.key_of(e) == answer["id"], (
        f"the request held the key {dc.key_of(e)!r}; the answer's id is {answer.get('id')!r}")


@then('the request "{server:Name}" received held no idempotency key')
def held_no_key(context, server):
    w = context.world
    e = the_request(w, server)
    assert dc.key_of(e) is None, f"the request held the key {dc.key_of(e)!r}"


# --- BS-926: a direct call of a started Tool


def started(w, name, kept):
    dc.require(w)
    dc.project(w)
    image = pl.tool_image(w, tools=["read"])
    doc = pl.tool_manifest(w, name, dc.started_spec(image, kept), dc.PA)
    pl.registered(w, doc, dc.AREA)
    note(w, it=f"{name}.read", image=image, kept=kept)


@given('a started Tool declaring 256 MiB of memory, whose server records each start')
def started_tool(context):
    started(context.world, "st", False)


@given('a kept Tool, whose server records each start')
def kept_tool(context):
    started(context.world, "kt", True)


@when('the owner calls it twice')
def owner_calls_twice(context):
    w = context.world
    dc.require(w)
    note(w, answers=[dc.called(w, dc.OWNER, noted(w, "it"), {"x": i}) for i in (1, 2)])


def unit_records(w):
    recs = [dc.record_of(a) for a in noted(w, "answers")]
    missing = [json.dumps(a)[:300] for a, r in zip(noted(w, "answers"), recs) if not r]
    if missing:
        raise AssertionError(f"a call's answer holds nothing of the test tool's: {missing}")
    return recs


@then('its server was started twice, each unit had 256 MiB, and no unit of it remains')
def started_twice(context):
    w = context.world
    recs = unit_records(w)
    problems = []
    if len({r.get("start") for r in recs}) != 2 or any(r.get("calls") != 1 for r in recs):
        problems.append(f"the calls were answered by the starts {[(r.get('start'), r.get('calls')) for r in recs]}, "
                        "(start, calls it received)")
    problems += [f"a unit held the resources {r.get('resources')!r}" for r in recs
                 if dc.resources_of(r).get("memoryMiB") != 256]
    left = pl.units_settle(noted(w, "image"), 0, kind="call")
    if left:
        problems.append(f"units of it remain: {left}")
    pl.no_problems("the two units", problems)


@then('its server was started once and received both calls')
def started_once(context):
    w = context.world
    recs = unit_records(w)
    got = [(r.get("start"), r.get("calls")) for r in recs]
    problems = []
    if len({s for s, _ in got}) != 1 or [c for _, c in got] != [1, 2]:
        problems.append(f"the calls were answered by {got}, (start, calls it received)")
    starts = pl.journal_starts(w)
    if len(starts) != 1:
        problems.append(f"its journal counts the starts {starts}")
    pl.no_problems("the kept server", problems)
