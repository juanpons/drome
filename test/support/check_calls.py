# SPDX-License-Identifier: Apache-2.0
"""Area 12.1's support: a Check that calls a Tool (BEHAVIOUR-SPECS.md, 12.1; FUNCTIONAL-SPECS.md, FS-947
to FS-952; specs/TOOLS.md, T-17). It builds on area 7.9's (support/case_checks.py), whose cases, judge
Model and comparison these scenarios name, and on section 11's (support/plugins.py, installs.py).

- **A step that needs this area fails as not implemented** until drome's build lists area 12.1: each
  Given that sets something up and each When, before anything is sent (`require`).
- **`judge-tool`** is the test tool server (doubles/toolserver.py) under that name, listing
  `verdict`, `other`, `slow` and `flaky`, and bringing a template that names it `judge-tool` with
  those four calls, each of class `reads`, and no skill. "Is installed" is the owner's installation
  of it from its endpoint (area 11.3) with no project, so that it is `default`'s, with a `source`
  that is public and trusted; "outside and not approved for the project" installs it with
  `outside`, and no approval follows. A call answers the verdict its Given scripts (control
  `verdict`), and the server records every request; what it holds of an artifact it was sent is
  read back (control `content`).
- **Who is who.** `member-1` and `member-2` are the Unix users `person-1` and `person-2` of the test
  machine, both in the group drome (support/answerers.py), members of `default` who may declare Jobs
  and Models. `member-1`'s entry lists every tool the scenario registers, `judge-tool` among them;
  `member-2`'s lists the tools registered before `judge-tool` was installed, and not it. Every job a
  scenario of this area has judged is declared by `member-1` (World.declarer) unless its step names
  another; a Check, a Dataset, a Policy and a Model's version are the owner's.
- **The Checks**, each a pure function of what it names, so that the self-test holds every shape
  against SCHEMA.yaml (support/test_check_calls.py). `c-call` names `judge-tool.verdict` with
  `output: weights` and `cases: cases`, and declares `cases: cases-3`, area 7.9's Dataset;
  `c-call-1` is the same with no cases; `c-call-model` is `c-call` with the judge Model `tm`,
  scripted to pass every answer; `c-call-prog` is `c-call` with a judge program in the test image
  (JUDGE_PROGRAM). A Check a step names is registered by the first step that needs it. The Checks
  that only an apply is about are called `c-applied`.
- **"`<check>` judges a test output"** is area 7.9's "runs on an output": `j1`'s one node, `n1`, a
  program handing over bytes of its own, whose output contract is that Check alone, the job declared
  by `member-1`; it runs until the Check has its records and the node has ended. "That output" is
  what the node's last `emitted` record names.
- **"A job whose contract names `c-call` is declared by `<member>`"** is that job, declared by that
  member, drome's answer kept whatever it is. "Its output private": `n1` first calls
  `probe-private`, a reads Tool whose results are private to `p-4711`, so that what it hands over is
  (FS-156), and the job's policy lists every tool but `judge-tool` for private content.
- **What `verdict` answers.** "Three results" are pass for cases 1 to 3; "the results pass, fail and
  undecided" those, for cases 1 to 3; "results for cases 1 and 2 alone" pass for each; "three
  answers" `{"answers": [{"case": k, "answer": "answer k <nonce>"}]}`, "the first holding M-A" with
  the scenario's marker in the first; "the result pass" `{"result": "pass", "why"}`; "the text ok" a
  result whose content is that text, with no structured content; "an error of class capability" a
  result with `isError` and that `drome/class`.
- **The judge program** reads `/run/drome/answers.jsonl` line by line, passes an answer that holds
  the marker and fails any other, writing each case's result to `/run/drome/results.jsonl`; it
  counts the answers it read and the lines of `drome-input list`, the cases, and says both on its
  standard error, "drome-test read <a> answers and <c> cases", which drome keeps (area 1.16).
- **A Check's result** is its `check` records in the job's log (area 7.9's records). A class, a code
  or a limit a result names is looked for in a record, its written text and its detail
  (support/check_gpu.py, reason_text), since no area says in which field it is.
- **BS-941's row judged by `tm`** installs `judge-tool` with a `source` private to `p-4711`, so that
  the Tool's labels are told from the cases', internal, and the output's, public. "Each request
  holding … `judge-tool`'s labels" is read where a request's labels can be read at this writing:
  the `labels` of the request's `intent` record where it has any, else `labels()` of the artifact its
  `arguments` name. No area says where a judge request's labels are recorded: reported in the PR.
- **"Written in the project's log as `c-call`'s"** is read from `calls(made=True)`, the listing of
  the calls made in the project outside any node's attempt (area 11.5): an entry whose `call` is
  `judge-tool.verdict` and that names the Check. No area says how the project's log of FS-951 is
  read: reported in the PR.
- **BS-945, on the test clock.** `slow` is kept as a task the test holds (control `task`, `hold`),
  so that it "completes after 700 s" when the test ends it, once the clock has been moved 700
  seconds. The Check's limit is its `maxRunSeconds`, else 600 s. Where the limit is past the 700
  s, the clock is moved 700 s at once and the task ended. Where it is not, the clock is moved to
  CANCEL_MARGIN seconds before the limit, the server's `tasks/cancel` counted after CANCEL_QUIET
  seconds, then moved the rest, and the `tasks/cancel` waited for. drome's clock is real time plus
  every move (ARCHITECTURE.md, "The clock"), so the margin is larger than the real time the watch
  and the steps before it take: one second before the limit, drome would rightly cancel during
  the watch. `flaky` answers an error of class
  `transient` at once; after the Check's result the clock is moved BACKOFF seconds, past any
  backoff a retry would wait (FS-99), before the calls it received are counted.
"""
import base64
import copy
import json
import time

