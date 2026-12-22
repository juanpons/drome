# SPDX-License-Identifier: Apache-2.0
"""Area 7.4's support: training a model, academia (BEHAVIOUR-SPECS.md, 7.4; ARCHITECTURE.md, "drome's
API, from area 7.4"), and the academia image every area runs.

- **A step that needs this area fails as not implemented** until drome's build lists area 7.4. One
  that needs academia then fails until the image is in containerd's namespace `drome`.
- **The academia image** is the one tools/academia.pin names, taken by its sum and its digest
  (support/academia_pin.py, FS-958), or `DROME_ACADEMIA_IMAGE` where it is set. It is found among
  containerd's images by its name, or by a name ending in `/<it>`, as an import may qualify it.
  The suite runs no CUDA image (FS-958, choice N).
- **academia outside drome** — `academia pack` — runs in that image as the tests' own user, the
  files it reads and writes bound under /work (doubles/rootfs.py).
- **tiny-llama** is test/fixtures/tiny-llama/, made by test/fixtures/tiny_llama.py. Its packed
  weights artifact is made by the image when first needed and kept in the test cache under the
  image's digest (decided by the owner, 2026-11-02, in the test session of area 7.4).
- **`mw` and `pairs`**, which the area's preamble names, are declared when first needed (no
  Background gives them since specs-academia-pin-v1; environment.py, area_background), so that a
  Given can still change the labels of the weights (BS-517): `base-weights`, a Dataset of
  `default`, public unless a step says otherwise, holding the packed tiny-llama; `mw` version 1
  declared by the owner with that digest as its `weights`, as ARCHITECTURE has the owner declare a
  base model; and `pairs`, public, holding 8 training examples, each the scenario's own.
- **A node reading the model** is a program node of j1 declaring the input `{model: <ref>}`
  (World.model_inputs). "Reports the digests of its inputs" is its program reporting GET
  /v1/attempt through REPORTER; the digests are every SHA-256 its `inputs` hold. In BS-515 its
  program first waits at REPORTER, held by the test, so the job is admitted, and version 2
  applied, before the node reads anything.
- **BS-518's 16 GiB** are imported through drome's API in a stream of the test's own over the API
  socket, from a seeded generator, hashed as they go; its node first reads its input with `unit
  hash` (doubles/unit.c) and reports what it read, then relays it into its output with `unit
  relay`, since drome refuses a request once the output is handed over ("Messages", FS-55;
  fixes-9, BS-518); and the output is read back through the API as a stream, and hashed. The
  client's own calls hold a body whole, which 16 GiB cannot be.
- **BS-521** (specs-academia-pin-v1). "The item bad" is a JSON object of the scenario's own that is
  no training example, imported into `pairs`. `train` is a program node of j1 in the tests' program
  image reading `pairs`, declaring no GPU, whose program calls drome's `drome_complain` naming that
  item's digest with the step's reason, and exits 0; "runs on the CPU" is that node, which
  declares no GPU, admitted and its first attempt awaited. The complaint is read from the job log's
  intents of `drome_complain`; the question from the node's open questions.
"""
import copy
import hashlib
import io
import json
import random
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from doubles import images
from doubles import rootfs
from support import academia_pin as pin
from support import programs
from support import resources as rs
from support.records import Log, written
from support.world import REPORTER, UNIT_WAIT

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "test" / "fixtures"
sys.path.insert(0, str(FIXTURES))
import tiny_llama  # noqa: E402

AREA = "7.4"
JOB = "j1"
BASE = "tiny-llama"
BASE_DATASET = "base-weights"
MODEL, PAIRS = "mw", "pairs"   # the Model and the Dataset of examples the area's preamble names
NAMESPACE = "drome"
CACHE = images.CACHE / "academia"
CHECK_BYTES = "chk-bytes"
CHECK_BYTES_SCRIPT = 'test -e /run/drome/output && echo "an output is there"'
WEIGHTS_OUTPUT = {"checks": [CHECK_BYTES], "strength": "executable"}
WINDOW = 2048
FREE = {"inputPerMTok": 0, "outputPerMTok": 0}
PUBLIC = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}
GIB = 1 << 30
BIG_SIZE = 16 * GIB
BIG_SEED = 549
BIG_FREE = 40 * GIB          # what ARCHITECTURE asks drome-ci to have free before BS-518
CHUNK = 1 << 20
RUN_WAIT = 120.0             # academia outside drome: pack, or llama.cpp's one token
TRAIN_WAIT = 900.0           # a training node, from admission to its end
BIG_WAIT = 3600.0            # BS-518's import, relay and read back, each
QUIET = 10.0                 # how long nothing new must start after a complaint

