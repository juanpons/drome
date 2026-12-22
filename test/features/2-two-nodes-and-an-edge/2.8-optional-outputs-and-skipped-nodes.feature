@area-2.8
Feature: Optional outputs and skipped nodes
  A named output may be declared optional: left out, it is absent, a node reading only absent
  inputs is skipped, a node gathering several reads whichever exist, and a skipped result node
  fails its job.

  @BS-679 @FS-698 @FS-670
  Scenario Outline: An optional output may be left out; a required one may not
    Given "split" is a program declaring <declared>, each checked by "chk-any"
    When "split" hands over <handed> and its final answer
    Then the attempt of "split" <outcome>
    And <recorded>

    Examples:
      | declared                                      | handed                | outcome                                  | recorded                                                                     |
      | "part-1", "part-2" and "part-3", all optional | "part-1" and "part-2" | succeeded                                | "part-3" is recorded absent, "chk-any" ran twice, and the rest are published |
      | "part-1" required and "part-2" optional       | "part-2"              | failed "output-missing", naming "part-1" | nothing of it is published                                                   |

  @BS-680 @FS-699 @FS-134
  Scenario: Readers of absent outputs are skipped, in turn, and a gathering node reads whichever exist
    Given "split" is a program declaring "part-1", "part-2" and "part-3", all optional, which hands over "part-1" and "part-2" and its final answer
    And "r1", "r2" and "r3" each read the output of "split" of the same number
    And "gather" reads the outputs of "r1", "r2" and "r3", and is the result of "j1"
    And "after-3" reads only the output of "r3"
    When "j1" runs
    Then "r3" and "after-3" are recorded "skipped", each naming its absent input, with no attempt and no question
    And "gather" started only after "r1" and "r2" succeeded
    And the request of "gather" carries the outputs of "r1" and "r2" and no input line for "r3"
    And "j1" is discharged

  @BS-681 @FS-700
  Scenario: A skipped result node fails its job
    Given "split" is a program declaring "part-1" and "part-3", "part-3" optional, which hands over "part-1" and its final answer
    And "r3" reads the output "part-3" of "split", and is the result of "j1"
    When "j1" runs
    Then "j1" is recorded "failed", naming "r3" and "skipped"
