# SPDX-License-Identifier: Apache-2.0
"""An image of containerd's namespace `drome`, run by the tests' own user outside drome (area 7.4:
academia's `pack`, llama.cpp, and the Arc probe).

`ctr run <image>` mounts the image's snapshot on the client side to read its users and groups,
which needs root, and the tests' users have none. So the image is exported (`ctr images export`,
which the API serves), its layers unpacked in order into a folder of the tests' own, whiteouts
applied, and run with `ctr run --rootfs`, which containerd mounts itself. The folder is kept in the
test cache under the image's digest and never written by a run: /tmp is a fresh folder bound in.

A run is as the image's root, which is the host's root, as a drome unit's is: what it writes under
a writable bind is handed back to the tests' own user before it ends.

An entry whose image containerd no longer holds is removed (issue #309): an image rebuilt under
the same reference has another digest, and so another entry, and the old one would stay, 13.6 GiB
for each academia rebuild. Whenever an entry is to be made, every entry whose key is not that of an
image in `ctr images ls` is removed, each under its own lock taken without waiting: a run holds its
entry's lock shared while it runs, and an entry being made holds it exclusive, so neither is
removed. Entries of images still held, an older version another branch tests against, stay.
"""
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

NAMESPACE = "drome"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "drome-test" / "rootfs"
PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


class Failed(Exception):
    pass


