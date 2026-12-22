# SPDX-License-Identifier: Apache-2.0
"""Area 1.13's support: telling a model how to use a tool (BEHAVIOUR-SPECS.md, 1.13; ARCHITECTURE.md,
"drome's API, from area 1.13").

- **A step that needs this area fails as not implemented** until drome's build lists area 1.13: each
  Given that applies a Tool, and each When, before it is sent.
- **"The Tool probe"** is a Tool of class `reads` named `probe`, on a probe double of its own
  (doubles/probe.py) named `probe`, with what the step declares. **"A test tool server"** is that
  double with its `tools/list` set to the entries the step gives (control `listing`), which counts
  every `tools/list` it answers (control `listings`). "The server's description changes" sets the
  listing again with another description. **"A closed port"** is `mcp://127.0.0.1:<port>/mcp`, a
  port the system gave that nothing listens on.
- **"Applies"** is the owner's apply() of the one Tool manifest, its answer kept as drome's entry
  for it; an apply drome refuses as a whole is kept as an entry `refused` whose reasons are the
  refusal (as area 1.12's support keeps a Model's). "Is refused" is any outcome but `registered`.
- **"Offers"** reads, in each request the test model received for the node, the tool definition
  whose function's name is the Tool's (an `@<version>` suffix left aside), or from area 11.1 that
  of the Tool's call, `<tool>_<call>`: its `description` and its `parameters`.
- **A Tool's definition** is `definition` of `object("Tool", name, version)`, read at the object's
  top or, should drome put it there, in its spec: `{"description", "parameters", "source"}`. From
  area 11.1 a server Tool lists its calls, and the definition is its call's, `calls.<call>.definition`
  (ARCHITECTURE.md, "A Tool is a server (area 11.1)"); the Tool `probe` lists the one call `probe`,
  the name its server lists, and what a step declares for it is declared on that call
  (support/server_calls.py). A request offers that call as `probe_probe` (FS-879).
- **BS-624's and BS-625's sandbox Tool** runs scripts, as area 1.2's `probe-run` does: the image
  `sandbox:1` (doubles/images.py), whose command runs each call's `script`. BS-625's script prints
  each command's output and exit status under "--<name>" lines (programs.script_sections).
- **BS-625's inputs.** `notes` is a program node handing over a JSON string of its own; `ds` is
  area 5.19's Dataset of the owner's, public and trusted, its items `a.md` and `b.md` imported by
  `drome dataset import ds ds-files` from the folder `ds-files` (area 5.21), so that their paths
  are `a.md` and `b.md`. `n1` declares both as inputs.
"""
import copy
import json
import socket

from doubles import control, images, sandbox
from support import objects as ob
from support import programs
from support import projects as pj
from support import registrations as rg
from support import server_calls
from support.records import name_of
from support.world import KNOWN_MODEL, TRUSTED_SOURCE, objects

AREA = "1.13"
PROBE = "probe"
PARAMS = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}
SCRIPT_IMAGE = "sandbox:1"
PARAGRAPH = ("drome-input list", "drome-input read")
DS, DS_FOLDER = "ds", "ds-files"
NOTES = "notes"


def state(w):
    return w.proj.setdefault("tool definitions", {})


def require(w, area=AREA, what="a Tool carries a description and parameters, from its manifest or "
                                  "read once from its MCP server"):
    if area not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {area}, in which "
                             f"{what}")


def params_with_required_string(name):
    got = copy.deepcopy(PARAMS)
    if name != "id":
        got["properties"] = {name: {"type": "string"}}
        got["required"] = [name]
    return got


# --- the test tool server


def server(w, tool=PROBE):
    if tool not in w.doubles:
        w.doubles[tool] = control.probe(tool)
    return w.doubles[tool]


def listing(w, entries, tool=PROBE):
    server(w, tool).control("listing", {"tools": entries})
    state(w)["listing"] = copy.deepcopy(entries)


def entry(name, description, schema):
    return {"name": name, "description": description, "inputSchema": copy.deepcopy(schema)}


def change_description(w, tool=PROBE):
    entries = copy.deepcopy(state(w).get("listing") or [])
    if not entries:
        raise AssertionError("the scenario's server lists nothing whose description could change")
    for e in entries:
        e["description"] = f"{e.get('description')} Changed {programs.nonce()}."
    server(w, tool).control("listing", {"tools": entries})


def listings(w, tool=PROBE):
    return server(w, tool).control("listings")["listings"]


def closed_endpoint(w):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    state(w)["closed"] = port
    return f"mcp://127.0.0.1:{port}/mcp"


# --- the Tool's manifest, and applying it


