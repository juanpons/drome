# SPDX-License-Identifier: Apache-2.0
"""The client skills drome serves (BEHAVIOUR-SPECS.md, 5.10, BS-377 to BS-381; ARCHITECTURE.md,
"drome's API, from area 5.10"): the same bytes through the API, `drome skill get` and the MCP
server's resources, a valid Agent Skill, naming only what this drome has, written as a tar, and
offered to a session by the MCP server. How each surface is read is in test/support/skills.py.

- **"Is read through the API"** keeps the entry and each file's bytes; "through `drome skill get`
  and the MCP server's resources" reads every file of that entry through both as well, as the
  owner.
- **"The MCP server's tool list"** is `tools/list` of a `drome mcp` started as the owner; **"the
  CLI's usage text"** what `drome` prints with no arguments.
- **"A … request is answered "method not found""** is JSON-RPC's error -32601, the code MCP's
  servers answer an unknown method with; the message is not read, as servers word it their own way.
- **Area 5.17** reads `drome-create-job` with the same steps (BS-469, BS-471); **"its text under
  "X""** is the lines after the level-2 heading `## X` up to the next one (support/skills.py,
  `under`), and **"holds the sentence"** holds it byte for byte. BS-470's MCP server is started as
  BS-381's is, as the owner.
- **Area 5.18** reads `drome-schedule-job` with the same steps (BS-509, BS-511 to BS-513); BS-510
  names the four client skills (batch join-skill; three before) where BS-470 names two, each step
  failing as not implemented for the first of the skills whose area drome's build does not list.
- **Area 5.20** (specs-academia-pin-v1): BS-577 starts `drome mcp` on the scenario's drome, which
  has no Tool installed (checked through the API), and finds drome's four skills named, listed
  and answered, and no other `skill://<name>/SKILL.md`. BS-578 installs academia, by its image and
  `academia serve` (support/skills.py, install_academia), and compares the files of the entry of
  `drome-train-model` with what `academia serve`, started from the same image on the test host,
  answers to `resources/read` of each: the entry's digest and size, and drome's own
  `resources/read`, must both be academia's bytes.
- **Area 5.23** amends BS-469 (five files) and BS-471 (the commands of every file, as read through
  the API), and adds BS-659 (each file the crate's copy, support/skills.py `crate_copy`) and BS-660
  (SKILL.md's table of reference files, `first_table`). Their steps fail as not implemented until
  drome's build lists 5.23.
- **fixes-20** (BS-969, BS-970; ARCHITECTURE.md, "The trust boundary and the session's surface, for
  batch fixes-20"): `skills` with `uri` is called on a `drome mcp` initialized as BS-381's is, the
  answer read from the result's structured content, else its text's JSON; its `sha256` is compared
  with the entry's digest whether or not it carries the entry's `sha256:` prefix, since the
  architecture names the field and not its form. A refusal is a result with `isError` naming the
  URI (a tool error), not a JSON-RPC error. The instructions are read from `initialize` (a legacy
  client) and from `server/discover` with no tasks declared (a modern client,
  support/mcp_clients.py), and one sentence of them must name the tool with `uri`.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import outside as oa  # noqa: E402
from support import skills as sk  # noqa: E402
from support import types  # noqa: E402,F401

METHOD_NOT_FOUND = -32601


def read(w):
    got = sk.state(w)["read"]
    if "api" not in got:
        raise AssertionError("the scenario read no client skill")
    return got


def skill_md(w):
    got = read(w)
    data = got["api"]["files"].get("SKILL.md")
    if data is None:
        raise AssertionError(f"the entry of {got['name']} lists no SKILL.md: {sorted(got['api']['files'])}")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise AssertionError(f"SKILL.md is not UTF-8: {e}") from None


def quoted(text):
    """`"a", "b" and "c"` as [a, b, c]."""
    return [p.strip().strip('"') for p in text.replace(" and ", ", ").split(",") if p.strip()]


# --- BS-377: the same bytes on every surface


@when('the client skill "{name:Name}" is read through the API')
def read_through_api(context, name):
    w = context.world
    s = sk.state(w)
    s["read"] = {"name": name}   # whose area a failure names, before it is read
    s["read"] = {"name": name, "api": sk.read_api(w, name)}


@when('the client skill "{name:Name}" is read through the API, through "drome skill get" and through '
      "the MCP server's resources")
def read_through_three(context, name):
    w = context.world
    s = sk.state(w)
    s["read"] = {"name": name}
    api = sk.read_api(w, name)
    s["read"] = {"name": name, "api": api, "cli": sk.read_cli(w, name),
                 "mcp": sk.read_mcp(w, name, sorted(api["files"]))}


@then('its entry names "{entry_uri:Name}" and the files "{files:Name}" alone')
def entry_names(context, entry_uri, files):
    w = context.world
    got = read(w)
    entry = got["api"]["entry"]
    assert entry.get("uri") == entry_uri, f"the entry's uri is {entry.get('uri')!r}, not {entry_uri}"
    want = sorted(f.strip() for f in files.split(","))
    have = sorted(sk.files_of(got["name"], entry))
    assert have == want, f"the entry of {got['name']} lists the files {have}, not {want} alone"


@then('its entry names "{entry_uri:Name}" and the files "{a:Name}", "{b:Name}", "{c:Name}", "{d:Name}" and '
      '"{e:Name}"')
def entry_names_five(context, entry_uri, a, b, c, d, e):
    """Area 5.23's BS-469: the entry's URI, and exactly those five files, as FS-512 now has it."""
    w = context.world
    got = read(w)
    entry = got["api"]["entry"]
    built = sk.tells_not_built(w)
    assert entry.get("uri") == entry_uri, f"{built}the entry's uri is {entry.get('uri')!r}, not {entry_uri}"
    want = sorted([a, b, c, d, e])
    have = sorted(sk.files_of(got["name"], entry))
    assert have == want, f"{built}the entry of {got['name']} lists the files {have}, not {want}"


@then("the three surfaces give the same bytes for each file")
def same_bytes(context):
    w = context.world
    got = read(w)
    if "cli" not in got:
        raise AssertionError("the scenario read the skill through the API alone")
    api, problems = got["api"]["files"], []
    for surface, files in (("`drome skill get`", got["cli"]), ("the MCP server", got["mcp"])):
        extra = sorted(set(files) - set(api))
        if extra:
            problems.append(f"{surface} gives files the entry does not list: {extra}")
        for path, data in api.items():
            if path not in files:
                problems.append(f"{surface} gives no {path}")
            elif files[path] != data:
                problems.append(f"{surface} gives {path} as {len(files[path])} bytes, SHA-256 "
                                f"{sk.sha256_hex(files[path])}, and the API {len(data)} bytes, "
                                f"{sk.sha256_hex(data)}")
    assert not problems, "; ".join(problems)


@then("each file's SHA-256 digest and size are the entry's")
def digest_and_size(context):
    w = context.world
    got = read(w)
    listed, problems = sk.files_of(got["name"], got["api"]["entry"]), []
    for path, data in got["api"]["files"].items():
        r = listed[path]
        if not sk.digest_matches(r.get("digest"), data):
            problems.append(f"{path}'s digest is {r.get('digest')!r} in the entry, and its bytes "
                            f"sha256:{sk.sha256_hex(data)}")
        if r.get("size") != len(data):
            problems.append(f"{path}'s size is {r.get('size')!r} in the entry, and its bytes {len(data)}")
    assert not problems, "; ".join(problems)


# --- BS-378: a valid Agent Skill


@then('its "{file:Name}" starts with a YAML frontmatter block whose "{field:Name}" is "{value:Name}"')
def frontmatter_field(context, file, field, value):
    w = context.world
    if file != "SKILL.md":
        raise AssertionError(f"the step reads SKILL.md's frontmatter, not {file}'s")
    doc = sk.frontmatter(skill_md(w))
    read(w)["frontmatter"] = doc
    assert doc.get(field) == value, f"the frontmatter's {field} is {doc.get(field)!r}, not {value}"


@then('the frontmatter\'s "{field:Name}" has {low:d} to {high:d} characters')
def frontmatter_length(context, field, low, high):
    w = context.world
    doc = sk.frontmatter(skill_md(w))
    got = doc.get(field)
    assert isinstance(got, str) and low <= len(got) <= high, (
        f"the frontmatter's {field} is {str(got)[:80]!r}, {len(got) if isinstance(got, str) else 'not'} "
        f"a text of {low} to {high} characters")


@then("the entry's frontmatter equals the parsed block, field by field")
def frontmatter_equal(context):
    w = context.world
    doc = sk.frontmatter(skill_md(w))
    entry = read(w)["api"]["entry"].get("frontmatter")
    if not isinstance(entry, dict):
        raise AssertionError(f"the entry's frontmatter is {entry!r}, not a mapping")
    problems = [f"{k}: the entry has {entry.get(k)!r} and the block {doc.get(k)!r}"
                for k in sorted(set(doc) | set(entry), key=str) if entry.get(k) != doc.get(k)
                or (k in doc) != (k in entry)]
    assert not problems, "the entry's frontmatter is not the block's: " + "; ".join(problems)


# --- BS-379: only what this drome has


@then('the tools its "{heading}" lists include {names}')
def uses_tools(context, heading, names):
    w = context.world
    if heading != sk.USES:
        raise AssertionError(f"the step reads the list under \"{sk.USES}\", not \"{heading}\"")
    tools, commands, _ = sk.uses(skill_md(w))
    missing = [n for n in quoted(names) if n not in tools]
    assert not missing, f"\"{sk.USES}\" lists the tools {tools}, without {missing}"


@then('the commands it lists include "{command}"')
def uses_commands(context, command):
    w = context.world
    _, commands, _ = sk.uses(skill_md(w))
    assert any(sk.command_words(c) == command for c in commands), (
        f"\"{sk.USES}\" lists the commands {commands}, none of them {command}")


@then("every tool it lists is in the MCP server's tool list")
def tools_exist(context):
    w = context.world
    tools, _, _ = sk.uses(skill_md(w))
    offered = sk.tool_names(w)
    missing = [t for t in tools if t not in offered]
    assert not missing, (f"\"{sk.USES}\" lists the tools {missing}, which the MCP server does not "
                         f"offer: it offers {sorted(offered)}")


def lines_with(text, a, b, c, without):
    """The lines of `text` where `a` comes first, `b` and `c` each come after it, and `without`
    is nowhere on the line."""
    def holds(line):
        i = line.find(a)
        return (i >= 0 and line.find(b, i + len(a)) >= 0 and line.find(c, i + len(a)) >= 0
                and without not in line)
    return [line for line in text.splitlines() if holds(line)]


@then('its text holds a line with "{a:Name}" followed by "{b:Name}" and "{c:Name}", and no "{d:Name}"')
def line_with(context, a, b, c, d):
    """Area 5.15 (BS-453, FS-501 as the owner amended it on 2026-12-08): in SKILL.md as read, one
    line where `a` comes first, `b` and `c` each come after it, and `d` is nowhere on that line.
    Another line may hold `d`: FS-976's line through ssh does not count for this step, and does not
    fail it."""
    w = context.world
    text = skill_md(w)
    found = lines_with(text, a, b, c, d)
    near = [line.strip() for line in text.splitlines() if a in line or b in line][:6]
    assert found, (f"{sk.not_built(w)}no line of SKILL.md holds {a!r} followed by {b!r} and {c!r} "
                   f"without {d!r}; the lines naming either are {near}")


@then('every command it lists, and every "{word:Name}" command in its text, is in the CLI\'s usage text')
def commands_exist(context, word):
    w = context.world
    if word != "drome":
        raise AssertionError(f"the step reads drome's commands, not {word}'s")
    text = skill_md(w)
    _, commands, _ = sk.uses(text)
    usage = sk.usage(w)
    named = list(dict.fromkeys(commands + sk.drome_commands(text)))
    missing = [c for c in named if not sk.in_usage(c, usage)]
    assert not missing, (f"SKILL.md names the commands {[sk.command_words(c) for c in missing]}, which "
                         f"`drome`'s usage does not: {usage.strip()[-600:]!r}")


@then('every command it lists, and every "{word:Name}" command in the text of each of its files, is in the '
      "CLI's usage text")
def commands_exist_every_file(context, word):
    """Area 5.23's BS-471: the commands SKILL.md lists, and every `drome …` in backticks in each file
    the entry lists, as read through the API."""
    w = context.world
    if word != "drome":
        raise AssertionError(f"the step reads drome's commands, not {word}'s")
    got = read(w)
    _, commands, _ = sk.uses(skill_md(w))
    usage = sk.usage(w)
    named = {}
    for path, data in sorted(got["api"]["files"].items()):
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as e:
            raise AssertionError(f"{path} is not UTF-8: {e}") from None
        for c in sk.drome_commands(text):
            named.setdefault(c, path)
    for c in commands:
        named.setdefault(c, "SKILL.md's list")
    missing = [(sk.command_words(c), where) for c, where in named.items() if not sk.in_usage(c, usage)]
    assert not missing, (f"{sk.tells_not_built(w)}the skill names commands, with the file naming each, "
                         f"{missing}, which `drome`'s usage does not: {usage.strip()[-600:]!r}")


# --- BS-659 and BS-660: the specs' copies, and SKILL.md's table of reference files


@then('its entry lists the files "{a:Name}", "{b:Name}", "{c:Name}", "{d:Name}" and "{e:Name}", and no other')
def entry_lists_exactly(context, a, b, c, d, e):
    w = context.world
    got = read(w)
    want = sorted([a, b, c, d, e])
    have = sorted(sk.files_of(got["name"], got["api"]["entry"]))
    assert have == want, (f"{sk.tells_not_built(w)}the entry of {got['name']} lists the files {have}, not "
                          f"{want} and no other")


@then("each file's bytes are the crate's copy's")
def bytes_are_crate_copy(context):
    w = context.world
    got = read(w)
    problems = []
    for path, data in sorted(got["api"]["files"].items()):
        try:
            want = sk.crate_copy(got["name"], path)
        except AssertionError as e:
            problems.append(str(e))
            continue
        if data != want:
            problems.append(f"{path} is {len(data)} bytes, SHA-256 {sk.sha256_hex(data)}, and the crate's "
                            f"copy {len(want)} bytes, {sk.sha256_hex(want)}")
    if not got["api"]["files"]:
        problems.append("the entry lists no file")
    assert not problems, f"{sk.tells_not_built(w)}" + "; ".join(problems)


@then('its "{file:Name}" has a table under its first heading with a row for each of "{a:Name}", "{b:Name}", '
      '"{c:Name}" and "{d:Name}"')
def table_rows_for(context, file, a, b, c, d):
    w = context.world
    if file != "SKILL.md":
        raise AssertionError(f"the step reads SKILL.md's table, not {file}'s")
    text = skill_md(w)
    built = sk.tells_not_built(w)
    try:
        heading, rows, rest = sk.first_table(text)
    except AssertionError as e:
        raise AssertionError(f"{built}{e}") from None
    names = [a, b, c, d]
    missing = [n for n in names if not any(n in cell for r in rows for cell in sk.cells(r))]
    read(w)["table"] = {"names": names, "rest": rest}
    assert not missing, (f"{built}the table under {heading!r} has the rows {[r.strip() for r in rows]}, none "
                         f"naming {missing}")


@then("each of the four is named again in the text after that table")
def named_after_table(context):
    w = context.world
    table = read(w).get("table")
    if table is None:
        raise AssertionError("the scenario read no table of SKILL.md before this step")
    rest = "\n".join(table["rest"])
    missing = [n for n in table["names"] if n not in rest]
    assert not missing, (f"{sk.tells_not_built(w)}the {len(table['rest'])} lines of SKILL.md after its table "
                         f"do not name {missing}")


# --- BS-380: the CLI writes a client skill as a tar


@when('"{who:Name}" runs "drome skill get {name:Name}"')
def runs_skill_get(context, who, name):
    w = context.world
    oa.user_of(who)
    w.api  # noqa: B018 - drome is there, or the step fails as it does
    sk.state(w)["get"] = dict(sk.skill_get(w, who, name), name=name)


def got_skill(w):
    got = sk.state(w).get("get")
    if got is None:
        raise AssertionError("the scenario ran no `drome skill get`")
    return got


@then('it exits {status:d} and its output is a tar holding exactly "{member:Name}", with the API\'s bytes')
def tar_holding(context, status, member):
    w = context.world
    got = got_skill(w)
    assert got["status"] == status, (
        f"{sk.not_built(w)}`drome skill get {got['name']}` exited {got['status']}, not {status}: "
        f"{got['stderr'].decode('utf-8', 'replace').strip()[-300:]!r}")
    held = sk.tar_entries(got["stdout"])
    assert [(n, k) for n, k, _ in held] == [(member, "file")], (
        f"the archive holds {[(n, k) for n, k, _ in held]}, not exactly the file {member}")
    name, _, path = member.partition("/")
    want = sk.api_file(w, name, path)
    data = held[0][2]
    assert data == want, (f"the archive's {member} is {len(data)} bytes, SHA-256 {sk.sha256_hex(data)}, "
                          f"and the API's {len(want)}, {sk.sha256_hex(want)}")


@then('it exits {status:d}, refused "{code:Name}", with nothing on standard output but the refusal')
def skill_get_refused(context, status, code):
    w = context.world
    got = got_skill(w)
    out = got["stdout"].decode("utf-8", "replace")
    err = got["stderr"].decode("utf-8", "replace")
    problems = []
    if got["status"] != status:
        problems.append(f"it exited {got['status']}, not {status}")
    if code not in out + err:
        problems.append(f"it named no {code}: it printed {out.strip()[-200:]!r} and {err.strip()[-200:]!r}")
    if out.strip():
        try:
            doc = json.loads(out)
        except ValueError:
            doc = None
        if doc is None or code not in json.dumps(doc):
            problems.append(f"its standard output holds {out[:200]!r}, which is not the refusal")
    assert not problems, f"{sk.not_built(w)}`drome skill get {got['name']}`: " + "; ".join(problems)


# --- BS-381: the MCP server offers its client skills to a session


@when('an MCP client starts "{command}" and initializes')
def mcp_starts(context, command):
    w = context.world
    if command != "drome mcp":
        raise AssertionError(f"the step starts drome mcp, not {command}")
    w.api  # noqa: B018
    started = sk.Session(w)
    w.watchers.append(started)  # stopped at the end of the scenario
    sk.state(w)["session"] = started.__enter__()


def session(w):
    got = sk.state(w).get("session")
    if got is None:
        raise AssertionError("the scenario started no MCP client")
    return got


@then('the server\'s capabilities include "{capability:Name}"')
def capabilities_include(context, capability):
    w = context.world
    caps = (session(w).initialized or {}).get("capabilities") or {}
    assert capability in caps, (f"{sk.not_built(w)}the MCP server's capabilities are {sorted(caps)}, "
                                f"without {capability}")


@then('its instructions name "{resource:Name}", the tool "{tool:Name}" and "{folder:Name}"')
def instructions_name(context, resource, tool, folder):
    w = context.world
    text = (session(w).initialized or {}).get("instructions")
    if not isinstance(text, str):
        raise AssertionError(f"{sk.not_built(w)}the MCP server gives no instructions: {text!r}")
    problems = [f"they do not name {t}" for t in (resource, folder) if t not in text]
    rest = text.replace(resource, " ").replace(folder, " ")
    if not re.search(rf"(?<![\w/.-]){re.escape(tool)}(?![\w/-])", rest):
        problems.append(f"they do not name the tool {tool}")
    assert not problems, f"{sk.not_built(w)}the MCP server's instructions, {text[:400]!r}: " + "; ".join(problems)


@then('"resources/list" lists "{resource:Name}" as "{mime:Name}"')
def resources_list(context, resource, mime):
    w = context.world
    message = session(w).exchange("resources/list")
    if "error" in message:
        raise AssertionError(f"{sk.not_built(w)}the MCP server refused resources/list: {message['error']!r}")
    listed = (message.get("result") or {}).get("resources") or []
    got = [r for r in listed if isinstance(r, dict) and r.get("uri") == resource]
    assert got, f"{sk.not_built(w)}resources/list lists {[r.get('uri') for r in listed]}, not {resource}"
    assert got[0].get("mimeType") == mime, (
        f"resources/list lists {resource} as {got[0].get('mimeType')!r}, not {mime}")


@then('the tool "{tool:Name}" answers the entry the API gives')
def tool_answers_entry(context, tool):
    w = context.world
    got = sk.call_tool(w, session(w), tool, {})
    if got["isError"] or got["json"] is None:
        raise AssertionError(f"{sk.not_built(w)}the MCP tool {tool} answered {got['text'][-300:]!r}")
    want = w.api.skills()
    assert got["json"] == want, f"the MCP tool {tool} answered {got['json']!r}, and skills() {want!r}"


@then('a "{method:Name}" request is answered "{what:Name}"')
def request_answered(context, method, what):
    w = context.world
    if what != "method not found":
        raise AssertionError(f"the step reads an answer \"method not found\", not \"{what}\"")
    message = session(w).exchange(method)
    error = message.get("error")
    assert isinstance(error, dict) and error.get("code") == METHOD_NOT_FOUND, (
        f"the MCP server answered {method} {json.dumps(message)[:300]}, not the error "
        f"{METHOD_NOT_FOUND}, method not found")


# --- BS-470 and BS-510: the MCP server offers two, then four, client skills


def first_not_built(w, *names):
    """The first skill of `names` whose area drome's build does not list, as not_built words it."""
    for name in names:
        got = sk.not_built(w, name)
        if got:
            return got
    return ""


