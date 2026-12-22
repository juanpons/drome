@area-5.10
Feature: A skill for adding a model
  drome serves a session the instructions for adding a model, the same bytes on every surface,
  and the owner the two operations those instructions need.

  @BS-377 @FS-441
  Scenario: The skill's files are the same bytes on every surface
    When the client skill "drome-add-model" is read through the API, through "drome skill get" and through the MCP server's resources
    Then its entry names "skill://drome-add-model/SKILL.md" and the files "SKILL.md" alone
    And the three surfaces give the same bytes for each file
    And each file's SHA-256 digest and size are the entry's

  @BS-378 @FS-442
  Scenario: The skill is a valid Agent Skill
    When the client skill "drome-add-model" is read through the API
    Then its "SKILL.md" starts with a YAML frontmatter block whose "name" is "drome-add-model"
    And the frontmatter's "description" has 1 to 1024 characters
    And the entry's frontmatter equals the parsed block, field by field

  @BS-379 @FS-443
  Scenario: The skill names only what this drome has
    When the client skill "drome-add-model" is read through the API
    Then the tools its "What this skill uses" lists include "endpoint_models", "apply", "approve" and "view"
    And the commands it lists include "drome secret set"
    And every tool it lists is in the MCP server's tool list
    And every command it lists, and every "drome" command in its text, is in the CLI's usage text

  @BS-380 @FS-444
  Scenario Outline: The CLI writes a client skill as a tar
    When "owner" runs "drome skill get <name>"
    Then <outcome>

    Examples:
      | name            | outcome                                                                                     |
      | drome-add-model | it exits 0 and its output is a tar holding exactly "drome-add-model/SKILL.md", with the API's bytes |
      | no-such         | it exits 1, refused "unknown-skill", with nothing on standard output but the refusal        |

  @BS-381 @FS-445
  Scenario: The MCP server offers its client skills to a session
    When an MCP client starts "drome mcp" and initializes
    Then the server's capabilities include "resources"
    And its instructions name "skill://drome-add-model/SKILL.md", the tool "skills" and ".claude/skills/"
    And "resources/list" lists "skill://drome-add-model/SKILL.md" as "text/markdown"
    And the tool "skills" answers the entry the API gives
    And a "skills/list" request is answered "method not found"

  @BS-969 @FS-971
  Scenario: The tool "skills" gives a skill's file
    When an MCP client calls the tool "skills" of "drome mcp" with the URI "skill://drome-create-job/planning.md", and with the URI "skill://drome-create-job/nope.md"
    Then the first answer holds that URI, the digest and the size its entry gives, and a text whose SHA-256 is that digest
    And that text equals what "resources/read" of the URI gives
    And the second call is refused, the refusal naming "skill://drome-create-job/nope.md"

  @BS-970 @FS-972
  Scenario Outline: The instructions name the tool, and the person's own folder
    When <client> reads the instructions of "drome mcp"
    Then they name the tool "skills" with "uri", and "~/.claude/skills/"

    Examples:
      | client                                   |
      | a legacy client                          |
      | a modern client that declares no tasks   |

  @BS-382 @FS-446
  Scenario Outline: The owner asks an endpoint what it serves
    Given a test model server listing the ids "tm" and "tm-big", reached only from drome's host
    And "owner" has set the Secret "k" in "pa"
    When "owner" asks the endpoint what it serves through <surface>, <naming>
    Then the answer lists the ids "tm" and "tm-big" with the server's body
    And the server received <credential>
    And the answer does not contain the value of "k"

    Examples:
      | surface        | naming                    | credential        |
      | the CLI        | naming the secret "k" for "pa" | the value of "k"  |
      | the MCP server | naming the secret "k" for "pa" | the value of "k"  |
      | the CLI        | naming no secret          | no credential     |
      | the MCP server | naming no secret          | no credential     |

  @BS-383 @FS-446
  Scenario Outline: Only the owner asks an endpoint
    Given a test model server listing the ids "tm" and "tm-big", reached only from drome's host
    When "member-1" asks the endpoint what it serves through <surface>, naming no secret
    Then the request is refused "not-the-owner"
    And the server received no request

    Examples:
      | surface        |
      | the CLI        |
      | the MCP server |

  @BS-384 @FS-447
  Scenario Outline: An endpoint that does not answer a list is reported
    Given <endpoint>
    When "owner" asks the endpoint what it serves through the CLI, <naming>
    Then the request is refused "<reason>"

    Examples:
      | endpoint                                                           | naming                            | reason               |
      | a closed port on drome's host                                      | naming no secret                  | endpoint-unreachable |
      | a test model server answering 401 to "GET /models"                 | naming no secret                  | endpoint-status      |
      | a test model server answering a JSON object with no "data"         | naming no secret                  | endpoint-not-a-list  |
      | a test model server listing the ids "tm" and "tm-big", reached only from drome's host | naming the secret "nope" for "pa" | no-credential        |

  @BS-385 @FS-448
  Scenario: The CLI sets a Secret from standard input
    Given a tool "probe-reads" naming the credential "k"
    When "owner" pipes a random 64-character value and "\r\n" to "drome secret set k --stdin --project pa", twice
    Then the answers name versions 1 and 2 of the Secret "k" in "pa"
    And nothing the CLI wrote contains the value
    And a node of "pa" calling "probe-reads" sends it the value without the line ending
    And the MCP server's tool list has no tool taking a Secret's value
