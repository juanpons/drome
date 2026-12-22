# SPDX-License-Identifier: Apache-2.0
"""Inventory the comparative-analysis material already held in raw/, for REFERENCES.md part 3.

Three kinds of entry:
  arxiv     resolved through Semantic Scholar's batch endpoint
  paper     published before arXiv-era indexing or not on arXiv; resolved through OpenAlex by title
  doc       repository documentation, specs and whitepapers with no citation record — recorded by
            hand from raw/README.md, with the tag or commit they were fetched at

Writes existing-meta.json.
"""
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import os
from pathlib import Path

_WORK = os.environ.get("DROME_WORK")
HERE = Path(_WORK) if _WORK else Path(__file__).parent  # working dir: cache + JSON state
CACHE = HERE / "cache"
UA = {"User-Agent": "drome-litsearch/0.1"}

ARXIV = {
    "2606.21228": ("fugu", "fugu/papers/fugu-tech-report.tex", "arXiv v2, 2026-06-23"),
    "2512.04695": ("fugu", "fugu/papers/trinity.tex", "arXiv v3, 2026-04-27"),
    "2512.04388": ("fugu", "fugu/papers/conductor.tex", "arXiv v5, 2026-05-06"),
    "2503.04412": ("fugu", "fugu/papers/ab-mcts-wider-or-deeper.tex", "arXiv v5, 2025-11-07"),
    "2312.04511": ("multi-agent", "multi-agent/llmcompiler.tex", "arXiv v3"),
    "2503.13657": ("multi-agent", "multi-agent/mast-why-multi-agent-systems-fail.tex", "arXiv v3"),
    "2505.00212": ("multi-agent", "multi-agent/which-agent-causes-failures.tex", "arXiv v3"),
    "2307.03172": ("context-degradation", "context-and-serving/lost-middle-language-models-use-long.tex",
                   "arXiv v3"),
}

# Search key -> the entry. Title and venue come from raw/README.md, which is authoritative for
# what this tree actually holds; OpenAlex supplies authors, abstract and citation count only.
PAPERS = {
    "Resilient distributed datasets: a fault-tolerant abstraction for in-memory cluster computing": {
        "set": "spark", "stored": "spark/papers/rdd-nsdi12.md + .txt", "year": 2012,
        "title": "Resilient Distributed Datasets: A Fault-Tolerant Abstraction for In-Memory Cluster Computing",
        "venue": "NSDI '12"},
    "Spark: cluster computing with working sets": {
        "set": "spark", "stored": "spark/papers/spark-hotcloud10.md + .txt", "year": 2010,
        "title": "Spark: Cluster Computing with Working Sets", "venue": "HotCloud '10"},
    "Improving MapReduce performance in heterogeneous environments": {
        "set": "spark", "stored": "spark/papers/late-osdi08.pdf", "year": 2008,
        "title": "Improving MapReduce Performance in Heterogeneous Environments (LATE)", "venue": "OSDI '08",
        "note": "Stored as the original PDF: both extractors ran its words together, and a corrupted text "
                "copy reads as if it were the source."},
    # Title search returned an unrelated 2018 record, so this one is pinned by DOI: the CACM 2008
    # version of record. Our copy is the OSDI '04 original.
    "MapReduce: simplified data processing on large clusters": {
        "set": "spark", "stored": "spark/papers/mapreduce-osdi04.md + .txt", "year": 2008,
        "doi": "10.1145/1327452.1327492",
        "title": "MapReduce: Simplified Data Processing on Large Clusters", "venue": "OSDI '04",
        # OpenAlex's record carries an author-disambiguation error ("Jay B. Dean") and the CACM date.
        "authors": ["Jeffrey Dean", "Sanjay Ghemawat"], "date": "2004-12-06",
        "note": "Citation count is for the CACM 2008 version of record; the copy here is the OSDI '04 original."},
}

