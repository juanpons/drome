@area-1.5
Feature: Failure classes
  "Failed" is not one thing: the class decides the recovery, and the strictest evidence
  decides the class.

  Background:
    Given a job "j1" with one node "n1"
    And the tools "probe-reads" of class "reads" and "probe-acts" of class "acts" are registered
    And the test models "tm", "m1", "m2" and "m3" are registered
    And the current attempt of "n1" is "a1"

  @BS-56 @FS-90 @FS-91 @FS-92
  Scenario Outline: A structural fact decides the class
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And the structural fact "<fact>" holds for attempt "a1"
    When attempt "a1" ends
    Then attempt "a1" has exactly 1 failure class, "<class>", from source "structural"
    And the failure class record of "a1" references at least 1 evidence record

    # Each fact is one set-up of the test harness: the node's spend reaching its cap; the
    # loop detector firing; the execution unit failing to start; "tm" timing out,
    # rate-limiting the request, dropping the connection, answering 500 or 404 with a message, or
    # serving https with a certificate drome's host does not trust.
    Examples:
      | fact                    | class     |
      | spend cap reached       | budget    |
      | loop detector fired     | loop      |
      | unit failed to start    | transient |
      | model timed out         | transient |
      | model rate-limited      | transient |
      | model dropped connection | transient |
      | output failed its contract | capability |
      | model answered 500      | transient |
      | model answered 404      | policy    |
      | model's certificate untrusted | policy |

  @BS-57 @FS-93 @FS-105
  Scenario: A task may name its own failure
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And "tm" responds with a call to drome's "end" tool with class "underspecified" and reason "which repository?"
    When "n1" runs
    Then the failure class of attempt "a1" is "underspecified" from source "task"
    And the state of "n1" is "blocked"
    And "n1" has exactly 1 open question

  @BS-58 @FS-94
  Scenario: The classifier decides what nothing else does
    Given "n1" is a program node whose command exits with status 1 having emitted no output
    When attempt "a1" ends
    Then the failure class record of "a1" names the source "classifier"

  @BS-59 @FS-95
  Scenario: The strictest class wins
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And the policy of "j1" sets a loop threshold of 3
    And "tm" responds with the same call to "probe-reads" 3 times
    And "tm" then responds with that call a fourth time together with a call to "end" with class "transient"
    When "n1" runs
    Then the failure class of attempt "a1" is "loop" from source "structural"

  @BS-60 @FS-96 @FS-97 @FS-98 @FS-99
  Scenario: Transient failures are retried on the same configuration, with backoff, then go to a person
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And "n1" declares 2 transient retries with a base backoff of 2 seconds
    And "tm" drops the connection on every request
    When "n1" runs
    Then "n1" has exactly 3 attempts
    And every attempt of "n1" used the model "tm" and the input references of "a1"
    And the first retry started at least 2 seconds after "a1" failed
    And the second retry started at least 4 seconds after the first retry failed
    And the state of "n1" is "blocked"
    And "n1" has exactly 1 open question, addressed to a person

  @BS-61 @FS-100
  Scenario: Escalation chooses among the allowed models that have not failed
    Given "n1" is a derivation node with the tool "probe-reads" and the model "m1"
    And "n1" declares the escalation pool "m2", "m1" and "m3"
    And the policy of "j1" allows escalation to "m1", "m2" and "m3"
    And "m1" fails "a1" with class "capability"
    And "m2" fails the next attempt of "n1" with class "capability"
    When drome starts the next attempt of "n1"
    Then that attempt uses the model "m3"

  @BS-62 @FS-101 @FS-102
  Scenario Outline: Escalation stops at the pool or the cap, and then a person decides
    Given "n1" is a derivation node with the tool "probe-reads" and the model "m1"
    And "n1" declares the escalation pool <pool>, with at most <cap> escalations
    And the policy of "j1" allows escalation to "m1", "m2" and "m3"
    And every model fails "n1" with class "capability"
    When "n1" runs
    Then "n1" has exactly <attempts> attempts
    And the state of "n1" is "blocked"
    And "n1" has exactly 1 open question, addressed to a person

    Examples:
      | pool                  | cap | attempts |
      | "m1" and "m2"         | 2   | 2        |
      | "m1", "m2" and "m3"   | 1   | 2        |

  @BS-63 @FS-103 @FS-104
  Scenario: A policy failure is never retried, and the node fails
    Given "n1" is an effect node with the tool "probe-acts" and the model "tm", declaring the approval mode "each"
    And "ta" answers "deny"
    When "n1" reaches call "c1" to "probe-acts"
    Then "n1" has no attempt besides "a1"
    And the recorded outcome of "n1" is "failed"

  @BS-65 @FS-108 @FS-109
  Scenario: Spend stops at the cap, across attempts
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And every request to "tm" costs 0.10 US dollars
    And "n1" declares a cost cap of 0.30 US dollars and 1 transient retry
    And "tm" answers 2 requests and then drops the connection, and answers every request after that
    When "n1" runs
    Then "tm" has received exactly 3 requests from "n1" across all its attempts
    And the failure class of the last attempt of "n1" is "budget"
    And the state of "n1" is "blocked"

  @BS-66 @FS-110 @FS-111
  Scenario: An identical call past the threshold is stopped
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And the policy of "j1" sets a loop threshold of 3
    And "tm" responds with the call to "probe-reads" with arguments {"q": 1} on every request
    When "n1" runs
    Then "probe-reads" has received exactly 3 invocations
    And the failure class of attempt "a1" is "loop"
    And the state of "n1" is "blocked"

  @BS-67 @FS-110
  Scenario: Alternating calls are not a loop
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And the policy of "j1" sets a loop threshold of 3
    And "tm" responds with the call to "probe-reads" with arguments {"q": 1} and the call with arguments {"q": 2} in turn, 8 times
    When "n1" runs
    Then "probe-reads" has received 8 invocations
    And attempt "a1" has no failure class "loop"

  @BS-68 @FS-113 @FS-114 @FS-115
  Scenario Outline: A program's checkpoint carries over, and nothing else does
    Given "n1" is a program node declaring the checkpoint "state.json"
    And the command of "n1" writes the counter <counter> to "state.json" and a file at "scratch.txt", and then fails
    When drome starts the next attempt of "n1"
    Then that attempt reads the counter <counter> from "state.json"
    And that attempt finds no file at "scratch.txt"

    Examples:
      | counter |
      | 7       |

  @BS-703 @FS-724
  Scenario: An attempt that goes on in a new unit reads the checkpoint it wrote
    Given "n1" is a program node declaring the checkpoint "state.json"
    And the command of "n1" writes the counter 7 to "state.json" and then waits
    And drome is stopped while the attempt of "n1" waits
    When drome is restarted
    Then the attempt of "n1" goes on in a new unit
    And that attempt reads the counter 7 from "state.json"
    And "n1" has had 1 attempt

  @BS-69 @FS-115
  Scenario: An agent may not declare a checkpoint
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm", declaring the checkpoint "state.json"
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-70 @FS-117
  Scenario: A node that keeps blocking reaches a person
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And the policy of "j1" sets a block limit of 3
    And "tm" calls drome's "end" tool with class "underspecified" on every attempt
    And each question is answered, after which "n1" blocks the same way again
    When "n1" has blocked 3 times
    Then the first 2 questions were addressed as their own requirements say
    And the third question is addressed to a person

  @BS-71 @FS-112 @FS-116
  Scenario Outline: A new attempt starts afresh, and sees the failure only if declared
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And "n1" declares 1 transient retry and "seeFailure: <see>"
    And the working history of "a1" holds marker "M-H"
    And "a1" fails with class "transient" and a reason holding marker "M-F"
    When drome starts the next attempt of "n1"
    Then no request of that attempt contains "M-H"
    And the first request of that attempt <contains> "M-F"

    Examples:
      | see   | contains         |
      | true  | contains         |
      | false | does not contain |

  @BS-72 @FS-118
  Scenario Outline: A declaration may only tighten its policy
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And the policy of "j1" allows 2 transient retries and escalation to "m1" and "m2"
    And "n1" declares <declaration>
    When "j1" is submitted
    Then "j1" is <result>

    Examples:
      | declaration                               | result   |
      | 3 transient retries                       | rejected |
      | the escalation pool "m1" and "m3"         | rejected |
      | 2 transient retries and the pool "m1"     | admitted |

  @BS-73 @FS-119 @FS-120
  Scenario: A stalled derivation is found within the lease and replaced
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And the policy of "j1" sets a lease of 10 seconds
    And attempt "a1" is running
    When the execution unit of "a1" is killed
    Then within 10 seconds the recorded outcome of attempt "a1" is "stalled"
    And "n1" has exactly 1 attempt besides "a1"
    And the lineage of that attempt names "a1" as the attempt it replaces

  @BS-74 @FS-119 @FS-121 @FS-122 @FS-342
  Scenario: A stalled effect with an act in flight is unknown, not replaced
    Given "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And "probe-acts" is handling call "c1" of "a1"
    When the execution unit of "a1" is killed
    Then "n1" has no attempt besides "a1"
    And the job log holds 1 closing record for "c1" with outcome "unknown"
    And the recorded outcome of "n1" is "unknown"
    And "n1" has exactly 1 open question, addressed to a person
    And that question names the call "c1" and the tool "probe-acts"

  @BS-75 @FS-121 @FS-123
  Scenario: A stalled effect with no act in flight waits for a person
    Given "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And "a1" is waiting for a response from "tm"
    When the execution unit of "a1" is killed
    Then "n1" has no attempt besides "a1"
    And the state of "n1" is "blocked"
    And "n1" has exactly 1 open question, addressed to a person

  @BS-316 @FS-382
  Scenario Outline: A task may not claim a class that drome observes
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And "tm" responds with a call to drome's "end" tool with class "<class>" and reason "r", and then a final answer
    When "n1" runs
    Then the result of that call is an error
    And attempt "a1" has no failure class "<class>"

    Examples:
      | class    |
      | policy   |
      | budget   |
      | loop     |
      | upstream |

  @BS-746 @FS-382
  Scenario Outline: A program may end with budget when its reason begins memory
    Given "n1" is <node>
    And it calls drome's "end" tool with class "budget" and reason "<reason>"
    When "n1" runs
    Then <outcome>

    Examples:
      | node                                        | reason                       | outcome                                                                                          |
      | a program node                              | memory: 1900 MiB of 2048 MiB | attempt "a1" has the failure class "budget" with source "task", and "n1" is blocked             |
      | a program node                              | r                            | the result of that call is an error, and attempt "a1" has no failure class "budget"             |
      | a derivation node with the model "tm"       | memory: 1900 MiB of 2048 MiB | the result of that call is an error, and attempt "a1" has no failure class "budget"             |

  @BS-256 @FS-346
  Scenario: A node that declares no retries takes the policy's
    Given the policy of "j1" allows 2 transient retries
    And "n1" is a derivation node with the model "tm" that declares no transient retries
    And "tm" drops the connection on every request
    When "n1" runs
    Then "n1" has exactly 3 attempts
    And the lineage of "n1" records a retry allowance of 2

  @BS-257 @FS-347
  Scenario: A node with no escalation pool does not escalate
    Given "n1" is a derivation node with the model "tm" that declares no escalation pool
    And the attempt of "n1" fails with class "capability"
    When drome handles the failure
    Then "n1" has no attempt besides the failed one
    And "n1" has exactly 1 open question, addressed to a person

  @BS-351 @FS-417 @FS-418
  Scenario Outline: Tokens out are the server's, or counted over the model's text
    Given "n1" is a derivation node with the model "tm"
    And "tm" answers with a final answer of 300 bytes of content, <usage>
    When "n1" runs to completion
    Then every request "tm" received asks for its usage
    And the settlement of the request to "tm" records <tokens> output tokens

    Examples:
      | usage                               | tokens |
      | reporting 77 completion tokens      | 77     |
      | reporting no usage                  | 100    |

  @BS-367 @FS-434
  Scenario: A request drome could not send settles no tokens
    Given "n1" is a derivation node with the model "tm"
    And "tm" is served over https with a certificate drome's host does not trust
    When "n1" runs to completion
    Then the settlement of the request to "tm" records 0 input tokens and 0 output tokens
    And "n1" has no attempt besides the failed one
