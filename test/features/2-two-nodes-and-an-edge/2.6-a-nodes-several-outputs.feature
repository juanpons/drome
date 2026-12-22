@area-2.6
Feature: A node's several outputs
  A node declares named outputs beside its final answer, each one item with its own Checks and
  labels; an agent publishes one with drome_publish, a program with drome-output; every one is
  required, all are judged after the attempt and published together, and a consumer names the one
  it reads.

  @BS-640 @FS-665
  Scenario Outline: A node's output declaration is checked at admission
    When a job is submitted whose node "n1" <declares>
    Then <outcome>

    Examples:
      | declares                                                                 | outcome                                                               |
      | declares the outputs "a" and "a"                                         | it is rejected "output-declaration", naming "n1" and "a"              |
      | declares an output named "answer"                                        | it is rejected "output-declaration", naming "n1" and "answer"         |
      | is an agent granted no sandbox Tool, declaring "a" with a file           | it is rejected "output-declaration", naming "n1" and "a"              |
      | is an agent granted the sandbox Tool, declaring "a" with no file         | it is rejected "output-declaration", naming "n1" and "a"              |
      | is an agent granted the sandbox Tool, declaring "a" at "out/a.txt"       | it is admitted                                                        |

  @BS-641 @FS-666
  Scenario: drome_publish is offered only to a node that declares outputs
    Given "n1" is an agent node on the test model granted the sandbox Tool, declaring "train" at "out/train.jsonl" and "held" at "out/held.jsonl"
    And "n2" is an agent node on the test model declaring no outputs
    When the test model calls "drome_publish" with the name "x" on "n2"
    Then every request of "n1" offers "drome_publish" listing "train" and "held", taking a name
    And no request of "n2" offers "drome_publish"
    And the call on "n2" is refused "output-not-declared"

  @BS-642 @FS-666 @FS-668
  Scenario: An agent with no sandbox publishes content
    Given "p1" is an agent node on the test model granted no sandbox Tool, declaring "notes"
    And "n1" reads the output "notes" of "p1"
    When "p1" publishes "notes" with the content "M-N" and gives its final answer
    Then every request of "p1" offers "drome_publish" listing "notes", taking a name and content
    And the output "notes" that "n1" reads is exactly "M-N"

  @BS-643 @FS-667
  Scenario: A sandbox file becomes an output when the model publishes it, the last publish counting
    Given "p1" is an agent node on the test model granted the sandbox Tool, declaring "train" at "out/train.jsonl" and "held" at "out/held.jsonl"
    And "n1" reads the output "train" of "p1"
    When the sandbox Tool writes "out/train.jsonl" holding "M-1" and "p1" publishes "train"
    And the sandbox Tool rewrites "out/train.jsonl" holding "M-2" and "p1" publishes "train"
    And "p1" publishes "held"
    Then that call is refused "output-file-missing", naming "out/held.jsonl"
    When the sandbox Tool writes "out/held.jsonl" and "p1" publishes "held" and gives its final answer
    Then the output "train" that "n1" reads holds "M-2" and not "M-1"

  @BS-644 @FS-669
  Scenario: A program hands over a named output with drome-output
    Given "p1" is a program node declaring "summary", whose command writes "s.txt" holding "M-S", runs "drome-output summary s.txt" and "drome-output other s.txt", and hands over its final answer
    And "n1" reads the output "summary" of "p1"
    When the job runs
    Then the output "summary" that "n1" reads is exactly "M-S"
    And "drome-output other s.txt" exited 1, naming "other"

  @BS-645 @FS-670
  Scenario: An attempt that misses a declared output fails, and the next is told which
    Given "p1" is an agent node on the test model granted the sandbox Tool, declaring "train" and "held", and declaring seeFailure
    When the first attempt of "p1" publishes only "train" and gives its final answer
    And "owner" answers the question
    And the second attempt of "p1" publishes both and gives its final answer
    Then the first attempt of "p1" failed "output-missing", naming "held"
    And nothing of the first attempt of "p1" was published
    And the first request of the second attempt of "p1" names "held" in the failure's line

  @BS-646 @FS-671
  Scenario: An attempt's outputs are judged apart and published together
    Given "p1" is an agent node on the test model granted the sandbox Tool, declaring seeFailure, "train" checked by a Check passing only on "M-OK", and "held" checked by a Check failing on "M-BAD" and writing "M-D"
    When the first attempt of "p1" publishes "train" holding "M-OK" and "held" holding "M-BAD" and gives its final answer
    Then neither output of "p1" nor its final answer is published
    When "owner" answers the question
    Then the first request of the second attempt of "p1" holds "M-D"
    When the second attempt of "p1" publishes "train" and "held" each holding "M-OK" and gives its final answer
    Then "train", "held" and the final answer of "p1" are published together

  @BS-647 @FS-672
  Scenario: A consumer names the output it reads
    Given "p1" is a program node declaring "train" holding "M-TR" and "held" holding "M-HE", whose final answer holds "M-ANS"
    And "n1" reads the output "train" of "p1"
    And "q1" reads the output "held" of "p1" and the final answer of "p1"
    When the job runs
    Then every request of "n1" holds "M-TR" and not "M-HE"
    And every request of "q1" holds "M-HE" and "M-ANS" and not "M-TR"
    When a job is submitted whose "n1" reads the output "test" of "p1"
    Then it is rejected before any attempt, naming "test"

  @BS-648 @FS-673
  Scenario: A named output's labels can only add restrictions
    Given "p1" is a program node reading an internal artifact, declaring "train" with no labels and "held" with the use restriction "evaluation-only"
    When the job runs
    Then the output "train" of "p1" is internal with no use restriction
    And the output "held" of "p1" is internal and "evaluation-only"
    When a job is submitted whose "p1" reads an internal artifact and declares an output labelled public
    Then it is rejected before any attempt, naming that output

  @BS-649 @FS-674
  Scenario: Each named output is superseded on its own
    Given "p1" is a deterministic program node publishing "a" from its input "x" and "b" from its input "y"
    And "n1" reads the output "a" of "p1" and "n2" reads the output "b" of "p1"
    When the job has run and "y" is superseded by a different artifact
    Then "n2" is recorded stale and re-derived
    And "n1" is not recorded stale

  @BS-650 @FS-675
  Scenario: A named output is kept beyond the job by an effect that appends it by reference
    Given "p1" is a program node declaring "held"
    And "e1" is an agent effect node on the test model declaring appendsTo "heldout", reading the output "held" of "p1"
    When "e1" calls "drome_append" with the reference of "held"
    Then the new item of "heldout" has the digest of "held" and its labels include those of "held"
    And "p1" is recorded a derivation

  @BS-651 @FS-676
  Scenario: A sandbox Tool's paragraph says how code hands over an output
    Given the sandbox Tool "py" declares the description "Runs Python."
    And "n1" is an agent node on the test model granted "py"
    When the job runs
    Then every request of "n1" offers "py" with a paragraph naming "drome-input", and after it "drome_publish" and "file"
