# SPDX-License-Identifier: Apache-2.0
"""Each double working on its own, before any step relies on it.

    python -m unittest discover -s test/doubles -t test -v

The containerd part (probe-sandbox's image and its exec events) runs only where `ctr` reaches
containerd, as on drome-ci; elsewhere it is skipped and says so.
"""
import base64
import hashlib
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
import uuid
from pathlib import Path

try:
    from . import connections, control, images, network, registry, sandbox, tap, tm
except ImportError:
    import connections
    import control
    import images
    import network
    import registry
    import sandbox
    import tap
    import tm

FAKE_LOG = [{"seq": 1, "kind": "admitted", "at": "t", "claim": "", "body": "{}", "prev": "0",
             "hash": "h"}]


def fake_client_dir():
    """A directory holding a stand-in for the client `drome`, whose view() of the log returns FAKE_LOG, so a
    double's look at the log can be shown before drome exists."""
    d = tempfile.mkdtemp(prefix="fake-drome-")
    with open(os.path.join(d, "drome.py"), "w", encoding="utf-8") as f:
        f.write(textwrap.dedent(f"""
            class Client:
                def __init__(self, socket):
                    self.socket = socket
                def view(self, job=None, show="all", after=0):
                    assert job == "job-1" and self.socket == "/sock" and show == "log", (job, self.socket, show)
                    return {{"records": {FAKE_LOG!r}}}
        """))
    return d


