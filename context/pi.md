---
type: Reference
title: Pi — a durable runtime for agent conversations
description: Earendil's Pi agent harness as a point of comparison for drome — a session as write-once history plus replaceable current state, one complete restart point per operation, intent and settlement around every effect, per-tool replay policy, cancellation as a durable fact, queued input, compaction that is not erasure, scheduling left to the host, subagents as processes, trust without a sandbox, a specification tested race by race, and the limits of the evidence.
tags: [comparison, recovery, effects, cancellation, lineage, context, testing]
status: stable
generated: { by: claude-opus-5, at: 2026-09-17T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: pi-readme
    resource: raw/pi/README.md
    author: org:Earendil
  - id: pi-agents
    resource: raw/pi/AGENTS.md
    author: org:Earendil
  - id: pi-harness
    resource: raw/pi/packages/agent/docs/harness.md
    author: org:Earendil
  - id: pi-tool-durability
    resource: raw/pi/packages/agent/docs/tool-durability.md
    author: org:Earendil
  - id: pi-simplification
    resource: raw/pi/packages/agent/docs/runtime-simplification.md
    author: org:Earendil
  - id: pi-agent-readme
    resource: raw/pi/packages/agent/README.md
    author: org:Earendil
  - id: pi-compaction
    resource: raw/pi/packages/coding-agent/docs/compaction.md
    author: org:Earendil
  - id: pi-security
    resource: raw/pi/packages/coding-agent/docs/security.md
    author: org:Earendil
  - id: pi-containerization
    resource: raw/pi/packages/coding-agent/docs/containerization.md
    author: org:Earendil
  - id: pi-subagent
    resource: raw/pi/packages/coding-agent/examples/extensions/subagent/
    author: org:Earendil
  - id: pi-plan-mode
    resource: raw/pi/packages/coding-agent/examples/extensions/plan-mode/README.md
    author: org:Earendil
  - id: pi-evals
    resource: raw/pi/packages/evals/README.md
    author: org:Earendil
  - id: pi-prompts
    resource: raw/pi/.pi/prompts/
    author: org:Earendil
---

# Pi — a durable runtime for agent conversations

Pi, from Earendil, is a coding agent run from a terminal, built on a runtime package, the agent
harness, and a library that puts many model providers behind one interface.[^pi-readme] The
harness is specified in unusual depth: a normative document of some 1,500 lines, with
transaction tables, 38 invariants and a catalogue of races.[^pi-harness] Where
[Hermes](/context/hermes.md) is the closest existing system to drome's task graph, Pi's harness
is the closest to what one node of that graph needs underneath: a run that can be interrupted at
any point and resumed without repeating what already reached the world. This concept records
what the documents say, as a point of comparison; it makes no choice for drome.

**Origin:** created 2026-09-17 from the documentation subset at tag `v0.85.1` in `raw/pi/` — the
harness specification and its tool-durability and simplification handoffs, the coding agent's
compaction, security and containerisation pages, and two example extensions — for the owner's
review.

## A session and its operations

A session has four parts: a write-once tree of entries (messages, compaction summaries, branch
summaries, application records), replaceable values and append-only lists at typed addresses,
named branches with a movable tip, and an append-only usage ledger.[^pi-harness] One rule holds
them together: "Every payload is in an entry, a bound value/list, or the ledger; there is no
third place." Transactions commit all of their writes or none, and no crash state exists inside
one.[^pi-harness]

A *lane* is a branch with a full model configuration, a queue, and at most one open
*operation*: a run, a compaction, or a move to another point in the tree. The harness has four
primitives. `accept` durably creates an operation and starts nothing; `drive` advances it;
`requestAbort` durably asks it to stop; `inspectExecution` reports where it is. Acceptance and
execution are deliberately separate — an accepted operation may have no process driving
it.[^pi-harness] Only one process may own a writable session at a time; lanes are the answer to
work that looks as though it needs several writers.[^pi-harness]

## One restart point

After every durable step the harness replaces the operation's state with the "complete, total"
current state, "never depending on a previous state". After a crash, recovery reads that value
and starts at the procedure responsible for it, "never replaying a journal or inferring position
from what is missing".[^pi-harness] The state is one of 13 flat phases, each also carrying a
cancellation flag, the operation's settings and the id of the latest response. Large content
sits at separate addresses named by id, so the state stays small.[^pi-harness]

The operation ends in one transaction that writes its last content, deletes everything the
operation owned, writes one immutable result record, and marks the lane idle. What remains is
the conversation, the ledger, and a few lane values. Result records are kept for every
operation, but recovery never reads them: they report outcomes, they do not direct
work.[^pi-harness] Deleting every operation-owned value "must leave a complete, valid
conversation and ledger".[^pi-harness]

## Intent, effect, settlement

Every model request and every real tool call sits between two commits. The *intent* says what
is about to happen and reserves the ids its output will use; then comes the uncertain effect;
then *settlement* commits the complete output, its usage and the next state
together.[^pi-harness] That leaves four places a crash can land:

| Crash point | What recovery sees | What it does |
|---|---|---|
| before the intent | the previous state | runs the step as if nothing happened |
| after the intent, before the effect starts | effect pending | treats the outcome as unknown |
| during or after the effect, before settlement | effect pending | treats the outcome as unknown |
| after settlement | output, usage and next state | continues; never settles again |

An unknown outcome is resolved by declared policy, not guessed.[^pi-harness]

- **Model requests.** While a response streams, compact frames are appended without making the
  stream wait on storage. After a crash they are replayed into a partial message, which is
  committed as an error response with a warning that newer output may be missing and the
  external outcome is unknown; ordinary retry rules then apply. Tool calls inside a partial
  response never run. Pi never reattaches to a provider's stream.[^pi-harness]
- **Tools.** Each tool declares whether it may be replayed: `safe` or `never`, with `never` the
  default. A safe tool found pending is run again with the arguments stored at its intent. An
  unsafe one is not suspended and not rerun: it receives a synthetic error result that keeps its
  last durable progress snapshot and says the outcome is unknown.[^pi-harness] A tool opts in to
  those progress snapshots; the built-in shell tool updates the screen every 100 ms but writes a
  snapshot at most every two seconds, and only when it has changed.[^pi-tool-durability]
- **Finished before placed.** Parallel tool calls finish in any order, but their results must
  enter the conversation in the order the model asked for them. Without a middle state, a crash
  while the first call is still running would lose the later calls that had finished, and
  recovery "may replay or interrupt effects that already completed". So each finished result is
  made durable at once, in an *outcome ready* state, and placed later; a call in that state
  never runs again.[^pi-tool-durability][^pi-harness]
- **Steps inside a tool.** A tool can record the result of a named step under its invocation id
  and skip that step on replay. The document is precise about what this buys: "exactly-once
  recorded and at-least-once executed". An effect that ran but whose record did not commit runs
  again; errors are not recorded.[^pi-tool-durability]
- **Hooks.** A hook's output becomes durable in the transaction that consumes it; a crash
  before that may run the hook again. "No external hook is globally exactly-once", and
  extensions with side effects must make them idempotent, keyed by operation or invocation
  id.[^pi-harness]

Exactly-once external effects are an explicit non-goal.[^pi-harness]

## Cancellation is a durable fact

Two kinds of cancellation are kept apart. A caller that stops waiting — a closed connection, a
cancelled request — ends only its own observation and writes nothing. Stopping the operation
requires `requestAbort`, which commits a flag.[^pi-harness] The flag is checked in three places
only: before each step is dispatched, immediately before an external effect starts, and at
settlement, which commits a cancelled result.[^pi-simplification] "Cancellation prevents a new
durable intent but cannot erase already-admitted work": a tool already running may finish and
its real result is kept.[^pi-harness][^pi-tool-durability]

The check before an effect must be synchronous with starting it. All preparation happens first;
then the check and the call happen in one expression, because an abort could otherwise arrive
between a passed check and the call.[^pi-harness] Once cancelled, a single reconciliation over
all 13 phases starts no new work: it settles or reconstructs admitted effects, gives unsafe
pending tools an interrupted result, never replays a tool, and records the operation as
aborted.[^pi-harness][^pi-tool-durability]

Stopping the harness is not cancellation. Close writes nothing, and "reopening sees the same
restart point as process loss": shutting down is a controlled crash.[^pi-harness] A failed
storage commit, by contrast, stops the whole harness and requires a restart.[^pi-harness]

## Input that arrives mid-run

Each lane has one ordered inbox of tagged items.[^pi-harness]

- **Steering** messages are taken at the next boundary between turns.
- **Follow-ups** are taken only when the run would otherwise finish.
- **Next-run** items wait for the next operation and never hold a run open.
- **Writes** are content to place in the conversation as soon as it is safe.

A steering message that arrives too late for one boundary waits for the next; that is not an
error.[^pi-harness][^pi-agent-readme] Cancelling a run removes its pending steering and
follow-up messages and returns them to the caller. They are not stored anywhere else, so a
crash or a lost response loses them — "an explicit product tradeoff".[^pi-harness]

## Keeping context small

The coding agent compacts when the context exceeds the model's window minus a reserve (16,384
tokens by default). It keeps roughly the newest 20,000 tokens, summarises what came before
together with any earlier summary, and resumes inside the same run.[^pi-compaction]

