@area-5.23
Feature: What drome-create-job tells a session
  drome serves the skill's five files as the specs hold them, the steps naming each reference file,
  and a program reads its inputs and hands over its answer with drome's two commands.

  @BS-659 @FS-684
  Scenario: The skill's files are the crate's copies
    When the client skill "drome-create-job" is read through the API
    Then its entry lists the files "SKILL.md", "planning.md", "programs.md", "recovery.md" and "tools-and-datasets.md", and no other
    And each file's bytes are the crate's copy's

  @BS-660 @FS-685
  Scenario: SKILL.md names each reference file and when to read it
    When the client skill "drome-create-job" is read through the API
    Then its "SKILL.md" has a table under its first heading with a row for each of "planning.md", "programs.md", "recovery.md" and "tools-and-datasets.md"
    And each of the four is named again in the text after that table

  @BS-661 @FS-686
  Scenario: A program reads its inputs with drome-input
    Given a program node "t1" reading the output of "p1" and the item "notes/a.md" of "ds"
    When "t1" runs "drome-input list", then "drome-input read" of each input, then "drome-input read other"
    Then the list names "p1", and the item of "ds" with its number and the path "notes/a.md"
    And each read gave that input's bytes
    And the read of "other" exited 1, naming "other"

  # Issue #277: python:3.13-slim's PATH is /usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin.
  @BS-667 @FS-686 @FS-669
  Scenario: A program calls drome-input and drome-output by name in an image whose PATH lacks them
    Given a program node "t1" reading the output of "p1" and declaring the output "summary"
    And "t1" runs in an image whose PATH is "/usr/local/bin:/usr/bin:/bin"
    When "t1" prints its PATH, then runs "drome-input list", "drome-input read p1" and "drome-output summary s.txt", each by its name alone
    Then the PATH "t1" printed is "/usr/local/bin:/usr/bin:/bin:/run/drome/bin"
    And the list names "p1"
    And the read of "p1" gave that input's bytes
    And its output "summary" is the bytes of "s.txt"

  @BS-662 @FS-687
  Scenario: A program hands over its final answer with drome-output
    Given a program node "t1" declaring the output "summary"
    When "t1" runs "drome-output answer a1.txt", then "drome-output answer a2.txt", then "drome-output summary s.txt"
    Then "t1"'s published final answer is the bytes of "a2.txt"
    And its output "summary" is the bytes of "s.txt"
