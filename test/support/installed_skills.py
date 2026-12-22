# SPDX-License-Identifier: Apache-2.0
"""Area 11.6's support: an installed tool's skill, served beside drome's own client skills
(BEHAVIOUR-SPECS.md, 11.6; ARCHITECTURE.md, "An installed tool's skill (area 11.6)").

- **A step that needs this area fails as not implemented** until drome's build lists area 11.6,
  and the Given that installs until it lists area 11.3 too (support/plugins.py, `require`).
- **"The test tool `kit`"** is section 11's (support/plugins.py): a test tool server at an endpoint
  whose template names it `kit` and which serves the skill `kit-skill` of `SKILL.md` and
  `notes.md`, bytes of the scenario's own. The owner installs it through the API, naming no name,
  so that the Tool takes the template's; in the project a scenario names, or in none. What the
  server served at each installation, and how many requests it had received once the
  installation was answered, are kept with the installation's answer.
- **"The entries"** are what `skills()` answers, read through the client as the caller; **"the
  three surfaces"** are area 5.10's (support/skills.py): the client's `skill_file`, `drome skill
  get <name>`'s archive, and the MCP server's `resources/read`, each as the owner.
- **"What the Tool reads as installed"** is `installed.skills` of `GET /v0/objects/Tool/<name>`
  (FS-901): for the skill, each file's `path`, `sha256` and `bytes`. A digest is compared by its
  hex, with or without `sha256:` before it.
- **"Answers no such resource"** is a JSON-RPC error to the MCP server's `resources/read`, and no
  result, whose code is MCP's -32002, "Resource not found" (ARCHITECTURE.md, specs-11-v2).
- **A member's reads** (BS-932) are the entries through the client, in a process of that person's
  (support/answerers.py), and the file through `drome skill get`, run as that person, whose
  refusal FS-444 names: `member-1` is person-1, a member of `pa` alone, `member-2` person-2, a
  member of `pb` alone (support/listings.py).
- **The server "stopped"** is the double's process ended; what it had received is read just
  before, since nothing reaches it after.
"""
import copy
import json

from support import listings as li
from support import objects as ob
from support import outside as oa
from support import plugins as pl
from support import projects as pj
from support import skills as sk

AREA = "11.6"
INSTALLS = "11.3"
KIT, KIT_SKILL, MORE = pl.KIT, pl.KIT_SKILL, "kit-more"
OWN = sk.SKILL                      # a client skill of drome's own, `drome-add-model`
NOT_FOUND = -32002                  # MCP's "Resource not found"
METHOD_NOT_FOUND = -32601
UNKNOWN = "unknown-skill"


def state(w):
    s = pl.state(w).setdefault("installed skills", {})
    if not s:
        s.update(installs=[], reads={})
    return s


def require(w, installs=False):
    pl.require(w, AREA)
    if installs:
        pl.require(w, INSTALLS)


# --- installing the test tool


def install(w, name=KIT, project=None, skills=None, called=None, as_name=None, must=True):
    """The owner installs the test tool server `name`, serving `skills` or the skill `kit-skill`,
    its template naming it `called` or `name`; under `as_name` when given. With `must`, drome must
    install it. What was served, the answer and the requests the server had then received are
    kept as the scenario's installations, in order."""
    require(w, installs=True)
    server = pl.kit(w, name)
    served = pl.brings(w, name, skills=skills, called=called or name)
    kw = dict(endpoint=server.endpoint, name=as_name, project=project)
    if must:
        answer = pl.installed(w, **kw)
    else:
        answer = pl.install(w, **kw)["answer"]
    made = {"server": name, "served": copy.deepcopy(served), "answer": answer, "project": project,
            "requests": len(pl.received(w, name))}
    state(w)["installs"].append(made)
    return made


def last(w, server=KIT):
    got = [i for i in state(w)["installs"] if i["server"] == server]
    if not got:
        raise AssertionError(f"the owner installed no test tool {server} before this step")
    return got[-1]


def first(w, server=KIT):
    last(w, server)
    return [i for i in state(w)["installs"] if i["server"] == server][0]


def served_bytes(install_, skill, path):
    """What the server served for the skill's file at that installation, as bytes."""
    files = install_["served"]["skills"].get(skill) or {}
    if path not in files:
        raise AssertionError(f"the test tool served no {path} of {skill} at that installation: {sorted(files)}")
    return files[path].encode("utf-8")


def another_skill_md(w, skill=KIT_SKILL):
    """Skills in which `skill` has another `SKILL.md` than the scenario's last, its other files as
    they were: {name: {path: text}}."""
    skills = copy.deepcopy(last(w)["served"]["skills"])
    fresh = pl.kit_skills(w, skill)[skill]["SKILL.md"]
    if fresh == skills[skill]["SKILL.md"]:
        raise AssertionError("the test made the same SKILL.md twice")
    skills[skill]["SKILL.md"] = fresh
    return skills


