---
type: Problem
title: Autonomy dies at the first ambiguity
description: With no way to defer, a system turns every unclear input into a human interrupt — and the resulting approval fatigue destroys the review quality the interrupts existed to provide.
tags: [autonomy, blocked, approval-fatigue, hitl]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: day-2
    resource: raw/google-sdlc/Day_2_v3.md
  - id: day-4
    resource: raw/google-sdlc/Day_4_v3.md
  - id: day-5
    resource: raw/google-sdlc/Day_5_v3.md
---

# Autonomy dies at the first ambiguity

An agent works in an unbounded domain: ambiguous data, misleading requirements, conflicting
preferences. You cannot specify every detail of a complex workflow up front, so
clarification is not an edge case — it is the normal course of work.[^day-2]

A system with only two states, *running* and *failed*, must resolve every ambiguity by
asking a human. Autonomy then lasts exactly as long as the first unclear input.

## The trap closes twice

Asking constantly does not merely slow things down; it **destroys the value of asking**.
Faced with a stream of micro-approvals, developers approve reflexively. Quantum Workplace
research reported by CNBC found frequent AI users **45% more likely to experience high
burnout** than non-users.[^day-5] The gate is still there, and it is no longer a gate.

Combined with the "it works, ship it" fallacy — approving code you do not fully
understand — the interrupt becomes theatre: the human is accountable for a decision they
did not really make. Simple approval gates, Day 4 warns, lead developers to authorise code
they do not comprehend.[^day-4]

## Why it persists

Suspension is expensive to build. It demands that a task's context, partial work and
position in the graph survive being put down and picked up later. It is far cheaper to
wait on a human than to checkpoint properly, so most systems wait.

## What drome does about it

A third state: **blocked**. A task that cannot proceed suspends and releases its slot;
resolution is attempted by the system first, and a human is asked only when the system
cannot resolve it. Which classes of decision *always* reach a human is a deterministic
policy, not a model's judgment.

See [Blocked tasks, escalation and failure attribution](/context/blocked-and-attribution.md).

The measurable claim: interrupts per unit of completed work falls, and the interrupts that
remain are ones a person would agree were worth making.

[^day-2]: Day 2, *Agent Tools & Interoperability* — "Bounded vs. Unbounded Domains".
[^day-4]: Day 4, *Vibe Coding Agent Security and Evaluation* — high-stakes actions and
    approval gates — the "It Works, Ship It" fallacy and confirmation fatigue.
[^day-5]: Day 5, *Spec-Driven Production Grade Development in the Age of Vibe Coding* —
    "Team Culture & Process Evolution" — "Sustainability", approval fatigue and the Quantum
    Workplace research reported by CNBC.
