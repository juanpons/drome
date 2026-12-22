---
type: Design
title: Execution model — a DAG of agent tasks
description: drome schedules agent tasks as a lineage-tracked DAG, passing references rather than payloads, borrowing Spark's structure and diverging where agent tasks are non-deterministic — which makes lineage a record of provenance rather than a means of recovery.
tags: [architecture, orchestration, dag, spark, lineage, scheduling]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: day-2
    resource: raw/google-sdlc/Day_2_v3.md
    author: org:Google
  - id: day-3
    resource: raw/google-sdlc/Day_3_v3.md
    author: org:Google
  - id: rdd
    resource: raw/spark/papers/rdd-nsdi12.md
  - id: mapreduce
    resource: raw/spark/papers/mapreduce-osdi04.txt
    author: org:Google
  - id: fugu
    resource: raw/fugu/papers/fugu-tech-report.tex
    author: org:Sakana AI
  - id: trinity
    resource: raw/fugu/papers/trinity.tex
    author: org:Sakana AI
  - id: conductor
    resource: raw/fugu/papers/conductor.tex
    author: org:Sakana AI
  - id: fugu-repo-report
    resource: raw/fugu/papers/fugu-tech-report.repo.md
    author: org:Sakana AI
  - id: ab-mcts
    resource: raw/fugu/papers/ab-mcts-wider-or-deeper.tex
    author: org:Sakana AI
  - id: fugu-readme
    resource: raw/fugu/repo/README.md
    author: org:Sakana AI
  - id: fugu-commands
    resource: raw/fugu/repo/docs/commands_details.md
    author: org:Sakana AI
  - id: fugu-notes
    resource: raw/fugu/repo/notes/
    author: org:Sakana AI
  - id: hermes-kanban-spec
    resource: raw/hermes/specs/hermes-kanban-v1-spec.md
    author: org:Nous Research
  - id: m1-parallel
    resource: raw/test-time-compute/optimizing-sequential-multi-step-tasks-parallel.tex
    author: org:Microsoft Research
  - id: llmcompiler
    resource: raw/multi-agent/llmcompiler.tex
  - id: flashevolve
    resource: raw/execution-parallelism/flashevolve-accelerating-agent-self-evolution-asynchronous.tex
  - id: specbox
    resource: raw/execution-parallelism/specbox-speculative-sandbox-scheduling-efficient-llm.tex
  - id: sot
    resource: raw/execution-parallelism/skeleton-thought-prompting-llms-efficient-parallel.tex
  - id: tracelab
    resource: raw/serving-concurrency/tracelab-characterizing-coding-agent-workloads-llm.tex
  - id: pythia
    resource: raw/serving-concurrency/pythia-exploiting-workflow-predictability-efficient-agent.tex
  - id: runtime-layer
    resource: raw/serving-concurrency/policy-driven-runtime-layer-agentic-llm.tex
  - id: tokendance
    resource: raw/serving-concurrency/tokendance-scaling-multi-agent-llm-serving.tex
  - id: topas
    resource: raw/serving-concurrency/topas-workflow-aware-prefix-state-scheduling.tex
  - id: g-designer
    resource: raw/multi-agent/g-designer-architecting-multi-agent-communication.tex
  - id: macnet
    resource: raw/multi-agent/scaling-large-language-model-based-multi.tex
  - id: agentbalance
    resource: raw/multi-agent/agentbalance-backbone-then-topology-design-cost.tex
  - id: anymac
    resource: raw/multi-agent/anymac-cascading-flexible-multi-agent-collaboration.tex
  - id: mas-gpt
    resource: raw/multi-agent/mas-gpt-training-llms-build-llm.tex
  - id: puppeteer
    resource: raw/multi-agent/multi-agent-collaboration-evolving-orchestration.tex
  - id: megaagent
    resource: raw/multi-agent/megaagent-large-scale-autonomous-llm-based.tex
  - id: soa
    resource: raw/multi-agent/self-organized-agents-llm-multi-agent.tex
---

# Execution model — a DAG of agent tasks

drome runs agent tasks the way Spark runs jobs: a directed acyclic graph of tasks, with
lineage tracked from every output back to the inputs it was derived from. What it does *not*
borrow is the assumption that re-running a task reproduces its output — and that one
difference changes what lineage is for.

**Origin:** design conversation of 2026-09-10. The decisions here are the project owner's; the
writing and the sourcing are the agent's. **Revised 2026-09-14:** lineage is provenance, not
recovery; the safety-boundary precedent is corrected; who schedules is recorded as open; the
tradeoff parallel attempts make between tokens and wall-clock time is recorded; the two sources
of width and what bounds their speedup are recorded from LLMCompiler and M1-Parallel. **Revised
2026-09-16:** stragglers inside a stage, and why more parallelism can be slower, from
FlashEvolve; transport cost, deterministic-only reuse and waiting on environments, from SpecBox;
routing whether to fan out, the single-round baseline and re-sent shared context, from
Skeleton-of-Thought; where request time goes in real coding-agent use, from TraceLab; the cache
cost of specialisation, and a production combination of fixed routing with an LLM fallback, from
Pythia; a runtime layer below the scheduler, from the runtime-layer paper; outputs that depend
on serving configuration, from TokenDance; the critical path as the measure of progress, from
TOPAS; a strong single agent against multi-agent topologies, from G-Designer; passing artifacts
rather than dialogue, from MacNet; budgets as constraints, from AgentBalance; a small learned
router choosing the next role, from AnyMAC; a trained planner that writes the system as code,
from MAS-GPT; an orchestrator learning online, from Puppeteer. **Revised 2026-09-17:** pointer
to [model choice](/context/model-choice.md) for the routing and cascade literature; Fugu,
TRINITY, Conductor and AB-MCTS read in full, in "Learned orchestration: Sakana's Fugu" (folded
in from a separate concept the same day). Verified by the owner on 2026-09-22.

