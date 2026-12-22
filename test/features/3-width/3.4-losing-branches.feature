@area-3.4
Feature: Losing branches
  A discarded branch has already been paid for, so it is kept, bounded, and on record.

  Background:
    Given a job "j1" with the node "w1" of width 3 and its fuse "f1"
    And the test model "tj" is registered
    And each attempt of "w1" publishes a candidate

  @BS-136 @FS-199 @FS-200
  Scenario: Losing candidates are kept, then dropped
    Given the policy of "j1" keeps losing candidates for 60 seconds
    And "f1" has emitted 1 of the 3 candidates
    When 60 seconds pass on the test clock
    Then every losing candidate resolved throughout the window
    And every losing candidate resolves afterwards to a retention record naming its attempt and the window, and to no content
    And the output of "f1" still resolves

  @BS-137 @FS-201
  Scenario: Lineage says which candidates lost, and why
    Given the check "chk-schema" rejects 1 candidate
    And "tj" outranks 1 of the 2 that survive
    When "f1" runs to completion
    Then the lineage of "f1" names both candidates it did not emit
    And it gives the failed check result for the first and the ranking position for the second

  @BS-138 @FS-202
  Scenario: A complaint promotes the runner-up
    Given "tj" ranks the 3 candidates A, B and C
    And "f1" has emitted A
    And "j1" also has the node "n1", which reads the output of "f1"
    When "n1" complains about its input
    Then the replacement "f1" emits is B
    And its lineage names A as superseded and the complaint as the reason
    And "tj" has received 0 requests since "f1" emitted A
    And "w1" has no attempt besides its first 3

  @BS-139 @FS-203
  Scenario Outline: With no runner-up left, the producer is re-derived
    Given <state>
    And "j1" also has the node "n1", which reads the output of "f1"
    When "n1" complains about its input with a reason holding marker "M-WHY"
    Then a new set of attempts of "w1" starts
    And the first request of each new attempt contains "M-WHY"

    Examples:
      | state                                                             |
      | every candidate of "f1" has been emitted or dropped               |
      | "f1" declares the mode "synthesise"                               |
      | "f1" declares the mode "firstPass" and a second candidate passed  |

  @BS-140 @FS-204
  Scenario: A stochastic result reports its attempts
    Given "w1" declares a width of 4 and 3 of its attempts publish candidates
    When "j1" runs to completion
    Then the record of the result of "w1" says 4 attempts and 3 candidates

  @BS-268 @FS-204
  Scenario: A retried branch is counted in what the result cost
    Given "w1" declares a width of 4 and 1 "transient" retry
    And the first attempt of the first branch of "w1" fails with class "transient"
    And 3 of the attempts of "w1" publish candidates
    When "j1" runs to completion
    Then the record of the result of "w1" says 5 attempts and 3 candidates
