# SPDX-License-Identifier: Apache-2.0
"""Projects (BEHAVIOUR-SPECS.md, 6.1; ARCHITECTURE.md, "drome's API, from area 6.1"): every object
belongs to one project, names are unique within it, `shared` is read by all and written by the
owner alone, a project's members declare only what it lets them, its policy may only tighten the
owner's, its budget caps its jobs together, its secrets stay in it, and its detail logs stay on its
host.

`pa` and `pb` are projects the steps declare as the owner when a scenario first needs them
(support/projects.py). `owner` is the tests' own user, `sa` and `person-1` users on drome-ci.

- **A step that needs Projects fails as not implemented** until drome's build lists area 6.1.
- **A refusal** is read as the object's own answer: `outcome` "refused" with its reasons, the rule
  named in them as ARCHITECTURE.md gives it: `shared-read-only`, `kind-not-permitted`,
  `not-a-member`, `project-budget`, `no-credential`.
- **Spend** is a test model's price per response (support/budget.py); **a period turns** when the
  test clock is moved on by its length, as the clock's seam does (support/clock.py).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import budget as bd  # noqa: E402
from support import clock, programs, types  # noqa: E402,F401
from support import projects as pj  # noqa: E402
from support.records import written  # noqa: E402

NAMES = ("pa", "pb")


def of(w, project):
    if project not in NAMES:
        raise AssertionError(f"the scenario has no project {project}: {', '.join(NAMES)}")


def admitted(answer, what):
    assert answer.get("outcome") in ("registered", "admitted"), (
        f"drome answered {what} {answer.get('outcome')!r}, with the reasons {answer.get('reasons')!r}; "
        "the scenario expects it admitted")


# --- BS-216: names are unique within a project, not across projects


@when('"{user:Name}" declares a tool "{t1:Name}" in "{a:Name}", a tool "{t2:Name}" in "{b:Name}", '
      'and a second tool "{t3:Name}" in "{c:Name}"')
def declares_three(context, user, t1, a, t2, b, t3, c):
    """The same name and version in three declarations: the first two in two projects, the third
    again in the first (FS-297). The third is the same version again, as a declaration of a version
    a project already holds."""
    w = context.world
    pj.require(w)
    if t2 != t1 or t3 != t1 or c != a:
        raise AssertionError("the step declares one tool name three times, the third in the first project")
    for project in (a, b):
        of(w, project)
        pj.set_project(w, project, as_owner_only=True)
    got = [pj.apply_as(w, user, [pj.tool(w, t1, project, declared=True)])[0] for project in (a, b, c)]
    w.proj["tools"] = {"first": got[0], "second": got[1], "third": got[2], "name": t1}


@then('the first two are admitted as distinct objects')
def first_two_admitted(context):
    """Both are registered, each as the first version of its own: had they been one object, the
    second would have been a second version, or refused."""
    w = context.world
    t = w.proj["tools"]
    for which in ("first", "second"):
        admitted(t[which], f"the {which} declaration of {t['name']}")
        assert t[which].get("outcome") == "registered" and t[which].get("version") == 1, (
            f"drome answered the {which} declaration of {t['name']} {t[which].get('outcome')!r} as "
            f"version {t[which].get('version')!r}; the scenario expects version 1 of an object "
            "of its own")


@then('the third is rejected')
def third_rejected(context):
    t = context.world.proj["tools"]
    pj.refused_with(t["third"], f"the second declaration of {t['name']} in the first project")


# --- BS-217: shared objects are read-only from inside a project


@given('the tool "{tool:Name}" belongs to "{project:Name}"')
def tool_belongs_to(context, tool, project):
    """The tool is the harness's own, which belongs to `shared` from this area: registered as every
    tool is, and found there."""
    w = context.world
    pj.require(w)
    if project != pj.SHARED:
        raise AssertionError(f"the step is about {pj.SHARED}, not {project}")
    w.add_tool(tool, "reads")


@when('a member of "{project:Name}" references it and then declares a new version of it')
def member_references_and_declares(context, project):
    w = context.world
    of(w, project)
    tool = "probe-reads"
    pj.set_project(w, project, [(pj.SA, ["Job", "Tool"], [tool])])
    job = pj.submit(w, pj.SA, "jref", project, pj.program_node(w, tools=[tool]))
    new = w.tool_manifest(tool)
    w.proj["shared"] = {"job": job, "manifest": new, "tool": tool,
                        "member": pj.apply_as(w, pj.SA, [new])[0]}


@then('the reference resolves')
def reference_resolves(context):
    """The member's job, which grants the shared tool by its bare name, is admitted, and its
    `admitted` record resolves the node's tool to an exact version."""
    w = context.world
    s = w.proj["shared"]
    admitted(s["job"], "the job of the member")
    assert s["job"].get("job"), f"drome admitted the job of the member and gave no id: {s['job']}"
    record = pj.log_of(w, "jref").kind("admitted")
    assert record, "the log of the job holds no admitted record"
    nodes = record[0]["body"].get("nodes") or []
    tools = [n.get("tools") for n in nodes if n.get("name") == pj.NODE]
    assert tools and s["tool"] in str(tools[0]), (
        f"the admitted record resolves the tools of {pj.NODE} to {tools!r}, which hold no {s['tool']}")


