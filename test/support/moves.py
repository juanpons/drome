# SPDX-License-Identifier: Apache-2.0
"""Batch project-delete's support for moving an object to the project `default`
(BEHAVIOUR-SPECS.md, 5.29, BS-984 to BS-987; FS-985 to FS-988; ARCHITECTURE.md, "Deleting a Project
and moving an object, for batch project-delete").

- **The move**, through each of the four surfaces (support/listings.py): `drome move <kind> <name>
  --project <p>`, the tool `move` with `kind`, `name` and `project`, the client's `move(kind, name,
  project)`, and `POST /v0/objects/<kind>/<name>/move`. `project` is the project the object is in.
  The API takes it in the query, `?project=<p>`, as the other routes of `/v0/objects` do (FS-985,
  specs-project-delete-v2), and the tests send no body. A move of the kind `Project` names no
  project, as a delete of one names none (FS-986).
- **What an answer holds** (FS-985): `name`, `kind`, `version`, its latest, `from`, `to` and a time
  between the wall clock just before the move was asked and just after it answered.
- **The Dataset of BS-984** is declared by the owner into `pa` at versions 1 and 2, public and
  trusted, with one item imported after each, so that it holds two items; its name is no other
  project's, so `import_artifact()` and `dataset()` find it where it is. "Reads in `default` at
  versions 1 and 2 with both items": `object` reads each version in `default`, with the spec it
  had in `pa` and no mark; `dataset()` gives it as `default`'s, with the versions of its series it
  listed before the move; its latest holds both items; and each item's digest resolves to its
  bytes.
- **The outside Model** is a test model of its own, declared by the owner into `pa` with `outside:
  true` and approved by the owner for `pa`. "Approved for `default`" is an approval of it that
  `approvals()` lists for `default`, at its version.
- **`j1`** is a program of `pa` that declares the Dataset as an input, reads both items by their
  digests and hands over bytes of its own. "The lineage of its result" is `lineage()` of that
  output, kept before the move, when it names the Dataset and both items' digests: it must read
  the same after it, and name the Dataset and `j1`'s job, a job of `pa`.
- **"A job of `default`"** has one agent node on the outside Model that declares the Dataset as an
  input. "Reads both items" is that its `ready` record lists, from the Dataset, the two items'
  digests (ARCHITECTURE.md, "Datasets", "A reader is pinned").
- **"Marked moved"** is `moved`, `{"to", "at"}`, on a version read in the project the object left,
  `to` naming `default` and `at` a time within the move's own wall-clock window.
- **The Model of BS-986**, `rm`, is area 7.2's registration made in `pa`: version 1 is the owner's,
  naming as its weights bytes of the test's own, imported into a Dataset of `pa`, and no endpoint,
  so that a registration can be compared with it; the Policy `adopt-rm` of `pa` declares the
  adoption, one case whose Check passes the weights holding the Model's word, margin 1; `j2`'s `p1`
  hands over weights that hold it, `g1` registers them, the owner allows it and `j2` runs to its
  outcome. Its `registration` at version 2, which must name `j2`'s job, `p1`'s output and a
  receipt, and that receipt, read by its digest and as the receipt of `p1`'s output, are kept
  before the move. "Reads in `default` with the registration it read with in `pa`" is that record
  field for field; "the receipt is served" is both reads of it answering as before.
- **The Model of BS-987**, `om`, is a test model of its own, declared by the owner into `shared`
  with `outside: true` and approved for `pa` and for `pb`. "Ended, moved, by owner at the time of
  the move" is `ended`, `{"at", "by", "why"}`, on each of the two, `by` the tests' own user and
  `at` within the move's wall-clock window. "A job of `default`" has one agent node on `om`;
  "refused as one never approved is" is `outside-not-approved`, naming `om` and `default`; "the
  same job" is that manifest applied again.
- **"Reads where it was, as before"** (BS-985) compares the owner's reads of each object the
  scenario names, in the project it is in and in `default`, with those kept before the move was
  asked: a refusal that changed something shows in one of them.
"""
import copy
import json
from urllib.parse import quote

