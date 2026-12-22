@area-7.1
Feature: Datasets that grow
  A history only grows: each append is a new version, an item is never rewritten, and a reader
  sees the version it was admitted with.

  Background:
    Given the Dataset "ds-history" holds 1 item at version 1
    And "ap1" is an effect node declared to append to "ds-history"

  @BS-235 @FS-319
  Scenario: Each append makes a new version, and the old ones stay
    When "ap1" appends 1 item and then 2 more
    Then "ds-history" has versions 2 and 3, with 2 and 4 items
    And version 1 still resolves to its single item

  @BS-236 @FS-320
  Scenario Outline: Only a declared effect appends
    When <node> tries to append to "ds-history"
    Then the append is refused
    And "ds-history" is still at version 1

    Examples:
      | node                                                   |
      | a derivation node                                      |
      | an effect node that does not declare "ds-history"      |

  @BS-237 @FS-321
  Scenario: A correction is a new item, and the old one stays
    When "ap1" appends a correction of the first item
    Then the new version holds both items
    And the correction's record names the first item as superseded
    And the first item is unchanged

  @BS-238 @FS-322
  Scenario: An appended item keeps the labels of what made it
    Given "ds-history" is declared public
    And the attempt of "ap1" has read content private to "p-4711"
    When "ap1" appends an item
    Then that item is private to "p-4711"

  @BS-239 @FS-323
  Scenario: A reader sees the version it was admitted with
    Given a job "jr" reading "ds-history" has been admitted at version 1
    When "ap1" appends an item while "jr" runs
    Then every read of "ds-history" by "jr" returns version 1
    And no node of "jr" is recorded "stale"

  @BS-240 @FS-324
  Scenario: An append delivered twice adds its items once
    When one append by "ap1" is delivered twice with the same call id
    Then "ds-history" is at version 2, holding the appended items once
