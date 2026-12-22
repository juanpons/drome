# SPDX-License-Identifier: Apache-2.0
"""Area 7.1's support: Datasets that grow (BEHAVIOUR-SPECS.md, 7.1; ARCHITECTURE.md, "drome's API,
from area 7.1").

- **`ds-history`** is a Dataset of `default`, declared by the owner, the tests' own user, internal
  and trusted, into which the Background imports one item of the scenario's own: version 1 of its
  series. "Version" here is always the series version, never the manifest's ("A Dataset's
  versions"). BS-238 declares it again, public, which changes its declaration and adds no item.
- **`ap1`** is a program effect node of a job of `default`, `jap`, declaring `appendsTo:
  ds-history` ("For the test session"). It declares no approval mode, so it makes its acts at once
  (FS-34 binds the mode `each`; `preApproved` lists tools by their target argument, which drome's
  own tools have none of), and every input it reads is trusted, so FS-165 raises no question
  either: that is what "pre-approved" is here. A question drome raises all the same is left open,
  and fails the step that waits, naming it.
- **An append** is a call of `drome_append` through `POST /v1/tool/call`, as a program calls
  `drome_export` (area 6.2), each item `{"content": <text>}`, and `"supersedes"` for a correction.
  Each text holds a nonce of the scenario's own, so that no other import or append labels its
  bytes (area 2.5). The program reports each answer, its status line and body, through REPORTER,
  then hands over bytes of its own.
- **BS-236's two nodes** call `drome_append` the same way: a program derivation, and a program
  effect node declaring no `appendsTo`, each the one node of a job of its own.
- **BS-238's private read** is an item of `ds-p-4711`, a Dataset of `default` private to `p-4711`
  and trusted (support/erasure.py, dataset), which `ap1` declares as an input and reads before it
  appends.
- **BS-239's reader `jr`** has two program nodes, each declaring `ds-history` as an input: `r0`,
  held at its output by the seam `hold_attempt` until `ap1` has appended, and `r1`, its result,
  which also reads the output of `r0`, so that its `ready` record is written after the append.
- **BS-240's second delivery** is the seam `redeliver(job, call)` on `ap1`'s one settled append,
  the call named by drome's answer to the program ("The redelivery seam"): drome's own loop never
  sends a call twice.
- **What drome holds of a Dataset** is read through `dataset(name)`, `dataset_version(name, v)`
  and `dataset_item(name, n)` ("Reading a Dataset"), never from its tables.
"""
import json

from support import erasure as er
from support import exports as ex
from support import programs
from support import projects as pj
from support.records import Log, name_of, written
from support.world import REPORTER

DEFAULT = "default"
HISTORY = "ds-history"
APPENDER = "ap1"
APPEND_JOB = "jap"
APPEND_TOOL = "drome_append"
PRIVATE_DATASET = "ds-p-4711"
READER_JOB = "jr"
HELD, RESULT = "r0", "r1"    # jr's held node, and its result, which reads the output of HELD
INTERNAL = {"confidentiality": {"level": "internal"}, "use": [], "integrity": "trusted"}
PUBLIC = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}
WAIT = ex.WAIT
NOT_ENDED = ex.NOT_ENDED


def state(w):
    return w.series


def require(w):
    """Projects are built, and so is area 7.1, or the step fails as not implemented."""
    pj.require(w)
    if "7.1" not in w.areas_built():
        raise AssertionError("not implemented: drome's build does not list area 7.1, whose Datasets "
                             "grow by appends, each a new version")


# --- the Dataset


def declare(w, name, labels):
    """The Dataset `name` of `default`, declared by the owner with `labels`: a new manifest version
    each time, which adds no item."""
    w.datasets[name] = labels
    w.apply([w.dataset_manifest(name)])


def text(what):
    """The text of an item, unique to the scenario."""
    return f"{what} {programs.nonce()}"


