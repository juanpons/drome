# SPDX-License-Identifier: Apache-2.0
"""Area 6.2's support: what crosses between projects, and what comes from outside (BEHAVIOUR-SPECS.md,
6.2; ARCHITECTURE.md, "drome's API, from area 6.2").

- **Projects.** `pa` and `pb` are declared by the owner, the tests' own user, as area 6.1's steps
  declare them (support/projects.py); `pb` lists `pa` in `acceptsExportsFrom` when a step says it
  accepts its exports. The owner declares and submits everything here, so drome is not started with
  `--owner`.
- **A job of this area** has one node or several, each a program, or an agent on a test model; the
  result node is named first, so that the job's contract is decided only once the node the scenario
  watches has run. Its acceptance contract's Check is declared into its project, and a job that may
  act names a Policy of its project whose approver is the tests' own user, who answers what the
  step decides (ARCHITECTURE.md: an export is an act, under "the approval and integrity rules of any
  act under the job's policy").
- **An export** is a program effect node calling `drome_export` through `POST /v1/tool/call` with the
  first digest `GET /v1/attempt` lists among its inputs, as "For the test session" offers. The
  program reports drome's answer, its status line and its body, through REPORTER, as every program
  of the harness reports (support/programs.py); the steps read that report, the job log, and the
  receiving project's imports.
- **A read across projects** is a program calling `drome_read`, and `GET /v1/artifacts/<digest>`
  for its own import, reporting each answer the same way.
- **What drome answered** is read in each shape ARCHITECTURE.md leaves open: an import record's
  versions as a list or under "versions", the imports and the approvals as a list or under a key.
"""
import copy
import json
import time

from support import programs
from support import projects as pj
from support.records import Log, name_of, written
from support.world import REPORTER, RUNNING

OWNER = pj.OWNER
PA, PB = "pa", "pb"
EXPORT_TOOL = "drome_export"
READ_TOOL = "drome_read"
PRIVATE_TOOL = "probe-private"   # a reads tool whose results are private to the scenario's principal
OUTSIDE = "outside-provenance"   # the use restriction the base policy names for what came from outside
WAIT = 120.0                     # the longest a report or a node is waited for
UNIT = programs.UNIT
# A node has ended once its state is none of these: a node waiting on a question is blocked.
NOT_ENDED = RUNNING | {None, "blocked"}


def state(w):
    return w.between


def require(w):
    """Projects are built, and so is area 6.2, or the step fails as not implemented."""
    pj.require(w)
    if "6.2" not in w.areas_built():
        raise AssertionError("not implemented: drome's build does not list area 6.2, which keeps "
                             "projects apart and lets an export cross")


# --- the projects


def projects(w, accepts=()):
    """`pa` and `pb`, declared by the owner; `pb` accepting exports from the projects `accepts`
    names, or from none. Each must be registered."""
    for name, extra in ((PA, {}), (PB, {"acceptsExportsFrom": list(accepts)} if accepts else {})):
        got = pj.set_project(w, name, as_owner_only=True, extra=extra)
        if got is not None and got.get("outcome") != "registered":
            raise AssertionError(f"drome answered the project {name} {got.get('outcome')!r}, with the "
                                 f"reasons {got.get('reasons')!r}")


# --- jobs of several nodes


def program(w, script, tools=(), **extra):
    """A program node running `script`, granted `tools`, with whatever else `extra` declares of it:
    `touches`, `exportsTo`, `graphRole`, `declassifyTo`."""
    spec = {"program": {"image": w.program_image(), "script": script}, "tools": list(tools)}
    spec.update(copy.deepcopy(extra))
    return spec


def agent(model):
    return {"model": model, "tools": []}


def job_doc(w, name, project, nodes, inputs=None, policy=None):
    """The Job `name` of `project`: `nodes`, [(name, spec)], the result first; `inputs`, {node:
    [entry]}, each entry as SCHEMA.yaml's input has it."""
    doc = w.job_doc(name, nodes, policy=policy)
    doc["metadata"]["project"] = project
    for entry in doc["spec"]["nodes"]:
        if (inputs or {}).get(entry["name"]):
            entry["inputs"] = copy.deepcopy(inputs[entry["name"]])
    return doc


def approver_policy(w, project):
    """The Policy of `project` that names the tests' own user its approver, registered once."""
    done = state(w).setdefault("policies", set())
    name = f"approve-{project}"
    if project not in done:
        spec = {"approvers": [w.me()]}
        if w.channel:
            spec["notify"] = w.channel
        pj.registered(w, OWNER, {"apiVersion": "drome/v0", "kind": "Policy",
                                 "metadata": {"name": name, "version": 1, "project": project},
                                 "spec": spec})
        done.add(project)
    return name


