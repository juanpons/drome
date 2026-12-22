# SPDX-License-Identifier: Apache-2.0
"""The fake `claude` of area 1.11 (ARCHITECTURE.md, "drome's API, from area 1.11", "Test doubles"):
what drome's gateway runs in place of Claude Code, found first on the `PATH` drome runs with.

drome gives `claude` no environment but its own few variables, so the fake reads nothing from
its environment to find its scenario: `install(folder)` writes `<folder>/bin/claude`, a launcher
naming this file and `folder`, and each run reads its script from `<folder>/script.json` and
writes what it saw to `<folder>/runs/<n>.json`, n counting from 1 in the order the runs began.
It is driven by files alone, so that it opens no connection of its own beyond those Claude Code
makes: to `ANTHROPIC_BASE_URL`, and through `HTTPS_PROXY`.

`claude --version` prints `<version> (Claude Code)`. Any other run is `claude -p`, as Claude Code
2.1.316 behaves, so far as the gateway sees it:

1. It records its pid, arguments, environment, working folder, the files and folders in its
   working and home folders, its standard input (the prompt), and its system prompt file.
2. With `--mcp-config`, it starts the one server the file (or the JSON) names, as Claude Code
   does: `initialize`, `notifications/initialized`, `tools/list`, recording the tools listed.
3. Not logged in — the script says so, or `$CLAUDE_CONFIG_DIR/.credentials.json` holds no
   `claudeAiOauth.accessToken` — it reports the error Claude Code reports, before any request.
4. For each of the script's `connect`, it asks its proxy for a tunnel, `CONNECT host:port`, with
   the proxy URL's user info as `Proxy-Authorization` (Basic), as an HTTP client does, and, let
   through, sends `POST /v1/oauth/token` through it, in plain HTTP.
5. It sends `requests` (1 unless scripted) streaming requests to
   `<ANTHROPIC_BASE_URL>v1/messages?beta=true`, with its login's token as `Authorization: Bearer`,
   the system prompt after Claude Code's own line, the prompt, and the stub's tools as
   `mcp__<server>__<name>`. A status of 400 or more ends the run with an error result.
6. It writes stream-json, as with `--output-format stream-json --verbose
   --include-partial-messages`: `system` `init`, each event of the last response as a
   `stream_event`, the `assistant` message, and the `result`, with `usage`, summed over its
   requests, and `total_cost_usd`. With `partial` scripted it writes `partial.text` as a text
   delta instead, then exits with `partial.status`, or falls silent for `partial.seconds` and
   exits 0, with no result.
7. A message ending with `stop_reason` `tool_use` is followed, if `stubCall`, by a `tools/call` of
   the first tool on the stub, recorded; then `afterToolUse` seconds (3) pass before it goes on,
   and if `marker` it then writes `<folder>/marker-<n>`, which a run stopped before then never
   writes.

The script, `script.json`: {"version": "2.1.316", "requests": 1, "connect": [{"host", "port"}],
"notLoggedIn": false, "cost": 0.001, "stubCall": false, "afterToolUse": 3, "marker": false,
"partial": null, "modelUsage": null}. A `modelUsage` that is not null is written, as it is, as the
result's `modelUsage`, as Claude Code reports each model's usage and `contextWindow` there (area
1.12); null writes none.
"""
import base64
import http.client
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

VERSION = "2.1.316"
CLAUDE_LINE = "You are a Claude agent, built on Anthropic's Claude Agent SDK."
NOT_LOGGED_IN = "Not logged in · Please run /login"
DEFAULTS = {"version": VERSION, "requests": 1, "connect": [], "notLoggedIn": False, "cost": 0.001,
            "stubCall": False, "afterToolUse": 3, "marker": False, "partial": None, "modelUsage": None}


# --- what the harness uses


