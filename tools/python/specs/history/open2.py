# SPDX-License-Identifier: Apache-2.0
import re
fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
s = open(fs_p, encoding="utf-8").read()

def sub(old, new):
    global s
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, new)

# 1. A reference is the content digest.
sub('''#### FS-122 — A reference resolves to the bytes recorded

The reference drome gives a published output resolves to bytes whose digest equals the digest
recorded for it.

- **Verify:** publish an output of known content, then resolve its reference. Passes if the
  digest of what comes back equals the recorded digest; fails otherwise.''',
'''#### FS-122 — A reference is the digest of its bytes

The reference drome gives a published output is the digest of that output's bytes.

- **Verify:** publish an output of known content. Passes if its reference equals the digest of
  the content, computed independently by the test; fails otherwise. Decided by the owner,
  2026-09-20: immutability (FS-123) then holds by construction, identical content is stored
  once (FS-122b), and FS-138's materiality check is digest equality. Which attempt produced an
  artifact is a lineage question, not something a reference answers.

#### FS-122b — One reference for identical content

Two published outputs of identical content have the same reference, and the store holds their
bytes once.

- **Verify:** have two nodes publish identical content. Passes if the references are equal and
  the store holds one copy; fails otherwise.''')

# 3. Default staleness policy.
sub('''#### FS-138 — An identical replacement makes nothing stale''',
'''#### FS-137b — A node with no staleness policy is re-derived

A stale node whose declaration names no staleness policy is handled as `re-derive`.

- **Verify:** supersede an input of a node that declares no policy. Passes if a new attempt of
  it starts against the replacement; fails otherwise. Decided by the owner, 2026-09-20:
  correctness is the default, and a declaration opts into the cheaper policies. The expensive
  default cannot cause the dangerous case, because a node that has already acted is never
  re-derived (FS-139).

#### FS-138 — An identical replacement makes nothing stale''')

sub('''  no consumer is marked stale; fails if any is. This is the cheapest materiality check there
  is; anything beyond it is open.''',
'''  no consumer is marked stale; fails if any is. Decided by the owner, 2026-09-20: digest
  equality is the whole materiality check for now. Anything else — a comparator a node
  declares, or a comparison against the part of a schema a consumer reads — waits until checks
  carry measured rates, in area 3.''')

# 4. One node, one output per job.
sub('''#### FS-141 — A reused output is recorded as reused''',
'''#### FS-140b — A node runs once for all its consumers

drome does not start a new attempt of a node because another node needs its published output.

- **Verify:** a producer with two consumers admitted at different times. Passes if the producer
  has exactly one attempt; fails if a second starts. Decided by the owner, 2026-09-20: this is
  MapReduce's warning, where two consumers of one non-deterministic output each read a
  different recomputation and lineage cannot say which. Running a node several times on purpose
  is fan-out, which converges on a fuse (area 3).

#### FS-141 — A reused output is recorded as reused''')

# 5. Labels get their own section, later.
sub('''5. **Labels.** ALT-1 has data labels follow lineage and bind where work may run. Edges are
   where they start to move, so they may belong here rather than later.''',
'''None at present. Decided by the owner, 2026-09-20: **labels get their own section**, after the
graph, rather than arriving here with the first edge. Until then nothing constrains where an
artifact may travel, and UC3 and UC5 cannot be run.''')
sub("### Open in section 2\n\n1. **What a reference looks like.**",
    "### Open in section 2\n\nDeleted, all decided on 2026-09-20; kept here so the reasoning is not lost.\n\n1. ~~**What a reference looks like.**~~")
for n in ("2. **The materiality check.**", "3. **The default staleness policy,**",
          "4. **Reusing a stored output for a new consumer.**"):
    sub(n, n.replace("2. **", "2. ~~**").replace("3. **", "3. ~~**").replace("4. **", "4. ~~**"))

sub("| 5 | **The front door**: declarations, the sealed contract, budget, receipt | INTENT, \"The chosen direction\" | Not started |",
    """| 5 | **The front door**: declarations, the sealed contract, budget, receipt | INTENT, "The chosen direction" | Not started |
| 6 | **Labels and boundaries**: labels on artifacts, propagation through lineage, placement, declassification, projects | ALT-1, "Data labels" and "Projects and boundaries" | Not started, and UC3 and UC5 wait on it |""")
sub("""Cross-cutting areas — labels, policy layers, identity and secrets, cost — are placed where
they are first needed, not specified up front.""",
"""Cross-cutting areas — policy layers, identity and secrets, cost — are placed where they are
first needed, not specified up front. Labels are the exception: the owner decided on
2026-09-20 that they get a section of their own, after the graph.""")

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
print({k: v for k, v in mapping.items() if not k[3:].isdigit()}, "| last:", list(mapping.values())[-1])
