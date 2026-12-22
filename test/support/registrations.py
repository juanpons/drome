# SPDX-License-Identifier: Apache-2.0
"""Area 7.2's support: objects a job produces (BEHAVIOUR-SPECS.md, 7.2; ARCHITECTURE.md, "drome's API,
from area 7.2").

- **Who is who.** `owner` is the tests' own user, who declares sk-br, the Checks, the policy and every
  job. `person-1` is a member of `default` and no owner: drome is started with `--owner` (World.member),
  so that an answer of someone else's can be shown refused. The policy of `j1` names `person-1` its one
  approver, so that what person-1 is refused is refused because the registration is the owner's alone.
- **`sk-br`** is a Skill of `default`, declared by the owner at version 1 with a text holding a marker of
  the scenario's own. A candidate is the output of a producer node of the registering job: a JSON string
  naming the candidate and a marker of its own, which is UTF-8 text; each producer's output contract
  runs TEXT_CHECK, so that a receipt has a check behind the artifact (FS-331).
- **`g1`** is a program effect node of `j1` declaring `registers: {kind: Skill, name: sk-br}`, reading
  the producers' outputs as its inputs. At each attempt it asks the test, through REPORTER, which
  candidate to register now — "r1" the first input, "r2" the second, anything else none — since an
  approval starts a new attempt that runs the program again ("An approval releases the unit"). It
  reports drome's answer to each call, then hands over bytes of its own.
- **The comparison** runs on `tm`, the adoption entry's model: tm answers by the Skill text a request
  carries (a route per marker), with "passes case-01; case-02; …" for the cases that version passes, and
  the Check of case k, `chk-case-kk`, passes when the output holds "case-kk;". The policy's entry has 2
  cases and a margin of 1 unless a step says otherwise; the current version passes none, and a candidate
  passes every case unless a step says how many.
- **The owner's question** is read from view(show='state') and the job log; the owner answers through the
  client, as the tests' own user; person-1 through the client run as person-1 (support/answerers.py).
- **drome's own act tools (BS-321)**: n1 is the one node of `jt`, a job of its own in `default` beside
  the Background's j1, an agent on tm that answers at once. Declared to export, it exports to `pb`, which
  accepts exports from `default` (area 6.2's projects), jt then naming `default` (World.qualify); to
  append, to `ds-history`, internal and trusted (area 7.1); to register, a new version of sk-br, jt's policy declaring the adoption entry, as BS-242's
  does, since a job registering needs one (FS-329). Each request tm received is read for which of the
  three it defines, by name without its version.
- **`m-ft`** is registered by `jm`: `tr` reads the Dataset ds-p-4711, private to p-4711, and hands over
  bytes of its own, its weights; `rg`, an effect node declaring `registers: {kind: Model, name: m-ft}`,
  registers them with a context window and a price, as a first version must. The owner then declares the
  serving version: the weights and the endpoint of a test model of the scenario's own, into `default`.
"""
import json
import re
import time

from doubles import control
from doubles.common import plain
from support import acceptance as ac
from support import budget as bd
from support import context as ctx
from support import answerers
from support import datasets as ds
from support import erasure as er
from support import exports as ex
from support import policies
from support import programs
from support import projects as pj
from support.records import Log, name_of, written
from support.world import REPORTER

DEFAULT = "default"
SKILL = "sk-br"
JOB = "j1"
REGISTERER = "g1"
PRODUCERS = ("s1", "s2")      # the producers of the candidates, in the order g1 reads them
MODEL = "tm"                  # the adoption entry's model, on which the comparison's attempts run
POLICY = "policy-j1"
TEXT_CHECK = "chk-text"       # each producer's output check: its output is not empty
CASE = "chk-case-{:02d}"
DEFAULT_CASES, DEFAULT_MARGIN = 2, 1
REGISTER_TOOL = "drome_register"
NOT_OWNER = answerers.PERSON_1
DERIVATION_JOB, DERIVATION = "jdr", "dr"
FT = "m-ft"
FT_JOB, TRAINER, FT_REGISTERER = "jm", "tr", "rg"
FT_DOUBLE = "m-ft"            # the test model that serves m-ft once the owner names its endpoint
PRINCIPAL = "p-4711"
PRIVATE_DATASET = "ds-p-4711"
PUBLIC_DATASET = "ds-public"
USER_JOB, USER = "ju", "n1"   # BS-246's job using m-ft, and its node
READER_JOB = "jn"             # BS-245's job, whose node n1 makes a request to m-ft
WINDOW = 32768
RESPONSE_USD = 0.001          # what each of tm's responses costs, so that the comparison spends
FREE = {"inputPerMTok": 0, "outputPerMTok": 0}
PUBLIC = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}
OUTPUT = {"schema": {}, "checks": [TEXT_CHECK], "strength": "executable"}
WAIT = 600.0                  # the longest a registration is waited for: a comparison runs 2 × cases attempts
HEX = re.compile(r"[0-9a-f]{64}")
USAGE_TOKENS = bd.USAGE_TOKENS
ASK = programs.ANSWER         # what begins each word the test answers g1's question with
NONE = ASK + "none"


