# SPDX-License-Identifier: Apache-2.0
"""Area 5.29's support: the one `delete` of every registered kind (BEHAVIOUR-SPECS.md, 5.29;
ARCHITECTURE.md, "What drome holds, from areas 5.28 to 5.30").

- **The delete**, through each of the four surfaces (support/listings.py): `DELETE
  /v0/objects/<kind>/<name>?project=`, `drome delete <kind> <name> [--project <p>]`, the tool
  `delete` with `kind`, `name` and `project`, and the client's `delete(kind, name, project=None)`.
  The owner, a member of several projects, names the object's project; `member-1` names none.
- **What a project holds** is kept by name: {"kind", "name", "project", "versions", "live",
  "ended", "apply", "ready"}. `apply` declares its next version, as the owner; `ready` makes it
  deletable again after that, which only a Schedule needs: one applied again is active, and is
  cancelled before its next delete (FS-851). `ended` gives, for each version a delete ended, the
  wall clock just before that delete was asked and just after it answered: a version keeps the mark
  of the delete that ended it (FS-845).
- **The ten kinds.** A Model on the scenario's test model server; a Tool at an endpoint nobody
  calls; a Check that passes every output; a Policy naming the owner its approver; a Secret whose
  each version is a value of the scenario's own; a Conversation naming no endpoint, so on drome's
  own agora; a Role and a Template that nothing names; a Dataset filled as area 5.22's is; and a
  Schedule of area 5.28's support, cancelled.
- **What a delete round keeps**, for the Thens of BS-833: the answer, the object's latest version
  just before it, each version read just after it, and the listings without `all` and with it.
- **"A search of drome's state, its store and its logs"** reads every file under drome's state
  directory, which holds its store and its job logs, and drome's own log file, for the value in
  each encoding a Secret's is searched for (support/projects.py, encodings).
- **A Conversation's messages** are the owner's posts, each a text of the scenario's own, on
  drome's own agora; at "an agora of its own", a test agora (support/agoras.py), they are `ana`'s,
  posted at the service itself, which is then stopped. "The agora answers as erased" is read at
  drome's own agora as drome's participant, with the token drome keeps in `<state>/agora-token`
  and the port its `agora serve` listens at, of the conversation `<project>/<name>` (ARCHITECTURE.md,
  "The agora, from areas 10.9 to 10.11").
- **A started Tool's state** is kept in drome's state folder (ARCHITECTURE.md, "`/state`"). The
  steps read what the call's record says it left, `stateBytes` (FS-839), and what appeared at the
  call in a folder of drome's state whose name holds `state`: `tool-state` (ARCHITECTURE.md, "What
  a delete answers", specs-fixes-16-v3). "No state is on drome's host" is that nothing of it is left. The
  started test tool answers a call of the scenario's name, `st`, as one of its `probe`
  (doubles/mcptool.c, `tool=`).
"""
import copy
import json
import secrets
import string
from pathlib import Path
from urllib.parse import quote

from support import agora as ag
from support import agoras as av
from support import dataset_deletes as dd
from support import exports as ex
from support import ext_tools as xt
from support import listings as ls
from support import objects as ob
from support import outside as oa
from support import programs
from support import projects as pj
from support import templates as tp

AREA = "5.29"
OWNER, MEMBER = ls.OWNER, ls.MEMBER
PA = ls.PA
NODE = ls.NODE
KINDS = ("Model", "Tool", "Check", "Policy", "Secret", "Conversation", "Role", "Template", "Dataset", "Schedule")
LEAST_OUTPUT = {"schema": {}, "strength": "schema"}
STATE_CALLER = "caller"     # the program node whose one call leaves the state
TOKEN_FILE = "agora-token"  # where drome keeps its participant's token at its own agora


def state(w):
    s = w.proj.setdefault("object deletes", {})
    if not s:
        s.update(objects={}, last=None, rounds=[], deletes={}, before={})
    return s


def require(w):
    ls.require(w, AREA)


# --- what a project holds