DOCS = [
    {"set": "spark", "title": "Apache Spark documentation — scheduling, configuration, cluster overview, RDD guide",
     "authors": ["Apache Software Foundation"], "venue": "apache/spark repository, tag v4.2.0 (commit 32f729960110)",
     "date": "2026-09-11", "link": "https://github.com/apache/spark/tree/v4.2.0/docs",
     "stored": "spark/docs/", "licence": "Apache-2.0",
     "note": "Four files kept verbatim as Jekyll source: `job-scheduling.md` (scheduling across and within "
             "applications, fair scheduler pools), `configuration.md` (the `spark.speculation*` settings), "
             "`cluster-overview.md` (driver, executors, cluster manager) and `rdd-programming-guide.md` "
             "(transformations vs actions, persistence). The reference point for drome's DAG and speculation."},
    {"set": "hermes", "title": "Hermes Agent documentation (selected subset)",
     "authors": ["Nous Research"], "venue": "NousResearch/hermes-agent repository, tag v2026.9.7",
     "date": "2026-09-07", "link": "https://github.com/NousResearch/hermes-agent",
     "stored": "hermes/docs/", "licence": "MIT",
     "note": "A self-hosted, self-improving agent with delegation, a task board and learned skills. The subset "
             "covers the agent loop, subagent lifecycle, SQLite session storage and lineage, trajectory format, "
             "context compression, delegation, mixture-of-agents, kanban worker lanes, goals and loops, "
             "provider routing and fallback, skills, curator and memory."},
    {"set": "hermes", "title": "Hermes Kanban v1 specification",
     "authors": ["Nous Research"], "venue": "hermes-agent docs, PDF, 33 pages", "date": "2026-09-07",
     "link": "https://github.com/NousResearch/hermes-agent", "stored": "hermes/specs/hermes-kanban-v1-spec.md + .txt",
     "note": "A durable, SQLite-backed task board shared across named agent profiles, so heterogeneous agents "
             "collaborate asynchronously without the lifecycle fragility of in-process subagent swarms."},
    {"set": "hermes", "title": "Hermes self-evolution phase 1 validation report",
     "authors": ["Nous Research"], "venue": "hermes-agent-self-evolution, PDF, 6 pages", "date": "2026-09-11",
     "link": "https://github.com/NousResearch/hermes-agent-self-evolution",
     "stored": "hermes/specs/self-evolution-phase1-validation-report.md + .txt",
     "note": "Validation of optimising skills, prompts and code with DSPy and GEPA."},
    {"set": "hermes", "title": "Hermes self-evolution README and PLAN",
     "authors": ["Nous Research"], "venue": "hermes-agent-self-evolution repository, commit 0a929e3aa20e",
     "date": "2026-09-11", "link": "https://github.com/NousResearch/hermes-agent-self-evolution",
     "stored": "hermes/self-evolution/", "licence": "none detected — private working material",
     "note": "The plan for an agent that rewrites its own skills and prompts."},
    {"set": "harnesses", "title": "Pi agent harness documentation (selected subset)",
     "authors": ["Earendil Works"], "venue": "earendil-works/pi repository, tag v0.85.1 (commit d981de1229ef)",
     "date": "2026-09-05", "link": "https://github.com/earendil-works/pi",
     "stored": "pi/", "licence": "MIT",
     "note": "A self-extensible coding agent and the runtime beneath it. The subset covers the agent runtime "
             "(harness, durability of assistant output and tools, plugins, RPC, telemetry, runtime "
             "simplification), the coding agent's compaction, sessions and session format, extensions, "
             "skills, SDK, providers, models, security and containerization, a subagent example with "
             "planner, scout, worker and reviewer roles, package READMEs, and the repository's own agent "
             "instructions, skills and prompts."},
    {"set": "harnesses", "title": "DeepSeek Harness documentation (selected subset)",
     "authors": ["DeepSeek AI"], "venue": "deepseek-ai/deepseek-harness repository, tag dsh-v0.1.6-alpha.1 "
     "(commit 0a15e36e7f82)", "date": "2026-09-15", "link": "https://github.com/deepseek-ai/deepseek-harness",
     "stored": "deepseek-harness/", "licence": "MIT",
     "note": "An open-source agent harness in developer preview, built as plugins on the Cordis runtime. The "
             "subset covers the architecture, agent lifecycle, capability seams, tool execution pipeline, "
             "defensive patterns, glossary, safety notice and benchmark note, 58 subsystem pages (agent team, "
             "subagent, approval, sandbox, compaction, goal, plan, jobs, schedule, workflow, persistence, "
             "session, token meter and more), postmortems, the user guide, workflow and preset packages, and "
             "the repository's agent instructions and skills. English only."},
    {"set": "frameworks", "title": "LangChain documentation (selected subset)",
     "authors": ["LangChain"], "venue": "langchain-ai/langchain repository, tag langchain==1.4.10 (commit "
     "c0344e0cee82), and langchain-ai/docs repository, commit f186a4e577f8", "date": "2026-11-10",
     "link": "https://github.com/langchain-ai/langchain", "stored": "langchain/", "licence": "MIT",
     "note": "An agent framework: one interface over many model providers, and an agent loop built on "
             "LangGraph's runtime. The subset covers the overview, philosophy and component architecture, "
             "agents and middleware (with the built-in middleware reference), models, messages, tools, "
             "the runtime, context engineering, short- and "
             "long-term memory, human-in-the-loop, guardrails, structured output, streaming and "
             "observability, the multi-agent patterns (subagents, handoffs, router, skills, custom "
             "workflow), the shared concept pages that place LangChain, LangGraph, Deep Agents and LangSmith, "
             "the release, versioning and security policies, and the repository's README and agent "
             "instructions. Docs are MDX, stored as served from the repository."},
    {"set": "frameworks", "title": "LangGraph documentation (selected subset)",
     "authors": ["LangChain"], "venue": "langchain-ai/langgraph repository, tag 1.2.20 (commit a4d4187e82cd), "
     "and langchain-ai/docs repository, commit f186a4e577f8", "date": "2026-11-10",
     "link": "https://github.com/langchain-ai/langgraph", "stored": "langgraph/", "licence": "MIT",
     "note": "A low-level orchestration runtime for long-running, stateful agents: graphs of shared state, "
             "nodes and edges, run in Pregel-style steps. The subset covers the graph and functional APIs, "
             "state, nodes, control flow, Send and Command, the Pregel runtime, persistence, checkpointers and "
             "stores, fault tolerance and durable execution, interrupts, time travel, subgraphs, workflows "
             "and agents, streaming, application structure, backward compatibility, testing and "
             "deployment, the repository's README, agent instructions and threat model, and the READMEs of "
             "the core, checkpoint and prebuilt libraries."},
    {"set": "fugu", "title": "Sakana Fugu technical report (repository edition)",
     "authors": ["Sakana AI"], "venue": "SakanaAI/fugu repository PDF, 31 pages", "date": "2026-09-11",
     "link": "https://github.com/SakanaAI/fugu", "stored": "fugu/papers/fugu-tech-report.repo.md + .txt",
     "note": "The repository's own PDF, which its README says carries post-publication enhancements. Not the "
             "same document as arXiv v2 — where they disagree, note which one a claim came from."},
    {"set": "fugu", "title": "Fugu repository README, command reference and release notes",
     "authors": ["Sakana AI"], "venue": "SakanaAI/fugu repository, commit 0e04afcc10d8", "date": "2026-09-11",
     "link": "https://github.com/SakanaAI/fugu", "stored": "fugu/repo/", "licence": "none in repo — private working material",
     "note": "Client install and version notes `0001`–`0011`. Fugu itself is a hosted model, so the repository "
             "holds no orchestration code to read."},
    {"set": "openai-navier-stokes", "title": "On the Navier–Stokes Millennium Prize Problem",
     "authors": ["OpenAI"], "venue": "openai.com blog post", "date": "2026-09-08",
     "link": "https://openai.com/index/navier-stokes-solution/",
     "stored": "openai-navier-stokes/posts/navier-stokes-solution.html + .txt",
     "note": "The only public account of the method: “Agents were subdivided into groups with the ability "
             "to communicate within the group”, on the order of 10,000 concurrent agents for Navier–Stokes, "
             "different problem variants to different groups, Codex used to cross-pollinate insights between "
             "groups, 2.7M messages and ~130B output tokens over 88 hours. Updated 2026-09-10 with the "
             "investigation into whether a researcher's Codex prompts could have influenced the result; the "
             "stored copy is after that update."},
    {"set": "openai-navier-stokes", "title": "Research acceleration: The view inside OpenAI",
     "authors": ["OpenAI"], "venue": "openai.com blog post", "date": "2026-09-06",
     "link": "https://openai.com/index/research-acceleration-view-inside-openai/",
     "stored": "openai-navier-stokes/posts/research-acceleration.html + .txt",
     "note": "Context from the same lab in the same week: 3.1 agent-workdays of effort per workday of human "
             "labour across its research organisation, rising use of highly concurrent workflows, and task "
             "success by time horizon. The charts are client-rendered, so the stored text carries the prose "
             "but none of their numbers."},
    {"set": "openai-navier-stokes", "title": "Finite time blowup for Navier-Stokes",
     "authors": ["OpenAI"], "venue": "PDF, 166 pages", "date": "2026-09-08",
     "link": "https://cdn.openai.com/pdf/32d9f210-8b73-45e0-91bc-82a30aef8a9a/navier-stokes.pdf",
     "stored": "openai-navier-stokes/papers/navier-stokes.pdf",
     "note": "The result itself, with no methods section and no named authors. Stored as the original PDF: "
             "pypdf splits every sub- and superscript onto its own line and anydoc dissolves the equations "
             "into prose, so a text copy is unusable for the mathematics."},
    {"set": "openai-navier-stokes", "title": "Finite time blowup for the Euler equation",
     "authors": ["OpenAI"], "venue": "PDF, 57 pages", "date": "2026-09-08",
     "link": "https://cdn.openai.com/pdf/315b36cd-ec98-4023-8342-93345194ece1/euler.pdf",
     "stored": "openai-navier-stokes/papers/euler.pdf",
     "note": "The stepping-stone result — roughly 100 agents in about 50 hours — whose success "
             "redirected the whole effort onto Navier–Stokes. PDF only, same reason."},
    {"set": "openai-navier-stokes", "title": "Lean certificates accompanying Navier-Stokes and Euler results",
     "authors": ["OpenAI"], "venue": "openai/NavierStokesAndEuler repository, commit f9e8bc5b38b6",
     "date": "2026-09-10", "link": "https://github.com/openai/NavierStokesAndEuler",
     "stored": "openai-navier-stokes/lean/repo/", "licence": "Apache-2.0",
     "note": "The build contract rather than the proof: `lean-toolchain` pinning Lean v4.34.0-rc2, the Lake "
             "manifest pinning mathlib 85e3a25e006c, the Comparator challenge configs, and "
             "`formalization.yaml`, which records `sorry_count: 0`, the three permitted axioms, "
             "`method: agent` with `models: GPT-6 Astra` and `framework: Codex`, and "
             "`review: self-assessed`. The 2,659 Lean source files are listed in `lean/inventory.txt` "
             "but not stored."},
    {"set": "openai-navier-stokes", "title": "Comparator — a trustworthy judge for Lean proofs",
     "authors": ["Lean FRO"], "venue": "leanprover/comparator repository, commit 19e111e2141c",
     "date": "2026-08-30", "link": "https://github.com/leanprover/comparator",
     "stored": "openai-navier-stokes/lean/comparator/README.md", "licence": "Apache-2.0",
     "note": "The protocol the result was checked under, and the nearest published analogue of a "
             "deterministic fuse filter an untrusted producer cannot argue past: the challenge statement is "
             "fixed by the verifier, the proof must use no axiom outside a permitted list, the untrusted file "
             "runs under a landrun sandbox, and the exported terms can be re-checked by an independent kernel. "
             "Its README states six numbered assumptions and admits the OS and hardware into the trusted base."},
    {"set": "openai-navier-stokes", "title": "Lean 4.34.0-rc2 release notes",
     "authors": ["Lean FRO"], "venue": "lean-lang.org reference manual", "date": "2026-08-21",
     "link": "https://lean-lang.org/doc/reference/latest/releases/v4.34.0/",
     "stored": "openai-navier-stokes/lean/toolchain/lean-v4.34.0.html + .txt",
     "note": "The toolchain the formalisation pinned: a pre-release published three weeks before the run, "
             "carrying 156 changes, one of which (#14582) tightens the kernel against inductive declarations "
             "that could previously escape its checks."},
    {"set": "google-sdlc", "title": "The New SDLC With Vibe Coding (Day 1)",
     "authors": ["Addy Osmani", "Shubham Saboo", "Sokratis Kartakis"], "venue": "Google whitepaper, 51 pages",
     "date": "2026-05-01", "link": None, "stored": "google-sdlc/Day_1_v3.md + .txt",
     "note": "Agentic SDLC series, part 1. The source for drome's premise that most agent failures are harness "
             "failures, not model failures."},
    {"set": "google-sdlc", "title": "Agent Tools & Interoperability (Day 2)",
     "authors": ["Kanchana Patlolla", "Łukasz Olejniczak", "Pier Paolo Ippolito"],
     "venue": "Google whitepaper, 49 pages", "date": "2026-05-01", "link": None,
     "stored": "google-sdlc/Day_2_v3.md + .txt",
     "note": "Tools, interoperability and the monolithic ceiling: why one agent holding every tool degrades."},
    {"set": "google-sdlc", "title": "Agent Skills (Day 3)",
     "authors": ["Tanvi Singhal", "Gabriela Hernandez Larios", "Debanshu Dus", "Lavi Nigam", "Smitha Kolan"],
     "venue": "Google whitepaper, 62 pages", "date": "2026-05-01", "link": None,
     "stored": "google-sdlc/Day_3_v3.md + .txt",
     "note": "Skills, DAG orchestration and decoupled state — the argument against using the context window as "
             "a database."},
    {"set": "google-sdlc", "title": "Vibe Coding Agent Security and Evaluation (Day 4)",
     "authors": ["Sokratis Kartakis", "Aron Eidelman", "Wafae Bakkali", "Meltem Subasioglu"],
     "venue": "Google whitepaper, 41 pages", "date": "2026-05-01", "link": None,
     "stored": "google-sdlc/Day_4_v3.md + .txt",
     "note": "Security boundaries and evaluation; the source for drome's derivation/effect split."},
    {"set": "google-sdlc", "title": "Spec-Driven Production Grade Development in the Age of Vibe Coding (Day 5)",
     "authors": ["Lee Boonstra"], "venue": "Google whitepaper, 38 pages", "date": "2026-05-01", "link": None,
     "stored": "google-sdlc/Day_5_v3.md + .txt",
     "note": "Spec-driven development itself — the method drome is a first attempt at."},
    {"set": "anthropic-sdlc", "title": "The AI-Native SDLC Playbook",
     "authors": ["Louis Claxton"], "venue": "Anthropic playbook, 54 pages", "date": "2026-09-23", "link": None,
     "stored": "anthropic-sdlc/ai-native-sdlc-playbook.md + .txt",
     "note": "Six stages (plan, design, build, test, deploy, maintain) run as a loop, each ending in an "
             "artifact committed to version control (intent.md, spec.md, plan.md, the diff and its tests, the "
             "reviewed PR, the incident record) that the next stage reads; advisory skills backed by "
             "deterministic hooks; the agent may act up to the production gate and not past it."},
    {"set": "llm-wiki", "title": "LLM Wiki",
     "authors": ["Andrej Karpathy"], "venue": "GitHub gist 442a6bf555914893e9891c11519de94f, revision "
     "ac46de1ad27f", "date": "2026-04-04",
     "link": "https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f",
     "stored": "llm-wiki/llm-wiki.md",
     "note": "An idea file: three layers (raw sources that are never modified, a wiki of Markdown pages "
             "the LLM owns, and a schema file that tells it how to maintain them), three operations "
             "(ingest, query, lint), an index and a chronological log, and the argument that a wiki "
             "survives when its bookkeeping costs nothing."},
    {"set": "context-degradation", "title": "Context Rot: How Increasing Input Tokens Impacts LLM Performance",
     "authors": ["Kelly Hong", "Anton Troynikov", "Jeff Huber"], "venue": "Chroma technical report",
     "date": "2025-07-14", "link": "https://www.trychroma.com/research/context-rot",
     "stored": "context-and-serving/context-rot-chroma.html + .txt",
     "note": "18 models degrade as input grows with task difficulty held constant, and faster when the relevant "
             "text is hard to tell from distractors. Cited second-hand by Day 3; held so the claim can be "
             "checked at its source."},
]