## What carries between nodes

State moves as **references, not payloads**. A task receives pointers to its inputs and
writes its output where the next task can find it. The context window is never the
transport.

Day 3 makes this the difference between naive prompt chaining and predictable
orchestration: accumulating execution history in the prompt obfuscates state, makes
execution non-deterministic and debugging hard.[^day-3] Spark reached the same design for
different reasons — it passes partition references through a DAG rather than materialising
data between stages. The two arguments converge on one rule: **never use the context
window as a database.**

A third argument is plain transport cost. SpecBox moves large tool outputs through shared
memory and passes only a fixed-size reference over the control channel: at 1 GB that took
5.97 ms, against 1,873 ms to serialise the same payload through JSON-RPC, and it stayed nearly
flat as payloads grew.[^specbox] The measurement assumes the agent and the sandbox share a
host.

MacNet adds a scaling argument. Passing only each step's refined artifact onward — never the
dialogue that produced it — keeps the context of the last agent in a fully connected network
linear in the number of agents instead of quadratic, and let the authors run networks of over
a thousand agents. The price appeared in deep chains: agents lost track of distant
predecessors' reasoning, and artifacts sometimes rolled back to earlier versions.[^macnet]

## Where the analogy holds, and where it breaks

| | Spark | drome |
|---|---|---|
| Graph | DAG of stages | DAG of tasks |
| Between nodes | Partition references | Output references |
| Re-running a task | Same answer | **Different answer** |
| Recovery | Recompute from lineage — valid *because* the answer is the same | **Not from lineage.** Outputs are persisted; lineage records provenance |
| Duplicate execution | Speculation; first to finish wins | Speculation; [fuse](/context/speculation-and-fuse.md) picks |
| Task that cannot proceed | Does not exist | [Blocked](/context/blocked-and-attribution.md) |
| Dead task | Retried | [Stalled](/context/blocked-and-attribution.md) — recovered by kind |
| Safety boundary | Immutable data and an atomic output commit | [Derivation vs effect](/context/derivation-and-effect-tasks.md) |

Non-determinism is the pivot. Because two runs of the same task differ, re-running is
never merely a repeat — it is another sample. That turns what looks like a weakness into
the basis of [speculation and fuse](/context/speculation-and-fuse.md), and it removes the
recovery story Spark relies on.

## Lineage is provenance, not recovery

Spark's recovery works only because recomputation is deterministic. The RDD paper states the
guarantee as "a program cannot reference an RDD that it cannot reconstruct after a failure",
and Spark goes out of its way to keep it true: even its `sample` operator "stores a random
number generator seed for each partition to deterministically sample parent
records".[^rdd]

MapReduce says plainly what happens without that. When operators are non-deterministic, two
consumers of one lost output may each have read a different recomputation of it: "e(R1) may
have read the output produced by one execution of M and e(R2) may have read the output
produced by a different execution of M".[^mapreduce]

Every agent task is in MapReduce's weaker case. So for drome:

- **An output that anything depends on is persisted, not recomputed.** Re-deriving a lost
  output does not recover it; it produces a replacement.
- **A replacement is an event, not a repair.** Consumers of the original are now stale and
  go through [invalidation](/context/blocked-and-attribution.md).
- **Lineage is kept for what it can still do:** say what was derived from what, trace a
  replacement back to what it superseded, and support
  [attribution](/context/blocked-and-attribution.md) when a failure surfaces downstream.

The unit of recovery is therefore *re-derive differently from a checkpoint*, never *resume
exactly* and never *recompute the same thing*.

Reuse follows the same rule as recomputation. SpecBox reuses a stored tool result only for
deterministic calls to the same tool, widening exact matching with a semantic-similarity
threshold and falling back to real execution when a loose match is not trusted. On repeated
requests, exact matching hit 33.6% and cut average wait from 412.78 ms to 233.64 ms; semantic
matching hit 37.4% and reached 141.93 ms.[^specbox] The paper gives the threshold as 0.8 in
its implementation and 0.6 in this measurement. For a non-deterministic task, a stored output
is one sample among many, not the answer a re-run would give.

It is also a sample of a particular serving configuration. Approximate cache reuse on the
serving side has been observed to change greedy-decoded outputs, so lineage that records only
the model, the prompt and the sampling settings cannot fully explain why two runs
differ.[^tokendance] See [Serving agent workloads](/context/serving-agent-workloads.md).

## Autonomy is the point

Tasks run without human attention by default. A task that cannot proceed is
[blocked](/context/blocked-and-attribution.md) rather than interrupting a person; a human is
asked only when the system cannot resolve it. Independent branches keep running while one
branch is blocked — the value of the DAG is precisely that one blocked node does not hold up
the graph.