def names_of(*uris):
    """The skills' names, from their URIs skill://<name>/SKILL.md."""
    return [u[len("skill://"):].split("/", 1)[0] if u.startswith("skill://") else u for u in uris]


def instructions_name_all(w, uris):
    built = first_not_built(w, *names_of(*uris))
    text = (session(w).initialized or {}).get("instructions")
    if not isinstance(text, str):
        raise AssertionError(f"{built}the MCP server gives no instructions: {text!r}")
    missing = [u for u in uris if u not in text]
    assert not missing, f"{built}the MCP server's instructions, {text[:400]!r}, do not name {missing}"


@then('its instructions name "{a:Name}" and "{b:Name}"')
def instructions_name_both(context, a, b):
    instructions_name_all(context.world, [a, b])


@then('its instructions name "{a:Name}", "{b:Name}", "{c:Name}" and "{d:Name}"')
def instructions_name_four(context, a, b, c, d):
    """Area 5.18 (BS-510), four from batch join-skill."""
    instructions_name_all(context.world, [a, b, c, d])


def resources_list_all(w, uris, mime):
    built = first_not_built(w, *names_of(*uris))
    message = session(w).exchange("resources/list")
    if "error" in message:
        raise AssertionError(f"{built}the MCP server refused resources/list: {message['error']!r}")
    listed = (message.get("result") or {}).get("resources") or []
    problems = []
    for want in uris:
        got = [r for r in listed if isinstance(r, dict) and r.get("uri") == want]
        if not got:
            problems.append(f"it does not list {want}")
        elif got[0].get("mimeType") != mime:
            problems.append(f"it lists {want} as {got[0].get('mimeType')!r}, not {mime}")
    assert not problems, (f"{built}resources/list lists "
                          f"{[r.get('uri') for r in listed if isinstance(r, dict)]}: " + "; ".join(problems))


