# SPDX-License-Identifier: Apache-2.0
import re
fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
s = open(fs_p, encoding="utf-8").read()

def sub(old, new):
    global s
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, new)

# 1. The loop detector counts consecutive identical calls.
sub('''When an attempt is about to make a call identical in tool and arguments to calls it has already
made as many times as the policy's loop threshold, drome does not make it.

- **Verify:** with a threshold of 3, script the test model to make the same `probe-reads` call
  repeatedly. Passes if `probe-reads` receives exactly 3 invocations; fails otherwise. From
  #100.''',
'''When an attempt is about to make a call identical in tool and arguments to the calls it has
just made, as many times in a row as the policy's loop threshold, drome does not make it.

- **Verify:** with a threshold of 3, script the test model to make the same `probe-reads` call
  repeatedly. Passes if `probe-reads` receives exactly 3 invocations; fails otherwise. Decided
  by the owner, 2026-09-20: consecutive calls only, so a node that legitimately polls one tool
  between other work is not stopped. A loop that alternates between two calls is left to the
  budget cap (FS-104). From #100.''')

# 2. Checkpoints: declared artifacts, program nodes only.
sub('''#### FS-109 — Whether the new attempt sees the failure is declared''',
'''#### FS-108b — A program's checkpoint carries into the next attempt

When a program node declares a checkpoint, a new attempt of that node starts with the
checkpoint its previous attempt last wrote.

- **Verify:** a program node writes a counter to its declared checkpoint and then fails.
  Passes if the next attempt reads the counter the failed attempt wrote; fails if it reads
  nothing or an older value. Decided by the owner, 2026-09-20: this is what INTENT means by
  re-deriving "from a checkpoint", and it is what UC1, UC2 and UC5's training and fitting runs
  need. The attempt is still new: drome resumes nothing, and the checkpoint is an input like
  any other.

#### FS-108c — A checkpoint travels through the store, not the unit

Except for its declared checkpoint, a new attempt's execution unit holds nothing its previous
attempt wrote.

- **Verify:** the failed attempt writes its checkpoint and also a file at another path. Passes
  if the next attempt finds the checkpoint and not the other file; fails otherwise. FS-45
  holds: the checkpoint reaches the new unit because drome puts it in the store and reads it
  back, never because the units share anything.

#### FS-108d — Only a program may declare a checkpoint

drome rejects a job in which an agent node declares a checkpoint.

- **Verify:** passes if such a job is rejected before any attempt; fails otherwise. An agent's
  new attempt starts afresh (FS-108).

#### FS-109 — Whether the new attempt sees the failure is declared''')

# 3. Repeated blocks reach a person after the policy's limit.
sub('''#### FS-110 — A declaration may only tighten the policy''',
'''#### FS-109b — A node that keeps blocking reaches a person

When a node has blocked as many times as the policy's block limit, that block's question is
addressed to a person, whatever it would otherwise have been addressed to.

- **Verify:** with a block limit of 3, make a node block, be answered, and block again the same
  way. Passes if the first two questions are addressed as their own requirements say and the
  third is addressed to a person; fails otherwise. Decided by the owner, 2026-09-20. That a
  resolver must differ from the task it resolves in context or authority is area 4.

#### FS-110 — A declaration may only tighten the policy''')

sub('''### Open in 1.5

1. **From a checkpoint.** INTENT says a failed task is re-derived "from a checkpoint", and #15
   allows starting from a checkpoint before the failed attempt's early steps. FS-108 starts
   afresh, the one reading that needs no definition of a checkpoint. What a checkpoint is, and
   who declares it, is open.
2. **Backoff and the loop threshold.** FS-95 doubles from a declared base, and FS-106 counts
   identical calls anywhere in the attempt, not only consecutive ones. Both are choices made
   here, for review.
3. **Repeated blocks.** ALT-1 sends a task that blocks repeatedly to a person, with a resolver
   different from the task it resolves. It needs the answering order of area 4.
4. **The failure profile.** Every class record feeds a profile per task class and model (#99).
   It is measurement, specified with cost and reports.''',
'''### Open in 1.5

None at present. Two decisions reach forward: a resolver must differ from the task it resolves
in context or authority, which is area 4; and the failure profile per task class and model
(#99) is an aggregate over many jobs, specified with cost and reports. The raw material for it
is already required here, since every failed attempt records its class, source and evidence.''')

heads = re.findall(r"^#### (FS-\d+\w*) ", s, re.M)
seq = [h for h in heads if not re.fullmatch(r"FS-([1-9]|1\d|2[0-4])", h)]
mapping = {old: f"FS-{25 + i}" for i, old in enumerate(seq)}
rx = re.compile(r"FS-\d+\w*\b")
s = rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), s)
open(fs_p, "w", encoding="utf-8", newline="\n").write(s)
for p in (r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md", r"C:\Projects\drome\specs\SCHEMA.yaml"):
    t = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8", newline="\n").write(rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), t))
print("last:", list(mapping.values())[-1], "|", {k: v for k, v in mapping.items() if not k[3:].isdigit()})
