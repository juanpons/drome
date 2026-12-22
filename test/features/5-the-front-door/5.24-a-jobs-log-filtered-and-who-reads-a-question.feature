@area-5.24
Feature: A job's log filtered, and who reads a question
  A job's log is read filtered by node, attempt and record kind; a cut entry of requests says which
  principals cut it; where a policy names no readers for a principal, the owner and the session
  read its questions.

  @BS-688 @FS-707
  Scenario Outline: A job's log is read filtered
    Given "j1" holds "n1" and "n2", each with two attempts, the first of "n1" failed and answered with a retry
    When the log of "j1" is read through each surface with <filter>
    Then <answer>
    And the three surfaces answer alike

    Examples:
      | filter                                      | answer                                                                            |
      | node "n1"                                   | it holds every record of "n1" and of its attempts, in log order, and none of "n2" |
      | attempt the second of "n1"                  | it holds only the records of that attempt, in log order                           |
      | node "n1" and kind "question,attempt-ended" | it holds only the "question" and "attempt-ended" records of "n1", in log order    |
      | node "n1" and after the 5th record          | it holds the records of "n1" after the 5th, and none before                       |
      | kind "nonsense"                             | the read is refused "bad-kind", naming "nonsense"                                 |

  @BS-689 @FS-708
  Scenario: A cut entry says which principals cut it
    Given the policy of "j1" lists "person-1" in "readers" for "p-4711"
    And "n1" has read content private to "p-4711" and blocks with a question holding marker "M-Q"
    And the question is offered to "person-1" and "person-2"
    When "person-1" and "person-2" each read the requests
    Then both entries carry the question's labels
    And the entry "person-1" reads holds "M-Q" in its needed, why or options, and no "cut"
    And the entry "person-2" reads holds no needed, why or options, and "cut" naming "p-4711"

  @BS-690 @FS-709
  Scenario Outline: With no readers named for a principal, the owner and the session read its questions
    Given the policy of "j1" <readers>
    And "n1" has read content private to "p-4711" and raises a request to the session holding marker "M-Q"
    When the session reads the requests through the MCP server, the policy's questions.agentSeconds pass, and "owner" reads the requests
    Then the session's entry <session>
    And the owner's entry <owner>

    Examples:
      | readers                                         | session                 | owner                   |
      | names no "readers"                              | holds "M-Q"             | holds "M-Q"             |
      | lists only "person-1" in "readers" for "p-4711" | is cut, naming "p-4711" | is cut, naming "p-4711" |
