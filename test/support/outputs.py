# SPDX-License-Identifier: Apache-2.0
"""Areas 2.6 and 2.7's support: a node's several outputs, and a node that amends its last output
(BEHAVIOUR-SPECS.md, 2.6 and 2.7; ARCHITECTURE.md, "drome's API, from area 2.6" and "from area 2.7").

- **A step that needs these areas fails as not implemented** until drome's build lists them: area
  2.6 for named outputs, area 2.7 for `amend`; each Given that declares one, and each When, before
  anything is sent.
- **Every agent node is on the test model `tm`, with a script of its own.** Its instructions end
  with a text of its own, "drome-test-route <node> <nonce>", and tm answers the requests holding it
  by that route's steps, counted by request across the node's attempts (doubles/tm.py, "routes"),
  so that the first attempt's steps are followed by the second's. A request is the node's when tm
  recorded it under that route, and an attempt's when its `user` names the attempt (ARCHITECTURE.md,
  "drome's API, from area 3.1"), else the attempt the log had started last when it arrived.
- **A script grows as the scenario says what happens.** Each When adds its steps and ends the
  script with a wait of its own (tm's `{"wait": name}`), which holds the node's next request until
  the next When replaces the wait with what comes next and releases it: tm chooses a step once a
  wait is released, so the request then gets the new step. A node no When scripts follows a default
  script, set as the job is applied: an agent declaring outputs writes each file (with a sandbox)
  and publishes each, then answers; any other answers at once.
- **A consumer the scenario says complains** waits at its first request from the start, since it
  can complain only once the test knows the digest of what it read: the Given that introduces it
  reads the scenario's later steps for "<node> complains". "Complains" scripts its call of
  `drome_complain` about that input, `{"input": <digest>, "reason": <a reason with a marker>}`,
  then lets it go; its later attempts answer at once (FS-150 to FS-152).
- **"The sandbox Tool"** is `sbx`, a sandbox Tool running each call's `script` with /bin/sh in
  `sandbox:1` (doubles/images.py), as area 1.13's `py` does: in the sandbox unit's working directory,
  which lasts the attempt. "Writes <path> holding <M>" is one call writing the marker's value there,
  making its folder; a path the scenario does not name for an output declared at none is
  `out/<name>.jsonl`.
- **"Publishes"** is the test model calling `drome_publish` with `{"name"}`, and `{"content"}` too
  on a node with no sandbox; each call has an id of the test's, by which its result is found in the
  node's next request, as the model saw it.
- **A program node** writes its named outputs' files in `/tmp`, the unit's one writable folder
  (ARCHITECTURE.md, "drome's API, from area 7.4"), and runs `drome-output` with `/run/drome/bin`
  first on its PATH, then hands over its final answer as a JSON string with `POST /v1/output`.
  BS-644's program reports each `drome-output`'s exit status and what it wrote through REPORTER.
- **"What n1 reads"** of an output is the artifact whose digest `GET /v0/jobs/<job>` gives the
  output of its producer, which a `read` record of one of n1's attempts must name.
- **A node's last outputs** are read in the first request of its new attempt by drome's lines:
  "drome: your last output <name>, <digest>:" with the content after it, or "drome: your last
  output <name> is <digest>; read it with drome_read"; "drome: input <name> changed since your last
  output: <old> is now <new>" (ARCHITECTURE.md, "drome's API, from area 2.7").
- **"owner" answers the question** a contract failure raises: these nodes declare no escalation
  pool, so drome asks a person (FS-92, FS-102), the policy's approver, the tests' own user; area
  4.2's step answers the job's one open question through the tests' client when the scenario is
  one of these areas', and the answer starts the next attempt (FS-502).
"""
import copy
import json
import posixpath
import re
import time

