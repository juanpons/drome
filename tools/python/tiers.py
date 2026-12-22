# SPDX-License-Identifier: Apache-2.0
"""Triage candidates.json into tiers and themes to choose a cut for raw/."""
import json
import re
from collections import Counter
import os
from pathlib import Path

_WORK = os.environ.get("DROME_WORK")
HERE = Path(_WORK) if _WORK else Path(__file__).parent  # working dir: cache + JSON state
rows = json.loads((HERE / "candidates.json").read_text(encoding="utf-8"))

IN_RAW = {"2606.21228", "2512.04695", "2512.04388", "2503.04412", "2306.02561",
          "2406.04692", "2305.05176", "2312.04511", "2503.13657", "2505.00212"}

THEMES = [
    ("survey", re.compile(r"survey|taxonomy|review", re.I)),
    ("routing", re.compile(r"rout", re.I)),
    ("cascade", re.compile(r"cascad|defer|escalat|abstention", re.I)),
    ("ensemble/fusion", re.compile(r"ensembl|fusion|\bfus|blend|mixture[- ]of[- ]agents|\bmoa\b|aggregat|combin", re.I)),
    ("collaboration", re.compile(r"collaborat|debate|multi[- ]agent|cooperat", re.I)),
]


def theme(title):
    return next((name for name, rx in THEMES if rx.search(title)), "other")


for c in rows:
    c["theme"] = theme(c["title"])
    c["in_raw"] = c.get("arxiv") in IN_RAW
    n = len(c["channels"])
    cites = c.get("cites") or 0
    if n >= 3:
        c["tier"] = "A"
    elif "awesome" in c["channels"] or (n == 2 and cites >= 50):
        c["tier"] = "B"
    elif cites >= 100:
        c["tier"] = "C"
    else:
        c["tier"] = "D"

print("channels per candidate:", dict(sorted(Counter(len(c["channels"]) for c in rows).items())))
print("single-channel candidates by channel:",
      dict(Counter(next(iter(c["channels"])) for c in rows if len(c["channels"]) == 1)))
print()
print("tier definitions: A >=3 channels | B curated list, or 2 channels and >=50 cites | C >=100 cites | D rest")
themes = [t for t, _ in THEMES] + ["other"]
print(f"{'tier':4s} {'total':>5s} " + " ".join(f"{t:>15s}" for t in themes) + "  in raw/")
for tier in "ABCD":
    ts = [c for c in rows if c["tier"] == tier]
    print(f"{tier:4s} {len(ts):5d} " + " ".join(f"{sum(c['theme'] == t for c in ts):15d}" for t in themes)
          + f"  {sum(c['in_raw'] for c in ts)}")

for tier in "BC":
    print(f"\n--- tier {tier} ---")
    for c in sorted((c for c in rows if c["tier"] == tier), key=lambda c: -(c.get("cites") or 0)):
        print(f"  {c.get('cites') or '-':>5} {c.get('year') or '----'} {c.get('arxiv') or '':11s} "
              f"{c['theme'][:10]:10s} {'RAW ' if c['in_raw'] else ''}{c['title'][:85]}  <{','.join(sorted(c['channels']))}>")

(HERE / "candidates-tiered.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
