@area-5.3
Feature: The sealed acceptance contract
  The work may not edit its own evaluator; it may only ask the author to.

  @BS-183 @FS-258
  Scenario Outline: A job runs under an acceptance contract
    When a job declaring <contract> is submitted
    Then <outcome>

    Examples:
      | contract                                                     | outcome                                                       |
      | no acceptance contract                                       | it is admitted under the acceptance contract "drome/nonempty" |
      | an acceptance contract with no check, no judge and no person | it is rejected, and no attempt of it exists                   |

  @BS-275 @FS-356
  Scenario Outline: A job names its result node
    When a job <naming> is submitted
    Then it is rejected
    And no attempt of it exists

    Examples:
      | naming                                        |
      | of two nodes naming no result node            |
      | naming a result node it does not have         |

  @BS-295 @FS-368
  Scenario Outline: The result node is not fanned out
    When a job whose result node <result> is submitted
    Then it is <outcome>

    Examples:
      | result                                   | outcome  |
      | declares a width of 3                    | rejected |
      | declares a width of at most 3, chosen by drome | rejected |
      | is the fuse of a node of width 3         | admitted |

  @BS-184 @FS-259
  Scenario Outline: The contract is a cascade
    Given "j1" declares an acceptance contract of <contract>
    And "chk-accept" <check> and "tj" <judge>
    When the result of "j1" is checked
    Then the result of "j1" is <decision>
    And <reached>

    Examples:
      | contract                                            | check           | judge            | decision            | reached                                                        |
      | the check "chk-accept", the judge "tj" and a person | passes          | is never asked   | accepted            | neither "tj" nor a person received anything                    |
      | the check "chk-accept", the judge "tj" and a person | fails           | is never asked   | rejected            | neither "tj" nor a person received anything                    |
      | the check "chk-accept", the judge "tj" and a person | errs            | is never asked   | rejected            | neither "tj" nor a person received anything                    |
      | the check "chk-accept", the judge "tj" and a person | is undecided    | accepts          | accepted            | no person received anything                                    |
      | the check "chk-accept", the judge "tj" and a person | is undecided    | abstains         | left to a person    | a question reached a person, and only after "tj" had abstained |
      | the check "chk-accept" alone                        | is undecided    | is not declared  | rejected            | no question reached a person                                   |

  @BS-185 @FS-260
  Scenario: The contract is sealed
    Given "j1" is running
    When an attempt of "j1" calls every operation drome's tool proxy exposes on its acceptance contract
    Then none of them takes effect
    And the digest of the contract is unchanged

  @BS-186 @FS-261
  Scenario Outline: An amendment goes to a person, whoever declared the job
    Given "j1" was declared by <declarer>
    When an attempt of "j1" proposes an amendment to its acceptance contract
    Then a question addressed to a person is raised
    And the digest of the contract is unchanged until a person accepts it

    Examples:
      | declarer                     |
      | "person-1"                   |
      | the scheduling agent "sa"    |

  @BS-187 @FS-262
  Scenario: A job is discharged when its contract passes, and the rest stops
    Given the result of "j1" passes its acceptance contract while two losing branches still run
    When drome records the result
    Then "j1" is recorded "discharged"
    And both losing branches are recorded "cancelled"

  @BS-704 @FS-725 @FS-726
  Scenario Outline: A branch whose output waits on its contract is stopped when the job is discharged
    Given a job "j2" with the nodes "r1" and "n1" whose result is "r1"
    And "r1" and "n1" are program nodes that read nothing of each other's
    And <wait>
    When the output of "r1" is published
    Then "j2" is recorded "discharged"
    And within 5 seconds the attempt of "n1" is recorded "cancelled"
    And no unit of a Check of "n1" runs
    And no output of "n1" can be read from the store
    And after the test releases the contract of "n1", "n1" is still recorded "cancelled"
    And the status of "j2" counts 1 node "success" and 1 node "cancelled"

    Examples:
      | wait                                                                    |
      | the contract check of the output of "n1" is held open                   |
      | the Check "c1" of "n1" runs in its unit until the test releases it      |

  @BS-705 @FS-725 @FS-726
  Scenario: A cancelled job stops it too
    Given a job "j2" with the nodes "r1" and "n1" whose result is "r1"
    And "r1" and "n1" are program nodes that read nothing of each other's
    And the contract check of the output of "r1" is held open
    And the Check "c1" of "n1" runs in its unit until the test releases it
    When the cancellation of "j2" is recorded
    Then within 5 seconds the attempt of "n1" is recorded "cancelled"
    And no unit of a Check of "n1" runs
    And no output of "n1" can be read from the store
    And after the test releases the contract of "n1", "n1" is still recorded "cancelled"

  @BS-276 @FS-357
  Scenario: An unanswered acceptance question discharges nothing
    Given the acceptance contract of "j1" reaches its person step, with the expiry action "take default" and a default of accept
    When the deadline passes on the test clock, unanswered
    Then "j1" is recorded "abandoned", naming the unanswered question

  @BS-188 @FS-263
  Scenario Outline: An acceptance contract decides by something measured
    When a job whose acceptance contract <declares> is submitted
    Then it is <result>

    Examples:
      | declares                                                                 | result   |
      | declares one unvalidated check and nothing else                          | rejected |
      | declares two unvalidated checks and nothing else                         | rejected |
      | declares one unvalidated check and the judge "tj", measured on 200 cases | admitted |

  @BS-304 @FS-373
  Scenario Outline: An unmeasured judge never has the last word
    When a job whose acceptance contract <declares> is submitted
    Then it is <result>

    Examples:
      | declares                                                                  | result   |
      | declares one unvalidated check and the unmeasured judge "tj"              | rejected |
      | declares one unvalidated check, the unmeasured judge "tj" and a person    | admitted |
      | declares one unvalidated check and the judge "tj", measured on 200 cases  | admitted |

  @BS-288 @FS-362
  Scenario: A failed acceptance re-derives the result, carrying what failed
    Given "n2" is a derivation node with the model "tm"
    And "j1" declares an acceptance contract of the check "chk-accept"
    And "chk-accept" fails the first result of "j1" and passes the second
    When "j1" runs to completion
    Then "j1" is recorded "discharged"
    And "n2" has exactly 2 attempts
    And the first request of the second attempt of "n2" names "chk-accept" and its result

  @BS-289 @FS-363
  Scenario: The same rejected result twice asks a person
    Given "n2" is a deterministic program node whose output does not change
    And "j1" declares an acceptance contract of the check "chk-accept", which fails every result
    When "j1" runs
    Then "chk-accept" has run once on the result of "j1"
    And "n2" has exactly 2 attempts
    And "n2" is blocked with exactly 1 open question, addressed to a person
    And that question names "chk-accept"

  @BS-290 @FS-364
  Scenario: A result that acted asks a person rather than acting again
    Given "n2" is an effect node with the tool "probe-acts" and the model "tm"
    And "n2" has settled call "c1" to "probe-acts"
    And "j1" declares an acceptance contract of the check "chk-accept", which fails every result
    When the result of "j1" is checked
    Then "n2" has no attempt besides its first
    And "probe-acts" has received 1 invocation for "c1"
    And "n2" is blocked with exactly 1 open question, addressed to a person
    And that question names "chk-accept"