from doubles import control
from support import academia as ac
from support import datasets as ds
from support import exports as ex
from support import listings as ls
from support import object_deletes as od
from support import objects as ob
from support import programs
from support import projects as pj
from support import registrations as rg
from support.records import Log

AREA = od.AREA
OWNER, MEMBER = ls.OWNER, ls.MEMBER
PA, DEFAULT, BUILT_IN = ls.PA, ls.DEFAULT, ls.BUILT_IN
PUBLIC = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}
READER = "j1"
DEFAULT_JOB = "j-default"
HELD_JOB = "j-held"
MODEL_JOB = "j-on-model"          # BS-987's job of default, one node on the moved Model
REGISTERER, PRODUCER = "g1", "p1"  # BS-986's registering job: g1 registers what p1 hands over
WEIGHTS_DATASET = "weights-{}"     # the Dataset the owner's own weights are imported into
WEIGHTS_CHECK = "chk-weights-{}"   # the Check of the adoption's one case
ADOPTION_POLICY = "adopt-{}"       # the Policy the registering job names
PASS_WORD = "pass:{}:1"            # what the weights that pass the case hold
WINDOW = 2048
FREE = {"inputPerMTok": 0, "outputPerMTok": 0}
MODEL_TERMS = {"contextWindow": WINDOW, "price": FREE}


def state(w):
    s = w.proj.setdefault("moves", {})
    if not s:
        s.update(moves=[], objects={}, noted={})
    return s


def keep(w, kind, name, project, versions, **more):
    rec = dict({"kind": kind, "name": name, "project": project, "versions": list(versions)}, **more)
    state(w)["objects"][(kind, name, project)] = rec
    return rec


def obj(w, kind, name, project):
    got = state(w)["objects"].get((kind, name, project))
    if got is None:
        raise AssertionError(f"the scenario put no {kind} {name} in {project}: {sorted(state(w)['objects'])}")
    return got


# --- the move


def move_path(kind, name, project=None):
    return f"/v0/objects/{quote(kind, safe='')}/{quote(name, safe='')}/move{ls.query(project=project)}"


def move(w, who, surface, kind, name, project=None):
    """`who` moves the `kind` `name` of `project` through `surface`: what it answered, kept."""
    got = ls.call(w, who, surface, AREA, "move",
                  api=("POST", move_path(kind, name, project)),
                  cli=[kind, name] + ls.flags(project=project),
                  arguments=ls.given(kind=kind, name=name, project=project),
                  lib=((kind, name, project), {}))
    got.update(kind=kind, name=name, project=project)
    state(w)["moves"].append(got)
    return got


def last_move(w):
    got = state(w)["moves"]
    if not got:
        raise AssertionError("no move was asked for before this step")
    return got[-1]


def move_of(w, kind, name):
    got = [m for m in state(w)["moves"] if (m["kind"], m["name"]) == (kind, name)]
    if not got:
        raise AssertionError(f"the scenario asked for no move of the {kind} {name}")
    return got[-1]


def answer_problems(got, rec, to=DEFAULT):
    """What keeps a move's answer from naming the object, its latest version, where it was and
    where it is, and the time."""
    doc = od.made_or_none(got)
    if doc is None:
        return [f"it was refused: {ls.text_of(got)[:300]}"]
    want = (("name", rec["name"]), ("kind", rec["kind"]), ("version", rec["versions"][-1]),
            ("from", rec["project"]), ("to", to))
    problems = [f"its {k} is {doc.get(k)!r}, not {v!r}" for k, v in want if doc.get(k) != v]
    near = [t for t, at in od.times_in(doc) if got["asked"] - ls.SLACK <= at <= got["answered"] + ls.SLACK]
    if not near:
        problems.append(f"it names no time between when it was asked and answered: {od.times_in(doc)}")
    return problems


def read(w, kind, name, project, version=None):
    """drome's read of the object in `project`, as the owner: {"refused", "answer"}."""
    return ls.read_as_owner(w, kind, name, version, project)


