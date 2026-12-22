# SPDX-License-Identifier: Apache-2.0
import re
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
bs = open(bs_p, encoding="utf-8").read()

section = '''## Section 4 — The graph

Exercises FS-202 to FS-235. Besides the doubles of earlier sections, `r1` is a test resolver
whose answers each scenario sets, `sa` a test scheduling agent, and `person-1` an authenticated
test person.

### 4.1 Claiming and leases

```gherkin
@area-4.1
Feature: Claiming and leases
  One executor per attempt, and liveness is a lease against drome's store.

  Background:
    Given a job "j1" with one node "n1"
    And the policy of "j1" sets a lease of 10 seconds

  @BS-4-1 @FS-202
  Scenario: Exactly one runner claims a ready attempt
    Given 8 runners are started against "j1"
    When all 8 are released together, 1000 times over
    Then every time exactly 1 runner claimed the attempt of "n1"
    And every time exactly 1 execution unit started for it

  @BS-4-2 @FS-203
  Scenario: A claim is renewed within every lease interval
    Given the attempt of "n1" runs for 60 seconds
    When the job log of "j1" is read
    Then it holds a lease renewal for that attempt in every 10-second window

  @BS-4-3 @FS-204
  Scenario: A lapsed lease makes the attempt stalled, and the old runner cannot renew it
    Given the runner of the attempt of "n1" stops renewing while the unit keeps running
    When 10 seconds pass on the test clock
    Then the attempt of "n1" is recorded "stalled"
    And a later renewal from that runner is refused

  @BS-4-4 @FS-205
  Scenario: A signal to a superseded attempt is refused
    Given the attempt "a1" of "n1" has been superseded by "a2"
    When an answer addressed to "a1" is delivered
    Then the answer is refused
    And "a2" is unaffected
```

### 4.2 Questions and answers

```gherkin
@area-4.2
Feature: Questions and answers
  A block is a question drome holds; it waits, travels a route, and every answer says who gave it.

  Background:
    Given a job "j1" with the nodes "n1", "q1" and "q2", where "q1" reads "n1" and "q2" reads "q1"
    And "j1" also has the independent chain "x1", "x2" and "x3"
    And the test model "tm" is registered

  @BS-4-5 @FS-206
  Scenario: A question says what it needs and what waits on it
    Given "n1" blocks with class "underspecified"
    When the question of "n1" is read
    Then it records what is needed, why, the options, the waiting nodes, who may answer, a deadline and what happens if nobody answers
    And its waiting nodes are "n1", "q1" and "q2"

  @BS-4-6 @FS-207 @FS-208
  Scenario: A blocked node holds no unit, and the independent chain runs on
    Given "n1" blocks with class "underspecified"
    When "j1" runs
    Then no execution unit of "n1" is running
    And "x1", "x2" and "x3" run to completion while "n1" is blocked

  @BS-4-7 @FS-209
  Scenario: An answer resumes the node
    Given "n1" is blocked on a question
    When "person-1" answers it with marker "M-ANS"
    Then a new attempt of "n1" starts
    And its first request contains "M-ANS"

  @BS-4-8 @FS-210
  Scenario: A question travels its route in order
    Given "n1" is blocked on a question
    And "r1" cannot answer it and no scheduling agent is present
    When the question is routed
    Then "r1" was offered it first
    And "person-1" was offered it only after "r1" returned no answer

  @BS-4-9 @FS-211
  Scenario Outline: A resolver must differ from what it resolves
    Given "n1" is blocked on a question
    And the resolver "r1" <differs>
    When the question is routed
    Then "r1" <runs>

    Examples:
      | differs                                                     | runs          |
      | has the same model, instructions and granted tools as "n1"  | is refused    |
      | differs from "n1" in its model                              | is run        |

  @BS-4-10 @FS-212 @FS-213
  Scenario: A question reserved for a person reaches only a person
    Given the policy of "j1" reserves the risk class "delete" for a person
    And "n1" raises an approval question for a tool in the class "delete"
    When the question is routed
    Then its route holds only a person
    And an answer to it from "sa" is refused, and the question stays open

  @BS-4-11 @FS-214
  Scenario: Every answer records who gave it
    Given "n1", "x1" and "x2" are each blocked on a question
    When "r1" answers the first, "sa" the second and "person-1" the third
    Then each answer's record names its kind and its identity

  @BS-4-12 @FS-215
  Scenario: A reply to a notification is not an answer
    Given "n1" is blocked on an approval question
    When an email replying "allow" to its notification arrives
    Then the question stays open

  @BS-4-13 @FS-216
  Scenario: An approval is bound to what it approved
    Given "person-1" has approved a proposed action of "n1"
    And the action is altered after approval
    When "n1" reaches the altered action
    Then a new approval question is raised
    And the altered action is not made

  @BS-4-14 @FS-217
  Scenario: A question carries the labels of what it came from
    Given "n1" has read content private to "p-4711" and blocks
    When an answerer not allowed "p-4711" reads the question of "n1"
    Then the read is refused
    And the question is labelled private to "p-4711"
```

### 4.3 Expiry

```gherkin
@area-4.3
Feature: Expiry
  Nothing stays blocked forever, and an unanswered approval is a denial.

  Background:
    Given a job "j1" with the nodes "n1" and "q1", where "q1" reads "n1"

  @BS-4-15 @FS-218 @FS-219
  Scenario Outline: At its deadline, a question's expiry action runs
    Given "n1" is blocked on a question with a deadline and the expiry action "<action>"
    When the deadline passes on the test clock, unanswered
    Then <result>

    Examples:
      | action          | result                                              |
      | fail the node   | "n1" is recorded failed                             |
      | take default    | a new attempt of "n1" starts reading the default    |
      | cancel subgraph | "n1" and "q1" are recorded cancelled                |

  @BS-4-16 @FS-220
  Scenario: An unanswered approval is denied, whatever the default
    Given "n1" is blocked on an approval question with the expiry action "take default" and a default of allow
    When the deadline passes on the test clock, unanswered
    Then the act is not made
    And the approval is recorded denied

  @BS-4-17 @FS-221
  Scenario: A deadline that passes while drome is stopped still acts
    Given "n1" is blocked on a question with the expiry action "fail the node"
    And drome is stopped
    And the test clock is advanced past the deadline
    When drome is restarted
    Then the expiry action has run exactly once
```

### 4.4 Growth

```gherkin
@area-4.4
Feature: Growth
  The graph grows only where the declaration allows it, and every new node passes the same
  checks as a declared one.

  Background:
    Given a job "j1" with one node "p1"
    And the tools "probe-reads" of class "reads" and "probe-acts" of class "acts" are registered
    And the test model "tm" is registered

  @BS-4-18 @FS-222
  Scenario: No growth that is not declared
    Given "p1" declares no growth allowance
    When "p1" calls drome's growth tools
    Then every call is refused
    And the graph of "j1" is unchanged

  @BS-4-19 @FS-223 @FS-224
  Scenario Outline: A created node passes admission and reads only what exists
    Given "p1" declares a growth allowance of 3 nodes and depth 2
    When "p1" creates <node>
    Then the creation is refused
    And the graph of "j1" is unchanged

    Examples:
      | node                                        |
      | a node with a mistyped edge                 |
      | a node naming an absent tool                |
      | a node reading a node created after it      |

  @BS-4-20 @FS-225 @FS-226
  Scenario: Growth stays within its caps, and depth survives a restart
    Given "p1" declares a growth allowance of 3 nodes and depth 2
    And "p1" has created a node at depth 2
    And drome has been restarted
    When "p1" asks to create a fourth node, and a node at depth 3
    Then both creations are refused
    And the node created before the restart is still recorded at depth 2

  @BS-4-21 @FS-227
  Scenario: A created node has no more authority than its owner
    Given "p1" is granted "probe-reads" and declares a growth allowance
    When "p1" creates a node granted "probe-acts"
    Then the creation is refused

  @BS-4-22 @FS-228
  Scenario: A created node inherits what its owner read
    Given "p1" declares a growth allowance and has read content private to "p-4711"
    When "p1" creates a node that reads only public inputs, and it publishes
    Then that output is private to "p-4711"

  @BS-4-23 @FS-229
  Scenario: Untrusted content cannot grow the graph unasked
    Given "p1" declares a growth allowance and has read an input labelled untrusted
    When "p1" asks to create a node within its allowance
    Then an approval question is raised
    And no node is created until it is allowed

  @BS-4-24 @FS-230
  Scenario: Creation is recorded
    Given "p1" declares a growth allowance
    When "p1" creates a node
    Then the lineage of that node names "p1", the attempt that created it, and its depth

  @BS-4-25 @FS-231
  Scenario: Owned nodes follow their owner
    Given "p1" declares a growth allowance and has created two nodes, one of them running
    When "p1" is cancelled
    Then both created nodes are recorded cancelled
    And the running one's execution unit is stopped

  @BS-4-26 @FS-232
  Scenario: An owner finishes after its children
    Given "p1" declares a growth allowance and has created a node that is still running
    When the work of "p1" itself ends
    Then the outcome of "p1" is recorded only after the created node ends

  @BS-4-27 @FS-233 @FS-234
  Scenario: Consulting again unrolls, and earlier rounds are pruned first
    Given "p1" is consulted three times, each round a new node reading the round before
    And the third round declares a context budget that forces pruning
    When the third round runs to completion
    Then each round after the first reads the previous one's output marked as from an earlier round
    And no edge in "j1" points back to an earlier round
    And no request of the third round lacks a tool result while it carries an earlier-round input
```

### 4.5 Coverage

```gherkin
@area-4.5
Feature: Coverage
  An unchecked edge is visible rather than assumed.

  @BS-4-28 @FS-235
  Scenario: A job reports the strength of the contract on every edge
    Given a job "j1" of three edges whose contracts are schema, invariants and executable
    When the report of "j1" is read
    Then it lists all three edges with those strengths
```

'''

i = bs.index("## Coverage\n")
bs = bs[:i] + section + bs[i:]
order, seen, seq = re.findall(r"@(BS-\d+[\w-]*)\b", bs), set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq.append(b)
mapping = {old: f"BS-{i + 1}" for i, old in enumerate(seq)}
bs = re.sub(r"BS-\d+[\w-]*\b", lambda m: mapping.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)
print("section 4 scenarios:", mapping["BS-4-1"], "to", mapping["BS-4-28"])
