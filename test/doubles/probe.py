# SPDX-License-Identifier: Apache-2.0
"""probe-reads and probe-acts: an MCP tool on the Streamable HTTP transport that records every
invocation (ARCHITECTURE.md, "Tools: `mcp://` is Streamable HTTP").

    python probe.py --name probe-reads        prints {"port": n}, then serves on 127.0.0.1:n

drome reaches it as mcp://127.0.0.1:n/mcp. Each tools/call is recorded with its tool name,
arguments, _meta["drome/idempotencyKey"], the Authorization header, and the job log as
view(show='log') returned it when the call arrived. It answers with the result the scenario scripted,
as one text part, recorded under "result" — or, past 64 KiB, as "result_sha256" and
"result_bytes", so that a large result is not copied into every reading of what was received.

Control, JSON over POST /control/<name>:
    configure {"socket", "job"}          where the job log is read from
    script {"results": [...], "then": s} the result of the 1st, 2nd... invocation, then s for
                                         every later one; unscripted, "<name> result <n>"
    answer {"match": {k: v, ...},        the invocations whose arguments hold every k: v get
            "results": [...], "then": s} these results instead, counted among themselves: a
                                         program asks the test what to do by such a call, and
                                         other calls in between do not move its count
    unanswer {"match": {k: v, ...}}      forgets the answers declared with exactly that match, so
                                         that the next invocation that holds it is answered by
                                         what is declared after (area 5.2)
    annotations {...}                    the tool annotations tools/list reports
    listing {"tools": [...]}             what tools/list answers from now on, each entry as given
                                         (area 1.13); unset, the one tool of its own name
    listings                             {"listings": n}, how many tools/list it has answered
    hold {"match": {k: v, ...}}          an invocation whose arguments hold every k: v is
                                         recorded, then waits for release before it is answered
    release                              lets every held invocation be answered
    release {"match": {k: v, ...}}       lets go only what the hold of exactly that match holds
    received                             {"received": [every invocation, in order]}
    reset                                forgets what was received and the job
"""
import argparse
import hashlib
import json
import threading
import uuid

try:
    from .common import Double, Handler, serve
except ImportError:  # run as a script
    from common import Double, Handler, serve

PROTOCOL = "2025-06-18"
WAIT = 120.0  # the longest a held invocation waits for release
RECORDED = 65536  # a longer result is recorded as its digest and size, not its text


class Probe(Double):
    def __init__(self, name):
        super().__init__()
        self.name = name
        self.results = []
        self.then = None
        self.annotations = None
        self.holds = []    # [match, threading.Event], each set once its hold is let go
        self.answers = []  # {"match", "results", "then", "n"}, the first that matches answers
        self.listing = None  # what tools/list answers, when a step set it (area 1.13)
        self.lists = 0       # how many tools/list it has answered

    def control(self, path, body):
        if path == "hold":
            with self.lock:
                # A new hold arms every hold again, as one event for them all did.
                for _, event in self.holds:
                    event.clear()
                self.holds.append((dict(body.get("match") or {}), threading.Event()))
            return {}
        if path == "release":
            match = (body or {}).get("match")
            with self.lock:
                for m, event in self.holds:
                    if match is None or m == match:
                        event.set()
            return {}
        if path == "script":
            with self.lock:
                self.results = list(body.get("results") or [])
                self.then = body.get("then")
            return {}
        if path == "answer":
            with self.lock:
                self.answers.append({"match": dict(body.get("match") or {}),
                                     "results": list(body.get("results") or []),
                                     "then": body.get("then"), "n": 0})
            return {}
        if path == "unanswer":
            match = dict((body or {}).get("match") or {})
            with self.lock:
                self.answers = [a for a in self.answers if a["match"] != match]
            return {}
        if path == "annotations":
            self.annotations = body or None
            return {}
        if path == "listing":
            with self.lock:
                self.listing = list((body or {}).get("tools") or [])
            return {}
        if path == "listings":
            with self.lock:
                return {"listings": self.lists}
        if path == "reset":
            with self.lock:
                for _, event in self.holds:
                    event.set()
                self.results, self.then, self.holds, self.answers = [], None, [], []
        return super().control(path, body)

    def held(self, arguments):
        """The event a call with these arguments waits for: that of the first hold matching them
        not yet let go, or None."""
        args = arguments if isinstance(arguments, dict) else {}
        with self.lock:
            for m, event in self.holds:
                if not event.is_set() and all(args.get(k) == v for k, v in m.items()):
                    return event
        return None

    def result_for(self, n, arguments=None):
        args = arguments if isinstance(arguments, dict) else {}
        with self.lock:
            for a in self.answers:
                if all(args.get(k) == v for k, v in a["match"].items()):
                    a["n"] += 1
                    if a["n"] <= len(a["results"]):
                        return a["results"][a["n"] - 1]
                    if a["then"] is not None:
                        return a["then"]
                    break
            if n <= len(self.results):
                return self.results[n - 1]
            if self.then is not None:
                return self.then
        return f"{self.name} result {n}"


