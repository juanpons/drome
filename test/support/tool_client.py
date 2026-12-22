# SPDX-License-Identifier: Apache-2.0
"""The test's own client of a tool at an endpoint, with no drome between them (BEHAVIOUR-SPECS.md,
10.8; specs/TOOLS.md): MCP's revision 2026-07-28 over Streamable HTTP, as ARCHITECTURE.md, "MCP's
revision, on both sides", says drome's proxy speaks it.

- **Every request** is a `POST` of one JSON-RPC request whose `_meta` carries the protocol
  version, the client's capabilities and its name, with the headers `MCP-Protocol-Version`,
  `Mcp-Method` and, for `tools/call`, `resources/read` and the `tasks/` methods, `Mcp-Name`, the
  `name`, `uri` or `taskId` its body carries, as the caller gives it (FS-955); no `initialize`. An
  answer is read as JSON, or, when the server streams it, as the event that answers the request.
- **A call that declares tasks** and is answered with a task is asked about with `tasks/get`, no
  sooner than its `pollIntervalMs`, until its status is no longer `working`; each distinct
  `statusMessage` is kept, in order. What comes back is the call's result, as a call answered at
  once gives it.
- **Artifacts** travel by TOOLS.md's T-12: `PUT <endpoint>/artifacts/<hex>` before a call names
  one, `GET` for one a result names, checked against the digest and the size it was named with.
"""
import hashlib
import json
import time
import urllib.error
import urllib.request

MODERN = "2026-07-28"
V = "io.modelcontextprotocol/protocolVersion"
CAPS = "io.modelcontextprotocol/clientCapabilities"
INFO = "io.modelcontextprotocol/clientInfo"
TASKS = "io.modelcontextprotocol/tasks"
KEY = "drome/idempotencyKey"
CLASS = "drome/class"
COMPLAINT = "drome/complaint"
NAMED = ("tools/call", "resources/read", "tasks/get", "tasks/cancel")
ENDED = ("completed", "failed", "cancelled", "input_required")
POLL_MS = 1000


class Refused(AssertionError):
    """The server answered what a tool server does not: no JSON-RPC answer, or one for another id."""


def http_url(endpoint):
    """`mcp://host:port/path` as the http address it is (ARCHITECTURE.md, "Tools: `mcp://` is
    Streamable HTTP"); an http address as it is."""
    return "http://" + endpoint[len("mcp://"):] if endpoint.startswith("mcp://") else endpoint


def events(raw):
    """The JSON documents of a `text/event-stream` body: each event's `data` lines, joined."""
    out, data = [], []
    for line in raw.decode("utf-8", "replace").splitlines() + [""]:
        if line.startswith("data:"):
            data.append(line[5:].lstrip(" "))
        elif not line.strip() and data:
            try:
                out.append(json.loads("\n".join(data)))
            except ValueError:
                pass
            data = []
    return out


