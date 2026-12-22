# SPDX-License-Identifier: Apache-2.0
"""Self-test of area 5.7's checks (steps/reports.py): against a job log made up here and the report
a correct drome would derive from it, the Then steps of BS-206 pass; against a report that is wrong
in one figure, each fails. Nothing here needs drome."""
import sys
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parents[1]
for p in (str(HERE), str(HERE / "steps")):
    if p not in sys.path:
        sys.path.insert(0, p)

import reports as rs  # noqa: E402
from support import reports as rp  # noqa: E402


def at(s):
    return "2026-10-05T00:00:%06.3fZ" % s


def record(seq, kind, when, **body):
    return {"seq": seq, "kind": kind, "at": at(when), "body": body}


def model(call, attempt, when, t_in, t_out, seq):
    cost = (t_in * rp.PRICE["inputPerMTok"] + t_out * rp.PRICE["outputPerMTok"]) / 1e6
    return [record(seq, "intent", when, call=call, attempt=attempt, target={"kind": "model", "name": "tm"}),
            record(seq + 1, "settlement", when, call=call, tokensIn=t_in, tokensOut=t_out, costUsd=cost)]


LOG = [
    record(1, "admitted", 0, name="j1"),
    record(2, "attempt-started", 1, attempt="a1", node="p1"),
    record(3, "attempt-ended", 3, attempt="a1", outcome="success"),
    record(4, "attempt-started", 1, attempt="a2", node="q1"),
    record(5, "question", 2, question="q-1", node="q1", addressedTo="resolver"),
    record(5.1, "offered", 2, question="q-1", to="resolver"),
    record(5.2, "declined", 3, question="q-1", by="timeout", reason="no answer"),
    record(5.3, "offered", 3, question="q-1", to="scheduler"),
    record(5.4, "declined", 6, question="q-1", by="sa", reason="passed"),
    record(5.5, "offered", 6, question="q-1", to="person"),
    record(6, "attempt-ended", 2.5, attempt="a2", outcome="blocked"),
    record(7, "answer", 12, question="q-1", answer="go on"),
    record(8, "attempt-started", 12, attempt="a3", node="q1"),
    record(9, "attempt-ended", 14, attempt="a3", outcome="success"),
    record(10, "attempt-started", 14, attempt="a4", node="n1"),
    *model("c1", "a4", 15, 100, 20, 11),
    *model("c2", "a4", 16, 100, 20, 13),
    *model("c3", "a4", 17, 100, 20, 15),
    record(17, "check", 18, attempt="a4", artifact="d" * 64, check="chk-accept", version=1, result="pass"),
    record(18, "publication", 18, attempt="a4", node="n1", artifact="d" * 64),
    record(19, "attempt-ended", 18, attempt="a4", outcome="success"),
    record(20, "acceptance", 19, result="d" * 64, checks=[{"check": "chk-accept", "version": 1, "result": "pass"}]),
    record(21, "discharged", 20),
]


def report(log):
    price = rp.PRICE
    split = rp.expected_split(rp.Log(log), price)
    return {
        "coverage": [{"to": "n1", "from": {"node": "p1"}, "strength": "schema"}],
        "outcome": {"checks": [{"check": "chk-accept", "version": 1, "passed": 2, "failed": 0, "attempts": 1}]},
        "cost": {"usd": sum(r["body"].get("costUsd", 0) for r in log if r["kind"] == "settlement"),
                 "tokensIn": split["tokensIn"], "tokensOut": split["tokensOut"],
                 "split": {k: split[k] for k in ("rereadUsd", "freshUsd", "outputUsd")},
                 "compute": [{"node": "p1", "seconds": 2.0}, {"node": "q1", "seconds": 3.5}]},
        "time": {"seconds": 20.0},
        "waiting": {"seconds": 6.0},
        "questions": [{"question": "q-1", "node": "q1", "addressedTo": "resolver", "askedAt": at(2),
                       "answeredAt": at(12), "seconds": 10.0}],
    }


class World:
    def __init__(self, log, rep):
        self.job_id, self.job_name = "J", "j1"
        self.job_report = rep
        self.prices = {"tm": dict(rp.PRICE)}
        self.api = SimpleNamespace(view=lambda job=None, show="all", after=0: {"records": [dict(r) for r in log]})

    def node_spec(self, node):
        return {"program": {"image": "x"}} if node in ("p1", "q1") else {"model": "tm"}


def run(step, log, rep):
    step(SimpleNamespace(world=World(log, rep)))