def more_skill(name=MORE):
    return {name: {"SKILL.md": pl.skill_md(name)}}


def delete_tool(w, name=KIT):
    """The owner's delete of the Tool (area 5.29), which drome must make."""
    project = last(w)["answer"].get("project") if isinstance(last(w)["answer"], dict) else None
    got = ob.client_call(w, pl.OWNER, "delete", "Tool", name, **pl.given(project=project))
    if got["refused"]:
        raise AssertionError(f"drome refused the owner's delete of the Tool {name}: "
                             f"{json.dumps(got['answer'], ensure_ascii=False)[:400]}")
    return got["answer"]


def projects(w):
    """`pa` with `member-1` and `pb` with `member-2`, each a member of that project alone, and
    `default` with the owner alone (support/listings.py)."""
    li.members(w)
    user = oa.user_of(pl.MEMBER_2)
    held = w.project_specs.get(pl.PB) or {}
    if not any(m["principal"] == user for m in held.get("members", [])):
        li.registered_project(w, pl.PB, pj.set_project(w, pl.PB, members=[(user, list(li.MEMBER_KINDS), ["*"])]))


# --- the entries


def entries(w, who=pl.OWNER):
    """`skills()` as `who`: its list of entries."""
    got = ob.client_call(w, who, "skills")
    doc = got["answer"]
    if got["refused"] or not isinstance(doc, dict) or not isinstance(doc.get("skills"), list):
        raise AssertionError(f"skills() answered {who} {json.dumps(doc, ensure_ascii=False)[:400]}, not "
                             "{\"skills\": [entry...]}")
    return doc["skills"]


def named(found, name):
    """The entries of `found` whose URI is the skill's."""
    return [e for e in found if isinstance(e, dict) and e.get("uri") == sk.uri(name)]


def uris(found):
    return [e.get("uri") if isinstance(e, dict) else e for e in found]


def one(found, name):
    got = named(found, name)
    if len(got) != 1:
        raise AssertionError(f"the entries hold {len(got)} of {name}: they are {uris(found)}")
    return got[0]


def tool_problems(entry, name, tool, version):
    """What keeps the entry of `name` from naming `tool` at `version`; with `tool` None, from
    holding no `tool` at all (FS-936)."""
    got = entry.get("tool")
    if tool is None:
        return [] if "tool" not in entry or got is None else [f"the entry of {name} holds the tool {got!r}"]
    if not isinstance(got, dict) or (got.get("name"), got.get("version")) != (tool, version):
        return [f"the entry of {name} holds the tool {got!r}, not {tool} at version {version}"]
    return []


def hexes(digest):
    """A digest as its hex alone, with or without `sha256:` before it."""
    return digest.split(":", 1)[1] if isinstance(digest, str) and ":" in digest else digest


def entry_digest(entry, name, path):
    files = sk.files_of(name, entry)
    if path not in files or not isinstance(files[path], dict):
        raise AssertionError(f"the entry of {name} lists no {path}: {sorted(files)}")
    return hexes(files[path].get("digest"))


# --- what the Tool reads as installed


def installed_of(obj):
    """`installed` of a Tool object, at its top or in its spec, or None."""
    got = obj.get("installed")
    if got is None and isinstance(obj.get("spec"), dict):
        got = obj["spec"].get("installed")
    return got


def installed_files(obj, skill):
    """{path: (hex, bytes)} of the skill's files as the Tool reads installed (FS-901)."""
    held = installed_of(obj)
    skills = held.get("skills") if isinstance(held, dict) else None
    files = skills.get(skill) if isinstance(skills, dict) else None
    if not isinstance(files, list):
        raise AssertionError(f"the Tool reads with no installed skill {skill}: "
                             f"{json.dumps(held, ensure_ascii=False)[:500]}")
    return {f.get("path"): (hexes(f.get("sha256")), f.get("bytes")) for f in files if isinstance(f, dict)}


def version_of(obj):
    got = obj.get("version")
    if got is None and isinstance(obj.get("metadata"), dict):
        got = obj["metadata"].get("version")
    return got


# --- one file, on every surface


