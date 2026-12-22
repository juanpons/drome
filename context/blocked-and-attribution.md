---
type: Design
title: Blocked tasks, escalation and failure attribution
description: The blocked state that keeps tasks autonomous, how it differs from a stalled (dead) task, the error taxonomy that decides what happens next, and how output contracts make it possible to attribute a failure to the task that caused it.
tags: [architecture, scheduling, failure, escalation, contracts]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: day-1
    resource: raw/google-sdlc/Day_1_v3.md
    author: org:Google
  - id: day-2
    resource: raw/google-sdlc/Day_2_v3.md
    author: org:Google
  - id: day-3
    resource: raw/google-sdlc/Day_3_v3.md
    author: org:Google
  - id: day-4
    resource: raw/google-sdlc/Day_4_v3.md
    author: org:Google
  - id: day-5
    resource: raw/google-sdlc/Day_5_v3.md
    author: org:Google
  - id: hermes-kanban
    resource: raw/hermes/docs/user-guide/features/kanban.md
    author: org:Nous Research
  - id: hermes-delegation
    resource: raw/hermes/docs/user-guide/features/delegation.md
    author: org:Nous Research
  - id: who-and-when
    resource: raw/multi-agent/which-agent-causes-failures.tex
  - id: mast
    resource: raw/multi-agent/mast-why-multi-agent-systems-fail.tex
  - id: gdpval
    resource: raw/evaluation/gdpval-evaluating-ai-model-performance-real.tex
  - id: llmcompiler
    resource: raw/multi-agent/llmcompiler.tex
  - id: flashevolve
    resource: raw/execution-parallelism/flashevolve-accelerating-agent-self-evolution-asynchronous.tex
  - id: tracelab
    resource: raw/serving-concurrency/tracelab-characterizing-coding-agent-workloads-llm.tex
---

# Blocked tasks, escalation and failure attribution

A task that cannot proceed is **blocked**: it suspends, preserves its state, and releases its
slot. Resolution is attempted by the system first. A human is asked only when the system
cannot resolve it.

**Origin:** design conversation of 2026-09-10. Terms revised 2026-09-14: what this concept
first called a "stall" is now **blocked**, and **stalled** means a dead task. Revised
2026-09-16: FlashEvolve's staleness policies recorded under invalidation; the token cost of
waiting on a person, from TraceLab; what a failure classifier would face, from MAST; the
limits of attribution methods, from Who&When.

## Terms: blocked and stalled

| | **Blocked** | **Stalled** |
|---|---|---|
| Meaning | Stopped, and waiting on something named: an answer, a resolver, another task | Dead: making no progress and waiting on nothing |
| Can continue | **Yes** — resumes from its checkpoint once the cause is resolved | **No** |
| How it is known | Declared, by the task or by a gate | Detected by the scheduler, from the absence of progress |
| What happens next | It is resolved | It is recovered, according to its kind |

Recovery from a stall depends on the task's [kind](/context/derivation-and-effect-tasks.md).
A stalled derivation is discarded and run again. A stalled effect has an **unknown**
outcome, because nobody can tell which of its side effects happened. Hermes Agent meets
exactly this: a child running when the process restarts is not resumed, and "its attempt
becomes `unknown` because Hermes cannot prove which side effects happened".[^hermes-delegation]

The words match Hermes's own usage. Its kanban board has a resumable `blocked` status
("Block → unblock → re-run"), while a wedged background subagent is force-finalised with a
terminal `stalled` event.[^hermes-kanban][^hermes-delegation]

## One state, three triggers

Being blocked unifies three mechanisms the Google papers treat separately:

| Trigger | What it is elsewhere |
|---|---|
| Open question — the task is underspecified | Day 2's unbounded-domain problem: an agent that must pause, consult, and resume[^day-2] |
| Repeated failure | Day 4's circuit breaker — the retry doom-loop becomes a blocked task instead of burning tokens until someone notices[^day-4] |
| Loss of trust | Day 4's "stateful quarantine" — revoke the ability to act while preserving memory intact for analysis, rather than killing mid-thought[^day-4] |

That three unrelated needs collapse into one primitive is the main argument that it is the
right primitive.

Prior art is **not** Spark, which has no suspend state. It is durable-workflow engines:
Airflow's deferrable operators and triggerer, Temporal's wait-for-signal, Step Functions'
`waitForTaskToken`. A task defers, frees its worker, and resumes on an external event. Among
agent systems, Hermes Agent's kanban board is the closest: a blocked card can be commented on by
a human or another agent, unblocked, and re-run.[^hermes-kanban] How its runs end, how blocks
are typed and when repeated blocks escalate are recorded in [Hermes](/context/hermes.md). How a
single agent run records a durable wait, and leaves the decision of when to resume it to the
host, is recorded in [Pi](/context/pi.md).

