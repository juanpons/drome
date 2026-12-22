# SPDX-License-Identifier: Apache-2.0
"""Area 6.1's support: Projects, who is a member of them, and the jobs, tools and secrets declared
into them (BEHAVIOUR-SPECS.md, 6.1; ARCHITECTURE.md, "drome's API, from area 6.1").

- **Who is who.** The tests' own user is the owner, as everywhere. `sa` and `person-1` are users on
  drome-ci in the group `drome`, as in the earlier areas (support/answerers.py); drome is started
  with `--owner <the tests' user>` for a scenario that has one of them act, so that they are
  members of what the owner declares and no owner.
- **A Project is declared by the owner**, `apply` of a `Project` object. Its members are Unix users,
  each with the kinds they may declare and the tools their jobs may use; the owner is always one,
  of every kind but Project, so that it may declare into the project with a `metadata.project`.
- **A member that may use every tool** is listed with every tool registered, since SCHEMA.yaml's
  `tools` lists references and has no wildcard; the Project is declared again, a version more, when
  another tool is registered (World.synced). The same holds for the members of the earlier areas,
  which `World.members_with` declares as Projects once drome builds this area.
- **A job of this area** is one node, `n1`, that is a program or an agent on a test model priced
  per response (support/budget.py, price()); its project is its `metadata.project`, and its
  acceptance contract's Check is declared into that project first, since a name resolves in the
  object's own project and then in `shared`.
- **What drome did** is read from the job log, as in the earlier areas: the `admitted` record for
  the project's period, the `intent`, `closing` and `catalogue` records of its calls, the `abandoned`
  record of a job stopped by the project's budget.
- **The owner's policy** is the Policy `owner` of `shared`, applied by the owner and in force with
  no restart (FS-961, batch fixes-20): a step that gives the owner's policy applies its next
  version, and drome is started with no option naming it.
"""
import copy
import json
import secrets
import string
import time

from doubles import control
from doubles.common import plain
from support import answerers, budget as bd, frontdoor, programs, server_calls
from support.records import Log
from support.world import ACCEPT, ACCEPT_MEASURED, ACCEPT_PASSES, RUNNING, TRUSTED_SOURCE

OWNER = "owner"
SHARED = "shared"
OWNER_POLICY = "owner"  # the owner's policy is the Policy of this name in `shared` (FS-961)
SA, OUTSIDER = answerers.SCHEDULING_AGENT, answerers.PERSON_1
PERIOD_SECONDS = 3600  # a period of the project's budget: far longer than a scenario, so that none turns by itself
CAP_USD = 1.0          # what the project's jobs may spend together in a period
COST_USD = 0.60        # what a response of the models of BS-220 costs: two of them reach the cap, one does not
ENDED_WAIT = 120.0     # the longest a job is waited for to end
SINK = "probe-sink"    # a double whose endpoint the tools nobody calls name
NODE = "n1"


def state(w):
    return w.proj


def require(w):
    """Projects are built, or the step fails as not implemented: drome's build says so."""
    if not w.projects_built():
        raise AssertionError("not implemented: drome's build does not list area 6.1, whose Projects "
                             "hold every object")


# --- the Projects: who belongs to them


def member(principal, kinds, tools):
    """A member's entry: the kinds it may declare, never Project (only the owner declares one), and
    the tools its jobs may use."""
    return {"principal": principal, "kinds": [k for k in kinds if k != "Project"],
            "tools": list(tools)}


def owner_member(w):
    return member(w.me(), frontdoor.kinds(), ["*"])


def listed(spec, tools):
    """`spec` with every member that listed "*" listing the tools there are instead."""
    spec = copy.deepcopy(spec)
    for m in spec["members"]:
        if "*" in m["tools"]:
            m["tools"] = sorted({t for t in m["tools"] if t != "*"} | set(tools))
    return spec


