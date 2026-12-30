# drome — plan for code and tests

**Status: verified by the owner, 2026-09-23.** Created by claude-opus-5 at the owner's
direction, 2026-09-22; its seven proposals decided the same day. Read through with the owner on
2026-09-23, once the specs it rests on were reviewed: its cross-references check out, its
carried-forward items are closed, and its open questions moved to [OPEN.md](/OPEN.md).
Two of those were decided the same day: the walking skeleton (OQ-16) and where a use-case
run is recorded (OQ-15); and the Linux runner (OQ-14) was set up on 2026-09-24, in a VM.
Rests on [FUNCTIONAL-SPECS.md](/specs/FUNCTIONAL-SPECS.md), [BEHAVIOUR-SPECS.md](/specs/BEHAVIOUR-SPECS.md)
and [ARCHITECTURE.md](/specs/ARCHITECTURE.md), and on the build order of
[ALTERNATIVE-2](/intent/ALTERNATIVE-2.md).

How the reviewed specs become code, and when that code is tested: the layers of tests, where
each lives, who writes it, the sequence for one area, and what gates what.

## How this file is written

- **It adds no requirement.** Where the plan needs drome to do something — a seam, a surface —
  the requirement belongs in FUNCTIONAL-SPECS.md and is moved there.
- **Decided and proposed are kept apart**, as in ARCHITECTURE.md. What the owner has decided
  says so, with the date; what is proposed here for review is listed at the end.

## When code starts

No code is written for an area until the owner has reviewed that area's specs. Then the area is
built, tested and closed before the next one starts, in the order FUNCTIONAL-SPECS.md, "Areas",
sets: 1.1 to 1.5, then section 2, and so on to section 7. Each stage is testable before the next
exists; that is ALTERNATIVE-2's claim, and the plan exists to hold it to that.

## Test layers

| Layer | Tool | Derived from | Written by | Runs |
|---|---|---|---|---|
| **0. Spec consistency** | `tools/python/specs/check_*.py` | the specs themselves | exists | every push, Windows runner |
| **1. Component tests** | `cargo test`, and property tests for the job log, the store and claims | ARCHITECTURE.md's components | the implementing session, with the code | every edit locally; every push in CI |
| **2. Behaviour tests** | `behave`, one scenario per `@BS-n` | BEHAVIOUR-SPECS.md, mechanically | the test session, before the code | during work, by tag; every push in CI |
| **3. Coverage** | `check_coverage.py` | behave's JSON report and the `@FS` tags | — | every push in CI |
| **4. Use cases** | real models and tools | [UC1 to UC7](/intent/use-cases/README.md) | the owner, with agents | at a release; never a CI gate |

Layers 0 to 3 are deterministic: test models stream scripted responses and the clock is the
test's (ARCHITECTURE.md, "Test seams"). Real models appear only in layer 4, where a result that
varies between runs is expected.

### FS and BS are not tested separately

Settled 2026-09-22, with the layout below. There is no set of FS tests beside the BS tests:

- **Every FS is exercised by at least one scenario**, and `check_specs.py` fails otherwise. A
  requirement's test is the set of scenarios tagged `@FS-n`; it passes when all of them pass.
- **The `Verify:` line of a requirement says what passes it**; the tagged scenarios are what
  runs. That they agree is checked when the specs are reviewed, not by a second test.
- **Coverage of the FS is a report, not a folder.** Layer 3 turns each run into "FS-n:
  passed / failed / not run".

What is kept apart is the other split: tests **derived from the specs** (layer 2) and tests
**the implementer writes** (layer 1). They differ in language, author, and in when they may
change, so they live in different folders, and only the second may be changed by the session
that writes the code.

## Layout

Created 2026-09-22 (62aa58b). Empty until the first area's specs are reviewed.

```
code/                      Rust workspace: the service, the agent loop, the unit protocol,
                           the types generated from SCHEMA.yaml; and the Python client
code/unit-tests/           Rust tests across crates, and shared test utilities
test/features/<section>/   .feature files, generated from BEHAVIOUR-SPECS.md, one per area
test/steps/                behave step definitions, one module per topic
test/doubles/              test tools, test models, answerers, the test channel
test/use-cases/<UC>/       what a use case run submits, and under what assumptions (layer 4)
test/environment.py        behave hooks: the invariant check after every scenario
```

- **Unit tests in Rust sit where Cargo expects them**: inside each source file (`#[cfg(test)]`)
  and in each crate's `tests/`. `code/unit-tests/` is for what spans crates.
- **Features follow the specs, steps follow topics.** `test/features/1-one-node/` holds
  `1.1-a-call-between-two-commits.feature`, so the folder and `--tags=@area-1.1` name the same
  scenarios. Steps are grouped by topic, because one wording serves every area it appears in
  (BEHAVIOUR-SPECS.md, "One wording per step").
- **`behave test` runs everything as laid out**: behave finds `test/steps/` and
  `test/environment.py` from the folder it is given, and the features beneath it.
- **The Python client and the Rust types are both generated from SCHEMA.yaml**, so the client
  and the service cannot disagree about a field (FS-243, FS-244). The sample manifests
  `check_schema.py` uses serve as test data.

## The sequence for one area

Taking area 1.1 as the example. An area is its tag, `@area-1.1`, not a range of numbers: a
requirement added to an area later keeps the next free number, so FS-343 belongs to 1.1 though
it sits after section 7's. Everything below that speaks of "the area's requirements" means the
ones whose scenarios carry the area's tag, which is what `check_coverage.py` reads.

