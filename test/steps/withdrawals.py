# SPDX-License-Identifier: Apache-2.0
"""Withdrawing an approval (BEHAVIOUR-SPECS.md, 5.30, BS-842 to BS-846; ARCHITECTURE.md, "What drome
holds, from areas 5.28 to 5.30"): `withdraw` on every surface, `approvals` of what stands, what is
outside used no more at once, a retry after a new approval, and a Schedule's version.

How each surface is asked, what is outside and how the node that uses it is held are in
test/support/withdrawals.py.

- **"The server of "x" received nothing more"** compares what the server had received when the
  approval was withdrawn with what it has once the node's attempt has ended.
- **"Naming them"** is the object's name and its version, in the question as the job's state gives
  it and as drome reads it.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import listings as ls  # noqa: E402
from support import object_deletes as od  # noqa: E402
from support import schedules as sc  # noqa: E402
from support import types  # noqa: E402,F401
from support import withdrawals as wd  # noqa: E402

OWNER = wd.OWNER


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def note(w, **kw):
    wd.state(w).setdefault("noted", {}).update(kw)


def noted(w, key):
    got = wd.state(w).get("noted", {})
    if key not in got:
        raise AssertionError(f"the scenario made no {key} before this step")
    return got[key]


# --- BS-842: the withdrawal, on every surface


@given('the outside Tool "{tool:Name}" has versions {a:d} and {b:d}, both approved for "{project:Name}"')
def tool_two_versions(context, tool, a, b, project):
    w = context.world
    the("versions", (a, b), (1, 2))
    wd.require(w)
    wd.outside_tool(w, tool, project, versions=b)


@when('"{who:Name}" withdraws the approval of "{name:Name}", naming no version, through the CLI, through the MCP '
      'server, through the API and through the Python client, approving it again between, then withdraws version '
      '{v:d} a second time')
def withdraws_on_every_surface(context, who, name, v):
    w = context.world
    the("user", who, OWNER)
    wd.require(w)
    rec = wd.obj(w, name)
    surfaces = (ls.CLI, ls.MCP, ls.API, ls.LIB)
    rounds = []
    for i, surface in enumerate(surfaces):
        rounds.append(wd.withdraw(w, who, surface, rec["kind"], name, None, rec["project"]))
        if i + 1 < len(surfaces):
            wd.approve(w, rec["kind"], name, v, rec["project"])
    note(w, rounds=rounds, name=name, version=v,
         last=wd.withdraw(w, who, ls.CLI, rec["kind"], name, v, rec["project"]))


@then('each of the four answers names version {v:d}, its digest, "{who:Name}" and a time')
def four_answers(context, v, who):
    w = context.world
    the("user", who, OWNER)
    problems = []
    for got in noted(w, "rounds"):
        where = f"through {got['surface']}"
        if got["refused"] or not isinstance(got["answer"], dict):
            problems.append(f"{where}, it was refused: {ls.text_of(got)[:300]}")
            continue
        doc = got["answer"]
        if doc.get("version") != v:
            problems.append(f"{where}, it names version {doc.get('version')!r}, not {v}")
        if not wd.oa.is_digest(doc.get("digest")):
            problems.append(f"{where}, its digest is {doc.get('digest')!r}")
        if w.me() not in [doc.get("by")] + [x.get("by") for x in doc.values() if isinstance(x, dict)]:
            problems.append(f"{where}, it does not name the owner, {w.me()}: {doc}")
        near = [t for t, at in od.times_in(doc) if got["asked"] - ls.SLACK <= at <= got["answered"] + ls.SLACK]
        if not near:
            problems.append(f"{where}, it names no time between when it was asked and answered: {doc}")
    ls.no_problems(f"the withdrawals of {noted(w, 'name')}", problems)


@then('the last withdrawal is refused "{code:Name}"')
def last_withdrawal_refused(context, code):
    got = noted(context.world, "last")
    ls.no_problems(f"the second withdrawal in a row, {ls.text_of(got)[:300]}", ls.refusal_problems(got, code))


@then('a withdrawal by "{who:Name}" of version {v:d} is refused "{code:Name}", and the approval of version {v2:d} '
      'stands')
def members_withdrawal(context, who, v, code, v2):
    w = context.world
    the("version that stands", v2, v)
    rec = wd.obj(w, noted(w, "name"))
    got = wd.withdraw(w, who, ls.CLI, rec["kind"], rec["name"], v, ls.project_for(who, rec["project"]))
    problems = ls.refusal_problems(got, code)
    if not wd.of(wd.standing(w), rec["name"], v):
        problems.append(f"the approvals hold no approval of version {v}: {wd.of(wd.standing(w), rec['name'])}")
    ls.no_problems(f"the withdrawal of version {v} of {rec['name']} by {who}, {ls.text_of(got)[:300]}", problems)


@then('the approvals with all hold four approvals and four withdrawals of version {v:d}, each a record of its own, '
      'in order')
def four_and_four(context, v):
    w = context.world
    name = noted(w, "name")
    found = wd.of(wd.standing(w, all_=True), name, v)
    problems = [] if len(found) == 4 else [f"they hold {len(found)} approvals of version {v}, not four"]
    last = None
    for i, r in enumerate(found, 1):
        problems += [f"approval {i}: {p}" for p in wd.ended_problems(r, w.me(), "withdrawn")]
        try:
            at, ended = ls.moment(r.get("at")), ls.moment((r.get("ended") or {}).get("at"))
        except AssertionError as e:
            problems.append(f"approval {i}: {e}")
            continue
        if not ((last is None or last <= at) and at <= ended):
            problems.append(f"approval {i} is given at {r.get('at')!r} and ended at {r['ended'].get('at')!r}, out "
                            "of order")
        last = ended
    ls.no_problems(f"the approvals of {name} with all, {found}", problems)


# --- BS-843: approvals lists what stands


@given('"{who:Name}" has approved the Model "{model:Name}", the Tool "{tool:Name}" and the Conversation '
       '"{conversation:Name}" for "{project:Name}", and version {v:d} of the Schedule "{s:Name}"')
def approved_four(context, who, model, tool, conversation, project, v, s):
    w = context.world
    the("user", who, OWNER)
    wd.require(w)
    wd.projects(w)
    rec = wd.agent_schedule(w, s)   # first: declaring the agent starts drome again
    wd.outside_model(w, model, project)
    wd.outside_tool(w, tool, project)
    wd.outside_conversation(w, conversation, project)
    the("version of the Schedule", rec["version"], v)
    note(w, four=[model, tool, conversation, s])


@given('"{who:Name}" has withdrawn the approval of "{tool:Name}", and deleted the Model "{model:Name}"')
def withdrawn_and_deleted(context, who, tool, model):
    w = context.world
    the("user", who, OWNER)
    rec = wd.obj(w, tool)
    wd.withdrawn(w, rec["kind"], tool, None, rec["project"])
    held = od.read_any(w, "Model", model)
    od.made(w, od.delete(w, OWNER, ls.LIB, "Model", model, held.get("project")))
    note(w, withdrawn=tool, deleted=model)


def reads_both(context, who, surface):
    w = context.world
    note(w, readings=[wd.read_approvals(w, who, surface), wd.read_approvals(w, who, surface, all_=True)])


for _surface in ls.SURFACES:
    when(f'"{{who:Name}}" reads the approvals through {_surface}, without all and with all')(
        lambda context, who, surface=_surface: reads_both(context, who, surface))


@then('the first answer holds those of "{a:Name}" and "{b:Name}" alone, each with its kind, name, version, digest '
      'and project')
def first_holds_standing(context, a, b):
    w = context.world
    got = noted(w, "readings")[0]
    found = wd.records(got)
    mine = [r for r in found if r.get("name") in noted(w, "four")]
    problems = [] if sorted(r.get("name") for r in mine) == sorted([a, b]) else [
        f"it holds the approvals of {[r.get('name') for r in mine]}, not those of {a} and {b} alone"]
    for r in mine:
        problems += [f"the approval of {r.get('name')}: {p}" for p in wd.record_problems(r)]
        if "ended" in r:
            problems.append(f"the approval of {r.get('name')} is ended: {r['ended']!r}")
    ls.no_problems(f"the approvals without all {got['surface']}", problems)


@then('the second holds all four, that of "{tool:Name}" ended by "{who:Name}" as "{why:Name}" and that of '
      '"{model:Name}" as "{how:Name}"')
def second_holds_all(context, tool, who, why, model, how):
    w = context.world
    the("user", who, OWNER)
    got = noted(w, "readings")[1]
    found = wd.records(got)
    problems = []
    for name in noted(w, "four"):
        mine = wd.of(found, name)
        if len(mine) != 1:
            problems.append(f"it holds {len(mine)} approvals of {name}")
            continue
        r = mine[0]
        problems += [f"the approval of {name}: {p}" for p in wd.record_problems(r)]
        if name == tool:
            problems += [f"the approval of {name}: {p}" for p in wd.ended_problems(r, w.me(), why)]
        elif name == model:
            problems += [f"the approval of {name}: {p}" for p in wd.ended_problems(r, None, how)]
        elif "ended" in r:
            problems.append(f"the approval of {name} is ended: {r['ended']!r}")
    ls.no_problems(f"the approvals with all {got['surface']}", problems)


# --- BS-844: what is withdrawn is used no more


@given('the node "{node:Name}" of a job of "{project:Name}" runs on the outside Model "{name:Name}", its first '
       'response held and then released')
def node_on_model(context, node, project, name):
    w = context.world
    the("node", node, wd.NODE)
    the("project", project, wd.PA)
    wd.require(w)
    wd.node_on_outside_model(w, name)


@given('the node "{node:Name}" of a job of "{project:Name}" is granted the outside Tool "{name:Name}", and is between '
       'two calls of it')
def node_with_tool(context, node, project, name):
    w = context.world
    the("node", node, wd.NODE)
    the("project", project, wd.PA)
    wd.require(w)
    wd.node_granted_outside_tool(w, name)


@given('the node "{node:Name}" of a job of "{project:Name}" has joined the outside Conversation "{name:Name}", and is '
       'between two posts')
def node_in_conversation(context, node, project, name):
    w = context.world
    the("node", node, wd.NODE)
    the("project", project, wd.PA)
    wd.require(w)
    wd.node_joined_outside_conversation(w, name)


def withdraws_and_goes_on(context, who, kind, name):
    w = context.world
    the("user", who, OWNER)
    rec = wd.obj(w, name)
    the("kind", kind, rec["kind"])
    before = wd.received(w, name)
    wd.withdrawn(w, kind, name, None, rec["project"])
    note(w, before=before, ended=wd.go_on(w), name=name)


for _kind in ("Model", "Tool", "Conversation"):
    when(f'"{{who:Name}}" withdraws the approval of the {_kind} "{{name:Name}}", and the job goes on')(
        lambda context, who, name, kind=_kind: withdraws_and_goes_on(context, who, kind, name))


def nothing_more(context, name, node):
    w = context.world
    the("node", node, wd.NODE)
    before, now = noted(w, "before"), wd.received(w, name)
    assert now == before, (f"the server of {name} had received {before} when the approval was withdrawn, and has "
                           f"{now} now")


@then('the server of "{name:Name}" received nothing more of "{node:Name}"')
def server_nothing_more(context, name, node):
    nothing_more(context, name, node)


@then('the agora of "{name:Name}" received nothing more of "{node:Name}"')
def agora_nothing_more(context, name, node):
    nothing_more(context, name, node)


def attempt_ends_withdrawn(context, node, outcome, reason, kind, name):
    w = context.world
    the("node", node, wd.NODE)
    the("outcome", outcome, "failed")
    the("reason", reason, wd.REASON)
    rec = wd.obj(w, name)
    the("kind", kind, rec["kind"])
    ls.no_problems(f"the attempt of {node}", wd.withdrawn_failure_problems(w, noted(w, "ended"), rec))


for _kind in ("Model", "Tool", "Conversation"):
    then(f'the attempt of "{{node:Name}}" ends "{{outcome:Name}}" with the reason "{{reason:Name}}", naming the '
         f'{_kind} "{{name:Name}}" and its version')(
        lambda context, node, outcome, reason, name, kind=_kind:
        attempt_ends_withdrawn(context, node, outcome, reason, kind, name))


@then('"{node:Name}" is "{state:Name}", with a question for the owner naming them')
def blocked_with_question(context, node, state):
    w = context.world
    the("node", node, wd.NODE)
    the("state", state, "blocked")
    rec = wd.obj(w, noted(w, "name"))
    q = wd.blocked_question(w)
    text = wd.question_text(w, q)
    problems = [] if q.get("addressedTo") == "person" else [f"it is addressed to {q.get('addressedTo')!r}"]
    if not ls.names(text, rec["name"]):
        problems.append(f"it does not name {rec['name']}")
    if not wd.names_version(text, rec["name"], rec["version"]):
        problems.append(f"it does not name version {rec['version']}")
    ls.no_problems(f"the question of {node}, {text[:600]}", problems)


def new_job_refused(context, project, kind, name, code):
    w = context.world
    the("project", project, wd.PA)
    rec = wd.obj(w, name)
    the("kind", kind, rec["kind"])
    o = wd.new_job_naming(w, rec)
    wd.pj.refused_with(o, f"the new job of {project} naming {name}", code, name)


for _kind in ("Model", "Tool", "Conversation"):
    then(f'a new job of "{{project:Name}}" naming the {_kind} "{{name:Name}}" is refused "{{code:Name}}"')(
        lambda context, project, name, code, kind=_kind: new_job_refused(context, project, kind, name, code))


# --- BS-845: after a new approval


@given('the node "{node:Name}" is blocked by the withdrawal of the approval of the Model "{name:Name}"')
def node_blocked(context, node, name):
    w = context.world
    the("node", node, wd.NODE)
    wd.require(w)
    rec = wd.node_on_outside_model(w, name)
    wd.withdrawn(w, "Model", name, None, rec["project"])
    wd.go_on(w)
    wd.blocked_question(w)
    note(w, name=name)


@when('"{who:Name}" answers "{how:Name}", then approves "{name:Name}" again and answers "{again:Name}" once more')
def retries_twice(context, who, how, name, again):
    w = context.world
    the("user", who, OWNER)
    the("answers", (how, again), ("retry", "retry"))
    rec = wd.obj(w, name)
    before = wd.received(w, name)
    first = wd.answer_retry(w)
    between = wd.received(w, name)
    wd.approve(w, rec["kind"], name, rec["version"], rec["project"])
    second = wd.answer_retry(w)
    note(w, first=first, second=second, counts=(before, between))


@then('the attempt of the first retry ends "{outcome:Name}" with the reason "{reason:Name}", and the server of '
      '"{name:Name}" received nothing')
def first_retry(context, outcome, reason, name):
    w = context.world
    the("outcome", outcome, "failed")
    the("reason", reason, wd.REASON)
    problems = wd.withdrawn_failure_problems(w, noted(w, "first"), wd.obj(w, name))
    before, between = noted(w, "counts")
    if between != before:
        problems.append(f"the server of {name} had received {before} before the retry and {between} after it")
    ls.no_problems("the attempt of the first retry", problems)


@then('the attempt of the second sends the server of "{name:Name}" a request, and "{node:Name}" completes')
def second_retry(context, name, node):
    w = context.world
    the("node", node, wd.NODE)
    _, between = noted(w, "counts")
    body = noted(w, "second")["body"]
    problems = []
    if wd.received(w, name) <= between:
        problems.append(f"the server of {name} received no request of it: {wd.received(w, name)} in all")
    if body.get("outcome") == "failed":
        problems.append(f"it ended failed: {wd.failure_text(w, noted(w, 'second'))[:400]}")
    state = w.node_info(node).get("state")
    if state in wd.ex.NOT_ENDED or state == "failed":
        problems.append(f"{node} is {state!r}")
    ls.no_problems("the attempt of the second retry", problems)


# --- BS-846: a Schedule's version


@given('the Schedule "{s:Name}", declared by "{agent:Name}", has its version approved, and a job of its last firing '
       'is held running')
def schedule_running(context, s, agent):
    w = context.world
    the("declarer", agent, sc.AGENT)
    wd.require(w)
    wd.agent_schedule(w, s, node="agent")
    note(w, schedule=s, running=wd.hold_run(w, s))


def firing_at(w, s, due):
    """The firing of `s` due at `due`, once drome has decided it, or None where it records none."""
    return sc.poll(lambda: sc.firing_for(sc.read(w, s)["firings"], due), sc.CALM + 5)


@when('"{who:Name}" withdraws the approval of "{s:Name}", two of its due times pass, "{who2:Name}" approves it again, '
      'and one more due time passes')
def schedule_withdrawn(context, who, s, who2):
    w = context.world
    the("user", (who, who2), (OWNER, OWNER))
    rec = wd.obj(w, s)
    wd.withdrawn(w, "Schedule", s)
    unapproved = [firing_at(w, s, sc.fire(w, s)) for _ in range(2)]
    job = noted(w, "running")
    still = not sc.finished(w, job)
    # The run is let go before the third due time, so that no overlap rule decides that firing.
    wd.let_run_go(w)
    done = sc.poll(lambda: sc.finished(w, job), sc.LONG, 0.5)
    wd.approve(w, "Schedule", s, rec["version"])
    due = sc.fire(w, s)
    third = sc.poll(lambda: (lambda f: f if f and f.get("job") else None)(
        sc.firing_for(sc.read(w, s)["firings"], due)), sc.WAIT)
    note(w, unapproved=unapproved, still=still, done=bool(done), third=third)


@then('no job is admitted at the first two due times')
def none_admitted(context):
    w = context.world
    admitted = [f for f in noted(w, "unapproved") if f and f.get("job")]
    assert not admitted, f"a job was admitted while the approval was withdrawn: {admitted}"


@then('the job that was running completes')
def running_completes(context):
    w = context.world
    job = noted(w, "running")
    assert noted(w, "still"), f"the job {job} had ended while the approval was withdrawn, before it was let go"
    assert noted(w, "done"), (f"the job {job} did not reach its outcome within {sc.LONG:.0f} s of being let go: "
                              f"{sc.info(w, job).get('state')!r}")
    state = sc.info(w, job)
    assert "cancelled" not in (state.get("state"), state.get("outcome")), f"the job {job} was cancelled: {state}"


@then('a job is admitted at the third due time')
def third_admitted(context):
    w = context.world
    f = noted(w, "third")
    assert f and f.get("job"), (f"no job was admitted at the due time after the new approval: "
                                f"{sc.read(w, noted(w, 'schedule'))['firings'][-3:]}")
