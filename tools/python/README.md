# tools/python — the ingestion and bibliography pipeline

Scripts that produce `raw/`: they fetch sources, flatten or convert them, and generate
[`raw/REFERENCES.md`](../../raw/REFERENCES.md).

**`REFERENCES.md` deliberately does not name these scripts.** It is the one file intended
for publication on its own, where a reference to a local tool is noise at best and a broken
promise at worst. The pipeline is documented here instead.

## Also here: `specs/`

[`specs/`](specs/README.md) holds a different kind of tool: the checks and generators that keep
the repo's [`specs/`](../../specs/) consistent. They are unrelated to this pipeline and share
nothing with it but the language.

## Also here: `claude_shim/`

[`claude_shim/`](claude_shim/README.md) is a prototype, unrelated to the pipeline. It is an
OpenAI-compatible chat endpoint that answers by running Claude Code's `claude -p`, so a drome
Model can use the Claude subscription. Tool calls are relayed to drome, never run.

## Also here: `notify.py`

A standalone notifier, unrelated to the pipeline: it tells the owner something happened, by
email, by Windows toast, or both.

```bash
python tools/python/notify.py "drome: checks passed" "all 42 spec checks green"
some-command | python tools/python/notify.py "drome: log" - --email
```

With neither `--email` nor `--toast` it uses both. It exits 1 if any requested channel failed,
and prints each channel's outcome to stderr. Email goes through Gmail's SMTP server and is
configured only from the environment, so no address or secret is in the repo:
`DROME_NOTIFY_FROM` (sender), `DROME_NOTIFY_TO` (recipients, comma-separated) and
`DROME_GMAIL_APP_PASSWORD` (a Gmail App Password, never the account password). The toast needs
nothing installed, but only reaches someone at the machine it runs on.

## Working directory

The scripts keep their state — cached API responses and intermediate JSON — outside the
repo, so a rerun repeats no network call and the repo carries no derived data. The location
comes from `DROME_WORK`, defaulting to this directory if unset:

```bash
export DROME_WORK=/c/Share/drome-sources/multi-llm/work
```

That directory holds `cache/` plus the JSON artifacts below. It is not backed up: everything
in it can be rebuilt, given time and the APIs' patience.

## The pipeline

Run in order; each step reads the previous step's output.

| Script | Does | Writes |
|---|---|---|
| `search.py` | Literature search across Semantic Scholar, OpenAlex, arXiv, citation snowballing from four seed papers, and a curated list | `candidates.json` |
| `search_concurrency.py` | The second search — running many agents at once, in four topics with their own queries and seeds | `candidates-concurrency.json` |
| `concurrency_prep.py` | Applies per-topic thresholds to that search and fetches metadata for what survives | `concurrency-meta.json`, `concurrency-selected.json` |
| `tiers.py` | Sorts candidates into tiers A–D and rough themes | `candidates-tiered.json` |
| `fetch_meta.py` | Authors, venue, date, abstract and citations for tiers A and B | `meta.json` |
| `select_shortlist.py` | Picks what to hold in full text, and assigns topic folders | `shortlist.json` |
| `cs329a_prep.py` | Same, for the CS329A reading list archived outside this repo | `cs329a-meta.json`, `cs329a-shortlist.json` |
| `existing_prep.py` | Inventories the comparative-analysis material already in `raw/` | `existing-meta.json` |
| `ingest.py` | Downloads arXiv e-prints and flattens them into `raw/<folder>/` | `ingest-report.json` |
| `convert_pdfs.py` | Converts the PDF-only sources, both renditions | files in `raw/` |
| `fetch_repo_docs.py` | Copies selected Markdown and MDX docs, verbatim, from the Pi, DeepSeek Harness, LangChain and LangGraph repositories at pinned tags or commits; `fetch_repo_docs.py langchain` runs one set | files in `raw/pi/`, `raw/deepseek-harness/`, `raw/langchain/`, `raw/langgraph/` |
| `add_pdf_entries.py` | Records the non-arXiv PDFs and their stored paths | `manual-stored.json` |
| `generate_references.py` | Builds `raw/REFERENCES.md` from all of the above | `raw/REFERENCES.md` |

`ingest.py` takes an optional shortlist and report name, so it can run either list:

```bash
python ingest.py cs329a-shortlist.json cs329a-ingest-report.json
```

`flatten_tex.py` is separate and standalone — it inlines an arXiv e-print into one `.tex`,
following `\input`, `\include`, `\subfile` and the `import` package's `\import`/`\subimport`
(with simple path macros such as `\sectiondir` expanded).
See `raw/README.md` for what it does and does not resolve.

```bash
python tools/python/flatten_tex.py <unpacked-eprint-dir> <main.tex> <out.tex>
```

## Behaviour worth knowing

- **Every HTTP response is cached** under `$DROME_WORK/cache/`, keyed by URL. Delete a
  cache entry to refetch it; delete `cache/` to refetch everything.
- **Rate limits are expected.** Semantic Scholar's public search endpoint returns 429 under
  load. A failed call is logged and skipped rather than fatal, and after two consecutive
  failures that *endpoint* is marked down and skipped for the rest of the run — its
  citations and batch endpoints keep working. Every skipped call is listed in the run's
  summary, so an incomplete run says so.
- **Semantic Scholar API key, optional.** Without one, requests join a pool shared by every
  unauthenticated user, and the search endpoint returns 429 under load — that is why 8 of the
  10 keyword queries have never run. `search.py` sends a key as `x-api-key` when it finds one,
  looking at `$S2_API_KEY`, then `$S2_API_KEY_FILE`, then
  `C:\Share\drome-sources\s2-api-key.txt`. All three are outside the repo, deliberately: the
  key must never be committed. An individual key allows 1 request/second, and the script
  already waits 3s between Semantic Scholar calls. Request one at
  <https://www.semanticscholar.org/product/api#api-key>; it arrives by email after review.
- Other scripts use unauthenticated access only; they hit the batch and citations endpoints,
  which have not been throttled in practice.
- **arXiv is fetched politely**: 5s between e-print downloads, with an identifying
  user agent. Originals land in `C:\Share\drome-sources\`, never in the repo.
- **Nothing is deleted.** Ingestion only adds; removing a paper from `raw/` is a manual act.