def state(w):
    return w.adoption


def require(w):
    """Projects are built, and so is area 7.2, or the step fails as not implemented."""
    pj.require(w)
    if "7.2" not in w.areas_built():
        raise AssertionError("not implemented: drome's build does not list area 7.2, in which a job "
                             "registers a new version of a Model or a Skill")


# --- the Background


def background(w):
    """Once: drome with an owner and person-1 beside it, REPORTER, tm and TEXT_CHECK registered, and
    what the scenario has not said yet at its defaults."""
    require(w)
    s = state(w)
    if s.get("ready"):
        return s
    w.member(NOT_OWNER, ["Job"], ["*"])
    w.ensure_reporter()
    w.prices[MODEL] = {"inputPerMTok": RESPONSE_USD * 1e6 / USAGE_TOKENS, "outputPerMTok": 0}
    if MODEL not in w.models:
        w.register_model(MODEL)
    else:
        w.apply([w.model_manifest(MODEL)])
    w.checks[TEXT_CHECK] = "test -s /run/drome/output"
    w.apply([w.check_manifest(TEXT_CHECK)])
    s.update(ready=True, cases=DEFAULT_CASES, margin=DEFAULT_MARGIN, current=0, adoption=True,
             policy_version=0, candidates=[], allow=False, markers={})
    return s


def marker(what):
    return f"{what}-{programs.nonce()}"


def declare_skill(w):
    """sk-br at version 1, the owner's, its text holding the current version's marker; what drome holds
    of version 1 is kept, to be compared at the end."""
    s = state(w)
    s["markers"]["current"] = marker("skill-current")
    w.skills[SKILL] = f"{SKILL}, version 1, the current one: {s['markers']['current']}"
    w.apply([w.skill_manifest(SKILL)])
    got = newest(w, "Skill", SKILL)
    assert got["version"] == 1, f"object(Skill, {SKILL}) answered version {got['version']}, not 1: {got}"
    s["v1"] = got
    return got


# --- objects, as drome holds them ("Reading")


def check_object(got, kind, name, version=None):
    if not isinstance(got, dict) or not isinstance(got.get("version"), int) or not isinstance(got.get("spec"), dict):
        raise AssertionError(f"object({kind}, {name}{', ' + str(version) if version else ''}) answered "
                             f"{got!r}, not {{\"kind\", \"name\", \"version\", \"spec\"}}")
    if version is not None and got["version"] != version:
        raise AssertionError(f"object({kind}, {name}, {version}) answered version {got['version']}")
    return got


def newest(w, kind, name):
    return check_object(w.api.object(kind, name), kind, name)


def at(w, kind, name, version):
    return check_object(w.api.object(kind, name, version), kind, name, version)


def object_or_none(w, kind, name, version):
    """object(kind, name, version), or None when drome refuses it or finds none."""
    api = w.api
    try:
        got = api.raw.object(kind, name, version)
    except api.drome.NotReachable as e:
        raise AssertionError(f"drome not reachable: object({kind}, {name}, {version}): {e}") from None
    except api.absent():
        return None
    except Exception as e:  # noqa: BLE001 - the client is under test too
        raise AssertionError(f"client object({kind}, {name}, {version}) raised {type(e).__name__}: {e}") from None
    got = plain(got)
    return None if got is None else check_object(got, kind, name, version)


def skill_at_version(w, v):
    """sk-br is at version v: its newest version is v, and no version past it exists."""
    got = newest(w, "Skill", SKILL)
    later = object_or_none(w, "Skill", SKILL, v + 1)
    assert got["version"] == v and later is None, (
        f"{SKILL} is at version {got['version']}{', and holds version ' + str(v + 1) if later else ''}; the "
        f"scenario expects version {v}")
    return got


