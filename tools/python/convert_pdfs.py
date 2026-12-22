# SPDX-License-Identifier: Apache-2.0
"""Convert the three PDF-only items into raw/, both renditions.

Per raw/README.md: anydoc markdown for prose, pypdf text for code and page numbers.
Originals are copied to C:\\Share\\drome-sources\\ first, as with every other source.

  2506.12473  TagRouter        — arXiv e-print is PDF-only, no LaTeX source
  AlphaCode2  tech report      — DeepMind, not on arXiv
  AlphaEvolve                  — DeepMind, not on arXiv
"""
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(r"C:\Projects\drome")
SHARE = Path(r"C:\Share\drome-sources")
CS329A = Path(r"C:\Projects\StanfordCS329A\documents\papers")

JOBS = [
    {"src": SHARE / "multi-llm" / "2506.12473.tar.gz",  # PDF bytes despite the name
     "pdf": SHARE / "multi-llm" / "2506.12473.pdf",
     "out": REPO / "raw" / "routing" / "tagrouter-learning-route-llms-tags"},
    {"src": CS329A / "AlphaCode2 Tech Report.pdf",
     "pdf": SHARE / "cs329a" / "alphacode2-tech-report.pdf",
     "out": REPO / "raw" / "code-generation" / "alphacode2-tech-report"},
    {"src": CS329A / "AlphaEvolve.pdf",
     "pdf": SHARE / "cs329a" / "alphaevolve.pdf",
     "out": REPO / "raw" / "self-improvement" / "alphaevolve"},
]

PYPDF = """
import sys
from pypdf import PdfReader
pdf, out = sys.argv[1:3]
r = PdfReader(pdf)
with open(out, "w", encoding="utf-8", newline="\\n") as f:
    f.write("".join(f"\\n\\n===== page {i} =====\\n" + (p.extract_text() or "")
                    for i, p in enumerate(r.pages, 1)))
print(len(r.pages))
"""
helper = Path(__file__).with_name("_pypdf_extract.py")
helper.write_text(PYPDF, encoding="utf-8")

for job in JOBS:
    src, pdf, out = job["src"], job["pdf"], job["out"]
    if not src.exists():
        print(f"MISSING source: {src}")
        continue
    pdf.parent.mkdir(parents=True, exist_ok=True)
    if not pdf.exists():
        shutil.copy2(src, pdf)
    head = pdf.read_bytes()[:5]
    if head[:4] != b"%PDF":
        print(f"NOT a PDF: {pdf} (starts {head!r})")
        continue
    out.parent.mkdir(parents=True, exist_ok=True)

    md = subprocess.run(["npx", "--yes", "@firecrawl/anydoc", str(pdf), "-o", str(out) + ".md"],
                        capture_output=True, text=True, shell=True)
    txt = subprocess.run([sys.executable, str(helper), str(pdf), str(out) + ".txt"],
                         capture_output=True, text=True)
    md_ok = Path(str(out) + ".md").exists()
    txt_ok = Path(str(out) + ".txt").exists()
    print(f"{pdf.name}: md={'ok' if md_ok else 'FAILED'} "
          f"({Path(str(out) + '.md').stat().st_size // 1024 if md_ok else 0} kB), "
          f"txt={'ok' if txt_ok else 'FAILED'} "
          f"({Path(str(out) + '.txt').stat().st_size // 1024 if txt_ok else 0} kB, "
          f"{txt.stdout.strip() or '?'} pages)")
    if not md_ok:
        print("  anydoc stderr:", (md.stderr or "").strip()[-400:])
    if not txt_ok:
        print("  pypdf stderr:", (txt.stderr or "").strip()[-400:])

helper.unlink(missing_ok=True)
