@area-2.1
Feature: Artifacts, references and the store
  An edge carries a reference to a saved output, never the output inline and never the
  producer's transcript.

  Background:
    Given a job "j1" with the nodes "p1" and "n1"
    And "n1" declares the output of "p1" as an input
    And the tool "probe-reads" of class "reads" is registered
    And the test model "tm" is registered

  @BS-76 @FS-124 @FS-125
  Scenario: A reference is the digest, and identical content has one reference
    Given "p1" is a program node that emits 1048576 bytes holding the marker "M-OUT"
    And "j1" also has the node "q1", a program node that emits the same bytes
    When the outputs of "p1" and "q1" are published
    Then the reference of each equals the digest of the content, as the test computes it
    And the two references are equal
    And the store holds the content once

  @BS-77 @FS-126
  Scenario: A reference never changes what it resolves to
    Given "p1" is a program node that emits "first" and then, on its next attempt, "second"
    And the output of "p1" is published and its reference is held
    When "p1" is re-derived and publishes again
    Then resolving the held reference returns "first"

  @BS-78 @FS-127
  Scenario: The readiness record carries a reference, not a payload
    Given "p1" is a program node that emits 1048576 bytes holding the marker "M-OUT"
    When the output of "p1" is published
    Then the record that makes "n1" ready holds the reference and digest of the output
    And that record contains no byte of the output
    And that record is smaller than 4096 bytes

  @BS-79 @FS-128
  Scenario: A consumer sees the artifact, never the transcript
    Given the working history of the attempt of "p1" holds the marker "M-HIST"
    And the published output of "p1" holds the marker "M-OUT"
    And "n1" is a derivation node with the model "tm" that reads its input
    When "n1" runs to completion
    Then no request "tm" received contains "M-HIST"
    And a request "tm" received contains "M-OUT"

  @BS-80 @FS-129
  Scenario: A node may read any earlier output it declares
    Given "j1" also has the node "q1", which reads the output of "n1"
    And "q1" also declares the output of "p1" as an input
    When "j1" is submitted
    Then "j1" is admitted
    And "q1" reads the outputs of "p1" and "n1"

  @BS-315 @FS-89
  Scenario Outline: A check node that read its input cites it as evidence
    Given the published output of "p1" holds the marker "M-1"
    And "n1" is a program node whose graph role is "check", reading its input
    And "n1" emits a pass verdict citing <evidence>
    When the contract check of the output of "n1" completes
    Then the output of "n1" <published>

    Examples:
      | evidence                         | published                              |
      | the digest of the output of "p1" | is published                           |
      | "ref-1"                          | is not published, and no node reads it |

  @BS-311 @FS-375
  Scenario: Code in a sandbox reads what its attempt may read
    Given the tool "probe-run" of class "sandbox" runs scripts in the image "sandbox:1"
    And the published output of "p1" holds the marker "M-IN"
    And "n1" is a derivation node with the tool "probe-run" and the model "tm"
    And "tm" responds with a call to "probe-run" whose script reads the input of "n1" through its unit's socket
    When "n1" runs to completion
    Then the script read "M-IN"

  @BS-37 @FS-63 @FS-64
  Scenario: Only declared inputs are read, and lineage names what a request holds
    Given the published output of "p1" holds the marker "M-1"
    And "j1" also has the node "q1", whose published output holds the marker "M-2" and which "n1" does not declare
    And "n1" is a derivation node with the model "tm" that reads its input
    And "tm" responds with a read of the output of "p1" and then a read of the output of "q1"
    When "n1" runs
    Then the read of the output of "p1" succeeded
    And the read of the output of "q1" was refused
    And every marker found in a request "tm" received belongs to an artifact the lineage of the attempt lists as read

  @BS-313 @FS-65
  Scenario: An input comes after the task and before the working history
    Given the published output of "p1" holds the marker "M-1"
    And "n1" is a derivation node with the model "tm" that reads its input, with instructions holding marker "M-I" and a task holding marker "M-T"
    And "tm" responds with 1 calls to "probe-reads" and then a final answer
    When "n1" runs to completion
    Then in every request "tm" received, the markers appear in the order "M-I", "M-T", "M-1", then the working history

  @BS-64 @FS-106 @FS-107
  Scenario: A complaint about an input blocks the node and names its producer
    Given the published output of "p1" holds the marker "M-1"
    And "n1" is a derivation node with the model "tm" that reads its input
    And "tm" responds with a call to drome's "complain" tool on the output of "p1" with reason "the table is empty"
    When "n1" runs
    Then the failure class of the attempt of "n1" is "upstream"
    And the state of "n1" is "blocked"
    And "n1" has exactly 1 open question, naming the output of "p1" and "p1"

  @BS-317 @FS-383
  Scenario: A stall spends a transient retry
    Given "n1" is a derivation node with the model "tm" that reads its input
    And "n1" declares 1 transient retry with a base backoff of 1 seconds
    And the published output of "p1" holds the marker "M-1"
    When the execution unit of each attempt of "n1" is killed while it runs
    Then "n1" has exactly 2 attempts
    And the state of "n1" is "blocked"
    And "n1" has exactly 1 open question, addressed to a person

  @BS-81 @FS-130
  Scenario: An unpublished output cannot be referenced
    Given the contract check of the output of "p1" is held open
    When the reference of the output of "p1" is resolved
    Then the resolution finds nothing
    And after the contract check passes, the same resolution returns the output
