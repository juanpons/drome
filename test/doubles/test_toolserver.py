# SPDX-License-Identifier: Apache-2.0
"""Section 10's doubles working on their own: the test tool server (toolserver.py), each of its
switches, and the started test tool (mcptool.c), before any step relies on them.

    python -m unittest discover -s test/doubles -t test -v

mcptool's part needs a C compiler that links static, as on drome-ci; elsewhere it is skipped.
"""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import zlib
from pathlib import Path

try:
    from . import control, images, toolserver
except ImportError:
    import control
    import images
    import toolserver

MODERN = toolserver.MODERN
TASKS = {"extensions": {toolserver.TASKS: {}}}


def meta(version=MODERN, caps=None, key=None):
    m = {toolserver.V: version, toolserver.CAPS: caps or {},
         toolserver.INFO: {"name": "self-test", "version": "1"}}
    if key:
        m[toolserver.KEY] = key
    return m


class Client:
    def __init__(self, server):
        self.server, self.n = server, 0

    def http(self, method, path, data=None, headers=None):
        req = urllib.request.Request(self.server.base + path, data=data, method=method,
                                     headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def rpc(self, method, params=None, m=None, headers=None):
        """One request; a modern one (with `m`) carries the Mcp-Name its params give, unless
        `headers` says what it carries, None being no such header."""
        self.n += 1
        params = dict(params or {})
        field = toolserver.NAMED.get(method)
        headers = dict({"Mcp-Name": toolserver.encoded_name(params[field])} if m is not None and field else {},
                       **(headers or {}))
        headers = {k: v for k, v in headers.items() if v is not None}
        if m is not None:
            params["_meta"] = m
        body = json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}).encode()
        status, raw, got = self.http("POST", "/mcp", body, dict({"Content-Type": "application/json"},
                                                                 **(headers or {})))
        return status, (json.loads(raw) if raw else None), got

    def call(self, name, arguments=None, caps=None, key=None):
        return self.rpc("tools/call", {"name": name, "arguments": arguments or {}}, meta(caps=caps, key=key))