from doubles import images, sandbox
from doubles.tm import text_of
from support import cascade as cs
from support import context as ctx
from support import contracts as ct
from support import datasets as ds
from support import programs
from support.producers import produce
from support.records import Log
from support.world import KNOWN_MODEL, REPORTER, RUNNING, SETTLE_WAIT

OUTPUTS, AMEND = "2.6", "2.7"
MODEL = KNOWN_MODEL
SBX = "sbx"                  # "the sandbox Tool"
SBX_IMAGE = "sandbox:1"
PUBLISH, COMPLAIN, READ, APPEND = "drome_publish", "drome_complain", "drome_read", "drome_append"
BIN = "/run/drome/bin"
LAST_OUTPUT = "drome: your last output"
FAILURE = "drome: the attempt before this one,"
CHANGED = "drome: input {} changed since your last output:"
INTERNAL_DS = "ds-internal"  # BS-648's internal source, of the scenario's own
WAIT = SETTLE_WAIT


def state(w):
    s = w.outs
    for key, empty in (("agents", {}), ("reads", {}), ("calls", {}), ("count", 0)):
        s.setdefault(key, copy.deepcopy(empty))
    return s


def require(w, *areas):
    for area, what in ((OUTPUTS, "a node declares named outputs beside its final answer"),
                       (AMEND, "an agent node declaring amend reads its last outputs")):
        if area in areas and area not in w.areas_built():
            raise AssertionError(f"not implemented: drome's build does not list area {area}, in which {what}")


def nonce_id(w, prefix):
    s = state(w)
    s["count"] += 1
    return f"{prefix}-{s['count']}"


# --- nodes


def node(w, name):
    """The spec of `name`, a node of j1: the job's first node, its result, when it has none yet."""
    w.job_name = w.job_name or "j1"
    if w.node_name is None:
        w.node_name = name
    if name == w.node_name:
        return w.node
    return w.extra_nodes.setdefault(name, {})


def outputs_of_spec(w, name):
    return [o["name"] for o in node(w, name).get("outputs") or []]


def declare_output(w, name, output, file=None, checks=None, labels=None):
    entry = {"name": output}
    if file is not None:
        entry["file"] = file
    if checks:
        entry["checks"] = list(checks)
    if labels is not None:
        entry["labels"] = copy.deepcopy(labels)
    node(w, name).setdefault("outputs", []).append(entry)
    return entry


def file_of(w, name, output):
    for o in node(w, name).get("outputs") or []:
        if o["name"] == output:
            return o.get("file") or f"out/{output}.jsonl"
    raise AssertionError(f"{name} declares no output {output}: {outputs_of_spec(w, name)}")


def recovery(w, name, **fields):
    node(w, name).setdefault("recovery", {}).update(fields)


def agent(w, name, sandbox_tool=False, outputs=(), files=None, waits=False, extra=None):
    """`name`, an agent node on tm with a route of its own, granted the sandbox Tool or none,
    declaring `outputs`, each at its file in `files` or, with a sandbox, at out/<name>.jsonl. With
    `waits`, it waits at its first request until a step scripts it."""
    s = state(w)
    route = f"drome-test-route {name} {programs.nonce()}"
    spec = node(w, name)
    spec.update({"model": MODEL, "tools": [SBX] if sandbox_tool else [],
                 "instructions": f"Call the tools you are asked to, then answer. ({route})"})
    spec.update(extra or {})
    for o in outputs:
        f = (files or {}).get(o)
        declare_output(w, name, o, file=f if f or not sandbox_tool else f"out/{o}.jsonl")
    s["agents"][name] = {"route": route, "steps": [] if waits else None, "wait": None, "finals": 0,
                         "sandbox": sandbox_tool}
    if waits:
        s["agents"][name]["wait"] = nonce_id(w, f"wait-{name}")
    hook(w)
    if sandbox_tool:
        sandbox_registered(w)
    return spec


