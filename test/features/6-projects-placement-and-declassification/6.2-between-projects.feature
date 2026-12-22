@area-6.2
Feature: Between projects
  Nothing crosses between projects undeclared; what does cross is an effect, and the receiver
  learns no more than it was sent.

  @BS-223 @FS-304
  Scenario: No reads across projects at admission
    When a job in "pb" declaring an input from a node in "pa" is submitted
    Then it is rejected

  @BS-301 @FS-304
  Scenario: No reads across projects at run time
    Given an attempt of a job in "pb" is running
    When it reads the log of "pa" through the tool proxy
    Then the read is refused

  @BS-962 @FS-965
  Scenario Outline: A job does not reach a Dataset of another project
    Given the Dataset "customer-c0001" belongs to "pb", is private to "c-0001" and holds one item
    And "sa" is a member of "pa" and of "pb"
    When "sa" submits a job of "pa" whose node <names it>
    Then it is rejected, with the reason given for a Dataset that is not registered
    And no attempt of it exists

    Examples:
      | names it                                            |
      | declares an input from the Dataset "customer-c0001" |
      | appends to the Dataset "customer-c0001"             |

  @BS-963 @FS-965 @FS-297
  Scenario: Two projects' Datasets of one name are two Datasets
    Given a Dataset "notes" in "pa" holding the item "a.txt", and a Dataset "notes" in "pb" holding the item "b.txt"
    When a job of "pa" and a job of "pb", each with a node declaring an input from the Dataset "notes", run
    Then the node of the job of "pa" was given "a.txt" alone
    And the node of the job of "pb" was given "b.txt" alone

  @BS-224 @FS-305
  Scenario Outline: An export is a gated effect under the labels
    Given the policy allows private content only within its own project
    And an artifact in "pa" is private to "p-4711"
    And "d1" is a declassify node of "pa"
    And that artifact <released>
    When "pa" exports it to "pb"
    Then the export <result>

    Examples:
      | released                                | result     |
      | has not been released                   | is refused |
      | has been released to internal by "d1"   | crosses    |

  @BS-282 @FS-360
  Scenario Outline: An export is declared by the node that makes it
    Given "pb" accepts exports from "pa"
    And <node> in "pa" holds an artifact to export
    When it exports that artifact to "pb"
    Then the export <result>

    Examples:
      | node                                             | result                                   |
      | a derivation node                                | is refused, and "pb" gains nothing       |
      | an effect node declaring no export               | is refused, and "pb" gains nothing       |
      | an effect node declaring "pb" and the name "rep-1" | crosses, and "pb" holds it as "rep-1"    |

  @BS-283 @FS-361
  Scenario Outline: An export needs a pairing the receiver declared
    Given "pb" <accepts>
    When a job "j1" in "pa" declaring an export to "pb" is submitted
    Then "j1" is <result>

    Examples:
      | accepts                       | result   |
      | accepts exports from "pa"     | admitted |
      | accepts exports from nobody   | rejected |

  @BS-225 @FS-306
  Scenario: An import names what it came from, and no more
    Given "pa" has exported an artifact to "pb"
    When "pb" reads its import record and the artifact
    Then the record holds the digest and a reference to the record of "pa"
    And the artifact is readable in "pb"
    And a read from "pb" of the record of "pa" is refused

  @BS-226 @FS-307
  Scenario: Outside models are marked downstream
    Given the model "mo" is marked by "owner" as from outside the trust boundary
    And "n1" uses "mo", and "n2" reads the output of "n1"
    When both run to completion
    Then the outputs of "n1" and "n2" both carry the use restriction outside-provenance

  @BS-505 @FS-509 @FS-307
  Scenario: An outside model's call entry carries outside-provenance
    Given the model "mo" is marked by "owner" as from outside the trust boundary
    And "n1" uses "mo", and "n2" reads the output of "n1"
    When both run to completion
    Then the catalogue entry of every request of "n1" to "mo" carries the use restriction outside-provenance

  @BS-227 @FS-308
  Scenario Outline: Nothing from outside is granted before the owner approves it
    Given the tool "to" is marked by "owner" as from outside the trust boundary
    And "owner" <approved>
    When a job in "<project>" granting "to" is submitted
    Then the job is <result>

    Examples:
      | approved                     | project | result   |
      | has approved nothing         | pa      | rejected |
      | has approved "to" for "pa"   | pa      | admitted |
      | has approved "to" for "pa"   | pb      | rejected |
