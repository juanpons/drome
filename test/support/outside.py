# SPDX-License-Identifier: Apache-2.0
"""Area 5.9's support: the owner's approval of what comes from outside the trust boundary, given
and read through the CLI and the MCP server, as each user (BEHAVIOUR-SPECS.md, 5.9; ARCHITECTURE.md,
"drome's API, from area 5.9").

- **Who is who.** `owner` is the tests' own user, the user drome runs as, as in area 6.1.
  `member-1` is a member of `pa` who is not the owner: the Unix user `person-1` of drome-ci, in the
  group drome, one of the users the tests may run commands as (support/answerers.py). It is a
  member who may declare Jobs and use every tool, so that what refuses its approval is that it is
  not the owner.
- **"Through the CLI"** runs `drome --socket <socket> approve <kind> <name> [<version>]
  [--project <p>]`, or `drome approvals`, as that user; **"through the MCP server"** starts `drome
  --socket <socket> mcp` as that user and calls its tool `approve` or `approvals`, as area 5.1's
  steps drive it (support/frontdoor.py). The owner runs drome's binary as it is; another user runs
  it with `sudo -n -u`, from a hard link (or a copy) under /tmp that the user can read, since the
  tests' build is under a home other users cannot enter.
- **What a surface answered** is the API's JSON: the record, or the refusal `{"error",
  "reasons"}`; the CLI exits 1 on a refusal, and MCP marks it `isError` (area 5.1).
- **"Nothing is recorded"** is approvals(), read through the library as the owner, listing
  what it listed before the approval was asked for.
- **A step that needs this area fails as not implemented** until drome's build lists area 5.9,
  whenever a surface does not answer as the area has it.
"""
import hashlib
import json
import os
import shutil
import time
from pathlib import Path

from support import answerers, frontdoor
from support import exports as ex
from support import projects as pj

OWNER = pj.OWNER
MEMBER = "member-1"
MEMBER_2 = "member-2"   # area 5.28's member of `pb` alone (BS-858)
# who each alias of the scenarios is on drome-ci
USERS = {MEMBER: answerers.PERSON_1, MEMBER_2: answerers.PERSON_2}
SURFACES = ("the CLI", "the MCP server")
KINDS = ("Tool", "Model")
DEFAULT = "default"
BINARIES = Path("/tmp")   # where a binary other users can read is linked: /tmp, which every user enters
STALE = 86400             # a linked binary older than this, of an earlier build, is removed


def state(w):
    s = w.proj.setdefault("outside approvals", {})
    if not s:
        s.update(asked=[], jobs=0)
    return s


def not_built(w):
    return "" if "5.9" in w.areas_built() else (
        "not implemented: drome's build does not list area 5.9, the owner's approval from the CLI "
        "and MCP; ")


# --- the surfaces, as each user


def user_of(who):
    """The Unix user an alias is: the owner the tests' own, `member-1` person-1, `member-2` person-2."""
    if who == OWNER:
        return None
    if who not in USERS:
        raise AssertionError(f"the scenario has no user {who}: {OWNER}, {', '.join(USERS)}")
    return USERS[who]


def readable_binary(path):
    """drome's binary, at a path every user can read and run: a hard link under /tmp, or a copy
    where the link cannot be made, one per build, shared by the scenarios that run beside each
    other. The links of earlier builds are removed once a day old."""
    path = Path(path).resolve()
    st = path.stat()
    key = hashlib.sha256(f"{path}\0{st.st_mtime_ns}\0{st.st_size}".encode()).hexdigest()[:16]
    base = BINARIES / f"drome-cli-{os.getuid()}"
    target = base / key / "drome"
    if target.exists():
        return target
    (base / key).mkdir(parents=True, exist_ok=True)
    for d in (base, base / key):
        os.chmod(d, 0o755)
    tmp = base / key / f".drome-{os.getpid()}-{time.time_ns()}"
    try:
        os.link(path, tmp)
    except OSError:
        shutil.copy2(path, tmp)
    os.chmod(tmp, 0o755)
    os.replace(tmp, target)
    for old in base.iterdir():
        try:
            if old.name != key and time.time() - old.stat().st_mtime > STALE:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass
    return target


def prefix(w, who):
    """What starts drome's binary as `who`."""
    user = user_of(who)
    if user is None:
        return [str(w.drome.bin)]
    return ["sudo", "-n", "-u", user, str(readable_binary(w.drome.bin))]


def cli(w, who, *args):
    return frontdoor.cli(prefix(w, who), w.drome.socket, *args)


def mcp_call(w, who, tool, arguments):
    """One call of the MCP server's `tool`, on a `drome mcp` started as `who` for it alone."""
    server = frontdoor.Mcp([*prefix(w, who), "--socket", str(w.drome.socket), "mcp"])
    try:
        server.start()
        if tool not in (server.tools or {}):
            raise AssertionError(f"{not_built(w)}the MCP server offers no tool {tool}; it offers "
                                 f"{sorted(server.tools or {})}")
        return server.call(tool, arguments)
    finally:
        server.stop()


