# SPDX-License-Identifier: Apache-2.0
"""Area 5.10's support: the client skill drome serves, read through the API, `drome skill get` and
the MCP server; the owner asking an endpoint what it serves; and a Secret set from standard input
(BEHAVIOUR-SPECS.md, 5.10; ARCHITECTURE.md, "drome's API, from area 5.10").

- **The skill through the API** is `skills()`, the entries, and `skill_file(name, path)`, a file's
  bytes; **through `drome skill get <name>`**, the ustar archive on its standard output, one entry
  per file, `<name>/<path>`; **through the MCP server**, `resources/read` of each file's URI, its
  text encoded as UTF-8 (or its `blob`, decoded from base64). A file's path is its URI with
  `skill://<name>/` taken off.
- **The frontmatter** is the YAML between a first line `---` and the next line `---`, parsed with
  PyYAML's safe loader, as the Agent Skills specification has it.
- **"What this skill uses"** is the level-2 heading of that name and the list below it, up to the
  next heading: each item's first text in backticks is a tool, or a command when it starts
  `drome `. A command is in the CLI's usage text when what `drome` prints with no arguments, on
  standard output or error, holds its words up to the first `<` or `[`, spaces collapsed.
- **The test model server** is a tm of the scenario's own, on the host's loopback, whose `GET
  /models` the scenario sets and records (test/doubles/tm.py, `models` and `listings`); **a closed
  port** is a port held bound and never listened on, so nothing else takes it and every
  connection to it is refused.
- **"Asks the endpoint"** runs `drome endpoint-models <url> [--credential <s> --project <p>]`, or
  the MCP tool `endpoint_models` with `url` and, when a secret is named, `credential` and
  `project`, as `who` (support/outside.py: `member-1` runs drome's binary with `sudo -n -u`).
  What it answered is the API's JSON, a refusal or not, kept with every text the surface wrote.
- **"Nothing the CLI wrote contains the value"**: standard output and standard error, in any of
  the value's encodings support/projects.py knows.
- **A step that needs this area fails as not implemented** until drome's build lists area 5.10,
  whenever a surface does not answer as the area has it; for area 5.17's drome-create-job, until it
  lists area 5.17; for area 5.18's drome-schedule-job, until it lists area 5.18; for area 5.20's
  drome-train-model, until it lists area 5.20; for area 5.32's drome-join-conversation, until it
  lists area 5.32.
- **"Its text under "X""** (area 5.17) is the lines of SKILL.md after the level-2 heading `## X` up
  to the next level-2 heading (ARCHITECTURE.md, "drome's API, from area 5.17").
- **"The crate's copy"** of a file of `drome-create-job` (area 5.23, as FS-684 was amended in
  fixes-13) is the file of that name under `code/crates/drome/skills/drome-create-job/` in the tree
  the tests run from, read as bytes (ARCHITECTURE.md, "drome's API, from area 5.25"). From area 5.23, `drome-create-job`'s steps fail as not
  implemented until drome's build lists 5.23 as well as 5.17.
- **"A table under its first heading"** (BS-660) is the first run of lines starting `|` after the
  first heading of SKILL.md's body (outside the frontmatter and fenced blocks); its rows are those
  lines past the header and its `|---|` separator. **"The text after that table"** is every line
  of SKILL.md after the table's last line.
- **"The text under" a heading, in area 5.32**, is `section`, up to the next heading of the same or
  a higher level, read by `one_line` with each line break and the spaces around it as one space.
  **"The one YAML block under" a heading** is the one fenced block marked `yaml` there, with the
  indentation of its fence taken off (`yaml_block`); **"filled in"** puts the name for `<name>` and
  the description for `<what it is for>`, each of which the block must hold, and nothing else of
  the block changes (`filled`).
"""
import base64
import hashlib
import io
import json
import re
import socket
import subprocess
import tarfile
from pathlib import Path

import yaml

from doubles import control
from support import frontdoor
from support import outside as oa
from support import projects as pj

AREA = "5.10"
SKILL = "drome-add-model"
USES = "What this skill uses"
SERVER = "endpoint-server"   # the scenario's test model server, among the world's doubles
SURFACES = oa.SURFACES
USAGE_WAIT = 30.0


