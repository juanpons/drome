# SPDX-License-Identifier: Apache-2.0
"""Area 5.17's support: what a project holds, listed and read through each surface
(BEHAVIOUR-SPECS.md, 5.17; ARCHITECTURE.md, "drome's API, from area 5.17").

- **Who is who**, as in area 5.9 (support/outside.py): `owner` is the tests' own user, a member of
  `default`, `pa` and `pb`; `member-1` is person-1, a member of `pa` alone.
- **"Holds the Model"** registers a Model of the scenario's own test model server
  (test/doubles/tm.py), declared by the owner into the project named, at each version named;
  **"the Check"** registers a Check that passes every output, measured as `chk-accept` is (area
  5.16). Nothing calls either: listing them is all a scenario does.
- **"Through the API"** is the client's `_json("GET", "/v0/objects?…")`, so that it does not go
  through `objects`; **"through the Python library"** is the client's `objects(kind=…,
  project=…)`, each argument passed only when the scenario names it. As the owner both run in the
  tests' own process; as `member-1`, in a process of person-1's (support/answerers.py). **"Through
  the CLI"** runs `drome objects [--kind <k>] [--project <p>]`, **"through the MCP server"** calls
  the tool `objects` with `kind` and `project` when named, each as that user (support/outside.py).
- **One object is read** through the CLI as `drome object <kind> <name> [<version>] --project <p>`,
  through the MCP server as the tool `object` with `kind`, `name`, `version` when named and
  `project`, and through the API as `_json("GET", "/v0/objects/<kind>/<name>?version=<n>&project=<p>")`.
- **What a surface answered** is {"surface", "refused", "answer", "texts"}: the API's JSON, a
  refusal or not, and every text the surface wrote, for "does not contain the value".
- **A step that needs this area fails as not implemented** until drome's build lists area 5.17,
  whenever a surface does not answer as the area has it.
"""
import json
from urllib.parse import quote, urlencode

from doubles import control
from support import answerers
from support import exports as ex
from support import outside as oa
from support import projects as pj

AREA = "5.17"
SURFACES = ("the API", "the CLI", "the MCP server", "the Python library")
FIELDS = ("kind", "name", "project", "version")
SHARED = pj.SHARED
BUILT_IN = "drome"
PROJECTS = (ex.PA, ex.PB, SHARED)
SERVER = "objects-tm"   # the scenario's test model server, among the world's doubles
PASSES = 'echo "a check of the tests that passes every output"; exit 0'
MEASURED = {"falsePositiveRate": 0.01, "validatedCandidates": 1}
WINDOW = 32768


def state(w):
    s = w.proj.setdefault("objects", {})
    if not s:
        s.update(held={}, answers=[])
    return s


def not_built(w):
    return "" if AREA in w.areas_built() else (
        "not implemented: drome's build does not list area 5.17, a skill for creating a job; ")


# --- what a project holds


def ensure_project(w, project):
    """`pa` and `pb` as area 5.9 declares them; `shared` is drome's own."""
    if project not in PROJECTS:
        raise AssertionError(f"the scenario has no project {project}: {', '.join(PROJECTS)}")
    pj.require(w)
    if project != SHARED:
        oa.ensure_projects(w)


def endpoint(w):
    d = w.doubles.get(SERVER)
    if d is None:
        d = w.doubles[SERVER] = control.model()
    return d.endpoint


def model_manifest(w, name, project, version):
    """A Model of the scenario's test model server, at `version`, in `project`."""
    spec = {"endpoint": endpoint(w), "contextWindow": WINDOW,
            "price": {"inputPerMTok": 0, "outputPerMTok": 0}}
    w.asked_model(name, spec)
    return {"apiVersion": "drome/v0", "kind": "Model",
            "metadata": {"name": name, "version": version, "project": project}, "spec": spec}


def check_manifest(w, name, project):
    """A Check that passes every output, measured, at version 1 in `project`."""
    w.checks[name] = PASSES
    w.check_specs.setdefault(name, dict(MEASURED))
    manifest = w.check_manifest(name)
    manifest["metadata"].update(version=1, project=project)
    return manifest


