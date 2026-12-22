@area-5.26
Feature: What the skills tell a session after UC1's third run
  drome-create-job states the rules for an outside Model's limit, an output Check and a replaced Dataset item.

  @BS-730 @FS-749
  Scenario: drome-create-job states three rules the run found
    When the client skill "drome-create-job" is read through the API
    Then the text under "Before it runs" in its "SKILL.md" has a line holding both "concurrency" and "limit"
    And it contains "real outputs"
    And the text under "A Dataset" in its "tools-and-datasets.md" has a line holding both "same path" and "replaces"

  @BS-738 @FS-756
  Scenario: The skills say how a failed job is fixed, and how it is run again
    When the client skill "drome-create-job" is read through the API
    Then the text under "Fixing a running job" in its "recovery.md" has a line holding both "outcome" and "new name"
    And it has a line holding both "Check" and "newest"
    And it has a line holding both "policy" and "admitted"
    And it contains "not-current"
    And its "SKILL.md" nowhere contains "takes the next"

  @BS-739 @FS-757
  Scenario: The skills state a rule the run found
    When the client skill "drome-create-job" is read through the API
    Then the text under "A Dataset" in its "tools-and-datasets.md" has a line holding both "folder" and "relative to the folder"