def specs_of(w):
    """Every Project as it should now be declared: those of the members the earlier areas give
    callers (`default` unless the entry names another project, with the owner first), the policy
    of `default`, and the Projects the steps of this area declared."""
    tools = w.tool_names()
    by_project = {}
    for user, entry in w.members.items():
        by_project.setdefault(entry.get("project") or "default", []).append((user, entry))
    out = {}
    for project, entries in by_project.items():
        members = [member(user, e["kinds"], e["tools"]) for user, e in entries]
        if project == "default":
            members.insert(0, owner_member(w))
        out[project] = {"members": members}
    for project, extra in w.project_extra.items():
        out.setdefault(project, {"members": [owner_member(w)]}).update(copy.deepcopy(extra))
    for project, spec in w.project_specs.items():
        out[project] = spec
    return {project: listed(spec, tools) for project, spec in out.items()}


def declare(w, name, spec):
    """The Project `name` as `spec`, declared by the owner as its next version: drome's answer,
    whatever it is, or None when it already holds exactly that."""
    held = w.project_declared.get(name)
    if held and held[1] == spec:
        return None
    manifest = {"apiVersion": "drome/v0", "kind": "Project",
                "metadata": {"name": name, "version": (held[0] if held else 0) + 1},
                "spec": copy.deepcopy(spec)}
    answer = apply_as(w, OWNER, [manifest])[0]
    if answer.get("outcome") == "registered":
        w.project_declared[name] = (answer.get("version") or manifest["metadata"]["version"],
                                    copy.deepcopy(spec))
    return answer


def declare_all(w):
    """Every Project that is not as it should be, declared; drome must admit each."""
    for name, spec in specs_of(w).items():
        answer = declare(w, name, spec)
        if answer is not None and answer.get("outcome") != "registered":
            raise AssertionError(f"drome answered Project {name} {answer.get('outcome')!r}, not "
                                 f"'registered': {answer.get('reasons')}")


def ensure_owner(w):
    """drome started with `--owner`, once, before it is given anything that depends on who is the
    owner: the other callers are members and no owner."""
    if not w.owner_mode:
        w.owner_mode = True
        w.reconfigure(channel=w.with_channel, agent=w.agent, expiry=w.with_expiry)


def set_project(w, name, members=(), extra=None, as_owner_only=False):
    """The Project `name`, with the owner and `members`, [(user, kinds, tools)], and whatever else
    `extra` declares of it. Returns drome's answer, refused or not: a Project drome refused is not
    kept, and what it held before still stands. With `as_owner_only`, drome is not started with
    `--owner`, as no caller but the tests' own acts."""
    require(w)
    if not as_owner_only:
        ensure_owner(w)
    spec = {"members": [owner_member(w)] + [member(*m) for m in members]}
    spec.update(copy.deepcopy(extra or {}))
    before = w.project_specs.get(name)
    w.project_specs[name] = spec
    answer = declare(w, name, listed(spec, w.tool_names()))
    if answer is not None and answer.get("outcome") != "registered":
        if before is None:
            del w.project_specs[name]
        else:
            w.project_specs[name] = before
    return answer


def project_answer(w, name):
    """What the client answers for the Project, as plain data."""
    return w.api.project(name)


# --- declaring as someone


def apply_as(w, user, manifests):
    """`manifests` applied by `user`, the owner being the tests' own user: one object per manifest,
    whatever the outcome. A refusal of the whole call is the refusal of each manifest, as the
    answer of a caller that is no member is; each such object keeps the refusal's `status` too."""
    status = None
    if user == OWNER:
        drome = w.api.drome
        try:
            answer = plain(w.api.raw.apply(manifests))
        except drome.Refused as e:
            answer, status = {"error": e.error, "reasons": plain(e.reasons)}, getattr(e, "status", None)
        except drome.NotReachable as e:
            raise AssertionError(f"drome not reachable: apply(): {e}") from None
    else:
        got = answerers.call(w.drome.socket, user, "apply", manifests)
        if "refused" in got:
            r = got["refused"]
            answer, status = {"error": r.get("error"), "reasons": r.get("reasons")}, r.get("status")
        else:
            answer = got["ok"]
    objects = frontdoor.as_objects(answer, manifests)
    if "error" in answer and status is not None:
        objects = [dict(o, status=status) for o in objects]
    return objects


