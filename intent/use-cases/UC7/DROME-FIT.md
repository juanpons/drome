# UC7 — how drome fits

**Status: verified by the owner, 2026-11-06.** A reading by claude-opus-5-5, the same day. It reads the scenario in [USE-CASE-DESCRIPTION.md](USE-CASE-DESCRIPTION.md) against the direction chosen in [INTENT.md](../../INTENT.md), "The chosen direction", and drome as built. It replaces the reading of the first UC7 (drome 1.0 builds drome 2.0), verified 2026-09-23 and kept in git history.

## How drome would handle it

UC7 turns this project's own method into a drome job, on a product small enough to finish.
drome was built by hand-run agentic development: context, then intent, then specs, then code,
with the owner reviewing each step. In UC7 a drome job runs that same sequence to produce a
second, much smaller tool, and the owner reviews only the result.

```
owner's goal (one paragraph) ──► intent ──► specs ×n ──► fuse ──► tests ──► code ×n (isolated) ──► fuse ──┐
public references (no part of drome's agora) ──┘                                                       │
                                                                                                         ▼
   its own tests ──► live conversation: two harness sessions and the owner ──► [owner accepts] ──► [effect] push to a new repository
                              ▲
              fixed by the owner before the run (not writable by this job)
```

Where drome's intent bears on it:

- **Traceability, executed.** Every spec statement traces to the goal or to the intent the job
  wrote from it, every test to a spec statement, every code change to a spec. Spec-driven
  development, which this project practises by hand, becomes something lineage records.
- **Several attempts, one survivor.** Intent, specs and builds are derivations, so several
  attempts can run and be fused (#5; areas 3.1 and 3.2).
- **Code is built and tested in units.** Writing, compiling and testing code needs an image with
  a toolchain and the tool's own tests; example 06 (code checked by tests) did this on a small
  scale. Nothing the units build reaches the outside until the result is accepted.
- **One effect, after the owner's yes.** drome publishes nothing a manifest does not name. The
  run ends with one effect, pushing the accepted code, specs and tests to a new repository on
  the owner's Gitea (areas 2.4 and 5.16), and it runs only once the owner has accepted.
- **The sealed contract holds the fixed check.** The live conversation is in the job's acceptance
  contract (area 5.3), which the job cannot edit; it may propose an amendment, which goes back
  to the owner.
- **Measured.** The run's spend, time and every call are recorded (#200), so what the tool cost
  to build can be set beside what building drome cost.

## What UC7 raises

- **Tests the job wrote judge the job.** End to end, drome writes the tests as well as the code,
  so passing them shows the code matches drome's own reading of the goal, not the goal itself.
  Under #214 such a result does not count alone. *Decided 2026-11-06:* the live conversation,
  fixed by the owner before the run, and the owner's acceptance are what count.
- **The live conversation.** *Decided 2026-11-06:* two different harness sessions (Claude Code
  and Codex, for instance) and the owner, in one conversation through the built tool: joining,
  posting, waiting and reading. How a person takes part in it, and how the run is recorded,
  are for the run.
- **Where the tool runs.** *Decided 2026-11-06:* an MCP server a harness starts. How several
  sessions on several machines reach one conversation is the job's to design and state.
- **From scratch.** *Decided 2026-11-06:* the job uses nothing of drome's agora, neither its
  specs nor its code; what it reads instead is public references, named in its lineage. The
  result shows drome designing, not translating.
- **How much a paragraph can say.** A one-paragraph goal leaves most choices to the job. Where
  the job had to choose, it should say so with the result, so the owner can accept or reject
  each choice and not only the whole.
- **A step towards the first UC7.** If drome can build a small tool end to end, the next steps
  are a larger one, and in time a part of drome itself; how much of its own development drome
  can take over remains a measure of whether drome works.
