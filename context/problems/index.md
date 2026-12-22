---
title: Problems drome intends to resolve
description: Ten failure modes in the agentic SDLC, distilled from Google's May 2026 whitepaper series, that drome's architecture is a response to.
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
---

# Problems drome intends to resolve

Each concept here names a failure mode that exists today, gives the evidence, says why it
persists, and points at what drome does about it. They are **claims, not summaries** — each
should be arguable, and P0 in particular should be falsifiable.

Distilled from the five Google agentic SDLC whitepapers (May 2026), staged verbatim in
`raw/google-sdlc/`. Each page carries its own review state.

## The premise

- [Harness failures are misdiagnosed as model failures](/context/problems/harness-not-model.md)
  — the bet that leverage lives in the scaffolding, not the next model release. Everything
  else assumes it.

## Throughput and autonomy

- [Verification is the bottleneck, and it is still manual](/context/problems/verification-bottleneck.md)
- [Autonomy dies at the first ambiguity](/context/problems/ambiguity-ends-autonomy.md)
- [Retry does not fit non-deterministic work](/context/problems/identical-retry.md)
- [Failure lands on the wrong node, and capable models hide it](/context/problems/misattributed-failure.md)

## Resources

- [Context is spent as though it were free, and degrades silently](/context/problems/context-spent-as-free.md)
- [Cost is unbounded and invisible until the invoice](/context/problems/invisible-cost.md)

## Trust

- [Generated code runs with its author's authority](/context/problems/ambient-authority.md)
- [Guardrails written as prose get ignored or argued around](/context/problems/prose-guardrails.md)

## Improvement

- [There is no path from production experience back into the harness or the models](/context/problems/no-feedback-to-models.md)
  — the one the papers explicitly place out of scope, and the one drome gets nearly for free.

## Deliberately excluded

- **The NxM integration problem.** MCP already solves it; drome consumes MCP rather than
  competing with it.
- **The GOTO problem** and **the monolithic agent ceiling.** Both absorbed into
  [Execution model](/context/execution-model.md) and
  [Blocked tasks and attribution](/context/blocked-and-attribution.md) as design, not as open problems.
