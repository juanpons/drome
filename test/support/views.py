# SPDX-License-Identifier: Apache-2.0
"""Areas 5.11's and 5.12's support: one `view` of a job or a schedule, the receipt through
`artifact`, and every operation of a Schedule, on each of the three surfaces (BEHAVIOUR-SPECS.md,
5.11 and 5.12; ARCHITECTURE.md, "drome's API, from areas 5.11 and 5.12").

- **The surfaces** are area 5.1's, as area 5.9 drives them, each as `owner`, the tests' own user:
  "through the MCP server" starts `drome --socket <socket> mcp` and calls a tool; "through the
  CLI" runs `drome --socket <socket> <command>`; "through the Python library" is `drome.Client`.
- **Every call goes through a tap** (doubles/tap.py) in front of drome's socket, one per scenario,
  so that what a surface sent to drome is on record: "drome's API received none of them" is that
  no byte reached drome while the call was made. drome sees the tap's user, the tests' own, as the
  caller, as without it.
- **What a surface answered** is kept as {"surface", "refused", "answer", "code", "status",
  "sent", "started", "ended"}: the JSON it answered, a refusal or not, and the code a refusal
  names; `sent` is how many connections carried a request to drome during the call, and `started`
  and `ended` are on `time.monotonic()`, which a step of the clock cannot move. The CLI exits 0
  with its answer, 1 with drome's refusal, and 2 with a refusal it made itself before calling
  drome; the MCP server marks a refusal `isError`; the library raises `Refused`, with `status` 0
  for its own. A surface that answers no JSON, or a usage error with none, is not the area built:
  the step says so, as not implemented.
- **drome's read** of a part, of a schedule or of a receipt is the API's request for it, made
  directly by the client's `_json` on drome's own socket, so it does not go through `view`; a part
  the API refuses reads as the refusal's body.
- **A status snapshot** answers, under `at`, the time it was read when no node changed (area 5.7,
  "As built"): two reads of it differ there and nowhere else. A surface's status equals drome's
  read when it equals it but for `at`, and its `at` lies between drome's reads just before and
  just after it.
- **The jobs.** `j1` is area 5.6's, discharged (support/receipts.py). `j2`, "running", is a job
  of the tests' own beside it: one program node, `m1`, that polls the gate until it is let go.
  `j3` has `n1`, which polls the gate, and `n2`, which reads `n1`'s output, so it starts after
  `n1` ends; both hand over an output and end.
"""
import json
import subprocess
import threading
import time
from urllib.parse import quote

from doubles.common import plain
from doubles.tap import Tap
from support import frontdoor, policies, programs, reaper
from support import outside as oa

MCP, CLI, LIB = "the MCP server", "the CLI", "the Python library"
SURFACES = (MCP, CLI, LIB)
PARTS = ("state", "status", "result", "report", "log")
READS = {"state": "", "status": "/status", "result": "/result", "report": "/report",
         "log": "/log?after=0"}
AREAS = {"5.11": "one view of a job or a schedule",
         "5.12": "a Schedule's operations from the CLI and MCP, and its end",
         "5.13": "a Schedule's job and its defaults, and a finished job's view",
         "5.14": "suspending and resuming a job"}
# Areas 5.13 and 5.14 use the surfaces and the jobs of the tests' own of 5.11 and 5.12.
TAGS = {"area-5.11", "area-5.12", "area-5.13", "area-5.14"}
HELD_WAIT = 120.0     # how long a surface is given to answer a held view of a schedule
FOLLOW_WAIT = 120.0   # how long a followed status is given to end at the job's outcome
ATTACHED = 2.0        # how long a follower is given to attach before anything changes
RUNNING_JOB_NODE = "m1"
OUTCOMES = {"discharged", "abandoned", "failed", "cancelled"}


