@area-8.1
Feature: Roles
  A node names the reusable part of an agent instead of repeating it; what it declares itself
  wins, and the version it ran on is recorded.

  Background:
    Given the Role "reviewer" is registered at version 1, with instructions holding marker "R1", the model "tm" and the tool "probe-reads"

  @BS-323 @FS-390
  Scenario: A node takes from its Role what it does not declare
    Given "n1" names the Role "reviewer" and declares only its task
    And "n2" names the Role "reviewer" and declares no tools
    And "tm" responds with a final answer
    When the job holding "n1" and "n2" runs to completion
    Then every request of "n1" carries marker "R1" and the definition of "probe-reads"
    And every request of "n2" carries marker "R1" and no definition of "probe-reads"

  @BS-324 @FS-391
  Scenario: A Role is pinned at admission, and the job says which
    Given "n1" names the Role "reviewer" without a version, and its first attempt fails as transient
    When the job holding "n1" is admitted, and "reviewer" is registered at version 2 with instructions holding marker "R2" before the second attempt of "n1"
    Then every request of "n1" carries marker "R1" and none carries marker "R2"
    And the job's admission names "reviewer@1" and the node as resolved

  @BS-325 @FS-392
  Scenario Outline: A node completed by its Role is admitted as a declared one
    When a job whose node <node> is submitted
    Then the job is rejected, the reason naming the node

    Examples:
      | node                                                             |
      | names the Role "no-such-role"                                    |
      | names a Role that declares no model, and declares none itself    |
      | is a program and names the Role "reviewer"                       |

  @BS-326 @FS-393
  Scenario: A created node may name a Role, within its creator's authority
    Given the Role "actor" is registered with the tool "probe-acts"
    And "g1" may grow, granted "probe-reads"
    When "g1" creates "c1" naming the Role "reviewer" and "c2" naming the Role "actor"
    Then "c1" is admitted, and every request of "c1" carries marker "R1"
    And the creation of "c2" is refused

  @BS-327 @FS-394
  Scenario Outline: Only those permitted write a Role
    When <declarer> submits a new version of the Role "reviewer"
    Then the Role is <outcome>

    Examples:
      | declarer                                  | outcome    |
      | the owner                                 | registered |
      | a member permitted to declare Roles       | registered |
      | the scheduling agent                      | refused    |