def manifest(w, name, endpoint, cls="reads", description=None, parameters=None, extra=None):
    """A Tool of `cls` at `endpoint`, declaring what the step gives, its version the next of the
    scenario's."""
    w.versions[name] = w.versions.get(name, 0) + 1
    spec = {"class": cls, "endpoint": endpoint}
    if description is not None:
        spec["description"] = description
    if parameters is not None:
        spec["parameters"] = copy.deepcopy(parameters)
    if "2.5" in w.areas_built():
        spec["source"] = dict(TRUSTED_SOURCE)
    spec.update(extra or {})
    return w.placed({"apiVersion": "drome/v0", "kind": "Tool",
                     "metadata": {"name": name, "version": w.versions[name]},
                     "spec": server_calls.listed(spec, name)})


def apply(w, doc):
    """The owner's apply of one Tool: drome's entry for it, kept as the answer."""
    sent = w.qualify([copy.deepcopy(doc)])
    answer = ob.client_call(w, pj.OWNER, "apply", sent)
    if answer["refused"]:
        got = {"kind": "Tool", "name": doc["metadata"]["name"], "outcome": "refused",
               "reasons": answer["answer"]}
    else:
        got = objects(answer["answer"], sent, expect=False)[0]
    s = state(w)
    s["answer"], s["sent"] = got, doc
    if got.get("outcome") == "registered":
        w.applied.append(doc)
    return got


def answer(w):
    got = state(w).get("answer")
    if got is None:
        raise AssertionError("the owner applied no Tool before this step")
    return got


def registered(w, doc):
    got = apply(w, doc)
    if got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the Tool {doc['metadata']['name']} {got.get('outcome')!r}, not "
                             f"registered: {got.get('reasons')}")
    name = doc["metadata"]["name"]
    w.classes[name] = server_calls.one_call(doc["spec"], name).get("class")
    w.settings.setdefault(name, {})
    return got


def declared_tool(w, description, parameters):
    """BS-621's Tool, applied by the owner."""
    require(w)
    endpoint = server(w).endpoint
    return registered(w, manifest(w, PROBE, endpoint, description=description, parameters=parameters))


def served_tool(w):
    """BS-622's Tool on the scenario's server, declaring neither."""
    require(w)
    return registered(w, manifest(w, PROBE, server(w).endpoint))


def refusal_text(got):
    return json.dumps(got.get("reasons"), ensure_ascii=False) + json.dumps(got, ensure_ascii=False)


def refusal_problems(got, code):
    out = [] if got.get("outcome") not in ("registered", "unchanged") else [
        f"it was {got.get('outcome')}, not refused"]
    if code and code not in refusal_text(got):
        out.append(f"its reasons do not name {code}")
    return out


# --- the definition a version records


def object_of(w, kind, name, version=None):
    if version is None:
        version = w.versions.get(name)
    got = rg.object_or_none(w, kind, name, version)
    if got is None:
        raise AssertionError(f"object({kind}, {name}, {version}) finds no version {version}")
    return got


def call_definition(got, call):
    """The definition the Tool object `got` gives for `call` (ARCHITECTURE.md, "A Tool is a server
    (area 11.1)": `calls.<call>.definition`), at the object's top or in its spec, or None."""
    for where in (got, got.get("spec") or {}):
        entry = (where.get("calls") or {}).get(call) if isinstance(where.get("calls"), dict) else None
        if isinstance(entry, dict) and isinstance(entry.get("definition"), dict):
            return entry["definition"]
    return None


def definition_of(w, name, version=None, call=None):
    """The definition a Tool's version records: for a server Tool, that of `call`, its one call of
    its own name unless given (area 11.1); for one of drome's own Tools, the Tool's, as before."""
    got = object_of(w, "Tool", name, version)
    d = call_definition(got, call or name)
    if d is None:
        d = got.get("definition") if "definition" in got else (got.get("spec") or {}).get("definition")
    if not isinstance(d, dict):
        raise AssertionError(f"object(Tool, {name}) gives no definition: {json.dumps(got)[:600]}")
    return d


def definition_problems(w, name, description, parameters, source):
    d = definition_of(w, name)
    got = (d.get("description"), d.get("parameters"), d.get("source"))
    want = (description, parameters, source)
    return [] if got == want else [f"its definition is {json.dumps(d)[:600]}, not {json.dumps(want)}"]


# --- the requests and what they offer


def requests(w, model=None):
    """Every request the node's model received, summaries left out."""
    model = model or w.node.get("model") or KNOWN_MODEL
    if model not in w.doubles:
        raise AssertionError(f"the scenario has no model {model}")
    got = [e for e in w.doubles[model].received() if not e.get("summary")]
    if not got:
        raise AssertionError(f"{model} received no request")
    return got


def offered(e, tool):
    """The function the request `e` offers for `tool`, or None."""
    for t in (e.get("body") or {}).get("tools") or []:
        f = (t or {}).get("function") or {}
        if name_of(f.get("name") or "") == tool:
            return f
    return None


