---
type: Reference
title: LangGraph — a checkpointed graph runtime for agents
description: LangChain's LangGraph as a point of comparison for drome — a graph of shared state, nodes and edges declared in code and run in Pregel-style super-steps, a checkpoint per super-step and per-task writes, three durability modes, at-least-once nodes and the idempotency left to the application, interrupts that re-run the node, replay and forks from any checkpoint, fan-out with Send, retries, timeouts and compensation, subgraphs, the latest code applied to every paused thread, a threat model that stops at the library, and the limits of the evidence.
tags: [comparison, recovery, effects, lineage, orchestration, approval, security]
status: draft
generated: { by: claude-opus-5-5, at: 2026-11-10T00:00:00Z }
sources:
  - id: lg-overview
    resource: raw/langgraph/docs/src/oss/langgraph/overview.mdx
    author: org:LangChain
  - id: lg-products
    resource: raw/langchain/docs/src/oss/concepts/products.mdx
    author: org:LangChain
  - id: lg-graph-api
    resource: raw/langgraph/docs/src/oss/langgraph/graph-api.mdx
    author: org:LangChain
  - id: lg-pregel
    resource: raw/langgraph/docs/src/oss/langgraph/pregel.mdx
    author: org:LangChain
  - id: lg-functional
    resource: raw/langgraph/docs/src/oss/langgraph/functional-api.mdx
    author: org:LangChain
  - id: lg-persistence
    resource: raw/langgraph/docs/src/oss/langgraph/persistence.mdx
    author: org:LangChain
  - id: lg-checkpointers
    resource: raw/langgraph/docs/src/oss/langgraph/checkpointers.mdx
    author: org:LangChain
  - id: lg-fault
    resource: raw/langgraph/docs/src/oss/langgraph/fault-tolerance.mdx
    author: org:LangChain
  - id: lg-interrupts
    resource: raw/langgraph/docs/src/oss/langgraph/interrupts.mdx
    author: org:LangChain
  - id: lg-time-travel
    resource: raw/langgraph/docs/src/oss/langgraph/use-time-travel.mdx
    author: org:LangChain
  - id: lg-subgraphs
    resource: raw/langgraph/docs/src/oss/langgraph/use-subgraphs.mdx
    author: org:LangChain
  - id: lg-compat
    resource: raw/langgraph/docs/src/oss/langgraph/backward-compatibility.mdx
    author: org:LangChain
  - id: lg-threat
    resource: raw/langgraph/repo/.github/THREAT_MODEL.md
    author: org:LangChain
---

# LangGraph — a checkpointed graph runtime for agents

LangGraph, from LangChain, describes itself as "a low-level orchestration framework and runtime
for long-running, stateful agents".[^lg-overview] Work is a graph of shared state, nodes and
edges, written in Python or JavaScript; deterministic steps and model-driven steps sit in the
same graph, and the runtime adds checkpoints, streaming, human-in-the-loop pauses and memory. It
"does not prescribe prompts or agent architecture".[^lg-overview] LangChain's own map puts it in
the *runtime* layer, alongside durable-execution engines such as Temporal and Inngest, beneath
agent frameworks (LangChain itself) and agent harnesses (its Deep Agents).[^lg-products] Of the
systems in the corpus it is the one whose unit of work is most like drome's: a graph of tasks,
recorded step by step, that can pause for a person and be resumed. This concept records what the
documents say, as a point of comparison; it makes no choice for drome.

**Origin:** created 2026-11-10 from the documentation subset in `raw/langgraph/` — the graph,
functional and Pregel pages, persistence, checkpointers, fault tolerance, interrupts, time travel,
subgraphs, backward compatibility, and the repository's threat model — at the owner's request,
for review.

## A graph declared in code

A graph has three parts: a typed *state* shared by the whole application, *nodes* that read state
and return updates, and *edges*, fixed or conditional, that pick what runs next. "In short: nodes
do the work; edges decide what runs next."[^lg-graph-api] State keys can carry *reducers*, which
say how several updates to the same key combine — appended, summed, or overwritten.[^lg-graph-api]
A builder object collects nodes and edges in code and is then *compiled*; compilation checks the
structure, for example for orphaned nodes, and is where checkpointers and breakpoints are
attached. A graph must be compiled before it can run.[^lg-graph-api]

A second API, the *functional* one, writes the same work as an ordinary function marked as an
entrypoint, calling *tasks* — decorated functions whose results are checkpointed and which start
running as soon as they are called.[^lg-functional] Both APIs compile to the same runtime.[^lg-pregel]

