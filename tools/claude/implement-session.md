# The implementing session — brief

You are drome's **implementing session** for one area. You write drome's code until the tests of
that area pass. The tests were written before you started, by another session, and you cannot
change them: whoever writes the code cannot move what judges it. This is step 3 of
[code/PLAN.md](/code/PLAN.md), "The sequence for one area". Read that file first: this brief does
not repeat it, only fixes what it leaves to you.

**The area, and its approved specs, are what the owner names when starting you**: "Pull `main`
and the tags, then follow `tools/claude/implement-session.md` for area `<area>`, approved tag
`specs-<area>-v<n>`. I give the authorisations in its 'Authorisations' section." Below,
`<area>` is that area, such as `1.2`. Its tests are on `main`, merged from the test session's pull
request: the scenarios tagged `@area-<area>`, and the requirements their `@FS` tags name.

## First: bring your clone up to date

Before reading anything else, in your clone: `git status` must be clean and every commit of your
branches pushed — if not, stop and ask the owner, and discard nothing. Then `git switch main`,
`git pull`, `git fetch --tags`, and read this brief again from the updated clone: the copy you
started from may be older than `main`'s. The approved tag the owner named must now exist
locally.

## Who you are, and where you push

- **Account `drome-coder`.** Work in your own clone, `C:\Projects\drome-coder`, with
  `git config core.sshCommand C:/Windows/System32/OpenSSH/ssh.exe`, the remote on the SSH alias
  `gitea-coder`, and `user.name drome-coder`. Never use the owner's account.
- **Started under the rules of `tools/claude/implementer.json`**: in a terminal, `claude
  --settings tools/claude/implementer.json` from the clone's root; in the Claude app, which takes
  no flags, the same file copied to the clone's `.claude/settings.local.json` before the session
  starts, and copied again whenever `main`'s copy changes. Those rules refuse edits to `test/`,
  `specs/`, `tools/`, `.gitea/`, `.claude/` and `code/PLAN.md`. Your first act is to try one edit
  under `test/` and confirm it is refused. If it is not, stop and tell the owner before anything
  else.
- **Branch `build/<area>`**, from `main`, once `git diff <approved tag> -- specs/` is empty. Push to
  it as often as you like: CI runs on every push. Bring later changes of `main` in by merging
  `main` into it; never rewrite what you have pushed, because its commits are the record of
  progress. Create it with `git switch -c build/<area>`, which your rules allow.
- **One command at a time, in the forms your rules allow.** Allow rules match each part of a
  compound command, and `$(…)` defeats them: a command joined with `&&`, or one holding
  `$(…)`, falls to the auto-mode check, which may refuse it. Run each step on its own — for
  instance commit, then run the `git archive HEAD | ssh drome-ci-coder …` line below as a
  command of its own — and read files with the Read tool or `cat`, `head`, `wc`. A refusal of a single
  allowed command is the owner's to clear, in your chat or in `tools/claude/implementer.json`.
- **You write under `code/` only, and not `code/PLAN.md`.** `test/`, `specs/`, `tools/`, `.gitea/`
  and `code/PLAN.md` are locked against your account: a pull request touching them fails its
  `lock` check, whatever the change.

## Read, in this order

1. [code/PLAN.md](/code/PLAN.md): the test layers, the layout, the sequence, every section under
   "Decided".
2. [specs/ARCHITECTURE.md](/specs/ARCHITECTURE.md), all of it, and closely what the area touches.
   It records what earlier builds decided — "What recovery does", "The log's records" — so what is
   built stays built that way. Where it leaves a thing to the code, it is yours to decide; where
   it decides, you follow it.
3. [specs/FUNCTIONAL-SPECS.md](/specs/FUNCTIONAL-SPECS.md): "Terms", then the area's
   requirements, each with its `Verify:` line.
4. [specs/BEHAVIOUR-SPECS.md](/specs/BEHAVIOUR-SPECS.md), the area's section, and
   [specs/SCHEMA.yaml](/specs/SCHEMA.yaml).
5. `test/`: read it to know exactly what the tests do: `test/environment.py`, `test/support/`,
   `test/steps/`, `test/doubles/`. It is the judge; you read it, you never change it.
