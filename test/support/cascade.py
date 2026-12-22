# SPDX-License-Identifier: Apache-2.0
"""The fuse as a cascade, as area 3.2's steps drive and read it (ARCHITECTURE.md, "drome's API,
from area 3.2").

The Background fans out "w1", an agent on tm, whose branches each hand over a candidate of their
own: a final answer holding a marker of its own (support/fanout.py routes each branch by its
attempt id). Its fuse "f1" declares the Check "chk-schema" and the judge "tj", another tm.

- **A Check decides by marker.** Its script greps the candidate, /run/drome/output, for the
  markers of the candidates it passes; any other it fails, printing why. So "passes 1 candidate
  and rejects 2" is a script passing the first branch's marker alone.
- **The judge ranks with drome_rank**, as drome's own tool (ARCHITECTURE.md, "The judge"), by
  the labels drome gave the survivors in the order presented, c1 first. A ranking that names a
  candidate by its digest, which drome gives only once the candidates are published, is scripted
  while tj holds its first request: tm chooses a response once the hold is let go.
- **What drome decided** is read from the log: each candidate's `publication` of "w1", with its
  branch; the checks' `check` records, with `candidate` and `fuse`; the `fused` record; the
  fuse's `publication`; and, from tj, the requests it received, each survivor a part that begins
  with its "drome: candidate" line: a user message of its own, or, from area 1.10 (FS-506), a
  part of the user message it is joined to.
"""
import re
import socket
import time

from support import fanout, programs
from support.records import Log, name_of

JUDGE = "tj"
CHECK = "chk-schema"
OUTPUT = "/run/drome/output"
RANK = "drome_rank"
# What the Background's Check declares of itself (SCHEMA.yaml, checkSpec): a measured rate, and
# the candidates it was validated for, which a fuse may not exceed (FS-195).
MEASURED = {"falsePositiveRate": 0.01}
CANDIDATE = "drome: candidate"
LABEL = re.compile(r"drome: candidate (\S+?),")
FROM = re.compile(r"from attempt (\S+?),")
DIGEST = re.compile(r"\b([0-9a-f]{64})\b")
CHECKED = re.compile(r"([A-Za-z0-9._/-]+)@(\d+) (pass|fail|undecided|error)")
EMIT_WAIT = 60.0  # how long a held branch waits for the fuse to emit before it is let go
PASS_ALL = 'echo "every candidate passes"; exit 0'


# --- what each branch hands over


def candidate_text(w, node, k):
    """The final answer of branch k: a text holding the branch's own marker."""
    return f"candidate of {node}, branch {k}: {w.marker(f'C-{node}-{k}')}"


def own_candidates(w, node):
    """Each branch's first attempt hands over its own candidate, after whatever steps a scenario
    gives it. A node a later Given makes a program hands over its own too, read from its branch
    (by_branch)."""
    f = fanout.fan(w, node)
    for k in range(1, f.width + 1):
        route = f.routes.setdefault(k, {"steps": []})
        route["final"] = candidate_text(w, node, k)
    w.tm_numbered = True
    w.before_apply.append(lambda: by_branch(w, node))
    return f


def by_branch(w, node):
    """For a node that is a program by the time the job is submitted: its script hands over, at
    every attempt, the candidate of the branch GET /v1/attempt names, so that each branch's output
    is its own and never changes from one round to the next (BS-298).

    Area 3.4 adds three things a scenario may ask of it, none of which changes the script of a
    scenario that asks for none: `w.cascade["branch acts"]`, a shell fragment a branch runs
    before it hands over — ending the attempt, or asking the test first (branch_asks); with
    `w.cascade["report attempt"]`, each attempt reports what GET /v1/attempt answered it, its
    first request to drome; with `w.cascade["report emitting"]`, each reports its branch just
    before it hands over."""
    spec = w.node_spec(node)
    if not spec.get("program"):
        return
    width = fanout.width_of(w, node)
    acts = w.cascade.get("branch acts") or {}
    cases = " ".join(f"{k}) {acts.get(k, '')}x={programs.q(candidate_text(w, node, k))};;"
                     for k in range(1, width + 1))
    first = (f"{programs.UNIT} call {programs.REPORTER} report=attempt node={programs.q(node)} "
             'attempt="$att" >/dev/null; ' if w.cascade.get("report attempt") else "")
    emitting = (f"{programs.UNIT} call {programs.REPORTER} report=emitting node={programs.q(node)} "
                'branch="$b" >/dev/null; ' if w.cascade.get("report emitting") else "")
    script = (f"att=$({programs.UNIT} GET /v1/attempt | tr -d '\\n'); "
              "b=$(printf '%s' \"$att\" | grep -o '\"branch\" *: *[0-9]*' | grep -o '[0-9]*$'); "
              f"{first}"
              f'case "$b" in {cases} *) x="no branch in $att";; esac; '
              f"{emitting}"
              f'{programs.UNIT} POST /v1/output "\\"$x\\"" | head -1; exit 0')
    parts = w.producers.setdefault(node, {})
    parts["emit"] = script
    spec["program"]["script"] = script
    w.emitted.pop(node, None)


