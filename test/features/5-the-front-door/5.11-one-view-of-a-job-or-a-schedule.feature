@area-5.11
Feature: One view of a job or a schedule
  Every surface reads a job, or a schedule, through one view, whose parts answer as drome's reads
  of them do.

  Background:
    Given "j1" is discharged

  @BS-422 @FS-476
  Scenario Outline: One view reads each part of a job
    When "owner" views "<part>" of "j1" through <surface>
    Then the answer equals drome's read of "<part>" of "j1"

    Examples:
      | part   | surface            |
      | state  | the MCP server     |
      | status | the CLI            |
      | result | the Python library |
      | report | the MCP server     |
      | log    | the CLI            |
      | log    | the Python library |

  @BS-423 @FS-476
  Scenario Outline: A view with nothing shown holds every part
    When "owner" views "j1" through <surface>, showing nothing
    Then the answer holds "state", "status", "result", "report" and "log", each equal to drome's read of that part of "j1"

    Examples:
      | surface            |
      | the MCP server     |
      | the CLI            |
      | the Python library |

  @BS-424 @FS-477
  Scenario Outline: A part keeps its refusal
    Given "j2" is running
    When "owner" views "result" of "j2" through <surface>, and then views "j2" showing nothing
    Then the first is refused "not-finished"
    And in the second "result" holds the refusal "not-finished", and "state", "status", "report" and "log" are answered

    Examples:
      | surface            |
      | the MCP server     |
      | the CLI            |
      | the Python library |

  @BS-425 @FS-478
  Scenario Outline: A view names a job or a schedule, and what it may take
    Given the schedule "s1" fires a job every Monday at 07:00 in the time zone "UTC"
    When "owner" views <what> through <surface>
    Then the view is refused "<reason>"
    And drome's API received none of them

    Examples:
      | what                              | surface            | reason          |
      | neither a job nor a schedule      | the CLI            | job-or-schedule |
      | both "j1" and the schedule "s1"   | the MCP server     | job-or-schedule |
      | "nothing" of "j1"                 | the Python library | bad-show        |
      | "status" of the schedule "s1"     | the MCP server     | bad-show        |
      | "log" of "j1", following          | the CLI            | bad-follow      |
      | "j1", waiting 5 seconds           | the Python library | bad-wait        |

  @BS-426 @FS-479
  Scenario: The old reads are gone, and the receipt is read through the artifact
    When the MCP server's tools, the CLI's usage text and the Python library's methods are listed
    Then each has "view" and "artifact", and none has "job", "log", "status", "result", "report", "receipt" or "subscribe"
    And the receipt of the result of "j1", read through the artifact on each surface, equals drome's receipt of it

  @BS-427 @FS-480
  Scenario Outline: A job's status is followed through the view
    Given "j3" has the nodes "n1" and "n2", run one after the other
    When "owner" follows the status of "j3" through <surface> from its admission
    Then one message comes for each change of a node's state, in order, and the follow ends once the job has an outcome

    Examples:
      | surface            |
      | the CLI            |
      | the Python library |
