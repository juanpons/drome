# SPDX-License-Identifier: Apache-2.0
"""The owner in a conversation, and the owner and the session joining through MCP
(BEHAVIOUR-SPECS.md, 9.3 and 9.4; ARCHITECTURE.md, "drome's API, from area 9.3" and "from area
9.4"): the owner joins a conversation and leaves it, lets the session in, which leaves through the
MCP server; through the MCP server, the owner and the session join, leave and post, as the call's
`as` says, and the tools say whose word `as` `owner` needs; no one else joins; a post needs a
join; the owner's and the session's posts are read, and followed, on every surface. How each
surface is reached, and as whom, is in test/support/joins.py.

- **The Background** registers `c1` in `default`, by the owner (test/steps/agora.py), and, in
  area 9.3, the test model `m1` (test/steps/jobs.py).
- **A Given's join or leave** is made through the API when the step names no surface, and
  through the one it names otherwise; drome must make it. A When's is kept, whatever drome
  answers, for the Then to judge.
- **The members' side** — the jobs, what their requests carry, the agora line, a wait woken by
  the owner — is in test/steps/agora.py; BS-416's answer through the CLI in
  test/steps/questions.py.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import context as ctx  # noqa: E402
from support import joins as jn  # noqa: E402
from support import types  # noqa: E402,F401


def owner_only(who):
    if who != jn.OWNER:
        raise AssertionError(f"the step is about {jn.OWNER}, not {who}")


def no_problems(problems, what):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- the joins a Given makes


@given('no one has joined "{c:Name}"')
def no_one_joined(context, c):
    """Nothing is asked: the conversation was registered by the Background, and no one joined it."""


@given('"{who:Name}" has joined "{c:Name}"')
def has_joined(context, who, c):
    owner_only(who)
    jn.joined_by_owner(context.world, c)


@given('only "{who:Name}" has joined "{c:Name}"')
def only_has_joined(context, who, c):
    has_joined(context, who, c)


@given('"{who:Name}" has joined "{c:Name}" and then left it')
def joined_then_left(context, who, c):
    owner_only(who)
    jn.joined_by_owner(context.world, c)
    jn.left_by_owner(context.world, c)


@given('"{who:Name}" has joined "{c:Name}" and let the session into "{c2:Name}"')
def joined_and_let_in(context, who, c, c2):
    owner_only(who)
    if c2 != c:
        raise AssertionError(f"{who} joins {c} and lets the session into {c2}")
    jn.joined_by_owner(context.world, c)
    jn.joined_by_owner(context.world, c, session=True)


@given('"{who:Name}" has joined "{c:Name}" through the MCP server as the owner')
def has_joined_mcp_as_owner(context, who, c):
    w = context.world
    owner_only(who)
    jn.ok(w, jn.join(w, c, jn.MCP, as_=jn.OWNER)["got"],
          f"the join of the owner to {c} through the MCP server as the owner")


@given('only the session has joined "{c:Name}"')
def only_session_joined(context, c):
    """The owner lets the session in through the CLI, and has not joined ("For the test session",
    area 9.4)."""
    w = context.world
    jn.ok(w, jn.join(w, c, jn.CLI, session=True)["got"], f"the owner letting the session into {c}")


@given('"{who:Name}" has joined "{c:Name}", and "{c2:Name}" holds one message')
def joined_one_message(context, who, c, c2):
    """The owner joins, and posts one message through the API; its `seq` is what "after it" reads
    after."""
    w = context.world
    owner_only(who)
    if c2 != c:
        raise AssertionError(f"{who} joins {c}, and {c2} is to hold the message")
    jn.joined_by_owner(w, c)
    jn.posted(w, jn.OWNER, c, jn.text(w, "M-415"), jn.API)
    msgs = jn.messages_held(w, c)
    if len(msgs) != 1:
        raise AssertionError(f"{c} holds {len(msgs)} messages once the owner posted one: {msgs!r}")
    jn.state(w)["after"] = msgs[0].get("seq")


# --- BS-404, BS-405: joining and leaving


@when('"{who:Name}" joins "{c:Name}" through the CLI, and then through the API')
def joins_cli_then_api(context, who, c):
    w = context.world
    owner_only(who)
    jn.join(w, c, jn.CLI)
    jn.join(w, c, jn.API)


@when('"{who:Name}" leaves "{c:Name}" through the CLI')
def leaves_cli(context, who, c):
    owner_only(who)
    jn.leave(context.world, c, jn.CLI)


@when('"{who:Name}" lets the session into "{c:Name}" through the CLI')
def lets_session_in_cli(context, who, c):
    owner_only(who)
    jn.join(context.world, c, jn.CLI, session=True)


@when('the session leaves "{c:Name}" through the MCP server')
def session_leaves_mcp(context, c):
    jn.leave(context.world, c, jn.MCP)


@when('the session joins "{c:Name}" through the MCP server')
def session_joins_mcp(context, c):
    jn.join(context.world, c, jn.MCP)


@when('"{who:Name}" joins "{c:Name}" through the MCP server as the owner')
def owner_joins_mcp(context, who, c):
    owner_only(who)
    jn.join(context.world, c, jn.MCP, as_=jn.OWNER)


@when('"{who:Name}" leaves "{c:Name}" through the MCP server as the owner')
def owner_leaves_mcp(context, who, c):
    owner_only(who)
    jn.leave(context.world, c, jn.MCP, as_=jn.OWNER)


def joined_as(w, c, who):
    return [e for e in jn.joined(w, c) if isinstance(e, dict) and e.get("as") == who]


@then('"{c:Name}" lists "{who:Name}" as joined, once')
def lists_joined_once(context, c, who):
    w = context.world
    got = joined_as(w, c, who)
    assert len(got) == 1, (f"{c} lists {who} as joined {len(got)} times: joined is "
                           f"{jn.joined(w, c)!r}{jn.asked_lately(w)}")


@then('"{c:Name}" lists "{who:Name}" as joined')
def lists_joined(context, c, who):
    """As joined, once: one join of `who` was asked."""
    lists_joined_once(context, c, who)


@then('"{c:Name}" lists "{a:Name}" and "{b:Name}" as joined')
def lists_two_joined(context, c, a, b):
    """`joined` holds exactly those two, each once ("For the test session", area 9.4)."""
    w = context.world
    got = jn.joined(w, c)
    names = sorted(e.get("as") if isinstance(e, dict) else e for e in got)
    assert names == sorted([a, b]), (f"{jn.not_built(w, '9.4')}{c} lists {got!r} as joined, not {a} "
                                     f"and {b}{jn.asked_lately(w)}")


@then('"{c:Name}" lists no one as joined')
def lists_no_one(context, c):
    w = context.world
    got = jn.joined(w, c)
    assert got == [], f"{c} lists {got!r} as joined{jn.asked_lately(w)}"


def entry_problems(e, who, action, surface):
    problems = []
    if e.get("as") != who or e.get("action") != action:
        problems.append(f"it is {e.get('as')!r} {e.get('action')!r}, not {who} {action}")
    if e.get("surface") != jn.MARKS[surface]:
        problems.append(f"its surface is {e.get('surface')!r}, not {jn.MARKS[surface]!r}")
    if not e.get("at"):
        problems.append("it gives no time")
    return problems


def joined_once_through(w, c, who, surface):
    found = [e for e in jn.joins(w, c) if e.get("as") == who and e.get("action") == "join"]
    assert len(found) == 1, (f"the joins of {c} record {len(found)} joins of {who}, not one: "
                             f"{jn.joins(w, c)!r}{jn.asked_lately(w)}")
    no_problems(entry_problems(found[0], who, "join", surface), f"the join of {who} {found[0]!r}")


@then('the joins of "{c:Name}" record "{who:Name}" joining once, through the CLI, with the time')
def joins_record_joining_once(context, c, who):
    joined_once_through(context.world, c, who, jn.CLI)


@then('the joins of "{c:Name}" record "{who:Name}" joining, through the CLI, with the time')
def joins_record_joining(context, c, who):
    joined_once_through(context.world, c, who, jn.CLI)


@then('the joins of "{c:Name}" record "{who:Name}" joining, through the MCP server, with the time')
def joins_record_joining_mcp(context, c, who):
    joined_once_through(context.world, c, who, jn.MCP)


def whole_joins_problems(got, expected, surface):
    """`got`, the joins compared as a whole with `expected`, [(as, action)] in order, each through
    `surface` and with its time."""
    if len(got) != len(expected):
        return [f"they hold {len(got)} entries, not {len(expected)}"]
    problems = []
    for i, (e, (who, action)) in enumerate(zip(got, expected), 1):
        problems += [f"entry {i} {e!r}: {p}" for p in entry_problems(e, who, action, surface)]
    return problems


@then('the joins of "{c:Name}" record "{a:Name}" joining, "{b:Name}" joining, "{d:Name}" leaving and '
      '"{e:Name}" leaving, each through the MCP server, and nothing else')
def joins_record_four_mcp(context, c, a, b, d, e):
    """Compared as a whole ("For the test session", area 9.4), in the order they were made."""
    w = context.world
    got = jn.joins(w, c)
    expected = [(a, "join"), (b, "join"), (d, "leave"), (e, "leave")]
    no_problems(whole_joins_problems(got, expected, jn.MCP),
                f"{jn.not_built(w, '9.4')}the joins of {c}, {got!r}")


@then('the joins of "{c:Name}" record "{who:Name}" leaving, through the CLI, with the time, and nothing '
      'else after the first join')
def joins_record_leaving(context, c, who):
    """Compared as a whole ("For the test session"): the first join, through the CLI, then the
    leave, and nothing else."""
    w = context.world
    got = jn.joins(w, c)
    if len(got) != 2:
        raise AssertionError(f"the joins of {c} hold {len(got)} entries, not the first join and the "
                             f"leave: {got!r}")
    problems = [f"the first entry {got[0]!r}: {p}" for p in entry_problems(got[0], who, "join", jn.CLI)]
    problems += [f"the second entry {got[1]!r}: {p}" for p in entry_problems(got[1], who, "leave", jn.CLI)]
    no_problems(problems, f"the joins of {c}")


# --- BS-406, BS-421: the MCP server's tools (area 9.4)


@when('an MCP client starts "drome mcp" and lists its tools')
def mcp_lists_tools(context):
    """Keeps each tool's definition, for its `inputSchema` and its `description`."""
    w = context.world
    jn.state(w)["tools"] = jn.mcp_tools(w)