# --- the scenario's state


def state(w):
    if not hasattr(w, "academia"):
        w.academia = {}
    return w.academia


# --- what is built


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError("not implemented: drome's build does not list area 7.4, in which a "
                             "node reads a Model version's weights and academia trains a model")


def image_name():
    """The academia image's name: DROME_ACADEMIA_IMAGE, or the pin's `image` without its digest
    (support/academia_pin.py)."""
    try:
        return pin.image_name()
    except pin.Stop as e:
        raise AssertionError(f"academia's pin: {e}") from None


def ctr(*args, timeout=60, check=True):
    r = subprocess.run(["ctr", "-n", NAMESPACE, *args], capture_output=True, text=True,
                       timeout=timeout)
    if check and r.returncode != 0:
        raise AssertionError(f"ctr {' '.join(args[:3])}: {(r.stderr or r.stdout).strip()[-500:]}")
    return r


def found_image(name, listing):
    """(ref, digest) of the image called `name` in `ctr images ls` output, or None."""
    for line in listing.splitlines()[1:]:
        cols = line.split()
        if len(cols) < 3:
            continue
        ref = cols[0]
        if ref == name or ref.endswith("/" + name):
            digest = next((c for c in cols if c.startswith("sha256:")), "")
            return ref, digest
    return None


def image():
    """(ref, digest) of the academia image in containerd's namespace `drome`, taken from the pin
    first where it is not there (support/academia_pin.py)."""
    if shutil.which("ctr") is None:
        raise AssertionError("there is no ctr on this host to find the academia image with")
    try:
        pin.ensure()
    except pin.Stop as e:
        raise AssertionError(f"academia's pin: {e}") from None
    name = image_name()
    got = found_image(name, ctr("images", "ls").stdout)
    if not got:
        raise AssertionError(f"the academia image {name} is not in containerd's namespace {NAMESPACE}")
    return got


def image_ref():
    return image()[0]


def run_image(command, binds=(), timeout=RUN_WAIT):
    """`command` run in the academia image, each (host path, path, ro) of `binds`
    bound in: (exit status, what it printed). Unpacked and run as doubles/rootfs.py says, since
    `ctr run <image>` needs root on the client."""
    ref, digest = image()
    try:
        return rootfs.run(ref, digest, command, binds, timeout=timeout)
    except rootfs.Failed as e:
        raise AssertionError(f"running the academia image: {e}") from None


# --- tiny-llama, packed


def fixture_files(dest, chat_template=True):
    """tiny-llama's files copied to `dest`; without its chat template if so asked, or with the
    template `chat_template` when it is a string (BS-539)."""
    src = FIXTURES / BASE
    if tiny_llama.differs(src):
        raise AssertionError(f"{src} differs from what tiny_llama.py makes: {tiny_llama.differs(src)}")
    dest.mkdir(parents=True, exist_ok=True)
    for p in src.iterdir():
        shutil.copyfile(p, dest / p.name)
    if chat_template is not True:
        conf = json.loads((dest / "tokenizer_config.json").read_text(encoding="utf-8"))
        if isinstance(chat_template, str):
            conf["chat_template"] = chat_template
        else:
            conf.pop("chat_template", None)
        (dest / "tokenizer_config.json").write_bytes(
            (json.dumps(conf, indent=2) + "\n").encode("utf-8"))
    for p in dest.iterdir():
        p.chmod(0o644)
    dest.chmod(0o755)
    return dest


