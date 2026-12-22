# SPDX-License-Identifier: Apache-2.0
"""Area 11.5's support: `calls` and `call` (BEHAVIOUR-SPECS.md, 11.5; ARCHITECTURE.md, "`calls` and
`call` (area 11.5)"). It builds on the section's shared support (support/plugins.py).

- **A step that needs this area fails as not implemented** until drome's build lists area 11.5:
  each Given that sets something up and each When, before anything is sent.
- **Who is who.** `owner` is the tests' own user, a member of `default` and of `pa`. `sa` is the
  Unix user `sa` (support/answerers.py), a member of `pa` who may declare Jobs, whose entry lists
  the tools its scenario says; `default` is not declared, so `sa` is its member too (area 6.1).
  Every call and listing therefore names `pa`, whoever makes it.
- **"The Tool `kit`"** is the section's, declared into `pa`; `slow` and `make` are listed by its
  server and its manifest where a scenario names them, both of class `reads`. A scenario that
  gives no Given of its own has `kit` as the preamble says, set up by its When.
- **"The project of refusals"** is `pa` holding `kit`; `far`, a Tool on a test tool server of its
  own, declared `outside: true` and not approved; `old`, installed from a test tool server of its
  own that brings a template listing `read`, which then served another description of `read`
  and, once the test clock had moved 61 seconds, was called by a node of a job of the owner's, so
  that it reads `changed` (FS-903); and `router`, drome's ssh Tool, naming a host no one reaches.
- **A surface a step does not name** is the API, as that caller: `POST /v0/call`, `GET /v0/calls`,
  `GET /v0/calls/<id>` and `DELETE /v0/calls/<id>`, each through the client's `_json`, in the
  tests' own process for the owner and in one of `sa`'s for `sa`.
- **What `calls` answers** is `{calls: [...]}`, with or without `made`, and an entry's reference is
  its `call`, `<tool>.<call>` (ARCHITECTURE.md, "`GET /v0/calls`", specs-11-v2); a record's
  `caller` is the principal's name as a project's members give it.
- **A direct call's answer** is `{id, tool, version, outcome, result: {text, structuredContent,
  isError}, labels}`; a read by its id answers the outcome, the tool's `statusMessage` while it
  works, and the result once it has ended.
- **"The store of `pa` holds the artifact a1"**: a job of `pa`, the owner's, whose one program
  node hands over bytes of the scenario's own; a1 is that output. `d2` is a digest of 64
  hexadecimal characters drome never saw.
- **BS-917's node** is a program of a job of `pa` under a Policy of `pa` whose placement leaves
  `kit` out for internal and for private content: it calls `private-src`, a reads Tool of `pa`
  whose results are private to `p-1`, and then `kit.read`.
- **BS-918's policy** is the Policy `pa` names as its own, which names the use restriction
  `research-only`: "every use restriction the policy names" is that one.
- **BS-926's Tools** are the started test tool in an image of the scenario's own
  (plugins.tool_image), listing `read`; what each unit saw is the `record` of its call's result.
"""
import base64
import copy
import json
import os
import socket
import struct
import time
from urllib.parse import quote

from doubles import control
from support import answerers
from support import exports as ex
from support import frontdoor
from support import listings as li
from support import objects as ob
from support import outside as oa
from support import plugins as pl
from support import programs
from support import projects as pj
from support.records import sha256
from support.world import TRUSTED_SOURCE

AREA = "11.5"
OWNER, SA, PA = pl.OWNER, "sa", pl.PA
KIT, FAR, OLD, ROUTER, PRIVATE_SRC = pl.KIT, "far", "old", "router", "private-src"
SLOW, MAKE = "slow", "make"
SECRET = "router-key"
PRINCIPAL = "p-1"
USE = "research-only"
OUTSIDE = ex.OUTSIDE
AT_ONCE = 3.0        # seconds within which an answer "at once" comes
END_WAIT = 40.0      # the longest a long call is asked about
FINAL = ("complete", "error", "cancelled", "budget")
TERMINAL = ("completed", "failed", "cancelled")
READS = {"class": "reads"}
WAIT_S = 60          # the resource wait a started Tool declares, never spent


def state(w):
    s = pl.state(w).setdefault("direct calls", {})
    if not s:
        s.update(calls=[], lists=[], baseline={}, servers=[])
    return s


def require(w):
    pl.require(w, AREA)


# --- what the steps build: manifests, each validated in support/test_direct_calls.py


def kit_calls(extra=(), supported=False):
    """`calls` of the Tool `kit`: `read` and `write`, and each of `extra` of class `reads`; with
    `supported`, `write` declares that it supports an idempotency key and `read` declares none."""
    calls = copy.deepcopy(pl.KIT_CALLS)
    if supported:
        calls["write"]["idempotencyKey"] = "supported"
    for c in extra:
        calls[c] = dict(READS)
    return calls