def in_areas(context):
    """Whether the scenario is one of areas 5.11 to 5.14, whose steps a shared wording hands to.
    A context with no scenario, as a self-test's, is none of them."""
    scenario = getattr(context, "scenario", None)
    return bool(TAGS & set(getattr(scenario, "effective_tags", None) or ()))


def not_built(w, area="5.11"):
    return "" if area in w.areas_built() else (
        f"not implemented: drome's build does not list area {area}, {AREAS[area]}; ")


def state(w):
    """What the steps note: the surfaces' answers, in order, the jobs of the tests' own, and the
    tap."""
    return w.proj.setdefault("views", {"asked": [], "jobs": {}, "tap": None})


def surface_of(text):
    if text not in SURFACES:
        raise AssertionError(f"the scenario has no surface {text}: {', '.join(SURFACES)}")
    return text


# --- the tap


def tap(w):
    """The tap in front of drome's socket, made once a scenario; it outlives a restart of drome,
    whose socket keeps its path."""
    w.api  # noqa: B018 - drome must be there before anything reaches it
    s = state(w)
    if s["tap"] is None:
        s["tap"] = Tap(w.drome.socket, w.tmp / "views-tap.sock")
        w.watchers.append(s["tap"])
    return s["tap"]


def sent(w):
    """How many connections through the tap have carried bytes to drome so far."""
    t = tap(w)
    with t.lock:
        return sum(1 for c in t.connections if c["up"])


# --- what a surface answered


def code_of(answer):
    """The code a refusal names: its `error`, or its body's."""
    if isinstance(answer, dict):
        if isinstance(answer.get("error"), str):
            return answer["error"]
        body = answer.get("body")
        if isinstance(body, dict) and isinstance(body.get("error"), str):
            return body["error"]
    return None


def refused_with(got, code):
    """Whether `got` is a refusal naming `code`, as its error or anywhere in what it answered."""
    return bool(got["refused"]) and (got["code"] == code or
                                     code in json.dumps(got["answer"], ensure_ascii=False, default=str))


def asked(w, kind, surface, got, **more):
    entry = dict(got, kind=kind, **more)
    state(w)["asked"].append(entry)
    return entry


def last(w, kind=None):
    found = [a for a in state(w)["asked"] if kind is None or a["kind"] == kind]
    if not found:
        raise AssertionError(f"the scenario asked for no {kind or 'operation'} before this step")
    return found[-1]


def answered(w, got, what, area="5.11"):
    """`got`'s answer, which must not be a refusal."""
    if got["refused"]:
        raise AssertionError(f"{not_built(w, area)}{got['surface']} refused {what}: "
                             f"{json.dumps(got['answer'], default=str)[:600]}")
    return got["answer"]


def mcp_command(w):
    return [*oa.prefix(w, oa.OWNER), "--socket", str(tap(w).path), "mcp"]


def mcp_server(w, wait=frontdoor.MCP_WAIT):
    """`drome mcp`, started as the owner on the tap, initialized, its tools read."""
    server = frontdoor.Mcp(mcp_command(w), wait=wait)
    try:
        server.start()
    except BaseException:
        server.stop()
        raise
    return server


def via_mcp(w, tool, arguments, area="5.11", server=None, wait=frontdoor.MCP_WAIT):
    """One call of the MCP server's `tool`, on a server of its own unless `server` is given."""
    own = server is None
    if own:
        server = mcp_server(w, wait)
    try:
        if tool not in (server.tools or {}):
            raise AssertionError(f"{not_built(w, area)}the MCP server offers no tool {tool}; it offers "
                                 f"{sorted(server.tools or {})}")
        before, started = sent(w), time.monotonic()
        got = server.call(tool, arguments)
        ended = time.monotonic()
        time.sleep(0.05)   # what the server sent drome is in the tap before it is counted
        after = sent(w)
    finally:
        if own:
            server.stop()
    doc = got["json"]
    if doc is None:
        if not (got["isError"] and got["text"].strip()):
            raise AssertionError(f"{not_built(w, area)}the MCP tool {tool} answered "
                                 f"{got['text'][-300:]!r}, not JSON")
        doc = {"text": got["text"]}
    refused = bool(got["isError"])
    return {"surface": MCP, "refused": refused, "answer": doc,
            "code": (code_of(doc) or _code_in_text(doc)) if refused else None, "status": None,
            "sent": after - before, "started": started, "ended": ended}


