@area-5.20
Feature: A skill for training a model
  drome's binary serves four client skills, and serves drome-train-model as academia's once
  academia is installed; a session reads drome's hosts.

  @BS-577 @FS-595
  Scenario: drome's binary serves four client skills, and no drome-train-model of its own
    When an MCP client starts "drome mcp" on a drome with no Tool installed, and initializes
    Then its instructions name "skill://drome-add-model/SKILL.md", "skill://drome-create-job/SKILL.md", "skill://drome-schedule-job/SKILL.md" and "skill://drome-join-conversation/SKILL.md", and no other skill
    And "resources/list" lists those four as "text/markdown"
    And the tool "skills" answers the entries of "drome-add-model", "drome-create-job", "drome-schedule-job" and "drome-join-conversation" the API gives, and no other

  @BS-578 @FS-595
  Scenario: academia's drome-train-model is served once academia is installed
    Given academia is installed from the image the pin names
    When the tool "skills" is called
    Then it answers an entry "drome-train-model" of academia's Tool
    And its files are the bytes academia serves under "skill://drome-train-model/"

  @BS-579 @FS-596
  Scenario: A session reads drome's hosts through the MCP server and the CLI
    Given drome runs as the host "h1" with one GPU of kind "arc" and its test facts
    When "owner" calls "hosts" and runs "drome hosts"
    Then the tool's result and the command's output each parse as JSON equal to what "GET /v0/hosts" gives
    And they name the host "h1" with its "cpus", its "memoryMiB", one GPU of kind "arc" with its four facts, and what is free
    And the tool "hosts" is in the MCP server's tool list with no required argument
    And "drome hosts" is in the CLI's usage text and exited 0
