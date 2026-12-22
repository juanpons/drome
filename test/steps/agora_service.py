# SPDX-License-Identifier: Apache-2.0
"""Area 10.9's steps: the agora, a service of its own (BEHAVIOUR-SPECS.md, 10.9; FS-814 to FS-822;
ARCHITECTURE.md, "The service (area 10.9)").

"The agora" is `agora serve` started by the test, with no drome: `root`, an admin, `ana` and `ben`,
plain, and `d1`, which vouches, each calling its tools with the test's MCP client and its own
token; `c1` is a conversation `root` created and the three joined (support/agoras.py). A refusal
is an error result whose text begins with its word; a number is `structuredContent.seq`.
"""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import agoras as av  # noqa: E402
from support import types  # noqa: E402,F401


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


# --- BS-796: the tool specification, and what it holds


@given('"{who:Name}" posted "{text:Name}" to "{c:Name}"')
def had_posted(context, who, text, c):
    w = context.world
    av.posted(av.the_agora(w), who, c, text)


@when('"drome tool check" is run on the agora, and then the agora is stopped and started on the same state '
      'directory')
def check_then_restart(context):
    w = context.world
    svc = av.the_agora(w)
    av.keep(w, "check", av.run_check(w, svc))
    svc.stop()
    svc.start()


@then('the check wrote no "fail" and exited 0')
def check_passed(context):
    got = av.kept(context.world, "check")
    failed = [line for line in got["out"].splitlines() if " fail" in f" {line} ".replace("\t", " ")
              and line.strip().startswith("T-")]
    problems = [f"it wrote {failed}"] if failed else []
    if got["status"] != 0:
        problems.append(f"it exited {got['status']}")
    if not any(line.strip().startswith("T-") for line in got["out"].splitlines()):
        problems.append("it wrote no line for any rule")
    av.no_problems(f"`drome {' '.join(got['args'])}`, which wrote {got['out'][-900:]!r} "
                   f"({got['err'].strip()[-300:]!r})", problems)


@then('"{who:Name}" reads "{text:Name}" from "{c:Name}" with the number {n:d}')
def reads_with_number(context, who, text, c, n):
    w = context.world
    got = av.the_agora(w).read(who, c)
    found = [m for m in got if m.get("text") == text]
    assert found and found[0].get("seq") == n, (
        f"{who} reads {got!r} from {c}, not {text!r} with the number {n}")


# --- BS-797: a participant is who its token names


def members_with(context, c, token):
    w = context.world
    svc = av.the_agora(w)
    av.keep(w, "call", svc.caller(token=token).tool("members", {"conversation": c}))


@when('"members" of "{c:Name}" is called with the token of "{who:Name}"')
def members_as(context, c, who):
    members_with(context, c, av.the_agora(context.world).tokens[who])


@when('"members" of "{c:Name}" is called with no token')
def members_no_token(context, c):
    members_with(context, c, None)


@when('"members" of "{c:Name}" is called with the token "{token:Name}"')
def members_token(context, c, token):
    members_with(context, c, token)


@then('it is answered')
def it_is_answered(context):
    got = av.kept(context.world, "call")
    av.good(got, "the call")
    assert isinstance(got["structured"].get("members"), list), (
        f"the call was answered {av.said(got)}, not {{\"members\": [...]}}")


@then('it is answered with the status {n:d}')
def answered_status(context, n):
    got = av.kept(context.world, "call")
    assert got["status"] == n, f"the call was answered {av.said(got)}, not the HTTP status {n}"


# --- BS-798: created by an admin, joined before it is posted to


@given('"{who:Name}" created "{c:Name}", which nobody has joined')
def created_unjoined(context, who, c):
    w = context.world
    av.good(av.the_agora(w).call(who, "create", {"name": c}), f"the create of {c} by {who}")


