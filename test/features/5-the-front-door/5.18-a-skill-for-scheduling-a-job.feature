@area-5.18
Feature: A skill for scheduling a job
  drome serves a session the instructions for scheduling a job, and for following, pausing and
  ending a Schedule, the same bytes on every surface, naming only what this drome has.

  @BS-509 @FS-542
  Scenario: The scheduling skill's files are the same bytes on every surface
    When the client skill "drome-schedule-job" is read through the API, through "drome skill get" and through the MCP server's resources
    Then its entry names "skill://drome-schedule-job/SKILL.md" and the files "SKILL.md" alone
    And the three surfaces give the same bytes for each file
    And each file's SHA-256 digest and size are the entry's
    And its "SKILL.md" starts with a YAML frontmatter block whose "name" is "drome-schedule-job"
    And the frontmatter's "description" has 1 to 1024 characters
    And the entry's frontmatter equals the parsed block, field by field

  @BS-510 @FS-542
  Scenario: The MCP server offers the four client skills
    When an MCP client starts "drome mcp" and initializes
    Then its instructions name "skill://drome-add-model/SKILL.md", "skill://drome-create-job/SKILL.md", "skill://drome-schedule-job/SKILL.md" and "skill://drome-join-conversation/SKILL.md"
    And "resources/list" lists "skill://drome-add-model/SKILL.md", "skill://drome-create-job/SKILL.md", "skill://drome-schedule-job/SKILL.md" and "skill://drome-join-conversation/SKILL.md" as "text/markdown"
    And the tool "skills" answers the entries of "drome-add-model", "drome-create-job", "drome-schedule-job" and "drome-join-conversation" the API gives

  @BS-511 @FS-543
  Scenario: The scheduling skill names only what this drome has
    When the client skill "drome-schedule-job" is read through the API
    Then the tools its "What this skill uses" lists include "objects", "object", "apply", "view", "fire", "suspend", "resume", "cancel", "requests", "response" and "messages"
    And every tool it lists is in the MCP server's tool list
    And every command it lists, and every "drome" command in its text, is in the CLI's usage text

  @BS-512 @FS-544
  Scenario: The scheduling skill says the time and the spend back before it applies
    When the client skill "drome-schedule-job" is read through the API
    Then its text under "Before it is applied" contains "drome-create-job", "drome/jobs/", "drome/schedules/", "cron", "timeZone", "next three due times", "costCapUsd", "perPeriodUsd" and "periodSeconds"
    And its text under "Before it is applied" holds a line with "apply" and "yes"

  @BS-513 @FS-545
  Scenario: The scheduling skill follows the first firing, and ends a Schedule only on a yes
    When the client skill "drome-schedule-job" is read through the API
    Then its text under "After it is applied" contains "view", "after", "wait", "fire", "requests", "messages" and "response"
    And its text under "After it is applied" holds the sentence "Use as owner only when the owner has said so in chat."
    And its text under "After it is applied" holds the sentence "With as owner, post only the owner's own words, unchanged."
    And its text under "Pausing and ending it" contains "suspend", "resume" and "cancel"
    And its text under "Pausing and ending it" holds a line with "cancel" and "yes"
    And its text under "Pausing and ending it" holds a line with "name" and "again"
