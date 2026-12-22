# SPDX-License-Identifier: Apache-2.0
"""Area 1.12's support: a Model's context window from its server (BEHAVIOUR-SPECS.md, 1.12;
ARCHITECTURE.md, "drome's API, from area 1.12").

- **A step that needs this area fails as not implemented** until drome's build lists area 1.12:
  each apply, before it is sent, since a drome without it refuses a Model that declares no window.
- **"A test model server"** is a test model (doubles/tm.py) of the scenario's own, `window-tm`,
  never one a closed area's step registers: its `GET /models` answers the listing the step gives,
  OpenAI's `{"object": "list", "data": [...]}`, each entry `{"id", "object": "model"}` with the
  field the step names — `meta.n_ctx` as `"meta": {"n_ctx": n}`, as llama-server lists it — or a
  status. It records every `GET /models` with its `Authorization`, apart from the requests it
  answers. "Becomes" sets the listing again. "A closed port" is `http://127.0.0.1:<port>/v1`, a port
  the system gave and that nothing listens on.
- **"The fake claude"** is area 1.11's, installed for every scenario of the area (environment.py),
  with area 1.11's fake Anthropic API answering "ok"; "reports" sets its script's `modelUsage`, or
  none, and a cost of its own, which "the cost of that run" is.
- **"Applies"** is the owner's apply() of one Model manifest, version 1 unless the scenario has
  applied the Model before: `endpoint` the server's, or `claude-code:` with area 1.11's
  `claudeCode`; `model` as the step names it; a price of nothing; `contextWindow` only when the
  step declares it. "The same declaration again" is that manifest applied again, unchanged. Its
  answer is drome's entry for the Model: `outcome`, `reasons`, `window`, `warnings` and
  `windowRead`; an apply drome refuses as a whole is kept as an entry `refused` whose reasons are
  the refusal, so that either form is what "the apply is refused" reads.
- **A Model's window** is the `window` of `object("Model", name, version)`, `{"tokens", "source"}`,
  read at the object's top or, should drome put it there, in its spec. "Has no version" is that
  `object("Model", name)` is refused, or finds no version.
- **"A refusal naming the refused connection"** names "refused" (the connection's error, as the
  system words it); naming the endpoint is naming its host and port.
- **The jobs.** "A job runs whose node n1 on m1 declares …" is `j1`, `n1` an agent node on `m1` with
  that context budget, run until its nodes have ended; "submitted" is the job applied and its
  answer kept. "An input of 60000 bytes" is a public, trusted Dataset `big-input` of one item of
  60000 bytes of text of the scenario's own, which `n1` declares as an input. "Ran with a budget" is
  the `budget` of `n1`'s first `attempt-started`.
- **BS-602's registration** (`specs-1.12-v2`) is a job `j-reg` of `default`: `w1`, a program node
  that hands over bytes of its own, its weights; and `rg`, a program effect node declaring
  `registers: {kind: Model, name: m2}`, reading the output of `w1` and calling `drome_register`
  with its digest, the `contextWindow` the step gives and a price of nothing, no endpoint (area
  7.2). `m2` has no version yet, so the job's policy needs no adoption entry (FS-329): it names
  the owner its approver, and the owner allows the registration's question.
- **BS-604's Models** are `ms`, `md` and `mc` on one test model server listing `ms` with
  `meta.n_ctx` 16384, and `md` and `mc` with no window; `mc` declares 12000. The job `j-win` has an
  agent node on each, `n-ms`, `n-md` and `n-mc`; its report is `view(job, show='report')`.
"""
import copy
import json
import socket

from doubles import control
from support import claude_code as cc
from support import exports as ex
from support import objects as ob
from support import programs
from support import projects as pj
from support import registrations as rg
from support.world import REPORTER, objects

AREA = "1.12"
SERVER = "window-tm"
FREE = {"inputPerMTok": 0, "outputPerMTok": 0}
CLAUDE = "claude-code:"
COST = 0.0137                 # what the fake claude's run costs, so that the answer's cost is its
INPUT_SIZE = 60000
BIG = "big-input"
PUBLIC = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}
REG_JOB, WEIGHTS, REGISTERER = "j-reg", "w1", "rg"
REG_POLICY = "policy-j-reg"
REPORT_JOB = "j-win"
REPORT_MODELS = {"ms": ("served", None), "md": ("default", None), "mc": ("declared", 12000)}
SERVED = 16384