So the graph is a program, not a document. Its topology exists in the compiled object at run
time; edge topology "is *not* persisted in the checkpoint", only node names and state
are.[^lg-compat] Compare [drome's declared graph](/intent/DIFFERENTIATION.md), where the manifest is
the artifact that is reviewed, submitted and kept.

## Super-steps and channels

The runtime is named after Google's Pregel and follows its bulk-synchronous model.[^lg-pregel]
Nodes are *actors* that read from and write to *channels*; each step has three phases:

- **Plan** — choose the actors subscribed to channels that changed in the previous step;
- **Execute** — run them all in parallel "until all complete, or one fails, or a timeout is
  reached", with channel updates invisible to the others until the step ends;
- **Update** — apply the step's writes to the channels.

The loop repeats until no actor is selected or a step limit is reached.[^lg-pregel] Nodes that run
in parallel share one super-step; nodes in sequence take separate ones.[^lg-graph-api] The step limit
is the *recursion limit*: by default 10,007 super-steps per run since version 1.1.4, after which
the run fails with an error.[^lg-graph-api] It counts steps, not tokens or money.

Channels differ in how they combine writes: the last value wins, a pub-sub topic accumulates, a
binary operator folds updates into a running value, and a newer *delta* channel stores only each
step's increment, so a long message list is not re-serialised into every checkpoint. The delta
channel's reducer runs when the value is rebuilt, not when it is written, so it must be pure and
associative; side effects or clock reads inside it give a different result on each
replay.[^lg-pregel]

## A checkpoint per super-step

With a *checkpointer* attached, the runtime saves the state of a *thread* — a conversation or run,
named by a `thread_id` — at every super-step boundary, each checkpoint linked to its
parent.[^lg-checkpointers] Inside a step, each node's output is also written as it finishes, as a
*pending write* tied to the in-progress checkpoint: if one node in the step fails, the others'
writes are already durable and are not re-run on resume.[^lg-checkpointers] The storage design is two
tables, one row per super-step for checkpoints and one row per node output for
writes.[^lg-checkpointers]

How eagerly checkpoints are written is a run-time choice, the *durability mode*:

| Mode | When state is written | What a crash loses |
|---|---|---|
| `exit` | only when the run ends, errs or pauses | everything since the run began |
| `async` | while the next step executes | possibly the latest checkpoint |
| `sync` | before the next step starts | nothing already reached |

[^lg-checkpointers]

Long-term data that should outlive a thread — user preferences, facts — goes in a separate
*store*, keyed by namespace and shared across threads.[^lg-persistence] Retention is the
application's job: checkpoints "accumulate" over long conversations, and the fix offered is to
prune them.[^lg-persistence] The threat model lists the same point as a threat: no TTL, pruning or
data lifecycle in the library's savers, so conversation history containing personal data "may
accumulate without bounds".[^lg-threat]

## At-least-once, and the effect is the application's

A node is the unit of checkpoint and retry. After a retry, an interrupt or a crash, "the affected
node runs again from the start of its function. Side effects before the pause run
again."[^lg-graph-api] The fault-tolerance page names the semantics: retries give "**at-least-once**
semantics for node execution", and "It does not make external side effects happen exactly
once."[^lg-fault] Payments, emails and external writes sit outside the checkpoint boundary, and
"Application code must make those effects idempotent."[^lg-fault]

The advice on how is specific:

- send an idempotency key with the effect, and make the key **durable before** the effect runs —
  generated in an earlier node, or derived from state already checkpointed, never generated in
  the same node, since a retry would make a new one;[^lg-fault]
- treat a missing acknowledgement as unknown: "Treat missing local state as unknown, not as
  proof the effect did not happen", and ask the provider before compensating or
  continuing;[^lg-fault]
- move effects that cannot be made idempotent out of retryable nodes, into an error handler or
  a separate worker that deduplicates by task id.[^lg-fault]

A *task* inside a node is the finer tool: its result is stored, so on resume the enclosing node
replays from the start but completed tasks return their stored results instead of running
again.[^lg-graph-api][^lg-functional] That replay requires determinism: tasks and interrupts must be
reached in the same order, or the stored results are matched to the wrong calls.[^lg-functional]
The documents give a table for choosing the unit — plain function, task, subgraph, or node — by
what should happen on resume.[^lg-graph-api]

Compare [derivation and effect tasks](/context/derivation-and-effect-tasks.md): LangGraph has no
type that marks a node as an effect, so the runtime treats every node alike and the distinction
lives in how the application writes its code.

## Interrupts re-run the node

A node pauses for outside input by calling `interrupt()` with any JSON value; the runtime saves
state and "waits indefinitely". The caller resumes it by invoking the graph again with a
`Command(resume=…)` on the same thread, and that value becomes the return value of the
`interrupt()` call.[^lg-interrupts] The `thread_id` is "effectively your persistent cursor".[^lg-interrupts]

Resumption does not continue from the line that paused. "The runtime restarts the entire node from
the beginning", so code before the interrupt runs again.[^lg-interrupts] Several interrupts in one
node are matched to resume values "strictly index-based", which gives the page its rules: do not
wrap `interrupt` in try/except, do not reorder or conditionally skip interrupts, do not loop them
on non-deterministic logic, and do not perform non-idempotent operations before
one.[^lg-interrupts] An interrupt bypasses retry policies and error handlers.[^lg-fault]

Compare [blocked tasks and escalation](/context/blocked-and-attribution.md): the interrupt is
LangGraph's form of a blocked node — it can continue, given an answer — but whom it asks is up to
the application that called the graph.

## Replay and fork from any checkpoint

Every checkpoint can be a starting point. *Replay* invokes the graph from a past checkpoint;
nodes before it are not re-run, nodes after it are, and "LLM calls, API requests, and interrupts
fire again and may return different results".[^lg-time-travel] *Fork* edits a past checkpoint's state
and continues from there; it "does **not** roll back a thread. It creates a new checkpoint that
branches from the specified point. The original execution history remains intact."[^lg-time-travel]
A fork can be written as if a named node produced it, and can even claim a node ran when it did
not.[^lg-time-travel]

So the history of a thread is a tree of checkpoints, kept, with branches. What it does not track
is what depended on what: a fork does not mark any other thread or output as stale, and replay
recomputes rather than reuses. Compare [lineage in drome's execution
model](/context/execution-model.md), where a replacement output supersedes the original and makes
its readers stale.

## Fan-out decided at run time

Normal edges choose among nodes fixed when the graph was built. For a number of workers known
only at run time, a conditional edge returns `Send` objects, each naming a node and its own input;
the runtime runs them in parallel and reducers merge their writes.[^lg-graph-api] A node can also
return a `Command` that both updates state and names the next node, or targets the parent graph
from inside a subgraph.[^lg-graph-api] The graph's shape is fixed; which parts of it run, and how
many times, is decided as it runs. Nothing in the documents lets a running node add a new kind of
node to the graph.

## Retries, timeouts and compensation

Each node can carry a retry policy (by default three attempts, exponential backoff with jitter,
retrying any exception outside a listed set that includes `ValueError`, `TypeError`,
`RuntimeError` and `OSError`, and HTTP errors only on 5xx), a timeout, and an error
handler.[^lg-fault] Timeouts come in two kinds: a hard *run* limit, and an *idle* limit
reset by any sign of progress — state writes, streamed output, tokens, tool calls, or an explicit
heartbeat.[^lg-fault] Writes from a timed-out or failed attempt are discarded before the next.[^lg-fault]

The error handler runs only after retries are exhausted. It receives the failure and can update
state and route elsewhere, which the page presents as the Saga or compensation pattern — for
example refunding after a payment node fails.[^lg-fault] Failure provenance is checkpointed, so a
handler interrupted by a crash sees the same failure on resume.[^lg-fault] The page sorts recovery
by who fixes it: the system (retry), the developer (handler), the model (write the error into
state and route back), a person (interrupt), or nobody (let the run fail).[^lg-fault]

A run can also be *drained*: asked to stop at the next super-step boundary, leaving a resumable
checkpoint, without pre-empting a node already running — the pattern offered for SIGTERM.[^lg-fault]

## Subgraphs

A compiled graph can be a node of another. A subgraph runs in one of three modes: *per
invocation* (the default; fresh each call, inheriting the parent's checkpointer so it can pause
within the call), *per thread* (state accumulates across calls), or *stateless* (no checkpoints,
no interrupts).[^lg-subgraphs] By default the parent treats a whole subgraph as one super-step, so
time travel cannot land between its nodes.[^lg-time-travel] A per-thread subgraph cannot be called
twice in parallel: both calls write the same namespace and conflict.[^lg-subgraphs]

## The latest code runs every paused thread

"Unlike workflow engines that pin a run to the version of code it started with, LangGraph applies
the latest graph immediately to *every* thread", new or resumed.[^lg-compat] Fixes reach in-flight
runs at once; the cost is that every deploy is a compatibility change against stored
checkpoints. Renaming or removing a node a paused thread is about to enter makes the resume fail;
renaming a state key drops its saved value; tightening a field can break old
state.[^lg-compat][^lg-graph-api] The documents add *business* compatibility — a change that is valid
but should not apply to threads started under the old logic — handled by the application, for
example by recording a version in state and branching on it.[^lg-compat]

## Security stops at the library

The repository's threat model treats LangGraph as a library: users control their code, model
choice and deployment, and the database behind the checkpointer is assumed to be access-controlled
by the user.[^lg-threat] Its verified high-severity threats are all about reading checkpoints back:
arbitrary code execution through deserialisation when strict mode is off (the default), when a
pickle fallback is enabled, or when a JSON constructor allowlist is opened.[^lg-threat] Encryption of
stored state is optional, through an AES key in an environment variable, and the model records
that the encrypted serialiser silently accepts unencrypted data.[^lg-threat]

Out of scope, by design: prompt injection leading to tool execution, dangerous tool arguments,
indirect injection through tool output, malicious node code, and cross-thread access by guessing a
`thread_id` — "any caller with a valid thread_id can access that thread's state" without
application-level auth.[^lg-threat] The framework's part is narrower: route tool calls only to
registered tools, enforce channel type contracts, and let system-injected values overwrite any the
model supplies.[^lg-threat] Nothing in the documents runs a node in a sandbox or keeps a secret out
of a node's reach. Compare [security](/context/security.md) and [ambient
authority](/context/problems/ambient-authority.md).

