@area-3.3
Feature: Checks that earn trust
  A check is itself measured, is used only as far as it was validated, and is not trusted
  again until it is fixed.

  Background:
    Given a job "j1" with the node "w1" of width 3 and its fuse "f1"
    And the test model "tj" is registered

  @BS-131 @FS-194
  Scenario Outline: A check records what it was measured at
    When the check "<check>" is registered <measured>
    Then the registration is accepted
    And the check is recorded <recorded>

    Examples:
      | check       | measured                                                   | recorded                                  |
      | chk-schema  | with a false-positive rate of 0.02, validated for 4 candidates | with that rate and that number         |
      | chk-bare    | with neither                                                | as unvalidated                            |

  @BS-266 @FS-351
  Scenario Outline: Half a measurement is refused
    When the check "chk-half" is registered <measured>
    Then the registration is refused

    Examples:
      | measured                                                    |
      | with a false-positive rate of 0.02 and no validated number  |
      | validated for 4 candidates and no false-positive rate       |

  @BS-132 @FS-195 @FS-349
  Scenario Outline: A check is not used beyond what it was validated for
    Given the check "chk-schema" is validated for 3 candidates
    And "w1" declares a width of <width>
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

    Examples:
      | width                     |
      | 5                         |
      | at most 5, chosen by drome |

  @BS-133 @FS-196
  Scenario Outline: An unvalidated check cannot decide alone
    Given "f1" declares the check "chk-bare", which has no false-positive rate, <and>
    When "j1" is submitted
    Then "j1" is <result>

    Examples:
      | and                                           | result   |
      | and no judge                                  | rejected |
      | and the unvalidated check "chk-bare2", no judge | rejected |
      | and the judge "tj"                            | admitted |

  @BS-134 @FS-197
  Scenario: A flagged check is not used
    Given the check "chk-schema" is flagged as having passed wrong work
    And "f1" declares "chk-schema"
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-267 @FS-197
  Scenario: A new version of a flagged check is trusted again
    Given the check "chk-schema" is flagged as having passed wrong work
    And "f1" declares "chk-schema"
    And a new version of "chk-schema" is registered, not flagged
    When "j1" is submitted
    Then "j1" is admitted

  @BS-135 @FS-198
  Scenario: Every check result is recorded per candidate
    Given "f1" declares the checks "chk-schema" and "chk-builds"
    And each attempt of "w1" publishes a candidate
    And "chk-schema" rejects 1 candidate
    When "f1" runs to completion
    Then 6 check results are recorded, each naming its candidate, check and version
    And the candidate "chk-schema" rejected has a result recorded for "chk-builds" as well

  @BS-292 @FS-366
  Scenario Outline: A check reports its verdict by its exit status
    Given the check "chk-exit" whose command exits with status <status>
    When "chk-exit" runs on an output
    Then its result is recorded as "<verdict>"

    Examples:
      | status | verdict   |
      | 0      | pass      |
      | 1      | fail      |
      | 2      | undecided |
      | 3      | error     |

  @BS-293 @FS-367
  Scenario Outline: Outside an acceptance contract, only a pass passes
    Given "w1" declares a width of 1 and its output contract holds the check "chk-exit"
    And "chk-exit" <returns> on every output
    When "w1" runs
    Then no output of "w1" is published, and no node reads one

    Examples:
      | returns          |
      | returns undecided |
      | errs              |

  @BS-294 @FS-367
  Scenario: A fuse puts an undecided candidate aside
    Given "f1" declares the check "chk-exit", validated for 3 candidates, and the judge "tj"
    And each attempt of "w1" publishes a candidate
    And "chk-exit" passes 1 candidate and returns undecided on 2
    When "f1" runs to completion
    Then "tj" has received 0 requests
    And the output of "f1" is the candidate that passed