def registered(w, user, manifest):
    """The object `manifest` is, declared by `user`; drome must register it."""
    o = apply_as(w, user, [manifest])[0]
    if o.get("outcome") != "registered":
        raise AssertionError(f"drome answered {manifest['kind']} {manifest['metadata']['name']} "
                             f"{o.get('outcome')!r}, not 'registered': {o.get('reasons')}")
    return o


def owner_policy(w, spec):
    """The owner's policy as `spec`: the next version of the Policy `owner` of `shared`, applied by
    the owner, drome not restarted (FS-961). It names the base policy's channel, as every policy
    the harness declares does, unless `spec` names one. drome must register it; returns its
    version."""
    require(w)
    w.ensure_channel()
    spec = copy.deepcopy(spec)
    if w.channel and "notify" not in spec:
        spec["notify"] = w.channel
    version = state(w).get("owner_policy_version", 0) + 1
    registered(w, OWNER, {"apiVersion": "drome/v0", "kind": "Policy",
                          "metadata": {"name": OWNER_POLICY, "version": version, "project": SHARED},
                          "spec": spec})
    state(w)["owner_policy_version"] = version
    return version


def reasons_text(answer):
    return json.dumps(answer.get("reasons"), ensure_ascii=False)


def refused_with(answer, what, *tokens):
    """The answer is a refusal with reasons, naming each of `tokens`."""
    assert answer.get("outcome") == "refused" and answer.get("reasons"), (
        f"drome answered {what} {answer.get('outcome')!r}, with the reasons {answer.get('reasons')!r}; "
        "the scenario expects it refused, with a reason")
    text = reasons_text(answer).lower()
    missing = [t for t in tokens if t.lower() not in text]
    assert not missing, (f"drome refused {what} with the reasons {answer.get('reasons')!r}, which do "
                         f"not name {missing}")


# --- what a project holds


def tool(w, name, project, version=1, declared=False):
    """A Tool manifest of `project`, that no one calls: its endpoint is a double's, never used.
    `declared`, it declares its description and parameters, so drome need not find `name` in the
    double's tools/list, which lists only its own name (BS-216; FS-642). It lists one call of
    its own name (area 11.1)."""
    if SINK not in w.doubles:
        w.doubles[SINK] = control.probe(SINK)
    spec = {"class": "reads", "endpoint": w.doubles[SINK].endpoint}
    if "2.5" in w.areas_built():
        spec["source"] = dict(TRUSTED_SOURCE)
    if declared:
        w.declare_definition(spec)
    return {"apiVersion": "drome/v0", "kind": "Tool",
            "metadata": {"name": name, "version": version, "project": project},
            "spec": server_calls.listed(spec, name)}


def secret(w, name, project, value):
    return {"apiVersion": "drome/v0", "kind": "Secret",
            "metadata": {"name": name, "version": 1, "project": project}, "spec": {"value": value}}


def random_value():
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(64))


def encodings(value):
    raw = value.encode()
    import base64
    return [value, base64.b64encode(raw).decode(), raw.hex(), raw.hex().upper()]


# --- jobs


def program_node(w, script=None, tools=()):
    return {"program": {"image": w.program_image(), "script": script or programs.done()},
            "tools": list(tools)}


def agent_node(model):
    return {"model": model, "tools": []}


def ensure_accept(w, project):
    """The Check every job's contract names, declared into `project`: a name resolves in the
    object's own project and then in `shared`."""
    done = state(w).setdefault("accepts", set())
    if project in done:
        return
    w.checks[ACCEPT] = ACCEPT_PASSES
    w.check_specs.setdefault(ACCEPT, dict(ACCEPT_MEASURED))
    manifest = w.check_manifest(ACCEPT)
    manifest["metadata"].update(version=1, project=project)
    registered(w, OWNER, manifest)
    done.add(project)


