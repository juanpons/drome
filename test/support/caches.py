# SPDX-License-Identifier: Apache-2.0
"""Area 6.3's support: caches per project (BEHAVIOUR-SPECS.md, 6.3; ARCHITECTURE.md, "drome's API,
from area 6.3").

- **tg and srv are tm with its prefix cache on** (doubles/tm.py, doubles/control.py tg()): it keys
  on the request's messages, a block each, rooted in `cache_salt`, records for each request
  whether it hit, and keeps a bare cache beside it, keyed on the messages without drome's marker
  or salt, which shows that a request that did not hit carried the same prefix. Each is a Model the
  owner declares into `shared`, as every model of the harness is from area 6.1, with a window so
  large that no node's request is ever pruned; `tg` with `cache` omitted, so the salt, and `srv`
  once per row of BS-280, with the `supports` its row names.
- **The projects `pa` and `pb`** are declared by the owner alone (support/projects.py), when a step
  first names them.
- **A job of this area** is one agent node, `n1`, on the server, whose instructions and task are
  the scenario's given prefix, the same for every job of it; its project is its
  `metadata.project`. A job is run to its end before the next one starts, except BS-229's probes,
  which run together.
- **Which request is whose** is read from the request's `user`, the attempt drome names in it
  (ARCHITECTURE.md, "Every model request names its attempt"), and the attempts each job's log
  records; never from the order requests arrive in, since a saturated tg serves its own beside.
- **A hit on another project's entry** is one where a block it matched was first stored by a
  request from a job outside its project, which tg records of each block (ARCHITECTURE.md, "A
  hit's owner"); a hit on blocks its own project's requests stored is reuse within it (FS-310).
- **A project's scope** is `cacheScope` in what `project(name)` answers; **the step a server got**
  is `cacheStep` in what `object("Model", name)` answers, and `cache` in each intent record of a
  request to it.
- **The 1,000 probes of BS-229** are the model requests of PROBE_JOBS jobs in `pb`, each an agent
  that calls `probe-reads` PROBE_CALLS times, with arguments never twice the same, before its final
  answer: one request per call and one for the answer. Spread over jobs that run together, no
  request carries more than PROBE_CALLS rounds of history, and the run takes minutes, not an hour.
- **BS-392's request fitted at its budget** (fixes-4, issue #143; ARCHITECTURE.md, "drome's API, for
  issue #143") is tm's third step request, after two calls to `probe-reads`. The first result is
  FIRST_RESULT bytes. The second call is held by the tool (doubles/probe.py, `hold`) until its
  result is sized from what tm received: the first two requests' difference, less the first result,
  is what a call and its result add beside the result's text; what the cache step added is what
  drome's `cache::unmarked` takes out of the second request (unmarked_bytes). The second result is
  then sized so that the third request, without the step's additions, is FIT_TARGET bytes, 7999
  tokens: within the budget by drome's count before the fix, so it is not pruned, and over it once
  the step's additions, 32 bytes or more, are counted. Every request is in the job's own project,
  `default` unless its admitted record names another.
"""
import base64
import json
import secrets
import threading
import time

from doubles import control
from doubles import tm
from support import projects as pj
from support.records import Log

PROJECTS = ("pa", "pb")
TG = "tg"
WINDOW = 1_000_000          # a server's window, in tokens: no request of this area is ever pruned
REPORTER = "probe-reads"    # the tool BS-229's probes call
PROBE_JOBS = 5
PROBE_CALLS = 199           # each probe job's calls: with its final answer, 200 requests a job
PROBE_WAIT = 1200.0         # the longest BS-229's probe jobs are waited for, together
WORKERS, PACE = 8, 0.02     # tg's own requests while saturated: how many at once, and their pace
SATURATED_SERVED = 50       # how many of its own tg must have served before it counts as busy
LOAD_RECORD = b"load: saturated"  # what BS-229's report carries (#56)

