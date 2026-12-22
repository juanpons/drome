# SPDX-License-Identifier: Apache-2.0
"""The recording proxy in front of a test agora (BEHAVIOUR-SPECS.md, 10.10 and 10.11;
ARCHITECTURE.md, "The agora, from areas 10.9 to 10.11", "Seams and doubles these parts add"): the
agora is the real `agora` binary, and this stands between it and whoever calls it, so that a test
reads every request the agora received and what it answered.

    python agora_proxy.py --upstream <port>     prints {"port": n}, then serves on 127.0.0.1:n

Every request but a control is sent on to 127.0.0.1:<upstream> as it came, its method, path,
headers and body, and the answer is given back as the agora gave it, whole: a held read is held
here as long as the agora holds it. An agora that does not answer is a 502 here. Stopping this
process is stopping the test agora for its callers: nothing listens at its port any more.

Control, JSON over POST /control/<name>, beside common.py's:
    upstream {"port": n}           where requests are sent on to
    fault {"fault": "input-required" | null}
                                   with "input-required", a `tools/call` of `messages` that asks
                                   to wait and declares tasks is answered here, not by the agora,
                                   with a task that is `working`; every `tasks/get` of it answers
                                   `input_required` with one elicitation; `tasks/cancel` ends it
                                   `cancelled`; a `tasks/update` of it is answered, and recorded
    received                       every request, in order: {"http", "path", "headers" (lower
                                   case), "authorization", "method", "id", "meta", "name",
                                   "arguments", "taskId", "declaresTasks", "idempotencyKey",
                                   "forwarded", "status", "answer" (the JSON-RPC answer, read from
                                   JSON or from an event stream, or None), "result", "error",
                                   "at", "answeredAt"}
"""
import argparse
import http.client
import json
import time
import uuid

try:
    from .common import Double, Handler, serve
except ImportError:  # run as a script
    from common import Double, Handler, serve

CAPS = "io.modelcontextprotocol/clientCapabilities"
TASKS = "io.modelcontextprotocol/tasks"
KEY = "drome/idempotencyKey"
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
       "transfer-encoding", "upgrade", "host", "content-length"}
UPSTREAM_WAIT = 400.0     # a held read is 300 seconds at most (FS-819)
POLL_MS = 250


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def answers(raw, content_type, ident):
    """The JSON-RPC answer in a body: the document itself, or the event that answers `ident`."""
    if "text/event-stream" in (content_type or ""):
        found, data = None, []
        for line in raw.decode("utf-8", "replace").splitlines() + [""]:
            if line.startswith("data:"):
                data.append(line[5:].lstrip(" "))
            elif not line.strip() and data:
                try:
                    doc = json.loads("\n".join(data))
                except ValueError:
                    doc = None
                data = []
                if isinstance(doc, dict) and ("result" in doc or "error" in doc) and doc.get("id") == ident:
                    found = doc
        return found
    try:
        doc = json.loads(raw) if raw else None
    except ValueError:
        return None
    return doc if isinstance(doc, dict) else None


class Proxy(Double):
    def __init__(self, upstream):
        super().__init__()
        self.upstream = upstream
        self.fault = None
        self.tasks = {}      # a task this proxy answered with: {"status", "createdAt"}

    def control(self, path, body):
        if path == "upstream":
            with self.lock:
                self.upstream = int(body["port"])
            return {}
        if path == "fault":
            with self.lock:
                self.fault = body.get("fault")
            return {}
        if path == "release":
            return {}
        return super().control(path, body)