The intended competence of the system is scheduling: deciding what to run, what to run
several times, what to kill, and what to merge, so as to maximise outcome quality while
minimising token spend. **Model choice is a scheduling decision, not a configuration
setting**, and [eval](/context/speculation-and-fuse.md) sits in the hot path rather than at
the end of it.

Wall-clock time is a third quantity, which the literature treats as an objective in its own
right rather than a by-product of spending less — and parallel attempts trade tokens for it
directly. In M1-Parallel, keeping the first of several copies to finish was 1.6–1.8× faster
than a single team at 1.7–1.8× the cost, while waiting for all of them and aggregating spent
more of both to solve more tasks.[^m1-parallel] Quality, tokens and time pull against each
other per task. The sources do not say how they should be weighed.

Within a job, only work on the critical path brings completion closer: advancing a branch that
is not the longest remaining path leaves the finish time unchanged. TOPAS therefore values
each piece of work by how much it shortens the job's expected longest remaining path,
estimated from per-stage duration distributions learned from history rather than from
averages, so that the critical path can change as work progresses.[^topas]

AgentBalance states the three quantities as a constrained problem — maximise expected
performance subject to expected token-cost and expected latency budgets — and compares
methods by performance at matched budgets and by the area under the performance–budget
curve, rather than by accuracy alone. It chooses a cost tier per query from an estimate of
difficulty, under a hard cap. See
[Communication topology](/context/communication-topology.md) for its evidence and its
flaws.[^agentbalance]

## Open: who does the scheduling

That scheduling is the competence says nothing about what performs it. The options stay
open, and **a combination is as likely as any one of them**:

- **Hand-written policy.** Deterministic rules decide what runs, how often, and on which model.
- **Learned.** A trained model decides routing and topology. Sakana's Fugu picks a worker per
  step with a learned selection head, and on Terminal Bench beats the best single model it
  routes to by alternating between GPT-5.5 and Claude Opus 4.8, "calling in Claude-Opus-4.8
  at particular, critical debugging points".[^fugu] Conductor learns, with reinforcement
  learning, both which agents talk to which and what each is told.[^conductor] Both are
  recorded, with how they are trained and evaluated, under "Learned orchestration" below. AnyMAC's
  router is a 117M-parameter GPT-2 that, at each step, picks the next role — roles may
  repeat — and which earlier outputs that role reads, trained per dataset on 80 questions with
  a reward discounted by the number of steps; it averaged 90.6% against G-Designer's reported
  89.8%, on baseline figures copied rather than rerun.[^anymac] Puppeteer trains its
  orchestrator online, by REINFORCE, on a reward of correctness minus a cost that grows with
  steps and tokens; over one run of about 200 tasks it learned to stop earlier when its agents
  were strong and to choose cheaper agents when they were weak — measured on the same stream
  it learned from.[^puppeteer]
- **A dumb dispatcher with an agent as orchestrator.** Hermes Agent's kanban keeps "the board
  plus the dumb dispatcher": the dispatcher does exactly three things — recompute which tasks
  are ready, claim one atomically, spawn its worker — and decomposition and routing live in an
  LLM orchestrator profile.[^hermes-kanban-spec] The board is recorded in
  [Hermes](/context/hermes.md). LLMCompiler measures a narrower form of the
  same split: an LLM planner writes the whole task graph, with placeholders for the outputs
  later tasks depend on, and a dispatcher with no LLM starts each task once its inputs exist.
  On the authors' ParallelQA benchmark the planner accounted for 8% of failures — executing
  tasks 64%, composing the final answer 28% — with three planner errors in total once tool
  definitions and examples were adequate.[^llmcompiler] That benchmark was built so that
  searches rarely fail, and its tasks are tool calls, not agent tasks. MAS-GPT trains a 32B
  model to write the whole multi-agent system for a query as executable code in one call;
  untrained, the same model could not.[^mas-gpt]
- **A combination.** For instance, a deterministic scheduler that owns the graph and enforces
  the invariants, with a learned component choosing models inside it. Pythia's production
  coding assistant is one such combination: it enforces hard-coded transitions between agents
  and uses an LLM to pick the next agent only for edge cases, which concentrates the
  transition probabilities. Output lengths per role were stable, with coefficients of
  variation from 0.15 for the planner to 0.45 for the engineer.[^pythia]

Scheduling tasks is not the only layer that needs agent knowledge. Resource policies such as
caching, batching, placement and fairness may sit in a separate runtime layer between the
agent framework and the serving engine — see
[Serving agent workloads](/context/serving-agent-workloads.md).[^runtime-layer]

Two things the evidence already says, whichever way this goes:

- **A learned router is not automatically better than a simple one.** In TRINITY's
  comparison, one learned router (RouterDC) scored 0.28 on RLPR against 0.32 for random
  selection.[^trinity] Routing needs its own evaluation; independent router benchmarks find
  the same at larger scale, and per-step routing inside agent runs has its own costs — see
  [model choice](/context/model-choice.md).
- **The [derivation/effect invariant](/context/derivation-and-effect-tasks.md) is enforced
  structurally in every option.** Whatever chooses the work, it does not get to decide
  whether an effect may run twice.

