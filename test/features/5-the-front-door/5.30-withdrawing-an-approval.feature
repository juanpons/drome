@area-5.30
Feature: Withdrawing an approval
  The owner takes an approval back; what is outside is then used no more, at once, by a job
  that runs as by a new one, until it is approved again.

  @BS-842 @FS-853
  Scenario: The owner withdraws an approval, on every surface
    Given the outside Tool "ot" has versions 1 and 2, both approved for "pa"
    When "owner" withdraws the approval of "ot", naming no version, through the CLI, through the MCP server, through the API and through the Python client, approving it again between, then withdraws version 2 a second time
    Then each of the four answers names version 2, its digest, "owner" and a time
    And the last withdrawal is refused "not-approved"
    And a withdrawal by "member-1" of version 1 is refused "not-the-owner", and the approval of version 1 stands
    And the approvals with all hold four approvals and four withdrawals of version 2, each a record of its own, in order

  @BS-843 @FS-854
  Scenario Outline: approvals lists what stands
    Given "owner" has approved the Model "om", the Tool "ot" and the Conversation "oc" for "pa", and version 1 of the Schedule "s2"
    And "owner" has withdrawn the approval of "ot", and deleted the Model "om"
    When "owner" reads the approvals <surface>, without all and with all
    Then the first answer holds those of "oc" and "s2" alone, each with its kind, name, version, digest and project
    And the second holds all four, that of "ot" ended by "owner" as "withdrawn" and that of "om" as "deleted"

    Examples:
      | surface                   |
      | through the API           |
      | through the CLI           |
      | through the MCP server    |
      | through the Python client |

  @BS-844 @FS-855
  Scenario Outline: What is withdrawn is used no more, at once
    Given the node "n1" of a job of "pa" <uses>
    When "owner" withdraws the approval of <object>, and the job goes on
    Then <server> received nothing more of "n1"
    And the attempt of "n1" ends "failed" with the reason "approval-withdrawn", naming <object> and its version
    And "n1" is "blocked", with a question for the owner naming them
    And a new job of "pa" naming <object> is refused "outside-not-approved"

    Examples:
      | uses                                                                  | object                    | server                 |
      | runs on the outside Model "om", its first response held and then released | the Model "om"        | the server of "om"     |
      | is granted the outside Tool "ot", and is between two calls of it      | the Tool "ot"             | the server of "ot"     |
      | has joined the outside Conversation "oc", and is between two posts    | the Conversation "oc"     | the agora of "oc"      |

  @BS-845 @FS-856
  Scenario: A node blocked by a withdrawal goes on after a new approval
    Given the node "n1" is blocked by the withdrawal of the approval of the Model "om"
    When "owner" answers "retry", then approves "om" again and answers "retry" once more
    Then the attempt of the first retry ends "failed" with the reason "approval-withdrawn", and the server of "om" received nothing
    And the attempt of the second sends the server of "om" a request, and "n1" completes

  @BS-846 @FS-857
  Scenario: A withdrawn Schedule version fires no more
    Given the Schedule "s2", declared by "sa", has its version approved, and a job of its last firing is held running
    When "owner" withdraws the approval of "s2", two of its due times pass, "owner" approves it again, and one more due time passes
    Then no job is admitted at the first two due times
    And the job that was running completes
    And a job is admitted at the third due time
