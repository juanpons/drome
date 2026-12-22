# SPDX-License-Identifier: Apache-2.0
"""Prepare the CS329A reading list for ingestion: ids, metadata, topic folders.

Source: C:\\Projects\\StanfordCS329A\\documents\\papers (a local archive of the course's
public reading list). Folders are assigned by hand below — the course's own lecture
structure is a better guide than keyword matching.

Writes cs329a-shortlist.json (same shape as shortlist.json) and cs329a-meta.json.
"""
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
import os
from pathlib import Path

_WORK = os.environ.get("DROME_WORK")
HERE = Path(_WORK) if _WORK else Path(__file__).parent  # working dir: cache + JSON state
CACHE = HERE / "cache"
PAPERS = Path(r"C:\Projects\StanfordCS329A\documents\papers")
UA = {"User-Agent": "drome-litsearch/0.1"}

# arXiv id -> folder. Judgement calls, to be reviewed.
FOLDER = {
    "2407.21787": "test-time-compute",   # Large Language Monkeys
    "2408.03314": "test-time-compute",   # Scaling LLM Test-Time Compute Optimally
    "2502.17578": "test-time-compute",   # How Do Large Language Monkeys Get Their Power Laws
    "2409.15254": "test-time-compute",   # Archon
    "2501.14723": "test-time-compute",   # CodeMonkeys
    "2503.04412": "test-time-compute",   # AB-MCTS — ALREADY in raw/fugu/papers/
    "2110.14168": "verification",        # Training Verifiers (GSM8K)
    "2305.20050": "verification",        # Let's Verify Step by Step
    "2312.08935": "verification",        # Math-Shepherd
    "2506.18203": "verification",        # Shrinking the Generation-Verification Gap
    "2210.03629": "planning",            # ReAct
    "2310.04406": "planning",            # Language Agent Tree Search
    "2311.05772": "planning",            # ADaPT
    "2501.05366": "planning",            # Search-o1
    "2506.05745": "planning",            # SPRINT
    "2402.03300": "rl",                  # DeepSeekMath (GRPO)
    "2503.14476": "rl",                  # DAPO
    "2410.02089": "rl",                  # RLEF
    "2504.04736": "rl",                  # Synthetic Data Generation & Multi-Step RL
    "2212.08073": "rl",                  # Constitutional AI (RLAIF)
    "2203.14465": "self-improvement",    # STaR
    "2505.22954": "self-improvement",    # Darwin Godel Machine
    "2408.06292": "self-improvement",    # The AI Scientist
    "2510.04374": "evaluation",          # GDPval
    "2503.14499": "evaluation",          # Measuring AI Ability to Complete Long Software Tasks
    "2502.10517": "evaluation",          # KernelBench
    "2508.20033": "evaluation",          # DeepScholar-Bench
    "2203.07814": "code-generation",     # AlphaCode
    "2410.15625": "code-generation",     # LLM Optimizers via Agent-System Interfaces
    "2310.08560": "context-and-serving",  # MemGPT
    "2405.16444": "context-and-serving",  # CacheBlend
    "2506.06266": "context-and-serving",  # Cartridges
}
# No arXiv id: local PDFs, converted rather than flattened.
PDFS = {"AlphaCode2 Tech Report.pdf": "code-generation", "AlphaEvolve.pdf": "self-improvement"}
ALREADY_STORED = {"2503.04412": "fugu/papers/ab-mcts-wider-or-deeper.tex"}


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
            time.sleep(3.0)
            return body
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                print(f"  HTTP {e.code}")
                return None
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(5 * 2 ** attempt)
    return None


files = sorted(p.name for p in PAPERS.glob("*.pdf"))
found = {}
for name in files:
    m = re.match(r"(\d{4}\.\d{4,5}) - (.+)\.pdf$", name)
    if m:
        found[m.group(1)] = m.group(2)
print(f"{len(files)} PDFs: {len(found)} with arXiv ids, {len(files) - len(found)} without")
unmapped = [a for a in found if a not in FOLDER]
unknown = [a for a in FOLDER if a not in found]
print("unmapped ids:", unmapped or "none")
print("mapped but not in folder:", unknown or "none")
print("non-arXiv:", [n for n in files if not re.match(r"\d{4}\.\d{4,5} - ", n)])

fields = "title,abstract,year,publicationDate,authors,venue,externalIds,citationCount"
ids = sorted(found)
meta = {}
for i in range(0, len(ids), 100):
    chunk = ids[i:i + 100]
    body = json.dumps({"ids": [f"ARXIV:{a}" for a in chunk]}).encode("utf-8")
    papers = json.loads(get("https://api.semanticscholar.org/graph/v1/paper/batch?fields=" + fields, body) or "[]")
    for aid, p in zip(chunk, papers):
        if not p:
            print(f"  unresolved: {aid} {found[aid][:60]}")
            continue
        meta[aid] = {"source": "s2", "title": p["title"], "authors": [a["name"] for a in p.get("authors") or []],
                     "venue": p.get("venue") or None, "date": p.get("publicationDate") or str(p.get("year") or ""),
                     "cites": p.get("citationCount"), "abstract": p.get("abstract"), "arxiv": aid,
                     "doi": (p.get("externalIds") or {}).get("DOI")}

(HERE / "cs329a-meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
shortlist = [{"arxiv": a, "folder": FOLDER[a], "title": meta.get(a, {}).get("title") or found[a],
              "cites": meta.get(a, {}).get("cites") or 0, "date": meta.get(a, {}).get("date", ""),
              "channels": ["cs329a"], "tier": "cs329a"}
             for a in ids if a in FOLDER and a not in ALREADY_STORED]
(HERE / "cs329a-shortlist.json").write_text(json.dumps(shortlist, indent=1), encoding="utf-8")

print(f"\nto ingest: {len(shortlist)} arXiv papers + {len(PDFS)} PDFs "
      f"({len(ALREADY_STORED)} already stored)\n")
for folder in sorted({s["folder"] for s in shortlist} | set(PDFS.values())):
    items = [s for s in shortlist if s["folder"] == folder]
    print(f"## {folder} ({len(items) + sum(1 for f in PDFS.values() if f == folder)})")
    for s in sorted(items, key=lambda s: -s["cites"]):
        print(f"  {s['cites']:>6} {s['date'][:7]} {s['arxiv']:11s} {s['title'][:80]}")
    for name, f in PDFS.items():
        if f == folder:
            print(f"  {'  PDF':>6} {'':7s} {'':11s} {name}")