## What being blocked costs

Checkpointing stops being a safety extra and becomes mandatory: a blocked task must be
rehydratable — context, partial work, and position in the graph. Day 4 already recommends a
version-control checkpoint before any codebase modification, so the checkpoint doubles as
the resume point.[^day-4]

Waiting on a person also costs tokens. Serving systems cache a session's context only for a
while. In TraceLab's coding-agent trace, the cache served 95.7% of re-read tokens overall but
84.4% on steps a user started; misses appeared once a pause passed 5 minutes, and after an
hour almost every step missed and re-read its whole context at the fresh-input
price.[^tracelab] The authors' upper bound attributes 45.9% of fresh-input tokens, and 12.8%
of total cost, to such pauses. Keeping the cache longer trades storage for hits: a 1-minute
window gave an 85.4% hit rate with 0.74× as much suspended cache as active; 5 minutes about
94% at about 1.9×; an hour 98.6% at 5.07×.[^tracelab]

Blocked tasks also need **expiry**. A blocked task holds resources and holds up its
subgraph; independent branches keep running, but nothing should stay blocked forever
waiting on an answer that never comes.

## Error taxonomy — what happens next

Escalating to a stronger model is right for exactly one failure class. The taxonomy matters
more than the mechanism:

| Class | Response |
|---|---|
| Transient / infrastructure | Retry, same model |
| Capability-limited | Escalate to a stronger model |
| Underspecified | **Block** — resolve agentically, ask a human only if unresolved |
| Policy-denied | Fail closed |

Two rules fall out:

- **Escalate on capability failure; block on specification failure.** A stronger model does
  not supply what the spec leaves out: given prompts stripped of context, GPT-5 did worse and
  "struggled to figure out context",[^gdpval] and agents that proceed on wrong assumptions
  instead of asking are a failure mode of their own.[^mast] Whether escalating is *worse* than
  blocking — a more confident wrong answer at a premium price — is open; see
  [Retry does not fit non-deterministic work](/context/problems/identical-retry.md).
- **Escalation must never route around a guardrail.** A policy-denied task fails closed;
  it never gets retried with more authority.

A **stalled** task is not in this table. A stall says nothing about the work, only that the
worker is gone; it is recovered as described under Terms.

### Open: who classifies a failure

The taxonomy is only as good as the classification feeding it, and who does that is not
decided. The options stay open, alone or combined:

- **The failing task declares it.** Hermes Agent's kanban works this way: a worker that stops
  gives a typed reason — `needs_input`, `capability`, `transient`, or a `dependency` wait —
  which map closely onto the classes above.[^hermes-kanban]
- **The scheduler infers it**, from the trajectory, the error, or the task's history.
- **A deterministic rule assigns it**, from the error type or the gate that fired.
- **A combination**, for example with the strictest answer winning, as proposed for
  establishing a task's [kind](/context/derivation-and-effect-tasks.md).

