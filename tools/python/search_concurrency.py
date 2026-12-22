# SPDX-License-Identifier: Apache-2.0
"""Literature search on concurrency in LLM agent systems.

A second search, separate from the fusion one in search.py, prompted by OpenAI's
Navier-Stokes run: "on the order of 10,000 concurrent agents", grouped, isolated, and
cross-pollinated mid-flight. That is the largest concurrent agent run described publicly,
and its method is five paragraphs long — so the question is what the literature says about
running many agents at once.

Four topics, searched and reported separately:

  multi-agent               many agents on one problem: topology, isolation, coordination
                            overhead, how quality scales with agent count
  parallel-test-time-compute  repeated sampling, best-of-n, parallel search
  execution-parallelism     parallel tool and function calling, async agent loops, DAG
                            scheduling of agent tasks
  serving-concurrency       throughput for many concurrent sessions: batching, KV-cache
                            reuse, scheduling in the serving layer

Channels per topic: keyword search on Semantic Scholar, OpenAlex and arXiv, plus forward
citations of that topic's seed papers. Output: candidates-concurrency.json.

Note: the HTTP/cache helper here duplicates search.py's. Worth extracting into a shared
module when the pipeline is next touched.
"""
import hashlib
import json
import os
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

_WORK = os.environ.get("DROME_WORK")
HERE = Path(_WORK) if _WORK else Path(__file__).parent  # working dir: cache + JSON state
CACHE = HERE / "cache"
CACHE.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "drome-litsearch/0.1"}
PAUSE = {"api.semanticscholar.org": 3.0, "api.openalex.org": 0.3, "export.arxiv.org": 3.5}

QUERIES = {
    "multi-agent": [
        "how many LLM agents scaling number of agents",
        "multi-agent LLM communication topology",
        "coordination overhead multi-agent LLM systems",
        "large scale concurrent LLM agents",
    ],
    "parallel-test-time-compute": [
        "repeated sampling inference compute scaling language models",
        "best-of-n sampling large language models",
        "parallel search test-time compute reasoning",
        "sample and verify scaling inference",
    ],
    "execution-parallelism": [
        "parallel function calling large language models",
        "asynchronous agent execution framework LLM",
        "DAG scheduling of LLM tasks dependency graph",
        "speculative execution agent pipeline LLM",
    ],
    "serving-concurrency": [
        "LLM serving throughput concurrent requests scheduling",
        "continuous batching inference serving",
        "KV cache reuse prefix sharing serving",
        "agent workload serving system many sessions",
    ],
}

# Forward citations of these pull in each topic's neighbourhood.
SEEDS = {
    "2402.05120": "multi-agent",                 # More Agents Is All You Need
    "2503.13657": "multi-agent",                 # Why Do Multi-Agent LLM Systems Fail? (MAST)
    "2407.21787": "parallel-test-time-compute",  # Large Language Monkeys
    "2408.03314": "parallel-test-time-compute",  # Scaling LLM Test-Time Compute Optimally
    "2312.04511": "execution-parallelism",       # An LLM Compiler for Parallel Function Calling
    "2309.06180": "serving-concurrency",         # Efficient Memory Management (vLLM, PagedAttention)
}

# arXiv's all:"..." needs short phrases; the long query strings above return nothing there.
ARXIV_QUERIES = {
    "multi-agent": ["multi-agent LLM", "agent communication topology", "scaling multi-agent collaboration"],
    "parallel-test-time-compute": ["test-time compute", "repeated sampling", "best-of-n sampling"],
    "execution-parallelism": ["parallel function calling", "asynchronous agents", "agent task graph"],
    "serving-concurrency": ["LLM serving throughput", "continuous batching", "prefix caching"],
}

CONCURRENCY = re.compile(
    r"concurren|parallel|async|throughput|batch|scal(e|ing|able)|multi[- ]agent|repeated sampling"
    r"|best[- ]of[- ]n|schedul|coordinat|topolog|distribut|parallelism|simultaneous|serving",
    re.I)
SUBJECT = re.compile(r"\bllms?\b|language models?|\bgpt\b|\bagents?\b|inference|reasoning|serving", re.I)
# Other modalities and domains that use the same words for unrelated work.
EXCLUDE = re.compile(
    r"text-to-image|image generation|diffusion model|speech|audio|video|vision-language|\bvlm\b"
    r"|molecul|protein|single-cell|medical|clinical|recommendation|6G|wireless|autonomous driving"
    r"|federated|quantiz|pruning|robot", re.I)
# Serving work counts only when it is about agent or multi-session workloads, not inference at large.
SERVING_GATE = re.compile(r"agent|workflow|multi[- ]tenant|concurren|session|multi[- ]turn|tool", re.I)

failures, consecutive, down = [], {}, set()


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
print(f"Semantic Scholar API key: {'in use' if S2_KEY else 'none — public rate limit applies'}", flush=True)


def get(url, data=None):
    host = urllib.parse.urlparse(url).hostname
    bucket = host + ("/search" if "/paper/search" in url else "/batch" if "/paper/batch" in url else "")
    cached = CACHE / hashlib.sha1((url + (data.decode() if data else "")).encode()).hexdigest()
    if cached.exists():
        return cached.read_text(encoding="utf-8")
    if bucket in down:
        failures.append(("skipped, endpoint down", url))
        return None
    headers = {**UA, "Content-Type": "application/json"} if data else dict(UA)
    if host == "api.semanticscholar.org" and S2_KEY:
        headers["x-api-key"] = S2_KEY
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=60) as r:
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


