# SPDX-License-Identifier: Apache-2.0
"""Area 11.3's support: installing a tool (BEHAVIOUR-SPECS.md, 11.3; ARCHITECTURE.md, "Installing a
tool (area 11.3)"). It builds on the section's shared support (support/plugins.py), which makes an
installation through each surface and keeps what it answered.

- **A step that needs this area fails as not implemented** until drome's build lists area 11.3:
  every installation and every call a node makes is asked for through `require` first.
- **Where a Tool is installed.** A scenario that names no project installs with none, so the Tool
  is the caller's own project's (FS-516), where the scenario's jobs, declared with none either,
  find it. An installed Tool is counted among the tools the owner's own entry lists, as a Tool the
  tests apply is, so that the owner's jobs may be granted it; no other member's entry gains it
  (FS-900).
- **What an installation answered** is the API's JSON on every surface: `{tool, project, version,
  calls, skills}` (ARCHITECTURE, "at this writing"). `calls` is read as a list of `{name, class,
  riskClass}` or as a map from a call's name to the rest, and a skill as its name or an object
  holding it.
- **A refusal names its code and what the scenario says** anywhere in its JSON, each as a whole
  word (support/listings.py). "The refused connection" is the endpoint's `host:port`; "the missing
  resource" and "the template" are `drome://tool.yaml`, or its file's name.
- **"`objects` lists no Tool"** is the owner's `objects` of kind `Tool`, for each project the
  scenario declared, or with none where it declared none: it holds no Tool but those the tests'
  own harness registered (the reporter of a program node, which is `shared`'s). **"No Tool is
  applied"** is the same listing holding nothing the scenario did not hold before the
  installation: no Tool of a new name, and none at a version past the one the scenario's own
  count holds, so that it also serves a scenario whose Tool `kit` is already there (BS-929).
- **"A node calls `<tool>.<call>`"** is a job of the test's own for each call: one program node
  granted that call, which posts `{"tool": "<tool>.<call>", "arguments"}` to the unit protocol's
  `tool/call` and reports the whole answer (support/ext_tools.py). A call that acts is approved by
  the tests as it is asked. "Was answered" is an answer holding the test tool's own result, which
  is no error; "the attempt failed" reads that job's first failed attempt.
- **What an object reads as installed** is `installed`, `{at, template, calls: {<call>:
  {definition}}, skills: {<name>: [{path, sha256, bytes}]}}`, and `changed`, `{at, calls}`, each at
  the object's top or in its spec; a digest is 64 hexadecimal characters, with or without
  `sha256:` before it.
- **An image replaced under the same name** (BS-893) is an image of the scenario's own name, made
  twice with other content; the name is removed when the scenario ends.
"""
import contextlib
import copy
import hashlib
import json
import re

from doubles import images
from support import ext_tools as xt
from support import listings as li
from support import plugins as pl
from support import programs
from support.world import REPORTER, RUNNING, TRUSTED_SOURCE

AREA = "11.3"
WAIT = 120.0
HEX64 = re.compile(r"^[0-9a-f]{64}$")
TEMPLATE = "drome://tool.yaml"
# What BS-887's rows give an installation as its `spec`.
SPECS = {
    "a timeout of 30 seconds and a source of public confidentiality":
        {"timeoutSeconds": 30, "source": dict(TRUSTED_SOURCE)},
    '"calls"': {"calls": {"probe": {"class": "reads"}}},
    '"class"': {"class": "reads"},
    '"endpoint"': {"endpoint": "mcp://127.0.0.1:9/mcp"},
}


def state(w):
    s = pl.state(w).setdefault("installing", {})
    if not s:
        s.update(calls=[], by_reference={})
    return s


# --- the conforming test tool server


def conforming_listing():
    """What the conforming test tool server lists, as doubles/toolserver.py starts: its entries."""
    from doubles import toolserver
    return toolserver.ToolServer().tools()


def listed_definition(entries, call):
    """(description, inputSchema) of `call` among a server's `entries`."""
    found = [e for e in entries if e.get("name") == call]
    if not found:
        raise AssertionError(f"the server lists no {call}: {[e.get('name') for e in entries]}")
    return found[0].get("description"), found[0].get("inputSchema")


def secret(w, name):
    """The Secret `name`, of the scenario's own value, applied once."""
    if name not in w.values:
        w.values[name] = f"secret-{programs.nonce()}"
        w.apply([{"apiVersion": "drome/v0", "kind": "Secret", "metadata": {"name": name, "version": 1},
                  "spec": {"value": w.values[name]}}])
    return w.values[name]