@then('"resources/list" lists "{a:Name}" and "{b:Name}" as "{mime:Name}"')
def resources_list_both(context, a, b, mime):
    resources_list_all(context.world, [a, b], mime)


@then('"resources/list" lists "{a:Name}", "{b:Name}", "{c:Name}" and "{d:Name}" as "{mime:Name}"')
def resources_list_four(context, a, b, c, d, mime):
    """Area 5.18 (BS-510), four from batch join-skill."""
    resources_list_all(context.world, [a, b, c, d], mime)


def tool_answers_all(w, tool, names):
    built = first_not_built(w, *names)
    got = sk.call_tool(w, session(w), tool, {})
    if got["isError"] or got["json"] is None:
        raise AssertionError(f"{built}the MCP tool {tool} answered {got['text'][-300:]!r}")
    want = w.api.skills()
    problems = []
    for name in names:
        uri = sk.uri(name)
        in_api = [e for e in (want or {}).get("skills") or [] if isinstance(e, dict) and e.get("uri") == uri]
        if not in_api:
            problems.append(f"skills() gives no entry {uri}")
    if got["json"] != want:
        problems.append(f"the tool answered {json.dumps(got['json'])[:400]}, and skills() "
                        f"{json.dumps(want)[:400]}")
    assert not problems, f"{built}" + "; ".join(problems)


