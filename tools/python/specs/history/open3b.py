# SPDX-License-Identifier: Apache-2.0
import re
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
bs = open(bs_p, encoding="utf-8").read()

def sub(text, old, new):
    assert text.count(old) == 1, old[:90]
    return text.replace(old, new)

def after_scenario(text, title, addition):
    m = re.search(rf"  @BS-\d+[^\n]*\n  Scenario(?: Outline)?: {re.escape(title)}.*?\n\n(?=  @|```)", text, re.S)
    assert m, title
    return text[:m.end()] + addition + text[m.end():]

bs = after_scenario(bs, "Width is what the node declares, and the attempts run together", '''  @BS-3-1b @FS-166 @FS-167
  Scenario Outline: Attempts repeat the node's model unless models are declared
    Given "w1" declares a width of 4 and <models>
    When "j1" runs to completion
    Then the attempts of "w1" used the models <used>, in order

    Examples:
      | models                          | used                       |
      | no attempt models, the model "tm" | "tm", "tm", "tm", "tm"   |
      | the attempt models "m1" and "m2"  | "m1", "m2", "m1", "m2"   |

''')

bs = after_scenario(bs, "What the fuse emits is what it declared", '''  @BS-3-15b @FS-184 @FS-185
  Scenario: firstPass emits the first candidate to pass, and cancels the rest
    Given "f1" declares the mode "firstPass", with "chk-schema" and no judge
    And the candidates of "w1" are published at 1, 2 and 3 seconds
    And "chk-schema" rejects the first and passes the second
    When "f1" runs
    Then the output of "f1" is the second candidate, emitted before the third is published
    And the third attempt of "w1" is recorded cancelled, with its unit stopped

  @BS-3-15c @FS-186
  Scenario Outline: firstPass never rests on a self-report
    Given "f1" declares the mode "firstPass" <with>
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

    Examples:
      | with                                            |
      | with "chk-schema" and the judge "tj"            |
      | with only the unvalidated check "chk-bare"      |

''')

bs = after_scenario(bs, "The fuse inherits the labels of every candidate", '''  @BS-3-17b @FS-189 @FS-190
  Scenario Outline: A fuse that fails emits nothing, and keeps its candidates
    Given "chk-schema" passes every candidate
    And "tj" <fails>
    And the policy of "j1" keeps losing candidates for 60 seconds
    When "f1" runs and 120 seconds pass on the test clock
    Then no output of "f1" can be read from the store
    And the failure class of the attempt of "f1" is "<class>"
    And every candidate of "w1" still resolves

    Examples:
      | fails                   | class     |
      | times out               | transient |
      | is unavailable          | transient |

''')

bs = after_scenario(bs, "Lineage says which candidates lost, and why", '''  @BS-3-24b @FS-199
  Scenario: A complaint promotes the runner-up
    Given "tj" ranks the 3 candidates A, B and C
    And "f1" has emitted A
    And "j1" also has the node "n1", which reads the output of "f1"
    When "n1" complains about its input
    Then the replacement "f1" emits is B
    And its lineage names A as superseded and the complaint as the reason
    And "w1" has no attempt besides its first 3

  @BS-3-24c @FS-200
  Scenario Outline: With no runner-up left, the producer is re-derived
    Given <state>
    And "j1" also has the node "n1", which reads the output of "f1"
    When "n1" complains about its input with a reason holding marker "M-WHY"
    Then a new set of attempts of "w1" starts
    And the first request of each new attempt contains "M-WHY"

    Examples:
      | state                                                |
      | every candidate of "f1" has been emitted or dropped  |
      | "f1" declares the mode "synthesise"                  |

''')

order, seen, seq = re.findall(r"@(BS-[\d]+[\w-]*)\b", bs), set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq.append(b)
mapping = {old: f"BS-{i + 1}" for i, old in enumerate(seq)}
bs = re.sub(r"BS-\d+[\w-]*\b", lambda m: mapping.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)

sc = open(sc_p, encoding="utf-8").read()
sc = sub(sc, '''              select emits one candidate unchanged; synthesise emits a new artifact drawn from
              them (FS-183).
            enum: [select, synthesise]''',
'''              select emits one candidate unchanged; synthesise emits a new artifact drawn from
              them (FS-183); firstPass emits the first candidate to pass its checks and cancels
              the rest (FS-184, FS-185), and needs a validated check and no judge (FS-186).
            enum: [select, synthesise, firstPass]''')
sc = sub(sc, '''      fuse:
        description: >-''',
'''      attemptModels:
        description: >-
          For a fanned-out node: the models its attempts are spread across, attempt i running
          model i mod n (FS-167). Omitted, every attempt runs the node's model (FS-166).
        type: array
        minItems: 1
        items: { $ref: "#/$defs/ref" }
      fuse:
        description: >-''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("ok")