# BS-280: what a row says the server supports, as the Model's `cache.supports`; the step drome
# then applies, as `cacheStep` names it.
SUPPORTS = {"a cache namespace": ["namespace"], "no namespace, but a prefix": ["prefix"],
            "neither": []}
STEP = {"a cache namespace": "namespace", "no namespace, but a prefix": "salt",
        "neither": "none"}
APPLIED = {"the project as its namespace": "namespace",
           "a salt of the project at the front": "salt", "no reuse of its cache": "none"}
MARKER = "drome-cache-scope: "

# BS-392: the budget, the first result, and what the third request is sized to without the step's
# additions: 23997 bytes, 7999 tokens, so that a framing a few bytes other than measured still
# leaves it within 3 tokens of the budget and within it.
FIT_BUDGET = 8000
FIT_TARGET = FIT_BUDGET * 3 - 3
FIRST_RESULT = 3000
FIT_WAIT = 120.0   # the longest the sizing waits for the held second call
FIT_CALL = 2       # the call whose result is sized: `q` in its arguments


def state(w):
    return w.cache


def project(w, name):
    """The project `name`, of the owner alone, declared the first time a step names it."""
    if name not in PROJECTS:
        raise AssertionError(f"the scenario has no project {name}: {', '.join(PROJECTS)}")
    pj.require(w)
    if name in w.project_specs:
        return
    got = pj.set_project(w, name, as_owner_only=True)
    if got is not None and got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the Project {name} {got.get('outcome')!r}: "
                             f"{got.get('reasons')}")


def prefix(w):
    """The scenario's given prefix: the instructions and the task of every job it runs, made once."""
    s = state(w)
    if "prefix" not in s:
        nonce = secrets.token_hex(8)
        s["prefix"] = {"instructions": f"The given prefix of a behaviour test of drome, {nonce}: "
                                       "answer when asked, calling the tools you are told to.",
                       "task": f"The same task for every job of the scenario, {nonce}."}
    return s["prefix"]


def server(w, name, supports=None):
    """`name`, a tm with its prefix cache on, registered as a Model into `shared` with a window no
    request reaches; with `supports`, its manifest's `cache` says what the server supports, and
    without, it has none. It answers every request at once with its final answer, until a step
    scripts it otherwise."""
    w.api  # noqa: B018
    if name not in w.doubles:
        w.doubles[name] = control.tg()
        w.models.append(name)
    w.windows[name] = WINDOW
    if supports is not None:
        w.caches[name] = {"supports": list(supports)}
    w.apply([w.model_manifest(name)])
    script(w, name, calls=0)
    return w.doubles[name]


def script(w, name, calls):
    """`name` answers a request with fewer than `calls` assistant messages behind it with a call to
    REPORTER, its arguments never twice the same, and any other with its final answer."""
    steps = [{"call": {"name": REPORTER, "arguments": {"q": i}}} for i in range(1, calls + 1)]
    w.doubles[name].control("script", {"steps": steps, "by": "assistant", "final": f"output of {name}",
                                       "cycle": False, "numbered": False, "routes": []})


def node(w, model, tools=()):
    p = prefix(w)
    return {"model": model, "tools": list(tools), "instructions": p["instructions"],
            "task": p["task"]}


def submit(w, name, project_name, model, tools=()):
    """The job `name`, declared into `project_name` by the owner; drome must admit it."""
    project(w, project_name)
    got = pj.submit(w, pj.OWNER, name, project_name, node(w, model, tools), model=model)
    if not got.get("job"):
        raise AssertionError(f"drome answered the job {name} in {project_name} "
                             f"{got.get('outcome')!r}, with the reasons {got.get('reasons')!r}; the "
                             "scenario needs it admitted")
    state(w).setdefault("jobs", []).append(name)
    state(w).setdefault("projects", {})[name] = project_name
    return got


def run(w, name, project_name, model):
    """The job `name`, in `project_name`, on `model`, run to its end; it must have sent `model` a
    request."""
    submit(w, name, project_name, model)
    pj.ended(w, name)
    if not requests_of(w, model, name):
        raise AssertionError(f"{model} received no request from {name}, the job in "
                             f"{project_name}: {summary(w, model)}")


