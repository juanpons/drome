# SPDX-License-Identifier: Apache-2.0
"""Generate raw/REFERENCES.md — four parts, from the candidate data and the ingest reports.

Part 1  Combining multiple LLMs: the tier A+B candidates of the fusion search (search.py).
Part 2  Inference-time compute, verification and self-improving agents: the CS329A reading list.
Part 3  Comparative-analysis sources already held in raw/ (existing_prep.py).
Part 4  Running many agents at once: the concurrency search (search_concurrency.py).

Stored paths come from the ingest reports, so the file always reflects what is actually here.
"""
import json
import re
import os
from pathlib import Path

_WORK = os.environ.get("DROME_WORK")
HERE = Path(_WORK) if _WORK else Path(__file__).parent  # working dir: cache + JSON state
OUT = Path(r"C:\Projects\drome\raw\REFERENCES.md")
SNAPSHOT = "2026-09-12"

rows = {c["key"]: c for c in json.loads((HERE / "candidates-tiered.json").read_text(encoding="utf-8"))}
meta = json.loads((HERE / "meta.json").read_text(encoding="utf-8"))
cs_meta = json.loads((HERE / "cs329a-meta.json").read_text(encoding="utf-8"))
existing = json.loads((HERE / "existing-meta.json").read_text(encoding="utf-8"))
conc_path = HERE / "concurrency-meta.json"
concurrency = json.loads(conc_path.read_text(encoding="utf-8")) if conc_path.exists() else {}

# Papers already in the repo before this round.
STORED = {
    "2306.02561": "llm-blender/llm-blender.tex",
    "2406.04692": "ensembling/mixture-of-agents.tex",
    "2305.05176": "cascades/frugalgpt.tex",
    "2312.04511": "multi-agent/llmcompiler.tex",
    "2503.13657": "multi-agent/mast-why-multi-agent-systems-fail.tex",
    "2505.00212": "multi-agent/which-agent-causes-failures.tex",
    "2606.21228": "fugu/papers/fugu-tech-report.tex",
    "2512.04695": "fugu/papers/trinity.tex",
    "2512.04388": "fugu/papers/conductor.tex",
    "2503.04412": "fugu/papers/ab-mcts-wider-or-deeper.tex",
}
for report in ("ingest-report.json", "cs329a-ingest-report.json", "concurrency-ingest-report.json"):
    path = HERE / report
    if path.exists():
        for r in json.loads(path.read_text(encoding="utf-8")):
            if r.get("status") == "ok":
                STORED[r["arxiv"]] = r["dest"].replace("\\", "/").removeprefix("raw/")
# Converted PDFs: keyed by arXiv id where there is one, else by the metadata key.
manual = HERE / "manual-stored.json"
if manual.exists():
    for key, dest in json.loads(manual.read_text(encoding="utf-8")).items():
        STORED[key] = dest.replace("\\", "/").removeprefix("raw/")

PART1 = [
    ("Surveys and benchmarks", re.compile(r"\b(survey|taxonomy|systematic review)\b|\bbenchmark\b.{0,40}\b(rout|ensembl|cascad)", re.I)),
    ("Cascades, deferral and escalation", re.compile(r"cascad|deferr?al|\bdefer\b|escalat|abstention|invoke a (stronger|larger)", re.I)),
    ("Routing and model selection", re.compile(
        r"\brout(e|er|ers|ing)\b|model selection|select(ing)? (the )?(best|right|appropriate) (model|llm)"
        # Cost-driven model choice is the same question under another name: "Fly-Swat or
        # Cannon? Cost-Effective Language Model Choice", MetaLLM, EcoAssistant.
        r"|model choice|choos(e|ing) (a|the|which) (model|llm)|which (model|llm) to (use|call)"
        r"|cost[- ]effective (language model|llm|model) (choice|selection)|api call (cost|selection)", re.I)),
    ("Ensembling and output fusion", re.compile(
        r"ensembl|fusion|\bfuse|blend|mixture[- ]of[- ]agents|aggregat|voting|majority|merg"
        r"|committee", re.I)),  # "verifier-backed committee search" is an ensemble by another name
    ("Multi-agent collaboration", re.compile(r"multi[- ]agent|debate|collaborat|cooperat|society of|coordinat", re.I)),
    # What is left is mostly about the cost of calling LLMs at all, plus a few one-offs.
    ("Cost control and adjacent work", re.compile(r"")),
]
# Part 2 sections follow the folders the papers are stored in.
CS_FOLDER = {a: f for a, f in
             ((s["arxiv"], s["folder"]) for s in json.loads((HERE / "cs329a-shortlist.json").read_text(encoding="utf-8")))}
