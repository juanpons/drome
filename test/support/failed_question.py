# SPDX-License-Identifier: Apache-2.0
"""Area 4.11's support: a failed node's question, its options and its end (BEHAVIOUR-SPECS.md, 4.11;
ARCHITECTURE.md, "drome and academia, from specs-fixes-15-v4"), in batch fixes-15.

- **A step that needs this area fails as not implemented** until drome's build lists 4.11: each
  Then checks it first, since the Givens are area 1.5's (BS-257's set-up: steps/failures.py).
- **BS-734 to BS-736** are BS-257's set-up: "n1", a derivation node on tm granted nothing, whose
  every request tm answers with drome's end tool, class `capability`. The feature has no
  Background, so tm is registered by that Given.
- **The question** is the node's one open question, addressed to a person. Its `options` and its
  `why` are its written text, read from its `question` record (support/records.py, written).
- **An answer** is the tests' own user's, through `answer(job, question, text)`, as an owner
  answers; the job then runs until nothing more happens.
- **A node failed by the answer fail**: its state `failed`; its class and its reason are read
  from wherever drome gives them, the node's entry in `job()`, its `node` records and their
  written text; the reason names the question's id.
- **BS-736's Check** is area 3.3's executable Check (steps/contracts.py), its script printing the
  scenario's marker and exiting 3, which drome reads as `error`; tm answers n1's request with its
  final answer, which the Check judges.
- **BS-737**: "n1" is a derivation node on tm answering its own route, a new text each time it is
  asked; "n2", BS-257's node, reads it, and its route's first request ends the attempt with class
  `capability`, every later one answering. "n1"'s output is superseded through
  `rederive(job, "n1")`, as area 2.2's scenarios do (steps/growth.py), which starts a new attempt
  of "n2". The question is closed by drome's `closed` record, its `reason` "superseded" and its
  `by` the new attempt, as the build fits FS-755 (ARCHITECTURE.md called it `question-closed`). "No reader is offered the earlier one": the question leaves the session's and the
  owner's read of the requests through the Python client (area 4.8), and `job()` lists it open no more.
"""
import json

from support import programs
from support.records import written

AREA = "4.11"
CHECK = "errs-writing"
ROUTE = "drome-test-route"


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which a "
                             "failed node's question offers retry and fail and is closed by a newer attempt")


def state(w):
    if not hasattr(w, "failed_question"):
        w.failed_question = {}
    return w.failed_question


# --- the nodes


def ensure_tm(w, model):
    if model not in w.models:
        w.register_model(model)


def route(w, node, steps, kind="derivation", model="tm"):
    """`node`, a derivation node on `model` granted nothing, answering by a route of its own."""
    text = f"{ROUTE} {node} {programs.nonce()}"
    spec = {"kind": kind, "model": model, "tools": [],
            "instructions": f"Answer as you are asked. ({text})"}
    if node == w.node_name:
        w.node.update(spec)
    else:
        w.extra_nodes[node] = spec
    w.routes[node] = {"match": text, "steps": steps, "by": "request",
                      "final": f"output of {node} {programs.nonce()}"}
    w.script = []


def fail_step(cls, reason):
    from support import renamed
    return {"call": {"name": renamed.end_tool(), "arguments": {"class": cls, "reason": reason}}}


# --- the question


def open_questions(w, node):
    return [q for q in w.node_info(node).get("questions") or [] if q.get("open")]


def question_record(w, qid):
    got = [r for r in w.log().kind("question") if r["body"].get("question") == qid]
    return got[-1] if got else None


def text_of(w, qid):
    """{"needed", "why", "options"} of the question `qid`, its written text."""
    record = question_record(w, qid)
    if record is None:
        raise AssertionError(f"the job log holds no question record of {qid}")
    got = dict(record["body"])
    got.update(written(w.api, record))
    return got


