# UC6 — how drome fits

**Status: verified by the owner, 2026-09-23.** A reading by claude-opus-5, 2026-09-17. It reads the scenario in [USE-CASE-DESCRIPTION.md](USE-CASE-DESCRIPTION.md) under [ALTERNATIVE-1](../../ALTERNATIVE-1.md). Checked on 2026-09-18 against the direction chosen in [INTENT.md](../../INTENT.md), "The chosen direction"; points since overtaken are marked where they stand.

## How drome would handle it

UC6 is the first use case that **recurs**. Once the job is declared, it runs every Monday
with nobody watching, and a person hears from it only when something significant has
changed. That is drome's default: tasks run without human attention, and a person is involved
only when needed.

Each Monday's run has this shape:

```
spec ──► search ─┬─► vendor × region ×n ──► extract offers ──► check ──► fuse ──┐
                 └─► …                                                          ├──► normalise ──► append to history
                                                                                │                         │
                                   last week's history (reference) ─────────────┴──► compare ──► significant? ──► [effect] email
```

Where drome's intent bears on it:

- **Declared once, run weekly.** The schedule belongs in the declaration, like a Kubernetes
  `CronJob`. Each Monday's run is a job of its own, with its own lineage, and all runs share
  one history.
- **Every price is a sample with its source.** Web search and extraction give different
  results on different attempts. Several attempts per vendor and region can be fused, and
  agreement between them is part of the evidence (#106). Every recorded price keeps:
  - the page or source it came from, and when it was read
  - the currency, and whether tax is included
  - the configuration it was quoted for
- **Deterministic checks before any judgment.** A price must parse, carry a currency, and
  come from a configuration that matches the specification, before any model judges it
  (#8, #30). Matching a vendor's configuration to the specification is the hard part, and a
  near-match is recorded as one, not as a match.
- **Normalised for comparison.** Currency, tax and configuration differences are normalised
  in a separate, deterministic step, so the raw observation and the comparable figure are
  both kept.
- **The history is append-only.** Observations are never rewritten. A correction is a new
  observation that supersedes the old one (#179). Trend analysis reads the history by
  reference, as its own downstream job.
- **The email is an effect.** It is sent at most once per run, even if the run is
  re-derived; see [Derivation and effect tasks](/context/derivation-and-effect-tasks.md). What counts as significant is declared, not left to a model's
  impression.
- **No data is not the same as no change.** If a vendor's page could not be read this week,
  the run says so. A missing observation is never reported as a stable price.
- **The web is untrusted input.** Page content can carry instructions aimed at the agent.
  Extracted prices keep a label showing they came from outside the trust boundary, and
  nothing on a page can change what the job does (#227, #233).
- **Outbound data is intended, and still limited.** Searching the web is outbound by design,
  so the base policy allows it. The owner's policy can still limit what the queries reveal,
  for example the company's name or the quantities it plans to buy.

## What UC6 raises

- **Schedules in the declaration.** When this reading was written,
  [ALTERNATIVE-1](../../ALTERNATIVE-1.md) covered jobs but not jobs that recur. It now proposes
  a Schedule kind, under "Schedules and triggers": each firing is a new job, overlapping and
  missed runs follow declared rules, and a missed run is recorded, never silent.
- **Running with no scheduling agent present.** On a Monday morning no agent is there to
  declare anything. The recurring job has to be complete in itself, including what to do when
  something fails.
- **Where published prices exist.** Many server vendors sell configured-to-order systems at
  quoted prices and publish few list prices. The job may have to rely on resellers,
  distributors or paid data sources. Which sources are acceptable is the engineer's choice
  and should be declared.
- **Terms of use.** Sites may restrict automated access. The job has to respect that, and
  drome never bypasses bot detection.
- **Secrets.** Sending email, and perhaps reaching paid data sources, needs credentials. How
  drome holds secrets, and keeps them out of model context and lineage, is now proposed in
  ALTERNATIVE-1, "Identity and secrets". Which store holds them is still open.
- **History as a lasting data product.** The history outlives any single run and is meant to
  be queried. It could live in drome's own store or in a database the engineer owns.
- **Anticipating needs.** Forecasting from the history is a separate kind of task, and a
  forecast is itself a sample. It should be reported with its uncertainty, and checked
  against the prices that actually follow.
