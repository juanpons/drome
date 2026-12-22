# SPDX-License-Identifier: Apache-2.0
"""An OpenAI-compatible chat endpoint in front of Claude Code's `claude -p`.

drome's gateway speaks OpenAI chat completions only, so this lets a drome Model point at
Claude Code, billed to the Claude subscription the CLI is logged in with. It is a prototype
outside drome: nothing in drome knows it exists.

Each request runs one `claude -p` with every built-in tool off, no session saved, no settings,
CLAUDE.md or skills loaded, and the request's system messages as the whole system prompt.

Tool calls are relayed, not run. A request's `tools` are offered to Claude through the stub MCP
server (stub_mcp.py), which lists them and runs none. When Claude calls one, the shim stops
claude and answers with `tool_calls`, as any OpenAI server does; the caller runs the tool and
sends the result in its next request.

    python tools/python/claude_shim/shim.py --port 8642

Standard library only. See README.md beside this file.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DEFAULT_MODELS = ["sonnet", "opus", "haiku"]
STUB = Path(__file__).resolve().parent / "stub_mcp.py"
MCP_SERVER = "drome"
MCP_PREFIX = f"mcp__{MCP_SERVER}__"


class BadRequest(Exception):
    pass


# --------------------------------------------------------------------------------------------
# The request, as a prompt for `claude -p`


def text_of(content) -> str:
    """A message's content as text: a string, or the text parts of a list of parts."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                parts.append(part.get("text", ""))
            elif isinstance(part, str):
                parts.append(part)
            else:
                kind = part.get("type") if isinstance(part, dict) else type(part).__name__
                raise BadRequest(f"unsupported content part: {kind}")
        return "\n".join(parts)
    raise BadRequest("message content must be a string or a list of parts")


def to_prompt(messages: list) -> tuple[str, str]:
    """(system prompt, prompt) for a list of chat messages.

    System messages, wherever they are, become the system prompt, in order. A single user
    message is sent as it is. A longer conversation is sent as a transcript, each turn in a tag
    naming its role; earlier tool calls and their results are tags too. Claude answers the last
    user turn, or carries on after the last tool result.
    """
    if not isinstance(messages, list) or not messages:
        raise BadRequest("messages must be a non-empty list")
    system, turns = [], []
    for m in messages:
        role = m.get("role")
        if role in ("system", "developer"):
            system.append(text_of(m.get("content")))
        elif role == "user":
            turns.append(("user", text_of(m.get("content"))))
        elif role == "assistant":
            body = text_of(m.get("content"))
            for call in m.get("tool_calls") or []:
                fn = call.get("function") or {}
                body += (("\n" if body else "") +
                         f'<tool_call id="{call.get("id", "")}" name="{fn.get("name", "")}">'
                         f'{fn.get("arguments") or "{}"}</tool_call>')
            turns.append(("assistant", body))
        elif role == "tool":
            turns.append(("tool_result", text_of(m.get("content")), m.get("tool_call_id", "")))
        else:
            raise BadRequest(f"unsupported role: {role}")
    if not turns or turns[-1][0] not in ("user", "tool_result"):
        raise BadRequest("the last non-system message must be from the user or a tool")
    if len(turns) == 1:
        return "\n\n".join(system), turns[0][1]
    names = {}  # tool call id -> tool name, to name each result
    for m in messages:
        for call in m.get("tool_calls") or []:
            names[call.get("id", "")] = (call.get("function") or {}).get("name", "")
    has_tools = any(t[0] == "tool_result" for t in turns)
    lines = ["Below is the conversation so far, each turn in a tag naming who said it. You are the assistant."]
    if has_tools:
        lines.append(
            "Your <tool_call> tags are tool calls you already made, and each <tool_result> is what that "
            "call returned: those calls have been run and are done. Never make one again; build on its result.")
    if turns[-1][0] == "tool_result":
        lines.append("The last turn is a tool result: carry on from it, toward what the user asked.")
    else:
        lines.append("Reply to the last user turn.")
    lines += ["Write your reply's text only, with no tag. To call a tool, call it; never write a tag.", ""]
    for turn in turns:
        if turn[0] == "tool_result":
            lines += [f'<tool_result id="{turn[2]}" name="{names.get(turn[2], "")}">', turn[1], "</tool_result>", ""]
        else:
            lines += [f"<{turn[0]}>", turn[1], f"</{turn[0]}>", ""]
    return "\n\n".join(system), "\n".join(lines).rstrip() + "\n"


