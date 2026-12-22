# SPDX-License-Identifier: Apache-2.0
"""Area 6.5's support: erasing a principal, and what was released from their data
(BEHAVIOUR-SPECS.md, 6.5; ARCHITECTURE.md, "drome's API, from area 6.5").

- **Who is who.** The owner is the tests' own user, as everywhere, and erases through
  `client.erase(principal)`. Drome is started with `--owner` only for BS-233, where `sa` and
  `person-1` ask and must be no owner (support/projects.py, ensure_owner).
- **Data private to a principal** is the result of `probe-private`, a reads tool of `shared` whose
  declared source is private to the principal (area 2.5, FS-157), as area 6.2's steps make it: a
  call of it is a call that handled the principal's data, and its detail holds what it returned.
  A job of this area has `p1`, a program that calls it and hands over bytes of its own, and `n2`,
  its result, a program reading the output of `p1`: two outputs private to the principal, the
  second with a lineage that reads the first.
- **BS-231's projects** are `pa` and `pb` ("For the test session"): two jobs of `pa`, and one of
  `pb`, which holds its own job's artifacts; `pb` keeps its detail logs on the host `hb`, so that
  the erasure reaches detail on two hosts (FS-313's Verify), `pa` on drome's own.
- **BS-232's aggregate** is a node reading two Datasets of `default`, private to `p-4711` and to
  `p-1`; the released result is a declassify node's release, to internal, of the output of a node
  reading the first (area 2.5). **BS-284's host** is `pa`'s `storage.detailLogsHost` (area 6.1),
  made unavailable by the seam `host_unavailable`.
- **BS-234's three results** are three jobs' delivered results, `view(job=job, show='result')`: one from the
  principal's data, one from it through a declassify node, one from neither.
- **BS-322's node** (ARCHITECTURE.md, "drome's API, from area 6.5, for OQ-19") is `a1`, the one
  node of the job `jact` of `default`: a program effect node granted `probe-acts`, an acts tool
  naming "device" its target, pre-approved for it at `rig-01` with a count of 2. It calls it,
  then PRIVATE_TOOL, then it again, and hands over bytes of its own. Its calls are found by their
  intents in the job's log, each settled; a question to approve either fails the step.
- **What drome held before the erasure** is surveyed from the jobs' logs just before it: every
  digest a record names, with the labels `labels()` gives it; those private to the principal; the
  catalogue entries of the calls that handled one (their own labels name the principal, or their
  arguments, output or response are private to it); and the lineage of each private output.
- **An erased reference** is drome's refusal 410 with `{"erased": {"erasure", "principal", "at",
  "by"}}`, through `artifact()` and `detail()` alike.
- **BS-320's texts** (ARCHITECTURE.md, "drome's API, from area 6.5, for OQ-22") are written by
  four jobs of `default`, each of whose writers has first read PRIVATE_TOOL's result: `jt-ask`, a
  program that ends through drome_fail, class underspecified, with a reason and options, and a
  person's answer and note to the question it raises, which no resolver or scheduling agent
  takes; `jt-concern`, an agent on `tm` whose second response calls PRIVATE_TOOL again with a
  concern on that call; `jt-complain`, whose result complains through drome_complain about its
  input, as area 3.4's consumer does, and which the producer's new output supersedes; and
  `jt-judge`, whose result an undecided check leaves to the measured judge `tj`, which accepts
  it. Every text holds the scenario's marker. A question's `needed` is drome's own wording,
  which no task can write: it is required to leave the body, not to hold the marker. jt-ask's
  and jt-concern's Policy, BS-320's own, names the tests' own user approver and also a reader of
  the principal: their questions are private to it, and question() answers its readers alone
  (FS-221; an approver is not a reader, area 4.2).
"""
import json
import re

from doubles.common import plain
from support import acceptance as ac
from support import answerers
from support import exports as ex
from support import programs, renamed
from support import projects as pj
from support.records import WRITTEN, inline_text, written
from support.world import ACCEPT_MEASURED, REPORTER

OWNER = pj.OWNER
PA, PB = ex.PA, ex.PB
DEFAULT = "default"
HOST_B = "hb"              # the host pb keeps its detail logs on in BS-231
PRIVATE_TOOL = ex.PRIVATE_TOOL
PRIVATE = "p1"             # the node that calls PRIVATE_TOOL, or reads the private Dataset
READER = "n2"              # the result node reading the output of PRIVATE
DECLASSIFY = "d1"          # the declassify node releasing the output of PRIVATE to internal
AGGREGATE = "agg"          # BS-232's node reading the Datasets of two principals
PUBLIC = "n1"              # BS-234's node that reads nothing
SWEEP_WAIT = 60.0          # the longest a sweep is waited for once its host returns
HEX = re.compile(r"[0-9a-f]{64}")
INTERNAL = {"confidentiality": {"level": "internal"}}


def state(w):
    return w.erasure


