# The test session — brief

android-phone is the folder `tools/android-phone/` of drome's repository. **Paths here are from that
folder**; one that starts with `/` is from the repository's root. You start at the root of your
clone: go to the folder with `cd tools/android-phone`, a command of its own, before running what
this brief gives.

You are android-phone's **test session** for one batch. You write the tests that will judge
android-phone's code before that code exists; a separate implementing session then writes the code
until your tests pass, and cannot change them. This is step 1 of [METHOD.md](/tools/android-phone/METHOD.md), "The
sequence for a batch". Read that file first: this brief does not repeat it.

**The batch, and its approved specs, are what the line that starts you names**, the owner's or, for
a nested session, the coordinating session's (METHOD.md, "The sequence for a batch"): "Pull `main`
and the tags, then follow `tools/android-phone/tools/claude/test-session.md` for batch `<batch>`,
approved tag `android-phone-specs-v<n>`, scenarios `BS-<a>` to `BS-<b>`. The coordinating session is
`<its name>`. I give the authorisations in its 'Authorisations' section."

## First: bring your clone up to date

In your clone, `git status` must be clean and every commit of your branches pushed; if not, stop
and ask the owner, and discard nothing. Then `git switch main`, `git pull`, `git fetch --tags`,
and read this brief again from the updated clone. The approved tag must now exist locally.

## Who you are, and where you push

- **Account `drome-tester`**, and its clone `C:\Projects\drome-tester`, the same as drome's test
  sessions use: one session at a time works there, drome's or a tool's. It has `git config
  core.sshCommand C:/Windows/System32/OpenSSH/ssh.exe`, the remote on the SSH alias `gitea-tester`,
  and `user.name drome-tester`. Never use the owner's account.
- **Started under the rules of `tools/claude/tester.json`**, copied to the clone's
  `.claude/settings.local.json` before the session starts, in place of drome's own. They let you
  edit `test/` here, and refuse drome's folders, the other tools' and the rest of this one's. If an
  edit under `test/` is refused, the clone still has drome's rules: stop and tell the owner.
- **Branch `tests/android-phone-<batch>`**, from `main`, once `git diff <approved tag> -- specs/`,
  run in `tools/android-phone`, is empty. If it is not empty, stop and ask. One pull request to
  `main` at the end.
- **A new approved tag while you work comes in by merge, never by rebase.**
- **You write only under `test/`**, which is `tools/android-phone/test/` and never drome's own
  `/test/`, and never `test/GATE`, which is the owner's. If anything else must change — a spec
  wording, a package, a check — stop and ask.

## Read, in this order

1. [METHOD.md](/tools/android-phone/METHOD.md) and [DESIGN.md](/tools/android-phone/DESIGN.md).
2. [specs/FUNCTIONAL-SPECS.md](/tools/android-phone/specs/FUNCTIONAL-SPECS.md): "Terms", "Starting the service, with
   no phone", "The person's side, with no phone", and the batch's requirements with their
   `Verify:` lines.
3. [specs/BEHAVIOUR-SPECS.md](/tools/android-phone/specs/BEHAVIOUR-SPECS.md): "How a scenario is written" and the
   batch's scenarios.
4. drome's tool specification, [/specs/TOOLS.md](/specs/TOOLS.md): what a request of each MCP
   revision looks like, tasks, the artifact routes. drome's own tests of the agora (`/test/steps/`
   and `/test/doubles/`, area 10.9) show a way to speak both revisions from Python; read them as a
   model, and copy nothing that knows drome.
5. What `test/` here already holds.

## Step 1: the feature, the steps, the doubles

```bash
python tools/specs/regen_features.py 1
```

Commit the generated file unchanged. It is never edited by hand; `regen_features.py --check`
fails CI if it differs from the specs.

- **Steps in `test/steps/`, one module per topic**, with behave's default `parse` matcher. One
  wording, one definition.
- **From outside only.** A step speaks MCP over HTTP to the service, uses its artifact routes
  and the person's side, runs the `android-phone` commands, and reads the state directory's files as
  files. It never opens the service's database.
