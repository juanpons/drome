# SPDX-License-Identifier: Apache-2.0
import re

bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"

# 1. Articles in the outlines: "is a <kind> node" -> "is <kind> node", examples carry the article.
bs = open(bs_p, encoding="utf-8").read()
assert bs.count('Given "n1" is a <kind> node') == 2
bs = bs.replace('Given "n1" is a <kind> node', 'Given "n1" is <kind> node')
bs = bs.replace("      | kind       |", "      | kind          |")
bs = re.sub(r"      \| derivation \|", "      | a derivation  |", bs)
bs = re.sub(r"      \| effect     \|", "      | an effect     |", bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)

# 2. Trace: derive FS -> BS from the tags, so the two files cannot disagree.
trace = {}
for tags in re.findall(r"^\s*(@BS-\d+(?: @FS-\d+)+)\s*$", bs, re.M):
    ids = tags.split()
    b = ids[0][1:]
    for f in ids[1:]:
        trace.setdefault(f[1:], []).append(b)

fs = open(fs_p, encoding="utf-8").read()
lines = fs.split("\n")
out, current, seen = [], None, set()
for i, line in enumerate(lines):
    m = re.match(r"^#### (FS-\d+) ", line)
    if m:
        current = m.group(1)
    out.append(line)
    # end of a Verify bullet: next line is blank and we are inside a requirement
    if current and line.strip() and i + 1 < len(lines) and lines[i + 1] == "" \
            and current not in seen and any(l.startswith("- **Verify:**") for l in out[-8:]):
        out.append("- **Scenarios:** " + ", ".join(trace.get(current, ["none — flagged"])) + ".")
        seen.add(current)
fs = "\n".join(out)
fs = fs.replace("state it for a single call, and all of them serve that sentence. None is exercised by a\nscenario yet.",
                "state it for a single call, and all of them serve that sentence. The scenarios are in\n[BEHAVIOUR-SPECS.md](BEHAVIOUR-SPECS.md), 1.1.")
open(fs_p, "w", encoding="utf-8", newline="\n").write(fs)

missing = [f"FS-{n}" for n in range(1, 25) if f"FS-{n}" not in seen]
print("requirements traced:", len(seen), "missing:", missing)
print("no scenario:", [f for f in seen if f not in trace])
