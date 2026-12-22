# SPDX-License-Identifier: Apache-2.0
"""Area 5.13's support: a Schedule's job completed by drome's defaults, a cancelled job's result,
and the follow of a job that already has its outcome (BEHAVIOUR-SPECS.md, 5.13; ARCHITECTURE.md,
"drome's API, from area 5.13").

- **`s5`** is the owner's Schedule with a manual trigger and a budget per period, whose job is
  the one agent node `n1` declaring the model `tm` and its task, the job's budget, and nothing
  else: no instructions, output or acceptance contract, and no result, which drome's defaults
  supply (area 8.3). Its budgets are whole numbers, so that the digest of its spec, which the
  tests compute from the declaration as applied, does not depend on how a number is written.
  It is fired through the API, as area 5.8's steps fire one, and each job a firing admits is
  waited for to its end; `tm` answers its one request at once.
- **`c1`** is area 8.3's Check, registered as its Background registers it, passing every output.
  The Role `default` in `shared` declares its output contract and nothing else beside its
  description.
- **A version's digest** is the one the schedule's read lists, `sha256:` and the SHA-256 of the
  canonical JSON of the version's spec (ARCHITECTURE.md, "As built in area 6.2"); "that of the
  declaration as applied" is the same computed from the manifest the step applied.
- **The jobs that end.** `j2`, "running", is area 5.11's job of the tests' own (support/views.py),
  cancelled through the API by the owner. `j4` is the scenario's own job, of the node `n1`: an
  agent on `tm` answering at once when discharged (area 5.6's, support/receipts.py); an agent on
  a test model of its own, FAILING_MODEL, whose server answers every request 404, which FS-92
  classes `policy`, failing `n1` and the job at once, when failed (BS-393's, steps/budget.py); a
  program holding at the gate, beside `n2` reading its output, with a
  deadline of DEADLINE seconds passed on the test clock, when abandoned at its deadline (BS-190's);
  and a program holding at the gate, cancelled through the API, when cancelled.
- **Following** through drome's API is the request `GET /v0/jobs/<job>/status?follow=1` on drome's
  own socket, each line a message, until drome closes it; through the CLI or the library it is
  area 5.11's follower (support/views.py). A follow that has not ended FOLLOW_END seconds after it
  started, though the job had its outcome before, has not ended.
"""
import http.client
import json
import re
import socket as socketlib
import threading
from urllib.parse import quote

from doubles.common import plain
from support import clock, programs
from support import budget as bd
from support import defaults as df
from support import receipts as rc
from support import schedules as sch
from support import views as vw
from support.frontdoor import canonical
from support.records import moment, sha256, written

AREA = "5.13"
SCHEDULE, NODE, MODEL, C1 = "s5", "n1", "tm", "c1"
PERIOD_USD, PERIOD_SECONDS = 1000, 10 * 365 * 86400   # a period cap no scenario reaches
DEADLINE = 60          # j4's deadline, when it is abandoned at it
FOLLOW_END = 20.0      # how long a follow of a finished job is given to end
ENDED_WAIT = 90.0      # how long a job is given to reach its outcome
ENDS = ("discharged", "failed", "abandoned", "cancelled")
FAILING_MODEL = "tm-n1"  # the test model of j4's n1 when it fails policy: its server answers 404


def not_built(w):
    return "" if AREA in w.areas_built() else (
        "not implemented: drome's build does not list area 5.13, a Schedule's job and its defaults, "
        "and a finished job's view; ")


def state(w):
    return w.proj.setdefault("finished", {"applied": [], "jobs": {}, "j4": None})


# --- s5 and its defaults


def job_spec(budget=True):
    """The job of s5: one agent node declaring its model and its task, its budget unless told
    not to, and nothing else."""
    return df.job([df.agent_node(model=MODEL)], budget=budget)["spec"]


def manifest(budget=True, version=1):
    return {"apiVersion": "drome/v0", "kind": "Schedule",
            "metadata": {"name": SCHEDULE, "version": version},
            "spec": {"trigger": {"manual": True}, "job": job_spec(budget),
                     "budget": {"perPeriodUsd": PERIOD_USD, "periodSeconds": PERIOD_SECONDS}}}


def spec_digest(m):
    """The digest of a version's spec, as the versions of an object list it."""
    return "sha256:" + sha256(canonical(m["spec"]))


def bare(digest):
    return digest[len("sha256:"):] if isinstance(digest, str) and digest.startswith("sha256:") else digest


