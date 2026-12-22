# SPDX-License-Identifier: Apache-2.0
"""Area 5.14's support: suspending and resuming a job (BEHAVIOUR-SPECS.md, 5.14; ARCHITECTURE.md,
"drome's API, from area 5.14").

- **"Suspends" and "resumes"** a job, where no surface is named, are drome's API as the owner:
  `POST /v0/jobs/<job>/suspend` or `/resume`, with `{"deadlineSeconds": n}` for a new deadline and
  `{}` otherwise, made directly on drome's socket. Through a surface they are area 5.11's MCP
  server, CLI and Python library (support/views.py): the tool `suspend` or `resume` with `job` or
  `schedule` and `deadlineSeconds`; `drome suspend <job> [--deadline n]` or `drome suspend <name>
  --schedule`; `suspend(job=…, schedule=…, deadline_seconds=…)`.
- **`j1`** is the scenario's job (environment.py), of the node `n1`:
  - "**n1 is running in j1**": `n1` alone, a program granted the gate that polls it until the test
    answers: `go` hands over its output and ends, `fail` ends the attempt with a `transient`
    failure, which `n1` retries once at once (`backoffSeconds` 0), and `ask` ends it through
    `drome_fail` with the class `underspecified`, which blocks `n1` with a question (area 4.2's
    ask, as a program makes it). An attempt that an answer started reads the answer in `GET
    /v1/attempt` and hands over its output at once. The job's policy names the owner, the tests'
    own user, its approver, so that the owner answers.
  - "**n1 has an open question**": `n1` alone, a program that asks at once, as above, declaring
    its own questions' deadline and expiry action, admitted and waited for until it is blocked.
  - "**has a deadline of 60 seconds and work that outlasts it**" is BS-190's (steps/budget.py).
- **`j3`** is area 5.11's job of two nodes run one after the other, beside the scenario's: `n1`
  polls the gate until it is let go, and `n2` reads its output (support/views.py).
- **While suspended**, the steps wait SUSPENDED_WAIT seconds after whatever would start an attempt
  at once, so that an attempt drome starts while suspended is in the log before it is resumed.
- **"At n seconds"** is n seconds after the job's admission, the `at` of its `admitted` record, on
  the test clock (area 4.3's seam), which the step moves to that time before it acts; the durable
  clock is real time plus every advance, so a time already passed is not moved back to.
"""
import json
import math
import re
import time
from urllib.parse import quote

from doubles.common import plain
from support import clock, policies, programs
from support import views as vw
from support.records import Log, moment

AREA = "5.14"
NODE = "n1"
GATE_ASK = programs.ANSWER + "ask"
SUSPENDED_WAIT = 4.0   # seconds a suspended job is watched for an attempt it must not start
STARTED_WAIT = 60.0    # how long an attempt drome must start is waited for
SLACK = 10.0           # how far past its time an abandonment may be recorded
BEFORE = 2.0           # how long before its time "not before" reads the job
DEADLINE_SLACK = 2.0   # how far a recorded new deadline may lie from its record's time plus n


def not_built(w):
    return "" if AREA in w.areas_built() else (
        "not implemented: drome's build does not list area 5.14, suspending and resuming a job; ")


def state(w):
    return w.proj.setdefault("suspensions", {"acts": [], "reads": {}})


# --- the operations, through the API


def api_act(w, op, job_id, deadline=None):
    """`op`, suspend or resume, of the job through drome's API as the owner: drome's answer, which
    must not be a refusal."""
    raw = w.api.raw
    fn = getattr(raw, "_json", None)
    if fn is None:
        raise AssertionError("the client has no _json(), through which drome's API is called directly")
    body = {} if deadline is None else {"deadlineSeconds": deadline}
    path = f"/v0/jobs/{quote(job_id, safe='')}/{op}"
    drome = w.api.drome
    try:
        got = plain(fn("POST", path, body))
    except drome.Refused as e:
        raise AssertionError(f"{not_built(w)}drome refused POST {path}: {getattr(e, 'status', None)} "
                             f"{e.error}: {e.reasons}") from None
    except drome.NotReachable as e:
        raise AssertionError(f"drome not reachable: POST {path}: {e}") from None
    state(w)["acts"].append({"op": op, "job": job_id, "deadline": deadline, "answer": got,
                             "at": clock.now(w)})
    return got


