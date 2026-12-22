# SPDX-License-Identifier: Apache-2.0
"""Area 5.19's support: adding a Dataset's items from a session (BEHAVIOUR-SPECS.md, 5.19;
ARCHITECTURE.md, "drome's API, from area 5.19").

- **A step that needs this area fails as not implemented** until drome's build lists area 5.19:
  each When, before it calls either surface, since a CLI without the command could exit 2 as
  BS-576's first row expects.
- **`ds`** is a Dataset of `default`, declared by the owner with public, trusted labels and no
  items (support/datasets.py). Its versions are read once declared; "holds no items" is that it
  still has those versions alone and none of them holds an item. `nope` names no Dataset.
- **"Through the MCP server"** is area 5.9's: `drome --socket <socket> mcp` started as the owner and
  its tool `dataset_import` called with `dataset` and `text` (support/outside.py, mcp_call). A
  result is `{"isError", "text", "json"}`.
- **"Through the CLI"** runs `drome --socket <socket> dataset import <args>` as the owner, in the
  scenario's own folder of files, its output captured, under GNU time (`/usr/bin/time -f %M`),
  which gives the CLI's peak resident memory in KiB. The CLI is forked by time, a small program, not
  by behave: a child's `ru_maxrss` on Linux counts what it inherited at the fork, so the CLI forked
  by behave itself was read with behave's own memory (fixes-12, found by the build session).
- **The files** are made in that folder: "a.txt" of 10 bytes, "big.bin" of 64 MiB and "c.txt" of
  20 bytes are random bytes of those sizes; "the file a.txt and the file b.txt" are two short
  texts of the scenario's own. `missing.txt` is never made.
- **"One answer naming the three"** (BS-575, as `specs-5.19-v2` has it since area 5.21 makes one
  version per import): the command's standard output parses as one JSON object, the API's import
  answer, whose `dataset` is `ds` and whose `items` are the three, each `item` its place among the
  files and `digest` its SHA-256 (ARCHITECTURE.md, "drome's API, from area 5.21").
"""
import hashlib
import json
import os
import shlex
import subprocess
import time

from support import datasets as ds
from support import outside as oa
from support import programs

AREA = "5.19"
TOOL = "dataset_import"
LIMIT = 1 << 20
MIB = 1 << 20
CLI_WAIT = 600.0
TIME = "/usr/bin/time"
PUBLIC = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}
SIZES = {"10 bytes": 10, "20 bytes": 20, "64 MiB": 64 * MIB}


def state(w):
    return w.proj.setdefault("session imports", {})


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError("not implemented: drome's build does not list area 5.19, in which a "
                             "session adds a Dataset's items through the MCP server and the CLI")


# --- the Dataset


def background(w, name):
    s = state(w)
    if s.get("dataset"):
        return s
    ds.declare(w, name, json.loads(json.dumps(PUBLIC)))
    s["dataset"] = name
    s["versions"] = versions(w, name)
    if any(items for _, items in s["versions"]):
        raise AssertionError(f"the scenario cannot be set up: {name} holds items once declared: "
                             f"{s['versions']}")
    return s


def versions(w, name):
    """[(version, [digest of each item it holds])] of every version of `name`."""
    got = ds.dataset(w, name)
    return [(v, [i.get("digest") for i in ds.version(w, v, name)]) for v in ds.version_numbers(got)]


def no_items_problems(w, name):
    before = state(w).get("versions")
    now = versions(w, name)
    problems = []
    if before is not None and now != before:
        problems.append(f"its versions were {before} and are now {now}")
    held = [(v, items) for v, items in now if items]
    if held:
        problems.append(f"it holds items: {held}")
    return problems


def labels_problems(labels):
    """What in an item's labels differs from the public, trusted labels `ds` declares."""
    if not isinstance(labels, dict):
        return [f"its labels are {labels!r}, not an object"]
    level = (labels.get("confidentiality") or {}).get("level")
    out = [] if level == "public" else [f"its confidentiality is {labels.get('confidentiality')!r}, not public"]
    if labels.get("integrity") != "trusted":
        out.append(f"its integrity is {labels.get('integrity')!r}, not trusted")
    return out


# --- the MCP server's tool


def call(w, dataset, text):
    """One call of `dataset_import` as the owner: {"isError", "text", "json"}, kept in order."""
    require(w)
    got = oa.mcp_call(w, "owner", TOOL, {"dataset": dataset, "text": text})
    state(w).setdefault("calls", []).append({"dataset": dataset, "text": text, "result": got})
    return got


def calls(w):
    got = state(w).get("calls")
    if not got:
        raise AssertionError(f"{TOOL} was not called before this step")
    return got


def sha(data):
    return hashlib.sha256(data).hexdigest()


def answer_problems(result, digest, dataset, version, item):
    """What keeps a tool's or the CLI's answer from being the API's import answer for an item."""
    doc = result.get("json") if "json" in result else result
    if result.get("isError"):
        return [f"it is an error: {result.get('text', '')[:300]!r}"]
    if not isinstance(doc, dict):
        return [f"it is {str(result.get('text', doc))[:300]!r}, not the API's JSON answer"]
    want = [("digest", digest), ("dataset", dataset), ("item", item)]
    if version is not None:
        want.append(("version", version))
    return [f"its {k} is {doc.get(k, 'missing')!r}, not {v!r}" for k, v in want if doc.get(k) != v]