from support import case_checks as cc
from support import check_gpu as cg
from support import clock
from support import outside as oa
from support import plugins as pl
from support import programs
from support.world import TRUSTED_SOURCE

AREA = "12.1"
TOOL = "judge-tool"
CALLS = ("verdict", "other", "slow", "flaky")
VERDICT = f"{TOOL}.verdict"
OUTPUT_ARG, CASES_ARG = "weights", "cases"
C_CALL, C_CALL_1, C_CALL_MODEL, C_CALL_PROG = "c-call", "c-call-1", "c-call-model", "c-call-prog"
APPLIED, TIMED = "c-applied", "c-timed"
MEMBER_1, MEMBER_2 = oa.MEMBER, oa.MEMBER_2
JUDGE = cc.JUDGE
MARKER = "M-A"
PRINCIPAL = cc.PRINCIPAL
PRIVATE_SOURCE = {"confidentiality": {"level": "private", "principal": PRINCIPAL}, "use": [],
                  "integrity": "trusted"}
DEFAULT_LIMIT = 600     # FS-737's seconds, a judging call's limit when its Check declares none
CANCEL_QUIET = 4.0      # how long no tasks/cancel must come, CANCEL_MARGIN seconds before the limit
CANCEL_MARGIN = 60      # seconds of the test clock left before the limit while that is watched
CANCEL_WAIT = 60.0      # how long a tasks/cancel is waited for once the limit has passed
RESULT_WAIT = 120.0     # how long a Check's result is waited for
CALL_WAIT = 120.0       # how long the judging call is waited for once the job is admitted
BACKOFF = 3600          # seconds past any backoff a call made again would wait
READ = "drome-test read"


def state(w):
    return w.proj.setdefault("check calls", {})


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which a "
                             "Check names a call of a Tool in place of a program")


def call_of(reference):
    """`verdict` of `judge-tool.verdict`, or of `verdict`."""
    tool, _, name = reference.rpartition(".")
    if tool not in ("", TOOL) or name not in CALLS:
        raise AssertionError(f"{TOOL}'s calls are {', '.join(CALLS)}, not {reference!r}")
    return name


# --- the Checks, each a pure function of what it names


def call_part(reference=VERDICT, cases=False, arguments=None, max_run=None):
    """A Check's `call`: the call it names, the argument that takes the judged output and, with
    `cases`, the one that takes the cases; with what else it is given."""
    c = {"tool": reference, "output": OUTPUT_ARG}
    if cases:
        c["cases"] = CASES_ARG
    if arguments is not None:
        c["arguments"] = copy.deepcopy(arguments)
    if max_run is not None:
        c["maxRunSeconds"] = int(max_run)
    return c


