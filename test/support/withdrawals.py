# SPDX-License-Identifier: Apache-2.0
"""Area 5.30's support: the owner takes an approval back (BEHAVIOUR-SPECS.md, 5.30; ARCHITECTURE.md,
"What drome holds, from areas 5.28 to 5.30").

- **The withdrawal**, through each of the four surfaces (support/listings.py): `drome withdraw
  <kind> <name> [<version>] [--project <p>]`, the tool `withdraw` with `approve`'s arguments, the
  client's `withdraw(kind, name, version=None, project=None)`, and through the API `POST
  /v0/outside-approvals/withdraw` with the approval's body, or for a Schedule `POST
  /v0/schedules/<name>/withdraw` with `{}` or `{"version": n}` (specs-fixes-16-v3). The owner names
  the project the approval is for; a Schedule's takes none.
- **`approvals`** gains `all` on each surface: `GET /v0/approvals?all=true`, `drome approvals
  --all`, the tool's and the client's `all`. A record is read in whatever shape area 6.2's are
  (support/exports.py, approvals); one ended carries `ended`, `{"at", "by", "why"}`.
- **What is outside.** `om` is a test model of its own, registered by the owner with `outside:
  true` (area 6.2's); `ot` a reads tool on a probe of its own, likewise; `oc` a Conversation of `pa`
  at a test agora behind the recording proxy (support/agoras.py), with `outside: true`, its
  credential a Secret of `pa` holding drome's token there. Each is approved for `pa` through the
  client, as area 6.2 approves. What each server received is its double's count, of the model's
  requests, of the tool's invocations, and of the `post` calls the proxy recorded with drome's
  token.
- **The job of BS-844 and BS-845** is `jw`, of `pa`, by the owner, with the one node `n1`; it is
  the World's job, so that its log, its node and its questions are read as everywhere. On `om`,
  `n1`'s first response is a call of `probe-reads`, held at the model until the step lets it go:
  the node's next request is the one a withdrawal keeps from being sent. Granted `ot`, or joined to
  `oc`, `n1` runs on the scenario's own test model (support/listings.py's), which answers two calls
  of `ot`, or two posts to `oc`, and whose second request is held: `n1` is then between the two.
- **`s2`** is area 5.8's Schedule of the scheduling agent (support/schedules.py), its job one agent
  node on the test model, whose first request is held there while the job is "held running": an
  agent's job is granted no tool, so it cannot poll the gate as the owner's `s1` does. Its due
  times pass on the test clock.
"""
import json
import re
from urllib.parse import quote

from support import agoras as av
from support import exports as ex
from support import ext_tools as xt
from support import listings as ls
from support import object_deletes as od
from support import objects as ob
from support import outside as oa
from support import projects as pj
from support import schedules as sc

AREA = "5.30"
OWNER, MEMBER, PA = ls.OWNER, ls.MEMBER, ls.PA
JOB, NODE = "jw", "n1"
READS = "probe-reads"
POST = "drome_post"
REASON = "approval-withdrawn"
KINDS = ("Model", "Tool", "Conversation", "Schedule")
RECORD_FIELDS = ("kind", "name", "version", "digest", "project")
# ARCHITECTURE.md, "The surfaces areas 5.28 to 5.30 add" (specs-fixes-16-v3).
API_ROUTES = {"outside": "/v0/outside-approvals/withdraw", "Schedule": "/v0/schedules/{name}/withdraw"}
WAIT = 120.0


def state(w):
    s = w.proj.setdefault("withdrawals", {})
    if not s:
        s.update(objects={}, asked=[], rounds=[])
    return s


def require(w):
    ls.require(w, AREA)


# --- the withdrawal, the approval and the approvals


def body_of(kind, name, version, project):
    return ls.given(kind=kind, name=name, version=version, project=project)


def withdraw(w, who, surface, kind, name, version=None, project=None):
    """`who` withdraws the approval of the `kind` `name` through `surface`: what it answered."""
    if kind == "Schedule":
        api = ("POST", API_ROUTES["Schedule"].format(name=quote(name, safe="")),
               {} if version is None else {"version": version})
    else:
        api = ("POST", API_ROUTES["outside"], body_of(kind, name, version, project))
    got = ls.call(w, who, surface, AREA, "withdraw", api=api,
                  cli=[kind, name] + ([str(version)] if version is not None else []) + ls.flags(project=project),
                  arguments=body_of(kind, name, version, project),
                  lib=((kind, name), ls.given(version=version, project=project)))
    got.update(kind=kind, name=name, version=version, project=project)
    state(w)["asked"].append(got)
    return got


