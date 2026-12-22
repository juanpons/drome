@area-1.10
Feature: Requests whose roles alternate
  No request drome sends holds two user messages in a row: a part drome adds is joined to the
  user message before it.

  @BS-459 @FS-506
  Scenario: What drome adds after a failure is joined to the task
    Given a job "j1" with one node "n1"
    And the tools "probe-reads" of class "reads" and "probe-acts" of class "acts" are registered
    And the test models "tm", "m1", "m2" and "m3" are registered
    And the current attempt of "n1" is "a1"
    And "n1" is a derivation node with the tool "probe-reads" and the model "m1"
    And the task of "n1" holds marker "M-T"
    And "n1" declares the escalation pool "m1" and "m2"
    And the policy of "j1" allows escalation to "m1" and "m2"
    And "n1" declares "seeFailure: true"
    And the output contract of "n1" is a Check that fails every output and writes "M-D"
    And "m2" responds with a call to drome's "remember" tool saving marker "M-R", then its final answer
    When "a1" emits an output and drome starts the next attempt of "n1"
    And that attempt runs to its end
    Then no request "m1" or "m2" received holds two user messages in a row
    And in every request of that attempt after the save, the markers appear in the order "M-T", "M-R", "M-D"

  @BS-460 @FS-506
  Scenario: An input is joined to the task
    Given a job "j1" with the nodes "p1" and "n1"
    And "n1" declares the output of "p1" as an input
    And the tool "probe-reads" of class "reads" is registered
    And the test model "tm" is registered
    And the published output of "p1" holds the marker "M-1"
    And "n1" is a derivation node with the model "tm" that reads its input, with instructions holding marker "M-I" and a task holding marker "M-T"
    And "tm" responds with 1 calls to "probe-reads" and then a final answer
    When "n1" runs to completion
    Then no request "tm" received holds two user messages in a row
    And in every request "tm" received, the markers appear in the order "M-I", "M-T", "M-1", then the working history
