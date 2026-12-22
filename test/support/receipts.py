# SPDX-License-Identifier: Apache-2.0
"""Area 5.6's support: the receipt of a delivered result and what the log says it must hold
(BEHAVIOUR-SPECS.md, 5.6; ARCHITECTURE.md, "drome's API, from area 5.6").

- **The job** is j1, whose node n1 is an agent on the test model tm, which answers once and costs
  RESPONSE_USD: its result is n1's output, passed by the default contract (a measured check that
  passes every result). A step that says more of the lineage gives it a Dataset to read, a second
  check, or a Dataset private to a principal. "j2" of BS-279 is the same world under another name,
  a job out of budget (support/budget.py, first_result_passes_only).
- **A receipt** is read by the digest of the delivered artifact, `artifact(digest, receipt=True)`; the
  result of a job comes with it, `view(job=job, show='result')["receipt"]`, through the library, the CLI
  (`drome result <job>`) and the MCP server (the tool `result`).
- **What it must hold** is recomputed here from the job log, never from drome's tables: the
  `acceptance` records of the result, the `check` records of every attempt of the lineage, the
  `attempt-started` records of each node, the `settlement` records' `costUsd`, and the Model the
  node was admitted with.
"""
import json

from support import acceptance as ac
from support import budget as bd
from support import programs, renamed
from support.records import name_of
from support.world import ACCEPT

RESPONSE_USD = 0.01  # what n1's one response costs
PUBLIC = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}
DECIDED_WAIT = 90.0  # the longest a job is waited for to be discharged or abandoned
EPS = 1e-6
SURFACES = ("the MCP server", "the CLI", "the Python library")


def state(w):
    return w.sealed.setdefault("receipt", {})


# --- the job


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def discharged_job(w, job):
    """j1: n1, an agent on tm that answers once, at a price, with the default contract."""
    w.job_name, w.node_name = job, "n1"
    w.node = {"kind": "derivation", "tools": [], "model": "tm"}
    bd.price(w, "tm", RESPONSE_USD)


def escalated_job(w, job, node, first, pool, cls, second):
    """BS-449: the Background's world under another name, its one agent node on the test model
    `first`, declaring the escalation pool `pool`, which its policy allows. `first` answers every
    request with drome's fail tool, class `cls`, and `second`, the model escalated to, with its
    final answer, the result."""
    if first not in pool or second not in pool or pool.index(second) <= pool.index(first):
        raise AssertionError(f"{node} escalates from {first} to {second} only if both are in its pool "
                             f"{pool}, in that order")
    w.job_name, w.node_name = job, node
    for m in pool:
        if m not in w.models:
            w.register_model(m)
    w.node = {"kind": "derivation", "tools": [], "model": first,
              "recovery": {"capability": {"pool": list(pool)}}}
    w.policy_of(job).setdefault("recovery", {})["escalationModels"] = list(pool)
    w.model_scripts[first] = {"steps": [{"call": {"name": renamed.end_tool(), "arguments": {
        "class": cls, "reason": f"{first} cannot do this"}}}], "by": "assistant"}
    w.model_scripts[second] = {"steps": [], "by": "assistant"}
    state(w)["escalated"] = (node, first, cls, second)


def escalation_problems(w, log):
    """What keeps the log from showing the escalation the scenario set up: a first attempt on
    `first` failed with `cls`, then one on `second` that succeeded and made the published result."""
    node, first, cls, second = state(w)["escalated"]
    started = log.attempts_of(node)
    if len(started) < 2:
        return [f"{node} has {len(started)} attempts, {[name_of(s.get('model')) for s in started]}"]
    out = []
    a1, a2 = started[0].get("attempt"), started[-1].get("attempt")
    if name_of(started[0].get("model")) != first:
        out.append(f"its first attempt ran on {started[0].get('model')!r}, not {first}")
    if not [r for r in log.kind("attempt-ended", attempt=a1) if r["body"].get("class") == cls]:
        out.append(f"its first attempt did not fail with the class {cls}: "
                   f"{[r['body'] for r in log.kind('attempt-ended', attempt=a1)]}")
    if name_of(started[-1].get("model")) != second:
        out.append(f"its last attempt ran on {started[-1].get('model')!r}, not {second}")
    if not [r for r in log.kind("emitted", attempt=a2)]:
        out.append(f"its last attempt, on {second}, handed over no output")
    return out


