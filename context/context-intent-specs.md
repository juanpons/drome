---
type: Method
title: Context, intent, specs — findings, choices, testable statements
description: drome's knowledge is kept in three layers — what external sources establish, what drome chooses to do about it, and testable statements of how — and the test that decides which layer a statement belongs to is whether it is a finding or a choice.
tags: [method, sdd, workflow, traceability]
status: stable
generated: { by: claude-opus-5, at: 2026-09-14T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: playbook
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
  - id: llm-wiki
    resource: raw/llm-wiki/llm-wiki.md
    author: user:karpathy
---

# Context, intent, specs — findings, choices, testable statements

drome is built spec-first, and its knowledge is kept in three layers. Each layer rests on the
one before it, and each changes at a different rate.

**Origin:** proposed by the project owner on 2026-09-14, during distillation of the
execution-parallelism literature. The method is the owner's; the writing is the agent's.
Verified by the owner on 2026-09-22.

## The three layers

| | `context/` | `intent/` | `specs/` |
|---|---|---|---|
| Holds | Why a mechanism exists, what other work found, best practice, the problems sources describe, and what the sources leave open | The solution drome will test, at a high level: what it will do and why, plus the open questions still to resolve | Architecture and implementation design, as a large set of testable statements |
| Voice | *Sources show…*, *the literature recommends…*, *no source answers…* | *drome will…* | Functional specs: *When…, …* in the present tense, each with a pass/fail check. Behaviour specs: Gherkin, *Given… When… Then…* |
| Traces to | `raw/` | `context/` | `intent/`, and the `context/` concepts it rests on |
| Changes | Rarely — only when a claim is challenged, including by drome's own results | Every iteration | With `intent/` |
| Exists | Yes | Yes | Yes |

`intent/` is a declaration of a solution to be tested, not a description of the problem. Once
a version has been specified, built and tested, the results may change it, and the cycle runs
again. `context/` stays put through those iterations; if a result contradicts one of its
claims, that claim is revisited against its sources.

## The test: finding or choice

Mentioning drome does not put a statement in `intent/`. The question is whether it is **a
finding or a choice**.

- *Mixture-of-Agents scored higher with six different models than with six samples from one*
  is a finding. It belongs in `context/`.
- *Take the cheapest signal first* is a recommendation drawn from a source. It belongs in
  `context/`.
- *drome's fuse runs deterministic filters before any judge* is a choice. It belongs in
  `intent/`, citing the `context/` concept it rests on.

An open question stays in `context/` when the sources do not answer it, and moves to
`intent/` once it becomes a question about what drome should do.

## Origin of the context layer

**Added 2026-12-03.** The first of the three layers is built
on Andrej Karpathy's "LLM Wiki" pattern: sources kept unchanged, and between them and the
reader a wiki of interlinked Markdown pages that an LLM writes and keeps current. The pattern
and its own three layers are described in
[Curated and derived knowledge stay separate](/context/knowledge-graph-separation.md).[^llm-wiki]

drome keeps the pattern's shape and departs from it in three ways.

| | The gist | drome |
|---|---|---|
| Who may change a page | "The LLM owns this layer entirely": "You read it; the LLM writes it." | The agent proposes and writes; every change needs the owner's approval, and a page is `stable` only once a person has verified it |
| What a page is | Summaries, entity pages, concept pages, as the domain suggests | One typed concept per file, each claim cited to a file in `raw/` |
| What sits above it | Nothing: the wiki is the product | `intent/` and `specs/`, which trace back to it |

The first difference is the important one. The gist's own preference points the same way
("Personally I prefer to ingest sources one at a time and stay involved"), but it leaves supervision to
taste. Here it is the rule, because `context/` is what specs are traced to.

## Beside the playbook's chain

**Added 2026-12-03**, from [Anthropic's AI-native SDLC
playbook](/context/anthropic-sdlc.md).

The playbook describes a chain of the same kind: each stage ends by committing an artifact,
and the next stage begins by reading it — `intent.md`, then `spec.md`, then `plan.md`, then
the diff and its tests. Like drome's layers, the chain is kept in version control beside the
code, and its history is the record of who asked for what and who approved it.

Three differences are worth knowing before borrowing from it.

| | The playbook | drome |
|---|---|---|
| Where it starts | At intent: a person's idea, a ticket or an incident | At `context/`: what sources establish, before any choice is made |
| What an intent covers | One change | The whole solution under test, revised each iteration |
| Between spec and code | `plan.md`: the files that change, the order of work, the tests that prove it | Tests written from the specs, then code |

The playbook has no layer that holds findings, so it has no test like the one above: its
`intent.md` mixes what is observed ("Handlers spend roughly a third of call time on
status-only queries") with what is wanted. And its `spec.md` is reviewed prose with flagged concerns; it
does not ask that each statement be testable.

What it adds is what happens at each hand-off: a named person accepts each artifact, the
acceptance is recorded as a merge, and the acceptance is what starts the next stage.

## How distillation runs

Distillation takes one topic at a time and asks whether the papers in `raw/` refine or
challenge what `context/` says. Changes to `context/` are made only with the owner's
approval. Choices noticed along the way are not written into `context/`; they are recorded in
[`intent/CANDIDATES.md`](/intent/CANDIDATES.md) until `intent/` is written.

**Added 2026-12-03.** The LLM Wiki pattern names three
operations on such a wiki, and drome's distillation is only the first of them.[^llm-wiki]

| Operation | In the gist | In drome |
|---|---|---|
| Ingest | A new source is read, summarised and integrated; one source "might touch 10-15 wiki pages"; the index is updated and a log entry appended | Distillation, as above. The index is [`index.md`](/context/index.md); there is no log file, and git history serves as one |
| Query | Questions are answered from the wiki, and "good answers can be filed back into the wiki as new pages" | Not part of the method: an answer given in a session is not filed back into `context/` |
| Lint | A periodic health check for "contradictions between pages, stale claims that newer sources have superseded, orphan pages with no inbound links", missing pages and missing cross-references | Not part of the method: a claim is revisited when a result or a new source challenges it, not on a schedule |

The two rows drome lacks are differences, not decisions recorded anywhere: nothing in
`intent/` says drome will or will not do them.

## Known debt

The concepts written before this method mix the two layers. Some statements are phrased as
drome choices — for example, "losing branches are kept" in
[Speculation and fuse](/context/speculation-and-fuse.md). They stay where they are until
`intent/` is written, then move there, leaving the finding or recommendation behind them in
`context/`. The ones identified so far are listed in `intent/CANDIDATES.md`.

`intent/` now exists, but the move has not been made. On 2026-09-22 the owner deferred it to a
later pass; until then these statements stay in `context/` as they are.

[^llm-wiki]: Karpathy, *LLM Wiki* (GitHub gist, revision `ac46de1ad27f`, 2026-04-04) —
    "Architecture"; "Operations"; "Indexing and logging".