Deciding *whether* to fan out is a routing decision of its own, and its errors are not
symmetric. Skeleton-of-Thought splits an answer into points written in parallel, which harms
answers whose parts depend on each other: wrongly parallelising costs quality, while wrongly
declining costs only speed. Its authors trained a 120M-parameter classifier on 1,030 labelled
questions, in two minutes, with a loss that penalises false positives more heavily. Against
human labels on 218 questions, prompted GPT-4 wrongly parallelised 66 of the 160 questions
humans marked unsuitable and wrongly declined 3 of 58; the small classifier wrongly
parallelised 25 and wrongly declined 31.[^sot] The paper treats the router's bias as a design
choice, set by the loss, rather than a tuning detail.

## Learned orchestration: Sakana's Fugu

Sakana AI's Fugu is the closest existing system to the *learned* option above: a trained model
that decides, per task, which frontier models work on it and how. It is sold as a single model
behind the usual chat and responses endpoints, and used as the model inside existing coding
agents such as Codex and Claude Code.[^fugu-readme] This section records what the technical
report and the two papers it builds on say, as a point of comparison; it makes no choice for
drome.

### Two orchestrators, one interface

Fugu comes in two forms at different points between speed and quality.[^fugu]

- **Fugu** chooses one worker model at each step and passes the step to it unchanged, so a call
  costs about as much time as calling the chosen model directly. It descends from TRINITY.
- **Fugu-Ultra** writes a small multi-agent workflow — up to five steps — for each request, and
  takes longer. It descends from Conductor.

Both draw on the same pool of frontier models from three providers. Later releases added a "Fugu
Max", made it the default, and published Ultra in pinned versions so that a new release does not
change the model under a user who has not chosen it.[^fugu-notes] The lab says it updates the
pool and retrains its orchestrators as new models are released.[^fugu-readme] To the caller the
orchestration is invisible: what reaches the harness is one model's answer, not the steps behind
it.

### Routing one step at a time

Fugu's router is a small language model with a light prediction head, one score per worker. It
reads the request, and the head turns an early hidden state into a choice; nothing is generated,
so the decision is cheap. Only the head and the scales of a few weight matrices are
trained.[^fugu] In TRINITY, the same design with a 0.6B model and about 10,000 trainable
parameters picked both a model and a role each turn — thinker, worker or verifier — and stopped
when a verifier accepted the answer, within five turns. Using the hidden state of the last token
instead of the one before it cost ten points on code; dropping the roles cost six on
math.[^trinity]

Training happens in two stages.[^fugu]

1. **Supervised, from measured performance.** Every worker attempts each verifiable task several
   times; the average rewards become a soft target over workers, so models that do about as well
   share the credit rather than one being declared best.
2. **Evolution, on whole runs.** Starting from that, an evolution strategy adjusts the router on
   multi-turn tasks built from real sessions in coding agents — repository context, edits, tool
   calls and execution feedback — scored only on whether each task was finally completed. The
   report found this more stable than supervised training for such tasks, and found that runs
   exposed differences benchmarks hide: some models plan well but handle tools and files poorly,
   and others the reverse.

TRINITY's comparison of training methods under the same small evaluation budget favoured the
evolution strategy clearly: on four benchmarks it scored 0.62, 0.88, 0.92 and 0.40, against 0.25,
0.46, 0.50 and 0.27 for a policy-gradient method, whose choices stayed close to uniform. Random
search collapsed onto a single model or role, and supervised imitation was close behind but needs
a best-model label per question, which does not scale to multi-turn work. Prompting Gemini 2.5 Pro
to make the same choices did markedly worse.[^trinity]

On Terminal Bench, Fugu beat the best single model in its pool by switching between GPT-5.5 and
Claude Opus 4.8 during a run, bringing Opus in at debugging points.[^fugu] This is the per-step
routing that [model choice](/context/model-choice.md) records elsewhere, learned rather than
written.

### Writing the workflow

Conductor, the basis of Fugu-Ultra, is a language model trained with reinforcement learning to
write, for each question, a list of steps: a natural-language subtask, the worker that should do
it, and an *access list* naming which earlier steps' outputs that worker sees. The reward is zero
if the lists cannot be parsed, one if the workflow's final answer is right and one half
otherwise.[^conductor] Structurally this is a small task graph with explicit read edges — the
shape [communication topology](/context/communication-topology.md) studies — produced per request.

- **What it learned.** Without being told to, a 7B Conductor split problems, wrote focused
  instructions for each worker, combined independent attempts with a final round of debate, and
  used about three steps on average though five were allowed. It spent more steps on code than on
  multiple-choice knowledge questions, and reasoned about difficulty before writing the plan. A 3B
  version chose the same workers but wrote worse instructions and scored lower.[^conductor]
- **Changing the pool.** Fine-tuned with a random subset of workers on each question, Conductor
  worked with whatever pool it was given: with open models only, it beat Claude Sonnet 4 by almost
  10%; with closed models only, it matched its original results.[^conductor]
- **Calling itself.** Allowed to name itself as a worker, with a limit on depth, it revised its own
  plan after seeing a worker's answer; on one code benchmark, where GPT-5 did unexpectedly badly,
  it shifted later steps to other models, gaining 2.2 points for under twice the
  calls.[^conductor]

