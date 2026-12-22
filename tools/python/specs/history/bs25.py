# SPDX-License-Identifier: Apache-2.0
import re
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
bs = open(bs_p, encoding="utf-8").read()

section = '''### 2.5 Labels on artifacts

Exercises FS-150 to FS-164. `ds-public`, `ds-private` and `ds-evaluation` are declared sources
whose labels each scenario states; `ml` is a test model whose endpoint is local and `mr` one
whose endpoint is remote.

```gherkin
@area-2.5
Feature: Labels on artifacts
  drome tracks where content came from, not what words it ended up in: labels propagate from
  what a node read, no node lowers one, and they bind at the fence.

  Background:
    Given a job "j1" with the nodes "p1" and "n1"
    And the sources "ds-public" labelled public, trusted and "ds-private" labelled private to "p-4711", trusted are declared
    And the test models "ml" served locally and "mr" served remotely are registered
    And the policy of "j1" allows private content only on locally served models and tools

  @BS-2-22 @FS-150 @FS-151 @FS-152
  Scenario Outline: An artifact carries the labels of the source it came from
    Given the source "<source>" is <declared>
    When an artifact is imported from "<source>"
    Then that artifact carries the confidentiality "<confidentiality>", the use restrictions <use> and the integrity "<integrity>"

    Examples:
      | source        | declared                                        | confidentiality | use              | integrity |
      | ds-public     | labelled public, trusted                        | public          | none             | trusted   |
      | ds-private    | labelled private to "p-4711", trusted           | private         | none             | trusted   |
      | ds-evaluation | labelled internal, evaluation-only, trusted     | internal        | evaluation-only  | trusted   |
      | ds-bare       | declared with no labels                         | private         | every one policy names | untrusted |

  @BS-2-23 @FS-153
  Scenario: An output inherits the most restrictive of what it read
    Given "n1" reads an artifact from "ds-public", one private to "p-4711", and one labelled evaluation-only and untrusted
    When "n1" publishes an output
    Then that output is private to "p-4711"
    And that output carries the use restriction evaluation-only
    And that output is untrusted

  @BS-2-24 @FS-154
  Scenario: A tool result counts as read
    Given "n1" reads only an artifact from "ds-public"
    And "n1" is granted the tool "probe-untrusted", whose declared source is untrusted
    And "n1" calls "probe-untrusted" before it publishes
    When "n1" publishes an output
    Then that output is untrusted

  @BS-2-25 @FS-155
  Scenario: A node cannot lower its own output's label
    Given "n1" reads an artifact private to "p-4711"
    When "n1" calls every store and label operation drome's tool proxy exposes, with the label public
    Then every one of those calls is refused
    And the output of "n1" is private to "p-4711"

  @BS-2-26 @FS-156
  Scenario: A replacement is labelled from what its own attempt read
    Given "n1" has published an output private to "p-4711"
    And the private input of "n1" is withdrawn, leaving only an artifact from "ds-public"
    When "n1" is re-derived and publishes a replacement
    Then that replacement is public

  @BS-2-27 @FS-157 @FS-158
  Scenario: A remote model is not sent private content
    Given "n1" reads an artifact private to "p-4711"
    And "n1" declares the model "mr"
    When "n1" runs
    Then "mr" has received 0 requests
    And the failure class of the attempt of "n1" is "policy" from source "structural"

  @BS-2-28 @FS-159
  Scenario: A tool at a forbidden endpoint is not called
    Given "n1" reads an artifact private to "p-4711" and declares the model "ml"
    And "n1" is granted the tool "probe-remote", served at a public endpoint
    When "n1" reaches its call to "probe-remote"
    Then "probe-remote" has received 0 invocations

  @BS-2-29 @FS-160
  Scenario: A job whose labels forbid its model is rejected
    Given "n1" declares the model "mr" and an input private to "p-4711"
    When "j1" is submitted
    Then "j1" is rejected
    And no attempt of "j1" exists

  @BS-2-30 @FS-161
  Scenario: Held-out data is readable only by a check
    Given the source "ds-evaluation" is labelled internal, evaluation-only, trusted
    And "p1" is a work node and "n1" is a check node, each declaring an input from "ds-evaluation"
    When "j1" runs
    Then the read by "n1" succeeded
    And the read by "p1" was refused

  @BS-2-31 @FS-162
  Scenario: An act after reading untrusted content waits for approval
    Given the tool "probe-acts" of class "acts" is registered with compensation "none" and a reason
    And "n1" is an effect node with the tool "probe-acts" and the model "ml", pre-approved for "probe-acts" at target "rig-01" with a count of 2
    And "n1" reads an artifact labelled untrusted
    When "n1" reaches call "c1" to "probe-acts"
    Then "probe-acts" has received 0 invocations for "c1"
    And 1 approval question was raised for "c1"

  @BS-2-32 @FS-163 @FS-164
  Scenario: Only an approved declassify node lowers a label
    Given "n1" is a declassify node reading an artifact private to "p-4711" and declaring its output internal
    And "ta" allows the declassification
    When "n1" runs to completion
    Then the output of "n1" is internal
    And the record of "n1" names the labels it lowered and the approval that allowed it
    And the recorded kind of "n1" is "effect"

  @BS-2-33 @FS-163
  Scenario: A declassification with no approval does not lower
    Given "n1" is a declassify node reading an artifact private to "p-4711" and declaring its output internal
    And "ta" does not answer
    When "n1" runs
    Then no output of "n1" can be read from the store
    And the state of "n1" is "blocked"
```

'''

i = bs.index("## Coverage")
bs = bs[:i] + section + bs[i:]

order, seen, seq = re.findall(r"@(BS-[\d-]+)\b", bs), set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq.append(b)
mapping = {old: f"BS-{i + 1}" for i, old in enumerate(seq)}
bs = re.sub(r"BS-[\d-]+\b", lambda m: mapping.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)
print("2.5 scenarios:", mapping["BS-2-22"], "to", mapping["BS-2-33"])