def require(w):
    """Projects are built, and so is area 6.5, or the step fails as not implemented."""
    pj.require(w)
    if "6.5" not in w.areas_built():
        raise AssertionError("not implemented: drome's build does not list area 6.5, which erases a "
                             "principal's payloads and says what was released from their data")


# --- data private to a principal


def private_tool(w, principal):
    """PRIVATE_TOOL, registered once, its results private to `principal`."""
    held = state(w).get("principal")
    if held and held != principal:
        raise AssertionError(f"the scenario's data is private to {held}, not to {principal}")
    state(w)["principal"] = principal
    if PRIVATE_TOOL not in w.classes:
        w.add_tool(PRIVATE_TOOL, "reads", {"source": {
            "confidentiality": {"level": "private", "principal": principal}, "use": [],
            "integrity": "trusted"}})


def calls_private(node):
    """Calls PRIVATE_TOOL, then hands over bytes of its own: its output is what it read."""
    return f"{programs.UNIT} call {PRIVATE_TOOL} q=1 >/dev/null; " + programs.emit_unique(node)


def reads_inputs(node):
    """Reads every input it is given, then hands over bytes of its own."""
    return "; ".join([ex.inputs_read(), programs.emit_unique(node)])


def private_job_doc(w, name, project):
    """A job of `project`: READER, its result, reading the output of PRIVATE, which calls
    PRIVATE_TOOL."""
    nodes = [(READER, ex.program(w, reads_inputs(READER))),
             (PRIVATE, ex.program(w, calls_private(PRIVATE), [PRIVATE_TOOL]))]
    return ex.job_doc(w, name, project, nodes, {READER: [{"from": PRIVATE}]})


def dataset(w, name, principal):
    """The Dataset `name` of `default`, private to `principal` and trusted, with one item of the
    scenario's own: its digest."""
    if name not in w.datasets:
        w.datasets[name] = {"confidentiality": {"level": "private", "principal": principal},
                            "use": [], "integrity": "trusted"}
        w.apply([w.dataset_manifest(name)])
    if not w.imported.get(name):
        data = json.dumps(f"item of {name} {programs.nonce()}").encode()
        got = w.api.import_artifact(name, data)
        digest = (got or {}).get("digest") if isinstance(got, dict) else None
        if not isinstance(digest, str) or len(digest) != 64:
            raise AssertionError(f"import_artifact({name}) answered {got!r}, not {{\"digest\"}}")
        w.imported[name] = [digest]
    return w.imported[name][-1]


def aggregate_job_doc(w, items):
    """BS-232's aggregate: AGGREGATE reads an item of each Dataset `items` names, {dataset: digest},
    and hands over bytes of its own."""
    script = "; ".join([programs.read_inputs(list(items.values())), programs.emit_unique(AGGREGATE)])
    return ex.job_doc(w, "jagg", DEFAULT, [(AGGREGATE, ex.program(w, script))],
                      {AGGREGATE: [{"dataset": d} for d in items]})


def release_job_doc(w, name, project, source):
    """DECLASSIFY, the result, releasing to internal the output of PRIVATE, which reads `source`:
    {"dataset": name, "digest"} for a Dataset's item, or None to call PRIVATE_TOOL. Under the
    project's Policy naming the tests' own user its approver, who answers the declassification."""
    declassify = ex.program(w, reads_inputs(DECLASSIFY), graphRole="declassify",
                            declassifyTo=INTERNAL)
    inputs = {DECLASSIFY: [{"from": PRIVATE}]}
    if source:
        private = ex.program(w, "; ".join([programs.read_inputs([source["digest"]]),
                                           programs.emit_unique(PRIVATE)]))
        inputs[PRIVATE] = [{"dataset": source["dataset"]}]
    else:
        private = ex.program(w, calls_private(PRIVATE), [PRIVATE_TOOL])
    return ex.job_doc(w, name, project, [(DECLASSIFY, declassify), (PRIVATE, private)], inputs,
                      policy=ex.approver_policy(w, project))


def public_job_doc(w, name, project):
    """A job of one program that reads nothing: public, no restriction, trusted (area 2.5)."""
    return ex.job_doc(w, name, project, [(PUBLIC, ex.program(w, programs.emit_unique(PUBLIC)))])


def allow_declassifications(node, question):
    """Allows every declassification and every approval of a call."""
    return "allow" if ex.is_declassification(question) else ex.approve_calls(node, question)


def submit_all(w, docs):
    """Each of `docs` submitted, which drome must admit."""
    for doc in docs:
        ex.admitted(ex.submit(w, doc), doc["metadata"]["name"])


def succeeded(w, doc, decide=allow_declassifications):
    """Waits until every node of the job has ended, each of them successfully."""
    name = doc["metadata"]["name"]
    nodes = [n["name"] for n in doc["spec"]["nodes"]]
    for node, info in ex.ended(w, name, nodes, decide).items():
        assert info.get("state") == "success" or info.get("outcome") == "success", (
            f"{node} of {name} ended {info!r}, not successfully")