def get(url, data=None):
    cached = CACHE / hashlib.sha1((url + (data.decode() if data else "")).encode()).hexdigest()
    if cached.exists():
        return cached.read_text(encoding="utf-8")
    headers = {**UA, "Content-Type": "application/json"} if data else UA
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=90) as r:
                body = r.read().decode("utf-8")
            cached.write_text(body, encoding="utf-8")
            time.sleep(3.0 if "semanticscholar" in url else 0.3)
            return body
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                print(f"  HTTP {e.code}: {url[:100]}")
                return None
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(5 * 2 ** attempt)
    return None


def unabstract(inv):
    if not inv:
        return None
    out = {}
    for word, positions in inv.items():
        for p in positions:
            out[p] = word
    return " ".join(out[i] for i in sorted(out))


meta = {}

ids = sorted(ARXIV)
fields = "title,abstract,year,publicationDate,authors,venue,externalIds,citationCount"
body = json.dumps({"ids": [f"ARXIV:{a}" for a in ids]}).encode("utf-8")
papers = json.loads(get("https://api.semanticscholar.org/graph/v1/paper/batch?fields=" + fields, body) or "[]")
for aid, p in zip(ids, papers):
    grp, stored, version = ARXIV[aid]
    if not p:
        print(f"  unresolved arXiv: {aid}")
        continue
    meta[aid] = {"kind": "arxiv", "set": grp, "stored": stored, "version": version, "arxiv": aid,
                 "title": p["title"], "authors": [a["name"] for a in p.get("authors") or []],
                 "venue": p.get("venue") or None, "date": p.get("publicationDate") or str(p.get("year") or ""),
                 "cites": p.get("citationCount"), "abstract": p.get("abstract"),
                 "doi": (p.get("externalIds") or {}).get("DOI")}
    print(f"arxiv  {aid} {p.get('citationCount'):>7} cites  {p['title'][:62]}")

