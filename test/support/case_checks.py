# SPDX-License-Identifier: Apache-2.0
"""Area 7.9's support: Checks that judge many cases (BEHAVIOUR-SPECS.md, 7.9; ARCHITECTURE.md, "drome's API,
from area 7.9").

- **A step that needs this area fails as not implemented** until drome's build lists 7.9: each Given, and
  each When that sets nothing up before it, before anything is set up.
- **`cases-3`** is a Dataset of `default` holding three JSON items, `{"case": k, "question": "case k
  <nonce>"}`, numbered 1 to 3, labelled internal, evaluation-only and trusted, or private to `p-4711`,
  evaluation-only and trusted where a step says so. `ds-public` is public and trusted.
- **A Check's program** is a shell command in the test image (World.check_manifest), declaring `cases`
  and the `judge` its step gives. "Passes item 1, fails item 2 …" writes those lines to
  `/run/drome/results.jsonl`, `{"case", "result", "why"}`, the item numbers fixed, as the Dataset holds
  them; "writes three answers to answers.jsonl" writes `{"case": k, "answer": "answer k <nonce>"}`.
- **"<check> runs on an output"** is `j1`'s one node, a program handing over bytes of its own, whose
  output contract is that Check alone; the job runs until it ends or waits for a person.
- **A judge Model `tm`** is the scenario's test model, allowed for the cases' labels by the policy's
  placement unless a step says it allows no model; it answers each judge request by a route matching
  the case's question: `{"result": "pass", "why"}`, `{"result": "fail", "why"}`, or prose. A judge
  request is one tm received holding a case's question.
- **"A comparison"** is area 7.2's for a Model: `tm-reg` version 1, declared by the owner, names as its
  weights an artifact of the test's own; a job registers version 2 from the output of a producer
  node, the candidate's weights; the policy's adoption for `tm-reg` names the Checks the step gives,
  margin 1. Weights here are text: the cases a version passes as words `pass:<check>:<k>` (a Check
  without cases is case 1), and `answer:<k>:<text>` for what it answers. A Check reads them from
  `/run/drome/output`, a file, or the files under it, and writes each case's result, or answer.
- **BS-697**, `academia check --cases` as a Check's command, was withdrawn with academia's own
  behaviour in batch academia-pin (OQ-79, choice L).
"""
import json
import re

from support import programs
from support.records import Log

AREA = "7.9"
CASES = "cases-3"
PUBLIC_DS = "ds-public"
PRINCIPAL = "p-4711"
JUDGED_JOB = "j1"
NODE = "n1"
REG = "tm-reg"
REG_DATASET = "weights-tm-reg"
POLICY = "policy-j1"   # registrations.POLICY, the policy area 7.2's registering job names
WINDOW = 2048
FREE = {"inputPerMTok": 0, "outputPerMTok": 0}
INTERNAL_EVAL = {"confidentiality": {"level": "internal"}, "use": ["evaluation-only"], "integrity": "trusted"}
PRIVATE_EVAL = {"confidentiality": {"level": "private", "principal": PRINCIPAL}, "use": ["evaluation-only"],
                "integrity": "trusted"}
PUBLIC = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}
RESULTS, ANSWERS = "/run/drome/results.jsonl", "/run/drome/answers.jsonl"


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which a Check "
                             "judges many cases in one unit, by its program, a judge Model or a person")


def state(w):
    return w.proj.setdefault("case checks", {})


# --- the Datasets


def declare(w, name, labels):
    w.api  # noqa: B018
    w.datasets[name] = labels
    w.apply([w.dataset_manifest(name)])


def cases(w, labels=INTERNAL_EVAL, n=3, name=CASES):
    """`name`, declared with `labels`, holding n cases; {k: {"digest", "question"}}."""
    s = state(w)
    if name in s.get("datasets", {}):
        return s["datasets"][name]
    declare(w, name, labels)
    got = {}
    for k in range(1, n + 1):
        question = f"case {k} {programs.nonce()}"
        answer = w.api.import_artifact(name, json.dumps({"case": k, "question": question}).encode())
        got[k] = {"digest": (answer or {}).get("digest"), "question": question}
    s.setdefault("datasets", {})[name] = got
    return got


