# SPDX-License-Identifier: Apache-2.0
"""Area 11.4's support: a server drome keeps (BEHAVIOUR-SPECS.md, 11.4; ARCHITECTURE.md, "A server drome
keeps (area 11.4)"). What the section shares is support/plugins.py.

- **A step that needs this area fails as not implemented** until drome's build lists area 11.4:
  each Given that sets something up and each When, before anything is sent.
- **"A kept Tool"** is the started test tool (doubles/mcptool.c) in an image of the scenario's
  own, listing the one call `read`, of class `reads`, which declares its description and its
  parameters, so that an apply reads no `tools/list`; its `server` declares `keep: true` and, unless
  the scenario is about a Tool with no state, 16 MiB of state, where its server keeps its journal:
  a line at each start and at each request (support/plugins.py). **"Its server was started n
  times"** is the starts that journal counts, the server's own record; **"a unit of the Tool"** is
  a container of its image whose task runs, read from containerd.
- **A node that calls it** is the one program node of a job of its own, `j-<label>`, granted the
  call it makes: it posts `{"tool": "<tool>.read", "arguments"}` to `/v1/tool/call` and
  reports the answer whole (support/ext_tools.py). It declares no transient retry, so that a
  call that fails ends its node with that attempt. "The call was answered" is an answer holding
  the test tool's `record` that is no error. No job's decision is held (World.hold_contract), so
  that a job whose node has ended finishes, and a Tool no unfinished job names can be deleted
  (FS-846) and its earlier version's server stopped (FS-915).
- **"The attempt failed with class … and the reason …"** reads the first failed attempt of that
  node in its job's log, as section 10's steps read one (support/ext_tools.py).
- **Time.** A kept server that ends is started again in real time, within 10 seconds (FS-909), and
  one that exits 2 seconds after every start has ended 5 times within about a minute: the steps
  wait for what the journal counts and for what `kept` reads, never for a fixed time, but for
  BS-899's 15 seconds and for the further wait that shows "no more".
- **drome "stopped and started"** is its process stopped, the units of the Tool's image read from
  containerd two seconds later, and the same command started over the same state.
- **BS-904's host** is area 7.6's `h1` with one GPU of kind `g1` (support/gpu_probes.py); the kept
  Tool's image and the job's are labelled with a probe that passes. Its program node waits on
  drome's clock: once it is recorded waiting, the test clock moves past its wait. Past it the node
  blocks with a question naming the GPU, as area 7.3 has it (FS-337; FS-913 as specs-11-v2 reads
  it), and its program never started. The kept Tool declares no wait: a kept Tool asks none.
- **BS-906's held job** is a program that polls the gate (support/policies.py) before its call and
  again after it. Each version has an image of its own; "the server of version 1" is one whose
  `record` says it started before version 2 was applied.
- **BS-909's image** has a name of the scenario's own, removed when the scenario ends; replacing
  it imports other content under that name (doubles/images.py).
"""
import json
import time

from doubles import images
from support import ext_tools as xt
from support import listings as li
from support import outputs as op
from support import plugins as pl
from support import programs
from support.records import Log, written
from support.world import REPORTER, RUNNING

AREA = "11.4"
TOOL = "kept"
CALL = "read"
STATE_MIB = 16
WAIT = 120.0
RESTART_WAIT = 30.0       # the longest a kept server is waited for to be started again (FS-909: 10 s)
DOWN_WAIT = 180.0         # the longest a server that keeps ending is waited for to be left stopped
NO_MORE = 15.0            # a further wait, longer than FS-909's 10 seconds, that shows no start after the fifth
STOPPED_LOOK = 2.0        # how long after drome's stop the units of the Tool are read
FINAL = li.FINAL


def state(w):
    s = pl.state(w).setdefault("kept", {})
    if not s:
        s.update(name=TOOL, images=[], docs=[], calls={}, order=[])
    return s


def setup(w):
    """What every scenario of the area needs first: the area built, and no job's decision held."""
    pl.require(w, AREA)
    w.hold_contract = False
    return state(w)


# --- the Tool


def kept_spec(image, keep=True, state_mib=STATE_MIB, state_key=None, resources=None, **server_part):
    """The spec of a kept Tool on `image`, listing `read`."""
    spec = pl.started_spec(image, pl.declared([CALL]), keep=keep, state_mib=state_mib,
                           resources=resources, **server_part)
    if state_key:
        spec["server"]["stateKey"] = list(state_key)
    return spec