def state(w):
    return w.proj.setdefault("windows", {})


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError("not implemented: drome's build does not list area 1.12, in which a "
                             "Model's context window is read from its server")


# --- the test model server


def server(w):
    if SERVER not in w.doubles:
        w.doubles[SERVER] = control.model()
    s = state(w)
    s["endpoint"] = w.doubles[SERVER].endpoint
    return w.doubles[SERVER]


def entry(model_id, field=None, n=None):
    e = {"id": model_id, "object": "model"}
    if field == "meta.n_ctx":
        e["meta"] = {"n_ctx": n}
    elif field is not None:
        e[field] = n
    return e


def listing(w, entries):
    server(w).control("models", {"body": {"object": "list", "data": entries}})
    state(w)["entries"] = entries


def failing(w, status):
    server(w).control("models", {"status": status})


def closed_port(w):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    state(w).update(endpoint=f"http://127.0.0.1:{port}/v1", closed=port)


def set_window(w, field, n):
    entries = copy.deepcopy(state(w).get("entries") or [])
    if not entries:
        raise AssertionError("the scenario's server lists nothing whose window could change")
    for e in entries:
        if field == "meta.n_ctx" and "meta" in e:
            e["meta"]["n_ctx"] = n
        elif field in e:
            e[field] = n
    listing(w, entries)


def listings(w):
    return server(w).control("listings")["listings"]


# --- the fake claude


def claude_reports(w, usage):
    cc.ensure(w)
    cc.answers(w, [{"blocks": [cc.text("ok")]}] * 4)
    cc.script(w, modelUsage=usage, cost=COST)
    state(w)["endpoint"] = CLAUDE


# --- applying a Model


def manifest(w, name, model, endpoint, window=None):
    versions = state(w).setdefault("versions", {})
    versions[name] = versions.get(name, 0) + 1
    spec = {"endpoint": endpoint, "model": model, "price": dict(FREE)}
    if endpoint == CLAUDE:
        spec["claudeCode"] = {"version": cc.VERSION}
    if window is not None:
        spec["contextWindow"] = window
    return {"apiVersion": "drome/v0", "kind": "Model",
            "metadata": {"name": name, "version": versions[name], "project": "default"}, "spec": spec}


def endpoint_of(w, where):
    if where == "that server":
        got = state(w).get("endpoint")
        if not got:
            raise AssertionError("the scenario gave no server for the Model")
        return got
    if where == CLAUDE:
        cc.ensure(w)
        return CLAUDE
    raise AssertionError(f"the area's endpoints are that server and {CLAUDE}, not {where}")


def apply(w, name, model, where, window=None, doc=None):
    """The owner's apply of the Model: drome's entry for it, kept as the last answer."""
    require(w)
    doc = doc or manifest(w, name, model, endpoint_of(w, where), window)
    sent = w.qualify([copy.deepcopy(doc)])
    answer = ob.client_call(w, pj.OWNER, "apply", sent)
    if answer["refused"]:
        got = {"kind": "Model", "name": doc["metadata"]["name"], "outcome": "refused",
               "reasons": answer["answer"]}
    else:
        got = objects(answer["answer"], sent, expect=False)[0]
    s = state(w)
    s.setdefault("manifests", {})[name] = doc
    s["answer"] = got
    return got


def applied(w, name, model, where, window=None):
    got = apply(w, name, model, where, window)
    if got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the Model {name} {got.get('outcome')!r}, not registered: "
                             f"{got.get('reasons')}")
    if name not in w.models:
        w.models.append(name)
        w.doubles.setdefault(name, server(w))
    return got


def again(w, name):
    doc = (state(w).get("manifests") or {}).get(name)
    if doc is None:
        raise AssertionError(f"the owner applied no Model {name} before")
    return apply(w, name, None, None, doc=doc)


def answer(w):
    got = state(w).get("answer")
    if got is None:
        raise AssertionError("the owner applied no Model before this step")
    return got


# --- reading a Model's window


def window_of(w, name, version):
    got = rg.object_or_none(w, "Model", name, version)
    if got is None:
        raise AssertionError(f"object(Model, {name}, {version}) finds no version {version}")
    win = got.get("window") if "window" in got else (got.get("spec") or {}).get("window")
    if not isinstance(win, dict):
        raise AssertionError(f"object(Model, {name}, {version}) gives no window: {json.dumps(got)[:600]}")
    return win


