@area-5.15
Feature: Adding a model, from example 06
  A model list names the API version Anthropic's needs, and the skill stores a key from the
  owner's environment variable with the drome command alone.

  @BS-452 @FS-500
  Scenario Outline: A model list request names an Anthropic API version
    Given a test model server listing the ids "tm" and "tm-big", reached only from drome's host
    And "owner" has set the Secret "k" in "pa"
    When "owner" asks the endpoint what it serves through <surface>, <naming>
    Then the server received the header "anthropic-version" with the value "2023-06-01"
    And the server received <credential>

    Examples:
      | surface        | naming                         | credential       |
      | the CLI        | naming the secret "k" for "pa" | the value of "k" |
      | the MCP server | naming the secret "k" for "pa" | the value of "k" |
      | the CLI        | naming no secret               | no credential    |
      | the MCP server | naming no secret               | no credential    |

  @BS-453 @FS-501
  Scenario: The skill stores a key from an environment variable
    When the client skill "drome-add-model" is read through the API
    Then its text holds a line with "$env:" followed by "| drome secret set" and "--stdin", and no "ssh"
    And its text holds a line with "printenv" followed by "| drome secret set" and "--stdin", and no "ssh"

  @BS-468 @FS-511
  Scenario: The skill names a server without tool calls
    When the client skill "drome-add-model" is read through the API
    Then its text holds a line with "tool choice" and "toolCalls: false"
