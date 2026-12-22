@area-10.5
Feature: A program calls a Tool with drome-call
  Every program unit has drome-call, which makes one call of a granted Tool, names the node's
  inputs as the call's artifacts and publishes what the tool made as the node's output.

  @BS-772 @FS-790
  Scenario: drome-call makes one call of a granted Tool
    Given "n1" is a program node granted "probe", whose script runs "drome-call probe args.json" and "drome-call --json probe args.json", the file holding the object with "id" "a"
    When the job runs
    Then "probe" received two calls with "id" "a", each recorded as a call of the attempt
    And the first wrote the result's text and the second the result's structured content, and both exited 0

  @BS-773 @FS-791
  Scenario: --input names one of the node's inputs as an argument
    Given "n1" is a program node with the input "notes", granted "probe", whose script runs "drome-call --input doc=notes probe"
    When the job runs
    Then "probe" received "doc" as the object naming the digest and the size of "notes"

  @BS-774 @FS-792
  Scenario Outline: --output publishes an artifact the tool made
    Given "probe" answers the field "weights" naming an artifact it made, in a result of <size>
    And "n1" is a program node granted "probe", whose script runs "drome-call --output <field> probe"
    When the job runs
    Then <outcome>

    Examples:
      | size                                         | field    | outcome                                                             |
      | a few bytes                                  | weights  | the output of "n1" is the artifact the tool made                    |
      | a few bytes                                  | missing  | drome-call exited 1, naming "missing", and "n1" published no output |
      | 1 MiB of text under a spill limit of 64 KiB  | weights  | the output of "n1" is the artifact the tool made                    |

  @BS-775 @FS-793
  Scenario Outline: A tool's error ends drome-call with 1, and with the tool's class when it gives one
    Given "probe" answers the error "no GPU" <with>
    And "n1" is a program node granted "probe", whose script runs "drome-call probe" and then "echo after"
    When the job runs
    Then <outcome>

    Examples:
      | with                              | outcome                                                                                                   |
      | and no class                      | drome-call exited 1 with "no GPU" on its standard error, and the script wrote "after"                     |
      | and the class "capability"        | the attempt of "n1" failed with class "capability", source "task" and the reason "no GPU"                 |
      | and the class "capability", in 1 MiB of text under a spill limit of 64 KiB | the attempt of "n1" failed with class "capability", source "task" and the reason "tool-result-spilled" |

  @BS-776 @FS-794
  Scenario Outline: drome-call refuses what it cannot do, by its exit status
    Given "n1" is a program node granted "probe", whose script runs "<command>", the file "bad.json" holding a JSON array
    When the job runs
    Then drome-call exited <status><naming>
    And no call reached a tool

    Examples:
      | command                    | status | naming            |
      | drome-call other           | 1      | , naming "other"  |
      | drome-call                 | 2      |                   |
      | drome-call probe bad.json  | 2      |                   |

  @BS-825 @FS-791
  Scenario Outline: --input gives a Dataset's items as a list, and given again adds to it
    Given the Dataset "pairs" holds three items, and "n1" is a program node with the input "notes" and the input "pairs" reading them all, granted "probe", whose script runs "<command>"
    When the job runs
    Then "probe" received "docs" as <received>

    Examples:
      | command                                              | received                                                              |
      | drome-call --input docs=pairs probe                  | a list of three objects, the items of "pairs" in their order          |
      | drome-call --input docs=notes --input docs=pairs probe | a list of four objects, "notes" first and then the items of "pairs" |
