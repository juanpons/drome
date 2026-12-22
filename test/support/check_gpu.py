# SPDX-License-Identifier: Apache-2.0
"""Area 7.12's support: a Check answers on its GPU (BEHAVIOUR-SPECS.md, 7.12; ARCHITECTURE.md, "drome's
API, from area 7.12", "For the test session"), in batch fixes-15.

- **A step that needs drome's build fails as not implemented** until the build lists 7.12.
- **BS-714 to BS-716**, academia's own behaviour, were withdrawn in batch academia-pin (OQ-79,
  choice L).
- **The report** is the last line of the Check's kept standard output (area 1.16) that is a JSON
  object.
- **BS-717's Check** `slow` runs a shell command in the test image on the output of j1's one node,
  n1, a program that hands over bytes of its own; once the Check's unit runs, the test clock is
  moved the scenario's seconds at once, and the Check's `check` record is waited for. The reason it
  names its limit by is looked for in the record, its written text and its detail.
"""
import json
import time

from support import case_checks as cc
from support import clock, programs

AREA = "7.12"
CHECK = cc.CHECK_ACADEMIA         # the Check read when no step named one
RESULT_WAIT = 120.0               # how long a Check's result is waited for once the clock has moved


def state(w):
    return w.res.setdefault("check_gpu", {})


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which a "
                             "Check answers on the GPU its unit is given")


# --- BS-717: a Check's run-time limit


def slow_check(w, check, max_run, script):
    """The Check `check`, its program `script` in the test image, declaring `maxRunSeconds` or no
    resources; registered, and the contract of j1's one node."""
    require(w)
    w.checks[check] = script
    w.check_specs[check] = {"resources": {"maxRunSeconds": int(max_run)}} if max_run else {}
    got = w.submit([w.check_manifest(check)])[0]
    if got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the Check {check} {got.get('outcome')!r}: {got.get('reasons')!r}")
    w.job_name = w.job_name or "j1"
    w.node_name = w.node_name or "n1"
    spec = w.program(w.node_name)
    spec["program"]["script"] = programs.emit_unique(w.node_name)
    spec["output"] = {"strength": "executable", "checks": [check]}
    state(w)["slow"] = {"check": check, "max_run": max_run}


def slow(w, check):
    got = state(w).get("slow")
    if not got or got["check"] != check:
        raise AssertionError(f"the Check {check} was not declared before this step")
    return got


def runs_and_clock_moves(w, check, seconds):
    """The job applied; once the Check's unit runs, the test clock moved `seconds` at once; then
    until the Check has its `check` record, or RESULT_WAIT has passed."""
    from support import acceptance as acc
    from support.world import UNIT_WAIT
    s = slow(w, check)
    w.ensure_applied()
    try:
        w.wait_for(f"the unit of {check} running on the output of {w.node_name}",
                   lambda: acc.running_check_units(w, w.node_name), UNIT_WAIT)
    except AssertionError:
        raise AssertionError(f"no unit of {check} ran on the output of {w.node_name}: the node's state "
                             f"is {w.node_info(w.node_name).get('state')!r}, and the check records "
                             f"{check_records(w, check)}") from None
    clock.advance(w, int(seconds))
    s["moved"] = int(seconds)
    s["moved_at"] = time.time()
    try:
        w.wait_for(f"the result of {check}", lambda: check_records(w, check), RESULT_WAIT)
    except AssertionError:
        pass   # the Then says what there is instead


def check_records(w, check):
    return [r for r in w.log().kind("check") if str(r["body"].get("check", "")).split("@")[0] == check]


def result_of(w, check):
    recs = check_records(w, check)
    if not recs:
        raise AssertionError(f"{check} has no result: the job log holds no check record of it")
    return recs[-1]


def reason_text(w, record):
    """Everything a check record says: its body, its written text, and its detail's text."""
    from support.records import written
    body = record["body"]
    parts = [json.dumps(body)]
    try:
        parts.append(json.dumps(written(w.api, record)))
    except AssertionError as e:
        parts.append(str(e))
    d = body.get("detail")
    if isinstance(d, str) and len(d) == 64:
        got = w.api.artifact_or_none(d)
        if got is not None:
            parts.append(bytes(got).decode("utf-8", "replace"))
    return "\n".join(parts)


def check_units(w):
    """drome's units of the job that are a Check's: (unit, state)."""
    return [(w.unit_id(u), u.get("state")) for u in w.units() if u.get("role") == "check"]


def units_removed(w, node):
    """Until no unit of a Check runs on the job, and every one drome lists is removed: [] then, else
    what is still there."""
    from support import acceptance as acc
    from support.world import UNIT_WAIT
    last = {}

    def gone():
        running = acc.running_check_units(w, node)
        listed = [u for u in check_units(w) if u[1] != "removed"]
        last["left"] = running + listed
        return not running and not listed
    try:
        w.wait_for("the unit of the Check removed", gone, UNIT_WAIT)
    except AssertionError:
        return last.get("left") or ["?"]
    return []
