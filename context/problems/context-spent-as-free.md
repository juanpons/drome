---
type: Problem
title: Context is spent as though it were free, and degrades silently
description: Context overflow — not hallucination — is the most common production failure, and it degrades quality long before the window fills or anyone notices.
tags: [context, cost, degradation, state]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: day-1
    resource: raw/google-sdlc/Day_1_v3.md
  - id: day-3
    resource: raw/google-sdlc/Day_3_v3.md
  - id: llmcompiler
    resource: raw/multi-agent/llmcompiler.tex
  - id: tracelab
    resource: raw/serving-concurrency/tracelab-characterizing-coding-agent-workloads-llm.tex
  - id: memgpt
    resource: raw/context-and-serving/memgpt-towards-llms-as-operating-systems.tex
  - id: intrinsic-memory
    resource: raw/multi-agent/intrinsic-memory-agents-heterogeneous-multi-agent.tex
---

# Context is spent as though it were free, and degrades silently

The most common failure mode of agents in production is not hallucination. It is **context
overflow**: the model receiving more than it can effectively use and degrading quietly
before the operator notices.[^day-3]

Two findings ground it:

- **Lost in the Middle** (Liu et al., TACL 2024): retrieval accuracy is highest when
  relevant information sits at the start or end of the input and sags in the middle — a
  U-curve that persists in models trained for long contexts.[^day-3]
- **Context Rot** (Chroma Research, 2025): across 18 frontier models, performance degrades
  as input grows even with task difficulty held constant, and fastest when relevant content
  is hard to distinguish from distractors. The noise typical of real agent contexts — tool
  outputs, half-relevant retrievals, intermediate reasoning — is among the worst.[^day-3]

**Capacity is the wrong metric.** A 1M-token window can show significant degradation at 50K.[^day-3]

## Why it persists

The failure is silent. There is no error, no exception, no exit code — output quality just
gets worse, and the natural diagnosis is that the model is not good enough (see
[Harness failures are misdiagnosed as model failures](/context/problems/harness-not-model.md)).

It is also structurally invited. When state moves between steps by accumulating in the
prompt, context growth is not a mistake anyone made — it is how the system works.

## The cost dimension

Every token in front of the model is paid for on every turn and takes attention from every
other token. Day 1 frames context engineering as a financial lever, not just a technical
one: dumping a repository into each prompt is not viable at scale, and low first-pass
success rates create expensive retry loops.[^day-1]

The saving from not accumulating state in the prompt has been measured. LLMCompiler gives each
task only its own inputs, rather than appending every observation to one growing prompt, and
also calls the model fewer times. Against ReAct it cut input tokens per question from about
20,000 to 2,800 on Movie Recommendation (6.73× cheaper) and from 46,000 to 9,200 on
ParallelQA (4.65× cheaper).[^llmcompiler] Its authors also report — qualitatively, without
numbers — slightly fewer failures in extracting information, which they attribute to the
narrower context.

In real use, re-reading context is where most of the money goes. TraceLab's trace of about
4,300 coding-agent sessions with Claude Code and Codex, priced at list rates, puts 59.5% of
spend on reading cached history, 29.2% on fresh input and 11.2% on output: a typical step
re-reads about 116–126K cached tokens, adds about 860 new ones, and writes about
180–250.[^tracelab] Context also costs time — Codex's decoding slowed from about 74 to about
55 tokens per second between 12K and 185K tokens of context — and compaction, summarising the
context near its limit, happened in 9.7% of sessions, mostly in the middle of an autonomous
loop.[^tracelab] The trace comes from one research group's own daily use, over eight months.

## Paging context

MemGPT treats the context window like an operating system treats memory. A small main context
holds instructions, working notes and recent messages; everything else sits in external
storage the model reads and writes through function calls. At about 70% of the window, the
system warns the model to save what matters before older messages are evicted.[^memgpt] On
document questions, fixed-context baselines were capped by what their retriever put in front
of them, and on lookups nested several levels deep GPT-4 alone fell to zero while MemGPT kept
going. The approach depends on the model's function calling: with GPT-3.5 it did markedly
worse.[^memgpt]

In a multi-agent discussion, Intrinsic Memory Agents give each agent its own structured memory,
updated from that agent's outputs each turn and included in place of the full history, so that
each keeps its role. On three benchmarks it was not the best on average but was the most
consistent across runs; on a data-pipeline design task it produced better designs, as judged by
a model, for 32% more tokens.[^intrinsic-memory]

## What drome does about it

Moves state as **references, not payloads** — the context window is never the transport —
and treats active context as an allocated budget per task rather than a vessel to fill.

See [Execution model](/context/execution-model.md).

[^day-1]: Day 1, *The New SDLC With Vibe Coding* — "The Economics of AI Development" —
    "Context Engineering as a Financial Lever".
[^day-3]: Day 3, *Agent Skills* — §5, "The failure mode that breaks demos: context overflow"
    — Lost in the Middle (Liu et al., TACL 2024) and Context Rot (Chroma Research, 2025).
[^llmcompiler]: Kim et al., *An LLM Compiler for Parallel Function Calling* (arXiv
    2312.04511) — "Results", token and cost comparison; appendix "Failure Case Analysis".
[^tracelab]: Zhu et al., *TraceLab: Characterizing Coding Agent Workloads for LLM Serving*
    (arXiv 2606.30560) — "Session and Context Management"; "LLM generation", input and output
    length, timing.
[^memgpt]: Packer, Wooders, Lin, Fang, Patil, Stoica and Gonzalez, *MemGPT: Towards LLMs as
    Operating Systems* (arXiv 2310.08560) — "Queue Manager"; "MemGPT for document analysis".
[^intrinsic-memory]: Yuen, Gomez Medina, Su, Du and Sobey, *Intrinsic Memory Agents: Heterogeneous
    Multi-Agent LLM Systems through Structured Contextual Memory* (arXiv 2508.08997) — "Intrinsic
    Memory Agents"; "Benchmarking results"; "Data pipeline design performance".
