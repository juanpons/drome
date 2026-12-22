# SPDX-License-Identifier: Apache-2.0
"""fixes-13's requests: a request adds no label (BEHAVIOUR-SPECS.md, 4.8, BS-669), a node that never
asks (4.9, BS-685), and the session's responses trusted by a policy (4.10, BS-686 and BS-687).

How the scenarios are set up is support/session_trust.py's docstring.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import agora as ag  # noqa: E402
from support import joins as jn  # noqa: E402
from support import projects as pj  # noqa: E402
from support import requests_to as rt  # noqa: E402
from support import session_trust as st  # noqa: E402
from support import types  # noqa: E402,F401


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


def no_use(labels):
    return isinstance(labels, dict) and not (labels.get("use") or [])


# --- BS-669: a request adds no label


@given('"{node:Name}" is a derivation node on "{model:Name}", a Model not marked outside')
def on_model_not_outside(context, node, model):
    w = context.world
    rt.node_spec(w, node)
    got = rt.model_of(w, node)
    if got != model:
        raise AssertionError(f"{node} is on {got}, not {model}")


@given('"{node:Name}" reads an artifact labelled public, trusted and with no use restriction')
def reads_public_trusted(context, node):
    st.source(context.world, node)


@then('the catalogue entry of the "end" call of "{node:Name}" carries no use restriction')
def end_catalogue_no_use(context, node):
    w = context.world
    log = w.log()
    attempts = {a.get("attempt") for a in log.attempts_of(node)}
    ends = [r["body"] for r in log.kind("intent") if r["body"].get("attempt") in attempts
            and (r["body"].get("target") or {}).get("name") in (rt.END, "end")]
    if not ends:
        raise AssertionError(f"the job log holds no intent of the end call of {node}")
    problems = []
    for b in ends:
        entries = log.catalogue(b.get("call"))
        if not entries:
            problems.append(f"the end call {b.get('call')} has no catalogue entry")
            continue
        labels = entries[-1]["body"].get("labels")
        if not no_use(labels):
            problems.append(f"the catalogue entry of {b.get('call')} carries {st.told(labels)}")
    no_problems(f"the end call of {node}", problems)


@then('the question of "{node:Name}" carries no use restriction')
def question_no_use(context, node):
    w = context.world
    q = rt.question_of(w, node)
    got = w.api.raw.question(w.job_id, q)
    labels = (got or {}).get("labels") if isinstance(got, dict) else None
    assert no_use(labels), f"the question {q} of {node} carries the labels {st.told(labels)}"


@then('the output of "{node:Name}" carries no use restriction')
def output_no_use(context, node):
    labels = st.publication_labels(context.world, node)
    assert no_use(labels), f"the output of {node} carries the labels {st.told(labels)}"


# --- BS-685: a node that never asks


@given('"{node:Name}" is a derivation node on "{model:Name}" that declares requests "{value:Name}"')
def declares_requests(context, node, model, value):
    w = context.world
    st.require(w, "4.9")
    if w.job_name is None:
        st.background(w, "j1")
    rt.node_spec(w, node)["requests"] = value
    if rt.model_of(w, node) != model:
        raise AssertionError(f"{node} is on {rt.model_of(w, node)}, not {model}")


@given('"{node:Name}" is a derivation node on "{model:Name}" that declares nothing')
def declares_nothing(context, node, model):
    w = context.world
    st.require(w, "4.9")
    if w.job_name is None:
        st.background(w, "j1")
    rt.node_spec(w, node).pop("requests", None)
    if rt.model_of(w, node) != model:
        raise AssertionError(f"{node} is on {rt.model_of(w, node)}, not {model}")


@given('"{model:Name}" answers "{node:Name}" with a call of "end" with class "request" and to "session", '
       'then with a final answer')
def answers_with_request(context, model, node):
    w = context.world
    if rt.model_of(w, node) != model:
        raise AssertionError(f"{node} is on {rt.model_of(w, node)}, not {model}")
    rt.steps_of(w, node).append(rt.end_call(rt.SESSION, f"a request of {node}", call_id=f"end-{node}"))
    st.state(w)["end call"] = f"end-{node}"


@then('the requests of "{node:Name}" offer "end" with no class "request"')
def offers_no_request(context, node):
    w = context.world
    got = rt.requests_of(w, node)
    if not got:
        raise AssertionError(f"tm received no request of {node}")
    bad = [(e.get("n"), st.classes_offered(e.get("body"))) for e in got
           if st.classes_offered(e.get("body")) is None or "request" in st.classes_offered(e.get("body"))]
    assert not bad, f"requests of {node} offer end with the classes {bad}"


@then('the requests of "{node:Name}" offer "end" with the class "request"')
def offers_request(context, node):
    w = context.world
    got = rt.requests_of(w, node)
    if not got:
        raise AssertionError(f"tm received no request of {node}")
    bad = [(e.get("n"), st.classes_offered(e.get("body"))) for e in got
           if "request" not in (st.classes_offered(e.get("body")) or [])]
    assert not bad, f"requests of {node} offer end with the classes {bad}"


@then('the call is answered "{code:Name}", no question is raised, and "{node:Name}" succeeds with its final '
      'answer')
def answered_and_succeeds(context, code, node):
    w = context.world
    rt.wait_ended(w, [node])
    call_id = st.state(w).get("end call")
    results = [rt.tool_result(e, call_id) for e in rt.requests_of(w, node)]
    results = [r for r in results if r is not None]
    problems = []
    if not results or rt.error_code(results[-1]) != code:
        problems.append(f"the end call was answered {st.told(results[-1] if results else None)}, not {code}")
    asked = w.questions(node, open_only=False)
    if asked:
        problems.append(f"{node} raised {len(asked)} questions")
    info = w.node_info(node)
    if info.get("outcome") != "success":
        problems.append(f"{node} is {info.get('state')!r}, outcome {info.get('outcome')!r}")
    no_problems(node, problems)


@then('the attempt of "{node:Name}" ends "blocked", with exactly 1 open question, to "{to:Name}"')
def ends_blocked_to(context, node, to):
    w = context.world
    q = w.wait_for(f"{node} blocked", lambda: rt.open_question(w, node, set()))
    open_ = [x for x in w.questions(node) if x.get("open")]
    rec = rt.question_record(w, q)["body"]
    assert len(open_) == 1 and rec.get("to") == to, (
        f"{node} has {len(open_)} open questions, the first to {rec.get('to')!r}, not one to {to}")


# --- BS-686: under a policy trusting the session


@given('"{job:Name}" runs under "{policy:Name}"')
def runs_under(context, job, policy):
    w = context.world
    st.require(w, "4.10")
    if policy != st.TRUST:
        raise AssertionError(f"the scenario's policy is {st.TRUST}, not {policy}")
    if w.job_name is None:
        st.background(w, job)
    rt.of_job(w, job)
    st.trust_policy(w, job)


@given('"{node:Name}" reads only an artifact labelled trusted, and declares the approval mode "{mode:Name}" '
       'for "{tool:Name}" at target "{target:Name}" with a count of {n:d}')
def reads_trusted_preapproved(context, node, mode, tool, target, n):
    w = context.world
    st.require(w, "4.10")
    st.source(w, node)
    spec = rt.node_spec(w, node)
    tools = list(spec.get("tools") or [])
    if tool not in tools:
        tools.append(tool)
    spec.update({"kind": "effect", "tools": tools,
                 "approval": {"mode": mode, "tools": [tool], "targets": [target], "count": n}})
    st.state(w).update(tool=tool, target=target)


@when('the session responds to the request of "{node:Name}" through the MCP server, and the next attempt of '
      '"{n2:Name}" calls "{tool:Name}" at "{target:Name}" and gives a final answer')
def responds_then_acts(context, node, n2, tool, target):
    w = context.world
    if n2 != node:
        raise AssertionError(f"the step names {node} and then {n2}")
    arg = w.target_arg(tool)
    rt.steps_of(w, node).append({"call": {"name": tool, "arguments": {arg: target}}})
    w.script_model()
    q = rt.question_of(w, node)
    entry = rt.respond(w, rt.SESSION, rt.MCP, node, q, rt.response_text(w))
    st.state(w)["response"] = entry
    st.state(w)["question"] = q
    if not entry["got"]["refused"]:
        rt.wait_next_request(w, node, q)
    # Where the act waits for an approval (the base policy's row), the owner allows it, so that the
    # attempt gives its final answer; that it was asked is on record.
    def settled():
        info = w.node_info(node)
        for x in info.get("questions") or []:
            if x.get("open") and x.get("question") != q:
                w.api.answer(w.job_id, x["question"], "allow")
        return info.get("state") not in ("admitted", "running", "blocked", None) or None
    try:
        w.wait_for(f"{node} ended", settled, 90.0)
    except AssertionError:
        pass


def approvals_of(w, node, tool):
    log = w.log()
    attempts = {a.get("attempt") for a in log.attempts_of(node)}
    calls = [r["body"].get("call") for r in log.intents(node, tool, "tool")]
    return [r["body"] for r in log.kind("question")
            if r["body"].get("attempt") in attempts and r["body"].get("class") == "approval"
            or any(c and c in json.dumps(r["body"]) for c in calls)], calls


@then('"{tool:Name}" was invoked with no approval question')
def invoked_without_approval(context, tool):
    w = context.world
    node = w.node_name
    asked, calls = approvals_of(w, node, tool)
    problems = []
    if not calls:
        problems.append(f"{node} made no call to {tool}")
    if not w.invocations(tool):
        problems.append(f"{tool} was never invoked")
    if asked:
        problems.append(f"approval questions were raised: {st.told(asked)}")
    no_problems(tool, problems)


@then('the call to "{tool:Name}" raised an approval question')
def raised_approval(context, tool):
    w = context.world
    asked, calls = approvals_of(w, w.node_name, tool)
    assert calls and asked, f"the calls {calls} to {tool} raised no approval question"


def response_record(w):
    """The session's `answer` record of the request (ARCHITECTURE.md, "drome's API, from area 4.10":
    it carries `trustedBy`; a `response` record is a model call's)."""
    q = st.state(w).get("question")
    found = [r["body"] for r in w.log().kind("answer") if q is None or r["body"].get("question") == q]
    if not found:
        raise AssertionError(f"{rt.not_built(w)}the job log holds no answer record of the session's "
                             f"response to {q}")
    return found[-1]