def unchanged_v1(w):
    """Version 1 of sk-br is what it was when the Background declared it: its text, its labels, and no
    registration."""
    before = state(w).get("v1")
    if before is None:
        raise AssertionError(f"version 1 of {SKILL} was not read when it was declared")
    now = at(w, "Skill", SKILL, 1)
    for key in ("spec", "labels", "registration"):
        assert now.get(key) == before.get(key), (
            f"the {key} of version 1 of {SKILL} was {before.get(key)!r} and is now {now.get(key)!r}")
    assert now["spec"].get("text") == w.skills[SKILL], (
        f"version 1 of {SKILL} holds the text {now['spec'].get('text')!r}, not the owner's")
    return now


def registrations(w):
    got = w.api.registrations()
    got = got.get("registrations") if isinstance(got, dict) and "registrations" in got else got
    if not isinstance(got, list) or not all(isinstance(r, dict) for r in got):
        raise AssertionError(f"registrations() answered {got!r}, not a list of records")
    return got


def labels_of(got):
    return got.get("labels") if isinstance(got, dict) else None


def assert_object_private(w, got, principal):
    what = f"version {got['version']} of {got.get('kind') or 'the object'} {got.get('name')}"
    assert er.private_to(labels_of(got), principal), (
        f"{what} carries the labels {labels_of(got)!r}, not private to {principal}")


# --- the policy and its adoption entry


def case_check(k):
    return CASE.format(k)


def case_word(k):
    return f"case-{k:02d};"


def adoption_entry(s):
    return {"kind": "Skill", "name": SKILL, "model": MODEL,
            "cases": [{"task": f"Case {k} of the adoption of {SKILL}: answer as your skill tells you.",
                       "check": case_check(k)} for k in range(1, s["cases"] + 1)],
            "margin": s["margin"]}


def policy_manifest(w):
    """The policy of j1, its next version: person-1 its approver, the base channel, and the adoption entry
    for sk-br unless the scenario declares none."""
    s = state(w)
    s["policy_version"] += 1
    spec = {"approvers": [NOT_OWNER]}
    if w.channel:
        spec["notify"] = w.channel
    if s["adoption"]:
        spec["adoption"] = [adoption_entry(s)]
    return {"apiVersion": "drome/v0", "kind": "Policy",
            "metadata": {"name": POLICY, "version": s["policy_version"], "project": DEFAULT}, "spec": spec}


def case_checks(w):
    """The Checks of the entry's cases, each registered once."""
    s = state(w)
    missing = []
    for k in range(1, s["cases"] + 1):
        name = case_check(k)
        if name not in w.check_versions:
            w.checks[name] = f"grep -q {programs.q(case_word(k))} /run/drome/output && exit 0; exit 1"
            missing.append(w.check_manifest(name))
    if missing:
        w.apply(missing)


def declare_policy(w):
    if state(w)["adoption"]:
        case_checks(w)
    w.ensure_channel()
    w.apply([policy_manifest(w)])


# --- what tm answers


def passes_text(n):
    return json.dumps("passes " + (" ".join(case_word(k) for k in range(1, n + 1)) if n else "nothing"))


def script_model(w):
    """tm answers each request by the Skill text it carries: a route for the current version's marker
    and one for each candidate's."""
    s = state(w)
    routes = [{"match": s["markers"]["current"], "steps": [], "final": passes_text(s["current"])}]
    for c in s["candidates"]:
        routes.append({"match": c["marker"], "steps": [], "final": passes_text(c["passes"])})
    w.doubles[MODEL].control("script", {"steps": [], "final": passes_text(0), "routes": routes})
    w.doubles[MODEL].control("usage", {"prompt_tokens": USAGE_TOKENS, "completion_tokens": 0})


# --- candidates, and the programs that make and register them


def candidate(w, passes=None):
    """The next candidate: its marker, its text, and how many cases it passes (every case by default)."""
    s = state(w)
    k = len(s["candidates"]) + 1
    m = marker(f"skill-candidate{k}")
    c = {"k": k, "marker": m, "passes": s["cases"] if passes is None else passes,
         "text": f"{SKILL}, candidate {k}: {m}"}
    s["candidates"].append(c)
    return c