def branch_acts(w, node, k, act):
    """Branch k of `node`, a program, runs the shell fragment `act` before it hands over."""
    width = fanout.width_of(w, node)
    if not 1 <= k <= width:
        raise AssertionError(f"{node} has no branch {k}")
    w.cascade.setdefault("branch acts", {})[k] = act


def branch_asks(w, node, k, cases, results, then):
    """Branch k of `node`, a program, asks the test before it hands over (programs.ask), and runs
    cases[word] for the word it is told: `results` at its branch's first attempts, in turn, then
    `then` at every later one. The test answers by the call's arguments, through REPORTER's
    answer control, so that nothing else REPORTER receives moves the count."""
    branch_acts(w, node, k, programs.ask(node, {"branch": k}, cases))
    match = {"report": "ask", "node": node, "branch": str(k)}
    w.ensure_reporter().control("answer", {"match": match,
                                           "results": [programs.ANSWER + r for r in results],
                                           "then": programs.ANSWER + then})


# --- the Checks


def passes(markers):
    """A Check passing the candidates holding any of `markers`, and failing every other."""
    tests = " || ".join(f"grep -qF {programs.q(m)} {OUTPUT}" for m in markers) or "false"
    return (f'if {tests}; then echo "the candidate is one the scenario passes"; exit 0; fi; '
            'echo "the candidate is not one the scenario passes"; exit 1')


def set_check(w, name, script, measured=True):
    """The Check `name` runs `script`; registered once every Given has run, as the job is
    submitted, so that the version the fuse is admitted with is the last one."""
    first = name not in w.checks
    w.checks[name] = script
    if measured:
        w.check_specs.setdefault(name, dict(MEASURED))
    if first:
        w.before_apply.insert(0, lambda: w.apply([w.check_manifest(name)]))


# --- the fuse


def fuse_of(w, fuse):
    spec = w.node_spec(fuse)
    if spec.get("graphRole") != "fuse":
        raise AssertionError(f"{fuse} is not a fuse")
    return spec["fuse"]


def fused_node(w, fuse):
    return fuse_of(w, fuse)["of"]


def candidates(w, node, log=None):
    """Every candidate `node` published, in order: {"artifact", "attempt", "branch", "seq"}."""
    log = log or w.log()
    return [dict(artifact=r["body"].get("artifact"), attempt=r["body"].get("attempt"),
                 branch=r["body"].get("branch"), seq=r.get("seq"))
            for r in log.kind("publication", node=node)]


def of_branch(w, node, k, log=None):
    """The digest of the candidate branch k of `node` published first."""
    found = [c["artifact"] for c in candidates(w, node, log) if c["branch"] == k]
    if not found:
        raise AssertionError(f"the job log holds no candidate of branch {k} of {node}: "
                             f"{candidates(w, node, log)}")
    return found[0]


def output(w, fuse, log=None):
    """The fuse's output: the artifact of its last publication, and that record."""
    log = log or w.log()
    pubs = log.kind("publication", node=fuse)
    if not pubs:
        raise AssertionError(f"the job log holds no publication of {fuse}: it emitted nothing")
    return pubs[-1]["body"].get("artifact"), pubs[-1]


def fused(w, fuse, log=None):
    """The fuse's `fused` records, in order."""
    log = log or w.log()
    mine = {a.get("attempt") for a in log.attempts_of(fuse)}
    return [r for r in log.kind("fused") if r["body"].get("attempt") in mine]


def checks_of(w, fuse, check, log=None):
    """The `check` records of `check` the fuse's attempts ran on candidates."""
    log = log or w.log()
    mine = {a.get("attempt") for a in log.attempts_of(fuse)}
    return [r for r in log.kind("check")
            if r["body"].get("fuse") in mine and name_of(r["body"].get("check")) == check]


def passed(w, fuse, check, log=None):
    """The candidates `check` passed, by digest."""
    return {r["body"].get("candidate") for r in checks_of(w, fuse, check, log)
            if r["body"].get("result") == "pass"}