sel = "display_name,publication_year,publication_date,cited_by_count,doi,authorships,primary_location,abstract_inverted_index"
for search_key, spec in PAPERS.items():
    doi = spec.get("doi")
    if doi:
        hit = json.loads(get(f"https://api.openalex.org/works/doi:{doi}?select={sel}") or "null")
    else:
        url = "https://api.openalex.org/works?" + urllib.parse.urlencode(
            {"search": search_key, "per-page": 3, "select": sel})
        res = (json.loads(get(url) or "{}")).get("results") or []
        hit = next((w for w in res if w.get("publication_year") == spec["year"]), res[0] if res else None)
    if not hit:
        print(f"  unresolved paper: {search_key[:60]}")
        continue
    meta["t:" + search_key[:60].lower()] = {
        "kind": "paper", "set": spec["set"], "stored": spec["stored"], "version": None, "arxiv": None,
        "title": spec["title"],  # from raw/README.md, not OpenAlex: our copy is the version named there
        "authors": spec.get("authors") or [a["author"]["display_name"] for a in hit.get("authorships") or []],
        "venue": spec["venue"], "date": spec.get("date") or hit.get("publication_date") or str(hit.get("publication_year")),
        "cites": hit.get("cited_by_count"), "abstract": unabstract(hit.get("abstract_inverted_index")),
        "doi": (hit.get("doi") or "").replace("https://doi.org/", "") or None, "note": spec.get("note")}
    flag = "" if hit.get("publication_year") == spec["year"] else f"  !! expected {spec['year']}"
    print(f"paper  {hit.get('publication_year')} {hit.get('cited_by_count'):>7} cites  {spec['title'][:62]}{flag}")

for d in DOCS:
    key = "d:" + d["stored"]
    meta[key] = {"kind": "doc", "set": d["set"], "stored": d["stored"], "version": d["venue"], "arxiv": None,
                 "title": d["title"], "authors": d["authors"], "venue": d["venue"], "date": d["date"],
                 "cites": None, "abstract": d["note"], "doi": None, "link": d.get("link"),
                 "licence": d.get("licence")}

(HERE / "existing-meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
print(f"\n{len(meta)} entries: {sum(1 for m in meta.values() if m['kind'] == 'arxiv')} arXiv, "
      f"{sum(1 for m in meta.values() if m['kind'] == 'paper')} indexed papers, "
      f"{sum(1 for m in meta.values() if m['kind'] == 'doc')} documentation sets")
