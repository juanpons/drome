@area-5.9
Feature: The owner's approval from the CLI and MCP
  The owner approves what comes from outside the trust boundary from either surface, and sees
  what the approval binds to.

  Background:
    Given the tool "to" is marked by "owner" as from outside the trust boundary
    And the test model "tm" is registered, marked by "owner" as from outside the trust boundary

  @BS-370 @FS-437
  Scenario Outline: The owner approves from the CLI and the MCP server
    When "owner" approves the <kind> "<name>" for "pa" through <surface>
    Then a job in "pa" <using> is admitted
    And the approval record of "<name>" names "owner"

    Examples:
      | kind  | name | surface        | using                    |
      | Tool  | to   | the CLI        | granting "to"            |
      | Model | tm   | the MCP server | with a node on "tm"      |

  @BS-371 @FS-437
  Scenario Outline: Only the owner approves, from either surface
    When "member-1" approves the Tool "to" for "pa" through <surface>
    Then the approval is refused "not-the-owner", and nothing is recorded
    And a job in "pa" granting "to" is rejected

    Examples:
      | surface        |
      | the CLI        |
      | the MCP server |

  @BS-372 @FS-438
  Scenario: An approval naming no version binds to the latest
    Given "owner" has published version 2 of "to"
    When "owner" approves the Tool "to" for "pa" through the CLI, naming no version
    Then the answer names version 2 of "to" and its digest
    And a job in "pa" granting "to" at version 1 is rejected

  @BS-373 @FS-438
  Scenario Outline: An approval naming no project is for the caller's only one
    Given "owner" is a member of <projects>
    When "owner" approves the Tool "to" through the MCP server, naming no project
    Then <outcome>

    Examples:
      | projects                 | outcome                                                     |
      | "default" alone          | the approval is recorded for "default"                      |
      | "default", "pa" and "pb" | the approval is refused "project-required", and nothing is recorded |

  @BS-374 @FS-439
  Scenario: The approvals are read from either surface
    Given "owner" has approved the Tool "to" for "pa" and the Model "tm" for "pb"
    When the approvals are read through the CLI and through the MCP server
    Then both answers list the same 2 approvals, each naming its kind, name, version, digest and project
