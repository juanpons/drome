@area-4.4
Feature: Growth
  The graph grows only where the declaration allows it, and every new node passes the same
  checks as a declared one.

  Background:
    Given a job "j1" with one node "p1"
    And the tools "probe-reads" of class "reads" and "probe-acts" of class "acts" are registered
    And the test model "tm" is registered

  @BS-161 @FS-229
  Scenario: No growth that is not declared
    Given "p1" declares no growth allowance
    When "p1" calls drome's growth tools
    Then every call is refused
    And the graph of "j1" is unchanged

  @BS-162 @FS-230 @FS-231
  Scenario Outline: A created node passes admission and reads only what exists
    Given "p1" declares a growth allowance of 3 nodes and depth 2
    When "p1" creates <node>
    Then the creation is refused
    And the graph of "j1" is unchanged

    Examples:
      | node                                        |
      | a node with a mistyped edge                 |
      | a node naming an absent tool                |
      | a node reading a node created after it      |

  @BS-163 @FS-232 @FS-233
  Scenario: Growth stays within its caps, and depth survives a restart
    Given "p1" declares a growth allowance of 3 nodes and depth 2
    And "p1" has created a node at depth 2
    And drome has been restarted
    When "p1" asks to create a fourth node, and a node at depth 3
    Then both creations are refused
    And the node created before the restart is still recorded at depth 2

  @BS-164 @FS-234
  Scenario Outline: A created node has no more authority than its owner
    Given "p1" is granted "probe-reads" and the model "tm", and declares a growth allowance
    When "p1" creates a node <declaring>
    Then the creation is refused

    Examples:
      | declaring                                                     |
      | granted "probe-acts"                                          |
      | declaring the model "mr", which "p1" does not have             |
      | declaring the graph role "declassify", which "p1" does not have |

  @BS-272 @FS-355
  Scenario Outline: A created node grows under its owner's allowance
    Given "p1" declares a growth allowance of 3 nodes and depth 3
    And "p1" has created the node "k1"
    When "k1" <acts>
    Then <outcome>

    Examples:
      | acts                                      | outcome                                                  |
      | declares a growth allowance of its own    | the creation of "k1" is refused                          |
      | creates a node, then 2 more below it      | the fourth node below "p1" is refused                    |

  @BS-165 @FS-235
  Scenario: A created node inherits what its owner read
    Given "p1" declares a growth allowance and has read content private to "p-4711"
    When "p1" creates a node that reads only public inputs, and it publishes
    Then that output is private to "p-4711"

  @BS-166 @FS-236
  Scenario: Untrusted content cannot grow the graph unasked
    Given "p1" declares a growth allowance and has read an input labelled untrusted
    When "p1" asks to create a node within its allowance
    Then an approval question is raised
    And no node is created until it is allowed

  @BS-167 @FS-237
  Scenario: Creation is recorded
    Given "p1" declares a growth allowance
    When "p1" creates a node
    Then the lineage of that node names "p1", the attempt that created it, and its depth

  @BS-168 @FS-238
  Scenario: Owned nodes are cancelled with their owner
    Given "p1" declares a growth allowance and has created two nodes, one of them running
    When "p1" is cancelled
    Then both created nodes are recorded "cancelled"
    And the running one's execution unit is stopped

  @BS-273 @FS-238
  Scenario: Owned nodes go stale with their owner
    Given "p1" declares a growth allowance and has created two nodes, each of which has published
    And "p1" has published an output
    When an input "p1" read is superseded
    Then both created nodes are recorded "stale"

  @BS-169 @FS-239
  Scenario: An owner finishes after its children
    Given "p1" declares a growth allowance and has created a node that is still running
    When the work of "p1" itself ends
    Then the outcome of "p1" is recorded only after the created node ends

  @BS-170 @FS-240 @FS-241
  Scenario: Consulting again unrolls, and earlier rounds are pruned first
    Given "p1" is consulted three times, each round a new node reading the round before
    And the third round declares a context budget that forces pruning
    When the third round runs to completion
    Then each round after the first reads the previous one's output marked as from an earlier round
    And no edge in "j1" points back to an earlier round
    And no request of the third round lacks a tool result while it carries an earlier-round input