@then('the new version is rejected')
def new_version_rejected(context):
    s = context.world.proj["shared"]
    pj.refused_with(s["member"], f"the new version of {s['tool']} from a member of pa", "shared-read-only")


@then('a new version declared by "{user:Name}" is admitted')
def new_version_by_owner(context, user):
    w = context.world
    s = w.proj["shared"]
    got = pj.apply_as(w, user, [s["manifest"]])[0]
    admitted(got, f"the new version of {s['tool']} from {user}")
    assert got.get("version") == s["manifest"]["metadata"]["version"], (
        f"drome registered the version {got.get('version')!r} of {s['tool']}, not "
        f"{s['manifest']['metadata']['version']}")


# --- BS-218: a project's members declare only what it lets them


@given('"{project:Name}" admits "{user:Name}" as a member who may declare jobs only')
def admits_member_for_jobs(context, project, user):
    w = context.world
    of(w, project)
    if user != pj.SA:
        raise AssertionError(f"the step is about {pj.SA}, not {user}")
    got = pj.set_project(w, project, [(user, ["Job"], [])])
    admitted(got, f"the project {project}")


@when('"{user:Name}" declares a job and a tool in "{project:Name}", and a principal who is not a '
      'member declares a job in "{same:Name}"')
def declares_job_and_tool(context, user, project, same):
    """`sa` a job of a node that grants no tool, and a tool; `person-1`, in the group drome and a
    member of no project but the implicit default, a job in the project."""
    w = context.world
    if same != project:
        raise AssertionError("the step names two projects, and means one")
    of(w, project)
    s = w.proj["members"] = {}
    s["job"] = pj.submit(w, user, "jmember", project, pj.program_node(w))
    s["tool"] = pj.apply_as(w, user, [pj.tool(w, "t-member", project)])[0]
    s["outsider"] = pj.submit(w, pj.OUTSIDER, "joutside", project, pj.program_node(w))


@then('the job of "{user:Name}" is admitted')
def job_of_member_admitted(context, user):
    s = context.world.proj["members"]
    admitted(s["job"], f"the job of {user}")
    assert s["job"].get("job"), f"drome admitted the job of {user} and gave no id: {s['job']}"


@then('the tool of "{user:Name}" and the job of the non-member are rejected')
def tool_and_non_member_rejected(context, user):
    """The member's tool is of a kind its entry does not list, `kind-not-permitted`; the other
    declarer is no member, `not-a-member` (ARCHITECTURE.md, "drome's API, from area 6.1")."""
    s = context.world.proj["members"]
    pj.refused_with(s["tool"], f"the tool of {user}", "kind-not-permitted")
    pj.refused_with(s["outsider"], f"the job of {pj.OUTSIDER}", "not-a-member")


# --- BS-219: a project's policy may only tighten the owner's


@given('the owner\'s policy allows a width of at most {n:d}')
def owner_policy_allows(context, n):
    """The Policy `owner` of `shared` with that maximum width, applied by the owner: the owner's
    policy, in force with no restart (FS-961)."""
    w = context.world
    pj.owner_policy(w, {"maxWidth": n})
    w.proj["owner_width"] = n


