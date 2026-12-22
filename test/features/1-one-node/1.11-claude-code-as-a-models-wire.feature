@area-1.11
Feature: Claude Code as a model's wire
  A Model whose endpoint is claude-code: is answered by claude -p, run by the gateway once per
  request; claude reaches Anthropic only through the gateway, which records what Anthropic
  receives, and drome makes every tool call.

  @BS-493 @FS-531
  Scenario Outline: A Model on Claude Code's wire names its version and no credential
    When the Model "<model>" is registered with <declared>
    Then the registration is <outcome>

    Examples:
      | model | declared                                                                   | outcome                                          |
      | cc    | the endpoint "claude-code:" and no Claude Code version                     | refused, the reason naming the field "claudeCode" |
      | cc    | the endpoint "claude-code:", the Claude Code version "2.1.316" and a credential | refused, the reason naming the field "credential" |
      | cc    | the endpoint "claude-code:" and the Claude Code version "2.1.316"          | accepted                                         |
      | m1    | an https endpoint and the Claude Code version "2.1.316"                    | refused, the reason naming the field "claudeCode" |

  @BS-494 @FS-532
  Scenario: The gateway runs one claude per request, with its arguments and nothing of the host
    Given a job "j1" with one node "n1"
    And the Model "cc" is registered on Claude Code's wire
    And "n1" is a derivation node with the model "cc"
    When the job holding "n1" runs to completion
    Then each request of "n1" ran one fake claude, with the arguments and environment area 1.11 lists
    And each fake claude's working folder and home folder were empty, and are gone
    And no fake claude's environment holds "CLAUDE_CODE_MAX_OUTPUT_TOKENS"
    And "n1" is recorded "success"

  @BS-495 @FS-532
  Scenario: A node's maxTokens reaches claude as its output limit
    Given a job "j1" with one node "n1"
    And the Model "cc" is registered on Claude Code's wire
    And "n1" is a derivation node with the model "cc" and the budget's maxTokens 4000
    When the job holding "n1" runs to completion
    Then every fake claude's environment holds "CLAUDE_CODE_MAX_OUTPUT_TOKENS" as "4000"

  @BS-496 @FS-533
  Scenario: The second request is sent to claude as a transcript
    Given a job "j1" with one node "n1"
    And the Model "cc" is registered on Claude Code's wire
    And the tool "probe-reads" of class "reads" is registered
    And "n1" is a derivation node with the tool "probe-reads" and the model "cc"
    And "cc" answers the first request of "n1" with a call to "probe-reads", and the second with text
    When the job holding "n1" runs to completion
    Then the first fake claude's prompt is the task of "n1" alone
    And the second fake claude's prompt holds the opening line, the task in a user tag, the call in a tool_call tag, its result in a tool_result tag and the closing line, in that order
    And each fake claude's system prompt file holds its request's system message, byte for byte

  @BS-497 @FS-534
  Scenario: claude logs in with the login in drome's state directory, which no record holds
    Given a job "j1" with one node "n1"
    And the Model "cc" is registered on Claude Code's wire
    And the folder "claude-code" of drome's state directory holds a login with marker "M-L"
    And "n1" is a derivation node with the model "cc"
    When the job holding "n1" runs to completion
    Then every fake claude's "CLAUDE_CONFIG_DIR" is the folder "claude-code" of drome's state directory
    And the fake Anthropic API received "M-L" as the bearer token
    And neither the job log nor the store holds "M-L"

  @BS-498 @FS-535
  Scenario: What Anthropic receives is recorded and rebuilt
    Given a job "j1" with one node "n1"
    And the Model "cc" is registered on Claude Code's wire
    And the fake claude makes two requests to Anthropic for each step
    And "n1" is a derivation node with the model "cc"
    When the job holding "n1" runs to completion
    Then the log of "n1"'s attempt holds every request the fake Anthropic API received, with its response
    And each request rebuilt equals the one the fake Anthropic API received, byte for byte, but for its redacted credentials
    And no record holds the bearer token

  @BS-499 @FS-536
  Scenario Outline: claude reaches only its login's refresh through the gateway's proxy
    Given a job "j1" with one node "n1"
    And the Model "cc" is registered on Claude Code's wire
    And the fake claude connects through its proxy to "<host>" on port 443
    And "n1" is a derivation node with the model "cc"
    When the job holding "n1" runs to completion, every outbound connection at drome's host captured
    Then the connection to "<host>" is <outcome> and recorded in the log of "n1"'s attempt, with its host and outcome
    And every connection captured is a recorded call

    Examples:
      | host               | outcome      |
      | platform.claude.com | let through |
      | example.test       | refused      |

  @BS-500 @FS-537
  Scenario: Claude's tool calls come back to drome, and the stub runs none
    Given a job "j1" with one node "n1"
    And the Model "cc" is registered on Claude Code's wire
    And "n1" joins "c1"
    And the fake claude ends a message with calls to "mcp__drome__drome_post" and "mcp__drome__drome_wait", calls tools/call on the stub, and writes a marker file 3 seconds later unless stopped
    When the job holding "n1" runs to completion
    Then the tools the stub listed are those of the request, by name and parameters
    And the stub answered tools/call with an error
    And the recorded response holds the calls "drome_post" and "drome_wait", with finish reason "tool_calls"
    And drome made the calls "drome_post" and "drome_wait"
    And no marker file was written

  @BS-501 @FS-538
  Scenario Outline: An error from Claude Code is classed by what Anthropic answered
    Given a job "j1" with one node "n1"
    And the Model "cc" is registered on Claude Code's wire
    And <answer>
    And "n1" is a derivation node with the model "cc" that declares no transient retry
    When the job holding "n1" runs to completion
    Then the attempt of "n1" is classed <class>, with source "structural"

    Examples:
      | answer                                                                  | class                 |
      | the fake Anthropic API answers every request with status 429            | "transient"           |
      | the fake Anthropic API answers every request with status 529            | "transient"           |
      | the fake Anthropic API answers every request with status 401            | "policy"              |
      | the fake Anthropic API answers every request with status 400 and "prompt is too long" | "capability"          |
      | the fake claude reports "Not logged in" before any request              | "policy"              |

  @BS-502 @FS-539
  Scenario Outline: A claude of another version is not run for the request
    Given a job "j1" with one node "n1"
    And the Model "<model>" is registered on Claude Code's wire, with the Claude Code version "<version>"
    And "n1" is a derivation node with the model "<model>"
    When the job holding "n1" runs to completion
    Then <outcome>

    Examples:
      | model | version | outcome                                                                                       |
      | cc    | 2.1.316 | "n1" is recorded "success"                                                                    |
      | cc2   | 2.1.400 | "n1" is recorded "failed" with class "policy", naming "2.1.316" and "2.1.400", and the fake Anthropic API received no request |

  @BS-503 @FS-540
  Scenario: Spend is priced from what Anthropic counted, and claude's cost is recorded beside it
    Given a job "j1" with one node "n1"
    And the Model "cc" is registered on Claude Code's wire, priced 1 and 5 US dollars per million input and output tokens
    And the fake Anthropic API answers a step's two requests with the usages 100, 50, 30, 20 and 10, 0, 180, 5
    And the fake claude reports the cost 0.0042
    And "n1" is a derivation node with the model "cc"
    When the job holding "n1" runs to completion
    Then the spend of the first call of "n1" records 370 input and 25 output tokens, priced 0.000495 US dollars
    And the first call of "n1" records 0.0042 as the cost claude reported

  @BS-504 @FS-541
  Scenario Outline: A claude that ends mid-answer leaves a cut-off response
    Given a job "j1" with one node "n1"
    And the Model "cc" is registered on Claude Code's wire, with a timeout of 2 seconds
    And the fake claude writes "partial" and then <ends>
    And "n1" is a derivation node with the model "cc" that declares no transient retry
    When the job holding "n1" runs to completion
    Then the response of "n1"'s attempt is recorded as an error holding "partial"
    And the attempt of "n1" is classed "transient", with source "structural"
    And no fake claude is running

    Examples:
      | ends                         |
      | exits with status 1          |
      | falls silent for 5 seconds   |