def pack(src, out_dir, name="weights.tar"):
    """`academia pack` of the directory `src`, writing `out_dir`/`name`: (status, message)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    out_dir.chmod(0o777)
    return run_image(["academia", "pack", "/work/in", f"/work/out/{name}"],
                     [(str(src), "/work/in", True), (str(out_dir), "/work/out", False)])


class locked:
    """A lock on a file of the cache, across the parallel workers."""

    def __init__(self, name):
        CACHE.mkdir(parents=True, exist_ok=True)
        self.path = CACHE / f"{name}.lock"

    def __enter__(self):
        import fcntl
        self.f = open(self.path, "w")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        import fcntl
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


def cache_key(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:24]


def packed_base(chat_template=True, name="tiny-llama"):
    """The bytes of tiny-llama's weights artifact, as this academia image packs it: packed once
    per image, and kept. With `chat_template` a string, tiny-llama with that template (BS-539),
    kept under `name`."""
    _, digest = image()
    fixture = cache_key([(p.name, hashlib.sha256(p.read_bytes()).hexdigest())
                         for p in sorted((FIXTURES / BASE).iterdir())])
    parts = (digest, fixture) if chat_template is True else (digest, fixture, chat_template)
    out = CACHE / f"{name}-{cache_key(*parts)}.tar"
    if out.is_file():
        return out.read_bytes()
    with locked(name):
        if out.is_file():
            return out.read_bytes()
        with tempfile.TemporaryDirectory(prefix="academia-pack-") as d:
            d = Path(d)
            src = fixture_files(d / "in", chat_template)
            code, message = pack(src, d / "out")
            made = d / "out" / "weights.tar"
            if code != 0 or not made.is_file():
                raise AssertionError(f"academia pack of tiny-llama exited {code}: {message[-1500:]}")
            tmp = out.with_suffix(".tmp")
            shutil.copyfile(made, tmp)
            tmp.replace(out)
    return out.read_bytes()


# --- a weights artifact, read


def members(data):
    """{name: bytes} of the regular files of a tar, names without a leading ./"""
    out = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            for m in t.getmembers():
                if m.isfile():
                    out[m.name[2:] if m.name.startswith("./") else m.name] = t.extractfile(m).read()
    except tarfile.TarError as e:
        raise AssertionError(f"the artifact is not a tar: {e}") from None
    return out


def manifest(files, what="the weights artifact"):
    raw = files.get("academia.json")
    if raw is None:
        raise AssertionError(f"{what} holds no academia.json: it holds {sorted(files)}")
    try:
        got = json.loads(raw)
    except ValueError:
        raise AssertionError(f"the academia.json of {what} is not JSON: {raw[:300]!r}") from None
    if not isinstance(got, dict):
        raise AssertionError(f"the academia.json of {what} is {got!r}, not an object")
    return got


# --- the Background, done once when first needed


def example(i, nonce, system=False):
    """Training example i: a request and its answer, each the scenario's own; after a system
    message when `system` (BS-541)."""
    msgs = [{"role": "system", "content": SYSTEM_TEXT}] if system else []
    msgs += [{"role": "user", "content": f"Say the colour of item {i}. ({nonce})"},
             {"role": "assistant", "content": f"Item {i} is {COLOURS[i % len(COLOURS)]}."}]
    return {"messages": msgs}


SYSTEM_TEXT = "You answer with the colour of the item asked about."


def lines_item(n, nonce, user_line=None):
    """Area 7.5 (FS-574): `n` training examples as one item of JSON Lines, one per line; line
    `user_line`, when given, ending with a message from the user."""
    out = []
    for i in range(1, n + 1):
        ex = example(i, nonce)
        if i == user_line:
            ex["messages"].append({"role": "user", "content": f"And item {i + 1}? ({nonce})"})
        out.append(json.dumps(ex))
    return ("\n".join(out) + "\n").encode()


COLOURS = ["red", "blue", "green", "yellow", "white", "black", "brown", "grey"]


def declare_dataset(w, name, labels):
    w.datasets[name] = labels
    w.apply([w.dataset_manifest(name)])


def import_bytes(w, name, data):
    got = w.api.import_artifact(name, data)
    if not isinstance(got, dict) or not isinstance(got.get("digest"), str) or len(got["digest"]) != 64:
        raise AssertionError(f"import_artifact({name}) answered {got!r}, not {{\"digest\", "
                             "\"dataset\", \"version\", \"item\"}")
    w.imported.setdefault(name, []).append(got["digest"])
    return got


def model_doc(w, name, version, weights):
    return {"apiVersion": "drome/v0", "kind": "Model",
            "metadata": {"name": name, "version": version},
            "spec": {"weights": weights, "contextWindow": WINDOW, "price": dict(FREE)}}


def area_background(w):
    """Area 7.4's `mw` and `pairs`, which its preamble names and, since specs-academia-pin-v1, no
    Background gives: declared when first needed, as the Background was (environment.py, before
    every scenario of @area-7.4). Nothing is read or run here."""
    s = state(w)
    s["area"] = True
    if not s.get("hooked"):
        s["hooked"] = True
        w.before_apply.append(lambda: realise(w))


def background_model(w):
    require(w)
    s = state(w)
    s["model"] = MODEL
    s.setdefault("base_labels", copy.deepcopy(PUBLIC))
    s["base"] = packed_base()
    s["pairs"] = {"name": PAIRS, "n": 8}


def realise(w):
    """The area's mw and pairs, done: base-weights, mw version 1 and the examples of pairs."""
    s = state(w)
    if s.get("area") and "model" not in s:
        background_model(w)
    if s.get("realised") or "model" not in s:
        return s
    s["realised"] = True
    declare_dataset(w, BASE_DATASET, s["base_labels"])
    got = import_bytes(w, BASE_DATASET, s["base"])
    if got["digest"] != hashlib.sha256(s["base"]).hexdigest():
        raise AssertionError(f"drome stored tiny-llama's weights as {got['digest']}, not as their "
                             f"SHA-256, {hashlib.sha256(s['base']).hexdigest()}")
    s["weights"] = {1: got["digest"]}
    w.apply([model_doc(w, s["model"], 1, got["digest"])])
    p = s.get("pairs")
    if p:
        declare_dataset(w, p["name"], copy.deepcopy(PUBLIC))
        nonce = programs.nonce()
        p["examples"] = []
        for i in range(p["n"]):
            doc = example(i + 1, nonce)
            digest = import_bytes(w, p["name"], json.dumps(doc).encode())["digest"]
            p["examples"].append(digest)
        p["version"] = got_version(w, p["name"])
    return s


