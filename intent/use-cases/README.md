# drome — use cases

Scenarios that test drome's intent against concrete work. **A use case tests the intent. It
does not add requirements until the owner says so.**

Each use case has its own folder with two files:

- **`USE-CASE-DESCRIPTION.md`** — the owner's scenario, as stated.
- **`DROME-FIT.md`** — one reading of how drome would handle it, under
  [ALTERNATIVE-1](../ALTERNATIVE-1.md), and the questions the case raises. Written by an agent
  and verified by the owner on 2026-09-23. ALTERNATIVE-1 is now the spine of the direction chosen
  on 2026-09-18 (see [INTENT.md](../INTENT.md)), so the readings still apply; each was checked
  against that direction the same day, and points since overtaken are marked where they stand.
  Each alternative also has its own section on the seven cases. UC7 was replaced on 2026-11-06,
  and its new reading verified by the owner the same day; the alternatives' UC7 sections read
  the first UC7, drome 1.0 building drome 2.0.

**Later, in the test phase.** Where it is possible, these use cases will be run for real,
under stated assumptions — for example a simulated product, synthetic private data or a
public substitute for a dataset. The assumptions for each run will be recorded with it: what
the run submits under `test/use-cases/<UC>/`, and what it showed in a dated note under
`<UC>/runs/` (decided 2026-09-23; [code/PLAN.md](/code/PLAN.md), "A use-case run is a fixture
and a note").

| Case | Scenario | What it mainly tests |
|---|---|---|
| [UC1](UC1/USE-CASE-DESCRIPTION.md) | A product's own local model, with an MCP and skills | Building and verifying a product assistant; effects on a real device |
| [UC2](UC2/USE-CASE-DESCRIPTION.md) | Research on self-learning ternary models | drome as a research instrument; training inside the loop |
| [UC3](UC3/USE-CASE-DESCRIPTION.md) | A law firm: remote models write templates, local models fill them | Splitting a job at the trust boundary; privacy labels that follow lineage |
| [UC4](UC4/USE-CASE-DESCRIPTION.md) | A hackathon: a game for placing firefighters, and a model that learns from it | Work under a deadline and a hard cap; validating a simulator against reality |
| [UC5](UC5/USE-CASE-DESCRIPTION.md) | Dosing for premature babies: better pharmacokinetic models from private data | Research on private data; evidence that earns trust in a safety-critical setting |
| [UC6](UC6/USE-CASE-DESCRIPTION.md) | Weekly server prices across US, EU and JP, with alerts and history | Recurring jobs with nobody watching; web data as untrusted samples; an append-only history |
| [UC7](UC7/USE-CASE-DESCRIPTION.md) | drome builds agora as a standalone tool, end to end | drome running this project's method itself; checks the job cannot write for itself |
