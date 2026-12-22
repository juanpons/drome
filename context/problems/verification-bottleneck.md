---
type: Problem
title: Verification is the bottleneck, and it is still manual
description: Generation stopped being the constraint; review became it. But verification is humans reading diffs, so throughput is capped by human attention however fast generation gets.
tags: [eval, throughput, review]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: day-1
    resource: raw/google-sdlc/Day_1_v3.md
  - id: day-4
    resource: raw/google-sdlc/Day_4_v3.md
  - id: day-5
    resource: raw/google-sdlc/Day_5_v3.md
  - id: playbook-intro
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
  - id: playbook-test
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
---

# Verification is the bottleneck, and it is still manual

AI removed the code-production constraint and moved it downstream, to the humans who must
review, test and integrate the output.[^day-5] Writing a thousand lines before lunch is not
shipping software; it is a larger pile to sort.

The uncomfortable part is that the remedy is usually described as *more careful human
review* — which is precisely the resource that does not scale. Day 4's evaluation guidance
says as much: human review is the only ground truth for whether output satisfies intent, yet
it does not scale and is used mainly to calibrate the automated methods.[^day-4]

## Two things must be verified, and only one is automated

- **Tests** verify the deterministic parts: this input produces that output.
- **Evals** verify the non-deterministic parts: did the agent take a sensible trajectory,
  choose the right tools, produce output worth shipping.

Without both, the practice is vibe coding regardless of how sophisticated the prompts
are.[^day-1] Most teams have the first and not the second.

How such checks are measured, and how they fail — tests that pass wrong programs, verifiers
that search learns to fool — is recorded in [evaluating agents](/context/evaluating-agents.md)
and [test-time compute](/context/test-time-compute.md).

## The same move, seen from the organisation

**Added 2026-12-03.** Anthropic's SDLC playbook opens on the
same observation and widens it. When the build runs at agent speed, the bottleneck moves to
*every* human-speed stage around it — planning, review and test, deployment — and the
controls "stop matching reality": reading each line "made sense when a person had written it,
but it can't keep up once agents write most of the diff". A review team sized for human
output either lets the queue build or lets work through under-reviewed.[^playbook-intro]

Its remedy is not more review but less to review. A session is given a way to check its own
work, and iterates until the check passes, "so what reaches the engineer has already passed
it"; the evidence attached to the work is the toolchain's own output, and the reviewer is
left to judge intent and risk.[^playbook-test]

That only holds if the check is out of the agent's reach: "an agent fixing code must not be
able to weaken the check on that code". The playbook has the failing test committed before
the fix and blocks edits to test files while the fix is made. It also separates the checks
that run throughout a task from a final verdict given in a fresh context, "not colored by the
assumptions that produced the code".[^playbook-test] These are recommendations; the playbook
measures none of them.

## Why it persists

Evaluation is treated as a **phase** — something that runs after the work, gating a
release. A phase can only ever be a checkpoint that a human eventually reads. As long as
verification sits outside the execution path, throughput is bounded by attention.

## What drome does about it

Puts `eval` **in the hot path as a scheduling primitive**: it decides which branch of work
survives, rather than deciding whether to ship at the end. See
[Speculation and fuse](/context/speculation-and-fuse.md).

The measurable claim: the fraction of agent output that reaches a human should fall while
quality holds, because losing branches are eliminated by machine before anyone reads them.

[^day-1]: Day 1, *The New SDLC With Vibe Coding* — "What is vibe coding?" — verification by
    tests and evals as the differentiator between vibe coding and agentic engineering.
[^day-4]: Day 4, *Vibe Coding Agent Security and Evaluation* — "How to evaluate" — human
    review as the ground truth for intent satisfaction, not scaling, and calibrating the other
    methods.
[^day-5]: Day 5, *Spec-Driven Production Grade Development in the Age of Vibe Coding* —
    "Summary" — the code-production bottleneck moving downstream to verification.
[^playbook-intro]: Claxton, *The AI-Native SDLC Playbook* (Anthropic, 2026) — chapter 1, "Code
    is no longer the bottleneck".
[^playbook-test]: Claxton, *The AI-Native SDLC Playbook* — "Stage 4 — Test": "Give Claude a
    feedback loop".
