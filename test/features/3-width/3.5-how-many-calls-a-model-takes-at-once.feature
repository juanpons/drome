@area-3.5
Feature: How many calls a Model takes at once
  A Model declaring concurrency gets at most that many requests at once from drome, the rest
  waiting first in, first out; Models naming one server share the smallest limit; waiting counts
  toward the job's deadline and not the attempt's limits.

  @BS-682 @FS-701
  Scenario Outline: A Model's requests wait for its concurrency, and one blocked node holds no other
    Given the Model "m1" <declares>
    And "n1", "n2" and "n3" are derivation nodes on "m1", ready at once, each making 3 requests
    And the test model holds each response for 1 second
    And the second request of "n2" is answered with a request to a person, which "owner" answers
    When "j1" runs
    Then the test model had at most <most> requests open at once
    And "n1", "n2" and "n3" succeeded
    And <order>

    Examples:
      | declares         | most | order                                                                                                   |
      | "concurrency" 1  | 1    | the requests were served in the order they were sent, and "n1" and "n3" finished while "n2" was blocked |
      | no "concurrency" | 3    | "n1", "n2" and "n3" had requests open at the same time                                                  |

  @BS-683 @FS-702
  Scenario: Models naming one server share the smallest limit, across projects
    Given the Model "m-a" in "pa" declares "concurrency" 2, and the Model "m-b" in "pb" declares "concurrency" 1, both naming the test model
    And a job in "pa" with two nodes on "m-a", and a job in "pb" with two nodes on "m-b", all ready at once
    And the test model holds each response for 1 second
    When both jobs run
    Then the test model had at most 1 request open at once
    And both jobs succeeded

  @BS-684 @FS-703
  Scenario Outline: Waiting for a Model counts toward the job's deadline, not the attempt's limits
    Given the Model "m1" declares "concurrency" 1
    And the Model "m1" declares "timeoutSeconds" 3
    And "n1" on "m1" makes one request that the test model holds for 2 seconds
    And "n2" on "m1", ready at the same time as "n1" and started after it, makes one request that the test model holds for 2 seconds
    And <deadline>
    When "j1" runs
    Then <outcome>

    Examples:
      | deadline                              | outcome                                                                      |
      | "j1" declares no deadline             | "n2" succeeded, and the record of its request says it waited about 2 seconds |
      | "j1" declares a deadline of 3 seconds | "j1" is recorded "abandoned" at its deadline                                 |
