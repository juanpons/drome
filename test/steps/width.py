# SPDX-License-Identifier: Apache-2.0
"""Width: a fanned-out node, its branches, its candidates and its fuse (BEHAVIOUR-SPECS.md, 3.1;
ARCHITECTURE.md, "drome's API, from area 3.1").

The Background's job has the fanned-out node "w1", an agent on the test model "tm", and its fuse
"f1", which names "w1" as `fuse.of` and is the job's result. Until area 3.2 the fuse is a
stand-in drome runs itself, so its `model` and its `judge`, "tj", are recorded and never asked.

What a scenario says of one branch — it fails, it emits something of its own, its history holds
its own marker, it is held — is scripted on tm by the branch's attempt id, which drome sends in
each request's `user` field (support/fanout.py). What drome did is read from the job log: each
attempt's `branch` in attempt-started, the fuse's `ready` record and its reads, the node's
`node` record; and from view(show='state'), which gives the node its `branches`.

A job refused for its width must be refused for that: its reasons name the node and what the
refusal is about (World.refusal_names), and a width range, refused as not yet built, is refused
with the reasons of the checks run at its maximum beside it (World.min_reasons).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then  # noqa: E402

from support import cascade as cs  # noqa: E402
from support import context as ctx  # noqa: E402
from support import contracts as ct  # noqa: E402
from support import fanout, programs, renamed, types  # noqa: E402,F401
from support.records import name_of, sha256  # noqa: E402

JUDGE = "tj"           # the test model standing in for the judge (BEHAVIOUR-SPECS.md, section 3)
READS = "probe-reads"  # the reads tool an attempt calls to put its marker in its history
# What a budget failure costs (FS-108): tm is priced at a dollar per million prompt tokens, the
# node's cap is a dollar, and the failing branch's one response reports two million. Any other
# request, priced by drome's own count if it reports no usage, is thousands of times cheaper.
PRICE = {"inputPerMTok": 1, "outputPerMTok": 0}
CAP_USD = 1
OVER_CAP = {"prompt_tokens": 2000000, "completion_tokens": 0}
# The classes a task gives itself through drome_fail (FS-93, FS-382).
TASK_CLASSES = ("transient", "capability", "underspecified")


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def fuse_spec(node):
    """A fuse of `node`: an agent the schema requires a model of, with a judge, since until area
    3.2 declares `checks` it is refused and one of the two is required (SCHEMA.yaml, fuse)."""
    return {"graphRole": "fuse", "fuse": {"of": node, "mode": "select", "judge": JUDGE},
            "model": JUDGE, "tools": []}


def fuses_of(w, node):
    return [n for n, spec in w.extra_nodes.items() if (spec.get("fuse") or {}).get("of") == node]


def fail_step(cls):
    return {"call": {"name": renamed.end_tool(),
                     "arguments": {"class": cls, "reason": f"a {cls} failure of a behaviour test"}}}


def declare_width(w, node, n):
    spec = w.node_spec(node)
    spec["width"] = n
    return spec


def attempt_models(w, node, n, models):
    """Each attempt model a test model of its own, registered if it is not, answering with a
    numbered final answer so that no two candidates are the same bytes."""
    for m in models:
        if m not in w.models:
            w.register_model(m)
        w.model_scripts[m] = {"steps": [], "numbered": True}
    declare_width(w, node, n)["attemptModels"] = list(models)
    w.refusal_names = [node, *models]


def ranged(w, node, n):
    """A width drome chooses, at most n (SCHEMA.yaml, width): refused until area 5.4, with the
    reasons FS-349's checks give at its maximum beside that one."""
    w.node_spec(node)["width"] = {"auto": True, "max": n}
    w.min_reasons = w.range_reasons()


def effect_with(w, node, tool):
    """Granted an `acts` tool, so recorded an effect node (FS-27)."""
    if tool not in w.classes:
        w.add_tool(tool, "acts")
    elif w.classes[tool] != "acts":
        raise AssertionError(f"{tool} is of class {w.classes[tool]}, not acts")
    w.node_spec(node)["tools"] = [tool]
    w.refusal_names = [node, tool]


