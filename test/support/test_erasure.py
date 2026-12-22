# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/erasure.py and the steps of area 6.5 (test/steps/erasure.py): the manifests they
build against SCHEMA.yaml, the survey of what the jobs held, and the readings of drome's answers. No
drome is needed: the world's API is the recorder of test_projects.py, which admits what validates,
with the reads of this area answered from what each test gives it."""
import json
import shutil
import tempfile
import unittest

from support import erasure as er
from support import exports as ex
from support.client import Api
from support.records import Log
from support.test_manifests import CLASSES, Endpoint, validator
from support.test_projects import Offline, Recorder
from support.world import World

D1, D2, D3, D4 = "1" * 64, "2" * 64, "3" * 64, "4" * 64
PRIVATE = {"confidentiality": {"level": "private", "principal": "p-4711"}, "use": [],
           "integrity": "trusted"}
BOTH = {"confidentiality": {"level": "private", "principal": ["p-1", "p-4711"]}, "use": [],
        "integrity": "trusted"}
PUBLIC = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}


def node_of(doc, name):
    return [n for n in doc["spec"]["nodes"] if n["name"] == name][0]


class Reads(Recorder):
    """The recorder, answering this area's reads from `labels`, `logs` and `lineages`."""

    def __init__(self, test):
        super().__init__(test)
        self.labels_of, self.logs, self.lineages, self.seams, self.n = {}, {}, {}, [], 0

        class NotFound(Exception):
            pass
        self.drome.NotFound = NotFound

    def absent(self):
        return (self.drome.Refused, self.drome.NotFound)

    def labels(self, digest):
        if digest not in self.labels_of:
            raise self.drome.NotFound(digest)
        return self.labels_of[digest]

    def view(self, job=None, show="all", after=0):
        assert show == "log", show
        return {"records": self.logs[job]}

    def lineage(self, digest):
        return self.lineages[digest]

    def import_artifact(self, dataset, data):
        self.n += 1
        return {"digest": f"{self.n:064x}"}

    def seam(self, name, *args, **kwargs):
        self.seams.append((name, args, kwargs))


def record(seq, kind, **body):
    return {"seq": seq, "kind": kind, "at": "2026-10-06T00:00:00.000Z", "body": body,
            "hash": f"{seq:064x}", "prev": f"{seq - 1:064x}"}


