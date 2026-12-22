# SPDX-License-Identifier: Apache-2.0
"""What a test reads of a unit from outside it, through containerd, as the user the tests run as
(in the group containerd): ARCHITECTURE.md, "What is inside an agent's unit" — the image's files
through the content store, by the digest units() gives, and the attempt's directory on the host
— and the container's spec, which says what else is mounted and what the unit runs.

Nothing here writes to containerd; nothing mounts anything.
"""
import gzip
import io
import json
import os
import posixpath
import subprocess
import tarfile

from doubles import sandbox

NAMESPACE = sandbox.NAMESPACE


def ctr(*args, binary=False, timeout=120):
    try:
        path = sandbox.ctr()
    except sandbox.Unavailable as e:
        raise AssertionError(str(e)) from None
    out = subprocess.run([path, "-n", NAMESPACE, *args], capture_output=True, timeout=timeout,
                         text=not binary)
    if out.returncode != 0:
        err = out.stderr if isinstance(out.stderr, str) else out.stderr.decode("utf-8", "replace")
        raise AssertionError(f"ctr {' '.join(args)} failed: {err.strip()[:500]}")
    return out.stdout


def full(digest):
    d = str(digest or "")
    return d if d.startswith("sha256:") else f"sha256:{d}"


def content(digest):
    return ctr("content", "get", full(digest), binary=True)


def manifest_of(digest):
    """The image manifest a digest names: the manifest itself, the linux one of an index, or,
    for a config's digest, the manifest of an image in the namespace that has that config."""
    doc = json.loads(content(digest))
    if "manifests" in doc:
        ms = doc["manifests"]
        m = next((m for m in ms if (m.get("platform") or {}).get("os") == "linux"), ms[0] if ms else None)
        if m is None:
            raise AssertionError(f"the index {digest} lists no manifest")
        return manifest_of(m["digest"])
    if "layers" in doc:
        return doc
    if "rootfs" in doc:
        for line in ctr("images", "ls").splitlines()[1:]:
            ref = next((c for c in line.split() if c.startswith("sha256:")), None)
            if not ref:
                continue
            try:
                m = manifest_of(ref)
            except (AssertionError, ValueError):
                continue
            if full(m.get("config", {}).get("digest")) == full(digest):
                return m
        raise AssertionError(f"no image in the namespace {NAMESPACE} has the config {digest}")
    raise AssertionError(f"{digest} is neither an image index, a manifest nor a config")


def image_files(digest):
    """The image's filesystem, its layers applied in order, whiteouts honoured: {path: {"type":
    "file" | "dir" | "link" | "other", "mode", "link", "data"}}, paths absolute."""
    files = {}
    for desc in manifest_of(digest).get("layers") or []:
        raw = content(desc["digest"])
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        elif raw[:4] == b"\x28\xb5\x2f\xfd":
            raise AssertionError(f"layer {desc['digest']} is zstd, which the standard library "
                                 "of this Python cannot read")
        with tarfile.open(fileobj=io.BytesIO(raw)) as t:
            for m in t.getmembers():
                path = posixpath.normpath("/" + m.name.lstrip("./"))
                base = posixpath.basename(path)
                if base == ".wh..wh..opq":
                    d = posixpath.dirname(path)
                    for p in [p for p in files if p.startswith(d.rstrip("/") + "/")]:
                        del files[p]
                    continue
                if base.startswith(".wh."):
                    gone = posixpath.join(posixpath.dirname(path), base[4:])
                    for p in [p for p in files if p == gone or p.startswith(gone + "/")]:
                        del files[p]
                    continue
                kind = ("dir" if m.isdir() else "file" if m.isreg() else
                        "link" if m.issym() or m.islnk() else "other")
                entry = {"type": kind, "mode": m.mode, "link": m.linkname or None}
                if kind == "file":
                    entry["data"] = t.extractfile(m).read()
                if m.islnk():
                    target = posixpath.normpath("/" + m.linkname.lstrip("./"))
                    if target in files:
                        entry = dict(files[target])
                files[path] = entry
    return files


