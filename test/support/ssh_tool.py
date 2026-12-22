# SPDX-License-Identifier: Apache-2.0
"""Area 1.14's support: the ssh Tool drome ships (BEHAVIOUR-SPECS.md, 1.14; ARCHITECTURE.md, "drome's
API, from area 1.14").

- **A step that needs this area fails as not implemented** until drome's build lists area 1.14: each
  Given that applies the Tool, and each When, before anything is sent.
- **The test ssh servers** `h1` and `h2` are doubles/ssh_server.py, each on its own loopback port with
  a host key of its own, made here (ed25519, asyncssh), accepting the one public key of `k1` for the
  user `t`, running commands in a scratch folder of the scenario's. Both are started whenever the
  Tool is, so that "received no connection" can be read of a host the Tool does not list.
- **`k1`** is a Secret holding the accepted private key, in OpenSSH's format; "a key h1 does not
  accept" is another key of the same kind, accepted by no server.
- **"The ssh Tool"** is the Tool `ssh`: `endpoint: drome:ssh`, `ssh.hosts` listing the hosts the
  scenario names (`h1` alone unless it says otherwise), each at `127.0.0.1` on its server's port,
  the user `t` and its own host key ("a key other than its own" is a host key made for no server);
  `credential: k1`; class `reads` unless a step says otherwise. An `acts` one declares the risk
  class `probe` and the compensation the step gives, `{"command", "reason"}`; "no class" declares
  none, with what `acts` needs. It is applied once, as the owner, before the first job that is
  granted it, with what the Givens said of it.
- **A call** is the test model's response calling `ssh` on `n1`, an agent node on the test model
  granted the Tool (`j1`); one response per call, in the order the step names them. The job is run
  until `n1` has ended.
- **A call's result** is read where drome records it, the output of its settlement (an MCP result
  unwrapped: its text parts, parsed as JSON where they are), and where the model was given it, the
  tool message answering the model's call in a later request. "Refused <code>" and "an error
  <code>" find the code in either, or in a record of the job's log naming the call.
- **BS-631's and BS-639's node** `n1` is an effect node on the test model granted the Tool, under a
  policy naming the tests' user its approver. BS-639's is pre-approved (`preApproved`) for `ssh` at
  the target `h1`, count 2; BS-631's approves each call (`each`) and reads the output of `cfg`, a
  program node that hands over bytes of its own at each attempt (programs.emit_unique), so that
  re-deriving `cfg` (area 2.3's `rederive`) supersedes it.
  "A person allows" and "accepts" are the tests' user answering, through the API, the question that
  names that call.
"""
import base64
import copy
import json
import time

from doubles import control
from support import programs
from support import tool_defs as td
from support.records import name_of
from support.world import KNOWN_MODEL, RUNNING, TRUSTED_SOURCE

AREA = "1.14"
TOOL = "ssh"
SECRET = "k1"
USER = "t"
HOSTS = ("h1", "h2")
RISK = "probe"
WAIT = 90.0


def state(w):
    return w.proj.setdefault("ssh tool", {"hosts": ["h1"], "pinned": {}, "class": "reads",
                                          "key": "accepted"})


def require(w):
    td.require(w, AREA, "drome serves an ssh Tool, `endpoint: drome:ssh`, that runs one command on a "
                        "listed and pinned host")


# --- keys


def asyncssh():
    try:
        import asyncssh as mod
    except ImportError:
        raise AssertionError("the scenario cannot be set up: asyncssh, which the test ssh server and its "
                             "keys need, is not installed (tools/python/specs/requirements.txt)") from None
    return mod


def public_line(key):
    """A key's public half as a known_hosts line holds it, without a comment."""
    parts = key.export_public_key("openssh").decode().split()
    return f"{parts[0]} {parts[1]}"


def keys(w):
    s = state(w)
    if "keys" not in s:
        a = asyncssh()
        folder = w.tmp / "ssh"
        folder.mkdir(exist_ok=True)
        made = {}
        for name in ("h1", "h2", "stranger", "client", "refused"):
            made[name] = a.generate_private_key("ssh-ed25519")
        for name in HOSTS:
            made[name].write_private_key(str(folder / f"{name}.key"))
        accepted = folder / "client.pub"
        accepted.write_text(made["client"].export_public_key("openssh").decode())
        s["keys"] = {"objects": made, "folder": folder, "accepted": accepted}
    return s["keys"]


