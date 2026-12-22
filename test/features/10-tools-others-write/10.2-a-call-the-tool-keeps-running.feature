@area-10.2
Feature: A call the tool keeps running
  A tool answers a call with a task; drome asks about it until it has ended, also after drome's
  own restart, bounds the run by the Tool's limit, and cancels it when the attempt ends.

  Background:
    Given "n1" is an agent node on the test model granted the Tool "slow" of the modern test tool server

  @BS-754 @FS-771
  Scenario: A call answered with a task is asked about until it ends
    Given a task of the test tool has a poll interval of 200 ms and completes at its third "tasks/get"
    When the test model calls "slow" once on "n1"
    Then the server received one "tools/call" declaring the tasks extension and three "tasks/get", each 200 ms or more after the answer before it
    And each "tasks/get" carried the header "Mcp-Name" holding the task's id
    And the result of the task reached "n1" as the call's result
    And the job's log holds one intent and one settlement for the call

  @BS-755 @FS-772
  Scenario: drome goes on asking after it restarts
    Given a task of the test tool stays "working" until the step ends it
    When the test model calls "slow" once on "n1", drome is stopped and started, and then the task completes
    Then the server received one "tools/call" in all
    And it received a "tasks/get" for the same task after the restart
    And the call settled with the task's result

  @BS-756 @FS-773
  Scenario Outline: The Tool's timeout bounds a request, and its run-time limit the run
    Given the Tool "slow" declares <limits>
    And a task of the test tool works for 6 seconds and then completes
    When the test model calls "slow" once on "n1"
    Then <outcome>

    Examples:
      | limits                                 | outcome                                                                                 |
      | a timeout of 2 seconds                 | the call settles with the task's result                                                 |
      | a timeout of 2 seconds and a run-time limit of 3 seconds | the server received one "tasks/cancel" and the attempt of "n1" failed with class "budget" |

  @BS-757 @FS-774
  Scenario: A task is cancelled when its attempt ends
    Given a task of the test tool stays "working" until the step ends it
    When the test model calls "slow" once on "n1", and the job is cancelled
    Then the server received one "tasks/cancel" naming the task
    And it received no "tasks/get" after it

  @BS-758 @FS-775 @FS-776
  Scenario Outline: A task that failed, was lost or was cancelled by its server fails the attempt as transient
    Given a task of the test tool <ends>
    When the test model calls "slow" once on "n1"
    Then the attempt of "n1" failed with class "transient" and the reason "<reason>", holding <detail>

    Examples:
      | ends                                             | reason         | detail          |
      | ends "failed" with the error -32603              | task-failed    | "-32603"        |
      | answers its second "tasks/get" with the error -32602 | task-lost  | the task's id   |
      | ends "cancelled" with no cancel from drome       | task-cancelled | the task's id   |

  @BS-759 @FS-777
  Scenario: A task's status messages are kept with its call
    Given a task of the test tool answers the status messages "step 1", "step 1" and "step 2", and then completes
    When the test model calls "slow" once on "n1"
    Then the job's log holds, for that call, "step 1" once and then "step 2" once, each with a time

  @BS-760 @FS-778
  Scenario: A task that asks for input is cancelled
    Given a task of the test tool answers its second "tasks/get" with the status "input_required" and an elicitation
    When the test model calls "slow" once on "n1"
    Then no "tools/call" drome sent declared an elicitation, sampling or roots capability
    And the server received one "tasks/cancel" and no "tasks/update"
    And the attempt of "n1" failed with class "policy" and the reason "tool-asked-input", naming "slow"
