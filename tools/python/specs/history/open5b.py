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

bs = sub(bs, '''  Scenario: Three surfaces, one job
    Given a manifest for the job "j1"
    When it is submitted through the MCP server, the CLI and the Python library in turn
    Then the three admitted declarations have the same digest''',
'''  Scenario: Two surfaces, one job
    Given a manifest for the job "j1"
    When it is submitted through the MCP server and through the CLI in turn
    Then the two admitted declarations have the same digest''')
bs = sub(bs, '''    When the result of "j1" is fetched through the MCP server, the CLI and the Python library''',
             '''    When the result of "j1" is fetched through the MCP server and through the CLI''')

bs = sub(bs, '''    Examples:
      | mode   | version  |
      | follow | new      |
      | pinned | admitted |''',
'''    Examples:
      | mode   | version  |
      | follow | new      |
      | pinned | admitted |
      | none   | new      |''')
bs = bs.replace('''  Scenario Outline: A policy says how its changes reach running jobs
    Given the policy of "j1" is in "<mode>" mode''',
'''  Scenario Outline: A policy says how its changes reach running jobs, and follows by default
    Given the policy of "j1" is in "<mode>" mode''')
bs = re.sub(r"(  @BS-\d+ @FS-\d+)(\n  Scenario Outline: A policy says how its changes reach running jobs, and follows by default)",
            lambda m: m.group(1) + " @FS-253" + m.group(2), bs)

bs = after(bs, "A job stops at its deadline", '''  @BS-5-18b @FS-262 @FS-263
  Scenario: A job out of budget is abandoned, and returns its best sample marked not accepted
    Given "j1" has published candidates, none of which passes its acceptance contract
    When the budget of "j1" is exhausted
    Then "j1" is recorded abandoned, naming its budget
    And the delivered artifact is the best-ranked candidate
    And its receipt says not accepted, lists the checks it failed, and gives the spend''')

bs = after(bs, "A range is chosen within, a value is kept, and the choice is recorded", '''  @BS-5-19b @FS-266
  Scenario: With no history, a range takes its cheapest value
    Given "n1" is of a task class with no recorded history and declares "width: auto, max: 5"
    When "j1" runs
    Then the width of "n1" is 1
    And its record names the rule "no history: cheapest"''')

schedules = '''### 5.8 Schedules

```gherkin
@area-5.8
Feature: Schedules
  A schedule is another way of submitting; each firing is a job of its own, and a run that did
  not happen is on record.

  Background:
    Given the schedule "s1" fires a job every Monday at 07:00 in the time zone "UTC"

  @BS-5-34 @FS-283
  Scenario: Each firing is a new job
    Given version 2 of "probe-reads" is published between two firings of "s1"
    When "s1" fires twice
    Then there are 2 jobs with separate logs
    And the second resolved "probe-reads" to version 2

  @BS-5-35 @FS-284
  Scenario Outline: A time is never implied
    When "owner" declares a schedule firing every Monday at 07:00 <zone>
    Then the schedule is <result>

    Examples:
      | zone                  | result   |
      | with no time zone     | rejected |
      | in the time zone "UTC" | admitted |

  @BS-5-36 @FS-285
  Scenario Outline: Overlapping runs are handled as declared
    Given "s1" declares the overlap policy "<overlap>"
    And the previous run of "s1" is still going when the next firing is due
    When the next firing is due
    Then <result>

    Examples:
      | overlap | result                                                  |
      | skip    | the new run is skipped                                  |
      | queue   | the new run starts after the previous one ends          |
      | replace | the new run starts and the previous one is cancelled    |
      | none    | the new run is skipped                                  |

  @BS-5-37 @FS-286 @FS-287
  Scenario Outline: Missed firings run once within the window, and are recorded
    Given "s1" declares a missed-firing window of 24 hours
    And drome is stopped across 3 firings of "s1"
    When drome is restarted <when>
    Then <runs> run of "s1" starts
    And every firing that did not run is recorded as missed, with why

    Examples:
      | when                                 | runs    |
      | 2 hours after the latest firing      | exactly 1 |
      | 30 hours after the latest firing     | no      |

  @BS-5-38 @FS-288
  Scenario: A schedule spends within its period
    Given the period cap of "s1" is reached after 2 runs
    When "s1" fires a third time in the same period
    Then no job is admitted for that firing
    And the firing is recorded as skipped for budget

  @BS-5-39 @FS-289
  Scenario: An agent's schedule waits for a person
    Given the schedule "s2" is declared by "sa"
    When its first due time passes
    Then "s2" has not fired
    And after "person-1" approves it, "s2" fires at its next due time

  @BS-5-40 @FS-290
  Scenario: Suspending a schedule takes effect at once
    Given a run of "s1" is going
    When "owner" suspends "s1"
    Then no firing of "s1" is admitted afterwards
    And the running job completes
```

'''
i = bs.index("## Coverage\n")
bs = bs[:i] + schedules + bs[i:]

order, seen, seq = re.findall(r"@(BS-\d+[\w-]*)\b", bs), set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq.append(b)
mapping = {old: f"BS-{i + 1}" for i, old in enumerate(seq)}
bs = re.sub(r"BS-\d+[\w-]*\b", lambda m: mapping.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)

sc = open(sc_p, encoding="utf-8").read()
sc = sub(sc, '''  - if: { properties: { kind: { const: Check } } }
    then: { properties: { spec: { $ref: "#/$defs/checkSpec" } } }''',
'''  - if: { properties: { kind: { const: Check } } }
    then: { properties: { spec: { $ref: "#/$defs/checkSpec" } } }
  - if: { properties: { kind: { const: Schedule } } }
    then: { properties: { spec: { $ref: "#/$defs/scheduleSpec" } } }''')
sc = sub(sc, '''  # ---------------------------------------------------------------------------------------
  # Job
''', '''  # ---------------------------------------------------------------------------------------
  # Schedule

  scheduleSpec:
    description: >-
      Another way of submitting: each firing admits a new job (FS-283). Time and manual
      triggers only for now; event triggers and templates are not yet specified.
    type: object
    additionalProperties: false
    required: [trigger, job, budget]
    properties:
      trigger:
        type: object
        additionalProperties: false
        properties:
          cron: { type: string, minLength: 1 }
          timeZone:
            description: Required with cron; a time is never implied (FS-284).
            type: string
            minLength: 1
          manual: { type: boolean }
        allOf:
          - if: { required: [cron] }
            then: { required: [timeZone] }
        anyOf:
          - required: [cron]
          - required: [manual]
      job:
        description: The job each firing admits, declared inline.
        $ref: "#/$defs/jobSpec"
      overlap:
        description: When a firing is due while the previous run goes on (FS-285).
        enum: [skip, queue, replace]
        default: skip
      missed:
        description: What to do about firings missed while drome was down (FS-286).
        type: object
        additionalProperties: false
        properties:
          runLatest: { type: boolean, default: true }
          withinSeconds: { type: integer, minimum: 1, default: 86400 }
      budget:
        description: A cap per period, across its runs (FS-288); each run has its job's own budget.
        type: object
        additionalProperties: false
        required: [perPeriodUsd, periodSeconds]
        properties:
          perPeriodUsd: { type: number, exclusiveMinimum: 0 }
          periodSeconds: { type: integer, minimum: 1 }

  # ---------------------------------------------------------------------------------------
  # Job
''')
sc = sub(sc, '''        enum: [follow, pinned]
      principals:''', '''        enum: [follow, pinned]
        default: follow
      principals:''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("ok")