def sandbox_registered(w):
    """The sandbox Tool, registered once (area 1.13's way: support/tool_defs.py, sandbox_tool)."""
    if SBX in w.classes:
        return
    w.api  # noqa: B018
    try:
        images.script_image(SBX_IMAGE)
    except (images.Unavailable, sandbox.Unavailable) as e:
        raise AssertionError(f"the image {SBX_IMAGE} cannot be built on this host: {e}")
    w.sandboxes[SBX] = {"image": SBX_IMAGE, "command": list(images.SCRIPT_COMMAND)}
    w.watch_execs()
    w.add_tool(SBX, "sandbox")


def reads(w, consumer, producer, output=None):
    """`consumer` declares the input `{from: producer, output}`, or `{from: producer}` for its final
    answer."""
    entry = {"from": producer}
    if output is not None:
        entry["output"] = output
    state(w)["reads"].setdefault(consumer, []).append(entry)
    return entry


def consumer(w, name, complains=False):
    """An agent node on tm that reads what the steps give it and answers; one that complains waits."""
    if name in state(w)["agents"]:
        return node(w, name)
    return agent(w, name, waits=complains)


def program(w, name, script, kind=None):
    """`name`, a program node running `script`, granted REPORTER."""
    node(w, name)
    spec = w.program(name, script)
    if kind:
        spec["kind"] = kind
    return spec


# --- what a program runs


def in_tmp():
    return f"PATH={BIN}:$PATH; export PATH; cd /tmp"


def write_file(path, content):
    folder = posixpath.dirname(path)
    made = f"mkdir -p {programs.q(folder)} && " if folder else ""
    return f"{made}printf %s {programs.q(content)} > {programs.q(path)}"


def hand_over(text):
    return f"{programs.UNIT} POST /v1/output {programs.q(json.dumps(text))} | head -1; exit 0"


def output_report(node_name, output):
    """drome-output <output> <output>.out, reported through REPORTER: its status and what it wrote."""
    return (f'o=$(drome-output {programs.q(output)} {programs.q(output)}.out 2>&1); s=$?; '
            f"o=$(printf '%s' \"$o\" | tr -d '\\n\"\\\\'); "
            + programs.report("drome-output", node_name, name=programs.q(output), status='"$s"',
                              said='"$o"'))


def program_with_outputs(contents, final, before=None, node_name=None):
    """Writes each named output's bytes, `contents` {name: text}, and hands it over with
    drome-output, reporting each when `node_name` is given; then hands over `final`."""
    parts = [in_tmp()]
    if before:
        parts.append(before)
    for name, text in contents.items():
        parts.append(write_file(f"{name}.out", text))
        parts.append(output_report(node_name, name) if node_name else
                     f"drome-output {programs.q(name)} {programs.q(name)}.out")
    parts.append(hand_over(final))
    return "; ".join(parts)


# --- the scripts tm follows


def model(w):
    if MODEL not in w.doubles:
        raise AssertionError(f"the scenario has no test model {MODEL}")
    return w.doubles[MODEL]


def agent_of(w, name):
    a = state(w)["agents"].get(name)
    if a is None:
        raise AssertionError(f"{name} is no agent node of the scenario's on {MODEL}")
    return a


def call(w, name, tool, args):
    cid = nonce_id(w, f"call-{name}")
    state(w)["calls"][cid] = {"node": name, "tool": tool, "arguments": args}
    return {"call": {"name": tool, "arguments": args, "id": cid}}


def answer(text):
    return {"content": text}


def sandbox_write(w, name, path, content):
    return call(w, name, SBX, {"script": write_file(path, content)})


def publish(w, name, output, content=None):
    args = {"name": output}
    if content is not None:
        args["content"] = content
    return call(w, name, PUBLISH, args)


