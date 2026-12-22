@area-9.1
Feature: The agora
  Running agents of one project talk through a declared conversation: drome carries each
  message into the other members' next requests, under the conversation's fixed labels.

  Background:
    Given the Conversation "c1" is registered in "default", labelled internal, no use restriction, trusted

  @BS-333 @FS-400
  Scenario Outline: A node joins a Conversation of its own project
    When a job of "default" whose node "n1" joins <conversation> is submitted
    Then the job is rejected, the reason naming the node

    Examples:
      | conversation                                     |
      | "no-such"                                        |
      | "c9", a Conversation of the project "other"      |

  @BS-334 @FS-401
  Scenario Outline: Only work agents join
    When a job whose node joining "c1" <node> is submitted
    Then the job is rejected, the reason naming the node

    Examples:
      | node                                  |
      | is a program                          |
      | is an agent declaring a width of 3    |
      | has the graph role "check"            |
      | has the graph role "fuse"             |
      | has the graph role "declassify"       |

  @BS-335 @FS-402
  Scenario: The post tool is shown only to members
    Given "n1" joins "c1" and declares a resolver, and "n2" joins nothing
    And "n1" raises a question that its resolver answers
    When the job holding "n1" and "n2" runs to completion
    Then every step request of "n1" carries the definition of "drome_post"
    And no request of "n2" or of the resolver of "n1" carries the definition of "drome_post"

  @BS-336 @FS-403 @FS-400
  Scenario: A post reaches every other member's next request
    Given the job "j1" holds "n1" and "n2", each joining "c1"
    And the job "j2" holds "n3", joining "c1", and "n4", joining nothing
    And the attempts of "n2", "n3" and "n4" are held before their second request
    When "n1" posts a message holding marker "M1" to "c1", and those attempts are released
    Then the next request of "n2" and the next request of "n3" carry marker "M1", signed "[tm n1]"
    And the pushed records of "n2" and "n3" name the message holding "M1" as from "j1", "n1", attempt 1
    And no request of "n1" or of "n4" carries marker "M1"
    And the admission of "j1" records "n1" and "n2" as joining "c1"

  @BS-337 @FS-404
  Scenario: A request carries what is new to it, within the spill limit
    Given the policy of "j3" spills results over 65536 bytes, keeping 4096 bytes of head and 4096 bytes of tail
    And "c1" holds three messages of 30720 bytes each, holding the markers "B1", "B2" and "B3" in the order posted
    When the job "j3", whose node "n5" joins "c1", runs to completion
    Then the first request of "n5" carries markers "B2" and "B3", and says one earlier message was left out
    And the reference it carries resolves to the message holding "B1", which "n5" reads with "drome_read"

  @BS-338 @FS-405
  Scenario: Messages carried are pruned as tool results are
    Given "n2" joins "c1" and declares a context budget of 8000 tokens
    And the tool results of "n2" and the messages posted to "c1" alternate, each with its own marker, together several times its budget
    When the job holding "n2" runs to completion
    Then every request "n2" received is at most 8000 tokens as the gateway counts them
    And the markers leave the requests of "n2" oldest first, a message's as a tool result's

  @BS-339 @FS-406
  Scenario Outline: A member's inputs must fit its conversation's labels
    When a job whose node "n1" joins "c1" and reads a Dataset labelled <labels> is submitted
    Then the job is <outcome>

    Examples:
      | labels                    | outcome                                  |
      | public, trusted           | admitted                                 |
      | private to "p-4711"       | rejected, the reason naming the node     |
      | internal, untrusted       | rejected, the reason naming the node     |

  @BS-340 @FS-407
  Scenario Outline: A post the conversation cannot carry is a tool error
    Given the policy of "j1" spills results over 65536 bytes, keeping 4096 bytes of head and 4096 bytes of tail
    And "n1" joins "c1"
    When "n1" <does>
    Then the post is answered with the error "<code>", and "c1" holds no message from "n1"
    And "n1" goes on to publish its output

    Examples:
      | does                                                                  | code                       |
      | reads a tool result labelled private to "p-4711", then posts to "c1"  | labels-exceed-conversation |
      | posts a message of 66560 bytes to "c1"                                | message-too-long           |

  @BS-341 @FS-409
  Scenario: A message received gives the reader the conversation's labels
    Given the Conversation "c2" is registered in "default", labelled internal, research-only, untrusted
    And "n1", "n2" and "n3" join "c2", and "n2" and "n3" read only public, trusted inputs
    When "n3" publishes before any message is posted, and "n1" posts to "c2" before the second request of "n2"
    Then the output of "n2" is labelled internal, research-only and untrusted
    And the output of "n3" is labelled public, with no use restriction, and trusted

  @BS-342 @FS-408
  Scenario: A retried attempt's posts stand
    Given "n1" and "n2" join "c1"
    And "n1" posts a message holding marker "P1" to "c1" in its first attempt, and then fails as transient
    When the job holding "n1" and "n2" runs to completion
    Then the first request of the second attempt of "n1" carries marker "P1", its pushed record naming the message as from attempt 1 of "n1"
    And a request of "n2" carries marker "P1"

  @BS-343 @FS-410
  Scenario: A request carrying messages is rebuilt with them
    Given "n1" and "n2" join "c1", and the attempt of "n2" is held before its second request
    When "n1" posts a message holding marker "M2" to "c1", and the attempt of "n2" is released
    Then a request "n2" received carries marker "M2"
    And for every request "n2" received, drome's rebuild of it is identical byte for byte

  @BS-344 @FS-411
  Scenario: Erasure reaches a conversation's messages
    Given the Conversation "c-p" is registered in "default", labelled private to "p-4711"
    And "n1" joins "c-p", has read data private to "p-4711", and posts a message holding marker "E1" to "c-p"
    Then no job-log record's body holds the marker
    And the message of "c-p", read through the API, holds the marker
    When "owner" erases "p-4711"
    Then each message of "c-p", read through the API, resolves to an erasure record, not content

  @BS-345 @FS-412
  Scenario Outline: A Conversation's labels do not change
    When the owner submits a new version of "c1" <declaring>
    Then the Conversation is <outcome>

    Examples:
      | declaring                                          | outcome    |
      | with the same labels and a new description         | registered |
      | labelled private to "p-4711"                       | refused    |

  @BS-346 @FS-413
  Scenario Outline: A conversation is read by those its labels allow
    Given the Conversation "c-p" is registered in "default", labelled private to "p-4711", and holds one message
    When <reader> reads the messages of "c-p"
    Then <outcome>

    Examples:
      | reader                                         | outcome                                                       |
      | the owner                                      | the message is given, naming its job, node, attempt and time  |
      | a member of "default" not allowed "p-4711"     | the read is refused                                           |
      | a member of "other"                            | the read is refused                                           |
