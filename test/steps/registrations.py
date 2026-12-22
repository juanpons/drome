# SPDX-License-Identifier: Apache-2.0
"""Objects a job produces (BEHAVIOUR-SPECS.md, 7.2; ARCHITECTURE.md, "drome's API, from area 7.2"): a
job proposes a new version of a Model or a Skill through a declared effect, the registration must beat
the current version on the owner's adoption cases before the owner is asked, only the owner adopts it,
and what is adopted says where it came from and carries the labels of what it was made from.

How the scenarios are set up is support/registrations.py's docstring.

- **A step that needs this area fails as not implemented** until drome's build lists area 7.2.
- **"registers an artifact"** runs j1, whose g1 registers the output of its producer s1, and waits until
  the registration's question is open or g1 has ended; "two artifacts in turn" registers s1's output and
  then s2's, the owner allowing each, and waits until g1 has ended.
- **"passes n"** is how many of the entry's cases the version's answers pass: tm answers by the Skill
  text its request carries, and the Check of case k passes an answer holding "case-kk;".
- **"addressed to owner alone"**: the question is the registration's, for a person, routed to a person
  alone and offered to nobody else; person-1, a member and the policy's approver, is refused 403
  `not-the-owner` when it answers, and the question stays open.
- **"the comparison"** of BS-285 is what drome did from j1's submission until the step reads it: every
  connection captured since is a call j1's log, read after the capture, records, tm's among them, and tm's requests are the
  comparison's attempts' recorded calls, each settled at tm's price.
- **BS-321**'s n1 is the one node of jt, a job of its own; its derivation row is area 5.3's step. "Of
  drome's own act tools" are drome_export, drome_append and drome_register, and every request tm
  received must define exactly the row's among them.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import answerers  # noqa: E402
from support import budget as bd  # noqa: E402
from support import datasets as ds  # noqa: E402
from support import exports as ex  # noqa: E402
from support import programs  # noqa: E402
from support import projects as pj  # noqa: E402
from support import registrations as rg  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import name_of  # noqa: E402

OWNER = pj.OWNER


def owner(user):
    if user != OWNER:
        raise AssertionError(f"{user} is not the owner: the owner is the tests' own user")


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


# --- the Background


@given('"{node:Name}" is an effect node of the job "{job:Name}", declared to register a new version of the '
       'Skill "{name:Name}"')
def registering_node(context, node, job, name):
    the("registering node", node, rg.REGISTERER)
    the("job", job, rg.JOB)
    the("Skill", name, rg.SKILL)
    rg.background(context.world)


@given('"{name:Name}" is at version {v:d}')
def skill_at_version(context, name, v):
    the("Skill", name, rg.SKILL)
    the("version of sk-br the Background declares", v, 1)
    rg.background(context.world)
    rg.declare_skill(context.world)


# --- BS-241: a registration is proposed by a declared effect, and adopted by the owner alone


@when('"{node:Name}" registers an artifact as "{name:Name}"')
def registers_an_artifact(context, node, name):
    w = context.world
    the("registering node", node, rg.REGISTERER)
    the("Skill", name, rg.SKILL)
    rg.candidate(w)
    rg.registers_skill(w, 1)


@then('the registration by "{node:Name}" raises a question addressed to "{user:Name}" alone')
def question_to_owner_alone(context, node, user):
    w = context.world
    the("registering node", node, rg.REGISTERER)
    owner(user)
    q = rg.the_question(w)
    qid = q["question"]
    job = rg.job_id(w)
    lg = rg.log(w)
    rec = rg.question_record(w, qid)
    names = rec.get("names") or {}
    problems = []
    if rec.get("node") != rg.REGISTERER:
        problems.append(f"it is {rec.get('node')!r}'s, not {rg.REGISTERER}'s")
    if rec.get("addressedTo") != "person":
        problems.append(f"it is addressed to {rec.get('addressedTo')!r}, not a person")
    if rec.get("raisedBy") != "registration":
        problems.append(f"it is raised by {rec.get('raisedBy')!r}, not the registration")
    if rec.get("route") != ["person"]:
        problems.append(f"its route is {rec.get('route')!r}, not a person alone")
    obj = names.get("object") or {}
    if (obj.get("kind"), obj.get("name")) != ("Skill", rg.SKILL):
        problems.append(f"it names the object {obj!r}, not the Skill {rg.SKILL}")
    digest = rg.candidate_digest(w, 1)
    if names.get("reference") != digest:
        problems.append(f"it names the reference {names.get('reference')!r}, not s1's output {digest}")
    if not names.get("call"):
        problems.append("it names no call")
    options = json.dumps((rg.written_of(w, lg, qid) or {}).get("options", rec.get("options")))
    if '"allow"' not in options or '"deny"' not in options:
        problems.append(f"its options are {options}, not allow and deny")
    assert not problems, f"the question {qid}: " + "; ".join(problems)
    offered = ex.wait(w, f"{qid} offered", lambda: rg.offers(w, qid), rg.decider(w))
    to = sorted({o.get("to") for o in offered})
    assert to == ["person"], f"{qid} was offered to {to}, not to a person alone"
    got = answerers.call(w.drome.socket, rg.NOT_OWNER, "answer", job, qid, "allow")
    refused = got.get("refused")
    assert refused, f"drome answered {rg.NOT_OWNER}'s allow of {qid} {got.get('ok')!r}, not a refusal"
    text = json.dumps([refused.get("error"), refused.get("reasons"), refused.get("body")])
    assert refused.get("status") == 403 and "not-the-owner" in text, (
        f"{rg.NOT_OWNER}'s allow of {qid} was refused {refused.get('status')} {text[:300]}, not 403 "
        "not-the-owner")
    still = rg.open_registration(rg.node_info(w, rg.JOB, rg.REGISTERER))
    assert still and still.get("question") == qid, (
        f"{qid} is not open after {rg.NOT_OWNER}'s answer: {rg.REGISTERER} has {still!r}")
    answers = [r["body"] for r in rg.log(w).kind("answer") if r["body"].get("question") == qid]
    assert not answers, f"the job log records answers to {qid} after {rg.NOT_OWNER}'s refused one: {answers}"


@then('"{name:Name}" is still at version {v:d} until "{user:Name}" allows it')
def still_until_allowed(context, name, v, user):
    """At version 1 while the question is open; the owner's allow then publishes version 2, holding the
    candidate's text, its record naming the owner's answer."""
    w = context.world
    the("Skill", name, rg.SKILL)
    the("version", v, 1)
    owner(user)
    q = rg.the_question(w)
    rg.skill_at_version(w, 1)
    rg.unchanged_v1(w)
    w.api.answer(rg.job_id(w), q["question"], "allow")
    ex.wait(w, f"version 2 of {rg.SKILL}", lambda: rg.object_or_none(w, "Skill", rg.SKILL, 2), rg.decider(w),
            timeout=rg.WAIT)
    got = rg.skill_at_version(w, 2)
    digest = rg.candidate_digest(w, 1)
    text = w.api.artifact(digest).decode("utf-8")
    assert got["spec"].get("text") == text, (
        f"version 2 of {rg.SKILL} holds the text {got['spec'].get('text')!r}, not the registered artifact's "
        f"{text!r}")
    reg = got.get("registration") or {}
    assert reg.get("digest") == digest and "allow" in json.dumps(reg.get("answer")), (
        f"version 2 of {rg.SKILL} has the registration {reg!r}, not one of {digest} allowed by the owner")


# --- BS-302: only a declared effect registers


@when('a derivation node calls the registration operation for "{name:Name}"')
def derivation_calls(context, name):
    w = context.world
    the("Skill", name, rg.SKILL)
    c = rg.candidate(w)
    doc = rg.registering_doc(w, rg.DERIVATION_JOB, rg.DERIVATION, None,
                             [(rg.PRODUCERS[0], rg.producer(w, c["text"]))], ask=False, touches=False)
    rg.run(w, doc, rg.ended(w, rg.DERIVATION_JOB, rg.DERIVATION), f"the end of {rg.DERIVATION}")


@then("the derivation's call is refused")
def derivation_refused(context):
    rg.assert_refused(context.world, rg.DERIVATION_JOB, "register-not-declared")


# --- BS-242: a registration must beat the current version before the owner is asked


@given('the policy declares adoption cases of {n:d} checks for "{name:Name}", with a margin of {m:d}')
def adoption_cases(context, n, name, m):
    w = context.world
    the("Skill", name, rg.SKILL)
    s = rg.background(w)
    s.update(cases=n, margin=m, adoption=True)


@given('the current version of "{name:Name}" passes {n:d} of them')
def current_passes(context, name, n):
    w = context.world
    the("Skill", name, rg.SKILL)
    s = rg.background(w)
    if n > s["cases"]:
        raise AssertionError(f"the policy declares {s['cases']} cases, so no version passes {n}")
    s["current"] = n


@when('"{node:Name}" registers an artifact that passes {n:d}')
def registers_passing(context, node, n):
    w = context.world
    the("registering node", node, rg.REGISTERER)
    rg.candidate(w, n)
    rg.registers_skill(w, 1)


@then("a question reaches \"{user:Name}\", listing all {n:d} cases with both versions' results")
def question_lists_cases(context, user, n):
    w = context.world
    owner(user)
    s = rg.state(w)
    the("number of cases", n, s["cases"])
    q = rg.the_question(w)
    rec = rg.question_record(w, q["question"])
    assert rec.get("addressedTo") == "person" and rec.get("route") == ["person"], (
        f"the question {q['question']} is addressed to {rec.get('addressedTo')!r} by the route "
        f"{rec.get('route')!r}, not to a person alone")
    seq = (rec.get("names") or {}).get("comparison")
    assert isinstance(seq, int), f"the question {q['question']} names the comparison {seq!r}, not its record's seq"
    body = rg.comparison_at(rg.log(w), seq)
    rg.assert_comparison(body, s, s["candidates"][-1]["passes"], "offered")


@then("the registration is refused without asking, and recorded with its comparison")
def refused_without_asking(context):
    w = context.world
    s = rg.state(w)
    outcome = s.get("outcome") or {}
    assert "asked" not in outcome, f"the registration raised the question {outcome.get('asked')}"
    lg = rg.log(w)
    found = rg.comparisons(lg)
    assert len(found) == 1, f"the job log of {rg.JOB} holds {len(found)} comparison records, not one: " \
                            f"{[r['body'] for r in found]}"
    body = found[0]["body"]
    rg.assert_comparison(body, s, s["candidates"][-1]["passes"], "did-not-beat")
    call = body.get("call")
    asked = [r["body"] for r in lg.kind("question")
             if r["body"].get("raisedBy") == "registration" or (r["body"].get("names") or {}).get("call") == call]
    assert not asked, f"the registration was refused and still asked: {asked}"
    rg.assert_refused(w, rg.JOB, "did-not-beat", call)
    rg.skill_at_version(w, 1)


# --- BS-285: the comparison runs as the registering job


@then('every captured connection of the comparison is a call recorded in the log of "{job:Name}"')
def comparison_connections(context, job):
    w = context.world
    the("job", job, rg.JOB)
    s = rg.state(w)
    cap = w.layers.get("capture")
    if cap is None:
        raise AssertionError("drome's connections were not captured")
    # The capture first, then the log: drome records a call's intent before it connects, so a log read
    # after the capture holds the intent of every connection it saw. Read the other way round, a
    # notification the question's routing makes between the two reads looks unrecorded (main's run 986).
    entries = [e for e in cap.entries() if e["at"] >= s["submitted_at"]]
    lg = rg.log(w)
    found = rg.comparisons(lg)
    assert found, f"the job log of {rg.JOB} holds no comparison record"
    call = found[0]["body"].get("call")
    known = rg.endpoints(w)
    to_model = [e for e in entries if e.get("host") and known.get(f"{e['host']}:{e['port']}") == rg.MODEL]
    assert to_model, ("the capture saw no connection to tm, the comparison's model, though the comparison "
                      f"ran: what it did not see proves nothing; it saw {entries[:5]}")
    bad = rg.unrecorded(w, entries, lg)
    assert not bad, "connections that are no recorded call of j1:\n  " + "\n  ".join(bad)
    attempts = rg.comparison_attempts(lg, call)
    intents = lg.intents(target=rg.MODEL, target_kind="model")
    stray = [r["body"].get("attempt") for r in intents if r["body"].get("attempt") not in attempts]
    assert intents and not stray, (f"the requests to tm recorded in {rg.JOB}'s log are of the attempts "
                                   f"{stray}, which are not the comparison's {sorted(attempts)}")
    received = [e for e in w.doubles[rg.MODEL].received() if not e.get("summary")]
    assert len(received) == len(intents), (
        f"tm received {len(received)} requests, and the log of {rg.JOB} records {len(intents)} of the "
        "comparison's")


@then('the spend of the comparison is charged to the budget of "{job:Name}"')
def comparison_spend(context, job):
    w = context.world
    the("job", job, rg.JOB)
    lg = rg.log(w)
    found = rg.comparisons(lg)
    assert found, f"the job log of {rg.JOB} holds no comparison record"
    attempts = rg.comparison_attempts(lg, found[0]["body"].get("call"))
    calls = [r["body"]["call"] for r in lg.intents(target=rg.MODEL, target_kind="model")
             if r["body"].get("attempt") in attempts]
    assert calls, f"the comparison's attempts {sorted(attempts)} made no recorded request"
    costs = []
    for c in calls:
        settled = lg.settlements(c)
        assert len(settled) == 1, f"the comparison's request {c} has {len(settled)} settlements in {rg.JOB}'s log"
        costs.append(settled[0]["body"].get("costUsd"))
    wrong = [x for x in costs if not isinstance(x, (int, float)) or abs(x - rg.RESPONSE_USD) > bd.EPS]
    assert not wrong, f"the comparison's requests cost {costs}, not {rg.RESPONSE_USD} each, tm's price"
    total = sum(costs)
    spent = bd.spend_at(lg)
    assert spent + bd.EPS >= total > 0, (
        f"the job's spend, {spent}, does not hold the comparison's {total}")


# --- BS-243: a registration needs adoption cases


@given('the policy declares no adoption cases for "{name:Name}"')
def no_adoption_cases(context, name):
    w = context.world
    the("Skill", name, rg.SKILL)
    rg.background(w)["adoption"] = False


@when('a job with "{node:Name}" is submitted, and then again after the policy declares adoption cases for '
      '"{name:Name}"')
def submitted_twice_cases(context, node, name):
    w = context.world
    the("registering node", node, rg.REGISTERER)
    the("Skill", name, rg.SKILL)
    s = rg.state(w)
    rg.candidate(w)
    first = rg.submit(w, rg.skill_doc(w, 1))
    s["adoption"] = True
    rg.declare_policy(w)
    doc = rg.skill_doc(w, 1)
    doc["metadata"]["version"] = 2
    second = rg.submit(w, doc)
    s["submissions"] = [first, second]
    s["rejection"] = ["no-adoption-cases", rg.REGISTERER, rg.SKILL]


def submissions(w):
    got = rg.state(w).get("submissions")
    if not got:
        raise AssertionError("no job was submitted twice before this step")
    return got


@then("the first job is rejected")
def first_rejected(context):
    w = context.world
    pj.refused_with(submissions(w)[0], "the first job", *rg.state(w)["rejection"])


@then("the second job is admitted")
def second_admitted(context):
    ex.admitted(submissions(context.world)[1], "the second job")


# --- BS-244: a registration is a new version that says where it came from


@given('"{user:Name}" allows every registration of "{node:Name}"')
def allows_every(context, user, node):
    owner(user)
    the("registering node", node, rg.REGISTERER)
    rg.background(context.world)["allow"] = True


@when('"{node:Name}" registers two artifacts as "{name:Name}" in turn')
def registers_two(context, node, name):
    """Under the entry of 2 cases and a margin of 1, the first candidate passes 1 and the second 2, so
    that each beats the version before it."""
    w = context.world
    the("registering node", node, rg.REGISTERER)
    the("Skill", name, rg.SKILL)
    s = rg.state(w)
    if (s["cases"], s["margin"], s["current"]) != (rg.DEFAULT_CASES, rg.DEFAULT_MARGIN, 0):
        raise AssertionError("two registrations in turn are scripted for the default entry alone")
    rg.candidate(w, 1)
    rg.candidate(w, 2)
    rg.registers_skill(w, 2)


@then('"{name:Name}" has versions {a:d} and {b:d}, and version {c:d} is unchanged')
def has_versions_unchanged(context, name, a, b, c):
    w = context.world
    the("Skill", name, rg.SKILL)
    the("versions", (a, b, c), (2, 3, 1))
    rg.skill_at_version(w, 3)
    for v, k in ((2, 1), (3, 2)):
        got = rg.at(w, "Skill", rg.SKILL, v)
        text = w.api.artifact(rg.candidate_digest(w, k)).decode("utf-8")
        assert got["spec"].get("text") == text, (
            f"version {v} of {rg.SKILL} holds {got['spec'].get('text')!r}, not candidate {k}'s text {text!r}")
    rg.unchanged_v1(w)


@then("the record of version {v:d} names its job, its artifact's digest and that artifact's receipt")
def record_names(context, v):
    w = context.world
    the("version", v, 2)
    reg = rg.at(w, "Skill", rg.SKILL, v).get("registration")
    assert isinstance(reg, dict), f"version {v} of {rg.SKILL} has the registration {reg!r}, not a record"
    job, digest = rg.job_id(w), rg.candidate_digest(w, 1)
    problems = []
    if reg.get("job") != job:
        problems.append(f"it names the job {reg.get('job')!r}, not {job}")
    if reg.get("digest") != digest:
        problems.append(f"it names the digest {reg.get('digest')!r}, not s1's output {digest}")
    receipt = reg.get("receipt")
    if not isinstance(receipt, str) or not rg.HEX.fullmatch(receipt):
        problems.append(f"it names the receipt {receipt!r}, not a digest")
    assert not problems, f"the registration of version {v}, {reg}: " + "; ".join(problems)
    answer = w.api.artifact(digest, receipt=True)
    stored = json.loads(w.api.artifact(receipt))
    assert stored == answer, f"the receipt {receipt} holds {stored}, and receipt({digest}) answers {answer}"
    assert answer.get("subject") == digest and answer.get("job") == job, (
        f"receipt({digest}) is about {answer.get('subject')!r} of {answer.get('job')!r}, not {digest} of {job}")
    checks = [c for c in answer.get("checks") or [] if isinstance(c, dict)
              and name_of(c.get("check")) == rg.TEXT_CHECK and c.get("judged") == digest]
    assert checks and all(c.get("role") == "output" and c.get("result") == "pass" for c in checks), (
        f"receipt({digest}) lists the checks {answer.get('checks')}, not s1's output check {rg.TEXT_CHECK}, "
        "passed")
    listed = [r for r in rg.registrations(w) if r.get("name") == rg.SKILL and r.get("version") == v]
    assert len(listed) == 1 and all(listed[0].get(k) == reg.get(k) for k in ("job", "digest", "receipt")), (
        f"registrations() lists {listed} for version {v} of {rg.SKILL}, not its record {reg}")


# --- BS-245: a model trained on private data carries it, and so does what it writes


@given('"{model:Name}" is registered from weights trained on content private to "{principal:Name}"')
def ft_registered(context, model, principal):
    w = context.world
    the("Model", model, rg.FT)
    the("principal", principal, rg.PRINCIPAL)
    rg.register_ft(w)
    rg.declare_serving(w)


@given('"{node:Name}" reads only public content and makes a request to "{model:Name}"')
def reads_public_uses_model(context, node, model):
    """n1, the one node of jn, an agent on m-ft reading an item of ds-public, public and trusted."""
    w = context.world
    the("node", node, rg.USER)
    the("Model", model, rg.FT)
    rg.ft(w)
    w.job_name, w.node_name = rg.READER_JOB, node
    w.node = {"model": rg.FT, "tools": []}
    w.doubles[rg.FT] = rg.ft_double(w)
    if rg.FT not in w.models:
        w.models.append(rg.FT)
    w.final_text = json.dumps(f"output of {node} {programs.nonce()}")
    w.datasets[rg.PUBLIC_DATASET] = dict(rg.PUBLIC)
    w.apply([w.dataset_manifest(rg.PUBLIC_DATASET)])
    ds.import_item(w, rg.PUBLIC_DATASET)
    w.dataset_inputs[node] = [rg.PUBLIC_DATASET]


@then('"{model:Name}" is private to "{principal:Name}"')
def model_private(context, model, principal):
    """The version registered from the weights and the version the owner declared to serve them, and the
    weights themselves."""
    w = context.world
    the("Model", model, rg.FT)
    f = rg.ft(w)
    for v in sorted({f["registered"], f.get("declared") or f["registered"]}):
        rg.assert_object_private(w, rg.at(w, "Model", rg.FT, v), principal)
    rg.er.assert_private(w, f["weights"], principal)


# --- BS-246: a registered model is served only where the owner says


@given('"{model:Name}" has a registered version with weights private to "{principal:Name}" and no endpoint')
def ft_registered_unserved(context, model, principal):
    w = context.world
    the("Model", model, rg.FT)
    the("principal", principal, rg.PRINCIPAL)
    rg.register_ft(w)
    rg.er.assert_private(w, rg.ft(w)["weights"], principal)


@when('a job using that version is submitted, and then again after "{user:Name}" declares a version naming '
      'the weights and a test endpoint')
def submitted_twice_endpoint(context, user):
    w = context.world
    owner(user)
    s = rg.state(w)
    first = rg.submit(w, rg.user_doc(w, 1))
    rg.declare_serving(w)
    second = rg.submit(w, rg.user_doc(w, 2))
    s["submissions"] = [first, second]


@then("the first job is rejected, naming the missing endpoint")
def first_rejected_endpoint(context):
    w = context.world
    pj.refused_with(submissions(w)[0], "the first job", "no-endpoint", rg.USER, rg.FT)


@then('the version "{user:Name}" declared is private to "{principal:Name}"')
def declared_private(context, user, principal):
    w = context.world
    owner(user)
    declared = rg.ft(w).get("declared")
    if not declared:
        raise AssertionError(f"the owner declared no version of {rg.FT}")
    got = rg.at(w, "Model", rg.FT, declared)
    assert got["spec"].get("endpoint"), f"version {declared} of {rg.FT} names no endpoint: {got}"
    rg.assert_object_private(w, got, principal)


# --- BS-321: drome's own act tools are shown only to an agent whose node declares their act


@given('"{node:Name}" is an agent effect node declared to export to "{project:Name}" with the model '
       '"{model:Name}"')
def agent_exporting(context, node, project, model):
    w = context.world
    rg.act_node(w, node, model, rg.exporting(w, project))


@given('"{node:Name}" is an agent effect node declared to append to "{name:Name}" with the model '
       '"{model:Name}"')
def agent_appending(context, node, name, model):
    w = context.world
    rg.act_node(w, node, model, rg.appending(w, name))


@given('"{node:Name}" is an agent effect node declared to register a new version of the Skill '
       '"{name:Name}" with the model "{model:Name}"')
def agent_registering(context, node, name, model):
    w = context.world
    rg.act_node(w, node, model, rg.registering_skill(w, name))


@given('"{node:Name}" is an agent effect node declared to do none of the three with the model '
       '"{model:Name}"')
def agent_declaring_none(context, node, model):
    rg.act_node(context.world, node, model, {})


@then('of drome\'s own act tools, every request "{model:Name}" received carries the definition of '
      '"{tool:Name}" alone')
def act_tool_alone(context, model, tool):
    if tool not in rg.ACT_TOOLS:
        raise AssertionError(f"{tool} is none of drome's own act tools, {', '.join(rg.ACT_TOOLS)}")
    rg.assert_act_tools(context.world, model, [tool])


@then('of drome\'s own act tools, every request "{model:Name}" received carries none')
def act_tools_none(context, model):
    rg.assert_act_tools(context.world, model, [])


# --- BS-561: the attempt an allowed registration starts is told the answer (fixes-12, #236)
#
# "g1 is a program node" is steps/jobs.py's step; g1 is already a program effect node of j1. Here g1
# decides by itself: it registers only when GET /v1/attempt holds no `answered`, so the attempt the
# owner's allow starts registers nothing again if it is told the answer (support/registrations.py).


@when('"{node:Name}" registers an artifact as "{name:Name}", and "{user:Name}" allows it')
def registers_allowed(context, node, name, user):
    w = context.world
    owner(user)
    the("registering node", node, rg.REGISTERER)
    the("Skill", name, rg.SKILL)
    rg.background(w)["allow"] = True
    rg.candidate(w)
    rg.registers_told(w)


@then('the next attempt of "{node:Name}" finds the registration\'s question and the answer "{answer}" as '
      '"answered"')
def next_attempt_told(context, node, answer):
    w = context.world
    the("registering node", node, rg.REGISTERER)
    reads = rg.attempt_reads(w)
    qs = rg.registration_questions(rg.log(w), api=w.api)
    if not qs:
        raise AssertionError(f"the log of {rg.JOB} holds no question of {node}'s registration; {node} "
                             f"ended {rg.state(w).get('outcome')}, having reported {rg.reports(w, rg.JOB)}")
    assert len(reads) >= 2, (
        f"{node} read GET /v1/attempt in {len(reads)} attempt(s), not in the attempt that registered and "
        f"the one the answer started: {[r['text'][:300] for r in reads]}")
    first = reads[0]["body"] if isinstance(reads[0]["body"], dict) else {}
    assert first.get("answered") is None, (
        f"the attempt that registered already found answered {first.get('answered')!r}")
    problems = rg.answered_problems(reads[1], qs[0], answer)
    assert not problems, (f"the attempt of {node} after the owner's {answer} read "
                          f"{reads[1]['text'][:600]!r}: " + "; ".join(problems))


@then('"{name:Name}" is at version {v:d}, registered once')
def at_version_once(context, name, v):
    w = context.world
    the("Skill", name, rg.SKILL)
    the("version", v, 2)
    got = rg.skill_at_version(w, v)
    text = w.api.artifact(rg.candidate_digest(w, 1)).decode("utf-8")
    assert got["spec"].get("text") == text, (
        f"version {v} of {rg.SKILL} holds {got['spec'].get('text')!r}, not the candidate's text {text!r}")
    # Counted from the log: the attempt that registers ends blocked at the call, so its own report of
    # drome's answer never arrives.
    lg = rg.log(w)
    intents, _ = rg.register_records(lg)
    assert len(intents) == 1, (
        f"the log of {rg.JOB} holds {len(intents)} intents of {rg.REGISTER_TOOL}, "
        f"{[r['body'].get('attempt') for r in intents]}; the scenario expects one")
    comps = rg.comparisons(lg)
    assert len(comps) == 1, (f"the log of {rg.JOB} holds {len(comps)} comparisons, "
                             f"{[c['body'].get('outcome') for c in comps]}; one registration makes one")