def _code_in_text(doc):
    text = doc.get("text") if isinstance(doc, dict) else None
    if isinstance(text, str):
        try:
            return code_of(json.loads(text))
        except ValueError:
            return None
    return None


def via_cli(w, args, area="5.11", timeout=frontdoor.CLI_WAIT):
    """`drome --socket <tap> <args>` as the owner."""
    before, started = sent(w), time.monotonic()
    got = frontdoor.cli(oa.prefix(w, oa.OWNER), tap(w).path, *args, timeout=timeout)
    ended = time.monotonic()
    time.sleep(0.05)
    after = sent(w)
    doc, status = got["json"], got["status"]
    if doc is None or status not in (0, 1, 2):
        raise AssertionError(f"{not_built(w, area)}`drome {' '.join(map(str, args))}` exited {status} "
                             f"and printed {got['stdout'][-300:]!r}, not a JSON answer: "
                             f"{got['stderr'].strip()[-300:]!r}")
    refused = status != 0
    return {"surface": CLI, "refused": refused, "answer": doc,
            "code": code_of(doc) if refused else None, "status": status,
            "sent": after - before, "started": started, "ended": ended}


def via_lib(w, method, *args, area="5.11", **kwargs):
    """The client's `method`, on the tap, as the owner: its answer, or its refusal."""
    drome = w.api.drome
    client = drome.Client(socket=str(tap(w).path))
    fn = getattr(client, method, None)
    if fn is None:
        raise AssertionError(f"{not_built(w, area)}the client has no {method}()")
    before, started = sent(w), time.monotonic()
    try:
        out = fn(*args, **kwargs)
        refused, status, doc = False, None, plain(out)
    except drome.Refused as e:
        refused, status = True, getattr(e, "status", None)
        doc = {"error": e.error, "reasons": plain(e.reasons), "body": plain(getattr(e, "body", None))}
    except drome.NotReachable as e:
        raise AssertionError(f"drome not reachable: {method}(): {e}") from None
    except TypeError as e:
        raise AssertionError(f"{not_built(w, area)}the client's {method}() does not take what area "
                             f"{area} gives it: {e}") from None
    except Exception as e:  # noqa: BLE001 - the client is under test too
        raise AssertionError(f"client {method}() raised {type(e).__name__}: {e}") from None
    ended = time.monotonic()
    time.sleep(0.05)
    after = sent(w)
    if isinstance(doc, (bytes, bytearray)):
        doc = bytes(doc).decode("utf-8", "replace")
    if isinstance(doc, str):
        try:
            doc = json.loads(doc)
        except ValueError:
            pass
    return {"surface": LIB, "refused": refused, "answer": doc,
            "code": code_of(doc) if refused else None, "status": status,
            "sent": after - before, "started": started, "ended": ended}


# --- the operations, on each surface


def given(**kwargs):
    return {k: v for k, v in kwargs.items() if v is not None and v is not False}


