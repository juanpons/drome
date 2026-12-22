# SPDX-License-Identifier: Apache-2.0
"""Area 5.1's support: the three surfaces drome is reached through, the members file, the
declaration with its name taken out, and the broken job (ARCHITECTURE.md, "drome's API, from
area 5.1").

- **The surfaces.** The Python library is `drome.Client`, as everywhere else; the CLI is
  `drome [--socket <path>] <command>`; the MCP server is `drome [--socket <path>] mcp`, spoken to
  over its standard input and output as an MCP client would. The CLI and the MCP server speak to
  the API socket as the user running the tests, as the library does.
- **The members file** names who may declare what: `{"<unix user>": {"kinds": [...], "tools":
  [...]}}`. The tests' own user is the owner, with every kind SCHEMA.yaml has and every tool.
- **The declaration with its name taken out** is the SHA-256 of the canonical JSON — keys sorted,
  no insignificant space — of the artifact the `admitted` record's `declaration` names, with
  `metadata.name` removed, computed here.
"""
import copy
import json
import queue
import subprocess
import threading
from pathlib import Path

import yaml

from support import programs, reaper
from support.records import Log, sha256

SCHEMA = Path(__file__).resolve().parents[2] / "specs" / "SCHEMA.yaml"
MCP_PROTOCOL = "2025-06-18"
MCP_WAIT = 60.0
CLI_WAIT = 120.0
# The three rules the broken job breaks, and what a reason naming each says: the schema's
# field, the node's width, the node an edge comes from (BS-173, BS-174).
RULES = [("the schema violation", ("costcapusd",)),
         ("the width above the policy's maximum", ("width",)),
         ("the edge to nothing", ("ghost",))]
GHOST = "ghost"
MAX_WIDTH = 4
WIDTH = 8


# --- who may declare what


def kinds():
    """Every kind SCHEMA.yaml has, which is what the owner may write."""
    schema = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
    return list(schema["properties"]["kind"]["enum"])


def owner_entry():
    return {"kinds": kinds(), "tools": ["*"]}


def write_members(path, owner, entries):
    """The members file: `owner` first, then each of `entries`, {user: {"kinds", "tools"} and, from
    area 5.5, "project"}."""
    doc = {owner: owner_entry()}
    for u, e in entries.items():
        doc[u] = {"kinds": list(e["kinds"]), "tools": list(e["tools"])}
        if e.get("project"):
            doc[u]["project"] = e["project"]
    Path(path).write_text(json.dumps(doc, indent=1), encoding="utf-8", newline="\n")
    return Path(path)


# --- what the surfaces answer


def as_objects(answer, manifests):
    """An apply() answer as one object per manifest. A refusal of the whole call, `{"error",
    "reasons"}`, is the refusal of each manifest, since it is a rejection all the same."""
    if isinstance(answer, dict) and isinstance(answer.get("objects"), list):
        return answer["objects"]
    if isinstance(answer, dict) and answer.get("reasons"):
        return [{"kind": m["kind"], "name": m["metadata"]["name"], "outcome": "refused",
                 "reasons": answer["reasons"], "error": answer.get("error")} for m in manifests]
    raise AssertionError(f"apply() answered {answer!r}, neither one object per manifest under "
                         "\"objects\" nor a refusal with its reasons")


def reasons_of(answer, manifests):
    """The reasons of the one manifest an answer is about, as texts."""
    got = as_objects(answer, manifests)
    if len(got) != 1:
        raise AssertionError(f"apply() answered {len(got)} objects for one manifest: {answer!r}")
    return [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False, sort_keys=True)
            for r in got[0].get("reasons") or []]


def rules_named(reasons):
    """Which of RULES each reason names, as {reason: [rule names]}."""
    return {r: [name for name, tokens in RULES if any(t in r.lower() for t in tokens)]
            for r in reasons}


def cli(binary, socket, *args, timeout=CLI_WAIT):
    """`drome --socket <socket> <args>` run as this user (`binary` is the program, or the list
    that starts it): {"status", "stdout", "stderr", "json"},
    the answer on standard output parsed if it is JSON."""
    prefix = [str(b) for b in binary] if isinstance(binary, (list, tuple)) else [str(binary)]
    command = [*prefix, "--socket", str(socket), *map(str, args)]
    try:
        out = subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                             stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AssertionError(f"`drome {' '.join(map(str, args))}` could not be run: "
                             f"{type(e).__name__}: {e}") from None
    try:
        doc = json.loads(out.stdout)
    except ValueError:
        doc = None
    return {"status": out.returncode, "stdout": out.stdout, "stderr": out.stderr, "json": doc}