def state(w):
    s = w.proj.setdefault("client skills", {})
    if not s:
        s.update(read={}, asked=[], set=[])
    return s


CREATE_JOB = "drome-create-job"
SCHEDULE_JOB = "drome-schedule-job"
TRAIN_MODEL = "drome-train-model"
JOIN = "drome-join-conversation"
AREAS = {SKILL: (AREA, "a skill for adding a model"), CREATE_JOB: ("5.17", "a skill for creating a job"),
         SCHEDULE_JOB: ("5.18", "a skill for scheduling a job"),
         TRAIN_MODEL: ("5.20", "a skill for training a model"),
         JOIN: ("5.32", "a skill for taking part in a conversation")}


def not_built(w, name=None):
    """Empty once drome's build lists the area of the skill `name`, or of the skill the scenario
    reads: area 5.10's drome-add-model, area 5.17's drome-create-job, area 5.18's
    drome-schedule-job, area 5.20's drome-train-model, area 5.32's drome-join-conversation."""
    if name is None:
        name = (state(w).get("read") or {}).get("name") or SKILL
    area, title = AREAS.get(name, AREAS[SKILL])
    return "" if area in w.areas_built() else (
        f"not implemented: drome's build does not list area {area}, {title}; ")


TELLS = ("5.23", "what drome-create-job tells a session, in five files")


def tells_not_built(w):
    """Empty once drome's build lists area 5.23, in which drome-create-job is the specs' five
    files; else what not_built says, for that area."""
    area, title = TELLS
    return "" if area in w.areas_built() else (
        f"not implemented: drome's build does not list area {area}, {title}; ")


# --- area 5.23: the crate's copy of drome-create-job (FS-684, amended in fixes-13)


ROOT = Path(__file__).resolve().parents[2]
CRATE_SKILLS = ROOT / "code" / "crates" / "drome" / "skills"


def crate_copy(name, path):
    """The bytes of the crate's copy of `name`'s file `path`, from the tree the tests run in."""
    f = CRATE_SKILLS / name / path
    if not f.is_file():
        raise AssertionError(f"the tree the tests run in holds no {f.relative_to(ROOT).as_posix()}")
    return f.read_bytes()


TABLE_ROW = re.compile(r"^\s*\|")
SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")


def body_lines(text):
    """SKILL.md's lines, each with its index, past the frontmatter and outside fenced blocks."""
    lines = text.splitlines()
    start = 0
    if lines and lines[0].rstrip() == "---":
        for i, line in enumerate(lines[1:], 1):
            if line.rstrip() == "---":
                start = i + 1
                break
    out, fenced = [], False
    for i in range(start, len(lines)):
        if lines[i].lstrip().startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            out.append((i, lines[i]))
    return lines, out


def first_table(text):
    """(heading, rows, rest): the first heading of SKILL.md's body, the rows of the first table
    under it, and the lines of SKILL.md after that table; an AssertionError saying what is missing."""
    lines, body = body_lines(text)
    heading = next(((i, line) for i, line in body if HEADING.match(line)), None)
    if heading is None:
        raise AssertionError("SKILL.md has no heading past its frontmatter")
    after = [(i, line) for i, line in body if i > heading[0]]
    first, end = None, None
    for i, line in after:
        if HEADING.match(line):
            break
        if TABLE_ROW.match(line):
            if first is None:
                first = i
            end = i
        elif first is not None:
            break
    if first is None:
        raise AssertionError(f"SKILL.md has no table under its first heading, {heading[1].strip()!r}, "
                             "before the next heading")
    table = lines[first:end + 1]
    rows = [r for r in table[1:] if not SEPARATOR.match(r)]
    return heading[1].strip(), rows, lines[end + 1:]


def cells(row):
    return [c.strip() for c in row.strip().strip("|").split("|")]


def uri(name, path="SKILL.md"):
    return f"skill://{name}/{path}"


def path_of(name, file_uri):
    prefix = f"skill://{name}/"
    if not isinstance(file_uri, str) or not file_uri.startswith(prefix):
        raise AssertionError(f"the file URI {file_uri!r} is not under {prefix}")
    return file_uri[len(prefix):]


# --- the skill through the API


