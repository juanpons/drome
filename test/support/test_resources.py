# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/resources.py and the steps of area 7.3 (test/steps/resources.py): the manifests
they build against SCHEMA.yaml, the inventory h1 is started with, the programs' shell where a busybox
is at hand, and the readings of what a unit reports, a `waiting` record, the question past a wait and
client.hosts(). No drome is needed."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from support import resources as rs
from support.test_manifests import CLASSES, Endpoint, validator
from support.world import REPORTER, World

IMAGE = "docker.io/drome-test/program:1"
DEVICES = ["/dev/drome-gpu0"]


def busybox():
    return shutil.which("busybox")


def good_report(**over):
    r = {"nproc": "4", "cpumax": "400000 100000", "memory": str(16 * rs.GIB), "swap": "0",
         "devices": " /dev/drome-gpu0", "gpus": "0",
         "resources": json.dumps({"cpus": 4, "memoryMiB": 16384, "maxRunSeconds": None,
                                  "gpus": [{"index": 0, "kind": "drome-test-gpu",
                                            "devices": ["/dev/drome-gpu0"]}]})}
    r.update(over)
    return r


class ResourcesHold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = validator()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="resources-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = World(self.tmp)
        w.classes = dict(CLASSES)
        w.doubles = {t: Endpoint(f"mcp://127.0.0.1:{9700 + i}/mcp")
                     for i, t in enumerate(CLASSES) if CLASSES[t] != "sandbox"}
        w.models = []
        w.job_name = rs.JOB
        w.program_image = lambda marker=None: IMAGE
        self.w = w
        patcher = mock.patch.object(rs, "image", lambda applets=(): IMAGE + "-nproc")
        patcher.start()
        self.addCleanup(patcher.stop)

    def assertValid(self, manifest):
        errors = sorted(self.v.iter_errors(manifest), key=lambda e: list(e.path))
        self.assertFalse(errors, "\n".join(
            f"{manifest['kind']} {manifest['metadata']['name']}: "
            f"{'/'.join(map(str, e.path)) or '(top)'}: {e.message}" for e in errors))

    def background(self):
        rs.max_gpus(self.w, 2)
        rs.default_wait(self.w, 600)

    def node_of(self, doc, name):
        return [n for n in doc["spec"]["nodes"] if n["name"] == name][0]

    # --- the manifests

    def test_the_policy_validates(self):
        self.background()
        m = self.w.policy_manifest()
        self.assertValid(m)
        self.assertEqual(m["spec"]["maxResources"], {"gpus": 2})
        self.assertEqual(m["spec"]["resourceWaitSeconds"], 600)

    def test_every_job_of_area_7_3_validates(self):
        shapes = {
            "BS-247": lambda w: rs.node(w, "t1", {"cpus": 4, "memoryMiB": 16384, "gpus": 1},
                                        rs.sees("t1", DEVICES), rs.image(rs.SEES_APPLETS)),
            "BS-248": lambda w: rs.node(w, "t1", {"gpus": 3}),
            "BS-286": lambda w: rs.node(w, "t1", {"gpus": 1, "gpuKind": "gpu-xl"}),
            "BS-251": lambda w: rs.node(w, "t1", {"maxRunSeconds": 60}, rs.checkpointed(
                "t1", "state.json", rs.checkpoint_content())).update(checkpoint="state.json"),
            "BS-252": lambda w: (rs.node(w, "t1", {"memoryMiB": 1024},
                                         rs.allocates("t1", rs.GIB + rs.OVER_BY)),
                                 rs.other_runs(w, "t2")),
        }
        for bs, build in shapes.items():
            with self.subTest(bs):
                self.setUp()
                self.background()
                build(self.w)
                doc = self.w.job_manifest()
                self.assertValid(doc)
                self.assertEqual(doc["spec"]["policy"], "policy-j1")
                t1 = self.node_of(doc, "t1")
                self.assertEqual(t1["executes"], "program")
                self.assertIn(REPORTER, t1["tools"])
                self.assertTrue(t1["resources"])
                if bs == "BS-252":
                    self.assertNotIn("resources", self.node_of(doc, "t2"))

    def test_the_two_jobs_of_bs_249_and_bs_250_validate(self):
        for wait in (None, 60):
            with self.subTest(wait=wait):
                self.setUp()
                self.background()
                rs.node(self.w, "t1", {"gpus": 1}, rs.held_then_done("t1"))
                wanted = {"gpus": 1} if wait is None else {"gpus": 1, "maxWaitSeconds": wait}
                rs.second(self.w, "t2", wanted, rs.starts_with("t2", DEVICES))
                j1, j2 = self.w.job_manifest(), rs.second_doc(self.w)
                self.assertValid(j1)
                self.assertValid(j2)
                self.assertEqual([n["name"] for n in j1["spec"]["nodes"]], ["t1"])
                self.assertEqual([n["name"] for n in j2["spec"]["nodes"]], ["t2"])
                self.assertEqual(j2["metadata"]["name"], rs.SECOND_JOB)
                self.assertEqual(j2["spec"]["policy"], "policy-j1")
                self.assertEqual(self.node_of(j2, "t2")["resources"], wanted)
                self.assertTrue(rs.is_second(self.w, "t2"))

    def test_a_node_declaring_too_much_is_still_a_valid_manifest(self):
        """The rejections of BS-248 and BS-286 are drome's, at admission, not the schema's."""
        self.background()
        rs.node(self.w, "t1", {"gpus": 3, "gpuKind": "gpu-xl"})
        self.assertValid(self.w.job_manifest())

    # --- h1

    def test_the_inventory(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DROME_TEST_GPU", None)
            os.environ.pop("DROME_TEST_MEMORY_MIB", None)
            self.assertEqual(rs.inventory(), {"memoryMiB": 32768, "gpus": [
                {"kind": "drome-test-gpu", "devices": ["/dev/drome-gpu0"]}]})
        with mock.patch.dict(os.environ, {"DROME_TEST_GPU": "arc:/dev/dri/renderD128",
                                          "DROME_TEST_MEMORY_MIB": "detect"}):
            self.assertEqual(rs.inventory(), {"gpus": [{"kind": "arc",
                                                        "devices": ["/dev/dri/renderD128"]}]})
        with mock.patch.dict(os.environ, {"DROME_TEST_GPU": "arc"}):
            with self.assertRaises(AssertionError):
                rs.gpu()

    def test_the_declared_memory_is_what_the_host_reports_from_area_7_11(self):
        """fixes-14: where h1's memory is declared and drome takes --test-host-memory, the seam's
        file gives it as total and as available; before area 7.11, or with the memory detected,
        drome is started as it was."""
        doc = {"memoryMiB": 32768, "gpus": []}
        with mock.patch.object(rs, "supports", lambda bin, flag: flag == "--test-host-memory"):
            got = rs.fixed_memory(self.w, doc)
            self.assertEqual(got[0], "--test-host-memory")
            with open(got[1], encoding="utf-8") as f:
                self.assertEqual(json.load(f), {"memTotalMiB": 32768, "memAvailableMiB": 32768})
            self.assertEqual(os.path.dirname(got[1]), str(self.w.tmp))
            self.assertEqual(rs.fixed_memory(self.w, {"gpus": []}), [])
        with mock.patch.object(rs, "supports", lambda bin, flag: flag == "--host-resources"):
            self.assertEqual(rs.fixed_memory(self.w, doc), [])

    def test_h1_is_started_with_its_declared_memory_fixed(self):
        started = []
        self.w.serve_with = started.append
        self.w.areas_built = lambda: {"7.3", "7.11"}
        with mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(rs, "offered", lambda w: {"name": "h1"}), \
                mock.patch.object(rs, "supports", lambda bin, flag: True):
            os.environ.pop("DROME_TEST_GPU", None)
            os.environ.pop("DROME_TEST_MEMORY_MIB", None)
            rs.background(self.w, "h1", 1)
        command = started[0]
        self.assertEqual(command[:3], ["--host-name", "h1", "--host-resources"])
        self.assertEqual(command[4], "--test-host-memory")
        with open(command[3], encoding="utf-8") as f:
            declared = json.load(f)["memoryMiB"]
        with open(command[5], encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"memTotalMiB": declared, "memAvailableMiB": declared})

    def test_what_hosts_answers(self):
        h1 = {"name": "h1", "cpus": 6, "memoryMiB": 32768,
              "gpus": [{"index": 0, "kind": "drome-test-gpu"}],
              "free": {"cpus": 6, "memoryMiB": 32768, "gpus": [0]}}
        self.assertEqual(rs.host_problems([h1], "drome-test-gpu"), h1)
        for bad in ([dict(h1, name="desktop")], [h1, dict(h1, name="h2")],
                    [dict(h1, gpus=[])], [dict(h1, gpus=[{"index": 0, "kind": "arc"}])],
                    [dict(h1, free={"gpus": []})]):
            with self.subTest(bad=bad), self.assertRaises(AssertionError):
                rs.host_problems(bad, "drome-test-gpu")

    def test_the_background_fails_as_not_implemented_before_area_7_3(self):
        self.w.areas_built = lambda: {"7.2"}
        with self.assertRaises(AssertionError) as e:
            rs.background(self.w, "h1", 1)
        self.assertIn("not implemented", str(e.exception))
        with self.assertRaises(AssertionError):
            rs.background(self.w, "h2", 1)

    # --- readings

    def test_what_a_unit_sees(self):
        self.assertEqual(rs.sees_problems(good_report(), 4, 16, 1, DEVICES), [])
        for over in ({"nproc": "6"}, {"memory": "max"}, {"devices": ""}, {"gpus": ""},
                     {"gpus": "0,1"}, {"resources": "cat: can't open"},
                     {"resources": json.dumps({"cpus": 4, "memoryMiB": 16384, "gpus": []})},
                     {"resources": json.dumps({"cpus": 2, "memoryMiB": 16384, "gpus": [
                         {"index": 0, "devices": DEVICES}]})}):
            with self.subTest(over=over):
                self.assertTrue(rs.sees_problems(good_report(**over), 4, 16, 1, DEVICES))

    def test_a_waiting_record(self):
        self.assertEqual(rs.waiting_problems(
            {"attempt": "a2", "resources": {"gpus": 1}, "free": {"cpus": 6, "gpus": []}}, 1), [])
        for bad in ({"attempt": "a2", "resources": {"gpus": 1}},
                    {"attempt": "a2", "resources": {"gpus": 1}, "free": {"gpus": [0]}},
                    {"attempt": "a2", "resources": {}, "free": {"gpus": []}}):
            with self.subTest(bad=bad):
                self.assertTrue(rs.waiting_problems(bad, 1))

    def test_the_question_past_a_wait(self):
        q = {"question": "a2-resources", "open": True, "raisedBy": "resources",
             "addressedTo": "person", "names": {"resources": {"gpus": 1}, "free": {"gpus": []}}}
        self.assertEqual(rs.question_problems(q), [])
        for over in ({"question": "a2-approval"}, {"raisedBy": "budget"},
                     {"addressedTo": "agent"}, {"names": {"free": {"gpus": []}}}):
            with self.subTest(over=over):
                self.assertTrue(rs.question_problems(dict(q, **over)))

    def test_moments(self):
        self.assertEqual(rs.moment("2026-10-10T00:01:00.000Z") - rs.moment("2026-10-10T00:00:00Z"), 60)