def host_key():
    """An ed25519 public key of no one's, as a `hostKey` line: nothing connects to its host."""
    kind = b"ssh-ed25519"
    blob = struct.pack(">I", len(kind)) + kind + struct.pack(">I", 32) + os.urandom(32)
    return "ssh-ed25519 " + base64.b64encode(blob).decode()


def router_manifest(w, port, project=PA):
    """drome's ssh Tool `router` (area 1.14), of class `reads`, naming one host at a closed port."""
    w.versions[ROUTER] = w.versions.get(ROUTER, 0) + 1
    spec = {"endpoint": "drome:ssh", "class": "reads", "credential": SECRET,
            "ssh": {"hosts": [{"name": "h1", "address": "127.0.0.1", "port": port, "user": "t",
                               "hostKey": host_key()}]}}
    if "2.5" in w.areas_built():
        spec["source"] = dict(TRUSTED_SOURCE)
    return {"apiVersion": "drome/v0", "kind": "Tool",
            "metadata": {"name": ROUTER, "version": w.versions[ROUTER], "project": project}, "spec": spec}


def secret_manifest(name, value, project=PA):
    return pj.secret(None, name, project, value)


def private_source():
    return {"confidentiality": {"level": "private", "principal": PRINCIPAL}, "use": [], "integrity": "trusted"}


def private_tool_manifest(w, endpoint, project=PA):
    """`private-src`: a reads Tool listing its one call, whose results are private to `p-1`."""
    return pl.tool_manifest(w, PRIVATE_SRC, {
        "endpoint": endpoint, "source": private_source(),
        "calls": {PRIVATE_SRC: {"class": "reads", "description": "Answers private content.",
                                "parameters": {"type": "object"}}}}, project)


def policy_manifest(w, name, spec, project=PA):
    spec = copy.deepcopy(spec)
    if w.channel and "notify" not in spec:
        spec["notify"] = w.channel
    return {"apiVersion": "drome/v0", "kind": "Policy",
            "metadata": {"name": name, "version": 1, "project": project}, "spec": spec}


def public_only_placement(local, left_out):
    """A placement under which content that is not public may be sent to `local` alone: `left_out`
    is in no list, so only public content may be sent to it (FS-162)."""
    assert left_out not in local
    return [{"confidentiality": level, "models": [], "tools": list(local)} for level in ("internal", "private")]


def started_spec(image, kept=False):
    """BS-926's Tools: a started Tool declaring 256 MiB of memory, or a kept Tool with a state."""
    calls = pl.declared(["read"])
    if kept:
        return pl.started_spec(image, calls, keep=True, state_mib=16)
    return pl.started_spec(image, calls, resources={"cpus": 1, "memoryMiB": 256, "maxWaitSeconds": WAIT_S})


def artifact_argument(digest, size):
    """The object by which a direct call names an artifact drome holds (FS-928)."""
    return {"artifact": f"sha256:{digest}", "bytes": size}


def tool_call_line(reference, arguments):
    """One call of `reference` by a program, through its unit's socket, whatever it is answered."""
    body = json.dumps({"tool": reference, "arguments": arguments}, sort_keys=True, separators=(",", ":"))
    return f"{programs.UNIT} POST /v1/tool/call {programs.q(body)} >/dev/null 2>&1"


# --- the project and its Tools


def project(w, sa_tools=None, policy=None):
    """`pa`, with `sa`, who may declare Jobs and lists `sa_tools`, and the Policy it names."""
    require(w)
    s = state(w)
    s["sa tools"] = list(sa_tools) if sa_tools is not None else s.get("sa tools", [])
    if policy:
        s["project policy"] = policy
    extra = {"policy": s["project policy"]} if s.get("project policy") else None
    got = pj.set_project(w, PA, members=[(pj.SA, ["Job"], s["sa tools"])], extra=extra)
    li.registered_project(w, PA, got)


def served(w, name, tools=("read", "write", "other")):
    """A test tool server of the scenario's, kept among those whose requests it counts."""
    server = pl.kit(w, name, tools)
    if name not in state(w)["servers"]:
        state(w)["servers"].append(name)
    return server


def kit_tool(w, extra=(), supported=False, sa_tools=None, **server_part):
    """"The Tool `kit`", declared into `pa` as its next version, listing `extra` too."""
    if PA not in w.project_specs:
        project(w)
    served(w, KIT)
    pl.also_lists(w, KIT, *extra)
    doc = pl.kit_tool(w, AREA, KIT, kit_calls(extra, supported), project=PA, **server_part)
    state(w)["kit"] = doc
    if sa_tools is not None:
        project(w, sa_tools)
    return doc


def ensure_kit(w):
    """`kit` as the preamble has it, where the scenario's Givens set none up."""
    require(w)
    if "kit" not in state(w):
        kit_tool(w)
    return state(w)["kit"]


def version_of(w, name=KIT):
    return w.versions[name]