def window_problems(w, name, version, tokens, source):
    win = window_of(w, name, version)
    got = (win.get("tokens"), win.get("source"))
    return [] if got == (tokens, source) else [f"its window is {win}, not {tokens} tokens from {source!r}"]


def no_version_problems(w, name):
    got = ob.client_call(w, pj.OWNER, "object", "Model", name)
    if got["refused"]:
        return []
    return [f"object(Model, {name}) finds {json.dumps(got['answer'])[:400]}"]


def refusal_problems(got, code):
    text = json.dumps(got, ensure_ascii=False)
    out = [] if got.get("outcome") not in ("registered", "unchanged") else [
        f"it was {got.get('outcome')}, not refused"]
    if code not in text:
        out.append(f"its reasons do not name {code}")
    return out


def warnings_of(got):
    found = got.get("warnings")
    return found if isinstance(found, list) else []


# --- the jobs


def agent_node(w, node, model, budget):
    w.job_name, w.node_name = "j1", node
    if model not in w.models:
        raise AssertionError(f"the scenario applied no Model {model}")
    w.node["model"] = model
    w.node["context"] = {"budget": budget}


def big_input(w, node):
    w.datasets[BIG] = copy.deepcopy(PUBLIC)
    w.apply([w.dataset_manifest(BIG)])
    marker = f"M-BIG-{programs.nonce()}"
    text = (marker + " ") + ("x" * INPUT_SIZE)
    data = text[:INPUT_SIZE].encode()
    got = w.api.import_artifact(BIG, data)
    state(w)["input"] = {"digest": got.get("digest"), "marker": marker}
    w.dataset_inputs[node] = [BIG]


def started_budget(w, node):
    from support import academia as ac
    started = ac.log(w).attempts_of(node)
    if not started:
        raise AssertionError(f"{node} has no attempt")
    return started[0].get("budget")


# --- BS-602's registration


def registration_doc(w, model, window):
    weights = ex.program(w, programs.emit_unique(WEIGHTS))
    script = rg.registering(REG_JOB, REGISTERER, {"contextWindow": window, "price": dict(FREE)}, ask=False)
    reg = ex.program(w, script, [REPORTER], touches="effect", registers={"kind": "Model", "name": model})
    return ex.job_doc(w, REG_JOB, "default", [(REGISTERER, reg), (WEIGHTS, weights)],
                      {REGISTERER: [{"from": WEIGHTS}]}, policy=REG_POLICY)


def registration_policy_manifest(w):
    spec = {"approvers": [w.me()]}
    if w.channel:
        spec["notify"] = w.channel
    return {"apiVersion": "drome/v0", "kind": "Policy",
            "metadata": {"name": REG_POLICY, "version": 1, "project": "default"}, "spec": spec}


def registration_policy(w):
    w.ensure_channel()
    w.apply([registration_policy_manifest(w)])


def registers(w, model, version, window):
    """j-reg run, the owner allowing its registration, until rg has ended."""
    s = state(w)
    s["registration"] = {"model": model, "version": version}
    if rg.object_or_none(w, "Model", model, None) is not None:
        raise AssertionError(f"the scenario cannot be set up: {model} has a version already")
    registration_policy(w)
    w.ensure_reporter()
    if pj.ACCEPT in w.check_versions:   # j1 registered it into default: one version only (FS-297)
        pj.state(w).setdefault("accepts", set()).add("default")
    doc = registration_doc(w, model, window)
    ex.admitted(ex.submit(w, doc), REG_JOB)

    def decide(node, q):
        if rg.is_registration(q):
            return "allow"
        raise AssertionError(f"{node} asks {q}, which the scenario does not expect")
    s["registered"] = ex.wait(w, f"the end of {REGISTERER}", rg.ended(w, REG_JOB, REGISTERER), decide,
                              timeout=rg.WAIT)


# --- BS-604


def report_models(w):
    entries = [entry("ms", "meta.n_ctx", SERVED), entry("md"), entry("mc")]
    listing(w, entries)
    for name, (_, declared) in REPORT_MODELS.items():
        applied(w, name, name, "that server", declared)


def report_nodes(w, models):
    w.job_name, w.node_name = REPORT_JOB, f"n-{models[0]}"
    w.node["model"] = models[0]
    for m in models[1:]:
        w.extra_nodes[f"n-{m}"] = {"model": m}


def report_job(w, models):
    report_nodes(w, models)
    w.ensure_applied()
    w.settle()
    state(w)["report"] = w.api.view(job=w.job_id, show="report")
