# SPDX-License-Identifier: Apache-2.0
"""Example 13's seed manifests: every Job manifest under test/examples/ (each YAML document of
`kind: Job`, and the manifest of each of example 12's pairs), validated against specs/SCHEMA.yaml,
made unique as data, and split by seed 13 into `seeds/` (what `academia corpus` varies into both
corpora) and `heldout/` (what the held-out repair Checks are broken from, kept out of both
corpora). ARCHITECTURE.md, "drome's API, from area 7.5", "For the example run".

    python test/examples/13-pretrain/make_seeds.py      # from the repository root
"""
import json
import random
import sys
from pathlib import Path

import jsonschema
import yaml

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
EXAMPLES = ROOT / "test" / "examples"
HELD_OUT = 10
SEED = 13


def schema():
    return yaml.safe_load((ROOT / "specs" / "SCHEMA.yaml").read_text(encoding="utf-8"))


def found():
    """(where, manifest) for every Job manifest of the examples but this one."""
    for path in sorted(EXAMPLES.rglob("*.yaml")):
        if HERE in path.parents:
            continue
        try:
            docs = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
        except yaml.YAMLError:
            continue
        for i, doc in enumerate(docs):
            if isinstance(doc, dict) and doc.get("kind") == "Job":
                yield f"{path.relative_to(ROOT)}#{i}", doc
    for path in sorted((EXAMPLES / "12-academia" / "pairs").glob("*.json")):
        messages = json.loads(path.read_text(encoding="utf-8"))["messages"]
        yield str(path.relative_to(ROOT)), yaml.safe_load(messages[-1]["content"])


def main():
    validator = jsonschema.Draft202012Validator(schema())
    kept, seen, refused = [], [], []
    for where, doc in found():
        errors = sorted(validator.iter_errors(doc), key=lambda e: list(e.path))
        if errors:
            refused.append((where, errors[0].message))
            continue
        if doc in seen:
            continue
        seen.append(doc)
        kept.append((where, doc))
    rng = random.Random(SEED)
    held = set(rng.sample(range(len(kept)), HELD_OUT))
    for name in ("seeds", "heldout"):
        d = HERE / name
        d.mkdir(exist_ok=True)
        for old in d.glob("*.yaml"):
            old.unlink()
    n = {"seeds": 0, "heldout": 0}
    for i, (where, doc) in enumerate(kept):
        name = "heldout" if i in held else "seeds"
        n[name] += 1
        text = f"# From {where}\n" + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True)
        (HERE / name / f"{n[name]:03d}.yaml").write_text(text, encoding="utf-8", newline="\n")
    print(f"{len(kept)} valid, unique Job manifests: {n['seeds']} seeds, {n['heldout']} held out; "
          f"{len(refused)} refused")
    for where, why in refused:
        print(f"  refused {where}: {why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
