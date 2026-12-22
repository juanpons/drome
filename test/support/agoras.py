# SPDX-License-Identifier: Apache-2.0
"""Areas 10.9 to 10.11's support: the agora as a service of its own, the test agora a
Conversation names, and what drome sends it (BEHAVIOUR-SPECS.md, 10.9 to 10.11; ARCHITECTURE.md,
"The agora, from areas 10.9 to 10.11").

- **The binary** is `AGORA_BIN`, else `agora` beside the drome under test, where its build puts
  it ("drome's own agora is the `agora` binary found beside `drome`"). With none there, a step
  fails as not implemented, before it starts anything.
- **A service** is `agora serve --http 127.0.0.1:<port> --state <a directory of the scenario's>`,
  at a port the system gave a moment before, tried again at another if the start fails. Its
  participants are made with `agora participant add` **before it is started**, each token read
  from that command's standard output; the specs do not say a running service takes one made
  beside it, so no step relies on it. Its endpoint is under `/mcp` (FS-814), and it has
  started once it answers a participant's `server/discover` there.
- **A participant's call** is the test's own MCP client (support/tool_client.py) with its token
  as the bearer: {"status", "result", "refused", "text", "structured", "message"}. `refused` is
  the first word of an error result's text ("a refusal is an `isError` result whose text begins
  with that word").
- **"The agora"** of area 10.9 has `root` (`--admin`), `ana`, `ben` and `d1` (`--vouches`), and
  `c1`, which `root` created and the other three joined. The scenario's own drome is stopped
  first: area 10.9 is the service with no drome.
- **"A test agora"** of areas 10.10 and 10.11 is a service with the recording proxy in front of
  it (doubles/agora_proxy.py). drome's participant there is DROME, an admin that vouches, whose
  token is the Secret the Conversation names as its `credential`; `ana`, plain, and `d2`, which
  vouches, are the participants that are not drome, and they call the service itself, not the
  proxy, so that the proxy's record is of what drome sent. What a step counts of that record it
  counts by drome's bearer token. "Stopped" stops the proxy and the service, the record read
  first.
- **A Conversation on a test agora** is area 9.1's manifest with `endpoint`, `credential` and,
  where a step says so, `outside`; its members, jobs, holds and pushes are area 9.1's and 9.2's
  (support/agora.py), which these steps drive as those areas' do.
"""
import copy
import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

from doubles import control
from support import agora as ag
from support import ext_tools as xt
from support import projects as pj
from support import reaper
from support import tool_client as tc
from support import tool_defs as td

AREAS = {
    "10.9": "the agora is a service of its own, the binary `agora`",
    "10.10": "drome is a client of the agora, its own or the one a Conversation names",
    "10.11": "a participant outside drome posts to a Conversation's agora",
}
ROOT, ANA, BEN, D1, D2 = "root", "ana", "ben", "d1", "d2"
DROME = "drome-under-test"      # drome's participant at a test agora
SECRET = "agora-token"          # the Secret holding its token
PATHS = ("/mcp",)               # FS-814: `agora serve --http` is under /mcp
CREDENTIAL = "DROME_TOOL_CREDENTIAL"   # FS-800: where `drome tool check` takes a credential
START_WAIT = 30.0
CALL_WAIT = 60.0
JOB = "j1"
INTERNAL = ag.LABELS["internal, no use restriction, trusted"]
PUBLIC = ag.LABELS["public, trusted"]
OUTSIDE = "outside-provenance"


def state(w):
    s = w.proj.setdefault("agora service", {})
    if not s:
        s.update(services={}, answers={}, posts=[], record=None)
    return s


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


def binary(w):
    return Path(os.environ.get("AGORA_BIN") or Path(w.drome.bin).parent / "agora")


def require_binary(w):
    b = binary(w)
    if not b.is_file():
        raise AssertionError(f"not implemented: there is no agora binary at {b}: {AREAS['10.9']}")
    return b


def require(w, area):
    """drome's build lists `area`: a step of areas 10.10 and 10.11 that cannot go on without it
    says so, as not built, rather than erring."""
    if area not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {area}, in which "
                             f"{AREAS[area]}")
    xt.state(w)   # the scenario is section 10's, for a step another area defined first


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# --- a participant's call