def install(w):
    """What s5's jobs need before it is applied: the base policy's channel, which World.apply
    registers for a Job or a Policy but not for a Schedule, and a firing's job needs (FS-354), as
    area 5.8's install() registers it; tm, answering each request at once; and c1."""
    w.api  # noqa: B018 - drome must be there before anything is set up for it
    w.ensure_channel()
    if MODEL not in w.models:
        w.register_model(MODEL)
    w.job_name, w.node_name = f"job-of-{SCHEDULE}", NODE
    w.node = {"model": MODEL, "tools": []}
    w.script_model()
    if C1 not in w.check_versions:
        from support import cascade as cs
        w.checks[C1] = cs.PASS_ALL
        w.check_specs[C1] = {"falsePositiveRate": 0.02, "validatedCandidates": 4}
        w.apply([w.check_manifest(C1)])


def apply(w, budget=True):
    """s5 applied by the owner: drome's answer for it, whatever it is, kept with the manifest."""
    install(w)
    m = manifest(budget)
    o = w.submit([m])[0]
    state(w)["applied"].append({"manifest": m, "answer": o})
    return o


def applied(w):
    got = state(w)["applied"]
    if not got:
        raise AssertionError(f"the scenario applied no schedule {SCHEDULE}")
    return got[-1]


def registered(w):
    o = apply(w)
    if o.get("outcome") != "registered":
        raise AssertionError(f"{not_built(w)}drome answered the Schedule {SCHEDULE} {o.get('outcome')!r}, "
                             f"not 'registered': {o.get('reasons')}")
    return o


def fire(w):
    """s5 fired through the API by the owner: the job its firing admitted, waited for to its
    end."""
    before = len(sch.read(w, SCHEDULE)["firings"])
    w.api.fire(SCHEDULE)
    f = sch.numbered(w, SCHEDULE, before + 1)
    if not f:
        raise AssertionError(f"drome decided no firing {before + 1} of {SCHEDULE} after it was fired: "
                             f"its firings are {sch.read(w, SCHEDULE)['firings']}")
    if f.get("outcome") != "ran":
        raise AssertionError(f"{not_built(w)}firing {before + 1} of {SCHEDULE} did not run: it is "
                             f"{f.get('outcome')} for {f.get('reason')!r}")
    job = sch.job_of(f)
    sch.wait_finished(w, job)
    state(w)["jobs"].setdefault("fired", []).append(job)
    return job


def fired(w, n):
    got = state(w)["jobs"].get("fired") or []
    if len(got) < n:
        raise AssertionError(f"{SCHEDULE} was fired {len(got)} times, not {n}")
    return got[n - 1]


def role_output_spec(check):
    return {"description": "The default of a behaviour test of drome: an output contract.",
            "output": {"checks": [check], "strength": "executable"}}


def log_of(w, job):
    return sch.log_of(w, job)


# --- the jobs that end


def cancel(w, job_id):
    """The owner's cancellation of the job through the API; waited for until drome records the
    job cancelled."""
    w.api.cancel(job=job_id)
    got = vw.wait_outcome(w, job_id, ENDED_WAIT)
    if got != "cancelled":
        raise AssertionError(f"the job {job_id} ended {got!r} after it was cancelled, not cancelled")


def cancelled_record(w, job_id):
    found = log_of(w, job_id).kind("cancelled")
    if not found:
        raise AssertionError(f"the log of {job_id} holds no cancelled record")
    return found[0]


def describe_j4(w, how, job="j4"):
    """j4, the scenario's job, described as it is to end; it is run to that end by finish(). Area
    5.12's BS-506 describes j1 the same ways."""
    s = state(w)
    s["j4"] = how
    w.job_name, w.node_name = job, NODE
    if how == "discharged":
        rc.discharged_job(w, job)
    elif how == "failed":
        w.node = {"kind": "derivation", "tools": [], "model": FAILING_MODEL}
        w.model_setup.append((FAILING_MODEL, "fault", {"fault": "404", "every": True}))
    elif how in ("abandoned", "cancelled"):
        bd.hold_node(w, NODE)
        if how == "abandoned":
            w.budget["deadlineSeconds"] = DEADLINE
            spec = w.program("n2")
            spec["tools"] = [programs.REPORTER]
            w.inputs["n2"] = [NODE]
            w.result = "n2"
    else:
        raise AssertionError(f"j4 ends {', '.join(ENDS)}, not {how}")


