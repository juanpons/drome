# SPDX-License-Identifier: Apache-2.0
"""Area 5.7's support: the job's report and its status (BEHAVIOUR-SPECS.md, 5.7; ARCHITECTURE.md,
"drome's API, from area 5.7").

- **The jobs.** j1 is the Background of nothing: each scenario's Givens build it. BS-206's j1 is a
  program "p1", a program "q1" that blocks on a question to a person until it is answered, and an
  agent "n1" on the test model tm that reads both, makes two calls of a reads tool and answers:
  three model requests in one attempt, each reporting RESPONSE_TOKENS, priced apart for input and
  output, so that re-read, fresh and output spend are three different sums. BS-207's and BS-208's
  are in steps/reports.py.
- **What a report must hold** is recomputed here from the job log, never from drome's tables
  (FS-285, FS-286): the settlements' `tokensIn` and `tokensOut` for the split, the attempts of
  each program node for compute, the `check` and `acceptance` records for the checks, the
  `question` and `answer` records for the questions and the time spent waiting on people, the
  first record and the outcome for the time.
- **A subscriber** is the client's `view(job=job, show="status", follow=True)`, the push of
  area 5.7 under area 5.11's name, run as another user (the way support/answerers
  runs the client), one process that prints each message it receives as a line of JSON; a thread
  keeps the lines. The size of a message is that of its compact JSON: the client gives the
  message parsed.
"""
import json
import subprocess
import threading
import time

from support import answerers, reaper, renamed
from support import budget as bd
from support.records import Log, moment, name_of

RESPONSE_TOKENS = {"prompt_tokens": 100, "completion_tokens": 20}
PRICE = {"inputPerMTok": 5000, "outputPerMTok": 20000}  # dollars per million tokens
EPS = 1e-6
SECONDS = 0.05  # how far a figure may differ from the one recomputed from `at`, which has ms
SPOOL = 8192
QUESTION_POLICY = {"deadlineSeconds": 86400, "onExpiry": "fail"}  # as steps/questions.py has it
FIGURES = ("coverage", "outcome", "cost", "time", "waiting", "questions")
FOLDED = ("score", "quality", "total", "summary")
DECIDED = ("discharged", "abandoned", "failed")


def state(w):
    return w.sealed.setdefault("reports", {})


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


# --- the jobs


def price_model(w, model="tm"):
    """Every whole response of `model` reports RESPONSE_TOKENS, priced apart for input and
    output; the model is registered with that price."""
    w.prices[model] = dict(PRICE)
    w.model_setup.append((model, "usage", dict(RESPONSE_TOKENS)))
    if model in w.models:
        w.apply([w.model_manifest(model)])
    else:
        w.register_model(model)


def question_policy(w, approvers):
    policy = w.policy_of(w.job_name)
    policy["approvers"] = list(approvers)
    policy["questions"] = dict(QUESTION_POLICY)
    return policy


def completed_job(w, job, blocker):
    """j1 of BS-206: "p1" hands over an output, "q1" is `blocker`, a program script that blocks on
    a question and hands over an output once answered, and "n1" reads both, calls the reads tool
    twice and answers."""
    from support import programs
    w.job_name, w.node_name = job, "n1"
    w.node = {"kind": "derivation", "tools": [bd.TOOL], "model": "tm"}
    bd.reads_tool(w)
    price_model(w)
    w.script = bd.distinct_calls(bd.TOOL, 2)
    w.tm_by = "request"
    text = f'{{"answer": "p1 {programs.nonce()}"}}'
    spec = w.program("p1", programs.emit(text))
    spec["tools"] = []
    w.emitted["p1"] = text.encode()
    spec = w.program("q1", blocker)
    spec["tools"] = []
    w.emitted["q1"] = b'"done"'
    w.inputs["n1"] = ["p1", "q1"]
    question_policy(w, [answerers.PERSON_1])


# --- a subscriber


