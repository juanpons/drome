@area-4.5
Feature: Coverage
  An unchecked edge is visible rather than assumed.

  @BS-171 @FS-242
  Scenario: A job reports the strength of the contract on every edge
    Given a job "j1" of three edges whose contracts are schema, invariants and executable
    And "j1" also reads an input from the declared source "ds-public"
    When the report of "j1" is read
    Then it lists all three edges with those strengths
    And it lists the edge from "ds-public" with the strength "none"