def secret(w, name, value):
    w.values[name] = value
    pj.registered(w, pj.OWNER, secret_manifest(name, value))


def far_tool(w, source=True, approved=False):
    """The outside Tool `far`, listing `read`, on a server of its own; approved for `pa` or not."""
    if PA not in w.project_specs:
        project(w)
    served(w, FAR, ("read",))
    doc = pl.tool_manifest(w, FAR, pl.kit_spec(w, FAR, {"read": dict(READS)}, outside=True), PA, source=source)
    pl.registered(w, doc, AREA)
    if approved:
        approve(w, FAR)
    return doc


def approve(w, name):
    got = ob.client_call(w, OWNER, "approve", "Tool", name, version_of(w, name), PA)
    if got["refused"]:
        raise AssertionError(f"drome refused the owner's approval of {name} for {PA}: "
                             f"{json.dumps(got['answer'])[:400]}")


def closed_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def router_tool(w):
    secret(w, SECRET, f"router-{programs.nonce()}")
    pj.registered(w, pj.OWNER, router_manifest(w, closed_port()))
    w.classes[ROUTER] = "reads"


def node_job(w, name, node, script, tools, policy=None):
    """A job of `pa`, the owner's: one program node running `script`, granted `tools`; run until the
    node has ended, whatever its end."""
    doc = ex.job_doc(w, name, PA, [(node, ex.program(w, script, tools))], policy=policy)
    answer = ex.submit(w, doc)
    ex.admitted(answer, name)
    ex.ended(w, name, [node])
    return ex.job_of(w, name)


def old_tool(w):
    """`old`, installed, then reading as changed (FS-903): its server serves another description of
    `read`, the test clock moves 61 seconds, and a node of a job of the owner's calls it."""
    from support import clock
    served(w, OLD, ("read",))
    pl.brings(w, OLD, calls={"read": dict(READS)}, skills={})
    pl.installed(w, endpoint=w.doubles[OLD].endpoint, name=OLD, project=PA, area=AREA)
    w.classes[OLD] = "reads"
    # Installing grants nothing (FS-900): `pa` is declared again with `old` in the owner's entry,
    # as every Tool the tests register is (support/installs.py, `installed`), before the owner's job
    # granting it, which drome would otherwise refuse (FS-884).
    w.synced()
    pl.change_description(w, OLD, "read")
    clock.advance(w, 61)
    node = f"n-old-{programs.nonce()}"
    script = "; ".join([tool_call_line(f"{OLD}.read", {"id": "after the change"}), programs.done()])
    node_job(w, f"j-old-{programs.nonce()}", node, script, [OLD])

    def changed():
        return pl.read_tool(w, OLD, project=PA).get("changed")
    try:
        w.wait_for(f"{OLD} reading as changed", changed, 30.0)
    except AssertionError:
        raise AssertionError(f"the scenario cannot be set up: after its server served another description "
                             f"of read and a node called it, {OLD} reads "
                             f"{json.dumps(pl.read_tool(w, OLD, project=PA))[:500]}, not as changed") from None


def refusals(w):
    """"The project of refusals"."""
    require(w)
    project(w)
    kit_tool(w)
    far_tool(w)
    old_tool(w)
    router_tool(w)
    project(w, [f"{KIT}.read", FAR, OLD])
    mark(w)


def project_policy(w):
    """The Policy `pa` names as its own, naming the use restriction USE."""
    name = f"policy-{PA}"
    if state(w).get("project policy") != name:
        if PA not in w.project_specs:
            project(w)
        w.ensure_channel()
        pj.registered(w, pj.OWNER, policy_manifest(w, name, {"useRestrictions": [USE]}))
        project(w, policy=name)
    return name


# --- what the servers received


def counts(w):
    return {name: len(w.doubles[name].received()) for name in state(w)["servers"]}


def mark(w):
    """From here on: what each server of the scenario receives is the action's."""
    state(w)["baseline"] = counts(w)


def since(w, name=KIT):
    return w.doubles[name].received()[state(w)["baseline"].get(name, 0):]


def calls_since(w, name=KIT, call=None):
    return [e for e in since(w, name) if e.get("method") == "tools/call"
            and (call is None or e.get("name") == call)]


def tool_tasks(w, name=KIT):
    """The tasks the test tool server keeps: [{"taskId", "status", "cancelled", …}]."""
    return list((w.doubles[name].control("tasks").get("tasks") or {}).values())


def task_cancelled_problems(w, name=KIT):
    def cancelled():
        got = tool_tasks(w, name)
        return got if got and all(t.get("cancelled") or t.get("status") == "cancelled" for t in got) else None
    deadline = time.time() + 15
    while time.time() < deadline and not cancelled():
        time.sleep(0.5)
    if cancelled():
        return []
    return [f"the tool's tasks are {[(t.get('status'), t.get('cancelled')) for t in tool_tasks(w, name)]}, "
            "(status, cancelled), not cancelled"]