def endpoint_with_server(endpoint, image):
    """BS-895's third row: an endpoint Tool that also names a server declaring `keep`."""
    return {"endpoint": endpoint, "server": {"image": image, "command": list(pl.COMMAND_LINE), "keep": True},
            "calls": pl.declared([CALL])}


def image(w, options=None, **kw):
    """An image of the scenario's own for the kept Tool, listing `read`, doing what `options` say."""
    got = pl.tool_image(w, options, tools=[CALL], **kw)
    state(w)["images"].append(got)
    return got


def manifest(w, image_name, name=None, **kw):
    s = state(w)
    s["name"] = name or s["name"]
    doc = pl.tool_manifest(w, s["name"], kept_spec(image_name, **kw))
    return doc


def applied(w, options=None, name=None, labels=None, **kw):
    """A kept Tool, applied by the owner: its image."""
    s = setup(w)
    img = image(w, options, labels=labels)
    doc = manifest(w, img, name, **kw)
    pl.registered(w, doc, AREA)
    s["docs"].append(doc)
    return img


def submitted(w, doc):
    """A Tool the owner applies, whatever drome answers: its entry (support/tool_defs.py)."""
    s = state(w)
    s["sent"] = doc
    return pl.apply(w, doc)


def tool_name(w):
    return state(w)["name"]


def project_of(w):
    docs = state(w)["docs"]
    return docs[-1]["metadata"].get("project") if docs else None


def kept_of(obj):
    """`kept` of a Tool object, at its top or in its spec, or None."""
    for where in (obj, obj.get("spec") if isinstance(obj.get("spec"), dict) else {}):
        if isinstance(where.get("kept"), dict):
            return where["kept"]
    return None


def read_kept(w, version=None):
    """(the object, its `kept`) as the owner reads the Tool."""
    obj = pl.read_tool(w, tool_name(w), version)
    return obj, kept_of(obj)


def kept_problems(kept, want_state, want_starts):
    if not isinstance(kept, dict):
        return [f"it reads with no kept: {kept!r}"]
    out = []
    if kept.get("state") != want_state:
        out.append(f"its state reads {kept.get('state')!r}, not {want_state}")
    if kept.get("starts") != want_starts:
        out.append(f"its starts read {kept.get('starts')!r}, not {want_starts}")
    try:
        li.moment(kept.get("since"))
    except AssertionError:
        out.append(f"its since reads {kept.get('since')!r}, not a time")
    return out


def wait_starts(w, count, timeout=RESTART_WAIT):
    """The starts the journal counts, read until there are `count` of them or `timeout` has passed."""
    deadline = time.time() + timeout
    while True:
        got = pl.journal_starts(w)
        if len(got) >= count or time.time() >= deadline:
            return got
        time.sleep(0.5)


def left_stopped(w, n):
    """Waits until the Tool's server has ended `n` times and is left stopped: the journal counts
    `n` starts and the Tool reads `down`."""
    def found():
        if len(pl.journal_starts(w)) < n:
            return None
        _, kept = read_kept(w)
        return kept if isinstance(kept, dict) and kept.get("state") == "down" else None
    try:
        return w.wait_for(f"the server of {tool_name(w)} left stopped after {n} ends", found, DOWN_WAIT)
    except AssertionError as e:
        raise AssertionError(f"{e}; its journal counts the starts {pl.journal_starts(w)}") from None


class Removal:
    """Removes the images of the scenario's own names when the scenario ends (World.watchers)."""

    def __init__(self):
        self.names = []

    def stop(self):
        for name in self.names:
            images.remove(name)


def own_image_name(w):
    """An image name of the scenario's own, removed once the scenario ends."""
    s = state(w)
    if "removal" not in s:
        s["removal"] = Removal()
        w.watchers.append(s["removal"])
    name = f"docker.io/drome-test/kept-{programs.nonce()[:12]}:1"
    s["removal"].names.append(name)
    return name


# --- a node that calls the Tool


def gate_loop(label):
    return (f"while :; do {programs.gate_poll(label)}; "
            f'case "$r" in *{programs.GATE_WAIT}*) sleep 0.5;; *) break;; esac; done')


