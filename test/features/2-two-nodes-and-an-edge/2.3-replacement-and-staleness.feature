@area-2.3
Feature: Replacement and staleness
  Re-deriving an output produces a replacement, not the original. A replacement is an event:
  whatever read what it superseded is stale.

  Background:
    Given a job "j1" with the nodes "p1" and "n1"
    And "n1" declares the output of "p1" as an input
    And the test model "tm" is registered

  @BS-88 @FS-137 @FS-138
  Scenario: A replacement is a new artifact, and lineage says what it superseded
    Given the output of "p1" is published, holding "first"
    When "p1" is re-derived and publishes "second"
    Then there are 2 artifacts of "p1", with different references
    And both resolve to the content they were published with
    And the lineage of the second names the first as the artifact it supersedes

  @BS-89 @FS-139
  Scenario: Staleness follows the chain
    Given "j1" also has the node "q1", which reads the output of "n1"
    And "p1", "n1" and "q1" have each published an output
    When "p1" is re-derived and publishes different content
    Then "n1" and "q1" are both recorded "stale"

  @BS-90 @FS-140 @FS-141
  Scenario Outline: A stale node is handled as its declaration says
    Given "n1" declares the staleness policy "<policy>"
    And "p1" and "n1" have each published an output
    When "p1" is re-derived and publishes different content
    Then the output of "n1" <output>
    And "n1" has <attempts> attempts

    Examples:
      | policy     | output                          | attempts |
      | continue   | stays published and marked stale | 1        |
      | discard    | is withdrawn                     | 1        |
      | re-derive  | is superseded by a new one       | 2        |

  @BS-91 @FS-142
  Scenario: An identical replacement makes nothing stale
    Given "p1" is a deterministic program node whose output does not change
    And "p1" and "n1" have each published an output
    When "p1" is re-derived and publishes the same content
    Then "n1" is not recorded "stale"
    And the job log of "j1" holds 0 supersession records for the output of "p1"
    And the reference of the output of "p1" resolves to the same bytes as before

  @BS-92 @FS-143 @FS-144
  Scenario: A stale effect is not re-run; it asks
    Given the tool "probe-acts" of class "acts" is registered with the compensating tool "probe-restore"
    And "n1" is an effect node with the tool "probe-acts", declaring the staleness policy "re-derive"
    And "n1" has settled call "c1" to "probe-acts"
    When "p1" is re-derived and publishes different content
    Then "n1" has no attempt besides its first
    And "probe-acts" has received 1 invocation for "c1"
    And the state of "n1" is "blocked"
    And "n1" has exactly 1 open question, naming "c1" and "probe-restore"


  @BS-93 @FS-145
  Scenario Outline: An accepted compensation is run once, and a declined one never
    Given the tool "probe-acts" of class "acts" is registered with the compensating tool "probe-restore"
    And "n1" is blocked on a question offering the compensation "probe-restore" for its settled call "c1"
    When "person-1" <answer> the compensation
    Then "probe-restore" has received <count> invocations
    And every invocation of "probe-restore" has its own intent record
    And "n1" has <attempts> attempts

    Examples:
      | answer   | count | attempts |
      | accepts  | 1     | 2        |
      | declines | 0     | 1        |
  @BS-94 @FS-146 @FS-147
  Scenario: A second consumer of one output records it as reused
    Given "j1" also has the node "q1", which declares the outputs of "p1" and "n1" as inputs, so that it starts after "n1" ends
    And "p1" has published an output from attempt "a1"
    When "n1" and "q1" both run to completion
    Then "p1" has exactly 1 attempt
    And the lineage of "n1" and of "q1" each names "a1" and marks the input reused
