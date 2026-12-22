@area-4.8
Feature: Requests to the session or the owner
  A node asks the session, or the owner, for what it lacks, and the attempt the response starts
  reads it; the node stays in drome's runtime.

  Background:
    Given drome is started with no notification channel
    And the test model "tm" is registered
    And the tools "probe-reads" of class "reads" and "probe-acts" of class "acts" are registered
    And a job "j1" with the nodes "n1", "n2", "n3" and "n4" on "tm", whose policy names "owner" as its approver

  @BS-477 @FS-518
  Scenario: A node asks with end
    When "tm" responds to "n1" with a call to drome's "end" tool with class "request", to "session", reason "M-R" and expects {"type": "object", "required": ["path"]}
    Then the attempt of "n1" ends "blocked" with no failure class
    And "n1" has one open question whose to is "session", whose expects is {"type": "object", "required": ["path"]} and whose needed text holds "M-R"
    And no request of "n1" offers a tool "drome_fail"

  @BS-478 @FS-518
  Scenario Outline: A request end cannot carry is a tool error
    When "tm" responds to "n2" with a call to drome's "end" tool <arguments>, and then a final answer
    Then the call is answered "bad-arguments"
    And "n2" raises no question and its attempt ends with its final answer

    Examples:
      | arguments                                  |
      | with class "request" and no to             |
      | with class "request" and to "nobody"       |
      | with class "capability" and to "owner"     |
      | with class "request", to "owner" and expects "not a schema" |

  @BS-479 @FS-519
  Scenario: A request is not a failure
    Given the test models "m1" and "m2" are registered
    And "n1" is a derivation node with the tool "probe-reads" and the model "m1"
    And "n1" declares the escalation pool "m1" and "m2"
    And the policy of "j1" allows escalation to "m1" and "m2"
    And the policy of "j1" sets a block limit of 3
    And "n1" raises a request to the session, which the session responds to, and then a second, which the session responds to
    When the attempt of "n1" raises a third request to the session
    Then the attempts the two responses start run on "m1"
    And no attempt of "n1" has a failure class
    And the third request's only offer is to "owner", made when it is raised
    And the report of "j1" lists the three requests among its questions, each with to "session"

  @BS-480 @FS-520
  Scenario: A request to the session passes to the owner
    Given the policy of "j1" sets questions.agentSeconds to 60
    And "n1" declares a resolver
    And "n1" raises a request to the session
    And the session reads the requests as the session, which hold its entry offered to "session"
    And "owner" reads the requests as the owner, which hold no entry
    When the test clock moves 61 seconds
    Then the session reads the requests as the session, which hold no entry
    And "owner" reads the requests as the owner, which hold its entry offered to "owner"
    And the offers of the question are to "session", then to "owner"
    And no attempt of the resolver of "n1" is recorded

  @BS-481 @FS-521
  Scenario: A request to the owner is offered to the owner alone
    Given drome is started with a scheduling agent
    And "n1" declares a resolver
    When "n1" raises a request to the owner
    Then the question's only offer is to "owner", made when it is raised
    And "owner" reads the requests as the owner, which hold its entry offered to "owner"
    And no attempt of the resolver of "n1" and no offer to the scheduling agent is recorded

  @BS-482 @FS-522
  Scenario Outline: requests reads the inbox, on every surface
    Given "n1" raises a request to the session and "n2" a request to the owner
    When "owner" reads the requests through <surface> as the session, as the owner, and naming no one
    Then the read as the session holds the entry of "n1" alone, with to "session"
    And the read as the owner holds the entry of "n2" alone, with to "owner"
    And the read naming no one holds both entries

    Examples:
      | surface            |
      | the API            |
      | the CLI            |
      | the MCP server     |
      | the Python client  |

  @BS-483 @FS-522 @FS-523
  Scenario: inbox and answer are no more
    Given "n1" calls drome's "end" tool with class "underspecified", and its question is offered to "owner"
    When "owner" requests "GET /v0/inbox", and posts to the "answer" route of the question of "n1" with marker "M-A"
    Then both are answered 404
    And the question of "n1" stays open
    And the tools of "drome mcp" name neither "inbox" nor "answer"
    And the usage of the CLI names neither "inbox" nor "answer"

  @BS-484 @FS-523
  Scenario Outline: response answers a question, on every surface
    Given <node> calls drome's "end" tool with class "underspecified", and its question is offered to "owner"
    When "owner" responds to the question of <node> through <surface> with marker <marker> and the note "N"
    Then the response is recorded as the owner's, with the note "N" and the surface <recorded>
    And the first request of the next attempt of <node> carries marker <marker>

    Examples:
      | node | surface                              | marker | recorded |
      | "n1" | the API                              | "M-1"  | "api"    |
      | "n2" | the CLI                              | "M-2"  | "cli"    |
      | "n3" | the MCP server as the owner          | "M-3"  | "mcp"    |
      | "n4" | the Python client                    | "M-4"  | "api"    |

  @BS-485 @FS-524
  Scenario Outline: The session responds only to a request offered to it
    Given "n1" raises a request to the session, "n2" a request to the owner, and "n3", granted "probe-acts" under an approval, proposes a call to it
    When the session responds to <question> through the MCP server <how>
    Then the response is refused <refusal>
    And that question stays open, and no response is recorded

    Examples:
      | question                  | how             | refusal               |
      | the approval of "n3"      |                 | "reserved-for-person" |
      | the request of "n2"       |                 | "not-offered"         |
      | the request of "n1"       | as "nobody"     | "bad-as"              |

  @BS-486 @FS-524
  Scenario Outline: A response to a request to the session
    Given "n1" raises a request to the session
    When <responder> responds to the request of "n1" with marker "M-S" through the MCP server <how>
    Then the response is recorded with by kind <kind> and the surface "mcp"
    And the first request of the next attempt of "n1" carries marker "M-S"

    Examples:
      | responder   | how              | kind      |
      | the session |                  | "session" |
      | "owner"     | as the owner     | "person"  |

  @BS-487 @FS-525
  Scenario Outline: A response meets its request's form
    Given "n1" raises a request to the session with expects {"type": "object", "required": ["path"]}
    When the session responds to the request of "n1" with <response>
    Then <outcome>

    Examples:
      | response                                                     | outcome                                                                   |
      | "not json"                                                   | the response is refused "bad-response", and the question stays open       |
      | {"file": "a"}                                                | the response is refused "bad-response", and the question stays open       |
      | a JSON object holding "path", 1 KiB longer than the spill limit | the response is refused "response-too-long", and the question stays open |
      | {"path": "src/main.rs"}                                      | the first request of the next attempt of "n1" carries "src/main.rs"       |

  @BS-488 @FS-526
  Scenario Outline: The session's response is untrusted
    Given <node> reads an artifact labelled trusted
    And <node> raises a request to the session
    When <responder> responds to the request of <node> through the MCP server <how>, and the next attempt of <node> gives a final answer
    Then the output of <node> is labelled <label>

    Examples:
      | node | responder   | how          | label       |
      | "n1" | the session |              | "untrusted" |
      | "n2" | "owner"     | as the owner | "trusted"   |

  @BS-669 @FS-526
  Scenario Outline: A request adds no label, and a response only what its responder adds
    Given <node> is a derivation node on "tm", a Model not marked outside
    And <node> reads an artifact labelled public, trusted and with no use restriction
    And <node> raises a request to the session
    When <responder> responds to the request of <node> through the MCP server <how>, and the next attempt of <node> gives a final answer
    Then the catalogue entry of the "end" call of <node> carries no use restriction
    And the question of <node> carries no use restriction
    And the output of <node> carries no use restriction
    And the output of <node> is labelled <label>

    Examples:
      | node | responder   | how          | label       |
      | "n1" | the session |              | "untrusted" |
      | "n2" | "owner"     | as the owner | "trusted"   |

  @BS-489 @FS-527
  Scenario: The report and the receipt name who responded
    Given "n1" raises a request to the session
    When the session responds to the request of "n1" through the MCP server, and the next attempt of "n1" gives the result, which is accepted
    Then the report of "j1" lists the request with to "session", responded by "session" through "mcp"
    And the receipt of the result lists the request of "n1" with to "session", responded by "session" through "mcp"
    And the spend of "j1" equals that of its model calls

  @BS-490 @FS-528
  Scenario: response says whose word as owner needs
    When an MCP client starts "drome mcp" and lists its tools
    Then the description of "response" holds the sentence "Use as owner only when the owner has said so in chat."
    And the description of "response" holds the sentence "With as owner, respond only with the owner's own words, unchanged."

  @BS-491 @FS-529
  Scenario: drome-create-job responds to the session's requests
    When the client skill "drome-create-job" is read through the API
    Then its text under "Requests to the session" contains "requests" and "response"
    And its text under "Requests to the session" holds the sentence "Respond as the session only to a request offered to the session, and relay every other one to the person."

  @BS-492 @FS-530
  Scenario Outline: A message is read with the tag drome signs it with
    Given the Conversation "c1" is registered in "default", labelled internal, no use restriction, trusted
    And the test model "m1" is registered
    And "owner" has joined "c1" and let the session into "c1"
    And the job "j2" holds "n5" and "n6" on "tm" and "n7" on "m1", all joining "c1"
    When "n5" posts a message holding marker "M1" to "c1", "n7" posts a message holding marker "M3" to "c1", "owner" posts a message holding marker "M5" to "c1" through the API, and the session posts a message holding marker "M6" to "c1" through the MCP server
    Then the messages of "c1", read through <surface>, give the message holding "M1" the tag "tm n5", "M3" the tag "m1", "M5" the tag "owner" and "M6" the tag "session"

    Examples:
      | surface           |
      | the API           |
      | the Python client |
      | the CLI           |
      | the MCP server    |
