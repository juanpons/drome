@area-7.2
Feature: Objects a job produces
  A job may propose a model or a skill; only the owner adopts one, and what is adopted carries
  where it came from and what it was made from.

  Background:
    Given "g1" is an effect node of the job "j1", declared to register a new version of the Skill "sk-br"
    And "sk-br" is at version 1

  @BS-241 @FS-325 @FS-326
  Scenario: A registration is proposed by a declared effect, and adopted by the owner alone
    When "g1" registers an artifact as "sk-br"
    Then the registration by "g1" raises a question addressed to "owner" alone
    And "sk-br" is still at version 1 until "owner" allows it

  @BS-302 @FS-325
  Scenario: Only a declared effect registers
    When a derivation node calls the registration operation for "sk-br"
    Then the derivation's call is refused
    And "sk-br" is still at version 1

  @BS-242 @FS-327 @FS-328
  Scenario Outline: A registration must beat the current version before the owner is asked
    Given the policy declares adoption cases of 20 checks for "sk-br", with a margin of 2
    And the current version of "sk-br" passes 12 of them
    When "g1" registers an artifact that passes <passes>
    Then <result>

    Examples:
      | passes | result                                                                         |
      | 15     | a question reaches "owner", listing all 20 cases with both versions' results   |
      | 13     | the registration is refused without asking, and recorded with its comparison   |

  @BS-285 @FS-327 @FS-252
  Scenario: The comparison runs as the registering job
    Given the policy declares adoption cases of 20 checks for "sk-br", with a margin of 2
    And every outbound connection from drome's host is captured
    When "g1" registers an artifact as "sk-br"
    Then every captured connection of the comparison is a call recorded in the log of "j1"
    And the spend of the comparison is charged to the budget of "j1"

  @BS-243 @FS-329
  Scenario: A registration needs adoption cases
    Given the policy declares no adoption cases for "sk-br"
    When a job with "g1" is submitted, and then again after the policy declares adoption cases for "sk-br"
    Then the first job is rejected
    And the second job is admitted

  @BS-244 @FS-330 @FS-331
  Scenario: A registration is a new version that says where it came from
    Given "owner" allows every registration of "g1"
    When "g1" registers two artifacts as "sk-br" in turn
    Then "sk-br" has versions 2 and 3, and version 1 is unchanged
    And the record of version 2 names its job, its artifact's digest and that artifact's receipt

  @BS-561 @FS-326
  Scenario: The attempt an allowed registration starts is told the answer
    Given "g1" is a program node
    When "g1" registers an artifact as "sk-br", and "owner" allows it
    Then the next attempt of "g1" finds the registration's question and the answer "allow" as "answered"
    And "sk-br" is at version 2, registered once

  @BS-245 @FS-332 @FS-333
  Scenario: A model trained on private data carries it, and so does what it writes
    Given "m-ft" is registered from weights trained on content private to "p-4711"
    And "n1" reads only public content and makes a request to "m-ft"
    When "n1" publishes an output
    Then "m-ft" is private to "p-4711"
    And the output of "n1" is private to "p-4711"

  @BS-246 @FS-334
  Scenario: A registered model is served only where the owner says
    Given "m-ft" has a registered version with weights private to "p-4711" and no endpoint
    When a job using that version is submitted, and then again after "owner" declares a version naming the weights and a test endpoint
    Then the first job is rejected, naming the missing endpoint
    And the second job is admitted
    And the version "owner" declared is private to "p-4711"

  @BS-321 @FS-388
  Scenario Outline: drome's own act tools are shown only to an agent whose node declares their act
    Given "n1" is <node> with the model "tm"
    And "tm" responds with a final answer
    When "n1" runs to completion
    Then of drome's own act tools, every request "tm" received carries <shown>

    Examples:
      | node                                                                         | shown                                       |
      | an agent effect node declared to export to "pb"                              | the definition of "drome_export" alone      |
      | an agent effect node declared to append to "ds-history"                      | the definition of "drome_append" alone      |
      | an agent effect node declared to register a new version of the Skill "sk-br" | the definition of "drome_register" alone    |
      | an agent effect node declared to do none of the three                        | none                                        |
      | a derivation node                                                            | none                                        |
