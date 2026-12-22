# SPDX-License-Identifier: Apache-2.0
"""Areas 9.3's and 9.4's support: the owner, and the session driving drome for them, join a
conversation, leave it, post to it and follow it, through the API, the CLI and the MCP server
(BEHAVIOUR-SPECS.md, 9.3 and 9.4; ARCHITECTURE.md, "drome's API, from area 9.3" and "from area
9.4").

- **Who is who.** `owner` is the tests' own user, the user drome runs as (area 5.9). **The
  session** is the owner calling through drome's MCP server. `member-1` is `person-1` of the test
  machine, a member of `default` who is not the owner, as area 5.9 makes it, but of `default`.
- **The surfaces.** "Through the API" is the Python client as the owner, which marks nothing, so
  its requests are `api`: `join(name, session=False)`, `leave(name, session=False)`, `post(name,
  text)`, `messages(name, after=0, wait=None)`. "Through the CLI" runs `drome --socket <socket>
  join|leave|post|messages …` as the owner (support/outside.py, cli); "through the MCP server"
  starts `drome --socket <socket> mcp` as the owner and calls its tool `join`, `leave`, `post` or
  `messages` (support/frontdoor.py, Mcp).
- **`as` through the MCP server** (area 9.4): `join`, `leave` and `post` take `as`, `owner` or
  `session`; left out, they act as the session's, as in area 9.3. A call that names `as`, or any
  `join`, is area 9.4's; a `leave` or `post` that leaves it out is area 9.3's.
- **What a surface answered** is kept as {"surface", "refused", "answer", "status"}: the API's
  JSON, or a refusal's {"error", "reasons", "body"}; the CLI exits 1 on a refusal, MCP marks it
  `isError`, the API raises the client's Refused. A surface that answers no JSON, or a usage
  error, is not the area built: the step says so, as not implemented. The one exception is a
  refusal the MCP server makes itself, `bad-as` (area 9.4): its text is kept as {"text"}.
- **Who is joined** is the `joined` of `conversation(name)`, `[{"as", "since"}]`, and what was
  recorded its `joins`, `[{"as", "action", "surface", "at"}]`. A drome that gives neither is not
  the area built.
"""
import json
import threading
import time

from support import agora as ag
from support import answerers, frontdoor
from support import outside as oa

OWNER = "owner"
SESSION = "session"
MEMBER = "member-1"
MEMBER_USER = answerers.PERSON_1
API, CLI, MCP = "the API", "the CLI", "the MCP server"
SURFACES = (API, CLI, MCP)
MARKS = {API: "api", CLI: "cli", MCP: "mcp"}     # what drome records each surface as
READ_GRACE = 1.5    # how long a held read is given to reach drome before anything is posted
AREAS = {"9.3": "the owner in a conversation", "9.4": "the owner and the session join through MCP"}


def not_built(w, area="9.3"):
    return "" if area in w.areas_built() else (
        f"not implemented: drome's build does not list area {area}, {AREAS[area]}; ")


def area_of(tool, as_):
    """The area a call of the MCP server's `tool` belongs to: any `join`, or one naming `as`, is
    9.4's."""
    return "9.4" if tool == "join" or as_ is not None else "9.3"


def acting(as_):
    """Who a call through the MCP server acts as: `as`, the session's when left out."""
    return SESSION if as_ is None else as_


def state(w):
    """What the steps note: every join, leave and post asked for, in order, with its answer; the
    reads made; the MCP server's tools."""
    return ag.state(w).setdefault("people", {"asked": [], "reads": [], "tools": None})


def text(w, marker):
    return f"A message of a behaviour test of drome holding {w.marker(marker)}."


# --- what each surface answered


def from_cli(w, command, got):
    if got["json"] is None or got["status"] not in (0, 1):
        raise AssertionError(f"{not_built(w)}`drome {command}` exited {got['status']} and printed "
                             f"{got['stdout'][-300:]!r}, not the API's JSON answer: "
                             f"{got['stderr'].strip()[-300:]!r}")
    return {"surface": CLI, "refused": got["status"] != 0, "answer": got["json"],
            "status": got["status"]}