class ToolServerTest(unittest.TestCase):
    def setUp(self):
        self.s = control.toolserver()
        self.addCleanup(self.s.stop)
        self.c = Client(self.s)

    def test_modern_discover_list_and_call_with_no_handshake(self):
        _, d, _ = self.c.rpc("server/discover", m=meta())
        self.assertEqual(d["result"]["supportedVersions"], [MODERN, toolserver.LEGACY])
        self.assertIn(toolserver.TASKS, d["result"]["capabilities"]["extensions"])
        _, got, _ = self.c.rpc("tools/list", m=meta())
        self.assertEqual([t["name"] for t in got["result"]["tools"]], ["probe", "slow"])
        self.assertTrue(all(t["description"] and t["inputSchema"]["type"] == "object"
                            for t in got["result"]["tools"]))
        _, got, _ = self.c.call("probe", {"id": "a"})
        r = got["result"]
        self.assertEqual((r["resultType"], r["isError"]), ("complete", False))
        self.assertEqual(r["structuredContent"]["arguments"], {"id": "a"})
        self.assertEqual(json.loads(r["content"][0]["text"]), r["structuredContent"])
        rec = self.s.received()
        self.assertEqual([e["method"] for e in rec], ["server/discover", "tools/list", "tools/call"])
        self.assertEqual(rec[2]["meta"][toolserver.V], MODERN)
        self.assertEqual((rec[2]["name"], rec[2]["status"], rec[2]["resultType"]), ("probe", 200, "complete"))

    def test_another_version_is_refused_naming_those_it_speaks(self):
        status, got, _ = self.c.rpc("tools/list", m=meta("1900-01-01"))
        self.assertEqual((status, got["error"]["code"]), (400, -32022))
        self.assertEqual(got["error"]["data"],
                         {"supported": [MODERN, toolserver.LEGACY], "requested": "1900-01-01"})

    def test_the_revision_before_with_its_handshake(self):
        """T-14: a modern server answers a client that opens with initialize at 2025-06-18."""
        # Before the handshake, a request of no revision is refused.
        self.assertEqual(self.c.rpc("tools/list")[1]["error"]["code"], -32602)
        status, got, headers = self.c.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
        self.assertEqual((status, got["result"]["protocolVersion"]), (200, "2025-06-18"))
        session = {"Mcp-Session-Id": headers["Mcp-Session-Id"]}
        _, got, _ = self.c.rpc("tools/list", headers=session)
        self.assertEqual([t["name"] for t in got["result"]["tools"]], ["probe", "slow"])
        self.assertNotIn("resultType", got["result"])
        _, got, _ = self.c.rpc("tools/call", {"name": "probe", "arguments": {"q": 1}}, headers=session)
        self.assertEqual(got["result"]["structuredContent"]["arguments"], {"q": 1})
        # The long tool is answered in the call, as to a modern client that declares no tasks.
        _, got, _ = self.c.rpc("tools/call", {"name": "slow", "arguments": {}}, headers=session)
        self.assertFalse(got["result"]["isError"])
        self.assertNotIn("taskId", got["result"])
        # The modern revision is answered as before, beside it.
        self.assertEqual(self.c.call("probe")[1]["result"]["resultType"], "complete")
        # Another revision's handshake is refused, naming both.
        status, got, _ = self.c.rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}})
        self.assertEqual((status, got["error"]["code"]), (400, -32022))
        self.assertEqual(got["error"]["data"]["supported"], [MODERN, toolserver.LEGACY])

    def test_the_switch_t14_refuses_the_older_handshake_alone(self):
        self.s.control("break", {"rule": "T-14"})
        status, got, _ = self.c.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
        self.assertEqual((status, got["error"]["code"]), (400, -32022))
        self.assertIn("result", self.c.rpc("tools/list", m=meta())[1])
        self.assertEqual(self.c.rpc("tools/list", m=meta("1900-01-01"))[1]["error"]["code"], -32022)

    def test_legacy_answers_400_with_no_body_until_initialized(self):
        self.s.control("mode", {"mode": "legacy"})
        status, got, _ = self.c.rpc("tools/list", m=meta())
        self.assertEqual((status, got), (400, None))
        _, got, headers = self.c.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
        self.assertEqual(got["result"]["protocolVersion"], "2025-06-18")
        session = {"Mcp-Session-Id": headers["Mcp-Session-Id"]}
        _, got, _ = self.c.rpc("tools/call", {"name": "probe", "arguments": {"q": 1}}, headers=session)
        self.assertNotIn("resultType", got["result"])
        self.assertEqual(self.s.received()[-1]["session"], headers["Mcp-Session-Id"])

    def test_neither_supports_only_another_version(self):
        self.s.control("mode", {"mode": "neither"})
        status, got, _ = self.c.rpc("tools/list", m=meta())
        self.assertEqual((status, got["error"]["code"], got["error"]["data"]["supported"]),
                         (400, -32022, ["2027-01-01"]))

    def test_a_task_follows_its_plan_and_carries_its_result(self):
        self.s.control("task", {"pollIntervalMs": 200, "gets": [
            {"status": "working", "statusMessage": "step 1"}, {"status": "working", "statusMessage": "step 1"}],
            "then": {"status": "completed"}})
        _, got, _ = self.c.call("slow", {"x": 1}, TASKS)
        t = got["result"]
        self.assertEqual((t["resultType"], t["status"], t["ttlMs"], t["pollIntervalMs"]), ("task", "working", None, 200))
        seen = [self.c.rpc("tasks/get", {"taskId": t["taskId"]}, meta())[1]["result"] for _ in range(4)]
        self.assertEqual([s["status"] for s in seen], ["working", "working", "completed", "completed"])
        self.assertEqual(seen[0]["statusMessage"], "step 1")
        self.assertEqual(seen[2]["result"]["structuredContent"]["arguments"], {"x": 1})
        self.assertEqual(seen[2]["result"]["resultType"], "complete")
        self.assertEqual(self.c.rpc("tasks/get", {"taskId": "nope"}, meta())[1]["error"]["code"], -32602)

    def test_planned_failures_a_lost_task_and_input(self):
        self.s.control("task", {"gets": [{"status": "failed", "error": {"code": -32603, "message": "x"}}]})
        t = self.c.call("slow", {}, TASKS)[1]["result"]["taskId"]
        self.assertEqual(self.c.rpc("tasks/get", {"taskId": t}, meta())[1]["result"]["error"]["code"], -32603)
        self.s.control("task", {"gets": [{"status": "working"}, {"rpcError": -32602}]})
        t = self.c.call("slow", {}, TASKS)[1]["result"]["taskId"]
        self.c.rpc("tasks/get", {"taskId": t}, meta())
        self.assertEqual(self.c.rpc("tasks/get", {"taskId": t}, meta())[1]["error"]["code"], -32602)
        self.s.control("task", {"gets": [{"status": "working"}], "then": {"status": "input_required"}})
        t = self.c.call("slow", {}, TASKS)[1]["result"]["taskId"]
        self.c.rpc("tasks/get", {"taskId": t}, meta())
        got = self.c.rpc("tasks/get", {"taskId": t}, meta())[1]["result"]
        self.assertEqual(got["status"], "input_required")
        self.assertIn("inputRequests", got)

    def test_one_key_one_task_a_cancel_stops_it_and_no_task_undeclared(self):
        a = self.c.call("slow", {}, TASKS, key="k1")[1]["result"]["taskId"]
        b = self.c.call("slow", {}, TASKS, key="k1")[1]["result"]["taskId"]
        self.assertEqual(a, b)
        self.assertEqual(self.c.rpc("tasks/cancel", {"taskId": a}, meta())[1]["result"], {"resultType": "complete"})
        self.assertEqual(self.c.rpc("tasks/get", {"taskId": a}, meta())[1]["result"]["status"], "cancelled")
        self.assertEqual(self.c.call("slow", {})[1]["result"]["resultType"], "complete")

    def test_held_and_timed_tasks(self):
        self.s.control("task", {"hold": True})
        t = self.c.call("slow", {}, TASKS)[1]["result"]["taskId"]
        self.assertEqual(self.c.rpc("tasks/get", {"taskId": t}, meta())[1]["result"]["status"], "working")
        self.s.control("end", {"status": "completed"})
        self.assertEqual(self.c.rpc("tasks/get", {"taskId": t}, meta())[1]["result"]["status"], "completed")
        self.s.control("task", {"workSeconds": 0.5})
        t = self.c.call("slow", {}, TASKS)[1]["result"]["taskId"]
        self.assertEqual(self.c.rpc("tasks/get", {"taskId": t}, meta())[1]["result"]["status"], "working")
        time.sleep(0.6)
        self.assertEqual(self.c.rpc("tasks/get", {"taskId": t}, meta())[1]["result"]["status"], "completed")

    def test_the_artifact_routes(self):
        data = b"x" * 2048
        h = hashlib.sha256(data).hexdigest()
        path = f"/mcp/artifacts/{h}"
        self.assertEqual(self.c.http("HEAD", path)[0], 404)
        self.assertEqual(self.c.http("PUT", path, b"other")[0], 400)
        self.assertEqual(self.c.http("HEAD", path)[0], 404)
        self.assertEqual(self.c.http("PUT", path, data, {"Authorization": "Bearer s"})[0], 200)
        self.assertEqual(self.c.http("HEAD", path)[0], 200)
        self.assertEqual(self.c.http("GET", path)[1], data)
        put = [e for e in self.s.received() if e["http"] == "PUT"][-1]
        self.assertEqual((put["body_sha256"], put["body_bytes"], put["authorization"]), (h, 2048, "Bearer s"))
        named = {"artifact": f"sha256:{h}", "bytes": 2048}
        r = self.c.call("slow", {"doc": named})[1]["result"]
        made = r["structuredContent"]["made"]
        self.assertEqual(r["structuredContent"]["arguments"], {"doc": named})
        status, body, _ = self.c.http("GET", "/mcp/artifacts/" + made["artifact"][7:])
        self.assertEqual((status, hashlib.sha256(body).hexdigest(), len(body)), (200, made["artifact"][7:], 2048))
        missing = {"artifact": "sha256:" + "0" * 64, "bytes": 1}
        self.assertTrue(self.c.call("probe", {"doc": missing})[1]["result"]["isError"])

    def test_artifacts_it_makes_and_their_faults_and_a_refused_put(self):
        self.s.control("artifact_out", {"field": "weights", "bytes": 4096})
        w = self.c.call("probe")[1]["result"]["structuredContent"]["weights"]
        status, body, _ = self.c.http("GET", "/mcp/artifacts/" + w["artifact"][7:])
        self.assertEqual((status, hashlib.sha256(body).hexdigest()), (200, w["artifact"][7:]))
        self.s.control("artifact_out", {"field": "weights", "bytes": 4096, "fault": "404"})
        w = self.c.call("probe")[1]["result"]["structuredContent"]["weights"]
        self.assertEqual(self.c.http("GET", "/mcp/artifacts/" + w["artifact"][7:])[0], 404)
        self.s.control("artifact_out", {"field": "weights", "bytes": 4096, "fault": "other"})
        w = self.c.call("probe")[1]["result"]["structuredContent"]["weights"]
        status, body, _ = self.c.http("GET", "/mcp/artifacts/" + w["artifact"][7:])
        self.assertEqual((status, len(body)), (200, 4096))
        self.assertNotEqual(hashlib.sha256(body).hexdigest(), w["artifact"][7:])
        # specs-tools-v8, BS-774's third row: a long free text beside the object naming the artifact.
        self.s.control("artifact_out", {"field": "weights", "bytes": 4096, "textBytes": 1 << 20})
        r = self.c.call("probe")[1]["result"]
        self.assertEqual(len(r["content"][0]["text"]), 1 << 20)
        self.assertEqual(r["structuredContent"]["weights"]["bytes"], 4096)
        self.assertLess(len(json.dumps(r["structuredContent"])), 1024)
        self.s.control("put_status", {"status": 500})
        h = hashlib.sha256(b"y").hexdigest()
        self.assertEqual(self.c.http("PUT", f"/mcp/artifacts/{h}", b"y")[0], 500)
        self.assertEqual(self.c.http("HEAD", f"/mcp/artifacts/{h}")[0], 404)

    def test_an_error_with_and_without_a_class(self):
        self.s.control("error", {"text": "no GPU"})
        r = self.c.call("probe")[1]["result"]
        self.assertEqual((r["isError"], r["content"][0]["text"], "_meta" in r), (True, "no GPU", False))
        self.s.control("error", {"text": "no GPU", "class": "capability"})
        self.assertEqual(self.c.call("probe")[1]["result"]["_meta"], {"drome/class": "capability"})

    def test_each_switch_breaks_its_rule(self):
        b = lambda rule: self.s.control("break", {"rule": rule})  # noqa: E731
        b("T-1")
        self.assertEqual(self.c.rpc("tools/list", m=meta())[0:2], (400, None))
        b("T-2")
        self.assertEqual(self.c.rpc("server/discover", m=meta())[1]["error"]["code"], -32601)
        b("T-3")
        self.assertIn("result", self.c.rpc("tools/list", m=meta("1900-01-01"))[1])
        b("T-4")
        self.assertEqual(self.c.rpc("tools/list", m=meta())[1]["result"]["tools"][0]["inputSchema"]["type"], "string")
        b("T-4d")
        self.assertNotIn("description", self.c.rpc("tools/list", m=meta())[1]["result"]["tools"][0])
        b("T-5")
        self.assertNotIn("resultType", self.c.call("probe")[1]["result"])
        b("T-7")
        self.assertEqual(self.c.call("slow")[1]["result"]["resultType"], "task")
        b("T-8")
        a = self.c.call("slow", {}, TASKS, key="k")[1]["result"]["taskId"]
        self.assertNotEqual(a, self.c.call("slow", {}, TASKS, key="k")[1]["result"]["taskId"])
        b("T-9")
        self.c.rpc("tasks/cancel", {"taskId": a}, meta())
        self.assertEqual(self.c.rpc("tasks/get", {"taskId": a}, meta())[1]["result"]["status"], "working")
        b("T-10")
        self.assertEqual(self.c.call("slow", {}, TASKS)[1]["result"]["ttlMs"], 60000)
        b("T-12")
        h = hashlib.sha256(b"right").hexdigest()
        self.assertEqual(self.c.http("PUT", f"/mcp/artifacts/{h}", b"wrong")[0], 200)
        self.assertEqual(self.c.http("HEAD", f"/mcp/artifacts/{h}")[0], 200)
        b("T-11")
        named = {"artifact": f"sha256:{h}", "bytes": 5}
        self.assertTrue(self.c.call("slow", {"doc": named})[1]["result"]["isError"])
        b(None)
        self.assertFalse(self.c.call("slow", {"doc": named})[1]["result"]["isError"])

    def test_the_switch_t6_holds_the_long_call_open(self):
        toolserver_held = toolserver.HELD_OPEN
        self.assertEqual(toolserver_held, 60.0)
        self.s.control("break", {"rule": "T-6"})
        # Undeclared, the call is no long one to hold: it is answered at once.
        t0 = time.time()
        self.assertEqual(self.c.call("slow")[1]["result"]["resultType"], "complete")
        self.assertLess(time.time() - t0, 5)