def listed_tools(w):
    tools = jn.state(w).get("tools")
    if tools is None:
        raise AssertionError("the scenario listed no tools of the MCP server")
    return tools


def takes(tool, arg):
    """Whether the tool's `inputSchema` has the property `arg`."""
    props = ((tool or {}).get("inputSchema") or {}).get("properties")
    return isinstance(props, dict) and arg in props


@then('the tools include "{a:Name}", "{b:Name}", "{c:Name}" and "{d:Name}", and "{e:Name}", "{f:Name}" '
      'and "{g:Name}" each take "{arg:Name}"')
def tools_include_and_take(context, a, b, c, d, e, f, g, arg):
    w = context.world
    tools = listed_tools(w)
    missing = [t for t in (a, b, c, d) if t not in tools]
    problems = [f"it offers no {', '.join(missing)}"] if missing else []
    problems += [f"{t} takes no {arg}: its inputSchema is {tools[t].get('inputSchema')!r}"
                 for t in (e, f, g) if t in tools and not takes(tools[t], arg)]
    no_problems(problems, f"{jn.not_built(w, '9.4')}the MCP server offers {sorted(tools)}")


def description_problems(tools, names, sentence):
    """Each tool's `description` contains `sentence`, byte for byte."""
    problems = []
    for t in names:
        if t not in tools:
            problems.append(f"it offers no {t}")
            continue
        d = tools[t].get("description")
        if not isinstance(d, str) or sentence not in d:
            problems.append(f"the description of {t}, {d!r}, does not hold it")
    return problems


