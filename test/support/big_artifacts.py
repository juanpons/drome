# SPDX-License-Identifier: Apache-2.0
"""Area 7.10's support: artifacts drome does not hold in memory (BEHAVIOUR-SPECS.md, 7.10;
ARCHITECTURE.md, "drome's API, from area 7.10"), in batch fixes-14.

- **A step that needs this area fails as not implemented** until drome's build lists 7.10: BS-707's
  Givens. BS-706 needs nothing new of drome: each of its rows runs what a closed area built, and
  fails, until the area is built, on how much drome's memory grew.
- **drome's peak resident memory** is `VmHWM` in /proc/<pid>/status of the drome process the
  scenario started, in kB, noted by the Given and read again once the When's handling is done.
  A drome started again in between has another pid, and the step says so in place of a figure.
- **One such scenario at a time on the host.** Until the area is built, drome holds what it
  handles: with one worker per CPU, several dromes each holding 1 GiB or more would take the
  memory of a test machine of 11 GiB. The Given that notes drome's memory takes a lock that every
  user of the machine shares, a file in the temporary directory locked with flock as the images'
  is (doubles/sandbox.py), and holds it until the scenario ends; a scenario that finds it taken
  waits for it. Area 7.4's BS-518 takes the same turn before it checks for the 40 GiB it needs free
  (test/steps/model_inputs.py): each of these scenarios keeps 1 GiB or more in its drome's state
  until it ends, when the state is removed with it, as every scenario's is.
- **The drome under test may not take the host with it.** Measured on drome-ci, 11 GiB, against
  drome as `main` built it on 2026-11-19: its peak grew by 1 to 2 GiB on four rows, by 6 GiB on
  the input and the ranking, and by 10 GiB on the drome_read. So the Given also limits the drome
  process's address space (RLIMIT_AS, set from outside with prlimit, as the user that started it
  may) to what it has then and HEADROOM more, 4 GiB: sixteen times what FS-727 lets its resident
  memory grow by. A drome that asks for more is refused the allocation and ends, and the step
  that finds it gone fails, saying so with the last of drome's own log.
- **"1 GiB"** is 1,073,741,824 bytes, made inside the unit that hands it over and never by the
  tests' own process: `head -c` of /dev/urandom for random bytes, or of /dev/zero through `tr`
  for text, after a prefix of the attempt's own so that no two attempts hand over the same bytes;
  streamed into `POST /v1/output` by `unit emit <size>` (doubles/unit.c), which holds none of it.
  A sandbox call writes it to the output's file the same way.
- **A node that hands over 1 GiB is judged by the built-in `drome/nonempty`** (FS-727's second
  handling): the schema every other test node declares is JSON drome must hold whole. BS-706's
  second row declares no output contract, as its wording says, which admission completes with that
  Check (area 8.3; SCHEMA.yaml requires `output`, so the job is refused by the schema as submitted,
  as BS-48's is); every other such node declares the Check by name. BS-706's third row declares
  the built-in `drome/json` and hands over one JSON string.
- **BS-706's rows**, each as the job j1 unless said:
  1. *registration*: area 7.9's comparison for a Model (support/case_checks.py): `tm-reg` version
     1 with weights of the test's own; the policy's adoption names one Check, `c-weights`, which
     reads the first bytes of a version's weights and passes those beginning with its word; the
     registering job's `p1` hands over 1 GiB beginning with it and `g1` registers them, reading its
     input as a stream (`unit hash`); the owner allows the registration's question, and the row
     ends when `tm-reg` is at version 2.
  2. and 3. *a built-in Check*: j1's one program node hands over, and the row ends at its
     publication.
  4. *an input*: `n1`, an agent on tm, reads the output of `p1`; the row ends at n1's first
     request.
  5. *an amending agent*: area 2.7's BS-656: `p1`, an agent on tm granted the sandbox Tool,
     declaring amend and the output "code" at `out/code.txt`, writes 1 GiB there in one call and
     publishes it; `n1`, which reads "code", complains; the row ends at the first request of p1's
     second attempt.
  6. *a drome_read*: row 4's job under a policy that spills results over 65536 bytes; n1's first
     response calls `drome_read` on the digest of p1's output, and the row ends at n1's next
     request.
  7. *a ranking*: area 3.1's fan-out: `n1`, a program of width 2, and its fuse `f1`, whose judge
     `tj` ranks with `drome_rank`; the row ends at the fuse's publication.
- **BS-707's "big"** is 1,048,576 bytes of the test's own, a JSON string: a head marker, a count
  every ten bytes so that no stretch of it repeats, and a tail marker. It is imported as the one
  item of the public Dataset `ds-big`. *The attempt of n1* may read it as n1's declared input. *The
  acceptance judge of j1* may read it as j1's result: the result node `r1`, a program, relays the
  item into its output (`unit relay`), so the result is the same bytes under the same digest, and
  the job's contract is `chk-accept`, undecided, then the judge `tj`, then a person, whom no one
  asks (area 5.3's BS-184). Each
  reader's first response calls `drome_read` on the digest; the judge then accepts.
- **"The next request carries exactly …"**: the tool message answering that call holds
  `{"spilled": {"reference", "head", "tail", "bytes"}}`, the head and tail the artifact's own first
  and last bytes, and no 32-byte stretch of what lies between them, taken every 16 bytes, is
  anywhere in the request.
"""
import hashlib
import json
import os
import shutil
import tempfile

