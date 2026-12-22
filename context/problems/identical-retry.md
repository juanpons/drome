---
type: Problem
title: Retry does not fit non-deterministic work
description: Classical schedulers retry identically — correct when compute is deterministic, useless when the failure was a judgment. There is no established notion of trying harder or trying differently.
tags: [scheduling, retry, escalation, non-determinism]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: day-4
    resource: raw/google-sdlc/Day_4_v3.md
  - id: mast
    resource: raw/multi-agent/mast-why-multi-agent-systems-fail.tex
  - id: gdpval
    resource: raw/evaluation/gdpval-evaluating-ai-model-performance-real.tex
  - id: best-route
    resource: raw/routing/best-route-adaptive-llm-routing-test.tex
---

# Retry does not fit non-deterministic work

Every mature scheduler retries. Spark re-runs a lost partition; a queue redelivers a failed
message. The assumption underneath is that the work is deterministic, so the failure was
environmental and a second identical attempt is worth making.

Agent tasks break that assumption in both directions:

- A repeated attempt is **not identical** — it is another sample from a distribution.
- The failure often was **not environmental**. The model chose badly, misread the request,
  or was not capable enough. Running the same model on the same input reproduces the same
  class of failure at full price.

## What is missing is a vocabulary of failure

"Failed" is not one thing. A task can fail because infrastructure blipped, because the
model was not strong enough, because the request was ambiguous, or because a guardrail
correctly stopped it. These demand opposite responses, and conflating them is expensive:

- Escalating an **underspecified** task to a stronger model does not supply what is missing.
  Given prompts cut to 42% of their length, without where the data was, how to approach the
  task or what to deliver, GPT-5 did worse and "struggled to figure out context".[^gdpval]
  Agents also rarely ask: proceeding on wrong assumptions instead of seeking clarification
  is 6.8% of the multi-agent failures MAST observed.[^mast]
- Retrying a **capability** failure identically burns tokens to reproduce a known result.
- Retrying a **policy** failure at all is an attempt to route around a guardrail.

**Open: is escalating an underspecified task worse than blocking it?** No source read so far
compares the two, or measures whether a stronger model is more confidently wrong. The
routing literature sends "complex or ambiguous" queries to larger models,[^best-route] but
there *ambiguous* means hard, not missing information. Cascades that defer to a human do so
on low confidence, without classifying the failure at all.

## Why it persists

Distinguishing these classes requires knowing *why* a task failed, which requires
observability into the agent's trajectory rather than just its exit status: a "success"
status can mask an agent whose logic has cascaded into a loop.[^day-4] Without that,
"retry N times then give up" is the only implementable policy — and it is the one that
produces doom loops. Loops are common: step repetition is 15.7% of the failures MAST
observed.[^mast]

## What drome does about it

Treats **model choice as a scheduling decision** and routes by error class: retry transient
failures, escalate capability failures, block on underspecification, fail closed on policy.
Non-determinism becomes a resource rather than a nuisance — if two attempts differ, run
several deliberately and choose.

See the taxonomy in [Blocked tasks, escalation and failure
attribution](/context/blocked-and-attribution.md) and
[Speculation and fuse](/context/speculation-and-fuse.md).

[^day-4]: Day 4, *Vibe Coding Agent Security and Evaluation* — observability and Denial of
    Wallet — a success status masking a hallucination loop.
[^mast]: Cemri et al., *Why Do Multi-Agent LLM Systems Fail?* (arXiv 2503.13657v3) — "The
    Multi-Agent System Failure Taxonomy" — FM-1.3 step repetition, FM-2.2 proceeding with
    wrong assumptions.
[^gdpval]: Patwardhan et al., *GDPval: Evaluating AI Model Performance on Real-World
    Economically Valuable Tasks* (arXiv 2510.04374) — appendix "Under-contextualized GDPval".
    One model, an earlier gold subset, and the result reported as a figure only.
[^best-route]: Ding et al., *BEST-Route: Adaptive LLM Routing with Test-Time Optimal Compute*
    (arXiv 2506.22716) — "Introduction", citing Hybrid LLM and RouteLLM.