CHILD = r"""
import json, sys, types
req = json.load(sys.stdin)
mod = types.ModuleType("drome_client")
exec(compile(req["source"], "drome/client.py", "exec"), mod.__dict__)
def say(x):
    print(json.dumps(x, default=str)); sys.stdout.flush()
try:
    fn = getattr(mod.Client(socket=req["socket"]), "view", None)
    if fn is None:
        say({"missing": "view"})
    else:
        stream = fn(job=req["job"], show="status", follow=True)
        say({"ready": True})
        for message in stream:
            if isinstance(message, (bytes, bytearray)):
                message = bytes(message).decode("utf-8", "replace")
            if isinstance(message, str):
                message = json.loads(message)
            say({"message": message})
        say({"ended": True})
except mod.Refused as e:
    say({"refused": {"error": e.error, "reasons": e.reasons, "status": e.status, "body": e.body}})
except mod.NotReachable as e:
    say({"unreachable": str(e)})
except Exception as e:
    say({"raised": "%s: %s" % (type(e).__name__, e)})
"""


class Subscriber:
    """`view(job, show="status", follow=True)` run as `user`: the messages it has received, in order, and how it ended."""

    def __init__(self, w, user):
        self.user, self.job = user, w.job_id
        self.messages, self.problem, self.ended, self.ready = [], None, False, False
        request = {"source": answerers.client_source(), "socket": str(w.drome.socket),
                   "job": w.job_id}
        try:
            self.process = reaper.popen(answerers.command(user)[:-1] + [CHILD],
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE, text=True)
        except OSError as e:
            raise AssertionError(f"view() could not be run as {user}: {type(e).__name__}: {e}")
        self.process.stdin.write(json.dumps(request))
        self.process.stdin.close()
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self.read, daemon=True)
        self.thread.start()

    def read(self):
        for line in self.process.stdout:
            try:
                got = json.loads(line)
            except ValueError:
                continue
            with self.lock:
                if "message" in got:
                    self.messages.append(got["message"])
                elif "ended" in got:
                    self.ended = True
                elif "ready" in got:
                    self.ready = True
                elif "missing" in got:
                    self.problem = "not implemented: the client has no view()"
                elif "unreachable" in got:
                    self.problem = f"drome not reachable: view() as {self.user}: {got['unreachable']}"
                elif "refused" in got:
                    r = got["refused"]
                    self.problem = (f"drome refused view() from {self.user}: {r.get('status')} "
                                    f"{r.get('error')}: {r.get('reasons')}")
                elif "raised" in got:
                    self.problem = f"client view() as {self.user} raised {got['raised']}"

    def received(self):
        with self.lock:
            return list(self.messages)

    def check(self):
        """A subscription that failed to start is the step's failure, with drome's reason."""
        with self.lock:
            if self.problem:
                raise AssertionError(self.problem)

    def wait_for(self, what, ready, timeout=60.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.check()
            got = self.received()
            if ready(got):
                return got
            if self.process.poll() is not None and not self.thread.is_alive():
                break
            time.sleep(0.2)
        self.check()
        raise AssertionError(f"{what}: {len(self.received())} messages reached {self.user}, "
                             f"{[m.get('state') for m in self.received() if isinstance(m, dict)]}")

    def stop(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                self.process.kill()


def subscribe(w, user):
    sub = Subscriber(w, user)
    w.watchers.append(sub)
    return sub


def size_of(message):
    return len(json.dumps(message, separators=(",", ":"), ensure_ascii=False).encode())


# --- what the log says: the report


def model_requests(log):
    """[(attempt, seq, tokensIn, tokensOut, costUsd)] of every settled model request, in order."""
    attempt = {r["body"].get("call"): r["body"].get("attempt") for r in log.kind("intent")
               if (r["body"].get("target") or {}).get("kind") == "model"}
    out = []
    for r in log.kind("settlement"):
        b = r["body"]
        if b.get("call") in attempt:
            out.append((attempt[b["call"]], r["seq"], b.get("tokensIn") or 0, b.get("tokensOut") or 0,
                        b.get("costUsd") or 0.0))
    return out


def expected_split(log, price):
    """FS-285: within an attempt, a request re-reads min(tokensIn, the previous request's tokensIn
    + tokensOut), the rest of its tokensIn is fresh, the first request of an attempt all fresh;
    priced at the Model's input price, and tokensOut at its output price."""
    reread = fresh = out = 0
    tokens_in = tokens_out = 0
    previous = {}
    for attempt, _, t_in, t_out, _ in model_requests(log):
        before = previous.get(attempt)
        r = min(t_in, before[0] + before[1]) if before else 0
        reread += r
        fresh += t_in - r
        out += t_out
        tokens_in += t_in
        tokens_out += t_out
        previous[attempt] = (t_in, t_out)
    per = 1e6
    return {"tokensIn": tokens_in, "tokensOut": tokens_out,
            "rereadUsd": reread * price["inputPerMTok"] / per,
            "freshUsd": fresh * price["inputPerMTok"] / per,
            "outputUsd": out * price["outputPerMTok"] / per}


def expected_compute(log, programs):
    """{program node: seconds}: each attempt from its `attempt-started` to its `attempt-ended`."""
    node = log.attempt_node()
    started = {r["body"]["attempt"]: moment(r["at"]) for r in log.kind("attempt-started")}
    seconds = {n: 0.0 for n in programs}
    for r in log.kind("attempt-ended"):
        a = r["body"].get("attempt")
        if node.get(a) in seconds and a in started:
            seconds[node[a]] += moment(r["at"]) - started[a]
    return seconds


def expected_checks(log):
    """{(check, version): [passed, failed, {nodes judged}]}, from the `check` records of the
    output contracts and the checks of the `acceptance` records, which judge the result."""
    node = log.attempt_node()
    out = {}

    def count(key, result, judged):
        entry = out.setdefault(key, [0, 0, set()])
        if result in ("pass", "passed", "accepted"):
            entry[0] += 1
        elif result in ("fail", "failed", "rejected"):
            entry[1] += 1
        entry[2].add(judged)

    for r in log.kind("check"):
        b = r["body"]
        count((name_of(b.get("check")), str(b.get("version"))), b.get("result"), node.get(b.get("attempt")))
    for r in log.kind("acceptance"):
        b = r["body"]
        produced = [p["body"].get("node") for p in log.kind("publication")
                    if p["body"].get("artifact") == b.get("result")]
        for c in b.get("checks") or []:
            count((name_of(c.get("check") or c.get("name")), str(c.get("version"))),
                  c.get("outcome", c.get("result")), produced[-1] if produced else None)
    return out


def expected_questions(log):
    """[(question, node, addressedTo, asked, answered)] with moments in seconds, answered None
    while open."""
    answered = {}
    for r in log.kind("answer"):
        answered.setdefault(r["body"].get("question"), moment(r["at"]))
    return [(r["body"].get("question"), r["body"].get("node"), r["body"].get("addressedTo"),
             moment(r["at"]), answered.get(r["body"].get("question")))
            for r in log.kind("question")]


def person_intervals(log, ended):
    """[(start, end)] of every question while it was open to a person: from when it is addressed to
    one, or when its route first offers it to one (an `offered` record to `person`), until it is
    answered, or `ended` while it is open (ARCHITECTURE.md, "drome's API, from area 5.7")."""
    answered = {}
    for r in log.kind("answer"):
        answered.setdefault(r["body"].get("question"), moment(r["at"]))
    offered = {}
    for r in log.kind("offered"):
        if r["body"].get("to") == "person":
            offered.setdefault(r["body"].get("question"), moment(r["at"]))
    out = []
    for r in log.kind("question"):
        q = r["body"].get("question")
        start = moment(r["at"]) if r["body"].get("addressedTo") == "person" else offered.get(q)
        if start is not None:
            out.append((start, answered.get(q, ended)))
    return out


def state_changes(records):
    """The `node` records that change a node's state: a record that repeats the state before it
    is no change, so of a run of equal states the first counts (ARCHITECTURE.md, "drome's API,
    from area 5.7", "Status, pushed")."""
    out, last = [], None
    for r in records:
        state = r["body"].get("state")
        if state != last:
            out.append(r)
        last = state
    return out


def union_seconds(intervals):
    """The length of the union of [start, end] intervals: overlapping ones count once."""
    total, end = 0.0, None
    for a, b in sorted(intervals):
        if end is None or a > end:
            total += b - a
            end = b
        elif b > end:
            total += b - end
            end = b
    return total


def outcome_record(log):
    found = [r for k in DECIDED for r in log.kind(k)]
    return min(found, key=lambda r: r["seq"]) if found else None


def read_log(w):
    return Log(w.api.view(job=w.job_id, show="log")["records"])


# --- questions, driven from the log


WHY = "which repository is meant?"
OPTIONS = ["drome", "drome-tester"]


def fail_step(reason=WHY):
    """tm answers with a call to drome_fail, class underspecified, which blocks the node with a
    question (FS-105, FS-209)."""
    return {"call": {"name": renamed.end_tool(), "arguments": {"class": "underspecified",
                                                         "reason": reason, "options": OPTIONS}}}


def open_question_of(log, node):
    """The id of the latest question of `node` that has no answer record, or None."""
    answered = {r["body"].get("question") for r in log.kind("answer")}
    found = [r["body"].get("question") for r in log.kind("question")
             if r["body"].get("node") == node and r["body"].get("question") not in answered]
    return found[-1] if found else None


def wait_question(w, node, other_than=None):
    """The open question of `node`, a new one if `other_than` is given."""
    def find():
        q = open_question_of(read_log(w), node)
        return q if q and q != other_than else None
    return w.wait_for(f"{node} blocked on a new question" if other_than else f"{node} blocked on a question",
                      find)


def to_person(w, q):
    """Waits until `q` is offered to a person, "sa" passing it on if it is offered to "sa" first."""
    passed = set()

    def reached():
        found = [r for r in read_log(w).kind("offered") if r["body"].get("question") == q]
        if any(r["body"].get("to") == "person" for r in found):
            return found
        if found and found[-1]["body"].get("to") == "scheduler" and q not in passed:
            passed.add(q)
            answerers.ok(w.drome.socket, answerers.SCHEDULING_AGENT, "pass_question", w.job_id, q)
        return None
    w.wait_for(f"the question {q} offered to a person", reached)


def answer(w, q, text="Go on."):
    answerers.ok(w.drome.socket, answerers.PERSON_1, "answer", w.job_id, q, text)


def decided(w, timeout=90.0):
    w.run()
    w.wait_for(f"the outcome of {w.job_name}", lambda: outcome_record(read_log(w)), timeout)
    w.settle()


# --- fixes-9: drome's clock never goes back (BS-535)


def stamped_back(records):
    """Each record, in the order of `seq`, whose `at` is before the record's before it, said."""
    out, before = [], None
    for r in records:
        at = moment(r["at"]) if r.get("at") else None
        if at is not None and before is not None and at < before[1]:
            out.append(f"seq {r['seq']} ({r.get('kind')}) at {r['at']}, after seq {before[0]} at "
                       f"{before[2]}")
        if at is not None and (before is None or at >= before[1]):
            before = (r["seq"], at, r["at"])
    return out


def negative_seconds(value, path=""):
    """The paths of every number under a key that names a duration in seconds that is below 0."""
    out = []
    if isinstance(value, dict):
        for k, v in value.items():
            here = f"{path}.{k}" if path else k
            if (isinstance(v, (int, float)) and not isinstance(v, bool)
                    and "seconds" in k.lower() and v < 0):
                out.append(here)
            else:
                out += negative_seconds(v, here)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out += negative_seconds(v, f"{path}[{i}]")
    return out