class McpNameTest(unittest.TestCase):
    """The server checks Mcp-Name (BEHAVIOUR-SPECS.md, 10.1, BS-948 and BS-949; FS-955, FS-956)."""

    def setUp(self):
        self.s = control.toolserver()
        self.addCleanup(self.s.stop)
        self.c = Client(self.s)

    def test_the_encoding_is_the_one_bs_949s_table_says(self):
        for value, header in (
                ("read", "read"), ("task 1", "task 1"),
                ("tâche-1", "=?base64?dMOiY2hlLTE=?="), (" task-1", "=?base64?IHRhc2stMQ==?="),
                ("=?base64?YQ==?=", "=?base64?PT9iYXNlNjQ/WVE9PT89?="),
                ("skill://probe-kit/résumé.md",
                 "=?base64?c2tpbGw6Ly9wcm9iZS1raXQvcsOpc3Vtw6kubWQ=?=")):
            self.assertEqual(toolserver.encoded_name(value), header)
            self.assertEqual(toolserver.decoded_name(header), value)
        self.assertEqual(toolserver.decoded_name("=?base64?YQ==?="), "a")
        for bad in ("tâche-1", "=?base64?YQ?=", "=?base64?/w==?=", "=?base64?Y Q==?=",
                    "=?base64?YR==?="):   # the last, "a" with unused bits that are not zero
            self.assertIsNone(toolserver.decoded_name(bad))

    def test_each_method_is_refused_without_its_name_and_with_another(self):
        t = self.c.call("slow", {}, TASKS)[1]["result"]["taskId"]
        for method, params in (("tools/call", {"name": "probe", "arguments": {}}),
                               ("resources/read", {"uri": "drome://tool.yaml"}),
                               ("tasks/get", {"taskId": t}), ("tasks/cancel", {"taskId": t})):
            before = self.s.control("tasks")["tasks"][t]
            for sent in (None, "kit", ""):
                status, got, _ = self.c.rpc(method, params, meta(), {"Mcp-Name": sent})
                self.assertEqual((status, got["error"]["code"]), (400, toolserver.HEADER_MISMATCH), (method, sent))
                self.assertEqual(self.s.received()[-1]["code"], toolserver.HEADER_MISMATCH)
            # What it refuses does nothing.
            self.assertEqual(self.s.control("tasks")["tasks"][t], before)
            self.assertIn("result", self.c.rpc(method, params, meta())[1], method)

    def test_no_other_request_is_checked(self):
        for method in ("server/discover", "tools/list", "resources/list"):
            self.assertIn("result", self.c.rpc(method, m=meta())[1])
        # Another version is answered by T-3 first, and the older revision has no such header.
        _, got, _ = self.c.rpc("tools/call", {"name": "probe"}, meta("1900-01-01"), {"Mcp-Name": None})
        self.assertEqual(got["error"]["code"], -32022)
        _, _, headers = self.c.rpc("initialize", {"protocolVersion": toolserver.LEGACY, "capabilities": {}})
        session = {"Mcp-Session-Id": headers["Mcp-Session-Id"]}
        for method, params in (("tools/call", {"name": "probe", "arguments": {}}),
                               ("resources/read", {"uri": "drome://tool.yaml"})):
            self.assertIn("result", self.c.rpc(method, params, headers=session)[1])

    def test_a_task_id_a_step_gives_is_the_next_tasks(self):
        for tid in ("task 1", "tâche-1", " task-1", "=?base64?YQ==?="):
            self.s.control("task", {"taskId": tid, "gets": [{"status": "working"}]})
            self.assertEqual(self.c.call("slow", {}, TASKS)[1]["result"]["taskId"], tid)
            self.assertNotEqual(self.c.call("slow", {}, TASKS)[1]["result"]["taskId"], tid)
            self.assertEqual(self.c.rpc("tasks/get", {"taskId": tid}, meta())[1]["result"]["status"], "working")
            if not toolserver.plain_name(tid):
                # As it is, it is no ASCII, loses its space, or decodes to another value.
                _, got, _ = self.c.rpc("tasks/get", {"taskId": tid}, meta(), {"Mcp-Name": tid})
                self.assertEqual(got["error"]["code"], toolserver.HEADER_MISMATCH)

    def test_a_skill_file_whose_name_is_not_ascii(self):
        uri = "skill://probe-kit/résumé.md"
        self.s.control("skills", {"skills": {"probe-kit": {"SKILL.md": toolserver.SKILL,
                                                           "résumé.md": "A file.\n"}}})
        _, got, _ = self.c.rpc("resources/read", {"uri": uri}, meta())
        self.assertEqual(got["result"]["contents"][0]["text"], "A file.\n")
        self.assertEqual(self.s.received()[-1]["uri"], uri)


