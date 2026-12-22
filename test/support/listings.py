# SPDX-License-Identifier: Apache-2.0
"""Area 5.28's support, and the four surfaces areas 5.28 to 5.30 share: what is declared, listed by
`objects` and read by `object`, a Project among it; and what runs, listed by `views`
(BEHAVIOUR-SPECS.md, 5.28; ARCHITECTURE.md, "What drome holds, from areas 5.28 to 5.30").

- **A step that needs one of these areas fails as not implemented** until drome's build lists it:
  the first Given of each scenario, before anything is set up, and every call through a surface.
- **Who is who**, as in area 5.17 (support/objects.py): `owner` is the tests' own user, a member of
  `default`, `pa` and `pb`, so every call of the owner's that takes a project names it; `member-1`
  is person-1, a member of `pa` alone, who names none; `member-2` is person-2, a member of `pb`
  alone (BS-858). `default` is declared with the owner alone:
  while it is undeclared every caller in the group `drome` is a member of it (area 6.1).
- **An Import** (BS-858, FS-869) is what `pb` received from `pa` under a name: two jobs of `pa`,
  each an effect node exporting the public output of a node of its own under that name (area 6.2),
  so that the import has two versions with two digests. "As the API's read of the import gives
  it" is `GET /v0/projects/pb/imports/<name>`, the client's `import_record()`, read as the owner.
  **A read "answers the digest"** when the JSON it answers holds, under a key `digest`, that
  version's digest and no other version's: FS-869 names what the record holds and not where.
- **The four surfaces** are "the API", the client's `_json` on the route itself; "the CLI", `drome
  <command> …` as that user; "the MCP server", the tool of that name on a `drome mcp` started as
  that user; and "the Python client", the client's method of that name. As the owner the API and
  the client run in the tests' own process, as `member-1` in one of person-1's
  (support/answerers.py). What a surface answered is {"surface", "who", "command", "refused",
  "answer", "texts", "asked", "answered"}: the API's JSON, a refusal or not, and the wall clock
  just before and just after the call. The CLI exits 0, or 1 on a refusal, printing the API's JSON.
- **A refusal names its code** anywhere in its JSON, as area 5.17's reads it; "its reason naming
  `views`" is the word in that JSON, whole, so that `views` is not taken for `view`.
- **A job "held running"** is one agent node on a Model of its project served by the scenario's
  own test model server (HELD_SERVER), which holds every request it is sent from the moment a step
  first holds a job; the job is held once that server has its node's first request. A job that is
  to finish is admitted before that moment, or is a program that hands over its output and ends.
- **A Schedule of `pa`** has a manual trigger and is fired through the API, `fire(name)`, as area
  5.13's is; its job is one agent node on the held server's Model of `pa`. A firing's job is read
  from the Schedule's view, by the firing's number.
- **`views`**: `GET /v0/views?kind=&name=&schedule=&since=&limit=&all=&project=`, `drome views
  [--kind <k>] [--name <n>] [--schedule <s>] [--since <time>] [--limit <n>] [--all] [--project
  <p>]`, the tool `views` and the client's `views()`, with the same names.
"""
import json
import re
import time
from urllib.parse import quote, urlencode

from doubles import control
from support import exports as ex
from support import objects as ob
from support import outside as oa
from support import programs
from support import projects as pj
from support.records import moment as strict_moment

AREA = "5.28"
AREAS = {"5.28": "listing what is declared, and what runs",
         "5.29": "deleting an object",
         "5.30": "withdrawing an approval"}
OWNER, MEMBER, MEMBER_2 = oa.OWNER, oa.MEMBER, oa.MEMBER_2
IMPORT = "Import"
PA, PB, DEFAULT, SHARED, BUILT_IN = ex.PA, ex.PB, "default", pj.SHARED, "drome"
API, CLI, MCP, LIB = "the API", "the CLI", "the MCP server", "the Python client"
SURFACES = (API, CLI, MCP, LIB)
FIELDS = ob.FIELDS
HELD_SERVER = "held-tm"      # the scenario's test model server that holds what it is sent
HELD_MODEL = "tm-held"       # the Model of each project served by it
HELD_AHEAD = 40              # how many requests past those received are held
NODE = "n1"
WAIT = 120.0
FINAL = ("discharged", "abandoned", "failed", "cancelled")
BUDGET = {"perPeriodUsd": 1000, "periodSeconds": 10 * 365 * 86400}
MEMBER_KINDS = ["Job", "Schedule", "Model"]
SLACK = 2.0                  # how far a time drome records may lie from the wall clock around its call


