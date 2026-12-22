# SPDX-License-Identifier: Apache-2.0
"""Area 11.5's support, on its own (support/direct_calls.py): every manifest its steps build
validates against specs/SCHEMA.yaml, and what reads an answer of `calls` and `call` reads it.

    python -m unittest support.test_direct_calls

Nothing is started: the manifests are built with a stand-in World, as support/test_manifests.py
builds its own, with stand-ins for the doubles' endpoints.
"""
import base64
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from support import direct_calls as dc
from support import plugins as pl
from support.world import World

SCHEMA = Path(__file__).resolve().parents[2] / "specs" / "SCHEMA.yaml"
ENDPOINT = "mcp://127.0.0.1:9000/mcp"
IMAGE = "docker.io/drome-test/mcptool:0123456789ab"


class Manifests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema = yaml.safe_load(SCHEMA.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        cls.v = Draft202012Validator(schema)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="direct-calls-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.w = World(self.tmp)

    def valid(self, doc):
        errors = [e.message for e in self.v.iter_errors(doc)]
        self.assertEqual(errors, [], doc)

    def kit(self, calls, **server_part):
        return pl.tool_manifest(self.w, dc.KIT, dict({"endpoint": ENDPOINT, "calls": calls}, **server_part), dc.PA)

    def test_the_tool_kit_in_each_shape_a_scenario_gives_it(self):
        for doc in (self.kit(dc.kit_calls()),
                    self.kit(dc.kit_calls([dc.SLOW, dc.MAKE])),
                    self.kit(dc.kit_calls(supported=True)),
                    self.kit(dc.kit_calls(), credential="kit-key"),
                    self.kit(dc.kit_calls([dc.SLOW]), maxRunSeconds=3),
                    self.kit(dc.kit_calls(), source={"confidentiality": {"level": "public"}, "use": [],
                                                     "integrity": "untrusted"})):
            self.valid(doc)
            self.assertEqual(doc["metadata"]["project"], dc.PA)
        calls = dc.kit_calls(supported=True)
        self.assertEqual(calls["write"]["idempotencyKey"], "supported")
        self.assertNotIn("idempotencyKey", calls["read"])
        self.assertEqual(self.w.versions[dc.KIT], 6)

    def test_the_outside_tool_declares_no_source_when_told(self):
        doc = pl.tool_manifest(self.w, dc.FAR, {"endpoint": ENDPOINT, "outside": True,
                                                "calls": {"read": dict(dc.READS)}}, dc.PA, source=False)
        self.valid(doc)
        self.assertNotIn("source", doc["spec"])
        self.assertIs(doc["spec"]["outside"], True)

    def test_the_ssh_tool_lists_no_calls(self):
        doc = dc.router_manifest(self.w, 2222)
        self.valid(doc)
        self.assertNotIn("calls", doc["spec"])
        self.assertTrue(doc["spec"]["ssh"]["hosts"][0]["hostKey"].startswith("ssh-ed25519 "))
        self.valid(dc.secret_manifest(dc.SECRET, "v"))

    def test_the_private_source_and_the_policies(self):
        self.valid(dc.private_tool_manifest(self.w, ENDPOINT))
        placement = dc.public_only_placement([dc.PRIVATE_SRC], dc.KIT)
        self.assertEqual([p["confidentiality"] for p in placement], ["internal", "private"])
        self.assertTrue(all(dc.KIT not in p["tools"] for p in placement))
        self.valid(dc.policy_manifest(self.w, "public-only", {"placement": placement}))
        self.valid(dc.policy_manifest(self.w, "policy-pa", {"useRestrictions": [dc.USE]}))

    def test_the_started_and_the_kept_tool(self):
        started = pl.tool_manifest(self.w, "st", dc.started_spec(IMAGE), dc.PA)
        kept = pl.tool_manifest(self.w, "kt", dc.started_spec(IMAGE, kept=True), dc.PA)
        self.valid(started)
        self.valid(kept)
        self.assertEqual(started["spec"]["resources"]["memoryMiB"], 256)
        self.assertIs(kept["spec"]["server"]["keep"], True)
        self.assertNotIn("keep", started["spec"]["server"])

    def test_a_job_whose_program_calls_a_reference(self):
        w = self.w
        w.program_image = lambda marker=None: "docker.io/drome-test/program:0"
        line = dc.tool_call_line("kit.read", {"id": "a"})
        self.assertIn('{"arguments":{"id":"a"},"tool":"kit.read"}', line)
        from support import exports as ex
        doc = ex.job_doc(w, "j1", dc.PA, [("n1", ex.program(w, line, [dc.PRIVATE_SRC, "kit.read"]))],
                         policy="public-only")
        self.valid(doc)


class Answers(unittest.TestCase):
    LISTING = {"calls": [
        {"call": "kit.read", "tool": "kit", "version": 2, "class": "reads", "outside": False,
         "description": "d", "parameters": {"type": "object"}},
        {"call": "pa/kit@2.write", "version": 2, "class": "acts", "riskClass": "change-device"}]}

    def test_entries_and_references(self):
        self.assertEqual(dc.references(self.LISTING), ["kit.read", "kit.write"])
        # specs-11-v2: the list is under `calls`, and an entry's reference is its `call` alone.
        self.assertEqual(dc.references({"calls": [{"call": "shared/far@1.read", "tool": "far"}]}), ["far.read"])
        self.assertEqual(dc.references({"calls": [{"tool": "far", "name": "read"}]}), [None])
        for doc in ({"error": "x"}, [{"call": "kit.read"}], {"made": [{"call": "kit.read"}]}):
            with self.assertRaises(AssertionError):
                dc.entries(doc)
        self.assertEqual(dc.entry_for(self.LISTING, "kit.write")["class"], "acts")
        with self.assertRaises(AssertionError):
            dc.entry_for(self.LISTING, "kit.other")

    def test_alone(self):
        self.assertEqual(dc.alone_problems(self.LISTING, ["kit.write", "kit.read"]), [])
        self.assertTrue(dc.alone_problems(self.LISTING, ["kit.read"]))
        self.assertTrue(dc.alone_problems({"calls": []}, ["kit.read"]))

    def test_listed(self):
        read, write = dc.entries(self.LISTING)
        self.assertEqual(dc.listed_problems(read, "kit.read", 2, "reads"), [])
        self.assertEqual(dc.listed_problems(write, "kit.write", 2, "acts", "change-device"), [])
        self.assertEqual(len(dc.listed_problems(write, "kit.write", 1, "reads", "spend")), 3)

    def test_an_answer(self):
        good = {"id": "c1", "tool": "kit", "version": 1, "outcome": "complete",
                "result": {"text": "t", "structuredContent": {"arguments": {}}, "isError": False}}
        self.assertEqual(dc.answer_problems(good, 1), [])
        bad = {"version": 2, "result": {"text": "", "isError": True}}
        self.assertEqual(len(dc.answer_problems(bad, 1)), 5)
        self.assertEqual(dc.result_of({"result": None}), {})

    def test_a_record(self):
        rec = {"id": "c1", "caller": "sa", "call": "kit.read", "version": 1, "at": "2026-11-26T01:02:03.456Z",
               "ended": "2026-11-26T01:02:04.000Z", "outcome": "error"}
        self.assertEqual(dc.record_problems(rec, "sa", "kit.read", 1), [])
        self.assertEqual(len(dc.record_problems(dict(rec, ended=None, caller="x"), "sa", "kit.read", 1)), 2)

    def test_labels(self):
        public = {"confidentiality": {"level": "public"}, "use": [], "integrity": "untrusted"}
        self.assertEqual(dc.labels_problems(public, "public", "untrusted", (), exact_use=True), [])
        strict = {"confidentiality": {"level": "private", "principal": "x"},
                  "use": ["research-only", "outside-provenance", "more"], "integrity": "untrusted"}
        self.assertEqual(dc.labels_problems(strict, "private", "untrusted", ("research-only", "outside-provenance")), [])
        self.assertTrue(dc.labels_problems(strict, "private", "untrusted", ("outside-provenance",), exact_use=True))
        self.assertTrue(dc.labels_problems(public, "private", "trusted", ("x",)))
        self.assertTrue(dc.labels_problems(None, "public", "trusted"))

    def test_small_readers(self):
        self.assertEqual(dc.name_only("shared/kit@2"), "kit")
        self.assertEqual(dc.artifact_argument("ab", 3), {"artifact": "sha256:ab", "bytes": 3})
        self.assertEqual(dc.key_of({"meta": {"drome/idempotencyKey": "k"}}), "k")
        self.assertIsNone(dc.key_of({"meta": {}}))
        self.assertTrue(dc.holds({"a": ["needle-41"]}, "needle-41"))
        self.assertFalse(dc.holds("hay", "needle"))
        self.assertEqual(dc.record_of({"result": {"structuredContent": {"record": {"start": "s"}}}}), {"start": "s"})
        self.assertEqual(dc.resources_of({"resources": '{"memoryMiB": 256}'}), {"memoryMiB": 256})
        self.assertEqual(dc.resources_of({"resources": None}), {})
        self.assertEqual(dc.user_of("owner"), None)
        self.assertEqual(dc.user_of("sa"), "sa")
        with self.assertRaises(AssertionError):
            dc.user_of("member-9")

    def test_what_the_mcp_tool_artifact_answers(self):
        data = bytes(range(256)) * 16
        d, b64 = hashlib.sha256(data).hexdigest(), base64.b64encode(data).decode()
        image = {"content": [{"type": "image", "mimeType": "image/png", "data": b64}], "isError": False}
        self.assertEqual(dc.block_problems(image, "image"), [])
        self.assertEqual(dc.data_problems(image, "data", d, 4096), [])
        self.assertTrue(dc.data_problems(image, "data", d, 4095))
        self.assertTrue(dc.data_problems(image, "data", "0" * 64, 4096))
        text = {"content": [{"type": "text", "text": data.decode("utf-8", "replace")}], "isError": False}
        self.assertTrue(dc.block_problems(text, "image"))
        self.assertTrue(dc.data_problems(text, "data", d, 4096))
        self.assertTrue(dc.block_problems(dict(image, isError=True), "image"))
        self.assertTrue(dc.block_problems(dict(image, content=image["content"] * 2), "image"))
        self.assertTrue(dc.data_problems({"content": [{"type": "image", "data": b64[:-2] + "!!"}]}, "data", d, 4096))
        self.assertIsNone(dc.decoded(b64.replace("+", "-").replace("/", "_")))    # standard base64 alone
        obj = lambda **o: {"content": [{"type": "text", "text": json.dumps(o)}], "isError": False}  # noqa: E731
        good = obj(sha256=d, size=4096, base64=b64)
        self.assertEqual(dc.base64_object_problems(good, "sha256", "size", "base64", d, 4096), [])
        self.assertEqual(len(dc.base64_object_problems(obj(sha256="sha256:" + d, size="4096", base64="x"),
                                                       "sha256", "size", "base64", d, 4096)), 3)
        self.assertTrue(dc.base64_object_problems(text, "sha256", "size", "base64", d, 4096))
        self.assertEqual(dc.result_text(obj(a=1)), '{"a": 1}')
        refused = dict(obj(error="too-large", limit=8388608, size=8388609), isError=True)
        numbers = {"limit": 8388608, "size": 8388609}
        self.assertEqual(dc.too_large_problems(refused, "too-large", numbers, "base64"), [])
        self.assertTrue(dc.too_large_problems(dict(refused, isError=False), "too-large", numbers, "base64"))
        self.assertTrue(dc.too_large_problems(refused, "not-found", numbers, "base64"))
        self.assertTrue(dc.too_large_problems(refused, "too-large", {"limit": 1, "size": 8388609}, "base64"))
        self.assertTrue(dc.too_large_problems(dict(obj(error="too-large", limit=8388608, size=8388609, base64=""),
                                                   isError=True), "too-large", numbers, "base64"))
        both = dict(refused, content=refused["content"] + image["content"])
        self.assertTrue(dc.too_large_problems(both, "too-large", numbers, "base64"))
        self.assertTrue(dc.too_large_problems(dict(text, isError=True), "too-large", numbers, "base64"))

    def test_reads_by_digest(self):
        data = b"x" * 4096
        d = hashlib.sha256(data).hexdigest()
        self.assertEqual(dc.digest_forms("sha256:" + d, "sha512:"), ["sha256:" + d, d, "sha512:" + d])
        labels = {"confidentiality": {"level": "internal"}, "use": [], "integrity": "trusted"}
        ok = lambda digest, la=labels, b=data: {"digest": digest, "artifact": {"ok": True, "value": b},  # noqa: E731
                                                "labels": {"ok": True, "value": la}}
        no = lambda digest, error="not-found", status=404: {  # noqa: E731
            "digest": digest, "artifact": {"ok": False, "status": status, "error": error, "said": "no"},
            "labels": {"ok": False, "status": status, "error": error, "said": "no"}}
        self.assertEqual(dc.same_reads_problems(ok("sha256:" + d), ok(d), d, 4096), [])
        self.assertEqual(len(dc.same_reads_problems(no("sha256:" + d), ok(d), d, 4096)), 2)
        self.assertEqual(len(dc.same_reads_problems(ok("sha256:" + d, dict(labels, use=["x"])), ok(d), d, 4096)), 1)
        self.assertTrue(dc.same_reads_problems(ok("sha256:" + d, b=b"y" * 4096), ok(d), d, 4096))
        self.assertTrue(dc.same_reads_problems(ok("sha256:" + d, la=None), ok(d), d, 4096))
        ended = ok("sha256:" + d, b=data + b"\n")
        self.assertTrue(dc.same_reads_problems(ended, ok(d, b=data + b"\n"), d, 4096))
        self.assertEqual(dc.same_reads_problems(ended, ok(d, b=data + b"\n"), d, 4096, newline=True), [])
        self.assertTrue(dc.same_reads_problems(ended, ok(d), d, 4096, newline=True))       # not the same bytes
        self.assertTrue(dc.same_reads_problems(ok(d, b=data + b"\n\n"), ok(d), d, 4096, newline=True))
        self.assertEqual(dc.not_found_problems(no("sha512:" + d), no("0" * 64), True), [])
        self.assertEqual(len(dc.not_found_problems(ok("sha512:" + d), no("0" * 64), True)), 2)
        self.assertEqual(len(dc.not_found_problems(no("sha512:" + d, "bad-digest", 400), no("0" * 64), True)), 4)
        self.assertEqual(len(dc.not_found_problems(no("sha512:" + d, "bad-digest", None), no("0" * 64, status=None),
                                                   False)), 2)
        self.assertEqual(dc.not_found_problems(no("sha512:" + d, status=None), no("0" * 64, status=None), False), [])
        self.assertTrue(dc.not_found_problems(no("sha512:" + d, None, None), no("0" * 64, None, None), False))
        tool = dc._tool_read({"content": [{"type": "text", "text": "abc"}], "isError": False}, False)
        self.assertEqual(tool, {"ok": True, "value": b"abc"})
        refused = dc._tool_read({"content": [{"type": "text", "text": '{"error": "not-found"}'}], "isError": True}, True)
        self.assertEqual((refused["ok"], refused["error"]), (False, "not-found"))


if __name__ == "__main__":
    unittest.main()