def import_item(w, name):
    """One item imported into `name`, as the owner imports: {"digest", "version", "item", "data"}."""
    data = json.dumps(text(f"item of {name}")).encode()
    got = w.api.import_artifact(name, data)
    if not isinstance(got, dict) or not isinstance(got.get("digest"), str) or len(got["digest"]) != 64:
        raise AssertionError(f"import_artifact({name}) answered {got!r}, not {{\"digest\", \"dataset\", "
                             "\"version\", \"item\"}")
    w.imported.setdefault(name, []).append(got["digest"])
    return dict(got, data=data)


def history(w):
    """BS-235's Background: `ds-history`, internal and trusted, holding one imported item, which
    drome says is item 1 of version 1."""
    declare(w, HISTORY, INTERNAL)
    got = import_item(w, HISTORY)
    assert (got.get("version"), got.get("item")) == (1, 1), (
        f"import_artifact({HISTORY}) answered {({k: v for k, v in got.items() if k != 'data'})!r}: the "
        "first import into a Dataset of no items makes item 1 and version 1 of its series")
    state(w)["first"] = {"digest": got["digest"], "data": got["data"]}
    return got


def first(w):
    got = state(w).get("first")
    if not got:
        raise AssertionError(f"the scenario imported no first item into {HISTORY}")
    return got


# --- reading a Dataset ("Reading a Dataset")


def dataset(w, name=HISTORY):
    got = w.api.dataset(name)
    if not isinstance(got, dict) or not isinstance(got.get("version"), int) \
            or not isinstance(got.get("versions"), list):
        raise AssertionError(f"dataset({name}) answered {got!r}, not {{\"name\", \"project\", "
                             "\"version\", \"versions\"}")
    return got


def version_numbers(got):
    return [v.get("version") for v in got["versions"] if isinstance(v, dict)]


def version(w, v, name=HISTORY):
    """dataset_version(name, v): its items, [{"item", "digest"}], in order."""
    got = w.api.dataset_version(name, v)
    items = got.get("items") if isinstance(got, dict) else None
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items) \
            or got.get("version") != v:
        raise AssertionError(f"dataset_version({name}, {v}) answered {got!r}, not {{\"name\", "
                             f"\"version\": {v}, \"items\": [{{\"item\", \"digest\"}}...]}}")
    return items


def item(w, n, name=HISTORY):
    got = w.api.dataset_item(name, n)
    if not isinstance(got, dict) or got.get("item") != n or not got.get("digest"):
        raise AssertionError(f"dataset_item({name}, {n}) answered {got!r}, not the record of item {n}")
    return got


def at_version(w, v, name=HISTORY):
    """`name` is at version `v`: dataset() says so, and lists no version past it."""
    got = dataset(w, name)
    numbers = version_numbers(got)
    assert got["version"] == v and max(numbers, default=None) == v, (
        f"{name} is at version {got['version']}, with the versions {numbers}; the scenario expects "
        f"version {v}")
    return got


def resolves(w, digest, data, what):
    got = w.api.artifact(digest)
    assert got == data, f"{what}, {digest}, resolves to {got[:200]!r}, not {data[:200]!r}"


# --- ap1, and the job it appends in


def appender(w):
    """What the scenario has said of ap1 so far: the Datasets it reads, then its appends."""
    got = state(w).get("ap1")
    if got is None:
        raise AssertionError(f"the scenario declared no {APPENDER}")
    return got


def declare_appender(w, dataset_name):
    if dataset_name != HISTORY:
        raise AssertionError(f"the scenario's appender appends to {HISTORY}, not to {dataset_name}")
    state(w)["ap1"] = {"reads": [], "appends": []}


def content(what, supersedes=None):
    """An item of an append: its text, unique to the scenario, and the item it supersedes."""
    entry = {"content": text(what)}
    if supersedes is not None:
        entry["supersedes"] = supersedes
    return entry


def append_request(items):
    body = json.dumps({"tool": APPEND_TOOL, "arguments": {"items": items}})
    return f"{programs.UNIT} POST /v1/tool/call {programs.q(body)}"