def program_part(image, script):
    """A program in an image: a Check's `runs`, or its judge program."""
    return {"image": image, "command": ["/bin/sh", "-c", script]}


def check_spec(reference=VERDICT, cases=None, judge=None, resources=None, runs=None, **call):
    """A Check's spec: its `call` of `reference`, unless that is None; the Dataset of its cases; and
    whatever else it is given."""
    spec = {}
    if reference is not None:
        spec["call"] = call_part(reference, cases is not None, **call)
    if runs is not None:
        spec["runs"] = copy.deepcopy(runs)
    if cases is not None:
        spec["cases"] = cases
    if judge is not None:
        spec["judge"] = copy.deepcopy(judge)
    if resources is not None:
        spec["resources"] = copy.deepcopy(resources)
    return spec


def judge_program(marker):
    """The judge program's script (the docstring's "The judge program")."""
    return ("a=/run/drome/answers.jsonl; r=/run/drome/results.jsonl; : > $r; na=0; "
            'while IFS= read -r line || [ -n "$line" ]; do '
            '[ -n "$line" ] || continue; na=$((na + 1)); '
            "k=$(printf '%s' \"$line\" | grep -o '\"case\" *: *[0-9]*' | grep -o '[0-9]*$'); "
            f"case \"$line\" in *'{marker}'*) res=pass;; *) res=fail;; esac; "
            "printf '{\"case\": %s, \"result\": \"%s\", \"why\": \"judged by the program\"}\\n' "
            '"$k" "$res" >> $r; '
            "done < $a; "
            "nc=$(drome-input list | grep -c .); "
            f'echo "{READ} $na answers and $nc cases" >&2; exit 0')


def named_spec(name, image="image", marker=MARKER):
    """The spec of one of the area's four Checks; `image` and `marker` are `c-call-prog`'s."""
    if name == C_CALL:
        return check_spec(cases=cc.CASES)
    if name == C_CALL_1:
        return check_spec()
    if name == C_CALL_MODEL:
        return check_spec(cases=cc.CASES, judge={"model": JUDGE})
    if name == C_CALL_PROG:
        return check_spec(cases=cc.CASES, judge={"program": program_part(image, judge_program(marker))})
    raise AssertionError(f"the area's Checks are {C_CALL}, {C_CALL_1}, {C_CALL_MODEL} and {C_CALL_PROG}, "
                         f"not {name!r}")


RUNS = program_part("image", "exit 0")

# What BS-938's and BS-943's rows apply: (the spec, whether SCHEMA.yaml allows it). Those it allows
# are for drome to register, or to refuse by what only drome knows: the calls a Tool lists, and
# which argument is drome's.
ROWS = {
    f'whose call names "{VERDICT}"': (check_spec(), True),
    f'whose call names "{TOOL}.missing"': (check_spec(f"{TOOL}.missing"), True),
    f'declaring runs and a call naming "{VERDICT}"': (check_spec(runs=RUNS), False),
    "declaring neither runs nor call": (check_spec(None), False),
    f'whose call\'s arguments hold its output argument "{OUTPUT_ARG}"':
        (check_spec(arguments={OUTPUT_ARG: "a value of the Check's own"}), True),
    "declaring runs and a judge program": (check_spec(None, runs=RUNS, judge={"program": RUNS}), False),
    f'whose call names "{VERDICT}", with resources': (check_spec(resources={"cpus": 1}), False),
}


def timed_spec(reference, max_run=None):
    """BS-945's Check: a call of `reference` with no cases, declaring `maxRunSeconds` or none."""
    return check_spec(reference, max_run=max_run)


def manifest(name, version, spec):
    return {"apiVersion": "drome/v0", "kind": "Check", "metadata": {"name": name, "version": version},
            "spec": copy.deepcopy(spec)}