class Endpoint:
    def __init__(self, endpoint, timeout=120.0, authorization=None):
        self.url = http_url(endpoint).rstrip("/")
        self.timeout = timeout
        self.authorization = authorization
        self.n = 0

    # --- HTTP

    def http(self, method, url, data=None, headers=None, timeout=None):
        """(status, body, headers) of one request; a refusal is an answer, not an exception."""
        h = dict(headers or {})
        if self.authorization:
            h["Authorization"] = self.authorization
        req = urllib.request.Request(url, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
                return r.status, r.read(), {k.lower(): v for k, v in r.headers.items()}
        except urllib.error.HTTPError as e:
            return e.code, e.read(), {k.lower(): v for k, v in e.headers.items()}

    # --- MCP

    def meta(self, tasks=False, key=None):
        m = {V: MODERN, CAPS: {"extensions": {TASKS: {}}} if tasks else {},
             INFO: {"name": "drome-behaviour-tests", "version": "1"}}
        if key:
            m[KEY] = key
        return m

    def ask(self, method, params=None, tasks=False, key=None, name=None, timeout=None):
        """One request: {"status", "message", "result", "error"}, `message` the whole answer."""
        self.n += 1
        ident = self.n
        params = dict(params or {}, _meta=self.meta(tasks, key))
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   "MCP-Protocol-Version": MODERN, "Mcp-Method": method}
        if method in NAMED and name:
            headers["Mcp-Name"] = name
        body = json.dumps({"jsonrpc": "2.0", "id": ident, "method": method, "params": params}).encode()
        status, raw, got = self.http("POST", self.url, body, headers, timeout)
        if "text/event-stream" in (got.get("content-type") or ""):
            answers = [d for d in events(raw) if isinstance(d, dict) and d.get("id") == ident
                       and ("result" in d or "error" in d)]
            message = answers[-1] if answers else None
        else:
            try:
                message = json.loads(raw) if raw else None
            except ValueError:
                message = None
        if not isinstance(message, dict) or not ("result" in message or "error" in message):
            raise Refused(f"{method} at {self.url} was answered {status} {raw[:400]!r}, not a JSON-RPC answer")
        return {"status": status, "message": message, "result": message.get("result"),
                "error": message.get("error")}

    def result(self, method, params=None, **kw):
        got = self.ask(method, params, **kw)
        if got["error"] is not None or not isinstance(got["result"], dict):
            raise Refused(f"{method} at {self.url} was answered {json.dumps(got['message'])[:600]}, not a result")
        return got["result"]

    def tools(self):
        """{name: its entry} of what `tools/list` answers."""
        listed = self.result("tools/list").get("tools")
        if not isinstance(listed, list):
            raise Refused(f"tools/list at {self.url} lists {listed!r}")
        return {t.get("name"): t for t in listed if isinstance(t, dict)}

    def call(self, tool, arguments, tasks=True, key=None, wait=900.0):
        """One call, its run awaited when it is kept as a task: {"result", "task", "statuses"},
        `result` the call's result, `task` the task's last state or None, `statuses` each distinct
        statusMessage in order."""
        first = self.result("tools/call", {"name": tool, "arguments": arguments}, tasks=tasks, key=key,
                            name=tool)
        if first.get("resultType") != "task":
            return {"result": first, "task": None, "statuses": []}
        task, statuses = first, []
        deadline = time.monotonic() + wait
        while True:
            message = task.get("statusMessage")
            if message and (not statuses or statuses[-1] != message):
                statuses.append(message)
            if task.get("status") in ENDED:
                break
            if time.monotonic() > deadline:
                raise Refused(f"the task {task.get('taskId')} of {tool} was still {task.get('status')!r} "
                              f"after {wait:.0f} s: {statuses[-3:]}")
            time.sleep(max(0.25, min(5.0, (task.get("pollIntervalMs") or POLL_MS) / 1000.0)))
            task = self.result("tasks/get", {"taskId": first.get("taskId")}, tasks=True,
                               name=first.get("taskId"))
        if task.get("status") != "completed" or not isinstance(task.get("result"), dict):
            raise Refused(f"the task of {tool} ended {task.get('status')!r} with no result: "
                          f"{json.dumps(task)[:600]}")
        return {"result": task["result"], "task": task, "statuses": statuses}

    # --- artifacts

    def put(self, data):
        """`data` put where a call may name it: the object that names it."""
        digest = hashlib.sha256(data).hexdigest()
        status, raw, _ = self.http("PUT", f"{self.url}/artifacts/{digest}", data,
                                   {"Content-Type": "application/octet-stream"})
        if status >= 300:
            raise Refused(f"PUT {self.url}/artifacts/{digest[:12]} was answered {status} {raw[:300]!r}")
        return {"artifact": f"sha256:{digest}", "bytes": len(data)}

    def get(self, named):
        """The bytes of the artifact a result named as {"artifact", "bytes"}, checked against both."""
        problems = named_problems(named)
        if problems:
            raise Refused("; ".join(problems))
        digest = named["artifact"].split(":", 1)[1]
        status, raw, _ = self.http("GET", f"{self.url}/artifacts/{digest}")
        if status != 200:
            raise Refused(f"GET {self.url}/artifacts/{digest[:12]} was answered {status} {raw[:300]!r}")
        if hashlib.sha256(raw).hexdigest() != digest or len(raw) != named["bytes"]:
            raise Refused(f"GET {self.url}/artifacts/{digest[:12]} gave {len(raw)} bytes of digest "
                          f"{hashlib.sha256(raw).hexdigest()[:12]}, named as {named['bytes']} bytes")
        return raw


# --- a result, read


def named_problems(named):
    """[] when `named` is the object by which a result names an artifact (TOOLS.md, T-11)."""
    if not isinstance(named, dict):
        return [f"{named!r} names no artifact"]
    art = named.get("artifact")
    if not (isinstance(art, str) and art.startswith("sha256:") and len(art) == 71
            and all(c in "0123456789abcdef" for c in art[7:])):
        return [f"its artifact is {art!r}, not sha256:<hex>"]
    if not isinstance(named.get("bytes"), int) or isinstance(named.get("bytes"), bool):
        return [f"its bytes are {named.get('bytes')!r}, not a number"]
    return []


TEST_TOOLS = "drome-test-tools"   # the name doubles/toolserver.py gives itself in server/discover


def is_test_tools(result):
    """Whether a `server/discover` result is the test tool server's own. A server the test starts at
    a port the system gave a moment before can lose that port to another scenario's test tool
    server, which then answers in its place: seen in CI run 1823 (fixes-16), where BS-787's `corpus`
    reached BS-825's server, and both failed. Such an answer is no start; the caller tries another
    port."""
    if not isinstance(result, dict):
        return False
    info = (result.get("_meta") or {}).get("io.modelcontextprotocol/serverInfo") or result.get("serverInfo") or {}
    return isinstance(info, dict) and info.get("name") == TEST_TOOLS


def text_of(result):
    return "".join(p.get("text", "") for p in (result or {}).get("content") or []
                   if isinstance(p, dict) and p.get("type") == "text")


def structured(result):
    got = (result or {}).get("structuredContent")
    return got if isinstance(got, dict) else {}
