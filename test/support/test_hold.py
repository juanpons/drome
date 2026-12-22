# SPDX-License-Identifier: Apache-2.0
"""The hold on the contract's decision, as the harness arms it (World.hold_decisions), without drome:

    python -m unittest discover -s test/support -t test -v

It is armed for each Job a scenario submits, by the job's manifest name and before the job is
applied; never for another kind, never twice for one name, and not when the scenario exercises the
contract, in the release build, or before drome builds area 5.3.
"""
import shutil
import tempfile
import unittest

from support.world import World


class Api:
    """Records, in order, what reaches drome: each seam call and each applied manifest."""

    def __init__(self, areas):
        self.areas = areas
        self.calls = []

    def build(self):
        return {"areas": self.areas}

    def seam(self, name, *args, **kwargs):
        self.calls.append(("seam", name, args, kwargs))
        return {}

    def apply(self, manifests):
        for m in manifests:
            self.calls.append(("apply", m["kind"], m["metadata"]["name"]))
        return {"objects": [{"kind": m["kind"], "name": m["metadata"]["name"],
                             "version": m["metadata"]["version"], "reasons": [],
                             "outcome": "admitted" if m["kind"] == "Job" else "registered",
                             **({"job": "job-1"} if m["kind"] == "Job" else {})}
                            for m in manifests]}


class Offline(World):
    @property
    def api(self):
        return self._api


def manifest(kind, name):
    spec = {"accepts": {"checks": ["chk-accept"]}} if kind == "Job" else {}
    return {"apiVersion": "drome/v0", "kind": kind, "metadata": {"name": name, "version": 1},
            "spec": spec}


class HoldAcceptance(unittest.TestCase):
    def world(self, areas=("2.5", "5.3"), hold=True):
        tmp = tempfile.mkdtemp(prefix="hold-")
        self.addCleanup(shutil.rmtree, tmp, True)
        w = Offline(tmp)
        w.channel_registered = True
        w.hold_contract = hold
        w.check_versions["chk-accept"] = 1
        w.checks["chk-accept"] = "exit 0"
        w._api = Api(list(areas))
        return w

    def test_a_job_is_held_before_it_is_applied(self):
        w = self.world()
        w.apply([manifest("Job", "j1")])
        self.assertEqual(w._api.calls, [("seam", "hold_acceptance", ("j1",), {"release": False}),
                                        ("apply", "Job", "j1")])
        self.assertEqual(w.held_jobs, {"j1"})

    def test_submit_holds_as_apply_does(self):
        w = self.world()
        w.submit([manifest("Job", "j1")])
        self.assertEqual([c[:2] for c in w._api.calls], [("seam", "hold_acceptance"), ("apply", "Job")])

    def test_only_a_job_is_held_and_each_once(self):
        w = self.world()
        w.apply([manifest("Tool", "t1")])
        self.assertEqual([c[0] for c in w._api.calls], ["apply"])
        w.apply([manifest("Job", "j1"), manifest("Job", "j2")])
        w.apply([manifest("Job", "j1")])
        held = [c[2][0] for c in w._api.calls if c[0] == "seam"]
        self.assertEqual(held, ["j1", "j2"])

    def test_a_scenario_that_exercises_the_contract_does_not_hold(self):
        w = self.world(hold=False)
        w.apply([manifest("Job", "j1")])
        self.assertEqual([c[0] for c in w._api.calls], ["apply"])

    def test_nothing_is_held_before_area_5_3_is_built(self):
        w = self.world(areas=("2.5", "5.2"))
        w.apply([manifest("Job", "j1")])
        self.assertEqual([c[0] for c in w._api.calls], ["apply"])

    def test_the_hold_can_be_released_by_name(self):
        w = self.world()
        w.hold_acceptance("j1")
        w.hold_acceptance("j1", release=True)
        self.assertEqual([c[3] for c in w._api.calls], [{"release": False}, {"release": True}])


if __name__ == "__main__":
    unittest.main()