def moved_problems(w, rec, to=DEFAULT):
    """What keeps each version of the object from reading, in the project it left, marked moved to
    `to` at the time of its move."""
    got = move_of(w, rec["kind"], rec["name"])
    problems = []
    for v in rec["versions"]:
        now = read(w, rec["kind"], rec["name"], rec["project"], v)
        mark = (now["answer"] or {}).get("moved") if isinstance(now["answer"], dict) else None
        what = f"version {v} of {rec['name']} in {rec['project']}"
        if now["refused"]:
            problems.append(f"{what} is refused: {json.dumps(now['answer'])[:300]}")
        elif not isinstance(mark, dict) or sorted(mark) != ["at", "to"] or mark["to"] != to:
            problems.append(f"{what} is marked {mark!r}, not moved to {to} at a time")
        else:
            problems += ls.at_problems(what, mark["at"], got["asked"], got["answered"])
    return problems


def there_problems(w, rec, to=DEFAULT):
    """What keeps each version of the object from reading in `to` as it read where it was."""
    problems = []
    for v in rec["versions"]:
        now = read(w, rec["kind"], rec["name"], to, v)
        what = f"version {v} of {rec['name']} in {to}"
        doc = now["answer"] if isinstance(now["answer"], dict) else {}
        if now["refused"]:
            problems.append(f"{what} is refused: {json.dumps(now['answer'])[:300]}")
            continue
        if (doc.get("project"), doc.get("version")) != (to, v):
            problems.append(f"{what} reads as version {doc.get('version')!r} of {doc.get('project')!r}")
        if doc.get("spec") != rec["specs"][v]:
            problems.append(f"{what} reads with the spec {json.dumps(doc.get('spec'))[:300]}, not "
                            f"{json.dumps(rec['specs'][v])[:300]}")
        marks = [k for k in ("moved", "deleted") if k in doc]
        if marks:
            problems.append(f"{what} is marked {marks}")
    return problems


def specs(w, kind, name, project, versions):
    """{version: spec} as the owner reads each in `project`; drome must answer each."""
    out = {}
    for v in versions:
        got = read(w, kind, name, project, v)
        if got["refused"] or not isinstance(got["answer"], dict):
            raise AssertionError(f"drome refused the owner's read of the {kind} {name} of {project} at "
                                 f"version {v}: {json.dumps(got['answer'])[:300]}")
        out[v] = got["answer"].get("spec")
    return out


# --- BS-984: a Dataset with its items, an outside Model with its approval, and who read what


def series(w, name):
    """The Dataset as `dataset()` finds it: its project, the versions of its series and the items
    its latest holds, [(item, digest)]."""
    got = ds.dataset(w, name)
    items = [(i.get("item"), i.get("digest")) for i in ds.version(w, got["version"], name)]
    return {"project": got.get("project"), "versions": ds.version_numbers(got), "items": items}


def dataset_manifest(w, project, name):
    """The Dataset's next version, public and trusted, declared into `project`."""
    w.datasets[name] = copy.deepcopy(PUBLIC)
    m = w.dataset_manifest(name)
    m["metadata"]["project"] = project
    return m


def outside_manifest(w, project, name):
    """The Model `name` of its own double, from outside the trust boundary, declared into
    `project`."""
    m = w.model_manifest(name)
    m["metadata"]["project"] = project
    m["spec"]["outside"] = True
    return m


