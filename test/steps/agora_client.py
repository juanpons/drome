# SPDX-License-Identifier: Apache-2.0
"""Areas 10.10's and 10.11's steps: drome is a client of the agora, and a participant outside
drome (BEHAVIOUR-SPECS.md, 10.10 and 10.11; FS-823 to FS-835; ARCHITECTURE.md, "drome as its
client (area 10.10)" and "Participants outside drome (area 10.11)").

"A test agora" is the real `agora` binary with a recording proxy in front of it, which the test
can stop; `c1` is a Conversation whose `endpoint` names it, its `credential` the Secret of drome's
token there; `m1` and `m2` are agent nodes on the test model that join it, as area 9.1's are, in
the job `j1`; `ana` and `d2` are its participants that are not drome (support/agoras.py). A member
that "makes its next request" calls probe-reads first and is held before its second request, as
areas 9.1 and 9.2 hold one. What the test agora received is read from the proxy, of drome's
participant alone.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles import control  # noqa: E402
from support import agora as ag  # noqa: E402
from support import agoras as av  # noqa: E402
from support import context as ctx  # noqa: E402
from support import ext_tools as xt  # noqa: E402
from support import joins as jn  # noqa: E402
from support import tool_defs as td  # noqa: E402
from support import types  # noqa: E402,F401

JOB = av.JOB
C1 = "c1"
WAIT_SECONDS = 2   # BS-827: how long its member waits for a message nobody posts


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


def note(w, **kw):
    av.state(w).setdefault("noted", {}).update(kw)


def noted(w, key):
    got = av.state(w).get("noted", {}).get(key)
    if got is None:
        raise AssertionError(f"the scenario noted no {key} before this step")
    return got


def post_text(w, node, text):
    av.state(w).setdefault("texts", {})[node] = text


# --- BS-805: drome starts an agora of its own


@given('the Conversation "{c:Name}" names no endpoint, and a member posted "{text:Name}" to it')
def own_with_post(context, c, text):
    w = context.world
    av.on_own_agora(w, c)
    av.member(w, "m1", c, [ag.post(c, text)])
    ag.run(w)
    ag.wait_posted(w, JOB, 1, f"the post of {text!r} to {c} recorded")


@when('drome is stopped and started')
def stopped_and_started(context):
    w = context.world
    av.require(w, "10.10")
    procs = {"served": av.agora_processes(w)}
    av.stop_drome(w)
    deadline = time.monotonic() + 15
    while av.agora_processes(w) and time.monotonic() < deadline:
        time.sleep(0.2)
    procs["stopped"] = av.agora_processes(w)
    av.start_drome(w)
    procs["again"] = av.agora_processes(w)
    note(w, procs=procs)


@then('one "{name:Name}" process ran while drome served, and none while it was stopped')
def one_process(context, name):
    the("process", name, "agora")
    procs = noted(context.world, "procs")
    problems = []
    for when_ in ("served", "again"):
        if len(procs[when_]) != 1:
            problems.append(f"{len(procs[when_])} ran while drome served ({'before' if when_ == 'served' else 'after'} "
                            f"the stop): {procs[when_]}")
    if procs["stopped"]:
        problems.append(f"{len(procs['stopped'])} ran 15 s after drome stopped: {procs['stopped']}")
    av.no_problems("the `agora serve` processes on drome's state directory", problems)


@then('the build names an agora version')
def build_names_agora(context):
    got = context.world.api.build()
    version = got.get("agora") if isinstance(got, dict) else None
    if isinstance(version, dict):
        version = version.get("version")
    assert isinstance(version, str) and version.strip(), (
        f"build() gives `agora` {(got or {}).get('agora')!r}, not the version of the binary drome starts")


@then('"{text:Name}" is read from "{c:Name}" through drome\'s API')
def read_through_api(context, text, c):
    w = context.world
    got = ag.listed(w, c)
    assert any(m.get("text") == text for m in got), f"messages({c}) gives {got!r}, none holding {text!r}"


# --- BS-806: a Conversation may name the agora that holds it


@when('the owner applies "{c:Name}" naming a test agora')
def applies_naming_test(context, c):
    w = context.world
    av.require(w, "10.10")
    svc = av.test_agora(w)
    av.apply_conversation(w, c, av.INTERNAL, av.proxied(svc), av.ensure_secret(w, svc))


@then('the test agora holds "{c:Name}", with drome\'s participant joined')
def test_agora_holds(context, c):
    w = context.world
    av.registered(w, c, av.state(w)["applied"]["object"])
    svc = av.test_agora(w)
    got = svc.members(av.DROME, c)
    assert av.DROME in got, f"members of {c} at the test agora lists {got!r}, not drome's participant {av.DROME}"


@when('the owner applies "{c:Name}" naming a closed port')
def applies_naming_closed(context, c):
    w = context.world
    av.require(w, "10.10")
    name = f"{av.SECRET}-closed"
    w.values[name] = f"token-{w.marker('closed-port')}"
    w.apply([av.secret_manifest(name, w.values[name])])
    port = av.free_port()
    note(w, port=port)
    av.apply_conversation(w, c, av.INTERNAL, f"mcp://127.0.0.1:{port}/mcp", name)


@then('it is refused "{code:Name}", naming the endpoint')
def refused_naming_endpoint(context, code):
    w = context.world
    got = td.answer(w)
    problems = td.refusal_problems(got, code)
    port = noted(w, "port")
    if f"127.0.0.1:{port}" not in td.refusal_text(got):
        problems.append(f"its reasons do not name the endpoint, 127.0.0.1:{port}")
    av.no_problems(f"the apply answered {json.dumps(got)[:800]}", problems)


@when('the owner applies a second version of "{c:Name}" naming another endpoint')
def applies_second_version(context, c):
    w = context.world
    svc = av.on_test_agora(w, c)
    other = control.agora_proxy(svc.port)   # the same agora, reached at another address
    w.doubles["agora-proxy-other"] = other
    av.apply_conversation(w, c, av.INTERNAL, svc.endpoint(other.port), av.ensure_secret(w, svc))


# --- BS-807: a post is checked by drome, and then posted to the agora


@given('"{n:Name}" reads an input whose labels exceed those of "{c:Name}"')
def reads_beyond(context, n, c):
    """What it reads is a result of probe-private, private to p-4711, at its first step: an input
    it declared would keep it out of the Conversation at admission (FS-406)."""
    w = context.world
    av.on_test_agora(w, c)
    ag.ensure_private_tool(w)
    av.member(w, n, c)
    note(w, beyond=n)


@when('"{a:Name}" posts "{x:Name}" to "{c:Name}", and "{b:Name}" posts "{y:Name}" to "{c2:Name}"')
def two_post(context, a, x, c, b, y, c2):
    w = context.world
    av.on_test_agora(w, c)
    beyond = av.state(w).get("noted", {}).get("beyond")
    for n, text, conv in ((a, x, c), (b, y, c2)):
        first = [ag.call(ag.PRIVATE_TOOL, {"q": 1})] if n == beyond else []
        av.member(w, n, conv, first + [ag.post(conv, text)])
        post_text(w, n, text)
    ag.run(w)


@then('the test agora received one "{tool:Name}", carrying the id of the call of "{n:Name}" as its idempotency '
      'key and the job, node and attempt of "{n2:Name}" as its "as"')
def received_one_post(context, tool, n, n2):
    the("node", n2, n)
    w = context.world
    got = av.received(w, tool=tool)
    if len(got) != 1:
        raise AssertionError(f"the test agora received {len(got)} {tool} of drome's participant, not one: "
                             f"{[e.get('arguments') for e in got]}; {av.node_story(w, n)}")
    e = got[0]
    calls = av.post_calls(w, n)
    problems = []
    if not calls:
        problems.append(f"the log of {JOB} holds no closing record of a call of {n}, outcome posted")
    elif e.get("idempotencyKey") != calls[0]["call"]:
        problems.append(f"its idempotency key is {e.get('idempotencyKey')!r}, not the call's id {calls[0]['call']!r}")
    args = e.get("arguments") if isinstance(e.get("arguments"), dict) else {}
    problems += av.as_problems(w, args.get("as"), n)
    if args.get("text") != av.state(w)["texts"][n]:
        problems.append(f"its text is {args.get('text')!r}, not {av.state(w)['texts'][n]!r}")
    av.no_problems(f"the {tool} the test agora received", problems)


@then('the "posted" record of "{n:Name}" holds the number the agora answered')
def posted_holds_number(context, n):
    w = context.world
    got = av.received(w, tool="post")
    answered = [av.seq_answered(e) for e in got]
    records = ag.posted(w, ag.job_name_of(w, n))
    assert len(records) == 1 and answered and records[0].get("seq") == answered[0] is not None, (
        f"the posted records of {n}'s job are {records!r}, and the agora answered the numbers {answered}")


@then('the post of "{n:Name}" was refused "{code:Name}", and no request for it reached the agora')
def post_refused_unsent(context, n, code):
    w = context.world
    _, _, result = ag.post_answer(w, n)
    problems = []
    if code not in json.dumps(result):
        problems.append(f"drome answered its call of {ag.POST} {result!r}, not {code}")
    text = av.state(w)["texts"][n]
    sent = [e for e in av.received(w, drome=False) if text in json.dumps(e.get("arguments"))]
    if sent:
        problems.append(f"the agora received {av.summary(sent)} holding {text!r}")
    av.no_problems(f"the post of {n}", problems)


# --- BS-808: what a member is pushed is read from the agora, and kept by drome


@when('"{a:Name}" posts "{x:Name}" to "{c:Name}", "{b:Name}" makes its next request, and then the test agora is '
      'stopped')
def post_next_stop(context, a, x, c, b):
    w = context.world
    av.on_test_agora(w, c)
    av.member(w, a, c)
    av.member(w, b, c)
    av.held_before_second(w, [b])
    av.gated_posts(w, a, c, [x])
    post_text(w, a, x)
    note(w, conversation=c, poster=a, reader=b)
    av.run_around(w, av.member_posts(w, a, 1))
    av.stop_test_agora(w)


@then('the agora had received a "{tool:Name}" read above the number last pushed to the attempt of "{b:Name}"')
def received_read_above(context, tool, b):
    """The attempt of `b` had been pushed nothing of the conversation, so the read is above the
    number before the post's; its answer holds the post."""
    w = context.world
    c, a = noted(w, "conversation"), noted(w, "poster")
    seq = ag.posted(w, ag.job_name_of(w, a), c)[0].get("seq")
    reads = [e for e in av.received(w, tool=tool)
             if (e.get("arguments") or {}).get("conversation") == c]
    found = []
    for e in reads:
        result = e.get("result") if isinstance(e.get("result"), dict) else {}
        if isinstance(result.get("result"), dict):   # a task's answer, its result within
            result = result["result"]
        msgs = (result.get("structuredContent") or {}).get("messages") or []
        if (e["arguments"].get("after") or 0) == seq - 1 and seq in [m.get("seq") for m in msgs]:
            found.append(e)
    assert found, (f"the test agora received {len(reads)} {tool} of {c} from drome, after "
                   f"{[(e['arguments'].get('after'), e.get('status')) for e in reads]}; none is above "
                   f"{seq - 1} and answered with the message {seq}")