def default_steps(w, name):
    """An agent declaring outputs writes each file, in one call, and publishes each, then answers;
    one declaring none answers."""
    outs = outputs_of_spec(w, name)
    if not outs:
        return []
    if agent_of(w, name)["sandbox"]:
        script = "; ".join(write_file(file_of(w, name, o), w.marker(f"D-{name}-{o}")) for o in outs)
        steps = [call(w, name, SBX, {"script": script})] + [publish(w, name, o) for o in outs]
    else:
        steps = [publish(w, name, o, w.marker(f"D-{name}-{o}")) for o in outs]
    return steps + [answer(f"output of {name}")]


def routes(w):
    out = {}
    for name, a in state(w)["agents"].items():
        steps = a["steps"] if a["steps"] is not None else default_steps(w, name)
        if a["steps"] is None:
            a["steps"] = steps
        out[name] = {"match": a["route"], "steps": copy.deepcopy(steps) + ([{"wait": a["wait"]}] if a["wait"] else []),
                     "by": "request", "final": f"output of {name}"}
    return out


def hook(w):
    """Once per scenario: as the job is applied, every agent's route is set, and a request no route
    matches is answered at once."""
    s = state(w)
    if s.get("hooked"):
        return
    s["hooked"] = True

    def finalize():
        w.script = []
        w.routes = routes(w)
    w.before_apply.append(finalize)


def push(w):
    if w.job_id:
        w.routes = routes(w)
        w.script_model()


def extend(w, name, steps, hold=True):
    """Adds `steps` to `name`'s script; with `hold`, its next request after them waits for the next
    step. A wait it was held at is released, once tm has the new script."""
    a = agent_of(w, name)
    if a["steps"] is None:
        a["steps"] = []
    a["steps"] += steps
    a["finals"] += sum(1 for x in steps if "content" in x)
    old = a["wait"]
    a["wait"] = nonce_id(w, f"wait-{name}") if hold else None
    push(w)
    if old and w.job_id:
        model(w).control("release", {"wait": old})


def start(w, *areas):
    require(w, *(areas or (OUTPUTS,)))
    w.ensure_applied()


# --- what tm received


def route_index(w, name):
    names = list(state(w)["agents"])
    if name not in names:
        raise AssertionError(f"{name} is no agent node of the scenario's on {MODEL}")
    return names.index(name)


def requests(w, name):
    """Every step request tm received for `name`, in order."""
    i = route_index(w, name)
    return [e for e in ctx.step_requests(model(w).received()) if e.get("route") == i]


def attempts(w, name, log=None):
    return [a.get("attempt") for a in (log or w.log()).attempts_of(name)]


def attempt_of(w, e, name, known):
    user = (e.get("body") or {}).get("user")
    if user in known:
        return user
    try:
        return ctx.attempt_of(e, name)
    except AssertionError:
        return None


def first_request(w, name, k):
    """The first request of `name`'s k-th attempt, once it has arrived."""
    def found():
        known = attempts(w, name)
        if len(known) < k:
            return None
        for e in requests(w, name):
            if attempt_of(w, e, name, known) == known[k - 1]:
                return e
        return None
    try:
        return w.wait_for(f"the first request of attempt {k} of {name}", found, WAIT)
    except AssertionError as e:
        raise AssertionError(f"{e}; {name} has the attempts {attempts(w, name)} and tm received "
                             f"{len(requests(w, name))} requests for it") from None


def at_wait(w, name):
    """The request of `name` held at its script's last wait: the one after its last scripted step."""
    a = agent_of(w, name)
    if not a["wait"]:
        raise AssertionError(f"{name}'s script ends in no wait")
    try:
        return w.wait_for(f"{name}'s request after its last scripted step",
                          lambda: next((e for e in requests(w, name) if e.get("wait") == a["wait"]), None), WAIT)
    except AssertionError as e:
        raise AssertionError(f"{e}; {node_story(w, name)}") from None