def private_text(w, which):
    return keys(w)["objects"][which].export_private_key("openssh").decode()


# --- the servers


def servers(w):
    s = state(w)
    if "servers" not in s:
        k = keys(w)
        s["servers"] = {}
        for name in HOSTS:
            root = w.tmp / "ssh" / f"{name}-root"
            root.mkdir(exist_ok=True)
            try:
                srv = control.ssh(name, k["folder"] / f"{name}.key", k["accepted"], USER, root)
            except RuntimeError as e:
                raise AssertionError(f"the scenario cannot be set up: the test ssh server {name} did not start: "
                                     f"{e}") from None
            w.doubles[f"ssh-{name}"] = srv
            s["servers"][name] = srv
    return s["servers"]


def events(w, host, kind=None):
    got = servers(w)[host].received()
    return [e for e in got if kind is None or e.get("event") == kind]


# --- the Tool


def host_entry(w, name):
    srv = servers(w)[name]
    pinned = state(w)["pinned"].get(name, "own")
    key = keys(w)["objects"][name if pinned == "own" else "stranger"]
    return {"name": name, "address": "127.0.0.1", "port": srv.ssh_port, "user": USER,
            "hostKey": public_line(key)}


def manifest(w, cls="default", compensation="default", description=None):
    s = state(w)
    cls = s["class"] if cls == "default" else cls
    compensation = s.get("compensation") if compensation == "default" else compensation
    description = s.get("description") if description is None else description
    w.versions[TOOL] = w.versions.get(TOOL, 0) + 1
    spec = {"endpoint": "drome:ssh", "ssh": {"hosts": [host_entry(w, h) for h in s["hosts"]]},
            "credential": SECRET}
    if cls is not None:
        spec["class"] = cls
    if cls in ("acts", None):
        spec["riskClass"] = RISK
    if compensation is not None:
        spec["compensation"] = copy.deepcopy(compensation)
    if description is not None:
        spec["description"] = description
    if s.get("timeout") is not None:
        spec["timeoutSeconds"] = s["timeout"]
    if "2.5" in w.areas_built():
        spec["source"] = dict(TRUSTED_SOURCE)
    return w.placed({"apiVersion": "drome/v0", "kind": "Tool",
                     "metadata": {"name": TOOL, "version": w.versions[TOOL]}, "spec": spec})


def compensation_command(command):
    return {"command": command, "reason": "a test host: the command undoes what the act did there"}


def secret(w):
    s = state(w)
    if s.get("secret applied"):
        return
    which = "client" if s["key"] == "accepted" else "refused"
    value = private_text(w, which)
    w.values[SECRET] = value
    w.versions[SECRET] = w.versions.get(SECRET, 0) + 1
    w.apply([{"apiVersion": "drome/v0", "kind": "Secret",
              "metadata": {"name": SECRET, "version": w.versions[SECRET]}, "spec": {"value": value}}])
    s["secret applied"] = True


def ensure_tool(w):
    """The Secret and the Tool, applied once, as the Givens left them."""
    s = state(w)
    if s.get("applied"):
        return
    require(w)
    servers(w)
    secret(w)
    td.registered(w, manifest(w))
    s["applied"] = True


def apply_variant(w, cls, compensation):
    """BS-630: the owner's apply of the Tool as the row declares it, its answer kept."""
    require(w)
    servers(w)
    secret(w)
    td.state(w)["declared"] = {"class": cls}
    return td.apply(w, manifest(w, cls=cls, compensation=compensation))


# --- the node and its calls


def agent_node(w, node="n1"):
    w.job_name, w.node_name = w.job_name or "j1", node
    if not w.node.get("model"):
        w.node.update({"model": KNOWN_MODEL, "tools": [TOOL]})


def call_args(host, command, stdin=None):
    args = {"host": host, "command": command}
    if stdin is not None:
        args["stdin"] = stdin
    return args


