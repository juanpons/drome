@area-1.1
Feature: A call between two commits
  An effect on the world is never run speculatively or more than once, and an effect whose
  outcome is unknown is surfaced, never guessed.

  Background:
    Given a job "j1" with one node "n1"
    And the tools "probe-reads" of class "reads", "probe-sandbox" of class "sandbox" and "probe-acts" of class "acts" are registered
    And the test model "tm" is registered

  @BS-1 @FS-1 @FS-2 @FS-343
  Scenario: A call is recorded before it is made and settled after it returns
    Given "n1" is a derivation node with the tool "probe-reads"
    When "n1" makes call "c1" to "probe-reads" with arguments {"q": 1}
    Then the job log held the intent record of "c1" when "probe-reads" received it
    And the job log holds 1 settlement record for "c1"
    And the digest in the settlement record of "c1" equals the digest of the stored output of "c1"
    And the arguments reference in the intent record of "c1" resolves to the arguments "probe-reads" received

  @BS-2 @FS-4
  Scenario Outline: A stop before the intent record leaves the step to run once
    Given "n1" is <kind> node with the tool "<tool>"
    And drome stopped at P1 on call "c1" of "n1" to "<tool>"
    When drome is restarted
    Then "<tool>" has received 1 invocation for the step of "c1"

    Examples:
      | kind          | tool          |
      | a derivation  | probe-reads   |
      | a derivation  | probe-sandbox |
      | an effect     | probe-acts    |

  @BS-3 @FS-5 @FS-6 @FS-7 @FS-8 @FS-342
  Scenario Outline: A stop around an act leaves its outcome unknown, and nothing is published
    Given "n1" is an effect node with the tool "probe-acts"
    And drome stopped at <point> on call "c1" of "n1" to "probe-acts"
    When drome is restarted
    Then "probe-acts" has received <count> invocations for "c1"
    And the job log holds 1 closing record for "c1" with outcome "unknown"
    And the job log holds 0 settlement records for "c1"
    And the recorded outcome of "n1" is "unknown"
    And no output of "n1" can be read from the store
    And "n1" has exactly 1 open question, addressed to a person
    And that question names the call "c1" and the tool "probe-acts"

    Examples:
      | point | count |
      | P2    | 0     |
      | P3    | 1     |

  @BS-4 @FS-3 @FS-9 @FS-10
  Scenario: A stop after settlement continues from the settled output
    Given "n1" is an effect node with the tool "probe-acts"
    And "probe-acts" returns "out-1" on its first invocation and "out-2" on any later one
    And drome stopped at P4 on call "c1" of "n1" to "probe-acts"
    When drome is restarted
    Then "probe-acts" has received 1 invocation for "c1"
    And the job log holds 1 settlement record for "c1"
    And the next step of "n1" read the output "out-1"

  @BS-5 @FS-11
  Scenario: The call id is sent as the idempotency key
    Given "n1" is an effect node with the tool "probe-acts"
    And "probe-acts" is registered with "idempotencyKey: supported"
    When "n1" makes call "c1" to "probe-acts" with arguments {"q": 1}
    Then the idempotency key "probe-acts" received equals the call id in the intent record of "c1"

  @BS-6 @FS-12
  Scenario: A cancelled job does not act
    Given "n1" is an effect node with the tool "probe-acts"
    And the cancellation of "j1" is recorded
    When "n1" reaches call "c1" to "probe-acts"
    Then "probe-acts" has received 0 invocations for "c1"

  @BS-368 @FS-435
  Scenario: A cancelled job ends the attempt still running
    Given "n1" is a derivation node with the model "tm"
    And "tm" streams its answer one chunk every 10 seconds
    And "n1" is running
    When the cancellation of "j1" is recorded
    Then within 5 seconds the attempt of "n1" is recorded "cancelled", with its unit stopped
    And "tm" saw its stream closed by drome
    And "n1" is recorded "cancelled"
    And the status of "j1" counts no node running

  @BS-7 @FS-13
  Scenario: No act when the intent record cannot be written
    Given "n1" is an effect node with the tool "probe-acts"
    And the job log of "j1" refuses appends
    When "n1" reaches call "c1" to "probe-acts"
    Then "probe-acts" has received 0 invocations for "c1"

  @BS-8 @FS-14 @FS-15 @FS-16 @FS-17
  Scenario Outline: A derivation cut off mid-call is re-derived, not resumed
    Given "n1" is a derivation node with the tools "probe-reads" and "probe-sandbox" and the model "tm"
    And the current attempt of "n1" is "a1"
    And drome stopped at <point> on call "c1" of "n1" to "<target>"
    When drome is restarted
    Then the job log holds 1 closing record for "c1" with outcome "interrupted"
    And the job log holds 0 settlement records for "c1"
    And "<target>" has received <count> invocations for "c1"
    And the recorded outcome of attempt "a1" is "interrupted"
    And "n1" has exactly 1 attempt besides "a1"
    And the lineage of that attempt names "a1" as the attempt it replaces

    Examples:
      | point | target        | count |
      | P2    | probe-reads   | 0     |
      | P3    | probe-reads   | 1     |
      | P2    | probe-sandbox | 0     |
      | P3    | probe-sandbox | 1     |
      | P2    | tm            | 0     |
      | P3    | tm            | 1     |

  @BS-9 @FS-18 @FS-19
  Scenario: A model response cut off mid-stream is kept as an error, and its tool calls are not made
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And the current attempt of "n1" is "a1"
    And "tm" streams a scripted response of 6 chunks whose chunk 4 completes a call to "probe-reads" with arguments {"q": 7}
    And drome stopped after "tm" had streamed 5 chunks of call "c1"
    When drome is restarted
    Then the job log holds a partial response for "c1" that is a prefix of the scripted response
    And the partial response for "c1" is marked as an error response
    And "probe-reads" has received 0 invocations with arguments {"q": 7} in attempt "a1"

  @BS-10 @FS-14 @FS-15 @FS-21 @FS-22
  Scenario: A gated effect agent cut off after acting waits for a person
    Given "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And the current attempt of "n1" is "a1"
    And "n1" has settled call "c1" to "probe-acts"
    And drome stopped at P3 on call "c2" of "n1" to "tm"
    When drome is restarted
    Then the job log holds 1 closing record for "c2" with outcome "interrupted"
    And "tm" has received 1 invocation for "c2"
    And "n1" has no attempt besides "a1"
    And "probe-acts" has received 1 invocation for "c1"
    And the state of "n1" is "blocked"
    And "n1" has exactly 1 open question, addressed to a person

  @BS-11 @FS-3 @FS-20 @FS-23 @FS-24
  Scenario Outline: The job log and the catalogue agree at every point
    Given "n1" is <kind> node with the tool "<tool>"
    And drome stopped at <point> on call "c1" of "n1" to "<tool>"
    When drome is restarted
    Then after every append to the job log of "j1", each settlement record's call has a catalogue entry
    And no call id appears in 2 settlement records
    And no call id appears in 2 catalogue entries
    And every catalogue entry resolves on its host to detail whose digest equals the entry's digest

    Examples:
      | kind          | tool        | point |
      | a derivation  | probe-reads | P1    |
      | a derivation  | probe-reads | P2    |
      | a derivation  | probe-reads | P3    |
      | a derivation  | probe-reads | P4    |
      | an effect     | probe-acts  | P1    |
      | an effect     | probe-acts  | P2    |
      | an effect     | probe-acts  | P3    |
      | an effect     | probe-acts  | P4    |

  @BS-309 @FS-378
  Scenario: drome answers only once recovery has finished
    Given "n1" is an effect node with the tool "probe-acts"
    And drome stopped at P3 on call "c1" of "n1" to "probe-acts"
    When drome is restarted
    Then the first answer drome gives about "j1" already holds the closing record of "c1"

  @BS-310 @FS-379
  Scenario Outline: Only members of the group drome reach the API
    Given a user who is <membership> the group "drome"
    When that user connects to drome's API
    Then the connection <result>

    Examples:
      | membership | result     |
      | in         | succeeds   |
      | not in     | is refused |
