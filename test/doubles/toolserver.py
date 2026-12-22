# SPDX-License-Identifier: Apache-2.0
"""The test tool server of section 10 (BEHAVIOUR-SPECS.md, 10.1 to 10.7; specs/TOOLS.md): an MCP
server on the Streamable HTTP transport that keeps every rule of TOOLS.md, T-1 to T-12 and T-14,
with one switch for each rule that breaks it alone, a legacy mode, and a record of every request.

    python toolserver.py            prints {"port": n}, then serves on 127.0.0.1:n

drome reaches it as mcp://127.0.0.1:n/mcp, and its artifact routes under /mcp/artifacts/<hex>.
It lists `probe`, which answers in the call, and `slow`, whose run it keeps as a task of the
extension io.modelcontextprotocol/tasks for a client that declares it. Each echoes the arguments
it received in its result's structuredContent, under "arguments"; the result's text is that
object serialized, or the text a step scripted, which the object then holds under "text".

Modes (control `mode {"mode"}`):
    modern    MCP's revision 2026-07-28: no initialize, every request carrying its version; and,
              by T-14, the revision before for a client that opens with initialize at
              2025-06-18: the handshake, then tools/list and tools/call under its session, each
              call answered as the modern call that declares no tasks is
    legacy    2025-06-18 alone, opened with initialize; 400 with an empty body to a request with
              no session, as a server from before the modern revision answers one
    neither   the JSON-RPC error -32022 to every modern request, supporting only "2027-01-01"

Control, JSON over POST /control/<name>, beside common.py's:
    break {"rule": "T-n" | null}     breaks that rule alone (BREAKS below says how); "T-4d"
                                     lists `probe` with no description
    listing {"tools": [...]}         what tools/list answers; listings -> {"listings": n}
    script {"results": [...], "then": s}   the text of probe's 1st, 2nd... result
    error {"text", "class"}          probe answers isError with that text, and with a class
                                     _meta["drome/class"]; {} takes it back
    artifact_out {"field", "bytes", "fault"}   each result names at `field` an artifact of that
                                     many bytes the server made, served by GET; fault "404"
                                     serves none, "other" serves other bytes; {} takes it back;
                                     with "textBytes" n the result's text is n bytes of free
                                     text beside the structured content, which does not hold it
    put_status {"status": n}         every PUT of an artifact is answered n, nothing stored
    task {...}                       the plan of every task made from now on:
                                       pollIntervalMs  the task's own, left out when absent
                                       gets [..]       what the 1st, 2nd... tasks/get answers:
                                                       {"status", "statusMessage", "error",
                                                       "rpcError": code, "inputRequests"}
                                       then {...}      what every later one answers; without it,
                                                       {"status": "completed"}
                                       workSeconds n   "working" until n seconds after the call
                                       hold true       "working" until control `end`
    end {"status": "completed"}      ends every held task with that status
    artifacts                        {"artifacts": {hex: size}} of what it holds, and "named", the
                                     digests its results named, in order
    received                         every request, in order: {"http", "path", "headers" (lower
                                     case), "method", "id", "meta", "name", "arguments",
                                     "taskId", "declaresTasks", "idempotencyKey", "session",
                                     "protocolVersion" (an initialize's), "uri" (a
                                     resources/read's), "held" (a tools/call's: for each artifact
                                     its arguments name, the bytes the server held of it when
                                     the call arrived, or null),
                                     "authorization", "status", "code", "resultType", "at",
                                     "answeredAt"}, a PUT with "body_sha256" and "body_bytes"

From section 11 (BEHAVIOUR-SPECS.md, 11.1 to 11.6; specs/TOOLS.md, T-15 and T-16) the same server
is also what a tool brings, and `kit`, a server of several calls:

- **Resources.** It lists and serves the template `drome://tool.yaml`, naming itself `probe-kit`
  with the calls `probe` and `slow`, of class `reads`, and the skill `skill://probe-kit/SKILL.md`,
  to `resources/list` and `resources/read`, in either revision. Switched off, it answers both
  with method not found, as a server that brings neither does.
- **Any tool it lists is answered** as `probe` is, and a tool named among `long` (`slow`, unless
  a step says otherwise) is kept as a task.

    resources {"on": bool}           serves its resources, or none
    template {"text": s}             the text `drome://tool.yaml` reads as; {} takes it back
    skills {"skills": {name: {path: text}}}   the skills served, each file under
                                     skill://<name>/<path>; {} takes it back
    break {"rule": "T-15:<way>" | "T-16:<way>"}   breaks T-15 or T-16 alone, each in one of the
                                     ways BS-882 names (BREAKS below)
    long {"names": [...]}            the tools whose run is kept as a task
    delay {"seconds": s}             silent for s seconds before each tools/call's answer
    error {"text", "class", "name", "match"}   as above, for the tool `name` (`probe` unless
                                     given), or with "match" {k: v} for any call whose arguments
                                     hold every k: v
    artifact_out {..., "name"}       as above, for results of the tool `name` alone when given
    task {..., "statusMessage"}      with workSeconds: what a working task says

From section 12 (BEHAVIOUR-SPECS.md, 12.1; specs/TOOLS.md, T-17) it is also `judge-tool`, a server
whose call judges: a tool it lists answers the verdict a step scripted for it, in place of the
echo of what it received, in the call's answer and as the result of its task alike.

    verdict {"name", "structured", "text"}   every result of the tool `name` holds exactly that
                                     structuredContent, or none when it is absent, and that
                                     text, or the structured content serialized; {"name"} alone
                                     takes it back, and {} every one
    content {"hex"}                  {"base64"} of the artifact it holds under that digest, as it
                                     was sent, or {"base64": null}

From batch artifact-read (BEHAVIOUR-SPECS.md, 11.5, BS-996 to BS-998; FS-997 to FS-999) the
artifact a result names is of a kind a step chooses (`made_bytes` below):

    artifact_out {..., "kind"}       "jpeg", "png", "gif" or "webp": a picture of exactly "bytes"
                                     bytes, told by its first bytes and not UTF-8; "binary": that
                                     many bytes that are neither UTF-8 nor a picture; without it,
                                     text, as before
    artifact_out {..., "text": s}    the artifact is exactly the text s, whatever "bytes" says

From batch fixes-19 (BEHAVIOUR-SPECS.md, 10.1, BS-948 and BS-949; FS-955, FS-956) it always
**checks `Mcp-Name`**, whatever the scenario, so that each area's scenarios find a request without
it: a request of the modern revision whose method is one of NAMED is answered the status 400 and
the error -32020 when it has no such header, or more than one, or its value, decoded, is not the
field of its params NAMED gives. A value is decoded as FS-956 has it (`decoded_name`). The older
revision has no such header, and a request in another version is answered by T-3 first. Such a
request is recorded, as every one is, with "code" -32020, and does nothing else.

    task {..., "taskId": s}          the id of the next task made, when no task has it yet
"""
import base64
import hashlib
import json
import re
import struct
import threading
import time
import uuid
import zlib

