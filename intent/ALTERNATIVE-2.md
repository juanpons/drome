# Alternative 2 — mechanisms, not implementations: drome's own code against an inventory of invariants

**Status: verified by the owner, 2026-09-23.** Written by claude-opus-5 at the owner's
direction, 2026-09-17. It
replaces an earlier draft in this slot, rejected by the owner the same day, which proposed
forking Hermes's board and Pi's harness into drome and diverging from there. What survives of
that draft is recorded under "The rejected version" below, because two of its findings hold
whichever way this goes.

**Adopted in part, 2026-09-18.** The owner chose a consolidation of Alternatives 1, 2 and 3.
This alternative's contribution is its **order** — invariants and the node first, the front
door last — and its **adoption test** for mechanisms taken from the corpus. See
[INTENT.md](INTENT.md), "The chosen direction".

This alternative keeps **drome's own agent loop** — the decision
[ALTERNATIVE-1](ALTERNATIVE-1.md) recorded and [ALTERNATIVE-3](ALTERNATIVE-3.md) kept — and
makes it the subject rather than a footnote. Where those two alternatives argue about **what a
client submits**, this one argues about **what the runtime must guarantee**, and holds that the
second question is the expensive one.

**What is evidence and what is not.** Every mechanism below is cited to a `context/` concept,
which cites its source. What no source states is marked as reasoning. Nothing in `raw/` covers
container runtimes, so the runtime commitments in "What this commits to" are reasoning, as the
Kubernetes analogy is in ALTERNATIVE-1.

## In one paragraph

drome writes all of its own code, and takes from the corpus the one thing that transfers
without a licence: **mechanisms, stated as invariants drome can test.** The corpus is unusually
good for this, because the systems drome is compared against specify themselves as invariants
rather than as narratives — Pi's effect gate, DeepSeek Harness's log rule, Hermes's one-owner-
per-status, SpecBox's preparation boundary, SagaLLM's compensation order, Comparator's
verifier-controlled statement. Each is a sentence that can be reimplemented in a page and
checked by a test. This alternative's content is therefore an **inventory**: for each function
drome needs, the best-specified mechanism in the corpus, what drome's version of it is, what is
deliberately not taken, and what nothing in the corpus supplies. Its build order follows from
that: **one node that holds every invariant, before any front door** — because a submission
format is cheap to change and a runtime that loses effects is not.

## The rejected version, and what survives it

The owner rejected forking the adopted systems. Three findings from that draft hold anyway, and
are used below rather than repeated:

1. **Pi's durability is worth having only at the world boundary.** [DAG.md](DAG.md) makes the
   unit of recovery "*re-derive differently, from a checkpoint*", so for a **derivation** a total
   restart point buys nothing a container restart does not. For an **effect** the same mechanism
   is drome's central invariant. The asymmetry survives; only the forking goes.
2. **No two components may own the same scope.** Task state, run state, derivation state and
   isolation answer different questions, and a mechanism taken from a source that conflates two
   of them has to be split before it is adopted. This is why DeepSeek Harness's log arrives here
   as a *rule about lineage* rather than as a second session store.
3. **Ideas are unlicensed, and that widens the corpus enormously.** Forking could only draw on
   three MIT repositories. Taking mechanisms draws on all 393 references — including the ones
   with no code at all: Fugu, Conductor and TRINITY are trained coordinators, Hermes's
   self-evolution repository has no licence detected, and the Navier–Stokes method exists only as
   a blog post. Under this alternative none of that matters.

## The disagreement with Alternatives 1 and 3

**1. Both settle the front door first, and the front door is the cheap part.** ALTERNATIVE-1
chooses declarations; ALTERNATIVE-3 chooses obligations and contains ALTERNATIVE-1 as the pinned
case. Both are *translations* into the same graph. A submission format can be replaced in a
release; an effect that ran twice cannot be un-run, and a lineage record that cannot explain why
two runs differ cannot be repaired later. The order of work should follow the cost of being
wrong.

**2. Both defer the runtime, which is where the corpus is most concrete.** ALTERNATIVE-1 lists
isolation, granularity, start-up cost, placement and egress as "options to define";
ALTERNATIVE-3 inherits them "unchanged". Meanwhile SpecBox measured sandbox start-up at 2–4
seconds and about 20 for heavy ones, measured three warm-pool strategies at 40.4, 49.4 and 80.6
GiB, and measured a 1 GB payload at 5.97 ms through shared memory against 1,873 ms through
JSON-RPC. That is the most directly actionable evidence in the corpus. ALTERNATIVE-1 cites the
start-up figure, but only as a question to settle; neither alternative uses the warm-pool or
transport measurements.