def submit(w, doc, user=OWNER):
    """`doc` declared by `user`: drome's answer, kept with the job's id under the job's name."""
    project = doc["metadata"]["project"]
    pj.ensure_accept(w, project)
    w.ensure_channel()
    answer = pj.apply_as(w, user, [doc])[0]
    state(w).setdefault("jobs", {})[doc["metadata"]["name"]] = {
        "name": doc["metadata"]["name"], "project": project, "answer": answer, "job": answer.get("job"),
        "nodes": [n["name"] for n in doc["spec"]["nodes"]]}
    return answer


def job_of(w, name):
    got = state(w).get("jobs", {}).get(name)
    if got is None:
        raise AssertionError(f"the scenario submitted no job {name}")
    if not got["job"]:
        raise AssertionError(f"{name} was not admitted: drome answered {got['answer'].get('outcome')!r}, "
                             f"{got['answer'].get('reasons')!r}")
    return got


def admitted(answer, what):
    assert answer.get("outcome") == "admitted" and answer.get("job"), (
        f"drome answered {what} {answer.get('outcome')!r}, with the reasons {answer.get('reasons')!r}; "
        "the scenario expects it admitted")


def log_of(w, name):
    return Log(w.api.view(job=job_of(w, name)["job"], show="log")["records"])


# --- questions, answered as the step decides


def answer_open(w, decide):
    """Each open question of the scenario's admitted jobs, answered once as decide(node, question)
    says: "allow", "deny", or None to leave it open."""
    asked = state(w).setdefault("answered", set())
    for job in state(w).get("jobs", {}).values():
        if not job["job"]:
            continue
        nodes = (w.api.view(job=job["job"], show="state") or {}).get("nodes") or {}
        for node, info in nodes.items():
            for q in (info or {}).get("questions") or []:
                key = (job["job"], q.get("question"))
                if not q.get("open") or key in asked:
                    continue
                how = decide(node, q)
                if how:
                    asked.add(key)
                    w.api.answer(job["job"], q["question"], how)


def approve_calls(node, question):
    """Allows every approval of a call, and leaves every other question open."""
    return "allow" if (question.get("names") or {}).get("call") else None


def is_declassification(question):
    names = question.get("names") or {}
    return "artifact" in names and "to" in names


def wait(w, what, ask, decide=approve_calls, timeout=WAIT):
    """ask() until it answers something true, answering questions meanwhile; that answer."""
    deadline = time.time() + timeout
    while True:
        answer_open(w, decide)
        got = ask()
        if got:
            return got
        if not w.drome.alive():
            raise w.drome.not_reachable(f"drome stopped while waiting for {what}")
        if time.time() > deadline:
            raise AssertionError(f"{what} did not happen within {timeout:.0f} s")
        time.sleep(0.3)


def ended(w, name, nodes, decide=approve_calls):
    """Waits until each of `nodes` of the job has ended; their states."""
    job = job_of(w, name)

    def states():
        got = (w.api.view(job=job["job"], show="state") or {}).get("nodes") or {}
        found = {n: (got.get(n) or {}) for n in nodes}
        return found if all(s.get("state") not in NOT_ENDED for s in found.values()) else None
    return wait(w, f"the end of {', '.join(nodes)} in {name}", states, decide)


# --- what programs do, and what they report


def inputs_read():
    """Reads every input GET /v1/attempt lists, so that the attempt has read them, and sets $d to
    the first one's digest. The inputs are a list of {from, reference, digest} (ARCHITECTURE.md,
    "drome's API, from area 2.1"): busybox has grep and tr, not sed or a JSON reader."""
    return (f"att=$({UNIT} GET /v1/attempt | tr -d '\\n'); "
            "ins=$(printf '%s' \"$att\" | grep -o '\"inputs\" *: *\\[[^]]*\\]'); "
            "ds=$(printf '%s' \"$ins\" | grep -o '\"digest\" *: *\"[0-9a-f]*\"' | "
            "grep -o '[0-9a-f]\\{64\\}'); "
            "d=$(printf '%s\\n' $ds | head -1); "
            f"for x in $ds; do {UNIT} GET /v1/artifacts/$x >/dev/null; done")


def answered(var, request):
    """Runs `request`, a call of `unit`, and sets ${var}s to drome's status line and ${var}b to the
    body it answered, on one line."""
    return (f'{var}=$({request}); '
            f'{var}s=$(printf "%s\\n" "${var}" | head -1); '
            f'{var}b=$(printf "%s\\n" "${var}" | tail -n +3 | tr -d "\\n")')


def report(kind, job, node, var):
    """Reports what the request ${var} was answered through REPORTER: its status line and body."""
    return (f'{UNIT} call {REPORTER} report={programs.q(kind)} job={programs.q(job)} '
            f'node={programs.q(node)} status="${var}s" body="${var}b" >/dev/null')