# --- installing


def install(w, who=pl.OWNER, surface=pl.API, **kw):
    pl.require(w, AREA)
    return pl.install(w, who, surface, **kw)


def class_of(calls):
    """`acts` when any of an answer's calls acts, as a Tool's class is kept by the harness."""
    return "acts" if any(c.get("class", "acts") == "acts" for c in calls.values()) else "reads"


def installed(w, **kw):
    """An installation by the owner that drome must make: its answer. The Tool is then one the
    owner's own entry lists, as every Tool the tests register is."""
    pl.require(w, AREA)
    answer = pl.installed(w, **kw)
    name = answer.get("tool") or kw.get("name")
    if isinstance(name, str):
        try:
            w.classes[name] = class_of(answer_calls(answer))
        except AssertionError:
            w.classes[name] = "acts"
        w.settings.setdefault(name, {})
        w.synced()
    return answer


def answer_of(w):
    """The JSON the scenario's last installation answered, which must be no refusal."""
    got = pl.last_install(w)
    if got["refused"] or not isinstance(got["answer"], dict):
        raise AssertionError(f"the installation was refused: {li.text_of(got)[:600]}")
    return got["answer"]


def answer_calls(answer):
    """{call: {"class", "riskClass"}} of an installation's answer, whichever way it lists them."""
    calls = answer.get("calls")
    if isinstance(calls, dict):
        return {k: dict(v) if isinstance(v, dict) else {} for k, v in calls.items()}
    if isinstance(calls, list) and all(isinstance(c, dict) and "name" in c for c in calls):
        return {c["name"]: {k: v for k, v in c.items() if k != "name"} for c in calls}
    raise AssertionError(f"the answer lists its calls as {json.dumps(calls)[:300]}, neither a list of "
                         "{name, class, riskClass} nor a map")


def answer_skills(answer):
    """The names of the skills an installation's answer gives."""
    skills = answer.get("skills")
    if isinstance(skills, dict):
        return sorted(skills)
    if isinstance(skills, list):
        return [s.get("name") if isinstance(s, dict) else s for s in skills]
    raise AssertionError(f"the answer gives its skills as {json.dumps(skills)[:300]}, not a list")


def refusal_problems(w, code, *naming):
    """What keeps the scenario's last installation from being a refusal naming `code` and each of
    `naming`."""
    return li.refusal_problems(pl.last_install(w), code, *naming)


def names_any(w, code, words):
    """What keeps the last installation's refusal, its code left aside, from holding one of
    `words`, in any case."""
    got = pl.last_install(w)
    text = li.text_of(got).replace(code, "").lower()
    if any(str(x).lower() in text for x in words):
        return []
    return [f"it names none of {list(words)}: {li.text_of(got)[:400]}"]


# --- what a project holds after an installation


def tools_held(w):
    """The Tools `objects` lists for the owner, the tests' own harness's left out: [(project
    asked, entry)]."""
    projects = sorted(w.project_specs) or [None]
    found = []
    for project in projects:
        got = li.list_objects(w, pl.OWNER, li.API, kind="Tool", project=project)   # area 5.28's, built
        found += [(project, e) for e in li.entries(got) if e.get("kind") == "Tool"]
    return found


def new_tools(found, versions, own=()):
    """The entries of `found`, [(project, entry)], that the scenario did not hold before: a Tool of
    a name it never applied or installed, or at a version past the one it holds (`versions`, the
    world's own count, which an installation drome made or a Tool the tests applied moves).
    `own` are the harness's own names, whatever their version."""
    out = []
    for project, e in found:
        name, version = e.get("name"), e.get("version")
        if name in own:
            continue
        held = versions.get(name)
        if held is None or not isinstance(version, int) or version > held:
            out.append((project, e))
    return out


def no_tool_problems(w):
    """What keeps `objects` from listing only the Tools the scenario held before its last
    installation: with none held, no Tool at all (BS-886), and with `kit` held at version 1, `kit`
    at version 1 and nothing more (area 11.6's BS-929)."""
    new = new_tools(tools_held(w), w.versions, {REPORTER, w.channel})
    return [f"objects lists the Tools {[(p, e.get('name'), e.get('version')) for p, e in new]}, which the "
            "scenario did not hold before the installation"] if new else []