@then('the request of "{b:Name}" carried the message as area 9.2\'s push does')
def carried_as_push(context, b):
    w = context.world
    c, a = noted(w, "conversation"), noted(w, "poster")
    entry = av.second_request(w, b)
    blocks = [p for p in ag.pushes(entry) if p["conversation"] == c]
    text = av.state(w)["texts"][a]
    problems = []
    if not blocks:
        problems.append(f"request {entry.get('n')} holds no line `drome: agora {c}`{ag.old_form(entry)}")
    elif [m["text"] for m in blocks[0]["messages"]] != [text] or not blocks[0]["messages"][0]["tag"]:
        problems.append(f"under `drome: agora {c}` it holds {blocks[0]['lines'][1:]}, not one line "
                        f"`[<tag>] {text}`")
    av.no_problems(f"the next request of {b}", problems)
    note(w, that_request=(b, entry.get("n")))


@then('that request, rebuilt from the job\'s log and drome\'s store, is byte-identical to the one the model '
      'received')
def rebuilt_identical(context):
    w = context.world
    b, n = noted(w, "that_request")
    svc = av.test_agora(w)
    assert svc.stopped is not None and not svc.alive(), "the test agora is still running"
    found = [e for e in ag.with_calls(w, b) if e.get("n") == n]
    if not found:
        raise AssertionError(f"request {n} of {b} is no request of its attempts' model calls")
    call = found[0]["calls"][0]
    rebuilt = w.api.rebuild(ag.job_id(w, ag.job_name_of(w, b)), call)
    got = ctx.raw(found[0])
    where = next((i for i, (x, y) in enumerate(zip(rebuilt, got)) if x != y), min(len(rebuilt), len(got)))
    assert rebuilt == got, (
        f"drome's rebuild of {call} ({len(rebuilt)} bytes) differs from request {n} as the model received "
        f"it ({len(got)} bytes), first at byte {where}: rebuilt {rebuilt[where:where + 80]!r}, received "
        f"{got[where:where + 80]!r}")