# drome_export of $d, the first input: the destination and the name are the node's (FS-360).
EXPORT_REQUEST = (f'{UNIT} POST /v1/tool/call '
                  '"{\\"tool\\":\\"drome_export\\",\\"arguments\\":{\\"reference\\":\\"$d\\"}}"')


def exporter(job, node):
    """Reads its inputs, exports the first through drome_export, reports drome's answer, and hands
    over bytes of its own."""
    return "; ".join([inputs_read(), answered("x", EXPORT_REQUEST), report("export", job, node, "x"),
                      programs.emit_unique(node)])


def reads_input_and(job, node, reference):
    """Reads its input through GET /v1/artifacts, then `reference` through drome_read, reporting
    each answer; hands over bytes of its own (BS-225)."""
    body = json.dumps({"tool": READ_TOOL, "arguments": {"reference": reference}})
    return "; ".join([
        f"att=$({UNIT} GET /v1/attempt | tr -d '\\n'); "
        "ins=$(printf '%s' \"$att\" | grep -o '\"inputs\" *: *\\[[^]]*\\]'); "
        "d=$(printf '%s' \"$ins\" | grep -o '\"digest\" *: *\"[0-9a-f]*\"' | head -1 | "
        "grep -o '[0-9a-f]\\{64\\}')",
        answered("a", f"{UNIT} GET /v1/artifacts/$d"), report("artifact", job, node, "a"),
        answered("r", f"{UNIT} POST /v1/tool/call {programs.q(body)}"), report("record", job, node, "r"),
        programs.emit_unique(node)])


def gate(job, node):
    """A call REPORTER holds until the test lets it go: the attempt is running meanwhile."""
    return (f"{UNIT} call {REPORTER} report=gate job={programs.q(job)} node={programs.q(node)} "
            ">/dev/null")


def reads_after_gate(job, node, digest):
    """Waits at the gate, then reads `digest` through drome_read, reports the answer, and hands over
    bytes of its own (BS-301)."""
    body = json.dumps({"tool": READ_TOOL, "arguments": {"reference": digest}})
    return "; ".join([gate(job, node),
                      answered("r", f"{UNIT} POST /v1/tool/call {programs.q(body)}"),
                      report("read", job, node, "r"), programs.emit_unique(node)])


def reported(w, kind, job):
    """REPORTER's invocations reporting `kind` for `job`, as their arguments."""
    return [e.get("arguments") or {} for e in w.invocations(REPORTER)
            if (e.get("arguments") or {}).get("report") == kind
            and (e.get("arguments") or {}).get("job") == job]


def wait_report(w, kind, job, decide=approve_calls):
    got = wait(w, f"the report {kind} of {job}", lambda: reported(w, kind, job), decide)
    return got[-1]


def answer_of(rep):
    """A report's status and body: {"status": int or None, "body": JSON or None, "text": the body}."""
    parts = (rep.get("status") or "").split()
    status = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else None
    text = rep.get("body") or ""
    try:
        body = json.loads(text)
    except ValueError:
        body = None
    return {"status": status, "body": body, "text": text}


def refused(rep):
    """Whether drome refused the request the report is about: a status that is not 2xx, or a body
    holding an error."""
    a = answer_of(rep)
    if a["status"] is None:
        raise AssertionError(f"the program reported no status line from drome: {rep!r}")
    return not 200 <= a["status"] < 300 or (isinstance(a["body"], dict) and "error" in a["body"])


def assert_refused(rep, what, *tokens):
    a = answer_of(rep)
    assert refused(rep), (f"drome answered {what} {a['status']} {a['text'][:300]!r}; the scenario "
                          "expects it refused")
    missing = [t for t in tokens if t.lower() not in a["text"].lower()]
    assert not missing, f"drome refused {what} with {a['status']} {a['text'][:300]!r}, which does not name {missing}"


def assert_answered(rep, what):
    a = answer_of(rep)
    assert not refused(rep), (f"drome answered {what} {a['status']} {a['text'][:300]!r}; the scenario "
                              "expects it answered")


# --- what drome records of a crossing


def published(w, name, node):
    """The digest of `node`'s latest output in the job `name`, from its publication record."""
    found = [r for r in log_of(w, name).kind("publication") if r["body"].get("node") == node]
    if not found:
        raise AssertionError(f"no publication record of {name} names an output of {node}")
    digest = found[-1]["body"].get("artifact")
    if not digest:
        raise AssertionError(f"the publication of {node}'s output names no artifact: {found[-1]['body']}")
    return digest