def got_version(w, name):
    got = w.api.dataset(name)
    v = got.get("version") if isinstance(got, dict) else None
    if not isinstance(v, int):
        raise AssertionError(f"dataset({name}) answered {got!r}, with no version")
    return v


def weights(w, model, version):
    realise(w)
    s = state(w)
    if model != s.get("model") or version not in (s.get("weights") or {}):
        raise AssertionError(f"the scenario declared no version {version} of {model} with weights")
    return s["weights"][version]


def private_base(w, principal):
    s = state(w)
    if s.get("realised"):
        raise AssertionError("the weights of mw were imported before their labels were given")
    s["base_labels"] = {"confidentiality": {"level": "private", "principal": principal},
                        "use": [], "integrity": "trusted"}


def apply_version(w, version, data=None, digest=None):
    """mw `version`, declared by the owner: with the digest of `data`, imported, or with `digest`,
    never imported."""
    realise(w)
    s = state(w)
    if data is not None:
        digest = import_bytes(w, BASE_DATASET, data)["digest"]
    s["weights"][version] = digest
    w.apply([model_doc(w, s["model"], version, digest)])
    return digest


# --- nodes reading a model


def first_node(w, name):
    if w.job_name is None:
        w.job_name = JOB
    if w.node_name is None:
        w.node_name = name


def attempt_body():
    """Sets $r to the body GET /v1/attempt answered, on one line."""
    return f"r=$({programs.UNIT} GET /v1/attempt | {{ read -r l; read -r l; cat; }} | tr -d '\\n')"


def reports_inputs(name, gate=False):
    parts = [rs.gate(name)] if gate else []
    parts += [attempt_body(), programs.report("inputs", name, attempt='"$r"'), programs.done()]
    return "; ".join(parts)


def reads_then_done(digests):
    return "; ".join([programs.read_inputs(digests), programs.done()])


def reader(w, name, ref, script):
    first_node(w, name)
    w.program(name, script)
    w.model_inputs[name] = [ref]


def agent_reader(w, name, ref):
    first_node(w, name)
    if "tm" not in w.models:
        w.register_model("tm")
    spec = w.node if name == w.node_name else w.extra_nodes.setdefault(name, {})
    spec["model"] = "tm"
    w.model_inputs[name] = [ref]


