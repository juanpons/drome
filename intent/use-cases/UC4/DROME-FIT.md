# UC4 — how drome fits

**Status: verified by the owner, 2026-09-23.** A reading by claude-opus-5, 2026-09-17. It reads the scenario in [USE-CASE-DESCRIPTION.md](USE-CASE-DESCRIPTION.md) under [ALTERNATIVE-1](../../ALTERNATIVE-1.md). Checked on 2026-09-18 against the direction chosen in [INTENT.md](../../INTENT.md), "The chosen direction"; points since overtaken are marked where they stand.

## How drome would handle it

The student has a deadline, a small budget, and judges who reward the agent work itself.
drome's value here is running a lot of parallel work quickly within a hard cap, and showing
the judges exactly what the agents did.

```
report, fire records, terrain, weather ──► ingest ──┬──► build fire-spread simulator ×n ──► fuse (replays of past fires) ──┐
                                                    ├──► generate scenarios ×n ────────────────────────────────────────────┤
                                                    └──► hold out some 2025 fires ─────────────────────► (evaluation only) │
                                                                                                                           ▼
                                                        build game ──► playtest with simulated players ──► game
                                                        train placement model (in the simulator) ──► evaluate on held-out fires ──► model
```

Where drome's intent bears on it:

- **Time and money are declared.** Wall-clock time is a scheduling objective (#1), and the
  job carries explicit budgets under a hard cap the student sets (#81, #82). Where time is
  what the job pays for, drome can take the first attempt that passes its checks (#4). Local
  and cloud models can both be used (#40).
- **The simulator is judged against reality.** Several attempts at a fire-spread simulator
  are fused with deterministic checks first: replaying recorded fires and comparing the
  simulated spread with what happened (#8, #30). A game built on a wrong simulator would
  teach the wrong placements.
- **Held-out fires stay held out.** Some of the 2025 fires are never used to build or train
  anything, and the model is evaluated only on them. Lineage shows that no training input
  was derived from them. ALTERNATIVE-1's `evaluation-only` label now enforces this rather than
  only showing it: such data may be read only by check nodes, and nothing derived from it may
  reach training.
- **Simulated players are checked first.** Playtesting with simulated players is allowed,
  but their verdicts are trusted only once they have been checked against real players
  (#225).
- **The agent work is the exhibit.** Lineage, cost and time per task (#216, #217), and the
  number of attempts behind each result (#224), give the judges a precise account of what the
  agents did.
- **The game and the model are deliverables, not drome's interface.** drome is not a UI
  harness. The job builds the game's interface, and the student works through his scheduling
  agent.

## What UC4 raises

- **The report must be sourced.** The scenario names a government report without saying
  which. Before the premise is used, the report has to be found and read. For drome, that
  means adding it to the job's sources and citing it, as `context/` cites `raw/`.
- **Fidelity.** How faithful the simulator must be before a game built on it teaches
  something true, and how that is measured. The gap between the simulator and real fires is
  the central risk.
- **Guidance in real fires is a different system.** Advice that reaches crews in a real fire
  is safety-critical. It is an effect with lives at stake, far beyond a hackathon. The
  hackathon can show the idea, but it cannot claim that the model is fit for real fires.
  drome's policies should make that boundary explicit, for example by preventing any path
  from this job to a real dispatch system.
- **Learning by people.** Whether firefighters actually learn from the game is a question
  for studies with people, which agents cannot answer.
- **Data from players.** Games played by real firefighters are data about real people. Using
  them for training raises consent and privacy questions, as in UC3.
- **A small footprint.** A student may have one laptop and a small cloud allowance. Can drome
  run usefully on a single machine? ALTERNATIVE-1 allows a single-host store — etcd with one
  member, or an embedded store such as SQLite, still to be tested — but a whole control plane
  of kinds, projects and schedules may still be too much for this case.
- **No history to optimise from.** A hackathon gives drome no measured history. That is why the
  optimiser was deferred on 2026-09-18 (see [INTENT.md](../../INTENT.md), "The chosen
  direction"); here the student's own declared width and model tier would do the work.
