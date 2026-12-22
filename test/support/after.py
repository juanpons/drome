# SPDX-License-Identifier: Apache-2.0
"""Area 5.16's support: effects after the result (BEHAVIOUR-SPECS.md, 5.16; ARCHITECTURE.md, "drome's
API, from area 5.16").

- **The job** is j1 of three nodes, named in the Background with its result first: the result `p1`,
  a program node that hands over an output of its own, read by `e1`, the scenario's node, which the
  Background makes an effect agent on the test model `tm`; and `n2`, a program node beside them that
  hands over an output and ends, with no edge to or from `p1`. The job carries the least contract,
  the measured check `chk-accept` that passes every result, and its decision is not held
  (environment.py), since the area exercises what follows it.
- **Order** is the job log's `seq` ("For the test session"). Where a Given makes `n2` run on, or end,
  before `p1` publishes, `p1` waits at its first step, a call to REPORTER held for it alone, which a
  watcher lets go once `n2` is where the Given put it: running, its own first step held at
  REPORTER and never let go by the test (BS-461), or recorded success (BS-462, BS-463).
- **`e1` held running** holds `tm`'s first request, which only `e1` makes, until the step that
  releases it (BS-461). **`e1` blocked** is an approval of `probe-acts` (mode `each`), the tests'
  user the policy's one approver, who never answers: an approval question is addressed to a person
  (BS-463). **The answer that fails** is `tm`'s final answer, a JSON string, under an output contract
  that asks for an object; with no escalation pool its `capability` failure asks a person, whose
  question the job's policy lets expire after one second with the action `fail`, drome started
  without the base policy's question deadline so that the job's own applies (BS-462).
- **The follow** is area 5.11's, through the Python library (support/views.py, Follower): it reads
  the job's outcome the moment its stream closes.
- **The receipt** is area 5.6's, read by the digest `view(show='result')` delivers; its `after` is
  `[{"node", "outcome", "class", "reason", "cancelledBy"}]`, one entry per node after the result.
"""
import json
import threading

from support import programs
from support.acceptance import set_check
from support.producers import produce
from support.world import ACCEPT_PASSES

DECIDED_WAIT = 90.0   # the longest the job is waited for to have an outcome
CANCEL_WAIT = 30.0    # how long a node not after the result is given to stop before e1 is let go
ENDS = ("discharged", "abandoned", "failed", "cancelled")  # the records that give a job its outcome
NODE_ENDS = ("success", "failed", "cancelled")
FAILING_SCHEMA = {"type": "object"}  # e1's output contract when its answer is to fail it
QUESTION_SECONDS = 1  # "at once": the least deadline the schema allows (SCHEMA.yaml, questions)


def state(w):
    return w.after


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def problems_or_none(problems):
    if problems:
        raise AssertionError("; ".join(problems))


# --- the job


def three_nodes(w, job, nodes, result):
    """The result, a program node handing over an output of its own; the first other node named,
    the scenario's node, which a later Given makes an agent; the rest program nodes that hand
    over an output and end."""
    if result not in nodes:
        raise AssertionError(f"{job}'s result {result} is not one of its nodes {nodes}")
    others = [n for n in nodes if n != result]
    w.job_name, w.node_name, w.node = job, others[0], {}
    w.result = result
    w.extra_nodes[result] = {}
    text = json.dumps({"output of": result, "nonce": programs.nonce()})
    w.producers.setdefault(result, {})["emit"] = programs.emit(text)
    w.emitted[result] = text.encode()
    produce(w, result)
    for n in others[1:]:
        w.extra_nodes[n] = {}
        produce(w, n)
    state(w).update({"result": result, "nodes": list(nodes)})


def contract_alone(w, job, check):
    """`accepts` of the job is `check` alone, measured, which passes every result."""
    of_job(w, job)
    set_check(w, check, ACCEPT_PASSES, measured=True)
    w.contract["accepts"] = {"checks": [check]}