# --- BS-809: an agora that cannot be reached, or that asks for input


@given('the test agora is stopped')
def test_agora_stopped(context):
    w = context.world
    av.on_test_agora(w, C1)
    av.stop_test_agora(w)


@given('the test agora answers a waiting read with a task that stands at "{status:Name}"')
def test_agora_asks_input(context, status):
    the("status", status, "input_required")
    w = context.world
    svc = av.on_test_agora(w, C1)
    svc.proxy.control("fault", {"fault": "input-required"})


@when('the job of "{n:Name}" runs')
def job_of_runs(context, n):
    w = context.world
    av.require(w, "10.10")
    av.member(w, n, C1)
    note(w, node=n)
    ag.run(w)


@when('the job of "{n:Name}" runs, and "{n2:Name}" waits {k:d} seconds on its conversations')
def job_of_runs_waiting(context, n, n2, k):
    the("node", n2, n)
    w = context.world
    av.require(w, "10.10")
    av.member(w, n, C1)
    ag.waiting(w, n, k)
    note(w, node=n)
    ag.run(w)


@then('the job\'s log holds no "{a:Name}" and no "{b:Name}" record of that attempt')
def no_records_of_attempt(context, a, b):
    w = context.world
    n = noted(w, "node")
    attempt, _, _ = xt.failed_attempt(w, n)
    log = ag.log_of(w, ag.job_name_of(w, n))
    found = [(k, r["body"]) for k in (a, b) for r in log.kind(k) if r["body"].get("attempt") == attempt]
    assert not found, f"the log holds, of the attempt {attempt} of {n}: {found!r}"


