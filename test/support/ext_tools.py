# SPDX-License-Identifier: Apache-2.0
"""Section 10's support, part A: tools others write (BEHAVIOUR-SPECS.md, 10.1 to 10.7; ARCHITECTURE.md,
"Tools others write, from areas 10.1 to 10.7"; specs/TOOLS.md).

- **A step that needs one of these areas fails as not implemented** until drome's build lists it:
  each Given that applies a Tool or sets a job up, and each When, before anything is sent.
- **"The test tool server"** is one double for a scenario (doubles/toolserver.py), kept under
  SERVER among the world's doubles: modern unless a step says legacy, or neither. Its Tools,
  `probe` and `slow`, are of class `reads`, public and trusted, and declare a description and
  parameters unless the step says they declare neither, so that an apply reads no `tools/list`
  the scenario does not count. **"The endpoint test tool"** is `probe` on it, with the credential
  SECRET, a Secret of the scenario's own, so that the artifact routes are seen to carry it.
- **"The started test tool"** is a Tool naming the image doubles/images.py builds around
  doubles/mcptool.c and the command `/bin/mcptool`; what its server does is the image's
  `/tool/script`, so each behaviour is an image of its own, named by its content. What a unit
  saw comes back in each result's `record` (mcptool.c), which the test reads where the call's
  result went: the settled output of the call, the model's next request, or what a program
  printed.
- **"The test model calls <tool> on <node>"**: tm's script is one call for each, with an `id` of
  the scenario's own in its arguments, then a final answer. "The result reached the node" is
  that id, or the task's, in a tool message of a later request of the node's.
- **"A program node … calls"**: its script posts `{"tool", "arguments"}` to `/v1/tool/call` with
  `unit`, the arguments exactly the step's, and reports each answer whole, base64, through
  REPORTER (support/programs.py), numbered in the order made. The tool's own answer is found in
  whatever shape drome wraps it: the JSON object holding `record` or `arguments` beside `tool`,
  anywhere in the answer, also inside a string of it.
- **`notes`** is a program node handing over 1 MiB of the test's bytes, a JSON string
  (programs.emit_large), and an input of `n1`; its artifact's digest is the SHA-256 of those
  bytes.
- **"The attempt failed with class … and the reason …"** reads the first failed attempt of the
  node: its `attempt-ended` record's `class`, and the reason's code and what it must hold in the
  record's written text or its body. A node whose attempt is to fail declares no transient
  retry, so that the scenario ends with that attempt.
"""
import base64
import copy
import json
import time

from doubles import control, images
from support import failed_attempts as fa
from support import outputs as op
from support import program_commands as pc
from support import programs
from support import server_calls
from support import tool_defs as td
from support.records import name_of, sha256, written
from support.world import KNOWN_MODEL, REPORTER, TRUSTED_SOURCE

SERVER = "test-tool-server"
SECRET = "probe-token"
PROBE, SLOW = "probe", "slow"
MODERN, LEGACY = "2026-07-28", "2025-06-18"
V = "io.modelcontextprotocol/protocolVersion"
CAPS = "io.modelcontextprotocol/clientCapabilities"
INFO = "io.modelcontextprotocol/clientInfo"
TASKS = "io.modelcontextprotocol/tasks"
MIB = 1 << 20
NOTES = "notes"
WAIT = 120.0
DESCRIPTION = "Reads one probe and answers what it was given. Give `id`, any string."
PARAMETERS = {"type": "object", "properties": {"id": {"type": "string"}}}
AREAS = {
    "10.1": "drome speaks MCP's revision 2026-07-28",
    "10.2": "a call a tool keeps running is a task drome asks about",
    "10.3": "a Tool names an image and a command that drome starts",
    "10.4": "a call names artifacts, which drome delivers and fetches",
    "10.5": "a program calls a Tool with drome-call",
    "10.6": "a read that waits is answered with a task",
    "10.7": "drome prints the tool specification and checks a server against it",
}


def require(w, area):
    if area not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {area}, in which "
                             f"{AREAS[area]}")


def state(w):
    return w.proj.setdefault("tools others write", {})


def mine(w):
    """Whether the scenario is one of this section's, for a step another area defined first. A
    closed area's scenario whose training node calls academia's Tool (FS-806) uses this support
    and is not one: its steps mean what they meant (`of_a_closed_area`)."""
    s = w.proj.get("tools others write")
    return s is not None and not s.get("of a closed area")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- the test tool server


def server(w):
    if SERVER not in w.doubles:
        w.api  # noqa: B018 - drome must be there before anything is set up for it
        w.doubles[SERVER] = control.toolserver()
    return w.doubles[SERVER]


