# SPDX-License-Identifier: Apache-2.0
"""Flatten an arXiv LaTeX source tree into one .tex file.

Inlines \\input{} / \\include{} / \\subfile{} and the import package's \\import{}{} /
\\subimport{}{} recursively (expanding simple path macros), and replaces \\bibliography{}
with the shipped .bbl when present. Drops whole-line % comments outside verbatim-like
environments. Nothing else is changed.

usage: flatten_tex.py <source_dir> <main.tex> <out.tex>
"""
import re
import sys
from pathlib import Path

INCLUDE = re.compile(r"\\(input|include|subfile)\s*\{([^}]+)\}")
# import package: \import{dir}{file}, \subimport{dir}{file} and the *from variants
IMPORT = re.compile(r"\\(sub)?(?:import|inputfrom|includefrom)\*?\s*\{([^}]*)\}\s*\{([^}]+)\}")
MACRO_DEF = re.compile(r"\\(?:(?:re)?newcommand\*?\s*\{?\\(\w+)\}?|def\s*\\(\w+))\s*\{([^{}#]*)\}")
macros: dict[str, str] = {}


def load_macros(root: Path) -> None:
    """Argument-free \\newcommand / \\def with plain values, used to expand paths in \\import."""
    for p in list(root.rglob("*.tex")) + list(root.rglob("*.sty")):
        for m in MACRO_DEF.finditer(p.read_text(encoding="utf-8", errors="replace")):
            macros.setdefault(m.group(1) or m.group(2), m.group(3).strip())


def expand(text: str) -> str:
    return re.sub(r"\\(\w+)", lambda m: macros.get(m.group(1), m.group(0)), text)
BIB = re.compile(r"\\bibliography\s*\{([^}]+)\}")
VERB_BEGIN = re.compile(r"\\begin\{(verbatim|lstlisting|minted|Verbatim|comment)\}")
VERB_END = re.compile(r"\\end\{(verbatim|lstlisting|minted|Verbatim|comment)\}")

stats = {"inlined": [], "missing": [], "bbl": None, "comments_dropped": 0}


def resolve(root: Path, base: Path, name: str) -> Path | None:
    name = name.strip()
    for cand_dir in (root, base):
        for suffix in ("", ".tex"):
            p = cand_dir / (name + suffix)
            if p.is_file():
                return p
    return None


CITE = re.compile(r"\\(?:no)?cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]+)\}")
BIB_ENTRY = re.compile(r"^@\w+\s*\{\s*([^,\s]+)\s*,", re.M)


def cited_bib(root: Path, names: str) -> str:
    """No .bbl shipped: inline the named .bib entries that the paper cites."""
    tex = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in root.rglob("*.tex"))
    keys = {k.strip() for group in CITE.findall(tex) for k in group.split(",")}
    keep_all = "*" in keys
    kept, total = [], 0
    for name in names.split(","):
        bib = resolve(root, root, name.strip() + ".bib") or resolve(root, root, name.strip())
        if bib is None:
            stats["missing"].append(name.strip() + ".bib")
            continue
        text = bib.read_text(encoding="utf-8", errors="replace")
        starts = [m.start() for m in BIB_ENTRY.finditer(text)] + [len(text)]
        for a, b in zip(starts, starts[1:]):
            total += 1
            key = BIB_ENTRY.match(text, a).group(1)
            if keep_all or key in keys:
                kept.append(text[a:b].rstrip())
        stats["bbl"] = f"{bib.relative_to(root).as_posix()} (cited {len(kept)}/{total})"
    return (f"%% ---- cited entries from .bib (no .bbl shipped): {stats['bbl']} ----\n"
            + "\n\n".join(kept))


def flatten(root: Path, path: Path, depth=0) -> str:
    out = []
    in_verb = False
    text = path.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        if in_verb:
            out.append(line)
            if VERB_END.search(line):
                in_verb = False
            continue
        if VERB_BEGIN.search(line) and not VERB_END.search(line):
            in_verb = True
            out.append(line)
            continue
        if line.lstrip().startswith("%"):
            stats["comments_dropped"] += 1
            continue

        def sub_include(m):
            target = resolve(root, path.parent, m.group(2))
            if target is None:
                stats["missing"].append(m.group(2))
                return m.group(0)
            stats["inlined"].append(str(target.relative_to(root)))
            rel = target.relative_to(root).as_posix()
            return (f"%% ---- begin {rel} ----\n"
                    + flatten(root, target, depth + 1)
                    + f"\n%% ---- end {rel} ----")

        def sub_import(m):
            directory, name = expand(m.group(2)), expand(m.group(3))
            base = path.parent if m.group(1) else root
            target = resolve(root, base / directory, name) or resolve(root, path.parent / directory, name)
            if target is None:
                stats["missing"].append(directory + name)
                return m.group(0)
            stats["inlined"].append(str(target.relative_to(root)))
            rel = target.relative_to(root).as_posix()
            return (f"%% ---- begin {rel} ----\n"
                    + flatten(root, target, depth + 1)
                    + f"\n%% ---- end {rel} ----")

        def sub_bib(m):
            bbls = sorted(root.rglob("*.bbl"))
            if not bbls:
                return m.group(0) + "\n" + cited_bib(root, m.group(1))
            stats["bbl"] = bbls[0].relative_to(root).as_posix()
            return (f"%% ---- bibliography from {stats['bbl']} ----\n"
                    + bbls[0].read_text(encoding="utf-8", errors="replace"))

        line = IMPORT.sub(sub_import, line)
        line = INCLUDE.sub(sub_include, line)
        line = BIB.sub(sub_bib, line)
        out.append(line)
    return "\n".join(out)


if __name__ == "__main__":
    root, main, dest = Path(sys.argv[1]), Path(sys.argv[1]) / sys.argv[2], Path(sys.argv[3])
    load_macros(root)
    body = flatten(root, main)
    dest.write_text(body + "\n", encoding="utf-8", newline="\n")
    print(f"{dest.name}: {len(body)//1024} KB, inlined {len(stats['inlined'])}, "
          f"missing {stats['missing'] or 'none'}, bbl {stats['bbl']}, "
          f"comment lines dropped {stats['comments_dropped']}")