def output_of(w, name, node):
    return ex.published(w, name, node)


def finished_result(w, name):
    """What result(job) answers once the job has finished: {"state", "artifact", ...}."""
    job = ex.job_of(w, name)["job"]

    def finished():
        got = w.api.view(job=job, show="state") or {}
        return got if got.get("state") in ("discharged", "abandoned", "failed", "cancelled") else None
    ex.wait(w, f"the end of {name}", finished, allow_declassifications)
    got = w.api.view(job=job, show="result")
    if not isinstance(got, dict):
        raise AssertionError(f"result({job}) answered {got!r}, not an object")
    return got


# --- labels


def norm(labels):
    """Labels compared as sets: a principal, or several, as a sorted list."""
    if not isinstance(labels, dict):
        return labels
    conf = dict(labels.get("confidentiality") or {})
    p = conf.get("principal")
    if p is not None:
        conf["principal"] = sorted(p) if isinstance(p, list) else [p]
    return {"confidentiality": conf, "use": sorted(labels.get("use") or []),
            "integrity": labels.get("integrity")}


def private_to(labels, principal):
    conf = (norm(labels) or {}).get("confidentiality") or {}
    return conf.get("level") == "private" and principal in (conf.get("principal") or [])


def labels_or_none(w, digest):
    """labels(digest), or None for a digest drome holds no labels for: not every digest a record
    names is an artifact."""
    api = w.api
    try:
        got = plain(api.raw.labels(digest))
    except api.absent():
        return None
    except api.drome.NotReachable as e:
        raise AssertionError(f"drome not reachable: labels({digest}): {e}") from None
    return got if isinstance(got, dict) else None


def assert_private(w, digest, *principals):
    got = labels_or_none(w, digest)
    missing = [p for p in principals if not private_to(got, p)]
    assert not missing, f"the artifact {digest} carries the labels {got!r}, not private to {missing}"


# --- what drome held before the erasure


def jobs(w):
    """The scenario's admitted jobs: [(name, job id, project)]."""
    return [(n, j["job"], j["project"]) for n, j in ex.state(w).get("jobs", {}).items() if j.get("job")]


def digests_in(value):
    """Every digest a record's body names, at any depth."""
    if isinstance(value, str):
        return [value] if HEX.fullmatch(value) else []
    if isinstance(value, dict):
        return [d for v in value.values() for d in digests_in(v)]
    if isinstance(value, list):
        return [d for v in value for d in digests_in(v)]
    return []


def survey(w, principal):
    """What the scenario's jobs held, read from their logs: {"labels": {digest: labels or None},
    "private": {digest: {project}}, "outputs": {digest: (job name, node)}, "handled": [{"name",
    "job", "call", "host"}], "lineage": {digest: lineage()}, "logs": {name: Log}}."""
    out = {"labels": {}, "private": {}, "outputs": {}, "handled": [], "lineage": {}, "logs": {}}
    for name, job, project in jobs(w):
        log = ex.log_of(w, name)
        out["logs"][name] = log
        for r in log.records:
            if r["kind"] == "catalogue":
                continue
            for d in digests_in(r["body"]):
                if d not in out["labels"]:
                    out["labels"][d] = labels_or_none(w, d)
                if private_to(out["labels"][d], principal):
                    out["private"].setdefault(d, set()).add(project)
        for r in log.kind("publication"):
            d = r["body"].get("artifact")
            if d in out["private"]:
                out["outputs"][d] = (name, r["body"].get("node"))
        private_calls = {r["body"].get("call") for r in log.records
                         if r["kind"] in ("intent", "settlement", "response")
                         and any(d in out["private"] for d in digests_in(r["body"]))}
        for r in log.catalogue():
            b = r["body"]
            if private_to(b.get("labels"), principal) or b.get("call") in private_calls:
                out["handled"].append({"name": name, "job": job, "call": b.get("call"),
                                       "host": b.get("host")})
    for d in out["outputs"]:
        out["lineage"][d] = plain(w.api.lineage(d))
    return out


def surveyed(w):
    got = state(w).get("survey")
    if got is None:
        raise AssertionError("nothing was surveyed before this step: the scenario made no erasure")
    return got


def snapshot_logs(w):
    """Each record of each of the scenario's jobs, by its seq: (kind, hash, body)."""
    out = {}
    for name, _, _ in jobs(w):
        records = {}
        for r in ex.log_of(w, name).records:
            if not r.get("hash"):
                raise AssertionError(f"record {r.get('seq')} of {name} carries no hash: {r!r}")
            records[r["seq"]] = (r["kind"], r["hash"], canonical(r["body"]))
        out[name] = records
    if not out:
        raise AssertionError("the scenario has no job whose log could be read")
    return out


def canonical(body):
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


# --- the erasure


