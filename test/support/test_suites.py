# SPDX-License-Identifier: Apache-2.0
"""Self-test of area 12.4's support (support/suites.py) on its own, before any step relies on it.

    python -m unittest discover -s test/support -t test -p test_suites.py -v

Nothing here needs drome, and nothing here judges the picker or the lock: the repositories the
scenarios build are read with git.
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import pins, suites  # noqa: E402

A, B = "alpha", "beta"


class Words(unittest.TestCase):
    def test_the_files_a_step_changes(self):
        self.assertEqual(suites.changes('"a/b.py" alone'), [("a/b.py", None, None)])
        self.assertEqual(suites.changes('"a" and "b"'), [("a", None, None), ("b", None, None)])
        self.assertEqual(suites.changes('"a", moved to "b"'), [("a", "moved to", "b")])
        self.assertEqual(suites.changes('"l", listing "n", and "tools/n/m.py"'),
                         [("l", "listing", "n"), ("tools/n/m.py", None, None)])
        for text in ("a", '"a" or "b"', '"a", copied to "b"'):
            with self.assertRaises(AssertionError):
                suites.changes(text)

    def test_a_file_of_a_folder_listed_with_it_is_new(self):
        self.assertEqual(suites.base_paths(suites.changes('"l", listing "n", and "tools/n/m.py"')), ["l"])
        self.assertEqual(suites.base_paths(suites.changes('"a", moved to "b"')), ["a"])

    def test_the_suites_named(self):
        every = suites.every_suite()
        self.assertEqual(every[0], "drome")
        self.assertEqual(suites.suites_named("every suite"), every)
        self.assertEqual(suites.suites_named("no suite"), [])
        self.assertEqual(suites.suites_named(f'"{every[1]}" and "drome" alone'), [every[1], "drome"])
        with self.assertRaises(AssertionError):
            suites.suites_named('"no-such-suite" alone')

    def test_the_results(self):
        every = suites.every_suite()
        self.assertEqual(suites.results("every one was skipped"), dict.fromkeys(every, "skipped"))
        got = suites.results(f'"{every[1]}" passed and "drome" was cancelled')
        self.assertEqual((got[every[1]], got["drome"], got[every[2]]), ("success", "cancelled", "skipped"))
        got = suites.results(f'"{every[1]}" passed and the others were skipped')
        self.assertEqual((got[every[1]], got["drome"]), ("success", "skipped"))
        self.assertEqual(suites.results(f'"{every[1]}" gave no result')[every[1]], "")
        with self.assertRaises(AssertionError):
            suites.results('"drome" vanished')

    def test_at_fault_is_a_whole_name_on_a_line_that_fails(self):
        text = "ok   alpha: passed\nFAIL beta-two: failure\nthe push fails: beta-two"
        self.assertEqual(suites.at_fault(text, [A, B, "beta-two"]), ["beta-two"])


class Lists(unittest.TestCase):
    def test_folders_and_jobs(self):
        files = [f"tools/{A}/x.py"]
        self.assertEqual(suites.list_problems([A], files, {A: {}}), [])
        self.assertEqual(len(suites.list_problems([A, B], files, {A: {}})), 2)
        self.assertEqual(len(suites.list_problems([], files, {})), 1)

    def test_a_folder_with_a_manifest_is_listed(self):
        files = [f"tools/{A}/deep/tool.yaml", f"tools/{B}/tool.yaml", "tools/python/x.py", "tools/tool.yaml"]
        self.assertEqual(suites.unlisted_folders([A], files, "tools/", "tool.yaml"), [B])
        with self.assertRaises(AssertionError):
            suites.unlisted_folders([A], ["tools/python/x.py"], "tools/", "tool.yaml")

    def test_a_path_no_suite_reads(self):
        roots, but = ["code/", "test/"], ["test/examples/"]
        self.assertEqual(suites.none_problems(["raw/", "test/examples/", "README.md"], roots, but), [])
        self.assertEqual(suites.none_problems(["test/", "code", "code/x.rs", "test/examples-2/"], roots, but),
                         ["test/", "code", "code/x.rs", "test/examples-2/"])

    def release(self, **build):
        verdict = {"needs": ["pick", "drome", A], "steps": [{"run": f"python {suites.PICKER} --verdict"}]}
        return {"pick": {}, "drome": {}, A: {}, "suites": verdict, "build": {"needs": "suites", **build}}

    def test_a_release_builds_after_the_verdict(self):
        every = ["drome", A]
        self.assertEqual(suites.release_problems(self.release(), every), [])
        self.assertEqual(len(suites.release_problems(self.release(needs="pick"), every)), 1)
        self.assertEqual(len(suites.release_problems(self.release(**{"if": "${{ always() }}"}), every)), 1)
        self.assertEqual(len(suites.release_problems(self.release(), [*every, B])), 2)
        without = self.release()
        del without["build"]
        self.assertEqual(len(suites.release_problems(without, every)), 1)


@unittest.skipIf(shutil.which("git") is None, "no git")
class Repository(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="suites-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

        class W:
            pass
        self.w = W()
        self.w.proj, self.w.tmp = {}, self.tmp

    def git(self, *args):
        return pins.git(suites.the_repository(self.w), *args)

    def names(self, *commits):
        return sorted(self.git("diff", "--no-renames", "--name-only", *commits).splitlines())

    def test_a_branch_changes_what_the_step_names(self):
        suites.branch_changing(self.w, suites.changes('"code/x", moved to "code/y"'))
        self.assertEqual(self.names("origin/main", "HEAD"), ["code/x", "code/y"])

    def test_a_pull_request_that_lists_a_folder(self):
        suites.pull_request(self.w, "build/x", suites.changes('"tools/SUITES", listing "n", and "tools/n/m.py"'))
        pr = pins.state(self.w)["pr"]
        self.assertEqual(self.names(pr["base"], pr["head"]), ["tools/SUITES", "tools/n/m.py"])
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", pr["base"], "tools/n"), "")
        self.assertIn("\ntool n", self.git("show", f"{pr['head']}:tools/SUITES"))

    def test_main_moves_on_and_the_branch_does_not(self):
        head = suites.branch_changing(self.w, [("code/x", None, None)])
        suites.main_moves_on(self.w, A)
        self.assertEqual((self.git("rev-parse", "HEAD"), suites.state(self.w)["head"]), (head, head))
        self.assertEqual(self.names("HEAD...origin/main"), [f"tools/{A}/moved-on.txt"])

    def test_what_passed_is_recorded_where_it_passed_and_fetched(self):
        suites.new_repository(self.w)
        at = suites.state(self.w)["head"]
        suites.passed(self.w, "drome")
        suites.change(self.w, [("code/x", None, None)])
        suites.fetch_passed(self.w)
        self.assertEqual(self.git("for-each-ref", "--format=%(refname) %(objectname)", "refs/ci"),
                         f"refs/ci/passed/drome {at}")


if __name__ == "__main__":
    unittest.main()
