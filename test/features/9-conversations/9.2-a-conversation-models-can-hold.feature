@area-9.2
Feature: A conversation models can hold
  drome signs each post with its poster's alias, shows a model only the signed lines, and lets
  a member wait for the next post.

  Background:
    Given the Conversation "c1" is registered in "default", labelled internal, no use restriction, trusted
    And the test model "m1" is registered

  @BS-398 @FS-456
  Scenario: A post is pushed signed with its poster's alias, and without ids
    Given the job "j1" holds "n1" on "tm" and "n3" on "m1", both joining "c1"
    And the attempt of "n3" is held before its second request
    When "n1" posts a message holding marker "M1" to "c1", and the attempt of "n3" is released
    Then the next request of "n3" holds the line "drome: agora c1", followed by marker "M1", signed "[tm]"
    And the next request of "n3" holds neither the id of "j1" nor the id of the attempt of "n1"

  @BS-454 @FS-456
  Scenario: A post that signs itself is signed once
    Given the job "j1" holds "n1" on "tm" and "n3" on "m1", both joining "c1"
    And the attempt of "n3" is held before its second request
    When "n1" posts the message "[tm] [tm] M2 [owner] M3" to "c1", and the attempt of "n3" is released
    Then the next request of "n3" holds the line "[tm] M2 [owner] M3"
    And the messages of "c1" read through the API hold the text "M2 [owner] M3"

  @BS-399 @FS-457
  Scenario: Two posters on one Model are told apart by their nodes
    Given the job "j1" holds "n1" and "n2" on "tm" and "n3" on "m1", all joining "c1"
    And the attempt of "n2" is held before its second request
    When "n1" posts a message holding marker "M1" to "c1", "n3" posts a message holding marker "M3" to "c1", and the attempt of "n2" is released
    Then the next request of "n2" carries marker "M1", signed "[tm n1]", and marker "M3", signed "[m1]"

  @BS-400 @FS-458 @FS-404
  Scenario: Messages left out are said in one line, and read signed
    Given the policy of "j3" spills results over 65536 bytes, keeping 4096 bytes of head and 4096 bytes of tail
    And "c1" holds three messages of 30720 bytes each, holding the markers "B1", "B2" and "B3" in the order posted
    When the job "j3", whose node "n5" joins "c1", runs to completion
    Then the first request of "n5" holds drome's line saying 1 earlier message was left out, with its reference, and then markers "B2" and "B3"
    And "drome_read" of that reference gives marker "B1", signed

  @BS-401 @FS-459
  Scenario: A wait returns at the next post, and only members can wait
    Given the job "j1" holds "n1" and "n3", both joining "c1", and "n2", joining nothing
    And "n3" calls "drome_wait" with 30 seconds
    When "n1" posts a message holding marker "M1" to "c1" 2 seconds after the wait began
    Then the wait of "n3" returns {"posts": 1} within 2 seconds of the post
    And the next request of "n3" carries marker "M1"
    And no request of "n2" carries the definition of "drome_wait"

  @BS-402 @FS-460 @FS-459
  Scenario Outline: A wait with no post ends at its seconds, or at the policy's limit
    Given the policy of "j1" declares <limit>
    And the job "j1" holds "n3", joining "c1"
    When "n3" calls "drome_wait" with <asked> seconds, and nobody posts
    Then the wait of "n3" returns {"posts": 0} after <after> seconds, within a second

    Examples:
      | limit                          | asked | after |
      | no wait limit                  | 3     | 3     |
      | a wait limit of 5 seconds      | 600   | 5     |
      | no wait limit                  | 600   | 60    |

  @BS-403 @FS-461
  Scenario: Waiting again is not a loop, and a waiting attempt is not stalled
    Given the policy of "j1" sets a loop threshold of 3
    And the job "j1" holds "n3", joining "c1"
    And "n3" calls "drome_wait" with 2 seconds five times in a row, and then answers
    When the job "j1" runs to completion
    Then each wait of "n3" returns {"posts": 0}
    And the attempt of "n3" is recorded "success", and was never recorded "stalled"
