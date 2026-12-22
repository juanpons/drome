@area-7.9
Feature: Checks that judge many cases
  A Check may judge every case of an evaluation-only Dataset in one unit, reporting a result for
  each, by its program, a judge Model through drome's gateway, or a person given every case in one
  question; adoption counts passes case by case; academia check answers any task's cases.

  @BS-691 @FS-710
  Scenario Outline: A Check reports a result for each of its cases
    Given the Check "c3" declares the cases "cases-3", and its program <writes>
    When "c3" runs on an output
    Then <recorded>

    Examples:
      | writes                                                 | recorded                                                                    |
      | passes item 1, fails item 2 and is undecided on item 3 | three "check" records, "pass", "fail" and "undecided", each naming its case |
      | passes items 1 and 2 and writes nothing for item 3     | the Check's result is "error", naming case 3 as missing                     |
      | passes items 1 to 3 and item 4                         | the Check's result is "error", naming case 4 as unknown                     |

  @BS-692 @FS-711
  Scenario Outline: A Check's cases must be evaluation-only
    When "owner" applies a Check declaring the cases <dataset>
    Then <result>

    Examples:
      | dataset     | result                                                               |
      | "cases-3"   | the Check is registered                                              |
      | "ds-public" | the Check is refused "cases-not-evaluation-only", naming "ds-public" |

  @BS-693 @FS-712
  Scenario Outline: Adoption counts passes case by case
    Given the policy's adoption for "tm-reg" names the Checks "c3" and "c1", margin 1
    And the current version of "tm-reg" passes case 1 of "c3" and "c1"
    And the candidate passes <passes>
    When the comparison runs
    Then <outcome>

    Examples:
      | passes                         | outcome                                                                                          |
      | cases 1 and 2 of "c3" and "c1" | the registration is offered to "owner", the question listing 4 cases with both versions' results |
      | case 1 of "c3" and "c1"        | the registration is refused, recorded with its comparison                                        |

  @BS-694 @FS-713
  Scenario Outline: A Check judges by one method
    Given the Check <check> declares the cases "cases-3" and the judge <judge>, and its program writes <files>
    When <check> runs on an output
    Then <outcome>

    Examples:
      | check      | judge          | files                               | outcome                                                                 |
      | "c3-model" | model "tm"     | three answers to "answers.jsonl"    | each case is judged by "tm", and no result of the program's is recorded |
      | "c3-owner" | person "owner" | three answers to "answers.jsonl"    | one question holding the three answers is raised to "owner"             |
      | "c3-both"  | model "tm"     | three answers and a "results.jsonl" | the Check's result is "error", naming the results it may not write      |

  @BS-695 @FS-714
  Scenario Outline: A judge Model is called through the gateway, under placement
    Given the Check "c3-model" declares the cases "cases-3", private to "p-4711", the judge model "tm" and the instructions "M-I"
    And "tm" answers the judge's request for case 1 with pass, for case 2 with fail, and for case 3 with prose
    And <policy>
    When <run>
    Then <outcome>

    Examples:
      | policy                                          | run                                                  | outcome                                                                                                                                        |
      | the policy of "j1" allows "tm" for "p-4711"     | "c3-model" runs on an output                         | its cases are recorded "pass", "fail" and "undecided", each judge request holding "M-I", the case and the answer, recorded as the Check's call |
      | the policy of "j1" allows no model for "p-4711" | "c3-model" runs on an output                         | each case is recorded "error", "no-placement", and no judge request was sent                                                                   |
      | the policy's adoption for "tm" names "c3-model" | a job registering a new version of "tm" is submitted | it is refused "judge-is-judged" before any unit runs                                                                                           |

  @BS-696 @FS-715
  Scenario Outline: A person judges every case of a comparison in one question
    Given the policy's adoption for "tm-reg" names the Check "c3-person", declaring the cases "cases-3" and the judge person <person>
    When the comparison's two units have written their answers
    Then exactly one question is raised for "c3-person", offered first to <person>
    And it holds the three cases, each with the current version's answer and the candidate's side by side
    When <person> answers with a result for each case and each version
    Then six "check" records follow that answer, each naming its case, its version and who answered
    And the comparison counts them

    Examples:
      | person    |
      | "owner"   |
      | "session" |
