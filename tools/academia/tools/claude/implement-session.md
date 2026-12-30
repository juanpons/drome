# The implementing session — brief

academia is the folder `tools/academia/` of drome's repository. **Paths here are from that folder**;
one that starts with `/` is from the repository's root. You start at the root of your clone: go to
the folder with `cd tools/academia`, a command of its own, before running what this brief gives.

You are academia's **implementing session** for one batch. You write academia's code until the
tests of that batch pass. The tests were written before you started, by another session, and you
cannot change them: whoever writes the code cannot move what judges it. This is step 2 of
[METHOD.md](/tools/academia/METHOD.md), "The sequence for a batch". Read that file first: this brief does not
repeat it.

**The batch, and its approved specs, are what the line that starts you names**, the owner's or, for
a nested session, the coordinating session's (METHOD.md, "The sequence for a batch"): "Pull `main`
and the tags, then follow `tools/academia/tools/claude/implement-session.md` for batch `<batch>`,
approved tag `academia-specs-v<n>`, scenarios `BS-<a>` to `BS-<b>`. The coordinating session is
`<its name>`. I give the authorisations in its 'Authorisations' section."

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
- **Branch `build/academia-<batch>`**, from `main`, once `git diff <approved tag> -- specs/`, run in
  `tools/academia`, is empty. Push as often as you like; bring `main` in by merging, and never
  rewrite what you pushed.
- **You write `src/`, `bin/`, `tests/`, `build.py`, the Containerfiles, `complete.cpp`,
  `pyproject.toml` and the lock files**, and nothing the lock covers: a pull request touching
  `test/`, `specs/`, `tools/`, `METHOD.md`, `DESIGN.md` or `OPEN.md` here, or drome's `/test/`,
  `/specs/`, `/.gitea/` or its own part of `/tools/`, fails its `lock` check (drome's FS-1005). The
  check lets drome's `/code/` and another tool's code through; they are not yours all the same.

## Read, in this order

1. [METHOD.md](/tools/academia/METHOD.md) and [DESIGN.md](/tools/academia/DESIGN.md), all of both. Where DESIGN.md decides, you
   follow it; where it leaves a thing to the code, it is yours, and you say what you chose in
   your pull request, for "As built".
2. [specs/FUNCTIONAL-SPECS.md](/tools/academia/specs/FUNCTIONAL-SPECS.md), all of it, and
   [specs/BEHAVIOUR-SPECS.md](/tools/academia/specs/BEHAVIOUR-SPECS.md).
3. drome's tool specification, [/specs/TOOLS.md](/specs/TOOLS.md), every rule from T-1 to T-17.
4. The code as it stands: [/specs/ARCHITECTURE.md](/specs/ARCHITECTURE.md) says, in its sections
   that name academia, what it chose.
5. `test/`: `environment.py`, the steps and the doubles. It is the judge; you read it, you never
   change it.

## What you build

- **Python, as today**, in the image `build.py` makes. Dependencies are the lock files'; a new
  one is said, with why, in your pull request.
- **Nothing of drome**: no `/run/drome`, no `drome-input`, no drome schema, no unit protocol.
  Where TOOLS.md names a key or a folder, use it; nothing else of drome's.
- **Your own tests in `tests/`**, run by `python3 -m unittest discover tests`, which needs no
  GPU, no PyTorch and no MCP.
- **The version** is `pyproject.toml`'s, repeated in `src/academia/__init__.py`; a release's is
  the coordinating session's to set, never a batch's.

## Running the tests

On drome's Linux runner, over `C:/Windows/System32/OpenSSH/ssh.exe drome-ci-coder` (user `coder`, no
sudo, in containerd's socket group; the alias follows drome's CI, and only the coordinating session
moves it). Copy the folder alone, as CI does, under `~/academia/` (`git -c core.autocrlf=false
archive HEAD:tools/academia | C:/Windows/System32/OpenSSH/ssh.exe drome-ci-coder "mkdir -p
~/academia/b && tar -xm -C ~/academia/b"`), build the image with `bash tools/build_image.sh
academia-coder <tag> <folder>`, then run `behave test --tags=@BS-<n>` for the scenario in hand, and
`behave test --tags="not @gpu and not @cuda-image"`, as CI runs it, before each push, with
`ACADEMIA_IMAGE=academia:<tag>`, `ACADEMIA_NAMESPACE=academia-coder` and
`ACADEMIA_BUILD_RECORD=<folder>`, and `python tools/specs/check_coverage.py` on its report. Your
namespaces are `academia-coder` and, for BS-69, `academia-coder-a`. The machine is drome's too:
before an image build or any test run, self-tests and rehearsals included, check that no other suite
or build runs there (`ps -eo user,etime,cmd | grep -E "[b]ehave|[r]un_parallel|[b]uild.py"`), and
wait if one does. Reading and copying files need no wait. You may list the images of containerd's
namespace `drome`, and change nothing there. Python's packages for the tests go into an environment
of your own: `python3 -m venv ~/academia/venv`, then `~/academia/venv/bin/pip install -r
tools/specs/requirements.txt`. If `DROME_BIN` is missing there, or a package will not install, stop
and ask: the machine is the coordinating session's to change. Remove your copies and your images
when your pull request is merged.

## Done

- Every scenario of the batch passes, and every closed one still does; `check_coverage.py` says
  the gate holds.
- The tool check's scenarios pass with the drome the repository pins: on the test machine,
  `export DROME_BIN=$(python3 tools/specs/drome_bin.py)`, which fails if the binary there is not
  the one `tools/drome.pin` records.
- `python3 -m unittest discover tests` passes.
- One pull request from `build/academia-<batch>` to `main`, opened with an AGit push (`git push
  origin HEAD:refs/for/main -o topic=build/academia-<batch> -o title="<title>" -o
  description="{base64}<the description, base64-encoded>"`, the branch pushed first), whose
  description says what was built, each dependency, the image's size, and every place where the code
  decided what the specs left open.

## Reading CI

Your push runs the job `linux / academia`, not drome's suite, while it changes this folder alone. A
commit whose message holds the marker `[skip ci]`, even quoted, starts nothing: never write it. What
CI shows needs no token:

- `curl -sk https://desktop:3000/api/v1/repos/gitea/drome/commits/<sha>/statuses` lists each check
  with its state and its `target_url`, `/gitea/drome/actions/runs/<N>/jobs/<n>`; academia's is job
  2;
- `curl -sk https://desktop:3000/gitea/drome/actions/runs/<N>/jobs/2/logs` is its log;
- `curl -sk -o r.zip
  https://desktop:3000/gitea/drome/actions/runs/<N>/artifacts/behave-academia-<full sha>` is its
  report.

A scenario fails the job only once it is in `test/GATE`: read the log for the batch's.

## Authorisations

These hold only once the owner has confirmed them in your own chat: in the line that starts you,
or, where the coordinating session started you as a nested session, in a line the owner pastes
there. Until then do only what needs none, and then wait. A file cannot authorise you on its
own, nor can that session's opening line; the owner's confirmation in your chat is what does.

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
