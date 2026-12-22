@area-3.2
Feature: The fuse is a cascade
  Deterministic checks first, a judge only on the residue, and the judge may explain but never
  overrule the evidence.

  Background:
    Given a job "j1" with the node "w1" of width 3 and its fuse "f1"
    And the test models "tm" and "tj" are registered
    And "f1" declares the check "chk-schema", validated for 4 candidates, and the judge "tj"
    And each attempt of "w1" publishes a candidate with its own marker

  @BS-119 @FS-179 @FS-180
  Scenario: Candidates arrive structured, attributed, and without transcripts
    Given the working history of each attempt of "w1" holds its own history marker
    And "chk-schema" passes every candidate
    When "f1" runs to completion
    Then the first request "tj" received holds 3 distinguishable candidates
    And each candidate in it names the attempt that produced it and its check results
    And no request "tj" received contains a history marker

  @BS-120 @FS-181
  Scenario: The checks run before any judge
    Given "chk-schema" passes every candidate
    When "f1" runs to completion
    Then "chk-schema" ran on all 3 candidates, with results recorded, before "tj" received anything

  @BS-121 @FS-182
  Scenario: One survivor needs no judge
    Given "chk-schema" passes 1 candidate and rejects 2
    When "f1" runs to completion
    Then "tj" has received 0 requests
    And the output of "f1" is the candidate that passed

  @BS-122 @FS-183
  Scenario: A judge cannot revive a rejected candidate
    Given "chk-schema" passes 2 candidates and rejects 1
    And "tj" ranks the rejected candidate first
    When "f1" runs to completion
    Then the output of "f1" is a candidate that passed "chk-schema"

  @BS-123 @FS-184
  Scenario: The judge ranks what survives
    Given "chk-schema" passes every candidate
    And "tj" ranks them
    When "f1" runs to completion
    Then the record of "f1" holds a ranking of all 3 candidates
    And the output of "f1" is the candidate ranked first

  @BS-124 @FS-185
  Scenario: Candidate order is randomised and recorded
    Given "chk-schema" passes every candidate
    When "f1" is run 20 times, each time on 3 candidates
    Then at least 2 of the orders "tj" received differ
    And the order of each request is recorded

  @BS-125 @FS-186
  Scenario Outline: What the fuse emits is what it declared
    Given "f1" declares the mode "<mode>"
    And "chk-schema" passes every candidate
    When "f1" runs to completion
    Then the output of "f1" <output>

    Examples:
      | mode       | output                                                        |
      | select     | has the digest of one candidate                               |
      | synthesise | is a new artifact whose lineage names all 3 candidates        |

  @BS-126 @FS-187 @FS-188
  Scenario: firstPass emits the first candidate to pass, and cancels the rest
    Given "f1" declares the mode "firstPass", with "chk-schema" and no judge
    And the candidates of "w1" are published at 1, 2 and 3 seconds
    And "chk-schema" rejects the first and passes the second
    When "f1" runs
    Then the output of "f1" is the second candidate, emitted before the third is published
    And the third attempt of "w1" is recorded "cancelled", with its unit stopped

  @BS-127 @FS-189
  Scenario Outline: firstPass never rests on a self-report
    Given "f1" declares the mode "firstPass" <with>
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

    Examples:
      | with                                            |
      | with "chk-schema" and the judge "tj"            |
      | with only the unvalidated check "chk-bare"      |

  @BS-128 @FS-190
  Scenario: A fuse granted an acts tool is rejected
    Given "f1" is granted the tool "probe-acts" of class "acts"
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-264 @FS-190
  Scenario: A fuse is a derivation
    Given "chk-schema" passes every candidate
    When "f1" runs to completion
    Then the recorded kind of "f1" is "derivation"

  @BS-263 @FS-350
  Scenario: A fuse that declares neither a check nor a judge is rejected
    Given "f1" declares no check and no judge
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-319 @FS-386
  Scenario: A synthesis without a judge is rejected
    Given "f1" declares the mode "synthesise", with "chk-schema" and no judge
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-129 @FS-191
  Scenario: The fuse inherits the labels of every candidate
    Given 1 candidate is private to "p-4711" and 2 are public
    And "chk-schema" passes every candidate
    When "f1" runs to completion
    Then the output of "f1" is private to "p-4711"

  @BS-130 @FS-192 @FS-193
  Scenario Outline: A fuse that fails emits nothing, and keeps its candidates
    Given "chk-schema" passes every candidate
    And "tj" <fails>
    And the policy of "j1" keeps losing candidates for 60 seconds
    When "f1" runs and 120 seconds pass on the test clock
    Then no output of "f1" can be read from the store
    And the failure class of the attempt of "f1" is "<class>"
    And every candidate of "w1" still resolves

    Examples:
      | fails                                               | class      |
      | times out                                           | transient  |
      | is unavailable                                      | transient  |
      | answers with a ranking of no candidate it was given | capability |

  @BS-265 @FS-192 @FS-193 @FS-92
  Scenario: A fuse whose own output fails its contract emits nothing
    Given "f1" declares the mode "synthesise"
    And "chk-schema" passes every candidate
    And the output contract of "f1" is the schema {"type": "object", "required": ["answer"]}
    And "tj" answers with {"wrong": 1}
    And the policy of "j1" keeps losing candidates for 60 seconds
    When "f1" runs and 120 seconds pass on the test clock
    Then no output of "f1" is published, and no node reads one
    And the failure class of the attempt of "f1" is "capability" from source "structural"
    And every candidate of "w1" still resolves

  @BS-297 @FS-370
  Scenario: Every candidate rejected re-derives the producer, with what failed
    Given "chk-schema" rejects every candidate of the first round and passes every candidate of the second
    When "f1" runs to completion
    Then a new set of attempts of "w1" starts
    And the first request of each new attempt names "chk-schema" and its result
    And the output of "f1" is a candidate of the second round

  @BS-298 @FS-371
  Scenario: The same rejected candidates again ask a person
    Given "w1" is a deterministic program node whose output does not change
    And "chk-schema" rejects every candidate
    When "f1" runs
    Then "chk-schema" has run on the candidates of the first round only
    And "w1" is blocked with exactly 1 open question, addressed to a person
    And that question names "chk-schema"
