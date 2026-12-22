# SPDX-License-Identifier: Apache-2.0
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
sc = open(sc_p, encoding="utf-8").read()

def sub(old, new):
    global sc
    assert sc.count(old) == 1, old[:90]
    sc = sc.replace(old, new)

# Dataset spec: a declared source's labels.
sub('''  - if: { properties: { kind: { const: Secret } } }
    then: { properties: { spec: { $ref: "#/$defs/secretSpec" } } }''',
'''  - if: { properties: { kind: { const: Secret } } }
    then: { properties: { spec: { $ref: "#/$defs/secretSpec" } } }
  - if: { properties: { kind: { const: Dataset } } }
    then: { properties: { spec: { $ref: "#/$defs/datasetSpec" } } }''')

sub('''  # ---------------------------------------------------------------------------------------
  # Model''',
'''  # ---------------------------------------------------------------------------------------
  # Labels

  labels:
    description: >-
      The three dimensions of ALTERNATIVE-1, "Data labels". Everything drome stores carries
      all three (FS-150). An output's are computed from what its attempt read (FS-153), never
      declared on it.
    type: object
    additionalProperties: false
    properties:
      confidentiality:
        description: Where content may go. A private label names its principal.
        type: object
        additionalProperties: false
        required: [level]
        properties:
          level: { enum: [public, internal, private] }
          principal:
            description: Required of private content; the customer, patient or dataset it belongs to.
            $ref: "#/$defs/name"
        allOf:
          - if: { properties: { level: { const: private } } }
            then: { required: [principal] }
      use:
        description: >-
          What content may be used for. evaluation-only is readable by check nodes alone
          (FS-161); the owner may name others.
        type: array
        items: { type: string, minLength: 1 }
        uniqueItems: true
      integrity:
        description: >-
          What content may steer. Untrusted content cannot authorise an act without approval
          (FS-162).
        enum: [trusted, untrusted]

  # ---------------------------------------------------------------------------------------
  # Dataset

  datasetSpec:
    description: >-
      A declared source of artifacts. Section 2 specifies only the labels its artifacts arrive
      with (FS-151); what a dataset holds and how it is versioned is area 6.
    type: object
    additionalProperties: false
    properties:
      labels:
        description: >-
          The labels artifacts from this source carry. Omitted, or with a dimension omitted,
          the most restrictive applies (FS-152).
        $ref: "#/$defs/labels"

  # ---------------------------------------------------------------------------------------
  # Model''')

# Tool gains its source's integrity; Policy gains what labels bind.
sub('''      credential:
        description: >-''',
'''      source:
        description: >-
          The labels a result from this tool carries, which the reading attempt inherits
          (FS-154). Omitted means untrusted, as anything unlabelled is (FS-152).
        $ref: "#/$defs/labels"
      credential:
        description: >-''')

sub('''      recovery:
        description: The most any node under this policy may declare (FS-116).''',
'''      placement:
        description: >-
          What labels bind: which models and tools may receive content of a given
          confidentiality (FS-157, FS-159), checked at admission and again on every call
          (FS-160).
        type: array
        items:
          type: object
          additionalProperties: false
          required: [confidentiality]
          properties:
            confidentiality: { enum: [public, internal, private] }
            models:
              description: The models content of this confidentiality may be sent to.
              type: array
              items: { $ref: "#/$defs/ref" }
            tools:
              description: The tools it may be sent to.
              type: array
              items: { $ref: "#/$defs/ref" }
      useRestrictions:
        description: >-
          The use restrictions this policy names, which unlabelled data receives (FS-152).
        type: array
        items: { type: string, minLength: 1 }
        uniqueItems: true
      recovery:
        description: The most any node under this policy may declare (FS-116).''')

# A declassify node.
sub("      graphRole:\n        description: >-\n          work, or check — judges another output and emits a verdict with evidence (FS-87).\n          fuse is added with area 3.\n        enum: [work, check]",
    "      graphRole:\n        description: >-\n          work; check — judges another output and emits a verdict with evidence (FS-85); or\n          declassify — lowers labels, under approval, and is an effect (FS-163, FS-164).\n          fuse is added with area 3.\n        enum: [work, check, declassify]")

sub('''      output:
        $ref: "#/$defs/outputContract"''',
'''      output:
        $ref: "#/$defs/outputContract"
      declassifyTo:
        description: >-
          For a declassify node: the labels its output carries once approved (FS-163). No
          other node may state its output's labels (FS-155).
        $ref: "#/$defs/labels"''')

sub('''      - if: { required: [carriesOut] }''',
'''      - if: { required: [declassifyTo] }
        then:
          properties: { graphRole: { const: declassify } }
          required: [graphRole]
      - if: { properties: { graphRole: { const: declassify } } }
        then: { required: [declassifyTo] }
      - if: { required: [carriesOut] }''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("ok")