try:
    from .common import Double, Handler, serve
except ImportError:  # run as a script
    from common import Double, Handler, serve

MODERN = "2026-07-28"
LEGACY = "2025-06-18"
OTHER = "2027-01-01"
V = "io.modelcontextprotocol/protocolVersion"
CAPS = "io.modelcontextprotocol/clientCapabilities"
INFO = "io.modelcontextprotocol/clientInfo"
TASKS = "io.modelcontextprotocol/tasks"
KEY = "drome/idempotencyKey"
CLASS = "drome/class"
ROOT = "/mcp"
ARTIFACTS = ROOT + "/artifacts/"
HELD_OPEN = 60.0      # how long the switch T-6 holds the long call open
STEP = 0.2            # how long the conforming `slow` works, in a call that is no task
TERMINAL = ("completed", "failed", "cancelled")
SLOW_TOOL = "slow"
BREAKS = {
    "T-1": "answers 400 to a request with no session",
    "T-2": "answers server/discover with method not found",
    "T-3": "answers a request in another version as if it spoke it",
    "T-4": "lists probe with an input schema of type string",
    "T-4d": "lists probe with no description",
    "T-5": "answers tools/call with no result type",
    "T-6": "holds the long call open for 60 seconds",
    "T-7": "answers a task to a call that declared no tasks",
    "T-8": "answers a second task to the call sent again with the same key",
    "T-9": "leaves the task working after tasks/cancel",
    "T-10": "gives a working task a lifetime of 60,000 ms",
    "T-11": "answers that it cannot find the artifact it was sent",
    "T-12": "stores a PUT whose body does not match its digest",
    "T-14": "answers initialize at 2025-06-18 with the error -32022",
    "T-15:not-yaml": "serves a template that is not YAML",
    "T-15:no-calls": "serves a template with no calls",
    "T-15:endpoint": "serves a template that names an endpoint",
    "T-15:credential": "serves a template that names a credential",
    "T-15:no-compensation": "serves a template whose call write, of class acts, names no compensation",
    "T-15:absent": "serves a template listing the call absent, which it does not list as a tool",
    "T-16:name": "serves a skill probe-kit whose frontmatter's name is other",
    "T-16:no-frontmatter": "serves a skill probe-kit with no frontmatter",
}
TEMPLATE_URI = "drome://tool.yaml"
KIT = "probe-kit"
HEAD = "apiVersion: drome/v0\nkind: Tool\nmetadata: {name: probe-kit}\nspec:\n"
CALLS = "  calls:\n    probe: {class: reads}\n    slow: {class: reads}\n"
TEMPLATES = {
    None: HEAD + CALLS,
    "T-15:not-yaml": "apiVersion: drome/v0\nkind: Tool\nspec: {calls: [unclosed\n\t- : }\n",
    "T-15:no-calls": HEAD + "  {}\n",
    "T-15:endpoint": HEAD + "  endpoint: mcp://127.0.0.1:9/mcp\n" + CALLS,
    "T-15:credential": HEAD + "  credential: probe-key\n" + CALLS,
    "T-15:no-compensation": HEAD + CALLS + "    write: {class: acts, riskClass: send-outside}\n",
    "T-15:absent": HEAD + CALLS + "    absent: {class: reads}\n",
}
SKILL_BODY = ("# probe-kit\n\nThe test tools of drome's behaviour tests: call `probe-kit.probe` with any "
              "`id`, and `probe-kit.slow` for a run that is kept as a task.\n")
