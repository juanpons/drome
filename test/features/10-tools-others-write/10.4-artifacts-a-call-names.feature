@area-10.4
Feature: Artifacts a call names
  A call names an artifact in its arguments, which drome delivers to the tool before the call; a
  result names artifacts the tool made, which drome fetches, checks and stores.

  @BS-768 @FS-786
  Scenario: An argument names an artifact the attempt may read
    Given "n1" is a program node with the input "notes", granted the endpoint test tool "probe"
    When "n1" calls "probe" with the argument "doc" naming the artifact "notes", and again with "doc" naming the artifact "other"
    Then the tool received one call, its "doc" the object naming the digest and the size of "notes"
    And the job's log records "notes" as read by the attempt
    And the second call was answered with the error "artifact-not-readable", naming "other"

  @BS-769 @FS-787
  Scenario Outline: drome delivers a named artifact before the call
    Given "n1" is a program node with the input "notes", granted <tool> "probe"
    When "n1" calls "probe" twice with the argument "doc" naming the artifact "notes"
    Then <delivery>

    Examples:
      | tool                     | delivery                                                                                                                     |
      | the endpoint test tool   | the server received one "PUT" of the bytes of "notes" with the Tool's credential before the first call, and a "HEAD" and no "PUT" before the second |
      | the started test tool    | each unit read the bytes of "notes" at "/artifacts/" under its digest, and could not write there                              |

  @BS-770 @FS-788
  Scenario Outline: A result names an artifact, which drome fetches and checks
    Given <tool> "probe" answers the field "weights" naming an artifact of 1 MiB it made
    And "n1" is a program node granted "probe"
    When "n1" calls "probe" once
    Then drome's store holds an artifact of that digest, labelled as the source of "probe"
    And the result "n1" received holds at "weights" a reference that reads those bytes

    Examples:
      | tool                     |
      | the endpoint test tool   |
      | the started test tool    |

  @BS-771 @FS-789
  Scenario Outline: An artifact that is not what was named fails the attempt as transient
    Given the endpoint test tool "probe" <fault>
    And "n1" is a program node with the input "notes", granted "probe"
    When "n1" calls "probe" once with the argument "doc" naming the artifact "notes"
    Then the attempt of "n1" failed with class "transient" and the reason "<reason>", naming the digest
    And drome's store gained no artifact

    Examples:
      | fault                                                        | reason                 |
      | names in its result a digest its "GET" answers 404 for       | artifact-not-fetched   |
      | names in its result a digest its "GET" answers other bytes for | artifact-not-fetched |
      | answers 500 to the "PUT" of an artifact                      | artifact-not-delivered |

  @BS-824 @FS-786
  Scenario: An argument naming an input that reads a Dataset is a list of its items
    Given the Dataset "pairs" holds three items, and "n1" is a program node whose input "pairs" reads them all, granted the endpoint test tool "probe"
    When "n1" calls "probe" with the argument "docs" naming the artifact "pairs"
    Then the tool received "docs" as a list of three objects, naming the digests and the sizes of the items of "pairs" in their order
    And the job's log records each of the three items as read by the attempt
