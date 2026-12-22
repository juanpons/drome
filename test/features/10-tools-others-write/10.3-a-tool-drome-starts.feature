@area-10.3
Feature: A Tool drome starts
  A Tool names an image and a command; drome starts it in a fenced unit of its own for each call,
  with the resources the Tool declares, speaks MCP over its standard input and output, and
  removes it when the call has ended.

  @BS-761 @FS-779
  Scenario: A started Tool's server runs in a unit of its own for one call
    Given the started test tool "probe" tries, at each call, to open a TCP connection and "/run/drome/drome.sock"
    And "n1" is an agent node on the test model granted "probe"
    When the test model calls "probe" twice on "n1"
    Then two units of "probe" ran, each receiving one modern "tools/call" on its standard input and answering on its standard output
    And both attempts to reach out failed in each unit
    And both results reached "n1"
    And no unit of "probe" remains once the job has ended

  @BS-762 @FS-780
  Scenario Outline: A started Tool's unit gets the resources its Tool declares
    Given the host has one GPU, proven for the image of the started test tool
    And the started test tool "probe" declares 1 processor, 256 MiB of memory and 1 GPU, <wait>
    And the policy of the job declares <policy wait>
    When <call>
    Then <outcome>

    Examples:
      | wait                          | policy wait        | call                                                    | outcome                                                                                           |
      | and a wait of 60 seconds      | no resource wait   | the nodes "n1" and "n2" each call "probe" at once        | each unit's "resources.json" holds those values and one GPU, and the second unit started after the first ended |
      | and no wait                   | no resource wait   | a job granting "probe" to "n1" is applied                | the job is rejected, naming "probe"                                                                |

  @BS-763 @FS-781
  Scenario Outline: A started Tool's definition is read by starting it once
    When the owner applies the started Tool "probe" <how>, declaring neither a description nor parameters
    Then <outcome>

    Examples:
      | how                                             | outcome                                                                                   |
      | whose server lists "probe" with a description   | it is applied with the server's description and schema, which no manifest gave             |
      | on an image that does not exist                 | it is refused "definition-not-read", naming the image                                     |
      | whose server lists only "other"                 | it is refused "definition-not-read", naming "probe"                                       |

  @BS-764 @FS-782
  Scenario Outline: A started Tool's unit is stopped at its limits
    Given the started test tool "probe" declares <limit>, and its server <does>
    And "n1" is an agent node on the test model granted "probe"
    When the test model calls "probe" once on "n1"
    Then the attempt of "n1" failed with class "budget", naming <named>
    And no unit of "probe" remains

    Examples:
      | limit                          | does                     | named               |
      | a run-time limit of 2 seconds  | sleeps 30 seconds        | the run-time limit  |
      | 64 MiB of memory               | allocates 256 MiB        | the memory limit    |

  @BS-765 @FS-783
  Scenario: A server that ends before it answers fails the attempt as transient
    Given the server of the started test tool "probe" writes "no weights" to its standard error and exits 3 at a call
    And "n1" is an agent node on the test model granted "probe"
    When the test model calls "probe" once on "n1"
    Then the attempt of "n1" failed with class "transient" and the reason "tool-server-ended", holding "3" and "no weights"

  @BS-766 @FS-784
  Scenario: A started Tool keeps state only between calls of the same content
    Given the started test tool "probe" declares 16 MiB of state, and its server appends a line to "/state/log" and answers the file's lines, as an error at the first run of a content and as a result at the second
    And "n1" is a program node granted "probe"
    When "n1" calls "probe" with the argument x 1, again with x 1, then with x 2, then with x 1, and a node of a second job calls it with x 1 after a second version of "probe" declaring other resources is applied
    Then the five answers hold one line, two lines, one line, one line and two lines

  @BS-767 @FS-785
  Scenario Outline: A Tool names one place its server is
    When the owner applies a Tool <declaring>
    Then it is refused as not matching the schema

    Examples:
      | declaring                                              |
      | of class "reads" with an endpoint and a server         |
      | of class "sandbox" with a server                       |
      | of class "reads" with an endpoint and resources        |
      | of class "reads" with a server whose resources give a run-time limit |

  @BS-818 @FS-836
  Scenario: A node may size its own calls of a started Tool
    Given the started test tool "probe" declares 2 processors, 1,024 MiB of memory and 16 MiB of state, and its server answers an error at the first run of a content
    And "n1" is a program node granted "probe" that gives it tool resources of 256 MiB of memory, and "n2" a program node granted "probe" that gives it none
    When "n1" calls "probe" with the argument x 1 twice, and "n2" calls it with the argument x 2
    Then the unit of each call of "n1" had 2 processors and 256 MiB of memory, and that of "n2" 2 processors and 1,024 MiB
    And the second call of "n1" found the state its first left

  @BS-819 @FS-837
  Scenario Outline: A node asks a started Tool for no more than the Tool allows
    Given the started Tool "t" declares 1,024 MiB of memory and 1 GPU, and "e" is an endpoint Tool
    When a job is applied whose node "n1", granted <granted>, gives <tool resources>
    Then the job is rejected, naming "n1" and <named>

    Examples:
      | granted        | tool resources                     | named                    |
      | "t"            | "t" 2,048 MiB of memory            | "t" and "memoryMiB"      |
      | "t"            | "t" 1 processor                    | "t" and "cpus"           |
      | "t" and "e"    | "e" 64 MiB of memory               | "e"                      |
      | "e"            | "t" 512 MiB of memory              | "t"                      |

  @BS-820 @FS-838
  Scenario Outline: State no call has opened for 30 days is removed
    Given the started test tool "probe" declares 16 MiB of state, and its server appends a line to "/state/log" and answers the file's lines as an error
    And "n1" is a program node granted "probe"
    When "n1" calls "probe" with the argument x 1, the test clock moves <days> days, and a node of a second job calls it with the argument x 1
    Then the second answer holds <lines>

    Examples:
      | days | lines     |
      | 29   | two lines |
      | 31   | one line  |

  @BS-821 @FS-772
  Scenario: A started Tool's call in flight when drome stops fails as transient, and its state is kept
    Given the started test tool "probe" declares 16 MiB of state, and its server writes "/state/log" and then keeps its task "working"
    And "n1" is a program node granted "probe"
    When "n1" calls "probe", and drome is stopped and started
    Then the attempt of "n1" failed with class "transient" and the reason "tool-server-ended"
    And no unit of "probe" remains
    And the call of the next attempt of "n1" finds "/state/log"

  @BS-822 @FS-779
  Scenario: A started server that does not take the modern revision fails the attempt
    Given the server of the started test tool "probe" answers every request with the error -32601
    And "n1" is an agent node on the test model granted "probe", declared with a description and parameters
    When the test model calls "probe" once on "n1"
    Then the attempt of "n1" failed with class "policy" and the reason "tool-revision-unsupported", naming "probe"
    And the server received no "initialize"

  @BS-823 @FS-784
  Scenario: A started Tool that names its state's key keeps state between calls equal in those arguments
    Given the started test tool "probe" declares 16 MiB of state keyed by the argument "x", and its server appends a line to "/state/log" and answers the file's lines as an error
    And "n1" is a program node granted "probe"
    When "n1" calls "probe" with the arguments x 1 and y 1, then x 1 and y 2, then x 2 and y 2
    Then the three answers hold one line, two lines and one line

  @BS-826 @FS-839
  Scenario Outline: A call's settlement says what it left in /state
    Given the started test tool "probe" <declares>, and its server <does>
    And "n1" is a program node granted "probe"
    When "n1" calls "probe" with the argument x 1 <times>
    Then <outcome>

    Examples:
      | declares                 | does                                                                                                | times | outcome                                          |
      | declares 16 MiB of state | appends 1,000 bytes to "/state/log", answering an error at its first run and a result at its second | twice | the two settlements give "stateBytes" 1000 and 0 |
      | declares 16 MiB of state | writes nothing and answers an error                                                                 | once  | the settlement gives "stateBytes" 0              |
      | declares no state        | answers a result                                                                                    | once  | the settlement has no "stateBytes"               |
