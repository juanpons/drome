# SPDX-License-Identifier: Apache-2.0
"""Policy layers (BEHAVIOUR-SPECS.md, 5.2; ARCHITECTURE.md, "drome's API, from area 5.2"): the base
policy bounds the owner's, a change to a policy is atomic and recorded, and a policy says how its
changes reach a job that runs.

- **"owner"** is the tests' own user, whose policies these are (World.me).
- **A job that holds an attempt** is j1 of support/policies.py: its node polls a gate, so that a
  policy is changed under a running attempt, and fails once let go, so that a new attempt starts.
  What an attempt records is read from the job log, `attempt-started`'s identity and each call's.
- **A policy that relaxes the base policy** is one `baseRules` field set looser (BS-180); drome's
  reason names the field and the rule it breaks.
- **What leaves drome** (BS-179): drome is started under the capture of doubles/connect_log.c and
  with the registry double named as a registry to speak to; "an hour" is DROME_IDLE_SECONDS.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import policies, programs, types  # noqa: E402,F401

OWNER = "owner"


def owner(user):
    if user != OWNER:
        raise AssertionError(f"{user} is not the owner: the owner is the tests' own user")


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


# --- BS-179: nothing leaves drome but a job's recorded calls (FS-252)


@given("every outbound connection from drome's host is captured")
def captured(context):
    policies.capture(context.world)


@given('the image of the program node of "{job:Name}" is not present on the host')
def image_not_present(context, job):
    """The program node's image is the registry double's: a name no containerd has, which drome
    must pull before its unit can start."""
    policies.fetching_job(context.world, job)


@given('every attempt of "{job:Name}" runs at "{level:Name}" isolation')
def runs_at(context, job, level):
    w = context.world
    of_job(w, job)
    w.policy_of(job)["isolation"] = level
    w.layers["isolation"] = level


@when('drome runs idle for an hour and then runs "{job:Name}" to completion')
def idle_then_run(context, job):
    w = context.world
    of_job(w, job)
    policies.run_after_idle(w)
    state = w.node_state()
    assert state == "success", f"{job} was not run to completion: its node is {state}"


@then('every captured connection is a call recorded in the log of "{job:Name}"')
def connections_are_calls(context, job):
    w = context.world
    of_job(w, job)
    log = w.log()
    level = w.layers.get("isolation")
    if level:
        wrong = [a["attempt"] for a in log.attempts_of(w.node_name) if a.get("isolation") != level]
        assert not wrong, f"the attempts {wrong} did not run at {level} isolation"
    cap = w.layers["capture"]
    known = policies.endpoints(w)
    made = [e for e in cap.entries() if e.get("host") and f"{e['host']}:{e['port']}" in known]
    assert made, ("the capture saw no connection to any double of the scenario, though drome "
                  "called some: it does not see drome's connections, so what it did not see "
                  f"proves nothing; it saw {cap.entries()[:5]}")
    channel = w.doubles.get(w.channel)
    assert channel is None or channel.count(), (
        "no notification reached the channel, so the question never reached a person")
    found = policies.unexplained(w, log)
    assert not found, "connections that are no recorded call:\n  " + "\n  ".join(found)


@then('the log of "{job:Name}" records the image fetch with the digest fetched')
def records_the_fetch(context, job):
    w = context.world
    of_job(w, job)
    reg = w.layers["registry"]
    log = w.log()
    fetches = log.kind("image-fetch")
    assert fetches, "the log of the job records no image fetch, though its image was in no containerd"
    attempts = {a["attempt"] for a in log.attempts_of(w.node_name)}
    for r in fetches:
        b = r["body"]
        assert b.get("attempt") in attempts, f"an image-fetch record names {b.get('attempt')}, no attempt of {job}"
        assert b.get("image") == reg.ref, f"it records the image {b.get('image')!r}, not {reg.ref}"
        assert b.get("host") == reg.host, f"it records the registry {b.get('host')!r}, not {reg.host}"
        assert b.get("digest") == reg.digest, (
            f"it records the digest {b.get('digest')!r}; the registry served {reg.digest}")
    served = reg.control("served")["manifests"]
    assert reg.digest in served, "the registry never served the image's manifest, so nothing was fetched"


# --- BS-180: the base policy cannot be relaxed (FS-253)


def submits(w, relax):
    manifest, field, rule = policies.relaxing(w, relax)
    w.layers["relax"] = {"name": manifest["metadata"]["name"], "field": field, "rule": rule}
    w.submit([manifest])


@when('"{user:Name}" submits a policy that would make unlabelled artifacts public')
def relax_unlabelled(context, user):
    owner(user)
    submits(context.world, "make unlabelled artifacts public")


@when('"{user:Name}" submits a policy that would remove the reserved risk class "{cls:Name}"')
def relax_reserved(context, user, cls):
    owner(user)
    if cls != "delete":
        raise AssertionError(f"the tests know no policy that removes the class {cls}")
    submits(context.world, f'remove the reserved risk class "{cls}"')


@when('"{user:Name}" submits a policy that would allow an outbound connection outside any task')
def relax_egress(context, user):
    owner(user)
    submits(context.world, "allow an outbound connection outside any task")


@then('the policy is rejected, naming the base rule it breaks')
def rejected_naming_the_rule(context):
    w = context.world
    got = w.layers["relax"]
    o = (w.answer or [{}])[-1]
    assert o.get("outcome") == "refused", (
        f"drome answered the policy {o.get('outcome')!r}, not refused: {o.get('reasons')!r}")
    text = " ".join(map(str, o.get("reasons") or []))
    assert got["field"] in text, (f"the reasons {o.get('reasons')!r} do not name the field "
                                  f"{got['field']}")
    assert got["rule"] in text, (f"the reasons {o.get('reasons')!r} do not name the base rule it "
                                 f"breaks, {got['rule']}")
    assert "base policy" in text, (f"the reasons {o.get('reasons')!r} do not say the rule is the "
                                   "base policy's")
    assert policies.unregistered(w, got["name"]), (
        f"drome refused the policy and yet has registered {got['name']}")


# --- BS-181: a policy change is atomic, recorded, and does not touch a running attempt


@given('attempts of "{job:Name}" start continuously, and one of them is running')
def attempts_start_continuously(context, job):
    w = context.world
    policies.holding_job(w, job, churning=True)
    policies.run_until_holding(w)
    w.wait_for(f"{policies.CHURN} starting its attempts",
               lambda: len(w.attempts_started(policies.CHURN)) >= 2)


@when('"{user:Name}" changes three limits of the policy of "{job:Name}" at once')
def changes_three_limits(context, user, job):
    owner(user)
    w = context.world
    of_job(w, job)
    before = {"churn": len(w.attempts_started(policies.CHURN)),
              "polls": len(policies.polls(w, policies.FIRST))}
    w.layers["before"] = before
    policies.change_limits(w, list(policies.LIMITS))
    w.wait_for("attempts starting under the change",
               lambda: len(w.attempts_started(policies.CHURN)) >= before["churn"] + 2)
    w.wait_for("the running attempt calling on",
               lambda: len(policies.polls(w, policies.FIRST)) >= before["polls"] + 2)


def attempt_versions(w):
    """{attempt: (owner version, project version)} for every attempt of the job."""
    log = w.log()
    return log, {r["body"]["attempt"]: policies.versions_of(log, r["body"]["attempt"])
                 for r in log.kind("attempt-started")}


@then('every attempt records either the old policy version or the new, never a mix')
def old_or_new(context):
    w = context.world
    log, got = attempt_versions(w)
    name = policies.owner_name(w)
    old, new = f"{name}@1", f"{name}@2"
    bad = {a: v for a, v in got.items() if v[0] not in (old, new)}
    assert not bad, f"attempts record a version that is neither {old} nor {new}: {bad}"
    assert any(v[0] == new for v in got.values()), (
        f"no attempt started after the change recorded {new}: {sorted(set(v[0] for v in got.values()))}")
    assert any(v[0] == old for v in got.values()), f"no attempt recorded {old}"
    record = policies.policy_record(w, name)
    versions = record["versions"]
    assert [str(v.get("version")) for v in versions] == ["1", "2"], (
        f"the record of {name} lists the versions {[v.get('version') for v in versions]}, not "
        "the two the scenario registered, oldest first")
    assert versions[0].get("digest") != versions[1].get("digest"), (
        "the two versions of the policy have the same digest, though three limits changed")


@then('the log names "{user:Name}" as the change\'s author')
def names_the_author(context, user):
    owner(user)
    w = context.world
    record = policies.policy_record(w, policies.owner_name(w))
    me = w.me()
    wrong = [(v.get("version"), v.get("by")) for v in record["versions"] if v.get("by") != me]
    assert not wrong, (f"the policy's record names {wrong} as authors of its versions; the owner, "
                       f"{me}, wrote each")


@then("the running attempt's calls all record the version it started under")
def running_attempt_keeps_its_version(context):
    w = context.world
    log = w.log()
    attempt = log.attempts_of(policies.FIRST)[0]["attempt"]
    old = f"{policies.owner_name(w)}@1"
    calls = [i for i in log.intents(node=policies.FIRST, target=programs.GATE)]
    assert len(calls) > w.layers["before"]["polls"], (
        "the running attempt made no call after the change")
    got = {(i["body"].get("identity") or {}).get("policyVersion") for i in calls}
    assert got == {old}, f"the calls of the running attempt {attempt} record {sorted(map(str, got))}, not {old}"
    assert policies.versions_of(log, attempt)[0] == old


# --- BS-274, BS-182: how a policy's changes reach a running job (FS-256, FS-257)


@given('the owner policy of "{job:Name}" declares follow and its project policy declares pinned')
def layers_follow_and_pinned(context, job):
    w = context.world
    policies.holding_job(w, job)
    w.policy["mode"] = "follow"
    key, first, _ = policies.PROJECT_LIMIT
    policies.set_project(w, {"mode": "pinned", key: first})


def declares_mode(w, job, mode):
    policies.holding_job(w, job)
    if mode is None:
        w.policy.pop("mode", None)
    else:
        w.policy["mode"] = mode


@given('the policy of "{job:Name}" declares follow')
def declares_follow(context, job):
    declares_mode(context.world, job, "follow")


@given('the policy of "{job:Name}" declares pinned')
def declares_pinned(context, job):
    declares_mode(context.world, job, "pinned")


@given('the policy of "{job:Name}" declares no mode at all')
def declares_no_mode(context, job):
    declares_mode(context.world, job, None)


def changed_under_a_running_job(w, project):
    log = policies.run_until_holding(w)
    w.layers["admitted"] = policies.admitted_versions(log)
    policies.change_limits(w, ["loopThreshold"])
    if project:
        key, _, second = policies.PROJECT_LIMIT
        policies.change_project(w, key, second)


@given('"{user:Name}" changes both while "{job:Name}" runs')
def changes_both(context, user, job):
    owner(user)
    w = context.world
    of_job(w, job)
    changed_under_a_running_job(w, project=True)


@given('"{user:Name}" changes the policy while "{job:Name}" runs')
def changes_the_policy(context, user, job):
    owner(user)
    w = context.world
    of_job(w, job)
    changed_under_a_running_job(w, project=False)


@when('a new attempt of "{job:Name}" starts')
def new_attempt_starts(context, job):
    w = context.world
    of_job(w, job)
    policies.let_go(w, policies.FIRST)
    w.layers["attempt"] = policies.new_attempt(w)
    w.settle()


def recorded(w):
    log = w.log()
    return log, policies.versions_of(log, w.layers["attempt"])


@then('that attempt records the new owner policy version')
def records_new_owner_version(context):
    w = context.world
    log, (owner_v, _) = recorded(w)
    assert w.policy_version == 2, "the scenario did not register a second version of the owner's policy"
    assert owner_v == policies.owner_version(w), (
        f"the attempt records the owner policy {owner_v}, not the new one, {policies.owner_version(w)}")


@then('it records the project policy version "{job:Name}" was admitted under')
def records_admitted_project_version(context, job):
    w = context.world
    of_job(w, job)
    log, (_, project_v) = recorded(w)
    admitted = w.layers["admitted"]["project"]
    assert admitted and admitted == f"{policies.project_name(w)}@1", (
        f"the job was admitted under the project policy {admitted!r}, not version 1 of "
        f"{policies.project_name(w)}")
    assert policies.project_version(w) != admitted, "the project's policy was not changed"
    assert project_v == admitted, (
        f"the attempt records the project policy {project_v!r}; the job was admitted under "
        f"{admitted}, and the pinned layer keeps it")


@then('that attempt records the new policy version')
def records_new_version(context):
    w = context.world
    log, (owner_v, project_v) = recorded(w)
    assert w.policy_version == 2, "the scenario did not register a second version of the policy"
    assert owner_v == policies.owner_version(w), (
        f"the attempt records {owner_v}, not the new version, {policies.owner_version(w)}")
    assert project_v is None, f"the attempt records the project policy {project_v!r}, and the job has no project layer"


@then('that attempt records the admitted policy version')
def records_admitted_version(context):
    w = context.world
    log, (owner_v, project_v) = recorded(w)
    admitted = w.layers["admitted"]["job"]   # the job's own policy (policies.admitted_versions)
    assert w.policy_version == 2, "the scenario did not register a second version of the policy"
    assert admitted == f"{policies.owner_name(w)}@1", f"the job was admitted under {admitted!r}, not version 1"
    assert owner_v == admitted, (
        f"the attempt records {owner_v}; the job was admitted under {admitted}, which a pinned "
        "policy keeps")
    assert project_v is None, f"the attempt records the project policy {project_v!r}, and the job has no project layer"