@when('"{user:Name}" declares a policy for "{project:Name}" allowing a width of {n:d}')
def declares_project_policy(context, user, project, n):
    """The project exists first; then the Policy is declared into it, and then the project declares
    it as its own, the check being the project's (ARCHITECTURE.md, "A project's policy")."""
    w = context.world
    of(w, project)
    if user != pj.OWNER:
        raise AssertionError(f"the step is about {pj.OWNER}, not {user}")
    first = pj.set_project(w, project, as_owner_only=True)
    admitted(first, f"the project {project}")
    name = f"{project}-policy"
    spec = {"maxWidth": n}
    if w.channel:
        spec["notify"] = w.channel
    policy = pj.apply_as(w, user, [{"apiVersion": "drome/v0", "kind": "Policy",
                                    "metadata": {"name": name, "version": 1, "project": project},
                                    "spec": spec}])[0]
    declared = pj.set_project(w, project, as_owner_only=True, extra={"policy": name})
    w.proj["policy"] = {"project": project, "name": name, "width": n, "policy": policy,
                        "declared": declared}


@then('that policy is rejected')
def policy_rejected(context):
    """Refused, at its registration or at the project that declares it, as relaxing the owner's
    maximum width; and the project does not hold it."""
    w = context.world
    p = w.proj["policy"]
    answers = [a for a in (p["policy"], p["declared"]) if a and a.get("outcome") == "refused"]
    assert answers, (f"drome answered the policy {p['name']} {p['policy'].get('outcome')!r} and the "
                     f"project {p['project']} declaring it {p['declared'].get('outcome')!r}; the "
                     f"scenario expects one of them refused, for a width of {p['width']} against "
                     f"the owner's {w.proj['owner_width']}")
    pj.refused_with(answers[0], f"the policy {p['name']}", "maxWidth", "relax")
    held = pj.project_answer(w, p["project"])
    assert p["name"] not in str(held), (
        f"the project {p['project']} holds the policy {p['name']}, which relaxes the owner's: {held!r}")


# --- BS-220: a project's budget caps its jobs together, period by period

JOBS = ("ja1", "ja2", "ja3", "ja4")


def models(w):
    """One model for each job, priced the same, so that what a model received is what its job
    asked for."""
    for i, job in enumerate(JOBS, 1):
        pj.priced_model(w, f"mp{i}", pj.COST_USD, f"output of {job}")


def run_job(w, name, project):
    model = f"mp{JOBS.index(name) + 1}"
    return pj.submit(w, pj.OWNER, name, project, pj.agent_node(model), model=model)


@given('the spend of two jobs in "{project:Name}" has reached the project\'s cap for its period')
def spend_reached_cap(context, project):
    """A cap of 1 dollar for a period of an hour; two jobs, each one response of 60 cents."""
    w = context.world
    of(w, project)
    got = pj.set_project(w, project, as_owner_only=True,
                         extra={"budget": {"perPeriodUsd": pj.CAP_USD, "periodSeconds": pj.PERIOD_SECONDS}})
    admitted(got, f"the project {project}")
    models(w)
    for name in JOBS[:2]:
        admitted(run_job(w, name, project), f"the job {name}")
        pj.ended(w, name)
    spent = sum(bd.spend_at(pj.log_of(w, name)) for name in JOBS[:2])
    assert spent >= pj.CAP_USD - bd.EPS, (
        f"the two jobs cost {spent:.2f} US dollars, short of the project's cap of {pj.CAP_USD:.2f}")
    w.proj["project"] = project


@when('a third job in "{project:Name}" reaches its first call, and a fourth runs after the period turns')
def third_and_fourth(context, project):
    """The third is submitted with the cap reached; then the clock is moved on by the period's
    length, and the fourth is submitted."""
    w = context.world
    third = run_job(w, "ja3", project)
    if third.get("job"):
        pj.ended(w, "ja3")
    clock.advance(w, pj.PERIOD_SECONDS)
    fourth = run_job(w, "ja4", project)
    if fourth.get("job"):
        pj.ended(w, "ja4")