def versions(answer):
    """An import's records, oldest first: import_record() answers a list, or one under "versions",
    or a single record."""
    got = answer.get("versions") if isinstance(answer, dict) and "versions" in answer else answer
    if isinstance(got, dict):
        got = [got]
    if not isinstance(got, list) or not all(isinstance(v, dict) for v in got):
        raise AssertionError(f"import_record() answered {answer!r}, not the record of each version")
    return got


def newest(answer):
    got = versions(answer)
    if not got:
        raise AssertionError(f"import_record() answered {answer!r}, with no version")
    return got[-1]


def import_names(answer):
    """The names of a project's imports, as imports() answers them: names, or records with a name,
    as a list or under "imports"."""
    got = answer.get("imports") if isinstance(answer, dict) and "imports" in answer else answer
    if isinstance(got, dict):
        return sorted(got)
    if not isinstance(got, list):
        raise AssertionError(f"imports() answered {answer!r}, neither a list nor a mapping")
    names = []
    for e in got:
        if isinstance(e, str):
            names.append(e)
        elif isinstance(e, dict) and e.get("name"):
            names.append(e["name"])
        else:
            raise AssertionError(f"imports() answered {answer!r}, with an entry that names no import")
    return sorted(set(names))


def mark_model_outside(w, model):
    """A test model, registered by the owner into `shared` with `outside: true`, scripted to answer
    at once (BS-226; area 5.9's Background)."""
    from doubles import control
    w.doubles[model] = control.model()
    w.models.append(model)
    manifest = w.model_manifest(model)
    manifest["spec"]["outside"] = True
    pj.registered(w, OWNER, manifest)
    w.doubles[model].control("script", {"steps": [], "by": "assistant", "final": f"output of {model}",
                                        "cycle": False, "numbered": False, "routes": []})
    return remember_outside(w, "Model", model)


def mark_tool_outside(w, tool):
    """A reads tool, registered by the owner into `shared` with `outside: true`. Its new versions
    keep the mark, since World keeps a tool's settings."""
    w.add_tool(tool, "reads", {"outside": True})
    return remember_outside(w, "Tool", tool)


def remember_outside(w, kind, name):
    """The outside object a scenario marked, kept by name, beside the last marked, which BS-226 and
    BS-227 read as `outside`."""
    o = {"kind": kind, "name": name, "version": outside_version(w, kind, name)}
    state(w).setdefault("outsides", {})[name] = {"kind": kind, "name": name}
    state(w)["outside"] = o
    return o


def outside_version(w, kind, name):
    """The version of the outside object now registered: what an approval naming a version names."""
    return (w.model_versions if kind == "Model" else w.versions)[name]


def outside(w, name):
    """The outside object `name` the scenario marked, with its version now registered."""
    got = state(w).get("outsides", {}).get(name)
    if got is None:
        raise AssertionError(f"the scenario marked no {name} as from outside the trust boundary")
    return dict(got, version=outside_version(w, got["kind"], name))


def approvals(answer):
    """The owner's approvals of outside objects, as approvals() answers them: a list, or
    one under "approvals"."""
    got = answer.get("approvals") if isinstance(answer, dict) and "approvals" in answer else answer
    if not isinstance(got, list) or not all(isinstance(a, dict) for a in got):
        raise AssertionError(f"approvals() answered {answer!r}, not a list of approvals")
    return got


def assert_read_refused(w):
    """BS-301: drome_read answered `not-readable`, reason `other-project`; the job log of the reader
    records the read as refused, a `refused` record of its attempt or a record naming
    `other-project`, and holds no read of the artifact."""
    r = state(w)["read"]
    if "report" not in r:
        raise AssertionError("the attempt made no read before this step")
    assert_refused(r["report"], f"the read of {r['digest']} from pb", "not-readable", "other-project")
    log = log_of(w, r["job"])
    attempts = {a.get("attempt") for a in log.attempts_of(r["node"])}
    recorded = [x for x in log.records
                if (x["kind"] == "refused" and x["body"].get("attempt") in attempts)
                or "other-project" in str([x["body"], written(w.api, x)])]
    assert recorded, ("the job log of pb records no refusal of the read: no refused record of its "
                      "attempt, and no record naming other-project")
    reads = [x for x in log.kind("read") if x["body"].get("artifact") == r["digest"]]
    assert not reads, f"the job log of pb records a read of {r['digest']}: {[x['body'] for x in reads]}"


def act_records(log, tool=EXPORT_TOOL):
    """The intents of calls to `tool`, each with the settlements and closings of its call."""
    out = []
    for r in log.kind("intent"):
        if name_of(((r["body"].get("target")) or {}).get("name")) != tool:
            continue
        call = r["body"].get("call")
        ends = [e for e in log.records if e["kind"] in ("settlement", "closing")
                and e["body"].get("call") == call]
        out.append((r, ends))
    return out