def ctr(*args, timeout=3600, check=True):
    # errors="replace": what a program in the image prints need not be whole UTF-8, as a
    # byte-level token llama.cpp completes need not be (fixes-9, BS-520).
    r = subprocess.run(["ctr", "-n", NAMESPACE, *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    if check and r.returncode != 0:
        raise Failed(f"ctr {' '.join(args[:2])}: {(r.stderr or r.stdout).strip()[-800:]}")
    return r


def blob(t, digest):
    return t.extractfile(f"blobs/sha256/{digest.split(':', 1)[1]}")


def manifest_of(t):
    """The amd64 manifest of an exported image, and its config."""
    index = json.load(t.extractfile("index.json"))
    doc = json.load(blob(t, index["manifests"][0]["digest"]))
    if "manifests" in doc:
        entry = next(m for m in doc["manifests"]
                     if (m.get("platform") or {}).get("architecture") in ("amd64", None))
        doc = json.load(blob(t, entry["digest"]))
    return doc, json.load(blob(t, doc["config"]["digest"]))


def remove(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        for p in [path, *path.rglob("*")]:
            if p.is_dir() and not p.is_symlink():
                p.chmod(0o755)
        shutil.rmtree(path)


ZSTD = "+zstd"


def apply_layer(fileobj, root, media_type=None):
    """One layer unpacked onto `root`, read by its media type: `+zstd` through the host's `zstd -dc`,
    since Python's tarfile reads zstd only from 3.14 and drome-ci runs 3.12 (area 7.5, FS-581);
    `+gzip` with Python's own; plain tar as it is; no media type, as tarfile guesses. Whiteouts
    remove, device nodes are skipped, and every file stays writable by its owner, so a later layer
    can replace it."""
    if (media_type or "").endswith(ZSTD):
        return apply_zstd(fileobj, root)
    mode = "r|*"
    if media_type:
        mode = "r|gz" if media_type.endswith("gzip") else "r|"
    with tarfile.open(fileobj=fileobj, mode=mode) as t:
        unpack(t, root)


def apply_zstd(fileobj, root):
    """A zstd layer, piped through `zstd -dc`: fed from `fileobj` by a thread, as a member of the
    exported archive is no file descriptor, and read back as a tar stream."""
    import threading
    if shutil.which("zstd") is None:
        raise Failed("a layer is zstd-compressed, and this host has no zstd to read it with")
    p = subprocess.Popen(["zstd", "-dc"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE)
    fed = []

    def feed():
        try:
            for chunk in iter(lambda: fileobj.read(1 << 20), b""):
                p.stdin.write(chunk)
        except BrokenPipeError:
            pass
        except Exception as e:  # noqa: BLE001 - reported once the tar has been read
            fed.append(e)
        finally:
            try:
                p.stdin.close()
            except BrokenPipeError:
                pass
    t = threading.Thread(target=feed, daemon=True)
    t.start()
    try:
        with tarfile.open(fileobj=p.stdout, mode="r|") as tar:
            unpack(tar, root)
        p.stdout.read()  # what follows the tar's end, so zstd is not cut off
    finally:
        t.join()
        code = p.wait()
        said = p.stderr.read().decode(errors="replace")
        p.stdout.close()
        p.stderr.close()
    if fed:
        raise Failed(f"reading a zstd layer: {fed[0]}")
    if code != 0:
        raise Failed(f"zstd -dc exited {code}: {said[-500:]}")


def unpack(t, root):
    """The members of the tar stream `t` put down onto `root`."""
    fresh = set()  # what this layer has put down: a whiteout applies to the layers below alone
    for m in t:
        name = m.name.lstrip("./").rstrip("/")
        if not name:
            continue
        path = root / name
        base = path.name
        if base == ".wh..wh..opq":
            for p in path.parent.iterdir():
                if p not in fresh:
                    remove(p)
            continue
        if base.startswith(".wh."):
            remove(path.parent / base[4:])
            continue
        if m.ischr() or m.isblk() or m.isfifo():
            continue
        if path.exists() or path.is_symlink():
            if not (m.isdir() and path.is_dir() and not path.is_symlink()):
                remove(path)
        m.uid, m.gid = os.getuid(), os.getgid()
        m.mode = (m.mode | 0o200) & 0o7777 & ~0o6000
        if m.islnk():
            m.linkname = m.linkname.lstrip("./")
        t.extract(m, root, set_attrs=True, filter="fully_trusted")
        fresh.add(path)


def key_of(ref, digest):
    return hashlib.sha256(f"{ref}@{digest}".encode()).hexdigest()[:24]


def held_keys(listing):
    """The keys of the images in `ctr images ls` output: (reference, its first sha256 digest)."""
    keys = set()
    for line in listing.splitlines()[1:]:
        cols = line.split()
        digest = next((c for c in cols[1:] if c.startswith("sha256:")), None)
        if cols and digest:
            keys.add(key_of(cols[0], digest))
    return keys


def entries(cache=None):
    """The keys of the cache's entries: a folder, its config, or its lock."""
    cache = CACHE if cache is None else cache
    if not cache.is_dir():
        return set()
    return {p.name.split(".", 1)[0] for p in cache.iterdir()
            if not p.name.startswith("export-") and len(p.name.split(".", 1)[0]) == 24}


def prune(keep, cache=None):
    """Removes each entry whose key is not in `keep`, under its lock, taken without waiting: an
    entry in use or being made is left, and so is one the tests' user cannot remove (a file a run
    left owned by root), its config gone so that it is made again if its image comes back. The
    lock file stays, as another may hold it open. [the keys removed]."""
    import fcntl
    cache = CACHE if cache is None else cache
    removed = []
    for key in sorted(entries(cache) - set(keep)):
        lock = open(cache / f"{key}.lock", "a")
        try:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                continue
            done = cache / f"{key}.json"
            try:
                if done.exists():
                    done.unlink()
                remove(cache / key)
            except OSError:
                continue
            removed.append(key)
        finally:
            lock.close()
    return removed


def prune_unheld():
    """prune() of the entries of images containerd no longer holds; nothing when it cannot say."""
    try:
        listing = ctr("images", "ls", timeout=120).stdout
    except (Failed, OSError, subprocess.TimeoutExpired):
        return []
    keep = held_keys(listing)
    return prune(keep) if keep else []


def in_use(ref, digest):
    """The entry's lock, held shared until closed: prune() leaves the entry while it is held."""
    import fcntl
    CACHE.mkdir(parents=True, exist_ok=True)
    lock = open(CACHE / f"{key_of(ref, digest)}.lock", "a")
    fcntl.flock(lock, fcntl.LOCK_SH)
    return lock


def ensure(ref, digest):
    """The unpacked root of the image `ref`, whose digest is `digest`: (root, its config)."""
    key = key_of(ref, digest)
    root = CACHE / key
    done = root.with_suffix(".json")
    if done.is_file():
        return root, json.loads(done.read_text())
    CACHE.mkdir(parents=True, exist_ok=True)
    lock = open(CACHE / f"{key}.lock", "a")
    try:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX)
        if done.is_file():
            return root, json.loads(done.read_text())
        prune_unheld()
        if root.exists():
            remove(root)
        work = Path(tempfile.mkdtemp(prefix="export-", dir=CACHE))
        try:
            archive = work / "image.tar"
            ctr("images", "export", "--platform", "linux/amd64", str(archive), ref)
            root.mkdir()
            with tarfile.open(archive) as t:
                manifest, config = manifest_of(t)
                for layer in manifest["layers"]:
                    apply_layer(blob(t, layer["digest"]), root, layer.get("mediaType"))
        finally:
            shutil.rmtree(work, ignore_errors=True)
        done.write_text(json.dumps(config))
        return root, config
    finally:
        lock.close()


def mount_points(root, mounts):
    """Each bind's mount point made in `root` by the tests' own user, a folder or an empty file as
    its source is, where the image has none: else containerd makes it, as root, in the cached root,
    and the entry could not be removed again (issue #309: /work/in, /work/out and
    /work/in/model.tar of an academia entry)."""
    for src, dst, _ in mounts:
        target = root / dst.lstrip("/")
        if target.exists() or target.is_symlink():
            continue
        try:
            if Path(src).is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch()
        except OSError:
            pass  # a path through a link or a read-only folder of the image: containerd's to make


def env_of(config):
    env = list((config.get("config") or {}).get("Env") or [])
    if not any(e.startswith("PATH=") for e in env):
        env.append(f"PATH={PATH}")
    return env


def run(ref, digest, command, binds=(), timeout=600, net=False, env=(), devices=()):
    """`command` run in the image, each (host path, path, read-only) of `binds` bound in: (exit
    status, what it printed). With `net`, on the host's network, with its resolv.conf."""
    root, config = ensure(ref, digest)
    using = in_use(ref, digest)
    if not (root.with_suffix(".json")).is_file():
        # removed between ensure() and the lock: made again
        using.close()
        root, config = ensure(ref, digest)
        using = in_use(ref, digest)
    cid = f"drome-test-{os.getpid()}-{int(time.time() * 1000) % 10**9}"
    tmp = Path(tempfile.mkdtemp(prefix="run-tmp-"))
    tmp.chmod(0o1777)
    # ctr makes its FIFOs in /run/containerd/fifo unless told otherwise, which only root may write.
    args = ["run", "--rm", "--rootfs", "--cwd", "/", "--fifo-dir", str(tmp.parent / (tmp.name + "-fifo"))]
    Path(args[-1]).mkdir(mode=0o700)
    for e in env_of(config) + ["HOME=/tmp", *env]:
        args += ["--env", e]
    mounts = [(str(tmp), "/tmp", False), *binds]
    for dev in devices:
        args += ["--device", dev]
    if net:
        args.append("--net-host")
        mounts.append(("/etc/resolv.conf", "/etc/resolv.conf", True))
    mount_points(root, mounts)
    for src, dst, ro in mounts:
        args += ["--mount", f"type=bind,src={src},dst={dst},options=rbind:{'ro' if ro else 'rw'}"]
    writable = ["/tmp"] + [dst for _, dst, ro in binds if not ro]
    owner = f"{os.getuid()}:{os.getgid()}"
    command = ["/bin/sh", "-c", " ".join(shlex.quote(c) for c in command)
               + f"; s=$?; chown -R {owner} " + " ".join(shlex.quote(d) for d in writable)
               + "; exit $s"]
    try:
        r = ctr(*args, str(root), cid, *command, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        ctr("task", "kill", "-s", "SIGKILL", cid, check=False)
        time.sleep(1)
        ctr("container", "rm", cid, check=False)
        raise Failed(f"{' '.join(command)[:200]} did not end within {timeout} s")
    finally:
        subprocess.run(["rm", "-rf", str(tmp), str(tmp) + "-fifo"], capture_output=True)
        using.close()
    return r.returncode, (r.stdout or "") + (r.stderr or "")


class Started:
    """A command left running in an image by start(), until stop(): a server of the image's own
    (area 10.8: `academia serve --http`). What it printed is output()."""

    def __init__(self, ref, digest, cid, proc, tmp, using, log, binds):
        self.ref, self.digest, self.cid, self.proc = ref, digest, cid, proc
        self.tmp, self.using, self.log, self.binds = tmp, using, log, list(binds)
        self.stopped = False

    def alive(self):
        return self.proc.poll() is None

    def output(self):
        try:
            return Path(self.log.name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def stop(self, grace=20):
        """Ends the command with SIGTERM, which its shell hands on before it gives the writable
        binds back to the tests' user; one that does not end is killed, and the binds are then
        given back by a run of their own."""
        if self.stopped:
            return
        self.stopped = True
        hard = False
        try:
            if self.alive():
                ctr("task", "kill", "-s", "SIGTERM", self.cid, check=False, timeout=30)
                try:
                    self.proc.wait(grace)
                except subprocess.TimeoutExpired:
                    hard = True
                    ctr("task", "kill", "-s", "SIGKILL", self.cid, check=False, timeout=30)
                    try:
                        self.proc.wait(10)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                        self.proc.wait(10)
            ctr("container", "rm", self.cid, check=False, timeout=30)
        finally:
            self.said = self.output()
            self.log.close()
            subprocess.run(["rm", "-rf", str(self.tmp), str(self.tmp) + "-fifo", self.log.name],
                           capture_output=True)
            self.using.close()
        if hard and any(not ro for _, _, ro in self.binds):
            try:
                run(self.ref, self.digest, ["true"], self.binds, timeout=120)
            except (Failed, OSError, subprocess.TimeoutExpired):
                pass


def start(ref, digest, command, binds=(), net=False, env=(), launch=subprocess.Popen):
    """`command` started in the image and left running, bound and run as run() does: a Started.
    Its standard output and error go to a file of the test's own. `launch` starts the process,
    subprocess.Popen or the test support's own (support/reaper.py)."""
    root, config = ensure(ref, digest)
    using = in_use(ref, digest)
    if not (root.with_suffix(".json")).is_file():
        using.close()
        root, config = ensure(ref, digest)
        using = in_use(ref, digest)
    cid = f"drome-test-{os.getpid()}-{int(time.time() * 1000) % 10**9}-s"
    tmp = Path(tempfile.mkdtemp(prefix="run-tmp-"))
    tmp.chmod(0o1777)
    args = ["run", "--rm", "--rootfs", "--cwd", "/", "--fifo-dir", str(tmp.parent / (tmp.name + "-fifo"))]
    Path(args[-1]).mkdir(mode=0o700)
    for e in env_of(config) + ["HOME=/tmp", *env]:
        args += ["--env", e]
    mounts = [(str(tmp), "/tmp", False), *binds]
    if net:
        args.append("--net-host")
        mounts.append(("/etc/resolv.conf", "/etc/resolv.conf", True))
    mount_points(root, mounts)
    for src, dst, ro in mounts:
        args += ["--mount", f"type=bind,src={src},dst={dst},options=rbind:{'ro' if ro else 'rw'}"]
    writable = ["/tmp"] + [dst for _, dst, ro in binds if not ro]
    owner = f"{os.getuid()}:{os.getgid()}"
    # The shell is the container's first process: it hands SIGTERM on, waits for the command, and
    # gives the writable binds back before it ends, as run() does.
    script = ("trap 'kill $p 2>/dev/null' TERM INT; " + " ".join(shlex.quote(c) for c in command)
              + " & p=$!; wait $p; s=$?; wait $p 2>/dev/null; "
              + f"chown -R {owner} " + " ".join(shlex.quote(d) for d in writable) + "; exit $s")
    log = tempfile.NamedTemporaryFile(prefix="run-out-", delete=False)
    try:
        proc = launch(["ctr", "-n", NAMESPACE, *args, str(root), cid, "/bin/sh", "-c", script],
                      stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
    except OSError as e:
        log.close()
        subprocess.run(["rm", "-rf", str(tmp), str(tmp) + "-fifo", log.name], capture_output=True)
        using.close()
        raise Failed(f"ctr could not be started: {e}") from None
    return Started(ref, digest, cid, proc, tmp, using, log, binds)