def with_image(w, spec):
    """`spec` with the test image in place of the name the pure functions give a program's."""
    spec = copy.deepcopy(spec)
    for part in (spec.get("runs"), (spec.get("judge") or {}).get("program")):
        if isinstance(part, dict) and part.get("image") == "image":
            part["image"] = w.program_image()
    return spec


def apply_check(w, name, spec):
    """The owner's apply of the Check `name` holding `spec`: drome's entry for it, whatever it is,
    kept where "the Check is registered" (area 7.9) and "it is refused" (area 1.13) read it; an apply
    drome refuses as a whole is kept as an entry `refused` whose reasons are the refusal."""
    from support import objects as ob
    from support import tool_defs as td
    from support.world import objects
    require(w)
    w.check_versions[name] = w.check_versions.get(name, 0) + 1
    doc = manifest(name, w.check_versions[name], with_image(w, spec))
    sent = w.qualify([copy.deepcopy(doc)])
    answer = ob.client_call(w, pl.OWNER, "apply", sent)
    if answer["refused"]:
        got = {"kind": "Check", "name": name, "outcome": "refused", "reasons": answer["answer"]}
    else:
        got = objects(answer["answer"], sent, expect=False)[0]
    td.state(w).update(answer=got, sent=doc)
    c = cc.state(w)
    c.setdefault("checks", {})[name] = {"answer": got, "spec": copy.deepcopy(doc["spec"])}
    c["applied"] = name
    if got.get("outcome") == "registered":
        w.applied.append(doc)
    return got


def registered(w, name, spec):
    got = apply_check(w, name, spec)
    if got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the Check {name} {got.get('outcome')!r}: {got.get('reasons')!r}")
    return got


def ensure_check(w, name):
    """One of the area's four Checks, registered once: its cases declared first, its judge Model
    registered and scripted to pass every answer."""
    require(w)
    s = state(w)
    if name in s.setdefault("registered", {}):
        return s["registered"][name]
    spec = named_spec(name, marker=w.marker(MARKER))
    if "cases" in spec:
        cc.cases(w)
    if (spec.get("judge") or {}).get("model"):
        if JUDGE not in w.models:
            w.register_model(JUDGE)
        verdict = json.dumps({"result": "pass", "why": "the judge of the tests passes every answer"})
        w.model_setup.append((JUDGE, "script", {"steps": [], "final": verdict}))
    s["registered"][name] = registered(w, name, spec)
    return s["registered"][name]


# --- judge-tool, and who may use it


def template():
    """The template `judge-tool` brings (TOOLS.md, T-15): its four calls, each of class `reads`."""
    return pl.template_text(TOOL, {c: {"class": "reads"} for c in CALLS})


def install_spec(source=None):
    """What an installation of `judge-tool` is given as its `spec`: its `source`."""
    return {"source": copy.deepcopy(source or TRUSTED_SOURCE)}


def member_entries(tools_before):
    """{member: (kinds, tools)}: `member-1` lists every tool, `member-2` those there were before
    `judge-tool`."""
    return {MEMBER_1: (["Job", "Model"], ["*"]),
            MEMBER_2: (["Job", "Model"], [t for t in tools_before if t != TOOL])}


def server(w):
    if TOOL not in w.doubles:
        raise AssertionError(f"the scenario installed no test tool {TOOL}")
    return w.doubles[TOOL]


def install(w, outside=False, source=None):
    """"The test tool `judge-tool` is installed": its server started, the two members declared, and
    the installation made by the owner, once for the scenario."""
    from support import installs as ins
    require(w)
    s = state(w)
    if "installed" in s:
        return s["installed"]
    w.ensure_reporter()   # the tool a program node reports through, before any member's entry lists it
    entries = member_entries(w.tool_names())
    w.members_with({oa.user_of(m): (kinds, tools, None) for m, (kinds, tools) in entries.items()})
    srv = pl.kit(w, TOOL, CALLS)
    pl.brings(w, TOOL, template=template(), skills={})
    s["source"] = copy.deepcopy(source or TRUSTED_SOURCE)
    s["installed"] = ins.installed(w, endpoint=srv.endpoint, name=TOOL, outside=outside,
                                   spec=install_spec(source))
    s["outside"] = outside
    w.declarer = oa.user_of(MEMBER_1)   # who declares every job judged, unless a step names another
    return s["installed"]


