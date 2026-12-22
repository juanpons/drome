@area-10.7
Feature: The tool specification, and its check
  drome prints the tool specification and checks a server against each of its rules, with no
  drome serving.

  @BS-781 @FS-799
  Scenario: drome gives the tool specification
    When "drome tool spec" is run
    Then its output is byte for byte "specs/TOOLS.md" of the tag the build was made from, and it exits 0

  @BS-782 @FS-800
  Scenario Outline: drome tool check says of each rule whether a server keeps it
    When "drome tool check" is run on <server>
    Then <outcome>

    Examples:
      | server                                                             | outcome                                                              |
      | the conforming test tool server                                    | it writes one line for each rule T-1 to T-14, none "fail" and T-13 "skipped", and exits 0 |
      | a test tool server whose tool "probe" has no description           | it writes "T-4 fail", naming "probe", and exits 1                    |

  @BS-783 @FS-801
  Scenario Outline: The check tries a long call and artifacts where it is given one
    When "drome tool check" is run on the conforming test tool server <options>
    Then <outcome>

    Examples:
      | options                                             | outcome                                                                                                                                  |
      | with no call                                        | the rules T-5 to T-12 are "skipped"                                                                                                       |
      | with the call "slow" and the artifact argument "doc" | the rules T-5 to T-12 "pass", the server having received two "tools/call" of one idempotency key, one more that declared no tasks, one "tasks/cancel", one "PUT" of the check's artifact and one "PUT" whose body does not match its address |

  @BS-947 @FS-954
  Scenario Outline: The check starts an image of the namespace it is given
    Given the conforming test tool server's image, in a containerd namespace of its own and not in "drome"
    When "drome tool check" is run <how>
    Then <outcome>

    Examples:
      | how                                           | outcome                                                                                                                                                                   |
      | on that image with its namespace              | it writes one line for each rule, none "fail" and T-13 "pass", and exits 0, leaving nothing of its own in that namespace and no image of that name in "drome"             |
      | on that image with no namespace               | it exits with a status that is not 0, naming the image and "drome"                                                                                                        |
      | on an endpoint with that namespace            | it exits 2, naming "--namespace"                                                                                                                                          |

  @BS-784 @FS-802
  Scenario Outline: Each rule fails for a server that breaks it
    Given a test tool breaking the rule <rule>: it <breaks>
    When "drome tool check" is run on it with the call "slow" and the artifact argument "doc"
    Then it writes "<rule> fail" and exits 1

    Examples:
      | rule | breaks                                                                    |
      | T-1  | answers 400 to a request with no session                                  |
      | T-2  | answers "server/discover" with "method not found"                         |
      | T-3  | answers a request in the version "1900-01-01" as if it spoke it           |
      | T-4  | lists "probe" with an input schema of type "string"                       |
      | T-5  | answers "tools/call" with no result type                                  |
      | T-6  | holds the long call open for 60 seconds                                   |
      | T-7  | answers a task to a call that declared no tasks                           |
      | T-8  | answers a second task to the call sent again with the same key           |
      | T-9  | leaves the task "working" after "tasks/cancel"                            |
      | T-10 | gives a working task a lifetime of 60,000 ms                              |
      | T-11 | answers that it cannot find the artifact it was sent                      |
      | T-12 | stores a "PUT" whose body does not match its digest                       |
      | T-13 | is started by the check from its image, and writes a log line to its standard output |
      | T-14 | answers "initialize" at "2025-06-18" with the error -32022                |
