# SPDX-License-Identifier: Apache-2.0
"""The checks of area 1.11's steps (support/claude_code.py), on runs and records made as the specs
say drome makes them, and on each way they can be wrong: a check that passes what is wrong, or
fails what is right, would judge drome's code wrongly before it exists.

    python -m unittest support.test_claude_code
"""
import base64
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from support import claude_code as cc

CALL = "c-0123abcd"
PORT = 40111


def world(tmp):
    state = Path(tmp) / "state"
    (state / "claude-code" / "run" / CALL).mkdir(parents=True)
    bin_ = Path(tmp) / "drome"
    bin_.write_text("")
    return SimpleNamespace(drome=SimpleNamespace(state=state, env={"PATH": "/fake/bin:/usr/bin"}, bin=bin_),
                           claude={}, tmp=Path(tmp))


def run_of(w, **changes):
    d = cc.run_dir(w, CALL)
    env = {"PATH": "/fake/bin:/usr/bin", "HOME": str(d / "home"), "TMPDIR": str(d / "home" / "tmp"),
           "CLAUDE_CONFIG_DIR": str(cc.login_dir(w)),
           "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{PORT}/claude-code/{CALL}/",
           "HTTPS_PROXY": f"http://{CALL}@127.0.0.1:{PORT}", "HTTP_PROXY": f"http://{CALL}@127.0.0.1:{PORT}",
           "CLAUDE_CODE_MAX_RETRIES": "0", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
           "ENABLE_TOOL_SEARCH": "false"}
    args = ["-p", "--model", "haiku", "--tools", "", "--system-prompt-file", str(d / "system.txt"),
            "--setting-sources", "local", "--strict-mcp-config", "--disable-slash-commands",
            "--no-session-persistence", "--output-format", "stream-json", "--verbose",
            "--include-partial-messages"]
    run = {"n": 1, "kind": "print", "args": args, "env": env, "cwd": str(d / "work"), "work": [],
           "home": ["tmp/"]}
    run.update(changes)
    return run


def stub_config(w, **changes):
    s = {"type": "stdio", "command": str(w.drome.bin),
         "args": ["claude-code-stub", str(cc.run_dir(w, CALL) / "tools.json")]}
    s.update(changes)
    return json.dumps({"mcpServers": {"drome": s}})


TOOLS = {"tools": [{"type": "function", "function": {"name": "drome_end", "parameters": {}}}]}