@when('"{who:Name}" posts "{a:Name}" to "{c:Name}", joins "{c2:Name}" twice, posts "{b:Name}" to "{c3:Name}", '
      'reads "{c9:Name}" and creates "{c4:Name}"')
def posts_joins_reads_creates(context, who, a, c, c2, b, c3, c9, c4):
    the("conversation joined and posted to", (c2, c3), (c, c))
    w = context.world
    svc = av.the_agora(w)
    av.keep(w, "first post", av.post(svc, who, c, a))
    av.keep(w, "joins", [svc.call(who, "join", {"conversation": c}) for _ in range(2)])
    av.keep(w, "second post", av.post(svc, who, c, b))
    av.keep(w, "read", svc.call(who, "messages", {"conversation": c9, "after": 0}))
    av.keep(w, "create", svc.call(who, "create", {"name": c4}))


@then('the first post was refused "{code:Name}"')
def first_post_refused(context, code):
    av.no_problems("the first post", av.refused_problems(av.kept(context.world, "first post"), code))


@then('the second post was refused "{code:Name}"')
def second_post_refused(context, code):
    av.no_problems("the second post", av.refused_problems(av.kept(context.world, "second post"), code))


@then('"members" of "{c:Name}" lists "{who:Name}" once')
def members_lists_once(context, c, who):
    w = context.world
    for i, got in enumerate(av.kept(w, "joins"), 1):
        av.good(got, f"join {i} of {c} by {who}")
    got = av.the_agora(w).members(av.ROOT, c)
    assert got.count(who) == 1, f"members of {c} lists {got!r}, not {who} once"


@then('the second post was numbered {n:d}')
def second_post_numbered(context, n):
    av.no_problems("the second post", av.numbered_problems(av.kept(context.world, "second post"), n))


@then('the second was numbered {n:d}')
def second_numbered(context, n):
    av.no_problems("the second post", av.numbered_problems(av.kept(context.world, "second post"), n))


@then('the read of "{c:Name}" was refused "{code:Name}", and the create "{code2:Name}"')
def read_and_create_refused(context, c, code, code2):
    w = context.world
    av.no_problems(f"the read of {c}", av.refused_problems(av.kept(w, "read"), code))
    av.no_problems("the create", av.refused_problems(av.kept(w, "create"), code2))


# --- BS-799: numbered in the order posted, each once


@when('"{a:Name}" and "{b:Name}" each post {n:d} messages to "{c:Name}" at once, and "{a2:Name}" sends one of '
      'hers twice with one idempotency key')
def post_at_once(context, a, b, n, c, a2):
    the("participant who sends one twice", a2, a)
    w = context.world
    svc = av.the_agora(w)
    nonce = w.marker("at-once")
    jobs, who_of = [], []
    for who in (a, b):
        for i in range(n):
            key = f"{nonce}-{who}-{i}"
            jobs.append(lambda who=who, i=i, key=key: av.post(svc, who, c, f"{who} {i} {nonce}", key=key))
            who_of.append((who, i))
    # The one sent twice: a's first, again, with the same key and the same text.
    jobs.append(jobs[0])
    who_of.append((a, 0))
    got = av.at_once(jobs)
    av.keep(w, "at once", {"conversation": c, "answers": list(zip(who_of, got)), "count": 2 * n,
                           "twice": (got[0], got[-1])})


@then('"{c:Name}" holds {n:d} messages numbered 1 to {m:d}, none repeated')
def holds_numbered(context, c, n, m):
    w = context.world
    run = av.kept(w, "at once")
    bad = [(who, i, x if isinstance(x, Exception) else av.said(x)) for (who, i), x in run["answers"]
           if isinstance(x, Exception) or x["result"] is None or x["result"].get("isError")]
    assert not bad, f"{len(bad)} of the posts were not taken: {bad[:3]}"
    got = av.the_agora(w).read(av.ANA, c)
    seqs = [x.get("seq") for x in got]
    problems = []
    if seqs != list(range(1, m + 1)) or len(got) != n:
        problems.append(f"it holds {len(got)} messages numbered {seqs[:8]}…{seqs[-4:]}, not 1 to {m} in order")
    texts = [x.get("text") for x in got]
    if len(set(texts)) != len(texts):
        problems.append("a message is repeated")
    answered = sorted(x["structured"].get("seq") for _, x in run["answers"][:run["count"]])
    if answered != list(range(1, m + 1)):
        problems.append(f"the posts were answered the numbers {answered[:8]}…, not each of 1 to {m} once")
    av.no_problems(f"the messages of {c}", problems)