## Limits

These are user documentation and a threat model, not measurements; they report no performance or
reliability numbers. The narrative docs come from an untagged documentation repository, pinned
by commit, and may describe features ahead of or behind the library tag stored beside them. The
threat model says of itself that it is "automatically generated", "experimental", and "not an
authoritative security reference".[^lg-threat] The server that LangChain sells for running graphs in
production, and the LangSmith platform, are closed source and outside the corpus; where the docs
say the server "handles persistence automatically", how it does so is not recorded
here.[^lg-persistence] Budgets, cost limits and model choice are not runtime concerns in these pages;
the recursion limit is the only cap.[^lg-graph-api] The corpus copy is a selection of 29 files, not
the source code.

[^lg-overview]: LangChain, *LangGraph overview*, docs commit f186a4e577f8.
[^lg-products]: LangChain, *Runtimes, frameworks, and harnesses*, docs commit f186a4e577f8.
[^lg-graph-api]: LangChain, *Graph API overview*, docs commit f186a4e577f8 — "Graphs";
    "Super-steps"; "Compiling your graph"; "Reducers"; "Re-execution and idempotency"; "Choose the
    unit of work"; "Send"; "Command"; "Graph migrations"; "Recursion limit".
[^lg-pregel]: LangChain, *LangGraph runtime*, docs commit f186a4e577f8 — "Overview"; "Channels";
    "DeltaChannel"; "High-level API".
