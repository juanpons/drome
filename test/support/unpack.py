# SPDX-License-Identifier: Apache-2.0
"""fixes-9's support in area 1.2: an image is unpacked once on a host, and an unpack leaves nothing
behind (BEHAVIOUR-SPECS.md, 1.2, BS-532 and BS-533; FS-560; ARCHITECTURE.md, "drome's API, for
fixes-9"; issue #219).

- **An image imported without unpacking** is a program image of doubles/images.py with a marker
  of the scenario's own, so that its one layer, and so its chain, is on no other image and has
  never been unpacked on the host; it is imported into containerd's namespace `drome` with `ctr
  images import --no-unpack`, as a client other than drome would import it. Its chain is the
  layer's diff id. At the end of the scenario the image is removed and containerd's garbage
  collector run, which takes its layers with it.
- **An extraction** is a snapshot of the `overlayfs` snapshotter whose key begins `extract-`, as
  both containerd's own unpacker (`extract-<n>-<random> <chain>`) and drome's (`extract-drome
  <chain>`) name one. One "of this drome" carries its `drome.instance` label, which the test
  learns from the extraction a stop left (BS-533), drome naming its instance nowhere else.
- **"Throughout"** (FS-560): a thread lists the namespace's snapshots every SAMPLE seconds while
  the units start. The image's layer must, once committed, never be missing again, and keep the
  `Created` time it was first seen with; and no more than one extraction of it may ever appear.
  Between the three units that start one after another, and at the end, containerd's garbage
  collector is run (`ctr leases delete --sync` of a lease of the test's own), so that a layer
  nothing keeps is collected then, and the next unit would unpack it again.
- **The other drome's and the other tool's extractions** (BS-533) are prepared by the test with
  `ctr snapshots prepare`, which makes them roots of the garbage collector, each for a chain of
  its own that no image has: the other drome's keyed `extract-drome <chain>` and labelled with an
  instance and a run of its own, the other tool's keyed as containerd's unpacker keys one, and
  unlabelled. They are removed at the end of the scenario.
- **Two dromes on one host** (BS-854, FS-865, issue #327): a second drome of the same binary and
  flags, over a state and a socket of its own, started beside the scenario's and stopped with it;
  `to_second` makes it the world's drome, with what the scenario registered. What the first left of
  its unpack is removed at the end, since that drome never starts again to remove it. A unit of
  the second "has started" once `units(job)` gives one of the role `program` in a state containerd
  reports. The layer is "unpacked once" as above but for its extraction, which appears twice: the
  one the first drome left, and the second's own (`Watch.problems(extracted_once=False)`).
"""
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from hashlib import sha256

from doubles import images

NAMESPACE = "drome"
SNAPSHOTTER = "overlayfs"
SAMPLE = 0.1                  # seconds between two listings of the snapshots
LEFT_WAIT = 30.0              # how long an extraction may take to go once the units have ended
EXTRACT = "extract-"


def state(w):
    return w.sealed.setdefault("unpack", {})


