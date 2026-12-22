# SPDX-License-Identifier: Apache-2.0
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
sc = open(sc_p, encoding="utf-8").read()

def sub(old, new):
    global sc
    assert sc.count(old) == 1, old[:90]
    sc = sc.replace(old, new)

sub('''  - if: { properties: { kind: { const: Dataset } } }
    then: { properties: { spec: { $ref: "#/$defs/datasetSpec" } } }''',
'''  - if: { properties: { kind: { const: Dataset } } }
    then: { properties: { spec: { $ref: "#/$defs/datasetSpec" } } }
  - if: { properties: { kind: { const: Check } } }
    then: { properties: { spec: { $ref: "#/$defs/checkSpec" } } }''')

sub('''  # ---------------------------------------------------------------------------------------
  # Model''',
'''  # ---------------------------------------------------------------------------------------
  # Check

  checkSpec:
    description: >-
      A reusable check, used in an output contract or in a fuse. What it measures of itself is
      what decides where it may be used (FS-184 to FS-187).
    type: object
    additionalProperties: false
    required: [runs]
    properties:
      runs:
        description: How the check is run. A program, in its own execution unit, outside the producer.
        type: object
        additionalProperties: false
        required: [image, command]
        properties:
          image: { type: string, minLength: 1 }
          command:
            type: array
            minItems: 1
            items: { type: string }
      falsePositiveRate:
        description: >-
          The measured share of wrong work this check passes. A check without one is
          unvalidated and cannot be a fuse's only deterministic check (FS-186).
        type: number
        minimum: 0
        maximum: 1
      validatedCandidates:
        description: >-
          The number of candidates the check was validated for. A fuse may not use it above
          that number (FS-185).
        type: integer
        minimum: 1
      flagged:
        description: >-
          Set when the check has been found to pass wrong work. A flagged check is refused
          until a new version is registered (FS-187).
        type: boolean
        default: false

  # ---------------------------------------------------------------------------------------
  # Model''')

sub('''      loopThreshold:''',
'''      maxWidth:
        description: The greatest width any node under this policy may declare (FS-169).
        type: integer
        minimum: 1
      candidateRetentionSeconds:
        description: >-
          How long a candidate a fuse did not emit stays readable (FS-189, FS-190).
        type: integer
        minimum: 0
      loopThreshold:''')

sub('''      graphRole:
        description: >-
          work; check — judges another output and emits a verdict with evidence (FS-85); or
          declassify — lowers labels, under approval, and is an effect (FS-163, FS-164).
          fuse is added with area 3.
        enum: [work, check, declassify]''',
'''      graphRole:
        description: >-
          work; check — judges another output and emits a verdict with evidence (FS-85); or
          declassify — lowers labels, under approval, and is an effect (FS-163, FS-164); or
          fuse — takes the candidates of a fanned-out node and emits one output (FS-174 to
          FS-183).
        enum: [work, check, declassify, fuse]''')

sub('''      inputs:''',
'''      width:
        description: >-
          How many attempts of this node run as candidates (FS-165). Above 1 the node must be
          a derivation (FS-168), must be read only by its fuse (FS-171), and may not exceed
          the policy's maximum (FS-169).
        type: integer
        minimum: 1
        default: 1
      fuse:
        description: For a fuse node: what it fuses, how, and with which checks.
        type: object
        additionalProperties: false
        required: [of, mode]
        properties:
          of:
            description: The fanned-out node whose candidates this fuse reads.
            $ref: "#/$defs/name"
          mode:
            description: >-
              select emits one candidate unchanged; synthesise emits a new artifact drawn from
              them (FS-181).
            enum: [select, synthesise]
          checks:
            description: >-
              The deterministic checks, run on every candidate before any judge (FS-176), in
              the order declared.
            type: array
            items: { $ref: "#/$defs/ref" }
            uniqueItems: true
          judge:
            description: >-
              The model that ranks what the checks leave (FS-179). Omitted, the checks must
              decide alone.
            $ref: "#/$defs/ref"
      inputs:''')

sub('''      - if: { required: [declassifyTo] }''',
'''      - if: { required: [fuse] }
        then:
          properties: { graphRole: { const: fuse } }
          required: [graphRole]
      - if:
          properties: { graphRole: { const: fuse } }
          required: [graphRole]
        then: { required: [fuse] }
      - if: { required: [declassifyTo] }''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("ok")
