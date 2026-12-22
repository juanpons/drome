@area-5.22
Feature: Deleting a Dataset
  The owner deletes a Dataset that nothing live uses, from any surface; its name is free, its
  content is erased unless something else holds it, and lineage keeps its items, marked deleted.

  Background:
    Given the Dataset "ds" holds 3 items in 2 versions

  @BS-617 @FS-635
  Scenario Outline: The owner deletes a Dataset, and its name starts again
    When "owner" deletes "ds" <surface>
    Then reading "ds" is refused "unknown-dataset"
    And after "owner" applies "ds" again and imports one item, "ds" holds version 1 with that item alone, numbered 1

    Examples:
      | surface                   |
      | through the CLI           |
      | through the MCP server    |
      | through the API           |

  @BS-618 @FS-636 @FS-637
  Scenario: A deleted Dataset's content is erased unless held elsewhere, and lineage keeps its items
    Given item 1 of "ds" holds the bytes "A", and the Dataset "ds2" holds an item of the bytes "A"
    And a job read items 1 and 2 of "ds" and finished
    When "owner" deletes "ds" through the CLI
    Then resolving the digest of item 2 returns the deletion record
    And the digest of "A" still resolves through "ds2"
    And the answer counts 3 items, 2 erased and 1 kept
    And the job's lineage names items 1 and 2 with their digests, paths and labels, marked "deleted"
    And the digests of the job's log records are unchanged

  @BS-619 @FS-638
  Scenario: A Dataset in use is not deleted
    Given a job held running reads "ds"
    And an active Schedule's job reads "ds"
    When "owner" deletes "ds" through the CLI
    Then the delete is refused "in-use", naming the job and the Schedule
    And "ds" holds 3 items in 2 versions
    When the job finishes, the Schedule ends, and "owner" deletes "ds" through the CLI
    Then reading "ds" is refused "unknown-dataset"

  @BS-620 @FS-639
  Scenario Outline: Only the owner deletes a Dataset
    When "member-1" deletes "ds" <surface>
    Then the delete is refused "not-the-owner"
    And "ds" holds 3 items in 2 versions

    Examples:
      | surface                   |
      | through the CLI           |
      | through the MCP server    |
      | through the API           |

  @BS-671 @FS-689
  Scenario Outline: A deleted Dataset stays readable, marked deleted, until its name is applied again
    Given the Dataset "ds" has been applied at versions 1 and 2
    When "owner" deletes "ds" through the CLI
    Then listing the objects with all <surface> gives "ds" at version 2, marked deleted at the time of the delete
    And reading "ds" at version 1 and at version 2 <surface> gives each marked deleted at that time
    And every other entry of the listing holds exactly "kind", "name", "project" and "version"
    When "owner" applies "ds" again
    Then listing the objects <surface> gives "ds" at version 3, not marked deleted
    And reading "ds" at version 1 and at version 2 <surface> still gives each marked deleted

    Examples:
      | surface                   |
      | through the CLI           |
      | through the MCP server    |
      | through the API           |

  @BS-672 @FS-690
  Scenario Outline: An object naming a deleted item shows it, until the bytes are imported again
    Given the Model "m" names as its weights the item 1 of "ds"
    And the Tool "t" names as its VM disk the item 2 of "ds"
    And nothing but "ds" holds the bytes of those items
    When "owner" deletes "ds" through the CLI
    Then reading "m" <surface> answers deleted, naming the field "weights", the digest of item 1 and the time of the delete
    And reading "t" <surface> answers deleted, naming the field "vm.disk", the digest of item 2 and the time of the delete
    And listing the objects <surface> gives the entries of "m" and "t" with names-deleted true
    When "owner" imports the bytes of item 1 into "ds2"
    Then reading "m" <surface> answers no deleted, and its entry has no names-deleted
    And reading "t" <surface> still answers deleted

    Examples:
      | surface                   |
      | through the CLI           |
      | through the MCP server    |
      | through the API           |
