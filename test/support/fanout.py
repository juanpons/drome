# SPDX-License-Identifier: Apache-2.0
"""A fanned-out node's branches, as area 3.1's steps drive them (ARCHITECTURE.md, "drome's API,
from area 3.1").

The fanned-out node is an agent on tm. drome names the attempt each model request is for in the
request's `user` field ("Every model request names its attempt"), which is how tm answers each
branch by a script of its own ("For the test session"). The attempts' ids are drome's, known only
once they start, so the first request of every branch is held at tm: once the job is admitted and
every branch has started, the test reads which attempt is which branch from their attempt-started
records, gives tm a route for each branch the scenario scripts, and lets the branches go — all at
once, or group by group, each group once the one before has ended, and never a branch the
scenario holds until a Then lets it go. A retry is a new attempt, whose requests no route names:
it follows the node's own script.
"""
from dataclasses import dataclass, field


@dataclass
class Fan:
    node: str
    width: int
    model: str
    routes: dict = field(default_factory=dict)    # a branch: its tm route, without its user
    groups: list = field(default_factory=list)    # branches let go together, group by group
    held: list = field(default_factory=list)      # branches held until a Then lets them go
    attempts: dict = field(default_factory=dict)  # a branch: its first attempt, once started


def width_of(w, node):
    width = w.node_spec(node).get("width")
    if not isinstance(width, int) or width < 2:
        raise AssertionError(f"{node} declares no width above 1 before this step")
    return width


def fan(w, node):
    """The branches of `node`, each held at tm from its first request until the job is admitted
    and every branch has started."""
    if w.fan is None:
        width = width_of(w, node)
        model = w.node_spec(node).get("model") or w.model()
        w.fan = Fan(node, width, model)
        for k in range(1, width + 1):
            w.model_setup.append((model, "hold", {"request": k}))
        w.after_applied.append(lambda: arm(w))
    elif w.fan.node != node:
        raise AssertionError(f"the scenario already fans out {w.fan.node}, not {node}")
    return w.fan


def first_attempts(log, node):
    """{branch: the first attempt of that branch}, from the attempt-started records of `node`."""
    out = {}
    for a in log.attempts_of(node):
        if a.get("branch") is not None:
            out.setdefault(a["branch"], a.get("attempt"))
    return out


def users(w, model):
    """The `user` of every request `model` received, in order."""
    return [(e.get("body") or {}).get("user") for e in w.doubles[model].received()]


def ended(log, attempts):
    return {r["body"].get("attempt") for r in log.kind("attempt-ended")} >= set(attempts)


def arm(w):
    """Nothing to do for a node a later Given made a program, which sends tm nothing (BS-298)."""
    f = w.fan
    if w.node_spec(f.node).get("program"):
        return
    want = set(range(1, f.width + 1))

    def started():
        got = first_attempts(w.log(), f.node)
        return got if set(got) >= want else None
    try:
        f.attempts = w.wait_for(f"branches 1 to {f.width} of {f.node} started", started)
    except AssertionError as e:
        seen = [(a.get("attempt"), a.get("branch")) for a in w.log().attempts_of(f.node)]
        raise AssertionError(f"{e}: the attempt-started records of {f.node} give (attempt, "
                             f"branch) {seen}") from None
    attempts = set(f.attempts.values())
    try:
        w.wait_for(f"a request of each branch of {f.node} at {f.model}",
                   lambda: attempts <= set(users(w, f.model)))
    except AssertionError as e:
        raise AssertionError(f"{e}: {f.model} received requests whose user is "
                             f"{users(w, f.model)}, and the branches are the attempts "
                             f"{f.attempts}; drome names a request's attempt in its user field")
    double = w.doubles[f.model]
    for b, route in sorted(f.routes.items()):
        double.control("route", dict(route, user=f.attempts[b]))
    groups = f.groups or [[b for b in sorted(want) if b not in f.held]]
    for i, group in enumerate(groups):
        if i:
            before = [f.attempts[b] for b in groups[i - 1]]
            w.wait_for(f"the attempts {before} of {f.node} ended",
                       lambda: ended(w.log(), before))
        for b in group:
            release(w, b)


def release(w, branch):
    """Lets the held first request of `branch` go."""
    f = w.fan
    w.doubles[f.model].control("release", {"user": f.attempts[branch]})


def of_node(w, node, log=None):
    """The attempt-started records of `node`, whole, in order."""
    log = log or w.log()
    return [r for r in log.kind("attempt-started") if r["body"].get("node") == node]