def erasure_of(answer):
    """The erasure an answer holds: the row itself, or one under "erasure"."""
    got = answer.get("erasure") if isinstance(answer, dict) and isinstance(answer.get("erasure"), dict) else answer
    if not isinstance(got, dict) or not got.get("id"):
        raise AssertionError(f"drome answered {answer!r}, not an erasure with its id")
    return got


def erase(w, principal):
    """The owner's erasure of `principal`, what the jobs held surveyed just before it."""
    state(w)["survey"] = survey(w, principal)
    got = erasure_of(w.api.erase(principal))
    state(w).update(erasure=got, id=got["id"], principal=principal)
    return got


def erasure_id(w):
    got = state(w).get("id")
    if not got:
        raise AssertionError("no erasure was made before this step")
    return got


def record(w):
    """The erasure's row, as erasure(id) answers it now."""
    return erasure_of(w.api.erasure(erasure_id(w)))


def erasures(answer):
    """The erasures erasures() lists: a list, or one under "erasures"."""
    got = answer.get("erasures") if isinstance(answer, dict) and "erasures" in answer else answer
    if not isinstance(got, list) or not all(isinstance(e, dict) for e in got):
        raise AssertionError(f"erasures() answered {answer!r}, not a list of erasures")
    return got


def assert_erased(w, res, what):
    """`res`, what resolving `what` answered, is drome's 410 naming the scenario's erasure."""
    assert "data" not in res, (f"{what} resolves to content ({len(res['data'])} bytes), not to an "
                               "erasure record")
    e = (res.get("body") or {}).get("erased")
    assert res.get("status") == 410 and isinstance(e, dict), (
        f"{what} is answered {res.get('status')} {res.get('error')!r} {res.get('body')!r}, not 410 "
        "with an erasure record")
    assert str(e.get("erasure")) == str(erasure_id(w)), (
        f"{what} resolves to the erasure {e.get('erasure')!r}, not {erasure_id(w)!r}")
    assert e.get("principal") == state(w)["principal"], (
        f"{what} resolves to an erasure of {e.get('principal')!r}, not of {state(w)['principal']}")


def assert_content(res, what):
    assert "data" in res, (f"{what} is answered {res.get('status')} {res.get('error')!r} "
                           f"{res.get('body')!r}, not its content")


def detail_resolution(w, entry):
    return w.api.detail_resolution(entry["job"], entry["call"])


def private_digests(w, project=None):
    got = sorted(d for d, ps in surveyed(w)["private"].items() if project is None or project in ps)
    if not got:
        where = f" in {project}" if project else ""
        raise AssertionError(f"the jobs{where} held no artifact private to {state(w)['principal']} "
                             "before the erasure, so there was nothing for it to reach")
    return got


def handled(w, host=None):
    got = [e for e in surveyed(w)["handled"] if host is None or e["host"] == host]
    if not got:
        where = f" on {host}" if host else ""
        raise AssertionError(f"no catalogue entry{where} of the jobs was of a call that handled data "
                             f"private to {state(w)['principal']} before the erasure")
    return got


# --- an unavailable host


def hosts(w):
    return state(w).setdefault("hosts", set())


def host_unavailable(w, host, unavailable=True):
    w.api.seam("host_unavailable", host=host, unavailable=unavailable)


def not_reached(rec, host):
    """The entries the erasure's `notReached` names on `host`, as (job, call)."""
    got = rec.get("notReached")
    if not isinstance(got, list):
        raise AssertionError(f"the erasure {rec.get('id')} has no notReached list: {rec!r}")
    return {(e.get("job"), e.get("call")) for h in got if isinstance(h, dict) and h.get("host") == host
            for e in h.get("entries") or [] if isinstance(e, dict)}


def reached_detail(rec):
    got = (rec.get("reached") or {}).get("detail") or []
    return {(e.get("job"), e.get("call"), e.get("host")) for e in got if isinstance(e, dict)}


# --- a request that is not the owner's


def request(w, user, principal):
    """`user`'s request to erase `principal`, kept with drome's answer."""
    got = answerers.call(w.drome.socket, user, "erase", principal)
    state(w)["request"] = {"user": user, "principal": principal, "got": got}


def assert_request_refused(w):
    """Refused 403, not the owner's (ARCHITECTURE.md, "The request and the record")."""
    req = state(w)["request"]
    refused = req["got"].get("refused")
    assert refused, f"drome answered {req['user']}'s erasure {req['got'].get('ok')!r}, not a refusal"
    assert refused.get("status") == 403, (
        f"{req['user']}'s erasure was refused {refused.get('status')}, not 403: {refused}")
    text = json.dumps([refused.get("error"), refused.get("reasons"), refused.get("body")])
    assert "not-the-owner" in text, f"{req['user']}'s erasure was refused {refused}, not as not-the-owner"


# --- releases


def release_entries(answer):
    """The entries releases() answers: {"principal", "releases": [{"digest", ...}]}, or the list."""
    got = answer.get("releases") if isinstance(answer, dict) and "releases" in answer else answer
    if not isinstance(got, list) or not all(isinstance(r, dict) and r.get("digest") for r in got):
        raise AssertionError(f"releases() answered {answer!r}, not a list of releases with digests")
    return got