def reader(w, job, node, src):
    """`node`, an agent on the scenario's first model, reading the output of `src`."""
    of_job(w, job)
    w.extra_nodes.setdefault(node, {})
    w.inputs[node] = [src]
    w.refusal_names = [src, node]


def at_first(w, node, what):
    """Only a branch's first attempt can be scripted: a retry's id is known only once it starts."""
    if what != 1:
        raise AssertionError(f"only the first attempt of a branch of {node} can be scripted")


def fail_branches(w, node, pairs):
    """Branches from the first on, `n` of them failing with each class in turn. A class a task
    gives itself is its first response, a call to drome_fail. `budget` is its first response
    reporting usage over the node's cap and asking for a call to drome's own drome_remember, which
    the cap stops (FS-108); since spend is the node's, those branches go only once the others have
    ended, so that the cap stops nothing of theirs."""
    f = fanout.fan(w, node)
    if sum(n for n, _ in pairs) != f.width:
        raise AssertionError(f"{node} has {f.width} branches, and the scenario fails "
                             f"{sum(n for n, _ in pairs)}")
    b, groups = 1, {"task": [], "budget": []}
    for n, cls in pairs:
        for _ in range(n):
            if cls in TASK_CLASSES:
                f.routes[b] = {"steps": [fail_step(cls)]}
                groups["task"].append(b)
            elif cls == "budget":
                f.routes[b] = {"steps": [{"call": {"name": "drome_remember",
                                                   "arguments": {"note": f"branch {b}"}}}],
                               "usage": dict(OVER_CAP)}
                groups["budget"].append(b)
            else:
                raise AssertionError(f"the tests cannot fail a branch with class {cls}")
            b += 1
    if groups["budget"]:
        w.node_spec(node)["budget"] = {"costCapUsd": CAP_USD}
        w.prices[f.model] = dict(PRICE)
        w.register_model(f.model)
    f.groups = [g for g in (groups["task"], groups["budget"]) if g]


# --- the Background


@given('a job "{job:Name}" with the node "{node:Name}" and its fuse "{fuse:Name}"')
def job_with_fuse(context, job, node, fuse):
    """Each final answer of the node's model numbered, so that no two candidates are the same
    bytes unless a scenario says they are."""
    w = context.world
    w.job_name, w.node_name = job, node
    w.node = {"tools": []}
    w.extra_nodes[fuse] = fuse_spec(node)
    w.result = fuse
    w.tm_numbered = True


@given('the policy of "{job:Name}" allows a width of at most {n:d}')
def policy_max_width(context, job, n):
    context.world.policy_of(job)["maxWidth"] = n


# --- what the node declares


@given('"{node:Name}" declares a width of {n:d}')
def declares_width(context, node, n):
    w = context.world
    declare_width(w, node, n)
    w.refusal_names = [node]


@given('"{node:Name}" declares a width of {n:d} and no attempt models, the model "{model:Name}"')
def width_and_model(context, node, n, model):
    w = context.world
    if model not in w.models:
        raise AssertionError(f"{model} is not a registered test model")
    declare_width(w, node, n)["model"] = model


@given('"{node:Name}" declares a width of {n:d} and the attempt models "{a:Name}" and "{b:Name}"')
def width_and_two_models(context, node, n, a, b):
    attempt_models(context.world, node, n, [a, b])


@given('"{node:Name}" declares a width of {n:d} and the attempt models "{a:Name}", "{b:Name}" and '
       '"{c:Name}"')
def width_and_three_models(context, node, n, a, b, c):
    attempt_models(context.world, node, n, [a, b, c])


@given('"{node:Name}" declares a width of {n:d} and {k:d} "{cls:Name}" retry')
@given('"{node:Name}" declares a width of {n:d} and {k:d} "{cls:Name}" retries')
def width_and_retries(context, node, n, k, cls):
    """As a node declares its retries (area 1.5): recovery.transient.retries."""
    w = context.world
    if cls != "transient":
        raise AssertionError(f"a node declares retries for the class transient, not {cls}")
    spec = declare_width(w, node, n)
    spec.setdefault("recovery", {}).setdefault("transient", {})["retries"] = k