class ProbeHandler(Handler):
    def do_GET(self):
        # No server-initiated stream: the transport lets a server refuse it with 405.
        self.send_json(405, {"error": "no event stream"}, {"Allow": "POST, DELETE"})

    def do_DELETE(self):
        self.send_json(200, {})

    def do_POST(self):
        if self.handle_control():
            return
        if self.path.rstrip("/") != "/mcp":
            self.send_json(404, {"error": f"no endpoint {self.path}"})
            return
        try:
            message = json.loads(self.body() or b"null")
        except ValueError:
            self.send_json(400, {"jsonrpc": "2.0", "id": None,
                                 "error": {"code": -32700, "message": "parse error"}})
            return
        batch = isinstance(message, list)
        answers = [a for a in (self.answer(m) for m in (message if batch else [message])) if a]
        if not answers:
            self.send_response(202)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        session = self.headers.get("Mcp-Session-Id") or uuid.uuid4().hex
        self.send_json(200, answers if batch else answers[0], {"Mcp-Session-Id": session})

    def answer(self, m):
        if not isinstance(m, dict) or "method" not in m:
            return None  # a response or a malformed message: nothing to answer
        if "id" not in m:
            return None  # a notification
        method, params = m["method"], m.get("params") or {}
        ok = lambda result: {"jsonrpc": "2.0", "id": m["id"], "result": result}  # noqa: E731
        if method == "initialize":
            return ok({"protocolVersion": params.get("protocolVersion") or PROTOCOL,
                       "capabilities": {"tools": {"listChanged": False}},
                       "serverInfo": {"name": self.double.name, "version": "1"}})
        if method == "ping":
            return ok({})
        if method == "tools/list":
            with self.double.lock:
                self.double.lists += 1
                listing = self.double.listing
            if listing is not None:
                return ok({"tools": json.loads(json.dumps(listing))})
            tool = {"name": self.double.name, "description": "a test tool that records its calls",
                    "inputSchema": {"type": "object"}}
            if self.double.annotations:
                tool["annotations"] = self.double.annotations
            return ok({"tools": [tool]})
        if method == "tools/call":
            return ok(self.invoke(params))
        return {"jsonrpc": "2.0", "id": m["id"],
                "error": {"code": -32601, "message": f"no method {method}"}}

    def invoke(self, params):
        meta = params.get("_meta") or {}
        entry = {
            "tool": params.get("name"),
            "arguments": params.get("arguments"),
            "meta": meta,
            "idempotencyKey": meta.get("drome/idempotencyKey"),
            "authorization": self.headers.get("Authorization"),
        }
        # The log is read before the call is counted as answered, so what it holds is what the
        # log held when the tool received the call (FS-1).
        entry["log"] = self.double.log.snapshot()
        n = self.double.record(entry)
        event = self.double.held(entry["arguments"])
        if event is not None:
            entry["held"] = True
            event.wait(WAIT)
        text = self.double.result_for(n, entry["arguments"])
        if len(text) <= RECORDED:
            entry["result"] = text
        else:
            data = text.encode()
            entry.update(result_sha256=hashlib.sha256(data).hexdigest(), result_bytes=len(data))
        return {"content": [{"type": "text", "text": text}], "isError": False}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--name", required=True)
    p.add_argument("--port", type=int, default=0)
    a = p.parse_args()
    serve(Probe(a.name), ProbeHandler, a.port)


if __name__ == "__main__":
    main()