def view(w, surface, job=None, schedule=None, show=None, after=None, wait=None, follow=False,
         area="5.11", server=None):
    """A `view`, naming what the scenario names and nothing else."""
    if surface == MCP:
        return via_mcp(w, "view", given(job=job, schedule=schedule, show=show, after=after,
                                        wait=wait, follow=follow or None),
                       area, server=server, wait=HELD_WAIT if wait else frontdoor.MCP_WAIT)
    if surface == CLI:
        if job is not None and schedule is not None:
            raise AssertionError("the CLI names a job or a schedule by --schedule, never both")
        args = ["view"]
        if job is not None:
            args.append(job)
        if schedule is not None:
            args += [schedule, "--schedule"]
        for flag, value in (("--show", show), ("--after", after), ("--wait", wait)):
            if value is not None:
                args += [flag, str(value)]
        if follow:
            args.append("--follow")
        return via_cli(w, args, area, timeout=(wait or 0) + frontdoor.CLI_WAIT)
    return via_lib(w, "view", area=area, **given(job=job, schedule=schedule, show=show, after=after,
                                                  wait=wait, follow=follow))


def artifact_receipt(w, surface, digest):
    if surface == MCP:
        return via_mcp(w, "artifact", {"digest": digest, "receipt": True})
    if surface == CLI:
        return via_cli(w, ["artifact", digest, "--receipt"])
    return via_lib(w, "artifact", digest, receipt=True)


def cancel(w, surface, job=None, schedule=None):
    area = "5.12"
    if surface == MCP:
        return via_mcp(w, "cancel", given(job=job, schedule=schedule), area)
    if surface == CLI:
        if job is not None and schedule is not None:
            raise AssertionError("the CLI names a job or a schedule by --schedule, never both")
        args = ["cancel"] + ([job] if job is not None else []) + (
            [schedule, "--schedule"] if schedule is not None else [])
        return via_cli(w, args, area)
    return via_lib(w, "cancel", area=area, **given(job=job, schedule=schedule))


def schedule_op(w, surface, op, name):
    """`fire`, `suspend` or `resume` of the schedule `name`. From area 5.14, suspend and resume
    take a job or a schedule: the CLI names a schedule with `--schedule`, and the client with
    `schedule=`, as `cancel` does."""
    if op not in ("fire", "suspend", "resume"):
        raise AssertionError(f"a schedule's operations are fire, suspend and resume, not {op}")
    if surface == MCP:
        return via_mcp(w, op, {"schedule": name}, "5.12")
    if surface == CLI:
        return via_cli(w, [op, name] if op == "fire" else [op, name, "--schedule"],
                       "5.12" if op == "fire" else "5.14")
    if op == "fire":
        return via_lib(w, op, name, area="5.12")
    return via_lib(w, op, area="5.14", schedule=name)


def approve(w, surface, kind, name, version=None, project=None):
    if surface == MCP:
        return via_mcp(w, "approve", given(kind=kind, name=name, version=version, project=project),
                       "5.12")
    if surface == CLI:
        args = ["approve", kind, name] + ([str(version)] if version is not None else []) + (
            ["--project", project] if project else [])
        return via_cli(w, args, "5.12")
    return via_lib(w, "approve", kind, name, area="5.12", **given(version=version, project=project))


def approvals(w, surface):
    if surface == MCP:
        return via_mcp(w, "approvals", {}, "5.12")
    if surface == CLI:
        return via_cli(w, ["approvals"], "5.12")
    return via_lib(w, "approvals", area="5.12")


# --- drome's reads, made directly


def raw_read(w, path):
    """The API's answer to GET `path`, as plain data; a refusal reads as its body, {"error", ...},
    with "status"."""
    raw = w.api.raw
    fn = getattr(raw, "_json", None)
    if fn is None:
        raise AssertionError("the client has no _json(), through which drome's read is made directly")
    drome = w.api.drome
    try:
        return plain(fn("GET", path))
    except drome.Refused as e:
        body = plain(getattr(e, "body", None))
        body = dict(body) if isinstance(body, dict) else {"error": e.error, "reasons": plain(e.reasons)}
        body.setdefault("error", e.error)
        return {"refused": True, "status": getattr(e, "status", None), "body": body}
    except drome.NotReachable as e:
        raise AssertionError(f"drome not reachable: GET {path}: {e}") from None