def appending(job, node, appends, reads=False):
    """A program that reads every input it is given, when `reads`, then makes each append of
    `appends`, a list of items each, reporting drome's answer to each, then hands over bytes of its
    own."""
    parts = [ex.inputs_read()] if reads else []
    for k, items in enumerate(appends):
        parts += [ex.answered(f"a{k}", append_request(items)), ex.report("append", job, node, f"a{k}")]
    parts.append(programs.emit_unique(node))
    return "; ".join(parts)


def appender_doc(w):
    """jap: ap1 alone, a program effect node declaring appendsTo ds-history, reading the Datasets
    the scenario gave it."""
    plan = appender(w)
    spec = ex.program(w, appending(APPEND_JOB, APPENDER, plan["appends"], reads=bool(plan["reads"])),
                      [REPORTER], touches="effect", appendsTo=HISTORY)
    inputs = {APPENDER: [{"dataset": d} for d in plan["reads"]]} if plan["reads"] else None
    return ex.job_doc(w, APPEND_JOB, DEFAULT, [(APPENDER, spec)], inputs)


def trying_doc(w, name, node, extra):
    """A job of one program node that tries one append of one item to ds-history; `extra` is what
    the node declares beside: nothing for a derivation, `touches: effect` for an effect node."""
    items = [content(f"{node}'s item")]
    spec = ex.program(w, appending(name, node, [items]), [REPORTER], **extra)
    return ex.job_doc(w, name, DEFAULT, [(node, spec)])


def never_answer(node, question):
    return None


def run(w, doc):
    """Submits `doc`, which drome must admit, and waits until each of its nodes has ended. A question
    left open — none is answered — fails the step, naming it. REPORTER, which its programs report
    through, is registered first."""
    name = doc["metadata"]["name"]
    w.ensure_reporter()
    ex.admitted(ex.submit(w, doc), name)
    job = ex.job_of(w, name)["job"]
    nodes = [n["name"] for n in doc["spec"]["nodes"]]

    def ended():
        got = (w.api.view(job=job, show="state") or {}).get("nodes") or {}
        asked = [dict(q, node=n) for n, info in got.items() for q in (info or {}).get("questions") or []
                 if q.get("open")]
        if asked:
            raise AssertionError(f"{name} asks {asked}, which the scenario does not expect: its node "
                                 "declares no approval mode and reads only trusted content")
        found = {n: (got.get(n) or {}) for n in nodes}
        return found if all(s.get("state") not in NOT_ENDED for s in found.values()) else None
    return ex.wait(w, f"the end of {', '.join(nodes)} in {name}", ended, never_answer)


def reports(w, job):
    """What the job's program reported of each append, in order: {"status", "body", "text"}."""
    return [ex.answer_of(r) for r in ex.reported(w, "append", job)]


def appended(w, n):
    """ap1's job, run with the appends the scenario gave it: each must be answered settled."""
    plan = appender(w)
    if len(plan["appends"]) != n:
        raise AssertionError(f"{APPENDER} was given {len(plan['appends'])} appends, not {n}")
    states = run(w, appender_doc(w))
    got = reports(w, APPEND_JOB)
    assert len(got) == n, (f"{APPENDER} reported {len(got)} answers to its {n} appends ({states}): "
                           f"{got}")
    for k, a in enumerate(got):
        assert a["status"] == 200 and isinstance(a["body"], dict) and a["body"].get("outcome") == "settled", (
            f"drome answered append {k + 1} of {APPENDER} {a['status']} {a['text'][:300]!r}, not "
            "{\"outcome\": \"settled\", \"call\", \"result\"}")
    return got


def append_results(w):
    """The settlement results of ap1's appends, as the answers carried them: {"dataset", "version",
    "items"}."""
    out = []
    for a in reports(w, APPEND_JOB):
        result = a["body"].get("result") if isinstance(a["body"], dict) else None
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except ValueError:
                pass
        out.append(result)
    return out


def of_call(log, call):
    return [r for r in log.records if r["body"].get("call") == call]


