@area-10.8
Feature: academia's tools
  The academia drome pins is an MCP server, academia serve, which drome starts or its owner runs
  at an endpoint; a node trains by calling it with drome-call.

  @BS-785 @FS-803
  Scenario Outline: The academia drome pins keeps the tool specification
    When "drome tool check" is run on "academia serve" <where>
    Then it writes no "fail" and exits 0

    Examples:
      | where                                                                                              |
      | started from the image the pin names                                                               |
      | at an endpoint on the test host, with the call "validate", the kind "chat" and the artifact argument "file" |

  @BS-788 @FS-806
  Scenario: A node trains by calling the tool
    Given the Model "tiny" holds weights, and the Dataset "pairs" holds two training examples
    And "t1" is a training node of the academia Tool "train", its inputs "tiny" and "pairs", its arguments the device "cpu"
    When the job runs
    Then "t1" emits a weights artifact whose "academia.json" gives "made" as "train", the digest of "tiny"'s weights as its base and the digest of both examples

  @BS-791 @FS-809
  Scenario: A run resumes from the state its call's content left
    Given the academia Tool "train" declares 512 MiB of state keyed by the arguments "model" and "examples"
    And "t1" is a training node of it on the tiny model, its arguments 40 steps, a checkpoint every 10 steps and the device "cpu", whose first attempt's training exits after step 20
    When the job runs, and then a second job with the same inputs, and the same arguments but the stop, runs
    Then the second attempt's "academia.json" says it resumed at step 20 and trained 20 steps
    And the second job's "academia.json" says it trained from step 0, in one attempt

  @BS-792 @FS-810
  Scenario: A tool's failure is a result that carries its class
    Given the academia Tool "train" declares no GPU
    And "t1" is a training node of it on the tiny model, its arguments naming no device
    When the job runs
    Then the tool's result is an error whose "_meta" holds the class "capability"
    And the attempt of "t1" failed with class "capability", source "task", its reason saying that no GPU was given

  @BS-793 @FS-811
  Scenario: A complaint about an input is carried by the result, and made by drome-call
    Given the Dataset "pairs" holds one training example and one item that is not one
    And "t1" is a training node of the academia Tool "train", its inputs "tiny" and "pairs", its arguments the device "cpu"
    When the job runs
    Then the tool's result is an error whose "_meta" holds a complaint naming that item's digest
    And no training step ran
    And a person is asked about that item of "pairs"