def answers(w, call, structured=None, text=None):
    """Every result of `call` holds exactly `structured`, or the text alone."""
    body = {"name": call_of(call)}
    if structured is not None:
        body["structured"] = structured
    if text is not None:
        body["text"] = text
    server(w).control("verdict", body)
    state(w)["scripted"] = {"call": call_of(call), "structured": copy.deepcopy(structured), "text": text}


def results(pairs):
    """`{"results": [...]}` of (case, result) pairs (TOOLS.md, T-17)."""
    return {"results": [{"case": k, "result": r, "why": f"{r} for case {k}"} for k, r in pairs]}


def three_answers(w, first_holds=None):
    """`{"answers": [...]}` for cases 1 to 3, kept as the scenario's; the first holding a marker."""
    got = cc.answers(3)
    if first_holds:
        got[0]["answer"] += f" {w.marker(first_holds)}"
    state(w)["answers"] = copy.deepcopy(got)
    return {"answers": got}


def errs(w, call, cls, text=None):
    """`call` answers an `isError` result of class `cls`."""
    text = text or f"{TOOL} cannot judge this: {programs.nonce()}"
    server(w).control("error", {"text": text, "class": cls, "name": call_of(call)})
    state(w)["error"] = {"call": call_of(call), "class": cls, "text": text}


def kept_as_task(w, call, result):
    """`call` is kept as a task the test holds, which completes with `result` when ended."""
    name = call_of(call)
    srv = server(w)
    srv.control("long", {"names": [name]})
    srv.control("task", {"hold": True, "pollIntervalMs": 250})
    answers(w, name, {"result": result, "why": f"{result}, once the task had run"})


def received(w, method="tools/call", call=None):
    """What `judge-tool` received of `method`, in order; a tools/call of `call` alone when given."""
    return pl.received(w, TOOL, method, call_of(call) if call else None)


def held(w, digest):
    """The bytes `judge-tool` holds of the artifact `digest`, as it was sent them, or None."""
    got = server(w).control("content", {"hex": digest}).get("base64")
    return None if got is None else base64.b64decode(got)


def named(arguments, arg):
    """(digest, bytes) of the artifact a call's argument `arg` names (TOOLS.md, T-11), or the
    problem that it names none."""
    value = (arguments or {}).get(arg) if isinstance(arguments, dict) else None
    if not (isinstance(value, dict) and str(value.get("artifact", "")).startswith("sha256:")):
        raise AssertionError(f"the argument {arg!r} is {json.dumps(value)[:300]}, which names no artifact: "
                             f"the call's arguments are {json.dumps(arguments)[:600]}")
    return value["artifact"][len("sha256:"):], value.get("bytes")


# --- the job judged


def private_output(w):
    """`n1` calls `probe-private` before it hands over, and the job's policy lists every tool but
    `judge-tool` for private content."""
    from support import erasure as er
    er.private_tool(w, PRINCIPAL)
    spec = w.node_spec(w.node_name)
    spec["program"]["script"] = er.calls_private(w.node_name)
    if er.PRIVATE_TOOL not in spec["tools"]:
        spec["tools"].append(er.PRIVATE_TOOL)
    w.policy_of(w.job_name)
    w.placement = {"level": "private", "remote": {TOOL}}


def declare(w, check, member=MEMBER_1, private=False):
    """`j1`, whose one node's output contract is `check` alone, declared by `member`: drome's answer
    for the job, kept whatever it is."""
    require(w)
    cc.on_output(w, check)
    if private:
        private_output(w)
    w.declarer = oa.user_of(member)
    api = w.api
    w.complete_nodes()
    w.script_model()
    if w.policy is not None:
        w.apply([w.policy_manifest()])
    got = w.submit([w.job_manifest()])[0]
    state(w)["declared"] = {"member": member, "check": check, "answer": got}
    cc.state(w)["check"] = check
    if got.get("job"):
        w.job_id = got["job"]
        w.on_admitted(api)
    return got


