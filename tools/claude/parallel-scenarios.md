# Parallel scenarios — brief

A one-off job for a **test session**, outside the sequence of areas. The behaviour suite runs its
scenarios one after another, and each mostly waits — for drome to start, a unit to be created, a
restart to recover — so a full run takes about two minutes while drome-ci's four CPUs sit mostly
idle, and a stability loop of thirty runs takes an hour. This job runs the scenarios in parallel,
with the same results. Asked for by the owner, 2026-09-25.

Start it with: "Pull `main` and the tags, then follow `tools/claude/parallel-scenarios.md`."

## First: bring your clone up to date

As in `test-session.md`: `git status` clean and nothing unpushed, or stop and ask; then
`git switch main`, `git pull`, `git fetch --tags`, and read this brief again from the updated
clone.

## Who you are, and where you push

- **Account `drome-tester`**, in `C:\Projects\drome-tester`, as `test-session.md` sets up.
- **Branch `tests/parallel`**, from `main`. One pull request at the end, opened by you with an AGit
  push, the branch pushed first.
- **You write only under `test/`.** CI's workflow (`.gitea/workflows/linux.yaml`) is the owner's:
  say in your pull request exactly how CI should call what you build, and the owner's session makes
  that change after the merge.
- **No scenario, step wording or double's behaviour changes meaning.** What a scenario checks, and
  whether it passes, must be the same run in parallel as run alone. `test/GATE` is the owner's.

## Read first

[code/PLAN.md](/code/PLAN.md) ("Test layers", "CI and the gate"), `test-session.md`, and all of
`test/`: `environment.py`, `support/`, `doubles/`, `steps/`.

## 1. Find what scenarios share

Before writing any runner, list everything two scenarios running at the same time could share or
collide on, and what you do about each. At least:

- **drome itself**: each scenario already starts its own drome, over its own state directory and
  socket; check nothing else of drome's is fixed (paths, the attempt directories, `drome.instance`).
- **containerd**: one namespace, `drome`, for every scenario. Two scenarios importing the same test
  image at once; the sandbox image's tag; a runtime-profile seam, which is per drome; the
  containerd event watcher, which must count only its own scenario's execs, never another's.
- **The doubles**: every port a double or a test network service listens on must be one the
  system chose, never a fixed one; the loopback and local-network services BS-30 tries.
- **Files**: temporary directories, images built on the fly (`unit.c`'s static client, program
  images), `reports/`, drome's per-scenario logs.
- **Users and the machine**: `outsider` (BS-310), the socket permissions checks, anything that reads
  a host-wide count.
- **Timing**: steps that wait a fixed time, which more load could push past, and waits of "nothing
  happened for N seconds", which parallel load could make lie.

Fix what needs fixing inside `test/`, each fix on its own commit. If something can only be fixed
outside `test/`, in drome or in the specs, stop and tell the owner.

## 2. The runner

- **`test/run_parallel.py`** (or a name you choose), run from the repository root like `behave`:
  it splits the suite's scenarios, outline rows included, across `--workers N` behave processes,
  and writes **one** `reports/behave.json` holding every scenario exactly once, in the form
  `check_coverage.py` reads today. Anything that is not a clean result — a worker that crashed, a
  scenario run twice or not at all — fails the runner, never disappears.
- **Balance by duration**: order scenarios longest first, from the durations in a previous report
  if one is given, so one slow shard does not decide the run's length.
- **`--workers 1` is today's serial run**, and the default is 4, the VM's CPUs.
- **drome's log per scenario** stays under `reports/drome/`, as `environment.py` keeps it now.
- Standard library only, as the doubles are.

## 3. Show it

On drome-ci, as `tester`, with drome built from `main`:

- **The same results**: ten full parallel runs and ten serial runs. Every scenario's result is the
  same in each (today: area 1.1 passing, area 1.2 "being built", the gate holding), and
  `check_coverage.py` says the same of both.
- **Timing**: a full run's wall time with 1, 2, 4 and 6 workers.
- **Under pressure**: the scenarios that race by design or wait on time — the crash and restart
  scenarios (BS-2 to BS-11), BS-26, BS-30, BS-310 — twenty parallel runs each, alongside the rest,
  with their pass counts.

## Done

A pull request from `tests/parallel` whose description lists what scenarios shared and how each
was fixed, the figures of section 3, and the exact command CI should run in place of today's
`behave test -f json -o reports/behave.json -f progress`. Its `lock` check passes; `linux` is
unchanged until the owner's session changes the workflow after the merge.

## Stop and ask the owner when

- something shared can only be fixed in drome or in the specs;
- a scenario passes alone but not in parallel for a reason that is not the test's;
- anything outside `test/` would have to change.

Reading CI and the "Authorisations" section work as in `test-session.md`.