@then('the agora received one "{one:Name}" and no "{none:Name}"')
def received_one_and_no(context, one, none):
    w = context.world
    a, b = av.received(w, method=one), av.received(w, method=none)
    assert len(a) == 1 and not b, (
        f"the test agora received {len(a)} {one} and {len(b)} {none} of drome's participant; in all "
        f"{av.summary(av.received(w))[-12:]}")


# --- BS-810: a member's wait is the agora's


@when('"{n:Name}" waits {k:d} seconds on its conversations, and a participant of the test agora that is not '
      'drome posts "{x:Name}" to "{c:Name}" {d:d} seconds later')
def waits_and_outside_posts(context, n, k, x, c, d):
    w = context.world
    svc = av.on_test_agora(w, c)
    av.member(w, n, c)
    ag.waiting(w, n, k)
    s = ag.state(w)
    ag.script(w)
    ag.submit_jobs(w, [j for j in s["jobs"] if s["jobs"][j]["job"] is None])
    sent = ag.wait_for(w, f"the call of {ag.WAIT} by {n} sent", lambda: ag.sent_wait(w, n), ag.POSTED_WAIT)
    left = sent["doneAt"] + d - time.time()
    if left > 0:
        time.sleep(left)
    av.posted(svc, av.ANA, c, x)
    ag.ended(w, ag.all_nodes(w))