def from_mcp(w, tool, got, area="9.3"):
    """From area 9.4, a refusal the MCP server makes itself, `bad-as`, may be text alone: kept as
    {"text"}, for the step to read the code in it."""
    if got["json"] is None:
        if area == "9.4" and got["isError"] and got["text"].strip():
            return {"surface": MCP, "refused": True, "answer": {"text": got["text"]}, "status": None}
        raise AssertionError(f"{not_built(w, area)}the MCP tool {tool} answered "
                             f"{got['text'][-300:]!r}, not the API's JSON answer")
    return {"surface": MCP, "refused": bool(got["isError"]), "answer": got["json"], "status": None}


def from_api(w, method, *args, **kwargs):
    """The client's `method`, as the owner: its answer, or its refusal."""
    from doubles.common import plain
    drome = w.api.drome
    fn = getattr(w.api.raw, method, None)
    if fn is None:
        raise AssertionError(f"{not_built(w)}the client has no {method}()")
    try:
        return {"surface": API, "refused": False, "answer": plain(fn(*args, **kwargs)), "status": None}
    except drome.Refused as e:
        return {"surface": API, "refused": True, "status": getattr(e, "status", None),
                "answer": {"error": e.error, "reasons": plain(e.reasons),
                           "body": plain(getattr(e, "body", None))}}
    except drome.NotReachable as e:
        raise AssertionError(f"drome not reachable: {method}(): {e}") from None
    except TypeError as e:
        raise AssertionError(f"{not_built(w)}the client's {method}() does not take what area 9.3 "
                             f"gives it: {e}") from None


def from_member(w, method, *args, **kwargs):
    """The client's `method`, as `member-1`, in a process of that user's (support/answerers.py)."""
    got = answerers.call(w.drome.socket, MEMBER_USER, method, *args, **kwargs)
    if "refused" in got:
        r = got["refused"]
        return {"surface": API, "refused": True, "status": r.get("status"),
                "answer": {"error": r.get("error"), "reasons": r.get("reasons"), "body": r.get("body")}}
    return {"surface": API, "refused": False, "answer": got.get("ok"), "status": None}


def cli(w, *args):
    return from_cli(w, args[0], oa.cli(w, OWNER, *args))


def mcp_server(w, **kwargs):
    return frontdoor.Mcp([*oa.prefix(w, OWNER), "--socket", str(w.drome.socket), "mcp"], **kwargs)


def mcp_tools(w):
    """The tools `drome mcp`, started as the owner, lists: {name: its definition}."""
    server = mcp_server(w)
    try:
        server.start()
        return dict(server.tools or {})
    finally:
        server.stop()


def mcp_call(w, tool, arguments, as_=None):
    """One call of the MCP server's `tool`, on a `drome mcp` started as the owner for it alone;
    `as_`, when given, is the call's `as`."""
    area = area_of(tool, as_)
    if as_ is not None:
        arguments = dict(arguments, **{"as": as_})
    server = mcp_server(w)
    try:
        server.start()
        if tool not in (server.tools or {}):
            raise AssertionError(f"{not_built(w, area)}the MCP server offers no tool {tool}; it offers "
                                 f"{sorted(server.tools or {})}")
        return from_mcp(w, tool, server.call(tool, arguments), area)
    finally:
        server.stop()


def code_of(got):
    """The error code a refusal names, read from its answer."""
    a = got.get("answer")
    if isinstance(a, dict):
        if isinstance(a.get("error"), str):
            return a["error"]
        body = a.get("body")
        if isinstance(body, dict) and isinstance(body.get("error"), str):
            return body["error"]
    return None


def refused_with(got, code):
    """Whether `got` is a refusal naming `code`, as the error or anywhere in its answer."""
    return bool(got["refused"]) and (code_of(got) == code or
                                     code in json.dumps(got["answer"], ensure_ascii=False))


def ok(w, got, what):
    """`got`, which must not be a refusal."""
    if got["refused"]:
        raise AssertionError(f"{not_built(w)}{got['surface']} refused {what}: {got['answer']!r}")
    return got["answer"]


def asked(w, kind, who, surface, got, **more):
    entry = dict(kind=kind, who=who, surface=surface, got=got, **more)
    state(w)["asked"].append(entry)
    return entry


