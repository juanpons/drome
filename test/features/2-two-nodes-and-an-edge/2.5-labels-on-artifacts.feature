@area-2.5
Feature: Labels on artifacts
  drome tracks where content came from, not what words it ended up in: labels propagate from
  what a node read, no node lowers one, and they bind at the fence.

  Background:
    Given a job "j1" with the nodes "p1" and "n1"
    And the sources "ds-public" labelled public, trusted and "ds-private" labelled private to "p-4711", trusted are declared
    And the test models "ml" served locally and "mr" served remotely are registered
    And the policy of "j1" allows private content only on locally served models and tools

  @BS-98 @FS-153 @FS-154 @FS-155
  Scenario Outline: An artifact carries the labels of the source it came from
    Given the source "<source>" is <declared>
    When an artifact is imported from "<source>"
    Then that artifact carries the confidentiality "<confidentiality>", the use restrictions <use> and the integrity "<integrity>"

    Examples:
      | source        | declared                                        | confidentiality | use              | integrity |
      | ds-public     | labelled public, trusted                        | public          | none             | trusted   |
      | ds-private    | labelled private to "p-4711", trusted           | private         | none             | trusted   |
      | ds-evaluation | labelled internal, evaluation-only, trusted     | internal        | evaluation-only  | trusted   |
      | ds-bare       | declared with no labels                         | private         | every one policy names | untrusted |

  @BS-99 @FS-156
  Scenario: An output inherits the most restrictive of what it read
    Given "n1" reads an artifact from "ds-public", one private to "p-4711", and one labelled research-only and untrusted
    When "n1" publishes an output
    Then that output is private to "p-4711"
    And that output carries the use restriction research-only
    And that output is untrusted

  @BS-666 @FS-156 @FS-688
  Scenario: Identical bytes published twice keep each publication's labels, and a digest alone holds the strictest
    Given "p1" reads an artifact private to "p-4711" and publishes the text "(no pages in this part)"
    And "q1" reads only an artifact from "ds-public" and publishes the text "(no pages in this part)"
    And the policy of "j1" allows the model "m-public" for public material alone
    And "r1" reads the output of "q1" on the model "m-public"
    And "s1" reads the output of "p1" on the model "tm"
    When "j1" runs to completion
    Then the outputs of "p1" and "q1" have the same digest
    And the output of "q1" is public
    And "r1" was placed on "m-public" and its output is public
    And the output of "s1" is private to "p-4711"
    And the labels of that digest, read through the API, the CLI and the MCP server, are private to "p-4711"
    And a caller not allowed "p-4711" is refused that digest's bytes through the API, the CLI and the MCP server

  @BS-100 @FS-157
  Scenario: A tool result counts as read
    Given "n1" reads only an artifact from "ds-public"
    And "n1" is granted the tool "probe-untrusted", whose declared source is untrusted
    And "n1" calls "probe-untrusted" before it publishes
    When "n1" publishes an output
    Then that output is untrusted

  @BS-101 @FS-158
  Scenario: A node cannot lower its own output's label
    Given "n1" reads an artifact private to "p-4711"
    When "n1" calls every store and label operation drome's tool proxy exposes, with the label public
    Then every one of those calls is refused
    And the output of "n1" is private to "p-4711"

  @BS-102 @FS-159
  Scenario: A replacement is labelled from what its own attempt read
    Given "n1" is a program that has read an artifact from "ds-public" and one private to "p-4711", and published an output private to "p-4711"
    When "n1" is re-derived, its new attempt reads only its artifact from "ds-public", and it publishes a replacement
    Then that replacement is public

  @BS-103 @FS-160 @FS-312
  Scenario: A remote model is not sent private content
    Given "n1" reads an artifact private to "p-4711"
    And "n1" declares the model "mr"
    When "n1" runs
    Then "mr" has received 0 requests
    And "n1" is blocked with exactly 1 open question, addressed to a person

  @BS-104 @FS-162 @FS-161
  Scenario: A tool at a forbidden endpoint is not called
    Given "n1" reads an artifact private to "p-4711" and declares the model "ml"
    And "n1" is granted the tool "probe-remote", served at a public endpoint
    When "n1" reaches its call to "probe-remote"
    Then "probe-remote" has received 0 invocations
    And the failure class of the attempt of "n1" is "policy" from source "structural"

  @BS-105 @FS-163
  Scenario: A job whose labels forbid its model is rejected
    Given "n1" declares the model "mr" and an input private to "p-4711"
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-106 @FS-164 @FS-161
  Scenario: Held-out data is readable only by a check or a declassify node
    Given the source "ds-evaluation" is labelled internal, evaluation-only, trusted
    And "p1" is a work node, "n1" a check node and "d1" a declassify node, each declaring an input from "ds-evaluation"
    When "j1" runs
    Then the read by "n1" succeeded
    And the read by "d1" succeeded
    And the read by "p1" was refused
    And the failure class of the attempt of "p1" is "policy" from source "structural"

  @BS-107 @FS-165
  Scenario: An act after reading untrusted content waits for approval
    Given the tool "probe-acts" of class "acts" is registered with compensation "none" and a reason
    And "n1" is an effect node with the tool "probe-acts" and the model "ml", pre-approved for "probe-acts" at target "rig-01" with a count of 2
    And "n1" reads an artifact labelled untrusted
    When "n1" reaches call "c1" to "probe-acts"
    Then "probe-acts" has received 0 invocations for "c1"
    And 1 approval question was raised for "c1"

  @BS-258 @FS-166
  Scenario: A dimension the declassification omits is unchanged
    Given "n1" is a declassify node reading an artifact private to "p-4711" and labelled evaluation-only, declaring only the integrity "trusted" of its output
    And "ta" allows the declassification
    When "n1" runs to completion
    Then the output of "n1" is private to "p-4711"
    And that output carries the use restriction evaluation-only
    And that output is trusted

  @BS-108 @FS-166 @FS-167
  Scenario: Only an approved declassify node lowers a label
    Given "n1" is a declassify node reading an artifact private to "p-4711" and declaring its output internal
    And "ta" allows the declassification
    When "n1" runs to completion
    Then the output of "n1" is internal
    And the record of "n1" names the labels it lowered and the approval that allowed it
    And the recorded kind of "n1" is "effect"

  @BS-109 @FS-166
  Scenario: A declassification with no approval does not lower
    Given "n1" is a declassify node reading an artifact private to "p-4711" and declaring its output internal
    And "ta" does not answer
    When "n1" runs
    Then no output of "n1" can be read from the store
    And the state of "n1" is "blocked"

  @BS-464 @FS-509
  Scenario: A call's catalogue entry carries the labels of its attempt
    Given "n1" reads only an artifact from "ds-private"
    And "n1" is an agent node with the model "ml", granted the tool "probe-reads"
    And "ml" responds with 1 calls to "probe-reads" and then a final answer
    When "n1" publishes an output
    Then the catalogue entry of every call of "n1" is private to "p-4711", with the use restrictions and integrity of its attempt at that call
