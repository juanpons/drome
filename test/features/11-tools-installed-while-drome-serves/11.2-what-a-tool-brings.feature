@area-11.2
Feature: What a tool brings
  A tool serves its own Tool manifest, as a template, and its skills, as resources, and drome
  tool check says of each whether it is one a drome can read.

  @BS-881 @FS-891 @FS-892
  Scenario Outline: drome tool check reads the template and the skills a server serves
    When "drome tool check" is run on the conforming test tool server <resources>
    Then it writes "T-15 <line>" and "T-16 <line>", and exits 0

    Examples:
      | resources                       | line    |
      | as it is                        | pass    |
      | with its resources switched off | skipped |

  @BS-882 @FS-893
  Scenario Outline: Each of the two rules fails for a server that breaks it
    Given a test tool breaking the rule <rule>: it serves <broken>
    When "drome tool check" is run on it
    Then it writes "<rule> fail", naming <naming>, and exits 1

    Examples:
      | rule | broken                                                                 | naming       |
      | T-15 | a template that is not YAML                                            | the template |
      | T-15 | a template with no "calls"                                             | "calls"      |
      | T-15 | a template that names an "endpoint"                                    | "endpoint"   |
      | T-15 | a template that names a "credential"                                   | "credential" |
      | T-15 | a template whose call "write", of class "acts", names no compensation  | "write"      |
      | T-15 | a template listing the call "absent", which it does not list as a tool | "absent"     |
      | T-16 | a skill "probe-kit" whose frontmatter's name is "other"                | "probe-kit"  |
      | T-16 | a skill "probe-kit" with no frontmatter                                | "probe-kit"  |
