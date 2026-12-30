# SPDX-License-Identifier: Apache-2.0
"""Area 12.3's support: academia taken by its pin (BEHAVIOUR-SPECS.md, 12.3; FS-957 to FS-960).

- **"The pin"** is `tools/academia.pin`, read as support/academia_pin.py reads it; "the academia
  image the suite runs" is what support/academia.py finds for every scenario that runs academia,
  in containerd's namespace `drome`.
- **"A pin naming small-image in a test registry"** is a copy of the pin, in the scenario's folder,
  whose `registry` is `127.0.0.1:<port>/small-image:1`, an address of a registry of the scenario's
  own: an HTTP server, at a port the system chose, that answers the registry API's reads with what
  test/fixtures/small-image.tar (test/fixtures/small_image.py) holds, and counts the requests; the
  digest of its `image`, `small-image:1@<digest>`, is the fixture's. "Its registry naming an image
  it lacks" is another name at that registry; "the digest of its image changed" another digest of
  the same form.
- **"The suite takes academia from it into an empty namespace"** runs what run_parallel.py runs
  before any worker, `python test/support/academia_pin.py`, with DROME_ACADEMIA_PIN naming the copy
  and DROME_ACADEMIA_NAMESPACE a containerd namespace of the scenario's own, no
  DROME_ACADEMIA_IMAGE, and a test cache of the scenario's own (XDG_CACHE_HOME), so that its lock
  is the scenario's. "It stops" is that run exiting other than 0; what it names
  is what it wrote. The namespace's images are removed, and the namespace with them, when the
  scenario ends.
- **"A pull request of drome-coder from the branch B, changing F"** is a repository of the
  scenario's own: a first commit holding `tools/academia.pin` and
  `tools/python/specs/check_lock.py` as they are, and a second, on the branch B, changing each of
  F. "The lock checks it" runs this repository's tools/python/specs/check_lock.py there, as CI's
  lock job does: the two commits as its arguments, PR_AUTHOR `drome-coder` and PR_HEAD_REF B.
  "It passes" is its exit 0; "it fails, naming …" is another status, its output naming each. The
  verdict of area 12.4 has the same two wordings (support/suites.py), so they read whichever of the
  two judged last in the scenario; what the verdict names, it names as at fault, and nothing else so.
- **"drome's repository is read"**: its files are `git ls-files` where the tree has a `.git`, else
  every file under it but `.git`, `.venv`, `reports`, `__pycache__` and `target` folders. A file
  "names" a path when its text holds it; "a path inside a tool's folder" is `tools/<name>/` for a
  name tools/SUITES lists, built here from the list, so that no file of test/ holds one. The folders
  left out of the search are the scenario's own, and the tools' folders. "Every module code/vm/
  imports" is every `import` and `from`
  of the Python files under `code/vm/`, and every module they load by its path with importlib
  (`spec_from_file_location`), whose path is worked out where it is built from the file's own
  folder and names; one whose path cannot be worked out is not shown to be of `code/vm/`.
"""
import ast
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import uuid
from pathlib import Path

from support import academia_pin as pin

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "test" / "fixtures"
SMALL = "small-image"
TAKE_WAIT = 300
LOCK = ROOT / "tools" / "python" / "specs" / "check_lock.py"
CODER = "drome-coder"
SKIP_DIRS = {".git", ".venv", "reports", "__pycache__", "target", "node_modules"}


def quoted(text):
    """The words of a list such as `"a", "b" and "c"`."""
    return re.findall(r'"([^"]*)"', text)


def state(w):
    return w.proj.setdefault("pins", {})


# --- the pin


def read_pin():
    """(the pin's (key, value) lines in order, as {key: value})."""
    try:
        got = pin.lines(pin.PIN)
    except pin.Stop as e:
        raise AssertionError(str(e)) from None
    return got, dict(got)


# --- small-image, served