def producer(w, text):
    """A program that hands over `text` as a JSON string, checked by TEXT_CHECK."""
    return ex.program(w, programs.emit(json.dumps(text)), output=dict(OUTPUT))


def register_request(var, extra=None):
    """A call of drome_register through POST /v1/tool/call, its reference the digest in $var."""
    body = json.dumps({"tool": REGISTER_TOOL, "arguments": dict({"reference": "@REF@"}, **(extra or {}))},
                      separators=(",", ":"))
    quoted = body.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`")
    return f'{programs.UNIT} POST /v1/tool/call "{quoted.replace("@REF@", "$" + var)}"'


def registering(job, node, extra=None, ask=True):
    """Reads its inputs; registers the nth of them when the test answers "rn", or the first at once
    without `ask`; reports drome's answer; hands over bytes of its own."""
    def reg(i):
        return "; ".join([ex.answered("g", register_request(str(i), extra)), ex.report("register", job, node, "g")])
    parts = [ex.inputs_read(), "set -- $ds"]
    if ask:
        parts.append(programs.ask(node, {"job": programs.q(job)},
                                  {f"r{i}": reg(i) for i in (1, 2)}).strip().rstrip(";").strip())
    else:
        parts.append(reg(1))
    parts.append(programs.emit_unique(node))
    return "; ".join(parts)


def answer_asks(w, job, node, n):
    """g1's question, answered "r1" … "rn" at its first n attempts that ask, and NONE after."""
    w.doubles[REPORTER].control("answer", {"match": {"report": "ask", "node": node, "job": job},
                                           "results": [f"{ASK}r{i}" for i in range(1, n + 1)], "then": NONE})


def registering_doc(w, name, node, registers, producers, extra=None, ask=True, touches=True, inputs=None):
    """The job `name` of default: `node`, its result, reading the outputs of `producers` [(name, spec)];
    an effect node declaring `registers` when `touches`, a derivation otherwise."""
    more = {"touches": "effect", "registers": registers} if touches else {}
    if registers and not touches:
        raise AssertionError("a derivation declares nothing it registers")
    spec = ex.program(w, registering(name, node, extra, ask), [REPORTER], **more)
    nodes_inputs = {node: [{"from": p} for p, _ in producers]}
    nodes_inputs.update(inputs or {})
    return ex.job_doc(w, name, DEFAULT, [(node, spec)] + list(producers), nodes_inputs, policy=POLICY)


def skill_doc(w, n_candidates):
    """j1: g1 reading the first n candidates' producers."""
    s = state(w)
    producers = [(PRODUCERS[i], producer(w, c["text"])) for i, c in enumerate(s["candidates"][:n_candidates])]
    return registering_doc(w, JOB, REGISTERER, {"kind": "Skill", "name": SKILL}, producers)


# --- running, and answering the owner's questions


def is_registration(q):
    names = q.get("names") or {}
    return q.get("raisedBy") == "registration" or ("object" in names and "reference" in names)


def decider(w):
    """Allows every registration question, as the owner, when the scenario says the owner does; leaves
    it open otherwise. Any other question is one the scenario does not expect."""
    def decide(node, q):
        if is_registration(q):
            return "allow" if state(w).get("allow") else None
        raise AssertionError(f"{node} asks {q}, which the scenario does not expect: its inputs are trusted "
                             "and it declares no approval mode")
    return decide


def submit(w, doc):
    """`doc` declared by the owner, with the policy of j1 declared first when it names it: drome's answer."""
    if doc["spec"].get("policy") == POLICY and not state(w)["policy_version"]:
        declare_policy(w)
    w.ensure_reporter()
    return ex.submit(w, doc)


def run(w, doc, until, what):
    answer = submit(w, doc)
    ex.admitted(answer, doc["metadata"]["name"])
    return ex.wait(w, what, until, decider(w), timeout=WAIT)


def node_info(w, name, node):
    job = ex.job_of(w, name)["job"]
    return ((w.api.view(job=job, show="state") or {}).get("nodes") or {}).get(node) or {}


def open_registration(info):
    found = [q for q in info.get("questions") or [] if q.get("open") and is_registration(q)]
    return found[0] if found else None


def asked_or_ended(w, name, node):
    """What waits for one registration: its question open, or the node ended."""
    def ask():
        info = node_info(w, name, node)
        q = open_registration(info)
        if q:
            return {"asked": q}
        if info.get("state") not in ex.NOT_ENDED:
            return {"ended": info}
        return None
    return ask


def ended(w, name, node):
    def ask():
        info = node_info(w, name, node)
        return {"ended": info} if info.get("state") not in ex.NOT_ENDED else None
    return ask


def registers_skill(w, n=1):
    """j1 run with g1 told to register the first n candidates in turn. With one, until its question is
    open or g1 has ended; with several, the owner allowing each, until g1 has ended."""
    s = state(w)
    if len(s["candidates"]) < n:
        raise AssertionError(f"the scenario gave {len(s['candidates'])} candidates, not {n}")
    script_model(w)
    answer_asks(w, JOB, REGISTERER, n)
    s["submitted_at"] = time.time()
    doc = skill_doc(w, n)
    if n == 1 and not s["allow"]:
        got = run(w, doc, asked_or_ended(w, JOB, REGISTERER), f"{REGISTERER}'s registration asked or ended")
    else:
        got = run(w, doc, ended(w, JOB, REGISTERER), f"the end of {REGISTERER}")
    s["outcome"] = got
    return got


def job_id(w, name=JOB):
    return ex.job_of(w, name)["job"]


def log(w, name=JOB):
    return Log(w.api.view(job=job_id(w, name), show="log")["records"])


def candidate_digest(w, k, name=JOB):
    """The digest of candidate k: the output its producer published."""
    return ex.published(w, name, PRODUCERS[k - 1])


def the_question(w):
    got = (state(w).get("outcome") or {}).get("asked")
    if not got:
        info = state(w).get("outcome", {}).get("ended")
        raise AssertionError(f"{REGISTERER}'s registration raised no question: {REGISTERER} ended {info!r}, "
                             f"having reported {reports(w, JOB)}")
    return got


def question_record(w, q):
    return ac.question(log(w), q)["body"]


def written_of(w, lg, q):
    """The written text of the question record of `q` (its options among it)."""
    return written(w.api, ac.question(lg, q))


def offers(w, q):
    return ac.offers(log(w), q)


def reports(w, name):
    return [ex.answer_of(r) for r in ex.reported(w, "register", name)]


# --- the comparison ("The comparison")


def comparisons(lg):
    """The comparison records of a log: by their kind, or by their shape."""
    return [r for r in lg.records
            if r.get("kind") == "comparison"
            or (isinstance(r["body"].get("cases"), list) and "passes" in r["body"] and "margin" in r["body"])]


def comparison_at(lg, seq):
    found = [r for r in lg.records if r.get("seq") == seq]
    if not found:
        raise AssertionError(f"the job log holds no record {seq}, the comparison the question names")
    body = found[0]["body"]
    if not isinstance(body.get("cases"), list) or "passes" not in body:
        raise AssertionError(f"record {seq}, which the question names as its comparison, is "
                             f"{found[0].get('kind')} {body}, not a comparison")
    return body


def assert_comparison(body, current, candidate, outcome):
    """The record compares every case of the entry, in order, each with both versions' results, and
    its counts and outcome are what the scripted passes give."""
    s_cases = len(body.get("cases") or [])
    problems = []
    cases = body["cases"]
    n = current["cases"]
    if s_cases != n:
        problems.append(f"it holds {s_cases} cases, not {n}")
    for k, case in enumerate(cases, 1):
        if not isinstance(case, dict):
            problems.append(f"case {k} is {case!r}")
            continue
        if name_of(case.get("check")) != case_check(k):
            problems.append(f"case {k} names the check {case.get('check')!r}, not {case_check(k)}")
        want_cur = "pass" if k <= current["current"] else "not pass"
        want_cand = "pass" if k <= candidate else "not pass"
        for side, want in (("current", want_cur), ("candidate", want_cand)):
            got = case.get(side)
            if got is None:
                problems.append(f"case {k} gives no result for the {side} version")
            elif (got == "pass") != (want == "pass"):
                problems.append(f"case {k} gives the {side} version {got!r}, where its scripted answer would {want}")
    want_passes = {"current": current["current"], "candidate": candidate}
    if body.get("passes") != want_passes:
        problems.append(f"its passes are {body.get('passes')!r}, not {want_passes}")
    if body.get("margin") != current["margin"]:
        problems.append(f"its margin is {body.get('margin')!r}, not {current['margin']}")
    if body.get("outcome") != outcome:
        problems.append(f"its outcome is {body.get('outcome')!r}, not {outcome!r}")
    obj = body.get("object") or {}
    if (obj.get("kind"), obj.get("name")) != ("Skill", SKILL):
        problems.append(f"it names the object {obj!r}, not the Skill {SKILL}")
    if body.get("current") != 1:
        problems.append(f"it compares against version {body.get('current')!r}, not 1")
    assert not problems, "the comparison record " + json.dumps(body)[:600] + ": " + "; ".join(problems)


def comparison_attempts(lg, call):
    """The ids of the comparison's attempts: role `comparison`, or named after the call."""
    return {a.get("attempt") for a in (r["body"] for r in lg.kind("attempt-started"))
            if a.get("role") == "comparison" or str(a.get("attempt") or "").startswith(f"{call}-cmp-")}


# --- what a refused call leaves


def register_records(lg):
    """The records naming a call of drome_register: (intents, closings)."""
    def is_register(r):
        target = r["body"].get("target")
        return name_of(target.get("name") if isinstance(target, dict) else target) == REGISTER_TOOL
    return [r for r in lg.kind("intent") if is_register(r)], [r for r in lg.kind("closing") if is_register(r)]


def assert_refused(w, name, code, call=None):
    """The job's one registration was refused before it was made: the program was answered with a refusal
    naming `code`; the call is closed `refused`, its reason naming `code`; and there is no intent of it."""
    got = reports(w, name)
    assert len(got) == 1, f"the program of {name} reported {len(got)} answers to its one registration: {got}"
    a = got[0]
    assert ds.refused_answer(a) and code in a["text"], (
        f"drome answered the registration of {name} {a['status']} {a['text'][:300]!r}; the scenario "
        f"expects it refused, {code}")
    lg = log(w, name)
    intents, closings = register_records(lg)
    if call is None and isinstance(a["body"], dict):
        call = a["body"].get("call")
    if call:
        intents = [r for r in intents if r["body"].get("call") == call]
        closings = [r for r in closings if r["body"].get("call") == call] or [
            r for r in lg.closings(call)]
    assert not intents, (f"the job log of {name} holds an intent of the registration, "
                         f"{[r['body'] for r in intents]}: one refused before it is made has none")
    refused = [r for r in closings if r["body"].get("outcome") == "refused"
               and code in str([r["body"].get("reason"), written(w.api, r)])]
    assert refused, (f"the job log of {name} closes no call of {REGISTER_TOOL} refused with {code}: "
                     f"{[r['body'] for r in closings]}")


# --- m-ft


def ft_double(w):
    """The test model whose endpoint the owner names for m-ft: a tm of its own, which drome reaches only
    once a version names it."""
    if FT_DOUBLE not in w.doubles:
        w.doubles[FT_DOUBLE] = control.model()
    return w.doubles[FT_DOUBLE]


def ft_doc(w):
    """jm: rg, registering m-ft from the output of tr, which reads ds-p-4711."""
    tr = ex.program(w, er.reads_inputs(TRAINER))
    extra = {"contextWindow": WINDOW, "price": dict(FREE)}
    return registering_doc(w, FT_JOB, FT_REGISTERER, {"kind": "Model", "name": FT}, [(TRAINER, tr)], extra,
                           inputs={TRAINER: [{"dataset": PRIVATE_DATASET}]})


def register_ft(w):
    """m-ft registered from weights trained on content private to p-4711, the owner allowing it: its
    version 1 and the weights' digest."""
    s = state(w)
    er.dataset(w, PRIVATE_DATASET, PRINCIPAL)
    answer_asks(w, FT_JOB, FT_REGISTERER, 1)
    s["allow"] = True
    run(w, ft_doc(w), ended(w, FT_JOB, FT_REGISTERER), f"the end of {FT_REGISTERER}")
    weights = ex.published(w, FT_JOB, TRAINER)
    got = newest(w, "Model", FT)
    assert got["version"] == 1 and got["spec"].get("weights") == weights, (
        f"object(Model, {FT}) answered {got}, not version 1 registered from the weights {weights}, "
        f"{FT_REGISTERER} having reported {reports(w, FT_JOB)}")
    assert not got["spec"].get("endpoint"), f"version 1 of {FT}, made by registration, names an endpoint: {got}"
    s["ft"] = {"weights": weights, "registered": 1}
    return got


def ft(w):
    got = state(w).get("ft")
    if not got:
        raise AssertionError(f"the scenario registered no version of {FT}")
    return got


def serving_manifest(w, version):
    f = ft(w)
    return {"apiVersion": "drome/v0", "kind": "Model",
            "metadata": {"name": FT, "version": version, "project": DEFAULT},
            "spec": w.asked_model(FT, {"endpoint": ft_double(w).endpoint, "weights": f["weights"],
                                       "contextWindow": WINDOW, "price": dict(FREE)})}


def declare_serving(w):
    """The owner's version of m-ft naming the weights and the test endpoint, the next version."""
    f = ft(w)
    version = newest(w, "Model", FT)["version"] + 1
    w.apply([serving_manifest(w, version)])
    got = at(w, "Model", FT, version)
    assert got["spec"].get("endpoint") == ft_double(w).endpoint and got["spec"].get("weights") == f["weights"], (
        f"version {version} of {FT} holds {got['spec']}, not the weights and the endpoint the owner named")
    f["declared"] = version
    return got


def user_doc(w, version=1):
    """BS-246's job: n1, an agent on m-ft, unpinned, so that it resolves to the newest version."""
    doc = ex.job_doc(w, USER_JOB, DEFAULT, [(USER, {"model": FT, "tools": []})])
    doc["metadata"]["version"] = version
    return doc


# --- BS-285: the comparison's connections and spend


def endpoints(w):
    return policies.endpoints(w)


def unrecorded(w, entries, lg):
    """The captured connections that are no call recorded in `lg`, each described."""
    known = endpoints(w)
    recorded = policies.called(lg)
    out = []
    for e in entries:
        if e["call"] == "resolve":
            out.append(f"drome looked up the name {e['name']}")
            continue
        where = f"{e['host']}:{e['port']}"
        who = known.get(where)
        if who is None:
            out.append(f"drome connected to {where}, which is no double of the scenario")
        elif who not in recorded:
            out.append(f"drome connected to {who} at {where}, and the log of {JOB} records no call to it")
    return out


# --- BS-321: drome's own act tools, as a model sees them


ACT_TOOLS = (ex.EXPORT_TOOL, ds.APPEND_TOOL, REGISTER_TOOL)
EXPORT_AS = "rep-1"   # the name n1's export would take in pb


def act_node(w, node, model, declares):
    """`node`, the scenario's one node, an agent effect node on `model`, granted no tool, declaring
    `declares`: exportsTo, appendsTo or registers, or none of them."""
    if node != w.node_name:
        raise AssertionError(f"{node} is not the scenario's node, {w.node_name}")
    if model != MODEL:
        raise AssertionError(f"the scenario's model is {MODEL}, not {model}")
    if model not in w.models:
        w.register_model(model)
    w.node = dict({"kind": "effect", "touches": "effect", "model": model, "tools": []}, **declares)
    return w.node


def exporting(w, project):
    """exportsTo pb, which accepts exports from default. The owner is then a member of pa and pb too, so
    jt, its policy and its Checks are declared into default by name."""
    ex.require(w)
    if project != ex.PB:
        raise AssertionError(f"the step is about an export to {ex.PB}, not to {project}")
    ex.projects(w, accepts=[DEFAULT])
    w.project = DEFAULT
    return {"exportsTo": {"project": ex.PB, "as": EXPORT_AS}}


def appending(w, name):
    """appendsTo ds-history, declared by the owner if the scenario has not."""
    ds.require(w)
    if name != ds.HISTORY:
        raise AssertionError(f"the step is about appends to {ds.HISTORY}, not to {name}")
    if name not in w.datasets:
        ds.declare(w, name, ds.INTERNAL)
    return {"appendsTo": name}


def registering_skill(w, name):
    """registers sk-br, jt's policy declaring the adoption entry with its Checks."""
    if name != SKILL:
        raise AssertionError(f"the step is about the Skill {SKILL}, not {name}")
    background(w)
    case_checks(w)
    w.policy_of(w.job_name)["adoption"] = [adoption_entry(state(w))]
    return {"registers": {"kind": "Skill", "name": SKILL}}


def act_tools_defined(w, model):
    """Each request `model` received: (its number, the act tools it defines, sorted)."""
    got = w.invocations(model)
    if not got:
        raise AssertionError(f"{model} received no request")
    return [(e.get("n"), sorted(t for t in ctx.definitions(e) if t in ACT_TOOLS)) for e in got]


def assert_act_tools(w, model, want):
    """Every request `model` received defines exactly the act tools `want` of the three."""
    got = act_tools_defined(w, model)
    bad = [f"request {n} defines {names or 'none of them'}" for n, names in got if names != sorted(want)]
    assert not bad, (f"of {', '.join(ACT_TOOLS)}, every request {model} received should define "
                     f"{' and '.join(want) or 'none'}: " + "; ".join(bad))


# --- fixes-12: the attempt an allowed registration starts is told the answer (BS-561, #236)


ATTEMPT_REPORT = "attempt"


def told(job, node):
    """BS-561's g1: reads GET /v1/attempt and reports what drome answered; registers its first input
    only when `answered` is not an object, since an attempt that holds an answer was started by it;
    reports drome's answer to that; hands over bytes of its own. A program cannot otherwise tell
    that the registration it asked for was made (ARCHITECTURE.md, "Questions, until area 4.2": a
    program finds the question and the answer in GET /v1/attempt, as `answered`)."""
    register = "; ".join([ex.answered("g", register_request("1")), ex.report("register", job, node, "g")])
    return "; ".join([
        ex.inputs_read(),
        "set -- $ds",
        ex.answered("t", f"{programs.UNIT} GET /v1/attempt"),
        ex.report(ATTEMPT_REPORT, job, node, "t"),
        f"if printf '%s' \"$tb\" | grep -q '\"answered\" *: *{{'; then :; else {register}; fi",
        programs.emit_unique(node),
    ])


def told_doc(w):
    """j1: g1 running told(), reading the first candidate's producer."""
    s = state(w)
    producers = [(PRODUCERS[0], producer(w, s["candidates"][0]["text"]))]
    spec = ex.program(w, told(JOB, REGISTERER), [REPORTER], touches="effect",
                      registers={"kind": "Skill", "name": SKILL})
    return ex.job_doc(w, JOB, DEFAULT, [(REGISTERER, spec)] + producers,
                      {REGISTERER: [{"from": p} for p, _ in producers]}, policy=POLICY)


def registers_told(w):
    """j1 run with g1 deciding by itself, the owner allowing its registration, until g1 has ended."""
    s = state(w)
    if len(s["candidates"]) != 1 or not s["allow"]:
        raise AssertionError("BS-561 registers one candidate, which the owner allows")
    script_model(w)
    s["submitted_at"] = time.time()
    s["outcome"] = run(w, told_doc(w), ended(w, JOB, REGISTERER), f"the end of {REGISTERER}")
    return s["outcome"]


def attempt_reads(w, name=JOB):
    """What each attempt of g1 read from GET /v1/attempt, in order: [{"status", "body", "text"}]."""
    return [ex.answer_of(r) for r in ex.reported(w, ATTEMPT_REPORT, name)]


def registration_questions(lg, node=REGISTERER, api=None):
    """The question records of `node`'s registrations, each body with its written text merged in
    when `api` is given: drome keeps a question's `needed` and `why` apart, as `text` (OQ-22)."""
    found = [r for r in lg.kind("question")
             if r["body"].get("node") in (node, None) and is_registration(r["body"])]
    if api is None:
        return [r["body"] for r in found]
    return [dict(r["body"], **written(api, r)) for r in found]


def names_question(text, q):
    """Whether `text`, what `answered` gives as the question, names the registration's question `q`:
    its id, or what it says is needed."""
    text = str(text or "")
    needed = str(q.get("needed") or "")
    return bool(text) and (str(q.get("question") or "\0") in text or (needed and needed in text))


def answered_problems(read, q, answer):
    """What keeps one attempt's read of GET /v1/attempt from holding the registration's question `q`
    and `answer` as `answered`: [] when it does."""
    body = read.get("body")
    if not isinstance(body, dict):
        return [f"GET /v1/attempt answered {read.get('status')} {read.get('text', '')[:300]!r}, not JSON"]
    got = body.get("answered")
    if not isinstance(got, dict):
        return [f"its answered is {got!r}, not the question and the answer"]
    problems = []
    if got.get("answer") != answer:
        problems.append(f"its answered gives the answer {got.get('answer')!r}, not {answer!r}")
    if not names_question(got.get("question"), q):
        problems.append(f"its answered gives the question {got.get('question')!r}, which names neither "
                        f"{q.get('question')!r} nor what it needs, {q.get('needed')!r}")
    return problems