@then('the post sent twice answered the same number both times')
def twice_same_number(context):
    first, again = av.kept(context.world, "at once")["twice"]
    for x in (first, again):
        if isinstance(x, Exception):
            raise AssertionError(f"a post of the two failed: {x!r}")
    a, b = first["structured"].get("seq"), again["structured"].get("seq")
    assert isinstance(a, int) and a == b, (
        f"the post sent twice with one key was answered {av.said(first)} and {av.said(again)}")


# --- BS-800: what was posted after a number


@given('"{a:Name}" posted "{x:Name}" and "{y:Name}" to "{c:Name}", and "{b:Name}" posted "{z:Name}"')
def two_posted(context, a, x, y, c, b, z):
    w = context.world
    svc = av.the_agora(w)
    av.posted(svc, a, c, x)
    av.posted(svc, a, c, y)
    av.posted(svc, b, c, z)
    av.keep(w, "texts", {2: y, 3: z})


@when('"{who:Name}" reads "{c:Name}" after {n:d}')
def reads_after(context, who, c, n):
    w = context.world
    av.keep(w, "read", av.the_agora(w).call(who, "messages", {"conversation": c, "after": n}))


@then('he is given the numbers {a:d} and {b:d}, posted by "{p:Name}" and "{q:Name}", each with a time and '
      'its text')
def given_numbers(context, a, b, p, q):
    w = context.world
    got = av.good(av.kept(w, "read"), "the read")
    msgs = got["structured"].get("messages")
    assert isinstance(msgs, list), f"the read was answered {av.said(got)}, not {{\"messages\": [...]}}"
    texts = av.kept(w, "texts")
    problems = []
    if [m.get("seq") for m in msgs] != [a, b]:
        problems.append(f"it gives the numbers {[m.get('seq') for m in msgs]}, not {a} and {b}")
    for m, who in zip(msgs, (p, q)):
        if av.poster(m)[0] != who:
            problems.append(f"message {m.get('seq')} is posted by {m.get('from')!r}, not {who}")
        if not m.get("at"):
            problems.append(f"message {m.get('seq')} has no time: {m!r}")
        if m.get("text") != texts.get(m.get("seq")):
            problems.append(f"message {m.get('seq')} has the text {m.get('text')!r}, not "
                            f"{texts.get(m.get('seq'))!r}")
    av.no_problems("the read", problems)


# --- BS-801: a read waits for the next message


def waiting_read(context, who, c, wait, tasks, poster, text, delay):
    """The read, started at 0 seconds; the post, `delay` seconds later; a read that is a task is
    asked about at 3 seconds, and after the post until it has ended."""
    w = context.world
    svc = av.the_agora(w)
    last = max([m.get("seq") for m in svc.read(who, c)] or [0])
    out = {"tasks": tasks, "text": text, "delay": delay}
    began = time.monotonic()

    def read():
        out["first"] = svc.caller(who, timeout=120).tool(
            "messages", {"conversation": c, "after": last, "wait": wait}, tasks=tasks)
        out["answeredAt"] = time.monotonic() - began
    t = threading.Thread(target=read, daemon=True)
    t.start()
    if tasks:
        t.join(delay - 1.5)
        time.sleep(max(0.0, began + 3 - time.monotonic()))
        task_id = ((out.get("first") or {}).get("result") or {}).get("taskId")
        out["at3"] = svc.caller(who).task(task_id) if task_id else None
    time.sleep(max(0.0, began + delay - time.monotonic()))
    out["seq"] = av.posted(svc, poster, c, text)
    t.join(120)
    if tasks and out.get("at3") is not None:
        task_id = out["first"]["result"]["taskId"]
        deadline = time.monotonic() + 30
        while True:
            out["end"] = svc.caller(who).task(task_id)
            status = (out["end"]["result"] or {}).get("status")
            if status != "working" or time.monotonic() > deadline:
                break
            time.sleep(0.25)
    av.keep(w, "waiting read", out)


