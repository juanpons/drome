@area-1.17
Feature: Retrying a capability failure on the same model
  A node declaring capability retries is retried on the same model after a capability failure,
  each retry told why the last failed, before escalating through its pool or asking a person, up
  to what its policy allows.

  @BS-676 @FS-695
  Scenario Outline: A capability failure is retried on the same model, per model, before escalating or asking
    Given "n1" is a derivation node with the tool "probe-reads" and the model "m1"
    And "n1" declares <retries> capability retries and <pool>
    And the policy of "j1" allows 2 capability retries and escalation to "m1" and "m2"
    And <failures>
    When "n1" runs
    Then the attempts of "n1" ran on <models>, in that order
    And <after>

    Examples:
      | retries | pool                              | failures                                                                   | models                 | after                                                   |
      | 2       | no escalation pool                | "m1" fails its contract twice and then passes                              | "m1", "m1", "m1"       | "n1" succeeded, and no question was raised              |
      | 1       | the escalation pool "m1" and "m2" | "m1" fails its contract every time, and "m2" fails it once and then passes | "m1", "m1", "m2", "m2" | "n1" succeeded, and no question was raised              |
      | 1       | no escalation pool                | "m1" ends every attempt with its own "end" of class "capability"           | "m1", "m1"             | "n1" has exactly 1 open question, addressed to a person |

  @BS-677 @FS-696
  Scenario: A capability retry is told why, though the node does not declare seeFailure
    Given "n1" is a derivation node with the tool "probe-reads" and the model "m1"
    And "n1" declares 1 capability retry and seeFailure false
    And "m1" fails its contract once, with the marker "M-WHY" in the check's reason, and then passes
    When "n1" runs
    Then the first request of the second attempt of "n1" carries the class "capability" and "M-WHY"

  @BS-678 @FS-697
  Scenario Outline: A declaration may not exceed the policy's capability retries
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And <policy>
    And "n1" declares <retries> capability retries
    When "j1" is submitted
    Then "j1" is <result>

    Examples:
      | policy                                         | retries | result                                  |
      | the policy of "j1" allows 3 capability retries | 3       | admitted                                |
      | the policy of "j1" allows 3 capability retries | 4       | rejected, naming "maxCapabilityRetries" |
      | "j1" runs under the base policy                | 2       | admitted                                |
      | "j1" runs under the base policy                | 3       | rejected, naming "maxCapabilityRetries" |