@then('the wait of "{n:Name}" returned {p:d} post within {k:d} seconds')
def wait_returned_within(context, n, p, k):
    w = context.world
    found = ag.waits(w, n)
    if not found or found[0]["after"] is None:
        raise AssertionError(f"no request of {n} carries the result of its call of {ag.WAIT}; "
                             f"{av.node_story(w, n)}")
    x = found[0]
    problems = []
    if x["result"] != {"posts": p}:
        problems.append(f"it returned {x['result']!r}, not {{\"posts\": {p}}}")
    if x["took"] is None or x["took"] > k:
        problems.append(f"it returned after {x['took']} s, not within {k} s")
    av.no_problems(f"the wait of {n}", problems)


# --- BS-811: the owner reaches a conversation through drome


@when('the owner joins "{c:Name}" and posts "{x:Name}" to it through the CLI')
def owner_joins_and_posts(context, c, x):
    """`m1`, the member of the area's preamble, is held before its second request meanwhile."""
    w = context.world
    av.on_test_agora(w, c)
    av.member(w, "m1", c)
    av.held_before_second(w, ["m1"])

    def act():
        jn.ok(w, jn.join(w, c, jn.CLI)["got"], f"the join of the owner to {c}")
        jn.posted(w, jn.OWNER, c, x, jn.CLI)
    av.run_around(w, act)


@then('the test agora received a "{tool:Name}" of drome\'s participant with "as" "{as_:Name}"')
def received_post_as(context, tool, as_):
    w = context.world
    got = av.received(w, tool=tool)
    found = [e for e in got if (e.get("arguments") or {}).get("as") == as_]
    assert found, (f"the test agora received, of drome's participant, {tool} with the `as` "
                   f"{[(e.get('arguments') or {}).get('as') for e in got]}, none {as_!r}")


@then('the next request of "{n:Name}" carries "{line:Name}"')
def next_carries_line(context, n, line):
    w = context.world
    av.no_problems(f"the next request of {n}", av.carries_problems(av.second_request(w, n), [line]))


# --- BS-812: erasure reaches the agora


@given('"{c:Name}" is private to the principal "{p:Name}", and "{n:Name}" posted two messages to it')
def private_with_two(context, c, p, n):
    w = context.world
    av.on_test_agora(w, c, labels=ag.private_to(p))
    texts = [f"first {w.marker('erase-1')}", f"second {w.marker('erase-2')}"]
    av.member(w, n, c, [ag.post(c, t) for t in texts])
    ag.run(w)
    ag.wait_posted(w, ag.job_name_of(w, n), 2, f"the two posts of {n} to {c} recorded")
    records = ag.posted(w, ag.job_name_of(w, n), c)
    note(w, erasing={"conversation": c, "texts": texts, "seqs": [r.get("seq") for r in records],
                     "messages": [r.get("message") for r in records]})


@when('the principal "{p:Name}" is erased')
def principal_erased(context, p):
    w = context.world
    note(w, erasure=w.api.erase(p))


