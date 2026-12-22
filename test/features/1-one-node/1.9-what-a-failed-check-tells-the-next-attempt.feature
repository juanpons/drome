@area-1.9
Feature: What a failed check tells the next attempt
  When a node declares seeFailure, the next attempt reads what the check its output failed
  wrote, cut to 4000 bytes, after the failure's line.

  Background:
    Given a job "j1" with one node "n1"
    And the tools "probe-reads" of class "reads" and "probe-acts" of class "acts" are registered
    And the test models "tm", "m1", "m2" and "m3" are registered
    And the current attempt of "n1" is "a1"

  @BS-451 @FS-499
  Scenario Outline: A failed check's output reaches the next attempt
    Given "n1" is a derivation node with the tool "probe-reads" and the model "m1"
    And "n1" declares the escalation pool "m1" and "m2"
    And the policy of "j1" allows escalation to "m1" and "m2"
    And "n1" declares "seeFailure: <see>"
    And the output contract of "n1" is a Check that fails every output and writes <written>
    When "a1" emits an output and drome starts the next attempt of "n1"
    Then the first request of that attempt <holds>

    Examples:
      | see   | written                                 | holds                                                                                     |
      | true  | "M-D"                                   | contains "M-D"                                                                            |
      | false | "M-D"                                   | does not contain "M-D"                                                                    |
      | true  | 10000 bytes ending in "M-END"           | contains the first 4000 bytes written, a line naming 10000 bytes, and not "M-END"          |
      | false | 10000 bytes ending in "M-END"           | contains neither the first 100 bytes written nor "M-END"                                  |
