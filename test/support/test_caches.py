# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/caches.py and the steps of area 6.3 (test/steps/caches.py): the manifests they
build against SCHEMA.yaml, and the readings of what tg recorded and drome answered. No drome is
needed: the world's API is the recorder of test_projects.py, which admits what validates; tg itself
is tested in doubles/test_doubles.py, CacheTest."""
import base64
import json
import shutil
import tempfile
import unittest
from unittest import mock

from support import caches as cc
from support import projects as pj
from support import types
from support.test_manifests import CLASSES, Endpoint, validator
from support.test_projects import Offline, Recorder
from support.world import World


class Server(Endpoint):
    """A stand-in for tg: an endpoint, what it is told, and what it received."""

    def __init__(self, endpoint, received=()):
        super().__init__(endpoint)
        self.told, self.got = [], list(received)

    def control(self, name, body=None):
        self.told.append((name, body))
        return {}

    def received(self):
        return list(self.got)


def entry(n, user, first=None, cached=False, hit=0, bare=2, **body):
    msgs = ([{"role": "system", "content": first}] if first else []) + [
        {"role": "system", "content": "the given prefix"}]
    return {"n": n, "body": dict({"user": user, "messages": msgs}, **body), "cached": cached,
            "hit": hit, "bare": bare, "completed": True}


class CachesHold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="caches-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.__class__ = Offline
        w._api = Recorder(self)
        w.classes = dict(CLASSES)
        w.doubles = {t: Endpoint(f"mcp://127.0.0.1:{9500 + i}/mcp") for i, t in enumerate(CLASSES)
                     if CLASSES[t] != "sandbox"}
        w.doubles["tm"] = Endpoint("http://127.0.0.1:9590/v1")
        w.doubles[cc.TG] = Server("http://127.0.0.1:9591/v1")
        w.doubles["srv"] = Server("http://127.0.0.1:9592/v1")
        w.models = ["tm"]
        w.built = {"2.5", "6.1", "6.2", "6.3"}
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        self.w = w

    def assertValid(self, manifest):
        errors = sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def models(self):
        return [m for m in self.w._api.applied if m["kind"] == "Model"]

    def test_tg_has_no_cache_and_srv_one_per_row(self):
        w = self.w
        cc.server(w, cc.TG)
        for supports in cc.SUPPORTS.values():
            cc.server(w, "srv", supports)
        got = self.models()
        self.assertEqual([(m["metadata"]["name"], m["metadata"]["version"]) for m in got],
                         [(cc.TG, 1), ("srv", 1), ("srv", 2), ("srv", 3)])
        self.assertNotIn("cache", got[0]["spec"])
        self.assertEqual([m["spec"]["cache"] for m in got[1:]],
                         [{"supports": ["namespace"]}, {"supports": ["prefix"]}, {"supports": []}])
        for m in got:
            self.assertEqual(m["metadata"]["project"], "shared")
            self.assertEqual(m["spec"]["contextWindow"], cc.WINDOW)
        # Each answers with its final answer until a step scripts it otherwise.
        self.assertEqual(w.doubles[cc.TG].told[-1][1]["steps"], [])

    def test_the_rows_name_each_step_once(self):
        self.assertEqual(sorted(cc.STEP.values()), sorted(cc.APPLIED.values()))
        self.assertEqual(set(cc.STEP), set(cc.SUPPORTS))

    def test_every_job_of_area_6_3(self):
        w = self.w
        cc.project(w, "pa")
        cc.project(w, "pb")
        cc.project(w, "pa")  # declared once
        projects = [m for m in w._api.applied if m["kind"] == "Project"]
        self.assertEqual([(m["metadata"]["name"], m["metadata"]["version"]) for m in projects],
                         [("pa", 1), ("pb", 1)])
        w.classes[cc.REPORTER] = "reads"
        plain = cc.node(w, cc.TG)
        probe = cc.node(w, cc.TG, [cc.REPORTER])
        self.assertEqual((plain["instructions"], plain["task"]), (probe["instructions"], probe["task"]))
        for name, project, spec in (("ja1", "pa", plain), ("jb1", "pb", probe), ("js1", "pa", cc.node(w, "srv"))):
            with self.subTest(job=name):
                doc = w.job_doc(name, [(pj.NODE, spec)], model=spec["model"])
                doc["metadata"]["project"] = project
                self.assertValid(doc)
                node = doc["spec"]["nodes"][0]
                self.assertEqual(node["instructions"], cc.prefix(w)["instructions"])

    def test_the_probes_script_calls_never_twice_the_same(self):
        w = self.w
        cc.script(w, cc.TG, cc.PROBE_CALLS)
        steps = w.doubles[cc.TG].told[-1][1]["steps"]
        self.assertEqual(len(steps), cc.PROBE_CALLS)
        args = [s["call"]["arguments"]["q"] for s in steps]
        self.assertEqual(len(set(args)), len(args))
        self.assertGreaterEqual(cc.PROBE_JOBS * (cc.PROBE_CALLS + 1), 1000)

    def test_requests_are_read_by_their_attempt(self):
        w = self.w
        w.doubles[cc.TG].got = [entry(1, "a1"), entry(2, "b1"), entry(3, "a2"), entry(4, None)]
        by_job = {"ja1": {"a1", "a2"}, "jb1": {"b1"}}
        with mock.patch.object(cc, "attempts", lambda w, name: by_job[name]):
            self.assertEqual([e["n"] for e in cc.requests_of(w, cc.TG, "ja1")], [1, 3])
            self.assertEqual([e["n"] for e in cc.requests_of(w, cc.TG, "ja1", "jb1")], [1, 2, 3])

    def test_hits_and_the_same_prefix(self):
        got = [entry(1, "b1"), entry(2, "b1", cached=True, hit=1)]
        self.assertEqual(cc.hits(got), [(2, 1)])
        cc.same_prefix(got, "from pb")
        with self.assertRaises(AssertionError):
            cc.same_prefix([entry(3, "b1", bare=0)], "from pb")
        with self.assertRaises(AssertionError):
            cc.hits([{"n": 1, "body": {}}])

    def test_only_a_hit_on_another_projects_entry_is_foreign(self):
        w = self.w
        w.cache["projects"] = {"ja1": "pa", "jb1": "pb", "jb2": "pb"}
        by_job = {"ja1": {"a1"}, "jb1": {"b1"}, "jb2": {"b2"}}
        got = [entry(1, "a1"), entry(2, "b1"),
               dict(entry(3, "b1", cached=True, hit=1), owners=[2]),
               dict(entry(4, "b2", cached=True, hit=2), owners=[2, 3]),
               dict(entry(5, "b2", cached=True, hit=2), owners=[1, 4]),
               dict(entry(6, "b1", cached=True, hit=1), owners=[None]),
               entry(7, "x9"), dict(entry(8, "b1", cached=True, hit=1), owners=[7])]
        w.doubles[cc.TG].got = got
        with mock.patch.object(cc, "attempts", lambda w, name: by_job[name]):
            probes = cc.requests_of(w, cc.TG, "jb1", "jb2")
            self.assertEqual(cc.foreign_hits(w, cc.TG, probes, "pb"),
                             [(5, [(1, "pa")]), (6, [(None, "no job of the scenario")]),
                              (8, [(7, "no job of the scenario")])])
            with self.assertRaisesRegex(AssertionError, "no owner"):
                cc.foreign_hits(w, cc.TG, [entry(9, "b1", cached=True, hit=1)], "pb")

    def test_the_marker_is_read_from_the_first_message(self):
        self.assertEqual(cc.marker_of(entry(1, "a", first="drome-cache-scope: 0123456789abcdef")),
                         "0123456789abcdef")
        self.assertIsNone(cc.marker_of(entry(1, "a")))
        self.assertIsNone(cc.marker_of(entry(1, "a", first="drome: summarise")))
        # Issue #111: the marker is the first line of the one system message.
        self.assertEqual(cc.marker_of(entry(1, "a", first="drome-cache-scope: 0123456789abcdef\n\n"
                                                         "the given prefix")),
                         "0123456789abcdef")

    def test_the_scope_is_sixteen_hex_characters(self):
        w = self.w
        answers = {"pa": {"name": "pa", "cacheScope": "0123456789abcdef"}, "pb": {"name": "pb"},
                   "pc": {"name": "pc", "cacheScope": "pa"}}
        w._api.project = lambda name: answers[name]
        self.assertEqual(cc.scope(w, "pa"), "0123456789abcdef")
        with self.assertRaisesRegex(AssertionError, "not implemented"):
            cc.scope(w, "pb")
        with self.assertRaises(AssertionError):
            cc.scope(w, "pc")

    def test_the_jobs_a_world_knows(self):
        w = self.w
        w.job_id = "j000000000001"
        w.helper_jobs = ["j000000000002"]
        w.proj["jobs"] = {"ja1": {"name": "ja1", "answer": {"job": "j000000000003"},
                                  "job": "j000000000003"}}
        w.cache["jobs"] = ["ja1"]
        self.assertEqual(w.known_jobs(), {"j000000000001", "j000000000002", "j000000000003"})

    # --- BS-392 (fixes-4, issue #143)

    def test_the_typed_rows_are_the_rows(self):
        self.assertEqual(set(types.CACHE_SUPPORTS), set(cc.SUPPORTS))
        self.assertEqual(set(types.CACHE_APPLIED), set(cc.APPLIED))

    def test_tm_supporting_each_row_validates(self):
        w = self.w
        for supports in cc.SUPPORTS.values():
            w.caches["tm"] = {"supports": list(supports)}
            m = w.model_manifest("tm")
            self.assertEqual(m["spec"]["cache"], {"supports": supports})
            self.assertValid(m)

    def test_unmarked_takes_out_what_each_step_adds(self):
        built = request([{"role": "system", "content": "drome: your drome alias is tm\n\nthe prefix"},
                         {"role": "user", "content": "the task"}])
        plain = cc.canonical(built)
        for step in ("namespace", "salt", "none", "marker alone"):
            with self.subTest(step=step):
                sent = cc.canonical(added(built, step))
                self.assertGreater(len(sent), len(plain))
                self.assertEqual(cc.unmarked_bytes(sent), len(plain))
        self.assertEqual(cc.unmarked_bytes(plain), len(plain))

    def test_the_second_result_brings_the_third_request_to_the_target(self):
        for step in ("namespace", "salt", "none"):
            with self.subTest(step=step):
                first, second, third = conversation(step, cc.FIRST_RESULT, None)
                size, found = cc.second_result_size(first, second)
                _, _, third = conversation(step, cc.FIRST_RESULT, size)
                self.assertEqual(cc.unmarked_bytes(third), cc.FIT_TARGET, found)
                self.assertEqual(cc.tokens(cc.FIT_TARGET), cc.FIT_BUDGET - 1)
                # Within the budget as drome counted before the fix; over it as sent.
                self.assertGreater(cc.tokens(len(third)), cc.FIT_BUDGET)

    def test_the_sizing_holds_answers_and_lets_go(self):
        w = self.w
        first, second, _ = conversation("salt", cc.FIRST_RESULT, None)
        probe = Server("mcp://127.0.0.1:9593/mcp", [{"arguments": {"q": 1}},
                                                    {"arguments": {"q": cc.FIT_CALL}}])
        w.doubles["probe-reads"] = probe
        w.doubles["tm"] = Server("http://127.0.0.1:9590/v1", [
            {"n": 1, "raw": base64.b64encode(first).decode()},
            {"n": 2, "raw": base64.b64encode(second).decode()}])
        fit = cc.FitAtBudget(w, "tm", "probe-reads")
        sized = fit.check()
        told = [name for name, _ in probe.told]
        self.assertEqual(told, ["hold", "answer", "release"])
        self.assertEqual(probe.told[0][1], {"match": {"q": cc.FIT_CALL}})
        result = probe.told[1][1]["results"][0]
        self.assertEqual(len(result), sized["result"])
        _, _, third = conversation("salt", cc.FIRST_RESULT, len(result))
        self.assertEqual(cc.unmarked_bytes(third), cc.FIT_TARGET)

    def test_the_sizing_fails_the_scenario_when_it_cannot_size(self):
        w = self.w
        w.doubles["probe-reads"] = Server("mcp://127.0.0.1:9593/mcp", [{"arguments": {"q": 2}}])
        w.doubles["tm"] = Server("http://127.0.0.1:9590/v1", [])
        fit = cc.FitAtBudget(w, "tm", "probe-reads")
        with self.assertRaisesRegex(AssertionError, "could not be sized"):
            fit.check()
        self.assertEqual([n for n, _ in w.doubles["probe-reads"].told], ["hold", "release"])


SCOPE = "0123456789abcdef"


def request(messages):
    return {"model": "tm", "messages": messages, "stream": True,
            "stream_options": {"include_usage": True}}


def added(body, step):
    """The body as drome's cache step sends it (code/crates/drome/src/cache.rs)."""
    body = json.loads(json.dumps(body))
    if step == "namespace":
        body["cache_salt"] = SCOPE
        return body
    msgs = body["messages"]
    if step == "marker alone":
        msgs.insert(0, {"role": "system", "content": f"{cc.MARKER}{SCOPE}"})
        return body
    msgs[0]["content"] = f"{cc.MARKER}{SCOPE}\n\n{msgs[0]['content']}"
    if step == "none":
        body["cache_prompt"] = False
    return body


def conversation(step, first_result, second_result):
    """The bytes of three step requests as tm receives them: the fixed parts, then each call and
    its result appended, as drome lays a round out."""
    fixed = [{"role": "system", "content": "drome: your drome alias is tm\n\nthe given prefix"},
             {"role": "user", "content": "the task"}]

    def round_of(i, size):
        return [{"role": "assistant", "content": None,
                 "tool_calls": [{"id": f"call-{i}-0", "type": "function",
                                 "function": {"name": "probe-reads", "arguments": f'{{"q":{i}}}'}}]},
                {"role": "tool", "tool_call_id": f"call-{i}-0", "content": "r" * size}]

    one = fixed + round_of(1, first_result)
    two = one + round_of(2, second_result or 0)
    return tuple(cc.canonical(added(request(m), step)) for m in (fixed, one, two))


if __name__ == "__main__":
    unittest.main()