def slow_task(w, seconds, message="step 1"):
    w.doubles[KIT].control("long", {"names": [SLOW]})
    w.doubles[KIT].control("task", {"workSeconds": seconds, "statusMessage": message, "pollIntervalMs": 500})
    state(w)["slow"] = {"seconds": seconds, "message": message}


# --- asking, as the owner through a surface or as anyone through the API


def user_of(who):
    if who == OWNER:
        return None
    if who == SA:
        return pj.SA
    raise AssertionError(f"the area's callers are {OWNER} and {SA}, not {who}")


def api(w, who, method, path, body=None):
    """The API's answer to `who`, through the client's `_json`: {"surface", "who", "refused",
    "answer", "texts", "asked", "answered"}."""
    require(w)
    args = (method, path) if body is None else (method, path, body)
    asked = time.time()
    user = user_of(who)
    if user is None:
        got = ob.client_call(w, OWNER, "_json", *args)
        out = {"refused": got["refused"], "answer": got["answer"], "texts": got["texts"]}
    else:
        got = answerers.call(w.drome.socket, user, "_json", *args)
        if "refused" in got:
            r = got["refused"]
            answer = r.get("body") if isinstance(r.get("body"), dict) else {"error": r.get("error"),
                                                                           "reasons": r.get("reasons")}
            out = {"refused": True, "answer": answer}
        else:
            out = {"refused": False, "answer": got["ok"]}
        out["texts"] = [json.dumps(out["answer"], ensure_ascii=False)]
    out.update(surface=pl.API, who=who, asked=asked, answered=time.time())
    return out


def project_for(who):
    """The project every call and listing of this area names: `pa`, whoever the caller. `sa` too is a
    member of more than one, since `default` is not declared and every caller is then its member
    (area 6.1), so a call naming none is refused project-required (FS-516, FS-921, FS-924)."""
    return PA


def arguments_file(w, arguments):
    path = w.tmp / f"call-arguments-{programs.nonce()}.json"
    path.write_text(json.dumps(arguments), encoding="utf-8", newline="\n")
    return path


def call(w, who, reference, arguments=None, surface=pl.API):
    """`who` calls `reference` (FS-921): what the surface answered, kept as the scenario's last call."""
    require(w)
    p = project_for(who)
    body = pl.given(call=reference, arguments=arguments, project=p)
    if surface == pl.API:
        got = api(w, who, "POST", "/v0/call", body)
    else:
        cli = [reference] + ([str(arguments_file(w, arguments))] if arguments is not None else []) + li.flags(project=p)
        got = pl.ask(w, who, surface, AREA, "call", api=("POST", "/v0/call", body), cli=cli, arguments=body,
                     lib=((reference,), pl.given(arguments=arguments, project=p)))
    got.update(reference=reference, arguments=arguments)
    state(w)["calls"].append(got)
    return got


def list_calls(w, who, surface=pl.API, made=False):
    """`who` lists the calls of `pa`, or with `made` the direct calls made in it (FS-919, FS-924)."""
    require(w)
    p = project_for(who)
    path = f"/v0/calls{li.query(project=p, made=made)}"
    if surface == pl.API:
        got = api(w, who, "GET", path)
    else:
        got = pl.ask(w, who, surface, AREA, "calls", api=("GET", path), cli=li.flags(project=p, made=made),
                     arguments=pl.given(project=p, made=made), lib=((), pl.given(project=p, made=made)))
    got["made"] = made
    state(w)["lists"].append(got)
    return got


def read_call(w, who, call_id, surface=pl.API, cancel=False):
    """A direct call read, or cancelled, by its id (FS-931)."""
    require(w)
    path = f"/v0/calls/{quote(str(call_id), safe='')}"
    method = "DELETE" if cancel else "GET"
    if surface == pl.API:
        return api(w, who, method, path)
    return pl.ask(w, who, surface, AREA, "call", api=(method, path),
                  cli=["--id", str(call_id)] + (["--cancel"] if cancel else []),
                  arguments=pl.given(id=call_id, cancel=cancel), lib=((), pl.given(id=call_id, cancel=cancel)))


def last(w, what="calls"):
    got = state(w)[what]
    if not got:
        raise AssertionError("the scenario made no direct call" if what == "calls" else
                             "the scenario listed no calls")
    return got[-1]


def text_of(got):
    return li.text_of(got)


def answered(w, got, what="the call"):
    """A direct call's answer, which must be no refusal."""
    if got["refused"] or not isinstance(got["answer"], dict):
        raise AssertionError(f"{got['surface']} refused {what} to {got['who']}: {text_of(got)[:500]}")
    return got["answer"]


def called(w, who, reference, arguments=None):
    """A direct call drome must make and answer with a result: its answer's JSON."""
    return answered(w, call(w, who, reference, arguments), f"the call of {reference}")