def part_path(job_id, part):
    if part not in READS:
        raise AssertionError(f"a job's parts are {', '.join(PARTS)}, not {part}")
    return f"/v0/jobs/{quote(job_id, safe='')}{READS[part]}"


def drome_part(w, job_id, part):
    """drome's read of `part` of the job: what its request answers, or its refusal's body."""
    got = raw_read(w, part_path(job_id, part))
    if isinstance(got, dict) and got.get("refused") is True and "body" in got:
        return got["body"]
    return got


def drome_schedule(w, name):
    got = raw_read(w, f"/v0/schedules/{quote(name, safe='')}")
    if isinstance(got, dict) and got.get("refused") is True:
        raise AssertionError(f"drome's read of the schedule {name} was refused: {got['body']}")
    return got


def drome_receipt(w, digest):
    got = raw_read(w, f"/v0/artifacts/{quote(digest, safe='')}/receipt")
    if isinstance(got, dict) and got.get("refused") is True:
        raise AssertionError(f"drome's receipt of {digest} was refused: {got['body']}")
    return got


def without_at(doc):
    return {k: v for k, v in doc.items() if k != "at"} if isinstance(doc, dict) else doc


def part_problems(part, got, before, after):
    """What keeps `got`, a surface's answer for `part`, from equal to drome's read, read just
    `before` and just `after` it. A status snapshot equals it but for `at`, which lies between."""
    if got == before or got == after:
        return []
    if (part == "status" and isinstance(got, dict) and "node" not in got
            and isinstance(before, dict) and isinstance(after, dict)
            and without_at(got) in (without_at(before), without_at(after))):
        at, lo, hi = got.get("at"), before.get("at"), after.get("at")
        if isinstance(at, str) and isinstance(lo, str) and isinstance(hi, str) and lo <= at <= hi:
            return []
        return [f"the status was read at {at!r}, not between drome's reads at {lo!r} and {hi!r}"]
    return [f"the {part} answered {json.dumps(got, default=str, sort_keys=True)[:800]}, and drome's "
            f"read {json.dumps(after, default=str, sort_keys=True)[:800]}"]


# --- the jobs of the tests' own


def job_alias(w, job):
    """The id of the job the scenario calls `job`: the World's own once admitted, or one of the
    tests' own; the alias itself for one not admitted, which a refusal before drome is called
    never reaches."""
    jobs = state(w)["jobs"]
    if job in jobs:
        return jobs[job]
    if job == w.job_name and w.job_id:
        return w.job_id
    return job


def running(w, job):
    """`job` admitted beside the scenario's, its one node RUNNING_JOB_NODE polling the gate, so it
    stays running until it is let go or cancelled. In area 5.14 (BS-442), the first node of the job
    of two nodes run one after the other, which is admitted then: "n1 is running"."""
    held = state(w).get("sequential")
    if held and job == held[1]:
        return sequential(w, *held)
    w.api  # noqa: B018
    node = RUNNING_JOB_NODE
    policies.answer_node(w, node, then=programs.GATE_WAIT)
    got = w.apply([running_doc(w, job)])[0]
    if not got.get("job"):
        raise AssertionError(f"apply() admitted {job} and gave no id: {got}")
    state(w)["jobs"][job] = got["job"]
    w.helper_jobs.append(got["job"])
    w.wait_attempt(node, 1, got["job"])
    w.wait_for(f"{node} of {job} polling its gate", lambda: policies.polls(w, node))
    return got["job"]


def running_doc(w, job):
    node = RUNNING_JOB_NODE
    spec = {"program": {"image": w.program_image(), "script": programs.gated(node, [], '"done"')},
            "tools": [programs.GATE]}
    return w.job_doc(job, [(node, spec)])


