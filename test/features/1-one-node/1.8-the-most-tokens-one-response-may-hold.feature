@area-1.8
Feature: The most tokens one response may hold
  A node may bound each of its responses: drome asks the server for that limit, sets none
  otherwise, and a response cut at a limit is the model's failure, not the server's.

  Background:
    Given the test model "tm" is registered
    And the test model "tm" has a context window of 32768 tokens

  @BS-395 @FS-452 @FS-453
  Scenario: A node's maxTokens is sent with each of its step requests, and nothing otherwise
    Given a job "j1" with the nodes "n1" and "n2"
    And the tool "probe-reads" of class "reads" is registered
    And "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And "n2" is a derivation node with the tool "probe-reads" and the model "tm"
    And "n1" declares a maximum of 4000 tokens per response
    And "n1" declares a context budget of 8000 tokens
    And "tm" responds with 6 calls to "probe-reads", each response also holding 2000 tokens of text, and then a final answer
    When the job "j1" runs to completion
    Then "tm" received at least one summary request
    And every step request of "n1" that "tm" received carries the response limit "max_tokens" of 4000
    And no summary request of "n1" carries a response limit
    And no request of "n2" carries a response limit

  @BS-396 @FS-454 @FS-92
  Scenario: A response cut at its length ends the attempt capability
    Given a job "j1" with one node "n1"
    And "n1" is a derivation node with the model "tm"
    And "n1" declares a maximum of 50 tokens per response
    And "tm" answers with 50 tokens of text and the finish reason "length"
    When "n1" runs
    Then the failure class of the attempt of "n1" is "capability" from source "structural"
    And the response "tm" sent is recorded, with the finish reason "length"

  @BS-397 @FS-455
  Scenario Outline: A maxTokens beyond the Model's window is refused
    When a job whose node on "tm" declares a maximum of <limit> tokens per response is submitted
    Then <outcome>

    Examples:
      | limit | outcome                                          |
      | 32768 | the job is admitted                              |
      | 32769 | the job is rejected, the reason naming the node  |
  @BS-936 @FS-945
  Scenario: A Model's responseLimit names the field the limit is sent under
    Given the test model "tm2" is registered, declaring the response limit "max_completion_tokens"
    And a job "j1" with one node "n1"
    And "n1" is a derivation node with the model "tm2"
    And "n1" declares a maximum of 4000 tokens per response
    When "n1" runs
    Then every step request of "n1" that "tm2" received carries the response limit "max_completion_tokens" of 4000
    And no request "tm2" received carries "max_tokens"

  @BS-937 @FS-946
  Scenario: responseLimit is refused on Claude Code's wire
    When a Model at "claude-code:" declaring the response limit "max_tokens" is applied
    Then it is refused, the reason naming "responseLimit"