@given('"{node:Name}" declares a width of {n:d} and the output contract is the schema {schema:Json}')
def width_and_schema(context, node, n, schema):
    declare_width(context.world, node, n)["output"] = {"schema": schema, "strength": "schema"}


@given('"{node:Name}" declares a width of at most {n:d}, chosen by drome, and is an effect node with '
       'the tool "{tool:Name}"')
def range_on_effect(context, node, n, tool):
    w = context.world
    ranged(w, node, n)
    effect_with(w, node, tool)


@given('"{node:Name}" declares a width of at most {n:d}, chosen by drome, and runs under a policy '
       'that allows a width of at most {m:d}')
def range_over_policy(context, node, n, m):
    """The reason names the node, the width and the maximum (FS-174)."""
    w = context.world
    ranged(w, node, n)
    w.policy_of(w.job_name)["maxWidth"] = m
    w.refusal_names = [node, str(n), str(m)]


@given('"{node:Name}" declares a width of at most {n:d}, chosen by drome, and is read by the node '
       '"{other:Name}", which is not its fuse')
def range_read_by_other(context, node, n, other):
    w = context.world
    ranged(w, node, n)
    reader(w, w.job_name, other, node)


@given('"{node:Name}" is {kind:Kind} node with the tool "{tool:Name}" and declares a width of {n:d}')
def effect_with_width(context, node, kind, tool, n):
    w = context.world
    if kind != "effect":
        raise AssertionError(f"a node granted {tool} is an effect node, not a {kind} node")
    declare_width(w, node, n)
    effect_with(w, node, tool)


@given('"{node:Name}" is a declassify node and declares a width of {n:d}')
def declassify_with_width(context, node, n):
    """Its graph role `declassify` makes it an effect node (FS-167); what it lowers its output to
    is area 2.5's, and its policy names the tests' user as its approver."""
    w = context.world
    declare_width(w, node, n).update({"graphRole": "declassify",
                                      "declassifyTo": {"confidentiality": {"level": "internal"}}})
    w.approvals_by_me()
    w.refusal_names = [node, "declassify"]


@given('"{job:Name}" has no fuse of "{node:Name}"')
def no_fuse(context, job, node):
    w = context.world
    of_job(w, job)
    for fuse in fuses_of(w, node):
        del w.extra_nodes[fuse]
    w.result = None
    w.refusal_names = [node]


@given('"{job:Name}" also has the node "{fuse:Name}", a second fuse of "{node:Name}"')
def second_fuse(context, job, fuse, node):
    """The reason names the node and its fuses (ARCHITECTURE.md, "Admission")."""
    w = context.world
    of_job(w, job)
    first = fuses_of(w, node)
    if not first:
        raise AssertionError(f"{job} has no first fuse of {node}")
    w.extra_nodes[fuse] = fuse_spec(node)
    w.refusal_names = [node, *first, fuse]


# --- what each branch does


@given('each attempt of "{node:Name}" ends only when the test releases it')
def each_held(context, node):
    """Each branch's first request is held at tm, and never let go by the scenario: the attempt
    runs, in its unit, waiting for its model, until the scenario ends."""
    f = fanout.fan(context.world, node)
    f.held = list(range(1, f.width + 1))


@given('{n:d} attempt of "{node:Name}" ends only when the test releases it')
def some_held(context, n, node):
    """The last n branches are held; the others go on as soon as every branch has started."""
    f = fanout.fan(context.world, node)
    if not 0 < n < f.width:
        raise AssertionError(f"{node} has {f.width} branches, so {n} cannot be held beside others")
    f.held = list(range(f.width - n + 1, f.width + 1))


@given('the {k:Ordinal} attempt of the {b:Ordinal} branch of "{node:Name}" fails with class '
       '"{cls:Name}"')
