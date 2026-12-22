# SPDX-License-Identifier: Apache-2.0
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
sc = open(sc_p, encoding="utf-8").read()

def sub(old, new):
    global sc
    assert sc.count(old) == 1, old[:90]
    sc = sc.replace(old, new)

sub('''  - if: { properties: { kind: { const: Schedule } } }
    then: { properties: { spec: { $ref: "#/$defs/scheduleSpec" } } }''',
'''  - if: { properties: { kind: { const: Schedule } } }
    then: { properties: { spec: { $ref: "#/$defs/scheduleSpec" } } }
  - if: { properties: { kind: { const: Project } } }
    then: { properties: { spec: { $ref: "#/$defs/projectSpec" } } }''')

sub('''      version:
        description: >-
          Objects are versioned and never edited in place; a change publishes a new version
          (ALTERNATIVE-1, "What every kind shares").
        type: integer
        minimum: 1''',
'''      version:
        description: >-
          Objects are versioned and never edited in place; a change publishes a new version
          (ALTERNATIVE-1, "What every kind shares").
        type: integer
        minimum: 1
      project:
        description: >-
          The project the object belongs to; every object belongs to exactly one, and names
          are unique within it (FS-292). Omitted, the declarer's default project. "shared"
          holds objects every project reads and none changes (FS-293).
        $ref: "#/$defs/name"''')

sub('''  # ---------------------------------------------------------------------------------------
  # Schedule
''', '''  # ---------------------------------------------------------------------------------------
  # Project

  projectSpec:
    description: >-
      The unit of ownership (section 6). A soft boundary within one drome; a hard boundary is a
      separate drome, and nothing here declares it.
    type: object
    additionalProperties: false
    required: [members]
    properties:
      members:
        description: Who may declare in this project, and which kinds (FS-294).
        type: array
        minItems: 1
        items:
          type: object
          additionalProperties: false
          required: [principal, kinds]
          properties:
            principal: { $ref: "#/$defs/name" }
            kinds:
              type: array
              items: { enum: [Job, Policy, Role, Tool, Secret, Model, Check, Template, Skill, Dataset, Schedule, Project] }
              uniqueItems: true
      policy:
        description: The project's policy, which may only tighten the owner's (FS-295).
        $ref: "#/$defs/ref"
      budget:
        description: A cap on the project's spend per period, across all its jobs (FS-296).
        type: object
        additionalProperties: false
        required: [perPeriodUsd, periodSeconds]
        properties:
          perPeriodUsd: { type: number, exclusiveMinimum: 0 }
          periodSeconds: { type: integer, minimum: 1 }
      storage:
        description: Where the project's execution detail lives (FS-298).
        type: object
        additionalProperties: false
        properties:
          detailLogsHost: { type: string, minLength: 1 }

  # ---------------------------------------------------------------------------------------
  # Schedule
''')

outside = '''      outside:
        description: >-
          Marked by the owner as from outside the trust boundary. Outputs of attempts that use
          it, and everything derived from them, carry an outside-provenance label (FS-302).
        type: boolean
        default: false
'''
sub('''      contextWindow:''', outside + '''      contextWindow:''')
sub('''      riskClass:''', outside + '''      riskClass:''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("ok")
