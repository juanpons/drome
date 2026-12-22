# SPDX-License-Identifier: Apache-2.0
"""Independent literature search for the STORM pilot's research question.

Research question: ensembling, cascading and fusion of outputs from multiple LLMs.

Channels (none uses STORM or its queries):
  s2       Semantic Scholar relevance search, fixed query set below
  openalex OpenAlex search, same queries
  arxiv    arXiv API search, same queries
  fwd      forward citations of the seed papers (Semantic Scholar and OpenAlex)
  bwd      references of the seed papers (Semantic Scholar and OpenAlex)
  awesome  Awesome-LLM-Ensemble curated list (awesome-llm-ensemble.md), resolved via S2 batch
  web      general web search results, hand-recorded in web.json

Search results are filtered by title to the research question. The curated list is not
filtered: its entries were judged relevant by people. Deduplicated on arXiv id, then DOI,
then normalised title, and compared with STORM's scholarly references.

Resilience: every response is cached under cache/, so a rerun repeats no successful call.
A failed call is logged and skipped. After 3 consecutive failures a host is marked down
and its remaining calls are skipped; the report lists what was not searched.
Output: candidates.json, printed summary.
"""
import hashlib
import json
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import os
from pathlib import Path

_WORK = os.environ.get("DROME_WORK")
HERE = Path(_WORK) if _WORK else Path(__file__).parent  # working dir: cache + JSON state
CACHE = HERE / "cache"
CACHE.mkdir(exist_ok=True)
UA = {"User-Agent": "drome-litsearch/0.1"}

QUERIES = [
    "large language model ensemble",
    "LLM ensembling",
    "LLM cascade",
    "model cascade deferral large language models",
    "LLM routing",
    "generative fusion large language models",
    "mixture of agents",
    "multi-LLM collaboration",
    "knowledge fusion of large language models",
    "aggregating outputs of multiple language models",
]

# (Semantic Scholar paperId, OpenAlex work id)
SEEDS = {
    "llm-blender": ("993df7df129f8d18816877d69923d7df7b347d85", "W4385571189"),
    "moa": ("2b3ad2fdd9d2013119232ee49e6d21eb08474b74", "W4399511904"),
    "frugalgpt": ("585f8b9725f5f5e5495c3508d39f70d1c053e190", "W4376122773"),
    "deepen": ("199cbde8658dee02643f0352a62ab51657924d08", "W4415795422"),
}

# STORM's scholarly references (from storm-refs.tsv), keyed the same way as candidates.
STORM = {
    "2509.22984": "Not only a helper, but also a teacher: Interactive LLM ...",
    "2511.15714": "Majority Rules: LLM Ensemble is a Winning Approach for ...",
    "2506.04203": "Cascadia: An Efficient Cascade Serving System for Large ...",
    "2407.18370": "Trust or Escalate: LLM Judges with Provable Guarantees for ...",
    "2402.14184": "Diversity-Aware Ensembling of Language Models Based ...",
    "2410.08014": "LLM Cascade with Multi-Objective Optimal Consideration",
    "2401.10491": "Knowledge Fusion of Large Language Models",
    "2505.08253": "Evaluating LLM Metrics Through Real-World Capabilities",
    "2604.23505": "Uncertainty Propagation in LLM-Based Systems",
    "2502.18036": "Harnessing Multiple Large Language Models: A Survey on ...",
    "2503.13505": "Ensemble Learning for Large Language Models in Text ...",
    "2407.02348": "Revisiting Cascaded Ensembles for Efficient Inference",
    "2404.12715": "Ensemble Learning for Heterogeneous Large Language Models with Deep Parallel Collaboration",
    "t:cascade aware training of language models": "Cascade-Aware Training of Language Models",
    "t:benchmarking the confidence of large language models in": "Benchmarking the Confidence of Large Language Models in ...",
}

TOPIC = re.compile(
    r"ensembl|cascad|fusion|\bfus(e|ing)\b|mixture[- ]of[- ]agents|\brout(e|er|ers|ing)\b|multi[- ]?llms?\b"
    r"|multiple (large )?language models|collaborat|aggregat|\bdefer|model selection|\bcombin",
    re.I,
)
LLM = re.compile(r"\bllms?\b|language models?|\bgpt|chatgpt|\bagents?\b", re.I)
CHANNELS = ("s2", "openalex", "arxiv", "fwd", "bwd", "awesome", "web")
PAUSE = {"api.semanticscholar.org": 3.0, "api.openalex.org": 0.3, "export.arxiv.org": 3.5}

failures = []
consecutive = {}
down = set()


def s2_key():
    """The Semantic Scholar API key, or None. Never logged, never written to the repo.

    From $S2_API_KEY, else the first line of $S2_API_KEY_FILE, else of the default path
    below — a location outside the repo, so the key cannot be committed by accident.
    """
    key = os.environ.get("S2_API_KEY")
    if key:
        return key.strip()
    path = Path(os.environ.get("S2_API_KEY_FILE", r"C:\Share\drome-sources\s2-api-key.txt"))
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