def file_problems(path, surfaces, entry_file, installed_file, served=None):
    """What keeps `path` from being the same bytes on each of `surfaces`, {surface: bytes or
    None}, matching the entry's digest and size, {"digest", "size"}, what the Tool reads as
    installed, (hex, bytes), and, when given, what the server served."""
    problems = []
    missing = [s for s, data in surfaces.items() if data is None]
    if missing:
        return [f"{path} is not given by {', '.join(missing)}"]
    datas = list(surfaces.values())
    if any(d != datas[0] for d in datas[1:]):
        problems.append(f"{path} differs between the surfaces: " + ", ".join(
            f"{s} gives {len(d)} bytes, SHA-256 {sk.sha256_hex(d)}" for s, d in surfaces.items()))
    data = datas[0]
    digest, size = sk.sha256_hex(data), len(data)
    if not isinstance(entry_file, dict) or (hexes(entry_file.get("digest")), entry_file.get("size")) != (digest, size):
        problems.append(f"the entry gives {path} as {entry_file!r}, and its bytes are {size}, SHA-256 {digest}")
    if installed_file != (digest, size):
        problems.append(f"the Tool reads {path} as installed with {installed_file!r}, and its bytes are "
                        f"{size}, SHA-256 {digest}")
    if served is not None and data != served:
        problems.append(f"{path} is {size} bytes, SHA-256 {digest}, not the {len(served)} the test tool served, "
                        f"SHA-256 {sk.sha256_hex(served)}")
    return problems


def three_surfaces(w, name, paths):
    """{path: {surface: bytes or None}} of the skill's files through the API, `drome skill get` and
    the MCP server, as the owner."""
    api = {p: sk.api_file(w, name, p) for p in paths}
    cli = sk.read_cli(w, name)
    mcp = sk.read_mcp(w, name, paths)
    return {p: {"the API": api.get(p), "drome skill get": cli.get(p), "the MCP server": mcp.get(p)}
            for p in paths}


# --- the MCP server's resources


def mcp_read(w, file_uri, who=pl.OWNER):
    """`resources/read` of `file_uri` on a `drome mcp` started as `who`: the whole message."""
    with sk.Session(w, who) as server:
        return server.exchange("resources/read", {"uri": file_uri})


def mcp_listed(w, who=pl.OWNER):
    """The URIs `resources/list` lists on a `drome mcp` started as `who`."""
    with sk.Session(w, who) as server:
        message = server.exchange("resources/list")
    if "error" in message:
        raise AssertionError(f"the MCP server refused resources/list: {message['error']!r}")
    return [r.get("uri") for r in (message.get("result") or {}).get("resources") or [] if isinstance(r, dict)]


def content_bytes(message, file_uri):
    """The bytes a `resources/read` answered, or an AssertionError saying what it answered."""
    import base64
    if "error" in message:
        raise AssertionError(f"the MCP server refused resources/read of {file_uri}: {message['error']!r}")
    contents = (message.get("result") or {}).get("contents") or []
    if len(contents) != 1 or not isinstance(contents[0], dict):
        raise AssertionError(f"resources/read of {file_uri} answered {len(contents)} contents, not one")
    c = contents[0]
    if isinstance(c.get("text"), str):
        return c["text"].encode("utf-8")
    if isinstance(c.get("blob"), str):
        return base64.b64decode(c["blob"])
    raise AssertionError(f"resources/read of {file_uri} answered neither text nor blob: {c!r}")


def no_such_resource_problems(message, file_uri):
    """What keeps a `resources/read`'s answer from saying that there is no such resource."""
    error = message.get("error") if isinstance(message, dict) else None
    if not isinstance(error, dict):
        return [f"the read of {file_uri} was answered {json.dumps(message, ensure_ascii=False)[:300]}, not an error"]
    if error.get("code") != NOT_FOUND:
        return [f"the read of {file_uri} was answered the error {error!r}, not {NOT_FOUND}, resource not found"]
    return []


# --- `drome skill get`


def get_problems(got, name, code=UNKNOWN):
    """What keeps a `drome skill get`, {"status", "stdout", "stderr"} in bytes, from being refused
    `code` with nothing on standard output but the refusal (FS-444)."""
    out = got["stdout"].decode("utf-8", "replace")
    err = got["stderr"].decode("utf-8", "replace")
    problems = []
    if got["status"] == 0:
        problems.append("it exited 0")
    if code not in out + err:
        problems.append(f"it named no {code}: it printed {out.strip()[-200:]!r} and {err.strip()[-200:]!r}")
    if out.strip():
        try:
            doc = json.loads(out)
        except ValueError:
            doc = None
        if doc is None or code not in json.dumps(doc):
            problems.append(f"its standard output holds {out[:200]!r}, which is not the refusal")
    return [f"`drome skill get {name}`: {p}" for p in problems]


def got_file(got, name, path):
    """The bytes of `<name>/<path>` in what a `drome skill get` wrote, or an AssertionError."""
    if got["status"] != 0:
        raise AssertionError(f"`drome skill get {name}` exited {got['status']}: "
                             f"{got['stderr'].decode('utf-8', 'replace').strip()[-300:]!r}")
    for member, kind, data in sk.tar_entries(got["stdout"]):
        if kind == "file" and member == f"{name}/{path}":
            return data
    raise AssertionError(f"the archive of `drome skill get {name}` holds no {name}/{path}")
