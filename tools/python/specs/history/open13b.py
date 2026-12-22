# SPDX-License-Identifier: Apache-2.0
import re
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
bs = open(bs_p, encoding="utf-8").read()

def sub(text, old, new):
    assert text.count(old) == 1, old[:90]
    return text.replace(old, new)

# The pruning scenario loses its earlier-round input; auto and remember get their own.
old_prune = re.search(r"  @BS-\d+ @FS-\d+ @FS-\d+\n  Scenario: Pruning removes earlier rounds.*?\n\n", bs, re.S).group(0)
tags = re.search(r"  (@BS-\d+ @FS-\d+ @FS-\d+)\n", old_prune).group(1)
fs_ids = re.findall(r"@FS-\d+", tags)
bs = sub(bs, old_prune, f'''  {tags.split()[0]} {" ".join(fs_ids)}
  Scenario: Pruning removes the oldest tool results, and only then summarises
    Given "n1" declares a context budget that forces pruning after the fourth call
    And "tm" responds with 8 calls to "probe-reads", each result with its own marker, and then a final answer
    When "n1" runs to completion
    Then no request "tm" received carries a summary while it carries a tool result that could be removed
    And the tool results missing from each request "tm" received are the oldest ones
    And every summary in a request "tm" received equals the stored output of a settled model request of the same attempt

  @BS-39b @FS-63 @FS-64
  Scenario Outline: An auto budget resolves to the policy's default
    Given the policy of "j1" <declares> a default context budget of 8000 tokens
    And "n1" declares a context budget of "auto"
    And "tm" responds with 4 calls to "probe-reads" and then a final answer
    When "j1" is submitted
    Then "j1" is <result>
    And every request "tm" received is at most <limit> tokens as the gateway counts them
    And lineage records <recorded> as the budget of "n1"

    Examples:
      | declares    | result   | limit | recorded |
      | declares    | admitted | 8000  | 8000     |
      | declares no | rejected | 0     | nothing  |

  @BS-39c @FS-75 @FS-76
  Scenario: What an attempt remembers survives pruning, but not the attempt
    Given "n1" declares a context budget that forces pruning after the fourth call
    And "n1" declares 1 transient retry
    And "tm" responds with a call to drome's "remember" tool saving marker "M-R", then 8 calls to "probe-reads", and then drops the connection
    When "n1" runs
    Then every request "tm" received after the save in the first attempt contains "M-R"
    And no request of the next attempt of "n1" contains "M-R"

''')

order, seen, seq = re.findall(r"@(BS-\d+\w*)\b", bs), set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq.append(b)
mapping = {old: f"BS-{i + 1}" for i, old in enumerate(seq)}
bs = re.sub(r"BS-\d+\w*\b", lambda m: mapping.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)

sc = open(sc_p, encoding="utf-8").read()
sc = sub(sc, '''          warnFraction:''',
'''          defaultBudget:
            description: >-
              The context budget a node declaring "auto" runs with (FS-63, FS-64).
            type: integer
            minimum: 1
          warnFraction:''')
sc = sub(sc, '''          budget:
            description: >-
              The most tokens any request may hold (FS-62). ALTERNATIVE-1's "auto" is not
              yet specified.
            type: integer
            minimum: 1''',
'''          budget:
            description: >-
              The most tokens any request may hold (FS-62), or "auto" for the policy's
              default budget (FS-63, FS-64).
            oneOf:
              - { type: integer, minimum: 1 }
              - { const: auto }''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("BS renamed:", len([1 for k, v in mapping.items() if k != v]))