Fugu-Ultra adds tools. Because any worker can call a tool at any time, the system must record
which worker made each call and where that worker sits in the workflow, so results go back to
the right worker. Within a workflow each worker sees only its own tool calls and the outputs its
access list names; otherwise the first worker to touch the environment set the direction for
every later one — "orchestration collapse". Across the turns of a conversation, workers do see
earlier workflows' tool calls, so they need not rediscover the same files.[^fugu] The first rule
is recorded under [speculation and fuse](/context/speculation-and-fuse.md); the second is a form
of the shared context that [serving](/context/serving-agent-workloads.md) and "What carries
between nodes" deal with.

### What the traces show

The report describes recurring strategies:[^fugu]

- **A tree whose aggregator varies.** Two workers attempt a problem independently and a third
  combines them — Gemini when the question turned on obscure facts, GPT when it turned on
  mathematics. Systems with a fixed aggregator, such as Mixture-of-Agents, are held back when
  the aggregator is weak at the task.
- **Build, then audit.** GPT builds; Opus lists the concrete risks in what was built — including
  a reachability check that had passed only because a stray server was answering — and GPT fixes
  them.
- **Fresh eyes.** After Opus followed a bug into a dead end, GPT, starting from a clean slate,
  found that the server error was a symptom of a client-side concurrency bug.
- **A specialist for one part.** A cryptanalysis task was built by Opus and its key derivation
  redone from first principles by GPT.

Routing followed known strengths — GPT for mathematics and the terminal, Gemini for chemistry and
biology.[^fugu]

### Searching wider or deeper

From the same lab, AB-MCTS is a tree search over whole answers that decides at every node whether
to generate a fresh answer or refine an existing one using feedback such as test results, instead
of fixing the number of branches in advance.[^ab-mcts] With a budget of 128 calls it had the best
average rank across three coding and reasoning benchmarks and two models, though repeated sampling
stayed best on ARC-AGI at that budget; given 512 calls, AB-MCTS kept improving on ARC-AGI where
repeated sampling levelled off. A fixed-width search was sensitive to its width, which is the
point of choosing adaptively.[^ab-mcts]

Its multi-model form attaches one "generate" option per model at every node. On the harder ARC-AGI-2
public set, repeated sampling with o4-mini found a correct program for 23% of problems within 250
calls, AB-MCTS with o4-mini for 27.5%, and the multi-model search with Gemini 2.5 Pro and
DeepSeek-R1 added for over 30% — including problems no single model solved, where one model's wrong
program led another to a right one. Choosing two final answers by a simple rule scored 19.2%, over
ten points below what the search had found: selection again was the gap.[^ab-mcts] This is the
evidence [test-time compute](/context/test-time-compute.md) records for other methods.

### What the results show

Against its own workers, Fugu-Ultra led on most of eleven benchmarks: 73.7% on SWE-Bench Pro
against 69.2% for the best single model, and 82.1% on Terminal Bench 2.1 against 78.2%. The lighter
Fugu led on four and trailed the best single model on four others, including SWE-Bench Pro
(59.0% against 69.2%); on a customer-service benchmark every system but one scored about
21%.[^fugu] The repository edition of the report
gives the same figures.[^fugu-repo-report] In TRINITY, the router came close to the best-per-
question result of its seven models on three of four benchmarks, beat every single model even
when those were given five times the tokens or five rounds of self-revision, and used a fraction
of the tokens of Mixture-of-Agents.[^trinity] Conductor beat self-revision and four multi-agent
methods trained on the same pool, with fewer calls than all but one.[^conductor]

### What the evidence leaves out

- **Chosen setups.** TRINITY chose its benchmarks and its model pool by maximising how much picking
  the best model per benchmark would gain over any single model — the setting most favourable to
  a router.[^trinity] Conductor used the same pool and benchmarks.[^conductor]
- **Uneven baselines.** Fugu's baselines are mostly figures reported by the model providers, run in
  other harnesses; Fugu itself ran in minimal ones.[^fugu] Conductor's headline table compares
  against the best figures found anywhere, including undisclosed methods.[^conductor]
- **No cost or latency.** The report's abstract promises a description of the infrastructure and
  design principles; neither edition contains one, and neither gives cost or latency
  figures.[^fugu][^fugu-repo-report] There are no ablations of Fugu itself.
- **Small or selected examples.** The applied examples are anonymised, with the mapping to real
  models changed from one example to the next; several are single tasks, three seeds or selected
  games, and the research-automation gain is small (validation loss 0.9774 against
  0.9781).[^fugu]
- **Internal inconsistencies.** TRINITY's text gives the prompted-coordinator average as 64.14 and
  its table as 53.76.[^trinity] On MMLU, majority voting over five samples of one model scored
  91.57 against TRINITY's 91.56.[^trinity]
- **Limited budgets.** TRINITY capped each worker at 4,096 output tokens with minimal reasoning;
  its record code result came after its choices had narrowed to the three closed models and the
  cap was lifted.[^trinity] TRINITY and Conductor
  had no tools.[^trinity][^conductor]

### Running it

The repository installs Fugu into Codex or Claude Code. The installer pins the version of Codex
it was tested with, backs up the configuration and the session index before switching versions,
and turns off Codex features that would reach other network services — remote plugins — and
unbounded connection retries, so that a failing endpoint gives a bounded, reported
error.[^fugu-commands][^fugu-notes] The launcher checks for configuration updates at most once
an hour and never blocks start-up.[^fugu-commands]

## Agents that spawn agents

Two systems let the graph grow from inside rather than being drawn up front.