def keep(w, kind, name, project, apply, ready=None, versions=()):
    rec = {"kind": kind, "name": name, "project": project, "versions": list(versions), "live": list(versions),
           "ended": {}, "apply": apply, "ready": ready}
    s = state(w)
    s["objects"][name] = rec
    s["last"] = name
    return rec


def obj(w, name):
    got = state(w)["objects"].get(name)
    if got is None:
        raise AssertionError(f"the scenario put no object {name} in a project: {sorted(state(w)['objects'])}")
    return got


def last(w):
    """The object the scenario's last Given put in a project: "it". A Model of area 5.17's step
    (steps/objects.py) is taken from what that step kept."""
    s = state(w)
    held = ob.state(w)["held"]
    if held:
        (project, name), kind = list(held.items())[-1]
        if name not in s["objects"] and kind == "Model":
            versions = [1, 2]
            adopt_model(w, project, name, versions)
    if s["last"] is None:
        raise AssertionError("the scenario put no object in a project before this step")
    return s["objects"][s["last"]]


def apply_next(w, rec):
    """The object's next version, declared by the owner."""
    version = rec["apply"]((rec["versions"][-1] if rec["versions"] else 0) + 1)
    rec["versions"].append(version)
    rec["live"].append(version)
    return version


def version_of(o, manifest):
    return (o or {}).get("version") or manifest["metadata"]["version"]


def manifest_applier(w, build):
    """`build(version)` gives the manifest; it is declared by the owner, and drome must register it."""
    def apply(version):
        m = build(version)
        return version_of(pj.registered(w, pj.OWNER, m), m)
    return apply


def hold(w, kind, name, project, build, count=2, ready=None):
    rec = keep(w, kind, name, project, manifest_applier(w, build), ready)
    for _ in range(count):
        apply_next(w, rec)
    return rec


def adopt_model(w, project, name, versions):
    def build(version):
        return ob.model_manifest(w, name, project, version)
    return keep(w, "Model", name, project, manifest_applier(w, build), versions=versions)


def hold_model(w, project, name, count=2):
    ob.ensure_project(w, project)
    for v in range(1, count + 1):
        ob.hold(w, ob.model_manifest(w, name, project, v))
    return adopt_model(w, project, name, list(range(1, count + 1)))


def hold_tool(w, project, name):
    return hold(w, "Tool", name, project, lambda v: pj.tool(w, name, project, v, declared=True))


def check_build(w, project, name):
    def build(version):
        m = ob.check_manifest(w, name, project)
        m["metadata"]["version"] = version
        return m
    return build


def hold_check(w, project, name):
    return hold(w, "Check", name, project, check_build(w, project, name))


def policy_build(w, project, name):
    def build(version):
        spec = {"approvers": [w.me()]}
        if w.channel:
            spec["notify"] = w.channel
        return {"apiVersion": "drome/v0", "kind": "Policy",
                "metadata": {"name": name, "version": version, "project": project}, "spec": spec}
    return build


def hold_policy(w, project, name, count=2):
    w.ensure_channel()
    return hold(w, "Policy", name, project, policy_build(w, project, name), count)


def random_value(n):
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(n))


def hold_secret(w, project, name, chars=32):
    values = state(w).setdefault("values", {}).setdefault(name, {})

    def build(version):
        values[version] = random_value(chars)
        m = pj.secret(w, name, project, values[version])
        m["metadata"]["version"] = version
        return m
    return hold(w, "Secret", name, project, build)


def hold_conversation(w, project, name):
    av.require(w, "10.10")

    def build(version):
        return av.conversation_manifest(name, version, project, av.INTERNAL)
    return hold(w, "Conversation", name, project, build, count=1)


def hold_role(w, project, name):
    def build(version):
        return {"apiVersion": "drome/v0", "kind": "Role",
                "metadata": {"name": name, "version": version, "project": project},
                "spec": {"description": "The reusable part of an agent of a behaviour test of drome.",
                         "instructions": "Answer what you are asked.",
                         "output": copy.deepcopy(LEAST_OUTPUT)}}
    return hold(w, "Role", name, project, build)