def suspend(w, job_id, deadline=None):
    return api_act(w, "suspend", job_id, deadline)


def resume(w, job_id, deadline=None):
    return api_act(w, "resume", job_id, deadline)


# --- the operations, through a surface


def surface_act(w, surface, op, job=None, schedule=None, deadline=None, server=None):
    """`op`, suspend or resume, through `surface`, naming what the scenario names and nothing
    else: what the surface answered, as support/views.py keeps it."""
    if surface == vw.MCP:
        return vw.via_mcp(w, op, vw.given(job=job, schedule=schedule, deadlineSeconds=deadline), AREA,
                          server=server)
    if surface == vw.CLI:
        if job is not None and schedule is not None:
            raise AssertionError("the CLI names a job or a schedule by --schedule, never both")
        args = [op] + ([job] if job is not None else []) + (
            [schedule, "--schedule"] if schedule is not None else []) + (
            ["--deadline", str(deadline)] if deadline is not None else [])
        return vw.via_cli(w, args, AREA)
    return vw.via_lib(w, op, area=AREA, **vw.given(job=job, schedule=schedule,
                                                   deadline_seconds=deadline))


# --- j1, steered by the gate


def steered(node, answer):
    """The script of "n1 is running in j1": see the module's docstring."""
    loop = (f"while :; do {programs.gate_poll(node)}; "
            f'case "$r" in *{programs.GATE_WAIT}*) sleep 0.5;; *) break;; esac; done')
    return "; ".join([
        f"att=$({programs.UNIT} GET /v1/attempt | tr -d '\\n')",
        f'case "$att" in *{answer}*) {programs.done()};; esac',
        loop,
        f'case "$r" in *{programs.GATE_FAIL}*) {programs.fails_transient("a test program fails when told to")};; '
        f'*{GATE_ASK}*) {programs.fails_with("underspecified", "which input is meant?")};; esac',
        programs.done(),
    ])


def answer_text(w):
    return w.marker("M-ANSWER")


def of_j1(w, job, node=NODE):
    if (job, node) != (w.job_name, w.node_name):
        raise AssertionError(f"the scenario's job is {w.job_name} of {w.node_name}, not {job} of {node}")


def steered_job(w):
    """j1 of n1 alone, steered by the gate, as it is declared."""
    policies.gate(w)
    spec = w.program(NODE, steered(NODE, answer_text(w)))
    spec["tools"] = [programs.REPORTER, programs.GATE]
    spec["recovery"] = {"transient": {"retries": 1, "backoffSeconds": 0}}
    w.policy_of(w.job_name)["approvers"] = [w.me()]
    return spec


def running_in(w):
    """j1 of n1 alone, steered by the gate, admitted, its first attempt polling."""
    steered_job(w)
    policies.answer_node(w, NODE, then=programs.GATE_WAIT)
    w.ensure_applied()
    w.wait_attempt(NODE, 1)
    w.wait_for(f"{NODE} of {w.job_name} polling its gate", lambda: policies.polls(w, NODE))
    return w.job_id


def steer(w, answer):
    """What the gate answers n1's next poll; every later one, go."""
    policies.gate(w).control("unanswer", {"match": {"node": NODE}})
    policies.answer_node(w, NODE, results=[answer], then=programs.GATE_GO)