@then('the call of the third job is not made')
def third_call_not_made(context):
    """No request reached its model, and its log holds no call. Refused at admission, naming the
    project's budget and its period; or admitted, and stopped as by its own budget, recorded
    `abandoned` for the project's cap."""
    w = context.world
    third = pj.job_of(w, "ja3")
    got = w.invocations("mp3")
    assert not got, f"the model of the third job received {len(got)} requests"
    project = w.proj["project"]
    if not third["job"]:
        pj.refused_with(third["answer"], "the third job", "project-budget", project)
        return
    log = pj.log_of(w, "ja3")
    assert not log.kind("intent"), f"the log of the third job holds {len(log.kind('intent'))} calls"
    stopped = log.kind("abandoned")
    assert stopped, "drome admitted the third job and did not stop it: its log holds no abandoned record"
    body = stopped[0]["body"]
    assert (body.get("reason"), body.get("budget"), body.get("project")) == ("budget", "project", project), (
        f"the third job was abandoned for {body!r}, not for the budget of the project {project}")


@then('each job records the period it is charged to')
def each_job_records_period(context):
    """The first two the same period; the fourth, run after the period turned, the next, of the
    same length; the third, if it was admitted, the period of the first two."""
    w = context.world
    periods = {name: pj.period_of(w, name) for name in JOBS if pj.job_of(w, name)["job"]}
    for name in ("ja1", "ja2", "ja4"):
        assert name in periods, f"{name} was not admitted"
    for name, p in periods.items():
        assert pj.span(p) == pj.PERIOD_SECONDS, (
            f"{name} is charged to the period {p!r}, which is not {pj.PERIOD_SECONDS} seconds long")
    first = periods["ja1"]["index"]
    assert periods["ja2"]["index"] == first, (
        f"the first two jobs are charged to the periods {first} and {periods['ja2']['index']}")
    assert periods["ja4"]["index"] == first + 1, (
        f"the fourth job is charged to the period {periods['ja4']['index']}, not the one after {first}")
    if "ja3" in periods:
        assert periods["ja3"]["index"] == first, (
            f"the third job is charged to the period {periods['ja3']['index']}, not {first}")


@then('the fourth job runs')
def fourth_runs(context):
    w = context.world
    fourth = pj.job_of(w, "ja4")
    assert fourth["job"], (f"drome answered the fourth job {fourth['answer'].get('outcome')!r}, with "
                           f"the reasons {fourth['answer'].get('reasons')!r}")
    assert w.invocations("mp4"), "the model of the fourth job received no request: its call was not made"
    log = pj.log_of(w, "ja4")
    assert log.kind("settlement"), "the fourth job's log holds no settled call"


# --- BS-221: a project's secrets never leave it

MAIL, SECRET = "probe-mail", "mail-key"


@given('the tool "{tool:Name}" belongs to "{shared:Name}" and carries a credential of "{project:Name}"')
def tool_with_credential_of(context, tool, shared, project):
    """The tool is in `shared`, and names the secret `mail-key`; the Secret is declared into `pa`
    alone, by the owner, so that `pb` has none of that name."""
    w = context.world
    pj.require(w)
    if (tool, shared, project) != (MAIL, pj.SHARED, "pa"):
        raise AssertionError(f"the step is about {MAIL} of {pj.SHARED} and the credential of pa")
    for name in NAMES:
        pj.set_project(w, name, as_owner_only=True)
    value = pj.random_value()
    w.values[SECRET] = value
    pj.registered(w, pj.OWNER, pj.secret(w, SECRET, project, value))
    w.add_tool(tool, "reads", {"credential": SECRET})


@when('a node in "{a:Name}" calls "{tool:Name}", and then a node in "{b:Name}" calls it')
def nodes_call_in_turn(context, a, tool, b):
    w = context.world
    for project in (a, b):
        of(w, project)
        script = f"{programs.UNIT} call {tool} from={project} >/dev/null; {programs.done()}"
        name = f"jmail-{project}"
        admitted(pj.submit(w, pj.OWNER, name, project, pj.program_node(w, script, [tool])), name)
        pj.ended(w, name)


def received_from(w, tool, project):
    return [e for e in w.invocations(tool) if (e.get("arguments") or {}).get("from") == project]


@then('the call from "{project:Name}" carries the credential')
def call_carries_credential(context, project):
    w = context.world
    got = received_from(w, MAIL, project)
    assert got, f"{MAIL} received no call from {project}"
    for e in got:
        assert e.get("authorization") == f"Bearer {w.values[SECRET]}", (
            f"{MAIL} received the call from {project} with the Authorization "
            f"{str(e.get('authorization'))[:20]!r}..., not the credential of pa")


