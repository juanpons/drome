@area-12.2
Feature: A node that appends its inputs
  A node that executes append runs no unit: drome appends each of its inputs to the node's
  Dataset, by reference, in one append.

  @BS-946 @FS-953
  Scenario Outline: drome appends an append node's inputs itself
    Given a job whose node "text" writes a text item, and an append node <shape>
    When "owner" applies the job
    Then <result>

    Examples:
      | shape                                                         | result                                                                                                         |
      | reading "text", appending to "corpus-text"                    | "corpus-text" gains one version with one item more, whose digest is "text"'s output's, and no unit is started for the append node |
      | reading "text", appending to "corpus-text", with a program    | the job is refused "append-node-shape", naming the append node                                                 |
      | reading nothing, appending to "corpus-text"                   | the append node fails "capability", "no input to append"                                                       |
