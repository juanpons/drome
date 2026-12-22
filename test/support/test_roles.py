# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/roles.py and the steps of area 8.1 (test/steps/roles.py): the Roles and the
jobs they build against SCHEMA.yaml, the program naming a Role that the schema refuses as drome
must, the declarations BS-326's growing node creates, and the readings of tm's requests, the
admitted node as resolved and a job's refusal. No drome is needed."""
import base64
import copy
import json
import shutil
import tempfile
import unittest

from support import growth as gr
from support import roles as rl
from support.test_manifests import CLASSES, Endpoint, validator
from support.world import REPORTER, World

IMAGE = "docker.io/drome-test/program:1"


class Received:
    """tm's record of what it received, as roles.py reads it."""

    def __init__(self, entries):
        self.entries = entries

    def received(self):
        return copy.deepcopy(self.entries)


def request(n, user, instructions, tools=(), scope=False):
    messages = [{"role": "system", "content": instructions},
                {"role": "user", "content": "A step of a behaviour test of drome."}]
    if scope:
        messages.insert(0, {"role": "system", "content": "drome-cache-scope: default"})
    body = {"user": user, "messages": messages,
            "tools": [{"type": "function", "function": {"name": t, "description": "a tool"}}
                      for t in tools]}
    return {"n": n, "body": body, "raw": base64.b64encode(json.dumps(body).encode()).decode()}


