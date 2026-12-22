@area-5.16
Feature: Effects after the result
  A job whose result passes is decided at once, but ends only when what reads its result has
  ended, and its receipt says how that went.

  Background:
    Given a job "j1" with the nodes "p1", "e1" and "n2" whose result is "p1"
    And "e1" declares the output of "p1" as an input
    And the tool "probe-acts" of class "acts" is registered
    And the test model "tm" is registered
    And "e1" is an effect node with the tool "probe-acts" and the model "tm"
    And the acceptance contract of "j1" is the check "chk-accept" alone, which passes every output

  @BS-461 @FS-507 @FS-508
  Scenario: The job is discharged once the effect after its result has ended
    Given "n2" reads no output of "j1" and no node reads its output
    And "n2" is still running when the output of "p1" is published
    And "e1" is held running after it starts
    When the output of "p1" is published
    And a follow of the status of "j1" is started
    And "e1" is released and runs to its end
    Then the acceptance decision of "j1" is recorded "accepted" before the attempt of "e1" starts
    And "n2" is recorded "cancelled" at the decision
    And "j1" is recorded "discharged" only after "e1" is recorded "success"
    And the follow ends only after "j1" is recorded "discharged"
    And the receipt of the result of "j1" says "accepted" and lists "e1" after the result with the outcome "success"

  @BS-462 @FS-508
  Scenario: An effect after the result that fails is reported, and the result stays accepted
    Given "n2" has ended "success"
    And "tm" responds to "e1" with an answer that fails its output contract, with no escalation pool
    And the questions of "j1" expire at once with the action "fail"
    When the job "j1" runs to completion
    Then "j1" is recorded "discharged"
    And the receipt of the result of "j1" says "accepted" and lists "e1" after the result with the outcome "failed", its class "capability" and a reason

  @BS-463 @FS-507 @FS-508
  Scenario: The deadline cancels what waits after the result, and the job is still discharged
    Given "n2" has ended "success"
    And "e1" is blocked on a question addressed to a person
    When the deadline of "j1" passes on the test clock
    Then "e1" is recorded "cancelled"
    And "j1" is recorded "discharged", not "abandoned"
    And the receipt of the result of "j1" says "accepted" and lists "e1" after the result with the outcome "cancelled" by "deadline"

  @BS-465 @FS-507
  Scenario: What an effect after the result reads is not cancelled at the decision
    Given "e1" also declares the output of "n2" as an input
    And "n2" is still running when the output of "p1" is published
    When the output of "p1" is published
    And "n2" runs to its end
    Then "n2" is recorded "success"
    And the attempt of "e1" starts only after the output of "n2" is published
    And "j1" is recorded "discharged" only after "e1" is recorded "success"
