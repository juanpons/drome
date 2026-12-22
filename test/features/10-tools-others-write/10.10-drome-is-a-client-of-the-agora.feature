@area-10.10
Feature: drome is a client of the agora
  drome holds no conversation itself: it starts an agora of its own, or reaches the one a
  Conversation names, checks labels before it posts, and keeps a copy of what it pushes.

  @BS-805 @FS-823
  Scenario: drome starts an agora of its own
    Given the Conversation "c0" names no endpoint, and a member posted "kept" to it
    When drome is stopped and started
    Then one "agora" process ran while drome served, and none while it was stopped
    And the build names an agora version
    And "kept" is read from "c0" through drome's API

  @BS-806 @FS-824
  Scenario Outline: A Conversation may name the agora that holds it
    When the owner applies <conversation>
    Then <outcome>

    Examples:
      | conversation                                                     | outcome                                                                  |
      | "c1" naming a test agora                                         | the test agora holds "c1", with drome's participant joined               |
      | "c2" naming a closed port                                        | it is refused "agora-not-reached", naming the endpoint                   |
      | a second version of "c1" naming another endpoint                 | it is refused "conversation-agora-fixed"                                 |

  @BS-827 @FS-252 @FS-824
  Scenario: What drome sends a Conversation's agora goes where the Conversation declares
    Given "m1" posts "hello" to "c1" and then waits for a message of the others
    When the job holding "m1" runs to completion, every outbound connection at drome's host captured
    Then every connection captured is a recorded call or goes to the endpoint "c1" names
    And the test agora received a "post" and a "messages" from drome

  @BS-807 @FS-825
  Scenario: A post is checked by drome, and then posted to the agora
    Given "m2" reads an input whose labels exceed those of "c1"
    When "m1" posts "hello" to "c1", and "m2" posts "leak" to "c1"
    Then the test agora received one "post", carrying the id of the call of "m1" as its idempotency key and the job, node and attempt of "m1" as its "as"
    And the "posted" record of "m1" holds the number the agora answered
    And the post of "m2" was refused "labels-exceed-conversation", and no request for it reached the agora

  @BS-808 @FS-826
  Scenario: What a member is pushed is read from the agora, and kept by drome
    When "m1" posts "hello" to "c1", "m2" makes its next request, and then the test agora is stopped
    Then the agora had received a "messages" read above the number last pushed to the attempt of "m2"
    And the request of "m2" carried the message as area 9.2's push does
    And that request, rebuilt from the job's log and drome's store, is byte-identical to the one the model received

  @BS-809 @FS-827
  Scenario Outline: An agora that cannot be reached, or that asks for input, fails the attempt
    Given the test agora <fault>
    When the job of "m1" runs<and waits>
    Then the attempt of "m1" failed with class "<class>" and the reason "<reason>", naming "c1"
    And <also>

    Examples:
      | fault                                                              | and waits                                  | class     | reason             | also                                                                    |
      | is stopped                                                         |                                            | transient | agora-not-reached  | the job's log holds no "pushed" and no "posted" record of that attempt  |
      | answers a waiting read with a task that stands at "input_required" | , and "m1" waits 30 seconds on its conversations | policy | agora-asked-input | the agora received one "tasks/cancel" and no "tasks/update"             |

  @BS-810 @FS-828
  Scenario: A member's wait is the agora's
    When "m1" waits 30 seconds on its conversations, and a participant of the test agora that is not drome posts "now" to "c1" 2 seconds later
    Then the wait of "m1" returned 1 post within 5 seconds

  @BS-811 @FS-829
  Scenario: The owner reaches a conversation through drome, as before
    When the owner joins "c1" and posts "hi" to it through the CLI
    Then the test agora received a "post" of drome's participant with "as" "owner"
    And the next request of "m1" carries "[owner] hi"

  @BS-812 @FS-830
  Scenario: Erasure reaches the agora
    Given "c1" is private to the principal "p", and "m1" posted two messages to it
    When the principal "p" is erased
    Then the test agora received two "erase" calls, and a read of "c1" gives both numbers erased
    And drome's store holds neither message

  @BS-813 @FS-831
  Scenario: A conversation on drome's own agora is numbered by that agora
    Given the Conversation "c0" names no endpoint, and "a1" and "a2" are agent nodes on the test model that join it
    When "a1" posts "one" and "two" to "c0", and "a2" makes its next request
    Then the "posted" records of "a1" hold the numbers 1 and 2, as a read of drome's agora gives them
    And the request of "a2" carries both messages in that order
