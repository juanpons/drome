# SPDX-License-Identifier: Apache-2.0
"""The Arc check of area 7.4 (ARCHITECTURE.md, "drome's API, from area 7.4", "The device"): whether
Meteor Lake's iGPU trains under PyTorch's XPU backend inside a drome unit given only
/dev/dri/renderD128. The test session answers it on homelab before any build, with this probe,
since academia does not exist yet. Approved by the owner, 2026-11-02, with the registry pulls it
needs, on homelab only.

    python test/doubles/arc_probe.py build --prefix ~/arc/prefix  # the image, from the parts below
    python test/doubles/arc_probe.py run                         # one node, 1 GPU of kind arc

**The image** is `python:3.13-slim`, already in containerd's namespace `drome` on homelab, with
three layers added, assembled here as images.py assembles its own, never with a registry push:

- `/usr/local`: PyTorch's XPU build, Transformers and PEFT, installed by pip with `--prefix`
  from inside that same image (so the wheels match its Python), from PyTorch's XPU index and
  PyPI. Not `--target`, which drops what Intel's runtime wheels install beside the prefix's
  `lib`, such as libsycl.so.9, where torch's own RPATH looks for it;
- Intel's GPU user space as homelab has it, copied from its packages (Level Zero's loader, the
  compute runtime and the graphics compiler it needs), since the unit is given only the device;
- `/opt/probe`: arc_train.py and tiny-llama's files.

**The run** starts drome as the suite does (support/world.py), as the host h1 with homelab's GPU
declared as 1 GPU of the kind `arc` at /dev/dri/renderD128, and runs one program node declaring
that GPU, which runs arc_train.py. What the node hands over is printed: the device it trained on
is the answer.
"""
import argparse
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEST = HERE.parent
sys.path.insert(0, str(TEST))

BASE = "docker.io/library/python:3.13-slim"
NAME = "drome.local/arc-probe"
NAMESPACE = "drome"
PACKAGES = ["libze1", "libze-intel-gpu1", "libigc2", "libigdfcl2", "libigdgmm12"]
DEVICE = "/dev/dri/renderD128"
KIND = "arc"
WAIT = 1800.0