from support import cascade as cs
from support import case_checks as cc
from support import context as ctx
from support import contracts as ct
from support import exports as ex
from support import outputs as op
from support import programs
from support import registrations as rg
from support.records import name_of
from support.world import REPORTER

AREA = "7.10"
GIB = 1 << 30
MIB = 1 << 20
JOB = "j1"
LONG = 900.0                 # the longest one handling of 1 GiB is waited for
ROOM = 8 * GIB               # what a scenario of 1 GiB needs free where drome keeps its state
SPILL = {"limitBytes": 65536, "headBytes": 4096, "tailBytes": 4096}
JSON_CHECK = "drome/json"
NONEMPTY = {"strength": "executable", "checks": ["drome/nonempty"]}
WEIGHTS_CHECK = "c-weights"
BIG_DATASET = "ds-big"
READ = op.READ
READER_ATTEMPT, READER_JUDGE = "attempt", "judge"
PREFIX_BYTES = 28            # "drome-test ", sixteen characters of the attempt's own, a space


def state(w):
    return w.proj.setdefault("big artifacts", {})


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which "
                             "drome learns what it must of an artifact from its size, or from the "
                             "stored file as it reads it")


def require_room(w, need=ROOM):
    free = shutil.disk_usage(w.tmp).free
    if free < need:
        raise AssertionError(f"the scenario cannot be set up: {w.tmp} has {free / GIB:.1f} GiB free, "
                             f"and an artifact of 1 GiB handled there needs {need / GIB:.0f} GiB")


# --- drome's peak resident memory


def status_kb(pid, field, proc="/proc"):
    """`field` of /proc/<pid>/status, in kB."""
    try:
        with open(f"{proc}/{pid}/status", encoding="utf-8") as f:
            for line in f:
                if line.startswith(f"{field}:"):
                    return int(line.split()[1])
    except (OSError, ValueError, IndexError) as e:
        raise AssertionError(f"{field} of the drome process {pid} cannot be read from "
                             f"{proc}/{pid}/status: {e}") from None
    raise AssertionError(f"{proc}/{pid}/status gives the drome process {pid} no {field}")


def peak_kb(pid, proc="/proc"):
    """VmHWM of the process `pid`, its peak resident memory, in kB."""
    return status_kb(pid, "VmHWM", proc)


HEADROOM = 4 * GIB           # how much more address space the drome under test may take


def limit_growth(pid, headroom=HEADROOM):
    """The address space of the process `pid` limited to what it has now and `headroom` more: its
    soft RLIMIT_AS, the hard one left as it is. The limit set, in bytes."""
    import resource
    limit = status_kb(pid, "VmSize") * 1024 + headroom
    _, hard = resource.prlimit(pid, resource.RLIMIT_AS)
    if hard != resource.RLIM_INFINITY:
        limit = min(limit, hard)
    resource.prlimit(pid, resource.RLIMIT_AS, (limit, hard))
    return limit


TURN = os.path.join(tempfile.gettempdir(), "drome-test-big-artifacts.lock")