- **Where to cut.** Never at a tool result, which must stay with its call. A single turn larger
  than the budget is cut in the middle and summarised in two parts.[^pi-compaction]
- **Files.** Summaries carry the files read and modified, accumulated across
  compactions.[^pi-compaction]
- **Branches.** Moving to another branch can summarise the work being left and attach the
  summary at the new position.[^pi-compaction]
- **Caching.** Summary requests use a fresh identity and disable prompt-cache writes, since they
  are unlikely to be repeated. Ordinary requests use one stable identity per lane, so lanes
  never share cache entries.[^pi-compaction][^pi-harness]
- **Overflow.** A response that overflows the context triggers one compaction and a retry; a
  second overflow fails the run.[^pi-harness]

Compaction is not erasure. It changes what the model is sent, not what is stored: entries and
usage rows are never deleted, and erasure for compliance is a separate administrative
rewrite.[^pi-harness]

## Scheduling is left to the host

The harness never sets alarms, scans for abandoned sessions or leases work. It reports durable
waits through `drive`, and "the serving layer decides when to call again".[^pi-harness] A retry
wait is an ordinary durable phase with a not-before time: the caller either lets the harness hold
a timer or schedules its own wake-up and drives the operation again.[^pi-harness] No drive option
may impose a wall-clock budget or return partial progress; an admitted effect either settles or
is recovered after the process is lost.[^pi-harness] `drive` and `requestAbort` name the
operation they expect, so a stale wake-up cannot touch a newer operation.[^pi-harness]

