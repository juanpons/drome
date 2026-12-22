# SPDX-License-Identifier: Apache-2.0
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
sc = open(sc_p, encoding="utf-8").read()

def sub(old, new):
    global sc
    assert sc.count(old) == 1, old[:90]
    sc = sc.replace(old, new)

# The job: acceptance contract, budget, deadline, objective.
sub('''  jobSpec:
    description: >-
      One graph to run. Section 1 specifies the node only; edges, width and the job's own
      contract and budget come with areas 2 to 5.
    type: object
    additionalProperties: false
    required: [nodes]
    properties:''',
'''  jobSpec:
    description: >-
      One graph to run, with the contract that decides whether its result is accepted, and
      the budget it may spend (section 5).
    type: object
    additionalProperties: false
    required: [nodes, accepts, budget]
    properties:
      accepts:
        description: >-
          The acceptance contract: deterministic checks first, a judge on what they leave, a
          person on what the judge does not decide (FS-254). Sealed at admission (FS-255);
          only its author may amend it (FS-256).
        type: object
        additionalProperties: false
        required: [checks]
        properties:
          checks:
            type: array
            minItems: 1
            items: { $ref: "#/$defs/ref" }
          judge: { $ref: "#/$defs/ref" }
          person:
            description: Whether a person decides what the judge does not.
            type: boolean
            default: false
      budget:
        description: The job's budget, bounding all its nodes together (FS-259, FS-260).
        type: object
        additionalProperties: false
        required: [costCapUsd, deadlineSeconds]
        properties:
          costCapUsd: { type: number, exclusiveMinimum: 0 }
          deadlineSeconds: { type: integer, minimum: 1 }
      objective:
        description: >-
          What the job maximises and what it holds as limits. Required where any node leaves a
          range open (FS-263).
        type: object
        additionalProperties: false
        required: [maximise, within]
        properties:
          maximise: { enum: [checksPassed, quality, speed] }
          within:
            type: array
            items: { enum: [budget, deadline] }
            uniqueItems: true''')

# Width may be a range.
sub('''      width:
        description: >-
          How many attempts of this node run as candidates (FS-165). Above 1 the node must be
          a derivation (FS-170), must be read only by its fuse (FS-173), and may not exceed
          the policy's maximum (FS-171).
        type: integer
        minimum: 1
        default: 1''',
'''      width:
        description: >-
          How many attempts of this node run as candidates (FS-165): a number, fixed, or a
          range drome chooses within, recording why (FS-261, FS-262). Above 1 the node must be
          a derivation (FS-170), must be read only by its fuse (FS-173), and may not exceed
          the policy's maximum (FS-171).
        oneOf:
          - { type: integer, minimum: 1 }
          - type: object
            additionalProperties: false
            required: [auto, max]
            properties:
              auto: { const: true }
              max: { type: integer, minimum: 1 }
        default: 1''')

# The policy: its mode, and what each principal may do.
sub('''      questions:
        description: >-
          The default deadline and expiry action for questions whose node declares none''',
'''      mode:
        description: >-
          How a change to this policy reaches jobs already running (FS-252): follow, for
          attempts that start after it; pinned, for a job's whole run under the version it was
          admitted with. A running attempt is never changed underneath (FS-251).
        enum: [follow, pinned]
      principals:
        description: >-
          What each declarer may write and use. By default only the owner writes policies,
          tools, models and checks, and the scheduling agent writes jobs (FS-245). A job may
          use no tool its declarer may not (FS-247).
        type: array
        items:
          type: object
          additionalProperties: false
          required: [name]
          properties:
            name: { $ref: "#/$defs/name" }
            kinds:
              type: array
              items: { enum: [Job, Policy, Role, Tool, Secret, Model, Check, Template, Skill, Dataset, Schedule, Project] }
              uniqueItems: true
            tools:
              type: array
              items: { $ref: "#/$defs/ref" }
      questions:
        description: >-
          The default deadline and expiry action for questions whose node declares none''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("ok")