def resolve(files, path, depth=0):
    """`path` in the image, symbolic links followed."""
    e = files.get(path)
    if e and e["type"] == "link" and e.get("link") and depth < 40:
        target = e["link"]
        target = target if target.startswith("/") else posixpath.join(posixpath.dirname(path), target)
        return resolve(files, posixpath.normpath(target), depth + 1)
    return path


def executables(files):
    """Every regular file of the image that anyone may execute."""
    return sorted(p for p, e in files.items() if e["type"] == "file" and e["mode"] & 0o111)


def container(cid):
    """containerd's record of a container, its OCI spec decoded."""
    info = json.loads(ctr("containers", "info", cid))
    spec = info.get("Spec") or info.get("spec") or {}
    if isinstance(spec, dict) and "value" in spec and isinstance(spec["value"], str):
        import base64
        spec = json.loads(base64.b64decode(spec["value"]))
    info["Spec"] = spec
    return info


def label_filter(labels):
    """One containerd filter matching every label of `labels`: its terms joined by commas, which
    containerd ANDs. Separate filters are ORed, so a filter each would match a container carrying
    any one of the labels (fixes-10 v2: BS-538 read its job's program unit for its Check's)."""
    return ",".join(f'labels."{k}"=={v}' for k, v in labels.items())


def containers(**labels):
    """The ids of the containers carrying every one of `labels`."""
    sel = label_filter(labels)
    return ctr("containers", "ls", "-q", *([sel] if sel else [])).split()


def host_units(job_id):
    """The shims and `runc init` processes of the units of the job `job_id` running on this host,
    read from /proc as any user can ("drome's API, for issue #134", "For the test session"):
    [{"pid", "kind": "shim" | "runc init", "unit"}]. A shim of drome's namespace is the job's when
    its `-id` starts with the job's id; a `runc init` is when its parent is such a shim, or, its
    shim gone, when its cgroup is that unit's (units are made under `/drome/<unit id>`)."""
    procs = {}
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as f:
                args = [a.decode("utf-8", "replace") for a in f.read().split(b"\0") if a]
            with open(f"/proc/{entry}/stat", encoding="utf-8", errors="replace") as f:
                ppid = int(f.read().rsplit(")", 1)[-1].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        procs[int(entry)] = (args, ppid)

    def option(args, name):
        return args[args.index(name) + 1] if name in args[:-1] else None

    def cgroup_unit(pid):
        try:
            with open(f"/proc/{pid}/cgroup", encoding="utf-8", errors="replace") as f:
                for line in f:
                    path = line.rstrip("\n").split(":", 2)[-1]
                    if path.startswith("/drome/"):
                        return path[len("/drome/"):].split("/")[0]
        except OSError:
            pass
        return None

    ours = lambda unit: bool(unit) and unit.startswith(f"{job_id}-")  # noqa: E731
    shims = {pid: option(args, "-id") for pid, (args, _) in procs.items()
             if args and "containerd-shim" in posixpath.basename(args[0])
             and option(args, "-namespace") == NAMESPACE}
    found = [{"pid": pid, "kind": "shim", "unit": unit} for pid, unit in shims.items() if ours(unit)]
    for pid, (args, ppid) in procs.items():
        if len(args) >= 2 and posixpath.basename(args[0]) == "runc" and args[1] == "init":
            unit = shims.get(ppid) or cgroup_unit(pid)
            if ours(unit):
                found.append({"pid": pid, "kind": "runc init", "unit": unit})
    return sorted(found, key=lambda p: p["pid"])


def running_tasks():
    """{container id: status} of every task containerd holds in the namespace."""
    out = {}
    for line in ctr("tasks", "ls").splitlines()[1:]:
        cols = line.split()
        if len(cols) >= 3:
            out[cols[0]] = cols[2]
    return out
