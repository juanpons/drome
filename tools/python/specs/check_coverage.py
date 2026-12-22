# SPDX-License-Identifier: Apache-2.0
"""Turns a behave JSON report into a result per requirement, and applies test/GATE.

    python check_coverage.py <behave JSON report>

Layer 3 of code/PLAN.md. Reports, for each area under test, each FS its scenarios carry as
passed, failed or not run. An area is under test when it is listed in test/GATE (closed) or has
a feature file (started, see regen_features.py). Fails if:

- a scenario of a closed area did not pass ("The gate");
- a scenario of an area under test produced no result, or fewer results than its Examples have
  rows ("Every result arrives"): a step file that crashed on import, or a feature that lost its
  tag, would otherwise pass unseen;
- test/GATE lists an area that does not exist or has no feature file.

Scenarios of a started area that is not closed may fail; that is an area being built.
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from gherkin.parser import Parser

sys.path.insert(0, str(Path(__file__).resolve().parent))
from regen_features import ROOT, areas  # noqa: E402

GATE = ROOT / "test" / "GATE"


def scenarios(block):
    """A block's scenarios as (BS id, FS ids, results expected): one per Examples row."""
    feat = Parser().parse(block)["feature"]
    out = []
    for c in feat["children"]:
        s = c.get("scenario")
        if not s:
            continue
        tags = [t["name"].lstrip("@") for t in s["tags"]]
        bs = next(t for t in tags if re.fullmatch(r"BS-\d+", t))
        fs = [t for t in tags if re.fullmatch(r"FS-\d+", t)]
        rows = sum(len(e.get("tableBody") or []) for e in s.get("examples") or [])
        out.append((bs, fs, rows or 1))
    return out


def main(report_path):
    known = areas()
    gate = []
    if GATE.exists():
        gate = [l.strip() for l in GATE.read_text(encoding="utf-8").splitlines()
                if l.strip() and not l.lstrip().startswith("#")]
    bad = [f"FAIL test/GATE lists {a}, which is no area" for a in gate if a not in known]
    bad += [f"FAIL test/GATE lists {a}, which has no feature file" for a in gate
            if a in known and not known[a][0].exists()]
    under_test = [a for a, (path, _) in known.items() if a in gate or path.exists()]

    results = defaultdict(list)
    for feature in json.loads(Path(report_path).read_text(encoding="utf-8")):
        for el in feature.get("elements") or []:
            if el.get("type") != "scenario":
                continue
            for t in el.get("tags") or []:
                if re.fullmatch(r"BS-\d+", t.lstrip("@")):
                    results[t.lstrip("@")].append(el.get("status"))

    counts = defaultdict(int)
    for area in under_test:
        closed = area in gate
        print(f"\n== {area} ({'closed' if closed else 'being built'})")
        by_fs = defaultdict(list)
        for bs, fs, rows in scenarios(known[area][1]):
            got = results.get(bs, [])
            ran = [s for s in got if s not in ("skipped", "untested")]
            if len(ran) < rows:
                verdict = "no result"
                bad.append(f"FAIL {area} {bs}: {len(ran)} of {rows} results")
            elif all(s == "passed" for s in ran):
                verdict = "passed"
            else:
                verdict = "failed"
                if closed:
                    bad.append(f"FAIL {area} {bs} failed, and {area} is closed")
            counts[verdict] += 1
            if verdict != "passed":
                print(f"   {bs}: {verdict}")
            for f in fs:
                by_fs[f].append(verdict)
        for f in sorted(by_fs, key=lambda f: int(f[3:])):
            v = by_fs[f]
            state = ("passed" if all(x == "passed" for x in v)
                     else "failed" if "failed" in v else "not run")
            print(f"   {f}: {state}")

    print()
    if not under_test:
        print("no area under test: test/GATE is empty and no feature file exists")
    else:
        print("scenarios: " + ", ".join(f"{n} {k}" for k, n in sorted(counts.items())))
    for m in bad:
        print(m)
    print("ok   the gate holds" if not bad else f"{len(bad)} failures")
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