class WhatAToolBringsTest(unittest.TestCase):
    """Section 11: the template and the skills the server serves, each way it breaks T-15 or T-16
    alone, and a server of several calls (BEHAVIOUR-SPECS.md, 11.1 to 11.3; TOOLS.md, T-15, T-16)."""

    def setUp(self):
        self.s = control.toolserver()
        self.addCleanup(self.s.stop)
        self.c = Client(self.s)

    def read(self, uri):
        return self.c.rpc("resources/read", {"uri": uri}, meta())[1]

    def test_it_lists_and_serves_its_template_and_its_skill(self):
        _, d, _ = self.c.rpc("server/discover", m=meta())
        self.assertIn("resources", d["result"]["capabilities"])
        _, got, _ = self.c.rpc("resources/list", m=meta())
        self.assertEqual([(r["uri"], r["mimeType"]) for r in got["result"]["resources"]],
                         [("drome://tool.yaml", "application/yaml"),
                          ("skill://probe-kit/SKILL.md", "text/markdown")])
        text = self.read("drome://tool.yaml")["result"]["contents"][0]["text"]
        self.assertIn("metadata: {name: probe-kit}", text)
        self.assertIn("probe: {class: reads}", text)
        self.assertIn("slow: {class: reads}", text)
        skill = self.read("skill://probe-kit/SKILL.md")["result"]["contents"][0]["text"]
        self.assertTrue(skill.startswith("---\nname: probe-kit\ndescription: "))
        self.assertEqual(self.read("skill://probe-kit/absent.md")["error"]["code"], toolserver.NOT_FOUND)
        rec = [e for e in self.s.received() if e["method"] == "resources/read"]
        self.assertEqual(rec[0]["uri"], "drome://tool.yaml")

    def test_the_revision_before_reads_them_under_its_session(self):
        status, got, headers = self.c.rpc("initialize", {"protocolVersion": toolserver.LEGACY, "capabilities": {},
                                                         "clientInfo": {"name": "t", "version": "1"}})
        session = {"Mcp-Session-Id": headers["Mcp-Session-Id"]}
        _, got, _ = self.c.rpc("resources/list", headers=session)
        self.assertEqual(len(got["result"]["resources"]), 2)
        _, got, _ = self.c.rpc("resources/read", {"uri": "drome://tool.yaml"}, headers=session)
        self.assertIn("calls:", got["result"]["contents"][0]["text"])

    def test_switched_off_it_has_neither_method(self):
        self.s.control("resources", {"on": False})
        self.assertNotIn("resources", self.c.rpc("server/discover", m=meta())[1]["result"]["capabilities"])
        for method, params in (("resources/list", {}), ("resources/read", {"uri": "drome://tool.yaml"})):
            status, got, _ = self.c.rpc(method, params, meta())
            self.assertEqual((status, got["error"]["code"]), (404, -32601))
        self.s.control("resources", {"on": True})
        self.assertIn("result", self.c.rpc("resources/list", m=meta())[1])

    def test_each_way_breaks_its_rule_alone(self):
        b = lambda rule: self.s.control("break", {"rule": rule})  # noqa: E731
        template = lambda: self.read("drome://tool.yaml")["result"]["contents"][0]["text"]  # noqa: E731
        skill = lambda: self.read("skill://probe-kit/SKILL.md")["result"]["contents"][0]["text"]  # noqa: E731
        tools = lambda: [t["name"] for t in self.c.rpc("tools/list", m=meta())[1]["result"]["tools"]]  # noqa: E731
        good_template, good_skill = template(), skill()
        try:
            import yaml
        except ImportError:
            yaml = None
        b("T-15:not-yaml")
        if yaml:
            self.assertRaises(yaml.YAMLError, yaml.safe_load, template())
        self.assertEqual(skill(), good_skill)
        b("T-15:no-calls")
        if yaml:
            self.assertEqual(yaml.safe_load(template())["spec"], {})
        b("T-15:endpoint")
        self.assertIn("endpoint: mcp://", template())
        b("T-15:credential")
        self.assertIn("credential: ", template())
        b("T-15:no-compensation")
        self.assertIn("write: {class: acts, riskClass: send-outside}", template())
        self.assertEqual(tools(), ["probe", "slow", "write"])
        self.assertFalse(self.c.call("write", {"id": "w"})[1]["result"]["isError"])
        b("T-15:absent")
        self.assertIn("absent: {class: reads}", template())
        self.assertEqual(tools(), ["probe", "slow"])
        if yaml:
            for rule in ("T-15:no-calls", "T-15:endpoint", "T-15:credential", "T-15:no-compensation",
                         "T-15:absent"):
                b(rule)
                self.assertEqual(yaml.safe_load(template())["metadata"], {"name": "probe-kit"}, rule)
        b("T-16:name")
        self.assertTrue(skill().startswith("---\nname: other\n"))
        self.assertEqual(template(), good_template)
        b("T-16:no-frontmatter")
        self.assertFalse(skill().startswith("---"))
        b(None)
        self.assertEqual((template(), skill()), (good_template, good_skill))
        self.assertRaises(RuntimeError, b, "T-15:other")

    def test_a_template_and_skills_a_step_gives(self):
        self.s.control("template", {"text": "kind: Tool\n"})
        self.s.control("skills", {"skills": {"kit-skill": {"SKILL.md": "---\nname: kit-skill\n---\n", "notes.md": "n\n"},
                                             "kit-more": {"SKILL.md": "more\n"}}})
        uris = [r["uri"] for r in self.c.rpc("resources/list", m=meta())[1]["result"]["resources"]]
        self.assertEqual(uris, ["drome://tool.yaml", "skill://kit-skill/SKILL.md", "skill://kit-skill/notes.md",
                                "skill://kit-more/SKILL.md"])
        self.assertEqual(self.read("drome://tool.yaml")["result"]["contents"][0]["text"], "kind: Tool\n")
        self.assertEqual(self.read("skill://kit-skill/notes.md")["result"]["contents"][0]["text"], "n\n")
        self.s.control("skills", {"skills": {}})
        self.assertEqual(len(self.c.rpc("resources/list", m=meta())[1]["result"]["resources"]), 1)
        self.s.control("template", {})
        self.s.control("skills", {})
        self.assertIn("probe-kit", self.read("drome://tool.yaml")["result"]["contents"][0]["text"])
        self.assertIn("result", self.read("skill://probe-kit/SKILL.md"))

    def test_a_server_of_several_calls(self):
        entry = lambda n: {"name": n, "description": f"The call {n}.", "inputSchema": {"type": "object"}}  # noqa: E731
        self.s.control("listing", {"tools": [entry(n) for n in ("read", "write", "other", "slow", "make")]})
        r = self.c.call("read", {"id": "a"})[1]["result"]
        self.assertEqual((r["isError"], r["structuredContent"]), (False, {"arguments": {"id": "a"}, "tool": "read"}))
        self.assertEqual(self.c.call("absent")[1]["error"]["code"], -32602)
        # An error for the calls whose arguments hold a match, and for one tool by its name.
        self.s.control("error", {"text": "bad arguments", "match": {"id": "bad"}})
        self.assertTrue(self.c.call("read", {"id": "bad"})[1]["result"]["isError"])
        self.assertFalse(self.c.call("read", {"id": "good"})[1]["result"]["isError"])
        self.s.control("error", {"text": "no", "name": "write"})
        self.assertTrue(self.c.call("write")[1]["result"]["isError"])
        self.assertFalse(self.c.call("read")[1]["result"]["isError"])
        self.s.control("error", {})
        # An artifact one tool alone makes.
        self.s.control("artifact_out", {"field": "picture", "bytes": 4096, "name": "make"})
        self.assertNotIn("picture", self.c.call("read")[1]["result"]["structuredContent"])
        made = self.c.call("make")[1]["result"]["structuredContent"]["picture"]
        status, data, _ = self.c.http("GET", f"/mcp/artifacts/{made['artifact'][7:]}")
        self.assertEqual((status, len(data), made["bytes"]), (200, 4096, 4096))
        # A long call says what its plan says while it works, and the tools kept as tasks are set.
        self.s.control("task", {"workSeconds": 30, "statusMessage": "step 1"})
        t = self.c.call("slow", {}, TASKS)[1]["result"]
        self.assertEqual(t["resultType"], "task")
        got = self.c.rpc("tasks/get", {"taskId": t["taskId"]}, meta())[1]["result"]
        self.assertEqual((got["status"], got["statusMessage"]), ("working", "step 1"))
        self.s.control("long", {"names": []})
        self.assertEqual(self.c.call("slow", {}, TASKS)[1]["result"]["resultType"], "complete")
        # What it held of an artifact a call names, when the call arrived.
        data = b"a1 " * 50
        h = hashlib.sha256(data).hexdigest()
        self.c.http("PUT", f"/mcp/artifacts/{h}", data)
        self.c.call("read", {"doc": {"artifact": f"sha256:{h}", "bytes": len(data)}})
        self.assertEqual(self.s.received()[-1]["held"], {h: len(data)})
        self.c.call("read", {"doc": {"artifact": "sha256:" + "0" * 64, "bytes": 3}})
        self.assertEqual(self.s.received()[-1]["held"], {"0" * 64: None})

    def test_the_artifacts_of_each_kind_it_makes(self):
        entry = {"name": "make", "description": "The call make.", "inputSchema": {"type": "object"}}
        self.s.control("listing", {"tools": [entry]})

        def make(**how):
            self.s.control("artifact_out", dict({"field": "picture", "name": "make"}, **how))
            named = self.c.call("make")[1]["result"]["structuredContent"]["picture"]
            status, data, _ = self.c.http("GET", f"/mcp/artifacts/{named['artifact'][7:]}")
            self.assertEqual((status, len(data), hashlib.sha256(data).hexdigest()),
                             (200, named["bytes"], named["artifact"][7:]))
            return data

        def not_utf8(data):
            with self.assertRaises(UnicodeDecodeError):
                data.decode("utf-8")

        starts = {"jpeg": b"\xff\xd8\xff", "png": b"\x89PNG\r\n\x1a\n", "gif": b"GIF89a", "webp": b"RIFF"}
        for kind, start in starts.items():
            data = make(bytes=4096, kind=kind)
            self.assertEqual((len(data), data[:len(start)]), (4096, start), kind)
            not_utf8(data)
            self.assertNotEqual(data, make(bytes=4096, kind=kind), kind)   # each is its own
        # The PNG is a whole picture at any size: every chunk's CRC holds and its pixel inflates.
        for n in (4096, 8388608, 8388609):
            data = make(bytes=n, kind="png")
            self.assertEqual(len(data), n)
            at, tags = 8, []
            while at < len(data):
                size, tag = struct.unpack(">I4s", data[at:at + 8])
                body = data[at + 8:at + 8 + size]
                self.assertEqual(struct.unpack(">I", data[at + 8 + size:at + 12 + size])[0], zlib.crc32(tag + body))
                if tag == b"IDAT":
                    self.assertEqual(zlib.decompress(body), b"\x00\x00")
                tags.append(tag)
                at += 12 + size
            self.assertEqual((at, tags), (n, [b"IHDR", b"prVt", b"IDAT", b"IEND"]))
        # The GIF's blocks and the JPEG's segments end exactly at the trailer, at sizes that
        # leave one sub-block of one byte or a segment too short to stand alone.
        for n in (4096, 38 + 257, 38 + 256, 38 + 2, 70000):
            data = toolserver.gif(n, b"s" * 16)
            self.assertEqual(len(data), n)
            at = 19
            self.assertEqual(data[at:at + 2], b"\x21\xfe")
            at += 2
            while data[at]:
                at += 1 + data[at]
            self.assertEqual(data[at + 1:], b"\x2c\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02\x4c\x01\x00\x3b", n)
        for n in (4096, 20 + 2 + 65537 + 2, 20 + 2 + 65537, 200000):
            data = toolserver.jpeg(n, b"s" * 16)
            self.assertEqual(len(data), n)
            at = 2
            while data[at:at + 2] != b"\xff\xd9":
                self.assertEqual(data[at], 0xff, n)
                at += 2 + struct.unpack(">H", data[at + 2:at + 4])[0]
            self.assertEqual(at, n - 2)
        data = make(bytes=4096, kind="webp")
        self.assertEqual((struct.unpack("<I", data[4:8])[0], data[8:16]), (4088, b"WEBPVP8X"))
        # Bytes that are neither text nor a picture, and a text as it is given.
        data = make(bytes=4096, kind="binary")
        self.assertEqual(len(data), 4096)
        not_utf8(data)
        self.assertFalse(any(data.startswith(s) for s in starts.values()))
        self.assertEqual(make(bytes=4096, text="plain words"), b"plain words")
        self.assertEqual(len(make(bytes=4096).decode("utf-8")), 4096)       # text, as before

    def test_a_delay_before_each_call_is_answered(self):
        self.s.control("delay", {"seconds": 1.5})
        t0 = time.time()
        self.assertFalse(self.c.call("probe")[1]["result"]["isError"])
        self.assertGreaterEqual(time.time() - t0, 1.4)
        self.s.control("delay", {"seconds": 0})
        t0 = time.time()
        self.c.call("probe")
        self.assertLess(time.time() - t0, 1.0)