def offers_problems(entries, tool, check):
    """`check(function)` gives the problems of one offer; every request must offer `tool`."""
    problems = []
    for e in entries:
        f = offered(e, tool)
        if f is None:
            names = [((t or {}).get("function") or {}).get("name") for t in (e.get("body") or {}).get("tools") or []]
            problems.append(f"request {e.get('n')} offers no {tool}, only {names}")
            continue
        problems += [f"request {e.get('n')}: {p}" for p in check(f)]
    return problems


def exact(description, parameters):
    def check(f):
        out = []
        if f.get("description") != description:
            out.append(f"its description is {f.get('description')!r}, not {description!r}")
        if f.get("parameters") != parameters:
            out.append(f"its parameters are {json.dumps(f.get('parameters'))}, not {json.dumps(parameters)}")
        return out
    return check


def paragraph_follows(start):
    """A description that starts with `start` and then holds drome's paragraph on inputs."""
    def check(f):
        d = f.get("description") or ""
        if not d.startswith(start):
            return [f"its description {d!r} does not start with {start!r}"]
        rest = d[len(start):]
        return [f"its description after {start!r} does not name {p!r}: {rest!r}" for p in PARAGRAPH
                if p not in rest]
    return check


# --- the scenario's node and jobs


def agent_node(w, node, tool):
    w.job_name, w.node_name = w.job_name or "j1", node
    w.node.update({"model": KNOWN_MODEL, "tools": [tool]})


def sandbox_tool(w, name, description=None):
    """A sandbox Tool running scripts in SCRIPT_IMAGE, declaring `description`."""
    require(w)
    w.api  # noqa: B018
    try:
        images.script_image(SCRIPT_IMAGE)
    except (images.Unavailable, sandbox.Unavailable) as e:
        raise AssertionError(f"the image {SCRIPT_IMAGE} cannot be built on this host: {e}")
    w.sandboxes[name] = {"image": SCRIPT_IMAGE, "command": list(images.SCRIPT_COMMAND)}
    w.watch_execs()
    settings = {"description": description} if description is not None else {}
    w.add_tool(name, "sandbox", settings)


def two_jobs(w):
    """j1, the scenario's, and then j2, one agent node n2 on the test model granted probe, each run
    until its node has ended."""
    require(w)
    w.job_name, w.node_name = "j1", "n1"
    w.node.update({"model": KNOWN_MODEL, "tools": [PROBE]})
    w.ensure_applied()
    w.settle()
    w.run_helper("j2", [("n2", {"model": KNOWN_MODEL, "tools": [PROBE]})], model=KNOWN_MODEL)


# --- BS-625


def dataset_from_folder(w, a, b):
    from support import folder_imports as fi
    from support import session_imports as si
    require(w)
    si.background(w, DS)
    for name in (a, b):
        fi.text_file(w, f"{DS_FOLDER}/{name}")
    got = fi.run(w, f"drome dataset import {DS} {DS_FOLDER}")
    if got["status"] != 0:
        raise AssertionError(f"the scenario cannot be set up: `drome dataset import {DS} {DS_FOLDER}` "
                             f"failed: {si.said(got)}")
    doc = json.loads(got["stdout"])
    state(w)["items"] = {i.get("path"): i for i in doc.get("items") or []}
    return doc


INPUT_SCRIPT = ("echo --list; drome-input list; s=$?; echo; echo --list-status; echo $s; "
                "echo --notes; drome-input read notes; s=$?; echo; echo --notes-status; echo $s; "
                "echo --other; drome-input read other 2>&1; s=$?; echo; echo --other-status; echo $s")


def reader_node(w, node, notes, dataset, tool="py"):
    """`node`, an agent node on the test model, reading the output of the program node `notes` and
    the Dataset, granted a sandbox Tool whose one call runs INPUT_SCRIPT."""
    require(w)
    w.job_name, w.node_name = w.job_name or "j1", node
    text = json.dumps(f"{notes}-{programs.nonce()}")
    w.program(notes, programs.emit(text))
    w.emitted[notes] = text.encode()
    sandbox_tool(w, tool)
    w.node.update({"model": KNOWN_MODEL, "tools": [tool]})
    w.inputs[node] = [notes]
    w.dataset_inputs[node] = [dataset]
    state(w)["reader"] = {"node": node, "notes": notes, "tool": tool}


def calls_once(w, node):
    s = state(w).get("reader")
    if not s or s["node"] != node:
        raise AssertionError(f"the scenario granted {node} no sandbox Tool whose script reads inputs")
    require(w)
    w.declare_call("script", s["tool"], {"script": INPUT_SCRIPT})
    w.ensure_applied()
    w.settle()


def sections(w):
    got, text = programs.script_sections(w, "script")
    return got, text


def status_of(sec, name):
    lines = [x for x in sec.get(f"{name}-status") or [] if x]
    return lines[0] if lines else None
