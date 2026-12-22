# SPDX-License-Identifier: Apache-2.0
"""Area 5.22's support: deleting a Dataset (BEHAVIOUR-SPECS.md, 5.22; ARCHITECTURE.md, "drome's API,
from area 5.22").

- **A step that needs this area fails as not implemented** until drome's build lists area 5.22: the
  Background first, so that nothing is set up for a delete drome cannot make.
- **Who is who.** `owner` is the tests' own user; `member-1` is person-1 (support/answerers.py), a
  member of `default`, the owner's project, who may declare Jobs and Datasets, and so import into
  `ds`, with every tool (World.member). drome is started with `--owner`, so that a member is no
  owner.
- **The Background's `ds`** is a Dataset of `default`, public and trusted, declared by the owner,
  into which the owner imports with `drome dataset import` (area 5.21): `one.txt` (version 1),
  then `two.txt` and `three.txt` (version 2), each a text of the scenario's own, so that every item
  has a path and no other import labels its bytes. "Holds 3 items in 2 versions" is that `ds`
  lists two versions past those it listed once declared, the latest holding the three items.
- **The delete**, as each surface makes it: through the CLI `drome --socket <socket> dataset delete
  <name>` as that user, which exits 0, or 1 on a refusal, printing the API's JSON; through the MCP
  server the tool `dataset_delete` with `dataset`, on a `drome mcp` started as that user, a refusal a
  result with `isError` true; through the API the client's `_json("DELETE",
  "/v0/datasets/<name>")`, as the owner in the tests' process and as `member-1` in person-1's, as
  area 5.17 reads through the API. A surface's answer is {"surface", "refused", "answer"}.
  **Since area 5.29** (fixes-16, FS-635 as amended) the delete is the one `delete` of every kind:
  `drome delete Dataset <name>`, the tool `delete` with the kind `Dataset`, and `DELETE
  /v0/objects/Dataset/<name>` (support/object_deletes.py's, through support/listings.py). A drome
  whose build does not list area 5.29 is asked as before it, so that the area's closed scenarios
  pass against it as they did; once the area is closed the earlier form goes.
- **"Reading ds"** is the client's `dataset(name)` as the owner; its refusal names the code.
- **"Applies ds again"** is the Background's declaration applied as it was; "imports one item" is
  `import_artifact` of a text of the scenario's own.
- **BS-618.** "Item 1 holds the bytes A": A is item 1's bytes as drome resolves them, which the
  owner imports into `ds2`, a Dataset of `default`, public and trusted. The job `j-del` has one
  program node, `r1`, declaring `ds` as an input, which reads items 1 and 2 by their digests and
  hands over bytes of its own; it is waited for until it has ended. Its log is read before the
  delete, each record's `hash` by its `seq` (area 6.5's snapshot). Its lineage is `lineage()` of
  `r1`'s output: each item is the object in it holding the item's digest.
- **BS-619.** `j-held` has one program node, `h1`, declaring `ds` as an input, held at its first
  attempt by the seam `hold_attempt` once admitted; "finishes" releases it and waits for its end.
  `s-ds` is an active Schedule of the owner's, firing every Monday at 07:00 in UTC, whose job is one
  program node declaring `ds` as an input; "ends" is the owner's `cancel(schedule=…)`.
"""
import copy
import json
import time
from urllib.parse import quote

from support import academia as ac
from support import answerers
from support import datasets as ds
from support import exports as ex
from support import listings as ls
from support import objects as ob
from support import outside as oa
from support import programs
from support import projects as pj
from support import session_imports as si

AREA = "5.22"
NEXT = "5.29"   # the area whose one `delete` replaces this area's own command, tool and route
DEFAULT = "default"
TOOL = "dataset_delete"
SURFACES = ("the CLI", "the MCP server", "the API")
PUBLIC = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}
FILES = [["one.txt"], ["two.txt", "three.txt"]]
READER_JOB, READER = "j-del", "r1"
FINAL = ("discharged", "abandoned", "failed", "cancelled")   # a job's final states
HELD_JOB, HELD = "j-held", "h1"
SCHEDULE = "s-ds"
CRON, ZONE = "0 7 * * 1", "UTC"


def state(w):
    return w.proj.setdefault("dataset deletes", {})


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError("not implemented: drome's build does not list area 5.22, in which the "
                             "owner deletes a Dataset")


# --- the Background


