# SPDX-License-Identifier: Apache-2.0
"""The fake Anthropic API of area 1.11 (ARCHITECTURE.md, "drome's API, from area 1.11", "Test
doubles"): what the test build's seam `claude_code_upstream` puts in place of
`https://api.anthropic.com` and of `platform.claude.com`, over plain HTTP.

- `POST /v1/messages` (any query) is answered as Anthropic's Messages API answers: a message, or
  with `"stream": true` its server-sent events, `message_start` holding the input usage and
  `message_delta` the stop reason and the output usage, which is cumulative, as Anthropic's is.
  The answer is the next of those scripted, by the order the messages requests arrive; once they
  are spent, a text answer of its own. `every` answers every one with a status and an error body.
- Anything else — `HEAD /api/hello`, or `POST /v1/oauth/token` through the proxy's tunnel — is
  recorded and answered 200 with `{}`.

Every request is recorded as it arrived: its request line, its headers in order, as
[name, value], and its body, base64, with what was answered: its status and the bytes of the
body sent. `bearer` is the token of its `Authorization: Bearer` header, if any.

Control, beside common.Double's:
  POST /control/answers {"answers": [answer, ...]}, each {"status": 200, "blocks": [{"type":
      "text", "text"} | {"type": "tool_use", "id", "name", "input"}], "stop_reason", "usage":
      {"input", "cacheWrite", "cacheRead", "output"}}, any key left out taking the default;
  POST /control/every {"status": n, "message": text}, or {} to answer as scripted again.

    python anthropic.py [--port N]
"""
import argparse
import base64
import json
import os
import sys
import threading
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from common import Double, Handler, serve  # noqa: E402

DEFAULT_TEXT = "the fake Anthropic API's answer"
DEFAULT_USAGE = {"input": 10, "cacheWrite": 0, "cacheRead": 0, "output": 5}
ERROR_TYPES = {400: "invalid_request_error", 401: "authentication_error", 403: "permission_error",
               404: "not_found_error", 429: "rate_limit_error", 500: "api_error", 529: "overloaded_error"}


def usage_of(answer):
    u = dict(DEFAULT_USAGE)
    u.update(answer.get("usage") or {})
    return u


def blocks_of(answer):
    return answer.get("blocks") or [{"type": "text", "text": DEFAULT_TEXT}]


def stop_of(answer):
    if answer.get("stop_reason"):
        return answer["stop_reason"]
    return "tool_use" if any(b.get("type") == "tool_use" for b in blocks_of(answer)) else "end_turn"


def message(answer, model):
    u = usage_of(answer)
    content = []
    for b in blocks_of(answer):
        if b.get("type") == "tool_use":
            content.append({"type": "tool_use", "id": b.get("id") or f"toolu_{uuid.uuid4().hex[:20]}",
                            "name": b["name"], "input": b.get("input") or {}})
        else:
            content.append({"type": "text", "text": b.get("text", "")})
    return {"id": f"msg_{uuid.uuid4().hex[:24]}", "type": "message", "role": "assistant",
            "model": model, "content": content, "stop_reason": stop_of(answer), "stop_sequence": None,
            "usage": {"input_tokens": u["input"], "cache_creation_input_tokens": u["cacheWrite"],
                      "cache_read_input_tokens": u["cacheRead"], "output_tokens": u["output"]}}


def events(answer, model):
    """The server-sent events of the answer, as Anthropic streams a message: (event, data)."""
    msg = message(answer, model)
    usage = msg["usage"]
    start = dict(msg, content=[], stop_reason=None,
                 usage=dict(usage, output_tokens=min(1, usage["output_tokens"])))
    out = [("message_start", {"type": "message_start", "message": start})]
    for i, block in enumerate(msg["content"]):
        if block["type"] == "tool_use":
            out.append(("content_block_start", {"type": "content_block_start", "index": i,
                                                "content_block": dict(block, input={})}))
            raw = json.dumps(block["input"])
            for k in range(0, len(raw), 16):
                out.append(("content_block_delta", {"type": "content_block_delta", "index": i, "delta": {
                    "type": "input_json_delta", "partial_json": raw[k:k + 16]}}))
        else:
            out.append(("content_block_start", {"type": "content_block_start", "index": i,
                                                "content_block": {"type": "text", "text": ""}}))
            text = block["text"]
            for k in range(0, len(text), 12):
                out.append(("content_block_delta", {"type": "content_block_delta", "index": i, "delta": {
                    "type": "text_delta", "text": text[k:k + 12]}}))
        out.append(("content_block_stop", {"type": "content_block_stop", "index": i}))
    out.append(("message_delta", {"type": "message_delta",
                                  "delta": {"stop_reason": msg["stop_reason"], "stop_sequence": None},
                                  "usage": {"output_tokens": usage["output_tokens"]}}))
    out.append(("message_stop", {"type": "message_stop"}))
    return out