def node_story(w, name):
    """What drome recorded of `name`'s attempts, for a failing wait."""
    try:
        log = w.log()
        ended = {r["body"].get("attempt"): r["body"] for r in log.kind("attempt-ended")}
        return (f"{name}'s attempts: " + json.dumps([{"attempt": a, "ended": ended.get(a)}
                                                    for a in attempts(w, name, log)])[:1500])
    except Exception as e:  # noqa: BLE001 - only a story for a failure already found
        return f"its attempts could not be read: {e}"


def attempts_ended(w, name, k):
    """Waits until `name` has k ended attempts; their attempt-ended bodies."""
    def found():
        log = w.log()
        mine = set(attempts(w, name, log))
        got = [r["body"] for r in log.kind("attempt-ended") if r["body"].get("attempt") in mine]
        return got if len(got) >= k else None
    try:
        return w.wait_for(f"{k} ended attempts of {name}", found, WAIT)
    except AssertionError as e:
        raise AssertionError(f"{e}; {node_story(w, name)}") from None


def attempt_started(w, name, k):
    try:
        return w.wait_for(f"attempt {k} of {name} started", lambda: len(attempts(w, name)) >= k, WAIT)
    except AssertionError as e:
        raise AssertionError(f"{e}; {node_story(w, name)}") from None


def quiet(w, calm=3.0):
    """Waits until the job's log has not grown for `calm` seconds, or WAIT has passed."""
    deadline = time.time() + WAIT
    size, since = -1, time.time()
    while time.time() < deadline and w.drome.alive():
        n = len(w.log())
        if n != size:
            size, since = n, time.time()
        elif time.time() - since > calm:
            return
        time.sleep(0.5)


def ended(w, names):
    """Waits until none of `names` is admitted or running; their states."""
    def found():
        nodes = (w.job() or {}).get("nodes") or {}
        got = {n: (nodes.get(n) or {}).get("state") for n in names}
        return got if all(s not in RUNNING and s is not None for s in got.values()) else None
    return w.wait_for(f"the end of {', '.join(names)}", found, WAIT)


def result_of(w, name, cid):
    """The tool message answering the call `cid` in one of `name`'s requests, as the model saw it."""
    for e in requests(w, name):
        for got_id, text in ctx.results_of(e):
            if got_id == cid:
                return text
    raise AssertionError(f"no request of {name} carries the result of its call {cid} "
                         f"({state(w)['calls'].get(cid)})")


def lines_of(e):
    out = []
    for m in ctx.messages(e):
        out += text_of(m.get("content")).splitlines()
    return out


def message_texts(e):
    return [text_of(m.get("content")) for m in ctx.messages(e)]


# --- what drome published


def outputs(w, name):
    """{output: {"digest", "labels"}} of `name`'s published attempt, as GET /v0/jobs/<job> gives it."""
    got = w.node_info(name).get("outputs")
    return got if isinstance(got, dict) else {}


def answer_publications(w, name, log=None):
    """The publication records of `name`'s final answer: those naming no output, or `answer`, and
    no artifact the job's state gives as one of its named outputs."""
    named = {(o or {}).get("digest") for o in outputs(w, name).values()} if name in (w.job() or {}).get(
        "nodes", {}) else set()
    return [r for r in ct.publications_of(log or w.log(), node=name)
            if r["body"].get("output") in (None, "answer") and r["body"].get("artifact") not in named]


def output_digest(w, name, output):
    if output == "answer":
        pubs = answer_publications(w, name)
        if not pubs:
            raise AssertionError(f"{name} has published no final answer")
        return pubs[-1]["body"].get("artifact")
    got = (outputs(w, name).get(output) or {}).get("digest")
    if not got:
        raise AssertionError(f"GET /v0/jobs/<job> gives {name} no output {output}: {outputs(w, name)}")
    return got


def published(w, name, output="answer"):
    """Waits until `name` has published `output`; its digest."""
    def found():
        try:
            return output_digest(w, name, output)
        except AssertionError:
            return None
    try:
        return w.wait_for(f"{name} published {output}", found, WAIT)
    except AssertionError as e:
        raise AssertionError(f"{e}; {node_story(w, name)}") from None


