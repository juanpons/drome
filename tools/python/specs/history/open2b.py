# SPDX-License-Identifier: Apache-2.0
import re
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
bs = open(bs_p, encoding="utf-8").read()

def sub(text, old, new):
    assert text.count(old) == 1, old[:90]
    return text.replace(old, new)

# A digest reference, and deduplication.
anchor = re.search(r"  @BS-(\d+) @FS-122\n  Scenario: A reference resolves to what was recorded.*?\n\n", bs, re.S).group(0)
bs = sub(bs, anchor, '''  @BS-2-1 @FS-122 @FS-123
  Scenario: A reference is the digest, and identical content has one reference
    Given "p1" is a program node that emits 1048576 bytes holding the marker "M-OUT"
    And "j1" also has the node "q1", a program node that emits the same bytes
    When the outputs of "p1" and "q1" are published
    Then the reference of each equals the digest of the content, as the test computes it
    And the two references are equal
    And the store holds the content once

''')

# The default staleness policy.
anchor2 = re.search(r"  @BS-(\d+) @FS-138\n  Scenario Outline: A stale node is handled as its declaration says.*?\n\n", bs, re.S).group(0)
bs = sub(bs, anchor2, anchor2.replace("@FS-138\n", "@FS-138 @FS-139\n").replace(
'''      | policy     | output                          | attempts |
      | continue   | stays published and marked stale | 1        |
      | discard    | is withdrawn                     | 1        |
      | re-derive  | is superseded by a new one       | 2        |''',
'''      | policy     | output                          | attempts |
      | continue   | stays published and marked stale | 1        |
      | discard    | is withdrawn                     | 1        |
      | re-derive  | is superseded by a new one       | 2        |
      | none       | is superseded by a new one       | 2        |'''))

# One run per job.
anchor3 = re.search(r"  @BS-(\d+) @FS-144\n  Scenario: A second consumer of one output records it as reused.*?\n\n", bs, re.S).group(0)
bs = sub(bs, anchor3, anchor3.replace("@FS-144\n", "@FS-143 @FS-144\n").replace(
    '    Given "j1" also has the node "q1", which declares the output of "p1" as an input\n',
    '    Given "j1" also has the node "q1", which declares the output of "p1" as an input and is admitted later\n'))

order, seen, seq = re.findall(r"@(BS-[\d-]+)\b", bs), set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq.append(b)
mapping = {old: f"BS-{i + 1}" for i, old in enumerate(seq)}
bs = re.sub(r"BS-[\d-]+\b", lambda m: mapping.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)

sc = open(sc_p, encoding="utf-8").read()
sc = sub(sc, '''          with its output published and marked stale, discard its output, or re-derive it
          against the replacement. An effect that has already acted is never re-derived
          (FS-141).
        enum: [continue, discard, re-derive]''',
'''          with its output published and marked stale, discard its output, or re-derive it
          against the replacement. Omitted means re-derive (FS-139). An effect that has
          already acted is never re-derived (FS-141).
        enum: [continue, discard, re-derive]
        default: re-derive''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("ok")