def sse(answer, model):
    return b"".join(f"event: {e}\ndata: {json.dumps(d)}\n\n".encode() for e, d in events(answer, model))


def error_body(status, text):
    return {"type": "error", "error": {"type": ERROR_TYPES.get(status, "api_error"),
                                       "message": text or f"status {status}"}}


class Fake(Double):
    def __init__(self):
        super().__init__()
        self.answers = []
        self.every = None
        self.messages = 0  # the messages requests answered so far

    def control(self, path, body):
        if path == "answers":
            with self.lock:
                self.answers = list(body.get("answers") or [])
            return {}
        if path == "every":
            with self.lock:
                self.every = dict(body) if body.get("status") else None
            return {}
        if path == "reset":
            with self.lock:
                self.answers, self.every, self.messages = [], None, 0
        return super().control(path, body)

    def next_answer(self):
        """The answer to the next messages request, with its number, the lock held."""
        self.messages += 1
        if self.every:
            return self.messages, {"status": self.every["status"], "message": self.every.get("message")}
        i = self.messages - 1
        return self.messages, (self.answers[i] if i < len(self.answers) else {})


class FakeHandler(Handler):
    def body(self):
        """The request's body, whole: by its Content-Length, or its chunks, de-chunked."""
        if "chunked" not in (self.headers.get("Transfer-Encoding") or "").lower():
            return super().body()
        out = b""
        while True:
            size = int(self.rfile.readline().split(b";", 1)[0].strip() or b"0", 16)
            if size == 0:
                while self.rfile.readline() not in (b"\r\n", b"\n", b""):
                    pass
                return out
            out += self.rfile.read(size)
            self.rfile.readline()

    def handle_any(self, method):
        if method == "POST" and self.handle_control():
            return
        raw = self.body() if method != "HEAD" else b""
        headers = [[k, v] for k, v in self.headers.items()]
        auth = self.headers.get("Authorization") or ""
        entry = {"method": method, "target": self.path, "requestLine": self.requestline,
                 "headers": headers, "body": base64.b64encode(raw).decode(),
                 "bearer": auth[7:] if auth.lower().startswith("bearer ") else None}
        path = self.path.split("?", 1)[0]
        d = self.double
        if method == "POST" and path == "/v1/messages":
            try:
                req = json.loads(raw or b"{}")
            except ValueError:
                req = {}
            with d.lock:
                n, answer = d.next_answer()
            entry["messages"] = n
            status = int(answer.get("status") or 200)
            if status >= 400:
                data = json.dumps(error_body(status, answer.get("message"))).encode()
                ctype = "application/json"
            elif req.get("stream"):
                data, ctype = sse(answer, req.get("model") or ""), "text/event-stream"
            else:
                data = json.dumps(message(answer, req.get("model") or "")).encode()
                ctype = "application/json"
        else:
            status, data, ctype = 200, b"{}", "application/json"
        entry["status"], entry["sent"] = status, base64.b64encode(data).decode()
        d.record(entry)
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("request-id", f"req_{uuid.uuid4().hex[:24]}")
        self.end_headers()
        if method != "HEAD":
            self.wfile.write(data)

    def do_POST(self):
        self.handle_any("POST")

    def do_GET(self):
        self.handle_any("GET")

    def do_HEAD(self):
        self.handle_any("HEAD")


def body_bytes(entry):
    """A recorded request's body, as bytes."""
    return base64.b64decode(entry.get("body") or "")


def sent_bytes(entry):
    """What the fake answered a recorded request with: its body, as bytes."""
    return base64.b64decode(entry.get("sent") or "")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=0)
    serve(Fake(), FakeHandler, p.parse_args().port)


if __name__ == "__main__":
    threading.current_thread().name = "anthropic"
    main()