class Caller(tc.Endpoint):
    """The test's MCP client, which keeps whatever is answered: a 401 is an answer here."""

    def send(self, method, params=None, tasks=False, key=None, name=None, timeout=None):
        self.n += 1
        ident = self.n
        params = dict(params or {}, _meta=self.meta(tasks, key))
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   "MCP-Protocol-Version": tc.MODERN, "Mcp-Method": method}
        if method in tc.NAMED and name:
            headers["Mcp-Name"] = name
        body = json.dumps({"jsonrpc": "2.0", "id": ident, "method": method, "params": params}).encode()
        status, raw, got = self.http("POST", self.url, body, headers, timeout or CALL_WAIT)
        if "text/event-stream" in (got.get("content-type") or ""):
            found = [d for d in tc.events(raw) if isinstance(d, dict) and d.get("id") == ident
                     and ("result" in d or "error" in d)]
            message = found[-1] if found else None
        else:
            try:
                message = json.loads(raw) if raw else None
            except ValueError:
                message = None
        return {"status": status, "message": message if isinstance(message, dict) else None,
                "raw": raw[:400]}

    def tool(self, tool, arguments, tasks=False, key=None, timeout=None):
        got = self.send("tools/call", {"name": tool, "arguments": arguments}, tasks=tasks, key=key,
                        name=tool, timeout=timeout)
        return answer_of(got)

    def task(self, task_id):
        return answer_of(self.send("tasks/get", {"taskId": task_id}, tasks=True, name=task_id))


def answer_of(got):
    message = got["message"] or {}
    result = message.get("result") if isinstance(message.get("result"), dict) else None
    text = tc.text_of(result) if result else ""
    refused = text.split()[0].rstrip(":,.") if result and result.get("isError") and text.split() else None
    return {"status": got["status"], "message": got["message"], "raw": got["raw"], "result": result,
            "error": message.get("error"), "refused": refused, "text": text,
            "structured": tc.structured(result)}


def said(got):
    return (f"{got['status']} {json.dumps(got['message'])[:500]}" if got["message"] is not None
            else f"{got['status']} {got['raw']!r}")


def good(got, what):
    """`got`, which must be a result that is no error."""
    if got["status"] != 200 or got["result"] is None or got["result"].get("isError"):
        raise AssertionError(f"{what} was answered {said(got)}, not a result")
    return got


# --- a service