SKILL = ("---\nname: probe-kit\ndescription: How to call the test tools probe and slow of drome's "
         "behaviour tests.\n---\n" + SKILL_BODY)
SKILLS = {
    "T-16:name": ("---\nname: other\ndescription: How to call the test tools probe and slow of drome's "
                  "behaviour tests.\n---\n" + SKILL_BODY),
    "T-16:no-frontmatter": SKILL_BODY,
}
NOT_FOUND = -32002    # MCP's "Resource not found"
HEADER_MISMATCH = -32020   # a header that is missing, or is not what the body says
# FS-955: the methods whose requests carry Mcp-Name, and the field of their params it holds.
NAMED = {"tools/call": "name", "resources/read": "uri", "tasks/get": "taskId", "tasks/cancel": "taskId"}
ENCODED = re.compile(r"=\?base64\?(.*)\?=")


def plain_name(value):
    """Whether a header holds `value` as it is (FS-956)."""
    return (all(" " <= c <= "~" for c in value) and value == value.strip(" ")
            and not ENCODED.fullmatch(value))


def encoded_name(value):
    """`value` as Mcp-Name holds it (FS-956)."""
    if plain_name(value):
        return value
    return f"=?base64?{base64.b64encode(value.encode('utf-8')).decode()}?="


def decoded_name(raw):
    """The value a received Mcp-Name holds (FS-956), or None when it is neither printable ASCII nor
    base64 of UTF-8 text. White space around a header's value is no part of it, as HTTP has it."""
    raw = raw.strip(" \t")
    if not all(" " <= c <= "~" for c in raw):
        return None
    m = ENCODED.fullmatch(raw)
    if m is None:
        return raw
    try:
        data = base64.b64decode(m.group(1), validate=True)
        # Its unused bits are zero, as the one encoding of those bytes has them.
        return data.decode("utf-8") if base64.b64encode(data).decode() == m.group(1) else None
    except ValueError:
        return None


def media_type(uri):
    if uri == TEMPLATE_URI or uri.endswith((".yaml", ".yml")):
        return "application/yaml"
    return "text/markdown" if uri.endswith(".md") else "text/plain"


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + ".000Z"


def named_artifacts(value, out=None):
    """Every {"artifact": "sha256:<hex>", "bytes": n} in `value`, at any depth."""
    out = [] if out is None else out
    if isinstance(value, dict):
        a = value.get("artifact")
        if isinstance(a, str) and a.startswith("sha256:") and "bytes" in value:
            out.append(value)
        else:
            for v in value.values():
                named_artifacts(v, out)
    elif isinstance(value, list):
        for v in value:
            named_artifacts(v, out)
    return out


# --- the artifacts it makes (batch artifact-read)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
KINDS = ("jpeg", "png", "gif", "webp", "binary")


def filler(n, seed):
    """`n` bytes of the caller's own that are not UTF-8 wherever they are cut: 0xFF, which no
    UTF-8 text holds, before each copy of `seed`."""
    block = b"\xff" + seed
    return (block * (n // len(block) + 1))[:n]


def png_chunk(tag, body):
    return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))


def png(n, seed):
    """A whole PNG picture, one grey pixel, of exactly `n` bytes: what is over is one private
    ancillary chunk, `prVt`, which a reader skips."""
    head = PNG_SIGNATURE + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
    tail = png_chunk(b"IDAT", zlib.compress(b"\x00\x00")) + png_chunk(b"IEND", b"")
    over = n - len(head) - len(tail) - 12
    if over < 1:
        raise ValueError(f"a PNG of {n} bytes is too small")
    return head + png_chunk(b"prVt", filler(over, seed)) + tail


