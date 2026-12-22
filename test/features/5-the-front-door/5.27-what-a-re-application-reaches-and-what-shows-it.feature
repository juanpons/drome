@area-5.27
Feature: What a re-application reaches, and what shows it
  A person's re-application takes the newest version of a Check a node names without one, an
  attempt records the declaration it runs, and view shows an attempt that waits for its Model.

  @BS-741 @FS-758
  Scenario Outline: A re-application takes the newest version of a node's unpinned Checks
    Given the Check "c1" has a version 1 that fails every output
    And "n1" is a derivation node with the model "tm" whose output contract names "<named>"
    And the output of "n1" fails its contract, and "n1" is blocked with a question
    And "owner" applies a version 2 of "c1" that passes every output
    When "owner" re-applies the job unchanged, and answers the question of "n1" with "retry"
    Then the changes of the re-application name <changes>
    And the next output of "n1" is judged by version <version> of "c1", and <end>

    Examples:
      | named | changes                                 | version | end                  |
      | c1    | "n1", "c1" and the versions 1 and 2     | 2       | it is published      |
      | c1@1  | no node                                 | 1       | it fails its contract |

  @BS-742 @FS-759
  Scenario: An attempt records the declaration it runs
    Given a job of "n1" and "n2", "n2" reading "n1", applied as version 1
    And the attempt of "n1" has started
    When "owner" re-applies the job as version 2 with "n2" changed, and "n2" runs
    Then the identity of the attempt of "n1" gives "jobVersion" 1
    And the identity of the attempt of "n2" gives "jobVersion" 2

  @BS-743 @FS-760
  Scenario: view shows an attempt that waits for its Model
    Given the Model "m1" declares "concurrency: 1"
    And "n1" and "n2" are derivation nodes on "m1", ready at once
    And the test model holds each response until released
    When "j1" runs, and the first response is held
    Then the view of "j1" shows exactly 1 of "n1" and "n2" as waiting for "m1"
    And once both have ended, it shows neither as waiting