class RolesHold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="roles-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.classes = dict(CLASSES)
        w.doubles = {t: Endpoint(f"mcp://127.0.0.1:{9800 + i}/mcp")
                     for i, t in enumerate(CLASSES) if CLASSES[t] != "sandbox"}
        w.doubles["tm"] = Endpoint("http://127.0.0.1:9900/v1")
        w.models = ["tm"]
        w.program_image = lambda marker=None: IMAGE
        self.w = w

    def errors(self, manifest):
        return sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))

    def assertValid(self, manifest):
        errors = self.errors(manifest)
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def node_of(self, doc, name):
        return [n for n in doc["spec"]["nodes"] if n["name"] == name][0]

    # --- the Roles

    def test_every_role_validates(self):
        w = self.w
        shapes = {
            "reviewer@1": rl.role_spec(w, "R1", recovery=True),
            "reviewer@2": rl.role_spec(w, "R2", recovery=True),
            "actor": rl.role_spec(w, "M-actor", tools=("probe-acts",)),
            "modelless": rl.role_spec(w, "M-bare", model=None, tools=None),
            "reviewer@3": rl.role_spec(w, "M-owner"),
        }
        for what, spec in shapes.items():
            with self.subTest(what):
                name, _, version = what.partition("@")
                m = rl.manifest(name, int(version or 1), spec)
                self.assertValid(m)
                self.assertEqual(m["kind"], "Role")
        reviewer = shapes["reviewer@1"]
        self.assertIn(w.marker("R1"), reviewer["instructions"])
        self.assertEqual((reviewer["model"], reviewer["tools"]), ("tm", ["probe-reads"]))
        self.assertEqual(reviewer["recovery"], {"transient": {"retries": 1}})
        self.assertNotIn("model", shapes["modelless"])
        self.assertNotIn(w.marker("R1"), shapes["reviewer@2"]["instructions"])

    def test_versions_are_counted_from_what_drome_registered(self):
        w = self.w
        answers = iter([{"kind": "Role", "name": "reviewer", "version": 1, "outcome": "registered"},
                        {"kind": "Role", "name": "reviewer", "outcome": "refused", "reasons": ["x"]},
                        {"kind": "Role", "name": "reviewer", "version": 2, "outcome": "registered"}])
        sent = []

        def apply_as(world, user, manifests):
            sent.append((user, manifests[0]["metadata"]["version"]))
            return [next(answers)]
        original = rl.pj.apply_as
        rl.pj.apply_as = apply_as
        self.addCleanup(setattr, rl.pj, "apply_as", original)
        rl.submit(w, "reviewer", rl.role_spec(w, "R1"))
        rl.submit(w, "reviewer", rl.role_spec(w, "M-agent"), user=rl.AGENT)
        rl.submit(w, "reviewer", rl.role_spec(w, "M-member"), user=rl.MEMBER)
        self.assertEqual(sent, [(rl.OWNER, 1), (rl.AGENT, 2), (rl.MEMBER, 2)])
        self.assertEqual(rl.state(w)["versions"]["reviewer"], [1, 2])
        self.assertEqual(rl.state(w)["by"]["reviewer"], [rl.OWNER, rl.MEMBER])
        self.assertEqual(rl.next_version(w, "reviewer"), 3)

    # --- the jobs

    def test_the_jobs_naming_a_role_validate(self):
        def bs323(w):
            rl.naming(w, "n1", "reviewer")
            rl.naming(w, "n2", "reviewer", tools=[])

        def bs325_not_found(w):
            rl.naming(w, "n1", "no-such-role")

        def bs325_bare(w):
            rl.naming(w, "n1", rl.BARE)

        def bs326(w):
            rl.node(w, "g1")
            gr.grower(w, "g1", gr.ALLOWANCE).update({"tools": ["probe-reads"], "model": "tm"})

        for bs, build in {"BS-323": bs323, "BS-324": lambda w: rl.naming(w, "n1", "reviewer"),
                          "BS-325 not found": bs325_not_found, "BS-325 bare": bs325_bare,
                          "BS-326": bs326}.items():
            with self.subTest(bs):
                self.setUp()
                build(self.w)
                doc = self.w.job_manifest()
                self.assertValid(doc)
                self.assertEqual(doc["metadata"]["name"], "j1")
                for n in doc["spec"]["nodes"]:
                    if "role" in n:
                        # What the Role gives is left to it: the node declares its task alone.
                        self.assertEqual(n["executes"], "agent")
                        self.assertTrue(n["task"])
                        for field in ("instructions", "model", "output"):
                            self.assertNotIn(field, n)
        self.setUp()
        bs323(self.w)
        doc = self.w.job_manifest()
        self.assertNotIn("tools", self.node_of(doc, "n1"))
        self.assertEqual(self.node_of(doc, "n2")["tools"], [])
        self.assertEqual(self.w.node_name, "n1")
        self.assertEqual(list(self.w.extra_nodes), ["n2"])

    def test_a_program_naming_a_role_is_refused_by_the_schema(self):
        """BS-325's third job: drome must refuse it as the schema does (FS-392)."""
        w = self.w
        rl.node(w, "n1")
        w.program("n1")["role"] = "reviewer"
        doc = w.job_manifest()
        node = self.node_of(doc, "n1")
        self.assertEqual((node["executes"], node["role"]), ("program", "reviewer"))
        self.assertIn(REPORTER, node["tools"])
        self.assertTrue(self.errors(doc))
        del node["role"]
        self.assertValid(doc)

    def test_the_declarations_bs_326_creates_validate_as_nodes(self):
        w = self.w
        rl.node(w, "g1")
        gr.grower(w, "g1", gr.ALLOWANCE).update({"tools": ["probe-reads"], "model": "tm"})
        doc = w.job_manifest()
        for name, role in (("c1", "reviewer"), ("c2", "actor")):
            decl = {"name": name, "executes": "agent", "role": role,
                    "task": f"A node {name} created at run time by a behaviour test of drome."}
            step = gr.create(decl)
            self.assertEqual(step["call"]["id"], f"create-{name}")
            with_it = copy.deepcopy(doc)
            with_it["spec"]["nodes"].append(step["call"]["arguments"]["node"])
            self.assertValid(with_it)

    def test_a_node_declaring_no_output_leaves_it_out(self):
        w = self.w
        rl.naming(w, "n1", "reviewer", output=None)
        self.assertNotIn("output", w.job_manifest()["spec"]["nodes"][0])
        rl.naming(w, "n1", "reviewer", output={"schema": {}, "strength": "schema"})
        self.assertEqual(w.job_manifest()["spec"]["nodes"][0]["output"],
                         {"schema": {}, "strength": "schema"})

    # --- tm's requests

    def with_requests(self, entries, attempts):
        """tm with `entries`, and a log whose attempt-started records are `attempts`, {node: [id]}."""
        w = self.w
        w.doubles["tm"] = Received(entries)
        records = [{"seq": i, "kind": "attempt-started", "body": {"node": node, "attempt": a}}
                   for i, (node, a) in enumerate((n, a) for n, ids in attempts.items() for a in ids)]
        from support.records import Log as RecordsLog
        w.log = lambda: RecordsLog(records)

    def test_requests_are_a_nodes_by_its_attempts(self):
        w = self.w
        r1 = rl.instructions(w, "R1")
        self.with_requests([request(1, "a-1", r1, ["probe-reads@1"]),
                            request(2, "a-2", r1, [], scope=True),
                            request(3, "a-9", "other", ["probe-reads"])],
                           {"n1": ["a-1"], "n2": ["a-2"]})
        self.assertEqual([e["n"] for e in rl.requests_of(w, "n1")], [1])
        self.assertEqual([e["n"] for e in rl.requests_of(w, "n2")], [2])
        n1, n2 = rl.requests_of(w, "n1")[0], rl.requests_of(w, "n2")[0]
        self.assertTrue(rl.carries_marker(w, n1, "R1"))
        self.assertTrue(rl.carries_marker(w, n2, "R1"), "past drome's cache marker")
        self.assertFalse(rl.carries_marker(w, n1, "R2"))
        self.assertTrue(rl.defines(n1, "probe-reads"))
        self.assertFalse(rl.defines(n2, "probe-reads"))
        self.assertEqual(rl.attempts_asking(w, "n1"), ["a-1"])
        with self.assertRaises(AssertionError):
            rl.mine(w, "n3")

    def test_a_marker_only_in_the_task_is_not_carried(self):
        w = self.w
        e = request(1, "a-1", "plain instructions")
        e["body"]["messages"][1]["content"] = f"task {w.marker('R1')}"
        self.assertFalse(rl.carries_marker(w, e, "R1"))

    # --- what drome resolved, and refused

    def test_the_node_as_resolved(self):
        w = self.w
        doc = {"name": "n1", "executes": "agent", "instructions": rl.instructions(w, "R1"),
               "task": "t", "model": "shared/tm@1", "tools": ["shared/probe-reads@1"],
               "output": {"schema": {}, "strength": "schema"}}
        self.assertEqual(rl.resolution_problems(w, doc, "n1", "R1", "R2"), [])
        for change, word in (({"role": "reviewer"}, "still names"), ({"tools": []}, "tools"),
                             ({"model": "mr@1"}, "model"), ({"name": "n2"}, "named"),
                             ({"instructions": rl.instructions(w, "R2")}, "marker R1")):
            with self.subTest(word):
                bad = dict(doc, **change)
                self.assertTrue(any(word in p for p in rl.resolution_problems(w, bad, "n1", "R1", "R2")))
        self.assertEqual(rl.bare("default/reviewer@1"), "reviewer@1")
        self.assertEqual(rl.name_only("default/reviewer@1"), "reviewer")

    def test_a_rejection_names_the_node_and_its_reason(self):
        refused = {"kind": "Job", "outcome": "refused",
                   "reasons": ["role-not-found: n1 names reviewer2, /spec/nodes/0/role"]}
        self.assertIsNone(rl.rejection_problems(refused, "n1", ["role-not-found"]))
        self.assertIn("role-incomplete", rl.rejection_problems(refused, "n1", ["role-incomplete"]))
        by_path = dict(refused, reasons=["/spec/nodes/0/role: not allowed for a program"])
        self.assertIsNone(rl.rejection_problems(by_path, "n1", ["role"]))
        nameless = dict(refused, reasons=["role-not-found"])
        self.assertIn("do not name the node", rl.rejection_problems(nameless, "n1", ["role-not-found"]))
        admitted = {"kind": "Job", "outcome": "admitted", "job": "j-1"}
        self.assertIn("expects it refused", rl.rejection_problems(admitted, "n1", []))


if __name__ == "__main__":
    unittest.main()
