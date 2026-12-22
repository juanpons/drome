# SPDX-License-Identifier: Apache-2.0
"""Area 10.8's support on its own: the academia Tools and the training node its steps build validate
against SCHEMA.yaml, and what it reads of a schema, a result, a status and a skill is read right.

    python -m unittest discover -s test/support -t test
"""
import json
import shutil
import tempfile
import unittest
from unittest import mock

from support import academia as ac
from support import academia_tools as at
from support import ext_tools as xt
from support.test_manifests import Endpoint, validator
from support.world import World

IMAGE = "docker.io/drome/academia:0.8.0"


class Shapes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="academia-tools-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.doubles = {"probe-reads": Endpoint("mcp://127.0.0.1:9001/mcp")}
        w.classes = {"probe-reads": "reads"}
        self.w = w
        self.applied = []
        for target, name, value in (
                (ac, "image_ref", lambda variant=None: IMAGE), (at, "require", lambda w: None),
                (at, "model", lambda w, name: "a" * 64),
                (at, "dataset", lambda w, name, good=2, bad=False: {"examples": ["b" * 64, "c" * 64]}),
                (xt, "register", self.register), (at.pc, "image", lambda: "docker.io/drome-test/program:1")):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def register(self, w, name, spec, area, cls="reads"):
        doc = xt.manifest(w, name, spec, cls)
        w.classes[name] = cls
        self.applied.append(doc)
        return doc

    def errors(self, manifest):
        return [e.message for e in self.v.iter_errors(manifest)]

    def test_the_academia_tools_are_valid_started_tools_that_declare_no_definition(self):
        for kw in ({}, {"state_mib": 512}, {"options": ["--test-exit-after-step", "20"]},
                   {"state_mib": 512, "resources": {"memoryMiB": 2048, "maxWaitSeconds": 600}},
                   {"resources": {"gpus": 1, "gpuKind": "arc", "maxWaitSeconds": 600}}):
            for name in at.TOOLS:
                with self.subTest(name=name, kw=kw):
                    spec = at.tool_spec(name, **kw)
                    self.assertEqual(self.errors(xt.manifest(self.w, name, spec)), [])
                    self.assertEqual(spec["server"]["command"][:2], ["academia", "serve"])
                    self.assertNotIn("description", spec)
                    self.assertNotIn("endpoint", spec)

    def test_a_training_node_is_a_valid_program_node_granted_the_tool(self):
        w = self.w
        at.tool(w, "train", state_mib=512)
        spec = at.training_node(w, "t1", "train", {"steps": 40, "checkpoint_every": 10, "device": "cpu"},
                                exit_after=20)
        doc = w.job_manifest()
        w.checks[ac.CHECK_BYTES] = ac.CHECK_BYTES_SCRIPT
        self.assertEqual(self.errors(doc), [])
        node = doc["spec"]["nodes"][0]
        self.assertEqual(node["name"], "t1")
        self.assertEqual(node["tools"], ["train", "probe-reads"])
        self.assertEqual(node["inputs"], [{"dataset": "pairs"}, {"model": "tiny"}])
        self.assertEqual(node["recovery"], {"transient": {"retries": 1}})
        self.assertNotIn("checkpoint", node)
        self.assertNotIn("resources", node)
        self.assertEqual(spec["output"], ac.WEIGHTS_OUTPUT)
        tool = self.applied[-1]
        self.assertEqual(self.errors(tool), [])
        self.assertEqual(tool["spec"]["server"], {"image": IMAGE, "stateMiB": 512, "stateKey": ["model", "examples"],
                                                  "command": ["academia", "serve"]})
        self.assertIn('"test_exit_after_step": 20', node["program"]["command"][-1])
        # "When the job runs" is area 10.5's run of the node it is told of.
        self.assertEqual(at.dc.state(w)["node"], "t1")

    def test_the_second_job_has_the_same_arguments_but_the_stop(self):
        w = self.w
        at.tool(w, "train", state_mib=512)
        at.training_node(w, "t1", "train", {"steps": 40, "checkpoint_every": 10, "device": "cpu"}, exit_after=20)
        first = w.job_manifest()
        applied = []
        w.apply = lambda docs: applied.extend(docs) or [{"job": "job-2"}]
        with mock.patch.object(ac, "wait_published", lambda w, node, job=None: [{"artifact": "a" * 64}]):
            self.assertEqual(at.second_job(w), "job-2")
        second = applied[0]
        self.assertEqual(self.errors(second), [])
        self.assertEqual(second["metadata"]["name"], "j2")
        one, two = (d["spec"]["nodes"][0] for d in (first, second))
        self.assertEqual(one["inputs"], two["inputs"])
        self.assertIn("test_exit_after_step", one["program"]["command"][-1])
        self.assertEqual(two["program"]["command"][-1],
                         one["program"]["command"][-1].replace(', "test_exit_after_step": 20', ""))

    def test_a_pretrain_tool_keys_its_state_by_text_and_corpus_declares_none(self):
        self.assertEqual(at.tool_spec("pretrain", state_mib=512)["server"]["stateKey"], ["text"])
        self.assertNotIn("stateKey", at.tool_spec("train")["server"])
        self.assertNotIn("stateKey", at.tool_spec("corpus")["server"])

    def test_the_script_is_one_drome_call_whose_status_is_the_nodes(self):
        got = at.script("t1", "train", [("model", "tiny"), ("examples", "pairs")], {"device": "cpu"}, "weights")
        self.assertIn("drome-call --input model=tiny --input examples=pairs --output weights train args.json",
                      got)
        self.assertIn("""printf %s '{"device": "cpu"}' > args.json""", got)
        self.assertTrue(got.endswith('exit "$s"'))
        self.assertIn("/run/drome/bin", got)

    def test_only_the_three_tools_are_academias(self):
        with self.assertRaises(AssertionError):
            at.tool(self.w, "check")


    def test_options_become_arguments_under_fs_804s_names(self):
        self.assertEqual(at.arguments_of(["--steps", "20", "--lr", "0.01", "--targets", "q_proj,k_proj",
                                          "--separator", "---", "--test-gguf-extra-layer", "--max-seq-len", "512",
                                          "--test-held-mib", "5:1900", "--test-native-bf16", "yes"]),
                         {"steps": 20, "lr": 0.01, "targets": "q_proj,k_proj", "separator": "---",
                          "test_gguf_extra_layer": True, "max_seq_len": 512, "test_held_mib": "5:1900",
                          "test_native_bf16": "yes"})
        with self.assertRaises(AssertionError):
            at.arguments_of(["steps", "20"])


