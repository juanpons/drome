# SPDX-License-Identifier: Apache-2.0
"""Select the full-text shortlist: tier A in scope, plus named tier B papers.

Writes shortlist.json (one entry per paper, with its target folder) and prints the list.
Also fetches metadata for extras that are not in the candidate set (e.g. the one on-topic
paper only STORM found) and merges them into meta.json.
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
UA = {"User-Agent": "drome-litsearch/0.1"}

rows = {c["key"]: c for c in json.loads((HERE / "candidates-tiered.json").read_text(encoding="utf-8"))}
meta = json.loads((HERE / "meta.json").read_text(encoding="utf-8"))

# Already held in the repo: do not download again.
STORED = {"2306.02561", "2406.04692", "2305.05176", "2312.04511", "2503.13657", "2505.00212",
          "2606.21228", "2512.04695", "2512.04388", "2503.04412"}

# Tier B papers named in the shortlist proposal, and extras not in the candidate set.
NAMED_B = {"2310.12963", "2210.05528", "2404.10136", "2402.05120", "2309.15789", "2410.10347", "2502.09054"}
EXTRAS = {"2407.02348": "cascades"}  # Revisiting Cascaded Ensembles — found only by STORM

SECTIONS = [
    ("surveys", re.compile(r"\b(survey|taxonomy|systematic review)\b", re.I)),
    ("cascades", re.compile(r"cascad|deferr?al|\bdefer\b|escalat|abstention|automix", re.I)),
    ("routing", re.compile(r"\brout(e|er|ers|ing)\b|model selection|selecting the (best|right) model", re.I)),
    ("ensembling", re.compile(r"ensembl|fusion|\bfuse|blend|mixture[- ]of[- ]agents|aggregat|voting|majority|merg", re.I)),
]
# Papers that apply these techniques to a domain rather than study them. Title only:
# matching abstracts drops core papers that merely mention a domain in passing.
APPLIED = re.compile(
    r"sentiment|clinical|medical|patient|\bICU\b|mortality|e-commerce|attribute value|\bSQL\b|named entity"
    r"|imputation|code clone|watermark|moderation|aspect-based|fault localization|federated"
    r"|programming assignment|personaliz", re.I)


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


def section(m):
    """Classify by title; fall back to the abstract only when the title says nothing."""
    for name, rx in SECTIONS:
        if rx.search(m["title"]):
            return name
    for name, rx in SECTIONS:
        if rx.search(m.get("abstract") or ""):
            return name
    return None


# Fetch metadata for extras not already known.
todo = [a for a in EXTRAS if a not in meta]
if todo:
    body = json.dumps({"ids": [f"ARXIV:{a}" for a in todo]}).encode("utf-8")
    fields = "title,abstract,year,publicationDate,authors,venue,externalIds,citationCount"
    papers = json.loads(get("https://api.semanticscholar.org/graph/v1/paper/batch?fields=" + fields, body) or "[]")
    for aid, p in zip(todo, papers):
        if p:
            meta[aid] = {"source": "s2", "title": p["title"], "authors": [a["name"] for a in p.get("authors") or []],
                         "venue": p.get("venue") or None, "date": p.get("publicationDate") or str(p.get("year") or ""),
                         "cites": p.get("citationCount"), "abstract": p.get("abstract"), "arxiv": aid,
                         "doi": (p.get("externalIds") or {}).get("DOI")}
            print(f"fetched extra: {aid} | {p['title'][:70]} | {p.get('citationCount')} cites")
        else:
            print(f"extra NOT resolved: {aid}")
    (HERE / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")

picked, dropped = [], []
for key, m in meta.items():
    c = rows.get(key)
    arxiv = m.get("arxiv")
    folder = EXTRAS.get(arxiv) or section(m)
    if not folder or not arxiv:
        continue
    if arxiv in STORED:
        continue
    eligible = arxiv in EXTRAS or arxiv in NAMED_B or (c and c["tier"] == "A")
    if not eligible:
        continue
    if APPLIED.search(m["title"]):
        dropped.append((folder, m))
        continue
    picked.append({"arxiv": arxiv, "folder": folder, "title": m["title"],
                   "cites": m.get("cites") or 0, "date": m.get("date"),
                   "channels": sorted(c["channels"]) if c else ["storm-only"],
                   "tier": c["tier"] if c else "extra"})

picked.sort(key=lambda p: (p["folder"], -p["cites"]))
(HERE / "shortlist.json").write_text(json.dumps(picked, indent=1), encoding="utf-8")

print(f"\nshortlist: {len(picked)} papers to download; {len(dropped)} dropped as applied-domain\n")
for folder in ("surveys", "routing", "cascades", "ensembling"):
    items = [p for p in picked if p["folder"] == folder]
    print(f"## {folder} ({len(items)})")
    for p in items:
        print(f"  {p['cites']:>5} {p['date'][:7]} {p['arxiv']:11s} tier {p['tier']:5s} {p['title'][:88]}")
print("\ndropped as applied-domain:")
for folder, m in sorted(dropped, key=lambda d: d[0]):
    print(f"  {folder:11s} {m['title'][:88]}")
