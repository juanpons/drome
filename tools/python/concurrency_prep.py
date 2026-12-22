# SPDX-License-Identifier: Apache-2.0
"""Select and describe the concurrency candidates for REFERENCES.md part 4.

Per-topic thresholds, because the four literatures differ in size and in how close they sit
to drome. Looser where a literature is small and central, tighter where it is large and
adjacent:

  execution-parallelism       2+ channels                    small literature, closest to the DAG model
  multi-agent                 3+ channels, or 2 and 25+ cites
  parallel-test-time-compute  3+ channels, or 2 and 50+ cites large, and CS329A already covers much of it
  serving-concurrency         3+ channels, or 2 and 50+ cites large systems literature, mostly infrastructure

Writes concurrency-meta.json (metadata, keyed as the candidates are) and
concurrency-selected.json (the cut, with topic tags).
"""
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

_WORK = os.environ.get("DROME_WORK")
HERE = Path(_WORK) if _WORK else Path(__file__).parent  # working dir: cache + JSON state
CACHE = HERE / "cache"
UA = {"User-Agent": "drome-litsearch/0.1"}

THRESHOLDS = {                      # topic: (min channels, min citations when at 2 channels)
    "execution-parallelism": (2, 0),
    "multi-agent": (2, 25),
    "parallel-test-time-compute": (2, 50),
    "serving-concurrency": (2, 50),
}


def s2_key():
    key = os.environ.get("S2_API_KEY")
    if key:
        return key.strip()
    path = Path(os.environ.get("S2_API_KEY_FILE", r"C:\Share\drome-sources\s2-api-key.txt"))
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


S2_KEY = s2_key()


def get(url, data=None):
    cached = CACHE / hashlib.sha1((url + (data.decode() if data else "")).encode()).hexdigest()
    if cached.exists():
        return cached.read_text(encoding="utf-8")
    headers = {**UA, "Content-Type": "application/json"} if data else dict(UA)
    if S2_KEY and "semanticscholar" in url:
        headers["x-api-key"] = S2_KEY
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=90) as r:
                body = r.read().decode("utf-8")
            cached.write_text(body, encoding="utf-8")
            time.sleep(3.0 if "semanticscholar" in url else 0.3)
            return body
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                print(f"  HTTP {e.code}: {url[:110]}")
                return None
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(5 * 2 ** attempt)
    return None


rows = json.loads((HERE / "candidates-concurrency.json").read_text(encoding="utf-8"))


def keep(c):
    min_ch, min_cites = THRESHOLDS[c["topic"]]
    n, cites = len(c["channels"]), c.get("cites") or 0
    return n >= 3 or (n >= min_ch and cites >= min_cites)


sel = [c for c in rows if keep(c)]
print(f"selected {len(sel)} of {len(rows)}")
for topic in THRESHOLDS:
    print(f"  {topic:27s} {sum(1 for c in sel if c['topic'] == topic)}")

fields = "title,abstract,year,publicationDate,authors,venue,externalIds,citationCount"
meta = {}
with_ax = [c for c in sel if c.get("arxiv")]
for i in range(0, len(with_ax), 100):
    chunk = with_ax[i:i + 100]
    body = json.dumps({"ids": [f"ARXIV:{c['arxiv']}" for c in chunk]}).encode("utf-8")
    papers = json.loads(get("https://api.semanticscholar.org/graph/v1/paper/batch?fields=" + fields, body) or "[]")
    for c, p in zip(chunk, papers):
        if not p:
            continue
        meta[c["key"]] = {"source": "s2", "title": p["title"], "topic": c["topic"],
                          "authors": [a["name"] for a in p.get("authors") or []],
                          "venue": p.get("venue") or None,
                          "date": p.get("publicationDate") or str(p.get("year") or ""),
                          "cites": p.get("citationCount"), "abstract": p.get("abstract"),
                          "arxiv": c["arxiv"], "doi": (p.get("externalIds") or {}).get("DOI"),
                          "channels": sorted(c["channels"])}
    print(f"  s2 batch {i // 100 + 1}: {len(meta)} resolved", flush=True)

