# SPDX-License-Identifier: Apache-2.0
"""ana.py <agora's address> <token file> <conversation>: a participant with no drome.

Speaks MCP (revision 2026-07-28, Streamable HTTP) to an agora as the participant its token
names: joins the conversation, posts a question, waits for a message someone else posted,
thanks them, and prints what the conversation holds. Standard library only. The token is read
from the file and never printed.

    python3 ana.py http://127.0.0.1:8790/mcp ana.token examples-shared-1
"""
import json
import sys
import urllib.request
import uuid

URL, TOKEN_FILE, CONVERSATION = sys.argv[1], sys.argv[2], sys.argv[3]
TOKEN = open(TOKEN_FILE, encoding="utf-8").read().strip()
QUESTION = "I need one name for a home server that runs local language models. Which name, and why, in one sentence?"
ids = iter(range(1, 10**6))


def call(tool, arguments, key=None, timeout=90):
    # The revision 2026-07-28 keeps no session: every request says its revision and what the
    # client can do. This client declares no tasks, so a waiting read is held, not made a task.
    params = {"name": tool, "arguments": arguments, "_meta": {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {}}}
    if key:
        params["_meta"]["drome/idempotencyKey"] = key
    body = json.dumps({"jsonrpc": "2.0", "id": next(ids), "method": "tools/call", "params": params}).encode()
    req = urllib.request.Request(URL, data=body, method="POST", headers={
        "Authorization": "Bearer " + TOKEN,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2026-07-28",
        "Mcp-Method": "tools/call",
        "Mcp-Name": tool,
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        text = r.read().decode()
    if text.lstrip().startswith("event:") or text.lstrip().startswith("data:"):
        text = [line[5:] for line in text.splitlines() if line.startswith("data:")][-1]
    answer = json.loads(text)
    if "error" in answer:
        raise SystemExit(f"{tool}: {answer['error']}")
    result = answer["result"]
    if result.get("isError"):
        raise SystemExit(f"{tool} refused: {result['content'][0]['text']}")
    return result["structuredContent"]


joined = call("join", {"conversation": CONVERSATION})
me = joined["participant"]
print(f"joined {CONVERSATION} as {me} (changed: {joined['changed']})")
print("members:", call("members", {"conversation": CONVERSATION}))
mine = call("post", {"conversation": CONVERSATION, "text": QUESTION}, key=str(uuid.uuid4()))["seq"]
print(f"posted the question as message {mine}")

after, reply = mine, None
for _ in range(20):                      # held reads of 60 s each: 20 minutes at most
    got = call("messages", {"conversation": CONVERSATION, "after": after, "wait": 60})["messages"]
    for m in got:
        after = max(after, m["seq"])
        if m["from"]["participant"] != me and reply is None:
            reply = m
    if reply:
        break
if not reply:
    raise SystemExit("no one answered in 20 minutes")
print(f"message {reply['seq']} from {reply['from']}: {reply.get('text')}")
thanks = call("post", {"conversation": CONVERSATION, "text": "Thank you, that name will do."}, key=str(uuid.uuid4()))["seq"]
print(f"posted thanks as message {thanks}")
print("the conversation, as the agora holds it:")
for m in call("messages", {"conversation": CONVERSATION, "after": 0})["messages"]:
    who = m["from"]["participant"] + (" as " + m["from"]["as"] if m["from"].get("as") else "")
    print(f"  {m['seq']} {m['at']} [{who}] {m.get('text')}")
