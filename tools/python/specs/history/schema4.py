# SPDX-License-Identifier: Apache-2.0
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
sc = open(sc_p, encoding="utf-8").read()

def sub(old, new):
    global sc
    assert sc.count(old) == 1, old[:90]
    sc = sc.replace(old, new)

sub('''      source:
        description: >-
          The labels a result from this tool carries''',
'''      riskClass:
        description: >-
          The risk class of this tool's act, such as delete, spend or send-outside. A question
          about an act in a class the policy reserves for a person goes to a person alone
          (FS-212).
        $ref: "#/$defs/name"
      source:
        description: >-
          The labels a result from this tool carries''')

sub('''      maxWidth:
''',
'''      reservedForPerson:
        description: >-
          The risk classes whose questions are offered to a person and nobody else (FS-212,
          FS-213).
        type: array
        items: { $ref: "#/$defs/name" }
        uniqueItems: true
      maxWidth:
''')

sub('''      width:
        description: >-''',
'''      grows:
        description: >-
          What this node may add to the graph while it runs (FS-222). Omitted, it may add
          nothing. Every node it creates is admitted like a declared one (FS-223), reads only
          nodes that exist (FS-224), has no more authority than it (FS-227) and counts against
          these caps (FS-225).
        type: object
        additionalProperties: false
        required: [maxNodes, maxDepth]
        properties:
          maxNodes: { type: integer, minimum: 1 }
          maxDepth:
            description: Depth is the owner's plus one, and durable (FS-226).
            type: integer
            minimum: 1
      questions:
        description: >-
          How this node's questions expire (FS-218, FS-219). An approval that expires is
          denied whatever is declared here (FS-220).
        type: object
        additionalProperties: false
        required: [deadlineSeconds, onExpiry]
        properties:
          deadlineSeconds: { type: integer, minimum: 1 }
          onExpiry:
            enum: [fail, default, cancelSubgraph]
          default:
            description: The answer taken when onExpiry is default.
        allOf:
          - if:
              properties: { onExpiry: { const: default } }
              required: [onExpiry]
            then: { required: [default] }
      resolver:
        description: >-
          The resolver task offered this node's questions first (FS-210). It must differ from
          the node in model, instructions or granted tools (FS-211).
        type: object
        additionalProperties: false
        required: [model]
        properties:
          model: { $ref: "#/$defs/ref" }
          instructions: { type: string }
          tools:
            type: array
            items: { $ref: "#/$defs/ref" }
      width:
        description: >-''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("ok")
