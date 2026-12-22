# SPDX-License-Identifier: Apache-2.0
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
sc = open(sc_p, encoding="utf-8").read()

def sub(old, new):
    global sc
    assert sc.count(old) == 1, old[:90]
    sc = sc.replace(old, new)

sub('''      inputs:
        description: >-
          The artifacts the node may read (FS-61). Their form is area 2; see Open, 4.
        type: array
        items: { type: string }''',
'''      inputs:
        description: >-
          The outputs of other nodes this node may read (FS-61). Each names the node it
          comes from, and the type it expects, which must match that node's output contract
          (FS-128, FS-129). A node may read any earlier output of its job, not only its
          immediate producers (FS-126).
        type: array
        items:
          type: object
          additionalProperties: false
          required: [from]
          properties:
            from:
              description: The node whose output is read.
              $ref: "#/$defs/name"
            output:
              description: >-
                Which output of that node, where a node has more than one. Omitted means its
                only output. Naming one that does not exist is rejected (FS-128).
              $ref: "#/$defs/name"
            type:
              description: >-
                A JSON Schema the input must satisfy. drome checks it against the producer's
                contract at admission (FS-129).
              type: object
        uniqueItems: true
      staleness:
        description: >-
          What happens to this node when an input it read is superseded (FS-137): continue
          with its output published and marked stale, discard its output, or re-derive it
          against the replacement. An effect that has already acted is never re-derived
          (FS-139).
        enum: [continue, discard, re-derive]
      carriesOut:
        description: >-
          For a program effect node: the node whose proposed action it carries out (FS-142).
          The proposal must match the digest recorded when it was proposed (FS-143).
        $ref: "#/$defs/name"''')

sub('''      - if: { properties: { executes: { const: program } } }
        then:
          required: [program]
          not:
            anyOf:
              - { required: [model] }
              - { required: [proposes] }''',
'''      - if: { properties: { executes: { const: program } } }
        then:
          required: [program]
          not:
            anyOf:
              - { required: [model] }
              - { required: [proposes] }
      - if: { required: [carriesOut] }
        then:
          properties:
            executes: { const: program }
            touches: { const: effect }
          required: [touches]''')

sub("# 4. How an artifact is referenced (a node's inputs) is area 2. Until then it is a string.",
    "# 4. What a reference looks like, once drome has minted one, is open: opaque, or structured\n#    as job, node, attempt and output. A declaration names a node, never a reference.")
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)
print("ok")
