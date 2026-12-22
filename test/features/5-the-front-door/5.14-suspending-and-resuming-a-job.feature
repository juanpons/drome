@area-5.14
Feature: Suspending and resuming a job
  A suspended job starts no attempt until it is resumed; what runs finishes, and its questions
  and its deadline go on, unless a new deadline is set.

  @BS-442 @FS-493
  Scenario: A suspended job starts no attempt
    Given "j3" has the nodes "n1" and "n2", run one after the other
    And "n1" is running
    When "owner" suspends "j3", "n1" finishes, and "owner" resumes "j3"
    Then the attempt of "n1" ends "success" and publishes while "j3" is suspended
    And no attempt of "n2" starts before "j3" is resumed, and one starts after

  @BS-443 @FS-494
  Scenario Outline: A retry and an answer's attempt wait for the resumption
    Given "n1" is running in "j1"
    When "owner" suspends "j1", <event>, and "owner" resumes "j1"
    Then no next attempt of "n1" starts while "j1" is suspended, and one starts after

    Examples:
      | event                                                               |
      | the attempt of "n1" fails with class "transient"                    |
      | the attempt of "n1" asks a question, and "owner" answers it         |

  @BS-444 @FS-495
  Scenario: A suspended job's questions stay open, and expire
    Given "n1" has an open question with a deadline of 600 seconds and the expiry action "fail"
    When "owner" suspends "j1", and 600 seconds pass on the test clock
    Then the question is recorded expired and "n1" fails, while "j1" is suspended

  @BS-445 @FS-496
  Scenario Outline: A suspended job's deadline keeps running, and can be set again
    Given "j1" has a deadline of 60 seconds and work that outlasts it
    When "owner" <acts>
    Then "j1" is recorded "abandoned" with the reason "deadline" at <at> seconds after its admission, and not before
    And <recorded>

    Examples:
      | acts                                                                                                          | at  | recorded                                                          |
      | suspends "j1" after 10 seconds, and 60 seconds pass on the test clock                                         | 60  | "j1" is still suspended when it is abandoned                      |
      | suspends "j1" after 10 seconds with a new deadline of 200 seconds, 100 seconds pass, and "owner" resumes "j1" | 210 | the "suspended" record of "j1" names the new deadline and "owner" |
      | suspends "j1" after 10 seconds, and resumes it after 40 seconds with a new deadline of 30 seconds             | 70  | the "resumed" record of "j1" names the new deadline and "owner"   |

  @BS-446 @FS-497
  Scenario: A suspension is recorded, shown and counted
    Given "n1" is running in "j1"
    When "owner" suspends "j1", 30 seconds pass on the test clock, "owner" resumes "j1", and "j1" is discharged
    Then the log of "j1" holds one "suspended" and one "resumed" record, each naming "owner"
    And the state and the status of "j1" read while it was suspended named "suspended", with "owner" and its time, and after it did not
    And the report of "j1" counts at least 30 seconds waiting, 30 of them suspended

  @BS-447 @FS-498
  Scenario Outline: A job is suspended and resumed from every surface
    Given "j2" is running
    And "j1" is discharged
    And the schedule "s1" fires a job every Monday at 07:00 in the time zone "UTC"
    When "owner", through <surface>, suspends "j2", suspends it again, resumes it, resumes it again, suspends "j1", suspends naming neither a job nor a schedule, and suspends "s1" with a new deadline of 60 seconds
    Then the four answers for "j2" are "suspended" changed, unchanged, "running" changed, and unchanged
    And suspending "j1" is refused "finished"
    And the last two are refused "job-or-schedule" and "bad-deadline", and drome's API received neither

    Examples:
      | surface            |
      | the MCP server     |
      | the CLI            |
      | the Python library |

  @BS-450 @FS-497
  Scenario: A job never suspended counts no time suspended
    Given "n1" is running in "j1"
    When "j1" is discharged, never suspended
    Then the report of "j1" counts 0 seconds suspended, written in its body with no minus sign