CS_FOLDER["2503.04412"] = "test-time-compute"
CS_FOLDER["d:alphacode2"] = "code-generation"      # DeepMind reports, converted PDFs
CS_FOLDER["d:alphaevolve"] = "self-improvement"
CS_SECTIONS = {
    "test-time-compute": "Test-time compute scaling",
    "verification": "Verification and reward models",
    "planning": "Planning and multi-step reasoning",
    "rl": "Reinforcement learning and feedback",
    "self-improvement": "Self-improvement and open-ended discovery",
    "evaluation": "Agentic evaluation and benchmarks",
    "code-generation": "Code generation",
    "context-and-serving": "Context, memory and serving",
}


def authors(names):
    if not names:
        return "Authors unknown"
    return ", ".join(names) if len(names) <= 8 else ", ".join(names[:6]) + " et al."


def venue(m):
    v = m.get("venue")
    return "arXiv preprint" if not v or v.lower() in ("arxiv.org", "arxiv") else v


def brief(text, limit=320):
    text = " ".join((text or "").split())
    if not text:
        return "_No abstract available._"
    out = ""
    for sentence in re.split(r"(?<=[.!?]) +", text):
        if out and len(out) + len(sentence) + 1 > limit:
            break
        out = f"{out} {sentence}".strip()
    return (out or text[:limit]).rstrip() + ("…" if len(out) < len(text) else "")


def link(m):
    if m.get("arxiv"):
        return f"[arXiv:{m['arxiv']}](https://arxiv.org/abs/{m['arxiv']})"
    if m.get("doi"):
        return f"[doi:{m['doi']}](https://doi.org/{m['doi']})"
    if m.get("link"):
        return f"[{m['link'].split('/')[2]}]({m['link']})"
    return "no stable link"


def entry(m, flags, key=None):
    stored = STORED.get(key or "") or STORED.get(m.get("arxiv") or "")
    if m.get("note"):
        flags = flags + [m["note"]]
    return [
        f"### {m['title']}",
        "",
        f"{authors(m['authors'])}. *{venue(m)}*, {m['date']}. "
        f"Cited by {m.get('cites') if m.get('cites') is not None else 'unknown'}. {link(m)}",
        "",
        f"> {brief(m.get('abstract'))}",
        "",
        ("**Stored:** `" + stored + "`. " if stored else "") + " · ".join(flags) + ".",
        "",
    ]


