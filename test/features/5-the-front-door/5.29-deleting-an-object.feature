@area-5.29
Feature: Deleting an object
  The owner deletes an object of any registered kind that nothing live uses; its versions stay
  readable, marked deleted, its name is free, and what it held outside its record goes with it.

  @BS-833 @FS-845
  Scenario Outline: The owner deletes an object of any registered kind
    Given "pa" holds <object>
    When "owner" deletes it through the CLI, through the MCP server, through the API and through the Python client, applying it again between
    Then each answer names it, its kind, its latest version and a time
    And after each delete it reads at every version applied before, marked deleted at that time
    And after each delete listing the objects leaves it out, and with all gives it marked deleted

    Examples:
      | object                                         |
      | the Model "tm" at versions 1 and 2             |
      | the Tool "t1" at versions 1 and 2              |
      | the Check "c1" at versions 1 and 2             |
      | the Policy "pol" at versions 1 and 2           |
      | the Secret "k" at versions 1 and 2             |
      | the Conversation "cv" on drome's own agora     |
      | the Role "r1" at versions 1 and 2              |
      | the Template "tp" at versions 1 and 2          |
      | the Dataset "ds" holding 3 items in 2 versions |
      | the cancelled Schedule "s0"                    |

  @BS-834 @FS-845
  Scenario: A name applied again takes the next version, and a Dataset has no delete of its own
    Given "pa" holds the Model "tm" at versions 1 and 2, and the Dataset "ds" holds 3 items in 2 versions
    When "owner" deletes the Model "tm" through the CLI and applies "tm" again
    Then listing the objects gives "tm" at version 3, not marked deleted
    And reading "tm" at version 1 and at version 2 still gives each marked deleted
    And "drome dataset delete ds" is refused as a command drome does not have
    And the MCP server lists no tool "dataset_delete"
    And "DELETE /v0/datasets/ds" is answered 404, and "ds" holds 3 items in 2 versions

  @BS-835 @FS-846
  Scenario: An object in use is not deleted
    Given a job held running has a node on the Model "tm", and the active Schedule "s1" names "tm" in its job
    And the Project "pa" names the Policy "pol" as its policy
    When "owner" deletes the Model "tm", the Policy "pol" and the Check "nonempty" of the project "drome" through the CLI
    Then the delete of "tm" is refused "in-use", naming the job and "s1"
    And the delete of "pol" is refused "in-use", naming "pa"
    And the delete of "nonempty" is refused "built-in"
    And each of the three reads as before, not marked deleted
    When the job finishes, "owner" cancels "s1" and deletes the Model "tm" through the CLI
    Then "tm" reads marked deleted

  @BS-836 @FS-847
  Scenario Outline: No job names a deleted object
    Given the Check "c1" has versions 1 and 2, and "owner" has deleted it
    When "member-1" applies <manifest>
    Then it is refused with a reason naming "c1" and "deleted", and nothing is admitted or registered

    Examples:
      | manifest                                    |
      | a job whose node's contract names "c1"      |
      | a job whose node's contract names "c1@1"    |
      | a Schedule whose job's node names "c1"      |

  @BS-837 @FS-848
  Scenario: A deleted Secret's values are erased
    Given the Secret "k" has versions 1 and 2, each a value of 32 random characters
    When "owner" deletes the Secret "k" through the CLI
    Then a search of drome's state, its store and its logs finds neither value
    And reading "k" at version 1 and at version 2 gives each marked deleted, with no value

  @BS-838 @FS-849
  Scenario Outline: A deleted Conversation's messages are erased, where its agora is reached
    Given the Conversation "cv" <held>, holding 3 messages
    When "owner" deletes the Conversation "cv" through the CLI
    Then the answer gives the agora as <agora>
    And "cv" reads marked deleted, and reading its messages is refused, naming "cv" and "deleted"
    And drome holds none of the 3 messages' texts

    Examples:
      | held                                              | agora                                   |
      | on drome's own agora                              | "erased", with 3 messages, each of which the agora answers as erased |
      | at an agora of its own, which has been stopped    | "not-reached", naming the endpoint of "cv" |

  @BS-839 @FS-850
  Scenario: A deleted object's approvals and kept state end with it
    Given "owner" has approved the outside Model "om" for "pa"
    And one call of the started Tool "st" has left 4 KiB under one state key
    When "owner" deletes the Model "om" and the Tool "st" through the CLI
    Then the approvals hold none of "om", and with all hold it as ended, "deleted", at the time of the delete
    And a Model applied as "om" with the same spec is not approved
    And no state of "st" is on drome's host

  @BS-840 @FS-851
  Scenario: A Schedule is deleted once it is cancelled, and its name is free
    Given the active Schedule "s1" has fired twice
    When "owner" deletes the Schedule "s1" through the CLI, cancels it, deletes it again, applies "s1" again and it fires
    Then the first delete is refused "in-use", its reason naming "cancel"
    And the second deletes it, and the job of its firing 2 reads as before the delete
    And the new "s1" takes the next version and is "active"
    And its first firing is numbered 3

  @BS-841 @FS-852
  Scenario Outline: Only the owner deletes, and a Job is not deleted
    Given "pa" holds the Model "tm", and the job "j1" has finished
    When <who> deletes <what> <surface>
    Then the delete is refused <refusal>
    And "tm", "pa" and "j1" read as before

    Examples:
      | who        | what             | surface                   | refusal                                     |
      | "member-1" | the Model "tm"   | through the CLI           | "not-the-owner"                             |
      | "member-1" | the Model "tm"   | through the MCP server    | "not-the-owner"                             |
      | "member-1" | the Model "tm"   | through the API           | "not-the-owner"                             |
      | "member-1" | the Model "tm"   | through the Python client | "not-the-owner"                             |
      | "owner"    | the Job "j1"     | through the CLI           | "not-deletable", its reason naming "cancel" |

  @BS-979 @FS-981
  Scenario Outline: A Project is deleted once it holds nothing live
    Given "pa" holds the Model "tm", the cancelled Schedule "s1", the Policy "pol" that "pa" names as its policy and a job held running, and the Project "pb" accepts exports from "pa"
    When "owner" deletes the Project "pa" through the CLI
    Then the delete is refused "in-use", its reason naming "tm", "s1", "pol", the job and "pb"
    And the Project "pa" reads as before, not marked deleted
    When "owner" deletes "tm" and "s1", applies "pa" naming no policy and deletes "pol", the job finishes, and "pb" is applied accepting exports from no project
    And "owner" deletes the Project "pa" <surface>
    Then the answer names "pa", its latest version and the time
    And the Project "pa" reads at each of its versions marked deleted

    Examples:
      | surface                   |
      | through the CLI           |
      | through the MCP server    |
      | through the API           |
      | through the Python client |

  @BS-980 @FS-981
  Scenario Outline: A Project drome needs is not deleted
    When "owner" deletes the Project <project> through the CLI
    Then the delete is refused "built-in"

    Examples:
      | project   |
      | "default" |
      | "shared"  |
      | "drome"   |

  @BS-981 @FS-982
  Scenario: What a deleted Project leaves is the owner's to read
    Given "member-1" is a member of "pa", whose job "j1" has finished with a result, and "pa" holds nothing live
    When "owner" deletes the Project "pa" through the CLI
    Then "owner" reads the status of "j1", its result and its result's artifact as before the deletion
    And "member-1" is refused "other-project" for each of the three
    And the Projects listed hold no "pa", and with all hold "pa" marked deleted

  @BS-982 @FS-983
  Scenario: A deleted Project's name stays taken
    Given "owner" has deleted the Project "pa", which held nothing live
    When "owner" applies a Project named "pa", and a Model whose project is "pa"
    Then each is refused with a reason naming "pa" and "deleted"
    And every version of the Project "pa" reads marked deleted, and no such Model is registered

  @BS-983 @FS-984
  Scenario: A deleted Project is no project of its members
    Given "owner" is a member of "default" and of "pa" alone, and "pa" holds nothing live
    When "owner" applies a Model naming no project, and lists the objects naming no project
    Then both are refused "project-required"
    When "owner" deletes the Project "pa" through the CLI, applies the Model again, and lists again
    Then the Model is registered in "default", and the listing is that of "default"

  @BS-984 @FS-985
  Scenario Outline: The owner moves an object to the project default
    Given "pa" holds the Dataset <ds> at versions 1 and 2 with two items and the outside Model <om> approved for "pa", and the finished job "j1" of "pa" read <ds>
    When "owner" moves the Dataset <ds> and the Model <om> of "pa" <surface>
    Then each answer names the object, its latest version, "pa" as where it was and "default" as where it is
    And <ds> reads in "default" at versions 1 and 2 with both items, and <om> is approved for "default"
    And a job of "default" that reads <ds> and runs a node on <om> is admitted and reads both items
    And <ds> and <om> read in "pa" at each version marked moved, naming "default"
    And the lineage of the result of "j1" names <ds> of "pa"

    Examples:
      | ds    | om    | surface                   |
      | "ds1" | "om1" | through the CLI           |
      | "ds2" | "om2" | through the MCP server    |
      | "ds3" | "om3" | through the API           |
      | "ds4" | "om4" | through the Python client |

  @BS-985 @FS-986
  Scenario Outline: A move is refused where a delete is, and where default has the name
    Given "pa" holds the Model "tm" with a job held running on it, the Model "tn", the Secret "k" and the cancelled Schedule "s1"
    And "default" holds the Model "td", and held a Model "tn" that "owner" deleted
    When <who> moves <what> through the CLI
    Then the move is refused <refusal>
    And every object named reads where it was, as before

    Examples:
      | who        | what                                   | refusal                        |
      | "member-1" | the Model "tn" of "pa"                 | "not-the-owner"                |
      | "owner"    | the Model "tm" of "pa"                 | "in-use", naming the job       |
      | "owner"    | the Model "tn" of "pa"                 | "name-taken"                   |
      | "owner"    | the Secret "k" of "pa"                 | "not-movable"                  |
      | "owner"    | the Schedule "s1" of "pa"              | "not-movable"                  |
      | "owner"    | the Project "pa"                       | "not-movable"                  |
      | "owner"    | the Model "td" of "default"            | "already-there"                |
      | "owner"    | the Check "nonempty" of "drome"        | "built-in"                     |

  @BS-986 @FS-987
  Scenario: A moved Model keeps the record of the job that made it
    Given "pa" holds the Model "rm" at version 1, applied by "owner", and at version 2, registered by the finished job "j2" of "pa" and allowed by "owner"
    When "owner" moves the Model "rm" of "pa" through the CLI
    Then version 2 of "rm" reads in "default" with the registration it read with in "pa", naming "j2", its artifact's digest and that artifact's receipt
    And version 1 of "rm" reads in "default" with no registration
    And the receipt version 2 names is served

  @BS-987 @FS-988 @FS-854
  Scenario: A move out of shared ends the approvals other projects held
    Given "shared" holds the outside Model "om", approved for "pa" and for "pb", and no job or Schedule names it
    When "owner" moves the Model "om" of "shared" through the CLI
    Then the approvals hold none of "om", and with all hold both as ended, "moved", by "owner" at the time of the move
    And a job of "default" that runs a node on "om" is refused at admission as one never approved is
    When "owner" approves "om" for "default"
    Then the same job is admitted