@then('the test agora received two "{tool:Name}" calls, and a read of "{c:Name}" gives both numbers erased')
def received_two_erase(context, tool, c):
    w = context.world
    e = noted(w, "erasing")
    got = av.received(w, tool=tool)
    problems = []
    if len(got) != 2:
        problems.append(f"it received {len(got)} {tool} of drome's participant: {[x.get('arguments') for x in got]}")
    msgs = [m for m in av.test_agora(w).read(av.DROME, c) if m.get("seq") in e["seqs"]]
    for m in msgs:
        if m.get("erased") is not True or "text" in m:
            problems.append(f"the number {m.get('seq')} is given as {m!r}, not erased with no text")
    if len(msgs) != 2:
        problems.append(f"a read of {c} gives {len(msgs)} of the numbers {e['seqs']}")
    av.no_problems("the test agora", problems)


@then('drome\'s store holds neither message')
def store_holds_neither(context):
    w = context.world
    e = noted(w, "erasing")
    held = []
    for digest in e["messages"]:
        res = w.api.resolution(digest)
        if "data" in res:
            held.append(digest)
    assert not held and all(e["messages"]), (
        f"drome's store still gives the messages {held} of {e['messages']}")


# --- BS-813: a conversation on drome's own agora is numbered by that agora


@given('the Conversation "{c:Name}" names no endpoint, and "{a:Name}" and "{b:Name}" are agent nodes on the test '
       'model that join it')
def own_with_two(context, c, a, b):
    w = context.world
    av.on_own_agora(w, c)
    av.member(w, a, c)
    av.member(w, b, c)


@when('"{a:Name}" posts "{x:Name}" and "{y:Name}" to "{c:Name}", and "{b:Name}" makes its next request')
def posts_two_and_next(context, a, x, y, c, b):
    w = context.world
    av.require(w, "10.10")
    av.held_before_second(w, [b])
    av.gated_posts(w, a, c, [x, y])
    note(w, conversation=c, texts=[x, y])
    av.run_around(w, av.member_posts(w, a, 2))


@then('the "posted" records of "{a:Name}" hold the numbers {i:d} and {j:d}, as a read of drome\'s agora gives '
      'them')
def posted_hold_numbers(context, a, i, j):
    w = context.world
    c, texts = noted(w, "conversation"), noted(w, "texts")
    seqs = [r.get("seq") for r in ag.posted(w, ag.job_name_of(w, a), c)]
    read = [(m.get("seq"), m.get("text")) for m in ag.listed(w, c)]
    problems = []
    if seqs != [i, j]:
        problems.append(f"the posted records hold the numbers {seqs}, not {i} and {j}")
    if read != [(i, texts[0]), (j, texts[1])]:
        problems.append(f"messages({c}) gives {read}, not {texts[0]!r} as {i} and {texts[1]!r} as {j}")
    av.no_problems(f"the posts of {a}", problems)


@then('the request of "{b:Name}" carries both messages in that order')
def carries_both(context, b):
    w = context.world
    c, texts = noted(w, "conversation"), noted(w, "texts")
    entry = av.second_request(w, b)
    got = [x for _, x in av.carried(entry, c)]
    assert got == texts, (f"request {entry.get('n')} of {b} pushes {got} of {c}, not {texts}"
                          f"{ag.old_form(entry)}")


# --- area 10.11: a participant outside drome


@when('"{p:Name}" posts "{x:Name}" to "{c:Name}", "{q:Name}" posts "{y:Name}" to "{c2:Name}" as "{as_:Name}", and '
      '"{n:Name}" makes its next request')
def outside_two_post(context, p, x, c, q, y, c2, as_, n):
    w = context.world
    av.require(w, "10.11")
    svc = av.on_test_agora(w, c)
    av.member(w, n, c)
    av.held_before_second(w, [n])

    def act():
        av.posted(svc, p, c, x)
        av.posted(svc, q, c2, y, as_=as_)
    av.run_around(w, act)


@then('the request of "{n:Name}" carries "{a:Name}" and "{b:Name}"')
def request_carries_two(context, n, a, b):
    w = context.world
    av.no_problems(f"the next request of {n}", av.carries_problems(av.second_request(w, n), [a, b]))