def entries(w):
    """skills(), as its list of entries."""
    got = w.api.skills()
    if not isinstance(got, dict) or not isinstance(got.get("skills"), list):
        raise AssertionError(f"{not_built(w)}skills() answered {got!r}, not {{\"skills\": [entry...]}}")
    return got["skills"]


def entry_of(w, name):
    want = uri(name)
    got = [e for e in entries(w) if isinstance(e, dict) and e.get("uri") == want]
    if len(got) != 1:
        raise AssertionError(f"{not_built(w)}skills() lists {len(got)} entries whose uri is {want}: "
                             f"{[e.get('uri') if isinstance(e, dict) else e for e in entries(w)]!r}")
    return got[0]


def files_of(name, entry):
    """The entry's files, as {path: {"uri", "digest", "size"}}."""
    resources = entry.get("resources")
    if not isinstance(resources, list):
        raise AssertionError(f"the entry of {name} has no list of resources: {entry!r}")
    return {path_of(name, r.get("uri") if isinstance(r, dict) else r): r for r in resources}


def api_file(w, name, path):
    """skill_file(name, path), as the bytes drome answered."""
    fn = getattr(w.api.raw, "skill_file", None)
    if fn is None:
        raise AssertionError("not implemented: the client has no skill_file()")
    data = w.api._call(f"skill_file({name!r}, {path!r})", fn, name, path, _plain=False)
    if isinstance(data, str):
        data = data.encode("utf-8")
    if not isinstance(data, (bytes, bytearray)):
        raise AssertionError(f"skill_file({name!r}, {path!r}) answered a {type(data).__name__}, not "
                             "the file's bytes")
    return bytes(data)


def read_api(w, name):
    """{"entry", "files": {path: bytes}}, through the library."""
    entry = entry_of(w, name)
    return {"entry": entry, "files": {p: api_file(w, name, p) for p in files_of(name, entry)}}


# --- the skill through `drome skill get`


def skill_get(w, who, name):
    """`drome skill get <name>` as `who`: {"status", "stdout", "stderr"}, bytes."""
    return frontdoor.cli_bytes(oa.prefix(w, who), w.drome.socket, "skill", "get", name)


def tar_entries(data):
    """The archive's entries, as [(name, type, bytes or None)], or an AssertionError saying why
    `data` is not one."""
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as t:
            out = []
            for m in t.getmembers():
                f = t.extractfile(m) if m.isfile() else None
                out.append((m.name, "file" if m.isfile() else ("dir" if m.isdir() else "other"),
                            f.read() if f else None))
            return out
    except (tarfile.TarError, EOFError, OSError) as e:
        raise AssertionError(f"its standard output, {len(data)} bytes beginning {data[:60]!r}, is no "
                             f"tar archive: {type(e).__name__}: {e}") from None


def read_cli(w, name):
    """{path: bytes}, from `drome skill get <name>` as the owner."""
    got = skill_get(w, oa.OWNER, name)
    if got["status"] != 0:
        raise AssertionError(f"{not_built(w)}`drome skill get {name}` exited {got['status']}: "
                             f"{got['stderr'].decode('utf-8', 'replace').strip()[-300:]!r}")
    files = {}
    for member, kind, data in tar_entries(got["stdout"]):
        if kind == "file":
            if not member.startswith(f"{name}/"):
                raise AssertionError(f"`drome skill get {name}` wrote the entry {member}, not under {name}/")
            files[member[len(name) + 1:]] = data
    return files


# --- the MCP server


class Session:
    """`drome mcp`, started as `who` and initialized, for the steps that read it; stop() after."""

    def __init__(self, w, who=oa.OWNER):
        self.w = w
        self.server = frontdoor.Mcp([*oa.prefix(w, who), "--socket", str(w.drome.socket), "mcp"])

    def __enter__(self):
        try:
            self.server.start()
        except AssertionError:
            self.server.stop()
            raise
        return self.server

    def __exit__(self, *exc):
        self.server.stop()
        return False

    def stop(self):
        self.server.stop()