def reads_of(w, name, log=None):
    log = log or w.log()
    mine = set(attempts(w, name, log))
    return {r["body"].get("artifact") for r in log.kind("read") if r["body"].get("attempt") in mine}


def read_output(w, consumer_name, producer, output):
    """The bytes of `producer`'s `output` that `consumer_name` read: its digest from the job's state,
    named by a read record of the consumer's."""
    digest = published(w, producer, output)
    try:
        w.wait_for(f"{consumer_name} read {producer}'s {output}", lambda: digest in reads_of(w, consumer_name), WAIT)
    except AssertionError:
        raise AssertionError(f"no read record of {consumer_name} names {digest}, {producer}'s {output}; it "
                             f"read {sorted(x for x in reads_of(w, consumer_name) if x)}") from None
    return digest, w.api.artifact(digest)


# --- complaints


def complains(w, name):
    """`name` complains about the input it read from its producer, then lets its attempt go; waits
    until the producer has a new attempt."""
    entries = state(w)["reads"].get(name) or []
    if not entries:
        raise AssertionError(f"{name} reads no output to complain about")
    entry = entries[0]
    producer, output = entry["from"], entry.get("output") or "answer"
    digest = published(w, producer, output)
    before = len(attempts(w, producer))
    reason = f"drome-test complaint {w.marker('M-R')}"
    extend(w, name, [call(w, name, COMPLAIN, {"input": digest, "reason": reason})], hold=False)
    attempt_started(w, producer, before + 1)


QUESTION_ANSWER = "Try again."


def answers_question(w, who, node=None):
    """The question drome raises after a contract failure, which is `capability` (FS-92), on a node
    with no escalation pool, so asked of a person (FS-102): `who`, the owner and the policy's approver,
    answers it through the tests' own client, which starts the next attempt (FS-502). Waits for the
    one open question of the job, or with `node` the one whose node is `node` (a complaining
    consumer's question can be open beside it, FS-150), then until the answer is recorded."""
    if who != "owner":
        raise AssertionError(f"the question a contract failure raises is the owner's to answer, not {who}'s")
    w.flush_givens()
    try:
        qs = w.wait_for(f"an open question of {node or 'the job'}", lambda: w.questions(node) or None, WAIT)
    except AssertionError as e:
        raise AssertionError(f"{e}; the job's open questions: {w.questions()}; "
                             + "; ".join(node_story(w, n) for n in state(w)["agents"])) from None
    if len(qs) != 1:
        raise AssertionError(f"{node or 'the job'} has {len(qs)} open questions, not 1: {qs}")
    q = qs[0]["question"]
    w.api.answer(w.job_id, q, QUESTION_ANSWER)
    w.wait_for(f"the answer of {who} to {q} recorded",
               lambda: [r for r in w.log().kind("answer") if r["body"].get("question") == q] or None, WAIT)


# --- labels


LEVEL ={"public": 0, "internal": 1, "private": 2}


def labels_problems(got, level, use):
    out = []
    conf = (got or {}).get("confidentiality") or {}
    if conf.get("level") != level:
        out.append(f"its confidentiality is {conf}, not {level}")
    if sorted((got or {}).get("use") or []) != sorted(use):
        out.append(f"its use restrictions are {(got or {}).get('use')}, not {use}")
    return out


def at_least(got, base):
    """Whether the labels `got` are as restrictive as `base` in every dimension."""
    g, b = got or {}, base or {}
    gl = LEVEL.get(((g.get("confidentiality") or {}).get("level")), -1)
    bl = LEVEL.get(((b.get("confidentiality") or {}).get("level")), 99)
    use = set(b.get("use") or []) <= set(g.get("use") or [])
    integrity = b.get("integrity") != "untrusted" or g.get("integrity") == "untrusted"
    return gl >= bl and use and integrity