# --- what an answer holds (pure, tested in support/test_direct_calls.py)


def entries(doc):
    """The entries `calls` answered: the list under `calls`."""
    if isinstance(doc, dict) and isinstance(doc.get("calls"), list):
        return [e for e in doc["calls"] if isinstance(e, dict)]
    raise AssertionError(f"`calls` answered {json.dumps(doc, ensure_ascii=False)[:400]}, not a list of entries")


def name_only(ref):
    """A Tool's reference without its project and its version: `shared/kit@2` is `kit`."""
    return str(ref or "").split("/")[-1].split("@")[0]


def reference_of(entry):
    """An entry's call reference, its `call`, `<tool>.<call>`, project and version left aside."""
    v = entry.get("call")
    if isinstance(v, str) and "." in v:
        tool, _, c = v.rpartition(".")
        return f"{name_only(tool)}.{c}"
    return None


def references(doc):
    return [reference_of(e) for e in entries(doc)]


def entry_for(doc, reference):
    found = [e for e in entries(doc) if reference_of(e) == reference]
    if len(found) != 1:
        raise AssertionError(f"the answer holds {len(found)} entries of {reference}: it holds {references(doc)}")
    return found[0]


def alone_problems(doc, wanted):
    got = references(doc)
    return [] if sorted(map(str, got)) == sorted(wanted) else [f"it holds {got}, not {sorted(wanted)} alone"]


def listed_problems(entry, reference, version, cls, risk=None):
    """What keeps a `calls` entry from giving its version, its class and, for a call that acts, its
    risk class (FS-919)."""
    out = []
    if entry.get("version") != version:
        out.append(f"{reference} is listed at version {entry.get('version')!r}, not {version}")
    if entry.get("class") != cls:
        out.append(f"{reference} is listed with the class {entry.get('class')!r}, not {cls}")
    if risk is not None and entry.get("riskClass") != risk:
        out.append(f"{reference} is listed with the risk class {entry.get('riskClass')!r}, not {risk}")
    return out


def result_of(answer):
    r = answer.get("result") if isinstance(answer, dict) else None
    return r if isinstance(r, dict) else {}


def answer_problems(answer, version):
    """What keeps a direct call's answer from holding an id, the Tool's version and a result with
    its text and structured content that is no error (FS-921)."""
    out = []
    if not answer.get("id"):
        out.append("it holds no id")
    if answer.get("version") != version:
        out.append(f"its version is {answer.get('version')!r}, not {version}")
    r = result_of(answer)
    if not isinstance(r.get("text"), str) or not r.get("text"):
        out.append(f"its result's text is {r.get('text')!r}")
    if not isinstance(r.get("structuredContent"), dict):
        out.append(f"its result's structured content is {r.get('structuredContent')!r}")
    if r.get("isError") is not False:
        out.append(f"its result's isError is {r.get('isError')!r}, not false")
    return out


def record_problems(entry, caller, reference, version):
    """What keeps a direct call's record from giving its id, its caller, the reference, the Tool's
    version and both times (FS-924)."""
    out = []
    if not entry.get("id"):
        out.append("it holds no id")
    if entry.get("caller") != caller:
        out.append(f"its caller is {entry.get('caller')!r}, not {caller}")
    if reference_of(entry) != reference:
        out.append(f"it names {reference_of(entry)!r}, not {reference}")
    if entry.get("version") != version:
        out.append(f"its version is {entry.get('version')!r}, not {version}")
    for key in ("at", "ended"):
        try:
            li.moment(entry.get(key))
        except Exception:  # noqa: BLE001 - what drome gave is reported
            out.append(f"its {key} is {entry.get(key)!r}, not a time")
    return out


def labels_problems(labels, level, integrity, uses=(), exact_use=False):
    """What keeps an answer's labels from being of that confidentiality and integrity and holding
    each of `uses`; with `exact_use`, no other use restriction."""
    if not isinstance(labels, dict):
        return [f"its labels are {labels!r}"]
    out = []
    conf = labels.get("confidentiality")
    got_level = conf.get("level") if isinstance(conf, dict) else conf
    if got_level != level:
        out.append(f"their confidentiality is {conf!r}, not {level}")
    if labels.get("integrity") != integrity:
        out.append(f"their integrity is {labels.get('integrity')!r}, not {integrity}")
    use = labels.get("use")
    use = use if isinstance(use, list) else []
    missing = [u for u in uses if u not in use]
    if missing:
        out.append(f"their use restrictions are {labels.get('use')!r}, without {missing}")
    if exact_use and sorted(use) != sorted(uses):
        out.append(f"their use restrictions are {labels.get('use')!r}, not {sorted(uses)}")
    return out


def refusal_problems(got, code, naming):
    return li.refusal_problems(got, code, naming)


def holds(value, needle):
    """Whether `needle` is anywhere in what a surface answered."""
    return needle in (value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))


