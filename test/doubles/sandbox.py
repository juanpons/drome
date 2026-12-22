# SPDX-License-Identifier: Apache-2.0
"""probe-sandbox: not MCP. A `sandbox` tool is an image and a command drome runs in the attempt's
sandbox unit, one containerd exec per call, whose exec id is the call's id; drome's containers
live in the containerd namespace `drome` (ARCHITECTURE.md, "Tools: `mcp://` is Streamable HTTP").

So this module holds two things, neither of them inside drome:

- `ensure_image()` builds probe-sandbox's image from this host's static busybox, as an OCI
  archive made here with the standard library, and imports it into the namespace `drome` with
  `ctr`. Nothing is pulled from a registry. Its command echoes its stdin to its stdout.
- `Events` runs `ctr events` for the length of a scenario and keeps every event of the
  namespace `drome`, so a test counts exec starts by id, outside the fence and independently of
  drome's log, which is what is under test. Scenarios run side by side share that namespace, so
  each container's `drome.job` label is read as containerd creates it, and a scenario counts only
  the execs of its own jobs' containers (ARCHITECTURE.md, "Units", names the label).
"""
import contextlib
import gzip
import hashlib
import io
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import tarfile
import tempfile
import threading
import time

NAMESPACE = "drome"
IMAGE = "docker.io/drome-test/probe-sandbox:2"
# A sandbox call's arguments arrive as one JSON object on the exec's stdin, which drome then
# closes, and its output is its stdout (ARCHITECTURE.md, "Tools"): cat echoes what it received,
# so the call's stored output is the arguments probe-sandbox was given (FS-343).
COMMAND = ["/bin/busybox", "cat"]
BUSYBOXES = ["/bin/busybox", "/usr/bin/busybox", "/usr/lib/initramfs-tools/bin/busybox"]


class Unavailable(Exception):
    """What probe-sandbox needs is not on this host; the message says what."""


def ctr():
    path = shutil.which("ctr")
    if not path:
        raise Unavailable("ctr is not on this host, so containerd cannot be reached")
    return path


def is_static_elf(path):
    """True if `path` is an ELF executable with no program interpreter."""
    with open(path, "rb") as f:
        head = f.read(64)
        if head[:4] != b"\x7fELF":
            return False
        bits64, little = head[4] == 2, head[5] == 1
        e = "<" if little else ">"
        if bits64:
            phoff, = struct.unpack(e + "Q", head[32:40])
            phentsize, phnum = struct.unpack(e + "HH", head[54:58])
        else:
            phoff, = struct.unpack(e + "I", head[28:32])
            phentsize, phnum = struct.unpack(e + "HH", head[42:46])
        for i in range(phnum):
            f.seek(phoff + i * phentsize)
            p_type, = struct.unpack(e + "I", f.read(4))
            if p_type == 3:  # PT_INTERP: dynamically linked
                return False
    return True


def find_busybox():
    for p in BUSYBOXES:
        if os.path.isfile(p) and is_static_elf(p):
            return p
    raise Unavailable("no static busybox on this host to build probe-sandbox's image from "
                      f"(looked at {', '.join(BUSYBOXES)})")