**0. The owner reviews the area's specs.** Approved, they are tagged (`specs-1.1-v1`). A spec
change after this goes back through the spec flow — edit, `regen_*.py`, the checks, review —
and the owner's approval of the result is a **new** tag, `specs-1.1-v2` and so on. A tag never
moves, so every approval stays on record; the newest is the one a role session works against.

**1. The feature is generated.** `regen_features.py` copies the area's Gherkin block
from BEHAVIOUR-SPECS.md into `test/features/1-one-node/` unchanged. The Markdown stays the one
source; the `.feature` file is never edited by hand.

**2. The test session writes steps and doubles, before any drome code.**

- `behave --tags=@area-1.1 --dry-run` passes: every step of the area has a definition.
- A real run fails every scenario, and fails it for the right reason — "drome not reachable" or
  "not implemented" — never an error in the step code.
- The after-scenario hook checks FS-3, FS-20 and FS-23 after every scenario of the feature, as
  BEHAVIOUR-SPECS.md, 1.1, asks.
- The test session opens a PR from `tests/1.1`; the owner reviews the step definitions and
  doubles, and merges it. From then on `test/` is locked against the implementing session (see
  "One account per role").
- **Writing the steps is where the specs are tested first.** A step that cannot be written as
  the specs say — an interface left to the code that a test must read, a scenario that cannot be
  set up or observed — makes the test session stop and ask, never invent. The owner's session
  settles it through the spec flow, the owner approves, and a new tag follows; the test session
  rebases onto it. Area 1.1 took four such rounds, `specs-1.1-v2` to `v5`, each closing a gap no
  review of the specs had found.

**3. The implementing session writes the code until the scenarios pass.** In area 1.1, BS-1
passes end to end first (see "Decided"). It runs tests at three frequencies:

| When | What runs | Takes |
|---|---|---|
| After every edit | `cargo test` for the crate in hand | seconds |
| After each meaningful change | `behave --tags=@BS-n` for the scenario in hand, then `--tags=@area-1.1` | tens of seconds to minutes |
| Before every commit | the behave suite for every area already closed, and `cargo test` for the workspace | minutes |

It commits to `build/1.1` each time a scenario turns from failing to passing, so each commit is
one step of progress. If it finds a step or a scenario wrong, it stops and says so; it does not edit
anything the lock covers: `test/`, `specs/`, `tools/`, `.gitea/`.

**4. Every push runs CI** (see below).

**5. The area is closed** when CI shows every scenario of 1.1 passing, and the coverage report
shows every requirement of the area passed — every FS whose scenarios carry `@area-1.1`,
which today is FS-1 to FS-24, FS-343, FS-378 and FS-379. The implementing session opens a PR from
`build/1.1`; the owner reviews and merges it; 1.1 is added to `test/GATE`; 1.2 starts at step 0.
**An area whose behaviour the suite cannot show** — a client skill, which a model follows (area
5.10) — also needs a run under `test/examples/`, by the owner's session on the merged build,
showing it end to end; its note is linked from the area's "As built", and the area is added to
`test/GATE` only after it. Decided by the owner, 2026-10-21 (OQ-30, 3c).
Should the implementing session find a scenario or a spec wrong, the same loop as step 2 applies:
it stops, the spec flow decides, and the tests are changed only by a test session.

## CI and the gate

Every push runs the spec checks, and the suites of what it touches: drome's for anything outside
the tools' folders, and a tool's own for its folder (FS-1001, OPEN.md, OQ-84). A release of drome
runs every suite (FS-1004). For drome, that is:

- **On the Windows runner**, as today: the spec checks — numbering and traceability,
  the Gherkin, the schema against its sample manifests, and that every open question is in
  OPEN.md.
