# SPDX-License-Identifier: Apache-2.0
"""Self-test of fixes-16's waits and of BS-854's reading of the snapshots, on their own, before any
step relies on them: a Then step's read made again until drome has got there (support/waits.py,
issue #330), and a layer unpacked once though its extraction appeared twice (support/unpack.py,
Watch.problems, FS-865).

    python -m unittest discover -s test/support -t test -p test_fixes16_waits.py -v

Nothing here needs drome or containerd.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import unpack as up  # noqa: E402
from support import waits  # noqa: E402


class FakeDrome:
    def __init__(self, alive=True):
        self.is_alive = alive

    def alive(self):
        return self.is_alive


class FakeWorld:
    def __init__(self, alive=True):
        self.drome = FakeDrome(alive)


class Clock:
    def __init__(self):
        self.now, self.slept = 0.0, 0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.slept += 1
        self.now += seconds


class Until(unittest.TestCase):
    def until(self, w, read, ok, clock):
        return waits.until(w, read, ok, clock=clock.time, sleep=clock.sleep)

    def test_what_is_there_is_read_once(self):
        clock, reads = Clock(), []
        got = self.until(FakeWorld(), lambda: reads.append(1) or ["record"], bool, clock)
        self.assertEqual((got, len(reads), clock.slept), (["record"], 1, 0))

    def test_what_comes_later_is_read_once_it_is_there(self):
        clock, reads = Clock(), []

        def read():
            reads.append(1)
            return ["record"] if len(reads) >= 4 else []
        got = self.until(FakeWorld(), read, bool, clock)
        self.assertEqual((got, len(reads)), (["record"], 4))
        self.assertLess(clock.now, waits.READ_WAIT)

    def test_what_never_comes_gives_the_last_read_after_the_wait(self):
        clock = Clock()
        got = self.until(FakeWorld(), lambda: [], bool, clock)
        self.assertEqual(got, [])
        self.assertGreaterEqual(clock.now, waits.READ_WAIT)
        self.assertLess(clock.now, waits.READ_WAIT + 2 * waits.PAUSE)

    def test_a_drome_that_stopped_is_not_waited_for(self):
        clock = Clock()
        got = self.until(FakeWorld(alive=False), lambda: [], bool, clock)
        self.assertEqual((got, clock.slept), ([], 0))

    def test_tolerant_gives_none_for_a_read_that_cannot_be_made_yet(self):
        def read():
            raise AssertionError("the job log holds no record of c1")
        self.assertIsNone(waits.tolerant(read)())
        self.assertEqual(waits.tolerant(lambda: 3)(), 3)

    def test_tolerant_keeps_an_error_of_the_steps_own(self):
        def read():
            raise KeyError("c1")
        with self.assertRaises(KeyError):
            waits.tolerant(read)()


CHAIN = "sha256:" + "a" * 64
LEFT = f"extract-drome {CHAIN}"


class TakenOver(unittest.TestCase):
    """BS-854: the first drome's extraction is there when the watch starts; the second drome
    removes it, makes its own under the same key and commits the layer."""

    def watch(self):
        w = up.Watch([CHAIN])
        info = lambda key: {"Created": "t1"}  # noqa: E731
        w.sample({LEFT: ("", "Active")}, info)
        w.sample({}, info)
        w.sample({LEFT: ("", "Active")}, info)
        w.sample({CHAIN: ("", "Committed")}, info)
        return w

    def test_an_extraction_seen_twice_is_no_second_copy_when_one_was_taken_over(self):
        w = self.watch()
        self.assertEqual(w.problems({CHAIN: {"Created": "t1"}}, extracted_once=False), [])

    def test_it_is_a_second_extraction_where_none_was_left(self):
        w = self.watch()
        problems = w.problems({CHAIN: {"Created": "t1"}})
        self.assertEqual(len(problems), 1)
        self.assertIn("extracted 2 times", problems[0])

    def test_a_layer_unpacked_again_is_still_found(self):
        w = self.watch()
        problems = w.problems({CHAIN: {"Created": "t2"}}, extracted_once=False)
        self.assertEqual(len(problems), 1)
        self.assertIn("unpacked again", problems[0])

    def test_a_layer_not_unpacked_is_still_found(self):
        w = up.Watch([CHAIN])
        w.sample({LEFT: ("", "Active")}, lambda key: None)
        problems = w.problems({CHAIN: None}, extracted_once=False)
        self.assertEqual(len(problems), 1)
        self.assertIn("not unpacked at the end", problems[0])


class ProgramUnits(unittest.TestCase):
    def test_only_a_program_unit_containerd_reports_counts_as_started(self):
        class W:
            def units(self, job):
                return [{"role": "agent", "state": "running"}, {"role": "program", "state": "created"},
                        {"role": "program", "state": "removed", "unit": "u1"}]
        self.assertEqual(up.program_units(W(), "j"), [{"role": "program", "state": "removed", "unit": "u1"}])


if __name__ == "__main__":
    unittest.main()
