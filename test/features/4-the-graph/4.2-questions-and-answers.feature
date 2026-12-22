@area-4.2
Feature: Questions and answers
  A block is a question drome holds; it waits, travels a route, and every answer says who gave it.

  Background:
    Given a job "j1" with the nodes "n1", "q1" and "q2", where "q1" reads "n1" and "q2" reads "q1"
    And "j1" also has the independent chain "x1", "x2" and "x3"
    And the test model "tm" is registered

  @BS-145 @FS-209
  Scenario: A question says what it needs and what waits on it
    Given "n1" blocks with class "underspecified"
    When the question of "n1" is read
    Then it records what is needed, why, the options, the waiting nodes, who may answer, a deadline and what happens if nobody answers
    And its waiting nodes are "n1", "q1" and "q2"

  @BS-146 @FS-210 @FS-211
  Scenario: A blocked node holds no unit, and the independent chain runs on
    Given "n1" blocks with class "underspecified"
    When "j1" runs
    Then no execution unit of "n1" is running
    And "x1", "x2" and "x3" run to completion while "n1" is blocked

  @BS-147 @FS-212
  Scenario: An answer resumes the node
    Given "n1" is blocked on a question
    When "person-1" answers it with marker "M-ANS"
    Then a new attempt of "n1" starts
    And its first request contains "M-ANS"

  @BS-448 @FS-212 @FS-44
  Scenario Outline: An answered concern resumes the node
    Given the tool "probe-acts" of class "acts" is registered
    And "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And the current attempt of "n1" is "a1"
    And "tm" responds <response>
    And "n1" runs, and its state is "blocked"
    When "person-1" answers the open question of "n1" with marker "M-ANS"
    Then a new attempt of "n1" starts
    And its first request contains "M-ANS"
    And "probe-acts" has received 0 invocations from "a1"

    Examples:
      | response                                                                                         |
      | with call "c1" to "probe-acts" and then a call to drome's "concern" tool on "c1" with reason "this deletes every record" |

  @BS-148 @FS-213
  Scenario: A question travels its route in order
    Given "n1" is blocked on a question
    And "r1" cannot answer it and no scheduling agent is present
    When the question is routed
    Then "r1" was offered it first
    And "person-1" was offered it only after "r1" returned no answer

  @BS-149 @FS-214
  Scenario Outline: A resolver must differ from what it resolves
    Given the resolver "r1" of "n1" <differs>
    When "j1" is submitted and "n1" blocks on a question
    Then <outcome>

    Examples:
      | differs                                    | outcome                                      |
      | differs from "n1" only in its model        | "j1" is rejected and no attempt of "j1" exists |
      | differs from "n1" in its inputs            | "r1" is run                                  |
      | differs from "n1" in its instructions      | "r1" is run                                  |
      | differs from "n1" in its granted tools     | "r1" is run                                  |

  @BS-150 @FS-215 @FS-217
  Scenario: A question reserved for a person reaches only a person
    Given the policy of "j1" reserves the risk class "delete" for a person
    And "n1" raises an approval question for a tool in the class "delete"
    When the question is routed
    Then its route holds only a person
    And an answer to it from "sa" is refused, and the question stays open

  @BS-151 @FS-216
  Scenario Outline: Three risk classes are reserved under every policy
    Given the policy of "j1" reserves no risk class
    And "n1" raises an approval question for a tool in the class "<class>"
    When the question is routed
    Then its route holds only a person

    Examples:
      | class        |
      | delete       |
      | spend        |
      | send-outside |

  @BS-152 @FS-218
  Scenario: Every answer records who gave it
    Given "j1" also has the node "y1"
    And "n1", "x1" and "y1" are each blocked on a question
    When "r1" answers the first, "sa" the second and "person-1" the third
    Then each answer's record names its kind and its identity

  @BS-270 @FS-353
  Scenario: An acting tool with no risk class is refused
    When the tool "probe-acts" of class "acts" is registered with compensation "none" and a reason, and no risk class
    Then the registration is refused

  @BS-271 @FS-354
  Scenario: A policy whose notification channel names nothing is rejected
    Given the policy of "j1" names the notification channel "no-such-channel", which is not registered
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-153 @FS-219
  Scenario: A reply to a notification is not an answer
    Given "n1" is blocked on an approval question
    When an email replying "allow" to its notification arrives
    Then the question stays open

  @BS-154 @FS-220
  Scenario: An approval is bound to what it approved
    Given "person-1" has approved a proposed action of "n1"
    And the action is altered after approval
    When "n1" reaches the altered action
    Then a new approval question is raised
    And the altered action is not made

  @BS-155 @FS-221
  Scenario: A question carries the labels of what it came from
    Given "n1" has read content private to "p-4711" and blocks
    When an answerer not allowed "p-4711" reads the question of "n1"
    Then the read is refused
    And the question is labelled private to "p-4711"

  @BS-156 @FS-222 @FS-223
  Scenario: A question for a person is notified, within its labels
    Given the policy of "j1" declares the notification channel "probe-notify" and allows private content on no channel
    And "n1" has read content private to "p-4711" and blocks with a question holding marker "M-Q"
    When the question is offered to "person-1"
    Then "probe-notify" has received exactly 1 call for that offer
    And that call names where in drome the question waits
    And that call does not contain "M-Q"

  @BS-296 @FS-369
  Scenario: A notification waits for no approval, and the same tool in a node still does
    Given the tool "probe-notify" of class "acts" and risk class "send-outside" is the notification channel of the policy of "j1"
    And "x1" is an effect node with the tool "probe-notify", declaring the approval mode "each"
    And "x1" has reached call "c1" to "probe-notify"
    And "n1" is blocked on a question
    When the question is offered to "person-1"
    Then "probe-notify" has received exactly 1 call for that offer
    And no approval question was raised for that offer
    And 1 approval question was raised for "c1"

  @BS-369 @FS-436
  Scenario: A cancelled job's open questions are closed
    Given "n1" is blocked on a question
    When the cancellation of "j1" is recorded
    Then the status of "j1" lists no open question
    And an answer to the question of "n1" is refused "cancelled", and nothing is appended

  @BS-668 @FS-436
  Scenario: A node cancelled by a re-application has its open questions closed
    Given "n1" is blocked on a question
    And "n2" is running
    When "j1" is re-applied without "n1"
    Then the re-application answers "reapplied", with "n1" cancelled
    And "j1" is still running
    And the status of "j1" lists no open question of "n1"
    And an answer to the question of "n1" is refused "cancelled", naming the re-application, and nothing is appended

  @BS-393 @FS-436
  Scenario Outline: A job's end closes its open questions, however it ends
    Given the result of "j1" is "x3"
    And "n1" is blocked on a question
    When <ending>
    Then "j1" is recorded <outcome>
    And the status of "j1" lists no open question
    And an answer to the question of "n1" is refused <outcome>, and nothing is appended

    Examples:
      | ending                                                               | outcome      |
      | the deadline of "j1" passes on the test clock                        | "abandoned"  |
      | "x1" fails with class "policy"                                       | "failed"     |
      | "x3" publishes a result that passes the acceptance contract of "j1"  | "discharged" |