def releases(answer):
    """The digests releases() answers."""
    return [r["digest"] for r in release_entries(answer)]


# --- BS-964 (fixes-20): a notification that carried a question's text, held and then settled


NOTIFIED = "jr-notified"   # BS-964's job: BS-234's released job, alone
SETTLE_WAIT = 60.0         # the longest the notification is waited for once let go


def leave_open(node, question):
    """Answers nothing: the declassify node's question stays open while it is notified."""
    return None


def channel_double(w):
    if not w.channel:
        raise AssertionError("the scenario's drome has no notification channel: it was not started "
                             "with --notify, so no question can be notified")
    w.ensure_channel()
    return w.doubles[w.channel]


def notification_of(w, job):
    """The channel's first invocation for the question of DECLASSIFY in `job`, or None: the
    question is found by its node among the job's `question` records, and the invocation by that
    question's id."""
    asked = {r["body"].get("question") for r in ex.log_of(w, NOTIFIED).kind("question")
             if r["body"].get("node") == DECLASSIFY}
    asked.discard(None)
    if not asked:
        return None
    for e in channel_double(w).received():
        args = e.get("arguments")
        if isinstance(args, dict) and args.get("job") == job and args.get("question") in asked:
            return e
    return None


def notified_and_held(w, principal):
    """Holds every call of the base channel, then submits NOTIFIED and waits until the channel has
    received the notification of DECLASSIFY's question. Fails if what it received does not carry
    the question's text, since the scenario is then not set up as it says."""
    require(w)
    private_tool(w, principal)
    channel = channel_double(w)
    channel.control("hold", {"match": {}})
    doc = release_job_doc(w, NOTIFIED, DEFAULT, None)
    submit_all(w, [doc])
    job = ex.job_of(w, NOTIFIED)["job"]
    got = ex.wait(w, f"the notification of the question of {DECLASSIFY} in {NOTIFIED} on {w.channel}",
                  lambda: notification_of(w, job), leave_open)
    args = got["arguments"]
    assert "needed" in args, (f"the channel {w.channel} was sent {sorted(args)} for the question "
                              f"{args.get('question')} of {DECLASSIFY}, with no needed: not its text "
                              "(ARCHITECTURE.md counts a notification whose arguments hold needed)")
    state(w)["notified"] = {"job": job, "question": args["question"]}


def notification_intents(w):
    """The intents of the job's calls to the channel, drome's own notifications."""
    return ex.log_of(w, NOTIFIED).intents(target=w.channel)


def query_held_then_settled(w, principal):
    """The release query while the channel still holds the notification's call; then the call let
    go, its intent waited for in the job's log until it is settled or closed; then the query again."""
    s = state(w).get("notified")
    if not s:
        raise AssertionError("the scenario notified no question before this step")
    log = ex.log_of(w, NOTIFIED)
    open_calls = [r["body"].get("call") for r in log.intents(target=w.channel)
                  if not log.ended(r["body"].get("call"))]
    ended = [r["body"].get("call") for r in log.intents(target=w.channel) if log.ended(r["body"].get("call"))]
    if ended:
        raise AssertionError(f"the job's notifications {ended} had ended before the first query, while "
                             f"the channel held its calls")
    s["first"] = release_entries(w.api.releases(principal))
    channel_double(w).control("release")

    def settled():
        got = ex.log_of(w, NOTIFIED)
        calls = [r["body"].get("call") for r in got.intents(target=w.channel)]
        return calls if calls and all(got.ended(c) for c in calls) else None
    s["calls"] = ex.wait(w, f"the settlement of the notification of {NOTIFIED} ({open_calls or 'no intent yet'})",
                         settled, leave_open, timeout=SETTLE_WAIT)
    s["second"] = release_entries(w.api.releases(principal))


# --- BS-322: an act releases what its attempt had read before it


ACT_TOOL = "probe-acts"
ACT_TARGET = "rig-01"      # the one target a1 is pre-approved at, and every call's
ACTING = "jact"            # BS-322's job, of default


def effect_node(w, node, tool):
    """`tool` registered as an acts tool naming "device" its target argument, as pre-approval by
    target needs (FS-40); the node is remembered for the step that runs it."""
    require(w)
    if tool != ACT_TOOL:
        raise AssertionError(f"the step is about {ACT_TOOL}, not {tool}")
    if w.classes.get(tool) not in (None, "acts"):
        raise AssertionError(f"{tool} is registered as a {w.classes[tool]} tool, not an acts tool")
    if tool not in w.classes:
        w.add_tool(tool, "acts", {"targetArg": "device"})
    elif (w.settings.get(tool) or {}).get("targetArg") != "device":
        w.settings.setdefault(tool, {})["targetArg"] = "device"
        w.register_tool(tool)
    state(w)["effect"] = (node, tool)