[^lg-functional]: LangChain, *Functional API*, docs commit f186a4e577f8 — "Task"; "Determinism".
[^lg-persistence]: LangChain, *Persistence*, docs commit f186a4e577f8 — "Checkpointer vs. store";
    "Troubleshooting common issues".
[^lg-checkpointers]: LangChain, *Checkpointers*, docs commit f186a4e577f8 — "Why use
    checkpointers"; "Threads"; "Checkpoints"; "Durability modes"; "Build a custom checkpointer".
[^lg-fault]: LangChain, *Fault tolerance*, docs commit f186a4e577f8 — "Retries"; "Retry
    boundaries and idempotency"; "Timeouts"; "Error handling"; "Recovery strategies"; "Graceful
    shutdown".
[^lg-interrupts]: LangChain, *Interrupts*, docs commit f186a4e577f8 — introduction; "Rules of
    interrupts".
[^lg-time-travel]: LangChain, *Use time-travel*, docs commit f186a4e577f8 — "Replay"; "Fork";
    "Subgraphs".
[^lg-subgraphs]: LangChain, *Use subgraphs*, docs commit f186a4e577f8 — "Subgraph persistence".
[^lg-compat]: LangChain, *Backward compatibility*, docs commit f186a4e577f8 — introduction;
    "Technical compatibility"; "Business compatibility".
[^lg-threat]: LangChain, *Threat Model: LangGraph*, langgraph 1.2.20, `.github/THREAT_MODEL.md`
    (generated 2026-03-28) — "Assumptions"; "Trust Boundaries"; "Threats" T1–T3, T10, T11;
    "Out-of-Scope Threats".
