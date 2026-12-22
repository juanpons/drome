# SPDX-License-Identifier: Apache-2.0
"""The test's own MCP clients on `drome mcp` (BEHAVIOUR-SPECS.md, 10.1 and 10.6): "a modern client"
sends MCP's revision 2026-07-28, its version, capabilities and name in every request's `_meta`
and no `initialize`; "a legacy client" initializes at 2025-06-18 (support/frontdoor.py, Mcp).
"Declares tasks" is the extension `io.modelcontextprotocol/tasks` in that request's capabilities.

- One `drome mcp` is started as the owner for a scenario's client and kept until the scenario
  ends, since a task lives in the `drome mcp` that made it (FS-797).
- `modern()` gives the server's whole answer, {"result"} or {"error"}, and when it was sent and
  answered on `time.monotonic()`.
- **c1** is area 9.4's Conversation, registered in `default`, which the owner and the session have
  joined; "is posted" is the owner's post through the API.
- **A job that runs "n1"** holds it at a call of REPORTER the test lets go (support/resources.py,
  gate); "n2" reads "n1". Its contract's decision is not held (environment.py), so it succeeds.
"""
import json
import time

from support import agora as ag
from support import ext_tools as xt
from support import frontdoor
from support import joins as jn
from support import outputs as op
from support import outside as oa
from support import programs
from support import resources as rs

TASKS_CAPS = {"extensions": {xt.TASKS: {}}}
AT_ONCE = 3.0       # seconds within which an answer "at once" comes
SUCCEEDED = ("discharged", "succeeded")


class Client(frontdoor.Mcp):
    def modern(self, method, params=None, tasks=False, version=xt.MODERN):
        meta = {xt.V: version, xt.CAPS: dict(TASKS_CAPS) if tasks else {},
                xt.INFO: {"name": "drome-behaviour-tests", "version": "1"}}
        sent = time.monotonic()
        got = self.exchange(method, dict(params or {}, _meta=meta))
        return {"message": got, "result": got.get("result"), "error": got.get("error"),
                "sent": sent, "took": time.monotonic() - sent}

    def legacy(self, method, params=None):
        sent = time.monotonic()
        got = self.exchange(method, params)
        return {"message": got, "result": got.get("result"), "error": got.get("error"),
                "sent": sent, "took": time.monotonic() - sent}


def state(w):
    return xt.state(w).setdefault("mcp", {})


def client(w, kind="modern", fresh=False):
    """The scenario's client of `kind`, "modern" or "legacy", its `drome mcp` started once."""
    s = state(w)
    if kind in s and not fresh:
        return s[kind]
    c = Client([*oa.prefix(w, jn.OWNER), "--socket", str(w.drome.socket), "mcp"])
    w.watchers.append(c)
    if kind == "legacy":
        c.start()
    s[kind] = c
    return c


def ask(w, kind, method, params=None, tasks=False):
    c = client(w, kind)
    return c.legacy(method, params) if kind == "legacy" else c.modern(method, params, tasks)


def call(w, kind, tool, arguments, tasks=False):
    return ask(w, kind, "tools/call", {"name": tool, "arguments": arguments}, tasks)


def text_of(result):
    return "".join(p.get("text", "") for p in (result or {}).get("content") or [] if p.get("type") == "text")


def json_of(result):
    """The JSON object a tool's result holds: its text block's."""
    try:
        return json.loads(text_of(result))
    except ValueError:
        return None


def said(got):
    return json.dumps(got.get("message"))[:600]


def result_of(got, what):
    if got.get("error") is not None or not isinstance(got.get("result"), dict):
        raise AssertionError(f"{what} was answered {said(got)}, not a result")
    return got["result"]


def held_read_problems(got, seconds):
    result = result_of(got, "the read")
    problems = []
    if not seconds <= got["took"] < seconds + 8:
        problems.append(f"it was answered after {got['took']:.1f} s, not {seconds}")
    doc = json_of(result)
    if result.get("isError") or not isinstance(doc, dict) or doc.get("messages") != []:
        problems.append(f"it holds {text_of(result)[:300]!r}, not no messages")
    return problems


# --- c1


def conversation(w, name):
    s = state(w)
    if s.get("conversation") == name:
        return
    ag.register(w, name, "default", ag.LABELS["internal, no use restriction, trusted"])
    jn.joined_by_owner(w, name)
    jn.joined_by_owner(w, name, session=True)
    s["conversation"] = name


def post(w, name, text):
    return jn.posted(w, jn.OWNER, name, text, jn.API)


def messages_args(name, after, seconds):
    return {"conversation": name, "after": after, "wait": seconds}


# --- j1


def gated_job(w, job, first, second=None):
    """`job`: `first`, a program held at a call the test lets go, and `second` reading it."""
    w.job_name, w.node_name = job, first
    w.program(first, "; ".join([rs.gate(first), programs.done()]))
    if second:
        w.program(second, programs.done())
        w.inputs[second] = [first]
        w.result = second
    reporter = w.ensure_reporter()
    reporter.control("hold", {"match": rs.gate_match(first)})
    state(w)["gate"] = first


def start_job(w):
    w.ensure_applied()
    first = state(w)["gate"]
    w.wait_reports(f"{first} at its gate", lambda rs_: [r for r in rs_ if r.get("report") == "gate"])
    return w.job_id


def release(w):
    w.doubles[xt.REPORTER].control("release", {"match": rs.gate_match(state(w)["gate"])})


def node_state(w, node):
    return ((w.job() or {}).get("nodes") or {}).get(node, {}).get("state")


def succeeded(w):
    def done():
        j = w.job() or {}
        return {j.get("state"), j.get("outcome")} & set(SUCCEEDED)
    try:
        w.wait_for(f"{w.job_name} succeeded", done, xt.WAIT)
    except AssertionError as e:
        raise AssertionError(f"{e}: its state is {json.dumps(w.job())[:600]}; {op.node_story(w, w.node_name)}") from None


def view_args(w):
    return {"job": w.job_id, "show": "status", "wait": True}
