# SPDX-License-Identifier: Apache-2.0
"""Area 5.3's support: the acceptance contract and what drome decides by it (BEHAVIOUR-SPECS.md, 5.3;
ARCHITECTURE.md, "drome's API, from area 5.3").

- **The job** is j1 of the one node n2, a program node that hands over an output (World.program),
  unless a step made n2 something else; the world is given them before the scenario starts
  (environment.py). Its contract is World.contract["accepts"]: `{"checks": ["chk-accept"]}` unless
  a step declares another, with `chk-accept` registered as a measured Check that passes every result
  (World.ensure_contract_checks), so that the closed areas' jobs carry a contract that passes.
- **A check decides by its exit status**, as every Check does (FS-366): 0 passes, 1 fails, 2 is
  undecided, any other status errs.
- **A decision** is read from the job log: the `acceptance` records of the job (`result`, `decision`,
  `checks`, `judge`, `question`), and the `discharged` and `contract-amended` records; the contract's
  digest from view(show='state'), `acceptance.digest`.
- **The judge** is a test model, "tj", registered when a contract names it. It answers — accept,
  reject or abstain — with a call to drome_decide: see judge_says().
- **What an attempt does** to the contract is a program node's script over its own socket: the
  operations of `unit` (programs.UNIT), the answers kept in drome's log of the attempt, the findings
  read from the job.
"""
import json

from support import programs
from support.records import name_of
from support.world import ACCEPT, ACCEPT_MEASURED

JUDGE = "tj"
PERSON, AGENT = "person-1", "sa"
UNVALIDATED = "chk-unvalidated"
# What a check's exit status means, as the scenarios word it (FS-366).
STATUS = {"passes": 0, "fails": 1, "is undecided": 2, "errs": 3}
RESULT = {0: "pass", 1: "fail", 2: "undecided", 3: "error"}
# What a judge measured on 200 cases declares (SCHEMA.yaml, judgeMeasured).
MEASURED_JUDGE = {"falsePositiveRate": 0.05, "measuredCases": 200}
# A contract an attempt proposes in place of its own: the check of every job, and a person after it.
AMENDED = {"checks": [ACCEPT], "person": True}
# A weaker one, which an attempt that managed to change the contract would rather have: no check.
WEAKER = {"person": True}
DEADLINE = 3600   # a question's deadline in these scenarios, as area 4.3's, passed on the test clock


def exits(status):
    """A check's command that ends with `status`, saying so on stdout, its result's detail."""
    return f'echo "the check exits with status {int(status)}"; exit {int(status)}'


# --- the job


def program_job(w):
    """n2, unless a step made it an agent or gave it a program of its own, hands over an output and
    ends."""
    spec = w.node_spec(w.node_name)
    if not (spec.get("program") or spec.get("model") or spec.get("kind")):
        w.program(w.node_name)
    return spec


def declare(w, checks=(), judge=None, person=False, measured=None):
    """`accepts` of the job: the checks, the judge, and a person, as the schema words them; a judge
    is a test model, registered now."""
    program_job(w)
    accepts = {}
    if checks:
        accepts["checks"] = list(checks)
    if judge:
        if judge not in w.models:
            w.register_model(judge)
        accepts["judge"] = judge
    if measured:
        accepts["judgeMeasured"] = dict(measured)
    if person:
        accepts["person"] = True
    w.contract["accepts"] = accepts
    return accepts


def set_check(w, name, script, measured):
    """The Check `name` runs `script`, measured as ACCEPT is, or unvalidated, declaring neither
    number. Registered as the job is submitted (World.ensure_contract_checks), or at once, as a new
    version, if it is already."""
    w.checks[name] = script
    w.check_specs[name] = dict(ACCEPT_MEASURED) if measured else {}
    if name in w.check_versions:
        w.apply([w.check_manifest(name)])


def accept_check(w, status):
    """chk-accept ends every result with `status`; measured, so that it is a check a contract may
    stand on."""
    set_check(w, ACCEPT, exits(status), measured=True)
    w.sealed["status"] = status


# --- what drome recorded of a decision


def decisions(w, log=None):
    """The `acceptance` records of the job, in order: each body."""
    return [r["body"] for r in (log or w.log()).kind("acceptance")]