class Served:
    """A registry on 127.0.0.1, at a port the system chose, holding the image of
    test/fixtures/small-image.tar as `small-image:1`: the registry API's reads of its manifest, by
    tag or digest, and of its blobs, 404 for anything else. `gets` counts every request. Stopped
    with the scenario (World.watchers)."""

    def __init__(self, path):
        with tarfile.open(path) as t:
            blobs = {"sha256:" + m.name.rsplit("/", 1)[1]: t.extractfile(m).read()
                     for m in t.getmembers() if m.isfile() and m.name.startswith("blobs/sha256/")}
            entry = json.load(t.extractfile("index.json"))["manifests"][0]
        name, tag = entry["annotations"]["org.opencontainers.image.ref.name"].split(":", 1)
        answers = {f"/v2/{name}/blobs/{d}": (d, "application/octet-stream") for d in blobs}
        answers.update({f"/v2/{name}/manifests/{r}": (entry["digest"], entry["mediaType"])
                        for r in (tag, entry["digest"])})
        served = self
        self.gets = 0

        class Handler(http.server.BaseHTTPRequestHandler):
            def answer(self, body):
                served.gets += 1
                got = answers.get(self.path.split("?", 1)[0])
                if got is None:
                    self.send_error(404)
                    return
                digest, media = got
                self.send_response(200)
                self.send_header("Content-Type", media)
                self.send_header("Content-Length", str(len(blobs[digest])))
                self.send_header("Docker-Content-Digest", digest)
                self.end_headers()
                if body:
                    self.wfile.write(blobs[digest])

            def do_GET(self):  # noqa: N802
                self.answer(True)

            def do_HEAD(self):  # noqa: N802
                self.answer(False)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server.server_address[1]}"
        self.address = f"{self.host}/{name}:{tag}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def __exit__(self, *exc):
        self.stop()


def small_facts():
    sys.path.insert(0, str(FIXTURES))
    import small_image
    try:
        return small_image.facts()
    finally:
        sys.path.remove(str(FIXTURES))


def namespace(w):
    s = state(w)
    if "namespace" not in s:
        s["namespace"] = f"drome-test-pin-{uuid.uuid4().hex[:12]}"
        w.watchers.append(NamespaceGone(s["namespace"]))
    return s["namespace"]


class NamespaceGone:
    """Removes a scenario's namespace, and its images, when the scenario ends."""

    def __init__(self, ns):
        self.ns = ns

    def stop(self):
        if shutil.which("ctr") is None:
            return
        r = subprocess.run(["ctr", "-n", self.ns, "images", "ls", "-q"], capture_output=True, text=True,
                           timeout=60)
        for ref in r.stdout.split():
            subprocess.run(["ctr", "-n", self.ns, "images", "rm", "--sync", ref], capture_output=True, timeout=120)
        subprocess.run(["ctr", "namespaces", "rm", self.ns], capture_output=True, timeout=60)

    def __exit__(self, *exc):
        self.stop()


def pin_copy(w, change=None):
    """A copy of the pin naming small-image in the scenario's registry; with `change`, "registry"
    naming an image it lacks or "image" another digest. Its path."""
    facts = small_facts()
    s = state(w)
    if "served" not in s:
        s["served"] = Served(FIXTURES / f"{SMALL}.tar")
        w.watchers.append(s["served"])
    pairs, _ = read_pin()
    want = {"registry": s["served"].address, "image": f"{facts['name']}@{facts['digest']}"}
    if change == "registry":
        want["registry"] = f"{s['served'].host}/no-{SMALL}:1"
    elif change == "image":
        want["image"] = f"{facts['name']}@sha256:{hashlib.sha256(uuid.uuid4().bytes).hexdigest()}"
    elif change is not None:
        raise AssertionError(f"the step changes registry or image, not {change}")
    lines = ["# A copy of tools/academia.pin naming small-image (area 12.3)."]
    lines += [f"{k}={want.get(k, v)}" for k, v in pairs]
    path = w.tmp / f"academia-{uuid.uuid4().hex[:8]}.pin"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    s["pin"] = {"path": path, "values": want, "true": {"digest": facts["digest"]},
                "name": facts["name"], "digest": want["image"].split("@", 1)[1]}
    return path


def the_pin(w):
    got = state(w).get("pin")
    if not got:
        raise AssertionError("the scenario made no pin before this step")
    return got