def resource_bytes(w, server, file_uri):
    """resources/read of `file_uri`: its one content's text as UTF-8, or its blob."""
    message = server.exchange("resources/read", {"uri": file_uri})
    if "error" in message:
        raise AssertionError(f"{not_built(w)}the MCP server refused resources/read of {file_uri}: "
                             f"{message['error']!r}")
    contents = (message.get("result") or {}).get("contents") or []
    if len(contents) != 1 or not isinstance(contents[0], dict):
        raise AssertionError(f"resources/read of {file_uri} answered {len(contents)} contents, not one: "
                             f"{str(contents)[:300]}")
    c = contents[0]
    if isinstance(c.get("text"), str):
        return c["text"].encode("utf-8")
    if isinstance(c.get("blob"), str):
        return base64.b64decode(c["blob"])
    raise AssertionError(f"resources/read of {file_uri} answered neither text nor blob: {c!r}")


def call_tool(w, server, tool, arguments):
    if tool not in (server.tools or {}):
        raise AssertionError(f"{not_built(w)}the MCP server offers no tool {tool}; it offers "
                             f"{sorted(server.tools or {})}")
    return server.call(tool, arguments)


def read_mcp(w, name, paths):
    """{path: bytes}, each of `paths` read from the MCP server's resources as the owner."""
    with Session(w) as server:
        return {p: resource_bytes(w, server, uri(name, p)) for p in paths}


def tool_names(w, who=oa.OWNER):
    with Session(w, who) as server:
        return dict(server.tools or {})


# --- what a file holds


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def digest_matches(digest, data):
    return digest == f"sha256:{sha256_hex(data)}"


def frontmatter(text):
    """The YAML frontmatter `text` starts with, parsed, or an AssertionError saying what it lacks."""
    lines = text.splitlines()
    if not lines or lines[0].rstrip() != "---":
        raise AssertionError(f"SKILL.md does not start with a line \"---\": it starts {text[:80]!r}")
    for i, line in enumerate(lines[1:], 1):
        if line.rstrip() == "---":
            block = "\n".join(lines[1:i])
            break
    else:
        raise AssertionError("SKILL.md's frontmatter has no closing line \"---\"")
    try:
        doc = yaml.safe_load(block)
    except yaml.YAMLError as e:
        raise AssertionError(f"SKILL.md's frontmatter is not YAML: {e}") from None
    if not isinstance(doc, dict):
        raise AssertionError(f"SKILL.md's frontmatter is {type(doc).__name__}, not a mapping: {block[:200]!r}")
    return doc


HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
BACKTICKS = re.compile(r"`([^`\n]+)`")


def body_of(text):
    """The text after the frontmatter, outside fenced code blocks, as its lines."""
    lines = text.splitlines()
    if lines and lines[0].rstrip() == "---":
        for i, line in enumerate(lines[1:], 1):
            if line.rstrip() == "---":
                lines = lines[i + 1:]
                break
    return lines


def uses(text):
    """The list under "What this skill uses", as (tools, commands, items): each item's first text in
    backticks, a command when it starts `drome `."""
    lines, start = body_of(text), None
    for i, line in enumerate(lines):
        m = HEADING.match(line)
        if m and len(m.group(1)) == 2 and m.group(2).strip() == USES:
            start = i + 1
            break
    if start is None:
        raise AssertionError(f"SKILL.md has no level-2 heading \"{USES}\"")
    tools, commands, items = [], [], []
    for line in lines[start:]:
        if HEADING.match(line):
            break
        m = ITEM.match(line)
        if not m:
            continue
        items.append(m.group(1))
        ticked = BACKTICKS.search(m.group(1))
        if not ticked:
            continue
        name = ticked.group(1).strip()
        (commands if name.startswith("drome ") else tools).append(name)
    if not items:
        raise AssertionError(f"SKILL.md's \"{USES}\" is followed by no list")
    return tools, commands, items


LEVEL_2 = re.compile(r"^##(?!#)\s+(.*?)\s*#*\s*$")