@then('the response\'s record names "{policy:Name}" and its version as what trusted it')
def response_trusted_by(context, policy):
    w = context.world
    rec = response_record(w)
    by = rec.get("trustedBy") or {}
    assert str(by.get("policy", "")).split("@")[0].split("/")[-1] == policy and by.get("version") == w.policy_version, (
        f"the response's record gives trustedBy {st.told(by)}, not {policy} at version {w.policy_version}")


@then('the response\'s record names no policy as trusting it')
def response_not_trusted(context):
    rec = response_record(context.world)
    assert not rec.get("trustedBy"), f"the response's record gives trustedBy {st.told(rec.get('trustedBy'))}"


# --- BS-687: the owner's policy decides


@given('the owner\'s policy declares "sessionResponses" "{value:Name}"')
def owner_declares(context, value):
    w = context.world
    st.require(w, "4.10")
    owner_policy(w, {"sessionResponses": value})


@given('the owner\'s policy declares nothing of "sessionResponses"')
def owner_declares_nothing(context):
    w = context.world
    st.require(w, "4.10")
    owner_policy(w, {})


def owner_policy(w, spec):
    """The owner's policy as `spec`: the Policy `owner` of `shared`, applied with no restart
    (FS-961)."""
    pj.owner_policy(w, spec)
    st.state(w)["owner"] = dict(spec)


