# SPDX-License-Identifier: Apache-2.0
"""Area 4.8's support: a node asks the session, or the owner, with drome's tool `end` and the class
`request`; the requests are read with `requests` and answered with `response`, on every surface
(BEHAVIOUR-SPECS.md, 4.8; ARCHITECTURE.md, "drome's API, from area 4.8").

- **Who is who** is area 9.3's (support/joins.py): `owner` is the tests' own user, the user drome
  runs as; **the session** is the owner calling through drome's MCP server, `drome mcp` started as
  the owner. A response or a read "as the owner" through the MCP server names `as` `owner`; the
  session's names none, or `session` for a read ("For the test session").
- **The surfaces.** "Through the API" is a raw request on drome's socket, which marks nothing, so
  drome records it `api`; "through the Python client" is the client's `requests()` or
  `response()`, recorded `api` too; "through the CLI" runs `drome requests` or `drome response` as
  the owner; "through the MCP server" calls the tool `requests` or `response`. What each answered
  is kept as {"surface", "refused", "answer", "status"}, as area 9.3's are; a refusal the MCP
  server makes itself as text alone, `bad-as` among them, is kept as {"text"}.
- **The job** of the Background is the World's: `n1` its node, `n2` to `n4` beside it, each an
  agent on a route of its own on `tm` (World.routes), told apart by a text in its instructions,
  so that each follows its own script counted by request across its attempts. A node a step
  does not script answers its first request with its output. `n1`'s script is the World's own
  (World.script); when a closed area's step puts `n1` on another model, `tm` is still scripted
  with the other nodes' routes.
- **Raising a request** is the node's model answering a request with a call to `drome_end`, class
  `request`; the job is applied, if it is not yet, and the step waits until the node is blocked
  on a new open question, noted as the node's. Until drome's build lists 4.8, the step says so,
  as not implemented, rather than waiting for a block that cannot come.
- **The answer to a question** is its `answer` record (ARCHITECTURE.md, "Responding": the
  response is recorded as the answer it replaces), its text and note read as area 6.5's written
  texts are; its `by`, and its `surface`.
"""
import json
import time
import urllib.parse

from support import answerers
from support import context as ctx
from support import joins as jn
from support import outside as oa
from support import programs, sockets
from support.records import moment

AREA = "4.8"
OWNER, SESSION = jn.OWNER, jn.SESSION
API, CLI, MCP, LIB = "the API", "the CLI", "the MCP server", "the Python client"
MARKS = {API: "api", LIB: "api", CLI: "cli", MCP: "mcp"}  # what drome records each surface as
END = "drome_end"
RESOLVER_TEXT = "You resolve the questions of a behaviour test of drome."
CONCERNS = ("tc-end-1",)  # the tool-call id of BS-478's call of drome_end, by which its result is found


def not_built(w):
    return "" if AREA in w.areas_built() else (
        f"not implemented: drome's build does not list area {AREA}, requests to the session or the "
        "owner; ")


def require_built(w, what):
    """A step that cannot go on without area 4.8 says so, as not built, rather than waiting."""
    if AREA not in w.areas_built():
        raise AssertionError(f"{not_built(w)}{what}")


def state(w):
    """What the steps note: each node's questions, in the order raised; each response asked for,
    with its answer; each read of the requests."""
    return w.qa.setdefault("area-4.8", {"questions": {}, "responses": [], "reads": {}, "gates": {}})


# --- the job


def background_job(w, job, nodes, model):
    """`job`, the World's, with `nodes` on `model`: the first the World's node, the others beside
    it, each on a route of its own; its policy names the owner, the tests' own user, as its
    approver. tm is scripted by request, so that an attempt a response starts goes on where the
    last one stopped."""
    if model not in w.models:
        raise AssertionError(f"{model} is not a test model of this scenario")
    w.job_name, w.node_name = job, nodes[0]
    w.node = {"model": model, "tools": []}
    for n in nodes[1:]:
        route = f"route-{n}-{programs.nonce()}"
        w.extra_nodes[n] = {"model": model, "tools": [],
                            "instructions": f"Call the tools you are asked to, then answer. You are {route}."}
        w.routes[n] = {"match": route, "steps": [], "by": "request",
                       "final": f"output of {n} {programs.nonce()}"}
    w.policy_of(job)["approvers"] = [w.me()]
    w.tm_by = "request"
    w.script = []
    w.before_apply.append(lambda: routes_on(w, model))