class ACallThatJudgesTest(unittest.TestCase):
    """Section 12: `judge-tool`, the server whose call answers the verdict a step scripted
    (BEHAVIOUR-SPECS.md, 12.1; TOOLS.md, T-17), and what it holds of the artifacts it was sent."""

    def setUp(self):
        self.s = control.toolserver()
        self.addCleanup(self.s.stop)
        self.c = Client(self.s)
        self.s.control("listing", {"tools": [
            {"name": n, "description": f"The call {n}.", "inputSchema": {"type": "object"}}
            for n in ("verdict", "other", "slow", "flaky")]})

    def test_a_scripted_verdict_is_the_whole_structured_content(self):
        results = {"results": [{"case": k, "result": "pass", "why": f"case {k}"} for k in (1, 2, 3)]}
        self.s.control("verdict", {"name": "verdict", "structured": results})
        r = self.c.call("verdict", {"x": 1})[1]["result"]
        self.assertEqual((r["isError"], r["resultType"], r["structuredContent"]), (False, "complete", results))
        self.assertEqual(json.loads(r["content"][0]["text"]), results)
        # Another tool of the server still answers what it was given.
        self.assertEqual(self.c.call("other", {"x": 2})[1]["result"]["structuredContent"]["arguments"], {"x": 2})
        self.s.control("verdict", {"name": "verdict"})
        self.assertEqual(self.c.call("verdict", {"x": 3})[1]["result"]["structuredContent"]["arguments"], {"x": 3})

    def test_a_text_alone_holds_no_structured_content(self):
        self.s.control("verdict", {"name": "verdict", "text": "ok"})
        r = self.c.call("verdict")[1]["result"]
        self.assertEqual((r["isError"], r["content"]), (False, [{"type": "text", "text": "ok"}]))
        self.assertNotIn("structuredContent", r)
        self.s.control("verdict", {})
        self.assertIn("structuredContent", self.c.call("verdict")[1]["result"])

    def test_an_error_of_a_class_comes_before_the_verdict(self):
        self.s.control("verdict", {"name": "flaky", "structured": {"result": "pass", "why": "never"}})
        self.s.control("error", {"text": "the tool is busy", "class": "transient", "name": "flaky"})
        r = self.c.call("flaky")[1]["result"]
        self.assertEqual((r["isError"], r["_meta"][toolserver.CLASS], r["content"][0]["text"]),
                         (True, "transient", "the tool is busy"))

    def test_a_held_task_completes_with_the_verdict_or_is_cancelled(self):
        self.s.control("verdict", {"name": "slow", "structured": {"result": "pass", "why": "at last"}})
        self.s.control("task", {"hold": True})
        t = self.c.call("slow", {}, caps=TASKS, key="k1")[1]["result"]
        self.assertEqual((t["resultType"], t["status"]), ("task", "working"))
        get = lambda tid: self.c.rpc("tasks/get", {"taskId": tid}, meta())[1]["result"]   # noqa: E731
        self.assertEqual(get(t["taskId"])["status"], "working")
        u = self.c.call("slow", {}, caps=TASKS, key="k2")[1]["result"]
        self.c.rpc("tasks/cancel", {"taskId": u["taskId"]}, meta())
        self.assertEqual(get(u["taskId"])["status"], "cancelled")
        self.s.control("end", {"status": "completed"})
        done = get(t["taskId"])
        self.assertEqual((done["status"], done["result"]["structuredContent"]),
                         ("completed", {"result": "pass", "why": "at last"}))

    def test_what_it_was_sent_is_read_back_and_a_call_naming_it_is_answered(self):
        data = b'{"case": 1, "item": {"question": "one"}}\n{"case": 2, "item": {"question": "two"}}\n'
        h = hashlib.sha256(data).hexdigest()
        self.assertEqual(self.s.control("content", {"hex": h}), {"base64": None})
        self.assertEqual(self.c.http("PUT", toolserver.ARTIFACTS + h, data)[0], 200)
        import base64
        self.assertEqual(base64.b64decode(self.s.control("content", {"hex": h})["base64"]), data)
        self.s.control("verdict", {"name": "verdict", "structured": {"result": "pass", "why": "read"}})
        named = {"artifact": f"sha256:{h}", "bytes": len(data)}
        self.assertEqual(self.c.call("verdict", {"cases": named})[1]["result"]["structuredContent"]["result"], "pass")
        # One it does not hold is the tool's own error, whatever was scripted (T-11).
        r = self.c.call("verdict", {"cases": {"artifact": "sha256:" + "0" * 64, "bytes": 3}})[1]["result"]
        self.assertTrue(r["isError"])