def option_names(options):
    out = []
    for o in options or []:
        if isinstance(o, dict):
            o = next((o[k] for k in ("value", "option", "name", "label") if isinstance(o.get(k), str)),
                     json.dumps(o))
        out.append(o)
    return out


def the_question(w, node):
    qs = open_questions(w, node)
    if len(qs) != 1:
        raise AssertionError(f"{node} has {len(qs)} open questions, {qs}, not the one the scenario raised")
    return qs[0]


def answer(w, who, node, text):
    if who != "owner":
        raise AssertionError(f"the tests answer as the owner, not as {who}")
    q = the_question(w, node)
    state(w)["question"] = q["question"]
    got = w.api.answer(w.job_id, q["question"], text)
    state(w)["answered"] = (q["question"], text, got)
    return q["question"]


# --- the failed node


def node_failure(w, node):
    """(state, class, reason text) of `node`, from its entry in job() and its node records."""
    info = w.node_info(node)
    cls = info.get("class")
    texts = [json.dumps(info)]
    for r in w.log().kind("node"):
        if r["body"].get("node") != node:
            continue
        body = dict(r["body"])
        try:
            body.update(written(w.api, r))
        except AssertionError:
            pass
        texts.append(json.dumps(body))
        if body.get("state") == "failed" or body.get("outcome") == "failed":
            cls = body.get("class") or cls
    return info.get("state"), cls, " ".join(texts)


def wait_state(w, node, want, timeout=60.0):
    try:
        w.wait_for(f"{node} {want}", lambda: w.node_info(node).get("state") == want, timeout)
        return True
    except AssertionError:
        return False


# --- BS-736: a Check that errors


def errs_writing(marker):
    return f"printf '%s\\n' {programs.q(marker)}; exit 3"


def errored_check(w, node, marker):
    w.checks[CHECK] = errs_writing(marker)
    w.apply([w.check_manifest(CHECK)])
    w.node_spec(node)["output"] = {"checks": [CHECK], "strength": "executable"}
    state(w)["marker"] = marker


def attempt_reason(w, node):
    lg = w.log()
    started = lg.attempts_of(node)
    texts = []
    for s in started:
        for r in lg.kind("attempt-ended", attempt=s.get("attempt")):
            if r["body"].get("outcome") != "failed":
                continue
            body = dict(r["body"])
            body.update(written(w.api, r))
            texts.append(str(body.get("reason") or ""))
    return texts


def reason_problems(text, check, holds, not_holds):
    problems = []
    if check not in text:
        problems.append(f"it does not name the Check {check}")
    missing = [h for h in holds if h not in text]
    if missing:
        problems.append(f"it does not hold {missing}")
    if not_holds in text:
        problems.append(f"it holds {not_holds!r}")
    return problems


# --- BS-737: the question closed


def closed_records(w, qid):
    """The records that closed `qid` because a newer attempt started: drome's `closed` record,
    {"question", "reason": "superseded", "by": <the new attempt>}, as the build fits FS-755's
    record ("at this writing", ARCHITECTURE.md named it `question-closed`)."""
    lg = w.log()
    got = [r["body"] for r in lg.kind("closed")
           if r["body"].get("question") == qid and r["body"].get("reason") == "superseded"]
    return got + [r["body"] for r in lg.kind("question-closed") if r["body"].get("question") == qid]


def offered_anywhere(w, qid):
    """Where the question is still offered to a reader: the read of the requests, as no one and as
    the session, through the Python client (area 4.8), and job()'s open questions."""
    from support import requests_to as rq
    where = []
    for who in (None, "session"):
        what = f"the read of the requests as {who or 'no one'}"
        try:
            found = rq.items(w, rq.read(w, rq.LIB, who), what)
        except AssertionError:
            continue
        if rq.entries_of(found, qid):
            where.append(what)
    for node, info in ((w.job() or {}).get("nodes") or {}).items():
        if any(q.get("question") == qid and q.get("open") for q in info.get("questions") or []):
            where.append(f"job()'s open questions of {node}")
    return where