@then('the tool "{tool:Name}" answers the entries of "{a:Name}" and "{b:Name}" the API gives')
def tool_answers_entries(context, tool, a, b):
    tool_answers_all(context.world, tool, [a, b])


@then('the tool "{tool:Name}" answers the entries of "{a:Name}", "{b:Name}", "{c:Name}" and "{d:Name}" the '
      'API gives')
def tool_answers_four(context, tool, a, b, c, d):
    """Area 5.18 (BS-510), four from batch join-skill."""
    tool_answers_all(context.world, tool, [a, b, c, d])


# --- BS-577 and BS-578 (specs-academia-pin-v1): four skills of drome's own (three before batch
# join-skill), and academia's once it is installed


@when('an MCP client starts "{command}" on a drome with no Tool installed, and initializes')
def mcp_starts_with_no_tool(context, command):
    w = context.world
    tools = sk.tools_installed(w)
    if tools:
        raise AssertionError(f"the scenario's drome has the Tools {tools} installed before the client starts")
    mcp_starts(context, command)


@then('its instructions name "{a:Name}", "{b:Name}", "{c:Name}" and "{d:Name}", and no other skill')
def instructions_name_four_alone(context, a, b, c, d):
    w = context.world
    uris = [a, b, c, d]
    sk.state(w)["named"] = uris
    instructions_name_all(w, uris)
    text = (session(w).initialized or {}).get("instructions") or ""
    others = sorted(set(re.findall(r"skill://[^\s\"'`)<>]+/SKILL\.md", text)) - set(uris))
    assert not others, f"the MCP server's instructions also name {others}: {text[:600]!r}"