@given('"{c:Name}" is labelled "{level:Name}", and the inputs of "{n:Name}" are "{level2:Name}"')
def labelled_and_inputs(context, c, level, n, level2):
    the("labels", (level, level2), ("internal", "public"))
    w = context.world
    av.require(w, "10.11")
    av.on_test_agora(w, c, labels=av.INTERNAL)
    entry = av.member(w, n, c)
    name = ag.dataset(w, ag.dataset_named(av.PUBLIC), av.PUBLIC)
    if name not in entry["inputs"]:
        entry["inputs"].append(name)


@when('"{p:Name}" posts "{x:Name}" to "{c:Name}", "{n:Name}" makes its next request, and "{n2:Name}" posts '
      '"{y:Name}" to "{c2:Name}"')
def outside_posts_member_answers(context, p, x, c, n, n2, y, c2):
    the("node", n2, n)
    w = context.world
    av.require(w, "10.11")
    svc = av.on_test_agora(w, c)
    av.member(w, n, c)
    av.held_before_second(w, [n], then=[ag.post(c2, y)])
    note(w, conversation=c, outside_text=x)
    av.run_around(w, lambda: av.posted(svc, p, c, x))


def same_labels(a, b):
    def norm(x):
        x = x if isinstance(x, dict) else {}
        conf = x.get("confidentiality") if isinstance(x.get("confidentiality"), dict) else {}
        return (conf.get("level"), str(conf.get("principal") or ""), sorted(x.get("use") or []), x.get("integrity"))
    return norm(a) == norm(b)


@then('the read of the message by the attempt of "{n:Name}" is recorded with the labels of "{c:Name}"')
def read_recorded_with_labels(context, n, c):
    w = context.world
    text = noted(w, "outside_text")
    records = ag.pushed_records(w, n)
    digests = [d for r in records for d in r.get("messages") or []
               if ag.message_artifact(w, d).get("text") == text]
    if not digests:
        raise AssertionError(f"no pushed record of {n} lists a message holding {text!r}: {records!r}; "
                             f"{av.node_story(w, n)}")
    want = ag.conversation_record(w, c).get("labels")
    log = ag.log_of(w, ag.job_name_of(w, n))
    ids = {a.get("attempt") for a in ag.attempts(w, n, log)}
    reads = [r["body"] for r in log.kind("read")
             if r["body"].get("attempt") in ids and r["body"].get("artifact") == digests[0]]
    problems = []
    if not reads:
        problems.append(f"the log holds no read of the message {digests[0]} by the attempt of {n}")
    for r in reads:
        if "labels" in r and not same_labels(r["labels"], want):
            problems.append(f"the read is recorded with the labels {r['labels']!r}, not those of {c}, {want!r}")
    got = w.api.labels(digests[0])
    if not same_labels(got, want):
        problems.append(f"the message read carries the labels {got!r}, not those of {c}, {want!r}")
    av.no_problems(f"the read of the message by {n}", problems)


@then('the post of "{n:Name}" is accepted')
def post_accepted(context, n):
    w = context.world
    c = noted(w, "conversation")
    _, _, result = ag.post_answer(w, n)
    ids = {a.get("attempt") for a in ag.attempts(w, n)}
    records = [r for r in ag.posted(w, ag.job_name_of(w, n), c) if r.get("attempt") in ids]
    assert records and isinstance(result, dict) and result.get("seq") == records[0].get("seq"), (
        f"drome answered the post of {n} {result!r}, and its job's log holds the posted records {records!r}")


# --- BS-816 and BS-817: a Conversation at an agora outside the owner's custody


@given('"{c:Name}" declares outside, and the owner approved it for the project')
def outside_approved(context, c):
    w = context.world
    av.require(w, "10.11")
    av.on_test_agora(w, c, outside=True)
    av.approve(w, c)
    note(w, conversation=c)


