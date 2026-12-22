@area-4.10
Feature: The session's responses, trusted by a policy
  A policy may declare the session's responses trusted, recorded as its doing; the default stays
  untrusted; a project's policy cannot trust them where the owner's says untrusted; posts are
  unchanged.

  @BS-686 @FS-705 @FS-723
  Scenario Outline: Under a policy trusting the session, its response adds no label, and an act is not held
    Given "j1" runs under <policy>
    And "n1" reads only an artifact labelled trusted, and declares the approval mode "preApproved" for "probe-acts" at target "rig-01" with a count of 1
    And "n1" raises a request to the session
    When the session responds to the request of "n1" through the MCP server, and the next attempt of "n1" calls "probe-acts" at "rig-01" and gives a final answer
    Then the output of "n1" is labelled <label>
    And <act>
    And <record>

    Examples:
      | policy          | label       | act                                                  | record                                                                   |
      | "p-trust"       | "trusted"   | "probe-acts" was invoked with no approval question   | the response's record names "p-trust" and its version as what trusted it |
      | the base policy | "untrusted" | the call to "probe-acts" raised an approval question | the response's record names no policy as trusting it                     |

  @BS-687 @FS-706
  Scenario Outline: A project's policy cannot trust the session where the owner's says untrusted
    Given the owner's policy <owner>
    When "owner" applies a policy of "pa" declaring "sessionResponses" "trusted"
    Then <result>

    Examples:
      | owner                                   | result                                                                                                                                                            |
      | declares "sessionResponses" "untrusted" | the policy of "pa" is rejected, naming "sessionResponses"                                                                                                         |
      | declares nothing of "sessionResponses"  | the policy of "pa" is registered, a session response under it adds no label, and a post of the session to a conversation under it takes the conversation's labels |
