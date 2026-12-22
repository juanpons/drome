# SPDX-License-Identifier: Apache-2.0
"""Area 10.8's support: academia's tools (BEHAVIOUR-SPECS.md, 10.8; ARCHITECTURE.md, "academia's
tools, from area 10.8"; specs/TOOLS.md).

- **A step that needs this area fails as not implemented** until drome's build lists area 10.8,
  and one that needs academia until the image the pin names is in containerd's namespace `drome`
  (support/academia.py, image).
- **"academia serve at an endpoint on the test host"** is `academia serve --http 127.0.0.1:<port>
  --state /state` run from academia's image on the host's network (doubles/rootfs.py, start), as
  area 7.4 runs `academia pack`: with no drome, a folder of the scenario's own bound at `/state`,
  and `--device` when the step gives one. The port is one the system chose, taken a moment before
  the server starts, and another is tried when the server does not come up on it. Its endpoint is
  `mcp://127.0.0.1:<port>/mcp`, the path the specs' own examples give. The test speaks to it with
  its own client (support/tool_client.py), declaring tasks, and puts each artifact a call names
  by TOOLS.md's T-12 before the call.
- **"The folder"** of area 10.12 (FS-863) is a directory of the scenario's own whose parent is
  bound into the image at FILES_ROOT, the server started with `--files FILES_ROOT/<its name>`: a
  path the server is given is relative to it, and what lies beside it in that parent is outside
  it (support/outside_clients.py).
- **"The tools of academia serve are listed"**, and **"<tool> of academia serve is called"**, at
  that endpoint: the specs do not say where, and the server is one program in both.
- **The tiny model** is the packed tiny-llama of area 7.4 (support/academia.py, packed_base);
  **two examples** are two of that area's training examples, the scenario's own.
- **"The academia Tool <name>"** is a started Tool of class `reads` named as the tool it calls,
  its `server` academia's image and `academia serve`, declaring neither description nor
  parameters, so that drome reads them from the server (FS-781). "Declares n MiB of state" is its
  `stateMiB`; "declares no GPU" is a Tool with no `resources.gpus`. It is applied by the Given
  that names it, or else by the first training node of it.
- **"A training node"** is a program node of j1 in the tests' program image, granted the Tool
  and the REPORTER, with the inputs the step names: the Model `tiny`, whose weights are the tiny
  model, and the Dataset `pairs`, of two training examples unless a step says otherwise, both
  applied by the first step that needs them. Its script writes the arguments to `args.json` and
  runs `drome-call --input model=<model> --input examples=<dataset> --output weights <tool>
  args.json`, reporting what it printed through the REPORTER as area 10.5's commands are, and
  exits with its status. Its arguments are the options under FS-804's names: `steps`,
  `checkpoint_every`, `device`. Its output contract is area 7.4's, a Check that passes any
  output that is there. "When the job runs" is area 10.5's run (support/drome_call.py), which
  this module's nodes join by naming themselves there.
- **"Whose first attempt's training exits after step n"** is the test's option of area 7.4 as
  an argument, `test_exit_after_step`, as every test-only option travels (the coordinating
  session, 2026-11-22); the node declares one transient retry, as BS-522's does. **The second
  job** of BS-791 is the first's manifest under another name, admitted once the first has
  published, its node's arguments the same but the stop: the Tool's state is keyed by `model`
  and `examples` (FS-809), so it would find what the first left, had the first left anything.
- **A Tool that declares state names its key** (specs-tools-v4, FS-809): `stateKey` is `[model,
  examples]` for `train` and `[text]` for `pretrain`, wherever this support declares `stateMiB`.
- **A node's checkpoint is its call's `/state`** (FS-806, FS-839): `left(w, node)` gives the
  `stateBytes` of the settlements of the node's calls of its Tool, and `last_step` the step the
  last status of its last call names. "No checkpoint" is no `stateBytes` above 0; "the
  checkpoint is that of its step n" is `stateBytes` above 0 and that last status naming step n.
- **BS-785** (specs-academia-pin-v1) runs `drome tool check --image <the academia image> --
  academia serve`, and `drome tool check <the endpoint> --call validate <file> --artifact file`
  against the server above, the file giving `{"kind": "chat"}` (FS-803's Verify); the binary is
  the scenario's drome's, stopped first, as area 10.7's check is run.
- **"The tool's result"** is the settled output of the node's call of the Tool, read from the
  job's log; `drome/class` and `drome/complaint` are looked for at any depth of it, also inside
  a string that is JSON, since the specs do not fix the shape drome records a result in.
- **"Status messages"** are the job's `task-status` records of that call (ARCHITECTURE.md, "A
  kept run"), or any record naming the call whose kind holds "status", as area 10.2 reads them.
"""
import copy
import json
import re
import socket
import time

