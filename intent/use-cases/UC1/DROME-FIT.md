# UC1 — how drome fits

**Status: verified by the owner, 2026-09-23.** A reading by claude-opus-5, 2026-09-17. It reads the scenario in [USE-CASE-DESCRIPTION.md](USE-CASE-DESCRIPTION.md) under [ALTERNATIVE-1](../../ALTERNATIVE-1.md). Checked on 2026-09-18 against the direction chosen in [INTENT.md](../../INTENT.md), "The chosen direction"; points since overtaken are marked where they stand.

## How drome would handle it

The deliverables are a fine-tuned model, an MCP server, a set of skills, and the evidence that
they work. drome does not run inside the product. It runs the job that produces those
deliverables and keeps the lineage of how they were produced.

A scheduling agent declares the job. One possible shape:

```
sources ──► ingest ──┬──► extract procedures ──► write skills ×n ──► fuse ─────────┐
                     ├──► extract config model ──► design MCP ──► build MCP ──────┤
                     └──► build dataset ×n ──► fuse ──► fine-tune ──► evaluate ───┤
test plans ─────────────► derive acceptance checks ───────────────────────────────┴──► verify on test rig ──► [effect] release
incidents ──────────────► held-out cases ──► (feeds evaluate and verify)
```

Where drome's intent bears on it:

- **Nothing leaves unless intended.** Internal R&D documents and incidents are confidential.
  The base policy means nothing leaves drome unless a task intends to send it. The owner's
  policy for company A can go further and allow these sources only to local or LAN models
  (#40, #109).
- **Lineage from source to behaviour.** Each training example, skill and MCP operation
  records the manual section, incident or R&D document it came from, and at which version
  (#19). When a manual changes, drome can say which examples, skills and model versions are
  now stale.
- **Many attempts where the answers vary.** Writing skills and generating training data are
  derivation tasks. Several attempts can run and be fused, with deterministic checks first,
  such as schema validity or a procedure's steps matching the manual, and a judge only
  after them (#8, #30).
- **Checks come from the test plans.** Test plans become executable acceptance checks, and
  the checks are tested for false positives before they are trusted (#125, #199).
- **Incidents measure against reality.** Incidents are held out from training and used as
  evaluation cases, so the model and skills are measured against what actually went wrong in
  the field (#197).
- **Touching the product is an effect.** Configuring a real product, even on a test rig, is
  an effect task. It runs once, behind a gate, with its compensating action declared.
  Backup and restore is its own natural compensation (#218).
  Acceptance re-reads the product's actual state, never the model's report of it (#190).
- **An MCP server reachable from outside is an attack surface.** The job includes security
  tasks for it: the checks the multi-agent security literature proposes (#226–#228), and
  tests with a deliberately hostile caller.
- **Improvement over time.** New incidents from the field can feed a later run of the same
  job, which is the feedback path drome sets out to provide (#35, #205).

## What UC1 raises

- **Fine-tuning as a node.** Training is a derivation that needs GPUs and runs for hours.
  ALTERNATIVE-1 now makes it a `program` node whose GPUs, run time and checkpoints are declared
  as runtime options, not a separate kind. Still open: whether drome's runtime runs the
  training itself, or a node hands it to a training service and records the result.
- **The test rig.** A real device, an emulator, or both. An emulator would let
  configuration attempts be derivations; the real device keeps them effects.
- **Confidentiality classes.** Incidents may contain customer data. Policy must be able to
  classify sources more finely than "internal", and training data must respect those
  classes. ALTERNATIVE-1's "Data labels" now provides for this: a private label names its
  principal, sources are labelled by declaration on the way in, and an `evaluation-only`
  label keeps the held-out incidents out of any training set. Which labels company A needs is
  still its own choice.
- **What is shipped.** The model, MCP server and skills leave drome as the job's release
  effect. Since 2026-09-18 their provenance does ship with them, as the release artifact's
  receipt; see [INTENT.md](../../INTENT.md), "The chosen direction". The test plans become the
  job's sealed acceptance contract.
- **Who declares the job.** Company A's engineers, a scheduling agent working with them, or a
  template drome offers for "fine-tune a product assistant".
- **Where drome's responsibility ends.** How the model runs inside the product, and how its
  MCP server is secured in the field, belong to company A. drome can test both, but it does
  not operate them.