def cli_bytes(binary, socket, *args, stdin=b"", timeout=CLI_WAIT):
    """`drome --socket <socket> <args>`, as cli() runs it, with `stdin` its standard input and
    its output kept as bytes (area 5.10: a tar on standard output, a Secret's value on standard
    input): {"status", "stdout", "stderr"}, both bytes."""
    prefix = [str(b) for b in binary] if isinstance(binary, (list, tuple)) else [str(binary)]
    command = [*prefix, "--socket", str(socket), *map(str, args)]
    try:
        out = subprocess.run(command, capture_output=True, input=stdin, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AssertionError(f"`drome {' '.join(map(str, args))}` could not be run: "
                             f"{type(e).__name__}: {e}") from None
    return {"status": out.returncode, "stdout": out.stdout, "stderr": out.stderr}


def cli_apply(binary, socket, manifest, directory):
    """The CLI's apply of one manifest, written to a JSON file of its own."""
    path = Path(directory) / f"{manifest['metadata']['name']}-{len(list(Path(directory).iterdir()))}.json"
    path.write_text(json.dumps(manifest), encoding="utf-8", newline="\n")
    got = cli(binary, socket, "apply", path)
    if got["json"] is None:
        raise AssertionError("not implemented: `drome apply` printed no JSON answer on standard "
                             f"output (exit status {got['status']}): {got['stderr'].strip()[-300:]!r}")
    return got


# --- the MCP server, spoken to as a client would


class Mcp:
    """`drome mcp` as a subprocess, over its standard input and output, newline-delimited
    JSON-RPC as MCP's stdio transport has it. The tools it offers are read from tools/list."""

    def __init__(self, command, wait=MCP_WAIT):
        self.wait, self.next_id = wait, 0
        self.lines = queue.Queue()
        self.proc = reaper.popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                     errors="replace", bufsize=1)
        threading.Thread(target=self.read, daemon=True).start()
        self.err = []
        threading.Thread(target=self.read_err, daemon=True).start()
        self.tools = self.initialized = None

    def read(self):
        for line in self.proc.stdout:
            self.lines.put(line)
        self.lines.put(None)

    def read_err(self):
        for line in self.proc.stderr:
            self.err.append(line)

    def stderr(self):
        return "".join(self.err)[-400:]

    def send(self, message):
        try:
            self.proc.stdin.write(json.dumps(message) + "\n")
            self.proc.stdin.flush()
        except OSError:
            raise AssertionError("not implemented: `drome mcp` closed its standard input"
                                 f" ({self.stderr().strip()!r})") from None

    def request(self, method, params=None):
        message = self.exchange(method, params)
        if "error" in message:
            raise AssertionError(f"the MCP server refused {method}: {message['error']}")
        return message.get("result") or {}

    def exchange(self, method, params=None):
        """The server's whole answer to one request, {"result"} or {"error"}, as it sent it."""
        self.next_id += 1
        mine = self.next_id
        self.send({"jsonrpc": "2.0", "id": mine, "method": method, "params": params or {}})
        while True:
            try:
                line = self.lines.get(timeout=self.wait)
            except queue.Empty:
                raise AssertionError(f"the MCP server answered nothing to {method} within "
                                     f"{self.wait:.0f} s") from None
            if line is None:
                raise AssertionError("not implemented: `drome mcp` exited without answering "
                                     f"{method} (status {self.proc.poll()}): {self.stderr().strip()!r}")
            try:
                message = json.loads(line)
            except ValueError:
                continue  # not a JSON-RPC message
            if isinstance(message, dict) and message.get("id") == mine and "method" not in message:
                return message

    def start(self):
        """Initializes, keeping the server's answer as `initialized` (area 5.10 reads its
        capabilities and instructions), and reads the tools it offers."""
        self.initialized = self.request(
            "initialize", {"protocolVersion": MCP_PROTOCOL, "capabilities": {},
                           "clientInfo": {"name": "drome-behaviour-tests", "version": "1"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        offered = self.request("tools/list").get("tools") or []
        self.tools = {t.get("name"): t for t in offered}
        return self

    def argument_for(self, tool, preferred):
        """The name of the argument of `tool` that carries `preferred`: that name if the tool has
        it, else its one string argument. ARCHITECTURE.md names the tools and what `apply`
        takes, "manifests as text", not what its arguments are called, so the tool's own
        schema says."""
        if tool not in (self.tools or {}):
            raise AssertionError(f"the MCP server offers no tool {tool}; it offers "
                                 f"{sorted(self.tools or {})}")
        props = (self.tools[tool].get("inputSchema") or {}).get("properties") or {}
        if preferred in props:
            return preferred
        strings = [k for k, v in props.items() if isinstance(v, dict) and v.get("type") == "string"]
        if len(strings) == 1:
            return strings[0]
        raise AssertionError(f"the MCP tool {tool} has no argument for {preferred}: its schema "
                             f"has {sorted(props)}")

    def call(self, tool, arguments):
        """A tool's result: {"isError", "text", "json"}, the text its first text part."""
        got = self.request("tools/call", {"name": tool, "arguments": arguments})
        text = "".join(p.get("text", "") for p in got.get("content") or [] if p.get("type") == "text")
        try:
            doc = json.loads(text)
        except ValueError:
            doc = None
        return {"isError": bool(got.get("isError")), "text": text, "json": doc}

    def apply(self, manifest):
        arg = self.argument_for("apply", "manifests")
        return self.call("apply", {arg: json.dumps(manifest)})

    def stop(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(5)
        for s in (self.proc.stdout, self.proc.stderr):
            try:
                s.close()
            except OSError:
                pass


# --- the declaration with its name taken out


def canonical(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def without_name(declaration):
    doc = copy.deepcopy(declaration)
    try:
        del doc["metadata"]["name"]
    except (KeyError, TypeError):
        raise AssertionError(f"the declaration has no metadata.name: {declaration!r}") from None
    return doc


def declaration_of(api, job):
    """The declaration the job's `admitted` record names, as drome serves it to its declarer."""
    admitted = Log(api.view(job=job, show="log")["records"]).kind("admitted")
    if len(admitted) != 1:
        raise AssertionError(f"the log of {job} holds {len(admitted)} admitted records, not one")
    digest = admitted[0]["body"].get("declaration")
    if not isinstance(digest, str) or len(digest) != 64:
        raise AssertionError(f"the admitted record of {job} names the declaration {digest!r}, not "
                             "a digest")
    data = api.artifact(digest)
    try:
        doc = json.loads(data)
    except ValueError:
        raise AssertionError(f"the declaration of {job}, {digest}, is not JSON: {data[:200]!r}") from None
    return doc


def digest_without_name(declaration):
    return sha256(canonical(without_name(declaration)))


# --- what a surface sent, as the tap saw it


def holds(value, manifest):
    """Whether `value`, what a surface sent, holds `manifest` exactly: as itself, in a list or an
    object, or as the text of a document, JSON or YAML."""
    if value == manifest:
        return True
    if isinstance(value, str):
        for load in (json.loads, yaml.safe_load):
            try:
                doc = load(value)
            except (ValueError, yaml.YAMLError):
                continue
            if isinstance(doc, (dict, list, str)) and doc != value and holds(doc, manifest):
                return True
        return False
    if isinstance(value, dict):
        return any(holds(v, manifest) for v in value.values())
    if isinstance(value, list):
        return any(holds(v, manifest) for v in value)
    return False


def sent(body, manifest):
    """Whether the bytes of a request body hold `manifest` exactly."""
    text = body.decode("utf-8", "replace")
    return holds(text, manifest)


def answered_reasons(body):
    """The reasons in the bytes of a response body: of its first object, or of its refusal."""
    try:
        doc = json.loads(body)
    except ValueError:
        raise AssertionError(f"drome's answer is not JSON: {body[:200]!r}") from None
    if isinstance(doc, dict) and isinstance(doc.get("objects"), list) and doc["objects"]:
        doc = doc["objects"][0]
    reasons = doc.get("reasons") if isinstance(doc, dict) else None
    return [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False, sort_keys=True)
            for r in reasons or []]


# --- an attempt that tries to declare


def submits(node, digests, body):
    """The script of a program that reads what it declares as inputs, then asks the front door
    of its own socket to apply `body`, reports the whole answer, and hands over an output."""
    return "; ".join([
        programs.read_inputs(digests),
        f"r=$({programs.UNIT} POST /v1/apply {programs.q(body)}); "
        + programs.report("apply", node, result='"$r"'),
        programs.done(),
    ])


def answer_of(text):
    """The status and the JSON body of what `unit` printed: the status line, a blank line, the
    body. {"status": int, "body": object}."""
    head, _, body = (text or "").partition("\n\n")
    parts = head.split()
    status = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else None
    try:
        doc = json.loads(body.strip())
    except ValueError:
        doc = None
    return {"status": status, "body": doc, "head": head, "text": body.strip()}