def public_dataset(w):
    if PUBLIC_DS not in w.datasets:
        declare(w, PUBLIC_DS, PUBLIC)
        w.api.import_artifact(PUBLIC_DS, json.dumps(f"public {programs.nonce()}").encode())


# --- the Checks' programs


def line(obj):
    return json.dumps(obj, separators=(", ", ": "))


def write_lines(path, objs):
    if not objs:
        return f": > {path}"
    return "printf '%s\\n' " + " ".join(programs.q(line(o)) for o in objs) + f" > {path}"


def results_script(results):
    """Writes `results`, [(case, result)], to results.jsonl and exits 0."""
    return write_lines(RESULTS, [{"case": k, "result": r, "why": f"{r} for case {k}"} for k, r in results]) + "; exit 0"


def answers(n, nonce=None):
    nonce = nonce or programs.nonce()
    return [{"case": k, "answer": f"answer {k} {nonce}"} for k in range(1, n + 1)]


def answers_script(n, with_results=False):
    parts = [write_lines(ANSWERS, answers(n))]
    if with_results:
        parts.append(write_lines(RESULTS, [{"case": k, "result": "pass", "why": "the program's"}
                                           for k in range(1, n + 1)]))
    return "; ".join(parts) + "; exit 0"


def weights_reader():
    """Shell that puts what the version's weights hold in $wt: /run/drome/output, or its files."""
    return ('wt=$(cat /run/drome/output 2>/dev/null || cat /run/drome/output/* 2>/dev/null); '
            'wt=" $wt "')


def judged_results_script(check, n):
    """For a comparison: each case k passes when the weights hold `pass:<check>:<k>`, else fails."""
    parts = [weights_reader(), f": > {RESULTS}"]
    for k in range(1, n + 1):
        word = f"pass:{check}:{k}"
        parts.append(f'case "$wt" in *" {word} "*) r=pass;; *) r=fail;; esac; '
                     f"printf '{{\"case\": {k}, \"result\": \"%s\", \"why\": \"%s\"}}\\n' \"$r\" "
                     f"{programs.q(word)} >> {RESULTS}")
    return "; ".join(parts) + "; exit 0"


def single_case_script(check):
    """A Check without cases: passes when the weights hold `pass:<check>:1`."""
    return f'{weights_reader()}; case "$wt" in *" pass:{check}:1 "*) exit 0;; *) exit 1;; esac'


def judged_answers_script(n):
    """For a person judging a comparison: each case's answer is the weights' `answer:<k>:<text>`."""
    parts = [weights_reader(), f": > {ANSWERS}"]
    for k in range(1, n + 1):
        parts.append(f'a=${{wt#* answer:{k}:}}; a=${{a%% *}}; '
                     f"printf '{{\"case\": {k}, \"answer\": \"%s\"}}\\n' \"$a\" >> {ANSWERS}")
    return "; ".join(parts) + "; exit 0"


def register_check(w, name, script, spec):
    """The Check `name`, its program `script`, declaring `spec` beside: what drome answered."""
    w.checks[name] = script
    w.check_specs[name] = dict(spec)
    manifest = w.check_manifest(name)
    got = w.submit([manifest])[0]
    state(w).setdefault("checks", {})[name] = {"answer": got, "spec": dict(spec)}
    return got


def registered(w, name, script, spec):
    got = register_check(w, name, script, spec)
    if got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the Check {name} {got.get('outcome')!r}: {got.get('reasons')!r}")
    return got


# --- a Check on an output