def asking(w, deadline, action):
    """j1 of n1 alone, which asks at once, declaring `deadline` seconds and `action` for its
    questions; admitted, and waited for until n1 is blocked with an open question: its id."""
    asking_job(w, deadline, action)
    w.ensure_applied()
    q = w.wait_for(f"{NODE} blocked with an open question", lambda: open_question(w))
    state(w)["question"] = q
    return q


def asking_job(w, deadline, action):
    """j1 of n1 alone, which asks at once, as it is declared."""
    spec = w.program(NODE, programs.blocks_until_answered(NODE, answer_text(w), "which input is meant?",
                                                          ends=True))
    spec["questions"] = {"deadlineSeconds": deadline, "onExpiry": action}
    w.policy_of(w.job_name)["approvers"] = [w.me()]
    return spec


def open_question(w):
    for q in w.questions(NODE) or []:
        if q.get("open", True) and q.get("question"):
            return q["question"]
    return None


def log(w, job_id=None):
    return Log(vw.drome_part(w, job_id or w.job_id, "log").get("records") or [])


def wait_log(w, what, ask, timeout=STARTED_WAIT, job_id=None):
    """ask(log) until it gives something true: that value."""
    return w.wait_for(what, lambda: ask(log(w, job_id)), timeout)


def started(lg, node):
    return [r for r in lg.kind("attempt-started") if r["body"].get("node") == node]


def one(lg, kind, what):
    found = lg.kind(kind)
    if not found:
        raise AssertionError(f"{what}: the log holds no {kind} record; it holds "
                             f"{sorted({r.get('kind') for r in lg.records})}")
    return found


def window(lg, what):
    """The seq of the last `suspended` record, and of the first `resumed` after it, or None."""
    sus = one(lg, "suspended", what)[-1]["seq"]
    res = [r["seq"] for r in lg.kind("resumed") if r["seq"] > sus]
    return sus, (res[0] if res else None)


def attempts_problems(lg, node, earlier=0):
    """What keeps `node`'s attempts from starting none while the job was suspended, and one after
    it was resumed; `earlier` attempts started before the suspension."""
    sus, res = window(lg, f"the attempts of {node}")
    if res is None:
        return ["the log holds no resumed record after the suspended one"]
    seqs = [r["seq"] for r in started(lg, node)]
    out = []
    before = [s for s in seqs if s < sus]
    if len(before) != earlier:
        out.append(f"{len(before)} attempts of {node} started before the suspension, not {earlier}")
    during = [s for s in seqs if sus < s < res]
    if during:
        out.append(f"attempts of {node} started while the job was suspended, at the records {during}, "
                   f"between the suspended record {sus} and the resumed record {res}")
    if not [s for s in seqs if s > res]:
        out.append(f"no attempt of {node} started after the resumed record {res}")
    return out


# --- the clock, from the admission


def admitted_at(w, job_id=None):
    lg = log(w, job_id)
    return moment(one(lg, "admitted", "the admission")[0].get("at"))


def advance_to(w, target, what):
    """The durable clock moved to `target`; a time already passed is not moved back to, but more
    than a second past it fails the step, the scenario having taken too long to act at it."""
    seconds = math.ceil(target - clock.now(w))
    if seconds > 0:
        clock.advance(w, seconds)
    elif seconds < -1:
        raise AssertionError(f"the test clock stands {-seconds} s past {what} before the step acts there")


def at(w, seconds):
    a = state(w).setdefault("admitted", admitted_at(w))
    advance_to(w, a + seconds, f"{seconds} s after the admission")


def outcome_record(lg, kind):
    found = lg.kind(kind)
    return found[0] if found else None


def ended(lg):
    return [r for r in lg.records if r.get("kind") in ("discharged", "abandoned", "failed", "cancelled")]