def under(text, heading):
    """The lines of `text` after the level-2 heading `## heading` up to the next level-2 heading,
    or an AssertionError if it has no such heading."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = LEVEL_2.match(line)
        if m and m.group(1).strip() == heading:
            out = []
            for rest in lines[i + 1:]:
                if LEVEL_2.match(rest):
                    break
                out.append(rest)
            return out
    found = [m.group(1).strip() for m in map(LEVEL_2.match, lines) if m]
    raise AssertionError(f"SKILL.md has no level-2 heading \"{heading}\"; its level-2 headings are {found}")


def section(text, heading):
    """The lines after the heading `heading`, of any level, up to the next heading of the same or a
    higher level; None when the text has no such heading. Fenced blocks are passed over."""
    lines, fenced, start, level = text.splitlines(), False, None, None
    out = []
    for line in lines:
        if line.strip().startswith("```"):
            fenced = not fenced
        m = None if fenced else HEADING.match(line)
        if start is None:
            if m and m.group(2).strip() == heading:
                start, level = True, len(m.group(1))
            continue
        if m and len(m.group(1)) <= level:
            break
        out.append(line)
    return out if start else None


# --- area 5.32: the text under a heading as one line, and the manifest it holds


def one_line(text):
    """`text` with each line break, and the spaces around it, as one space."""
    return re.sub(r" *\r?\n *", " ", text)


def ticked(text):
    """Every text in backticks of `text`, as a set."""
    return {m.group(1) for m in BACKTICKS.finditer(text)}


YAML_FENCE = re.compile(r"^( *)```ya?ml *$")


def yaml_block(lines):
    """The one fenced YAML block of `lines`, as its text, its fence's indentation taken off each
    line; an AssertionError when there is none, more than one, or one that does not close."""
    blocks, indent, held = [], None, []
    for line in lines:
        if indent is None:
            m = YAML_FENCE.match(line)
            if m:
                indent, held = len(m.group(1)), []
        elif line.strip() == "```":
            blocks.append("\n".join(held) + "\n")
            indent = None
        else:
            lead = len(line) - len(line.lstrip(" "))
            held.append(line[min(lead, indent):])
    if indent is not None:
        raise AssertionError("a YAML block of the text does not close")
    if len(blocks) != 1:
        raise AssertionError(f"the text holds {len(blocks)} YAML blocks, not one")
    return blocks[0]


NAME_BLANK, FOR_BLANK = "<name>", "<what it is for>"


def filled(block, name, description):
    """`block` with its two blanks filled in, as the session does."""
    missing = [b for b in (NAME_BLANK, FOR_BLANK) if b not in block]
    if missing:
        raise AssertionError(f"the YAML block has no {' and no '.join(missing)} to fill in: {block!r}")
    return block.replace(NAME_BLANK, name).replace(FOR_BLANK, description)


def one_manifest(text):
    """The one manifest the YAML `text` holds, parsed; an AssertionError when it holds another number
    or no mapping."""
    try:
        docs = list(yaml.safe_load_all(text))
    except yaml.YAMLError as e:
        raise AssertionError(f"the filled-in block is not YAML: {e}: {text!r}") from None
    if len(docs) != 1 or not isinstance(docs[0], dict):
        raise AssertionError(f"the filled-in block holds {len(docs)} documents, not one manifest: {text!r}")
    return docs[0]


def drome_commands(text):
    """Every text in backticks in SKILL.md that starts `drome `, fenced blocks included."""
    return [m.group(1).strip() for m in BACKTICKS.finditer(text) if m.group(1).strip().startswith("drome ")]


def command_words(command):
    """A command's words up to the first `<` or `[`, spaces collapsed: `drome secret set`."""
    cut = re.split(r"[<\[]", command, maxsplit=1)[0]
    return " ".join(cut.split())


def in_usage(command, usage):
    words = command_words(command)
    return bool(words) and words in " ".join(usage.split())


