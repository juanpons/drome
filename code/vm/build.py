# SPDX-License-Identifier: Apache-2.0
"""Builds drome's VM image, drome-vm:<drome's version>, from code/vm/Containerfile with no image builder,
and imports it into containerd's namespace `drome` (ARCHITECTURE.md, "drome's API, from area 1.15",
"The image").

    python3 code/vm/build.py [--archive out.tar] [--no-import]

Run from the repository's root, which is the build context, by a user in the group `containerd`; it
needs no root, and nothing but Python's standard library, `ctr` and the host's `zstd`. It
understands FROM, ARG, ENV, WORKDIR and RUN up to the last RUN, and COPY and ENV after it:

- **The base** is pulled by containerd, exported, and its layers unpacked into a folder of the
  user's own, whiteouts applied.
- **Each RUN** runs in that folder with `ctr run --rootfs`, on the host's network with its
  resolv.conf, as the image's root; what it wrote is handed back to the user before it ends, so
  the next step and the cache can read and remove it.
- **Everything up to the last RUN is one layer**, written from the folder with every file owned by
  root, and kept in the cache under the hash of those instructions, so a build that changes none
  of them reuses it. **Each COPY after the last RUN** is a layer of its own.
- **Every layer is stored compressed with zstd** at level 3, its descriptor's media type
  `application/vnd.oci.image.layer.v1.tar+zstd`, its digest and size the compressed blob's, and
  the config's `rootfs.diff_ids` the digests of the tars before compression.
- **The image** is an OCI archive of those layers, its config the base's with the ENV and WORKDIR
  given, imported with `ctr images import`; `--archive` keeps the archive, for importing the same
  image on another host.

drome's version is the workspace's, code/Cargo.toml's `[workspace.package] version`, which drome
asks for as `drome-vm:<version>`.
"""
import argparse
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMESPACE = "drome"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "drome-vm-build"
LAYER = "application/vnd.oci.image.layer.v1.tar"
ZSTD = LAYER + "+zstd"
ZSTD_LEVEL = 3
MANIFEST = "application/vnd.oci.image.manifest.v1+json"
CONFIG = "application/vnd.oci.image.config.v1+json"
RUN_TIMEOUT = 3 * 3600
DPKG_STATUS = "var/lib/dpkg/status"


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def ctr(*args, timeout=3600, check=True, capture=True):
    r = subprocess.run(["ctr", "-n", NAMESPACE, *args], capture_output=capture, text=True, timeout=timeout)
    if check and r.returncode != 0:
        raise SystemExit(f"ctr {' '.join(args[:3])} failed: {((r.stderr or '') + (r.stdout or '')).strip()[-2000:]}")
    return r


def version():
    text = (HERE.parent / "Cargo.toml").read_text(encoding="utf-8")
    m = re.search(r'^\[workspace\.package\][^\[]*?^version\s*=\s*"([^"]+)"', text, re.M | re.S)
    if not m:
        raise SystemExit("code/Cargo.toml names no [workspace.package] version")
    return m.group(1)


# --- the Containerfile


def instructions(text):
    """[(KEYWORD, argument)] of a Containerfile: comments dropped, continued lines joined."""
    out, line = [], ""
    for raw in text.splitlines():
        s = raw.strip()
        if not line and (not s or s.startswith("#")):
            continue
        if s.startswith("#"):
            continue
        if s.endswith("\\"):
            line += s[:-1] + " "
            continue
        line += s
        word, _, rest = line.partition(" ")
        out.append((word.upper(), rest.strip()))
        line = ""
    if line:
        raise SystemExit(f"the Containerfile ends inside a continued line: {line[:80]}")
    return out


def substitute(text, args):
    return re.sub(r"\$\{(\w+)\}", lambda m: args.get(m.group(1), m.group(0)), text)


# --- layers


