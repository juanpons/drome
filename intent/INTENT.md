# drome — intent

**Status: verified by the owner, 2026-09-23.** First drafted by claude-sonnet-5 at the owner's
direction, 2026-09-17. Revised by claude-opus-5 on 2026-09-18, after the owner chose among the
alternatives: see "The chosen direction". Concept-level intent — the candidates in
[CANDIDATES.md](CANDIDATES.md), grouped by the `context/` concepts they rest on — is not yet
mapped in. That happens as specifications are written. See
[Context, intent, specs](/context/context-intent-specs.md) for how the three layers relate.

## The bet

drome's premise: **most agent failures are harness failures, not model failures** — a
missing tool, a vague rule, an absent guardrail, a context window full of noise — so the
leverage is in the scaffolding around the model, not in waiting for the next release. This is
stated as a falsifiable premise, not a feature request: if agent reliability turns out to be
dominated by model capability and the harness is incidental, drome is solving a problem the
next model release dissolves. See
[Harness failures are misdiagnosed as model failures](/context/problems/harness-not-model.md).

drome measures its own premise rather than assuming it: at each new model it re-checks which
harness functions still add anything (#18). See [ALTERNATIVE-1](ALTERNATIVE-1.md), "The premise
is measured".

## What drome will do

drome will schedule agent tasks as a **lineage-tracked DAG** — defined precisely in
[DAG.md](DAG.md):

- Tasks pass references, not payloads, between nodes.
- Tasks run without human attention by default.
- A failed task is re-derived afresh, from a checkpoint, rather than retried or resumed; the
  result is a replacement, and lineage records what it superseded. Because two runs of
  the same agent task give different answers, re-running is never merely a repeat — it is
  another sample, which is what makes speculation and fuse (running several attempts and
  selecting or synthesising among them) worthwhile rather than wasteful.
- An effect on the world is never run speculatively or more than once, and an effect whose
  outcome is unknown is surfaced, never guessed.

This rests on three `context/` concepts that intent/ will turn into committed choices,
concept by concept, as CANDIDATES.md is worked through:

- [Execution model](/context/execution-model.md) — the DAG, and lineage as a record of
  provenance rather than a means of recovery
- [Speculation and fuse](/context/speculation-and-fuse.md) — many attempts, one survivor (or
  one synthesis)
- [Derivation and effect tasks](/context/derivation-and-effect-tasks.md) — the invariant that
  makes duplicate execution safe

## What drome addresses

drome exists to resolve the failure modes named in
[Problems drome intends to resolve](/context/problems/index.md): the verification bottleneck,
autonomy dying at the first ambiguity, retry that doesn't fit non-deterministic work,
misattributed failure, context spent as though free, invisible cost, ambient authority,
guardrails written as prose, and the missing path from production experience back into the
harness — all downstream of the premise above.

## What drome also is

drome is a deliberate first attempt, for its own team, at **spec-driven development and an
agentic SDLC**: specs come before code, and the process — how context, intent and specs
relate, how sources get distilled into concepts, how choices get made and reviewed — matters
as much as the scheduler that results. See
[Context, intent, specs](/context/context-intent-specs.md).

## The chosen direction

Decided by the owner, 2026-09-18, after weighing the four alternatives against fit to the
[use cases](use-cases/README.md) and against [differentiation](DIFFERENTIATION.md) from the
references.

### Three decisions, not one

The alternatives answer different questions, so the choice is made per question:

| Question | Chosen | From |
|---|---|---|
| **What a client submits** | A declared job — a graph, with fixed values or ranges for drome to choose within — carrying a **sealed acceptance contract** and a **budget**. drome returns the artifact with a **receipt** | [ALTERNATIVE-1](ALTERNATIVE-1.md), with the contract and receipt of [ALTERNATIVE-3](ALTERNATIVE-3.md) |
| **What runs inside a node** | drome's own agent loop, or a program, inside an execution unit drome fences: its own container, a model gateway, tools served by drome, and a network closed to everything else | ALTERNATIVE-1's decision of 2026-09-17, kept. The fence is common to every alternative |
| **What is specified and built first** | The node's guarantees, stated as testable invariants; the front door last | [ALTERNATIVE-2](ALTERNATIVE-2.md) |

### What is taken from each

- **ALTERNATIVE-1 is the spine.** Declarations behind one API with MCP, CLI and Python
  clients; layered policies over a base policy nothing can relax; node kinds and output
  contracts; failure classes; labels; blocked tasks as questions; durability; kinds of
  declaration; schedules; identity and secrets; cost; run-time decisions within declared
  bounds; growth; context as a budget; structural guardrails; projects.
- **From ALTERNATIVE-3, now:**
  - **The acceptance contract is sealed.** An ordered cascade of deterministic checks, then a
    calibrated judge, then a person, written by the requesting side and fixed at admission.
    The work may not edit its own evaluator. It may propose an amendment, which goes back to
    the contract's author.
  - **The receipt is a deliverable.** Every artifact that leaves drome leaves with what
    established it: the checks passed and their versions, the attempts behind it, its cost,
    the models and serving configuration of each step, and, explicitly, **what was not
    checked**.
  - **Budget is spent, not only capped.** Within the ranges a declaration leaves open, drome
    allocates the budget to width, model tier, escalation and stopping.
- **From ALTERNATIVE-3, later.** A plan written by drome from a goal, by a skill first and a
  trained model once there is history, and an optimiser over measured per-class statistics.
  Both wait until the ledger holds enough completed work to judge them against hand-written
  plans at equal spend (#111, #200). A declaration with a single planner node that grows the
  graph is the route by which they arrive.
- **From ALTERNATIVE-2.** The order of specification and build, and its adoption test: a
  mechanism from the corpus enters only if it is specified enough to reimplement, survives
  non-determinism, and can be checked by a test that fails when it breaks. Every mechanism is
  restated over drome's own objects.

### In reserve

[ALTERNATIVE-4](ALTERNATIVE-4.md) — drome drives existing harnesses inside its fence — is kept
in reserve, not rejected. Nothing in the chosen direction closes it off: the fence it needs is
the fence drome builds anyway, and what executes inside a node is specified as a replaceable
part. It is reopened if the owner decides to run its admission test.

### What the choice rests on

- **drome's novelty is the same under every alternative.** Lineage that records replacement and
  staleness for non-deterministic work, fuse over samples of one task, layered policies with
  labels that follow lineage, and a budget summed across a graph. The chosen direction keeps all
  of it. See [DIFFERENTIATION.md](DIFFERENTIATION.md).
- **The sealed contract and the receipt are what the use cases ask for.** UC5's doctors ask
  "why this dose"; UC7 needs checks the job building it cannot write or weaken; UC4's judges reward the
  record of the agent work; UC1 ships provenance with its release.
- **Guarantees are expensive to get wrong; the front door is not.** An effect run twice cannot
  be undone, and a lineage record that cannot explain two different runs cannot be repaired
  later. A submission format can change in a release.
- **The optimiser is deferred because of cold start.** With no history it is worse than a
  competent hand-written plan, and UC4, a hackathon, would never give it any.

## Next

Specifications, in the order ALTERNATIVE-2 sets: the node and its invariants first, then two
nodes and an edge, then width and fuse, then the graph, then the front door. The falsification
tests each alternative proposes are not yet run.

## Not in this document

- **Use cases** — concrete scenarios of drome in use — go in [use-cases/](use-cases/README.md).
- **The alternatives** — the chosen spine, what was taken from the others, and the one held in
  reserve — are in `ALTERNATIVE-*.md`.
- **How drome differs from the corpus it rests on** goes in `DIFFERENTIATION.md`.
- **Concept-level choices** (fan-out width, fuse modes, model tiering, and the rest of
  CANDIDATES.md) are mapped in as specifications are written.
