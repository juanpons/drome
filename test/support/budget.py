# SPDX-License-Identifier: Apache-2.0
"""Area 5.4's support: the job's budget and deadline, a job that fails, a range, and what drome
records of each (BEHAVIOUR-SPECS.md, 5.4; ARCHITECTURE.md, "drome's API, from area 5.4").

- **The job** is j1, whose first node is n1 (environment.py); a step gives it the nodes it needs.
  Its budget is World.budget, laid over the default one of World.job_manifest: a cap of 1000 dollars
  and a deadline no advance of the clock reaches.
- **Spend** is what model requests cost: a test model priced so that every whole response costs the
  scenario's dollars (price()), as area 1.5's scenarios price it. The job's spend is the sum of the
  `costUsd` of the settlements on its log (spend_at()).
- **A stop** is the `abandoned` record of a job that ran out of budget or time, or the `failed`
  record of one that can no longer produce its result. The attempts cancelled then are read from
  the `attempt-ended` records.
- **A range** is a width `{"auto": true, "max": n}` of a node whose candidates a firstPass fuse
  reads; its choice is the job's `choice` record (choice_of()).
- **The result** is view(job=job, show='result'): `{"state", "artifact", "failure"}`.
"""
from support import acceptance as ac
from support import cascade as cs
from support import programs

TOOL = "probe-reads"
JUDGE = cs.JUDGE            # the fuse's model, registered and never asked: a firstPass fuse has no judge
FUSE_CHECK = cs.CHECK       # the fuse's check, which passes every candidate
USAGE_TOKENS = 100          # prompt tokens a response reports, priced so that it costs the scenario's dollars
EPS = 1e-9
# What the job's objective declares as limits, whichever of its two forms a scenario words.
WITHIN = ["budget", "deadline"]
MAXIMISE = {"checks passed": "checksPassed", "speed": "speed"}
CALLS = 50                  # how many distinct calls a node scripted to keep working can make


# --- spend


def price(w, model, usd):
    """Every whole response of `model` costs `usd`: it reports USAGE_TOKENS prompt tokens, priced
    so. The model is registered, with that price."""
    w.prices[model] = {"inputPerMTok": usd * 1e6 / USAGE_TOKENS, "outputPerMTok": 0}
    w.model_setup.append((model, "usage", {"prompt_tokens": USAGE_TOKENS, "completion_tokens": 0}))
    if model in w.models:
        w.apply([w.model_manifest(model)])
    else:
        w.register_model(model)


def reads_tool(w):
    """The reads tool a node scripted to keep working calls."""
    if TOOL not in w.classes:
        w.add_tool(TOOL, "reads")
    return TOOL


def distinct_calls(tool, n=CALLS):
    """Calls that are never identical, so that the loop detector never stops the node."""
    return [{"call": {"name": tool, "arguments": {"q": i}}} for i in range(1, n + 1)]


def first_result_passes_only(w, a, other, cost):
    """n1 is an agent on tm, whose final answers are numbered and each costs `cost` of the job's
    budget of 1 dollar: the first result is accepted by `a` alone, since `a` passes the answer
    holding the first's number; `other` fails every result. The first result is rejected, n1 is
    re-derived, and with a `cost` of 40 % the third response is the one that reaches the budget."""
    w.budget["costCapUsd"] = 1.0
    w.spend["cap"] = 1.0
    w.node = {"kind": "derivation", "tools": [], "model": "tm"}
    price(w, "tm", cost)
    w.tm_numbered = True
    w.final_text = f"result of {w.node_name} {programs.nonce()}"
    first = f"{w.final_text} 1"
    script = (f"if grep -qE {programs.q(first + '([^0-9]|$)')} /run/drome/output; then "
              'echo "the first result is the one this check passes"; exit 0; fi; '
              'echo "a result this check fails"; exit 1')
    ac.set_check(w, a, script, measured=True)
    ac.set_check(w, other, ac.exits(1), measured=True)
    w.sealed["first"] = first
    w.spend["checks"] = (a, other)


def spend_of(record):
    """What a settlement cost, in dollars: `costUsd`, none for a call that cost nothing."""
    cost = record["body"].get("costUsd")
    return float(cost) if isinstance(cost, (int, float)) else 0.0


def spend_at(log, seq=None):
    """The job's spend as the log records it, up to `seq`: the sum of the `costUsd` of every
    settlement, whichever node made the call."""
    return sum(spend_of(r) for r in log.kind("settlement") if seq is None or r.get("seq", 0) <= seq)


def reached_at(log, cap):
    """The first settlement after which the spend is `cap` or more, or None."""
    total = 0.0
    for r in log.records:
        if r.get("kind") != "settlement":
            continue
        total += spend_of(r)
        if total >= cap - EPS:
            return r
    return None


