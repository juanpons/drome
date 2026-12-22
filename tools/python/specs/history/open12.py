# SPDX-License-Identifier: Apache-2.0
import re
fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
s = open(fs_p, encoding="utf-8").read()

def sub(old, new):
    global s
    assert s.count(old) == 1, old[:80]
    s = s.replace(old, new)

# 1. Target, as a declared argument.
sub('''In an effect node whose approval mode is `preApproved`, with a list of tools and a count *n*,
drome invokes an `acts` tool without waiting for approval only while the tool is on the list
and fewer than *n* pre-approved calls have been made in the attempt. Any other `acts` call
waits for approval as in FS-34.

- **Verify:** pre-approve `probe-acts` with *n* = 2 and script three calls to it, then one call
  to a second `acts` tool that is not listed. Passes if the first two calls are invoked with no
  approval question raised, and the third and fourth each raise one; fails otherwise.''',
'''In an effect node whose approval mode is `preApproved`, with a list of tools, a list of
targets and a count *n*, drome invokes an `acts` tool without waiting for approval only while
the tool is on the list, the value of the call's target argument is on the list of targets, and
fewer than *n* pre-approved calls have been made in the attempt. Any other `acts` call waits
for approval as in FS-34.

- **Verify:** pre-approve `probe-acts` for target `rig-01` with *n* = 2, and script three calls
  to it at `rig-01`, one at `rig-02`, and one to a second `acts` tool that is not listed. Passes
  if the first two are invoked with no approval question raised and each of the others raises
  one; fails otherwise. A call's **target** is the value of the argument the tool's manifest
  names as its `targetArg`; decided by the owner, 2026-09-20.

#### FS-39b — Pre-approval by target needs a target argument

drome rejects a job whose node pre-approves targets for a tool whose manifest names no
`targetArg`.

- **Verify:** pre-approve targets for a tool with no `targetArg`. Passes if the job is rejected
  before any attempt; fails otherwise.

#### FS-39c — An acting tool declares its compensation

drome rejects a `Tool` manifest of class `acts` that declares neither a compensating tool nor
`compensation: none` with a reason.

- **Verify:** register three `acts` tools: one naming a compensating tool, one with
  `compensation: none` and a reason, and one with neither. Passes if the first two are accepted
  and the third is rejected; fails otherwise. Decided by the owner, 2026-09-20, from ALT-2,
  inventory B: nothing is forgotten silently, and an act that cannot be undone is on record as
  irreversible rather than unconsidered. Running a compensation is area 2.

#### FS-39d — The compensation travels with the call

The intent record of a call to an `acts` tool names the compensation its manifest declares:
the compensating tool and version, or `none`.

- **Verify:** call each of FS-39c's two accepted tools. Passes if each intent record names the
  compensating tool with its version, and `none` respectively; fails otherwise.

#### FS-39e — A concern stops the act

When an attempt calls drome's `concern` tool naming one of its own pending calls, drome does
not invoke that call's tool.

- **Verify:** script the test model to call `probe-acts` and then `concern` on that call, under
  an approval that would otherwise allow it. Passes if `probe-acts` receives 0 invocations;
  fails otherwise. From #230: in TAMAS an agent flagged a request as malicious and carried it
  out anyway.

#### FS-39f — A concern is a question

After FS-39e, the node is blocked with a question carrying the concern's reason.

- **Verify:** passes if the node's state is `blocked` and exactly one open question for it
  carries the reason the test model gave; fails otherwise. An agent's words can stop an effect;
  by FS-34 they can never pass one.''')

# 2. No secret inside an execution unit.
sub('''### Open in 1.2

1. **What a target is.** ALT-1 lets pre-approval be limited by tool, *target* and number of
   calls. FS-39 limits tool and number only, because nothing yet says how drome knows a call's
   target — a declared argument of the tool, or the endpoint.
2. **Compensation.** ALT-1 says each gated `acts` call carries its compensation, and ALT-2 that
   every unstageable effect declares one before it runs. Is a compensation required before an
   `acts` tool may be granted to a gated effect agent?
3. **A concern stops an effect** (#230). ALT-1 has an agent's own statement that an effect looks
   harmful block the effect. That needs a structural channel for the statement, such as a
   drome tool the agent calls. Is it adopted, and in that form?
4. **Programs that must hold a credential.** ALT-1 allows it, scoped, expiring, and with egress
   limited to the credential's target. That needs an exception to FS-42.''',
'''#### FS-51b — No secret is inside an execution unit

No file or environment variable inside an execution unit holds the value of a `Secret`.

- **Verify:** in FS-47's run, have the program node search its own environment and filesystem
  for the value and its encodings, and search the unit from outside as well. Passes if neither
  finds it; fails otherwise. Decided by the owner, 2026-09-20: a program reaches the world only
  through drome's tool proxy, as an agent does, so FS-42 has no exception and no credential
  enters a unit. A program that needs an external service gets a `Tool` for it.

### Open in 1.2

None at present.''')

# Renumber FS-25 onward, in heading order, across the three files.
heads = re.findall(r"^#### (FS-\d+\w*) ", s, re.M)
seq = [h for h in heads if not re.fullmatch(r"FS-([1-9]|1\d|2[0-4])", h)]
mapping = {old: f"FS-{25 + i}" for i, old in enumerate(seq)}
rx = re.compile(r"FS-\d+\w*\b")
s = rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), s)
open(fs_p, "w", encoding="utf-8", newline="\n").write(s)
for p in (r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md", r"C:\Projects\drome\specs\SCHEMA.yaml"):
    t = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8", newline="\n").write(rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), t))
print("last:", list(mapping.values())[-1], "| renamed:", {k: v for k, v in mapping.items() if k != v and not k[3:].isdigit()})