The difficulty is real whichever way it goes. MAST, a taxonomy of multi-agent failures, warns
that "similar surface behaviors (e.g., missing information) can stem from different root
causes".[^mast] A self-declared class is cheap but comes from the party least able to judge
its own failure; an inferred one needs the kind of trace reading that
[attribution research](#output-contracts-localise-failures) finds unreliable.

MAST gives a first view of what a classifier would face. Of the failures it observed, about
44% were of system design, 32% of misalignment between agents and 24% of verification. Three
modes bear directly on this concept: agents **proceeding on assumptions instead of asking for
clarification** (6.8%) — exactly the path to being blocked that was missing; **repeating
steps** (15.7%), the retry loop a circuit breaker should catch; and **not recognising when to
stop** (12.4%) or **stopping too early** (6.2%). Profiles differed by framework, by model and by
difficulty — MetaGPT had 60–68% fewer design and misalignment failures than ChatDev but 1.56×
as many verification failures — and verification failures appeared in successful runs as well
as failed ones. Classifying a whole trace proved workable where locating a step does not: an
o1 annotator given MAST's definitions and a few examples agreed with human experts at
κ = 0.77, against κ = 0.88 among the experts, for about $1.80 per trace.[^mast]

The resolver is itself a task and can therefore be blocked. It needs a bounded escalation
depth, and it must differ from the blocked task in context or authority — otherwise it is
the same agent failing the same way at greater cost.

## Deciding when to involve a human

"Only when truly necessary" is the whole product. Too eager and Day 5's approval fatigue
returns — micro-approvals become reflexive clicks.[^day-5] Too reluctant and the system
autonomously decides things a person should have.

This predicate must not be a model judgment call. Day 5's Policy Server is the right shape:
a **deterministic structural layer** that escalates a declared risk class no matter what any
model thinks, with a semantic layer beneath it for the ambiguous remainder.[^day-5]

## When the bad input came from upstream

A task may be blocked because its input — a previous task's output — is unusable.

**The danger is the task that does *not* block.** A weak model fails visibly and teaches
you something. A strong model quietly repairs the input, infers what was meant, patches the
gap, and emits a plausible result. The upstream defect is now invisible and inherited by
everything downstream. This is Day 1's 80% problem carried to a graph: it looks right, so
nobody looks.[^day-1] Whether escalating to a smarter model makes this more likely is open;
see [Failure lands on the wrong node](/context/problems/misattributed-failure.md).

**Rule: a task must never silently compensate for a bad input.** Repairing upstream output
is a declared action, never something a model does on initiative.

### Output contracts localise failures

Every task declares a contract on what it emits — schema, invariants, cheap checkable
properties — validated **at the producer's boundary**. Then a faulty producer fails at
itself, attribution is trivial, and the consumer never sees the garbage. This is a schema on
a Spark DataFrame doing exactly this job, and Day 3's "Reviewer & Gate" node type: a
deterministic gate that halts execution when validation fails.[^day-3] It is also the cheapest
available signal.

**Contracts are essential, not tidy.** The alternative — reading the trace afterwards to decide
who was at fault — performs badly. On the Who&When benchmark, built from 127 multi-agent
systems, the best automated method identified the responsible agent 53.5% of the time and the
decisive step 14.2% — headline figures; per setting, 51–57% and 3.5–25.5% — and "even SOTA
reasoning models, such as OpenAI o1 and DeepSeek R1, fail to achieve practical usability". Human
annotators were themselves uncertain on roughly 15–30% of cases, as read from a figure; the
text gives no number.[^who-and-when] A contract turns
attribution from a judgment over a log into a check at a graph edge.

The methods trade one kind of accuracy for another. Reading the whole log at once found the
agent best and the step worst — below random on the generated systems; reading it step by
step found the step best and the agent worst. Every method did better when told the correct
answer, and worse as logs grew, to near zero at 93–130 steps. Choosing the agent from the
whole log and then stepping through only that agent's turns reached 57.0% and 12.3%, at
149,000 tokens against 17,000 for a single pass. Reasoning models — o1, DeepSeek R1 — did no
better than GPT-4o.[^who-and-when]

### Open: what an output contract is

Essential, and not yet designed. These options stay open:

- **What it checks.** Structural properties — schema, invariants, forbidden paths — are cheap,
  but they can be superficial. MAST found verifiers that "perform only superficial checks,
  despite being prompted to perform thorough verification, such as checking if the code
  compiles", and that adding a check against the high-level task objective raised task success
  by 15.6 points on its ProgramDev benchmark — 32 tasks.[^mast] Whether a contract also carries
  objective-level checks, and how those are kept cheap, is open.
- **Who writes it.** The task's author, the planner that created the task, the consumer that
  depends on the output, or a generated contract that is then reviewed.
- **Where it is validated.** At the producer's boundary, which is the position above; at the
  consumer's; or at both.
- **What a violation maps to** in the error taxonomy, and whether the producer, the scheduler or
  a deterministic rule decides that.
- **How contracts relate to attribution** for the defects no contract catches — below.

One measured split bears on where contracts would meet failures. Of LLMCompiler's failures on
ParallelQA, 8% came from the planner, 64% from executing tasks and 28% from composing the
final answer. The planner's typical error was structural — wiring the wrong task's output into
a later task — in a plan format that already declares input and output types for every
action.[^llmcompiler]

### Backward attribution for the residue

Some defects are only visible downstream — "is this plan coherent" often surfaces only when
something tries to execute it. For those, the consumer is blocked, the scheduler attributes
the fault to the producer, and the producer is re-derived. Two things make it work:

- **The consumer's complaint is evidence.** The re-run carries *why* the output could not be
  used. That is a far stronger input than the original request — the same move as Day 5's
  "produce a failing test before you fix it", applied across a graph edge.[^day-5]
- **Re-derive, never loop.** Re-running A yields A′, and a new consumer depends on A′. The
  graph grows; it never cycles, and lineage records that A′ supersedes A.

Often the cheapest repair is not re-derivation at all but **promoting the runner-up** from
the producer's discarded branches — see
[Speculation and fuse](/context/speculation-and-fuse.md).

Two further possibilities, both open. Who&When defines a decisive error counterfactually: the
error whose correction turns the failure into a success — though its annotators judged that
correction rather than testing it.[^who-and-when] drome can *run* that
counterfactual — re-derive the producer, or promote its runner-up, and observe whether the
consumer then succeeds — where a benchmark can only estimate it from a log. And the same
study found attribution "more effective … at a statistical level than at an instance level",
so attribution that is unreliable for one failure may still be useful in aggregate, per
model or per task class.

### Invalidation

If A′ replaces A, everything that already consumed A is stale. Re-running a whole subtree
can cost more than the original run, so the scheduler needs a **materiality check** — is A′
meaningfully different from A — before invalidating downstream work.

FlashEvolve measures one way to run that check. Its asynchronous self-evolution loop stamps
every queued item with the version of the shared artifact pool it was derived from, so the
gap between that and the current version is a free staleness signal. It compares three
policies for stale items:

- **Continue regardless** — no work is lost, but outdated updates may reach the pool.
- **Discard past a version gap** — protects the pool, and wastes the tokens already spent.
- **Reflect and patch** — an LLM reads the stale item together with every pool update made
  since, judges it orthogonal, already subsumed or conflicting, and either patches it against
  the current state or discards it.

On IFBench the first two ended at similar scores. Reflecting and patching did best, reaching
94.3% within 30 minutes, and the authors trace many of its gains to patched items that kept
transferable principles and dropped task-specific detail.[^flashevolve] Their framing matches
the consumer's complaint above: a stale item written in language is inspectable evidence, not
merely late work.

The evidence is thin: one benchmark, no confidence intervals, the other two policies' scores
shown only in a figure, and every artifact a derivation — a prompt, a playbook, harness code.
The paper also does not say which policy its main results used.

Where the stale subtree contains an [effect task](/context/derivation-and-effect-tasks.md)
that has already fired, invalidation is not a cost question but a correctness one: that node
cannot be re-run at all.

[^day-1]: Day 1, *The New SDLC With Vibe Coding* — the 80% problem; errors that look right
    and pass basic tests.
[^day-2]: Day 2, *Agent Tools & Interoperability* — bounded vs unbounded domains, the GOTO
    problem in agentic architecture.
[^day-3]: Day 3, *Agent Skills* §7 — node types, "Reviewer & Gate".
[^day-4]: Day 4, *Vibe Coding Agent Security and Evaluation* — Denial of Wallet, circuit
    breakers, checkpoints, stateful quarantine.
[^day-5]: Day 5, *Spec-Driven Production Grade Development* — approval fatigue, the hybrid
    Policy Server; a failing test or reproduction before any fix.
[^hermes-kanban]: Hermes Agent v2026.9.7, *Kanban* — "Kanban vs. `delegate_task`"
    (resumability: "Block → unblock → re-run; crash → reclaim"); "Event reference"
    (`blocked` and `dependency_wait` kinds).
[^hermes-delegation]: Hermes Agent v2026.9.7, *Subagent Delegation* — "Stall Detection for
    Background Subagents" and "Lifetime and Durability".
[^who-and-when]: Zhang et al., *Which Agent Causes Task Failures and When?* (arXiv
    2505.00212v3) — abstract; Problem Formulation (decisive errors); Decisive Error
    Annotation; Overall Performance; Findings 4–7; Strong Reasoning Model.
[^mast]: Cemri et al., *Why Do Multi-Agent LLM Systems Fail?* (arXiv 2503.13657v3) — the
    taxonomy and its prevalences; FC2, inter-agent misalignment; FC3, task verification, and
    its ProgramDev intervention; "Enabling Scalable Annotation"; appendix sections on LLMs and
    architectures, correlation with success, and annotator cost.
[^gdpval]: Patwardhan et al., *GDPval: Evaluating AI Model Performance on Real-World
    Economically Valuable Tasks* (arXiv 2510.04374) — appendix "Under-contextualized GDPval".
[^llmcompiler]: Kim et al., *An LLM Compiler for Parallel Function Calling* (arXiv
    2312.04511) — appendix "Failure Case Analysis" and "Pre-defined LLMCompiler Planner
    Prompts".
[^flashevolve]: Hu et al., *FlashEvolve: Accelerating Agent Evolution with Asynchronous Stage
    Orchestration* (arXiv 2605.08520) — "Staleness-Aware Data Handling"; "Ablation Studies",
    comparison across staleness handling methods.
[^tracelab]: Zhu et al., *TraceLab: Characterizing Coding Agent Workloads for LLM Serving*
    (arXiv 2606.30560) — "Prefix Cache": hit rate, eviction time, storage trade-off, cost of
    human thinking time.
