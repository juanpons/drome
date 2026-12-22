# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/agoras.py and the steps of areas 10.9 to 10.11: the Conversations that
name an agora, the Secret of drome's token and the jobs of every scenario against SCHEMA.yaml,
and the readings — a call's answer and its refusal, a request's pushed lines, a post's `as`, and
what is counted of a proxy's record. No drome and no agora are needed."""
import json
import shutil
import tempfile
import unittest
from unittest import mock

from support import agora as ag
from support import agoras as av
from support.test_agora import Model, push, record, request
from support.test_manifests import CLASSES, Endpoint, validator
from support.world import World

ENDPOINT = "mcp://127.0.0.1:9700/mcp"


class Api:
    def __init__(self, logs):
        self.logs = logs

    def view(self, job=None, show="all", after=0):
        return {"records": self.logs[job]} if show == "log" else {}


class AgorasHold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agoras-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.classes = dict(CLASSES)
        w.classes[ag.PRIVATE_TOOL] = "reads"
        w.doubles = {t: Endpoint(f"mcp://127.0.0.1:{9600 + i}/mcp")
                     for i, t in enumerate(w.classes) if w.classes[t] != "sandbox"}
        w.doubles[ag.MODEL] = Model()
        w.models = [ag.MODEL]
        self.w = w

    def errors(self, manifest):
        return sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))

    def assertValid(self, manifest):
        errors = self.errors(manifest)
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    # --- manifests

    def test_every_conversation_and_the_secret_validate(self):
        made = [av.conversation_manifest("c0", 1, ag.DEFAULT, av.INTERNAL),
                av.conversation_manifest("c1", 1, ag.DEFAULT, av.INTERNAL, ENDPOINT, av.SECRET),
                av.conversation_manifest("c1", 2, ag.DEFAULT, av.INTERNAL, "mcp://127.0.0.1:9701/mcp", av.SECRET),
                av.conversation_manifest("c2", 1, ag.DEFAULT, av.INTERNAL, "mcp://127.0.0.1:9702/mcp",
                                         f"{av.SECRET}-closed"),
                av.conversation_manifest("c1", 1, ag.DEFAULT, ag.private_to("p"), ENDPOINT, av.SECRET),
                av.conversation_manifest("c1", 1, ag.DEFAULT, av.INTERNAL, ENDPOINT, av.SECRET, outside=True),
                av.secret_manifest(av.SECRET, "0" * 64)]
        for m in made:
            with self.subTest(name=m["metadata"]["name"], spec=m["spec"]):
                self.assertValid(m)

    def test_outside_with_no_endpoint_is_what_the_schema_refuses(self):
        """BS-816's second row is built as it says, and is refused by the schema as drome must."""
        m = av.conversation_manifest("c5", 1, ag.DEFAULT, av.INTERNAL, outside=True)
        self.assertTrue(self.errors(m))

    def test_every_job_of_the_areas_validates(self):
        c0, c1 = "c0", "c1"

        def bs805(w):
            av.member(w, "m1", c0, [ag.post(c0, "kept")])

        def bs807(w):
            av.member(w, "m1", c1, [ag.post(c1, "hello")])
            av.member(w, "m2", c1, [ag.call(ag.PRIVATE_TOOL, {"q": 1}), ag.post(c1, "leak")])

        def bs808(w):
            av.member(w, "m1", c1)
            av.member(w, "m2", c1)
            av.held_before_second(w, ["m2"])
            av.gated_posts(w, "m1", c1, ["hello"])

        def bs809(w):
            av.member(w, "m1", c1)

        def bs810(w):
            av.member(w, "m1", c1)
            ag.waiting(w, "m1", 30)

        def bs812(w):
            av.member(w, "m1", c1, [ag.post(c1, "first"), ag.post(c1, "second")])

        def bs813(w):
            av.member(w, "a1", c0)
            av.member(w, "a2", c0)
            av.held_before_second(w, ["a2"])
            av.gated_posts(w, "a1", c0, ["one", "two"])

        def bs815(w):
            entry = av.member(w, "m1", c1)
            w.datasets[ag.dataset_named(av.PUBLIC)] = dict(av.PUBLIC)
            entry["inputs"].append(ag.dataset_named(av.PUBLIC))
            av.held_before_second(w, ["m1"], then=[ag.post(c1, "two")])

        def bs816(w):
            av.member(w, "m1", c1)
            ag.node(w, "n2", av.JOB)["reads"].append("m1")
            av.held_before_second(w, ["m1"])

        for build in (bs805, bs807, bs808, bs809, bs810, bs812, bs813, bs815, bs816):
            with self.subTest(scenario=build.__name__):
                w = self.w
                w.agora = {}
                build(w)
                doc = ag.job_manifest(w, av.JOB)
                self.assertValid(doc)
                joined = {n["name"]: n.get("agora") for n in doc["spec"]["nodes"]}
                self.assertTrue(any(joined.values()), joined)
        w.datasets[ag.dataset_named(av.PUBLIC)] = dict(av.PUBLIC)
        self.assertValid(w.dataset_manifest(ag.dataset_named(av.PUBLIC)))

    def test_a_member_held_before_its_second_request_reads_first_and_then_does_the_rest(self):
        w = self.w
        av.member(w, "m1", "c1")
        av.held_before_second(w, ["m1"], then=[ag.post("c1", "two")])
        self.assertEqual(ag.of_node(w, "m1")["steps"],
                         [ag.call(ag.READS, {"q": 1}), ag.post("c1", "two")])
        self.assertEqual(ag.state(w)["pending holds"], [("m1", 2)])
        av.member(w, "m2", "c1")
        av.gated_posts(w, "m2", "c1", ["one", "two"])
        self.assertEqual(ag.of_node(w, "m2")["steps"],
                         [ag.gated("post-m2", ag.post("c1", "one")), ag.post("c1", "two")])

    # --- readings

    def answer(self, status, result=None, error=None):
        message = None if result is None and error is None else {"jsonrpc": "2.0", "id": 1}
        if result is not None:
            message["result"] = result
        if error is not None:
            message["error"] = error
        return av.answer_of({"status": status, "message": message, "raw": b""})

    def test_an_answer_is_read_as_a_result_a_refusal_or_a_status(self):
        ok = self.answer(200, {"resultType": "complete", "structuredContent": {"seq": 3},
                               "content": [{"type": "text", "text": "{\"seq\": 3}"}]})
        self.assertEqual((ok["refused"], ok["structured"]), (None, {"seq": 3}))
        self.assertEqual(av.numbered_problems(ok, 3), [])
        self.assertTrue(av.numbered_problems(ok, 1))
        self.assertTrue(av.refused_problems(ok, "not-joined"))
        self.assertIs(av.good(ok, "the post"), ok)
        no = self.answer(200, {"resultType": "complete", "isError": True,
                               "content": [{"type": "text", "text": "message-too-long: 11 bytes, 10 at most"}]})
        self.assertEqual(no["refused"], "message-too-long")
        self.assertEqual(av.refused_problems(no, "message-too-long"), [])
        self.assertTrue(av.refused_problems(no, "not-joined"))
        self.assertTrue(av.numbered_problems(no, 1))
        with self.assertRaises(AssertionError):
            av.good(no, "the post")
        bare = self.answer(401)
        self.assertEqual((bare["status"], bare["result"], bare["refused"]), (401, None, None))
        self.assertIn("401", av.said(bare))
        with self.assertRaises(AssertionError):
            av.good(bare, "the call")

    def test_a_poster_is_its_participant_and_its_as(self):
        self.assertEqual(av.poster({"seq": 1, "from": {"participant": "d1", "as": "p1 n1"}}), ("d1", "p1 n1"))
        self.assertEqual(av.poster({"seq": 1, "from": {"participant": "ana"}}), ("ana", None))
        self.assertEqual(av.poster({"seq": 1}), (None, None))

    def test_the_lines_a_request_pushes_are_found_in_their_order(self):
        e = request(2, "a-1", [{"role": "system", "content": "s"},
                               push(("c1", None, [("ana", "one"), ("d2 p1 n1", "two")]))])
        self.assertEqual(av.carried(e), [("ana", "one"), ("d2 p1 n1", "two")])
        self.assertEqual(av.carried(e, "c2"), [])
        self.assertEqual(av.carries_problems(e, ["[ana] one", "[d2 p1 n1] two"]), [])
        self.assertEqual(av.carries_problems(e, ["[ana] one"]), [])
        self.assertTrue(av.carries_problems(e, ["[d2 p1 n1] two", "[ana] one"]))
        self.assertTrue(av.carries_problems(e, ["[owner] hi"]))
        self.assertTrue(av.carries_problems(request(2, "a-1", [{"role": "user", "content": "[ana] one"}]),
                                            ["[ana] one"]))

    def test_a_posts_as_names_its_job_node_and_attempt_and_its_call_is_the_one_closed_posted(self):
        w = self.w
        av.member(w, "m1", "c1")
        ag.state(w)["jobs"][av.JOB]["job"] = "job-1"
        logs = {"job-1": [record(1, "attempt-started", attempt="a-m1-1", node="m1"),
                          # A post has no intent: its call is closed, outcome posted.
                          {"seq": 2, "kind": "posted", "body": {"attempt": "a-m1-1", "conversation": "c1",
                                                                "seq": 1, "message": "d" * 64}},
                          record(3, "closing", attempt="a-m1-1", call="call-7", outcome="posted",
                                 target={"kind": "tool", "name": ag.POST}, reason="posted: {\"seq\": 1}"),
                          # A refused post, another node's, and a model call are not it.
                          record(4, "closing", attempt="a-m1-1", call="call-9", outcome="refused",
                                 target={"kind": "tool", "name": ag.POST}),
                          record(5, "attempt-started", attempt="a-m2-1", node="m2"),
                          record(6, "closing", attempt="a-m2-1", call="call-10", outcome="posted",
                                 target={"kind": "tool", "name": ag.POST}),
                          record(7, "intent", attempt="a-m1-1", call="call-8",
                                 target={"kind": "model", "name": ag.MODEL})]}
        api = mock.patch.object(World, "api", new_callable=mock.PropertyMock, return_value=Api(logs))
        api.start()
        self.addCleanup(api.stop)
        self.assertEqual(av.post_calls(w, "m1"), [{"call": "call-7", "attempt": "a-m1-1"}])
        self.assertEqual(av.as_problems(w, "job-1 m1 a-m1-1", "m1"), [])
        self.assertEqual(av.as_problems(w, "j1 m1 1", "m1"), [])
        self.assertTrue(av.as_problems(w, "job-2 m1 a-m1-1", "m1"))
        self.assertTrue(av.as_problems(w, "job-1 m2 a-m1-1", "m1"))
        self.assertTrue(av.as_problems(w, "job-1 m1 a-m1-2", "m1"))
        self.assertTrue(av.as_problems(w, "owner", "m1"))
        self.assertTrue(av.as_problems(w, None, "m1"))

    def test_the_number_an_agora_answered_is_read_from_its_result(self):
        self.assertEqual(av.seq_answered({"result": {"structuredContent": {"seq": 4}}}), 4)
        self.assertIsNone(av.seq_answered({"result": None}))

    def test_files_holding_a_text_are_found_and_posts_run_at_once(self):
        folder = self.w.tmp / "state-dir"
        (folder / "sub").mkdir(parents=True)
        (folder / "a.db").write_bytes(b"\x00\x01 a secret here")
        (folder / "sub" / "b.wal").write_bytes(b"nothing")
        self.assertEqual(av.files_holding(folder, "secret"), ["a.db"])
        self.assertEqual(av.files_holding(folder, "absent"), [])
        got = av.at_once([lambda i=i: i * 2 for i in range(30)] + [lambda: 1 / 0])
        self.assertEqual(got[:30], [i * 2 for i in range(30)])
        self.assertIsInstance(got[30], ZeroDivisionError)

    def test_a_captured_connection_is_a_recorded_call_or_goes_to_the_endpoint(self):
        """BS-827 (FS-252, specs-tools-v11)."""
        known = {"127.0.0.1:9100": ag.MODEL, "127.0.0.1:9000": ag.READS, "127.0.0.1:9700": "agora-proxy-test"}
        recorded = {ag.MODEL}
        endpoint = "127.0.0.1:9700"

        def connect(port, host="127.0.0.1"):
            return {"at": 1.0, "call": "connect", "host": host, "port": port}
        good = [connect(9700), connect(9100), connect(9700), {"at": 1.0, "call": "sendto", "host": "10.0.0.1", "port": 53}]
        self.assertEqual(av.connection_problems(good, known, recorded, endpoint), [])
        # A double no call of the log names, an address of no double, a name looked up.
        self.assertEqual(len(av.connection_problems(good + [connect(9000)], known, recorded, endpoint)), 1)
        got = av.connection_problems(good + [connect(443, "93.184.216.34"), connect(443, "93.184.216.34")],
                                     known, recorded, endpoint)
        self.assertEqual(len(got), 1)
        self.assertIn("93.184.216.34:443", got[0])
        self.assertIn("looked up", av.connection_problems(
            good + [{"at": 1.0, "call": "resolve", "name": "example.org"}], known, recorded, endpoint)[0])
        # drome's own agora is named as such, and is still no recorded call.
        got = av.connection_problems(good + [connect(9555)], known, recorded, endpoint, own={9555})
        self.assertIn("drome's own agora", got[0])
        # A capture that saw nothing go to the endpoint proves nothing.
        self.assertIn("saw no connection to the endpoint",
                      av.connection_problems([connect(9100)], known, recorded, endpoint)[0])

    def test_the_job_of_bs_827_validates_and_its_run_is_the_one_prepared(self):
        w = self.w
        av.member(w, "m1", "c1", [ag.post("c1", "hello"), ag.wait_call(2)])
        self.assertValid(ag.job_manifest(w, av.JOB))
        with self.assertRaises(AssertionError):
            av.captured_run(w, "m1")
        av.state(w)["captured run"] = {"node": "m1", "conversation": "c1", "steps": []}
        with self.assertRaises(AssertionError):
            av.captured_run(w, "m2")

    def test_with_no_binary_a_step_fails_as_not_implemented(self):
        w = self.w
        w.drome.bin = w.tmp / "nowhere" / "drome"
        with self.assertRaises(AssertionError) as c:
            av.Service(w, "own")
        self.assertIn("not implemented", str(c.exception))
        self.assertEqual(json.loads(json.dumps(av.state(w)["services"])), {})


if __name__ == "__main__":
    unittest.main()