def branch_attempt_fails(context, k, b, node, cls):
    """Its first response calls drome_fail with the class; its retry, a new attempt, follows the
    node's own script and hands over a numbered answer. A node that is a program by then, as area
    3.4's Background makes it, asks the test before it hands over its branch's candidate, and is
    told to call drome_fail at its branch's first attempt alone (cascade.branch_asks)."""
    w = context.world
    at_first(w, node, k)
    if cls not in TASK_CLASSES:
        raise AssertionError(f"the tests fail an attempt with class {cls} only through drome_fail, "
                             f"which gives {TASK_CLASSES}")
    if w.node_spec(node).get("program"):
        width = fanout.width_of(w, node)
        if not 1 <= b <= width:
            raise AssertionError(f"{node} has no branch {b}")
        cs.branch_asks(w, node, b, {"fail": programs.fails_with(cls, f"a {cls} failure of a "
                                                                     "behaviour test")},
                       ["fail"], "go")
        w.failed_branch = b
        return
    f = fanout.fan(w, node)
    if not 1 <= b <= f.width:
        raise AssertionError(f"{node} has no branch {b}")
    f.routes[b] = {"steps": [fail_step(cls)]}
    w.failed_branch = b


@given('{a:d} attempts of "{node:Name}" fail with class "{c1:Name}" and {b:d} with class '
       '"{c2:Name}"')
def attempts_fail_two_ways(context, a, node, c1, b, c2):
    fail_branches(context.world, node, [(a, c1), (b, c2)])


@given('every attempt of "{node:Name}" fails with class "{cls:Name}"')
def every_attempt_fails(context, node, cls):
    """The node's own script: a retry fails as its branch's first attempt did."""
    w = context.world
    if node != w.node_name:
        raise AssertionError(f"the scenario fans out {w.node_name}, not {node}")
    if cls not in TASK_CLASSES:
        raise AssertionError(f"the tests fail every attempt with class {cls} only through "
                             f"drome_fail, which gives {TASK_CLASSES}")
    w.script = [fail_step(cls)]


@given('{a:d} attempts of "{node:Name}" emit {o1:Output} and {b:d} emits {o2:Output}')
def attempts_emit(context, a, node, o1, b, o2):
    """Each branch's final answer, the node's output, is exactly the bytes written: the first `a`
    branches the one, the rest the other."""
    w = context.world
    f = fanout.fan(w, node)
    if a + b != f.width:
        raise AssertionError(f"{node} has {f.width} branches, and the scenario scripts {a + b}")
    for k in range(1, f.width + 1):
        f.routes[k] = {"steps": [], "final": o1 if k <= a else o2}
    w.tm_numbered = False
    w.final_text = o1


@given('the working history of each attempt of "{node:Name}" holds its own marker')
def history_markers(context, node):
    """Each branch's first response calls the reads tool with its own marker, so that the
    branch's next request carries it, in the call and in its result; then it answers."""
    w = context.world
    f = fanout.fan(w, node)
    if READS not in w.classes:
        w.add_tool(READS, "reads")
    spec = w.node_spec(node)
    spec["tools"] = list(dict.fromkeys([*(spec.get("tools") or []), READS]))
    for k in range(1, f.width + 1):
        f.routes[k] = {"steps": [{"call": {"name": READS,
                                           "arguments": {"note": w.marker(f"M-{node}-{k}")}}}],
                       "final": f"output of {node}, branch {k}"}


# --- what drome did


def attempts_by_branch(w, node, log=None):
    """{branch: [attempt-started bodies, in order]} of `node`."""
    out = {}
    for a in (log or w.log()).attempts_of(node):
        out.setdefault(a.get("branch"), []).append(a)
    return out


@then('"{node:Name}" has exactly {n:d} attempts, each in its own execution unit')
def attempts_in_own_units(context, node, n):
    """As the log records them started, with the branches 1 to n; and client.units() gives each an
    agent unit of its own (ARCHITECTURE.md, "Units")."""
    w = context.world
    started = w.log().attempts_of(node)
    ids = [a.get("attempt") for a in started]
    assert len(ids) == n, f"{node} has {len(ids)} attempts in the job log, {ids}; not {n}"
    branches = sorted(a.get("branch") or 0 for a in started)
    assert branches == list(range(1, n + 1)), (
        f"the attempts of {node} name the branches {branches}, not 1 to {n}")
    units = {}
    for a in ids:
        found = [u for u in w.units() if u.get("attempt") == a and u.get("role") == "agent"]
        assert len(found) == 1, (f"client.units() gives attempt {a} of {node} "
                                 f"{len(found)} agent units, {found}; not one")
        units[a] = w.unit_id(found[0])
    assert len(set(units.values())) == n, (f"the attempts of {node} share execution units: "
                                           f"{units}")