def key_of(entry):
    """The idempotency key a request the server received held, in its `_meta`."""
    return entry.get("idempotencyKey") or (entry.get("meta") or {}).get("drome/idempotencyKey")


# --- a long direct call


def read_until(w, call_id, surface=pl.API, done=lambda outcome: outcome != "working", timeout=END_WAIT):
    """The direct call read by its id until `done(outcome)`: the last read's answer."""
    deadline = time.time() + timeout
    while True:
        got = read_call(w, OWNER, call_id, surface)
        answer = got["answer"] if isinstance(got["answer"], dict) else {}
        if got["refused"] or done(answer.get("outcome")) or time.time() > deadline:
            return got
        time.sleep(1)


# --- an artifact of the project's store


def stored_artifact(w, alias):
    """An artifact the store of `pa` holds and the owner may read: the output of the one program
    node of a job of `pa`. {"digest", "bytes", "data"}."""
    data = json.dumps(f"artifact {alias} {programs.nonce()}")
    node = f"n-{alias}"
    name = f"j-{alias}-{programs.nonce()}"
    node_job(w, name, node, programs.emit(data), [])
    digest = ex.published(w, name, node)
    raw = data.encode()
    if digest != sha256(raw):
        raise AssertionError(f"the scenario cannot be set up: the output of {node} is {digest}, not the "
                             f"digest of what it handed over")
    return {"digest": digest, "bytes": len(raw), "data": raw}


def restart(w):
    """drome stopped as an operator stops it, and the same command started again over its state."""
    w.api  # noqa: B018 - drome must be running for a restart to mean anything
    w.drome.stop()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w._api = None
    w.drome.start()
    w.first_answer_of(lambda api_: api_.raw.hosts())
    w._api = None


def private_source_tool(w):
    if PRIVATE_SRC not in w.doubles:
        w.doubles[PRIVATE_SRC] = control.probe(PRIVATE_SRC)
    pl.registered(w, private_tool_manifest(w, w.doubles[PRIVATE_SRC].endpoint), AREA)


def record_of(answer):
    """The `record` of the started test tool in a direct call's answer (doubles/mcptool.c)."""
    sc = result_of(answer).get("structuredContent")
    rec = sc.get("record") if isinstance(sc, dict) else None
    return rec if isinstance(rec, dict) else {}


def resources_of(record):
    try:
        got = json.loads(record.get("resources") or "")
    except ValueError:
        got = None
    return got if isinstance(got, dict) else {}


# --- batch artifact-read (BS-995 to BS-998): reads by digest, and what the MCP tool `artifact` answers
#
# - **"Through <surface>"** (BS-995): the API is `GET /v0/artifacts/<digest>` and its `/labels`, sent
#   by the client's `_request` and `_json`; the Python client its `artifact` and `labels`; the
#   command `drome artifact <digest>` and `--labels`; the MCP tool `artifact` with `digest`, and
#   with `labels` true. Each as the owner.
# - **The command ends what it prints with a newline** where the bytes end with none (cli.rs,
#   `print_answer`; area 1.16's reads allow it too, support/failed_attempts.py, `same`): through the
#   command, "the same 4 KiB" are the artifact's bytes, or those and one newline.
# - **"Answered not found"** is, on every surface, what that surface answers a read of 64
#   hexadecimal characters drome never saw, read beside it (FS-996: "as a digest drome does not
#   hold"), and on the API and the client the status 404.
# - **"The MCP tool"** of BS-996 to BS-998 is one `tools/call` on a `drome mcp` of the owner's, of
#   the revision with a handshake (support/frontdoor.py): its whole result, content blocks and
#   all, is what the Thens read.


def digest_forms(named, other):
    """The three forms BS-995 reads a digest by: as the answer names it, its hexadecimal
    characters alone, and those after `other`."""
    hex_ = named.rsplit(":", 1)[-1]
    return [named, hex_, other + hex_]


def mcp_results(w, calls):
    """The whole result of each of `calls`, (tool, arguments), on one `drome mcp` of the owner's."""
    require(w)
    server = frontdoor.Mcp([*oa.prefix(w, OWNER), "--socket", str(w.drome.socket), "mcp"])
    try:
        server.start()
        out = []
        for tool, arguments in calls:
            if tool not in (server.tools or {}):
                raise AssertionError(f"the MCP server offers no tool {tool}; it offers {sorted(server.tools or {})}")
            out.append(server.request("tools/call", {"name": tool, "arguments": arguments}))
        return out
    finally:
        server.stop()


def blocks_of(result):
    content = result.get("content") if isinstance(result, dict) else None
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def result_text(result):
    """The text of an MCP result: that of its text blocks, in order."""
    return "".join(b.get("text") or "" for b in blocks_of(result) if b.get("type") == "text")