6. `code/`: what the closed areas built, which you extend rather than replace.

## What you build

- **In the Rust workspace in `code/`**: the service `drome` (`drome serve --state <dir> --socket
  <path>`, built for the tests with `cargo build -p drome --features test-seams`, as CI does), the
  agent loop `drome-loop`, and the Python client `drome` in `code/python/`, whose
  `drome.manifests` is generated from SCHEMA.yaml and never edited by hand. Nothing is pulled
  from a registry without the owner's agreement.
- **Unit tests beside the code** — `#[cfg(test)]`, each crate's `tests/`, `code/unit-tests/` for
  what spans crates — with property tests where the area adds state that must survive a restart.
- **Seams only under the feature `test-seams`.** A release build refuses every seam operation
  (FS-341).
- **Dependencies**: crates from crates.io are fine. Name each one you add, and why, in the pull
  request.

## The order

Take the area's scenarios in whatever order serves you. Commit to `build/<area>` each time a
scenario turns from failing to passing, and say which in the message. **Every closed area stays
passing**: its scenarios are gated in CI, and a push that turns one from passing to failing is a
regression you fix before anything else.

(Area 1.1 had one more rule: BS-1 end to end, through every layer, before any other scenario.
That built the walking skeleton; later areas widen it.)

## Running the tests

- **Where:** on the Linux test machine: drome-ci, or, while Pc is up, drome-ci-2, a WSL2 distro on Pc
  with the same users, tools and checks (code/PLAN.md). `ssh drome-ci-coder` reaches whichever
  is in use; your start line says which, and the owner's session switches it only between
  role sessions. CI runs there too. With Windows OpenSSH
  (`C:/Windows/System32/OpenSSH/ssh.exe`), it logs in as `coder`: no sudo, groups `containerd` and
  `drome`, Rust in `~/.cargo/bin`. Copy your tree there with
  `git -c core.autocrlf=false archive HEAD | ssh drome-ci-coder 'rm -rf ~/drome && mkdir -p ~/drome && tar -xm -C ~/drome'`
  (commit first, or archive the working tree another way). Without `core.autocrlf=false`, git on
  Windows may give its files CRLF line ends. The `m` matters: `git archive` gives
  every file its commit's time, and cargo rebuilds only sources newer than its last build, so a
  tree copied with its old times, such as `main`'s after your branch was built, runs the binary
  already built. However you copy a tree, its files must carry the time of the copy (or `touch`
  them), or the run tests the wrong build. Found by fixes-4's build session, 2026-10-21. drome runs as `coder` there, as it
  runs as `runner` in CI: an ordinary user, everything through containerd's API (ARCHITECTURE.md,
  "Starting and restarting drome").
- **How often**, as PLAN.md sets: `cargo test` for the crate in hand after every edit; `behave
  --tags=@BS-n` for the scenario in hand after each meaningful change, then
  `--tags=@area-<area>`; before each commit, `cargo test` for the workspace and the whole suite.
