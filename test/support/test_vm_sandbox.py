# SPDX-License-Identifier: Apache-2.0
"""Self-test of what support/vm_sandbox.py judges for BS-657 and BS-658 (area 1.15, FS-682, FS-683): the
KVM stand-in's check, the open BS-657's `run` reports, the boot's `kvm-unusable` and the `vm` call
before any VM. No drome is needed."""
import os
import stat as st
import unittest

from support import vm_sandbox as vs


def device(mode=0o660, rdev=(1, 3), uid=0, gid=993, kind=st.S_IFCHR):
    r = os.makedev(*rdev)
    fields = (kind | mode, 0, 0, 1, uid, gid, 0, 0, 0, 0)
    s = os.stat_result(fields, {"st_rdev": r})
    return lambda path: s


def groups(name="kvm"):
    return lambda gid: name


def outcome(result, texts=(), outcomes=("failed",)):
    return {"result": result, "texts": list(texts), "model": None,
            "records": [{"kind": "settlement", "body": {"outcome": o}} for o in outcomes]}


@unittest.skipUnless(hasattr(os, "makedev"), "a POSIX host")
class StandIn(unittest.TestCase):
    def test_the_stand_in(self):
        self.assertEqual(vs.stand_in_problems("/dev/kvm", device(), groups()), [])

    def test_what_is_not_it(self):
        for what, stat, group in (("a real KVM", device(rdev=(10, 232)), groups()),
                                  ("open to others", device(mode=0o666), groups()),
                                  ("its group cannot write", device(mode=0o640), groups()),
                                  ("owned by a user", device(uid=1000), groups()),
                                  ("another group", device(), groups("drome")),
                                  ("a unit's group", device(gid=(1 << 30) + 5), groups()),
                                  ("a file", device(kind=st.S_IFREG), groups())):
            with self.subTest(what):
                self.assertTrue(vs.stand_in_problems("/dev/kvm", stat, group))

    def test_a_missing_device(self):
        def gone(path):
            raise FileNotFoundError(2, "No such file or directory", path)
        self.assertTrue(vs.stand_in_problems("/dev/kvm", gone, groups()))


class Answers(unittest.TestCase):
    def test_the_open(self):
        ok = {"exitStatus": 0, "stdout": "crw-rw---- 1 65534 65534 1, 3 /dev/kvm\nuid=0(root)\nopened\n"}
        self.assertEqual(vs.open_problems(ok), [])
        self.assertTrue(vs.open_problems({"exitStatus": 1, "stdout": "uid=0(root)\n",
                                          "stderr": "sh: 1: cannot create /dev/kvm: Permission denied"}))
        self.assertTrue(vs.open_problems({"exitStatus": 0, "stdout": "opened\nsomething after\n"}))

    def test_the_boots_error(self):
        reason = ("/dev/kvm was given to this VM sandbox but does not answer as KVM; declare vm.kvm: false "
                  "in the Tool to boot it emulated")
        good = outcome({"error": "kvm-unusable", "reason": reason})
        self.assertEqual(vs.boot_error_problems(good, "kvm-unusable", "vm.kvm: false"), [])
        self.assertTrue(vs.boot_error_problems(outcome({"error": "boot-failed", "reason": reason}),
                                               "kvm-unusable", "vm.kvm: false"))
        self.assertTrue(vs.boot_error_problems(outcome({"error": "kvm-unusable", "reason": "no KVM"}),
                                               "kvm-unusable", "vm.kvm: false"))
        self.assertTrue(vs.boot_error_problems(outcome({"ports": {"22": 10022}}, outcomes=("success",)),
                                               "kvm-unusable", "vm.kvm: false"))
        as_text = outcome("not an object", texts=[f"kvm-unusable: {reason}"])
        self.assertEqual(vs.boot_error_problems(as_text, "kvm-unusable", "vm.kvm: false"), [])

    def test_the_vm_call_before_any_vm(self):
        good = outcome({"error": "vm-not-booted", "reason": "vm needs a booted VM: call boot first"})
        self.assertEqual(vs.not_booted_problems(good), [])
        ran = outcome({"exitStatus": 0, "stdout": "", "stderr": ""}, outcomes=("success",))
        self.assertEqual(len(vs.not_booted_problems(ran)), 3)
        self.assertTrue(vs.not_booted_problems(outcome({"error": "unknown-action", "reason": "vm?"})))


if __name__ == "__main__":
    unittest.main()
