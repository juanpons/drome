@area-5.28
Feature: Listing what is declared, and what runs
  objects lists and object reads what is declared, a Project among it; views lists what view
  reads, jobs and schedules; both show what is live, and all adds the rest.

  @BS-828 @FS-840
  Scenario Outline: objects lists what is live, and with all what was deleted
    Given "pa" holds the Model "tm", and the Dataset "ds" and the Check "c1", both deleted
    When "member-1" lists the objects <surface>, without all and with all
    Then the first listing holds "tm", and neither "ds" nor "c1"
    And the second holds "tm" with exactly "kind", "name", "project" and "version", and "ds" and "c1" each marked deleted at the time of its deletion

    Examples:
      | surface                   |
      | through the API           |
      | through the CLI           |
      | through the MCP server    |
      | through the Python client |

  @BS-829 @FS-841
  Scenario Outline: objects and object read a Project
    Given "owner" has declared the Project "pa" at versions 1 and 2, and the Project "pb"
    When "owner" and "member-1" each list the kind "Project" and read the Projects "pa", "pa" at version 1, "pb" and "shared" <surface>
    Then the listing of "owner" holds "pa" at version 2 and "pb", and that of "member-1" holds "pa" alone
    And each read of "pa" answers the spec of the version asked, as the API's read of the project gives it
    And the read of "pb" by "member-1" is refused "other-project"
    And each read of "shared" is refused "not-found"

    Examples:
      | surface                   |
      | through the API           |
      | through the CLI           |
      | through the MCP server    |
      | through the Python client |

  @BS-830 @FS-842
  Scenario Outline: views lists the jobs and schedules of a project
    Given "pa" holds the active Schedule "s1", fired twice, the job of its second firing held running
    And "pa" holds the job "j1", applied by "member-1" after that firing and held running
    And "pb" holds a job held running
    When "member-1" lists the views <surface>
    Then the listing holds, in this order, "s1", "j1" and the job of the second firing of "s1", and nothing of "pb"
    And the entry of "s1" gives its version, the state "active" and a last firing numbered 2
    And each job's entry gives its id, name, project, version, state and time of admission, and that of the firing's job the schedule "s1" and the firing 2
    And the listing is not truncated

    Examples:
      | surface                   |
      | through the API           |
      | through the CLI           |
      | through the MCP server    |
      | through the Python client |

  @BS-831 @FS-843
  Scenario Outline: views shows what is live, and takes filters
    Given "pa" holds the cancelled Schedule "s0" and the active Schedule "s1"
    And "pa" holds three finished jobs, one of them cancelled and one admitted by "s1", and one job held running
    When "member-1" lists the views through the CLI <options>
    Then <outcome>

    Examples:
      | options                         | outcome                                                                                              |
      | with no option                  | the listing holds "s1" and the running job alone                                                     |
      | with all                        | the listing holds both Schedules, "s0" with the state "cancelled", and the four jobs, each finished one with its outcome |
      | with all and the kind "Job"     | the listing holds the four jobs alone                                                                |
      | with all and the schedule "s1"  | the listing holds the one job "s1" admitted                                                          |
      | with all and the limit 2        | the listing holds both Schedules and the two jobs last admitted, and is truncated                    |
      | with the kind "Gadget"          | the listing is refused "bad-kind"                                                                    |

  @BS-832 @FS-844
  Scenario Outline: objects and object refuse the kind Job, naming views and view
    Given the job "j1" has finished
    When "member-1" lists the objects of the kind "Job" and reads the object "j1" of the kind "Job" <surface>
    Then the listing is refused "bad-kind", its reason naming "views"
    And the read is refused "bad-kind", its reason naming "view"

    Examples:
      | surface                   |
      | through the API           |
      | through the CLI           |
      | through the MCP server    |
      | through the Python client |

  @BS-858 @FS-869
  Scenario Outline: objects and object read an Import
    Given "pa" has exported an artifact to "pb" as "report", twice
    When "member-2" lists the kind "Import", lists with no kind, and reads the Imports "report", "report" at version 1 and "nope" <surface>
    Then both listings hold the Import "report" at version 2
    And each read of "report" answers the digest of the version asked, as the API's read of the import gives it
    And the read of "nope" is refused "not-found"
    And the listing of the kind "Import" by "member-1" holds no "report"
    And a delete of the Import "report" by "owner" is refused "not-deletable", and the import is still read

    Examples:
      | surface                   |
      | through the API           |
      | through the CLI           |
      | through the MCP server    |
      | through the Python client |