def arch():
    m = platform.machine().lower()
    return {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(m, m)


def blob(files, data):
    digest = hashlib.sha256(data).hexdigest()
    files[f"blobs/sha256/{digest}"] = data
    return {"digest": f"sha256:{digest}", "size": len(data)}


def oci_archive(busybox):
    """An OCI image archive holding `busybox` as /bin/busybox and /bin/sh, as bytes."""
    layer = io.BytesIO()
    with tarfile.open(fileobj=layer, mode="w") as t:
        d = tarfile.TarInfo("bin")
        d.type, d.mode = tarfile.DIRTYPE, 0o755
        t.addfile(d)
        with open(busybox, "rb") as f:
            data = f.read()
        info = tarfile.TarInfo("bin/busybox")
        info.size, info.mode = len(data), 0o755
        t.addfile(info, io.BytesIO(data))
        sh = tarfile.TarInfo("bin/sh")
        sh.type, sh.linkname, sh.mode = tarfile.SYMTYPE, "busybox", 0o777
        t.addfile(sh)
    raw = layer.getvalue()
    files = {}
    diff_id = "sha256:" + hashlib.sha256(raw).hexdigest()
    layer_desc = blob(files, gzip.compress(raw, mtime=0))
    config = {"architecture": arch(), "os": "linux",
              "config": {"Cmd": COMMAND, "Env": ["PATH=/bin"]},
              "rootfs": {"type": "layers", "diff_ids": [diff_id]}}
    config_desc = blob(files, json.dumps(config, sort_keys=True).encode())
    manifest = {"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "config": dict(config_desc, mediaType="application/vnd.oci.image.config.v1+json"),
                "layers": [dict(layer_desc, mediaType="application/vnd.oci.image.layer.v1.tar+gzip")]}
    manifest_desc = blob(files, json.dumps(manifest, sort_keys=True).encode())
    index = {"schemaVersion": 2, "manifests": [dict(
        manifest_desc, mediaType="application/vnd.oci.image.manifest.v1+json",
        platform={"architecture": arch(), "os": "linux"},
        annotations={"io.containerd.image.name": IMAGE,
                     "org.opencontainers.image.ref.name": IMAGE.rsplit(":", 1)[1]})]}
    files["index.json"] = json.dumps(index, sort_keys=True).encode()
    files["oci-layout"] = b'{"imageLayoutVersion":"1.0.0"}'
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as t:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return out.getvalue()


# One lock for every test process on the host, whichever user runs it: scenarios run side by
# side, or a session's run beside CI's, would otherwise import one image at the same moment, or
# compile `unit` into one file.
LOCK = os.path.join(tempfile.gettempdir(), "drome-test-images.lock")


@contextlib.contextmanager
def images_lock():
    """Held while an image is imported or `unit` compiled. The lock file is made readable by all
    and opened read-only, so another user can lock it too; flock needs no more."""
    import fcntl
    try:
        fd = os.open(LOCK, os.O_RDONLY)
    except FileNotFoundError:
        try:
            fd = os.open(LOCK, os.O_RDONLY | os.O_CREAT | os.O_EXCL, 0o644)
            os.fchmod(fd, 0o644)
        except FileExistsError:
            fd = os.open(LOCK, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def image_present():
    out = subprocess.run([ctr(), "-n", NAMESPACE, "images", "ls", "-q"],
                         capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise Unavailable(f"ctr images ls failed: {out.stderr.strip()}")
    return IMAGE in out.stdout.split()


def ensure_image():
    """Imports probe-sandbox's image into the namespace `drome` unless it is there. Returns the
    image's name; raises Unavailable, saying why, if it cannot."""
    if image_present():
        return IMAGE
    with images_lock():
        return import_image()


def import_image():
    if image_present():  # imported by another scenario while this one waited for the lock
        return IMAGE
    archive = oci_archive(find_busybox())
    with tempfile.NamedTemporaryFile(suffix=".tar", delete=False) as f:
        f.write(archive)
    try:
        out = subprocess.run([ctr(), "-n", NAMESPACE, "images", "import",
                              "--base-name", IMAGE.rsplit(":", 1)[0], f.name],
                             capture_output=True, text=True, timeout=120)
    finally:
        os.unlink(f.name)
    if out.returncode != 0 or not image_present():
        raise Unavailable(f"importing {IMAGE} failed: {out.stderr.strip() or out.stdout.strip()}")
    return IMAGE


LINE = re.compile(r"\s(?P<ns>\S+)\s(?P<topic>/\S+)\s(?P<event>\{.*\})\s*$")


class Events:
    """`ctr events` for as long as it runs, keeping the events of one namespace."""

    def __init__(self, namespace=NAMESPACE):
        self.namespace = namespace
        self.events = []
        self.unread = []   # lines of this namespace that could not be read: events maybe lost
        self.jobs = {}     # a container: its drome.job label, or None if it could not be read
        self.labels = {}   # a container: every label it was made with, read with its job
        self.lock = threading.Lock()
        self.proc = subprocess.Popen([ctr(), "events"], stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True)
        self.thread = threading.Thread(target=self.read, daemon=True)
        self.thread.start()
        time.sleep(0.2)  # ctr events says nothing when it is subscribed; give it a moment
        if self.proc.poll() is not None:
            raise Unavailable("ctr events exited at once: containerd cannot be reached")

    def read(self):
        for line in self.proc.stdout:
            m = LINE.search(line)
            if not m:
                if f" {self.namespace} " in line:
                    with self.lock:
                        self.unread.append(line.rstrip())
                continue
            if m["ns"] != self.namespace:
                continue
            try:
                event = json.loads(m["event"])
            except ValueError:
                with self.lock:
                    self.unread.append(line.rstrip())
                continue
            # The job is read as the container is created, or at its first exec if that was
            # missed, while the container is there to be read.
            if m["topic"] == "/containers/create":
                self.job_of(event.get("id"))
            elif m["topic"] == "/tasks/exec-started":
                self.job_of(event.get("container_id"))
            with self.lock:
                self.events.append({"topic": m["topic"], "event": event, "at": time.time()})

    def job_of(self, cid):
        """The drome.job label of the container `cid`, read once; None if it cannot be read."""
        with self.lock:
            if not cid or cid in self.jobs:
                return self.jobs.get(cid)
        job, labels = None, {}
        try:
            out = subprocess.run([ctr(), "-n", self.namespace, "containers", "info", cid],
                                 capture_output=True, text=True, timeout=30)
            if out.returncode == 0:
                labels = json.loads(out.stdout).get("Labels") or {}
                job = labels.get("drome.job")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        with self.lock:
            self.jobs[cid] = job
            self.labels[cid] = labels
        return job

    def exec_starts(self, jobs=None):
        """The exec ids of every exec started, in order, one per start; with `jobs`, only those
        in the containers of these jobs. An exec whose container's job could not be read is
        kept, so that a count errs towards too many, never too few. Raises Unavailable if the
        watch stopped or a line of the namespace could not be read, since an exec could then
        have gone unseen, and a count of none would pass for what was never watched."""
        if self.proc.poll() is not None:
            raise Unavailable(f"ctr events stopped, with status {self.proc.returncode}, while "
                              "the scenario ran")
        with self.lock:
            if self.unread:
                raise Unavailable(f"ctr events printed lines that could not be read: {self.unread[:3]}")
            return [e["event"].get("exec_id") for e in self.events
                    if e["topic"] == "/tasks/exec-started"
                    and (jobs is None or self.jobs.get(e["event"].get("container_id")) in
                         {*jobs, None})]

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(5)
        self.thread.join(5)
        self.proc.stdout.close()


def labelled(label, value):
    """The ids of the containers of the namespace whose `label` is `value`."""
    out = subprocess.run([ctr(), "-n", NAMESPACE, "containers", "ls", "-q",
                          f"labels.\"{label}\"=={value}"],
                         capture_output=True, text=True, timeout=60)
    return out.stdout.split()


def labels_of(cid):
    """A container's labels, or {} if it is gone."""
    out = subprocess.run([ctr(), "-n", NAMESPACE, "containers", "info", cid],
                         capture_output=True, text=True, timeout=30)
    try:
        return json.loads(out.stdout).get("Labels") or {}
    except ValueError:
        return {}


def instances_of(jobs):
    """The drome instances that made the units of `jobs`, from their `drome.instance` labels: drome
    names its instance nowhere else ("drome's API, from area 6.3", "Units left behind")."""
    found = set()
    for job in jobs:
        for cid in labelled("drome.job", job)[:1]:
            instance = labels_of(cid).get("drome.instance")
            if instance:
                found.add(instance)
    return found


def remove_instance(instance):
    """Removes every container, with its task, that the drome `instance` made."""
    remove_ids(labelled("drome.instance", instance))


def remove_containers(job):
    """Removes what drome left in containerd for `job`: a drome stopped at a crash point does no
    clean-up, and the next scenario should not find its units."""
    remove_ids(labelled("drome.job", job))


def remove_ids(ids):
    for cid in ids:
        subprocess.run([ctr(), "-n", NAMESPACE, "tasks", "kill", "-s", "SIGKILL", cid],
                       capture_output=True, timeout=30)
        subprocess.run([ctr(), "-n", NAMESPACE, "tasks", "rm", "-f", cid],
                       capture_output=True, timeout=30)
        subprocess.run([ctr(), "-n", NAMESPACE, "containers", "rm", cid],
                       capture_output=True, timeout=30)