@then('"resources/list" lists those four as "{mime:Name}"')
def resources_list_those_four(context, mime):
    w = context.world
    uris = sk.state(w).get("named")
    if not uris:
        raise AssertionError("the scenario named no four skills before this step")
    resources_list_all(w, uris, mime)


@then('the tool "{tool:Name}" answers the entries of "{a:Name}", "{b:Name}", "{c:Name}" and "{d:Name}" the '
      'API gives, and no other')
def tool_answers_four_alone(context, tool, a, b, c, d):
    w = context.world
    tool_answers_all(w, tool, [a, b, c, d])
    got = sk.call_tool(w, session(w), tool, {})["json"]
    uris = sorted(e.get("uri") for e in (got or {}).get("skills") or [] if isinstance(e, dict))
    want = sorted(sk.uri(n) for n in (a, b, c, d))
    assert uris == want, f"the MCP tool {tool} answers the entries {uris}, not {want} alone"


@given('academia is installed from the image the pin names')
def academia_installed(context):
    sk.install_academia(context.world)


@when('the tool "{tool:Name}" is called')
def tool_called(context, tool):
    w = context.world
    if sk.state(w).get("session") is None:
        mcp_starts(context, "drome mcp")
    got = sk.call_tool(w, session(w), tool, {})
    if got["isError"] or got["json"] is None:
        raise AssertionError(f"the MCP tool {tool} answered {got['text'][-300:]!r}")
    sk.state(w)["answered"] = got["json"]


