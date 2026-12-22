@area-5.8
Feature: Schedules
  A schedule is another way of submitting; each firing is a job of its own, and a run that did
  not happen is on record.

  Background:
    Given the schedule "s1" fires a job every Monday at 07:00 in the time zone "UTC"

  @BS-209 @FS-289
  Scenario: Each firing is a new job
    Given version 2 of "probe-reads" is published between two firings of "s1"
    When "s1" fires twice
    Then there are 2 jobs with separate logs
    And the second resolved "probe-reads" to version 2

  @BS-210 @FS-290
  Scenario Outline: A time is never implied
    When "owner" declares a schedule firing every Monday at 07:00 <zone>
    Then the schedule is <result>

    Examples:
      | zone                  | result   |
      | with no time zone     | rejected |
      | in the time zone "UTC" | admitted |

  @BS-211 @FS-291
  Scenario Outline: Overlapping runs are handled as declared
    Given "s1" declares the overlap policy "<overlap>"
    And the previous run of "s1" is still going when the next firing is due
    When the next firing is due
    Then <result>

    Examples:
      | overlap | result                                                  |
      | skip    | the new run is skipped                                  |
      | queue   | the new run starts after the previous one ends          |
      | replace | the new run starts, and the previous one starts no new attempt and has its running attempts cancelled |
      | none    | the new run is skipped                                  |

  @BS-212 @FS-292 @FS-293
  Scenario Outline: Missed firings run once within the window, and are recorded
    Given "s1" declares a missed-firing window of 24 hours
    And drome is stopped across 3 firings of "s1"
    When drome is restarted <when>
    Then <runs> run of "s1" starts
    And every firing that did not run is recorded as missed, with why

    Examples:
      | when                                 | runs    |
      | 2 hours after the latest firing      | exactly 1 |
      | 30 hours after the latest firing     | no      |

  @BS-213 @FS-294
  Scenario: A schedule spends within its period
    Given the period cap of "s1" is reached after 2 runs
    When "s1" fires a third time in the same period, and a fourth time in the next one
    Then no job is admitted for the third firing
    And the third firing is recorded as skipped for budget, naming its period
    And a job is admitted for the fourth firing

  @BS-214 @FS-295
  Scenario: An agent's schedule waits for a person, version by version
    Given the schedule "s2" is declared by "sa"
    When its first due time passes
    Then "s2" has not fired
    And after "person-1" approves it, "s2" fires at its next due time
    And after "sa" publishes version 2 of "s2", it does not fire again until "person-1" approves that version

  @BS-215 @FS-296
  Scenario: Suspending a schedule takes effect at once
    Given a run of "s1" is going
    When "owner" suspends "s1"
    Then no firing of "s1" is admitted after "owner" suspends it
    And the running job completes

  @BS-300 @FS-296
  Scenario: Only a person suspends a schedule
    Given a run of "s1" is going
    When "sa" asks to suspend "s1"
    Then the request from "sa" is refused
    And "s1" fires at its next due time