@when('"{who:Name}" reads "{c:Name}" after its last number with a wait of {wait:d} seconds, declaring tasks, '
      'and "{p:Name}" posts "{text:Name}" {delay:d} seconds later')
def waiting_read_tasks(context, who, c, wait, p, text, delay):
    waiting_read(context, who, c, wait, True, p, text, delay)


@when('"{who:Name}" reads "{c:Name}" after its last number with a wait of {wait:d} seconds, declaring no '
      'tasks, and "{p:Name}" posts "{text:Name}" {delay:d} seconds later')
def waiting_read_no_tasks(context, who, c, wait, p, text, delay):
    waiting_read(context, who, c, wait, False, p, text, delay)


@then('the read is a task, "{working:Name}" at {k:d} seconds and "{completed:Name}" with "{text:Name}" after '
      'the post')
def read_is_task(context, working, k, completed, text):
    out = av.kept(context.world, "waiting read")
    first = out.get("first")
    if first is None:
        raise AssertionError("the read was not answered")
    problems = []
    if (first["result"] or {}).get("resultType") != "task":
        problems.append(f"it was answered {av.said(first)}, not a task")
    else:
        at3 = out.get("at3")
        if ((at3 or {}).get("result") or {}).get("status") != working:
            problems.append(f"at {k} seconds tasks/get answered {av.said(at3) if at3 else None}, not {working}")
        end = (out.get("end") or {}).get("result") or {}
        result = end.get("result") if isinstance(end.get("result"), dict) else {}
        msgs = (result.get("structuredContent") or {}).get("messages") or []
        if end.get("status") != completed:
            problems.append(f"after the post it is {end.get('status')!r}, not {completed}: "
                            f"{av.said(out['end']) if out.get('end') else None}")
        elif [m.get("text") for m in msgs] != [text]:
            problems.append(f"it completed with the messages {msgs!r}, not the one holding {text!r}")
    av.no_problems("the read", problems)


@then('the read is answered at {k:d} seconds with no messages')
def read_answered_at(context, k):
    out = av.kept(context.world, "waiting read")
    first, took = out.get("first"), out.get("answeredAt")
    if first is None or took is None:
        raise AssertionError("the read was not answered")
    problems = []
    if first["result"] is None or first["result"].get("isError") or first["result"].get("resultType") == "task":
        problems.append(f"it was answered {av.said(first)}, not a result")
    elif first["structured"].get("messages") != []:
        problems.append(f"it gives {first['structured'].get('messages')!r}, not no messages")
    if not k - 0.5 <= took <= k + 1.0:
        problems.append(f"it was answered after {took:.2f} s, not at {k} s")
    if took >= out["delay"]:
        problems.append(f"it was answered after the post, made at {out['delay']} s")
    av.no_problems("the read", problems)


# --- BS-802: a message longer than its conversation takes


@given('"{who:Name}" created "{c:Name}" with {n:d} as its most bytes, and "{member:Name}" joined it')
def created_with_most(context, who, c, n, member):
    w = context.world
    svc = av.the_agora(w)
    av.good(svc.call(who, "create", {"name": c, "maxBytes": n}), f"the create of {c} by {who}")
    av.good(svc.call(member, "join", {"conversation": c}), f"the join of {c} by {member}")


