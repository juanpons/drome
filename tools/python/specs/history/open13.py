# SPDX-License-Identifier: Apache-2.0
import re
fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
s = open(fs_p, encoding="utf-8").read()

def sub(old, new):
    global s
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, new)

# 1. Pruning order: the earlier-round tier is derived from the graph, so it waits for area 4.
sub('''When a request would exceed its budget, drome removes, in this order: inputs marked as from an
earlier round; then tool results, oldest first; and only then summarises a range of history. No
later kind of removal happens while an earlier kind is still possible.

- **Verify:** script a history with inputs from an earlier round and several tool results,
  with markers, and a budget that forces pruning. Passes if no tool result is missing from a
  request that still carries an earlier-round input, and no summary appears in a request that
  still carries a removable tool result; fails otherwise.''',
'''When a request would exceed its budget, drome removes tool results, oldest first, and only
summarises a range of history once no removable tool result is left.

- **Verify:** script several tool results, each with its own marker, and a budget that forces
  pruning. Passes if no summary appears in a request that still carries a removable tool
  result, and if the tool results disappear oldest first; fails otherwise. Decided by the
  owner, 2026-09-20: ALT-1 prunes inputs from an earlier round before tool results (#72), and
  which inputs those are is derived from the graph — an earlier unrolled consultation of the
  same role — so that tier is specified in area 4 and prepended to this order there.''')

# 2. auto resolves to the policy's default budget.
sub('''#### FS-63 — Instructions and task are never pruned''',
'''#### FS-62b — `auto` is the policy's default budget

A node whose context budget is `auto` runs with the default context budget its policy
declares, and lineage records the number used.

- **Verify:** with a policy default of 8,000 tokens and a node declaring `auto`, passes if
  every request is at most 8,000 tokens as the gateway counts them and lineage records 8,000
  as the node's budget; fails otherwise. Decided by the owner, 2026-09-20. Learning the number
  per task class and model, as ALT-1 proposes, later changes how the default is chosen without
  changing any node.

#### FS-62c — `auto` needs a default to resolve to

drome rejects a job whose node declares `auto` under a policy that declares no default context
budget.

- **Verify:** passes if such a job is rejected before any attempt; fails otherwise.

#### FS-63 — Instructions and task are never pruned''')

# 3. remember(), within the attempt.
sub('''#### FS-73 — Nothing from policy or approval enters the context''',
'''#### FS-72b — What an attempt remembers survives pruning

What an attempt saves with drome's `remember` tool is in every later model request of that
attempt.

- **Verify:** with a budget that forces pruning, script the test model to save a marker with
  `remember` and then to make enough calls to prune. Passes if every request after the save
  contains the marker; fails if any does not. Decided by the owner, 2026-09-20, from #209: the
  warning of FS-72 gives a node something it can do.

#### FS-72c — What an attempt remembers stays in that attempt

No model request of another attempt of the node contains what an attempt saved with
`remember`.

- **Verify:** fail the attempt of FS-72b and let drome start another. Passes if no request of
  the new attempt contains the marker; fails otherwise. A new attempt starts afresh (FS-104).

#### FS-73 — Nothing from policy or approval enters the context''')

sub('''### Open in 1.3

1. **What counts as an earlier round.** FS-64 prunes "inputs from an earlier round" first, as
   ALT-1 does (#72). A round is a notion of the graph — consulting a role again is a new node
   (DAG.md) — so which inputs carry that mark is settled in area 4.
2. **`auto` budgets.** ALT-1 lets a budget be `auto`, learned per task class and model. It needs
   history, so it is not specified; a node declares a number.
3. **Working memory.** ALT-1 gives a node warned under FS-72 a way to save what matters to its
   own working memory in the store (#209). Is that a drome tool of the node, and is what it
   saves kept across attempts?''',
'''### Open in 1.3

None at present. One decision reaches forward: the earlier-round tier of FS-64's pruning order
is derived from the graph, and is specified in area 4.''')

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
