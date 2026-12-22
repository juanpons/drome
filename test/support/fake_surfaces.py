# SPDX-License-Identifier: Apache-2.0
"""Stand-ins for `drome mcp` and `drome apply`, to show support/frontdoor.py's clients work before
drome has either (test_frontdoor.py).

    python -I fake_surfaces.py mcp [--cut]      an MCP server on standard input and output, with the
                                             one tool `apply` taking `manifests`; --cut closes its
                                             standard output after the handshake
    python -I fake_surfaces.py cli [--socket S] apply FILE   prints an answer, as the CLI does

Run with -I: this folder holds a types.py that would otherwise shadow the standard library's.
"""
import json
import sys


def mcp(cut):
    for line in sys.stdin:
        message = json.loads(line)
        if "id" not in message:
            continue
        method = message["method"]
        if method == "initialize":
            result = {"protocolVersion": message["params"]["protocolVersion"],
                      "capabilities": {"tools": {}}, "serverInfo": {"name": "fake", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": [{"name": "apply", "description": "apply manifests",
                                 "inputSchema": {"type": "object", "required": ["manifests"],
                                                 "properties": {"manifests": {"type": "string"}}}}]}
        elif method == "tools/call":
            if cut:
                return
            text = message["params"]["arguments"]["manifests"]
            doc = json.loads(text)
            refused = doc["metadata"]["name"].startswith("bad")
            answer = {"objects": [{"kind": doc["kind"], "name": doc["metadata"]["name"],
                                   "outcome": "refused" if refused else "admitted",
                                   "reasons": ["no"] if refused else [], "job": "job-1"}]}
            result = {"content": [{"type": "text", "text": json.dumps(answer)}], "isError": refused}
        else:
            print(json.dumps({"jsonrpc": "2.0", "id": message["id"],
                              "error": {"code": -32601, "message": method}}), flush=True)
            continue
        print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)


def cli(args):
    args = [a for a in args if a != "--socket"]
    if "apply" not in args:
        sys.exit(2)
    path = args[args.index("apply") + 1]
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    refused = doc["metadata"]["name"].startswith("bad")
    print(json.dumps({"objects": [{"kind": doc["kind"], "name": doc["metadata"]["name"],
                                   "outcome": "refused" if refused else "admitted",
                                   "reasons": ["no"] if refused else [], "job": "job-1"}]}))
    sys.exit(1 if refused else 0)


if __name__ == "__main__":
    if sys.argv[1] == "mcp":
        mcp("--cut" in sys.argv)
    else:
        cli(sys.argv[2:])