def independent(w, node):
    """`node` declares no input, and no node declares its output; nor is it the result."""
    problems = []
    if w.inputs.get(node) or w.dataset_inputs.get(node):
        problems.append(f"{node} declares the inputs {w.inputs.get(node)} {w.dataset_inputs.get(node)}")
    readers = [n for n, srcs in w.inputs.items() if node in (srcs or [])]
    if readers:
        problems.append(f"{readers} declare the output of {node} as an input")
    if node == w.result_node():
        problems.append(f"{node} is the result of {w.job_name}")
    if node == w.node_name or not (w.node_spec(node).get("program")):
        problems.append(f"{node} is not one of the job's program nodes")
    problems_or_none(problems)
    state(w)["independent"] = node


def gate_match(node):
    return {"report": "gate", "node": node}


def gate(w, node):
    """`node` waits at its first step, a call to REPORTER held for it alone."""
    w.producers.setdefault(node, {})["gate"] = True
    produce(w, node)
    w.ensure_reporter().control("hold", {"match": gate_match(node)})


def the_result(w):
    result = state(w).get("result")
    if not result:
        raise AssertionError("the scenario's job was not described as one whose result is named")
    return result


def release_result_when(w, what, ready):
    """The result waits at its first step until `ready(api, reporter)` holds, checked by a watcher
    from the job's admission; then its gate alone is let go."""
    result = the_result(w)
    gate(w, result)
    reporter = w.ensure_reporter()

    def start():
        watch = ReleaseWhen(w.drome.socket, w.job_id, what, ready, reporter, gate_match(result))
        state(w)["watch"] = watch
        w.watchers.append(watch)
    w.after_applied.append(start)


def still_running_at_publication(w, node, src):
    """`node` waits at its first step, held at REPORTER and never let go by the test, and the
    result `src` publishes only once REPORTER has `node`'s call: `node`'s attempt is running then."""
    if src != the_result(w):
        raise AssertionError(f"{src} is not the result of {w.job_name}, {the_result(w)}")
    gate(w, node)

    def ready(api, reporter):
        return any((e.get("arguments") or {}).get("report") == "gate"
                   and (e.get("arguments") or {}).get("node") == node for e in reporter.received())
    release_result_when(w, f"{node} running at its first step", ready)
    state(w)["running"] = node


def has_ended(w, node, outcome):
    """`node`, a program that hands over its output and ends, has ended `outcome` before the
    result publishes: the result waits at its first step until view(show='state') says so."""
    if outcome != "success":
        raise AssertionError(f"{node} is a program that hands over its output and ends success, "
                             f"not {outcome}")
    if node == w.node_name or not w.node_spec(node).get("program"):
        raise AssertionError(f"{node} is not one of the job's program nodes")

    def ready(api, reporter):
        info = ((api.view(job=w.job_id, show="state") or {}).get("nodes") or {}).get(node) or {}
        return info.get("state") == outcome or info.get("outcome") == outcome
    release_result_when(w, f"{node} recorded {outcome}", ready)
    state(w)["ended"] = node


class ReleaseWhen:
    """From the job's admission, every `period` seconds: once ready(api, reporter) holds, lets go
    REPORTER's hold of `match` alone. A failure is kept in `errors`, for the step that needs it."""

    def __init__(self, socket, job, what, ready, reporter, match, period=0.2):
        from support.client import Api
        self.api, self.job, self.what, self.ready = Api(socket), job, what, ready
        self.reporter, self.match, self.period = reporter, match, period
        self.released = False
        self.errors = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop.is_set() and not self.released:
            try:
                if self.ready(self.api, self.reporter):
                    self.reporter.control("release", {"match": self.match})
                    self.released = True
            except Exception as e:  # noqa: BLE001 - kept; the step that needs it fails with it
                if len(self.errors) < 5:
                    self.errors.append(f"{type(e).__name__}: {e}")
            self._stop.wait(self.period)

    def problem(self):
        if self.released:
            return None
        return (f"the result was never let go, since {self.what} did not happen"
                + (f" ({'; '.join(self.errors)})" if self.errors else ""))

    def stop(self):
        self._stop.set()
        self._thread.join(5)


def watch_problem(w):
    watch = state(w).get("watch")
    return watch.problem() if watch else None


# --- e1: held, failing, blocked


def of_agent(w, node):
    if node != w.node_name or w.node.get("program") or not w.node.get("model"):
        raise AssertionError(f"{node} is not the job's agent node, {w.node_name}, on a test model")
    return w.node


