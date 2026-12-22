# SPDX-License-Identifier: Apache-2.0
"""Batch project-delete's support for deleting a Project (BEHAVIOUR-SPECS.md, 5.29, BS-979 to
BS-983; ARCHITECTURE.md, "Deleting a Project and moving an object, for batch project-delete").

- **The delete** is area 5.29's own, of the kind `Project`, naming no project
  (support/object_deletes.py, delete): `drome delete Project <name>`, the tool `delete`, `DELETE
  /v0/objects/Project/<name>` and the client's `delete("Project", name)`.
- **A Project's versions** are 1 to the version the harness last declared it at, which drome
  answered when it registered it (World.project_declared); each is read with `object("Project",
  name, version)`, as area 5.28 reads a Project.
- **"Holds nothing live."** The harness puts objects of its own into a project it runs a job in:
  the Check every job's contract names (support/projects.py, ensure_accept) and, for a job held
  running or a Schedule, the Model served by the held test model server (support/listings.py,
  model). They are no part of what a scenario says its project holds, so the owner deletes them,
  one by one through the client, where the scenario says the project holds nothing live, or has
  removed the last thing it named: `empty` lists the project with `objects` and deletes every
  entry of that project, cancelling a Schedule first. A finished job, an Import and a deleted
  object's versions are not live (FS-981) and are left as they are.
- **What a job left** (BS-981) is read three ways, by the owner in the tests' process and by
  `member-1` in one of person-1's: `view(job, show="status")`, `view(job, show="result")` and
  `artifact(<digest>)`, the digest being the output the job's node handed over, which its result
  names. An artifact's bytes are compared as text, and a status without its `at`, the time of the
  read itself; the Given reads all three twice, a second apart, and they must be the same.
"""
import json
import time

from support import academia as ac
from support import listings as ls
from support import object_deletes as od
from support import objects as ob
from support import projects as pj

AREA = od.AREA
OWNER, MEMBER = ls.OWNER, ls.MEMBER
PA, PB, DEFAULT = ls.PA, ls.PB, ls.DEFAULT
NOT_LIVE = ("Project", "Import", "Job")
READS = ("status", "result", "artifact")


def state(w):
    return w.proj.setdefault("project deletes", {})


# --- what a project holds, and emptying it


def live(w, project):
    """Every live object of `project` itself, as the owner's listing of it gives them."""
    got = ls.list_objects(w, OWNER, ls.API, project=project, area=AREA)
    return [e for e in ls.entries(got) if e.get("project") == project and e.get("kind") not in NOT_LIVE]


def empty(w, project, keep=()):
    """The owner deletes every live object of `project` but those of `keep`, [(kind, name)], each
    through the client; a Schedule is cancelled first. drome must make each delete."""
    for e in live(w, project):
        kind, name = e.get("kind"), e.get("name")
        if (kind, name) in keep:
            continue
        if kind == "Schedule":
            ob.client_call(w, OWNER, "cancel", schedule=name)   # refused where it is cancelled already
        ls.delete_as_owner(w, kind, name, project)
    left = [(e.get("kind"), e.get("name")) for e in live(w, project) if (e.get("kind"), e.get("name")) not in keep]
    if left:
        raise AssertionError(f"the project {project} still holds {left} after the owner deleted each")
    pj.state(w).get("accepts", set()).discard(project)


def without(w, project, key):
    """`project` declared again by the owner without `key` in its spec, its members kept: "naming
    no policy" without `policy`, "accepting exports from no project" without `acceptsExportsFrom`."""
    held = w.project_specs.get(project)
    if held is None:
        raise AssertionError(f"the scenario declared no Project {project}")
    members = [(m["principal"], m["kinds"], m["tools"]) for m in held.get("members", [])[1:]]
    extra = {k: v for k, v in held.items() if k not in ("members", key)}
    ls.registered_project(w, project, pj.set_project(w, project, members=members, extra=extra))


def accepts_exports_from(w, project, source):
    held = w.project_specs.get(project) or {}
    members = [(m["principal"], m["kinds"], m["tools"]) for m in held.get("members", [])[1:]]
    extra = dict({k: v for k, v in held.items() if k != "members"}, acceptsExportsFrom=[source])
    ls.registered_project(w, project, pj.set_project(w, project, members=members, extra=extra))


def declared_alone(w, project):
    """`project` declared by the owner with no member but the owner, drome not started again."""
    pj.require(w)
    ls.registered_project(w, project, pj.set_project(w, project, as_owner_only=True))


# --- the Project, read


def latest(w, name):
    """The Project's latest version: the one the harness last declared it at."""
    held = w.project_declared.get(name)
    if held:
        return held[0]
    got = od.state(w).get("projects", {}).get(name, {}).get("latest")
    if got is None:
        raise AssertionError(f"the scenario declared no Project {name}")
    return got


def read(w, name, version=None):
    """drome's read of the Project as the owner, at `version` or its latest: {"refused", "answer"}."""
    return ls.read_as_owner(w, "Project", name, version)


