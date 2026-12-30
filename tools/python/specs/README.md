# tools/python/specs — checks and generators for `specs/`

Scripts that keep [`specs/`](../../../specs/) consistent. They are not the behaviour tests —
those will be written in Python's `behave` over drome's Python library — but they are the
specs' own first tests: each one fails when the specs stop agreeing with themselves.

Run them from anywhere; each finds `specs/` from its own location. They need Python 3.12 or
later, with the packages `requirements.txt` pins: `pyyaml`, `jsonschema`, `gherkin-official`,
and `behave` for the behaviour tests.

```bash
pip install -r tools/python/specs/requirements.txt
```

## Checks

Each exits 1 on failure, so it can gate a commit.

| Script | Checks |
|---|---|
| `check_specs.py` | FS and BS numbered without gaps; every FS and BS cited in any spec file exists; every requirement has a `Verify:` line and a `Scenarios:` line, in that order; no requirement is exercised by no scenario; every scenario sits inside a fenced Gherkin feature |
| `check_gherkin.py` | Every fenced Gherkin block in BEHAVIOUR-SPECS.md parses with the official parser, and lists its scenarios with their tags; every Examples column is used as a `<placeholder>` in its scenario's steps, and every placeholder has a column |
| `check_schema.py` | SCHEMA.yaml is a valid JSON Schema, and each sample manifest validates or fails as it is expected to. A new schema field gets a sample that passes and one that fails |
| `pick_suites.py` | Says which suites a push runs, and gives its verdict (area 12.4) |
| `regen_release.py` | Copies linux.yaml's suites into release.yaml |
| `check_lock.py` | A pull request from `drome-coder`, or from a `build/` branch, changes nothing under `test/`, `specs/`, `tools/` or `.gitea/` ([code/PLAN.md](/code/PLAN.md), "One account per role"). Run by `.gitea/workflows/lock.yaml` on every pull request, from `main`'s copy of the workflow |
| `check_coverage.py` | Layer 3 of [code/PLAN.md](/code/PLAN.md): reads behave's JSON report and gives each FS of each area under test passed, failed or not run. An area is under test when `test/GATE` lists it (closed) or it has a feature file (started). Fails if a scenario of a closed area did not pass, or a scenario of an area under test produced no result, or fewer than its Examples rows. Run by `.gitea/workflows/linux.yaml` |
| `check_open.py` | Every open question lives in [OPEN.md](/OPEN.md) with what would settle it; a file cites one by its `OQ-n` id; a section keeps only decided items, under "Decided in …", and points back |

## Generators

Each rewrites a file, or part of one, from the specs, so it can never disagree with them. All
are idempotent: running them on consistent specs changes nothing.

| Script | Rewrites |
|---|---|
| `regen_traces.py` | Each requirement's `Scenarios:` line in FUNCTIONAL-SPECS.md, and the coverage table in BEHAVIOUR-SPECS.md, from the scenarios' `@FS` tags |
| `regen_steps.py` | The "Steps in use" list at the end of BEHAVIOUR-SPECS.md: every distinct step wording, which is the list of step definitions the tests will need |
| `regen_features.py` | An area's feature file under `test/features/<section>/`, a byte-for-byte copy of its Gherkin block. `regen_features.py 1.1` starts an area; with no argument it rewrites the files that exist; `--check` fails if one differs from its block, and CI runs that |

A feature file exists only for an area whose test session has started ([code/PLAN.md](/code/PLAN.md),
"The sequence for one area", step 1), so `regen_features.py` with no argument never adds one.

After editing the specs, run the generators, then the checks:

```bash
python tools/python/specs/regen_traces.py
python tools/python/specs/regen_steps.py
python tools/python/specs/check_specs.py
python tools/python/specs/check_gherkin.py
python tools/python/specs/check_schema.py
python tools/python/specs/check_open.py
python tools/python/specs/regen_features.py
```

## `history/`

The single-use scripts that applied each round of edits to the specs between 2026-09-18 and
2026-09-21: splicing a drafted area in, renumbering, applying the owner's decisions, extending
the schema. They are kept as a record of how the specs were built, not to be run: each one
asserts on text that no longer exists, and most name paths in a session scratchpad that is gone.
