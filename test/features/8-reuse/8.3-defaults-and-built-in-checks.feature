@area-8.3
Feature: Defaults and built-in Checks
  What a job does not say is taken from a declared default, or from drome's own where a value is
  safe, and recorded; drome's own Checks need no image.

  Background:
    Given the test model "tm" is registered
    And the check "c1" is registered with a false-positive rate of 0.02, validated for 4 candidates

  @BS-359 @FS-426
  Scenario: A job that names no policy runs under the Policy "default"
    Given the Policy "default" in "shared" allows a width of at most 2, and the Policy "default" in "pa" a width of at most 1
    When a job of "pa" and a job of "pb", each naming no policy and with a node of width 2, are submitted
    Then the job of "pa" is rejected, the reason naming the width
    And the job of "pb" is admitted, its admission recording the Policy "default" of "shared"

  @BS-360 @FS-427
  Scenario: A job that names no Template is made from the Template "default"
    Given the Template "default" in "shared" declares the acceptance contract of "c1" and a budget of 0.50 US dollars and 600 seconds
    When a job declaring its nodes and its result, and nothing else, is submitted
    Then it is admitted with the acceptance contract of "c1" and that budget
    And its admission records the Template "default" of "shared" and its version

  @BS-361 @FS-428
  Scenario: An agent node that names no Role takes from the Role "default"
    Given the Role "default" in "shared" declares the model "tm" and the output contract of "c1"
    When a job whose agent node "n1" declares its task, and nothing else, runs to completion
    Then "n1" ran on "tm", and its output was checked by "c1"
    And its admission records the Role "default" of "shared" and its version

  @BS-362 @FS-429
  Scenario Outline: drome's own defaults where a value is safe
    Given no Policy, Template or Role named "default" is registered
    When a job of one agent node declaring the model "tm" and its task, <budget>, and nothing else, is submitted
    Then <outcome>

    Examples:
      | budget                       | outcome                                                                                                   |
      | with a budget                | it is admitted, recording a question deadline of 3600 seconds with "fail", drome's instructions, "drome/nonempty" as output and acceptance contract, its node as result, and the owner as approver |
      | with no budget               | it is rejected, the reason naming "budget"                                                                |

  @BS-363 @FS-430
  Scenario Outline: The built-in Checks are drome's
    Given a node whose output contract is the Check "<check>" emits <output>
    When its output is checked
    Then the check <result>, recorded as run in "drome"
    And no unit is started for the check

    Examples:
      | check          | output       | result |
      | drome/nonempty | ""           | fails  |
      | drome/nonempty | "  "         | fails  |
      | drome/nonempty | "hi"         | passes |
      | drome/nonempty | "{a"         | passes |
      | drome/json     | "{\"a\": 1}" | passes |
      | drome/json     | "{a"         | fails  |
      | drome/json     | "hi"         | fails  |

  @BS-364 @FS-431
  Scenario Outline: No one declares into the project "drome"
    When the owner declares <declaration>
    Then the declaration is refused, the reason naming "drome" as reserved

    Examples:
      | declaration                 |
      | a Project named "drome"     |
      | the Check "drome/nonempty"  |

  @BS-365 @FS-432
  Scenario Outline: A receipt says when acceptance checked only presence
    Given a job whose acceptance contract is <contract> is discharged
    When the receipt of its result is read
    Then <statement>

    Examples:
      | contract                                | statement                                                    |
      | "drome/nonempty" alone                  | it states that acceptance checked only that the output is present |
      | "drome/nonempty" and "c1"               | it states no such thing                                      |