def calls(w, specs, node="n1"):
    """Each (alias, arguments) one response of the test model, then the job run until `node` ends."""
    require(w)
    agent_node(w, node)
    ensure_tool(w)
    for alias, args in specs:
        w.declare_call(alias, TOOL, args)
    s = state(w)
    s["calls"] = [alias for alias, _ in specs]
    s["started"] = time.time()
    w.ensure_applied()
    w.settle()


def last_alias(w):
    got = state(w).get("calls") or []
    if not got:
        raise AssertionError("the test model made no call to the ssh Tool before this step")
    return got[-1]


# --- a call's result


def unwrap(value):
    """An MCP result's text parts, parsed as JSON where they are; anything else as it is."""
    if isinstance(value, (bytes, bytearray)):
        value = value.decode("utf-8", "replace")
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return value
    if isinstance(value, dict) and isinstance(value.get("content"), list):
        texts = [p.get("text", "") for p in value["content"] if isinstance(p, dict)]
        inner = unwrap("".join(texts)) if texts else None
        if isinstance(value.get("structuredContent"), dict):
            inner = value["structuredContent"]
        if isinstance(inner, dict):
            return dict(inner, isError=value.get("isError", inner.get("isError")))
        return {"text": inner, "isError": value.get("isError")}
    if isinstance(value, str):
        return unwrap(value)
    return value


def model_results(w, args, tool=TOOL):
    """What the model was given for each of its calls to `tool` with `args`: the tool messages
    answering them, in order."""
    out = []
    for e in td.requests(w):
        msgs = (e.get("body") or {}).get("messages") or []
        ids = set()
        for m in msgs:
            for tc in m.get("tool_calls") or [] if m.get("role") == "assistant" else []:
                f = tc.get("function") or {}
                try:
                    a = json.loads(f.get("arguments") or "{}")
                except ValueError:
                    a = None
                if name_of(f.get("name") or "") == tool and a == args:
                    ids.add(tc.get("id"))
        for m in msgs:
            if m.get("role") == "tool" and m.get("tool_call_id") in ids:
                c = m.get("content")
                text = "".join(p.get("text", "") for p in c if isinstance(p, dict)) if isinstance(c, list) else c
                out.append(text)
    return out


def outcome(w, alias):
    """{"result": the settled result unwrapped, or the model's, "texts": every text that names the
    call's end, "records": the log's records naming the call but its intent}."""
    log = w.log()
    c = w.call(alias)
    try:
        call = w.call_id(alias, log)
    except AssertionError:
        call = None
    records, texts, result = [], [], None
    if call:
        for r in log.records:
            if r.get("kind") == "intent" or call not in json.dumps(r.get("body")):
                continue
            records.append(r)
            texts.append(json.dumps(r.get("body"), ensure_ascii=False))
            out = (r.get("body") or {}).get("output") if r.get("kind") == "settlement" else None
            if out:
                data = w.api.artifact_or_none(out)
                if data is not None:
                    texts.append(data.decode("utf-8", "replace"))
                    result = unwrap(data)
    seen = model_results(w, c.args, c.target)
    texts += [s for s in seen if isinstance(s, str)]
    if result is None and seen:
        result = unwrap(seen[-1])
    return {"result": result, "texts": texts, "records": records, "call": call, "model": seen}


def said(o):
    return json.dumps({"result": o["result"], "records": [r.get("kind") for r in o["records"]],
                       "model": o["model"]}, ensure_ascii=False)[:900]


def is_error(o):
    r = o["result"]
    if isinstance(r, dict) and (r.get("isError") or "error" in r):
        return True
    outcomes = [(rec.get("body") or {}).get("outcome") for rec in o["records"]]
    return any(x not in (None, "success", "succeeded") for x in outcomes)


def result_fields(o):
    r = o["result"]
    if not isinstance(r, dict):
        raise AssertionError(f"the call's result is not an object with exitStatus, stdout and stderr: {said(o)}")
    return r


# --- the key's text, wherever it must not be


def key_fragments(w):
    """The lines of the private key's base64 body, and the body whole."""
    text = w.values.get(SECRET) or ""
    lines = [x.strip() for x in text.splitlines() if x.strip() and not x.startswith("-----")]
    body = "".join(lines)
    return [x for x in lines if len(x) >= 24] + ([body] if body else [])


