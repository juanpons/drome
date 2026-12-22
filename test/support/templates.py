# SPDX-License-Identifier: Apache-2.0
"""Area 8.2's support: Templates, the jobs and the schedule that name them, and what drome made of
them (BEHAVIOUR-SPECS.md, 8.2; ARCHITECTURE.md, "drome's API, from area 8.2").

- **A Template is applied as any kind**, by the owner — the tests' own user — unless a step says
  another caller declares it: a member of `default` whose `kinds` list `Template`, or the
  scheduling agent, `sa` (area 6.1's World.members_with), as area 8.1's Roles are. Its versions are
  counted here, from 1, and read back with `template(name)`.
- **`price-survey`** declares the parameters `spec`, a string, and `cap`, a number. Its `job` is
  the job the closed areas' steps build (World.job_doc), with one node, `n1`, an agent on `tm`
  that answers at once, whose task is the step's text with its placeholders, and whose cost cap is
  `"${cap}"`, a whole value; the contract is the harness's own, `chk-accept`, registered before
  the Template, since no Job manifest names it for World.apply to see ("For the test session").
  **A Template placing the number `cap` in its task** is `cap-in-task`, the same but for its task,
  "survey for ${cap}".
- **A job naming a Template** is `j1`, declaring `template` and `params` alone, and `policy` when
  its step gives it its own: `policy-j1`, a Policy of `default` that the Template does not name.
- **What drome made** is read from the `admitted` record — `template`, `params`, `made`,
  `costCapUsd`, and the policy it recorded — from the artifact `made` names, the job's spec as
  made, and from view(show='state'); what the job ran, from the requests tm received for its node.
- **`ps1`** is a manual schedule of `default`, declared by the owner and approved by the owner,
  whose job names `price-survey` unpinned; it is fired through the API, `fire(name)`, and each
  firing's job is read as any job is (area 5.8).
"""
import copy
import json
import re

from doubles import tm
from support import answerers
from support import context as ctx
from support import projects as pj
from support import schedules as sch

JOB = "j1"
NODE = "n1"
MODEL = "tm"
OWNER = pj.OWNER
MEMBER = answerers.PERSON_1          # a member of `default` permitted to declare Templates
AGENT = answerers.SCHEDULING_AGENT   # the scheduling agent, `sa`
SURVEY = "price-survey"
CAP_IN_TASK = "cap-in-task"          # BS-329's Template placing the number `cap` in its task
CAP_IN_TASK_TEXT = "survey for ${cap}"
SCHEDULE = "ps1"
PARAMS = {"spec": "string", "cap": "number"}
# What each wrong parameter of BS-329 is rejected for (ARCHITECTURE.md, "Making the job").
MISSING, UNKNOWN, TYPE, NOT_STRING = ("missing-parameter", "unknown-parameter", "parameter-type",
                                      "not-a-string")
PLACEHOLDER = re.compile(r"\$\{([a-z][a-zA-Z0-9]*)\}")


def state(w):
    """What the steps note: each Template's versions as registered, {name: [version, ...]}, the
    callers that declared them, each version's task text, {(name, version): text}, the answer to
    the last Template submitted, under "registration", apart from the answer to the job submitted
    and what its refusal must name, under "answer", so that a Template registered after the job
    never takes its answer's place (BS-330), and the schedule's jobs."""
    s = w.templates
    if not s:
        s.update(versions={}, by={}, tasks={}, specs={}, registration=None, answer=None, expect=None,
                 params=None, template=None, jobs=[])
    return s


def require_built(w, what):
    if "8.2" not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area 8.2, Templates: {what}")


# --- Templates


def template_job(w, task, cap="${cap}"):
    """The job a Template holds: one node, NODE, an agent on tm whose task is `task`, with the
    harness's contract and the cost cap `cap`."""
    doc = w.job_doc(JOB, [(NODE, {"model": MODEL, "task": task})], model=MODEL)
    job = copy.deepcopy(doc["spec"])
    job["budget"]["costCapUsd"] = cap
    return job


