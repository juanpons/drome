# SPDX-License-Identifier: Apache-2.0
"""A job's log filtered, and who reads a question (BEHAVIOUR-SPECS.md, 5.24, BS-688 to BS-690;
ARCHITECTURE.md, "drome's API, from area 5.24").

- **A step that needs this area fails as not implemented** until drome's build lists 5.24: each
  Given, before anything is set up.
- **BS-688's job** `j1` holds `n1` and `n2`, agent nodes on `tm` with routes of their own. Each
  answers its first request with drome's `end`, class `capability`; neither declares a pool, so
  each failure is a question to a person (FS-102), which the test answers `retry` through the
  client; the attempt that starts answers with its final answer. So each node has two attempts,
  and `n1`'s first failed and was answered with a retry.
- **The log read through each surface** is `GET /v0/jobs/<job>/log` with the filters as its query,
  `drome view <job> --show log` with `--node`, `--attempt`, `--kind` and `--after`, and the MCP tool
  `view` with `show` `log` and the same names, each as the owner. What each holds is compared with
  the job's whole log, read unfiltered: a record is a node's when its body names the node or one of
  its attempts, or its claim is one of them; an attempt's when its claim or its body names it.
  "After the 5th record" is `after` the `seq` of the whole log's fifth record.
- **A kind** is a record's `kind` exactly, as "The log's records" names it (`attempt-ended`, not
  `attempt`, which is no record kind).
- **BS-689 and BS-690** are area 4.2's private question (test/steps/questions.py) and area 4.8's
  request to the session (support/requests_to.py). The requests are read with `GET /v0/requests`,
  as each user; the session's read is the MCP server's `requests`. An entry's needed, why and
  options are its `needed`, `why` and `options`; "cut" is its `cut`, `{"principals": [...]}`.
"""
import json
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import answerers, clock  # noqa: E402
from support import requests_to as rt  # noqa: E402
from support import types  # noqa: E402,F401
from support import views  # noqa: E402
from support import waits  # noqa: E402
from support.answerers import PERSON_1  # noqa: E402
from support.records import Log  # noqa: E402

AREA = "5.24"
views.AREAS.setdefault(AREA, "a job's log filtered, and who reads a question")
SURFACES = ("the API", "the CLI", "the MCP server")
PRIVATE = "ds-private-q"


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which a job's "
                             "log is read filtered and a cut entry names its principals")


def state(w):
    return w.proj.setdefault("log filters", {})


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- BS-688


@given('"{job:Name}" holds "{a:Name}" and "{b:Name}", each with two attempts, the first of "{first:Name}" '
       'failed and answered with a retry')
def two_nodes_two_attempts(context, job, a, b, first):
    w = context.world
    require(w)
    rt.background_job(w, job, [a, b], w.models[0] if w.models else _tm(w))
    for node in (a, b):
        rt.steps_of(w, node).append(rt.end_call(None, f"{node} cannot do this", cls="capability"))
    rt.apply(w)
    for node in (a, b):
        q = rt.wait_blocked(w, node)
        w.api.answer(w.job_id, q, "retry")
    rt.wait_ended(w, [a, b])
    w.settle()
    state(w).update(nodes=(a, b), first=first)


def _tm(w):
    w.register_model("tm")
    return "tm"


def parse_filter(w, text):
    """{"node", "attempt", "kind", "after"} of a filter as the step says it."""
    f = {}
    rest = text
    if rest.startswith("attempt the second of "):
        node = rest.split('"')[1]
        attempts = [s.get("attempt") for s in w.log().attempts_of(node)]
        if len(attempts) < 2:
            raise AssertionError(f"{node} has {len(attempts)} attempts, not two")
        f["attempt"] = attempts[1]
        f["attempt of"] = node
        return f
    for part in rest.split(" and "):
        part = part.strip()
        if part.startswith("node "):
            f["node"] = part.split('"')[1]
        elif part.startswith("kind "):
            f["kind"] = part.split('"')[1]
        elif part.startswith("after the "):
            n = int("".join(ch for ch in part[len("after the "):] if ch.isdigit()))
            records = w.log().records
            f["after"] = records[n - 1]["seq"]
        else:
            raise AssertionError(f"the filter {text!r} has a part {part!r} the steps do not know")
    return f