def routes_on(w, model):
    """When a step put the World's node on another model, `model` still answers the nodes beside
    it by their routes (World.script_model scripts the node's model alone)."""
    if w.model() != model and model in w.doubles and model not in w.model_scripts:
        w.model_scripts[model] = {"steps": [], "by": "request", "routes": list(w.routes.values())}


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def node_spec(w, node):
    if node != w.node_name and node not in w.extra_nodes:
        raise AssertionError(f"{w.job_name} has no node {node}")
    return w.node_spec(node)


def steps_of(w, node):
    """The script of `node`'s model for it, to which a step appends its responses."""
    node_spec(w, node)
    if node == w.node_name:
        if w.script is None:
            w.script = []
        return w.script
    return w.routes[node].setdefault("steps", [])


def model_of(w, node):
    return node_spec(w, node).get("model") or w.model()


def under_approval(w, node, tool):
    """`node`, an effect agent granted `tool`, whose every act waits for an approval (mode "each"),
    as area 4.2's are: its next response calls `tool`, which raises the approval."""
    if tool not in w.classes:
        raise AssertionError(f"{tool} was never registered")
    node_spec(w, node).update({"kind": "effect", "tools": [tool], "approval": {"mode": "each"}})
    steps_of(w, node).append({"call": {"name": tool, "arguments": {"q": 1}}})


def end_call(to=None, reason="a request of a behaviour test", expects=None, cls="request",
             call_id=None, **more):
    """A response calling drome_end; `to` and `expects` left out when None."""
    arguments = {"class": cls, "reason": reason}
    if to is not None:
        arguments["to"] = to
    if expects is not None:
        arguments["expects"] = expects
    arguments.update(more)
    if call_id:
        return {"calls": [{"name": END, "arguments": arguments, "id": call_id}]}
    return {"call": {"name": END, "arguments": arguments}}


def gated(w, node, step):
    """`step`, once the wait of `node`'s next gate is released at its model."""
    gates = state(w)["gates"].setdefault(node, [])
    name = f"gate-{node}-{len(gates) + 1}-{programs.nonce()}"
    gates.append(name)
    return {"wait": name, "then": step}


def release_gate(w, node):
    gates = state(w)["gates"].get(node) or []
    if not gates:
        raise AssertionError(f"no response of {node} was held for this step")
    w.doubles[model_of(w, node)].control("release", {"wait": gates.pop(0)})


def apply(w):
    """The job applied, once, with every Given before it run."""
    w.flush_givens()
    w.ensure_applied()


# --- questions


def questions_of(w, node):
    return state(w)["questions"].setdefault(node, [])


def question_of(w, node, i=-1):
    got = questions_of(w, node)
    if not got:
        raise AssertionError(f"{node} was not found blocked on a question before this step")
    return got[i]


def open_question(w, node, seen):
    info = w.node_info(node)
    if info.get("state") != "blocked":
        return None
    for q in info.get("questions") or []:
        if q.get("open") and q.get("question") not in seen:
            return q.get("question")
    return None


def wait_blocked(w, node):
    """Until `node` is blocked on an open question it was not found blocked on before; noted."""
    seen = set(questions_of(w, node))
    q = w.wait_for(f"{node} blocked on a new question", lambda: open_question(w, node, seen))
    questions_of(w, node).append(q)
    return q


def raises(w, node, to, reason=None, expects=None):
    """`node`'s model answers its next request with a request to `to`; the job runs until `node`
    is blocked on it."""
    require_built(w, f"{node} cannot raise a request to {to}")
    reason = reason or f"a request of {node} to the {to}, {programs.nonce()}"
    steps_of(w, node).append(end_call(to, reason, expects))
    return reason


