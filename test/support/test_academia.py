# SPDX-License-Identifier: Apache-2.0
"""Self-test of area 7.4's support (support/academia.py) and of tiny-llama's fixture, on their own,
before any step relies on them.

    python -m unittest discover -s test/support -t test -p test_academia.py -v

Nothing here needs drome. One test runs in the academia image, and is skipped until the build has
imported it and DROME_SELFTEST_CONTAINERD is set: it checks that tiny-llama's tokenizer, as the
image's `tokenizers` loads it, counts the tokens support/academia.py counts, on which BS-521's
example of 600 tokens rests.
"""
import io
import json
import os
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import academia as ac  # noqa: E402
import tiny_llama  # noqa: E402


def tar_of(files):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as t:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return out.getvalue()


class Fixture(unittest.TestCase):
    def test_tiny_llama_is_what_its_script_makes(self):
        self.assertEqual(tiny_llama.differs(), [])

    def test_its_shape(self):
        conf = json.loads((ac.FIXTURES / ac.BASE / "config.json").read_text(encoding="utf-8"))
        self.assertEqual((conf["num_hidden_layers"], conf["hidden_size"], conf["vocab_size"]), (2, 64, 512))
        tk = json.loads((ac.FIXTURES / ac.BASE / "tokenizer.json").read_text(encoding="utf-8"))
        self.assertEqual(len(tk["model"]["vocab"]), 512)
        self.assertEqual(sorted(tk["model"]["vocab"].values()), list(range(512)))
        conf = json.loads((ac.FIXTURES / ac.BASE / "tokenizer_config.json").read_text(encoding="utf-8"))
        self.assertIn("<|im_start|>", conf["chat_template"])

    def test_safetensors_header_names_every_tensor_in_order(self):
        data = (ac.FIXTURES / ac.BASE / "model.safetensors").read_bytes()
        n = int.from_bytes(data[:8], "little")
        header = json.loads(data[8:8 + n])
        names = [name for name, _, _ in tiny_llama.tensors()]
        self.assertEqual([k for k in header if k != "__metadata__"], names)
        end = max(v["data_offsets"][1] for k, v in header.items() if k != "__metadata__")
        self.assertEqual(len(data), 8 + n + end)

    def test_without_chat_template(self):
        with tempfile.TemporaryDirectory() as d:
            got = ac.fixture_files(Path(d) / "x", chat_template=False)
            conf = json.loads((got / "tokenizer_config.json").read_text(encoding="utf-8"))
            self.assertNotIn("chat_template", conf)
            self.assertNotIn("chat_template", (got / "tokenizer.json").read_text(encoding="utf-8"))


class Tokens(unittest.TestCase):


    def test_a_run_of_tildes_is_a_token_each(self):
        self.assertEqual(tiny_llama.tokenizer().count("~" * 37), 37)


class Pieces(unittest.TestCase):


    def test_the_image_found_by_its_name(self):
        listing = ("REF TYPE DIGEST SIZE PLATFORMS LABELS\n"
                   "docker.io/library/busybox:1 application/vnd.oci sha256:" + "1" * 64 + " 1 MiB linux -\n"
                   "docker.io/library/academia:0.1.0 application/vnd.oci sha256:" + "2" * 64 + " 9 GiB linux -\n")
        self.assertEqual(ac.found_image("academia:0.1.0", listing),
                         ("docker.io/library/academia:0.1.0", "sha256:" + "2" * 64))
        self.assertIsNone(ac.found_image("academia:0.2.0", listing))

    def test_what_relay_printed(self):
        self.assertEqual(ac.relayed({"result": "sha256=ab bytes=3 get=200 post=200"}),
                         {"sha256": "ab", "bytes": "3", "get": "200", "post": "200"})
        self.assertEqual(ac.relayed({"result": "sha256=ab bytes=3 get=200"}),
                         {"sha256": "ab", "bytes": "3", "get": "200"})

    def test_the_program_reports_before_it_relays(self):
        prog = ac.relays("t1", "2" * 64, ac.BIG_SIZE)
        hashed, reported, relayed = (prog.index(" hash "), prog.index("report=relayed"),
                                     prog.index(" relay "))
        self.assertLess(hashed, reported)
        self.assertLess(reported, relayed)

    def test_digests_of_the_inputs(self):
        d1, d2 = "a" * 64, "b" * 64
        body = {"attempt": "x", "inputs": [{"from": "n0", "reference": d1, "digest": d1},
                                           {"model": "mw@1", "digest": d2}], "other": "c" * 64}
        self.assertEqual(ac.input_digests(body), {d1, d2})
        with self.assertRaises(AssertionError):
            ac.input_digests({"attempt": "x"})

    def test_seeded_chunks(self):
        a = b"".join(ac.seeded_chunks(3 * ac.CHUNK + 5, seed=1))
        b = b"".join(ac.seeded_chunks(3 * ac.CHUNK + 5, seed=1))
        self.assertEqual((len(a), a), (3 * ac.CHUNK + 5, b))
        self.assertNotEqual(a, b"".join(ac.seeded_chunks(3 * ac.CHUNK + 5, seed=2)))

    def test_the_question_about_an_item(self):
        q = {"addressedTo": "person", "names": {"input": "d" * 64, "dataset": "default/pairs",
                                                "version": 9, "reason": "600 tokens, limit 512"}}
        self.assertEqual(ac.question_problems(q, "d" * 64, "pairs", 9, "512"), [])
        self.assertEqual(len(ac.question_problems(q, "e" * 64, "other", 8, "user")), 4)