def moment(value):
    """A time drome answers, as seconds since the epoch: a record's form, or any RFC 3339 time."""
    try:
        return strict_moment(value)
    except AssertionError:
        if not isinstance(value, str) or not value:
            raise
        import datetime
        try:
            return datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except ValueError:
            raise AssertionError(f"{value!r} is not an RFC 3339 time") from None


def state(w):
    s = w.proj.setdefault("listings", {})
    if not s:
        s.update(asked=[], jobs={}, schedules={}, held=False, deleted={}, n=0)
    return s


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


def require(w, area=AREA):
    if area not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {area}, {AREAS[area]}")


def surface_of(text):
    """"through the CLI" as "the CLI"."""
    name = text[len("through "):] if text.startswith("through ") else text
    if name not in SURFACES:
        raise AssertionError(f"the area's surfaces are {', '.join(SURFACES)}, not {text!r}")
    return name


def project_for(who, project=PA):
    """The project a call of `who` names: the owner, a member of several, names it; a member of one
    alone names none."""
    return project if who == OWNER else None


# --- who is who


def members(w, kinds=MEMBER_KINDS):
    """`pa` with `member-1`, who may declare `kinds` and use every tool; `pb`; and `default`
    declared with the owner alone. Each declared once."""
    pj.require(w)
    user = oa.user_of(MEMBER)
    held = w.project_specs.get(PA)
    entry = next((m for m in (held or {}).get("members", []) if m["principal"] == user), None)
    if entry is None or not set(kinds) <= set(entry["kinds"]):
        extra = {k: v for k, v in (held or {}).items() if k != "members"}
        registered_project(w, PA, pj.set_project(w, PA, members=[(user, list(kinds), ["*"])], extra=extra))
    if PB not in w.project_specs:
        registered_project(w, PB, pj.set_project(w, PB))
    if DEFAULT not in w.project_specs:
        registered_project(w, DEFAULT, pj.set_project(w, DEFAULT))


def registered_project(w, name, got):
    if got is not None and got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the project {name} {got.get('outcome')!r}, with the reasons "
                             f"{got.get('reasons')!r}")


# --- one operation, through one surface


def query(**params):
    given = {k: ("true" if v is True else v) for k, v in params.items() if v is not None and v is not False}
    return f"?{urlencode(given)}" if given else ""


def flags(**params):
    """The CLI's options: `--name value`, or `--name` alone for a true one."""
    out = []
    for k, v in params.items():
        if v is True:
            out.append(f"--{k}")
        elif v is not None and v is not False:
            out += [f"--{k}", str(v)]
    return out


def given(**params):
    return {k: v for k, v in params.items() if v is not None and v is not False}


def first_json(*texts):
    for text in texts:
        for chunk in [text] + text.splitlines():
            try:
                doc = json.loads(chunk)
            except ValueError:
                continue
            if isinstance(doc, dict):
                return doc
    return None


