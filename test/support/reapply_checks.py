# SPDX-License-Identifier: Apache-2.0
"""Area 5.27's support: what a re-application reaches, and what shows it (BEHAVIOUR-SPECS.md, 5.27;
ARCHITECTURE.md, "drome and academia, from specs-fixes-15-v4"), in batch fixes-15.

- **A step that needs this area fails as not implemented** until drome's build lists 5.27: each
  Then checks it first. The feature has no Background: the test model is registered by the Given
  that first names it.
- **BS-741**: "c1" is registered as area 3.3's scenarios register a Check, its script exiting 1
  for version 1 and 0 for version 2; "n1", a derivation node on tm granted nothing, names it in its
  output contract (`checks`, executable), as "c1" or "c1@1". Its first output fails the contract,
  and with nothing left to try "n1" is blocked with a question. The re-application is j1's
  declaration applied again, unchanged, through `apply()` (support/reapply.py, answer); the
  question is then answered "retry" by the owner, and the next output is judged. Its `check`
  record, of the node's second attempt, names the version that judged it. The answer's `changes`
  gain `checks`, `{"node", "check", "from", "to"}` ("at this writing").
- **BS-742**: "n1" and "n2", derivation nodes on tm each answering its own route, "n2" reading "n1".
  tm holds "n1"'s first request until the When releases it, so that "n1"'s attempt is running
  when the job is applied again as version 2 with "n2"'s instructions changed. Each attempt's
  `attempt-started` record gives `identity.jobVersion`.
- **BS-743**: "m1", a test model of its own declaring `concurrency` 1 (area 3.5's
  support/concurrency.py), "n1" and "n2" each answering its own route on it. tm holds its first
  and second requests until released, as area 3.5's switch does; with "concurrency" 1, the other
  node's request is queued by drome. view(show="state") gives a node's `waitingFor`,
  `{"model": "m1"}`, while its request is queued ("at this writing").
"""
from support import failed_question as fq
from support import programs

AREA = "5.27"
CHECK = "c1"
FAILS, PASSES = "exit 1", "exit 0"


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, what a "
                             "re-application reaches and what shows it")


def state(w):
    if not hasattr(w, "reach"):
        w.reach = {}
    return w.reach


# --- BS-741


def register_check(w, name, script):
    w.checks[name] = script
    w.apply([w.check_manifest(name)])
    return w.check_versions[name]


def contract_node(w, node, model, named):
    if w.node_name is None:
        w.job_name, w.node_name = "j1", node
    if node != w.node_name:
        raise AssertionError(f"the job's node is {w.node_name}, not {node}")
    fq.ensure_tm(w, model)
    w.node = {"kind": "derivation", "tools": [], "model": model,
              "output": {"checks": [named], "strength": "executable"}}
    state(w)["named"] = named


def wait_blocked_asking(w, node):
    w.ensure_applied()
    try:
        w.wait_for(f"{node} blocked with a question",
                   lambda: w.node_info(node).get("state") == "blocked" and fq.open_questions(w, node))
    except AssertionError:
        raise AssertionError(f"{node} is {w.node_info(node).get('state')!r} with the open questions "
                             f"{fq.open_questions(w, node)}, not blocked with one") from None


def reapply_unchanged(w):
    from support import reapply as rp
    got = rp.answer(w, [w.job_manifest()])
    state(w)["answer"] = got
    if got.get("outcome") in ("refused", None) or got.get("error"):
        raise AssertionError(f"re-applying {w.job_name} unchanged was answered {got}")
    return got


def changes(w):
    got = state(w).get("answer")
    if got is None:
        raise AssertionError("the job was not applied again before this step")
    return got.get("changes") or {}


def version_of(v):
    """A version as `changes.checks` gives it: a number, or "c1@n"."""
    if isinstance(v, int) and not isinstance(v, bool):
        return v
    if isinstance(v, str) and v.rsplit("@", 1)[-1].isdigit():
        return int(v.rsplit("@", 1)[-1])
    return None


def check_change_problems(ch, node, check, a, b):
    entries = ch.get("checks")
    if not isinstance(entries, list):
        return [f"they give no \"checks\": {ch}"]
    mine = [e for e in entries if isinstance(e, dict) and e.get("node") == node and
            str(e.get("check", "")).split("@")[0] == check]
    if not mine:
        return [f"their checks, {entries}, name no change of {check} for {node}"]
    e = mine[0]
    if (version_of(e.get("from")), version_of(e.get("to"))) != (a, b):
        return [f"they change {check} of {node} from {e.get('from')!r} to {e.get('to')!r}, not {a} to {b}"]
    return []


def nodes_named(ch):
    named = []
    for k, v in ch.items():
        if isinstance(v, list):
            named += [x.get("node") if isinstance(x, dict) else x for x in v]
    return [n for n in named if n]


def check_records(w, node, attempt):
    return [r["body"] for r in w.log().kind("check")
            if r["body"].get("attempt") == attempt and str(r["body"].get("check", "")).split("@")[0] == CHECK]


# --- BS-742


def routed(w, node, final=None):
    text = f"drome-test-route {node} {programs.nonce()}"
    spec = {"kind": "derivation", "model": "tm", "tools": [],
            "instructions": f"Answer as you are asked. ({text})"}
    if node == w.node_name:
        w.node = spec
    else:
        w.extra_nodes[node] = spec
    w.routes[node] = {"match": text, "steps": [], "by": "request",
                      "final": final or f"output of {node} {programs.nonce()}"}
    w.script = []
    return spec


def job_version(w, node):
    started = w.log().attempts_of(node)
    if not started:
        raise AssertionError(f"{node} has no attempt")
    return (started[-1].get("identity") or {}).get("jobVersion"), started[-1]


# --- BS-743


def waiting_for(w, node):
    return (w.node_info(node) or {}).get("waitingFor")