def reads(w, name):
    return {v: read(w, name, v) for v in range(1, latest(w, name) + 1)}


def marked_problems(w, name):
    """What keeps each version of the Project from reading marked deleted, at the time of the delete
    drome made of it."""
    window = od.project_deleted(w, name)["window"]
    if window is None:
        return [f"drome made no delete of the Project {name}"]
    problems = []
    for v, got in reads(w, name).items():
        problems += od.marked_problems(f"version {v}", got, window)
    return problems


def deleted_by_owner(w, name):
    """The owner's delete of the Project `name` through the client, which drome must make."""
    return od.made(w, od.delete(w, OWNER, ls.LIB, "Project", name))


def project_entries(w, all_):
    """{name: entry} of the owner's listing of the kind Project, with `all` or without."""
    got = ls.list_objects(w, OWNER, ls.API, kind="Project", all_=all_, area=AREA)
    return {e.get("name"): e for e in ls.entries(got) if e.get("kind") == "Project"}


# --- BS-981: what a finished job left


def job_reads(w, who, job, digest):
    """`who`'s reads of the job's status, of its result and of its result's artifact: {what:
    {"refused", "answer"}}."""
    out = {"status": ob.client_call(w, who, "view", job=job, show="status"),
           "result": ob.client_call(w, who, "view", job=job, show="result")}
    if who == OWNER:
        drome = w.api.drome
        try:
            data = w.api.raw.artifact(digest)
            out["artifact"] = {"refused": False, "answer": bytes(data).decode("utf-8", "replace")}
        except drome.Refused as e:
            out["artifact"] = {"refused": True, "answer": ob.plain_refusal(e)}
        except drome.NotReachable as e:
            raise AssertionError(f"drome not reachable: artifact(): {e}") from None
    else:
        out["artifact"] = ob.client_call(w, who, "artifact", digest)
    out = {k: {"refused": v["refused"], "answer": v["answer"]} for k, v in out.items()}
    status = out["status"]["answer"]
    if not out["status"]["refused"] and isinstance(status, dict):
        out["status"]["answer"] = {k: v for k, v in status.items() if k != "at"}
    return out


def finished_with_result(w, name, project):
    """The job `name` of `project`, a program that hands over an output and ends, at its outcome:
    kept with the digest of its output and the owner's three reads of it."""
    rec = ls.finished_job(w, name, project)
    digest = ac.output_digest(w, ls.NODE, rec["job"])
    before = job_reads(w, OWNER, rec["job"], digest)
    refused = [k for k in READS if before[k]["refused"]]
    if refused:
        raise AssertionError(f"drome refused the owner the {refused} of {name}: "
                             f"{json.dumps({k: before[k]['answer'] for k in refused})[:400]}")
    if digest not in json.dumps(before["result"]["answer"]):
        raise AssertionError(f"the result of {name} does not name its node's output {digest}: "
                             f"{json.dumps(before['result']['answer'])[:400]}")
    time.sleep(1.1)
    again = job_reads(w, OWNER, rec["job"], digest)
    if again != before:
        raise AssertionError(f"the owner's reads of the finished job {name} differ a second apart, so they "
                             f"cannot be compared across a deletion: {json.dumps(before)[:400]} and "
                             f"{json.dumps(again)[:400]}")
    state(w)["job"] = dict(rec, digest=digest, before=before)
    return state(w)["job"]


def the_job(w, name):
    got = state(w).get("job")
    if got is None or got["name"] != name:
        raise AssertionError(f"the scenario has no finished job {name} with a result")
    return got


def last_job(w):
    got = state(w).get("job")
    if got is None:
        raise AssertionError("the scenario has no finished job with a result")
    return got


# --- BS-982 and BS-983: what is applied around a deleted Project


def project_manifest(w, name, version):
    """A Project of the owner alone, listing the tools there are (SCHEMA.yaml has no wildcard)."""
    return {"apiVersion": "drome/v0", "kind": "Project", "metadata": {"name": name, "version": version},
            "spec": pj.listed({"members": [pj.owner_member(w)]}, w.tool_names())}


def model_manifest(w, name, project=None, version=1):
    """A Model of the scenario's test model server, in `project` or naming none."""
    m = ob.model_manifest(w, name, project, version)
    if project is None:
        del m["metadata"]["project"]
    return m


def applied(w, manifest):
    """The owner's apply of one manifest: drome's answer for it, whatever it is."""
    return pj.apply_as(w, pj.OWNER, [manifest])[0]


def naming_problems(answer, *words):
    """What keeps `answer`, an apply's, from being a refusal naming each of `words`."""
    text = json.dumps(answer, ensure_ascii=False)
    problems = [] if answer.get("outcome") == "refused" or "error" in answer else [
        f"drome answered it {answer.get('outcome')!r}"]
    problems += [f"it does not name {t}" for t in words if not ls.names(text, t)]
    return [f"{p}: {text[:300]}" for p in problems]