def shape(result):
    """An MCP result in few words, for a failure's message: no artifact's bytes."""
    said = [f"{b.get('type')}" + (f" {b.get('mimeType')}" if b.get("mimeType") else "")
            + (f" {(b.get('text') or '')[:120]!r}" if b.get("type") == "text" else "") for b in blocks_of(result)]
    return f"{'an error' if result.get('isError') else 'no error'} holding {said}"


def decoded(text):
    """The bytes `text` is in standard base64, or None."""
    if not isinstance(text, str):
        return None
    try:
        return base64.b64decode(text, validate=True)
    except ValueError:
        return None


def same_bytes(data, digest, size):
    return isinstance(data, (bytes, bytearray)) and len(data) == size and sha256(bytes(data)) == digest


def block_problems(result, kind, error=False):
    """What keeps an MCP result from holding one content block, of type `kind`, as no error."""
    out = []
    if bool(result.get("isError")) != error:
        out.append(f"the result is {shape(result)}")
    got = blocks_of(result)
    if len(got) != 1 or got[0].get("type") != kind:
        out.append(f"it holds {[b.get('type') for b in got]}, not one block of type {kind}: {shape(result)}")
    return out


def data_problems(result, key, digest, size):
    """What keeps the first block's `key` from being the artifact in standard base64."""
    got = blocks_of(result)
    data = decoded(got[0].get(key)) if got else None
    if same_bytes(data, digest, size):
        return []
    return [f"the block's {key} decodes to {len(data) if data is not None else 'no'} bytes"
            f"{' of another digest' if data else ''}, not the {size} of {digest}: {shape(result)}"]


def json_text(result):
    """The JSON object an MCP result's text is, or None."""
    try:
        doc = json.loads(result_text(result))
    except ValueError:
        return None
    return doc if isinstance(doc, dict) else None


def base64_object_problems(result, digest_key, size_key, base64_key, digest, size):
    """What keeps a result's text from being FS-998's object: the digest's 64 hexadecimal
    characters, the size, and the bytes in standard base64."""
    doc = json_text(result)
    if result.get("isError") or doc is None:
        return [f"the result is {shape(result)}, not a JSON object"]
    out = []
    if doc.get(digest_key) != digest:
        out.append(f"its {digest_key} is {doc.get(digest_key)!r}, not {digest}")
    if doc.get(size_key) != size or isinstance(doc.get(size_key), bool):
        out.append(f"its {size_key} is {doc.get(size_key)!r}, not {size}")
    if not same_bytes(decoded(doc.get(base64_key)), digest, size):
        data = decoded(doc.get(base64_key))
        out.append(f"its {base64_key} decodes to {len(data) if data is not None else 'no'} bytes, not the artifact's "
                   f"{size}")
    return out


def too_large_problems(result, code, numbers, absent):
    """What keeps a result from being FS-999's error: its text a JSON object naming `code` and
    each of `numbers`, holding no `absent`, and no image block."""
    doc = json_text(result)
    out = []
    if not result.get("isError"):
        out.append(f"the result is {shape(result)}")
    if doc is None:
        return out + [f"its text is no JSON object: {result_text(result)[:200]!r}"]
    if doc.get("error") != code:
        out.append(f"its error is {doc.get('error')!r}, not {code}")
    out += [f"its {k} is {doc.get(k)!r}, not {n}" for k, n in numbers.items()
            if doc.get(k) != n or isinstance(doc.get(k), bool)]
    if absent in doc:
        out.append(f"it holds {absent}")
    if any(b.get("type") == "image" for b in blocks_of(result)):
        out.append("it holds an image block")
    return out


def _client_read(w, what, fn, *args):
    drome = w.api.drome
    try:
        return {"ok": True, "value": fn(*args)}
    except drome.Refused as e:
        return {"ok": False, "status": e.status, "error": e.error, "said": str(e)[:300]}
    except drome.NotReachable as e:
        raise AssertionError(f"drome not reachable: {what}: {e}") from None
    except Exception as e:  # noqa: BLE001 - the client is under test too
        raise AssertionError(f"the client's {what} raised {type(e).__name__}: {e}") from None


def _command_read(w, digest, labels):
    got = frontdoor.cli_bytes(oa.prefix(w, OWNER), w.drome.socket, "artifact", digest, *(["--labels"] if labels else []))
    out, err = (got[k].decode("utf-8", "replace") for k in ("stdout", "stderr"))
    if got["status"] != 0:
        doc = li.first_json(out, err) or {}
        return {"ok": False, "status": None, "error": doc.get("error"),
                "said": f"exit status {got['status']}: {(out + err).strip()[-300:]}"}
    if not labels:
        return {"ok": True, "value": got["stdout"]}
    doc = li.first_json(out)
    if doc is None:
        raise AssertionError(f"`drome artifact {digest} --labels` printed {out[-300:]!r}, not the labels' JSON")
    return {"ok": True, "value": doc}