def received(w, method=None, http=None):
    got = server(w).received()
    if method is not None:
        got = [e for e in got if e.get("method") == method]
    if http is not None:
        got = [e for e in got if e.get("http") == http and e.get("artifact")]
    return got


def summary(entries):
    return [(e.get("method") or e.get("http"), e.get("status"), e.get("code")) for e in entries]


# --- Tools


def manifest(w, name, spec, cls="reads"):
    """A Tool of `cls` holding `spec`, public and trusted, its version the next of the scenario's:
    a server Tool listing one call named as the Tool, which is the name its server lists, with
    the class and any description and parameters on that call (area 11.1; support/server_calls.py).
    A model is offered that call as `<name>_<name>`."""
    w.versions[name] = w.versions.get(name, 0) + 1
    full = {"class": cls}
    full.update(copy.deepcopy(spec))
    if "2.5" in w.areas_built():
        full.setdefault("source", dict(TRUSTED_SOURCE))
    return w.placed({"apiVersion": "drome/v0", "kind": "Tool",
                     "metadata": {"name": name, "version": w.versions[name]},
                     "spec": server_calls.listed(full, name)})


def definition(declare=True):
    return {"description": DESCRIPTION, "parameters": copy.deepcopy(PARAMETERS)} if declare else {}


def endpoint_spec(w, declare=True, **extra):
    return dict({"endpoint": server(w).endpoint}, **definition(declare), **extra)


def tool_image(options=None, labels=None):
    try:
        return images.tool_image(options, labels)
    except images.Unavailable as e:
        raise AssertionError(f"the started test tool's image cannot be built on this host: {e}")


def started_spec(options=None, resources=None, state_mib=None, labels=None, declare=True, image=None,
                 state_key=None, **extra):
    srv = {"image": image or tool_image(options, labels), "command": list(images.TOOL_COMMAND)}
    if state_mib:
        srv["stateMiB"] = state_mib
    if state_key:
        srv["stateKey"] = list(state_key)   # the arguments that key /state (specs-tools-v4, BS-823)
    spec = dict({"server": srv}, **definition(declare), **extra)
    if resources:
        spec["resources"] = dict(resources)
    return spec


def register(w, name, spec, area, cls="reads"):
    """The owner's apply of the Tool, which drome must register."""
    require(w, area)
    doc = manifest(w, name, spec, cls)
    got = td.apply(w, doc)
    if got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the Tool {name} {got.get('outcome')!r}, not registered: "
                             f"{got.get('reasons')}")
    w.classes[name] = cls
    w.settings.setdefault(name, {})
    state(w).setdefault("tools", {})[name] = doc
    w.synced()
    return doc


def endpoint_tool(w, name, area, declare=True, credential=False, **extra):
    state(w)
    if credential:
        if SECRET not in w.values:
            w.values[SECRET] = f"secret-{programs.nonce()}"
            w.apply([{"apiVersion": "drome/v0", "kind": "Secret", "metadata": {"name": SECRET, "version": 1},
                      "spec": {"value": w.values[SECRET]}}])
        extra["credential"] = SECRET
    return register(w, name, endpoint_spec(w, declare, **extra), area)


def started_tool(w, name, area, **kw):
    state(w)
    return register(w, name, started_spec(**kw), area)


# --- an agent node on the test model, and its calls


def agent(w, node, tool, fails=False):
    w.job_name, w.node_name = w.job_name or "j1", node
    w.node.update({"model": KNOWN_MODEL, "tools": [tool]})
    state(w)["node"] = node


def fails_once(w, node=None):
    """The node's attempt is to fail: no transient retry follows it."""
    spec = w.node_spec(node or w.node_name)
    spec["recovery"] = {"transient": {"retries": 0}}


def declare_calls(w, node, tool, times):
    if node != w.node_name:
        raise AssertionError(f"the scenario's agent node is {w.node_name}, not {node}")
    ids = [f"{tool}-{i + 1}-{programs.nonce()}" for i in range(times)]
    for i, x in enumerate(ids):
        w.declare_call(f"x{i + 1}", tool, {"id": x})
    state(w)["ids"] = ids
    return ids


def model_calls(w, node, tool, times, area):
    require(w, area)
    declare_calls(w, node, tool, times)
    if state(w).get("fails"):
        fails_once(w, node)
    w.ensure_applied()
    w.settle()


def tool_texts(w):
    """Every tool message the node's model was sent, as text."""
    from support import context as ctx
    out = []
    for e in td.requests(w):
        out += [text for _, text in ctx.results_of(e)]
    return out


def reached(w, needle):
    return any(needle in t for t in tool_texts(w))


def calls_of(w, node, tool, log=None):
    """[(call id, intent body)] of the node's calls of `tool`, in order."""
    log = log or w.log()
    return [(r["body"].get("call"), r["body"]) for r in log.intents(node, tool, "tool")]


