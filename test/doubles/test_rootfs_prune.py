# SPDX-License-Identifier: Apache-2.0
"""Self-test of doubles/rootfs.py's cache (issue #309): an entry whose image containerd no longer holds
is removed when another entry is made, unless it is in use or being made; entries of images still
held stay.

    cd test && python -m unittest discover -s doubles -t . -p test_rootfs_prune.py -v

Nothing here runs ctr. Locks are flock's, so this needs a POSIX host.

Nothing here may reach the user's real cache (REAL, rootfs.CACHE as the module set it): the first
version of prune() took it as a default argument bound at import, so that two tests patching CACHE
pruned the real one on drome-ci (issue #309's PR). So every test patches CACHE to a folder of its
own; rootfs.remove refuses any path under REAL while these tests run; and once they have ended,
the real cache's entries and their configs are what they were before (read, never written).
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from doubles import rootfs  # noqa: E402

POSIX = hasattr(os, "getuid")
REAL = Path(rootfs.CACHE).resolve()
_guards = []
_before = {}


def real_state():
    """The real cache's names, and which entries have their config: read only."""
    if not REAL.is_dir():
        return set()
    return {p.name for p in REAL.iterdir()}


def guarded_remove(path, _remove=rootfs.remove):
    p = Path(path).resolve()
    if p == REAL or REAL in p.parents:
        raise AssertionError(f"a test reached the real cache: rootfs.remove({path})")
    return _remove(path)


def setUpModule():
    _before["names"] = real_state()
    g = mock.patch.object(rootfs, "remove", guarded_remove)
    g.start()
    _guards.append(g)


def tearDownModule():
    for g in _guards:
        g.stop()
    after = real_state()
    if after != _before.get("names"):
        raise AssertionError(f"the real cache {REAL} changed while these tests ran: gone "
                             f"{sorted(_before['names'] - after)}, new {sorted(after - _before['names'])}")
OLD = ("docker.io/library/academia:0.7.0", "sha256:" + "a" * 64)
NEW = ("docker.io/library/academia:0.7.0", "sha256:" + "b" * 64)
OTHER = ("docker.io/library/academia:0.6.0", "sha256:" + "c" * 64)

LISTING = ("REF                              TYPE                                       DIGEST       SIZE PLATFORMS LABELS\n"
           f"{NEW[0]} application/vnd.oci.image.index.v1+json {NEW[1]} 7.8 GiB linux/amd64 -\n"
           f"{OTHER[0]} application/vnd.oci.image.index.v1+json {OTHER[1]} 5.8 GiB linux/amd64 -\n")


def entry(cache, ref, digest, done=True):
    key = rootfs.key_of(ref, digest)
    (cache / key / "usr" / "bin").mkdir(parents=True)
    f = cache / key / "usr" / "bin" / "x"
    f.write_text("x")
    f.chmod(0o444)
    (cache / key / "usr" / "bin").chmod(0o555)
    if done:
        (cache / f"{key}.json").write_text("{}")
    (cache / f"{key}.lock").write_text("")
    return key