def withdrawn(w, kind, name, version=None, project=None):
    """The owner's withdrawal through the client, which drome must make: its answer."""
    got = withdraw(w, OWNER, ls.LIB, kind, name, version, project)
    if got["refused"]:
        raise AssertionError(f"drome refused the owner's withdrawal of the approval of the {kind} {name}: "
                             f"{ls.text_of(got)[:400]}")
    return got


def approve(w, kind, name, version=None, project=None):
    """The owner's approval through the client, which drome must record: its answer."""
    kwargs = ls.given(version=version, project=None if kind == "Schedule" else project)
    got = ob.client_call(w, OWNER, "approve", kind, name, **kwargs)
    if got["refused"]:
        raise AssertionError(f"drome refused the owner's approval of the {kind} {name}: "
                             f"{json.dumps(got['answer'])[:400]}")
    return got["answer"]


def read_approvals(w, who, surface, all_=False):
    return ls.call(w, who, surface, AREA, "approvals", api=("GET", f"/v0/approvals{ls.query(all=all_)}"),
                   cli=ls.flags(all=all_), arguments=ls.given(all=all_), lib=((), ls.given(all=all_)))


def records(got):
    if got["refused"]:
        raise AssertionError(f"{got['surface']} refused the read of the approvals: {ls.text_of(got)[:300]}")
    return [r for r in ex.approvals(got["answer"]) if isinstance(r, dict)]


def standing(w, all_=False):
    return od.approvals(w, all_)


def of(found, name, version=None):
    return [r for r in found if r.get("name") == name and (version is None or r.get("version") == version)]


def record_problems(r):
    problems = [f"it names no {f}" for f in RECORD_FIELDS if r.get(f) in (None, "")]
    if r.get("kind") not in KINDS:
        problems.append(f"its kind is {r.get('kind')!r}")
    if r.get("digest") and not oa.is_digest(r["digest"]):
        problems.append(f"its digest is {r['digest']!r}, not a SHA-256 in hex")
    return problems


def ended_problems(r, by, why):
    e = r.get("ended")
    if not isinstance(e, dict):
        return [f"it carries ended {e!r}"]
    problems = [] if e.get("why") == why else [f"it is ended as {e.get('why')!r}, not {why}"]
    if by is not None and e.get("by") != by:
        problems.append(f"it is ended by {e.get('by')!r}, not {by}")
    try:
        ls.moment(e.get("at"))
    except AssertionError as err:
        problems.append(f"its end: {err}")
    return problems


# --- what is outside, approved for pa


def projects(w):
    """`pa` with `member-1`, `pb`, and `default` with the owner alone; the World's own manifests go
    to `default`, the owner being a member of several."""
    ls.members(w)
    if w.project is None:
        w.project = ls.DEFAULT


def keep(w, kind, name, project, version, double=None):
    rec = {"kind": kind, "name": name, "project": project, "version": version, "double": double}
    state(w)["objects"][name] = rec
    return rec


def obj(w, name):
    got = state(w)["objects"].get(name)
    if got is None:
        raise AssertionError(f"the scenario has nothing outside named {name}: {sorted(state(w)['objects'])}")
    return got


def outside_model(w, name, project=PA, approved=True):
    projects(w)
    o = ex.mark_model_outside(w, name)
    if approved:
        approve(w, "Model", name, o["version"], project)
    return keep(w, "Model", name, project, o["version"], w.doubles[name])


def outside_tool(w, name, project=PA, versions=1, approved=True):
    projects(w)
    ex.mark_tool_outside(w, name)
    while ex.outside(w, name)["version"] < versions:
        w.register_tool(name)
    if approved:
        for v in range(1, versions + 1):
            approve(w, "Tool", name, v, project)
    return keep(w, "Tool", name, project, ex.outside(w, name)["version"], w.doubles[name])


