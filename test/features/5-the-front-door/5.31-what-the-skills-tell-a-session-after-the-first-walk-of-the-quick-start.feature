@area-5.31
Feature: What the skills tell a session after the first walk of the Quick start
  The skills follow a job with a held view, propose a limit on one response's tokens, say what a
  Check that runs a program runs in, and store a key on a drome reached over ssh.

  @BS-971 @FS-973
  Scenario Outline: The skills follow a job with a held view
    When the client skill <skill> is read through the API
    Then <where> its "SKILL.md" has a line holding both "status" and "wait: true"
    And the "SKILL.md" of "drome-create-job" nowhere contains "again and again"

    Examples:
      | skill                | where                                                |
      | "drome-create-job"   | the text under "While it runs" in                    |
      | "drome-add-model"    | the text under "7. Check it with a hello job" in     |
      | "drome-schedule-job" | the whole text of                                    |

  @BS-972 @FS-974
  Scenario: drome-create-job proposes a limit on one response's tokens
    When the client skill "drome-create-job" is read through the API
    Then the text under "5. Write the smallest job that does it" in its "SKILL.md" has a line holding both "maxTokens" and "outside"
    And it has a line holding both "maxTokens" and "check"

  @BS-973 @FS-975
  Scenario: drome-create-job says what a Check that runs a program runs in
    When the client skill "drome-create-job" is read through the API
    Then its "programs.md" has a heading "A Check that runs a program"
    And the text under it contains "container" and "docker.io/library/python:3.13-slim"
    And it has a line holding "ctr -n drome images ls" and a line holding "ctr -n drome images pull"

  @BS-974 @FS-976
  Scenario: drome-add-model stores a key on a drome reached over ssh
    When the client skill "drome-add-model" is read through the API
    Then the text under "2. Keep the API key out of this session" in its "SKILL.md" has a line holding both "ssh" and "drome secret set"