def admit_held(w, name):
    """BS-515: the job admitted, its node held at its first report."""
    w.ensure_reporter().control("hold", {"match": rs.gate_match(name)})
    state(w)["held"] = name
    w.ensure_applied()


def run_reporting(w, name):
    """The job admitted, if it is not, its node let go if held, and its report awaited: the
    attempt as GET /v1/attempt gave it."""
    s = state(w)
    w.ensure_applied()
    if s.get("held") == name:
        w.doubles[REPORTER].control("release", {"match": rs.gate_match(name)})
        s["held"] = None
    got = w.wait_reports(f"{name} reporting its inputs",
                         lambda reports: [r for r in reports
                                          if r.get("report") == "inputs" and r.get("node") == name],
                         UNIT_WAIT)[0]
    try:
        body = json.loads(got.get("attempt") or "")
    except ValueError:
        raise AssertionError(f"GET /v1/attempt answered {got.get('attempt')!r}, not JSON") from None
    s["attempt_body"] = body
    return body


HEX = re.compile(r"\b[0-9a-f]{64}\b")


def input_digests(body):
    inputs = body.get("inputs") if isinstance(body, dict) else None
    if not isinstance(inputs, list):
        raise AssertionError(f"GET /v1/attempt answered {body!r}, with no list of inputs")
    return set(HEX.findall(json.dumps(inputs)))


def submitted_answer(w):
    return (w.answer or [{}])[-1]


# --- BS-518: 16 GiB


def require_room(path, need=BIG_FREE):
    free = shutil.disk_usage(path).free
    if free < need:
        raise AssertionError(f"the scenario cannot be set up: {path} has {free / GIB:.1f} GiB free, "
                             f"and BS-518 needs {need / GIB:.0f} GiB")


def seeded_chunks(size, seed=BIG_SEED):
    rng = random.Random(seed)
    left = size
    while left:
        n = min(CHUNK, left)
        yield rng.randbytes(n)
        left -= n


def api_connection(w, timeout=BIG_WAIT):
    w.api  # noqa: B018 - drome is there
    from drome.client import _Connection
    return _Connection(str(w.drome.socket), timeout)


def import_stream(w, name, size, seed=BIG_SEED):
    """`size` seeded random bytes imported into `name` through POST /v0/datasets/<name>/items, in
    a stream: (drome's answer, the SHA-256 of what was sent)."""
    h = hashlib.sha256()
    conn = api_connection(w)
    try:
        conn.putrequest("POST", f"/v0/datasets/{name}/items")
        conn.putheader("Content-Type", "application/octet-stream")
        conn.putheader("Content-Length", str(size))
        conn.endheaders()
        for chunk in seeded_chunks(size, seed):
            h.update(chunk)
            conn.send(chunk)
        r = conn.getresponse()
        data = r.read()
    finally:
        conn.close()
    if r.status >= 400:
        raise AssertionError(f"importing {size} bytes into {name} was refused, {r.status}: {data[:500]!r}")
    try:
        got = json.loads(data)
    except ValueError:
        raise AssertionError(f"importing into {name} answered {data[:300]!r}, not JSON") from None
    if isinstance(got, dict) and got.get("digest"):
        w.imported.setdefault(name, []).append(got["digest"])
    return got, h.hexdigest()


def read_stream(w, digest):
    """GET /v0/artifacts/<digest>, hashed as it streams: (status, SHA-256, bytes read)."""
    h = hashlib.sha256()
    n = 0
    conn = api_connection(w)
    try:
        conn.request("GET", f"/v0/artifacts/{digest}")
        r = conn.getresponse()
        if r.status >= 400:
            return r.status, None, r.read()[:500]
        while True:
            chunk = r.read(CHUNK)
            if not chunk:
                break
            h.update(chunk)
            n += len(chunk)
    finally:
        conn.close()
    return r.status, h.hexdigest(), n


def relays(name, digest, size):
    """BS-518's program: what it read of its input reported, and then its input relayed into its
    output. The report comes first: a request after the output is refused as ended (FS-55)."""
    return "; ".join([f"r=$({programs.UNIT} hash {digest} {size} | head -1)",
                      programs.report("relayed", name, result='"$r"'),
                      f"{programs.UNIT} relay {digest} {size} >/dev/null", "exit 0"])


def relayed(report):
    """{"sha256", "bytes", "get", "post"} of what `unit relay` printed."""
    return dict(kv.split("=", 1) for kv in (report.get("result") or "").split() if "=" in kv)


