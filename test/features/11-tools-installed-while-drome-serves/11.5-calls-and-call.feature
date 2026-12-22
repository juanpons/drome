@area-11.5
Feature: calls and call
  The front door lists the calls of the installed tools its caller may make, and makes one:
  gated by who may call, with drome's credential, a record in the project, artifacts in drome's
  store and a long call kept as a task.

  @BS-910 @FS-919
  Scenario Outline: calls lists the calls its caller may make
    Given the Tool "kit" is at version 2
    When the owner lists the calls of "pa" through <surface>
    Then the answer holds "kit.read" and "kit.write", each with version 2 and its class, and "kit.write" with its risk class
    And each holds the description and the parameters that reading the Tool gives for it

    Examples:
      | surface           |
      | the command       |
      | the MCP tool      |
      | the API           |
      | the Python client |

  @BS-911 @FS-920
  Scenario Outline: calls lists nothing its caller would be refused
    Given the project of refusals
    And <approval>
    When "sa" lists the calls of "pa"
    Then the answer holds <calls>

    Examples:
      | approval                                  | calls                           |
      | the owner has approved nothing            | "kit.read" alone                |
      | the owner has approved "far" for "pa"     | "kit.read" and "far.read" alone |

  @BS-912 @FS-921
  Scenario Outline: call makes one call and answers its result
    When the owner calls "kit.read" with "id" "a" through <surface>
    Then "kit" received one "tools/call" for "read" with "id" "a"
    And the answer holds an id, the Tool's version, and the result's text and structured content, not an error

    Examples:
      | surface           |
      | the command       |
      | the MCP tool      |
      | the API           |
      | the Python client |

  @BS-913 @FS-922
  Scenario Outline: A call its caller may not make is refused, and the server is sent nothing
    Given the project of refusals
    When "sa" calls "<reference>"
    Then the call is refused "<reason>", naming "<reference>"
    And no server received a request, and the calls made in "pa" list none

    Examples:
      | reference  | reason            |
      | kit.other  | unknown-call      |
      | router     | not-a-server-tool |
      | kit.write  | not-granted       |
      | far.read   | not-approved      |
      | old.read   | tool-changed      |

  @BS-914 @FS-923
  Scenario: drome attaches the Tool's credential, and the caller never has it
    Given the Tool "kit" names the credential "kit-key", whose value is "s3cret-7"
    When the owner calls "kit.read", lists the calls and reads the direct call's record
    Then "kit" received the header "Authorization: Bearer s3cret-7"
    And neither the answer, the listing nor the record holds "s3cret-7"

  @BS-915 @FS-924
  Scenario Outline: Each direct call is recorded in its project
    Given the owner called "kit.read" and was answered, and "sa" then called "kit.read" with arguments the tool answered as an error
    When the owner lists the calls made in "pa" through <surface>
    Then the answer holds two entries, that of "sa" first, each with its id, its caller, "kit.read", the Tool's version and both times
    And their outcomes are "error" and "complete"

    Examples:
      | surface           |
      | the command       |
      | the MCP tool      |
      | the API           |
      | the Python client |

  @BS-916 @FS-925
  Scenario: A direct call's record holds neither its arguments nor its result
    Given the owner called "kit.read" with "id" "needle-41", and the tool answered the text "hay-77"
    When the owner reads the direct call's record in the calls made, and by its id after drome is stopped and started
    Then neither holds "needle-41" or "hay-77"

  @BS-917 @FS-926
  Scenario: What a direct call sends is not checked against labels
    Given a policy whose channels let content of "public" confidentiality alone be sent to "kit"
    When a node that read "private" content calls "kit.read", and the owner calls "kit.read" directly
    Then the node's call is refused, and "kit" received one "tools/call", the owner's

  @BS-918 @FS-927
  Scenario Outline: A direct call's answer carries the Tool's labels
    Given <tool>
    When the owner calls a call of it
    Then the answer's labels are <labels>

    Examples:
      | tool                                                                        | labels                                                                                     |
      | the Tool "kit" with a source of "public" confidentiality and "untrusted" integrity | "public" and "untrusted"                                                             |
      | the outside Tool "far", approved for "pa", declaring no source              | private, untrusted, every use restriction the policy names and "outside-provenance"         |

  @BS-919 @FS-928
  Scenario Outline: A direct call names an artifact drome holds
    Given the store of "pa" holds the artifact "a1", which the owner may read, and no artifact of the digest "d2"
    When the owner calls "kit.read" with "doc" naming <artifact>
    Then <outcome>

    Examples:
      | artifact | outcome                                                                            |
      | "a1"     | "kit" holds the bytes of "a1" when the call reaches it                              |
      | "d2"     | the call is refused "artifact-not-readable", naming "d2", and "kit" received nothing |

  @BS-920 @FS-929
  Scenario: An artifact a direct call's tool made is fetched into drome's store
    Given the call "make" of "kit" answers the field "picture" naming an artifact of 4 KiB it made
    When the owner calls "kit.make", and reads the digest the answer gives with "artifact"
    Then the answer's "picture" names the digest and the size
    And "artifact" gives the 4 KiB, byte for byte, with the labels of the Tool

  @BS-995 @FS-996
  Scenario Outline: A read by digest takes the digest with or without its prefix
    Given the call "make" of "kit" answers the field "picture" naming an artifact of 4 KiB it made
    When the owner calls "kit.make", and reads the artifact and its labels through <surface> by the digest as the answer gives it, by its 64 hexadecimal characters alone, and by those characters after "sha512:"
    Then the first two reads give the same 4 KiB and the same labels
    And the third read is answered not found

    Examples:
      | surface           |
      | the command       |
      | the MCP tool      |
      | the API           |
      | the Python client |

  @BS-996 @FS-997
  Scenario Outline: The MCP tool gives a picture as an image
    Given the call "make" of "kit" answers the field "picture" naming <picture> of 4 KiB it made, which is not UTF-8
    When the owner calls "kit.make", and reads the digest the answer gives with the MCP tool "artifact"
    Then the result is no error and holds one content block, of type "image" with the "mimeType" "<type>"
    And the block's "data", decoded from base64, is the artifact byte for byte

    Examples:
      | picture | type       |
      | a JPEG  | image/jpeg |
      | a PNG   | image/png  |
      | a GIF   | image/gif  |
      | a WebP  | image/webp |

  @BS-997 @FS-998
  Scenario Outline: The MCP tool gives other bytes that are not text in base64, and text as text
    Given the call "make" of "kit" answers the field "picture" naming an artifact it made, <artifact>
    When the owner calls "kit.make", and reads the digest the answer gives with the MCP tool "artifact"
    Then <outcome>

    Examples:
      | artifact                                 | outcome                                                                                                                                   |
      | 4 KiB neither UTF-8 nor a picture        | the result's text is a JSON object with the digest as "sha256", the "size" 4096, and "base64" that decodes to the artifact byte for byte |
      | the text "plain words"                   | the result's text is "plain words"                                                                                                        |

  @BS-998 @FS-999
  Scenario Outline: The MCP tool refuses bytes that are not text above 8 MiB
    Given the call "make" of "kit" answers the field "picture" naming a PNG of <size> bytes it made
    When the owner calls "kit.make", and reads the digest the answer gives with the MCP tool "artifact"
    Then <outcome>

    Examples:
      | size    | outcome                                                                                                              |
      | 8388608 | the result holds one content block, of type "image", whose "data" decodes to the artifact byte for byte             |
      | 8388609 | the result is an error "too-large" with "limit" 8388608 and "size" 8388609, holding no "base64" and no image block |

  @BS-921 @FS-930
  Scenario Outline: A long direct call is a task, for a client that declares tasks
    Given the call "slow" of "kit" is kept as a task for 8 seconds with the status message "step 1"
    When a modern client that declares tasks calls "kit.slow" through the MCP tool, and <then>
    Then the call was answered at once with a task
    And <outcome>

    Examples:
      | then                         | outcome                                                                                      |
      | follows it to its end        | "tasks/get" answered "working" with "step 1" and then "completed" with the result             |
      | cancels it after 2 seconds   | drome's task and the tool's are both "cancelled"                                              |

  @BS-922 @FS-931
  Scenario Outline: Any other caller reads a long direct call by its id
    Given the call "slow" of "kit" is kept as a task for 8 seconds with the status message "step 1"
    When the owner calls "kit.slow" through the command, and <then>
    Then the call was answered at once with an id and the outcome "working"
    And <outcome>

    Examples:
      | then                                            | outcome                                                                              |
      | reads it by its id after 2 and after 10 seconds | the reads give "working" with "step 1" and then "complete" with the result            |
      | cancels it by its id after 2 seconds            | it reads "cancelled", and the tool's task is "cancelled"                             |

  @BS-923 @FS-932
  Scenario: A direct call's run ends at the Tool's limit
    Given the Tool "kit" has a run-time limit of 3 seconds, and its call "slow" runs 30 seconds
    When the owner calls "kit.slow", and reads it by its id after 6 seconds
    Then its outcome is "budget", and the tool's task is "cancelled"

  @BS-924 @FS-933
  Scenario: A direct call that acts is not held
    When the owner calls "kit.write"
    Then "kit" received the "tools/call" for "write" before any other request was made to drome
    And "approvals" and "requests" list nothing for it

  @BS-925 @FS-934
  Scenario Outline: A direct call carries its id as the idempotency key
    Given the call "write" of "kit" declares that it supports an idempotency key, and "read" declares none
    When the owner calls "kit.<call>"
    Then the request "kit" received held <key>

    Examples:
      | call  | key                              |
      | write | the answer's id as its key       |
      | read  | no idempotency key               |

  @BS-926 @FS-935
  Scenario Outline: A direct call of a started Tool runs in a unit, or reaches its kept server
    Given <tool>, whose server records each start
    When the owner calls it twice
    Then <outcome>

    Examples:
      | tool                                           | outcome                                                                                 |
      | a started Tool declaring 256 MiB of memory     | its server was started twice, each unit had 256 MiB, and no unit of it remains           |
      | a kept Tool                                    | its server was started once and received both calls                                      |
