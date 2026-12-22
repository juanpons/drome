@area-2.2
Feature: Edges and readiness
  Ordering comes from data and nothing else: an edge is a data dependency, not an instruction
  to run afterwards.

  Background:
    Given a job "j1" with the nodes "p1" and "n1"

  @BS-82 @FS-131
  Scenario: An edge to nothing is rejected
    Given "n1" declares an input naming the node "absent"
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-83 @FS-132
  Scenario: An edge whose types do not match is rejected
    Given the output contract of "p1" is the schema {"type": "object"}
    And "n1" declares an input of type "string" naming the output of "p1"
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-84 @FS-133
  Scenario Outline: A cycle is rejected
    Given the nodes of "j1" declare <cycle>
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

    Examples:
      | cycle                                        |
      | "p1" and "n1" each reading the other's output |
      | a chain of three nodes closing on itself      |

  @BS-85 @FS-134
  Scenario: A consumer waits for its input to be published
    Given "n1" declares the output of "p1" as an input
    And the contract check of the output of "p1" is held open
    When "j1" runs
    Then no attempt of "n1" starts while the output of "p1" is unpublished
    And an attempt of "n1" starts after it is published

  @BS-86 @FS-135
  Scenario: Independent nodes run at the same time
    Given "p1" and "n1" are program nodes that read nothing of each other's
    And each ends only when the test releases it
    When "j1" runs
    Then "p1" and "n1" are running at the same time

  @BS-87 @FS-136
  Scenario: A blocked node does not stop an independent one
    Given "p1" is an effect node blocked on an approval that is never answered
    And "n1" reads nothing of "p1"
    When "j1" runs
    Then "n1" runs to completion while "p1" is blocked