@then('all {n:d} attempts of "{node:Name}" are running at the same time')
def all_running_together(context, n, node):
    """At one moment each is waiting for its model: tm holds a request of every one of them.
    Read then, none has ended, in the log or in view(show='state'), and each unit is running."""
    w = context.world
    f = w.fan
    if f is None or f.node != node or len(f.held) != n:
        raise AssertionError(f"the scenario did not hold {n} attempts of {node} before this step")
    attempts = set(f.attempts.values())
    waiting = set(fanout.users(w, f.model)) & attempts
    log = w.log()
    over = {r["body"].get("attempt") for r in log.kind("attempt-ended")} & attempts
    info = {x.get("attempt"): x for x in w.node_info(node).get("attempts") or []}
    units = {u.get("attempt"): u.get("state") for u in w.units() if u.get("role") == "agent"}
    assert waiting == attempts, (f"{f.model} holds requests of {sorted(waiting)}, and the attempts "
                                 f"of {node} are {sorted(attempts)}")
    assert not over, f"the attempts {sorted(over)} of {node} ended while every one was held"
    for a in attempts:
        assert info.get(a) and info[a].get("outcome") is None, (
            f"view(show='state') gives attempt {a} of {node} as {info.get(a)!r}, not running")
        assert units.get(a) == "running", (f"client.units() gives the unit of attempt {a} the "
                                           f"state {units.get(a)!r}, not running")


@then('the attempts of "{node:Name}" used the models "{a:Name}", "{b:Name}", "{c:Name}", '
      '"{d:Name}", in order')
def used_models(context, node, a, b, c, d):
    """Branch by branch: the model each attempt-started record names, and the test model that
    received a request naming that attempt as its user."""
    w = context.world
    want = [a, b, c, d]
    by_branch = attempts_by_branch(w, node)
    assert sorted(k or 0 for k in by_branch) == list(range(1, len(want) + 1)), (
        f"the attempts of {node} name the branches {sorted(by_branch, key=str)}, not 1 to "
        f"{len(want)}")
    got = [name_of(by_branch[k][0].get("model")) for k in range(1, len(want) + 1)]
    assert got == want, f"the branches of {node} are recorded on the models {got}, not {want}"
    for k, m in enumerate(want, 1):
        attempt = by_branch[k][0].get("attempt")
        asked = [x for x in w.models if attempt in fanout.users(w, x)]
        assert asked == [m], (f"the attempt of branch {k} of {node}, {attempt}, sent requests to "
                              f"{asked or 'no test model'}, not to {m}")


def candidates(w, fuse, log):
    """The fuse's `ready` record: its inputs, one per candidate, before any of its own."""
    ready = log.kind("ready", node=fuse)
    if not ready:
        raise AssertionError(f"the job log holds no ready record of {fuse}")
    return ready[0]["body"].get("inputs") or []


@then('"{fuse:Name}" receives {n:d} candidates')
def fuse_receives(context, fuse, n):
    """Its ready record gives n inputs from the node it fuses, each naming a branch of its own and
    that branch's attempt, and an artifact that attempt published as a candidate; and the fuse's
    attempt reads each (ARCHITECTURE.md, "The fuse, until area 3.2")."""
    w = context.world
    of = (w.node_spec(fuse).get("fuse") or {}).get("of")
    log = w.log()
    inputs = candidates(w, fuse, log)
    assert len(inputs) == n, f"the ready record of {fuse} gives {len(inputs)} inputs, {inputs}; not {n}"
    branches = [i.get("branch") for i in inputs]
    assert len(set(branches)) == n and None not in branches, (
        f"the inputs of {fuse} name the branches {branches}, not one each")
    started = {a.get("attempt"): a for a in log.attempts_of(of)}
    for i in inputs:
        assert i.get("from") == of, f"an input of {fuse} is from {i.get('from')}, not {of}: {i}"
        a = started.get(i.get("attempt"))
        assert a and a.get("branch") == i.get("branch"), (
            f"the input {i} of {fuse} names an attempt that is not of branch {i.get('branch')} "
            f"of {of}")
        pub = [p["body"] for p in ct.publications_of(log, i.get("artifact"), of)
               if p["body"].get("branch") == i.get("branch")]
        assert pub, (f"the input {i} of {fuse} names no candidate of {of}: no publication of "
                     f"{i.get('artifact')} carries the branch {i.get('branch')}")
    mine = {a.get("attempt") for a in log.attempts_of(fuse)}
    assert mine, f"{fuse} has no attempt that read its candidates"
    read = {r["body"].get("artifact") for r in log.kind("read")
            if r["body"].get("attempt") in mine and r["body"].get("as") == "input"}
    unread = [i.get("artifact") for i in inputs if i.get("artifact") not in read]
    assert not unread, f"no attempt of {fuse} recorded reading the candidates {unread}"