PART3_SETS = {
    "spark": ("Spark — the execution model drome borrows from",
              "Lineage, the DAG and speculative execution. drome's [execution model](/context/execution-model.md) "
              "takes this structure and diverges where agent tasks are non-deterministic."),
    "fugu": ("Fugu — an LLM that orchestrates other LLMs",
             "Sakana AI's learned orchestrators, and the research they were built from."),
    "hermes": ("Hermes — a self-hosted, self-improving agent",
               "Nous Research's agent with delegation, a task board and learned skills."),
    "harnesses": ("Open agent harnesses — Pi and DeepSeek Harness",
                  "Two open-source coding-agent harnesses whose documentation describes, in detail, the "
                  "runtime layer drome's premise says matters most."),
    "frameworks": ("Agent frameworks — LangChain and LangGraph",
                   "A widely used open-source framework for building agents, and the graph runtime beneath "
                   "it: a point of comparison for drome's graph of agent tasks."),
    "google-sdlc": ("Google's agentic SDLC series",
                    "The five-part whitepaper series the ten [Problem](/context/problems/index.md) concepts "
                    "are distilled from."),
    "anthropic-sdlc": ("Anthropic's AI-native SDLC playbook",
                       "The second SDLC source drome's method follows, beside Google's series: six stages as "
                       "a loop, each ending in a committed artifact the next stage reads."),
    "llm-wiki": ("Karpathy's LLM Wiki",
                 "The pattern drome's `context/` is built on: sources kept unchanged, and a wiki of "
                 "interlinked Markdown pages that an LLM writes from them and keeps current."),
    "context-degradation": ("Long-context degradation — Day 3's sources",
                            "The two studies Day 3 cites for context overflow, held so the claim can be "
                            "checked against them rather than against the whitepaper."),
    "openai-navier-stokes": ("OpenAI's Navier–Stokes result — concurrency at scale",
                             "The largest concurrent agent run any lab has described publicly, and the "
                             "verification it was checked by. Held for its method: the mathematics is "
                             "incidental to drome."),
    "multi-agent": ("Multi-agent execution and failure",
                    "What remains of the original `multi-agent/` set after the topic split: orchestration, "
                    "error taxonomy and failure attribution."),
}

PART4_SECTIONS = {
    "multi-agent": ("Many agents on one problem",
                    "Communication topology, isolation between groups, coordination cost, and how quality "
                    "scales with the number of agents."),
    "execution-parallelism": ("Parallel execution of agent work",
                              "Parallel tool and function calling, asynchronous agent loops, and dependency "
                              "graphs over agent tasks — the closest literature to drome's "
                              "[execution model](/context/execution-model.md)."),
    "parallel-test-time-compute": ("Parallel test-time compute",
                                   "Repeated sampling, best-of-n and parallel search: spending inference "
                                   "compute in width rather than depth."),
    "serving-concurrency": ("Serving many agents at once",
                            "The infrastructure layer: scheduling, batching and cache reuse for agent and "
                            "multi-session workloads, rather than for inference in general."),
}


def ident(m):
    """Identity across parts: the arXiv id, else the normalised title."""
    return m.get("arxiv") or " ".join(re.findall(r"[a-z0-9]+", (m.get("title") or "").lower()))


def part1_section(m):
    hay = f"{m['title']} {m.get('abstract') or ''}"
    return next(name for name, rx in PART1 if rx.search(hay))


# A paper can qualify for several parts — the parts are provenance, not a taxonomy. It gets one
# full entry, in the part that says most about why drome holds it, and a cross-reference elsewhere:
# part 3 is hand-written, part 2 is a curated course list, and parts 1 and 4 are search output.
PART_PRIORITY = (3, 2, 1, 4)
members = {
    3: [(ident(m), PART3_SETS[m["set"]][0]) for m in existing.values() if m["set"] in PART3_SETS],
    2: [(ident(m), CS_SECTIONS.get(CS_FOLDER.get(aid, ""), "Other")) for aid, m in cs_meta.items()],
    1: [(ident(m), part1_section(m)) for m in meta.values()],
    4: [(ident(m), PART4_SECTIONS[m["topic"]][0]) for m in concurrency.values()],
}
owner = {}
for _part in PART_PRIORITY:
    for _id, _heading in members[_part]:
        owner.setdefault(_id, (_part, _heading))


def elsewhere(m, part):
    """A one-line pointer when the full entry lives in another part; None when this part owns it."""
    home = owner.get(ident(m))
    if not home or home[0] == part:
        return None
    stored = STORED.get(m.get("arxiv") or "")
    return (f"- **{m['title']}** — full entry in part {home[0]}, under *{home[1]}*."
            + (f" Stored: `{stored}`." if stored else ""))