class ErasureHolds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="erasure-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.__class__ = Offline
        w._api = Reads(self)
        w.classes = dict(CLASSES)
        w.doubles = {t: Endpoint(f"mcp://127.0.0.1:{9600 + i}/mcp") for i, t in enumerate(CLASSES)
                     if CLASSES[t] != "sandbox"}
        w.doubles["tm"] = Endpoint("http://127.0.0.1:9690/v1")
        w.models = ["tm"]
        w.built = {"2.5", "6.1", "6.2", "6.5"}
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        w.classes[er.PRIVATE_TOOL] = "reads"
        w.doubles[er.PRIVATE_TOOL] = Endpoint("mcp://127.0.0.1:9680/mcp")
        w.settings[er.PRIVATE_TOOL] = {"source": PRIVATE}
        self.w = w

    def assertValid(self, manifest):
        errors = sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def test_every_manifest_of_area_6_5(self):
        """BS-231's and BS-284's jobs of pa and pb, BS-233's of default, BS-232's aggregate and
        release over the Datasets, and BS-234's three jobs; the tool, the Datasets and the
        approver's Policy."""
        w = self.w
        self.assertValid(w.tool_manifest(er.PRIVATE_TOOL))
        for name, digest_of in (("ds-p-4711", "p-4711"), ("ds-p-1", "p-1")):
            er.dataset(w, name, digest_of)
        datasets = [m for m in w._api.applied if m["kind"] == "Dataset"]
        self.assertEqual([m["spec"]["labels"]["confidentiality"]["principal"] for m in datasets],
                         ["p-4711", "p-1"])
        items = {n: w.imported[n][-1] for n in ("ds-p-4711", "ds-p-1")}
        docs = [er.private_job_doc(w, "jpa-1", er.PA), er.private_job_doc(w, "jpb-1", er.PB),
                er.private_job_doc(w, "jkept", er.DEFAULT), er.aggregate_job_doc(w, items),
                er.release_job_doc(w, "jrel", er.DEFAULT, {"dataset": "ds-p-4711",
                                                          "digest": items["ds-p-4711"]}),
                er.release_job_doc(w, "jr-released", er.DEFAULT, None),
                er.public_job_doc(w, "jr-public", er.DEFAULT)]
        for doc in docs:
            with self.subTest(job=doc["metadata"]["name"]):
                self.assertValid(doc)
        private = docs[0]
        self.assertEqual(private["metadata"]["project"], "pa")
        self.assertEqual(private["spec"]["result"], er.READER)
        self.assertEqual(node_of(private, er.READER)["inputs"], [{"from": er.PRIVATE}])
        self.assertEqual(node_of(private, er.PRIVATE)["tools"], [er.PRIVATE_TOOL])
        agg = docs[3]
        self.assertEqual(node_of(agg, er.AGGREGATE)["inputs"],
                         [{"dataset": "ds-p-4711"}, {"dataset": "ds-p-1"}])
        for rel in docs[4:6]:
            self.assertEqual(rel["spec"]["result"], er.DECLASSIFY)
            self.assertEqual(node_of(rel, er.DECLASSIFY)["graphRole"], "declassify")
            self.assertEqual(node_of(rel, er.DECLASSIFY)["declassifyTo"], er.INTERNAL)
            self.assertEqual(rel["spec"]["policy"], "approve-default")
        self.assertEqual(node_of(docs[4], er.PRIVATE)["inputs"], [{"dataset": "ds-p-4711"}])
        self.assertNotIn("inputs", node_of(docs[5], er.PRIVATE))
        policies = [m for m in w._api.applied if m["kind"] == "Policy"]
        self.assertEqual(len(policies), 1)
        self.assertEqual(policies[0]["spec"]["approvers"], [w.me()])

    def test_the_projects_of_bs_231_and_bs_284(self):
        from support import projects as pj
        w = self.w
        pj.set_project(w, er.PA, as_owner_only=True)
        pj.set_project(w, er.PB, as_owner_only=True, extra={"storage": {"detailLogsHost": er.HOST_B}})
        pj.set_project(w, er.PA, as_owner_only=True, extra={"storage": {"detailLogsHost": "h2"}})
        projects = [m for m in w._api.applied if m["kind"] == "Project"]
        self.assertEqual([(m["metadata"]["name"], m["metadata"]["version"]) for m in projects],
                         [("pa", 1), ("pb", 1), ("pa", 2)])
        self.assertEqual(projects[1]["spec"]["storage"], {"detailLogsHost": "hb"})

    def survey(self):
        """Two jobs: one of pa whose call c1 returned D2, private, in its detail on h1, and whose
        output D3 read D2; one of pb whose call c2's own catalogue labels are private, and whose
        output D4 is public. D1 is public, and "f"*64 has no labels."""
        w, api = self.w, self.w._api
        api.labels_of = {D1: PUBLIC, D2: PRIVATE, D3: BOTH, D4: PUBLIC}
        api.logs = {
            "job-a": [record(1, "intent", call="c1", arguments=D1),
                      record(2, "settlement", call="c1", output=D2),
                      record(3, "catalogue", call="c1", host="h1", digest="e" * 64, labels=PUBLIC),
                      record(4, "read", attempt="a1", artifact=D2, **{"as": "call-output"}),
                      record(5, "publication", node="p1", artifact=D3, labels=BOTH),
                      record(6, "admitted", declaration="f" * 64)],
            "job-b": [record(1, "intent", call="c2", arguments=D1),
                      record(2, "catalogue", call="c2", host="hb", digest="d" * 64, labels=PRIVATE),
                      record(3, "catalogue", call="c3", host="hb", digest="c" * 64, labels=PUBLIC),
                      record(4, "publication", node="n1", artifact=D4, labels=PUBLIC)]}
        api.lineages = {D3: {"artifact": D3, "job": "job-a", "node": "p1", "attempt": "a1",
                             "reads": [{"artifact": D2, "as": "call-output"}]}}
        ex.state(w)["jobs"] = {"ja": {"name": "ja", "project": "pa", "job": "job-a"},
                               "jb": {"name": "jb", "project": "pb", "job": "job-b"},
                               "jx": {"name": "jx", "project": "pa", "job": None}}
        er.state(w)["principal"] = "p-4711"
        return er.survey(w, "p-4711")

    def test_the_survey_finds_what_was_private_and_who_handled_it(self):
        s = self.survey()
        self.assertEqual(s["private"], {D2: {"pa"}, D3: {"pa"}})
        self.assertIsNone(s["labels"]["f" * 64])
        self.assertEqual(s["outputs"], {D3: ("ja", "p1")})
        self.assertEqual(sorted((e["job"], e["call"], e["host"]) for e in s["handled"]),
                         [("job-a", "c1", "h1"), ("job-b", "c2", "hb")])
        self.assertEqual(s["lineage"][D3]["reads"], [{"artifact": D2, "as": "call-output"}])
        er.state(self.w)["survey"] = s
        self.assertEqual(er.private_digests(self.w), [D2, D3])
        with self.assertRaisesRegex(AssertionError, "no artifact private"):
            er.private_digests(self.w, "pb")
        self.assertEqual([e["call"] for e in er.handled(self.w, "hb")], ["c2"])
        with self.assertRaisesRegex(AssertionError, "no catalogue entry on h9"):
            er.handled(self.w, "h9")

    def test_the_logs_are_snapshot_by_seq(self):
        self.survey()
        snap = er.snapshot_logs(self.w)
        self.assertEqual(sorted(snap), ["ja", "jb"])
        self.assertEqual(snap["ja"][2], ("settlement", f"{2:064x}", '{"call":"c1","output":"' + D2 + '"}'))
        self.w._api.logs["job-b"][0]["hash"] = None
        with self.assertRaisesRegex(AssertionError, "carries no hash"):
            er.snapshot_logs(self.w)

    def test_labels_are_compared_as_sets(self):
        self.assertEqual(er.norm(PRIVATE)["confidentiality"]["principal"], ["p-4711"])
        self.assertEqual(er.norm({"confidentiality": {"level": "private", "principal": ["p-4711", "p-1"]},
                                  "use": ["b", "a"], "integrity": "trusted"}),
                         er.norm({**BOTH, "use": ["a", "b"]}))
        self.assertTrue(er.private_to(BOTH, "p-1") and er.private_to(BOTH, "p-4711"))
        self.assertFalse(er.private_to(PUBLIC, "p-4711"))
        self.assertFalse(er.private_to(None, "p-4711"))
        self.assertFalse(er.private_to({"confidentiality": {"level": "internal", "principal": "p-4711"}},
                                       "p-4711"))
        self.assertEqual(sorted(er.digests_in({"a": [D1, {"b": D2}], "c": "x" * 64, "d": 3})), [D1, D2])

    def test_an_erased_reference_is_drome_s_410_naming_the_erasure(self):
        w = self.w
        er.state(w).update(id="er-1", principal="p-4711")
        erased = {"status": 410, "error": "http-410",
                  "body": {"erased": {"erasure": "er-1", "principal": "p-4711", "at": "t", "by": "o"}}}
        er.assert_erased(w, erased, "x")
        for wrong in ({"data": b"content"}, {"status": 404, "error": "not-found", "body": {}},
                      {"status": 410, "error": "dropped", "body": {"retention": {}}},
                      {"status": 410, "body": {"erased": {"erasure": "er-2", "principal": "p-4711"}}},
                      {"status": 410, "body": {"erased": {"erasure": "er-1", "principal": "p-1"}}}):
            with self.subTest(answer=wrong), self.assertRaises(AssertionError):
                er.assert_erased(w, wrong, "x")
        er.assert_content({"data": b""}, "x")
        with self.assertRaises(AssertionError):
            er.assert_content(erased, "x")

    def test_the_erasure_and_its_hosts_are_read_in_each_shape(self):
        row = {"id": "er-1", "principal": "p-4711",
               "reached": {"artifacts": [D2], "detail": [{"job": "job-a", "call": "c1", "host": "h1"}]},
               "notReached": [{"host": "h2", "entries": [{"job": "job-b", "call": "c2"}]}]}
        self.assertEqual(er.erasure_of(row), row)
        self.assertEqual(er.erasure_of({"erasure": row}), row)
        with self.assertRaises(AssertionError):
            er.erasure_of({"principal": "p-4711"})
        self.assertEqual(er.not_reached(row, "h2"), {("job-b", "c2")})
        self.assertEqual(er.not_reached(row, "h1"), set())
        with self.assertRaises(AssertionError):
            er.not_reached({"id": "er-1"}, "h2")
        self.assertEqual(er.reached_detail(row), {("job-a", "c1", "h1")})
        self.assertEqual(er.erasures({"erasures": [row]}), [row])
        self.assertEqual(er.erasures([]), [])
        with self.assertRaises(AssertionError):
            er.erasures("er-1")

    def test_releases_are_read_in_each_shape(self):
        self.assertEqual(er.releases({"principal": "p-4711", "releases": [{"digest": D1}, {"digest": D2}]}),
                         [D1, D2])
        self.assertEqual(er.releases([]), [])
        for wrong in ({"releases": [{"job": "j"}]}, D1, {"releases": D1}):
            with self.subTest(answer=wrong), self.assertRaises(AssertionError):
                er.releases(wrong)

    def test_a_request_not_the_owner_s_is_refused_403(self):
        w = self.w
        er.state(w)["request"] = {"user": "sa", "principal": "p-4711", "got": {"refused": {
            "status": 403, "error": "refused", "reasons": ["not-the-owner"], "body": {}}}}
        er.assert_request_refused(w)
        for got in ({"ok": {"id": "er-1"}},
                    {"refused": {"status": 403, "error": "not-a-member", "reasons": [], "body": {}}},
                    {"refused": {"status": 404, "error": "not-the-owner", "reasons": [], "body": {}}}):
            er.state(w)["request"]["got"] = got
            with self.subTest(got=got), self.assertRaises(AssertionError):
                er.assert_request_refused(w)

    def test_a_host_is_made_unavailable_through_its_seam(self):
        w = self.w
        er.hosts(w).add("h2")
        er.host_unavailable(w, "h2")
        er.host_unavailable(w, "h2", unavailable=False)
        self.assertEqual(w._api.seams, [("host_unavailable", (), {"host": "h2", "unavailable": True}),
                                        ("host_unavailable", (), {"host": "h2", "unavailable": False})])

    def test_detail_resolution_reads_a_refusal_as_an_answer(self):
        class Refused(Exception):
            def __init__(self, status, body):
                self.status, self.body, self.error = status, body, f"http-{status}"

        class NotReachable(Exception):
            pass

        class Raw:
            def __init__(self, answer):
                self.answer = answer

            def detail(self, job, call):
                if isinstance(self.answer, Exception):
                    raise self.answer
                return self.answer

        api = Api.__new__(Api)
        api.drome = type("drome", (), {"Refused": Refused, "NotReachable": NotReachable})
        api.raw = Raw(Refused(410, {"erased": {"erasure": "er-1"}}))
        self.assertEqual(api.detail_resolution("j", "c"),
                         {"status": 410, "error": "http-410", "body": {"erased": {"erasure": "er-1"}}})
        api.raw = Raw(b"detail")
        self.assertEqual(api.detail_resolution("j", "c"), {"data": b"detail"})
        api.raw = Raw({"lines": 1})
        self.assertEqual(json.loads(api.detail_resolution("j", "c")["data"]), {"lines": 1})
        api.raw = Raw(NotReachable("gone"))
        with self.assertRaisesRegex(AssertionError, "not reachable"):
            api.detail_resolution("j", "c")

    def test_the_log_s_records_parse_as_the_steps_read_them(self):
        log = Log([record(2, "erased", erasure="er-1", principal="p-4711"), record(1, "intent", call="c1")])
        self.assertEqual([r["kind"] for r in log.records], ["intent", "erased"])
        self.assertEqual(log.kind("erased")[0]["body"]["erasure"], "er-1")

    def test_the_step_fails_until_the_area_is_built(self):
        w = self.w
        er.require(w)
        w.built = {"2.5", "6.1", "6.2"}
        with self.assertRaisesRegex(AssertionError, "not implemented.*6.5"):
            er.require(w)
        w.built = {"2.5"}
        with self.assertRaisesRegex(AssertionError, "not implemented"):
            er.require(w)

    def test_the_principal_is_one_per_scenario(self):
        w = self.w
        er.private_tool(w, "p-4711")
        er.private_tool(w, "p-4711")
        with self.assertRaisesRegex(AssertionError, "not to p-1"):
            er.private_tool(w, "p-1")