def hold(w, manifest):
    """`manifest`, declared by the owner, and kept as what its project holds."""
    pj.registered(w, pj.OWNER, manifest)
    m = manifest["metadata"]
    state(w)["held"][(m["project"], m["name"])] = manifest["kind"]


def hold_model(w, project, name, versions=(1,)):
    ensure_project(w, project)
    for v in versions:
        hold(w, model_manifest(w, name, project, v))


def hold_check(w, project, name):
    ensure_project(w, project)
    hold(w, check_manifest(w, name, project))


def secret_held(w, project, name):
    """A Secret the owner set through area 5.10's step, kept as what `project` holds."""
    state(w)["held"][(project, name)] = "Secret"


def kind_of(w, project, name):
    got = state(w)["held"].get((project, name))
    if got is None:
        raise AssertionError(f"the scenario put nothing named {name} in {project}")
    return got


# --- asking through each surface


def query(**params):
    given = {k: v for k, v in params.items() if v is not None}
    return f"?{urlencode(given)}" if given else ""


def list_path(kind=None, project=None):
    return f"/v0/objects{query(kind=kind, project=project)}"


def read_path(kind, name, version=None, project=None):
    return (f"/v0/objects/{quote(kind, safe='')}/{quote(name, safe='')}"
            f"{query(version=version, project=project)}")


def plain_refusal(e):
    body = e.body if isinstance(e.body, dict) else None
    return body or {"error": e.error, "reasons": list(e.reasons)}


def client_call(w, who, method, *args, **kwargs):
    """`method` of the client, as `who`: {"surface", "refused", "answer", "texts"}."""
    user = oa.user_of(who)
    if user is None:
        drome = w.api.drome
        fn = getattr(w.api.raw, method, None)
        if fn is None:
            raise AssertionError(f"{not_built(w)}the client has no {method}()")
        try:
            got, refused = fn(*args, **kwargs), False
        except drome.Refused as e:
            got, refused = plain_refusal(e), True
        except drome.NotReachable as e:
            raise AssertionError(f"drome not reachable: {method}(): {e}") from None
        except TypeError as e:
            raise AssertionError(f"{not_built(w)}the client's {method}() cannot be called so: {e}") from None
    else:
        try:
            got = answerers.call(w.drome.socket, user, method, *args, **kwargs)
        except AssertionError as e:
            raise AssertionError(f"{not_built(w)}{e}") from None
        if "refused" in got:
            r = got["refused"]
            got, refused = (r.get("body") if isinstance(r.get("body"), dict) else
                            {"error": r.get("error"), "reasons": r.get("reasons")}), True
        else:
            got, refused = got["ok"], False
    return {"refused": refused, "answer": got, "texts": [json.dumps(got, ensure_ascii=False)]}


def api(w, who, path):
    """The API's answer to GET `path`, as `who`, made directly by the client's `_json`."""
    out = client_call(w, who, "_json", "GET", path)
    out["surface"] = "the API"
    return out


def surface_answer(w, surface, command, got, texts):
    try:
        out = oa.answer(w, surface, command, got)
    except AssertionError as e:
        raise AssertionError(f"{not_built(w)}{e}") from None
    out["texts"] = texts
    return out


def mcp(w, who, tool, arguments):
    try:
        return oa.mcp_call(w, who, tool, arguments)
    except AssertionError as e:
        raise AssertionError(f"{not_built(w)}{e}") from None