def question_record(w, q, log=None):
    found = [r for r in (log or w.log()).kind("question") if r["body"].get("question") == q]
    if not found:
        raise AssertionError(f"the job log holds no question record of {q}")
    return found[0]


def offers(log, q):
    return [r for r in log.kind("offered") if r["body"].get("question") == q]


def answers_to(log, q):
    return [r for r in log.kind("answer") if r["body"].get("question") == q]


def wait_offered(w, q, to):
    """Until `q` has an offer to `to`; the scheduling agent, offered it first, passes it on."""
    passed = set()

    def reached():
        found = offers(w.log(), q)
        if any(r["body"].get("to") == to for r in found):
            return found
        if found and found[-1]["body"].get("to") == "scheduler" and q not in passed:
            passed.add(q)
            answerers.ok(w.drome.socket, answerers.SCHEDULING_AGENT, "pass_question", w.job_id, q)
        return None
    return w.wait_for(f"the question {q} offered to {to}", reached)


# --- reading the requests


def from_raw(w, got, what):
    try:
        doc = json.loads(got.body) if got.body else None
    except ValueError:
        doc = None
    refused = got.status >= 400
    if doc is None:
        raise AssertionError(f"{not_built(w)}{what} was answered {got!r}, not JSON")
    return {"surface": API, "refused": refused, "answer": doc, "status": got.status}


def raw(w, method, path, body=None):
    return sockets.request(w.drome.socket, method, path, body)


def mcp(w, tool, arguments):
    """One call of the MCP server's `tool`, on a `drome mcp` started as the owner for it alone."""
    server = jn.mcp_server(w)
    try:
        server.start()
        if tool not in (server.tools or {}):
            raise AssertionError(f"{not_built(w)}the MCP server offers no tool {tool}; it offers "
                                 f"{sorted(server.tools or {})}")
        got = server.call(tool, arguments)
    finally:
        server.stop()
    if got["json"] is None:
        if got["isError"] and got["text"].strip():
            return {"surface": MCP, "refused": True, "answer": {"text": got["text"]}, "status": None}
        raise AssertionError(f"{not_built(w)}the MCP tool {tool} answered {got['text'][-300:]!r}, "
                             "not the API's JSON answer")
    return {"surface": MCP, "refused": bool(got["isError"]), "answer": got["json"], "status": None}


def cli(w, *args):
    got = oa.cli(w, OWNER, *args)
    if got["json"] is None or got["status"] not in (0, 1):
        raise AssertionError(f"{not_built(w)}`drome {args[0]}` exited {got['status']} and printed "
                             f"{got['stdout'][-300:]!r}, not the API's JSON answer: "
                             f"{got['stderr'].strip()[-300:]!r}")
    return {"surface": CLI, "refused": got["status"] != 0, "answer": got["json"], "status": got["status"]}


def client(w, method, *args, **kwargs):
    """The client's `method`, as the owner: its answer, or its refusal."""
    from doubles.common import plain
    drome = w.api.drome
    fn = getattr(w.api.raw, method, None)
    if fn is None:
        raise AssertionError(f"{not_built(w)}the client has no {method}()")
    try:
        return {"surface": LIB, "refused": False, "answer": plain(fn(*args, **kwargs)), "status": None}
    except drome.Refused as e:
        return {"surface": LIB, "refused": True, "status": getattr(e, "status", None),
                "answer": {"error": e.error, "reasons": plain(e.reasons),
                           "body": plain(getattr(e, "body", None))}}
    except drome.NotReachable as e:
        raise AssertionError(f"drome not reachable: {method}(): {e}") from None
    except TypeError as e:
        raise AssertionError(f"{not_built(w)}the client's {method}() does not take what area 4.8 "
                             f"gives it: {e}") from None