- **MegaAgent.** It borrows the shape of an operating system.
  - An admin agent splits a task into subtasks, creates a group of agents for each, and writes
    their procedures itself instead of relying on hand-written ones. Groups at the same level
    run in parallel and talk through a message queue.
  - Each agent keeps a checklist. Admins check output formats — a generated program that does
    not run is flagged, logged and retried — check results against the requirements, and
    restart agents that stop early or loop.
  - It built a board game with seven self-created agents in 800 seconds, where the baselines
    did not finish, and coordinated about 590 agents in a policy simulation. The evidence is a
    few case studies, with no cost figures.[^megaagent]
- **Self-Organized Agents.** A *mother* agent splits a function into sub-functions and spawns
  a *child* — or another mother — for each, so every agent handles a roughly constant amount
  of code while the total grows with the number of agents. Tests run at the root, and feedback
  flows down the tree. On HumanEval with GPT-3.5 it beat a single reflecting agent by 5 points;
  the authors note it depends on the quality of generated tests and was tried only on that
  benchmark.[^soa]

Both make task creation an agent's decision. In drome that decision is a task like any other,
and the tasks it creates carry it in their lineage.

## Two sources of width: decomposition and redundancy

A graph of agent work runs wide in two different ways, and the sources read so far measure
each separately.

- **Decomposition** — independent parts of one task run at once. LLMCompiler plans the
  independent calls up front and executes them concurrently: 1.80× faster than ReAct on
  two-way HotpotQA comparisons and 3.74× on eight-way Movie Recommendation, at comparable or
  better accuracy. Where the graph cannot be known in advance it replans from intermediate
  results, one round at a time; on Game of 24 that was 2.89× faster than Tree-of-Thoughts at
  comparable success.[^llmcompiler]
- **Redundancy** — whole attempts at the same task run at once. M1-Parallel argues this is
  what remains when each step depends on the last and plans are made during execution, which
  in its view makes parallelising inside one plan impractical.[^m1-parallel] See
  [speculation and fuse](/context/speculation-and-fuse.md).

Skeleton-of-Thought is the single-round baseline that LLMCompiler and SPRINT set themselves
against. A model writes a short skeleton, then every point is expanded in parallel: above 2×
faster on 8 of 12 models, up to 2.39×, and 1.89–2.33× on the question categories where quality
held — knowledge, generic, common-sense, role-play, counterfactual. On math, coding, writing
and Fermi estimates, where later points need earlier ones, quality fell; and a model that
ignored the instruction to keep points short gained almost nothing.[^sot] Its authors
proposed dependency graphs with re-planning as the fix, which is what LLMCompiler and SPRINT
measured. Its latencies for local models are estimated from profiling tables.

Decomposition does not lose on sequential work, but it does not gain from parallelism there
either. On HotpotQA's sequential "bridge" questions LLMCompiler beat ReAct — 26.3% against
23.1%, 4.70 s against 6.42 s — and its authors attribute the gain to avoiding ReAct's repeated
calls.[^llmcompiler]

How an agent chooses its next step — acting with interleaved reasoning, tree search, or
decomposing only when a step fails — is recorded in
[planning and acting](/context/planning-and-acting.md).

**Open: granularity.** LLMCompiler's tasks are tool calls lasting seconds; M1-Parallel's
attempts are agent teams working for minutes. No source read so far measures decomposition at
the scale of a drome task, where the parts are themselves agent work.

### What bounds the speedup

Running N parts in parallel does not come close to N× faster, because some of the work stays
serial. On Movie Recommendation, LLMCompiler's planning and final answer together took more
than half of its end-to-end latency, and the slowest of the parallel searches averaged 1.13 s
against 0.61 s across all of them — the join waits for the straggler.[^llmcompiler] The
authors' latency model puts the speedup anywhere between about 1× and N× depending on which
dominates, and names the two levers: less planning overhead, fewer stragglers. Streaming tasks
out of the planner as they are written gained 1.01–1.30×.

The overhead can outweigh the gain. On WebShop, LLMCompiler was slower than ReAct — 10.48 s
against 5.98 s with gpt-3.5-turbo — because of planning, while succeeding far more often,
48.2% against 19.8%, because it explored every item a search returned.[^llmcompiler]

The straggler is the problem Spark's speculation was built for, arising here among
independent tasks rather than duplicates.

A second kind of straggler sits inside a stage. FlashEvolve found that self-evolution loops
run each LLM-heavy stage to completion before the next begins, and that each stage waits for
its longest generations, whose lengths are long-tailed.[^flashevolve] Joining the stages with
queues, so that stages and steps overlap, raised the rate of new candidates 3.5× on a local
GPU and 4.9× through an API over the synchronous loop. Score progress within 30 minutes
averaged 1.43× across the three workloads where the baseline progressed at all — 2.27×,
1.15× and 0.88×.

More parallelism is not automatically faster. A batch-parallel baseline, Combee, produced
fewer candidates per minute on IFBench with 40 parallel requests than with 10 — 0.7 against
1.2 — and progressed more slowly, 0.55× against 1.39×. More concurrent workers also make more
work stale, and scaling one stage moves the bottleneck to another. Adjusting each stage's
worker count toward the median production rate lowered raw validation throughput but yielded
the most accepted candidates per minute.[^flashevolve]

