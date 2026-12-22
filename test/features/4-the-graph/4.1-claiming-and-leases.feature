@area-4.1
Feature: Claiming and leases
  One executor per attempt, and liveness is a lease against drome's store.

  Background:
    Given a job "j1" with one node "n1"
    And the policy of "j1" sets a lease of 10 seconds

  @BS-141 @FS-205
  Scenario: Exactly one runner claims a ready attempt
    Given 8 runners are started against "j1"
    When all 8 are released together, 1000 times over
    Then every time exactly 1 runner claimed the attempt of "n1"
    And every time exactly 1 execution unit started for it

  @BS-142 @FS-206
  Scenario: A claim is renewed within every lease interval
    Given the attempt of "n1" runs for 60 seconds
    When the job log of "j1" is read
    Then no gap between the lease renewals of that attempt exceeds 5 seconds

  @BS-143 @FS-207
  Scenario: A lapsed lease makes the attempt stalled, and the old runner cannot renew it
    Given the runner of the attempt of "n1" stops renewing while the unit keeps running
    When 10 seconds pass on the test clock
    Then the attempt of "n1" is recorded "stalled"
    And a later renewal from that runner is refused

  @BS-269 @FS-352 @FS-207
  Scenario Outline: A fenced attempt can neither act nor publish
    Given the runner of the attempt of "n1" stops renewing while the unit keeps running
    And "n1" is granted the tools "probe-reads" and "probe-acts"
    And 10 seconds pass on the test clock, so the attempt of "n1" is recorded "stalled"
    When that unit <does>
    Then <outcome>
    And "n1" has no attempt besides its first

    Examples:
      | does                          | outcome                                         |
      | calls "probe-reads"           | "probe-reads" has received 0 invocations        |
      | calls "probe-acts"            | "probe-acts" has received 0 invocations         |
      | emits an output               | no output of that attempt can be read from the store |

  @BS-287 @FS-352 @FS-337
  Scenario: A fenced attempt holds no resources
    Given "n1" is a program node declaring 1 GPU, which is the only GPU of the host, and a wait of 600 seconds
    And the runner of the attempt of "n1" stops renewing while the unit keeps running
    When 10 seconds pass on the test clock, so the attempt of "n1" is recorded "stalled"
    Then the replacement attempt of "n1" starts with the GPU
    And it is not recorded waiting on the GPU

  @BS-144 @FS-208
  Scenario: A signal to a superseded attempt is refused
    Given the attempt "a1" of "n1" has been superseded by "a2"
    When an answer addressed to "a1" is delivered
    Then the answer is refused
    And "a2" is unaffected