def held_running(w, node):
    """`node`'s model holds its first request, which only `node` makes, until it is let go."""
    spec = of_agent(w, node)
    w.model_setup.append((spec["model"], "hold", {"request": 1}))
    state(w)["held"] = node


def fails_contract(w, model, node):
    """`node`'s output contract asks for an object, and `model`'s final answer is a JSON string: the
    output fails its contract, class `capability` (FS-84). The node declares no escalation pool."""
    spec = of_agent(w, node)
    if spec["model"] != model:
        raise AssertionError(f"{node} runs on {spec['model']}, not {model}")
    if (spec.get("recovery") or {}).get("capability"):
        raise AssertionError(f"{node} declares the escalation pool {spec['recovery']['capability']}")
    spec["output"] = {"schema": dict(FAILING_SCHEMA), "strength": "schema"}
    w.final_text = json.dumps(f"not an object {programs.nonce()}")
    state(w)["failing"] = node


def questions_expire(w, job, action):
    """The job's policy declares QUESTION_SECONDS and `action` for its questions, and drome is
    started again without the base policy's, so that a node declaring none takes the job's. A run
    then waits for the job's outcome, since a node blocked is not running (World.settle)."""
    if action != "fail":
        raise AssertionError(f"this area's questions expire with the action fail, not {action}")
    w.policy_of(job)["questions"] = {"deadlineSeconds": QUESTION_SECONDS, "onExpiry": action}
    w.reconfigure(channel=w.with_channel, agent=w.agent, expiry=False)
    w.during_run.append(lambda: wait_outcome(w, quietly=True))


def blocked_on_approval(w, node, tool, wait_blocked):
    """`node`'s every act waits for an approval (mode `each`), the tests' user the policy's one
    approver, who never answers; its model's first response calls `tool`. The wait for it to be
    blocked is left until every Given has run (World.before_when)."""
    spec = of_agent(w, node)
    if tool not in (spec.get("tools") or []) or w.classes.get(tool) != "acts":
        raise AssertionError(f"{node} is not granted {tool}, of class acts")
    spec["approval"] = {"mode": "each"}
    w.approvals_by_me()
    w.approver = None
    w.declare_call("act", tool)
    w.before_when.append(lambda: wait_blocked(w, node))
    state(w)["blocked"] = node


def wait_blocked(w, node):
    """Admits the job, and waits until `node` is blocked on its question; if it never is, says
    what the job held instead."""
    w.ensure_applied()
    try:
        return w.wait_for(f"{node} blocked on a question addressed to a person",
                          lambda: person_question(w, node))
    except AssertionError as e:
        r = outcome_record(w.log())
        why = (f"; {w.job_name} was recorded {r['kind']} at seq {r['seq']}, with {node} "
               f"{w.node_info(node).get('state')!r}" if r else "")
        problem = watch_problem(w)
        raise AssertionError(f"{e}{why}{'; ' + problem if problem else ''}") from None


def person_question(w, node):
    """`node` blocked, with one open question addressed to a person, once there is one."""
    info = w.node_info(node)
    qs = [q for q in info.get("questions") or [] if q.get("open")]
    if info.get("state") == "blocked" and qs and all(q.get("addressedTo") == "person" for q in qs):
        return qs
    return None


# --- running


def outcome_record(log):
    found = [r for r in log.records if r.get("kind") in ENDS]
    return found[0] if found else None


def wait_outcome(w, quietly=False):
    """Until the job's log has the record of its outcome; with `quietly`, a job that has none by
    then is left for the Then steps to find."""
    try:
        return w.wait_for(f"{w.job_name} recorded with an outcome",
                          lambda: outcome_record(w.log()), DECIDED_WAIT)
    except AssertionError:
        if not quietly:
            raise
        return None


def node_end(log, node):
    """`node`'s first `node` record with an outcome it ends with."""
    for r in log.kind("node", node=node):
        if r["body"].get("outcome") in NODE_ENDS or r["body"].get("state") in NODE_ENDS:
            return r
    return None


