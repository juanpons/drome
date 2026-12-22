# SPDX-License-Identifier: Apache-2.0
"""Area 7.13's support: a unit that stands at its memory limit (BEHAVIOUR-SPECS.md, 7.13; ARCHITECTURE.md,
"drome's API, from area 7.13", "For the test session"), in batch fixes-15.

- **A step that needs this area fails as not implemented** until drome's build lists 7.13. The
  Given "<node> is a program node declaring 1 GiB of memory, and <node> is running" is area 7.11's
  (support/host_memory.py, running_node), unchanged: j1's one node, a program that allocates
  nothing, its attempt and its unit noted there. BS-721's node is the same with a run-time limit.
- **What drome reads** of the unit is the test's, through the seam `unit-memory`, called as
  `seams.unit_memory(unit, reading)`: "standing at its limit" is the reading "at-limit", "at its
  limit with half of it file cache" "file-cache". ARCHITECTURE names the request and the client
  method; until the client has it, the step says so, as not implemented.
- **"For n seconds"**: the reading is set, then the test clock is moved 10 seconds at a time, n/10
  + 1 times, so that the readings span n seconds; "n seconds more" is n/10 more moves, the reading
  left as it is. After each move the step waits PAUSE, since drome reads the unit after each clock
  advance.
- **The question** about the attempt is the open question of the node whose id ends `-memory`, or
  that is raised by `memory`. What it names is its `names`, in the node's state or its `question`
  record; its options are its written text's (support/records.py, written), each a string or an
  object naming its value.
- **BS-719's response** is the session's, through the MCP server with `as` left out, as area 4.8's
  are: area 4.8's step "the session responds to the request of … with …" responds to this question
  when the scenario is this area's (steps/requests_to.py), and follows no next attempt, since the
  response starts none.
- **BS-721**: the limit of 300 s runs on the test clock, from the durable time of the attempt's
  `attempt-started` record. In its first row the clock is moved to 200 s, the reading set, the
  clock moved to 270 s, and the question, raised by then, answered `wait`; in its second the
  reading is never set. "300 seconds have passed" moves the clock there, 10 seconds at a time, and
  waits for the attempt to end.
"""
import json
import math
import time

from support import clock
from support import host_memory as hm
from support import resources as rs
from support.records import moment, written

AREA = "7.13"
STEP = 10           # seconds the test clock is moved at a time
PAUSE = 0.3         # seconds waited after each move, for drome's reading after a clock advance
ASK_WAIT = 15.0     # how long the question is waited for once the clock has moved
QUIET = 3.0         # how long a question that must not come is watched for
WAIT = rs.WAIT


def state(w):
    return w.res.setdefault("unit_memory", {})


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which drome "
                             "asks about an attempt whose unit stands at its memory limit")


# --- the node, and its unit


def running_node(w, name, gib, max_run):
    """`name`, j1's one node, declaring `gib` GiB of memory and a run-time limit of `max_run`
    seconds, running, as area 7.11's running_node makes one."""
    require(w)
    return hm.running_node(w, name, gib, {"maxRunSeconds": int(max_run)})


def running(w, node):
    """(attempt, unit) of `node`'s running attempt, which a Given noted."""
    s = hm.state(w)
    if node != w.node_name or not s.get("attempt") or not s.get("unit"):
        raise AssertionError(f"{node} was not running before this step")
    return s["attempt"], s["unit"]


def started_at(w, attempt):
    got = [r for r in w.log().kind("attempt-started") if r["body"].get("attempt") == attempt]
    if not got or not got[0].get("at"):
        raise AssertionError(f"the job log holds no attempt-started record of {attempt} with its time")
    return moment(got[0]["at"])


# --- the reading, and the clock


def set_reading(w, node, reading):
    """drome reads the unit of `node`'s attempt as `reading` from now on: "at-limit", "file-cache"
    or None."""
    require(w)
    _, unit = running(w, node)
    w.api.seam("unit_memory", unit, reading)
    state(w)["reading"] = reading


def move(w, times):
    for _ in range(times):
        clock.advance(w, STEP)
        time.sleep(PAUSE)


def moves_for(seconds, more):
    if seconds % STEP:
        raise AssertionError(f"the clock moves {STEP} seconds at a time, and {seconds} is not a multiple")
    return seconds // STEP + (0 if more else 1)


def reads_for(w, node, reading, seconds):
    """The reading set, then the readings spanning `seconds`."""
    set_reading(w, node, reading)
    move(w, moves_for(seconds, more=False))


def reads_more(w, node, seconds):
    require(w)
    running(w, node)
    if "reading" not in state(w):
        raise AssertionError(f"drome was given no reading of the unit of {node} before this step")
    move(w, moves_for(seconds, more=True))


def move_to(w, target):
    """The durable clock moved to `target`, 10 seconds at a time, never back."""
    n = math.ceil((target - clock.now(w)) / STEP)
    move(w, max(n, 0))


# --- the question


def is_memory_question(q):
    return str(q.get("question") or "").endswith("-memory") or q.get("raisedBy") == "memory"


def open_questions(w, node):
    return rs.open_questions(rs.node_info(w, node))


def memory_questions(w, node):
    return [q for q in open_questions(w, node) if is_memory_question(q)]