def list_objects(w, who, surface, kind=None, project=None):
    """`who` lists the objects through `surface`, naming the kind and the project only when given:
    what it answered, kept as the scenario's answer."""
    if surface == "the API":
        out = api(w, who, list_path(kind, project))
    elif surface == "the Python library":
        kwargs = {k: v for k, v in (("kind", kind), ("project", project)) if v is not None}
        out = client_call(w, who, "objects", **kwargs)
        out["surface"] = surface
    elif surface == "the CLI":
        args = ["objects"] + (["--kind", kind] if kind else []) + (["--project", project] if project else [])
        got = oa.cli(w, who, *args)
        out = surface_answer(w, surface, "objects", got, [got["stdout"], got["stderr"]])
    elif surface == "the MCP server":
        arguments = {k: v for k, v in (("kind", kind), ("project", project)) if v is not None}
        got = mcp(w, who, "objects", arguments)
        out = surface_answer(w, surface, "objects", got, [got["text"]])
    else:
        raise AssertionError(f"the scenario has no surface {surface}: {', '.join(SURFACES)}")
    out.update(who=who, op="list", kind=kind, project=project)
    state(w)["answers"].append(out)
    return out


def read_object(w, who, surface, kind, name, version=None, project=None):
    """`who` reads one object through the CLI or the MCP server: what it answered, kept as the
    scenario's answer."""
    if surface == "the CLI":
        args = ["object", kind, name] + ([str(version)] if version is not None else []) + (
            ["--project", project] if project else [])
        got = oa.cli(w, who, *args)
        out = surface_answer(w, surface, "object", got, [got["stdout"], got["stderr"]])
    elif surface == "the MCP server":
        arguments = {"kind": kind, "name": name}
        if version is not None:
            arguments["version"] = version
        if project:
            arguments["project"] = project
        got = mcp(w, who, "object", arguments)
        out = surface_answer(w, surface, "object", got, [got["text"]])
    else:
        raise AssertionError(f"the scenario reads one object through the CLI or the MCP server, not {surface}")
    out.update(who=who, op="read", kind=kind, name=name, version=version, project=project)
    state(w)["answers"].append(out)
    return out


def answered(w):
    return bool(w.proj.get("objects", {}).get("answers"))


def last(w):
    got = state(w)["answers"]
    if not got:
        raise AssertionError("the scenario listed or read no object")
    return got[-1]


def same_through_api(w, got):
    """The API's answer to what `got` asked, as the same user."""
    if got["op"] == "list":
        return api(w, got["who"], list_path(got["kind"], got["project"]))
    return api(w, got["who"], read_path(got["kind"], got["name"], got["version"], got["project"]))


# --- what an answer holds


def entries(w, got):
    """The answer's entries, or an AssertionError saying why it has none."""
    doc = got["answer"]
    if got["refused"] or not isinstance(doc, dict) or not isinstance(doc.get("objects"), list):
        raise AssertionError(f"{not_built(w)}{got['surface']} answered "
                             f"{'a refusal' if got['refused'] else 'a success'}, "
                             f"{json.dumps(doc, ensure_ascii=False)[:400]}, not {{\"objects\": [...]}}")
    return doc["objects"]


def key(entry):
    return tuple(entry.get(f) for f in ("kind", "name", "project")) if isinstance(entry, dict) else None


def find(found, kind, name, project):
    return [e for e in found if key(e) == (kind, name, project)]


def entry_problems(found, fields=FIELDS):
    """What keeps each entry from holding exactly `fields`, and the list from being ordered by kind,
    then name, then project, each compared byte by byte."""
    problems = []
    for e in found:
        if not isinstance(e, dict) or sorted(e) != sorted(fields):
            problems.append(f"the entry {e!r} does not hold exactly {', '.join(fields)}")
    if not problems:
        order = [tuple(str(e.get(f)).encode("utf-8") for f in ("kind", "name", "project")) for e in found]
        if order != sorted(order):
            problems.append(f"the entries are not ordered by kind, then name, then project: "
                            f"{[key(e) for e in found]}")
    return problems


def refusal_problems(got, code):
    """What keeps `got` from being a refusal naming `code` that lists no entry."""
    text = json.dumps(got["answer"], ensure_ascii=False)
    problems = []
    if not got["refused"]:
        problems.append("it was not refused")
    if code not in text:
        problems.append(f"it does not name {code}")
    if isinstance(got["answer"], dict) and got["answer"].get("objects"):
        problems.append(f"it lists {len(got['answer']['objects'])} entries")
    return problems, text
