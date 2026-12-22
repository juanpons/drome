# SPDX-License-Identifier: Apache-2.0
"""Area 5.21's support: importing a folder as a Dataset (BEHAVIOUR-SPECS.md, 5.21; ARCHITECTURE.md,
"drome's API, from area 5.21").

- **A step that needs this area fails as not implemented** until drome's build lists area 5.21:
  each command is run only then, since a CLI that takes no folder could exit 2 as a row expects.
- **`ds` and `nope`** are area 5.19's (support/session_imports.py): `ds` a Dataset of the owner's,
  public and trusted, with no items, its versions read once declared; `nope` names no Dataset.
  "Has no version" is that `ds` still lists the versions it listed then, and no other.
- **The files** are made in the scenario's folder of files (session_imports.folder), the directory
  the command runs in unless a step names another: "the folder F" is `<files>/F`, "the directory
  D" is `<files>/D`, and a file named alone is `<files>/<name>`. A text file holds a line of its
  own name and a nonce of the scenario's, so that no other import labels its bytes; "changes" writes
  another nonce, and "changes back" its first bytes again. `img.png` is 200 bytes of `x` with a
  zero byte at offset 100; `latin.txt` is Latin-1 text holding `é` (the one byte 0xE9) and no zero
  byte. Each file's SHA-256 is noted under its path from the folder of files.
- **The command** is `drome --socket <socket> dataset import <args>` as the owner, run as area 5.19
  runs it (session_imports.run), with the limit of open files a step gives set on it before it
  starts (RLIMIT_NOFILE, inherited through GNU time). Every run is kept, in order, with the
  Dataset's versions just after it.
- **"One answer"** is the command's standard output, parsing as one JSON object: the API's import
  answer, `{"dataset", "version", "items": [{"item", "path", "digest", "supersedes"}], "present"}`,
  with the CLI's `"skipped": [{"path", "reason"}]`. "Its answer naming corrects n" is the answer's
  entry for the new item superseding n.
- **An item's path** is the `path` that `dataset_item` gives; a version's listing is
  `dataset_version`'s `items`.
- **BS-612's job** `j-paths` has the agent node `n1` on the test model `tm` and the program node
  `p1`, each declaring `ds` as an input. `p1` reports what `GET /v1/attempt` answered it through
  REPORTER, as area 7.4's readers do (support/academia.py), then hands over bytes of its own.
  `lineage()` is read of `p1`'s output; the request of `n1` is the first request `tm` received.
"""
import json
import os

from doubles.tm import text_of
from support import academia as ac
from support import context as cx
from support import datasets as ds
from support import programs
from support import session_imports as si
from support.world import REPORTER, UNIT_WAIT

AREA = "5.21"
JOB = "j-paths"
AGENT, PROGRAM = "n1", "p1"
MODEL = "tm"


def state(w):
    return si.state(w)


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError("not implemented: drome's build does not list area 5.21, in which `drome "
                             "dataset import` takes a folder, keeps each item's path and makes one "
                             "version per import")


# --- the files


def root(w):
    return si.folder(w)


def put(w, rel, data):
    """`rel`, a path from the folder of files, holding `data`: its SHA-256 noted."""
    path = root(w) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    state(w)["files"][rel] = si.sha(data)
    state(w).setdefault("bytes", {})[rel] = data
    return path


def text_file(w, rel):
    return put(w, rel, si.nonce_text(rel))


def in_folder(folder, name):
    return f"{folder}/{name}"


def binary(w, rel, offset):
    data = bytearray(b"x" * max(200, offset + 1))
    data[offset] = 0
    return put(w, rel, bytes(data))


def latin1(w, rel, char):
    data = f"caf{char} {programs.nonce()}\n".encode("latin-1")
    if b"\0" in data:
        raise AssertionError(f"the scenario's Latin-1 text holds a zero byte: {data!r}")
    return put(w, rel, data)


def link(w, rel, target):
    path = root(w) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(target, path)
    return path


def many(w, folder, n, size):
    """`n` text files of `size` bytes in `folder`, named so that their natural order is their
    number's."""
    for k in range(1, n + 1):
        head = f"{folder}/f{k}.txt {programs.nonce()} ".encode()
        put(w, f"{folder}/f{k}.txt", (head + b"." * size)[:size - 1] + b"\n")


def change(w, rel):
    """`rel` written with other bytes; its first bytes are kept for changing it back."""
    s = state(w)
    s.setdefault("first bytes", {}).setdefault(rel, s["bytes"][rel])
    return put(w, rel, si.nonce_text(f"{rel} changed"))


def change_back(w, rel):
    first = (state(w).get("first bytes") or {}).get(rel)
    if first is None:
        raise AssertionError(f"{rel} was not changed before this step")
    return put(w, rel, first)


def unreadable(w, rel):
    path = root(w) / rel
    if not path.is_file():
        raise AssertionError(f"the scenario made no file {rel}")
    os.chmod(path, 0)
    if os.access(path, os.R_OK):
        raise AssertionError(f"the scenario cannot make {rel} unreadable to the tests' own user, the "
                             "owner: is the suite run as root?")


# --- the command


def run(w, command, where=None, open_files=None):
    """`drome dataset import …` as the owner, in the folder of files or in `where` under it, with a
    limit of `open_files` when given: area 5.19's run, which keeps every run."""
    require(w)

    def limit():
        import resource  # Linux's, where the suite runs
        resource.setrlimit(resource.RLIMIT_NOFILE, (open_files, open_files))
    return si.run(w, command, cwd=root(w) / where if where else None,
                  before=limit if open_files is not None else None)