from doubles import rootfs
from doubles.control import launch
from support import academia as ac
from support import drome_call as dc
from support import ext_tools as xt
from support import program_commands as pc
from support import programs
from support import tool_client as tc
from support.records import written

AREA = "10.8"
STARTED = "10.3"            # the area a started Tool is registered under (support/ext_tools.py)
TOOLS = ("train", "pretrain", "corpus")
SERVE = "academia serve"
MODEL, PAIRS = "tiny", "pairs"
PATH = "/mcp"
SERVE_WAIT = 120.0
FILES_ROOT = "/files-root"   # where the parent of area 10.12's folder is bound in the image
CALL_WAIT = 900.0
OUTPUTS = {"train": "weights", "pretrain": "weights", "corpus": "item"}
STATE_KEY = {"train": ["model", "examples"], "pretrain": ["text"]}   # FS-809
OPTION = re.compile(r"--[a-z]")
INTEGER = re.compile(r"-?\d+")
NUMBER = re.compile(r"-?(\d+\.\d*|\.\d+|\d+)([eE][-+]?\d+)?")


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which "
                             "academia's training is three tools of academia serve")


def state(w):
    return xt.state(w).setdefault("academia tools", {})


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


# --- academia serve at an endpoint, with no drome


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def files_binds(files):
    """The binds and the option that give the server the folder `files` (FS-863): its parent bound
    at FILES_ROOT, so that what lies beside the folder is on the server's host and outside it."""
    if files is None:
        return [], []
    return [(str(files.parent), FILES_ROOT, False)], ["--files", f"{FILES_ROOT}/{files.name}"]


def serve(w, device=None, files=None):
    """`academia serve --http` on the test host, started once for the scenario: its client. With
    `files`, a folder of the scenario's own, it is started with `--files` naming it (area 10.12)."""
    s = state(w)
    if "client" in s:
        if device != s.get("device"):
            raise AssertionError(f"academia serve runs with the device {s.get('device')!r}, not {device!r}")
        if files is not None and files != s.get("files"):
            raise AssertionError(f"academia serve runs with the folder {s.get('files')!r}, not {files!r}")
        return s["client"]
    require(w)
    ref, digest = ac.image()
    folder = w.tmp / "academia-state"
    folder.mkdir(exist_ok=True)
    folder.chmod(0o777)
    binds, options = files_binds(files)
    said = ""
    for _ in range(3):
        port = free_port()
        command = ["academia", "serve", "--http", f"127.0.0.1:{port}", "--state", "/state", *options]
        if device:
            command += ["--device", device]
        try:
            server = rootfs.start(ref, digest, command, [(str(folder), "/state", False), *binds], net=True,
                                  launch=launch)
        except rootfs.Failed as e:
            raise AssertionError(f"running the academia image: {e}") from None
        w.watchers.append(server)
        client = tc.Endpoint(f"http://127.0.0.1:{port}{PATH}")
        if answers(server, client):
            s.update(client=client, server=server, device=device, files=files,
                     endpoint=f"mcp://127.0.0.1:{port}{PATH}")
            return client
        said = server.output()
        server.stop()
    raise AssertionError(f"not implemented: `{' '.join(command)}` in academia's image ended, or answered "
                         f"no server/discover within {SERVE_WAIT:.0f} s; it wrote {said[-800:]!r}")


def endpoint(w):
    serve(w, state(w).get("device"))
    return state(w)["endpoint"]


def answers(server, client):
    deadline = time.monotonic() + SERVE_WAIT
    while time.monotonic() < deadline:
        if not server.alive():
            return False
        try:
            got = client.ask("server/discover", timeout=5)["result"]
            if tc.is_test_tools(got):
                return False   # another scenario's test tool server has the port: try another
            if got is not None:
                return True
        except (tc.Refused, OSError):
            pass
        time.sleep(0.5)
    return False


def tiny():
    return ac.packed_base()