@given('"{c:Name}" declares outside, and the owner approved "{c2:Name}" for the project')
def outside_approved_named(context, c, c2):
    the("Conversation approved", c2, c)
    outside_approved(context, c)


@given('"{c:Name}" declares outside, and the owner has not approved "{c2:Name}" for the project')
def outside_not_approved(context, c, c2):
    the("Conversation", c2, c)
    w = context.world
    av.require(w, "10.11")
    av.on_test_agora(w, c, outside=True)
    note(w, conversation=c)


@given('a Conversation "{c:Name}" declares outside and names no endpoint')
def outside_no_endpoint(context, c):
    w = context.world
    av.require(w, "10.11")
    note(w, pending=c)


@when('the owner applies it')
def owner_applies_it(context):
    w = context.world
    av.apply_conversation(w, noted(w, "pending"), av.INTERNAL, outside=True)


@when('"{p:Name}" posts "{x:Name}", "{n:Name}" receives it and emits an output, and "{n2:Name}" reads that output')
def outside_post_read_on(context, p, x, n, n2):
    w = context.world
    c = noted(w, "conversation")
    svc = av.on_test_agora(w, c, outside=True)
    av.member(w, n, c)
    reader = ag.node(w, n2, JOB)
    if n not in reader["reads"]:
        reader["reads"].append(n)
    av.held_before_second(w, [n])
    av.run_around(w, lambda: av.posted(svc, p, c, x))


@then('the outputs of "{a:Name}" and "{b:Name}" carry "{use:Name}"')
def outputs_carry(context, a, b, use):
    w = context.world
    problems = []
    for n in (a, b):
        try:
            got = w.api.labels(ag.publication(w, n))
        except AssertionError as e:
            problems.append(f"{e}; {av.node_story(w, n)}")
            continue
        if use not in ((got or {}).get("use") or []):
            problems.append(f"the output of {n} carries the use restrictions {(got or {}).get('use')!r}")
    av.no_problems(f"the outputs, which must carry {use}", problems)


@when('a job whose node joins "{c:Name}" is applied')
def job_joining_applied(context, c):
    w = context.world
    av.require(w, "10.11")
    av.member(w, "m1", c)
    ag.script(w)
    ag.submit_one(w, JOB)


# --- BS-827: what drome sends a Conversation's agora goes where the Conversation declares


@given('"{n:Name}" posts "{x:Name}" to "{c:Name}" and then waits for a message of the others')
def posts_then_waits(context, n, x, c):
    """The run is the When's, area 1.11's capture step (test/steps/claude_code.py), which starts
    drome again under the capture before the Conversation is applied; this notes what it runs.
    Nobody else posts, so the wait ends with its seconds."""
    w = context.world
    av.require(w, "10.10")
    av.state(w)["captured run"] = {"node": n, "conversation": c,
                                   "steps": [ag.post(c, x), ag.wait_call(WAIT_SECONDS)]}
    post_text(w, n, x)


@then('every connection captured is a recorded call or goes to the endpoint "{c:Name}" names')
def captured_recorded_or_endpoint(context, c):
    from support import policies
    w = context.world
    cap = w.layers.get("capture")
    if cap is None:
        raise AssertionError("drome's connections were not captured")
    plan = av.state(w)["captured run"]
    the("Conversation", c, plan["conversation"])
    svc = av.test_agora(w)
    log = ag.log_of(w, ag.job_name_of(w, plan["node"]))
    problems = av.connection_problems(cap.entries(), policies.endpoints(w), policies.called(log),
                                      f"127.0.0.1:{svc.proxy.port}", av.own_agora_ports(w))
    av.no_problems("the connections drome made", problems)


@then('the test agora received a "{a:Name}" and a "{b:Name}" from drome')
def received_both(context, a, b):
    w = context.world
    counts = {t: len(av.received(w, tool=t)) for t in (a, b)}
    assert all(counts.values()), (
        f"the test agora received, of drome's participant, {counts}; in all {av.summary(av.received(w))[-12:]}")
