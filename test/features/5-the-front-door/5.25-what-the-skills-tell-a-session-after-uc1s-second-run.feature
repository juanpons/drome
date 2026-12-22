@area-5.25
Feature: What the skills tell a session after UC1's second run
  The three skills that make things ask before giving the person a task, say where the files go, and name what a
  deleted Dataset leaves, how long a request waits, whose answers are trusted, how held-out cases
  are written and judged, and what fixes-13 built.

  @BS-698 @FS-717 @FS-718
  Scenario Outline: Every skill asks before giving the person a task, and says where its files go
    When the client skill <skill> is read through the API
    Then its "SKILL.md" holds "Give the person a task only once they have agreed to it: say what it asks of them, and wait for their yes." before its first numbered step
    And it has a heading "Where the files go", the text under which names "drome/jobs/", "drome/schedules/", "drome/datasets/", "drome/models/", "drome/checks/", "drome/tools/" and "drome/policies/"

    Examples:
      | skill                |
      | "drome-add-model"    |
      | "drome-create-job"   |
      | "drome-schedule-job" |

  @BS-699 @FS-719
  Scenario: drome-create-job says what a deleted Dataset leaves, and what a reader is given
    When the client skill "drome-create-job" is read through the API
    Then its "tools-and-datasets.md" contains "items: all", "names-deleted" and "deleted"
    And it has a line holding both "next" and "version" after a line naming the delete
    And it has a line holding both "same bytes" and "restores"

  @BS-700 @FS-720
  Scenario: drome-create-job says how long a request waits, and whose answers are trusted
    When the client skill "drome-create-job" is read through the API
    Then the text under "While it runs" in its "SKILL.md" contains "questions.agentSeconds" and "600"
    And the texts under "Before it runs" and "Requests to the session" each contain "sessionResponses"

  @BS-702 @FS-722
  Scenario: The skills name what fixes-13 built
    When the client skills "drome-create-job" and "drome-add-model" are read through the API
    Then the five files of "drome-create-job" together contain "optional: true", "requests: none", "retries", "concurrency" and "cut"
    And the line of "view" under "What this skill uses" in its "SKILL.md" names "node", "attempt" and "kind"
    And the "SKILL.md" of "drome-add-model" contains "concurrency" and "drome-train-model"
