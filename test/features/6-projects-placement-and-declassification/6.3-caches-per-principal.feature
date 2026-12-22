@area-6.3
Feature: Caches per project
  A shared prefix cache is a timing side channel; contention is not a defence, isolation is.

  @BS-228 @FS-309
  Scenario: A cache entry serves only its own project
    Given "tg" has served a request with a given prefix for a job in "pa"
    When the same prefix is sent for a job in "pb", and then for a second job in "pa"
    Then "tg" reports no hit for the request from "pb"
    And the second request from "pa" may hit the entry

  @BS-280 @FS-309
  Scenario Outline: On a server drome does not control, the highest step it supports is applied
    Given the registered server "srv" supports <supports>
    When a job in "pa" sends a request to "srv"
    Then the request carries <applied>
    And the record of "srv" names the step applied

    Examples:
      | supports                        | applied                            |
      | a cache namespace               | the project as its namespace       |
      | no namespace, but a prefix      | a salt of the project at the front |
      | neither                         | no reuse of its cache              |

  @BS-229 @FS-310
  Scenario: Cache partitioning holds under load
    Given background requests keep "tg" saturated
    And "tg" has served a request with a given prefix for a job in "pa"
    When the same prefix is sent for a job in "pb", 1000 times
    Then "tg" reports no hit on an entry of another project for any request from "pb"
    And the run is recorded as having run under load

  @BS-392 @FS-66
  Scenario Outline: A request fitted at its budget stays within it with what its cache step adds
    Given a job "j1" with one node "n1"
    And the tool "probe-reads" of class "reads" is registered
    And the test model "tm" is registered, its server supporting <supports>
    And "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And "n1" declares a context budget of 8000 tokens
    And "tm" responds with calls to "probe-reads" whose results, counted without what the cache step adds, fill a fitted request to within 3 tokens of 8000
    When "n1" runs to completion
    Then every request "tm" received is at most 8000 tokens as the gateway counts them
    And every request "tm" received carries <applied>

    Examples:
      | supports                        | applied                            |
      | a cache namespace               | the project as its namespace       |
      | no namespace, but a prefix      | a salt of the project at the front |
      | neither                         | no reuse of its cache              |