def take(w):
    """What run_parallel.py runs before any worker, on the scenario's pin and namespace:
    {"status", "out", "err", "gets"}, `gets` the requests the registry had during the run."""
    p = the_pin(w)
    ns = namespace(w)
    env = dict(os.environ, **{pin.PIN_ENV: str(p["path"]), pin.NAMESPACE_ENV: ns,
                              "XDG_CACHE_HOME": str(w.tmp / "cache")})
    env.pop(pin.IMAGE_ENV, None)
    served = state(w)["served"]
    before = served.gets
    try:
        r = subprocess.run([sys.executable, str(ROOT / "test" / "support" / "academia_pin.py")],
                           capture_output=True, text=True, timeout=TAKE_WAIT, env=env, cwd=str(ROOT))
    except subprocess.TimeoutExpired:
        raise AssertionError(f"taking academia from {p['path']} did not end within {TAKE_WAIT} s") from None
    got = {"status": r.returncode, "out": r.stdout, "err": r.stderr, "gets": served.gets - before}
    state(w).setdefault("takes", []).append(got)
    return got


def last_take(w):
    got = state(w).get("takes")
    if not got:
        raise AssertionError("the scenario took academia from no pin before this step")
    return got[-1]


def said(got):
    return f"it exited {got['status']} and wrote {(got['out'] + got['err']).strip()[-800:]!r}"


def held(w, name):
    """[(ref, digest)] of the images called `name` in the scenario's namespace."""
    if shutil.which("ctr") is None:
        raise AssertionError("there is no ctr on this host to read the namespace with")
    try:
        return pin.found(name, pin.images(namespace(w)))
    except pin.Stop as e:
        raise AssertionError(str(e)) from None


def holds_problems(w):
    """What is wrong with the namespace holding the pin's image with the pin's digest."""
    p = the_pin(w)
    got = held(w, p["name"])
    if not got:
        return [f"the namespace {namespace(w)} holds no image {p['name']}"]
    return [f"it holds {ref} with the digest {d}, not the pin's, {p['digest']}" for ref, d in got if d != p["digest"]]


# --- the lock


def git(repo, *args):
    r = subprocess.run(["git", "-c", "user.name=drome-tests", "-c", "user.email=tests@drome.invalid",
                        "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main", *args],
                       cwd=str(repo), capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout.strip()


def pull_request(w, branch, files):
    """The scenario's repository: a base commit, and `branch` changing each of `files`. Its
    (repository, base, head)."""
    repo = w.tmp / f"lock-{uuid.uuid4().hex[:8]}"
    repo.mkdir()
    git(repo, "init", "-q")
    for rel in ("tools/academia.pin", "tools/python/specs/check_lock.py"):
        dest = repo / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((ROOT / rel).read_bytes())
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "-b", branch)
    for rel in files:
        dest = repo / rel
        if not dest.is_file():
            raise AssertionError(f"the scenario's repository holds no {rel} to change")
        dest.write_bytes(dest.read_bytes() + b"# changed by the scenario\n")
    git(repo, "commit", "-q", "-am", f"change {', '.join(files)}")
    head = git(repo, "rev-parse", "HEAD")
    state(w)["pr"] = {"repo": repo, "base": base, "head": head, "branch": branch, "files": list(files)}
    return repo, base, head


def lock_checks(w):
    pr = state(w).get("pr")
    if not pr:
        raise AssertionError("the scenario made no pull request before this step")
    env = dict(os.environ, PR_AUTHOR=CODER, PR_HEAD_REF=pr["branch"])
    r = subprocess.run([sys.executable, str(LOCK), pr["base"], pr["head"]], cwd=str(pr["repo"]),
                       capture_output=True, text=True, timeout=120, env=env)
    got = {"who": "the lock", "status": r.returncode, "out": r.stdout, "err": r.stderr}
    state(w)["judged"] = got
    return got


def judged(w):
    """What the lock, or area 12.4's verdict, said last."""
    got = state(w).get("judged")
    if got is None:
        raise AssertionError("neither the lock nor the verdict judged anything before this step")
    return got


def passes(w):
    """(who judged and what it said, what is wrong with its having passed)."""
    got = judged(w)
    return got["who"], [] if got["status"] == 0 else [said(got)]


def fails(w, names):
    """(who judged and what it said, what is wrong with its having failed naming `names`)."""
    got = judged(w)
    text = got["out"] + got["err"]
    problems = [] if got["status"] != 0 else ["it passed"]
    if "at_fault" in got:
        problems += [f"it does not name {n} as at fault" for n in names if n not in got["at_fault"]]
        problems += [f"it names {n} as at fault" for n in got["at_fault"] if n not in names]
    else:
        problems += [f"it does not name {n}" for n in names if n not in text]
    return f"{got['who']}: {said(got)}", problems