def one_answer_problems(got, digests, version=None):
    """What keeps the command's standard output from being one answer of the API's import naming
    the items of `digests`, numbered from 1, in order (area 5.21's answer)."""
    try:
        doc = json.loads(got["stdout"])
    except ValueError:
        return [f"its standard output is not one JSON object: {got['stdout'][-400:]!r}"]
    if not isinstance(doc, dict):
        return [f"it printed {doc!r}, not one answer"]
    items = doc.get("items")
    if not isinstance(items, list):
        return [f"its answer {json.dumps(doc)[:400]} holds no list of items"]
    out = [] if doc.get("dataset") == state_name(got) else [f"its dataset is {doc.get('dataset')!r}"]
    if version is not None and doc.get("version") != version:
        out.append(f"its version is {doc.get('version')!r}, not {version}")
    got_items = [(i.get("item"), i.get("digest")) for i in items if isinstance(i, dict)]
    want = list(enumerate(digests, start=1))
    if got_items != want:
        out.append(f"its items are {got_items}, not {want}")
    return out


def state_name(got):
    return got["args"][0] if got.get("args") else None


def one_version_problems(w, name, items):
    """What keeps every item of `items` from being in one version, the one version `name` gained
    since it was declared."""
    before = {v for v, _ in state(w).get("versions") or []}
    got = ds.dataset(w, name)
    new = [v for v in ds.version_numbers(got) if v not in before]
    if len(new) != 1:
        return [f"it gained the versions {new} since it was declared, not one"]
    held = [i.get("item") for i in ds.version(w, new[0], name)]
    return [] if held == items else [f"its version {new[0]} holds the items {held}, not {items}"]


def error_text(result):
    return result.get("text") or json.dumps(result.get("json"))


# --- the files, and the CLI


def folder(w):
    s = state(w)
    if "folder" not in s:
        s["folder"] = w.tmp / "files"
        s["folder"].mkdir(parents=True, exist_ok=True)
        s["files"] = {}
    return s["folder"]


def make_file(w, name, data):
    path = folder(w) / name
    path.write_bytes(data)
    state(w)["files"][name] = sha(data)
    return path


def random_file(w, name, size):
    """`name` of `size` random bytes, written a MiB at a time."""
    path = folder(w) / name
    h = hashlib.sha256()
    with open(path, "wb") as f:
        left = size
        while left:
            chunk = os.urandom(min(left, MIB))
            f.write(chunk)
            h.update(chunk)
            left -= len(chunk)
    state(w)["files"][name] = h.hexdigest()
    return path


def size_of(words):
    if words not in SIZES:
        raise AssertionError(f"the area's files are of {', '.join(SIZES)}, not {words}")
    return SIZES[words]


def run(w, command, cwd=None, before=None):
    """`drome dataset import …` as the owner in the files' folder, or in `cwd`: {"status",
    "stdout", "stderr", "args", "peak_kib", "where", "dataset", "versions after"}, each run kept in
    order with the versions its Dataset lists just after it. `before` runs in the child before GNU time starts, as
    area 5.21 sets a limit of open files."""
    require(w)
    words = shlex.split(command)
    if words[:3] != ["drome", "dataset", "import"]:
        raise AssertionError(f"the area's command is drome dataset import, not {command}")
    if not os.access(TIME, os.X_OK):
        raise AssertionError(f"the test machine has no {TIME}, with which the CLI's peak memory is read")
    argv = [*oa.prefix(w, "owner"), "--socket", str(w.drome.socket), *words[1:]]
    out_path, err_path, peak_path = (folder(w) / n for n in (".stdout", ".stderr", ".peak"))
    with open(out_path, "wb") as out, open(err_path, "wb") as err:
        try:
            proc = subprocess.Popen([TIME, "-f", "%M", "-o", str(peak_path), *argv],
                                    cwd=str(cwd or folder(w)), preexec_fn=before,
                                    stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        except OSError as e:
            raise AssertionError(f"`{command}` could not be run: {e}") from None
        try:
            proc.wait(CLI_WAIT)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise AssertionError(f"`{command}` had not ended after {CLI_WAIT:.0f} s") from None
    got = {"status": proc.returncode, "args": words[3:], "peak_kib": peak_of(peak_path),
           "stdout": out_path.read_text(encoding="utf-8", errors="replace"),
           "stderr": err_path.read_text(encoding="utf-8", errors="replace"),
           "where": os.path.relpath(cwd, folder(w)) if cwd else "",
           "dataset": words[3] if len(words) > 3 else None}
    try:
        got["versions after"] = ds.version_numbers(ds.dataset(w, got["dataset"]))
    except AssertionError:
        got["versions after"] = None
    state(w)["ran"] = got
    state(w).setdefault("runs", []).append(got)
    return got


def peak_of(path):
    """The peak resident memory, in KiB, GNU time wrote to `path`: its last line, a number."""
    try:
        last = path.read_text(encoding="utf-8").strip().splitlines()[-1]
        return int(last)
    except (OSError, IndexError, ValueError):
        return None


def ran(w):
    got = state(w).get("ran")
    if not got:
        raise AssertionError("no command was run before this step")
    return got


def lines(text):
    return [line for line in text.splitlines() if line.strip()]


def json_lines(text):
    out = []
    for line in lines(text):
        try:
            out.append(json.loads(line))
        except ValueError:
            out.append(None)
    return out


def said(got):
    return f"exit {got['status']}, stdout {got['stdout'][-400:]!r}, stderr {got['stderr'][-400:]!r}"


def nonce_text(what):
    return f"{what} {programs.nonce()}\n".encode()
