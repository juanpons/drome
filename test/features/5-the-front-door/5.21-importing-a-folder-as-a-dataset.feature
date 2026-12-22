@area-5.21
Feature: Importing a folder as a Dataset
  The CLI imports a folder's files as items keeping their paths, in natural order, skipping
  hidden, linked and binary files; one import is one version, added whole or not at all, one file
  open at a time; a file already present is skipped, a changed one corrects the item at its path,
  and the path is shown wherever an item is named.

  Background:
    Given the Dataset "ds" holds no items

  @BS-605 @FS-621 @FS-623
  Scenario: A folder's files become one version's items, in natural order, with their paths
    Given the folder "F" holds "2.md", "10.md", "a/1.md" and "a/b/c.md"
    And the files "x.txt", "y.txt" and "z.txt"
    When "owner" runs "drome dataset import ds x.txt y.txt z.txt"
    And "owner" runs "drome dataset import ds F"
    Then "ds" has versions 1 and 2, holding 3 and 7 items
    And items 4 to 7 of "ds" have the paths "2.md", "10.md", "a/1.md" and "a/b/c.md", each digest the SHA-256 of its file
    And each command printed one answer naming its version and its items

  @BS-606 @FS-622
  Scenario: A folder import skips hidden, linked and binary files, and lists them
    Given the folder "F" holds "a.md", ".env", ".git/config", "img.png" with a zero byte at offset 100, and "latin.txt" of Latin-1 text holding "é"
    And the folder "F" holds "link.md", a symbolic link to "a.md"
    When "owner" runs "drome dataset import ds F"
    Then "ds" holds the items "a.md" and "latin.txt", each the bytes of its file
    And the answer lists ".env" and ".git/config" as "hidden", "link.md" as "link" and "img.png" as "binary"

  @BS-607 @FS-624
  Scenario Outline: An import that cannot be made whole adds nothing
    Given the folder "F" holds "a.md" and "b.md"
    And <setup>
    When "owner" runs "drome dataset import <dataset> F"
    Then the command exited <status>, <said>
    And "ds" has no version

    Examples:
      | setup                              | dataset | status | said                                     |
      | the owner cannot read "F/b.md"     | ds      | 2      | naming "b.md"                            |
      | nothing more                       | nope    | 1      | printing the refusal naming "nope"       |

  @BS-608 @FS-625
  Scenario: An import holds one file open at a time
    Given the folder "F" holds 3000 files of 1 KiB
    When "owner" runs "drome dataset import ds F" with a limit of 64 open files
    Then the command exited 0
    And "ds" has one version, holding 3000 items

  @BS-609 @FS-626
  Scenario Outline: A named file has its path from the current directory
    Given the directory "D" holds "a.txt" and "sub/b.txt", and "c.txt" is beside "D"
    When "owner" runs "drome dataset import ds <files>" in "D"
    Then <outcome>

    Examples:
      | files               | outcome                                                              |
      | ./a.txt sub/b.txt   | "ds" holds the items "a.txt" and "sub/b.txt"                          |
      | a.txt ../c.txt      | the command exited 2, naming "../c.txt", and "ds" has no version      |

  @BS-610 @FS-627 @FS-628
  Scenario: Importing again skips what is present and corrects what changed
    Given the folder "F" holds "a.txt", "b.txt" and "c.txt"
    When "owner" runs "drome dataset import ds F"
    And "owner" runs "drome dataset import ds F" again
    And "F/a.txt" changes, and "owner" runs "drome dataset import ds F"
    And "F/a.txt" changes back, and "owner" runs "drome dataset import ds F"
    Then the second import made no version, exited 0, and its answer counts 3 "present"
    And version 2 of "ds" adds item 4, path "a.txt", superseding item 1, its answer naming "corrects 1"
    And version 3 of "ds" adds item 5, path "a.txt", superseding item 4, its answer naming "corrects 4"
    And items 1 and 4 of "ds" are unchanged

  @BS-611 @FS-627
  Scenario: A file named twice in one command is added once
    Given the file "a.txt"
    When "owner" runs "drome dataset import ds a.txt a.txt"
    Then "ds" holds one item, "a.txt", and the answer counts 1 "present"

  @BS-612 @FS-629
  Scenario: An item's path is shown wherever the item is named
    Given the folder "F" holds "incidents/0001.md"
    And "owner" ran "drome dataset import ds F", then changed "F/incidents/0001.md" and ran it again
    When a job runs whose agent node "n1" on the test model and program node "p1" read "ds" with items "all"
    Then the item read, the version's listing and "lineage()" give each item's path and the second item's supersession of the first
    And "GET /v1/attempt" of "p1" gives each input's path and supersession
    And the request of "n1" carries the input lines "drome: input from ds item 1 incidents/0001.md" and "drome: input from ds item 2 incidents/0001.md"

  @BS-670 @FS-691
  Scenario: A reader is given the current items, or every item when it asks
    Given "ds" holds "a.md" as item 1 and "b.md" as item 2, and item 3 corrects item 1
    When a job runs whose agent node "n1" on the test model and program node "p1" read "ds", and whose node "n2" on the test model reads "ds" with items "all"
    Then the request of "n1" carries input lines for items 2 and 3 of "ds" and none for item 1
    And "drome-input list" in "p1" names items 2 and 3 alone, and "drome-input read" of item 1 exits 1, naming it
    And the request of "n2" carries input lines for items 1, 2 and 3 of "ds"
    And the lineage of "p1" records reading items 2 and 3 of "ds" alone
    And the listing of the version of "ds" the job read gives items 1, 2 and 3