def gif(n, seed):
    """A whole GIF picture, one pixel, of exactly `n` bytes: what is over is one comment
    extension, in sub-blocks of at most 255 bytes."""
    head = b"GIF89a" + struct.pack("<HHBBB", 1, 1, 0x80, 0, 0) + b"\x00\x00\x00\xff\xff\xff"
    tail = b"\x2c" + struct.pack("<HHHHB", 0, 0, 1, 1, 0) + b"\x02\x02\x4c\x01\x00" + b"\x3b"
    over = n - len(head) - len(tail) - 3          # the comment's introducer and its terminator
    if over < 2:
        raise ValueError(f"a GIF of {n} bytes is too small")
    sizes = [255] * (over // 256)
    last = over % 256
    if last == 1:                                  # a sub-block holds at least one byte
        sizes[-1:] = [127, 128]
    elif last:
        sizes.append(last - 1)
    data, blocks = filler(sum(sizes), seed), []
    for k in sizes:
        blocks.append(bytes([k]) + data[:k])
        data = data[k:]
    return head + b"\x21\xfe" + b"".join(blocks) + b"\x00" + tail


def jpeg(n, seed):
    """`n` bytes framed as a JPEG file: the start of image, a JFIF header, comment segments
    holding what is over, and the end of image. It holds no scan: FS-997 tells a picture by its
    first bytes, and nothing here decodes one."""
    head = b"\xff\xd8" + b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    over = n - len(head) - 2
    if over < 4:
        raise ValueError(f"a JPEG of {n} bytes is too small")
    segments = []
    while over:
        take = min(over, 65537)                    # a segment: its marker, its length, 65533 bytes
        if 0 < over - take < 4:
            take -= 4
        segments.append(b"\xff\xfe" + struct.pack(">H", take - 2) + filler(take - 4, seed))
        over -= take
    return head + b"".join(segments) + b"\xff\xd9"


def webp(n, seed):
    """`n` bytes framed as a WebP file: RIFF's header naming WEBP, the extended header of a
    canvas of one pixel, and one chunk a reader skips holding what is over. It holds no image
    data, as `jpeg` holds none."""
    over = n - 12 - 18 - 8
    if over < 2 or over % 2:
        raise ValueError(f"a WebP of {n} bytes cannot be framed: its size is odd or too small")
    return (b"RIFF" + struct.pack("<I", n - 8) + b"WEBP"
            + b"VP8X" + struct.pack("<I", 10) + bytes(10)
            + b"FILL" + struct.pack("<I", over) + filler(over, seed))


def made_bytes(kind, n, seed):
    """The `n` bytes of an artifact of `kind`, the caller's own by `seed`."""
    if kind == "binary":
        return b"\x00" + filler(n - 1, seed)
    return {"jpeg": jpeg, "png": png, "gif": gif, "webp": webp}[kind](n, seed)


class ToolServer(Double):
    def __init__(self):
        super().__init__()
        self.mode = "modern"
        self.broken = None
        self.listing = None
        self.lists = 0
        self.results, self.then = [], None
        self.error = None
        self.artifact_out = None
        self.put_status = None
        self.plan = {}
        self.tasks = {}        # a task's id: its state
        self.by_key = {}       # an idempotency key: its task's id
        self.store = {}        # hex: bytes
        self.named = []        # the digests of the artifacts its results named, in order
        self.sessions = set()
        self.calls = 0         # probe's calls answered, for `script`
        self.ended = threading.Event()
        self.end_status = "completed"
        # Section 11: what a tool brings, and a server of several calls.
        self.resources_on = True
        self.template = None   # the template's text, when a step set it
        self.skills = None     # {name: {path: text}}, when a step set them
        self.long = {SLOW_TOOL}
        self.delay = 0.0
        # Section 12: a call that judges.
        self.verdicts = {}     # a tool's name: {"structured", "text"}, what its results hold

    def control(self, path, body):
        body = body or {}
        with self.lock:
            if path == "resources":
                self.resources_on = bool(body.get("on", True))
                return {}
            if path == "template":
                self.template = body.get("text")
                return {}
            if path == "skills":
                got = body.get("skills")
                self.skills = None if got is None else {n: dict(files) for n, files in got.items()}
                return {}
            if path == "long":
                self.long = set(body.get("names") or [])
                return {}
            if path == "delay":
                self.delay = float(body.get("seconds") or 0)
                return {}
            if path == "mode":
                self.mode = body["mode"]
                return {}
            if path == "break":
                rule = body.get("rule")
                if rule is not None and rule not in BREAKS:
                    raise ValueError(f"no switch {rule}")
                self.broken = rule
                return {}
            if path == "listing":
                self.listing = list(body.get("tools") or [])
                return {}
            if path == "listings":
                return {"listings": self.lists}
            if path == "script":
                self.results, self.then = list(body.get("results") or []), body.get("then")
                return {}
            if path == "error":
                self.error = dict(body) if body.get("text") is not None else None
                return {}
            if path == "artifact_out":
                if body.get("kind") is not None and body["kind"] not in KINDS:
                    raise ValueError(f"artifact_out's kind is one of {KINDS}, not {body['kind']!r}")
                self.artifact_out = dict(body) if body.get("field") else None
                return {}
            if path == "put_status":
                self.put_status = body.get("status")
                return {}
            if path == "task":
                self.plan = dict(body)
                return {}
            if path == "end":
                self.end_status = body.get("status") or "completed"
                self.ended.set()
                return {}
            if path == "artifacts":
                return {"artifacts": {h: len(b) for h, b in self.store.items()}, "named": list(self.named)}
            if path == "tasks":
                return {"tasks": {t: {k: v for k, v in s.items() if k != "plan"}
                                  for t, s in self.tasks.items()}}
            if path == "release":
                self.ended.set()
                return {}
            if path == "verdict":
                if not body.get("name"):
                    self.verdicts = {}
                elif "structured" in body or "text" in body:
                    self.verdicts[body["name"]] = {"structured": body.get("structured"),
                                                   "text": body.get("text")}
                else:
                    self.verdicts.pop(body["name"], None)
                return {}
            if path == "content":
                data = self.store.get(str(body.get("hex") or ""))
                return {"base64": None if data is None else base64.b64encode(data).decode()}
        return super().control(path, body)

    # --- what it lists

    def tools(self):
        if self.listing is not None:
            return json.loads(json.dumps(self.listing))
        probe = {"name": "probe", "description": "Reads one probe and answers what it was given. "
                 "Give `id`, any string, to tell one reading from another.",
                 "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}}}
        slow = {"name": "slow", "description": "Runs for as long as its work takes and answers "
                "what it was given; a client that declares tasks is answered with a task.",
                "inputSchema": {"type": "object"}}
        if self.broken == "T-4":
            probe["inputSchema"] = {"type": "string"}
        if self.broken == "T-4d":
            del probe["description"]
        if self.broken == "T-15:no-compensation":
            # The call its template lists is one it serves, so that the rule is broken in that
            # way alone.
            return [probe, slow, {"name": "write", "description": "Writes what it is given, and "
                                  "answers it.", "inputSchema": {"type": "object"}}]
        return [probe, slow]

    # --- what it brings (T-15, T-16)

    def served(self):
        """{uri: text} of the resources it serves now; the caller holds the lock."""
        out = {TEMPLATE_URI: self.template if self.template is not None
               else TEMPLATES.get(self.broken, TEMPLATES[None])}
        skills = self.skills if self.skills is not None else {
            KIT: {"SKILL.md": SKILLS.get(self.broken, SKILL)}}
        for name, files in skills.items():
            for path, text in files.items():
                out[f"skill://{name}/{path}"] = text
        return out

    def resource_list(self):
        return [{"uri": uri, "name": uri.rsplit("/", 1)[-1], "mimeType": media_type(uri)}
                for uri in self.served()]

    def resource_read(self, uri):
        text = self.served().get(uri)
        if text is None:
            return None
        return {"contents": [{"uri": uri, "mimeType": media_type(uri), "text": text}]}

    # --- results

    def made(self, n, fault=None, kind=None, text=None):
        """An artifact of `n` bytes of the server's own, held for GET unless `fault` says not:
        text, or of `kind` (KINDS), or exactly `text`."""
        if text is not None:
            data = text.encode()
        elif kind:
            data = made_bytes(kind, n, uuid.uuid4().bytes)
        else:
            data = (uuid.uuid4().hex.encode() * (n // 32 + 1))[:n]
        n = len(data)
        digest = hashlib.sha256(data).hexdigest()
        self.named.append(digest)
        if fault == "other":
            self.store[digest] = bytes(reversed(data))
        elif fault != "404":
            self.store[digest] = data
        return {"artifact": f"sha256:{digest}", "bytes": n}

    def result(self, name, arguments, text=None):
        """The CallToolResult of one call, without its resultType."""
        with self.lock:
            sent = named_artifacts(arguments)
            missing = [a["artifact"] for a in sent
                       if len(self.store.get(a["artifact"][7:], b"")) != a.get("bytes")]
            if sent and (missing or self.broken == "T-11"):
                which = (missing or [sent[0]["artifact"]])[0]
                return {"content": [{"type": "text", "text": f"artifact {which} not found"}],
                        "isError": True, "_meta": {CLASS: "transient"}}
            if self.error and self.errs(name, arguments):
                out = {"content": [{"type": "text", "text": self.error["text"]}], "isError": True}
                if self.error.get("class"):
                    out["_meta"] = {CLASS: self.error["class"]}
                return out
            if name in self.verdicts:
                v = self.verdicts[name]
                said = v["text"] if v.get("text") is not None else json.dumps(v.get("structured"), sort_keys=True)
                out = {"content": [{"type": "text", "text": said}], "isError": False}
                if v.get("structured") is not None:
                    out["structuredContent"] = json.loads(json.dumps(v["structured"]))
                return out
            structured = {"arguments": arguments, "tool": name}
            if self.artifact_out and self.artifact_out.get("name") in (None, name):
                structured[self.artifact_out["field"]] = self.made(
                    int(self.artifact_out.get("bytes") or 1024), self.artifact_out.get("fault"),
                    self.artifact_out.get("kind"), self.artifact_out.get("text"))
            elif sent and name in self.long:
                # What the tool made of what it was sent: as many bytes of its own (T-11).
                structured["made"] = self.made(int(sent[0]["bytes"]))
            if text is None:
                self.calls += 1
                n = self.calls
                text = (self.results[n - 1] if n <= len(self.results)
                        else self.then if self.then is not None else None)
            if text is not None:
                structured["text"] = text
            free = int((self.artifact_out or {}).get("textBytes") or 0)
            said = ("x" * free if free
                    else text if text is not None else json.dumps(structured, sort_keys=True))
            return {"content": [{"type": "text", "text": said}],
                    "structuredContent": structured, "isError": False}

    def errs(self, name, arguments):
        """Whether the scripted error answers this call: one of the tool it names, `probe` unless
        it names another, or, with a match, any call whose arguments hold it."""
        match = self.error.get("match")
        if match:
            args = arguments if isinstance(arguments, dict) else {}
            return all(args.get(k) == v for k, v in match.items())
        return name == (self.error.get("name") or "probe")

    def held_of(self, arguments):
        """For each artifact the arguments name, the bytes held of it now, or None."""
        with self.lock:
            return {a["artifact"][7:]: (len(self.store[a["artifact"][7:]])
                                        if a["artifact"][7:] in self.store else None)
                    for a in named_artifacts(arguments)}

    # --- tasks

    def new_task(self, name, arguments, key):
        with self.lock:
            if key and key in self.by_key and self.broken != "T-8":
                return self.tasks[self.by_key[key]], False
            tid = self.plan.get("taskId")
            if tid is None or tid in self.tasks:
                tid = uuid.uuid4().hex
            t = {"taskId": tid, "name": name, "arguments": arguments, "created": time.time(),
                 "createdAt": now(), "gets": 0, "status": "working", "plan": dict(self.plan),
                 "cancelled": False, "final": None}
            self.tasks[tid] = t
            if key:
                self.by_key[key] = tid
            return t, True

    def wire(self, t, extra=None):
        out = {"taskId": t["taskId"], "status": t["status"], "createdAt": t["createdAt"],
               "lastUpdatedAt": now(),
               "ttlMs": 60000 if self.broken == "T-10" and t["status"] == "working" else None}
        if t["plan"].get("pollIntervalMs") is not None:
            out["pollIntervalMs"] = t["plan"]["pollIntervalMs"]
        if t.get("statusMessage") is not None:
            out["statusMessage"] = t["statusMessage"]
        out.update(extra or {})
        return out

    def asked(self, t):
        """What tasks/get answers now: the task's fields, or {"rpcError": code}."""
        plan = t["plan"]
        if t["final"] is not None:
            return t["final"]
        t["gets"] += 1
        if t["cancelled"]:
            step = {"status": "cancelled"}
        elif "gets" in plan or "then" in plan:
            gets = plan.get("gets") or []
            step = gets[t["gets"] - 1] if t["gets"] <= len(gets) else plan.get("then") or {"status": "completed"}
        elif plan.get("hold"):
            step = {"status": self.end_status} if self.ended.is_set() else {
                "status": "working", "statusMessage": "held by the test"}
        elif plan.get("workSeconds") is not None:
            left = t["created"] + float(plan["workSeconds"]) - time.time()
            step = {"status": "completed"} if left <= 0 else {
                "status": "working",
                "statusMessage": plan.get("statusMessage") or f"{left:.0f} s of work left"}
        else:
            # Its own run: two steps of work, then done.
            step = ({"status": "working", "statusMessage": f"step {t['gets']} of 2"}
                    if t["gets"] <= 2 else {"status": "completed"})
        if step.get("rpcError") is not None:
            return {"rpcError": step["rpcError"]}
        t["status"] = step.get("status") or "working"
        t["statusMessage"] = step.get("statusMessage", t.get("statusMessage"))
        extra = {}
        if t["status"] == "completed":
            extra["result"] = dict(self.unlocked_result(t), resultType="complete")
        elif t["status"] == "failed":
            extra["error"] = step.get("error") or {"code": -32603, "message": "the task failed"}
        elif t["status"] == "input_required":
            extra["inputRequests"] = step.get("inputRequests") or {
                "q1": {"method": "elicitation/create",
                       "params": {"message": "Which one?", "requestedSchema": {"type": "object"}}}}
        got = self.wire(t, extra)
        if t["status"] in TERMINAL:
            t["final"] = got
        return got

    def unlocked_result(self, t):
        self.lock.release()
        try:
            return self.result(t["name"], t["arguments"], text=f"the result of the task {t['taskId']}")
        finally:
            self.lock.acquire()


class ToolHandler(Handler):
    # --- recording

    def entry(self, **more):
        e = {"http": self.command, "path": self.path,
             "headers": {k.lower(): v for k, v in self.headers.items()},
             "authorization": self.headers.get("Authorization")}
        e.update(more)
        self.double.record(e)
        return e

    def done(self, e, status, payload=None, headers=None):
        e["status"], e["answeredAt"] = status, time.time()
        if isinstance(payload, dict):
            if "error" in payload:
                e["code"] = payload["error"].get("code")
            elif isinstance(payload.get("result"), dict):
                e["resultType"] = payload["result"].get("resultType")
                if payload["result"].get("taskId"):
                    e["answeredTask"] = payload["result"]["taskId"]
                    e["answeredStatus"] = payload["result"].get("status")
        if payload is None:
            self.send_response(status)
            self.send_header("Content-Length", "0")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
        else:
            self.send_json(status, payload, headers)

    # --- the artifact routes (T-12)

    def artifact(self):
        if not self.path.startswith(ARTIFACTS):
            return False
        d = self.double
        digest = self.path[len(ARTIFACTS):]
        raw = self.body() if self.command == "PUT" else b""
        e = self.entry(artifact=digest)
        if self.command == "PUT":
            e["body_sha256"], e["body_bytes"] = hashlib.sha256(raw).hexdigest(), len(raw)
            with d.lock:
                refused = d.put_status
                ok = e["body_sha256"] == digest or d.broken == "T-12"
                if refused is None and ok:
                    d.store[digest] = raw
            self.done(e, refused if refused is not None else 200 if ok else 400)
            return True
        with d.lock:
            data = d.store.get(digest)
        if data is None:
            self.done(e, 404)
        elif self.command == "HEAD":
            e["status"], e["answeredAt"] = 200, time.time()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
        else:
            e["status"], e["answeredAt"] = 200, time.time()
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        return True

    def do_HEAD(self):
        if not self.artifact():
            self.done(self.entry(), 405, None, {"Allow": "POST"})

    def do_PUT(self):
        if not self.artifact():
            self.body()
            self.done(self.entry(), 405, None, {"Allow": "POST"})

    def do_GET(self):
        if not self.artifact():
            self.done(self.entry(), 405, None, {"Allow": "POST"})

    def do_DELETE(self):
        self.done(self.entry(), 405, None, {"Allow": "POST"})

    # --- MCP

    def do_POST(self):
        if self.handle_control():
            return
        raw = self.body()
        if self.path.rstrip("/") != ROOT:
            self.done(self.entry(), 404, {"error": f"no endpoint {self.path}"})
            return
        try:
            m = json.loads(raw or b"null")
        except ValueError:
            m = None
        if not isinstance(m, dict) or "method" not in m:
            self.done(self.entry(), 400, {"jsonrpc": "2.0", "id": None,
                                          "error": {"code": -32700, "message": "parse error"}})
            return
        params = m.get("params") if isinstance(m.get("params"), dict) else {}
        meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
        caps = meta.get(CAPS) if isinstance(meta.get(CAPS), dict) else {}
        e = self.entry(method=m["method"], id=m.get("id"), meta=meta, name=params.get("name"),
                       arguments=params.get("arguments"), taskId=params.get("taskId"),
                       declaresTasks=TASKS in (caps.get("extensions") or {}),
                       idempotencyKey=meta.get(KEY), session=self.headers.get("Mcp-Session-Id"),
                       protocolVersion=params.get("protocolVersion"), uri=params.get("uri"))
        d = self.double
        if m["method"] == "tools/call":
            e["held"] = d.held_of(params.get("arguments"))
        with d.lock:
            mode, broken = d.mode, d.broken
        legacy = mode == "legacy" or broken == "T-1"
        if "id" not in m:
            self.done(e, 202)
        elif legacy:
            self.legacy(e, m, params)
        else:
            self.modern(e, m, params, meta, mode, broken)

    def error(self, e, m, status, code, message, data=None):
        err = {"code": code, "message": message}
        if data is not None:
            err["data"] = data
        self.done(e, status, {"jsonrpc": "2.0", "id": m.get("id"), "error": err})

    def ok(self, e, m, result, headers=None):
        self.done(e, 200, {"jsonrpc": "2.0", "id": m.get("id"), "result": result}, headers)

    def handshake(self, e, m):
        """The older revision's `initialize`, answered with a session of its own."""
        d = self.double
        session = uuid.uuid4().hex
        with d.lock:
            d.sessions.add(session)
        self.ok(e, m, {"protocolVersion": LEGACY, "capabilities": {"tools": {"listChanged": False}},
                       "serverInfo": {"name": "drome-test-tools", "version": "1"}},
                {"Mcp-Session-Id": session})

    def in_session(self):
        d = self.double
        with d.lock:
            return self.headers.get("Mcp-Session-Id") in d.sessions

    def legacy(self, e, m, params):
        d = self.double
        method = m["method"]
        if method == "initialize":
            self.handshake(e, m)
            return
        if not self.in_session():
            self.done(e, 400)   # an empty body, and no JSON-RPC error of the modern revision
        else:
            self.older(e, m, params)

    def older(self, e, m, params):
        """A request of the older revision, under a session its handshake opened."""
        d = self.double
        method = m["method"]
        if method == "ping":
            self.ok(e, m, {})
        elif method == "tools/list":
            with d.lock:
                d.lists += 1
                tools = d.tools()
            self.ok(e, m, {"tools": tools})
        elif method == "tools/call":
            with d.lock:
                long, delay = params.get("name") in d.long, d.delay
            if delay:
                time.sleep(delay)
            if long:
                time.sleep(STEP)   # as the modern call that declares no tasks is answered (T-7, T-14)
            self.ok(e, m, d.result(params.get("name"), params.get("arguments")))
        elif method in ("resources/list", "resources/read"):
            self.resources(e, m, params, 200, {})
        else:
            self.error(e, m, 200, -32601, f"no method {method}")

    def resources(self, e, m, params, missing, more):
        """resources/list and resources/read, in either revision: `missing` is the status a
        method it does not have is answered with, `more` what a result of the revision adds."""
        d = self.double
        with d.lock:
            on = d.resources_on
            listed = d.resource_list() if on else None
            read = d.resource_read(params.get("uri")) if on else None
        if not on:
            self.error(e, m, missing, -32601, f"no method {m['method']}")
        elif m["method"] == "resources/list":
            self.ok(e, m, dict({"resources": listed}, **more))
        elif read is None:
            self.error(e, m, 200 if missing == 200 else 400, NOT_FOUND, "Resource not found",
                       {"uri": params.get("uri")})
        else:
            self.ok(e, m, dict(read, **more))

    def modern(self, e, m, params, meta, mode, broken):
        d = self.double
        method, version = m["method"], meta.get(V)
        supported = [OTHER] if mode == "neither" else [MODERN, LEGACY]   # T-3: both of T-1's and T-14's
        if version is None:
            # No request of the modern revision: the older one's handshake, or a request under the
            # session it opened (T-14).
            if method == "initialize":
                if mode == "neither" or broken == "T-14" or params.get("protocolVersion") != LEGACY:
                    self.error(e, m, 400, -32022, "Unsupported protocol version",
                               {"supported": supported, "requested": params.get("protocolVersion")})
                else:
                    self.handshake(e, m)
            elif mode != "neither" and self.in_session():
                self.older(e, m, params)
            else:
                self.error(e, m, 400, -32602, f"the request's _meta holds no {V}")
            return
        if mode == "neither" or (version != MODERN and broken != "T-3"):
            self.error(e, m, 400, -32022, "Unsupported protocol version",
                       {"supported": supported, "requested": version})
            return
        if version == MODERN and method in NAMED:
            sent, named = self.headers.get_all("Mcp-Name") or [], params.get(NAMED[method])
            if len(sent) != 1 or decoded_name(sent[0]) != named:
                self.error(e, m, 400, HEADER_MISMATCH, f"Mcp-Name is {sent}, and the {NAMED[method]} "
                           f"of this {method} is {named!r}")
                return
        if method == "server/discover":
            if broken == "T-2":
                self.error(e, m, 404, -32601, "method not found")
                return
            with d.lock:
                brings = {"resources": {}} if d.resources_on else {}
            self.ok(e, m, {"resultType": "complete", "supportedVersions": [MODERN, LEGACY],
                           "capabilities": dict({"tools": {}, "extensions": {TASKS: {}}}, **brings),
                           "_meta": {"io.modelcontextprotocol/serverInfo":
                                     {"name": "drome-test-tools", "version": "1"}},
                           "instructions": "The test tools of drome's behaviour tests.",
                           "ttlMs": 0, "cacheScope": "private"})
        elif method == "tools/list":
            with d.lock:
                d.lists += 1
                tools = d.tools()
            self.ok(e, m, {"resultType": "complete", "tools": tools})
        elif method == "tools/call":
            self.call(e, m, params, broken)
        elif method == "tasks/get":
            with d.lock:
                t = d.tasks.get(params.get("taskId"))
                got = d.asked(t) if t else {"rpcError": -32602}
            if got.get("rpcError") is not None:
                self.error(e, m, 400, got["rpcError"], f"no task {params.get('taskId')}")
            else:
                self.ok(e, m, dict(got, resultType="complete"))
        elif method == "tasks/cancel":
            with d.lock:
                t = d.tasks.get(params.get("taskId"))
                if t and broken != "T-9" and t["final"] is None:
                    t["cancelled"] = True
            if t is None:
                self.error(e, m, 400, -32602, f"no task {params.get('taskId')}")
            else:
                self.ok(e, m, {"resultType": "complete"})
        elif method == "tasks/update":
            self.ok(e, m, {"resultType": "complete"})
        elif method in ("resources/list", "resources/read"):
            self.resources(e, m, params, 404, {"resultType": "complete"})
        else:
            self.error(e, m, 404, -32601, f"no method {method}")

    def call(self, e, m, params, broken):
        d = self.double
        name, arguments = params.get("name"), params.get("arguments")
        with d.lock:
            names = [t.get("name") for t in d.tools()]
            long, delay = name in d.long, d.delay
        if name not in names:
            self.error(e, m, 400, -32602, f"no tool {name}")
            return
        if delay:
            time.sleep(delay)
        if long and broken == "T-6" and e["declaresTasks"]:
            time.sleep(HELD_OPEN)
        elif long and (e["declaresTasks"] or broken == "T-7"):
            t, _ = d.new_task(name, arguments, e["idempotencyKey"])
            with d.lock:
                self.ok(e, m, dict(d.wire(t), resultType="task"))
            return
        elif long:
            time.sleep(STEP)
        result = d.result(name, arguments)
        if broken != "T-5":
            result["resultType"] = "complete"
        self.ok(e, m, result)


def main():
    serve(ToolServer(), ToolHandler)


if __name__ == "__main__":
    main()