@when('"{user:Name}" applies a policy of "{project:Name}" declaring "sessionResponses" "{value:Name}"')
def applies_project_policy(context, user, project, value):
    w = context.world
    if user != pj.OWNER:
        raise AssertionError(f"the step is about {pj.OWNER}, not {user}")
    first = pj.set_project(w, project, as_owner_only=True)
    if first is not None and first.get("outcome") != "registered":
        raise AssertionError(f"drome answered the project {project} {first.get('outcome')!r}")
    name = f"{project}-policy"
    spec = {"sessionResponses": value}
    if w.channel:
        spec["notify"] = w.channel
    policy = pj.apply_as(w, user, [{"apiVersion": "drome/v0", "kind": "Policy",
                                    "metadata": {"name": name, "version": 1, "project": project},
                                    "spec": spec}])[0]
    declared = pj.set_project(w, project, as_owner_only=True, extra={"policy": name})
    st.state(w)["project policy"] = {"project": project, "name": name, "policy": policy, "declared": declared}


@then('the policy of "{project:Name}" is rejected, naming "{field:Name}"')
def project_policy_rejected(context, project, field):
    w = context.world
    p = st.state(w)["project policy"]
    answers = [a for a in (p["policy"], p["declared"]) if a and a.get("outcome") == "refused"]
    assert answers, (f"drome answered the policy {p['name']} {p['policy'].get('outcome')!r} and the project "
                     f"{project} declaring it {(p['declared'] or {}).get('outcome')!r}; the scenario expects one "
                     "of them refused")
    pj.refused_with(answers[0], f"the policy {p['name']}", field)


