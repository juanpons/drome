# SPDX-License-Identifier: Apache-2.0
"""Self-test of area 7.7's support (support/gpu_backends.py) and of the test images it adds to area
7.6's (support/gpu_probes.py): what each probe writes, the refusal's words, and the reading of a
distribution's version from a virtual environment's dist-info."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import gpu_backends as gb  # noqa: E402
from support import gpu_probes as gp  # noqa: E402


def last_line(probe):
    """The last line `probe`'s shell command writes, as drome reads the probe's output."""
    if probe[:2] != ["/bin/sh", "-c"]:
        raise AssertionError(f"{probe} is not a shell command")
    out = subprocess.run(["sh", "-c", probe[2]], capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line.strip()][-1]


class TestImages(unittest.TestCase):
    def test_labels(self):
        for name, backend in (("backend-other", "other"), ("probe-facts", "test"), ("probe-facts-bad", "test")):
            labels = gp.labels_of(gp.OTHERS[name][1], gp.OTHERS[name][0])
            self.assertEqual(labels[gp.LABEL_BACKEND], backend)
            self.assertEqual(json.loads(labels[gp.LABEL_PROBE]), gp.OTHERS[name][1])

    @unittest.skipIf(sys.platform == "win32", "the probes are shell commands of drome's host")
    def test_what_the_probes_write(self):
        self.assertEqual(json.loads(last_line(gp.OTHERS["probe-facts"][1])),
                         {"facts": {"driver": "610.74", "capability": "7.5"}})
        self.assertEqual(json.loads(last_line(gp.OTHERS["probe-facts-bad"][1])), {"facts": 7})

    def test_a_gpu_declares_beside_its_devices(self):
        s = {"declares": {gp.KIND: {"libraries": ["/x"], "backend": "test"}}}
        self.assertEqual(gp.gpu_doc(s, gp.KIND, ["/dev/a"]),
                         {"kind": gp.KIND, "devices": ["/dev/a"], "libraries": ["/x"], "backend": "test"})
        self.assertEqual(gp.gpu_doc(s, gp.KIND2, ["/dev/a"]), {"kind": gp.KIND2, "devices": ["/dev/a"]})


class TestRefusal(unittest.TestCase):
    def test_backends_are_words_once_the_image_is_out(self):
        ref, digest = "docker.io/drome-test/gpu-labelled:abc", "sha256:" + "1" * 64
        text = (f"gpu-backend-mismatch: n1 runs {ref} ({digest}), whose backend is other, on GPUs of "
                f"the kind g1, whose backend is test")
        rest = gb.without_image(text, ref, digest)
        self.assertTrue(gb.word_in("other", rest) and gb.word_in("test", rest))
        named_only_in_ref = gb.without_image(f"n1 runs {ref}, whose backend is other", ref, digest)
        self.assertFalse(gb.word_in("test", named_only_in_ref))


if __name__ == "__main__":
    unittest.main()
