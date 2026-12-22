# SPDX-License-Identifier: Apache-2.0
"""tm: the test model, an OpenAI-compatible chat completions server that streams a scripted
response as server-sent events, in numbered chunks (ARCHITECTURE.md, "Models: the gateway speaks
OpenAI chat completions").

    python tm.py        prints {"port": n}, then serves on 127.0.0.1:n

drome reaches it with the endpoint http://127.0.0.1:n/v1. Every request is recorded with its
body, its bytes exactly as they arrived (base64, under "raw"), and the job log as view(show='log')
returned it when the request arrived; with "arrivedAt", the wall-clock time it arrived, and, once
its whole response is sent, "doneAt", the time the last byte was (area 9.2, how long a drome_wait
took, as the test model saw it).

A summary request — its first message a system message beginning "drome: summarise"
(ARCHITECTURE.md, "Pruning, summaries and spilling") — is answered apart from the script, with
the text "summary <k> of tm <nonce>", k counting summaries from 1, and is recorded with
"summary": true. It is no step of the script. From area 6.3 a request may begin with drome's cache
marker, "drome-cache-scope: <scope>" ("drome's API, from area 6.3"): a system message of its own,
or, from issue #111, the first line of the request's one system message, then a blank line
("drome's API, for issues #111 to #113"). Either way it is passed over in finding the first
message, here and wherever a step reads a request's layout. From area 1.7 the system message holds
the Model line next ("drome's API, from area 1.7"), which is passed over too in telling a summary
request: "drome: your drome alias is <name>" from fixes-5 (issue #148), or "drome: you are <name>,
served as <model>" as area 1.7 first built it, so that a drome built before the fix is read as
it was.

A response is chosen by the request's step: by default the number of assistant messages it
carries, so a new attempt, which starts afresh, starts again at step 0; with "by": "request" in
the script, the number of requests received before it, summary requests and rejected ones left
out, so a new attempt goes on where the last one stopped, as after an approval (ARCHITECTURE.md,
"An approval releases the unit"), and a request sent again after a rejection gets the step it
was rejected at. With routes, each script counts only its own requests, so two agent nodes on
one model, told apart by a text in their instructions, each follow their own script; a request
is recorded with "route", the index of its route or null. A step is one of
    {"call": {"name": tool, "arguments": {...}}}   a response that calls one tool
    {"calls": [{"name", "arguments", "id"}, ...]}  a response that calls several, in order; "id",
                                                   optional, is the call's tool-call id
    {"content": "text"}                            a final answer
    {"chunks": [chunk, ...]}                       exactly these chunks
    {"wait": name, "then": step}                   nothing until the wait `name` is released,
                                                   then `then`, or the final answer without it
and a step past the script is the final answer, unless the script cycles: then the steps are
taken again from the first, for ever. A tool call's id is the one the step gives, or
"call-<request>-<index>". Each request's record keeps the calls answered, under "tool_calls".

A request may instead meet a fault (ARCHITECTURE.md, "How an attempt's failure is classed"):
"drop" closes the connection with no byte of a response; "429" answers status 429, rate-limited;
"500" and "404" answer that status with a message, as llama.cpp's server does ("drome's API, for
issues #111 to #113"); "timeout" sends nothing for FAULT_WAIT seconds, longer than any timeout a
scenario declares, and then closes. A request that met a fault is recorded with "fault" and is no step: counted by
request, the next one gets the step it would have had.

A route may name a `user` in place of a text to match: it then answers the requests whose
`user` field is that value, which is how drome names the attempt a request is for (ARCHITECTURE.md,
"drome's API, from area 3.1"), so that each branch of a fanned-out node follows a script of its
own. A request's route is chosen once any hold on it is released, so a route added while it waits
answers it. A route with "usage" reports that usage, in place of the one set for every response.

With usage set, every whole response reports it, as a last chunk with no choices before [DONE],
as OpenAI's servers do; a Model's price turns it into spend (ARCHITECTURE.md, "How drome counts
tokens").

tg, area 6.3's test gateway cache, is tm with its prefix cache on ("drome's API, from area 6.3",
"For the test session"). The cache keys on the request's messages, one block per message, each
block's key chained from the one before it, as vLLM's block hashes are, and rooted in the body's
`cache_salt` when it has one: a request hits when its first block's key, at least, is held. Every
request served is recorded with "cached", whether it hit, "hit", how many blocks matched, and
"owners", for each block matched, the number of the request that first stored it (None for tg's
own), so that a hit on another project's entry is told from reuse within one; its blocks are then
held, for ever. A body with "cache_prompt": false, as llama.cpp reads it, is
neither looked up nor held. Beside it, tg keeps a bare cache, keyed on the messages alone, with
drome's cache marker and the salt left out, and records "bare", the blocks it
matched: what the request would have hit had drome not kept projects apart, so that a request
that did not hit is shown to have carried the same prefix.

Saturated, tg keeps itself busy: `workers` threads of its own each send it requests over and
over, of random messages, each answered in three chunks paced `pace` seconds apart, and never
recorded with what it received. Each request recorded while saturated carries "load", how many
of those were in flight when it arrived. Light, a request is recorded without its bytes, without
the job log, and with only its first three messages and "messages", how many it had, so that a
scenario of a thousand requests stays small and never waits for a job to be named.

Control, JSON over POST /control/<name>:
    configure {"socket", "job"}          where the job log is read from
    script {"steps": [...], "final": s,  the responses, by step; the final answer's text; how
            "by": "assistant"|"request", a step is counted; with "cycle", the steps repeat;
            "cycle": bool, "numbered": bool, with "numbered", the k-th final answer given is
            "routes": [route, ...]}      "<final> <k>", so that each is different, counted
                                         on across scripts until a reset; each route
                                         {"match" or "user", "steps", "final", "by", "cycle",
                                         "numbered", "usage"} is a script of its own, for the
                                         requests whose bytes hold "match", or whose `user` is
                                         "user": the first route that matches answers, and a
                                         request no route matches gets the script above
    route {route}                        adds a route after those there are
    fault {"fault": "drop"|"429"|"500"|  requests n, ... meet the fault; with "every", every
           "404"|"timeout",              request does
           "requests": [n],
           "every": bool}
    usage {"prompt_tokens": n,           what every whole response reports as its usage
           "completion_tokens": m}
    pause {"request": n, "after": k}     request n streams k chunks, then waits for release
    cut {"request": n, "after": k}       request n streams k chunks, then closes: a cut-off
    hold {"request": n}                  request n waits for release before its response is
                                         chosen and its first chunk sent
    reject {"step": s, "times": k,       the first k requests at step s are refused as too long:
            "form": "openai"|"llama.cpp"} 400, with the error code context_length_exceeded, or
                                         in llama.cpp's form, the type exceed_context_size_error
                                         (fixes-13, issue #280)
    requireuser {"on": bool}             every request holding no "user" message, a summary
                                         request too, is refused 500 in llama.cpp's form, as
                                         Qwen3.5's chat template refuses it (issue #281); such a
                                         request is recorded "refused" and is no step
    delay {"seconds": s}                 every response waits s seconds before its first chunk,
                                         once it is chosen (area 3.5); 0 sets it off. A route's
                                         "delay" is its own requests' instead
    open                                 {"open": requests open now, "most": the most open at
                                         once since the last reset}: a request is open from its
                                         arrival until its response ends, however it ends
    release {"user": u}                  lets the held requests whose `user` is u go on
    release {"wait": name}               lets the requests at the wait `name` go on, and any
                                         that reaches it later
    release                              lets every waiting request go on
    cache {"on": bool}                   the prefix cache on or off; off, nothing is recorded of it
    light {"on": bool}                   requests recorded light, or whole
    saturate {"workers": n, "pace": s}   n threads keep tg busy, until unsaturate
    unsaturate                           the threads stop, once their request is answered
    load                                 {"workers", "busy": in flight now, "served": answered}
    received                             {"received": [every request, in order]}
    count                                {"count": how many requests were received}
    slow {"seconds": s}                  every response sends one chunk every s seconds; while it
                                         waits, a client that closes the connection is seen, and
                                         the request is recorded with "closed": true and
                                         "closedAt", its wall-clock time (issue #129)
    tls {"cert": path, "key": path}      serves the same model behind TLS too, with that
                                         certificate and key, at a port of its own: {"port": n}
                                         (issue #128); its handshakes are recorded
    handshakes                           {"handshakes": [{"ok", "error", "at"}, ...]}, in order
    models {"ids": [...], "status": n,   what GET <endpoint>/models answers (area 5.10): the ids
            "body": {...}}               listed, OpenAI's {"object": "list", "data": [{"id"}]};
                                         with "status", that status, and an error body when it is
                                         not 2xx; with "body", exactly that body. Unset, it lists
                                         "tm" alone
    listings                             {"listings": [{"n", "at", "path", "authorization",
                                         "headers", "status", "body"}, ...]}: every GET /models,
                                         in order, with the Authorization it carried (None for
                                         none), every header as [name, value] pairs in the order
                                         received (area 5.15), and what it was answered; apart
                                         from what was received
    reset                                forgets the script, what was received and the job, and
                                         the cache; stops saturating
"""
import argparse
import base64
import hashlib
import http.client
import json
import select
import socket
import ssl
import threading
import time
import uuid