class ReportChecks(unittest.TestCase):
    STEPS = (rs.spend_sums, rs.compute_given, rs.separate_figures)

    def test_a_correct_report_passes_each_step(self):
        for step in self.STEPS:
            with self.subTest(step=step.__name__):
                run(step, LOG, report(LOG))

    def failing(self, step, change):
        rep = report(LOG)
        change(rep)
        with self.assertRaises(AssertionError):
            run(step, LOG, rep)

    def test_a_wrong_figure_fails_its_step(self):
        cases = [
            (rs.spend_sums, lambda r: r["cost"]["split"].update(freshUsd=r["cost"]["split"]["freshUsd"] + 1)),
            (rs.spend_sums, lambda r: r["cost"].update(usd=r["cost"]["usd"] + 1)),
            (rs.compute_given, lambda r: r["cost"]["compute"].pop()),
            (rs.compute_given, lambda r: r["cost"]["compute"][0].update(seconds=9.0)),
            (rs.separate_figures, lambda r: r["waiting"].update(seconds=12.0)),
            # from when it was asked, or when the scheduling agent was offered it, is not a person's
            (rs.separate_figures, lambda r: r["waiting"].update(seconds=10.0)),
            (rs.separate_figures, lambda r: r["waiting"].update(seconds=9.0)),
            (rs.separate_figures, lambda r: r["time"].update(seconds=3.0)),
            (rs.separate_figures, lambda r: r["outcome"]["checks"][0].update(passed=1)),
            (rs.separate_figures, lambda r: r["questions"].clear()),
            (rs.separate_figures, lambda r: r.update(score=0.9)),
            (rs.separate_figures, lambda r: r.pop("coverage")),
        ]
        for step, change in cases:
            with self.subTest(step=step.__name__):
                self.failing(step, change)

    def test_only_the_time_a_question_is_open_to_a_person_counts(self):
        log = rp.Log([dict(r, body=dict(r["body"])) for r in LOG])
        self.assertEqual(rp.person_intervals(log, 99), [(rs_moment(6), rs_moment(12))])
        # Addressed to a person from the start, and a question never offered to one, still open.
        extra = [record(30, "question", 30, question="q-2", node="q1", addressedTo="person"),
                 record(31, "question", 31, question="q-3", node="q1", addressedTo="resolver"),
                 record(32, "offered", 31, question="q-3", to="resolver")]
        log = rp.Log([dict(r, body=dict(r["body"])) for r in LOG + extra])
        self.assertEqual(rp.person_intervals(log, rs_moment(40)),
                         [(rs_moment(6), rs_moment(12)), (rs_moment(30), rs_moment(40))])


STATES = [(14, "blocked"), (24, "running"), (25, "running"), (37, "blocked"), (47, "running"),
          (48, "running")]


class Subscription:
    def __init__(self, messages):
        self.user, self.messages = "sa", messages

    def wait_for(self, what, ready, timeout):
        return ready(self.messages)

    def received(self):
        return self.messages

    def check(self):
        pass


def message(seq, state):
    return {"job": "J", "seq": seq, "node": "n1", "state": state}


class StatusChanges(unittest.TestCase):
    """BS-208's last step counts changes of state, not records: the log repeats `running` after
    each answer, and a repeat is no change."""

    def run_step(self, messages, states=STATES):
        log = [record(1, "admitted", 0)] + [record(q, "node", q, node="n1", state=st) for q, st in states]
        w = SimpleNamespace(job_id="J", api=SimpleNamespace(view=lambda job=None, show="all", after=0: {"records": [dict(r) for r in log]}))
        state = {"sub": Subscription(messages), "node": "n1", "barrier": 10}
        context = SimpleNamespace(world=w)
        with mock.patch.object(rs.rp, "state", lambda _w: state), mock.patch.object(rs, "QUIET", 0):
            rs.received_four(context, "sa")

    def test_the_changes_of_state_are_the_first_of_each_run(self):
        records = [record(q, "node", q, node="n1", state=st) for q, st in STATES]
        self.assertEqual([(r["seq"], r["body"]["state"]) for r in rp.state_changes(records)],
                         [(14, "blocked"), (24, "running"), (37, "blocked"), (47, "running")])

    def test_four_messages_for_the_four_changes_pass(self):
        self.run_step([message(14, "blocked"), message(24, "running"), message(37, "blocked"),
                       message(47, "running")])

    def test_a_message_for_each_record_fails(self):
        with self.assertRaises(AssertionError):
            self.run_step([message(q, st) for q, st in STATES])

    def test_five_messages_fail(self):
        with self.assertRaises(AssertionError):
            self.run_step([message(14, "blocked"), message(24, "running"), message(25, "running"),
                           message(37, "blocked"), message(47, "running")])

    def test_a_message_at_the_second_of_a_run_fails(self):
        with self.assertRaises(AssertionError):
            self.run_step([message(14, "blocked"), message(25, "running"), message(37, "blocked"),
                           message(47, "running")])

    def test_four_records_of_four_states_still_give_four_changes(self):
        states = [(14, "blocked"), (24, "running"), (37, "blocked"), (47, "running")]
        self.run_step([message(q, st) for q, st in states], states)


def rs_moment(s):
    return rp.moment(at(s))


class ClockNeverBack(unittest.TestCase):
    """BS-535 (fixes-9): records stamped back, and negative durations, are found."""

    def records(self, *seconds):
        return [{"seq": i + 1, "kind": "k", "at": f"2026-11-03T12:00:{s:06.3f}Z"}
                for i, s in enumerate(seconds)]

    def test_records_in_order_pass(self):
        self.assertEqual(rp.stamped_back(self.records(1, 1, 2.5, 7)), [])

    def test_a_record_before_the_latest_is_found(self):
        got = rp.stamped_back(self.records(1, 6, 5, 7, 5.5))
        self.assertEqual([g.split()[1] for g in got], ["3", "5"])

    def test_negative_seconds(self):
        report = {"waiting": {"seconds": 0}, "questions": [{"q": "a", "waitedSeconds": -0.47},
                                                           {"q": "b", "waitedSeconds": 2}]}
        self.assertEqual(rp.negative_seconds(report), ["questions[0].waitedSeconds"])
        self.assertEqual(rp.negative_seconds({"waiting": {"seconds": 0.0}}), [])


if __name__ == "__main__":
    unittest.main()
