# SPDX-License-Identifier: Apache-2.0
"""Consistency checks over specs/: numbering, cross-references and traceability.

Exits 1 if any check fails, so it can gate a commit.
"""
import re
import sys
from pathlib import Path

SPECS = Path(__file__).resolve().parents[3] / "specs"

fs = (SPECS / "FUNCTIONAL-SPECS.md").read_text(encoding="utf-8")
bs = (SPECS / "BEHAVIOUR-SPECS.md").read_text(encoding="utf-8")
sc = (SPECS / "SCHEMA.yaml").read_text(encoding="utf-8")
ar = (SPECS / "ARCHITECTURE.md").read_text(encoding="utf-8")
failures = []


def check(name, ok, detail=""):
    print(("ok  " if ok else "FAIL"), name, detail)
    if not ok:
        failures.append(name)


def numbering(kind, ids):
    """IDs are identifiers, not positions: a requirement added to an earlier area keeps the
    next free number, so the set must be 1..n without gaps or repeats, in any file order."""
    nums = [int(i.split("-")[1]) for i in ids]
    dupes = sorted({n for n in nums if nums.count(n) > 1})
    gaps = [n for n in range(1, (max(nums) if nums else 0) + 1) if n not in set(nums)]
    return not dupes and not gaps, f"({len(ids)})" + (f" duplicates {dupes}" if dupes else "") + (f" gaps {gaps}" if gaps else "")


ids = re.findall(r"^#### (FS-\S+) ", fs, re.M)
check("FS numbered 1..n, no gaps or repeats", *numbering("FS", ids))
known = set(ids)
for name, text in (("FUNCTIONAL-SPECS", fs), ("BEHAVIOUR-SPECS", bs), ("SCHEMA", sc), ("ARCHITECTURE", ar)):
    bad = sorted({r for r in re.findall(r"FS-\d+\w*", text) if r not in known})
    check(f"{name} cites only existing FS", not bad, str(bad) if bad else "")

bsids = re.findall(r"@(BS-\d+)", bs)
check("BS numbered 1..n, no gaps or repeats", *numbering("BS", bsids))
unknown_bs = sorted({r for r in re.findall(r"BS-\d+", fs + ar) if r not in set(bsids)})
check("FS and ARCHITECTURE cite only existing BS", not unknown_bs, str(unknown_bs) if unknown_bs else "")

verify = len(re.findall(r"^- \*\*Verify:\*\*", fs, re.M))
traces = len(re.findall(r"^- \*\*Scenarios:\*\*", fs, re.M))
check("every FS has a Verify line", verify == len(ids), f"({verify})")
check("every FS has a Scenarios line", traces == len(ids), f"({traces})")
flagged = re.findall(r"^- \*\*Scenarios:\*\* none", fs, re.M)
check("no FS is exercised by no scenario", not flagged, f"({len(flagged)} flagged)" if flagged else "")

# Every scenario tag must sit inside a fenced gherkin block.
fenced = "".join(re.findall(r"```gherkin\n(.*?)```", bs, re.S))
outside = [t for t in re.findall(r"^\s*@(BS-\d+)", bs, re.M) if not re.search(rf"@{t}\b", fenced)]
check("every scenario sits inside a feature", not outside, str(outside) if outside else "")

# Every Scenarios line must follow its own requirement's Verify bullet.
blocks = re.split(r"(?=^#### FS-\d+ )", fs, flags=re.M)[1:]
early = [b.split()[1] for b in blocks
         if "- **Scenarios:**" in b and b.index("- **Scenarios:**") < b.index("- **Verify:**")]
check("every trace line follows its Verify", not early, str(early) if early else "")

# A withdrawn requirement (OQ-79, choice L) keeps its number; no scenario under test may carry it,
# and each of its scenarios is listed under "Withdrawn scenarios".
withdrawn = set(re.findall(r"^#### (FS-\d+) .*\(withdrawn\)$", fs, re.M))
live = {f"FS-{x}" for t in re.findall(r"^\s*@BS-\d+((?: @FS-\d+)+)\s*$", bs, re.M) for x in re.findall(r"\d+", t)}
check("no scenario under test carries a withdrawn FS", not (withdrawn & live), str(sorted(withdrawn & live)) if withdrawn & live else "")
listed = re.findall(r"^- `@BS-(\d+)` \(([^)]*)\)", bs, re.M)
stray = [f"BS-{b}" for b, ids in listed if not set(re.findall(r"FS-\d+", ids)) <= withdrawn]
check("every withdrawn scenario names only withdrawn FS", not stray, str(stray) if stray else "")

sys.exit(1 if failures else 0)