S2_KEY = s2_key()
print(f"Semantic Scholar API key: {'in use' if S2_KEY else 'none — public rate limit applies'}", flush=True)


def relevant(title):
    return bool(title) and bool(TOPIC.search(title)) and bool(LLM.search(title))


def norm(title):
    return " ".join(re.findall(r"[a-z0-9]+", (title or "").lower()))


def get(url, data=None):
    """Return the response body, or None if the call failed or its host is down."""
    host = urllib.parse.urlparse(url).hostname
    # Rate limits differ per endpoint: S2 search can be throttled while citations answer.
    bucket = host + ("/search" if "/paper/search" in url else "/batch" if "/paper/batch" in url else "")
    cached = CACHE / hashlib.sha1((url + (data.decode() if data else "")).encode()).hexdigest()
    if cached.exists():
        return cached.read_text(encoding="utf-8")
    if bucket in down:
        failures.append(("skipped, endpoint down", url))
        return None
    headers = {**UA, "Content-Type": "application/json"} if data else dict(UA)
    # A key lifts Semantic Scholar's shared public rate limit; see s2_key() above.
    if host == "api.semanticscholar.org" and S2_KEY:
        headers["x-api-key"] = S2_KEY
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, data=data, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read().decode("utf-8")
            cached.write_text(body, encoding="utf-8")
            consecutive[bucket] = 0
            time.sleep(PAUSE.get(host, 1.0))
            return body
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                failures.append((f"HTTP {e.code}", url))
                return None
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(5 * 2 ** attempt + random.uniform(0, 2))
    failures.append(("gave up after retries", url))
    consecutive[bucket] = consecutive.get(bucket, 0) + 1
    if consecutive[bucket] >= 2:
        down.add(bucket)
        print(f"!! {bucket} marked down after 2 consecutive failures", flush=True)
    return None


def get_json(url, data=None):
    body = get(url, data)
    return json.loads(body) if body else None


cands = {}
title_index = {}


def add(channel, title, year=None, cites=None, arxiv=None, doi=None, via=None, force=False):
    if not title or (not force and not relevant(title)):
        return
    arxiv = re.sub(r"v\d+$", "", arxiv) if arxiv else None
    doi = doi.lower().replace("https://doi.org/", "") if doi else None
    if not arxiv and doi and doi.startswith("10.48550/arxiv."):
        arxiv = doi.split("arxiv.", 1)[1]
    nt = norm(title)
    key = arxiv or title_index.get(nt) or doi or "t:" + nt
    c = cands.setdefault(key, {"key": key, "title": title, "year": year, "cites": cites,
                               "arxiv": arxiv, "doi": doi, "channels": {}, "storm": False})
    title_index.setdefault(nt, key)
    c["channels"].setdefault(channel, [])
    if via and via not in c["channels"][channel]:
        c["channels"][channel].append(via)
    if c["title"].startswith("arXiv:") and not title.startswith("arXiv:"):
        c["title"] = title
    c["year"] = c["year"] or year
    c["arxiv"] = c["arxiv"] or arxiv
    c["doi"] = c["doi"] or doi
    if cites is not None and not (via or "").startswith("oa:") and channel != "openalex":
        c["cites"] = max(c["cites"] or 0, cites)  # S2 counts only; OpenAlex undercounts preprints


S2F = "title,year,citationCount,externalIds"
OAF = "display_name,publication_year,cited_by_count,doi"


def add_oa(channel, w, via):
    add(channel, w.get("display_name"), w.get("publication_year"), None, None, w.get("doi"), via)


# --- keyword search -----------------------------------------------------------------
for q in QUERIES:
    page = get_json("https://api.semanticscholar.org/graph/v1/paper/search?"
                    + urllib.parse.urlencode({"query": q, "fields": S2F, "limit": 100, "year": "2020-"}))
    for p in (page or {}).get("data", []):
        ids = p.get("externalIds") or {}
        add("s2", p["title"], p.get("year"), p.get("citationCount"), ids.get("ArXiv"), ids.get("DOI"), q)

    page = get_json("https://api.openalex.org/works?"
                    + urllib.parse.urlencode({"search": q, "filter": "publication_year:>2019",
                                              "per-page": 100, "select": OAF}))
    for w in (page or {}).get("results", []):
        add_oa("openalex", w, q)

    body = get("http://export.arxiv.org/api/query?"
               + urllib.parse.urlencode({"search_query": f'all:"{q}"', "max_results": 100, "sortBy": "relevance"}))
    if body:
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for e in ET.fromstring(body).findall("a:entry", ns):
            aid = e.find("a:id", ns).text.rsplit("/abs/", 1)[-1]
            add("arxiv", " ".join(e.find("a:title", ns).text.split()),
                int(e.find("a:published", ns).text[:4]), None, aid, None, q)
    print(f"query done: {q} -> {len(cands)} candidates so far", flush=True)

