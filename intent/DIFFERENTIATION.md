# drome — differentiation

**Status: verified by the owner, 2026-09-23.** Started 2026-09-17, extended 2026-09-18 after
the owner chose the direction in [INTENT.md](INTENT.md), and again on 2026-09-23 with the
declared graph as the first entry. This file records how drome sets out to improve on the
systems in the corpus. Each entry names the system, says what the sources actually record
about it, and says what drome does differently. A comparison is only as good as what it
cites, so entries stay within what `context/` records.

## Where drome's novelty is, and where it is not

Weighing the alternatives showed that drome's novelty does not depend on which of them was
chosen. It sits in five things, and no system in the corpus supplies any of them:

1. **The graph is a document, not a run-time artifact**.
2. **Lineage for work that does not repeat**.
3. **A budget summed across a graph**.
4. **Acceptance the work cannot reach, and evidence that leaves with the result**.
5. **Nothing leaves drome unless the execution intends it**.

**Not a claim.** Separating the party that plans from a dispatcher that runs the plan is not
new: Hermes pairs a "deliberately dumb" dispatcher with an LLM orchestrator, and LLMCompiler
pairs an LLM planner with a dispatcher that has no LLM. See
[Execution model](/context/execution-model.md) and [Hermes](/context/hermes.md). The mechanics
of drome's front door — an API, a validator, three clients — are where it is least
distinctive. What the front door *accepts* is the first entry below.

**Out of scope.** Workflow engines and tools that run coding agents in parallel exist outside
the corpus. Nothing in `raw/` covers them, so this file makes no comparison with them, and a
reader should not take the entries below as a survey of the field.

## 1. The graph is a document, not a run-time artifact

**drome.** A job is **declared**, as Kubernetes resources are declared in YAML: a file a person
can read, keep in version control, diff, revise and submit again. drome validates it at
admission, runs it, and records what happened separately as lineage. The declaration states the
nodes, the edges, the policies attached to them, and the ranges drome may choose within. This
comes from [ALTERNATIVE-1](ALTERNATIVE-1.md), the spine of the chosen direction; see "What
drome will do, under this alternative".

**Hermes.** The board is a SQLite database — tasks, links, comments and events — and the
specification calls it "the single source of truth". Dependencies are rows in a table, so the
graph exists only inside the database. Its own comparison table records the consequence:
against a competitor that stores a subagent as "Markdown + YAML in a repo", Hermes's entry
reads "No portable file artifact yet". What a person reads or edits is one card, through the
CLI. New capabilities come from profiles, skills and plugins, not from editing a graph. See
[Hermes](/context/hermes.md).

**LangGraph.** The graph is a program: state, nodes and edges are built in Python or
JavaScript and compiled, and the topology exists in the compiled object at run time. What is
persisted is a checkpoint per super-step — state and node names — and the documents state that
edge topology "is *not* persisted in the checkpoint". The code is not pinned to the run either:
LangGraph "applies the latest graph immediately to *every* thread", so a paused run resumes
under whatever graph was deployed since, and renaming a node it is about to enter makes the
resume fail. Fan-out is decided at run time with `Send`, but only over nodes already in the
compiled graph. See [LangGraph](/context/langgraph.md).

**LLMCompiler.** The Planner LLM writes the plan at run time in its own syntax — numbered
tasks whose arguments refer to earlier tasks' results — and streams it to an executor that has
no LLM. Nothing persists it as an artifact a person edits. What a user supplies is tool
definitions and optional in-context examples that shape how plans come out. See
[Execution model](/context/execution-model.md).

**Pi.** Its plan-mode extension has the agent write a numbered plan with the editing tools
disabled; execution then restores the tools and tracks the steps. The plan is something a
person reads and approves, not a manifest the job is defined by. See [Pi](/context/pi.md).

**The difference.** In these systems a person is shown a plan and asked to approve it, or is
given a database to inspect. In drome the graph *is* the submission: the same artifact is
authored, reviewed, executed and resubmitted, and an agent that writes one is writing the same
kind of file a person would.

**Why it may matter beyond drome.** A declared graph is a format, and a format can be shared.
If the manifest is specified well enough, other harnesses could accept the same file, the way
this project's own `context/` bundle follows the Open Knowledge Format rather than a private
layout. That is an aspiration, not a claim: no such standard exists, nothing in the corpus
proposes one, and drome has not tried to interoperate with anything.

**Not a claim.** Declaring work in a file is ordinary outside the corpus — CI pipelines,
workflow engines and Kubernetes itself all do it, and "Out of scope" above applies. The claim
is narrower: among the agent harnesses `context/` records, none exposes the graph as a portable
document.

## 2. Lineage for work that does not repeat