@unittest.skipUnless(POSIX, "flock needs a POSIX host")
class PruneTest(unittest.TestCase):
    def setUp(self):
        self.cache = Path(tempfile.mkdtemp())
        self.addCleanup(rootfs.remove, self.cache)
        # Every test's cache is its own: nothing here may reach the user's real one.
        patch = mock.patch.object(rootfs, "CACHE", self.cache)
        patch.start()
        self.addCleanup(patch.stop)
        self.assertEqual(rootfs.CACHE, self.cache)

    def test_the_real_cache_is_out_of_reach(self):
        """The guard holds: removing anything under the real cache fails before touching it."""
        self.assertNotEqual(rootfs.CACHE, REAL)
        for path in (REAL, REAL / ("0" * 24)):
            with self.assertRaises(AssertionError):
                rootfs.remove(path)

    def test_mount_points_are_the_tests_users(self):
        """A bind's mount point the image lacks is made by the tests' user, folder or file."""
        root = self.cache / "root"
        (root / "etc").mkdir(parents=True)
        (root / "etc" / "resolv.conf").write_text("")
        src_dir, src_file = self.cache / "out", self.cache / "model.tar"
        src_dir.mkdir()
        src_file.write_text("m")
        rootfs.mount_points(root, [(str(src_dir), "/work/out", False), (str(src_file), "/work/in/model.tar", True),
                                   ("/etc/resolv.conf", "/etc/resolv.conf", True)])
        self.assertTrue((root / "work" / "out").is_dir())
        self.assertTrue((root / "work" / "in" / "model.tar").is_file())
        self.assertEqual((root / "work" / "in" / "model.tar").stat().st_uid, os.getuid())
        self.assertEqual((root / "etc" / "resolv.conf").read_text(), "")

    def test_the_keys_held(self):
        self.assertEqual(rootfs.held_keys(LISTING), {rootfs.key_of(*NEW), rootfs.key_of(*OTHER)})
        self.assertEqual(rootfs.held_keys("REF TYPE DIGEST\n"), set())

    def test_an_unheld_entry_goes_and_held_ones_stay(self):
        old, new, other = (entry(self.cache, *i) for i in (OLD, NEW, OTHER))
        (self.cache / "export-123").mkdir()
        self.assertEqual(rootfs.entries(self.cache), {old, new, other})
        self.assertEqual(rootfs.prune(rootfs.held_keys(LISTING), self.cache), [old])
        self.assertFalse((self.cache / old).exists())
        self.assertFalse((self.cache / f"{old}.json").exists())
        for k in (new, other):
            self.assertTrue((self.cache / k / "usr" / "bin" / "x").is_file())
            self.assertTrue((self.cache / f"{k}.json").is_file())
        self.assertTrue((self.cache / "export-123").is_dir())

    def test_an_entry_in_use_stays(self):
        old = entry(self.cache, *OLD)
        holder = subprocess.Popen(
            [sys.executable, "-c", "import fcntl, sys; f = open(sys.argv[1], 'a'); "
             "fcntl.flock(f, fcntl.LOCK_SH); print('held', flush=True); sys.stdin.read()",
             str(self.cache / f"{old}.lock")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(holder.wait)
        self.addCleanup(holder.stdin.close)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        self.assertEqual(rootfs.prune(set(), self.cache), [])
        self.assertTrue((self.cache / f"{old}.json").is_file())
        holder.stdin.close()
        holder.wait()
        self.assertEqual(rootfs.prune(set(), self.cache), [old])

    def test_nothing_goes_when_containerd_cannot_say(self):
        old = entry(self.cache, *OLD)
        with mock.patch.object(rootfs, "CACHE", self.cache), \
                mock.patch.object(rootfs, "ctr", side_effect=rootfs.Failed("no containerd")):
            self.assertEqual(rootfs.prune_unheld(), [])
        empty = mock.Mock(stdout="REF TYPE DIGEST SIZE PLATFORMS LABELS\n")
        with mock.patch.object(rootfs, "CACHE", self.cache), mock.patch.object(rootfs, "ctr", return_value=empty):
            self.assertEqual(rootfs.prune_unheld(), [])
        self.assertTrue((self.cache / old).is_dir())

    def test_the_cache_is_read_when_pruning(self):
        """CACHE patched after the module loaded is the one pruned: no default holds the real one."""
        old = entry(self.cache, *OLD)
        with mock.patch.object(rootfs, "CACHE", self.cache):
            self.assertEqual(rootfs.entries(), {old})
            self.assertEqual(rootfs.prune(set()), [old])

    def test_making_an_entry_removes_the_rebuilt_images(self):
        old, other = entry(self.cache, *OLD), entry(self.cache, *OTHER)
        listing = mock.Mock(stdout=LISTING)

        def ctr(*args, **kw):
            if args[:2] == ("images", "ls"):
                return listing
            raise rootfs.Failed("export stops the test here")
        with mock.patch.object(rootfs, "CACHE", self.cache), mock.patch.object(rootfs, "ctr", side_effect=ctr):
            with self.assertRaises(rootfs.Failed):
                rootfs.ensure(*NEW)
        self.assertFalse((self.cache / old).exists())
        self.assertTrue((self.cache / other).is_dir())


if __name__ == "__main__":
    unittest.main()