def usage(w):
    """What `drome` prints with no arguments, standard output and error together."""
    try:
        out = subprocess.run([*oa.prefix(w, oa.OWNER)], capture_output=True, timeout=USAGE_WAIT,
                             stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AssertionError(f"`drome` with no arguments could not be run: {type(e).__name__}: {e}") from None
    return (out.stdout + b"\n" + out.stderr).decode("utf-8", "replace")


# --- the endpoint


class ClosedPort:
    """A port of the host's loopback held bound and never listened on: a connection to it is
    refused, and no one else is given it until stop()."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.endpoint = f"http://127.0.0.1:{self.port}/v1"

    def stop(self):
        try:
            self.sock.close()
        except OSError:
            pass


def server(w, **listing):
    """The scenario's test model server, started once, its GET /models set as `listing` says
    (tm's control `models`): its endpoint becomes the one the scenario asks."""
    d = w.doubles.get(SERVER)
    if d is None:
        d = w.doubles[SERVER] = control.model()
    d.control("models", listing)
    state(w)["url"] = d.endpoint
    return d


def closed_port(w):
    port = ClosedPort()
    w.listeners.append(port)
    state(w)["url"] = port.endpoint
    return port


def listings(w):
    """Every GET /models the scenario's server received, or [] where there is none."""
    d = w.doubles.get(SERVER)
    return d.control("listings")["listings"] if d is not None else []


def ask(w, who, surface, secret=None, project=None):
    """`who` asks the scenario's endpoint what it serves through `surface`, naming `secret` of
    `project` when given: {"surface", "refused", "answer", "texts"}, `texts` every text it wrote."""
    url = state(w).get("url")
    if url is None:
        raise AssertionError("the scenario set up no endpoint to ask")
    if surface == "the CLI":
        args = ["endpoint-models", url] + (["--credential", secret] if secret else []) + (
            ["--project", project] if project else [])
        got = oa.cli(w, who, *args)
        texts = [got["stdout"], got["stderr"]]
        out = answer(w, surface, "endpoint-models", got)
    elif surface == "the MCP server":
        arguments = {"url": url}
        if secret:
            arguments["credential"] = secret
        if project:
            arguments["project"] = project
        with Session(w, who) as s:
            got = call_tool(w, s, "endpoint_models", arguments)
            texts = [got["text"], s.stderr()]
        out = answer(w, surface, "endpoint_models", got)
    else:
        raise AssertionError(f"the scenario has no surface {surface}: {', '.join(SURFACES)}")
    out.update(texts=texts, who=who, secret=secret, project=project)
    state(w)["asked"].append(out)
    return out


def answer(w, surface, command, got):
    """oa.answer, with this area's not-built message."""
    try:
        return oa.answer(w, surface, command, got)
    except AssertionError as e:
        raise AssertionError(f"{not_built(w)}{e}") from None


def last_asked(w):
    got = state(w)["asked"]
    if not got:
        raise AssertionError("the scenario asked no endpoint what it serves")
    return got[-1]


def refused_with(w, got, code):
    """`got`, a surface's answer, is a refusal naming `code`."""
    text = json.dumps(got["answer"], ensure_ascii=False)
    assert got["refused"] and code in text, (
        f"{not_built(w)}{got['surface']} answered {'a refusal' if got['refused'] else 'a success'}, "
        f"{text[:400]}; the scenario expects it refused {code}")


def contains_value(texts, value):
    """Which of `texts` hold `value` in an encoding support/projects.py knows."""
    found = []
    for t in texts:
        if isinstance(t, (bytes, bytearray)):
            t = bytes(t).decode("utf-8", "replace")
        if any(e in (t or "") for e in pj.encodings(value)):
            found.append(t)
    return found


# --- a Secret from standard input


def ending_of(text):
    """The line ending a scenario writes as `\\r\\n`, as its bytes."""
    return text.replace("\\r", "\r").replace("\\n", "\n").encode()


def secret_set(w, who, args, stdin):
    """`drome <args>` as `who`, `stdin` piped to it: what it answered, with its texts."""
    got = frontdoor.cli_bytes(oa.prefix(w, who), w.drome.socket, *args, stdin=stdin)
    stdout = got["stdout"].decode("utf-8", "replace")
    stderr = got["stderr"].decode("utf-8", "replace")
    try:
        doc = json.loads(stdout)
    except ValueError:
        doc = None
    if doc is None or got["status"] not in (0, 1):
        raise AssertionError(f"{not_built(w)}`drome {' '.join(args)}` exited {got['status']} and printed "
                             f"{stdout[-300:]!r}, not the API's JSON answer: {stderr.strip()[-300:]!r}")
    out = {"status": got["status"], "answer": doc, "texts": [stdout, stderr]}
    state(w)["set"].append(out)
    return out


SECRET_WORDS = ("secret", "value")


def tools_taking_a_secret(tools):
    """The tools whose name speaks of a secret, or whose arguments include one named for a secret or
    a value: what a tool that sets a Secret would take."""
    found = []
    for name, t in tools.items():
        props = ((t or {}).get("inputSchema") or {}).get("properties") or {}
        if "secret" in name.lower() or any(any(word in p.lower() for word in SECRET_WORDS) for p in props):
            found.append(name)
    return found


# --- area 5.20, specs-academia-pin-v1: drome-train-model is academia's (FS-595)
#
# - "A drome with no Tool installed" is the scenario's own, read through the API: `objects` of the
#   kind Tool lists none.
# - "academia is installed from the image the pin names" is area 11.3's installation by the owner
#   (support/plugins.py, installed), of the image support/academia.py takes from the pin and the
#   command `academia serve`, named `academia`.
# - "The bytes academia serves" are what `academia serve`, started from the same image on the test
#   host as area 10.8 starts it (support/academia_tools.py, serve), answers to `resources/read` of
#   each file the entry lists.

ACADEMIA_TOOL = "academia"
ACADEMIA_COMMAND = ("academia", "serve")


def tools_installed(w):
    """The names of the Tools the scenario's drome holds, through the API."""
    fn = getattr(w.api.raw, "objects", None)
    if fn is None:
        raise AssertionError("not implemented: the client has no objects()")
    got = fn(kind="Tool")
    listed = got.get("objects") if isinstance(got, dict) else got
    if not isinstance(listed, list):
        raise AssertionError(f"objects(kind=Tool) answered {got!r}")
    return sorted({o.get("name") or (o.get("metadata") or {}).get("name") for o in listed if isinstance(o, dict)})


def install_academia(w):
    from support import academia as ac
    from support import installs as ins
    answer = ins.installed(w, image=ac.image_ref(), command=list(ACADEMIA_COMMAND), name=ACADEMIA_TOOL)
    state(w)["academia"] = {"tool": answer.get("tool") or ACADEMIA_TOOL, "answer": answer}
    return answer


def answered_entry(w, name):
    """The entry of `name` the tool `skills` answered last."""
    got = state(w).get("answered")
    if got is None:
        raise AssertionError("the tool skills was not called before this step")
    want = uri(name)
    found = [e for e in (got or {}).get("skills") or [] if isinstance(e, dict) and e.get("uri") == want]
    if len(found) != 1:
        raise AssertionError(f"the tool skills answers {len(found)} entries of {want}: "
                             f"{[e.get('uri') for e in (got or {}).get('skills') or [] if isinstance(e, dict)]}")
    state(w)["answered entry"] = name
    return found[0]


def academia_files_problems(w, name, prefix, drome_session):
    """What differs between the files the entry of `name` lists and what academia serves under
    `prefix`: each file's digest and size in the entry, and drome's `resources/read` of it."""
    from support import academia_tools as at
    if prefix != f"skill://{name}/":
        raise AssertionError(f"the entry of {name} lists files under skill://{name}/, not {prefix}")
    entry = answered_entry(w, name)
    files = files_of(name, entry)
    client = at.serve(w)
    problems = []
    if "SKILL.md" not in files:
        problems.append(f"the entry lists {sorted(files)}, without SKILL.md")
    for path, listed in sorted(files.items()):
        file_uri = uri(name, path)
        got = client.ask("resources/read", {"uri": file_uri}, name=file_uri)
        contents = ((got.get("result") or {}).get("contents") or []) if got["error"] is None else []
        if len(contents) != 1 or not isinstance(contents[0], dict):
            problems.append(f"academia serve answered resources/read of {file_uri} {json.dumps(got['message'])[:300]}")
            continue
        c = contents[0]
        theirs = (c["text"].encode("utf-8") if isinstance(c.get("text"), str)
                  else base64.b64decode(c["blob"]) if isinstance(c.get("blob"), str) else None)
        if theirs is None:
            problems.append(f"academia serve answered {file_uri} with neither text nor blob")
            continue
        if not isinstance(listed, dict) or listed.get("digest") != f"sha256:{sha256_hex(theirs)}" \
                or listed.get("size") != len(theirs):
            problems.append(f"the entry gives {path} as {listed!r}; academia serves sha256:{sha256_hex(theirs)}, "
                            f"{len(theirs)} bytes")
        ours = resource_bytes(w, drome_session, file_uri)
        if ours != theirs:
            problems.append(f"drome's resources/read of {file_uri} gives {len(ours)} bytes, sha256:{sha256_hex(ours)}, "
                            f"not academia's")
    return problems
