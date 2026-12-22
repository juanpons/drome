# UC2 — how drome fits

**Status: verified by the owner, 2026-09-23.** A reading by claude-opus-5, 2026-09-17. It reads the scenario in [USE-CASE-DESCRIPTION.md](USE-CASE-DESCRIPTION.md) under [ALTERNATIVE-1](../../ALTERNATIVE-1.md). Checked on 2026-09-18 against the direction chosen in [INTENT.md](../../INTENT.md), "The chosen direction"; points since overtaken are marked where they stand.

## How drome would handle it

This case differs from UC1 in two ways. The model being trained is also the model that does
the work, and the deliverable is a set of **findings**, not a product. drome is the research
instrument. The researcher, or a scheduling agent working with her, declares the experiments,
and drome runs them and keeps the record.

The experiment is itself a growing graph. Each session produces findings, a fine-tune turns
them into the next model version, and that version runs the next session:

```
model v0 ──► session 1 ──► select findings ──► fine-tune ──► model v1 ──► session 2 ──► …
                                  │                              │
                                  └──────────── evaluate ◄───────┘   (every version, fixed held-out set)
```

Each possibility under test is one such chain. The possibilities are declared side by side
and run in parallel, as redundancy with a purpose. They could differ in:

- when to update: during the session or after it
- what counts as a significant finding, and who selects it
- whether bad findings are kept as negative examples
- how updates respect the ternary constraint

Where drome's intent bears on it:

- **Lineage is the research record.** Every result traces to its declaration, its data, the
  model version, the seed and the serving configuration (#57). Every model version traces to
  the findings it was fine-tuned on. That is what makes the paper's claims checkable and the
  runs reproducible as samples, even though they cannot be replayed exactly.
- **Good and bad findings are both kept.** drome's traces keep failed attempts and the
  feedback each attempt received, not only successes (#205). That matches the researcher's
  "good or bad".
- **Fair comparisons.** Possibilities are compared at equal spend, with every call and sample
  counted (#200). Results are reported with their number of runs, not as a single success
  (#224), and against a baseline that allows for chance (#133).
- **Guarding each update.** A new model version replaces the previous one in a chain only if
  it does better on the same held-out cases by a significant margin (#29). Otherwise the
  chain records the regression, which is itself a finding. Forgetting is measured on a fixed
  set that every version faces.
- **Automated evolution under limits.** A self-improving loop runs against an automated
  evaluator, keeps every variant with its lineage, and runs within time, storage and network
  limits it cannot edit (#206).
- **The paper as a derivation.** Drafting runs as a task that cites the results store, the
  way `context/` cites `raw/`. A deterministic check confirms that every number in the draft
  matches a recorded result before any judge reads it (#30). Submitting the paper is an
  effect, and a person makes it.
- **Cost reporting.** Like the Navier–Stokes run, the job reports tokens, compute and
  wall-clock time per chain and per possibility (#216).

## What UC2 raises

- **Training inside the loop.** UC1 asked whether drome runs fine-tuning. Here fine-tuning
  happens every session, so the question becomes central. The update is part of the
  experiment, and its cost sets the pace. ALTERNATIVE-1 now makes training a `program` node
  with its GPUs, run time and checkpoints declared as runtime options; whether drome's runtime
  runs it or hands it to a training service is still open.
- **Custom models.** Ternary models need their own kernels and serving support. drome's
  mixed inference (#40) would have to include a research model the researcher builds, not
  just served models, and serving configuration matters to the results (#57).
- **Who selects the findings.** A person, a judge model, a deterministic rule, or the model
  itself. Each option is a possibility to test, and each is a different experiment.
- **A thin corpus.** Nothing in `raw/` covers ternary or other low-bit models. The corpus
  covers self-improvement mainly at the level of the harness, not of the weights; see
  [No path back into the harness or the models](/context/problems/no-feedback-to-models.md).
  The researcher's literature review would start by extending the corpus. The gathering and
  distillation this project did with an agent, session by session, would be a natural first
  drome job.
- **The researcher's method.** This project's process — context, then intent, then specs,
  with review stamps — is itself a research method. Whether drome should offer it as a
  template is open.
