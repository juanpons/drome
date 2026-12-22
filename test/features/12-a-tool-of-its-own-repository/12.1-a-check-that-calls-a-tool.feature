@area-12.1
Feature: A Check that calls a Tool
  A Check may name a call of an installed Tool in place of a program; drome makes the call with
  the output and the cases as artifacts, reads a verdict, results or answers from its result,
  and has a program judge the answers in a unit of its own.

  @BS-938 @FS-947
  Scenario Outline: A Check names a call or a program
    Given the test tool "judge-tool" is installed
    When "owner" applies a Check <declaring>
    Then <result>

    Examples:
      | declaring                                                     | result                                                          |
      | whose call names "judge-tool.verdict"                         | the Check is registered                                         |
      | whose call names "judge-tool.missing"                         | it is refused "unknown-call", naming "judge-tool.missing"       |
      | declaring runs and a call naming "judge-tool.verdict"         | it is refused "check-runs-or-call"                              |
      | declaring neither runs nor call                               | it is refused "check-runs-or-call"                              |
      | whose call's arguments hold its output argument "weights"     | it is refused "argument-is-drome's", naming "weights"           |

  @BS-939 @FS-948
  Scenario: drome sends the output and the cases as artifacts, and starts no unit
    Given the test tool "judge-tool" is installed, and "verdict" answers three results
    When "c-call" judges a test output
    Then "judge-tool" receives one call whose argument "weights" names that output's artifact by its digest
    And its argument "cases" names an artifact of 3 lines, with the cases 1 to 3 in order
    And no unit is started for "c-call"

  @BS-940 @FS-948
  Scenario: A comparison makes one judging call for each version
    Given the test tool "judge-tool" is installed, and "verdict" answers three results
    And the policy's adoption for "tm-reg" names the Check "c-call", margin 1
    When the comparison runs
    Then "judge-tool" receives 2 calls, one naming each version's weights

  @BS-941 @FS-949
  Scenario Outline: What a judging call answers is the Check's result
    Given the test tool "judge-tool" is installed, and "verdict" answers <answer>
    When <check> judges a test output
    Then <recorded>

    Examples:
      | answer                                 | check          | recorded                                                                          |
      | the result "pass"                      | "c-call-1"     | the Check's result is "pass"                                                      |
      | the results pass, fail and undecided   | "c-call"       | three "check" records, "pass", "fail" and "undecided", each naming its case       |
      | results for cases 1 and 2 alone        | "c-call"       | the Check's result is "error", naming case 3 as missing                           |
      | three answers                          | "c-call-model" | three results given by "tm", each request holding its answer and "judge-tool"'s labels |
      | an error of class "capability"         | "c-call"       | the Check's result is "error", of class "capability"                              |
      | the text "ok"                          | "c-call"       | the Check's result is "error", "not-a-verdict"                                    |

  @BS-942 @FS-950
  Scenario: A program judges a judging call's answers
    Given the test tool "judge-tool" is installed, and "verdict" answers three answers, the first holding "M-A"
    When "c-call-prog" judges a test output
    Then the judge program's unit reads 3 answers and 3 cases
    And three "check" records are written, "pass", "fail" and "fail"

  @BS-943 @FS-950
  Scenario Outline: A judge program is a call's, and resources are the judge program's
    Given the test tool "judge-tool" is installed
    When "owner" applies a Check <declaring>
    Then it is refused <code>

    Examples:
      | declaring                                                  | code                          |
      | declaring runs and a judge program                         | "check-runs-or-call"          |
      | whose call names "judge-tool.verdict", with resources      | "resources-are-the-judge's"   |

  @BS-944 @FS-951
  Scenario Outline: A judging call is made under the gates of what it judges
    Given the test tool "judge-tool" is installed<tool>
    When a job whose contract names "c-call" is declared by <member><output>
    Then <result>

    Examples:
      | tool                                       | member     | output                | result                                                                                          |
      |                                            | "member-1" |                       | its output is judged by a call written in the project's log as "c-call"'s                       |
      |                                            | "member-2" |                       | the job is refused "tool-not-granted", naming "c-call" and "judge-tool.verdict"                 |
      | , outside and not approved for the project | "member-1" |                       | the job is refused "tool-not-approved", naming "c-call" and "judge-tool.verdict"                |
      |                                            | "member-1" | , its output private  | the Check's result is "error", "no-placement", and "judge-tool" receives no call                |

  @BS-945 @FS-952
  Scenario Outline: A judging call has the Check's run-time limit and is not made again
    Given the test tool "judge-tool" is installed, and <call> <behaves>
    When a Check whose call names <call><limit> judges a test output, on the test clock
    Then <result>

    Examples:
      | call                 | behaves                                      | limit                        | result                                                               |
      | "judge-tool.slow"    | completes as a task after 700 s with "pass"  | , declaring maxRunSeconds 900 | the Check's result is "pass"                                         |
      | "judge-tool.slow"    | completes as a task after 700 s with "pass"  |                              | the call is cancelled at 600 s and the result is "error", naming 600 s |
      | "judge-tool.flaky"   | fails with class "transient"                 |                              | "judge-tool" receives 1 call and the result is "error", of class "transient" |