def dataset_with_items(w, project, name):
    """`name`, declared by the owner into `project` at versions 1 and 2, one item imported after
    each."""
    versions, items = [], []
    for n in (1, 2):
        m = dataset_manifest(w, project, name)
        versions.append(od.version_of(pj.registered(w, pj.OWNER, m), m))
        data = json.dumps(ds.text(f"item {n} of {name}")).encode()
        got = w.api.import_artifact(name, data)
        digest = got.get("digest") if isinstance(got, dict) else None
        if not isinstance(digest, str) or len(digest) != 64:
            raise AssertionError(f"import_artifact({name}) answered {got!r}, not {{\"digest\"}}")
        items.append({"digest": digest, "data": data})
    before = series(w, name)
    if versions != [1, 2] or before["project"] != project or [d for _, d in before["items"]] != [
            i["digest"] for i in items]:
        raise AssertionError(f"the Dataset {name} was declared at the versions {versions} and reads "
                             f"{before}, not at versions 1 and 2 in {project} with its two items")
    return keep(w, "Dataset", name, project, versions, items=items, series=before,
                specs=specs(w, "Dataset", name, project, versions))


def outside_model(w, project, name):
    """The outside Model `name`, a test model of its own that answers at once, declared by the
    owner into `project` and approved for it."""
    w.doubles[name] = control.model()
    w.doubles[name].control("script", {"steps": [], "by": "assistant", "final": f"output of {name}",
                                       "cycle": False, "numbered": False, "routes": []})
    m = outside_manifest(w, project, name)
    version = od.version_of(pj.registered(w, pj.OWNER, m), m)
    w.api.approve("Model", name, version, project)
    standing = approvals_of(w, name)
    if [(a.get("project"), a.get("version")) for a in standing] != [(project, version)]:
        raise AssertionError(f"the approvals of {name} are {standing}, not one for {project} at version "
                             f"{version}")
    return keep(w, "Model", name, project, [version], specs=specs(w, "Model", name, project, [version]))


def approvals_of(w, name):
    return [a for a in od.approvals(w) if (a.get("kind"), a.get("name")) == ("Model", name)]


def reader(w, job, project, dataset):
    """`job`, a program of `project` that reads both items of the Dataset and hands over bytes of
    its own, at its outcome: kept with its output and that output's lineage."""
    rec = obj(w, "Dataset", dataset, project)
    digests = [i["digest"] for i in rec["items"]]
    answer = pj.submit(w, pj.OWNER, job, project, reader_doc_node(w, job, digests), inputs=[{"dataset": dataset}])
    ex.admitted(answer, f"the job {job} of {project} reading {dataset}")
    pj.ended(w, job)
    ls.wait(f"the outcome of {job}", lambda: ls.final(w, answer["job"]))
    output = ac.output_digest(w, pj.NODE, answer["job"])
    lineage = w.api.lineage(output)
    text = json.dumps(lineage, ensure_ascii=False)
    missing = [t for t in [dataset] + digests if t not in text]
    if missing:
        raise AssertionError(f"the lineage of the output of {job} does not name {missing}: {text[:1200]}")
    state(w)["reader"] = {"name": job, "job": answer["job"], "project": project, "dataset": dataset,
                          "output": output, "lineage": lineage}
    return state(w)["reader"]


def the_reader(w, job):
    got = state(w).get("reader")
    if got is None or got["name"] != job:
        raise AssertionError(f"the scenario ran no job {job} reading a Dataset")
    return got


def items_problems(w, rec, to=DEFAULT):
    """What keeps the Dataset from holding, in `to`, the series and the items it held."""
    now = series(w, rec["name"])
    before = rec["series"]
    problems = []
    if now["project"] != to:
        problems.append(f"dataset() gives it as {now['project']!r}'s, not {to}'s")
    if now["versions"] != before["versions"]:
        problems.append(f"its series lists the versions {now['versions']}, not {before['versions']}")
    if now["items"] != before["items"]:
        problems.append(f"its latest version holds {now['items']}, not {before['items']}")
    for n, item in enumerate(rec["items"], 1):
        got = w.api.artifact(item["digest"])
        if got != item["data"]:
            problems.append(f"item {n}'s digest resolves to {got[:120]!r}, not {item['data'][:120]!r}")
    return problems


def default_job(w, dataset, model, project=DEFAULT):
    """A job of `project` whose one node runs on `model` and declares `dataset` as an input: drome's
    answer for it."""
    return ex.submit(w, default_doc(w, dataset, model, project))


