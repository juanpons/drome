@area-10.1
Feature: drome speaks MCP's revision 2026-07-28
  drome's tool client speaks the modern revision to a server that takes it and falls back to the
  legacy one; its own MCP server answers both, and its tools that answer an object say its shape.

  @BS-747 @FS-763
  Scenario: A call to an endpoint Tool is a modern request
    Given a modern test tool server lists "probe", and the owner applied the Tool "probe" on it, declaring neither a description nor parameters
    And "n1" is an agent node on the test model granted "probe"
    When the test model calls "probe" once on "n1"
    Then the server received a "tools/list" and a "tools/call", each with the protocol version "2026-07-28", client capabilities and the client name "drome" in its "_meta"
    And each carried the headers "MCP-Protocol-Version: 2026-07-28" and "Mcp-Method", the call also "Mcp-Name: probe"
    And the server received no "initialize" and no "Mcp-Session-Id"
    And the result of the call reached "n1"

  @BS-748 @FS-764
  Scenario: drome falls back to a legacy server, once
    Given a legacy test tool server serves "probe", declared with a description and parameters
    And "n1" is an agent node on the test model granted "probe"
    When the test model calls "probe" twice on "n1"
    Then the server received one modern request, which it answered 400, then one "initialize" at "2025-06-18" and two legacy "tools/call"
    And both results reached "n1"

  @BS-749 @FS-765
  Scenario: A server that takes neither revision fails the attempt
    Given a test tool server answers every modern request with the error -32022, supporting only "2027-01-01"
    And "n1" is an agent node on the test model granted its Tool "probe", declared with a description and parameters
    When the test model calls "probe" once on "n1"
    Then the attempt of "n1" failed with class "policy" and the reason "tool-revision-unsupported", naming "2027-01-01"
    And the server received no "initialize"

  @BS-750 @FS-766 @FS-767
  Scenario: drome's MCP server answers a modern client with no handshake
    When a modern client sends "server/discover", "tools/list" and a "tools/call" of "build" to "drome mcp"
    Then the discovery lists the versions "2026-07-28" and "2025-06-18", the capabilities "tools" and "resources", the extension "io.modelcontextprotocol/tasks", the server's name and version in its "_meta", and its instructions
    And the list and the call are answered with the result type "complete"
    And the list names the tools, and "build" answers the object, that a legacy client is given

  @BS-751 @FS-768
  Scenario: drome's MCP server still answers a legacy client
    Given the conversation "c1" holds nothing after message 0
    When a legacy client initializes and calls "messages" on "c1" after 0 with a wait of 2 seconds
    Then the handshake answers the version "2025-06-18"
    And the call is answered after 2 seconds with no messages, and no result holds a result type

  @BS-752 @FS-769
  Scenario: A modern request in an unknown version is refused, naming those drome speaks
    When a client sends "tools/list" to "drome mcp" with the protocol version "2027-01-01"
    Then it is answered with the error -32022, supporting "2026-07-28" and "2025-06-18" and naming "2027-01-01" as requested

  @BS-753 @FS-770
  Scenario Outline: A tool of drome's that answers an object says its shape
    Given the job "j1" has succeeded
    When a modern client lists the tools of "drome mcp" and calls "<tool>" <on>
    Then "<tool>" is listed with an output schema of an object
    And the result's structured content is valid against it and equals the JSON of its text

    Examples:
      | tool  | on            |
      | build | with nothing  |
      | hosts | with nothing  |
      | view  | on "j1"       |

  @BS-948 @FS-955
  Scenario Outline: Mcp-Name is what the request's body names
    Given <server>, which checks "Mcp-Name"
    When <what> is done
    Then that server received <received>, and refused no request
    And <outcome>

    Examples:
      | server                          | what                                                                                    | received                                                        | outcome                                                                                  |
      | the server "kit"                | a node's call of "kit.read"                                                             | one "tools/call" of "read"                                      | the result of the call reached the node                                                  |
      | the server "kit"                | a node's call of "kit.slow", to its task's end                                          | one "tools/call" of "slow" and at least one "tasks/get"         | the task's result reached the node as the call's result                                  |
      | the server "kit"                | a node's call of "kit.slow", its job cancelled while the task works                     | one "tools/call" of "slow" and one "tasks/cancel"               | the task is "cancelled"                                                                  |
      | the server "kit"                | the owner's direct call of "kit.read"                                                   | one "tools/call" of "read"                                      | the direct call is answered its result, not an error                                     |
      | the server "kit"                | the owner's direct call of "kit.slow", to its task's end                                | one "tools/call" of "slow" and at least one "tasks/get"         | the direct call is answered its result, not an error                                     |
      | the server "kit"                | the owner's direct call of "kit.slow", cancelled while the task works                   | one "tools/call" of "slow" and one "tasks/cancel"               | the direct call and the task are both "cancelled"                                        |
      | the server "judge-tool"         | a Check's judging call of "judge-tool.verdict", which answers "pass"                    | one "tools/call" of "verdict"                                   | the Check's result is "pass"                                                             |
      | the conforming test tool server | the owner's installation of its endpoint                                                | a "resources/read" of the template and of the skill's file      | the Tool reads at version 1, and its skill is served                                     |
      | the conforming test tool server | a "drome tool check" of its endpoint, with the call "slow" and the artifact argument "doc" | a "tools/call", a "tasks/cancel" and a "resources/read"      | the check writes no "fail", writes "pass" for T-15 and T-16, and exits 0                 |

  @BS-949 @FS-956
  Scenario Outline: A value a header cannot hold as it is, is sent in base64
    Given <server>, which checks "Mcp-Name", and <value>
    When <what> is done
    Then each "<method>" naming that value carried the header "Mcp-Name" with exactly "<header>"
    And that server refused no request, and <outcome>

    Examples:
      | server                          | value                                                  | what                                                     | method         | header                                              | outcome                                              |
      | the server "kit"                | its task's id is "task 1"                              | the owner's direct call of "kit.slow", to its task's end | tasks/get      | task 1                                              | the direct call is answered its result, not an error |
      | the server "kit"                | its task's id is "tâche-1"                             | the owner's direct call of "kit.slow", to its task's end | tasks/get      | =?base64?dMOiY2hlLTE=?=                             | the direct call is answered its result, not an error |
      | the server "kit"                | its task's id is " task-1"                             | the owner's direct call of "kit.slow", to its task's end | tasks/get      | =?base64?IHRhc2stMQ==?=                             | the direct call is answered its result, not an error |
      | the server "kit"                | its task's id is "=?base64?YQ==?="                     | the owner's direct call of "kit.slow", to its task's end | tasks/get      | =?base64?PT9iYXNlNjQ/WVE9PT89?=                     | the direct call is answered its result, not an error |
      | the conforming test tool server | its skill holds the file "skill://probe-kit/résumé.md" | a "drome tool check" of its endpoint                     | resources/read | =?base64?c2tpbGw6Ly9wcm9iZS1raXQvcsOpc3Vtw6kubWQ=?= | the check writes "T-16 pass" and exits 0             |

  @BS-965 @FS-967
  Scenario Outline: A result a client may keep says for how long, and for whom
    When a modern client sends "<request>" to "drome mcp"
    Then the result holds "ttlMs" 0 and "cacheScope" "private"

    Examples:
      | request                                               |
      | server/discover                                       |
      | tools/list                                            |
      | resources/list                                        |
      | resources/read of skill://drome-add-model/SKILL.md    |

  @BS-966 @FS-968
  Scenario Outline: Every form of a tool's answer fits its shape
    Given the job "j1" has succeeded, and the schedule "s1" is registered
    When a modern client lists the tools of "drome mcp" and calls "<tool>" <on>
    Then the result's structured content is valid against the output schema "<tool>" is listed with

    Examples:
      | tool   | on                                                  |
      | view   | on "j1" with no part named                          |
      | view   | on "j1" showing its "state"                         |
      | view   | on "j1" showing its "status"                        |
      | view   | on "j1" showing its "result"                        |
      | view   | on "j1" showing its "report"                        |
      | view   | on "j1" showing its "log"                           |
      | view   | on the schedule "s1"                                |
      | skills | with nothing                                        |
      | skills | with the URI "skill://drome-create-job/planning.md" |
