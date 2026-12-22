---
type: Problem
title: Harness failures are misdiagnosed as model failures
description: When an agent misbehaves the blame goes to the model, so investment goes to the next frontier release rather than to the scaffolding that actually caused the failure.
tags: [premise, harness, investment]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: day-1
    resource: raw/google-sdlc/Day_1_v3.md
    author: org:Google
  - id: day-3
    resource: raw/google-sdlc/Day_3_v3.md
    author: org:Google
  - id: llmcompiler
    resource: raw/multi-agent/llmcompiler.tex
  - id: sprint
    resource: raw/planning/sprint-enabling-interleaved-planning-parallelized-execution.tex
  - id: parathinker
    resource: raw/test-time-compute/parathinker-native-parallel-thinking-as-new.tex
  - id: mast
    resource: raw/multi-agent/mast-why-multi-agent-systems-fail.tex
---

# Harness failures are misdiagnosed as model failures

A raw model is not an agent. It becomes one when a harness gives it state, tool execution,
feedback loops and enforceable constraints. Yet when an agent does something wrong, the
first instinct is to blame the model, and the remedy is to wait for a better one.

Most agent failures, examined honestly, are configuration failures: a missing tool, a vague
rule, an absent guardrail, or a context window stuffed with noise.[^day-1]

## Evidence

- On Terminal Bench 2.0 one team moved a coding agent from outside the Top 30 to the Top 5
  by changing **only the harness**, with no model change. A separate LangChain study raised
  a coding agent's score 13.7 points by altering only the system prompt, tools and
  middleware around a fixed model.[^day-1]
- A reverse-engineering of Claude Code v2.1.88 found **98.4% of the codebase is operational
  infrastructure** — permission classifiers, context compaction, subagent delegation,
  session storage — and 1.6% is the agent loop.[^day-3]
- **Structure did what prompting could not, on the same models.** ReAct stopped early on
  about 85% of Movie Recommendation questions, answering before all eight searches were done.
  A prompt written against early stopping and looping raised its accuracy from 68.60% to
  72.47%; LLMCompiler, which plans every search before executing any, completed all of them
  in 99% of cases and reached 77.13%. On HotpotQA with LLaMA-2 70B, about 10% of ReAct runs
  looped past four calls and scored under 10% on those questions; with the prompt, about 5%
  of the sequential "bridge" questions still looped.[^llmcompiler] The fixed plan has a cost:
  in under 3% of cases, ReAct's extra, adaptive search did better than the plan.
- **Most multi-agent failures are failures of design and coordination.** MAST, built from
  1,642 traces across seven frameworks that failed 41–86.7% of their tasks, classes about 44%
  of observed failures as system design — step repetition, missed stopping conditions,
  disobeyed specifications — and about 32% as misalignment between agents; the remaining 24%
  are failures of verification. Changing the system around the same model helped: on 32
  programming tasks, clearer roles lifted ChatDev from 25.0% to 34.4%, and a loop that ends
  only when a reviewing agent signs off, to 40.6% — five more tasks. The effect depended on
  the model: in AG2 a new topology was a significant gain with GPT-4o and not with
  GPT-4.[^mast]

## Why it persists

The model is the legible part. It has a version number, a benchmark score and a release
announcement; the harness is diffuse, unversioned, and belongs to the team rather than the
vendor. Attributing a failure to the harness requires observability most teams do not have,
so the model absorbs the blame by default.

## Why this is drome's premise

drome is a bet that the harness is where the leverage is. If this problem is not real —
if agent reliability is dominated by model capability and the surrounding engineering is
incidental — then drome is solving a problem that the next model release dissolves.

That makes P0 the **falsifiable premise** of the project rather than a feature request.
Every other problem in this folder assumes it.

## Pressure on the premise

The premise names its own falsifier: a model release that dissolves the problem. Two papers
show one part of a harness moving into the weights.

- **The diagnosis agrees.** ParaThinker finds that a reasoning model's accuracy plateau is a
  limit of how compute is spent, not of the model. Averaged over four math benchmarks, its
  1.5B base model scored 49.2% with a 16K-token budget and 49.8% with 128K, while majority
  voting over eight 16K-token paths reached 60.4%.[^parathinker]
- **The remedy was trained in, cheaply.** ParaThinker fine-tunes 1.5B and 7B models on 6.2K
  examples to write several independent reasoning paths at once and summarise them, reaching
  63.2% on the same average.[^parathinker] SPRINT fine-tunes a 7B reasoning model on 1,700
  restructured traces to plan independent subtasks and execute them in parallel — the
  decomposition that systems such as LLMCompiler obtain by prompting a planner.[^sprint]
- **Neither is a model alone.** SPRINT still needs a runtime that alternates the model between
  planner and executor roles, snapshots context and runs the executors concurrently.
  ParaThinker needs a custom inference engine, attention masks that keep the paths apart, and
  a rule for when to stop them.[^sprint][^parathinker] What moved was the boundary between
  model and harness, not the need for a harness.

Both are confined to math and science questions, with models of 7B parameters or fewer, and
neither involves tools, side effects or persistence.

**Open: which parts of a harness can move into a model.** Structure *within* a reasoning
episode — how to decompose, when to branch, how to combine — has now been trained in. Whether
authority, effects, persistence, cost control or tool orchestration can follow is not tested
by any source read so far. The premise may hold for some of these and not for others.

[^day-1]: Day 1, *The New SDLC With Vibe Coding* — "Harness Engineering: What surrounds the
    model" — observing the harness; the Terminal Bench and LangChain harness-only results.
[^day-3]: Day 3, *Agent Skills* — §5, "What's actually inside an agent runtime" — the Claude
    Code v2.1.88 reverse-engineering.
[^llmcompiler]: Kim et al., *An LLM Compiler for Parallel Function Calling* (arXiv
    2312.04511) — "Embarrassingly Parallel Function Calling"; appendix "Accuracy Analysis:
    ReAct vs. LLMCompiler" and "Additional Experiments on the HotpotQA Bridge Benchmark".
[^sprint]: Biju et al., *SPRINT: Enabling Interleaved Planning and Parallelized Execution in
    Reasoning Models* (arXiv 2506.05745) — "Methodology"; "Experimental Setup"; appendix
    "Implementation Details", "Inference".
[^parathinker]: Wen et al., *ParaThinker: Native Parallel Thinking as a New Paradigm to Scale
    LLM Test-time Compute* (arXiv 2509.04475) — "Understanding the Scaling Bottleneck";
    "Model Design"; "Training and Deployment of ParaThinker"; "Scalability and Performance".
[^mast]: Cemri et al., *Why Do Multi-Agent LLM Systems Fail?* (arXiv 2503.13657v3) —
    "Introduction"; "The Multi-Agent System Failure Taxonomy"; appendix "Intervention Case
    Studies".
