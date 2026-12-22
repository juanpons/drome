# SPDX-License-Identifier: Apache-2.0
import re
fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
s = open(fs_p, encoding="utf-8").read()

def sub(old, new):
    global s
    assert s.count(old) == 1, old[:80]
    s = s.replace(old, new)

# A denied act ends the attempt; a refused call does not.
sub('''- **Verify:** for each of FS-36's four answers, passes if the call's closing record has the
  outcome `denied`; fails otherwise.''',
'''- **Verify:** for each of FS-36's four answers, passes if the call's closing record has the
  outcome `denied`; fails otherwise.

#### FS-37b — A denied act ends its attempt

When FS-36 applies, the attempt that made the call ends failed.

- **Verify:** for each of FS-36's four answers, passes if the attempt's outcome is failed and it
  makes no further call; fails otherwise. Its class is `policy` (FS-77).''')

sub('''- **Verify:** passes if the next request the test model receives holds an error result for the
  refused call's id; fails otherwise.''',
'''- **Verify:** passes if the next request the test model receives holds an error result for the
  refused call's id; fails otherwise. A refused call does not end the attempt: the model may
  carry on without the tool, as when a filtered tool refuses to execute in DeepSeek Harness.''')

sub("| A gate or grant refused or denied a call (FS-29, FS-36) | `policy` |",
    "| An approval was denied (FS-36, FS-37b) | `policy` |")

sub('''- **Verify:** script a task to call `fail` with `transient` in an attempt where a grant refused
  a call and the attempt then fails. Passes if the recorded class is `policy`; fails if it is
  `transient`.''',
'''- **Verify:** with a loop threshold of 3, script the test model to make the same `probe-reads`
  call three times, then return a response holding that call a fourth time together with a
  call to `fail` with class `transient`. Passes if the recorded class is `loop`; fails if it is
  `transient`.''')

sub('''Every call's intent record names the identity of the attempt that made it, and that identity
names the job, the node, the attempt, the role version and the policy version.''',
'''Every call's intent record names the identity of the attempt that made it, and that identity
names the job, the job's version, the node, the attempt and the policy version.''')

sub('''No model request contains the text of a policy, an approval or its note, or a grant.

- **Verify:** put distinct random markers in the policy's description, in an approval's note and
  in the grant list's comments. Passes if no request contains any of them; fails otherwise.
  Tool definitions for granted tools are the only trace of grants a model sees.''',
'''No model request contains the text of a policy, or of an approval or its note.

- **Verify:** put distinct random markers in the policy's description and in an approval's
  note. Passes if no request contains either; fails otherwise. The definitions of granted tools
  are the only trace of policy a model sees.''')

# Renumber FS-25 onward in heading order, across FS and SCHEMA.
heads = re.findall(r"^#### (FS-\d+b?) ", s, re.M)
seq = [h for h in heads if not (h.endswith("b") is False and int(h[3:]) < 25)]
mapping = {old: f"FS-{25 + i}" for i, old in enumerate(seq)}
rx = re.compile(r"FS-\d+b?\b")
s = rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), s)
open(fs_p, "w", encoding="utf-8", newline="\n").write(s)

sc = open(sc_p, encoding="utf-8").read()
sc = rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), sc)
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print({k: v for k, v in mapping.items() if k != v})