# --- the judge


def rank_step(ranking):
    return {"call": {"name": RANK, "arguments": {"ranking": ranking}}}


def judge_ranks(w, ranking, final=None):
    """tj's answer to every request of the fuse: one drome_rank, then, for a synthesis, the
    final answer `final`, the fuse's new artifact."""
    w.model_scripts[JUDGE] = {"steps": [rank_step(ranking)],
                              "final": final or f"synthesis by {JUDGE} {programs.nonce()}"}


def judge_ranks_later(w, rank):
    """tj holds its first request; once it arrives, `rank(log)` gives the ranking, scripted
    before the request is let go. Run as the job runs, once the branches are let go."""
    w.model_setup.append((JUDGE, "hold", {"request": 1}))

    def act():
        double = w.doubles[JUDGE]
        w.wait_for(f"{JUDGE}'s first request", lambda: double.count() >= 1)
        spec = dict(w.model_scripts.get(JUDGE) or {})
        spec["steps"] = [rank_step(rank(w.log()))]
        spec.setdefault("final", w.final_answer())
        double.control("script", spec)
        double.control("release")
    w.during_run.append(act)


def text_of(message):
    c = (message or {}).get("content")
    if isinstance(c, list):
        return "".join(p.get("text", "") for p in c if isinstance(p, dict))
    return c if isinstance(c, str) else ""


CANDIDATE_LINE = re.compile(r"(?m)^" + re.escape(CANDIDATE))


def candidate_parts(text):
    """The candidates one user message holds: each from a line beginning "drome: candidate" to
    the next such line or the message's end, without the blank line that joins it to the next
    (ARCHITECTURE.md, "drome's API, from area 1.10"). A message of one candidate is one part."""
    starts = [m.start() for m in CANDIDATE_LINE.finditer(text)]
    return [text[s:e].rstrip("\n") for s, e in zip(starts, starts[1:] + [len(text)])]


def presented(entry):
    """The candidates of one request tj received, in the order presented, each a part beginning
    with its "drome: candidate" line, as {"label", "attempt", "digest", "checks", "text"}."""
    out = []
    for m in (entry.get("body") or {}).get("messages") or []:
        if m.get("role") != "user":
            continue
        for text in candidate_parts(text_of(m)):
            out.append(candidate_of(text))
    return out


def candidate_of(text):
    """One candidate's part: its line, then its content or its name."""
    head = text.split("\n", 1)[0]
    label, attempt, digest = LABEL.search(head), FROM.search(head), DIGEST.search(head)
    return {"label": label.group(1) if label else None,
            "attempt": attempt.group(1) if attempt else None,
            "digest": digest.group(1) if digest else None,
            "checks": CHECKED.findall(head.split("checks:", 1)[-1]),
            "text": text}


def requests(w, model=JUDGE):
    """The step requests `model` received, in order."""
    return [e for e in w.doubles[model].received() if not e.get("summary")]


def model_intents(w, fuse, log=None):
    """The intent records of the fuse's model requests, in order."""
    log = log or w.log()
    return [r["body"] for r in log.intents(node=fuse, target_kind="model")]


# --- models that cannot be reached, and branches let go on time


def dead_endpoint():
    """An endpoint no server listens on: a port the system chose, then closed."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return f"http://127.0.0.1:{port}/v1"


def on_time(w, node, fuse, seconds):
    """Branch k is let go `seconds[k-1]` seconds after every branch has started, but the last,
    which is held until the fuse emits, and let go only if it has not within EMIT_WAIT seconds:
    so that a check slower than the gap before it cannot make the last candidate arrive first,
    and a fuse that waits for it emits only after it (BS-126)."""
    f = fanout.fan(w, node)
    if len(seconds) != f.width:
        raise AssertionError(f"{node} has {f.width} branches, and the scenario times {len(seconds)}")
    f.held = list(range(1, f.width + 1))
    times = w.cascade.setdefault("released at", {})

    def act():
        start = time.time()
        for k, at in enumerate(seconds[:-1], 1):
            time.sleep(max(0.0, start + at - time.time()))
            fanout.release(w, k)
            times[k] = time.time() - start
        try:
            w.wait_for(f"{fuse} emitted", lambda: Log(w.api.view(job=w.job_id, show="log")["records"]).kind(
                "publication", node=fuse), EMIT_WAIT)
        except AssertionError:
            fanout.release(w, f.width)
            times[f.width] = time.time() - start
    w.during_run.append(act)