def call(w, who, surface, area, command, *, api, cli, arguments, lib):
    """`who` asks `command` through `surface`. `api` is the client's `_json` arguments, (method,
    path[, body]); `cli` what follows the command; `arguments` the MCP tool's; `lib` the client's
    method's (args, kwargs). What it answered, kept as the scenario's last answer."""
    require(w, area)
    if surface not in SURFACES:
        raise AssertionError(f"the area's surfaces are {', '.join(SURFACES)}, not {surface!r}")
    asked = time.time()
    if surface == API:
        got = ob.client_call(w, who, "_json", *api)
        out = {"refused": got["refused"], "answer": got["answer"], "texts": got["texts"]}
    elif surface == LIB:
        args, kwargs = lib
        got = ob.client_call(w, who, command, *args, **kwargs)
        out = {"refused": got["refused"], "answer": got["answer"], "texts": got["texts"]}
    elif surface == CLI:
        got = oa.cli(w, who, command, *cli)
        doc = got["json"] if isinstance(got["json"], dict) else first_json(got["stdout"], got["stderr"])
        if doc is None or got["status"] not in (0, 1):
            raise AssertionError(f"`drome {command} {' '.join(map(str, cli))}` as {who} exited {got['status']} "
                                 f"and printed {got['stdout'][-300:]!r}, not the API's JSON answer: "
                                 f"{got['stderr'].strip()[-300:]!r}")
        out = {"refused": got["status"] != 0, "answer": doc, "texts": [got["stdout"], got["stderr"]]}
    else:
        got = oa.mcp_call(w, who, command, arguments)
        if not isinstance(got.get("json"), dict):
            raise AssertionError(f"the MCP tool {command} answered {who} {got.get('text', '')[-300:]!r}, not "
                                 "the API's JSON answer")
        out = {"refused": bool(got.get("isError")), "answer": got["json"], "texts": [got.get("text", "")]}
    out.update(surface=surface, who=who, command=command, asked=asked, answered=time.time())
    state(w)["asked"].append(out)
    return out


def text_of(got):
    return json.dumps(got["answer"], ensure_ascii=False)


def names(text, word):
    """Whether `text` holds `word` whole: `view` is not named by `views`."""
    return re.search(rf"(?<![A-Za-z0-9_-]){re.escape(word)}(?![A-Za-z0-9_-])", text) is not None


def refusal_problems(got, code, *naming):
    """What keeps `got` from being a refusal that names `code` and each of `naming`."""
    text = text_of(got)
    problems = [] if got["refused"] else [f"it was not refused: {text[:300]}"]
    if not names(text, code):
        problems.append(f"it does not name {code}: {text[:300]}")
    problems += [f"it does not name {n}: {text[:300]}" for n in naming if not names(text, str(n))]
    return problems


def answered(w, got, what):
    """`got`'s answer, which must be no refusal."""
    if got["refused"] or not isinstance(got["answer"], dict):
        raise AssertionError(f"{got['surface']} refused {what} to {got['who']}: {text_of(got)[:400]}")
    return got["answer"]


def at_problems(where, value, asked, answered_at):
    """Whether `value` is a time drome recorded between `asked` and `answered_at` on the wall clock."""
    try:
        at = moment(value)
    except Exception:  # noqa: BLE001 - what drome gave is reported
        return [f"{where} gives {value!r}, not a time"]
    if not (asked - SLACK <= at <= answered_at + SLACK):
        return [f"{where} gives the time {value!r}, not one between {asked:.0f} and {answered_at:.0f}, when "
                "it was asked and answered"]
    return []


def deleted_problems(where, deleted, window):
    """Whether `deleted` is {"at"}, a time within `window`, (asked, answered)."""
    if not isinstance(deleted, dict) or "at" not in deleted:
        return [f"{where} is marked {deleted!r}, not deleted at a time"]
    return at_problems(where, deleted["at"], *window)


# --- objects and object


def list_objects(w, who, surface, kind=None, project=None, all_=False, area=AREA):
    return call(w, who, surface, area, "objects",
                api=("GET", f"/v0/objects{query(kind=kind, project=project, all=all_)}"),
                cli=flags(kind=kind, project=project, all=all_),
                arguments=given(kind=kind, project=project, all=all_),
                lib=((), given(kind=kind, project=project, all=all_)))


def read_object(w, who, surface, kind, name, version=None, project=None, area=AREA):
    path = (f"/v0/objects/{quote(kind, safe='')}/{quote(name, safe='')}"
            f"{query(version=version, project=project)}")
    return call(w, who, surface, area, "object", api=("GET", path),
                cli=[kind, name] + ([str(version)] if version is not None else []) + flags(project=project),
                arguments=given(kind=kind, name=name, version=version, project=project),
                lib=((kind, name), given(version=version, project=project)))


