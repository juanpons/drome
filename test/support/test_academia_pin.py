# SPDX-License-Identifier: Apache-2.0
"""Self-test of area 12.3's support (support/academia_pin.py, support/pins.py) and of small-image's
fixture, on their own, before any step relies on them.

    python -m unittest discover -s test/support -t test -p test_academia_pin.py -v

Nothing here needs drome. The tests that take small-image into a namespace of their own run only
where DROME_SELFTEST_CONTAINERD is set and the host has ctr; they remove the namespace after.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import academia_pin as pin  # noqa: E402
from support import pins  # noqa: E402

DIGEST = "sha256:" + "a" * 64
# Paths of the search and import tests, built here, never written whole: BS-954 searches test/.
FOLDER = "/".join(("code", "academia"))
BUILD = "/".join(("academia", "build.py"))


class PinRead(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pin-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write(self, text):
        p = self.tmp / "academia.pin"
        p.write_text(text, encoding="utf-8")
        return p

    def test_the_pin_drome_keeps_names_each_key_once(self):
        got = pin.read()
        self.assertEqual(sorted(got), sorted(pin.KEYS))
        name, digest = pin.reference(got["image"])
        self.assertEqual(name, f"academia:{got['version']}")
        self.assertTrue(digest.startswith("sha256:"))

    def test_comments_and_blank_lines_are_skipped(self):
        text = "# a comment\n\n" + "".join(f"{k}=v-{k}\n" for k in pin.KEYS)
        self.assertEqual(pin.read(self.write(text))["registry"], "v-registry")

    def test_a_key_twice_or_missing_stops(self):
        with self.assertRaises(pin.Stop):
            pin.read(self.write("".join(f"{k}=x\n" for k in pin.KEYS) + "version=y\n"))
        with self.assertRaises(pin.Stop) as e:
            pin.read(self.write("version=1\n"))
        self.assertIn("image", str(e.exception))

    def test_a_reference(self):
        self.assertEqual(pin.reference(f"academia:0.10.0@{DIGEST}"), ("academia:0.10.0", DIGEST))
        self.assertIsNone(pin.reference("academia:0.10.0"))
        self.assertIsNone(pin.reference("academia@sha256:abc"))

    def test_an_image_found_by_its_name_or_qualified(self):
        listing = {"docker.io/library/small-image:1": DIGEST, "other:1": "sha256:" + "b" * 64}
        self.assertEqual(pin.found("small-image:1", listing), [("docker.io/library/small-image:1", DIGEST)])
        self.assertEqual(pin.found("small-image:2", listing), [])

    def test_the_override_names_the_image(self):
        old = os.environ.get(pin.IMAGE_ENV)
        os.environ[pin.IMAGE_ENV] = "academia:branch"
        try:
            self.assertEqual(pin.image_name(), "academia:branch")
        finally:
            if old is None:
                os.environ.pop(pin.IMAGE_ENV)
            else:
                os.environ[pin.IMAGE_ENV] = old


class Script(unittest.TestCase):
    def test_it_runs_where_nothing_has_imported_types_before_it(self):
        # -S: without site-packages, whose .pth files may import Python's own `types` first.
        env = dict(os.environ, **{pin.IMAGE_ENV: "academia:branch"})
        r = subprocess.run([sys.executable, "-S", str(Path(pin.__file__))], env=env, capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("academia:branch", r.stdout)


class SmallImage(unittest.TestCase):
    def test_the_fixture_is_what_its_script_makes(self):
        facts = pins.small_facts()
        self.assertEqual(facts["name"], "small-image:1")
        data = (pins.FIXTURES / "small-image.tar").read_bytes()
        import hashlib
        self.assertEqual(hashlib.sha256(data).hexdigest(), facts["sha256"])

    def test_served_and_counted(self):
        served = pins.Served(pins.FIXTURES / "small-image.tar")
        self.addCleanup(served.stop)
        import hashlib
        import json
        facts = pins.small_facts()
        base = f"http://{served.host}/v2/small-image"
        with urllib.request.urlopen(f"{base}/manifests/1", timeout=10) as r:
            body = r.read()
        self.assertEqual("sha256:" + hashlib.sha256(body).hexdigest(), facts["digest"])
        layer = json.loads(body)["layers"][0]
        with urllib.request.urlopen(f"{base}/blobs/{layer['digest']}", timeout=10) as r:
            self.assertEqual("sha256:" + hashlib.sha256(r.read()).hexdigest(), layer["digest"])
        self.assertEqual(served.gets, 2)
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(f"http://{served.host}/v2/no-small-image/manifests/1", timeout=10)


class Repository(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="repo-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_naming_leaves_out_the_folders_and_the_features(self):
        files = {"code/a.py": f"load {FOLDER} here", "test/examples/x.md": FOLDER,
                 "test/features/12.3.feature": FOLDER, "tools/t.sh": BUILD,
                 "test/s.py": "nothing"}
        for rel, text in files.items():
            (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / rel).write_text(text, encoding="utf-8")
        got = pins.naming(sorted(files), ["code/", "test/", "tools/"], ["test/examples/", "test/use-cases/", "test/features/"],
                          [FOLDER, BUILD], root=self.tmp)
        self.assertEqual(got, {"code/a.py": [FOLDER], "tools/t.sh": [BUILD]})

    def test_imports_of_the_folder_and_the_standard_library_pass(self):
        vm = self.tmp / "code" / "vm"
        vm.mkdir(parents=True)
        (vm / "driver.py").write_text("import json\n", encoding="utf-8")
        (vm / "build.py").write_text("import os\nimport driver\nfrom pathlib import Path\n"
                                     "import importlib.util\nHERE = Path(__file__).resolve().parent\n"
                                     "s = importlib.util.spec_from_file_location('d', HERE / 'driver.py')\n",
                                     encoding="utf-8")
        self.assertEqual(pins.foreign_imports(vm), [])

    def test_a_module_loaded_from_outside_the_folder_or_a_package_is_named(self):
        vm = self.tmp / "code" / "vm"
        vm.mkdir(parents=True)
        (vm / "build.py").write_text("import yaml\nfrom pathlib import Path\nimport importlib.util\n"
                                     "HERE = Path(__file__).resolve().parent\n"
                                     "s = importlib.util.spec_from_file_location('a', HERE.parent / 'academia' / 'build.py')\n"
                                     "t = importlib.util.spec_from_file_location('b', some_path())\n",
                                     encoding="utf-8")
        got = pins.foreign_imports(vm)
        self.assertEqual(len(got), 3, got)
        self.assertIn(("code/vm/build.py", "yaml"), got)
        self.assertTrue(any(BUILD in m for _, m in got), got)

    def test_the_repository_today_names_its_files(self):
        files = pins.repository_files()
        self.assertIn("tools/academia.pin", files)


class Lock(unittest.TestCase):
    """The scenario's repository and the lock run on it, with a stand-in World."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lock-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

        class W:
            proj = {}
        self.w = W()
        self.w.tmp = self.tmp

    @unittest.skipIf(shutil.which("git") is None, "no git")
    def test_the_bump_alone_passes_and_more_fails(self):
        pins.pull_request(self.w, "academia/0.10.1", ["tools/academia.pin"])
        self.assertEqual(pins.lock_checks(self.w)["status"], 0)
        pins.pull_request(self.w, "build/x", ["tools/academia.pin"])
        got = pins.lock_checks(self.w)
        self.assertNotEqual(got["status"], 0)
        self.assertIn("tools/academia.pin", got["out"])