def wait_question(w, node, timeout=ASK_WAIT):
    """The open question about `node`'s attempt, waited for; None when it does not come."""
    try:
        return w.wait_for(f"a question about the memory of {node}",
                          lambda: (memory_questions(w, node) or [None])[0], timeout)
    except AssertionError:
        return None


def question_record(w, qid):
    got = [r for r in w.log().kind("question") if r["body"].get("question") == qid]
    return got[-1] if got else None


def option_value(o):
    if isinstance(o, dict):
        for k in ("value", "option", "name", "label"):
            if isinstance(o.get(k), str):
                return o[k]
        return json.dumps(o)
    return o


def described(w, q):
    """{"names", "options", "needed", "to", "record"} of the open question `q`."""
    record = question_record(w, q.get("question"))
    body = record["body"] if record else {}
    text = written(w.api, record) if record else {}
    names = q.get("names") or body.get("names") or {}
    options = text.get("options") or body.get("options") or q.get("options") or []
    return {"names": names, "options": [option_value(o) for o in options],
            "needed": text.get("needed") or body.get("needed") or q.get("needed"),
            "to": body.get("to") or q.get("to"), "record": body}


def question_problems(w, q, mib, seconds, options):
    """[] when `q` names `mib` MiB and `seconds` seconds, its options `options`."""
    got = described(w, q)
    problems = []
    names = got["names"] if isinstance(got["names"], dict) else {}
    if names.get("memoryMiB") != mib or names.get("seconds") != seconds:
        problems.append(f"it names {got['names']!r}, not memoryMiB {mib} and seconds {seconds}")
    if sorted(map(str, got["options"])) != sorted(options):
        problems.append(f"its options are {got['options']!r}, not {list(options)}")
    return problems


def offered_to(w, qid):
    return [r["body"].get("to") for r in w.log().kind("offered") if r["body"].get("question") == qid]


def noted_question(w, node):
    """The question a step found and noted; else the open one, found now."""
    s = state(w)
    if s.get("question"):
        return s["question"]
    q = wait_question(w, node)
    if q is None:
        raise AssertionError(f"{node} has no open question about its memory: its open questions are "
                             f"{open_questions(w, node)}")
    s["question"] = q.get("question")
    return s["question"]


def asked(w, node):
    """Whether the scenario is this area's, about `node`: a reading was given for its unit."""
    return "reading" in state(w) or "never" in state(w)


def respond(w, node, text):
    """The session's response to the question about `node`'s attempt, through the MCP server with
    `as` left out (area 4.8's way); kept with drome's answer, for the Then steps to judge."""
    from support import requests_to as rq
    qid = noted_question(w, node)
    entry = rq.respond(w, rq.SESSION, rq.MCP, node, qid, text)
    state(w)["response"] = entry
    return entry


def response_told(w):
    entry = state(w).get("response")
    if not entry:
        return ""
    got = entry["got"]
    return (f"; the session's response was answered {'as a refusal ' if got['refused'] else ''}"
            f"{json.dumps(got['answer'])[:300]}")


# --- the attempt


def still_running_problems(w, node):
    """[] when `node`'s attempt has not ended and its unit runs."""
    a, unit = running(w, node)
    problems = []
    if rs.ended(w, a):
        body = rs.ended(w, a)[-1]["body"]
        problems.append(f"its attempt {a} ended {body.get('outcome')!r}, class {body.get('class')!r}")
    units = [u for u in w.units() if u.get("attempt") == a]
    if not any(u.get("state") == "running" for u in units):
        problems.append(f"the units of {a} are {[(w.unit_id(u), u.get('state')) for u in units]}, none running")
    return problems


def wait_ended(w, attempt, timeout=WAIT):
    try:
        return w.wait_for(f"{attempt} ended", lambda: rs.ended(w, attempt), timeout)[-1]["body"]
    except AssertionError:
        return None


def units_removed(w, attempt):
    """[] when every unit of `attempt` is removed, waited for; else what is left."""
    from support.world import UNIT_WAIT
    last = {}

    def removed():
        units = [u for u in w.units() if u.get("attempt") == attempt]
        last["units"] = units
        return units and all(u.get("state") == "removed" for u in units)
    try:
        w.wait_for(f"the unit of {attempt} removed", removed, UNIT_WAIT)
        return []
    except AssertionError:
        return [(w.unit_id(u), u.get("state")) for u in last.get("units") or []] or ["no unit listed"]


def wait_blocked(w, node):
    try:
        w.wait_for(f"{node} blocked", lambda: rs.node_info(w, node).get("state") == "blocked", WAIT)
        return True
    except AssertionError:
        return False


def reason_of(w, body):
    return written(w.api, {"kind": "attempt-ended", "body": body}).get("reason")


def limit_question(w, node):
    """The open question `node` raised when its attempt ended at its run-time limit: not the memory
    one."""
    qs = [q for q in open_questions(w, node) if not is_memory_question(q)]
    return qs[-1] if qs else None


def says_memory(needed, at_limit, limit_mib):
    """Whether a run-time ending's question says what its record does of the unit's memory."""
    text = needed if isinstance(needed, str) else json.dumps(needed)
    if at_limit:
        return f"stood at its memory limit of {limit_mib} MiB" in text
    return "peaked at" in text and f"of {limit_mib} MiB" in text