# --- the output, the checkpoints and the attempts of a node


def log(w, job=None):
    return Log(w.api.view(job=job or w.job_id, show="log")["records"])


def attempts(lg, node):
    return [a["attempt"] for a in lg.attempts_of(node)]


def emitted(lg, node):
    mine = set(attempts(lg, node))
    return [r["body"] for r in lg.kind("emitted") if r["body"].get("attempt") in mine]


def published(lg, node):
    return [r["body"] for r in lg.kind("publication") if r["body"].get("node") == node]


def ended(lg, node):
    mine = set(attempts(lg, node))
    return [r["body"] for r in lg.kind("attempt-ended") if r["body"].get("attempt") in mine]


def output_digest(w, node, job=None):
    lg = log(w, job)
    got = published(lg, node) or []
    if got:
        return got[-1].get("artifact")
    got = emitted(lg, node)
    if got:
        return got[-1].get("output")
    raise AssertionError(f"{node} handed over no output: its attempts ended "
                         f"{[(e.get('outcome'), e.get('class'), e.get('reason')) for e in ended(lg, node)]}; "
                         f"its reasons: {' '.join(reason_texts(w, lg, node))[-1500:]}")


def reason_texts(w, lg, node):
    """Every reason the attempts of `node` ended with: their attempt-ended records', and the
    arguments of each call to drome's own end tool, fail or end."""
    # Each record's written text merged in: drome keeps an ending's reason apart, as `text` (OQ-22).
    # Before fixes-12 v6 these scenarios passed on academia's own drome_fail; a probe that stops the
    # attempt before academia runs names the kind in drome's reason alone.
    mine = set(attempts(lg, node))
    texts = [json.dumps(dict(r["body"], **written(w.api, r)), sort_keys=True)
             for r in lg.kind("attempt-ended") if r["body"].get("attempt") in mine]
    for tool in ("drome_fail", "drome_end"):
        for r in lg.intents(node=node, target=tool):
            try:
                texts.append(json.dumps(w.intent_args(r)))
            except AssertionError:
                pass
    return texts


# --- training nodes


def ensure_bytes_check(w):
    if CHECK_BYTES not in w.check_versions:
        w.checks[CHECK_BYTES] = CHECK_BYTES_SCRIPT
        w.apply([w.check_manifest(CHECK_BYTES)])


def node_script(w, name, args):
    called = (state(w).get("called") or {}).get(name)
    if not called:
        raise AssertionError(f"{name} is no node that calls one of academia's Tools")
    from support import academia_tools as at
    return at.call_script(name, called[0], called[1], args)


def set_args(w, name, args):
    s = state(w)
    s["train"][name] = list(args)
    w.node_spec(name)["program"]["script"] = node_script(w, name, args)


def args_of(w, name):
    got = (state(w).get("train") or {}).get(name)
    if got is None:
        raise AssertionError(f"{name} is not a node running academia train")
    return got


def on_cpu(w, name):
    args = args_of(w, name)
    if "--device" not in args:
        set_args(w, name, args + ["--device", "cpu"])
    from support import academia_tools as at
    if at.gpus_declared(w, at.called(w, name)[1]):
        raise AssertionError(f"{name} declares a GPU, and runs on the CPU only when it declares none")


def with_rank(args, rank):
    return with_option(args, "--rank", rank)


def with_option(args, flag, value):
    out = list(args)
    if flag in out:
        out[out.index(flag) + 1] = str(value)
    else:
        out += [flag, str(value)]
    return out


def wait_end(w, name, timeout=TRAIN_WAIT, n=1):
    """Until the nth attempt of `name` has ended, and, if it handed over an output, that output is
    published or the node has otherwise settled."""
    def done():
        lg = log(w)
        ends = ended(lg, name)
        if len(ends) < n:
            return None
        if ends[n - 1].get("outcome") == "success" and not published(lg, name):
            if rs.node_info(w, name).get("state") not in ("success", "failed", "blocked"):
                return None
        return ends
    try:
        return w.wait_for(f"attempt {n} of {name} ended", done, timeout)
    except AssertionError:
        lg = log(w)
        raise AssertionError(f"attempt {n} of {name} did not end within {timeout:.0f} s; its "
                             f"attempts ended {[(e.get('outcome'), e.get('class')) for e in ended(lg, name)]}") \
            from None


