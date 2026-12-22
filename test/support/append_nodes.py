# SPDX-License-Identifier: Apache-2.0
"""Area 12.2's support: a node that appends its inputs (BEHAVIOUR-SPECS.md, 12.2; FUNCTIONAL-SPECS.md,
FS-953). It builds on area 7.1's reading of a Dataset (support/datasets.py).

- **A step that needs this area fails as not implemented** until drome's build lists area 12.2: the
  Given, before anything is set up.
- **`corpus-text`** is a Dataset of `default`, public and trusted, declared by the owner and holding
  one imported item of text, so that it has a version and an item before the job runs.
- **The job** is `jap` of `default`, declared by the owner: `text`, a program node that hands over a
  JSON string of the scenario's own, its "text item"; and `ap12`, the append node, the job's result,
  as SCHEMA.yaml's sample has it: `executes: append`, `touches: effect`, `appendsTo: corpus-text`,
  reading `text`, or reading nothing, or declaring a program too. The node declares no approval
  mode and reads only trusted content, so no approval is asked; a question the job leaves open
  fails the step, naming it.
- **"`owner` applies the job"** keeps drome's answer whatever it is; an admitted job runs until its
  two nodes have ended.
- **"No unit is started for the append node"**: every unit drome lists for the job, and every
  container containerd holds labelled with the job, is of an attempt of `text`. The decision of the
  job's contract is held, as for every job the harness submits (World.hold_decisions), so that no
  Check's unit runs on the append node's output.
- **"The append node fails"** reads its class and reason in the `attempt-ended` record of its failed
  attempt with its written text, or, where the node has no attempt, in the records of the job's
  log that name the node. The node's state is not asserted: a node whose attempt failed
  `capability` with no pool to escalate to is `blocked` on a question for a person (FS-102).
"""
import copy
import json

from support import datasets as ds
from support import programs
from support.records import Log, written

AREA = "12.2"
CORPUS = "corpus-text"
JOB, TEXT, APPEND = "jap", "text", "ap12"
WAIT = 120.0
NOT_ENDED = ("admitted", "running", None)   # a blocked node has ended, for what the Thens read
SHAPES = ('reading "text", appending to "corpus-text"',
          'reading "text", appending to "corpus-text", with a program',
          'reading nothing, appending to "corpus-text"')


def state(w):
    return w.proj.setdefault("append nodes", {})


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which drome "
                             "appends the inputs of a node that executes append itself")


# --- the manifests, each a pure function of what it names


def append_entry(dataset, reads=(), program=None, name=APPEND):
    """The append node (SCHEMA.yaml, FS-953): what it appends to, the nodes it reads, and the
    program BS-946's second row gives it."""
    entry = {"name": name, "executes": "append", "touches": "effect", "appendsTo": dataset}
    if reads:
        entry["inputs"] = [{"from": n} for n in reads]
    if program is not None:
        entry["program"] = copy.deepcopy(program)
    return entry


def shaped(shape, dataset, text_node, program):
    """The append node of one of BS-946's rows."""
    if shape not in SHAPES:
        raise AssertionError(f"BS-946's rows are {'; '.join(SHAPES)}, not {shape!r}")
    reads = () if shape.startswith("reading nothing") else (text_node,)
    return append_entry(dataset, reads, program if shape.endswith("with a program") else None)


def job_doc(w, shape, text):
    """`jap`: `text` handing over `text` as a JSON string, and the append node of `shape`, the job's
    result."""
    spec = {"program": {"image": w.program_image(), "script": programs.emit(json.dumps(text))}, "tools": []}
    doc = w.job_doc(JOB, [(TEXT, spec)])
    program = {"image": w.program_image(), "command": ["/bin/sh", "-c", programs.done()]}
    doc["spec"]["nodes"].append(shaped(shape, CORPUS, TEXT, program))
    doc["spec"]["result"] = APPEND
    return doc


# --- the scenario


def background(w, text_node, shape):
    """`corpus-text` with its first item, and the job of `shape`, not yet applied."""
    require(w)
    if text_node != TEXT:
        raise AssertionError(f"the area's node that writes a text item is {TEXT}, not {text_node!r}")
    s = state(w)
    ds.declare(w, CORPUS, dict(ds.PUBLIC))
    ds.import_item(w, CORPUS)
    before = ds.dataset(w, CORPUS)
    s["before"] = {"version": before["version"], "items": ds.version(w, before["version"], CORPUS)}
    s["text"] = f"a text item {programs.nonce()}"
    s["doc"] = job_doc(w, shape, s["text"])
    s["shape"] = shape