# --- what a Tool reads as


def top_or_spec(obj, key):
    """`key` of an object, at its top or in its spec, or None."""
    if key in obj:
        return obj[key]
    return pl.spec_of(obj).get(key)


def installed_of(obj):
    return top_or_spec(obj, "installed")


def changed_of(obj):
    return top_or_spec(obj, "changed")


def bare(digest):
    """A digest without `sha256:` before it."""
    d = str(digest or "")
    return d[len("sha256:"):] if d.startswith("sha256:") else d


def is_digest(value):
    return isinstance(value, str) and bool(HEX64.match(bare(value)))


def skill_files(installed_, skill):
    """{path: (sha256, bytes)} of the files `installed` gives for `skill`, or None."""
    files = ((installed_ or {}).get("skills") or {}).get(skill)
    if isinstance(files, dict):   # {path: {sha256, bytes}}
        files = [dict(v, path=k) for k, v in files.items() if isinstance(v, dict)]
    if not isinstance(files, list):
        return None
    return {f.get("path"): (bare(f.get("sha256")), f.get("bytes")) for f in files if isinstance(f, dict)}


def skill_problems(installed_, skill, served):
    """What keeps `installed` from giving `skill` with each file of `served`, {path: text}, with
    the digest and the size of its bytes."""
    got = skill_files(installed_, skill)
    if got is None:
        return [f"it reads with no installed skill {skill}: {json.dumps(installed_)[:500]}"]
    problems = []
    for path, text in served.items():
        data = text.encode("utf-8")
        want = (hashlib.sha256(data).hexdigest(), len(data))
        if got.get(path) != want:
            problems.append(f"{skill}/{path} reads as {got.get(path)}, not {want}")
    extra = sorted(set(got) - set(served))
    if extra:
        problems.append(f"{skill} reads with the files {extra}, which the server did not serve")
    return problems


def definition_digests(installed_):
    """{call: its definition's digest} of what `installed` holds."""
    calls = (installed_ or {}).get("calls")
    if not isinstance(calls, dict):
        return {}
    return {c: (v.get("definition") if isinstance(v, dict) else v) for c, v in calls.items()}


def same_digest_problems(a, b, calls):
    """What keeps two objects' `installed` from giving the same template digest and the same
    definition digests for `calls`, each of 64 hexadecimal characters."""
    ia, ib = installed_of(a), installed_of(b)
    if not isinstance(ia, dict) or not isinstance(ib, dict):
        return [f"one of them reads with no installed: {json.dumps(ia)[:200]} and {json.dumps(ib)[:200]}"]
    problems = []
    pairs = [("the template", ia.get("template"), ib.get("template"))]
    da, db = definition_digests(ia), definition_digests(ib)
    pairs += [(f"the definition of {c}", da.get(c), db.get(c)) for c in calls]
    for what, x, y in pairs:
        if not is_digest(x) or not is_digest(y):
            problems.append(f"{what} reads as {x!r} and {y!r}, not digests of 64 hexadecimal characters")
        elif bare(x) != bare(y):
            problems.append(f"{what} reads as {x} and as {y}")
    return problems


def changed_problems(obj, *calls):
    """What keeps an object from reading as changed, naming each of `calls`."""
    c = changed_of(obj)
    if not isinstance(c, dict):
        return [f"it reads with changed {c!r}: {json.dumps(obj)[:500]}"]
    problems = [] if c.get("at") else [f"its changed names no time: {c!r}"]
    problems += [f"its changed does not name {x}: {c!r}" for x in calls if x not in (c.get("calls") or [])]
    return problems


# --- a node that calls


@contextlib.contextmanager
def current(w, call):
    """The job of `call` as the world's own, for the support that reads the scenario's job."""
    old = (w.job_id, w.job_name, w.node_name)
    w.job_id, w.job_name, w.node_name = call["job"], call["name"], call["node"]
    try:
        yield
    finally:
        w.job_id, w.job_name, w.node_name = old