def ctr(*args, timeout=3600):
    r = subprocess.run(["ctr", "-n", NAMESPACE, *args], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise SystemExit(f"ctr {' '.join(args[:2])} failed: {(r.stderr or r.stdout).strip()[-1000:]}")
    return r.stdout


class Hashing:
    """A file written through, hashed as it goes."""

    def __init__(self, path):
        self.f, self.h, self.n = open(path, "wb"), hashlib.sha256(), 0

    def write(self, b):
        self.h.update(b)
        self.n += len(b)
        return self.f.write(b)

    def tell(self):
        return self.n

    def close(self):
        self.f.close()


def reset(info):
    info.uid = info.gid = 0
    info.uname = info.gname = "root"
    info.mtime = 0
    return info


def write_layer(path, adds):
    """An uncompressed tar layer at `path` from (source, name in the image) pairs: its descriptor."""
    out = Hashing(path)
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as t:
        done = set()
        for src, name in adds:
            parts = Path(name).parent.parts
            for i in range(1, len(parts) + 1):
                d = "/".join(parts[:i]).lstrip("/")
                if d and d not in done:
                    done.add(d)
                    info = tarfile.TarInfo(d)
                    info.type, info.mode = tarfile.DIRTYPE, 0o755
                    t.addfile(reset(info))
            t.add(str(src), arcname=name.lstrip("/"), recursive=True, filter=reset)
    out.close()
    digest = "sha256:" + out.h.hexdigest()
    return {"mediaType": "application/vnd.oci.image.layer.v1.tar", "digest": digest, "size": out.n}


def package_files():
    """(path, path) of every file and link Intel's GPU packages put under /usr/lib."""
    out = []
    for pkg in PACKAGES:
        listing = subprocess.run(["dpkg", "-L", pkg], capture_output=True, text=True)
        if listing.returncode != 0:
            raise SystemExit(f"homelab has no package {pkg}: {listing.stderr.strip()}")
        for line in listing.stdout.splitlines():
            p = Path(line)
            if line.startswith("/usr/lib") and (p.is_symlink() or p.is_file()):
                out.append((p, line))
    return out


def blob_of(t, digest):
    return t.extractfile(f"blobs/sha256/{digest.split(':', 1)[1]}").read()


def base_digest():
    for line in ctr("images", "ls").splitlines()[1:]:
        cols = line.split()
        if cols and cols[0] == BASE:
            return next(c for c in cols if c.startswith("sha256:"))
    raise SystemExit(f"{BASE} is not in containerd's namespace {NAMESPACE}")


def install(prefix):
    """PyTorch's XPU build, Transformers and PEFT, installed by pip under `prefix` from inside the
    base image, on the host's network."""
    from doubles import rootfs
    prefix = Path(prefix).expanduser()
    prefix.mkdir(parents=True, exist_ok=True)
    code, out = rootfs.run(BASE, base_digest(), [
        "pip", "install", "--no-cache-dir", "--prefix", "/work/prefix",
        "--index-url", "https://download.pytorch.org/whl/xpu",
        "--extra-index-url", "https://pypi.org/simple",
        "torch", "transformers", "peft", "safetensors"],
        [(str(prefix), "/work/prefix", False)], timeout=3600, net=True)
    print(out[-3000:])
    if code != 0:
        raise SystemExit(f"pip exited {code}")


SITE = "lib/python3.13/site-packages"


def build(prefix):
    prefix = Path(prefix).expanduser()
    if not (prefix / SITE / "torch").is_dir():
        install(prefix)
    work = Path(tempfile.mkdtemp(prefix="arc-image-", dir=Path.home()))
    try:
        base_tar = work / "base.tar"
        ctr("images", "export", "--platform", "linux/amd64", str(base_tar), BASE)
        with tarfile.open(base_tar) as t:
            index = json.loads(t.extractfile("index.json").read())
            desc = index["manifests"][0]
            doc = json.loads(blob_of(t, desc["digest"]))
            if "manifests" in doc:  # an index of platforms
                desc = next(m for m in doc["manifests"]
                            if (m.get("platform") or {}).get("architecture") == "amd64")
                doc = json.loads(blob_of(t, desc["digest"]))
            manifest = doc
            config = json.loads(blob_of(t, manifest["config"]["digest"]))
            base_blobs = {l["digest"]: blob_of(t, l["digest"]) for l in manifest["layers"]}
        probe = work / "probe"
        (probe / "tiny-llama").mkdir(parents=True)
        shutil.copyfile(HERE / "arc_train.py", probe / "train.py")
        for p in (TEST / "fixtures" / "tiny-llama").iterdir():
            shutil.copyfile(p, probe / "tiny-llama" / p.name)
        layers = [write_layer(work / "l-site", [(prefix, "/usr/local")]),
                  write_layer(work / "l-gpu", package_files()),
                  write_layer(work / "l-probe", [(probe, "/opt/probe")])]
        files = {"l-site": layers[0], "l-gpu": layers[1], "l-probe": layers[2]}
        config["rootfs"]["diff_ids"] += [l["digest"] for l in layers]
        config.setdefault("history", [])
        config["history"] += [{"created_by": f"arc_probe.py: {n}"} for n in files]
        config["config"]["Cmd"] = ["python3", "/opt/probe/train.py"]
        cfg = json.dumps(config, sort_keys=True).encode()
        cfg_desc = {"mediaType": "application/vnd.oci.image.config.v1+json",
                    "digest": "sha256:" + hashlib.sha256(cfg).hexdigest(), "size": len(cfg)}
        man = {"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
               "config": cfg_desc, "layers": list(manifest["layers"]) + layers}
        mb = json.dumps(man, sort_keys=True).encode()
        mdigest = "sha256:" + hashlib.sha256(mb).hexdigest()
        tag = mdigest.split(":")[1][:12]
        name = f"{NAME}:{tag}"
        index = {"schemaVersion": 2, "manifests": [{
            "mediaType": "application/vnd.oci.image.manifest.v1+json", "digest": mdigest,
            "size": len(mb), "platform": {"architecture": "amd64", "os": "linux"},
            "annotations": {"io.containerd.image.name": name}}]}
        archive = work / "image.tar"
        with tarfile.open(archive, "w") as t:
            def put(fname, data):
                info = tarfile.TarInfo(fname)
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
            put("oci-layout", b'{"imageLayoutVersion":"1.0.0"}')
            put("index.json", json.dumps(index).encode())
            put(f"blobs/sha256/{mdigest.split(':')[1]}", mb)
            put(f"blobs/sha256/{cfg_desc['digest'].split(':')[1]}", cfg)
            for digest, data in base_blobs.items():
                put(f"blobs/sha256/{digest.split(':')[1]}", data)
            for fname, desc in files.items():
                t.add(str(work / fname), arcname=f"blobs/sha256/{desc['digest'].split(':')[1]}")
        ctr("images", "import", str(archive))
        print(f"imported {name} ({sum(l['size'] for l in layers) / 2**30:.1f} GiB added)")
        (Path.home() / "arc" / "image.txt").write_text(name + "\n")
        return name
    finally:
        shutil.rmtree(work, ignore_errors=True)


def run(image):
    from support.records import Log
    from support.world import World
    image = image or (Path.home() / "arc" / "image.txt").read_text().strip()
    w = World(tempfile.mkdtemp(prefix="arc-probe-"))
    w.hold_contract = False
    w.start()
    if w.start_error:
        raise SystemExit(f"drome did not start: {w.start_error}")
    try:
        inventory = w.tmp / "host-resources.json"
        inventory.write_text(json.dumps({"gpus": [{"kind": KIND, "devices": [DEVICE]}]}))
        w.serve_with(["--host-name", "h1", "--host-resources", str(inventory)])
        print("hosts:", json.dumps(w.api.hosts()))
        w.job_name, w.node_name = "j1", "arc"
        spec = w.program("arc", "exec python3 /opt/probe/train.py", image)
        spec["resources"] = {"gpus": 1, "gpuKind": KIND, "cpus": 4, "memoryMiB": 16384,
                             "maxRunSeconds": int(WAIT), "maxWaitSeconds": 60}
        w.ensure_applied()
        print("admitted", w.job_id)
        deadline = time.time() + WAIT
        lg = None
        # An output is read through the API once it is published, after its checks; a failed
        # attempt publishes nothing.
        while time.time() < deadline:
            lg = Log(w.api.view(job=w.job_id, show="log")["records"])
            failed = [r for r in lg.kind("attempt-ended") if r["body"].get("outcome") != "success"]
            if lg.kind("publication") or failed:
                break
            time.sleep(5)
        for r in lg.kind("attempt-started"):
            print("attempt-started:", json.dumps(r["body"])[:600])
        for r in lg.kind("attempt-ended") + lg.kind("unit") + lg.kind("publication"):
            print(r["kind"] + ":", json.dumps(r["body"])[:800])
        got = lg.kind("publication")
        if not got:
            print("no output published; drome's log:", (w.tmp / "drome.log").read_text()[-4000:])
            return 1
        out = json.loads(bytes(w.api.artifact(got[-1]["body"]["artifact"])))
        print("OUTPUT", json.dumps(out, indent=2))
        print("DEVICE", out.get("device"))
        return 0 if out.get("device") == "xpu:0" and not out.get("error") else 1
    finally:
        w.teardown()


def direct(image):
    """arc_train.py run in the probe image outside drome, given the device: whether PyTorch's XPU
    backend trains on the Arc at all, apart from what a unit gives it."""
    from doubles import rootfs
    image = image or (Path.home() / "arc" / "image.txt").read_text().strip()
    digest = None
    for line in ctr("images", "ls").splitlines()[1:]:
        cols = line.split()
        if cols and cols[0] == image:
            digest = next(c for c in cols if c.startswith("sha256:"))
    code, out = rootfs.run(image, digest, ["python3", "/opt/probe/train.py"], devices=[DEVICE],
                           timeout=int(WAIT))
    print(out[-6000:])
    return code


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    b = sub.add_parser("build")
    b.add_argument("--prefix", required=True)
    r = sub.add_parser("run")
    r.add_argument("--image")
    d = sub.add_parser("direct")
    d.add_argument("--image")
    args = ap.parse_args()
    if args.what == "build":
        build(args.prefix)
        return 0
    if args.what == "direct":
        return direct(args.image)
    return run(args.image)


if __name__ == "__main__":
    sys.exit(main())
