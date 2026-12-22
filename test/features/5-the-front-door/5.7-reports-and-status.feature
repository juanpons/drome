@area-5.7
Feature: Reports and status
  The scheduling agent follows its jobs without filling its own context.

  @BS-206 @FS-285 @FS-286
  Scenario: A report splits spend by kind and keeps its figures apart
    Given "j1" has run to completion
    When the report of "j1" is read
    Then its re-read, fresh-input and output spend sum to its recorded spend
    And its compute time is given in seconds for each program node
    And it gives checks passed, cost, time, waiting on people, questions and coverage as separate figures

  @BS-207 @FS-287
  Scenario: Status carries no payloads, and no more than the labels allow
    Given the outputs of "j1" are 1048576 bytes each, holding markers
    And "n1" has read content private to "p-4711" and blocks with a question holding marker "M-Q"
    And "sa" is not allowed "p-4711"
    When "sa" reads the status of "j1" after every change
    Then no status message contains a marker
    And every status message is smaller than 8192 bytes
    And the status names where the question of "n1" waits and does not contain "M-Q"

  @BS-208 @FS-288
  Scenario: Status is pushed
    Given "sa" has subscribed to "j1"
    When "n1" goes through four states
    Then "sa" has received four status messages, each after its change

  @BS-535 @FS-562
  Scenario: A step back of the host's clock does not move drome's back
    Given "j1" has a question waiting for "owner"
    When the host's clock steps back 5 seconds
    And "owner" answers the question
    Then every record of "j1" is stamped no earlier than the one before it
    And the report of "j1" gives its waiting on people as zero seconds or more
