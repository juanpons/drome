# SPDX-License-Identifier: Apache-2.0
"""What a re-application reaches, and what shows it (BEHAVIOUR-SPECS.md, 5.27, BS-741 to BS-743), in batch
fixes-15: a person's re-application takes the newest version of a Check a node names without one,
an attempt records the declaration it runs, and view shows an attempt that waits for its Model.

How the scenarios are set up is support/reapply_checks.py's docstring. Answering a node's question
is area 4.11's step (steps/failed_question.py).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import concurrency as cc  # noqa: E402
from support import failed_question as fq  # noqa: E402
from support import reapply_checks as rc  # noqa: E402
from support import types  # noqa: E402,F401


def no_problems(problems, what):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- BS-741: the newest version of an unpinned Check


@given('the Check "{name:Name}" has a version {v:d} that fails every output')
def check_v1_fails(context, name, v):
    w = context.world
    got = rc.register_check(w, name, rc.FAILS)
    if got != v:
        raise AssertionError(f"{name} was registered as version {got}, not {v}")


@given('"{node:Name}" is a derivation node with the model "{model:Name}" whose output contract names '
       '"{named:Name}"')
def node_naming_check(context, node, model, named):
    rc.contract_node(context.world, node, model, named)


@given('the output of "{node:Name}" fails its contract, and "{same:Name}" is blocked with a question')
def fails_and_blocked(context, node, same):
    w = context.world
    if same != node:
        raise AssertionError(f"the scenario's node is {node}, not {same}")
    rc.wait_blocked_asking(w, node)


@given('"{user:Name}" applies a version {v:d} of "{name:Name}" that passes every output')
def check_v2_passes(context, user, v, name):
    w = context.world
    if user != "owner":
        raise AssertionError(f"the tests register Checks as the owner, not as {user}")
    got = rc.register_check(w, name, rc.PASSES)
    if got != v:
        raise AssertionError(f"{name} was registered as version {got}, not {v}")


@when('"{user:Name}" re-applies the job unchanged, and answers the question of "{node:Name}" with '
      '"{text:Name}"')
def reapplies_and_answers(context, user, node, text):
    w = context.world
    if user != "owner":
        raise AssertionError(f"the tests apply as the owner, not as {user}")
    rc.reapply_unchanged(w)
    fq.answer(w, user, node, text)
    w.settle()


@then('the changes of the re-application name "{node:Name}", "{check:Name}" and the versions {a:d} and {b:d}')
def changes_name_check(context, node, check, a, b):
    w = context.world
    rc.require(w)
    ch = rc.changes(w)
    no_problems(rc.check_change_problems(ch, node, check, a, b), f"the changes {ch}")


@then('the changes of the re-application name no node')
def changes_name_nothing(context):
    w = context.world
    rc.require(w)
    ch = rc.changes(w)
    named = rc.nodes_named(ch)
    assert not named, f"the changes {ch} name {named}"


@then('the next output of "{node:Name}" is judged by version {v:d} of "{check:Name}", and it is published')
def judged_and_published(context, node, v, check):
    judged(context.world, node, v, check, published=True)


@then('the next output of "{node:Name}" is judged by version {v:d} of "{check:Name}", and it fails its contract')
def judged_and_fails(context, node, v, check):
    judged(context.world, node, v, check, published=False)


def judged(w, node, v, check, published):
    rc.require(w)
    if check != rc.CHECK:
        raise AssertionError(f"the scenario's Check is {rc.CHECK}, not {check}")
    try:
        second = w.wait_attempt(node, 2)
    except AssertionError:
        raise AssertionError(f"{node} started no attempt after the answer: "
                             f"{[s.get('attempt') for s in w.log().attempts_of(node)]}") from None
    try:
        got = w.wait_for(f"a check of {second}", lambda: rc.check_records(w, node, second))
    except AssertionError:
        raise AssertionError(f"no check of {check} judged the output of {second}") from None
    problems = [] if any(b.get("version") == v for b in got) else [
        f"it was judged by the versions {[b.get('version') for b in got]}, not {v}"]
    results = [b.get("result") for b in got]
    if published:
        w.settle()
        pubs = [r for r in w.log().kind("publication") if r["body"].get("node") == node]
        if not pubs:
            problems.append(f"it was not published: the check gave {results}")
    elif "fail" not in results:
        problems.append(f"the check gave {results}, not fail")
    no_problems(problems, f"the next output of {node}")


# --- BS-742: an attempt's declaration


@given('a job of "{a:Name}" and "{b:Name}", "{same:Name}" reading "{src:Name}", applied as version {v:d}')
def job_of_two(context, a, b, same, src, v):
    w = context.world
    if (same, src) != (b, a) or v != 1:
        raise AssertionError(f"the scenario's job is {a} and {b} reading {a}, at version 1")
    w.job_name, w.node_name = "j1", a
    fq.ensure_tm(w, "tm")
    rc.routed(w, a)
    rc.routed(w, b)
    w.inputs[b] = [a]
    w.result = b
    w.ensure_applied(hold=True)
    rc.state(w)["nodes"] = (a, b)


@given('the attempt of "{node:Name}" has started')
def attempt_started(context, node):
    w = context.world
    rc.state(w)["first"] = w.wait_attempt(node, 1)


@when('"{user:Name}" re-applies the job as version {v:d} with "{node:Name}" changed, and "{same:Name}" runs')
def reapplies_version(context, user, v, node, same):
    from support import reapply as rp
    w = context.world
    if user != "owner" or same != node:
        raise AssertionError(f"the owner re-applies the job with {node} changed, and {node} runs")
    spec = w.node_spec(node)
    spec["instructions"] = spec["instructions"] + " Answer in one line."
    manifest = w.job_manifest()
    manifest["metadata"]["version"] = v
    got = rp.answer(w, [manifest])
    rc.state(w)["answer"] = got
    if got.get("outcome") in ("refused", None) or got.get("error"):
        raise AssertionError(f"re-applying {w.job_name} as version {v} was answered {got}")
    w.release_model()
    try:
        w.wait_for(f"an attempt of {node} ended",
                   lambda: [s for s in w.log().attempts_of(node)
                            if w.log().kind("attempt-ended", attempt=s.get("attempt"))])
    except AssertionError:
        raise AssertionError(f"{node} ran no attempt to its end after the re-application: "
                             f"{[s.get('attempt') for s in w.log().attempts_of(node)]}") from None


@then('the identity of the attempt of "{node:Name}" gives "{field:Name}" {v:d}')
def identity_gives(context, node, field, v):
    w = context.world
    rc.require(w)
    if field != "jobVersion":
        raise AssertionError(f"the scenario reads jobVersion, not {field}")
    got, started = rc.job_version(w, node)
    assert got == v, f"the attempt-started record of {node}, {started}, gives {field} {got!r}, not {v}"


# --- BS-743: waiting for a Model


@given('the Model "{model:Name}" declares "concurrency: {n:d}"')
def model_concurrency_colon(context, model, n):
    cc.model(context.world, model, n)


@given('"{a:Name}" and "{b:Name}" are derivation nodes on "{model:Name}", ready at once')
def two_nodes_ready(context, a, b, model):
    w = context.world
    if cc.state(w).get("model") != model:
        raise AssertionError(f"the scenario registered no Model {model} before this step")
    for node in (a, b):
        cc.route(w, node, model, [])
    w.policy_of(w.job_name)["approvers"] = [w.me()]
    rc.state(w)["nodes"] = (a, b)


@given('the test model holds each response until released')
def holds_until_released(context):
    w = context.world
    name = cc.state(w).get("double") or "tm"
    for n in (1, 2):
        w.model_setup.append((name, "hold", {"request": n}))
    rc.state(w)["held"] = name


@when('"{job:Name}" runs, and the first response is held')
def runs_first_held(context, job):
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario's job is {w.job_name}, not {job}")
    w.ensure_applied()
    try:
        w.wait_for("a request at the test model", lambda: cc.double(w).control("open")["open"] >= 1)
    except AssertionError:
        raise AssertionError("no request of the job reached the test model") from None


@then('the view of "{job:Name}" shows exactly {n:d} of "{a:Name}" and "{b:Name}" as waiting for "{model:Name}"')
def view_shows_waiting(context, job, n, a, b, model):
    w = context.world
    rc.require(w)
    try:
        w.wait_for(f"{n} of {a} and {b} waiting for {model}",
                   lambda: sum(rc.waiting_for(w, x) == {"model": model} for x in (a, b)) == n, 15.0)
    except AssertionError:
        pass
    got = {x: rc.waiting_for(w, x) for x in (a, b)}
    waiting = [x for x, v in got.items() if v == {"model": model}]
    assert len(waiting) == n, f"view(show='state') gives waitingFor {got}; the scenario expects {n} waiting for {model}"


@then('once both have ended, it shows neither as waiting')
def neither_waiting(context):
    w = context.world
    a, b = rc.state(w)["nodes"]
    def ended():
        # The second request is held as it arrives, after the first is let go: released each time.
        cc.double(w).control("release")
        return all(w.node_info(x).get("state") in ("success", "failed") for x in (a, b))
    try:
        w.wait_for(f"{a} and {b} ended", ended)
    except AssertionError:
        raise AssertionError(f"{a} and {b} are {[w.node_info(x).get('state') for x in (a, b)]}, not ended") from None
    got = {x: rc.waiting_for(w, x) for x in (a, b) if rc.waiting_for(w, x)}
    assert not got, f"once both ended, view(show='state') still gives waitingFor {got}"