def hold_template(w, project, name):
    if w.project is None:
        w.project = "default"   # the harness's own check and model, the owner being of several projects
    tp.prepare(w)
    pj.ensure_accept(w, project)
    spec = tp.template_spec(w, "survey ${spec}")

    def build(version):
        return {"apiVersion": "drome/v0", "kind": "Template",
                "metadata": {"name": name, "version": version, "project": project}, "spec": copy.deepcopy(spec)}
    return hold(w, "Template", name, project, build)


def hold_dataset(w, project, name, items, versions):
    s = dd.background(w, name, items, versions, project=project)

    def apply(version):
        m = copy.deepcopy(s["manifest"])
        m["metadata"]["version"] = version
        if project is not None:
            m["metadata"]["project"] = project
        w.dataset_versions[name] = version
        return version_of(pj.registered(w, pj.OWNER, m), m)
    return keep(w, "Dataset", name, project or "default", apply,
                versions=[s["manifest"]["metadata"]["version"]])


def hold_schedule(w, project, name, cancelled=True):
    ls.members(w)
    rec = ls.apply_schedule(w, name, project)
    if cancelled:
        ls.cancel_schedule(w, name)

    def apply(version):
        return ls.apply_schedule(w, name, project)["versions"][-1]
    return keep(w, "Schedule", name, project, apply, ready=lambda: ls.cancel_schedule(w, name),
                versions=list(rec["versions"]))


# --- the delete


def delete(w, who, surface, kind, name, project=None):
    """`who` deletes the `kind` `name` through `surface`: what it answered, kept as the scenario's
    last delete and as area 5.22's, whose "the delete is refused" reads it."""
    got = ls.call(w, who, surface, AREA, "delete",
                  api=("DELETE", f"/v0/objects/{quote(kind, safe='')}/{quote(name, safe='')}"
                                 f"{ls.query(project=project)}"),
                  cli=[kind, name] + ls.flags(project=project),
                  arguments=ls.given(kind=kind, name=name, project=project),
                  lib=((kind, name), ls.given(project=project)))
    got.update(kind=kind, name=name, project=project)
    state(w)["deletes"].setdefault(name, []).append(got)
    state(w)["last delete"] = got
    d = dd.state(w)
    d["asked at"], d["answered at"] = got["asked"], got["answered"]
    d.setdefault("deletes", []).append(got)
    rec = state(w)["objects"].get(name)
    if rec is not None and rec["kind"] == kind and not got["refused"]:
        for v in rec["live"]:
            rec["ended"][v] = (got["asked"], got["answered"])
        rec["live"] = []
    if kind == "Project":
        project_asked(w, name, got)
    return got


def project_asked(w, name, got):
    """A delete of the Project `name` (FS-981): the version the harness last declared it at is kept,
    its latest; and once drome has deleted it the harness holds it no longer, so that no later step
    declares it again as a tool or a member is added (World.synced)."""
    held = w.project_declared.get(name)
    s = state(w).setdefault("projects", {}).setdefault(name, {"latest": None, "window": None})
    if held:
        s["latest"] = held[0]
    if not got["refused"]:
        s["window"] = (got["asked"], got["answered"])
        for kept in (w.project_declared, w.project_specs, w.project_extra):
            kept.pop(name, None)
        pj.state(w).get("accepts", set()).discard(name)
    return s


def project_deleted(w, name):
    """What the scenario's deletes of the Project `name` left: {"latest", "window"}, the window that
    of the delete drome made, or None."""
    got = state(w).get("projects", {}).get(name)
    if got is None:
        raise AssertionError(f"the scenario asked for no delete of the Project {name}")
    return got


def delete_held(w, who, surface, rec):
    project = rec["project"] if who == OWNER else None
    return delete(w, who, surface, rec["kind"], rec["name"], project)


def deletes_of(w, name):
    got = state(w)["deletes"].get(name)
    if not got:
        raise AssertionError(f"the scenario asked for no delete of {name}")
    return got


def last_delete(w):
    got = state(w).get("last delete")
    if got is None:
        raise AssertionError("no delete was asked for before this step")
    return got