def call(w, tool, arguments, artifacts):
    """One call of `tool` at the endpoint: `artifacts`, {argument: bytes or [bytes]}, put and
    named, beside `arguments`. Kept as the scenario's last call."""
    client = serve(w, state(w).get("device"))
    args = dict(arguments)
    sent = {}
    try:
        for name, data in artifacts.items():
            if isinstance(data, list):
                args[name] = [client.put(d) for d in data]
                sent[name] = [a["artifact"].split(":", 1)[1] for a in args[name]]
            else:
                args[name] = client.put(data)
                sent[name] = args[name]["artifact"].split(":", 1)[1]
        got = client.call(tool, args, wait=CALL_WAIT)
    except tc.Refused as e:
        raise AssertionError(f"{tool} of {SERVE}: {e}; the server wrote {state(w)['server'].output()[-600:]!r}") \
            from None
    got.update(tool=tool, arguments=args, sent=sent)
    state(w)["call"] = got
    return got


# --- the Model and the Dataset of a training node


def model(w, name):
    """The Model `name`, version 1, whose weights are the tiny model: their digest."""
    s = state(w)
    if name in s.setdefault("models", {}):
        return s["models"][name]
    require(w)
    data = tiny()
    if ac.BASE_DATASET not in w.datasets:
        ac.declare_dataset(w, ac.BASE_DATASET, copy.deepcopy(ac.PUBLIC))
    digest = ac.import_bytes(w, ac.BASE_DATASET, data)["digest"]
    w.apply([ac.model_doc(w, name, 1, digest)])
    s["models"][name] = digest
    return digest


def dataset(w, name, good=2, bad=False):
    """The Dataset `name` of `good` training examples, and with `bad` one item that is not one, its
    last message the user's, as BS-521's is."""
    s = state(w)
    if name in s.setdefault("datasets", {}):
        return s["datasets"][name]
    require(w)
    ac.declare_dataset(w, name, copy.deepcopy(ac.PUBLIC))
    nonce = programs.nonce()
    got = {"examples": [], "bad": None}
    for i in range(1, good + 1):
        got["examples"].append(ac.import_bytes(w, name, json.dumps(ac.example(i, nonce)).encode())["digest"])
    if bad:
        item = {"messages": [{"role": "assistant", "content": f"Ready. ({nonce})"},
                             {"role": "user", "content": f"Say the colour of item 9. ({nonce})"}]}
        got["bad"] = ac.import_bytes(w, name, json.dumps(item).encode())["digest"]
    got["version"] = ac.got_version(w, name)
    s["datasets"][name] = got
    return got


# --- the academia Tool, and a training node of it


def arguments_of(args):
    """A command's options as a tool's arguments (FS-804): each under its name without the dashes
    and with `_` for `-`, a number where its text is one, and true for an option with no value."""
    out, i = {}, 0
    args = [str(a) for a in args]
    while i < len(args):
        flag = args[i]
        if not OPTION.match(flag):
            raise AssertionError(f"{flag!r} is no option, among {args}")
        key = flag[2:].replace("-", "_")
        if i + 1 < len(args) and not OPTION.match(args[i + 1]):
            text = args[i + 1]
            i += 2
            if INTEGER.fullmatch(text):
                out[key] = int(text)
            elif NUMBER.fullmatch(text):
                out[key] = float(text)
            else:
                out[key] = text
        else:
            out[key] = True
            i += 1
    return out


def output_of(tool_name, args):
    return "report" if "--trial" in [str(a) for a in args] else OUTPUTS[tool_name]


def call_script(node, tool_name, inputs, args, report=True):
    """The command of a node that calls `tool_name` with a command's options `args`."""
    return script(node, tool_name, inputs, arguments_of(args), output_of(tool_name, args), report)


def gpus_declared(w, name):
    return (((state(w).get("declared") or {}).get(name) or {}).get("resources") or {}).get("gpus")


def tool_spec(name, state_mib=None, resources=None, options=(), image=None):
    server = {"image": image or ac.image_ref(), "command": ["academia", "serve", *options]}
    if state_mib:
        server["stateMiB"] = int(state_mib)
        if name in STATE_KEY:
            server["stateKey"] = list(STATE_KEY[name])
    spec = {"server": server}
    if resources:
        spec["resources"] = dict(resources)
    return spec