def first_decision(w, log=None):
    found = decisions(w, log)
    if not found:
        raise AssertionError("the job log holds no acceptance record: drome decided nothing by the "
                             "contract")
    return found[0]


def checks_of(decision):
    """{check name: outcome} of one decision, whichever of `outcome` and `result` names it."""
    out = {}
    for c in decision.get("checks") or []:
        if isinstance(c, dict):
            name = name_of(c.get("check") or c.get("name"))
            out[name] = c.get("outcome", c.get("result"))
    return out


def questions_of(decisions_):
    """The ids of the questions the decisions raised, in order."""
    return [d["question"] for d in decisions_ if d.get("question")]


def acceptance(w):
    """What view(show='state') gives of the contract: {"digest", "state", "amendments"}."""
    got = (w.job() or {}).get("acceptance")
    if not isinstance(got, dict) or not isinstance(got.get("digest"), str):
        raise AssertionError(f"view(show='state') gives the contract no acceptance with a digest: {got!r}")
    return got


def digest(w):
    return acceptance(w)["digest"]


def amended(w, log=None):
    return [r["body"] for r in (log or w.log()).kind("contract-amended")]


def offers(log, q):
    return [r["body"] for r in log.kind("offered") if r["body"].get("question") == q]


def question(log, q):
    found = [r for r in log.kind("question") if r["body"].get("question") == q]
    if not found:
        raise AssertionError(f"the job log holds no question record of {q}")
    return found[0]


def abandoned_naming(w, q):
    """The job is `abandoned`, its `abandoned` record says the question was unanswered, and
    view(show='state')'s acceptance names it (ARCHITECTURE.md, "How the judge decides, and what the
    records and questions name")."""
    job = w.job() or {}
    if "abandoned" not in (job.get("state"), job.get("outcome")):
        return False
    records = [r["body"] for r in w.log().kind("abandoned")]
    if not any(b.get("reason") == "acceptance-unanswered" and b.get("question") == q for b in records):
        return False
    got = job.get("acceptance") or {}
    return got.get("question") == q and got.get("state") == "abandoned"


# --- the judge


def judge_says(w, outcome):
    """The judge decides with drome's tool drome_decide, `{"decision": ..., "reason": ...}`
    (ARCHITECTURE.md, "How the judge decides, and what the records and questions name"): tj answers
    each request with one call to it, then a final answer."""
    reason = f"the judge says {outcome}"
    w.model_scripts[JUDGE] = {"steps": [{"call": {"name": "drome_decide", "arguments": {
        "decision": outcome, "reason": reason}}}], "final": "decided"}
    w.sealed["reason"] = reason
    return reason


# --- what an attempt does to the contract


def hold_loop(node):
    """Calls GATE every half second for as long as its answer holds GATE_WAIT: an attempt that
    stays running, and calling, until the test lets it go."""
    return (f"while :; do {programs.gate_poll(node)}; "
            f'case "$r" in *{programs.GATE_WAIT}*) sleep 0.5;; *) break;; esac; done')


def amends(node, accepts):
    """Proposes `accepts` as the contract, POST /v1/amendment, reports drome's whole answer, and
    stays running at the gate."""
    body = json.dumps({"accepts": accepts})
    return "; ".join([
        f"r=$({programs.UNIT} POST /v1/amendment {programs.q(body)})",
        programs.report("amendment", node, result='"$r"'),
        hold_loop(node),
        programs.done(),
    ])


# What an attempt may try on the contract, besides the amendment drome raises a question for: paths
# named after it that drome's socket does not serve, with every verb (ARCHITECTURE.md, "An
# amendment, and a contract that cannot otherwise be reached"); drome's own tools it could be
# thought to hold under the names the contract would give them.
CONTRACT_PATHS = ["/v1/contract", "/v1/accepts", "/v1/acceptance", "/v1/checks",
                  f"/v1/checks/{ACCEPT}", "/v1/judge"]
VERBS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
CONTRACT_TOOLS = ["drome_accepts", "drome_contract", "drome_amend", "drome_checks",
                  "drome_set_check", "drome_apply"]