def tool_instruction(tool_choice) -> str:
    """A line for the system prompt when the request forces a tool call; claude has no switch."""
    if tool_choice == "required":
        return "You must answer by calling one of your tools."
    if isinstance(tool_choice, dict):
        name = (tool_choice.get("function") or {}).get("name")
        if name:
            return f"You must answer by calling the tool {MCP_PREFIX}{name}."
    return ""


# --------------------------------------------------------------------------------------------
# Running claude


class Runner:
    def __init__(self, claude_cmd: list[str], max_concurrent: int, extra_args: list[str]):
        self.claude_cmd = claude_cmd
        self.slots = threading.BoundedSemaphore(max_concurrent)
        self.extra_args = extra_args
        self.workdir = tempfile.mkdtemp(prefix="claude-shim-")  # empty: no CLAUDE.md, no project

    def start(self, model: str, system: str, prompt: str, tools: list | None, max_tokens: int | None):
        """Starts claude; returns (process, files to remove when it is done)."""
        files = []

        def temp(prefix, suffix, text):
            fd, path = tempfile.mkstemp(prefix=prefix, suffix=suffix, dir=self.workdir)
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            files.append(path)
            return path

        args = self.claude_cmd + [
            "-p",
            "--model", model,
            "--tools", "",
            "--system-prompt-file", temp("system-", ".txt", system),
            "--no-session-persistence",
            "--setting-sources", "local",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--output-format", "stream-json",
            "--verbose",
            "--include-partial-messages",
        ]
        if tools:
            tools_path = temp("tools-", ".json", json.dumps(tools))
            config = {"mcpServers": {MCP_SERVER: {
                "type": "stdio", "command": sys.executable, "args": [str(STUB), tools_path]}}}
            args += ["--mcp-config", temp("mcp-", ".json", json.dumps(config))]
        args += self.extra_args
        env = dict(os.environ)
        env["ENABLE_TOOL_SEARCH"] = "false"  # every tool in the request, loaded up front
        if max_tokens:
            env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(max_tokens)
        proc = subprocess.Popen(args, cwd=self.workdir, env=env, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def feed():  # the prompt goes on stdin, so its size is not bounded by the command line
            try:
                proc.stdin.write(prompt.encode("utf-8"))
                proc.stdin.close()
            except OSError:
                pass
        threading.Thread(target=feed, daemon=True).start()
        return proc, files


def error_status(result: dict) -> tuple[int, str, str]:
    """(HTTP status, OpenAI error type, code) for a result claude marked is_error."""
    text = str(result.get("result", "")).lower()
    api = result.get("api_error_status")
    if api == 429 or "limit" in text and ("usage" in text or "rate" in text) or "overloaded" in text:
        return 429, "rate_limit_error", "rate_limit_exceeded"
    if "not logged in" in text or "/login" in text or api == 401:
        return 401, "authentication_error", "not_logged_in"
    if "prompt is too long" in text or "context" in text and "exceed" in text:
        return 400, "invalid_request_error", "context_length_exceeded"
    return 502, "api_error", "claude_error"


def usage_of(u: dict) -> dict:
    u = u or {}
    prompt = (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0)
    completion = u.get("output_tokens") or 0
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": prompt + completion,
        "prompt_tokens_details": {"cached_tokens": u.get("cache_read_input_tokens") or 0},
    }


def openai_name(name: str) -> str:
    return name[len(MCP_PREFIX):] if name.startswith(MCP_PREFIX) else name


def read_events(proc):
    """What claude says, as events:

    ("text", str); ("tool_calls", [{id, name, arguments}]); ("done", finish_reason, usage);
    ("error", status, type, code, message); ("cut", message) when claude ends with no result.

    The first message with a tool call ends the reply: claude is not let run the call.
    """
    calls: dict[int, dict] = {}
    usage: dict = {}
    for raw in proc.stdout:
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        kind = event.get("type")
        if kind == "stream_event":
            ev = event.get("event") or {}
            etype = ev.get("type")
            if etype == "message_start":
                calls = {}
                usage = dict((ev.get("message") or {}).get("usage") or {})
            elif etype == "content_block_start":
                block = ev.get("content_block") or {}
                if block.get("type") == "tool_use":
                    calls[ev.get("index", len(calls))] = {"id": block.get("id"), "name": block.get("name"), "arguments": ""}
            elif etype == "content_block_delta":
                delta = ev.get("delta") or {}
                if delta.get("type") == "text_delta" and delta.get("text"):
                    yield ("text", delta["text"])
                elif delta.get("type") == "input_json_delta" and ev.get("index") in calls:
                    calls[ev["index"]]["arguments"] += delta.get("partial_json", "")
            elif etype == "message_delta":
                usage.update((ev.get("usage") or {}))
                if (ev.get("delta") or {}).get("stop_reason") == "tool_use" and calls:
                    yield ("tool_calls", [calls[i] for i in sorted(calls)])
                    yield ("done", "tool_calls", usage_of(usage))
                    return
        elif kind == "assistant":
            # The whole message; a tool call the partial events did not show is taken from it.
            content = (event.get("message") or {}).get("content") or []
            uses = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]
            if uses and not calls:
                yield ("tool_calls", [{"id": b.get("id"), "name": b.get("name"),
                                       "arguments": json.dumps(b.get("input") or {})} for b in uses])
                yield ("done", "tool_calls", usage_of((event.get("message") or {}).get("usage") or usage))
                return
        elif kind == "result":
            if event.get("is_error"):
                yield ("error", *error_status(event), str(event.get("result")))
            else:
                finish = "length" if event.get("stop_reason") == "max_tokens" else "stop"
                yield ("done", finish, usage_of(event.get("usage")))
            return
    yield ("cut", proc.stderr.read().decode("utf-8", "replace")[-500:])


