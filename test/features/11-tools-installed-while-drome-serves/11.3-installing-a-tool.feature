@area-11.3
Feature: Installing a tool
  One operation names where a tool's server is, reads its template and its skills from it and
  applies the Tool at once; drome keeps what it read by digest, and a server that later serves
  another definition is not called until it is installed again.

  @BS-883 @FS-894
  Scenario Outline: install reads a tool's template and applies it as a Tool
    When the owner installs the conforming test tool server through <surface>, <naming>, with the credential "kit-key"
    Then reading the Tool "<tool>" gives version 1, the endpoint given, the credential "kit-key" and the calls "probe" and "slow" of class "reads"
    And each call reads with the description and the schema the server lists

    Examples:
      | surface           | naming              | tool      |
      | the command       | with no name        | probe-kit |
      | the MCP tool      | with the name "k2"  | k2        |
      | the API           | with the name "k3"  | k3        |
      | the Python client | with the name "k4"  | k4        |

  @BS-884 @FS-895
  Scenario: The answer shows what was installed
    When the owner installs the test tool "kit"
    Then the answer names the Tool "kit" at version 1
    And the answer gives "read" with the class "reads", and "write" with the class "acts" and the risk class "send-outside"
    And the answer names the skill "kit-skill"

  @BS-885 @FS-896
  Scenario: A tool in an image is installed by starting it once
    Given the conforming test tool server is an image that records each start
    When the owner installs it by its image and its command
    Then the server was started once, and no unit of it remains
    And reading the Tool "probe-kit" gives a server of that image and command, and the calls "probe" and "slow"

  @BS-886 @FS-897
  Scenario Outline: A server whose template cannot be read is not installed
    When the owner installs <server>
    Then the installation is refused "template-not-read", naming <naming>
    And "objects" lists no Tool

    Examples:
      | server                                             | naming                  |
      | an endpoint that is a closed port                  | the refused connection  |
      | a test tool with its resources switched off        | the missing resource    |
      | a test tool whose template is not YAML             | the template            |
      | a test tool whose template names an "endpoint"     | "endpoint"              |

  @BS-887 @FS-898
  Scenario Outline: The spec of an installation holds the server's part alone
    When the owner installs the conforming test tool server with a spec holding <spec>
    Then <outcome>

    Examples:
      | spec                                                          | outcome                                                                       |
      | a timeout of 30 seconds and a source of public confidentiality | the Tool "probe-kit" reads with that timeout and those labels                 |
      | "calls"                                                       | the installation is refused "not-the-servers", naming "calls", and no Tool is applied |
      | "class"                                                       | the installation is refused "not-the-servers", naming "class", and no Tool is applied |
      | "endpoint"                                                    | the installation is refused "server-named-twice", and no Tool is applied      |

  @BS-888 @FS-899
  Scenario Outline: Only the owner installs
    Given "member-1" may declare a Tool in the project "pa"
    When "member-1" installs the conforming test tool server through <surface>
    Then the installation is refused "not-the-owner"
    And the server received no request, and "objects" lists no Tool

    Examples:
      | surface           |
      | the command       |
      | the MCP tool      |
      | the API           |
      | the Python client |

  @BS-889 @FS-900
  Scenario Outline: An installation grants nothing
    Given the owner installed the test tool "kit" in "pa" as outside the trust boundary, where the member "sa" may declare jobs and lists no tool
    And <then>
    When "sa" declares a job whose node's "tools" is "kit.read"
    Then the job is <outcome>

    Examples:
      | then                                                                          | outcome  |
      | nothing more was done                                                         | rejected |
      | the owner added "kit" to the entry of "sa"                                    | rejected |
      | the owner added "kit" to the entry of "sa" and approved "kit" for "pa"        | admitted |

  @BS-890 @FS-901 @FS-902
  Scenario: An installation keeps the tool's skills and what it read, by digest
    When the owner installs the test tool "kit" as "kit" twice, and applies the Tool "hand" naming the same server from a manifest
    Then reading version 2 of "kit" gives the installed skill "kit-skill" with "SKILL.md" and "notes.md", each with its digest and its size
    And versions 1 and 2 of "kit" read with the same template digest and the same definition digests for "read" and "write", each of 64 hexadecimal characters
    And "hand" reads with nothing installed

  @BS-891 @FS-901
  Scenario: A skill that is no Agent Skill refuses the installation
    Given a test tool whose skill "kit-skill" has no frontmatter
    When the owner installs it
    Then the installation is refused "skill-not-read", naming "kit-skill"
    And "objects" lists no Tool

  @BS-892 @FS-903
  Scenario: An endpoint that serves another definition is not called
    Given the owner installed the test tool "kit", and applied the Tool "hand" naming the same server from a manifest
    And a node called "kit.read" and was answered
    And the description "kit" serves for "read" was then changed, and the test clock moved 61 seconds
    When nodes call "kit.read", then "kit.write", then "hand.read"
    Then the attempt that called "kit.read" failed with class "policy" and the reason "tool-changed", naming "kit" and "read"
    And the server received one "tools/call" after the change, that of "hand"
    And reading the Tool "kit" gives it as changed, naming "read"
    And the attempt that called "kit.write" failed with class "policy" and the reason "tool-changed"
    And the call of "hand.read" was answered

  @BS-893 @FS-904
  Scenario: A started Tool is compared in the unit of each call
    Given the owner installed a test tool by its image, and the image was then replaced under the same name by one listing another description for "read"
    When a node calls "read" of it
    Then the unit received one "tools/list" and no "tools/call"
    And the attempt failed with class "policy" and the reason "tool-changed", naming "read"

  @BS-894 @FS-905
  Scenario: Installing again makes the next version, read anew
    Given the Tool "kit" reads as changed, after its server changed the description of "read"
    When the owner installs the same endpoint as "kit" again, and a node of a new job calls "kit.read"
    Then "kit" is at version 2 with the server's new description of "read", and is not changed
    And version 1 of "kit" still reads as changed
    And the call was answered
