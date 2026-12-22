@area-11.6
Feature: An installed tool's skill
  drome serves the skills an installation read beside its own client skills and in the same
  way: the bytes it kept, for as long as the Tool is installed.

  @BS-927 @FS-936
  Scenario: drome serves an installed skill as it serves its own
    Given the owner installed the test tool "kit"
    When the entries are read, and the files of "kit-skill" through each of the three surfaces
    Then the entries hold "kit-skill" with the tool "kit" at version 1, and "drome-add-model" with no tool
    And the three surfaces give byte-identical "SKILL.md" and "notes.md", each matching the entry's digest and size and what the Tool reads as installed
    And the MCP server's "resources/list" lists both files of "kit-skill"

  @BS-928 @FS-937
  Scenario: An installed skill is the bytes drome kept
    Given the owner installed the test tool "kit"
    And the "SKILL.md" its server serves was then changed, and the server stopped
    When "skill://kit-skill/SKILL.md" is read through the MCP server
    Then the bytes are those read at the installation
    And the server received no request after the installation

  @BS-929 @FS-938
  Scenario Outline: A skill's name is one drome does not serve already
    Given the owner installed the test tool "kit"
    When the owner installs <tool>
    Then <outcome>

    Examples:
      | tool                                                              | outcome                                                                                |
      | a test tool serving a skill named "drome-add-model"               | the installation is refused "skill-name-taken", naming "drome-add-model", and no Tool is applied |
      | a second test tool, as "kit-2", serving a skill named "kit-skill" | the installation is refused "skill-name-taken", naming "kit-skill", and no Tool is applied |
      | the test tool "kit" again                                         | "kit" is at version 2                                                                  |

  @BS-930 @FS-939
  Scenario Outline: Installing again serves the new version's skills
    Given the owner installed the test tool "kit", whose server then served another "SKILL.md" for "kit-skill" and a second skill, "kit-more"
    And the owner installed it again
    And <then>
    When the entries are read
    Then <outcome>

    Examples:
      | then                                                                              | outcome                                                                                              |
      | nothing more was done                                                             | they hold "kit-skill" with the new digest and the tool "kit" at version 2, and "kit-more"            |
      | the server stopped serving "kit-more", and the owner installed it a third time    | they hold "kit-skill" and no "kit-more", and a read of a file of "kit-more" answers no such resource |

  @BS-931 @FS-940
  Scenario: A deleted Tool's skills are served no more
    Given the owner installed the test tool "kit", and then deleted the Tool "kit"
    When the entries are read, "drome skill get kit-skill" is run, and "skill://kit-skill/SKILL.md" is read through the MCP server
    Then the entries hold no "kit-skill"
    And the command is refused "unknown-skill", and the read answers no such resource

  @BS-932 @FS-941
  Scenario Outline: An installed skill is listed to the members of its Tool's project
    Given the owner installed the test tool "kit" in the project "pa"
    When "<member>", a member of "<project>" alone, reads the entries and "SKILL.md" of "kit-skill"
    Then <outcome>
    And the entries it is given hold "drome-add-model"

    Examples:
      | member   | project | outcome                                                                   |
      | member-1 | pa      | it is given the entry of "kit-skill" and the file                         |
      | member-2 | pb      | its entries hold no "kit-skill", and the read is refused "unknown-skill"  |