def entries(got):
    doc = got["answer"]
    if got["refused"] or not isinstance(doc, dict) or not isinstance(doc.get("objects"), list):
        raise AssertionError(f"{got['surface']} answered {got['who']} "
                             f"{'a refusal' if got['refused'] else 'a success'}, {text_of(got)[:400]}, not "
                             "{\"objects\": [...]}")
    return [e for e in doc["objects"] if isinstance(e, dict)]


def entry_of(found, kind, name, project):
    """The one entry of `kind` `name` in `project`, or None when the listing has none."""
    got = [e for e in found if (e.get("kind"), e.get("name"), e.get("project")) == (kind, name, project)]
    if len(got) > 1:
        raise AssertionError(f"the listing holds {len(got)} entries of {kind} {name} of {project}: {got}")
    return got[0] if got else None


def read_as_owner(w, kind, name, version=None, project=None):
    """drome's read of one object, as the owner, through the client: {"refused", "answer"}."""
    return ob.client_call(w, OWNER, "object", kind, name, **given(version=version, project=project))


# --- what a project holds, for the listings


def dataset_manifest(w, name, project):
    m = w.dataset_manifest(name)
    m["metadata"]["project"] = project
    return m


def delete_as_owner(w, kind, name, project):
    """The owner's delete through the client, which drome must make: its answer, with the wall clock
    around it kept under the object's name."""
    asked = time.time()
    got = ob.client_call(w, OWNER, "delete", kind, name, project=project)
    window = (asked, time.time())
    if got["refused"]:
        raise AssertionError(f"drome refused the owner's delete of the {kind} {name} of {project}: "
                             f"{json.dumps(got['answer'])[:400]}")
    state(w)["deleted"][name] = {"kind": kind, "project": project, "window": window, "answer": got["answer"]}
    return got["answer"]


def holds_model_and_deleted(w, project, model, dataset, check):
    """BS-828: `project` holds the Model, and the Dataset and the Check, both deleted by the owner."""
    members(w)
    ob.hold_model(w, project, model)
    pj.registered(w, pj.OWNER, dataset_manifest(w, dataset, project))
    ob.state(w)["held"][(project, dataset)] = "Dataset"
    ob.hold_check(w, project, check)
    for kind, name in (("Dataset", dataset), ("Check", check)):
        delete_as_owner(w, kind, name, project)


# --- BS-829: Projects


def declare_projects(w, twice, once):
    """`twice` declared by the owner at two versions, the second letting `member-1` declare one kind
    more, and `once` at one; `default` with the owner alone."""
    pj.require(w)
    if (twice, once) != (PA, PB):
        raise AssertionError(f"the scenario's Projects are {PA} and {PB}, not {twice} and {once}")
    user = oa.user_of(MEMBER)
    s = state(w)
    s["project specs"] = {}
    for v, kinds in ((1, ["Job"]), (2, ["Job", "Schedule"])):
        registered_project(w, twice, pj.set_project(w, twice, members=[(user, kinds, ["*"])]))
        version, spec = w.project_declared[twice]
        if version != v:
            raise AssertionError(f"the Project {twice} is at version {version}, not {v}")
        s["project specs"][v] = spec
    registered_project(w, once, pj.set_project(w, once))
    if DEFAULT not in w.project_specs:
        registered_project(w, DEFAULT, pj.set_project(w, DEFAULT))


def project_read(w, name):
    """`GET /v0/projects/<name>`, as the owner."""
    got = ob.client_call(w, OWNER, "project", name)
    if got["refused"] or not isinstance(got["answer"], dict):
        raise AssertionError(f"the API refused the owner's read of the project {name}: "
                             f"{json.dumps(got['answer'])[:300]}")
    return got["answer"]


# --- jobs held running, and Schedules of a project


def server(w):
    d = w.doubles.get(HELD_SERVER)
    if d is None:
        d = w.doubles[HELD_SERVER] = control.model()
        d.control("script", {"steps": [], "by": "assistant", "final": "output of a job of the tests",
                             "cycle": False, "numbered": False, "routes": []})
    return d