- **On the Linux runner, the VM `drome-ci`** (see "Decided"): `cargo test` for the workspace, the whole behave suite, and
  the coverage report. drome needs containerd and namespaces, and the fence scenarios need real
  targets on the loopback, the local network and a public address (FUNCTIONAL-SPECS.md, "What
  testing section 1 needs"), so these cannot run on the Windows host.

**The gate.** `test/GATE` lists the areas that are closed. Every scenario of a listed area must
pass; one that fails blocks, whatever the push was about. Scenarios of the area being built may
fail. A push that turns a closed scenario from passing to failing is a regression, and is fixed
before anything else.

**History.** Each run's behave JSON report is kept as a Gitea Actions artifact of the run,
keyed by commit and scenario. It costs
almost nothing, and gives:

- flakiness, which matters most for the scenarios that race by design (several runners,
  FS-205; saturation, FS-310);
- the pass/fail history per requirement that the coverage report shows;
- the data a test selector would need, if the suite ever outgrows a full run on every push.

**Test runs share the test machine.** CI's runner and the role sessions' own runs use the same
machine — drome-ci, or drome-ci-2 while Pc is up — and containerd's one namespace, `drome`. So a scenario counts only what belongs to its own jobs —
execs by their container's `drome.job` label, units by its drome's instance — never what the
machine as a whole shows. Found on 2026-09-25, when run 153 on `main` counted another run's
sandbox exec against BS-2; the same scoping is what lets scenarios run in parallel.

**Every result arrives.** The coverage check fails if a scenario of a closed area, or of the
area being built, produced no result. A step file that crashed on import or a feature that lost
its tag would otherwise pass unseen.

**Selection is by tag, not by inference.** Anthropic's CI selects tests from dependencies and
history because nothing else says which tests a change touches
([Anthropic, 2026](https://claude.com/blog/agentic-coding-is-straining-ci-heres-how-we-scaled-test-impact-analysis-at-anthropic);
outside the corpus). Here the specs say it: the implementing session runs the area it is on by
tag, and CI runs all of drome's suite. The one choice CI makes is between suites, by folder, and
it is safe because drome uses no file of a tool's folder (FS-960).

## Beyond one area

- **A section closes** when all its areas are in the gate. It is then the base the next section
  builds on.
- **A release** runs the use cases with real models. They need a front door, so the first such
  run comes after section 5. A use case that fails is a finding about the intent or the specs,
  not a failed build: it goes back to the layer it points at.

## Who does what

| Step | Owner | Test session | Implementing session |
|---|---|---|---|
| 0. Specs | reviews and approves | — | — |
| 1. Features | — | generates | — |
| 2. Steps and doubles | reviews and approves | writes | — |
| 3. Code | — | — | writes code and unit tests; runs tests constantly |
| 4. CI | reads failures by email | — | fixes what it broke |
| 5. Close | reviews and approves | — | — |

A fourth party runs through every step: **the owner's own session**, which writes specs,
answers the role sessions' questions through the spec flow, and keeps the tooling. It works as
the owner and pushes to `main`; it never writes `test/` or `code/`.

The owner never needs to read the Rust line by line: the tests approved at step 2 are what judge
it. That is the verification bottleneck
([P1](/context/problems/verification-bottleneck.md)) applied to drome's own build: whoever
writes the code cannot move what it is judged by.

## Decided

### An API from the first area, growing by section

Decided by the owner, 2026-09-22.

ALTERNATIVE-2's stage 1 has "no API", but every behaviour test drives drome through the Python
client over drome's API (FS-243, FS-244). What ALTERNATIVE-2 guards against is settling the
front door early — admission rules, policies, budgets, projects — because "a submission format
is cheap to change and a runtime that loses effects is not". A way to start one node and observe
it is not that.

- **From area 1.1, the API offers what the tests need**: submit a manifest of one node, read
  the job log, read artifacts, and reach the seams.
- **Anything a manifest asks for that the built sections do not cover is refused with a
  reason**, never ignored — the rule admission already follows.
- **It grows by section**, each adding what its scenarios need; the full front door arrives
  with section 5, where ALTERNATIVE-2 puts it.
- **Specified for area 1.1 on 2026-09-24**, before its test session: ARCHITECTURE.md, "drome's
  API, from area 1.1". Each later area adds to that section before its own test session.
- **Also weighed.** A driver API for tests only, replaced at section 5: it would test sections 1
  to 4 through a surface that never ships, which is what the Python tests were chosen to avoid.
  Rust tests with `cucumber-rs` until section 5: set aside by the owner on 2026-09-21, and two
  test stacks over one Gherkin.
- **Carried forward, and done.** ALTERNATIVE-2's "no API" now reads as "no front door", reworded
  during the owner's review of intent/ on 2026-09-23.

### The unit protocol is specified before section 1's code

Decided by the owner, 2026-09-22.

ARCHITECTURE.md chooses drome's own protocol between the unit and drome ("The unit speaks
drome's own protocol; MCP stays outside the fence") and lists the protocol itself under "Open".
Section 1 cannot run without it: the loop in the unit reaches the gateway and the proxy through
it, and BS-1 already makes a call.

- **When.** After the owner has reviewed section 1's specs, and before step 1 of area 1.1 —
  so it is written against reviewed specs, and no code gives it its shape first.
- **Where.** A new part of ARCHITECTURE.md: the messages, the socket, and how drome and the
  loop it ships agree a version. Most of what it carries is already required — call ids,
  idempotency keys, a refusal with its reason, a budget that stops a call, a call that waits
  for approval — so it is mostly architecture. Anything it brings up that a test could observe
  moves to FUNCTIONAL-SPECS.md, as that file's rule says.
- **Done, 2026-09-24.** ARCHITECTURE.md, "The unit protocol". What a test could observe moved
  to FUNCTIONAL-SPECS.md as FS-374 to FS-377, with the attempt outcome `blocked` in FS-35,
  FS-38 and FS-44.
- **Also weighed.** Letting it emerge from the code of BS-1 and writing it down afterwards:
  code before spec, and every later message inherits the first one's shape. Specifying it now:
  against specs the review may still change.

### The Linux runner is a Hyper-V VM on the desktop

Decided by the owner, 2026-09-22, in WSL2; moved to a Hyper-V VM by the owner on 2026-09-24,
when setting it up showed what WSL2 shares with Windows. Set up the same day (OQ-14).

Layers 1 to 3 need Linux — containerd, namespaces, cgroups — and the fence scenarios need real
targets to try from inside a unit. The runner that exists runs jobs directly on Windows, which
is enough for the spec checks and nothing more.

- **A second Gitea runner in the VM `drome-ci`** on the desktop, labelled `linux`, runs layers 1
  to 3. The Windows runner keeps the spec checks. It runs as an unprivileged user that may use
  containerd's socket, and verifies Gitea's certificate.
- **Why not WSL2.** Root in a WSL2 distro can mount `C:` and write Windows files, whatever the
  distro's `wsl.conf` says, and the socket drome's tests need is root in the distro. Code from
  `drome-coder` could then change what judges it on disk, without going through Gitea, which is
  the one thing "One account per role" exists to prevent. A VM shares no drive with Windows; its
  only way to the host is the network, where it is `drome-coder` like anywhere else. Checked:
  root in the VM cannot mount `C:`.
- **CI runs where the code is written.** The implementing session runs its tests in the same VM,
  over SSH, as the unprivileged user `coder` (the test session as `tester`), so a failure in CI can be reproduced locally. This is where ARCHITECTURE.md puts
  drome for now ("drome runs in a VM on the desktop, for now").
- **Rebuilt from its seed.** The VM is Ubuntu 24.04's cloud image and one cloud-init file that
  holds everything else, so it can be thrown away and made again rather than repaired.
- **What it does not close.** The runner, `tester` and `coder` are in the group `containerd`,
  which is root inside the VM: code under test could change the runner there, and with it what
  later runs report. The VM keeps that away from Windows and from `main`; within the VM, the
  defences are the owner's review at every merge and rebuilding the VM from its seed whenever a
  run looks wrong.
- **A second runner, `drome-ci-2`, on Pc** (the owner, 2026-10-20). Runs had grown to about
  33 minutes, 27 of them behave. Pc (Ryzen 5 7600X) runs the same suite in about 8, with the
  same results. Pc has Windows 11 Home, so no Hyper-V: `drome-ci-2` is a WSL2 distro, built by
  `C:\Gitea\runner-pc\setup.sh` to match the seed, with no automount, no interop and no GPU
  share, so nothing of Windows is mounted. The objection above holds in part: root in it can
  still mount Pc's `C:`. But nothing that judges drome is on Pc's disk, and the owner accepted
  that an escape acts as the distro's Windows user. The owner starts and stops it by hand; while
  it is up, drome-ci's runner gives up the label `linux`, so drome's suite goes to the faster
  runner; while it is down, drome-ci's carries it, and the first step accepts either hostname.
  academia's suite runs on drome-ci always, whose runner alone carries the label `academia` (the
  owner, 2026-12-29): so the two suites run side by side while Pc is up. The role sessions follow CI: the
  aliases `drome-ci-tester` and `drome-ci-coder` reach whichever machine is in use (drome-ci-2's
  sshd listens on Pc's address, port 2222, under WSL's mirrored networking, for those two users
  only), and the owner's session switches them only while no role session works, since a
  session's checkout and build cache stay on the machine it started on.
- **It moves when drome moves.** On a Linux host on the network, only where units start and
  where detail logs live change; the runner goes with them.
- **Also weighed.** WSL2, first decided: no VM to manage, but see above. Rootless containerd in
  WSL2: the runner never holds real root, but drome would be tested under a user namespace
  unlike the root containerd ARCHITECTURE.md assumes. The NUC: native Linux with more cores and
  memory, but its model servers run all the time and memory bandwidth is already its limit, so
  tests and serving would slow each other; and it is a second environment unlike the one the
  code is written in. Both at once: two environments to keep current before there is code.

### The dangerous seams exist only in a test build

Decided by the owner, 2026-09-22.

Some scenarios need drome in states that are hard to reach for real, so drome carries controls
a test can call (ARCHITECTURE.md, "Test seams"). Four of them are powers no one should hold in
use: **crash points** (stop drome at P1 to P4), **holds** (keep an attempt, a check or a fuse
open), **the clock** (time is what the caller says, so leases expire, schedules fire and
backoff ends on demand), and **runtime profiles** (start units without an isolation feature).
In a drome in use they would be ambient authority, which drome exists to remove
([P7](/context/problems/ambient-authority.md)). Three more joined them on 2026-09-23 (AI review
of the specs): **log faults** (a job log that refuses appends), **runner control** (stop a
runner's renewals) and **host control** (make a host unavailable).

- **They are compiled only under the Cargo feature `test-seams`.** A release build does not
  contain their code, so there is nothing to switch on, misconfigure or reach.
- **The other seams stay in every build.** Rebuilding a recorded request (FS-62) and querying a
  unit's state are ordinary operations. Test tools, test models, answerers and the test channel
  are separate programs, registered like any other, so they are not in drome at all.
- **CI builds both.** The behaviour tests run on the test build; one scenario runs on the
  release build and shows every seam operation refused. That scenario closes the gap between
  the build tested and the build shipped, as far as the seams are concerned.
- **Also weighed.** One build with the seams refused unless drome is started with a flag: what
  is tested is exactly what ships, but the guarantee rests on no one starting it wrongly.
  Seams always available, as ARCHITECTURE.md reads today: contradicts P7.
- **Carried into the specs, and done.** FS-341 requires a release build to refuse every seam
  operation, with BS-253; ARCHITECTURE.md's "Test seams" table marks them as test-build
  only. Both were written before section 1 was reviewed, on 2026-09-23.

### One account per role, and the tests locked against the implementer

Decided by the owner, 2026-09-22.

An agent that writes the code and can edit the tests that judge it has an easy way out of a
scenario that will not pass. The test session and the implementing session are therefore
separate, and the second cannot change what judges it: `test/`, `specs/`, `tools/` and
`.gitea/` (see "The scripts, and what the lock covers"). Every session committing as one
git user, Gitea could not tell them apart; so each role gets its own account.

| Account | Used by | Pushes to | Merges to `main` |
|---|---|---|---|
| the owner's | the owner, and review sessions working for the owner | `main` directly | yes |
| `drome-tester` | the test session | its own branches, `tests/<area>` | no |
| `drome-coder` | the implementing session | its own branches, `build/<area>` | no |

- **`main` is protected.** Only the owner pushes or merges, and a merge needs CI to pass.
- **One tests PR and one build PR per area, each opened by its role.** At step 2,
  `drome-tester` opens a PR from `tests/1.1`; the owner reviews the steps and doubles and merges it. At step 3, `drome-coder`
  pushes to `build/1.1` as often as it likes, with CI on every push, and never touches `main`.
  At step 5 it opens one PR; the owner reviews the result — CI green, coverage complete — and
  merges it.
- **The lock is on the account.** `check_lock.py`, run by `.gitea/workflows/lock.yaml` on
  `pull_request_target` — the workflow as `main` has it, so a PR cannot edit its own judge — fails
  any PR from `drome-coder`, or from a `build/` branch, that changes `test/`, `specs/`, `tools/`
  or `.gitea/`. One pull request of `drome-coder`'s passes it: academia's release's, from
  `academia/<version>`, changing `tools/academia.pin` alone (FS-959). In a tool's folder, it locks
  what judges the tool and not its code (FS-1005). `lock / *` is a required
  check on `main` (2026-09-24), and its first real run, on PR #1, reported and passed. It does not depend on anything inside a session. Gitea's own CODEOWNERS
  and protected file patterns may do the same more tightly, once their behaviour on this
  Gitea version has been tried.
- **An early stop too.** The implementing session's Claude Code settings refuse edits to
  `test/**`, `specs/**`, `tools/**` and `.gitea/**`, so it stops before wasting work; the account lock is what holds.
- **Credentials.** Each account has its own key, held by the agent's key setup and never in a
  file an agent reads. Commits carry the role's name, so the log shows who wrote what. The same
  key opens the role's PRs (see "How a role session runs"), so no API token exists to guard.
- **Also weighed.** One PR per commit from `drome-coder`: many more merges for the owner, for
  no more assurance than CI already gives. Separate sessions bound only by instruction and
  Claude Code settings: nothing the server enforces. One session writing tests and then code:
  no guard at all.

### How a role session runs

Decided by the owner, 2026-09-24, from running the test session of area 1.1.

- **A brief per role, in `tools/claude/`**: `test-session.md` and `implement-session.md` say what
  to read, the account, the branch, what to build, when a step is done, and when to stop and ask.
  They sit under `tools/`, so the lock covers them.
- **A clone per role**, `C:\Projects\drome-tester` and `C:\Projects\drome-coder`, cloned over
  the role's SSH alias with Windows OpenSSH as git's SSH command, and committing as the role. The
  implementing session starts under `tools/claude/implementer.json`: passed with `--settings` in
  a terminal, or copied to the clone's `.claude/settings.local.json` in the Claude app.
- **The session updates its own clone first**: its brief begins by pulling `main` and the tags,
  and the line that starts it says so too, since an old clone holds an old brief. A clone with
  uncommitted or unpushed work makes it stop and ask rather than discard anything.
- **A branch from `main`, not from the tag**, once `git diff <approved tag> -- specs/` is empty:
  the specs are the approved ones, and anything fixed on `main` since, outside `specs/`, comes
  along.
- **On drome-ci as its own user**: `tester` or `coder`, with no sudo, each authorised with its
  role's key. What a role session may do beyond its brief — take the owner's session's messages
  as the owner's, accept approvals that session relays, run commands on drome-ci — is written in
  its brief's "Authorisations" section, and holds once the owner confirms it in the session's own
  chat, in the line that starts it; nothing else on that machine is the session's.
- **The role opens its own PR, with an AGit push** over its SSH key:
  `git push origin HEAD:refs/for/main -o topic=<branch> -o title=<title> -o description=<text>`,
  with `{base64}` before a description of several lines, and `-o force-push=true` to update it
  after a rebase. Gitea records the pusher as the PR's author. Confirmed on PR #2, 2026-09-24:
  author `drome-tester`, title and description as pushed, `lock` run. **The branch is pushed
  first**: an AGit push runs no push workflows, and `spec checks` and `linux` report on a PR only
  because they ran on its commit when the branch was pushed. Area 1.1's tests PR, #1, was opened
  by the owner, before this was decided.
- **`main` does not block an outdated PR**, since 2026-09-24. Gitea 1.25 does not recount an
  AGit PR's commits behind after a force-push, so PR #2 stayed "outdated" after its rebase with
  nothing left to bring in. Each PR's own commit is still gated by the required checks, and CI
  runs again on `main` after every merge; that run is where a problem from merging onto a moved
  `main` shows. Decided by the owner. The owner's session holds its own pushes to `main` while a
  role's PR is open, so a PR rarely falls behind at all.
- **The owner's session may message a role session directly**, as a cross-session message,
  once the owner has said so in the role's own chat; it relays decisions, approved tags and CI
  results, and the role still asks the owner directly for anything touching the specs, the tests
  or the lock. First used on 2026-09-24, for the fix of BS-10.
- **CI is read without a token**, from each commit's statuses, the job's log and the run's
  artifact; the briefs say how.
- **Merged with a merge commit, never a squash**, so `main`'s history keeps each role's commits
  under its own name.

### How the owner's session coordinates the role sessions

Settled in practice over areas 1.1 to 2.4, 2026-09-24 to 2026-09-27, and written here at the
owner's request so that any session, not only the one that learned it, can do it.

- **One coordinating session, named "Coding readiness check".** The role briefs name it, so a
  new coordinating session takes that name when it replaces the old one; the role sessions then
  reach it without noticing the change. A new coordinating session starts at each section
  boundary, or sooner when its context has grown long, from the written record — the specs and
  their tags, this file, the briefs, and its memory — never from a summary of the last one.
- **Per area:** review the area before step 0 and bring the owner the questions only they can
  decide, as choices with a recommendation; write the decisions and what follows from them into
  "drome's API, from area <area>"; push it "for approval"; on the owner's approval, tag
  `specs-<area>-v1`, and give the owner the role's starting line. After each merge of a build,
  wait for CI on `main`, add the area to `test/GATE`, and record the build's decisions under "As
  built in area <area>".
- **At a close that touched the agora or academia** (decided by the owner, 2026-11-24, OQ-77,
  4a): run `tools/python/clients/check_claude_code.py` on homelab against servers it starts and
  removes. It connects Claude Code, headless, to `agora serve` and to `academia serve --http
  --files`, has it list each server's tools and make one call of each mechanism of area 10.12
  (a post and a read; `corpus` from two files of the folder; a small `pretrain` on what it
  wrote, read with `view` to its end: `train` would need a base model's weights), and writes a
  note with the client's version and what each call answered, kept under
  `tools/python/clients/notes/`. It is no gate of CI: the client is not drome's. The script is written with the
  batch that builds area 10.12, whose own close also has both servers tried by hand from
  Claude Code and from Codex, with the owner.
- **Tags.** The owner approves new spec content. The coordinating session may tag a version
  whose every change since the last tag the owner has already approved — for instance to give a
  role a tag that equals `main` — and says what the tag holds.
- **Watching a role.** `SendMessage` with `notify_when_idle` and no message is a one-shot notice
  when the role next stops; subscribing to a session already idle fires at once for its last
  turn, so a repeated notice at the same time means nothing new. On a notice, read the role's
  transcript (`list_events`), its branch and CI. A role that goes idle while waiting on CI, with
  nothing set to wake it, stalls: prompt it once CI has reported.
- **Questions come as plain text.** A role writes its question, its options and its
  recommendation in its reply and ends its turn, never through a form, which a transcript does
  not show ("How to ask", in both briefs). A question the specs already answer is answered by the
  coordinating session; one that needs a decision goes to the owner, and its answer goes back as
  a message naming what was approved.
- **Messages carry authority only as the briefs' "Authorisations" say**: relaying decisions,
  approved tags and CI results, and approvals the owner gave in the coordinating session's chat.
  A permission the role's own settings refuse is never cleared by a message: the owner answers in
  the role's chat, or allows it in `tools/claude/implementer.json`.
- **One session per role at a time.** Each role has one clone and one `HEAD`, so a second test
  session switches the branch under the first. The next session of a role starts once the
  previous one has opened its PR and gone idle. A tester and a coder may run at once.
- **Reviewing a PR:** it changes only its role's paths; it sits on its approved tag; its three
  checks pass on its head; the scenarios it claims pass, and the closed areas still pass, in CI's
  log; its decisions are within the specs. Then it is the owner's to merge.
- **Archiving:** finished role sessions are archived, never deleted, all together when a section
  closes, and only those in the role clones.
- **Housekeeping:** drome-ci's disk (about 100 GB since 2026-10-05, after it filled at 61 GB and
  broke a CI run) holds the runner's cache and the coder's and tester's caches and scratch copies.
  The owner's session checks `df -h /` when it reads CI and, past 80%, asks each role to clean up
  its own home as its brief's "Authorisations" allow, after the owner has said so; the roles
  list first, remove only their own old copies and caches, and report sizes and the free space.
  The runner's cache and the VM itself are the owner's.

### `test/GATE` lists the closed areas

Decided by the owner, 2026-09-22.

The tests of an area reach `main` at step 2, before its code, so `main` holds scenarios that
fail until the area is built. CI has to tell "not built yet" from "broken", and the scenarios
cannot carry a work-in-progress tag: the feature files are the specs' Gherkin, unchanged.

- **`test/GATE` holds one area per line** (`1.1`, `1.2`, …). Every scenario of a listed area is
  a hard gate; the scenarios of an unlisted area are run and reported, and do not block.
- **The owner adds the line** when merging an area's build PR at step 5. The file is under
  `test/`, so `drome-coder` cannot close its own area; the account lock covers it.
- **Its history is the record of closure.** `git log test/GATE` says when each area closed and
  by whose merge.
- **Also weighed.** Git tags (`closed-1.1`) read by CI: no file, but less visible, and a tag can
  move without a diff. No list, with `main` always fully passing: the tests PR would wait,
  approved but unmerged, for the whole area, and the lock would have to compare against the
  tests branch rather than `main`.

### The scripts, and what the lock covers

Decided by the owner, 2026-09-22.

| Script | Does | Used at |
|---|---|---|
| `regen_features.py` | Copies each area's Gherkin from BEHAVIOUR-SPECS.md into `test/features/<section>/<area>.feature`, unchanged | step 1 |
| `check_coverage.py` | Reads behave's JSON report; gives each FS passed, failed or not run; applies `test/GATE`; fails if a scenario of a listed area, or of the area being built, produced no result | layer 3, every push |
| `pick_suites.py` | Says which suites a push runs, and gives the push its one verdict (FS-1001 to FS-1004) | every push, and a release |
| `regen_release.py` | Copies linux.yaml's suites into release.yaml, unchanged | after a change of linux.yaml |
| report upload | Keeps each run's behave report as a Gitea Actions artifact, with a long retention | every push |

- **They live in `tools/python/specs/`**, beside the spec checks.
- **The lock covers everything that judges the code**, not only the tests: `test/`, `specs/`,
  `tools/`, `.gitea/`, and this file, `code/PLAN.md`, which sits under `code/` but says how the
  code is judged (added 2026-09-24, found when area 1.1's build was reviewed). Otherwise `drome-coder` could weaken the gate without touching a
  test — skip a step in the workflow, drop an area from the coverage check.
- **Reports as artifacts** need no new credential and nothing new to run. They expire, which is
  enough for flakiness over recent runs; permanence is reopened when a test selector or a
  longer history needs it.
- **Also weighed.** Reports on a `test-history` branch: kept for ever and queryable with git,
  but CI would need a push credential of its own. A folder on the runner's host: one machine, no
  backup, no link to the run.

### BS-1 goes end to end before the rest of area 1.1

Decided by the owner, 2026-09-23 (OQ-16).

The first scenario the implementing session makes pass is BS-1: one node, one call to
`probe-reads`, its intent record before the call and its settlement record after. It passes
through every layer drome will ever have: the Rust service, a unit on containerd, the unit
protocol, the Python client, behave, and CI on the Linux runner. No other scenario of 1.1 is
started until BS-1 passes in CI.

- **Steps 0 to 2 are unchanged.** The feature is the whole area's, and the test session writes
  the steps and doubles for all of it; the skeleton is an order inside step 3, not an area of
  its own.
- **It needs only what BS-1 touches**: the job log's two records, the store's digest, and the
  invariant hook (FS-3, FS-20, FS-23) that runs after every scenario of the feature. No crash
  point, no fence and no effect class; those arrive with the scenarios that need them.
- **It fixes an order upstream.** The unit protocol is already specified before step 1; the
  Linux runner (OQ-14) must exist before step 3, since BS-1 is not passing until CI says so; it
  was set up on 2026-09-24.
- **Why.** Each layer is thinnest when BS-1 crosses it, so a mismatch between them — the
  socket, the protocol's version, the client generated from SCHEMA.yaml, the runner's
  containerd — shows up where it is cheapest to change. The cost is that every layer is touched
  before any is settled; every later scenario crosses the same layers, so none of that work is
  thrown away.
- **Also weighed.** Area 1.1 in order, letting BS-1 carry the same weight without being singled
  out: the first end-to-end signal would come whenever the order happened to reach one, and a
  layer could be built out before another showed it was the wrong shape.

### A use-case run is a fixture and a note

Decided by the owner, 2026-09-23 (OQ-15).

A use case run against drome (layer 4) produces two things, kept apart because two different
readers need them.

- **The fixture, under `test/use-cases/<UC>/`**: the manifests, the assumptions the run is made
  under — a simulated product, synthetic private data, a public substitute for a dataset, as
  [the use cases' README](/intent/use-cases/README.md) asks — and what submits them. It is kept
  per commit like the rest of `test/`, so a run can be repeated, and it is locked against the
  implementing session like the rest of `test/`.
- **The note, under `intent/use-cases/<UC>/runs/<date>.md`**: the commits of drome and of the
  fixture, the assumptions, the run's receipt and report, and what the run showed about the
  intent. It sits beside `DROME-FIT.md`, where a reader of the intent looks.
- **A run changes no intent file by itself.** What it shows is a finding for the layer it points
  at ("Beyond one area"), raised with the owner and linked from the note; `DROME-FIT.md` stays
  the reading the owner verified until the owner changes it.
- **Also weighed.** A note alone: the evidence could not be repeated. A fixture alone: CI keeps
  its history, but layer 4 never runs in CI, and the intent would have no record that it was
  tested.

### Examples are the owner's session's, under `test/examples/`

Decided by the owner, 2026-10-18. Worked examples of using drome on the homelab, the preparation
for the use cases: shared Models, Checks and Policies, one folder per example with its job
manifests and a note per run, and `FINDINGS.md`. Nothing in `intent/` mentions them. They are
written and run by the owner's session, the one exception to its never writing `test/`; no CI job
reads them, and the lock covers them as the rest of `test/`.

### Bugs, spec defects and enhancements

Decided by the owner, 2026-10-19, after the examples' first findings. What is wrong decides how it
is handled, not which files the fix touches:

| Kind | What is wrong | Gitea label | Handled |
|---|---|---|---|
| **Bug** | The code does not do what the specs say | `bug` | A tests PR with a scenario that fails, then a build PR; no spec change |
| **Spec defect** | The specs say something wrong, or miss a case their own intent plainly covers: one answer is right, nothing is weighed | `spec-defect` | The spec corrected, marked "Corrected <date>, issue #n", pushed for the owner's approval; then tag, tests PR, build PR, as an area |
| **Enhancement** | Something new, or a real choice between alternatives | `enhancement` | An OQ in [OPEN.md](/OPEN.md) first; once decided, specified and built as an area |

- **Every finding is a Gitea issue**, saying how it was found (a run, a session), how to reproduce
  it, and what the specs say. An enhancement's issue names its OQ; OPEN.md holds design questions
  only, never bugs.
- **Defects found together are fixed together**: one spec commit, one tag `specs-fixes-<n>-v1`, one
  tests PR and one build PR, each issue's regression scenario in the area it belongs to. Like any
  scenario added to a closed area, it turns `main` red until the build merges.
- **A PR names what it fixes** ("Fixes #n"), so the merge closes the issue.
- **First applied** to the first example's findings (test/examples/FINDINGS.md): the cache salt's
  system message, the token count and a server's 5xx are spec defects, fixed together; the inbox
  (OPEN.md, OQ-27) and defaults (OQ-28) are enhancements.
- **Also weighed.** Every change of the specs as an OQ, as area 1.6 was run (OQ-26): a correction
  with one right answer asked as a question, and OPEN.md filled with items nobody weighs.

### A batch that breaks `main` still lands on `main`

Decided by the owner, 2026-11-26, for section 11 (OPEN.md, OQ-79): "second thoughts, lets go into
main straight", in place of "Yes, integration branch", said the same day. drome compiles
`specs/SCHEMA.yaml` in, and section 11's schema refuses every server Tool that lists no calls,
so `main` fails nearly every area from the specs' merge until the build's.

- **The sequence for one area holds unchanged**: the specs and their tag on `main`, the tests
  PR, the build PR. `main` is red for the length of the batch, as it is from a tests PR to its
  build in any batch, only wider.
- **No fixes batch is judged on `main` meanwhile**: a defect found in that time joins the
  batch, or waits for its close.
- **A drome built from `main` in that time refuses the Tools of today**, so homelab's drome
  stays on the build it has until the batch closes.
- **Also weighed, and first chosen:** a branch of the batch's own, `batch/plugins`, into which
  the roles' PRs would merge, reaching `main` in one merge when green. It kept `main` green
  and releasable, at the cost of a second line of history and briefs that say `main`.

### Role sessions are nested sessions

Decided by the owner, 2026-12-01, for drome's and academia's batches: "i like nested sessions,
from now on we will work in this way". It began with batch `ci-time` (below).

- **The coordinating session starts each tester and coder** as a nested session, at the right
  time, in that role's clone and under that role's settings. First it checks that the clone is
  clean, that its settings are the role's, and that no other session works there. One role
  session works in a clone at a time.
- **It gives the session its opening line**, which says that it comes from the coordinating
  session and quotes the owner. It clears nothing that the role's settings or brief refuse.
- **The authorisations are still only the owner's to give, in the session's own chat** (the
  brief's "Authorisations"). As it starts a session, the coordinating session gives the owner the
  line to paste there. Until then, the session does only what needs none. Batch `ci-time` alone
  had them in its opening lines.
- **This is about starting sessions, and nothing more.** Approvals of specs, merges, closes,
  releases, pins and switches of CI stay the owner's, unless the owner says otherwise for a batch,
  as for `ci-time`. A refusal of a role's settings or of its permission check is the owner's to
  answer, in that session's chat.
- **The app starts a session only in a turn that the owner's own message began.** In a turn that
  a schedule, another session or a notification began, the coordinating session asks the owner,
  and starts it on their answer.
- **The coordinating session says who has the test machine**, one session or CI at a time. A push
  starts CI there, unless its newest commit's message has `[skip ci]`.

### Batch ci-time: the owner's session starts the roles and merges

Closed on 2026-12-01 (ARCHITECTURE.md, "As built in batch ci-time"). Decided by the owner,
2026-11-30, for batch `ci-time` alone (issue #360): "Start the CI time
batch and add the CI bug you just fount to it. For this batch you are going to create the coder
and tester sessions as nested sessions, each one on its folder. Then you take care of providing
them the opening line and creating them at the right time." And, the same day: "you will merge
the PRs if they meet your expectation".

- **The coordinating session starts each role session**, in that role's clone and under that
  role's settings, and gives it its opening line, in the owner's place. The line says so and
  quotes the owner, and gives the authorisations of the brief's "Authorisations" section.
  Nothing else in the briefs, the lock or the settings changes: what a role's own settings
  refuse is still the owner's to clear.
- **The coordinating session merges this batch's pull requests**, once its review ("Reviewing a
  PR") finds nothing to fix and `lock`, `spec checks` and `linux` pass on the head. A change of
  the specs, and the batch's close, stay the owner's.
- **No requirement or scenario is added or changed**, so the tests PR is green on its own, and
  the build PR after it. The area of this batch is the suite itself: where a brief says
  `<area>`, the branches are `tests/ci-time` and `build/ci-time`, and the steps that write a
  feature or judge an area's scenarios do not apply.
- **The coder was to start once the tests PR was merged and main's suite green,** since both
  measure times on one machine. **No tests PR landed, as the coordinating session decided on
  2026-12-01**, so the coder starts on `main`'s tests as they are, which whole suites of `main`
  that day found green, 1638 rows of 1638, twice. Why, finding by finding, is on the issue; the
  branch `tests/ci-time` is kept, unmerged, as the record.
- **The doubles' 10 s wait for a job's name stays** (`LogWatch`, `test/doubles/common.py`), since
  scenarios rely on it without saying so. Without it BS-683 would have passed with no request
  limit kept, and BS-234 failed. In a list of six scenarios read whole as safe to leave without it,
  a fresh reader found faults in drome that three could miss (BS-830, BS-844, BS-845). No list
  from runs or from reading could be shown complete.
- **Findings 2 to 4 would have saved too little to land:** by issue #360's counts and the
  logged runs, not measured, 1 to 3 minutes of a suite each or less, where two suites of `main`
  were 135 s apart. Most of finding 3's saving comes with findings 5 and 6, which keep the
  restarts it would have taken away.

## What is not settled here

Anything still open is in [OPEN.md](/OPEN.md), which holds every open question drome has, each
with what would settle it. One of them is this plan's:

- **Flaky scenarios**, how many repeats and what rate closes an area — OQ-17.