@then('the policy of "{project:Name}" is registered, a session response under it adds no label, and a post '
      'of the session to a conversation under it takes the conversation\'s labels')
def project_policy_registered(context, project):
    w = context.world
    p = st.state(w)["project policy"]
    for what, a in (("the policy", p["policy"]), ("the project declaring it", p["declared"])):
        if a is not None and a.get("outcome") != "registered":
            raise AssertionError(f"drome answered {what} {a.get('outcome')!r}: {a.get('reasons')!r}")
    problems = []
    labels = response_under(w, project)
    if (labels or {}).get("integrity") != "trusted":
        problems.append(f"the output a session response started is labelled {st.told(labels)}, not trusted")
    got = post_under(w, project)
    if got:
        problems.append(got)
    no_problems(f"under the policy of {project}", problems)


def response_under(w, project):
    """A job of `project`: one node reading a public, trusted item raises a request to the session,
    which the session answers through the MCP server; the labels of its output."""
    if "tm" not in w.doubles:
        w.register_model("tm")
    pj.ensure_accept(w, project)
    st.source(w, "x-reader", name=f"{st.SOURCE}-{project}", project=project)
    item = w.dataset_inputs.pop("x-reader")
    route = f"drome-test-route x1 {pj.programs.nonce()}"
    reason = f"a request of x1 {pj.programs.nonce()}"
    w.doubles["tm"].control("route", {"match": route, "by": "request", "final": f"output of x1 {route}",
                                      "steps": [rt.end_call(rt.SESSION, reason)]})
    spec = {"model": "tm", "tools": [], "instructions": f"Answer. ({route})"}
    manifest = w.job_doc("j-pa", [("x1", spec)], model="tm")
    manifest["metadata"]["project"] = project
    manifest["spec"]["nodes"][0]["inputs"] = [{"dataset": d} for d in item]
    answer = pj.apply_as(w, pj.OWNER, [manifest])[0]
    job = answer.get("job")
    if not job:
        return {"refused": answer}

    def blocked():
        nodes = (w.api.view(job=job, show="state") or {}).get("nodes") or {}
        info = nodes.get("x1") or {}
        return [q for q in info.get("questions") or [] if q.get("open")] or None
    qs = w.wait_for("x1 blocked on its request", blocked, 90.0)
    got = rt.mcp(w, "response", {"job": job, "question": qs[0].get("question"),
                                 "response": f"go on {pj.programs.nonce()}"})
    if got.get("refused"):
        return {"refused": got}

    def published():
        log = pj.Log(w.api.view(job=job, show="log")["records"])
        return [r["body"] for r in log.kind("publication") if r["body"].get("node") == "x1"] or None
    pub = w.wait_for("x1 published", published, 90.0)[-1]
    labels = pub.get("labels")
    return labels if isinstance(labels, dict) and "confidentiality" in labels else w.api.labels(pub.get("artifact"))


def post_under(w, project):
    """The session's post to a Conversation of `project`, which it joined: a problem, or None."""
    labels = {"confidentiality": {"level": "internal"}, "use": ["research-only"], "integrity": "untrusted"}
    name = "c-trust"
    # Not ag.register(), which declares the project again, without the policy it names.
    o = ag.submit_conversation(w, name, project, labels)
    if o.get("outcome") != "registered":
        return f"drome answered the Conversation {name} of {project} {o.get('outcome')!r}: {o.get('reasons')}"
    jn.join(w, name, jn.MCP, session=True)
    marker = f"M-POST-{pj.programs.nonce()}"
    jn.posted(w, jn.SESSION, name, marker, jn.MCP)
    msgs = jn.messages_held(w, name)
    mine = [m for m in msgs if marker in json.dumps(m)]
    if not mine:
        return f"{name} holds no message of the session's holding {marker}"
    # A message carries no labels of its own: the read gives those its reader is given, the
    # conversation's (ARCHITECTURE.md, GET /v0/conversations/<name>/messages; FS-470, BS-341).
    read = ag.messages_of(w, name)
    got = mine[-1].get("labels") or (read.get("labels") if isinstance(read, dict) else None)
    if not isinstance(got, dict) or (got.get("confidentiality") or {}).get("level") != "internal" or \
            got.get("integrity") != "untrusted" or "research-only" not in (got.get("use") or []):
        return f"the session's post carries {st.told(got)}, not the conversation's labels"
    return None
