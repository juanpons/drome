@area-5.17
Feature: A skill for creating a job
  drome serves a session the instructions for making, running and following a job, the same bytes
  on every surface, and the reads of what a project holds that those instructions need.

  @BS-469 @FS-512
  Scenario: The skill's files are the same bytes on every surface
    When the client skill "drome-create-job" is read through the API, through "drome skill get" and through the MCP server's resources
    Then its entry names "skill://drome-create-job/SKILL.md" and the files "SKILL.md", "planning.md", "programs.md", "recovery.md" and "tools-and-datasets.md"
    And the three surfaces give the same bytes for each file
    And each file's SHA-256 digest and size are the entry's
    And its "SKILL.md" starts with a YAML frontmatter block whose "name" is "drome-create-job"
    And the frontmatter's "description" has 1 to 1024 characters
    And the entry's frontmatter equals the parsed block, field by field

  @BS-470 @FS-512
  Scenario: The MCP server offers both client skills
    When an MCP client starts "drome mcp" and initializes
    Then its instructions name "skill://drome-add-model/SKILL.md" and "skill://drome-create-job/SKILL.md"
    And "resources/list" lists "skill://drome-add-model/SKILL.md" and "skill://drome-create-job/SKILL.md" as "text/markdown"
    And the tool "skills" answers the entries of "drome-add-model" and "drome-create-job" the API gives

  @BS-471 @FS-513
  Scenario: The skill names only what this drome has
    When the client skill "drome-create-job" is read through the API
    Then the tools its "What this skill uses" lists include "objects", "object", "hosts", "apply", "dataset_import", "view", "artifact", "requests", "response", "messages", "join" and "post"
    And every tool it lists is in the MCP server's tool list
    And every command it lists, and every "drome" command in the text of each of its files, is in the CLI's usage text

  @BS-472 @FS-514
  Scenario: The skill asks before it runs a job, and speaks only the person's words
    When the client skill "drome-create-job" is read through the API
    Then its text under "Before it runs" contains "drome/jobs/", "costCapUsd" and "deadlineSeconds"
    And its text under "Before it runs" holds a line with "apply" and "yes"
    And its text under "While it runs" contains "view", "requests", "messages", "tag", "response" and "post"
    And its text under "While it runs" holds the sentence "Use as owner only when the owner has said so in chat."
    And its text under "While it runs" holds the sentence "With as owner, post only the owner's own words, unchanged."
    And its text under "At the outcome" contains "view" and "artifact"

  @BS-473 @FS-515
  Scenario Outline: A member lists what the project holds
    Given "pa" holds the Model "tm" at versions 1 and 2 and the Check "c1"
    And "owner" has set the Secret "k" in "pa"
    And "shared" holds the Model "tm-shared"
    And "pb" holds the Model "tm-b"
    And "member-1" is a member of "pa" alone
    When "member-1" lists the objects through <surface>
    Then the answer holds "tm" at version 2 of "pa", "c1" and "k" of "pa", "tm-shared" of "shared" and the Check "nonempty" of "drome", and nothing of "pb"
    And each entry holds exactly "kind", "name", "project" and "version", ordered by kind, then name, then project
    And the answer does not contain the value of "k"
    And the answer equals the API's answer to the same list

    Examples:
      | surface            |
      | the API            |
      | the CLI            |
      | the MCP server     |
      | the Python library |

  @BS-474 @FS-515
  Scenario Outline: A list of one kind
    Given "pa" holds the Model "tm" at versions 1 and 2 and the Check "c1"
    And "shared" holds the Model "tm-shared"
    And "member-1" is a member of "pa" alone
    When "member-1" lists the objects of the kind "Model" through <surface>
    Then every entry of the answer is a Model
    And the answer holds "tm" of "pa" and "tm-shared" of "shared"

    Examples:
      | surface            |
      | the API            |
      | the CLI            |
      | the MCP server     |
      | the Python library |

  @BS-475 @FS-516
  Scenario Outline: A list reads a project its caller may read
    Given "pa" holds the Model "tm" at versions 1 and 2 and the Check "c1"
    And "owner" is a member of "default", "pa" and "pb"
    And "member-1" is a member of "pa" alone
    When "<who>" lists the objects through the MCP server, <naming>
    Then <outcome>

    Examples:
      | who      | naming                   | outcome                                             |
      | owner    | naming no project        | the list is refused "project-required", with no entry |
      | member-1 | naming no project        | the answer holds the objects of "pa"                |
      | member-1 | naming the project "pb"  | the list is refused "other-project", with no entry  |
      | member-1 | naming the kind "Gadget" | the list is refused "bad-kind", with no entry       |

  @BS-476 @FS-517
  Scenario Outline: One object is read from the CLI and MCP as the API reads it
    Given "pa" holds the Model "tm" at versions 1 and 2
    And "owner" has set the Secret "k" in "pa"
    When "owner" reads <object> through <surface>
    Then <outcome>

    Examples:
      | object                              | surface        | outcome                                                                 |
      | the Model "tm" in "pa"              | the CLI        | the answer equals the API's read of it, naming version 2                |
      | the Model "tm" in "pa"              | the MCP server | the answer equals the API's read of it, naming version 2                |
      | the Model "tm" in "pa" at version 1 | the CLI        | the answer equals the API's read of it, naming version 1                |
      | the Model "tm" in "pa" at version 1 | the MCP server | the answer equals the API's read of it, naming version 1                |
      | the Secret "k" in "pa"              | the CLI        | the answer equals the API's read of it and does not contain the value of "k" |
      | the Secret "k" in "pa"              | the MCP server | the answer equals the API's read of it and does not contain the value of "k" |
      | the Model "no-such" in "pa"         | the CLI        | the read is refused "not-found"                                         |
      | the Model "no-such" in "pa"         | the MCP server | the read is refused "not-found"                                         |