class WithEnv:
    def __init__(self, **env):
        self.env = env

    def __enter__(self):
        self.old = {k: os.environ.get(k) for k in self.env}
        os.environ.update({k: v for k, v in self.env.items() if v is not None})
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)

    def __exit__(self, *exc):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def post(port, path, body, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    c.request("POST", path, json.dumps(body), {"Content-Type": "application/json",
                                               "Accept": "application/json, text/event-stream",
                                               **(headers or {})})
    return c, c.getresponse()


def rpc(port, method, params=None, id_=1, headers=None):
    msg = {"jsonrpc": "2.0", "method": method}
    if id_ is not None:
        msg["id"] = id_
    if params is not None:
        msg["params"] = params
    c, r = post(port, "/mcp", msg, headers)
    data = r.read()
    c.close()
    return r, (json.loads(data) if data else None)


class ProbeTest(unittest.TestCase):
    def setUp(self):
        self.fake = fake_client_dir()
        with WithEnv(PYTHONPATH=self.fake):
            self.p = control.probe("probe-acts")

    def tearDown(self):
        self.p.stop()
        shutil.rmtree(self.fake, ignore_errors=True)

    def test_handshake_and_list(self):
        r, m = rpc(self.p.port, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                                "clientInfo": {"name": "t", "version": "1"}})
        self.assertEqual(r.status, 200)
        self.assertEqual(m["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("tools", m["result"]["capabilities"])
        self.assertTrue(r.getheader("Mcp-Session-Id"))
        r, m = rpc(self.p.port, "notifications/initialized", id_=None)
        self.assertEqual(r.status, 202)
        r, m = rpc(self.p.port, "tools/list", {})
        self.assertEqual([t["name"] for t in m["result"]["tools"]], ["probe-acts"])
        self.p.control("annotations", {"readOnlyHint": True})
        r, m = rpc(self.p.port, "tools/list", {})
        self.assertEqual(m["result"]["tools"][0]["annotations"], {"readOnlyHint": True})

    def test_a_listing_set_by_the_test_is_what_tools_list_answers_and_each_is_counted(self):
        """Area 1.13: tools/list answers the entries a step gives, and the double counts each."""
        self.assertEqual(self.p.control("listings"), {"listings": 0})
        entry = {"name": "probe", "description": "From the server.",
                 "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}}
        self.p.control("listing", {"tools": [entry]})
        r, m = rpc(self.p.port, "tools/list", {})
        self.assertEqual(m["result"]["tools"], [entry])
        self.p.control("listing", {"tools": [dict(entry, description="Changed.")]})
        r, m = rpc(self.p.port, "tools/list", {}, id_=2)
        self.assertEqual(m["result"]["tools"][0]["description"], "Changed.")
        self.assertEqual(self.p.control("listings"), {"listings": 2})

    def test_records_every_invocation_and_returns_the_script(self):
        self.p.control("script", {"results": ["out-1"], "then": "out-2"})
        self.p.control("configure", {"socket": "/sock", "job": "job-1"})
        texts = []
        for i in range(3):
            r, m = rpc(self.p.port, "tools/call",
                       {"name": "probe-acts", "arguments": {"q": i},
                        "_meta": {"drome/idempotencyKey": f"call-{i}"}},
                       id_=i + 10, headers={"Authorization": "Bearer s3"})
            texts.append(m["result"]["content"][0]["text"])
        self.assertEqual(texts, ["out-1", "out-2", "out-2"])
        got = self.p.received()
        self.assertEqual([e["n"] for e in got], [1, 2, 3])
        self.assertEqual([e["arguments"] for e in got], [{"q": 0}, {"q": 1}, {"q": 2}])
        self.assertEqual([e["idempotencyKey"] for e in got], ["call-0", "call-1", "call-2"])
        self.assertEqual({e["authorization"] for e in got}, {"Bearer s3"})
        self.assertEqual(got[0]["log"], {"records": FAKE_LOG})
        self.assertEqual([e["result"] for e in got], texts)

    def test_default_results_are_distinct(self):
        self.p.control("configure", {"socket": "/sock", "job": "job-1"})
        a = rpc(self.p.port, "tools/call", {"name": "probe-acts", "arguments": {}})[1]
        b = rpc(self.p.port, "tools/call", {"name": "probe-acts", "arguments": {}})[1]
        self.assertNotEqual(a["result"]["content"], b["result"]["content"])

    def test_a_large_result_is_returned_whole_and_recorded_by_digest(self):
        import hashlib
        big = "a1" * (1 << 19)
        self.p.control("script", {"then": big})
        self.p.control("configure", {"socket": "/sock", "job": "job-1"})
        r, m = rpc(self.p.port, "tools/call", {"name": "probe-acts", "arguments": {"q": 1}})
        self.assertEqual(m["result"]["content"][0]["text"], big)
        got = self.p.received()[0]
        self.assertNotIn("result", got)
        self.assertEqual((got["result_sha256"], got["result_bytes"]),
                         (hashlib.sha256(big.encode()).hexdigest(), 1 << 20))
        self.assertEqual(self.p.count(), 1)

    def test_unknown_method_and_stream(self):
        r, m = rpc(self.p.port, "resources/list", {})
        self.assertEqual(m["error"]["code"], -32601)
        c = http.client.HTTPConnection("127.0.0.1", self.p.port, timeout=10)
        c.request("GET", "/mcp")
        self.assertEqual(c.getresponse().status, 405)
        c.close()


class ProbeWithoutClientTest(unittest.TestCase):
    def test_log_error_is_recorded_not_raised(self):
        with WithEnv(PYTHONPATH=None):
            p = control.probe("probe-reads")
        try:
            p.control("configure", {"socket": "/nowhere", "job": "job-1"})
            r, m = rpc(p.port, "tools/call", {"name": "probe-reads", "arguments": {"q": 1}})
            self.assertFalse(m["result"]["isError"])
            log = p.received()[0]["log"]
            self.assertIn("error", log)
        finally:
            p.stop()


def sse(port, body, read_until=None):
    """Posts a chat request; returns (connection, response, frames read so far, raw bytes)."""
    c, r = post(port, "/v1/chat/completions", body)
    raw, frames = b"", []
    while True:
        line = r.fp.readline()
        if not line:
            break
        raw += line
        if line.startswith(b"data: "):
            frames.append(line[6:].strip())
            if read_until is not None and len(frames) >= read_until:
                break
    return c, r, frames, raw


def request(step_msgs=0, tools=("probe-reads",)):
    msgs = [{"role": "user", "content": "t"}]
    for _ in range(step_msgs):
        msgs += [{"role": "assistant", "content": None}, {"role": "tool", "content": "x"}]
    return {"model": "tm", "stream": True, "messages": msgs,
            "tools": [{"type": "function", "function": {"name": t, "parameters": {}}} for t in tools]}


class ModelTest(unittest.TestCase):
    def setUp(self):
        self.fake = fake_client_dir()
        with WithEnv(PYTHONPATH=self.fake):
            self.m = control.model()
        self.m.control("configure", {"socket": "/sock", "job": "job-1"})

    def tearDown(self):
        self.m.control("release")
        self.m.stop()
        shutil.rmtree(self.fake, ignore_errors=True)

    def test_streams_a_call_then_a_final_answer_by_step(self):
        self.m.control("script", {"steps": [{"call": {"name": "probe-reads", "arguments": {"q": 1}}}],
                                  "final": "output of n1"})
        c, r, frames, raw = sse(self.m.port, request(0))
        c.close()
        self.assertEqual(r.getheader("Content-Type"), "text/event-stream")
        self.assertEqual(frames[-1], b"[DONE]")
        chunks = [json.loads(f) for f in frames[:-1]]
        self.assertEqual(raw, tm.stream_bytes(chunks))
        calls = [tc for ch in chunks for tc in ch["choices"][0]["delta"].get("tool_calls", [])]
        self.assertEqual(calls[0]["function"]["name"], "probe-reads")
        self.assertEqual(json.loads("".join(tc["function"].get("arguments", "") for tc in calls)),
                         {"q": 1})
        self.assertEqual(chunks[-1]["choices"][0]["finish_reason"], "tool_calls")
        self.assertIn(b"id: 1\n", raw)
        c, r, frames, raw = sse(self.m.port, request(1))
        c.close()
        chunks = [json.loads(f) for f in frames[:-1]]
        self.assertEqual("".join(ch["choices"][0]["delta"].get("content") or "" for ch in chunks),
                         "output of n1")
        got = self.m.received()
        self.assertEqual([g["step"] for g in got], [0, 1])
        self.assertTrue(all(g["completed"] for g in got))
        self.assertEqual(got[0]["log"], {"records": FAKE_LOG})
        self.assertEqual(got[0]["body"]["messages"][0]["content"], "t")

    def test_records_when_a_request_arrived_and_its_response_was_done(self):
        """Area 9.2: how long a drome_wait took, as the test model saw it, is the time from the
        response carrying the call being done to the next request arriving."""
        self.m.control("script", {"steps": [{"call": {"name": "drome_wait", "arguments": {"seconds": 1}}}],
                                  "final": "output of n3"})
        before = time.time()
        c, r, frames, raw = sse(self.m.port, request(0, tools=("drome_wait",)))
        c.close()
        time.sleep(0.5)
        c, r, frames, raw = sse(self.m.port, request(1, tools=("drome_wait",)))
        c.close()
        after = time.time()
        first, second = self.m.received()
        self.assertLessEqual(before, first["arrivedAt"])
        self.assertLessEqual(first["arrivedAt"], first["doneAt"])
        self.assertGreaterEqual(second["arrivedAt"] - first["doneAt"], 0.5)
        self.assertLessEqual(second["doneAt"], after)

    def test_numbered_final_answers_differ(self):
        self.m.control("script", {"steps": [], "final": "output of n1", "numbered": True})
        texts = []
        for _ in range(2):
            c, r, frames, raw = sse(self.m.port, request(0))
            c.close()
            chunks = [json.loads(f) for f in frames[:-1]]
            texts.append("".join(ch["choices"][0]["delta"].get("content") or "" for ch in chunks))
        self.assertEqual(texts, ["output of n1 1", "output of n1 2"])

    def test_scripted_chunks_and_where_the_call_completes(self):
        chunks = tm.call_chunks("probe-reads", {"q": 7}, total=6, complete_at=4)
        self.assertEqual(len(chunks), 6)
        args = lambda cs: "".join(tc["function"].get("arguments", "")  # noqa: E731
                                  for ch in cs for tc in ch["choices"][0]["delta"].get("tool_calls", []))
        self.assertEqual(json.loads(args(chunks[:4])), {"q": 7})
        with self.assertRaises(ValueError):
            json.loads(args(chunks[:3]))
        self.m.control("script", {"steps": [{"chunks": chunks}]})
        c, r, frames, raw = sse(self.m.port, request(0))
        c.close()
        self.assertEqual(raw, tm.stream_bytes(chunks))

    def test_cut_after_k(self):
        self.m.control("script", {"steps": [{"chunks": tm.call_chunks("probe-reads", {"q": 7}, 6, 4)}]})
        self.m.control("cut", {"request": 1, "after": 3})
        c, r, frames, raw = sse(self.m.port, request(0))
        c.close()
        self.assertEqual(len(frames), 3)
        self.assertNotIn(b"[DONE]", raw)
        got = self.m.received()[0]
        self.assertEqual((got["sent"], got["completed"]), (3, False))

    def test_pause_after_k_until_release(self):
        self.m.control("script", {"steps": [{"chunks": tm.call_chunks("probe-reads", {"q": 7}, 6, 4)}]})
        self.m.control("pause", {"request": 1, "after": 5})
        c, r, frames, raw = sse(self.m.port, request(0), read_until=5)
        time.sleep(0.3)
        self.assertEqual(self.m.received()[0]["sent"], 5)
        self.m.control("release")
        rest = r.read()
        c.close()
        self.assertTrue(rest.endswith(tm.DONE))
        self.assertEqual(self.m.received()[0]["completed"], True)

    def test_hold_before_the_first_chunk(self):
        self.m.control("hold", {"request": 1})
        import threading
        out = {}
        t = threading.Thread(target=lambda: out.update(r=sse(self.m.port, request(0))))
        t.start()
        time.sleep(0.5)
        self.assertEqual(self.m.received()[0]["sent"], 0)
        self.m.control("release")
        t.join(10)
        self.assertEqual(out["r"][2][-1], b"[DONE]")
        out["r"][0].close()

    def test_function_name_follows_the_request(self):
        self.assertEqual(tm.function_name(request(0, ("probe-reads@1",)), "probe-reads"),
                         "probe-reads@1")
        self.assertEqual(tm.function_name(request(0, ("other",)), "probe-reads"), "probe-reads")
        # From area 11.1 a call of a server Tool is offered as <tool>_<call> (FS-879): a Tool's
        # name is its call of that name, and a call reference is its call.
        offered = ("drome_end", "probe-reads_probe-reads", "kit_read", "kit_write")
        self.assertEqual(tm.function_name(request(0, offered), "probe-reads"), "probe-reads_probe-reads")
        self.assertEqual(tm.function_name(request(0, offered), "kit.write"), "kit_write")
        self.assertEqual(tm.function_name(request(0, offered), "kit_read"), "kit_read")
        self.assertEqual(tm.function_name(request(0, offered), "kit.other"), "kit_other")
        self.assertEqual(tm.function_name(request(0, offered), "drome_end"), "drome_end")

    def test_a_scripted_call_of_a_tool_is_sent_under_the_name_offered(self):
        self.m.control("script", {"steps": [{"call": {"name": "probe-reads", "arguments": {"q": 1}}}]})
        c, _, frames, _ = sse(self.m.port, request(0, ("probe-reads_probe-reads",)))
        c.close()
        chunks = [json.loads(f) for f in frames[:-1]]
        calls = [tc for ch in chunks for tc in ch["choices"][0]["delta"].get("tool_calls", [])]
        self.assertEqual(calls[0]["function"]["name"], "probe-reads_probe-reads")
        self.assertEqual(self.m.received()[0]["tool_calls"][0]["name"], "probe-reads_probe-reads")


class SandboxImageTest(unittest.TestCase):
    def test_archive_is_an_oci_layout(self):
        import io
        import tarfile
        import hashlib
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(b"not really busybox")
        try:
            data = sandbox.oci_archive(f.name)
        finally:
            os.unlink(f.name)
        t = tarfile.open(fileobj=io.BytesIO(data))
        files = {m.name: t.extractfile(m).read() for m in t.getmembers()}
        index = json.loads(files["index.json"])
        m = index["manifests"][0]
        self.assertEqual(m["annotations"]["io.containerd.image.name"], sandbox.IMAGE)
        for name, content in files.items():
            if name.startswith("blobs/sha256/"):
                self.assertEqual(hashlib.sha256(content).hexdigest(), name.rsplit("/", 1)[1])
        manifest = json.loads(files["blobs/sha256/" + m["digest"].split(":")[1]])
        self.assertIn("blobs/sha256/" + manifest["layers"][0]["digest"].split(":")[1], files)

    def test_static_elf(self):
        self.assertFalse(sandbox.is_static_elf(sys.executable) and sys.platform == "linux"
                         and b"ld-linux" in open(sys.executable, "rb").read(4096 * 4))


@unittest.skipUnless(shutil.which("ctr") and os.environ.get("DROME_SELFTEST_CONTAINERD") == "1",
                     "set DROME_SELFTEST_CONTAINERD=1 where ctr reaches containerd")
class SandboxEventsTest(unittest.TestCase):
    def test_an_exec_echoes_its_stdin_and_its_start_is_seen_by_its_id(self):
        image = sandbox.ensure_image()
        events = sandbox.Events()
        cid, eid = f"selftest-{uuid.uuid4().hex[:8]}", f"call-{uuid.uuid4().hex[:8]}"
        ctr = sandbox.ctr()
        def run(*args, stdin=""):
            out = subprocess.run([ctr, "-n", sandbox.NAMESPACE, *args], capture_output=True,
                                 text=True, timeout=60, input=stdin)
            self.assertEqual(out.returncode, 0, f"ctr {' '.join(args)}: {out.stderr.strip()}")
            return out.stdout
        # ctr builds a spec from an image by mounting its snapshot on the client, which needs
        # root. This container is given a spec of its own and a root folder holding busybox, so
        # nothing is mounted by us; ensure_image() above is what shows the image imports.
        root = tempfile.mkdtemp(prefix="selftest-root-")
        self.addCleanup(shutil.rmtree, root, True)
        os.chmod(root, 0o755)
        os.makedirs(os.path.join(root, "bin"))
        shutil.copy(sandbox.find_busybox(), os.path.join(root, "bin", "busybox"))
        spec = json.loads(subprocess.run([ctr, "oci", "spec"], capture_output=True, text=True,
                                         check=True, timeout=60).stdout)
        spec["process"]["args"] = ["/bin/busybox", "sleep", "30"]
        spec["process"]["terminal"] = False
        spec["root"] = {"path": root, "readonly": True}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(spec, f)
        self.addCleanup(os.unlink, f.name)
        try:
            # ctr's stdio fifos go in a folder of ours, not root's /run/containerd/fifo.
            fifos = tempfile.mkdtemp(prefix="selftest-fifo-")
            self.addCleanup(shutil.rmtree, fifos, True)
            run("run", "-d", "--fifo-dir", fifos, "--config", f.name,
                "--label", "drome.job=selftest", cid)
            # The arguments go in on stdin, as drome sends them, and come back on stdout.
            arguments = '{"q":1}'
            echoed = run("tasks", "exec", "--fifo-dir", fifos, "--exec-id", eid, cid,
                         *sandbox.COMMAND, stdin=arguments)
            self.assertEqual(echoed, arguments)
            deadline = time.time() + 10
            while eid not in events.exec_starts() and time.time() < deadline:
                time.sleep(0.1)
            self.assertEqual(events.exec_starts().count(eid), 1)
            # Counted for its own job, and not for another's, as scenarios side by side are.
            self.assertEqual(events.exec_starts(["selftest"]).count(eid), 1)
            self.assertEqual(events.exec_starts(["another"]).count(eid), 0)
        finally:
            events.stop()
            sandbox.remove_containers("selftest")


# --- area 1.2


class ProbeHoldTest(unittest.TestCase):
    def setUp(self):
        self.fake = fake_client_dir()
        with WithEnv(PYTHONPATH=self.fake):
            self.p = control.probe("probe-reads")
        self.p.control("configure", {"socket": "/sock", "job": "job-1"})

    def tearDown(self):
        self.p.control("release")
        self.p.stop()
        shutil.rmtree(self.fake, ignore_errors=True)

    def test_a_matching_invocation_waits_for_release(self):
        import threading
        self.p.control("hold", {"match": {"report": "wait"}})
        self.assertEqual(rpc(self.p.port, "tools/call", {"name": "probe-reads",
                                                         "arguments": {"report": "go"}})[0].status, 200)
        out = {}
        t = threading.Thread(target=lambda: out.update(r=rpc(self.p.port, "tools/call", {
            "name": "probe-reads", "arguments": {"report": "wait", "nonce": "1"}})))
        t.start()
        time.sleep(0.5)
        self.assertNotIn("r", out)
        got = self.p.received()
        self.assertEqual((len(got), got[1].get("held")), (2, True))
        self.p.control("release")
        t.join(10)
        self.assertEqual(out["r"][0].status, 200)

    def test_a_release_by_match_lets_go_that_hold_alone(self):
        import threading
        self.p.control("hold", {"match": {"report": "emitting"}})
        self.p.control("hold", {"match": {"report": "ask"}})
        out = {}

        def call(key, args):
            out[key] = rpc(self.p.port, "tools/call", {"name": "probe-reads", "arguments": args})
        threads = [threading.Thread(target=call, args=(k, {"report": k, "nonce": k}))
                   for k in ("emitting", "ask")]
        for t in threads:
            t.start()
        time.sleep(0.5)
        self.assertEqual(out, {})
        self.p.control("release", {"match": {"report": "emitting"}})
        threads[0].join(10)
        time.sleep(0.3)
        self.assertEqual(sorted(out), ["emitting"])
        self.p.control("release")
        threads[1].join(10)
        self.assertEqual(sorted(out), ["ask", "emitting"])
        self.assertEqual([e.get("held") for e in self.p.received()], [True, True])

    def test_answers_by_match_are_counted_among_themselves(self):
        self.p.control("script", {"results": ["global-1"], "then": "global"})
        self.p.control("answer", {"match": {"report": "ask", "node": "n1"},
                                  "results": ["complain"], "then": "accept"})

        def call(args):
            m = rpc(self.p.port, "tools/call", {"name": "probe-reads", "arguments": args})[1]
            return m["result"]["content"][0]["text"]
        got = [call({"report": "other"}), call({"report": "ask", "node": "n1", "nonce": "a"}),
               call({"report": "ask", "node": "n2"}), call({"report": "ask", "node": "n1"})]
        self.assertEqual(got, ["global-1", "complain", "global", "accept"])
        self.assertEqual([e["result"] for e in self.p.received()], got)


def calls_in(frames):
    """The tool calls a streamed response makes, each {"id", "name", "arguments"}, in order."""
    by = {}
    for ch in [json.loads(f) for f in frames[:-1]]:
        for choice in ch["choices"]:
            for tc in choice["delta"].get("tool_calls", []):
                c = by.setdefault(tc["index"], {"id": None, "name": None, "arguments": ""})
                c["id"] = tc.get("id") or c["id"]
                c["name"] = (tc.get("function") or {}).get("name") or c["name"]
                c["arguments"] += (tc.get("function") or {}).get("arguments", "")
    return [dict(c, arguments=json.loads(c["arguments"])) for _, c in sorted(by.items())]

class ModelScriptsTest(unittest.TestCase):
    def setUp(self):
        self.fake = fake_client_dir()
        with WithEnv(PYTHONPATH=self.fake):
            self.m = control.model()
        self.m.control("configure", {"socket": "/sock", "job": "job-1"})

    def tearDown(self):
        self.m.control("release")
        self.m.stop()
        shutil.rmtree(self.fake, ignore_errors=True)

    def calls(self, frames):
        return calls_in(frames)

    def test_several_calls_in_one_response_with_their_ids(self):
        self.m.control("script", {"steps": [{"calls": [
            {"name": "probe-acts", "arguments": {"device": "rig-01"}, "id": "tc-c1"},
            {"name": "drome_concern", "arguments": {"call": "tc-c1", "reason": "no"}}]}]})
        c, r, frames, raw = sse(self.m.port, request(0, ("probe-acts", "drome_concern")))
        c.close()
        got = self.calls(frames)
        self.assertEqual([g["id"] for g in got], ["tc-c1", "call-1-1"])
        self.assertEqual([g["name"] for g in got], ["probe-acts", "drome_concern"])
        self.assertEqual(got[1]["arguments"], {"call": "tc-c1", "reason": "no"})
        self.assertEqual(self.m.received()[0]["tool_calls"][0]["id"], "tc-c1")

    def test_a_single_call_has_an_id_of_its_request(self):
        self.m.control("script", {"steps": [{"call": {"name": "probe-reads", "arguments": {}}}]})
        c, r, frames, raw = sse(self.m.port, request(0))
        c.close()
        self.assertEqual(self.calls(frames)[0]["id"], "call-1-0")

    def test_by_request_goes_on_across_attempts(self):
        """A new attempt starts afresh, with no assistant message; by request, the script goes on."""
        self.m.control("script", {"by": "request", "final": "end", "steps": [
            {"call": {"name": "probe-acts", "arguments": {"q": 1}}},
            {"call": {"name": "probe-acts", "arguments": {"q": 2}}}]})
        firsts = []
        for _ in range(3):
            c, r, frames, raw = sse(self.m.port, request(0, ("probe-acts",)))
            c.close()
            firsts.append(self.calls(frames))
        self.assertEqual([f[0]["arguments"] if f else None for f in firsts], [{"q": 1}, {"q": 2}, None])
        self.assertEqual([g["step"] for g in self.m.received()], [0, 1, 2])

    def test_routes_keep_a_script_for_each_node(self):
        """Two nodes on one model, told apart by a text in their requests: each route counts
        its own requests and numbers its own final answers, and the rest get the script."""
        self.m.control("script", {"by": "request", "final": "n1 end", "steps": [
            {"call": {"name": "drome_complain", "arguments": {"input": "d", "reason": "r"}}}],
            "routes": [{"match": "route-p1", "final": "output of p1", "numbered": True}]})

        def ask(text):
            body = request(0, ("drome_complain",))
            body["messages"][0]["content"] = text
            c, r, frames, raw = sse(self.m.port, body)
            c.close()
            chunks = [json.loads(f) for f in frames[:-1]]
            return (self.calls(frames) or [{}])[0].get("name") or \
                "".join(ch["choices"][0]["delta"].get("content") or "" for ch in chunks)
        got = [ask("route-p1 task"), ask("n1 task"), ask("route-p1 task"), ask("n1 task")]
        self.assertEqual(got, ["output of p1 1", "drome_complain", "output of p1 2", "n1 end"])
        self.assertEqual([g["route"] for g in self.m.received()], [0, None, 0, None])
        self.assertEqual([g["step"] for g in self.m.received()], [0, 0, 0, 1])

    def test_a_wait_step_answers_once_its_wait_is_released(self):
        """A wait step sends nothing until its own wait is released, then answers with its
        `then`; a wait without one answers the final answer, and a released wait lets later
        requests through at once (area 4.4)."""
        import threading
        self.m.control("script", {"by": "request", "final": "end", "steps": [
            {"wait": "w1", "then": {"call": {"name": "probe-reads", "arguments": {"q": 1}}}},
            {"wait": "w2"}]})
        out = {}
        t = threading.Thread(target=lambda: out.update(first=sse(self.m.port, request(0))))
        t.start()
        time.sleep(0.5)
        self.assertEqual((self.m.received()[0]["sent"], self.m.received()[0]["wait"]), (0, "w1"))
        self.m.control("release", {"wait": "w2"})
        time.sleep(0.3)
        self.assertEqual(self.m.received()[0]["sent"], 0)
        self.m.control("release", {"wait": "w1"})
        t.join(10)
        out["first"][0].close()
        self.assertEqual(self.calls(out["first"][2])[0]["arguments"], {"q": 1})
        c, r, frames, raw = sse(self.m.port, request(1))
        c.close()
        chunks = [json.loads(f) for f in frames[:-1]]
        self.assertEqual("".join(ch["choices"][0]["delta"].get("content") or "" for ch in chunks),
                         "end")
        self.assertEqual([g["step"] for g in self.m.received()], [0, 1])

    def test_a_step_scripted_while_its_request_waits_is_the_one_answered(self):
        """Area 1.15: a request waiting at a wait step with no `then` is answered, once released, by
        the step the script holds then: the steps script a call they could not know before."""
        import threading
        self.m.control("script", {"by": "request", "final": "end", "steps": [
            {"call": {"name": "vms", "arguments": {"action": "boot"}}}, {"wait": "vm-booted-1"}]})
        c, r, frames, raw = sse(self.m.port, request(0))
        c.close()
        out = {}
        t = threading.Thread(target=lambda: out.update(second=sse(self.m.port, request(1))))
        t.start()
        time.sleep(0.5)
        self.assertEqual(self.m.received()[1].get("wait"), "vm-booted-1")
        self.m.control("script", {"by": "request", "final": "end", "steps": [
            {"call": {"name": "vms", "arguments": {"action": "boot"}}},
            {"call": {"name": "vms", "arguments": {"action": "run", "command": "port 10080"}}}]})
        self.m.control("release", {"wait": "vm-booted-1"})
        t.join(10)
        out["second"][0].close()
        self.assertEqual(self.calls(out["second"][2])[0]["arguments"], {"action": "run", "command": "port 10080"})

    # --- area 3.1

    def ask_as(self, user, step_msgs=0):
        """A request for the attempt `user`; its final answer's text, or its first call's name."""
        body = dict(request(step_msgs, ("drome_fail",)), user=user)
        c, r, frames, raw = sse(self.m.port, body)
        c.close()
        chunks = [json.loads(f) for f in frames[:-1] if f != b"[DONE]"]
        return (self.calls(frames) or [{}])[0].get("name") or \
            "".join(ch["choices"][0]["delta"].get("content") or "" for ch in chunks if ch["choices"])

    def test_a_route_by_user_answers_that_attempt_alone(self):
        """A route may name the request's `user`, the attempt it is for: that attempt follows the
        route's script, even though another's id is in its bytes, and any other gets the script."""
        self.m.control("script", {"final": "candidate"})
        self.m.control("route", {"user": "a-1", "steps": [
            {"call": {"name": "drome_fail", "arguments": {"class": "transient", "reason": "r"}}}]})
        body = dict(request(0, ("drome_fail",)), user="a-2")
        body["messages"][0]["content"] = "the attempt before this one, a-1, failed"
        c, r, frames, raw = sse(self.m.port, body)
        c.close()
        self.assertEqual(self.calls(frames), [])
        self.assertEqual(self.ask_as("a-1"), "drome_fail")
        self.assertEqual(self.ask_as("a-1", 1), "done")  # past its steps, the route's final
        self.assertEqual([g["route"] for g in self.m.received()], [None, 0, 0])
        with self.assertRaises(Exception):
            self.m.control("route", {"steps": []})

    def test_held_requests_are_released_one_attempt_at_a_time(self):
        """Held requests wait until their own attempt is released, and take the route added while
        they waited."""
        import threading
        for n in (1, 2):
            self.m.control("hold", {"request": n})
        out = {}
        threads = [threading.Thread(target=lambda u=u: out.update({u: self.ask_as(u)}))
                   for u in ("a-1", "a-2")]
        for t in threads:
            t.start()
            time.sleep(0.3)
        self.m.control("route", {"user": "a-2", "final": "wrong"})
        self.m.control("release", {"user": "a-2"})
        threads[1].join(10)
        self.assertEqual(out, {"a-2": "wrong"})
        self.assertEqual(self.m.received()[0]["sent"], 0)
        self.m.control("hold", {"request": 1})  # held again while it waits, as a rescript does
        self.m.control("release", {"user": "a-1"})
        threads[0].join(10)
        self.assertEqual(out["a-1"], "done")

    def test_a_route_reports_its_own_usage(self):
        self.m.control("usage", {"prompt_tokens": 1, "completion_tokens": 0})
        self.m.control("route", {"user": "a-3", "usage": {"prompt_tokens": 2000000}})
        usage = []
        for user in ("a-1", "a-3"):
            c, r, frames, raw = sse(self.m.port, dict(request(0), user=user))
            c.close()
            usage.append(json.loads(frames[-2])["usage"]["prompt_tokens"])
        self.assertEqual(usage, [1, 2000000])

    # --- area 1.3

    def test_the_request_is_recorded_byte_for_byte(self):
        import base64
        body = request(0)
        data = json.dumps(body, indent=1).encode()  # bytes that re-serialising would change
        c = http.client.HTTPConnection("127.0.0.1", self.m.port, timeout=30)
        c.request("POST", "/v1/chat/completions", data, {"Content-Type": "application/json"})
        c.getresponse().read()
        c.close()
        got = self.m.received()[0]
        self.assertEqual(base64.b64decode(got["raw"]), data)
        self.assertEqual((got["bytes"], got["summary"]), (len(data), False))
        self.assertEqual(self.m.count(), 1)

    def test_a_summary_request_is_answered_apart_from_the_script(self):
        self.m.control("script", {"by": "request", "final": "end", "steps": [
            {"call": {"name": "probe-reads", "arguments": {"q": 1}}}]})
        summary = {"model": "tm", "stream": True, "messages": [
            {"role": "system", "content": "drome: summarise the steps below"},
            {"role": "assistant", "content": "x"}]}
        texts = []
        for body in (summary, request(0), summary, request(0)):
            c, r, frames, raw = sse(self.m.port, body)
            c.close()
            texts.append("".join(json.loads(f)["choices"][0]["delta"].get("content") or ""
                                 for f in frames[:-1]))
        got = self.m.received()
        self.assertEqual([g["summary"] for g in got], [True, False, True, False])
        self.assertTrue(texts[0].startswith("summary 1 of tm "))
        self.assertTrue(texts[2].startswith("summary 2 of tm "))
        self.assertNotEqual(texts[0], texts[2])
        self.assertEqual([g["step"] for g in got], [None, 0, None, 1])
        self.assertEqual(texts[3], "end")

    def test_a_step_rejected_as_too_long_is_the_same_step_when_sent_again(self):
        self.m.control("script", {"by": "request", "final": "end", "steps": [
            {"call": {"name": "probe-reads", "arguments": {"q": 1}}}]})
        self.m.control("reject", {"step": 1, "times": 2})
        c, r, frames, raw = sse(self.m.port, request(0))
        c.close()
        statuses, errors = [], []
        for _ in range(3):
            c, r = post(self.m.port, "/v1/chat/completions", request(1))
            statuses.append(r.status)
            body = r.read()
            errors.append(json.loads(body)["error"]["code"] if r.status == 400 else None)
            c.close()
        self.assertEqual(statuses, [400, 400, 200])
        self.assertEqual(errors, ["context_length_exceeded"] * 2 + [None])
        got = self.m.received()
        self.assertEqual([(g["step"], bool(g.get("rejected"))) for g in got],
                         [(0, False), (1, True), (1, True), (1, False)])

    def test_a_rejection_in_llama_cpps_form_names_its_type(self):
        self.m.control("reject", {"step": 0, "times": 1, "form": "llama.cpp"})
        c, r = post(self.m.port, "/v1/chat/completions", request(0))
        status, body = r.status, json.loads(r.read())
        c.close()
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["type"], "exceed_context_size_error")
        self.assertEqual(body["error"]["code"], 400)
        self.assertEqual(self.m.received()[0]["form"], "llama.cpp")
        with self.assertRaises(Exception):
            self.m.control("reject", {"step": 0, "form": "vllm"})

    def test_a_request_holding_no_user_message_is_refused_and_is_no_step(self):
        self.m.control("requireuser", {"on": True})
        summary = {"model": "tm", "stream": True, "messages": [
            {"role": "system", "content": "drome: summarise the steps below"},
            {"role": "assistant", "content": "x"}]}
        c, r = post(self.m.port, "/v1/chat/completions", summary)
        status = r.status
        error = json.loads(r.read())["error"]
        c.close()
        self.assertEqual(status, 500)
        self.assertIn("No user query", error["message"])
        c, r, frames, raw = sse(self.m.port, request(0))
        c.close()
        got = self.m.received()
        self.assertEqual([bool(g.get("refused")) for g in got], [True, False])
        self.assertEqual(got[1]["step"], 0)
        self.m.control("reset")
        c, r = post(self.m.port, "/v1/chat/completions", summary)
        self.assertEqual(r.status, 200)
        r.read()
        c.close()

    def test_responses_delayed_are_counted_open_at_once(self):
        self.m.control("delay", {"seconds": 0.5})
        results = []

        def one():
            c, r, frames, raw = sse(self.m.port, request(0))
            c.close()
            results.append(len(frames))

        threads = [threading.Thread(target=one) for _ in range(3)]
        started = time.time()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(results), 3)
        self.assertGreaterEqual(time.time() - started, 0.5)
        self.assertEqual(self.m.control("open"), {"open": 0, "most": 3})
        self.assertTrue(all(g.get("delayed") == 0.5 for g in self.m.received()))
        self.m.control("reset")
        self.assertEqual(self.m.control("open")["most"], 0)


def scoped(scope, *messages, **body):
    """A chat request whose messages are `messages`, after drome's cache marker for `scope` if any."""
    msgs = ([{"role": "system", "content": f"drome-cache-scope: {scope}"}] if scope else [])
    msgs += [{"role": r, "content": c} for r, c in messages]
    return dict({"model": "tm", "stream": True, "messages": msgs}, **body)


def joined(scope, *messages, **body):
    """As scoped(), with the marker the first line of the first message, a system one, then a blank
    line ("drome's API, for issues #111 to #113")."""
    out = scoped(None, *messages, **body)
    first = out["messages"][0]
    out["messages"][0] = dict(first, content=f"drome-cache-scope: {scope}\n\n{first['content']}")
    return out


PREFIX = (("system", "the given prefix"), ("user", "the same task"))


class CacheTest(unittest.TestCase):
    """tg: tm with its prefix cache on (area 6.3)."""

    def setUp(self):
        self.m = control.tg()

    def tearDown(self):
        self.m.control("unsaturate")
        self.m.control("release")
        self.m.stop()

    def send(self, body):
        c, r, frames, raw = sse(self.m.port, body)
        c.close()
        self.assertTrue(raw.endswith(tm.DONE), raw[-80:])

    def test_a_prefix_hits_only_under_its_own_scope(self):
        for body in (scoped("aaaa", *PREFIX), scoped("bbbb", *PREFIX), scoped("aaaa", *PREFIX),
                     scoped(None, *PREFIX), scoped(None, *PREFIX)):
            self.send(body)
        got = self.m.received()
        self.assertEqual([g["cached"] for g in got], [False, False, True, False, True])
        self.assertEqual([g["hit"] for g in got], [0, 0, 3, 0, 2])
        # The bare cache sees the same prefix every time, whatever the marker.
        self.assertEqual([g["bare"] for g in got], [0, 2, 2, 2, 2])

    def test_a_shared_first_message_is_a_hit_and_a_later_one_alone_is_not(self):
        self.send(scoped(None, ("system", "fixed"), ("user", "one")))
        self.send(scoped(None, ("system", "fixed"), ("user", "two")))
        self.send(scoped(None, ("system", "other"), ("user", "two")))
        got = self.m.received()
        self.assertEqual([(g["cached"], g["hit"]) for g in got], [(False, 0), (True, 1), (False, 0)])

    def test_a_hit_names_the_request_that_first_stored_each_block(self):
        self.send(scoped(None, ("system", "fixed"), ("user", "one")))
        self.send(scoped(None, ("system", "fixed"), ("user", "two")))
        self.send(scoped(None, ("system", "fixed"), ("user", "two"), ("user", "three")))
        self.send(scoped(None, ("system", "fixed"), ("user", "two"), ("user", "three")))
        got = self.m.received()
        self.assertEqual([g["owners"] for g in got], [[], [1], [1, 2], [1, 2, 3]])

    def test_the_salt_keeps_entries_apart(self):
        for salt in ("s1", "s2", "s1"):
            self.send(scoped(None, *PREFIX, cache_salt=salt))
        self.assertEqual([g["cached"] for g in self.m.received()], [False, False, True])

    def test_no_reuse_is_neither_looked_up_nor_held(self):
        self.send(scoped(None, *PREFIX, cache_prompt=False))
        self.send(scoped(None, *PREFIX))
        self.send(scoped(None, *PREFIX, cache_prompt=False))
        self.assertEqual([g["cached"] for g in self.m.received()], [False, False, False])

    def test_a_light_record_keeps_the_first_messages_and_their_count(self):
        body = scoped("aaaa", *PREFIX, ("assistant", "x"), ("tool", "y"), user="att-1",
                      cache_salt="s")
        self.send(body)
        g = self.m.received()[0]
        self.assertNotIn("raw", g)
        self.assertNotIn("log", g)
        self.assertEqual(g["body"]["messages"], body["messages"][:3])
        self.assertEqual(g["body"]["messageCount"], 5)
        self.assertEqual((g["body"]["user"], g["body"]["cache_salt"]), ("att-1", "s"))

    def test_a_summary_behind_the_marker_is_a_summary(self):
        self.send(scoped("aaaa", ("system", "drome: summarise the steps below"),
                         ("assistant", "x")))
        self.send(joined("aaaa", ("system", "drome: summarise the steps below"),
                         ("assistant", "x")))
        self.assertEqual([g["summary"] for g in self.m.received()], [True, True])

    def test_a_summary_behind_the_marker_and_the_model_line_is_a_summary(self):
        """Area 1.7: the Model line comes after the marker, a blank line between, and before the
        summary's own text; a step request with the line alone is no summary."""
        line = "drome: you are tm, served as openai/gpt-oss-20b"
        self.send(joined("aaaa", ("system", f"{line}\n\ndrome: summarise the steps below"),
                         ("assistant", "x")))
        self.send(scoped(None, ("system", f"{line}\n\ndrome: summarise the steps below"),
                         ("assistant", "x")))
        self.send(joined("aaaa", ("system", f"{line}\n\nInstructions."), ("user", "task")))
        self.send(joined("aaaa", ("system", line), ("user", "task")))
        self.assertEqual([g["summary"] for g in self.m.received()], [True, True, False, False])
        self.assertEqual(tm.unnamed([{"role": "system", "content": f"{line}\n\nrest"}]),
                         [{"role": "system", "content": "rest"}])
        self.assertEqual(tm.unnamed([{"role": "system", "content": line}, {"role": "user"}]),
                         [{"role": "user"}])

    def test_a_summary_behind_the_alias_line_is_a_summary(self):
        """Fixes-5 (issue #148): the Model line is "drome: your drome alias is <name>", in the same
        place; read as area 1.7's first line was."""
        line = "drome: your drome alias is tm"
        self.send(joined("aaaa", ("system", f"{line}\n\ndrome: summarise the steps below"),
                         ("assistant", "x")))
        self.send(scoped(None, ("system", f"{line}\n\ndrome: summarise the steps below"),
                         ("assistant", "x")))
        self.send(joined("aaaa", ("system", f"{line}\n\nInstructions."), ("user", "task")))
        self.assertEqual([g["summary"] for g in self.m.received()], [True, True, False])
        self.assertEqual(tm.unnamed([{"role": "system", "content": f"{line}\n\nrest"}]),
                         [{"role": "system", "content": "rest"}])

    def test_the_marker_as_the_first_line_of_the_one_system_message(self):
        """Issue #111: the marker is the first line of the one system message; the bare cache
        sees the same prefix as with the marker a message of its own, or none."""
        for body in (joined("aaaa", *PREFIX), joined("bbbb", *PREFIX), joined("aaaa", *PREFIX),
                     scoped("cccc", *PREFIX), scoped(None, *PREFIX)):
            self.send(body)
        got = self.m.received()
        self.assertEqual([g["cached"] for g in got], [False, False, True, False, False])
        self.assertEqual([g["bare"] for g in got], [0, 2, 2, 2, 2])
        msgs = joined("aaaa", *PREFIX)["messages"]
        self.assertEqual(tm.scope_of(msgs[0]), "aaaa")
        self.assertEqual(tm.unmarked(msgs), [dict(m) for m in scoped(None, *PREFIX)["messages"]])
        self.assertEqual(tm.unmarked(scoped("aaaa", *PREFIX)["messages"]),
                         scoped(None, *PREFIX)["messages"])
        self.assertIsNone(tm.scope_of(msgs[1]))

    def test_saturated_each_request_records_the_load_it_met(self):
        self.send(scoped(None, *PREFIX))  # tg learns its port from a request or a control
        self.m.control("saturate", {"workers": 4, "pace": 0.02})
        deadline = time.time() + 10
        while self.m.control("load")["served"] < 20 and time.time() < deadline:
            time.sleep(0.05)
        for _ in range(5):
            self.send(scoped("bbbb", *PREFIX))
        load = self.m.control("load")
        self.m.control("unsaturate")
        got = self.m.received()
        self.assertEqual(len(got), 6, "tg's own requests are recorded nowhere")
        self.assertNotIn("load", got[0])
        self.assertTrue(all(g["load"] >= 1 for g in got[1:]), [g.get("load") for g in got])
        self.assertGreaterEqual(load["served"], 20)
        self.assertEqual(load["workers"], 4)
        self.assertEqual([g["cached"] for g in got[1:]], [False] + [True] * 4)
        # tg's own requests store nothing a recorded one hits: their salt is new every time.
        self.assertEqual([set(g["owners"]) for g in got[2:]], [{2}] * 4)


class ModelFaultsTest(unittest.TestCase):
    """Area 1.5: a request that meets a fault, a script that cycles, and a reported usage."""

    def setUp(self):
        self.fake = fake_client_dir()
        with WithEnv(PYTHONPATH=self.fake):
            self.m = control.model()
        self.m.control("configure", {"socket": "/sock", "job": "job-1"})

    def tearDown(self):
        self.m.control("release")
        self.m.stop()
        shutil.rmtree(self.fake, ignore_errors=True)

    def status(self, body=None, timeout=30):
        """The status of a chat request, or the exception a connection closed with no answer
        raises, and the body."""
        c = http.client.HTTPConnection("127.0.0.1", self.m.port, timeout=timeout)
        try:
            c.request("POST", "/v1/chat/completions", json.dumps(body or request(0)).encode(),
                      {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read()
        except (http.client.HTTPException, OSError) as e:
            return type(e).__name__, b""
        finally:
            c.close()

    def test_a_dropped_request_gets_no_byte_and_is_no_step(self):
        self.m.control("script", {"by": "request", "final": "end", "steps": [
            {"call": {"name": "probe-reads", "arguments": {"q": 1}}}]})
        self.m.control("fault", {"fault": "drop", "requests": [1]})
        got, _ = self.status()
        self.assertIn(got, ("RemoteDisconnected", "ConnectionResetError", "BadStatusLine"))
        c, r, frames, raw = sse(self.m.port, request(0))
        c.close()
        self.assertEqual(frames[-1], b"[DONE]")
        rec = self.m.received()
        self.assertEqual([(g.get("fault"), g.get("step")) for g in rec], [("drop", None), (None, 0)])

    def test_rate_limited(self):
        self.m.control("fault", {"fault": "429", "requests": [1]})
        got, body = self.status()
        self.assertEqual(got, 429)
        self.assertEqual(json.loads(body)["error"]["code"], "rate_limit_exceeded")
        self.assertEqual(self.status()[0], 200)

    def test_a_server_status_with_its_message(self):
        self.m.control("fault", {"fault": "500", "requests": [1]})
        self.m.control("fault", {"fault": "404", "requests": [2]})
        got = [self.status() for _ in range(3)]
        self.assertEqual([g[0] for g in got], [500, 404, 200])
        for status, body in got[:2]:
            error = json.loads(body)["error"]
            self.assertEqual(error["code"], status)
            self.assertTrue(error["message"])
        self.assertEqual([g.get("fault") for g in self.m.received()], ["500", "404", None])

    def test_a_timeout_sends_nothing(self):
        self.m.control("fault", {"fault": "timeout", "requests": [1]})
        got, _ = self.status(timeout=2)
        self.assertIn(got, ("TimeoutError", "timeout"))
        self.assertEqual(self.m.received()[0]["fault"], "timeout")

    def test_every_request(self):
        self.m.control("fault", {"fault": "drop", "every": True})
        for _ in range(3):
            self.assertNotEqual(self.status()[0], 200)
        self.assertEqual(self.m.count(), 3)

    def test_a_script_that_cycles(self):
        self.m.control("script", {"cycle": True, "steps": [
            {"call": {"name": "probe-reads", "arguments": {"q": 1}}},
            {"call": {"name": "probe-reads", "arguments": {"q": 2}}}]})
        got = []
        for k in range(5):
            c, r, frames, raw = sse(self.m.port, request(k))
            c.close()
            got.append(calls_in(frames)[0]["arguments"]["q"])
        self.assertEqual(got, [1, 2, 1, 2, 1])

    def test_usage_is_reported_last(self):
        self.m.control("usage", {"prompt_tokens": 100, "completion_tokens": 0})
        c, r, frames, raw = sse(self.m.port, request(0))
        c.close()
        chunks = [json.loads(f) for f in frames[:-1]]
        self.assertEqual(chunks[-1]["choices"], [])
        self.assertEqual(chunks[-1]["usage"], {"prompt_tokens": 100, "completion_tokens": 0,
                                               "total_tokens": 100})
        self.assertEqual(chunks[-2]["choices"][0]["finish_reason"], "stop")
        self.assertEqual(raw, tm.stream_bytes(chunks))


class ModelListingTest(unittest.TestCase):
    """Area 5.10: GET /models answers the ids, status or body set, and records each request's
    Authorization apart from the chat requests."""

    def setUp(self):
        self.m = control.model()

    def tearDown(self):
        self.m.stop()

    def get(self, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.m.port, timeout=10)
        c.request("GET", "/v1/models", headers=headers or {})
        r = c.getresponse()
        body = json.loads(r.read())
        c.close()
        return r.status, body

    def test_unset_lists_tm(self):
        self.assertEqual(self.get(), (200, {"object": "list", "data": [{"id": "tm", "object": "model"}]}))
        got = self.m.control("listings")["listings"]
        self.assertEqual([(e["n"], e["authorization"], e["status"]) for e in got], [(1, None, 200)])
        self.assertEqual(self.m.count(), 0)

    def test_ids_and_credential(self):
        self.m.control("models", {"ids": ["tm", "tm-big"]})
        status, body = self.get({"Authorization": "Bearer v-1"})
        self.assertEqual(status, 200)
        self.assertEqual([d["id"] for d in body["data"]], ["tm", "tm-big"])
        got = self.m.control("listings")["listings"]
        self.assertEqual(got[0]["authorization"], "Bearer v-1")
        self.assertEqual(got[0]["body"], body)

    def test_every_header_is_recorded(self):
        """Area 5.15: each header of each request, in order, a repeated one each time."""
        c = http.client.HTTPConnection("127.0.0.1", self.m.port, timeout=10)
        c.putrequest("GET", "/v1/models")
        c.putheader("anthropic-version", "2023-06-01")
        c.putheader("X-Twice", "a")
        c.putheader("X-Twice", "b")
        c.endheaders()
        c.getresponse().read()
        c.close()
        self.get()
        first, second = self.m.control("listings")["listings"]
        self.assertIn(["anthropic-version", "2023-06-01"], first["headers"])
        self.assertEqual([v for k, v in first["headers"] if k == "X-Twice"], ["a", "b"])
        self.assertEqual([k for k, _ in second["headers"] if k.lower() == "anthropic-version"], [])

    def test_status_and_body(self):
        self.m.control("models", {"status": 401})
        status, body = self.get()
        self.assertEqual(status, 401)
        self.assertIn("error", body)
        self.m.control("models", {"body": {"object": "list"}})
        self.assertEqual(self.get(), (200, {"object": "list"}))
        self.m.control("reset")
        self.assertEqual(self.m.control("listings")["listings"], [])
        self.assertEqual(self.get()[1]["data"][0]["id"], "tm")


class ModelSlowAndTLSTest(unittest.TestCase):
    """Issues #128 and #129: a stream sent one chunk every s seconds, which sees its client close
    it, and the same model behind TLS, which records its handshakes."""

    def setUp(self):
        self.fake = fake_client_dir()
        with WithEnv(PYTHONPATH=self.fake):
            self.m = control.model()
        self.m.control("configure", {"socket": "/sock", "job": "job-1"})
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        self.m.control("release")
        self.m.stop()
        shutil.rmtree(self.fake, ignore_errors=True)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def wait_entry(self, ok, timeout=5.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            got = self.m.received()
            if got and ok(got[-1]):
                return got[-1]
            time.sleep(0.05)
        return self.m.received()[-1] if self.m.received() else None

    def test_a_slow_stream_waits_between_chunks_and_completes(self):
        self.m.control("slow", {"seconds": 0.3})
        started = time.time()
        _, _, frames, _ = sse(self.m.port, request(0))
        self.assertGreaterEqual(time.time() - started, 0.55)  # three chunks, two waits
        self.assertEqual(frames[-1], b"[DONE]")
        e = self.wait_entry(lambda e: e.get("completed"))
        self.assertTrue(e["completed"])
        self.assertFalse(e.get("closed"))

    def test_a_slow_stream_sees_its_client_close_it(self):
        self.m.control("slow", {"seconds": 10})
        import socket
        body = json.dumps(request(0)).encode()
        s = socket.create_connection(("127.0.0.1", self.m.port), timeout=30)
        s.sendall(b"POST /v1/chat/completions HTTP/1.1\r\nHost: tm\r\nContent-Type: application/json\r\n"
                  + f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
        got = b""
        while b"data: " not in got:
            got += s.recv(4096)
        self.assertNotIn(b"[DONE]", got)
        closed = time.time()
        s.close()
        e = self.wait_entry(lambda e: e.get("closed"))
        self.assertTrue(e and e.get("closed"), e)
        self.assertFalse(e.get("completed"))
        self.assertEqual(e["sent"], 1)
        self.assertLess(e["closedAt"] - closed, 2.0)

    def tls_post(self, port, ca):
        import ssl
        ctx = ssl.create_default_context(cafile=str(ca))
        c = http.client.HTTPSConnection("localhost", port, context=ctx, timeout=30)
        c.request("POST", "/v1/chat/completions", json.dumps(request(0)).encode(),
                  {"Content-Type": "application/json"})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, body

    @unittest.skipUnless(shutil.which("openssl"), "no openssl to make a test certificate")
    def test_behind_tls_a_client_trusting_the_authority_is_answered(self):
        from support import tls
        cert, key = tls.signed(self.tmp)
        port = self.m.control("tls", {"cert": str(cert), "key": str(key)})["port"]
        self.assertNotEqual(port, self.m.port)
        self.assertEqual(self.m.control("tls", {"cert": str(cert), "key": str(key)})["port"], port)
        status, body = self.tls_post(port, self.tmp / "ca.pem")
        self.assertEqual(status, 200)
        self.assertIn(b"data: [DONE]", body)
        shakes = self.m.control("handshakes")["handshakes"]
        self.assertEqual([h["ok"] for h in shakes], [True])
        self.assertEqual(self.m.count(), 1)

    @unittest.skipUnless(shutil.which("openssl"), "no openssl to make a test certificate")
    def test_behind_tls_a_self_signed_certificate_is_refused_and_the_handshake_recorded(self):
        import ssl
        from support import tls
        cert, key = tls.self_signed(self.tmp)
        port = self.m.control("tls", {"cert": str(cert), "key": str(key)})["port"]
        with self.assertRaises(ssl.SSLCertVerificationError):
            self.tls_post(port, self.tmp / "ca.pem")
        deadline = time.time() + 5
        while time.time() < deadline and not self.m.control("handshakes")["handshakes"]:
            time.sleep(0.05)
        shakes = self.m.control("handshakes")["handshakes"]
        self.assertEqual([h["ok"] for h in shakes], [False])
        self.assertTrue(shakes[0]["error"])
        self.assertEqual(self.m.count(), 0)


class ListenerTest(unittest.TestCase):
    def test_counts_what_it_accepts(self):
        L = network.Listener("127.0.0.1")
        try:
            self.assertTrue(network.reachable(L.host, L.port))
            deadline = time.time() + 5
            while not L.accepted and time.time() < deadline:
                time.sleep(0.05)
            self.assertEqual(len(L.accepted), 1)
        finally:
            L.stop()
        self.assertFalse(network.reachable(L.host, L.port, timeout=1))

    def test_check_returns_once_its_own_connection_is_counted(self):
        # A count taken after check() includes the check's connection, so it is never taken
        # later for a connection that arrived from elsewhere (BS-30).
        for _ in range(50):
            L = network.Listener("127.0.0.1")
            try:
                self.assertTrue(L.check())
                self.assertEqual(len(L.accepted), 1)
            finally:
                L.stop()
        self.assertFalse(L.check(timeout=1))


class ImageArchiveTest(unittest.TestCase):
    def test_a_named_archive_of_one_layer(self):
        import io
        import tarfile
        entries = [("bin", "dir", None, 0o755), ("bin/unit", "file", b"\x7fELF", 0o755),
                   ("bin/sh", "link", "busybox", 0o777), ("marker", "file", b"M-1", 0o644)]
        a1, d1 = images.oci_archive("sandbox:1", entries, ["/bin/sh"])
        a2, d2 = images.oci_archive("sandbox:1", entries, ["/bin/sh"])
        self.assertEqual((a1, d1), (a2, d2), "the same inputs make the same bytes")
        files = {m.name: m for m in tarfile.open(fileobj=io.BytesIO(a1)).getmembers()}
        t = tarfile.open(fileobj=io.BytesIO(a1))
        index = json.loads(t.extractfile(files["index.json"]).read())
        self.assertEqual(index["manifests"][0]["annotations"]["io.containerd.image.name"], "sandbox:1")
        self.assertEqual(index["manifests"][0]["digest"], d1)


@unittest.skipUnless(sys.platform == "linux" and shutil.which("cc"), "needs Linux and a C compiler")
class UnitTest(unittest.TestCase):
    """`unit` compiled, and run against a stand-in for an attempt's socket."""

    @classmethod
    def setUpClass(cls):
        cls.unit = str(images.compile_unit())

    def run_unit(self, *args, env=None, stdin=None):
        return subprocess.run([self.unit, *args], capture_output=True, text=True, timeout=60,
                              env={**os.environ, **(env or {})}, input=stdin)

    def test_a_tool_call_over_a_unix_socket_with_the_token(self):
        import socket as so
        import threading
        d = tempfile.mkdtemp(prefix="unit-")
        self.addCleanup(shutil.rmtree, d, True)
        sock, token = os.path.join(d, "drome.sock"), os.path.join(d, "token")
        with open(token, "w") as f:
            f.write("t0k\n")
        server = so.socket(so.AF_UNIX, so.SOCK_STREAM)
        server.bind(sock)
        server.listen(1)
        seen = {}

        def serve():
            conn, _ = server.accept()
            data = b""
            while b"\r\n\r\n" not in data:
                data += conn.recv(65536)
            head, _, body = data.partition(b"\r\n\r\n")
            n = int([l for l in head.split(b"\r\n") if l.lower().startswith(b"content-length")][0].split(b":")[1])
            while len(body) < n:
                body += conn.recv(65536)
            seen["head"], seen["body"] = head.decode(), json.loads(body)
            conn.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n"
                         b"5\r\n{\"a\":\r\n2\r\n1}\r\n0\r\n\r\n")
            conn.close()
        t = threading.Thread(target=serve)
        t.start()
        out = self.run_unit("call", "probe-reads", "report=x y", 'q="1"',
                            env={"UNIT_SOCKET": sock, "UNIT_TOKEN": token})
        t.join(10)
        server.close()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout, 'HTTP/1.1 200 OK\n\n{"a":1}\n')
        self.assertIn("Authorization: Bearer t0k", seen["head"])
        self.assertTrue(seen["head"].startswith("POST /v1/tool/call HTTP/1.1"))
        args = seen["body"]["arguments"]
        self.assertEqual((seen["body"]["tool"], args["report"], args["q"]), ("probe-reads", "x y", '"1"'))
        self.assertEqual(len(args["nonce"]), 16)

    def test_a_body_read_from_stdin(self):
        """A body of "-" is read from stdin whole, however long: 1 MiB here, beyond what a
        command line holds."""
        import socket as so
        import threading
        d = tempfile.mkdtemp(prefix="unit-")
        self.addCleanup(shutil.rmtree, d, True)
        sock = os.path.join(d, "drome.sock")
        server = so.socket(so.AF_UNIX, so.SOCK_STREAM)
        server.bind(sock)
        server.listen(1)
        seen = {}

        def serve():
            conn, _ = server.accept()
            data = b""
            while b"\r\n\r\n" not in data:
                data += conn.recv(65536)
            head, _, body = data.partition(b"\r\n\r\n")
            n = int([l for l in head.split(b"\r\n") if l.lower().startswith(b"content-length")][0].split(b":")[1])
            while len(body) < n:
                body += conn.recv(65536)
            seen["head"], seen["body"] = head.decode(), body
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}")
            conn.close()
        t = threading.Thread(target=serve)
        t.start()
        body = '"' + "x" * (1048576 - 2) + '"'
        out = self.run_unit("POST", "/v1/output", "-", stdin=body,
                            env={"UNIT_SOCKET": sock, "UNIT_TOKEN": os.path.join(d, "none")})
        t.join(10)
        server.close()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout, "HTTP/1.1 200 OK\n\n{}\n")
        self.assertTrue(seen["head"].startswith("POST /v1/output HTTP/1.1"))
        self.assertEqual(seen["body"], body.encode())

    def relay_against(self, body, chunked, size=None, mode="relay"):
        """`unit relay` against a stand-in socket serving `body` as the artifact, plainly or in
        chunks: what unit printed, and the head and body the output's POST carried."""
        import hashlib
        import socket as so
        import threading
        d = tempfile.mkdtemp(prefix="unit-relay-")
        self.addCleanup(shutil.rmtree, d, True)
        sock = os.path.join(d, "drome.sock")
        server = so.socket(so.AF_UNIX, so.SOCK_STREAM)
        server.bind(sock)
        server.listen(2)
        seen = {}

        def head_of(conn):
            data = b""
            while b"\r\n\r\n" not in data:
                got = conn.recv(65536)
                if not got:
                    break
                data += got
            return data.partition(b"\r\n\r\n")

        def serve():
            # Each connection on its own thread, as drome serves them: relay holds both at once.
            threads = []
            for _ in range(2 if mode == "relay" else 1):
                conn, _ = server.accept()
                threads.append(threading.Thread(target=one, args=(conn,)))
                threads[-1].start()
            for x in threads:
                x.join(30)

        def one(conn):
            head, _, rest = head_of(conn)
            if head.startswith(b"GET"):
                seen["get"] = head.decode()
                if chunked:
                    parts = [body[i:i + 70000] for i in range(0, len(body), 70000)]
                    out = b"".join(b"%x\r\n" % len(p) + p + b"\r\n" for p in parts) + b"0\r\n\r\n"
                    conn.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n" + out)
                else:
                    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
                conn.close()
            else:
                n = int([l for l in head.split(b"\r\n")
                         if l.lower().startswith(b"content-length")][0].split(b":")[1])
                while len(rest) < n:
                    got = conn.recv(1 << 20)
                    if not got:
                        break
                    rest += got
                seen["post"], seen["body"] = head.decode(), rest
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}")
                conn.close()

        t = threading.Thread(target=serve)
        t.start()
        digest = hashlib.sha256(body).hexdigest()
        out = self.run_unit(mode, digest, str(len(body) if size is None else size),
                            env={"UNIT_SOCKET": sock, "UNIT_TOKEN": os.path.join(d, "none")})
        t.join(10)
        server.close()
        return out, seen, digest

    def test_relay_streams_an_artifact_into_the_output_and_hashes_it(self):
        body = os.urandom(3 * 1048576 + 17)
        for chunked in (False, True):
            with self.subTest(chunked=chunked):
                out, seen, digest = self.relay_against(body, chunked)
                self.assertEqual(out.returncode, 0, out.stderr)
                first = out.stdout.splitlines()[0]
                self.assertEqual(first, f"sha256={digest} bytes={len(body)} get=200 post=200")
                self.assertTrue(seen["get"].startswith(f"GET /v1/artifacts/{digest} HTTP/1.1"))
                self.assertTrue(seen["post"].startswith("POST /v1/output HTTP/1.1"))
                self.assertIn(f"Content-Length: {len(body)}", seen["post"])
                self.assertEqual(seen["body"], body)

    def test_hash_reads_an_artifact_and_posts_nothing(self):
        body = os.urandom(3 * 1048576 + 17)
        for chunked in (False, True):
            with self.subTest(chunked=chunked):
                out, seen, digest = self.relay_against(body, chunked, mode="hash")
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertEqual(out.stdout.splitlines()[0],
                                 f"sha256={digest} bytes={len(body)} get=200")
                self.assertTrue(seen["get"].startswith(f"GET /v1/artifacts/{digest} HTTP/1.1"))
                self.assertNotIn("post", seen)

    def test_relay_of_a_body_shorter_than_its_size_posts_no_whole_output(self):
        body = os.urandom(1000)
        out, seen, _ = self.relay_against(body, False, size=2000)
        self.assertEqual(out.returncode, 4, out.stdout)
        self.assertIn("bytes=1000", out.stdout)
        self.assertNotEqual(len(seen.get("body") or b""), 2000)

    def emit_against(self, body, size=None):
        """`unit emit` given `body` on its stdin, against a stand-in socket: its status, what it
        printed, and the head and body the output's POST carried."""
        import socket as so
        import threading
        d = tempfile.mkdtemp(prefix="unit-emit-")
        self.addCleanup(shutil.rmtree, d, True)
        sock = os.path.join(d, "drome.sock")
        server = so.socket(so.AF_UNIX, so.SOCK_STREAM)
        server.bind(sock)
        server.listen(1)
        seen = {}

        def serve():
            conn, _ = server.accept()
            data = b""
            while b"\r\n\r\n" not in data:
                got = conn.recv(65536)
                if not got:
                    break
                data += got
            head, _, rest = data.partition(b"\r\n\r\n")
            n = int([l for l in head.split(b"\r\n")
                     if l.lower().startswith(b"content-length")][0].split(b":")[1])
            while len(rest) < n:
                got = conn.recv(1 << 20)
                if not got:
                    break
                rest += got
            seen["post"], seen["body"] = head.decode(), rest
            if len(rest) == n:
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}")
            conn.close()

        t = threading.Thread(target=serve)
        t.start()
        out = subprocess.run([self.unit, "emit", str(len(body) if size is None else size)],
                             input=body, capture_output=True, timeout=60,
                             env={**os.environ, "UNIT_SOCKET": sock,
                                  "UNIT_TOKEN": os.path.join(d, "none")})
        t.join(10)
        server.close()
        return out.returncode, out.stdout.decode(), seen

    def test_emit_streams_its_stdin_into_the_output_and_hashes_it(self):
        """Any bytes, NUL among them, which a body on the command line or read whole cannot hold."""
        import hashlib
        body = b"\0" + os.urandom(3 * 1048576 + 17) + b"\0"
        status, printed, seen = self.emit_against(body)
        self.assertEqual(status, 0, printed)
        self.assertEqual(printed.splitlines()[0],
                         f"sha256={hashlib.sha256(body).hexdigest()} bytes={len(body)} post=200")
        self.assertTrue(seen["post"].startswith("POST /v1/output HTTP/1.1"))
        self.assertIn(f"Content-Length: {len(body)}", seen["post"])
        self.assertEqual(seen["body"], body)

    def test_emit_of_a_stdin_shorter_than_its_size_posts_no_whole_output(self):
        status, printed, seen = self.emit_against(os.urandom(1000), size=2000)
        self.assertEqual(status, 4, printed)
        self.assertIn("bytes=1000 post=none", printed)
        self.assertNotEqual(len(seen.get("body") or b""), 2000)

    def test_emit_stops_at_its_size_whatever_more_its_stdin_holds(self):
        body = os.urandom(5000)
        status, printed, seen = self.emit_against(body, size=3000)
        self.assertEqual(status, 0, printed)
        self.assertEqual(seen["body"], body[:3000])

    def test_no_socket_is_a_failure_not_an_answer(self):
        out = self.run_unit("GET", "/v1/attempt", env={"UNIT_SOCKET": "/nonexistent/sock"})
        self.assertEqual(out.returncode, 3)
        self.assertTrue(out.stdout.startswith("failed "))

    def test_connect(self):
        L = network.Listener("127.0.0.1")
        try:
            self.assertEqual(self.run_unit("connect", "127.0.0.1", str(L.port)).stdout, "connected\n")
        finally:
            L.stop()
        self.assertTrue(self.run_unit("connect", "127.0.0.1", str(L.port)).stdout.startswith("failed E"))

    def test_search_finds_the_value_and_its_encodings_only_where_they_are(self):
        import base64
        from support import programs
        value = "Sx" + uuid.uuid4().hex * 2
        d = tempfile.mkdtemp(prefix="unit-search-", dir="/tmp")
        self.addCleanup(shutil.rmtree, d, True)
        for i, form in enumerate([value, base64.b64encode(value.encode()).decode(),
                                  value.encode().hex()]):
            with open(os.path.join(d, f"f{i}"), "w") as f:
                f.write(f"...{form}...")
        out = self.run_unit("search", programs.obfuscate(value), env={"UNIT_ROOT": d})
        self.assertIn("found=3 files=3 ", out.stdout)
        self.assertNotIn(value, programs.obfuscate(value))
        out = self.run_unit("search", programs.obfuscate(value), env={"UNIT_ROOT": d, "LEAK": value})
        self.assertIn("found=5 ", out.stdout)  # its own environment and /proc/self/environ

    def test_run_script(self):
        out = self.run_unit("run-script", stdin=json.dumps({"script": "echo \"a\\tb\"; echo $((1+1))"}))
        self.assertEqual(out.stdout, "a\tb\n2\n")