def read(w, surface, as_):
    """The owner's read of the requests through `surface`, as `as_`, `session` or `owner`, or
    naming no one for None."""
    if surface == API:
        query = "" if as_ is None else "?" + urllib.parse.urlencode({"as": as_})
        got = from_raw(w, raw(w, "GET", f"/v0/requests{query}"), "GET /v0/requests")
    elif surface == LIB:
        got = client(w, "requests") if as_ is None else client(w, "requests", as_=as_)
    elif surface == CLI:
        got = cli(w, "requests", *([] if as_ is None else ["--as", as_]))
    elif surface == MCP:
        got = mcp(w, "requests", {} if as_ is None else {"as": as_})
    else:
        raise AssertionError(f"the requests are read through the API, the CLI, the MCP server or the "
                             f"Python client, not {surface}")
    state(w)["reads"].setdefault(surface, {})[as_] = got
    return got


def items(w, got, what):
    """The entries a read answered: its "items", which must be a list."""
    if got["refused"]:
        raise AssertionError(f"{not_built(w)}{got['surface']} refused {what}: {got['answer']!r}")
    a = got["answer"]
    found = a.get("items") if isinstance(a, dict) else None
    if not isinstance(found, list):
        raise AssertionError(f"{not_built(w)}{got['surface']} answered {what} with {a!r}, not "
                             "{\"items\": [...]}")
    return found


def entries_of(found, q):
    return [e for e in found if isinstance(e, dict) and e.get("question") == q]


def described(found):
    return [(e.get("question"), e.get("to")) for e in found if isinstance(e, dict)]


# --- responding


def response_text(w, marker=None):
    if marker is None:
        return f"The path is src/{programs.nonce()}.rs."
    return f"The answer is {w.marker(marker)}."


def respond(w, who, surface, node, q, text, note=None, as_=None):
    """`who`'s response to `q`, `node`'s question, through `surface`: the owner's through the API,
    the CLI or the client, naming no `as`; through the MCP server, the session's with `as` left
    out, or the owner's or what the scenario names with `as_`. Kept with drome's answer, for the
    Then steps to judge."""
    w.flush_givens()
    if surface == API and who == OWNER and as_ is None:
        body = {"response": text} if note is None else {"response": text, "note": note}
        got = from_raw(w, raw(w, "POST", f"/v0/jobs/{w.job_id}/questions/{q}/response", body),
                       f"the response to {q}")
    elif surface == LIB and who == OWNER and as_ is None:
        got = client(w, "response", w.job_id, q, text) if note is None else \
            client(w, "response", w.job_id, q, text, note=note)
    elif surface == CLI and who == OWNER and as_ is None:
        got = cli(w, "response", w.job_id, q, text, *([] if note is None else ["--note", note]))
    elif surface == MCP and (who, as_ is None) in ((SESSION, True), (SESSION, False), (OWNER, False)):
        arguments = {"job": w.job_id, "question": q, "response": text}
        if note is not None:
            arguments["note"] = note
        if as_ is not None:
            arguments["as"] = as_
        got = mcp(w, "response", arguments)
    else:
        raise AssertionError(f"the owner responds through the API, the CLI or the client, or through "
                             f"the MCP server with as; the session through the MCP server: not {who} "
                             f"through {surface}{f' as {as_}' if as_ else ''}")
    entry = {"who": who, "surface": surface, "node": node, "question": q, "text": text,
             "note": note, "as": as_, "got": got}
    state(w)["responses"].append(entry)
    return entry


def last_response(w):
    got = state(w)["responses"]
    if not got:
        raise AssertionError("no response was asked for before this step")
    return got[-1]


def ok(w, entry):
    got = entry["got"]
    if got["refused"]:
        raise AssertionError(f"{not_built(w)}{got['surface']} refused the response of {entry['who']} to "
                             f"{entry['question']}: {got.get('status') or ''} {got['answer']!r}")
    return got["answer"]


def code_of(got):
    return jn.code_of(got)


def refused_with(got, code):
    return jn.refused_with(got, code)


def answer_of(w, q, log=None):
    """The one answer record of `q`, or None."""
    got = answers_to(log or w.log(), q)
    if len(got) > 1:
        raise AssertionError(f"the question {q} has {len(got)} answer records, not one")
    return got[0] if got else None


def surface_of(record):
    """The surface an answer was recorded with: its `surface`, beside its `by` ("Responding")."""
    body = record["body"]
    return body.get("surface") if "surface" in body else (body.get("by") or {}).get("surface")