@unittest.skipUnless(hasattr(os, "getuid"), "needs a POSIX host")
class Rootfs(unittest.TestCase):
    """doubles/rootfs.py unpacks an image's layers as the tests' own user: a later layer replaces
    a file, a whiteout removes one, an opaque whiteout empties a folder, and a read-only file can
    still be replaced."""

    def test_layers_applied_in_order(self):
        from doubles import rootfs

        def layer(entries):
            out = io.BytesIO()
            with tarfile.open(fileobj=out, mode="w") as t:
                for name, data, mode in entries:
                    info = tarfile.TarInfo(name)
                    if data is None:
                        info.type, info.mode = tarfile.DIRTYPE, 0o755
                        t.addfile(info)
                    else:
                        info.size, info.mode = len(data), mode
                        t.addfile(info, io.BytesIO(data))
            out.seek(0)
            return out
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rootfs.apply_layer(layer([("etc", None, 0), ("etc/a", b"1", 0o444), ("etc/b", b"2", 0o644),
                                      ("opt", None, 0), ("opt/x", b"x", 0o644), ("keep", b"k", 0o644)]), root)
            rootfs.apply_layer(layer([("etc/a", b"one", 0o444), ("etc/.wh.b", b"", 0o644),
                                      ("opt/.wh..wh..opq", b"", 0o644), ("opt/y", b"y", 0o644)]), root)
            self.assertEqual((root / "etc" / "a").read_bytes(), b"one")
            self.assertFalse((root / "etc" / "b").exists())
            self.assertEqual(sorted(p.name for p in (root / "opt").iterdir()), ["y"])
            self.assertEqual((root / "keep").read_bytes(), b"k")

    def test_layers_read_by_their_media_type(self):
        """Area 7.5 (FS-581): a layer is read by its media type, zstd through the host's `zstd -dc`,
        gzip and plain tar as before; each from a stream that cannot seek, as a member of the
        exported archive is, the two layers of test_layers_applied_in_order giving the same root."""
        import gzip
        import shutil
        import subprocess
        from doubles import rootfs

        class Stream:
            def __init__(self, data):
                self.f = io.BytesIO(data)

            def read(self, n=-1):
                return self.f.read(n)

        def tar_of(entries):
            out = io.BytesIO()
            with tarfile.open(fileobj=out, mode="w") as t:
                for name, data in entries:
                    info = tarfile.TarInfo(name)
                    if data is None:
                        info.type, info.mode = tarfile.DIRTYPE, 0o755
                        t.addfile(info)
                    else:
                        info.size, info.mode = len(data), 0o644
                        t.addfile(info, io.BytesIO(data))
            return out.getvalue()
        first = tar_of([("etc", None), ("etc/a", b"1"), ("etc/b", b"2"), ("big", os.urandom(3 << 20))])
        second = tar_of([("etc/a", b"one"), ("etc/.wh.b", b"")])
        kinds = {"application/vnd.oci.image.layer.v1.tar": lambda b: b,
                 "application/vnd.oci.image.layer.v1.tar+gzip": gzip.compress}
        if shutil.which("zstd"):
            kinds["application/vnd.oci.image.layer.v1.tar+zstd"] = lambda b: subprocess.run(
                ["zstd", "-q", "-c"], input=b, capture_output=True, check=True).stdout
        for media, compress in kinds.items():
            with self.subTest(media=media), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                for data in (first, second):
                    rootfs.apply_layer(Stream(compress(data)), root, media)
                self.assertEqual((root / "etc" / "a").read_bytes(), b"one")
                self.assertFalse((root / "etc" / "b").exists())
                self.assertEqual((root / "big").stat().st_size, 3 << 20)
        if not shutil.which("zstd"):
            self.skipTest("no zstd on this host: the zstd layer is not read")

    @unittest.skipUnless(hasattr(os, "getuid"), "needs a POSIX host")
    def test_a_zstd_layer_that_is_not_zstd_fails(self):
        import shutil
        from doubles import rootfs
        if not shutil.which("zstd"):
            self.skipTest("no zstd on this host")
        with tempfile.TemporaryDirectory() as d, self.assertRaises((rootfs.Failed, tarfile.TarError)):
            rootfs.apply_layer(io.BytesIO(b"not zstd at all" * 100), Path(d),
                               "application/vnd.oci.image.layer.v1.tar+zstd")


class Padded(unittest.TestCase):
    """BS-540 (fixes-11, FS-565): the padding, and the weights artifact padded with it."""


    def test_examples_open_with_a_system_message_when_asked(self):
        self.assertEqual([m["role"] for m in ac.example(1, "n")["messages"]], ["user", "assistant"])
        self.assertEqual([m["role"] for m in ac.example(1, "n", True)["messages"]],
                         ["system", "user", "assistant"])


if __name__ == "__main__":
    unittest.main()