@unittest.skipUnless(hasattr(__import__("socket"), "AF_UNIX"), "needs Unix sockets")
class TapTest(unittest.TestCase):
    """tap passes every byte through and records the exchanges that went by."""

    class Unix(http.client.HTTPConnection):
        def __init__(self, path):
            super().__init__("drome")
            self.path = path

        def connect(self):
            import socket
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.connect(self.path)

    def setUp(self):
        import socket
        import threading
        self.dir = tempfile.mkdtemp(prefix="tap-", dir="/tmp")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.upstream = os.path.join(self.dir, "up.sock")
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(self.upstream)
        self.server.listen(4)
        self.addCleanup(self.server.close)
        self.chunked = False
        threading.Thread(target=self.serve, daemon=True).start()
        self.tap = tap.Tap(self.upstream, os.path.join(self.dir, "tap.sock"))
        self.addCleanup(self.tap.stop)

    def serve(self):
        """An upstream that answers each request with its body reversed, with a length or in
        chunks."""
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            data = b""
            try:
                while True:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    data += chunk
                    while b"\r\n\r\n" in data:
                        head, _, rest = data.partition(b"\r\n\r\n")
                        n = int([x for x in head.decode().split("\r\n")
                                 if x.lower().startswith("content-length")][0].split(":")[1])
                        if len(rest) < n:
                            break
                        data = rest[n:]
                        body = rest[:n][::-1]
                        if self.chunked:
                            conn.sendall(b"HTTP/1.1 422 X\r\nTransfer-Encoding: chunked\r\n\r\n"
                                         + f"{len(body):x}\r\n".encode() + body + b"\r\n0\r\n\r\n")
                        else:
                            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n"
                                         % len(body) + body)
            except OSError:
                pass
            finally:
                conn.close()

    def ask(self, method, path, body):
        c = self.Unix(self.tap.path)
        c.request(method, path, body=body, headers={"Content-Type": "application/json"})
        r = c.getresponse()
        got = r.status, r.read()
        c.close()
        return got

    def test_bytes_pass_through_and_the_exchange_is_recorded(self):
        self.assertEqual(self.ask("POST", "/v0/apply", b"abc"), (200, b"cba"))
        got = self.tap.exchanges()
        self.assertEqual([(e["method"], e["path"], e["request"], e["status"], e["response"])
                          for e in got], [("POST", "/v0/apply", b"abc", 200, b"cba")])

    def test_several_exchanges_come_in_order_and_a_chunked_answer_is_read(self):
        self.ask("POST", "/v0/apply", b"one")
        self.chunked = True
        self.assertEqual(self.ask("POST", "/v0/apply", b"two"), (422, b"owt"))
        got = self.tap.exchanges()
        self.assertEqual([(e["request"], e["status"], e["response"]) for e in got],
                         [(b"one", 200, b"eno"), (b"two", 422, b"owt")])

    def test_nothing_is_recorded_before_a_request(self):
        self.assertEqual(self.tap.exchanges(), [])