@then("it answers an entry \"{name:Name}\" of academia's Tool")
def answers_academia_entry(context, name):
    w = context.world
    entry = sk.answered_entry(w, name)
    tool = entry.get("tool")
    want = sk.state(w)["academia"]["tool"]
    got = tool.get("name") if isinstance(tool, dict) else tool
    assert got == want, f"the entry of {name} names the Tool {tool!r}, not academia's, {want}: {entry!r}"


@then('its files are the bytes academia serves under "{prefix:Name}"')
def files_are_academias(context, prefix):
    w = context.world
    name = sk.state(w)["answered entry"]
    problems = sk.academia_files_problems(w, name, prefix, session(w))
    assert not problems, f"the files of {name}: " + "; ".join(problems)


# --- BS-472: the text under a heading


def text_under(w, heading):
    return sk.under(skill_md(w), heading)


@then('its text under "{heading:Name}" contains {names}')
def under_contains(context, heading, names):
    w = context.world
    lines = text_under(w, heading)
    text = "\n".join(lines)
    missing = [n for n in quoted(names) if n not in text]
    assert not missing, (f"{sk.not_built(w)}the text under \"{heading}\", {len(lines)} lines, does not "
                         f"contain {missing}")


@then('its text under "{heading:Name}" holds a line with "{a:Name}" and "{b:Name}"')
def under_line_with(context, heading, a, b):
    w = context.world
    lines = text_under(w, heading)
    found = [line for line in lines if a in line and b in line]
    near = [line.strip() for line in lines if a in line or b in line][:6]
    assert found, (f"{sk.not_built(w)}no line under \"{heading}\" holds both {a!r} and {b!r}; the lines "
                   f"naming either are {near}")


