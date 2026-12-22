# SPDX-License-Identifier: Apache-2.0
p = r"C:\Users\Admin\AppData\Local\Temp\claude\C--Projects-drome\58b2d924-4062-4e33-839b-7354a32e6e28\scratchpad\fs_1_2_to_1_5.md"
s = open(p, encoding="utf-8").read()

def sub(old, new):
    global s
    assert s.count(old) == 1, old[:60]
    s = s.replace(old, new)

sub('''#### FS-30 — A refused call is recorded, and the model is told

When drome refuses a call under FS-29, it closes the call with the outcome `refused`, and the
node's next model request carries an error result for that call.

- **Verify:** after FS-29's call, passes if the job log holds a closing record for the call
  with outcome `refused`, and the next request the test model receives holds an error result
  for the call's id; fails otherwise.''',
'''#### FS-30 — A refused call is closed as `refused`

When drome refuses a call under FS-29, it appends a record closing the call with the outcome
`refused`.

- **Verify:** after FS-29's call, passes if the job log holds one closing record for the call
  with outcome `refused`; fails otherwise.

#### FS-30b — The model is told of a refusal

After drome refuses a call under FS-29, the node's next model request carries an error result
for that call.

- **Verify:** passes if the next request the test model receives holds an error result for the
  refused call's id; fails otherwise.''')

sub('''#### FS-31 — Propose, then act

When an agent node declares a tool under `proposes`, a call to that tool in a model response
is recorded as a proposed action, with the tool and a digest of the arguments, and the tool is
not invoked.

- **Verify:** declare `probe-acts` under `proposes` and script the test model to call it.
  Passes if `probe-acts` receives 0 invocations and the job log holds one proposed-action
  record with the tool and the digest of the scripted arguments; fails otherwise. By FS-27 the
  node stays a derivation, since a proposed tool is not granted. Carrying the action out is a
  second node, which is area 2.''',
'''#### FS-31 — Propose, then act: the tool is not invoked

When an agent node declares a tool under `proposes`, drome does not invoke that tool for a call
to it in a model response.

- **Verify:** declare `probe-acts` under `proposes` and script the test model to call it.
  Passes if `probe-acts` receives 0 invocations; fails otherwise. By FS-27 the node stays a
  derivation, since a proposed tool is not granted.

#### FS-31b — Propose, then act: the proposal is recorded

When an agent node calls a tool it declares under `proposes`, the job log holds a
proposed-action record with the tool and a digest of the call's arguments.

- **Verify:** in FS-31's run, passes if the job log holds one proposed-action record with
  `probe-acts` and the digest of the scripted arguments; fails otherwise. Carrying the action
  out is a second node, which is area 2.''')

sub('''#### FS-34 — Anything but an explicit allow denies

If the answer to an approval is anything other than an explicit allow — a deny, an error, a
malformed answer, or no answerer configured — drome does not invoke the tool, and closes the
call with the outcome `denied`.

- **Verify:** for each of those four answers, passes if the tool receives 0 invocations and
  the call's closing record has the outcome `denied`; fails otherwise. From #187, which ALT-1
  lists under "Trust".''',
'''#### FS-34 — Anything but an explicit allow denies

If the answer to an approval is anything other than an explicit allow — a deny, an error, a
malformed answer, or no answerer configured — drome does not invoke the tool.

- **Verify:** for each of those four answers, passes if the tool receives 0 invocations; fails
  otherwise. From #187, which ALT-1 lists under "Trust".

#### FS-34b — A denied call is closed as `denied`

When FS-34 applies, drome appends a record closing the call with the outcome `denied`.

- **Verify:** for each of FS-34's four answers, passes if the call's closing record has the
  outcome `denied`; fails otherwise.''')

sub('''#### FS-79 — `transient`: bounded

A node gets at most as many `transient` retries as its declaration allows; after the last,
the node is blocked with a question for a person.

- **Verify:** allow 2 retries and make every attempt fail `transient`. Passes if exactly 3
  attempts exist and the node is then blocked with one question addressed to a person; fails
  otherwise.''',
'''#### FS-79 — `transient`: bounded

A node gets at most as many `transient` retries as its declaration allows.

- **Verify:** allow 2 retries and make every attempt fail `transient`. Passes if exactly 3
  attempts exist; fails otherwise.

#### FS-79b — `transient`: a person after the last retry

When a node's last allowed `transient` retry fails `transient`, the node is blocked with a
question for a person.

- **Verify:** in FS-79's run, passes if the node is blocked with one question addressed to a
  person; fails otherwise.''')

sub('''#### FS-82 — `capability`: when no model is left, a person

After a `capability` failure with no model left under FS-81, or after the declared maximum
number of escalations, the node is blocked with a question for a person.

- **Verify:** make every model in the pool fail `capability`. Passes if no further attempt
  starts and the node is blocked with one question addressed to a person; fails otherwise. In
  UC3, escalation from a local model thus ends at a person, never at a model policy forbids.''',
'''#### FS-82 — `capability`: no attempt beyond the pool or the cap

After a `capability` failure with no model left under FS-81, or after the declared maximum
number of escalations, drome starts no new attempt of the node.

- **Verify:** make every model in the pool fail `capability`, and separately cap escalations at
  1 with a pool of three. Passes if the attempts stop at the pool's size and at 2 respectively;
  fails if any further attempt starts.

#### FS-82b — `capability`: then a person

When FS-82 stops escalation, the node is blocked with a question for a person.

- **Verify:** in FS-82's runs, passes if the node is blocked with one question addressed to a
  person; fails otherwise. In UC3, escalation from a local model thus ends at a person, never at
  a model policy forbids.''')

