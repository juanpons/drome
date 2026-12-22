# SPDX-License-Identifier: Apache-2.0
"""Regenerate the coverage table and the FS -> BS traces from the tags. Idempotent."""
import re
from pathlib import Path

SPECS = Path(__file__).resolve().parents[3] / "specs"

bs_p = str(SPECS / "BEHAVIOUR-SPECS.md")
fs_p = str(SPECS / "FUNCTIONAL-SPECS.md")
bs = open(bs_p, encoding="utf-8").read()
fs = open(fs_p, encoding="utf-8").read()
last = max(int(n) for n in re.findall(r"^#### FS-(\d+) ", fs, re.M))

rows = [(int(b), [f"FS-{x}" for x in re.findall(r"@FS-(\d+)", t)])
        for b, t in re.findall(r"^\s*@BS-(\d+)((?: @FS-\d+)+)\s*$", bs, re.M)]
# A withdrawn requirement keeps its number (OQ-79, choice L); its scenarios are listed, with their
# numbers, under "Withdrawn scenarios", as "- `@BS-n` (FS-a, FS-b) title".
withdrawn = set(re.findall(r"^#### (FS-\d+) .*\(withdrawn\)$", fs, re.M))
gone = {}
for b, ids in re.findall(r"^- `@BS-(\d+)` \(([^)]*)\)", bs, re.M):
    for f in re.findall(r"FS-\d+", ids):
        gone.setdefault(f, []).append(f"BS-{b}")
covered = {f for _, fs_ids in rows for f in fs_ids}
missing = [f"FS-{n}" for n in range(1, last + 1) if f"FS-{n}" not in covered | withdrawn]
table = "\n".join(f"| BS-{b} | {', '.join(ids)} |" for b, ids in rows)
start, end = bs.index("## Coverage"), bs.index("## Steps in use")
bs = bs[:start] + f"""## Coverage

Generated from the tags. Every requirement from FS-1 to FS-{last} is exercised by at least one
scenario, but the {len(withdrawn)} withdrawn{': none is missing' if not missing else '; missing: ' + ', '.join(missing)}.

| Scenario | Requirements |
|---|---|
{table}

""" + bs[end:]
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)

trace = {}
for b, ids in rows:
    for f in ids:
        trace.setdefault(f, []).append(f"BS-{b}")
fs = re.sub(r"^- \*\*Scenarios:\*\* .*\n", "", fs, flags=re.M)
lines, out, cur, done, seen_verify = fs.split("\n"), [], None, set(), False
for i, l in enumerate(lines):
    m = re.match(r"^#### (FS-\d+) ", l)
    if m:
        cur, seen_verify = m.group(1), False
    if l.startswith("- **Verify:**"):
        seen_verify = True
    out.append(l)
    # The trace goes after this requirement's own Verify bullet, at its end.
    if (cur and cur not in done and seen_verify and l.strip() and i + 1 < len(lines)
            and lines[i + 1] == ""):
        if cur in withdrawn:
            out.append("- **Scenarios:** withdrawn" + (", with " + ", ".join(gone[cur]) if cur in gone else "") + ".")
        else:
            out.append("- **Scenarios:** " + ", ".join(trace.get(cur, ["none — flagged"])) + ".")
        done.add(cur)
open(fs_p, "w", encoding="utf-8", newline="\n").write("\n".join(out))
print("requirements:", last, "withdrawn:", len(withdrawn), "scenarios:", len(rows), "missing:", missing)