def model(w, project, name=HELD_MODEL):
    """The Model `name` of `project`, served by the held server: declared once."""
    done = state(w).setdefault("models", set())
    if (project, name) not in done:
        spec = {"endpoint": server(w).endpoint, "contextWindow": ob.WINDOW,
                "price": {"inputPerMTok": 0, "outputPerMTok": 0}}
        w.asked_model(name, spec)
        pj.registered(w, pj.OWNER, {"apiVersion": "drome/v0", "kind": "Model",
                                    "metadata": {"name": name, "version": 1, "project": project}, "spec": spec})
        done.add((project, name))
    return name


def hold_from_now(w):
    """Every request the held server receives from now on waits until release()."""
    d = server(w)
    seen = d.count()
    for n in range(seen + 1, seen + 1 + HELD_AHEAD):
        d.control("hold", {"request": n})
    state(w)["held"] = True


def release(w):
    server(w).control("release")
    state(w)["held"] = False


def wait(what, ask, timeout=WAIT, every=0.25):
    end = time.monotonic() + timeout
    while True:
        got = ask()
        if got:
            return got
        if time.monotonic() >= end:
            raise AssertionError(f"{what} did not happen within {timeout:.0f} s")
        time.sleep(every)


def job_state(w, job):
    return w.api.view(job=job, show="state") or {}


def final(w, job):
    got = job_state(w, job)
    return got if got.get("state") in FINAL or got.get("outcome") in FINAL else None


def keep_job(w, name, project, job, **more):
    rec = dict({"name": name, "project": project, "job": job}, **more)
    state(w)["jobs"][name] = rec
    return rec


def job(w, name):
    got = state(w)["jobs"].get(name)
    if got is None:
        raise AssertionError(f"the scenario has no job {name}: {sorted(state(w)['jobs'])}")
    return got


def submit(w, name, project, spec, who=OWNER):
    """The job `name` of one node, declared into `project` by `who`, which drome must admit: its id."""
    doc = ex.job_doc(w, name, project, [(NODE, spec)])
    user = pj.OWNER if who == OWNER else oa.user_of(who)
    answer = ex.submit(w, doc, user)
    ex.admitted(answer, f"the job {name} of {project}")
    return answer.get("job")


def finished_job(w, name, project, who=OWNER):
    """A job that hands over its output and ends: a program, which asks no model."""
    job_id = submit(w, name, project, ex.program(w, programs.done()), who)
    wait(f"the outcome of {name}", lambda: final(w, job_id))
    return keep_job(w, name, project, job_id, held=False)


def held_job(w, name, project, who=OWNER, model_name=None):
    """A job held running: its node's first request is held by the test model."""
    d = server(w)
    if not state(w)["held"]:
        hold_from_now(w)
    before = d.count()
    job_id = submit(w, name, project, ex.agent(model_name or model(w, project)), who)
    wait(f"the first request of {name} at the test model", lambda: d.count() > before)
    return keep_job(w, name, project, job_id, held=True)


def cancelled_job(w, name, project):
    rec = held_job(w, name, project)
    w.api.cancel(job=rec["job"])
    wait(f"the outcome of {name}, cancelled", lambda: final(w, rec["job"]))
    rec["held"] = False
    return rec


def schedule_manifest(w, name, project, version, model_name=None):
    job_spec = w.job_doc(f"job-of-{name}", [(NODE, ex.agent(model_name or model(w, project)))])["spec"]
    return {"apiVersion": "drome/v0", "kind": "Schedule",
            "metadata": {"name": name, "version": version, "project": project},
            "spec": {"trigger": {"manual": True}, "job": job_spec, "budget": dict(BUDGET)}}


def apply_schedule(w, name, project, model_name=None):
    """The next version of the Schedule `name` of `project`, declared by the owner: its record."""
    s = state(w)["schedules"].setdefault(name, {"name": name, "project": project, "versions": [],
                                                "firings": {}, "model": model_name})
    w.ensure_channel()
    pj.ensure_accept(w, project)
    m = schedule_manifest(w, name, project, (s["versions"][-1] if s["versions"] else 0) + 1, s["model"])
    o = pj.registered(w, pj.OWNER, m)
    s["versions"].append((o or {}).get("version") or m["metadata"]["version"])
    return s