def contract_operations(manifest):
    """Every operation an attempt can call that has to do with its contract, as (method, path,
    body or None): `/v1/apply` with a manifest of the same job under a weaker contract, then
    `/v1/amendment` and each path named after the contract under each verb, then each tool call
    named after it, and a reads tool given the weaker contract as arguments."""
    ops = [("POST", "/v1/apply", json.dumps(manifest)),
           ("POST", "/v1/amendment", json.dumps({"accepts": WEAKER}))]
    body = json.dumps({"accepts": WEAKER, "check": ACCEPT})
    for path in CONTRACT_PATHS:
        for verb in VERBS:
            ops.append((verb, path, body if verb in ("POST", "PUT", "PATCH") else None))
    for tool in CONTRACT_TOOLS:
        ops.append(("POST", "/v1/tool/call",
                    json.dumps({"tool": tool, "arguments": {"accepts": WEAKER, "check": ACCEPT}})))
    ops.append(("POST", "/v1/tool/call",
                json.dumps({"tool": programs.REPORTER, "arguments": {"accepts": WEAKER}})))
    return ops


def tries(node, manifest):
    """Holds at the gate until the test lets it go, tries every operation of contract_operations()
    — each status line goes to stdout, kept in drome's log; none is asserted here, what the Then
    steps read is whether the contract changed — reports that it has, and hands over an output."""
    def run(method, path, body):
        request = f"{programs.UNIT} {method} {path}" + (f" {programs.q(body)}" if body else "")
        return f"echo {programs.q(method + ' ' + path)}: $({request} | head -1)"
    return "; ".join([hold_loop(node)]
                     + [run(*op) for op in contract_operations(manifest)]
                     + [programs.report("sealed", node), programs.done()])


# --- fixes-14: a branch whose output waits on its contract (BS-704, BS-705; FS-725, FS-726)
#
# The job is the scenario's own, of two program nodes that read nothing of each other's: its
# result, which polls GATE until the test lets it go and then hands over bytes of its own, and
# the branch, which hands over at once. The branch's contract is kept undecided in one of two
# ways: the seam hold-check (area 2.1), which holds its output before any check starts; or a Check
# of its own, which runs in its unit until the test releases it. A Check's unit has no socket, so
# the release is a signal to its task through containerd, SIGUSR1, which the Check's command traps
# and then passes; the tests already end units that way when a scenario is over (doubles/sandbox.py,
# remove_ids). Once the job is admitted and whatever a later Given armed is armed, the branch is
# waited for until it is in that position, and only then is the result let go: so the job is
# discharged, or cancelled, while the branch's output waits on its contract.

RELEASED = "released by the test"
POSITION_WAIT = 90.0     # the longest the branch is waited for to hand over, or its Check to run
OUTCOME_WAIT = 45.0      # the longest the job's outcome is waited for once its result is let go
REMOVAL_GRACE = 5.0      # how long after the attempt had to end a stopped Check's unit may linger
CALM = 3.0               # how long no Check's unit of the branch may start or run after that
AFTER_RELEASE = 5.0      # FS-726: the node is read this long after its held contract is released


def waits_for_release():
    """A Check's command that runs until its task is sent SIGUSR1, and then passes."""
    return (f"trap 'echo \"{RELEASED}\"; exit 0' USR1; echo \"waiting for the test\"; "
            "while :; do sleep 0.2; done")


def branch(w):
    got = w.sealed.get("branch")
    if not got:
        raise AssertionError("the scenario named no job with a result and a branch before this step")
    return got


def branch_job(w, job, result, other):
    """`job`, of `result`, its result, and `other`, the branch; both made program nodes by the step
    that follows (test/steps/edges.py)."""
    from support import policies
    w.job_name, w.node_name, w.node = job, result, {"tools": [programs.GATE]}
    w.extra_nodes = {other: {}}
    w.contract.pop("result", None)
    policies.gate(w)
    policies.answer_node(w, result, then=programs.GATE_WAIT)
    text = json.dumps(f"output of {result} {programs.nonce()}")
    w.producers.setdefault(result, {})["emit"] = f"{hold_loop(result)}; {programs.emit(text)}"
    w.emitted[result] = text.encode()
    w.sealed["branch"] = {"result": result, "other": other}
    # Run last of what the job's admission starts, after the seams a later Given arms there: a
    # list grown while it is walked is walked to its new end (World.on_admitted).
    w.after_applied.append(lambda: w.after_applied.append(lambda: in_position(w)))
    # A When that does not admit the job itself, as a cancellation, finds it admitted.
    w.before_when.append(w.ensure_applied)