lines = [
    "# REFERENCES — literature behind drome's design",
    "",
    f"A bibliography, not a store of documents. Generated {SNAPSHOT}. Entries whose full text is",
    "held in this tree say so; the rest are candidates, and most have not been read.",
    "",
    "Like everything in `raw/`, nothing here is authored by us and nothing carries a `verified`",
    "stamp. Unlike the rest of `raw/`, this file is *metadata about* documents rather than a copy",
    "of one: it is mechanically generated, not hand-written, and is regenerated rather than edited.",
    "",
    "Four bodies of literature, gathered separately. **The parts are provenance, not a taxonomy:**",
    "they record how each body of work was found, so one subject can appear in more than one —",
    "test-time compute, for instance, arrives both from a course reading list (part 2) and from the",
    "concurrency search (part 4). A paper that qualifies for several parts is written out once, in",
    "the part that says most about why drome holds it, and cross-referenced from the others.",
    "",
    "| Part | Subject | Where it came from |",
    "|---|---|---|",
    "| 1 | Combining the outputs of several LLMs | A literature search run for drome, 2026-09-11 |",
    "| 2 | Inference-time compute, verification, self-improving agents | Stanford CS329A's public reading list |",
    "| 3 | Systems drome is compared against | Chosen by hand while designing drome, and already stored here |",
    "| 4 | Running many agents at once | A second search, 2026-09-12, prompted by a claim of ~10,000 concurrent agents |",
    "",
    "## Part 1 — combining multiple LLMs",
    "",
    "Seven channels, none of which used STORM or its queries:",
    "",
    "| Channel | What |",
    "|---|---|",
    "| `s2`, `openalex`, `arxiv` | Keyword search on ten fixed queries |",
    "| `fwd`, `bwd` | Papers citing, and cited by, LLM-Blender, Mixture-of-Agents, FrugalGPT and DeePEn |",
    "| `awesome` | [Awesome-LLM-Ensemble](https://github.com/junchenzhi/Awesome-LLM-Ensemble) at commit `8762c0a6`, hand-curated |",
    "| `web` | Three general web searches |",
    "",
    "970 candidates were found and deduplicated on arXiv id, then DOI, then normalised title.",
    f"This part lists the **{len(meta)} in tiers A and B**:",
    "",
    "- **Tier A** — found by three or more independent channels.",
    "- **Tier B** — on the curated list, or found by two channels with at least 50 citations.",
    "",
    "**Caveats.** On the first run, 2026-09-11, Semantic Scholar's public search endpoint was",
    "rate-limited and only 2 of its 10 keyword queries completed. With an API key on 2026-09-12 all",
    "ten ran: the candidate pool went from 844 to 970 and tier A from 60 to 126, so anything read",
    "before that date saw a smaller list. Citation counts are a",
    f"snapshot taken {SNAPSHOT}, mostly from Semantic Scholar, and they move. Tier B carries",
    "off-topic entries inherited from the curated list. Sections are assigned by keyword over title",
    "and abstract, so a paper may sit under the wrong heading. Abstracts are the publishers' own,",
    "truncated to the first sentences. `S` marks a reference that Stanford STORM's pilot article",
    "cited.",
    "",
]

grouped = {name: [] for name, _ in PART1}
for key, m in meta.items():
    grouped[part1_section(m)].append((key, m))

for name, _ in PART1:
    entries = sorted(grouped[name], key=lambda kv: -(kv[1].get("cites") or 0))
    if not entries:
        continue
    lines += [f"### {name}", ""]
    for key, m in entries:
        pointer = elsewhere(m, 1)
        if pointer:
            lines += [pointer, ""]
            continue
        c = rows.get(key)
        if c is None:
            # Not in the candidate set: STORM's article cited it and no channel returned it.
            flags = ["cited by STORM `S`, found by no other channel"]
        else:
            flags = [f"tier {c['tier']}"]
            if c.get("storm"):
                flags.append("cited by STORM `S`")
            flags.append("found via " + ", ".join(f"`{ch}`" for ch in sorted(c["channels"])))
        lines += ["#" + x if x.startswith("### ") else x for x in entry(m, flags, key=key)]