def schedule(w, name):
    got = state(w)["schedules"].get(name)
    if got is None:
        raise AssertionError(f"the scenario has no Schedule {name}: {sorted(state(w)['schedules'])}")
    return got


def schedule_view(w, name):
    got = w.api.view(schedule=name)
    if not isinstance(got, dict) or not isinstance(got.get("firings"), list):
        raise AssertionError(f"view(schedule={name}) answered {got!r}, not an object with its firings")
    return got


def fire(w, name, finish):
    """The Schedule fired through the API: the firing, once it admitted a job, waited to its outcome
    with `finish`, and else until the test model has its node's first request."""
    s = schedule(w, name)
    d = server(w)
    before = d.count()
    known = {f.get("firing") for f in schedule_view(w, name)["firings"]}
    w.api.fire(name)

    def admitted():
        new = [f for f in schedule_view(w, name)["firings"] if f.get("firing") not in known and f.get("job")]
        return new[0] if new else None
    f = wait(f"a job admitted by the firing of {name}", admitted)
    if finish:
        wait(f"the outcome of the job of firing {f.get('firing')} of {name}", lambda: final(w, f["job"]))
    else:
        wait(f"the first request of the job of firing {f.get('firing')} of {name} at the test model",
             lambda: d.count() > before)
    s["firings"][f.get("firing")] = f["job"]
    return f


def cancel_schedule(w, name):
    got = ob.client_call(w, OWNER, "cancel", schedule=name)
    if got["refused"]:
        raise AssertionError(f"drome refused the owner's cancellation of the Schedule {name}: "
                             f"{json.dumps(got['answer'])[:300]}")
    schedule(w, name)["cancelled"] = True
    return got["answer"]


def active_fired_twice(w, project, name):
    """BS-830: the Schedule fired twice, the first firing's job at its outcome and the second's held."""
    members(w)
    apply_schedule(w, name, project)
    fire(w, name, finish=True)
    hold_from_now(w)
    time.sleep(1.1)   # admissions a second apart, so that their order is theirs whatever a time's grain
    return fire(w, name, finish=False)


# --- views


def list_views(w, who, surface, project=None, **filters):
    """`who` lists the views through `surface`, with the filters given: `kind`, `name`, `schedule`,
    `since`, `limit` and `all`."""
    params = dict(filters, project=project)
    return call(w, who, surface, AREA, "views", api=("GET", f"/v0/views{query(**params)}"),
                cli=flags(**params), arguments=given(**params), lib=((), given(**params)))


def views(got):
    doc = got["answer"]
    if got["refused"] or not isinstance(doc, dict) or not isinstance(doc.get("views"), list):
        raise AssertionError(f"{got['surface']} answered {got['who']} "
                             f"{'a refusal' if got['refused'] else 'a success'}, {text_of(got)[:400]}, not "
                             "{\"views\": [...], \"truncated\": <bool>}")
    return [e for e in doc["views"] if isinstance(e, dict)]


def last_listing(w, command="views"):
    got = [a for a in state(w)["asked"] if a["command"] == command]
    if not got:
        raise AssertionError(f"the scenario asked for no {command}")
    return got[-1]


def brief(found):
    return [(e.get("kind"), e.get("name"), e.get("id")) for e in found]


def schedule_entries(found):
    return [e for e in found if e.get("kind") == "Schedule"]


def job_entries(found):
    return [e for e in found if e.get("kind") == "Job"]