def labels_of(w, name, output):
    got = outputs(w, name).get(output) or {}
    if isinstance(got.get("labels"), dict):
        return got["labels"]
    return w.api.labels(output_digest(w, name, output))


# --- refusals at admission


def leaves(value):
    if isinstance(value, dict):
        return [x for v in value.values() for x in leaves(v)]
    if isinstance(value, list):
        return [x for v in value for x in leaves(v)]
    return [value] if isinstance(value, str) else []


def names(reason, name):
    """Whether a reason names `name`: as one of its values, or, for a name longer than two
    characters, anywhere in its text as a word of its own."""
    if name in leaves(reason):
        return True
    text = json.dumps(reason, ensure_ascii=False)
    return len(name) > 2 and re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text) is not None


def refusal_problems(o, code=None, named=()):
    """A job refused before any attempt — no job id — with a reason holding `code`, if given,
    which names each of `named`."""
    out = []
    if o.get("outcome") == "admitted" or o.get("job"):
        out.append(f"it was {o.get('outcome')}, with the job {o.get('job')}, not refused before any attempt")
    reasons = o.get("reasons") or []
    pick = [r for r in reasons if code is None or code in json.dumps(r, ensure_ascii=False)]
    if code and not pick:
        out.append(f"no reason names {code}")
    elif not any(all(names(r, n) for n in named) for r in pick):
        out.append(f"no reason{' naming ' + code if code else ''} names {' and '.join(named)}")
    return out


def submitted(w):
    """j1, as the scenario has made it, submitted, its answer kept."""
    w.complete_nodes()
    return w.submit([w.job_manifest()])[-1]


def answer_of(w):
    if not isinstance(w.answer, list) or not w.answer:
        raise AssertionError("no job was submitted before this step")
    return w.answer[-1]


def second_job(w, name, nodes, reads_by_node):
    """A job of its own, `name`, of `nodes` [(node, spec)], each reading what `reads_by_node` gives
    it, submitted and its answer kept."""
    doc = w.job_doc(name, nodes, model=MODEL)
    for entry in doc["spec"]["nodes"]:
        got = reads_by_node.get(entry["name"])
        if got:
            entry["inputs"] = copy.deepcopy(got)
    return w.submit([doc])[-1]


# --- BS-648's internal source, and BS-649's producers chosen by the test


def internal_item(w):
    """An item of INTERNAL_DS, internal and trusted, declared and imported once; its digest."""
    if INTERNAL_DS not in w.datasets:
        ds.declare(w, INTERNAL_DS, ds.INTERNAL)
    if not w.imported.get(INTERNAL_DS):
        ds.import_item(w, INTERNAL_DS)
    return w.imported[INTERNAL_DS][-1]


def choose(w, name, text):
    """What the chooser `name` hands over at its next attempt (support of area 2.3, staleness)."""
    w.choices[name] = text
    w.emitted[name] = json.dumps(text).encode()
    said = "".join(f"@{n}={t};" for n, t in w.choices.items())
    w.ensure_reporter().control("script", {"results": [], "then": said})


def chooser(w, name):
    node(w, name)
    w.program(name)
    w.producers.setdefault(name, {})["emit"] = programs.emit_chosen(name)
    produce(w, name)
    choose(w, name, f"{name}-{programs.nonce()}")


def rederive(w, name):
    """Re-derives the chooser `name` through the API, told a text of its own first; waits until
    it has published again. Its two digests."""
    before = [r["body"].get("artifact") for r in answer_publications(w, name)]
    choose(w, name, f"{name}-{programs.nonce()}")
    w.api.rederive(w.job_id, name)
    w.wait_for(f"{name} published again", lambda: len(answer_publications(w, name)) > len(before), WAIT)
    after = [r["body"].get("artifact") for r in answer_publications(w, name)]
    return before[-1], after[-1]


def log_of(w):
    return Log(w.api.view(job=w.job_id, show="log")["records"])