def default_doc(w, dataset, model, project=DEFAULT):
    return ex.job_doc(w, DEFAULT_JOB, project, [(ls.NODE, ex.agent(model))], {ls.NODE: [{"dataset": dataset}]})


def reader_doc_node(w, job, digests):
    """The node of the reader: a program that reads each digest and hands over bytes of its own."""
    return pj.program_node(w, "; ".join([programs.read_inputs(digests), programs.emit_unique(job)]))


def given_from(w, job, dataset):
    """The digests the node's first `ready` record lists from `dataset`, once the log holds it."""
    def ready():
        log = Log(w.api.view(job=job, show="log")["records"])
        return log.kind("ready", node=ls.NODE) or None
    first = ls.wait(f"the ready record of the node of {DEFAULT_JOB}", ready)[0]
    return [e.get("artifact") for e in first["body"].get("inputs") or []
            if isinstance(e, dict) and e.get("dataset") == dataset]


def lineage_problems(w, rec):
    """What keeps the reader's lineage from naming the Dataset of the project it was in, as before
    the move."""
    now = w.api.lineage(rec["output"])
    problems = []
    if now != rec["lineage"]:
        problems.append(f"it read {json.dumps(rec['lineage'])[:600]} before the move, and reads "
                        f"{json.dumps(now)[:600]}")
    text = json.dumps(now, ensure_ascii=False)
    if not ls.names(text, rec["dataset"]):
        problems.append(f"it does not name {rec['dataset']}")
    if now.get("job") != rec["job"]:
        problems.append(f"its job is {now.get('job')!r}, not {rec['name']}'s, {rec['job']}, a job of "
                        f"{rec['project']}")
    return problems


# --- BS-985: what refuses a move


def held_model(w, project, name):
    """The Model `name` of `project`, with a job held running on it: the job's id."""
    ls.model(w, project, name)
    keep(w, "Model", name, project, [1])
    return ls.held_job(w, HELD_JOB, project, model_name=name)["job"]


def plain_model(w, project, name):
    """The Model `name`, declared by the owner into `project` at version 1."""
    pj.registered(w, pj.OWNER, ob.model_manifest(w, name, project, 1))
    return keep(w, "Model", name, project, [1])


def named(w, more=()):
    """Each object a scenario of BS-985 names, and where: [(kind, name, project)], a Project naming
    no project."""
    out = sorted(state(w)["objects"])
    return out + [k for k in more if k not in out]


def where(w, keys):
    """The owner's read of each object, in the project it is in and in `default`: what a refused
    move must leave as it was."""
    out = {}
    for kind, name, project in keys:
        out[f"{kind} {name} of {project}"] = read(w, kind, name, project)
        if kind != "Project" and project != DEFAULT:
            out[f"{kind} {name} of {DEFAULT}"] = read(w, kind, name, DEFAULT)
    return out


# --- BS-986: a Model a job registered, moved


def weights_text(name, passes):
    """A Model's weights, as area 7.9 writes them: text, holding the Check's word when the version
    passes the adoption's one case, and a nonce, so that each is bytes of its own."""
    return f" {PASS_WORD.format(name) if passes else 'pass:nothing'} nonce:{programs.nonce()} "


def weights_check_script(name):
    """Passes the weights that hold the Model's word, given to it as /run/drome/output."""
    word = programs.q(PASS_WORD.format(name))
    return (f"grep -q {word} /run/drome/output 2>/dev/null && exit 0; "
            f"cat /run/drome/output/* 2>/dev/null | grep -q {word} && exit 0; exit 1")


def weights_model_manifest(project, name, weights):
    """Version 1 of the Model `name`, the owner's, naming `weights` and no endpoint, declared into
    `project`: a version a registration can be compared with."""
    return {"apiVersion": "drome/v0", "kind": "Model", "metadata": {"name": name, "version": 1, "project": project},
            "spec": {"weights": weights, "contextWindow": WINDOW, "price": dict(FREE)}}


