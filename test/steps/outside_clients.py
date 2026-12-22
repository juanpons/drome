# SPDX-License-Identifier: Apache-2.0
"""Area 10.12's steps: a client that is no drome (BEHAVIOUR-SPECS.md, 10.12; FS-858; specs/TOOLS.md,
T-14): the agora answers a client of the older revision as one of the modern. Its scenarios of
academia's own behaviour were withdrawn in batch academia-pin (OQ-79, choice L).

The server and the client are support/outside_clients.py's; its docstring says how each is set up
and read. "The handshake answers the version" is area 10.1's step (steps/tool_revisions.py), which
reads this area's client where the scenario has one.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import outside_clients as oc  # noqa: E402
from support import types  # noqa: E402,F401

# --- the servers


@given('"{server:Name}" is started on the test host')
def started(context, server):
    oc.server_of(server)
    oc.start_agora(context.world)


# --- BS-847: each tool, in the older revision


@when('a client of the older revision opens it and calls "create", "join", "post" and "messages" with a '
      "participant's token")
def older_agora_calls(context):
    w = context.world
    s = oc.state(w)
    client = oc.agora_client(w)
    s["client"] = client
    client.open()
    oc.opened(client, "agora serve")
    text = f"posted by a client of the older revision, {time.time_ns()}"
    c = oc.CONVERSATION
    oc.good(oc.keep(w, "create", client.call("create", {"name": c})), f"the create of {c}")
    oc.good(oc.keep(w, "join", client.call("join", {"conversation": c})), f"the join of {c}")
    oc.keep(w, "post", client.call("post", {"conversation": c, "text": text}))
    oc.keep(w, "messages", client.call("messages", {"conversation": c, "after": 0}))
    s["text"] = text


@then('the message is read back as posted, with its number')
def read_back(context):
    w = context.world
    post, read = oc.kept(w, "post"), oc.kept(w, "messages")
    oc.good(post, "the post")
    oc.good(read, "the read")
    text = oc.state(w)["text"]
    seq = oc.structured(post).get("seq")
    problems = []
    if not isinstance(seq, int) or isinstance(seq, bool):
        problems.append(f"the post answered {oc.said(post)}, not its number")
    msgs = oc.structured(read).get("messages")
    found = [m for m in msgs or [] if isinstance(m, dict) and m.get("text") == text]
    if len(found) != 1:
        problems.append(f"the read holds {len(found)} messages of the text posted: {oc.said(read)}")
    elif found[0].get("seq") != seq:
        problems.append(f"the message read has the number {found[0].get('seq')!r}, and the post answered {seq!r}")
    oc.no_problems("the message of the older revision's client", problems)