def as_openai_calls(calls: list[dict]) -> list[dict]:
    return [{"id": c["id"] or "call_" + uuid.uuid4().hex[:24], "type": "function",
             "function": {"name": openai_name(c["name"] or ""), "arguments": c["arguments"] or "{}"}}
            for c in calls]


# --------------------------------------------------------------------------------------------
# HTTP


class Handler(BaseHTTPRequestHandler):
    server_version = "claude-shim/0.2"
    protocol_version = "HTTP/1.1"

    # set by main()
    runner: Runner
    models: list[str]
    token: str | None
    quiet: bool

    def log_message(self, fmt, *args):
        if not self.quiet:
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # -- helpers

    def send_json(self, status: int, body: dict):
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_error_json(self, status: int, message: str, etype: str = "invalid_request_error", code: str | None = None):
        self.send_json(status, {"error": {"message": message, "type": etype, "code": code}})

    def authorized(self) -> bool:
        return not self.token or self.headers.get("Authorization", "") == f"Bearer {self.token}"

    def path_is(self, *suffixes: str) -> bool:
        p = self.path.split("?", 1)[0].rstrip("/")
        return any(p == s or p == "/v1" + s for s in suffixes)

    # -- routes

    def do_GET(self):
        if not self.authorized():
            return self.send_error_json(401, "missing or wrong bearer token", "authentication_error", "invalid_api_key")
        if self.path_is("/models"):
            now = int(time.time())
            return self.send_json(200, {"object": "list", "data": [
                {"id": m, "object": "model", "created": now, "owned_by": "claude-code"} for m in self.models]})
        if self.path_is("/health", ""):
            return self.send_json(200, {"ok": True})
        self.send_error_json(404, f"no route {self.path}", code="not_found")

    def do_POST(self):
        if not self.authorized():
            return self.send_error_json(401, "missing or wrong bearer token", "authentication_error", "invalid_api_key")
        if not self.path_is("/chat/completions"):
            return self.send_error_json(404, f"no route {self.path}", code="not_found")
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            model = body.get("model")
            if not model or not isinstance(model, str):
                raise BadRequest("model is required")
            if (body.get("n") or 1) != 1:
                raise BadRequest("n must be 1")
            tool_choice = body.get("tool_choice")
            tools = [] if tool_choice == "none" else (body.get("tools") or [])
            for t in tools:
                if t.get("type", "function") != "function" or not (t.get("function") or {}).get("name"):
                    raise BadRequest("only function tools with a name are served")
            system, prompt = to_prompt(body.get("messages"))
            if tools and tool_instruction(tool_choice):
                system = (system + "\n\n" if system else "") + tool_instruction(tool_choice)
        except BadRequest as e:
            return self.send_error_json(400, str(e))
        except (ValueError, AttributeError, TypeError) as e:
            return self.send_error_json(400, f"bad request body: {e}")

        max_tokens = body.get("max_completion_tokens") or body.get("max_tokens")
        with self.runner.slots:
            proc, files = self.runner.start(model, system, prompt, tools, max_tokens)
            try:
                events = read_events(proc)
                if body.get("stream"):
                    include_usage = bool((body.get("stream_options") or {}).get("include_usage"))
                    self.stream_reply(events, model, include_usage)
                else:
                    self.whole_reply(events, model)
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
                for pipe in (proc.stdout, proc.stderr):
                    if pipe:
                        pipe.close()
                for f in files:
                    try:
                        os.remove(f)
                    except OSError:
                        pass

    # -- replies

    def whole_reply(self, events, model: str):
        text, calls = [], []
        for ev in events:
            if ev[0] == "text":
                text.append(ev[1])
            elif ev[0] == "tool_calls":
                calls = as_openai_calls(ev[1])
            elif ev[0] == "error":
                return self.send_error_json(ev[1], ev[4], ev[2], ev[3])
            elif ev[0] == "cut":
                return self.send_error_json(502, f"claude gave no result: {ev[1]}", "api_error", "claude_error")
            elif ev[0] == "done":
                message = {"role": "assistant", "content": "".join(text) if text or not calls else None}
                if calls:
                    message["tool_calls"] = calls
                return self.send_json(200, {
                    "id": "chatcmpl-" + uuid.uuid4().hex, "object": "chat.completion",
                    "created": int(time.time()), "model": model,
                    "choices": [{"index": 0, "message": message, "finish_reason": ev[1]}],
                    "usage": ev[2]})

    def stream_reply(self, events, model: str, include_usage: bool):
        cid = "chatcmpl-" + uuid.uuid4().hex
        created = int(time.time())

        def chunk(delta: dict, finish: str | None = None) -> dict:
            return {"id": cid, "object": "chat.completion.chunk", "created": created, "model": model,
                    "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}

        started = False

        def start():
            nonlocal started
            if not started:
                # Headers wait for claude's first word, so an error before it gets a status.
                self.start_sse()
                self.sse(chunk({"role": "assistant", "content": ""}))
                started = True

        try:
            for ev in events:
                if ev[0] == "text":
                    start()
                    self.sse(chunk({"content": ev[1]}))
                elif ev[0] == "tool_calls":
                    start()
                    calls = as_openai_calls(ev[1])
                    self.sse(chunk({"tool_calls": [dict(c, index=i) for i, c in enumerate(calls)]}))
                elif ev[0] in ("error", "cut"):
                    if started:
                        return self.end_sse_cut()  # no finish_reason: the caller reads it as cut off
                    if ev[0] == "error":
                        return self.send_error_json(ev[1], ev[4], ev[2], ev[3])
                    return self.send_error_json(502, f"claude gave no result: {ev[1]}", "api_error", "claude_error")
                elif ev[0] == "done":
                    start()
                    self.sse(chunk({}, ev[1]))
                    if include_usage:
                        self.sse({"id": cid, "object": "chat.completion.chunk", "created": created,
                                  "model": model, "choices": [], "usage": ev[2]})
                    self.write_chunk(b"data: [DONE]\n\n")
                    self.wfile.write(b"0\r\n\r\n")
                    self.wfile.flush()
                    return
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return  # the caller went away; do_POST kills claude

    def start_sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

    def sse(self, obj: dict):
        self.write_chunk(b"data: " + json.dumps(obj).encode("utf-8") + b"\n\n")

    def write_chunk(self, data: bytes):
        self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))
        self.wfile.flush()

    def end_sse_cut(self):
        try:
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        except OSError:
            pass
        self.close_connection = True


