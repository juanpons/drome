# SPDX-License-Identifier: Apache-2.0
"""Copies an area's Gherkin from BEHAVIOUR-SPECS.md into test/features/, unchanged.

    python regen_features.py 1.1 [1.2 ...]   write these areas' feature files
    python regen_features.py                 rewrite the feature files that already exist
    python regen_features.py --check         fail if a feature file differs from its block

The Markdown stays the one source; a .feature file is never edited by hand (code/PLAN.md, "The
sequence for one area", step 1). An area's feature file is written when its test session starts,
so which files exist says which areas have started; check_coverage.py reads it that way.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BS = ROOT / "specs" / "BEHAVIOUR-SPECS.md"
FEATURES = ROOT / "test" / "features"


def slug(title):
    t = re.sub(r"['’]", "", title.lower())
    return re.sub(r"[^a-z0-9.]+", "-", t).strip("-")


def areas():
    """Area -> (path of its feature file, its Gherkin block), in the order of the specs."""
    md = BS.read_text(encoding="utf-8")
    out, section = {}, None
    for m in re.finditer(r"^## Section (\d+) — ([^\n]+)$|^### (\d+\.\d+) ([^\n]+)$|^```gherkin\n(.*?)^```",
                         md, re.M | re.S):
        if m.group(1):
            section = f"{m.group(1)}-{slug(m.group(2))}"
        elif m.group(3):
            area, title = m.group(3), m.group(4)
        else:
            block = m.group(5)
            first = block.split("\n", 1)[0].split()
            if f"@area-{area}" not in first:
                sys.exit(f"FAIL the block under {area} is not tagged @area-{area}")
            if area in out:
                sys.exit(f"FAIL area {area} has two Gherkin blocks")
            out[area] = (FEATURES / section / f"{area}-{slug(title)}.feature", block)
    return out


def main(args):
    known = areas()
    present = {p.resolve() for p in FEATURES.rglob("*.feature")}
    expected = {path.resolve(): (area, block) for area, (path, block) in known.items()}

    if args == ["--check"]:
        bad = [f"FAIL {p.relative_to(ROOT).as_posix()} is no area's feature file" for p in sorted(present - set(expected))]
        for p in sorted(present & set(expected)):
            area, block = expected[p]
            if p.read_bytes() != block.encode("utf-8"):
                bad.append(f"FAIL {p.relative_to(ROOT).as_posix()} differs from area {area} in BEHAVIOUR-SPECS.md")
        for m in bad:
            print(m)
        print(f"ok   {len(present)} feature files match the specs" if not bad else f"{len(bad)} failures")
        return 1 if bad else 0

    unknown = [a for a in args if a not in known]
    if unknown:
        sys.exit(f"FAIL no such area: {', '.join(unknown)}")
    chosen = args or [area for area, (path, _) in known.items() if path.resolve() in present]
    for area in chosen:
        path, block = known[area]
        if not path.parent.is_dir():
            sys.exit(f"FAIL {path.parent.relative_to(ROOT).as_posix()} does not exist")
        path.write_bytes(block.encode("utf-8"))
        print(f"wrote {path.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
