# SPDX-License-Identifier: Apache-2.0
"""The stub MCP server: it lists the tools of a chat request, and runs none of them.

The shim starts `claude -p` with this as its only MCP server, so Claude can call the tools the
request named, with Claude's own tool calling. The shim stops claude as soon as Claude emits a
call and hands the call back to its caller (drome), which runs it. A call that reaches this
server anyway is answered with an error and nothing is done.

    python stub_mcp.py <tools.json>

<tools.json> holds the request's `tools`, in OpenAI's form. MCP over stdio: one JSON-RPC message
per line. Standard library only.
"""

import json
import sys

PROTOCOL = "2025-06-18"


def load_tools(path):
    with open(path, encoding="utf-8") as f:
        tools = json.load(f)
    listed = []
    for t in tools:
        fn = t.get("function", t)
        listed.append({
            "name": fn["name"],
            "description": fn.get("description", ""),
            "inputSchema": fn.get("parameters") or {"type": "object", "properties": {}},
        })
    return listed


def main():
    tools = load_tools(sys.argv[1])
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if "id" not in msg:
            continue  # a notification: nothing to answer
        method = msg.get("method")
        if method == "initialize":
            asked = (msg.get("params") or {}).get("protocolVersion") or PROTOCOL
            result = {"protocolVersion": asked, "capabilities": {"tools": {}},
                      "serverInfo": {"name": "drome-stub", "version": "0.1"}}
        elif method == "tools/list":
            result = {"tools": tools}
        elif method == "tools/call":
            result = {"isError": True, "content": [{"type": "text",
                      "text": "This tool is not run here; the caller runs it."}]}
        elif method == "ping":
            result = {}
        else:
            reply = {"jsonrpc": "2.0", "id": msg["id"],
                     "error": {"code": -32601, "message": f"method not found: {method}"}}
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()
            continue
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