def outside_conversation(w, name, project=PA, approved=True):
    """The Conversation `name` of `project`, at the test agora, outside the owner's custody."""
    av.require(w, "10.10")
    projects(w)
    svc = av.test_agora(w)
    secret = f"{av.SECRET}-{project}"
    if secret not in w.values:
        w.values[secret] = svc.tokens[av.DROME]
        m = av.secret_manifest(secret, w.values[secret])
        m["metadata"]["project"] = project
        pj.registered(w, pj.OWNER, m)
    m = av.conversation_manifest(name, 1, project, av.INTERNAL, av.proxied(svc), secret, True)
    o = pj.registered(w, pj.OWNER, m)
    version = (o or {}).get("version") or 1
    if approved:
        approve(w, "Conversation", name, version, project)
    return keep(w, "Conversation", name, project, version, svc)


def agent_schedule(w, name, node="quick"):
    """Area 5.8's Schedule of the scheduling agent, declared, its version approved by the owner.
    Where the scenario declared `default`, the agent is declared a member of it, as area 5.8's
    members are of the implicit one."""
    if w.project is None and w.project_specs:
        w.project = ls.DEFAULT
    sc.state(w)["people"] = False
    if ls.DEFAULT in w.project_specs:
        ls.registered_project(w, ls.DEFAULT, pj.set_project(
            w, ls.DEFAULT, members=[(sc.AGENT, ["Job", "Schedule"], [])], as_owner_only=True))
    st = sc.sched(w, name)
    st["by"], st["node"] = sc.AGENT, node
    sc.register(w, name)
    approve(w, "Schedule", name, st["version"])
    return keep(w, "Schedule", name, ls.DEFAULT, st["version"])


def hold_run(w, name):
    """A run of the agent's Schedule that is going, and stays so: its node is an agent on the test
    model, whose first request waits there. The job's id."""
    d = w.doubles[sc.MODEL]
    seen = d.count()
    d.control("hold", {"request": seen + 1})
    job = sc.job_of(sc.run_once(w, name, finish=False))
    ls.wait(f"the first request of the job of the firing of {name} at the test model", lambda: d.count() > seen,
            WAIT)
    return job


def let_run_go(w):
    w.doubles[sc.MODEL].control("release")


def received(w, name):
    """How much the server of `name` has received: a model's requests, a tool's invocations, the
    posts drome sent a Conversation's agora."""
    rec = obj(w, name)
    if rec["kind"] == "Conversation":
        return len([e for e in av.received(w, tool="post")
                    if ((e.get("arguments") or {}).get("conversation") in (None, name))])
    return rec["double"].count()


# --- BS-844 and BS-845: the node that uses what is outside


def script(d, steps):
    d.control("script", {"steps": steps, "by": "assistant", "final": f"output of {NODE}", "cycle": False,
                         "numbered": False, "routes": []})


def call(tool, arguments):
    return {"call": {"name": tool, "arguments": dict(arguments)}}


def run(w, spec, model_double, held_request, what):
    """`jw`, with the one node `n1` as `spec`, by the owner in `pa`; it is the World's job. The model's
    request numbered `held_request` waits there: the step returns once it has arrived."""
    seen = model_double.count()
    model_double.control("hold", {"request": seen + held_request})
    doc = ex.job_doc(w, JOB, PA, [(NODE, spec)])
    answer = ex.submit(w, doc)
    ex.admitted(answer, f"the job {JOB} of {PA}")
    w.job_id, w.job_name, w.node_name = answer["job"], JOB, NODE
    ls.wait(f"request {held_request} of {NODE} at its model, {what}",
            lambda: model_double.count() >= seen + held_request, WAIT)
    state(w)["model"] = model_double
    return answer["job"]


def node_on_outside_model(w, name):
    rec = outside_model(w, name)
    if READS not in w.classes:
        w.add_tool(READS, "reads")
    script(rec["double"], [call(READS, {"q": 1})])
    run(w, {"model": name, "tools": [READS]}, rec["double"], 1, "its first response held")
    state(w)["used"] = name
    return rec


