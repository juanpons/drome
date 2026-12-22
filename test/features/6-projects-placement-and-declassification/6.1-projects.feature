@area-6.1
Feature: Projects
  Everything belongs to exactly one project, and a project may only narrow what the owner allows.

  @BS-216 @FS-297
  Scenario: Names are unique within a project, not across projects
    When "owner" declares a tool "t1" in "pa", a tool "t1" in "pb", and a second tool "t1" in "pa"
    Then the first two are admitted as distinct objects
    And the third is rejected

  @BS-217 @FS-298
  Scenario: Shared objects are read-only from inside a project
    Given the tool "probe-reads" belongs to "shared"
    When a member of "pa" references it and then declares a new version of it
    Then the reference resolves
    And the new version is rejected
    And a new version declared by "owner" is admitted

  @BS-218 @FS-299
  Scenario: A project's members declare only what it lets them
    Given "pa" admits "sa" as a member who may declare jobs only
    When "sa" declares a job and a tool in "pa", and a principal who is not a member declares a job in "pa"
    Then the job of "sa" is admitted
    And the tool of "sa" and the job of the non-member are rejected

  @BS-219 @FS-300
  Scenario: A project's policy may only tighten the owner's
    Given the owner's policy allows a width of at most 4
    When "owner" declares a policy for "pa" allowing a width of 6
    Then that policy is rejected

  @BS-220 @FS-301
  Scenario: A project's budget caps its jobs together, period by period
    Given the spend of two jobs in "pa" has reached the project's cap for its period
    When a third job in "pa" reaches its first call, and a fourth runs after the period turns
    Then the call of the third job is not made
    And each job records the period it is charged to
    And the fourth job runs

  @BS-221 @FS-302
  Scenario: A project's secrets never leave it
    Given the tool "probe-mail" belongs to "shared" and carries a credential of "pa"
    When a node in "pa" calls "probe-mail", and then a node in "pb" calls it
    Then the call from "pa" carries the credential
    And the call from "pb" is refused
    And "probe-mail" never received the credential for a call from "pb"

  @BS-222 @FS-303
  Scenario: A project's detail logs stay on its host
    Given "pa" declares that its detail logs live on host "h2"
    When a job in "pa" runs to completion
    Then every catalogue entry of its calls names "h2"
    And no detail log of "pa" exists on any other host

  @BS-955 @FS-961
  Scenario: The owner's policy is the Policy "owner" of "shared", in force with no restart
    Given no Policy "owner" is registered in "shared"
    When "owner" declares a policy for "pa" allowing a width of 6, applies the Policy "owner" in "shared" allowing a width of at most 4, and declares a policy for "pb" allowing a width of 6, drome not restarted between them
    Then the policy for "pa" is admitted
    And the policy for "pb" is rejected, the reason naming the width

  @BS-956 @FS-961
  Scenario: drome serve takes no option naming the owner's policy
    When "drome serve" is started with "--owner-policy owner"
    Then it exits with a status that is not 0, naming "--owner-policy"

  @BS-957 @FS-962
  Scenario Outline: A project's policy places nothing the owner's does not
    Given the owner's policy places private content on the models "ma" and "mb" alone
    When "owner" declares a policy for "pa" <placing>
    Then that policy is <outcome>

    Examples:
      | placing                                              | outcome                           |
      | placing private content on the model "ma" alone      | admitted                          |
      | placing private content on the models "ma" and "mc"  | rejected, the reason naming "mc"  |
      | with no placement                                    | admitted                          |

  @BS-958 @FS-963
  Scenario Outline: A job is held to the placement of every layer
    Given <layer> places private content on the model "ma" alone
    When a job of "pa" <naming>, whose node declares the model <model> and an input private to "p-4711", is submitted
    Then it is <outcome>

    Examples:
      | layer               | naming                                            | model | outcome                                                            |
      | the owner's policy  | naming the Policy "loose", which has no placement | "mb"  | rejected before any attempt, the reason naming the Policy "owner"  |
      | the owner's policy  | naming the Policy "loose", which has no placement | "ma"  | admitted                                                           |
      | the policy of "pa"  | naming no policy                                  | "mb"  | rejected before any attempt, the reason naming the policy of "pa"  |
      | the policy of "pa"  | naming no policy                                  | "ma"  | admitted                                                           |

  @BS-959 @FS-963
  Scenario: A tool the project's policy does not place is not called
    Given the policy of "pa" places private content on the tool "probe-reads" alone, and the job of "n1", of "pa", names the Policy "loose", which has no placement
    And "n1" reads an artifact private to "p-4711" and declares the model "ml"
    And "n1" is granted the tool "probe-remote", served at a public endpoint
    When "n1" reaches its call to "probe-remote"
    Then "probe-remote" has received 0 invocations
    And the failure class of the attempt of "n1" is "policy" from source "structural"
    And the refusal names the policy of "pa"

  @BS-960 @FS-963
  Scenario: No attempt starts on a model the owner's policy does not place
    Given the owner's policy places private content on the model "ml" alone, and the job of "n1" names the Policy "loose", which has no placement
    And "n1" reads an artifact private to "p-4711"
    And "n1" declares the model "mr"
    When "n1" runs
    Then "mr" has received 0 requests
    And "n1" is blocked with exactly 1 open question, addressed to a person

  @BS-961 @FS-964
  Scenario: A job's admission and its attempts name every layer
    Given the Policy "owner" in "shared" is at version 1, "pa" has the policy "boundary" at version 1, and the Policy "loose" is registered in "pa" at version 1
    When a job of "pa" naming the Policy "loose" is admitted and its first attempt starts
    Then its admission names "owner@1" as the owner's policy, "boundary@1" as its project's and "loose@1" as its own
    And the start of that attempt names the same three
