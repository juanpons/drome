# SPDX-License-Identifier: Apache-2.0
"""Self-test of area 5.8's support (support/schedules.py): the due times it makes, the periods the
scenarios' firings fall in, and what its checks say of firings made up here, correct and wrong in
one way each. Nothing here needs drome."""
import datetime
import sys
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from support import schedules as sch  # noqa: E402

UTC = datetime.timezone.utc


def ts(*args):
    return datetime.datetime(*args, tzinfo=UTC).timestamp()


def at(t):
    return datetime.datetime.fromtimestamp(t, tz=UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


class Clock:
    """A world whose clock the test moves, as clock.py does: real time plus every advance."""

    def __init__(self, now):
        self.real = now
        self.cascade = {}
        self.moved = []
        self.api = SimpleNamespace(seam=lambda name, **kw: self.moved.append((name, kw)))

    def now(self):
        return self.real + self.cascade.get("advanced", 0)


class Due(unittest.TestCase):
    def test_the_next_monday_at_seven(self):
        monday = ts(2026, 10, 5)   # a Monday
        cases = [(monday + 6 * 3600 + 59 * 60 + 59, monday + 7 * 3600),
                 (monday + 7 * 3600, monday + 7 * 3600 + sch.WEEK),
                 (monday + 8 * 3600, monday + 7 * 3600 + sch.WEEK),
                 (monday + sch.DAY, monday + 7 * 3600 + sch.WEEK),
                 (monday - 1, monday + 7 * 3600),
                 (monday + 6 * sch.DAY + 23 * 3600, monday + 7 * 3600 + sch.WEEK)]
        for after, want in cases:
            with self.subTest(after=at(after)):
                self.assertEqual(sch.next_due(after), want)
                self.assertEqual(datetime.datetime.fromtimestamp(sch.next_due(after), UTC).weekday(), 0)

    def test_a_time_is_read_as_utc(self):
        self.assertEqual(sch.when("2026-10-05T07:00:00.000Z"), ts(2026, 10, 5, 7))
        self.assertEqual(sch.when("2026-10-05T07:00:00Z"), ts(2026, 10, 5, 7))
        for bad in ("Monday", None, ["x"]):
            with self.subTest(bad=bad), self.assertRaises(AssertionError):
                sch.when(bad)

    def world(self, now):
        """A clock the test moves, standing in for clock.py's for this test."""
        w = Clock(now)

        def advance(_w, seconds):
            w.cascade["advanced"] = w.cascade.get("advanced", 0) + seconds
        for name, fn in (("advance", advance), ("now", lambda _w: w.now())):
            patcher = mock.patch.object(sch.clock, name, fn)
            patcher.start()
            self.addCleanup(patcher.stop)
        return w

    def test_a_firing_is_made_due_by_moving_the_clock_just_past_it(self):
        w = self.world(ts(2026, 10, 7, 12))     # a Wednesday
        w2 = SimpleNamespace(sched={}, cascade=w.cascade, api=w.api)
        sch.sched(w2, sch.SCHEDULE)
        due = sch.fire(w2, sch.SCHEDULE)
        self.assertEqual(due, ts(2026, 10, 12, 7))
        self.assertGreaterEqual(w.now(), due + sch.MARGIN - 1)
        self.assertLess(w.now(), due + 2 * sch.MARGIN)
        # The next one is the Monday after, a week on.
        self.assertEqual(sch.next_due(w.now()), due + sch.WEEK)
        self.assertEqual(sch.sched(w2, sch.SCHEDULE)["dues"], [due])

    def test_the_schedules_are_first_admitted_an_hour_after_a_due_time(self):
        for start in (ts(2026, 10, 5, 6, 59), ts(2026, 10, 5, 7, 1), ts(2026, 10, 9), ts(2026, 10, 11, 23, 59)):
            with self.subTest(start=at(start)):
                w = self.world(start)
                w2 = SimpleNamespace(sched={}, cascade=w.cascade, api=w.api)
                sch.position(w2)
                self.assertEqual(datetime.datetime.fromtimestamp(w.now(), UTC).weekday(), 0)
                self.assertAlmostEqual(w.now() % sch.DAY, 8 * 3600, delta=2)
                sch.position(w2)    # once
                self.assertAlmostEqual(w.now() % sch.DAY, 8 * 3600, delta=2)

    def test_the_periods_the_scenarios_rely_on(self):
        """The first admission is an hour past a due time; the firings are a week apart, from the
        first a week less an hour on. Three fall in the first period and the fourth in the next."""
        first = 0.0
        admitted = first + sch.POSITION
        due = [first + k * sch.WEEK for k in range(1, 5)]
        index = [int((d - admitted) // sch.PERIOD) for d in due]
        self.assertEqual(index, [0, 0, 0, 1])
        self.assertLess(sch.COST, sch.CAP)
        self.assertLessEqual(sch.CAP, 2 * sch.COST)


def firing(due, outcome, reason=None, job=None, period=None):
    f = {"schedule": "s1", "version": 1, "due": at(due), "outcome": outcome, "job": job,
         "reason": reason, "at": at(due), "period": period}
    return f


DUES = [ts(2026, 10, 12, 7), ts(2026, 10, 19, 7), ts(2026, 10, 26, 7)]


class Checks(unittest.TestCase):
    def window(self):
        return [firing(DUES[0], "missed", "down"), firing(DUES[1], "missed", "down"),
                firing(DUES[2], "ran", job="j-3")]

    def outside(self):
        return [firing(d, "missed", "outside-window") for d in DUES]

    def test_correct_firings_have_no_problem(self):
        self.assertEqual(sch.missed_problems(self.window(), DUES, 1, "down"), [])
        self.assertEqual(sch.missed_problems(self.outside(), DUES, 0, "outside-window"), [])
        self.assertEqual(sch.skipped_problems(firing(DUES[0], "skipped", "overlap"), "overlap"), [])
        p = {"index": 0, "start": at(0), "end": at(sch.PERIOD)}
        self.assertEqual(sch.period_problems(firing(DUES[0], "ran", job="j", period=p), 0, sch.PERIOD), [])

    def test_a_firing_that_is_wrong_is_found(self):
        cases = []
        f = self.window()
        cases.append(("one is not recorded", f[:2], 1, "down"))
        f = self.window()
        f[0]["outcome"] = "skipped"
        cases.append(("a firing that did not run is not missed", f, 1, "down"))
        f = self.window()
        f[1]["reason"] = None
        cases.append(("a missed firing says no why", f, 1, "down"))
        f = self.window()
        f[1]["reason"] = "outside-window"
        cases.append(("the wrong why", f, 1, "down"))
        f = self.window()
        f[0], f[2] = firing(DUES[0], "ran", job="j-1"), firing(DUES[2], "missed", "down")
        cases.append(("the run is not the latest firing", f, 1, "down"))
        f = self.window()
        f[1]["outcome"], f[1]["job"] = "ran", "j-2"
        cases.append(("two runs", f, 1, "down"))
        f = self.window()
        f[2]["job"] = None
        cases.append(("a run with no job", f, 1, "down"))
        f = self.outside()
        f[2] = firing(DUES[2], "ran", job="j-3")
        cases.append(("a run outside the window", f, 0, "outside-window"))
        f = self.window() + [firing(DUES[2], "ran", job="j-4")]
        cases.append(("a firing recorded twice", f, 1, "down"))
        for name, firings, runs, why in cases:
            with self.subTest(name):
                self.assertTrue(sch.missed_problems(firings, DUES, runs, why), name)

    def test_a_skipped_firing_that_is_wrong_is_found(self):
        for f in (firing(DUES[0], "ran", job="j"), firing(DUES[0], "skipped", "budget"),
                  firing(DUES[0], "skipped", "overlap", job="j"), firing(DUES[0], "missed", "overlap")):
            with self.subTest(f=f):
                self.assertTrue(sch.skipped_problems(f, "overlap"))

    def test_a_period_that_is_wrong_is_found(self):
        good = {"index": 1, "start": at(sch.PERIOD), "end": at(2 * sch.PERIOD)}
        for p in (None, {}, dict(good, index=0), dict(good, end=at(3 * sch.PERIOD)),
                  dict(good, start="soon")):
            with self.subTest(p=p):
                self.assertTrue(sch.period_problems(firing(DUES[0], "skipped", "budget", period=p),
                                                    1, sch.PERIOD))

    def test_a_firing_is_found_by_its_due_time(self):
        firings = self.window()
        self.assertIs(sch.firing_for(firings, DUES[1]), firings[1])
        self.assertIsNone(sch.firing_for(firings, DUES[1] + sch.DAY))


if __name__ == "__main__":
    unittest.main()
