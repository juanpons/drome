@area-5.4
Feature: The budget across a job
  A job's budget bounds all its nodes; within the ranges a declaration leaves open, drome
  chooses, and says why.

  @BS-189 @FS-264
  Scenario: A job's budget bounds all its nodes
    Given "j1" has three nodes whose caps together exceed its budget of 1.00 US dollars
    When "j1" runs
    Then no call is made once the spend of "j1" reaches 1.00 US dollars, whichever node would make it
    And every running attempt of "j1" is recorded "cancelled"
    And "j1" is recorded "abandoned", naming its budget

  @BS-190 @FS-265
  Scenario: A job stops at its deadline
    Given "j1" has a deadline of 60 seconds and work that outlasts it
    When 60 seconds pass on the test clock
    Then no new attempt of "j1" starts
    And every running attempt of "j1" is recorded "cancelled"

  @BS-394 @FS-265
  Scenario: A model request open at the deadline is closed and settled
    Given a job "j1" with one node "n1"
    And "j1" declares a deadline of 60 seconds
    And "n1" is a derivation node with the model "tm"
    And "tm" streams its answer one chunk every 10 seconds
    And "n1" is running
    When 60 seconds pass on the test clock
    Then within 5 seconds the attempt of "n1" is recorded "cancelled", with its unit stopped
    And "tm" saw its stream closed by drome
    And the open request of "n1" is recorded as an error response holding what "tm" sent, and settled

  @BS-191 @FS-266 @FS-267
  Scenario: A job out of budget is abandoned, and returns its best sample marked not accepted
    Given "j1" declares an acceptance contract of the checks "chk-a" and "chk-b"
    And the first result of "j1" passes "chk-a" only, and its re-derived second result passes neither
    When the budget of "j1" is exhausted
    Then "j1" is recorded "abandoned", naming its budget
    And the delivered artifact is the first result of "j1"

  @BS-192 @FS-268 @FS-269
  Scenario: A job that can no longer produce its result fails, and delivers nothing
    Given the only path to the result of "j1" runs through "n1", and an independent branch "x1" is running
    When "n1" fails with class "policy"
    Then "j1" is recorded "failed", naming "n1" and "policy"
    And "x1" is recorded "cancelled"
    And a request for the result of "j1" returns the failure record and no artifact

  @BS-507 @FS-435 @FS-265
  Scenario: A job abandoned at its deadline ends every node not yet ended
    Given "j1" has a deadline of 60 seconds
    And "n1" of "j1" is blocked on a question addressed to a person, and "n2" waits on the output of "n1"
    When 60 seconds pass on the test clock
    Then "j1" is recorded "abandoned", naming its deadline
    And "n1" and "n2" are recorded "cancelled"
    And the status of "j1" counts no node running or blocked

  @BS-508 @FS-435 @FS-268
  Scenario: A failed job ends every node not yet ended
    Given the only path to the result of "j1" runs through "n1", and its result node "r1" waits on the output of "n1"
    And an independent branch "x1" of "j1" is blocked on a question addressed to a person
    When "n1" fails with class "policy"
    Then "j1" is recorded "failed", naming "n1" and "policy"
    And "x1" and "r1" are recorded "cancelled"
    And the status of "j1" counts no node running or blocked

  @BS-193 @FS-270 @FS-271
  Scenario: A range is chosen within, a value is kept, and the choice is recorded
    Given "n1" declares "width: auto, max: 5" and "n2" declares "width: 3"
    And "j1" maximises checks passed, within its budget and deadline
    When "j1" runs
    Then the width of "n1" is between 1 and 5, and is recorded with its inputs and its rule
    And the width of "n2" is 3

  @BS-194 @FS-272
  Scenario Outline: With no history, a range takes its cheapest value
    Given "n1" is of a task class with no recorded history and declares "width: auto, max: 5"
    And "j1" maximises <objective>
    When "j1" runs
    Then the width of "n1" is 1
    And its record names the rule "no history: cheapest"

    Examples:
      | objective     |
      | checks passed |
      | speed         |

  @BS-195 @FS-273
  Scenario Outline: A job that leaves a range open states its objective
    Given "n1" declares "width: auto, max: 5"
    And "j1" <objective>
    When "j1" is submitted
    Then "j1" is <result>

    Examples:
      | objective                                                 | result   |
      | declares no objective                                     | rejected |
      | maximises checks passed, within its budget and deadline   | admitted |