def tool(w, name, **kw):
    """The academia Tool `name`, applied as the scenario's Givens have described it so far."""
    if name not in TOOLS:
        raise AssertionError(f"academia serve has the tools {', '.join(TOOLS)}, not {name}")
    require(w)
    s = state(w)
    declared = s.setdefault("declared", {}).setdefault(name, {})
    declared.update(kw)
    if not s.get("check_hooked"):
        s["check_hooked"] = True
        w.before_apply.append(lambda: ac.ensure_bytes_check(w))
    return declared


def apply_tool(w, name, **change):
    declared = dict(state(w).setdefault("declared", {}).setdefault(name, {}), **change)
    doc = xt.register(w, name, tool_spec(name, **declared), STARTED)
    state(w).setdefault("applied", {})[name] = doc
    return doc


def script(node, tool, inputs, arguments, output, report=True):
    """The node's command: the arguments written, one drome-call, reported through the REPORTER
    unless `report` is false, and its status."""
    words = ["drome-call"]
    for argument, name in inputs:
        words += ["--input", f"{argument}={name}"]
    words += ["--output", output, tool, "args.json"]
    words = [programs.q(x) for x in words]
    run = pc.run_reported(node, "drome-call", words) if report else " ".join(words) + "; s=$?"
    return "; ".join([pc.in_tmp(), f"printf %s {programs.q(json.dumps(arguments, sort_keys=True))} > args.json",
                      run, 'exit "$s"'])


def training_node(w, node, tool_name, arguments, model_name=MODEL, dataset_name=PAIRS, exit_after=None):
    """`node`, a training node of the academia Tool `tool_name` with `arguments`, reading the Model
    and the Dataset; with `exit_after`, its first attempt's training exits after that step."""
    the("Tool", tool_name, "train")
    s = state(w)
    if exit_after is not None:
        arguments = dict(arguments, test_exit_after_step=exit_after)
    tool(w, tool_name)
    model(w, model_name)
    dataset(w, dataset_name)
    apply_tool(w, tool_name)
    spec = xt.program_node(w, node, [tool_name])
    spec["output"] = copy.deepcopy(ac.WEIGHTS_OUTPUT)
    spec["recovery"] = {"transient": {"retries": 1 if exit_after is not None else 0}}
    xt.set_script(w, node, script(node, tool_name, [("model", model_name), ("examples", dataset_name)],
                                  arguments, OUTPUTS[tool_name]))
    w.model_inputs[node] = [model_name]
    w.dataset_inputs[node] = [dataset_name]
    s.update(node=node, tool=tool_name, arguments=dict(arguments), model=model_name, dataset=dataset_name,
             exit_after=exit_after)
    ac.state(w).setdefault("called", {})[node] = (tool_name, [("model", model_name), ("examples", dataset_name)])
    # "When the job runs" is area 10.5's run, of the node that scenario names (support/drome_call.py).
    dc.state(w).update(node=node, tool=tool_name, commands=[])
    return spec


def node_of(w):
    got = state(w).get("node")
    if got is None:
        raise AssertionError("the scenario declared no training node")
    return got


def second_job(w, name="j2"):
    """A second job with the same inputs, and the same arguments but the stop, admitted once the
    first has published: its id."""
    s = state(w)
    node = node_of(w)
    ac.wait_published(w, node)
    arguments = {k: v for k, v in s["arguments"].items() if k != "test_exit_after_step"}
    xt.set_script(w, node, script(node, s["tool"], [("model", s["model"]), ("examples", s["dataset"])],
                                  arguments, OUTPUTS[s["tool"]]))
    doc = w.job_manifest()
    doc["metadata"]["name"] = name
    got = w.apply([doc])[0]
    if not got.get("job"):
        raise AssertionError(f"the second job was not admitted: {got}")
    w.helper_jobs.append(got["job"])
    s["second"] = got["job"]
    return got["job"]


def academia_json(w, job=None):
    """The `academia.json` of the node's published output in `job`, the scenario's own if None."""
    node = node_of(w)
    digest = ac.wait_published(w, node, job)[-1].get("artifact")
    return ac.manifest(ac.members(bytes(w.api.artifact(digest))), f"the output of {node}")


# --- the node's call, as the job's log has it