@then('the descriptions of "{a:Name}", "{b:Name}" and "{c:Name}" each hold the sentence "{s:Name}"')
def descriptions_hold(context, a, b, c, s):
    w = context.world
    no_problems(description_problems(listed_tools(w), (a, b, c), s),
                f"{jn.not_built(w, '9.4')}the sentence {s!r}")


@then('the description of "{t:Name}" holds the sentence "{s:Name}"')
def description_holds(context, t, s):
    w = context.world
    no_problems(description_problems(listed_tools(w), (t,), s),
                f"{jn.not_built(w, '9.4')}the sentence {s!r}")


# --- BS-407, BS-418: who may join, and as whom


@when('the session asks to join "{c:Name}" through the MCP server as "{as_:Name}"')
def session_asks_join_as(context, c, as_):
    jn.join(context.world, c, jn.MCP, as_=as_)


@when('the session asks to leave "{c:Name}" through the MCP server as "{as_:Name}"')
def session_asks_leave_as(context, c, as_):
    jn.leave(context.world, c, jn.MCP, as_=as_)


@when('"{who:Name}" asks to join "{c:Name}" for themself')
def member_asks_join(context, who, c):
    if who != jn.MEMBER:
        raise AssertionError(f"the step is about {jn.MEMBER}, not {who}")
    jn.member_join(context.world, c)