class ProxyHandler(Handler):
    def entry(self, raw):
        e = {"http": self.command, "path": self.path,
             "headers": {k.lower(): v for k, v in self.headers.items()},
             "authorization": self.headers.get("Authorization"), "method": None, "id": None,
             "meta": {}, "name": None, "arguments": None, "taskId": None, "declaresTasks": False,
             "idempotencyKey": None, "forwarded": False, "status": None, "answer": None,
             "result": None, "error": None, "answeredAt": None}
        try:
            m = json.loads(raw) if raw else None
        except ValueError:
            m = None
        if isinstance(m, dict) and "method" in m:
            params = m.get("params") if isinstance(m.get("params"), dict) else {}
            meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
            caps = meta.get(CAPS) if isinstance(meta.get(CAPS), dict) else {}
            e.update(method=m["method"], id=m.get("id"), meta=meta, name=params.get("name"),
                     arguments=params.get("arguments"), taskId=params.get("taskId"),
                     declaresTasks=TASKS in (caps.get("extensions") or {}),
                     idempotencyKey=meta.get(KEY))
        self.double.record(e)
        return e

    def answered(self, e, status, message):
        with self.double.lock:
            e["status"], e["answer"], e["answeredAt"] = status, message, time.time()
            if isinstance(message, dict):
                e["result"], e["error"] = message.get("result"), message.get("error")

    def own(self, e, result):
        message = {"jsonrpc": "2.0", "id": e["id"], "result": result}
        self.answered(e, 200, message)
        self.send_json(200, message)

    def wire(self, task_id, t):
        return {"taskId": task_id, "status": t["status"], "createdAt": t["createdAt"],
                "lastUpdatedAt": now(), "ttlMs": None, "pollIntervalMs": POLL_MS,
                "statusMessage": "the agora asks for input"}

    def faulted(self, e):
        """Whether this request is one the fault answers here, and its answer sent if so."""
        d = self.double
        with d.lock:
            fault = d.fault
            task = d.tasks.get(e["taskId"]) if e["taskId"] else None
        args = e["arguments"] if isinstance(e["arguments"], dict) else {}
        if (fault == "input-required" and e["method"] == "tools/call" and e["name"] == "messages"
                and args.get("wait") and e["declaresTasks"]):
            task_id = uuid.uuid4().hex
            t = {"status": "working", "createdAt": now()}
            with d.lock:
                d.tasks[task_id] = t
            self.own(e, dict(self.wire(task_id, t), resultType="task"))
            return True
        if task is None:
            return False
        if e["method"] == "tasks/get":
            with d.lock:
                if task["status"] == "working":
                    task["status"] = "input_required"
                got = self.wire(e["taskId"], task)
            if got["status"] == "input_required":
                got["inputRequests"] = {"q1": {"method": "elicitation/create", "params": {
                    "message": "Which one?", "requestedSchema": {"type": "object"}}}}
            self.own(e, dict(got, resultType="complete"))
        elif e["method"] == "tasks/cancel":
            with d.lock:
                task["status"] = "cancelled"
            self.own(e, {"resultType": "complete"})
        else:   # tasks/update, or anything else that names the task
            self.own(e, {"resultType": "complete"})
        return True

    def forward(self):
        if self.command == "POST" and self.handle_control():
            return
        raw = self.body()
        e = self.entry(raw)
        if self.faulted(e):
            return
        with self.double.lock:
            port = self.double.upstream
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=UPSTREAM_WAIT)
        try:
            conn.request(self.command, self.path, body=raw if raw else None, headers=headers)
            r = conn.getresponse()
            data = r.read()
            status, got = r.status, r.getheaders()
        except OSError as err:
            self.answered(e, 502, None)
            self.send_json(502, {"error": f"the agora at port {port} did not answer: {err}"})
            return
        finally:
            conn.close()
        with self.double.lock:
            e["forwarded"] = True
        content_type = next((v for k, v in got if k.lower() == "content-type"), "")
        self.answered(e, status, answers(data, content_type, e["id"]))
        self.send_response(status)
        for k, v in got:
            if k.lower() not in HOP:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    do_POST = do_GET = do_HEAD = do_PUT = do_DELETE = forward


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--upstream", type=int, required=True)
    serve(Proxy(p.parse_args().upstream), ProxyHandler)


if __name__ == "__main__":
    main()
