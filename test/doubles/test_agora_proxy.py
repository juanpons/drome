# SPDX-License-Identifier: Apache-2.0
"""The recording proxy of areas 10.10 and 10.11 (agora_proxy.py) working on its own, before any
step relies on it: in front of the test tool server, an MCP server as the agora is, it passes
every request on and gives the answer back, records both, answers a waiting read itself under its
fault, and stops.

    python -m unittest discover -s test/doubles -t test -v
"""
import json
import unittest
import urllib.error
import urllib.request

try:
    from . import control, toolserver
except ImportError:
    import control
    import toolserver

MODERN = toolserver.MODERN
TASKS = {"extensions": {toolserver.TASKS: {}}}


class Client:
    def __init__(self, base):
        self.base, self.n = base, 0

    def http(self, method, path, data=None, headers=None):
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def rpc(self, method, params=None, tasks=False, key=None, token=None):
        self.n += 1
        meta = {toolserver.V: MODERN, toolserver.CAPS: TASKS if tasks else {},
                toolserver.INFO: {"name": "self-test", "version": "1"}}
        if key:
            meta[toolserver.KEY] = key
        body = json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method,
                           "params": dict(params or {}, _meta=meta)}).encode()
        headers = {"Content-Type": "application/json"}
        if method in toolserver.NAMED:   # the test tool server behind the proxy checks it
            headers["Mcp-Name"] = toolserver.encoded_name(params[toolserver.NAMED[method]])
        if token:
            headers["Authorization"] = f"Bearer {token}"
        status, raw = self.http("POST", "/mcp", body, headers)
        return status, json.loads(raw) if raw else None


class AgoraProxy(unittest.TestCase):
    def setUp(self):
        self.server = control.toolserver()
        self.addCleanup(self.server.stop)
        self.proxy = control.agora_proxy(self.server.port)
        self.addCleanup(self.proxy.stop)
        self.client = Client(self.proxy.base)

    def test_a_request_is_passed_on_and_recorded_with_its_answer(self):
        status, got = self.client.rpc("tools/call", {"name": "probe", "arguments": {"x": 1}},
                                      key="k-1", token="t-1")
        self.assertEqual(status, 200)
        self.assertEqual(got["result"]["structuredContent"]["arguments"], {"x": 1})
        behind = [e for e in self.server.received() if e.get("method") == "tools/call"]
        self.assertEqual(len(behind), 1)
        self.assertEqual(behind[0]["authorization"], "Bearer t-1")
        self.assertEqual(behind[0]["idempotencyKey"], "k-1")
        e = self.proxy.received()[-1]
        self.assertEqual((e["method"], e["name"], e["arguments"], e["idempotencyKey"], e["authorization"]),
                         ("tools/call", "probe", {"x": 1}, "k-1", "Bearer t-1"))
        self.assertTrue(e["forwarded"])
        self.assertEqual(e["status"], 200)
        self.assertEqual(e["result"]["structuredContent"]["arguments"], {"x": 1})
        self.assertFalse(e["declaresTasks"])
        self.assertGreaterEqual(e["answeredAt"], e["at"])

    def test_an_error_status_and_the_other_methods_pass_as_they_are(self):
        status, got = self.client.rpc("no/such")
        self.assertEqual((status, got["error"]["code"]), (404, -32601))
        e = self.proxy.received()[-1]
        self.assertEqual((e["status"], e["error"]["code"]), (404, -32601))
        data = b"some bytes"
        import hashlib
        digest = hashlib.sha256(data).hexdigest()
        self.assertEqual(self.client.http("PUT", f"/mcp/artifacts/{digest}", data)[0], 200)
        self.assertEqual(self.client.http("GET", f"/mcp/artifacts/{digest}"), (200, data))
        self.assertEqual(self.client.http("HEAD", f"/mcp/artifacts/{'0' * 64}")[0], 404)
        self.assertEqual([e["http"] for e in self.proxy.received()[-3:]], ["PUT", "GET", "HEAD"])

    def test_the_fault_answers_a_waiting_read_with_a_task_that_asks_for_input(self):
        self.proxy.control("fault", {"fault": "input-required"})
        read = {"name": "messages", "arguments": {"conversation": "c1", "after": 0, "wait": 30}}
        # A read that does not wait, or declares no tasks, still goes to the server behind.
        status, got = self.client.rpc("tools/call", {"name": "messages",
                                                     "arguments": {"conversation": "c1", "after": 0}}, tasks=True)
        self.assertEqual(got["error"]["code"], -32602)   # the test tool server lists no `messages`
        self.assertTrue(self.proxy.received()[-1]["forwarded"])
        status, got = self.client.rpc("tools/call", read, tasks=True)
        self.assertEqual(status, 200)
        task = got["result"]
        self.assertEqual((task["resultType"], task["status"], task["ttlMs"]), ("task", "working", None))
        self.assertFalse(self.proxy.received()[-1]["forwarded"])
        _, got = self.client.rpc("tasks/get", {"taskId": task["taskId"]}, tasks=True)
        self.assertEqual(got["result"]["status"], "input_required")
        self.assertIn("inputRequests", got["result"])
        _, got = self.client.rpc("tasks/update", {"taskId": task["taskId"], "inputResponses": {}}, tasks=True)
        self.assertEqual(got["result"], {"resultType": "complete"})
        _, got = self.client.rpc("tasks/cancel", {"taskId": task["taskId"]}, tasks=True)
        self.assertEqual(got["result"], {"resultType": "complete"})
        _, got = self.client.rpc("tasks/get", {"taskId": task["taskId"]}, tasks=True)
        self.assertEqual(got["result"]["status"], "cancelled")
        methods = [e["method"] for e in self.proxy.received()[-5:]]
        self.assertEqual(methods, ["tools/call", "tasks/get", "tasks/update", "tasks/cancel", "tasks/get"])
        # None of it reached the server behind.
        self.assertEqual([e for e in self.server.received() if (e.get("method") or "").startswith("tasks/")], [])
        self.proxy.control("fault", {"fault": None})
        _, got = self.client.rpc("tools/call", read, tasks=True)
        self.assertEqual(got["error"]["code"], -32602)

    def test_a_server_behind_that_is_gone_is_a_502_and_a_stopped_proxy_refuses(self):
        self.server.stop()
        status, _ = self.client.rpc("server/discover")
        self.assertEqual(status, 502)
        e = self.proxy.received()[-1]
        self.assertEqual((e["status"], e["forwarded"]), (502, False))
        kept = self.proxy.received()
        self.proxy.stop()
        with self.assertRaises(OSError):
            self.client.rpc("server/discover")
        self.assertEqual(len(kept), 1)


if __name__ == "__main__":
    unittest.main()