def sequential(w, job, first, second):
    """`job` admitted beside the scenario's: `first` polls the gate until it is let go, then hands
    over an output; `second` reads it, so starts after `first` ends, and hands over its own. Waits
    until `first` polls the gate, so that no node changes state until the step lets it go."""
    w.api  # noqa: B018
    policies.answer_node(w, first, then=programs.GATE_WAIT)
    got = w.apply([sequential_doc(w, job, first, second)])[0]
    if not got.get("job"):
        raise AssertionError(f"apply() admitted {job} and gave no id: {got}")
    state(w)["jobs"][job] = got["job"]
    w.helper_jobs.append(got["job"])
    w.wait_attempt(first, 1, got["job"])
    w.wait_for(f"{first} of {job} polling its gate", lambda: policies.polls(w, first))
    return got["job"]


def sequential_doc(w, job, first, second):
    one = {"program": {"image": w.program_image(), "script": programs.gated(first, [], '"one"')},
           "tools": [programs.GATE]}
    two = {"program": {"image": w.program_image(), "script": programs.done()}, "tools": []}
    doc = w.job_doc(job, [(first, one), (second, two)])
    doc["spec"]["nodes"][1]["inputs"] = [{"from": first}]
    doc["spec"]["result"] = second
    return doc


def outcome_of(w, job_id):
    got = drome_part(w, job_id, "state")
    if not isinstance(got, dict):
        return None
    out = got.get("outcome") or got.get("state")
    return out if out in OUTCOMES else None


def wait_outcome(w, job_id, timeout=90.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        got = outcome_of(w, job_id)
        if got:
            return got
        time.sleep(0.5)
    got = drome_part(w, job_id, "state")
    raise AssertionError(f"the job {job_id} has no outcome within {timeout:.0f} s: its state is "
                         f"{(got or {}).get('state') if isinstance(got, dict) else got!r}")


# --- following a job's status


class Follower:
    """The status of a job followed through a surface, from when it starts: each message, in
    order, and how it ended. The CLI prints one line of JSON per message; the library's view gives
    an iterator of them."""

    def __init__(self, w, surface, job_id):
        self.w, self.surface, self.job_id = w, surface, job_id
        self.messages, self.problem, self.done = [], None, False
        self.outcome_at_end = None   # the job's outcome as drome read it the moment the follow ended
        self.lock = threading.Lock()
        self.proc = None
        if surface == CLI:
            command = [*oa.prefix(w, oa.OWNER), "--socket", str(tap(w).path), "view", job_id,
                       "--show", "status", "--follow"]
            try:
                self.proc = reaper.popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                             stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                             errors="replace")
            except OSError as e:
                raise AssertionError(f"`drome view --follow` could not be run: {e}") from None
            target = self.read_cli
        elif surface == LIB:
            target = self.read_lib
        else:
            raise AssertionError(f"the status is followed through the CLI or the library, not {surface}")
        self.thread = threading.Thread(target=target, daemon=True)
        self.thread.start()

    def add(self, message):
        with self.lock:
            self.messages.append(message)

    def fail(self, problem):
        with self.lock:
            self.problem = self.problem or problem

    def read_cli(self):
        lines = []
        for line in self.proc.stdout:
            lines.append(line)
            if not line.strip():
                continue
            try:
                self.add(json.loads(line))
            except ValueError:
                self.fail(f"`drome view --follow` printed a line that is not JSON: {line[:200]!r}")
        status = self.proc.wait()
        err = self.proc.stderr.read()
        if status != 0:
            self.fail(f"{not_built(self.w)}`drome view {self.job_id} --show status --follow` exited "
                      f"{status}: {err.strip()[-300:]!r} {''.join(lines)[-300:]!r}")
        self.ended()

    def read_lib(self):
        drome = self.w.api.drome
        try:
            fn = getattr(drome.Client(socket=str(tap(self.w).path)), "view", None)
            if fn is None:
                self.fail(f"{not_built(self.w)}the client has no view()")
                return
            for message in fn(job=self.job_id, show="status", follow=True):
                if isinstance(message, (bytes, bytearray)):
                    message = bytes(message).decode("utf-8", "replace")
                if isinstance(message, str):
                    if not message.strip():
                        continue
                    message = json.loads(message)
                self.add(plain(message))
        except drome.Refused as e:
            self.fail(f"{not_built(self.w)}drome refused view(follow=True): {e.error} {e.reasons!r}")
        except Exception as e:  # noqa: BLE001 - the client is under test too
            self.fail(f"{not_built(self.w)}client view(follow=True) raised {type(e).__name__}: {e}")
        finally:
            self.ended()

    def ended(self):
        """The stream has closed: the job's outcome as drome holds it now, read at once."""
        try:
            got = outcome_of(self.w, self.job_id)
        except AssertionError as e:
            self.fail(str(e))
            got = None
        with self.lock:
            self.outcome_at_end, self.done = got, True

    def check(self):
        with self.lock:
            if self.problem:
                raise AssertionError(self.problem)

    def wait_done(self, timeout=FOLLOW_WAIT):
        self.thread.join(timeout)
        self.check()
        if self.thread.is_alive():
            raise AssertionError(f"the status of {self.job_id} followed through {self.surface} did "
                                 f"not end within {timeout:.0f} s of the job's outcome; it gave "
                                 f"{len(self.received())} messages")

    def received(self):
        with self.lock:
            return list(self.messages)

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def follow_problems(messages, changes, outcome_at_end):
    """What keeps `messages` from being one message for each of `changes`, the `node` records that
    changed a node's state, in order, from a follow that ended once the job had an outcome:
    `outcome_at_end` is the job's outcome when the stream closed, None if it had none. A message's
    own `outcome` is its node's, as area 5.7's push carries it (specs-5.11-v2)."""
    want = [(r["seq"], r["body"].get("node"), r["body"].get("state")) for r in changes]
    seen = [(m.get("seq"), m.get("node"), m.get("state")) if isinstance(m, dict) else (None, None, m)
            for m in messages]
    out = []
    if not want:
        out.append("the log holds no change of a node's state while the status was followed")
    if seen != want:
        out.append(f"the messages are {seen}, not one for each change of a node's state, in order: "
                   f"{want}")
    if outcome_at_end is None:
        out.append("the follow ended before the job had an outcome")
    return out


