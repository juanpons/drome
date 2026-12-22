@area-4.3
Feature: Expiry
  Nothing stays blocked forever, and an unanswered approval is a denial.

  Background:
    Given a job "j1" with the nodes "n1" and "q1", where "q1" reads "n1"

  @BS-157 @FS-224 @FS-226
  Scenario Outline: At its deadline, a question's expiry action runs
    Given "n1" is blocked on a question with a deadline and the expiry action "<action>"
    When the deadline passes on the test clock, unanswered
    Then <result>

    Examples:
      | action          | result                                              |
      | fail the node   | "n1" is recorded "failed"                             |
      | take default    | a new attempt of "n1" starts reading the default    |
      | cancel subgraph | "n1" and "q1" are recorded "cancelled"                |

  @BS-158 @FS-225
  Scenario Outline: A question's expiry comes from its node or its policy
    Given "n1" declares no question deadline or expiry action
    And the policy of "j1" <declares>
    When "j1" is submitted
    Then "j1" is <result>

    Examples:
      | declares                                             | result                                                 |
      | declares no default for them                         | admitted, its questions taking 3600 seconds and "fail" |
      | declares a default deadline of 600 seconds and fail  | admitted, its questions taking 600 seconds and "fail"  |

  @BS-159 @FS-227
  Scenario: An unanswered approval is denied, whatever the default
    Given "n1" is blocked on an approval question with the expiry action "take default" and a default of allow
    When the deadline passes on the test clock, unanswered
    Then the act is not made
    And the approval is recorded denied

  @BS-160 @FS-228
  Scenario: A deadline that passes while drome is stopped still acts
    Given "n1" is blocked on a question with the expiry action "fail the node"
    And drome is stopped
    And the test clock is advanced past the deadline
    When drome is restarted
    Then the expiry action has run exactly once