def read_on(w, surface, f):
    """{"refused", "code", "seqs", "answer"} of the log read through `surface` with `f`."""
    names = {k: f[k] for k in ("node", "attempt", "kind", "after") if k in f}
    if surface == "the API":
        query = urllib.parse.urlencode(dict({"after": 0}, **names))
        doc = views.raw_read(w, f"/v0/jobs/{urllib.parse.quote(w.job_id, safe='')}/log?{query}")
        if doc.get("refused"):
            return {"refused": True, "code": (doc.get("body") or {}).get("error"), "answer": doc, "seqs": None}
        return {"refused": False, "code": None, "answer": doc, "seqs": seqs_of(doc)}
    if surface == "the CLI":
        args = ["view", w.job_id, "--show", "log"]
        for k, v in names.items():
            args += [f"--{k}", str(v)]
        got = views.via_cli(w, args, AREA)
    else:
        got = views.via_mcp(w, "view", dict({"job": w.job_id, "show": "log"}, **names), AREA)
    return {"refused": got["refused"], "code": got["code"], "answer": got["answer"],
            "seqs": None if got["refused"] else seqs_of(got["answer"])}


def seqs_of(doc):
    records = doc.get("records") if isinstance(doc, dict) else None
    if records is None and isinstance(doc, dict) and isinstance(doc.get("log"), dict):
        records = doc["log"].get("records")
    if not isinstance(records, list):
        raise AssertionError(f"the read answered {json.dumps(doc)[:300]}, not {{\"records\": [...]}}")
    return [r.get("seq") for r in records]


@when('the log of "{job:Name}" is read through each surface with {text}')
def read_filtered(context, job, text):
    w = context.world
    rt.of_job(w, job)
    f = parse_filter(w, text)
    state(w)["filter"] = f
    state(w)["reads"] = {s: read_on(w, s, f) for s in SURFACES}


def attempts_of(log, node):
    return {s.get("attempt") for s in log.attempts_of(node)}


def of_node(record, node, attempts):
    b = record.get("body") or {}
    return b.get("node") == node or b.get("attempt") in attempts or record.get("claim") in attempts


def of_attempt(record, attempt):
    b = record.get("body") or {}
    return b.get("attempt") == attempt or record.get("claim") == attempt


def the_reads(w):
    got = state(w).get("reads")
    if not got:
        raise AssertionError("the log was not read before this step")
    return got


def compare(w, want, what):
    problems = []
    for surface, got in the_reads(w).items():
        if got["refused"]:
            problems.append(f"{surface} refused the read: {json.dumps(got['answer'])[:300]}")
        elif got["seqs"] != want:
            problems.append(f"{surface} gave the records {got['seqs']}, not {want}")
    no_problems(what, problems)


@then('it holds every record of "{node:Name}" and of its attempts, in log order, and none of "{other:Name}"')
def holds_node(context, node, other):
    w = context.world
    log = w.log()
    mine = attempts_of(log, node)
    compare(w, [r["seq"] for r in log.records if of_node(r, node, mine)], f"the log of {node}")


@then('it holds only the records of that attempt, in log order')
def holds_attempt(context):
    w = context.world
    a = state(w)["filter"]["attempt"]
    compare(w, [r["seq"] for r in w.log().records if of_attempt(r, a)], f"the log of {a}")


@then('it holds only the "{k1:Name}" and "{k2:Name}" records of "{node:Name}", in log order')
def holds_kinds(context, k1, k2, node):
    w = context.world
    log = w.log()
    mine = attempts_of(log, node)

    compare(w, [r["seq"] for r in log.records if of_node(r, node, mine) and r.get("kind") in (k1, k2)],
            f"the {k1} and {k2} records of {node}")


@then('it holds the records of "{node:Name}" after the {n:d}th, and none before')
def holds_after(context, node, n):
    w = context.world
    log = w.log()
    mine = attempts_of(log, node)
    after = state(w)["filter"]["after"]
    compare(w, [r["seq"] for r in log.records if r["seq"] > after and of_node(r, node, mine)],
            f"the log of {node} after record {after}")