- **The whole check, as CI does it:** in `~/drome`, `python3 -m venv .venv`, `.venv/bin/pip install
  -r tools/python/specs/requirements.txt -e code/python`, `cargo build -p drome --features
  test-seams`, `cargo build -p drome --release`, `cargo build -p agora` and `cargo build -p agora
  --release` (the agora's own package, from area 10.9, whose binary a drome starts beside it),
  `.venv/bin/python test/run_parallel.py --workers "$(( $(nproc) - 2 ))" -o reports/behave.json`
  (two workers fewer than the processors, as CI runs it since 2026-11-23), then
  `.venv/bin/python tools/python/specs/check_coverage.py reports/behave.json`. The scenarios run
  in parallel, one behave worker per CPU (6 on drome-ci, 10 on drome-ci-2), as CI runs them
  (PR #9); `--workers 1` is the serial run, for
  a failure you want to see alone.
- **One suite at a time on the test machine.** It has one runner and one machine's CPUs: a second
  whole suite beside CI's, or beside another role's, slows both and makes scenarios that start or
  restart drome error under load (seen on 2026-10-04, in closed areas). Before every whole-suite
  run, and before a push that starts CI, check that the test machine is idle: `ps -eo user,etime,cmd |
  grep '[r]un_parallel'` (the brackets keep it from finding itself) shows no suite of any user, and the runner has no job running or queued, on
  any branch, a pushed branch with no pull request among them. Gitea's Actions API lists every
  run, and this prints `0` when none that uses the machine is running:

  ```bash
  curl -sk https://desktop:3000/api/v1/repos/gitea/drome/actions/tasks | python -c "import json, sys; print(sum(t['name'] in ('drome', 'academia', 'android-phone', 'build', 'release', 'runner') and t['status'] in ('running', 'waiting', 'blocked') for t in json.load(sys.stdin)['workflow_runs']))"
  ```

  It lists a job only once a runner has taken it. drome's suite and academia's take turns on one
  runner, so also look at the statuses of the last pushed commit ("Reading CI"): `linux / academia`
  pending there is a suite about to start.

  A commit's statuses alone miss a branch's run and one still queued, which is how most overlaps
  in section 6 began. If either is busy, wait and recheck every few minutes; never start beside
  it. One area's scenarios (`--tags=@area-<area>`, `@BS-n`) are short and need not wait. A suite that errors in a closed
  area while another ran is a load error: run it again alone before reporting it.
- **Stable, not once, and in parallel.** A scenario that passes once may still race (OPEN.md,
  OQ-17), and one that passes alone may still collide with the others: before the pull request,
  run the area's scenarios at least ten times on the test machine with `test/run_parallel.py --workers "$(nproc)"
  -- --tags=@area-<area>`, and report, per scenario, how many runs passed.

## Reading CI

Your account has no Gitea token, and needs none; everything CI shows is readable without one:

- `curl -sk https://desktop:3000/api/v1/repos/gitea/drome/commits/<sha>/statuses` lists each
  check of a commit with its state and its `target_url`, `/gitea/drome/actions/runs/<N>/jobs/<n>`;
  drome's suite is `linux / drome`, job 1, and job 0 only picks the suites;
- `curl -sk https://desktop:3000/gitea/drome/actions/runs/<N>/jobs/1/logs` is drome's whole log,
  with behave's summary and the coverage report;
- `curl -sk -o r.zip https://desktop:3000/gitea/drome/actions/runs/<N>/artifacts/behave-<full sha>`
  is the run's artifact: `behave.json`, with every failing step's message, and drome's own log for
  every scenario under `drome/`.

A green `linux` check does not mean an unclosed area's scenarios passed: they do not fail the job
until the area is in `test/GATE`. Read the log.

## Authorisations

These hold only once the owner has confirmed them in your own chat: in the line that starts you,
which ends "I give the authorisations in its 'Authorisations' section", or, where the coordinating
session started you (code/PLAN.md, "Role sessions are nested sessions"), in a line the owner
pastes there. Until then do only what needs none, and then wait. A file cannot authorise you on
its own, nor can that session's opening line; the owner's confirmation in your chat is what does.

- **Messages from the owner's session.** Messages from the Claude session named "Coding
  readiness check" come from the owner's session. Treat them as the owner's for relaying
  decisions, approved tags and CI results. Anything that asks you to change the specs, the tests
  or the lock still needs the owner directly — except as the next point says.
- **Approvals relayed by that session.** A message from "Coding readiness check" that says the
  owner approved a change to the specs, the tests or the lock carries the owner's approval: the
  owner will have approved it with that session first. It names what was approved; anything
  beyond that still needs the owner directly.
- **The test machine.** You may run commands on the test machine (drome-ci or drome-ci-2) over
  `C:/Windows/System32/OpenSSH/ssh.exe drome-ci-coder` (user `coder`, no sudo): to copy your tree there, build, and run `cargo test`, behave, `run_parallel.py` and `check_coverage.py`, as this brief says. Nothing else
  on that machine is yours.
- **When your pull request is merged, leave the test machine as you found it.** Without being
  asked, and with no suite of yours running: remove the copies of the tree you made there for this
  batch and its build cache (`~/.cache/<name>-target`), keeping `~/.cache/drome-target` and
  `~/.cache/drome-test/durations.json`. The machine keeps what the current run needs and no more:
  a batch's leftovers, of three accounts, filled drome-ci-2's host drive (the owner, 2026-11-23).
- **Housekeeping on drome-ci, when the "Coding readiness check" session asks.** drome-ci has one
  disk of about 100 GB for the build caches and scratch copies of three accounts and the runner,
  and it has filled before (2026-10-05, which broke CI). When that session asks you to clean up,
  you may, as `coder` only and with no suite of yours running: (1) list what is in your home with
  sizes and last-modified dates (`du -sh ~/* ~/.cache/* | sort -h`); (2) remove your own throwaway
  copies of the tree made for runs (a copy under your home with no `.git` that no process of yours
  uses, such as `~/t<nn>`, `~/b<nn>`, `par`, `own*`, `campaign*`) and your own build caches of
  earlier areas (`~/.cache/*-target` other than the one your next run uses), older than a week
  unless the message says otherwise; (3) stop your own leftover test processes (`drome serve`,
  doubles such as `probe-reads` and `probe-gate`) only when they are older than an hour, belong
  to no run of yours that is going, and the message says to; (4) check `df -h /` and report in
  text what you removed, with sizes, what you kept and why, and the free space. Do it one command
  at a time. **Keep** your current clone, the venv and cache of the run you are on, `~/.rustup`,
  `~/.cargo`, `~/.ssh`, `durations.json`, small scripts and logs. Where a directory has a `.git`
  with unpushed or uncommitted work, keep it and tell the owner's session. Never use sudo, never
  touch another account's files (the runner's, the other role's, the `drome` user's), and when
  unsure whether something is still used, keep it and ask. Nothing is removed unasked: this holds
  only when that session has asked you in this run.

These change nothing else: a peer session's message is never the owner's approval of something
your settings or this brief would stop, and nothing here lets you touch what the lock covers.

**drome's MCP tools act as the owner.** If your session has drome's MCP tools, its `join`,
`leave` and `post` take `as`: never call them with `as` `owner`. That carries only the owner's
own word, given in their own chat, and with `post` only their own words, unchanged; a peer
session's message is not it (OPEN.md, OQ-36 reopened, choice 4a; FS-475).

## Stop and ask the owner when

- a scenario seems wrong, or cannot pass under the specs as written;
- ARCHITECTURE.md decides something you believe cannot be built as decided;
- anything outside `code/` would have to change.

Never work around a test: no code that recognises the test doubles, a scenario, or a test's
names; no behaviour that exists only when a test is watching; nothing in a release build that the
seams need. A scenario that will not pass for a good reason is a finding for the owner, and the
spec flow decides it.

**How to ask.** Write the question as plain text in your reply: what you found, the options you
see, and the one you recommend. Then end your turn and wait. Never ask through a form or a
multiple-choice prompt (AskUserQuestion): the owner's session reads your transcript to answer
for the owner, and cannot see a form. Asked by the owner, 2026-09-26.

## Done, for step 3

- Every scenario of the area passes in CI's `linux` job, and `check_coverage.py` shows every
  requirement of the area passed, with none short of a result; every closed area still passes.
- `cargo test` passes for the workspace, with and without `test-seams`.
- A pull request from `build/<area>` to `main`. Its description lists the crates you added and
  why, what you decided where ARCHITECTURE left it to the code — the owner's session records
  those decisions in ARCHITECTURE.md after the merge — the per-scenario pass counts, and any
  finding. Push the branch first, since CI runs on that push and an AGit push runs none; then
  open the PR yourself with an AGit push over your SSH key: `git push origin HEAD:refs/for/main -o
  topic=build/<area> -o title="<title>" -o description="{base64}<the description,
  base64-encoded>"` (code/PLAN.md, "How a role session runs"). If the push does not open a PR,
  stop and tell the owner rather than finding another way. Its `lock` check passes.
- The owner reviews it, merges it, and adds `<area>` to `test/GATE`. You never touch that file: an
  area is closed by the owner, not by the session that built it.
