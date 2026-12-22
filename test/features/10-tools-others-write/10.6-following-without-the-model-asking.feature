@area-10.6
Feature: Following without the model asking
  To a client that declares MCP's tasks, drome's MCP server answers a read that waits with a task
  that ends when there is something to tell; a client that declares none is answered as before.

  @BS-777 @FS-795
  Scenario: A read of a conversation waits as a task
    When a modern client that declares tasks calls "messages" on "c1" after 0 with a wait of 5 seconds, and "hello" is posted to "c1" 8 seconds later
    Then the call was answered at once with a task whose lifetime is null and whose poll interval is 2,000 ms
    And "tasks/get" answered "working" until the post, and then "completed" with the message "hello"

  @BS-778 @FS-796
  Scenario: A job is followed as a task
    Given the job "j1" runs "n1" and then "n2"
    When a modern client that declares tasks calls "view" on "j1" showing its status with wait, while "n1" runs, and again once "j1" has succeeded
    Then the first call was answered with a task that completed when the state of "n1" changed, its result the view at that moment
    And the second call was answered at once with the view, and with no task

  @BS-779 @FS-797
  Scenario: A waiting task ends when cancelled, and an unknown one is refused
    Given a modern client that declares tasks called "messages" on "c1" after 0 with a wait of 5 seconds
    When the client sends "tasks/cancel" for the task, then "tasks/get" for it and for the task "nope"
    Then the cancel is acknowledged and the task's status is "cancelled"
    And the "tasks/get" for "nope" is answered with the error -32602

  @BS-780 @FS-798
  Scenario Outline: A client that declares no tasks is answered as before
    Given the job "j1" is running
    When <client> calls "messages" on "c1" after 0 with a wait of 2 seconds, and "view" on "j1" showing its status with wait
    Then "messages" is answered after 2 seconds with no messages, and "view" not before the next change of a node's state or 30 seconds
    And no result's type is "task"

    Examples:
      | client                                   |
      | a legacy client                          |
      | a modern client that declares no tasks   |

  @BS-968 @FS-970
  Scenario Outline: A job is followed by a client that declares no tasks
    Given the job "j1" runs "n1" and then "n2", and "n1" is held
    When <client> calls "view" on "j1" showing its status with wait, "n1" being released 5 seconds later; calls it again while "n2" is held for 40 seconds; and calls it again once "j1" has succeeded
    Then the first call was answered when the state of "n1" changed and not before, with the view at that moment
    And the second call was answered after 30 seconds or more, with an outcome of null
    And the third call was answered at once
    And no result's type is "task"

    Examples:
      | client                                   |
      | a legacy client                          |
      | a modern client that declares no tasks   |