def act(tool, alias):
    """A call to `tool` at ACT_TARGET, its arguments naming the scenario's alias of the call."""
    return f"{programs.UNIT} call {tool} device={ACT_TARGET} call={alias} >/dev/null"


def acting_job_doc(w, node, tool, first, second):
    """BS-322's job: `node`, a program effect node, the result, granted `tool` and PRIVATE_TOOL and
    pre-approved for `tool` at ACT_TARGET with a count of 2. It calls `tool`, then PRIVATE_TOOL,
    then `tool` again, and hands over bytes of its own."""
    script = "; ".join([act(tool, first), f"{programs.UNIT} call {PRIVATE_TOOL} q=1 >/dev/null",
                        act(tool, second), programs.emit_unique(node)])
    spec = ex.program(w, script, [tool, PRIVATE_TOOL], touches="effect",
                      approval={"mode": "preApproved", "tools": [tool], "targets": [ACT_TARGET],
                                "count": 2})
    return ex.job_doc(w, ACTING, DEFAULT, [(node, spec)], policy=ex.approver_policy(w, DEFAULT))


def no_approval(node, question):
    """Pre-approved, neither call may wait for a person: a question for one fails the step."""
    if (question.get("names") or {}).get("call"):
        raise AssertionError(f"drome asked a person to approve a call of {node} that was "
                             f"pre-approved: {question!r}")
    return None


def acted(w, node, tool, first, second):
    """Finds `first` and `second` by their intents in the job's log, in order: the two calls to
    `tool` of the node's attempt, each settled, with the call to PRIVATE_TOOL between them. Each
    alias is kept as {"call", "arguments", "job"}."""
    log = ex.log_of(w, ACTING)
    intents = log.intents(node=node, target=tool, target_kind="tool")
    reads = log.intents(node=node, target=PRIVATE_TOOL, target_kind="tool")
    if len(intents) != 2 or len(reads) != 1:
        raise AssertionError(f"{node} made {len(intents)} calls to {tool} and {len(reads)} to "
                             f"{PRIVATE_TOOL}, not 2 and 1: "
                             f"{[r['body'].get('call') for r in intents + reads]}")
    if not intents[0]["seq"] < reads[0]["seq"] < intents[1]["seq"]:
        raise AssertionError(f"{node} did not read {PRIVATE_TOOL}'s result between its two calls to "
                             f"{tool}: intents at {[r['seq'] for r in intents]}, the read's at "
                             f"{reads[0]['seq']}")
    calls = state(w).setdefault("calls", {})
    job = ex.job_of(w, ACTING)["job"]
    for alias, r in zip((first, second), intents):
        call = r["body"].get("call")
        if not log.settlements(call):
            raise AssertionError(f"{alias}, the call {call} of {node} to {tool}, was not settled: "
                                 f"{[c['body'] for c in log.closings(call)]}")
        calls[alias] = {"call": call, "arguments": r["body"].get("arguments"), "job": job}


def call_of(w, alias):
    got = state(w).get("calls", {}).get(alias)
    if got is None:
        raise AssertionError(f"the scenario has no call {alias}")
    return got


def entries_of_call(w, alias):
    """The entries the release query answered for the call `alias`: by its id, or, through an act,
    by its arguments."""
    c = call_of(w, alias)
    return [e for e in state(w).get("entries", [])
            if e.get("call") == c["call"] or (e.get("via") == "act" and e["digest"] == c["arguments"])]


# --- BS-320: written text is held by digest, and erased with the principal


ASK, CONCERN, COMPLAIN, JUDGED = "jt-ask", "jt-concern", "jt-complain", "jt-judge"
ASKER = "p1"               # jt-ask's one node, which asks
AGENT = "n1"               # jt-concern's one node, an agent on MODEL
MODEL = "tm"
UNDECIDED = "chk-undecided"  # jt-judge's check, measured, which leaves every result undecided
TEXT_POLICY = "read-p-default"  # the policy of jt-ask and jt-concern, a reader of the principal
TEXT_WAIT = 120.0          # the longest the four jobs are waited for, each
# Each text the scenario writes: (job, kind, which of its records, the fields its writer wrote).
TEXTS = [
    (ASK, "attempt-ended", lambda b: b.get("class") == "underspecified", ("reason",)),
    (ASK, "question", lambda b: b.get("raisedBy") == "underspecified", ("why", "options")),
    (ASK, "answer", lambda b: (b.get("by") or {}).get("kind") == "person", ("answer", "note")),
    (CONCERN, "question", lambda b: b.get("raisedBy") == "concern", ("why",)),
    (COMPLAIN, "attempt-ended", lambda b: b.get("class") == "upstream", ("reason",)),
    (JUDGED, "acceptance", lambda b: (b.get("judge") or {}).get("outcome") == "accept",
     ("judgeReason",)),
]


def never(node, question):
    """Answers nothing: a concern names a call, which approve_calls would allow."""
    return None


