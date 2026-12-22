@area-9.3
Feature: The owner in a conversation
  The owner, and the session driving drome for them, join a conversation when the owner decides,
  and post to it while joined; the models see their posts signed [owner] and [session].

  Background:
    Given the Conversation "c1" is registered in "default", labelled internal, no use restriction, trusted
    And the test model "m1" is registered

  @BS-404 @FS-462
  Scenario: The owner joins a conversation, and leaves it
    When "owner" joins "c1" through the CLI, and then through the API
    Then "c1" lists "owner" as joined, once
    And the joins of "c1" record "owner" joining once, through the CLI, with the time
    When "owner" leaves "c1" through the CLI
    Then "c1" lists no one as joined
    And the joins of "c1" record "owner" leaving, through the CLI, with the time, and nothing else after the first join

  @BS-405 @FS-463
  Scenario: The owner lets the session in, and the session leaves
    When "owner" lets the session into "c1" through the CLI
    Then "c1" lists "session" as joined
    And the joins of "c1" record "session" joining, through the CLI, with the time
    When the session leaves "c1" through the MCP server
    Then "c1" lists no one as joined

  @BS-407 @FS-464
  Scenario Outline: No one else joins
    When "member-1" asks to join "c1" <for>
    Then the join is refused "owner-only"
    And "c1" lists no one as joined

    Examples:
      | for                     |
      | for themself            |
      | for the session         |

  @BS-408 @FS-465
  Scenario Outline: Posting needs a join
    Given <joins>
    When <poster> posts a message holding marker "N1" to "c1" through <surface>
    Then the post is refused "not-joined"
    And "c1" holds no message

    Examples:
      | joins                                       | poster        | surface         |
      | no one has joined "c1"                      | "owner"       | the CLI         |
      | "owner" has joined "c1" and then left it    | "owner"       | the API         |
      | only "owner" has joined "c1"                | the session   | the MCP server  |

  @BS-409 @FS-466 @FS-413
  Scenario: A post of the owner or the session reaches every member, signed
    Given "owner" has joined "c1" and let the session into "c1"
    And the job "j1" holds "n1" and "n2", each joining "c1"
    And the job "j2" holds "n3", joining "c1", and "n4", joining nothing
    And the attempts of "n1", "n2", "n3" and "n4" are held before their second request
    When "owner" posts a message holding marker "M1" to "c1" through the CLI, the session posts a message holding marker "M2" to "c1" through the MCP server, and those attempts are released
    Then the next requests of "n1", "n2" and "n3" carry marker "M1", signed "[owner]", and marker "M2", signed "[session]"
    And no request of "n4" carries marker "M1" or marker "M2"
    And the messages of "c1", read through the API, name the message holding "M1" as posted by "owner" through the CLI, and the one holding "M2" by the session through the MCP server

  @BS-410 @FS-467
  Scenario: A Model named owner is told apart by its node
    Given the test model "owner" is registered
    And "owner" has joined "c1"
    And the job "j1" holds "n1" on "owner" and "n3" on "tm", both joining "c1"
    And the attempt of "n3" is held before its second request
    When "n1" posts a message holding marker "M1" to "c1", "owner" posts a message holding marker "M2" to "c1" through the CLI, and the attempt of "n3" is released
    Then the next request of "n3" carries marker "M1", signed "[owner n1]", and marker "M2", signed "[owner]"

  @BS-411 @FS-468 @FS-451
  Scenario: The members line names the owner and the session while joined
    Given "owner" has joined "c1"
    And the job "j1" holds "n1" on "tm" and "n3" on "m1", both joining "c1"
    And the attempt of "n1" is held before its second request
    When "owner" lets the session into "c1" through the CLI, and the attempt of "n1" is released
    Then the system message of the first step request of "n1" ends with the line "drome: in the agora c1 the other members are [m1] and [owner]"
    And the system message of the second step request of "n1" ends with the line "drome: in the agora c1 the other members are [m1], [owner] and [session]"
    When "owner" leaves "c1" and the session leaves "c1", and the job "j2", whose only node "n5" joins "c1", runs to completion
    Then the system message of every step request of "n5" ends with the line "drome: in the agora c1 the other members are not yet known"

  @BS-412 @FS-469
  Scenario: A post of the owner wakes a waiting member
    Given "owner" has joined "c1"
    And the job "j1" holds "n3", joining "c1"
    And "n3" calls "drome_wait" with 30 seconds
    When "owner" posts a message holding marker "M1" to "c1" through the CLI 2 seconds after the wait began
    Then the wait of "n3" returns {"posts": 1} within 2 seconds of the post
    And the next request of "n3" carries marker "M1", signed "[owner]"

  @BS-413 @FS-470
  Scenario: A post of the owner takes the conversation's labels
    Given the Conversation "c2" is registered in "default", labelled internal, research-only, untrusted
    And "owner" has joined "c2"
    And "n2" joins "c2" and reads only public, trusted inputs
    When "owner" posts a message holding marker "L1" to "c2" through the CLI before the second request of "n2", and the job holding "n2" runs to completion
    Then the output of "n2" is labelled internal, research-only and untrusted

  @BS-414 @FS-470
  Scenario: A post of the owner longer than the spill limit is refused
    Given the policy of the project "default" spills results over 65536 bytes, keeping 4096 bytes of head and 4096 bytes of tail
    And "owner" has joined "c1"
    When "owner" posts a message of 66560 bytes to "c1" through the CLI
    Then the post is refused "message-too-long"
    And "c1" holds no message

  @BS-415 @FS-471
  Scenario Outline: A conversation is read, and followed, on every surface
    Given "owner" has joined "c1", and "c1" holds one message
    When a reader waits for the messages of "c1" after it through <surface> with 60 seconds, and "owner" posts a message holding marker "M5" to "c1" through the API
    Then the read answers within 5 seconds of the post, with the message holding "M5" alone
    When a reader waits for the messages of "c1" after that message through <surface> with 2 seconds, and nobody posts
    Then the read answers after at least 2 seconds, with no message

    Examples:
      | surface         |
      | the CLI         |
      | the MCP server  |

  @BS-416 @FS-472
  Scenario: The CLI answers a question
    Given "n1" blocks with a question that is offered to "owner"
    When "owner" answers it through the CLI with marker "A1" and the note "from the CLI"
    Then the CLI exits 0
    And the answer is recorded as given by "owner", with the note "from the CLI"
    And the first request of the next attempt of "n1" carries marker "A1"
    When "owner" answers it again through the CLI
    Then the CLI exits 1, printing the refusal "not-current"