def relevant(title, topic):
    if not title or EXCLUDE.search(title):
        return False
    if not (CONCURRENCY.search(title) and SUBJECT.search(title)):
        return False
    if topic == "serving-concurrency" and not SERVING_GATE.search(title):
        return False
    return True


def norm(title):
    return " ".join(re.findall(r"[a-z0-9]+", (title or "").lower()))


cands, title_index = {}, {}


def add(topic, channel, title, year=None, cites=None, arxiv=None, doi=None, via=None):
    if not relevant(title, topic):
        return
    arxiv = re.sub(r"v\d+$", "", arxiv) if arxiv else None
    doi = doi.lower().replace("https://doi.org/", "") if doi else None
    if not arxiv and doi and doi.startswith("10.48550/arxiv."):
        arxiv = doi.split("arxiv.", 1)[1]
    nt = norm(title)
    key = arxiv or title_index.get(nt) or doi or "t:" + nt
    c = cands.setdefault(key, {"key": key, "title": title, "year": year, "cites": cites, "arxiv": arxiv,
                               "doi": doi, "channels": {}, "topics": {}})
    title_index.setdefault(nt, key)
    c["channels"].setdefault(channel, [])
    if via and via not in c["channels"][channel]:
        c["channels"][channel].append(via)
    c["topics"][topic] = c["topics"].get(topic, 0) + 1
    c["year"] = c["year"] or year
    c["arxiv"] = c["arxiv"] or arxiv
    c["doi"] = c["doi"] or doi
    if cites is not None and channel != "openalex":
        c["cites"] = max(c["cites"] or 0, cites)


S2F = "title,year,citationCount,externalIds"

for topic, queries in QUERIES.items():
    for q in queries:
        page = get_json("https://api.semanticscholar.org/graph/v1/paper/search?"
                        + urllib.parse.urlencode({"query": q, "fields": S2F, "limit": 100, "year": "2020-"}))
        for p in (page or {}).get("data", []):
            ids = p.get("externalIds") or {}
            add(topic, "s2", p["title"], p.get("year"), p.get("citationCount"), ids.get("ArXiv"), ids.get("DOI"), q)

        page = get_json("https://api.openalex.org/works?"
                        + urllib.parse.urlencode({"search": q, "filter": "publication_year:>2019", "per-page": 100,
                                                  "select": "display_name,publication_year,cited_by_count,doi"}))
        for w in (page or {}).get("results", []):
            add(topic, "openalex", w["display_name"], w.get("publication_year"), None, None, w.get("doi"), q)

        print(f"[{topic}] query done: {q} -> {len(cands)} candidates so far", flush=True)

    for q in ARXIV_QUERIES[topic]:
        body = get("http://export.arxiv.org/api/query?"
                   + urllib.parse.urlencode({"search_query": f'all:"{q}"', "max_results": 100, "sortBy": "relevance"}))
        if not body:
            continue
        ns = {"a": "http://www.w3.org/2005/Atom"}
        entries = ET.fromstring(body).findall("a:entry", ns)
        for e in entries:
            add(topic, "arxiv", " ".join(e.find("a:title", ns).text.split()),
                int(e.find("a:published", ns).text[:4]), None,
                e.find("a:id", ns).text.rsplit("/abs/", 1)[-1], None, q)
        print(f"[{topic}] arxiv '{q}': {len(entries)} entries -> {len(cands)} candidates so far", flush=True)

for aid, topic in SEEDS.items():
    paper = get_json(f"https://api.semanticscholar.org/graph/v1/paper/ARXIV:{aid}?fields=paperId,title")
    if not paper:
        print(f"!! seed {aid} not resolved")
        continue
    offset = 0
    while offset is not None and offset < 5000:
        page = get_json(f"https://api.semanticscholar.org/graph/v1/paper/{paper['paperId']}/citations?"
                        + urllib.parse.urlencode({"fields": S2F, "limit": 1000, "offset": offset}))
        if not page:
            break
        for row in page.get("data", []):
            p = row.get("citingPaper") or {}
            ids = p.get("externalIds") or {}
            add(topic, "fwd", p.get("title"), p.get("year"), p.get("citationCount"),
                ids.get("ArXiv"), ids.get("DOI"), f"cites:{aid}")
        offset = page.get("next")
    print(f"[{topic}] snowball done: {aid} ({paper['title'][:50]}) -> {len(cands)} so far", flush=True)

for c in cands.values():
    c["topic"] = max(c["topics"], key=c["topics"].get)

rows = sorted(cands.values(), key=lambda c: (-len(c["channels"]), -(c["cites"] or 0)))
(HERE / "candidates-concurrency.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")

print(f"\nunion: {len(rows)}")
for ch in ("s2", "openalex", "arxiv", "fwd"):
    print(f"  {ch:9s} {sum(ch in c['channels'] for c in rows)}")
print(f"failed or skipped calls: {len(failures)}  endpoints down: {sorted(down) or 'none'}")
for topic in QUERIES:
    sel = [c for c in rows if c["topic"] == topic]
    print(f"\n## {topic} ({len(sel)}; {sum(1 for c in sel if len(c['channels']) >= 2)} found by 2+ channels)")
    for c in sel[:15]:
        print(f"  [{len(c['channels'])}] {c['cites'] or '-':>6} {c['year'] or '----'} "
              f"{c['arxiv'] or '':11s} {c['title'][:82]}")
