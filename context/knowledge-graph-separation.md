---
type: Convention
title: Curated and derived knowledge stay separate
description: context/ is hand-authored knowledge distilled from sources; code-graph output is machine-derived structure. They are different graphs and are governed differently.
tags: [knowledge-graph, tooling, trust, deferred-decision]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: graphify-repo
    resource: https://github.com/Graphify-Labs/graphify
    author: org:Graphify-Labs
    last_modified: 2026-09-10T00:00:00Z
  - id: graphify-pypi
    resource: https://pypi.org/project/graphifyy/
    author: user:captainturbo
    last_modified: 2026-09-09T00:00:00Z
  - id: okf-spec
    resource: https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md
    author: org:GoogleCloudPlatform
  - id: llm-wiki
    resource: raw/llm-wiki/llm-wiki.md
    author: user:karpathy
---

# Curated and derived knowledge stay separate

drome will end up with two knowledge graphs. They answer different questions and
must not be governed by the same rules.

| | `context/` (this bundle) | Code graph (e.g. Graphify) |
|---|---|---|
| Authored by | Humans and agents, deliberately | A parser, mechanically |
| Answers | *Why*, *what is allowed*, *what things mean* | *What calls what*, *what imports what* |
| Rate of change | Slow; changes are decisions | Every commit |
| Reviewable by hand | Yes — that is the point | No, and pretending otherwise is harmful |
| In git | Committed | Ignored when regenerable from the repo (see below) |
| Carries `verified` | Yes | **Never** |

## The rule

A derived artifact must never carry a human `verified` stamp. Review state in this
bundle means a person read a claim and stood behind it. A regenerable file changes
without anyone reading it, so a `verified` field on one is a lie with a timestamp.
Derived graphs are trusted because they are reproducible, not because they are reviewed.

This bundle is an Open Knowledge Format v0.2 bundle, one concept per file with YAML
frontmatter;[^okf-spec] see [the bundle root](/context/index.md) for the trust and lifecycle
fields this rule constrains.

## Refinement: derived from *what*?

Applying this rule to the Google SDLC papers exposed a gap. "Derived, therefore
ignored" conflates two different things:

- **Regenerable from the repo** — a code graph rebuilds from committed source. Ignore it;
  committing it stores a stale duplicate of something already present.
- **Derived from outside the repo** — `raw/google-sdlc/` was converted from PDFs at
  `C:\Share\GoogleSDLC`, which are not in the repo and may not follow it. Ignoring it
  would leave a clone unable to check any distillation against its source.

So the test is **not** "was a machine involved" but **"can the repo reproduce it".**
Externally-sourced material is committed as an archival copy. It still never carries
`verified`, and it still stays out of `context/`, because the reason it is excluded is
that it is unreviewed bulk — not that it is derived.

Concretely: `raw/` is committed and never loaded into a session by default; `context/`
is committed and *is* the thing agents load. Keeping the bundle small is what keeps it
usable. See [Tooling](/context/tooling.md) for the tools involved.

## The pattern behind the bundle: an LLM-kept wiki

**Added 2026-12-03.** The split between `raw/` and `context/`
follows a pattern Andrej Karpathy published as "LLM Wiki" in April 2026.[^llm-wiki] Its
argument is against answering from raw documents at query time, where the model "is
rediscovering knowledge from scratch on every question": "Nothing is built up." Instead an
LLM "incrementally builds and maintains a persistent wiki", a set of interlinked Markdown
files "that sits between you and the raw sources": knowledge is "compiled once and then *kept
current*, not re-derived on every query".

The gist names three layers:

| Layer | In the gist | Here |
|---|---|---|
| Raw sources | "These are immutable — the LLM reads from them but never modifies them. This is your source of truth." | `raw/` |
| The wiki | Markdown pages the LLM writes: summaries, concept pages, comparisons, a synthesis, kept consistent as sources arrive | `context/` |
| The schema | A document that tells the LLM "how the wiki is structured, what the conventions are, and what workflows to follow" | [The bundle root](/context/index.md) and [the method](/context/context-intent-specs.md) |

It gives the reason such a wiki can last where hand-kept ones do not: "The tedious part of
maintaining a knowledge base is not the reading or the thinking — it's the bookkeeping", and
"Humans abandon wikis because the maintenance burden grows faster than the value".

The gist is an idea file. It describes a pattern for a personal knowledge base, says it is
"intentionally abstract", and reports no measurement of whether such a wiki stays correct.
Where this bundle departs from it, most of all in who may change a page, is recorded in
[Context, intent, specs](/context/context-intent-specs.md).

The rule above is unchanged by it: the gist's wiki is written by a model, yet it is the layer
people read and stand behind, so it is curated knowledge in this page's sense, not a derived
graph.

## Deferred decision: adopting Graphify

Graphify turns a repository into a queryable graph an agent traverses instead of
grepping. It parses ~33 languages locally with tree-sitter and emits `graph.json`,
`graph.html` and `GRAPH_REPORT.md`.[^graphify-repo] It is Apache-2.0 and actively
maintained; the PyPI package is `graphifyy` — doubled *y*, and the adjacent name
`graphify` was unregistered as of 2026-09-10, which is the shape a typosquat takes
later.[^graphify-pypi] It is pre-1.0 (v0.9.57).

**Decision: not now.** Its value is proportional to how much code an agent cannot hold
in context. As of 2026-09-10 drome has no implementation, so indexing it yields no
signal while still adding a dependency and a derived-artifact question.

**Revisit when** the first real implementation lands. That is also the first honest
test of whether it earns its keep.

**Settle before running it over this bundle:** code parsing is local, but semantic
extraction over docs and media may call a configured LLM API. In drome the docs *are*
the specs, so where that content goes is a question to answer deliberately, not discover.

[^okf-spec]: GoogleCloudPlatform/knowledge-catalog, *Open Knowledge Format* specification
    (`okf/SPEC.md`), v0.2 — bundle layout and concept frontmatter.
[^llm-wiki]: Karpathy, *LLM Wiki* (GitHub gist, revision `ac46de1ad27f`, 2026-04-04) — "The
    core idea"; "Architecture"; "Why this works"; "Note".
[^graphify-repo]: Graphify-Labs/graphify on GitHub — Apache-2.0, Python, tree-sitter based.
[^graphify-pypi]: graphifyy on PyPI, v0.9.57, released 2026-09-09.
