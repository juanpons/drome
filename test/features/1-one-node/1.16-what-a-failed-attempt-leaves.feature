@area-1.16
Feature: What a failed attempt leaves
  A program unit's and a Check unit's standard output and standard error are kept for every
  attempt, cut at 1 MiB and labelled as the attempt; a failure's reason quotes the last lines of
  standard error; an output that failed is readable by digest as the failure's evidence.

  @BS-673 @FS-692
  Scenario Outline: A program's and a Check's streams are kept, cut and labelled, every attempt
    Given "p1" is a program node reading an input private to "p-4711", whose command writes "M-OUT" and then 3 MiB to standard output and "M-ERR" to standard error, and then <ends>
    And "p1"'s output has the Check "chk-unit", run in a unit, which writes "M-CHK" to standard error and passes
    When the job runs
    Then the ending record of the attempt of "p1" names the digests of its standard output and its standard error
    And reading the standard output's digest through each surface gives its first 1048576 bytes, starting "M-OUT", marked with the number of bytes left out
    And reading the standard error's digest through each surface gives "M-ERR"
    And both are labelled private to "p-4711"
    And "member-1" is refused both through each surface
    And <check>

    Examples:
      | ends                                    | check                                                                                   |
      | hands over its output and exits 0       | the result record of "chk-unit" names the digest of a standard error that reads "M-CHK" |
      | exits 1 without handing over an output  | "chk-unit" did not run                                                                  |

  @BS-674 @FS-693
  Scenario Outline: A unit's failure quotes the end of its standard error
    Given "p1" is a program node whose command <writes> and exits 1
    When the job runs
    Then the failure's reason of the attempt of "p1" ends with <quote>
    And the reason of the question of "p1" equals the failure's reason of its attempt

    Examples:
      | writes                                                   | quote                                          |
      | writes the lines "line 1" to "line 30" to standard error | the lines "line 11" to "line 30", and no other |
      | writes one line of 10240 "x" to standard error           | the last 4096 bytes of that line               |
      | writes nothing                                           | no quoted line                                 |

  @BS-675 @FS-694 @FS-83
  Scenario: An output that failed its contract is readable as the failure's evidence, and by no node
    Given "n1" is a derivation node on "tm" with the contract "drome/json" and no escalation pool, whose output "n2" reads
    And "tm" answers "n1" with the final answer '{"a": 1'
    When the job runs
    Then "n1" has exactly 1 open question, addressed to a person
    And the question of "n1" names a digest beside its reason
    And reading that digest through each surface gives '{"a": 1', labelled as the attempt of "n1"
    And no publication names that digest
    And "n2" has not started