def caller_spec(node, tool, arguments, image_name, call=CALL, gates=None):
    """A program node that calls `tool`.`call` once with `arguments` and reports the answer; with
    `gates`, (before, after), it polls the gate under each of those names around the call."""
    reference = f"{tool}.{call}"
    if gates:
        script = "; ".join(["cd /tmp", gate_loop(gates[0]), xt.call_line(node, 1, reference, arguments),
                            gate_loop(gates[1]), op.hand_over(f"output of {node} {programs.nonce()}")])
    else:
        script = xt.calls_script(node, [(reference, arguments)])
    tools = [reference, REPORTER] + ([programs.GATE] if gates else [])
    return {"program": {"image": image_name, "script": script}, "tools": tools,
            "recovery": {"transient": {"retries": 0}}}


def job_doc(w, label, spec):
    return w.job_doc(f"j-{label}", [(f"n-{label}", spec)])


def call(w, label, wait=True, gates=None, call_name=CALL, tool=None):
    """A job of its own whose one node calls the Tool: {"label", "job", "node", "id"}, kept under
    its label and as the scenario's last call."""
    pl.require(w, AREA)
    s = state(w)
    w.ensure_reporter()
    node = f"n-{label}"
    marker = f"{label}-{programs.nonce()}"
    spec = caller_spec(node, tool or s["name"], {"id": marker}, xt.program_image(), call_name, gates)
    got = w.apply([job_doc(w, label, spec)])[0]
    if not got.get("job"):
        raise AssertionError(f"apply() admitted j-{label} and gave no id: {got}")
    w.helper_jobs.append(got["job"])
    c = {"label": label, "job": got["job"], "node": node, "id": marker}
    s["calls"][label] = c
    s["order"].append(label)
    pl.note_call(w, lambda: answered_problems(w, c), lambda cls, code, holds: failure_problems(w, c, cls, code, holds))
    if wait:
        wait_ended(w, c)
    return c


def the_call(w, label):
    got = state(w)["calls"].get(label)
    if got is None:
        raise AssertionError(f"the scenario made no call {label}: {sorted(state(w)['calls'])}")
    return got


def node_state(w, c):
    info = ((w.api.view(job=c["job"], show="state") or {}).get("nodes") or {}).get(c["node"]) or {}
    return info.get("state")


def wait_ended(w, c, timeout=WAIT):
    """Waits until the call's node is no longer admitted or running: its state, or None if it
    still is; what became of it is the Then steps' to say."""
    try:
        return w.wait_for(f"the end of {c['node']}",
                          lambda: (lambda st: st if st is not None and st not in RUNNING else None)(node_state(w, c)),
                          timeout)
    except AssertionError:
        return None


def job_state(w, c):
    got = w.api.view(job=c["job"], show="state") or {}
    return got.get("state")


def wait_finished(w, c, timeout=WAIT):
    """Waits until the call's job has finished: its state, or None if it has not."""
    try:
        return w.wait_for(f"the end of the job of {c['node']}",
                          lambda: (lambda st: st if st in FINAL else None)(job_state(w, c)), timeout)
    except AssertionError:
        return None


def wait_reported(w, c, timeout=WAIT):
    """Waits until the call's node has reported its answer."""
    return w.wait_for(f"{c['node']} reporting its call's answer", lambda: xt.answers(w, c["node"]).get(1), timeout)


def log_of(w, c):
    return Log(w.api.view(job=c["job"], show="log")["records"])


def story(w, c):
    try:
        log = log_of(w, c)
        ended = [r["body"] for r in log.kind("attempt-ended")]
        return f"{c['node']} is {node_state(w, c)!r}; its attempts ended {json.dumps(ended)[:1200]}"
    except Exception as e:  # noqa: BLE001 - only a story for a failure already found
        return f"what became of {c['node']} could not be read: {e}"


def answer_of(w, c):
    return xt.answers(w, c["node"]).get(1)


def is_error(answer):
    raw = (answer or {}).get("raw") or ""
    return '"isError":true' in raw.replace(" ", "")


def record_of(w, c):
    """The test tool's `record` in the call's answer, or None."""
    a = answer_of(w, c)
    return ((a or {}).get("payload") or {}).get("record")


def answered_problems(w, c):
    """What keeps the call from having been answered with a result of the test tool's that is no
    error and holds what the node sent."""
    wait_ended(w, c, 5)
    a = answer_of(w, c)
    if a is None:
        return [f"{c['node']} reported no answer to its call; {story(w, c)}"]
    p = a.get("payload")
    if not isinstance(p, dict) or not isinstance(p.get("record"), dict):
        return [f"the answer to the call of {c['node']} holds nothing of the test tool's: {a['raw'][:500]!r}; "
                f"{story(w, c)}"]
    out = []
    if is_error(a):
        out.append(f"the answer is an error: {a['raw'][:500]!r}")
    if (p.get("arguments") or {}).get("id") != c["id"]:
        out.append(f"the answer holds the arguments {p.get('arguments')!r}, not the node's own id {c['id']}")
    return out


