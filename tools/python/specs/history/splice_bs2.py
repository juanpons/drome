# SPDX-License-Identifier: Apache-2.0
import re
sp = r"C:\Users\Admin\AppData\Local\Temp\claude\C--Projects-drome\58b2d924-4062-4e33-839b-7354a32e6e28\scratchpad"
new = open(sp + r"\bs_section2.md", encoding="utf-8").read()
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
bs = open(bs_p, encoding="utf-8").read()

# Section 1's scenarios get a heading to match section 2's, and section 2 goes before the
# generated coverage and steps.
old = "## Scenarios\n\n### 1.1 A call between two commits"
assert bs.count(old) == 1
bs = bs.replace(old, "## Scenarios\n\n## Section 1 — One node\n\n### 1.1 A call between two commits")

i = bs.index("## Coverage of section 1")
bs = bs[:i] + new.rstrip("\n") + "\n\n" + bs[i:]
bs = bs.replace("## Coverage of section 1", "## Coverage")

order, seen, seq = re.findall(r"@(BS-[\d-]+)\b", bs), set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq.append(b)
mapping = {old_: f"BS-{i + 1}" for i, old_ in enumerate(seq)}
bs = re.sub(r"BS-[\d-]+\b", lambda m: mapping.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)
print("section 2 scenarios:", mapping["BS-2-1"], "to", mapping["BS-2-21"])