def node_granted_outside_tool(w, name):
    rec = outside_tool(w, name)
    model = ls.model(w, PA)
    script(ls.server(w), [call(name, {"q": 1}), call(name, {"q": 2})])
    run(w, {"model": model, "tools": [name]}, ls.server(w), 2, f"between two calls of {name}")
    state(w)["used"] = name
    return rec


def node_joined_outside_conversation(w, name):
    rec = outside_conversation(w, name)
    model = ls.model(w, PA)
    script(ls.server(w), [call(POST, {"conversation": name, "text": f"first post of {NODE}"}),
                          call(POST, {"conversation": name, "text": f"second post of {NODE}"})])
    run(w, {"model": model, "tools": [], "agora": [name]}, ls.server(w), 2, f"between two posts to {name}")
    state(w)["used"] = name
    return rec


def attempts(w):
    return [a.get("attempt") for a in w.log().attempts_of(NODE)]


def go_on(w):
    """The model lets the held request go, and the node's attempt is waited to its end."""
    state(w)["model"].control("release")
    return last_failure(w, len(attempts(w)))


def last_failure(w, n):
    """The attempt-ended record of the node's attempt number `n`, once drome has written it."""
    def ended():
        log = w.log()
        mine = [a.get("attempt") for a in log.attempts_of(NODE)]
        if len(mine) < n:
            return None
        for r in log.kind("attempt-ended"):
            if r["body"].get("attempt") == mine[n - 1]:
                return r
        return None
    return ls.wait(f"the end of attempt {n} of {NODE}", ended, WAIT)


def failure_text(w, r):
    try:
        reason = xt.written(w.api, {"kind": "attempt-ended", "body": r["body"], "seq": r.get("seq")}).get("reason")
    except Exception:  # noqa: BLE001 - the record's own body is read where its text is not
        reason = None
    return (reason if isinstance(reason, str) else json.dumps(reason)) + "\n" + json.dumps(r["body"])


def names_version(text, name, version):
    return (f"{name}@{version}" in text or re.search(rf'"version"\s*:\s*{version}\b', text) is not None
            or re.search(rf"version\s+{version}\b", text) is not None)


def withdrawn_failure_problems(w, r, rec=None):
    """What keeps the attempt `r` ended from being failed by `approval-withdrawn`, naming `rec`."""
    body, text = r["body"], failure_text(w, r)
    problems = [] if body.get("outcome") == "failed" else [f"it ended {body.get('outcome')!r}, not failed"]
    if REASON not in text:
        problems.append(f"its reason does not hold {REASON}")
    if rec is not None:
        if not ls.names(text, rec["name"]):
            problems.append(f"its reason does not name {rec['name']}")
        if not names_version(text, rec["name"], rec["version"]):
            problems.append(f"its reason does not name version {rec['version']}")
    if problems:
        problems.append(f"it says {text[:600]!r}")
    return problems


def open_questions(w):
    return [q for q in w.node_info(NODE).get("questions") or [] if q.get("open")]


def blocked_question(w):
    """The node's one open question, once it is blocked."""
    def blocked():
        qs = open_questions(w)
        return qs[0] if w.node_info(NODE).get("state") == "blocked" and len(qs) == 1 else None
    return ls.wait(f"{NODE} blocked with one open question", blocked, WAIT)


def question_text(w, q):
    try:
        full = w.api.question(w.job_id, q.get("question"))
    except AssertionError:
        full = None
    return json.dumps([q, full], ensure_ascii=False)


def answer_retry(w):
    """The owner's `retry` to the node's open question, and the end of the attempt it starts."""
    q = blocked_question(w)
    n = len(attempts(w))
    w.api.answer(w.job_id, q.get("question"), "retry")
    ls.wait(f"attempt {n + 1} of {NODE}", lambda: len(attempts(w)) > n, WAIT)
    return last_failure(w, n + 1)


def new_job_naming(w, rec):
    """A new job of `pa` that needs `rec`: drome's answer for it."""
    name = rec["name"]
    if rec["kind"] == "Model":
        spec = {"model": name, "tools": []}
    elif rec["kind"] == "Tool":
        spec = {"model": ls.model(w, PA), "tools": [name]}
    else:
        spec = {"model": ls.model(w, PA), "tools": [], "agora": [name]}
    return ex.submit(w, ex.job_doc(w, "jw-new", PA, [(NODE, spec)]))