def settled_text(w, call, log=None):
    """The settled output of `call`, as text, or None when it has not settled."""
    log = log or w.log()
    settled = log.settlements(call)
    if not settled:
        return None
    return w.api.artifact(settled[-1]["body"].get("output")).decode("utf-8", "replace")


# --- what a tool answered, wherever drome put it


def payloads(value, out=None, depth=0):
    """Every object of the test tools' own in `value`: one holding `record`, or `arguments` beside
    `tool`, at any depth, also inside a string that is JSON."""
    out = [] if out is None else out
    if depth > 8:
        return out
    if isinstance(value, dict):
        if "record" in value or ("arguments" in value and "tool" in value):
            out.append(value)
        else:
            for v in value.values():
                payloads(v, out, depth + 1)
    elif isinstance(value, list):
        for v in value:
            payloads(v, out, depth + 1)
    elif isinstance(value, str) and ("{" in value):
        try:
            payloads(json.loads(value), out, depth + 1)
        except ValueError:
            pass
    return out


def payload_of(text):
    """The one payload in a text, or None."""
    try:
        found = payloads(json.loads(text))
    except ValueError:
        found = payloads(text)
    return found[0] if found else None


def resources_of(record):
    try:
        got = json.loads(record.get("resources") or "")
    except ValueError:
        got = None
    return got if isinstance(got, dict) else {}


# --- failures


def failed_attempt(w, node, timeout=WAIT):
    """(attempt, its attempt-ended body, its reason's text) of the node's first failed attempt."""
    def found():
        log = w.log()
        mine_ = [a.get("attempt") for a in log.attempts_of(node)]
        for r in log.kind("attempt-ended"):
            if r["body"].get("attempt") in mine_ and r["body"].get("outcome") == "failed":
                return r
        return None
    try:
        r = w.wait_for(f"a failed attempt of {node}", found, timeout)
    except AssertionError as e:
        raise AssertionError(f"{e}; {op.node_story(w, node)}") from None
    body = r["body"]
    try:
        reason = written(w.api, {"kind": "attempt-ended", "body": body, "seq": r.get("seq")}).get("reason")
    except AssertionError:
        reason = None
    text = (reason if isinstance(reason, str) else json.dumps(reason)) + "\n" + json.dumps(body)
    return body.get("attempt"), body, text


def failure_problems(w, node, cls, code=None, holds=(), source=None):
    attempt, body, text = failed_attempt(w, node)
    problems = []
    if body.get("class") != cls:
        problems.append(f"the attempt {attempt} failed with class {body.get('class')!r}, not {cls}")
    if source and body.get("classSource") != source:
        problems.append(f"its source is {body.get('classSource')!r}, not {source}")
    if code and code not in text:
        problems.append(f"its reason does not hold {code}")
    rest = text.replace(code, "") if code else text
    problems += [f"its reason does not hold {h!r}" for h in holds if str(h) not in rest]
    if problems:
        problems.append(f"it says {text[:600]!r}")
    return problems


# --- program nodes that call a Tool


def program_image():
    return pc.image()


def program_node(w, node, tools, script=None):
    """`node`, a program node of j1 granted `tools`, in an image holding base64."""
    spec = op.node(w, node)
    w.program(node, script or programs.done(), image=program_image())
    spec["tools"] = list(dict.fromkeys(list(tools) + [REPORTER]))
    state(w).setdefault("programs", []).append(node)
    return spec


def with_notes(w, node, size=MIB):
    """`notes`, a program node handing over `size` bytes, an input of `node`."""
    marker = w.marker("M-notes")
    w.program(NOTES, programs.emit_large(marker, size))
    op.node(w, NOTES)
    w.emitted[NOTES] = programs.large_output(marker, size)
    w.inputs[node] = [NOTES]
    state(w)["notes"] = {"digest": sha256(w.emitted[NOTES]), "bytes": size}
    return state(w)["notes"]


def with_items(w, node, name, count=3):
    """The Dataset `name` of `count` items of the test's own, public, an input of `node` that reads
    them all (specs-tools-v4, BS-824 and BS-825): [{"digest", "bytes"}] in the items' order."""
    w.datasets[name] = dict(TRUSTED_SOURCE)
    w.apply([w.dataset_manifest(name)])
    nonce = programs.nonce()
    entries = []
    for i in range(1, count + 1):
        data = json.dumps({"item": i, "of": name, "nonce": nonce, "pad": "x" * (100 * i)}).encode()
        got = w.api.import_artifact(name, data)
        if not isinstance(got, dict) or got.get("digest") != sha256(data):
            raise AssertionError(f"import_artifact({name}) answered {got!r}, not the item's digest")
        entries.append({"digest": got["digest"], "bytes": len(data)})
    w.dataset_inputs[node] = [name]
    w.dataset_items[(node, name)] = "all"
    state(w).setdefault("items", {})[name] = entries
    return entries


