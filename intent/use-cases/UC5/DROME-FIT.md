# UC5 — how drome fits

**Status: verified by the owner, 2026-09-23.** A reading by claude-opus-5, 2026-09-17. It reads the scenario in [USE-CASE-DESCRIPTION.md](USE-CASE-DESCRIPTION.md) under [ALTERNATIVE-1](../../ALTERNATIVE-1.md). Checked on 2026-09-18 against the direction chosen in [INTENT.md](../../INTENT.md), "The chosen direction"; points since overtaken are marked where they stand.

## How drome would handle it

This case combines UC2 and UC3: a research programme like UC2, on private data like UC3. What
sets it apart is that the result feeds decisions about vulnerable patients, and the problem
the pharmacist names is **trust**, not only accuracy.

```
            ┌──────────── cloud side: public material only ────────────┐
search ──► gather papers ──► convert ──► distil with citations ──► reviewed findings
            └───────────────────────────────┬──────────────────────────┘
                                            │ (reference)
            ┌──────────── local side: patient data ─▼──────────────────┐
patient data ──► split by patient ──┬──► fit current Bayesian model ─────────────┐
                                    ├──► fit candidate models ×n ────────────────┼──► compare on held-out patients ──► report
                                    └──► held-out patients ──────────────────────┘
            └──────────────────────────────────────────────────────────┘
```

Where drome's intent bears on it:

- **The literature search is this project's own method.** The search can run on cloud models,
  because it touches only public material. It follows what this project did: gather, convert,
  distil with citations, and leave every finding a draft until a person has reviewed it.
- **Patient data stays local.** As in UC3, the hospital's policy allows anything derived from
  patient data to reach only local models, and privacy labels follow lineage.
- **Code that touches patient data runs sealed.** Model-fitting code runs in execution units
  with the strongest isolation and no egress. The runtime options and the policy floor in
  [ALTERNATIVE-1](../../ALTERNATIVE-1.md) are what allow this.
- **Candidates are compared with the incumbent.** Several kinds of model are fitted in
  parallel and compared with the current Bayesian model on the same held-out patients.
  - The comparison uses deterministic measures, such as how far predicted concentrations are
    from measured ones.
  - A candidate replaces the incumbent only if it does better by a significant margin (#29).
  - Results are reported with their number of runs and against a baseline that allows for
    chance (#133, #224).
- **Language models never set the dose.** Where a deterministic model and a deterministic
  measure exist, they decide, and a language model may only explain (#30). Agents build,
  fit and evaluate models. The dose recommendation comes from a model whose behaviour has
  been measured.
- **Lineage is what trust can rest on.** A doctor asking "why this dose" can be shown:
  - which model produced it
  - what data that model was fitted on
  - how it performed on patients like this one
  - which published findings it relies on, and who reviewed them

  That answers the doctors' distrust with evidence rather than with a better score. Since
  2026-09-18 this evidence is the result's receipt, which also states what was not checked;
  see [INTENT.md](../../INTENT.md), "The chosen direction".

## What UC5 raises

- **What "agent models" means.** It could mean language-model agents that help build and
  choose pharmacokinetic models, or agent-based simulation models of the patient. The
  scenario allows both, and they are very different experiments.
- **The feedback loop is cut at the boundary.** A cloud model could write fitting code from
  the data's schema and synthetic data, as in UC3. But the errors and results from running
  that code on patient data are themselves derived from private data, so they cannot be sent
  back to the cloud model to debug the code. Either local models do the whole loop, or only
  aggregates released through an approved step cross back. ALTERNATIVE-1 now names the
  mechanism: a declassification step, either approved by a person or a deterministic transform
  the policy names, such as aggregation above a stated threshold. Whether any aggregate may
  cross, and under what protection, is still the hospital's policy question.
- **Clinical use is beyond this job.** A tool that informs doses for premature babies needs
  clinical validation and regulatory approval that no agent job can provide. This job
  produces evidence for people to judge. Nothing it produces reaches a prescribing decision
  without that.
- **Evaluation design.** Splitting by patient, not by sample; checking by gestational age and
  other subgroups where errors matter most; and possibly splitting by time, so that the
  evaluation resembles future use.
- **Governance.** Ethics approval and the hospital's data-governance rules are policies the
  hospital would declare. drome would need a policy language able to express them.
- **Local compute.** How much fitting and how many local model calls a hospital's own
  hardware can support.