def called(w, node=None):
    """(node, the Tool it calls): the scenario's training node, or a closed area's `node`."""
    if node is None:
        return node_of(w), state(w)["tool"]
    got = (ac.state(w).get("called") or {}).get(node)
    if got is None:
        raise AssertionError(f"{node} is no node that calls one of academia's Tools")
    return node, got[0]


def status_records(w, log, call):
    """[(position in the log, message)] of the status records of `call`."""
    out = []
    for i, r in enumerate(log.records):
        body = r.get("body") or {}
        if "status" not in str(r.get("kind")) or body.get("call") != call:
            continue
        message = body.get("message")
        if not isinstance(message, str):
            try:
                message = written(w.api, r).get("message")
            except AssertionError:
                message = None
        if isinstance(message, str):
            out.append((i, message))
    return out


def the_call(w, timeout=ac.TRAIN_WAIT, job=None):
    """(call id, log) of the node's first call of its Tool, once it has settled or the node's
    attempt has ended."""
    node, name = node_of(w), state(w)["tool"]

    def found():
        log = ac.log(w, job)
        calls = xt.calls_of(w, node, name, log)
        if calls and (log.settlements(calls[0][0]) or ac.ended(log, node)):
            return calls[0][0], log
        return None
    try:
        return w.wait_for(f"a call of {name} by {node}", found, timeout)
    except AssertionError as e:
        from support import outputs as op
        raise AssertionError(f"{e}; {op.node_story(w, node)}") from None


def find(value, key, out=None, depth=0):
    """Every value under `key` in `value`, at any depth, also inside a string that is JSON."""
    out = [] if out is None else out
    if depth > 10:
        return out
    if isinstance(value, dict):
        for k, v in value.items():
            if k == key:
                out.append(v)
            find(v, key, out, depth + 1)
    elif isinstance(value, list):
        for v in value:
            find(v, key, out, depth + 1)
    elif isinstance(value, str) and "{" in value:
        try:
            find(json.loads(value), key, out, depth + 1)
        except ValueError:
            pass
    return out


def tool_result(w):
    """The tool's result as the call settled with it: (the settled text, that text read as JSON
    where it is JSON)."""
    call, log = the_call(w)
    text = xt.settled_text(w, call, log)
    if text is None:
        from support import outputs as op
        raise AssertionError(f"the call {call} of {state(w)['tool']} did not settle; "
                             f"{op.node_story(w, node_of(w))}")
    try:
        return text, json.loads(text)
    except ValueError:
        return text, text


def is_error(doc):
    return True in find(doc, "isError")


def statuses(w):
    """[(position in the log, message)] of the call's status records, and the position of its
    settlement, None when it has none."""
    call, log = the_call(w)
    out = status_records(w, log, call)
    settled = [i for i, r in enumerate(log.records)
               if r.get("kind") == "settlement" and (r.get("body") or {}).get("call") == call]
    return out, (settled[0] if settled else None)


def step_of(message):
    """The step a status message names, `step <n> of <total>`: (n, total), or None."""
    m = re.search(r"\bstep (\d+) of (\d+)\b", message)
    return (int(m.group(1)), int(m.group(2))) if m else None


# --- BS-785: drome tool check on the academia the pin names


def check(w, args):
    """`drome tool check <args>`, with no drome of the scenario's serving: {"args", "status",
    "out", "err"}. Area 10.7's own run is in its step module, which another cannot import."""
    import subprocess
    require(w)
    bin_ = str(w.drome.bin)
    w.drome.stop()
    try:
        r = subprocess.run([bin_, "tool", "check", *args], capture_output=True, timeout=CALL_WAIT,
                           cwd=str(w.tmp))
    except subprocess.TimeoutExpired:
        raise AssertionError(f"`drome tool check {' '.join(args)}` did not end within {CALL_WAIT:.0f} s")             from None
    got = {"args": args, "status": r.returncode, "out": r.stdout.decode("utf-8", "replace"),
           "err": r.stderr.decode("utf-8", "replace")}
    state(w)["check"] = got
    return got


def check_args(w, call_tool, kind, argument):
    """The file of the check's call, giving the kind, and its options: `--call <tool> <file>
    --artifact <argument>` (FS-803's Verify: `--call validate args.json --artifact file`, `args.json`
    giving the kind `chat`)."""
    path = w.tmp / "check-args.json"
    path.write_text(json.dumps({"kind": kind}), encoding="utf-8")
    return ["--call", call_tool, str(path), "--artifact", argument]
