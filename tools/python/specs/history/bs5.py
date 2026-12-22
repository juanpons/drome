# SPDX-License-Identifier: Apache-2.0
import re
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
bs = open(bs_p, encoding="utf-8").read()

section = '''## Section 5 — The front door

Exercises FS-240 to FS-278. `owner` is the authenticated owner, `sa` the scheduling agent,
`person-1` an authenticated person, and `j1` a job of nodes `n1` and `n2` whose result is `n2`'s
output.

### 5.1 Declarations and admission

```gherkin
@area-5.1
Feature: Declarations and admission
  One API behind three surfaces; a declaration is admitted exactly as written, or refused with
  every reason.

  @BS-5-1 @FS-240
  Scenario: Three surfaces, one job
    Given a manifest for the job "j1"
    When it is submitted through the MCP server, the CLI and the Python library in turn
    Then the three admitted declarations have the same digest

  @BS-5-2 @FS-241 @FS-242
  Scenario: A rejection gives every reason, and nothing is admitted half-changed
    Given a manifest for "j1" with a schema violation, a width above the policy's maximum and an edge to nothing
    When it is submitted
    Then it is rejected with 3 reasons, each naming its field or rule
    And no job "j1" exists

  @BS-5-3 @FS-243
  Scenario: An acknowledged job survives a restart
    Given "j1" has just been acknowledged
    When drome is stopped and restarted
    Then "j1" exists and runs

  @BS-5-4 @FS-244
  Scenario: References are pinned at admission
    Given "j1" names the tool "probe-reads" without a version, and version 1 is current at admission
    And version 2 of "probe-reads" is published while "j1" runs
    When "j1" runs to completion
    Then every call to "probe-reads" records version 1

  @BS-5-5 @FS-245
  Scenario Outline: A declarer writes only the kinds it may
    When "sa" submits a manifest of kind "<kind>"
    Then the manifest is <result>

    Examples:
      | kind   | result   |
      | Job    | admitted |
      | Policy | rejected |
      | Tool   | rejected |
      | Check  | rejected |

  @BS-5-6 @FS-246 @FS-247
  Scenario: A job runs as itself, and no further than its declarer may go
    Given "person-1" may use "probe-reads" only
    When "person-1" submits "j1" with "n1" granted "probe-reads", and then "j2" with a node granted "probe-acts"
    Then "j1" is admitted and "j2" is rejected
    And every call of "j1" names an attempt's identity and carries no credential of "person-1"
```

### 5.2 Policy layers

```gherkin
@area-5.2
Feature: Policy layers
  The base policy bounds the owner's, and the owner's bounds every job.

  @BS-5-7 @FS-248
  Scenario: Nothing leaves drome unless a task sends it
    Given every outbound connection from drome's host is captured
    When drome runs idle for an hour and then runs "j1" to completion
    Then every captured connection is a recorded call of an attempt of "j1"

  @BS-5-8 @FS-249
  Scenario Outline: The base policy cannot be relaxed
    When "owner" submits a policy that would <relax>
    Then the policy is rejected, naming the base rule it breaks

    Examples:
      | relax                                              |
      | make unlabelled artifacts public                   |
      | remove the reserved risk class "delete"            |
      | allow an outbound connection outside any task      |

  @BS-5-9 @FS-250 @FS-251
  Scenario: A policy change is atomic, recorded, and does not touch a running attempt
    Given attempts of "j1" start continuously, and one of them is running
    When "owner" changes three limits of the policy of "j1" at once
    Then every attempt records either the old policy version or the new, never a mix
    And the log names "owner" as the change's author
    And the running attempt's calls all record the version it started under

  @BS-5-10 @FS-252
  Scenario Outline: A policy says how its changes reach running jobs
    Given the policy of "j1" is in "<mode>" mode
    And "owner" changes the policy while "j1" runs
    When a new attempt of "j1" starts
    Then that attempt records the <version> policy version

    Examples:
      | mode   | version  |
      | follow | new      |
      | pinned | admitted |
```

### 5.3 The sealed acceptance contract

```gherkin
@area-5.3
Feature: The sealed acceptance contract
  The work may not edit its own evaluator; it may only ask the author to.

  @BS-5-11 @FS-253
  Scenario: A job without an acceptance contract is rejected
    When a job declaring no acceptance contract is submitted
    Then it is rejected
    And no attempt of it exists

  @BS-5-12 @FS-254
  Scenario Outline: The contract is a cascade
    Given "j1" declares an acceptance contract of the check "chk-accept", the judge "tj" and a person
    And "chk-accept" is <check> and "tj" <judge>
    When the result of "j1" is checked
    Then <reached>

    Examples:
      | check        | judge                  | reached                                                        |
      | passing      | is never asked         | neither "tj" nor a person received anything                    |
      | inconclusive | abstains               | a question reached a person, and only after "tj" had abstained |

  @BS-5-13 @FS-255
  Scenario: The contract is sealed
    Given "j1" is running
    When an attempt of "j1" calls every operation drome's tool proxy exposes on its acceptance contract
    Then none of them takes effect
    And the digest of the contract is unchanged

  @BS-5-14 @FS-256
  Scenario: An amendment goes back to its author
    Given "j1" was declared by "person-1"
    When an attempt of "j1" proposes an amendment to its acceptance contract
    Then a question addressed to "person-1" is raised
    And the digest of the contract is unchanged until "person-1" accepts it

  @BS-5-15 @FS-257
  Scenario: A job is discharged when its contract passes, and the rest stops
    Given the result of "j1" passes its acceptance contract while two losing branches still run
    When drome records the result
    Then "j1" is recorded discharged
    And both losing branches are recorded cancelled

  @BS-5-16 @FS-258
  Scenario: An acceptance contract's only check must be trusted
    When a job whose acceptance contract's only deterministic check is unvalidated is submitted
    Then it is rejected
```

### 5.4 The budget across a job

```gherkin
@area-5.4
Feature: The budget across a job
  A job's budget bounds all its nodes; within the ranges a declaration leaves open, drome
  chooses, and says why.

  @BS-5-17 @FS-259
  Scenario: A job's budget bounds all its nodes
    Given "j1" has three nodes whose caps together exceed its budget of 1.00 US dollars
    When "j1" runs
    Then no call is made once the spend of "j1" reaches 1.00 US dollars, whichever node would make it

  @BS-5-18 @FS-260
  Scenario: A job stops at its deadline
    Given "j1" has a deadline of 60 seconds and work that outlasts it
    When 60 seconds pass on the test clock
    Then no new attempt of "j1" starts
    And every running attempt of "j1" is recorded cancelled

  @BS-5-19 @FS-261 @FS-262
  Scenario: A range is chosen within, a value is kept, and the choice is recorded
    Given "n1" declares "width: auto, max: 5" and "n2" declares "width: 3"
    And "j1" maximises checks passed, within its budget and deadline
    When "j1" runs
    Then the width of "n1" is between 1 and 5, and is recorded with its inputs and its rule
    And the width of "n2" is 3

  @BS-5-20 @FS-263
  Scenario Outline: A job that leaves a range open states its objective
    Given "n1" declares "width: auto, max: 5"
    And "j1" <objective>
    When "j1" is submitted
    Then "j1" is <result>

    Examples:
      | objective                                                 | result   |
      | declares no objective                                     | rejected |
      | maximises checks passed, within its budget and deadline   | admitted |
```

### 5.5 Re-applying a declaration

```gherkin
@area-5.5
Feature: Re-applying a declaration
  Re-applying changes only what has not happened yet, and says first what it would touch.

  Background:
    Given "j1" is running, with one node not started, one running and one finished

  @BS-5-21 @FS-264
  Scenario: Re-applying an unchanged declaration does nothing
    When the same declaration is re-applied
    Then the log records the re-application and no other change

  @BS-5-22 @FS-265
  Scenario: A change reaches only what has not started
    When a declaration changing all three nodes is re-applied
    Then the node not started runs as changed
    And the running node finishes its current attempt unchanged and starts its next one as changed
    And the finished node is re-derived, and its readers are made stale

  @BS-5-23 @FS-266
  Scenario: Removing a node mid-act lets the act settle
    Given the running node is in the middle of an "acts" call
    When a declaration without that node is re-applied
    Then its "acts" call settles
    And no further attempt of it starts

  @BS-5-24 @FS-267
  Scenario: Completed work cannot be rescheduled
    When a declaration moving the finished node before its own producer is re-applied
    Then the re-application is rejected

  @BS-5-25 @FS-268
  Scenario: Re-applying never runs a compensation
    Given the finished node settled an "acts" call whose tool declares the compensating tool "probe-restore"
    When a declaration making that node's input stale is re-applied
    Then "probe-restore" has received 0 invocations
    And a question naming "probe-restore" is raised

  @BS-5-26 @FS-269
  Scenario: A dry run changes nothing and says what would
    When a declaration touching all three nodes is dry-run
    Then the report lists every node it would add, cancel, re-derive or make stale
    And the log and graph of "j1" are unchanged
```

### 5.6 The receipt

```gherkin
@area-5.6
Feature: The receipt
  Every artifact that leaves drome leaves with what established it, and with what was not
  checked.

  Background:
    Given "j1" is discharged

  @BS-5-27 @FS-270
  Scenario: A delivered result carries its receipt on every surface
    When the result of "j1" is fetched through the MCP server, the CLI and the Python library
    Then each comes with a receipt whose subject is the result's digest

  @BS-5-28 @FS-271 @FS-273
  Scenario: A receipt names the checks and what stood behind the result
    When the receipt of the result of "j1" is read
    Then it lists every check behind the result with its version and result, matching lineage
    And it records the attempts behind each fanned-out step, the spend in tokens, money and time, and each step's model and serving configuration, matching the log

  @BS-5-29 @FS-272
  Scenario: A receipt names what was not checked
    Given the lineage of the result of "j1" has one edge with no contract and one check with no measured false-positive rate
    When the receipt of the result of "j1" is read
    Then it names that edge and that check as not checked

  @BS-5-30 @FS-274
  Scenario: A receipt carries the result's labels
    Given the result of "j1" is private to "p-4711"
    When a declarer not allowed "p-4711" asks for the receipt
    Then the request is refused
    And the receipt is labelled private to "p-4711"
```

### 5.7 Reports and status

```gherkin
@area-5.7
Feature: Reports and status
  The scheduling agent follows its jobs without filling its own context.

  @BS-5-31 @FS-275 @FS-276
  Scenario: A report splits spend by kind and keeps its figures apart
    Given "j1" has run to completion
    When the report of "j1" is read
    Then its re-read, fresh-input and output spend, with its compute time, sum to its recorded spend
    And it gives checks passed, cost, time, waiting on people, questions and coverage as separate figures

  @BS-5-32 @FS-277
  Scenario: Status carries no payloads
    Given the outputs of "j1" are 1048576 bytes each, holding markers
    When "sa" reads the status of "j1" after every change
    Then no status message contains a marker
    And every status message is smaller than 8192 bytes

  @BS-5-33 @FS-278
  Scenario: Status is pushed
    Given "sa" has subscribed to "j1"
    When "n1" goes through four states
    Then "sa" has received four status messages, each after its change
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
print("section 5 scenarios:", mapping["BS-5-1"], "to", mapping["BS-5-33"])
