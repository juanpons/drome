@area-3.1
Feature: Fan-out
  Duplicate attempts are samples, not a race, so they run isolated and converge on a fuse.

  Background:
    Given a job "j1" with the node "w1" and its fuse "f1"
    And the test models "tm" and "tj" are registered
    And the policy of "j1" allows a width of at most 4

  @BS-110 @FS-168 @FS-171
  Scenario: Width is what the node declares, and the attempts run together
    Given "w1" declares a width of 4
    And each attempt of "w1" ends only when the test releases it
    When "j1" runs
    Then "w1" has exactly 4 attempts, each in its own execution unit
    And all 4 attempts of "w1" are running at the same time

  @BS-111 @FS-169 @FS-170
  Scenario Outline: Attempts repeat the node's model unless models are declared
    Given "w1" declares a width of 4 and <models>
    When "j1" runs to completion
    Then the attempts of "w1" used the models <used>, in order

    Examples:
      | models                          | used                       |
      | no attempt models, the model "tm" | "tm", "tm", "tm", "tm"   |
      | the attempt models "m1" and "m2"  | "m1", "m2", "m1", "m2"   |

  @BS-259 @FS-168 @FS-97
  Scenario: A retry replaces its own branch and spends only its own allowance
    Given "w1" declares a width of 3 and 1 "transient" retry
    And the first attempt of the first branch of "w1" fails with class "transient"
    When "j1" runs to completion
    Then "w1" has exactly 4 attempts
    And "f1" receives 3 candidates
    And each of the other 2 branches of "w1" still allows 1 "transient" retry

  @BS-260 @FS-348
  Scenario: More attempt models than branches is rejected
    Given "w1" declares a width of 2 and the attempt models "m1", "m2" and "m3"
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-261 @FS-178
  Scenario: The node takes the strictest class among its attempts
    Given "w1" declares a width of 3
    And 2 attempts of "w1" fail with class "capability" and 1 with class "budget"
    When "j1" runs
    Then no attempt of "f1" exists
    And "w1" is recorded "failed" with class "budget"

  @BS-262 @FS-349
  Scenario Outline: A width range is checked at its maximum
    Given "w1" declares a width of at most 3, chosen by drome, and <case>
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

    Examples:
      | case                                                         |
      | is an effect node with the tool "probe-acts"                 |
      | runs under a policy that allows a width of at most 2         |
      | is read by the node "n1", which is not its fuse              |

  @BS-112 @FS-172
  Scenario: Attempts see nothing of each other
    Given "w1" declares a width of 3
    And the working history of each attempt of "w1" holds its own marker
    When "j1" runs to completion
    Then no request "tm" received for an attempt contains the marker of another attempt

  @BS-113 @FS-173
  Scenario Outline: An effect is never fanned out
    Given "w1" is <kind> and declares a width of 3
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

    Examples:
      | kind                                     |
      | an effect node with the tool "probe-acts" |
      | a declassify node                         |

  @BS-114 @FS-174
  Scenario: Width above the policy's maximum is rejected
    Given "w1" declares a width of 5
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-115 @FS-175
  Scenario: Only outputs that meet the contract become candidates
    Given "w1" declares a width of 3 and the output contract is the schema {"type": "object", "required": ["answer"]}
    And 2 attempts of "w1" emit {"answer": 1} and 1 emits {"wrong": 1}
    When "j1" runs
    Then "f1" receives 2 candidates
    And the attempt that emitted {"wrong": 1} is failed, with its violation recorded

  @BS-116 @FS-176
  Scenario: A fanned-out node is read only by its fuse
    Given "w1" declares a width of 2
    And "j1" also has the node "n1", which declares the output of "w1" as an input
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-318 @FS-385
  Scenario Outline: A fanned-out node has exactly one fuse
    Given "w1" declares a width of 2
    And <case>
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

    Examples:
      | case                                               |
      | "j1" has no fuse of "w1"                           |
      | "j1" also has the node "f2", a second fuse of "w1" |

  @BS-117 @FS-177
  Scenario: The fuse waits for every attempt
    Given "w1" declares a width of 3
    And 1 attempt of "w1" ends only when the test releases it
    When "j1" runs
    Then no attempt of "f1" starts while that attempt runs
    And an attempt of "f1" starts after it ends

  @BS-118 @FS-178 @FS-384
  Scenario: No candidate, no fuse
    Given "w1" declares a width of 3
    And every attempt of "w1" fails with class "capability"
    When "j1" runs
    Then no attempt of "f1" exists
    And "w1" has exactly 3 attempts
    And "w1" is recorded "failed" with class "capability"