def redeliver(w):
    """BS-240's second delivery: the seam redeliver on ap1's one settled append, its call id read from
    drome's answer to the program. Notes the call, the answer, and how many records of the job's log
    name the call before and after."""
    answers = reports(w, APPEND_JOB)
    call = answers[0]["body"].get("call") if answers and isinstance(answers[0]["body"], dict) else None
    if not call:
        raise AssertionError(f"drome's answer to {APPENDER}'s append names no call: {answers}")
    job = ex.job_of(w, APPEND_JOB)["job"]
    before = len(of_call(Log(w.api.view(job=job, show="log")["records"]), call))
    answer = w.api.seam("redeliver", job, call)
    after = len(of_call(Log(w.api.view(job=job, show="log")["records"]), call))
    state(w)["again"] = {"call": call, "answer": answer, "before": before, "after": after}
    return answer


# --- what a refused append leaves


def refused_answer(a):
    """Whether drome's answer to a program's call is a refusal: a status that is not 2xx, an
    outcome `refused`, or a body holding an error."""
    if a["status"] is None:
        raise AssertionError(f"the program reported no status line from drome: {a!r}")
    body = a["body"] if isinstance(a["body"], dict) else {}
    return not 200 <= a["status"] < 300 or body.get("outcome") == "refused" or "error" in body


def append_records(log):
    """The records naming a call of drome_append: (intents, closings)."""
    def is_append(r):
        target = r["body"].get("target")
        return name_of(target.get("name") if isinstance(target, dict) else target) == APPEND_TOOL
    return [r for r in log.kind("intent") if is_append(r)], [r for r in log.kind("closing") if is_append(r)]


def assert_refused(w, name, code):
    """The one append of the job `name` was refused before it was made: answered as a refusal naming
    `code`; closed `refused`, its reason starting with `code`; no intent."""
    got = reports(w, name)
    assert len(got) == 1, f"the program of {name} reported {len(got)} answers to its one append: {got}"
    a = got[0]
    assert refused_answer(a) and code in a["text"], (
        f"drome answered the append of {name} {a['status']} {a['text'][:300]!r}; the scenario expects "
        f"it refused, {code}")
    log = Log(w.api.view(job=ex.job_of(w, name)["job"], show="log")["records"])
    intents, closings = append_records(log)
    assert not intents, (f"the job log of {name} holds an intent of the append, {[r['body'] for r in intents]}: "
                         "an append refused before it is made has none")
    refused = [r for r in closings if r["body"].get("outcome") == "refused"
               and code in str([r["body"].get("reason"), written(w.api, r)])]
    assert refused, (f"the job log of {name} closes no call of {APPEND_TOOL} refused with {code}: "
                     f"{[r['body'] for r in closings]}")


# --- jr, the reader admitted at version 1


def reader_doc(w):
    """jr: r1, its result, reading the output of r0 and ds-history; r0 reading ds-history. Each reads
    every input it is given, then hands over bytes of its own."""
    nodes = [(RESULT, ex.program(w, er.reads_inputs(RESULT))), (HELD, ex.program(w, er.reads_inputs(HELD)))]
    inputs = {RESULT: [{"from": HELD}, {"dataset": HISTORY}], HELD: [{"dataset": HISTORY}]}
    return ex.job_doc(w, READER_JOB, DEFAULT, nodes, inputs)


def admit_reader(w):
    """jr admitted while ds-history is at version 1, r0 held at its output from then on."""
    at_version(w, 1)
    doc = reader_doc(w)
    ex.admitted(ex.submit(w, doc), READER_JOB)
    job = ex.job_of(w, READER_JOB)["job"]
    w.api.seam("hold_attempt", job, HELD)
    state(w)["held"] = job
    w.wait_attempt(HELD, 1, job)
    return job


def release_reader(w):
    job = state(w).get("held")
    if not job:
        raise AssertionError(f"{READER_JOB} is not held")
    w.api.seam("hold_attempt", job, HELD, release=True)
    state(w)["held"] = None


def published_by(w, job, node):
    return [r for r in Log(w.api.view(job=job, show="log")["records"]).kind("publication") if r["body"].get("node") == node]


def reader_ended(w):
    """Waits until both of jr's nodes have ended; their states."""
    return ex.ended(w, READER_JOB, [RESULT, HELD], never_answer)
