# SPDX-License-Identifier: Apache-2.0
"""Copies the jobs of .gitea/workflows/linux.yaml, `pick`, the suites and their verdict, into
.gitea/workflows/release.yaml, so that a release runs what every push runs (FUNCTIONAL-SPECS.md,
FS-1004). With --check it writes nothing and exits 1 when they differ.

    python tools/python/specs/regen_release.py [--check]
"""
import sys
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parents[3] / ".gitea" / "workflows"
FROM, INTO = WORKFLOWS / "linux.yaml", WORKFLOWS / "release.yaml"
BEGIN = "  # >>> linux.yaml's jobs, copied by tools/python/specs/regen_release.py\n"
END = "  # <<<\n"


def main(argv):
    jobs = FROM.read_text(encoding="utf-8").split("\njobs:\n", 1)[1]
    now = INTO.read_text(encoding="utf-8")
    if now.count(BEGIN) != 1 or now.count(END) != 1:
        sys.exit(f"FAIL {INTO.name} has not its two marks, {BEGIN.strip()!r} and {END.strip()!r}")
    before, rest = now.split(BEGIN)
    want = before + BEGIN + jobs + END + rest.split(END)[1]
    if argv == ["--check"]:
        if now != want:
            print(f"FAIL {INTO.name} has not {FROM.name}'s jobs: run tools/python/specs/regen_release.py")
            return 1
        print(f"ok   {INTO.name} has {FROM.name}'s jobs, unchanged")
        return 0
    INTO.write_bytes(want.encode("utf-8"))
    print(f"wrote {INTO.name}" if now != want else f"{INTO.name} is as it was")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
