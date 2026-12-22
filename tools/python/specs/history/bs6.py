# SPDX-License-Identifier: Apache-2.0
import re
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
bs = open(bs_p, encoding="utf-8").read()

section = '''## Section 6 — Projects, placement and declassification

Exercises FS-292 to FS-311. `pa` and `pb` are projects, `shared` is the shared project, and
`p-1`, `p-2` and `p-4711` are principals. `tg` is a test gateway that reports cache hits.

### 6.1 Projects

```gherkin
@area-6.1
Feature: Projects
  Everything belongs to exactly one project, and a project may only narrow what the owner allows.

  @BS-6-1 @FS-292
  Scenario: Names are unique within a project, not across projects
    When "owner" declares a tool "t1" in "pa", a tool "t1" in "pb", and a second tool "t1" in "pa"
    Then the first two are admitted as distinct objects
    And the third is rejected

  @BS-6-2 @FS-293
  Scenario: Shared objects are read-only from inside a project
    Given the tool "probe-reads" belongs to "shared"
    When a member of "pa" references it and then declares a new version of it
    Then the reference resolves
    And the new version is rejected

  @BS-6-3 @FS-294
  Scenario: A project's members declare only what it lets them
    Given "pa" admits "sa" as a member who may declare jobs only
    When "sa" declares a job and a tool in "pa", and a principal who is not a member declares a job in "pa"
    Then the job of "sa" is admitted
    And the tool of "sa" and the job of the non-member are rejected

  @BS-6-4 @FS-295
  Scenario: A project's policy may only tighten the owner's
    Given the owner's policy allows a width of at most 4
    When "owner" declares a policy for "pa" allowing a width of 6
    Then that policy is rejected

  @BS-6-5 @FS-296
  Scenario: A project's budget caps its jobs together
    Given the spend of two jobs in "pa" has reached the project's cap for its period
    When a third job in "pa" reaches its first call
    Then that call is not made

  @BS-6-6 @FS-297
  Scenario: A project's secrets never leave it
    Given the tool "probe-mail" in "pa" carries a credential from "pa"
    When a node in "pb" calls "probe-mail"
    Then the call is refused
    And "probe-mail" never received the credential for a call from "pb"

  @BS-6-7 @FS-298
  Scenario: A project's detail logs stay on its host
    Given "pa" declares that its detail logs live on host "h2"
    When a job in "pa" runs to completion
    Then every catalogue entry of its calls names "h2"
    And no detail log of "pa" exists on any other host
```

### 6.2 Between projects

```gherkin
@area-6.2
Feature: Between projects
  Nothing crosses between projects undeclared; what does cross is an effect, and the receiver
  learns no more than it was sent.

  @BS-6-8 @FS-299
  Scenario: No reads across projects
    When a job in "pb" declares an input from a node in "pa", and an attempt in "pb" reads the log of "pa" through the tool proxy
    Then the job is rejected at admission
    And the read is refused

  @BS-6-9 @FS-300
  Scenario Outline: An export is a gated effect under the labels
    Given the policy allows private content only within its own project
    And an artifact in "pa" is private to "p-4711"
    And it <released>
    When "pa" exports it to "pb"
    Then the export <result>

    Examples:
      | released                                   | result     |
      | has not been released by a declassify node | is refused |
      | has been released to internal by a declassify node | crosses |

  @BS-6-10 @FS-301
  Scenario: An import names what it came from, and no more
    Given "pa" has exported an artifact to "pb"
    When "pb" reads its import record and the artifact
    Then the record holds the digest and a reference to the record of "pa"
    And the artifact is readable in "pb"
    And a read from "pb" of the record of "pa" is refused

  @BS-6-11 @FS-302
  Scenario: Outside models are marked downstream
    Given the model "mo" is marked by "owner" as from outside the trust boundary
    And "n1" uses "mo", and "n2" reads the output of "n1"
    When both run to completion
    Then the outputs of "n1" and "n2" both carry the outside-provenance label
```

### 6.3 Caches per principal

```gherkin
@area-6.3
Feature: Caches per principal
  A shared prefix cache is a timing side channel; contention is not a defence, isolation is.

  @BS-6-12 @FS-303
  Scenario: A cache entry serves only its own principal
    Given "tg" has served a request with a given prefix for "p-1"
    When the same prefix is sent for "p-2"
    Then "tg" reports no hit on the entry created for "p-1"

  @BS-6-13 @FS-304
  Scenario: Cache partitioning holds under load
    Given background requests keep the test model server saturated
    When the probe of the previous scenario is repeated 1000 times
    Then no request hits an entry created for another principal
    And the run is recorded as having run under load
```

### 6.4 Placement is derived

```gherkin
@area-6.4
Feature: Placement is derived
  drome never offers a placement the labels forbid, so it never has to refuse one it chose.

  @BS-6-14 @FS-305 @FS-306
  Scenario: Escalation stays local for private work, and then asks a person
    Given "n1" reads content private to "p-4711" and declares the escalation pool "ml", served locally, and "mr", served remotely
    And the policy allows private content only on locally served models
    And "ml" fails "n1" with class "capability"
    When drome chooses what to do next
    Then no attempt of "n1" starts on "mr"
    And "n1" is blocked with exactly 1 open question, addressed to a person
```

### 6.5 Erasure and release

```gherkin
@area-6.5
Feature: Erasure and release
  A principal's payloads can be erased without rewriting the record, and drome can say what was
  ever released from their data.

  @BS-6-15 @FS-307 @FS-308 @FS-309
  Scenario: Erasure removes payloads, and leaves the record and the lineage whole
    Given jobs in "pa" have used data private to "p-4711"
    And the digests of every job-log record have been taken
    When "owner" erases "p-4711"
    Then every reference to an artifact private to "p-4711" resolves to an erasure record, not content
    And every job-log record is present with the same digest, and an erasure record is appended
    And lineage over those jobs names the same artifacts, digests and labels, each marked erased

  @BS-6-16 @FS-310
  Scenario Outline: Only the owner erases
    When "<principal>" requests the erasure of "p-4711"
    Then the request is refused
    And nothing is erased

    Examples:
      | principal |
      | sa        |
      | person-1  |

  @BS-6-17 @FS-311
  Scenario: drome says what was released from a principal's data
    Given three results were delivered, two derived from data of "p-4711", one of them through a declassify node
    When a release query for "p-4711" is made
    Then it returns exactly those two results
```

'''

i = bs.index("## Coverage\n")
bs = bs[:i] + section + bs[i:]
order, seen, seq = re.findall(r"@(BS-\d+[\w-]*)\b", bs), set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq.append(b)
mapping = {old: f"BS-{i + 1}" for i, old in enumerate(seq)}
bs = re.sub(r"BS-\d+[\w-]*\b", lambda m: mapping.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)
print("section 6 scenarios:", mapping["BS-6-1"], "to", mapping["BS-6-17"])