def last(w, kind):
    found = [a for a in state(w)["asked"] if a["kind"] == kind]
    if not found:
        raise AssertionError(f"the scenario asked for no {kind} before this step")
    return found[-1]


# --- joining and leaving


def join(w, conversation, surface, session=False, as_=None):
    """The owner's join, or the session's when `session`, asked through the CLI or the API; through
    the MCP server, as `as_`, the session's when left out (area 9.4)."""
    if surface == CLI:
        got = cli(w, "join", conversation, *(["--session"] if session else []))
    elif surface == API:
        got = from_api(w, "join", conversation, session=session)
    elif surface == MCP:
        got = mcp_call(w, "join", {"conversation": conversation}, as_)
        return asked(w, "join", acting(as_), surface, got, conversation=conversation, as_=as_)
    else:
        raise AssertionError(f"the scenario has no surface {surface}: {', '.join(SURFACES)}")
    return asked(w, "join", SESSION if session else OWNER, surface, got, conversation=conversation)


def member_join(w, conversation, session=False):
    """`member-1`'s join, for themself or for the session, through the client."""
    ensure_member(w)
    got = from_member(w, "join", conversation, session=session)
    return asked(w, "join", MEMBER, API, got, conversation=conversation, session=session)


def leave(w, conversation, surface, session=False, as_=None):
    """The owner's leave, or the session's; through the MCP server, as `as_`, the session's when
    left out."""
    if surface == CLI:
        got = cli(w, "leave", conversation, *(["--session"] if session else []))
    elif surface == API:
        got = from_api(w, "leave", conversation, session=session)
    elif surface == MCP:
        got = mcp_call(w, "leave", {"conversation": conversation}, as_)
        return asked(w, "leave", acting(as_), surface, got, conversation=conversation, as_=as_)
    else:
        raise AssertionError(f"the scenario has no surface {surface}: {', '.join(SURFACES)}")
    return asked(w, "leave", SESSION if session else OWNER, surface, got, conversation=conversation)


def joined_by_owner(w, conversation, session=False):
    """A Given's join, through the API: drome must make it."""
    ok(w, join(w, conversation, API, session=session)["got"],
       f"the join of the {'session' if session else 'owner'} to {conversation}")


def left_by_owner(w, conversation, session=False):
    ok(w, leave(w, conversation, API, session=session)["got"],
       f"the leave of the {'session' if session else 'owner'} from {conversation}")


def ensure_member(w):
    """`member-1`, a member of `default` who may declare Jobs, and not the owner: drome started
    again with the owner named, if it was not yet (area 9.1's readers)."""
    w.members_with({MEMBER_USER: (["Job"], [], None)})


# --- posting


def post(w, who, conversation, body, surface, as_=None):
    """`who`'s post of `body` to `conversation` through `surface`: the owner's through the CLI or
    the API, the session's through the MCP server with `as` left out, and the owner's through it
    with `as_` (area 9.4), `owner` or what the scenario names. Notes when it was asked, the wall
    clock just before it, as `at`, and the same moment on `time.monotonic()`, as `mono`, for a
    duration measured in this process alone (BS-415), which a step of the clock cannot move."""
    at, mono = time.time(), time.monotonic()
    if who == OWNER and surface == CLI and as_ is None:
        got = cli(w, "post", conversation, body)
    elif who == OWNER and surface == API and as_ is None:
        got = from_api(w, "post", conversation, body)
    elif surface == MCP and (who, as_ is None) in ((SESSION, True), (OWNER, False)):
        got = mcp_call(w, "post", {"conversation": conversation, "text": body}, as_)
    else:
        raise AssertionError(f"the owner posts through the CLI or the API, or through the MCP server "
                             f"with as, and the session through the MCP server: not {who} through "
                             f"{surface}{f' as {as_}' if as_ else ''}")
    return asked(w, "post", who, surface, got, conversation=conversation, text=body, at=at, mono=mono,
                 as_=as_)


def posted(w, who, conversation, body, surface, as_=None):
    """A post drome must take."""
    entry = post(w, who, conversation, body, surface, as_)
    ok(w, entry["got"], f"the post of {who} to {conversation}")
    return entry


# --- what drome lists


def record(w, conversation):
    return ag.conversation_record(w, conversation)