# Entries without an arXiv id keep what the search recorded; OpenAlex fills the rest.
sel_fields = "display_name,publication_date,publication_year,cited_by_count,authorships,abstract_inverted_index,doi"
for c in sel:
    if c["key"] in meta:
        continue
    hit = None
    if c.get("doi"):
        hit = json.loads(get(f"https://api.openalex.org/works/doi:{c['doi']}?select={sel_fields}") or "null")
    if not hit:
        res = json.loads(get("https://api.openalex.org/works?search="
                             + urllib.parse.quote(c["title"]) + f"&per-page=1&select={sel_fields}") or "{}")
        hit = (res.get("results") or [None])[0]
    inv = (hit or {}).get("abstract_inverted_index")
    abstract = None
    if inv:
        out = {}
        for word, positions in inv.items():
            for p in positions:
                out[p] = word
        abstract = " ".join(out[i] for i in sorted(out))
    meta[c["key"]] = {"source": "openalex" if hit else "search-only", "title": c["title"], "topic": c["topic"],
                      "authors": [a["author"]["display_name"] for a in (hit or {}).get("authorships") or []],
                      "venue": None, "date": (hit or {}).get("publication_date") or str(c.get("year") or ""),
                      "cites": (hit or {}).get("cited_by_count") if hit else c.get("cites"),
                      "abstract": abstract, "arxiv": None,
                      "doi": ((hit or {}).get("doi") or "").replace("https://doi.org/", "") or c.get("doi"),
                      "channels": sorted(c["channels"])}

(HERE / "concurrency-meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
(HERE / "concurrency-selected.json").write_text(json.dumps(sel, indent=1), encoding="utf-8")
no_abs = sum(1 for m in meta.values() if not m.get("abstract"))
print(f"\nresolved {len(meta)}/{len(sel)}; no abstract: {no_abs}")

# A shortlist for ingest.py. Two topics land in folders that already exist; two are new.
FOLDER = {
    "multi-agent": "multi-agent",
    "execution-parallelism": "execution-parallelism",
    "parallel-test-time-compute": "test-time-compute",
    "serving-concurrency": "serving-concurrency",
}
held = {"2306.02561", "2406.04692", "2305.05176", "2312.04511", "2503.13657", "2505.00212",
        "2606.21228", "2512.04695", "2512.04388", "2503.04412"}
for name in ("ingest-report.json", "cs329a-ingest-report.json"):
    path = HERE / name
    if path.exists():
        held |= {r["arxiv"] for r in json.loads(path.read_text(encoding="utf-8")) if r.get("status") == "ok"}
manual = HERE / "manual-stored.json"
if manual.exists():
    held |= set(json.loads(manual.read_text(encoding="utf-8")))

shortlist, already, no_id = [], [], []
for c in sel:
    m = meta.get(c["key"], {})
    if not c.get("arxiv"):
        no_id.append(m.get("title") or c["title"])
        continue
    if c["arxiv"] in held:
        already.append(m.get("title") or c["title"])
        continue
    shortlist.append({"arxiv": c["arxiv"], "folder": FOLDER[c["topic"]],
                      "title": m.get("title") or c["title"], "cites": m.get("cites") or 0,
                      "date": m.get("date") or "", "channels": sorted(c["channels"]),
                      "tier": "concurrency"})

(HERE / "concurrency-shortlist.json").write_text(json.dumps(shortlist, indent=1), encoding="utf-8")
print(f"\nto ingest: {len(shortlist)}  (already held: {len(already)}, no arXiv id: {len(no_id)})")
for folder in sorted({s["folder"] for s in shortlist}):
    print(f"  {folder:24s} {sum(1 for s in shortlist if s['folder'] == folder)}")
for t in already:
    print(f"  already held: {t[:78]}")
for t in no_id:
    print(f"  no arXiv id:  {t[:78]}")
