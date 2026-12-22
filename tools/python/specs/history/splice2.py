# SPDX-License-Identifier: Apache-2.0
import re
sp = r"C:\Users\Admin\AppData\Local\Temp\claude\C--Projects-drome\58b2d924-4062-4e33-839b-7354a32e6e28\scratchpad"
new = open(sp + r"\fs_section2.md", encoding="utf-8").read()
new = re.sub(r"FS-2-(\d+)", lambda m: f"FS-{900 + int(m.group(1))}", new)

fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
s = open(fs_p, encoding="utf-8").read()

def sub(old, newtext):
    global s
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, newtext)

# The section-1 heading, to match the new one.
sub("## Requirements\n\n### 1.1 A call between two commits",
    "## Requirements\n\n## Section 1 — One node\n\n### 1.1 A call between two commits")

sub("| 2 | **Two nodes and an edge**: references, the store, replacement and staleness | DAG.md; ALT-2, build stage 2 | Not started |",
    """| 2 | **Two nodes and an edge** | | |
| 2.1 | Artifacts, references and the store | DAG.md; ALT-2, inventory D | Drafted below |
| 2.2 | Edges and readiness | DAG.md; ALT-1, "Output contracts" | Drafted below |
| 2.3 | Replacement and staleness | [Execution model](/context/execution-model.md); [Blocked and attribution](/context/blocked-and-attribution.md), "Invalidation" | Drafted below |
| 2.4 | Effects across two nodes | ALT-1, "Tools that act"; [Misattributed failure](/context/problems/misattributed-failure.md) | Drafted below |""")

s = s.rstrip("\n") + "\n\n" + new.rstrip("\n") + "\n"

heads = re.findall(r"^#### (FS-\d+\w*) ", s, re.M)
seq = [h for h in heads if not re.fullmatch(r"FS-([1-9]|1\d|2[0-4])", h)]
mapping = {old: f"FS-{25 + i}" for i, old in enumerate(seq)}
rx = re.compile(r"FS-\d+\w*\b")
s = rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), s)
open(fs_p, "w", encoding="utf-8", newline="\n").write(s)
for p in (r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md", r"C:\Projects\drome\specs\SCHEMA.yaml",
          r"C:\Projects\drome\specs\ARCHITECTURE.md"):
    t = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8", newline="\n").write(rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), t))
print("section 2:", mapping["FS-901"], "to", mapping["FS-925"], "| last:", list(mapping.values())[-1])
open(sp + r"\map2.txt", "w").write("\n".join(f"{k} {v}" for k, v in mapping.items() if int(k[3:]) >= 900))