def finish(w):
    """j4 run to the end its Given described: its id, once drome records that outcome."""
    how = state(w)["j4"]
    if how is None:
        raise AssertionError("the scenario described no j4")
    if how == "failed" and FAILING_MODEL not in w.models:
        w.register_model(FAILING_MODEL)
    if how in ("discharged", "failed"):
        w.run()
    else:
        w.ensure_applied()
        w.wait_for(f"{NODE} of j4 polling its gate", lambda: bd.polling(w, NODE))
        if how == "abandoned":
            clock.advance(w, DEADLINE + 1)
        else:
            w.api.cancel(job=w.job_id)
    got = vw.wait_outcome(w, w.job_id, ENDED_WAIT)
    if got != how:
        raise AssertionError(f"{w.job_name} ended {got!r}, not {how}")
    return w.job_id


def finish_described(w, job):
    """BS-506: the job a Given described as ended (as j4, or as area 5.6's discharged job) run to
    that end, once drome has nothing more to append for it; then the number of records on its log
    and the state it ended in, for the step that checks a later request changed neither."""
    s = state(w)
    if s["j4"] is None:
        s["j4"] = "discharged"   # "j1 is discharged" is area 5.6's step (support/receipts.py)
    job_id = finish(w)
    w.settle()
    s["ended"] = {"job": job, "records": attempts_ended(w), "state": s["j4"]}
    return job_id


ATTEMPTS_WAIT = 90.0   # how long a finished job's attempts are given to end, under the suite's load
LOG_QUIET = 1.0        # how long the log must stay the same once they have, before it is counted


def unended(log):
    """The attempts of a log not yet over: started with no `attempt-ended`, or holding a claim, their
    last `lease` a `claim` or a `renew` (ARCHITECTURE.md, "Release": an ended attempt holds none)."""
    started = [r["body"].get("attempt") for r in log.kind("attempt-started")]
    ended = {r["body"].get("attempt") for r in log.kind("attempt-ended")}
    held = {}
    for r in log.kind("lease"):
        held[r["body"].get("attempt")] = r["body"].get("op") in ("claim", "renew")
    return [a for a in started if a not in ended or held.get(a)]


def attempts_ended(w):
    """The number of records of the job's log once every attempt of it has ended and released its
    claim, and the log has then stayed the same for LOG_QUIET seconds (#237). A job has its outcome
    before its last attempt has ended: an abandoned job's attempt ends once its unit is removed, which
    under load came 8.5 s after `abandoned`, its last records appended then."""
    import time
    deadline = time.time() + ATTEMPTS_WAIT
    last = None
    while True:
        log = w.log()
        left = unended(log)
        n = len(log.records)
        if not left and n == last:
            return n
        if time.time() > deadline:
            raise AssertionError(f"the attempts {left} of {w.job_name} had not ended {ATTEMPTS_WAIT:.0f} s "
                                 f"after it was {state(w)['j4']}" if left else
                                 f"the log of {w.job_name} kept growing {ATTEMPTS_WAIT:.0f} s after it was "
                                 f"{state(w)['j4']}: {n} records")
        last = None if left else n
        time.sleep(LOG_QUIET)


# --- following a finished job's status


class ApiFollower:
    """`GET /v0/jobs/<job>/status?follow=1` on drome's own socket: each line drome sends, as
    JSON, until it closes the stream; with the same reading as support/views.py's Follower."""

    def __init__(self, w, job_id):
        self.w, self.job_id = w, job_id
        self.messages, self.problem = [], None
        self.lock = threading.Lock()
        self.sock = None
        self.thread = threading.Thread(target=self.read, daemon=True)
        self.thread.start()

    def read(self):
        path = f"/v0/jobs/{quote(self.job_id, safe='')}/status?follow=1"
        try:
            conn = http.client.HTTPConnection("drome", timeout=FOLLOW_END + 30)
            s = socketlib.socket(socketlib.AF_UNIX, socketlib.SOCK_STREAM)
            s.settimeout(FOLLOW_END + 30)
            s.connect(str(self.w.drome.socket))
            conn.sock = self.sock = s
            conn.request("GET", path)
            response = conn.getresponse()
            if response.status >= 400:
                self.fail(f"drome answered GET {path} {response.status}: "
                          f"{response.read()[:400].decode('utf-8', 'replace')!r}")
                return
            while True:
                line = response.readline()
                if not line:
                    break
                if line.strip():
                    try:
                        with self.lock:
                            self.messages.append(json.loads(line))
                    except ValueError:
                        self.fail(f"drome sent a line that is not JSON: {line[:200]!r}")
        except (OSError, http.client.HTTPException) as e:
            self.fail(f"GET {path} failed: {type(e).__name__}: {e}")
        finally:
            try:
                if self.sock is not None:
                    self.sock.close()
            except OSError:
                pass

    def fail(self, problem):
        with self.lock:
            self.problem = self.problem or problem

    def wait_done(self, timeout=FOLLOW_END):
        self.thread.join(timeout)
        with self.lock:
            if self.problem:
                raise AssertionError(self.problem)
        if self.thread.is_alive():
            raise AssertionError(f"the follow of {self.job_id} through drome's API did not end within "
                                 f"{timeout:.0f} s, though the job had its outcome; it gave "
                                 f"{len(self.received())} messages")

    def received(self):
        with self.lock:
            return list(self.messages)

    def stop(self):
        try:
            if self.sock is not None:
                self.sock.shutdown(socketlib.SHUT_RDWR)
        except OSError:
            pass


