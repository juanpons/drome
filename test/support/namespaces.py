# SPDX-License-Identifier: Apache-2.0
"""A containerd namespace of a scenario's own, beside `drome` (area 10.7, BS-947; FS-954): where an
author who keeps an image out of `drome` has it, and what `drome tool check --namespace` is given.

- `Namespace()` names one no other scenario has. containerd makes a namespace at the first thing
  put in it, so there is nothing to create.
- `held()` is what the namespace holds that a check could leave there: its containers, its tasks,
  its snapshots and its leases, each by its name. An image's own layers are snapshots too, unpacked
  as `ctr` imports it, so a step reads `held()` before the check and after it, and what is new is
  the check's (`added`).
- `stop()` removes the namespace and all it holds, and nothing outside it; a scenario appends the
  namespace to World.listeners, which are stopped once drome is. containerd refuses to remove a
  namespace that is not empty, and collects an image's content and layers only after the image is
  gone, so it is tried until they are.

Every command here names the scenario's own namespace, so none of them can touch `drome`.
"""
import subprocess
import sys
import time

from doubles import sandbox
from support import programs

SNAPSHOTTER = "overlayfs"   # the one drome uses, and ctr's own default
KINDS = ("containers", "tasks", "snapshots", "leases")
EMPTY_WAIT = 30.0


def rows(text):
    """The first column of each line of a `ctr … ls` table, its header left out."""
    return [line.split()[0] for line in text.splitlines()[1:] if line.split()]


def added(before, after):
    """{kind: names} of what `after` holds and `before` did not, for the kinds that have any."""
    new = {kind: sorted(set(after[kind]) - set(before[kind])) for kind in KINDS}
    return {kind: names for kind, names in new.items() if names}


class Namespace:
    def __init__(self):
        # Neither name holds "drome", so that a message naming the namespace `drome` is told from
        # one that only names these (BS-947).
        nonce = programs.nonce()
        self.name = f"bs-947-{nonce}"
        self.image = f"docker.io/bs-947/conforming-{nonce}:1"

    def run(self, *args):
        return subprocess.run([sandbox.ctr(), "-n", self.name, *args], capture_output=True, text=True,
                              timeout=60)

    def ctr(self, *args):
        r = self.run(*args)
        if r.returncode != 0:
            raise AssertionError(f"ctr -n {self.name} {' '.join(args)} failed: {r.stderr.strip()[-500:]}")
        return r.stdout

    def list(self, kind):
        if kind == "snapshots":
            return rows(self.ctr("snapshots", "--snapshotter", SNAPSHOTTER, "ls"))
        return rows(self.ctr(kind, "ls"))

    def held(self):
        return {kind: self.list(kind) for kind in KINDS}

    def exists(self):
        return self.name in rows(self.ctr("namespaces", "ls"))

    def stop(self):
        """Removes the namespace and all it holds. What is left of it, if anything, is written to
        standard error: nothing of the scenario depends on it."""
        try:
            self.remove()
        except Exception as e:  # noqa: BLE001 - hygiene only
            print(f"the containerd namespace {self.name} could not be removed: {e}", file=sys.stderr)

    def remove(self):
        if not self.exists():
            return
        for task in self.list("tasks"):
            self.run("tasks", "rm", "--force", task)
        for container in self.list("containers"):
            self.run("containers", "rm", container)   # its snapshot with it
        for lease in self.list("leases"):
            self.run("leases", "rm", lease)
        for image in self.ctr("images", "ls", "-q").split():
            self.run("images", "rm", "--sync", image)
        deadline = time.time() + EMPTY_WAIT
        while True:
            # A snapshot another is made on is refused until that one is gone: hence each time round.
            for snapshot in self.list("snapshots"):
                self.run("snapshots", "--snapshotter", SNAPSHOTTER, "rm", snapshot)
            for blob in self.ctr("content", "ls", "-q").split():
                self.run("content", "rm", blob)
            r = self.run("namespaces", "rm", self.name)
            if not self.exists():
                return
            if time.time() >= deadline:
                raise AssertionError(f"it is still there after {EMPTY_WAIT:.0f} s: {r.stderr.strip()[-300:]}; "
                                     f"it holds {self.held()}")
            time.sleep(0.5)