def apply(w, who):
    """The owner's apply of the job: drome's answer kept; an admitted job run until its nodes ended."""
    require(w)
    if who != "owner":
        raise AssertionError(f"the step is about owner, not {who}")
    s = state(w)
    if "doc" not in s:
        raise AssertionError("the scenario gave no job with an append node before this step")
    from support import objects as ob
    from support.world import objects
    # As World.submit does, but for an apply drome refuses as a whole, as it may one the schema
    # refuses: that is kept as the job's entry, `refused`, its reasons the refusal.
    sent = w.qualify([copy.deepcopy(s["doc"])])
    w.ensure_channel()
    w.ensure_contract_checks(sent)
    w.hold_decisions(sent)
    answered = ob.client_call(w, "owner", "apply", sent)
    if answered["refused"]:
        got = {"kind": "Job", "name": JOB, "outcome": "refused", "reasons": answered["answer"]}
    else:
        got = objects(answered["answer"], sent, expect=False)[0]
    s["answer"] = got
    s["job"] = got.get("job")
    if not s["job"]:
        return got
    w.helper_jobs.append(s["job"])

    def ended():
        nodes = (w.api.view(job=s["job"], show="state") or {}).get("nodes") or {}
        asked = [dict(q, node=n) for n, info in nodes.items() for q in (info or {}).get("questions") or []
                 if q.get("open")]
        if asked:
            return {"asked": asked}
        found = {n: (nodes.get(n) or {}).get("state") for n in (TEXT, APPEND)}
        return found if all(v not in NOT_ENDED for v in found.values()) else None
    try:
        s["ended"] = w.wait_for(f"the end of {TEXT} and {APPEND} in {JOB}", ended, WAIT)
    except AssertionError:
        s["ended"] = None   # the Then says what there is instead
    return got


def answer(w):
    got = state(w).get("answer")
    if got is None:
        raise AssertionError("the owner applied no job with an append node before this step")
    return got


def job(w):
    s = state(w)
    if not s.get("job"):
        got = answer(w)
        raise AssertionError(f"drome did not admit the job with the append node: {got.get('outcome')!r}, "
                             f"{json.dumps(got.get('reasons'), ensure_ascii=False)[:600]}")
    return s["job"]


def log(w):
    return Log(w.api.view(job=job(w), show="log")["records"])


def node_states(w):
    nodes = (w.api.view(job=job(w), show="state") or {}).get("nodes") or {}
    return {n: {k: (nodes.get(n) or {}).get(k) for k in ("state", "outcome")} for n in (TEXT, APPEND)}


def text_output(w):
    """The digest of what `text` published."""
    found = [r["body"].get("artifact") for r in log(w).kind("publication") if r["body"].get("node") == TEXT]
    if not found or not found[-1]:
        raise AssertionError(f"the job's log holds no publication of {TEXT}: the nodes are {node_states(w)}")
    return found[-1]


def gained_problems(w):
    """What keeps `corpus-text` from having gained one version holding one item more, whose digest
    is `text`'s output's."""
    s = state(w)
    before = s["before"]
    now = ds.dataset(w, CORPUS)
    problems = []
    if now["version"] != before["version"] + 1:
        problems.append(f"{CORPUS} is at version {now['version']}, and was at {before['version']}")
        return problems + [f"the nodes are {node_states(w)}"]
    items = ds.version(w, now["version"], CORPUS)
    old = [i.get("digest") for i in before["items"]]
    new = [i.get("digest") for i in items]
    if len(new) != len(old) + 1 or new[:len(old)] != old:
        problems.append(f"its version {now['version']} holds the items {new}, not those of version "
                        f"{before['version']}, {old}, and one more")
        return problems
    want = text_output(w)
    if new[-1] != want:
        problems.append(f"its new item's digest is {new[-1]}, not that of {TEXT}'s output, {want}")
    return problems


def unit_problems(w):
    """What shows a unit started for the append node: a unit, or a container of the job, that is
    not of an attempt of `text`."""
    from doubles import sandbox
    from support import runtime
    lg = log(w)
    of_text = {a.get("attempt") for a in lg.attempts_of(TEXT)}
    problems = []
    units = w.units(job(w))
    for u in units:
        if u.get("attempt") not in of_text:
            problems.append(f"drome lists the unit {w.unit_id(u)}, role {u.get('role')!r}, of the attempt "
                            f"{u.get('attempt')!r}, which is none of {TEXT}'s")
    for cid in runtime.containers(**{"drome.job": job(w)}):
        owner = sandbox.labels_of(cid).get("drome.attempt")
        if owner not in of_text:
            problems.append(f"containerd holds the container {cid} of the job, of the attempt {owner!r}")
    if not units:
        problems.append(f"drome lists no unit of the job at all, not even {TEXT}'s: the nodes are "
                        f"{node_states(w)}")
    return problems


def failure(w):
    """(class, text) of the append node's failure: its failed attempt's `attempt-ended` record with
    its written reason, or the records of the job's log that name the node."""
    lg = log(w)
    mine = {a.get("attempt") for a in lg.attempts_of(APPEND)}
    for r in lg.kind("attempt-ended"):
        b = r["body"]
        if b.get("attempt") in mine and b.get("outcome") == "failed":
            try:
                reason = written(w.api, r).get("reason")
            except AssertionError:
                reason = None
            return b.get("class"), json.dumps(reason, ensure_ascii=False) + "\n" + json.dumps(b, ensure_ascii=False)
    named = [r for r in lg.records if r["body"].get("node") == APPEND and r.get("kind") != "admitted"]
    texts, cls = [], None
    for r in named:
        b = r["body"]
        cls = cls or b.get("class")
        texts.append(json.dumps(b, ensure_ascii=False))
        try:
            texts.append(json.dumps(written(w.api, r), ensure_ascii=False))
        except AssertionError:
            pass
    return cls, "\n".join(texts)