@then('the read is refused "{code:Name}", naming "{kind:Name}"')
def read_refused_naming(context, code, kind):
    w = context.world
    problems = []
    for surface, got in the_reads(w).items():
        text = json.dumps(got["answer"], default=str)
        if not got["refused"] or (got["code"] != code and code not in text) or kind not in text:
            problems.append(f"{surface} answered {text[:300]}")
    no_problems(f"the read with the kind {kind}", problems)


@then('the three surfaces answer alike')
def surfaces_alike(context):
    w = context.world
    got = {s: (g["refused"], g["seqs"]) for s, g in the_reads(w).items()}
    assert len(set(map(repr, got.values()))) == 1, f"the surfaces answered differently: {got}"


# --- BS-689: a cut entry says which principals cut it


@given('the policy of "{job:Name}" lists "{who:Name}" in "readers" for "{p:Name}"')
@given('the policy of "{job:Name}" lists only "{who:Name}" in "readers" for "{p:Name}"')
def readers_list(context, job, who, p):
    w = context.world
    require(w)
    first_node(w, job)
    if who != "person-1":
        raise AssertionError(f"the scenario's reader is person-1, not {who}")
    w.policy_of(job)["readers"] = [{"principal": p, "people": [PERSON_1]}]
    state(w)["readers"] = True


@given('the policy of "{job:Name}" names no "readers"')
def readers_none(context, job):
    w = context.world
    require(w)
    first_node(w, job)
    w.policy_of(job).pop("readers", None)
    state(w)["readers"] = False


def first_node(w, job):
    """Area 5.24 has no Background: the job is area 4.6's, j1 whose first node n1 is an agent on tm,
    under a policy naming no channel whose approvers are person-1 and person-2, on a drome started
    with no notification channel, so that an offer is recorded in the inbox (test/steps/questions.py),
    set here when no step has set it."""
    w.job_name = w.job_name or job
    if w.node_name is None:
        if w.channel or w.with_channel or w.agent:
            w.reconfigure(channel=False, agent=None, expiry=w.with_expiry)
        if "tm" not in w.models:
            w.register_model("tm")
        w.node_name, w.node = "n1", {}
        w.qa = {"questions": {}, "subject": None}
        w.policy_of(w.job_name).update({"approvers": [answerers.PERSON_1, answerers.PERSON_2], "notify": None})


def requests_as(w, who):
    """The entries of the requests `who` reads through the API."""
    user = {"person-1": answerers.PERSON_1, "person-2": answerers.PERSON_2}[who]
    got = answerers.call(w.drome.socket, user, "requests")
    if "refused" in got:
        raise AssertionError(f"{rt.not_built(w)}the requests were refused to {who}: {got['refused']}")
    a = got["ok"]
    found = a.get("items") if isinstance(a, dict) else None
    if not isinstance(found, list):
        raise AssertionError(f"the requests {who} read are {a!r}, not {{\"items\": [...]}}")
    return found


@when('"{a:Name}" and "{b:Name}" each read the requests')
def each_reads_requests(context, a, b):
    w = context.world
    w.flush_givens()
    state(w)["requests"] = {who: requests_as(w, who) for who in (a, b)}


def question_of(w):
    q = (w.qa.get("questions") or {}).get(w.node_name) or (w.qa.get("questions") or {}).get("n1")
    if not q:
        raise AssertionError("the scenario's question was never found")
    return q


def entry_of(w, who):
    q = question_of(w)
    found = [e for e in state(w)["requests"][who] if isinstance(e, dict) and e.get("question") == q]
    if len(found) != 1:
        raise AssertionError(f"the requests give {who} {len(found)} entries of {q}: {found}")
    return found[0]


@then("both entries carry the question's labels")
def entries_labels(context):
    w = context.world
    q = question_of(w)
    want = answerers.ok(w.drome.socket, answerers.PERSON_1, "question", w.job_id, q).get("labels")
    bad = {who: entry_of(w, who).get("labels") for who in state(w)["requests"]
           if entry_of(w, who).get("labels") != want}
    assert want and not bad, f"the entries carry {bad}, not the question's labels {want}"


