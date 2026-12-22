# SPDX-License-Identifier: Apache-2.0
import re
fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
s = open(fs_p, encoding="utf-8").read()

def sub(old, new):
    global s
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, new)

def block(fs_id):
    m = re.search(rf"^#### {fs_id} .*?(?=^#### |^### )", s, re.M | re.S)
    return m.group(0)

# 3. How attempts differ: after FS-165 (width).
b = block("FS-165")
sub(b, b + '''#### FS-165b — Attempts are repetitions unless models are declared

When a fanned-out node declares no attempt models, every attempt runs the node's model with the
same instructions and task.

- **Verify:** with width 3 and no attempt models, passes if all 3 attempts used the node's model
  and their first requests differ in nothing but their ids; fails otherwise. Decided by the
  owner, 2026-09-21: repetitions are the default. Varying prompts or decompositions is left
  out: M1-Parallel found diversity by instruction can cost quality, and paraphrasing did not
  decorrelate errors ([Ensembling](/context/ensembling.md)).

#### FS-165c — Declared attempt models are spread across the attempts

When a node of width *w* declares *n* attempt models, attempt *i* runs model *i* mod *n*.

- **Verify:** with width 4 and models `m1` and `m2`, passes if the attempts used `m1`, `m2`,
  `m1`, `m2` in order; fails otherwise. From Mixture-of-Agents: six different models beat six
  samples of one, but only among models of similar quality.

''')

# 2. firstPass: FS-172 gains its exception; new requirements after FS-181 (modes).
sub('''A fuse starts only once every attempt of the node it fuses has ended.''',
    '''A fuse starts only once every attempt of the node it fuses has ended, unless its mode is
`firstPass` (FS-181b).''')
b = block("FS-181")
sub(b, b + '''#### FS-181b — `firstPass` emits the first candidate to pass

A fuse whose mode is `firstPass` checks each candidate as it is published, and emits the first
one that passes all its checks.

- **Verify:** with width 3, publish candidates at 1 s, 2 s and 3 s where the first fails a check
  and the second passes. Passes if the fuse emits the second as soon as its checks pass,
  without waiting for the third; fails otherwise. Decided by the owner, 2026-09-21: wall-clock
  time is a scheduling objective (#1), and M1-Parallel measured 1.6–1.8× faster with no loss in
  tasks solved.

#### FS-181c — `firstPass` cancels the rest

Once a `firstPass` fuse emits, drome cancels the attempts of its node still running.

- **Verify:** in FS-181b's run, passes if the third attempt's unit is stopped and the attempt
  recorded cancelled once the fuse emits; fails if it runs on.

#### FS-181d — `firstPass` never rests on a self-report

drome rejects a `firstPass` fuse that declares a judge, or that declares no check with a
measured false-positive rate.

- **Verify:** submit a `firstPass` fuse with a judge, and one whose only check is unvalidated.
  Passes if both are rejected before any attempt; fails otherwise. First-to-finish alone
  trusts an attempt's own claim to be done; M1-Parallel's opening example is a copy that
  finished early with a wrong answer.

''')

# 1. Fuse failure: after FS-183 (labels), before 3.3.
b = block("FS-183")
sub(b, b + '''#### FS-183b — A fuse that fails emits nothing

When a fuse's attempt fails, for any class, no candidate becomes its output.

- **Verify:** make the judge time out, then answer unparseably, then be unavailable. Passes if,
  in each case, the fuse has no published output and its attempt's class is recorded as for any
  node (`transient`, or the class of the contract violation); fails if a candidate is emitted.
  Decided by the owner, 2026-09-21: a fuse recovers by the ordinary failure classes (1.5), and
  never fails open as Hermes's goal loop does.

#### FS-183c — A fuse's candidates outlive its failures

While a fuse has not emitted, every candidate it would read stays readable, whatever its
retention window.

- **Verify:** block a fuse past its candidates' retention window. Passes if every candidate
  still resolves, and a later attempt of the fuse reads them; fails otherwise. Retention starts
  when the fuse emits (FS-189).

''')
sub('''Every candidate a fuse did not emit stays readable for the retention window its policy
declares.''',
'''Every candidate a fuse did not emit stays readable for the retention window its policy
declares, counted from when the fuse emitted.''')

# 4. Runner-up promotion: after FS-191.
b = block("FS-191")
sub(b, b + '''#### FS-191b — A complaint promotes the runner-up

When a consumer complains about the output of a `select` fuse (FS-146) and a candidate ranked
below it is still within retention, the fuse emits the next-ranked candidate as a replacement,
and no attempt of the fanned-out node starts.

- **Verify:** 3 surviving candidates ranked A, B, C; the fuse emits A and its consumer
  complains. Passes if the fuse's replacement is B, its lineage names A as superseded and the
  complaint as the reason, and the fanned-out node has no new attempt; fails otherwise. Decided
  by the owner, 2026-09-21: the runner-up is already paid for, and the second choice is made
  knowing how the first failed.

#### FS-191c — With no runner-up left, the producer is re-derived

When FS-191b finds no candidate left within retention, or the fuse's mode is `synthesise`,
drome re-derives the fanned-out node, with the complaint as evidence (FS-148).

- **Verify:** complain about the output of a fuse whose candidates are all spent, and of a
  `synthesise` fuse. Passes if, in each case, a new set of attempts of the fanned-out node
  starts and their first requests carry the complaint; fails otherwise.

''')

sub('''1. **What happens when a fuse itself fails**''', '''1. ~~**What happens when a fuse itself fails**''')
sub('''2. **Which fuse modes exist.**''', '''2. ~~**Which fuse modes exist.**''')
sub('''3. **How the attempts differ**''', '''3. ~~**How the attempts differ**''')
sub('''4. **Promoting the runner-up.**''', '''4. ~~**Promoting the runner-up.**''')
sub('''### Open in section 3

''', '''### Open in section 3

Items 1 to 4 were decided by the owner on 2026-09-21 and are struck through; the reasoning is
kept. Items 5 to 7 are deferred until drome has measured history.

''')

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