class Turn:
    """The host's one turn at handling 1 GiB, held from its making until stop(), or until the
    process ends. The lock file is readable by all and opened read-only, so another user can lock
    it too; flock needs no more."""

    def __init__(self, path=TURN):
        import fcntl
        try:
            self.fd = os.open(path, os.O_RDONLY)
        except FileNotFoundError:
            try:
                self.fd = os.open(path, os.O_RDONLY | os.O_CREAT | os.O_EXCL, 0o644)
                os.fchmod(self.fd, 0o644)
            except FileExistsError:
                self.fd = os.open(path, os.O_RDONLY)
        fcntl.flock(self.fd, fcntl.LOCK_EX)

    def stop(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def take_turn(w):
    """Once per scenario; given back when the scenario ends (World.teardown stops its watchers)."""
    s = state(w)
    if "turn" not in s:
        s["turn"] = Turn()
        w.watchers.append(s["turn"])


def note_peak(w):
    w.api  # noqa: B018 - drome is there
    take_turn(w)
    pid = w.drome.proc.pid
    state(w)["noted"] = {"pid": pid, "kb": peak_kb(pid)}
    try:
        limit_growth(pid)
    except (OSError, ValueError) as e:
        raise AssertionError(f"the scenario cannot be set up: the address space of the drome process "
                             f"{pid} cannot be limited: {e}") from None


def grown_mib(w):
    """How far drome's peak resident memory has grown since it was noted, in MiB, with the two
    figures."""
    noted = state(w).get("noted")
    if not noted:
        raise AssertionError("drome's peak resident memory was not noted before this step")
    if not w.drome.alive():
        raise w.drome.not_reachable(
            "drome stopped while it handled the artifact, its address space limited to "
            f"{HEADROOM // GIB} GiB more than it had when its memory was noted (FS-727)")
    pid = w.drome.proc.pid
    if pid != noted["pid"]:
        raise AssertionError(f"drome was started again since its peak memory was noted: the process "
                             f"{noted['pid']} then, {pid} now")
    now = peak_kb(pid)
    return (now - noted["kb"]) / 1024, noted["kb"] / 1024, now / 1024


# --- bytes made in a unit


def own_prefix():
    """Sets $p to sixteen characters of the attempt's own, so that what it hands over is its own."""
    return "p=$(head -c 1024 /dev/urandom | tr -dc a-z0-9 | head -c 16)"


def fill(n):
    return f"head -c {int(n)} /dev/zero | tr '\\000' a"


def text_of_size(size, lead=""):
    """Shell writing exactly `size` bytes of text to its stdout: `lead`, then "drome-test <$p> ",
    then the letter a."""
    left = size - len(lead.encode()) - PREFIX_BYTES
    if left < 0:
        raise ValueError(f"{size} bytes cannot hold the lead and the attempt's prefix")
    return (f"{own_prefix()}; {{ printf '%s' {programs.q(lead)}; printf 'drome-test %s ' \"$p\"; "
            f"{fill(left)}; }}")


def json_string_of_size(size):
    """Shell writing one JSON string of exactly `size` bytes: its quotes, the attempt's prefix and
    the letter a."""
    left = size - 2 - PREFIX_BYTES
    return (f"{own_prefix()}; {{ printf '\"drome-test %s ' \"$p\"; {fill(left)}; printf '\"'; }}")


def random_of_size(size):
    return f"head -c {int(size)} /dev/urandom"


def hands_over(made, size):
    """A program: what `made` writes, streamed into its output, and drome's answer kept."""
    return f"{made} | {programs.UNIT} emit {int(size)} | head -1; exit 0"


# --- what drome recorded


def story(w, node, job=None):
    """What drome recorded of `node`'s attempts, for a wait that failed."""
    try:
        log = rs_log(w, job)
        ended = {r["body"].get("attempt"): {k: r["body"].get(k) for k in ("outcome", "class", "reason")}
                 for r in log.kind("attempt-ended")}
        return (f"the attempts of {node}: "
                + json.dumps([{"attempt": a.get("attempt"), "ended": ended.get(a.get("attempt"))}
                              for a in log.attempts_of(node)])[:1500])
    except Exception as e:  # noqa: BLE001 - only a story for a failure already found
        return f"the attempts of {node} could not be read: {e}"


def rs_log(w, job=None):
    from support.records import Log
    return Log(w.api.view(job=job or w.job_id, show="log")["records"])


def waited(w, what, ask, node, job=None, timeout=LONG):
    try:
        return w.wait_for(what, ask, timeout)
    except AssertionError as e:
        if not w.drome.alive() and state(w).get("noted"):
            raise w.drome.not_reachable(
                f"drome stopped while it handled the artifact, before {what}: its address space "
                f"was limited to {HEADROOM // GIB} GiB more than it had when its memory was noted "
                "(FS-727)") from None
        raise AssertionError(f"{e}; {story(w, node, job)}") from None


def published(w, node, job=None):
    """The digest of the output `node` published, once it has."""
    got = waited(w, f"the output of {node} published",
                 lambda: ct.publications_of(rs_log(w, job), node=node), node, job)
    return got[-1]["body"].get("artifact")


def first_request(w, name, k):
    """The first request of `name`'s k-th attempt, once tm has it."""
    def found():
        known = op.attempts(w, name)
        if len(known) < k:
            return None
        return next((e for e in op.requests(w, name) if op.attempt_of(w, e, name, known) == known[k - 1]), None)
    return waited(w, f"the first request of attempt {k} of {name}", found, name)


def at_wait(w, name):
    """The request of `name` held at its script's last wait: the one after its last scripted step."""
    a = op.agent_of(w, name)
    return waited(w, f"the request of {name} after its last scripted step",
                  lambda: next((e for e in op.requests(w, name) if e.get("wait") == a["wait"]), None), name)


# --- BS-706, rows 2 and 3: a program's output judged by a built-in Check


def program_hands_over(w, made, size, output):
    """j1's one node, a program handing over what `made` writes under the contract `output`, or
    none: admitted, and waited for until its output is published."""
    require_room(w)
    node = "p1"
    w.job_name, w.node_name = w.job_name or JOB, w.node_name or node
    spec = w.program(node, hands_over(made, size))
    spec["output"] = output
    w.emitted.pop(node, None)
    w.ensure_applied()
    state(w)["digest"] = published(w, node)


# --- BS-706, rows 4 and 6: an agent whose input is 1 GiB


def producer(w, name, size):
    spec = op.program(w, name, hands_over(text_of_size(size), size))
    spec["output"] = dict(NONEMPTY)
    w.emitted.pop(name, None)
    return spec


def reader_job(w, size, reads):
    """j1: `n1`, an agent on tm and the job's result, reading the output of `p1`, a program handing
    over `size` bytes of text. With `reads`, n1 waits at its first request until it is told to call
    drome_read."""
    require_room(w)
    op.agent(w, "n1", waits=reads)
    producer(w, "p1", size)
    op.reads(w, "n1", "p1")
    w.ensure_applied()
    return published(w, "p1")


def input_then_first_request(w, size):
    reader_job(w, size, reads=False)
    first_request(w, "n1", 1)


def spill_policy(w):
    w.job_name = w.job_name or JOB
    w.policy_of(w.job_name).setdefault("context", {})["spill"] = dict(SPILL)


def reads_with_drome_read(w, size):
    spill_policy(w)
    digest = reader_job(w, size, reads=True)
    step = op.call(w, "n1", READ, {"reference": digest})
    op.extend(w, "n1", [step])
    state(w)["read"] = {"request": at_wait(w, "n1"), "call": step["call"]["id"], "digest": digest}


# --- BS-706, row 5: an amending agent whose last output is 1 GiB


CODE_FILE = "out/code.txt"


def amending_second_attempt(w, size, output):
    """BS-656's job with 1 GiB as the named output: p1 writes it in its sandbox and publishes it,
    n1 complains about it, and p1's second attempt makes its first request."""
    require_room(w)
    op.require(w, op.OUTPUTS, op.AMEND)
    op.agent(w, "p1", sandbox_tool=True, outputs=[output], files={output: CODE_FILE})
    op.recovery(w, "p1", amend=True)
    op.reads(w, "n1", "p1", output)
    op.consumer(w, "n1", complains=True)
    write = f"mkdir -p out && {text_of_size(size)} > {CODE_FILE}"
    op.extend(w, "p1", [op.call(w, "p1", op.SBX, {"script": write}), op.publish(w, "p1", output),
                        op.answer("output of p1")])
    w.ensure_applied()

    def digest():
        try:
            return op.output_digest(w, "p1", output)
        except AssertionError:
            return None
    state(w)["digest"] = waited(w, f"p1 published {output}", digest, "p1")
    op.complains(w, "n1")
    first_request(w, "p1", 2)


# --- BS-706, row 7: a judge ranking two candidates of 1 GiB


FUSE, JUDGE = "f1", cs.JUDGE


def ranked_candidates(w, node, n, size):
    """j1: `node`, a program of width `n` whose attempts each hand over `size` bytes of text of
    their own, and its fuse f1, the job's result, whose judge tj ranks them in the order presented;
    waited for until the fuse has published."""
    require_room(w, ROOM + n * GIB)
    w.job_name, w.node_name = w.job_name or JOB, w.node_name or node
    if JUDGE not in w.models:
        w.register_model(JUDGE)
    spec = w.program(node, hands_over(text_of_size(size), size))
    spec.update(width=n, output=dict(NONEMPTY))
    w.emitted.pop(node, None)
    w.extra_nodes[FUSE] = {"graphRole": "fuse", "fuse": {"of": node, "mode": "select", "judge": JUDGE},
                           "model": JUDGE, "tools": [], "output": dict(NONEMPTY)}
    w.result = FUSE
    cs.judge_ranks(w, [[f"c{k}"] for k in range(1, n + 1)])
    w.ensure_applied()
    waited(w, f"{n} candidates of {node} published",
           lambda: (lambda c: c if len(c) >= n else None)(cs.candidates(w, node)), node)
    state(w)["digest"] = published(w, FUSE)
    ranked = [r["body"] for r in cs.fused(w, FUSE)]
    if not ranked:
        raise AssertionError(f"{FUSE} published and the log holds no fused record of it")


# --- BS-706, row 1: a registration of 1 GiB of weights


def weights_check_script():
    """Passes the weights whose first bytes hold the Check's word; reads no more of them."""
    word = f" pass:{WEIGHTS_CHECK}:1 "
    return ("wt=$(head -c 256 /run/drome/output 2>/dev/null || "
            "cat /run/drome/output/* 2>/dev/null | head -c 256); "
            f'case " $wt " in *{programs.q(word)}*) exit 0;; *) exit 1;; esac')


def registers_streaming(job, node, size, extra):
    """g1 of the registering job: learns its input's digest from GET /v1/attempt, reads it as a
    stream, holding none of it, registers it with drome_register, reports drome's answer, and hands
    over bytes of its own (support/registrations.py, registering, which reads its input whole)."""
    return "; ".join([
        f"att=$({programs.UNIT} GET /v1/attempt | tr -d '\\n')",
        "ins=$(printf '%s' \"$att\" | grep -o '\"inputs\" *: *\\[[^]]*\\]')",
        "ds=$(printf '%s' \"$ins\" | grep -o '\"digest\" *: *\"[0-9a-f]*\"' | grep -o '[0-9a-f]\\{64\\}')",
        "set -- $ds",
        f"{programs.UNIT} hash $1 {int(size)} >/dev/null",
        ex.answered("g", rg.register_request("1", extra)),
        ex.report("register", job, node, "g"),
        programs.emit_unique(node),
    ])


def registration(w, model, size, name="j-reg"):
    """`model` at version 1, the adoption's one Check, and the registering job, run until the owner
    has allowed its registration and `model` is at version 2."""
    require_room(w)
    cc.require(w)
    if model != cc.REG:
        raise AssertionError(f"the Model a job of these tests registers is {cc.REG}, not {model}")
    cc.registered(w, WEIGHTS_CHECK, weights_check_script(), {})
    cc.adoption_policy(w, model, [WEIGHTS_CHECK])
    cc.current_version(w, f" nonce:{programs.nonce()} ")
    w.ensure_reporter()
    lead = f" pass:{WEIGHTS_CHECK}:1 nonce:{programs.nonce()} "
    p1 = ex.program(w, hands_over(text_of_size(size, lead), size), output=dict(NONEMPTY))
    extra = {"contextWindow": cc.WINDOW, "price": dict(cc.FREE)}
    g1 = ex.program(w, registers_streaming(name, "g1", size, extra), [REPORTER],
                    touches="effect", registers={"kind": "Model", "name": model})
    doc = ex.job_doc(w, name, rg.DEFAULT, [("g1", g1), ("p1", p1)], {"g1": [{"from": "p1"}]},
                     policy=cc.POLICY)
    got = cc.submit_registering(w, doc)
    job = got.get("job")
    if not job:
        raise AssertionError(f"drome did not admit the registering job: {got.get('outcome')!r}, "
                             f"{got.get('reasons')!r}")
    w.helper_jobs.append(job)
    s = state(w)
    s["job"] = job

    def asked():
        qs = [q for q in cc.open_questions(w, job) if rg.is_registration(q)]
        if qs:
            return qs
        lg = cc.job_log(w, job)
        if lg.kind("failed") or lg.kind("abandoned") or lg.kind("discharged"):
            raise AssertionError(f"the registering job ended with no registration question: its "
                                 f"comparison records are {cc.told([r['body'] for r in lg.kind('comparison')])}, "
                                 f"and g1 reported {cc.told(ex.reported(w, 'register', name))}")
        return None
    q = waited(w, "the registration's question, its comparison run", asked, "g1", job)[0]
    if not cc.job_log(w, job).kind("comparison"):
        raise AssertionError("the registration was offered to the owner and the log of its job holds "
                             "no comparison record")
    w.api.answer(job, q["question"], "allow")

    def adopted():
        got = rg.object_or_none(w, "Model", model, 2)
        return got if got and got["spec"].get("weights") else None
    s["version"] = waited(w, f"{model} at version 2, the owner having allowed it", adopted, "g1", job)
    s["digest"] = s["version"]["spec"]["weights"]


# --- BS-707: "big", and who reads it


HEAD_MARK, TAIL_MARK = "M-HEAD", "M-TAIL"


def big_bytes(size, nonce):
    """`size` bytes, a JSON string: a head marker, a count every ten bytes, and a tail marker."""
    head, tail = f'"{HEAD_MARK}-{nonce} ', f' {TAIL_MARK}-{nonce}"'
    return ct.written_bytes(head, size, tail).encode()


def big(w, alias, size):
    """`alias`, `size` bytes of the test's own, imported as the one item of the public Dataset
    ds-big: its digest, as the test computes it."""
    require(w)
    w.job_name = w.job_name or JOB
    data = big_bytes(size, programs.nonce())
    cc.declare(w, BIG_DATASET, dict(cc.PUBLIC))
    got = w.api.import_artifact(BIG_DATASET, data)
    digest = hashlib.sha256(data).hexdigest()
    if (got or {}).get("digest") != digest:
        raise AssertionError(f"importing {alias} answered {got!r}, not its digest {digest}")
    state(w)["big"] = {"alias": alias, "data": data, "digest": digest}
    return state(w)["big"]


def the_big(w, alias):
    got = state(w).get("big")
    if not got or got["alias"] != alias:
        raise AssertionError(f"the scenario named no artifact {alias} before this step")
    return got


def attempt_may_read(w, node, alias, size):
    """`node`, an agent on tm and j1's one node, declares ds-big as its input; its first response
    calls drome_read on the artifact's digest."""
    b = big(w, alias, size)
    op.agent(w, node)
    w.dataset_inputs[node] = [BIG_DATASET]
    step = op.call(w, node, READ, {"reference": b["digest"]})
    op.extend(w, node, [step])
    b.update(reader=READER_ATTEMPT, node=node, call=step["call"]["id"])


READ_CALL = "call-judge-read"


def judge_may_read(w, job, alias, size):
    """j1's result is the artifact itself: r1, a program, relays ds-big's item into its output. The
    job's contract is chk-accept, undecided, then the judge tj, which reads the result with
    drome_read and then accepts. The decision is not held, as area 5.3's is not."""
    from support import acceptance as ac
    b = big(w, alias, size)
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")
    node = "r1"
    w.node_name = w.node_name or node
    w.hold_contract = False
    spec = w.program(node, f"{programs.UNIT} relay {b['digest']} {len(b['data'])} | head -1; exit 0")
    spec["tools"] = []
    w.emitted[node] = b["data"]
    w.dataset_inputs[node] = [BIG_DATASET]
    ac.accept_check(w, ac.STATUS["is undecided"])
    ac.declare(w, checks=[ac.ACCEPT], judge=ac.JUDGE, person=True)
    reason = "the judge read the result and accepts it"
    w.model_scripts[ac.JUDGE] = {
        "steps": [{"calls": [{"name": READ, "arguments": {"reference": b["digest"]}, "id": READ_CALL}]},
                  {"call": {"name": "drome_decide", "arguments": {"decision": "accept", "reason": reason}}}],
        "final": "decided"}
    b.update(reader=READER_JUDGE, model=ac.JUDGE, call=READ_CALL)


def read_request(w, alias, reader):
    """The job run until `reader` has made the request after its drome_read of the artifact: that
    request, as tm received it."""
    b = the_big(w, alias)
    if b.get("reader") != reader:
        raise AssertionError(f"the scenario did not say that this reader may read {alias}")
    w.ensure_applied()
    if reader == READER_ATTEMPT:
        b["request"] = at_wait(w, b["node"])
        return b["request"]

    def after_read():
        for e in w.doubles[b["model"]].received():
            if e.get("summary"):
                continue
            if any(i == b["call"] for i, _ in ctx.results_of(e)):
                return e
        return None
    try:
        b["request"] = w.wait_for(f"the request of {b['model']} after its drome_read of {alias}",
                                  after_read, LONG)
    except AssertionError as e:
        got = w.doubles[b["model"]].received()
        raise AssertionError(f"{e}; {b['model']} received {len(got)} requests, and the job is "
                             f"{(w.job() or {}).get('state')!r}; {story(w, w.node_name)}") from None
    return b["request"]


def spilled_in(b):
    """The tool message answering the read in the request after it, as its {"spilled": {...}}."""
    e = b.get("request")
    if e is None:
        raise AssertionError("no request after the read was found before this step")
    texts = [t for i, t in ctx.results_of(e) if i == b["call"]]
    if not texts:
        raise AssertionError(f"request {e.get('n')} carries no tool message for the drome_read, "
                             f"{b['call']}")
    try:
        got = json.loads(texts[-1])
    except ValueError:
        raise AssertionError(f"the result of the drome_read in request {e.get('n')} is "
                             f"{len(texts[-1])} bytes and not the JSON of a spilled result: "
                             f"{texts[-1][:200]!r}") from None
    s = got.get("spilled") if isinstance(got, dict) else None
    if not isinstance(s, dict):
        raise AssertionError(f"the result of the drome_read in request {e.get('n')} holds no spilled "
                             f"result: {texts[-1][:200]!r}")
    return e, s


def head_tail_problems(b, e, s, n):
    """What keeps the request from carrying exactly the artifact's first and last `n` bytes and a
    reference: [] when it does."""
    data = b["data"]
    text = data.decode()
    problems = []
    if s.get("head") != text[:n]:
        problems.append(f"its head is {len(s.get('head') or '')} bytes, {str(s.get('head'))[:60]!r}, "
                        f"not the artifact's first {n}")
    if s.get("tail") != text[-n:]:
        problems.append(f"its tail is {len(s.get('tail') or '')} bytes, {str(s.get('tail'))[-60:]!r}, "
                        f"not the artifact's last {n}")
    ref = s.get("reference")
    if not isinstance(ref, str) or len(ref) != 64:
        problems.append(f"its reference is {ref!r}, not a digest")
    if s.get("bytes") != len(data):
        problems.append(f"it gives the artifact {s.get('bytes')!r} bytes, not {len(data)}")
    raw = ctx.raw(e).decode("utf-8", "replace")
    middle = text[n:len(text) - n]
    found = [k for k in range(0, max(len(middle) - 32, 0) + 1, 16) if middle[k:k + 32] in raw]
    if found:
        problems.append(f"the request carries {len(found)} stretches of the artifact between its "
                        f"head and tail, the first at byte {n + found[0]}")
    return problems


def read_calls(w):
    """The calls of drome_read the job's log records: each intent record."""
    def is_read(r):
        target = r["body"].get("target")
        return name_of(target.get("name") if isinstance(target, dict) else target) == READ
    return [r for r in w.log().kind("intent") if is_read(r)]


def stored_result(w):
    """The stored result of the job's one drome_read: (the call, its bytes)."""
    calls = read_calls(w)
    if len(calls) != 1:
        raise AssertionError(f"the job's log records {len(calls)} calls of {READ}, not the one the "
                             "scenario made")
    call = calls[0]["body"]["call"]
    settled = w.log().settlements(call)
    if len(settled) != 1 or not settled[0]["body"].get("output"):
        raise AssertionError(f"the call {call} of {READ} has {len(settled)} settlement records, "
                             f"{[r['body'] for r in settled]}, not one naming its stored result")
    return call, bytes(w.api.artifact(settled[0]["body"]["output"]))

