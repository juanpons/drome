# SPDX-License-Identifier: Apache-2.0
import re
import sys
from gherkin.parser import Parser

from pathlib import Path

SPECS = Path(__file__).resolve().parents[3] / "specs"

md = open(str(SPECS / "BEHAVIOUR-SPECS.md"), encoding="utf-8").read()
blocks = re.findall(r"```gherkin\n(.*?)```", md, re.S)
bad = []
for b in blocks:
    doc = Parser().parse(b)
    feat = doc["feature"]
    scen = [c["scenario"] for c in feat["children"] if "scenario" in c]
    print(feat["name"], "-", len(scen), "scenarios")
    for s in scen:
        ex = sum(len(e["tableBody"]) for e in s.get("examples", []))
        tags = " ".join(t["name"] for t in s["tags"])
        print(" ", tags, "|", s["name"], f"({ex} examples)" if ex else "")
        # An Examples column is used by the steps, and a placeholder has a column.
        used = {p for st in s["steps"] for p in re.findall(r"<([^<>]+)>", st["text"])}
        for e in s.get("examples", []):
            cols = {c["value"] for c in e["tableHeader"]["cells"]} if e.get("tableHeader") else set()
            for c in sorted(cols - used):
                bad.append(f"{tags}: Examples column <{c}> is used by no step")
            for p in sorted(used - cols):
                bad.append(f"{tags}: placeholder <{p}> has no Examples column")
        if used and not s.get("examples"):
            bad.append(f"{tags}: placeholders {sorted(used)} with no Examples")

for m in bad:
    print("FAIL", m)
print("ok   every Examples column and placeholder match" if not bad else f"{len(bad)} failures")
sys.exit(1 if bad else 0)
