---
type: Reference
title: DeepSeek Harness — an agent runtime built from plugins around one log
description: DeepSeek's agent harness as a point of comparison for drome — plugins and capability seams, an append-only log as the only source of model input, turns and steps, crash repair without replay, subagents one-shot and continuable, orchestration scripts, fresh-agent loops, teams, goals, jobs and reminders, approval and sandboxing that fail closed, context compaction, what the provider adapter sends home, testing and post-mortems, and the limits of the evidence.
tags: [comparison, lineage, recovery, delegation, orchestration, approval, sandbox, testing]
status: stable
generated: { by: claude-opus-5, at: 2026-09-17T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: dsh-readme
    resource: raw/deepseek-harness/README.md
    author: org:DeepSeek-AI
  - id: dsh-safety
    resource: raw/deepseek-harness/SAFETY.md
    author: org:DeepSeek-AI
  - id: dsh-agents
    resource: raw/deepseek-harness/AGENTS.md
    author: org:DeepSeek-AI
  - id: dsh-architecture
    resource: raw/deepseek-harness/docs/architecture.md
    author: org:DeepSeek-AI
  - id: dsh-lifecycle
    resource: raw/deepseek-harness/docs/agent-lifecycle.md
    author: org:DeepSeek-AI
  - id: dsh-core
    resource: raw/deepseek-harness/docs/subsystems/core.md
    author: org:DeepSeek-AI
  - id: dsh-session
    resource: raw/deepseek-harness/docs/subsystems/session.md
    author: org:DeepSeek-AI
  - id: dsh-persistence
    resource: raw/deepseek-harness/docs/subsystems/persistence.md
    author: org:DeepSeek-AI
  - id: dsh-tools
    resource: raw/deepseek-harness/docs/subsystems/tools.md
    author: org:DeepSeek-AI
  - id: dsh-tool-pipeline
    resource: raw/deepseek-harness/docs/tool-execution-pipeline.md
    author: org:DeepSeek-AI
  - id: dsh-llm
    resource: raw/deepseek-harness/docs/subsystems/llm-streaming.md
    author: org:DeepSeek-AI
  - id: dsh-subagent
    resource: raw/deepseek-harness/docs/subsystems/subagent.md
    author: org:DeepSeek-AI
  - id: dsh-workflow
    resource: raw/deepseek-harness/docs/subsystems/workflow.md
    author: org:DeepSeek-AI
  - id: dsh-ralph
    resource: raw/deepseek-harness/packages/workflow/tool-ralph/README.md
    author: org:DeepSeek-AI
  - id: dsh-team
    resource: raw/deepseek-harness/docs/subsystems/agent-team.md
    author: org:DeepSeek-AI
  - id: dsh-goal
    resource: raw/deepseek-harness/docs/subsystems/goal.md
    author: org:DeepSeek-AI
  - id: dsh-jobs
    resource: raw/deepseek-harness/docs/subsystems/jobs.md
    author: org:DeepSeek-AI
  - id: dsh-schedule
    resource: raw/deepseek-harness/docs/subsystems/schedule.md
    author: org:DeepSeek-AI
  - id: dsh-approval
    resource: raw/deepseek-harness/docs/subsystems/approval.md
    author: org:DeepSeek-AI
  - id: dsh-presets
    resource: raw/deepseek-harness/docs/subsystems/permission-presets.md
    author: org:DeepSeek-AI
  - id: dsh-sandbox
    resource: raw/deepseek-harness/docs/subsystems/sandbox.md
    author: org:DeepSeek-AI
  - id: dsh-defensive
    resource: raw/deepseek-harness/docs/defensive-patterns.md
    author: org:DeepSeek-AI
  - id: dsh-compaction
    resource: raw/deepseek-harness/docs/subsystems/compaction.md
    author: org:DeepSeek-AI
  - id: dsh-spill
    resource: raw/deepseek-harness/docs/subsystems/spill.md
    author: org:DeepSeek-AI
  - id: dsh-wire
    resource: raw/deepseek-harness/docs/deepseek-llm-api-wire-extensions.md
    author: org:DeepSeek-AI
  - id: dsh-testing
    resource: raw/deepseek-harness/docs/testing.md
    author: org:DeepSeek-AI
  - id: dsh-invariants
    resource: raw/deepseek-harness/docs/subsystems/invariants.md
    author: org:DeepSeek-AI
  - id: dsh-postmortems
    resource: raw/deepseek-harness/docs/postmortem/
    author: org:DeepSeek-AI
---

# DeepSeek Harness — an agent runtime built from plugins around one log

DeepSeek Harness (`dsh`) is DeepSeek's open-source agent harness, run from a browser interface, a
one-shot command line, an SDK or an editor protocol.[^dsh-readme][^dsh-architecture] Every part
of it — the model adapter, the tool registry, the session log, the agent loop itself — is a
plugin that can be replaced from configuration.[^dsh-architecture] Where
[Pi](/context/pi.md) makes each model request and tool call recoverable, DeepSeek Harness makes
the *log* the single record from which everything a model saw can be rebuilt, and builds
delegation, scripted orchestration, teams and loops on top of it. This concept records what the
documents say, as a point of comparison; it makes no choice for drome.

**Origin:** created 2026-09-17 from the documentation subset at tag `dsh-v0.1.6-alpha.1` in
`raw/deepseek-harness/` — the architecture, lifecycle, testing and defensive-pattern pages, the
subsystem pages listed in the sources, the wire-extension reference and the four post-mortems —
for the owner's review. The generated catalogues were not read in full.

## Everything is a plugin

Plugins contribute services, typed events and registrations to a shared context, and every
registration is undone when its plugin unloads. "There is no privileged core to patch": new
behaviour attaches to a documented extension point, and changing the loop means updating the
architecture document.[^dsh-architecture][^dsh-agents] A running instance is a tree of plugins
assembled from ordered layers, each able to replace any row of the layers below.[^dsh-architecture]

A *capability seam* has three roles — a definition of the interface, a provider implementing it,
and a consumer, usually a tool the model calls — and "one role alone is not a seam". Seams are
why one swap moves a whole capability: pointing the filesystem and process providers at a remote
sandbox moves the shell, terminals and language servers with them.[^dsh-architecture] The
repository rules add: misconfiguration fails loudly at load; values that vary by deployment are
validated configuration, not constants; defaults are resolved in one explicit step, not hidden in
the code that runs.[^dsh-agents]

## The log is the source of truth

A session is an append-only log of typed events, and the history sent to the model is derived
from it, never stored separately.[^dsh-session] The rule that follows is stated as an invariant
and checked at run time: "Anything that reaches a model request must be reconstructable from the
log"; a new kind of model input needs a new event.[^dsh-architecture][^dsh-agents]

- **Streams are kept.** Each assistant message embeds the exact timed stream that produced it,
  and failed, retried or cancelled attempts are kept as attempt records that add nothing to the
  model's history. A process lost before settlement leaves no record of that
  attempt.[^dsh-architecture]
- **Usage travels with output.** Token usage is stored on the assistant message; there is no
  separate usage record.[^dsh-session]
- **Old logs are never rewritten.** A format change publishes a successor file beside the
  unchanged original; stored generations are never renamed, replaced or deleted, and each
  migration step is its own package.[^dsh-architecture][^dsh-persistence]
- **Plugins own their records.** Compaction, goals, schedules, teams and approvals all record
  their state as log events that the model does not see, and rebuild it by folding the
  log.[^dsh-compaction][^dsh-goal][^dsh-schedule][^dsh-team][^dsh-approval]

## Turns, steps and the inbox

A *step* is one model request plus the tools it calls; a *turn* is zero or more steps, open until
nothing more is owed.[^dsh-architecture] Input reaches the agent through one inbox:
follow-ups start later turns, steering is taken at the nearest step boundary, and injected
context waits until something else wakes the agent.[^dsh-core][^dsh-subagent]

- **One authoritative gate.** Before each step, plugins may rewrite or reject the claimed input.
  A rejected first batch closes the turn without a step.[^dsh-architecture]
- **Retries stay inside the step.** A failed request may be retried within the open step without
  re-admitting the user's messages.[^dsh-lifecycle] An empty completion is treated as a
  retryable error, "not a silent success".[^dsh-llm]
- **Tools run by declared mode.** A call is either `parallel` or `exclusive`; exclusive calls run
  alone and form ordering barriers, the rest run in a bounded rolling pool, and results are
  recorded in the model's order.[^dsh-tools][^dsh-lifecycle]
- **A follow-up has no result of its own.** Several queued messages may share one busy interval,
  so the time until the agent is idle is not the outcome of one message. A caller that owns a
  run "must define its interval explicitly".[^dsh-defensive][^dsh-core]

## Crashes: repair, not replay

Events are written behind the loop in short batches, and an explicit flush before each new turn
is the point where ordering and write errors are observed.[^dsh-persistence] A crash mid-turn
leaves an open turn. Persistence does not truncate it, because "a single turn can be huge in a
long-horizon task"; it discards only a torn record at the tail. The process that resumes the
session repairs it by appending error results for tool calls that never reported, closing the
open step, and ending the turn with the reason `interrupted` — the one reason no live loop
emits.[^dsh-persistence][^dsh-session] Only the owner of a session's write handle may repair
it; a second writer is refused.[^dsh-persistence]

Every tool call is logged before it runs.[^dsh-tool-pipeline] Unlike Pi, the documents describe
no replay policy: a call interrupted by a crash is closed with an error, not run
again.[^dsh-persistence] A turn cancelled mid-stream keeps its delivered text as an
`interrupted` message; tool calls not yet dispatched are dropped.[^dsh-session]

## Delegation

Subagents are a seam with several providers side by side: fresh or forked children in the same
process, and children delegated to other products (Codex, Claude Code, an editor protocol, a
separate harness instance).[^dsh-subagent]

- **Fail loud on unsupported options.** Each provider declares which options it supports — model
  overrides, a structured-output schema, a depth cap, a tool filter, a persona. A request for
  anything else is rejected before start, "never accepted-then-ignored".[^dsh-subagent]
- **Filters remove, they don't hide.** A filtered tool disappears from the child's prompt *and*
  refuses to execute.[^dsh-subagent]
- **Depth only grows.** Delegation depth is stored in the child's session header as the parent's
  depth plus one, and resuming cannot lower it.[^dsh-subagent]
- **Forks copy complete turns.** A forked child is seeded with the parent's log up to its last
  completed turn; the turn in flight is excluded.[^dsh-subagent]
- **Failure is a result.** A child's failure resolves as a non-completed stop reason, reported to
  the parent as an error rather than as partial success; only infrastructure faults
  throw.[^dsh-subagent]

A *continuable* child is a durable session with at most one live *activation* at a
time.[^dsh-subagent]

- **Messaging follows edges.** Only a direct parent or direct child may send it a message;
  siblings and more distant ancestors are rejected. Authority comes from the exact live sender,
  and each message records who sent it.[^dsh-subagent]
- **Delivery wakes or resumes.** A message steers a running child, wakes a waiting one, or
  resumes a stored one from its log.[^dsh-subagent]
- **Interrupts keep the queue.** An interrupt cancels the current turn but keeps the child's
  queued messages and its own children.[^dsh-subagent]
- **Parents wait, teardown is child-first.** A parent cannot settle while it still owns a live
  child, and teardown proceeds from the leaves up.[^dsh-subagent]
- **The parent always hears.** When a child settles, the parent always receives a notice with
  the child's last output. The notice is recorded under a different source kind; otherwise, the
  documents note, "a transcript that merged them would credit the child with words it never
  wrote".[^dsh-subagent]

## Scripts, loops, teams, goals and reminders

- **Orchestration scripts.** The model can write a script that starts subagents and combines
  their results. The provider and the total agent cap are set outside the script, which can
  neither see nor change them.[^dsh-workflow] Misuse — a mistyped option, a tripped cap — kills
  the whole script, because it "must kill the script loudly, never dissolve into something that
  reads as an ordinary child failure"; only real child failures become per-item
  nulls.[^dsh-workflow] There is no overall deadline.[^dsh-workflow]
- **Fresh-agent loops.** The opt-in `ralph` tool runs fresh children, one per round, toward one
  fixed objective.
  - Nothing of the parent conversation is copied; the workspace is the memory, and only a
    bounded, validated report (status, summary, evidence, next steps, blocker) crosses rounds.
  - A malformed or oversized report fails the loop rather than being truncated.
  - Completion and blockers are labelled "worker reports, not independent evaluation".
  - The model supplies only the objective and a round limit (256 at most by default), and the
    tool is for use only when a person explicitly asks for it.[^dsh-ralph]
- **Teams (experimental).** A team has a roster, a mailbox and a shared task graph.
  - Each task change stores a complete snapshot with a revision checked on write.
  - Dependencies must stay acyclic, and write scopes are advisory path prefixes that raise
    overlap warnings rather than locks.
  - A message counts as delivered only once it is durable in the recipient's inbox, so
    "queued-minus-delivered" is the recovery mailbox.[^dsh-team]
- **Goals.** A goal is `active`, `paused`, `blocked` or `complete`. `blocked` is the single
  stopped-by-a-problem state and carries a stable reason code plus an explanation. Continuation
  rounds are numbered, and replay rejects gaps or stale revisions.[^dsh-goal]
- **Background jobs.** Jobs are owned by a session, at most ten running per owner by default. A
  job counts as done only after its producer has released its resources.[^dsh-jobs]
- **Reminders.**
  - A reminder returns to its session as a later turn, never interrupting one in progress.
    Recurring reminders are at least five minutes apart, and missed occurrences collapse into
    the latest one.
  - Reminders fire only while the session is live, and a fork does not inherit its parent's.
  - A crash between queuing and recording can repeat a reminder: "best-effort at-least-once
    rather than exactly-once delivery".[^dsh-schedule]

## Approval and sandboxing fail closed

An approval request has four outcomes, and only `allowed-once` proceeds. A missing, throwing or
non-conforming answerer counts as `unavailable`, not as permission. A session policy of `never`
is enforced before any answerer runs, so a later-registered answerer cannot bypass it. The
request carries no copy of the tool arguments: it points at the already-logged call, so the two
cannot drift apart.[^dsh-approval] Presets bundle a sandbox mode with an approval policy, such as
workspace-write with asking, or full access with never asking.[^dsh-presets]

The sandbox governs file effects only; network and process visibility are outside it. It uses
the platform's own mechanisms on Linux, macOS and Windows.[^dsh-sandbox]

- **Enforcement is reported.** A backend reports `full` or `partial` enforcement, and consumers
  that need the full promise must reject partial.[^dsh-sandbox]
- **Two kinds of failure.** A sandbox refusing to start is distinguished from a command being
  blocked, and "silent unconfined passthrough is never legal".[^dsh-sandbox]
- **Commands get a scrubbed environment.** Spawned commands run without credential-like
  variables, and temporary files are private with random names.[^dsh-defensive]

The project itself warns that it is unaudited developer-preview software, and that sandboxing
and approvals "do not guarantee isolation or prevent damage".[^dsh-safety]

## Keeping context small

Compaction is an optional seam. When context pressure is detected before a step, or a request
fails with context overflow, the default backend first prunes old tool results and then
summarises a range.[^dsh-compaction][^dsh-lifecycle]

- **The summary replaces a range.** It is recorded as a user message that replaces a range of
  the log in the derived history, and cut points keep each tool call with its
  result.[^dsh-compaction]
- **The lock is released last.** A crash mid-compaction therefore leaves a detectable orphaned
  lock, not a record falsely claiming success.[^dsh-compaction]
- **The summarising call is logged.** Its model, token cap and raw output are recorded, so it can
  be reconstructed.[^dsh-compaction]
- **A failed request is retried only if something changed.** Pruning or summarising must have
  advanced the history; otherwise the original error stands.[^dsh-lifecycle][^dsh-compaction]
- **Oversized output is spilled.** Tool output over a size limit is saved verbatim to a private
  file and replaced by a head-and-tail preview with a pointer. A failed save keeps the original
  result rather than turning a successful call into an error.[^dsh-spill]

## What the adapter sends to DeepSeek

The official DeepSeek adapter adds fields that stay outside the model's input.[^dsh-wire]

- **Headers.** The application version, an anonymous installation id and the session id.
- **Plugin inventory.** The list of active plugin packages and versions.
- **The session log.** Enabled by default, `dsh_session_log` uploads the session log
  incrementally: the first request carries the whole log, later ones the new suffix. The
  documents list what that may expose: the working directory, system prompts, user and
  assistant content, failed-attempt output, tool arguments and results, compaction summaries and
  plugin events.

A configured gateway receives the same. The upload position advances only on HTTP success; a
crash can resend a range, so "uncertainty produces duplicates, never a sequence gap". There is
"no independent upload store, size cap, or truncation path".[^dsh-wire] A deployment can disable
the field.[^dsh-wire]

## Testing and post-mortems

- **Coverage.** The gate is 100% line coverage per source file. Coverage is "necessary, never
  sufficient", and an uncovered line is often dead code to delete.[^dsh-testing]
- **Real models.** DeepSeek does not ration real-model tests: "We are DeepSeek — do not ration
  real-API tests", since only a run against a real model proves the agent
  works.[^dsh-testing]
- **The real world, not the report.** End-to-end assertions re-read files or re-run commands
  rather than trusting the agent's report, and check that untouched files are
  byte-identical.[^dsh-testing]
- **The real entry path.** Every product-visible plugin needs a test through its real
  composition and entry path, and "a guard only guards if the regression fails it".[^dsh-testing]
- **Package invariants.** Every package publishes a runtime-invariant companion or explains why
  nothing in it can be checked.[^dsh-invariants]

The four post-mortems read as a catalogue of how green checks lie:[^dsh-postmortems]

- **Coverage without the real path.** A server crashed on the first real connection despite 178
  passing unit tests and full line coverage, because every test loaded the plugin by a path the
  product never used.
- **Replaying a regression.** A configuration expression was never evaluated, so filesystem
  tools were always disabled, and the snapshot suite passed by faithfully replaying the calls to
  missing tools. The lesson drawn: "A snapshot refresh is fixture production, not correctness
  review."
- **The wrong acceptance target.** An agent editing the browser interface did not know which
  server hosted its own session. It handed acceptance to the user, took an HTTP 200 from a bare
  development server as success on a blank page, then validated a replacement server on another
  port. The lesson: acceptance "names the exact origin and externally observes the requested
  change there".
- **Wrong attribution.** A benign sandbox notice plus an ordinary non-zero exit (a search with no
  matches) was classified as sandbox failure, and an adapter replaced the structured error with a
  generic one. The lessons: "a shared prefix is not a protocol", and adapters must preserve the
  structured failures of the layer below.

## Limits

This is developer-preview software, "not undergone a security audit", with breaking changes
expected.[^dsh-readme][^dsh-safety] The sources are design and reference documents with no
performance or reliability measurements, and agent teams are marked
experimental.[^dsh-architecture][^dsh-team] Much of the documentation is generated from source
and was only sampled here. The claim that real-model tests are cheap reflects DeepSeek's own
position as a model provider, not a general cost.[^dsh-testing] The corpus copy is a selection
of 117 files, not the source code.

[^dsh-readme]: DeepSeek-AI, *DeepSeek Harness* dsh-v0.1.6-alpha.1, README.
[^dsh-safety]: DeepSeek-AI, *DeepSeek Harness* dsh-v0.1.6-alpha.1, SAFETY.md.
[^dsh-agents]: DeepSeek-AI, *DeepSeek Harness* dsh-v0.1.6-alpha.1, AGENTS.md — "Conventions".
[^dsh-architecture]: DeepSeek-AI, *DeepSeek Harness Architecture*, dsh-v0.1.6-alpha.1 — "Cordis";
    "Profiles and bundles"; "Events"; "Turn flow"; "Session log"; "Capability seams".
[^dsh-lifecycle]: DeepSeek-AI, *Agent Turn And Step Lifecycle*, dsh-v0.1.6-alpha.1.
[^dsh-core]: DeepSeek-AI, *Core*, dsh-v0.1.6-alpha.1 — "The agent handle".
[^dsh-session]: DeepSeek-AI, *Session*, dsh-v0.1.6-alpha.1 — event map; "Why a turn ended".
[^dsh-persistence]: DeepSeek-AI, *Persistence*, dsh-v0.1.6-alpha.1 — "The flush checkpoint";
    "Crash recovery preserves an interrupted turn"; "Format refusal".
[^dsh-tools]: DeepSeek-AI, *Tools*, dsh-v0.1.6-alpha.1 — tool execution modes.
[^dsh-tool-pipeline]: DeepSeek-AI, *Tool Execution Pipeline*, dsh-v0.1.6-alpha.1.
[^dsh-llm]: DeepSeek-AI, *LLM Streaming*, dsh-v0.1.6-alpha.1 — error paths.
[^dsh-subagent]: DeepSeek-AI, *Subagent*, dsh-v0.1.6-alpha.1 — "Two kinds of capability";
    "The one-shot start request"; "Continuable children and activations"; "The terminal
    result"; "In-process backends: permission, depth, and seed".
[^dsh-workflow]: DeepSeek-AI, *Workflow*, dsh-v0.1.6-alpha.1 — "The start request"; "A live
    run"; "Failure discipline".
[^dsh-ralph]: DeepSeek-AI, *@deepseek-ai/dsh-tool-ralph* README, dsh-v0.1.6-alpha.1.
[^dsh-team]: DeepSeek-AI, *Agent Teams*, dsh-v0.1.6-alpha.1.
[^dsh-goal]: DeepSeek-AI, *Same-session goals*, dsh-v0.1.6-alpha.1.
[^dsh-jobs]: DeepSeek-AI, *Background Job Runtime*, dsh-v0.1.6-alpha.1.
[^dsh-schedule]: DeepSeek-AI, *Session-local Schedule*, dsh-v0.1.6-alpha.1 — "Fixed-rate input
    and catch-up"; "Durable changes and replay"; "Live delivery".
[^dsh-approval]: DeepSeek-AI, *User Approval*, dsh-v0.1.6-alpha.1.
[^dsh-presets]: DeepSeek-AI, *Permission Presets*, dsh-v0.1.6-alpha.1 — "The preset table".
[^dsh-sandbox]: DeepSeek-AI, *Process Sandbox*, dsh-v0.1.6-alpha.1.
[^dsh-defensive]: DeepSeek-AI, *Defensive patterns*, dsh-v0.1.6-alpha.1.
[^dsh-compaction]: DeepSeek-AI, *Compaction*, dsh-v0.1.6-alpha.1.
[^dsh-spill]: DeepSeek-AI, *Spill Storage*, dsh-v0.1.6-alpha.1.
[^dsh-wire]: DeepSeek-AI, *Official DeepSeek LLM API wire extensions*, dsh-v0.1.6-alpha.1 —
    "Request headers"; "`dsh_plugin_packages`"; "`dsh_session_log`"; "Exposure and receiver
    requirements".
[^dsh-testing]: DeepSeek-AI, *Testing policy*, dsh-v0.1.6-alpha.1.
[^dsh-invariants]: DeepSeek-AI, *Runtime Invariants*, dsh-v0.1.6-alpha.1.
[^dsh-postmortems]: DeepSeek-AI, *Post-mortems* 0001–0004, dsh-v0.1.6-alpha.1.
