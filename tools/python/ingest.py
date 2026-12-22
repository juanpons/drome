# SPDX-License-Identifier: Apache-2.0
"""Download arXiv e-prints for the shortlist and flatten them into raw/<folder>/.

Follows raw/README.md: originals (tarballs and unpacked trees) live outside the repo in
C:\\Share\\drome-sources\\multi-llm\\; only the flattened .tex lands in the repo.

arXiv asks for a delay between requests; this waits 5s and identifies itself. Downloads
are cached: an existing tarball is not fetched again. Some e-prints are PDF-only (no
LaTeX source) — those are reported and left out of the repo, for a separate decision.
"""
import gzip
import json
import re
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
import os
from pathlib import Path

_WORK = os.environ.get("DROME_WORK")
HERE = Path(_WORK) if _WORK else Path(__file__).parent  # working dir: cache + JSON state
REPO = Path(r"C:\Projects\drome")
SHARE = Path(r"C:\Share\drome-sources\multi-llm")
FLATTEN = REPO / "tools" / "python" / "flatten_tex.py"
UA = {"User-Agent": "drome-litsearch/0.1 (personal research; contact via github.com/juanpons)"}

SHARE.mkdir(parents=True, exist_ok=True)
LIST_NAME = sys.argv[1] if len(sys.argv) > 1 else "shortlist.json"
REPORT_NAME = sys.argv[2] if len(sys.argv) > 2 else "ingest-report.json"
shortlist = json.loads((HERE / LIST_NAME).read_text(encoding="utf-8"))
print(f"ingesting {len(shortlist)} papers from {LIST_NAME}", flush=True)
STOP = {"a", "an", "the", "of", "for", "and", "with", "in", "on", "to", "is", "are", "via", "how"}


def slug(title, arxiv):
    words = [w for w in re.findall(r"[a-z0-9]+", title.lower()) if w not in STOP]
    return "-".join(words[:6]) or arxiv.replace(".", "-")


def fetch(arxiv):
    tar = SHARE / f"{arxiv}.tar.gz"
    if tar.exists() and tar.stat().st_size:
        return tar, "cached"
    # /e-print/ now redirects here; the export host is arXiv's endpoint for automated access
    url = f"https://export.arxiv.org/src/{arxiv}"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                blob = r.read()
            tar.write_bytes(blob)
            time.sleep(5)
            return tar, "downloaded"
        except urllib.error.HTTPError as e:
            if e.code not in (406, 429, 500, 502, 503, 504):  # 406: seen transiently, 2026-09-22
                return None, f"HTTP {e.code}"
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(10 * (attempt + 1))
    return None, "gave up"


def unpack(tar, arxiv):
    """Return the unpacked directory, or None when the e-print is not a LaTeX archive."""
    head = tar.read_bytes()[:5]
    out = SHARE / arxiv
    if head[:4] == b"%PDF":
        return None, "pdf-only"
    out.mkdir(exist_ok=True)
    try:
        with tarfile.open(tar, "r:*") as t:
            t.extractall(out, filter="data")
        return out, "tar"
    except tarfile.ReadError:
        pass
    try:  # single gzipped .tex, not a tarball
        (out / f"{arxiv}.tex").write_bytes(gzip.decompress(tar.read_bytes()))
        return out, "gz"
    except OSError as e:
        return None, f"unpack failed: {e}"


def main_tex(root):
    cands = []
    for p in root.rglob("*.tex"):
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if "\\documentclass" in text and "\\begin{document}" in text:
            cands.append((len(text), p))
    if not cands:
        return None
    # Prefer a conventional name, else the largest candidate.
    for _, p in sorted(cands, reverse=True):
        if p.stem.lower() in ("main", "ms", "paper", "arxiv", "root", "neurips", "iclr", "acl"):
            return p
    return sorted(cands, reverse=True)[0][1]


report = []
for i, item in enumerate(shortlist, 1):
    arxiv, folder = item["arxiv"], item["folder"]
    dest_dir = REPO / "raw" / folder
    dest = dest_dir / f"{slug(item['title'], arxiv)}.tex"
    row = {"arxiv": arxiv, "folder": folder, "title": item["title"], "dest": str(dest.relative_to(REPO))}
    tar, how = fetch(arxiv)
    row["fetch"] = how
    if not tar:
        report.append(row | {"status": "FAILED"})
        print(f"[{i}/{len(shortlist)}] {arxiv} FETCH {how}", flush=True)
        continue
    row["bytes"] = tar.stat().st_size
    root, kind = unpack(tar, arxiv)
    row["unpack"] = kind
    if not root:
        report.append(row | {"status": "SKIPPED"})
        print(f"[{i}/{len(shortlist)}] {arxiv} {kind}", flush=True)
        continue
    tex = main_tex(root)
    if not tex:
        report.append(row | {"status": "SKIPPED", "unpack": kind + ", no main .tex"})
        print(f"[{i}/{len(shortlist)}] {arxiv} no main .tex", flush=True)
        continue
    dest_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run([sys.executable, str(FLATTEN), str(root), str(tex), str(dest)],
                          capture_output=True, text=True)
    if proc.returncode != 0 or not dest.exists():
        report.append(row | {"status": "FLATTEN FAILED", "error": (proc.stderr or "")[-300:]})
        print(f"[{i}/{len(shortlist)}] {arxiv} flatten failed: {(proc.stderr or '').strip()[-160:]}", flush=True)
        continue
    row |= {"status": "ok", "main_tex": str(tex.relative_to(root)), "out_bytes": dest.stat().st_size}
    report.append(row)
    print(f"[{i}/{len(shortlist)}] {arxiv} -> {row['dest']} ({row['out_bytes'] // 1024} kB, {how})", flush=True)

(HERE / REPORT_NAME).write_text(json.dumps(report, indent=1), encoding="utf-8")
ok = [r for r in report if r["status"] == "ok"]
print(f"\ningested {len(ok)}/{len(report)}; total downloaded "
      f"{sum(r.get('bytes', 0) for r in report) // (1024 * 1024)} MB")
for r in report:
    if r["status"] != "ok":
        print(f"  {r['status']:14s} {r['arxiv']} {r['title'][:70]}")