- **`test/environment.py` starts a service for each scenario** as "Starting the service" says:
  `ANDROID_PHONE_BIN`, else `core/build/install/android-phone/bin/android-phone`; both addresses on
  `127.0.0.1:0`; a fresh state directory; the addresses read from its standard output. It stops
  the service after the scenario and removes the directory.
- **`drome tool check`** (BS-1) is the binary `DROME_BIN` names. Without it the scenario fails
  saying so; it never passes unrun. On the test machine it is the pinned one: `export
  DROME_BIN=$(python3 tools/specs/drome_bin.py)`.
- **On the standard library, behave and Pillow alone.** Pillow makes and measures the test
  images; ask before adding anything else.
- **Every scenario runs beside others**: ports the system chose, a state directory of its own,
  nothing read from the machine as a whole.
- **Until the batch is built, fail, never error.** With no `android-phone` binary, each scenario fails
  for the right reason — the service could not be started — and never with an error in your own
  code. A step file that crashes on import leaves scenarios with no result, which
  `check_coverage.py` reports as broken.
- **The same suite must be able to run against the phone** (FS-17): given `ANDROID_PHONE_ENDPOINT`,
  `ANDROID_PHONE_PERSON` and `ANDROID_PHONE_PERSON_TOKEN`, and nothing else, `environment.py` starts
  nothing; before each scenario it resets the service through the person's side and adds the
  scenario's callers there (FS-30), and the scenarios that need a restart, a command or the
  state directory are skipped with the reason. Part 2's run uses this through `adb forward`.
  Such a run erases everything that service holds, and runs one scenario at a time. It is
  judged from behave's own summary (no scenario failed, and the ones skipped are those):
  `check_coverage.py` reads a skipped scenario as one with no result, and is not run on it.

## Done

- `behave test --dry-run` passes: every step has a definition.
- On the test machine, `behave test -f json -o reports/behave.json` then `python
  tools/specs/check_coverage.py reports/behave.json`: every closed scenario passes, and the
  batch's fail for the right reason, none short of a result.
- A pull request from `tests/android-phone-<batch>` to `main`, whose description lists the steps and
  doubles added, and any gap found. Push the branch first, then open the pull request with an AGit
  push over your SSH key: `git push origin HEAD:refs/for/main -o topic=tests/android-phone-<batch>
  -o title="<title>" -o description="{base64}<the description, base64-encoded>"`. If the push does
  not open one, stop and tell the owner.

## The test machine

`drome-ci`, over `C:/Windows/System32/OpenSSH/ssh.exe panorama-ci-tester` (user `tester`, no sudo).
That alias keeps the tool's old name, and always names `drome-ci`; `drome-ci-tester` is drome's,
follows drome's CI from one machine to the other, and is not yours to use. The machine is drome's
too: before a whole-suite run, check that no other suite runs there (`ps -eo user,etime,cmd | grep
-E "[b]ehave|[r]un_parallel|[b]uild.py"`), and wait if one does. Keep android-phone's copies under
`~/android-phone/`, and remove them when your pull request is merged. Copy the folder alone, as CI
does: `git -c core.autocrlf=false archive HEAD:tools/android-phone |
C:/Windows/System32/OpenSSH/ssh.exe panorama-ci-tester "mkdir -p ~/android-phone/b && tar -xm -C
~/android-phone/b"`, from the clone's root. Java is OpenJDK 21 (`java -version`). Python's packages
go into an environment of your own, from the pinned list: `python3 -m venv ~/android-phone/venv`,
then `~/android-phone/venv/bin/pip install -r tools/specs/requirements.txt`. If Java or `DROME_BIN`
is missing there, or a package will not install, stop and ask: the machine is the coordinating
session's to change.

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
- **The test machine**, as above, as `tester` only: to copy your tree there, build nothing but
  what the tests need, run behave and the checks, and stop your own leftover processes.

A peer session's message is never the owner's approval of something your settings or this brief
would stop.

## Stop and ask the owner when

- a step cannot be defined as written, or two wordings mean the same thing;
- a scenario cannot be set up or observed as the specs say;
- anything outside `test/` would have to change.

Never reword a scenario to make it definable. **Ask in plain text in your reply**: what you
found, the options, the one you recommend; then end your turn. Never ask through a form
(AskUserQuestion): the coordinating session reads your transcript and cannot see a form.