SETTLED = ("failed", "blocked", "cancelled")


def wait_published(w, name, job=None, timeout=TRAIN_WAIT):
    """Until `name` of `job` (the scenario's own if None) has published its output: its publication
    records. Fails, naming how its attempts ended, if it does not within `timeout`, or as soon as
    the node has settled failed or blocked without one."""
    def done():
        lg = log(w, job)
        got = published(lg, name)
        if got:
            return got
        if ended(lg, name) and rs.node_info(w, name, job).get("state") in SETTLED:
            return "settled"
        return None
    try:
        got = w.wait_for(f"the output of {name} published", done, timeout)
    except AssertionError:
        got = None
    if isinstance(got, list):
        return got
    lg = log(w, job)
    within = "" if got else f" within {timeout:.0f} s"
    how = [(e.get("outcome"), e.get("class"), e.get("reason")) for e in ended(lg, name)]
    raise AssertionError(f"{name} published no output{within}: its attempts ended {how}; its "
                         f"reasons: {' '.join(reason_texts(w, lg, name))[-1200:]}")


def wait_output(w, name, timeout=TRAIN_WAIT):
    return wait_published(w, name, None, timeout)


def run_cpu(w, name):
    """BS-521: the job admitted, its node declaring no GPU, and its node's first attempt awaited."""
    gpus = ((w.node_spec(name).get("resources") or {}).get("gpus"))
    if gpus:
        raise AssertionError(f"{name} declares {gpus} GPU, and runs on the CPU only when it declares none")
    w.ensure_applied()
    wait_end(w, name)


# --- BS-521: the item that is not a training example


def also_holds(w, dataset, alias):
    """An item of `dataset`, the area's examples, that is not a training example: a JSON object of
    the scenario's own with no messages. Its digest, kept under `alias`."""
    realise(w)
    s = state(w)
    p = s.get("pairs") or {}
    if dataset != p.get("name"):
        raise AssertionError(f"the area's examples are in {p.get('name')}, not {dataset}")
    doc = {"note": f"not a training example ({programs.nonce()})"}
    got = import_bytes(w, dataset, json.dumps(doc).encode())
    p["version"] = got.get("version") if isinstance(got.get("version"), int) else got_version(w, dataset)
    s.setdefault("items", {})[alias] = got["digest"]
    return got["digest"]


def item(w, alias):
    got = (state(w).get("items") or {}).get(alias)
    if not got:
        raise AssertionError(f"the scenario imported no item {alias}")
    return got


def complainer(w, name, dataset, alias, reason):
    """`name`, a program node of j1 reading `dataset`, whose program complains of the item `alias`
    with `reason` through drome's drome_complain, and exits 0."""
    digest = item(w, alias)
    first_node(w, name)
    body = json.dumps({"tool": "drome_complain", "arguments": {"input": digest, "reason": reason}})
    w.program(name, f"{programs.UNIT} POST /v1/tool/call {programs.q(body)} | head -1; exit 0")
    w.dataset_inputs[name] = [dataset]


def complaints(w, lg, node):
    """The arguments of every drome_complain of `node`'s attempts."""
    out = []
    for r in lg.intents(node=node, target="drome_complain"):
        args = w.intent_args(r)
        out.append(args.get("arguments", args) if isinstance(args, dict) and "arguments" in args
                   else args)
    return out


def question_problems(q, digest, dataset, version, reason):
    names = q.get("names") or {}
    problems = []
    if names.get("input") != digest:
        problems.append(f"it names the input {names.get('input')!r}, not {digest}")
    if str(names.get("dataset") or "").rsplit("/", 1)[-1].split("@")[0] != dataset:
        problems.append(f"it names the Dataset {names.get('dataset')!r}, not {dataset}")
    if names.get("version") != version and str(names.get("version")) != str(version):
        problems.append(f"it names the version {names.get('version')!r}, not {version}")
    if reason not in str(names.get("reason") or ""):
        problems.append(f"its reason is {names.get('reason')!r}, not holding {reason!r}")
    if q.get("addressedTo") != "person":
        problems.append(f"it is addressed to {q.get('addressedTo')!r}, not a person")
    return problems