# --- attempts and requests


def attempts(w, node):
    return [a.get("attempt") for a in w.log().attempts_of(node)]


def response_attempts(w, node):
    """The attempts of `node` an answer started, in order: `recovery.kind` `answer`."""
    return [a for a in w.log().attempts_of(node) if (a.get("recovery") or {}).get("kind") == "answer"]


def requests_of(w, node):
    """The requests of `node`'s attempts to its model, summaries left out: those of its own route,
    or, for the World's node, those of no other node's route."""
    model = model_of(w, node)
    got = [e for e in w.invocations(model) if not e.get("summary")]
    route = (w.routes.get(node) or {}).get("match")
    if route:
        return [e for e in got if route.encode() in ctx.raw(e)]
    others = [r["match"].encode() for n, r in w.routes.items() if n != node and r.get("match")]
    return [e for e in got if not any(o in ctx.raw(e) for o in others)]


def first_request_of(w, node, attempt):
    mine = [e for e in w.doubles[model_of(w, node)].received()
            if (e.get("body") or {}).get("user") == attempt]
    return min(mine, key=lambda e: e.get("n", 0)) if mine else None


def next_attempt(w, node, q):
    """The attempt `q`'s answer started: the one after the attempt that raised `q`."""
    raised = question_record(w, q)["body"].get("attempt")
    ids = attempts(w, node)
    if raised not in ids:
        return None
    i = ids.index(raised)
    return ids[i + 1] if len(ids) > i + 1 else None


def wait_next_request(w, node, q):
    """Until the attempt `q`'s answer started has sent its first request; that request, or None
    when it does not come, which the Then steps report."""
    def found():
        a = next_attempt(w, node, q)
        return first_request_of(w, node, a) if a else None
    try:
        return w.wait_for(f"the first request of the attempt of {node} after {q}", found)
    except AssertionError:
        return None


def tool_names(body):
    return [((t or {}).get("function") or {}).get("name", "") for t in (body or {}).get("tools") or []]


def tool_message_text(m):
    c = m.get("content")
    if isinstance(c, list):
        return "".join(p.get("text", "") for p in c if isinstance(p, dict))
    return c if isinstance(c, str) else json.dumps(c)


def tool_result(e, call_id):
    """The result of the call `call_id` that the request `e` carries, as JSON if it is JSON; None if
    it carries none."""
    msgs = [m for m in (e.get("body") or {}).get("messages") or []
            if m.get("role") == "tool" and m.get("tool_call_id") == call_id]
    if not msgs:
        return None
    text = tool_message_text(msgs[-1])
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return text


def error_code(result):
    err = result.get("error") if isinstance(result, dict) else None
    return err.get("code") if isinstance(err, dict) else None


# --- what the report and the receipt say


def report(w):
    got = w.api.view(job=w.job_id, show="report")
    if not isinstance(got, dict):
        raise AssertionError(f"view(job={w.job_id}, show='report') gives {got!r}, not an object")
    return got


def report_questions(w, got):
    qs = got.get("questions")
    if not isinstance(qs, list):
        raise AssertionError(f"the report of {w.job_name} has no list of questions: {sorted(got)}")
    return {q.get("question"): q for q in qs if isinstance(q, dict)}


def responded_by(entry):
    r = entry.get("respondedBy")
    return (r.get("as"), r.get("surface")) if isinstance(r, dict) else None


def model_settlements(log):
    """The settlements of the job's model calls: those whose intent's target is a Model."""
    calls = {r["body"].get("call") for r in log.intents(target_kind="model")}
    return [r for r in log.kind("settlement") if r["body"].get("call") in calls]


def at_of(record):
    return moment(record["at"])


def wait_ended(w, nodes, timeout=None):
    """Until each of `nodes` is in a state that is not running nor blocked; one that is not is left
    to the Then steps."""
    deadline = time.time() + (timeout or 90.0)
    while time.time() < deadline:
        if all(w.node_info(n).get("state") not in {"admitted", "running", "blocked", None} for n in nodes):
            return True
        time.sleep(0.25)
    return False

