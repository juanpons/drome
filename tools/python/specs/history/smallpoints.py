# SPDX-License-Identifier: Apache-2.0
import re
fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
ar_p = r"C:\Projects\drome\specs\ARCHITECTURE.md"

s = open(fs_p, encoding="utf-8").read()

def sub(text, old, new):
    assert text.count(old) == 1, old[:90]
    return text.replace(old, new)

s = sub(s, "#### FS-47 — The network is closed except to drome",
'''#### FS-46b — A program node runs the image it declares

A program node's attempt runs in the image its declaration names.

- **Verify:** declare two program nodes with different images, each command reporting a marker
  file that only its own image holds. Passes if each attempt reports its own image's marker;
  fails otherwise. Decided by the owner, 2026-09-20: a training run or a simulator brings its
  own image.

#### FS-46c — An agent's unit holds only the loop

The execution unit of an agent node's attempt holds no executable file other than drome's
agent loop.

- **Verify:** from inside an agent attempt's unit, list every executable file on the
  filesystem. Passes if the loop is the only one; fails if there is another — a shell, an
  interpreter, a package manager. Decided by the owner, 2026-09-20: what a model can reach for
  is exactly its granted tools, none of which it can use without passing a class (FS-29).

#### FS-47 — The network is closed except to drome''')

heads = re.findall(r"^#### (FS-\d+\w*) ", s, re.M)
seq = [h for h in heads if not re.fullmatch(r"FS-([1-9]|1\d|2[0-4])", h)]
mapping = {old: f"FS-{25 + i}" for i, old in enumerate(seq)}
rx = re.compile(r"FS-\d+\w*\b")
s = rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), s)
open(fs_p, "w", encoding="utf-8", newline="\n").write(s)

for p in (bs_p, sc_p, ar_p):
    t = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8", newline="\n").write(rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), t))

img_fs, only_fs = mapping["FS-46b"], mapping["FS-46c"]

bs = open(bs_p, encoding="utf-8").read()
anchor = re.search(r"  @BS-(\d+) @FS-\d+\n  Scenario Outline: An execution unit ends with its attempt.*?\n\n", bs, re.S).group(0)
bs = sub(bs, anchor, anchor + f'''  @BS-26b @{img_fs}
  Scenario: A program node runs the image it declares
    Given "j1" also has the node "n2"
    And "n1" and "n2" are program nodes declaring different images, each holding its own marker file
    When "n1" and "n2" each run to completion
    Then each attempt reported the marker of its own node's image

  @BS-26c @{only_fs}
  Scenario: An agent's unit holds only the loop
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    When the execution unit of the attempt of "n1" is listed from inside
    Then the only executable file in it is drome's agent loop

''')
order, seen, seq2 = re.findall(r"@(BS-\d+\w*)\b", bs), set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq2.append(b)
bmap = {old: f"BS-{i + 1}" for i, old in enumerate(seq2)}
bs = re.sub(r"BS-\d+\w*\b", lambda m: bmap.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)

sc = open(sc_p, encoding="utf-8").read()
sc = sub(sc, '''      program:
        description: What a program node runs, inside its execution unit.
        type: object
        additionalProperties: false
        required: [command]
        properties:
          command:''',
f'''      program:
        description: What a program node runs, inside its execution unit.
        type: object
        additionalProperties: false
        required: [image, command]
        properties:
          image:
            description: >-
              The image the unit runs ({img_fs}). An agent node has no image: its unit runs
              drome's agent loop and nothing else ({only_fs}).
            type: string
            minLength: 1
          command:''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("new:", img_fs, only_fs)
