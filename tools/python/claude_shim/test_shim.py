# SPDX-License-Identifier: Apache-2.0
"""Tests of the shim against fake_claude.py: no login, no spend.

    python -m unittest tools/python/claude_shim/test_shim.py -v
"""

import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import shim  # noqa: E402


class ShimTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.log = Path(tempfile.mkdtemp()) / "calls.jsonl"
        os.environ["FAKE_CLAUDE_LOG"] = str(cls.log)
        shim.Handler.runner = shim.Runner([sys.executable, str(HERE / "fake_claude.py")], 2, [])
        shim.Handler.models = ["sonnet", "haiku"]
        shim.Handler.token = "t0ken"
        shim.Handler.quiet = True
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), shim.Handler)
        cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.port = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def request(self, method, path, body=None, token="t0ken"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        c.request(method, path, json.dumps(body) if body is not None else None, headers)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, r.getheader("Content-Type"), data

    def chat(self, messages, **extra):
        return self.request("POST", "/v1/chat/completions", {"model": "sonnet", "messages": messages, **extra})

    def events(self, data):
        lines = [l[len("data: "):] for l in data.decode().split("\n") if l.startswith("data: ")]
        self.assertEqual(lines[-1], "[DONE]")
        return [json.loads(l) for l in lines[:-1]]

    # -- routes and auth

    def test_models_lists_the_ids(self):
        status, _, data = self.request("GET", "/v1/models")
        self.assertEqual(status, 200)
        self.assertEqual([m["id"] for m in json.loads(data)["data"]], ["sonnet", "haiku"])

    def test_wrong_token_is_401(self):
        status, _, _ = self.request("GET", "/v1/models", token="nope")
        self.assertEqual(status, 401)

    # -- a whole reply

    def test_whole_reply_carries_model_system_and_prompt(self):
        status, _, data = self.chat([{"role": "system", "content": "be brief"},
                                     {"role": "user", "content": "hello"}])
        self.assertEqual(status, 200)
        body = json.loads(data)
        self.assertEqual(body["choices"][0]["message"]["content"], "model=sonnet system=be brief prompt=hello")
        self.assertEqual(body["choices"][0]["finish_reason"], "stop")
        self.assertEqual(body["usage"], {"prompt_tokens": 15, "completion_tokens": 7, "total_tokens": 22,
                                         "prompt_tokens_details": {"cached_tokens": 3}})

    def test_claude_runs_with_no_tools_no_session_no_settings(self):
        self.chat([{"role": "user", "content": "hello"}], max_tokens=123)
        last = json.loads(self.log.read_text(encoding="utf-8").splitlines()[-1])
        args = last["args"]
        self.assertEqual(args[args.index("--tools") + 1], "")
        for flag in ("-p", "--no-session-persistence", "--strict-mcp-config", "--disable-slash-commands"):
            self.assertIn(flag, args)
        self.assertEqual(args[args.index("--setting-sources") + 1], "local")
        self.assertEqual(last["max_tokens"], "123")

    def test_a_conversation_is_sent_as_a_transcript(self):
        _, _, data = self.chat([{"role": "user", "content": "one"},
                                {"role": "assistant", "content": "two"},
                                {"role": "user", "content": [{"type": "text", "text": "three"}]}])
        reply = json.loads(data)["choices"][0]["message"]["content"]
        self.assertIn("<user>\none\n</user>\n\n<assistant>\ntwo\n</assistant>\n\n<user>\nthree\n</user>", reply)

    # -- refusals and errors

    def test_a_tool_with_no_name_is_refused(self):
        status, _, _ = self.chat([{"role": "user", "content": "hi"}], tools=[{"type": "function", "function": {}}])
        self.assertEqual(status, 400)

    # -- tool calls

    TOOLS = [
        {"type": "function", "function": {"name": "drome_post", "description": "Post to the conversation.",
                                          "parameters": {"type": "object", "properties": {"text": {"type": "string"}}}}},
        {"type": "function", "function": {"name": "drome_fail", "parameters": {"type": "object"}}},
    ]

    def last_call(self):
        return json.loads(self.log.read_text(encoding="utf-8").splitlines()[-1])

    def test_tools_reach_claude_through_the_stub_which_runs_nothing(self):
        self.chat([{"role": "user", "content": "CALL-TOOL now"}], tools=self.TOOLS)
        call = self.last_call()
        self.assertEqual([t["name"] for t in call["stub_tools"]], ["drome_post", "drome_fail"])
        self.assertEqual(call["stub_tools"][0]["inputSchema"]["properties"], {"text": {"type": "string"}})
        self.assertEqual(call["stub_tools"][1]["description"], "")
        self.assertTrue(call["stub_answer"]["isError"])
        self.assertIn("--mcp-config", call["args"])
        self.assertIn("--strict-mcp-config", call["args"])
        self.assertEqual(call["tool_search"], "false")

    def test_a_tool_call_comes_back_whole_and_claude_is_stopped(self):
        ran = Path(str(self.log) + ".ran")
        ran.unlink(missing_ok=True)
        status, _, data = self.chat([{"role": "user", "content": "CALL-TOOL now"}], tools=self.TOOLS)
        self.assertEqual(status, 200)
        choice = json.loads(data)["choices"][0]
        self.assertEqual(choice["finish_reason"], "tool_calls")
        self.assertEqual(choice["message"]["content"], "Posting.")
        self.assertEqual(choice["message"]["tool_calls"], [
            {"id": "toolu_1", "type": "function", "function": {"name": "drome_post", "arguments": '{"text": "hi 1"}'}},
            {"id": "toolu_2", "type": "function", "function": {"name": "drome_fail", "arguments": '{"text": "hi 2"}'}},
        ])
        self.assertEqual(json.loads(data)["usage"]["completion_tokens"], 20)
        import time
        time.sleep(3.5)
        self.assertFalse(ran.exists(), "claude ran on after its tool call")

    def test_a_tool_call_streams_as_openai_tool_call_chunks(self):
        status, _, data = self.chat([{"role": "user", "content": "CALL-TOOL now"}], tools=self.TOOLS, stream=True,
                                    stream_options={"include_usage": True})
        self.assertEqual(status, 200)
        events = self.events(data)
        calls = [c for e in events if e["choices"] for c in e["choices"][0]["delta"].get("tool_calls", [])]
        self.assertEqual([(c["index"], c["function"]["name"]) for c in calls], [(0, "drome_post"), (1, "drome_fail")])
        self.assertEqual(events[-2]["choices"][0]["finish_reason"], "tool_calls")
        self.assertEqual(events[-1]["usage"]["prompt_tokens"], 40)

    def test_tool_choice_none_sends_no_tools(self):
        self.chat([{"role": "user", "content": "hi"}], tools=self.TOOLS, tool_choice="none")
        self.assertNotIn("--mcp-config", self.last_call()["args"])

    def test_a_required_tool_is_asked_for_in_the_system_prompt(self):
        self.chat([{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}], tools=self.TOOLS,
                  tool_choice={"type": "function", "function": {"name": "drome_post"}})
        self.assertEqual(self.last_call()["system"], "s\n\nYou must answer by calling the tool mcp__drome__drome_post.")

    def test_earlier_tool_calls_and_results_are_in_the_transcript(self):
        self.chat([{"role": "user", "content": "post hi"},
                   {"role": "assistant", "content": None, "tool_calls": [
                       {"id": "toolu_1", "type": "function", "function": {"name": "drome_post", "arguments": '{"text":"hi"}'}}]},
                   {"role": "tool", "tool_call_id": "toolu_1", "content": "posted"}], tools=self.TOOLS)
        prompt = self.last_call()["prompt"]
        self.assertIn('<assistant>\n<tool_call id="toolu_1" name="drome_post">{"text":"hi"}</tool_call>\n</assistant>', prompt)
        self.assertIn('<tool_result id="toolu_1" name="drome_post">\nposted\n</tool_result>', prompt)
        self.assertIn("Never make one again", prompt)
        self.assertIn("The last turn is a tool result", prompt)

    def test_usage_limit_is_429(self):
        status, _, data = self.chat([{"role": "user", "content": "ERROR-LIMIT"}])
        self.assertEqual(status, 429)
        self.assertEqual(json.loads(data)["error"]["code"], "rate_limit_exceeded")

    def test_usage_limit_while_streaming_is_429_before_any_byte(self):
        status, _, _ = self.chat([{"role": "user", "content": "ERROR-LIMIT"}], stream=True)
        self.assertEqual(status, 429)

    def test_not_logged_in_is_401(self):
        status, _, _ = self.chat([{"role": "user", "content": "ERROR-LOGIN"}], stream=True)
        self.assertEqual(status, 401)

    # -- streaming

    def test_stream_sends_the_text_a_finish_reason_usage_and_done(self):
        status, ctype, data = self.chat([{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}],
                                        stream=True, stream_options={"include_usage": True})
        self.assertEqual(status, 200)
        self.assertEqual(ctype, "text/event-stream")
        events = self.events(data)
        text = "".join(e["choices"][0]["delta"].get("content", "") for e in events if e["choices"])
        self.assertEqual(text, "model=sonnet system=s prompt=hi")
        self.assertEqual(events[-2]["choices"][0]["finish_reason"], "stop")
        self.assertEqual(events[-1]["choices"], [])
        self.assertEqual(events[-1]["usage"]["completion_tokens"], 7)

    def test_a_stream_claude_drops_ends_with_no_finish_reason_and_no_done(self):
        status, _, data = self.chat([{"role": "user", "content": "DIE-MIDWAY"}], stream=True)
        self.assertEqual(status, 200)
        lines = [l[len("data: "):] for l in data.decode().split("\n") if l.startswith("data: ")]
        self.assertNotIn("[DONE]", lines)
        events = [json.loads(l) for l in lines]
        self.assertEqual("".join(e["choices"][0]["delta"].get("content", "") for e in events), "partial text")
        self.assertTrue(all(e["choices"][0]["finish_reason"] is None for e in events))


if __name__ == "__main__":
    unittest.main()