# --- citation snowballing -------------------------------------------------------------
for seed, (s2id, oaid) in SEEDS.items():
    for direction, channel, field in (("citations", "fwd", "citingPaper"), ("references", "bwd", "citedPaper")):
        offset = 0
        while offset is not None and offset < 9000:
            page = get_json(f"https://api.semanticscholar.org/graph/v1/paper/{s2id}/{direction}?"
                            + urllib.parse.urlencode({"fields": S2F, "limit": 1000, "offset": offset}))
            if not page:
                break
            for row in page.get("data", []):
                p = row.get(field) or {}
                ids = p.get("externalIds") or {}
                add(channel, p.get("title"), p.get("year"), p.get("citationCount"),
                    ids.get("ArXiv"), ids.get("DOI"), f"s2:{seed}")
            offset = page.get("next")

    cursor = "*"
    while cursor:
        page = get_json("https://api.openalex.org/works?"
                        + urllib.parse.urlencode({"filter": f"cites:{oaid}", "per-page": 200,
                                                  "cursor": cursor, "select": OAF}))
        if not page:
            break
        for w in page.get("results", []):
            add_oa("fwd", w, f"oa:{seed}")
        cursor = page.get("meta", {}).get("next_cursor") if page.get("results") else None

    work = get_json(f"https://api.openalex.org/works/{oaid}?select=referenced_works")
    refs = [r.rsplit("/", 1)[-1] for r in (work or {}).get("referenced_works", [])]
    for i in range(0, len(refs), 50):
        page = get_json("https://api.openalex.org/works?"
                        + urllib.parse.urlencode({"filter": "openalex:" + "|".join(refs[i:i + 50]),
                                                  "per-page": 50, "select": OAF}))
        for w in (page or {}).get("results", []):
            add_oa("bwd", w, f"oa:{seed}")
    print(f"snowball done: {seed} -> {len(cands)} candidates so far", flush=True)

# --- curated list -------------------------------------------------------------------
awesome = HERE / "awesome-llm-ensemble.md"
if awesome.exists():
    section, by_id = None, {}
    for line in awesome.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            section = line.lstrip("# ").strip()
            continue
        for aid in re.findall(r"arxiv\.org/(?:abs|pdf|html)/(\d{4}\.\d{4,5})", line):
            by_id.setdefault(aid, section)
    ids = sorted(by_id)
    resolved = 0
    for i in range(0, len(ids), 400):
        chunk = ids[i:i + 400]
        body = json.dumps({"ids": [f"ARXIV:{a}" for a in chunk]}).encode("utf-8")
        papers = get_json("https://api.semanticscholar.org/graph/v1/paper/batch?fields=" + S2F, body) or [None] * len(chunk)
        for aid, p in zip(chunk, papers):
            if p:
                resolved += 1
                add("awesome", p["title"], p.get("year"), p.get("citationCount"), aid,
                    (p.get("externalIds") or {}).get("DOI"), by_id[aid], force=True)
            else:
                add("awesome", f"arXiv:{aid}", None, None, aid, None, by_id[aid], force=True)
    print(f"awesome list: {len(ids)} arXiv papers, {resolved} resolved to titles", flush=True)

web = HERE / "web.json"
if web.exists():
    for r in json.loads(web.read_text(encoding="utf-8")):
        add("web", r["title"], r.get("year"), None, r.get("arxiv"), r.get("doi"), r.get("query"))

# --- report -------------------------------------------------------------------------
storm_found = {}
for skey, stitle in STORM.items():
    hit = cands.get(skey)
    if not hit:
        sn = norm(stitle)
        hit = next((c for c in cands.values() if norm(c["title"]).startswith(sn)), None)
    if hit:
        hit["storm"] = True
    storm_found[stitle] = sorted(hit["channels"]) if hit else None

rows = sorted(cands.values(), key=lambda c: (-len(c["channels"]), -(c["cites"] or 0)))
(HERE / "candidates.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")

print(f"\nunion: {len(rows)}")
for ch in CHANNELS:
    print(f"  {ch:9s} {sum(ch in c['channels'] for c in rows)}")
print(f"\nfailed or skipped calls: {len(failures)}  hosts down: {sorted(down) or 'none'}")
for why, url in failures[:15]:
    print(f"  {why}: {url[:130]}")
print(f"\nSTORM scholarly refs found independently: {sum(v is not None for v in storm_found.values())}/{len(STORM)}")
for t, chs in storm_found.items():
    print(f"  {'MISS' if chs is None else 'hit '} {t[:70]:70s} {'' if chs is None else ','.join(chs)}")
print("\ntop 60 by channel count, then citations:")
for c in rows[:60]:
    print(f"  [{len(c['channels'])}] {c['cites'] or '-':>5} {c['year'] or '----'} {c['arxiv'] or '':12s} "
          f"{'S ' if c['storm'] else '  '}{c['title'][:95]}")
