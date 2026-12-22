@area-5.19
Feature: Adding a Dataset's items from a session
  A session adds a text item through the MCP server, and the owner adds files on drome's host
  through the CLI, each as the API's import does.

  Background:
    Given the Dataset "ds" holds no items

  @BS-573 @FS-591
  Scenario: A session adds Dataset items through the MCP server
    When "owner" calls "dataset_import" with the Dataset "ds" and the text "seed one", and then with "seed two"
    Then the answers give versions 1 and 2 and items 1 and 2, each digest the SHA-256 of its text
    And item 2 of "ds" has the second digest and the labels "ds" declares

  @BS-574 @FS-592
  Scenario Outline: The MCP server refuses what it cannot add
    When "owner" calls "dataset_import" with <call>
    Then the result is an error <error>
    And "ds" holds no items

    Examples:
      | call                                          | error                                         |
      | the Dataset "ds" and 1048577 bytes of text    | "too-large", naming 1048576 and 1048577       |
      | the Dataset "nope" and the text "seed"        | as the API refuses it, naming "nope"          |

  @BS-575 @FS-593
  Scenario: The CLI streams files into a Dataset, in order
    Given the files "a.txt" of 10 bytes, "big.bin" of 64 MiB and "c.txt" of 20 bytes
    When "owner" runs "drome dataset import ds a.txt big.bin c.txt"
    Then "ds" holds items 1 to 3 in that order, in one version, each digest the SHA-256 of its file
    And the command printed one answer naming the three, and exited 0
    And its peak resident memory stayed below 32 MiB

  @BS-576 @FS-594
  Scenario Outline: The CLI stops at the first refusal
    Given the file "a.txt" and the file "b.txt"
    When "owner" runs "drome dataset import <args>"
    Then the command exited <status>, <said>
    And "ds" holds no items

    Examples:
      | args                    | status | said                                        |
      | ds a.txt missing.txt    | 2      | naming "missing.txt"                        |
      | nope a.txt b.txt        | 1      | printing the API's refusal naming "nope" once |
