@area-7.12
Feature: A Check answers on its GPU
  A Check that declares a run-time limit runs to it, and a run-time limit alone needs no
  resource wait.

  @BS-717 @FS-737
  Scenario Outline: A Check's declared run-time limit replaces the 600 seconds
    Given the Check "slow" declares <limit>, and its program <program>
    When "slow" runs on an output and <time> seconds pass on the test clock
    Then the result of "slow" is <result>

    Examples:
      | limit                           | program                 | time | result                                                 |
      | a run-time limit of 900 seconds | exits 0 after 5 seconds | 700  | "pass"                                                 |
      | a run-time limit of 900 seconds | never exits             | 900  | "error", naming its limit of 900 s, its unit removed   |
      | no resources                    | never exits             | 600  | "error", naming the limit of 600 s, its unit removed   |

  @BS-722 @FS-338
  Scenario Outline: A run-time limit alone needs no resource wait
    Given a policy that declares no resource wait
    When "owner" applies under it a job whose program node declares <resources>
    Then the job is <outcome>

    Examples:
      | resources                                      | outcome                                    |
      | a run-time limit of 60 seconds                 | admitted                                   |
      | a run-time limit of 60 seconds and 1 processor | rejected, naming "no-resource-wait"        |
