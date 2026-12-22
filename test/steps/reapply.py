# SPDX-License-Identifier: Apache-2.0
"""Re-applying a declaration (BEHAVIOUR-SPECS.md, 5.5; ARCHITECTURE.md, "drome's API, from area
5.5"): an unchanged declaration does nothing, a change reaches only what has not happened yet, a
removed node settles its act, completed work and a settled act are not rescheduled or run again, the
seal and the project hold, and a dry run changes nothing and says what would.

The job is j1 of three nodes (support/reapply.py): ``n1`` finished, ``n2`` running, ``n3`` not
started. The Background only names it; the job is made to run when a step first acts on it, because
the Givens still decide what its nodes are and a When may still decide who re-applies.

- **A re-application** is ``apply`` of j1's own name again, the declaration rebuilt from the state
  the steps keep; a dry run is the same with ``dry_run``. What drome answered is kept as it
  answered: its outcome (``reapplied``, ``dry-run``, or a refusal), its ``changes`` and its
  reasons.
- **What a node ran under** is told by the version in what it reports (a program, through
  ``probe-reads``) or in its task (an agent, in the request tm received for its attempt).
- **What did not change** is read from the log: no record of the graph, other than the one
  ``reapplied``, after the answer; and from view(show='state'): the same nodes, in the same states, with
  the same attempts.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import growth as gr  # noqa: E402
from support import reapply as rp, types  # noqa: E402,F401
from support.records import name_of  # noqa: E402
from support.world import ACCEPT  # noqa: E402

ACTS = "acts"


def of_job(w, job):
    if job != rp.JOB:
        raise AssertionError(f"the scenario has no job {job}")
    return rp.state(w)


def of_tool(tool, want):
    if tool != want:
        raise AssertionError(f"the scenario's finished node calls {want}, not {tool}")


def kept(w):
    """What the last re-application answered, and what the log and graph held before it."""
    r = rp.state(w)
    if not r.get("result"):
        raise AssertionError("no declaration was re-applied before this step")
    return r, r["result"], r["snap"]


def attempts(w, node):
    return [a.get("attempt") for a in w.log().attempts_of(node)]


def settled(w, node):
    return rp.finished(w, node)


# --- the Background, and the Givens that shape the job


@given('"{job:Name}" is running, with one node not started, one running and one finished')
def running_job(context, job):
    """Only names the job: it is made when a step acts on it (support/reapply.py, realise)."""
    w = context.world
    of_job(w, job)
    w.job_name, w.node_name = job, rp.FINISHED


@given("the finished node is a derivation")
def finished_is_derivation(context):
    rp.state(context.world)["effect"] = False


@given('the finished node is an effect node that settled call "{call:Name}" to "{tool:Name}"')
def finished_is_effect(context, call, tool):
    of_tool(tool, rp.ACT)
    r = rp.state(context.world)
    r["effect"], r["alias"] = True, call


@given('the finished node settled an "{cls:Name}" call whose tool declares the compensating tool '
       '"{comp:Name}"')
def finished_settled_act(context, cls, comp):
    """An effect node that made one call to the tool ``probe-acts``, which declares ``comp`` as
    its compensation, and that reads the output of a producer finished before it: the producer is
    what a declaration changes to make the effect's input stale. A person approves, as in area
    2.3."""
    if cls != ACTS or comp != rp.RESTORE:
        raise AssertionError(f"the scenario expects an acts call and {rp.RESTORE}, not {cls} and "
                             f"{comp}")
    r = rp.state(context.world)
    r.update(effect=True, alias="c1", compensation=True, producer=True)


@given('the running node is in the middle of an "{cls:Name}" call')
def running_in_act(context, cls):
    """The running node is an agent whose call to ``probe-acts`` the double holds."""
    if cls != ACTS:
        raise AssertionError(f"the scenario expects an acts call, not {cls}")
    rp.state(context.world)["mid_act"] = True


@given('"{job:Name}" also holds a node created at run time by the finished node')
def holds_created(context, job):
    of_job(context.world, job)["creates"] = True


# --- the Whens


@when("the same declaration is re-applied")
def reapply_same(context):
    rp.reapply(context.world)


def reapplied(w):
    return rp.state(w)["result"]["outcome"] == "reapplied"


@when("a declaration changing all three nodes is re-applied")
def reapply_all(context):
    """Each node declares another version. ``n2`` reads ``n1``, so that re-deriving ``n1`` has a
    reader to make stale, and ``n3`` reads ``n2``. When drome has answered, ``n2``'s attempt is
    let go, and the job is waited for to settle."""
    w = context.world
    rp.state(w)["reads_f"] = True
    rp.reapply(w, change=lambda r: rp.bump(w, rp.FINISHED, rp.RUNNING, rp.WAITING))
    if reapplied(w):
        rp.let_go(w)

        def done():
            return (len(attempts(w, rp.FINISHED)) >= 2 and len(attempts(w, rp.RUNNING)) >= 2
                    and all(settled(w, n) for n in (rp.FINISHED, rp.RUNNING, rp.WAITING)))
        rp.soft(w, done)
        rp.quiet(w)


@when("a declaration without the running node is re-applied")
def reapply_without_running(context):
    """``n2`` is removed, and ``n3``, which could not be without what it reads. When drome has
    answered, the held call to ``probe-acts`` is let go, so that it settles."""
    w = context.world

    def change(r):
        r["drop"] |= {rp.RUNNING, rp.WAITING}
    rp.reapply(w, change=change)
    if reapplied(w):
        w.doubles[rp.ACT].control("release")

        def act_settled():
            log = w.log()
            calls = log.intents(rp.RUNNING, rp.ACT, "tool")
            return bool(calls) and bool(log.settlements(calls[0]["body"]["call"]))
        rp.soft(w, act_settled)
        rp.quiet(w)


@when("a declaration moving the finished node before its own producer is re-applied")
def reapply_moved(context):
    """``n1``, which has finished, comes to read ``n3``'s output, which is not published: it would
    have to run again after it."""
    w = context.world
    rp.reapply(w, change=lambda r: r.update(f_reads_s=True))


@when("a declaration making that node's input stale is re-applied")
def reapply_stale_input(context):
    """The declaration of ``p1``, whose output ``n1`` read, is another one: ``p1`` is re-derived, and
    ``n1``, which has acted, is stale. When drome has answered, the job is waited for to ask."""
    w = context.world
    rp.reapply(w, change=lambda r: rp.bump(w, rp.PRODUCER))
    if reapplied(w):
        rp.soft(w, lambda: w.questions(rp.FINISHED))
        rp.quiet(w)


@when('a declaration of "{job:Name}" with a check removed from its acceptance contract is '
      're-applied')
def reapply_without_check(context, job):
    w = context.world
    of_job(w, job)["two_checks"] = True
    rp.reapply(w, change=lambda r: w.contract.update(accepts={"checks": [ACCEPT]}))


@when('a declaration of "{job:Name}" naming a different result node is re-applied')
def reapply_other_result(context, job):
    w = context.world
    of_job(w, job)
    rp.reapply(w, change=lambda r: w.contract.update(result=rp.RUNNING))


def people(w):
    w.members_with({u: (["Job"], ["*"], p) for u, p in rp.PEOPLE.items()})


def reapply_as(w, user, job, expect):
    of_job(w, job)
    people(w)
    rp.state(w)["expect"] = expect
    rp.reapply(w, user=user)


@when('the scheduling agent "{user:Name}" re-applies the declaration of "{job:Name}"')
def agent_reapplies(context, user, job):
    reapply_as(context.world, user, job, "not-a-person")


@when('"{user:Name}", of another project re-applies the declaration of "{job:Name}"')
def other_project_reapplies(context, user, job):
    reapply_as(context.world, user, job, "other-project")


@when('"{user:Name}", of the project of "{of:Name}" re-applies the declaration of "{job:Name}"')
def same_project_reapplies(context, user, of, job):
    of_job(context.world, of)
    reapply_as(context.world, user, job, None)


@when("a declaration changing the task of the finished node is re-applied")
def reapply_task(context):
    """``n1`` declares another task. If it is a derivation, drome re-derives it and the job is
    waited for to settle."""
    w = context.world
    rp.reapply(w, change=lambda r: rp.bump(w, rp.FINISHED))
    if reapplied(w):
        rp.soft(w, lambda: len(attempts(w, rp.FINISHED)) >= 2 and settled(w, rp.FINISHED))
        rp.quiet(w)


@when("a declaration touching all three nodes is dry-run")
def dry_run_all(context):
    """``n1`` declares another task, which makes ``n2``, its reader, stale; ``n3`` is removed; ``n4``
    is added."""
    w = context.world
    rp.state(w)["reads_f"] = True

    def change(r):
        rp.bump(w, rp.FINISHED)
        r["drop"].add(rp.WAITING)
        r["add"] = True
    rp.reapply(w, dry_run=True, change=change)


# --- BS-196: nothing changes


@then("the log records the re-application and no other change")
def only_the_record(context):
    w = context.world
    r, res, snap = kept(w)
    assert res["outcome"] == "reapplied", (f"drome answered the re-application {res['outcome']!r}, "
                                           f"not reapplied: {res['reasons']}")
    changes = rp.sorted_changes(res["changes"])
    assert not any(changes.values()), f"the answer reports changes: {changes}"
    new = rp.since(w, snap, rp.STRUCTURE)
    kinds = [x["kind"] for x in new]
    assert kinds == ["reapplied"], f"the log gained the records {kinds}, not one reapplied"
    body = new[0]["body"]
    assert body.get("from") == body.get("to"), (
        f"the record names the declaration {body.get('from')} replaced by {body.get('to')}: "
        "they are one when nothing changed")
    assert not any(rp.sorted_changes(body.get("changes")).values()), (
        f"the record reports changes: {body.get('changes')}")
    assert body.get("by") == w.me(), f"the record says it was by {body.get('by')!r}, not {w.me()}"
    assert rp.snapshot(w)["graph"] == snap["graph"], (
        f"the graph was {snap['graph']} and is {rp.snapshot(w)['graph']}")


# --- BS-197: a change reaches only what has not started


@then("the node not started runs as changed")
def waiting_runs_as_changed(context):
    w = context.world
    ran = [x.get("version") for x in w.reports("ran", rp.WAITING)]
    assert ran, f"{rp.WAITING} never ran, so it did not run as changed"
    assert set(ran) == {"2"}, (f"{rp.WAITING} ran under the versions {ran}: it had not started, so "
                               "every attempt of it is the changed declaration's, version 2")
    published = rp.published(w, rp.WAITING)
    assert published and published[-1] == rp.digest_of(rp.WAITING, 2), (
        f"the last output of {rp.WAITING} is {published[-1:]}, not that of version 2")


@then("the running node finishes its current attempt unchanged and starts its next one as changed")
def running_changes_at_its_next_attempt(context):
    w = context.world
    ran = [x.get("version") for x in w.reports("ran", rp.RUNNING)]
    assert ran[:1] == ["1"] and ran.count("1") == 1 and ran[-1] == "2", (
        f"{rp.RUNNING} ran under the versions {ran}: its attempt was running, so it goes on as it "
        "was, version 1, and its next is version 2")
    log = w.log()
    started = log.attempts_of(rp.RUNNING)
    assert len(started) >= 2, f"{rp.RUNNING} has {len(started)} attempts, not its next one"
    first = log.kind("attempt-ended", attempt=started[0]["attempt"])
    assert first and first[-1]["body"].get("outcome") == "success", (
        f"the attempt {started[0]['attempt']} that was running ended "
        f"{[x['body'].get('outcome') for x in first] or 'never'}, not success: it was not left to "
        "finish")
    pubs = rp.published(w, rp.RUNNING, log)
    assert pubs and pubs[0] == rp.digest_of(rp.RUNNING, 1), (
        f"the first output of {rp.RUNNING} is {pubs[:1]}, not the one version 1 hands over")
    changes = rp.sorted_changes(kept(w)[1]["changes"])
    assert rp.RUNNING in changes["next"], f"the answer's next is {changes['next']}, not {rp.RUNNING}"


def re_derived(w, node):
    """The attempts of `node` are two or more, the later under the changed task, and what it
    published the second time supersedes the first."""
    log = w.log()
    started = [a["attempt"] for a in log.attempts_of(node)]
    assert len(started) >= 2, f"{node} has {len(started)} attempts, so it was not re-derived"
    seen = rp.versions_by_attempt(w, node)
    assert seen.get(started[0]) == {"1"} and seen.get(started[-1]) == {"2"}, (
        f"the requests of {node}'s attempts carried the task versions "
        f"{[seen.get(a) for a in started]}, not version 1 and then version 2")
    pubs = rp.published(w, node, log)
    assert len(pubs) >= 2 and pubs[0] != pubs[-1], f"{node} published {pubs}: a different output was expected"
    assert [x for x in log.kind("supersession") if x["body"].get("node") == node], (
        f"the log holds no supersession of the output of {node}")


@then("the finished node is re-derived, and its readers are made stale")
def finished_re_derived(context):
    w = context.world
    re_derived(w, rp.FINISHED)
    log = w.log()
    assert log.kind("stale", node=rp.RUNNING), (
        f"the log holds no stale record of {rp.RUNNING}, which read the output of {rp.FINISHED}")
    changes = rp.sorted_changes(kept(w)[1]["changes"])
    assert rp.FINISHED in changes["rederived"], f"the answer's rederived is {changes['rederived']}"
    assert rp.RUNNING in changes["stale"], f"the answer's stale is {changes['stale']}"


# --- BS-198: a removed node lets its act settle


@then('its "{cls:Name}" call settles')
def act_settles(context, cls):
    w = context.world
    log = w.log()
    calls = log.intents(rp.RUNNING, rp.ACT, "tool")
    assert calls, f"{rp.RUNNING} made no call to {rp.ACT}"
    call = calls[0]["body"]["call"]
    assert log.settlements(call), (
        f"the call {call} to {rp.ACT} was not settled; it was closed {log.closings(call) or 'by nothing'}")
    assert not log.closings(call), f"the call {call} was closed, {log.closings(call)[0]['body']}"
    assert len(w.invocations(rp.ACT)) == 1, f"{rp.ACT} was invoked {len(w.invocations(rp.ACT))} times"


@then("no further attempt of it starts")
def no_further_attempt(context):
    w = context.world
    started = attempts(w, rp.RUNNING)
    assert len(started) == 1, f"{rp.RUNNING} has the attempts {started}, not its first alone"
    cancelled = kept(w)[1]["changes"]
    assert rp.RUNNING in rp.sorted_changes(cancelled)["cancelled"], (
        f"the answer's cancelled is {rp.sorted_changes(cancelled)['cancelled']}, not {rp.RUNNING}")


@then("the node created at run time is untouched")
def created_untouched(context):
    w = context.world
    log = w.log()
    assert gr.created_records(w, log, rp.CREATED), f"the log holds no record that {rp.CREATED} was created"
    assert len(attempts(w, rp.CREATED)) == 1, f"{rp.CREATED} has the attempts {attempts(w, rp.CREATED)}"
    ended = [x for x in log.kind("node", node=rp.CREATED) if x["body"].get("outcome")]
    assert [x["body"]["outcome"] for x in ended] == ["success"], (
        f"{rp.CREATED} ended {[x['body'].get('outcome') for x in ended]}, not success alone")
    changes = rp.sorted_changes(kept(w)[1]["changes"])
    named = [k for k, names in changes.items() if rp.CREATED in names]
    assert not named, f"the answer lists {rp.CREATED} among its {named}"


# --- the refusals


def nothing_changed(w, snap):
    changed = rp.since(w, snap, rp.STRUCTURE)
    assert not changed, f"the log gained {[(x['kind'], x['body']) for x in changed][:3]}"
    assert rp.snapshot(w)["graph"] == snap["graph"], (
        f"the graph was {snap['graph']} and is {rp.snapshot(w)['graph']}")


@then("the re-application is rejected")
def rejected(context):
    w = context.world
    r, res, snap = kept(w)
    assert res["outcome"] == "refused" and res["reasons"], (
        f"drome answered the re-application {res['outcome']!r} with the reasons {res['reasons']}, "
        "not a refusal with its reasons")
    nothing_changed(w, snap)
    if r.get("expect"):
        assert r["expect"] in rp.text_of(res), (
            f"the refusal {rp.text_of(res)[:300]} does not give {r['expect']}")


@then('the re-application is rejected, naming the node and "{call:Name}"')
def rejected_naming(context, call):
    w = context.world
    r, res, snap = kept(w)
    assert res["outcome"] == "refused" and res["reasons"], (
        f"drome answered the re-application {res['outcome']!r} with the reasons {res['reasons']}")
    text = rp.text_of(res)
    call_id = w.call_id(call)
    assert rp.FINISHED in text and call_id in text, (
        f"the refusal {text[:300]} does not name {rp.FINISHED} and {call} ({call_id})")
    nothing_changed(w, snap)


@then("the re-application is applied")
def applied(context):
    w = context.world
    r, res, snap = kept(w)
    assert res["outcome"] == "reapplied", (f"drome answered the re-application {res['outcome']!r}, "
                                           f"not reapplied: {res['reasons']}")
    if r.get("user"):
        by = [x["by"] for x in (y["body"] for y in rp.since(w, snap, {"reapplied"}))]
        assert by == [r["user"]], f"the log records the re-application by {by}, not by {r['user']}"


@then('the digest of the acceptance contract of "{job:Name}" is unchanged')
def digest_unchanged(context, job):
    w = context.world
    r = of_job(w, job)
    now = rp.contract_digest(w)
    assert now == r["digest"], f"the digest of the contract was {r['digest']} and is {now}"


# --- BS-200 and BS-291: an act is not undone, nor run again


@then("no new attempt of that node starts")
def no_new_attempt(context):
    w = context.world
    started = attempts(w, rp.FINISHED)
    assert len(started) == 1, f"{rp.FINISHED} has the attempts {started}, not its first alone"


@then('that node is blocked with a question naming the settled call and "{comp:Name}"')
def blocked_with_question(context, comp):
    w = context.world
    state = w.node_info(rp.FINISHED).get("state")
    assert state == "blocked", f"{rp.FINISHED} is {state}, not blocked"
    call = w.call_id(rp.state(w)["alias"])
    qs = w.questions(rp.FINISHED)
    named = [q for q in qs if isinstance(q.get("names"), dict) and q["names"].get("call") == call
             and name_of(q["names"].get("tool")) == rp.ACT and rp.offers(q["names"], comp)]
    assert named, (f"{rp.FINISHED} has the open questions {[q.get('names') for q in qs]}, none "
                   f"naming the settled call {call} to {rp.ACT} and the compensation {comp}")


@then("the finished node is re-derived")
def finished_re_derived_alone(context):
    re_derived(context.world, rp.FINISHED)


# --- BS-201: a dry run


@then("the report lists every node it would add, cancel, re-derive or make stale")
def dry_run_report(context):
    w = context.world
    r, res, snap = kept(w)
    assert res["outcome"] == "dry-run", (f"drome answered the dry run {res['outcome']!r}, not "
                                         f"dry-run: {res['reasons']}")
    assert isinstance(res["changes"], dict), f"the dry run gives no changes: {res['raw']}"
    got = rp.sorted_changes(res["changes"])
    assert got["added"] == [rp.ADDED], f"it would add {got['added']}, not {rp.ADDED}"
    assert got["cancelled"] == [rp.WAITING], f"it would cancel {got['cancelled']}, not {rp.WAITING}"
    assert got["rederived"] == [rp.FINISHED], (
        f"it would re-derive {got['rederived']}, not {rp.FINISHED}")
    assert rp.RUNNING in got["stale"], f"it would make stale {got['stale']}, not {rp.RUNNING}"


@then('the log and graph of "{job:Name}" are unchanged')
def log_and_graph_unchanged(context, job):
    w = context.world
    r = of_job(w, job)
    nothing_changed(w, r["snap"])
    assert rp.ADDED not in rp.snapshot(w)["graph"], f"the graph holds {rp.ADDED}"