def background(w, name, items, versions, project=None):
    """`name` declared by the owner and filled through `drome dataset import`, as FILES says; into
    `project`, when a scenario of area 5.29 names one, and else into `default`, with `member-1` a
    member of it."""
    if (items, versions) != (sum(map(len, FILES)), len(FILES)):
        raise AssertionError(f"the area's Dataset holds {sum(map(len, FILES))} items in {len(FILES)} "
                             f"versions, not {items} in {versions}")
    require(w)
    s = state(w)
    if project is None:
        w.member(answerers.PERSON_1, ["Job", "Dataset"], ["*"])
    w.datasets[name] = copy.deepcopy(PUBLIC)
    manifest = w.dataset_manifest(name)
    if project is not None:
        manifest["metadata"]["project"] = project
    w.apply([copy.deepcopy(manifest)])
    s.update(name=name, manifest=manifest)
    si.state(w)["versions"] = si.versions(w, name)
    s["baseline"] = [v for v, _ in si.state(w)["versions"]]
    for files in FILES:
        for f in files:
            si.make_file(w, f, si.nonce_text(f))
        got = si.run(w, f"drome dataset import {name} {' '.join(files)}")
        if got["status"] != 0:
            raise AssertionError(f"the Background's import of {files} into {name} failed: {si.said(got)}")
    s["items"] = {n: ds.item(w, n, name) for n in range(1, items + 1)}
    return s


def holds_problems(w, name, items, versions):
    """What keeps `name` from holding `items` items in `versions` versions past those it had once
    declared."""
    before = set(state(w).get("baseline") or [])
    got = ds.dataset(w, name)
    new = [v for v in ds.version_numbers(got) if v not in before]
    out = [] if len(new) == versions else [f"it lists the versions {new} past those it had once declared"]
    held = ds.version(w, got["version"], name)
    if len(held) != items:
        out.append(f"its version {got['version']} holds {len(held)} items, not {items}")
    return out


# --- the delete, on each surface


def surface_of(text):
    if text not in SURFACES:
        raise AssertionError(f"the area's surfaces are {', '.join(SURFACES)}, not {text}")
    return text


def delete(w, who, surface, name):
    """`who` deletes `name` through `surface`: {"surface", "refused", "answer"}, kept as the last."""
    require(w)
    surface_of(surface)
    state(w)["asked at"] = time.time()  # the wall clock around the delete (fixes-13, BS-671)
    try:
        return _delete(w, who, surface, name)
    finally:
        state(w)["answered at"] = time.time()


def _delete(w, who, surface, name):
    if NEXT in w.areas_built():
        # FS-635 as amended: the one `delete`, of the kind Dataset.
        got = ls.call(w, who, surface, NEXT, "delete",
                      api=("DELETE", f"/v0/objects/Dataset/{quote(name, safe='')}"),
                      cli=["Dataset", name], arguments={"kind": "Dataset", "name": name},
                      lib=(("Dataset", name), {}))
        out = {"surface": surface, "refused": got["refused"], "answer": got["answer"]}
        state(w).setdefault("deletes", []).append(out)
        return out
    if surface == "the CLI":
        got = oa.cli(w, who, "dataset", "delete", name)
        doc = got["json"]
        if doc is None:
            for line in (got["stdout"] + "\n" + got["stderr"]).splitlines():
                try:
                    doc = json.loads(line)
                    break
                except ValueError:
                    continue
        if not isinstance(doc, dict) or got["status"] not in (0, 1):
            raise AssertionError(f"`drome dataset delete {name}` as {who} exited {got['status']} and printed "
                                 f"{got['stdout'][-300:]!r}, not the API's JSON answer: "
                                 f"{got['stderr'].strip()[-300:]!r}")
        out = {"surface": surface, "refused": got["status"] != 0, "answer": doc}
    elif surface == "the MCP server":
        got = oa.mcp_call(w, who, TOOL, {"dataset": name})
        if not isinstance(got.get("json"), dict):
            raise AssertionError(f"the MCP tool {TOOL} answered {who} {got.get('text', '')[-300:]!r}, not "
                                 "the API's JSON answer")
        out = {"surface": surface, "refused": bool(got.get("isError")), "answer": got["json"]}
    else:
        got = ob.client_call(w, who, "_json", "DELETE", f"/v0/datasets/{quote(name, safe='')}")
        out = {"surface": surface, "refused": got["refused"], "answer": got["answer"]}
    state(w).setdefault("deletes", []).append(out)
    return out


def last_delete(w):
    got = state(w).get("deletes")
    if not got:
        raise AssertionError("no delete was made before this step")
    return got[-1]


def deleted(w):
    """The last delete, which drome must have made: its answer."""
    got = last_delete(w)
    if got["refused"]:
        raise AssertionError(f"drome refused the delete through {got['surface']}: {got['answer']}")
    return got["answer"]


def refusal_problems(got, code):
    doc = got["answer"] if isinstance(got["answer"], dict) else {}
    out = [] if got["refused"] else [f"it was not refused: {got['answer']}"]
    if doc.get("error") != code:
        out.append(f"its error is {doc.get('error')!r}, not {code!r}")
    return out


def read_refusal(w, name):
    """Reading `name` as the owner: {"refused", "answer"}."""
    return ob.client_call(w, pj.OWNER, "dataset", name)


# --- applied again