def weights_check_manifest(w, project, name):
    """The Check of the adoption's one case, declared into `project`."""
    check = WEIGHTS_CHECK.format(name)
    w.checks[check] = weights_check_script(name)
    m = w.check_manifest(check)
    m["metadata"]["project"] = project
    return m


def adoption_policy_manifest(w, project, name):
    """The Policy of `project` the registering job names: the owner its approver, and the adoption
    of the Model `name`, one case and a margin of 1."""
    spec = {"approvers": [w.me()],
            "adoption": [{"kind": "Model", "name": name, "cases": [{"check": WEIGHTS_CHECK.format(name)}],
                          "margin": 1}]}
    if w.channel:
        spec["notify"] = w.channel
    return {"apiVersion": "drome/v0", "kind": "Policy",
            "metadata": {"name": ADOPTION_POLICY.format(name), "version": 1, "project": project}, "spec": spec}


def registering_script():
    """Reads its input, registers it with drome_register, prints drome's status line, which drome's
    log keeps, and hands over bytes of its own. The owner's allow starts a new attempt, which
    registers the same weights again: they do not beat themselves, so that call is refused with
    nobody asked, and the attempt hands over."""
    return "; ".join([ex.inputs_read(), "set -- $ds", ex.answered("g", rg.register_request("1", dict(MODEL_TERMS))),
                      'printf "%s\\n" "$gs"', programs.emit_unique(REGISTERER)])


def registering_doc(w, job, project, name, text):
    """The job `job` of `project`: `p1` hands over the candidate's weights, `text`, and `g1`, an
    effect node declaring that it registers the Model `name`, registers them."""
    producer = ex.program(w, programs.emit(json.dumps(text)),
                          output={"strength": "executable", "checks": ["drome/nonempty"]})
    registerer = ex.program(w, registering_script(), touches="effect", registers={"kind": "Model", "name": name})
    return ex.job_doc(w, job, project, [(REGISTERER, registerer), (PRODUCER, producer)],
                      {REGISTERER: [{"from": PRODUCER}]}, policy=ADOPTION_POLICY.format(name))


def registration_of(doc):
    got = doc.get("registration") if isinstance(doc, dict) else None
    return got if isinstance(got, dict) else None


def registered_model(w, project, name, job):
    """`name` in `project` at version 1, the owner's, and at version 2, registered by `job` of
    `project` and allowed by the owner, the job then finished: kept with what `object` reads of
    each version there, the registration's record and its receipt."""
    store = WEIGHTS_DATASET.format(name)
    pj.registered(w, pj.OWNER, dataset_manifest(w, project, store))
    got = w.api.import_artifact(store, weights_text(name, False).encode())
    current = got.get("digest") if isinstance(got, dict) else None
    if not isinstance(current, str) or len(current) != 64:
        raise AssertionError(f"import_artifact({store}) answered {got!r}, not {{\"digest\"}}")
    for m in (weights_model_manifest(project, name, current), weights_check_manifest(w, project, name),
              adoption_policy_manifest(w, project, name)):
        pj.registered(w, pj.OWNER, m)
    answer = ex.submit(w, registering_doc(w, job, project, name, weights_text(name, True)))
    ex.admitted(answer, f"the job {job} of {project} registering {name}")
    job_id = answer["job"]

    def told():
        lg = Log(w.api.view(job=job_id, show="log")["records"])
        return (f"its comparison records are {json.dumps([r['body'] for r in lg.kind('comparison')])[:600]}, the "
                f"closings of its registrations {json.dumps([r['body'] for r in rg.register_records(lg)[1]])[:600]}")

    def asked():
        nodes = ls.job_state(w, job_id).get("nodes") or {}
        found = [q for q in (nodes.get(REGISTERER) or {}).get("questions") or []
                 if q.get("open") and rg.is_registration(q)]
        if not found and ls.final(w, job_id):
            raise AssertionError(f"{job} ended with no registration offered to the owner: {told()}")
        return found or None
    question = ls.wait(f"the registration's question of {job}", asked, timeout=rg.WAIT)[0]
    w.api.answer(job_id, question["question"], "allow")
    ls.wait(f"the outcome of {job}, its registration allowed", lambda: ls.final(w, job_id), timeout=rg.WAIT)
    candidate = ex.published(w, job, PRODUCER)
    reads = {v: read(w, "Model", name, project, v) for v in (1, 2)}
    for v, r in reads.items():
        if r["refused"] or not isinstance(r["answer"], dict):
            raise AssertionError(f"drome refused the owner's read of the Model {name} of {project} at version "
                                 f"{v}: {json.dumps(r['answer'])[:300]}; {told()}")
    reg = registration_of(reads[2]["answer"])
    if reg is None or reg.get("job") != job_id or reg.get("digest") != candidate or not isinstance(
            reg.get("receipt"), str) or registration_of(reads[1]["answer"]) is not None:
        raise AssertionError(
            f"version 2 of {name} reads in {project} with the registration {reg!r}, and version 1 with "
            f"{reads[1]['answer'].get('registration')!r}: not version 2 alone registered by {job}, {job_id}, "
            f"from {candidate}, with a receipt; {told()}")
    receipt = {"digest": reg["receipt"], "stored": json.loads(w.api.artifact(reg["receipt"])),
               "answer": w.api.artifact(candidate, receipt=True)}
    return keep(w, "Model", name, project, [1, 2], job=job, job_id=job_id, candidate=candidate,
                registration=copy.deepcopy(reg), receipt=receipt,
                specs={v: r["answer"].get("spec") for v, r in reads.items()})


