@area-9.4
Feature: The owner and the session join through MCP
  drome's MCP server joins, leaves and posts as the owner or as the session, on the owner's word
  in chat, so that both talk in a conversation from the session.

  Background:
    Given the Conversation "c1" is registered in "default", labelled internal, no use restriction, trusted

  @BS-406 @FS-463 @FS-473
  Scenario: The session joins through the MCP server
    When an MCP client starts "drome mcp" and lists its tools
    Then the tools include "join", "leave", "post" and "messages", and "join", "leave" and "post" each take "as"
    When the session joins "c1" through the MCP server
    Then "c1" lists "session" as joined
    And the joins of "c1" record "session" joining, through the MCP server, with the time

  @BS-417 @FS-473 @FS-462
  Scenario: The owner and the session join and leave through the MCP server
    When "owner" joins "c1" through the MCP server as the owner
    Then "c1" lists "owner" as joined
    When the session joins "c1" through the MCP server
    Then "c1" lists "owner" and "session" as joined
    When "owner" leaves "c1" through the MCP server as the owner
    Then "c1" lists "session" as joined
    When the session leaves "c1" through the MCP server
    Then "c1" lists no one as joined
    And the joins of "c1" record "owner" joining, "session" joining, "owner" leaving and "session" leaving, each through the MCP server, and nothing else

  @BS-418 @FS-473
  Scenario Outline: A join or a leave as anyone else is refused
    Given "owner" has joined "c1"
    When the session asks to <action> "c1" through the MCP server as "nobody"
    Then the <action> is refused "bad-as"
    And "c1" lists "owner" as joined, once

    Examples:
      | action |
      | join   |
      | leave  |

  @BS-419 @FS-474 @FS-466
  Scenario: The owner posts through the MCP server, signed [owner]
    Given "owner" has joined "c1" through the MCP server as the owner
    And the job "j1" holds "n1", joining "c1"
    And the attempt of "n1" is held before its second request
    When "owner" posts a message holding marker "M1" to "c1" through the MCP server as the owner, and the attempt of "n1" is released
    Then the next request of "n1" carries marker "M1", signed "[owner]"
    And the messages of "c1", read through the API, name the message holding "M1" as posted by "owner" through the MCP server

  @BS-420 @FS-474 @FS-465
  Scenario Outline: A post through the MCP server needs the join of whom it is posted as
    Given <joins>
    When <poster> posts a message holding marker "N1" to "c1" <how>
    Then the post is refused <refusal>
    And "c1" holds no message

    Examples:
      | joins                              | poster      | how                                    | refusal      |
      | only "owner" has joined "c1"       | the session | through the MCP server                 | "not-joined" |
      | only the session has joined "c1"   | "owner"     | through the MCP server as the owner    | "not-joined" |
      | only "owner" has joined "c1"       | "owner"     | through the MCP server as "nobody"     | "bad-as"     |

  @BS-421 @FS-475
  Scenario: The tools say whose word as owner needs
    When an MCP client starts "drome mcp" and lists its tools
    Then the descriptions of "join", "leave" and "post" each hold the sentence "Use as owner only when the owner has said so in chat."
    And the description of "post" holds the sentence "With as owner, post only the owner's own words, unchanged."
