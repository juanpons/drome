@area-5.6
Feature: The receipt
  Every artifact that leaves drome leaves with what established it, and with what was not
  checked.

  Background:
    Given "j1" is discharged

  @BS-202 @FS-280
  Scenario: A delivered result carries its receipt on every surface
    When the result of "j1" is fetched through the MCP server, the CLI and the Python library
    Then each comes with a receipt whose subject is the result's digest
    And each receipt states the outcome "accepted"

  @BS-279 @FS-280
  Scenario: An abandoned job's sample carries a receipt saying so
    Given "j2" is abandoned, having delivered its best result
    When the receipt of that artifact is read
    Then it states the outcome "not accepted"

  @BS-203 @FS-281 @FS-283
  Scenario: A receipt names the checks and what stood behind the result
    When the receipt of the result of "j1" is read
    Then it lists every check behind the result with its version and result, matching lineage
    And it records the attempts behind each fanned-out step, the spend in tokens, money and time, and each step's model and serving configuration, matching the log

  @BS-204 @FS-282
  Scenario: A receipt names what was not checked
    Given the lineage of the result of "j1" reads one input from the declared source "ds-public" and passes one check with no measured false-positive rate
    When the receipt of the result of "j1" is read
    Then it names that input and that check as not checked

  @BS-205 @FS-284
  Scenario: A receipt carries the result's labels
    Given the result of "j1" is private to "p-4711"
    When a declarer not allowed "p-4711" asks for the receipt
    Then the request is refused
    And the receipt is labelled private to "p-4711"

  @BS-449 @FS-283
  Scenario: After an escalation, a receipt names the model that made the result
    Given "j2" is discharged, its one agent node "n2" declared on the test model "m1" with the escalation pool "m1" and "m2", having failed its first attempt on "m1" with class "capability" and succeeded on "m2"
    When the receipt of the result of "j2" is read
    Then the step of "n2" in it counts 2 attempts and names the model "m2"
