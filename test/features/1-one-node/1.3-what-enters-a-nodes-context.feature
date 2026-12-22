@area-1.3
Feature: What enters a node's context
  A node's context is assembled by drome within a budget, from parts drome recorded, never
  accumulated.

  Background:
    Given a job "j1" with one node "n1"
    And the tool "probe-reads" of class "reads" is registered
    And the test model "tm" is registered
    And "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And "n1" has instructions with marker "M-I", the skill "sk" with marker "M-S" and a task with marker "M-T"

  @BS-36 @FS-62
  Scenario: Every request can be rebuilt from the record
    Given "tm" responds with 3 calls to "probe-reads" and then a final answer
    When "n1" runs to completion
    Then for every request "tm" received, drome's rebuild of it is identical byte for byte

  @BS-38 @FS-65
  Scenario: Stable parts come first
    Given "tm" responds with 2 calls to "probe-reads" and then a final answer
    When "n1" runs to completion
    Then in every request "tm" received, the markers appear in the order "M-I", "M-S", "M-T", then the working history

  @BS-39 @FS-66 @FS-69 @FS-71
  Scenario: A request stays within its budget, keeps its instructions and task, and keeps calls with their results
    Given "n1" declares a context budget of 8000 tokens
    And "probe-reads" returns results of 3000 tokens each
    And "tm" responds with 10 calls to "probe-reads" and then a final answer
    When "n1" runs to completion
    Then every request "tm" received is at most 8000 tokens as the gateway counts them
    And every request "tm" received contains the instructions and the task in full
    And every call id in every request "tm" received appears once as a call and once as a result

  @BS-40 @FS-70 @FS-75
  Scenario: Pruning removes the oldest tool results, and only then summarises
    Given "n1" declares a context budget that forces pruning after the fourth call
    And "tm" responds with 8 calls to "probe-reads", each result with its own marker, and then a final answer
    When "n1" runs to completion
    Then no request "tm" received carries a summary while it carries a tool result that could be removed
    And the tool results missing from each request "tm" received are the oldest ones
    And every summary in a request "tm" received equals the stored output of a settled model request of the same attempt

  @BS-41 @FS-67 @FS-68
  Scenario Outline: An auto budget resolves to the policy's default, or to the model's window
    Given the test model "tm" has a context window of 32768 tokens
    And the policy of "j1" <declares> a default context budget of 8000 tokens
    And "n1" declares a context budget of "auto"
    And "tm" responds with 4 calls to "probe-reads" and then a final answer
    When "j1" is submitted
    Then "j1" is admitted
    And every request "tm" received is at most <limit> tokens as the gateway counts them
    And lineage records <limit> as the budget of "n1"

    Examples:
      | declares    | limit |
      | declares    | 8000  |
      | declares no | 32768 |

  @BS-42 @FS-79 @FS-80
  Scenario: What an attempt remembers survives pruning, but not the attempt
    Given "n1" declares a context budget that forces pruning after the fourth call
    And "tm" responds with a call to drome's "remember" tool saving marker "M-R", then 8 calls to "probe-reads"
    And drome stopped at P2 on the request of "n1" to "tm" after its eighth call to "probe-reads"
    When drome is restarted
    Then every request "tm" received after the save in the first attempt contains "M-R"
    And no request of the next attempt of "n1" contains "M-R"

  @BS-43 @FS-72 @FS-73
  Scenario: A large tool result is spilled to the store
    Given the policy of "j1" spills results over 65536 bytes, keeping 4096 bytes of head and 4096 bytes of tail
    And "probe-reads" returns a result of 1048576 random bytes
    And "tm" responds with call "c1" to "probe-reads" and then a final answer
    When "n1" runs to completion
    Then the request after "c1" carries the first 4096 and the last 4096 bytes of the result, and a reference
    And the request after "c1" carries no other byte of the result
    And the reference resolves in the store to content whose digest equals the digest of the result

  @BS-44 @FS-74
  Scenario: Compaction changes what is sent, not what is stored
    Given "n1" declares a context budget that forces compaction
    And the digests of every job-log record and stored artifact of "j1" have been taken after each append
    When "n1" runs to completion
    Then every record and artifact whose digest was taken is still present with the same digest

  @BS-45 @FS-76 @FS-77
  Scenario Outline: An overflow is retried once, and only if compaction changed the request
    Given "tm" responds with <calls> calls to "probe-reads" and then a final answer
    And "tm" rejects as too long <rejections> after those calls
    And the current attempt of "n1" is "a1"
    When "n1" runs
    Then "tm" has received <requests> requests for the step after those calls
    And the recorded outcome of attempt "a1" is "<outcome>"

    # Compaction can shrink a request that holds tool results; it cannot shrink the first
    # request, which holds only the node's fixed parts (FS-69, FS-344). Decided by the owner,
    # 2026-09-25, from area 1.3's test session.
    Examples:
      | calls | rejections             | requests | outcome |
      | 3     | the next request only  | 2        | success |
      | 0     | the next request only  | 1        | failed  |
      | 3     | the next two requests  | 2        | failed  |

  @BS-663 @FS-75
  Scenario: A summary request holds one user message, which a model requiring one answers
    Given "n1" declares a context budget of 8000 tokens
    And "tm" refuses with status 500 every request that holds no "user" message
    And "tm" responds with 6 calls to "probe-reads", each result with its own marker and each response also holding 2000 tokens of text, and then a final answer
    When "n1" runs to completion
    Then "tm" received at least one summary request
    And every summary request "tm" received holds a "system" message beginning "drome: summarise" and exactly one "user" message
    And the "user" message of every summary request holds the markers of the results it replaces
    And "tm" answered every summary request
    And every summary in a request "tm" received equals the stored output of a settled model request of the same attempt
    And the recorded outcome of the attempt of "n1" is "success"

  # Issue #280: llama.cpp's server rejects an overflow with this body, a 400:
  # {"code":400,"message":"request (34087 tokens) exceeds the available context size (32768
  # tokens), try increasing it","n_ctx":32768,"n_prompt_tokens":34087,"type":"exceed_context_size_error"}
  @BS-664 @FS-76
  Scenario: llama.cpp's too-long rejection is retried once, compacted
    Given "tm" responds with 3 calls to "probe-reads" and then a final answer
    And "tm" rejects as too long, in llama.cpp's form, the next request only after those calls
    And the current attempt of "n1" is "a1"
    When "n1" runs
    Then "tm" has received 2 requests for the step after those calls
    And the second of them differs from the first
    And the recorded outcome of attempt "a1" is "success"

  @BS-665 @FS-77 @FS-92
  Scenario Outline: A second overflow fails the attempt capability, and the node escalates or asks
    Given "n1" is a derivation node with the tool "probe-reads" and the model "m1"
    And "n1" declares <pool>
    And the policy of "j1" allows escalation to "m1" and "m2"
    And "m1" responds with 3 calls to "probe-reads" and then a final answer
    And "m1" rejects as too long, in <form>, the next two requests after those calls
    And "m2" responds with a final answer
    And the current attempt of "n1" is "a1"
    When "n1" runs
    Then the recorded outcome of attempt "a1" is "failed", class "capability" with source "structural"
    And <after>
    And "j1" has not failed

    Examples:
      | pool                              | form             | after                                                     |
      | the escalation pool "m1" and "m2" | OpenAI's form    | the next attempt of "n1" uses the model "m2" and succeeds |
      | the escalation pool "m1" and "m2" | llama.cpp's form | the next attempt of "n1" uses the model "m2" and succeeds |
      | no escalation pool                | llama.cpp's form | "n1" has exactly 1 open question, addressed to a person   |

  @BS-46 @FS-78
  Scenario: The budget warning comes with the first request past the warning fraction
    Given the policy of "j1" sets a warning fraction of 0.7
    And "n1" declares a context budget of 8000 tokens
    And "tm" responds with calls to "probe-reads" whose results grow the request past 5600 tokens by the fourth request
    When "n1" runs to completion
    Then the first request over 5600 tokens carries drome's budget warning
    And no earlier request carries it

  @BS-47 @FS-81
  Scenario: Nothing from policy or approval enters the context
    Given the policy of "j1" has a description with marker "M-P"
    And the tool "probe-acts" of class "acts" is registered
    And "n1" is also granted "probe-acts", declaring the approval mode "each"
    And "tm" responds with a call to "probe-acts" and then a final answer
    And "ta" allows the call, with a note holding marker "M-A"
    When "n1" runs to completion
    Then no request "tm" received contains "M-P" or "M-A"

  @BS-312 @FS-28 @FS-380
  Scenario: A tool the node may propose is shown, marked as a proposal only
    Given the tool "probe-acts" of class "acts" is registered
    And "n1" declares "probe-acts" under proposes
    And "tm" responds with 1 calls to "probe-reads" and then a final answer
    When "n1" runs to completion
    Then every request "tm" received carries the definition of "probe-acts", marked as a proposal only
    And no request "tm" received carries the definition of a tool "n1" may neither call nor propose

  @BS-254 @FS-344
  Scenario: A node whose fixed parts do not fit its budget is rejected
    Given the skill "sk-big" holds 6000 tokens of text for the model "tm"
    And "n2" is a derivation node with the model "tm", a context budget of 8000 tokens, instructions and a task of 3000 tokens together, and the skill "sk-big"
    And "n3" is a derivation node with the model "tm", a context budget of 8000 tokens, instructions and a task of 3000 tokens together, and no skill
    When the job "j2" holding "n2" and "n3" is submitted
    Then "j2" is rejected
    And the rejection names "n2"
    And no attempt of "n2" or "n3" starts
    And a job holding only "n3" is admitted

  @BS-350 @FS-416
  Scenario: A request holds one system message, first
    Given "tm" responds with 1 calls to "probe-reads" and then a final answer
    When "n1" runs to completion
    Then every request "tm" received holds exactly one system message, its first
    And the system message of every request "tm" received holds the cache marker, then marker "M-I", then marker "M-S"
