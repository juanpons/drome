---
type: Policy
title: Derivation tasks may be duplicated; effect tasks may not
description: The invariant that makes speculation safe — tasks that derive may be run many times, killed and discarded; tasks that act on the world run exactly once, gated.
tags: [architecture, safety, invariant, scheduling]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: day-4
    resource: raw/google-sdlc/Day_4_v3.md
    author: org:Google
  - id: spark-rdd-guide
    resource: raw/spark/docs/rdd-programming-guide.md
    author: org:Apache Software Foundation
  - id: mapreduce
    resource: raw/spark/papers/mapreduce-osdi04.txt
    author: org:Google
  - id: rdd
    resource: raw/spark/papers/rdd-nsdi12.md
  - id: hermes-delegation
    resource: raw/hermes/docs/user-guide/features/delegation.md
    author: org:Nous Research
  - id: specbox
    resource: raw/execution-parallelism/specbox-speculative-sandbox-scheduling-efficient-llm.tex
  - id: race-sched
    resource: raw/execution-parallelism/harmonizing-real-time-constraints-long-horizon.tex
  - id: sagallm
    resource: raw/multi-agent/sagallm-context-management-validation-transaction-guarantees.tex
---

# Derivation tasks may be duplicated; effect tasks may not

Every task in drome is classified as one of two kinds, and the classification is enforced
structurally rather than left to a model's discretion.

| | **Derivation** | **Effect** |
|---|---|---|
| Produces | A value: a plan, a diff, a summary, an answer | A change in the world: a commit, an email, an API write |
| May be run N times in parallel | **Yes** | **No** |
| May be killed mid-flight | Yes | No |
| Output may be discarded | Yes | Meaningless — it already happened |
| Re-derivable | Yes | No |
| Requires an explicit gate | No | **Yes** |

**Origin:** design conversation of 2026-09-10, prompted by asking what breaks if
[speculation](/context/speculation-and-fuse.md) is applied to every task. **Revised
2026-09-14:** the precedent was misattributed to Spark's transformation/action split; see
below. **Revised 2026-09-16:** preparing for an effect is distinguished from the effect, from
SpecBox; stage-then-commit validated against the incumbent, from RACE-Sched.

**Revised 2026-09-17:** compensation for effects that cannot be staged, from SagaLLM.

## The precedent, and what it is not

It is tempting to call this Spark's transformation/action split. **It is not.** Spark does
not make an action's side effects happen once. Its own guide limits the guarantee to
accumulators, and only inside actions: "For accumulator updates performed inside actions
only, Spark guarantees that each task's update to the accumulator will only be applied once
… In transformations, users should be aware of that each task's update may be applied more
than once if tasks or job stages are re-executed."[^spark-rdd-guide] Tasks inside an action
are retried and speculated like any others, so a side effect written from one can happen
more than once.

The real precedent is older and has two parts.

- **Duplication is safe because nothing is shared and mutable.** The RDD paper credits
  immutability for making backup copies of slow tasks possible at all: "Backup tasks would be
  hard to implement with DSM, as the two copies of a task would access the same memory
  locations and interfere with each other's updates."[^rdd]
- **Exactly one attempt reaches the world, through a commit.** MapReduce runs every attempt
  against private temporary files, then renames: "the reduce worker atomically renames its
  temporary output file to the final output file … the final file system state contains just
  the data produced by one execution of the reduce task." For anything else a task does to
  the world, "we rely on the application writer to make such side-effects atomic and
  idempotent".[^mapreduce]

That is drome's line in its original form: attempts may multiply as long as they write
nowhere shared, and what reaches the world passes through one gated step.

## Why this is the load-bearing invariant

Every attractive property of drome's scheduler — fan-out to several models, killing losing
branches, fusing survivors, re-deriving after an upstream failure — is *unsafe without this
line*. Run three models on "produce a diff" and the worst case is two wasted derivations.
Run three models on "send the notification" and three notifications go out.

So the classification is not metadata. It is the thing the deterministic structural layer
exists to enforce, and the question it answers is not only *may this task call this tool*
but **may this task have been run more than once**.

Without the line, even ordinary recovery goes wrong. Hermes Agent does not resume a delegated
child that was running when its process restarted: "Its attempt becomes `unknown` because
Hermes cannot prove which side effects happened."[^hermes-delegation] (More in
[Hermes](/context/hermes.md).) Pi's agent runtime makes the same uncertainty explicit: each
tool declares whether it may be replayed, and one that may not receives an "interrupted" result
instead of a second run — recorded in [Pi](/context/pi.md). DeepSeek Harness logs every tool
call before it runs and, after a crash, closes an unanswered call with an error rather than
running it again — recorded in [DeepSeek Harness](/context/deepseek-harness.md). Knowing a
task's kind is what lets a scheduler tell a [stalled](/context/blocked-and-attribution.md)
derivation, which can simply be run again, from a stalled effect, whose outcome has to be
established first.

## Preparing is not acting

The line falls between *acting* and everything before it. SpecBox, a runtime that starts
tool sandboxes before an agent has issued the call, states its correctness boundary in
exactly those terms: preparation makes an environment ready but runs no side-effecting work
until the agent commits the call, and warm-ups that go unused are discarded.[^specbox]
Readiness for an effect can be speculated; the effect cannot.

