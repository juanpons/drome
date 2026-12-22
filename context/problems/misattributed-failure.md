---
type: Problem
title: Failure lands on the wrong node, and capable models hide it
description: In a chain of agents you cannot tell which stage failed — and a strong downstream model silently repairs a bad input, making the upstream defect invisible and inherited.
tags: [attribution, contracts, silent-failure, dag]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: day-1
    resource: raw/google-sdlc/Day_1_v3.md
  - id: day-3
    resource: raw/google-sdlc/Day_3_v3.md
  - id: who-and-when
    resource: raw/multi-agent/which-agent-causes-failures.tex
  - id: darkforest
    resource: raw/multi-agent/darkforest-less-talk-higher-accuracy-multi.tex
  - id: topologies
    resource: raw/multi-agent/understanding-information-propagation-effects-communication-topologies.tex
---

# Failure lands on the wrong node, and capable models hide it

When a multi-stage agent workflow produces a bad result, it is often impossible to decouple
routing from instruction quality from execution fidelity. Day 3 names this the **evaluation
illusion**: trajectory testing scores the composite system, not the component that
failed.[^day-3]

Debugging then becomes guesswork, and the usual response — improve the prompt of whichever
stage was looked at last — can as easily hurt as help.

## The worse case is the one that does not fail

A weak model given malformed input fails visibly, and you learn something. A **strong** model
infers what was meant, patches the gap and emits a plausible result. The upstream defect is
now invisible, baked into the output, and inherited by everything downstream.

Inheritance is measured. Once a wrong intermediate output is shared, later agents "adopt,
refine, or amplify it", and the system converges on a wrong answer with increasing
confidence;[^darkforest] densely connected topologies spread individual errors
furthest.[^topologies]

Day 1 describes the same shape for a single agent, as its 80% problem: the errors are not
syntax mistakes but wrong assumptions, and they are hard to detect precisely because the
output looks right and may pass basic tests.[^day-1] Carrying this to a graph, with repairs
nobody declared, is this concept's extrapolation.

**Open: does escalating to a more capable model make silent repair more likely?** The
argument is that capability and silent repair are the same faculty. No source read so far
tests it. The rule below does not depend on it: attribution alone justifies it.

## Why it persists

Validation is naturally written where the pain appears — at the consumer, which is the one
node that *cannot* correctly attribute the fault. And a model asked to do a job with bad
input has no instruction telling it that compensating is forbidden, so the helpful thing
and the correct thing diverge.

## What drome does about it

Two mechanisms, in order of preference:

1. **Output contracts validated at the producer's boundary** — schema, invariants, cheap
   checkable properties — so a faulty producer fails at itself and the consumer never sees
   the garbage. Cheapest available signal, and attribution becomes trivial. The
   alternative, reading the trace afterwards, is unreliable: on the Who&When benchmark the
   best automated method found the responsible agent 53.5% of the time and the decisive step
   14.2% (headline figures; per setting, 51–57% and 3.5–25.5%).[^who-and-when] What a contract should contain is still open.
2. **Backward attribution** for defects only visible downstream: the consumer is blocked, the
   fault is attributed to the producer, and the producer is re-derived carrying the
   consumer's complaint as evidence.

Plus a standing rule: **a task must never silently compensate for a bad input.** Repairing
upstream output is a declared action, never model initiative.

See [Blocked tasks, escalation and failure attribution](/context/blocked-and-attribution.md).

[^day-3]: Day 3, *Agent Skills* — "The Evaluation Toolkit" — "System vs. Skill: The
    Evaluation Illusion".
[^darkforest]: Li et al., *DarkForest: Less Talk, Higher Accuracy for Multi-Agent LLMs*
    (arXiv 2605.25188) — abstract; "Introduction", error propagation.
[^topologies]: Shen et al., *Understanding the Information Propagation Effects of
    Communication Topologies in LLM-based Multi-Agent Systems* (arXiv 2505.23352) — abstract;
    "Introduction".
[^day-1]: Day 1, *The New SDLC With Vibe Coding* — "The developer's evolving role:
    conductors and orchestrators" — "The 80% problem".
[^who-and-when]: Zhang et al., *Which Agent Causes Task Failures and When?* (arXiv
    2505.00212v3) — abstract; "Overall Performance".
