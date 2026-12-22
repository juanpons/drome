@area-5.2
Feature: Policy layers
  The base policy bounds the owner's, and the owner's bounds every job.

  @BS-179 @FS-252
  Scenario: Nothing leaves drome but a job's recorded calls
    Given every outbound connection from drome's host is captured
    And the image of the program node of "j1" is not present on the host
    And every attempt of "j1" runs at "full" isolation
    When drome runs idle for an hour and then runs "j1" to completion
    Then every captured connection is a call recorded in the log of "j1"
    And the log of "j1" records the image fetch with the digest fetched

  @BS-180 @FS-253
  Scenario Outline: The base policy cannot be relaxed
    When "owner" submits a policy that would <relax>
    Then the policy is rejected, naming the base rule it breaks

    Examples:
      | relax                                              |
      | make unlabelled artifacts public                   |
      | remove the reserved risk class "delete"            |
      | allow an outbound connection outside any task      |

  @BS-181 @FS-254 @FS-255
  Scenario: A policy change is atomic, recorded, and does not touch a running attempt
    Given attempts of "j1" start continuously, and one of them is running
    When "owner" changes three limits of the policy of "j1" at once
    Then every attempt records either the old policy version or the new, never a mix
    And the log names "owner" as the change's author
    And the running attempt's calls all record the version it started under

  @BS-274 @FS-256
  Scenario: Each layer's mode governs changes to that layer
    Given the owner policy of "j1" declares follow and its project policy declares pinned
    And "owner" changes both while "j1" runs
    When a new attempt of "j1" starts
    Then that attempt records the new owner policy version
    And it records the project policy version "j1" was admitted under

  @BS-182 @FS-256 @FS-257
  Scenario Outline: A policy says how its changes reach running jobs, and follows by default
    Given the policy of "j1" declares <mode>
    And "owner" changes the policy while "j1" runs
    When a new attempt of "j1" starts
    Then that attempt records the <version> policy version

    Examples:
      | mode            | version  |
      | follow          | new      |
      | pinned          | admitted |
      | no mode at all  | new      |