class ProbeUnanswerTest(unittest.TestCase):
    """`unanswer`, which a test lets a held program go by (area 5.2): the answers declared with
    exactly that match are forgotten, and what is declared after answers instead."""

    def setUp(self):
        self.fake = fake_client_dir()
        with WithEnv(PYTHONPATH=self.fake):
            self.p = control.probe("probe-gate")

    def tearDown(self):
        self.p.stop()
        shutil.rmtree(self.fake, ignore_errors=True)

    def ask(self, node):
        r, m = rpc(self.p.port, "tools/call", {"name": "probe-gate", "arguments": {"node": node}})
        return m["result"]["content"][0]["text"]

    def test_the_answer_is_replaced_for_its_own_match_only(self):
        self.p.control("answer", {"match": {"node": "n1"}, "then": "wait"})
        self.p.control("answer", {"match": {"node": "n2"}, "results": ["fail", "fail"], "then": "go"})
        self.assertEqual([self.ask("n1"), self.ask("n2"), self.ask("n1")], ["wait", "fail", "wait"])
        self.p.control("unanswer", {"match": {"node": "n1"}})
        self.p.control("answer", {"match": {"node": "n1"}, "then": "go"})
        self.assertEqual([self.ask("n1"), self.ask("n2"), self.ask("n2")], ["go", "fail", "go"])
        self.p.control("unanswer", {"match": {"node": "n3"}})  # nothing to forget
        self.assertEqual(self.ask("n1"), "go")