@then('each of the other {n:d} branches of "{node:Name}" still allows {k:d} "{cls:Name}" retry')
@then('each of the other {n:d} branches of "{node:Name}" still allows {k:d} "{cls:Name}" retries')
def others_allow(context, n, node, k, cls):
    """view(show='state') gives the node its branches, each with its transientRetriesLeft; the others
    are those but the branch the scenario failed, and each has had one attempt."""
    w = context.world
    if cls != "transient":
        raise AssertionError(f"view(show='state') counts the retries left of the class transient, not {cls}")
    failed = getattr(w, "failed_branch", None)
    if failed is None:
        raise AssertionError("the scenario failed no branch before this step")
    info = w.node_info(node)
    branches = {b.get("branch"): b for b in info.get("branches") or []}
    others = sorted(set(branches) - {failed}, key=str)
    assert len(others) == n, (f"view(show='state') gives {node} the branches {sorted(branches, key=str)}"
                              f", so {len(others)} besides branch {failed}, not {n}")
    left = {b: branches[b].get("transientRetriesLeft") for b in others}
    assert all(v == k for v in left.values()), (
        f"view(show='state') gives the other branches of {node} the transient retries left {left}; the "
        f"scenario expects {k} each")
    by_branch = attempts_by_branch(w, node)
    counts = {b: len(by_branch.get(b) or []) for b in others}
    assert all(c == 1 for c in counts.values()), (
        f"the other branches of {node} have {counts} attempts, not one each")


@then('"{node:Name}" is recorded "{outcome:Name}" with class "{cls:Name}"')
def recorded_with_class(context, node, outcome, cls):
    """Its last `node` record gives the outcome and the class, with `classes`, one per branch;
    view(show='state') gives the same outcome (ARCHITECTURE.md, "Candidates, and the node's outcome")."""
    w = context.world
    records = w.log().kind("node", node=node)
    assert records, f"the job log holds no node record of {node}"
    b = records[-1]["body"]
    assert (b.get("outcome"), b.get("class")) == (outcome, cls), (
        f"the last node record of {node} gives the outcome {b.get('outcome')!r} and the class "
        f"{b.get('class')!r}; the scenario expects {outcome!r}, {cls!r}: {b}")
    width = w.node_spec(node).get("width")
    classes = b.get("classes") or []
    assert isinstance(width, int) and len(classes) == width and \
        sorted(c.get("branch") for c in classes) == list(range(1, width + 1)), (
            f"the node record of {node} gives the classes {classes}, not one for each of its "
            f"{width} branches")
    got = w.node_info(node).get("outcome")
    assert got == outcome, f"view(show='state') gives {node} the outcome {got!r}, not {outcome!r}"