def read_there(w, rec, version, to=DEFAULT):
    """The owner's read of one version of the moved object in `to`: (the answer, the problems that
    keep it from reading there as the version it was)."""
    now = read(w, rec["kind"], rec["name"], to, version)
    what = f"version {version} of {rec['name']} in {to}"
    doc = now["answer"] if isinstance(now["answer"], dict) else {}
    if now["refused"]:
        return {}, [f"{what} is refused: {json.dumps(now['answer'])[:300]}"]
    problems = []
    if (doc.get("project"), doc.get("version")) != (to, version):
        problems.append(f"{what} reads as version {doc.get('version')!r} of {doc.get('project')!r}")
    if doc.get("spec") != rec["specs"][version]:
        problems.append(f"{what} reads with the spec {json.dumps(doc.get('spec'))[:300]}, not "
                        f"{json.dumps(rec['specs'][version])[:300]}")
    return doc, problems


def registration_problems(w, rec, version, to=DEFAULT):
    """What keeps the registered version from reading in `to` with the registration it read with
    where it was, field for field, naming the job, the artifact's digest and its receipt."""
    doc, problems = read_there(w, rec, version, to)
    if not doc:
        return problems
    before, now = rec["registration"], doc.get("registration")
    if not isinstance(now, dict):
        return problems + [f"it reads with the registration {now!r}; in {rec['project']} it read with "
                           f"{json.dumps(before)[:600]}"]
    problems += [f"its registration's {k} is {now.get(k)!r}, and was {before.get(k)!r} in {rec['project']}"
                 for k in sorted(set(before) | set(now)) if now.get(k) != before.get(k)]
    want = (("job", rec["job_id"]), ("digest", rec["candidate"]), ("receipt", rec["receipt"]["digest"]))
    problems += [f"its registration names the {k} {now.get(k)!r}, not {v}, {rec['job']}'s" for k, v in want
                 if now.get(k) != v]
    return problems


def no_registration_problems(w, rec, version, to=DEFAULT):
    """What keeps the version the owner applied from reading in `to` with no registration."""
    doc, problems = read_there(w, rec, version, to)
    if doc and doc.get("registration") is not None:
        problems.append(f"it reads with the registration {json.dumps(doc['registration'])[:600]}")
    return problems