@unittest.skipUnless(busybox() and sys.platform.startswith("linux"), "needs busybox on Linux")
class ProgramsRun(unittest.TestCase):
    """The programs' shell, in the host's busybox, as in a unit."""

    def sh(self, script, limit=None):
        def cap():
            import resource
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        return subprocess.run([busybox(), "sh", "-c", script], capture_output=True, text=True,
                              timeout=120, preexec_fn=cap if limit else None)

    def test_allocating_holds_the_bytes(self):
        out = self.sh(rs.allocate(1 << 20) + '; echo "${#v}"')
        self.assertEqual(out.stdout.strip(), str(1 << 20), out.stderr)

    def test_allocating_past_a_limit_fails(self):
        out = self.sh(rs.allocate(512 << 20) + '; echo "${#v}"', limit=256 << 20)
        self.assertNotEqual(out.stdout.strip(), str(512 << 20))

    def test_devices_present(self):
        out = self.sh(rs.devices_present(["/dev/null", "/dev/drome-no-such", "/etc/hostname"])
                      + '; echo "$d"')
        self.assertEqual(out.stdout.split(), ["/dev/null"])

    def test_opens_each_device_of_resources_json(self):
        """BS-531's loop, its resources.json a file of the test's own: /dev/null opens, and on a
        host with the 0660 stand-in that the tests' user is not in the group of, it does not."""
        paths = ["/dev/null"]
        stand_in = "/dev/drome-gpu0"
        if os.path.exists(stand_in) and not os.access(stand_in, os.R_OK | os.W_OK):
            paths.append(stand_in)
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        res = os.path.join(d, "resources.json")
        with open(res, "w") as f:
            json.dump({"gpus": [{"index": 0, "kind": "k", "devices": paths}]}, f)
        script = rs.opens("t1").split("; /bin/unit")[0].replace("/run/drome/resources.json", res)
        out = self.sh(script + '; echo "$got"')
        got = rs.opened({"opened": out.stdout})
        self.assertEqual(got.get("/dev/null"), "ok", out.stderr)
        self.assertEqual(sorted(got), sorted(paths))
        if stand_in in paths:
            self.assertTrue(got[stand_in].startswith("failed"), got)