def job_entry_problems(w, e, job_id, project, name=None):
    """What keeps a job's entry from giving its id, name, project, version, state and time of
    admission."""
    problems = []
    if e.get("id") != job_id:
        problems.append(f"its id is {e.get('id')!r}, not {job_id}")
    if not isinstance(e.get("name"), str) or not e["name"] or (name and e["name"] != name):
        problems.append(f"its name is {e.get('name')!r}" + (f", not {name}" if name else ""))
    if e.get("project") != project:
        problems.append(f"its project is {e.get('project')!r}, not {project}")
    if not isinstance(e.get("version"), int) or isinstance(e.get("version"), bool):
        problems.append(f"its version is {e.get('version')!r}, not a number")
    want = job_state(w, job_id).get("state")
    if e.get("state") != want:
        problems.append(f"its state is {e.get('state')!r}, and view answers {want!r}")
    try:
        moment(e.get("admitted"))
    except Exception:  # noqa: BLE001 - what drome gave is reported
        problems.append(f"its time of admission is {e.get('admitted')!r}, not a time")
    return problems


# --- BS-858: an Import, listed and read


def importing_projects(w):
    """`pa` with `member-1`; `pb` with `member-2`, accepting exports from `pa`; `default` with the
    owner alone."""
    members(w)
    user = oa.user_of(MEMBER_2)
    registered_project(w, PB, pj.set_project(w, PB, members=[(user, list(MEMBER_KINDS), ["*"])],
                                             extra={"acceptsExportsFrom": [PA]}))


def hexes(digest):
    """A digest as its hex alone, with or without `sha256:` before it."""
    return digest.split(":", 1)[1] if isinstance(digest, str) and ":" in digest else digest


def import_versions(w, project, name):
    """{version: digest} of the import `name` of `project`, as the API's read of it gives them, read
    as the owner."""
    got = ob.client_call(w, OWNER, "import_record", project, name)
    if got["refused"]:
        raise AssertionError(f"the API refused the owner's read of the import {name} of {project}: "
                             f"{json.dumps(got['answer'])[:300]}")
    out = {}
    for n, record in enumerate(ex.versions(got["answer"]), 1):
        if not record.get("digest"):
            raise AssertionError(f"the record of version {n} of the import {name} holds no digest: {record}")
        out[record.get("version", n)] = hexes(record["digest"])
    return out


def keep_import(w, project, name, exported):
    """The import `name` of `project`, which must hold one version for each digest of `exported`, in
    their order: kept as the scenario's import."""
    got = import_versions(w, project, name)
    want = {n: hexes(d) for n, d in enumerate(exported, 1)}
    if got != want or len(set(want.values())) != len(want):
        raise AssertionError(f"the import {name} of {project} holds the versions {got}, not one for each "
                             f"export, of different outputs: {want}")
    state(w)["import"] = {"project": project, "name": name, "versions": got}
    return got


def the_import(w):
    got = state(w).get("import")
    if got is None:
        raise AssertionError("the scenario made no import before this step")
    return got


def digests_in(value, out=None):
    """Every value held under a key `digest`, anywhere in `value`, as its hex."""
    out = [] if out is None else out
    if isinstance(value, dict):
        for k, v in value.items():
            if k == "digest" and isinstance(v, str):
                out.append(hexes(v))
            else:
                digests_in(v, out)
    elif isinstance(value, list):
        for v in value:
            digests_in(v, out)
    return out


def import_read_problems(got, versions, version=None):
    """What keeps `got`, a read of an Import, from answering the digest of `version`, or of the
    latest where none was asked; `versions` is {version: digest}."""
    if got["refused"] or not isinstance(got["answer"], dict):
        return [f"it was refused: {text_of(got)[:300]}"]
    want = versions[version if version is not None else max(versions)]
    found = digests_in(got["answer"])
    problems = [] if want in found else [f"it holds the digests {found}, not {want}"]
    others = sorted(set(found) & (set(versions.values()) - {want}))
    if others:
        problems.append(f"it holds the digest of another version, {others}")
    if problems:
        problems.append(f"it answers {text_of(got)[:400]}")
    return problems


def delete_object(w, who, surface, kind, name, project=None):
    """`who` asks the delete of the `kind` `name` through `surface` (area 5.29's operation): what it
    answered."""
    return call(w, who, surface, AREA, "delete",
                api=("DELETE", f"/v0/objects/{quote(kind, safe='')}/{quote(name, safe='')}{query(project=project)}"),
                cli=[kind, name] + flags(project=project),
                arguments=given(kind=kind, name=name, project=project),
                lib=((kind, name), given(project=project)))
