---
type: Reference
title: Hermes Agent — a durable task board for agents, and what running it taught
description: Nous Research's Hermes Agent as a point of comparison for drome — two ways to hand work to another agent, a durable board with a dumb dispatcher, runs and structured handoffs, how a run must end, liveness without wall-clock limits, crashes and side effects, orchestrators that do not do the work, cost and model switching, context compression, goal loops, learning and its governance, isolation, and the limits of the evidence.
tags: [comparison, orchestration, scheduling, blocked, lineage, memory, skills]
status: stable
generated: { by: claude-opus-5, at: 2026-09-17T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: hermes-architecture
    resource: raw/hermes/docs/developer-guide/architecture.md
    author: org:Nous Research
  - id: hermes-agent-loop
    resource: raw/hermes/docs/developer-guide/agent-loop.md
    author: org:Nous Research
  - id: hermes-subagent-api
    resource: raw/hermes/docs/developer-guide/subagent-lifecycle-api.md
    author: org:Nous Research
  - id: hermes-delegation
    resource: raw/hermes/docs/user-guide/features/delegation.md
    author: org:Nous Research
  - id: hermes-kanban
    resource: raw/hermes/docs/user-guide/features/kanban.md
    author: org:Nous Research
  - id: hermes-lanes
    resource: raw/hermes/docs/user-guide/features/kanban-worker-lanes.md
    author: org:Nous Research
  - id: hermes-kanban-spec
    resource: raw/hermes/specs/hermes-kanban-v1-spec.md
    author: org:Nous Research
  - id: hermes-goals
    resource: raw/hermes/docs/user-guide/features/goals.md
    author: org:Nous Research
  - id: hermes-loops
    resource: raw/hermes/docs/user-guide/features/loops.md
    author: org:Nous Research
  - id: hermes-session-storage
    resource: raw/hermes/docs/developer-guide/session-storage.md
    author: org:Nous Research
  - id: hermes-session-lifecycle
    resource: raw/hermes/docs/design/session-lifecycle.md
    author: org:Nous Research
  - id: hermes-compression
    resource: raw/hermes/docs/developer-guide/context-compression-and-caching.md
    author: org:Nous Research
  - id: hermes-tools
    resource: raw/hermes/docs/developer-guide/tools-runtime.md
    author: org:Nous Research
  - id: hermes-trajectories
    resource: raw/hermes/docs/developer-guide/trajectory-format.md
    author: org:Nous Research
  - id: hermes-adr
    resource: raw/hermes/docs/design/ADR.md
    author: org:Nous Research
  - id: hermes-moa
    resource: raw/hermes/docs/user-guide/features/mixture-of-agents.md
    author: org:Nous Research
  - id: hermes-provider-routing
    resource: raw/hermes/docs/user-guide/features/provider-routing.md
    author: org:Nous Research
  - id: hermes-fallback
    resource: raw/hermes/docs/user-guide/features/fallback-providers.md
    author: org:Nous Research
  - id: hermes-memory
    resource: raw/hermes/docs/user-guide/features/memory.md
    author: org:Nous Research
  - id: hermes-curator
    resource: raw/hermes/docs/user-guide/features/curator.md
    author: org:Nous Research
  - id: hermes-skills
    resource: raw/hermes/docs/user-guide/features/skills.md
    author: org:Nous Research
  - id: hermes-self-evolution
    resource: raw/hermes/self-evolution/README.md
    author: org:Nous Research
  - id: hermes-evolution-plan
    resource: raw/hermes/self-evolution/PLAN.md
    author: org:Nous Research
  - id: hermes-evolution-report
    resource: raw/hermes/specs/self-evolution-phase1-validation-report.md
    author: org:Nous Research
---

# Hermes Agent — a durable task board for agents, and what running it taught

Hermes Agent, from Nous Research, is a self-hosted agent that runs from a terminal, from
messaging platforms, from editors and on schedules, with one agent core behind all of
them.[^hermes-architecture] Its kanban board is the closest existing system to drome's
[execution model](/context/execution-model.md): a durable graph of agent tasks, each run as its own
process, with dependencies, blocking, retries and an audit trail. Its documentation also records,
unusually candidly, the failures that shaped it. This concept records what the documentation says,
as a point of comparison; it makes no choice for drome.

**Origin:** created 2026-09-17 from the documentation subset at tag `v2026.9.7`, the kanban design
spec and the self-evolution repository in `raw/hermes/`, for the owner's review. Earlier concepts
cited single points from the same sources.

## Two ways to hand off work

Hermes has two primitives and draws the line between them sharply.[^hermes-kanban]

- **Delegation** is a function call. A child agent starts with a fresh conversation, knows only
  the goal and context it was given plus the project's own instruction files, and returns a
  summary; only the summary enters the parent's context.[^hermes-delegation]
- **The board** is a durable work queue. Each task is a row; each handoff is a row any agent or
  person can read and edit; each worker is a named profile with its own memory, running as a full
  operating-system process.[^hermes-kanban]

The design spec's single test: "Does this handoff need to outlive a single API loop and be
visible to others? If yes, board. If no, delegate." A board worker may still delegate within its
own run.[^hermes-kanban-spec] Its motivating failure came from another system: an agent-team
feature whose in-process subagents were silently terminated when the lead agent's turn ended,
producing no files while appearing to succeed. The lesson drawn was that "coordination must happen
at a layer the coordinating system controls", and the invariant adopted was that every worker is
a process the system owns — "There is no lifecycle we do not own."[^hermes-kanban-spec]

## The board and its dispatcher

The spec separates three planes: people and chat surfaces control; a shared SQLite database and a
dispatcher hold state; worker processes execute and never talk to each other except through the
board.[^hermes-kanban-spec] The dispatcher is "deliberately dumb". Every minute it promotes tasks
whose parents are all done, claims each ready task with a compare-and-swap update inside an
immediate transaction — so at most one claimer wins — and starts the assigned worker in the task's
workspace. Smart routing, budgets, approval gates and dashboards are left to profiles and
plugins.[^hermes-kanban-spec]

Each status has one owner: the creator for tasks waiting on parents, the dispatcher for ready
ones, the worker for running, blocked and done, a person or peer for unblocking. "Only one role
may transition each status; this separation eliminates write contention."[^hermes-kanban-spec] A
task has exactly one assignee; two would cause claim races and blur accountability, so two
people's work is two linked tasks.[^hermes-kanban-spec]

What a worker sees is fixed: the title, the body, every comment in order with its author, the
completion results of every parent, and its own profile's skills and memory. "No hidden channel.
No out-of-band state. If it is not visible on `hermes kanban show <id>`, the worker cannot see it
either."[^hermes-kanban-spec]

- **Workspaces** come in three kinds: a scratch directory deleted when the task completes — after
  files the worker declared as deliverables are copied to durable storage — an existing directory
  given by absolute path, or a git worktree. Relative paths are refused because they would resolve
  against wherever the dispatcher happens to be running.[^hermes-kanban]
- **Boards** are the hard isolation boundary — separate database, workspaces and logs, no links
  across boards; **tenants** are a soft namespace within a board, applied through workspace paths
  and memory key prefixes.[^hermes-kanban]
- **One host only.** Crash detection relies on local process ids, so a board cannot span
  machines.[^hermes-kanban]

## Runs, handoffs and history

A task is the unit of work; a **run** is one attempt at it, with its own row, outcome, log path,
summary and metadata. Keeping them apart preserves full attempt history for postmortems and gives
per-attempt facts a place to live.[^hermes-kanban]

- **Structured handoff.** A worker completes with a human-readable summary and machine-readable
  metadata. The suggested shape answers four questions for the next reader: what changed, how it
  was verified, what could unblock or retry it, and what risk is still open. Secrets and raw logs
  stay out; pointers go in.[^hermes-kanban]
- **Parents carry context.** A child's context includes each parent's latest completed summary and
  metadata verbatim. Follow-up work is therefore a new child task, not a reopened one: "Completed
  cards are immutable history — their context flows forward through the parent link." A branch or
  worktree says what the code is, not why.[^hermes-kanban]
- **Retries see their past.** A retried worker reads the outcomes, summaries and errors of earlier
  runs on the same task, so it does not repeat a failed path.[^hermes-kanban]
- **Every transition is an event** in an append-only table, grouped by run, from creation and
  claim to crash, timeout, reclaim and give-up. Completing a task nobody claimed still creates a
  zero-length run, so the handoff is never lost, and a run is closed whenever its task stops
  pointing at it.[^hermes-kanban]

This is [lineage as provenance](/context/execution-model.md) in a working system.

## How a run must end

Every run ends in exactly one of: completion, a request for review, a block, or a process exit
that the dispatcher records as a crash, a give-up or a timeout.[^hermes-lanes]

- **Silent exits are violations.** A worker that exits cleanly while its task is still running has
  broken the protocol — usually by answering in prose. Before it exits, Hermes injects up to two
  reminders; afterwards the dispatcher retries up to three consecutive violations, then blocks the
  task instead of respawning it into the same loop.[^hermes-kanban]
- **Blocks are typed.** A worker waiting only on another task parks itself, and resumes
  automatically when the dependency completes; one that needs input, a capability or a transient
  condition surfaces to a person. If a task is unblocked and blocked again for the same reason
  twice, a deterministic guard sends it to triage for a human decision instead of back to
  blocked, where automation would keep unblocking it.[^hermes-kanban] This is drome's
  [blocked state](/context/blocked-and-attribution.md) with its failure classes.
- **Failures are bounded.** After two consecutive spawn failures, or a configured number of failed
  attempts, the task is blocked with the last error.[^hermes-kanban] The dispatcher also refuses to
  respawn a task whose last run hit a quota or authentication error, that completed successfully
  within the hour, or whose recent comments link a pull request — preventing "repeat worker
  storms" while a person catches up.[^hermes-kanban]
- **Done can require evidence.** A task declared as pull-request work cannot be completed until
  the repository's required checks have passed at the pull request's exact head commit; missing,
  pending, skipped or unreadable evidence refuses completion, and the first matching pull request
  is bound to the task permanently, so a retry cannot substitute a passing sibling. "A commit or
  diff alone never automatically completes a task."[^hermes-kanban]
- **Superseded workers fail fast.** A worker can pass the run it believes it owns; if that run has
  been reclaimed, its completion is refused.[^hermes-lanes]

## Liveness without a stopwatch

Hermes learned to judge liveness by progress rather than by wall-clock time. Delegated children
once had a hard 300-second, then 600-second, timeout, which "kept killing legitimately busy
children mid-task": deep reviews, large fan-outs and slow reasoning models routinely need longer.
There is now no timeout by default; a child that stops making any progress — no API calls, no tool
starts, no streamed tokens — stops refreshing its parent's activity, and a stall monitor interrupts
it after 450 seconds idle or 1,200 inside a tool, gives it two minutes to return partial results,
and otherwise closes it with a `stalled` outcome.[^hermes-delegation]

- **Claims of live workers are extended.** A board claim expires after 15 minutes, but only a
  worker whose process has died is reclaimed; a slow model spending twenty minutes in one call
  keeps its claim.[^hermes-lanes]
- **Long work sends heartbeats.** A task running past four hours with no heartbeat in the last
  hour is reset for re-dispatch, without counting as a failure.[^hermes-kanban]
- **Hard caps remain available** per task, for workers that are alive but
  deadlocked.[^hermes-lanes]
- **Stranded tasks are reported.** A ready task nobody claims within half an hour is flagged —
  catching mistyped assignees, deleted profiles and dead worker pools with one
  signal.[^hermes-lanes]
- **"Slow" is shown apart from "stuck"**, with per-child activity and quiet
  time.[^hermes-delegation]

## Crashes and side effects

Hermes separates two things that are easy to conflate. Completed results are stored durably before
they are announced, restored after a restart, and delivered at least once — "Background completion
durability is not durable execution." A child still running when its process dies is not resumed;
its attempt becomes `unknown`, "because Hermes cannot prove which side effects happened." Work that
must survive a restart belongs on a schedule or the board.[^hermes-delegation] This is the
[derivation and effect](/context/derivation-and-effect-tasks.md) distinction met from the other
side.

- **Processes have owners.** Background processes belong to the agent that started them and are
  killed when a child finishes, unless the child waits for them, kills them or explicitly hands
  them to its parent. Processes still running are named on the child's result, so the parent hears
  it "from the runtime, never from the child's prose".[^hermes-delegation]
- **Chat sessions recover in two strengths.** After an unclean shutdown, sessions active in the
  last two minutes are marked to resume on the same transcript; the mark clears only after a
  successful turn. A session that stays active across three consecutive restarts is suspended
  instead, so a crash loop ends.[^hermes-session-lifecycle]
- **Steering is never assumed.** A message queued to redirect a running child is delivered at its
  next step boundary; if the child finished first, the result records the missed message. "Queued
  is not delivered, but it is never synthetic success."[^hermes-delegation]
- **Plugin-launched children** use handles that cannot be forged, refuse requests that would widen
  the parent's tools, and after a restart report that they cannot reconnect rather than starting a
  replacement.[^hermes-subagent-api]

## Orchestrators that do not do the work

A recurring complaint from users was that "the orchestrator often starts doing the work itself
instead of cleanly routing it to the right specialist". The fix is configuration, not
kernel: an orchestrator profile whose tools are limited to the board, memory and messaging
"literally cannot do implementation work", plus a prescriptive skill — "You are a dispatcher, not a
worker."[^hermes-kanban-spec]

- **Decide before fanning out.** Workers cannot see sibling tasks, so any decision two parallel
  tasks depend on — a file format, a schema — is made by the orchestrator and written into both
  task bodies.[^hermes-kanban]
- **Route only to agents that exist.** The dispatcher silently fails on unknown assignees, so the
  orchestrator first discovers which profiles exist.[^hermes-kanban]
- **Automatic decomposition.** A one-line task dropped into triage can be turned by an auxiliary
  model into a task graph routed by profile descriptions; the original stays as the parent of
  every leaf and wakes to judge completion. At most three are decomposed per tick, and a child
  whose chosen profile does not exist goes to a default rather than being left
  unassigned.[^hermes-kanban]
- **Conflicts go to a neutral third party.** When parallel branches collide, neither worker
  resolves it: "the colliding agent lacks its peer's context and reliably overwrites the other side
  or abandons its own." A reconciliation task for a third profile reads both handoffs as parents.
  Workers also flag files that keep colliding, so a refactor task can split them before more work
  piles on.[^hermes-kanban]
- **A swarm shape** — shared context on a root task, parallel workers, a verifier gated on all of
  them, a synthesiser gated on the verifier — is created atomically.[^hermes-kanban]

## Cost and model switching

- **Frontier planner, cheap workers.** Both delegation and the board recommend running the planner
  on a frontier model and the workers on inexpensive ones, because "a parallel batch of subagents
  typically burns the large majority of a run's total tokens"; the board allows a stronger model
  per task where quality demands it.[^hermes-delegation][^hermes-kanban] This is
  [model choice](/context/model-choice.md) set by role.
- **Switching models costs the cache.** Provider caches are keyed to the model and account, so a
  model switch, a failover or a credential rotation makes the next request re-read the whole
  history at full price: "Don't add features that silently swap the model or credentials
  mid-session."[^hermes-compression] Failover is therefore per turn — the primary is tried again
  with each new message, at most one failover happens within a turn — and when the primary reports
  a rate-limit reset hours away, Hermes stays on the fallback rather than paying two switches per
  turn.[^hermes-fallback]
- **Side tasks have their own models and fallbacks** — summarisation, vision, approval
  classification, review — and only capacity errors, not transient rate limits, override an
  explicit choice.[^hermes-fallback] Provider preferences can require that every request parameter
  be supported, to avoid silent drops.[^hermes-provider-routing]
- **Mixture-of-agents is a model.** A preset's advisers answer from the conversation text without
  tools, and the acting model reads their advice appended at the end of the turn, so the cached
  prefix is untouched. The advisers now run once per user turn by default rather than at every tool
  step, "until per-mode benchmarks justify a costlier default". On the project's own benchmark,
  Opus aggregating a GPT reference scored 0.82 against 0.76 and 0.74 for each
  alone.[^hermes-moa]
- **Budgets are per agent.** Each child gets its own iteration budget — 50 by default against the
  parent's 500 — so a tree of agents can exceed the parent's cap.[^hermes-agent-loop]
- **Usage is attributed** per session, model and task — including background review — with cache
  reads and writes and estimated against actual cost.[^hermes-session-storage]

## Keeping context small

Two compression layers run: the agent's own at half the context window using provider-reported
token counts, and a gateway safety net at 85% for sessions that grew between turns — set higher
because matching the agent's threshold "caused premature compression on every
turn".[^hermes-compression]

- **The compressor** clears old tool output first, protects the first exchange and a recent tail,
  never splits a tool call from its result, and asks an auxiliary model for a structured summary —
  goal, constraints, progress, decisions, files, next steps, critical values — updated rather than
  rewritten on later passes. A summary model with a smaller window than the main model silently
  drops the middle without a summary, "the most common cause of degraded compaction
  quality".[^hermes-compression]
- **The lean tail** keeps only about 2.5% of the window verbatim and carries the rest in the
  summary: an identifier-preserving log, a mechanically extracted index of pull-request numbers,
  commit hashes, paths and error strings "never paraphrased", every real user message verbatim, and
  a pointer to search the archived turns. On 500,000-token sessions it retained about 49,000 tokens
  instead of 162,000, with higher recall when paired with that search.[^hermes-compression]
- **Compaction keeps the session id**, archiving the old turns rather than deleting them, which
  ended a cluster of bugs caused by rotating ids.[^hermes-compression]
- **The prompt stays stable.** Memory is loaded once per session as a frozen snapshot; goal and
  loop continuations are ordinary user messages; the system prompt is not rebuilt
  mid-conversation.[^hermes-architecture][^hermes-memory][^hermes-goals] Warnings about context
  pressure were removed because "they caused models to 'give up' prematurely on complex
  tasks".[^hermes-compression]
- **Search, not memory, holds history.** Every session is full-text searchable and returns the
  actual messages, without summarisation.[^hermes-memory]

## Goals and loops

`/goal` keeps a session working until an auxiliary judge, reading the latest response, says the
goal is done.[^hermes-goals]

- **Completion contracts** name the outcome, the evidence that proves it, what must not change, the
  scope and when to stop; with one, the judge marks the goal done only on concrete
  evidence.[^hermes-goals]
- **Gates run before the judge.** A shell command must pass before the judge is asked at all; its
  failing output becomes the next prompt; if nothing in the workspace changed since it failed, the
  recorded failure is replayed rather than rerun; retries are bounded.[^hermes-goals]
- **Waiting is not working.** When progress depends on a running process, the judge parks the loop
  until the process ends or a timer fires, capped at 30 minutes, without consuming turns.
  [^hermes-goals]
- **Unachievable is not done.** The judge is deliberately conservative; a goal it rules
  unachievable pauses, and on a board task it blocks the task.[^hermes-goals][^hermes-kanban]
- **A broken judge fails open** — the loop continues — and a turn budget of 20 is the
  backstop.[^hermes-goals] This is the fail-open choice recorded under
  [speculation and fuse](/context/speculation-and-fuse.md).
- **Recurring loops pace themselves**, backing off from one minute to fifteen while nothing
  changes, and give way to an active goal.[^hermes-loops]

## Learning, and keeping it in check

- **Memory is small on purpose** — about 1,300 tokens across two files. A write that would
  overflow fails with the current entries, and the agent must consolidate in the same turn.
  Entries are scanned for injection and exfiltration patterns before acceptance, and two agents
  must not share one memory, or they "compound each other's entries into state neither of them …
  authored". Writes can require approval — the answer to "the agent saved a wrong assumption
  about me".[^hermes-memory]
- **Skills are procedural memory**, loaded progressively: names and descriptions first, then the
  skill, then a reference file. They record "lessons, not logs" — a general rule with one clause
  of why, not incident narration — and a linter warns when a skill turns into a log. Repository
  skills load only after the repository is trusted, and are rescanned whenever their content
  changes.[^hermes-skills]
- **A background review** after turns saves memories and updates skills; on a cheaper model it
  cost 3–5 times less with the same memory capture, and on a local GPU it waits for idle time,
  because it would otherwise hold the GPU and be cancelled by the next prompt.[^hermes-memory]
- **A curator maintains what the agent created.** Unused skills go stale after 30 days and are
  archived after 90, never deleted; consolidation by a model is off by default because it is
  costly and structural. Each pass is preceded by a snapshot, and every mutation by any actor is
  recorded in an append-only ledger that allows undoing one change. Autonomous maintenance
  touches only skills declared as its own: "Provenance is declared, never inferred", since many
  patches prove the agent maintains a skill, not that it wrote it.[^hermes-curator]
- **Self-evolution runs outside the agent.** A separate pipeline mutates skills against
  evaluation sets, uses the test suite and benchmarks as gates rather than as the fitness
  measure, never changes a running session, and proposes changes only as pull requests for a
  person to merge.[^hermes-self-evolution][^hermes-evolution-plan] Its first validation — one
  skill, two held-out examples, a keyword-overlap score — is recorded under [no path back into
  the models](/context/problems/no-feedback-to-models.md).[^hermes-evolution-report]
- **Trajectories** are saved in a training format; the batch runner discards samples with no
  reasoning.[^hermes-trajectories]

## Isolation and trust

- **Profiles** give each agent its own home, configuration, memory and sessions, and several can
  run at once; one process serving several profiles keys its plugin state by profile so none
  leaks into another.[^hermes-architecture][^hermes-adr]
- **Descendants are fenced.** Programs a worker starts cannot change the board even if they
  remove the task id from their environment — "cooperative runtime scoping, not OS
  confinement".[^hermes-lanes]
- **Worktrees** can isolate parallel children editing one repository; a worktree is removed only
  when a check proves it holds no commits and no changes — "Pruning requires
  proof."[^hermes-delegation]
- **Dangerous commands** are matched against patterns and need approval, remembered per session;
  a model may auto-approve low-risk matches.[^hermes-tools]
- **Children cannot widen their tools**, ask the user, write shared memory, send messages or
  schedule work.[^hermes-delegation]
- **The dashboard is unauthenticated** and must not be exposed beyond the host.[^hermes-kanban]

## Limits

This is product documentation and a design spec, not measured evaluation. Beyond the compression
comparison and the project's own mixture-of-agents score, it reports almost no numbers, and
those two come without their method.[^hermes-compression][^hermes-moa] The spec predates the
implementation and differs from it — it recommended driving the board through a command-line
tool and a skill; the shipped system gives workers board
tools.[^hermes-kanban-spec][^hermes-kanban] The software moves quickly, and the documents lag
it: the session-storage page names schema version 23 as current while listing migrations up to
30.[^hermes-session-storage] The self-evolution results are a single small
validation.[^hermes-evolution-report]

[^hermes-architecture]: Nous Research, *Hermes Agent* v2026.9.7, developer guide *Architecture* —
    "System Overview"; "Major Subsystems"; "Design Principles".
[^hermes-agent-loop]: Nous Research, *Hermes Agent* v2026.9.7, developer guide *Agent Loop
    Internals* — "Tool Execution"; "Budget and Fallback Behavior".
[^hermes-subagent-api]: Nous Research, *Hermes Agent* v2026.9.7, developer guide *Public Subagent
    Lifecycle API*.
[^hermes-delegation]: Nous Research, *Hermes Agent* v2026.9.7, *Subagent Delegation* — "Completion
    delivery"; "Background process lifetime"; "Cost strategy"; "Child Timeout"; "Stall Detection
    for Background Subagents"; "Steering a Running Subagent"; "Lifetime and Durability"; "Worktree
    Isolation"; "Inherited Tool Access".
[^hermes-kanban]: Nous Research, *Hermes Agent* v2026.9.7, *Kanban (Multi-Agent Board)* — "PR
    completion contracts"; "Kanban vs. delegate_task"; "Core concepts"; "How workers interact with
    the board"; "Goal-mode cards"; "How the orchestrator behaves"; "Respawn guard"; "Handing context
    to follow-up cards"; "Runs — one row per attempt"; "Event reference"; "Security model"; "Out of
    scope".
[^hermes-lanes]: Nous Research, *Hermes Agent* v2026.9.7, *Kanban worker lanes* — "A lifecycle
    terminator"; "Descendant process scope"; "Failure modes the dispatcher handles".
[^hermes-kanban-spec]: Nous Research, *Hermes Kanban v1 design spec* (Revision 01, 2026-04-25) —
    §1 Motivation; §3 Architecture; §4.2 Status semantics; §6 The Orchestrator Profile; §10 Kanban
    vs. delegate_task; §11 Assignment Semantics; §12 Dispatcher Design; §14 Scope Boundaries; §16
    Risks.
[^hermes-goals]: Nous Research, *Hermes Agent* v2026.9.7, *Persistent Goals* — "Completion
    contracts"; "Quality gates"; "Parking on a background process"; "Behavior details".
[^hermes-loops]: Nous Research, *Hermes Agent* v2026.9.7, *Recurring Loops* — "The two cadence
    modes"; "Mixing with /goal".
[^hermes-session-storage]: Nous Research, *Hermes Agent* v2026.9.7, developer guide *Session
    Storage* — "Architecture Overview"; "Schema Version and Migrations"; "Write Contention
    Handling".
[^hermes-session-lifecycle]: Nous Research, *Hermes Agent* design doc *Session Lifecycle* —
    "Restart Recovery Flow"; "Agent Cache".
[^hermes-compression]: Nous Research, *Hermes Agent* v2026.9.7, developer guide *Context
    Compression and Caching* — "Dual Compression System"; "Parameter Details"; "In-place
    compaction"; "Compression Algorithm"; "Prompt Caching"; "Context Pressure Warnings".
[^hermes-tools]: Nous Research, *Hermes Agent* v2026.9.7, developer guide *Tools Runtime* — "The
    DANGEROUS_PATTERNS approval flow".
[^hermes-trajectories]: Nous Research, *Hermes Agent* v2026.9.7, developer guide *Trajectory
    Format*.
[^hermes-adr]: Nous Research, *Hermes Agent* design doc *Architecture Decision Records* —
    2026-07-13, plugin manager state scoped by profile.
[^hermes-moa]: Nous Research, *Hermes Agent* v2026.9.7, *Mixture of Agents* — "How it works in the
    agent loop"; "Advisor cadence"; "Benchmarks"; "Prompt caching".
[^hermes-provider-routing]: Nous Research, *Hermes Agent* v2026.9.7, *Provider Routing* —
    "require_parameters".
[^hermes-fallback]: Nous Research, *Hermes Agent* v2026.9.7, *Fallback Providers* — "When Fallback
    Triggers"; "Per-Turn, Not Per-Session"; "Auxiliary Capacity-Error Fallback".
[^hermes-memory]: Nous Research, *Hermes Agent* v2026.9.7, *Persistent Memory* — "How It Works";
    "Security Scanning"; "Session Search"; "Controlling memory writes"; "Running the review on a
    cheaper model"; "Local models".
[^hermes-curator]: Nous Research, *Hermes Agent* v2026.9.7, *Curator* — "How it runs"; "Backups and
    rollback"; "Audit ledger"; "What agent-created means".
[^hermes-skills]: Nous Research, *Hermes Agent* v2026.9.7, *Skills System* — "Progressive
    Disclosure"; "Project-Local Skills"; "Agent-Managed Skills".
[^hermes-self-evolution]: Nous Research, *Hermes Agent Self-Evolution*, README at commit
    0a929e3aa20e — "Guardrails".
[^hermes-evolution-plan]: Nous Research, *Hermes Agent Self-Evolution*, PLAN.md at commit
    0a929e3aa20e — "Benchmarks as Fitness Signals"; "Constraints & Guardrails".
[^hermes-evolution-report]: Nous Research, *Hermes Agent Self-Evolution — Phase 1 Validation
    Report* (2026-03-09).
