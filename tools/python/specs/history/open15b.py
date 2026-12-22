# SPDX-License-Identifier: Apache-2.0
import re
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
bs = open(bs_p, encoding="utf-8").read()

def sub(text, old, new):
    assert text.count(old) == 1, old[:90]
    return text.replace(old, new)

anchor = re.search(r"  @BS-(\d+) @FS-106 @FS-107\n  Scenario: An identical call past the threshold is stopped.*?\n\n", bs, re.S)
block = anchor.group(0)
bs = sub(bs, block, block + '''  @BS-61b @FS-106
  Scenario: Alternating calls are not a loop
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And the policy of "j1" sets a loop threshold of 3
    And "tm" responds with the call to "probe-reads" with arguments {"q": 1} and the call with arguments {"q": 2} in turn, 8 times
    When "n1" runs
    Then "probe-reads" has received 8 invocations
    And attempt "a1" has no failure class "loop"

  @BS-61c @FS-109 @FS-110 @FS-111
  Scenario Outline: A program's checkpoint carries over, and nothing else does
    Given "n1" is a program node declaring the checkpoint "state.json"
    And the command of "n1" writes the counter <counter> to "state.json" and a file at "scratch.txt", and then fails
    When drome starts the next attempt of "n1"
    Then that attempt reads the counter <counter> from "state.json"
    And that attempt finds no file at "scratch.txt"

    Examples:
      | counter |
      | 7       |

  @BS-61d @FS-111
  Scenario: An agent may not declare a checkpoint
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm", declaring the checkpoint "state.json"
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-61e @FS-113
  Scenario: A node that keeps blocking reaches a person
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And the policy of "j1" sets a block limit of 3
    And "tm" calls drome's "fail" tool with class "underspecified" on every attempt
    And each question is answered, after which "n1" blocks the same way again
    When "n1" has blocked 3 times
    Then the first 2 questions were addressed as their own requirements say
    And the third question is addressed to a person

''')

order, seen, seq = re.findall(r"@(BS-\d+\w*)\b", bs), set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq.append(b)
mapping = {old: f"BS-{i + 1}" for i, old in enumerate(seq)}
bs = re.sub(r"BS-\d+\w*\b", lambda m: mapping.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)

sc = open(sc_p, encoding="utf-8").read()
sc = sub(sc, '''      loopThreshold:
        description: How many identical calls an attempt may make before the next is stopped (FS-106).''',
'''      blockLimit:
        description: >-
          How many times a node may block before its question is addressed to a person
          (FS-113).
        type: integer
        minimum: 1
      loopThreshold:
        description: >-
          How many identical calls in a row an attempt may make before the next is stopped
          (FS-106).''')
sc = sub(sc, '''      inputs:''',
'''      checkpoint:
        description: >-
          A path inside the execution unit that a program node's attempt writes and the next
          attempt of that node starts with (FS-109 to FS-111). Programs only.
        type: string
        minLength: 1
      inputs:''')
sc = sub(sc, '''      - if: { properties: { executes: { const: agent } } }
        then:
          required: [instructions, task, model]
          not: { required: [program] }''',
'''      - if: { properties: { executes: { const: agent } } }
        then:
          required: [instructions, task, model]
          not: { anyOf: [{ required: [program] }, { required: [checkpoint] }] }''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("ok")
