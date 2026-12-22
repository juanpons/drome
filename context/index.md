---
okf_version: "0.2"
title: drome context bundle
description: Knowledge an agent needs to work on drome correctly — method, workflow, conventions and domain.
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
---

# drome context bundle

An [Open Knowledge Format](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md)
v0.2 bundle. Every non-reserved `.md` file in this tree is one concept, carrying YAML
frontmatter with at minimum a `type`. `index.md` is a reserved filename.

## Type vocabulary

Deliberately small. Add a type only when a concept genuinely does not fit an existing one.

| `type`       | For                                                            |
|--------------|----------------------------------------------------------------|
| `Method`     | How we work — the SDD approach and its rationale                |
| `Workflow`   | An ordered process with defined gates and hand-offs             |
| `Policy`     | A rule that constrains what may be done, and by whom            |
| `Convention` | A choice that could have gone either way, recorded so it holds  |
| `Reference`  | External facts — specs, tools, environment                      |
| `Problem`    | A failure mode in the agentic SDLC that drome intends to resolve |
| `Design`     | A decision about how drome itself is built                       |

## Trust and lifecycle

Concepts carry `status` (`draft` | `stable` | `deprecated`) and, where relevant,
`generated: { by, at }` and `verified: { by, at }`. An agent-written concept is
`draft` and unverified until a human reviews it; `verified` is what promotes it to `stable`.
This makes review state a queryable field rather than a remembered convention.

## Contents

### How we work

- [Context, intent, specs — findings, choices, testable statements](/context/context-intent-specs.md)
  — `Method`. The three layers, and the test that decides where a statement belongs.
- [Anthropic's AI-native SDLC playbook — a loop of committed artifacts](/context/anthropic-sdlc.md)
  — `Reference`. Six stages as a loop, an artifact committed at each stage's end that starts
  the next, people at the gates, advisory skills behind deterministic hooks, and an agent that
  acts up to the production gate. Draft, awaiting review.
- [Curated and derived knowledge stay separate](/context/knowledge-graph-separation.md)
  — `Convention`. Why this bundle and machine-built or externally-sourced material are
  governed differently.
- [Tooling — adopted and deliberately deferred](/context/tooling.md)
  — `Reference`. External tools in use, those declined for now, and their revisit triggers.

### What drome is

- [Execution model — a DAG of agent tasks](/context/execution-model.md)
  — `Design`. The spine: lineage, references not payloads, where the Spark analogy
  holds and breaks, and Sakana's Fugu as learned orchestration.
- [Derivation tasks may be duplicated; effect tasks may not](/context/derivation-and-effect-tasks.md)
  — `Policy`. The invariant that makes everything else safe.
- [Speculation and fuse — many attempts, one survivor](/context/speculation-and-fuse.md)
  — `Design`. Fan-out across models, fuse as a cheap-signal cascade, promoting runners-up.
- [Blocked tasks, escalation and failure attribution](/context/blocked-and-attribution.md)
  — `Design`. Blocked (can continue) vs stalled (dead), the error taxonomy, output
  contracts and backward attribution.
- [Communication topology — who sees whose output](/context/communication-topology.md)
  — `Design`. Which tasks read which outputs, attempts that read each other, and when
  sharing misleads.
- [Model choice — routing and cascades](/context/model-choice.md)
  — `Design`. Choosing the model per task before it runs or escalating after, the signal
  that decides, abstention, and where a query may be sent.
- [Test-time compute — how much to spend on one task](/context/test-time-compute.md)
  — `Design`. Coverage against selection, verification that scales, spending by difficulty,
  overthinking, and test-time compute in agent jobs.
- [Ensembling — combining several models' answers](/context/ensembling.md)
  — `Design`. Quality before diversity, choosing members, voting, ranking and synthesis, and
  ensembling below the answer on local models, and how the surveys divide the field.
- [Planning and acting — how an agent decides its next step](/context/planning-and-acting.md)
  — `Design`. Reasoning between actions, tree search and the way back it assumes,
  decomposing when a step fails, and retrieval inside reasoning.
- [Security in a graph of agents — where it leaks, what attacks it](/context/security.md)
  — `Design`. Leaking internal channels, attacks through messages, impersonated agents, what
  structure helped, trust across organisations, proposed controls, and links to earlier findings.
- [Evaluating agents — what a measurement of agent work can show](/context/evaluating-agents.md)
  — `Design`. Time horizons, reliability, grading deliverables, live benchmarks, false
  positives, fooled verifiers, simulated users, and counting budgets fairly.

### What drome is compared against

- [Hermes Agent — a durable task board for agents](/context/hermes.md)
  — `Reference`. Delegation against a durable board, runs and handoffs, how runs end, liveness,
  crashes and side effects, orchestrators, compression, goal loops and governed learning.
- [Pi — a durable runtime for agent conversations](/context/pi.md)
  — `Reference`. One restart point per operation, intent and settlement around effects, tool
  replay policy, durable cancellation, compaction, subagents, trust, and race-by-race testing.
- [DeepSeek Harness — an agent runtime built from plugins around one log](/context/deepseek-harness.md)
  — `Reference`. Model-visible means logged, crash repair without replay, subagents and their
  messaging, scripts and fresh-agent loops, fail-closed approval, what is sent home, testing.
- [LangGraph — a checkpointed graph runtime for agents](/context/langgraph.md)
  — `Reference`. A graph declared in code, super-steps, a checkpoint per step, at-least-once
  nodes, interrupts that re-run the node, replay and forks, compensation, the latest code on every
  paused thread, and a threat model that stops at the library. Draft, awaiting review.
- [LangChain — an agent framework of models, tools and middleware](/context/langchain.md)
  — `Reference`. One interface over many providers, agent = model + harness, limits counted in
  calls, context engineering, approval of tool calls, guardrails as hooks, multi-agent patterns
  priced, and security left to the developer. Draft, awaiting review.
- [OpenAI's Navier–Stokes run — agents at very large scale, checked by a proof kernel](/context/openai-navier-stokes.md)
  — `Reference`. Ten thousand agents in groups, formulations per group, reallocation and
  consolidation mid-run, cost, a proof checker and its assumptions, and agent use inside a lab.

### What drome runs on

- [Serving agent workloads — what the serving layer sees and can use](/context/serving-agent-workloads.md)
  — `Reference`. Cache behaviour, workflow-aware scheduling and bursts at the inference server,
  outputs that change with how they are served, and caches that leak across principals.

### Why drome exists

- [Problems drome intends to resolve](/context/problems/index.md)
  — ten `Problem` concepts distilled from the Google agentic SDLC papers, with evidence from
  the wider corpus. Start with
  [the premise](/context/problems/harness-not-model.md); the rest assume it.