# --- the surfaces' names


def usage_commands(text):
    """The commands the CLI's usage text names: each first word after `drome `, an option before
    it left out."""
    import re
    return set(re.findall(r"\bdrome (?:\[[^\]]*\] )*([a-z][a-z-]*)", text))


def library_methods(w):
    """The client's public methods: dir(Client) without a leading underscore."""
    return {n for n in dir(w.api.drome.Client) if not n.startswith("_")}


def schedule_digest(w, name, version):
    """The digest drome's read of the schedule lists for `version`, or None."""
    found = [v.get("digest") for v in drome_schedule(w, name).get("versions") or []
             if v.get("version") == version]
    return found[0] if found else None


def assert_approval_answer(w, n, name):
    """The approval a surface answered names the schedule, version `n` and that version's digest,
    as drome's read of the schedule lists it: for steps/outside_approvals.py's "the answer names
    version", whose wording is shared."""
    a = last(w, "approve")
    got = answered(w, a, f"the approval of {name}", "5.12")
    want = schedule_digest(w, name, n)
    problems = []
    if not isinstance(got, dict):
        raise AssertionError(f"{a['surface']} answered {got!r}, not the approval")
    if (got.get("name"), got.get("version")) != (name, n):
        problems.append(f"it names {got.get('name')!r} version {got.get('version')!r}, not {name} version {n}")
    if not want or got.get("digest") != want:
        problems.append(f"its digest is {got.get('digest')!r}, not version {n}'s, {want!r}")
    problems = [f"{a['surface']} answered {json.dumps(got, default=str)[:300]}: {p}" for p in problems]
    assert not problems, "\n".join(problems)