A wrong guess then costs only resources. Starting sandboxes ahead of need peaked at 49.4 GiB
of memory, against 40.4 GiB for starting them on demand and 80.6 GiB for keeping every
sandbox warm.[^specbox] The boundary is asserted rather than tested, and the paper's threat
model excludes malicious agents and sandbox escapes.

## Undoing effects that already happened

Where an effect cannot be staged, the database answer is the *saga*: split a long operation into
steps that each commit on their own, give every step a compensating action, and on failure run
the compensations of the completed steps in reverse order. SagaLLM applies it to agent
workflows.[^sagallm]

- **A dependency graph limits the undo.** Each step records its inputs, outputs, reasoning and
  compensation, and a graph of which steps depend on which, under what conditions, determines
  the smallest set of steps a failure affects.[^sagallm]
- **The checker is not the worker.** A separate validation agent checks each output before it
  is committed, and each message between agents before it is delivered. It is kept to a small
  context so that it does not lose track itself.[^sagallm]
- **The compensations are generated.** Where a classical saga has hand-written compensations,
  SagaLLM has the models write the state schema, the log schema and the compensation logic, and
  validates them.[^sagallm]

Its travel-planning case studies show why. After a mid-plan disruption, models forgot
constraints stated earlier in the same thread, and one model rescheduled actions that had
already happened — losing track, in the authors' words, of "immutable past events". Another
added a 30-minute traffic buffer nobody asked for.[^sagallm] The evidence is four case studies
rather than a benchmark, and the compensations themselves are model output, so an undo can be
as wrong as the step it undoes. For drome, a compensation is itself an effect task, gated like
any other.

## Consequences for graph shape

- **Effects belong late.** Anything downstream of a re-derivable node may itself be
  re-derived; an effect that has already fired cannot be. Pushing effects toward the leaves
  keeps the re-derivable region large.
- **An effect downstream of a re-derived producer is a hazard**, not merely a cost. If a
  producer is replaced, consumers are stale — and a stale consumer that already acted
  cannot be rolled back by re-running it. See invalidation in
  [Blocked tasks and attribution](/context/blocked-and-attribution.md).
- **Effect tasks are where human gating belongs**, because they are the only tasks whose
  mistakes are not recoverable by recomputation. Day 4's high-stakes-action pattern —
  explicit elicitation, a plain-language summary of what is about to happen, and a
  deliberate confirmation instead of a reflexive approve button — applies here and nowhere
  else.[^day-4] Gating derivations instead is how a system rebuilds approval fatigue while
  believing it is being careful.

## Open

- Whether a third kind is needed for **reversible effects** (a commit on a scratch branch,
  a write to a disposable sandbox) that are effects but cheaply undoable. Treating them as
  derivations is unsafe; treating them as effects may be needlessly restrictive. One
  candidate among others: **stage, then commit** — let an effect run as a derivation into
  private staging, and make only the final commit the effect. MapReduce's temporary file and
  atomic rename is that shape;[^mapreduce] so is Hermes Agent's worktree isolation, where each
  delegated child works "on its own branch" and the parent "reviews or merges each
  branch".[^hermes-delegation] RACE-Sched adds validation against the incumbent before the
  commit: a background LLM writes candidate scheduling rules, each is compiled in a
  restricted environment and replayed against the live rule on the same scenarios, and only
  an accepted candidate reaches the running system, through an atomic pointer swap — the live
  rule keeps running throughout.[^race-sched] Its quality results were measured with
  execution serialised for reproducibility, so the asynchronous form is argued rather than
  measured. Not decided.
- How a task's kind is established: declared by the task author, inferred from the tools it
  is permitted, or both with the stricter answer winning.

[^day-4]: Day 4, *Vibe Coding Agent Security and Evaluation* — Zero Ambient Authority,
    elicitation and the "Vibe Diff" for high-stakes actions.
[^spark-rdd-guide]: Apache Spark 4.2.0, *RDD Programming Guide* — "Accumulators".
[^rdd]: Zaharia et al., *Resilient Distributed Datasets* (NSDI '12) — §2.3, advantages of
    the RDD model.
[^mapreduce]: Dean & Ghemawat, *MapReduce* (OSDI '04) — §3.3, "Semantics in the Presence of
    Failures" (p. 5); §4.5, "Side-effects" (p. 7).
[^hermes-delegation]: Hermes Agent v2026.9.7, *Subagent Delegation* — "Lifetime and
    Durability"; "Worktree Isolation".
[^specbox]: Zhang et al., *SpecBox: Speculative Sandbox Scheduling for Efficient LLM Agent
    Serving* (arXiv 2607.23933) — "Implementation", execution boundary and correctness;
    "End-to-End Performance", resource footprint.
[^race-sched]: Cao et al., *Harmonizing Real-Time Constraints and Long-Horizon Reasoning: An
    Asynchronous Agentic Framework for Dynamic Scheduling* (arXiv 2605.29262) —
    "Methodology"; "Ablation Studies", serialised execution protocol.
[^sagallm]: Chang and Geng, *SagaLLM: Context Management, Validation, and Transaction Guarantees for
    Multi-Agent LLM Planning* (PVLDB; arXiv 2503.11951) — "System Requirements"; "Compensation
    and Recovery Mechanisms"; "Experiments".
