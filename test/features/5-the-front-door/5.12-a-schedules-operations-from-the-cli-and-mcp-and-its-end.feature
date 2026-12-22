@area-5.12
Feature: A Schedule's operations from the CLI and MCP, and its end
  Every operation of a schedule is on every surface, named alike, and a cancelled schedule fires
  no more.

  Background:
    Given the schedule "s1" fires a job every Monday at 07:00 in the time zone "UTC"

  @BS-428 @FS-481
  Scenario Outline: A schedule is read through the view
    Given "s1" has fired 3 times
    When "owner" views the schedule "s1" through <surface>, and again after firing 2
    Then the first answer equals drome's read of "s1"
    And the second holds firing 3 alone, with the same versions and state

    Examples:
      | surface            |
      | the MCP server     |
      | the CLI            |
      | the Python library |

  @BS-429 @FS-481
  Scenario Outline: A view of a schedule waits for its next firing
    Given "s1" has fired 3 times
    When "owner" views the schedule "s1" through <surface> after firing 3, waiting <seconds> seconds, and <then>
    Then <answer>

    Examples:
      | surface            | seconds | then                 | answer                                                        |
      | the MCP server     | 60      | "s1" fires           | the view answers within 5 seconds of the firing, holding firing 4 |
      | the CLI            | 2       | nothing fires        | the view answers after at least 2 seconds, holding no firing  |

  @BS-430 @FS-482
  Scenario Outline: A schedule is fired, suspended and resumed from every surface
    Given the schedule "s3" has a manual trigger
    When "owner" fires "s3", suspends it, fires it, resumes it and fires it, through <surface>
    And "owner" fires "s1" through <surface>
    Then the firings of "s3" are recorded "ran", "skipped" for "suspended", and "ran"
    And no job is admitted for the second firing of "s3"
    And firing "s1" is refused "not-manual"

    Examples:
      | surface            |
      | the MCP server     |
      | the CLI            |
      | the Python library |

  @BS-431 @FS-483
  Scenario: Cancelling a schedule ends it
    Given "s1" declares the overlap policy "queue"
    And a run of "s1" is going, with a firing queued behind it
    When "owner" cancels the schedule "s1"
    And two due times of "s1" pass, and drome is restarted across a third
    Then the queued firing is recorded as skipped for "cancelled"
    And no firing of "s1" is recorded after its cancellation
    And the running job completes
    And the read of "s1" answers "cancelled", naming "owner"

  @BS-432 @FS-483
  Scenario Outline: A cancelled schedule refuses its operations
    Given "owner" has cancelled the schedule "s1"
    When "owner" asks to <operation> "s1"
    Then the request is refused "cancelled"

    Examples:
      | operation      |
      | fire           |
      | suspend        |
      | resume         |
      | approve        |
      | cancel         |

  @BS-433 @FS-484
  Scenario: A cancelled schedule's name is used once
    Given "owner" has cancelled the schedule "s1"
    When "owner" applies version 2 of "s1"
    Then the schedule is refused with a reason naming "/metadata/name" and "cancelled"
    And the read of "s1" lists version 1 alone and answers "cancelled"
    And no firing of "s1" follows

  @BS-434 @FS-485
  Scenario Outline: Only a person of its project cancels a schedule
    When "<caller>" asks to cancel the schedule "s1"
    Then the request from "<caller>" is refused "<reason>"
    And "s1" fires at its next due time

    Examples:
      | caller   | reason        |
      | sa       | not-a-person  |
      | member-1 | other-project |

  @BS-435 @FS-486
  Scenario Outline: One cancel takes a job or a schedule
    Given "j2" is running
    When "owner" cancels <what> through <surface>
    Then <outcome>

    Examples:
      | what                              | surface            | outcome                                                              |
      | the job "j2"                      | the MCP server     | "j2" ends "cancelled"                                                |
      | the schedule "s1"                 | the CLI            | the read of "s1" answers "cancelled"                                 |
      | neither a job nor a schedule      | the Python library | the cancel is refused "job-or-schedule", and drome's API received none of it |
      | both "j2" and the schedule "s1"   | the MCP server     | the cancel is refused "job-or-schedule", and drome's API received none of it |

  @BS-506 @FS-486
  Scenario Outline: A job that has an outcome is not cancelled
    Given "j1" is <ended>
    When "owner" cancels the job "j1" through <surface>
    Then the cancel is refused "finished"
    And the log of "j1" gains no record, and the state of "j1" still reads "<state>"

    Examples:
      | ended                     | surface            | state      |
      | discharged                | the MCP server     | discharged |
      | abandoned at its deadline | the CLI            | abandoned  |
      | failed                    | the Python library | failed     |

  @BS-436 @FS-487
  Scenario Outline: The owner approves a schedule's version from every surface
    Given the schedule "s2" is declared by "sa", with versions 1 and 2
    And the tool "to" is marked by "owner" as from outside the trust boundary, and approved by "owner" for "default"
    When "owner" approves the Schedule "s2" through <surface>, naming no version
    And "owner" lists the approvals through <surface>
    Then the answer names version 2 of "s2" and its digest
    And "s2" fires at its next due time
    And the list holds the approval of "s2" with the kind "Schedule", version 2 and its digest, and that of "to" with the kind "Tool"

    Examples:
      | surface            |
      | the MCP server     |
      | the CLI            |
      | the Python library |

  @BS-437 @FS-488
  Scenario: The three surfaces name a schedule's operations alike
    When the MCP server's tools, the CLI's usage text and the Python library's methods are listed
    Then each has "view", "fire", "suspend", "resume", "cancel", "approve" and "approvals"
    And the Python library has none of "schedule", "suspend_schedule", "resume_schedule", "approve_schedule", "approve_outside" or "outside_approvals"