def abandoned_job(w, job):
    """The job of BS-191 under another name: its budget is exhausted by the third response, and
    its best sample, the first result, passes one of its two checks."""
    w.job_name, w.node_name = job, "n1"
    ac.declare(w, checks=["chk-a", "chk-b"])
    bd.first_result_passes_only(w, "chk-a", "chk-b", 0.40)


def reads_dataset(w, node, name, labels):
    """`node` declares as an input the one item of the Dataset `name`, labelled `labels`: bytes of
    this scenario's own, imported once."""
    w.api  # noqa: B018 - drome must be there before anything is set up for it
    w.datasets[name] = labels
    w.apply([w.dataset_manifest(name)])
    data = json.dumps(f"item of {name} {programs.nonce()}").encode()
    got = w.api.import_artifact(name, data)
    digest = got.get("digest") if isinstance(got, dict) else None
    if not isinstance(digest, str) or len(digest) != 64:
        raise AssertionError(f"import_artifact({name}) answered {got!r}, not {{\"digest\"}}")
    w.imported[name] = [digest]
    declared = w.dataset_inputs.setdefault(node, [])
    if name not in declared:
        declared.append(name)


# --- running it to a delivered result


def decided(w):
    """Runs the job, then waits until drome has recorded its outcome."""
    w.run()
    w.wait_for(f"the outcome of {w.job_name}",
               lambda: [k for k in ("discharged", "abandoned", "failed") if w.log().kind(k)],
               DECIDED_WAIT)
    w.settle()


def published(w, node=None):
    """The digest of the last output `node` published."""
    node = node or w.node_name
    found = [r["body"].get("artifact") for r in w.log().kind("publication")
             if r["body"].get("node") == node]
    if not found:
        raise AssertionError(f"the log of {w.job_name} holds no publication of {node}")
    return found[-1]


def delivered(w):
    """What view(job=job, show='result') gives: {"state", "artifact", "receipt"}."""
    got = w.api.view(job=w.job_id, show="result")
    if not isinstance(got, dict):
        raise AssertionError(f"view(job={w.job_id}, show='result') gives {got!r}, not an object")
    return got


def receipt_of(w, digest):
    got = w.api.artifact(digest, receipt=True)
    if not isinstance(got, dict):
        raise AssertionError(f"artifact({digest}, receipt=True) gives {got!r}, not an object")
    return got


def result_object(doc):
    """The object a surface answered `result` with: the answer itself, or the one a wrapper
    carries under "result"."""
    if isinstance(doc, dict) and "artifact" not in doc and isinstance(doc.get("result"), dict):
        return doc["result"]
    return doc


# --- what the log says


def check_key(c):
    return (name_of(c.get("check")), str(c.get("version")), c.get("result"))


def expected_checks(log, artifact):
    """[(role, check, version, result, judged)] of the result: the checks of the acceptance
    record that decided it, and those of the `check` records of the output contracts."""
    out = []
    for r in log.kind("acceptance"):
        body = r["body"]
        if body.get("result") != artifact:
            continue
        for c in body.get("checks") or []:
            out.append(("acceptance", name_of(c.get("check") or c.get("name")), str(c.get("version")),
                        c.get("outcome", c.get("result")), artifact))
    for r in log.kind("check"):
        body = r["body"]
        out.append(("output", name_of(body.get("check")), str(body.get("version")),
                    body.get("result"), body.get("artifact")))
    return out


def receipt_checks(receipt):
    return [(c.get("role"), name_of(c.get("check")), str(c.get("version")), c.get("result"),
             c.get("judged")) for c in receipt.get("checks") or [] if isinstance(c, dict)]


def attempts_by_node(log):
    counts = {}
    for r in log.kind("attempt-started"):
        node = r["body"].get("node")
        counts[node] = counts.get(node, 0) + 1
    return counts


def spend_usd(log):
    return bd.spend_at(log)


def spend_tokens(log):
    """(tokensIn, tokensOut) summed over the settlements, a settlement with neither counting as
    zero."""
    def total(field):
        return sum(r["body"].get(field) or 0 for r in log.kind("settlement"))
    return total("tokensIn"), total("tokensOut")


def acceptance_checks_of(log, artifact):
    """{check name: version} of the checks of the acceptance record that decided `artifact`."""
    out = {}
    for r in log.kind("acceptance"):
        if r["body"].get("result") == artifact:
            for c in r["body"].get("checks") or []:
                out[name_of(c.get("check") or c.get("name"))] = str(c.get("version"))
    return out


UNVALIDATED = ac.UNVALIDATED
MEASURED = ACCEPT
