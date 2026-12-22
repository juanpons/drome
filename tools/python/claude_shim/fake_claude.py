# SPDX-License-Identifier: Apache-2.0
"""A stand-in for `claude -p`, for testing the shim with no login and no spend.

It answers with what it was given, so a test can see that the shim passed the prompt, the
system prompt and the model on. Its behaviour is chosen by the prompt's first word:

- `ERROR-LIMIT`: a result marked is_error, saying the usage limit was reached.
- `ERROR-LOGIN`: a result marked is_error, saying it is not logged in.
- `DIE-MIDWAY`: streams some text, then exits with no result.
- `CALL-TOOL`: starts the MCP server of --mcp-config as Claude Code would, lists its tools, and
  calls the first one (after a little text), then the second one in the same message if there
  is one. If it is not stopped within 3 s it writes `<FAKE_CLAUDE_LOG>.ran` and goes on.
- anything else: the reply `model=<model> system=<system> prompt=<prompt>`, streamed in pieces.

Every run also appends its arguments, as one JSON line, to the file named by FAKE_CLAUDE_LOG.
"""

import json
import os
import subprocess
import sys
import time


def arg(args, name):
    return args[args.index(name) + 1] if name in args else None


def list_mcp_tools(config_path):
    """Starts the configured MCP server, as Claude Code does, and lists its tools."""
    server = next(iter(json.load(open(config_path, encoding="utf-8"))["mcpServers"].items()))
    name, spec = server
    p = subprocess.Popen([spec["command"], *spec["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def rpc(msg):
        p.stdin.write(json.dumps(msg) + "\n")
        p.stdin.flush()
        return json.loads(p.stdout.readline()) if "id" in msg else None

    rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
    rpc({"jsonrpc": "2.0", "method": "notifications/initialized"})
    tools = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    called = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": tools[0]["name"], "arguments": {}}})
    p.stdin.close()
    p.wait()
    return name, tools, called["result"]


def main():
    args = sys.argv[1:]
    prompt = sys.stdin.buffer.read().decode("utf-8")
    sys_file = arg(args, "--system-prompt-file")
    system = open(sys_file, encoding="utf-8").read() if sys_file else ""
    model = arg(args, "--model")
    fmt = arg(args, "--output-format")
    log = os.environ.get("FAKE_CLAUDE_LOG")
    record = {"args": args, "max_tokens": os.environ.get("CLAUDE_CODE_MAX_OUTPUT_TOKENS"),
              "tool_search": os.environ.get("ENABLE_TOOL_SEARCH"), "system": system, "prompt": prompt}

    def out(obj):
        sys.stdout.write(json.dumps(obj) + "\n")
        sys.stdout.flush()

    def event(ev):
        out({"type": "stream_event", "event": ev})

    usage = {"input_tokens": 10, "cache_creation_input_tokens": 2, "cache_read_input_tokens": 3, "output_tokens": 7}
    first = prompt.split(None, 1)[0] if prompt.strip() else ""

    if first == "CALL-TOOL":
        server, tools, stub_answer = list_mcp_tools(arg(args, "--mcp-config"))
        record.update(stub_tools=tools, stub_answer=stub_answer)
        if log:
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        out({"type": "system", "subtype": "init", "model": model})
        event({"type": "message_start", "message": {"usage": {"input_tokens": 40, "output_tokens": 1}}})
        event({"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}})
        event({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Posting."}})
        event({"type": "content_block_stop", "index": 0})
        for i, tool in enumerate(tools[:2], start=1):
            event({"type": "content_block_start", "index": i, "content_block": {
                "type": "tool_use", "id": f"toolu_{i}", "name": f"mcp__{server}__{tool['name']}", "input": {}}})
            for piece in ('{"text": ', f'"hi {i}"', "}"):
                event({"type": "content_block_delta", "index": i, "delta": {"type": "input_json_delta", "partial_json": piece}})
            event({"type": "content_block_stop", "index": i})
        event({"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 20}})
        event({"type": "message_stop"})
        time.sleep(3)
        if log:
            open(log + ".ran", "w").close()
        out({"type": "result", "subtype": "success", "is_error": False, "result": "ran on", "usage": usage})
        return

    if log:
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    if first == "ERROR-LIMIT":
        result = {"type": "result", "subtype": "success", "is_error": True, "api_error_status": None,
                  "result": "Claude AI usage limit reached|1761868800", "usage": usage}
    elif first == "ERROR-LOGIN":
        result = {"type": "result", "subtype": "success", "is_error": True, "api_error_status": None,
                  "result": "Not logged in · Please run /login", "usage": usage}
    else:
        reply = f"model={model} system={system} prompt={prompt}"
        result = {"type": "result", "subtype": "success", "is_error": False, "result": reply,
                  "stop_reason": "end_turn", "usage": usage, "total_cost_usd": 0.001}

    if fmt == "json":
        out(result)
        return
    out({"type": "system", "subtype": "init", "model": model})
    if first.startswith("ERROR"):
        out(result)
        return
    text = result["result"] if first != "DIE-MIDWAY" else "partial text"
    for i in range(0, len(text), 8):
        event({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text[i:i + 8]}})
    if first == "DIE-MIDWAY":
        sys.exit(1)
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}})
    out(result)


if __name__ == "__main__":
    main()
