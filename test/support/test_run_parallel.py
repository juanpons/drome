# SPDX-License-Identifier: Apache-2.0
"""Self-test of test/run_parallel.py's choice of the scenarios run alone (ALONE, issue #308): which
are left out of the workers' deal, and that the serial run keeps the features' order.

    python -m unittest discover -s test/support -t test -p test_run_parallel.py -v

Nothing here runs behave.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run_parallel as rp  # noqa: E402

F = "test/features/a.feature"


def feature(*elements):
    return [{"location": f"{F}:1", "elements": list(elements)}]


def scenario(line, tags, status="untested", kind="scenario"):
    return {"type": kind, "location": f"{F}:{line}", "name": f"s{line}", "tags": tags, "status": status}


class AloneTest(unittest.TestCase):
    def test_bs_534_is_alone(self):
        self.assertIn("BS-534", rp.ALONE)

    def test_the_tagged_scenarios_listed(self):
        features = feature(scenario(3, ["BS-1", "FS-1"]), scenario(7, ["BS-534", "FS-561"]),
                           scenario(9, ["@BS-534"]), scenario(11, ["BS-534"], status="skipped"),
                           scenario(13, ["BS-534"], kind="background"))
        self.assertEqual(rp.alone_of(features), {f"{F}:7", f"{F}:9"})
        self.assertEqual(rp.alone_of(features, {}), set())

    def test_split(self):
        scenarios = [(F, f"{F}:{n}", f"s{n}") for n in (3, 7, 9)]
        dealt, last = rp.split(scenarios, {f"{F}:7"}, 6)
        self.assertEqual([s[1] for s in dealt], [f"{F}:3", f"{F}:9"])
        self.assertEqual([s[1] for s in last], [f"{F}:7"])
        self.assertEqual(rp.split(scenarios, {f"{F}:7"}, 1), (scenarios, []))

    def test_the_alone_are_not_dealt(self):
        scenarios = [(F, f"{F}:{n}", f"s{n}") for n in (3, 7, 9, 11)]
        dealt, last = rp.split(scenarios, {f"{F}:7"}, 2)
        shards, _ = rp.deal(dealt, {}, 2)
        given = [s[1] for sh in shards for s in sh]
        self.assertEqual(sorted(given), sorted([f"{F}:3", f"{F}:9", f"{F}:11"]))
        self.assertNotIn(f"{F}:7", given)


if __name__ == "__main__":
    unittest.main()