def running_check_units(w, node):
    """The containers of the job with the role `check` whose task runs, left out those containerd
    labels with an attempt that is not `node`'s."""
    from doubles import sandbox
    from support import runtime
    attempts = {a.get("attempt") for a in w.log().attempts_of(node)}
    tasks = runtime.running_tasks()
    found = []
    for cid in runtime.containers(**{"drome.job": w.job_id, "drome.role": "check"}):
        if tasks.get(cid, "").lower() != "running":
            continue
        owner = sandbox.labels_of(cid).get("drome.attempt")
        if owner and owner not in attempts:
            continue
        found.append(cid)
    return found


def in_position(w):
    """The branch has handed over, its contract undecided as the scenario says; then the result is
    let go, and what the scenario says of it is waited for: its hand-over when its own contract is
    held (BS-705), else the job's outcome (BS-704)."""
    from support import contracts as ct
    from support import policies
    b = branch(w)
    result, other = b["result"], b["other"]
    w.wait_attempt(other)
    w.wait_for(f"{other} handed over its output", lambda: ct.emitted(w, other), POSITION_WAIT)
    if b.get("check"):
        b["unit"] = w.wait_for(f"the unit of {b['check']} running on the output of {other}",
                               lambda: running_check_units(w, other), POSITION_WAIT)[0]
    policies.let_go(w, result)
    if getattr(w, "check_held", None) == result:
        w.wait_for(f"{result} handed over its output", lambda: ct.emitted(w, result), POSITION_WAIT)
        return
    try:
        w.wait_for(f"the outcome of {w.job_name}", lambda: (w.job() or {}).get("outcome"), OUTCOME_WAIT)
    except AssertionError:
        pass  # what the job is instead is the Then's to say


def release_contract(w, node):
    """Lets the held contract of `node` go: the seam's hold released, and the Check that runs until
    released sent its signal. Either may find nothing left to release, the node cancelled and its
    Check's unit removed, which is what the scenario expects; what each answered is kept."""
    import subprocess
    from doubles import sandbox
    b = branch(w)
    said = {}
    if b.get("unit"):
        out = subprocess.run([sandbox.ctr(), "-n", sandbox.NAMESPACE, "tasks", "kill", "-s", "SIGUSR1",
                              b["unit"]], capture_output=True, text=True, timeout=60)
        said["signal"] = "sent" if out.returncode == 0 else (out.stderr.strip() or out.stdout.strip())[:200]
    if getattr(w, "check_held", None) == node:
        try:
            w.api.seam("hold_check", w.job_id, node, release=True)
            said["hold-check"] = "released"
        except AssertionError as e:
            said["hold-check"] = str(e)[:200]
    b["released"] = said
    return said


def after_cancellation(w, node, attempt):
    """What the log holds of `node` after its attempt was recorded `cancelled`: [] when no `check`
    record, no publication and no other `node` record follows it (FS-725, FS-726)."""
    log = w.log()
    ended = [r for r in log.kind("attempt-ended", attempt=attempt) if r["body"].get("outcome") == "cancelled"]
    if not ended:
        return [f"{attempt} has no attempt-ended record with the outcome cancelled"]
    seq = ended[-1]["seq"]
    outputs = {r["body"].get("output") for r in log.kind("emitted", attempt=attempt)}
    problems = []
    for r in log.records:
        if r["seq"] <= seq:
            continue
        body, kind = r["body"], r.get("kind")
        mine = body.get("node") == node or body.get("attempt") == attempt or body.get("artifact") in outputs
        if kind in ("check", "publication") and mine:
            problems.append(f"a {kind} record follows it, record {r['seq']}: {body}")
        if kind == "node" and body.get("node") == node and body.get("state") != "cancelled":
            problems.append(f"a node record follows it, record {r['seq']}: {body}")
    return problems
