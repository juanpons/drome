# SPDX-License-Identifier: Apache-2.0
"""The academia drome's suite runs: the image `tools/academia.pin` names, taken from the registry by
its digest (FUNCTIONAL-SPECS.md, FS-957 and FS-958; area 12.3).

- **The pin** is `tools/academia.pin`, lines of `key=value`, a line that begins with `#` being a
  comment; `DROME_ACADEMIA_PIN` names another file in its place, for tests alone (FS-958).
- **The image the suite runs** is `DROME_ACADEMIA_IMAGE` where it is set: another image, already
  in containerd's namespace `drome`, for a branch or a run by hand, and nothing is downloaded.
  Otherwise it is the pin's `image`, `academia:<version>@sha256:<digest>`, in the namespace
  `DROME_ACADEMIA_NAMESPACE`, or `drome` (the former for tests alone).
- **Taking academia** (take()): where the namespace holds no image of the pin's reference with the
  pin's digest, the pin's `registry` is fetched with `ctr content fetch`, which needs no account
  and unpacks nothing, its digest checked against the one `image` gives, and the image given
  `image`'s name in place of the registry's. A digest that differs, or an image that cannot be
  fetched, raises Stop, naming the pin's key and its values, and leaves no image of that reference
  in the namespace. One take at a time across the parallel workers, by a lock in the user's test
  cache (~/.cache/drome-test).
- **A registry on this host** (127.0.0.1 or localhost), as the tests' is, is spoken to over plain
  HTTP; any other over HTTPS.
- **When**: run_parallel.py takes academia before it starts any worker, and a Stop ends the run
  there, before any scenario runs. A behave run on its own takes it at the first scenario that
  asks for the academia image (support/academia.py, image()); a Stop then fails that scenario and
  every later one that asks, with nothing downloaded again.
- **No CUDA image** is taken or run: no runner has an NVIDIA GPU, and the pin's `cuda_` lines are
  for installing academia on a host that has one (FS-958, choice N).

    python test/support/academia_pin.py      take academia from the pin, as the suite does

Standard library only, as run_parallel.py, which runs it, is.
"""
import sys

if __name__ == "__main__":
    # Run as a script, its own folder comes first on the path, and support/types.py there would be
    # imported for Python's own `types`.
    del sys.path[0]

import os  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
from pathlib import Path  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PIN = ROOT / "tools" / "academia.pin"
KEYS = ("version", "image", "registry", "cuda_image", "cuda_registry")
NAMESPACE = "drome"
IMAGE_ENV = "DROME_ACADEMIA_IMAGE"
PIN_ENV = "DROME_ACADEMIA_PIN"
NAMESPACE_ENV = "DROME_ACADEMIA_NAMESPACE"
REF = re.compile(r"^(?P<name>[^@\s]+)@(?P<digest>sha256:[0-9a-f]{64})$")
LOCAL = ("127.0.0.1", "localhost")
PLATFORM = "linux/amd64"
FETCH_WAIT = 3600


class Stop(Exception):
    """A pin the suite cannot take academia from: the run stops, naming why."""


def pin_path():
    return Path(os.environ.get(PIN_ENV) or PIN)


def namespace():
    return os.environ.get(NAMESPACE_ENV) or NAMESPACE


def lines(path=None):
    """Every (key, value) of the pin, in order, a key that appears twice listed twice."""
    path = Path(path or pin_path())
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        raise Stop(f"the pin {path} cannot be read: {e}") from None
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep:
            raise Stop(f"line {n} of the pin {path} is not key=value: {line!r}")
        out.append((key.strip(), value.strip()))
    return out


def read(path=None):
    """The pin's keys and values: a key named twice, or one of KEYS missing, stops."""
    path = Path(path or pin_path())
    got = lines(path)
    keys = [k for k, _ in got]
    twice = sorted({k for k in keys if keys.count(k) > 1})
    missing = [k for k in KEYS if k not in keys]
    if twice or missing:
        raise Stop(f"the pin {path} names {', '.join(twice)} more than once" if twice else
                   f"the pin {path} names no {', '.join(missing)}")
    return dict(got)


def reference(ref):
    """(name, digest) of `<name>@sha256:<hex>`, or None."""
    m = REF.match(ref or "")
    return (m.group("name"), m.group("digest")) if m else None


def ctr(ns, *args, timeout=120, check=True):
    if shutil.which("ctr") is None:
        raise Stop("there is no ctr on this host to take academia's image with")
    r = subprocess.run(["ctr", "-n", ns, *args], capture_output=True, text=True, timeout=timeout)
    if check and r.returncode != 0:
        raise Stop(f"ctr -n {ns} {' '.join(args[:2])}: {(r.stderr or r.stdout).strip()[-500:]}")
    return r


