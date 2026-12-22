# SPDX-License-Identifier: Apache-2.0
"""Add the three PDF-only items to the metadata, with their stored paths.

AlphaCode2 and AlphaEvolve are DeepMind technical reports, not on arXiv: recorded by hand,
with citation counts from OpenAlex where it indexes them. TagRouter is on arXiv but its
e-print is PDF-only, so it was converted rather than flattened.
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

MANUAL_STORED = {
    "2506.12473": "raw/routing/tagrouter-learning-route-llms-tags.md + .txt",
    "d:alphacode2": "raw/code-generation/alphacode2-tech-report.md + .txt",
    "d:alphaevolve": "raw/self-improvement/alphaevolve.txt",
}

PDF_ENTRIES = {
    "d:alphacode2": {
        "title": "AlphaCode 2 Technical Report",
        "authors": ["AlphaCode Team, Google DeepMind"],
        "venue": "Google DeepMind technical report", "date": "2023-12-06",
        "link": "https://storage.googleapis.com/deepmind-media/AlphaCode2/AlphaCode2_Tech_Report.pdf",
        "search": "AlphaCode 2 Technical Report",
        "abstract": "AlphaCode 2, built on Gemini, competes in programming contests by generating and "
                    "filtering a very large number of candidate solutions: sampling, filtering against "
                    "public tests, clustering by behaviour, and scoring to pick a final submission. The "
                    "search-then-select shape is the same one drome's fuse depends on."},
    "d:alphaevolve": {
        "title": "AlphaEvolve: A Coding Agent for Scientific and Algorithmic Discovery",
        "authors": ["Google DeepMind"],
        "venue": "Google DeepMind technical report", "date": "2025-05-14",
        "link": "https://storage.googleapis.com/deepmind-media/DeepMind.com/Blog/alphaevolve-a-gemini-powered-coding-agent-for-designing-advanced-algorithms/AlphaEvolve.pdf",
        "search": "AlphaEvolve: A coding agent for scientific and algorithmic discovery",
        "abstract": "An evolutionary coding agent that pairs LLM-generated program mutations with automated "
                    "evaluators, keeping a population of candidate programs and improving them over many "
                    "rounds. Reported results include improved matrix-multiplication algorithms and data "
                    "centre scheduling heuristics.",
        "note": "Markdown conversion refused: anydoc reports pages 4 and 23 of 44 need OCR, and hosted OCR "
                "is deliberately not used (see /context/tooling.md). Stored as pypdf text only."},
}


def get(url):
    cached = CACHE / hashlib.sha1(url.encode()).hexdigest()
    if cached.exists():
        return cached.read_text(encoding="utf-8")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                body = r.read().decode("utf-8")
            cached.write_text(body, encoding="utf-8")
            time.sleep(0.3)
            return body
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                return None
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(5 * (attempt + 1))
    return None


cs_meta = json.loads((HERE / "cs329a-meta.json").read_text(encoding="utf-8"))
for key, e in PDF_ENTRIES.items():
    cites = None
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(
        {"search": e["search"], "per-page": 1, "select": "display_name,cited_by_count,publication_year"})
    res = (json.loads(get(url) or "{}")).get("results") or []
    if res and e["title"].split(":")[0].lower() in res[0]["display_name"].lower():
        cites = res[0]["cited_by_count"]
        print(f"{key}: OpenAlex '{res[0]['display_name'][:60]}' ({res[0]['publication_year']}) — {cites} cites")
    else:
        print(f"{key}: not indexed by OpenAlex, citation count omitted")
    cs_meta[key] = {"source": "hand", "title": e["title"], "authors": e["authors"], "venue": e["venue"],
                    "date": e["date"], "cites": cites, "abstract": e["abstract"], "arxiv": None,
                    "doi": None, "link": e["link"], "note": e.get("note")}

(HERE / "cs329a-meta.json").write_text(json.dumps(cs_meta, indent=1), encoding="utf-8")
(HERE / "manual-stored.json").write_text(json.dumps(MANUAL_STORED, indent=1), encoding="utf-8")
print(f"\ncs329a-meta.json now holds {len(cs_meta)} entries; "
      f"{len(MANUAL_STORED)} manual stored paths recorded")