sub('''#### FS-83 — `policy`: never retried

After a `policy` failure, drome starts no new attempt of the node, and the node's outcome is
failed.

- **Verify:** passes if, after FS-74's `policy` case, the node has no further attempt and its
  outcome is failed; fails otherwise.''',
'''#### FS-83 — `policy`: never retried

After a `policy` failure, drome starts no new attempt of the node.

- **Verify:** passes if, after FS-74's `policy` case, the node has no further attempt; fails
  otherwise.

#### FS-83b — `policy`: the node fails

After a `policy` failure, the node's recorded outcome is failed.

- **Verify:** passes if, after FS-74's `policy` case, the node's outcome is failed; fails if it
  is blocked, `unknown` or success.''')

sub('''#### FS-85 — `upstream`: blocked, naming the producer

When an attempt calls drome's `complain` tool on one of its inputs, the attempt ends with class
`upstream`, and the node is blocked with a question that names the input and its producer.

- **Verify:** give the node an input recorded as produced by node `p1`, and script the test
  model to complain about it. Passes if the class is `upstream` and the question names the
  input and `p1`; fails otherwise. Re-deriving the producer is area 2.''',
'''#### FS-85 — `upstream`: a complaint ends the attempt

When an attempt calls drome's `complain` tool on one of its inputs, the attempt ends with class
`upstream`.

- **Verify:** give the node an input recorded as produced by node `p1`, and script the test
  model to complain about it. Passes if the attempt's class is `upstream`; fails otherwise.

#### FS-85b — `upstream`: the question names the producer

After an `upstream` failure, the node is blocked with a question that names the input
complained about and its producer.

- **Verify:** in FS-85's run, passes if the node is blocked with a question naming the input and
  `p1`; fails otherwise. Re-deriving the producer is area 2.''')

sub('''#### FS-88 — `loop`: an identical call repeated is stopped

When an attempt is about to make a call identical in tool and arguments to calls it has already
made as many times as the policy's loop threshold, drome does not make it, the attempt ends
with class `loop`, and the node is blocked.

- **Verify:** with a threshold of 3, script the test model to make the same `probe-reads` call
  repeatedly. Passes if `probe-reads` receives exactly 3 invocations, the class is `loop` and
  the node is blocked; fails otherwise. From #100.''',
'''#### FS-88 — `loop`: an identical call past the threshold is not made

When an attempt is about to make a call identical in tool and arguments to calls it has already
made as many times as the policy's loop threshold, drome does not make it.

- **Verify:** with a threshold of 3, script the test model to make the same `probe-reads` call
  repeatedly. Passes if `probe-reads` receives exactly 3 invocations; fails otherwise. From
  #100.

#### FS-88b — `loop`: the attempt ends, and the node blocks

When FS-88 stops a call, the attempt ends with class `loop` and the node is blocked.

- **Verify:** in FS-88's run, passes if the attempt's class is `loop` and the node's state is
  `blocked`; fails otherwise.''')

sub('''#### FS-92 — A stalled derivation is replaced

If the execution unit of a derivation attempt stops while drome is running, the attempt is
recorded `stalled` no later than the policy's lease after the unit stopped, and a new attempt
starts whose lineage names it as replaced.

- **Verify:** with a lease of 10 s, kill the unit of a running derivation attempt. Passes if,
  within 10 s, the attempt is `stalled` and exactly one new attempt names it as replaced;
  fails otherwise. A stall is not a failure class: `interrupted` (1.1) is drome stopping,
  `stalled` is the unit stopping.''',
'''#### FS-92 — A dead unit is found within the lease

If an attempt's execution unit stops while drome is running, the attempt is recorded `stalled`
no later than the policy's lease after the unit stopped.

- **Verify:** with a lease of 10 s, kill the unit of a running derivation attempt. Passes if the
  attempt is `stalled` within 10 s; fails otherwise. A stall is not a failure class:
  `interrupted` (1.1) is drome stopping, `stalled` is the unit stopping.

#### FS-92b — A stalled derivation is replaced

When a derivation attempt is recorded `stalled`, drome starts one new attempt of the node whose
lineage names the stalled attempt as the one it replaces.

- **Verify:** in FS-92's run, passes if exactly one new attempt names the stalled one as
  replaced; fails otherwise.''')

# FS-86 and FS-87 are already split; FS-92b's rule and FS-93 differ by node kind.
s = s.replace("If the execution unit of an effect attempt stops while drome is running, drome starts no new\nattempt of the node.",
              "When an effect attempt is recorded `stalled`, drome starts no new attempt of the node.")
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