def images(ns):
    """{ref: digest} of every image in the namespace `ns`."""
    out = {}
    for line in ctr(ns, "images", "ls").stdout.splitlines()[1:]:
        cols = line.split()
        if cols:
            out[cols[0]] = next((c for c in cols if c.startswith("sha256:")), "")
    return out


def found(name, listing):
    """[(ref, digest)] of the images of `listing` called `name`, or by a name ending in `/<name>`,
    as an import may qualify it."""
    return [(r, d) for r, d in listing.items() if r == name or r.endswith("/" + name)]


def held(name, digest, ns):
    return any(d == digest for _, d in found(name, images(ns)))


def remove(name, ns):
    for ref, _ in found(name, images(ns)):
        ctr(ns, "images", "rm", "--sync", ref, check=False)


def fetch(address, ns):
    """The image at `address`, `<host>/<path>:<tag>`, fetched into the namespace `ns` under that name,
    with nothing unpacked: its digest."""
    plain = ["--plain-http"] if address.split("/", 1)[0].split(":", 1)[0] in LOCAL else []
    try:
        r = ctr(ns, "content", "fetch", "--platform", PLATFORM, *plain, address, timeout=FETCH_WAIT,
                check=False)
    except subprocess.TimeoutExpired:
        raise Stop(f"registry: the pin gives {address}, which was not fetched within {FETCH_WAIT} s") from None
    got = images(ns).get(address)
    if r.returncode != 0 or not got:
        raise Stop(f"registry: the pin gives {address}, which cannot be fetched: "
                   f"{(r.stderr or r.stdout).strip()[-500:]}")
    return got


class locked:
    """One take at a time on this host, whoever takes it."""

    def __enter__(self):
        import fcntl
        self.f = open(cache() / "academia-pin.lock", "a")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        import fcntl
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


def cache():
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "drome-test"
    base.mkdir(parents=True, exist_ok=True)
    return base


def take(path=None, ns=None, say=None):
    """academia taken from the pin at `path` into the namespace `ns`, as FS-958 says: (the image's
    name, its digest, whether it was fetched). Raises Stop."""
    path = Path(path or pin_path())
    ns = ns or namespace()
    say = say or (lambda m: None)
    pin = read(path)
    ref = reference(pin["image"])
    if not ref:
        raise Stop(f"image: the pin gives {pin['image']!r}, which is no <name>@sha256:<digest>")
    name, digest = ref
    with locked():
        if held(name, digest, ns):
            return name, digest, False
        address = pin["registry"]
        try:
            say(f"fetching {address}")
            got = fetch(address, ns)
            if got != digest:
                raise Stop(f"image: the pin gives the digest {digest}, the image fetched from "
                           f"{address} has {got}")
            ctr(ns, "images", "tag", "--force", address, name)
            ctr(ns, "images", "rm", address)
        except Stop:
            for ref in (address, name):
                remove(ref, ns)
            raise
        return name, digest, True


def image_name():
    """The academia image's name the suite runs: DROME_ACADEMIA_IMAGE, or the pin's image without its
    digest."""
    given = os.environ.get(IMAGE_ENV)
    if given:
        return given
    ref = reference(read().get("image"))
    if not ref:
        raise Stop(f"image: the pin {pin_path()} gives no <name>@sha256:<digest>")
    return ref[0]


# One take per process: a later scenario reuses its result, or its Stop.
_TAKEN = {}


def ensure():
    """academia taken once in this process, unless DROME_ACADEMIA_IMAGE names another; raises Stop."""
    if os.environ.get(IMAGE_ENV):
        return
    key = (str(pin_path()), namespace())
    if key not in _TAKEN:
        try:
            _TAKEN[key] = take()
        except Stop as e:
            _TAKEN[key] = e
    if isinstance(_TAKEN[key], Stop):
        raise _TAKEN[key]


def main():
    if os.environ.get(IMAGE_ENV):
        print(f"academia: {os.environ[IMAGE_ENV]}, as {IMAGE_ENV} names it; nothing is downloaded")
        return 0
    try:
        name, digest, downloaded = take(say=lambda m: print(f"academia: {m}", flush=True))
    except Stop as e:
        print(f"academia: stopped: {e}", file=sys.stderr)
        return 1
    print(f"academia: {name}@{digest} in the namespace {namespace()}"
          + ("" if downloaded else ", already there: nothing downloaded"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