TRAIN = {"type": "object", "required": ["model", "examples"], "properties": {
    "model": {"type": "object"}, "examples": {"type": "array"}, "rank": {"type": "integer", "default": 16},
    "max_seq_len": {"type": "integer", "default": 2048}}}
PRETRAIN = {"type": "object", "required": ["text"], "oneOf": [{"required": ["steps"]}, {"required": ["tokens"]}],
            "properties": {"text": {"type": "array"}, "steps": {"type": "integer"}, "tokens": {"type": "integer"}}}


class Readers(unittest.TestCase):


    def test_a_key_is_found_at_any_depth_also_inside_a_string(self):
        result = {"isError": True, "content": [{"type": "text", "text": "no GPU given"}],
                  "_meta": {"drome/class": "capability"}}
        for wrapped in (result, {"call": "c", "result": result}, {"output": json.dumps({"result": result})},
                        [json.dumps(result)]):
            self.assertEqual(at.find(wrapped, "drome/class"), ["capability"])
            self.assertTrue(at.is_error(wrapped))
        self.assertEqual(at.find({"text": "no JSON {here"}, "drome/class"), [])
        self.assertFalse(at.is_error({"isError": False}))


    def test_a_status_names_its_step(self):
        self.assertEqual(at.step_of("step 10 of 40, loss 2.31"), (10, 40))
        self.assertIsNone(at.step_of("loading the base"))
        self.assertIsNone(at.step_of("stepping 1 of 2"))


if __name__ == "__main__":
    unittest.main()