def failed_attempt(w, c, timeout=WAIT):
    """(attempt, its attempt-ended body, its reason's text) of the first failed attempt of the
    call's node."""
    def found():
        log = log_of(w, c)
        mine = [a.get("attempt") for a in log.attempts_of(c["node"])]
        for r in log.kind("attempt-ended"):
            if r["body"].get("attempt") in mine and r["body"].get("outcome") == "failed":
                return r
        return None
    try:
        r = w.wait_for(f"a failed attempt of {c['node']}", found, timeout)
    except AssertionError as e:
        raise AssertionError(f"{e}; {story(w, c)}; it was answered "
                             f"{((answer_of(w, c) or {}).get('raw') or '')[:300]!r}") from None
    body = r["body"]
    try:
        reason = written(w.api, {"kind": "attempt-ended", "body": body, "seq": r.get("seq")}).get("reason")
    except AssertionError:
        reason = None
    return body.get("attempt"), body, reason_text(reason, body)


def reason_text(reason, body):
    return (reason if isinstance(reason, str) else json.dumps(reason)) + "\n" + json.dumps(body)


def class_problems(attempt, body, text, cls, code=None, holds=()):
    """What keeps a failed attempt from having that class and a reason holding `code` and, beside
    it, each of `holds`."""
    problems = []
    if body.get("class") != cls:
        problems.append(f"the attempt {attempt} failed with class {body.get('class')!r}, not {cls}")
    if code and code not in text:
        problems.append(f"its reason does not hold {code}")
    rest = text.replace(code, "") if code else text
    problems += [f"its reason does not hold {h!r}" for h in holds if str(h) not in rest]
    if problems:
        problems.append(f"it says {text[:600]!r}")
    return problems


def failure_problems(w, c, cls, code=None, holds=()):
    return class_problems(*failed_attempt(w, c), cls, code, holds)


# --- drome stopped and started


def restart(w):
    """drome stopped and started over the same state: the units of the Tool's images that ran
    STOPPED_LOOK seconds after it stopped."""
    w.drome.stop()
    time.sleep(STOPPED_LOOK)
    ran = [u for img in state(w)["images"] for u in pl.running_units(img, kind="kept")]
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w._api = None
    w.drome.start()
    w.first_answer_of(lambda api: api.raw.build())
    state(w)["ran while stopped"] = ran
    return ran


# --- deleting


def delete(w):
    """The owner's delete of the Tool, through the API: what it answered."""
    got = li.delete_object(w, pl.OWNER, li.API, "Tool", tool_name(w), project_of(w))
    state(w)["delete"] = got
    return got


def deleted(w):
    got = delete(w)
    if got["refused"]:
        raise AssertionError(f"the delete of the Tool {tool_name(w)} was refused: {li.text_of(got)[:500]}")
    return got


# --- BS-906: which version's server answered


def version_problems(held_record, new_record, applied_ms):
    """What keeps the held job's call from having reached a server started before version 2 was
    applied, at `applied_ms` on the wall clock, and the new job's one started after."""
    out = []
    for what, rec in (("the held job's", held_record), ("the new job's", new_record)):
        if not isinstance(rec, dict) or not isinstance(rec.get("startedMs"), (int, float)):
            out.append(f"{what} call was answered with no record of its server's start: {rec!r}")
    if out:
        return out
    if held_record["startedMs"] >= applied_ms:
        out.append(f"the held job's call reached a server started at {held_record['startedMs']}, not before "
                   f"version 2 was applied at {applied_ms:.0f}")
    if new_record["startedMs"] < applied_ms:
        out.append(f"the new job's call reached a server started at {new_record['startedMs']}, before version 2 "
                   f"was applied at {applied_ms:.0f}")
    if held_record.get("start") == new_record.get("start"):
        out.append(f"both calls reached the one start {held_record.get('start')}")
    return out


def lines_problems(records, want):
    """What keeps the answers' `lines` from being `want`, in order."""
    got = [(r or {}).get("lines") for r in records]
    return [] if got == list(want) else [f"the answers hold {got} lines, not {list(want)}"]

