@area-6.5
Feature: Erasure and release
  A principal's payloads can be erased without rewriting the record, and drome can say what was
  ever released from their data.

  @BS-231 @FS-313 @FS-315 @FS-316
  Scenario: Erasure removes payloads, and leaves the record and the lineage whole
    Given jobs in "pa" have used data private to "p-4711"
    And the digests of every job-log record have been taken
    When "owner" erases "p-4711"
    Then every reference to an artifact private to "p-4711" resolves to an erasure record, not content
    And every job-log record is present with the same digest, and an erasure record is appended
    And lineage over those jobs names the same artifacts, digests and labels, each marked erased
    And every catalogue entry of a call that handled data private to "p-4711" resolves to an erasure record, not detail
    And artifacts private to "p-4711" in every project resolve to an erasure record

  @BS-232 @FS-314
  Scenario: Erasure reaches what still carries the label, and stops at a release
    Given an aggregate is private to both "p-4711" and "p-1"
    And a declassify node released a result derived from data of "p-4711" to internal
    When "owner" erases "p-4711"
    Then the aggregate resolves to an erasure record
    And the released result still resolves

  @BS-284 @FS-314 @FS-313
  Scenario: Detail an erasure cannot reach is named, and swept when the host returns
    Given data private to "p-4711" was handled by a call whose detail lives on host "h2"
    And "h2" is unavailable
    When "owner" erases "p-4711"
    Then the erasure record names the detail on "h2" as not reached
    And after "h2" returns, that detail resolves to an erasure record, not content

  @BS-233 @FS-317
  Scenario Outline: Only the owner erases
    When "<principal>" requests the erasure of "p-4711"
    Then the request is refused
    And nothing is erased

    Examples:
      | principal |
      | sa        |
      | person-1  |

  @BS-234 @FS-318
  Scenario: drome says what was released from a principal's data
    Given three results were delivered, two derived from data of "p-4711", one of them through a declassify node
    When a release query for "p-4711" is made
    Then the delivered results it returns are exactly those two

  @BS-964 @FS-966
  Scenario: A notification that carried a question's text is a release once it has settled
    Given a declassify node's question on content private to "p-4711" is notified through a channel that is sent the question's text, and the channel's call is held
    When a release query for "p-4711" is made while the call is held, and again once it has settled
    Then the first answer holds no release through a notification
    And the second holds exactly 1 release through a notification, for that question

  @BS-322 @FS-389 @FS-318
  Scenario: An act releases what its attempt had read before it
    Given "a1" is an effect node pre-approved to call "probe-acts"
    And "a1" calls "probe-acts" as "c1", then reads content private to "p-4711", then calls "probe-acts" as "c2"
    When a release query for "p-4711" is made
    Then it returns the call "c2" as a release through an act
    And it does not return the call "c1"

  @BS-320 @FS-387 @FS-313 @FS-315
  Scenario: Written text is held by digest, and erased with the principal
    Given an attempt that has read data private to "p-4711" has written a marker into every text a task, a model or a person writes
    Then no job-log record's body holds the marker
    And each of those texts, read through the API, holds the marker
    When "owner" erases "p-4711"
    Then each of those texts resolves to an erasure record, not content