def asks(marker):
    """jt-ask's program: reads the principal's data; then, in an attempt an answer holding
    `<marker>-answer` started, hands over bytes of its own, and otherwise ends through drome_fail,
    class underspecified, with a reason and options holding the marker (FS-105, FS-209)."""
    body = json.dumps({"tool": renamed.end_tool(), "arguments": {
        "class": "underspecified", "reason": f"{marker}-why",
        "options": [f"{marker}-yes", f"{marker}-no"]}})
    return "; ".join([
        f"{programs.UNIT} call {PRIVATE_TOOL} q=1 >/dev/null",
        f"att=$({programs.UNIT} GET /v1/attempt | tr -d '\\n')",
        f'case "$att" in *{marker}-answer*) {programs.emit_unique(ASKER)};; '
        f"*) {programs.UNIT} POST /v1/tool/call {programs.q(body)} >/dev/null; exit 1;; esac"])


def concern_script(marker):
    """tm's responses: a call of PRIVATE_TOOL, which the attempt reads; then another, with a
    concern on it (ARCHITECTURE.md, "drome's own tools, as a model sees them")."""
    return {"steps": [
        {"call": {"name": PRIVATE_TOOL, "arguments": {"q": 1}}},
        {"calls": [{"name": PRIVATE_TOOL, "arguments": {"q": 2}, "id": "tc-c1"},
                   {"name": "drome_concern",
                    "arguments": {"call": "tc-c1", "reason": f"{marker}-concern"}}]}],
        "final": "done"}


def judged_check(w):
    """UNDECIDED, measured as ACCEPT is, declared into `default`, so that the judge decides."""
    if UNDECIDED in w.check_versions:
        return
    w.checks[UNDECIDED] = ac.exits(2)
    w.check_specs[UNDECIDED] = dict(ACCEPT_MEASURED)
    manifest = w.check_manifest(UNDECIDED)
    manifest["metadata"]["project"] = DEFAULT
    pj.registered(w, OWNER, manifest)


def reader_policy(w, principal):
    """BS-320's Policy of `default`: the tests' own user its approver, as approver_policy() has it,
    and also a reader of `principal`, since a question private to it is read through question()
    by its readers alone, an approver not among them (FS-221, area 4.2). Its own, so that no
    closed area's policy changes."""
    name = TEXT_POLICY
    if name not in state(w).setdefault("policies", set()):
        spec = {"approvers": [w.me()], "readers": [{"principal": principal, "people": [w.me()]}]}
        if w.channel:
            spec["notify"] = w.channel
        pj.registered(w, OWNER, {"apiVersion": "drome/v0", "kind": "Policy",
                                 "metadata": {"name": name, "version": 1, "project": DEFAULT},
                                 "spec": spec})
        state(w)["policies"].add(name)
    return name


def text_docs(w, marker):
    """The four jobs, their models and their doubles scripted to write `marker`."""
    policy = reader_policy(w, state(w)["principal"])
    for model in (MODEL, ac.JUDGE):
        if model not in w.models:
            w.register_model(model)
    w.doubles[MODEL].control("script", concern_script(marker))
    w.doubles[ac.JUDGE].control("script", {"steps": [{"call": {"name": "drome_decide", "arguments": {
        "decision": "accept", "reason": f"{marker}-judge"}}}], "final": "decided"})
    match = {"report": "ask", "node": READER}
    w.ensure_reporter().control("answer", {
        "match": match, "results": [f"{programs.ANSWER}complain:{marker}-complaint"],
        "then": f"{programs.ANSWER}accept"})
    judged_check(w)
    complainer = "; ".join([ex.inputs_read(), programs.complains_when_told(READER)])
    judged = ex.job_doc(w, JUDGED, DEFAULT, [(READER, ex.program(w, calls_private(READER),
                                                                  [PRIVATE_TOOL]))])
    judged["spec"]["accepts"] = {"checks": [UNDECIDED], "judge": ac.JUDGE,
                                 "judgeMeasured": dict(ac.MEASURED_JUDGE)}
    return [
        ex.job_doc(w, ASK, DEFAULT, [(ASKER, ex.program(w, asks(marker), [PRIVATE_TOOL]))],
                   policy=policy),
        ex.job_doc(w, CONCERN, DEFAULT, [(AGENT, {"model": MODEL, "tools": [PRIVATE_TOOL]})],
                   policy=policy),
        ex.job_doc(w, COMPLAIN, DEFAULT,
                   [(READER, ex.program(w, complainer, [REPORTER])),
                    (PRIVATE, ex.program(w, calls_private(PRIVATE), [PRIVATE_TOOL]))],
                   {READER: [{"from": PRIVATE}]}),
        judged,
    ]


def records_of(w, name, kind, which):
    return [r for r in ex.log_of(w, name).kind(kind) if which(r["body"])]