def node_calls(w, reference, arguments=None):
    """A job of the test's own whose one program node, granted `reference`, calls it once; waited
    for until the node has ended. The call, {"reference", "job", "name", "node"}, kept as the
    scenario's last."""
    pl.require(w, AREA)
    s = state(w)
    n = len(s["calls"]) + 1
    name, node = f"jc{n}", f"c{n}"
    if arguments is None:
        arguments = {"id": f"{node}-{programs.nonce()}"}
    w.ensure_reporter()
    if w.approver is None:
        w.approver = "allow"   # a call that acts is approved as it is asked
    spec = {"program": {"image": xt.program_image(),
                        "script": xt.calls_script(node, [(reference, arguments)])},
            "tools": [reference, REPORTER], "recovery": {"transient": {"retries": 0}}}
    job = w.apply([w.job_doc(name, [(node, spec)])])[0].get("job")
    if not job:
        raise AssertionError(f"apply() admitted {name} and gave no id")
    w.helper_jobs.append(job)
    call = {"reference": reference, "job": job, "name": name, "node": node, "arguments": arguments}
    s["calls"].append(call)
    s["by_reference"][reference] = call

    def ended():
        info = ((w.api.view(job=job, show="state") or {}).get("nodes") or {}).get(node) or {}
        return info.get("state") not in RUNNING | {None}
    with current(w, call):
        try:
            w.wait_for(f"{node} of {name}, which calls {reference}, ended", ended, WAIT)
        except AssertionError:
            pass   # what drome did is the Then steps' to judge
    pl.note_call(w, lambda: answered_problems(w, call),
                 lambda cls, code, holds: failure_problems(w, call, cls, code, holds))
    return call


def call_of(w, reference):
    got = state(w)["by_reference"].get(reference)
    if got is None:
        raise AssertionError(f"no node of the scenario called {reference}")
    return got


def is_error(value, depth=0):
    """Whether an answer holds a result that is an error, at any depth, also inside a string that
    is JSON."""
    if depth > 8:
        return False
    if isinstance(value, dict):
        return value.get("isError") is True or any(is_error(v, depth + 1) for v in value.values())
    if isinstance(value, list):
        return any(is_error(v, depth + 1) for v in value)
    if isinstance(value, str) and "isError" in value:
        try:
            return is_error(json.loads(value), depth + 1)
        except ValueError:
            return False
    return False


def answered_problems(w, call):
    """What keeps `call` from having been answered with the test tool's own result, no error."""
    got = xt.answers(w, call["node"])
    a = got.get(1)
    if a is None:
        with current(w, call):
            from support import outputs as op
            return [f"{call['node']} reported no answer to its call of {call['reference']}; "
                    f"{op.node_story(w, call['node'])}"]
    if a["payload"] is None or is_error(a["json"] if a["json"] is not None else a["raw"]):
        return [f"the call of {call['reference']} was answered {a['raw'][:600]!r}"]
    return []


def failure_problems(w, call, cls, code, holds=()):
    with current(w, call):
        return xt.failure_problems(w, call["node"], cls, code, holds)


def stderr_of(w, call):
    """What the units of the call's job wrote to their standard error, as far as drome kept it:
    every `stream` record's artifact, and the text of the node's failure (BS-822's reading)."""
    with current(w, call):
        return xt.started_stderr(w)


def unit_requests(w, call):
    """The methods the started server of `call`'s unit received, in order, read from what it wrote
    to its standard error ("mcptool: request <method>"); where drome kept none of it, from the
    server's journal, where its unit had a `/state`. None when neither holds anything of it."""
    text = stderr_of(w, call)
    methods = re.findall(r"mcptool: request (\S+)", text)
    if methods or "mcptool:" in text:
        return methods
    journalled = pl.journal(w)
    if journalled:
        return [a for what, _, a, _ in journalled if what == "request"]
    return None


# --- an image replaced under the same name


class Named:
    """An image name of the scenario's own, removed when the scenario ends."""

    def __init__(self, name):
        self.name = name

    def stop(self):
        try:
            images.remove(self.name)
        except Exception:  # noqa: BLE001 - nothing of the scenario depends on it
            pass


def own_image_name(w):
    name = f"docker.io/drome-test/replaced-{programs.nonce()}:1"
    w.listeners.append(Named(name))
    return name


def changed_entries(tools, call):
    """The entries a test tool in an image lists, with another description for `call`."""
    entries = [pl.entry(t) for t in tools]
    for e in entries:
        if e["name"] == call:
            e["description"] = f"{e['description']} Changed {programs.nonce()}."
    return entries


def spec_for(text):
    if text not in SPECS:
        raise AssertionError(f"the scenario's specs are {sorted(SPECS)}, not {text!r}")
    return copy.deepcopy(SPECS[text])