def holds_marker(w, e, m):
    return w.marker(m) in json.dumps([e.get("needed"), e.get("why"), e.get("options")], ensure_ascii=False)


@then('the entry "{who:Name}" reads holds "{m:Name}" in its needed, why or options, and no "cut"')
def entry_full(context, who, m):
    w = context.world
    e = entry_of(w, who)
    assert holds_marker(w, e, m) and "cut" not in e, f"the entry {who} reads is {e}"


@then('the entry "{who:Name}" reads holds no needed, why or options, and "cut" naming "{p:Name}"')
def entry_cut_naming(context, who, p):
    w = context.world
    e = entry_of(w, who)
    problems = [f"it holds {k}" for k in ("needed", "why", "options") if e.get(k)]
    if p not in ((e.get("cut") or {}).get("principals") or []):
        problems.append(f"its cut is {e.get('cut')!r}")
    no_problems(f"the entry {who} reads, {e}", problems)


# --- BS-690: with no readers named, the owner and the session read the question


@given('"{node:Name}" has read content private to "{p:Name}" and raises a request to the session holding '
       'marker "{m:Name}"')
def private_request(context, node, p, m):
    w = context.world
    require(w)
    if not w.models:
        _tm(w)
    rt.background_job(w, w.job_name or "j1", [node], w.models[0])
    readers = (w.policy or {}).get("readers")
    labels = {"confidentiality": {"level": "private", "principal": p}, "use": [], "integrity": "trusted"}
    w.datasets[PRIVATE] = labels
    w.apply([w.dataset_manifest(PRIVATE)])
    got = w.api.import_artifact(PRIVATE, json.dumps(f"private {rt.programs.nonce()}").encode())
    w.imported[PRIVATE] = [got["digest"]]
    w.dataset_inputs.setdefault(node, []).append(PRIVATE)
    if readers is not None:
        w.policy_of(w.job_name)["readers"] = readers
    rt.steps_of(w, node).append(rt.end_call(rt.SESSION, f"a request {w.marker(m)}"))
    rt.apply(w)
    q = rt.wait_blocked(w, node)
    state(w).update(question=q, marker=m, principal=p)


@when('the session reads the requests through the MCP server, the policy\'s questions.agentSeconds pass, and '
      '"{who:Name}" reads the requests')
def session_then_owner(context, who):
    w = context.world
    if who != "owner":
        raise AssertionError(f"the step is about owner, not {who}")
    s = state(w)
    s["session read"] = rt.items(w, rt.read(w, rt.MCP, None), "the session's read of the requests")
    seconds = ((w.policy or {}).get("questions") or {}).get("agentSeconds", 600)
    clock.advance(w, seconds + 1)
    w.settle()

    def owner_read():
        return rt.items(w, rt.read(w, rt.API, rt.OWNER), "the owner's read of the requests")
    # Read again until the owner's read holds the question (issue #330; BS-690 in fixes-16's own
    # whole-suite run: under load drome offered it to the owner after this step had settled).
    s["owner read"] = waits.until(w, owner_read, lambda got: bool(rt.entries_of(got, s["question"])))


def read_entry(w, key):
    q = state(w)["question"]
    found = rt.entries_of(state(w)[key], q)
    if len(found) != 1:
        raise AssertionError(f"the {key} gives {len(found)} entries of {q}: {state(w)[key]}")
    return found[0]


@then('the session\'s entry holds "{m:Name}"')
@then('the owner\'s entry holds "{m:Name}"')
def entry_holds_marker(context, m):
    w = context.world
    for key in ("session read", "owner read"):
        e = read_entry(w, key)
        assert holds_marker(w, e, m) and "cut" not in e, f"the entry of the {key} is {e}"


@then('the session\'s entry is cut, naming "{p:Name}"')
@then('the owner\'s entry is cut, naming "{p:Name}"')
def entry_is_cut(context, p):
    w = context.world
    for key in ("session read", "owner read"):
        e = read_entry(w, key)
        assert p in ((e.get("cut") or {}).get("principals") or []) and not holds_marker(w, e, state(w)["marker"]), (
            f"the entry of the {key} is {e}")
