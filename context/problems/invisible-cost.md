---
type: Problem
title: Cost is unbounded and invisible until the invoice
description: Retry loops, oversized models on trivial work and silent reasoning spirals mean nobody can say what a task cost, or what it should have cost.
tags: [cost, tokens, routing, circuit-breaker, observability]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: day-1
    resource: raw/google-sdlc/Day_1_v3.md
  - id: day-4
    resource: raw/google-sdlc/Day_4_v3.md
  - id: tracelab
    resource: raw/serving-concurrency/tracelab-characterizing-coding-agent-workloads-llm.tex
---

# Cost is unbounded and invisible until the invoice

In an agentic system a "success" status can mask an internal cascade into a hallucination
loop. Day 4 names the security version of this **Denial of Wallet**: adversaries
deliberately trigger infinite, expensive API loops to bankrupt the billing account.[^day-4]

Three separate leaks, usually conflated:

- **Doom loops.** An agent retrying its own unverified mistakes with no bound. Vibe coding's
  characteristic cost profile is low CapEx and **high OpEx**: unstructured context dumped
  into the window, repeatedly, at low first-pass success.[^day-1]
- **Wrong-sized models.** Paying frontier prices to fix a typo or generate a basic unit
  test. Routing deterministic, low-complexity work to smaller models is usually not
  done.[^day-1]
- **Context tax.** Every token in the window is billed on every turn, relevant or not.

Measured in real use, re-reading context is the largest line on the bill; no source read so
far ranks it against the other two leaks. In TraceLab's trace of
coding-agent sessions, re-reading cached context was 59.5% of spend and output only 11.2%,
and cost per session was heavily skewed: $9.70 on average, $0.61 at the median, $178 at the
99th percentile.[^tracelab] An average hides the sessions that matter.

## Why it persists

There is no unit of account. Cost is measured per API call or per month, never per *task*,
so there is nothing to compare against an expectation. A loop that spends 40× its budget
looks exactly like a task that is still working — until it stops, or the month ends.

This also makes the cheapest optimisation invisible: nobody proposes routing a task to a
smaller model when nobody knows what the task costs today.

## What drome does about it

- **The task is the unit of account.** Budgets and measurement attach to tasks, so overruns
  are detectable while they are happening.
- **The blocked state is the circuit breaker.** A task failing repeatedly is blocked
  instead of looping, which converts an unbounded spend into a bounded one awaiting resolution.
- **Model choice is a scheduling decision**, so routing down is a decision the system can
  make per task rather than a policy someone configures once.
- **Speculation must earn its cost.** Fan-out multiplies spend; it is justified per task
  class, not by default. See
  [Speculation and fuse](/context/speculation-and-fuse.md).

The measurable claim: cost per completed unit of work becomes a number someone can quote,
and then reduce.

[^day-1]: Day 1, *The New SDLC With Vibe Coding* — "The Economics of AI Development" — "The
    Hidden Debt of Vibe Coding (Low CapEx, High OpEx)" and "Intelligent Model Routing".
[^day-4]: Day 4, *Vibe Coding Agent Security and Evaluation* — Security — "Observability:
    Auditing the Agent's Mind (Pillar 6 & 7)", Denial of Wallet.
[^tracelab]: Zhu et al., *TraceLab: Characterizing Coding Agent Workloads for LLM Serving*
    (arXiv 2606.30560) — "Cost Distribution".
