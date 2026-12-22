@area-11.4
Feature: A server drome keeps
  A started Tool may declare that drome keeps its server: started when the version is applied,
  sent every call, started again when it ends and when drome starts, and stopped when the Tool
  is deleted.

  @BS-895 @FS-906
  Scenario Outline: A started Tool may declare that drome keeps its server
    When the owner applies <tool>
    Then the Tool is <outcome>

    Examples:
      | tool                                                            | outcome                            |
      | a started Tool whose server declares "keep"                     | applied                            |
      | a started Tool whose server declares "keep" and a state key     | refused as not matching the schema |
      | an endpoint Tool with a server that declares "keep"             | refused as not matching the schema |

  @BS-896 @FS-906
  Scenario: install keeps a tool in an image, with its state
    When the owner installs the conforming test tool server by its image and its command, with "keep" and 16 MiB of state
    Then reading the Tool "probe-kit" gives a server that declares "keep" and 16 MiB of state

  @BS-897 @FS-907
  Scenario: A kept server is started at the apply and serves every call
    Given the owner applied a kept Tool
    When two nodes of two jobs each call it once
    Then its server was started once, before either call, and received both calls on its one standard input
    And each result reached its node
    And one unit of the Tool runs after both jobs have finished

  @BS-898 @FS-908
  Scenario Outline: A kept Tool whose server does not start is refused
    When the owner applies a kept Tool <whose>
    Then the Tool is refused "server-not-started", naming its image
    And no version of the Tool is recorded, and no unit of it runs

    Examples:
      | whose                                                              |
      | whose image does not exist                                         |
      | whose server never answers, with a timeout of 2 seconds            |

  @BS-899 @FS-909
  Scenario: A kept server that ends is started again
    Given the owner applied a kept Tool whose server exits with status 3 at its first call and answers every later one
    When a node calls it, and a node of a second job calls it 15 seconds later
    Then the first attempt failed with class "transient" and the reason "tool-server-ended", holding "3"
    And its server was started twice
    And the second call was answered

  @BS-900 @FS-910
  Scenario: A kept server that keeps ending is left stopped
    Given the owner applied a kept Tool whose server exits 2 seconds after every start, and it has ended 5 times
    When a node calls it
    Then the attempt failed with class "transient" and the reason "tool-server-down", naming the Tool
    And its server was started 5 times and no more

  @BS-901 @FS-910
  Scenario: Applying a kept Tool again starts its server
    Given a kept Tool whose server was left stopped after ending 5 times
    When the owner applies a second version whose server stays up, and a node of a new job calls it
    Then the call was answered

  @BS-902 @FS-911
  Scenario Outline: Reading a kept Tool says how its server is
    Given the owner applied a kept Tool <whose>
    When the owner reads the Tool
    Then it reads as kept with the state "<state>" and <starts> starts

    Examples:
      | whose                                                                      | state   | starts |
      | whose server stays up                                                      | running | 1      |
      | whose server exited once at its first call and was called again            | running | 2      |
      | whose server exits 2 seconds after every start, and it has ended 5 times   | down    | 5      |

  @BS-903 @FS-912
  Scenario: A kept server is stopped with drome and started with it
    Given the owner applied a kept Tool
    When drome is stopped and started, and a node then calls the Tool
    Then no unit of the Tool ran while drome was stopped
    And its server was started twice in all
    And the call was answered

  @BS-904 @FS-913
  Scenario Outline: A kept server holds its resources for as long as it is kept
    Given a host with one GPU, and a kept Tool declaring one GPU, applied
    And <then>
    When a job runs whose program node declares one GPU with a wait of 5 seconds
    Then <outcome>

    Examples:
      | then                         | outcome                                                    |
      | the Tool is still kept       | the node blocked after its wait, with a question naming the GPU |
      | the owner deleted the Tool   | the node ran with the GPU                                  |

  @BS-905 @FS-914
  Scenario: A node sizes no call of a kept Tool
    Given the kept Tool "kt" declares 1024 MiB of memory
    When a job is declared whose node "n1", granted "kt", gives it tool resources of 256 MiB of memory
    Then the job is rejected, naming "n1" and "kt"

  @BS-906 @FS-915
  Scenario: A kept server runs for each version in use
    Given version 1 of a kept Tool is named by a job held running, and the owner applied version 2
    When the held job and a new job each call the Tool, and the held job then finishes
    Then two units of the Tool ran while the job was held
    And the held job's call reached the server of version 1, and the new job's that of version 2
    And one unit of the Tool, that of version 2, runs once the job has finished

  @BS-907 @FS-916
  Scenario: A kept Tool's state is one directory, kept until the Tool is deleted
    Given a kept Tool with 16 MiB of state whose server appends a line to "/state/log" at each start and answers the file
    When it is called, drome is stopped and started, it is called, a second version is applied, it is called, and the Tool is deleted
    Then the answers hold one line, two lines and three lines
    And no state of the Tool is on drome's host after the delete

  @BS-908 @FS-917
  Scenario: Deleting a kept Tool stops its server
    Given the owner applied a kept Tool that no job names
    When the owner deletes the Tool
    Then the delete is answered, and no unit of the Tool runs

  @BS-909 @FS-918
  Scenario: An installed kept Tool is compared at each start of its server
    Given the owner installed a test tool by its image with "keep", and the image was then replaced under the same name by one listing another description for "read"
    When drome is stopped and started, and a node calls "read" of it
    Then its server received one "tools/list" at its second start and no "tools/call"
    And the attempt failed with class "policy" and the reason "tool-changed", naming "read"
    And reading the Tool gives it as changed, naming "read"