def made(w, got):
    if got["refused"]:
        raise AssertionError(f"drome refused the delete of the {got['kind']} {got['name']} through "
                             f"{got['surface']}: {ls.text_of(got)[:400]}")
    return got["answer"]


def read(w, rec, version=None):
    """drome's read of the object, as the owner: {"refused", "answer"}."""
    return ls.read_as_owner(w, rec["kind"], rec["name"], version, rec["project"])


def listed(w, rec, all_):
    """The object's entry in the owner's listing of its project, or None."""
    got = ls.list_objects(w, OWNER, ls.API, project=rec["project"], all_=all_, area=AREA)
    return ls.entry_of(ls.entries(got), rec["kind"], rec["name"], rec["project"])


def delete_round(w, rec, surface):
    """One delete of BS-833, by the owner, with what is read just after it."""
    latest = rec["versions"][-1]
    got = delete_held(w, OWNER, surface, rec)
    out = {"surface": surface, "got": got, "latest": latest, "versions": list(rec["versions"]),
           "ended": dict(rec["ended"])}
    if not got["refused"]:
        out["reads"] = {v: read(w, rec, v) for v in rec["versions"]}
        out["plain"], out["all"] = listed(w, rec, False), listed(w, rec, True)
    state(w)["rounds"].append(out)
    return out


def marked_problems(what, answer, window):
    if answer["refused"] or not isinstance(answer["answer"], dict):
        return [f"{what} is refused: {json.dumps(answer['answer'])[:300]}"]
    return ls.deleted_problems(what, answer["answer"].get("deleted"), window)


def times_in(value, out=None):
    """Every string of `value` that reads as a time, with the seconds it names."""
    out = [] if out is None else out
    if isinstance(value, dict):
        for v in value.values():
            times_in(v, out)
    elif isinstance(value, list):
        for v in value:
            times_in(v, out)
    elif isinstance(value, str) and len(value) >= 16 and value[:4].isdigit():
        try:
            out.append((value, ls.moment(value)))
        except AssertionError:
            pass
    return out


def answer_problems(got, kind, name, latest):
    """What keeps a delete's answer from naming the object, its kind, its latest version and the
    time."""
    doc = made_or_none(got)
    if doc is None:
        return [f"it was refused: {ls.text_of(got)[:300]}"]
    problems = [f"its {k} is {doc.get(k)!r}, not {v!r}" for k, v in (("kind", kind), ("name", name),
                                                                    ("version", latest)) if doc.get(k) != v]
    near = [t for t, at in times_in(doc) if got["asked"] - ls.SLACK <= at <= got["answered"] + ls.SLACK]
    if not near:
        problems.append(f"it names no time between when it was asked and answered: {times_in(doc)}")
    return problems


def made_or_none(got):
    return None if got["refused"] or not isinstance(got["answer"], dict) else got["answer"]


# --- BS-834: what a Dataset no longer has


def raw_status(w, method, path):
    from support import sockets
    got = sockets.request(w.drome.socket, method, path)
    return getattr(got, "status", None), got


def mcp_tools(w, who=OWNER):
    from support import frontdoor
    server = frontdoor.Mcp([*oa.prefix(w, who), "--socket", str(w.drome.socket), "mcp"])
    try:
        server.start()
        return sorted(server.tools or {})
    finally:
        server.stop()


# --- BS-835 and BS-836: in use, and named by nothing new


def project_names_policy(w, project, policy):
    """`project`, declared again with `policy` as its policy, its members kept."""
    held = w.project_specs.get(project) or {}
    user = oa.user_of(MEMBER)
    members = [(m["principal"], m["kinds"], m["tools"]) for m in held.get("members", [])[1:]] or [
        (user, ls.MEMBER_KINDS, ["*"])]
    extra = dict({k: v for k, v in held.items() if k != "members"}, policy=policy)
    ls.registered_project(w, project, pj.set_project(w, project, members=members, extra=extra))


def naming_node(w, ref):
    """A program node whose output contract names the Check `ref`."""
    spec = ex.program(w, programs.done())
    spec["output"] = {"checks": [ref], "strength": "executable"}
    return spec


