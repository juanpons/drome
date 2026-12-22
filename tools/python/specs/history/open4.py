# SPDX-License-Identifier: Apache-2.0
import re
fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
s = open(fs_p, encoding="utf-8").read()

def sub(old, new):
    global s
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, new)

# 1. A resolver differs in context or authority; a model alone is not enough.
sub('''drome does not start a resolver whose model, instructions and granted tools are all the same as
the blocked node's.

- **Verify:** declare a resolver identical to the blocked node in all three, and one differing in
  its model. Passes if the first is refused and the second runs; fails otherwise. Otherwise it is
  the same agent failing the same way at greater cost (ALT-1).''',
'''drome does not start a resolver whose inputs, instructions and granted tools are all the same as
the blocked node's, whatever its model.

- **Verify:** declare three resolvers: one differing only in its model, one in its
  instructions, one in its granted tools. Passes if the first is refused and the other two run;
  fails otherwise. Decided by the owner, 2026-09-21: a resolver differs in context or authority,
  as ALT-1 says. A stronger model on the same context is escalation, which the `capability`
  class already does, and calling it a resolver would pay again for the same failure.''')

# 2. Expiry defaults come from the policy.
sub('''#### FS-219 — At its deadline, a question's expiry action runs''',
'''#### FS-218b — A question's expiry comes from its node or its policy

drome rejects a job in which a node declares no question deadline and expiry action, under a
policy that declares no default for them.

- **Verify:** a node declaring neither, under a policy declaring none, and the same under a
  policy declaring a default. Passes if the first job is rejected before any attempt and the
  second is admitted, its questions taking the policy's default; fails otherwise. Decided by the
  owner, 2026-09-21: no default is hidden in drome, as with `auto` budgets (FS-66).

#### FS-219 — At its deadline, a question's expiry action runs''')

# 3. Three risk classes are reserved in the base policy.
sub('''#### FS-213 — The scheduling agent is not a person''',
'''#### FS-212b — Three risk classes are always reserved for a person

A question about an act whose tool's risk class is `delete`, `spend` or `send-outside` is
offered to a person alone, under every policy.

- **Verify:** for each of the three, under a policy whose reserved list is empty. Passes if each
  question's route holds only a person; fails otherwise. Decided by the owner, 2026-09-21: the
  base policy fixes the three ALT-1 names — deleting data, spending, sending to an outside
  party — and an owner's policy may reserve more but never fewer.

#### FS-213 — The scheduling agent is not a person''')

# 4. Notifications, minimally: after FS-217 (labels on questions).
sub('''### 4.3 Expiry''',
'''#### FS-217b — A question for a person is notified

When a question is offered to a person, drome calls the notification channel its policy
declares.

- **Verify:** a policy declaring a test channel tool, and a question offered to a person.
  Passes if the channel tool receives exactly one call for that question; fails at none or at
  two. The call is an act like any other, so it is made at most once (1.1). Decided by the
  owner, 2026-09-21: without it, a job that blocks with nobody watching — UC6's Monday run —
  would wait unseen.

#### FS-217c — A notification carries no more than its labels allow

Where a question's labels forbid its policy's notification channel, the notification holds
only that a question is waiting and where to answer it.

- **Verify:** a question private to `p-4711` whose content holds a marker, under a policy
  allowing private content on no channel. Passes if the channel receives a notification naming
  the question's place in drome and not the marker; fails if the marker is sent.

### 4.3 Expiry''')

# 5. Supervision, and the open list.
sub('''### Open in section 4

1. **What makes a resolver different.**''',
'''### Open in section 4

All five were decided by the owner on 2026-09-21 and are struck through; the reasoning is
kept. Supervision (5) was decided against: a created node already has loop detection, stall
detection, budgets and bounded retries of its own (1.5), and an owner restarting it too would be
a second recovery path over the same failure.

1. ~~**What makes a resolver different.**''')
for item in ("2. **The default expiry action**", "3. **The risk classes policy reserves for a person.**",
             "4. **Notifications.**", "5. **Supervision.**"):
    sub(item, item.replace(". **", ". ~~**", 1))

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
