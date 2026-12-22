@area-7.13
Feature: A unit that stands at its memory limit
  drome asks the session, then the owner, about a running attempt whose unit stands at its
  memory limit, ends the attempt on the response "end", and records the unit's memory when an
  attempt is stopped at its run-time limit.

  @BS-718 @FS-738
  Scenario: A running attempt whose unit stands at its memory limit raises one question
    Given "t1" is a program node declaring 1 GiB of memory, and "t1" is running
    When drome reads the unit of "t1" as standing at its limit for 60 seconds
    Then "t1" has exactly 1 open question, naming 1024 MiB and 60 seconds, with the options "wait" and "end"
    And the question is offered to "session"
    And the session's read of the requests holds its entry
    And the attempt of "t1" is still running, and "t1" is not blocked
    And after 120 seconds more "t1" still has exactly 1 open question

  @BS-719 @FS-739
  Scenario Outline: The response to a unit at its memory limit ends the attempt or leaves it
    Given "t1" is a program node declaring 1 GiB of memory, and "t1" is running
    And drome reads the unit of "t1" as standing at its limit for 60 seconds
    When the session responds to the request of "t1" with "<response>"
    And drome reads the unit of "t1" as standing at its limit for 120 seconds more
    Then <outcome>

    Examples:
      | response | outcome                                                                                                              |
      | end      | the attempt of "t1" is recorded failed with class "budget", its reason beginning "memory", its unit removed, and "t1" is blocked |
      | wait     | the attempt of "t1" is still running, and "t1" has no open question                                                  |

  @BS-720 @FS-740
  Scenario: A unit that fills its limit with file cache raises no question
    Given "t1" is a program node declaring 1 GiB of memory, and "t1" is running
    When drome reads the unit of "t1" as at its limit with half of it file cache for 120 seconds
    Then "t1" has no open question
    And the attempt of "t1" is still running, and "t1" is not blocked

  @BS-721 @FS-741
  Scenario Outline: An attempt stopped at its run-time limit records its unit's memory
    Given "t1" is a program node declaring 1 GiB of memory and a run-time limit of 300 seconds, and "t1" is running
    And <memory>
    When 300 seconds have passed on the test clock since "t1" started
    Then the attempt of "t1" is recorded failed with class "budget" at its run-time limit, its "memory" giving "limitMiB" 1024 and "atLimit" <at limit>
    And the question "t1" then raises says the same

    Examples:
      | memory                                                                                                  | at limit |
      | from 200 seconds on drome reads the unit of "t1" as standing at its limit, and its question is answered "wait" | true     |
      | drome never reads the unit of "t1" as at its limit                                                      | false    |