def joined(w, conversation):
    """The `joined` of `conversation(name)`: [{"as", "since"}]."""
    got = record(w, conversation)
    j = got.get("joined")
    if not isinstance(j, list):
        raise AssertionError(f"{not_built(w)}client.conversation({conversation}) lists no one under "
                             f"\"joined\": {got!r}")
    return j


def joins(w, conversation):
    """The `joins` of `conversation(name)`: [{"as", "action", "surface", "at"}], oldest first."""
    got = record(w, conversation)
    j = got.get("joins")
    if not isinstance(j, list):
        raise AssertionError(f"{not_built(w)}client.conversation({conversation}) records nothing "
                             f"under \"joins\": {got!r}")
    return j


def asked_lately(w):
    """What the last join or leave was answered, for a failure to show."""
    found = [a for a in state(w)["asked"] if a["kind"] in ("join", "leave")]
    if not found:
        return ""
    a = found[-1]
    return (f"; the last {a['kind']}, of {a['who']} through {a['surface']}, was answered "
            f"{'a refusal ' if a['got']['refused'] else ''}{a['got']['answer']!r}")


def messages_held(w, conversation):
    """The messages the owner reads of `conversation` through the client (area 9.1)."""
    return ag.listed(w, conversation)


def holding(w, msgs, marker):
    value = w.marker(marker)
    return [m for m in msgs if value in str(m.get("text") or "")]


# --- following a conversation


def messages_args(surface, conversation, after, seconds):
    if surface == CLI:
        return ["messages", conversation, "--after", str(after), "--wait", str(seconds)]
    return {"conversation": conversation, "after": after, "wait": seconds}


class Reader:
    """A read of `conversation` after `after`, held up to `seconds`, through `surface` as the
    owner, in a thread of its own: started, it notes `time.monotonic()` just before the read was
    sent and just after it was answered, which a step of the machine's clock cannot move. The MCP
    server is started first, so that its start is not timed."""

    def __init__(self, w, surface, conversation, after, seconds):
        self.w, self.surface = w, surface
        self.conversation, self.after, self.seconds = conversation, after, seconds
        self.got = self.error = self.started = self.ended = None
        self.server = None
        if surface == MCP:
            self.server = frontdoor.Mcp([*oa.prefix(w, OWNER), "--socket", str(w.drome.socket), "mcp"],
                                        wait=seconds + 60)
            try:
                self.server.start()
            except AssertionError:
                self.server.stop()
                raise
            if "messages" not in (self.server.tools or {}):
                self.server.stop()
                raise AssertionError(f"{not_built(w)}the MCP server offers no tool messages; it "
                                     f"offers {sorted(self.server.tools or {})}")
        elif surface != CLI:
            raise AssertionError(f"a reader follows through the CLI or the MCP server, not {surface}")
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        args = messages_args(self.surface, self.conversation, self.after, self.seconds)
        try:
            self.started = time.monotonic()
            if self.surface == CLI:
                raw = frontdoor.cli(oa.prefix(self.w, OWNER), self.w.drome.socket, *args,
                                    timeout=self.seconds + 60)
                self.ended = time.monotonic()
                self.got = from_cli(self.w, "messages", raw)
            else:
                raw = self.server.call("messages", args)
                self.ended = time.monotonic()
                self.got = from_mcp(self.w, "messages", raw)
        except AssertionError as e:
            self.error = str(e)
        except Exception as e:  # noqa: BLE001 - kept for the step to report
            self.error = f"{type(e).__name__}: {e}"

    def start(self):
        self.thread.start()
        return self

    def outcome(self, timeout):
        self.thread.join(timeout)
        if self.server:
            self.server.stop()
        if self.thread.is_alive():
            raise AssertionError(f"the read of {self.conversation} through {self.surface} had not "
                                 f"answered after {timeout:.0f} s")
        if self.error:
            raise AssertionError(self.error)
        return self


def read_messages(got, w, surface):
    """The messages a read answered: its "messages", which must be a list."""
    a = ok(w, got, "the read of the messages")
    msgs = a.get("messages") if isinstance(a, dict) else None
    if not isinstance(msgs, list):
        raise AssertionError(f"{not_built(w)}{surface} answered the read {a!r}, not {{\"messages\": [...]}}")
    return msgs
