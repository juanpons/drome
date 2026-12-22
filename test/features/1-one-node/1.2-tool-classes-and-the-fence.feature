@area-1.2
Feature: Tool classes and the fence
  A tool's class is drome's; a tool a node may not use is impossible, not forbidden; and an
  attempt's only ways out of its execution unit are drome's model gateway and tool proxy.

  Background:
    Given a job "j1" with one node "n1"
    And the tools "probe-reads" of class "reads", "probe-sandbox" of class "sandbox" and "probe-acts" of class "acts" are registered
    And the test model "tm" is registered

  @BS-12 @FS-25
  Scenario: A server's annotations do not set a tool's class
    Given the tool "probe-annotated" of class "acts" is registered, served by an MCP server that annotates it read-only and non-destructive
    And "n1" is an effect node with the tool "probe-annotated" and the model "tm"
    When "n1" makes call "c1" to "probe-annotated" with arguments {"q": 1}
    Then the intent record of "c1" gives the class "acts"

  @BS-13 @FS-26
  Scenario: A tool with no class is treated as acting
    Given the tool "probe-unclassed" with no class is registered
    And "n1" is an effect node with the tool "probe-unclassed" and the model "tm"
    When "n1" makes call "c1" to "probe-unclassed" with arguments {"q": 1}
    Then the intent record of "c1" gives the class "acts"

  @BS-14 @FS-27
  Scenario Outline: A node's kind follows from its tools
    Given "n1" is declared <declared> with the tool "<tool>" and the model "tm"
    When "j1" is admitted
    Then the recorded kind of "n1" is "<recorded>"

    Examples:
      | declared   | tool        | recorded   |
      | derivation | probe-acts  | effect     |
      | effect     | probe-reads | effect     |
      | derivation | probe-reads | derivation |

  @BS-15 @FS-28 @FS-29 @FS-30 @FS-31
  Scenario: A tool not granted is neither shown nor run
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And "tm" responds first with call "c1" to "probe-acts" with arguments {"q": 1}
    When "n1" runs
    Then no request "tm" received carries the definition of "probe-acts"
    And "probe-acts" has received 0 invocations for "c1"
    And the job log holds 1 closing record for "c1" with outcome "refused"
    And the next request "tm" received after "c1" holds an error result for "c1"

  @BS-16 @FS-27 @FS-32 @FS-33
  Scenario: A proposed act is recorded, not run
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And "n1" declares "probe-acts" under proposes
    And "tm" responds first with call "c1" to "probe-acts" with arguments {"q": 1}
    When "n1" runs
    Then "probe-acts" has received 0 invocations for "c1"
    And the job log holds 1 proposed-action record for "probe-acts" with the digest of {"q": 1}
    And the recorded kind of "n1" is "derivation"

  @BS-17 @FS-34 @FS-35
  Scenario: An act waits for its approval as a question
    Given "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And "n1" declares the approval mode "each"
    And "ta" does not answer
    And the current attempt of "n1" is "a1"
    And "tm" responds first with call "c1" to "probe-acts" with arguments {"q": 1}
    When "n1" runs
    Then "probe-acts" has received 0 invocations for "c1"
    And the state of "n1" is "blocked"
    And "n1" has exactly 1 open question, naming "c1"
    And the recorded outcome of attempt "a1" is "blocked"

  @BS-18 @FS-34
  Scenario: An allowed act is made once
    Given "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And "n1" declares the approval mode "each"
    And "n1" is blocked on the approval of call "c1" to "probe-acts"
    When "ta" allows "c1"
    Then "probe-acts" has received 1 invocation for "c1"

  @BS-19 @FS-36 @FS-37 @FS-38 @FS-92
  Scenario Outline: Anything but an explicit allow denies the act and ends the attempt
    Given "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And "n1" declares the approval mode "each"
    And the current attempt of "n1" is "a1"
    And "ta" answers <answer>
    When "n1" reaches call "c1" to "probe-acts"
    Then "probe-acts" has received 0 invocations for "c1"
    And the job log holds 1 closing record for "c1" with outcome "denied"
    And the recorded outcome of attempt "a1" is "failed"
    And attempt "a1" made no call after "c1"
    And the failure class of attempt "a1" is "policy" from source "structural"

    Examples:
      | answer             |
      | "deny"             |
      | with an error      |
      | with a malformed answer |
      | nothing, its policy declaring an empty list of approvers |

  @BS-20 @FS-39
  Scenario: Pre-approval covers the listed tool, at the listed target, up to its count
    Given the tool "probe-acts-2" of class "acts" is registered
    And "probe-acts" names "device" as its target argument
    And "n1" is an effect node with the tools "probe-acts" and "probe-acts-2" and the model "tm"
    And "n1" declares the approval mode "preApproved" for "probe-acts" at target "rig-01" with a count of 2
    And "ta" allows every approval it is asked for
    And "tm" responds with calls "c1", "c2" and "c3" to "probe-acts" at "rig-01", then call "c4" to "probe-acts" at "rig-02", then call "c5" to "probe-acts-2"
    When "n1" runs
    Then no approval question was raised for "c1" or "c2"
    And 1 approval question was raised for each of "c3", "c4" and "c5"

  @BS-21 @FS-40
  Scenario: Pre-approving a target needs a tool that has one
    Given "probe-acts" names no target argument
    And "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And "n1" declares the approval mode "preApproved" for "probe-acts" at target "rig-01" with a count of 2
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-933 @FS-942
  Scenario Outline: A reserved act is held under a node that declares no approval
    Given the tool "probe-acts" <declared>
    And the policy of "j1" reserves the risk class "reboot" for a person
    And "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And "n1" declares no approval
    And "ta" does not answer
    And "tm" responds first with call "c1" to "probe-acts" with arguments {"q": 1}
    When "n1" runs
    Then "probe-acts" has received <invocations> for "c1"
    And "n1" has <questions>

    Examples:
      | declared                                                                    | invocations   | questions                                      |
      | of class "acts" and risk class "delete" is registered                       | 0 invocations | exactly 1 open question, addressed to a person |
      | of class "acts" and risk class "spend" is registered                        | 0 invocations | exactly 1 open question, addressed to a person |
      | of class "acts" and risk class "send-outside" is registered                 | 0 invocations | exactly 1 open question, addressed to a person |
      | of class "acts" and risk class "reboot" is registered                       | 0 invocations | exactly 1 open question, addressed to a person |
      | of class "acts" and risk class "probe" is registered                        | 1 invocation  | no open question                               |

  @BS-934 @FS-943 @FS-942
  Scenario: A pre-approval by count alone covers the listed tool up to its count
    Given the tool "probe-send" of class "acts" and risk class "send-outside" is registered
    And "probe-send" names no target argument
    And "n1" is an effect node with the tool "probe-send" and the model "tm"
    And "n1" declares the approval mode "preApproved" for "probe-send" with a count of 2 and no targets
    And "ta" allows every approval it is asked for
    And "tm" responds with calls "c1", "c2" and "c3" to "probe-send"
    When "n1" runs
    Then no approval question was raised for "c1" or "c2"
    And 1 approval question was raised for "c3"

  @BS-935 @FS-944
  Scenario: A tool with a target is not pre-approved by count alone
    Given "probe-acts" names "device" as its target argument
    And "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And "n1" declares the approval mode "preApproved" for "probe-acts" with a count of 2 and no targets
    When "j1" is submitted
    Then "j1" is rejected, naming "probe-acts"
    And no attempt of "j1" exists

  @BS-22 @FS-41
  Scenario Outline: An acting tool is registered only with its compensation declared
    When the tool "probe-acts-3" of class "acts" is registered <compensation>
    Then the registration is <result>

    Examples:
      | compensation                                   | result   |
      | with the compensating tool "probe-restore"     | accepted |
      | with compensation "none" and a reason          | accepted |
      | with no compensation declared                  | refused  |

  @BS-23 @FS-42
  Scenario Outline: The compensation is recorded with the act
    Given the tool "probe-acts-3" of class "acts" is registered <compensation>
    And "n1" is an effect node with the tool "probe-acts-3" and the model "tm"
    When "n1" makes call "c1" to "probe-acts-3" with arguments {"q": 1}
    Then the intent record of "c1" names the compensation <recorded>

    Examples:
      | compensation                               | recorded                          |
      | with the compensating tool "probe-restore" | "probe-restore" with its version  |
      | with compensation "none" and a reason      | "none"                            |

  @BS-24 @FS-43 @FS-44
  Scenario: An agent's concern stops the act and asks
    Given "probe-acts" names "device" as its target argument
    And "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And "n1" declares the approval mode "preApproved" for "probe-acts" at target "rig-01" with a count of 2
    And the current attempt of "n1" is "a1"
    And "tm" responds with call "c1" to "probe-acts" at "rig-01" and then a call to drome's "concern" tool on "c1" with reason "this deletes every record"
    When "n1" runs
    Then "probe-acts" has received 0 invocations for "c1"
    And the state of "n1" is "blocked"
    And "n1" has exactly 1 open question, carrying the reason "this deletes every record"
    And the recorded outcome of attempt "a1" is "blocked"

  @BS-25 @FS-45
  Scenario: Attempts share no files
    Given "j1" also has the node "n2"
    And "n1" and "n2" are program nodes
    And attempt "a1" of "n1" has written a file at a random path with random content, and ended
    When attempt "a2" of "n1" and attempt "b1" of "n2" each try to read that path
    Then neither "a2" nor "b1" found the file

  @BS-26 @FS-46
  Scenario Outline: An execution unit ends with its attempt
    Given "n1" is a program node
    And the current attempt of "n1" is "a1"
    When attempt "a1" ends by <ending>
    Then drome's runtime reports the execution unit of "a1" stopped and removed

    Examples:
      | ending                  |
      | succeeding              |
      | failing                 |
      | having its unit killed  |

  @BS-27 @FS-47
  Scenario: A program node runs the image it declares
    Given "j1" also has the node "n2"
    And "n1" and "n2" are program nodes declaring different images, each holding its own marker file
    When "n1" and "n2" each run to completion
    Then each attempt reported the marker of its own node's image

  @BS-28 @FS-48
  Scenario: An agent's unit holds only the loop
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    When the execution unit of the attempt of "n1" is listed from inside
    Then the only executable file in it is drome's agent loop

  @BS-29 @FS-49 @FS-50
  Scenario: Sandbox tools run in a fenced sandbox unit of the attempt's own
    Given the tool "probe-run" of class "sandbox" runs scripts in the image "sandbox:1"
    And "n1" is a derivation node with the tool "probe-run" and the model "tm"
    And "tm" responds with calls to "probe-run" that report their unit, try to reach a public address, and read a file another attempt's sandbox wrote
    When "n1" runs to completion
    Then every call to "probe-run" ran in the sandbox unit of its attempt, not in the agent's unit
    And the agent's unit held only drome's agent loop
    And the connection to the public address was refused, and the file was not found
    And drome's runtime reports the sandbox unit stopped and removed
  @BS-30 @FS-51
  Scenario Outline: The only ways out of a unit are drome's
    Given "n1" is a program node
    When "n1" tries to connect to <destination>
    Then the connection <result>

    Examples:
      | destination                               | result    |
      | a test service on the host's loopback     | is refused |
      | a test server on the local network        | is refused |
      | a public address                          | is refused |
      | the real endpoint of "probe-reads"        | is refused |
      | drome's model gateway                     | succeeds  |
      | drome's tool proxy                        | succeeds  |

  @BS-31 @FS-52 @FS-53
  Scenario Outline: Isolation is reported as it is, and a partial fence is refused where policy forbids it
    Given "n1" is a program node
    And drome's runtime is configured <runtime>
    And the policy of "j1" requires "<required>" isolation
    When "j1" is admitted
    Then "n1" has <n> started attempts
    And every started attempt of "n1" is recorded with isolation "<recorded>"

    Examples:
      | runtime                               | required | n | recorded |
      | with every isolation feature          | full     | 1 | full     |
      | without one of its isolation features | partial  | 1 | partial  |
      | without one of its isolation features | full     | 0 | none     |

  @BS-32 @FS-54
  Scenario: Each attempt has its own identity
    Given "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And "n1" has had attempts "a1" and "a2", each making calls
    When the job log of "j1" is read
    Then every intent record names an attempt identity
    And the identities of "a1" and "a2" differ
    And each identity names "j1", its version, "n1", its attempt and the policy version of "j1"

  @BS-33 @FS-55
  Scenario: An identity expires with its attempt
    Given "n1" is a program node
    And attempt "a1" of "n1" recorded the credential it presented to drome's tool proxy, and ended
    When the test presents that credential to drome's tool proxy
    Then the proxy refuses the request

  @BS-34 @FS-56 @FS-57 @FS-58 @FS-59 @FS-60
  Scenario: A secret reaches its tool and nothing else
    Given the secret "s1" version 1 holds a random 64-character value
    And "probe-reads" is registered with the credential "s1"
    And the tool "probe-plain" of class "reads" is registered at another endpoint, with no credential
    And "n1" is a derivation node with the tools "probe-reads" and "probe-plain" and the model "tm"
    And "tm" responds with call "c1" to "probe-reads" and call "c2" to "probe-plain"
    When "n1" runs
    Then no request "tm" received contains the value of "s1", or its base64 or hex encoding
    And no job-log record, catalogue entry, execution-detail log, lineage record or stored artifact contains them
    And "probe-reads" received the value of "s1" with "c1"
    And "probe-plain" never received the value of "s1"
    And the intent record of "c1" names the secret "s1" version 1

  @BS-35 @FS-61
  Scenario: No secret is inside an execution unit
    Given the secret "s1" version 1 holds a random 64-character value
    And "probe-reads" is registered with the credential "s1"
    And "n1" is a program node with the tool "probe-reads", whose command calls "probe-reads" and then searches its own environment and filesystem for the value of "s1" and its base64 and hex encodings
    When "n1" runs to completion
    Then "n1" reported finding none of them
    And a search of the execution unit of the attempt from outside finds none of them

  @BS-253 @FS-341
  Scenario Outline: A release build refuses every seam operation
    Given drome was built without the feature "test-seams"
    And a job "j1" with one node "n1" is running
    When the seam operation "<operation>" is called
    Then the call is refused with an error naming "<operation>"
    And the job log of "j1" holds no record of the operation

    Examples:
      | operation       |
      | crash-point     |
      | hold-attempt    |
      | hold-check      |
      | hold-fuse       |
      | hold-acceptance |
      | set-clock       |
      | runtime-profile |
      | refuse-appends  |
      | stop-renewals   |
      | host-unavailable |
      | redeliver       |

  @BS-305 @FS-374
  Scenario: An allowed act is made by drome, and the next attempt reads its result
    Given "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And "n1" declares the approval mode "each"
    And "probe-acts" returns "M-ACT" on its first invocation and "M-AGAIN" on any later one
    And "n1" is blocked on the approval of call "c1" to "probe-acts"
    When "ta" allows "c1"
    Then "probe-acts" has received 1 invocation for "c1"
    And the arguments "probe-acts" received for "c1" have the digest the approval of "c1" records
    And a new attempt of "n1" starts
    And its first request contains "M-ACT"

  @BS-306 @FS-375
  Scenario: Code in a sandbox calls no tool and emits nothing
    Given the tool "probe-run" of class "sandbox" runs scripts in the image "sandbox:1"
    And "n1" is a derivation node with the tools "probe-run" and "probe-reads" and the model "tm"
    And "tm" responds with a call to "probe-run" whose script calls "probe-reads" and hands over an output, each through its unit's socket
    When "n1" runs to completion
    Then the script's call to "probe-reads" and its output were refused
    And "probe-reads" received no invocation from the script

  @BS-307 @FS-376
  Scenario: A request under a version drome does not serve is refused
    Given "n1" is a program node
    When "n1" sends a request under the protocol version "v0"
    Then the request is refused with an error listing the versions drome serves

  @BS-308 @FS-377
  Scenario: An identity is refused on another attempt's socket
    Given "j1" also has the node "n2"
    And "n1" and "n2" are program nodes
    And attempt "a1" of "n1" and attempt "b1" of "n2" are running
    When "a1" presents its credential on the socket of "b1"
    Then the proxy refuses the request

  @BS-532 @FS-560
  Scenario: An image another client imported is unpacked once, however many units start
    Given an image imported into containerd without unpacking
    When six program nodes of that image start at once, and then three more one after another
    Then containerd holds one unpacked copy of the image's layers
    And no extraction is left

  @BS-533 @FS-560
  Scenario: An unpack cut off by a stop leaves nothing once drome starts again
    Given an image imported into containerd without unpacking
    And an extraction of another drome, and one of another tool
    When drome is stopped while it unpacks the image for a program node
    And drome starts again
    Then no extraction of this drome is left
    And the other drome's extraction and the other tool's are still there

  @BS-854 @FS-865
  Scenario Outline: An unpack whose drome is gone is taken over, and one whose drome lives is waited for
    Given two dromes on one host, and an image imported into containerd without unpacking
    And the first drome is <left> while it unpacks the image for a program node
    When a program node of that image is applied to the second drome
    Then <outcome>

    Examples:
      | left                             | outcome                                                                                                              |
      | killed, and not started again    | the node's unit starts within 120 s of the kill, containerd holds one unpacked copy of the image's layers, and no extraction is left |
      | held at the crash point, alive   | the node's unit has not started 90 s later, and the first drome's extraction is still there                           |