try:
    from .common import Double, Handler, serve, serve_tls
except ImportError:  # run as a script
    from common import Double, Handler, serve, serve_tls

WAIT = 120.0  # the longest a paused or held request waits for release
FAULT_WAIT = 60.0  # how long a request that times out gets no byte
FAULTS = ("drop", "429", "500", "404", "timeout")
RATE_LIMITED = {"error": {"message": "rate limited", "type": "rate_limit_error",
                          "code": "rate_limit_exceeded"}}
# A server's status with its message, as llama.cpp's server answers it: {"error": {"code",
# "message", "type"}}, the code the status.
STATUSES = {
    "500": {"error": {"code": 500, "type": "server_error",
                      "message": "tm failed: the chat template raised an exception"}},
    "404": {"error": {"code": 404, "type": "not_found_error",
                      "message": "tm serves no such model"}},
}
SUMMARISE = "drome: summarise"
SCOPE_MARKER = "drome-cache-scope: "
# The Model line's beginning: from fixes-5 (issue #148), and as area 1.7 first built it.
MODEL_LINES = ("drome: your drome alias is ", "drome: you are ")
BACKGROUND = "X-Tg-Background"  # the header of tg's own requests, when it keeps itself busy
LIGHT_MESSAGES = 3  # how many of a request's messages a light record keeps
# How an OpenAI-compatible server refuses a request too long for its window; the gateway reads
# the code (ARCHITECTURE.md, "Models").
TOO_LONG = {"error": {"message": "the request exceeds the model's maximum context length",
                      "type": "invalid_request_error", "param": "messages",
                      "code": "context_length_exceeded"}}