def template_spec(w, task, params=None, cap="${cap}", by="the owner"):
    """A Template whose job is template_job(); `by` only words its description, so that each
    version a scenario submits differs from the one before."""
    return {"description": f"A class of task of a behaviour test of drome, written by {by}.",
            "params": {name: {"type": t} for name, t in (params or PARAMS).items()},
            "job": template_job(w, task, cap)}


def spec_of(w, name, version=None):
    """What the scenario registered of `name`, at `version` or its latest: its task and its
    parameters, kept to build a later version that differs only where a step says."""
    s = state(w)
    versions = s["versions"].get(name)
    if not versions:
        raise AssertionError(f"the scenario registered no Template {name}")
    return s["specs"][(name, version or versions[-1])]


def with_task(spec, task):
    """`spec` with its node's task replaced, and nothing else."""
    got = copy.deepcopy(spec)
    got["job"]["nodes"][0]["task"] = task
    return got


def manifest(name, version, spec):
    return {"apiVersion": "drome/v0", "kind": "Template",
            "metadata": {"name": name, "version": version}, "spec": copy.deepcopy(spec)}


def next_version(w, name):
    return (state(w)["versions"].get(name) or [0])[-1] + 1


def prepare(w):
    """What a Template's job needs registered before the Template, since World.apply never sees a
    Job naming it: the base policy's channel, the contract's check and the test model."""
    w.api  # noqa: B018 - drome must be there before anything is set up for it
    w.ensure_channel()
    w.ensure_default_check()
    if MODEL not in w.models:
        w.register_model(MODEL)
    if w.job_name is None:
        w.job_name, w.node_name = JOB, NODE


def submit(w, name, spec, user=OWNER):
    """The next version of the Template `name`, declared by `user`: drome's answer for it, whatever
    it is, kept for the Then steps. A version registered is counted, with its task."""
    s = state(w)
    prepare(w)
    version = next_version(w, name)
    o = pj.apply_as(w, user, [manifest(name, version, spec)])[0]
    s["registration"] = {"user": user, "name": name, "version": version, "object": o}
    if o.get("outcome") == "registered":
        got = o.get("version") or version
        s["versions"].setdefault(name, []).append(got)
        s["by"].setdefault(name, []).append(user)
        s["tasks"][(name, got)] = spec["job"]["nodes"][0]["task"]
        s["specs"][(name, got)] = copy.deepcopy(spec)
    return o


def register(w, name, spec, user=OWNER):
    """The Template, registered: drome must register it."""
    o = submit(w, name, spec, user)
    if o.get("outcome") != "registered":
        built = "" if "8.2" in w.areas_built() else "not implemented: drome's build does not list area 8.2; "
        raise AssertionError(f"{built}drome answered Template {name} {o.get('outcome')!r}, not "
                             f"'registered': {o.get('reasons')}")
    return o


def template_record(w, name):
    """GET /v0/templates/<name>: {"name", "project", "versions": [{"version", "by", "at", "digest"}]}."""
    got = w.api.template(name)
    if not isinstance(got, dict) or not isinstance(got.get("versions"), list):
        raise AssertionError(f"client.template({name}) answered {got!r}, not {{\"name\", \"project\", "
                             "\"versions\": [...]}")
    return got


def user_of(w, who):
    return w.me() if who == OWNER else who


def filled(text, params):
    """`text` with each placeholder replaced by its parameter's text, as drome puts a parameter
    inside text."""
    return PLACEHOLDER.sub(lambda m: str(params[m.group(1)]), text)


# --- a job naming a Template


def job_manifest(w, template, params, policy=None):
    """j1, naming `template` with `params`, and `policy` when it declares its own."""
    spec = {"template": template, "params": copy.deepcopy(params)}
    if policy:
        spec["policy"] = policy
    return {"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": JOB, "version": 1},
            "spec": spec}