def on_output(w, check, script_set=False):
    """j1's one node hands over bytes of its own under a contract of `check` alone; or, where the
    step has given it a script (BS-697 relays the weights), what that script hands over."""
    w.job_name = w.job_name or JUDGED_JOB
    w.node_name = w.node_name or NODE
    if script_set:
        spec = w.node_spec(w.node_name)   # w.program() would set its script anew
    else:
        spec = w.program(w.node_name)
        spec["program"]["script"] = programs.emit_unique(w.node_name)
    spec["output"] = {"strength": "executable", "checks": [check]}
    w.emitted.pop(w.node_name, None)


def run_on_output(w, check, script_set=False):
    on_output(w, check, script_set)
    w.ensure_applied()

    def done():
        info = w.node_info(w.node_name)
        return (check_records(w, check) and info.get("state") not in ("running", "admitted")) or \
            info.get("state") in ("blocked", "failed", "published", "succeeded") or None
    try:
        w.wait_for(f"{check} judging the output of {w.node_name}", done, 120.0)
    except AssertionError:
        pass
    w.settle()


def check_records(w, check, log=None):
    log = log or w.log()
    return [r["body"] for r in log.kind("check") if str(r["body"].get("check", "")).split("@")[0] == check]


def case_of(body):
    c = body.get("case")
    if isinstance(c, dict):
        c = c.get("item", c.get("case"))
    try:
        return int(c)
    except (TypeError, ValueError):
        return c


def told(x):
    return json.dumps(x, ensure_ascii=False, default=str)[:800]


# --- the judge Model's routes


def judge_routes(w, model, by_case):
    """`model` answers the judge request of case k with by_case[k]: "pass", "fail" or "prose"."""
    qs = state(w)["datasets"][CASES]
    routes = []
    for k, what in by_case.items():
        if what == "prose":
            text = "The answer reads well enough, and I have nothing more to say about it."
        else:
            text = json.dumps({"result": what, "why": f"{what} for case {k}"})
        routes.append({"match": qs[k]["question"], "steps": [], "final": text})
    w.model_setup.append((model, "script", {"steps": [], "final": "done", "routes": routes}))
    if w.job_id:
        w.doubles[model].control("script", {"steps": [], "final": "done", "routes": routes})


def judge_requests(w, model):
    qs = state(w)["datasets"][CASES]
    got = w.doubles[model].received()
    return {k: [e for e in got if q["question"] in json.dumps(e.get("body"))] for k, q in qs.items()}


# --- the comparison (BS-693, BS-695's third row, BS-696)


def weights_text(passes=(), answer_tag=None, n=3):
    words = [f"pass:{c}:{k}" for c, k in passes]
    if answer_tag:
        words += [f"answer:{k}:{answer_tag}-{k}" for k in range(1, n + 1)]
    return " " + " ".join(words + [f"nonce:{programs.nonce()}"]) + " "


def current_version(w, text):
    """tm-reg version 1, its weights `text`, imported into a Dataset of the test's own."""
    if REG_DATASET not in w.datasets:
        declare(w, REG_DATASET, PUBLIC)
    got = w.api.import_artifact(REG_DATASET, text.encode())
    d = got["digest"]
    w.apply([{"apiVersion": "drome/v0", "kind": "Model", "metadata": {"name": REG, "version": 1},
              "spec": {"weights": d, "contextWindow": WINDOW, "price": dict(FREE)}}])
    state(w)["current"] = {"digest": d, "text": text}


def adoption_policy(w, model, checks, approvers=None):
    """j1's policy: the owner its approver, and the adoption for `model` naming `checks`, margin 1."""
    spec = {"approvers": approvers or [w.me()],
            "adoption": [{"kind": "Model", "name": model, "cases": [{"check": c} for c in checks], "margin": 1}]}
    w.ensure_channel()
    if w.channel:
        spec["notify"] = w.channel
    s = state(w)
    s["policy_version"] = s.get("policy_version", 0) + 1
    w.apply([{"apiVersion": "drome/v0", "kind": "Policy",
              "metadata": {"name": POLICY, "version": s["policy_version"]}, "spec": spec}])


