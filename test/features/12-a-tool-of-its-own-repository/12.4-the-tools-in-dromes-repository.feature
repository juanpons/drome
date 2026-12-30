@area-12.4
Feature: The tools in drome's repository
  Each tool is a folder of tools/ with its own suite. A change runs the suites of what it touches,
  and a release of drome runs every one.

  @BS-999 @FS-1000
  Scenario: The list names every tool's folder, and CI has a job for each
    When "tools/SUITES" is read beside the folders of "tools/" and CI's jobs
    Then every tool it lists has a folder and a job of its name
    And every folder of "tools/" that holds a "tool.yaml" is listed
    And no path it lists as read by no suite is under "code/", "specs/", "tools/", ".gitea/" or "test/", but "test/examples/"

  @BS-1000 @FS-1001
  Scenario Outline: A change runs the suites of what it touches
    Given the scenario's repository, and a branch that changes <files>
    When the picker is asked what the branch runs
    Then it names <suites>

    Examples:
      | files                                                            | suites                               |
      | "tools/windows-pc/src/windows_pc/serve.py"                       | "windows-pc" alone                   |
      | "tools/academia/build.py" and "tools/android-phone/README.md"    | "academia" and "android-phone" alone |
      | "tools/jumping-sumo/src/jumping_sumo/link.py" and "README.md"    | "jumping-sumo" alone                 |
      | "tools/windows-pc/src/windows_pc/serve.py" and "code/Cargo.toml" | "windows-pc" and "drome" alone       |
      | "code/Cargo.toml", moved to "tools/windows-pc/Cargo.toml"        | "windows-pc" and "drome" alone       |
      | "tools/academia.pin"                                             | "drome" alone                        |
      | "tools/unlisted/main.py"                                         | "drome" alone                        |
      | "intent/INTENT.md"                                               | no suite                             |
      | "tools/SUITES"                                                   | every suite                          |
      | "tools/python/specs/pick_suites.py"                              | every suite                          |
      | ".gitea/workflows/linux.yaml"                                    | every suite                          |

  @BS-1001 @FS-1001
  Scenario: Where the picker cannot tell what changed, every suite runs
    Given the scenario's repository, and a branch that changes "tools/windows-pc/src/windows_pc/serve.py"
    When the picker is asked what the branch runs, compared with a commit the repository does not hold
    Then it names every suite

  @BS-1002 @FS-1002
  Scenario Outline: A change is measured from what its suite last passed
    Given the scenario's repository, where <history>
    And a later commit that changes "tools/jumping-sumo/src/jumping_sumo/link.py" alone
    When the picker is asked what that commit runs on <ref>
    Then it names <suites>

    Examples:
      | history                                                                               | ref      | suites                           |
      | a branch's first commit changes "code/Cargo.toml"                                     | a branch | "drome" and "jumping-sumo" alone |
      | every suite passed, and then "code/Cargo.toml" changed and drome's suite did not pass | "main"   | "drome" and "jumping-sumo" alone |
      | "code/Cargo.toml" changed, and then every suite passed                                | "main"   | "jumping-sumo" alone             |
      | no suite is recorded as passed                                                        | "main"   | every suite                      |

  @BS-1003 @FS-1003
  Scenario Outline: A push has one verdict, whatever was picked
    Given the picker named <picked>
    And CI's jobs ended <results>
    When the verdict is given
    Then <verdict>

    Examples:
      | picked                   | results                                         | verdict                       |
      | "windows-pc"             | "windows-pc" passed and the others were skipped | it passes                     |
      | no suite                 | every one was skipped                           | it passes                     |
      | "windows-pc" and "drome" | "windows-pc" passed and "drome" failed          | it fails, naming "drome"      |
      | "windows-pc" and "drome" | "windows-pc" passed and "drome" was cancelled   | it fails, naming "drome"      |
      | "windows-pc"             | every one was skipped                           | it fails, naming "windows-pc" |
      | "windows-pc"             | "windows-pc" gave no result                     | it fails, naming "windows-pc" |

  @BS-1004 @FS-1004
  Scenario: A release of drome runs every suite before it builds
    When the picker is asked what the tags "drome-v9.9.9", "drome-v9.9.9-rc1" and "academia-v9.9.9" run
    Then it names every suite for the first two, and not "drome" for the third
    And the release workflow has a job for each suite, and builds only after the verdict passes

  @BS-1005 @FS-1005
  Scenario Outline: The lock knows a tool's code from what judges it
    Given the scenario's repository, and a pull request of "drome-coder" from the branch "build/x", changing <files>
    When the lock checks the pull request
    Then the lock <outcome>

    Examples:
      | files                                                            | outcome                                                   |
      | "tools/academia/src/academia/train.py"                           | passes                                                    |
      | "tools/academia/specs/FUNCTIONAL-SPECS.md"                       | fails, naming "tools/academia/specs/FUNCTIONAL-SPECS.md"  |
      | "tools/android-phone/test/GATE"                                  | fails, naming "tools/android-phone/test/GATE"             |
      | "tools/academia/METHOD.md"                                       | fails, naming "tools/academia/METHOD.md"                  |
      | "tools/unlisted/main.py"                                         | fails, naming "tools/unlisted/main.py"                    |
      | "tools/SUITES", listing "unlisted", and "tools/unlisted/main.py" | fails, naming "tools/SUITES" and "tools/unlisted/main.py" |
