@area-1.13
Feature: Telling a model how to use a tool
  A Tool's description and parameters are what a model is offered, from its manifest or read once
  from its MCP server; a sandbox Tool's description ends with drome's paragraph on inputs, which a
  client in every sandbox serves.

  @BS-621 @FS-640
  Scenario: A Tool's declared description and parameters are offered
    Given the Tool "probe" declares the description "Reads one probe." and parameters with a required string "id"
    And "n1" is an agent node on the test model granted "probe"
    When the job runs
    Then every request of "n1" offers "probe" with the description "Reads one probe." and those parameters

  @BS-622 @FS-641
  Scenario: An MCP Tool that declares neither takes its server's, read once
    Given a test tool server lists "probe" with the description "From the server." and an input schema with a required string "id"
    And the owner applied the Tool "probe" on that server, declaring neither a description nor parameters
    When two jobs granted "probe" run, and then the server's description of "probe" changes
    Then the server received one "tools/list"
    And every request of both jobs offers "probe" with the description "From the server." and that input schema
    And the object of "probe" gives that description and schema as its version's definition

  @BS-623 @FS-642 @FS-643
  Scenario Outline: A Tool whose definition cannot be read or is not a schema is refused
    When the owner applies the Tool "probe" <declared>
    Then <outcome>

    Examples:
      | declared                                                                         | outcome                                                                          |
      | on a closed port, declaring neither a description nor parameters                  | it is refused "definition-not-read", naming the refused connection               |
      | on a test tool server that lists only "other", declaring neither                  | it is refused "definition-not-read", naming "probe"                              |
      | on a closed port, declaring a description and parameters                          | it is applied with its own definition                                           |
      | on a closed port, declaring a description and parameters of type "string"         | it is refused "parameters-not-a-schema"                                          |

  @BS-624 @FS-644
  Scenario: A sandbox Tool's description ends with drome's paragraph
    Given the sandbox Tool "py" declares the description "Runs Python."
    And "n1" is an agent node on the test model granted "py"
    When the job runs
    Then every request of "n1" offers "py" with a description starting "Runs Python." and then naming "drome-input list" and "drome-input read"

  @BS-625 @FS-645
  Scenario: Code in a sandbox reads its node's inputs with drome-input
    Given the Dataset "ds" holds the items "a.md" and "b.md", imported from a folder
    And "n1" reads the input "notes" and the Dataset "ds", granted a sandbox Tool whose script runs "drome-input list", "drome-input read notes" and "drome-input read other"
    When the test model calls that Tool once on "n1"
    Then the list names "notes" and the items of "ds" with their paths "a.md" and "b.md"
    And the read of "notes" gives its bytes, recorded as a read of the attempt
    And the read of "other" exits 1, naming "other"