# How llama.cpp's server refuses it (fixes-13, issue #280): a 400 whose error's type the gateway
# reads.
TOO_LONG_LLAMA = {"error": {"code": 400, "message": "request (34087 tokens) exceeds the available "
                            "context size (32768 tokens), try increasing it", "n_ctx": 32768,
                            "n_prompt_tokens": 34087, "type": "exceed_context_size_error"}}
TOO_LONG_FORMS = {"openai": TOO_LONG, "llama.cpp": TOO_LONG_LLAMA}
# How llama.cpp's server answers a chat template that raised, as Qwen3.5's does on a request
# holding no user message (issue #281).
NO_USER = {"error": {"code": 500, "type": "server_error",
                     "message": "tm failed: the chat template raised an exception: "
                                "No user query found in messages."}}


def text_of(content):
    """A message's content as text: a string, or its text parts joined."""
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return content if isinstance(content, str) else ""


def is_scope_marker(message):
    """A system message that begins with drome's cache marker, "drome-cache-scope: <scope>": its
    whole content ("drome's API, from area 6.3"), or the first line of the one system message
    ("drome's API, for issues #111 to #113")."""
    return (isinstance(message, dict) and message.get("role") == "system"
            and text_of(message.get("content")).startswith(SCOPE_MARKER))


def scope_of(message):
    """The scope of the cache marker the message begins with, or None."""
    if not is_scope_marker(message):
        return None
    return text_of(message.get("content")).split("\n", 1)[0][len(SCOPE_MARKER):]


def unmarked(messages):
    """The messages without drome's cache marker: a leading marker message left out, or the
    marker's line and the blank line after it taken from the one system message."""
    messages = list(messages or [])
    if not messages or not is_scope_marker(messages[0]):
        return messages
    text = text_of(messages[0].get("content"))
    rest = text.split("\n", 1)[1] if "\n" in text else ""
    if rest.startswith("\n"):
        rest = rest[1:]
    if not rest:
        return messages[1:]
    return [dict(messages[0], content=rest)] + messages[1:]


def unnamed(messages):
    """The messages without drome's Model line, either of MODEL_LINES, when the one system message
    begins with it ("drome's API, from area 1.7"; fixes-5): its line and the blank line after it
    taken out, as unmarked takes the cache marker's."""
    messages = list(messages or [])
    first = messages[0] if messages and isinstance(messages[0], dict) else {}
    text = text_of(first.get("content"))
    if first.get("role") != "system" or not text.startswith(MODEL_LINES):
        return messages
    rest = text.split("\n", 1)[1] if "\n" in text else ""
    if rest.startswith("\n"):
        rest = rest[1:]
    if not rest:
        return messages[1:]
    return [dict(first, content=rest)] + messages[1:]


def is_summary(body):
    """A summary request: its first message, past any cache marker of drome's and the Model line
    after it, is a system message beginning "drome: summarise"."""
    msgs = unnamed(unmarked((body or {}).get("messages")))
    first = msgs[0] if msgs and isinstance(msgs[0], dict) else {}
    return first.get("role") == "system" and text_of(first.get("content")).startswith(SUMMARISE)