def registering_job(w, model, candidate_text, name="j-reg"):
    """Area 7.2's registering job (support/registrations.py): `p1` hands over the candidate's weights,
    and `g1`, an effect node declaring that it registers `model`, registers them at once, with a context
    window and a price, as a Model's version must have."""
    from support import exports as ex
    from support import registrations as rg
    w.ensure_reporter()   # g1 reports through probe-reads, which area 7.9 has no Background to register
    producer = ex.program(w, f"{programs.UNIT} POST /v1/output {programs.q(json.dumps(candidate_text))} "
                             "| head -1; exit 0", output={"strength": "executable", "checks": ["drome/nonempty"]})
    extra = {"contextWindow": WINDOW, "price": dict(FREE)}
    return rg.registering_doc(w, name, "g1", {"kind": "Model", "name": model}, [("p1", producer)], extra,
                              ask=False)


def submit_registering(w, doc):
    got = w.submit([doc])[0]
    state(w)["registering"] = got
    return got


def job_log(w, job):
    return Log(w.api.view(job=job, show="log")["records"])


def job_state(w, job):
    return w.api.view(job=job, show="state") or {}


def open_questions(w, job):
    out = []
    for name, info in (job_state(w, job).get("nodes") or {}).items():
        for q in (info or {}).get("questions") or []:
            if q.get("open"):
                out.append(dict(q, node=name))
    return out


def question_records(lg):
    return [r["body"] for r in lg.kind("question")]


def wait_comparison(w, job, timeout=180.0):
    """Until the registering job has a comparison record and a question, or its registration is
    closed refused (a candidate that did not beat the current version is refused with no question,
    and the job's program may run on), or the job has ended."""
    from support import registrations as rg

    def found():
        lg = job_log(w, job)
        comp = lg.kind("comparison")
        if comp and any(r["body"].get("outcome") == "refused" for r in rg.register_records(lg)[1]):
            return True
        if comp and (open_questions(w, job) or lg.kind("failed") or lg.kind("discharged") or lg.kind("register")):
            return True
        return lg.kind("failed") or lg.kind("abandoned") or lg.kind("discharged") or None
    try:
        w.wait_for(f"the comparison of {job}", found, timeout)
    except AssertionError:
        pass


def cases_listed(body):
    """The entries naming a case, with two results, anywhere in a question's or a comparison's body."""
    found = []

    def walk(v):
        if isinstance(v, dict):
            results = [x for x in v.values() if x in ("pass", "fail", "undecided", "error")]
            nested = [x for x in v.values() if isinstance(x, dict) and x.get("result")]
            if ("case" in v or "check" in v) and len(results) + len(nested) >= 2:
                found.append(v)
                return
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(body)
    return found


def answers_in(w, body):
    """The texts of every answer a question's names point to by digest, and any answer text it holds."""
    text = json.dumps(body)
    out = []
    for d in set(re.findall(r"[0-9a-f]{64}", text)):
        try:
            out.append(bytes(w.api.artifact(d)).decode("utf-8", "replace"))
        except Exception:  # noqa: BLE001 - a digest that is no artifact the owner reads
            continue
    return "\n".join(out) + "\n" + text


JUDGE = "tm"   # the judge Model of a later area's Check, which passes every answer (support/check_calls.py)
CHECK_ACADEMIA = "chk-academia"   # the Check check_gpu reads when no step named one


def model_of_default(w, name):
    """`name` declared again into `default`, beside the harness's own in `shared`: a registering job
    of `default` registers a Model of its own project, where one of `shared` is refused
    `shared-read-only` (ARCHITECTURE.md, "drome's API, from area 6.1")."""
    if name not in w.doubles:
        w.register_model(name)
    manifest = w.model_manifest(name)
    w.model_versions[name] -= 1   # the version counted is shared's; default's is its first
    manifest["metadata"].update(project="default", version=1)
    w.apply([manifest])
    state(w)["default_model"] = name