@then('its text under "{heading:Name}" holds the sentence "{sentence}"')
def under_sentence(context, heading, sentence):
    w = context.world
    text = "\n".join(text_under(w, heading))
    assert sentence in text, (f"{sk.not_built(w)}the text under \"{heading}\" does not hold, byte for "
                              f"byte, the sentence {sentence!r}")


@then('its text holds a line with "{a:Name}" and "{b:Name}"')
def line_with_both(context, a, b):
    """fixes-7 (BS-468): in SKILL.md as read, one line holding both `a` and `b`, in either order."""
    w = context.world
    text = skill_md(w)
    found = [line for line in text.splitlines() if a in line and b in line]
    near = [line.strip() for line in text.splitlines() if a in line or b in line][:6]
    assert found, (f"{sk.not_built(w)}no line of SKILL.md holds both {a!r} and {b!r}; the lines "
                   f"naming either are {near}")


# --- BS-969 (fixes-20): the tool "skills" gives a skill's file


def tool_answer(message):
    """A tools/call's answer as {"error", "isError", "doc", "text"}: the JSON-RPC error, or the
    result's structured content (else its text's JSON) and its text."""
    if "error" in message:
        return {"error": message["error"], "isError": True, "doc": None, "text": json.dumps(message["error"])}
    result = message.get("result") or {}
    text = "".join(p.get("text", "") for p in result.get("content") or [] if p.get("type") == "text")
    doc = result.get("structuredContent")
    if not isinstance(doc, dict):
        try:
            doc = json.loads(text)
        except ValueError:
            doc = None
    return {"error": None, "isError": bool(result.get("isError")), "doc": doc, "text": text}


def hex_of(digest):
    """A digest as its hex alone: an entry gives "sha256:<hex>" (area 5.10); the answer's `sha256`
    is read the same whether or not it carries the prefix."""
    return digest[len("sha256:"):] if isinstance(digest, str) and digest.startswith("sha256:") else digest


@when('an MCP client calls the tool "{tool:Name}" of "drome mcp" with the URI "{first:Name}", and with the '
      'URI "{second:Name}"')
def calls_skills_with_uris(context, tool, first, second):
    w = context.world
    mcp_starts(context, "drome mcp")
    server = session(w)
    if tool not in (server.tools or {}):
        raise AssertionError(f"the MCP server offers no tool {tool}; it offers {sorted(server.tools or {})}")
    sk.state(w)["by uri"] = [
        {"uri": u, **tool_answer(server.exchange("tools/call", {"name": tool, "arguments": {"uri": u}}))}
        for u in (first, second)]


def by_uri(w, which):
    got = sk.state(w).get("by uri")
    if not got:
        raise AssertionError("the scenario called no tool with a URI")
    return got[which]


@then('the first answer holds that URI, the digest and the size its entry gives, and a text whose SHA-256 is '
      'that digest')
