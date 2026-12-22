# SPDX-License-Identifier: Apache-2.0
"""Self-test of area 7.6's support (support/gpu_probes.py) and of the labelled test images
(doubles/images.py), on their own, before any step relies on them.

    python -m unittest discover -s test/support -t test -p test_gpu_probes.py -v

Nothing here needs drome. One test imports labelled images into containerd, rebuilds one under the
same name and removes it, and is skipped unless DROME_SELFTEST_CONTAINERD is set where ctr reaches
containerd.
"""
import io
import json
import os
import shutil
import sys
import tarfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from doubles import images  # noqa: E402
from support import gpu_probes as gp  # noqa: E402

FACTS = {"driver": "xe", "kernel": "6.8.0-test", "vendor": "0x8086", "device": "0x7d55"}
DIGEST = "sha256:" + "a" * 64


def config_of(archive):
    t = tarfile.open(fileobj=io.BytesIO(archive))
    files = {m.name: t.extractfile(m).read() for m in t.getmembers()}
    index = json.loads(files["index.json"])
    manifest = json.loads(files["blobs/sha256/" + index["manifests"][0]["digest"].split(":")[1]])
    return json.loads(files["blobs/sha256/" + manifest["config"]["digest"].split(":")[1]])


class LabelledArchiveTest(unittest.TestCase):
    ENTRIES = [("bin", "dir", None, 0o755), ("bin/x", "file", b"x", 0o755)]

    def test_labels_are_in_the_configuration(self):
        labels = gp.labels_of(gp.PROBES["probe-ok"])
        archive, _ = images.oci_archive("n:1", self.ENTRIES, ["/bin/sh"], labels)
        got = config_of(archive)["config"]["Labels"]
        self.assertEqual(got, labels)
        self.assertEqual(json.loads(got[gp.LABEL_PROBE]), ["/bin/sh", "-c", "exit 0"])
        self.assertEqual((got[gp.LABEL_BACKEND], got[gp.LABEL_USERSPACE]), ("test", "test 1.0"))

    def test_no_labels_leaves_the_image_as_it_was(self):
        a, da = images.oci_archive("n:1", self.ENTRIES, ["/bin/sh"])
        b, db = images.oci_archive("n:1", self.ENTRIES, ["/bin/sh"], None)
        self.assertEqual((a, da), (b, db))
        self.assertNotIn("Labels", config_of(a)["config"])

    def test_another_probe_is_another_digest(self):
        _, ok = images.oci_archive("n:1", self.ENTRIES, ["/bin/sh"], gp.labels_of(gp.PROBES["probe-ok"]))
        _, bad = images.oci_archive("n:1", self.ENTRIES, ["/bin/sh"], gp.labels_of(gp.PROBES["probe-bad"]))
        self.assertNotEqual(ok, bad)

    def test_the_name_is_not_in_the_manifest(self):
        """A rebuilt image's new digest comes from its new content, not from its name."""
        _, a = images.oci_archive("a:1", self.ENTRIES, ["/bin/sh"], {"k": "v"})
        _, b = images.oci_archive("b:1", self.ENTRIES, ["/bin/sh"], {"k": "v"})
        self.assertEqual(a, b)


