# SPDX-License-Identifier: Apache-2.0
"""Fetch full reference metadata (authors, venue, date, abstract, citations) for tier A+B.

Semantic Scholar batch by arXiv id first (that endpoint answered while search was throttled),
OpenAlex as fallback for anything unresolved or without an arXiv id. Cached; rerun is cheap.
Output: meta.json keyed by candidate key.
"""
import hashlib
import json
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import os
from pathlib import Path

_WORK = os.environ.get("DROME_WORK")
HERE = Path(_WORK) if _WORK else Path(__file__).parent  # working dir: cache + JSON state
CACHE = HERE / "cache"
CACHE.mkdir(exist_ok=True)
UA = {"User-Agent": "drome-litsearch/0.1"}

rows = json.loads((HERE / "candidates-tiered.json").read_text(encoding="utf-8"))
sel = [c for c in rows if c["tier"] in ("A", "B")]
print(f"tier A+B: {len(sel)} ({sum(1 for c in sel if c.get('arxiv'))} with arXiv id)")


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
                print(f"  HTTP {e.code}: {url[:110]}")
                return None
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(5 * 2 ** attempt + random.uniform(0, 2))
    print(f"  gave up: {url[:110]}")
    return None


def get_json(url, data=None):
    body = get(url, data)
    return json.loads(body) if body else None


def unabstract(inv):
    """OpenAlex stores abstracts as an inverted index."""
    if not inv:
        return None
    out = {}
    for word, positions in inv.items():
        for p in positions:
            out[p] = word
    return " ".join(out[i] for i in sorted(out))


meta = {}
S2F = "title,abstract,year,publicationDate,authors,venue,publicationVenue,journal,externalIds,citationCount,openAccessPdf"

with_ax = [c for c in sel if c.get("arxiv")]
for i in range(0, len(with_ax), 100):
    chunk = with_ax[i:i + 100]
    body = json.dumps({"ids": [f"ARXIV:{c['arxiv']}" for c in chunk]}).encode("utf-8")
    papers = get_json("https://api.semanticscholar.org/graph/v1/paper/batch?fields=" + S2F, body) or [None] * len(chunk)
    for c, p in zip(chunk, papers):
        if not p:
            continue
        venue = p.get("venue") or (p.get("publicationVenue") or {}).get("name") or (p.get("journal") or {}).get("name")
        meta[c["key"]] = {
            "source": "s2",
            "title": p.get("title") or c["title"],
            "authors": [a["name"] for a in p.get("authors") or []],
            "venue": venue or None,
            "date": p.get("publicationDate") or (str(p["year"]) if p.get("year") else None),
            "cites": p.get("citationCount"),
            "abstract": p.get("abstract"),
            "arxiv": c["arxiv"],
            "doi": (p.get("externalIds") or {}).get("DOI") or c.get("doi"),
        }
    print(f"s2 batch {i // 100 + 1}: {len(meta)} resolved", flush=True)

# OpenAlex fallback: no arXiv id, or S2 gave nothing / no abstract.
for c in sel:
    m = meta.get(c["key"])
    if m and m.get("abstract") and m.get("authors"):
        continue
    sel_fields = "id,doi,title,display_name,publication_date,publication_year,cited_by_count,authorships,primary_location,abstract_inverted_index"
    if c.get("arxiv"):
        url = f"https://api.openalex.org/works/doi:10.48550/arXiv.{c['arxiv']}?select={sel_fields}"
    elif c.get("doi"):
        url = f"https://api.openalex.org/works/doi:{urllib.parse.quote(c['doi'])}?select={sel_fields}"
    else:
        url = ("https://api.openalex.org/works?"
               + urllib.parse.urlencode({"search": c["title"], "per-page": 1, "select": sel_fields}))
    w = get_json(url)
    if w and "results" in w:
        w = w["results"][0] if w["results"] else None
    if not w:
        continue
    loc = (w.get("primary_location") or {}).get("source") or {}
    filled = {
        "source": "openalex" if not m else m["source"] + "+openalex",
        "title": (m or {}).get("title") or w.get("display_name") or c["title"],
        "authors": (m or {}).get("authors") or [a["author"]["display_name"] for a in w.get("authorships") or []],
        "venue": (m or {}).get("venue") or loc.get("display_name"),
        "date": (m or {}).get("date") or w.get("publication_date") or str(w.get("publication_year") or ""),
        "cites": (m or {}).get("cites") if (m or {}).get("cites") is not None else w.get("cited_by_count"),
        "abstract": (m or {}).get("abstract") or unabstract(w.get("abstract_inverted_index")),
        "arxiv": c.get("arxiv"),
        "doi": (m or {}).get("doi") or (w.get("doi") or "").replace("https://doi.org/", "") or None,
    }
    meta[c["key"]] = filled

missing = [c["key"] for c in sel if c["key"] not in meta]
no_abs = [k for k, m in meta.items() if not m.get("abstract")]
no_auth = [k for k, m in meta.items() if not m.get("authors")]
print(f"\nresolved {len(meta)}/{len(sel)}; missing entirely: {len(missing)}; "
      f"no abstract: {len(no_abs)}; no authors: {len(no_auth)}")
for k in missing[:10]:
    print("  missing:", k)
for k in no_abs[:10]:
    print("  no abstract:", k, meta[k]["title"][:70])

(HERE / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
