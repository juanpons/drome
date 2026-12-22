@area-2.7
Feature: A node amends its last output
  An agent node declaring amend reads its own last outputs in its next attempt, after a complaint,
  a failed Check or a changed input, told which input changed; in a sandbox its named outputs are
  already at their files.

  @BS-652 @FS-677
  Scenario Outline: Only an agent node may declare amend
    When a job is submitted whose "p1" is <node> declaring amend
    Then <outcome>

    Examples:
      | node                                   | outcome                                                   |
      | a program node                         | it is rejected "amend-on-program", naming "p1"            |
      | an agent node on the test model        | it is admitted                                            |

  @BS-653 @FS-678
  Scenario Outline: An amending node's next attempt reads its last outputs
    Given "p1" is an agent node on the test model granted no sandbox Tool, declaring the output "code" and amend <amend>
    And "n1" reads the output "code" of "p1"
    When the first attempt of "p1" publishes "code" holding 200 KiB ending in "M-C" and answers "M-A"
    And "n1" complains
    Then the first request of the second attempt of "p1" <outcome>

    Examples:
      | amend | outcome                                                                                                                  |
      | true  | holds "M-A" in the line for "answer", and names the digest of "code" for drome_read, whose read gives the bytes ending "M-C" |
      | false | holds no line beginning "drome: your last output"                                                                        |

  @BS-654 @FS-679
  Scenario: The last outputs follow each cause of a new attempt
    Given "p1" is an agent node on the test model declaring amend, its output checked by a Check failing on "M-2"
    And "n1" reads the final answer of "p1"
    When the first attempt of "p1" answers "M-1" and "n1" complains
    And the second attempt of "p1" answers "M-2"
    And "owner" answers the question of "p1"
    And the third attempt of "p1" answers "M-3"
    Then the first request of the second attempt of "p1" holds "M-1" as its last output
    And the first request of the third attempt of "p1" holds "M-2" as its last output

  @BS-655 @FS-680
  Scenario: After a changed input, the attempt is told which
    Given "n1" is an agent node on the test model declaring amend, reading "p1" and "p2"
    When the job has run and "p2" is re-derived with a different output
    Then the first request of the new attempt of "n1" holds its last output
    And it holds the line "drome: input p2 changed since your last output:" with the old and new digests of "p2"
    And it holds no such line for "p1"
    And it holds the new output of "p2"

  @BS-656 @FS-681
  Scenario: In a sandbox, the last named outputs are already at their files
    Given "p1" is an agent node on the test model granted the sandbox Tool, declaring amend and "train" at "out/train.jsonl"
    And "n1" reads the output "train" of "p1"
    When the first attempt of "p1" publishes "train" holding "M-T" and "n1" complains
    And the first call of the second attempt of "p1" runs "cat out/train.jsonl"
    Then that call's result holds "M-T"