def submit(w, user, name, project, spec, model=None, policy=None, inputs=None):
    """The job `name`, of one node, declared into `project` by `user`: drome's answer for it, kept
    with the job's id, if it has one, under the job's name. With `policy`, the job names that
    Policy; with `inputs`, its node declares them, as SCHEMA.yaml's inputs."""
    ensure_accept(w, project)
    w.ensure_channel()
    manifest = w.job_doc(name, [(NODE, spec)], policy=policy, model=model)
    manifest["metadata"]["project"] = project
    if inputs:
        manifest["spec"]["nodes"][0]["inputs"] = copy.deepcopy(inputs)
    answer = apply_as(w, user, [manifest])[0]
    state(w).setdefault("jobs", {})[name] = {"name": name, "project": project, "answer": answer,
                                             "job": answer.get("job"), "model": model}
    return answer


def job_of(w, name):
    got = state(w).get("jobs", {}).get(name)
    if got is None:
        raise AssertionError(f"the scenario submitted no job {name}")
    return got


def log_of(w, name):
    job = job_of(w, name)
    if not job["job"]:
        raise AssertionError(f"{name} was not admitted: drome answered {job['answer'].get('outcome')!r}, "
                             f"{job['answer'].get('reasons')!r}")
    return Log(w.api.view(job=job["job"], show="log")["records"])


def ended(w, name, timeout=ENDED_WAIT):
    """Waits until the node of the job has ended: it was admitted, and is neither waiting to run nor
    running."""
    job = job_of(w, name)
    if not job["job"]:
        raise AssertionError(f"{name} was not admitted: drome answered {job['answer'].get('outcome')!r}, "
                             f"{job['answer'].get('reasons')!r}")
    deadline = time.time() + timeout
    while True:
        info = (((w.api.view(job=job["job"], show="state") or {}).get("nodes") or {}).get(NODE)) or {}
        if info.get("state") not in RUNNING | {None}:
            return info
        if not w.drome.alive():
            raise w.drome.not_reachable(f"drome stopped while {name} ran")
        if time.time() > deadline:
            raise AssertionError(f"the node of {name} had not ended after {timeout:.0f} s")
        time.sleep(0.3)


def priced_model(w, name, usd, final):
    """A test model whose every response costs `usd` and answers `final`, registered into `shared`
    like every model of the harness."""
    bd.price(w, name, usd)
    for model, what, body in w.model_setup:
        if model == name:
            w.doubles[name].control(what, body)
    w.doubles[name].control("script", {"steps": [], "by": "assistant", "final": final,
                                       "cycle": False, "numbered": False, "routes": []})


def period_of(w, name):
    """The period the job's `admitted` record says it is charged to: {"index", "start", "end"}."""
    admitted = log_of(w, name).kind("admitted")
    if not admitted:
        raise AssertionError(f"the log of {name} holds no admitted record")
    period = admitted[0]["body"].get("projectPeriod")
    if not isinstance(period, dict) or not {"index", "start", "end"} <= set(period):
        raise AssertionError(f"the admitted record of {name} has no projectPeriod "
                             f"{{index, start, end}}: {period!r}")
    return period


def span(period):
    """How many seconds a period lasts: its `end` less its `start`, each a number of seconds or an
    RFC 3339 time."""
    from support.records import moment
    start, end = period["start"], period["end"]
    if isinstance(start, str) and isinstance(end, str):
        start, end = moment(start), moment(end)
    if not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
        raise AssertionError(f"a period's start and end are {start!r} and {end!r}, not times")
    return end - start


def hosts_of(answer):
    """The hosts a project's detail logs are on, with each one's count, as client.detail_hosts()
    answers: a list of {"host", "count"}, or a mapping, either under "hosts"."""
    got = plain(answer)
    if isinstance(got, dict) and "hosts" in got:
        got = got["hosts"]
    hosts = {}
    if isinstance(got, dict):
        hosts = {str(h): c for h, c in got.items()}
    elif isinstance(got, list):
        for e in got:
            if isinstance(e, dict) and "host" in e:
                hosts[str(e["host"])] = e.get("count")
            elif isinstance(e, str):
                hosts[e] = None
            else:
                raise AssertionError(f"detail_hosts() answered {answer!r}, with an entry that names no host")
    else:
        raise AssertionError(f"detail_hosts() answered {answer!r}, neither a list of hosts nor a mapping")
    return hosts