def first_answer_file(context):
    w = context.world
    got = by_uri(w, 0)
    file_uri = got["uri"]
    name, path = file_uri[len("skill://"):].split("/", 1)
    listed = sk.files_of(name, sk.entry_of(w, name))
    if path not in listed:
        raise AssertionError(f"the entry of {name} lists no file {path}: {sorted(listed)}")
    entry = listed[path]
    doc = got["doc"]
    if got["isError"] or not isinstance(doc, dict):
        raise AssertionError(f"the tool skills answered {file_uri} with {got['text'][:300]!r}, not the file")
    problems = []
    if doc.get("uri") != file_uri:
        problems.append(f"its uri is {doc.get('uri')!r}")
    if hex_of(doc.get("sha256")) != hex_of(entry.get("digest")):
        problems.append(f"its sha256 is {doc.get('sha256')!r}, and the entry's digest {entry.get('digest')!r}")
    if doc.get("size") != entry.get("size"):
        problems.append(f"its size is {doc.get('size')!r}, and the entry's {entry.get('size')!r}")
    text = doc.get("text")
    if not isinstance(text, str):
        problems.append(f"it holds no text: its keys are {sorted(doc)}")
    elif sk.sha256_hex(text.encode("utf-8")) != hex_of(entry.get("digest")):
        problems.append(f"its text's SHA-256 is {sk.sha256_hex(text.encode('utf-8'))}, not the entry's "
                        f"digest {entry.get('digest')!r}")
    assert not problems, f"the tool skills's answer for {file_uri}: " + "; ".join(problems)


@then('that text equals what "resources/read" of the URI gives')
def text_equals_resource(context):
    w = context.world
    got = by_uri(w, 0)
    text = (got["doc"] or {}).get("text")
    if not isinstance(text, str):
        raise AssertionError(f"the tool skills answered {got['uri']} with no text: {got['text'][:300]!r}")
    read = sk.resource_bytes(w, session(w), got["uri"])
    assert text.encode("utf-8") == read, (
        f"the tool's text of {got['uri']}, {len(text.encode('utf-8'))} bytes, differs from what "
        f"resources/read gives, {len(read)} bytes")


@then('the second call is refused, the refusal naming "{file_uri:Name}"')
def second_refused(context, file_uri):
    w = context.world
    got = by_uri(w, 1)
    if got["uri"] != file_uri:
        raise AssertionError(f"the second call named {got['uri']}, not {file_uri}")
    assert got["error"] is None, (
        f"the tool skills answered {file_uri}, which no entry lists, with the JSON-RPC error "
        f"{got['text'][:300]!r}; ARCHITECTURE.md (\"skills with uri\") makes an unknown URI a tool "
        "error, a result with isError")
    assert got["isError"], (f"the tool skills answered {file_uri}, which no entry lists, with no error: "
                            f"{json.dumps(got['doc'])[:300] if got['doc'] is not None else got['text'][:300]!r}")
    assert file_uri in got["text"], f"the refusal of {file_uri} does not name it: {got['text'][:300]!r}"


# --- BS-970 (fixes-20): the instructions name the tool, and the person's own folder


@when('a legacy client reads the instructions of "drome mcp"')
def legacy_reads_instructions(context):
    w = context.world
    mcp_starts(context, "drome mcp")
    sk.state(w)["instructions"] = ("initialize", (session(w).initialized or {}).get("instructions"))


@when('a modern client that declares no tasks reads the instructions of "drome mcp"')
def modern_reads_instructions(context):
    from support import mcp_clients as mc
    w = context.world
    w.api  # noqa: B018
    got = mc.ask(w, "modern", "server/discover")
    if got["error"] is not None or not isinstance(got["result"], dict):
        raise AssertionError(f"server/discover was answered {mc.said(got)}, not a result")
    sk.state(w)["instructions"] = ("server/discover", got["result"].get("instructions"))


@then('they name the tool "{tool:Name}" with "{argument:Name}", and "{folder:Name}"')
def instructions_name_tool_with(context, tool, argument, folder):
    """One sentence of the instructions names the tool, as a word and not within a path or a URI,
    and its argument; and they name the folder. A sentence ends at ".", "!" or "?" followed by a
    space or the end of a line, so a file name such as SKILL.md does not end one."""
    w = context.world
    got = sk.state(w).get("instructions")
    if not got:
        raise AssertionError("the scenario read no instructions")
    how, text = got
    if not isinstance(text, str):
        raise AssertionError(f"the MCP server's answer to {how} gives no instructions: {text!r}")
    word = re.compile(rf"(?<![\w/.:~-]){re.escape(tool)}(?![\w/:-])")
    arg = re.compile(rf"(?<![\w/.-]){re.escape(argument)}(?![\w/-])")
    problems = []
    sentences = [x for line in text.splitlines() for x in re.split(r"(?<=[.!?])\s+", line)]
    if not any(word.search(x.replace(folder, " ")) and arg.search(x) for x in sentences):
        problems.append(f"no sentence names the tool {tool} with {argument}")
    if folder not in text:
        problems.append(f"they do not name {folder}")
    assert not problems, f"the instructions {how} gives, {text[:600]!r}: " + "; ".join(problems)
