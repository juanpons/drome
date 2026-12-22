@area-8.2
Feature: Templates
  A job of one class of task names its Template and supplies its parameters; drome checks them,
  pins the Template, and records the job it made.

  Background:
    Given the Template "price-survey" is registered at version 1, with a string parameter "spec" and a number parameter "cap", a task reading "price the servers in ${spec}" and a cost cap of "${cap}"

  @BS-328 @FS-395
  Scenario: A job may be a Template with its parameters
    When a job naming "price-survey" with "spec" "srv-1" and "cap" 2, and declaring its own policy, is submitted
    Then the job is admitted, its task reading "price the servers in srv-1"
    And its cost cap is 2, and its policy is the job's own

  @BS-329 @FS-396
  Scenario Outline: Parameters are checked at admission
    When a job naming <template> with <params> is submitted
    Then the job is rejected, the reason naming the parameter "<named>"

    Examples:
      | template                                         | params                                  | named |
      | "price-survey"                                   | only "cap" 2                            | spec  |
      | "price-survey"                                   | "spec" "srv-1", "cap" 2 and "cores" 8   | cores |
      | "price-survey"                                   | "spec" "srv-1" and "cap" "two"          | cap   |
      | a Template placing the number "cap" in its task  | "spec" "srv-1" and "cap" 2              | cap   |

  @BS-330 @FS-397
  Scenario: A Template is pinned at admission, and the job says which
    Given a job naming "price-survey" without a version, with "spec" "srv-1" and "cap" 2, has been admitted
    When "price-survey" is registered at version 2, with a task reading "survey ${spec} again"
    Then the job's admission names "price-survey@1", its parameters and the job as resolved
    And the job's task reads "price the servers in srv-1"

  @BS-331 @FS-398
  Scenario: A schedule's firing resolves its Template again
    Given the schedule "ps1" fires a job naming "price-survey" without a version, with "spec" "srv-1" and "cap" 2
    When "ps1" fires, "price-survey" is registered at version 2 with a task reading "survey ${spec} again", and "ps1" fires again
    Then the first job is made from "price-survey@1" and the second from "price-survey@2"

  @BS-332 @FS-399
  Scenario Outline: Only those permitted write a Template
    When <declarer> submits a new version of the Template "price-survey"
    Then the Template is <outcome>

    Examples:
      | declarer                                  | outcome    |
      | the owner                                 | registered |
      | a member permitted to declare Templates   | registered |
      | the scheduling agent                      | refused    |
