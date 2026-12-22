# SPDX-License-Identifier: Apache-2.0
import re
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
bs = open(bs_p, encoding="utf-8").read()

def sub(text, old, new):
    assert text.count(old) == 1, old[:90]
    return text.replace(old, new)

def after(text, title, addition):
    m = re.search(rf"  @BS-\d+[^\n]*\n  Scenario(?: Outline)?: {re.escape(title)}\n.*?(?=\n  @|\n```)", text, re.S)
    assert m, title
    return text[:m.end()] + "\n\n" + addition.rstrip("\n") + text[m.end():]

bs = sub(bs, '''    Examples:
      | differs                                                     | runs          |
      | has the same model, instructions and granted tools as "n1"  | is refused    |
      | differs from "n1" in its model                              | is run        |''',
'''    Examples:
      | differs                                                          | runs       |
      | differs from "n1" only in its model                              | is refused |
      | differs from "n1" in its instructions                            | is run     |
      | differs from "n1" in its granted tools                           | is run     |''')

bs = after(bs, "A question reserved for a person reaches only a person", '''  @BS-4-10b @FS-213
  Scenario Outline: Three risk classes are reserved under every policy
    Given the policy of "j1" reserves no risk class
    And "n1" raises an approval question for a tool in the class "<class>"
    When the question is routed
    Then its route holds only a person

    Examples:
      | class        |
      | delete       |
      | spend        |
      | send-outside |''')

bs = after(bs, "A question carries the labels of what it came from", '''  @BS-4-14b @FS-219 @FS-220
  Scenario: A question for a person is notified, within its labels
    Given the policy of "j1" declares the notification channel "probe-notify" and allows private content on no channel
    And "n1" has read content private to "p-4711" and blocks with a question holding marker "M-Q"
    When the question is offered to "person-1"
    Then "probe-notify" has received exactly 1 call for that question
    And that call names where in drome the question waits
    And that call does not contain "M-Q"''')

bs = after(bs, "At its deadline, a question's expiry action runs", '''  @BS-4-15b @FS-222
  Scenario Outline: A question's expiry comes from its node or its policy
    Given "n1" declares no question deadline or expiry action
    And the policy of "j1" <declares>
    When "j1" is submitted
    Then "j1" is <result>

    Examples:
      | declares                                              | result   |
      | declares no default for them                          | rejected |
      | declares a default deadline of 3600 seconds and fail  | admitted |''')

order, seen, seq = re.findall(r"@(BS-\d+[\w-]*)\b", bs), set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq.append(b)
mapping = {old: f"BS-{i + 1}" for i, old in enumerate(seq)}
bs = re.sub(r"BS-\d+[\w-]*\b", lambda m: mapping.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)

sc = open(sc_p, encoding="utf-8").read()
sc = sub(sc, '''      reservedForPerson:
        description: >-
          The risk classes whose questions are offered to a person and nobody else (FS-212,
          FS-214).''',
'''      reservedForPerson:
        description: >-
          Further risk classes whose questions are offered to a person and nobody else
          (FS-212). delete, spend and send-outside are reserved by the base policy whatever
          this lists (FS-213).''')
sc = sub(sc, '''      maxWidth:
''', '''      questions:
        description: >-
          The default deadline and expiry action for questions whose node declares none
          (FS-222).
        type: object
        additionalProperties: false
        required: [deadlineSeconds, onExpiry]
        properties:
          deadlineSeconds: { type: integer, minimum: 1 }
          onExpiry: { enum: [fail, default, cancelSubgraph] }
      notify:
        description: >-
          The channel tool drome calls when a question is offered to a person (FS-219). The
          call passes the label check, and carries only where the question waits if the
          question's labels forbid the channel (FS-220).
        $ref: "#/$defs/ref"
      maxWidth:
''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("ok")
