# SPDX-License-Identifier: Apache-2.0
"""An image's GPU, proven on the host (BEHAVIOUR-SPECS.md, 7.6; ARCHITECTURE.md, "drome's API, from
area 7.6"): an image names its GPU backend and its probe, drome shows each GPU's driver and device,
the first use of a pair probes it once, a pair that failed is refused naming both, a changed image
or driver is probed again, the owner alone clears a result, and academia's image names its own.

How the scenarios are set up is support/gpu_probes.py's docstring.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import answerers  # noqa: E402
from support import gpu_probes as gp  # noqa: E402
from support import projects as pj  # noqa: E402
from support import schedules as sch  # noqa: E402
from support import types  # noqa: E402,F401
from support.world import UNIT_WAIT  # noqa: E402

MEMBER = "member-1"


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- the Background


@given('drome runs units on the host "{host:Name}", which has {n:d} GPU of kind "{kind:Name}", driver '
       '"{driver}", kernel "{kernel}", vendor "{vendor}" and device "{device}"')
def host_with_facts(context, host, n, kind, driver, kernel, vendor, device):
    gp.background(context.world, host, n, kind,
                  {"driver": driver, "kernel": kernel, "vendor": vendor, "device": device})


# --- nodes given a GPU


@given('"{node:Name}" is a program node given {n:d} GPU, running the image "{image:Name}"')
def node_running(context, node, n, image):
    the("node", node, gp.NODE)
    the("GPUs", n, 1)
    gp.first_job(context.world, image)


@given('"{node:Name}" is a program node given {n:d} GPU, running an image whose "{label}" label is '
       '"{value}"')
def node_running_label(context, node, n, label, value):
    the("node", node, gp.NODE)
    the("GPUs", n, 1)
    the("label", (label, value), (gp.LABEL_PROBE, "not json"))
    gp.first_job(context.world, "not json")


@given('"{a:Name}" and "{b:Name}" each have a program node given {n:d} GPU, running the image '
       '"{image:Name}"')
def jobs_running(context, a, b, n, image):
    the("jobs", (a, b), (gp.JOB, "j2"))
    the("GPUs", n, 1)
    w = context.world
    gp.first_job(w, image)
    gp.state(w)["second_job"] = (b, image)


# --- running them


# "The job runs" is steps/jobs.py's: the job admitted and every node of it ended.


@when('"{a:Name}" runs, and then "{b:Name}" runs')
def runs_then(context, a, b):
    w = context.world
    second = gp.state(w).get("second_job")
    the("jobs", (a, b), (gp.JOB, (second or ("j2",))[0]))
    gp.run_first(w)
    gp.run_other(w, b, second[1])


@when('the job runs, and then a second job with the same node is submitted')
def runs_then_second(context):
    w = context.world
    gp.run_first(w)
    gp.submit_other(w, "j2", gp.state(w)["first_image"])


# --- BS-565, BS-566: an image with no probe, and a probe label that is not a command


@then('the attempt of "{node:Name}" starts, and no probe is recorded')
def starts_no_probe(context, node):
    w = context.world
    the("node", node, gp.NODE)
    gp.wait_started(w, w.job_name)
    records = gp.probe_records(w, w.job_name)
    found = gp.probes(w)
    assert not found and not records, (
        f"a probe was recorded for an image with no probe: gpu_probes() lists {found}, and the log of "
        f"{w.job_name} holds {[r['body'] for r in records]}")


@then('the pair of that image and "{kind:Name}" is recorded "{result:Name}", the reason naming '
      '"{label}"')
def pair_recorded_naming(context, kind, result, label):
    w = context.world
    _, digest = gp.image(w, gp.state(w)["first_image"])
    facts = gp.facts_of(w, kind)
    found = gp.probes(w)
    got = gp.of_pair(found, digest, facts)
    assert got, f"gpu_probes() lists no pair of {digest} and {facts}: it lists {found}"
    problems = gp.probe_problems(got[0], digest, facts, result)
    if label not in gp.reason_text(got[0]):
        problems.append(f"its reason, {got[0].get('reason')!r}, does not name {label}")
    no_problems(f"the pair of that image and {kind} is {got[0]}", problems)


@then('the attempt of "{node:Name}" never starts')
def never_starts(context, node):
    w = context.world
    the("node", node, gp.NODE)
    no_problems(f"{node} of {w.job_name} started", gp.never_started(w, w.job_name))


# --- BS-567: the hosts show each GPU's facts


@given('drome also declares a stand-in GPU of kind "{kind:Name}" that no seam names')
def also_g2(context, kind):
    the("second GPU", kind, gp.KIND2)
    gp.also_g2(context.world)


@when('"{user:Name}" reads the hosts')
def reads_hosts(context, user):
    the("reader", user, pj.OWNER)
    gp.state(context.world)["hosts"] = gp.hosts(context.world)


def hosts_read(w):
    got = gp.state(w).get("hosts")
    if got is None:
        raise AssertionError("the hosts were not read before this step")
    return got


@then('"{kind:Name}" shows driver "{driver}", kernel "{kernel}", vendor "{vendor}" and device "{device}"')
def shows_facts(context, kind, driver, kernel, vendor, device):
    gpu = gp.gpu_of(hosts_read(context.world), kind)
    want = {"driver": driver, "kernel": kernel, "vendor": vendor, "device": device}
    no_problems(f"{kind} shows {gpu}", gp.facts_problems(gpu, want))


@then('"{kind:Name}" shows a null driver, kernel, vendor and device')
def shows_nulls(context, kind):
    gpu = gp.gpu_of(hosts_read(context.world), kind)
    no_problems(f"{kind} shows {gpu}", gp.facts_problems(gpu, dict.fromkeys(gp.FACT_KEYS)))


# --- BS-568: a pair is probed once, before its first attempt


@then('one probe is recorded, "{result:Name}", naming the digest of "{image:Name}", the backend '
      '"{backend}", the user-space "{userspace}" and the facts of "{kind:Name}"')
def one_probe(context, result, image, backend, userspace, kind):
    w = context.world
    _, digest = gp.image(w, image)
    found = gp.probes(w)
    assert len(found) == 1, f"gpu_probes() lists {len(found)} results, not one: {found}"
    no_problems(f"the probe is {found[0]}",
                gp.probe_problems(found[0], digest, gp.facts_of(w, kind), result, backend, userspace))


@then('the probe is recorded before the attempt of "{job:Name}" starts')
def probe_before(context, job):
    w = context.world
    the("job", job, w.job_name)
    a = gp.first_attempt(w, job)
    reports = gp.wait_started(w, job)
    lg = gp.log_of(w, job)
    probes = lg.kind("gpu-probe", attempt=a)
    found = gp.probes(w)
    assert probes, (f"the log of {job} holds no gpu-probe record of {a}: it holds "
                    f"{[r['kind'] for r in lg.records]}; gpu_probes() lists {found}")
    ids = {p.get("probe") for p in found}
    assert probes[0]["body"].get("probe") in ids, (
        f"the gpu-probe record of {job}, {probes[0]['body']}, names no probe gpu_probes() lists: {found}")
    calls = [r for r in lg.records if r.get("kind") == "intent" and r["body"].get("attempt") == a]
    assert calls and probes[0]["seq"] < calls[0]["seq"], (
        f"the gpu-probe record of {a} is record {probes[0]['seq']}; its program's first call, made "
        f"once it had started ({len(reports)} reports), is record {calls[0]['seq'] if calls else None}")


@then('the attempt of "{job:Name}" starts with no probe')
def starts_without_probe(context, job):
    w = context.world
    gp.wait_started(w, job)
    records = gp.probe_records(w, job)
    found = gp.probes(w)
    assert not records and len(found) == 1, (
        f"{job} was probed again: its log holds {[r['body'] for r in records]}, and gpu_probes() lists "
        f"{len(found)} results, {found}")


# --- BS-569: a pair that failed is refused, naming both


def refused_names(w, kind):
    ref, digest = gp.image(w, gp.state(w)["first_image"])
    facts = gp.facts_of(w, kind)
    return ref, digest, facts


@then('the attempt of "{node:Name}" ends with class "{cls:Name}", the reason naming the image, '
      '"{driver}", "{kernel}" and "{device}"')
def ends_naming(context, node, cls, driver, kernel, device):
    ends_naming_limit(context, node, cls, driver, kernel, device, None)


@then('the attempt of "{node:Name}" ends with class "{cls:Name}", the reason naming the image, '
      '"{driver}", "{kernel}" and "{device}", and the time limit of {s:d} s')
def ends_naming_with_limit(context, node, cls, driver, kernel, device, s):
    the("probe time limit", s, gp.PROBE_SECONDS)
    ends_naming_limit(context, node, cls, driver, kernel, device, s)


def ends_naming_limit(context, node, cls, driver, kernel, device, seconds):
    w = context.world
    the("node", node, gp.NODE)
    a = gp.first_attempt(w, w.job_name)
    ended = gp.ended_records(w, w.job_name, a)
    assert ended, f"the attempt {a} of {node} has not ended: {gp.node_state(w, w.job_name)!r}"
    body = ended[-1]["body"]
    ref, digest = gp.image(w, gp.state(w)["first_image"])
    reason = gp.ended_reason(w, ended[-1])
    text = gp.reason_text({"reason": reason})
    problems = [] if body.get("class") == cls else [f"its class is {body.get('class')!r}, not {cls}"]
    tokens = [driver, kernel, device] + ([f"{seconds} s"] if seconds is not None else [])
    missing = gp.missing_names(text, ref, digest, tokens)
    if missing:
        problems.append(f"its reason, {reason!r}, does not name {missing}")
    no_problems(f"the attempt {a} ended {body}", problems)


@then('no unit of that attempt was ever created')
def no_unit_created(context):
    w = context.world
    a = gp.first_attempt(w, w.job_name)
    listed, held = gp.attempt_units(w, w.job_name, a)
    assert not listed and not held, (f"the attempt {a} had units of its own: units() lists {listed}, "
                                     f"containerd holds {held}")


@then('the second job is rejected "{code:Name}", naming the same, before any attempt')
def second_rejected(context, code):
    w = context.world
    answer = gp.state(w).get("answers", {}).get("j2")
    if answer is None:
        raise AssertionError("no second job was submitted before this step")
    ref, digest, facts = refused_names(w, gp.KIND)
    pj.refused_with(answer, "the second job", code)
    text = pj.reasons_text(answer)
    missing = gp.missing_names(text, ref, digest, [facts["driver"], facts["kernel"], facts["vendor"],
                                                   facts["device"]])
    assert not missing, f"drome refused the second job with {answer.get('reasons')!r}, not naming {missing}"
    assert not answer.get("job"), f"the refused second job was given the id {answer.get('job')}"
    found = gp.probes(w)
    assert len(found) == 1, f"gpu_probes() lists {len(found)} results after the refusal, not one: {found}"


# --- BS-570: a changed image or driver is probed again


@given('the pair of "{image:Name}" and "{kind:Name}" is recorded "{result:Name}"')
def pair_recorded(context, image, kind, result):
    w = context.world
    if kind != gp.KIND2 or not gp.state(w).get("second"):   # area 7.7's BS-591 records one on g2
        the("GPU", kind, gp.KIND)
    the("result of a probe of " + image, result, "passed" if image == "probe-ok" else "failed")
    if image == "probe-bad":
        gp.own_image(w, image)   # BS-570 rebuilds it under its name
    gp.record_pair(w, image, result, kind)


@when('"{image:Name}" is rebuilt, under the same name, with a probe that exits {n:d}')
def rebuilt(context, image, n):
    w = context.world
    the("image", image, gp.the_pair(w)["image"])
    gp.rebuild(w, image, ["/bin/sh", "-c", f"exit {n}"])


@when('drome is restarted with the kernel of "{kind:Name}" as "{kernel}"')
def restarted_kernel(context, kind, kernel):
    the("GPU", kind, gp.KIND)
    gp.restart_with_kernel(context.world, kernel)


@when('a job running "{image:Name}" on "{kind:Name}" is submitted')
def job_submitted(context, image, kind):
    w = context.world
    the("GPU", kind, gp.KIND)
    gp.state(w)["submitted"] = ("j1", image, gp.submit_other(w, "j1", image))


def submitted(w):
    got = gp.state(w).get("submitted")
    if not got:
        raise AssertionError("no job was submitted before this step")
    return got


@then('the job is admitted, a new probe is recorded "{result:Name}" for the new pair, and its attempt '
      'starts')
def admitted_new_probe(context, result):
    w = context.world
    job, image, answer = submitted(w)
    assert answer.get("outcome") == "admitted" and answer.get("job"), (
        f"drome answered {job} {answer.get('outcome')!r}, with the reasons {answer.get('reasons')!r}; "
        "the scenario expects it admitted")
    _, digest = gp.image(w, image)
    facts = gp.facts_of(w)
    old = gp.the_pair(w)
    if (digest, facts) == (old["digest"], old["facts"]):
        raise AssertionError("the pair did not change: the same image and the same facts")
    got = w.wait_for(f"a probe of the new pair of {digest} and {facts}",
                     lambda: gp.of_pair(gp.probes(w), digest, facts), gp.WAIT)
    no_problems(f"the new pair's probe is {got[0]}", gp.probe_problems(got[0], digest, facts, result))
    gp.wait_started(w, job)


@then('the probes still list the old pair as "{result:Name}"')
def old_pair_listed(context, result):
    w = context.world
    old = gp.the_pair(w)
    found = gp.probes(w)
    got = gp.of_pair(found, old["digest"], old["facts"])
    assert got and got[0].get("result") == result, (
        f"gpu_probes() lists the old pair of {old['digest']} and {old['facts']} as "
        f"{[p.get('result') for p in got]}, not {result}: it lists {found}")


# --- BS-571: only the owner clears a probe's result


@when('"{member:Name}" clears it, and then "{owner:Name}" clears it')
def clears(context, member, owner):
    w = context.world
    the("callers", (member, owner), (MEMBER, pj.OWNER))
    s = gp.state(w)
    pair = gp.the_pair(w)
    if not pair.get("probe"):
        raise AssertionError(f"the pair's result has no id to clear: {gp.probes(w)}")
    w.member(answerers.PERSON_1, ["Job"], ["*"])
    s["member_cleared"] = sch.call_as(w, answerers.PERSON_1, "clear_gpu_probe", pair["probe"])
    s["after_member"] = gp.probes(w)
    s["owner_cleared"] = sch.call_as(w, pj.OWNER, "clear_gpu_probe", pair["probe"])
    s["after_owner"] = gp.probes(w)


@then("the member's clearing is refused, and the result stood until the owner's")
def member_refused(context):
    w = context.world
    s = gp.state(w)
    if "member_cleared" not in s:
        raise AssertionError("no clearing was asked before this step")
    pair = gp.the_pair(w)
    problems = []
    if not sch.refusal_names(s["member_cleared"], "not-the-owner"):
        problems.append(f"the member's clearing was answered {s['member_cleared']}, not refused "
                        "not-the-owner")
    stood = [p for p in s["after_member"] if p.get("probe") == pair["probe"]]
    if not stood or stood[0].get("result") != pair["result"]:
        problems.append(f"after the member's clearing gpu_probes() lists {s['after_member']}, not the "
                        f"pair {pair['probe']} {pair['result']}")
    if "ok" not in s["owner_cleared"]:
        problems.append(f"the owner's clearing was answered {s['owner_cleared']}")
    gone = [p for p in s["after_owner"] if p.get("probe") == pair["probe"]]
    if gone:
        problems.append(f"after the owner's clearing gpu_probes() still lists {gone}")
    no_problems("the clearing", problems)


@then('a job running "{image:Name}" on "{kind:Name}" is then admitted and probed again')
def admitted_probed_again(context, image, kind):
    w = context.world
    the("GPU", kind, gp.KIND)
    pair = gp.the_pair(w)
    the("image", image, pair["image"])
    answer = gp.submit_other(w, "j1", image)
    assert answer.get("outcome") == "admitted" and answer.get("job"), (
        f"drome answered the job running {image} {answer.get('outcome')!r}, with the reasons "
        f"{answer.get('reasons')!r}; the scenario expects it admitted once the result is cleared")
    got = w.wait_for(f"a new probe of the pair of {image} and {kind}",
                     lambda: [p for p in gp.of_pair(gp.probes(w), pair["digest"], pair["facts"])
                              if p.get("probe") != pair["probe"]], gp.WAIT)
    no_problems(f"the new probe is {got[0]}", gp.probe_problems(got[0], pair["digest"], pair["facts"],
                                                                got[0].get("result")))
    records = w.wait_for(f"the gpu-probe record of j1", lambda: gp.probe_records(w, "j1"), UNIT_WAIT)
    assert records[0]["body"].get("probe") == got[0].get("probe"), (
        f"the gpu-probe record of j1, {records[0]['body']}, names another probe than {got[0].get('probe')}")