@when('"{who:Name}" asks to join "{c:Name}" for the session')
def member_asks_join_session(context, who, c):
    if who != jn.MEMBER:
        raise AssertionError(f"the step is about {jn.MEMBER}, not {who}")
    jn.member_join(context.world, c, session=True)


def refused(w, kind, code):
    a = jn.last(w, kind)
    got = a["got"]
    area = jn.area_of(kind, a.get("as_")) if a["surface"] == jn.MCP else "9.3"
    assert jn.refused_with(got, code), (
        f"{jn.not_built(w, area)}the {kind} asked by {a['who']} through {a['surface']} was answered "
        f"{'as a refusal' if got['refused'] else 'as a success'} {got.get('status') or ''} "
        f"{got['answer']!r}; the scenario expects it refused {code}")


@then('the join is refused "{code:Name}"')
def join_refused(context, code):
    refused(context.world, "join", code)


@then('the leave is refused "{code:Name}"')
def leave_refused(context, code):
    refused(context.world, "leave", code)


# --- BS-408, BS-414: posts refused


@when('"{who:Name}" posts a message holding marker "{m:Name}" to "{c:Name}" through the CLI')
def owner_posts_cli(context, who, m, c):
    w = context.world
    owner_only(who)
    jn.post(w, jn.OWNER, c, jn.text(w, m), jn.CLI)


@when('"{who:Name}" posts a message holding marker "{m:Name}" to "{c:Name}" through the API')
def owner_posts_api(context, who, m, c):
    w = context.world
    owner_only(who)
    jn.post(w, jn.OWNER, c, jn.text(w, m), jn.API)


@when('the session posts a message holding marker "{m:Name}" to "{c:Name}" through the MCP server')
def session_posts_mcp(context, m, c):
    w = context.world
    jn.post(w, jn.SESSION, c, jn.text(w, m), jn.MCP)


@when('"{who:Name}" posts a message holding marker "{m:Name}" to "{c:Name}" through the MCP server as the '
      'owner')
def owner_posts_mcp(context, who, m, c):
    w = context.world
    owner_only(who)
    jn.post(w, jn.OWNER, c, jn.text(w, m), jn.MCP, as_=jn.OWNER)


@when('"{who:Name}" posts a message holding marker "{m:Name}" to "{c:Name}" through the MCP server as '
      '"{as_:Name}"')
def owner_posts_mcp_as(context, who, m, c, as_):
    w = context.world
    owner_only(who)
    jn.post(w, jn.OWNER, c, jn.text(w, m), jn.MCP, as_=as_)


@when('"{who:Name}" posts a message of {size:d} bytes to "{c:Name}" through the CLI')
def owner_posts_long_cli(context, who, size, c):
    """The text, one argument of exactly `size` bytes, holds a marker of its own."""
    w = context.world
    owner_only(who)
    jn.post(w, jn.OWNER, c, ctx.filler(f"message {w.marker('M-long')} ", size), jn.CLI)


@then('the post is refused "{code:Name}"')
def post_refused(context, code):
    refused(context.world, "post", code)


@then('"{c:Name}" holds no message')
def holds_no_message(context, c):
    w = context.world
    got = jn.messages_held(w, c)
    assert got == [], f"{c} holds {got!r}"


# --- BS-409: who posted, as read through the API


def from_problems(w, msgs, marker, who, surface):
    found = jn.holding(w, msgs, marker)
    if len(found) != 1:
        return [f"{len(found)} messages hold {marker}, not one"]
    frm = found[0].get("from") if isinstance(found[0].get("from"), dict) else {}
    problems = []
    if frm.get("as") != who:
        problems.append(f"the message holding {marker} names as its poster {frm!r}, not as {who!r}")
    if frm.get("surface") != jn.MARKS[surface]:
        problems.append(f"the message holding {marker} names the surface {frm.get('surface')!r}, not "
                        f"{jn.MARKS[surface]!r}")
    return problems


@then('the messages of "{c:Name}", read through the API, name the message holding "{m1:Name}" as posted '
      'by "{who:Name}" through the CLI, and the one holding "{m2:Name}" by the session through the MCP '
      'server')
def messages_name_posters(context, c, m1, who, m2):
    w = context.world
    owner_only(who)
    msgs = jn.messages_held(w, c)
    problems = from_problems(w, msgs, m1, jn.OWNER, jn.CLI) + from_problems(w, msgs, m2, jn.SESSION, jn.MCP)
    no_problems(problems, f"{jn.not_built(w)}the messages of {c}, {msgs!r}")