def _tool_read(result, labels):
    text = result_text(result)
    if result.get("isError"):
        return {"ok": False, "status": None, "error": (json_text(result) or {}).get("error"), "said": text[:300]}
    if labels:
        doc = json_text(result)
        if doc is None:
            raise AssertionError(f"the MCP tool artifact, with labels, answered {shape(result)}, not the labels' JSON")
        return {"ok": True, "value": doc}
    got = blocks_of(result)
    if len(got) == 1 and got[0].get("type") == "image" and decoded(got[0].get("data")) is not None:
        return {"ok": True, "value": decoded(got[0]["data"])}
    return {"ok": True, "value": text.encode()}


def reads_by_digest(w, surface, digests):
    """What `surface` answers the owner's read of the artifact, and of its labels, by each of
    `digests`: for each, {"digest", "artifact", "labels"}, a read being {"ok": True, "value"},
    the bytes or the labels, or {"ok": False, "status", "error", "said"}."""
    require(w)
    surface = pl.SURFACES.get(surface, surface)
    path = "/v0/artifacts/{}"
    if surface == li.MCP:
        results = mcp_results(w, [("artifact", dict({"digest": d}, **({"labels": True} if labels else {})))
                                  for d in digests for labels in (False, True)])
        return [{"digest": d, "artifact": _tool_read(results[2 * i], False), "labels": _tool_read(results[2 * i + 1], True)}
                for i, d in enumerate(digests)]
    raw = w.api.raw
    out = []
    for d in digests:
        if surface == li.API:
            got = (_client_read(w, f"GET {path.format(d)}", raw._request, "GET", path.format(d)),
                   _client_read(w, f"GET {path.format(d)}/labels", raw._json, "GET", path.format(d) + "/labels"))
        elif surface == li.LIB:
            got = (_client_read(w, f"artifact({d})", raw.artifact, d), _client_read(w, f"labels({d})", raw.labels, d))
        elif surface == li.CLI:
            got = (_command_read(w, d, False), _command_read(w, d, True))
        else:
            raise AssertionError(f"the section's surfaces are {', '.join(pl.SURFACES)}, not {surface!r}")
        artifact = got[0]
        if artifact["ok"] and isinstance(artifact["value"], str):
            artifact["value"] = artifact["value"].encode()
        out.append({"digest": d, "artifact": artifact, "labels": got[1]})
    return out


def read_said(read):
    """A read in few words: what it gave, or how it was refused."""
    if not read["ok"]:
        return f"refused, status {read.get('status')}, error {read.get('error')!r}: {read.get('said')}"
    v = read["value"]
    return f"{len(v)} bytes" if isinstance(v, (bytes, bytearray)) else json.dumps(v, sort_keys=True)[:200]


def same_reads_problems(first, second, digest, size, newline=False):
    """What keeps two reads of BS-995 from giving the same bytes, the artifact's, and the same
    labels; with `newline`, the bytes may be followed by the one newline the command adds."""
    out = []
    for r in (first, second):
        a, la = r["artifact"], r["labels"]
        data = a["value"] if a["ok"] else None
        if newline and isinstance(data, (bytes, bytearray)) and len(data) == size + 1 and data.endswith(b"\n"):
            data = data[:-1]
        if not same_bytes(data, digest, size):
            out.append(f"the read by {r['digest']} gave {read_said(a)}, not the artifact's {size} bytes")
        if not la["ok"] or not isinstance(la["value"], dict) or not la["value"]:
            out.append(f"the labels by {r['digest']} are {read_said(la)}")
    if not out and first["artifact"]["value"] != second["artifact"]["value"]:
        out.append(f"the bytes differ: {read_said(first['artifact'])} by {first['digest']}, "
                   f"{read_said(second['artifact'])} by {second['digest']}")
    if not out and first["labels"]["value"] != second["labels"]["value"]:
        out.append(f"the labels differ: {read_said(first['labels'])} by {first['digest']}, "
                   f"{read_said(second['labels'])} by {second['digest']}")
    return out


def not_found_problems(third, unseen, with_status):
    """What keeps a read of BS-995 from being answered as `unseen` is, the read of a digest drome
    does not hold: refused, with the same error, and with the status 404 where the surface has one."""
    out = []
    for what in ("artifact", "labels"):
        got, ref = third[what], unseen[what]
        name = f"the read of the {what} by {third['digest']}" if what == "artifact" else f"the labels by {third['digest']}"
        if got["ok"]:
            out.append(f"{name} gave {read_said(got)}")
            continue
        if ref["ok"] or not isinstance(ref.get("error"), str):
            out.append(f"a digest drome never saw is answered {read_said(ref)}, no refusal that names its error")
        elif got.get("error") != ref["error"]:
            out.append(f"{name} is {read_said(got)}, not {ref['error']!r} as a digest drome does not hold is")
        if with_status and got.get("status") != 404:
            out.append(f"{name} has the status {got.get('status')}, not 404")
    return out
