# Alternative 3 — obligations and evidence: the client declares the goal, drome plans the graph

**Status: verified by the owner, 2026-09-23.** Proposed by claude-opus-5 at the owner's
direction, 2026-09-17. It is
a third option for how drome works, offered as a recommendation, not a decision. It keeps
every choice the owner has already settled — mixed inference (#40), wall-clock time as an
objective (#1), the layered policies and the base policy, drome's own agent loop, nodes in
drome's runtime, one API with MCP, CLI and Python clients — and changes one thing: **what the
client submits, and therefore where the scheduling decisions live.** Where it reasons beyond
`context/`, it says so. It was written before [ALTERNATIVE-2](ALTERNATIVE-2.md), and before
ALTERNATIVE-1 was extended on 2026-09-18; points that extension overtook are marked below.

**Adopted in part, 2026-09-18.** The owner chose a consolidation of Alternatives 1, 2 and 3,
with ALTERNATIVE-1 as its spine. Taken from this alternative now: the **sealed acceptance
contract**, the **receipt**, and **budget as something drome spends** within the ranges a
declaration leaves open. Deferred until the ledger has history: the translator that writes
plans from goals, and the optimiser. See [INTENT.md](INTENT.md), "The chosen direction".

## In one paragraph

Under [ALTERNATIVE-1](ALTERNATIVE-1.md) a client declares a graph: nodes, edges, fan-out
width, fuse mode, model tier. Under this alternative a client declares an **obligation** —
what artifact is wanted, from which inputs, under what evidence it may be accepted, within
what budget, and by when — and **drome writes the graph**. The graph becomes drome's output,
not its input: a plan is an artifact under lineage, so it can be validated, fanned out, fused
and replaced mid-run like any other derivation. The acceptance evidence is written by the
requesting side and **sealed**: the work may not edit its own evaluator. What comes back is
the artifact plus a **receipt** — what established it, on what evidence, at what cost, and
what was not checked. The scheduler's whole job becomes discharging open obligations at least
cost, against a measured history of how task classes actually behave. ALTERNATIVE-1 is
contained in this one as the case where the client pins the plan.

## The disagreement with Alternative 1

Three objections, in order of weight. None is fatal to Alternative 1; together they say it
puts the interesting decisions in the wrong hands.

**1. A declared graph is a physical plan, and the client is the party least equipped to write
one.** Spark's driver describes *transformations*; the engine decides stages, pipelining,
partition counts and which stragglers to duplicate. Kubernetes' user declares a `Deployment` —
desired replicas, an image, a health check — and the controller decides which Pods to create,
kill and replace. Alternative 1 asks the client to declare the Pods. Its own example fixes
`fanOut.width: 3` and `fuse.cascade` in the submitted YAML, which are exactly the quantities
[Speculation and fuse](/context/speculation-and-fuse.md) says must be set from measured fuse
quality (#2, #122), and that [Execution model](/context/execution-model.md) says must adapt to
serving load (#33) and to the critical path (#60). *(The Kubernetes comparison, and Spark's
cost-based optimiser, are reasoning rather than evidence: nothing in `raw/` covers either. The
RDD and MapReduce papers are held; Spark's later optimiser work is not.)* *(Since overtaken in
part: ALTERNATIVE-1 now lets a declaration give a range, such as `width: auto, max: 5`, instead
of a value, and leaves the choice within it to drome. The objection stands for any value a
declaration fixes.)*

**2. Most of what is worth deciding cannot be decided when the declaration is written.**
Thirty of the 233 entries in [CANDIDATES.md](CANDIDATES.md) state a choice explicitly
conditioned on measurement, calibration, or history per task class — #2, #20, #22, #23, #34,
#38, #53, #59, #60, #63, #66, #68, #76, #77, #95, #96, #99, #105, #118, #122, #123, #129,
#133, #135, #136, #137, #138, #142, #204 and #208 — and more depend on state that exists only
once the job is running (#31, #82, #94, #103, #107, #115, #116, #127, #132). A scheduling
agent writing YAML has none of it. Alternative 1 recorded this as an open question: "Which
decisions are declared and which drome takes at run time." This alternative answers it: **a
decision that depends on measurement belongs to drome, and the declaration states the
objective that measurement serves.** *(ALTERNATIVE-1 has since answered it the same way, under
"What drome decides at run time": the declaration states what and the bounds, and drome decides
how within them.)*

**3. The graph grows while it runs, so a declared graph cannot be the truth about a job.**
[DAG.md](DAG.md) already says a planner may stream nodes (#12), an agent may create tasks
(#221), and a failed task may be split (#194). Alternative 1 asked whether those nodes are
written back into the declaration or live only in lineage — a question that arises only
because it keeps two records of the same thing. Here there is one: the ledger. Nothing has to
be reconciled, because the plan was never a promise. *(ALTERNATIVE-1 has since settled it: nodes
created at run time are never written back, and the live graph is part of the job's status,
each node recording the node that created it. See its "Growth and change in a running
job".)*

## Four objects

| Object | What it is | Who writes it | Mutable |
|---|---|---|---|
| **Artifact** | An immutable value in drome's store, addressed by reference, carrying a label set | A task, at its boundary | No |
| **Obligation** | A claim to be established: produce *this*, from *these*, accepted on *this evidence*, within *this budget* | The client, or a parent's planner | Amended only by its author |
| **Plan** | A DAG of tasks proposed to discharge an obligation. **Itself an artifact** | drome — a translator task (a trained model or a skill), a template, or a client hint | Replaceable mid-run |
| **Ledger** | The append-only record of what ran, what it cost, what it was derived from, what it passed | drome | Append-only (#179, #231) |

Edges still carry references, never payloads (#26, #74). Tasks are still derivations or
effects, and the invariant is still enforced structurally — see
[Derivation and effect tasks](/context/derivation-and-effect-tasks.md). Everything
[DAG.md](DAG.md) says about the graph holds. What changes is who writes it.

## The acceptance contract, and why it is sealed

An obligation's `accepts` block is an ordered cascade, cheapest signal first — the shape
[Speculation and fuse](/context/speculation-and-fuse.md) argues for (#8, #30):

1. **Deterministic checks.** Executable, versioned, each an artifact with its own lineage, and
   each itself tested for false positives before it is trusted (#125, #199). Where a check can
   be a proof checker, or a replay against the incumbent, it is (Comparator; RACE-Sched).
2. **A calibrated judge**, on the residue only, seeing structured candidates and a summary of
   the evidence rather than raw transcripts (#78), ranking rather than pronouncing (#34), and
   overruled when deterministic evidence backs another candidate (#79).
3. **A person**, for what neither can judge (#215).

Two rules make it load-bearing rather than decorative.

- **The evaluator is sealed at admission.** A job cannot edit, weaken or replace the contract
  it is judged by. It may *propose* an amendment, which returns to the contract's author as a
  blocked obligation. This is what UC7 needs so that the cheapest way to improve drome is not
  to weaken the test (#206, #214), and it is the condition Comparator's guarantees rest on:
  the statement is controlled by the checker, not by the prover — see
  [OpenAI's Navier–Stokes run](/context/openai-navier-stokes.md).
- **The checker is not the worker.** A sub-obligation's contract is written by the planner of
  its parent, never by the task that will discharge it (#220; SagaLLM's separate validation
  agent, recorded in [Derivation and effect tasks](/context/derivation-and-effect-tasks.md)).

This is also where output contracts stop being a separate mechanism. A task's contract *is*
the acceptance contract of the obligation it discharges, validated at the producer's boundary —
so a faulty producer fails at itself, and attribution becomes a check at a graph edge rather
than a judgment over a log, which Who&When measures at 53.5% for the agent and 14.2% for the
step. See [Blocked tasks and attribution](/context/blocked-and-attribution.md).

## Budget is the currency, not a cap

An obligation carries a budget in tokens, money and wall-clock time, a deadline, and weights
over the three quantities [Execution model](/context/execution-model.md) says pull against
each other. drome then *spends* it. Width, model tier, whether to fan out at all, whether to
escalate and when to stop all become allocations against that budget, informed by the measured
cost and pass-rate distribution of the task class (#44, #82, #114, #132).

Consequences worth naming:

- **Fuse modes stop being a menu.** "First to finish *and* pass the filters" (#4) is what the
  optimiser does when time is weighted heavily and the checks are cheap. Nobody selects it.
- **Stopping is a scheduling decision** (#94). An obligation is **discharged** the moment its
  contract passes. It is **abandoned** when the budget is exhausted, or early when a cheap
  tier predicts the strong tier would also fail (#107) — and abandonment returns the best
  sample with its receipt and a reason, never a bare failure.
- **A hard cap stays policy, not budget.** The owner's cap bounds what any obligation may ask
  for, exactly as in Alternative 1.
- **Alternative 1's estimate becomes a commitment.** Alternative 1 offers to estimate what a
  declaration will cost. Here the budget is the input, and the estimate is what the optimiser
  is measured against.

## Labels are computed; placement is derived

Every artifact carries a **label set**. It is computed, never asserted: an output's labels are
the union of its inputs' labels, plus whatever its task's sources add. **Declassification is an
explicit, gated effect** — the only way a label comes off.

A task's **placement** — which model, on which host, with what egress — is then *derived*: the
intersection of what its inputs' labels permit with what policy allows (#109, #233). A task
with a private input cannot be scheduled onto a remote model, because no such placement exists
to schedule it onto. Nobody writes that rule per node, and no declaration can forget it.

*(Written before ALTERNATIVE-1's "Data labels". That section now puts label propagation in the
base policy and binds placement by labels "whatever the declaration says", checked at admission
and on every outbound call. The gap described next is therefore narrower than first stated: it
is between a placement drome refuses and a placement that is never offered.)*

This is the difference between UC3 and UC5 working by construction and working by checking.
Under Alternative 1 a declaration can still ask for a placement the labels forbid, and drome
refuses it. Here the constraint is the scheduler's feasible set. The corpus's own controls are still needed
underneath — per-channel field lists (#226), edge contracts (#227), disclosure judged over
combined releases rather than turn by turn (#232) — but they stop being the only defence.

*Reasoning beyond the corpus: [Security](/context/security.md) records lost provenance and
per-turn filters as problems, and proposes typed edge contracts. Deriving placement from a
label computed over lineage extends #233; no source states it.*

## The receipt: evidence as a deliverable

Every artifact that leaves drome leaves with a receipt: which obligation it discharged, which
plan produced it, which checks passed and at which versions, how many attempts stood behind it
(#224), what it cost in tokens, money and time (#216, #217), which model and serving
configuration produced each step (#57, #213) — and, explicitly, **what was not checked**.

This is the one change that attacks
[the verification bottleneck](/context/problems/verification-bottleneck.md) head-on rather than
by making generation safer. Review stops being "read the diff" and becomes "read the evidence,
and spot-check where the evidence is thin". It is also what every use case is actually asking
for: UC5's doctors ("why this dose"), UC4's judges, UC6's price provenance, UC1's shipped
provenance, UC2's research record, UC3's basis for the lawyer's signature. Under Alternative 1
lineage is drome's internal record. Here it is part of the product.

## Standing obligations

An obligation may be **standing**: it re-opens on a schedule, or when a named input changes.
That gives UC6 its Monday run with nobody present, and it gives invalidation the same
mechanism — when A′ replaces A, the obligations discharged from A re-open, subject to the
materiality check and the per-class staleness policy (#19, #20). One primitive, two uses.

A standing obligation's artifacts form a **series**: an append-only sequence in which a
correction is a new observation superseding an old one, never a rewrite (#179). UC6's price
history is a series; so is UC2's chain of model versions.

## Blocked work is an obligation on a person

When a task is blocked on a human, drome opens an obligation whose only acceptable evidence is
a person's answer, with its own deadline and expiry. It sits in the same queue, carries the
same receipt, and expires the same way. The predicate for involving a person stays
deterministic and structural, as
[Blocked tasks and attribution](/context/blocked-and-attribution.md) requires — never a model's
judgment call.

## From obligation to plan: two translators to explore

Proposed by the owner, 2026-09-18: **the translation from goal to graph can be done in at
least two ways — by a trained model or by a skill — and both stay open as options to
explore.** Whichever does it, the translation is an ordinary derivation task. Its input is
the obligation; its output is a plan artifact; and its contract is the same in both cases:
the plan parses and validates structurally before anything is dispatched (#11, #90), every
node reads only from nodes already placed (#87), and every placement is admissible under the
labels and policy.

### A trained model

A model trained to write the plan, or to choose each next step of it. The corpus has several
forms, all recorded in [Execution model](/context/execution-model.md):

- **Whole plan in one call.** MAS-GPT trains a 32B model to write a whole multi-agent system
  as code; untrained, the same model could not.
- **Step by step.** Fugu and TRINITY pick a worker per step with a small model and a light
  head; AnyMAC's 117M router picks the next role and what it reads (#86).
- **Structure and instructions together.** Conductor learns with reinforcement learning both
  which agents talk to which and what each is told.
- **Online.** Puppeteer learns while it works, rewarded by correctness minus cost.

What it offers here:

- **Cheap and fast per call**, once trained.
- **It improves from the ledger.** Every discharge is a labelled example — obligation, plan,
  budget, outcome, cost — which is the training data these systems had to build for
  themselves. Fugu's recipe fits it: soft targets from measured performance, then whole runs
  scored by outcome (#142).

What it costs:

- **Data drome does not have at the start.** A trained translator has nothing to learn from
  until obligations have been discharged.
- **Its reasons are weights.** A plan it writes cannot be read for *why*, only checked.
- **It is tied to the pool it was trained against**, and must be re-evaluated whenever the
  executing models change (#92), on work not chosen to suit it (#147).
- **Learned is not automatically better.** In TRINITY's comparison one learned router scored
  below random selection. Any trained translator is compared against simple baselines before
  it is kept (#111).
- **Training it is itself a job** — of UC1's and UC2's kind, with the same open question about
  whether drome's runtime runs training.

### A skill

A written, versioned procedure that a general model follows to write the plan: procedural
memory in the sense [Hermes](/context/hermes.md) records — loaded progressively, "lessons, not
logs", scanned before use, with its provenance declared. Hermes's own orchestrator is exactly
this shape: a profile that cannot do the work, plus a prescriptive skill.

What it offers here:

- **It works from the first obligation**, with no history at all.
- **It can be read and reviewed.** The owner can see how drome turns goals into graphs, and a
  change to it is a diff reviewed like code (#39, #164).
- **It can be specific.** One skill per kind of obligation — "fine-tune a product assistant"
  for UC1, "run a research programme" for UC2 — selected by description from a registry
  (#88), with the plans that succeeded kept inside it as examples (#89, #91).
- **Its plans are samples**, so several can be written and fused like any derivation.

What it costs:

- **A general model runs every time**, with the cost and the variance that brings.
- **Planners miswire.** LLMCompiler's planner caused 8% of its failures, typically by wiring
  the wrong output into a later task — in a format that already declared types.
- **It is prose.** The skill guides the plan; it must never be what makes a plan safe. That is
  the plan's validation, and the policy under it — otherwise this is the
  [prose-guardrail](/context/problems/prose-guardrails.md) problem again.
- **It improves only as fast as it is edited**, by a person or by a gated evolution pipeline of
  the kind Hermes runs outside the agent (#35, #206).

### How the two relate

They are not exclusive, and the structure lets them be compared rather than argued about.

- **Same artifact, same contract, same obligations.** The ledger records which translator
  wrote each plan, so the two can be compared on the same obligations at equal spend (#200):
  plan validity per translator (#90), discharge rate and cost, fuse loss (#123), and how often
  a plan had to be replaced mid-run.
- **Both can attempt the same plan.** Planning is a derivation, so a skill-written plan and a
  model-written plan can be fused like any other attempts.
- **A skill is a natural cold start for a model.** *(Reasoning, not a finding.)* Plans written
  under skills, and how they fared, are the data a trained translator needs; the model is
  adopted for a kind of obligation only once it beats the skill there.
- **A small model may choose the skill** rather than write the plan — routing among
  translators, evaluated like any router (#86, #111).
- **Both change only under gates.** A retrained model and an edited skill pass the same gates
  as any evolved change and never alter a running job (#164).

## Alternative 1 is contained in this one

An obligation may carry **hints**: a plan, a template, a width, a model. A hint is advisory. A
hint marked `pinned` is binding — and an obligation with a fully pinned plan *is* an
Alternative 1 declaration, admitted and run exactly as Alternative 1 would run it.

That matters for build order, in a project with no code yet:

1. **Executor first.** Pinned plans only. This is Alternative 1, and it is already a complete,
   useful system: policies, labels, ledger, receipts, effects and gates all work.
2. **Contracts and receipts next.** Acceptance cascades, sealed evaluators, series.
3. **Translator third.** drome writes plans. A skill comes first, since it needs no
   history; a trained translator follows once the ledger holds enough discharges to train and
   evaluate one against it. See "From obligation to plan" above.
4. **Optimiser last**, once there is history to optimise against — and kept only where it beats
   the pinned plan on the same obligations at equal spend (#71, #111, #200).

Each stage is measurable against the one before it, and nothing is wasted if the last never
pays for itself. The risk in Alternative 1 is that it stops at stage 1 by design.

## Illustration

Not a schema. The same work as [DAG.md](DAG.md)'s example, stated as an obligation.

```yaml
kind: Obligation
metadata: { name: feature-x }
spec:
  produces: { type: merge-request, repo: git@internal/app }
  from: [ artifact://spec/feature-x@v3 ]
  budget:
    tokens: 400k
    wallClock: 45m
    weights: { quality: 0.6, cost: 0.1, time: 0.3 }
  accepts:
    checks:                                  # deterministic, sealed, versioned
      - build@v7
      - tests/unit@v41
      - tests/acceptance/feature-x@v2
      - forbidden-paths@v3
    judge:
      model: tier-strong
      calibratedAgainst: reviews/2026-Q3@v1
      criteria: artifact://spec/feature-x@v3#acceptance
    human: { when: judge-dissents-from-checks }
  effects:
    - openMergeRequest:
        approval: required
        compensation: closeMergeRequest
  hints:
    - { template: feature-from-spec@v9 }     # advisory, not binding
```

What is absent is the point: no nodes, no width, no fuse mode, no model tier for the work
itself. drome chooses them, records what it chose, and is judged on the result.

## Against the references

What the corpus records, and what this adds. Entries stay within what `context/` says.

| System | What the sources record | What this alternative adds |
|---|---|---|
| **Spark / MapReduce** | The engine plans and speculates over a graph the driver did not write; recovery works *because* recomputation is deterministic | The same division of labour where it is not — the optimiser's statistics are measured pass-rates and costs of non-deterministic task classes, and acceptance replaces reproduction |
| **Fugu / TRINITY / Conductor** | Learned per-step routing among frontier models, with the orchestration invisible to the caller | An explicit objective and budget, a sealed evaluator, and a receipt: the caller sees what was decided and why. Routing becomes one decision inside the optimiser, evaluated like any router (#111) |
| **AgentBalance** | Maximise expected performance subject to token and latency budgets; a cost tier per query under a hard cap | The same constrained problem over a whole graph, with the allocation re-made as results arrive (#132) |
| **TOPAS** | Work valued by how much it shortens the expected critical path, from learned duration distributions | That valuation as the optimiser's objective, not a scheduling heuristic beside it |
| **Puppeteer** | An orchestrator learning online, measured on the same stream it learned from | Evaluation on obligations it did not learn from, gated like any evolved change (#93) |
| **Hermes Agent** | A deliberately dumb dispatcher with an LLM orchestrator; typed blocks; the coordinator owns the lifecycle | Kept whole. The dispatcher stays dumb; planner and optimiser are ordinary tasks with their own budgets and their own ledger entries |
| **LLMCompiler** | An LLM planner writes the whole graph for a dispatcher with no LLM; the planner caused 8% of failures, typically by wiring the wrong output into a later task | The plan is a validated, fusable artifact checked against a contract before dispatch (#11, #90), so a miswiring is a producer-boundary failure rather than a run-time surprise |
| **RACE-Sched** | A candidate is accepted only if it beats the incumbent on replayed scenarios by fixed thresholds; the judgment explains, the evidence decides | Generalised from one artifact class into the acceptance contract every obligation carries |
| **Comparator (Navier–Stokes)** | Some ten thousand concurrent agents, accepted through a checker whose guarantees hold only because it controls the statement | The sealed evaluator as a general rule, not only where a proof checker happens to exist |
| **MAST / Who&When** | Attribution from logs is unreliable — 53.5% for the agent, 14.2% for the step — and degrades as logs grow | Contracts at producer boundaries, so most attribution never becomes a log-reading problem at all |
| **SagaLLM** | Compensating actions for effects that cannot be staged; a separate, small-context validator | Kept. Compensation stays declared per effect (#218); the validator is the contract |

**The claim, stated so it can be argued with:** no system in the corpus combines a sealed
acceptance contract, a budget-constrained optimiser over a graph of non-deterministic tasks
with measured per-class statistics, and an evidence record that leaves the system together with
the deliverable. Each part has a precedent. The combination does not.

## The ten problems

| Problem | What this alternative does about it |
|---|---|
| Harness, not model | Unchanged — it is the premise, and #18 still re-checks it at each release |
| Verification bottleneck | The receipt. Review moves from reading output to reading evidence, and the contract does the routine part before a person sees anything |
| Ambiguity ends autonomy | A person resolves an obligation with a deadline, rather than being interrupted. Independent obligations keep running |
| Retry does not fit | There is no retry. An undischarged obligation is re-derived differently under the remaining budget, with the consumer's complaint as its input |
| Misattributed failure | Contracts at producer boundaries. The sealed evaluator also stops a strong model repairing bad input silently, because the repair would have to pass a check it cannot reach |
| Context spent as free | Unchanged and helped: references not payloads, plus a budget that counts re-read context separately (#42) |
| Invisible cost | The budget is the interface. Every obligation has a price before it runs and a receipt after |
| Ambient authority | Placement derived from labels; effects gated; authority from drome's record, never from a declaration (#229) |
| Prose guardrails | Policies and contracts are executable artifacts, checked at admission and at run time. The sealed evaluator covers what prose cannot: a rule the work cannot argue with, because it cannot reach it |
| No feedback path | Every discharge is a labelled example — plan, budget, outcome, checks, cost. The optimiser's training data is the ledger, and UC7's job is to use it |

## The seven use cases

Each line says what changes relative to the reading already written in
[`use-cases/`](use-cases/README.md).

- **UC1** — the acceptance contract *is* the test plan, made executable and sealed, and the
  product's provenance ships as the release artifact's receipt. Whether drome's runtime runs
  fine-tuning stays open; it is a question about the runtime, not about the model.
- **UC2** — each possibility under test is an obligation with the same sealed contract and the
  same budget, which is what "compared at equal spend" (#200) means mechanically. Model
  versions form a series. The paper is an obligation whose first check is that every number in
  the draft matches a recorded result.
- **UC3** — the trust boundary stops being a policy the declaration must respect and becomes
  the scheduler's feasible set. Declassifying a redaction is a gated effect, and there is
  exactly one place it can happen.
- **UC4** — the student states a deadline and a cap and lets drome spend them; this is the case
  where an optimiser should beat a hand-written width. The receipts are the exhibit the judges
  are asked to reward.
- **UC5** — the receipt is the answer to "why this dose". Deterministic measures decide and the
  language model may only explain (#30), which the contract's ordering enforces rather than
  recommends. The feedback loop cut at the boundary is unchanged, and still open.
- **UC6** — a standing obligation, a series for the history, an effect for the email.
  *(Alternative 1 had jobs but no recurrence when this was written. It now has a Schedule
  kind, triggered by time or by events, with runs complete in themselves when nobody is
  present. What remains here is one primitive for both recurrence and invalidation.)*
- **UC7** — the sealed evaluator is the whole answer to "the job cannot edit its own
  evaluator", and the ledger is the evidence that drome 2.0 does better on the same obligations
  at equal spend. Drift from intent stays open: obligations are judged one at a time, and
  nothing here compares the whole of drome 2.0 against `intent/`.

## What it costs

Stated plainly, because the costs are real.

- **Far more to build.** A planner, a cost model, per-class statistics, a check language and an
  optimiser are all in scope. Alternative 1 needs an executor and a validator. The staged build
  order above is a mitigation, not a denial.
- **Less static checking.** Alternative 1 can validate a whole graph at admission. A plan that
  does not exist yet cannot be checked, so more enforcement moves to run time — which
  Alternative 1 already says is necessary for egress and spend, but here it becomes the main
  line of defence.
- **The client loses precision.** An agent that knows it wants three attempts on a strong model
  has to say so as a hint and accept being overruled, or pin the plan and forgo the optimiser.
- **Cold start.** With no history the optimiser is worse than a competent hand-written plan. It
  should stay off until measurement says otherwise (#73, #111). A skill-based translator
  softens this for planning; nothing softens it for the optimiser.
- **Contracts are hard to write.** For a great deal of real work there is no cheap
  deterministic check, and the cascade collapses onto a judge — which MAST found performs only
  superficial checks unless pushed, and which nothing evaluates.

## The falsifiable claim

**If a cheap, checkable contract that predicts human acceptance cannot be written for most of
the work drome is asked to do, this alternative degenerates into Alternative 1 with extra
machinery.** The optimiser has nothing to optimise against, the receipt records that little was
checked, and the sealed evaluator seals a judge nobody calibrated.

It is testable before much is built. Take the seven use cases and, for each deliverable, try to
write the contract. Count how many reduce to deterministic checks, how many need a judge, and
how many need a person. That measurement belongs before stage 2 of the build order.

### Counted on 2026-09-24

Counted by the owner's decision ([OPEN.md](/OPEN.md), OQ-13), on paper: each deliverable in
the use cases' fit readings, written as the `accepts` block SCHEMA.yaml allows — checks, then a
judge, then a person — and counted by the last step it cannot do without. **Of 25 deliverables,
12 are decided by deterministic checks alone, 5 need a judge, and 8 need a person.**

| Case | Deterministic checks decide | A judge is needed | A person is needed |
|---|---|---|---|
| UC1 | skills and the MCP server, run on the test rig against the test plans; release, verified on the rig | the training dataset's quality; the fine-tuned model's answers from the manual, where its configuration tasks are checked on the rig | — |
| UC2 | each model version, on the fixed held-out set | which findings a session keeps | the paper, once its numbers match the recorded results |
| UC3 | — | — | a template, which every customer's document will inherit; a filled document, after local checks and a local judge |
| UC4 | the simulator, replaying past fires; the scenarios, within the simulator's ranges; the placement model, on held-out fires | the game, playtested by simulated players until they are checked against real ones | — |
| UC5 | the fitted models | — | the distilled findings; the comparison report, whose figures are checked first |
| UC6 | the history append; the alert, a threshold on the comparison; the trend, backtested as weeks pass | whether an offer matches the specification, once its price, currency and configuration parse | — |
| UC7 | drome 2.0's build, against the fixed tests and invariants | — | intent changes; specs; the comparison of 1.0 and 2.0 on the use cases |

**What it says about the claim.** Deterministic checks decide about half the work, not most, so
the claim as written is not met. It does not degenerate as the claim feared, for two reasons
the count shows. Every one of the thirteen that go further still starts with deterministic
checks, which reject what they can before a judge or a person reads it. And the eight that
need a person are the ones where a person's acceptance is the point — legal, clinical and
research output, and drome changing itself — not ones where a check could not be written. The
risk it confirms is the judge: in five deliverables a judge has the last word, so an
uncalibrated judge is the weakest link in a fifth of the work. The specs as they stand do not
close it: a contract with no validated check is admitted once it declares a judge, and nothing
asks the judge itself for a measured error rate (FUNCTIONAL-SPECS.md, FS-263, and FS-196 for
a fuse). Decided by the owner the same day: FS-373, an unmeasured judge never has the
last word.

Every contract above fitted the `accepts` block as written; none needed a step it lacks.

## What this alternative leaves open

- **The check language.** How a deterministic check is expressed, versioned and sandboxed, and
  how a check itself earns trust (#199). Probably the largest unknown here.
- **Which translator, for what.** Whether a trained model, a skill, or both write plans for
  a given kind of obligation; what data and how many discharges a trained translator needs
  before it is worth evaluating; and whether it writes whole plans or chooses step by step.
- **The statistics.** What a "task class" is, how obligations are grouped into one, what happens
  with thin data, and how the optimiser avoids learning only from the stream it acts on — the
  flaw the corpus records against Puppeteer.
- **Amendment.** What happens when a running obligation's budget is raised, its deadline moved,
  or its contract amended by its author. Completed work is immutable (#219); the rest is not
  settled.
- **Partial discharge.** Whether an obligation can be discharged in degrees — most checks
  passing, one failing — or only wholly.
- **Nested budgets.** How a parent's budget is divided among sub-obligations, and what happens
  when a child overruns. #132 says jointly allocated and re-allocated; the mechanism is open.
- **Declassification.** Who may approve it, what evidence it needs, and whether any aggregate
  may cross a trust boundary at all. UC3 and UC5 both stop here.
- **Erasure against an append-only ledger.** UC3's problem: the record has to survive deleting
  the data it refers to, so the ledger probably holds references rather than content.
  ALTERNATIVE-1 now proposes exactly that, under "Lineage is labelled too": a reference and a
  digest in lineage, and a payload that can be deleted.
- **Secrets.** ALTERNATIVE-1 now proposes how credentials are kept out of model context and
  lineage, under "Identity and secrets": held by drome and attached by the runtime at the call.
  Still open here: keeping them out of receipts, and which store holds them.
- **Labels in detail.** Whether labels form a lattice, how declassification is expressed, and
  what happens when an artifact has inputs with incomparable label sets.
- **Receipts as an interface.** What a receipt's schema is, whether it is signed, and what a
  consumer outside drome is entitled to rely on.
- **Everything Alternative 1 leaves open about the runtime** — isolation, granularity, start-up
  cost, placement, egress — which this alternative inherits unchanged.

## Compared with

- **[ALTERNATIVE-1](ALTERNATIVE-1.md)** — a declarative graph engine behind an API. The
  relationship is containment, not opposition: a pinned plan reduces this alternative to that
  one, and stage 1 of the build order *is* that one. The disagreement is only about where the
  decisions listed in [CANDIDATES.md](CANDIDATES.md) are taken.
- **[ALTERNATIVE-2](ALTERNATIVE-2.md)** — mechanisms, not implementations, written after this
  one. No conflict of mechanism: it takes the best-specified mechanism in the corpus for each
  function drome needs, restates it as an invariant and reimplements it. The conflict is of
  emphasis and order — it holds that no scheduling decision is trustworthy until the node's
  guarantees hold, and that this alternative's stage 1 is four stages rather than one.
- **[ALTERNATIVE-4](ALTERNATIVE-4.md)** — drome drives existing harnesses inside a fence. Its
  sealed evaluator and receipts would sit on top of that alternative unchanged, and its
  optimiser would gain the harness as a dimension. In reserve since 2026-09-18.
