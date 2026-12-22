# SPDX-License-Identifier: Apache-2.0
"""Images for the units area 1.2 starts: program nodes' images and the image a sandbox tool runs
scripts in, built on this host from its static busybox and `unit` (unit.c), compiled static with
the host's C compiler. Nothing is pulled from a registry.

- `program_image(marker=None, applets=())`: busybox, its applets, `unit`, and with `marker` a file
  /marker holding it; `applets` adds busybox applets beside APPLETS, such as `nproc` for what a
  unit is given (area 7.3), so that every other image is the same bytes as before. A program node's command is `/bin/sh -c <script>` in it (BEHAVIOUR-SPECS.md, 1.2:
  "a test script that does what the scenario says and records what it saw").
- `script_image(name)`: the same, under the name a sandbox tool's manifest gives, such as
  "sandbox:1"; the tool's command is SCRIPT_COMMAND, which runs the "script" of its arguments.
- `tool_image(script, labels=None)`: the started test tool of area 10.3: busybox, `mcptool`
  (mcptool.c, compiled static as `unit` is) and the file /tool/script, what the tool does
  (mcptool.c's header); its command is TOOL_COMMAND, an MCP server on its standard input and output.
- `tool_image_in(namespace, name, options, files)`: that image under `name`, in another namespace of
  containerd, never in `drome` (BS-947; support/namespaces.py makes and removes the namespace).
- `labelled_image(labels, name=None)`: program_image()'s content, its configuration carrying
  `labels` (area 7.6), under a name of its content or the one given; `remove(name)` takes a name
  of the scenario's own away again.

Each is an OCI archive made here with the standard library and imported into containerd's
namespace `drome`, or the one named, with `ctr`, as probe-sandbox's image is (sandbox.py). The
archive is the same bytes for the same inputs, so an image already there is not imported again.
"""
import gzip
import hashlib
import io
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

try:
    from . import sandbox
except ImportError:  # run as a script
    import sandbox

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "unit.c"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "drome-test"
APPLETS = ["sh", "cat", "echo", "printf", "sleep", "ls", "test", "[", "head", "rm", "mkdir",
           "hostname", "env", "true", "false", "grep", "tr", "id"]
SCRIPT_COMMAND = ["/bin/unit", "run-script"]
TOOL_SOURCE = HERE / "mcptool.c"
TOOL_COMMAND = ["/bin/mcptool"]
# Where a script tries to write or read a file, since which paths a unit can write is its own.
FILE_DIRS = ["/tmp", "/var/tmp", "/run/drome", "/", "."]

Unavailable = sandbox.Unavailable


def compile_unit():
    """The static `unit` binary for this host, compiled once per version of unit.c."""
    source = SOURCE.read_bytes()
    out = CACHE / f"unit-{hashlib.sha256(source).hexdigest()[:16]}"
    if out.is_file():
        return out
    with sandbox.images_lock():
        return compile_to(out)


def compile_tool():
    """The static `mcptool` binary for this host, compiled once per version of mcptool.c."""
    source = TOOL_SOURCE.read_bytes()
    out = CACHE / f"mcptool-{hashlib.sha256(source).hexdigest()[:16]}"
    if out.is_file():
        return out
    with sandbox.images_lock():
        return compile_to(out, TOOL_SOURCE)