def key_places(w):
    """{where: text} for every place the key must not be."""
    places = {}
    for name, d in w.doubles.items():
        if name in w.models:
            for e in d.received():
                places[f"request {e.get('n')} to {name}"] = json.dumps(e, ensure_ascii=False)
    places["the job's log"] = json.dumps(w.api.view(job=w.job_id, show="log"), ensure_ascii=False)
    for alias in state(w).get("calls") or []:
        o = outcome(w, alias)
        places[f"the answer to {alias}"] = "\n".join(o["texts"])
    return places


def key_problems(w):
    frags = key_fragments(w)
    if not frags:
        raise AssertionError("the scenario's Secret holds no key")
    out = []
    for where, text in key_places(w).items():
        for f in frags:
            if f in text or base64.b64encode(f.encode()).decode() in text:
                out.append(f"{where} holds the key's text")
                break
    return out


# --- BS-631


def effect_node(w, node, host=None, n=None, cfg=None):
    """`node`, an effect node on the test model granted the Tool, under a policy naming the tests'
    user its approver: pre-approved for `n` calls to `host` when given, else approving each call
    (mode `each`); reading the output of `cfg`, a program node handing over bytes of its own at
    each attempt, when given."""
    require(w)
    w.job_name, w.node_name = w.job_name or "j1", node
    w.node.clear()
    approval = ({"mode": "preApproved", "tools": [TOOL], "targets": [host], "count": n} if host
                else {"mode": "each"})
    w.node.update({"kind": "effect", "model": KNOWN_MODEL, "tools": [TOOL], "approval": approval})
    if cfg:
        w.program(cfg, programs.emit_unique(cfg))
        w.inputs[node] = [cfg]
    # The tests' user approves, and tm counts its requests across attempts: the attempt after the
    # one that asked starts afresh, and is answered with the next step, not the call again.
    w.approvals_by_me()
    state(w)["effect"] = {"node": node, "cfg": cfg}


def question_naming(w, alias, open_only=True):
    call = None
    try:
        call = w.call_id(alias)
    except AssertionError:
        pass
    found = [q for q in w.questions(w.node_name, open_only=open_only)
             if call and (q.get("names") or {}).get("call") == call]
    return found


def acting_calls(w, specs, allow_alias):
    """The calls, the person allowing `allow_alias` once it waits, the job run until n1 ends."""
    require(w)
    ensure_tool(w)
    for alias, args in specs:
        w.declare_call(alias, TOOL, args)
    s = state(w)
    s["calls"] = [alias for alias, _ in specs]
    w.ensure_applied()
    q = w.wait_for(f"the question of {allow_alias}", lambda: question_naming(w, allow_alias), WAIT)
    s["allowed question"] = q[0].get("question")
    w.answer_question(q[0]["question"], "allow")
    # `blocked` is waiting on the question just answered, not an end: n1 leaves it once drome reads
    # the answer, and the scenarios' n1 then ends, its last call made (BS-631, BS-639).
    try:
        w.wait_for(f"{w.node_name} ended",
                   lambda: w.node_info(w.node_name).get("state") not in RUNNING | {None, "blocked"}, WAIT)
    except AssertionError as e:
        open_qs = [{k: x.get(k) for k in ("question", "names", "addressedTo", "kind")}
                   for x in w.questions(w.node_name)]
        raise AssertionError(f"{e}: {w.node_name} is {w.node_info(w.node_name).get('state')!r}, "
                             f"its open questions {open_qs}") from None


def supersede_and_accept(w, cfg, alias):
    """Re-derives cfg; once n1 asks about the act of `alias`, the person accepts its compensation."""
    s = state(w)
    s["attempts before"] = len(w.log().attempts_of(w.node_name))
    w.api.rederive(w.job_id, cfg)
    log_call = w.call_id(alias)
    q = w.wait_for(f"the question offering the compensation of {alias}", lambda: [
        x for x in w.questions(w.node_name) if (x.get("names") or {}).get("call") == log_call
        and x.get("question") != s.get("allowed question")], WAIT)
    s["compensation question"] = q[0]["question"]
    w.api.answer(w.job_id, q[0]["question"], "accept")
    w.wait_for(f"the compensation of {alias} settled", lambda: [
        r for r in w.log().kind("intent") if (r["body"].get("by") == "drome"
                                              and r["body"].get("compensates") == log_call)], WAIT)
