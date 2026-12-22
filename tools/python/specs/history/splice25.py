# SPDX-License-Identifier: Apache-2.0
import re
sp = r"C:\Users\Admin\AppData\Local\Temp\claude\C--Projects-drome\58b2d924-4062-4e33-839b-7354a32e6e28\scratchpad"
new = open(sp + r"\fs_25.md", encoding="utf-8").read()
new = re.sub(r"FS-L(\d+)", lambda m: f"FS-{950 + int(m.group(1))}", new)

fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
s = open(fs_p, encoding="utf-8").read()

def sub(old, newtext):
    global s
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, newtext)

# 2.5 goes after 2.4, before section 2's open list.
i = s.index("### Open in section 2")
s = s[:i] + new.rstrip("\n") + "\n\n" + s[i:]

sub('| 2.4 | Effects across two nodes | ALT-1, "Tools that act"; [Misattributed failure](/context/problems/misattributed-failure.md) | Drafted below |',
    '| 2.4 | Effects across two nodes | ALT-1, "Tools that act"; [Misattributed failure](/context/problems/misattributed-failure.md) | Drafted below |\n| 2.5 | Labels on artifacts | ALT-1, "Data labels"; [Security](/context/security.md) | Drafted below |')
sub('| 6 | **Labels and boundaries**: labels on artifacts, propagation through lineage, placement, declassification, projects | ALT-1, "Data labels" and "Projects and boundaries" | Not started, and UC3 and UC5 wait on it |',
    '| 6 | **Projects, placement and declassification**: projects and their gated exports, caches partitioned per principal, placement as an optimisation, deterministic declassification, erasing a principal\'s payloads | ALT-1, "Data labels" and "Projects and boundaries" | Not started. Labels themselves are area 2.5 |')
sub("""Cross-cutting areas — policy layers, identity and secrets, cost — are placed where they are
first needed, not specified up front. Labels are the exception: the owner decided on
2026-09-20 that they get a section of their own, after the graph.""",
"""Cross-cutting areas — policy layers, identity and secrets, cost — are placed where they are
first needed, not specified up front. Labels were to have a section of their own (decided
2026-09-20), which the owner reconsidered on 2026-09-21: they propagate and bind over the
records section 2 defines, and section 1 already referred to them, so that part is area 2.5 and
the rest is area 6.""")
sub("""None at present. Decided by the owner, 2026-09-20: **labels get their own section**, after the
graph, rather than arriving here with the first edge. Until then nothing constrains where an
artifact may travel, and UC3 and UC5 cannot be run.""",
"""None at present. Labels were deferred to a section of their own on 2026-09-20 and brought back
here as area 2.5 on 2026-09-21, once it was noticed that section 1 already referred to labels —
a catalogue entry carries them — without anything specifying what they are.""")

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
print("2.5:", mapping["FS-951"], "to", mapping["FS-965"], "| last:", list(mapping.values())[-1])