def remove(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        for p in [path, *path.rglob("*")]:
            if p.is_dir() and not p.is_symlink():
                p.chmod(0o755)
        shutil.rmtree(path)


def apply_layer(fileobj, root):
    """One layer unpacked onto `root`: whiteouts remove, device nodes are skipped, and every file
    is the user's, writable, so a later layer or step can replace it."""
    fresh = set()
    with tarfile.open(fileobj=fileobj, mode="r|*") as t:
        for m in t:
            name = m.name.lstrip("./").rstrip("/")
            if not name:
                continue
            path = root / name
            base_name = path.name
            if base_name == ".wh..wh..opq":
                for p in path.parent.iterdir():
                    if p not in fresh:
                        remove(p)
                continue
            if base_name.startswith(".wh."):
                remove(path.parent / base_name[4:])
                continue
            if m.ischr() or m.isblk() or m.isfifo():
                continue
            if path.exists() or path.is_symlink():
                if not (m.isdir() and path.is_dir() and not path.is_symlink()):
                    remove(path)
            m.uid, m.gid = os.getuid(), os.getgid()
            m.mode = (m.mode | 0o200) & 0o7777
            if m.islnk():
                m.linkname = m.linkname.lstrip("./")
            t.extract(m, root, set_attrs=True, filter="fully_trusted")
            fresh.add(path)


class Hashing:
    """A file written through, its SHA-256 and size kept as it goes."""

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


def as_root(info):
    info.uid = info.gid = 0
    info.uname = info.gname = "root"
    return info


def folder_layer(root, out):
    """The whole folder `root` as one layer at `out`, every entry root's: its descriptor."""
    sink = Hashing(out)
    with tarfile.open(fileobj=sink, mode="w", format=tarfile.PAX_FORMAT) as t:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames.sort()
            rel = os.path.relpath(dirpath, root)
            for name in sorted(dirnames) + sorted(filenames):
                path = os.path.join(dirpath, name)
                arc = name if rel == "." else f"{rel}/{name}"
                if rel == "tmp" or arc.startswith("tmp/"):
                    continue
                info = t.gettarinfo(path, arcname=arc)
                if info is None or info.ischr() or info.isblk() or info.isfifo():
                    continue
                as_root(info)
                if info.isreg():
                    with open(path, "rb") as f:
                        t.addfile(info, f)
                else:
                    t.addfile(info)
    sink.close()
    return {"mediaType": LAYER, "digest": "sha256:" + sink.h.hexdigest(), "size": sink.n}


def compressed(tar):
    """The layer tar at `tar` compressed with zstd beside it, and the tar removed: (its descriptor,
    the compressed blob's path, the tar's digest, its diff id)."""
    tar = Path(tar)
    h = hashlib.sha256()
    with open(tar, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    out = tar.with_name(tar.name + ".zst")
    r = subprocess.run(["zstd", f"-{ZSTD_LEVEL}", "-T0", "-q", "-f", "-o", str(out), str(tar)], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"zstd of {tar.name} failed: {(r.stderr or r.stdout).strip()[-1000:]}")
    sink = hashlib.sha256()
    with open(out, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            sink.update(chunk)
    tar.unlink()
    return {"mediaType": ZSTD, "digest": "sha256:" + sink.hexdigest(), "size": out.stat().st_size}, out, "sha256:" + h.hexdigest()


def files_of(context, src):
    """(path, relative name) of every file and folder of `src`, a path in the build context."""
    p = (context / src).resolve()
    if not p.exists():
        raise SystemExit(f"COPY {src}: no such file in the build context {context}")
    if p.is_file():
        return [(p, None)]
    out = []
    for q in sorted(p.rglob("*")):
        if "__pycache__" in q.parts:
            continue
        out.append((q, q.relative_to(p).as_posix()))
    return out


def copy_layer(context, src, dst, out):
    """A COPY as a layer at `out`, root's, with the folders above `dst`: its descriptor."""
    sink = Hashing(out)
    dst = dst.rstrip("/")
    with tarfile.open(fileobj=sink, mode="w", format=tarfile.PAX_FORMAT) as t:
        parents = Path(dst.lstrip("/")).parents
        for parent in reversed([p for p in parents if str(p) != "."]):
            info = as_root(tarfile.TarInfo(parent.as_posix()))
            info.type, info.mode = tarfile.DIRTYPE, 0o755
            t.addfile(info)
        for path, rel in files_of(context, src):
            arc = dst.lstrip("/") + ("" if rel is None else "/" + rel)
            info = as_root(t.gettarinfo(str(path), arcname=arc))
            if info.isdir():
                info.mode = 0o755
                t.addfile(info)
            elif info.isreg():
                info.mode = 0o755 if os.access(path, os.X_OK) else 0o644
                with open(path, "rb") as f:
                    t.addfile(info, f)
    sink.close()
    return {"mediaType": LAYER, "digest": "sha256:" + sink.h.hexdigest(), "size": sink.n}


# --- the base, and the steps that run in it


def manifest_of(t):
    def blob(digest):
        return t.extractfile(f"blobs/sha256/{digest.split(':', 1)[1]}")
    index = json.load(t.extractfile("index.json"))
    doc = json.load(blob(index["manifests"][0]["digest"]))
    if "manifests" in doc:
        entry = next(m for m in doc["manifests"] if (m.get("platform") or {}).get("architecture") == "amd64")
        doc = json.load(blob(entry["digest"]))
    return doc, json.load(blob(doc["config"]["digest"])), blob


def base(ref, root, work):
    """The base image `ref` pulled if containerd lacks it, unpacked into `root`: its config."""
    listed = ctr("images", "ls", "-q").stdout.split()
    if ref not in listed:
        say(f"pulling {ref}")
        ctr("images", "pull", "--platform", "linux/amd64", ref, timeout=3600)
    archive = work / "base.tar"
    ctr("images", "export", "--platform", "linux/amd64", str(archive), ref)
    root.mkdir(parents=True)
    with tarfile.open(archive) as t:
        manifest, config, blob = manifest_of(t)
        for layer in manifest["layers"]:
            apply_layer(blob(layer["digest"]), root)
    archive.unlink()
    return config


def run_step(root, command, env, cwd, n):
    """A RUN in the folder `root`, as the image's root, on the host's network."""
    cid = f"drome-vm-build-{os.getpid()}-{n}"
    tmp = Path(tempfile.mkdtemp(prefix="drome-vm-run-"))
    tmp.chmod(0o1777)
    fifo = Path(str(tmp) + "-fifo")
    fifo.mkdir(mode=0o700)
    owner = f"{os.getuid()}:{os.getgid()}"
    # What the step wrote is handed back to the user, and its folders left writable by them.
    give_back = (f"find / -xdev -path /etc/resolv.conf -prune -o \\( ! -user {os.getuid()} -o ! -group {os.getgid()} \\) "
                 f"-exec chown -h {owner} {{}} + ; find / -xdev -path /etc/resolv.conf -prune -o -type d ! -perm -u+w "
                 f"-exec chmod u+w {{}} +")
    script = f"set -e\ncd {shlex.quote(cwd)}\n{command}\n"
    wrapped = f"( {script} ); s=$?; {give_back}; exit $s"
    args = ["run", "--rm", "--rootfs", "--net-host", "--cwd", "/", "--fifo-dir", str(fifo)]
    for e in env:
        args += ["--env", e]
    resolv = root / "etc" / "resolv.conf"
    if resolv.is_symlink():
        resolv.unlink()
    if not resolv.exists():
        resolv.touch()
    for src, dst, mode in ((str(tmp), "/tmp", "rw"), ("/etc/resolv.conf", "/etc/resolv.conf", "ro")):
        args += ["--mount", f"type=bind,src={src},dst={dst},options=rbind:{mode}"]
    say(f"RUN {command[:150]}")
    try:
        r = ctr(*args, str(root), cid, "/bin/sh", "-c", wrapped, timeout=RUN_TIMEOUT, check=False, capture=False)
    finally:
        subprocess.run(["rm", "-rf", str(tmp), str(fifo)], capture_output=True)
    if r.returncode != 0:
        raise SystemExit(f"RUN exited {r.returncode}: {command[:300]}")


def installed(status):
    """{package: version} of every package dpkg's `status` text lists as installed."""
    found = {}
    for block in status.split("\n\n"):
        fields = dict(l.split(": ", 1) for l in block.splitlines() if ": " in l and not l.startswith(" "))
        if fields.get("Status", "").endswith(" installed") and "Package" in fields:
            found[fields["Package"]] = fields.get("Version", "?")
    return found


def contents(root):
    """What the kept layer installed, one line each, sorted: every Debian package and its version."""
    status = root / DPKG_STATUS
    lines = [f"deb {p} {v}" for p, v in installed(status.read_text(encoding="utf-8", errors="replace")).items()] \
        if status.is_file() else []
    return "\n".join(sorted(lines)) + "\n"


# --- the image


def oci_archive(out, name, config, layers, files):
    """The OCI archive at `out` of `config` and `layers`, each blob from `files[digest]`."""
    cfg = json.dumps(config, sort_keys=True).encode()
    cfg_desc = {"mediaType": CONFIG, "digest": "sha256:" + hashlib.sha256(cfg).hexdigest(), "size": len(cfg)}
    man = json.dumps({"schemaVersion": 2, "mediaType": MANIFEST, "config": cfg_desc, "layers": layers},
                     sort_keys=True).encode()
    mdigest = "sha256:" + hashlib.sha256(man).hexdigest()
    index = {"schemaVersion": 2, "manifests": [{
        "mediaType": MANIFEST, "digest": mdigest, "size": len(man),
        "platform": {"architecture": "amd64", "os": "linux"},
        "annotations": {"io.containerd.image.name": name, "org.opencontainers.image.ref.name": name}}]}
    with tarfile.open(out, "w") as t:
        def put(fname, data):
            info = tarfile.TarInfo(fname)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
        put("oci-layout", b'{"imageLayoutVersion":"1.0.0"}')
        put("index.json", json.dumps(index).encode())
        put(f"blobs/sha256/{mdigest.split(':')[1]}", man)
        put(f"blobs/sha256/{cfg_desc['digest'].split(':')[1]}", cfg)
        for layer in layers:
            t.add(str(files[layer["digest"]]), arcname=f"blobs/sha256/{layer['digest'].split(':')[1]}")
    return mdigest


def build(context, archive=None, do_import=True):
    steps = instructions((HERE / "Containerfile").read_text(encoding="utf-8"))
    if not steps or steps[0][0] != "FROM":
        raise SystemExit("the Containerfile does not begin with FROM")
    last_run = max(i for i, (k, _) in enumerate(steps) if k == "RUN")
    args, env, cwd = {}, [], "/"
    key = hashlib.sha256()
    for k, v in steps[:last_run + 1]:
        key.update(f"{k} {v}\n".encode())
    key = key.hexdigest()[:24]
    CACHE.mkdir(parents=True, exist_ok=True)
    kept = CACHE / key
    done = kept / "layer.json"
    if done.is_file():
        say(f"reusing the kept layer {key}")
    else:
        if kept.exists():
            remove(kept)
        kept.mkdir(parents=True)
        root = kept / "rootfs"
        work = Path(tempfile.mkdtemp(prefix="drome-vm-build-", dir=CACHE))
        try:
            config = None
            for n, (k, v) in enumerate(steps[:last_run + 1]):
                v = substitute(v, args)
                if k == "FROM":
                    config = base(v, root, work)
                    env = list((config.get("config") or {}).get("Env") or [])
                elif k == "ARG":
                    name, _, default = v.partition("=")
                    args[name] = default
                elif k == "ENV":
                    name, _, value = v.partition("=")
                    env = [e for e in env if not e.startswith(name + "=")] + [f"{name}={value}"]
                elif k == "WORKDIR":
                    cwd = v
                    (root / v.lstrip("/")).mkdir(parents=True, exist_ok=True)
                elif k == "RUN":
                    run_step(root, v, env, cwd, n)
                else:
                    raise SystemExit(f"build.py does not understand {k} before the last RUN")
            say("writing the kept layer")
            folder_layer(root, kept / "layer.tar")
            (kept / "contents.txt").write_text(contents(root), encoding="utf-8")
        finally:
            shutil.rmtree(work, ignore_errors=True)
        remove(root)
        desc, _, diff_id = compressed(kept / "layer.tar")
        done.write_text(json.dumps({"config": config, "env": env, "cwd": cwd, "layer": desc, "diffId": diff_id}))
    saved = json.loads(done.read_text())
    config, env, cwd = saved["config"], saved["env"], saved["cwd"]
    layers, diff_ids = [saved["layer"]], [saved["diffId"]]
    files = {saved["layer"]["digest"]: kept / "layer.tar.zst"}
    work = Path(tempfile.mkdtemp(prefix="drome-vm-image-", dir=CACHE))
    try:
        for n, (k, v) in enumerate(steps[last_run + 1:]):
            if k == "COPY":
                src, dst = v.split()
                copy_layer(context, src, dst, work / f"copy-{n}.tar")
                desc, out, diff_id = compressed(work / f"copy-{n}.tar")
                layers.append(desc)
                diff_ids.append(diff_id)
                files[desc["digest"]] = out
            elif k == "ENV":
                name, _, value = v.partition("=")
                env = [e for e in env if not e.startswith(name + "=")] + [f"{name}={value}"]
            else:
                raise SystemExit(f"{k} after the last RUN is not understood by build.py")
        name = f"drome-vm:{version()}"
        config = dict(config)
        inner = dict(config.get("config") or {})
        inner.update({"Env": env, "WorkingDir": cwd})
        inner.pop("Cmd", None)
        inner.pop("Entrypoint", None)
        config["config"] = inner
        config["rootfs"] = {"type": "layers", "diff_ids": diff_ids}
        config["history"] = [{"created_by": f"drome-vm build.py: {k} {v}"[:200]} for k, v in steps]
        config["architecture"], config["os"] = "amd64", "linux"
        out = Path(archive) if archive else work / "image.tar"
        say(f"writing {out}")
        digest = oci_archive(out, name, config, layers, files)
        if do_import:
            say(f"importing {name}")
            ctr("images", "import", "--no-unpack", str(out), timeout=3600)
        say(f"{name} is {digest}, {sum(l['size'] for l in layers) / 2**20:.0f} MiB")
        return name, digest
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--context", default=".", help="the build context: the repository's root")
    p.add_argument("--archive", help="keep the image's OCI archive here, to import it elsewhere")
    p.add_argument("--no-import", action="store_true", help="make the archive and import nothing")
    a = p.parse_args()
    context = Path(a.context).resolve()
    if not (context / "code" / "vm" / "Containerfile").is_file():
        raise SystemExit(f"{context} is not the repository's root")
    build(context, a.archive, not a.no_import)


if __name__ == "__main__":
    sys.exit(main())
