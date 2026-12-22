---
type: Reference
title: Tooling — adopted and deliberately deferred
description: Which external tools drome uses, which it has consciously declined for now, and what would trigger a revisit.
tags: [tooling, deferred-decision]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: anydoc-repo
    resource: https://github.com/firecrawl/anydoc
    author: org:firecrawl
    last_modified: 2026-08-28T00:00:00Z
  - id: graphify-repo
    resource: https://github.com/Graphify-Labs/graphify
    author: org:Graphify-Labs
  - id: pdf-inspector-526
    resource: https://github.com/firecrawl/pdf-inspector/issues/526
    author: user:juanpons
    last_modified: 2026-09-10T19:03:08Z
---

# Tooling — adopted and deliberately deferred

A tool is recorded here when the decision cost something to make, so it does not have
to be made twice. Deferrals carry a **revisit trigger**, not a vague "later".

## Adopted

### anydoc — document conversion, one-shot

[firecrawl/anydoc](https://github.com/firecrawl/anydoc), MIT, Rust. Converts PDFs and
office documents to Markdown.[^anydoc-repo] Used via `npx --yes @firecrawl/anydoc`,
never installed globally, output landing in `raw/`.

Text PDFs convert entirely on-device. Hosted OCR exists for scanned pages behind an
explicit `--ocr hosted` flag; **we do not use it**, and turning it on would send the
document to a third party. That is a decision to take deliberately, not by default.

Adopted despite being young (v0.2.4, repo created 2026-08-03) because it is *stateless*:
it reads a file and writes Markdown into a scratch tree. The blast radius of it being
wrong is bad output we discard. See `raw/README.md` for its known defects.

**Known defect, reported upstream:** code listings lose every newline and all
indentation — for Python that is total loss, since indentation is the syntax. Filed
2026-09-10 as [firecrawl/pdf-inspector#526](https://github.com/firecrawl/pdf-inspector/issues/526)
(PDF handling lives in `pdf-inspector`, not `anydoc`). Until it is fixed, every PDF-only
source in `raw/` is stored twice — anydoc Markdown for prose, `pypdf` text for code. arXiv
papers are not affected: since 2026-09-11 they are stored as flattened LaTeX.

## Deferred

### Graphify — code knowledge graph

**Deferred 2026-09-10.** Rationale and the curated/derived rule it turns on are in
[Curated and derived knowledge stay separate](/context/knowledge-graph-separation.md).

**Revisit when:** the first real implementation lands.

### pandoc — LaTeX to Markdown

**Deferred 2026-09-11.** arXiv papers in `raw/` are stored as flattened LaTeX and read as
LaTeX. pandoc would convert them to Markdown, but it was not available and adding it was
declined: the source already carries the authors' structure, and a conversion adds a step
that can lose it. See `raw/README.md`.

**Revisit when:** reading LaTeX becomes a real obstacle to distillation or review.

### anydoc Agent Skill

**Deferred 2026-09-10.** anydoc also ships as an agent skill (`npx skills add
firecrawl/anydoc`), which would install persistent configuration into this project.

Declined for now on scope, not merit: one-shot `npx` conversion already does the job,
and *how this project configures its agents* is a standing decision about the harness,
not a side effect of ingesting five PDFs.

**Revisit when:** we design the agent harness — at which point the question is not
"is anydoc useful" but "which skills does drome's own workflow depend on, and why".

[^anydoc-repo]: firecrawl/anydoc — MIT, Rust, npm package `@firecrawl/anydoc` v0.2.4.
