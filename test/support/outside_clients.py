# SPDX-License-Identifier: Apache-2.0
"""Area 10.12's support: the agora used by a client that is no drome (BEHAVIOUR-SPECS.md, 10.12;
FS-858; specs/TOOLS.md, T-14). Its scenarios of academia used by such a client were withdrawn in
batch academia-pin (OQ-79, choice L).

- **"A client of the older revision"** is the test's own client of MCP's revision 2025-06-18 over
  Streamable HTTP (Older): it opens with `initialize` at that version, declaring no capability,
  keeps the session the answer's `Mcp-Session-Id` names when it names one, sends
  `notifications/initialized`, and then `tools/list` and `tools/call` with the header
  `MCP-Protocol-Version: 2025-06-18` and no `_meta` of the modern revision. It is not drome, and
  needs none: the scenario's own drome only tells where the binaries are.
- **Nothing says an area is built here**: ARCHITECTURE.md gives area 10.12 no line of `GET
  /v0/build`, and the agora is a program of its own. A step that cannot go on says what the
  server did not do, as not implemented: an `initialize` it refused, a tool it does not list.
- **"agora serve is started on the test host"** is area 10.9's service (support/agoras.py) with one
  participant, PARTICIPANT, an admin, since a conversation is created by one; its token is "a
  participant's token". The conversation is CONVERSATION and the text one of the scenario's own.
"""
import json
import time

from support import agoras as av
from support import ext_tools as xt
from support import tool_client as tc

OLDER = "2025-06-18"
PARTICIPANT = "pat"
CONVERSATION = "c-older"
CALL_WAIT = 300.0       # a call answered in the call
SERVERS = ("agora serve",)


def state(w):
    return xt.state(w).setdefault("outside clients", {})


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- the client


class Older:
    """A client of MCP's revision 2025-06-18 at an endpoint: `open()`, then `tools()` and `call()`.
    Every answer is {"status", "message", "result", "error", "took"}; what is no JSON-RPC answer
    at all, or no answer in time, is a tc.Refused, an AssertionError."""
    revision = OLDER

    def __init__(self, endpoint, authorization=None, timeout=CALL_WAIT):
        self.http = tc.Endpoint(endpoint, timeout=timeout, authorization=authorization)
        self.url = self.http.url
        self.timeout = timeout
        self.n = 0
        self.session = None
        self.opened = None      # the whole answer to initialize
        self.initialized = None  # its result, when it is one

    def post(self, message, timeout=None):
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.opened is not None:
            headers["MCP-Protocol-Version"] = OLDER
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        try:
            return self.http.http("POST", self.url, json.dumps(message).encode(), headers,
                                  timeout or self.timeout)
        except OSError as e:
            raise tc.Refused(f"{message.get('method')} at {self.url} was not answered: {e}") from None

    def ask(self, method, params=None, timeout=None):
        self.n += 1
        ident = self.n
        message = {"jsonrpc": "2.0", "id": ident, "method": method}
        if params is not None:
            message["params"] = params
        sent = time.monotonic()
        status, raw, headers = self.post(message, timeout)
        took = time.monotonic() - sent
        if "text/event-stream" in (headers.get("content-type") or ""):
            found = [d for d in tc.events(raw) if isinstance(d, dict) and d.get("id") == ident
                     and ("result" in d or "error" in d)]
            answer = found[-1] if found else None
        else:
            try:
                answer = json.loads(raw) if raw else None
            except ValueError:
                answer = None
        if not isinstance(answer, dict) or not ("result" in answer or "error" in answer):
            answer = None
        return {"status": status, "message": answer, "raw": raw[:400], "headers": headers,
                "result": answer.get("result") if answer else None,
                "error": answer.get("error") if answer else None, "took": took}

    def open(self):
        """The handshake: `initialize` at 2025-06-18, and `notifications/initialized` when it was
        answered with a result. The answer, whatever it is."""
        got = self.ask("initialize", {"protocolVersion": OLDER, "capabilities": {},
                                      "clientInfo": {"name": "drome-behaviour-tests-older", "version": "1"}})
        self.opened = got
        if isinstance(got["result"], dict):
            self.initialized = got["result"]
            self.session = got["headers"].get("mcp-session-id")
            self.post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return got

    def tools(self):
        return self.ask("tools/list")

    def call(self, tool, arguments, timeout=None):
        return self.ask("tools/call", {"name": tool, "arguments": arguments}, timeout)


def said(got):
    if got.get("message") is not None:
        return f"{got.get('status')} {json.dumps(got['message'])[:600]}"
    return f"{got.get('status')} {got.get('raw')!r}"


def opened(client, server):
    """`client`, its handshake made: an AssertionError, as not implemented, where the server did
    not answer `initialize` at 2025-06-18 with a result (T-14, FS-858)."""
    if client.opened is None:
        client.open()
    if client.initialized is None:
        raise AssertionError(f"not implemented: {server} answered `initialize` at {OLDER} with "
                             f"{said(client.opened)}, not the handshake of the older revision (TOOLS.md, "
                             "T-14; area 10.12)")
    return client


def structured(got):
    return tc.structured(got.get("result") if isinstance(got.get("result"), dict) else None)


def is_error_result(got):
    return isinstance(got.get("result"), dict) and got["result"].get("isError") is True


def good(got, what):
    """`got`, which must be a result that is no error."""
    if not isinstance(got.get("result"), dict) or got.get("error") is not None or is_error_result(got):
        raise AssertionError(f"{what} was answered {said(got)}, not a result that is no error")
    return got


def keep(w, name, got):
    s = state(w)
    s.setdefault("answers", {})[name] = got
    s["last"] = got
    return got


def kept(w, name):
    got = (state(w).get("answers") or {}).get(name)
    if got is None:
        raise AssertionError(f"the scenario made no {name} before this step")
    return got


# --- the servers


def server_of(text):
    if text not in SERVERS:
        raise AssertionError(f"the area's servers are {', '.join(SERVERS)}, not {text!r}")
    return text


def start_agora(w):
    """`agora serve` with one participant, an admin: the service."""
    s = state(w)
    if "agora" not in s:
        svc = av.Service(w, "older")
        svc.add(PARTICIPANT, "--admin")
        svc.start()
        w.watchers.append(svc)
        s["agora"] = svc
        s["server"] = "agora serve"
    return s["agora"]


def agora_client(w):
    svc = state(w).get("agora")
    if svc is None:
        raise AssertionError("the scenario started no agora before this step")
    return Older(svc.url(), authorization=f"Bearer {svc.tokens[PARTICIPANT]}", timeout=av.CALL_WAIT)