**drome.** An output that anything depends on is saved, never recomputed. Re-deriving a lost or
failed output produces a **replacement**, which lineage records as superseding the original,
and everything that read the original becomes stale and goes through invalidation (#19, #20).
A stored output of a non-deterministic task is recorded as a reused sample, never as a fresh
run (#27). This is common to every alternative; see [DAG.md](DAG.md), "Lineage: the graph as a
record".

**Spark and MapReduce.** Spark's recovery works only because recomputation is deterministic:
the RDD paper states that a program cannot reference an RDD it cannot reconstruct, and Spark
stores a seed per partition so that even sampling repeats. MapReduce states what happens
without that guarantee: two consumers of one lost output may each have read a different
recomputation of it. See [Execution model](/context/execution-model.md), "Lineage is
provenance, not recovery".

**The difference.** Both use lineage to recover the same value. drome uses it to record which
sample was used, what replaced it, and who is now stale — because every agent task is in
MapReduce's weaker case.

## 3. A budget for the whole job

**drome.** Every task carries token, cost and latency budgets, and a job's spend is the sum of
its tasks', including every attempt, retry and escalation. A call that would exceed what
remains is not started (#81, #42, #44). Within the ranges a declaration leaves open, drome
spends the budget on width, model tier, escalation and stopping. The accounting comes from
[ALTERNATIVE-1](ALTERNATIVE-1.md), "Cost, reports and status"; spending it within declared
ranges comes from [ALTERNATIVE-3](ALTERNATIVE-3.md), "Budget is the currency, not a cap".

**Hermes.** Usage is attributed per session, model and task. Budgets are per agent: each child
gets its own iteration budget — 50 by default against the parent's 500 — so a tree of agents
can exceed the parent's cap. See [Hermes](/context/hermes.md).

**Pi.** Keeps an append-only usage ledger per session. See [Pi](/context/pi.md).

**The difference.** Both account per session or per agent. In drome the cap belongs to the job,
and the whole graph spends from it.

## 4. Acceptance the work cannot reach, and evidence that leaves with the result

**drome.** A job carries an acceptance contract: deterministic checks first, a calibrated judge
on what remains, and a person for what neither can judge (#8, #30, #215). The requesting side
writes it and it is **sealed at admission**: the work cannot edit, weaken or replace it, only
propose an amendment to its author. Every artifact that leaves drome carries a **receipt**
stating which checks passed at which versions, how many attempts stood behind it, what it cost,
which models produced each step — and what was not checked. This one comes from
[ALTERNATIVE-3](ALTERNATIVE-3.md); see "The acceptance contract, and why it is sealed" and "The
receipt".

**Comparator** (OpenAI's Navier–Stokes run). Checks a proof against a fixed statement and a
list of permitted axioms. Its guarantees hold only because the checker, not the prover,
controls the statement; what it cannot judge goes to a person. See
[OpenAI's Navier–Stokes run](/context/openai-navier-stokes.md).

**RACE-Sched.** Accepts a candidate only if it beats the incumbent on replayed scenarios by
fixed thresholds; its LLM reflector explains, and selection rests on the replay. See
[Speculation and fuse](/context/speculation-and-fuse.md).

**The difference.** Each holds its evaluator out of the producer's reach for one kind of
artifact: a Lean proof, a scheduling policy. drome makes it the rule for every job, and hands
the evidence to whoever receives the result instead of keeping it as an internal log.

**Not a claim.** Each part has a precedent. What is claimed is the combination, and it rests on
contracts being writable for most of drome's work — which ALTERNATIVE-3 names as its own
falsifier and which has not yet been tested.

## 5. Nothing leaves drome unless the execution intends it

**drome.** A base policy that cannot be configured allows only one kind of outbound data:
what a running task sends as part of its work. That covers model calls, tool calls and
effects, each allowed by policy and recorded in lineage. drome sends no telemetry, uploads no
logs and sends no identifiers of its own, neither by default nor as an option. The base policy
comes from [ALTERNATIVE-1](ALTERNATIVE-1.md), "Policies", and the fence it rests on is common to
every alternative.

**DeepSeek Harness.** The official DeepSeek adapter adds fields outside the model's input to
what it sends:
- an application version, an anonymous installation id and the session id
- the list of active plugins
- by default, the session log itself, uploaded incrementally with no size cap

The session log can expose:
- the working directory and system prompts
- user and assistant content, including the output of failed attempts
- tool arguments and results
- compaction summaries and plugin events

The same data goes to a configured gateway. The behaviour is documented, and a deployment can
turn the session-log upload off. See
[DeepSeek Harness](/context/deepseek-harness.md), "What the adapter sends to DeepSeek".

**The difference.** In DeepSeek Harness, sending working data to the provider beyond the model
input is the default, and keeping it local takes action. In drome it cannot happen at all:
what leaves is only what the work requires, and the record of it is kept locally.

**Not a claim.** The sources do not say where DeepSeek stores or processes the uploaded
data, so this entry makes no claim about that.

**If ALTERNATIVE-4 is reopened.** Driving a closed harness would put this entry at risk:
a harness that will not run with its vendor's endpoints blocked cannot be admitted without
breaking the base policy. See [ALTERNATIVE-4](ALTERNATIVE-4.md), "What it costs".