@then('the attempt that emitted {output:Output} is failed, with its violation recorded')
def emitter_failed(context, output):
    """The one attempt whose emitted record names those bytes' digest ended failed, and its
    record references, as evidence, the failed schema check's result (FS-84)."""
    w = context.world
    digest = sha256(output.encode())
    log = w.log()
    who = [r["body"].get("attempt") for r in log.kind("emitted")
           if r["body"].get("output") == digest]
    assert len(who) == 1, (f"{len(who)} attempts handed over {output} ({digest}): {who}; the "
                           "scenario expects one")
    ended = log.kind("attempt-ended", attempt=who[0])
    assert ended and ended[-1]["body"].get("outcome") == "failed", (
        f"the attempt {who[0]} that emitted {output} ended "
        f"{[r['body'].get('outcome') for r in ended] or 'never'}, not failed")
    schema = [c["body"] for c in ct.checks_on(log, digest)
              if ct.check_named(c) == "schema" and c["body"].get("result") == "fail"]
    assert schema and schema[-1].get("detail"), (
        f"no failed schema check with its detail was recorded on {digest}: "
        f"{ct.described(ct.checks_on(log, digest))}")
    evidence = ended[-1]["body"].get("evidence") or []
    assert schema[-1]["detail"] in evidence, (
        f"the record of {who[0]} gives the evidence {evidence}, which does not reference the "
        f"schema check's result {schema[-1]['detail']}")


@then('no request "{model:Name}" received for an attempt contains the marker of another attempt')
def markers_apart(context, model):
    """Every request tm received names its attempt in `user`; none holds the marker of another
    branch. That each marker reached its own branch's next request shows it was in the history."""
    w = context.world
    f = w.fan
    if f is None or not f.routes:
        raise AssertionError("the scenario gave no attempt a marker of its own")
    if model != f.model:
        raise AssertionError(f"the branches of {f.node} run on {f.model}, not {model}")
    marks = {w.fan.attempts[k]: w.marker(f"M-{f.node}-{k}") for k in f.routes}
    seen, leaks = {a: 0 for a in marks}, []
    for e in w.doubles[model].received():
        user = (e.get("body") or {}).get("user")
        raw = ctx.raw(e)
        for a, m in marks.items():
            if m.encode() not in raw:
                continue
            if a == user:
                seen[a] += 1
            else:
                leaks.append((e.get("n"), user, m))
    assert not leaks, (f"requests to {model} hold the marker of another attempt, as (request, its "
                       f"attempt, the marker): {leaks}")
    missing = [a for a, k in seen.items() if not k]
    assert not missing, (f"no request of the attempts {missing} carried their own marker, so their "
                         "working history never held it and the scenario shows nothing")


@then('no attempt of "{fuse:Name}" starts while that attempt runs')
def fuse_waits(context, fuse):
    """Once every branch but the held one has ended, and nothing new has happened for a while
    (World.settle): the held attempt has not ended and the fuse has no attempt."""
    w = context.world
    f = w.fan
    if f is None or len(f.held) != 1:
        raise AssertionError("the scenario held no single attempt before this step")
    held = f.attempts[f.held[0]]
    others = [a for b, a in f.attempts.items() if b not in f.held]
    w.wait_for(f"the attempts {others} of {f.node} ended",
               lambda: fanout.ended(w.log(), others))
    w.settle()
    log = w.log()
    assert not log.kind("attempt-ended", attempt=held), (
        f"the held attempt {held} of {f.node} ended before the test released it")
    started = [a.get("attempt") for a in log.attempts_of(fuse)]
    assert not started, (f"{fuse} started {started} while the attempt {held} of {f.node} ran, "
                         f"its other branches having ended")
    info = w.node_info(fuse)
    assert not info.get("attempts"), (f"view(show='state') gives {fuse} the attempts "
                                      f"{info.get('attempts')!r} while {held} runs")
    w.waited = (fuse, held)


@then('an attempt of "{fuse:Name}" starts after it ends')
def fuse_after(context, fuse):
    """The held attempt is let go; the fuse's first attempt-started record comes after its
    attempt-ended record."""
    w = context.world
    if getattr(w, "waited", (None,))[0] != fuse:
        raise AssertionError(f"the scenario did not first show that {fuse} waits")
    held = w.waited[1]
    fanout.release(w, w.fan.held[0])
    w.fan.held = []
    ended = w.wait_for(f"the attempt {held} of {w.fan.node} ended",
                       lambda: w.log().kind("attempt-ended", attempt=held))
    w.wait_for(f"an attempt of {fuse} started", lambda: fanout.of_node(w, fuse))
    first = fanout.of_node(w, fuse)[0]
    assert first.get("seq", 0) > ended[-1].get("seq", 0), (
        f"the first attempt of {fuse} is record {first.get('seq')}, and the end of {held} record "
        f"{ended[-1].get('seq')}")