def submit_job(w, template, params, policy=False, expect=None, hold=False):
    """j1, submitted by the owner: drome's answer kept, whatever it is. With `policy`, the job's own
    Policy is registered first and named; with `hold`, tm holds its first request until it is let
    go, as World.ensure_applied holds it. A job admitted is told to its doubles."""
    s = state(w)
    prepare(w)
    w.script_model()
    if hold:
        w.doubles[MODEL].control("hold", {"request": 1})
    name = None
    if policy:
        w.policy_of(JOB)
        w.apply([w.policy_manifest()])
        name = w.policy_name()
    m = job_manifest(w, template, params, name)
    got = w.submit([m])[0]
    s["answer"] = {"object": got}
    s["template"] = template
    s["params"] = copy.deepcopy(params)
    s["expect"] = expect
    w.job_id = got.get("job") if got.get("outcome") == "admitted" else None
    if w.job_id:
        w.on_admitted(w.api)
    return got


def admitted_or_fail(w):
    answer = state(w).get("answer") or {}
    o = answer.get("object")
    if o is None:
        raise AssertionError("no job naming a Template was submitted before this step")
    if o.get("outcome") != "admitted" or not w.job_id:
        built = "" if "8.2" in w.areas_built() else "not implemented: drome's build does not list area 8.2; "
        raise AssertionError(f"{built}drome answered the job naming a Template {o.get('outcome')!r}, "
                             f"not admitted, with the reasons {o.get('reasons')!r}")
    return o


# --- what drome made


def bare(ref):
    """A reference without its project: "default/price-survey@1" is "price-survey@1"."""
    return str(ref or "").rsplit("/", 1)[-1]


def name_only(ref):
    return bare(ref).split("@")[0]


def admitted_body(log, job):
    admitted = log.kind("admitted")
    if not admitted:
        raise AssertionError(f"the log of {job} holds no admitted record")
    return admitted[0]["body"]


def made_spec(w, digest, what):
    """The job's spec as made, which `made` names: a JSON object the job's callers may read. A
    whole manifest is taken for its spec."""
    if not isinstance(digest, str) or not digest:
        raise AssertionError(f"{what} records no `made` digest: {digest!r}")
    data = w.api.artifact(digest)
    try:
        doc = json.loads(data)
    except ValueError:
        raise AssertionError(f"the job {what} made, {digest}, is not JSON: {data[:200]!r}") from None
    if isinstance(doc, dict) and isinstance(doc.get("spec"), dict) and "kind" in doc:
        doc = doc["spec"]
    if not isinstance(doc, dict) or not isinstance(doc.get("nodes"), list):
        raise AssertionError(f"the job {what} made, {digest}, is {doc!r}, not a job's spec")
    return doc


def made_task(doc, node=NODE):
    found = [n for n in doc["nodes"] if isinstance(n, dict) and n.get("name") == node]
    if not found:
        raise AssertionError(f"the job as made has no node {node}: "
                             f"{[n.get('name') for n in doc['nodes'] if isinstance(n, dict)]}")
    return found[0].get("task")


def made_problems(body, doc, ref, task):
    """What keeps an admitted record and its job as made from being made from `ref` with the task
    `task`."""
    problems = []
    if bare(body.get("template")) != ref:
        problems.append(f"its admitted record names the Template {body.get('template')!r}, not {ref}")
    got = made_task(doc)
    if got != task:
        problems.append(f"the task of {NODE} as made reads {got!r}, not {task!r}")
    return problems


def policy_named(body):
    """The job's policy as its admitted record names it: the job layer of `policies` once the record
    has one (FS-964, batch fixes-20), the owner layer before it (area 5.2), or `policy` (area 1.2)."""
    layers = body.get("policies") or {}
    return (layers.get("job") if "job" in layers else layers.get("owner")) or body.get("policy")