def released_and_ended(w, node, follower=None):
    """`node`'s attempt started, and what is not after the result given CANCEL_WAIT to stop; then
    what the job held at that moment is noted, `node`'s model let go, and the job run until `node`
    has ended, the job has its outcome and the follow, if one was started, has ended."""
    held = state(w).get("held")
    if held != node:
        raise AssertionError(f"{node} was not held running before this step")
    problem = watch_problem(w)
    if problem:
        raise AssertionError(problem)
    w.wait_attempt(node)
    other = state(w).get("running")
    if other:
        try:
            w.wait_for(f"{other} no longer running",
                       lambda: (w.node_info(other).get("state") not in ("admitted", "running")),
                       CANCEL_WAIT)
        except AssertionError:
            pass  # the Then steps say what did not happen
    log = w.log()
    state(w)["at release"] = {"seq": max((r.get("seq", 0) for r in log.records), default=0),
                              "outcome": outcome_record(log),
                              "follow ended": follower.done if follower else None}
    w.doubles[w.node["model"]].control("release")
    w.wait_for(f"{node} ended", lambda: node_end(w.log(), node), DECIDED_WAIT)
    wait_outcome(w, quietly=True)
    if follower:
        try:
            follower.wait_done(DECIDED_WAIT if outcome_record(w.log()) else 5)
        except AssertionError as e:
            state(w)["follow problem"] = str(e)
    w.settle()


# --- what the log says


def order_problems(log, decision, node):
    """What keeps the log from holding an `acceptance` record of `decision` before `node`'s first
    attempt-started record."""
    accepted = [r for r in log.kind("acceptance") if r["body"].get("decision") == decision]
    started = log.kind("attempt-started", node=node)
    if not accepted:
        return [f"the log holds no acceptance record deciding {decision!r}: "
                f"{[r['body'] for r in log.kind('acceptance')]}"]
    if not started:
        return [f"the log holds no attempt-started record of {node}"]
    if accepted[0]["seq"] >= started[0]["seq"]:
        return [f"the acceptance record is at seq {accepted[0]['seq']}, after {node}'s first attempt "
                f"started at seq {started[0]['seq']}"]
    return []


def at_decision_problems(log, node, outcome, release_seq):
    """What keeps `node`'s first record ending it `outcome` from following the accepting decision
    and coming before the node after the result was let go, at `release_seq`."""
    accepted = [r for r in log.kind("acceptance") if r["body"].get("decision") == "accepted"]
    ended = node_end(log, node)
    if not accepted:
        return ["the log holds no acceptance record deciding 'accepted'"]
    if not ended:
        return [f"the log holds no node record ending {node}: "
                f"{[r['body'] for r in log.kind('node', node=node)]}"]
    body = ended["body"]
    got = body.get("outcome") or body.get("state")
    out = []
    if got != outcome:
        out.append(f"{node} is ended {got!r} at seq {ended['seq']}, not {outcome!r}")
    if ended["seq"] < accepted[0]["seq"]:
        out.append(f"{node} ended at seq {ended['seq']}, before the decision at seq {accepted[0]['seq']}")
    if release_seq is not None and ended["seq"] > release_seq:
        out.append(f"{node} ended at seq {ended['seq']}, only after the node after the result was let "
                   f"go, when the log was at seq {release_seq}: not at the decision, at seq "
                   f"{accepted[0]['seq']}")
    return out


def only_after_problems(log, kind, node, node_outcome):
    """What keeps the job's `kind` record (`discharged`) from coming only after `node`'s record
    ending it `node_outcome`, and being the job's one record of an outcome."""
    ends = [r for r in log.records if r.get("kind") in ENDS]
    ended = node_end(log, node)
    if not ended:
        return [f"the log holds no node record ending {node}"]
    got = ended["body"].get("outcome") or ended["body"].get("state")
    out = []
    if got != node_outcome:
        out.append(f"{node} is ended {got!r} at seq {ended['seq']}, not {node_outcome!r}")
    if [r["kind"] for r in ends] != [kind]:
        out.append(f"the job's records of an outcome are {[(r['kind'], r['seq']) for r in ends]}, not "
                   f"one {kind!r}")
    for r in ends:
        if r["seq"] < ended["seq"]:
            out.append(f"{r['kind']} is recorded at seq {r['seq']}, before {node} was recorded "
                       f"{got!r} at seq {ended['seq']}")
    return out


# --- the receipt