def deadline_problems(record, n, me):
    """What keeps a `suspended` or `resumed` record from naming the owner and a new deadline n
    seconds after it."""
    body = record["body"]
    out = []
    if body.get("by") != me:
        out.append(f"it names {body.get('by')!r}, not the owner, {me!r}")
    deadline = body.get("deadline")
    try:
        from support.schedules import when
        lasts = when(deadline) - moment(record.get("at"))
    except (AssertionError, TypeError, ValueError):
        return out + [f"its deadline is {deadline!r}, not a time"]
    if abs(lasts - n) > DEADLINE_SLACK:
        out.append(f"its deadline, {deadline!r}, is {lasts:.1f} s after it, not {n}")
    return out


def by_problems(record, me):
    body = record["body"]
    return [] if body.get("by") == me else [f"its by is {body.get('by')!r}, not the owner, {me!r}"]


def shown_problems(doc, what, me, record):
    """What keeps a job's state or status, read while it was suspended, from naming `suspended`
    with the owner and the time of its `suspended` record."""
    if not isinstance(doc, dict):
        return [f"the {what} is {doc!r}, not an object"]
    out = []
    if what == "state" and doc.get("state") != "suspended":
        out.append(f"the state names {doc.get('state')!r}, not suspended")
    s = doc.get("suspended")
    if not isinstance(s, dict):
        return out + [f"the {what}'s suspended is {s!r}, not {{\"by\", \"at\"}}"]
    if s.get("by") != me:
        out.append(f"the {what}'s suspended names {s.get('by')!r}, not the owner, {me!r}")
    try:
        if abs(moment(s.get("at")) - moment(record.get("at"))) > 0.001:
            out.append(f"the {what}'s suspended is at {s.get('at')!r}, not the suspended record's "
                       f"{record.get('at')!r}")
    except (AssertionError, TypeError, ValueError):
        out.append(f"the {what}'s suspended at, {s.get('at')!r}, is not a time")
    return out


def raw_body(w, path):
    """The bytes drome answers GET `path` with on its own socket, as sent: the report's body as
    written, which a parsed reading would not show (BS-450, "written in its body")."""
    import http.client
    import socket as socketlib
    s = socketlib.socket(socketlib.AF_UNIX, socketlib.SOCK_STREAM)
    s.settimeout(30)
    conn = http.client.HTTPConnection("drome", timeout=30)
    try:
        s.connect(str(w.drome.socket))
        conn.sock = s
        conn.request("GET", path)
        response = conn.getresponse()
        data = response.read()
    except (OSError, http.client.HTTPException) as e:
        raise AssertionError(f"GET {path} on drome's socket failed: {type(e).__name__}: {e}") from None
    finally:
        s.close()
    if response.status != 200:
        raise AssertionError(f"drome answered GET {path} {response.status}: {data[:400]!r}")
    return data


SUSPENDED_VALUE = re.compile(rb'"suspended"\s*:\s*(-?[0-9][0-9.eE+-]*)')


def suspended_problems(data, n):
    """What keeps the report's body, as written, from counting `n` seconds suspended with no minus
    sign: the waiting's `suspended` is `n`, and every number written as a `"suspended"` value
    starts with a digit."""
    try:
        doc = json.loads(data)
    except ValueError:
        return [f"the report's body is not JSON: {data[:300]!r}"]
    waiting = doc.get("waiting") if isinstance(doc, dict) else None
    got = waiting.get("suspended") if isinstance(waiting, dict) else None
    out = []
    if isinstance(got, bool) or not isinstance(got, (int, float)) or got != n:
        out.append(f"its waiting counts {got!r} s suspended, not {n}: {json_of(waiting, 200)}")
    written = [m.group(1).decode() for m in SUSPENDED_VALUE.finditer(data)]
    if not written:
        out.append(f"its body writes no number as \"suspended\": {data[:300]!r}")
    signed = [x for x in written if x.startswith("-")]
    if signed:
        out.append(f"its body writes \"suspended\" as {signed}, with a minus sign")
    return out


def json_of(value, n=500):
    return json.dumps(value, default=str, sort_keys=True)[:n]


def pause():
    time.sleep(SUSPENDED_WAIT)