class FactsTest(unittest.TestCase):
    def test_facts_shown(self):
        self.assertEqual(gp.facts_problems({"facts": dict(FACTS)}, FACTS), [])
        self.assertEqual(len(gp.facts_problems({"facts": dict(FACTS, kernel="x")}, FACTS)), 1)
        self.assertEqual(gp.facts_problems({"kind": "g1"}, FACTS), ["it shows no facts: {'kind': 'g1'}"])

    def test_nulls_must_be_there_and_null(self):
        nulls = dict.fromkeys(gp.FACT_KEYS)
        self.assertEqual(gp.facts_problems({"facts": dict(nulls)}, nulls), [])
        self.assertEqual(len(gp.facts_problems({"facts": {"driver": None}}, nulls)), 3)

    def test_inventory_declares_g1_then_g2(self):
        s = {"second": False}
        self.assertEqual([g["kind"] for g in gp.inventory(s)["gpus"]], ["g1"])
        s["second"] = True
        got = gp.inventory(s)["gpus"]
        self.assertEqual([g["kind"] for g in got], ["g1", "g2"])
        self.assertEqual(got[1]["devices"], got[0]["devices"])
        self.assertEqual(gp.facts_doc({"facts": FACTS}), {"g1": FACTS})

    def test_gpu_of(self):
        hosts = [{"name": "h1", "gpus": [{"kind": "g1", "facts": FACTS}, {"kind": "g2"}]}]
        self.assertEqual(gp.gpu_of(hosts, "g2"), {"kind": "g2"})
        with self.assertRaises(AssertionError):
            gp.gpu_of(hosts, "g3")
        with self.assertRaises(AssertionError):
            gp.gpu_of([{"name": "h2"}], "g1")


class ProbesTest(unittest.TestCase):
    P = {"probe": "p1", "image": DIGEST, "facts": dict(FACTS), "result": "passed", "backend": "test",
         "userspace": "test 1.0"}

    def test_of_pair_is_the_digest_and_all_four_facts(self):
        found = [self.P, dict(self.P, probe="p2", facts=dict(FACTS, kernel="6.8.0-test2"))]
        self.assertEqual([p["probe"] for p in gp.of_pair(found, DIGEST, FACTS)], ["p1"])
        self.assertEqual(gp.of_pair(found, "sha256:" + "b" * 64, FACTS), [])

    def test_probe_problems(self):
        self.assertEqual(gp.probe_problems(self.P, DIGEST, FACTS, "passed", "test", "test 1.0"), [])
        self.assertEqual(len(gp.probe_problems(self.P, DIGEST, FACTS, "failed", "xpu", "test 1.0")), 2)

    def test_reasons_name_the_image_by_name_or_digest(self):
        ref = "docker.io/drome-test/gpu-labelled:abc"
        text = f"gpu-probe-failed: {DIGEST} on xe 6.8.0-test 0x8086:0x7d55: exited 1"
        self.assertEqual(gp.missing_names(text, ref, DIGEST, ["xe", "6.8.0-test", "0x8086:0x7d55"]), [])
        self.assertEqual(gp.missing_names(f"{ref} on xe", ref, DIGEST, ["xe"]), [])
        self.assertEqual(gp.missing_names("on xe", ref, DIGEST, ["xe", "5 s"])[1:], ["5 s"])
        self.assertEqual(gp.reason_text({"reason": "timed out after 5 s"}), '"timed out after 5 s"')


@unittest.skipUnless(shutil.which("ctr") and os.environ.get("DROME_SELFTEST_CONTAINERD") == "1",
                     "set DROME_SELFTEST_CONTAINERD=1 where ctr reaches containerd")
class ContainerdTest(unittest.TestCase):
    def test_import_rebuild_and_remove(self):
        name = f"docker.io/drome-test/gpu-selftest-{os.getpid()}:1"
        self.addCleanup(images.remove, name)
        ref, first = images.labelled_image(gp.labels_of(gp.PROBES["probe-bad"]), name)
        self.assertEqual((ref, images.images().get(name)), (name, first))
        _, again = images.labelled_image(gp.labels_of(gp.PROBES["probe-bad"]), name)
        self.assertEqual(again, first)
        _, rebuilt = images.labelled_image(gp.labels_of(gp.PROBES["probe-ok"]), name)
        self.assertNotEqual(rebuilt, first)
        self.assertEqual(images.images().get(name), rebuilt)
        images.remove(name)
        self.assertNotIn(name, images.images())

    def test_a_name_of_its_content(self):
        ref, digest = images.labelled_image({gp.LABEL_PROBE: "not json"})
        self.assertTrue(ref.startswith("docker.io/drome-test/gpu-labelled:"))
        self.assertEqual(images.images().get(ref), digest)


if __name__ == "__main__":
    unittest.main()
