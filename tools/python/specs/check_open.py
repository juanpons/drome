# SPDX-License-Identifier: Apache-2.0
"""OPEN.md is the only place an open question lives.

Fails if a file cites an OQ that OPEN.md does not define, if OPEN.md defines one nothing cites,
or if a live (not struck through) numbered item is left in a section's open list instead of
being moved to OPEN.md.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OPEN = ROOT / "OPEN.md"
CITERS = ["specs/FUNCTIONAL-SPECS.md", "specs/BEHAVIOUR-SPECS.md", "specs/ARCHITECTURE.md",
          "specs/SCHEMA.yaml", "code/PLAN.md", "README.md"]
failures = []


def check(name, ok, detail=""):
    print(("ok  " if ok else "FAIL"), name, detail)
    if not ok:
        failures.append(name)


text = OPEN.read_text(encoding="utf-8")
defined = re.findall(r"^### (OQ-\d+) ", text, re.M)
nums = sorted(int(i.split("-")[1]) for i in defined)
check("OQ numbered 1..n, no gaps or repeats",
      nums == list(range(1, len(nums) + 1)), f"({len(nums)})")

settled = len(re.findall(r"^\*\*Settled ", text, re.M))
check("every open question says what would settle it", settled == len(defined), f"({settled})")

cited = set()
for rel in CITERS:
    p = ROOT / rel
    if not p.exists():
        continue
    body = p.read_text(encoding="utf-8")
    here = set(re.findall(r"OQ-\d+", body))
    bad = sorted(here - set(defined))
    check(f"{rel} cites only defined questions", not bad, str(bad) if bad else "")
    cited |= here

# A question may live in OPEN.md alone when it is work outstanding rather than a gap in a
# file; such a question says so in its own text.
selfheld = set(re.findall(r"^### (OQ-\d+)[^\n]*\n\*Cited from this file alone", text, re.M))
orphans = sorted(set(defined) - cited - selfheld, key=lambda i: int(i.split("-")[1]))
check("every question is reachable from a file", not orphans,
      f"not cited: {orphans}" if orphans else f"({len(selfheld)} held here)")

# A section keeps its decided items, struck through, under "Decided in …"; anything still open
# moved here. The heading says so, and each list points back, so neither drifts.
fs = (ROOT / "specs" / "FUNCTIONAL-SPECS.md").read_text(encoding="utf-8")
stale = re.findall(r"^### Open in ([^\n]+)$", fs, re.M)
check("no section still calls its list open", not stale, str(stale) if stale else "")

live, unlinked = [], []
for m in re.finditer(r"^### Decided in ([^\n]+)\n(.*?)(?=\n## |\n#### |\Z)", fs, re.S | re.M):
    for item in re.findall(r"^\s*(\d+)\. (?!~~)(\*\*[^*]+\*\*)", m.group(2), re.M):
        live.append(f"{m.group(1)}: {item[0]}. {item[1]}")
    if "OPEN.md" not in m.group(2):
        unlinked.append(m.group(1))
check("no live open item left in a section list", not live, str(live) if live else "")
check("every decided list points at OPEN.md", not unlinked, str(unlinked) if unlinked else "")

sys.exit(1 if failures else 0)