# --- drome's repository


def repository_files(root=ROOT):
    """Every file of the repository, as paths relative to `root` with forward slashes."""
    if (root / ".git").exists():
        r = subprocess.run(["git", "ls-files", "-z"], cwd=str(root), capture_output=True, timeout=120)
        if r.returncode == 0:
            return sorted(p for p in r.stdout.decode("utf-8", "replace").split("\0")
                          if p and (root / p).is_file())
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            out.append((Path(dirpath) / f).relative_to(root).as_posix())
    return sorted(out)


def naming(files, roots, but, paths, root=ROOT):
    """{file: [the paths it names]} of the files under `roots`, but those under `but`, whose text
    names any of `paths`."""
    out = {}
    for rel in files:
        if not rel.startswith(tuple(roots)) or rel.startswith(tuple(but)):
            continue
        try:
            text = (root / rel).read_bytes().decode("utf-8", "replace")
        except OSError:
            continue
        hits = [p for p in paths if p in text]
        if hits:
            out[rel] = hits
    return out


STDLIB = set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}


class _Where:
    """Works out a path expression built from the file's own folder, Path(__file__), `.parent`,
    `.resolve()` and `/` with string constants; None where it cannot."""

    def __init__(self, path, tree):
        self.path = path
        self.names = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                got = self.value(node.value)
                if got is not None:
                    self.names[node.targets[0].id] = got

    def value(self, node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name):
            if node.id == "__file__":
                return self.path
            return self.names.get(node.id)
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id == "Path" and len(node.args) == 1:
                got = self.value(node.args[0])
                return Path(got) if got is not None else None
            if isinstance(f, ast.Attribute) and f.attr in ("resolve", "absolute") and not node.args:
                return self.value(f.value)
            return None
        if isinstance(node, ast.Attribute) and node.attr == "parent":
            got = self.value(node.value)
            return Path(got).parent if got is not None else None
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            a, b = self.value(node.left), self.value(node.right)
            return Path(a) / b if a is not None and isinstance(b, str) else None
        return None


def foreign_imports(folder):
    """[(file, what it imports)] of the Python files under `folder` (absolute), each import that is
    of neither `folder` nor Python's standard library."""
    folder = Path(folder).resolve()
    local = {p.stem for p in folder.rglob("*.py")} | {p.name for p in folder.iterdir() if p.is_dir()}
    out = []
    for f in sorted(folder.rglob("*.py")):
        rel = f.relative_to(folder.parents[1]).as_posix() if len(folder.parents) > 1 else f.name
        tree = ast.parse(f.read_text(encoding="utf-8"))
        where = _Where(f.resolve(), tree)
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                mods = [node.module]
            for m in mods:
                top = m.split(".")[0]
                if top not in STDLIB and top not in local:
                    out.append((rel, m))
            if isinstance(node, ast.Call):
                fn = node.func
                name = fn.attr if isinstance(fn, ast.Attribute) else fn.id if isinstance(fn, ast.Name) else ""
                if name == "spec_from_file_location":
                    arg = node.args[1] if len(node.args) > 1 else next(
                        (k.value for k in node.keywords if k.arg == "location"), None)
                    target = where.value(arg) if arg is not None else None
                    if target is None:
                        out.append((rel, f"a module loaded by its path at line {node.lineno}, which is not "
                                         "shown to be of the folder"))
                    else:
                        t = Path(os.path.normpath(str(target)))
                        if folder not in t.parents:
                            out.append((rel, f"{t.as_posix()}, loaded by its path"))
                elif name in ("import_module", "__import__", "run_path", "SourceFileLoader") and node.args:
                    arg = node.args[0]
                    v = arg.value if isinstance(arg, ast.Constant) and isinstance(arg.value, str) else None
                    if v is None or (v.split(".")[0] not in STDLIB | local):
                        out.append((rel, f"{v or 'a module'} loaded with {name} at line {node.lineno}"))
    return out


def repository_read(w):
    files = repository_files()
    state(w)["repository"] = files
    return files


def files_read(w):
    got = state(w).get("repository")
    if got is None:
        raise AssertionError("drome's repository was not read before this step")
    return got