def receipt_problems(w, rec, version, to=DEFAULT):
    """What keeps the receipt the version names in `to` from being served as it was before the
    move: by its own digest, and as the receipt of the artifact the version was registered from."""
    doc, problems = read_there(w, rec, version, to)
    reg = registration_of(doc)
    if reg is None or not isinstance(reg.get("receipt"), str):
        return problems + [f"version {version} of {rec['name']} names no receipt in {to}: its registration "
                           f"reads {doc.get('registration')!r}"]
    before = rec["receipt"]
    try:
        stored = json.loads(w.api.artifact(reg["receipt"]))
        answer = w.api.artifact(rec["candidate"], receipt=True)
    except (AssertionError, ValueError) as e:
        return problems + [f"the receipt {reg['receipt']} is not served: {str(e)[:400]}"]
    if stored != before["stored"]:
        problems.append(f"the receipt {reg['receipt']} holds {json.dumps(stored)[:400]}, and held "
                        f"{json.dumps(before['stored'])[:400]} before the move")
    if answer != before["answer"]:
        problems.append(f"the receipt of {rec['candidate']} answers {json.dumps(answer)[:400]}, and answered "
                        f"{json.dumps(before['answer'])[:400]} before the move")
    return problems


# --- BS-987: an outside Model of shared, approved for two projects, moved


def shared_outside_model(w, name, projects):
    """The outside Model `name`, a test model of its own, registered by the owner into `shared` and
    approved for each of `projects`; no job and no Schedule names it."""
    o = ex.mark_model_outside(w, name)
    for project in projects:
        w.api.approve("Model", name, o["version"], project)
    standing = approvals_of(w, name)
    if sorted((a.get("project"), a.get("version")) for a in standing) != sorted((p, o["version"]) for p in projects):
        raise AssertionError(f"the approvals of {name} are {standing}, not one for each of {list(projects)} at "
                             f"version {o['version']}")
    versions = [o["version"]]
    return keep(w, "Model", name, pj.SHARED, versions, approved_for=list(projects),
                specs=specs(w, "Model", name, pj.SHARED, versions))


def ended_problems(w, rec, why, by):
    """What keeps the approvals from holding none of the moved Model, and with `all` each it held
    as ended, `why`, by `by`, at the time of its move."""
    got = move_of(w, rec["kind"], rec["name"])
    problems = []
    if od.made_or_none(got) is None:
        problems.append(f"the move was refused: {ls.text_of(got)[:300]}")
    standing = approvals_of(w, rec["name"])
    if standing:
        problems.append(f"the approvals hold {json.dumps(standing)[:600]}")
    held = [a for a in od.approvals(w, all_=True) if (a.get("kind"), a.get("name")) == ("Model", rec["name"])]
    ended = [a for a in held if a.get("ended") is not None]
    if sorted(str(a.get("project")) for a in ended) != sorted(rec["approved_for"]):
        problems.append(f"the approvals with all hold, as ended, those for "
                        f"{[a.get('project') for a in ended]}, not for {rec['approved_for']}: "
                        f"{json.dumps(held)[:600]}")
    for a in ended:
        what, e = f"the approval for {a.get('project')}", a["ended"]
        if not isinstance(e, dict) or sorted(e) != ["at", "by", "why"]:
            problems.append(f"{what} carries ended {e!r}, not {{\"at\", \"by\", \"why\"}}")
            continue
        if e["why"] != why:
            problems.append(f"{what} is ended as {e['why']!r}, not {why}")
        if e["by"] != by:
            problems.append(f"{what} is ended by {e['by']!r}, not {by}")
        problems += ls.at_problems(f"the end of {what}", e["at"], got["asked"], got["answered"])
    return problems


def model_job_doc(w, model, project=DEFAULT):
    """A job of `project` whose one node runs on `model`."""
    return ex.job_doc(w, MODEL_JOB, project, [(ls.NODE, ex.agent(model))])


def approve_there(w, rec, project):
    """The owner approves the moved Model, at its version, for `project`: what drome answered."""
    return ob.client_call(w, OWNER, "approve", rec["kind"], rec["name"], rec["versions"][-1], project)
