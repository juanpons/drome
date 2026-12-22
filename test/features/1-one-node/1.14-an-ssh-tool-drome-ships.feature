@area-1.14
Feature: An ssh Tool drome ships
  drome's ssh Tool runs one command on a host its manifest lists and pins, logged in with the key
  its credential holds, answers what the command did, and is undone, when it acts, only by a
  compensation a person accepts.

  @BS-626 @FS-646 @FS-655
  Scenario: The ssh Tool runs one command on a listed host, offered with drome's definition
    Given the ssh Tool lists "h1" and "h2", declaring the description "The UC1 router."
    And "n1" is an agent node on the test model granted the ssh Tool
    When the test model calls it on "n1" with the host "h1", the command "cat; echo done; echo err >&2; exit 3" and the stdin "hello"
    Then "h1" recorded that command for the user "t"
    And the result gives the exit status 3, the output "hello" and "done", and the error "err"
    And every request of "n1" offers the ssh Tool with a description naming "h1" and "h2" and ending "The UC1 router.", and a "host" parameter whose enum is "h1" and "h2"

  @BS-627 @FS-647 @FS-648
  Scenario Outline: A host not listed, or not the pinned one, is refused
    Given the ssh Tool lists "h1" <pinned>
    When the test model calls it with the host "<host>" and the command "id"
    Then the call is refused "<code>"
    And <server>

    Examples:
      | pinned                         | host | code              | server                                                   |
      | with its key                   | h2   | host-not-listed   | neither "h1" nor "h2" received a connection              |
      | with a key other than its own  | h1   | host-key-mismatch | "h1" recorded no command, and the refusal names "h1"     |

  @BS-628 @FS-649
  Scenario Outline: The key logs in, and goes nowhere else
    Given the Secret "k1" holds <key>
    When the test model calls the ssh Tool with the host "h1" and the command "id"
    Then <outcome>
    And the key's text is in no request of the node, no record of the job's log and no answer

    Examples:
      | key                                  | outcome                                                      |
      | the key "h1" accepts                 | the command ran on "h1"                                      |
      | a key "h1" does not accept           | the call's result is an error "login-refused", with no command run on "h1" |

  @BS-629 @FS-650 @FS-651
  Scenario Outline: An ssh call's output is cut, and its time is limited
    Given the ssh Tool declares the timeout <timeout> seconds
    When the test model calls it with the host "h1" and the command "<command>"
    Then <outcome>

    Examples:
      | timeout | command                                   | outcome                                                                                              |
      | 300     | head -c 3145728 /dev/zero                 | the result's output is the first 1048576 bytes, saying 2097152 bytes were left out                   |
      | 2       | echo start; sleep 30                      | within 5 seconds the result is an error "timed out" holding "start", and "h1" recorded the session closed |

  @BS-630 @FS-652
  Scenario Outline: An ssh Tool is reads or acts, as its manifest says
    When the owner applies the ssh Tool <declared>
    Then <outcome>

    Examples:
      | declared                                                    | outcome                              |
      | of class "sandbox"                                          | it is refused                        |
      | of class "reads"                                            | it is recorded "reads"               |
      | of no class, with the compensation command "revert"         | it is recorded "acts"                |
      | of class "acts", with no compensation                       | it is refused                        |

  @BS-631 @FS-653
  Scenario: An accepted compensation runs on the host the act named
    Given the ssh Tool lists "h1" and "h2", of class "acts" with the compensation command "revert"
    And "n1" is an effect node granted it, whose input "cfg" will be superseded
    When the test model calls it on "n1" once on "h2", and a person allows the call
    And "cfg" is superseded, and a person accepts the compensation of the call to "h2"
    Then "h2" received "revert" once and "h1" received none
    And an intent by "drome" names the call to "h2" as the one it compensates
    And "n1" has a new attempt

  @BS-639 @FS-654
  Scenario: An acting ssh Tool is pre-approved by host
    Given the ssh Tool lists "h1" and "h2", of class "acts" with the compensation command "revert"
    And "n1" is an effect node granted it, pre-approved for 2 calls to "h1"
    When the test model calls it on "n1" twice on "h1" and once on "h2", and a person allows the call to "h2"
    Then the two calls to "h1" ran with no question, and the call to "h2" waited for approval