class Service:
    def __init__(self, w, name):
        self.w, self.name = w, name
        self.bin = require_binary(w)
        self.dir = w.tmp / f"agora-{name}"
        self.dir.mkdir(exist_ok=True)
        self.log_path = w.tmp / f"agora-{name}.log"
        self.tokens = {}
        self.proc = self.log = self.port = None
        self.path = None

    def add(self, who, *flags):
        """`agora participant add <who>`, its token read from standard output."""
        command = [str(self.bin), "participant", "add", who, "--state", str(self.dir), *flags]
        try:
            r = subprocess.run(command, capture_output=True, text=True, timeout=CALL_WAIT,
                               stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise AssertionError(f"`{' '.join(command)}` did not end within {CALL_WAIT:.0f} s") from None
        lines = [line.strip() for line in r.stdout.splitlines() if line.strip()]
        if r.returncode != 0 or len(lines) != 1 or " " in lines[0]:
            raise AssertionError(f"`{' '.join(command)}` exited {r.returncode} and wrote {r.stdout[-300:]!r} "
                                 f"({r.stderr.strip()[-300:]!r}), not one token on standard output")
        self.tokens[who] = lines[0]
        return lines[0]

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def tail(self):
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace")[-600:]
        except OSError:
            return ""

    def start(self):
        """`agora serve` on the state directory, at a port of its own; the path of its endpoint
        is found once, by a participant's `server/discover`."""
        if not self.tokens:
            raise AssertionError("the scenario gave the agora no participant before starting it")
        command = []
        for _ in range(3):
            self.port = free_port()
            command = [str(self.bin), "serve", "--http", f"127.0.0.1:{self.port}", "--state", str(self.dir)]
            self.log = open(self.log_path, "ab")
            self.log.write(f"\n--- {' '.join(command)}\n".encode())
            self.log.flush()
            self.proc = reaper.popen(command, stdout=self.log, stderr=subprocess.STDOUT,
                                     stdin=subprocess.DEVNULL)
            if self.answers():
                return self
            self.stop()
        raise AssertionError(f"not implemented: `{' '.join(command)}` ended, or answered no participant's "
                             f"server/discover at /mcp within {START_WAIT:.0f} s; it wrote {self.tail()!r}")

    def answers(self):
        token = next(iter(self.tokens.values()))
        deadline = time.monotonic() + START_WAIT
        while time.monotonic() < deadline and self.alive():
            for path in ([self.path] if self.path is not None else PATHS):
                try:
                    got = Caller(f"http://127.0.0.1:{self.port}{path}", authorization=f"Bearer {token}"
                                 ).send("server/discover", timeout=5)
                except OSError:
                    continue
                if got["message"] and tc.is_test_tools(got["message"].get("result")):
                    return False   # another scenario's test tool server has the port: try another
                if got["message"] and isinstance(got["message"].get("result"), dict):
                    self.path = path
                    return True
            time.sleep(0.1)
        return False

    def stop(self):
        if self.alive():
            reaper.stop(self.proc, 10)
        if self.log:
            self.log.close()
            self.log = None

    def url(self, port=None):
        return f"http://127.0.0.1:{port or self.port}{self.path}"

    def endpoint(self, port=None):
        return f"mcp://127.0.0.1:{port or self.port}{self.path}"

    def caller(self, who=None, token=None, timeout=CALL_WAIT):
        """The client of `who`, or of the bearer `token`, or of no token at all."""
        if who is not None:
            token = self.tokens[who]
        return Caller(self.url(), timeout=timeout, authorization=f"Bearer {token}" if token else None)

    def call(self, who, tool, arguments, **kw):
        return self.caller(who).tool(tool, arguments, **kw)

    def read(self, who, conversation, after=0):
        """The messages `who` reads of `conversation` above `after`: a list."""
        got = good(self.call(who, "messages", {"conversation": conversation, "after": after}),
                   f"the read of {conversation} by {who}")
        msgs = got["structured"].get("messages")
        if not isinstance(msgs, list):
            raise AssertionError(f"messages of {conversation} answered {said(got)}, not {{\"messages\": [...]}}")
        return msgs

    def members(self, who, conversation):
        got = good(self.call(who, "members", {"conversation": conversation}), f"members of {conversation}")
        listed = got["structured"].get("members")
        if not isinstance(listed, list):
            raise AssertionError(f"members of {conversation} answered {said(got)}, not {{\"members\": [...]}}")
        return [m if isinstance(m, str) else (m or {}).get("participant") or (m or {}).get("name")
                for m in listed]


def poster(message):
    """(participant, as) of a message `messages` gave."""
    frm = message.get("from") if isinstance(message.get("from"), dict) else {}
    return frm.get("participant"), frm.get("as")


# --- "the agora" of area 10.9


def the_agora(w):
    """The agora of area 10.9, started once: root, ana, ben and d1, and c1, which the three
    joined."""
    s = state(w)
    if "agora" not in s["services"]:
        svc = Service(w, "own")
        try:
            w.areas_built()   # kept, for the step that runs `drome tool check` (area 10.7)
        except AssertionError:
            pass              # no drome to ask: the service needs none
        w.drome.stop()   # the service, with no drome
        svc.add(ROOT, "--admin")
        svc.add(ANA)
        svc.add(BEN)
        svc.add(D1, "--vouches")
        svc.start()
        w.watchers.append(svc)
        s["services"]["agora"] = svc
        good(svc.call(ROOT, "create", {"name": "c1"}), "the create of c1 by root")
        for who in (ANA, BEN, D1):
            good(svc.call(who, "join", {"conversation": "c1"}), f"the join of c1 by {who}")
    return s["services"]["agora"]


def post(svc, who, conversation, text, as_=None, key=None):
    arguments = {"conversation": conversation, "text": text}
    if as_ is not None:
        arguments["as"] = as_
    return svc.call(who, "post", arguments, key=key)


def posted(svc, who, conversation, text, **kw):
    """A post the agora must take: its number."""
    got = good(post(svc, who, conversation, text, **kw), f"the post of {text!r} to {conversation} by {who}")
    seq = got["structured"].get("seq")
    if not isinstance(seq, int) or isinstance(seq, bool):
        raise AssertionError(f"the post of {text!r} by {who} answered {said(got)}, not {{\"seq\": n}}")
    return seq


def keep(w, name, got):
    state(w)["answers"][name] = got
    return got


def kept(w, name):
    got = state(w)["answers"].get(name)
    if got is None:
        raise AssertionError(f"the scenario made no {name} before this step")
    return got


def refused_problems(got, code):
    if got["refused"] != code:
        return [f"it was answered {said(got)}, not an error result whose text begins {code!r}"]
    return []


def numbered_problems(got, n):
    if got["result"] is None or got["result"].get("isError") or got["structured"].get("seq") != n:
        return [f"it was answered {said(got)}, not {{\"seq\": {n}}}"]
    return []


def run_check(w, svc):
    """`drome tool check <endpoint>` on the service, a participant's token in the environment
    variable DROME_TOOL_CREDENTIAL and never among the arguments (FS-800, FS-814)."""
    xt.require(w, "10.7")
    args = ["tool", "check", svc.endpoint()]
    w.drome.stop()
    try:
        r = subprocess.run([str(w.drome.bin), *args], capture_output=True, timeout=300, cwd=str(w.tmp),
                           env=dict(os.environ, **{CREDENTIAL: svc.tokens[ANA]}))
    except subprocess.TimeoutExpired:
        raise AssertionError(f"`drome {' '.join(args)}` did not end within 300 s") from None
    return {"args": args, "status": r.returncode, "out": r.stdout.decode("utf-8", "replace"),
            "err": r.stderr.decode("utf-8", "replace")}


def files_holding(folder, needle):
    """The files under `folder` whose bytes hold `needle`."""
    out = []
    for p in sorted(Path(folder).rglob("*")):
        if p.is_file():
            try:
                if needle.encode() in p.read_bytes():
                    out.append(str(p.relative_to(folder)))
            except OSError:
                pass
    return out


def at_once(jobs, workers=20):
    """Each of `jobs`, a function of no argument, run in threads released together: their
    results, in the order given."""
    out = [None] * len(jobs)
    gate = threading.Event()
    slots = threading.Semaphore(workers)

    def one(i):
        gate.wait()
        with slots:
            try:
                out[i] = jobs[i]()
            except Exception as e:  # noqa: BLE001 - kept, and reported by the step
                out[i] = e
    threads = [threading.Thread(target=one, args=(i,), daemon=True) for i in range(len(jobs))]
    for t in threads:
        t.start()
    gate.set()
    for t in threads:
        t.join(CALL_WAIT * 3)
    return out


# --- a test agora, of areas 10.10 and 10.11


def test_agora(w, name="test"):
    """A test agora, started once for `name`: the service, the proxy in front of it, drome's
    participant and the two that are not drome."""
    s = state(w)
    if name not in s["services"]:
        w.api  # noqa: B018 - drome must be there before anything is set up for it
        svc = Service(w, name)
        svc.add(DROME, "--admin", "--vouches")
        svc.add(ANA)
        svc.add(D2, "--vouches")
        svc.start()
        svc.proxy = control.agora_proxy(svc.port)
        w.doubles[f"agora-proxy-{name}"] = svc.proxy
        w.watchers.append(svc)
        svc.stopped = None
        s["services"][name] = svc
    return s["services"][name]


def proxied(svc):
    """The endpoint a Conversation names: the proxy's port, the service's path."""
    return svc.endpoint(svc.proxy.port)


def received(w, name="test", tool=None, method=None, drome=True):
    """What the test agora received through its proxy, of drome's participant alone unless
    `drome` is False: of the tool `tool`, or of the JSON-RPC method `method`."""
    svc = test_agora(w, name)
    got = svc.stopped if svc.stopped is not None else svc.proxy.received()
    if drome:
        got = [e for e in got if e.get("authorization") == f"Bearer {svc.tokens[DROME]}"]
    if tool is not None:
        got = [e for e in got if e.get("method") == "tools/call" and e.get("name") == tool]
    if method is not None:
        got = [e for e in got if e.get("method") == method]
    return got


def summary(entries):
    return [(e.get("method"), e.get("name"), e.get("status")) for e in entries]


def stop_test_agora(w, name="test"):
    """The test agora stopped: its record kept, then the proxy and the service."""
    svc = test_agora(w, name)
    if svc.stopped is None:
        svc.stopped = svc.proxy.received()
        w.doubles.pop(f"agora-proxy-{name}", None)   # no step configures a double that is gone
        svc.proxy.stop()
        svc.stop()
    return svc


def seq_answered(entry):
    result = entry.get("result") if isinstance(entry.get("result"), dict) else {}
    return (result.get("structuredContent") or {}).get("seq")


# --- Conversations


def secret_manifest(name, value):
    return {"apiVersion": "drome/v0", "kind": "Secret", "metadata": {"name": name, "version": 1},
            "spec": {"value": value}}


def conversation_manifest(name, version, project, labels=None, endpoint=None, credential=None,
                          outside=None):
    """Area 9.1's Conversation, with the agora that holds it (SCHEMA.yaml, conversationSpec)."""
    m = ag.manifest(name, version, project, labels, ag.describe(name, version))
    if endpoint is not None:
        m["spec"]["endpoint"] = endpoint
    if credential is not None:
        m["spec"]["credential"] = credential
    if outside is not None:
        m["spec"]["outside"] = outside
    return m


def ensure_secret(w, svc):
    """The Secret holding drome's token at `svc`, applied once: its name."""
    name = SECRET if svc.name == "test" else f"{SECRET}-{svc.name}"
    if name not in w.values:
        w.values[name] = svc.tokens[DROME]
        w.apply([secret_manifest(name, w.values[name])])
    return name


def apply_conversation(w, name, labels=INTERNAL, endpoint=None, credential=None, outside=None):
    """The next version of the Conversation `name` of `default`, by the owner: drome's answer,
    kept for the Then steps of this area, of area 9.1 and of area 10.3's refusals."""
    ag.in_project(w)
    s = ag.state(w)
    held = s["conversations"].get(name)
    version = (held["versions"][-1] if held and held["versions"] else 0) + 1
    m = conversation_manifest(name, version, ag.DEFAULT, labels, endpoint, credential, outside)
    o = pj.apply_as(w, ag.OWNER, [m])[0]
    s["answer"] = {"kind": "Conversation", "name": name, "version": version, "object": o,
                   "labels": copy.deepcopy(labels)}
    td.state(w)["answer"] = o
    state(w)["applied"] = {"name": name, "endpoint": endpoint, "object": o}
    if o.get("outcome") == "registered":
        entry = s["conversations"].setdefault(name, {"project": ag.DEFAULT, "labels": copy.deepcopy(labels),
                                                     "versions": []})
        entry["versions"].append(o.get("version") or version)
    return o


def registered(w, name, o):
    if o.get("outcome") != "registered":
        raise AssertionError(f"drome answered Conversation {name} {o.get('outcome')!r}, not 'registered': "
                             f"{o.get('reasons')}")
    return o


def on_test_agora(w, name="c1", labels=INTERNAL, outside=None):
    """The Conversation `name`, held by the test agora, once: drome applied it, and `ana` and
    `d2` joined it there."""
    require(w, "10.10")
    s = ag.state(w)
    svc = test_agora(w)
    if name in s["conversations"]:
        return svc
    registered(w, name, apply_conversation(w, name, labels, proxied(svc), ensure_secret(w, svc), outside))
    for who in (ANA, D2):
        good(svc.call(who, "join", {"conversation": name}), f"the join of {name} by {who} at the test agora")
    return svc


def on_own_agora(w, name):
    """The Conversation `name`, naming no endpoint: drome's own agora holds it."""
    require(w, "10.10")
    if name not in ag.state(w)["conversations"]:
        registered(w, name, apply_conversation(w, name))


def approve(w, name):
    """The owner's approval of the outside Conversation for its project, as area 6.2 approves an
    outside Tool: its registered version, for `default`."""
    version = ag.of_conversation(w, name)["versions"][-1]
    w.api.approve("Conversation", name, version, ag.DEFAULT)


# --- members and their runs (support/agora.py's, driven as areas 9.1 to 9.3 drive them)


def member(w, name, conversation, steps=(), job=JOB):
    ag.ensure_model(w)
    return ag.node(w, name, job, [conversation], list(steps))


def held_before_second(w, nodes, then=()):
    """Each of `nodes` calls probe-reads at its first step, then does `then`; the seam holds it
    before its second request (area 9.1)."""
    ag.ensure_reads(w)
    for n in nodes:
        ag.of_node(w, n)["steps"] = [ag.call(ag.READS, {"q": 1}), *then]
    ag.state(w).setdefault("pending holds", []).extend((n, 2) for n in nodes)


def run_around(w, act):
    """Every job submitted with the pending holds armed; once each held member has sent its
    first request, `act` runs; then the held are let go, until every node has ended. If `act`
    fails, what the scenario held is let go first."""
    s = ag.state(w)
    ag.ensure_model(w)
    ag.script(w)
    holds = s.pop("pending holds", [])
    ag.arm_holds(w, holds)
    ag.submit_jobs(w, [j for j in s["jobs"] if s["jobs"][j]["job"] is None])
    try:
        for n, _ in holds:
            ag.wait_requests(w, n, 1, f"the first request of {n}")
        act()
    except AssertionError:
        ag.unblock(w, ag.all_nodes(w))
        raise
    for n, k in holds:
        ag.release_hold(w, n, k)
    ag.ended(w, ag.all_nodes(w))


def gated_posts(w, who, conversation, texts):
    """`who` posts each of `texts` in turn, once the wait `post-<who>` is released at its model."""
    steps = [ag.post(conversation, t) for t in texts]
    steps[0] = ag.gated(f"post-{who}", steps[0])
    ag.of_node(w, who)["steps"] = steps


def member_posts(w, who, n):
    """For run_around: lets `who` post, and waits until its `n` posts are recorded."""
    def act():
        ag.release_wait(w, f"post-{who}")
        ag.wait_posted(w, ag.job_name_of(w, who), n, f"the {n} posts of {who} recorded")
    return act


def second_request(w, node):
    got = ag.mine(w, node)
    if len(got) < 2:
        raise AssertionError(f"{node} sent {len(got)} step request, and no next one once let go; "
                             f"{node_story(w, node)}")
    return got[1]


def node_story(w, node):
    try:
        info = ag.node_state(w, node)
    except AssertionError as e:
        return str(e)
    return f"{node} is {info.get('state')!r}: {json.dumps(info)[:400]}"


def carried(entry, conversation=None):
    """[(tag, text)] of the messages a request's pushes carry, of `conversation` when given."""
    return [(m["tag"], m["text"]) for m in ag.pushed(entry)
            if conversation is None or m["conversation"] == conversation]


def carries_problems(entry, lines):
    """What keeps `entry` from carrying each of `lines`, `[tag] text`, among its pushes, in the
    order given."""
    got = [f"[{t}] {x}" for t, x in carried(entry)]
    found = [got.index(line) if line in got else None for line in lines]
    if None in found:
        return [f"request {entry.get('n')} pushes {got}, not {[x for x, i in zip(lines, found) if i is None]}"
                f"{ag.old_form(entry)}"]
    if found != sorted(found):
        return [f"request {entry.get('n')} pushes {got}, in which {lines} are not in that order"]
    return []


def post_calls(w, node):
    """The calls of drome_post `node`'s attempts made that drome took, in order: [{"call",
    "attempt"}]. A post's call has no intent and no settlement: a post made appends `posted` and
    closes its call with a `closing` record, outcome `posted` (ARCHITECTURE.md, "As built in area
    9.1"), and that record names the call and its attempt."""
    log = ag.log_of(w, ag.job_name_of(w, node))
    ids = {a.get("attempt") for a in ag.attempts(w, node, log)}
    out = []
    for r in log.kind("closing"):
        b = r["body"]
        if b.get("attempt") in ids and b.get("outcome") == "posted":
            out.append({"call": b.get("call"), "attempt": b.get("attempt")})
    return out


def as_problems(w, as_, node):
    """What keeps `as_` from being the job, node and attempt of `node`'s first attempt, in that
    order, apart by spaces; the job by its id or its manifest name, the attempt by its id or its
    number, which the specs leave to the code (support/agora.py, from_problems)."""
    parts = as_.split() if isinstance(as_, str) else []
    if len(parts) != 3:
        return [f"its `as` is {as_!r}, not a job, a node and an attempt"]
    job = ag.job_name_of(w, node)
    first = ag.attempts(w, node)[0].get("attempt")
    problems = []
    if parts[0] not in (ag.job_id(w, job), job):
        problems.append(f"its `as` names the job {parts[0]!r}, not {job} ({ag.job_id(w, job)})")
    if parts[1] != node:
        problems.append(f"its `as` names the node {parts[1]!r}, not {node}")
    if parts[2] not in (str(first), "1"):
        problems.append(f"its `as` names the attempt {parts[2]!r}, not the first of {node} ({first})")
    return problems


# --- BS-827: what drome sends a Conversation's agora goes where the Conversation declares


def captured_run(w, node):
    """BS-827's run, for area 1.11's capture step: drome started again under the capture of its
    connections before anything is given to it, so that what it sends at the Conversation's apply
    is captured too; then the Conversation on the test agora, its member, and the job until the
    member has ended."""
    from support import policies
    plan = state(w).get("captured run")
    if plan is None or plan["node"] != node:
        raise AssertionError(f"the scenario prepared no run of {node} to capture")
    policies.capture(w)
    on_test_agora(w, plan["conversation"])
    member(w, node, plan["conversation"], plan["steps"])
    ag.run(w)


def connection_problems(entries, known, recorded, endpoint, own=()):
    """What keeps every captured connection from being a recorded call or one to `endpoint`,
    `host:port`: `entries` as the capture gives them, `known` each double's `host:port` and its
    name, `recorded` the names the log records calls to, `own` the ports of drome's own agora, for
    the message alone. A capture that saw no connection to the endpoint proves nothing."""
    problems = []
    to_endpoint = 0
    for e in entries:
        if e.get("call") == "resolve":
            problems.append(f"drome looked up the name {e.get('name')}")
            continue
        if e.get("call") != "connect":
            continue
        where = f"{e.get('host')}:{e.get('port')}"
        if where == endpoint:
            to_endpoint += 1
            continue
        who = known.get(where)
        if who is None or who not in recorded:
            what = who or ("drome's own agora" if e.get("host") == "127.0.0.1" and e.get("port") in own
                           else "no double")
            line = f"drome connected to {where} ({what}), which no call of the log records"
            if line not in problems:
                problems.append(line)
    if not to_endpoint:
        problems.append(f"the capture saw no connection to the endpoint, {endpoint}, so it does not see "
                        f"what drome sends the agora; it saw {[e for e in entries if e.get('call') == 'connect'][:5]}")
    return problems


def own_agora_ports(w):
    """The ports the scenario's drome's own `agora serve` listens at: its listening sockets, by
    pid. Its arguments do not say: drome starts it with `--http 127.0.0.1:0` and reads the port
    from what it writes (ARCHITECTURE.md, "The agora's port")."""
    out = set()
    try:
        pids = agora_processes(w)
    except AssertionError:
        return out
    for pid in pids:
        out |= listening_ports(pid)
    return out


def listening_ports(pid, proc="/proc"):
    """The TCP ports the process `pid` listens at: the sockets among its open files that its
    network namespace's table gives as listening. Empty when the process cannot be read."""
    root = Path(proc) / str(pid)
    inodes = set()
    try:
        fds = list((root / "fd").iterdir())
    except OSError:
        return set()
    for fd in fds:
        try:
            target = os.readlink(fd)
        except OSError:
            continue
        if target.startswith("socket:[") and target.endswith("]"):
            inodes.add(target[len("socket:["):-1])
    out = set()
    for table in ("tcp", "tcp6"):
        try:
            lines = (root / "net" / table).read_text(encoding="ascii", errors="replace").splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            out |= listening_port(line, inodes)
    return out


LISTEN = "0A"   # TCP_LISTEN, as /proc/net/tcp writes a socket's state


def listening_port(line, inodes):
    """The port of one line of /proc/net/tcp or tcp6, as a set, when it is a listening socket whose
    inode is one of `inodes`: `sl local rem st tx:rx tr:when retrnsmt uid timeout inode …`."""
    f = line.split()
    if len(f) < 10 or f[3] != LISTEN or f[9] not in inodes:
        return set()
    try:
        return {int(f[1].rsplit(":", 1)[1], 16)}
    except (IndexError, ValueError):
        return set()


def agora_processes(w):
    """The `agora serve` processes whose state is under the scenario's drome's own: [pid]."""
    proc = Path("/proc")
    if not proc.is_dir():
        raise AssertionError("the scenario cannot be observed here: there is no /proc to list processes from")
    under = str(w.drome.state)
    out = []
    for p in proc.iterdir():
        if not p.name.isdigit():
            continue
        try:
            argv = (p / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        argv = [a.decode("utf-8", "replace") for a in argv if a]
        if argv and Path(argv[0]).name == "agora" and "serve" in argv and any(under in a for a in argv):
            out.append(int(p.name))
    return out


def stop_drome(w):
    w.drome.stop()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w._api = None


def start_drome(w):
    """drome started over the same state with the same command."""
    w.drome.start()
    w.first_answer_of(lambda api: api.raw.build())
    w._api, w.built = None, None
