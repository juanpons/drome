# SPDX-License-Identifier: Apache-2.0
import re
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
bs = open(bs_p, encoding="utf-8").read()

section = '''## Section 3 — Width

Exercises FS-165 to FS-192. `w1` is the fanned-out node, `f1` the fuse that reads it, `tj` a
test model standing in for the judge, and `chk-builds` and `chk-schema` are checks whose
verdicts each scenario sets.

### 3.1 Fan-out

```gherkin
@area-3.1
Feature: Fan-out
  Duplicate attempts are samples, not a race, so they run isolated and converge on a fuse.

  Background:
    Given a job "j1" with the node "w1" and its fuse "f1"
    And the test models "tm" and "tj" are registered
    And the policy of "j1" allows a width of at most 4

  @BS-3-1 @FS-165 @FS-166
  Scenario: Width is what the node declares, and the attempts run together
    Given "w1" declares a width of 4
    And each attempt of "w1" ends only when the test releases it
    When "j1" runs
    Then "w1" has exactly 4 attempts, each in its own execution unit
    And all 4 attempts of "w1" are running at the same time

  @BS-3-2 @FS-167
  Scenario: Attempts see nothing of each other
    Given "w1" declares a width of 3
    And the working history of each attempt of "w1" holds its own marker
    When "j1" runs to completion
    Then no request "tm" received for an attempt contains the marker of another attempt

  @BS-3-3 @FS-168
  Scenario Outline: An effect is never fanned out
    Given "w1" is <kind> and declares a width of 3
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

    Examples:
      | kind                                     |
      | an effect node with the tool "probe-acts" |
      | a declassify node                         |

  @BS-3-4 @FS-169
  Scenario: Width above the policy's maximum is rejected
    Given "w1" declares a width of 5
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-3-5 @FS-170
  Scenario: Only outputs that meet the contract become candidates
    Given "w1" declares a width of 3 and the output contract is the schema {"type": "object", "required": ["answer"]}
    And 2 attempts of "w1" emit {"answer": 1} and 1 emits {"wrong": 1}
    When "j1" runs
    Then "f1" receives 2 candidates
    And the attempt that emitted {"wrong": 1} is failed, with its violation recorded

  @BS-3-6 @FS-171
  Scenario: A fanned-out node is read only by its fuse
    Given "w1" declares a width of 2
    And "j1" also has the node "n1", which declares the output of "w1" as an input
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-3-7 @FS-172
  Scenario: The fuse waits for every attempt
    Given "w1" declares a width of 3
    And 1 attempt of "w1" ends only when the test releases it
    When "j1" runs
    Then no attempt of "f1" starts while that attempt runs
    And an attempt of "f1" starts after it ends

  @BS-3-8 @FS-173
  Scenario: No candidate, no fuse
    Given "w1" declares a width of 3
    And every attempt of "w1" fails with class "capability"
    When "j1" runs
    Then no attempt of "f1" exists
    And "w1" is recorded failed with class "capability"
```

### 3.2 The fuse is a cascade

```gherkin
@area-3.2
Feature: The fuse is a cascade
  Deterministic checks first, a judge only on the residue, and the judge may explain but never
  overrule the evidence.

  Background:
    Given a job "j1" with the node "w1" of width 3 and its fuse "f1"
    And the test models "tm" and "tj" are registered
    And "f1" declares the check "chk-schema", validated for 4 candidates, and the judge "tj"
    And each attempt of "w1" publishes a candidate with its own marker

  @BS-3-9 @FS-174 @FS-175
  Scenario: Candidates arrive structured, attributed, and without transcripts
    Given the working history of each attempt of "w1" holds its own history marker
    And "chk-schema" passes every candidate
    When "f1" runs to completion
    Then the first request "tj" received holds 3 distinguishable candidates
    And each candidate in it names the attempt that produced it and its check results
    And no request "tj" received contains a history marker

  @BS-3-10 @FS-176
  Scenario: The checks run before any judge
    Given "chk-schema" passes every candidate
    When "f1" runs to completion
    Then "chk-schema" ran on all 3 candidates, with results recorded, before "tj" received anything

  @BS-3-11 @FS-177
  Scenario: One survivor needs no judge
    Given "chk-schema" passes 1 candidate and rejects 2
    When "f1" runs to completion
    Then "tj" has received 0 requests
    And the output of "f1" is the candidate that passed

  @BS-3-12 @FS-178
  Scenario: A judge cannot revive a rejected candidate
    Given "chk-schema" passes 2 candidates and rejects 1
    And "tj" ranks the rejected candidate first
    When "f1" runs to completion
    Then the output of "f1" is a candidate that passed "chk-schema"

  @BS-3-13 @FS-179
  Scenario: The judge ranks what survives
    Given "chk-schema" passes every candidate
    And "tj" ranks them
    When "f1" runs to completion
    Then the record of "f1" holds a ranking of all 3 candidates
    And the output of "f1" is the candidate ranked first

  @BS-3-14 @FS-180
  Scenario: Candidate order is randomised and recorded
    Given "chk-schema" passes every candidate
    When "f1" is run 20 times, each time on 3 candidates
    Then at least 2 of the orders "tj" received differ
    And the order of each request is recorded

  @BS-3-15 @FS-181
  Scenario Outline: What the fuse emits is what it declared
    Given "f1" declares the mode "<mode>"
    And "chk-schema" passes every candidate
    When "f1" runs to completion
    Then the output of "f1" <output>

    Examples:
      | mode       | output                                                        |
      | select     | has the digest of one candidate                               |
      | synthesise | is a new artifact whose lineage names all 3 candidates        |

  @BS-3-16 @FS-182
  Scenario: A fuse is a derivation
    Given "f1" is granted the tool "probe-acts" of class "acts"
    When "j1" is submitted
    Then "j1" is rejected
    And the recorded kind of a fuse declared without that tool is "derivation"

  @BS-3-17 @FS-183
  Scenario: The fuse inherits the labels of every candidate
    Given 1 candidate is private to "p-4711" and 2 are public
    And "chk-schema" passes every candidate
    When "f1" runs to completion
    Then the output of "f1" is private to "p-4711"
```

### 3.3 Checks that earn trust

```gherkin
@area-3.3
Feature: Checks that earn trust
  A check is itself measured, is used only as far as it was validated, and is not trusted
  again until it is fixed.

  Background:
    Given a job "j1" with the node "w1" of width 3 and its fuse "f1"
    And the test model "tj" is registered

  @BS-3-18 @FS-184
  Scenario Outline: A check records what it was measured at
    When the check "<check>" is registered <measured>
    Then the registration is accepted
    And the check is recorded <recorded>

    Examples:
      | check       | measured                                                   | recorded                                  |
      | chk-schema  | with a false-positive rate of 0.02, validated for 4 candidates | with that rate and that number         |
      | chk-bare    | with neither                                                | as unvalidated                            |

  @BS-3-19 @FS-185
  Scenario: A check is not used beyond what it was validated for
    Given the check "chk-schema" is validated for 3 candidates
    And "w1" declares a width of 5
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-3-20 @FS-186
  Scenario Outline: An unvalidated check cannot decide alone
    Given "f1" declares the check "chk-bare", which has no false-positive rate, <and>
    When "j1" is submitted
    Then "j1" is <result>

    Examples:
      | and                    | result   |
      | and no judge           | rejected |
      | and the judge "tj"     | admitted |

  @BS-3-21 @FS-187
  Scenario: A flagged check is not used
    Given the check "chk-schema" is flagged as having passed wrong work
    And "f1" declares "chk-schema"
    When "j1" is submitted
    Then "j1" is rejected
    And "j1" is admitted once a new version of "chk-schema" is registered

  @BS-3-22 @FS-188
  Scenario: Every check result is recorded per candidate
    Given "f1" declares the checks "chk-schema" and "chk-builds"
    And each attempt of "w1" publishes a candidate
    When "f1" runs to completion
    Then 6 check results are recorded, each naming its candidate, check and version
```

### 3.4 Losing branches

```gherkin
@area-3.4
Feature: Losing branches
  A discarded branch has already been paid for, so it is kept, bounded, and on record.

  Background:
    Given a job "j1" with the node "w1" of width 3 and its fuse "f1"
    And the test model "tj" is registered
    And each attempt of "w1" publishes a candidate

  @BS-3-23 @FS-189 @FS-190
  Scenario: Losing candidates are kept, then dropped
    Given the policy of "j1" keeps losing candidates for 60 seconds
    And "f1" has emitted 1 of the 3 candidates
    When 60 seconds pass on the test clock
    Then every losing candidate resolved throughout the window
    And no losing candidate resolves afterwards
    And the output of "f1" still resolves

  @BS-3-24 @FS-191
  Scenario: Lineage says which candidates lost, and why
    Given the check "chk-schema" rejects 1 candidate
    And "tj" outranks 1 of the 2 that survive
    When "f1" runs to completion
    Then the lineage of "f1" names both candidates it did not emit
    And it gives the failed check result for the first and the ranking position for the second

  @BS-3-25 @FS-192
  Scenario: A stochastic result reports its attempts
    Given "w1" declares a width of 4 and 3 of its attempts publish candidates
    When "j1" runs to completion
    Then the record of the result of "w1" says 4 attempts and 3 candidates
```

'''

i = bs.index("## Coverage")
bs = bs[:i] + section + bs[i:]
order, seen, seq = re.findall(r"@(BS-[\d-]+)\b", bs), set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq.append(b)
mapping = {old: f"BS-{i + 1}" for i, old in enumerate(seq)}
bs = re.sub(r"BS-[\d-]+\b", lambda m: mapping.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)
print("section 3 scenarios:", mapping["BS-3-1"], "to", mapping["BS-3-25"])