**3. "drome writes its own agent loop" is currently a decision without content.**
ALTERNATIVE-1 settled it in one sentence; ALTERNATIVE-3 assumes it. A decision to write
something is not a design for it. *(Since this was written, ALTERNATIVE-1 has specified parts of
the loop: context assembly, pruning and compaction under "Context as a budget", and an intent
and a settlement around every call under "Durability". Steps, turns, steering and tool-call
ordering remain unwritten.)* If the premise is that harness
failures dominate — [Harness failures are misdiagnosed as model failures](/context/problems/harness-not-model.md)
— then the loop's invariants deserve the same treatment ALTERNATIVE-3 gives to acceptance
contracts.

**What this is not.** It is not the candidate mapping that [INTENT.md](INTENT.md) sequences
after the alternatives settle. A candidate is a *choice about what drome does* (how wide to fan
out, which fuse mode); a mechanism here is *how a guarantee is made to hold*. The inventory
names the candidates each mechanism would discharge, and decides none of them.

## The adoption test

A mechanism enters the inventory only if it passes three tests. This is what stops an inventory
from becoming a reading list.

1. **Specified enough to reimplement.** The source states the mechanism, not just its effect.
   Pi's four crash points pass; Fugu's learned orchestration does not — it is weights, and its
   report gives no infrastructure description, no cost and no latency.
2. **Survives non-determinism.** Spark's speculation passes; Spark's lineage-based recovery
   fails, because it "works only because recomputation is deterministic". A mechanism that
   assumes a repeat gives the same answer is rejected or restated.
3. **drome can test that it holds.** If no failing test can be written, it is advice, not a
   mechanism, and it belongs in `context/` where it already is.

**The coherence gate.** Every adopted mechanism is restated over drome's four objects — **task,
artifact, lineage record, policy**. A mechanism that cannot be restated in those terms is
rejected however good it is, because that is the only defence against an inventory of fifteen
systems' habits. Hermes's profile memory is an example: it is a mechanism about a long-lived
assistant, and drome's tasks do not live long enough to own memory.

## The inventory

Cited to the concept; each row names the candidates it would discharge. "Not taken" is as
load-bearing as the rest.

### A. The node

