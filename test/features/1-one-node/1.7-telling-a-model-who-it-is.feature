@area-1.7
Feature: Telling a model who it is
  Every request tells the model its drome alias, the Model's name as the owner gave it; a
  member of a conversation is also told the other members of its job.

  Background:
    Given the test model "tm" is registered, asking its endpoint for the model "openai/gpt-oss-20b"

  @BS-387 @FS-450 @FS-416
  Scenario: A step request names its Model, after the cache marker and before the instructions
    Given a job "j1" with one node "n1"
    And "n1" is a derivation node with the model "tm"
    And "n1" has instructions with marker "M-I", the skill "sk" with marker "M-S" and a task with marker "M-T"
    When the job holding "n1" runs to completion
    Then the system message of every request "tm" received holds the cache marker, then the line "drome: your drome alias is tm", then marker "M-I", then marker "M-S"

  @BS-388 @FS-450
  Scenario: A summary request names its Model
    Given a job "j1" with one node "n1"
    And the tool "probe-reads" of class "reads" is registered
    And "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And "n1" declares a context budget of 8000 tokens
    And "tm" responds with 6 calls to "probe-reads", each response also holding 2000 tokens of text, and then a final answer
    When "n1" runs to completion
    Then "tm" received at least one summary request
    And the system message of every request "tm" received holds the line "drome: your drome alias is tm", after the cache marker and before anything else

  @BS-389 @FS-450
  Scenario: A judge's request names its Model
    Given a job "j1" with the node "w1" of width 3 and its fuse "f1"
    And the test model "tj" is registered, asking its endpoint for the model "judge/ranker:v2"
    And "f1" declares the check "chk-schema", validated for 4 candidates, and the judge "tj"
    And each attempt of "w1" publishes a candidate with its own marker
    And "chk-schema" passes every candidate
    When "f1" runs to completion
    Then the system message of every request "tj" received holds the line "drome: your drome alias is tj", after the cache marker and before anything else

  @BS-390 @FS-451
  Scenario: A member's step request names the other members, last in the system message
    Given the Conversation "c1" is registered in "default", labelled internal, no use restriction, trusted
    And the test model "m1" is registered
    And the job "j1" holds "n1" on "tm" and "n3" on "m1", both joining "c1", and "n2", joining nothing
    And "n1" has instructions with marker "M-I", the skill "sk" with marker "M-S" and a task with marker "M-T"
    When the job "j1" runs to completion
    Then the system message of every step request of "n1" ends with the line "drome: in the agora c1 the other members are [m1]"
    And the system message of every step request of "n3" ends with the line "drome: in the agora c1 the other members are [tm]"
    And no request of "n2" holds a line beginning "drome: in the agora"

  @BS-391 @FS-451
  Scenario: A member alone in its job is told the others are not yet known
    Given the Conversation "c1" is registered in "default", labelled internal, no use restriction, trusted
    And the job "j1" holds "n1", joining "c1", and "n2", joining nothing
    When the job "j1" runs to completion
    Then the system message of every step request of "n1" ends with the line "drome: in the agora c1 the other members are not yet known"