def attempts(w, name):
    return {a.get("attempt") for a in pj.log_of(w, name).attempts_of(pj.NODE)} - {None}


def requests_of(w, model, *names):
    """What `model` received from the jobs `names`: the requests whose `user` is one of their
    attempts."""
    ids = set()
    for name in names:
        ids |= attempts(w, name)
    return [e for e in w.doubles[model].received() if (e.get("body") or {}).get("user") in ids]


def summary(w, model):
    """What `model` received, in short, for a message."""
    got = w.doubles[model].received()
    users = sorted({(e.get("body") or {}).get("user") for e in got}, key=str)
    return f"{len(got)} requests, from the attempts {users[:10]}"


def hits(entries):
    """The requests that hit, as (request, how many blocks); each must say whether it hit."""
    for e in entries:
        if "cached" not in e:
            raise AssertionError(f"request {e.get('n')} has no cache record: tg's cache is off")
    return [(e["n"], e["hit"]) for e in entries if e["cached"]]


def foreign_hits(w, model, entries, project_name):
    """The requests of `entries` that hit a block first stored by a request from outside
    `project_name`, as (request, [(the request that stored it, its job's project)]). A block stored
    by tg's own requests, or by a request of no job of the scenario, is outside it."""
    hits(entries)
    whose = {}
    for name, p in state(w).get("projects", {}).items():
        for a in attempts(w, name):
            whose[a] = p
    users = {e["n"]: (e.get("body") or {}).get("user") for e in w.doubles[model].received()}
    out = []
    for e in entries:
        if not e["cached"]:
            continue
        if "owners" not in e:
            raise AssertionError(f"request {e['n']} records no owner of the blocks it hit")
        foreign = {(o, whose.get(users.get(o), "no job of the scenario")) for o in e["owners"]}
        foreign = sorted(((o, p) for o, p in foreign if p != project_name), key=str)
        if foreign:
            out.append((e["n"], foreign))
    return out


def same_prefix(entries, what):
    """Each request carried the scenario's prefix, as an earlier one had: the bare cache, blind to
    drome's marker and salt, holds its first block. Otherwise the scenario showed nothing."""
    missing = [e["n"] for e in entries if not e.get("bare")]
    assert not missing, (f"requests {missing[:10]} {what} did not carry the prefix an earlier request "
                         "did, even past drome's cache marker and salt; the scenario sent no same "
                         "prefix, so that no hit would show nothing")


# --- what drome says of projects and servers


def scope(w, name):
    """The project's `cacheScope`, as `project(name)` answers it: 16 hex characters."""
    got = pj.project_answer(w, name)
    value = got.get("cacheScope") if isinstance(got, dict) else None
    if value is None:
        raise AssertionError(f"not implemented: project({name}) answers no cacheScope: {got!r}")
    assert isinstance(value, str) and len(value) == 16 and all(c in "0123456789abcdef" for c in value), (
        f"project({name}) answers the cacheScope {value!r}, not 16 hex characters")
    return value


def scopes(w):
    """The scope of every project drome holds."""
    got = w.api.projects()
    names = []
    for p in got.get("projects", got) if isinstance(got, dict) else got or []:
        n = p.get("name") if isinstance(p, dict) else p
        if isinstance(n, str):
            names.append(n)
    return {n: scope(w, n) for n in names}


def cache_step(w, model):
    """`cacheStep` of the Model, as `object("Model", model)` answers it."""
    got = w.api.object("Model", model)
    if not isinstance(got, dict) or "cacheStep" not in got:
        raise AssertionError(f"not implemented: object(Model, {model}) answers no cacheStep: {got!r}")
    return got["cacheStep"]


def intents(w, model, name):
    """The intent records of the requests the job `name` sent `model`."""
    return Log(w.api.view(job=pj.job_of(w, name)["job"], show="log")["records"]).intents(target=model, target_kind="model")