@then('the messages of "{c:Name}", read through the API, name the message holding "{m:Name}" as posted '
      'by "{who:Name}" through the MCP server')
def messages_name_owner_mcp(context, c, m, who):
    """The message's `from`, `as` `owner` and `surface` `mcp` ("For the test session", area 9.4)."""
    w = context.world
    owner_only(who)
    msgs = jn.messages_held(w, c)
    no_problems(from_problems(w, msgs, m, jn.OWNER, jn.MCP),
                f"{jn.not_built(w, '9.4')}the messages of {c}, {msgs!r}")


# --- BS-415: a conversation followed on every surface


def follow(w, c, surface, after, seconds, post_marker=None):
    """A reader's held read through `surface`; with `post_marker`, the owner posts it through the
    API once the read has had READ_GRACE seconds to reach drome."""
    if after is None:
        raise AssertionError(f"no message of {c} gives a seq to read after")
    reader = jn.Reader(w, surface, c, after, seconds).start()
    post = None
    if post_marker:
        time.sleep(jn.READ_GRACE)
        post = jn.posted(w, jn.OWNER, c, jn.text(w, post_marker), jn.API)
    reader.outcome(seconds + 90)
    jn.state(w)["reads"].append({"reader": reader, "post": post, "surface": surface,
                                 "marker": post_marker})
    return reader


def surface_named(words):
    if words not in (jn.CLI, jn.MCP):
        raise AssertionError(f"a reader follows through the CLI or the MCP server, not {words}")
    return words


@when('a reader waits for the messages of "{c:Name}" after it through {surface} with {n:d} seconds, '
      'and "{who:Name}" posts a message holding marker "{m:Name}" to "{c2:Name}" through the API')
def reader_waits_owner_posts(context, c, surface, n, who, m, c2):
    w = context.world
    owner_only(who)
    if c2 != c:
        raise AssertionError(f"the reader follows {c}, and the post is to {c2}")
    follow(w, c, surface_named(surface), jn.state(w).get("after"), n, post_marker=m)


@when('a reader waits for the messages of "{c:Name}" after that message through {surface} with {n:d} '
      'seconds, and nobody posts')
def reader_waits_nobody(context, c, surface, n):
    """After the message the last read answered with, the one the owner posted."""
    w = context.world
    reads = jn.state(w)["reads"]
    if not reads or not reads[-1]["post"]:
        raise AssertionError("no message was posted while a reader waited, before this step")
    msgs = jn.read_messages(reads[-1]["reader"].got, w, reads[-1]["surface"])
    held = jn.holding(w, msgs, reads[-1]["marker"]) or jn.holding(w, jn.messages_held(w, c),
                                                                   reads[-1]["marker"])
    if not held:
        raise AssertionError(f"no message of {c} holds {reads[-1]['marker']}, to read after")
    follow(w, c, surface_named(surface), held[0].get("seq"), n)


def the_read(w):
    reads = jn.state(w)["reads"]
    if not reads:
        raise AssertionError("no reader waited before this step")
    return reads[-1]


@then('the read answers within {n:d} seconds of the post, with the message holding "{m:Name}" alone')
def read_answers_within(context, n, m):
    w = context.world
    r = the_read(w)
    reader, post = r["reader"], r["post"]
    msgs = jn.read_messages(reader.got, w, r["surface"])
    problems = []
    took = reader.ended - post["mono"]   # both on the monotonic clock of this process
    if took < 0:
        problems.append(f"it answered {-took:.2f} s before the post was asked")
    elif took > n:
        problems.append(f"it answered {took:.2f} s after the post, not within {n} s")
    if len(msgs) != 1 or not jn.holding(w, msgs, m):
        problems.append(f"it gave {[str(x.get('text'))[:80] for x in msgs]}, not the message holding "
                        f"{m} alone")
    no_problems(problems, f"the read through {r['surface']}")


@then('the read answers after at least {n:d} seconds, with no message')
def read_answers_after(context, n):
    w = context.world
    r = the_read(w)
    reader = r["reader"]
    msgs = jn.read_messages(reader.got, w, r["surface"])
    problems = []
    took = reader.ended - reader.started
    if took < n:
        problems.append(f"it answered after {took:.2f} s, not at least {n} s")
    if msgs:
        problems.append(f"it gave {msgs!r}")
    no_problems(problems, f"the read through {r['surface']}")