def ctr(*args, timeout=60, check=True):
    if shutil.which("ctr") is None:
        raise AssertionError("the scenario cannot be set up: there is no ctr on this host")
    r = subprocess.run(["ctr", "-n", NAMESPACE, *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    if check and r.returncode != 0:
        raise AssertionError(f"ctr {' '.join(args[:3])}: {(r.stderr or r.stdout).strip()[-500:]}")
    return r


# --- snapshots


def parse_snapshots(listing):
    """{key: (parent, kind)} of `ctr snapshots ls`, whose columns are padded with spaces: a key of
    an extraction holds one space, "<prefix> <chain>"."""
    out = {}
    for line in listing.splitlines()[1:]:
        cols = line.split()
        if len(cols) < 2:
            continue
        kind = cols[-1]
        rest = cols[:-1]
        if rest[0].startswith(EXTRACT) and len(rest) >= 2:
            key, rest = f"{rest[0]} {rest[1]}", rest[2:]
        else:
            key, rest = rest[0], rest[1:]
        out[key] = (rest[0] if rest else "", kind)
    return out


def snapshots():
    return parse_snapshots(ctr("snapshots", "--snapshotter", SNAPSHOTTER, "ls").stdout)


def info(key):
    """`ctr snapshots info` of `key`: {"Kind", "Name", "Parent", "Labels", "Created", ...}, or None
    if there is no such snapshot."""
    r = ctr("snapshots", "--snapshotter", SNAPSHOTTER, "info", key, check=False)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def extractions_of(keys, chains):
    """The keys of extractions of any of `chains`."""
    return sorted(k for k in keys if k.startswith(EXTRACT) and k.rsplit(" ", 1)[-1] in chains)


def collect_garbage():
    """Runs containerd's garbage collector now: a lease of the test's own, deleted with --sync."""
    lease = f"drome-test-gc-{secrets.token_hex(4)}"
    ctr("leases", "create", "--id", lease)
    ctr("leases", "delete", "--sync", lease)


# --- the image


def import_unpacked_not(w):
    """A program image of the scenario's own, imported with no unpack: {"name", "digest",
    "chains"}. Removed, with what containerd keeps of it, when the scenario ends."""
    marker = f"unpack-{secrets.token_hex(8)}"
    try:
        entries = images.base_entries(marker)
    except images.Unavailable as e:
        raise AssertionError(f"a program's image cannot be built on this host: {e}") from None
    name = f"docker.io/drome-test/unpack:{marker}"
    archive, digest = images.oci_archive(name, entries, ["/bin/sh"])
    chain = "sha256:" + sha256(images.layer(entries)).hexdigest()
    if chain in snapshots():
        raise AssertionError(f"the scenario cannot be set up: the layer {chain} of a new image is "
                             "already unpacked")
    with tempfile.NamedTemporaryFile(suffix=".tar", delete=False) as f:
        f.write(archive)
    try:
        ctr("images", "import", "--no-unpack", f.name, timeout=120)
    finally:
        os.unlink(f.name)
    image = {"name": name, "digest": digest, "chains": [chain]}
    w.watchers.append(Removal(image))
    if chain in snapshots():
        raise AssertionError(f"ctr images import --no-unpack unpacked {name}: {chain} is there")
    state(w)["image"] = image
    return image


class Removal:
    """At the end of the scenario: the image removed, and what was kept for it collected; the
    extractions the test made removed."""

    def __init__(self, image=None, keys=()):
        self.image, self.keys = image, list(keys)

    def stop(self):
        try:
            for key in self.keys:
                ctr("snapshots", "--snapshotter", SNAPSHOTTER, "rm", key, check=False)
            if self.image:
                ctr("images", "rm", "--sync", self.image["name"], check=False)
                collect_garbage()
        except Exception:  # noqa: BLE001 - hygiene only
            pass


def the_image(w):
    image = state(w).get("image")
    if not image:
        raise AssertionError("no image was imported without unpacking before this step")
    return image


def node_spec(image):
    from support import programs
    return {"program": {"image": image["name"], "script": programs.done()}, "tools": []}


# --- watching the snapshots while units start


class Watch:
    """Lists the snapshots every SAMPLE seconds, from start() to stop(), noting for each of
    `chains` when its layer was committed and with what `Created`, whether it went missing after,
    and every extraction of it that appeared."""

    def __init__(self, chains):
        self.chains = set(chains)
        self.created = {}      # chain -> [Created, as each time it was seen appearing]
        self.missing = {}      # chain -> times it was missing once committed
        self.appeared = {}     # chain -> extraction keys, once per appearance
        self.errors = []
        self.samples = 0
        self._seen_extract = set()
        self._present = set()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        self._thread.join(10)

    def _run(self):
        while not self._stop.is_set():
            try:
                self.sample(snapshots())
            except Exception as e:  # noqa: BLE001 - kept, and said by the Then
                self.errors.append(f"{type(e).__name__}: {e}")
            self._stop.wait(SAMPLE)

    def sample(self, listing, info_of=info):
        self.samples += 1
        for chain in self.chains:
            if chain in listing and listing[chain][1] == "Committed":
                if chain not in self._present:
                    got = info_of(chain) or {}
                    self.created.setdefault(chain, []).append(got.get("Created"))
                    self._present.add(chain)
            elif chain in self._present:
                self._present.discard(chain)
                self.missing[chain] = self.missing.get(chain, 0) + 1
        now = set(extractions_of(listing, self.chains))
        for key in now - self._seen_extract:
            self.appeared.setdefault(key.rsplit(" ", 1)[-1], []).append(key)
        self._seen_extract = now

    def problems(self, at_end, extracted_once=True):
        """[] when each chain was unpacked once and kept: committed at the end with the Created it
        was first seen with, never missing after, and extracted no more than once. Without
        `extracted_once`, an extraction may appear again: one a drome that is gone left, and the
        one of the drome that took its unpack over (BS-854)."""
        out = [f"listing the snapshots failed: {e}" for e in self.errors[:3]]
        for chain in sorted(self.chains):
            end = at_end.get(chain)
            if not end:
                out.append(f"the layer {chain} is not unpacked at the end")
            seen = self.created.get(chain) or []
            if len(seen) > 1 or self.missing.get(chain):
                out.append(f"the layer {chain} went missing {self.missing.get(chain, 0)} times once "
                           f"unpacked, and was unpacked again: created {seen}")
            elif end and seen and end.get("Created") != seen[0]:
                out.append(f"the layer {chain} was unpacked again: created {seen[0]}, and at the "
                           f"end {end.get('Created')}")
            if extracted_once and len(self.appeared.get(chain) or []) > 1:
                out.append(f"the layer {chain} was extracted {len(self.appeared[chain])} times: "
                           f"{self.appeared[chain]}")
        return out


# --- other extractions (BS-533)


def other_extractions(w):
    """An extraction of another drome and one of another tool, each of a chain of its own: their
    keys, removed at the end of the scenario."""
    other_drome = f"{EXTRACT}drome sha256:{secrets.token_hex(32)}"
    other_tool = f"{EXTRACT}{time.time_ns()}-{secrets.token_hex(3)} sha256:{secrets.token_hex(32)}"
    w.watchers.append(Removal(keys=[other_drome, other_tool]))
    for key in (other_drome, other_tool):
        ctr("snapshots", "--snapshotter", SNAPSHOTTER, "prepare", key)
    ctr("snapshots", "--snapshotter", SNAPSHOTTER, "label", other_drome,
        f"drome.instance={secrets.token_hex(8)}", f"drome.run={secrets.token_hex(8)}")
    state(w)["others"] = {"another drome": other_drome, "another tool": other_tool}
    return state(w)["others"]


def extractions_of_instance(instance):
    """The keys of every extraction labelled with the drome `instance`."""
    return sorted(k for k in snapshots() if k.startswith(EXTRACT)
                  and ((info(k) or {}).get("Labels") or {}).get("drome.instance") == instance)


# --- two dromes on one host (BS-854)

SECOND_JOB, SECOND_NODE = "u-second", "un-second"


def start_second(w):
    """A second drome on the host, beside the scenario's: the same binary and flags, over a state
    and a socket of its own, writing to the same log file, so that the scenario's kept log holds
    both. It is waited for until it answers. Both dromes are stopped, and what the first left of
    its unpack removed, when the scenario ends, before the image is."""
    from support.client import Api
    from support.process import Drome

    first = w.drome
    state_dir = w.tmp / "state-2"
    state_dir.mkdir()
    second = Drome(state_dir, w.tmp / "api-2.sock", first.log_path, bin=first.bin)
    second.base, second.extra, second.env = list(first.base), list(first.extra), dict(first.env)
    s = state(w)
    s["dromes"] = {"first": first, "second": second}
    w.watchers.insert(0, TwoDromes(w, first, second))
    second.start()
    api = Api(second.socket)

    def build():
        try:
            return api.raw.build()
        except api.drome.NotReachable:
            raise
        except Exception as e:  # noqa: BLE001 - an answer, though not a good one
            return e
    got = second.wait_answer(build, api.drome.NotReachable)
    if isinstance(got, Exception):
        raise AssertionError(f"the second drome's first answer was {type(got).__name__}: {got}")
    return second


class TwoDromes:
    """At the end of the scenario: both dromes stopped, then the extractions of the image that
    are left removed, which the first drome's own start would have removed (FS-560) had it
    started again."""

    def __init__(self, w, first, second):
        self.w, self.first, self.second = w, first, second

    def stop(self):
        for d in (self.second, self.first):
            try:
                d.stop()
            except Exception:  # noqa: BLE001 - hygiene only
                pass
        try:
            image = state(self.w).get("image") or {}
            for key in extractions_of(snapshots(), set(image.get("chains") or [])):
                ctr("snapshots", "--snapshotter", SNAPSHOTTER, "rm", key, check=False)
        except Exception:  # noqa: BLE001 - hygiene only
            pass


def dromes(w):
    got = state(w).get("dromes")
    if not got:
        raise AssertionError("the scenario started no second drome before this step")
    return got


def to_second(w):
    """The world's drome becomes the second: every Tool, Model, Policy and Check the scenario
    registered with the first is registered with it too, as for the release build
    (World.switch_to_release). The first drome's job keeps its id under "first"."""
    from support.world import BASE_CHANNEL

    s = state(w)
    d = dromes(w)
    if w.drome is d["second"]:
        return
    s["first"] = {"job": w.job_id}
    if not d["second"].alive():
        raise d["second"].not_reachable("the second drome is not running")
    w.drome, w._api, w.job_id = d["second"], None, None
    w.channel_registered = False
    w.held_jobs = set()
    replay = [m for m in w.applied if m["metadata"]["name"] != BASE_CHANNEL]
    w.applied = []
    if replay:
        w.apply(replay)


def program_units(w, job):
    """The units of the role `program` the world's drome started for `job`: those units(job) gives
    in a state containerd reports, `running`, `stopped` or `removed`."""
    return [u for u in w.units(job) if u.get("role") == "program"
            and u.get("state") in ("running", "stopped", "removed")]


def left_by(instance, chains):
    """The extractions of `chains` that carry the drome `instance`."""
    return [k for k in extractions_of(snapshots(), set(chains))
            if ((info(k) or {}).get("Labels") or {}).get("drome.instance") == instance]