def text(message):
    c = (message or {}).get("content")
    if isinstance(c, list):
        return "".join(p.get("text", "") for p in c if isinstance(p, dict))
    return c if isinstance(c, str) else ""


def marker_of(entry):
    """The scope of drome's cache marker, if the request's first message begins with one, else
    None: that message's whole content, or, from issue #111, the first line of the one system
    message (doubles/tm.py, scope_of)."""
    msgs = (entry.get("body") or {}).get("messages") or []
    return tm.scope_of(msgs[0]) if msgs else None


def check_carries(w, server, entries, applied, project_name):
    """Every request in `entries` carries the step `applied` names for `project_name` (BS-280,
    BS-392): `cache_salt` its scope and its messages untouched; the marker of its scope first; or
    a marker of a scope no project has, new for every request, with `cache_prompt` false."""
    if applied not in APPLIED:
        raise AssertionError(f"no such step {applied!r}: {sorted(APPLIED)}")
    assert entries, f"{server} received no request from the scenario's job"
    scope_of_project = scope(w, project_name)
    for e in entries:
        body, marker = e.get("body") or {}, marker_of(e)
        what = f"request {e['n']} to {server}"
        if APPLIED[applied] == "namespace":
            assert body.get("cache_salt") == scope_of_project, (
                f"{what} carries cache_salt {body.get('cache_salt')!r}, not {project_name}'s scope "
                f"{scope_of_project}")
            assert marker is None, f"{what} begins with a cache marker {marker!r}; its messages are untouched"
        elif APPLIED[applied] == "salt":
            assert marker == scope_of_project, (
                f"{what} begins with {(body.get('messages') or [None])[0]!r}, not the system message "
                f"{MARKER}{scope_of_project}, {project_name}'s scope")
        else:
            others = scopes(w)
            assert marker is not None, (
                f"{what} begins with {(body.get('messages') or [None])[0]!r}, not a cache marker "
                "of a scope of its own")
            assert marker not in others.values(), (
                f"{what} carries the scope {marker}, which is a project's: {others}")
            assert body.get("cache_prompt") is False, (
                f"{what} carries cache_prompt {body.get('cache_prompt')!r}, not false")
    if APPLIED[applied] == "none":
        markers = [marker_of(e) for e in entries]
        assert len(set(markers)) == len(markers), (
            f"the requests to {server} share a scope, {markers}: it is new for every request")


def job_project(w):
    """The project of the scenario's own job: `project` in its admitted record, `default` when the
    record names none (ARCHITECTURE.md, "drome's API, from area 6.1")."""
    admitted = Log(w.api.view(job=w.job_id, show="log")["records"]).kind("admitted")
    if not admitted:
        raise AssertionError(f"the log of {w.job_name} holds no admitted record")
    return admitted[0]["body"].get("project") or "default"


# --- BS-392: a request fitted at its budget, with what its cache step adds


