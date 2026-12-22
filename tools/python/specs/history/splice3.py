# SPDX-License-Identifier: Apache-2.0
import re
sp = r"C:\Users\Admin\AppData\Local\Temp\claude\C--Projects-drome\58b2d924-4062-4e33-839b-7354a32e6e28\scratchpad"
new = open(sp + r"\fs_section3.md", encoding="utf-8").read()
new = re.sub(r"FS-W(\d+)", lambda m: f"FS-{970 + int(m.group(1))}", new)

fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
s = open(fs_p, encoding="utf-8").read()

def sub(old, newtext):
    global s
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, newtext)

sub("| 3 | **Width**: fan-out, the fuse, isolated attempts | INTENT, speculation and fuse; ALT-2, build stage 3 | Not started |",
    """| 3 | **Width** | | |
| 3.1 | Fan-out | INTENT, the speculation bullet; [Speculation and fuse](/context/speculation-and-fuse.md); ALT-2, inventory E | Drafted below |
| 3.2 | The fuse is a cascade | Speculation and fuse, "Fuse is a cascade, not a judge call" | Drafted below |
| 3.3 | Checks that earn trust | [Evaluating agents](/context/evaluating-agents.md); [Test-time compute](/context/test-time-compute.md) | Drafted below |
| 3.4 | Losing branches | Speculation and fuse, "Losing branches are kept, not thrown away" | Drafted below |""")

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
print("section 3:", mapping["FS-971"], "to", mapping["FS-998"])
open(sp + r"\map3.txt", "w").write("\n".join(f"{k} {v}" for k, v in mapping.items() if int(k[3:]) >= 970))