def declared(w):
    got = state(w).get("declared")
    if got is None:
        raise AssertionError("no job whose contract names a Check was declared before this step")
    return got


def judged(w, check):
    """Waits, once the job is admitted, until `check` has judged the output of `n1`."""
    if w.job_id:
        cc.run_on_output(w, check, script_set=True)


def judge(w, check, member=MEMBER_1, private=False):
    """"`check` judges a test output": the job declared, which drome must admit, and judged."""
    got = declare(w, check, member, private)
    if not got.get("job"):
        raise AssertionError(f"drome did not admit the job whose contract names {check}: "
                             f"{got.get('outcome')!r}, {got.get('reasons')!r}")
    judged(w, check)


def output_digest(w):
    """The digest of what `n1` handed over: its last `emitted` record's."""
    log = w.log()
    mine = {a.get("attempt") for a in log.attempts_of(w.node_name)}
    found = [r["body"].get("output") for r in log.kind("emitted") if r["body"].get("attempt") in mine]
    if not found:
        raise AssertionError(f"the job's log holds no emitted record of {w.node_name}: it handed over "
                             f"no output; its state is {w.node_info(w.node_name).get('state')!r}")
    return found[-1]


def records(w, check, log=None):
    """The `check` records of `check`, whole, in order."""
    log = log or w.log()
    return [r for r in log.kind("check") if str(r["body"].get("check", "")).split("@")[0] == check]


def result_problems(w, check, result, holds=()):
    """What keeps `check`'s result from being `result` alone, a record of it holding each of `holds`
    in its body, its written text or its detail."""
    recs = records(w, check)
    got = [r["body"].get("result") for r in recs]
    if not recs:
        return [f"the job's log holds no check record of {check}; the state of {w.node_name} is "
                f"{w.node_info(w.node_name).get('state')!r}"]
    problems = []
    if any(r != result for r in got):
        problems.append(f"its check records give the results {got}, not {result} alone")
    text = "\n".join(cg.reason_text(w, r) for r in recs)
    rest = text.replace(f'"result": "{result}"', "")
    problems += [f"no record of it names {h!r}" for h in holds if str(h) not in rest]
    if problems:
        problems.append(f"its records say {text[-800:]!r}")
    return problems


def check_units(w):
    """Every unit of the job that is a Check's: those drome lists, and containerd's containers
    labelled so."""
    from support import runtime
    listed = [(w.unit_id(u), u.get("state")) for u in w.units() if u.get("role") == "check"]
    held_ = runtime.containers(**{"drome.job": w.job_id, "drome.role": "check"})
    return listed + [(c, "in containerd") for c in held_ if c not in {u for u, _ in listed}]


def stream_text(w, name="stderr"):
    """The text of the Check's kept stream `name` (area 1.16): its stream records' digests."""
    found = [r["body"] for r in w.log().kind("stream") if r["body"].get("check") and r["body"].get("name") == name]
    if not found:
        raise AssertionError(f"the job's log holds no stream record of a Check's {name}: no judge program "
                             "ran in a unit of the Check's")
    return "\n".join(bytes(w.api.artifact(b["digest"])).decode("utf-8", "replace") for b in found)


def read_counts(text):
    """(answers, cases) the judge program said it read, or None."""
    import re
    m = re.search(rf"{READ} (\d+) answers and (\d+) cases", text)
    return (int(m.group(1)), int(m.group(2))) if m else None


# --- the labels a judge request holds, and the project's log


def confidentiality(labels):
    """(level, principals) of labels, a principal read as a list."""
    conf = (labels or {}).get("confidentiality") or {}
    p = conf.get("principal")
    return conf.get("level"), ([p] if isinstance(p, str) else list(p or []))


def carries(labels, source):
    """Whether `labels` are at least `source`'s: its confidentiality with its principal, each of its
    use restrictions, and `untrusted` where it is."""
    if not isinstance(labels, dict):
        return False
    level, principals = confidentiality(labels)
    want, want_p = confidentiality(source)
    if level != want or not set(want_p) <= set(principals):
        return False
    if not set(source.get("use") or []) <= set(labels.get("use") or []):
        return False
    return source.get("integrity") != "untrusted" or labels.get("integrity") == "untrusted"