def job_naming(w, name, project, ref):
    return ex.job_doc(w, name, project, [(NODE, naming_node(w, ref))])


def schedule_naming(w, name, project, ref):
    job = job_naming(w, f"job-of-{name}", project, ref)["spec"]
    return {"apiVersion": "drome/v0", "kind": "Schedule",
            "metadata": {"name": name, "version": 1, "project": project},
            "spec": {"trigger": {"manual": True}, "job": job, "budget": dict(ls.BUDGET)}}


def apply_as_member(w, manifest):
    """`member-1`'s apply of one manifest: drome's answer for it, whatever it is."""
    w.ensure_channel()
    pj.ensure_accept(w, manifest["metadata"]["project"])
    return pj.apply_as(w, oa.user_of(MEMBER), [manifest])[0]


# --- BS-837: a Secret's values


def searched(w):
    """What a search reads: drome's state directory, and its own log."""
    return [Path(w.drome.state), Path(w.drome.log_path)]


def files_holding(w, needles):
    """{needle: [file]} for each of `needles` found in a file drome keeps."""
    out = {}
    for root in searched(w):
        paths = [root] if root.is_file() else [p for p in sorted(root.rglob("*")) if p.is_file()]
        for p in paths:
            try:
                data = p.read_bytes()
            except OSError:
                continue
            for needle in needles:
                if needle.encode() in data:
                    out.setdefault(needle, []).append(str(p))
    return out


def value_encodings(w, name):
    values = state(w).get("values", {}).get(name)
    if not values:
        raise AssertionError(f"the scenario gave the Secret {name} no value")
    return {v: pj.encodings(value) for v, value in values.items()}


# --- BS-838: a Conversation's messages


def message_texts(name, n):
    return [f"message {i} of {name} {programs.nonce()}" for i in range(1, n + 1)]


def conversation_on_own_agora(w, name, n):
    """`name`, naming no endpoint, with `n` messages the owner posted."""
    av.on_own_agora(w, name)
    project = ag.of_conversation(w, name)["project"]
    texts = message_texts(name, n)
    w.api.join(name)
    seqs = [w.api.post(name, t).get("seq") for t in texts]
    rec = keep(w, "Conversation", name, project, None, versions=list(ag.of_conversation(w, name)["versions"]))
    rec.update(texts=texts, seqs=seqs, own=True, token=own_token(w), port=own_port(w))
    return rec


def conversation_on_stopped_agora(w, name, n):
    """`name` at a test agora, with `n` messages `ana` posted there; the agora is then stopped."""
    svc = av.on_test_agora(w, name)
    project = ag.of_conversation(w, name)["project"]
    texts = message_texts(name, n)
    seqs = [av.posted(svc, av.ANA, name, t) for t in texts]
    endpoint = av.proxied(svc)
    av.stop_test_agora(w)
    rec = keep(w, "Conversation", name, project, None, versions=list(ag.of_conversation(w, name)["versions"]))
    rec.update(texts=texts, seqs=seqs, own=False, endpoint=endpoint)
    return rec


def own_token(w):
    path = Path(w.drome.state) / TOKEN_FILE
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError as e:
        raise AssertionError(f"drome's token at its own agora cannot be read from {path}: {e}") from None


def own_port(w):
    ports = sorted(av.own_agora_ports(w))
    if len(ports) != 1:
        raise AssertionError(f"drome's own agora listens at {ports}, not at one port")
    return ports[0]


def own_agora_messages(w, rec):
    """The messages of the conversation at drome's own agora, read as drome's participant."""
    caller = av.Caller(f"http://127.0.0.1:{rec['port']}{av.PATHS[0]}", timeout=av.CALL_WAIT,
                       authorization=f"Bearer {rec['token']}")
    got = caller.tool("messages", {"conversation": f"{rec['project']}/{rec['name']}", "after": 0})
    msgs = (got.get("structured") or {}).get("messages")
    if got["status"] != 200 or not isinstance(msgs, list):
        raise AssertionError(f"drome's own agora answered the read of {rec['project']}/{rec['name']} "
                             f"{av.said(got)}, not its messages")
    return msgs


