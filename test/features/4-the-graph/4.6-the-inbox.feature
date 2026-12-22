@area-4.6
Feature: The inbox
  drome's own notification channel: a person reads, or waits for, the questions they may answer.

  Background:
    Given drome is started with no notification channel
    And a job "j1" with the nodes "n1" and "n2" under a policy naming no channel, whose approvers are "person-1" and "person-2"
    And the test model "tm" is registered

  @BS-352 @FS-419
  Scenario: A job with no channel declared is admitted, notifying through the inbox
    When "j1" is submitted
    Then "j1" is admitted
    And its admission records the notification channel "inbox"

  @BS-353 @FS-420
  Scenario: An offer to a person is an entry in the inbox
    Given "n1" blocks with a question holding marker "M-Q"
    When the question is offered to "person-1"
    Then the inbox holds exactly 1 entry for that offer, naming "j1", "n1" and the question
    And no notification call is recorded for that offer

  @BS-354 @FS-421
  Scenario: A person reads the entries of the questions they may answer
    Given "n1" blocks with a question that "person-1" and "person-2" may answer, which is offered to a person
    And then a job "j2", whose policy names "person-1" alone as approver, has its node "n3" block with a question, which is offered to a person
    When "person-1" and "person-2" each read the inbox, and "person-1" reads it again after the first entry
    Then "person-1" gets the entries of both questions, and "person-2" that of "n1" only
    And the second read of "person-1" gets the entry of "n3" only
    And every read says an entry is pending

  @BS-355 @FS-422
  Scenario Outline: An entry stands while its question is open
    Given "n1" blocks with a question that is offered to "person-1"
    And "person-1" reads the inbox, which holds its entry
    When <ending>
    Then "person-1" reads the inbox, which holds no entry and says none is pending

    Examples:
      | ending                                            |
      | "person-1" answers the question                   |
      | the deadline passes on the test clock, unanswered |

  @BS-356 @FS-423
  Scenario: An entry carries no more than its question's labels allow
    Given "n1" has read content private to "p-4711" and blocks with a question holding marker "M-Q"
    And the question is offered to "person-1" and "person-2"
    When "person-1" and "person-2" each read the inbox
    Then the entry "person-1" reads holds "M-Q"
    And the entry "person-2" reads names where in drome the question waits and does not contain "M-Q"

  @BS-357 @FS-424
  Scenario Outline: A caller can wait for an entry
    Given "person-1" waits on the inbox after its last entry, for <seconds> seconds
    When <event>
    Then <outcome>

    Examples:
      | seconds | event                                                     | outcome                                                    |
      | 60      | "n1" blocks with a question that is offered to "person-1" | the wait ends within 5 seconds of the offer, with its entry |
      | 2       | nothing is offered                                         | the wait ends after at least 2 seconds, with no entry       |

  @BS-358 @FS-425
  Scenario: A Tool cannot take the inbox's name
    When the tool "inbox" of class "reads" is registered
    Then the registration is refused, the reason naming the name "inbox" as reserved