def install(folder):
    """`<folder>/bin/claude`, the launcher, and the folders a run writes to: the folder to put
    first on drome's PATH."""
    folder = Path(folder)
    (folder / "runs").mkdir(parents=True, exist_ok=True)
    bin_dir = folder / "bin"
    bin_dir.mkdir(exist_ok=True)
    launcher = bin_dir / "claude"
    launcher.write_text(
        f"#!{sys.executable} -I\n"
        "import sys\n"
        f"sys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n"
        "import fake_claude\n"
        f"fake_claude.main({str(folder)!r}, sys.argv[1:])\n", encoding="utf-8", newline="\n")
    launcher.chmod(0o755)
    write_script(folder, {})
    return bin_dir


def write_script(folder, script):
    data = dict(DEFAULTS)
    data.update(script)
    path = Path(folder) / "script.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def read_script(folder):
    try:
        got = json.loads((Path(folder) / "script.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        got = {}
    data = dict(DEFAULTS)
    data.update(got)
    return data


def runs(folder):
    """Every run recorded so far, in the order they began."""
    out = []
    for p in sorted((Path(folder) / "runs").glob("*.json"), key=lambda p: int(p.stem)):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            out.append({"n": int(p.stem), "unreadable": True})
    return out


def marker_path(folder, n):
    return Path(folder) / f"marker-{n}"


# --- a run


def claim(folder):
    """The run's number: the first n whose file this run creates."""
    d = Path(folder) / "runs"
    n = 1
    while True:
        try:
            fd = os.open(d / f"{n}.json", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            os.close(fd)
            return n
        except FileExistsError:
            n += 1


def listing(path):
    """Every file and folder under `path`, relative, folders ending in /; None if it is none."""
    p = Path(path)
    if not p.is_dir():
        return None
    out = []
    for f in sorted(p.rglob("*")):
        rel = f.relative_to(p).as_posix()
        out.append(rel + "/" if f.is_dir() else rel)
    return out


def started_with():
    """The environment the run was started with, as /proc/self/environ holds it: Python adds to
    os.environ what its process was never given, such as LC_CTYPE when no locale is set (PEP 538),
    and a run started with drome's few variables has none."""
    try:
        raw = Path("/proc/self/environ").read_bytes()
    except OSError:
        return dict(os.environ)
    out = {}
    for item in raw.split(b"\0"):
        if item:
            k, _, v = item.partition(b"=")
            out[k.decode("utf-8", "replace")] = v.decode("utf-8", "replace")
    return out


def arg(args, name):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else None


class Run:
    def __init__(self, folder, args):
        self.folder = Path(folder)
        self.args = args
        self.script = read_script(folder)
        self.n = claim(folder)
        self.record = {"n": self.n, "pid": os.getpid(), "pgid": os.getpgid(0), "args": list(args),
                       "env": started_with(), "cwd": os.getcwd(), "started": time.time()}
        self.stub = None

    def save(self):
        path = self.folder / "runs" / f"{self.n}.json"
        tmp = path.with_name(f".{self.n}.tmp")
        tmp.write_text(json.dumps(self.record), encoding="utf-8")
        tmp.replace(path)

    def out(self, obj):
        sys.stdout.write(json.dumps(obj) + "\n")
        sys.stdout.flush()

    # --- the stub

    def mcp_config(self):
        value = arg(self.args, "--mcp-config")
        if value is None:
            return None
        text = value if value.lstrip().startswith("{") else Path(value).read_text(encoding="utf-8")
        self.record["mcpConfig"] = text
        return json.loads(text)

    def start_stub(self):
        config = self.mcp_config()
        if not config:
            return []
        name, spec = next(iter((config.get("mcpServers") or {}).items()))
        self.stub_name = name
        p = subprocess.Popen([spec["command"], *spec.get("args", [])], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.stub = p
        self.rpc_id = 0
        init = self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                       "clientInfo": {"name": "claude-code", "version": self.script["version"]}})
        self.notify("notifications/initialized")
        listed = self.rpc("tools/list", {})
        tools = ((listed or {}).get("result") or {}).get("tools") or []
        self.record["stub"] = {"server": name, "initialize": init, "tools": tools}
        self.save()
        return tools

    def notify(self, method):
        self.stub.stdin.write((json.dumps({"jsonrpc": "2.0", "method": method}) + "\n").encode())
        self.stub.stdin.flush()

    def rpc(self, method, params):
        self.rpc_id += 1
        self.stub.stdin.write((json.dumps({"jsonrpc": "2.0", "id": self.rpc_id, "method": method,
                                           "params": params}) + "\n").encode())
        self.stub.stdin.flush()
        while True:
            line = self.stub.stdout.readline()
            if not line:
                return {"closed": True}
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("id") == self.rpc_id:
                return msg

    def stop_stub(self):
        if self.stub and self.stub.poll() is None:
            try:
                self.stub.stdin.close()
                self.stub.wait(5)
            except (OSError, subprocess.TimeoutExpired):
                self.stub.kill()

    # --- the login, the proxy and Anthropic

    def token(self):
        config = os.environ.get("CLAUDE_CONFIG_DIR") or str(Path(os.environ.get("HOME", "/")) / ".claude")
        try:
            creds = json.loads((Path(config) / ".credentials.json").read_text(encoding="utf-8"))
            return (creds.get("claudeAiOauth") or {}).get("accessToken")
        except (OSError, ValueError, AttributeError):
            return None

    def connect(self, host, port):
        proxy = urlsplit(os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or "")
        got = {"host": host, "port": port, "proxy": proxy.geturl()}
        if not proxy.hostname:
            got["error"] = "no proxy"
            return got
        lines = [f"CONNECT {host}:{port} HTTP/1.1", f"Host: {host}:{port}"]
        if proxy.username is not None:
            user = f"{unquote(proxy.username)}:{unquote(proxy.password or '')}"
            lines.append("Proxy-Authorization: Basic " + base64.b64encode(user.encode()).decode())
        import socket
        try:
            s = socket.create_connection((proxy.hostname, proxy.port or 80), timeout=30)
            s.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
            f = s.makefile("rb")
            status = f.readline().decode("latin-1").strip()
            while f.readline() not in (b"\r\n", b"\n", b""):
                pass
            got["status"] = status
            parts = status.split()
            got["code"] = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
            if got["code"] == 200:
                body = b'{"grant_type": "refresh_token"}'
                s.sendall((f"POST /v1/oauth/token HTTP/1.1\r\nHost: {host}\r\nContent-Type: "
                           f"application/json\r\nContent-Length: {len(body)}\r\nConnection: close"
                           "\r\n\r\n").encode() + body)
                got["through"] = f.readline().decode("latin-1").strip()
            s.close()
        except OSError as e:
            got["error"] = f"{type(e).__name__}: {e}"
        return got

    def request(self, i, token, system, prompt, tools):
        base = os.environ.get("ANTHROPIC_BASE_URL") or ""
        u = urlsplit(base)
        path = (u.path if u.path.endswith("/") else u.path + "/") + "v1/messages?beta=true"
        body = {"model": arg(self.args, "--model"),
                "max_tokens": 1 if i == 0 and self.script["requests"] > 1 else
                int(os.environ.get("CLAUDE_CODE_MAX_OUTPUT_TOKENS") or 32000),
                "stream": True,
                "system": [{"type": "text", "text": CLAUDE_LINE}, {"type": "text", "text": system}],
                "messages": [{"role": "user", "content": [{"type": "text", "text": prompt}]}],
                "metadata": {"user_id": "fake-claude"}}
        if tools:
            body["tools"] = [{"name": f"mcp__{self.stub_name}__{t['name']}",
                              "description": t.get("description", ""),
                              "input_schema": t.get("inputSchema") or {"type": "object"}} for t in tools]
        data = json.dumps(body).encode()
        headers = {"Authorization": f"Bearer {token}", "anthropic-version": "2023-06-01",
                   "anthropic-beta": "oauth-2025-04-20", "content-type": "application/json",
                   "user-agent": f"claude-cli/{self.script['version']} (external, cli)", "x-app": "cli"}
        got = {"path": path}
        try:
            conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=60)
            conn.request("POST", path, body=data, headers=headers)
            r = conn.getresponse()
            raw = r.read()
            conn.close()
        except (OSError, http.client.HTTPException) as e:
            got["error"] = f"{type(e).__name__}: {e}"
            return got, None
        got["status"] = r.status
        return got, raw

    # --- what it writes

    def init(self):
        self.out({"type": "system", "subtype": "init", "cwd": os.getcwd(), "session_id": f"fake-{self.n}",
                  "model": arg(self.args, "--model"), "tools": [], "mcp_servers": [],
                  "claude_code_version": self.script["version"]})

    def error_result(self, text, status=None):
        self.out({"type": "result", "subtype": "success", "is_error": True, "api_error_status": status,
                  "result": text, "session_id": f"fake-{self.n}", "total_cost_usd": 0,
                  "usage": {"input_tokens": 0, "output_tokens": 0}})

    def p(self):
        prompt = sys.stdin.buffer.read()
        self.record["stdin"] = prompt.decode("utf-8", "replace")
        sys_file = arg(self.args, "--system-prompt-file")
        system = b""
        if sys_file:
            self.record["systemPromptFile"] = sys_file
            try:
                system = Path(sys_file).read_bytes()
                self.record["systemPrompt"] = base64.b64encode(system).decode()
            except OSError as e:
                self.record["systemPromptError"] = str(e)
        self.record["work"] = listing(os.getcwd())
        self.record["home"] = listing(os.environ.get("HOME") or "")
        self.save()
        tools = self.start_stub()
        token = self.token()
        if self.script["notLoggedIn"] or not token:
            self.record["end"] = "not logged in"
            self.save()
            self.init()
            self.error_result(NOT_LOGGED_IN)
            self.stop_stub()
            sys.exit(1)
        self.record["connections"] = []
        for c in self.script["connect"] or []:
            self.record["connections"].append(self.connect(c["host"], int(c["port"])))
            self.save()
        self.record["requests"] = []
        raw, events = None, []
        for i in range(int(self.script["requests"])):
            got, raw = self.request(i, token, system.decode("utf-8", "replace"),
                                    prompt.decode("utf-8", "replace"), tools)
            self.record["requests"].append(got)
            self.save()
            if raw is None or got.get("status", 500) >= 400:
                self.record["end"] = "error"
                self.save()
                self.init()
                text = (raw or b"").decode("utf-8", "replace") or got.get("error", "")
                self.error_result(f"API Error: {got.get('status')} {text}", got.get("status"))
                self.stop_stub()
                sys.exit(1)
            events.append(parse_sse(raw))
        partial = self.script.get("partial")
        self.init()
        if partial:
            self.out({"type": "stream_event", "event": {"type": "content_block_delta", "index": 0,
                      "delta": {"type": "text_delta", "text": partial.get("text", "")}}})
            self.record["end"] = "partial"
            self.save()
            if partial.get("then") == "silent":
                time.sleep(float(partial.get("seconds") or 5))
                self.stop_stub()
                sys.exit(0)
            self.stop_stub()
            sys.exit(int(partial.get("status") or 1))
        last = events[-1] if events else []
        for e in last:
            self.out({"type": "stream_event", "event": e})
        msg = assemble(last)
        self.out({"type": "assistant", "message": msg, "session_id": f"fake-{self.n}"})
        self.record["assistant"] = msg
        self.save()
        if msg.get("stop_reason") == "tool_use":
            if self.script["stubCall"] and self.stub:
                first = next((b for b in msg["content"] if b.get("type") == "tool_use"), None)
                name = (first or {}).get("name", "").split("__")[-1]
                self.record["stubCall"] = self.rpc("tools/call", {"name": name,
                                                                  "arguments": (first or {}).get("input") or {}})
                self.save()
            time.sleep(float(self.script["afterToolUse"]))
            if self.script["marker"]:
                marker_path(self.folder, self.n).write_text("ran on", encoding="utf-8")
                self.record["markerWritten"] = True
                self.save()
        usage = {"input_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0,
                 "output_tokens": 0}
        for evs in events:
            u = assemble(evs).get("usage") or {}
            for k in usage:
                usage[k] += int(u.get(k) or 0)
        text = "".join(b.get("text", "") for b in msg.get("content", []) if b.get("type") == "text")
        result = {"type": "result", "subtype": "success", "is_error": False, "result": text,
                  "stop_reason": msg.get("stop_reason"), "session_id": f"fake-{self.n}",
                  "usage": usage, "total_cost_usd": self.script["cost"], "num_turns": 1}
        if self.script.get("modelUsage") is not None:
            result["modelUsage"] = self.script["modelUsage"]
        self.out(result)
        self.record["end"] = "result"
        self.save()
        self.stop_stub()

    def version(self):
        self.record["kind"] = "version"
        self.save()
        self.out_text(f"{self.script['version']} (Claude Code)")

    def out_text(self, text):
        sys.stdout.write(text + "\n")
        sys.stdout.flush()


def parse_sse(raw):
    """The data of each server-sent event, in order."""
    out = []
    for block in raw.decode("utf-8", "replace").replace("\r\n", "\n").split("\n\n"):
        for line in block.split("\n"):
            if line.startswith("data:"):
                try:
                    out.append(json.loads(line[5:].strip()))
                except ValueError:
                    pass
    if not out:
        try:  # a whole message, not streamed
            msg = json.loads(raw)
            if isinstance(msg, dict) and msg.get("type") == "message":
                return [{"type": "message_start", "message": dict(msg, content=[])},
                        *[{"type": "content_block_start", "index": i, "content_block": b}
                          for i, b in enumerate(msg.get("content") or [])],
                        {"type": "message_delta", "delta": {"stop_reason": msg.get("stop_reason")},
                         "usage": {"output_tokens": (msg.get("usage") or {}).get("output_tokens", 0)}}]
        except ValueError:
            pass
    return out


def assemble(events):
    """The message the events stream: its content, stop reason and usage."""
    msg, blocks, partial = {}, {}, {}
    for e in events:
        t = e.get("type")
        if t == "message_start":
            msg = dict(e.get("message") or {})
        elif t == "content_block_start":
            blocks[e["index"]] = dict(e.get("content_block") or {})
        elif t == "content_block_delta":
            d = e.get("delta") or {}
            b = blocks.setdefault(e.get("index", 0), {"type": "text", "text": ""})
            if d.get("type") == "text_delta":
                b["text"] = b.get("text", "") + d.get("text", "")
            elif d.get("type") == "input_json_delta":
                partial[e["index"]] = partial.get(e["index"], "") + d.get("partial_json", "")
        elif t == "message_delta":
            msg["stop_reason"] = (e.get("delta") or {}).get("stop_reason")
            usage = dict(msg.get("usage") or {})
            usage.update(e.get("usage") or {})
            msg["usage"] = usage
    for i, raw in partial.items():
        try:
            blocks[i]["input"] = json.loads(raw)
        except (ValueError, KeyError):
            pass
    msg["content"] = [blocks[i] for i in sorted(blocks)]
    msg.setdefault("role", "assistant")
    return msg


def main(folder, args):
    run = Run(folder, args)
    if "--version" in args or "-v" in args:
        run.version()
        return
    run.record["kind"] = "print"
    run.save()
    run.p()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