class Arguments(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.w = world(self.tmp)

    def test_fs_532s_arguments_pass(self):
        self.assertEqual(cc.arg_problems(self.w, CALL, run_of(self.w), {}), [])

    def test_in_any_order(self):
        run = run_of(self.w)
        a = run["args"]
        run["args"] = a[-1:] + a[:-1]
        self.assertEqual(cc.arg_problems(self.w, CALL, run, {}), [])

    def test_a_flag_missing_extra_or_wrong_fails(self):
        for args, why in [
            ([a for a in run_of(self.w)["args"] if a != "--verbose"], "no --verbose"),
            (run_of(self.w)["args"] + ["--bare"], "beyond"),
            (["--model" if a == "--model" else ("sonnet" if a == "haiku" else a) for a in run_of(self.w)["args"]],
             "--model"),
            ([a if a != "" else "Bash" for a in run_of(self.w)["args"]], "--tools"),
            (run_of(self.w)["args"] + ["--mcp-config", stub_config(self.w)], "no tools"),
        ]:
            with self.subTest(why=why):
                got = cc.arg_problems(self.w, CALL, run_of(self.w, args=args), {})
                self.assertTrue(got and any(why in p for p in got), got)

    def test_the_system_prompt_file_is_the_calls(self):
        args = [a.replace(CALL, "c-other") for a in run_of(self.w)["args"]]
        got = cc.arg_problems(self.w, CALL, run_of(self.w, args=args), {})
        self.assertTrue(any("--system-prompt-file" in p for p in got), got)

    def test_mcp_config_with_tools(self):
        run = run_of(self.w)
        run["args"] += ["--mcp-config", stub_config(self.w)]
        self.assertEqual(cc.arg_problems(self.w, CALL, run, TOOLS), [])
        path = Path(self.tmp) / "mcp.json"
        path.write_text(stub_config(self.w))
        run = run_of(self.w)
        run["args"] += ["--mcp-config", str(path)]
        self.assertEqual(cc.arg_problems(self.w, CALL, run, TOOLS), [])
        self.assertTrue(cc.arg_problems(self.w, CALL, run_of(self.w), TOOLS))
        for bad in ({"command": "/usr/bin/python3"}, {"args": ["claude-code-stub", "/tmp/tools.json"]},
                    {"type": "http"}):
            with self.subTest(bad=bad):
                run = run_of(self.w)
                run["args"] += ["--mcp-config", stub_config(self.w, **bad)]
                self.assertTrue(cc.arg_problems(self.w, CALL, run, TOOLS))


class Environment(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.w = world(self.tmp)

    def env(self, **changes):
        run = run_of(self.w)
        run["env"].update(changes)
        for k, v in changes.items():
            if v is None:
                del run["env"][k]
        return run

    def test_fs_532s_environment_passes(self):
        self.assertEqual(cc.env_problems(self.w, CALL, run_of(self.w)), [])
        self.assertEqual(cc.env_problems(self.w, CALL, self.env(CLAUDE_CODE_MAX_OUTPUT_TOKENS="4000"), 4000), [])
        self.assertEqual(cc.env_problems(self.w, CALL, self.env(HTTPS_PROXY=f"http://{CALL}@127.0.0.1:{PORT}/",
                                                                HTTP_PROXY=f"http://{CALL}@127.0.0.1:{PORT}/")), [])

    def test_each_way_it_can_be_wrong(self):
        for changes, max_output in [
            ({"LD_PRELOAD": "x.so"}, None), ({"HOME": None}, None), ({"PATH": "/usr/bin"}, None),
            ({"TMPDIR": "/tmp"}, None), ({"CLAUDE_CONFIG_DIR": "/home/u/.claude"}, None),
            ({"ANTHROPIC_BASE_URL": "https://api.anthropic.com"}, None),
            ({"ANTHROPIC_BASE_URL": f"http://127.0.0.1:{PORT}/claude-code/c-other/"}, None),
            ({"HTTPS_PROXY": f"http://127.0.0.1:{PORT}"}, None),
            ({"HTTP_PROXY": f"http://{CALL}@127.0.0.1:{PORT + 1}"}, None),
            ({"CLAUDE_CODE_MAX_RETRIES": "2"}, None), ({"ENABLE_TOOL_SEARCH": "true"}, None),
            ({"CLAUDE_CODE_MAX_OUTPUT_TOKENS": "4000"}, None), ({}, 4000),
            ({"CLAUDE_CODE_MAX_OUTPUT_TOKENS": "400"}, 4000)]:
            with self.subTest(changes=changes, max_output=max_output):
                self.assertTrue(cc.env_problems(self.w, CALL, self.env(**changes), max_output))

    def test_a_version_run(self):
        self.assertEqual(cc.version_env_problems(self.w, run_of(self.w, kind="version", args=["--version"])), [])
        self.assertTrue(cc.version_env_problems(self.w, self.env(USER="tester")))


class Folders(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.w = world(self.tmp)

    def test_empty_then_gone(self):
        self.assertEqual(cc.folder_problems(self.w, CALL, run_of(self.w)), [])

    def test_a_file_a_folder_left_or_elsewhere(self):
        for changes in ({"work": ["CLAUDE.md"]}, {"home": ["tmp/", ".claude.json"]}, {"home": None},
                        {"cwd": "/tmp"}):
            with self.subTest(changes=changes):
                self.assertTrue(cc.folder_problems(self.w, CALL, run_of(self.w, **changes)))
        (cc.run_dir(self.w, CALL) / "work").mkdir()
        self.assertTrue(cc.folder_problems(self.w, CALL, run_of(self.w)))


def received(body=b'{"model": "haiku"}', token="sk-ant-oat01-secret"):
    headers = [["Host", f"127.0.0.1:{PORT}"], ["Authorization", f"Bearer {token}"],
               ["anthropic-version", "2023-06-01"], ["Content-Length", str(len(body))]]
    return {"requestLine": "POST /v1/messages?beta=true HTTP/1.1", "headers": headers,
            "body": base64.b64encode(body).decode()}


def wire(entry, redact=True, chunked=False, body=None):
    body = base64.b64decode(entry["body"]) if body is None else body
    headers = cc.redacted(entry["headers"]) if redact else entry["headers"]
    if chunked:
        headers = [h for h in headers if h[0] != "Content-Length"] + [["Transfer-Encoding", "chunked"]]
        body = b"".join(b"%x\r\n%s\r\n" % (len(body[i:i + 5]), body[i:i + 5]) for i in range(0, len(body), 5)) + b"0\r\n\r\n"
    head = "\r\n".join([entry["requestLine"]] + [f"{k}: {v}" for k, v in headers])
    return head.encode() + b"\r\n\r\n" + body


class Requests(unittest.TestCase):
    def test_recorded_as_received_with_its_credential_redacted(self):
        e = received()
        self.assertEqual(cc.request_problems(e, wire(e), "r"), [])
        self.assertNotIn(b"sk-ant-oat01-secret", wire(e))

    def test_a_credential_not_redacted_a_header_or_a_body_changed(self):
        e = received()
        self.assertTrue(cc.request_problems(e, wire(e, redact=False), "r"))
        self.assertTrue(cc.request_problems(e, wire(e, body=b'{"model": "sonnet"}'), "r"))
        other = dict(e, headers=e["headers"] + [["x-api-key", "k"]])
        self.assertTrue(cc.request_problems(other, wire(e), "r"))
        self.assertEqual(cc.request_problems(other, wire(other), "r"), [])
        self.assertTrue(cc.request_problems(dict(e, requestLine="POST /v1/messages HTTP/1.1"), wire(e), "r"))

    def test_a_body_in_chunks_is_compared_by_its_bytes(self):
        sent = received()
        chunked = dict(sent, headers=[h for h in sent["headers"] if h[0] != "Content-Length"]
                       + [["Transfer-Encoding", "chunked"]])
        self.assertEqual(cc.request_problems(chunked, wire(sent, chunked=True), "r"), [])


def chunk(delta=None, finish=None):
    return "data: " + json.dumps({"choices": [{"index": 0, "delta": delta or {}, "finish_reason": finish}]}) + "\n\n"


class Responses(unittest.TestCase):
    def test_tool_calls_and_finish_reason(self):
        data = (chunk({"role": "assistant"}) +
                chunk({"tool_calls": [{"index": 0, "id": "a", "function": {"name": "drome_post", "arguments": '{"conv'}}]}) +
                chunk({"tool_calls": [{"index": 0, "function": {"arguments": 'ersation": "c1"}'}}]}) +
                chunk({"tool_calls": [{"index": 1, "id": "b", "function": {"name": "drome_wait", "arguments": '{"seconds": 1}'}}]}) +
                chunk(finish="tool_calls") + 'data: {"choices": [], "usage": {"prompt_tokens": 3}}\n\ndata: [DONE]\n\n').encode()
        calls, finishes = cc.response_calls(data)
        self.assertEqual(calls, [("drome_post", '{"conversation": "c1"}'), ("drome_wait", '{"seconds": 1}')])
        self.assertEqual(finishes, ["tool_calls"])


class Transcript(unittest.TestCase):
    CALL = {"id": "toolu_01abc", "type": "function", "function": {"name": "probe-reads", "arguments": '{"q": 1}'}}
    RESULT = {"role": "tool", "tool_call_id": "toolu_01abc", "content": "result of probe-reads 1"}
    TASK = "A step of a behaviour test of drome."

    def prompt(self, **parts):
        p = dict(opening=cc.OPENING, user=f"<user>\n{self.TASK}\n</user>",
                 call='<assistant>\n<tool_call id="toolu_01abc" name="probe-reads">{"q": 1}</tool_call>\n</assistant>',
                 result='<tool_result id="toolu_01abc" name="probe-reads">\nresult of probe-reads 1\n</tool_result>',
                 closing=cc.CLOSING)
        p.update(parts)
        return "\n\n".join(v for v in p.values() if v)

    def test_the_prototypes_form_passes(self):
        self.assertEqual(cc.transcript_problems(self.prompt(), self.TASK, self.CALL, self.RESULT), [])

    def test_arguments_as_equal_json(self):
        p = self.prompt(call='<tool_call id="toolu_01abc" name="probe-reads">{"q":1}</tool_call>')
        self.assertEqual(cc.transcript_problems(p, self.TASK, self.CALL, self.RESULT), [])

    def test_each_part_missing_or_out_of_order(self):
        for parts in ({"opening": ""}, {"closing": ""}, {"user": "<user>another task</user>"},
                      {"call": '<tool_call id="x" name="probe-reads">{"q": 1}</tool_call>'},
                      {"call": '<tool_call id="toolu_01abc" name="probe-reads">{"q": 2}</tool_call>'},
                      {"result": '<tool_result id="toolu_01abc" name="probe-reads">other</tool_result>'},
                      {"opening": "", "closing": cc.CLOSING + "\n\n" + cc.OPENING}):
            with self.subTest(parts=parts):
                self.assertTrue(cc.transcript_problems(self.prompt(**parts), self.TASK, self.CALL, self.RESULT))
        swapped = self.prompt(call=self.prompt(opening="", user="", call="", closing=""),
                              result=self.prompt(opening="", user="", result="", closing=""))
        self.assertTrue(cc.transcript_problems(swapped, self.TASK, self.CALL, self.RESULT))


class Store(unittest.TestCase):
    def test_store_and_log_holding(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        w = world(tmp)
        (Path(w.drome.state) / "store" / "ab").mkdir(parents=True)
        (Path(w.drome.state) / "store" / "ab" / "abcd").write_bytes(b"xx M-L-1 yy")
        self.assertEqual(cc.store_holding(w, b"M-L-1"), ["ab/abcd"])
        self.assertEqual(cc.store_holding(w, b"M-L-2"), [])
        from support.records import Log
        log = Log([{"seq": 1, "kind": "intent", "body": {"call": "c", "x": "M-L-1"}},
                   {"seq": 2, "kind": "settlement", "body": {"call": "c"}}])
        self.assertEqual(cc.log_holding(log, "M-L-1"), [(1, "intent")])


@unittest.skipIf(__import__("sys").platform == "win32", "the fake claude runs on drome's Linux host")
class AsDromeRunsIt(unittest.TestCase):
    """The fake claude run as FS-532 has drome run it, its record read back: the checks pass it,
    and its folders, removed after it, are gone."""

    def test_the_checks_pass_a_run_made_as_the_specs_say(self):
        import os
        import subprocess
        from doubles import control, fake_claude
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        w = world(tmp)
        api = control.anthropic()
        self.addCleanup(api.stop)
        folder = Path(tmp) / "fake"
        bin_ = fake_claude.install(folder)
        w.drome.env["PATH"] = f"{bin_}:{os.environ['PATH']}"
        w.claude.update(folder=folder, bin=bin_)
        (cc.login_dir(w) / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {"accessToken": "t"}}))
        d = cc.run_dir(w, CALL)
        (d / "work").mkdir()
        (d / "home" / "tmp").mkdir(parents=True)
        (d / "system.txt").write_text("the system message")
        template = run_of(w)
        env = dict(template["env"], PATH=w.drome.env["PATH"],
                   ANTHROPIC_BASE_URL=f"{api.base_url}/claude-code/{CALL}/")
        subprocess.run(["claude", "--version"], env=env, cwd=d / "work", capture_output=True,
                       executable=str(bin_ / "claude"), check=True)
        subprocess.run(["claude", *template["args"]], input=b"the task", env=env, cwd=d / "work",
                       capture_output=True, executable=str(bin_ / "claude"), timeout=30)
        shutil.rmtree(d / "work")
        shutil.rmtree(d / "home")
        runs = fake_claude.runs(folder)
        self.assertEqual([r["kind"] for r in runs], ["version", "print"])
        run = runs[1]
        self.assertEqual(cc.arg_problems(w, CALL, run, {}), [])
        problems = cc.env_problems(w, CALL, run)
        # The fake API listens on its own port, which the base URL names in place of drome's.
        self.assertEqual([p for p in problems if "PROXY" not in p], [])
        self.assertEqual(cc.folder_problems(w, CALL, run), [])
        self.assertEqual(cc.version_env_problems(w, runs[0]), [])
        self.assertEqual(run["stdin"], "the task")
        self.assertEqual(cc.system_prompt(run), b"the system message")


class Paths(unittest.TestCase):
    def test_a_run_belongs_to_the_call_its_base_url_names(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        w = world(tmp)
        self.assertEqual(cc.call_of(run_of(w)), CALL)
        self.assertIsNone(cc.call_of({"env": {"ANTHROPIC_BASE_URL": "https://api.anthropic.com"}}))
        self.assertEqual(cc.bare("mcp__drome__drome_post"), "drome_post")


if __name__ == "__main__":
    unittest.main()