class Devices(unittest.TestCase):
    """BS-531's Given: a device its owner and group alone may open."""

    def stat(self, mode, uid=0, gid=1009):
        import stat as st
        return lambda path: os.stat_result((st.S_IFCHR | mode, 0, 0, 1, uid, gid, 0, 0, 0, 0))

    def test_owner_and_group_alone(self):
        self.assertEqual(rs.device_problems(["/dev/x"], self.stat(0o660)), [])
        self.assertEqual(len(rs.device_problems(["/dev/x"], self.stat(0o666))), 1)
        self.assertEqual(len(rs.device_problems(["/dev/x"], self.stat(0o600))), 1)
        self.assertEqual(len(rs.device_problems(["/dev/x"], self.stat(0o660, gid=(1 << 30) + 5))), 1)

    def test_what_was_opened(self):
        self.assertEqual(rs.opened({"opened": " /dev/a:ok /dev/b:failed:sh:_Permission_denied"}),
                         {"/dev/a": "ok", "/dev/b": "failed:sh:_Permission_denied"})


class HostLoad(unittest.TestCase):
    """BS-534 (fixes-9): the hostLoad of a record ending an attempt, and the load the test keeps."""

    def test_a_whole_host_load(self):
        body = {"hostLoad": {"cpus": 8, "busy": 0.55, "busyPeak": 0.7, "drome": 0.01}}
        self.assertEqual(rs.host_load_problems(body), [])

    def test_what_is_wrong_with_one(self):
        self.assertEqual(len(rs.host_load_problems({"outcome": "failed"})), 1)
        self.assertEqual(len(rs.host_load_problems({"hostLoad": {"cpus": 8, "busy": 0.5}})), 1)
        self.assertEqual(len(rs.host_load_problems(
            {"hostLoad": {"cpus": 8, "busy": 55, "busyPeak": 70, "drome": 0}})), 2)
        self.assertEqual(len(rs.host_load_problems(
            {"hostLoad": {"cpus": 8, "busy": 0.6, "busyPeak": 0.5, "drome": 0}})), 1)

    def test_the_load_spins_on_half_the_cpus_and_stops(self):
        load = rs.Load()
        self.assertEqual(load.n, max(1, round((os.cpu_count() or 1) / 2)))
        load.n = 1
        load.start()
        try:
            self.assertIsNone(load.procs[0].poll())
        finally:
            load.stop()
        self.assertEqual(load.procs, [])

    def test_the_sleeper_outlasts_its_limit(self):
        self.assertTrue(rs.sleeper("slow", 10).startswith("sleep 10; "))