def entry_problems(receipt, node, outcome, cls=None, reason=False, by=None, log=None):
    """What keeps the receipt's `after` from listing `node` alone, ended `outcome`: `failed` with
    the class `cls` and a reason, `cancelled` by `by`, or `success`, the fields it does not use null,
    and its outcome the one the log ends `node` with."""
    after = receipt.get("after") if isinstance(receipt, dict) else None
    if not isinstance(after, list):
        return [f"the receipt has no list `after`: its fields are "
                f"{sorted(receipt) if isinstance(receipt, dict) else receipt!r}"]
    listed = [e.get("node") if isinstance(e, dict) else e for e in after]
    if listed != [node]:
        return [f"the receipt lists {listed} after the result, not {node} alone"]
    e = after[0]
    out = []
    if e.get("outcome") != outcome:
        out.append(f"it lists {node} with the outcome {e.get('outcome')!r}, not {outcome!r}")
    want = {"class": cls, "cancelledBy": by}
    for field, value in want.items():
        if e.get(field) != value:
            out.append(f"its `{field}` is {e.get(field)!r}, not {value!r}")
    if reason:
        if not isinstance(e.get("reason"), str) or not e["reason"].strip():
            out.append(f"its `reason` is {e.get('reason')!r}, not a reason")
    elif e.get("reason") is not None:
        out.append(f"its `reason` is {e.get('reason')!r}, not null")
    if log is not None:
        ended = node_end(log, node)
        got = (ended["body"].get("outcome") or ended["body"].get("state")) if ended else None
        if got != e.get("outcome"):
            out.append(f"the log ends {node} {got!r}, and the receipt lists {e.get('outcome')!r}")
    return out


def receipt(w):
    """The receipt of what view(job, show='result') delivers, read by its digest, once the job has
    its outcome."""
    from support import receipts as rc
    wait_outcome(w)
    got = rc.delivered(w)
    artifact = got.get("artifact")
    if not (isinstance(artifact, str) and len(artifact) == 64):
        raise AssertionError(f"view(job={w.job_id}, show='result') delivers {got!r}, no artifact")
    return rc.receipt_of(w, artifact)


# --- fixes-7 (BS-465): what a node after the result reads runs on


def gated_runs_to_end(w, node):
    """`node`, held at its first step since it was "still running when the output of" the result
    "is published", is let go once the job's acceptance decision is recorded, so that it is still
    running when the result passes (FS-507's Verify, (3)); then the job runs until `node` has ended
    and, if it succeeded, until the scenario's node after the result has ended and the job has its
    outcome: a `node` the decision cancelled leaves its reader nothing to wait for, which the Then
    steps find. Let go at once, `node` could end while the check over the result still runs."""
    if state(w).get("running") != node:
        raise AssertionError(f"{node} was not held running when the result was published")
    problem = watch_problem(w)
    if problem:
        raise AssertionError(problem)
    w.wait_for(f"{w.job_name}'s acceptance decision recorded",
               lambda: [r for r in w.log().kind("acceptance") if r["body"].get("decision")],
               DECIDED_WAIT)
    w.ensure_reporter().control("release", {"match": gate_match(node)})
    ended = w.wait_for(f"{node} ended", lambda: node_end(w.log(), node), DECIDED_WAIT)
    got = ended["body"].get("outcome") or ended["body"].get("state")
    if got == "success":
        try:
            w.wait_for(f"{w.node_name} ended", lambda: node_end(w.log(), w.node_name), DECIDED_WAIT)
        except AssertionError:
            pass  # the Then steps say what did not happen
        wait_outcome(w, quietly=True)
    w.settle()


def started_after_problems(log, node, src):
    """What keeps `node`'s first attempt-started record from following the publication of `src`'s
    output."""
    published = [r for r in log.kind("publication") if r["body"].get("node") == src]
    started = log.kind("attempt-started", node=node)
    if not published:
        return [f"the log holds no publication of {src}'s output"]
    if not started:
        return [f"the log holds no attempt-started record of {node}"]
    if started[0]["seq"] <= published[0]["seq"]:
        return [f"{node}'s first attempt started at seq {started[0]['seq']}, before {src}'s output was "
                f"published at seq {published[0]['seq']}"]
    return []