lines += [
    "## Part 2 — inference-time compute, verification and self-improving agents",
    "",
    "The full public reading list of Stanford's **CS329A, Self-Improving AI Agents** (34 papers),",
    "taken from a local archive of the course at `C:\\Projects\\StanfordCS329A`. This is a",
    "curated teaching list, not a search result: no channels, no tiers. Sections follow the",
    "folders the papers are stored in, assigned by hand.",
    "",
    "Two items are not on arXiv (AlphaCode2 and AlphaEvolve, both DeepMind technical reports) and",
    "are stored as converted PDFs; see the folder listings in `README.md`.",
    "",
]
cs_grouped = {}
for aid, m in cs_meta.items():
    cs_grouped.setdefault(CS_FOLDER.get(aid, "other"), []).append((aid, m))
for folder, heading in CS_SECTIONS.items():
    entries = sorted(cs_grouped.get(folder, []), key=lambda kv: -(kv[1].get("cites") or 0))
    if not entries:
        continue
    lines += [f"### {heading}", ""]
    for aid, m in entries:
        pointer = elsewhere(m, 2)
        if pointer:
            lines += [pointer, ""]
            continue
        lines += ["#" + x if x.startswith("### ") else x
                  for x in entry(m, ["CS329A reading list"], key=aid)]

lines += [
    "## Part 3 — sources for comparative analysis",
    "",
    "Material chosen by hand while designing drome, and already held in this tree: the systems drome",
    "is measured against, and the papers its concepts cite as sources. Unlike parts 1 and 2 this is not",
    "a reading list but a working set — each entry is here because a concept in `context/` leans on it.",
    "",
    "Repository documentation and vendor whitepapers have no citation record; they are recorded with the",
    "tag or commit they were fetched at, and their description says what the set covers. Where a paper",
    "also appears in part 1, it is cross-referenced rather than repeated.",
    "",
]
for set_name, (heading, blurb) in PART3_SETS.items():
    items = [m for m in existing.values() if m["set"] == set_name]
    if not items:
        continue
    lines += [f"### {heading}", "", blurb, ""]
    for m in sorted(items, key=lambda m: (m["kind"] != "paper", m["kind"] != "arxiv", -(m.get("cites") or 0))):
        pointer = elsewhere(m, 3)
        if pointer:
            lines += [pointer, ""]
            continue
        where = (f"[arXiv:{m['arxiv']}](https://arxiv.org/abs/{m['arxiv']})" if m.get("arxiv")
                 else f"[doi:{m['doi']}](https://doi.org/{m['doi']})" if m.get("doi")
                 else f"[{m['link']}]({m['link']})" if m.get("link") else "no stable link")
        cited = f"Cited by {m['cites']}. " if m.get("cites") is not None else ""
        extra = [f"`{m['kind']}`"]
        if m.get("version") and m["kind"] == "arxiv":
            extra.append(m["version"])
        if m.get("licence"):
            extra.append(f"licence: {m['licence']}")
        lines += [
            f"#### {m['title']}",
            "",
            f"{authors(m['authors'])}. *{venue(m)}*, {m['date']}. {cited}{where}",
            "",
            f"> {brief(m.get('abstract'))}",
            "",
            f"**Stored:** `{m['stored']}`. " + " · ".join(extra)
            + (f". {m['note']}" if m.get("note") else "."),
            "",
        ]