def cap_problems(body, doc, cap):
    problems = []
    got = (doc.get("budget") or {}).get("costCapUsd")
    if isinstance(got, bool) or not isinstance(got, (int, float)) or got != cap:
        problems.append(f"the job as made has the cost cap {got!r}, not the number {cap}")
    if body.get("costCapUsd") != cap:
        problems.append(f"its admitted record has the cost cap {body.get('costCapUsd')!r}, not {cap}")
    return problems


def policy_problems(body, doc, policy):
    problems = []
    if name_only(doc.get("policy")) != policy:
        problems.append(f"the job as made names the policy {doc.get('policy')!r}, not {policy}")
    if name_only(policy_named(body)) != policy:
        problems.append(f"its admitted record names the policy {policy_named(body)!r}, not {policy}")
    return problems


# --- what tm received


def requests_of(w, node=NODE):
    """The step requests tm received for `node`: those whose `user` is one of its attempts."""
    attempts = {a.get("attempt") for a in w.log().attempts_of(node)} - {None}
    return [e for e in ctx.step_requests(w.doubles[MODEL].received())
            if (e.get("body") or {}).get("user") in attempts]


def texts_of(entry):
    return [tm.text_of(m.get("content")) for m in tm.unmarked(ctx.messages(entry))
            if isinstance(m, dict)]


def carries(entry, text):
    return any(text in t for t in texts_of(entry))


# --- refusals


def reasons_text(o):
    return json.dumps(o.get("reasons"), ensure_ascii=False)


def names_parameter(text, name):
    """Whether `text` names the parameter `name` as a word, by itself or in its path
    `/spec/params/<name>`; the `/spec` every path begins with is not the parameter `spec`."""
    text = re.sub(r"/spec(?=/)", "", text)
    return re.search(rf"(?<![A-Za-z0-9_-]){re.escape(name)}(?![A-Za-z0-9_-])", text) is not None


def rejection_problems(o, name, code):
    """What keeps `o` from being a Job refused naming the parameter `name`, for `code`, with nothing
    of it admitted."""
    if not (o.get("kind") == "Job" and o.get("outcome") == "refused" and o.get("reasons")):
        return (f"drome answered the job {o.get('outcome')!r}, with the reasons {o.get('reasons')!r}; "
                "the scenario expects it refused, with a reason")
    problems = []
    if o.get("job"):
        problems.append(f"it names a job, {o.get('job')}, though nothing of a rejected job is admitted")
    text = reasons_text(o)
    if not names_parameter(text, name):
        problems.append(f"they do not name the parameter {name}")
    if code and code not in text:
        problems.append(f"they do not name {code}")
    if problems:
        return f"drome refused the job with the reasons {o.get('reasons')!r}: {'; '.join(problems)}"
    return None


# --- ps1


def schedule_manifest(w, version, params):
    job = {"template": SURVEY, "params": copy.deepcopy(params)}
    return {"apiVersion": "drome/v0", "kind": "Schedule",
            "metadata": {"name": SCHEDULE, "version": version},
            "spec": {"trigger": {"manual": True}, "job": job,
                     "budget": {"perPeriodUsd": sch.UNLIMITED[0], "periodSeconds": sch.UNLIMITED[1]}}}


def firings(w):
    return sch.read(w, SCHEDULE)["firings"]


def fire(w):
    """ps1 fired through the API; the firing drome decided, which must have run, and its job."""
    before = len(firings(w))
    w.api.fire(SCHEDULE)

    def decided():
        got = firings(w)
        new = got[before:]
        return new[0] if new and new[0].get("outcome") in sch.OUTCOMES else None
    f = sch.poll(decided, sch.WAIT)
    if not f:
        raise AssertionError(f"drome decided no firing of {SCHEDULE} within {sch.WAIT:.0f} s of "
                             f"fire(); its firings are {firings(w)}")
    if f.get("outcome") != "ran":
        raise AssertionError(f"the firing of {SCHEDULE} did not run: it is {f.get('outcome')} for "
                             f"{f.get('reason')!r}, {f.get('detail')!r}")
    return f
