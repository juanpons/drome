# SPDX-License-Identifier: Apache-2.0
"""The skill `drome-join-conversation` (BEHAVIOUR-SPECS.md, 5.32, BS-989 to BS-994; ARCHITECTURE.md,
"The skill `drome-join-conversation`, for batch join-skill"). BS-988 reads it with area 5.10's and
5.18's steps (client_skills.py); BS-994's clients read the instructions with BS-970's.

- **The skill is the one drome serves**, read through the API (support/skills.py, read_api). Until
  drome's build lists area 5.32, a step that needs the skill fails as not implemented.
- **"Names in backticks"** is a text between backticks that is the name and nothing more. **"In the
  MCP server's tool list"** and what a tool **"takes"** are `tools/list` of a `drome mcp` started as
  the owner, and the properties of the tool's `inputSchema`.
- **"The text under" a heading** runs to the next heading of the same or a higher level, and is read
  with each line break and the spaces around it as one space (support/skills.py, section and
  one_line); **"holds the words"** holds them, byte for byte, anywhere in it.
- **The session of BS-990** is one `drome mcp`, started as the owner and kept for the scenario: it
  applies the block's own text, filled in, as the tool's `manifests`, then calls `join` and `post`
  with `as` `session`, as the skill says, and the Then reads `messages` through it too. That the
  Conversation is absent before, and registered after, is read through the API.
- **"Signed "session""** is the message's `tag` (ARCHITECTURE.md, "A message's tag").
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import agora as ag  # noqa: E402
from support import skills as sk  # noqa: E402
from support import types  # noqa: E402,F401


def skill_md(w):
    """The SKILL.md of the skill the scenario read through the API, as text."""
    got = sk.state(w)["read"]
    if "api" not in got:
        raise AssertionError("the scenario read no client skill before this step")
    data = got["api"]["files"].get("SKILL.md")
    if data is None:
        raise AssertionError(f"{sk.not_built(w)}the entry of {got['name']} lists no SKILL.md: "
                             f"{sorted(got['api']['files'])}")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise AssertionError(f"SKILL.md of {got['name']} is not UTF-8: {e}") from None


def lines_under(w, heading):
    lines = sk.section(skill_md(w), heading)
    if lines is None:
        raise AssertionError(f"{sk.not_built(w)}SKILL.md has no heading \"{heading}\"")
    return lines


def text_under(w, heading):
    return sk.one_line("\n".join(lines_under(w, heading)))


# --- BS-989: only what this drome has


def not_ticked(w, names):
    found = sk.ticked(skill_md(w))
    return [n for n in names if n not in found]


@then('its "SKILL.md" names in backticks the tools "{a:Name}", "{b:Name}", "{c:Name}", "{d:Name}", "{e:Name}" '
      'and "{f:Name}", each in the MCP server\'s tool list')
def names_tools(context, a, b, c, d, e, f):
    w = context.world
    names = [a, b, c, d, e, f]
    missing = not_ticked(w, names)
    offered = sk.tool_names(w)
    absent = [n for n in names if n not in offered]
    problems = ([f"SKILL.md does not name {missing} in backticks"] if missing else []) + (
        [f"the MCP server offers no {absent}: it offers {sorted(offered)}"] if absent else [])
    assert not problems, sk.not_built(w) + "; ".join(problems)


@then('it names in backticks the arguments "{a:Name}", "{b:Name}", "{c:Name}" and "{d:Name}"')
def names_arguments(context, a, b, c, d):
    w = context.world
    missing = not_ticked(w, [a, b, c, d])
    assert not missing, f"{sk.not_built(w)}SKILL.md does not name {missing} in backticks"


@then('the tools "{a:Name}", "{b:Name}" and "{c:Name}" each take "{x:Name}", "{d:Name}" takes "{y:Name}" and '
      '"{z:Name}", and "{e:Name}" takes "{v:Name}"')
def tools_take(context, a, b, c, x, d, y, z, e, v):
    w = context.world
    offered = sk.tool_names(w)
    problems = []
    for tool, arguments in ((a, [x]), (b, [x]), (c, [x]), (d, [y, z]), (e, [v])):
        if tool not in offered:
            problems.append(f"the MCP server offers no tool {tool}")
            continue
        takes = ((offered[tool] or {}).get("inputSchema") or {}).get("properties") or {}
        lacking = [n for n in arguments if n not in takes]
        if lacking:
            problems.append(f"{tool} does not take {lacking}: it takes {sorted(takes)}")
    assert not problems, sk.not_built(w) + "; ".join(problems)


# --- BS-990: the Conversation the skill creates


def conversations(w, name):
    """The Conversations named `name` that the owner is listed, through the API."""
    fn = getattr(w.api.raw, "objects", None)
    if fn is None:
        raise AssertionError("not implemented: the client has no objects()")
    got = fn(kind="Conversation")
    listed = got.get("objects") if isinstance(got, dict) else got
    if not isinstance(listed, list):
        raise AssertionError(f"objects(kind=Conversation) answered {got!r}")
    return [o for o in listed if isinstance(o, dict) and o.get("name") == name]


@given('drome has no Conversation "{c:Name}"')
def no_conversation(context, c):
    found = conversations(context.world, c)
    if found:
        raise AssertionError(f"the scenario's drome already has the Conversation {c}: {found}")


@given('the one YAML block under "{heading:Name}" in the client skill "{skill:Name}", with its name "{name:Name}" '
       'and its description "{description:Name}" filled in')
def block_filled_in(context, heading, skill, name, description):
    w = context.world
    s = sk.state(w)
    s["read"] = {"name": skill}   # whose area a failure names, before it is read
    s["read"] = {"name": skill, "api": sk.read_api(w, skill)}
    try:
        text = sk.filled(sk.yaml_block(lines_under(w, heading)), name, description)
        doc = sk.one_manifest(text)
    except AssertionError as e:
        raise AssertionError(f"under \"{heading}\" of {skill}: {e}") from None
    got = (doc.get("kind"), (doc.get("metadata") or {}).get("name"), (doc.get("spec") or {}).get("description"))
    assert got == ("Conversation", name, description), (
        f"the block under \"{heading}\" of {skill}, filled in, is a manifest of kind {got[0]!r}, name "
        f"{got[1]!r} and description {got[2]!r}, not a Conversation {name}, {description!r}")
    s["filled in"] = text


def session_call(w, tool, arguments, what):
    """The session's call of `tool`: its JSON answer, a refusal or no JSON failing the step."""
    server = sk.state(w).get("session")
    if server is None:
        raise AssertionError("the scenario started no MCP client before this step")
    got = sk.call_tool(w, server, tool, arguments)
    if got["isError"] or not isinstance(got["json"], dict):
        raise AssertionError(f"the MCP tool {tool} did not {what}: it answered {got['text'][-400:]!r}")
    return got["json"]


