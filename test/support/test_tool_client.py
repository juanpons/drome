# SPDX-License-Identifier: Apache-2.0
"""The test's own tool client (support/tool_client.py) on its own, against the conforming test tool
server (doubles/toolserver.py), before any step of area 10.8 relies on it.

    python -m unittest discover -s test/support -t test
"""
import hashlib
import unittest

from doubles import control
from support import tool_client as tc


class Client(unittest.TestCase):
    def setUp(self):
        self.s = control.toolserver()
        self.addCleanup(self.s.stop)
        self.c = tc.Endpoint(self.s.endpoint)

    def test_an_mcp_address_is_its_http_address(self):
        self.assertEqual(tc.http_url("mcp://127.0.0.1:9/mcp"), "http://127.0.0.1:9/mcp")
        self.assertEqual(self.c.url, f"{self.s.base}/mcp")

    def test_it_lists_the_tools_with_no_handshake(self):
        self.assertEqual(sorted(self.c.tools()), ["probe", "slow"])
        got = self.s.received()
        self.assertEqual([e["method"] for e in got], ["tools/list"])
        self.assertEqual(got[0]["meta"][tc.V], tc.MODERN)
        self.assertEqual(got[0]["headers"]["mcp-method"], "tools/list")

    def test_a_resource_read_carries_its_uri_as_its_name(self):
        """FS-955: resources/read's Mcp-Name is the `uri` of its body."""
        uri = "drome://tool.yaml"
        self.c.ask("resources/read", {"uri": uri}, name=uri)
        sent = self.s.received()[-1]
        self.assertEqual((sent["method"], sent["headers"].get("mcp-name")), ("resources/read", uri))

    def test_a_call_answered_at_once_is_its_result(self):
        got = self.c.call("probe", {"id": "a"}, tasks=False)
        self.assertIsNone(got["task"])
        self.assertEqual(tc.structured(got["result"])["arguments"], {"id": "a"})
        self.assertIn('"id"', tc.text_of(got["result"]))
        sent = self.s.received()[-1]
        self.assertEqual((sent["headers"]["mcp-name"], sent["declaresTasks"]), ("probe", False))

    def test_a_task_is_asked_about_until_it_ends_and_its_statuses_are_kept(self):
        self.s.control("task", {"pollIntervalMs": 250,
                                "gets": [{"status": "working", "statusMessage": "step 10 of 40, loss 2.1"},
                                         {"status": "working", "statusMessage": "step 10 of 40, loss 2.1"},
                                         {"status": "working", "statusMessage": "step 20 of 40, loss 1.9"}]})
        got = self.c.call("slow", {"x": 1}, key="k-1")
        self.assertEqual(got["task"]["status"], "completed")
        self.assertEqual([m for m in got["statuses"] if m.startswith("step")],
                         ["step 10 of 40, loss 2.1", "step 20 of 40, loss 1.9"])
        self.assertEqual(tc.structured(got["result"])["arguments"], {"x": 1})
        asked = [e for e in self.s.received() if e["method"] == "tasks/get"]
        self.assertTrue(asked and all(e["headers"]["mcp-name"] == got["task"]["taskId"] for e in asked))
        self.assertEqual(self.s.received()[0]["idempotencyKey"], "k-1")

    def test_a_task_that_fails_is_no_result(self):
        self.s.control("task", {"pollIntervalMs": 250, "gets": [{"status": "failed", "error": {"code": 1, "message": "x"}}]})
        with self.assertRaises(tc.Refused):
            self.c.call("slow", {"x": 1})

    def test_an_artifact_is_put_named_and_read_back(self):
        data = b"two seed manifests\n" * 64
        named = self.c.put(data)
        self.assertEqual(named, {"artifact": "sha256:" + hashlib.sha256(data).hexdigest(), "bytes": len(data)})
        self.assertEqual(self.c.get(named), data)
        self.assertEqual(self.c.call("probe", {"doc": named}, tasks=False)["result"]["structuredContent"]["arguments"],
                         {"doc": named})

    def test_an_artifact_a_result_names_is_read_and_checked(self):
        self.s.control("artifact_out", {"field": "weights", "bytes": 4096})
        named = tc.structured(self.c.call("probe", {}, tasks=False)["result"])["weights"]
        self.assertEqual(len(self.c.get(named)), 4096)
        self.s.control("artifact_out", {"field": "weights", "bytes": 4096, "fault": "other"})
        named = tc.structured(self.c.call("probe", {}, tasks=False)["result"])["weights"]
        with self.assertRaises(tc.Refused):
            self.c.get(named)

    def test_what_names_no_artifact_is_said(self):
        self.assertEqual(tc.named_problems({"artifact": "sha256:" + "a" * 64, "bytes": 3}), [])
        self.assertTrue(tc.named_problems({"artifact": "a" * 64, "bytes": 3}))
        self.assertTrue(tc.named_problems({"artifact": "sha256:" + "a" * 64}))
        self.assertTrue(tc.named_problems("sha256:" + "a" * 64))


    def test_an_event_stream_is_read_for_the_answer(self):
        raw = (b"event: message\ndata: {\"jsonrpc\": \"2.0\", \"method\": \"notifications/x\"}\n\n"
               b"data: {\"jsonrpc\": \"2.0\", \"id\": 1,\ndata:  \"result\": {\"ok\": true}}\n\n")
        self.assertEqual(tc.events(raw)[-1], {"jsonrpc": "2.0", "id": 1, "result": {"ok": True}})


if __name__ == "__main__":
    unittest.main()
