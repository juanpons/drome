# SPDX-License-Identifier: Apache-2.0
"""What support/policies.py reads from a job log and a capture, shown on logs and captures made
here, before drome exists to make them (area 5.2).

    python -m unittest discover -s test/support -t test -v
"""
import tempfile
import unittest
from pathlib import Path

from doubles.connections import Capture
from support import policies
from support.records import Log


def record(seq, kind, **body):
    return {"seq": seq, "kind": kind, "at": "t", "claim": "", "body": body, "prev": "0", "hash": "h"}


def identity(owner, project=None):
    return {"policyVersion": owner, "projectPolicyVersion": project}


class Double:
    def __init__(self, port):
        self.port = port
        self.host = f"127.0.0.1:{port}"
        self.sent = []

    def received(self):
        return self.sent


class World:
    """The part of World that unexplained() reads."""

    def __init__(self, tmp, entries):
        self.layers = {}
        path = Path(tmp) / "connections.log"
        path.write_text("".join(f"{at} {call} {what}\n" for at, call, what in entries),
                        encoding="utf-8")
        cap = Capture.__new__(Capture)
        cap.path, cap.so = path, None
        self.layers.update(capture=cap, idle_from=100.0, admitted_at=200.0)
        self.doubles = {"probe-reads": Double(9001), "base-notify": Double(9002)}


class AttemptsRecord(unittest.TestCase):
    def log(self, *identities):
        records = [record(1, "attempt-started", attempt="a1", node="n1", identity=identities[0])]
        for i, ident in enumerate(identities[1:], 2):
            records.append(record(i, "intent", attempt="a1", call=f"c{i}", identity=ident,
                                  target={"kind": "tool", "name": "probe-gate", "version": 1}))
        return Log(records)

    def test_an_attempt_that_keeps_one_version_has_it(self):
        log = self.log(identity("p@1", "q@1"), identity("p@1", "q@1"))
        self.assertEqual(policies.versions_of(log, "a1"), ("p@1", "q@1"))

    def test_a_mix_of_versions_in_one_attempt_is_found(self):
        log = self.log(identity("p@1"), identity("p@2"))
        with self.assertRaisesRegex(AssertionError, "do not agree"):
            policies.versions_of(log, "a1")

    def test_a_mix_of_layers_in_one_attempt_is_found(self):
        log = self.log(identity("p@1", "q@1"), identity("p@1", "q@2"))
        with self.assertRaisesRegex(AssertionError, "do not agree"):
            policies.versions_of(log, "a1")

    def test_an_attempt_the_log_does_not_hold_is_found(self):
        with self.assertRaisesRegex(AssertionError, "no record of a9"):
            policies.versions_of(self.log(identity("p@1")), "a9")

    def test_no_project_layer_is_none(self):
        self.assertEqual(policies.versions_of(self.log({"policyVersion": "base@1"}), "a1"),
                         ("base@1", None))

    def test_the_admitted_policies_are_read(self):
        log = Log([record(1, "admitted", policies={"owner": "owner@1", "project": None, "job": "p@1"})])
        self.assertEqual(policies.admitted_versions(log), {"owner": "owner@1", "project": None, "job": "p@1"})
        # A record from before fixes-20 has no `job`, and the job's policy under `owner` (FS-964).
        log = Log([record(1, "admitted", policies={"owner": "p@1", "project": None})])
        self.assertEqual(policies.admitted_versions(log), {"owner": "p@1", "project": None, "job": "p@1"})
        with self.assertRaisesRegex(AssertionError, "policies"):
            policies.admitted_versions(Log([record(1, "admitted")]))


class ConnectionsAreCalls(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="policies-")
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)

    def check(self, entries, log):
        return policies.unexplained(World(self.tmp, entries), Log(log))

    def intents(self, *names):
        return [record(i, "intent", attempt="a1", call=f"c{i}", target={"kind": "tool", "name": n})
                for i, n in enumerate(names, 1)]

    def test_connections_to_what_the_log_calls_are_explained(self):
        entries = [(250.0, "connect", "127.0.0.1:9001"), (251.0, "connect", "127.0.0.1:9002")]
        self.assertEqual(self.check(entries, self.intents("probe-reads", "base-notify")), [])

    def test_a_connection_to_a_double_the_log_does_not_call_is_found(self):
        found = self.check([(250.0, "connect", "127.0.0.1:9002")], self.intents("probe-reads"))
        self.assertEqual(len(found), 1)
        self.assertIn("base-notify", found[0])

    def test_a_connection_to_anywhere_else_is_found(self):
        found = self.check([(250.0, "connect", "10.0.0.7:443")], self.intents("probe-reads"))
        self.assertIn("10.0.0.7:443", found[0])

    def test_a_connection_while_idle_is_found_whoever_it_was_to(self):
        found = self.check([(150.0, "connect", "127.0.0.1:9001")], self.intents("probe-reads"))
        self.assertIn("while idle", found[0])

    def test_a_name_looked_up_is_found(self):
        found = self.check([(250.0, "resolve", "updates.example.org")], [])
        self.assertIn("updates.example.org", found[0])

    def test_what_happened_before_the_scenario_took_over_is_not_counted(self):
        self.assertEqual(self.check([(50.0, "connect", "10.0.0.7:443")], []), [])

    def test_a_registry_asked_for_an_image_the_log_does_not_record_fetched_is_found(self):
        tmp = self.tmp
        world = World(tmp, [])
        reg = Double(9003)
        reg.sent = [{"at": 250.0, "method": "GET", "path": "/v2/", "status": 200}]
        world.layers["registry"] = reg
        log = Log(self.intents("probe-reads"))
        self.assertIn("no image fetch", " ".join(policies.unexplained(world, log)))
        log = Log(self.intents("probe-reads") + [record(9, "image-fetch", attempt="a1",
                                                       host=reg.host, image="x", digest="d")])
        self.assertEqual(policies.unexplained(world, log), [])

    def test_a_registry_asked_while_idle_is_found(self):
        world = World(self.tmp, [])
        reg = Double(9003)
        reg.sent = [{"at": 150.0, "method": "GET", "path": "/v2/", "status": 200}]
        world.layers["registry"] = reg
        log = Log([record(9, "image-fetch", attempt="a1", host=reg.host, image="x", digest="d")])
        self.assertIn("idle", " ".join(policies.unexplained(world, log)))


if __name__ == "__main__":
    unittest.main()