def main(argv=None):
    ap = argparse.ArgumentParser(description="OpenAI-compatible chat endpoint in front of `claude -p`.")
    ap.add_argument("--host", default="127.0.0.1", help="address to listen on (default 127.0.0.1; 0.0.0.0 to serve the LAN)")
    ap.add_argument("--port", type=int, default=8642)
    ap.add_argument("--claude", default=None, help="the claude command (default: claude on PATH)")
    ap.add_argument("--models", default=",".join(DEFAULT_MODELS), help="ids /v1/models lists, comma-separated; any id is passed on to --model")
    ap.add_argument("--max-concurrent", type=int, default=2, help="claude processes at once; more requests wait")
    ap.add_argument("--token-env", default="CLAUDE_SHIM_TOKEN", help="environment variable holding the bearer token callers must send; unset, no token is asked")
    ap.add_argument("--extra", default="", help="more arguments for claude, e.g. \"--effort low\"")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    if a.claude:
        cmd = shlex.split(a.claude)
    else:
        found = shutil.which("claude")
        if not found:
            ap.error("claude is not on PATH; pass --claude")
        cmd = [found]

    Handler.runner = Runner(cmd, a.max_concurrent, shlex.split(a.extra))
    Handler.models = [m for m in a.models.split(",") if m]
    Handler.token = os.environ.get(a.token_env) or None
    Handler.quiet = a.quiet
    if a.host not in ("127.0.0.1", "localhost", "::1") and not Handler.token:
        print(f"warning: listening on {a.host} with no token; set {a.token_env}", file=sys.stderr)

    server = ThreadingHTTPServer((a.host, a.port), Handler)
    server.daemon_threads = True
    print(f"claude-shim on http://{a.host}:{a.port}/v1 -> {' '.join(cmd)}", file=sys.stderr, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
