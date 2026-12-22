# SPDX-License-Identifier: Apache-2.0
"""Section 10's support on its own: every Tool and Job shape its steps build validates against
SCHEMA.yaml, the four Tools BS-767 applies do not, and a tool's answer is found wherever drome
puts it.

    python -m unittest discover -s test/support -t test
"""
import json
import shutil
import tempfile
import unittest

from support import ext_tools as xt
from support.test_manifests import Endpoint, validator
from support.world import World

ENDPOINT = "mcp://127.0.0.1:9000/mcp"
IMAGE = "docker.io/drome-test/mcptool:0123456789ab"


class Shapes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ext-tools-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.doubles = {"probe-reads": Endpoint("mcp://127.0.0.1:9001/mcp")}
        w.classes = {"probe-reads": "reads", "probe": "reads"}
        w.job_name, w.node_name = "j1", "n1"
        self.w = w

    def errors(self, manifest):
        return [e.message for e in self.v.iter_errors(manifest)]

    def endpoint(self, declare=True, **extra):
        return dict({"endpoint": ENDPOINT}, **xt.definition(declare), **extra)

    def test_the_tools_the_steps_apply_are_valid(self):
        gpu = {"cpus": 1, "memoryMiB": 256, "gpus": 1, "gpuKind": "g1"}
        specs = [self.endpoint(), self.endpoint(False), self.endpoint(credential=xt.SECRET),
                 self.endpoint(timeoutSeconds=2), self.endpoint(timeoutSeconds=2, maxRunSeconds=3),
                 xt.started_spec(image=IMAGE), xt.started_spec(image=IMAGE, declare=False),
                 xt.started_spec(image=IMAGE, maxRunSeconds=2),
                 xt.started_spec(image=IMAGE, resources={"memoryMiB": 64, "maxWaitSeconds": 60}),
                 xt.started_spec(image=IMAGE, resources=dict(gpu, maxWaitSeconds=60)),
                 xt.started_spec(image=IMAGE, resources=gpu),
                 xt.started_spec(image=IMAGE, state_mib=16),
                 xt.started_spec(image=IMAGE, state_mib=16,
                                 resources={"cpus": 2, "memoryMiB": 1024, "maxWaitSeconds": 60})]
        for spec in specs:
            with self.subTest(spec=json.dumps(spec)[:200]):
                self.assertEqual(self.errors(xt.manifest(self.w, "probe", spec)), [])

    def test_the_tools_of_bs_767_do_not_match_the_schema(self):
        started = xt.started_spec(image=IMAGE)
        cases = [(dict(self.endpoint(), **started), "reads"),
                 ({"server": started["server"], "description": xt.DESCRIPTION}, "sandbox"),
                 (dict(self.endpoint(), resources={"memoryMiB": 64}), "reads"),
                 (xt.started_spec(image=IMAGE, resources={"memoryMiB": 64, "maxRunSeconds": 5}), "reads")]
        for spec, cls in cases:
            with self.subTest(cls=cls, spec=json.dumps(spec)[:200]):
                self.assertTrue(self.errors(xt.manifest(self.w, "probe", spec, cls)))

    def test_a_node_that_sizes_its_calls_is_valid(self):
        w = self.w
        w.node = {"program": {"image": "img", "script": "exit 0"}, "tools": ["probe", "probe-reads"],
                  "toolResources": {"probe": {"memoryMiB": 256}}, "recovery": {"transient": {"retries": 0}}}
        w.extra_nodes = {"n2": {"program": {"image": "img", "script": "exit 0"}, "tools": ["probe"],
                                "toolResources": {"probe": {"cpus": 1}}}}
        doc = w.job_manifest()
        self.assertEqual(self.errors(doc), [])
        self.assertEqual(doc["spec"]["nodes"][0]["toolResources"], {"probe": {"memoryMiB": 256}})


    def test_a_tool_that_names_its_states_key_is_valid_only_beside_its_state(self):
        """specs-tools-v4, BS-823: `server.stateKey`, only beside `stateMiB`."""
        keyed = xt.started_spec(image=IMAGE, state_mib=16, state_key=["x"])
        self.assertEqual(keyed["server"]["stateKey"], ["x"])
        self.assertEqual(self.errors(xt.manifest(self.w, "probe", keyed)), [])
        alone = xt.started_spec(image=IMAGE)
        alone["server"]["stateKey"] = ["x"]
        self.assertTrue(self.errors(xt.manifest(self.w, "probe", alone)))

    def test_a_node_that_reads_all_the_items_of_a_dataset_is_valid(self):
        """specs-tools-v4, BS-824 and BS-825: the input declares `items: all`."""
        w = self.w
        w.node = {"program": {"image": "img", "script": "exit 0"}, "tools": ["probe", "probe-reads"]}
        w.dataset_inputs["n1"] = ["pairs"]
        w.dataset_items[("n1", "pairs")] = "all"
        doc = w.job_manifest()
        self.assertEqual(self.errors(doc), [])
        self.assertEqual(doc["spec"]["nodes"][0]["inputs"], [{"dataset": "pairs", "items": "all"}])
        self.assertEqual(xt.named_objects([{"digest": "a" * 64, "bytes": 3}]),
                         [{"artifact": "sha256:" + "a" * 64, "bytes": 3}])


class Payloads(unittest.TestCase):
    def test_a_tools_answer_is_found_in_whatever_wraps_it(self):
        own = {"arguments": {"x": 1}, "tool": "probe", "record": {"lines": 2}}
        for wrapped in (own, {"call": "c", "result": own}, {"result": {"content": [{"text": json.dumps(own)}]}},
                        {"outcome": "settled", "result": json.dumps({"structuredContent": own})}):
            self.assertEqual(xt.payloads(wrapped), [own])
        self.assertEqual(xt.payload_of(json.dumps(own)), own)
        self.assertIsNone(xt.payload_of("no JSON here"))
        self.assertEqual(xt.resources_of({"resources": '{"cpus": 2}'}), {"cpus": 2})
        self.assertEqual(xt.resources_of({"resources": None}), {})

    def test_a_call_is_posted_with_exactly_its_arguments(self):
        line = xt.call_line("n1", 3, "probe", {"x": 1})
        self.assertIn('{"arguments":{"x":1},"tool":"probe"}', line)
        self.assertIn("i=3", line)


if __name__ == "__main__":
    unittest.main()