class Scratch(unittest.TestCase):
    """BS-536 and BS-537 (fixes-9 v2, FS-563): scratch space, its writes, where it is on the host,
    and the waiting record for disk."""

    LISTING = ("total 49152|-rw-r--r--    1 0        0         50331648 Nov  3 14:00 first|"
               "-rw-r--r--    1 0        0         16252928 Nov  3 14:00 second|")

    DD_OK = "48+0 records in 48+0 records out 50331648 bytes (48.0MB) copied, 0.05 seconds, 960MB/s "
    DD_FULL = ("dd: error writing '/work/second': No space left on device 11+0 records in "
               "10+0 records out ")

    def report(self, **over):
        r = {"ar": "0", "ae": self.DD_OK, "br": "1", "be": self.DD_FULL, "listing": self.LISTING}
        r.update(over)
        return r

    @staticmethod
    def busybox():
        """The busybox units are built from, or None."""
        from doubles import sandbox
        try:
            return sandbox.find_busybox()
        except Exception:  # noqa: BLE001 - no busybox here: the test is skipped
            return None

    def in_busybox(self, script):
        """`script` run by busybox's sh with busybox's applets alone on PATH, as in a unit: what
        it printed."""
        bb = self.busybox()
        if not bb or not os.path.exists("/dev/full"):
            self.skipTest("needs busybox and /dev/full")
        with tempfile.TemporaryDirectory() as d:
            for a in ("sh", "dd", "tr", "printf", "echo", "head", "ls", "["):
                os.symlink(bb, os.path.join(d, a))
            return subprocess.run([os.path.join(d, "sh"), "-c", script], capture_output=True,
                                  text=True, env={"PATH": d}).stdout.strip()

    def test_ls_sizes(self):
        self.assertEqual(rs.listed_sizes(self.LISTING), {"first": 48 * rs.MIB, "second": 16252928})
        self.assertEqual(rs.listed_sizes("ls: /work: No such file or directory|"), {})

    def test_the_writes_as_bs_536_wants_them(self):
        self.assertEqual(rs.scratch_write_problems(self.report(), 48), [])

    def test_what_is_wrong_with_the_writes(self):
        self.assertEqual(len(rs.scratch_write_problems(self.report(br="0", be=""), 48)), 2)
        self.assertEqual(len(rs.scratch_write_problems(
            self.report(ar="1", ae="sh: can't create /work/first: Read-only file system",
                        listing="ls: /work: No such file or directory|"), 48)), 2)
        self.assertEqual(len(rs.scratch_write_problems(
            self.report(be="dd: error writing '/work/second': Disk quota exceeded"), 48)), 1)
        self.assertEqual(len(rs.scratch_write_problems(
            self.report(be="head: standard output: I/O error"), 48)), 1)

    def test_the_program_writes_with_dd_reports_gates_and_ends(self):
        s = rs.scratch_writer("t1", 48, 32)
        self.assertIn(f"dd if=/dev/zero of=/work/first bs={rs.MIB} count=48", s)
        self.assertIn(f"dd if=/dev/zero of=/work/second bs={rs.MIB} count=32", s)
        self.assertNotIn("head -c", s)
        self.assertIn("dd", rs.SCRATCH_APPLETS)
        self.assertLess(s.index("report=scratch"), s.index("report=gate"))
        self.assertLess(s.index("report=gate"), s.index("POST /v1/output"))

    def test_busybox_dd_names_no_space_and_goes_on(self):
        out = self.in_busybox("set -e; " + rs.write("/dev/full", 1, "b") + '; echo "$br|$be"')
        status, _, err = out.partition("|")
        self.assertNotEqual(status, "0")
        self.assertIn(rs.NO_SPACE.lower(), err.lower())
        self.assertNotIn("\n", err)

    def test_busybox_head_does_not_name_it(self):
        """Why BS-536 writes with dd (fixes-9 v3): busybox's head says only "I/O error"."""
        out = self.in_busybox('e=$( { head -c 100000 /dev/zero > /dev/full; } 2>&1 ); echo "$e"')
        self.assertIn("error", out.lower())
        self.assertNotIn(rs.NO_SPACE.lower(), out.lower())

    def test_a_busybox_dd_write_that_fits_is_whole(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "first")
            out = self.in_busybox(rs.write(path, 3, "a") + '; echo "$ar|$ae"')
            status, _, said = out.partition("|")
            self.assertEqual(status, "0")
            self.assertEqual(rs.scratch_write_problems(
                {"ar": status, "ae": said, "br": "1", "be": rs.NO_SPACE,
                 "listing": f"-rw-r--r-- 1 0 0 {3 * rs.MIB} Nov 3 14:00 first|"}, 3), [])
            self.assertEqual(os.path.getsize(path), 3 * rs.MIB)

    def check_status(self, first, second, first_mib=3):
        """BS-538's Check script under busybox, writing to `first` and `second`: (status, said)."""
        bb = self.busybox()
        if not bb or not os.path.exists("/dev/full"):
            self.skipTest("needs busybox and /dev/full")
        with tempfile.TemporaryDirectory() as d:
            for a in ("sh", "dd", "tr", "printf", "echo", "ls", "["):
                os.symlink(bb, os.path.join(d, a))
            script = rs.scratch_check(first_mib, 1, first=first, second=second,
                                      where=os.path.dirname(first))
            p = subprocess.run([os.path.join(d, "sh"), "-c", script], capture_output=True,
                               text=True, env={"PATH": d})
            return p.returncode, p.stdout.strip()

    def test_bs_538_check_passes_when_the_second_write_finds_no_space(self):
        with tempfile.TemporaryDirectory() as d:
            status, said = self.check_status(os.path.join(d, "first"), "/dev/full")
            self.assertEqual(status, 0, said)
            self.assertIn(rs.NO_SPACE, said)

    def test_bs_538_check_fails_when_the_second_write_fits(self):
        with tempfile.TemporaryDirectory() as d:
            status, said = self.check_status(os.path.join(d, "first"), os.path.join(d, "second"))
            self.assertEqual(status, 1, said)

    def test_bs_538_check_fails_when_the_first_write_fails(self):
        status, said = self.check_status("/nonexistent/first", "/dev/full")
        self.assertEqual(status, 1, said)

    def test_bs_538_check_script(self):
        s = rs.scratch_check(48, 32)
        self.assertIn(f"dd if=/dev/zero of=/work/first bs={rs.MIB} count=48", s)
        self.assertIn(f"dd if=/dev/zero of=/work/second bs={rs.MIB} count=32", s)
        self.assertIn(f'[ "$5" = {48 * rs.MIB} ]', s)
        self.assertTrue(s.endswith("exit 1"))

    def test_a_bind_mount_is_its_source(self):
        spec = {"mounts": [{"destination": "/proc", "type": "proc", "source": "proc"},
                           {"destination": "/work", "type": "bind", "source": "/s/scratch/a1",
                            "options": ["rbind", "rw"]}]}
        got = rs.scratch_place(spec, backing=lambda d: None, mounted=lambda p: [])
        self.assertEqual((got["paths"], got["problems"]), (["/s/scratch/a1"], []))

    def test_a_loop_filesystem_on_the_source_adds_its_file(self):
        spec = {"mounts": [{"destination": "/work", "source": "/s/scratch/a1", "options": ["bind"]}]}
        got = rs.scratch_place(spec, backing=lambda d: "/s/scratch/a1.img" if d == "/dev/loop4" else None,
                               mounted=lambda p: ["/dev/loop4"])
        self.assertEqual(got["paths"], ["/s/scratch/a1", "/s/scratch/a1.img"])

    def test_a_loop_device_is_its_file(self):
        spec = {"mounts": [{"destination": "/work", "type": "ext4", "source": "/dev/loop4"}]}
        got = rs.scratch_place(spec, backing=lambda d: "/s/a1.img", mounted=lambda p: [])
        self.assertEqual((got["paths"], got["problems"]), (["/s/a1.img"], []))

    def test_no_work_or_a_tmpfs_is_a_problem(self):
        self.assertEqual(len(rs.scratch_place({"mounts": []})["problems"]), 1)
        spec = {"mounts": [{"destination": "/work", "type": "tmpfs", "source": "tmpfs",
                            "options": ["size=64m"]}]}
        self.assertEqual(len(rs.scratch_place(spec)["problems"]), 1)

    def test_what_is_left(self):
        place = {"paths": ["/a", "/b"]}
        self.assertEqual(rs.scratch_left(place, exists=lambda p: False, mounted=lambda p: []), [])
        self.assertEqual(rs.scratch_left(place, exists=lambda p: p == "/a",
                                         mounted=lambda p: ["/dev/loop1"] if p == "/b" else []),
                         ["/a", "a mount at /b"])

    def test_mountinfo_is_read(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "mountinfo")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("36 25 7:4 / /s/scratch/a1 rw,relatime shared:1 - ext4 /dev/loop4 rw\n"
                        "37 25 0:5 / /proc rw - proc proc rw\n")
            self.assertEqual(rs.mount_sources("/s/scratch/a1", path), ["/dev/loop4"])
            self.assertEqual(rs.mount_sources("/s/scratch/a2", path), [])

    def test_waiting_on_disk(self):
        body = {"attempt": "a2", "resources": {"diskMiB": 600}, "free": {"diskMiB": 400, "gpus": [0]}}
        self.assertEqual(rs.disk_waiting_problems(body, 600), [])
        self.assertEqual(len(rs.disk_waiting_problems({"resources": {"diskMiB": 600}}, 600)), 1)
        self.assertEqual(len(rs.disk_waiting_problems(
            {"resources": {"gpus": 1}, "free": {"diskMiB": 1000}}, 600)), 2)


if __name__ == "__main__":
    unittest.main()
