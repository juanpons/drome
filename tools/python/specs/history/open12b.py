# SPDX-License-Identifier: Apache-2.0
import re
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
bs = open(bs_p, encoding="utf-8").read()

def sub(text, old, new):
    assert text.count(old) == 1, old[:90]
    return text.replace(old, new)

bs = sub(bs, '''  @BS-20 @FS-39
  Scenario: Pre-approval covers the listed tool up to its count
    Given the tool "probe-acts-2" of class "acts" is registered
    And "n1" is an effect node with the tools "probe-acts" and "probe-acts-2" and the model "tm"
    And "n1" declares the approval mode "preApproved" for "probe-acts" with a count of 2
    And "ta" allows every approval it is asked for
    And "tm" responds with calls "c1", "c2" and "c3" to "probe-acts" and then call "c4" to "probe-acts-2"
    When "n1" runs
    Then no approval question was raised for "c1" or "c2"
    And 1 approval question was raised for each of "c3" and "c4"
''',
'''  @BS-20 @FS-39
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

  @BS-20b @FS-40
  Scenario: Pre-approving a target needs a tool that has one
    Given "probe-acts" names no target argument
    And "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And "n1" declares the approval mode "preApproved" for "probe-acts" at target "rig-01" with a count of 2
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-20c @FS-41
  Scenario Outline: An acting tool is registered only with its compensation declared
    When the tool "probe-acts-3" of class "acts" is registered <compensation>
    Then the registration is <result>

    Examples:
      | compensation                                   | result   |
      | with the compensating tool "probe-restore"     | accepted |
      | with compensation "none" and a reason          | accepted |
      | with no compensation declared                  | rejected |

  @BS-20d @FS-42
  Scenario Outline: The compensation is recorded with the act
    Given the tool "probe-acts-3" of class "acts" is registered <compensation>
    And "n1" is an effect node with the tool "probe-acts-3" and the model "tm"
    When "n1" makes call "c1" to "probe-acts-3" with arguments {"q": 1}
    Then the intent record of "c1" names the compensation <recorded>

    Examples:
      | compensation                               | recorded                          |
      | with the compensating tool "probe-restore" | "probe-restore" with its version  |
      | with compensation "none" and a reason      | "none"                            |

  @BS-20e @FS-43 @FS-44
  Scenario: An agent's concern stops the act and asks
    Given "n1" is an effect node with the tool "probe-acts" and the model "tm"
    And "n1" declares the approval mode "preApproved" for "probe-acts" at target "rig-01" with a count of 2
    And "tm" responds with call "c1" to "probe-acts" at "rig-01" and then a call to drome's "concern" tool on "c1" with reason "this deletes every record"
    When "n1" runs
    Then "probe-acts" has received 0 invocations for "c1"
    And the state of "n1" is "blocked"
    And "n1" has exactly 1 open question, carrying the reason "this deletes every record"
''')

bs = sub(bs, '''    And "probe-plain" never received the value of "s1"
    And the intent record of "c1" names the secret "s1" version 1
```''',
'''    And "probe-plain" never received the value of "s1"
    And the intent record of "c1" names the secret "s1" version 1

  @BS-27b @FS-57
  Scenario: No secret is inside an execution unit
    Given the secret "s1" version 1 holds a random 64-character value
    And "probe-reads" is registered with the credential "s1"
    And "n1" is a program node with the tool "probe-reads", whose command calls "probe-reads" and then searches its own environment and filesystem for the value of "s1" and its base64 and hex encodings
    When "n1" runs to completion
    Then "n1" reported finding none of them
    And a search of the execution unit of the attempt from outside finds none of them
```''')

# Renumber BS in order of appearance.
order = re.findall(r"@(BS-\d+\w*)\b", bs)
seen, seq = set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq.append(b)
mapping = {old: f"BS-{i + 1}" for i, old in enumerate(seq)}
bs = re.sub(r"BS-\d+\w*\b", lambda m: mapping.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)

sc = open(sc_p, encoding="utf-8").read()
sc = sub(sc, '''      credential:''',
'''      targetArg:
        description: >-
          The name of the argument that holds a call's target, such as a device or a
          recipient. Pre-approval by target needs it (FS-39, FS-40).
        $ref: "#/$defs/name"
      compensation:
        description: >-
          What undoes this tool's act: the name of a compensating tool, or "none" with a
          reason. Required of every acts tool (FS-41), and recorded with each call (FS-42).
          Running a compensation is area 2.
        type: object
        additionalProperties: false
        required: [reason]
        properties:
          tool:
            description: The compensating tool. Absent means none.
            $ref: "#/$defs/ref"
          reason:
            description: Why this compensation, or why the act cannot be undone.
            type: string
            minLength: 1
      credential:''')
sc = sub(sc, '''    required: [endpoint]
    properties:
      endpoint:
        description: Where the tool is served. MCP only for now; see Open, 1.''',
'''    required: [endpoint]
    allOf:
      - if: { properties: { class: { const: acts } } }
        then: { required: [compensation] }
      - if: { not: { required: [class] } }
        then: { required: [compensation] }   # no class means acts (FS-26)
    properties:
      endpoint:
        description: Where the tool is served. MCP only for now; see Open, 1.''')
sc = sub(sc, '''          tools:
            description: For preApproved, the tools pre-approved.
            type: array
            items: { $ref: "#/$defs/ref" }''',
'''          tools:
            description: For preApproved, the tools pre-approved.
            type: array
            items: { $ref: "#/$defs/ref" }
          targets:
            description: >-
              For preApproved, the values of the tools' target arguments that are pre-approved
              (FS-39). Every tool listed must name a targetArg (FS-40).
            type: array
            items: { type: string }''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("BS renamed:", {k: v for k, v in mapping.items() if k != v})
