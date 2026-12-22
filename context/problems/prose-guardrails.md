---
type: Problem
title: Guardrails written as prose get ignored or argued around
description: Constraints expressed as instructions accumulate context debt and are eventually skipped by the model — and prose rules can be talked out of by a prompt injection.
tags: [guardrails, policy, context-debt, injection]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: day-3
    resource: raw/google-sdlc/Day_3_v3.md
  - id: day-5
    resource: raw/google-sdlc/Day_5_v3.md
  - id: llmcompiler
    resource: raw/multi-agent/llmcompiler.tex
  - id: playbook
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
---

# Guardrails written as prose get ignored or argued around

The natural way to constrain an agent is to tell it. The rule goes in the system prompt or
the skill body, usually in capitals, usually with ALWAYS or NEVER.

This fails in two independent ways.

## It decays

Authors chasing deterministic behaviour bloat instructions with imperatives, accumulating
what Day 3 calls **context debt**. Models learn to ignore capitalised commands *exactly as a
human developer ignores a wall of unreadable warning text*.[^day-3] The rule is still
present, still paid for on every turn, and no longer doing anything.

Worse, it is paid for on every turn whether or not it is relevant — a standing tax on
attention that also worsens
[context degradation](/context/problems/context-spent-as-free.md).

## It is negotiable

LLMs are probabilistic, not deterministic. Hard-coding constraints into a system prompt is
brittle: contexts overflow, and agents can be *convinced* to bypass rules via prompt
injection.[^day-5] A rule stated in prose sits in the same channel as the attack, and is
therefore arguable. External, tamper-proof governance is required precisely because the
model cannot be trusted to police itself.

## It only partly works, even unattacked

Outside Google's papers, the same holds for behaviour as for rules. Prompts written
specifically against ReAct's early stopping and looping reduced both without removing either:
about 5% of HotpotQA's sequential questions still looped, and a second sequential agent,
TPTU's, still looped on about 15% with the same kind of prompt. A planner that fixes the calls
before anything executes removed both structurally.[^llmcompiler] The numbers are in
[Harness failures are misdiagnosed as model failures](/context/problems/harness-not-model.md).

## Advisory and deterministic, named as two layers

**Added 2026-12-03.** Anthropic's SDLC playbook draws the same
line from the practitioner's side. A skill — a policy written as instructions the agent loads
— is "a control, though an advisory one": it makes the agent likely to apply the policy, "and
nothing forces a session to comply with it". A policy that must always hold needs "something
deterministic behind the skill", a script that runs on the action and blocks it. "The skill
makes violations rare and the hook makes them close to impossible."[^playbook]

The playbook does not discard the prose layer; it keeps it for what it is good at, making
violations rare while the work is written, and puts the guarantee elsewhere. It also notes a
cost of the deterministic layer: a check that runs on every action must be fast and narrow,
and one that stops to ask a person puts that person on the critical path of every session
running in parallel. It reports no measurements of either layer.[^playbook]

## Why it persists

Writing a sentence is instant; building an enforcement point is work. Prose guardrails also
*appear* to work — they hold in testing, where nobody is trying to get around them, and fail
only under adversarial or long-context conditions that are hard to reproduce deliberately.

## What drome does about it

**Write software, not rules.** Replace negative instructions with deterministic constraints
that make invalid actions impossible rather than forbidden. The structural layer decides
what a task may do — which tools, which paths, whether it may act on the world at all — and
that decision is not in the same channel the model reasons in, so it cannot be argued with.

A semantic layer sits beneath the structural one for genuinely ambiguous cases, following
Day 5's hybrid Policy Server: fast binary checks first, model judgment only for what rules
cannot capture.[^day-5] That layer is itself model judgment, reading the same content an
attacker writes, so it is as negotiable as any prose rule. What bounds the harm is that it
can only restrict: it may deny what the structural layer allows, never allow what it denies.

See [Derivation tasks may be duplicated; effect tasks may
not](/context/derivation-and-effect-tasks.md).

[^day-3]: Day 3, *Agent Skills* — §7, "Context Debt and Shifting Intelligence Left".
[^day-5]: Day 5, *Spec-Driven Production Grade Development in the Age of Vibe Coding* —
    "Zero-Trust Development: Building the Safety Net" — "Implementing Guardrails" and the
    hybrid "Policy Server".
[^playbook]: Claxton, *The AI-Native SDLC Playbook* (Anthropic, 2026) — "Stage 3 — Build":
    "Skills as institutional knowledge", governance considerations; "Hooks as build-time
    guardrails".
[^llmcompiler]: Kim et al., *An LLM Compiler for Parallel Function Calling* (arXiv
    2312.04511) — appendix "Accuracy Analysis: ReAct vs. LLMCompiler", "Additional Experiments
    on the HotpotQA Bridge Benchmark" and "Quantitative Comparison between LLMCompiler and
    TPTU".
