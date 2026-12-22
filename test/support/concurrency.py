# SPDX-License-Identifier: Apache-2.0
"""Area 3.5's support: how many calls a Model takes at once (BEHAVIOUR-SPECS.md, 3.5; ARCHITECTURE.md,
"drome's API, from area 3.5").

- **A step that needs this area fails as not implemented** until drome's build lists 3.5: each
  Given that registers a Model of the scenario, before anything is set up.
- **"The test model"** is the tm double the scenario's Models name: `m1`'s own in BS-682 and BS-684,
  `tm` in BS-683, where `m-a` (in `pa`) and `m-b` (in `pb`) both name its endpoint and its model
  `tm`. tm counts the requests open at each moment and keeps the most (doubles/tm.py, `open`); a
  request is open from its arrival until its response ends.
- **"Holds each response for <n> s"** is tm's `delay`, in real time: a slot drome gives a request is
  held that long, and no byte of the response is sent before it ends. In BS-684 each node's route
  has a delay of its own, the time "the test model holds" its one request; the Model's
  `timeoutSeconds` and the job's deadline run on drome's clock, which the test does not move there.
- **The nodes** are agent nodes on the Model, each with a route of its own on its double (World
  routes), counted by request across attempts. "Making 3 requests" is two calls of `probe-reads`
  and the final answer; `n2`'s second response in BS-682 is a call of drome's `end`, class
  `request`, to `owner`, which the test answers through the API once n1 and n3 have ended, or after
  ANSWER_WAIT, so that what happened while n2 was blocked is on record.
- **"Started after it"** (BS-684): n2's attempt is held before its first request (the seam
  `hold_request`) until tm has n1's request, then let go, so that n2's request asks for the Model's
  one slot after n1's has it, and waits while tm holds n1's.
- **The order requests were sent in** is their `intent` records' order, each appended when it is
  sent; the order they asked in is each intent's time less its `queuedMs`.
"""
import json
import time

from support import projects as pj
from support import programs
from support import requests_to as rt
from support.records import moment

AREA = "3.5"
TOOL = "probe-reads"
ANSWER_WAIT = 90.0


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which a Model "
                             "declaring concurrency gets at most that many requests at once")


def state(w):
    return w.proj.setdefault("concurrency", {})


def model_spec(w, double, concurrency=None):
    spec = {"endpoint": w.doubles[double].endpoint, "model": "tm", "contextWindow": 32768,
            "price": {"inputPerMTok": 0, "outputPerMTok": 0}}
    if concurrency is not None:
        spec["concurrency"] = concurrency
    return spec


def model(w, name, concurrency=None):
    """`name`, a test model of its own, declaring `concurrency` or none."""
    require(w)
    w.register_model(name)
    if concurrency is not None:
        manifest = w.model_manifest(name)
        manifest["spec"]["concurrency"] = concurrency
        w.apply([manifest])
    state(w).update(double=name, model=name, concurrency=concurrency)


def route(w, node, model_name, steps, final=None, delay=None):
    """`node`, an agent node on `model_name` with the tool probe-reads, answering by a route of its
    own: `steps`, then its final answer."""
    text = f"drome-test-route {node} {programs.nonce()}"
    spec = {"kind": "derivation", "model": model_name, "tools": [TOOL],
            "instructions": f"Call the tools you are asked to, then answer. ({text})"}
    if node == w.node_name or w.node_name is None:
        w.job_name = w.job_name or "j1"
        w.node_name = node
        w.node = spec
    else:
        w.extra_nodes[node] = spec
    r = {"match": text, "steps": steps, "by": "request", "final": final or f"output of {node} {programs.nonce()}"}
    if delay is not None:
        r["delay"] = delay
    w.routes[node] = r
    w.script = []
    w.tm_by = "request"
    return spec


def calls(n):
    return [{"call": {"name": TOOL, "arguments": {"q": i}}} for i in range(1, n + 1)]


def double(w):
    name = state(w).get("double")
    if name not in w.doubles:
        raise AssertionError("the scenario named no test model before this step")
    return w.doubles[name]


def most_open(w):
    return double(w).control("open")["most"]


# --- BS-682: n2 asks a person, whom the test answers once n1 and n3 have ended


def answer_after_others(w, node, others):
    def act():
        try:
            q = w.wait_for(f"{node} blocked on a question", lambda: rt.open_question(w, node, set()),
                           ANSWER_WAIT)
        except AssertionError:
            return
        deadline = time.time() + ANSWER_WAIT
        while time.time() < deadline:
            states = [w.node_info(n).get("state") for n in others]
            if all(s not in ("admitted", "running", "pending", None) for s in states):
                break
            time.sleep(0.3)
        state(w)["answered_at"] = len(w.log().records)
        rt.raw(w, "POST", f"/v0/jobs/{w.job_id}/questions/{q}/response",
               {"response": f"go on {programs.nonce()}"})
    w.during_run.append(act)


# --- BS-684: n2 asks for the slot n1's request holds


def timeout(w, name, seconds):
    """The Model `name` declares `timeoutSeconds`, beside its concurrency."""
    manifest = w.model_manifest(name)
    if state(w).get("concurrency") is not None:
        manifest["spec"]["concurrency"] = state(w)["concurrency"]
    manifest["spec"]["timeoutSeconds"] = seconds
    w.apply([manifest])
    state(w)["timeout"] = seconds


def start_after(w, n1, n2):
    """n2 held before its first request until tm has n1's, then let go."""
    w.api.seam("hold_request", w.job_name, n2, 1)
    tm = double(w)

    def act():
        try:
            w.wait_for(f"{n1}'s request at the test model", lambda: tm.control("count")["count"] >= 1, 60.0)
        finally:
            w.api.seam("hold_request", w.job_name, n2, 1, release=True)
    w.during_run.append(act)


# --- what drome recorded


def intents(w, model_name, log=None):
    """The intents of the requests to `model_name`, in the order appended: the order sent."""
    return (log or w.log()).intents(None, model_name, "model")


def asked_at(record):
    queued = (record["body"].get("queuedMs") or 0) / 1000.0
    return moment(record["at"]) - queued


def node_outcome(w, node):
    info = w.node_info(node)
    return info.get("state"), info.get("outcome")


def succeeded(w, nodes, timeout=120.0):
    def done():
        got = {n: node_outcome(w, n) for n in nodes}
        return got if all("success" in s or "succeeded" in s or "published" in s for s in got.values()) else None
    try:
        return w.wait_for(f"{', '.join(nodes)} succeeded", done, timeout)
    except AssertionError:
        raise AssertionError(f"not all of {', '.join(nodes)} succeeded: "
                             f"{ {n: node_outcome(w, n) for n in nodes} }") from None


def told(x):
    return json.dumps(x, default=str)[:600]


# --- BS-683: two projects


def project_jobs(w, specs):
    """Each (job name, project, model, [nodes]) applied by the owner into its project."""
    jobs = {}
    for name, project, model_name, nodes in specs:
        pj.ensure_accept(w, project)
        w.ensure_channel()
        node_specs = []
        for n in nodes:
            text = f"drome-test-route {n} {programs.nonce()}"
            node_specs.append((n, {"model": model_name, "tools": [],
                                   "instructions": f"Answer. ({text})"}))
        manifest = w.job_doc(name, node_specs, model=model_name)
        manifest["metadata"]["project"] = project
        jobs[name] = {"manifest": manifest, "project": project, "nodes": nodes}
    state(w)["jobs"] = jobs
    return jobs