## Subagents and plan mode

Neither is part of the core; both ship as example extensions.

- **Subagents.** Each subagent runs as a separate Pi process with its own context. Agents are
  Markdown files naming tools and a model: a reconnaissance agent on a small model, planning and
  review agents on a larger one. They run singly, in parallel (at most 8 tasks, 4 at a time), or
  as a chain that passes each step's output to the next. Each parallel result reaching the
  parent is capped at 50 KB, and a chain stops at its first failing step.[^pi-subagent] The
  reconnaissance agent is told that its output "will be passed to an agent who has NOT seen the
  files you explored".[^pi-subagent]
- **Plan mode.** Plan mode disables the editing tools and allows only allow-listed read-only
  shell commands while the agent writes a numbered plan. Execution restores the tools and tracks
  completion markers step by step.[^pi-plan-mode]

## Trust without a sandbox

Pi has no sandbox, on purpose: "A partial in-process sandbox would be easy to misunderstand as a
security boundary". Isolation must come from the operating system, a container or a virtual
machine.[^pi-security] The documented patterns are:

- run the whole process in Docker or a policy-controlled sandbox;
- keep Pi on the host and route its built-in tools into a local micro-VM;
- mount only the paths the task needs, pass minimal or short-lived credentials, restrict the
  network, and review outputs before copying them back.[^pi-containerization][^pi-security]

*Project trust* only decides whether a repository's own settings, extensions, skills and prompts
are loaded. It does not make untrusted content safe, and prompt injection from repository files
is "expected local-agent risk".[^pi-security] The subagent example loads project-defined agents
only when asked, and confirms before running them in an untrusted project.[^pi-subagent]