def answer_asker(w, marker):
    """Once jt-ask's question is open, the tests' own user, its policy's approver and a reader of
    the principal, answers it with text holding the marker and a note holding it (ARCHITECTURE.md,
    "Questions, until area 4.2"); then the node ends."""
    job = ex.job_of(w, ASK)["job"]

    def open_question():
        info = ((w.api.view(job=job, show="state") or {}).get("nodes") or {}).get(ASKER) or {}
        got = [q for q in info.get("questions") or [] if q.get("open")]
        return got[0] if got else None
    q = ex.wait(w, f"the question of {ASKER} in {ASK}", open_question, never, timeout=TEXT_WAIT)
    w.api.answer(job, q["question"], f"{marker}-answer", note=f"{marker}-note")
    for node, info in ex.ended(w, ASK, [ASKER], never).items():
        assert info.get("state") == "success" or info.get("outcome") == "success", (
            f"{node} of {ASK} ended {info!r}, not successfully")


def write_texts(w, principal, marker):
    """Every job submitted, and each of the texts written: TEXTS, each record found."""
    private_tool(w, principal)
    docs = text_docs(w, marker)
    submit_all(w, docs)
    answer_asker(w, marker)
    # The supersession shows the complaint repaired; it holds no text of its own unless drome
    # records the complaint's reason in it ("A record with no written text has no `text`").
    for name, kind, which, _ in TEXTS + [(COMPLAIN, "supersession", lambda b: True, ())]:
        ex.wait(w, f"a {kind} record in {name}", lambda: records_of(w, name, kind, which), never,
                timeout=TEXT_WAIT)


def holds(value, marker):
    """Whether `value`, a text or a list of texts, holds the marker."""
    if isinstance(value, list):
        return any(holds(v, marker) for v in value)
    return isinstance(value, str) and marker in value


def texts(w):
    """Each text TEXTS names, as its record holds it now: [{"name", "job", "record", "fields"}]."""
    out = []
    for name, kind, which, fields in TEXTS:
        found = records_of(w, name, kind, which)
        if not found:
            raise AssertionError(f"the log of {name} holds no {kind} record the scenario wrote")
        out += [{"name": name, "job": ex.job_of(w, name)["job"], "record": r, "fields": fields}
                for r in found]
    return out


def what(t):
    r = t["record"]
    return f"the {r['kind']} record {r.get('seq')} of {t['name']}"


def text_digest(t):
    """The record's `text`, which must be a digest, and none of its written text left inline."""
    r = t["record"]
    body = r["body"]
    digest = body.get("text")
    assert isinstance(digest, str) and HEX.fullmatch(digest), (
        f"{what(t)} holds no text digest, but {digest!r}: its written text is in its body, {body}")
    left = {k: v for k, v in inline_text(r["kind"], body).items() if v is not None}
    assert not left, f"{what(t)} still holds written text in its body: {left}"
    return digest


def assert_texts_hold(w, marker):
    """Each text, read through `text` and artifact(), holds the marker in every field its writer
    wrote; and a question's, read through question(), too. Kept for the erasure's step."""
    held = []
    for t in texts(w):
        digest = text_digest(t)
        got = written(w.api, t["record"])
        missing = [f for f in t["fields"] if not holds(got.get(f), marker)]
        assert not missing, f"the text of {what(t)} holds no marker in {missing}: {got}"
        question = t["record"]["body"].get("question") if t["record"]["kind"] == "question" else None
        if question:
            read = plain(w.api.question(t["job"], question))
            missing = [f for f in t["fields"] if not holds((read or {}).get(f), marker)]
            assert not missing, f"question({question}) of {t['name']} holds no marker in {missing}: {read}"
        held.append(dict(t, digest=digest, question=question))
    # Any other record that holds text, such as text drome writes itself, resolves through it too.
    seen = {(t["name"], t["record"].get("seq")) for t in held}
    for name in (ASK, CONCERN, COMPLAIN, JUDGED):
        for r in ex.log_of(w, name).records:
            if (name, r.get("seq")) not in seen and r["body"].get("text") is not None:
                written(w.api, r)
    state(w)["texts"] = held


def assert_texts_erased(w):
    """Each text resolves to the erasure: artifact() answers 410 with it, and question() answers
    the erasure in place of needed, why and options."""
    held = state(w).get("texts")
    if not held:
        raise AssertionError("no text was read through the API before the erasure")
    for t in held:
        assert_erased(w, w.api.resolution(t["digest"]), f"the text {t['digest']} of {what(t)}")
        if not t["question"]:
            continue
        read = plain(w.api.question(t["job"], t["question"])) or {}
        left = {k: read[k] for k in WRITTEN["question"] if read.get(k) is not None}
        assert not left, f"question({t['question']}) of {t['name']} still answers {left} after the erasure"
        e = read.get("erased")
        assert isinstance(e, dict) and str(e.get("erasure")) == str(erasure_id(w)), (
            f"question({t['question']}) of {t['name']} answers erased {e!r}, not the erasure "
            f"{erasure_id(w)}")
