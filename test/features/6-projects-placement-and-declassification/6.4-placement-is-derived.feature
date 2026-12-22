@area-6.4
Feature: Placement is derived
  drome never offers a placement the labels forbid, so it never has to refuse one it chose.

  @BS-230 @FS-311 @FS-102
  Scenario: Escalation stays local for private work, and then asks a person
    Given "n1" reads content private to "p-4711" and declares the escalation pool "ml", served locally, and "mr", served remotely
    And the policy allows private content only on locally served models
    And "ml" fails "n1" with class "capability"
    When drome chooses what to do next
    Then no attempt of "n1" starts on "mr"
    And "n1" is blocked with exactly 1 open question, addressed to a person

  @BS-281 @FS-312
  Scenario: A node with no allowed placement never starts
    Given "n1" reads content private to "p-4711" and every model it may use is served remotely
    And the policy allows private content only on locally served models
    When "j1" runs
    Then no attempt of "n1" exists
    And "n1" is blocked with exactly 1 open question, addressed to a person