def follow(w, surface, job_id):
    """The messages a follow of the finished job's status gave through `surface`, which must
    end."""
    if surface == "drome's API":
        follower = ApiFollower(w, job_id)
    else:
        follower = vw.Follower(w, surface, job_id)
    w.watchers.append(follower)
    try:
        follower.wait_done(FOLLOW_END)
    except AssertionError as e:
        raise AssertionError(f"{not_built(w)}{e}") from None
    return plain(follower.received())


DIGEST = re.compile(r"(sha256:)?[0-9a-f]{64}")


def failure_reason(w, job_id):
    """The reason the job's result gives for its failure, in words (ARCHITECTURE.md, `result`:
    `"failure": {"node", "class", "reason"}`): never a digest, which no person reads (issue #176).
    Where the result gives its reason only as a record's `text`, as OQ-22 stores a record's
    words, those words, read through it."""
    got = plain(w.api.view(job=job_id, show="result"))
    failure = got.get("failure") if isinstance(got, dict) else None
    if not isinstance(failure, dict):
        raise AssertionError(f"the result of {job_id} gives no failure: {json.dumps(got, default=str)[:400]}")
    reason = failure.get("reason")
    if not isinstance(reason, str) and failure.get("text") is not None:
        reason = written(w.api, {"kind": "failed", "body": failure}).get("reason")
    if not isinstance(reason, str) or not reason or DIGEST.fullmatch(reason):
        raise AssertionError(f"the result of {job_id} gives its failure's reason as {reason!r}, not "
                             f"words: {json.dumps(failure, default=str)[:400]}")
    return reason


def closing_problems(messages, ended, detail, text):
    """What keeps `messages` from being one message naming the outcome `ended`, with `detail`
    (("error", value) or ("reason", value), the other of the two null; or None, both null), and
    `text`."""
    if len(messages) != 1:
        return [f"the follow gave {len(messages)} messages, not one: "
                f"{json.dumps(messages, default=str)[:800]}"]
    m = messages[0]
    if not isinstance(m, dict):
        return [f"the follow gave {m!r}, not one object"]
    want = {"ended": ended, "error": None, "reason": None, "text": text}
    if detail:
        want[detail[0]] = detail[1]
    out = [f"its {k} is {m.get(k)!r}, not {v!r}" for k, v in want.items() if m.get(k) != v]
    for k in ("job", "at"):
        if k not in m:
            out.append(f"it has no {k}")
    if out:
        out = [f"the message {json.dumps(m, default=str)[:600]}: " + "; ".join(out)]
    return out


def cancelled_answer_problems(w, got, job_id):
    """What keeps `got`, a result's answer, from being the state `cancelled`, no artifact, no
    failure and no receipt, and `cancelled` naming the owner and the time of the job's cancelled
    record."""
    if not isinstance(got, dict):
        return [f"the result is {got!r}, not an object"]
    record = cancelled_record(w, job_id)
    out = []
    if got.get("state") != "cancelled":
        out.append(f"its state is {got.get('state')!r}, not cancelled")
    for k in ("artifact", "failure", "receipt"):
        if got.get(k) is not None:
            out.append(f"its {k} is {got.get(k)!r}, not null")
    c = got.get("cancelled")
    if not isinstance(c, dict):
        out.append(f"its cancelled is {c!r}, not {{\"by\", \"at\"}}")
    else:
        if c.get("by") != w.me():
            out.append(f"it was cancelled by {c.get('by')!r}, not the owner, {w.me()!r}")
        try:
            if abs(moment(c.get("at")) - moment(record.get("at"))) > 0.001:
                out.append(f"it was cancelled at {c.get('at')!r}, not at the cancelled record's time, "
                           f"{record.get('at')!r}")
        except (AssertionError, TypeError, ValueError):
            out.append(f"its cancelled at, {c.get('at')!r}, is not a time")
    return out

