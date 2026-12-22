# SPDX-License-Identifier: Apache-2.0
import re
fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
s = open(fs_p, encoding="utf-8").read()

def sub(old, new):
    global s
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, new)

def block(fs_id):
    return re.search(rf"^#### {fs_id} .*?(?=^#### |^### )", s, re.M | re.S).group(0)

# 5. Surfaces: MCP and the CLI in v0.
sub('''The same declaration submitted through the MCP server, the CLI and the Python library produces
admitted jobs whose recorded declarations are identical.

- **Verify:** submit one manifest through each surface. Passes if the three admitted
  declarations have the same digest; fails if any differs.''',
'''The same declaration submitted through the MCP server and through the CLI produces admitted
jobs whose recorded declarations are identical.

- **Verify:** submit one manifest through each. Passes if the two admitted declarations have the
  same digest; fails if they differ. Decided by the owner, 2026-09-21: v0 has the MCP server,
  the primary surface for agents, and the CLI, which people and tests use. The Python library
  follows, and must pass this requirement when it does.''')
sub('''Every artifact drome delivers to a declarer is delivered with its receipt.

- **Verify:** fetch a discharged job's result through each surface.''',
'''Every artifact drome delivers to a declarer is delivered with its receipt.

- **Verify:** fetch a discharged job's result through the MCP server and through the CLI.''')

# 4. follow is the default mode.
b = block("FS-252")
sub(b, b + '''#### FS-252b — A policy that names no mode follows

A policy that declares no mode is handled as `follow`.

- **Verify:** passes if, under a policy declaring no mode, an attempt starting after a change
  records the new version; fails otherwise. Decided by the owner, 2026-09-21: policies protect,
  so a tightened limit or a revoked tool reaches running work. Lineage records the version of
  every attempt, so a job whose rules changed mid-run can say so.

''')

# 3. Out of budget: abandon, and return the best sample marked not accepted.
b = block("FS-260")
sub(b, b + '''#### FS-260b — A job out of budget or time is abandoned, not failed silently

When a job's budget or deadline runs out before its result passes its acceptance contract, the
job is recorded `abandoned` with the reason.

- **Verify:** exhaust a job's budget with candidates published but none passing. Passes if the
  job is recorded `abandoned`, naming the budget; fails if it is recorded discharged or failed
  without a reason.

#### FS-260c — An abandoned job returns its best sample, marked not accepted

An abandoned job delivers its best-ranked candidate, with a receipt stating that it did not
pass its contract, which checks it failed, and what was spent.

- **Verify:** in FS-260b's run, passes if the delivered artifact is the best-ranked candidate,
  and its receipt says `not accepted`, lists the failed checks and the spend; fails if the
  receipt says accepted or is absent. Decided by the owner, 2026-09-21, from ALT-3: the spend is
  not wasted, a person can judge the near-miss, and nothing unaccepted is ever mistaken for
  accepted. A job with no candidate at all delivers nothing, with the same record.

''')

# 2. Ranges, with no history, take the cheapest value.
b = block("FS-262")
sub(b, b + '''#### FS-262b — With no history, a range takes its cheapest value

Where a node's task class has no recorded history, drome resolves a range to its cheapest value
and records that rule.

- **Verify:** a node of a new task class declaring `width: auto, max: 5`. Passes if its width is 1
  and the record names the rule `no history: cheapest`; fails otherwise. Decided by the owner,
  2026-09-21, from #49: unfamiliar work gets simple rules. A declaration written with a range
  improves as history arrives, without being rewritten.

''')

# 1. Schedules, minimally: a new area at the end of section 5.
sub('''### Open in section 5''', '''### 5.8 Schedules

ALT-1, "Schedules and triggers": UC6 needs a price survey every Monday with nobody watching. A
schedule is another way of submitting, and each firing is a job of its own. Decided by the
owner, 2026-09-21, to specify here, minimally: time and manual triggers; event triggers wait.

#### FS-F40 — Each firing is a new job

Each firing of a schedule admits a new job, with its own log and with its references resolved
at that firing's admission.

- **Verify:** fire a schedule twice with a tool version published in between. Passes if there
  are two jobs with separate logs, and the second resolved the new version; fails otherwise.

#### FS-F41 — A time is never implied

drome rejects a schedule whose time trigger names no time zone.

- **Verify:** passes if `every Monday at 07:00` with no zone is rejected and the same with `UTC`
  is admitted; fails otherwise. "Every Monday" is a different moment in the US, the EU and Japan.

#### FS-F42 — Overlapping runs are handled as declared

When a firing is due while the schedule's previous job is still running, drome skips the new
one, queues it, or replaces the old one, as the schedule declares, and skips it where nothing is
declared.

- **Verify:** hold a run open across its next firing, for each of the three and for none. Passes
  if the new run is skipped, starts after the old one ends, or starts with the old one cancelled,
  respectively, and is skipped when undeclared; fails otherwise. Replacing never interrupts an
  effect in progress (FS-266).

#### FS-F43 — Missed firings are handled as declared

When firings fell due while drome was down, drome runs once for the latest of them within the
schedule's declared window, or not at all, as declared; where nothing is declared, it runs once
within 24 hours.

- **Verify:** stop drome across three firings and restart within the window, then outside it.
  Passes if exactly one run starts in the first case and none in the second; fails otherwise.

#### FS-F44 — A run that did not happen is recorded

A skipped or missed firing is recorded, with why.

- **Verify:** in FS-F42's and FS-F43's runs, passes if every firing that did not run has a record
  saying skipped or missed and why; fails if any is absent. In UC6, a Monday with no run must
  never look like a Monday with no price change.

#### FS-F45 — A schedule spends within its period

drome does not admit a firing once the schedule's spend in its current period has reached its
period cap, and records the firing as skipped for budget.

- **Verify:** a period cap reached after two runs. Passes if the third firing in the period is
  not admitted and is recorded skipped for budget; fails otherwise. A schedule spends when
  nobody is looking.

#### FS-F46 — An agent's schedule waits for a person

A schedule declared by the scheduling agent fires only after a person has approved it.

- **Verify:** passes if a schedule declared by `sa` does not fire at its first due time until
  `person-1` approves it, and fires at the next due time after; fails otherwise. Creating a
  schedule commits future spend no one will be watching.

#### FS-F47 — Suspending a schedule takes effect at once

A suspended schedule admits no further job, and a job already running is not interrupted.

- **Verify:** suspend a schedule while one run is going. Passes if no firing is admitted after the
  suspension and the running job completes; fails otherwise.

### Open in section 5''')

sub('''### Open in section 5

1. **Schedules and triggers.**''', '''### Open in section 5

All five were decided by the owner on 2026-09-21 and are struck through; the reasoning is kept.
Event triggers — a dataset's new version, a degrading metric, another job's completion — are
left for later, as are templates: a schedule declares its job inline.

1. ~~**Schedules and triggers.**''')
for item in ("2. **How far drome decides within ranges now.**", "3. **When a budget runs out.**",
             "4. **The default policy mode.**", "5. **Which surfaces ship first.**"):
    sub(item, item.replace(". **", ". ~~**", 1))

s = re.sub(r"FS-F(\d+)", lambda m: f"FS-{1100 + int(m.group(1))}", s)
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
print({k: v for k, v in mapping.items() if not k[3:].isdigit() or int(k[3:]) >= 1100}, "| last:", list(mapping.values())[-1])