@unittest.skipUnless(os.environ.get("DROME_SELFTEST_CONTAINERD") and shutil.which("ctr"),
                     "needs containerd (DROME_SELFTEST_CONTAINERD) and ctr")
class Take(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="take-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.ns = f"drome-selftest-pin-{uuid.uuid4().hex[:8]}"
        self.addCleanup(pins.NamespaceGone(self.ns).stop)
        self.served = pins.Served(pins.FIXTURES / "small-image.tar")
        self.addCleanup(self.served.stop)
        self.facts = pins.small_facts()

    def pin_file(self, address=None, digest=None):
        lines = [f"{k}=x" for k in pin.KEYS if k not in ("registry", "image")]
        lines += [f"registry={address or self.served.address}",
                  f"image={self.facts['name']}@{digest or self.facts['digest']}"]
        p = self.tmp / f"{uuid.uuid4().hex[:6]}.pin"
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return p

    def run_cli(self, path):
        env = dict(os.environ, **{pin.PIN_ENV: str(path), pin.NAMESPACE_ENV: self.ns,
                                  "XDG_CACHE_HOME": str(self.tmp / "cache")})
        env.pop(pin.IMAGE_ENV, None)
        return subprocess.run([sys.executable, str(Path(pin.__file__))], env=env, capture_output=True,
                              text=True, timeout=300)

    def test_taken_once_then_held(self):
        r = self.run_cli(self.pin_file())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        asked = self.served.gets
        self.assertGreater(asked, 0)
        self.assertEqual(pin.images(self.ns), {self.facts["name"]: self.facts["digest"]})
        r = self.run_cli(self.pin_file())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.served.gets, asked)

    def test_an_image_the_registry_lacks_stops_and_leaves_no_image(self):
        address = f"{self.served.host}/no-small-image:1"
        r = self.run_cli(self.pin_file(address=address))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(f"registry: the pin gives {address}", r.stderr)
        self.assertEqual(pin.found(self.facts["name"], pin.images(self.ns)), [])

    def test_a_digest_that_differs_stops_and_leaves_no_image(self):
        r = self.run_cli(self.pin_file(digest=DIGEST))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("image", r.stderr)
        self.assertIn(self.facts["digest"], r.stderr)
        self.assertEqual(pin.found(self.facts["name"], pin.images(self.ns)), [])


if __name__ == "__main__":
    unittest.main()