@then('the call from "{project:Name}" is refused')
def call_refused(context, project):
    """The job of the project made the call, and drome refused it, as `no-credential`, naming the
    project: its closing record, or its settlement, says so."""
    w = context.world
    log = pj.log_of(w, f"jmail-{project}")
    calls = log.intents(target=MAIL, target_kind="tool")
    assert calls, f"the log of the job in {project} holds no call to {MAIL}"
    call = calls[0]["body"].get("call")
    records = [r for r in log.records if r["kind"] in ("closing", "settlement") and r["body"].get("call") == call]
    assert records, f"the call to {MAIL} from {project} was neither closed nor settled"
    # A closing's reason is in its body, or from OQ-22 in what its `text` resolves to.
    text = str([[r["body"], written(w.api, r)] for r in records])
    assert any(r["body"].get("outcome") == "refused" for r in records) or "refused" in text, (
        f"the call to {MAIL} from {project} is recorded {text}, not refused")
    assert "no-credential" in text and project in text, (
        f"the refusal of the call from {project} is recorded {text}, which does not name no-credential "
        f"and {project}")


@then('"{tool:Name}" never received the credential for a call from "{project:Name}"')
def never_received_for(context, tool, project):
    w = context.world
    if not w.invocations(tool):
        raise AssertionError(f"{tool} received no invocation, so what it never received shows nothing")
    got = received_from(w, tool, project)
    assert not got, f"{tool} received {len(got)} invocations for a call from {project}"
    needles = pj.encodings(w.values[SECRET])
    for e in w.invocations(tool):
        if (e.get("arguments") or {}).get("from") == "pa":
            continue
        text = str({k: v for k, v in e.items() if k != "log"})
        assert not any(n in text for n in needles), (
            f"{tool} received the credential of pa at invocation {e['n']}, which is not for a call from pa")


# --- BS-222: a project's detail logs stay on its host

HOST = "h2"


@given('"{project:Name}" declares that its detail logs live on host "{host:Name}"')
def declares_detail_host(context, project, host):
    w = context.world
    of(w, project)
    got = pj.set_project(w, project, as_owner_only=True, extra={"storage": {"detailLogsHost": host}})
    admitted(got, f"the project {project}")
    w.proj["host"] = host


@when('a job in "{project:Name}" runs to completion')
def job_runs_to_completion(context, project):
    """A program node that makes one call to a reads tool, so that the job has a call whose
    detail is kept."""
    w = context.world
    of(w, project)
    if "probe-reads" not in w.classes:
        w.add_tool("probe-reads", "reads")
    script = f"{programs.UNIT} call probe-reads q=1 >/dev/null; {programs.done()}"
    admitted(pj.submit(w, pj.OWNER, "jdetail", project, pj.program_node(w, script, ["probe-reads"])),
             "the job")
    info = pj.ended(w, "jdetail")
    assert info.get("state") == "success" or info.get("outcome") == "success", (
        f"the node of the job ended {info!r}, not successfully")
    w.proj["detail"] = project


@then('every catalogue entry of its calls names "{host:Name}"')
def catalogue_names_host(context, host):
    w = context.world
    entries = pj.log_of(w, "jdetail").catalogue()
    assert entries, "the log of the job holds no catalogue entry: it made no call whose detail is kept"
    wrong = [(r["body"].get("call"), r["body"].get("host")) for r in entries if r["body"].get("host") != host]
    assert not wrong, f"catalogue entries name another host than {host}: {wrong}"


@then('no detail log of "{project:Name}" exists on any other host')
def no_detail_elsewhere(context, project):
    """The hosts that hold a detail log of the project are the one it declared, and no other."""
    w = context.world
    hosts = pj.hosts_of(w.api.detail_hosts(project))
    assert w.proj["host"] in hosts, f"no detail log of {project} is on {w.proj['host']}: {hosts}"
    others = sorted(h for h in hosts if h != w.proj["host"])
    assert not others, f"detail logs of {project} are on {others} as well as {w.proj['host']}: {hosts}"
