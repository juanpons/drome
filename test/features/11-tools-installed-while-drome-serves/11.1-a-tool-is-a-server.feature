@area-11.1
Feature: A Tool is a server
  A server Tool's manifest holds what is the server's once and lists its calls, each with its
  class; a node is granted a call, or the Tool for all its calls, and a call the manifest does
  not list is made by no one.

  @BS-859 @FS-870
  Scenario Outline: A server Tool lists its calls, and drome's own Tools list none
    When the owner applies <tool>
    Then the Tool is <outcome>

    Examples:
      | tool                                                    | outcome                              |
      | an endpoint Tool with no "calls"                        | refused as not matching the schema   |
      | a started Tool with an empty "calls"                    | refused as not matching the schema   |
      | drome's ssh Tool with the call "run"                    | refused as not matching the schema   |
      | a Tool of class "sandbox" with the call "run"           | refused as not matching the schema   |
      | an endpoint Tool listing the call "read" of class "reads" | applied                            |

  @BS-860 @FS-871
  Scenario Outline: What differs between calls is declared on a call
    When the owner applies an endpoint Tool listing the call "read", declaring "<field>" beside "calls"
    Then the Tool is refused as not matching the schema

    Examples:
      | field          |
      | class          |
      | riskClass      |
      | idempotencyKey |
      | targetArg      |
      | compensation   |
      | description    |
      | parameters     |

  @BS-861 @FS-871
  Scenario: A call declares all that is a call's
    When the owner applies an endpoint Tool whose call "write", of class "acts", declares a risk class, an idempotency key, a target argument, a compensation, a description and parameters
    Then the Tool is applied

  @BS-862 @FS-872
  Scenario Outline: A call that acts names its compensation and its risk class
    When the owner applies an endpoint Tool whose one call is <call>
    Then the Tool is <outcome>

    Examples:
      | call                                                  | outcome                            |
      | of class "acts" with no compensation                  | refused as not matching the schema |
      | of class "acts" with no risk class                    | refused as not matching the schema |
      | of no class, with no compensation and no risk class   | refused as not matching the schema |
      | of no class, with a compensation and a risk class     | applied                            |

  @BS-863 @FS-872
  Scenario: A call with no class is recorded as acts
    Given a Tool naming "kit" whose call "write" has no class, a compensation of none and the risk class "change-device"
    And "n1" is an agent node granted that Tool, the test model scripted to call "write" of it
    When the job runs
    Then the intent record of the call gives the class "acts"

  @BS-864 @FS-873
  Scenario: Each call's definition is read from the server in one list, at the apply
    Given the owner applied the Tool "kit" whose call "read" declares neither a description nor parameters and whose call "write" declares both
    And the descriptions "kit" serves were then changed
    When a job granted "kit" runs
    Then "kit" received one "tools/list"
    And reading the Tool "kit" gives "read" with the description and the schema "kit" first served, "write" with the manifest's, and no "other"
    And every request of the job offers "read" and "write" with those definitions

  @BS-865 @FS-874
  Scenario Outline: A Tool that lists a call its server does not is refused
    When the owner applies a Tool naming "kit" that lists "read", declaring neither a description nor parameters, and "absent", declaring <declaring>
    Then the Tool is refused "definition-not-read", naming "absent" and not "read"
    And no version of the Tool is recorded

    Examples:
      | declaring |
      | neither   |
      | both      |

  @BS-866 @FS-875 @FS-876
  Scenario: A node granted one call is offered that call alone, and another is refused
    Given "n1" is an agent node whose "tools" is "kit.read", the test model scripted to call "write" of "kit"
    When the job runs
    Then every request of "n1" offers "read" of "kit" and none offers "write"
    And "kit" received no "tools/call" for "write"
    And the job log holds one closing record for the call with outcome "refused"

  @BS-867 @FS-877
  Scenario: A grant of a Tool's name is a grant of every call it lists
    Given "n1" is an agent node whose "tools" is "kit", the test model scripted to call "read" and then "write" of "kit"
    When the job runs
    Then every request of "n1" offers "read" and "write" of "kit" and none offers "other"
    And "kit" received one "tools/call" for "read" and one for "write"

  @BS-868 @FS-878
  Scenario: A call the manifest does not list is made by no one
    Given "n1" is an agent node whose "tools" is "kit", the test model scripted to call "other" of "kit"
    And "n2" is a program node granted "kit", whose script runs "drome-call kit.other"
    When the job runs
    Then "kit" received no "tools/call" for "other"
    And the job log holds one closing record for the call with outcome "refused"
    And drome-call exited 1, naming "kit.other"

  @BS-869 @FS-879 @FS-880
  Scenario: A model is offered a call as the Tool's name, an underscore and the call's name
    Given the owner applied version 2 of the Tool "kit"
    And "n1" is an agent node whose "tools" is "kit.read", the test model scripted to call "kit_read"
    When the job runs
    Then every request of "n1" offers the name "kit_read"
    And "kit" received one "tools/call" whose name is "read"
    And the intent record of the call gives the target "kit" at version 2 and the call "read"

  @BS-870 @FS-881
  Scenario Outline: A call's name is letters, digits, underscores and hyphens
    When the owner applies an endpoint Tool listing the call "<name>" of class "reads"
    Then the Tool is <outcome>

    Examples:
      | name       | outcome                            |
      | a.b        | refused as not matching the schema |
      | a b        | refused as not matching the schema |
      | read_All-2 | applied                            |

  @BS-871 @FS-882
  Scenario Outline: A call's offered name is at most 64 characters
    When the owner applies an endpoint Tool whose name has 30 characters, listing a call whose name has <length> characters
    Then the Tool is <outcome>

    Examples:
      | length | outcome                                         |
      | 33     | applied                                         |
      | 34     | refused "call-name-too-long", naming the call   |

  @BS-872 @FS-883
  Scenario Outline: A node's kind follows the classes of the calls it is granted
    Given "n1" is an agent node declared "derivation" whose "tools" is "<tools>"
    When the job is admitted
    Then the recorded kind of "n1" is "<kind>"

    Examples:
      | tools     | kind       |
      | kit.read  | derivation |
      | kit.write | effect     |
      | kit       | effect     |

  @BS-873 @FS-883
  Scenario: Each call's intent record gives that call's class
    Given "n1" is an agent node whose "tools" is "kit", the test model scripted to call "read" and then "write" of "kit"
    When the job runs
    Then the intent records of the two calls give the classes "reads" and "acts"

  @BS-874 @FS-884
  Scenario Outline: A member's entry lists a Tool or one of its calls
    Given a project whose member "sa" lists the tool "kit.read" and whose member "sb" lists the tool "kit"
    When "<member>" declares a job whose node's "tools" is "<tools>"
    Then the job is <outcome>

    Examples:
      | member | tools     | outcome                        |
      | sa     | kit.read  | admitted                       |
      | sa     | kit.write | rejected, naming "kit.write"   |
      | sa     | kit       | rejected, naming "kit.write"   |
      | sb     | kit.write | admitted                       |

  @BS-875 @FS-885
  Scenario Outline: A reference to a call its Tool does not list is rejected
    When a job is declared whose node "n1" names "kit.other" in <place>
    Then the job is rejected "unknown-call", naming "n1" and "kit.other"

    Examples:
      | place                  |
      | its "tools"            |
      | its "proposes"         |
      | its "approval.tools"   |
      | its resolver's "tools" |

  @BS-876 @FS-886
  Scenario: drome-call names a call, or a Tool that lists one
    Given "n1" is a program node granted "kit" and "probe", whose script runs "drome-call kit.read", "drome-call probe" and "drome-call kit"
    When the job runs
    Then "kit" received one "tools/call" for "read" and "probe" one for "probe", and both commands exited 0
    And the third drome-call exited 1, naming "read" and "write", and no call reached a tool for it

  @BS-877 @FS-887
  Scenario Outline: A compensation names one call
    When the owner applies an endpoint Tool whose call's compensation names the tool "<reference>"
    Then the Tool is <outcome>

    Examples:
      | reference | outcome                                             |
      | kit       | refused "compensation-not-one-call", naming "kit"   |
      | kit.write | applied                                             |
      | probe     | applied                                             |

  @BS-878 @FS-888
  Scenario Outline: The owner's approval of an outside Tool is of all its calls
    Given the Tool "kit" is declared outside the trust boundary
    And the owner <approval> "kit" for the project "pa"
    When a job in "pa" grants its node "<tools>"
    Then the job is <outcome>

    Examples:
      | approval         | tools     | outcome                                                          |
      | has not approved | kit.read  | rejected                                                         |
      | has not approved | kit.write | rejected                                                         |
      | has approved     | kit.read  | admitted, and its output carries the restriction "outside-provenance" |
      | has approved     | kit.write | admitted, and its output carries the restriction "outside-provenance" |

  @BS-879 @FS-889
  Scenario: A started Tool's state is kept for each call apart
    Given a started Tool with 16 MiB of state listing the calls "a" and "b", whose server appends a line to "/state/log" and answers the file as an error
    When a node calls "a", then "b", then "a", each with the arguments "x" 1
    Then the answers hold one line, one line and two lines

  @BS-880 @FS-890
  Scenario: A call's timeout is used in place of its Tool's
    Given a Tool with a timeout of 300 seconds listing "slow", with a timeout of 1 second, and "read", with none, whose server is silent for 5 seconds before each answer
    When one node calls "slow" and another calls "read"
    Then the attempt that called "slow" failed with class "transient", as timed out
    And the call of "read" was answered