@when('"{who:Name}" posts a text of {a:d} bytes to "{c:Name}", and then one of {b:d} bytes')
def posts_sizes(context, who, a, c, b):
    w = context.world
    svc = av.the_agora(w)
    av.keep(w, "first post", av.post(svc, who, c, "x" * a))
    av.keep(w, "second post", av.post(svc, who, c, "y" * b))


@then('the first post was refused "{code:Name}", naming {a:d} and {b:d}')
def first_refused_naming(context, code, a, b):
    got = av.kept(context.world, "first post")
    problems = av.refused_problems(got, code)
    import re
    numbers = re.findall(r"\d+", got["text"] + " " + str(got["structured"] or ""))
    problems += [f"it does not name {n}" for n in (a, b) if str(n) not in numbers]
    av.no_problems(f"the first post, answered {av.said(got)}", problems)


# --- BS-803: a participant that vouches


@when('"{d:Name}" posts "{x:Name}" to "{c:Name}" as "{as1:Name}", and "{who:Name}" posts "{y:Name}" to '
      '"{c2:Name}" as "{as2:Name}"')
def post_as(context, d, x, c, as1, who, y, c2, as2):
    w = context.world
    svc = av.the_agora(w)
    av.keep(w, "first post", av.post(svc, d, c, x, as_=as1))
    av.keep(w, "second post", av.post(svc, who, c2, y, as_=as2))
    av.keep(w, "as", {"conversation": c, "text": x})


@then('the first message\'s poster reads "{d:Name}" and "{as_:Name}"')
def first_poster_reads(context, d, as_):
    w = context.world
    first = av.good(av.kept(w, "first post"), "the first post")
    note = av.kept(w, "as")
    got = av.the_agora(w).read(av.ANA, note["conversation"])
    found = [m for m in got if m.get("seq") == first["structured"].get("seq")]
    assert found and av.poster(found[0]) == (d, as_), (
        f"the message {note['text']!r} is given as {found!r}, its poster not {d} and {as_!r}")


# --- BS-804: an admin erases a message


@given('"{who:Name}" posted "{x:Name}", "{y:Name}" and "{z:Name}" to "{c:Name}"')
def three_posted(context, who, x, y, z, c):
    w = context.world
    svc = av.the_agora(w)
    for text in (x, y, z):
        av.posted(svc, who, c, text)
    av.keep(w, "texts", {1: x, 2: y, 3: z})


@when('"{who:Name}" erases the message {n:d} of "{c:Name}"')
def erases(context, who, n, c):
    w = context.world
    av.keep(w, "erase", av.the_agora(w).call(who, "erase", {"conversation": c, "seq": n}))


@then('a read of "{c:Name}" from 0 gives the number {a:d}, the number {b:d} erased with no text, and the '
      'number {d:d}')
def read_gives_erased(context, c, a, b, d):
    w = context.world
    av.good(av.kept(w, "erase"), "the erase")
    texts = av.kept(w, "texts")
    got = av.the_agora(w).read(av.ANA, c)
    problems = []
    if [m.get("seq") for m in got] != [a, b, d]:
        problems.append(f"it gives the numbers {[m.get('seq') for m in got]}, not {a}, {b} and {d}")
    for m in got:
        if m.get("seq") == b:
            if m.get("erased") is not True or "text" in m:
                problems.append(f"the number {b} is given as {m!r}, not erased with no text")
        elif m.get("text") != texts.get(m.get("seq")) or m.get("erased"):
            problems.append(f"the number {m.get('seq')} is given as {m!r}, not {texts.get(m.get('seq'))!r}")
    av.no_problems(f"the read of {c}", problems)


@then('no file of the agora\'s state directory holds "{text:Name}"')
def no_file_holds(context, text):
    w = context.world
    svc = av.the_agora(w)
    svc.stop()   # what the service still had to write is written
    found = av.files_holding(svc.dir, text)
    assert not found, f"{found} of the agora's state directory hold {text!r}"