def answer(w, surface, command, got):
    """What a surface answered, as {"surface", "refused", "answer"}: the API's JSON, a refusal or
    not. A surface that answers no JSON, or a usage error, is not the area built."""
    if surface == "the CLI":
        doc, refused = got["json"], got["status"] != 0
        if doc is None or got["status"] not in (0, 1):
            raise AssertionError(f"{not_built(w)}`drome {command}` exited {got['status']} and printed "
                                 f"{got['stdout'][-300:]!r}, not the API's JSON answer: "
                                 f"{got['stderr'].strip()[-300:]!r}")
    else:
        doc, refused = got["json"], got["isError"]
        if doc is None:
            raise AssertionError(f"{not_built(w)}the MCP tool {command} answered {got['text'][-300:]!r}, "
                                 "not the API's JSON answer")
    return {"surface": surface, "refused": bool(refused), "answer": doc}


def approve(w, who, surface, kind, name, version=None, project=None):
    """`who`'s approval of the outside object, through `surface`, naming the version and the
    project only when given: what the surface answered."""
    if surface == "the CLI":
        args = ["approve", kind, name] + ([str(version)] if version is not None else []) + (
            ["--project", project] if project else [])
        return answer(w, surface, "approve", cli(w, who, *args))
    if surface == "the MCP server":
        arguments = {"kind": kind, "name": name}
        if version is not None:
            arguments["version"] = version
        if project:
            arguments["project"] = project
        return answer(w, surface, "approve", mcp_call(w, who, "approve", arguments))
    raise AssertionError(f"the scenario has no surface {surface}: {', '.join(SURFACES)}")


def read_approvals(w, surface):
    """The approvals, as the owner reads them through `surface`: a list of records."""
    if surface == "the CLI":
        got = answer(w, surface, "approvals", cli(w, OWNER, "approvals"))
    else:
        got = answer(w, surface, "approvals", mcp_call(w, OWNER, "approvals", {}))
    if got["refused"]:
        raise AssertionError(f"{not_built(w)}{surface} refused to read the approvals: {got['answer']!r}")
    return ex.approvals(got["answer"])


# --- what drome holds


def recorded(w):
    """approvals(), as the owner reads it through the library."""
    try:
        return ex.approvals(w.api.approvals())
    except w.api.drome.Refused as e:
        raise AssertionError(f"approvals() was refused: {e.error} {e.reasons!r}") from None


def key(record):
    return (record.get("kind"), record.get("name"), record.get("version"), record.get("project"))


def is_digest(value):
    """A SHA-256 in lowercase hex, bare or in drome's `sha256:<hex>` form (ARCHITECTURE.md, "As built
    in area 6.2": a spec digest keeps its `sha256:` prefix)."""
    if isinstance(value, str) and value.startswith("sha256:"):
        value = value[len("sha256:"):]
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


FIELDS = ("kind", "name", "version", "digest", "project")


def record_problems(record):
    """What keeps `record` from naming its kind, name, version, digest and project."""
    if not isinstance(record, dict):
        return [f"the approval {record!r} is not a record"]
    problems = [f"it names no {f}" for f in FIELDS if record.get(f) in (None, "")]
    if record.get("kind") not in KINDS:
        problems.append(f"its kind is {record.get('kind')!r}, not one of {', '.join(KINDS)}")
    if not isinstance(record.get("version"), int) or isinstance(record.get("version"), bool):
        problems.append(f"its version is {record.get('version')!r}, not a number")
    if record.get("digest") and not is_digest(record["digest"]):
        problems.append(f"its digest is {record['digest']!r}, not a SHA-256 in hex")
    return problems


def comparable(records):
    """The records as the five fields that name them, in an order of their own."""
    return sorted((tuple(r.get(f) for f in FIELDS) for r in records), key=json.dumps)


# --- the projects


def ensure_projects(w, member=None):
    """`pa` and `pb`, as area 6.1 sets them up, each declared once; with `member`, `pa` holds it too,
    a member who may declare Jobs and use every tool. drome is started with `--owner` then, so
    that a member is no owner."""
    for name in (ex.PA, ex.PB):
        members = [(user_of(member), ["Job"], ["*"])] if (member and name == ex.PA) else []
        held = w.project_specs.get(name)
        if held is not None and (not members or any(
                m["principal"] == members[0][0] for m in held["members"])):
            continue
        got = pj.set_project(w, name, members=members, as_owner_only=not members)
        if got is not None and got.get("outcome") != "registered":
            raise AssertionError(f"drome answered the project {name} {got.get('outcome')!r}, with the "
                                 f"reasons {got.get('reasons')!r}")