def tokens(size):
    """A request of `size` bytes in tokens, as drome and the gateway count them: one per 3 bytes,
    rounded up."""
    return -(-size // 3)


def canonical(value):
    """JSON as drome writes a request's body: keys sorted, no insignificant space (code's canon)."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def unmarked(body):
    """The body without what a cache step added, as drome's `cache::unmarked` takes it out:
    `cache_salt` and `cache_prompt`, and a marker that begins the first system message — its line
    and the blank line after it, or the whole message when it holds the marker alone."""
    body = json.loads(json.dumps(body))
    body.pop("cache_salt", None)
    body.pop("cache_prompt", None)
    msgs = body.get("messages") or []
    first = msgs[0] if msgs else None
    if (isinstance(first, dict) and first.get("role") == "system"
            and isinstance(first.get("content"), str) and first["content"].startswith(MARKER)):
        rest = first["content"].split("\n\n", 1)
        if len(rest) == 2:
            first["content"] = rest[1]
        else:
            msgs.pop(0)
    return body


def unmarked_bytes(raw):
    """The size of the request whose bytes are `raw`, less what its cache step added: what drome
    counted when it fitted the request, before the fix of issue #143."""
    body = json.loads(raw)
    return len(raw) - (len(canonical(body)) - len(canonical(unmarked(body))))


def raw_of(entry):
    if "raw" not in entry:
        raise AssertionError(f"tm kept no bytes of request {entry.get('n')}")
    return base64.b64decode(entry["raw"])


def second_result_size(first, second, first_result=FIRST_RESULT, target=FIT_TARGET):
    """The size of the second result that makes the third request `target` bytes without the
    step's additions, from the raw bytes of the first two requests."""
    framing = len(second) - len(first) - first_result
    added = len(second) - unmarked_bytes(second)
    return target + added - len(second) - framing, {"framing": framing, "added": added,
                                                     "first": len(first), "second": len(second)}


class FitAtBudget:
    """Sizes the second result of BS-392's node while the job runs (module docstring): holds the
    call FIT_CALL to `tool`, waits for it, reads the two requests `model` received, scripts the
    result and lets the call go. What it found, or what went wrong, is kept for the Then steps."""

    def __init__(self, w, model, tool):
        self.w, self.model, self.tool = w, model, tool
        self.match = {"q": FIT_CALL}
        self.sized = None
        self.error = None
        self._stop = threading.Event()
        w.doubles[tool].control("hold", {"match": self.match})
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _held(self):
        return any((e.get("arguments") or {}).get("q") == FIT_CALL
                   for e in self.w.doubles[self.tool].received())

    def _run(self):
        probe = self.w.doubles[self.tool]
        try:
            deadline = time.time() + FIT_WAIT
            while not self._held():
                if self._stop.is_set():
                    return
                if time.time() > deadline:
                    raise TimeoutError(f"{self.tool} received no call {FIT_CALL} in {FIT_WAIT:.0f} s")
                time.sleep(0.05)
            got = self.w.doubles[self.model].received()
            if len(got) < 2:
                raise AssertionError(f"{self.model} had received {len(got)} requests when call "
                                     f"{FIT_CALL} reached {self.tool}, not 2")
            size, found = second_result_size(raw_of(got[0]), raw_of(got[1]))
            if size < 1:
                raise AssertionError(f"the second request is already {found['second']} bytes: no "
                                     f"result can bring the third to {FIT_TARGET}: {found}")
            probe.control("answer", {"match": self.match,
                                     "results": [filler(f"result {FIT_CALL} ", size)]})
            self.sized = dict(found, result=size)
        except Exception as e:  # noqa: BLE001 - kept for the Then step, which fails on it
            self.error = f"{type(e).__name__}: {e}"
        finally:
            try:
                probe.control("release", {"match": self.match})
            except Exception:  # noqa: BLE001 - a double gone is found by what follows
                pass

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=5)

    def check(self):
        """The second result was sized and the call let go: else what the scenario asserts was
        never set up."""
        self._thread.join(timeout=FIT_WAIT)
        if self.error:
            raise AssertionError(f"BS-392's second result could not be sized: {self.error}")
        if self.sized is None:
            raise AssertionError(f"BS-392's second result was never sized: {self.tool} received no "
                                 f"call {FIT_CALL}")
        return self.sized


def filler(prefix, size):
    """ASCII text of exactly `size` bytes beginning with `prefix`, nothing in it escaped
    (support/context.py, filler)."""
    from support.context import filler as fill
    return fill(prefix, size)


def wait_busy(w, model, served=SATURATED_SERVED, timeout=60.0):
    """Until `model` has served `served` requests of its own since it was saturated."""
    deadline = time.time() + timeout
    while True:
        load = w.doubles[model].control("load")
        if load["served"] >= served and load["busy"] >= 1:
            return load
        if time.time() > deadline:
            raise AssertionError(f"{model} was saturated and served {load['served']} requests of "
                                 f"its own in {timeout:.0f} s: {load}")
        time.sleep(0.1)
