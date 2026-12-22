@area-1.4
Feature: Output contracts at the node's boundary
  Every node declares what it emits, and drome checks it outside the producer, before anything
  else can read it.

  Background:
    Given a job "j1" with one node "n1"
    And "n1" is a program node whose output contract is the schema {"type": "object", "required": ["answer"]}

  @BS-48 @FS-82
  Scenario: A node without a contract runs under drome's
    Given a job "j2" whose one node declares no output contract
    When "j2" is submitted
    Then "j2" is admitted
    And the output contract of its node, as admitted, is "drome/nonempty"

  @BS-49 @FS-83 @FS-84
  Scenario Outline: Only an output that meets its contract can be read
    Given the current attempt of "n1" is "a1"
    And "n1" emits <output>
    When the contract check of the output of "a1" completes
    Then the output of "a1" <readable> be read by a consumer of "n1", and <published> a publication
    And the recorded outcome of attempt "a1" is "<outcome>"

    # Since area 1.16 (FS-694), an output that failed is readable by its digest alone, as the
    # failure's evidence; it is never published and never a consumer's input.

    Examples:
      | output          | readable | published        | outcome |
      | {"answer": 42}  | can      | is named in      | success |
      | {"wrong": 1}    | cannot   | is not named in  | failed  |

  @BS-50 @FS-84
  Scenario: A violation is recorded with its evidence
    Given the current attempt of "n1" is "a1"
    And "n1" emits {"wrong": 1}
    When the contract check of the output of "a1" completes
    Then the record of attempt "a1" references the result of the schema check

  @BS-51 @FS-85
  Scenario: The check runs outside the producer
    Given the current attempt of "n1" is "a1"
    And the execution unit of "a1" is killed as soon as "n1" emits {"answer": 42}
    When drome runs the contract check of the output of "a1"
    Then the check completes
    And the record of the check names an execution unit other than that of "a1"

  @BS-52 @FS-86
  Scenario: A producer cannot publish its own output
    Given the current attempt of "n1" is "a1"
    And "n1" emits {"wrong": 1}
    When "a1" calls every store and log operation drome's tool proxy exposes, with its own output
    Then the output of "a1" is not published, and no node reads it
    And no record says that a check passed on the output of "a1"

  @BS-53 @FS-87
  Scenario Outline: An output is published whole or not at all
    # One row per step of publication, as ARCHITECTURE.md lists them: 1 the output stored,
    # 2 the checks run and recorded, 3 the publication record appended.
    Given "n1" emits {"answer": 42}
    And drome stopped at step <step> of publishing the output of "n1"
    When drome is restarted
    Then a read of the output of "n1" returns nothing, or the complete output with its digest

    Examples:
      | step |
      | 1    |
      | 2    |
      | 3    |

  @BS-54 @FS-88
  Scenario: Every check applied is recorded
    Given the output contract of "n1" also has the invariant "inv-nonempty" and the executable check "chk-runs"
    And "n1" emits {"answer": 42}
    When the contract check of the output of "n1" completes
    Then lineage holds 3 check records for the output, each with a name, a version and a result

  @BS-55 @FS-89
  Scenario Outline: A check node publishes only a verdict with evidence
    Given "n1" is a program node whose graph role is "check"
    And the output contract of "n1" is the schema {"type": "object", "required": ["verdict"]}
    And "n1" emits <output>
    When the contract check of the output of "n1" completes
    Then the output of "n1" <published>

    Examples:
      | output                                           | published                              |
      | {"verdict": "pass", "evidence": ["ref-1"]}       | is published                           |
      | {"verdict": "pass", "evidence": []}              | is not published, and no node reads it |
      | "looks fine to me"                               | is not published, and no node reads it |

  @BS-255 @FS-345
  Scenario Outline: A contract may not declare more strength than it holds
    Given "n1" is a derivation node whose contract declares the strength "<strength>" and holds <content>
    When "j1" is submitted
    Then "j1" is <outcome>

    Examples:
      | strength   | content                | outcome  |
      | schema     | one invariant          | rejected |
      | invariants | a schema               | rejected |
      | executable | a schema               | rejected |
      | schema     | a schema               | admitted |
      | invariants | one invariant          | admitted |
      | executable | one executable check   | admitted |

  @BS-314 @FS-381
  Scenario: A budget larger than the model's window is refused
    Given the test model "tm" has a context window of 32768 tokens
    And "n2" is a derivation node with the model "tm" and a context budget of 40000 tokens
    When the job "j2" holding "n2" is submitted
    Then "j2" is rejected
    And the rejection names "n2"
    And no attempt of "j2" exists

  @BS-386 @FS-449
  Scenario: A clean stop leaves no unit, not even one being created
    Given the check "c1" is registered with a false-positive rate of 0.02, validated for 4 candidates
    And "n1"'s output contract also holds the check "c1"
    And the unit of "c1" for the output of "n1" is held between its creation and its start
    When drome is stopped by SIGTERM
    Then containerd holds no container or task of that drome
    And the host holds no shim or runc init of a unit of "j1"

  @BS-975 @FS-977
  Scenario: A clean stop leaves no folder of an attempt, not even one whose clean-up is slow
    Given the sandbox unit of a derivation node is running
    And each attempt's clean-up is delayed by 2 seconds
    When drome is stopped by SIGTERM
    Then the folders "attempts" and "sandboxes" of drome's state directory hold no entry
    And containerd holds no container or task of that drome

  @BS-976 @FS-978
  Scenario: A start removes the folders an earlier run left
    Given the sandbox unit of a derivation node is running
    When drome is killed by SIGKILL and started again
    Then once the start has removed what earlier runs left, the folders "attempts" and "sandboxes" of drome's state directory hold no entry of the attempt that ran before the kill

  @BS-977 @FS-979
  Scenario: A unit is removed by one removal at a time
    Given the unit of a program node is running
    And each unit's removal is delayed by 2 seconds
    When the unit of the program node is killed, and drome is stopped by SIGTERM within 1 second
    Then drome's log records 1 deletion asked for the task of that unit
    And containerd holds no container or task of that drome

  @BS-978 @FS-980
  Scenario Outline: A task's deletion that fails is checked before the unit is given up
    Given the unit of a program node is running
    And the first <failing> deletions of a unit's task fail with "ttrpc: closed", <when>
    When the unit of the program node is killed
    Then drome's log records <asked> deletions asked for the task of that unit
    And <end>

    Examples:
      | failing | when                                | asked | end                                                                                                   |
      | 1       | after containerd has deleted it     | 1     | containerd holds no container or snapshot of that unit, and drome's log names no unit not removed    |
      | 2       | before containerd is asked          | 3     | containerd holds no container or snapshot of that unit, and drome's log names no unit not removed    |
      | 3       | before containerd is asked          | 3     | drome's log names that unit as not removed, and containerd still holds its container                 |