Waiting for an environment is a serial term too. Most of the 32 tool sandboxes SpecBox
measured took 2–4 s to start, and heavy ones up to about 20 s. Starting them while the model
is still generating — triggered from the token stream, and for the next step from a
first-order model of past tool-to-tool transitions — cut cumulative preparation latency 4.53×
against starting on demand, came within 10.6% of keeping every sandbox warm, and at 20
queries per second gave a P99 end-to-end latency of 88.7 s against 257.2 s.[^specbox] With
cross-step prediction, the average wait at the tenth turn was 97 ms, against 583 ms with
within-step prediction alone.

How two predictors were combined mattered. Triggering on either a fast, noisy keyword match or
a slower, precise semantic match waited 124 ms on average and cold-started 5% of the time;
requiring both waited 394 ms with no cold starts; a weighted score waited 1,308 ms and
cold-started 45%, because its fixed threshold stopped matching as contexts shifted.[^specbox]
The evidence is modest: 200 trajectories synthesised by an LLM planner, replayed with one seed
against one API model.

Parallel branches also re-send what they share. Each Skeleton-of-Thought point request repeats
the question and the skeleton, about 6.8 times per question, so prompt tokens through an API
rose 60–89× — a ratio inflated by questions only about 10 tokens long, and roughly 620–910
tokens in absolute terms. Locally, processing the shared prefix once cut the ratio to
29–39×.[^sot] The authors describe the method as trading throughput for latency: it helps
while serving capacity sits idle, and competes for that capacity once it is saturated.

In real coding-agent requests, tools rather than models set the pace. In TraceLab's trace,
tool execution took 59.8% of request response time and generation 41.0%. Tool latency was
heavy-tailed — calls over a minute were 4.9% of Claude's calls but 92% of its tool time — and
steps issued only 1.2 tool calls on average, so the decomposition width measured above was
rarely used.[^tracelab] For Codex, time around tool calls beyond their own execution was 18.6%
of tool time, with a 99th percentile of 10 s, which the authors suspect is approval.

## Why not a single capable agent

Day 2 documents the monolithic ceiling: the more tools one agent holds, the worse its
decisions, because the search space for its next action grows; context overloads; and one
bad instruction takes down everything.[^day-2] Specialisation is the scaling mechanism.
drome's task nodes are the unit of specialisation.

The monolithic ceiling does not make every multi-agent arrangement better. In G-Designer's
comparison over six reasoning and coding benchmarks, single GPT-4 agents using ComplexCoT or
self-consistency averaged 84.99–85.35%, above five-agent chain, star, tree and random-graph
topologies (82.07–84.58%), though below the complete graph, debate and the learned
topologies — see [Communication topology](/context/communication-topology.md).[^g-designer]

Specialisation has a cache cost. Agents with distinct system prompts share no cached prefix,
and on one production platform more than 40% of requests had zero or very few cache
hits.[^pythia] See [Serving agent workloads](/context/serving-agent-workloads.md).

[^day-2]: Day 2, *Agent Tools & Interoperability* — monolithic ceiling, scaling friction,
    contextual overload, single point of failure.
