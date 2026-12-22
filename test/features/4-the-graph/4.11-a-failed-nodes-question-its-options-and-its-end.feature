@area-4.11
Feature: A failed node's question, its options and its end
  The question drome raises for a node with nothing left to try offers retry and fail, fail
  fails the node, an errored Check is called an error, and the question is closed when a newer
  attempt of its node starts.

  @BS-734 @FS-752
  Scenario: The question after a failed attempt offers retry and fail
    Given "n1" is a derivation node with the model "tm" that declares no escalation pool
    And the attempt of "n1" fails with class "capability"
    When drome handles the failure
    Then "n1" has exactly 1 open question, addressed to a person, with the options "retry" and "fail"

  @BS-735 @FS-753
  Scenario Outline: The answer fail fails the node, and any other starts an attempt
    Given "n1" is a derivation node with the model "tm" that declares no escalation pool
    And the attempt of "n1" fails with class "capability"
    And drome handles the failure
    When "owner" answers the question of "n1" with "<answer>"
    Then <outcome>

    Examples:
      | answer | outcome                                                                                                            |
      | fail   | "n1" is failed with class "capability", its reason naming the question, and has no attempt besides the failed one |
      | retry  | "n1" has a second attempt                                                                                          |

  @BS-736 @FS-754
  Scenario: A Check that errored is reported as an error, with its reason
    Given "n1" is a derivation node with the model "tm" that declares no escalation pool
    And the output contract of "n1" is a Check that exits 3 and writes "M-ERR"
    When "n1" emits an output and drome handles the failure
    Then the reason of the failed attempt of "n1" names the Check, and holds "error" and "M-ERR", and not "did not pass"
    And the question of "n1" says the same in its "why"

  @BS-737 @FS-755
  Scenario: A question is closed when a newer attempt of its node starts
    Given "n2" is a derivation node with the model "tm" that declares no escalation pool, reading "n1"
    And the attempt of "n2" fails with class "capability", and "n2" has an open question
    When the output of "n1" is superseded, and a new attempt of "n2" starts
    Then "n2" has no open question, and no reader is offered the earlier one
    And the log records that the question was closed, naming the new attempt
