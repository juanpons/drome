@area-4.7
Feature: A failure, its question and its answer
  A failure's evidence follows it through the question to the person and to the answer's
  attempt; a model that failed a node stays failed; a concern names a call.

  Background:
    Given a job "j1" with one node "n1"
    And the tools "probe-reads" of class "reads" and "probe-acts" of class "acts" are registered
    And the test models "tm", "m1", "m2" and "m3" are registered
    And the current attempt of "n1" is "a1"

  @BS-455 @FS-502
  Scenario Outline: The attempt an answer starts reads the failure before the question
    Given "n1" is a derivation node with the tool "probe-reads" and the model "m1"
    And "n1" declares the escalation pool "m1" and "m2"
    And the policy of "j1" allows escalation to "m1" and "m2"
    And "n1" declares "seeFailure: <see>"
    And the output contract of "n1" is a Check that fails every output and writes "M-D"
    And "m1" emits an output on "a1"
    And "m2" calls drome's "end" tool with class "underspecified" on the next attempt of "n1"
    When "n1" runs until it is blocked, and "person-1" answers its question with marker "M-ANS"
    Then the first request of the attempt the answer starts <holds>

    Examples:
      | see   | holds                                  |
      | true  | contains "M-D" before "M-ANS"          |
      | false | contains "M-ANS" and does not contain "M-D" |

  @BS-456 @FS-503
  Scenario: A question's entry names the failure before it
    Given "person-1" is an approver of "j1"
    And "n1" is a derivation node with the tool "probe-reads" and the model "m1"
    And "n1" declares the escalation pool "m1" and "m2"
    And the policy of "j1" allows escalation to "m1" and "m2"
    And "n1" declares "seeFailure: true"
    And the output contract of "n1" is a Check that fails every output and writes "M-D"
    And "m1" emits an output on "a1"
    And "m2" calls drome's "end" tool with class "underspecified" on the next attempt of "n1"
    When "n1" runs until it is blocked, and "person-1" reads the inbox
    Then the entry of the question of "n1" names the failure of "a1", with the class "capability" and marker "M-D"
    And the entry of a question a job's first attempt raises names no failure

  @BS-457 @FS-504
  Scenario: A model that failed a node stays failed across an answer
    Given "n1" is a derivation node with the tool "probe-reads" and the model "m1"
    And "n1" declares the escalation pool "m1", "m2" and "m3"
    And the policy of "j1" allows escalation to "m1", "m2" and "m3"
    And "m1" fails "a1" with class "capability"
    And "m2" calls drome's "end" tool with class "underspecified" on the next attempt of "n1"
    And "m2" fails the attempt the answer starts with class "capability"
    When "n1" runs until it is blocked, "person-1" answers its question, and drome starts the attempt after the answer's
    Then that attempt uses the model "m3"

  @BS-458 @FS-505
  Scenario: A concern names a call
    Given "n2" is a derivation node of "j1" with the model "tm" and no tools
    And "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And "tm" responds to "n1" with a call to drome's "concern" tool naming no call, then one naming the id "tc-none", then its final answer
    When "j1" runs to its end
    Then no request of "n2" offers the tool "drome_concern"
    And the requests of "n1" offer the tool "drome_concern"
    And both concern calls of "n1" are answered "bad-arguments", and no question of "n1" was raised
    And "n1" was never "blocked", and its next request after them carries both refusals
