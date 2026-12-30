# The implementing session — brief

android-phone is the folder `tools/android-phone/` of drome's repository. **Paths here are from that
folder**; one that starts with `/` is from the repository's root. You start at the root of your
clone: go to the folder with `cd tools/android-phone`, a command of its own, before running what
this brief gives.

You are android-phone's **implementing session** for one batch. You write android-phone's code until the
tests of that batch pass. The tests were written before you started, by another session, and you
cannot change them: whoever writes the code cannot move what judges it. This is step 2 of
[METHOD.md](/tools/android-phone/METHOD.md), "The sequence for a batch". Read that file first: this brief does not
repeat it.

**The batch, and its approved specs, are what the line that starts you names**, the owner's or, for
a nested session, the coordinating session's (METHOD.md, "The sequence for a batch"): "Pull `main`
and the tags, then follow `tools/android-phone/tools/claude/implement-session.md` for batch
`<batch>`, approved tag `android-phone-specs-v<n>`, scenarios `BS-<a>` to `BS-<b>`. The coordinating
session is `<its name>`. I give the authorisations in its 'Authorisations' section."

## First: bring your clone up to date

In your clone, `git status` must be clean and every commit of your branches pushed; if not, stop
and ask the owner, and discard nothing. Then `git switch main`, `git pull`, `git fetch --tags`,
and read this brief again from the updated clone. The approved tag must now exist locally.

## Who you are, and where you push

- **Account `drome-coder`**, and its clone `C:\Projects\drome-coder`, the same as drome's
  implementing sessions use: one session at a time works there, drome's or a tool's. It has `git
  config core.sshCommand C:/Windows/System32/OpenSSH/ssh.exe`, the remote on the SSH alias
  `gitea-coder`, and `user.name drome-coder`. Never use the owner's account.
- **Started under the rules of `tools/claude/implementer.json`**, copied to the clone's
  `.claude/settings.local.json` before the session starts, in place of drome's own. They refuse
  edits to `test/`, `specs/`, `tools/`, `METHOD.md`, `DESIGN.md` and `OPEN.md` here, to drome's
  folders and to the other tools'. Your first act is to try one edit under `test/` here and confirm
  it is refused. If it is not, or if an edit of the code is, stop and tell the owner.
- **Branch `build/android-phone-<batch>`**, from `main`, once `git diff <approved tag> -- specs/`,
  run in `tools/android-phone`, is empty. Push as often as you like; bring `main` in by merging, and
  never rewrite what you pushed.
