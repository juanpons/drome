@area-10.11
Feature: A participant outside drome
  A message another participant posted is pushed with who posted it, carries the Conversation's
  labels, and is marked and approved as from outside where the Conversation says so.

  @BS-814 @FS-832
  Scenario: A message another participant posted is pushed, tagged with who posted it
    When "ana" posts "one" to "c1", "d2" posts "two" to "c1" as "p1 n1", and "m1" makes its next request
    Then the request of "m1" carries "[ana] one" and "[d2 p1 n1] two"

  @BS-815 @FS-833
  Scenario: A message from outside carries the Conversation's labels
    Given "c1" is labelled "internal", and the inputs of "m1" are "public"
    When "ana" posts "one" to "c1", "m1" makes its next request, and "m1" posts "two" to "c1"
    Then the read of the message by the attempt of "m1" is recorded with the labels of "c1"
    And the post of "m1" is accepted

  @BS-816 @FS-834
  Scenario Outline: A Conversation at an agora outside the owner's custody says so
    Given <conversation>
    When <event>
    Then <outcome>

    Examples:
      | conversation                                                       | event                                                                                   | outcome                                                              |
      | "c1" declares outside, and the owner approved it for the project   | "ana" posts "one", "m1" receives it and emits an output, and "n2" reads that output     | the outputs of "m1" and "n2" carry "outside-provenance"              |
      | a Conversation "c5" declares outside and names no endpoint         | the owner applies it                                                                    | it is refused as not matching the schema                             |

  @BS-817 @FS-835
  Scenario Outline: Nothing joins an outside Conversation before the owner approves it
    Given "c1" declares outside, and the owner <approval>
    When a job whose node joins "c1" is applied
    Then <outcome>

    Examples:
      | approval                                  | outcome                              |
      | has not approved "c1" for the project     | the job is rejected, naming "c1"     |
      | approved "c1" for the project             | the job is admitted                  |