The maintainers' own instructions to agents working on the repository assume several sessions
editing one working tree at once. Each agent commits only the files it changed, stages explicit
paths, never runs commands that discard others' work (such as `git add -A`, `reset --hard`,
`stash` or `clean`), resolves conflicts only in its own files, and never
force-pushes.[^pi-agents][^pi-prompts]

## A specification tested race by race

The specification lists 38 invariants and a catalogue of races; each race "has exactly two
durable histories", and each is tested in both orders with commits held by test-only
gates.[^pi-harness] Three rules of the test plan stand out:

- **Recovery.** Each crash position is tested by closing, reopening and driving, then comparing
  against an uninterrupted run; running recovery twice from the same point is "not
  sufficient".[^pi-harness]
- **Write order.** A wrapper around storage records every transaction's writes in order and
  checks them against the transaction tables, catching, for example, an effect that starts
  before its intent.[^pi-harness]
- **Convenience calls.** They must produce byte-identical durable state to the equivalent
  primitive calls.[^pi-harness]

Behaviour against real models is checked separately, by evals that run the full agent in
throwaway directories and keep each session's record.[^pi-evals]

The runtime was also simplified deliberately. The first passes removed 704 lines (13%); a later
stage removed the machinery for detecting lost ownership, making every caller of `drive` an equal
observer. The rewrite kept each
step's visible order — prepare, publish intent, perform the effect, publish the outcome — and
ruled out "a generic Procedure interface, runner, scheduler, graph, callback plan, or dependency
facade".[^pi-simplification]

## Limits

These are design documents, not measurements; they report no performance or reliability
numbers. The specification states its own gaps: telemetry spans are declared but mostly not
emitted, search is design only, snapshot compaction of the JSONL backend is not implemented, and
the storage format is still changing without migrations.[^pi-harness] The document also records
a contradiction it resolved in favour of the code, over the order of writes in the final
transaction.[^pi-harness] Subagents and plan mode are examples, not the product. Pi is a
single-user local agent, so its session model is one writer per session; how it would extend to
a graph of tasks across machines is not addressed.[^pi-harness][^pi-security] The corpus copy is
a selection of 62 files, not the source code.

[^pi-readme]: Earendil, *Pi Agent Harness* v0.85.1, README.
[^pi-agents]: Earendil, *Pi Agent Harness* v0.85.1, AGENTS.md — rules for parallel agents and git.
[^pi-harness]: Earendil, *AgentHarness — implementation specification*, Pi v0.85.1 — §0.2–§0.3
    system model and stores; §0.6 non-goals; §0.9 implementation status; §3.2 operation state;
    §3.7 assistant generation; §3.8 tools; §3.9 summary generation; §3.11 inbox; §3.13 terminal
    transactions; §4.2 effect gate; §4.5 recovery; §4.6 abort; §4.7 close; §4.8 faults; §5.6
    hooks; §5.7 execution blocks; Part 9 invariants, races and test tiers.
[^pi-tool-durability]: Earendil, *Tool durability — implementation handoff*, Pi v0.85.1 —
    "Problem"; "Goals"; "Bash policy"; "Flue-style `step.do`"; "Cancellation".
[^pi-simplification]: Earendil, *Existing AgentHarness runtime simplification*, Pi v0.85.1 —
    "Implementation status"; "Concurrency model"; "Stage 5".
[^pi-agent-readme]: Earendil, *pi-agent-core* README, Pi v0.85.1 — steering and follow-up queues.
[^pi-compaction]: Earendil, *Compaction & Branch Summarization*, Pi v0.85.1 coding-agent docs.
[^pi-security]: Earendil, *Security*, Pi v0.85.1 coding-agent docs.
[^pi-containerization]: Earendil, *Containerization*, Pi v0.85.1 coding-agent docs.
[^pi-subagent]: Earendil, *Subagent Example*, Pi v0.85.1 — README and `agents/scout.md`.
[^pi-plan-mode]: Earendil, *Plan Mode Extension*, Pi v0.85.1 — README.
[^pi-evals]: Earendil, *Pi evals*, Pi v0.85.1 — README.
[^pi-prompts]: Earendil, Pi v0.85.1, maintainers' prompt templates — `wr.md`.