def tiny_image(root, marker="m"):
    return registry.publish(root, [("marker", "file", marker.encode(), 0o644)], ["/bin/sh"], "amd64")


def sha256(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


class RegistryTest(unittest.TestCase):
    """The registry of area 5.2 on its own: what a client reads of an image, by tag and by digest,
    and what it records."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="registry-")
        self.digest = tiny_image(self.tmp)
        self.r = control.Running("registry.py", "--root", self.tmp, "--repo", "drome-test/program",
                                 "--tag", "t1")

    def tearDown(self):
        self.r.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def get(self, path, method="GET"):
        c = http.client.HTTPConnection("127.0.0.1", self.r.port, timeout=30)
        c.request(method, path)
        r = c.getresponse()
        got = r.status, dict(r.getheaders()), r.read()
        c.close()
        return got

    def test_the_api_is_announced(self):
        status, headers, _ = self.get("/v2/")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Docker-Distribution-API-Version"], "registry/2.0")

    def test_the_manifest_by_tag_and_by_digest_and_its_blobs(self):
        status, headers, body = self.get("/v2/drome-test/program/manifests/t1")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Docker-Content-Digest"], self.digest)
        self.assertEqual(sha256(body), self.digest)
        self.assertEqual(self.get(f"/v2/drome-test/program/manifests/{self.digest}")[2], body)
        manifest = json.loads(body)
        for desc in [manifest["config"], *manifest["layers"]]:
            status, _, blob = self.get(f"/v2/drome-test/program/blobs/{desc['digest']}")
            self.assertEqual(status, 200)
            self.assertEqual(len(blob), desc["size"])
            self.assertEqual(sha256(blob), desc["digest"])
        self.assertEqual(self.get("/v2/drome-test/program/manifests/t1", "HEAD")[0], 200)

    def test_what_is_not_there_is_not_found(self):
        for path in ("/v2/drome-test/program/manifests/other", "/v2/elsewhere/manifests/t1",
                     "/v2/drome-test/program/blobs/sha256:" + "0" * 64):
            self.assertEqual(self.get(path)[0], 404, path)

    def test_every_request_is_recorded_and_the_served_manifests_are_listed(self):
        self.get("/v2/")
        self.get("/v2/drome-test/program/manifests/t1")
        self.get("/v2/drome-test/program/manifests/nope")
        got = self.r.received()
        self.assertEqual([(e["method"], e["path"], e["status"]) for e in got],
                         [("GET", "/v2/", 200), ("GET", "/v2/drome-test/program/manifests/t1", 200),
                          ("GET", "/v2/drome-test/program/manifests/nope", 404)])
        self.assertEqual(self.r.control("served")["manifests"], [self.digest])

    def test_the_same_image_is_the_same_bytes(self):
        other = tempfile.mkdtemp(prefix="registry-")
        self.addCleanup(shutil.rmtree, other, True)
        self.assertEqual(tiny_image(other), self.digest)
        another = tempfile.mkdtemp(prefix="registry-")
        self.addCleanup(shutil.rmtree, another, True)
        self.assertNotEqual(tiny_image(another, "another"), self.digest)


@unittest.skipUnless(sys.platform == "linux" and shutil.which("cc"), "needs Linux and a C compiler")
class ProgramRegistryTest(unittest.TestCase):
    """The registry as the steps start it: a program node's image, with a marker of its own."""

    def test_the_reference_names_the_registry_and_the_digest_is_the_manifests(self):
        try:
            tmp = tempfile.mkdtemp(prefix="registry-")
            self.addCleanup(shutil.rmtree, tmp, True)
            r = control.registry(tmp, "drome-test/program", "tag-1", "marker-1")
        except sandbox.Unavailable as e:
            self.skipTest(str(e))
        self.addCleanup(r.stop)
        self.assertEqual(r.ref, f"127.0.0.1:{r.port}/drome-test/program:tag-1")
        c = http.client.HTTPConnection("127.0.0.1", r.port, timeout=30)
        c.request("GET", "/v2/drome-test/program/manifests/tag-1")
        resp = c.getresponse()
        resp.read()
        self.assertEqual(resp.getheader("Docker-Content-Digest"), r.digest)
        c.close()


@unittest.skipUnless(shutil.which("ctr") and os.environ.get("DROME_SELFTEST_CONTAINERD") == "1"
                     and sys.platform == "linux" and shutil.which("cc"),
                     "set DROME_SELFTEST_CONTAINERD=1 where ctr reaches containerd")
class RegistryPullTest(unittest.TestCase):
    """containerd pulls what the registry serves, over plain HTTP, as it does for drome."""

    def test_containerd_pulls_the_image_and_the_registry_sees_it(self):
        tmp = tempfile.mkdtemp(prefix="registry-")
        self.addCleanup(shutil.rmtree, tmp, True)
        r = control.registry(tmp, "drome-test/program", "pull-" + uuid.uuid4().hex[:8],
                             "marker-" + uuid.uuid4().hex)
        self.addCleanup(r.stop)
        ctr = [sandbox.ctr(), "-n", sandbox.NAMESPACE]
        self.addCleanup(subprocess.run, [*ctr, "images", "rm", r.ref], capture_output=True)
        out = subprocess.run([*ctr, "images", "pull", "--plain-http", r.ref],
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(images.images().get(r.ref), r.digest)
        self.assertIn(r.digest, r.control("served")["manifests"])
        self.assertTrue(any(e["path"].startswith("/v2/drome-test/program/blobs/")
                            for e in r.received()))


@unittest.skipUnless(sys.platform == "linux" and shutil.which("cc"), "needs Linux and a C compiler")
class ConnectionCaptureTest(unittest.TestCase):
    """The capture of area 5.2 on its own: a process started under it, whose connections to an
    address are recorded as it makes them, and nothing else is."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="capture-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cap = connections.Capture(os.path.join(self.tmp, "connections.log"))

    def run_python(self, code, capture=True):
        env = dict(os.environ, **self.cap.env()) if capture else None
        out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True,
                             timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout

    def test_a_connection_is_recorded_with_its_address_and_the_call_still_works(self):
        listener = network.Listener("127.0.0.1")
        self.addCleanup(listener.stop)
        out = self.run_python("import socket; socket.create_connection(('127.0.0.1', %d)); "
                              "print('connected')" % listener.port)
        self.assertEqual(out.strip(), "connected")
        got = [e for e in self.cap.entries() if e.get("port") == listener.port]
        self.assertEqual([(e["call"], e["host"]) for e in got], [("connect", "127.0.0.1")])
        deadline = time.time() + 5
        while not listener.accepted and time.time() < deadline:
            time.sleep(0.01)
        self.assertEqual(len(listener.accepted), 1)

    def test_a_datagram_to_an_address_and_a_name_looked_up_are_recorded(self):
        code = "\n".join([
            "import socket",
            "s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)",
            "s.sendto(b'x', ('127.0.0.1', 9))",
            "try:",
            "    socket.getaddrinfo('no-such-host.invalid', 80)",
            "except OSError:",
            "    pass"])
        self.run_python(code)
        entries = self.cap.entries()
        self.assertIn(("sendto", 9), [(e["call"], e.get("port")) for e in entries])
        self.assertIn("no-such-host.invalid", [e.get("name") for e in entries])

    def test_an_address_is_no_lookup_and_a_unix_socket_is_no_connection(self):
        sock = os.path.join(self.tmp, "s.sock")
        code = "\n".join([
            "import socket",
            f"srv = socket.socket(socket.AF_UNIX); srv.bind({sock!r}); srv.listen(1)",
            f"socket.socket(socket.AF_UNIX).connect({sock!r})",
            "socket.getaddrinfo('127.0.0.1', 80)"])
        self.run_python(code)
        self.assertEqual(self.cap.entries(), [])

    def test_nothing_is_recorded_without_the_capture(self):
        self.run_python("import socket; socket.socket().close()", capture=False)
        self.assertEqual(self.cap.entries(), [])


# --- area 1.11: the fake Anthropic API and the fake claude


STUB = '''
import json, sys
tools = json.load(open(sys.argv[1]))
for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    m = msg["method"]
    if m == "initialize":
        r = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}}
    elif m == "tools/list":
        r = {"tools": [{"name": t["function"]["name"], "description": t["function"].get("description", ""),
                        "inputSchema": t["function"]["parameters"]} for t in tools]}
    else:
        r = {"isError": True, "content": [{"type": "text", "text": "not run"}]}
    print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": r}), flush=True)
'''


class Tunnel:
    """A CONNECT proxy for the test, as drome's is: it lets through `allow`, to `to`, and refuses
    any other with 403, recording each request's target and Proxy-Authorization."""

    def __init__(self, allow, to):
        import socket
        import threading
        self.allow, self.to, self.seen = allow, to, []
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(8)
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        import socket
        import threading
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            f = c.makefile("rb")
            target = f.readline().decode().split()[1]
            auth = None
            while True:
                line = f.readline()
                if line in (b"\r\n", b""):
                    break
                k, _, v = line.decode().partition(":")
                if k.lower() == "proxy-authorization":
                    auth = v.strip()
            self.seen.append((target, auth))
            if target != self.allow:
                c.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                c.close()
                continue
            up = socket.create_connection(self.to)
            c.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")

            def pipe(a, b):
                try:
                    while True:
                        d = a.recv(65536)
                        if not d:
                            break
                        b.sendall(d)
                except OSError:
                    pass
                finally:
                    for s in (a, b):
                        try:
                            s.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
            threading.Thread(target=pipe, args=(c, up), daemon=True).start()
            threading.Thread(target=pipe, args=(up, c), daemon=True).start()

    def stop(self):
        self.srv.close()


@unittest.skipIf(sys.platform == "win32", "the fake claude runs on drome's Linux host")
class FakeClaudeTest(unittest.TestCase):
    def setUp(self):
        from doubles import control, fake_claude
        self.fc = fake_claude
        self.api = control.anthropic()
        self.addCleanup(self.api.stop)
        self.tmp = Path(tempfile.mkdtemp(prefix="fake-claude-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.folder = self.tmp / "fake"
        self.bin = fake_claude.install(self.folder)
        self.config = self.tmp / "config"
        self.config.mkdir()
        self.token = f"M-L-{uuid.uuid4().hex}"
        (self.config / ".credentials.json").write_text(json.dumps(
            {"claudeAiOauth": {"accessToken": self.token}}))
        self.proxy = Tunnel("platform.claude.com:443", ("127.0.0.1", self.api.port))
        self.addCleanup(self.proxy.stop)
        for d in ("work", "home/tmp"):
            (self.tmp / d).mkdir(parents=True)

    def env(self, **extra):
        env = {"PATH": f"{self.bin}:{os.environ['PATH']}", "HOME": str(self.tmp / "home"),
               "TMPDIR": str(self.tmp / "home" / "tmp"), "CLAUDE_CONFIG_DIR": str(self.config),
               "ANTHROPIC_BASE_URL": f"{self.api.base_url}/",
               "HTTPS_PROXY": f"http://call-1@127.0.0.1:{self.proxy.port}",
               "HTTP_PROXY": f"http://call-1@127.0.0.1:{self.proxy.port}"}
        env.update(extra)
        return env

    def claude(self, *args, prompt="the task", timeout=30, **env):
        system = self.tmp / "system.txt"
        system.write_bytes("the system message ✓".encode())
        argv = ["claude", "-p", "--model", "haiku", "--tools", "", "--system-prompt-file", str(system),
                "--output-format", "stream-json", "--verbose", "--include-partial-messages", *args]
        return subprocess.run(argv, input=prompt.encode(), capture_output=True, timeout=timeout,
                              env=self.env(**env), cwd=self.tmp / "work",
                              executable=str(self.bin / "claude"))

    def lines(self, out):
        return [json.loads(x) for x in out.stdout.decode().splitlines() if x.strip()]

    def test_version(self):
        out = subprocess.run([str(self.bin / "claude"), "--version"], capture_output=True, env=self.env())
        self.assertEqual(out.stdout.decode().split()[0], "2.1.316")
        self.fc.write_script(self.folder, {"version": "2.1.400"})
        out = subprocess.run([str(self.bin / "claude"), "--version"], capture_output=True, env=self.env())
        self.assertEqual(out.stdout.decode().split()[0], "2.1.400")
        self.assertEqual([r["kind"] for r in self.fc.runs(self.folder)], ["version", "version"])

    def test_result_carries_the_model_usage_scripted(self):
        """Area 1.12: the result carries the modelUsage the script sets, and none unless set."""
        answer = {"answers": [{"blocks": [{"type": "text", "text": "ok"}]}]}
        self.api.control("answers", answer)
        out = self.claude()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn("modelUsage", self.lines(out)[-1])
        usage = {"haiku": {"inputTokens": 1, "outputTokens": 1, "contextWindow": 1000000}}
        self.fc.write_script(self.folder, {"modelUsage": usage})
        self.api.control("answers", answer)
        out = self.claude()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.lines(out)[-1]["modelUsage"], usage)

    def test_text_records_what_it_saw_and_streams_the_answer(self):
        self.api.control("answers", {"answers": [{"blocks": [{"type": "text", "text": "hello there"}],
                                                  "usage": {"input": 100, "cacheWrite": 50,
                                                            "cacheRead": 30, "output": 20}}]})
        self.fc.write_script(self.folder, {"cost": 0.0042})
        out = self.claude()
        self.assertEqual(out.returncode, 0, out.stderr)
        lines = self.lines(out)
        self.assertEqual(lines[0]["type"], "system")
        deltas = "".join(x["event"]["delta"].get("text", "") for x in lines
                         if x["type"] == "stream_event" and x["event"]["type"] == "content_block_delta")
        self.assertEqual(deltas, "hello there")
        result = lines[-1]
        self.assertEqual((result["type"], result["is_error"], result["total_cost_usd"]), ("result", False, 0.0042))
        self.assertEqual(result["usage"]["output_tokens"], 20)
        run = self.fc.runs(self.folder)[0]
        self.assertEqual(run["stdin"], "the task")
        self.assertEqual(base64.b64decode(run["systemPrompt"]).decode(), "the system message ✓")
        self.assertEqual(run["env"]["HOME"], str(self.tmp / "home"))
        self.assertEqual((run["work"], run["home"]), ([], ["tmp/"]))
        self.assertEqual(run["cwd"], str(self.tmp / "work"))
        got = self.api.received()
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["bearer"], self.token)
        self.assertEqual(got[0]["target"], "/v1/messages?beta=true")
        body = json.loads(base64.b64decode(got[0]["body"]))
        self.assertEqual(body["system"][1]["text"], "the system message ✓")
        self.assertEqual(body["messages"][0]["content"][0]["text"], "the task")
        self.assertEqual(body["max_tokens"], 32000)

    def test_two_requests_and_the_output_limit(self):
        self.fc.write_script(self.folder, {"requests": 2})
        out = self.claude(CLAUDE_CODE_MAX_OUTPUT_TOKENS="4000")
        self.assertEqual(out.returncode, 0, out.stderr)
        got = self.api.received()
        self.assertEqual([json.loads(base64.b64decode(e["body"]))["max_tokens"] for e in got], [1, 4000])

    def test_an_error_status_ends_with_an_error_result(self):
        self.api.control("every", {"status": 429, "message": "rate limited"})
        out = self.claude()
        self.assertEqual(out.returncode, 1)
        result = self.lines(out)[-1]
        self.assertEqual((result["is_error"], result["subtype"], result["api_error_status"]), (True, "success", 429))

    def test_not_logged_in_sends_nothing(self):
        self.fc.write_script(self.folder, {"notLoggedIn": True})
        out = self.claude()
        self.assertEqual(out.returncode, 1)
        self.assertIn("Not logged in", self.lines(out)[-1]["result"])
        self.assertEqual(self.api.received(), [])

    def test_connections_through_the_proxy(self):
        self.fc.write_script(self.folder, {"connect": [{"host": "platform.claude.com", "port": 443},
                                                       {"host": "example.test", "port": 443}]})
        out = self.claude()
        self.assertEqual(out.returncode, 0, out.stderr)
        run = self.fc.runs(self.folder)[0]
        codes = [(c["host"], c.get("code")) for c in run["connections"]]
        self.assertEqual(codes, [("platform.claude.com", 200), ("example.test", 403)])
        auth = "Basic " + base64.b64encode(b"call-1:").decode()
        self.assertEqual(self.proxy.seen, [("platform.claude.com:443", auth), ("example.test:443", auth)])
        self.assertIn("/v1/oauth/token", [e["target"] for e in self.api.received()])

    def test_tool_use_through_the_stub_and_the_marker(self):
        stub = self.tmp / "stub.py"
        stub.write_text(STUB)
        tools = self.tmp / "tools.json"
        params = {"type": "object", "properties": {"text": {"type": "string"}}}
        tools.write_text(json.dumps([{"type": "function", "function": {"name": "drome_post",
                                                                       "description": "post",
                                                                       "parameters": params}}]))
        config = json.dumps({"mcpServers": {"drome": {"type": "stdio", "command": sys.executable,
                                                      "args": [str(stub), str(tools)]}}})
        self.api.control("answers", {"answers": [{"blocks": [
            {"type": "tool_use", "name": "mcp__drome__drome_post", "input": {"text": "hi"}},
            {"type": "tool_use", "name": "mcp__drome__drome_wait", "input": {"seconds": 1}}]}]})
        self.fc.write_script(self.folder, {"stubCall": True, "marker": True, "afterToolUse": 1})
        out = self.claude("--mcp-config", config)
        self.assertEqual(out.returncode, 0, out.stderr)
        run = self.fc.runs(self.folder)[0]
        self.assertEqual([(t["name"], t["inputSchema"]) for t in run["stub"]["tools"]], [("drome_post", params)])
        self.assertTrue(run["stubCall"]["result"]["isError"])
        self.assertEqual(run["assistant"]["stop_reason"], "tool_use")
        self.assertEqual([b["name"] for b in run["assistant"]["content"]],
                         ["mcp__drome__drome_post", "mcp__drome__drome_wait"])
        self.assertEqual(run["assistant"]["content"][1]["input"], {"seconds": 1})
        self.assertTrue(self.fc.marker_path(self.folder, 1).exists())
        sent = json.loads(base64.b64decode(self.api.received()[0]["body"]))
        self.assertEqual([t["name"] for t in sent["tools"]], ["mcp__drome__drome_post"])

    def test_partial_then_exit_or_silence(self):
        self.fc.write_script(self.folder, {"partial": {"text": "partial", "then": "exit", "status": 1}})
        out = self.claude()
        self.assertEqual(out.returncode, 1)
        self.assertNotIn("result", [x["type"] for x in self.lines(out)])
        self.assertIn(b"partial", out.stdout)
        self.fc.write_script(self.folder, {"partial": {"text": "partial", "then": "silent", "seconds": 1}})
        start = time.monotonic()
        out = self.claude()
        self.assertGreaterEqual(time.monotonic() - start, 1)
        self.assertEqual(out.returncode, 0)
        self.assertNotIn("result", [x["type"] for x in self.lines(out)])


class AnthropicTest(unittest.TestCase):
    def setUp(self):
        from doubles import control
        self.api = control.anthropic()
        self.addCleanup(self.api.stop)

    def post(self, body, path="/v1/messages"):
        c = http.client.HTTPConnection("127.0.0.1", self.api.port, timeout=10)
        c.request("POST", path, body=json.dumps(body), headers={"Authorization": "Bearer t-1",
                                                                "content-type": "application/json"})
        r = c.getresponse()
        return r.status, r.read()

    def test_streamed_answer_with_usage_in_order(self):
        from doubles import anthropic, fake_claude
        self.api.control("answers", {"answers": [{"usage": {"input": 100, "cacheWrite": 50, "cacheRead": 30,
                                                            "output": 20}},
                                                 {"blocks": [{"type": "tool_use", "name": "x", "input": {"a": 1}}]}]})
        status, raw = self.post({"model": "haiku", "stream": True})
        self.assertEqual(status, 200)
        msg = fake_claude.assemble(fake_claude.parse_sse(raw))
        self.assertEqual(msg["content"][0]["text"], anthropic.DEFAULT_TEXT)
        self.assertEqual((msg["usage"]["input_tokens"], msg["usage"]["cache_creation_input_tokens"],
                          msg["usage"]["cache_read_input_tokens"], msg["usage"]["output_tokens"]), (100, 50, 30, 20))
        status, raw = self.post({"model": "haiku"})
        msg = json.loads(raw)
        self.assertEqual((msg["stop_reason"], msg["content"][0]["input"]), ("tool_use", {"a": 1}))
        got = self.api.received()
        self.assertEqual([e["messages"] for e in got], [1, 2])
        self.assertEqual(got[0]["bearer"], "t-1")
        self.assertIn(b"message_start", anthropic.sent_bytes(got[0]))

    def test_every_and_other_paths(self):
        self.api.control("every", {"status": 400, "message": "prompt is too long: 300000 tokens"})
        status, raw = self.post({"model": "haiku", "stream": True})
        self.assertEqual(status, 400)
        self.assertIn(b"prompt is too long", raw)
        status, raw = self.post({}, path="/v1/oauth/token")
        self.assertEqual((status, raw), (200, b"{}"))
        self.assertEqual([e["status"] for e in self.api.received()], [400, 200])


def asyncssh_or_none():
    try:
        import asyncssh as mod
    except ImportError:
        return None
    return mod


@unittest.skipIf(asyncssh_or_none() is None or os.name != "posix",
                 "asyncssh is not installed here, or this is not Linux")
class SshServerTest(unittest.TestCase):
    """Area 1.14's test ssh server, with asyncssh's own client."""

    def setUp(self):
        a = asyncssh_or_none()
        self.tmp = Path(tempfile.mkdtemp(prefix="ssh-double-"))
        self.host = a.generate_private_key("ssh-ed25519")
        self.client = a.generate_private_key("ssh-ed25519")
        self.other = a.generate_private_key("ssh-ed25519")
        self.host.write_private_key(str(self.tmp / "host.key"))
        (self.tmp / "client.pub").write_bytes(self.client.export_public_key("openssh"))
        self.s = control.ssh("h1", self.tmp / "host.key", self.tmp / "client.pub", "t", self.tmp / "root")

    def tearDown(self):
        self.s.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_ssh(self, key, command, stdin=None, user="t", timeout=None):
        import asyncio
        a = asyncssh_or_none()
        host_pub = self.host.export_public_key("openssh").decode().split()

        async def go():
            known = a.import_known_hosts(f"[127.0.0.1]:{self.s.ssh_port} {host_pub[0]} {host_pub[1]}\n")
            async with a.connect("127.0.0.1", self.s.ssh_port, username=user, client_keys=[key],
                                 known_hosts=known) as conn:
                return await conn.run(command, input=stdin, timeout=timeout, check=False)
        return asyncio.run(go())

    def events(self, kind):
        return [e for e in self.s.received() if e.get("event") == kind]

    def test_a_command_runs_with_its_input_and_everything_is_recorded(self):
        got = self.run_ssh(self.client, "cat; echo done; echo err >&2; exit 3", "hello")
        self.assertEqual((got.exit_status, got.stdout, got.stderr), (3, "hellodone\n", "err\n"))
        time.sleep(0.5)
        self.assertEqual([(e["user"], e["command"]) for e in self.events("command")],
                         [("t", "cat; echo done; echo err >&2; exit 3")])
        self.assertEqual(self.events("stdin")[0]["data"], "hello")
        self.assertEqual([e["status"] for e in self.events("exit")], [3])
        self.assertTrue(self.events("connection"))
        self.assertTrue(any(e["ok"] for e in self.events("login")))

    def test_another_key_is_refused_and_runs_nothing(self):
        a = asyncssh_or_none()
        with self.assertRaises(a.PermissionDenied):
            self.run_ssh(self.other, "id")
        self.assertFalse(self.events("command"))
        self.assertTrue(self.events("login"))
        self.assertFalse(any(e["ok"] for e in self.events("login")))

    def test_a_session_closed_before_its_command_ends_is_recorded_and_ends_it(self):
        a = asyncssh_or_none()
        start = time.time()
        with self.assertRaises(a.TimeoutError):
            self.run_ssh(self.client, "echo start; sleep 30", timeout=2)
        self.assertLess(time.time() - start, 10)
        time.sleep(1)
        closed = [e for e in self.events("closed") if e["what"] == "session"]
        self.assertTrue(closed and closed[0]["before_exit"], self.s.received())
        self.assertFalse(self.events("exit"))


@unittest.skipUnless(os.name == "posix" and (shutil.which("debugfs") or os.path.exists("/usr/sbin/debugfs"))
                     and os.environ.get("DROME_SELFTEST_VM") == "1",
                     "the VM images are made only on Linux with debugfs, and with DROME_SELFTEST_VM=1, since "
                     "it downloads the pinned OpenWrt image once")
class VmImageTest(unittest.TestCase):
    """Area 1.15's images: the stock image unchanged, and the first-boot scripts written."""

    def test_the_images_and_their_scripts(self):
        try:
            from . import vm_image as vi
        except ImportError:
            import vm_image as vi
        got = vi.ensure()
        for name in ("stock", "test", "test-key", "key"):
            self.assertTrue(got[name].exists(), name)
        self.assertEqual(got["stock"].stat().st_size, got["test"].stat().st_size)
        offset, size = vi.root_partition(got["test"])
        target = "cat /etc/uci-defaults/99-drome-test"
        with tempfile.TemporaryDirectory() as tmp:
            for which, wanted in (("test", [vi.HOSTNAME, vi.PAGE, "proto='dhcp'"]),
                                  ("test-key", [vi.HOSTNAME, "RootPasswordAuth='off'", "authorized_keys",
                                                Path(f"{got['key']}.pub").read_text().split()[1]])):
                part = Path(tmp) / f"{which}.ext4"
                vi.copy_range(got[which], part, offset, size)
                text = subprocess.run([vi.debugfs(), "-R", target, str(part)], capture_output=True, text=True).stdout
                for x in wanted:
                    self.assertIn(x, text, which)
            part = Path(tmp) / "stock.ext4"
            vi.copy_range(got["stock"], part, offset, size)
            text = subprocess.run([vi.debugfs(), "-R", target, str(part)], capture_output=True, text=True).stdout
            self.assertNotIn(vi.HOSTNAME, text)
        self.assertEqual(vi.digest(got["stock"]), vi.sha256_file(got["stock"]))


if __name__ == "__main__":
    unittest.main()
