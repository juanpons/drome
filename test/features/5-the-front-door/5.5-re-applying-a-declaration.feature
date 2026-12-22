@area-5.5
Feature: Re-applying a declaration
  Re-applying changes only what has not happened yet, and says first what it would touch.

  Background:
    Given "j1" is running, with one node not started, one running and one finished

  @BS-196 @FS-274
  Scenario: Re-applying an unchanged declaration does nothing
    When the same declaration is re-applied
    Then the log records the re-application and no other change

  @BS-197 @FS-275
  Scenario: A change reaches only what has not started
    Given the finished node is a derivation
    When a declaration changing all three nodes is re-applied
    Then the node not started runs as changed
    And the running node finishes its current attempt unchanged and starts its next one as changed
    And the finished node is re-derived, and its readers are made stale

  @BS-198 @FS-276
  Scenario: Removing a node mid-act lets the act settle
    Given the running node is in the middle of an "acts" call
    And "j1" also holds a node created at run time by the finished node
    When a declaration without the running node is re-applied
    Then its "acts" call settles
    And no further attempt of it starts
    And the node created at run time is untouched

  @BS-199 @FS-277
  Scenario: Completed work cannot be rescheduled
    When a declaration moving the finished node before its own producer is re-applied
    Then the re-application is rejected

  @BS-200 @FS-278 @FS-143 @FS-144
  Scenario: Re-applying never runs a compensation
    Given the finished node settled an "acts" call whose tool declares the compensating tool "probe-restore"
    When a declaration making that node's input stale is re-applied
    Then "probe-restore" has received 0 invocations
    And no new attempt of that node starts
    And that node is blocked with a question naming the settled call and "probe-restore"

  @BS-277 @FS-358
  Scenario Outline: Re-applying does not reopen the seal
    When a declaration of "j1" <changing> is re-applied
    Then the re-application is rejected
    And the digest of the acceptance contract of "j1" is unchanged

    Examples:
      | changing                                        |
      | with a check removed from its acceptance contract |
      | naming a different result node                  |

  @BS-278 @FS-359
  Scenario Outline: Only a person of the job's project re-applies
    When <who> re-applies the declaration of "j1"
    Then the re-application is <result>

    Examples:
      | who                                        | result  |
      | the scheduling agent "sa"                  | rejected |
      | "person-2", of another project             | rejected |
      | "person-1", of the project of "j1"         | applied |

  @BS-291 @FS-365
  Scenario Outline: A re-application cannot re-run an act
    Given the finished node is <kind>
    When a declaration changing the task of the finished node is re-applied
    Then the re-application is <result>
    And <outcome>

    Examples:
      | kind                                                    | result                             | outcome                                         |
      | an effect node that settled call "c1" to "probe-acts"   | rejected, naming the node and "c1" | "probe-acts" has received 1 invocation for "c1" |
      | a derivation                                            | applied                            | the finished node is re-derived                 |

  @BS-201 @FS-279
  Scenario: A dry run changes nothing and says what would
    When a declaration touching all three nodes is dry-run
    Then the report lists every node it would add, cancel, re-derive or make stale
    And the log and graph of "j1" are unchanged