def items(w, name):
    got = (state(w).get("items") or {}).get(name)
    if got is None:
        raise AssertionError(f"the scenario gave its node no Dataset {name}")
    return got


def named_objects(entries):
    """The objects by which a tool is given artifacts (FS-786): [{"artifact", "bytes"}]."""
    return [{"artifact": f"sha256:{e['digest']}", "bytes": e["bytes"]} for e in entries]


def notes(w):
    got = state(w).get("notes")
    if got is None:
        raise AssertionError("the scenario gave its node no input notes")
    return got


def call_line(node, i, tool, arguments):
    """One call of `tool` with exactly `arguments`, its answer reported whole as call `i`."""
    body = json.dumps({"tool": tool, "arguments": arguments}, sort_keys=True, separators=(",", ":"))
    return (f"{programs.UNIT} POST /v1/tool/call {programs.q(body)} > c.out 2>&1; s=$?; "
            f"o=$(base64 < c.out | tr -d '\\n'); "
            + programs.report("tool-call", node, i=str(i), status='"$s"', out='"$o"'))


def calls_script(node, calls, first=1, hand_over=True):
    """`calls`, [(tool, arguments)], made in order from /tmp, then an output of the node's own."""
    parts = ["cd /tmp"] + [call_line(node, first + k, t, a) for k, (t, a) in enumerate(calls)]
    parts.append(op.hand_over(f"output of {node} {programs.nonce()}") if hand_over else "exit 0")
    return "; ".join(parts)


def set_script(w, node, script):
    w.node_spec(node)["program"]["script"] = script


def run_programs(w, names):
    """The job applied and run until `names` have ended, whatever their end."""
    w.ensure_applied()
    try:
        op.ended(w, names)
    except AssertionError:
        pass  # what drome did is the Then steps' to judge
    w.settle()


def answers(w, node):
    """What `node`'s calls were answered, by their number: {i: {"status", "http", "raw", "json",
    "payload"}}, `raw` the whole answer of drome as `unit` printed it."""
    out = {}
    for r in w.reports("tool-call", node=node):
        try:
            raw = base64.b64decode(r.get("out") or "", validate=False).decode("utf-8", "replace")
        except ValueError:
            raw = r.get("out") or ""
        head, _, body = raw.partition("\n\n")
        if not _:
            head, _, body = raw.partition("\r\n\r\n")
        try:
            doc = json.loads(body)
        except ValueError:
            doc = None
        found = payloads(doc if doc is not None else body)
        out[int(r.get("i") or 0)] = {"status": r.get("status"), "http": head.splitlines()[0] if head else "",
                                     "raw": raw, "json": doc, "payload": found[0] if found else None}
    return out


def answer_n(w, node, i):
    got = answers(w, node)
    if i not in got:
        raise AssertionError(f"{node} reported no answer to its call {i}, only to {sorted(got)}; "
                             f"{op.node_story(w, node)}")
    return got[i]


def payload_n(w, node, i):
    a = answer_n(w, node, i)
    if a["payload"] is None:
        raise AssertionError(f"the answer to call {i} of {node} holds nothing of the test tool's: "
                             f"{a['raw'][:600]!r}")
    return a["payload"]


def started_stderr(w):
    """What the job's started servers wrote to their standard error, as far as drome kept it: every
    `stream` record's artifact, and the text of the node's failure (mcptool.c writes each request's
    method there)."""
    out = []
    for r in w.log().kind("stream"):
        digest = r["body"].get("digest")
        data = w.api.artifact_or_none(digest) if digest else None
        if data:
            out.append(data.decode("utf-8", "replace"))
    try:
        out.append(failed_attempt(w, w.node_name, timeout=5)[2])
    except AssertionError:
        pass
    return "\n".join(out)


# --- units of a started Tool


def tool_units(w, job=None):
    """The containers containerd holds for the job's started Tools: those labelled drome.role tool."""
    from support import runtime
    return [c for c in runtime.containers(**{"drome.job": job or w.job_id, "drome.role": "tool"})]


def no_units_problems(w, timeout=30.0):
    deadline = time.time() + timeout
    left = None
    while time.time() < deadline:
        try:
            left = tool_units(w)
        except Exception as e:  # noqa: BLE001 - reported as what was found
            return [f"the units of the job could not be listed: {e}"]
        listed = [u for u in w.units() if u.get("role") == "tool" and u.get("state") in ("running", "created")]
        if not left and not listed:
            return []
        time.sleep(1)
    return [f"units of the Tool remain: {left}"]