def cc():
    return shutil.which("cc") or shutil.which("gcc")


@unittest.skipUnless(cc() and os.name == "posix", "no C compiler to build mcptool on this host")
class McpToolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.bin = images.compile_tool()
        except images.Unavailable as e:
            raise unittest.SkipTest(str(e))

    def run_tool(self, options, lines, files=None):
        root = Path(tempfile.mkdtemp(prefix="mcptool-"))
        self.addCleanup(shutil.rmtree, root, True)
        for d in ("artifacts", "out", "state", "run/tool"):
            (root / d).mkdir(parents=True)
        for name, data in (files or {}).items():
            (root / name).write_bytes(data)
        script = root / "script"
        script.write_text(images.tool_script(options), encoding="utf-8")
        env = dict(os.environ, MCPTOOL_SCRIPT=str(script), MCPTOOL_ROOT=str(root))
        sent = "".join(json.dumps(m) + "\n" for m in lines)
        r = subprocess.run([str(self.bin)], input=sent, capture_output=True, text=True, env=env, timeout=30)
        return r, [x for x in r.stdout.splitlines()], root

    @staticmethod
    def req(n, method, params=None, caps=None, key=None, version=MODERN):
        return {"jsonrpc": "2.0", "id": n, "method": method,
                "params": dict(params or {}, _meta=meta(version, caps, key))}

    def test_discover_list_and_a_call_that_echoes_and_records(self):
        data = b"notes " * 100
        h = hashlib.sha256(data).hexdigest()
        named = {"artifact": f"sha256:{h}", "bytes": len(data)}
        r, out, _ = self.run_tool({}, [
            self.req(1, "server/discover"), self.req(2, "tools/list"),
            self.req(3, "tools/call", {"name": "probe", "arguments": {"x": 1, "doc": named}}),
            self.req(4, "tools/list", version="1900-01-01"), self.req(5, "nope")],
            {f"artifacts/{h}": data, "run/tool/resources.json": b'{"cpus": 1}'})
        self.assertEqual(r.returncode, 0, r.stderr)
        got = [json.loads(x) for x in out]
        self.assertEqual([g["id"] for g in got], [1, 2, 3, 4, 5])
        self.assertEqual(got[0]["result"]["supportedVersions"], [MODERN])
        self.assertEqual([t["name"] for t in got[1]["result"]["tools"]], ["probe", "slow"])
        s = got[2]["result"]["structuredContent"]
        self.assertEqual(got[2]["result"]["resultType"], "complete")
        self.assertEqual(json.loads(got[2]["result"]["content"][0]["text"]), s)
        self.assertEqual(s["arguments"], {"x": 1, "doc": named})
        self.assertEqual((s["record"]["calls"], s["record"]["resources"]), (1, '{"cpus": 1}'))
        a = s["record"]["artifacts"][0]
        self.assertEqual((a["hex"], a["read"], a["sha256"]), (h, len(data), h))
        self.assertEqual(got[3]["error"]["code"], -32022)
        self.assertEqual(got[4]["error"]["code"], -32601)
        self.assertIn("mcptool: started", r.stderr)

    def test_with_older_it_also_speaks_the_revision_before(self):
        """fixes-19, BS-947: a conforming started server answers initialize at 2025-06-18 (T-14)."""
        opening = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                              "clientInfo": {"name": "t", "version": "1"}}}
        plain = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
        r, out, _ = self.run_tool({"older": 1}, [
            opening, {"jsonrpc": "2.0", "method": "notifications/initialized"}, plain])
        got = [json.loads(x) for x in out]
        self.assertEqual([g["id"] for g in got], [1, 2])
        self.assertEqual(got[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual([t["name"] for t in got[1]["result"]["tools"]], ["probe", "slow"])
        # Both revisions are listed, and neither another version nor a request with none is taken.
        both = [MODERN, "2025-06-18"]
        r, out, _ = self.run_tool({"older": 1}, [
            self.req(1, "server/discover"), self.req(2, "tools/list", version="1900-01-01"), plain,
            dict(opening, id=4, params={"protocolVersion": "1900-01-01"}), self.req(5, "tools/list")])
        got = [json.loads(x) for x in out]
        self.assertEqual(got[0]["result"]["supportedVersions"], both)
        self.assertEqual([(g["error"]["code"], g["error"]["data"]["supported"]) for g in got[1:4]],
                         [(-32022, both)] * 3)
        self.assertEqual(len(got[4]["result"]["tools"]), 2)
        # Without it, as before: the handshake is refused, and one revision listed.
        r, out, _ = self.run_tool({}, [opening, plain])
        self.assertEqual([json.loads(x)["error"]["data"]["supported"] for x in out], [[MODERN]] * 2)

    def test_state_an_artifact_of_its_own_and_an_exit(self):
        call = self.req(1, "tools/call", {"name": "probe", "arguments": {"x": 1}})
        r, out, root = self.run_tool({"state": 1, "error_first": 1, "out": 4096}, [call, dict(call, id=2)])
        first, second = (json.loads(x)["result"] for x in out)
        self.assertEqual((first["isError"], first["structuredContent"]["record"]["lines"]), (True, 1))
        self.assertEqual((second["isError"], second["structuredContent"]["record"]["lines"]), (False, 2))
        w = second["structuredContent"]["weights"]
        made = (root / "out" / w["artifact"][7:]).read_bytes()
        self.assertEqual((hashlib.sha256(made).hexdigest(), len(made)), (w["artifact"][7:], 4096))
        r, out, _ = self.run_tool({"stderr": "no weights", "exit": 3}, [call])
        self.assertEqual((r.returncode, out), (3, []))
        self.assertIn("no weights", r.stderr)
        r, out, _ = self.run_tool({"list": "other", "stdout_log": 1}, [self.req(1, "tools/list")])
        self.assertTrue(out[0].startswith("mcptool: started"))
        self.assertEqual([t["name"] for t in json.loads(out[1])["result"]["tools"]], ["other"])

    def test_state_bytes_appends_a_line_of_that_many_bytes(self):
        """specs-tools-v4, BS-826: 1,000 bytes appended at each call, an error at the first run."""
        call = self.req(1, "tools/call", {"name": "probe", "arguments": {"x": 1}})
        r, out, root = self.run_tool({"state": 1, "state_bytes": 1000, "error_first": 1}, [call])
        first = json.loads(out[0])["result"]
        self.assertEqual((first["isError"], first["structuredContent"]["record"]["lines"]), (True, 1))
        self.assertEqual((root / "state" / "log").stat().st_size, 1000)
        script = root / "script"
        r = subprocess.run([str(self.bin)], input=json.dumps(call) + "\n", capture_output=True, text=True,
                           env=dict(os.environ, MCPTOOL_SCRIPT=str(script), MCPTOOL_ROOT=str(root)), timeout=30)
        second = json.loads(r.stdout)["result"]
        self.assertEqual((second["isError"], second["structuredContent"]["record"]["lines"]), (False, 2))
        self.assertEqual((root / "state" / "log").stat().st_size, 2000)

    def test_always_an_error_a_refusal_and_a_held_first_call(self):
        call = self.req(1, "tools/call", {"name": "probe", "arguments": {"x": 1}})
        r, out, _ = self.run_tool({"state": 1, "error_always": 1}, [call, dict(call, id=2)])
        got = [json.loads(x)["result"] for x in out]
        self.assertEqual([(g["isError"], g["structuredContent"]["record"]["lines"]) for g in got],
                         [(True, 1), (True, 2)])
        self.assertIn("mcptool: request tools/call", r.stderr)
        r, out, _ = self.run_tool({"refuse": 1}, [self.req(1, "tools/list"), call])
        self.assertEqual([json.loads(x)["error"]["code"] for x in out], [-32601, -32601])
        r, out, root = self.run_tool({"state": 1, "hold_first": 1}, [call])
        first = json.loads(out[0])["result"]
        self.assertEqual((first["resultType"], first["status"]), ("task", "working"))
        self.assertEqual((root / "state" / "log").read_text().count("\n"), 1)

    def test_a_tool_of_another_name_is_answered_as_probe(self):
        """fixes-16, BS-839: the started Tool `st` keeps state as `probe` does."""
        call = self.req(1, "tools/call", {"name": "st", "arguments": {"id": "kept"}})
        r, out, root = self.run_tool({"tool": "st", "state": 1, "state_bytes": 4096, "error_always": 1},
                                     [call, self.req(2, "tools/call", {"name": "other", "arguments": {}})])
        first = json.loads(out[0])["result"]
        self.assertEqual((first["isError"], first["structuredContent"]["arguments"]), (True, {"id": "kept"}))
        self.assertEqual((root / "state" / "log").stat().st_size, 4096)
        self.assertEqual(json.loads(out[1])["error"]["code"], -32602)
        r, out, _ = self.run_tool({}, [call])
        self.assertEqual(json.loads(out[0])["error"]["code"], -32602)

    def test_a_held_first_call_answers_once_its_state_is_there(self):
        call = self.req(1, "tools/call", {"name": "probe", "arguments": {"x": 1}})
        root = Path(tempfile.mkdtemp(prefix="mcptool-"))
        self.addCleanup(shutil.rmtree, root, True)
        (root / "state").mkdir()
        (root / "state" / "log").write_text("a line of an earlier call\n", encoding="utf-8")
        script = root / "script"
        script.write_text(images.tool_script({"state": 1, "hold_first": 1}), encoding="utf-8")
        r = subprocess.run([str(self.bin)], input=json.dumps(call) + "\n", capture_output=True, text=True,
                           env=dict(os.environ, MCPTOOL_SCRIPT=str(script), MCPTOOL_ROOT=str(root)), timeout=30)
        got = json.loads(r.stdout)["result"]
        self.assertEqual((got["resultType"], got["structuredContent"]["record"]["lines"]), ("complete", 2))

    def test_a_task_one_for_a_key_and_a_cancel(self):
        call = self.req(1, "tools/call", {"name": "slow", "arguments": {"x": 2}}, TASKS, "k1")
        r, out, _ = self.run_tool({}, [call, dict(call, id=2)])
        a, b = (json.loads(x)["result"] for x in out)
        self.assertEqual((a["resultType"], a["ttlMs"], a["taskId"]), ("task", None, b["taskId"]))
        # The id is not known before the run, so the gets are sent in a run of their own.
        p = subprocess.Popen([str(self.bin)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                             env=dict(os.environ, MCPTOOL_SCRIPT="/nonexistent"))
        self.addCleanup(p.kill)

        def ask(m):
            p.stdin.write(json.dumps(m) + "\n")
            p.stdin.flush()
            return json.loads(p.stdout.readline())
        tid = ask(call)["result"]["taskId"]
        seen = [ask(self.req(n, "tasks/get", {"taskId": tid}))["result"] for n in (3, 4, 5)]
        self.assertEqual([s["status"] for s in seen], ["working", "working", "completed"])
        self.assertEqual(seen[2]["result"]["structuredContent"]["arguments"], {"x": 2})
        tid = ask(dict(call, id=6, params=dict(call["params"], _meta=meta(caps=TASKS, key="k2"))))["result"]["taskId"]
        ask(self.req(7, "tasks/cancel", {"taskId": tid}))
        self.assertEqual(ask(self.req(8, "tasks/get", {"taskId": tid}))["result"]["status"], "cancelled")
        self.assertEqual(ask(self.req(9, "tools/call", {"name": "slow"}))["result"]["resultType"], "complete")
        p.stdin.close()
        self.assertEqual(p.wait(10), 0)


@unittest.skipUnless(cc() and os.name == "posix", "no C compiler to build mcptool on this host")
class McpToolBringsTest(unittest.TestCase):
    """Section 11: the started test tool's listing, template and skills from the files of its image,
    its journal, and the ways a kept server's test server behaves (mcptool.c's header)."""

    @classmethod
    def setUpClass(cls):
        try:
            cls.bin = images.compile_tool()
        except images.Unavailable as e:
            raise unittest.SkipTest(str(e))

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="mcptool-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        for d in ("artifacts", "out", "state", "run/tool", "tool"):
            (self.root / d).mkdir(parents=True)

    def hold(self, files):
        """The files of an image, as images.tool_files() names them, under the root's /tool."""
        for name, data in files.items():
            path = self.root / "tool" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def run_tool(self, options, lines, timeout=30):
        script = self.root / "script"
        script.write_text(images.tool_script(options), encoding="utf-8")
        env = dict(os.environ, MCPTOOL_SCRIPT=str(script), MCPTOOL_ROOT=str(self.root))
        sent = "".join(json.dumps(m) + "\n" for m in lines)
        r = subprocess.run([str(self.bin)], input=sent, capture_output=True, text=True, env=env, timeout=timeout)
        return r, [json.loads(x) for x in r.stdout.splitlines()]

    req = staticmethod(McpToolTest.req)

    def call(self, n, name, arguments=None):
        return self.req(n, "tools/call", {"name": name, "arguments": arguments or {}})

    def test_the_tools_its_image_lists_are_those_it_answers(self):
        tools = [{"name": n, "description": f"The call {n}.", "inputSchema": {"type": "object"}}
                 for n in ("read", "write", "other")]
        self.hold(images.tool_files(tools=tools))
        r, got = self.run_tool({}, [self.req(1, "tools/list"), self.call(2, "read", {"x": 1}),
                                    self.call(3, "probe"), self.call(4, "rea")])
        self.assertEqual(got[0]["result"]["tools"], tools)
        self.assertEqual(got[1]["result"]["structuredContent"]["tool"], "read")
        self.assertEqual((got[2]["error"]["code"], got[3]["error"]["code"]), (-32602, -32602))

    def test_it_serves_its_template_and_its_skills(self):
        template = "apiVersion: drome/v0\nkind: Tool\nmetadata: {name: kit}\nspec:\n  calls:\n    read: {class: reads}\n"
        skills = {"kit-skill": {"SKILL.md": "---\nname: kit-skill\ndescription: \"How to use kit.\"\n---\n# kit\n",
                                "notes.md": "Notes, with a \\ and a \"quote\".\n"}}
        self.hold(images.tool_files(template=template, skills=skills))
        r, got = self.run_tool({}, [
            self.req(1, "server/discover"), self.req(2, "resources/list"),
            self.req(3, "resources/read", {"uri": "drome://tool.yaml"}),
            self.req(4, "resources/read", {"uri": "skill://kit-skill/SKILL.md"}),
            self.req(5, "resources/read", {"uri": "skill://kit-skill/notes.md"}),
            self.req(6, "resources/read", {"uri": "skill://kit-skill/absent.md"}),
            self.req(7, "resources/read", {"uri": "skill://../script"})])
        self.assertIn("resources", got[0]["result"]["capabilities"])
        self.assertEqual([(x["uri"], x["mimeType"]) for x in got[1]["result"]["resources"]],
                         [("drome://tool.yaml", "application/yaml"), ("skill://kit-skill/SKILL.md", "text/markdown"),
                          ("skill://kit-skill/notes.md", "text/markdown")])
        self.assertEqual(got[2]["result"]["contents"][0]["text"], template)
        self.assertEqual(got[3]["result"]["contents"][0]["text"], skills["kit-skill"]["SKILL.md"])
        self.assertEqual(got[4]["result"]["contents"][0]["text"], skills["kit-skill"]["notes.md"])
        self.assertEqual((got[5]["error"]["code"], got[6]["error"]["code"]), (-32002, -32002))

    def test_with_no_template_it_has_no_resources(self):
        r, got = self.run_tool({}, [self.req(1, "server/discover"), self.req(2, "resources/list"),
                                    self.req(3, "resources/read", {"uri": "drome://tool.yaml"})])
        self.assertNotIn("resources", got[0]["result"]["capabilities"])
        self.assertEqual((got[1]["error"]["code"], got[2]["error"]["code"]), (-32601, -32601))

    def journal(self):
        return [x.split(" ") for x in (self.root / "state" / "journal").read_text(encoding="utf-8").splitlines()]

    def test_a_journal_of_its_starts_and_requests_and_an_exit_at_the_first_call(self):
        options = {"journal": "mark-1", "exit_first": 3}
        r, got = self.run_tool(options, [self.req(1, "server/discover"), self.call(2, "probe")])
        self.assertEqual((r.returncode, [g["id"] for g in got]), (3, [1]))
        r, got = self.run_tool(options, [self.req(1, "tools/list"), self.call(2, "probe"), self.call(3, "probe")])
        self.assertEqual(r.returncode, 0, r.stderr)
        records = [g["result"]["structuredContent"]["record"] for g in got[1:]]
        self.assertEqual([(x["starts"], x["calls"]) for x in records], [(2, 1), (2, 2)])
        lines = self.journal()
        self.assertTrue(all(x[0] == "mark-1" for x in lines))
        starts = [x[2] for x in lines if x[1] == "start"]
        self.assertEqual((len(starts), len(set(starts))), (2, 2))
        self.assertEqual([(x[1], x[3], x[4]) for x in lines if x[2] == starts[0]],
                         [("start", "-", "-"), ("request", "server/discover", "-"), ("request", "tools/call", "probe")])
        self.assertEqual([(x[3], x[4]) for x in lines if x[2] == starts[1] and x[1] == "request"],
                         [("tools/list", "-"), ("tools/call", "probe"), ("tools/call", "probe")])

    def test_a_line_at_each_start_which_every_answer_counts(self):
        for want in (1, 2, 3):
            r, got = self.run_tool({"start_log": 1}, [self.call(1, "probe"), self.call(2, "probe")])
            self.assertEqual([g["result"]["structuredContent"]["record"]["lines"] for g in got], [want, want])

    def test_it_exits_after_its_seconds_and_a_silent_one_answers_nothing(self):
        script = self.root / "script"
        script.write_text(images.tool_script({"exit_after": 1}), encoding="utf-8")
        env = dict(os.environ, MCPTOOL_SCRIPT=str(script), MCPTOOL_ROOT=str(self.root))
        p = subprocess.Popen([str(self.bin)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, env=env)
        self.addCleanup(p.kill)
        p.stdin.write(json.dumps(self.req(1, "server/discover")) + "\n")
        p.stdin.flush()
        self.assertIn("result", json.loads(p.stdout.readline()))
        self.assertEqual(p.wait(10), 1)
        r, got = self.run_tool({"silent": 1, "journal": "mark-2"}, [self.req(1, "server/discover"),
                                                                    self.call(2, "probe")])
        self.assertEqual((r.returncode, got), (0, []))
        self.assertEqual([x[3] for x in self.journal() if x[1] == "request"], ["server/discover", "tools/call"])

    def test_the_image_holds_what_tool_files_names(self):
        files = images.tool_files(tools=[{"name": "read"}], template="t\n",
                                  skills={"b": {"SKILL.md": "s\n"}, "a": {"SKILL.md": "s\n", "n/x.md": "x\n"}})
        self.assertEqual(sorted(files), ["skills.index", "skills/a/SKILL.md", "skills/a/n/x.md", "skills/b/SKILL.md",
                                         "tool.yaml", "tools.json"])
        self.assertEqual(files["skills.index"], b"a/SKILL.md\na/n/x.md\nb/SKILL.md\n")
        self.assertEqual(files["tools.json"], b'[{"name":"read"}]')
        self.assertEqual(images.tool_files(), {})


if __name__ == "__main__":
    unittest.main()
