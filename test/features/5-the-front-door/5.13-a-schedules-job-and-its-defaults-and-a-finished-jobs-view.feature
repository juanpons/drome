@area-5.13
Feature: A Schedule's job and its defaults, and a finished job's view
  A schedule's job is completed by drome's defaults as a job is, and a job that has ended says how,
  whenever it is read.

  @BS-438 @FS-489
  Scenario Outline: A schedule's job is checked as its defaults complete it
    Given no Policy, Template or Role named "default" is registered
    When "owner" applies a schedule with a manual trigger whose job is one agent node declaring the model "tm" and its task, <budget>, and nothing else
    Then <outcome>

    Examples:
      | budget         | outcome                                                                                       |
      | with a budget  | it is registered, its version's digest that of the declaration as applied                    |
      | with no budget | it is refused, the reason naming "/spec/job/budget"                                           |

  @BS-439 @FS-490
  Scenario: Each firing completes its job with the defaults current then
    Given no Policy, Template or Role named "default" is registered
    And the schedule "s5" is registered
    When "s5" fires, the Role "default" in "shared" is registered declaring the output contract of "c1", and "s5" fires again
    Then the first job's "n1" had its output checked by "drome/nonempty", and the second job's by "c1"
    And the second job's admission records the Role "default" of "shared" and its version
    And "s5" has 1 version

  @BS-440 @FS-491
  Scenario Outline: A cancelled job's result is answered
    Given "j2" is running
    And "owner" has cancelled "j2"
    When "owner" views "result" of "j2" through <surface>, and then views "j2" showing nothing
    Then the first answers the state "cancelled", no artifact, and "cancelled" naming "owner" and the time of the cancellation
    And the first equals drome's read of "result" of "j2"
    And in the second "result" holds the first answer

    Examples:
      | surface            |
      | the MCP server     |
      | the CLI            |
      | the Python library |

  @BS-441 @FS-492
  Scenario Outline: Following a finished job answers its outcome
    Given "j4" is <ended>
    When "owner" follows the status of "j4" through <surface>
    Then one message comes, naming the outcome "<outcome>" with <detail>, and <text>, and the follow ends

    Examples:
      | ended                                    | surface            | outcome   | detail                                                               | text                                                   |
      | discharged                               | drome's API        | completed | nothing                                                              | the text "completed"                                   |
      | failed, "n1" failing with class "policy" | the CLI            | failed    | the error "n1: policy: " followed by the reason its result's failure gives, which is not a digest | the text "finished with error " followed by that error |
      | abandoned at its deadline                | the Python library | abandoned | the reason "deadline"                                                | the text "abandoned: deadline"                         |
      | cancelled                                | the CLI            | cancelled | nothing                                                              | the text "cancelled"                                   |