def runs(w):
    got = state(w).get("runs")
    if not got:
        raise AssertionError("no command was run before this step")
    return got


def answer(got):
    """The one answer the command printed: its standard output as one JSON object."""
    try:
        doc = json.loads(got["stdout"])
    except ValueError:
        doc = None
    if not isinstance(doc, dict):
        raise AssertionError(f"the command did not print one answer, a JSON object: {si.said(got)}")
    return doc


def items_of(doc):
    items = doc.get("items")
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        raise AssertionError(f"the answer {json.dumps(doc)[:600]} holds no list of items")
    return items


def path_key(w, got, path):
    """The key of the file an item's path names, from the folder of files: the path under the
    folder imported, or under the directory the command ran in."""
    args = got["args"][1:]
    base = got["where"]
    if len(args) == 1 and (root(w) / base / args[0]).is_dir():
        base = os.path.normpath(os.path.join(base, args[0]))
    return os.path.normpath(os.path.join(base, path)).replace(os.sep, "/") if base else path


# --- the Dataset


def baseline(w):
    """The versions `ds` listed once declared."""
    s = state(w)
    if "versions" not in s:
        raise AssertionError("the scenario declared no Dataset with no items")
    return [v for v, _ in s["versions"]]


def new_versions(w, name):
    """The versions `name` lists past those it listed once declared, each with its listing."""
    before = set(baseline(w))
    got = ds.version_numbers(ds.dataset(w, name))
    return [(v, ds.version(w, v, name)) for v in got if v not in before]


def no_version_problems(w, name):
    got = new_versions(w, name)
    return [f"it has the versions {[v for v, _ in got]} past those it had once declared"] if got else []


def latest_items(w, name):
    """The items of `name`'s latest version, in order."""
    got = ds.dataset(w, name)
    return ds.version(w, got["version"], name)


def item_problems(rec, path, digest, supersedes=False):
    """What keeps an item's record from naming `path` and `digest`, and superseding `supersedes`
    when it is given (None for none)."""
    out = []
    if rec.get("path") != path:
        out.append(f"its path is {rec.get('path', 'missing')!r}, not {path!r}")
    if digest is not None and rec.get("digest") != digest:
        out.append(f"its digest is {rec.get('digest')!r}, not {digest}")
    if supersedes is not False and rec.get("supersedes") != supersedes:
        out.append(f"it supersedes {rec.get('supersedes', 'nothing given')!r}, not {supersedes!r}")
    return out


# --- BS-612: a job reading ds


def reports_attempt(node):
    return "; ".join([ac.attempt_body(), programs.report("attempt", node, attempt='"$r"'),
                      programs.emit_unique(node)])


def reader_nodes(w, dataset):
    """j-paths: n1 on tm and p1, each reading `dataset`."""
    w.job_name, w.node_name = JOB, AGENT
    w.node["model"] = MODEL
    w.program(PROGRAM, reports_attempt(PROGRAM))
    w.dataset_inputs[AGENT] = [dataset]
    w.dataset_inputs[PROGRAM] = [dataset]


def run_reader_job(w, dataset, nodes_set=False):
    """j-paths admitted and settled; its nodes set here unless the step has set them (BS-670 gives
    p1 a script of its own)."""
    require(w)
    if MODEL not in w.models:
        w.register_model(MODEL)
    if not nodes_set:
        reader_nodes(w, dataset)
    w.ensure_applied()
    w.settle()
    state(w)["job"] = w.job_id


def attempt_of(w, node):
    """What GET /v1/attempt answered `node`, as it reported it."""
    got = w.wait_reports(f"{node} reporting its attempt",
                         lambda reports: [r for r in reports
                                          if r.get("report") == "attempt" and r.get("node") == node],
                         UNIT_WAIT)[0]
    try:
        return json.loads(got.get("attempt") or "")
    except ValueError:
        raise AssertionError(f"GET /v1/attempt answered {node} {got.get('attempt')!r}, not JSON") from None


def request_lines(w):
    """Every line of every message of the first step request the test model received."""
    got = cx.step_requests(w.doubles[MODEL].received())
    if not got:
        raise AssertionError(f"{MODEL} received no request of {AGENT}")
    return [line for m in cx.messages(got[0]) for line in str(text_of(m.get("content")) or "").splitlines()]


def reporter(w):
    return w.doubles.get(REPORTER)


def objects_naming(doc, digest):
    """Every JSON object within `doc` that holds `digest` as one of its own values."""
    if isinstance(doc, dict):
        if digest in doc.values():
            yield doc
        for v in doc.values():
            yield from objects_naming(v, digest)
    elif isinstance(doc, list):
        for v in doc:
            yield from objects_naming(v, digest)


# --- fixes-13: what a program reading a Dataset is given (FS-691)


def input_image():
    """A program image holding busybox's base64, for the commands' bytes (support/program_commands.py)."""
    from support import program_commands as pc
    return pc.image()


def listing_and_read(node, name):
    """Reports GET /v1/attempt, runs `drome-input list` and `drome-input read <name>`, each reported as
    area 5.23's commands are, then hands over bytes of its own."""
    from support import program_commands as pc
    return "; ".join([pc.in_tmp(), ac.attempt_body(), programs.report("attempt", node, attempt='"$r"'),
                      pc.run_reported(node, "drome-input", ["drome-input", "list"]),
                      pc.run_reported(node, "drome-input", ["drome-input", "read", programs.q(name)]),
                      programs.emit_unique(node)])


def listed_and_read(w, node):
    """What `drome-input list` and the read reported, in that order."""
    from support import program_commands as pc
    got = pc.last_run(w, node, "drome-input", 2)
    return got[0], got[1]