def block_keys(messages, salt=None):
    """The key of each block of a request, one block per message, each chained from the one
    before it and the first rooted in the salt, if any."""
    keys, prev = [], hashlib.sha256(b"salt:" + json.dumps(salt).encode()).hexdigest()
    for m in messages:
        data = json.dumps(m, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        prev = hashlib.sha256((prev + data).encode()).hexdigest()
        keys.append(prev)
    return keys


class PrefixCache:
    """Blocks held for ever, by key, each with the request that first stored it; a lookup counts
    how many leading blocks are held."""

    def __init__(self):
        self.held = {}

    def lookup(self, keys):
        n = 0
        for k in keys:
            if k not in self.held:
                break
            n += 1
        return n

    def owners(self, keys):
        return [self.held[k] for k in keys]

    def hold(self, keys, owner=None):
        for k in keys:
            self.held.setdefault(k, owner)


def chunk(delta, finish=None):
    return {"id": "tm", "object": "chat.completion.chunk", "created": 0, "model": "tm",
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}


def call_chunks(name, arguments, total=5, complete_at=4, call_id="call-1"):
    """A response calling `name`, in `total` chunks, the call's arguments complete at chunk
    `complete_at`: the role, the call's header, the arguments in pieces, empty deltas, and the
    finish. Chunks are numbered from 1."""
    if not 3 <= complete_at < total:
        raise ValueError("a call needs a role, a header and its arguments before its finish")
    text = json.dumps(arguments, separators=(",", ":"))
    pieces = complete_at - 2
    size = -(-len(text) // pieces)
    parts = [text[i * size:(i + 1) * size] for i in range(pieces)]
    out = [chunk({"role": "assistant"}),
           chunk({"tool_calls": [{"index": 0, "id": call_id, "type": "function",
                                  "function": {"name": name, "arguments": ""}}]})]
    out += [chunk({"tool_calls": [{"index": 0, "function": {"arguments": p}}]}) for p in parts]
    out += [chunk({}) for _ in range(total - 1 - complete_at)]
    out.append(chunk({}, "tool_calls"))
    return out


def calls_chunks(calls):
    """A response calling each of `calls`, {"name", "arguments", "id"}, in order: the role, then
    for each call its header and its arguments, then the finish."""
    out = [chunk({"role": "assistant"})]
    for i, c in enumerate(calls):
        out.append(chunk({"tool_calls": [{"index": i, "id": c["id"], "type": "function",
                                          "function": {"name": c["name"], "arguments": ""}}]}))
        out.append(chunk({"tool_calls": [{"index": i, "function": {
            "arguments": json.dumps(c.get("arguments") or {}, separators=(",", ":"))}}]}))
    out.append(chunk({}, "tool_calls"))
    return out


def usage_chunk(usage):
    """The last chunk of a response that reports its usage: no choices, as OpenAI sends it."""
    return {"id": "tm", "object": "chat.completion.chunk", "created": 0, "model": "tm",
            "choices": [], "usage": dict(usage, total_tokens=sum(usage.values()))}


def content_chunks(text):
    return [chunk({"role": "assistant"}), chunk({"content": text}), chunk({}, "stop")]


def frame(n, c):
    return f"id: {n}\ndata: {json.dumps(c, separators=(',', ':'))}\n\n".encode()


DONE = b"data: [DONE]\n\n"


def stream_bytes(chunks):
    """The whole stream a response is sent as: its numbered frames, then [DONE]."""
    return b"".join(frame(i, c) for i, c in enumerate(chunks, 1)) + DONE


def function_name(body, target):
    """The name drome gave the tool `target` among the request's tools. From area 11.1 a call of
    a server Tool is offered as `<tool>_<call>` (FS-879): a script's `target` is such a name
    itself, a call reference `<tool>.<call>`, or a Tool's name alone, which is its call of that
    name, as `probe-reads` is `probe-reads_probe-reads` (FUNCTIONAL-SPECS.md, 11.1, "How the
    earlier areas are read"); one of drome's own Tools, and a tool drome itself offers, is offered
    under its own name, as before. Where the request offers none of these, a call reference is
    sent as `<tool>_<call>` and any other target as it is, so that drome refuses what it did not
    offer."""
    names = [(t.get("function") or {}).get("name", "") for t in (body or {}).get("tools") or []]
    for name in names:
        if name == target or name.split("@")[0] == target:
            return name
    tool, dot, call = str(target).partition(".")
    tool = tool.split("@")[0]
    want = f"{tool}_{call if dot else tool}"
    for name in names:
        head, sep, rest = name.partition("_")
        if sep and f"{head.split('@')[0]}_{rest}" == want:
            return name
    return want if dot else target


class Model(Double):
    def __init__(self):
        super().__init__()
        self.steps, self.final, self.by, self.cycle = [], "done", "assistant", False
        self.numbered, self.finals = False, 0
        self.routes, self.route_finals = [], {}
        self.pauses, self.cuts, self.holds = {}, {}, {}
        self.rejects = {}
        self.faults, self.every_fault, self.usage = {}, None, None
        self.summaries = 0
        self.require_user, self.delay = False, 0.0
        self.open, self.most = 0, 0  # requests open now, and the most at once (area 3.5)
        self.nonce = uuid.uuid4().hex[:12]
        self.released = threading.Event()
        self.waits = {}  # a wait step's name: the gate its requests wait at
        # tg (area 6.3): the prefix cache, the bare one beside it, and saturation
        self.caching, self.light = False, False
        self.cache, self.bare = PrefixCache(), PrefixCache()
        self.port = None
        self.saturation = None  # the Event that stops tg's own requests, while it is saturated
        self.workers, self.busy, self.served, self.pace = 0, 0, 0, 0.02
        self.slow = None  # the seconds between two chunks of a response, when set (issue #129)
        self.tls_port = None
        # GET /models (area 5.10): what it answers, when a scenario sets it, and each request
        self.listing, self.listings = None, []

    def gate(self, name):
        """The gate of the wait `name`; the caller holds the lock."""
        return self.waits.setdefault(name, threading.Event())

    def control(self, path, body):
        with self.lock:
            if path == "script":
                self.steps = list(body.get("steps") or [])
                self.final = body.get("final", "done")
                self.by = body.get("by", "assistant")
                self.cycle = bool(body.get("cycle"))
                self.numbered = bool(body.get("numbered"))
                self.routes = [dict(r) for r in body.get("routes") or []]
                if any(not r.get("match") and not r.get("user") for r in self.routes):
                    raise ValueError("every route needs a text or a user to match")
                return {}
            if path == "route":
                if not body.get("match") and not body.get("user"):
                    raise ValueError("a route needs a text or a user to match")
                self.routes.append(dict(body))
                return {}
            if path == "fault":
                fault = body["fault"]
                if fault not in FAULTS:
                    raise ValueError(f"no fault {fault!r}: {FAULTS}")
                if body.get("every"):
                    self.every_fault = fault
                for n in body.get("requests") or []:
                    self.faults[int(n)] = fault
                return {}
            if path == "usage":
                self.usage = {"prompt_tokens": int(body["prompt_tokens"]),
                              "completion_tokens": int(body.get("completion_tokens", 0))}
                return {}
            if path == "pause":
                self.pauses[int(body["request"])] = int(body["after"])
                self.released.clear()
                return {}
            if path == "cut":
                self.cuts[int(body["request"])] = int(body["after"])
                return {}
            if path == "hold":
                # Holding a request again while it waits keeps its gate, so a release still
                # reaches it.
                n = int(body["request"])
                if n not in self.holds or self.holds[n].is_set():
                    self.holds[n] = threading.Event()
                return {}
            if path == "reject":
                form = body.get("form", "openai")
                if form not in TOO_LONG_FORMS:
                    raise ValueError(f"no form {form!r}: {sorted(TOO_LONG_FORMS)}")
                self.rejects[int(body["step"])] = [int(body.get("times", 1)), form]
                return {}
            if path == "requireuser":
                self.require_user = bool(body.get("on", True))
                return {}
            if path == "delay":
                seconds = float(body.get("seconds", 0))
                if seconds < 0:
                    raise ValueError("a delay is not negative")
                self.delay = seconds
                return {}
            if path == "open":
                return {"open": self.open, "most": self.most}
            if path == "cache":
                self.caching = bool(body.get("on", True))
                return {}
            if path == "light":
                self.light = bool(body.get("on", True))
                return {}
            if path == "load":
                return {"workers": self.workers, "busy": self.busy, "served": self.served}
            if path == "models":
                ids = body.get("ids")
                self.listing = {"ids": None if ids is None else [str(i) for i in ids],
                                "status": int(body.get("status", 200)), "body": body.get("body")}
                return {}
            if path == "listings":
                return {"listings": list(self.listings)}
            if path == "slow":
                seconds = float(body["seconds"])
                if seconds <= 0:
                    raise ValueError("a slow stream waits a positive number of seconds")
                self.slow = seconds
                return {}
        if path == "tls":
            with self.lock:
                port = self.tls_port
            if port is None:
                port = serve_tls(self, ModelHandler, body["cert"], body["key"])
                with self.lock:
                    self.tls_port = port
            return {"port": port}
        if path == "saturate":
            self.saturate(int(body.get("workers", 8)), float(body.get("pace", 0.02)))
            return {}
        if path == "unsaturate":
            self.unsaturate()
            return {}
        with self.lock:
            if path == "release":
                if body and body.get("user") is not None:
                    for e in self.received:
                        gate = self.holds.get(e.get("n"))
                        if gate and (e.get("body") or {}).get("user") == body["user"]:
                            gate.set()
                    return {}
                if body and body.get("wait") is not None:
                    self.gate(body["wait"]).set()
                    return {}
                self.released.set()
                for gate in list(self.holds.values()) + list(self.waits.values()):
                    gate.set()
                return {}
            if path == "reset":
                self.steps, self.final, self.by, self.cycle = [], "done", "assistant", False
                self.numbered, self.finals = False, 0
                self.routes, self.route_finals = [], {}
                for gate in list(self.holds.values()) + list(self.waits.values()):
                    gate.set()
                self.pauses, self.cuts, self.holds, self.waits = {}, {}, {}, {}
                self.rejects, self.summaries = {}, 0
                self.faults, self.every_fault, self.usage = {}, None, None
                self.require_user, self.delay, self.most = False, 0.0, self.open
                self.slow = None
                self.listing, self.listings = None, []
                self.released.set()
                self.caching, self.light = False, False
                self.cache, self.bare = PrefixCache(), PrefixCache()
        if path == "reset":
            self.unsaturate()
        return super().control(path, body)

    # --- tg: the prefix cache, and saturation

    def cached(self, body, owner=None):
        """What the prefix cache, and the bare one, make of a request: {"cached", "hit", "owners",
        "bare"}, or {} with the cache off; "owners" are the requests that first stored the blocks
        it hit, by number, None for tg's own. Its blocks are then held, as `owner`'s where they
        were not yet, unless it asks for no reuse. Called with the lock held."""
        if not self.caching:
            return {}
        messages = list(body.get("messages") or [])
        keys = block_keys(messages, body.get("cache_salt"))
        bare = block_keys(unmarked(messages))
        reuse = body.get("cache_prompt") is not False
        hit = self.cache.lookup(keys) if reuse else 0
        out = {"cached": hit > 0, "hit": hit, "owners": self.cache.owners(keys[:hit]),
               "bare": self.bare.lookup(bare)}
        if reuse:
            self.cache.hold(keys, owner)
        self.bare.hold(bare, owner)
        return out

    def record_served(self, entry, body):
        """Records a request, through the cache, under one hold of the lock, so that the number
        its blocks are held under is the one it is recorded with."""
        with self.lock:
            entry.update(self.cached(body, len(self.received) + 1))
            return self.recorded(entry)

    def saturate(self, workers, pace):
        """`workers` threads of tg's own, each sending it requests until unsaturate()."""
        self.unsaturate()
        if not self.port:
            raise ValueError("tg does not know its own port yet")
        stop = threading.Event()
        with self.lock:
            self.saturation, self.workers, self.pace = stop, workers, pace
        for _ in range(workers):
            threading.Thread(target=self.keep_busy, args=(stop,), daemon=True).start()

    def unsaturate(self):
        with self.lock:
            stop, self.saturation, self.workers = self.saturation, None, 0
        if stop:
            stop.set()

    def keep_busy(self, stop):
        """One worker: a request of random messages, answered in full, and again, until `stop`."""
        while not stop.is_set():
            body = {"model": "tm", "stream": True, "cache_salt": uuid.uuid4().hex,
                    "messages": [{"role": "system", "content": f"background {uuid.uuid4().hex}"},
                                 {"role": "user", "content": uuid.uuid4().hex * 8}]}
            with self.lock:
                self.busy += 1
            try:
                conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
                conn.request("POST", "/v1/chat/completions", json.dumps(body),
                             {"Content-Type": "application/json", BACKGROUND: "1"})
                conn.getresponse().read()
                conn.close()
                with self.lock:
                    self.served += 1
            except OSError:
                stop.wait(0.1)
            finally:
                with self.lock:
                    self.busy -= 1

    def background(self, handler, body):
        """A request of tg's own: through the cache, so that it churns, and three chunks paced
        apart, recorded nowhere."""
        with self.lock:
            self.cached(body)
        chunks = content_chunks("background")
        handler.close_connection = True
        try:
            handler.send_response(200)
            handler.send_header("Content-Type", "text/event-stream")
            handler.send_header("Connection", "close")
            handler.end_headers()
            for i, c in enumerate(chunks, 1):
                handler.wfile.write(frame(i, c))
                handler.wfile.flush()
                time.sleep(self.pace)
            handler.wfile.write(DONE)
            handler.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def light_body(self, body):
        """The body with only its first messages, and how many it had."""
        out = {k: v for k, v in body.items() if k not in ("messages", "tools")}
        messages = body.get("messages") or []
        out["messages"] = messages[:LIGHT_MESSAGES]
        out["messageCount"] = len(messages)
        return out

    def route_of(self, raw, body=None):
        """The index of the first route whose text the request's bytes hold, or whose user is
        the request's `user`, or None."""
        user = (body or {}).get("user") if isinstance(body, dict) else None
        with self.lock:
            for i, r in enumerate(self.routes):
                if r.get("user") is not None:
                    if user is not None and r["user"] == user:
                        return i
                elif r["match"].encode() in raw:
                    return i
        return None

    def usage_of(self, route):
        """What a whole response reports as its usage: its route's, or the one set for all."""
        with self.lock:
            if route is not None and self.routes[route].get("usage"):
                u = self.routes[route]["usage"]
                return {"prompt_tokens": int(u["prompt_tokens"]),
                        "completion_tokens": int(u.get("completion_tokens", 0))}
            return self.usage

    def _route(self, n):
        """Request n's route; the caller holds the lock."""
        return self.received[n - 1].get("route") if 0 < n <= len(self.received) else None

    def _script(self, route):
        """(steps, by, cycle) of a route, or of the script itself for None."""
        if route is None:
            return self.steps, self.by, self.cycle
        r = self.routes[route]
        return list(r.get("steps") or []), r.get("by", "assistant"), bool(r.get("cycle"))

    def _step(self, body, n):
        """Request n's step; the caller holds the lock."""
        route = self._route(n)
        by = self._script(route)[1]
        if by == "request":
            return sum(1 for e in self.received[:n - 1]
                       if e.get("route") == route and not e.get("summary")
                       and not e.get("rejected") and not e.get("fault"))
        return sum(1 for m in (body or {}).get("messages") or [] if m.get("role") == "assistant")

    def step_of(self, body, n):
        with self.lock:
            return self._step(body, n)

    def fault_of(self, n):
        with self.lock:
            return self.faults.get(n) or self.every_fault

    def rejected(self, step):
        """The form of the rejection scripted at `step`, once for each, or None."""
        with self.lock:
            left = self.rejects.get(step)
            if left and left[0] > 0:
                left[0] -= 1
                return left[1]
            return None

    def opened(self):
        with self.lock:
            self.open += 1
            self.most = max(self.most, self.open)

    def closed(self):
        with self.lock:
            self.open -= 1

    def final_text(self, route=None):
        """The final answer's text; numbered, the k-th one given is "<final> <k>", counted for
        each route apart. The caller holds the lock."""
        if route is not None:
            r = self.routes[route]
            if not r.get("numbered"):
                return r.get("final", "done")
            self.route_finals[route] = self.route_finals.get(route, 0) + 1
            return f"{r.get('final', 'done')} {self.route_finals[route]}"
        if not self.numbered:
            return self.final
        self.finals += 1
        return f"{self.final} {self.finals}"

    def summary_text(self):
        with self.lock:
            self.summaries += 1
            return f"summary {self.summaries} of tm {self.nonce}"

    def _spec(self, step, route):
        """The script's step `step` for `route`, or None past its end; the caller holds the lock."""
        steps, _, cycle = self._script(route)
        if cycle and steps:
            return steps[step % len(steps)]
        return steps[step] if step < len(steps) else None

    def wait_of(self, body, n):
        """The gate request `n` waits at before its response is chosen, if its step is a wait."""
        with self.lock:
            spec = self._spec(self._step(body, n), self._route(n))
            if isinstance(spec, dict) and "wait" in spec:
                return spec["wait"], self.gate(spec["wait"])
        return None, None

    def chunks_for(self, body, n=1):
        """The step of request `n`, its chunks, and the tool calls they make. A wait step, once
        released, answers with its `then`, or with the final answer."""
        with self.lock:
            step = self._step(body, n)
            route = self._route(n)
            spec = self._spec(step, route)
            if spec is not None and "wait" in spec:
                spec = spec.get("then")
            if spec is None:
                spec = {"content": self.final_text(route)}
        if "chunks" in spec:
            return step, spec["chunks"], []
        calls = [spec["call"]] if "call" in spec else spec.get("calls")
        if calls:
            sent = [{"id": c.get("id") or f"call-{n}-{i}", "name": function_name(body, c["name"]),
                     "arguments": c.get("arguments") or {}} for i, c in enumerate(calls)]
            if "call" in spec:
                return step, call_chunks(sent[0]["name"], sent[0]["arguments"],
                                         call_id=sent[0]["id"]), sent
            return step, calls_chunks(sent), sent
        return step, content_chunks(spec.get("content", self.final)), []


class ModelHandler(Handler):
    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            d = self.double
            with d.lock:
                listing = d.listing
            if listing is None:
                status, answer = 200, {"object": "list", "data": [{"id": "tm", "object": "model"}]}
            else:
                status = listing["status"]
                if listing["body"] is not None:
                    answer = listing["body"]
                elif status >= 300:
                    answer = {"error": {"code": status, "message": f"tm answers {status}"}}
                else:
                    answer = {"object": "list",
                              "data": [{"id": i, "object": "model"} for i in listing["ids"] or []]}
            with d.lock:
                d.listings.append({"n": len(d.listings) + 1, "at": time.time(), "path": self.path,
                                   "authorization": self.headers.get("Authorization"),
                                   "headers": [[k, v] for k, v in self.headers.items()],
                                   "status": status, "body": answer})
            self.send_json(status, answer)
        else:
            self.send_json(404, {"error": f"no endpoint {self.path}"})

    def do_POST(self):
        self.double.port = self.server.server_address[1]  # for tg's own requests, saturated
        if self.handle_control():
            return
        if not self.path.rstrip("/").endswith("/chat/completions"):
            self.send_json(404, {"error": f"no endpoint {self.path}"})
            return
        raw = self.body()
        try:
            body = json.loads(raw)
        except ValueError:
            self.send_json(400, {"error": {"message": "the body is not JSON"}})
            return
        d = self.double
        if self.headers.get(BACKGROUND):
            d.background(self, body)
            return
        d.opened()
        try:
            self.chat(d, raw, body)
        finally:
            d.closed()

    def chat(self, d, raw, body):
        """Answers one request of drome's: recorded, then a fault, a refusal or the stream."""
        with d.lock:
            light, load = d.light, (d.busy if d.saturation else None)
        entry = {"body": d.light_body(body) if light else body, "bytes": len(raw),
                 "summary": is_summary(body), "authorization": self.headers.get("Authorization"),
                 "sent": 0, "completed": False, "route": None, "arrivedAt": time.time()}
        if not light:
            entry.update(raw=base64.b64encode(raw).decode(), log=d.log.snapshot())
        if load is not None:
            entry["load"] = load
        n = d.record_served(entry, body)
        with d.lock:
            gate = d.holds.get(n)
            pause, cut = d.pauses.get(n), d.cuts.get(n)
            slow = d.slow
        if gate is not None:
            gate.wait(WAIT)
        entry["route"] = d.route_of(raw, body)
        usage = d.usage_of(entry["route"])
        fault = None if entry["summary"] else d.fault_of(n)
        if fault:
            entry["fault"] = fault
            self.meet(fault)
            return
        with d.lock:
            require_user, delay = d.require_user, d.delay
        if require_user and not any(m.get("role") == "user" for m in body.get("messages") or []):
            # Recorded as a fault, so that it is no step of the script (issue #281).
            entry.update(fault="no-user", refused=True)
            self.send_json(500, NO_USER, {"Connection": "close"})
            return
        # Chosen after a hold, so a scenario may script the response while the request waits.
        if entry["summary"]:
            step, chunks, sent = None, content_chunks(d.summary_text()), []
        else:
            step = d.step_of(body, n)
            form = d.rejected(step)
            if form:
                entry.update(step=step, rejected=True, form=form)
                self.send_json(400, TOO_LONG_FORMS[form])
                return
            name, wait = d.wait_of(body, n)
            if wait is not None:
                entry["wait"] = name
                wait.wait(WAIT)
            step, chunks, sent = d.chunks_for(body, n)
        if entry["route"] is not None:
            with d.lock:
                delay = float(d.routes[entry["route"]].get("delay", delay) or 0)
        if delay:
            entry["delayed"] = delay
            time.sleep(delay)
        if usage:
            chunks = list(chunks) + [usage_chunk(usage)]
        entry.update(step=step, chunks=chunks, tool_calls=sent)
        if not body.get("stream"):
            self.send_json(400, {"error": {"message": "tm only streams"}})
            return
        self.close_connection = True
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            for i, c in enumerate(chunks, 1):
                self.wfile.write(frame(i, c))
                self.wfile.flush()
                entry["sent"] = i
                if cut is not None and i >= cut:
                    return
                if pause is not None and i >= pause:
                    d.released.wait(WAIT)
                    pause = None
                if slow and i < len(chunks) and self.closed_within(slow):
                    entry.update(closed=True, closedAt=time.time())
                    return
            self.wfile.write(DONE)
            self.wfile.flush()
            entry.update(completed=True, doneAt=time.time())
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            entry["broken"] = True
            if slow:
                entry.update(closed=True, closedAt=time.time())

    def closed_within(self, seconds):
        """Waits `seconds`, watching the connection: True as soon as the client has closed it, which
        a request fully read leaves it nothing else to do on it."""
        sock = self.connection
        deadline = time.time() + seconds
        while True:
            left = deadline - time.time()
            if left <= 0:
                return False
            try:
                readable, _, _ = select.select([sock], [], [], min(left, 0.2))
            except (OSError, ValueError):
                return True
            if not readable:
                continue
            try:
                if isinstance(sock, ssl.SSLSocket):
                    data = sock.recv(1)
                else:
                    data = sock.recv(1, socket.MSG_PEEK)
            except ssl.SSLWantReadError:
                continue
            except OSError:
                return True
            if not data:
                return True
            time.sleep(min(left, 0.2))  # bytes the client sent after its request: not a close


    def meet(self, fault):
        """A fault in place of a response: no byte and a closed connection, a 429, a server's
        status with its message, or silence."""
        self.close_connection = True
        if fault == "429":
            self.send_json(429, RATE_LIMITED, {"Connection": "close"})
            return
        if fault in STATUSES:
            self.send_json(int(fault), STATUSES[fault], {"Connection": "close"})
            return
        if fault == "timeout":
            threading.Event().wait(FAULT_WAIT)
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=0)
    a = p.parse_args()
    serve(Model(), ModelHandler, a.port)


if __name__ == "__main__":
    main()
