@area-5.1
Feature: Declarations and admission
  One API behind three surfaces; a declaration is admitted exactly as written, or refused with
  every reason.

  @BS-172 @FS-243
  Scenario: Three surfaces, one declaration
    Given the manifests for the jobs "j1", "j2" and "j3", which differ only in their names
    When they are submitted through the MCP server, the CLI and the Python library in turn
    Then the three admitted declarations have the same digest once their names are taken out

  @BS-173 @FS-244
  Scenario: The Python library passes a declaration through unjudged
    Given a manifest for "j1" that breaks three rules
    When it is submitted through the Python library and through the CLI
    Then both answers come from drome
    And both list the same 3 reasons

  @BS-174 @FS-245 @FS-246
  Scenario: A rejection gives every reason, and nothing is admitted half-changed
    Given a manifest for "j1" with a schema violation, a width above the policy's maximum and an edge to nothing
    When it is submitted
    Then it is rejected with 3 reasons, each naming its field or rule
    And no job "j1" exists

  @BS-175 @FS-247
  Scenario: An acknowledged job survives a restart
    Given "j1" has just been acknowledged
    When drome is stopped and restarted
    Then "j1" exists and runs

  @BS-176 @FS-248
  Scenario: References are pinned at admission
    Given "j1" names the tool "probe-reads" without a version, and version 1 is current at admission
    And version 2 of "probe-reads" is published while "j1" runs
    When "j1" runs to completion
    Then every call to "probe-reads" records version 1

  @BS-177 @FS-249
  Scenario Outline: A declarer writes only the kinds it may
    When "sa" submits a manifest of kind "<kind>"
    Then the manifest is <result>

    Examples:
      | kind   | result   |
      | Job    | admitted |
      | Policy | rejected |
      | Tool   | rejected |
      | Check  | rejected |

  @BS-303 @FS-372
  Scenario Outline: An attempt is never a declarer
    Given "person-1" has submitted "j1" with "n1" granted "probe-reads"
    And the current attempt of "n1" is "a1"
    And "n1" reads an artifact labelled <integrity>
    When "a1" <submission> under its own identity
    Then the submission is rejected, naming "a1" as no member of the project

    Examples:
      | integrity | submission                          |
      | trusted   | submits a manifest of kind "Job"    |
      | untrusted | submits a manifest of kind "Job"    |
      | trusted   | re-applies the declaration of "j1"  |
      | untrusted | re-applies the declaration of "j1"  |

  @BS-178 @FS-250 @FS-251
  Scenario: A job goes no further than its declarer may
    Given "person-1" may use "probe-reads" only
    When "person-1" submits "j2" with a node granted "probe-acts"
    Then "j2" is rejected

  @BS-299 @FS-250
  Scenario: A job runs as itself
    Given "person-1" may use "probe-reads" only
    And "person-1" has submitted "j1" with "n1" granted "probe-reads"
    When "j1" runs to completion
    Then every call of "j1" names an attempt's identity and carries no credential of "person-1"