def compile_to(out, source=None):
    source = source or SOURCE
    if out.is_file():  # compiled by another scenario while this one waited for the lock
        return out
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        raise Unavailable(f"no C compiler on this host to build `{source.stem}` for test programs")
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    r = subprocess.run([cc, "-static", "-O2", "-Wall", "-o", str(tmp), str(source)],
                       capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise Unavailable(f"compiling {source.name} failed: {r.stderr.strip()[-2000:]}")
    if not sandbox.is_static_elf(tmp):
        raise Unavailable(f"{source.stem} was not linked static")
    tmp.replace(out)
    return out


def layer(entries):
    """A tar layer from (path, kind, value, mode): kind "dir", "file" (value: bytes) or "link"
    (value: target), in the order given, with every time and owner zeroed."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as t:
        for path, kind, value, mode in entries:
            info = tarfile.TarInfo(path)
            info.mode = mode
            if kind == "dir":
                info.type = tarfile.DIRTYPE
                t.addfile(info)
            elif kind == "link":
                info.type, info.linkname = tarfile.SYMTYPE, value
                t.addfile(info)
            else:
                info.size = len(value)
                t.addfile(info, io.BytesIO(value))
    return out.getvalue()


def base_entries(marker=None, applets=()):
    busybox = Path(sandbox.find_busybox()).read_bytes()
    unit = compile_unit().read_bytes()
    entries = [("bin", "dir", None, 0o755), ("tmp", "dir", None, 0o1777),
               ("bin/busybox", "file", busybox, 0o755), ("bin/unit", "file", unit, 0o755)]
    entries += [(f"bin/{a}", "link", "busybox", 0o777)
                for a in APPLETS + [a for a in applets if a not in APPLETS]]
    if marker is not None:
        entries.append(("marker", "file", marker.encode(), 0o644))
    return entries


def oci_archive(name, entries, cmd, labels=None, path="/bin"):
    """An OCI image archive of one layer, named `name`, as bytes; with `labels`, its configuration's
    Labels (area 7.6), and without, the same bytes as before they existed. `path` is its
    configuration's PATH (fixes-13, BS-667: an image whose PATH lacks /run/drome/bin)."""
    raw = layer(entries)
    files = {}
    diff_id = "sha256:" + hashlib.sha256(raw).hexdigest()
    layer_desc = sandbox.blob(files, gzip.compress(raw, mtime=0))
    config = {"architecture": sandbox.arch(), "os": "linux",
              "config": dict({"Cmd": cmd, "Env": [f"PATH={path}"], "WorkingDir": "/"},
                             **({"Labels": dict(labels)} if labels else {})),
              "rootfs": {"type": "layers", "diff_ids": [diff_id]}}
    config_desc = sandbox.blob(files, json.dumps(config, sort_keys=True).encode())
    manifest = {"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "config": dict(config_desc, mediaType="application/vnd.oci.image.config.v1+json"),
                "layers": [dict(layer_desc, mediaType="application/vnd.oci.image.layer.v1.tar+gzip")]}
    manifest_desc = sandbox.blob(files, json.dumps(manifest, sort_keys=True).encode())
    index = {"schemaVersion": 2, "manifests": [dict(
        manifest_desc, mediaType="application/vnd.oci.image.manifest.v1+json",
        platform={"architecture": sandbox.arch(), "os": "linux"},
        annotations={"io.containerd.image.name": name})]}
    files["index.json"] = json.dumps(index, sort_keys=True).encode()
    files["oci-layout"] = b'{"imageLayoutVersion":"1.0.0"}'
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as t:
        for fname, data in sorted(files.items()):
            info = tarfile.TarInfo(fname)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return out.getvalue(), manifest_desc["digest"]


def images(namespace=sandbox.NAMESPACE):
    """{name: manifest digest} of the images in the namespace, `drome` unless another is named."""
    out = subprocess.run([sandbox.ctr(), "-n", namespace, "images", "ls"],
                         capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise Unavailable(f"ctr images ls failed: {out.stderr.strip()}")
    found = {}
    for line in out.stdout.splitlines()[1:]:
        cols = line.split()
        digest = next((c for c in cols if c.startswith("sha256:")), None)
        if cols and digest:
            found[cols[0]] = digest
    return found


def ensure(name, entries, cmd, labels=None, path="/bin"):
    """Imports the image `name` unless it is there with the same content; returns `name`."""
    archive, digest = oci_archive(name, entries, cmd, labels, path)
    if images().get(name) == digest:
        return name
    with sandbox.images_lock():
        return import_archive(name, archive, digest)


def import_archive(name, archive, digest, namespace=sandbox.NAMESPACE):
    if images(namespace).get(name) == digest:  # imported by another scenario while this one waited
        return name
    with tempfile.NamedTemporaryFile(suffix=".tar", delete=False) as f:
        f.write(archive)
    try:
        # The index's io.containerd.image.name annotation is the name ctr gives the image.
        out = subprocess.run([sandbox.ctr(), "-n", namespace, "images", "import", f.name],
                             capture_output=True, text=True, timeout=120)
    finally:
        os.unlink(f.name)
    if images(namespace).get(name) != digest:
        raise Unavailable(f"importing {name} failed: {out.stderr.strip() or out.stdout.strip()}")
    return name


def program_image(marker=None, applets=(), path=None):
    """A program's image; with `path`, its configuration's PATH is that, and its tag tells it apart."""
    entries = base_entries(marker, applets)
    key = [(p, k, v if k != "file" else hashlib.sha256(v).hexdigest(), m) for p, k, v, m in entries]
    if path is not None:
        key.append(("PATH", path))
    tag = hashlib.sha256(repr(key).encode()).hexdigest()[:12]
    return ensure(f"docker.io/drome-test/program:{tag}", entries, ["/bin/sh"], path=path or "/bin")


def script_image(name):
    return ensure(name, base_entries(), SCRIPT_COMMAND)


def tool_script(options):
    """/tool/script's text for `options`, {key: value}: mcptool.c's header names the keys."""
    return "".join(f"{k}={v}\n" for k, v in sorted(options.items()))


def tool_files(tools=None, template=None, skills=None):
    """What a started test tool's image holds under /tool beside its script, from section 11
    (mcptool.c's header): `tools`, the entries its tools/list answers; `template`, the text of its
    drome://tool.yaml; `skills`, {name: {path: text}}. {path under /tool: bytes}."""
    files = {}
    if tools is not None:
        # Written with no space after a colon: mcptool finds a tool by `"name":"<tool>"`.
        files["tools.json"] = json.dumps(tools, separators=(",", ":")).encode()
    if template is not None:
        files["tool.yaml"] = template.encode()
    index = []
    for name, held in sorted((skills or {}).items()):
        for path, text in sorted(held.items()):
            files[f"skills/{name}/{path}"] = text.encode()
            index.append(f"{name}/{path}")
    if index:
        files["skills.index"] = ("\n".join(index) + "\n").encode()
    return files


def tool_entries(options=None, files=None):
    """The layer of the started test tool's image: what tool_image() and tool_image_in() import."""
    script = tool_script(options or {}).encode()
    entries = base_entries() + [("bin/mcptool", "file", compile_tool().read_bytes(), 0o755),
                                ("tool", "dir", None, 0o755),
                                ("tool/script", "file", script, 0o644),
                                ("artifacts", "dir", None, 0o755), ("out", "dir", None, 0o755),
                                ("state", "dir", None, 0o755)]
    dirs = set()
    for path, data in sorted((files or {}).items()):
        parts = path.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            d = "tool/" + "/".join(parts[:i])
            if d not in dirs:
                dirs.add(d)
                entries.append((d, "dir", None, 0o755))
        entries.append((f"tool/{path}", "file", data, 0o644))
    return entries


def tool_image_in(namespace, name, options=None, files=None):
    """The started test tool's image, as tool_image() makes it, imported as `name` into containerd's
    `namespace` alone. Returns `name`."""
    archive, digest = oci_archive(name, tool_entries(options, files), list(TOOL_COMMAND))
    return import_archive(name, archive, digest, namespace)


def tool_image(options=None, labels=None, files=None, name=None):
    """The started test tool's image, doing what `options` say (tool_script); with `labels`, its
    configuration carries them, as an image naming its GPU backend does (area 7.6); with `files`,
    {path under /tool: bytes} (tool_files), it holds them too. Named by its content, so the same
    tool is one image, unless `name` is given: importing other content under a name already used
    replaces what the name points to, as rebuilding an image does (FS-904). Returns its name."""
    entries = tool_entries(options, files)
    key = [(p, k, v if k != "file" else hashlib.sha256(v).hexdigest(), m) for p, k, v, m in entries]
    key.append(json.dumps(labels or {}, sort_keys=True))
    tag = hashlib.sha256(repr(key).encode()).hexdigest()[:12]
    return ensure(name or f"docker.io/drome-test/mcptool:{tag}", entries, list(TOOL_COMMAND), labels)


def labelled_image(labels, name=None):
    """A program's image, as program_image() makes it, whose configuration carries `labels` (area
    7.6: an image naming its GPU backend and its probe). Named by its content unless `name` is given;
    importing other content under a name already used replaces what the name points to, as
    rebuilding an image does. Returns (name, its manifest digest)."""
    entries = base_entries()
    if name is None:
        tag = hashlib.sha256(json.dumps(labels, sort_keys=True).encode()).hexdigest()[:12]
        name = f"docker.io/drome-test/gpu-labelled:{tag}"
    ensure(name, entries, ["/bin/sh"], labels)
    return name, images()[name]


def remove(name):
    """Removes the image `name` from the namespace `drome`, if it is there; its content is left to
    containerd's garbage collection."""
    subprocess.run([sandbox.ctr(), "-n", sandbox.NAMESPACE, "images", "rm", name],
                   capture_output=True, text=True, timeout=60)