# --- BS-839: approvals, and a started Tool's state


def approvals(w, all_=False):
    """The approvals as the owner reads them through the client, with `all` or without: a list."""
    got = ob.client_call(w, OWNER, "approvals", **ls.given(all=all_))
    if got["refused"]:
        raise AssertionError(f"drome refused the owner's read of the approvals: {json.dumps(got['answer'])[:300]}")
    return ex.approvals(got["answer"])


def approve_outside_model(w, name, project):
    """The outside Model `name`, registered by the owner and approved for `project`."""
    oa.ensure_projects(w)
    if w.project is None:
        w.project = "default"   # the owner is now a member of several projects (World.qualify)
    o = ex.mark_model_outside(w, name)
    held = read_any(w, "Model", name)
    w.api.approve("Model", name, o["version"], project)

    def apply(version):
        m = w.model_manifest(name)
        m["spec"]["outside"] = True
        return version_of(pj.registered(w, pj.OWNER, m), m)
    return keep(w, "Model", name, held.get("project") or pj.SHARED, apply, versions=[o["version"]])


def read_any(w, kind, name):
    """drome's read of an object the harness registered, naming no project: its answer."""
    got = ob.client_call(w, OWNER, "object", kind, name)
    if got["refused"] or not isinstance(got["answer"], dict):
        raise AssertionError(f"drome refused the owner's read of the {kind} {name}: "
                             f"{json.dumps(got['answer'])[:300]}")
    return got["answer"]


def state_entries(w):
    """What drome keeps of started Tools' state: every entry of a folder of drome's state directory
    whose name holds `state` (as built, `tool-state`, one image and its last opening for each key)."""
    out = set()
    for root in Path(w.drome.state).iterdir():
        if root.is_dir() and "state" in root.name:
            out.update(str(p) for p in root.iterdir())
    return out


def left_bytes(w, node):
    """The `stateBytes` the records of `node`'s calls give (FS-839)."""
    log = w.log()
    mine = {a.get("attempt") for a in log.attempts_of(node)}
    return [r["body"]["stateBytes"] for r in log.records
            if isinstance(r.get("body"), dict) and "stateBytes" in r["body"]
            and any(str(r["body"].get(k, "")).startswith(tuple(mine)) for k in ("attempt", "call"))]


def started_tool_with_state(w, name, kib):
    """The started test tool `name`, one call of which left `kib` KiB under one state key: it
    appends that many bytes to /state/log and answers an error, so that its state is kept."""
    if w.project is None and len(w.project_specs) > 1:
        w.project = "default"
    size = kib * 1024
    before = state_entries(w)
    xt.started_tool(w, name, "10.3", options={"tool": name, "state": 1, "state_bytes": size, "error_always": 1},
                    state_mib=1)
    xt.program_node(w, STATE_CALLER, [name])
    xt.set_script(w, STATE_CALLER, xt.calls_script(STATE_CALLER, [(name, {"id": "kept"})]))
    xt.run_programs(w, [STATE_CALLER])
    # The job must have its outcome, or its Tool is in use (FS-846): the harness holds the decision
    # of the contract of every job it submits (World.hold_decisions), and lets this one go.
    for job in sorted(w.held_jobs):
        w.hold_acceptance(job, release=True)
    if w.job_id:
        ls.wait(f"the outcome of the job whose node called {name}", lambda: ls.final(w, w.job_id))
    left = sorted(state_entries(w) - before)
    kept = left_bytes(w, STATE_CALLER)
    if not left or size not in kept:
        raise AssertionError(f"one call of {name} left the state {left} under drome's state, its records "
                             f"giving {kept} bytes, not {size}; {xt.answers(w, STATE_CALLER)}; "
                             f"{xt.op.node_story(w, STATE_CALLER)}")
    held = read_any(w, "Tool", name)
    rec = keep(w, "Tool", name, held.get("project") or pj.SHARED, None, versions=[held.get("version")])
    rec.update(state_entries=left, state_before=before)
    return rec