| Function | Mechanism, as the source states it | From | drome's invariant | Not taken |
|---|---|---|---|---|
| Provenance of model input | "Anything that reaches a model request must be reconstructable from the log"; a new kind of model input needs a new event | [dsh](/context/deepseek-harness.md) | Nothing may enter a node's context that is not a resolved reference recorded in lineage. A new input kind is a new lineage record type, and the check runs in tests, not at run time | The log as a second source of truth; compaction and goals folding it (#179) |
| What a worker can see | "If it is not visible on `hermes kanban show <id>`, the worker cannot see it either" | [Hermes](/context/hermes.md) | A node's context is exactly the artifacts lineage says it read — enforceable here, where in Hermes it is a promise, because context is assembled from references (#26, #74, #85) | The fixed view itself: title, body, comments, parents' results |
| Unsupported options | A request for an option a provider does not support is "rejected before start, never accepted-then-ignored" | dsh | Any task field a runtime cannot honour is rejected at admission (#181) | — |
| Tool filtering | A filtered tool "disappears from the child's prompt *and* refuses to execute" | dsh | Removal is double: absent from the prompt, and refused at dispatch | — |
| Spawned work | Delegation depth is the parent's plus one, and "resuming cannot lower it" | dsh | Depth is derived from lineage, never asserted by a task; task creation is itself a recorded task (#221, #95) | In-process children |
| Capability swapping | A seam is a definition, a provider and a consumer — "one role alone is not a seam"; swapping the filesystem and process providers moves the shell, terminals and language servers with them | dsh | Model, filesystem, process and tool access are seams, so placement changes by swapping providers, not by editing nodes | The plugin tree and its layered assembly |
| Misconfiguration | Fails loudly at load; deployment-varying values are validated configuration; defaults resolve in one explicit step | dsh | Same, as drome's own rule — and the reason egress defaults can be stated once and audited |  — |

### B. Effects and the world

| Function | Mechanism | From | drome's invariant | Not taken |
|---|---|---|---|---|
| The effect gate | Every uncertain act sits between an **intent** commit and a **settlement** commit; of the four crash points, the two after intent leave the outcome **unknown** | [Pi](/context/pi.md) | Every effect task writes intent, acts, then settles. A crash between them yields `unknown`, never a guess, and an effect never runs twice | The 13 phases and the total restart point, for derivations — drome re-derives (#15) |
| Unknown outcomes | A child running when the process restarts is not resumed: "its attempt becomes `unknown` because Hermes cannot prove which side effects happened" | Hermes | Same word, same reason. A stalled effect is established, never re-run | — |
| Preparing versus acting | Preparation "makes an environment ready but runs no side-effecting work until the agent commits the call"; unused warm-ups are discarded | [SpecBox](/context/derivation-and-effect-tasks.md) | Readiness for any node, effects included, may be speculative; the act never is (#24, #53) | The paper's threat model, which excludes malicious agents and sandbox escapes |
| Undo | Saga: each step commits alone with a compensating action; on failure compensations run in reverse over the steps a dependency graph says are affected; a separate small-context validator checks each output before it commits | [SagaLLM](/context/derivation-and-effect-tasks.md) | Every unstageable effect declares its compensation before it runs, and a compensation is itself a gated effect (#218, #220) | Model-generated compensations trusted unchecked — "an undo can be as wrong as the step it undoes" |
| Immutable past | Models "rescheduled actions that had already happened", losing track of "immutable past events" | SagaLLM | A plan that reschedules completed work is rejected structurally (#219) | — |
| Authority | A task's authority comes from the scheduler's record of who created it, never from what a message claims | [Security](/context/security.md) | Same (#229), and every external effect lands in an append-only, tamper-evident record (#231) | — |

### C. The graph, readiness and growth

| Function | Mechanism | From | drome's invariant | Not taken |
|---|---|---|---|---|
| Readiness | Promote tasks whose parents are all done; claim each with a compare-and-swap inside an immediate transaction, so at most one claimer wins | Hermes | Same, over drome's own store. Readiness is derived from data dependencies only | The minute-long poll loop; drome's store signals readiness |
| Write contention | "Only one role may transition each status"; exactly one assignee, because two "would cause claim races and blur accountability" | Hermes | One owner per state transition, one executor per task. *n* attempts at one piece of work are *n* tasks converging on a fuse, not one task with *n* runners | Boards as the isolation boundary |
| Valid partial plans | A planner adds each node only with inputs from nodes already placed | [Communication topology](/context/communication-topology.md) | Every partial plan is a valid graph, so growth cannot create a cycle (#87, #12) | — |
| Plans as artifacts | A plan is emitted as a machine-checkable artifact and rejected before dispatch if it does not parse or validate; Conductor rewards an unparseable workflow with zero; LLMCompiler's planner caused 8% of failures, typically by wiring the wrong output into a later task | Communication topology, [Execution model](/context/execution-model.md) | A plan is validated structurally before anything is dispatched, and parse failures are counted per planner (#11, #90) | A learned planner, for now — that is ALTERNATIVE-3's argument, not a mechanism |
| Growth from inside | An admin agent splits a task, creates a group per subtask and writes their procedures; admins check output formats and restart agents that stall or loop | [MegaAgent](/context/execution-model.md) | Task creation is a recorded task; a failed task may be split, and the executor's own report of success is not proof (#194, #221) | The message queue between groups, and the OS analogy |
| Unrolling loops | Consulting a role again is a new node reading the earlier one's output | DAG.md, topology | No edge ever points backwards (#84) | — |

### D. Context and transport

| Function | Mechanism | From | drome's invariant | Not taken |
|---|---|---|---|---|
| Transport | Large outputs move through shared memory with a fixed-size reference on the control channel: 1 GB in 5.97 ms against 1,873 ms through JSON-RPC, nearly flat as payloads grow | SpecBox | The control channel carries references and status only (#26). Shared memory applies where node and store share a host, which the measurement assumes | Reuse of stored tool results for non-deterministic calls — SpecBox reuses only deterministic ones |
| Artifacts not dialogue | Passing each step's refined artifact onward, never the dialogue, keeps the last agent's context linear rather than quadratic in agents; networks above a thousand agents ran | [MacNet](/context/execution-model.md) | Downstream tasks receive artifacts, never transcripts; the transcript stays retrievable through lineage for attribution (#74) | Nothing — but MacNet's failure is inherited as a risk: in deep chains agents lost track of distant predecessors and artifacts rolled back to earlier versions |
| Reuse | A stored result is a sample of a particular serving configuration; approximate cache reuse has changed greedy-decoded outputs | SpecBox, [TokenDance](/context/serving-agent-workloads.md) | A reused output is recorded as a reused sample, never as a fresh run (#27), and lineage records the serving configuration (#57, #213) | — |
| Pauses cost tokens | Cache served 95.7% of re-read tokens overall but 84.4% on user-started steps; misses appear past 5 minutes and almost everything misses after an hour; 1 minute gave 85.4% at 0.74× suspended cache, 5 minutes ~94% at ~1.9×, an hour 98.6% at 5.07× | [TraceLab](/context/blocked-and-attribution.md) | A blocked task holds cached context for a bounded window set by that trade-off, then resumes from a compact checkpoint (#41) | — |

### E. Width, fuse and verification

| Function | Mechanism | From | drome's invariant | Not taken |
|---|---|---|---|---|
| Duplicate the straggler | Speculative execution of slow tasks; first finisher wins | [Spark / LATE](/context/execution-model.md) | Available where answers barely vary (#14). Elsewhere duplicates are samples for a fuse, not a race | The recovery model built on determinism |
| Fuse as a cascade | Deterministic checks first, a judge only on the residue | [Speculation and fuse](/context/speculation-and-fuse.md) | Where a deterministic gate exists it decides; a model may only explain (#8, #30), with checks ordered by measured informativeness (#23) | — |
| A judge that cannot be argued past | The verifier fixes the statement; no axiom outside a permitted list; the untrusted file runs under a landrun sandbox; exported terms are re-checkable by an independent kernel | [Comparator](/context/openai-navier-stokes.md) | The producer of an artifact never controls its check, and the check runs outside the producer's execution unit | Lean itself, except where the work is proof |
| Judges are comparative | Unless calibrated, judges rank candidates rather than pronounce | Speculation and fuse | A fuse judge sees structured, attributed candidates and ranks them (#16, #34, #78) | A judge as the first filter |
| Checks earn trust | A check is itself tested for false positives; one found to pass wrong work is fixed before it is trusted again; code-producing tasks also produce an executable check, re-run on known-good output for flakiness | [Evaluating agents](/context/evaluating-agents.md) | Same (#125, #199) | — |
| Gates before the judge | A shell gate must pass before the judge is asked; its failing output becomes the next prompt; if nothing changed since it failed, the recorded failure is replayed rather than rerun | Hermes | Same, and the replay condition becomes a lineage question — the check result is keyed on its inputs' versions (#19) | **Inverted:** Hermes's broken judge fails open; drome's fails closed (#187) |
| Stopping | A job may end as soon as its result passes its checks, rather than after a fixed number of steps | Communication topology | Same (#94), with caps on depth and width per task class (#95) | — |
| Attempts seeing each other | Sparse by default, sparser for harder tasks; sharing sometimes misleads | Communication topology | Set per task class, from isolated to fully connected (#63) | — |

### F. Runtime and isolation

| Function | Mechanism | From | drome's invariant | Not taken |
|---|---|---|---|---|
| Where the boundary is | "A partial in-process sandbox would be easy to misunderstand as a security boundary"; isolation must come from the OS, a container or a VM | Pi | Isolation is the container's, never the loop's. Trust is never isolation (#177) | Pi's position that no sandbox is better than a partial one — drome has containers |
| Honest enforcement | Sandbox enforcement is reported as full or partial, and a sandbox failure is never reported as a task failure | dsh | Same (#188) | — |
| Start-up cost | Sandboxes took 2–4 s, and up to about 20 s for heavy ones; ahead-of-need peaked at 49.4 GiB against 40.4 on demand and 80.6 keeping everything warm | SpecBox | Warm preparation is gated on measured predictability and never competes with foreground work (#53) | Always-warm pools, at twice the memory |
| Cooperative scoping | Descendants cannot change the board even if they strip the task id — "cooperative runtime scoping, not OS confinement" | Hermes | Kept as a second layer *inside* the container, never as the boundary | It being the boundary |
| Egress | Every outbound call is checked against the trust boundary; content that must stay local stays local whatever confidence says | Security, [Model choice](/context/model-choice.md) | Enforced where traffic leaves the execution unit (#109, #189, #233) | — |

### G. Blocked, stalled and recovery

| Function | Mechanism | From | drome's invariant | Not taken |
|---|---|---|---|---|
| Durable waiting | A task defers, frees its worker, and resumes on an external event — Airflow's deferrable operators, Temporal's wait-for-signal, Step Functions' `waitForTaskToken` | [Blocked and attribution](/context/blocked-and-attribution.md) | Blocked is a first-class state; independent branches keep running | Spark, which has no suspend state |
| Who sets the alarm | The harness "never sets alarms, scans for abandoned sessions or leases work"; "the serving layer decides when to call again" | Pi | The node reports a durable wait; drome decides when to resume it. A wake-up names the operation it expects, so a stale one cannot touch a newer | — |
| Blocked versus stalled | A blocked card is commented on, unblocked and re-run; a wedged background child is force-finalised with a terminal `stalled` event | Hermes | The same two states, with recovery by kind: a stalled derivation is re-derived, a stalled effect is established | — |
| Expiry | Nothing should stay blocked forever | Blocked and attribution | Every blocked task carries an expiry | — |
| Repair, not replay | A crash leaves an open turn; persistence discards only a torn tail record, appends error results for calls that never reported, and ends the turn with a reason no live loop emits | dsh | A node's lineage is closed the same way, with a reason reserved for interruption, so an interrupted node is never mistaken for a failed one | Not truncating an open turn because "a single turn can be huge" — drome's unit is a task, not a turn |

### H. Cost, measurement and the critical path

| Function | Mechanism | From | drome's invariant | Not taken |
|---|---|---|---|---|
| Budgets as constraints | Maximise expected performance subject to token and latency budgets, with a cost tier per query under a hard cap | [AgentBalance](/context/model-choice.md) | Every task carries token-cost and latency budgets, and configurations are compared at equal budget, not by accuracy alone (#81) | — |
| What progress means | Work is valued by how much it shortens the expected critical path, from learned per-stage duration distributions | [TOPAS](/context/execution-model.md) | Scheduling values work by critical-path reduction (#60); work off the critical path does not bring completion closer | The learned distributions, until there is history |
| Cost has three parts | Accounting separates re-read context, fresh input and output | [Invisible cost](/context/problems/invisible-cost.md) | Same (#42), and budgets come from each class's distribution including its tail, not its average (#44) | — |
| One run is not a result | Stochastic results are reported with the number of attempts they took | Evaluating agents | Same (#224) | — |
| Usage travels with output | Token usage is stored on the assistant message; there is no separate usage record | dsh | Usage is a field of the lineage record for the step that incurred it — so a job's cost is a query, not a reconciliation | — |

### I. Learning and change

| Function | Mechanism | From | drome's invariant | Not taken |
|---|---|---|---|---|
| Change off the live path | Evolution runs outside the agent, mutates against evaluation sets, uses the test suite and benchmarks **as gates rather than as the fitness measure**, never changes a running session, and proposes changes only as pull requests | [Hermes self-evolution](/context/problems/no-feedback-to-models.md) | Changes to anything live are derived and validated off the live path; one atomic swap is the effect (#28) | Nothing to take as code: no licence is detected in the repository. The single validation was one skill and two held-out examples |
| Provenance of what an agent maintains | "Provenance is declared, never inferred"; autonomous maintenance touches only what is declared as its own; every mutation lands in an append-only ledger that allows undoing one change | Hermes | Same rule for anything drome rewrites about itself | The 30/90-day staleness policy, which is a product choice |
| Mid-run reallocation | Agents in groups communicating within the group, with insights cross-pollinated between groups; models changed under running work; groups reallocated and consolidated mid-run | [Navier–Stokes](/context/openai-navier-stokes.md) | Changing the model under running tasks is allowed, and lineage records which model produced each step (#213) | The scale, and the method — a blog post is the only account |

## What nothing in the corpus supplies

Recorded so the inventory is not mistaken for a complete design. drome invents these:

- **Lineage as provenance with replacement and staleness** (#19, #20, #27). No system in the
  corpus has a notion of an output superseded by a *different sample*; Spark's whole recovery
  story assumes the opposite, and MapReduce states the failure plainly — two consumers of one
  lost non-deterministic output may each have read a different recomputation.
- **Fuse over samples of one task.** Ensembling literature combines *models'* answers; the board
  gives one task one assignee. Fan-out converging on a fuse node is drome's own construction.
- **The policy layers**: a fixed base policy bounding the owner's policies bounding every job,
  checked at admission and enforced at run time.
- **Budget across a graph.** Hermes reports cost per session; Pi keeps a per-session ledger;
  neither sums a graph, and #42 and #44 need the sum.
- **Placement as a derived property**, if ALTERNATIVE-3's labels are adopted.
- **Orchestration.** The one part of drome the corpus supplies only as papers and weights.

## What this commits to that Alternatives 1 and 3 defer

The runtime, in the terms ALTERNATIVE-1 left open. *Reasoning, not evidence: nothing in `raw/`
covers container runtimes.*

- **Granularity: one execution unit per attempt.** Attempts are samples that must not see each
  other unless the topology says so (#63); sharing a unit would make that unenforceable.
- **Isolation: a container, with the loop's own checks inside it as a second layer**, never as
  the boundary.
- **Start-up: warm preparation, gated on measured predictability** (#53), against SpecBox's
  2–4 s and its 40.4 / 49.4 / 80.6 GiB comparison. Always-warm is rejected on memory.
- **Egress: enforced at the unit's boundary**, because the loop is not a security boundary.
- **Placement: units may span hosts.** Liveness is a lease against drome's store, never a local
  process id — the limit that confines Hermes's board to one host.
- **Transport: references on the control channel**, shared memory where unit and store share a
  host, a byte store where they do not.

## Build order

Invariant-first, and each stage is testable before the next exists.

1. **One node, fully invariant-checked.** A container, a seam for model and tool access, a
   lineage record that satisfies the provenance rule, and an effect gate with the four crash
   points tested — including the two that must yield `unknown`. No graph, no board, no front
   door: admission rules, policies, budgets and projects come last. The API itself starts at
   this stage, because the behaviour tests drive drome through it; decided by the owner,
   2026-09-22, in [code/PLAN.md](/code/PLAN.md), "An API from the first area, growing by
   section".
2. **Two nodes and an edge.** The reference store, artifacts by reference, staleness on
   replacement. This is where drome's own invention starts and the corpus stops helping.
3. **Width.** Fan-out, the deterministic head of the fuse cascade, attempts isolated by default.
4. **The graph.** Readiness, claiming, blocked and stalled, expiry, growth from inside.
5. **The front door.** Declarations, obligations, or both — by then the choice is a translation
   layer, and the argument between ALTERNATIVE-1 and ALTERNATIVE-3 can be settled on evidence
   rather than in advance.

The order is the claim. If it is right, the front door is the last cheap decision rather than
the first expensive one.

## The ten problems

| Problem | What this alternative does about it |
|---|---|
| Harness, not model | **It is the direct attack.** The premise says harness failures dominate; this alternative makes the harness's guarantees the artifact, and #18 still re-checks the premise at each release |
| Verification bottleneck | Partly: checks that earn trust (#125, #199) and a producer that cannot control its own check. The receipt is ALTERNATIVE-3's contribution and is not contradicted |
| Ambiguity ends autonomy | Blocked as a first-class state with an expiry, and durable waits whose resumption drome decides |
| Retry does not fit | Directly: re-derivation, `unknown` for effects, and recovery by kind |
| Misattributed failure | Helped: one provenance rule, one lineage store, checks at producer boundaries. This is where writing our own beats assembly, which would have had three log formats |
| Context spent as free | References not payloads, artifacts not transcripts, and the bounded cache window on blocked tasks |
| Invisible cost | Usage as a field of every lineage record, so a job's cost is a query |
| Ambient authority | Containers as the boundary, egress at the unit, authority from drome's record, honest reporting of partial enforcement |
| Prose guardrails | The inventory *is* the guardrails written as tests rather than prose. Every row's invariant is a failing test if broken |
| No feedback path | Hermes's evolution shape as precedent — gates rather than fitness, off the live path, proposed not applied |

## The seven use cases

Only where this reading differs from the one written under ALTERNATIVE-1.

- **UC1** — unchanged; the local model is a seam provider, which is the first case where seams
  pay for themselves.
- **UC2** — unchanged, but training inside the loop is finally answerable: it is an execution
  unit with a longer life and a heavier warm-up, priced by SpecBox's figures.
- **UC3** — **improved.** The trust boundary is enforced at one place, in code we wrote, and
  partial enforcement is reported as partial (#188). It is weaker than ALTERNATIVE-3's derived
  placement, which this alternative does not contradict.
- **UC4** — deadline and hard cap: budgets per task and cost as a lineage field give the cap a
  place to be enforced, but the optimiser that would spend it well is ALTERNATIVE-3's.
- **UC5** — the deterministic-gate rule (#30) is exactly what the case needs: measures decide,
  the model may only explain. The evidence a doctor reads is still ALTERNATIVE-3's receipt.
- **UC6** — **worse than the rejected assembly.** Recurrence has to be written; a forked goal
  loop would have supplied most of it. What survives is the mechanism list — a gate before the
  judge, replay of a recorded failure when nothing changed, self-pacing backoff — which is a
  smaller saving than the code would have been.
- **UC7** — the mechanism is available as precedent and needs no licence: gates rather than
  fitness, off the live path, changes proposed rather than applied.

## What it costs

- **Everything is written here.** No line of the assembly's saving remains. The mitigation is the
  build order, not a denial.
- **An inventory can rot.** Mechanisms cited to `context/` at v0.85.1, v2026.9.7 and
  dsh-v0.1.6-alpha.1 describe those versions. Upstream moves and our citations do not.
- **Reimplementation loses the corrections.** Pi's specification records a contradiction it
  resolved in favour of the code, and dsh ships four post-mortems. A reimplementation from the
  documents inherits the design and none of the lessons that are only in the diffs — and neither
  project's tests come with the documents.
- **It decides nothing about who schedules.** ALTERNATIVE-3's argument is untouched. If that
  argument is right, this alternative is its stage 0 rather than its rival — which is an honest
  reading and one the owner may prefer to the rivalry.
- **Discipline is the only enforcement.** Nothing makes a future contributor restate a borrowed
  habit over the four objects. The coherence gate is a convention, and conventions decay unless
  they are tests.

## The falsifiable claim

**If most of the inventory cannot be turned into a failing test, this alternative is a reading
list and ALTERNATIVE-1's ordering is right.** The whole bet is that mechanisms transfer as
checkable invariants; a mechanism that cannot be checked transfers as folklore.

Testable now, before any code:

1. Take the rows above — there are roughly fifty.
2. For each, write the *name* of the test that fails when the invariant is broken, and the input
   that breaks it. Not the test: its name and its breaking case.
3. Count three buckets: rows with a clear failing test, rows needing a whole subsystem before
   any test is meaningful, and rows that turn out to be advice.

If the third bucket is large, the inventory is a bibliography. If the second dominates, the
build order is wrong and something bigger has to exist before invariants can be checked at all.
Either way it is an afternoon's work against a design that would otherwise be argued about for
weeks.

### Run on 2026-09-24

Run by the owner's decision ([OPEN.md](/OPEN.md), OQ-13), after the specs rather than before
them: each row was matched to the requirements whose `Verify:` line fails when its invariant is
broken, first by the candidates it cites and then by reading. **43 of 49 rows have a failing
test, 4 need a subsystem or history first, and 2 are advice.** The third bucket is small and
the second does not dominate, so by this alternative's own measure the inventory transferred as
invariants, and its build order stands.

What the run cannot show: the specs were written with this inventory in view, so it measures
whether the invariants became tests, which is the claim, not whether the pass would have
predicted it beforehand.

| Row | Bucket | Requirements |
|---|---|---|
| Provenance of model input | test | FS-62 to FS-64 |
| What a worker can see | test | FS-63, FS-128, FS-129 |
| Unsupported options | test | FS-245, FS-336, FS-344 |
| Tool filtering | test | FS-28, FS-29 |
| Spawned work | test | FS-233, FS-237 |
| Capability swapping | advice | A property of the architecture's seams; no single test fails on it |
| Misconfiguration | test | FS-68, FS-245, FS-354 |
| The effect gate | test | FS-1 to FS-13 |
| Unknown outcomes | test | FS-6, FS-7, FS-121, FS-122 |
| Preparing versus acting | test | FS-167, FS-173 for the act; speculative preparation is not specified |
| Undo | test | FS-41, FS-42, FS-145 |
| Immutable past | test | FS-277 |
| Authority | test | FS-54, FS-218, FS-219; the tamper-evident record is the log's hash chain (ARCHITECTURE.md, "The database") |
| Readiness | test | FS-134, FS-205 |
| Write contention | test | FS-176, FS-205 |
| Valid partial plans | test | FS-133, FS-231 |
| Plans as artifacts | test | FS-131 to FS-133, FS-245; parse failures per planner need a planner |
| Growth from inside | test | FS-85, FS-229, FS-237 |
| Unrolling loops | test | FS-133, FS-240 |
| Transport | test | FS-127, FS-287; shared memory is placement |
| Artifacts not dialogue | test | FS-128, FS-180 |
| Reuse | test | FS-64, FS-147 |
| Pauses cost tokens | subsystem | A bounded cache window needs drome to hold a server's cache, and measurement to set it |
| Duplicate the straggler | subsystem | Needs a measured spread of answers per task class (#14) |
| Fuse as a cascade | test | FS-181 to FS-183; ordering by informativeness waits on history (OQ-4) |
| A judge that cannot be argued past | test | FS-85, FS-86 |
| Judges are comparative | test | FS-179, FS-184 |
| Checks earn trust | test | FS-194 to FS-197 |
| Gates before the judge | test | FS-181, FS-366, FS-367 |
| Stopping | test | FS-174, FS-188, FS-232, FS-262 |
| Attempts seeing each other | test | FS-172, which fixes isolation rather than setting it per class |
| Where the boundary is | test | FS-45 to FS-53 |
| Honest enforcement | test | FS-52, FS-53 |
| Start-up cost | subsystem | Warm preparation gated on measured predictability needs the measurement |
| Cooperative scoping | advice | A second layer inside the container; the fence tests pass or fail without it |
| Egress | test | FS-51, FS-160, FS-162, FS-252 |
| Durable waiting | test | FS-136, FS-210, FS-211 |
| Who sets the alarm | test | FS-208, FS-228 |
| Blocked versus stalled | test | FS-119 to FS-121 |
| Expiry | test | FS-224 |
| Repair, not replay | test | FS-14, FS-16 |
| Budgets as constraints | test | FS-108, FS-264, FS-273 |
| What progress means | subsystem | Critical-path value needs learned stage durations (#60) |
| Cost has three parts | test | FS-285; budgets from a class's tail need history |
| One run is not a result | test | FS-204, FS-283 |
| Usage travels with output | test | FS-64, FS-283 |
| Change off the live path | test | FS-325 to FS-330 |
| Provenance of what an agent maintains | test | FS-229, FS-325, FS-331 |
| Mid-run reallocation | test | FS-64, FS-100; narrowed: a model changes between attempts, never under one (FS-255) |

## What this alternative leaves open

- ~~**The test-name pass above**, which is the cheapest thing in `intent/` that has not been
  done.~~ Run on 2026-09-24: 43 of 49 rows have a failing test ("Run on 2026-09-24", above).
- **The loop itself.** The inventory constrains the loop; it does not specify it. Steps, turns,
  inbox, steering and tool-call ordering are all unwritten, and dsh and Pi have different
  answers for each.
- **Compaction.** Every source in the corpus compacts, and drome's tasks may be short enough not
  to. ALTERNATIVE-1 now proposes how drome compacts, under "Context as a budget". Whether most
  nodes need it at all is still unsettled, and it decides how much of a node's machinery is
  needed.
- **Where the node's boundary is drawn** — whether one task is one model request, one step, or a
  bounded loop of steps, which determines what `unknown` can mean.
- **The reference store.** Content addressing, retention, and how it holds the artifact whose
  content must be deletable while its lineage record survives — UC3's problem.
- **Secrets.** Unchanged from both other alternatives and still open.
- **Which candidates the inventory silently settles.** Some rows name a candidate as their
  invariant, which is close to deciding it. The mapping in [CANDIDATES.md](CANDIDATES.md) has to
  reconcile that, and this document does not pre-empt it.
- **Whether a node's own harness is testable in isolation.** Pi's specification is tested race by
  race; drome has no tests at all yet, and the whole claim above rests on being able to write
  them.

## Compared with

- **[ALTERNATIVE-1](ALTERNATIVE-1.md)** — a declarative graph engine behind an API. This
  alternative keeps its decisions — the own loop, the policy layers, the clients — and disagrees
  about order: it holds that the declaration schema, which ALTERNATIVE-1 lists first among its
  open questions, should be the last thing settled, and that the runtime it defers should be the
  first.
- **[ALTERNATIVE-3](ALTERNATIVE-3.md)** — obligations and evidence. No conflict of mechanism,
  and a real conflict of emphasis. ALTERNATIVE-3 argues that the interesting decisions are
  scheduling decisions and should move to drome; this one argues that no scheduling decision is
  trustworthy until the node's guarantees hold, and that the guarantees are where the corpus is
  strongest. Its stage 1 — "executor first, pinned plans only" — is this alternative's stages 1
  to 4, described from the outside.
- **[ALTERNATIVE-4](ALTERNATIVE-4.md)** — drome drives existing harnesses inside a fence. The
  sharpest rivalry: it holds that every guarantee drome's users need can be kept at the node's
  boundary, and turns this inventory into admission criteria for harnesses rather than code.
  In reserve since 2026-09-18.
- **The rejected assembly**, recorded above: same inventory, taken as code rather than as
  invariants, rejected by the owner 2026-09-17.
