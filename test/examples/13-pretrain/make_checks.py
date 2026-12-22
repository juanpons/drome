# SPDX-License-Identifier: Apache-2.0
"""Example 13's held-out repair Checks, from the output of job repair-corpora's node `cases` (ten
repair examples that academia corpus made from repair-heldout-seeds at seed 15): one Check of
`academia check --broken <manifest> --original <manifest>` for each, in checks.yaml, and the cases
themselves in cases.json. Before writing them it checks that they are held out: no case's original
equals, as data, any manifest of the text corpus or any original of the repair examples
(ARCHITECTURE.md, "For the example run"); a case that does is an error, and nothing is written.

    python3 make_checks.py cases.jsonl repair.jsonl text.yaml
"""
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
IMAGE = "academia:0.2.0"
SEED = "13"
ERROR = "\n\nError: "


def parts(example):
    """(break, broken, original) of one repair example."""
    m = example["messages"]
    user, original = m[1]["content"], m[2]["content"]
    at = user.rindex(ERROR)
    return example.get("break"), user[:at], original


def lines(path):
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def main(cases_path, repair_path, text_path):
    cases = [parts(ex) for ex in lines(cases_path)]
    seen = [yaml.safe_load(parts(ex)[2]) for ex in lines(repair_path)]
    seen += [d for d in yaml.safe_load_all(Path(text_path).read_text(encoding="utf-8")) if d is not None]
    clash = [i + 1 for i, (_, _, original) in enumerate(cases) if yaml.safe_load(original) in seen]
    if clash:
        print(f"cases {clash} are not held out: their originals are in a corpus", file=sys.stderr)
        return 1
    docs, record = [], []
    for i, (name, broken, original) in enumerate(cases, 1):
        check = f"repair-case-{i:02d}"
        record.append({"name": check, "break": name, "broken": broken, "original": original})
        docs.append({
            "apiVersion": "drome/v0", "kind": "Check",
            "metadata": {"name": check, "version": 1},
            "spec": {
                "runs": {"image": IMAGE, "command": ["academia", "check", "--broken", broken,
                                                     "--original", original, "--seed", SEED]},
                # The largest weights judged are Qwen3.5-4B's, a 14 GB artifact (example 12).
                "resources": {"cpus": 8, "memoryMiB": 12000, "diskMiB": 20000, "maxWaitSeconds": 3600},
            },
        })
    head = ("# Example 13's ten held-out repair Checks, made by make_checks.py from job repair-corpora's\n"
            "# node `cases`; their originals are in neither corpus. Do not edit: run the script again.\n")
    (HERE / "checks.yaml").write_text(head + yaml.safe_dump_all(docs, sort_keys=False, allow_unicode=True,
                                                                width=1 << 20), encoding="utf-8")
    (HERE / "cases.json").write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(docs)} Checks written, held out of {len(seen)} corpus manifests; breaks "
          f"{sorted(n for n, _, _ in cases)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