class Scripted(Endpoint):
    """A double's endpoint that keeps what it was told through control()."""

    def __init__(self, endpoint):
        super().__init__(endpoint)
        self.told = []

    def control(self, what, body):
        self.told.append((what, body))


class Store:
    """An API whose store holds `data` by digest, and answers `erased` for the rest: what
    resolution() and question() answer."""

    def __init__(self, data, questions=None, erased=None):
        self.data, self.questions, self.erased = data, questions or {}, erased

    def resolution(self, digest):
        if digest in self.data:
            return {"data": json.dumps(self.data[digest]).encode()}
        return {"status": 410, "error": "erased", "body": {"erased": self.erased}}

    def question(self, job, question):
        return self.questions[question]


class WrittenTextHolds(unittest.TestCase):
    """BS-320: the four jobs that write the texts, and the readings of their records (OQ-22). The
    world is ErasureHolds', with the doubles the jobs script."""

    setUpClass = ErasureHolds.__dict__["setUpClass"]
    assertValid = ErasureHolds.assertValid

    def setUp(self):
        ErasureHolds.setUp(self)
        w = self.w
        for name, port in (("tm", 9690), ("tj", 9691), ("probe-reads", 9692)):
            w.doubles[name] = Scripted(f"http://127.0.0.1:{port}/v1")
        w.models = ["tm", "tj"]

    def test_the_four_jobs_of_bs_320_validate_and_write_the_marker(self):
        w = self.w
        er.private_tool(w, "p-4711")
        docs = er.text_docs(w, "M-1")
        self.assertEqual([d["metadata"]["name"] for d in docs], [er.ASK, er.CONCERN, er.COMPLAIN, er.JUDGED])
        for doc in docs:
            with self.subTest(job=doc["metadata"]["name"]):
                self.assertValid(doc)
                self.assertEqual(doc["metadata"]["project"], er.DEFAULT)
        self.assertValid(w.model_manifest("tj"))
        applied = {(m["kind"], m["metadata"]["name"]) for m in w._api.applied}
        self.assertIn(("Check", er.UNDECIDED), applied)
        self.assertNotIn(("Policy", "approve-default"), applied)  # no closed area's policy changes
        policy = [m for m in w._api.applied if m["kind"] == "Policy"]
        self.assertEqual([m["metadata"]["name"] for m in policy], [er.TEXT_POLICY])
        self.assertEqual(policy[0]["spec"]["approvers"], [w.me()])
        self.assertEqual(policy[0]["spec"]["readers"], [{"principal": "p-4711", "people": [w.me()]}])
        ask, concern, complain, judged = docs
        self.assertEqual(ask["spec"]["policy"], er.TEXT_POLICY)
        self.assertEqual(concern["spec"]["policy"], er.TEXT_POLICY)
        self.assertEqual(node_of(concern, er.AGENT)["model"], "tm")
        self.assertEqual(node_of(concern, er.AGENT)["tools"], [er.PRIVATE_TOOL])
        self.assertEqual(node_of(complain, er.READER)["inputs"], [{"from": er.PRIVATE}])
        self.assertEqual(judged["spec"]["accepts"]["checks"], [er.UNDECIDED])
        self.assertEqual(judged["spec"]["accepts"]["judge"], "tj")
        concerned = w.doubles["tm"].told[-1][1]["steps"][1]["calls"]
        self.assertEqual(concerned[1]["arguments"], {"call": "tc-c1", "reason": "M-1-concern"})
        self.assertEqual(concerned[0]["name"], er.PRIVATE_TOOL)
        decided = w.doubles["tj"].told[-1][1]["steps"][0]["call"]["arguments"]
        self.assertEqual(decided, {"decision": "accept", "reason": "M-1-judge"})
        answer = w.doubles["probe-reads"].told[-1]
        self.assertEqual(answer[0], "answer")
        self.assertIn("complain:M-1-complaint", answer[1]["results"][0])

    def test_the_asker_fails_underspecified_with_the_marker_until_answered(self):
        script = er.asks("M-1")
        self.assertIn(f"call {er.PRIVATE_TOOL} q=1", script)
        self.assertIn("*M-1-answer*)", script)
        body = json.loads(script.split("/v1/tool/call '")[1].split("'")[0])
        self.assertEqual(body, {"tool": "drome_fail", "arguments": {
            "class": "underspecified", "reason": "M-1-why", "options": ["M-1-yes", "M-1-no"]}})

    def test_written_text_is_read_through_text_or_inline(self):
        from support.records import written
        api = Store({D1: {"reason": "R"}, D2: {"answer": "A", "note": "N"}})
        self.assertEqual(written(api, record(1, "supersession", reason={"complaint": "c", "by": "n"},
                                             text=D1)), {"reason": "R"})
        self.assertEqual(written(api, record(2, "answer", question="q", text=D2)), {"answer": "A", "note": "N"})
        # A drome before OQ-22's build held the text inline.
        self.assertEqual(written(api, record(3, "supersession", reason={"text": "T"})), {"reason": "T"})
        self.assertEqual(written(api, record(4, "acceptance", judge={"outcome": "abstain", "reason": "J"})),
                         {"judgeReason": "J"})
        self.assertEqual(written(api, record(5, "answer", answer="allow"))["answer"], "allow")
        with self.assertRaisesRegex(AssertionError, "does not resolve"):
            written(api, record(6, "answer", text=D3))

    def test_a_text_must_be_a_digest_and_leave_nothing_inline(self):
        def t(kind, **body):
            return {"name": "jt", "record": record(1, kind, **body)}
        self.assertEqual(er.text_digest(t("supersession", reason={"complaint": "c", "by": "n"}, text=D1)), D1)
        self.assertEqual(er.text_digest(t("acceptance", judge={"outcome": "accept"}, text=D1)), D1)
        with self.assertRaisesRegex(AssertionError, "holds no text digest"):
            er.text_digest(t("attempt-ended", reason="M-1-why"))
        with self.assertRaisesRegex(AssertionError, "still holds written text"):
            er.text_digest(t("question", needed="how", text=D1))
        with self.assertRaisesRegex(AssertionError, "still holds written text"):
            er.text_digest(t("supersession", reason={"complaint": "c", "text": "M"}, text=D1))

    def test_a_text_holds_the_marker_in_a_string_or_a_list(self):
        self.assertTrue(er.holds("x M-1-why", "M-1"))
        self.assertTrue(er.holds(["a", "M-1-no"], "M-1"))
        self.assertFalse(er.holds(None, "M-1"))
        self.assertFalse(er.holds({"why": "M-1"}, "M-1"))

    def test_an_erased_text_and_question_name_the_erasure(self):
        w = self.w
        er.private_tool(w, "p-4711")
        erased = {"erasure": "7", "principal": "p-4711", "at": "2026-10-07T00:00:00.000Z", "by": "owner"}
        er.state(w).update(id="7", texts=[{"name": er.ASK, "job": "j", "record": record(1, "question"),
                                            "digest": D1, "question": "q1"}])
        w._api = Store({}, {"q1": {"question": "q1", "erased": erased}}, erased)
        er.assert_texts_erased(w)
        w._api = Store({}, {"q1": {"question": "q1", "why": "M-1-why", "erased": erased}}, erased)
        with self.assertRaisesRegex(AssertionError, "still answers"):
            er.assert_texts_erased(w)
        w._api = Store({D1: {"why": "M-1-why"}}, {"q1": {"erased": erased}}, erased)
        with self.assertRaisesRegex(AssertionError, "resolves to content"):
            er.assert_texts_erased(w)


