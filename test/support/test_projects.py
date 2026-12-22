# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/projects.py, which area 6.1's steps and the earlier areas' members stand on:
the Projects built from the members' entries, what is declared into `shared`, the manifests a
project's steps build against SCHEMA.yaml, and the readings of drome's answers. No drome is needed:
the world's API is a recorder that admits what validates."""
import shutil
import tempfile
import unittest

from support import projects as pj
from support.test_manifests import CLASSES, Endpoint, validator
from support.world import World


class Recorder:
    """Admits every manifest that validates, and keeps what it admitted."""

    def __init__(self, test):
        self.test, self.applied = test, []

        class Drome:
            class Refused(Exception):
                pass

            class NotReachable(Exception):
                pass
        self.drome, self.raw = Drome, self

    def apply(self, manifests):
        for m in manifests:
            self.test.assertValid(m)
            self.applied.append(m)
        return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                             "version": m["metadata"]["version"], "outcome": "registered",
                             "reasons": []} for m in manifests]}


class Offline(World):
    @property
    def api(self):
        return self._api

    def declare(self, manifests):
        return self.api.apply(manifests)


class ProjectsHold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="projects-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.__class__ = Offline
        w._api = Recorder(self)
        w.classes = dict(CLASSES)
        w.doubles = {t: Endpoint(f"mcp://127.0.0.1:{9300 + i}/mcp") for i, t in enumerate(CLASSES)
                     if CLASSES[t] != "sandbox"}
        w.doubles["tm"] = Endpoint("http://127.0.0.1:9390/v1")
        w.models = ["tm"]
        w.built = {"2.5", "6.1"}
        w.program_image = lambda marker=None: "docker.io/drome-test/program:1"
        self.w = w

    def assertValid(self, manifest):
        errors = sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def test_the_harness_tools_and_models_are_the_owners_in_shared(self):
        w = self.w
        w.classes["probe-reads"] = "reads"
        for m in (w.tool_manifest("probe-reads"), w.model_manifest("tm")):
            self.assertEqual(m["metadata"]["project"], "shared")
            self.assertValid(m)
        w.built = {"2.5"}  # before the area is built, nothing is placed
        self.assertNotIn("project", w.tool_manifest("probe-reads")["metadata"])
        self.assertNotIn("project", w.model_manifest("tm")["metadata"])

    def test_members_become_projects_with_the_owner_first_in_default(self):
        w = self.w
        w.members = {"sa": {"kinds": ["Job", "Schedule"], "tools": ["*"]},
                     "person-2": {"kinds": ["Job"], "tools": [], "project": "other"}}
        specs = pj.specs_of(w)
        self.assertEqual(sorted(specs), ["default", "other"])
        default = specs["default"]["members"]
        self.assertEqual([m["principal"] for m in default], [w.me(), "sa"])
        self.assertNotIn("Project", default[0]["kinds"])
        self.assertIn("Tool", default[0]["kinds"])
        self.assertEqual([m["principal"] for m in specs["other"]["members"]], ["person-2"])
        self.assertEqual(default[1]["tools"], sorted(w.classes))
        for name, spec in specs.items():
            self.assertValid({"apiVersion": "drome/v0", "kind": "Project",
                              "metadata": {"name": name, "version": 1}, "spec": spec})

    def test_a_project_is_declared_again_only_when_it_changes(self):
        w = self.w
        w.members = {"sa": {"kinds": ["Job"], "tools": ["*"]}}
        pj.declare_all(w)
        pj.declare_all(w)
        self.assertEqual([m["metadata"]["version"] for m in w._api.applied], [1])
        w.classes["probe-new"] = "reads"  # a tool registered since: the member lists it
        pj.declare_all(w)
        self.assertEqual([m["metadata"]["version"] for m in w._api.applied], [1, 2])
        self.assertIn("probe-new", w._api.applied[-1]["spec"]["members"][1]["tools"])

    def test_the_project_policy_is_the_policy_of_default(self):
        w = self.w
        w.project_extra["default"] = {"policy": "project-policy-j1"}
        spec = pj.specs_of(w)["default"]
        self.assertEqual(spec["policy"], "project-policy-j1")
        self.assertEqual([m["principal"] for m in spec["members"]], [w.me()])
        self.assertValid({"apiVersion": "drome/v0", "kind": "Project",
                          "metadata": {"name": "default", "version": 1}, "spec": spec})

    def test_every_manifest_of_area_6_1(self):
        w = self.w
        extras = [{}, {"budget": {"perPeriodUsd": pj.CAP_USD, "periodSeconds": pj.PERIOD_SECONDS}},
                  {"storage": {"detailLogsHost": "h2"}}, {"policy": "pa-policy"}]
        for extra in extras:
            with self.subTest(extra=extra):
                spec = pj.listed({"members": [pj.owner_member(w),
                                              pj.member(pj.SA, ["Job", "Tool"], ["probe-reads"])],
                                  **extra}, w.tool_names())
                self.assertValid({"apiVersion": "drome/v0", "kind": "Project",
                                  "metadata": {"name": "pa", "version": 1}, "spec": spec})
        for project in ("pa", "pb", "shared"):
            self.assertValid(pj.tool(w, "t1", project))
            self.assertValid(pj.secret(w, "mail-key", project, pj.random_value()))
        w.checks["chk-accept"] = "exit 0"
        pj.ensure_accept(w, "pa")
        check = [m for m in w._api.applied if m["kind"] == "Check"][0]
        self.assertEqual((check["metadata"]["project"], check["metadata"]["version"]), ("pa", 1))
        for node in (pj.program_node(w), pj.program_node(w, "true", ["probe-reads"]),
                     pj.agent_node("tm")):
            job = w.job_doc("ja1", [(pj.NODE, node)], model=node.get("model"))
            job["metadata"]["project"] = "pb"
            self.assertValid(job)
        owner_policy = {"apiVersion": "drome/v0", "kind": "Policy",
                        "metadata": {"name": pj.OWNER_POLICY, "version": 1, "project": "shared"},
                        "spec": {"maxWidth": 4}}
        self.assertValid(owner_policy)

    def test_the_layers_and_datasets_of_fixes_20(self):
        """Batch fixes-20's shapes (support/trust_layers.py, test/steps/project_datasets.py): a
        placement of models alone and of tools alone, in the owner's policy and a project's; a job
        naming a Policy whose node reads a Dataset; an effect node appending to one; a Dataset
        declared into a project with labels and without."""
        from support import trust_layers as tl
        w = self.w
        for name, project, spec in (
                (pj.OWNER_POLICY, pj.SHARED, {"placement": tl.placing(models=["ma", "mb"])}),
                ("pa-policy", "pa", {"placement": tl.placing(models=["ma"])}),
                ("pa-policy", "pa", {"placement": tl.placing(tools=["probe-reads"])}),
                ("boundary", "pa", {}), (tl.LOOSE, "pa", {"notify": "probe-channel"})):
            with self.subTest(policy=name, spec=spec):
                self.assertValid({"apiVersion": "drome/v0", "kind": "Policy",
                                  "metadata": {"name": name, "version": 1, "project": project},
                                  "spec": spec})
        reading = w.job_doc(tl.JOB, [(pj.NODE, pj.agent_node("ma"))], policy=tl.LOOSE, model="ma")
        reading["metadata"]["project"] = "pa"
        reading["spec"]["nodes"][0]["inputs"] = [{"dataset": tl.PRIVATE}]
        self.assertValid(reading)
        appending = dict(pj.program_node(w), touches="effect", appendsTo="customer-c0001")
        job = w.job_doc("jforeign", [(pj.NODE, appending)])
        job["metadata"]["project"] = "pa"
        self.assertValid(job)
        for labels in ({"confidentiality": {"level": "private", "principal": "c-0001"}, "use": [],
                        "integrity": "trusted"}, None):
            w.datasets["notes"] = labels
            manifest = w.dataset_manifest("notes")
            manifest["metadata"]["project"] = "pb"
            self.assertValid(manifest)

    def test_the_wildcard_is_never_declared(self):
        w = self.w
        w.members = {"sa": {"kinds": ["Job"], "tools": ["*"]}}
        for spec in pj.specs_of(w).values():
            for m in spec["members"]:
                self.assertNotIn("*", m["tools"])

    def test_a_period_is_as_long_as_its_start_and_end_say(self):
        self.assertEqual(pj.span({"index": 0, "start": 100, "end": 3700}), 3600)
        self.assertEqual(pj.span({"index": 0, "start": "2026-10-05T00:00:00.000Z",
                                  "end": "2026-10-05T01:00:00.000Z"}), 3600)
        with self.assertRaises(AssertionError):
            pj.span({"index": 0, "start": None, "end": None})

    def test_the_hosts_of_a_projects_detail_are_read_in_each_shape(self):
        self.assertEqual(pj.hosts_of({"hosts": [{"host": "h2", "count": 3}]}), {"h2": 3})
        self.assertEqual(pj.hosts_of([{"host": "h2", "count": 3}, {"host": "h3", "count": 1}]),
                         {"h2": 3, "h3": 1})
        self.assertEqual(pj.hosts_of({"h2": 3}), {"h2": 3})
        self.assertEqual(pj.hosts_of({"hosts": ["h2"]}), {"h2": None})
        with self.assertRaises(AssertionError):
            pj.hosts_of("h2")

    def test_a_refusal_must_name_its_rule(self):
        refused = {"outcome": "refused", "reasons": ["shared-read-only: sa may not declare into shared"]}
        pj.refused_with(refused, "the tool", "shared-read-only")
        with self.assertRaises(AssertionError):
            pj.refused_with(refused, "the tool", "not-a-member")
        with self.assertRaises(AssertionError):
            pj.refused_with({"outcome": "registered", "reasons": []}, "the tool")


if __name__ == "__main__":
    unittest.main()
