@area-10.9
Feature: The agora, a service of its own
  The agora is an MCP server that holds conversations, who joined them and their numbered
  messages, for participants it knows by a token each, and knows nothing of drome.

  @BS-796 @FS-814 @FS-800
  Scenario: agora serve keeps the tool specification, and what it holds
    Given "ana" posted "kept" to "c1"
    When "drome tool check" is run on the agora, and then the agora is stopped and started on the same state directory
    Then the check wrote no "fail" and exited 0
    And "ana" reads "kept" from "c1" with the number 1

  @BS-797 @FS-815
  Scenario Outline: A participant is who its token names
    When "members" of "c1" is called with <token>
    Then <answer>

    Examples:
      | token                  | answer                              |
      | the token of "ana"     | it is answered                      |
      | no token               | it is answered with the status 401  |
      | the token "x"          | it is answered with the status 401  |

  @BS-798 @FS-816
  Scenario: A conversation is created by an admin, and joined before it is posted to
    Given "root" created "c2", which nobody has joined
    When "ana" posts "early" to "c2", joins "c2" twice, posts "now" to "c2", reads "c9" and creates "c3"
    Then the first post was refused "not-joined"
    And "members" of "c2" lists "ana" once
    And the second post was numbered 1
    And the read of "c9" was refused "not-found", and the create "not-admin"

  @BS-799 @FS-817
  Scenario: Messages are numbered in the order they were posted, each once
    When "ana" and "ben" each post 50 messages to "c1" at once, and "ana" sends one of hers twice with one idempotency key
    Then "c1" holds 100 messages numbered 1 to 100, none repeated
    And the post sent twice answered the same number both times

  @BS-800 @FS-818
  Scenario: messages gives what was posted after a number
    Given "ana" posted "a" and "b" to "c1", and "ben" posted "c"
    When "ben" reads "c1" after 1
    Then he is given the numbers 2 and 3, posted by "ana" and "ben", each with a time and its text

  @BS-801 @FS-819
  Scenario Outline: A read waits for the next message
    When "ben" reads "c1" after its last number with a wait of 2 seconds, <declaring>, and "ana" posts "late" 4 seconds later
    Then <answer>

    Examples:
      | declaring            | answer                                                                                           |
      | declaring tasks      | the read is a task, "working" at 3 seconds and "completed" with "late" after the post            |
      | declaring no tasks   | the read is answered at 2 seconds with no messages                                               |

  @BS-802 @FS-820
  Scenario: A message longer than its conversation takes is refused
    Given "root" created "c4" with 10 as its most bytes, and "ana" joined it
    When "ana" posts a text of 11 bytes to "c4", and then one of 10 bytes
    Then the first post was refused "message-too-long", naming 11 and 10
    And the second was numbered 1

  @BS-803 @FS-821
  Scenario: A participant that vouches posts in another's name
    When "d1" posts "hello" to "c1" as "p1 n1", and "ana" posts "hi" to "c1" as "ben"
    Then the first message's poster reads "d1" and "p1 n1"
    And the second post was refused "not-vouching"

  @BS-804 @FS-822
  Scenario: An admin erases a message, and its number stays
    Given "ana" posted "a", "secret" and "b" to "c1"
    When "root" erases the message 2 of "c1"
    Then a read of "c1" from 0 gives the number 1, the number 2 erased with no text, and the number 3
    And no file of the agora's state directory holds "secret"

  @BS-967 @FS-969
  Scenario Outline: The agora's discovery says for how long, and for whom
    When a modern client sends "<request>" to "agora serve"
    Then the result holds "ttlMs" 0 and "cacheScope" "private"

    Examples:
      | request         |
      | server/discover |
      | tools/list      |