# --- the stop: abandoned, failed, and the attempts cancelled with it


def stop_of(w, log=None):
    """The record that stopped the job, abandoned or failed, and the only one there is."""
    log = log or w.log()
    found = log.kind("abandoned") + log.kind("failed")
    if len(found) != 1:
        raise AssertionError(f"the job log holds {len(found)} records stopping the job, "
                             f"{[(r['kind'], r['body']) for r in found]}, not one")
    return found[0]


def job_state(w):
    """What view(show='state') gives the job: its state, or its outcome, whichever names the end."""
    job = w.job() or {}
    return {job.get("state"), job.get("outcome")} - {None}


def uncancelled(w, log=None):
    """The attempts of the job that were running when it was stopped and were not recorded
    `cancelled`: (attempt, node, what they ended as). With the number cancelled."""
    log = log or w.log()
    stop = stop_of(w, log)
    nodes = log.attempt_node()
    ended = {}
    for r in log.kind("attempt-ended"):
        ended.setdefault(r["body"].get("attempt"), []).append((r.get("seq", 0), r["body"].get("outcome")))
    bad, cancelled = [], 0
    for attempt, node in nodes.items():
        records = ended.get(attempt) or []
        if any(o == "cancelled" for _, o in records):
            cancelled += 1
            continue
        if not records or any(seq > stop.get("seq", 0) for seq, _ in records):
            bad.append((attempt, node, [o for _, o in records] or None))
    return bad, cancelled


# --- a node that can only be held, a node that fails


def hold_node(w, node):
    """`node`, a program node, polls the gate and stays running until the test lets it go."""
    from support import policies
    policies.gate(w)
    spec = w.program(node, programs.hold(node))
    spec["tools"] = [programs.REPORTER, programs.GATE]
    policies.answer_node(w, node, then=programs.GATE_WAIT)
    return spec


def polling(w, node):
    from support import policies
    return policies.polls(w, node)


def keeps_working(w, node, model, usd, cap=None):
    """`node`, an agent on `model`, calls a different reads tool call at every response, each
    response costing `usd`, until something stops it."""
    spec = {"kind": "derivation", "tools": [reads_tool(w)], "model": model}
    if cap is not None:
        spec["budget"] = {"costCapUsd": cap}
    if node == w.node_name:
        w.node = spec
    else:
        w.extra_nodes[node] = spec
    price(w, model, usd)
    return spec


# --- a range, and its fuse


def fanned(w, node, width, check_for, fuse=None):
    """`node`, a program node that hands over a candidate of its own at every attempt, declares
    `width`, and is read only by its fuse, a firstPass fuse of the check that passes every
    candidate, validated for `check_for` candidates (FS-195 counts a range at its maximum)."""
    fuse = fuse or f"f-{node}"
    spec = w.program(node, programs.emit_unique(node))
    spec["width"] = width
    if JUDGE not in w.models:
        w.register_model(JUDGE)
    w.extra_nodes[fuse] = {"graphRole": "fuse", "model": JUDGE, "tools": [],
                           "fuse": {"of": node, "mode": "firstPass", "checks": [FUSE_CHECK]}}
    cs.set_check(w, FUSE_CHECK, cs.PASS_ALL)
    w.check_specs[FUSE_CHECK] = dict(cs.MEASURED, validatedCandidates=max(
        check_for, w.check_specs.get(FUSE_CHECK, {}).get("validatedCandidates", 1)))
    return fuse


def objective(maximise):
    return {"maximise": MAXIMISE[maximise], "within": list(WITHIN)}


# --- what drome chose


def choices(w, node=None, log=None):
    """The `choice` records of the job, each body, of `node` if it is named."""
    return [r["body"] for r in (log or w.log()).kind("choice")
            if node is None or r["body"].get("node") == node]


def choice_of(w, node, log=None):
    """The one `choice` record of `node`'s width, before its first attempt."""
    log = log or w.log()
    found = [r for r in log.kind("choice")
             if r["body"].get("node") == node and r["body"].get("field") == "width"]
    if len(found) != 1:
        raise AssertionError(f"the job log holds {len(found)} choice records of the width of {node}, "
                             f"not one: {[r['body'] for r in log.kind('choice')]}")
    started = [r for r in log.kind("attempt-started") if r["body"].get("node") == node]
    if started and found[0].get("seq", 0) > started[0].get("seq", 0):
        raise AssertionError(f"the choice of the width of {node} was recorded after its first "
                             "attempt started")
    return found[0]["body"]


def attempts_of(w, node, log=None):
    """The attempts of `node` the job log records, in order."""
    return [a.get("attempt") for a in (log or w.log()).attempts_of(node)]