@when('the session applies it through the MCP tool "{tool:Name}", joins "{c:Name}" as "{as_:Name}", and posts '
      '"{text:Name}" to it')
def applies_joins_posts(context, tool, c, as_, text):
    w = context.world
    s = sk.state(w)
    if "filled in" not in s:
        raise AssertionError("the scenario filled in no manifest before this step")
    started = sk.Session(w)
    w.watchers.append(started)  # stopped at the end of the scenario
    s["session"] = started.__enter__()
    applied = session_call(w, tool, {"manifests": s["filled in"]}, "apply the block")
    s["applied"] = applied.get("objects")
    outcomes = [o.get("outcome") for o in s["applied"] or [] if isinstance(o, dict)]
    assert outcomes == ["registered"], (
        f"the MCP tool {tool} answered the skill's manifest {applied!r}, not one object registered")
    session_call(w, "join", {"conversation": c, "as": as_}, f"join {c} as {as_}")
    seq = session_call(w, "post", {"conversation": c, "text": text, "as": as_}, f"post to {c}").get("seq")
    assert isinstance(seq, int) and not isinstance(seq, bool), (
        f"the post to {c} was answered with the sequence number {seq!r}, not a whole number")
    s["talk"] = {"conversation": c, "seq": seq}


@then('"{c:Name}" is registered as a Conversation, version {n:d}')
def registered_as_conversation(context, c, n):
    w = context.world
    found = conversations(w, c)
    assert len(found) == 1, f"drome lists {len(found)} Conversations {c}, not one: {found}"
    versions = [str(v.get("version")) for v in ag.conversation_record(w, c)["versions"]]
    assert versions == [str(n)], f"client.conversation({c}) lists the versions {versions}, not {n} alone"


@then('the MCP tool "{tool:Name}" after {n:d} gives "{text:Name}", signed "{tag:Name}"')
def tool_gives_signed(context, tool, n, text, tag):
    w = context.world
    talk = sk.state(w).get("talk")
    if talk is None:
        raise AssertionError("the session posted to no Conversation before this step")
    c = talk["conversation"]
    got = session_call(w, tool, {"conversation": c, "after": n}, f"read {c}").get("messages")
    if not isinstance(got, list):
        raise AssertionError(f"the MCP tool {tool} answered the read of {c} with no list of messages: {got!r}")
    held = [(m.get("seq"), m.get("text"), m.get("tag")) for m in got if isinstance(m, dict)]
    assert held == [(talk["seq"], text, tag)], (
        f"the MCP tool {tool} after {n} gives, as (seq, text, tag), {held}, not the one message "
        f"{(talk['seq'], text, tag)}")


@then('the text under "{heading:Name}" in the skill holds "{a:Name}" and "{b:Name}"')
def under_holds_both(context, heading, a, b):
    w = context.world
    text = text_under(w, heading)
    missing = [x for x in (a, b) if x not in text]
    assert not missing, f"{sk.not_built(w)}the text under \"{heading}\" does not hold {missing}: {text[:600]!r}"


# --- BS-991 to BS-993: the words under a heading


@then('the text under "{heading:Name}" in its "SKILL.md" holds the words: {words}')
def under_holds_words(context, heading, words):
    w = context.world
    text = text_under(w, heading)
    assert words in text, (f"{sk.not_built(w)}the text under \"{heading}\", {len(text)} characters with each "
                           f"line break as a space, does not hold the words {words!r}")


# --- BS-994: the instructions name Codex's folder


@then('they name "{a:Name}" and "{b:Name}"')
def instructions_name_both_texts(context, a, b):
    w = context.world
    got = sk.state(w).get("instructions")
    if not got:
        raise AssertionError("the scenario read no instructions before this step")
    how, text = got
    built = sk.not_built(w, sk.JOIN)
    if not isinstance(text, str):
        raise AssertionError(f"{built}the MCP server's answer to {how} gives no instructions: {text!r}")
    missing = [x for x in (a, b) if x not in text]
    assert not missing, f"{built}the instructions {how} gives do not name {missing}: {text!r}"