def apply_again_and_import(w, name):
    s = state(w)
    if s.get("name") != name:
        raise AssertionError(f"the scenario declared no Dataset {name}")
    w.apply([copy.deepcopy(s["manifest"])])
    data = json.dumps(ds.text(f"item of {name} again")).encode()
    got = w.api.import_artifact(name, data)
    return got, data


# --- BS-618


def same_bytes(w, n, name, other):
    """Item n's bytes, imported into `other` too: the digest."""
    rec = state(w)["items"][n]
    data = w.api.artifact(rec["digest"])
    w.datasets[other] = copy.deepcopy(PUBLIC)
    w.apply([w.dataset_manifest(other)])
    got = w.api.import_artifact(other, data)
    if not isinstance(got, dict) or got.get("digest") != rec["digest"]:
        raise AssertionError(f"import_artifact({other}) of item {n}'s bytes answered {got!r}, not its "
                             f"digest {rec['digest']}")
    state(w)["same"] = {"digest": rec["digest"], "data": data, "other": other, "item": n}
    return got


def reader_doc(w, name, digests):
    script = "; ".join([programs.read_inputs(digests), programs.emit_unique(READER)])
    return ex.job_doc(w, READER_JOB, DEFAULT, [(READER, ex.program(w, script))], {READER: [{"dataset": name}]})


def run_reader(w, name, items):
    s = state(w)
    doc = reader_doc(w, name, [s["items"][n]["digest"] for n in items])
    ex.admitted(ex.submit(w, doc), READER_JOB)
    ended = ex.ended(w, READER_JOB, [READER])
    job = ex.job_of(w, READER_JOB)["job"]

    def final():
        # "Finished" is the job's outcome, not its node's end: drome refuses a delete in-use while
        # a job reading the Dataset is not in a final state (FS-638).
        got = w.api.view(job=job, show="state") or {}
        return got if got.get("state") in FINAL else None
    ex.wait(w, f"the outcome of {READER_JOB}", final)
    output = ac.output_digest(w, READER, job)
    s["reader"] = {"job": job, "items": list(items), "ended": ended, "output": output,
                   "log": log_snapshot(w, READER_JOB)}


def log_snapshot(w, name):
    out = {}
    for r in ex.log_of(w, name).records:
        out[r.get("seq")] = (r.get("kind"), r.get("hash"))
    return out


def reader(w):
    got = state(w).get("reader")
    if not got:
        raise AssertionError(f"the scenario ran no job {READER_JOB} reading the Dataset")
    return got


# --- BS-619


def node_reading(w, name, script):
    return ex.program(w, script), {"dataset": name}


def held_doc(w, name):
    spec, entry = node_reading(w, name, programs.emit_unique(HELD))
    return ex.job_doc(w, HELD_JOB, DEFAULT, [(HELD, spec)], {HELD: [entry]})


def hold_reader(w, name):
    doc = held_doc(w, name)
    ex.admitted(ex.submit(w, doc), HELD_JOB)
    job = ex.job_of(w, HELD_JOB)["job"]
    w.api.seam("hold_attempt", job, HELD)
    w.wait_attempt(HELD, 1, job)
    state(w)["held"] = job
    return job


def release_held(w):
    job = state(w).get("held")
    if not job:
        raise AssertionError(f"{HELD_JOB} is not held")
    w.api.seam("hold_attempt", job, HELD, release=True)
    state(w)["held"] = None
    ended = ex.ended(w, HELD_JOB, [HELD])

    def final():
        # As BS-618's reader: "finishes" is the job's outcome, not its node's end, since drome refuses
        # a delete in-use while a job reading the Dataset is not in a final state (FS-638).
        got = w.api.view(job=job, show="state") or {}
        return got if got.get("state") in FINAL else None
    ex.wait(w, f"the outcome of {HELD_JOB}", final)
    return ended


def schedule_manifest(w, name):
    """s-ds: its job one program node reading `name`."""
    spec, entry = node_reading(w, name, programs.done())
    job = w.job_doc(f"job-of-{SCHEDULE}", [("n1", spec)])["spec"]
    job["nodes"][0]["inputs"] = [entry]
    return {"apiVersion": "drome/v0", "kind": "Schedule",
            "metadata": {"name": SCHEDULE, "version": 1, "project": DEFAULT},
            "spec": {"trigger": {"cron": CRON, "timeZone": ZONE}, "job": job,
                     "budget": {"perPeriodUsd": 1, "periodSeconds": 7 * 86400}}}


def schedule(w, name):
    """s-ds, declared by the owner."""
    manifest = schedule_manifest(w, name)
    w.ensure_channel()
    w.ensure_contract_checks([{"kind": "Job", "spec": manifest["spec"]["job"]}])
    w.apply([manifest])
    state(w)["schedule"] = SCHEDULE
    return manifest


def end_schedule(w):
    name = state(w).get("schedule")
    if not name:
        raise AssertionError("the scenario declared no Schedule")
    w.api.cancel(schedule=name)