def acting_log(order=("c1", "read", "c2"), settled=("c-1", "c-2")):
    """BS-322's log: a1's attempt calls probe-acts as c-1, probe-private as c-r, probe-acts as c-2,
    in `order`; the calls `settled` are settled."""
    targets = {"c1": ("c-1", er.ACT_TOOL, D1), "read": ("c-r", er.PRIVATE_TOOL, D3),
               "c2": ("c-2", er.ACT_TOOL, D2)}
    out = [record(1, "attempt-started", node="a1", attempt="att-1")]
    for which in order:
        call, tool, args = targets[which]
        out.append(record(len(out) + 1, "intent", call=call, attempt="att-1", arguments=args,
                          target={"kind": "tool", "name": tool, "version": 1}))
        if call in settled or which == "read":
            out.append(record(len(out) + 1, "settlement", call=call))
    return out


class ActReleases(unittest.TestCase):
    """BS-322: the job of a1, its calls found by their intents, and the release query's entries
    matched to them (OQ-19). The world is ErasureHolds'."""

    setUpClass = ErasureHolds.__dict__["setUpClass"]
    assertValid = ErasureHolds.assertValid

    def setUp(self):
        ErasureHolds.setUp(self)
        from types import SimpleNamespace
        self.context = SimpleNamespace(world=self.w)

    def acted(self, log):
        w = self.w
        ex.state(w).setdefault("jobs", {})[er.ACTING] = {"name": er.ACTING, "job": "j-act"}
        w._api.logs["j-act"] = log
        er.acted(w, "a1", er.ACT_TOOL, "c1", "c2")

    def test_the_job_of_a1_validates_and_acts_reads_acts(self):
        w = self.w
        er.effect_node(w, "a1", er.ACT_TOOL)
        tool = [m for m in w._api.applied if m["kind"] == "Tool" and m["metadata"]["name"] == er.ACT_TOOL]
        self.assertEqual(tool[-1]["spec"]["calls"][er.ACT_TOOL]["targetArg"], "device")
        self.assertValid(tool[-1])
        er.private_tool(w, "p-4711")
        doc = er.acting_job_doc(w, "a1", er.ACT_TOOL, "c1", "c2")
        self.assertValid(doc)
        self.assertEqual((doc["metadata"]["project"], doc["spec"]["result"]), ("default", "a1"))
        a1 = node_of(doc, "a1")
        self.assertEqual((a1["executes"], a1["touches"], a1["tools"]),
                         ("program", "effect", [er.ACT_TOOL, er.PRIVATE_TOOL]))
        self.assertEqual(a1["approval"], {"mode": "preApproved", "tools": [er.ACT_TOOL],
                                          "targets": [er.ACT_TARGET], "count": 2})
        script = a1["program"]["command"][2]
        at = [script.index(s) for s in (f"call {er.ACT_TOOL} device={er.ACT_TARGET} call=c1",
                                        f"call {er.PRIVATE_TOOL} ",
                                        f"call {er.ACT_TOOL} device={er.ACT_TARGET} call=c2",
                                        "/v1/output")]
        self.assertEqual(at, sorted(at))
        with self.assertRaisesRegex(AssertionError, "not probe-reads"):
            er.effect_node(w, "a1", "probe-reads")

    def test_an_approval_question_fails_the_step(self):
        with self.assertRaisesRegex(AssertionError, "pre-approved"):
            er.no_approval("a1", {"question": "q1", "names": {"call": "c-1"}})
        self.assertIsNone(er.no_approval("a1", {"question": "q2", "names": {"artifact": D1, "to": {}}}))

    def test_c1_and_c2_are_found_by_their_intents_in_order(self):
        self.acted(acting_log())
        calls = er.state(self.w)["calls"]
        self.assertEqual(calls["c1"], {"call": "c-1", "arguments": D1, "job": "j-act"})
        self.assertEqual(calls["c2"], {"call": "c-2", "arguments": D2, "job": "j-act"})
        for log, why in ((acting_log(("c1", "c2", "read")), "between its two calls"),
                         (acting_log(("c1", "read")), "1 calls to probe-acts"),
                         (acting_log(settled=("c-1",)), "c2, the call c-2 .* was not settled")):
            with self.subTest(why=why), self.assertRaisesRegex(AssertionError, why):
                self.acted(log)

    def test_the_release_of_c2_is_found_and_c1_s_is_not(self):
        from steps import erasure as steps
        w = self.w
        self.acted(acting_log())
        result = {"via": "result", "digest": D4, "job": "j-act", "at": "t", "labels": PRIVATE,
                  "erased": None}

        def act(call, digest, **more):
            return dict({"via": "act", "digest": digest, "job": "j-act", "call": call,
                         "tool": "probe-acts@1", "outcome": "settled", "at": "t", "labels": PRIVATE,
                         "erased": None}, **more)
        w._api.releases = lambda principal: {"principal": principal, "releases": [result, act("c-2", D2)]}
        steps.release_query(self.context, "p-4711")
        self.assertEqual(er.state(w)["releases"], [D4, D2])
        steps.returns_call(self.context, "c2")
        steps.not_returned(self.context, "c1")
        failing = [([result], "returns_call", "no entry through an act for c2"),
                   ([dict(act("c-2", D2), via="result")], "returns_call", "no entry through an act"),
                   ([act("c-2", D1)], "returns_call", "names .*digest"),
                   ([act("c-2", D2, outcome="unknown")], "returns_call", "names .*outcome"),
                   ([act("c-2", D2), act("c-1", D1)], "not_returned", "returns c1"),
                   ([act("c-9", D1)], "not_returned", "returns c1")]
        for entries, step, why in failing:
            w._api.releases = lambda principal, e=entries: e
            steps.release_query(self.context, "p-4711")
            with self.subTest(step=step, why=why), self.assertRaisesRegex(AssertionError, why):
                getattr(steps, step)(self.context, "c2" if step == "returns_call" else "c1")
        with self.assertRaisesRegex(AssertionError, "no call c3"):
            steps.not_returned(self.context, "c3")


if __name__ == "__main__":
    unittest.main()