[^day-3]: Day 3, *Agent Skills* §7 — DAG orchestration, decoupled state, file message bus.
[^rdd]: Zaharia et al., *Resilient Distributed Datasets* (NSDI '12) — §2.1, RDD abstraction;
    §4, representing RDDs.
[^mapreduce]: Dean & Ghemawat, *MapReduce* (OSDI '04) — §3.3, "Semantics in the Presence of
    Failures" (p. 5).
[^fugu]: Sakana AI, *Sakana Fugu Technical Report* (arXiv 2606.21228v2) — §1; §3.1
    (parametrization, supervised fine-tuning, evolutionary strategies); §3.2 (Conductor,
    function-calling workflows, training); §4.1 (model card, agentic coding, scientific
    reasoning); §4.2; §4.3; §4.4; appendices A and B.
[^conductor]: Nielsen, Cetin, Schwendeman, Sun, Xu and Tang, *Learning to Orchestrate Agents in
    Natural Language with the Conductor* (ICLR 2026; arXiv 2512.04388v5) — "Learning to conduct an
    orchestra of models"; "Extending the RL Conductor"; "Evaluating the RL Conductor".
[^hermes-kanban-spec]: Nous Research, *Hermes Kanban v1 design spec* — §3.1–3.2, three-plane
    architecture; §6, the orchestrator profile.
[^trinity]: Xu, Sun, Nielsen, Cetin and Tang, *TRINITY: An Evolved LLM Coordinator* (ICLR 2026;
    arXiv 2512.04695v3) — "Efficient parametrization"; "Tri-role coordination"; experiments;
    ablations; comparison of training methods; appendices on model and task selection,
    additional baselines and token usage.
[^m1-parallel]: Zhang et al., *Optimizing Sequential Multi-Step Tasks with Parallel LLM
    Agents* (arXiv 2507.08944) — "Introduction"; "Main results".
[^llmcompiler]: Kim et al., *An LLM Compiler for Parallel Function Calling* (arXiv
    2312.04511) — "Methodology"; "Streamed Planner"; "Results", including the WebShop
    application; appendix "Failure Case Analysis", "Parallel Speedup Modeling" and
    "Additional Experiments on the HotpotQA Bridge Benchmark".
[^flashevolve]: Hu et al., *FlashEvolve: Accelerating Agent Evolution with Asynchronous Stage
    Orchestration* (arXiv 2605.08520) — "Inefficiency in Agent Evolution"; "Adaptive Workflow
    Control"; "Improvement on GEPA"; "Ablation Studies", concurrent workers.
[^specbox]: Zhang et al., *SpecBox: Speculative Sandbox Scheduling for Efficient LLM Agent
    Serving* (arXiv 2607.23933) — "Execution Bottlenecks in Agent Runtimes"; "Reuse-Aware Data
    Transmission"; "Implementation"; "End-to-End Performance"; "Micro-Benchmarking".
[^sot]: Ning et al., *Skeleton-of-Thought: Prompting LLMs for Efficient Parallel Generation*
    (arXiv 2307.15337) — "SoT Evaluation"; "SoT with Router"; "Limitations, Future Work, and
    Open Questions"; appendix "Implementation Details of SoT with Router" and "Overhead of
    SoT in Different Scenarios".
[^tracelab]: Zhu et al., *TraceLab: Characterizing Coding Agent Workloads for LLM Serving*
    (arXiv 2606.30560) — "Autonomous Loop"; "Timing Distribution"; "Tool Calls".
[^pythia]: Yu, Shu et al., *Pythia: Exploiting Workflow Predictability for Efficient
    Agent-Native LLM Serving* (arXiv 2604.25899) — "Challenges in Serving LLMs for a
    Multi-Agent Workflow"; "Clairvoyance in Agent-Native Serving".
[^runtime-layer]: Zhang, Kim and Hu, *A Policy-Driven Runtime Layer for Agentic LLM Serving*
    (arXiv 2605.27744) — "The Agent Runtime Layer".
[^tokendance]: Bian, Wu, Zhang et al., *TokenDance: Scaling Multi-Agent LLM Serving via
    Collective KV Cache Sharing* (arXiv 2604.03143) — "Accuracy Influence".
[^topas]: Ni, Tian, Zhang, Li and Tan, *TOPAS: Workflow-Aware Prefix-State Scheduling for
    Multi-Agent LLM Serving* (arXiv 2608.25523) — "Base Transition Utility", task-level
    admission progress.
[^g-designer]: Zhang, Yue, Sun et al., *G-Designer: Architecting Multi-agent Communication
    Topologies via Graph Neural Networks* (ICML 2025; arXiv 2410.11782) — "Experiments", main
    results table.
[^macnet]: Qian, Xie, Wang et al., *Scaling Large-Language-Model-based Multi-Agent
    Collaboration* (ICLR 2025; arXiv 2406.07155) — "Memory Control"; "How Do Different
    Topologies Perform Against Each Other?".
[^agentbalance]: Cai, Ning and Liu, *AgentBalance: Backbone-then-Topology Design for
    Cost-Effective Multi-Agent Systems under Budget Constraints* (arXiv 2512.11426) —
    "Background", problem formulation; "Difficulty-Aware Pool Selection"; appendix "Details of
    Metrics".
[^anymac]: Wang, Tan, Chen et al., *AnyMAC: Cascading Flexible Multi-Agent Collaboration via
    Next-Agent Prediction* (EMNLP 2025; arXiv 2506.17784) — "Problem Formulation";
    "Methodology"; "Experiments"; "Limitations".
[^mas-gpt]: Ye, Tang, Ge et al., *MAS-GPT: Training LLMs to Build LLM-based Multi-Agent
    Systems* (ICML 2025; arXiv 2503.03686) — "Methodology"; "Experiments", including "Analysis
    of MAS-GPT".
[^puppeteer]: Dang, Qian, Luo et al., *Multi-Agent Collaboration via Evolving Orchestration*
    (NeurIPS 2025; arXiv 2505.19591) — "Method"; "Experiments"; appendix "Supplementary
    Evaluation" and "Limitations".
[^fugu-repo-report]: Sakana AI, *Sakana Fugu Technical Report*, repository edition (SakanaAI/fugu,
    PDF converted) — same sections and model card.
[^ab-mcts]: Misaki, Inoue, Imajuku, Kuroki, Nakamura and Akiba, *Wider or Deeper? Scaling LLM
    Inference-Time Compute with Adaptive Branching Tree Search* (NeurIPS 2025; arXiv 2503.04412v5) —
    method; experiments; appendix "Multi-LLM AB-MCTS".
[^fugu-readme]: Sakana AI, *SakanaAI/fugu* README (commit 0e04afcc10d8).
[^fugu-commands]: Sakana AI, *SakanaAI/fugu* `docs/commands_details.md` (commit 0e04afcc10d8) —
    installer and launcher flags; version management.
[^fugu-notes]: Sakana AI, *SakanaAI/fugu* release notes `0001`–`0011` (commit 0e04afcc10d8).
[^megaagent]: Wang, Wang, Tang, Li, Chen, Liang and He, *MegaAgent: A Large-Scale Autonomous
    LLM-based Multi-Agent System Without Predefined SOPs* (arXiv 2408.09955) —
    "Hierarchical Task Management"; "Hierarchical Monitoring"; experiments.
[^soa]: Ishibashi and Nishimura, *Self-Organized Agents: A LLM Multi-Agent Framework toward Ultra
    Large-Scale Code Generation and Optimization* (arXiv 2404.02183) — "Self-organized Agent
    Framework"; results; conclusion.