if concurrency:
    lines += [
        "## Part 4 — running many agents at once",
        "",
        "A second search, 2026-09-12, prompted by OpenAI's claim to have used \"on the order of 10,000",
        "concurrent agents\" on the Navier–Stokes problem (part 3). That account is five paragraphs long,",
        "so the question here is what the literature says about running many agents concurrently:",
        "how they are grouped, how they communicate, what coordination costs, and what serving them takes.",
        "",
        "Four topics, searched separately with their own queries, and forward citations of one or two seed",
        "papers each: More Agents Is All You Need and MAST; Large Language Monkeys and test-time compute",
        "scaling; LLMCompiler; and vLLM/PagedAttention. 1,392 candidates were found; this part lists the",
        f"**{len(concurrency)}** that pass a per-topic threshold, set by how large and how relevant each",
        "literature is:",
        "",
        "| Topic | Kept when | Listed |",
        "|---|---|---|",
    ]
    thresholds = {"multi-agent": "3+ channels, or 2 and 25+ citations",
                  "execution-parallelism": "2+ channels — a small literature, and the closest to drome",
                  "parallel-test-time-compute": "3+ channels, or 2 and 50+ citations — large, and part 2 covers much of it",
                  "serving-concurrency": "3+ channels, or 2 and 50+ citations — large, and mostly infrastructure"}
    for topic, (heading, _) in PART4_SECTIONS.items():
        n = sum(1 for m in concurrency.values() if m["topic"] == topic)
        lines.append(f"| {heading} | {thresholds[topic]} | {n} |")
    lines += [
        "",
        "**Caveats.** The first run of this search returned nothing at all from arXiv: its queries were long",
        "phrases, and arXiv's `all:\"...\"` needs short ones. Fixed, and rerun. Titles mentioning other",
        "modalities and domains are excluded (image, speech, video, molecules, medicine, wireless, robotics,",
        "quantisation), which will have dropped a few relevant papers along with many irrelevant ones.",
        "Serving work is kept only when its title mentions agents, workflows, sessions or multi-tenancy,",
        "because general inference-serving is a literature of its own. Some training-systems work still slips",
        "through. Entries with an arXiv e-print are stored in full text; twelve papers published only at a",
        "venue are listed here but not held, and six were already stored from earlier parts.",
        "",
    ]
    for topic, (heading, blurb) in PART4_SECTIONS.items():
        entries = sorted(((k, m) for k, m in concurrency.items() if m["topic"] == topic),
                         key=lambda kv: -(kv[1].get("cites") or 0))
        if not entries:
            continue
        lines += [f"### {heading}", "", blurb, ""]
        for key, m in entries:
            pointer = elsewhere(m, 4)
            if pointer:
                lines += [pointer, ""]
                continue
            flags = ["concurrency search", "found via " + ", ".join(f"`{ch}`" for ch in m.get("channels", []))]
            lines += ["#" + x if x.startswith("### ") else x for x in entry(m, flags, key=key)]

lines += [
    "## Provenance",
    "",
    "Stored paths are taken from the ingestion records, so this list reflects what the tree actually",
    "holds. Part 3's titles, venues and descriptions are hand-recorded from `README.md`, because the",
    "copy held here is not always the version of record; only authors, abstracts and citation counts",
    "come from the indexes.",
    "",
]

OUT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
print(f"wrote {OUT}")
print(f"  part 1: {sum(len(v) for v in grouped.values())} entries, "
      f"{sum(1 for m in meta.values() if STORED.get(m.get('arxiv') or ''))} stored")
print(f"  part 2: {len(cs_meta)} entries, "
      f"{sum(1 for m in cs_meta.values() if STORED.get(m.get('arxiv') or ''))} stored")
print(f"  part 4: {len(concurrency)} entries")
print(f"  part 3: {len(existing)} entries "
      f"({sum(1 for m in existing.values() if m['kind'] == 'doc')} documentation sets)")
for _part in (1, 2, 3, 4):
    moved = sum(1 for _id, _ in members[_part] if owner.get(_id, (_part,))[0] != _part)
    if moved:
        print(f"  part {_part}: {moved} entries cross-referenced to another part")