- **You write `core/`, `app/` and the Gradle files beside them**, and nothing the lock covers: a
  pull request touching `test/`, `specs/`, `tools/`, `METHOD.md`, `DESIGN.md` or `OPEN.md` here, or
  drome's `/test/`, `/specs/`, `/.gitea/` or its own part of `/tools/`, fails its `lock` check
  (drome's FS-1005). The check lets drome's `/code/` and another tool's code through; they are not
  yours all the same.

## Read, in this order

1. [METHOD.md](/tools/android-phone/METHOD.md) and [DESIGN.md](/tools/android-phone/DESIGN.md), all of both. Where DESIGN.md decides, you
   follow it; where it leaves a thing to the code, it is yours, and you say what you chose in
   your pull request, for "As built".
2. [specs/FUNCTIONAL-SPECS.md](/tools/android-phone/specs/FUNCTIONAL-SPECS.md), all of it, and
   [specs/BEHAVIOUR-SPECS.md](/tools/android-phone/specs/BEHAVIOUR-SPECS.md).
3. drome's tool specification, [/specs/TOOLS.md](/specs/TOOLS.md), every rule from T-1 to T-12 and
   T-14; and the agora, `/code/crates/agora/src/server.rs`, as a model of a server that keeps them:
   both revisions, tasks, results and refusals. android-phone is written in Kotlin and shares no
   code with it.
4. `test/`: `environment.py`, the steps and the doubles. It is the judge; you read it, you never
   change it.

## What you build

- **`core/`, Kotlin on the plain JVM**: the service of part 1 and its command line, `android-phone`
  (`./gradlew :core:installDist` gives `core/build/install/android-phone/bin/android-phone`). No Android
  class is used in it: the app will put the same code behind its screens.
- **What only a device or only a desktop can do sits behind an interface of `core/`**: scaling a
  photo is the first (`javax.imageio` here, Android's own in the app).
- **`app/`, the Android app, is part 2's**: see "The app" below.
- **Your own tests beside the code**, run by `./gradlew test`.
- **Dependencies come from Maven Central and Google's Maven, through Gradle, each at a fixed
  version**, and are few: say each one, and why, in your pull request. Check before the first
  line whether the MCP Kotlin SDK speaks the revision 2026-07-28 with no handshake; if it does
  not, the protocol is written by hand, as the agora's is, and you say so.
- **No secret in the state directory** (FS-2): a token is kept as its SHA-256.

## The app

For a batch of part 2. Its scenarios (BS-19 to BS-31) are procedures a person does with the
phone: no step of `test/` runs them, and you cannot reach the phone. What you are held to is
below; the run on the phone is the coordinating session's, after your pull request is green.

- **`app/` is a Gradle module beside `core/`**, in Kotlin, and puts `core/`'s service behind its
  screens: the same `Service`, `Store` and `Http`, with Android's own `Sql` and `Pictures`
  (`Seams.kt`). Nothing of the protocol is written twice. Where `core/` must change for the app
  to use it, change it, and part 1's scenarios still pass.
- **The lowest Android is 13 (API 33)**, the test phone's (DESIGN.md, "The test phone"): an
  OPPO on ColorOS, arm64. Speech is Android's on-device recogniser, in English, and reading
  aloud is Android's text-to-speech; neither sends sound off the phone.
- **The SDK is on the test machine at `/opt/android-sdk`** (`export
  ANDROID_HOME=/opt/android-sdk`): Google's command-line tools 23.0, whose terms the owner
  accepted (2026-11-25). That version records no licence files, so a build may refuse to fetch
  the platform and the build tools it names: if it does, install them yourself with
  `/opt/android-sdk/cmdline-tools/latest/bin/android sdk install "<package>"` (you and CI can
  both write there), and say in your pull request which packages the build needs, so that a
  rebuilt machine can be given them. If that fails too, stop and ask.
- **`./gradlew :app:assembleDebug` gives the debug APK**, which CI builds and keeps. `./gradlew
  test` runs the app's own tests with the core's, on the JVM: there is no emulator and no
  device, so no instrumented test.
- **Your own tests go under `src/unit/`**, as the core's do.
- **Each dependency is said, with why**, as for the core: from Maven Central and Google's
  Maven, at a fixed version, and few. No Google Play services, no analytics, nothing that
  reaches a server of its own.
- **Each permission the manifest asks for is said, with the requirement that needs it.** The
  app asks for one only when the person first does what needs it (FS-29).
- **Say what could not be tried.** For each scenario of the batch, your pull request says what
  your own tests cover and what only the phone can show, so the run knows where to look
  hardest.
- **Done, for a batch of part 2**: the APK builds in CI, `./gradlew test` passes, every closed
  scenario of part 1 still passes against `core/`, and the pull request is open. The batch's
  scenarios pass or fail at the run on the phone, not before.

## Running the tests

On the test machine, `drome-ci`, over `C:/Windows/System32/OpenSSH/ssh.exe panorama-ci-coder` (user
`coder`, no sudo; the alias keeps the tool's old name, and always names `drome-ci`, and
`drome-ci-coder` is drome's, not yours to use): copy the folder alone, as CI does, under
`~/android-phone/` (`git -c core.autocrlf=false archive HEAD:tools/android-phone |
C:/Windows/System32/OpenSSH/ssh.exe panorama-ci-coder "mkdir -p ~/android-phone/b && tar -xm -C
~/android-phone/b"`, from the clone's root), build, then `behave test --tags=@BS-<n>` for the
scenario in hand and the whole of `behave test` before each push, with `python
tools/specs/check_coverage.py` on its report. The machine is drome's too: before a whole-suite run,
check that no other suite runs there (`ps -eo user,etime,cmd | grep -E
"[b]ehave|[r]un_parallel|[b]uild.py"`), and wait if one does. Java is OpenJDK 21 (`java -version`).
Python's packages go into an environment of your own, from the pinned list: `python3 -m venv
~/android-phone/venv`, then `~/android-phone/venv/bin/pip install -r tools/specs/requirements.txt`.
If Java or `DROME_BIN` is missing there, or a package will not install, stop and ask: the machine is
the coordinating session's to change. Remove your copies when your pull request is merged.

## Done

- Every scenario of the batch passes, and every closed one still does; `check_coverage.py` says
  the gate holds.
- BS-1 passes with the drome the repository pins: on the test machine, `export
  DROME_BIN=$(python3 tools/specs/drome_bin.py)`, which fails if the binary there is not the one
  `tools/drome.pin` records.
- `./gradlew test` passes.
- One pull request from `build/android-phone-<batch>` to `main`, opened with an AGit push as
  METHOD.md's roles do (`git push origin HEAD:refs/for/main -o topic=build/android-phone-<batch> -o
  title="<title>" -o description="{base64}<the description, base64-encoded>"`, the branch pushed
  first), whose description says what was built, each dependency, and every place where the code
  decided what the specs left open.

## Reading CI

Your push runs the job `linux / android-phone`, not drome's suite, while it changes this folder
alone. A commit whose message holds the marker `[skip ci]`, even quoted, starts nothing: never write
it. What CI shows needs no token:

- `curl -sk https://desktop:3000/api/v1/repos/gitea/drome/commits/<sha>/statuses` lists each check
  with its state and its `target_url`, `/gitea/drome/actions/runs/<N>/jobs/<n>`; android-phone's is
  job 3;
- `curl -sk https://desktop:3000/gitea/drome/actions/runs/<N>/jobs/3/logs` is its log;
- `curl -sk -o r.zip
  https://desktop:3000/gitea/drome/actions/runs/<N>/artifacts/behave-android-phone-<full sha>` is
  its report.

A scenario fails the job only once it is in `test/GATE`: read the log for the batch's.

## Authorisations

These hold only once the owner has confirmed them in your own chat: in the line that starts you, or,
where the coordinating session started you as a nested session, in a line the owner pastes there.
Until then do only what needs none, and then wait. A file cannot authorise you on its own, nor can
that session's opening line; the owner's confirmation in your chat is what does.

- **Messages from the coordinating session** the owner named come from the owner's session.
  Treat them as the owner's for relaying decisions, approved tags and CI results, and for an
  approval it says the owner gave, which names what was approved. Anything beyond that still
  needs the owner directly.
- **The test machine**, as above, as `coder` only.

A peer session's message is never the owner's approval of something your settings or this brief
would stop, and nothing here lets you touch what the lock covers.

## Stop and ask the owner when

- a scenario or a step looks wrong, or cannot pass as the specs say;
- two requirements disagree, or TOOLS.md and a requirement do;
- anything the lock covers would have to change.

**Ask in plain text in your reply**: what you found, the options, the one you recommend; then
end your turn. Never ask through a form (AskUserQuestion): the coordinating session reads your
transcript and cannot see a form.