def judge_intents(w, model, check):
    """The intent records of the requests drome made of `model` for `check`: the model's requests
    that no attempt of the node made."""
    log = w.log()
    mine = {a.get("attempt") for a in log.attempts_of(w.node_name)}
    found = [r["body"] for r in log.intents(None, model, "model")]
    named_ = [b for b in found if check in json.dumps(b)]
    return named_ or [b for b in found if b.get("attempt") not in mine]


def request_labels(w, intent):
    """The labels a judge request holds, as the docstring says they are read."""
    if isinstance(intent.get("labels"), dict) and intent["labels"]:
        return intent["labels"]
    d = intent.get("arguments")
    if isinstance(d, str) and len(d) == 64:
        try:
            return w.api.labels(d)
        except Exception:  # noqa: BLE001 - a digest drome holds no labels for
            return None
    return None


def made_calls(w):
    """The entries of `calls(made=True)`, as the owner reads the project's."""
    from support import objects as ob
    got = ob.client_call(w, pl.OWNER, "calls", made=True)
    answer = got["answer"]
    if got["refused"] or not isinstance(answer, dict) or not isinstance(answer.get("calls"), list):
        raise AssertionError(f"calls(made=True) answered {json.dumps(answer, ensure_ascii=False)[:600]}")
    return answer["calls"]


def logged_as(entries, check, reference):
    """Those of `entries` that are a call of `reference` naming `check`."""
    def is_call(e):
        return e.get("call") == reference or f'{e.get("tool")}.{e.get("call")}' == reference
    return [e for e in entries if isinstance(e, dict) and is_call(e)
            and check in json.dumps({k: v for k, v in e.items() if k not in ("call", "tool")})]


# --- BS-945, on the test clock


def timed(w, reference, max_run=None):
    """The Check `c-timed` naming `reference` judges a test output, on the test clock (the
    docstring's "BS-945")."""
    require(w)
    name = call_of(reference)
    s = state(w)
    registered(w, TIMED, timed_spec(reference, max_run))
    got = declare(w, TIMED)
    if not got.get("job"):
        raise AssertionError(f"drome did not admit the job whose contract names {TIMED}: "
                             f"{got.get('outcome')!r}, {got.get('reasons')!r}")
    limit = int(max_run or DEFAULT_LIMIT)
    t = s["timed"] = {"call": name, "limit": limit, "before": None, "after": None, "moved": 0}
    try:
        w.wait_for(f"{TOOL} receiving the call of {name}", lambda: received(w, call=name), CALL_WAIT)
    except AssertionError:
        w.settle()
        return   # the Then says what there is instead
    after = s.get("completes after")
    if after is None:
        # No task: the call was answered. Once the Check has its result, any backoff is passed.
        wait_result(w)
        clock.advance(w, BACKOFF)
        t["moved"] = BACKOFF
        time.sleep(CANCEL_QUIET)
    elif limit > after:
        clock.advance(w, after)
        t["moved"] = after
        time.sleep(CANCEL_QUIET)
        t["before"] = len(received(w, "tasks/cancel"))
        server(w).control("end", {"status": "completed"})
    else:
        margin = min(CANCEL_MARGIN, limit // 2)
        clock.advance(w, limit - margin)
        time.sleep(CANCEL_QUIET)
        t["before"] = len(received(w, "tasks/cancel"))
        clock.advance(w, margin)
        t["moved"] = limit
        try:
            w.wait_for(f"a tasks/cancel once {limit} s had passed", lambda: received(w, "tasks/cancel"),
                       CANCEL_WAIT)
        except AssertionError:
            pass   # the Then says it
    wait_result(w)
    t["after"] = len(received(w, "tasks/cancel"))
    w.settle()


def wait_result(w):
    try:
        w.wait_for(f"the result of {TIMED}", lambda: records(w, TIMED), RESULT_WAIT)
    except AssertionError:
        pass   # the Then says what there is instead


def timing(w):
    got = state(w).get("timed")
    if got is None:
        raise AssertionError("no Check judged a test output on the test clock before this step")
    return got
